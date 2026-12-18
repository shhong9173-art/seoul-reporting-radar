"""산업 뉴스 수집(industry_collector.py)의 검색처 규칙 — 네트워크 없이 실제 함수를 돌린다.

12-18 기자 결정(robots.txt가 막는 원천 정리 ②): 구글 뉴스 RSS는 부르지 않는다. 검색어마다 네이버 뉴스 API 먼저,
실패하거나 최근 관련 기사가 3개도 안 되면 그 검색어만 빙 뉴스 RSS로(collect_naver_first).
(그 전 12-18 03:50: 구글이 모두 막혀 collector.py는 빙으로 살렸는데 산업 뉴스 수집이 구글을 13번 더 불러 실행 전체가 멈췄다.)
"""
import ast
import html
import json
import re
import unittest
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.historical_exclusive_press_collector import tracked_industry_companies
from scripts.industry_news_guard import inspect_rss_date, summarize_queries
from scripts.news_rss_provider import NAVER_MIN_ROWS, feed_url, item_link, item_source, naver_rss, query_relevant, query_terms

ROOT = Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / "industry_collector.py").read_text(encoding="utf-8"))
NAMES = {"parse_feed", "collect_naver_first"}
KST = ZoneInfo("Asia/Seoul")
SCOPE = {
    "datetime": datetime, "timedelta": timedelta, "KST": KST, "json": json, "Path": Path,
    "ET": ET, "urllib": urllib, "re": re, "FEED_CHECKS": [],
    "NAVER_MIN_ROWS": NAVER_MIN_ROWS, "naver_rss": naver_rss, "query_relevant": query_relevant, "query_terms": query_terms,
    "EXCLUSIVE_PATTERNS": (r"^\s*\[[^\]]*단독[^\]]*\]",),
    "inspect_rss_date": inspect_rss_date,
    "tracked_industry_companies": tracked_industry_companies,
    "feed_url": feed_url, "item_link": item_link, "item_source": item_source,
    "KEY": ("철강", "변압기", "공장", "계약", "수주"),
    "company_list": lambda text: ["포스코"] if "포스코" in text else [],
    "classify": lambda title, desc: (False, False, 1, 1, False, 45),
    "clean": lambda text: re.sub(r"<[^>]+>", " ", html.unescape(text or "")),
}
FOUND = [x for x in TREE.body if isinstance(x, ast.FunctionDef) and x.name in NAMES]
assert {x.name for x in FOUND} == NAMES
exec(compile(ast.Module(body=FOUND, type_ignores=[]), str(ROOT / "industry_collector.py"), "exec"), SCOPE)


def bing_rss(rows):
    body = []
    for title, when, target, source in rows:
        link = "https://www.bing.com/news/apiclick.aspx?ref=FexRss&aid=&tid=x&url=" + urllib.parse.quote(target, safe="")
        src = f"<News:Source>{source}</News:Source>" if source else ""
        body.append(f"<item><title>{title}</title><link>{html.escape(link)}</link><pubDate>{when}</pubDate>{src}</item>")
    return ('<rss xmlns:News="https://www.bing.com/news/search?q=x&amp;format=rss"><channel>'
            + "".join(body) + "</channel></rss>").encode()


def blocked(code):
    def get(url):
        raise urllib.error.HTTPError(url, code, "blocked", {}, None)
    return get


class BingParse(unittest.TestCase):
    def setUp(self):
        SCOPE["FEED_CHECKS"].clear()

    def test_bing_rss_keeps_original_link_and_press_name(self):
        at = format_datetime(datetime.now(KST) - timedelta(minutes=30))
        asked = []

        def get(url):
            asked.append(url)
            return bing_rss([("포스코 철강 공장 증설", at, "https://press.example/a1", "가상일보"),
                             ("포스코 변압기 계약", at, "https://press.example/a2", "")])
        SCOPE["get"] = get
        rows = SCOPE["parse_feed"]("철강", "포스코 철강", provider="bing")
        self.assertTrue(asked[0].startswith("https://www.bing.com/news/search?q="))
        self.assertIn("format=rss", asked[0])
        self.assertEqual([r["url"] for r in rows], ["https://press.example/a1", "https://press.example/a2"])
        self.assertEqual([r["sourceName"] for r in rows], ["가상일보", "Bing News"])
        check = SCOPE["FEED_CHECKS"][-1]
        self.assertEqual((check["provider"], check["status"]), ("bing", "checked_recent_rows"))
        self.assertEqual(summarize_queries([check], 1)["feedsFailed"], 0)

    def test_http_block_records_status_code_only(self):
        SCOPE["get"] = blocked(503)
        self.assertEqual(SCOPE["parse_feed"]("철강", "포스코 철강"), [])
        check = SCOPE["FEED_CHECKS"][-1]
        self.assertEqual((check["provider"], check["status"], check["httpStatus"], check["errorType"]),
                         ("bing", "failed", 503, "HTTPError"))                      # 기본 검색처는 빙(구글 아님)
        self.assertNotIn("url", json.dumps(check))

    def test_connection_error_has_no_status(self):
        def get(url):
            raise urllib.error.URLError("down")
        SCOPE["get"] = get
        SCOPE["parse_feed"]("철강", "포스코 철강")
        self.assertIsNone(SCOPE["FEED_CHECKS"][-1]["httpStatus"])

    def test_no_google_request_even_with_default_provider(self):
        asked = []
        SCOPE["get"] = lambda url: asked.append(url) or b"<rss><channel></channel></rss>"
        SCOPE["parse_feed"]("철강", "포스코 철강")
        self.assertFalse(any("news.google.com" in u for u in asked))


def naver_items(rows):
    """가상 네이버 뉴스 API 결과(제목에 <b> 태그, 매체 도메인은 지어낸 것)."""
    return [{"title": t, "originallink": link, "link": "https://n.news.naver.com/x", "description": d, "pubDate": when} for t, d, link, when in rows]


class NaverFirst(unittest.TestCase):
    FEEDS = [("철강", "포스코 OR 현대제철"), ("전력기기", "변압기 OR HVDC")]

    def setUp(self):
        SCOPE["FEED_CHECKS"].clear()
        self.at = format_datetime(datetime.now(KST) - timedelta(minutes=30))

    def use_naver(self, rows):
        SCOPE["naver_rss"] = lambda query: naver_rss(query, search=lambda params: naver_items(rows))

    def test_naver_rows_are_kept_when_relevant_and_enough(self):
        self.use_naver([(f"<b>포스코</b> 철강 공장 증설 {i}", "", f"https://press{i}.example/a", self.at) for i in range(4)]
                       + [("엉뚱한 철강 공장 기사", "", "https://press9.example/z", self.at)])     # 검색어 갈래(포스코·현대제철) 없음 → 버림
        SCOPE["get"] = lambda url: self.fail("빙을 부르면 안 됨")
        rows = SCOPE["parse_feed"]("철강", "포스코 OR 현대제철", provider="naver")
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["title"], "포스코 철강 공장 증설 0")                          # 태그 풀림
        self.assertEqual(SCOPE["FEED_CHECKS"][-1]["provider"], "naver")

    def test_naver_too_few_falls_back_to_bing_for_that_query_only(self):
        rows_by_query = {"포스코 | 현대제철": [("포스코 철강 공장 증설", "", "https://press1.example/a", self.at)],
                         "변압기 | HVDC": [(f"변압기 계약 {i}", "", f"https://press{i}.example/b", self.at) for i in range(3)]}
        SCOPE["naver_rss"] = lambda query: naver_rss(query, search=lambda params: naver_items(rows_by_query[params["query"]]))
        asked = []

        def get(url):
            asked.append(url)
            return bing_rss([(f"포스코 철강 계약 {i}", self.at, f"https://press.example/c{i}", "가상일보") for i in range(5)])
        SCOPE["get"] = get
        items, used = SCOPE["collect_naver_first"](self.FEEDS, SCOPE["parse_feed"], SCOPE["FEED_CHECKS"])
        self.assertEqual(used, {"naver": 1, "bing": 1})
        self.assertEqual(len(asked), 1)                                                         # 빙은 모자란 검색어 하나만
        self.assertFalse(any("news.google.com" in u for u in asked))
        self.assertEqual([(c["provider"], c.get("fallbackFrom")) for c in SCOPE["FEED_CHECKS"]], [("bing", "naver"), ("naver", None)])
        self.assertEqual(summarize_queries(SCOPE["FEED_CHECKS"], 2)["feedsExpected"], 2)       # 검색어마다 진단 한 줄

    def test_naver_not_configured_uses_bing(self):
        def missing(query):
            raise RuntimeError("naver_not_configured")
        SCOPE["naver_rss"] = missing
        SCOPE["get"] = lambda url: bing_rss([(f"포스코 철강 계약 {i}", self.at, f"https://press.example/d{i}", "가상일보") for i in range(3)])
        items, used = SCOPE["collect_naver_first"](self.FEEDS[:1], SCOPE["parse_feed"], SCOPE["FEED_CHECKS"])
        self.assertEqual((used, len(items)), ({"naver": 0, "bing": 1}, 3))

    def test_bing_worse_than_naver_keeps_naver(self):
        self.use_naver([("포스코 철강 공장 증설", "", "https://press1.example/a", self.at)])     # 1건(모자람)
        SCOPE["get"] = blocked(503)                                                             # 빙 실패
        items, used = SCOPE["collect_naver_first"](self.FEEDS[:1], SCOPE["parse_feed"], SCOPE["FEED_CHECKS"])
        self.assertEqual((used, len(items), SCOPE["FEED_CHECKS"][0]["provider"]), ({"naver": 1, "bing": 0}, 1, "naver"))


if __name__ == "__main__":
    unittest.main()
