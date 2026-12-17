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
        self.assertEqual(a["onlyBy"], {"naver": 0, "bing": 1, "google": 1})                 # '관련 보도 있음' 판정만 센다
        self.assertEqual(a["allThreeOkOnlyBy"], {"naver": 0, "bing": 1, "google": 1})
        self.assertEqual(a["coveredBy"], {"google": 1, "naver+google": 1, "bing": 1})
        self.assertEqual(a["channelOk"], {"naver": 5, "bing": 6, "google": 6})
        text = p.line(a)
        self.assertNotIn("가상 제목", text)
        self.assertIn("한 채널만 찾음: naver 0 bing 1 google 1", text)

    def test_stored_evidence_without_rank_uses_why_12_17(self):
        # 저장된 근거에는 rank가 없다 — why 글로 약한 근거(본문에만·다른 건)를 가른다
        doc = {"items": [
            item("관련 보도 있음", [{"channel": "google", "why": "제목에 회사·낱말(가상) — 동일 사건 미확정"},
                                  {"channel": "naver", "why": "본문에만 회사·낱말(가상) — 제목 불일치, 같은 사건 가능성 낮음"}]),
            item("관련 보도 있음", [{"channel": "bing", "why": "같은 수치·단위·기간 및 사건 낱말(가상) — 동일 사건 최종 확인 필요"}]),
            item("미보도 후보", [{"channel": "google", "why": "제목에 회사·낱말(가상)이 있으나 가상 없음 — 다른 사업장·다른 건 기사일 수 있음"}]),
        ]}
        a = p.audit(doc)
        self.assertEqual(a["onlyBy"], {"naver": 0, "bing": 1, "google": 1})
        self.assertEqual(a["coveredBy"], {"google": 1, "bing": 1})

    def test_empty_doc(self):
        self.assertEqual(p.audit(None)["items"], 0)
        self.assertIn("관련 보도 근거 채널 묶음: 없음", p.line(p.audit({})))


if __name__ == "__main__":
    unittest.main()
