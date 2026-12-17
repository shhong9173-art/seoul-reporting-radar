"""미국 판결 요지: 처음 본 실행에 전문이 비어 요지를 못 뽑은 판결은 다음 실행들에서 몇 번 더 읽는다(KG스틸 26-130 '미추출')."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_litigation_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 12, 7, 50, tzinfo=KST)
TEXT = ("KG DONGBU STEEL CO., Plaintiff, v. UNITED STATES, Defendant. Slip Op. 26-130 "
        "[Sustaining the U.S. Department of Commerce's remand redetermination in the countervailing duty review.] Dated: October 20, 2026")


class R:
    def __init__(self, body):
        self.status_code, self._b, self.headers = 200, body, {}

    def json(self):
        return self._b


def row(**kw):
    return {"id": "op:11040616", "courtId": "cit", "beat": ["KG스틸"], "role": "원고", "caseName": "KG Dongbu Steel Co. v. United States",
            "holding": None, "holdingKo": None, "reading": None, "firstSeen": "2026-10-21T07:50:00+09:00", **kw}


class HoldingRetry(unittest.TestCase):
    def fake(self, text, log):
        def get(url, params=None, headers=None, timeout=None):
            log.append((url, dict(params or {})))
            return R({"results": [{"plain_text": text}]})
        return get

    def test_missing_holding_is_read_again(self):
        log = []
        rows = w.retry_holdings([row()], "t", NOW, None, w.Budget(10), get=self.fake(TEXT, log), sleep=lambda s: None)
        self.assertEqual(log, [(f"{w.CL_BASE}/opinions/", {"cluster": "11040616", "fields": "plain_text"})])
        self.assertTrue(rows[0]["holding"].startswith("Sustaining the U.S. Department of Commerce"))
        self.assertEqual(rows[0]["holdingKo"], "유지")
        self.assertEqual(rows[0]["holdingTries"], 1)

    def test_stops_after_three_tries_and_skips_this_runs_rows(self):
        log = []
        prev = {"opinions": [row(holdingTries=3)]}
        rows = [row(), row(id="op:9", firstSeen=NOW.isoformat(timespec="seconds")), row(id="cit:26-140", courtId="cit"),
                row(id="op:8", holding="Remanding x", holdingKo="재검토 환송")]
        w.retry_holdings(rows, "t", NOW, prev, w.Budget(10), get=self.fake("", log), sleep=lambda s: None)
        self.assertEqual(log, [])                       # 세 번 읽은 줄·이번 실행 새 줄·법원 목록 줄·요지 있는 줄은 안 읽음
        self.assertEqual(rows[0]["holdingTries"], 3)

    def test_empty_text_counts_a_try(self):
        log = []
        rows = w.retry_holdings([row(holdingTries=1)], "t", NOW, None, w.Budget(10), get=self.fake("", log), sleep=lambda s: None)
        self.assertEqual(len(log), 1)
        self.assertIsNone(rows[0]["holding"])
        self.assertEqual(rows[0]["holdingTries"], 2)


if __name__ == "__main__":
    unittest.main()
