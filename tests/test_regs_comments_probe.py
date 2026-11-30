import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import regs_comments_probe as p  # noqa: E402


class R:
    def __init__(self, status, data=None):
        self.status_code, self._d = status, data

    def json(self):
        return self._d


class Probe(unittest.TestCase):
    def test_logs_status_and_total_only(self):
        lines, keys = [], []

        def get(url, params=None, headers=None, timeout=None):
            keys.append(params["api_key"])
            return R(500) if url.endswith("/comments") and params.get("sort") else R(200, {"meta": {"totalElements": 7}, "data": [{"x": "비밀"}]})
        rows = p.probe(get=get, out=lines.append, today=dt.date(2026, 11, 30))
        self.assertEqual(rows[0][1], "HTTP 500")
        self.assertEqual(rows[2], ("정렬 없이", "HTTP 200", 7))
        self.assertEqual(set(keys), {"DEMO_KEY"})                      # 공용 시험 열쇠만
        self.assertTrue(all("비밀" not in x for x in lines))
        self.assertEqual(len(rows), 8)  # 11-30: 문서 목록 '공개 제출물' 꼴 두 개 더함
        self.assertTrue(any("Public Submission" in r[0] for r in rows))


if __name__ == "__main__":
    unittest.main()
