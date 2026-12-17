import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import law_target_probe as p  # noqa: E402


class R:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status


XML = ("<response><header><resultCode>00</resultCode><resultMsg>NORMAL</resultMsg></header><body><totalCnt>2</totalCnt>"
       "<ftc><결정문일련번호>1</결정문일련번호><사건명>가상 회사 사건</사건명><의결일자>20261201</의결일자></ftc>"
       "<ftc><결정문일련번호>2</결정문일련번호><사건명>가상 사건 둘</사건명><의결일자>20261115</의결일자></ftc></body></response>")


class Probe(unittest.TestCase):
    def test_prints_fields_counts_and_dates_only(self):
        lines = []
        p.probe(lambda url, params=None, timeout=None: R(XML), "k", "ftc", out=lines.append)
        self.assertEqual(len(lines), 1)
        self.assertIn("ftc HTTP 200 · 결과 00 NORMAL · 전체 2 · 줄 2 · 칸 결정문일련번호,사건명,의결일자 · 가장 늦은 날짜 2026-12-01, 2026-11-15", lines[0])
        p.probe(lambda url, params=None, timeout=None: R(XML), "k", "ftc", query="현대자동차", out=lines.append)
        self.assertIn("ftc(질의 5자) HTTP 200", lines[1])
        self.assertNotIn("현대자동차", lines[1])
        self.assertEqual((p.norm_day("2011.2.22."), p.norm_day("20261201"), p.norm_day("2026-12-01"), p.norm_day("0.0.0.")), ("2011-02-22", "2026-12-01", "2026-12-01", ""))
        self.assertNotIn("가상 회사", lines[0])

    def test_not_xml_and_errors(self):
        lines = []
        p.probe(lambda url, params=None, timeout=None: R("Unauthorized", 401), "k", "nlrc", out=lines.append)
        self.assertIn("nlrc HTTP 401 · XML 아님", lines[0])

        def boom(url, params=None, timeout=None):
            raise TimeoutError("x")
        p.probe(boom, "k", "ppc", out=lines.append)
        self.assertIn("ppc 예외 TimeoutError", lines[1])


if __name__ == "__main__":
    unittest.main()
