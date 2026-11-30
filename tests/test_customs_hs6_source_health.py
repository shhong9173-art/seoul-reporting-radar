import os
import sys
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import customs_hs6 as hs

KST=timezone(timedelta(hours=9))
NOW=datetime(2026,10,19,14,0,tzinfo=KST)

class CustomsHealthTests(unittest.TestCase):
    def test_outage_does_not_mean_zero_trade(self):
        state=hs.source_health(at=NOW,attempted=True,success=False,
                               error=RuntimeError("private-token-and-provider-url"))
        self.assertEqual(state["status"],"official_hs6_request_failed")
        self.assertEqual(state["upstreamErrorType"],"RuntimeError")
        self.assertFalse(state["newSnapshotVerified"])
        self.assertFalse(state["zeroRowsProvesNoTrade"])
        self.assertNotIn("private-token",str(state))
        self.assertEqual(state["confirmedScoops"],0)

    def test_missing_key_does_not_claim_success(self):
        state=hs.source_health(at=NOW,attempted=False,success=False)
        self.assertEqual(state["status"],"official_hs6_key_missing")
        self.assertFalse(state["sourceComplete"])

    def test_failing_producer_writes_health_and_leaves_previous_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=root/"hs.json"
            health=root/"health.json"
            old.write_text('{"status":"verified_hs6_country_trade_only","generatedAt":"2026-10-17T17:33:05+09:00"}',encoding="utf-8")
            before=old.read_bytes()
            with patch.dict(os.environ,{"CUSTOMS_API_KEY":"secret-value"}),patch.object(
                hs,"verify_dataset",side_effect=RuntimeError("secret-value network down")
            ),patch.object(sys,"argv",["customs_hs6.py","--out",str(old),
                                      "--health",str(health)]):
                with self.assertRaises(SystemExit) as exception:
                    hs.main()
            self.assertEqual(exception.exception.code,1)
            self.assertEqual(old.read_bytes(),before)
            result=json.loads(health.read_text(encoding="utf-8"))
            self.assertEqual(result["status"],"official_hs6_request_failed")
            self.assertFalse(result["newSnapshotVerified"])
            self.assertNotIn("secret-value",health.read_text(encoding="utf-8"))

    def test_good_producer_writes_current_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"hs.json"
            health=Path(tmp)/"health.json"
            sample={"status":"verified_hs6_country_trade_only","items":[{"hs6":"850423"}]}
            with patch.dict(os.environ,{"CUSTOMS_API_KEY":"secret"}),patch.object(
                hs,"verify_dataset",return_value=sample
            ),patch.object(sys,"argv",["customs_hs6.py","--out",str(target),
                                      "--health",str(health)]):
                hs.main()
            self.assertEqual(json.loads(target.read_text())["items"][0]["hs6"],"850423")
            self.assertTrue(json.loads(health.read_text())["newSnapshotVerified"])

if __name__=="__main__":
    unittest.main()


class Hs6MonthlyDataset(unittest.TestCase):
    def test_monthly_values_kept_and_one_failed_code_does_not_drop_others(self):
        def fetch(key, code, begin, finish, country):
            if code == "290243":
                raise ValueError("provider error")
            rows, cur = [], begin
            while cur <= finish:
                rows.append({"year": f"{cur[:4]}.{cur[4:]}", "expDlr": "1000", "expWgt": "10", "impDlr": "200", "impWgt": "2"})
                y, m = int(cur[:4]), int(cur[4:]) + 1
                cur = f"{y + (m > 12)}{(m - 1) % 12 + 1:02d}"
            return rows
        d = hs.verify_dataset("k", "202401", "202610", 2026, fetch=fetch, sleep=lambda s: None)
        codes = [x["hs6"] for x in d["items"]]
        self.assertNotIn("290243", codes)
        self.assertEqual(d["failed"], [{"hs6": "290243", "label": "파라자일렌", "errorType": "ValueError"}])
        x = next(i for i in d["items"] if i["hs6"] == "721633")
        self.assertTrue(x["watchImport"])
        self.assertEqual(x["team"], "철강·비철")
        self.assertEqual(x["monthly"]["202610"], {"exportUsd": "1000", "exportKg": "10", "importUsd": "200", "importKg": "2"})
        self.assertEqual(len(x["monthly"]), 34)
        self.assertEqual(x["byCountry"]["CN"]["monthly"]["202610"]["importUsd"], "200")   # 중국산 수입 따로(12-01)
        e = next(i for i in d["items"] if i["hs6"] == "854460")              # 미국향 따로(12-01)
        self.assertEqual(e["byCountry"]["US"]["monthly"]["202610"]["exportUsd"], "1000")

    def test_transient_runtime_error_is_retried_once(self):
        calls = {}
        def fetch(key, code, begin, finish, country):
            calls[code] = calls.get(code, 0) + 1
            if code == "853720" and calls[code] == 1:
                raise RuntimeError("관세청 통계 HTTP/네트워크 요청 실패")
            if code == "390120":
                raise RuntimeError("관세청 API 오류")
            return [{"year": f"{y}.{m:02d}", "expDlr": "1", "expWgt": "1", "impDlr": "1", "impWgt": "1"} for y in (2025, 2026) for m in range(1, 11)
                    if begin <= f"{y}{m:02d}" <= finish]
        d = hs.verify_dataset("k", "202501", "202610", 2026, fetch=fetch, sleep=lambda s: None)
        self.assertIn("853720", [x["hs6"] for x in d["items"]])          # 두 번째에 읽힘
        self.assertEqual([f["hs6"] for f in d["failed"]], ["390120"])     # 두 번 다 실패
        self.assertEqual(calls["390120"], 2)                              # 첫 조각에서 실패 × 두 번

    def test_all_codes_failing_is_an_error(self):
        def fetch(*a):
            raise ValueError("down")
        with self.assertRaises(ValueError):
            hs.verify_dataset("k", "202401", "202610", 2026, fetch=fetch)
