"""인도 CCI 보도자료 탐침: robots 막힘이면 멈춤, 마지막 번호 찾기(호출 한도), 제목 글은 로그에 안 찍음."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cci_probe as cp  # noqa: E402


class R:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text


def page(n, title="CCI approves acquisition of 23% equity shareholding of Example Logistics Ltd. by Example Steel Ltd"):
    return (f"<html><body><nav><a href='/combination/press-release'>Press Release</a><a href='/combination/orders-section31'>Orders</a></nav>"
            f"<h4 class='title'>{title}</h4><table><tr><td>Date</td><td>{(n % 28) + 1:02d}/08/2026</td></tr>"
            f"<tr><td><a href='javascript:void(0)' onclick=\"openPdf('/images/pressrelease/{n}.pdf')\">Press Release (0.71 KB)</a></td></tr></table></body></html>")


class Fake:
    def __init__(self, last=731, robots="User-agent: *\nDisallow: /admin\n", beat_at=None):
        self.last, self.robots, self.beat_at, self.calls = last, robots, beat_at, []

    def get(self, url, headers=None, timeout=None):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            return R(200, self.robots)
        n = int(re.search(r"/details/(\d+)", url).group(1))
        if n > self.last:
            return R(404, "<html>Not Found</html>")
        title = "CCI approves proposed combination involving POSCO Holdings and JSW Steel" if n == self.beat_at else None
        return R(200, page(n, title) if title else page(n))


class CciProbe(unittest.TestCase):
    def run_probe(self, fake):
        lines = []
        rep = cp.probe(get=fake.get, out=lines.append, clock=lambda: 0.0, sleep=lambda s: None)
        return rep, "\n".join(lines)

    def test_finds_last_number_within_the_call_limit_and_never_prints_titles(self):
        fake = Fake(last=731, beat_at=730)
        rep, log = self.run_probe(fake)
        self.assertEqual((rep["last"], rep["upper"]), (731, 732))
        self.assertLessEqual(len(fake.calls), 1 + 4 + cp.MAX_FIND)                # robots + 아는 번호 4 + 찾기 한도
        self.assertNotIn("Example", log)
        self.assertNotIn("JSW", log)
        self.assertIn("2026-08-", log)                                              # 날짜(공개)는 찍는다
        self.assertEqual(rep["beatPages"], 1)
        self.assertIn("/combination/orders-section31", rep["nav"])
        self.assertIn("openPdf", log)                                               # 첨부 꼴(함수 이름·경로 숫자는 보임)

    def test_robots_block_stops(self):
        fake = Fake(robots="User-agent: *\nDisallow: /combination/\n")
        rep, log = self.run_probe(fake)
        self.assertEqual(len(fake.calls), 1)
        self.assertIn("더 부르지 않음", log)

    def test_ladder_top_still_present_is_reported(self):
        fake = Fake(last=5000)
        rep, _ = self.run_probe(fake)
        self.assertEqual((rep["last"], rep["upper"]), (cp.LADDER[-1], None))


if __name__ == "__main__":
    unittest.main()
