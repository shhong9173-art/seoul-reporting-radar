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

        def get(url, headers=None, timeout=None, stream=False):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(404)
            if "gaceta_0046" in url:
                return R(404)
            if url.endswith(p.LIST_PATH):
                return R(200, page)
            return R(200, content=b"%PDF-not-really")
        p.pdf_stats = lambda content: {"pages": 3, "beatLines": 1, "heads": ["No. ENTIDAD MUNICIPIO CVE. PROYECTO PROMOVENTE"]}
        p.probe(get=get, out=lines.append, clock=iter(range(100)).__next__, sleep=lambda s: None, year=2026)
        self.assertEqual(got[-2:], ["https://sinat.semarnat.gob.mx:8443/Gacetas/archivos2026/gaceta_0045-26.pdf",
                                    "https://sinat.semarnat.gob.mx:8443/Gacetas/archivos2026/gaceta_0046-26.pdf"])   # 받은 뒤 위 번호(404)까지
        self.assertTrue(any("2026년 2 · 가장 큰 번호 45" in x for x in lines))
        self.assertTrue(any("'beatLines': 1" in x for x in lines))
        self.assertTrue(any("표 머리 줄 「No. ENTIDAD MUNICIPIO CVE. PROYECTO PROMOVENTE」" in x for x in lines))

    def test_robots_block_stops(self):
        got = []
        p.probe(get=lambda url, **k: got.append(url) or R(200, "User-agent: *\nDisallow: /\n"), out=lambda s: None,
                clock=iter(range(100)).__next__, sleep=lambda s: None, year=2026)
        self.assertEqual(got, [p.LIST_HOST + "/robots.txt", p.PDF_HOST + "/robots.txt"])   # 두 호스트 모두 막으면 robots.txt만

    def test_list_blocked_pdf_host_allowed_guesses_numbers(self):
        got, lines = [], []

        def get(url, headers=None, timeout=None, stream=False):
            got.append(url)
            if url == p.LIST_HOST + "/robots.txt":
                return R(200, "User-agent: *\nDisallow: /gobmx/transparencia/\n")
            if url == p.PDF_HOST + "/robots.txt":
                return R(404)
            if url.endswith("gaceta_0052-26.pdf"):
                return R(200, content=b"%PDF-x")
            return R(404)
        p.pdf_stats = lambda content: {"pages": 1}
        p.probe(get=get, out=lines.append, clock=iter(range(200)).__next__, sleep=lambda s: None, year=2026, week=50)
        self.assertNotIn(p.LIST_HOST + p.LIST_PATH, got)                              # 막힌 목록 화면은 안 읽음
        self.assertEqual([u.rsplit("_", 1)[1] for u in got if "gaceta_" in u], ["0056-26.pdf", "0055-26.pdf", "0054-26.pdf", "0053-26.pdf", "0052-26.pdf", "0053-26.pdf"])   # 찾은 PDF는 한 번만 받고, 위 번호를 404까지
        self.assertTrue(any("번호 52 HTTP 200" in x for x in lines))
        self.assertTrue(any("위로 있는 가장 큰 번호 52" in x for x in lines))


if __name__ == "__main__":
    unittest.main()
