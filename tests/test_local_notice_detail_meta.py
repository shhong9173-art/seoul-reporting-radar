"""지자체 고시·공고 상세: 본문 앞부분에서 게시판 칸(담당부서·담당자 이름·전화·등록일·고시공고구분)과 첨부 파일 이름을 뺀다.
12-12 운영: 울산 남구 상세 본문이 「담당부서 : 건설과 담당자 : (이름) (052-…) 등록일 : … 공고문.xlsx 고시공고구분 : …」로 시작했다."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_local_notice_watch as w  # noqa: E402

TITLE = "도로점용 허가 공고(현대자동차 울산공장 진입로)"
NAMGU_DETAIL = ('<html><body><table><tr><th>제목</th><td>' + TITLE + '</td></tr></table>'
                '<div>담당부서 : 건설과</div><div>담당자 : 홍길동 (052-000-0000)</div><div>등록일 : 2026-11-23</div>'
                '<div>공고문.xlsx</div><div>고시공고구분 : 공고(일반공고)</div>'
                '<div>고시공고번호 : 울산광역시 남구 공고 제2026-2027호</div>'
                '<div>「도로법」 제61조에 따라 다음과 같이 도로점용 허가 사항을 공고합니다.</div>'
                '<a href="#">목록보기</a></body></html>')


class DetailMetaTest(unittest.TestCase):
    def test_parse_detail_drops_board_fields_keeps_notice_number(self):
        d = w.parse_detail(NAMGU_DETAIL, TITLE)
        body = d["body"]
        self.assertTrue(body.startswith("고시공고번호 : 울산광역시 남구 공고 제2026-2027호"), body)
        self.assertIn("도로점용 허가 사항을 공고합니다", body)
        for noise in ("담당부서", "담당자", "홍길동", "052-000-0000", "등록일", "고시공고구분", "공고문.xlsx"):
            self.assertNotIn(noise, body)
        self.assertEqual(d["files"], ["공고문.xlsx"])  # 파일 이름은 files 칸에 그대로

    def test_browser_detail_same(self):
        d = w.browser_detail({"title": TITLE, "body": "담당부서 : 건설과 담당자 : 홍길동 (052-000-0000) 등록일 : 2026-11-23 "
                              "공고문.xlsx 고시공고구분 : 공고(일반공고) 고시공고번호 : 남구 공고 제2026-2027호 본문입니다."})
        self.assertNotIn("홍길동", d["body"])
        self.assertNotIn("052-000-0000", d["body"])
        self.assertTrue(d["body"].startswith("고시공고번호"), d["body"])

    def test_plain_body_untouched(self):
        text = "우리 군 온산읍 원산리 892번지 일원 상 공장 용도의 건축공사에 대하여 공고합니다."
        self.assertEqual(w.body_text([text]), text)


if __name__ == "__main__":
    unittest.main()
