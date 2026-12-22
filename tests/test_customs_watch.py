import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import customs_watch as cw


def trade_row(month,amount,weight):
    return {"year":month,"expDlr":str(amount),"expWgt":str(weight),
            "impDlr":"0","impWgt":"0"}


class CustomsFetchRetryTests(unittest.TestCase):
    """12-21: hs-trends가 12-14·12-21 연속 관세청 요청에서 멈춤 — 시간 초과·연결·5xx만 한 번 다시, 까닭은 종류만(키·주소 비공개)."""
    OK = ("<response><header><resultCode>00</resultCode></header><body><items>"
          "<item><year>2026.11</year><expDlr>1</expDlr></item></items></body></response>").encode("utf-8")

    class R:
        def __init__(self, status, content=b""):
            self.status_code, self.content, self.text = status, content, content.decode("utf-8", "ignore")

    def fetch(self, answers):
        import customs
        calls, waits = [], []
        def get(url, params=None, timeout=None):
            calls.append(params)
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        return customs, calls, waits, (lambda: customs.fetch("SECRET-KEY", "8504", "202601", "202611", "", get=get, sleep=waits.append))

    def test_timeout_then_ok_is_one_retry(self):
        import requests
        customs, calls, waits, run = self.fetch([requests.ReadTimeout("https://apis.data.go.kr/...?serviceKey=SECRET-KEY"), self.R(200, self.OK)])
        self.assertEqual(run(), [{"year": "2026.11", "expDlr": "1"}])
        self.assertEqual((len(calls), waits), (2, [customs.RETRY_WAIT]))

    def test_5xx_twice_names_the_kind_without_key_or_url(self):
        customs, calls, waits, run = self.fetch([self.R(503), self.R(503)])
        with self.assertRaises(RuntimeError) as cm:
            run()
        msg = str(cm.exception)
        self.assertIn("HTTP 503 · 2번", msg)
        self.assertNotIn("SECRET-KEY", msg)
        self.assertNotIn("apis.data.go.kr", msg)
        self.assertIsNone(cm.exception.__cause__)
        self.assertEqual(len(calls), 2)

    def test_429_and_other_4xx_are_not_retried(self):
        for status in (429, 401):
            customs, calls, waits, run = self.fetch([self.R(status), self.R(200, self.OK)])
            with self.assertRaises(RuntimeError) as cm:
                run()
            self.assertIn(f"HTTP {status}", str(cm.exception))
            self.assertEqual((len(calls), waits), (1, []))

    def test_connection_error_twice_names_the_exception(self):
        import requests
        customs, calls, waits, run = self.fetch([requests.ConnectionError("x serviceKey=SECRET-KEY"), requests.ConnectionError("y")])
        with self.assertRaises(RuntimeError) as cm:
            run()
        self.assertIn("ConnectionError · 2번", str(cm.exception))
        self.assertNotIn("SECRET-KEY", str(cm.exception))


class CustomsWatchTests(unittest.TestCase):
    def test_same_month_hs_unit_value_is_not_issuer_price(self):
        def fetch(k,hs,start,end,country):
            self.assertEqual(country,"")
            self.assertEqual(hs,"8504")
            return ([trade_row("202501",100,10)] if start=="202501" else
                    [trade_row("202601",180,12)])
        result=cw.build("key","202501","202609",2026,codes=("8504",),fetch=fetch)
        v=result["items"][0]["comparison"]
        self.assertEqual(v["comparableMonths"],["01"])
        self.assertEqual(v["totals"]["exportValueYoYPercent"],80.0)
        self.assertEqual(v["totals"]["exportWeightYoYPercent"],20.0)
        self.assertEqual(v["totals"]["unitValueYoYPercent"],50.0)
        self.assertIn("특정 기업",result["items"][0]["scopeWarning"])

    def test_calls_are_paced_and_a_dropped_category_is_asked_once_more_12_22(self):
        # 12-14·12-21: 품목 추세가 4개 품목×3구간을 쉬지 않고 부르다 연결이 끊겨(15초 뒤 다시도 끊김) 통째로 멈췄다
        import customs
        calls,waits=[],[]
        def fetch(k,hs,start,end,country):     # 둘째 호출(8504 둘째 구간)만 끊김 — 30초 뒤 그 품목을 처음부터 다시
            calls.append((hs,start))
            if len(calls)==2:
                raise RuntimeError("관세청 통계 HTTP/네트워크 요청 실패 (ConnectionError · 2번 · 인증키·URL 비공개)")
            return [trade_row("202501",100,10)] if start=="202501" else [trade_row("202601",180,12)]
        result=cw.build("key","202501","202609",2026,codes=("8504","8544"),fetch=fetch,sleep=waits.append)
        self.assertEqual([x["hs4"] for x in result["items"]],["8504","8544"])
        self.assertEqual(waits,[cw.CALL_PAUSE,cw.CATEGORY_RETRY_WAIT,cw.CALL_PAUSE,cw.CALL_PAUSE,cw.CALL_PAUSE])
        self.assertEqual(calls,[("8504","202501"),("8504","202601"),("8504","202501"),("8504","202601"),("8544","202501"),("8544","202601")])
        # 다시 불러도 끊기면 전과 같이 전체 중단(이전 결과 유지)
        def down(*a):
            raise RuntimeError("관세청 통계 HTTP/네트워크 요청 실패 (ConnectionError · 2번 · 인증키·URL 비공개)")
        waits.clear()
        with self.assertRaises(RuntimeError):
            cw.build("key","202501","202609",2026,codes=("8504",),fetch=down,sleep=waits.append)
        self.assertEqual(waits,[cw.CATEGORY_RETRY_WAIT])

    def test_missing_months_reported_not_filled_with_zero(self):
        with self.assertRaises(ValueError):
            cw.build("key","202501","202609",2026,codes=("8504",),
                     fetch=lambda *args:[trade_row("202601",80,10)])

    def test_official_yyyy_dot_mm_label_and_total_row(self):
        rows=[trade_row("2025.01",100,10),trade_row("2026.01",180,12),
              {"year":"총계","expDlr":"999999"}]
        totals=cw.aggregate(rows,"202501","202609")
        self.assertEqual(set(totals),{"202501","202601"})
        self.assertEqual(totals["202601"]["수출금액(달러)"],180)

    def test_missing_fields_fail_closed(self):
        with self.assertRaises(ValueError):
            cw.aggregate([{"year":"202601","expDlr":"80"}],"202501","202609")

    def test_invalid_month_and_outside_window_fail(self):
        for month in ("202699","bad","202401"):
            with self.subTest(month=month),self.assertRaises(ValueError):
                cw.aggregate([trade_row(month,10,3)],"202501","202609")

    def test_no_key_does_not_create_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out.json"
            with patch.dict(os.environ,{"CUSTOMS_API_KEY":""}), \
                 patch.object(sys,"argv",["customs_watch.py","--output",str(p)]):
                cw.main()
            self.assertFalse(p.exists())

    def test_previous_full_calendar_month(self):
        self.assertEqual(cw.last_complete_month(datetime(2026,10,13)),"202609")
        self.assertEqual(cw.last_complete_month(datetime(2026,1,13)),"202512")

    def test_out_of_scope_code_excluded(self):
        with self.assertRaises(ValueError):
            cw.build("key","202501","202609",2026,codes=("0101",))

if __name__=="__main__":
    unittest.main()
