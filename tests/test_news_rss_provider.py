"""국내 뉴스 수집의 검색처(collector.py) — 12-18부터 구글 뉴스 RSS는 부르지 않는다(robots.txt).

국내 검색어는 네이버 뉴스 API 먼저·모자라면 빙, 외신 묶음은 빙. (그 전 12-11: 구글이 모두 503/429면 빙으로 다시 —
12-03~12-11 Auto Desk 실패 9건 모두 '검색 22개 중 실패 22'.)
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


class CollectorProviders(unittest.TestCase):
    def run_collector(self, naver=None):
        now = datetime.now(timezone.utc)
        asked, naver_asked = [], []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            asked.append(url)
            if url.startswith("https://www.bing.com/news/"):
                return Resp(bing_rss(12, now))
            raise urllib.error.URLError("offline")   # 구글·번역 등 — 부르면 안 되는 곳은 아래에서 센다

        def news_search(cid, sec, params, timeout=None, get=None):
            naver_asked.append(params["query"])
            first = params["query"].split(" | ")[0]
            return "API HUB", [{"title": f"[단독] <b>{first}</b> 기아 자동차 공장 투자 {i}번째 소식", "originallink": f"https://example.co.kr/n/{len(naver_asked)}-{i}",
                                "link": "https://n.news.naver.com/x", "description": "현대차 공장 투자", "pubDate": format_datetime(now - timedelta(minutes=10 + i))}
                               for i in range(naver)]

        env = {"NAVER_CLIENT_ID": "test-id", "NAVER_CLIENT_SECRET": "test-secret"} if naver is not None else {}
        with tempfile.TemporaryDirectory() as tmp:
            cwd = os.getcwd()
            os.chdir(tmp)
            sys.path.insert(0, str(ROOT))
            try:
                import scripts.naver_api as na
                with mock.patch.object(urllib.request, "urlopen", urlopen), mock.patch.object(na, "news_search", news_search), \
                        mock.patch.dict(os.environ, env), mock.patch("sys.stdout", new=io.StringIO()) as out:
                    if naver is None:
                        os.environ.pop("NAVER_CLIENT_ID", None)
                        os.environ.pop("NAVER_CLIENT_SECRET", None)
                    runpy.run_path(str(ROOT / "collector.py"), run_name="collector_under_test")
                health = json.loads(Path("digests/auto_news_feed_health_latest.json").read_text(encoding="utf-8"))
                items = json.loads(Path("data.json").read_text(encoding="utf-8"))
            finally:
                os.chdir(cwd)
                sys.path.remove(str(ROOT))
        return asked, naver_asked, health, items, out.getvalue()

    def test_without_naver_keys_everything_goes_to_bing_never_google(self):
        asked, naver_asked, health, items, log = self.run_collector()
        self.assertFalse(any("news.google.com" in u for u in asked))
        self.assertEqual(sum(u.startswith("https://www.bing.com/news/") for u in asked), 22)
        self.assertEqual((health["providers"], health["naverFallbacks"]), ({"naver": 0, "bing": 22}, 14))
        self.assertEqual(health["attemptedQueries"], 22)
        self.assertTrue(health["googleNews"].startswith("off"))
        self.assertNotIn("fallbackProvider", health)
        self.assertGreaterEqual(len(items), 10)
        self.assertIn("네이버 0 · 빙 22(그중 네이버에서 빙으로 넘긴 국내 검색 14) · 구글 끔", log)

    def test_naver_first_for_domestic_and_bing_only_for_global(self):
        asked, naver_asked, health, items, log = self.run_collector(naver=12)
        self.assertFalse(any("news.google.com" in u for u in asked))
        self.assertEqual(len(naver_asked), 14)                                                    # 국내 검색어 14개
        self.assertTrue(all(" OR " not in q for q in naver_asked))                                # 'A | B'로 바꿔 보냄
        self.assertEqual(sum(u.startswith("https://www.bing.com/news/") for u in asked), 8)      # 외신 묶음 8개만 빙
        self.assertEqual((health["providers"], health["naverFallbacks"]), ({"naver": 14, "bing": 8}, 0))
        dom = [x for x in items if not x.get("global")]
        self.assertTrue(dom and all(x["url"].startswith("https://example.co.kr/n/") for x in dom))
        self.assertTrue(all(x["sourceName"] == "example.co.kr" for x in dom))                   # 모르는 매체는 도메인


if __name__ == "__main__":
    unittest.main()
