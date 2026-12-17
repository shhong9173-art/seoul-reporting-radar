"""12-17: DART 020(요청 제한 초과 — 키의 하루 한도)은 다시 묻지 않는다 — 다시 물어도 안 풀리고 호출만 더 쓴다. 800·900은 그대로 다시."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dart_watch as dw  # noqa: E402
import earnings_compare as ec  # noqa: E402
import governance_watch as gw  # noqa: E402


class R:
    def __init__(self, body):
        self.body, self.status_code = body, 200

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


def counting(status):
    n = {"calls": 0}

    def get(url, params=None, headers=None, timeout=None):
        n["calls"] += 1
        return R({"status": status, "message": "가상 메시지"})
    return get, n


class RateLimit(unittest.TestCase):
    CASES = (("earnings_compare", lambda get: ec.call("list.json", {}, get=get, sleep=lambda s: None), ec.RateLimited, ec.TransientError),
             ("governance_watch", lambda get: gw.fetch("x.json", "k", "c", get=get, sleep=lambda s: None), gw.RateLimited, gw.TransientError),
             ("dart_watch", lambda get: dw.get_json({}, get=get, sleep=lambda s: None), dw.DartRateLimited, dw.TransientDartError))

    def test_020_is_asked_once_and_stays_transient(self):
        for name, call, limited, transient in self.CASES:
            get, n = counting("020")
            with self.assertRaises(limited, msg=name):
                call(get)
            self.assertEqual(n["calls"], 1, name)
            self.assertTrue(issubclass(limited, transient), name)      # 부르는 쪽은 그대로 '일시 실패(다음 실행에)'로 본다

    def test_maintenance_is_still_retried(self):
        for name, call, limited, transient in self.CASES:
            get, n = counting("800")
            with self.assertRaises(transient, msg=name):
                call(get)
            self.assertEqual(n["calls"], 3, name)


if __name__ == "__main__":
    unittest.main()
