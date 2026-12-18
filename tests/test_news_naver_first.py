"""국내 뉴스 수집의 네이버 1순위·빙 대체(12-18 기자 결정 — 구글 뉴스 RSS는 robots.txt가 막아 부르지 않는다).

네트워크 없이: 검색어 바꾸기, 검색어 갈래 거르기, 매체 이름, 네이버 결과를 RSS 꼴로, collector.py의 검색어별 대체(parse_domestic).
기사·매체·주소는 모두 지어낸 것이다.
"""
import ast
import html
import re
import time
import unittest
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.auto_news_feed_health import build as build_feed_health
from scripts.news_headline_identity import normalize_title, obvious_sports_homonym
from scripts.news_rss_provider import (NAVER_MIN_ROWS, feed_url, item_link, item_source, naver_query, naver_rss, outlet_of,
                                       query_relevant, query_terms)

ROOT = Path(__file__).resolve().parents[1]
KST = ZoneInfo("Asia/Seoul")
TREE = ast.parse((ROOT / "collector.py").read_text(encoding="utf-8"))
NAMES = {"norm_title", "parse_feed", "exclusive", "error_label", "parse_domestic"}
FUNS = [n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
assert {f.name for f in FUNS} == NAMES
NS = {
    "re": re, "html": html, "time": time, "urllib": urllib, "ET": ET, "datetime": datetime, "timedelta": timedelta,
    "parsedate_to_datetime": parsedate_to_datetime, "KST": KST, "FEED_CHECKS": [], "normalize_title": normalize_title,
    "obvious_sports_homonym": obvious_sports_homonym, "feed_url": feed_url, "item_link": item_link, "item_source": item_source,
    "query_terms": query_terms, "query_relevant": query_relevant, "NAVER_MIN_ROWS": NAVER_MIN_ROWS,
    "FAILED_STATUS": ("transport_or_xml_error", "malformed_rss"),
    "AUTO_SCOOP_RE": re.compile("현대모비스|현대차|기아|자동차", re.I), "clean": lambda x: re.sub(r"<[^>]*>", " ", x or ""),
}
exec(compile(ast.Module(body=FUNS, type_ignores=[]), str(ROOT / "collector.py"), "exec"), NS)


def items(rows):
    return [{"title": t, "originallink": link, "link": "https://n.news.naver.com/x", "description": d, "pubDate": when} for t, d, link, when in rows]


def bing_rss(rows):
    body = "".join(f"<item><title>{t}</title><link>{link}</link><pubDate>{when}</pubDate><source>{src}</source></item>" for t, when, link, src in rows)
    return f"<rss><channel>{body}</channel></rss>".encode()


class Helpers(unittest.TestCase):
    def test_query_conversion_and_terms(self):
        self.assertEqual(naver_query("현대차 노조 OR 기아 노조 OR 자동차 파업"), "현대차 노조 | 기아 노조 | 자동차 파업")
        self.assertEqual(naver_query("[단독] (현대차 OR 기아)"), "단독 현대차 | 기아")
        self.assertEqual(naver_query("site:reuters.com (EV OR battery)"), "EV | battery")
        self.assertEqual(query_terms("[단독] (현대차 OR 기아)"), ["현대차", "기아"])
        self.assertTrue(query_relevant("현대차 노조, 파업 예고", "", query_terms("현대차 노조 OR 기아 노조")))
        self.assertTrue(query_relevant("현대차노조 파업", "", query_terms("현대차 노조")))          # 띄어쓰기 무시
        self.assertFalse(query_relevant("기아 판매 늘어", "", query_terms("현대차 노조 OR 기아 노조")))  # 갈래 낱말이 다 있어야
        self.assertTrue(query_relevant("아무 제목", "", []))

    def test_outlet_names_from_domain(self):
        self.assertEqual(outlet_of("https://www.hankyung.com/article/1"), "한국경제")
        self.assertEqual(outlet_of("https://m.edaily.co.kr/News/1"), "이데일리")
        self.assertEqual(outlet_of("https://biz.chosun.com/x"), "조선비즈")
        self.assertEqual(outlet_of("https://www.chosun.com/x"), "조선일보")
        self.assertEqual(outlet_of("https://n.news.naver.com/mnews/1"), "네이버 뉴스")
        self.assertEqual(outlet_of("https://www.press-example.kr/1"), "press-example.kr")   # 모르는 매체는 도메인

    def test_naver_rss_shape(self):
        asked = []
        raw = naver_rss("현대차 OR 기아", search=lambda p: asked.append(p) or items([
            ("<b>현대차</b> &quot;신차&quot; 공개", "요약 <b>기아</b>", "https://www.yna.co.kr/view/1", "Fri, 18 Dec 2026 09:00:00 +0900"),
            ("주소만 네이버", "", "", "Fri, 18 Dec 2026 08:00:00 +0900")]))
        self.assertEqual(asked, [{"query": "현대차 | 기아", "display": 100, "sort": "date"}])
        root = ET.fromstring(raw)
        it = root.findall("./channel/item")
        self.assertEqual([x.findtext("title") for x in it], ['현대차 "신차" 공개', "주소만 네이버"])
        self.assertEqual([x.findtext("source") for x in it], ["연합뉴스", "네이버 뉴스"])
        self.assertEqual(it[1].findtext("link"), "https://n.news.naver.com/x")
        self.assertEqual(item_source(it[0], "naver"), "연합뉴스")


class ParseDomestic(unittest.TestCase):
    def setUp(self):
        NS["FEED_CHECKS"].clear()
        self.at = format_datetime(datetime.now(KST) - timedelta(minutes=30))
        self.asked = []

    def bing(self, n):
        def get(url, timeout=18):
            self.asked.append(url)
            return bing_rss([(f"현대차 공장 소식 {i}", self.at, f"https://press.example/b{i}", "가상일보") for i in range(n)])
        NS["get"] = get

    def naver(self, n, relevant=True):
        title = "현대차 공장 소식" if relevant else "다른 회사 소식"
        NS["naver_rss"] = lambda q: naver_rss(q, search=lambda p: items([(f"{title} {i}", "", f"https://press{i}.example/n", self.at) for i in range(n)]))

    def test_enough_naver_rows_never_call_bing_or_google(self):
        self.naver(5)
        self.bing(5)
        rows = NS["parse_domestic"]("완성차", "현대차 OR 기아")
        self.assertEqual((len(rows), self.asked), (5, []))
        self.assertEqual(NS["FEED_CHECKS"][-1]["provider"], "naver")

    def test_too_few_or_irrelevant_naver_rows_go_to_bing(self):
        self.naver(5, relevant=False)                                   # 네이버가 묶음을 다르게 읽어 엉뚱한 기사만
        self.bing(4)
        rows = NS["parse_domestic"]("완성차", "현대차 OR 기아")
        self.assertEqual(len(rows), 4)
        self.assertTrue(self.asked[0].startswith("https://www.bing.com/news/search?q="))
        self.assertFalse(any("news.google.com" in u for u in self.asked))
        self.assertEqual([(c["provider"], c.get("fallbackFrom")) for c in NS["FEED_CHECKS"]], [("bing", "naver")])

    def test_global_feeds_use_bing(self):
        self.bing(2)
        NS["naver_rss"] = lambda q: self.fail("외신 묶음은 네이버를 안 부른다")
        NS["parse_domestic"]("글로벌", "site:reuters.com (EV OR battery)", global_feed=True, source_hint="Reuters")
        self.assertIn("setlang=en-US", self.asked[0])

    def test_both_failing_keeps_one_check_and_health_accepts_it(self):
        def missing(q):
            raise RuntimeError("naver_not_configured")
        NS["naver_rss"] = missing

        def down(url, timeout=18):
            raise urllib.error.HTTPError(url, 503, "down", {}, None)
        NS["get"] = down
        self.assertEqual(NS["parse_domestic"]("완성차", "현대차"), [])
        self.assertEqual(len(NS["FEED_CHECKS"]), 1)
        health = build_feed_health(list(NS["FEED_CHECKS"]), expected=1, news_items=0, now=datetime.now(KST))
        self.assertEqual(health["errorQueries"], 1)

    def test_health_keeps_naver_provider_and_fallback_mark(self):
        rows = [{"category": "완성차", "globalFeed": False, "status": "checked_recent_rows", "recentRows": 5, "errorType": None, "provider": "naver"},
                {"category": "부품", "globalFeed": False, "status": "checked_recent_rows", "recentRows": 4, "errorType": None, "provider": "bing", "fallbackFrom": "naver"}]
        health = build_feed_health(rows, expected=2, news_items=20, now=datetime.now(KST))
        self.assertEqual(health["status"], "source_requests_completed")
        with self.assertRaises(ValueError):
            build_feed_health([{**rows[0], "fallbackFrom": "google"}], expected=1, news_items=20, now=datetime.now(KST))


if __name__ == "__main__":
    unittest.main()
