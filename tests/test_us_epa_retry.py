"""US EPA watch: one retry after a server error or dropped connection, and the failure reason in the public log line."""
import datetime as dt
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import us_epa_watch as w  # noqa: E402
from test_us_epa_watch import BASE, NOW, R, zipped  # noqa: E402


class Seq:
    def __init__(self, *answers):
        self.answers, self.urls = list(answers), []

    def __call__(self, url, **kw):
        if url == w.DATA:
            self.urls.append(url)
            a = self.answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        return R(200, b'{"Results": []}')


# 12-17: 둘째 원천(EPA 시험 차량 목록)은 이 시험의 관심 밖 — 정상으로 두고 fueleconomy.gov 다시 받기만 본다
TC_OK = ([], {}, {}, {"source": w.TESTCAR_SOURCE, "status": "ok", "read": [], "new": 0})
TC_FAIL = ([], {}, {}, {"source": w.TESTCAR_SOURCE, "status": "failed", "error": "HTTP 503"})


@patch.object(w, "test_cars", return_value=TC_OK)
class EpaRetry(unittest.TestCase):
    def test_server_error_then_ok_is_complete(self, _tc):
        waits = []
        get = Seq(R(503), R(200, zipped(BASE)))
        doc = w.run(now=NOW, previous=None, get=get, sleep=waits.append)
        self.assertEqual((doc["status"], doc["checks"][0]["rows"]), ("complete", 2))
        self.assertEqual((len(get.urls), waits), (2, [w.DATA_RETRY_WAIT]))

    def test_dropped_connection_then_ok(self, _tc):
        get = Seq(ConnectionError("reset"), R(200, zipped(BASE)))
        doc = w.run(now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual(doc["status"], "complete")

    def test_not_found_is_not_retried(self, _tc):
        get = Seq(R(404), R(200, zipped(BASE)))
        with patch.object(w, "test_cars", return_value=TC_FAIL):      # 두 원천 모두 실패면 failed(저장 안 함)
            doc = w.run(now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["status"], doc["checks"][0]["error"], len(get.urls)), ("failed", "HTTP 404", 1))
        get = Seq(R(404), R(200, zipped(BASE)))
        doc = w.run(now=NOW, previous=None, get=get, sleep=lambda s: None)   # 시험 목록이 정상이면 부분(12-17)
        self.assertEqual((doc["status"], doc["checks"][0]["error"]), ("partial", "HTTP 404"))

    def test_two_failures_keep_last_reason(self, _tc):
        get = Seq(R(503), R(502))
        with patch.object(w, "test_cars", return_value=TC_FAIL):
            doc = w.run(now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["status"], doc["checks"][0]["error"]), ("failed", "HTTP 502"))

    def test_log_line_names_the_failure(self, _tc):
        doc = {"status": "failed", "checks": [{"source": "x", "status": "failed", "error": "HTTP 503"}, {"status": "ok", "models": 34}],
               "vehicles": [], "vpicModels": []}
        out = io.StringIO()
        with patch.object(w, "run", return_value=doc), patch.dict("os.environ", {"MCP_ACCESS_TOKEN": ""}), redirect_stdout(out):
            w.main()
        self.assertIn("EPA 파일 실패(HTTP 503)", out.getvalue())
        self.assertNotIn("행 None", out.getvalue())


if __name__ == "__main__":
    unittest.main()
