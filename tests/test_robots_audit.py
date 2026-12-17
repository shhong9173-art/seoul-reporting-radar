import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import robots_audit as a  # noqa: E402


class R:
    def __init__(self, status=200, text=""):
        self.status_code, self.text = status, text


class Audit(unittest.TestCase):
    def test_collects_one_url_per_host_and_path_prefix(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.py"
            f.write_text('A = "https://a.example/list/page.do"\nB = "https://a.example/list/other.do"\nC = "https://github.com/x/y"\n'
                         'D = "https://b.example/"\n', encoding="utf-8")
            urls = a.collect_urls([str(f)])
        self.assertEqual(sorted(urls), [("a.example", "/list"), ("b.example", "/")])

    def test_blocked_unknown_and_acknowledged(self):
        urls = {("a.example", "/feed"): ("https://a.example/feed/", "x.py"), ("b.example", "/list"): ("https://b.example/list/x", "y.py"),
                ("c.example", "/"): ("https://c.example/", "z.py"), ("d.example", "/api"): ("https://d.example/api/v1", "w.py"),
                ("e.example", "/"): ("https://e.example/", "v.py")}
        texts = {"https://a.example/robots.txt": R(200, "User-agent: ClaudeBot\nDisallow: /\n"),
                 "https://b.example/robots.txt": R(200, "User-agent: *\nAllow: /\nDisallow: /list\n"),     # 3.12는 허용, RFC는 막음
                 "https://c.example/robots.txt": R(503),
                 "https://d.example/robots.txt": R(200, "User-agent: *\nDisallow: /\n"),
                 "https://e.example/robots.txt": R(404)}
        lines = []
        ack = [{"host": "d.example", "path": "/api", "why": "공식 API"}]
        blocked, unknown, known = a.audit(urls, lambda u, headers=None, timeout=None: texts[u], ack, sleep=lambda s: None, out=lines.append)
        self.assertEqual(sorted(b[0] for b in blocked), ["a.example", "b.example"])
        self.assertEqual((unknown, known), (1, 1))
        self.assertTrue(any("a.example/feed (x.py) robots.txt가 막음 — claudebot ← Disallow: /" in x for x in lines))
        # 12-17: 못 읽은 호스트는 이유·쓰는 파일을 적는다(실패로 치지는 않음)
        self.assertIn("::notice title=robots-audit-unknown::c.example robots.txt 못 읽음(HTTP 503) — z.py", lines)

    def test_ack_file_parses_and_has_reasons(self):
        ack = json.loads(a.ACK.read_text(encoding="utf-8"))["ack"]
        self.assertTrue(ack and all(x.get("host") and x.get("why") for x in ack))


if __name__ == "__main__":
    unittest.main()
