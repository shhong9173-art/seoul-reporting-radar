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
        blocked, unknown, known = a.audit(urls, lambda u, headers=None, timeout=None, **k: texts[u], ack, sleep=lambda s: None, out=lines.append)
        self.assertEqual(sorted(b[0] for b in blocked), ["a.example", "b.example"])
        self.assertEqual((unknown, known), (1, 1))
        self.assertTrue(any("a.example/feed (x.py) robots.txt가 막음 — claudebot ← Disallow: /" in x for x in lines))
        # 12-17: 못 읽은 호스트는 이유·쓰는 파일을 적는다(실패로 치지는 않음)
        self.assertIn("::notice title=robots-audit-unknown::c.example 서버가 답했지만 robots.txt를 안 줌(HTTP 503) — z.py", lines)

    def test_missing_intermediate_cert_is_read_with_the_watch_chain_12_17(self):
        urls = {("www.eiass.go.kr", "/searchApi"): ("https://www.eiass.go.kr/searchApi/search.do", "kr_official_watch.py")}

        class SSLError(Exception):
            pass
        seen = []

        def get(u, headers=None, timeout=None, verify=None, **k):
            seen.append((u, verify))
            if verify is None:
                raise SSLError()
            return R(200, "User-agent: *\nDisallow: /searchApi/\n")
        old = a.CHAIN_FIX["www.eiass.go.kr"]
        a.CHAIN_FIX["www.eiass.go.kr"] = lambda g: "/tmp/bundle.pem"
        self.addCleanup(a.CHAIN_FIX.__setitem__, "www.eiass.go.kr", old)
        lines = []
        blocked, unknown, known = a.audit(urls, get, [], sleep=lambda s: None, out=lines.append)
        self.assertEqual(seen, [("https://www.eiass.go.kr/robots.txt", None), ("https://www.eiass.go.kr/robots.txt", "/tmp/bundle.pem")])
        self.assertEqual([b[0] for b in blocked], ["www.eiass.go.kr"])   # 사슬을 붙여 읽은 규칙으로 판단
        self.assertEqual(unknown, 0)

    def test_unreachable_host_is_asked_once_more_and_listed_apart_12_17(self):
        urls = {("f.example", "/"): ("https://f.example/x", "f.py"), ("g.example", "/"): ("https://g.example/x", "g.py"),
                ("h.example", "/link"): ("https://h.example/link/1", "h.py")}
        calls = []

        class Timeout(Exception):
            pass

        def get(u, headers=None, timeout=None, **k):
            calls.append(u)
            if u.startswith("https://f.example") and calls.count(u) == 1:
                raise Timeout()                              # 첫 번째만 시간 초과 → 다시 물으면 읽힘
            if u.startswith(("https://g.example", "https://h.example")):
                raise Timeout()                              # 두 번 다 연결 안 됨
            return R(200, "User-agent: *\nAllow: /\n")
        lines, stats = [], {}
        ack = [{"host": "h.example", "path": "/link", "why": "화면 링크"}]
        blocked, unknown, known = a.audit(urls, get, ack, sleep=lambda s: None, out=lines.append, stats=stats)
        self.assertEqual(calls.count("https://f.example/robots.txt"), 2)
        self.assertEqual(calls.count("https://g.example/robots.txt"), 2)  # 다시 묻는 건 한 번만
        self.assertEqual((blocked, unknown, known, stats["unreachable"]), ([], 1, 1, 1))   # h.example은 확인해 둔 화면 링크뿐
        self.assertIn("::notice title=robots-audit-unreachable::g.example 연결 안 됨(Timeout — 두 번) — g.py", lines)
        self.assertFalse(any("h.example" in x or "f.example" in x for x in lines))

    def test_body_is_read_with_a_deadline_and_cap_12_18(self):
        class Slow:
            status_code, encoding = 200, "utf-8"

            def __init__(self):
                self.closed = False

            def iter_content(self, n):
                yield b"User-agent: *\n"
                yield b"Disallow: /x\n"
                while True:
                    yield b"#" * 8192            # 끝없이 흘리는 응답

            def close(self):
                self.closed = True
        r = Slow()
        t = a.body_text(r, deadline_s=5, cap=64 * 1024)
        self.assertTrue(t.startswith("User-agent: *\nDisallow: /x"))
        self.assertLessEqual(len(t), 64 * 1024 + 8192)
        self.assertTrue(r.closed)

    def test_config_files_are_read_too_12_18(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "scripts").mkdir()
            (Path(d) / "data").mkdir()
            (Path(d) / "scripts" / "w.py").write_text('A = "https://a.example/x/y"\n', encoding="utf-8")
            (Path(d) / "data" / "trade_remedy_pages.json").write_text('{"pages": [{"url": "https://b.example/list/page.aspx"}]}', encoding="utf-8")
            (Path(d) / "data" / "beat_calendar.json").write_text('{"events": [{"source": "https://c.example/news/1"}]}', encoding="utf-8")
            urls = a.collect_urls(a.source_files(Path(d)))
        self.assertEqual(sorted(urls), [("a.example", "/x"), ("b.example", "/list")])   # 출처 링크만 든 설정은 안 봄
        self.assertEqual(urls[("b.example", "/list")][1], "trade_remedy_pages.json")

    def test_local_notice_sites_are_built_into_urls_12_18(self):
        got = a.dynamic_urls()
        self.assertGreaterEqual(len(got), 30)
        self.assertTrue(all(u.endswith("/emwp/gov/mogaha/ntis/web/ofr/action/OfrAction.do") or "selectEminwonNoticeList" in u for u, _ in got))
        urls = a.collect_urls([], got + [("http://eminwon.example.kr/emwp/gov/x.do", "y.py")])
        self.assertIn(("eminwon.example.kr", "/emwp/gov"), urls)      # http 주소도 받는다
        self.assertEqual(urls[("eminwon.example.kr", "/emwp/gov")][0], "http://eminwon.example.kr/emwp/gov/x.do")

    def test_ack_file_parses_and_has_reasons(self):
        ack = json.loads(a.ACK.read_text(encoding="utf-8"))["ack"]
        self.assertTrue(ack and all(x.get("host") and x.get("why") for x in ack))


if __name__ == "__main__":
    unittest.main()
