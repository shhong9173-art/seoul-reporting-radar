import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import cn_exchange_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, text=""):
        self.status_code, self.text, self.content = status, text, text.encode()


class Probe(unittest.TestCase):
    def test_robots_blocks_all_only_for_star_group(self):
        self.assertTrue(p.blocks_all("User-agent: *\nDisallow: /\n"))
        self.assertFalse(p.blocks_all("User-agent: *\nDisallow: /admin\n"))
        self.assertFalse(p.blocks_all("User-agent: Baiduspider\nDisallow: /\n\nUser-agent: *\nDisallow:\n"))
        self.assertTrue(p.blocks_all("User-agent: Googlebot\nUser-agent: *\nDisallow: /  # 전부\n"))
        self.assertIsNone(p.blocks_all(None))

    def test_probe_logs_status_only_and_survives_errors(self):
        lines = []

        def get(url, headers=None, timeout=None, allow_redirects=True):
            if "kepco" in url:
                raise type("ConnectTimeout", (Exception,), {})("x")
            return R(200, "User-agent: *\nDisallow: /\n") if url.endswith("robots.txt") else R(200, "<html>본문</html>")
        rows = p.probe(get=get, out=lines.append, clock=iter(range(100)).__next__)
        self.assertEqual(len(rows), len(p.SITES))
        self.assertEqual(rows[-1]["home"], "ConnectTimeout")
        self.assertTrue(rows[0]["robotsBlocksAll"])
        self.assertEqual(rows[0]["home"], "robots.txt가 막아 안 엶")      # robots.txt가 전부 막으면 첫 화면을 열지 않는다
        self.assertTrue(all("본문" not in x for x in lines))          # 응답 본문은 로그에 안 남긴다
        rows2 = p.probe(get=get, out=lines.append, clock=iter(range(100)).__next__, sites=p.TRADE_SITES)
        self.assertEqual(len(rows2), len(p.TRADE_SITES))


if __name__ == "__main__":
    unittest.main()
