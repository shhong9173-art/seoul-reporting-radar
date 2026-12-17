import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import press_channel_audit as p  # noqa: E402

OK = {"status": "ok"}


def item(verdict, evidence, channels=None):
    return {"verdict": verdict, "evidence": evidence, "channels": channels or {"naver": OK, "bing": OK, "google": OK}}


class Audit(unittest.TestCase):
    def test_counts_channel_only_coverage_without_names(self):
        doc = {"items": [
            item("관련 보도 있음", [{"channel": "google", "rank": 1, "title": "가상 제목"}]),
            item("관련 보도 있음", [{"channel": "naver", "rank": 1}, {"channel": "google", "rank": 1}]),
            item("관련 보도 있음", [{"channel": "bing", "rank": 1}, {"channel": "google", "rank": 0}]),
            item("미보도 후보", [{"channel": "google", "rank": 0}]),
            item("미보도 후보", [{"channel": "google", "rank": 1, "before": True}]),            # 항목 날짜 전 기사는 안 셈
            item("미확인", [{"channel": "google", "rank": 1}], {"naver": {"status": "failed"}, "bing": OK, "google": OK}),
        ]}
        a = p.audit(doc)
        self.assertEqual(a["items"], 6)
        self.assertEqual(a["onlyBy"], {"naver": 0, "bing": 1, "google": 2})
        self.assertEqual(a["allThreeOkOnlyBy"], {"naver": 0, "bing": 1, "google": 1})
        self.assertEqual(a["coveredBy"], {"google": 2, "naver+google": 1, "bing": 1})
        self.assertEqual(a["channelOk"], {"naver": 5, "bing": 6, "google": 6})
        text = p.line(a)
        self.assertNotIn("가상 제목", text)
        self.assertIn("한 채널만 찾음: naver 0 bing 1 google 2", text)

    def test_empty_doc(self):
        self.assertEqual(p.audit(None)["items"], 0)
        self.assertIn("관련 보도 근거 채널 묶음: 없음", p.line(p.audit({})))


if __name__ == "__main__":
    unittest.main()
