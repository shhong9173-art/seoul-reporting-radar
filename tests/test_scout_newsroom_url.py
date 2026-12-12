"""12-13: 회사 뉴스룸 하위 도메인(newsroom.회사.com) 글은 이미 공개된 발표다 — 단독 후보(lead)로 올리지 않는다.
정규식이 원시 문자열 안 역슬래시 두 번(r"newsroom\\.")이라 'newsroom\\.' 글자를 찾느라 하위 도메인을 못 걸렀다."""
import sys
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scoop_scout as scout

NOW = datetime(2026, 10, 18, 22, 0, tzinfo=timezone(timedelta(hours=9)))


def row(url):
    return {"title": "현대자동차 울산 공장 신규 생산중단", "summary": "현대자동차 울산 공장 생산중단",
            "published": "2026-10-18T18:00:00+09:00", "companies": ["현대차"], "url": url, "sourceName": "현대자동차"}


class NewsroomHost(unittest.TestCase):
    def leads(self, url):
        with patch.object(scout, "get", side_effect=lambda *a: b"<rss><channel /></rss>"):
            return scout.build_lead_signals([row(url)], [], NOW)

    def test_newsroom_subdomain_is_public_release(self):
        leads, diag = self.leads("https://newsroom.hyundai.com/kr/news/2026-10-18")
        self.assertEqual(leads, [])
        self.assertEqual(diag["noise"], 1)

    def test_other_url_still_reaches_lead_queue(self):
        leads, diag = self.leads("https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261018000001")
        self.assertEqual(diag["noise"], 0)

    def test_pattern(self):
        for u in ("https://newsroom.posco.com/kr/x", "https://www.lgchem.com/newsroom/1", "https://a.com/press-release/9"):
            self.assertTrue(scout.PUBLIC_RELEASE_URL_RE.search(u), u)
        self.assertFalse(scout.PUBLIC_RELEASE_URL_RE.search("https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1"))


if __name__ == "__main__":
    unittest.main()
