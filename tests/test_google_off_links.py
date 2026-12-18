"""12-18: 구글 뉴스를 끈 뒤 기사 주소는 매체 원문이다 — 'https://news.google.com/'만 받던 검사가 빙·네이버 기사를 모두 버리지 않는지.

예전 시험은 구글 꼴 응답(news.google.com 링크)으로만 돌아 빙으로 바꾼 뒤 실제 빙 응답(apiclick → 매체 원문)이 버려지는 것을 못 잡았다.
여기서는 실제 빙 뉴스 RSS 꼴(이름공간 News:Source, apiclick 링크)과 매체 원문 주소로 돈다.
"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.news_rss_provider import public_article_url  # noqa: E402

KST = timezone(timedelta(hours=9))
PUB = "https://www.hankyung.com/article/2026121812345"


def bing_rss(title, when="Thu, 18 Dec 2026 01:00:00 GMT", target="https%3a%2f%2fwww.hankyung.com%2farticle%2f2026121812345"):
    return ('<rss version="2.0" xmlns:News="https://www.bing.com/news/search?q=x&amp;format=rss"><channel>'
            f"<item><title>{title}</title>"
            f"<link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;aid=&amp;tid=1&amp;url={target}&amp;c=1&amp;mkt=ko-kr</link>"
            f"<pubDate>{when}</pubDate><description>d</description><News:Source>한국경제</News:Source></item>"
            "</channel></rss>").encode("utf-8")


class PublicArticleUrl(unittest.TestCase):
    def test_publisher_and_old_google_urls_pass_unsafe_ones_do_not(self):
        for ok in (PUB, "http://www.newsis.com/view/?id=NISX1", "https://n.news.naver.com/article/009/0005775896",
                   "https://news.google.com/rss/articles/abc"):
            self.assertTrue(public_article_url(ok), ok)
        for bad in ("https://news.google.com.evil.test/x", "https://example.test/story", "https://127.0.0.1/a", "https://localhost/a",
                    "https://u:p@news.example.com/a", "file:///tmp/x", "javascript:alert(1)", "https://a.com:8080/x", "https://a.com/x y",
                    "", None, "https://" + "a" * 1200 + ".com/"):
            self.assertFalse(public_article_url(bad), bad)


class SearchResultsKeepPublisherLinks(unittest.TestCase):
    def test_patent_hunt_press_lookup(self):
        import patent_hunt as p
        found = p.press_lookup({"publicationNumber": "10-2026-0123456", "company": "현대자동차"},
                               fetch=lambda url: bing_rss("현대차 특허 10-2026-0123456 공개"))
        self.assertEqual([a["url"] for a in found["articles"]], [PUB])
        self.assertIn("검색된 기사 있음", found["status"])

    def test_patent_claim_review_news(self):
        import patent_claim_review as a
        got = a._newspaper_news("현대자동차 특허", fetch=lambda url: bing_rss("현대차 미래 기술"))
        self.assertEqual([x["url"] for x in got["articles"]], [PUB])

    def test_investigation_hunt_targeted_search(self):
        import investigation_hunt as hunt
        got = hunt.targeted_press_search({"company": "HD현대일렉트릭", "rowIdentity": ["변압기 철심공장"]},
                                         fetch=lambda _: bing_rss("HD현대일렉트릭 변압기 철심공장 투자"))
        self.assertEqual(got["titleMatchedCount"], 1)
        self.assertEqual(got["articles"][0]["url"], PUB)

    def test_domestic_recall_screen_allows_bing_and_keeps_links(self):
        import domestic_recall_screen as s
        now = datetime(2026, 10, 16, 10, 0, tzinfo=KST)
        r = s.parse_news(bing_rss("제네시스 G80 리콜", when="Thu, 15 Oct 2026 00:00:00 GMT"), now, "26V664000")
        self.assertEqual([x["indexUrl"] for x in r], [PUB])

        class Resp:
            def __init__(self, url):
                self.url = url

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def geturl(self):
                return self.url

            def read(self, n):
                return b"<rss><channel></channel></rss>"
        orig = s.urlopen
        try:
            s.urlopen = lambda req, timeout=12: Resp(req.full_url)
            self.assertTrue(s.news_query("26V664000").startswith("https://www.bing.com/news/search?"))
            self.assertTrue(s.get(s.news_query("26V664000")))                                  # 빙 뉴스 주소는 허용 목록 안
            with self.assertRaises(ValueError):
                s.get("https://news.google.com/rss/search?q=x")                                # 구글은 이제 허용 목록 밖
        finally:
            s.urlopen = orig


class StoredArticleUrlsAreRead(unittest.TestCase):
    def test_patent_editorial_desk_keeps_publisher_evidence(self):
        import patent_editorial_desk as d
        lead = {"title": "케이블 부분방전 센서", "pressCoverage": {"queries": [
            {"query": "q", "status": "hits", "articles": [{"title": "LS전선 케이블 부분방전 기술", "url": PUB},
                                                          {"title": "가짜", "url": "https://example.test/x"}]}]}}
        got = d.press_assessment(lead)
        self.assertEqual([x["url"] for x in got["articleEvidence"]], [PUB])

    def test_dart_correction_history_keeps_publisher_articles(self):
        import dart_correction_history as h
        item = {"receiptNo": "20261015000123", "published": "20261015"}
        news = {"receiptNo": "20261015000123", "pressSearchCompleted": True, "pressSearchQueries": [{"status": "hits", "articles": [
            {"title": "효성중공업 공급계약", "url": PUB, "publishedAt": "2026-09-01T18:00:00+09:00"},
            {"title": "가짜", "url": "https://example.test/x", "publishedAt": "2026-09-01T18:00:00+09:00"}]}]}
        got = h.press_index_clues(item, news)
        self.assertEqual([x["url"] for x in got["olderIndexedArticles"]], [PUB])


if __name__ == "__main__":
    unittest.main()
