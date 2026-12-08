"""무공해차 통합누리집 보조금 화면 탐침(12-08): robots → 첫 화면 메뉴의 보조금 링크 → 화면 꼴(표·양식) 건수만."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import ev_subsidy_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, text=""):
        self.status_code, self.text = status, text


MAIN = ('<a href="/nportal/buySupprt/initSubsidyPaymentCheckAction.do">지급현황</a>'
        '<a href="/nportal/buySupprt/initPsLocalCarPirceAction.do">차종별</a><a href="/nportal/other.do">x</a>'
        '<a href="https://example.com/buySupprt/x.do">밖</a>')
PAGE = ('<form name="f" method="post" action="/nportal/buySupprt/psPopupLocalCarModelPrice.do"><select><option>2026</option><option>2025</option></select></form>'
        '<table><tr><th>차종</th></tr><tr><td>아이오닉 5</td></tr><tr><td>EV3</td></tr><tr><td>합계</td></tr></table>')


class EvProbeScriptPaths(unittest.TestCase):
    def test_do_paths_in_script_strings(self):
        """12-08 1차: href에 buySupprt 링크가 없고 메뉴가 자바스크립트 문자열에 있을 때 — 경로만 모아 차종·가격 화면 최대 3개."""
        lines, got = [], []
        main = ("<script>var menu=[{u:'/nportal/buySupprt/initPsLocalCarPirceAction.do'},{u:'/nportal/main/initNotice.do'},"
                "{u:'/nportal/buySupprt/initSubsidyPaymentCheckAction.do'}];</script><a onclick=\"go('/nportal/chargerPrice/list.do')\">x</a>")

        def get(url, headers=None, timeout=None):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(404)
            return R(200, main if url == p.START else PAGE)
        rep = p.probe(get=get, out=lines.append, clock=iter(range(100)).__next__, sleep=lambda s: None)
        self.assertEqual([u.rsplit("/", 1)[1] for u in rep["links"]], ["initPsLocalCarPirceAction.do", "list.do"])
        self.assertTrue(any(".do 경로 /nportal/buySupprt/initSubsidyPaymentCheckAction.do" in x for x in lines))
        self.assertFalse(any("initNotice" in x for x in lines if ".do 경로" in x))   # 3차: 낱말 앞뒤 글자 줄에는 나올 수 있다
        self.assertTrue(any("낱말 「Supprt」 2곳" in x for x in lines))


class EvProbe(unittest.TestCase):
    def test_menu_links_and_shapes_counts_only(self):
        lines, got = [], []

        def get(url, headers=None, timeout=None):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(404)
            return R(200, MAIN if url == p.START else PAGE)
        rep = p.probe(get=get, out=lines.append, clock=iter(range(100)).__next__, sleep=lambda s: None)
        self.assertEqual([u.rsplit("/", 1)[1] for u in rep["links"]], ["initSubsidyPaymentCheckAction.do", "initPsLocalCarPirceAction.do"])   # 다른 호스트·다른 메뉴는 뺀다
        self.assertEqual(rep["pages"][0]["forms"], ["post /nportal/buySupprt/psPopupLocalCarModelPrice.do"])
        self.assertEqual((rep["pages"][0]["rows"], rep["pages"][0]["modelRows"], rep["pages"][0]["options"]), (4, 2, 2))
        self.assertEqual(len(got), 4)
        self.assertNotIn("아이오닉", "\n".join(lines))

    def test_robots_block_stops(self):
        got = []

        def get(url, headers=None, timeout=None):
            got.append(url)
            return R(200, "User-agent: *\nDisallow: /nportal/\n")
        rep = p.probe(get=get, out=lambda s: None, clock=iter(range(100)).__next__, sleep=lambda s: None)
        self.assertEqual((got, rep["robots"]), (["https://ev.or.kr/robots.txt"], False))


if __name__ == "__main__":
    unittest.main()
