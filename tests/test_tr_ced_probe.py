"""튀르키예 코자엘리 ÇED 공고 탐침(12-08): robots → 첫 화면 ÇED 메뉴 → 목록 꼴 건수만(이름 가림)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import tr_ced_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, text=""):
        self.status_code, self.text = status, text


HOME = ('<a href="/ced-duyurulari-i-1234">ÇED Duyuruları</a><a href="/haberler">Haberler</a>'
        '<a href="https://example.com/ced">dış</a><a href="/cevresel-etki"><span>Çevresel Etki</span> Değerlendirme</a>')
LIST = ('<ul><li><a href="https://webdosya.csb.gov.tr/v2/kocaeli/2026/11/HYUNDAI-ASSAN-ED-Olumlu.pdf">Hyundai Assan ÇED Olumlu</a> 25.11.2026</li>'
        '<li><a href="x.pdf">Başka firma</a> 24.11.2026</li><li>tarihsiz</li></ul><a href="?page=2">Sonraki</a>')


class TrCedProbe(unittest.TestCase):
    def test_menu_and_list_counts_only(self):
        lines, got = [], []

        def get(url, headers=None, timeout=None):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(404)
            return R(200, HOME if url == p.HOST + "/" else LIST)
        rep = p.probe(get=get, out=lines.append, clock=iter(range(100)).__next__, sleep=lambda s: None)
        self.assertEqual([u.rsplit("/", 1)[1] for u in rep["links"]], ["ced-duyurulari-i-1234", "cevresel-etki"])
        pg = rep["pages"][0]
        self.assertEqual((pg["items"], pg["dated"], pg["pdf"], pg["beatLines"], pg["nextPage"]), (3, 2, 2, 1, True))
        joined = "\n".join(lines)
        self.assertNotIn("Hyundai", joined)
        self.assertIn("25.11.2026", joined)

    def test_robots_block_stops(self):
        got = []

        def get(url, headers=None, timeout=None):
            got.append(url)
            return R(200, "User-agent: *\nDisallow: /\n")
        rep = p.probe(get=get, out=lambda s: None, clock=iter(range(100)).__next__, sleep=lambda s: None)
        self.assertEqual((got, rep["robots"]), (["https://kocaeli.csb.gov.tr/robots.txt"], False))


if __name__ == "__main__":
    unittest.main()
