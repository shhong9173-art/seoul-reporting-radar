import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scoop_scout as s  # noqa: E402


class LargeAmount(unittest.TestCase):
    def test_jo_won_counts_as_large(self):
        # 12-13: '2조원'·'1.2조원'을 숫자 2·1.2로 읽어 1000억 문턱에 못 미친다고 봤다(1조원 넘는 계약이 '큰 금액 아님')
        self.assertTrue(s.large_amount(["2조원"]))
        self.assertTrue(s.large_amount(["1.2조원", "30%"]))
        self.assertTrue(s.large_amount(["3,450억원"]))
        self.assertTrue(s.large_amount(["계약금액 1조2,345억원"]))
        self.assertFalse(s.large_amount(["850억원", "12만대", "5,000만원"]))
        self.assertFalse(s.large_amount(["2,000달러", "1000톤"]))
        self.assertFalse(s.large_amount([]))

    def test_won_amount_output_is_read_back_as_large(self):
        # won_amount가 만든 제목 금액 꼴 그대로
        self.assertEqual(s.won_amount("계약금액(원) 1,500,000,000,000"), "1.5조원")
        self.assertTrue(s.large_amount([s.won_amount("계약금액(원) 1,500,000,000,000")]))


if __name__ == "__main__":
    unittest.main()
