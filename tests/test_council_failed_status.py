"""12-13: 지방의회 회의록 — 상세 실패가 많아도 목록이 왔으면 실행 전체 '실패'가 아니다(세 번 넘김 횟수가 저장돼야 한다)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_council_watch import NOW, fake, lst, row, w  # noqa: E402


class FailedStatus(unittest.TestCase):
    def test_many_detail_failures_with_lists_ok_is_partial_and_saves_tries(self):
        base, _ = fake({})
        prev = w.run(NOW, None, key="k", get=base, sleep=lambda s: None)
        lists, ids = {}, []
        for i, (term, _c, _p) in enumerate(w.TERMS):
            rows = [row(f"X{i}A", "화성시의회", "20261101"), row(f"X{i}B", "화성시의회", "20261101")]
            ids += [r["DOCID"] for r in rows]
            lists.setdefault(term, lst(*rows))
        get, calls = fake(lists, fail_detail=tuple(ids))
        doc = w.run(NOW, prev, key="k", get=get, sleep=lambda s: None)
        opened = [c for c in calls if c["displayType"] == "detail"]
        self.assertGreaterEqual(len(opened), len(w.TERMS))       # 상세 실패가 검색어 수 이상
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(doc["checks"][0]["status"], "partial")
        self.assertTrue(doc["tries"])                             # 다음 실행에 이어 셀 횟수가 남는다

    def test_all_list_queries_failing_is_still_failed(self):
        base, _ = fake({})
        prev = w.run(NOW, None, key="k", get=base, sleep=lambda s: None)

        def down(url, params=None, headers=None, timeout=None):
            raise type("ConnectionError", (Exception,), {})("x")

        doc = w.run(NOW, prev, key="k", get=down, sleep=lambda s: None)
        self.assertEqual(doc["status"], "failed")


if __name__ == "__main__":
    unittest.main()
