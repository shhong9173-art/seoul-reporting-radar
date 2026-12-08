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
LIST = ('<ul><li><a href="./202612/t20261205_1.html">浦项与某公司新设合营企业案</a><span>2026-12-05</span></li>'
        '<li><a href="./202612/t20261204_2.html">甲公司收购乙公司股权案</a><span>2026-12-04</span></li><li>无日期</li></ul><a>下一页</a>')


class MergerProbe(unittest.TestCase):
    def test_samr_menu_links_then_lists_counts_only(self):
        lines, got = [], []

        def get(url, headers=None, timeout=None):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(404)
            if url == p.SAMR + "/":
                return R(200, HOME)
            if url == p.CCI + "/":
                return R(200, '<a href="/combination/notice-summary">Summary</a><a href="/antitrust/x">y</a>')
            return R(200, LIST)
        rep = p.probe(get=get, out=lines.append, clock=iter(range(1000)).__next__, sleep=lambda s: None)
        self.assertIn("https://www.samr.gov.cn/fldes/ajgs/", got)
        self.assertNotIn("https://example.com/x", got)          # 다른 호스트 링크는 열지 않는다
        lst = next(v for k, v in rep.items() if k.startswith("중국 총국 링크 1"))
        self.assertEqual((lst["items"], lst["dated"], lst["beatLines"], lst["nextPage"]), (3, 2, 1, True))
        joined = "\n".join(lines)
        self.assertNotIn("浦项", joined)                          # 이름은 찍지 않는다(글자 가림)
        self.assertIn("2026-12-05", joined)                       # 숫자(날짜 꼴)는 남긴다
        self.assertIn("https://www.cci.gov.in/combination/notice-summary", got)
        self.assertNotIn("https://www.cci.gov.in/antitrust/x", got)
        self.assertEqual(sum(1 for u in got if u.endswith("robots.txt")), 6)   # 총국·인도·베이징·충칭·산시·FTC

    def test_robots_block_skips_host(self):
        got = []

        def get(url, headers=None, timeout=None):
            got.append(url)
            return R(200, "User-agent: *\nDisallow: /\n")
        p.probe(get=get, out=lambda s: None, clock=iter(range(1000)).__next__, sleep=lambda s: None)
        self.assertTrue(all(u.endswith("robots.txt") for u in got))


if __name__ == "__main__":
    unittest.main()
