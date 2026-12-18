"""Offline tests for the five independent Customs statistical API collectors."""
import sys
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import customs_five as cf

KST = timezone(timedelta(hours=9))


def fake_fetch(key, route, params):
    assert key == "placeholder"
    year = params["strtYymm"][:4]
    month = params["strtYymm"]
    amount = "18000000" if year == "2026" else "12000000"
    flow = "수출" if params.get("imexTpcd", "1") == "1" else "수입"
    if route.startswith("sidoitemtrade/"):
        return [{"priodTitle": year, "hsSgn": "87", "korePrlstNm": "자동차 등",
                 "expUsdAmt": amount, "impUsdAmt": "1000000"},
                {"priodTitle": "총계", "expUsdAmt": "999999999", "impUsdAmt": "999999999"}]
    if route.startswith("kindtrade/"):
        return [{"year": month, "statCd": "A" if flow == "수출" else "11",
                 "statCdCntnKor1": "일반수출" if flow == "수출" else "일반수입",
                 "impexp": flow, "dlr": amount, "wgt": "120",
                 "cnt": "1", "won": "360000000"},
                {"year": "총계", "statCd": "-", "statCdCntnKor1": "-",
                 "impexp": flow, "dlr": "999999999"}]
    if route.startswith(("nnewtempertrade/", "newtempertrade/", "ntempertrade/")):
        code = "4Z001" if route.startswith("ntempertrade/") else "23050102"
        country = params.get("cntyCd", "US")
        return [{"year": year + "." + month[4:], "impexp": flow,
                 "statCd": country, "statCdCntnKor1": "미국",
                 "godsCd": code, "godsKor": "자동차 관련 부품", "dlr": amount, "wgt": "100"}]
    raise AssertionError(route)


class CustomsFiveTests(unittest.TestCase):
    def test_release_cutoff_not_future_month(self):
        self.assertEqual(cf.month_for(datetime(2026, 10, 13, tzinfo=KST)), "202608")
        self.assertEqual(cf.month_for(datetime(2026, 10, 16, tzinfo=KST)), "202609")
        self.assertEqual(cf.month_for(datetime(2027, 1, 13, tzinfo=KST)), "202611")

    def test_no_key(self):
        with self.assertRaises(ValueError):
            cf.build("", fetcher=fake_fetch)

    def test_all_five_independent_and_month_yoy(self):
        d = cf.build("placeholder", now=datetime(2026, 10, 13, tzinfo=KST), fetcher=fake_fetch)
        self.assertEqual(d["period"], "202608")
        self.assertEqual(len(d["services"]), 5)
        self.assertEqual({s["id"] for s in d["services"]}, set(cf.SERVICES))
        for s in d["services"]:
            self.assertGreater(s["rawRecordsCurrent"], 0)
            self.assertGreater(len(s["rows"]), 0)
            self.assertTrue(all(r["previousMonth"] == "202508" for r in s["rows"]))
            self.assertTrue(all(r["comparisonStatus"] == "전년 동일 월·동일 분류" for r in s["rows"]))
            self.assertTrue(all("company" not in r for r in s["rows"]))
        region = next(x for x in d["services"] if x["id"] == "regional")
        self.assertEqual(region["unit"], "천 달러")
        self.assertEqual(len(region["rows"]), 6)
        new = next(x for x in d["services"] if x["id"] == "newtemper")
        self.assertEqual(new["unit"], "달러")
        self.assertEqual(new["rows"][0]["market"], "전 국가 집계")

    def test_regional_total_excluded_and_scope(self):
        source = fake_fetch("placeholder", "sidoitemtrade/getSidoitemtradeList",
                            {"strtYymm": "202608", "endYymm": "202608", "sidoCd": "31"})
        converted = cf.convert("regional", "202608", "", "31", source)
        self.assertEqual(len(converted), 2)
        self.assertEqual(converted[0][0], "87")
        bad = [dict(source[0], priodTitle="2025")]
        with self.assertRaises(ValueError):
            cf.convert("regional", "202608", "", "31", bad)

    def test_source_code_and_direction_guard(self):
        bad = [{"year": "2026.08", "impexp": "수입", "statCd": "US",
                "godsCd": "23050102", "godsKor": "자동차", "dlr": "20"}]
        with self.assertRaises(ValueError):
            cf.convert("newtemper_country", "202608", "1", "US", bad)
        bad[0]["impexp"] = "수출"
        bad[0]["statCd"] = "JP"
        with self.assertRaises(ValueError):
            cf.convert("newtemper_country", "202608", "1", "US", bad)

    def test_missing_previous_never_zero(self):
        current = {("23050102", "미국", "수출"): ("자동차 관련 부품", cf.Decimal("200"))}
        result = cf.compare("newtemper_country", current, {}, "202608")
        self.assertIsNone(result["rows"][0]["previous"])
        self.assertIsNone(result["rows"][0]["changePercent"])

    def test_duplicate_per_identity_raises(self):
        rows = [("A", "일반수출", "전국", "수출", cf.Decimal(12))] * 2
        with self.assertRaises(ValueError):
            cf.aggregate("kind", rows)

    def test_no_raw_key_exposed_when_http_error(self):
        import requests
        with patch.object(cf.requests, "get", side_effect=requests.ConnectTimeout("url=SECRET")):
            with self.assertRaisesRegex(RuntimeError, "인증키 및 URL 비공개") as e:
                cf.safe_fetch("SECRET", "kindtrade/getKindtradeList", {}, sleep=lambda s: None)
        self.assertNotIn("SECRET", str(e.exception))
        self.assertIn("ConnectTimeout, 3번 시도", str(e.exception))

    def test_retry_only_transient_failures_12_18(self):
        import requests

        class R:
            def __init__(self, code, content=b"<response><header><resultCode>00</resultCode></header><body><items><item><a>1</a></item></items></body></response>"):
                self.status_code, self.content = code, content
        waits = []
        # 시간 초과 한 번 뒤 성공 — 다시 묻는다
        with patch.object(cf.requests, "get", side_effect=[requests.ReadTimeout("x"), R(200)]) as g:
            self.assertEqual(cf.safe_fetch("k", "r", {}, sleep=waits.append), [{"a": "1"}])
        self.assertEqual((g.call_count, waits), (2, [5]))
        # 5xx는 세 번까지
        with patch.object(cf.requests, "get", return_value=R(503)) as g:
            with self.assertRaisesRegex(RuntimeError, r"HTTP 503, 3번 시도"):
                cf.safe_fetch("k", "r", {}, sleep=lambda s: None)
        self.assertEqual(g.call_count, 3)
        # 호출 제한(429)·요청 오류(4xx)는 다시 부르지 않는다
        for code in (429, 400):
            with patch.object(cf.requests, "get", return_value=R(code)) as g:
                with self.assertRaisesRegex(RuntimeError, f"HTTP {code}"):
                    cf.safe_fetch("k", "r", {}, sleep=lambda s: None)
            self.assertEqual(g.call_count, 1)
        # XML이 아니면 바이트 수만
        with patch.object(cf.requests, "get", return_value=R(200, b"<html>SECRET")):
            with self.assertRaisesRegex(RuntimeError, "XML 아님") as e:
                cf.safe_fetch("SECRET", "r", {}, sleep=lambda s: None)
        self.assertNotIn("SECRET", str(e.exception))

    def test_one_failed_service_keeps_others_and_previous_12_18(self):
        def flaky(key, route, params):
            if route.startswith("nnewtempertrade/") and params.get("cntyCd") == "US":
                raise RuntimeError("관세청 XML/API 수신 실패(ReadTimeout, 3번 시도 · 인증키 및 URL 비공개)")
            return fake_fetch(key, route, params)
        now = datetime(2026, 10, 13, tzinfo=KST)
        old = cf.build("placeholder", now=now, fetcher=fake_fetch)
        old_item = next(x for x in old["services"] if x["id"] == "newtemper_country")
        d = cf.build("placeholder", now=now, fetcher=flaky, previous=old)
        self.assertEqual([x["id"] for x in d["services"]], list(cf.SERVICES))
        kept = next(x for x in d["services"] if x["id"] == "newtemper_country")
        self.assertEqual(kept["rows"], old_item["rows"])                                   # 직전 결과 그대로
        self.assertIn("ReadTimeout", kept["staleReason"])
        self.assertEqual(kept["stalePeriod"], old_item["period"])
        self.assertIn("newtemper_country", d["failedServices"])
        self.assertNotIn("staleReason", next(x for x in d["services"] if x["id"] == "kind"))
        # 직전 결과가 없으면 그 통계는 빠진다(0건이 아니라 미확인 — failedServices)
        d2 = cf.build("placeholder", now=now, fetcher=flaky)
        self.assertNotIn("newtemper_country", [x["id"] for x in d2["services"]])
        self.assertIn("newtemper_country", d2["failedServices"])

    def test_missing_preceding_year_does_not_publish(self):
        def missing_prior(key, route, params):
            if params["strtYymm"].startswith("2025"):
                return []
            return fake_fetch(key, route, params)
        with self.assertRaises(ValueError):
            cf.build("placeholder", now=datetime(2026, 10, 13, tzinfo=KST),
                     fetcher=missing_prior)


if __name__ == "__main__":
    unittest.main()
