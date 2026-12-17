"""산업 뉴스 수집(industry_collector.py)의 구글 차단 → 빙 뉴스 RSS 대체 규칙 — 네트워크 없이 실제 함수를 돌린다.

12-18 03:50 Auto Desk 실행: collector.py는 구글 22개가 모두 503/429로 막혀 빙으로 살렸는데,
바로 뒤 산업 뉴스 수집이 구글만 13번 더 불러 다 막히고 'Core industrial RSS source failed'로 실행 전체(발행·배포)가 멈췄다.
"""
import ast
import html
import json
import re
import tempfile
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
from scripts.news_rss_provider import feed_url, item_link, item_source

ROOT = Path(__file__).resolve().parents[1]
TREE = ast.parse((ROOT / "industry_collector.py").read_text(encoding="utf-8"))
NAMES = {"parse_feed", "google_throttled", "throttle_counts", "google_blocked_this_run", "collect_all"}
KST = ZoneInfo("Asia/Seoul")
SCOPE = {
    "datetime": datetime, "timedelta": timedelta, "KST": KST, "json": json, "Path": Path,
    "ET": ET, "urllib": urllib, "re": re, "FEED_CHECKS": [],
    "NEWS_FEED_HEALTH": Path("/nonexistent/auto_news_feed_health_latest.json"),
    "THROTTLE_STATUS": (429, 503),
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
                         ("google", "failed", 503, "HTTPError"))
        self.assertNotIn("url", json.dumps(check))

    def test_connection_error_has_no_status(self):
        def get(url):
            raise urllib.error.URLError("down")
        SCOPE["get"] = get
        SCOPE["parse_feed"]("철강", "포스코 철강")
        self.assertIsNone(SCOPE["FEED_CHECKS"][-1]["httpStatus"])


class Throttle(unittest.TestCase):
    def rows(self, *codes, provider="google"):
        return [{"status": "failed", "provider": provider, "httpStatus": c} for c in codes]

    def test_only_when_every_google_search_is_503_or_429(self):
        g = SCOPE["google_throttled"]
        self.assertTrue(g(self.rows(503, 503, 429), 3))
        self.assertFalse(g(self.rows(503, 503), 3))                       # 덜 물었음
        self.assertFalse(g(self.rows(503, None, 429), 3))                 # 연결 오류 섞임
        self.assertFalse(g(self.rows(503, 404, 429), 3))                  # 다른 HTTP 오류
        self.assertFalse(g(self.rows(503, 503, provider="bing"), 2))      # 빙 실패는 대상 아님
        mixed = self.rows(503, 503) + [{"status": "checked_no_relevant_recent", "provider": "google"}]
        self.assertFalse(g(mixed, 3))
        self.assertEqual(SCOPE["throttle_counts"](self.rows(503, 503, 429)), {"HTTP 429": 1, "HTTP 503": 2})


class CollectAll(unittest.TestCase):
    FEEDS = [("철강", "포스코"), ("전력기기", "변압기"), ("화학·소재", "LG화학")]

    def fake(self, checks, google):
        calls = []

        def parse(category, query, provider="google"):
            calls.append(provider)
            if provider == "google":
                checks.append({"category": category, "status": "failed" if google else "checked_recent_rows",
                               "provider": "google", "httpStatus": google})
                return []
            checks.append({"category": category, "status": "checked_recent_rows", "provider": "bing"})
            return [{"category": category, "title": query}]
        return parse, calls

    def test_all_google_blocked_retries_once_on_bing(self):
        checks = []
        parse, calls = self.fake(checks, 503)
        items, blocked_counts, provider = SCOPE["collect_all"](self.FEEDS, parse, checks, skip_google=False)
        self.assertEqual(calls, ["google"] * 3 + ["bing"] * 3)
        self.assertEqual((len(items), blocked_counts, provider), (3, {"HTTP 503": 3}, "bing"))
        self.assertEqual([c["provider"] for c in checks], ["bing"] * 3)   # 진단은 빙 결과로 바뀐다

    def test_google_answered_means_no_bing(self):
        checks = []
        parse, calls = self.fake(checks, None)
        items, blocked_counts, provider = SCOPE["collect_all"](self.FEEDS, parse, checks, skip_google=False)
        self.assertEqual(calls, ["google"] * 3)
        self.assertEqual((blocked_counts, provider), (None, "google"))

    def test_partial_google_failure_stays_on_google(self):
        checks = []
        state = {"n": 0}

        def parse(category, query, provider="google"):
            state["n"] += 1
            code = 503 if state["n"] < 3 else None
            checks.append({"category": category, "status": "failed" if code else "checked_recent_rows",
                           "provider": provider, "httpStatus": code})
            return [] if code else [{"title": query}]
        items, blocked_counts, provider = SCOPE["collect_all"](self.FEEDS, parse, checks, skip_google=False)
        self.assertEqual((state["n"], provider, blocked_counts), (3, "google", None))

    def test_skip_google_calls_bing_only(self):
        checks = []
        parse, calls = self.fake(checks, 503)
        items, blocked_counts, provider = SCOPE["collect_all"](self.FEEDS, parse, checks, skip_google=True)
        self.assertEqual(calls, ["bing"] * 3)
        self.assertEqual((len(items), blocked_counts, provider), (3, None, "bing"))


class SameRunSignal(unittest.TestCase):
    def check(self, payload, now):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "health.json"
            if payload is not None:
                p.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
            return SCOPE["google_blocked_this_run"](now, path=p)

    def test_only_fresh_bing_fallback_of_this_run(self):
        now = datetime(2026, 12, 18, 3, 52, tzinfo=KST)
        fresh = (now - timedelta(minutes=2)).isoformat()
        self.assertTrue(self.check({"generatedAt": fresh, "fallbackProvider": "bing"}, now))
        self.assertFalse(self.check({"generatedAt": fresh}, now))                                   # 구글로 정상 수집
        self.assertFalse(self.check({"generatedAt": (now - timedelta(minutes=40)).isoformat(),
                                     "fallbackProvider": "bing"}, now))                             # 지난 실행 파일
        self.assertFalse(self.check({"generatedAt": (now + timedelta(minutes=5)).isoformat(),
                                     "fallbackProvider": "bing"}, now))                             # 앞날 시각
        self.assertFalse(self.check({"generatedAt": "2026-12-18T03:50:00", "fallbackProvider": "bing"}, now))  # 시간대 없음
        self.assertFalse(self.check(None, now))                                                     # 파일 없음
        self.assertFalse(self.check("[1,2]", now))                                                  # 형식 다름
        self.assertFalse(self.check("{not json", now))


if __name__ == "__main__":
    unittest.main()
