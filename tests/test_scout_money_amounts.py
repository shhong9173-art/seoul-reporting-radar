import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scoop_scout as s  # noqa: E402


class MoneyAmounts(unittest.TestCase):
    def test_korean_thousands_read_as_one_amount(self):
        # 12-13: 기사 제목 '2천852억'·'1천980억'을 852억·980억으로 읽어 공시 제목 '2,852억원'과 맞추지 못했다
        self.assertEqual(s.money_amounts("포티투닷에 2천852억 투입"), s.money_amounts("타법인 주식 2,852억원 취득"))
        self.assertEqual(s.money_amounts("청주에 1천980억 투자"), {198000})
        self.assertEqual(s.money_amounts("1조5천억 수주"), s.money_amounts("1조5,000억원 공급계약"))
        self.assertEqual(s.money_amounts("3천억·4백억"), {300000, 40000})
        self.assertEqual(s.money_amounts("5천만원"), set())          # 1억 아래는 그대로 뺀다

    def test_different_jo_amounts_do_not_match(self):
        # '1조5천억'과 '1조2천억'은 둘 다 '1조'로 읽혀 같은 액수로 맞았다
        self.assertFalse(s.money_amounts("1조5천억 수주") & s.money_amounts("1조2천억 수주"))
        self.assertEqual(s.money_amounts("2조원 규모"), {2000000})

    def test_prior_coverage_matches_korean_thousands_headline(self):
        x = {"title": "HD현대일렉트릭 신규시설투자 1,980억원 증설 투자", "summary": ""}
        h = {"title": "HD현대일렉트릭, 청주 배전캠퍼스 증설에 1천980억 투자", "summary": ""}
        self.assertGreaterEqual(s.event_match_score(x, h), 0.80)


if __name__ == "__main__":
    unittest.main()
