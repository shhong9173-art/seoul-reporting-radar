import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pre_scoop_radar as scout


class FactoryOnNoticeNoise(unittest.TestCase):
    """12-12: 팩토리온 이용자 설문 안내가 '공장등록현황통계' 낱말 때문에 단서(그 외)에 올랐다."""

    def test_survey_notice_is_not_a_site_lead_but_land_sale_is(self):
        day = (datetime.now(scout.KST) - timedelta(days=1)).strftime("%Y-%m-%d")
        page = (
            f'<li><a href="/bbs/view.do?id=1">공장등록현황통계 만족도 조사 참여요청(~12.22)</a><span>{day}</span></li>'
            f'<li><a href="/bbs/view.do?id=2">평택 드림테크일반산업단지 물류부지 처분신청공고</a><span>{day}</span></li>'
        )

        def fake_get(url, timeout=8):
            if "view.do?id=1" in url:
                return "공장등록현황통계 서비스 이용 만족도 조사에 참여해 주세요".encode()
            if "view.do?id=2" in url:
                return "산업용지 처분 공고 접수기간".encode()
            return page.encode()

        with mock.patch.object(scout, "get", fake_get), mock.patch("builtins.print"):
            rows = scout.fetch_direct_factoryon()
        titles = [r["title"] for r in rows]
        self.assertNotIn("공장등록현황통계 만족도 조사 참여요청(~12.22)", titles)
        self.assertIn("평택 드림테크일반산업단지 물류부지 처분신청공고", titles)


if __name__ == "__main__":
    unittest.main()
