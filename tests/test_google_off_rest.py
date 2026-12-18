"""구글 뉴스 RSS 끄기 ③(12-18 기자 결정 — robots.txt가 우리 수집기 이름을 막음): 나머지 감시가 구글을 부르지 않는지.

- scoop_scout: 공식 누리집 site: 검색은 끔, 기보도 대조(coverage)는 네이버(관련도 순) 먼저·없으면 빙(관련도 순)
- pre_scoop_radar: 구글 뉴스 site: 검색 끔(빙 뉴스는 정부·공공기관 누리집을 색인하지 않음)
- historical_exclusive_press_collector: 달별·최근 창 구글 검색 멈춤, 쌓인 색인은 그대로
네트워크 없이 돈다. 기사·주소는 지어낸 것.
"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pre_scoop_radar as pre  # noqa: E402
import scoop_scout as scout  # noqa: E402
from scripts import historical_exclusive_press_collector as hist  # noqa: E402
from scripts.news_rss_provider import naver_rss  # noqa: E402

KST = timezone(timedelta(hours=9))


def bing_xml(title, link="https://press.example/a1", source="가상일보"):
    when = format_datetime(datetime.now(KST) - timedelta(hours=2))
    return ('<rss xmlns:News="https://www.bing.com/news/search?q=x&amp;format=rss"><channel><item>'
            f"<title>{title}</title><link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url={link}&amp;c=1</link>"
            f"<pubDate>{when}</pubDate><description>설명</description><News:Source>{source}</News:Source></item></channel></rss>").encode()


class ScoopScout(unittest.TestCase):
    def test_official_site_queries_are_off_and_never_fetched(self):
        with patch.object(scout, "get", side_effect=AssertionError("부르면 안 됨")):
            self.assertEqual(scout.google_rss("정책·규제", "site:motie.go.kr (관세 OR 통상) (자동차)"), [])
        self.assertGreaterEqual(scout.RSS_QUERY_DIAGNOSTICS.get("googleOff", 0), 1)

    def test_coverage_uses_naver_first(self):
        when = format_datetime(datetime.now(KST) - timedelta(hours=3))
        fake = lambda q, sort="date": naver_rss(q, sort=sort, search=lambda p: [
            {"title": "<b>현대차</b> 리콜 소식", "originallink": "https://www.yna.co.kr/view/1", "description": "리콜", "pubDate": when}])
        with patch.object(scout, "naver_rss", side_effect=fake) as nv, patch.object(scout, "get", side_effect=AssertionError("빙 안 감")):
            rows = scout.google_rss("coverage", "현대차 리콜")
        self.assertEqual(nv.call_args.kwargs.get("sort"), "sim")                                # 지난 기사까지(관련도 순)
        self.assertEqual([(r["title"], r["sourceName"], r["url"]) for r in rows], [("현대차 리콜 소식", "연합뉴스", "https://www.yna.co.kr/view/1")])

    def test_coverage_falls_back_to_bing_relevance_without_naver_keys(self):
        asked = []

        def get(url, timeout=None):
            asked.append(url)
            return bing_xml("현대차 리콜 확대", "https%3a%2f%2fpress.example%2fa1")
        with patch.object(scout, "naver_rss", side_effect=RuntimeError("naver_not_configured")), patch.object(scout, "get", side_effect=get):
            rows = scout.google_rss("coverage", "현대차 리콜")
        self.assertTrue(asked[0].startswith("https://www.bing.com/news/search?q="))
        self.assertNotIn("sortbydate", asked[0])                                               # 관련도 순
        self.assertEqual([(r["title"], r["url"], r["sourceName"]) for r in rows], [("현대차 리콜 확대 - 가상일보", "https://press.example/a1", "가상일보")])


class PreScoop(unittest.TestCase):
    def test_site_searches_are_off(self):
        asked = []
        with patch.object(pre, "get", side_effect=lambda url, timeout=8: asked.append(url) or b"<rss><channel/></rss>"):
            pre.fetch_source("법원", "scourt.go.kr", "회생 OR 파산")
        self.assertFalse(any("news.google.com" in u for u in asked))
        self.assertEqual(pre.SOURCE_DIAGNOSTICS["scourt.go.kr"]["rssQueries"], 0)
        self.assertIn("googleOff", pre.SOURCE_DIAGNOSTICS["scourt.go.kr"])
        # 원천 상태는 실패·확인이 아니라 '끔'(currentObservedSources에 안 센다)
        from scripts.official_source_observation import update_source_states
        obs = update_source_states(None, {"scourt.go.kr": pre.SOURCE_DIAGNOSTICS["scourt.go.kr"]}, {}, [], now=datetime.now(KST))
        self.assertEqual((obs["sources"]["rss:scourt.go.kr"]["status"], obs["offSources"], obs["currentObservedSources"], obs["unknownOrFailedSources"]),
                         ("off", ["rss:scourt.go.kr"], 0, []))


class Historical(unittest.TestCase):
    def test_google_off_accepts_empty_window_checks_and_keeps_index(self):
        now = datetime(2026, 12, 18, 10, 0, tzinfo=KST)
        with self.assertRaises(ValueError):
            hist.merge_history(None, [], [], now=now)                                           # 구글이 켜져 있으면 빈 진단은 오류
        out = hist.merge_history(None, [], [], now=now, google_off=True)
        self.assertEqual((out["status"], out["searchedWindowCountThisRun"], out["itemCount"]), (hist.STATUS, 0, 0))
        self.assertTrue(out["googleNews"].startswith("off"))
        self.assertTrue(hist.GOOGLE_OFF)


if __name__ == "__main__":
    unittest.main()
