"""12-13: 국회 회의록 목록 조회가 연결 끊김이면 한 번 더 묻기(실행당 2번까지)."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import assembly_minutes_watch as w  # noqa: E402


class ConnectionError(Exception):  # requests.ConnectionError와 같은 이름
    pass


class Resp:
    def __init__(self, j):
        self._j = j

    def json(self):
        return self._j


NOW = dt.datetime(2026, 12, 13, 4, 0, tzinfo=w.KST)
EMPTY = {"RESULT": {"CODE": "INFO-200", "MESSAGE": "해당하는 데이터가 없습니다."}}


class ListRetry(unittest.TestCase):
    def run_with(self, fail_times):
        state = {"n": 0}
        waits = []

        def get(url, params=None, **_):
            state["n"] += 1
            if state["n"] <= fail_times:
                raise ConnectionError("HTTPSConnectionPool(host=open.assembly.go.kr): Connection aborted")
            return Resp(EMPTY)

        found, errors, _audits = w.meetings(get, "k", NOW, sleep=waits.append)
        return errors, waits, state["n"]

    def test_one_disconnect_is_retried(self):
        errors, waits, calls = self.run_with(1)
        self.assertEqual(errors, [])
        self.assertIn(w.LIST_RETRY_WAIT, waits)
        self.assertEqual(calls, w.LOOKBACK_DAYS + 2)   # 하루치 한 번 더 + 국정감사 1

    def test_dead_server_stops_retrying_after_budget(self):
        errors, waits, calls = self.run_with(10 ** 6)
        self.assertEqual(waits.count(w.LIST_RETRY_WAIT), w.LIST_RETRIES)
        # 12-23: 잇달아 LIST_OUTAGE_STOP번 닿지 않으면 남은 날짜는 묻지 않는다(날짜마다 오류는 그대로 남아 '실패')
        self.assertEqual(calls, w.LIST_OUTAGE_STOP + w.LIST_RETRIES)
        self.assertEqual(len(errors), w.LOOKBACK_DAYS + 1)
        self.assertTrue(all("ConnectionError" in e for e in errors[:w.LIST_OUTAGE_STOP]))
        self.assertTrue(all("건너뜀" in e for e in errors[w.LIST_OUTAGE_STOP:]))

    def test_api_error_code_is_not_retried(self):
        waits = []

        def get(url, params=None, **_):
            return Resp({"RESULT": {"CODE": "ERROR-290", "MESSAGE": "인증키가 유효하지 않습니다."}})

        _f, errors, _a = w.meetings(get, "k", NOW, sleep=waits.append)
        self.assertNotIn(w.LIST_RETRY_WAIT, waits)
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
