"""해외 기업결합 공개 목록 탐침(12-08): robots → 목록 꼴 건수만(이름은 가림)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import merger_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, text=""):
        self.status_code, self.text = status, text


HOME = ('<a href="/fldes/ajgs/">经营者集中简易案件公示</a><a href="/other/">其他</a>'
        '<a href="https://example.com/x">经营者集中</a>')
LIST = ('<ul><li><a href="./202612/t20261205_1.html" title="浦项与某公司新设合营企业案">浦项与某公司新设合营企业案</a><span>2026-12-05</span></li>'
        '<li><a href="./202612/t20261204_2.html">甲公司收购乙公司股权案</a><span>2026-12-04</span></li><li>无日期</li></ul><a>下一页</a>')


class MergerProbe(unittest.TestCase):
    def test_column_articles_on_front_page_and_shapes(self):
        lines, got = [], []
        fldes = ('<li><a href="/fldes/ajgs/wtjjz/art/2026/art_851f.html" title="2026年11月23日—11月29日 无条件批准经营者集中案件列表">x</a></li>'
                 '<li><a href="/fldes/ajgs/jyaj/art/2026/art_aa01.html" title="浦项控股株式会社收购某公司股权案">浦项…</a></li>'
                 '<li><a href="/fldes/ajgs/jyaj/art/2026/art_aa02.html" title="某公司收购某公司股权案">x</a></li><a href="/fldes/sjdt/x.html">新闻</a>')
        art = ('<table><tr><th>序号</th><th>案件名称</th><th>收购方</th><th>结案时间</th></tr>'
               '<tr><td>1</td><td>浦项控股株式会社收购某公司股权案</td><td>浦项控股株式会社</td><td>2026-11-25</td></tr></table>'
               '<a href="/fldes/ajgs/jyaj/art/2026/P0201.docx">公示表</a>')

        def get(url, headers=None, timeout=None):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(404)
            if url == p.SAMR_PAGES[0]:
                return R(200, fldes)
            return R(200, art)
        p.probe(get=get, out=lines.append, clock=iter(range(1000)).__next__, sleep=lambda s: None)
        joined = "\n".join(lines)
        self.assertIn("칸별 글 링크 수 {'wtjjz': 1, 'jyaj': 2}", joined)
        self.assertIn("https://www.samr.gov.cn/fldes/ajgs/jyaj/art/2026/art_aa01.html", got)
        self.assertIn("표 줄 2 · 앞 줄 칸 수 [4, 4] · 첨부 1개(확장자 ['docx'])", joined)
        self.assertNotIn("浦项", joined)
        self.assertIn("2026-11-25", joined)

    def test_robots_block_skips_host(self):
        got = []

        def get(url, headers=None, timeout=None):
            got.append(url)
            return R(200, "User-agent: *\nDisallow: /\n")
        p.probe(get=get, out=lambda s: None, clock=iter(range(1000)).__next__, sleep=lambda s: None)
        self.assertTrue(all(u.endswith("robots.txt") for u in got))


if __name__ == "__main__":
    unittest.main()
