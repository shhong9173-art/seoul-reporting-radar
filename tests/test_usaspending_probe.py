import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import usaspending_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, text=""):
        self.status_code, self.text, self.content = status, text, text.encode()


ROW = {"Award ID": "DE-EE0099999", "Mod": "P00003", "Recipient Name": "HANWHA QCELLS GEORGIA INC", "Action Date": "2026-11-20",
       "Transaction Amount": -1500000.0, "Transaction Description": "DEOBLIGATION", "Awarding Agency": "Department of Energy", "internal_id": 1}


class UsaProbe(unittest.TestCase):
    def test_logs_shapes_not_values(self):
        lines, posts = [], []

        def get(url, headers=None, timeout=None):
            return R(200, "User-agent: *\nDisallow: /admin/\n")

        def post(url, data=None, headers=None, timeout=None):
            posts.append(json.loads(data))
            return R(200, json.dumps({"limit": 10, "results": [ROW], "page_metadata": {"page": 1, "hasNext": False}, "messages": []}))
        p.probe(get=get, post=post, out=lines.append, clock=iter(range(100)).__next__, sleep=lambda s: None, today=dt.date(2026, 12, 8))
        self.assertEqual([b["filters"]["award_type_codes"] for b in posts], [["A", "B", "C", "D"], ["02", "03", "04", "05"]] * 3)
        self.assertEqual([b["filters"]["recipient_search_text"] for b in posts], [["HANWHA"], ["HANWHA"], ["HYUNDAI"], ["LG CHEM"], ["HYUNDAI"], ["LG CHEM"]])
        self.assertEqual(posts[2]["filters"]["time_period"][0]["start_date"], "2024-12-08")
        self.assertEqual(posts[0]["filters"]["time_period"], [{"start_date": "2026-08-10", "end_date": "2026-12-08"}])
        text = "\n".join(lines)
        for v in ("HANWHA QCELLS", "DE-EE0099999", "1500000", "DEOBLIGATION"):
            self.assertNotIn(v, text)
        self.assertIn("'Action Date': '9999-99-99'", text)
        self.assertIn("'Transaction Amount': '-9999999.9'", text)

    def test_robots_block_posts_nothing(self):
        posts = []
        p.probe(get=lambda url, **k: R(200, "User-agent: *\nDisallow: /api/\n"), post=lambda *a, **k: posts.append(1),
                out=lambda s: None, clock=iter(range(100)).__next__, sleep=lambda s: None)
        self.assertEqual(posts, [])


if __name__ == "__main__":
    unittest.main()
