"""구글 뉴스가 검색을 모두 503/429로 막은 실행은 빙 뉴스 RSS로 한 번 다시 묻는다(12-11).

12-03~12-11 Auto Desk News Update 실패 9건 모두 '검색 22개 중 실패 22(HTTPError 503·429)'였다.
"""
import io
import json
import os
import runpy
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import news_rss_provider as p  # noqa: E402


def check(err="HTTPError_503", status="transport_or_xml_error"):
    return {"category": "완성차", "globalFeed": False, "status": status, "recentRows": 0, "errorType": err}


class Provider(unittest.TestCase):
    def test_all_blocked_is_throttled(self):
        self.assertTrue(p.provider_throttled([check()] * 21 + [check("HTTPError_429")], 22))

    def test_partial_or_other_errors_are_not_throttled(self):
        self.assertFalse(p.provider_throttled([check()] * 21, 22))                              # 하나 덜 물음
        self.assertFalse(p.provider_throttled([check()] * 21 + [check("URLError")], 22))         # 다른 오류 섞임
        self.assertFalse(p.provider_throttled([check()] * 21 + [check(None, "checked_recent_rows")], 22))
        self.assertFalse(p.provider_throttled([], 0))
        self.assertEqual(p.throttle_counts([check()] * 2 + [check("HTTPError_429")]), {"HTTPError_429": 1, "HTTPError_503": 2})

    def test_feed_urls(self):
        g = p.feed_url("google", "현대차 OR 기아")
        self.assertTrue(g.startswith("https://news.google.com/rss/search?q=%ED%98%84"))
        self.assertIn("&hl=ko&gl=KR&ceid=KR:ko", g)
        b = p.feed_url("bing", "site:reuters.com (EV OR battery)", global_feed=True)
        self.assertTrue(b.startswith("https://www.bing.com/news/search?q=site%3Areuters.com"))
        self.assertIn("&format=rss&setlang=en-US&cc=US", b)
        self.assertIn("sortbydate", b)
        with self.assertRaises(ValueError):
            p.feed_url("naver", "x")

    def test_bing_link_and_source(self):
        link = "http://www.bing.com/news/apiclick.aspx?ref=FexRss&aid=&tid=x&url=https%3a%2f%2fwww.inews24.com%2fview%2f1&c=1&mkt=ko-kr"
        self.assertEqual(p.item_link("bing", link), "https://www.inews24.com/view/1")
        self.assertEqual(p.item_link("bing", "https://www.bing.com/news/apiclick.aspx?url=javascript:alert(1)"),
                         "https://www.bing.com/news/apiclick.aspx?url=javascript:alert(1)")
        self.assertEqual(p.item_link("google", " https://news.google.com/rss/articles/x "), "https://news.google.com/rss/articles/x")
        item = ET.fromstring('<item xmlns:News="https://www.bing.com/news/search?q=x&amp;format=rss"><title>t</title>'
                             '<News:Source>아이뉴스24</News:Source></item>')
        self.assertEqual(p.item_source(item, "bing"), "아이뉴스24")
        self.assertEqual(p.item_source(ET.fromstring("<item><source url='u'>연합뉴스</source></item>"), "google"), "연합뉴스")
        self.assertEqual(p.item_source(ET.fromstring("<item><title>t</title></item>"), "google"), "")


def bing_rss(n, now):
    rows = "".join(
        f"<item><title>현대차 기아 신형 전기차 공장 투자 {i}번째 소식</title>"
        f"<link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=https%3a%2f%2fexample.co.kr%2fnews%2f{i}&amp;c=1</link>"
        f"<description>현대차가 공장 투자를 {i} 밝혔다</description>"
        f"<pubDate>{format_datetime(now - timedelta(minutes=10 + i))}</pubDate>"
        f"<News:Source>매체{i % 4}</News:Source></item>" for i in range(n))
    return (f'<?xml version="1.0"?><rss version="2.0" xmlns:News="https://www.bing.com/news/search?q=x&amp;format=rss">'
            f"<channel><title>Bing</title>{rows}</channel></rss>").encode()


class CollectorFallback(unittest.TestCase):
    def run_collector(self, google_ok):
        now = datetime.now(timezone.utc)
        asked = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            asked.append(url)
            if url.startswith("https://news.google.com/"):
                if google_ok:
                    return Resp(bing_rss(12, now).replace(b"News:Source", b"source"))
                raise urllib.error.HTTPError(url, 503, "Service Unavailable", {}, None)
            if url.startswith("https://www.bing.com/news/"):
                return Resp(bing_rss(12, now))
            raise urllib.error.URLError("offline")   # 번역 등 — collector가 원문으로 남긴다

        with tempfile.TemporaryDirectory() as tmp:
            cwd = os.getcwd()
            os.chdir(tmp)
            sys.path.insert(0, str(ROOT))
            try:
                with mock.patch.object(urllib.request, "urlopen", urlopen), mock.patch("sys.stdout", new=io.StringIO()) as out:
                    runpy.run_path(str(ROOT / "collector.py"), run_name="collector_under_test")
                health = json.loads(Path("digests/auto_news_feed_health_latest.json").read_text(encoding="utf-8"))
                items = json.loads(Path("data.json").read_text(encoding="utf-8"))
            finally:
                os.chdir(cwd)
                sys.path.remove(str(ROOT))
        return asked, health, items, out.getvalue()

    def test_google_blocked_falls_back_to_bing(self):
        asked, health, items, log = self.run_collector(google_ok=False)
        self.assertEqual(sum(u.startswith("https://news.google.com/rss/") for u in asked), 22)
        self.assertEqual(sum(u.startswith("https://www.bing.com/news/") for u in asked), 22)
        self.assertEqual(health["fallbackProvider"], "bing")
        self.assertEqual(health["googleBlockedQueries"], {"HTTPError_503": 22})
        self.assertEqual(health["attemptedQueries"], 22)
        self.assertTrue(all(c["provider"] == "bing" for c in health["checks"]))
        self.assertGreaterEqual(len(items), 10)
        self.assertTrue(all(x["url"].startswith("https://example.co.kr/news/") for x in items))
        self.assertTrue(all(x["sourceName"].startswith("매체") for x in items if not x.get("global")))
        self.assertIn("구글 뉴스 검색 22개 모두 차단(HTTPError 503 ×22) — 빙 뉴스로 다시 수집", log)

    def test_google_ok_never_asks_bing(self):
        asked, health, items, _log = self.run_collector(google_ok=True)
        self.assertFalse(any(u.startswith("https://www.bing.com/") for u in asked))
        self.assertNotIn("fallbackProvider", health)
        self.assertTrue(all(c["provider"] == "google" for c in health["checks"]))
        self.assertGreaterEqual(len(items), 10)


if __name__ == "__main__":
    unittest.main()
