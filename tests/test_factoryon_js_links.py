import os
import sys
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pre_scoop_radar as scout


class FactoryOnJavascriptLinks(unittest.TestCase):
    """12-13: 팩토리온 공지 목록의 href="javascript:fnSelectView('…');"를 따옴표 앞에서 끊어 읽어
    모든 공지가 같은 링크('javascript:fnSelectView(')로 묶이고 첫 건만 남았다(운영 pre_scoop.json)."""

    def test_each_javascript_notice_is_kept_with_its_own_link(self):
        day = (datetime.now(scout.KST) - timedelta(days=1)).strftime("%Y-%m-%d")
        page = (
            f'<li><a href="javascript:fnSelectView(\'1637\');">평택 드림테크일반산업단지 물류부지 처분신청공고</a><span>{day}</span></li>'
            f'<li><a href="javascript:fnSelectView(\'1638\');">구미국가산업단지 산업시설용지 처분공고</a><span>{day}</span></li>'
        )
        fetched = []

        def fake_get(url, timeout=8):
            fetched.append(url)
            return page.encode()

        with mock.patch.object(scout, "get", fake_get), mock.patch("builtins.print"):
            rows = scout.fetch_direct_factoryon()
        titles = [r["title"] for r in rows]
        # 세 목록 화면이 같은 내용을 돌려줘도 한 건씩만
        self.assertEqual(sorted(titles), ["구미국가산업단지 산업시설용지 처분공고", "평택 드림테크일반산업단지 물류부지 처분신청공고"])
        # 12-23 보안 점검: 'javascript:' 링크는 내보내지 않는다 — 그 글이 있는 목록 화면 주소 + 글마다 다른 조각(묶이지 않게)
        listing = "https://www.factoryon.go.kr/mobile/bbs/lttotNdDspsPblancList.do"
        self.assertEqual({r["url"] for r in rows}, {listing + "#fnSelectView-1637", listing + "#fnSelectView-1638"})
        self.assertFalse(any(r["url"].lower().startswith("javascript:") for r in rows))
        # 자바스크립트 링크는 상세 화면으로 받지 않는다(목록 화면 3곳만)
        self.assertEqual(len(fetched), 3)
        self.assertFalse(any(u.startswith("javascript:") for u in fetched))

    def test_link_without_an_id_still_gets_its_own_http_address(self):
        # 12-13 운영에 남은 'javascript:fnSelectView('(번호 없음)도 주소가 아니라 목록 화면 + 제목으로 만든 조각
        a = scout.factoryon_link("javascript:fnSelectView(", "가 공고", "https://www.factoryon.go.kr/mobile/main/main.do")
        b = scout.factoryon_link("javascript:fnSelectView(", "나 공고", "https://www.factoryon.go.kr/mobile/main/main.do")
        self.assertRegex(a, r"^https://www\.factoryon\.go\.kr/mobile/main/main\.do#js-[0-9a-f]{10}$")
        self.assertNotEqual(a, b)
        self.assertEqual(scout.factoryon_link('javascript:fnSelectView("1650");', "x", "https://h/l.do"), "https://h/l.do#fnSelectView-1650")

    def test_carried_over_javascript_links_no_longer_hide_the_fix_12_23(self):
        # 12-23 12:45 운영: 지난 실행 항목이 같은 제목의 새 항목을 덮어써 팩토리온 14건이 모두 옛 'javascript:' 주소로 남았다
        now = scout.datetime(2026, 12, 23, 12, 45, tzinfo=scout.KST)
        base = {"sourceName": "FACTORY ON(한국산업단지공단)", "querySite": "factoryon.go.kr", "sourceGroup": "공장·산업단지",
                "published": "2026-12-21T00:00:00+09:00", "official": True, "preScoop": True}
        listing = "https://www.factoryon.go.kr/mobile/bbs/noticeBbsList.do"
        fresh = [{**base, "title": "[신규] 문막반계일반산업단지 지원시설용지 분양 공고", "url": listing + "#fnSelectView-1643"}]
        prior = [
            {**base, "title": "[신규] 문막반계일반산업단지 지원시설용지 분양 공고", "url": "javascript:fnSelectView(1643)"},   # 새 항목이 있음 → 버림
            {**base, "title": "[처분신청] 새만금 국가산업단지 내 산업용지 매각 2차 공고", "url": "javascript:fnSelectView(1633)"},  # 새 항목 없음 → 목록 주소
            {**base, "querySite": "example.go.kr", "title": "다른 원천 공고", "url": "javascript:goView(7)"},                 # 열 수 없음 → 버림
            {**base, "title": "보통 링크 공고", "url": "https://www.factoryon.go.kr/a.do?id=1"},                              # 그대로
            {**base, "title": "오래된 공고", "url": "javascript:fnSelectView(1500)", "published": "2026-10-01T00:00:00+09:00"},  # 기간 밖 → 버림
        ]
        rows = scout.dedup_items(fresh + scout.carry_over(prior, fresh, now))
        urls = {r["title"]: r["url"] for r in rows}
        self.assertEqual(urls["[신규] 문막반계일반산업단지 지원시설용지 분양 공고"], listing + "#fnSelectView-1643")
        self.assertEqual(urls["[처분신청] 새만금 국가산업단지 내 산업용지 매각 2차 공고"], scout.FACTORYON_LIST + "#fnSelectView-1633")
        self.assertEqual(urls["보통 링크 공고"], "https://www.factoryon.go.kr/a.do?id=1")
        self.assertNotIn("다른 원천 공고", urls)
        self.assertNotIn("오래된 공고", urls)
        self.assertFalse(any(u.lower().startswith("javascript:") for u in urls.values()))

    def test_plain_links_still_dedupe_by_address(self):
        day = (datetime.now(scout.KST) - timedelta(days=1)).strftime("%Y-%m-%d")
        page = f'<li><a href="/bbs/view.do?id=7">오송 바이오산업단지 산업시설용지 분양 공고</a><span>{day}</span></li>'

        def fake_get(url, timeout=8):
            if "view.do?id=7" in url:
                return "산업시설용지 분양 공고 접수기간".encode()
            return page.encode()

        with mock.patch.object(scout, "get", fake_get), mock.patch("builtins.print"):
            rows = scout.fetch_direct_factoryon()
        self.assertEqual([r["url"] for r in rows], ["https://www.factoryon.go.kr/bbs/view.do?id=7"])
        self.assertIn("접수기간", rows[0]["summary"])


if __name__ == "__main__":
    unittest.main()
