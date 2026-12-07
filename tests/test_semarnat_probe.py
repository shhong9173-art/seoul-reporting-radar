import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import semarnat_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, text="", content=None):
        self.status_code, self.text = status, text
        self.content = content if content is not None else text.encode()
        self.headers = {"Content-Type": "application/pdf" if content else "text/html"}


class SemarnatProbe(unittest.TestCase):
    def test_list_then_latest_pdf_counts_only(self):
        lines, got = [], []
        page = ('<a href="https://sinat.semarnat.gob.mx:8443/Gacetas/archivos2026/gaceta_0044-26.pdf">44</a>'
                '<a href="/Gacetas/archivos2026/gaceta_0045-26.pdf">45</a><a href="/Gacetas/archivos2025/gaceta_0050-25.pdf">x</a>')

        def get(url, headers=None, timeout=None):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(404)
            if url.endswith(p.LIST_PATH):
                return R(200, page)
            return R(200, content=b"%PDF-not-really")
        p.pdf_stats = lambda content: {"pages": 3, "beatLines": 1}
        p.probe(get=get, out=lines.append, clock=iter(range(100)).__next__, sleep=lambda s: None, year=2026)
        self.assertEqual(got[-1], "https://sinat.semarnat.gob.mx:8443/Gacetas/archivos2026/gaceta_0045-26.pdf")
        self.assertTrue(any("2026년 2 · 가장 큰 번호 45" in x for x in lines))
        self.assertTrue(any("'beatLines': 1" in x for x in lines))

    def test_robots_block_stops(self):
        got = []
        p.probe(get=lambda url, **k: got.append(url) or R(200, "User-agent: *\nDisallow: /\n"), out=lambda s: None,
                clock=iter(range(100)).__next__, sleep=lambda s: None, year=2026)
        self.assertEqual(len(got), 1)


if __name__ == "__main__":
    unittest.main()
