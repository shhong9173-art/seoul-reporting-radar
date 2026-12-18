"""국립전파연구원 전파인증(적합성평가) 감시(12-18): 새 인증 목록·상세 창·처분 목록 파서(탐침에서 본 꼴), 출입처 상호 가르기, 쪽 넘김 멈춤, 등급."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_radio_cert as c  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 18, 21, 0, tzinfo=KST)


class Resp:
    def __init__(self, text="", status=200):
        self.text, self.status_code, self.encoding = text, status, "utf-8"


def row(date, app, device, model, firm, kind="적합인증", nation="한국"):
    return (f'<tr> <td>{date}</td> <td>{kind}</td> <td><a href="/ko/license/A_b_popup.do?app_no={app}" target="_blank" '
            f"onclick=\"window.open(this.href, '', 'width=570, height=440, scrollbars=yes'); return false;\" title=\"새창\">{device}</a></td> "
            f"<td>{model}</td> <td>{firm}</td> <td> {nation} </td> </tr>")


def page(rows):
    return ('<table><thead><tr><th>날짜</th><th>구분</th><th>기자재명칭</th><th>모델명</th><th>상호</th><th>제조국가</th></tr></thead><tbody>'
            + "".join(rows) + '</tbody></table><a href="?cpage=2">2</a>')


def popup(firm, model, cert="R-R-HMC-X1", device="특정소출력 무선기기(무선데이터통신시스템용 무선기기)"):
    return (f"<table><tr><th>상호</th><td>{firm}</td></tr><tr><th>기자재명칭</th><td>{device}</td></tr><tr><th>모델명</th><td>{model}</td></tr>"
            f"<tr><th>인증번호</th><td>{cert}</td></tr><tr><th>제조자</th><td>{firm}</td></tr><tr><th>제조국가</th><td>한국</td></tr>"
            "<tr><th>인증일자</th><td>2026-12-18</td></tr></table>")


def disp_row(seq, firm, cert, model, date, result):
    link = f"/ko/license/A_d_list_view.do?nb_seq={seq}&amp;cpage=1&amp;nb_type=5&amp;searchCon=&amp;searchTxt=&amp;sortOrder="
    return (f'<tr> <td>{seq}</td> <td class="left"> <a href="{link}"> {firm} </a> </td> <td><a href="{link}">{cert}</a></td> '
            f"<td>{model}</td> <td>{date}</td> <td>{result}</td> <td></td> <td>-</td> </tr>")


def disp_page(rows):
    return ("<table><tr><th>번호</th><th>상호</th><th>인증/등록/수정 번호</th><th>모델명</th><th>처분일자</th><th>조치결과</th><th>첨부</th><th>소비자고지</th></tr>"
            + "".join(rows) + "</table>")


class Session:
    def __init__(self, routes, robots=Resp("", 404)):
        self.routes, self.robots, self.calls = dict(routes), robots, []

    def get(self, url, headers=None, timeout=None):
        self.calls.append(url)
        if url == c.ROBOTS:
            return self.robots
        r = self.routes.get(url)
        if r is None:
            return Resp("<table></table>")
        return r if isinstance(r, Resp) else Resp(r)


P1 = page([row("2026-12-18", "A1", "특정소출력 무선기기", "RION 로봇 제어기", "현대자동차(주)"),
           row("2026-12-18", "B1", "차량용 레이더", "MRR-35", "(주)현대모비스"),
           row("2026-12-18", "X1", "무선랜", "AE-1", "(주)현대오토에버"),       # 계열사 — 출입처 아님
           row("2026-12-18", "X2", "블루투스", "SM-1", "삼성전자(주)")])
P2 = page([row("2026-12-01", "K1", "스마트키", "SK-9", "기아 주식회사")])     # 14일 밖(기준선)


class Parse(unittest.TestCase):
    def test_list_and_popup_shapes(self):
        rows = c.parse_list(P1)
        self.assertEqual([r["appNo"] for r in rows], ["A1", "B1", "X1", "X2"])
        self.assertEqual((rows[0]["date"], rows[0]["kind"], rows[0]["device"], rows[0]["model"], rows[0]["firm"], rows[0]["nation"]),
                         ("2026-12-18", "적합인증", "특정소출력 무선기기", "RION 로봇 제어기", "현대자동차(주)", "한국"))
        d = c.parse_popup(popup("현대자동차(주)", "RION-RC1"))
        self.assertEqual((d["firmFull"], d["modelFull"], d["certNo"], d["certDate"]), ("현대자동차(주)", "RION-RC1", "R-R-HMC-X1", "2026-12-18"))
        disp = c.parse_disp_list(disp_page([disp_row(6622, "현대모비스(주)", "R-R-MBS-X1", "MD-1", "2026-12-17", "시정명령")]))
        self.assertEqual(disp, [{"seq": "6622", "firm": "현대모비스(주)", "certNo": "R-R-MBS-X1", "model": "MD-1", "date": "2026-12-17",
                                 "result": "시정명령", "notice": "-"}])

    def test_beat_names(self):
        self.assertEqual(c.beat_of("현대자동차(주)"), ("현대차", True))
        self.assertEqual(c.beat_of("기아 주식회사"), ("기아", True))
        self.assertEqual(c.beat_of("Hyundai Motor Company"), ("현대차", True))
        self.assertEqual(c.beat_of("KIA CORPORATION"), ("기아", True))
        self.assertEqual(c.beat_of("(주)엘지화학"), ("LG화학", True))
        self.assertEqual(c.beat_of("(주)현대오토에버"), (None, False))          # 계열사
        self.assertEqual(c.beat_of("포스코퓨처엠(주)"), (None, False))          # 포스코퓨처엠은 포스코가 아니다
        self.assertEqual(c.beat_of("현대자동차정비(주)"), (None, False))        # 부분 일치 아님
        self.assertEqual(c.beat_of("메르세데스벤츠코..."), ("메르세데스-벤츠 코리아", False))   # 잘린 상호 — 상세로 확인
        self.assertEqual(c.beat_of("현대..."), (None, False))                   # 너무 짧거나 여럿


class Collect(unittest.TestCase):
    def first(self):
        s = Session({c.NEWLIST: P1, f"{c.NEWLIST}?cpage=2": P2, f"{c.NEWLIST}?cpage=3": page([]),
                     c.POPUP + "A1": popup("현대자동차(주)", "RION-RC1"), c.POPUP + "B1": popup("(주)현대모비스", "MRR-35R", cert="R-R-MBS-35"),
                     c.POPUP + "K1": popup("기아 주식회사", "SK-9"),
                     c.DISP_LIST: disp_page([disp_row(6600, "다른회사(주)", "R-R-ABC-1", "Z", "2026-12-10", "인증취소")])})
        sec, chk = c.collect(None, NOW, s, sleep=lambda x: None)
        return sec, chk, s

    def test_first_run_beat_only_tiers_and_details(self):
        sec, chk, s = self.first()
        got = {x["id"]: x for x in sec["items"]}
        self.assertEqual(set(got), {"rra:A1", "rra:B1", "rra:K1"})
        self.assertEqual((got["rra:A1"]["tier"], got["rra:A1"]["why"]), ("A", "화제성 낱말 '로봇'"))
        self.assertEqual((got["rra:B1"]["tier"], got["rra:B1"]["company"]), ("B", "현대모비스"))
        self.assertEqual((got["rra:K1"]["isNew"], got["rra:K1"]["baseline"]), (False, True))   # 14일 밖은 첫 실행 기준선
        self.assertTrue(got["rra:A1"]["isNew"])
        self.assertEqual((got["rra:A1"]["detail"], got["rra:A1"]["modelFull"], got["rra:A1"]["certNo"]), ("ok", "RION-RC1", "R-R-HMC-X1"))
        self.assertEqual((chk["status"], chk["pages"], chk["rows"], chk["newBeat"], chk["stop"]), ("ok", 2, 5, 3, "목록 끝"))
        self.assertEqual(sec["latest"], "2026-12-18")
        self.assertNotIn("truncated", chk)

    def test_second_run_stops_at_seen_page(self):
        sec, _, _ = self.first()
        p1 = page([row("2026-12-18", "W1", "무선충전기", "WC-2", "현대위아(주)"), row("2026-12-18", "A1", "특정소출력 무선기기", "RION 로봇 제어기", "현대자동차(주)")])
        p2 = page([row("2026-12-18", "B1", "차량용 레이더", "MRR-35", "(주)현대모비스"), row("2026-12-18", "X1", "무선랜", "AE-1", "(주)현대오토에버")])
        s = Session({c.NEWLIST: p1, f"{c.NEWLIST}?cpage=2": p2, f"{c.NEWLIST}?cpage=3": P2, c.POPUP + "W1": popup("현대위아(주)", "WC-2A"),
                     c.DISP_LIST: disp_page([disp_row(6600, "다른회사(주)", "R-R-ABC-1", "Z", "2026-12-10", "인증취소")])})
        sec2, chk2 = c.collect(sec, NOW + dt.timedelta(hours=12), s, sleep=lambda x: None)
        self.assertEqual((chk2["pages"], chk2["stop"], chk2["newRows"], chk2["newBeat"]), (2, "본 인증만 나온 쪽", 1, 1))
        self.assertNotIn(f"{c.NEWLIST}?cpage=3", s.calls)
        w = next(x for x in sec2["items"] if x["id"] == "rra:W1")
        self.assertEqual((w["company"], w["tier"], w["isNew"], w["modelFull"]), ("현대위아", "B", True, "WC-2A"))
        self.assertEqual(len([x for x in sec2["items"] if x["id"] == "rra:A1"]), 1)          # 본 인증은 다시 넣지 않는다

    def test_truncated_firm_confirmed_by_popup(self):
        sec, _, _ = self.first()
        p1 = page([row("2026-12-18", "T1", "무선기기", "M1", "현대자동..."), row("2026-12-18", "T2", "레이더", "MB-77", "메르세데스벤츠코...")])
        s = Session({c.NEWLIST: p1, f"{c.NEWLIST}?cpage=2": P1, c.POPUP + "T1": popup("현대자동차정비(주)", "M1"),
                     c.POPUP + "T2": popup("메르세데스벤츠코리아 주식회사", "MB-77X")})
        sec2, chk2 = c.collect(sec, NOW + dt.timedelta(hours=12), s, sleep=lambda x: None)
        ids = {x["id"]: x for x in sec2["items"]}
        self.assertNotIn("rra:T1", ids)                                  # 현대자동차정비 — 출입처 아님
        self.assertEqual((ids["rra:T2"]["company"], ids["rra:T2"].get("nameCheck")), ("메르세데스-벤츠 코리아", None))

    def test_throttle_stops_run_and_keeps_rest_for_next(self):
        s = Session({c.NEWLIST: P1, f"{c.NEWLIST}?cpage=2": Resp("", 429)})
        sec, chk = c.collect(None, NOW, s, sleep=lambda x: None)
        self.assertEqual((chk["status"], chk["throttled"], chk["pages"]), ("partial", "HTTP 429", 1))
        self.assertEqual(chk["error"], "HTTP 429 호출 제한 — 다음 실행에 이어 읽음")      # 수집 상태 화면이 '호출 제한 · 다음 실행에 이어 읽음'으로
        self.assertTrue(all(x["detail"] == "pending" for x in sec["items"]))          # 상세는 다음 실행
        self.assertFalse(any(u.startswith(c.POPUP) or u.startswith(c.DISP_LIST) for u in s.calls))

    def test_throttled_on_first_page_of_first_run(self):
        s = Session({c.NEWLIST: Resp("", 429)})
        sec, chk = c.collect(None, NOW, s, sleep=lambda x: None)
        self.assertEqual((chk["status"], chk["pages"], sec["items"], sec["latest"]), ("partial", 0, [], None))
        # 다음 실행이 여전히 기준선(첫 실행 쪽 수·14일 규칙)
        s2 = Session({c.NEWLIST: P1, f"{c.NEWLIST}?cpage=2": P2, f"{c.NEWLIST}?cpage=3": page([])})
        sec2, _ = c.collect(sec, NOW, s2, sleep=lambda x: None)
        self.assertEqual({x["id"]: x["isNew"] for x in sec2["items"]}, {"rra:A1": True, "rra:B1": True, "rra:K1": False})

    def test_robots_block_keeps_previous(self):
        sec, _, _ = self.first()
        s = Session({}, robots=Resp("User-agent: *\nDisallow: /ko/license/\n"))
        sec2, chk = c.collect(sec, NOW, s, sleep=lambda x: None)
        self.assertEqual((chk["status"], chk["error"]), ("failed", "robots.txt가 이 경로를 막음"))
        self.assertTrue(sec2["stale"])
        self.assertEqual(s.calls, [c.ROBOTS])

    def test_page_limit_is_truncated_not_zero(self):
        sec, _, _ = self.first()
        old = c.MAX_PAGES
        c.MAX_PAGES = 2
        try:
            s = Session({c.NEWLIST: page([row("2026-12-18", f"N{i}", "무선기기", "M", "다른회사") for i in range(10)]),
                         f"{c.NEWLIST}?cpage=2": page([row("2026-12-18", f"N{i}", "무선기기", "M", "다른회사") for i in range(10, 20)])})
            _, chk = c.collect(sec, NOW + dt.timedelta(hours=3), s, sleep=lambda x: None)
        finally:
            c.MAX_PAGES = old
        self.assertEqual((chk["status"], chk.get("truncated"), chk["pages"]), ("partial", True, 2))
        self.assertEqual(chk["error"], "쪽 한도(2쪽) — 그 아래 새 인증 못 읽음(0건 아님)")

    def test_dispositions(self):
        sec, _, _ = self.first()
        d1 = disp_page([disp_row(6625, "현대모비스(주)", "R-R-MBS-X1", "MD-1", "2026-12-17", "시정명령"),
                        disp_row(6624, "메르세데스벤츠코...", "R-R-MBK-2", "MB-2", "2026-12-17", "판매중지"),
                        disp_row(6623, "다른회사(주)", "R-R-ABC-2", "Z2", "2026-12-16", "인증취소")])
        d2 = disp_page([disp_row(6600, "다른회사(주)", "R-R-ABC-1", "Z", "2026-12-10", "인증취소")])
        view = ("<table><tr><th>상호</th><td>메르세데스벤츠코리아 주식회사</td></tr><tr><th>처분사유</th><td>인증받은 내용과 다르게 변경</td></tr>"
                "<tr><th>조치결과</th><td>판매중지</td></tr></table>")
        s = Session({c.NEWLIST: page([row("2026-12-18", "A1", "특정소출력 무선기기", "RION 로봇 제어기", "현대자동차(주)")]),
                     c.DISP_LIST: d1, f"{c.DISP_LIST}?cpage=2": d2, f"{c.DISP_VIEW}6624&nb_type=5": view})
        sec2, chk = c.collect(sec, NOW + dt.timedelta(hours=12), s, sleep=lambda x: None)
        ids = {x["id"]: x for x in sec2["items"]}
        self.assertEqual((ids["rrad:6625"]["tier"], ids["rrad:6625"]["why"], ids["rrad:6625"]["company"]), ("A", "전파인증 처분(시정명령)", "현대모비스"))
        self.assertEqual((ids["rrad:6624"]["company"], ids["rrad:6624"]["reason"]), ("메르세데스-벤츠 코리아", "인증받은 내용과 다르게 변경"))
        self.assertNotIn("rrad:6623", ids)
        self.assertEqual((chk["newDisp"], chk["newBeatDisp"]), (3, 2))   # 6600은 첫 실행에 이미 봄

    def test_unconfirmed_truncated_disposition_retried_next_run(self):
        sec, _, _ = self.first()
        d1 = disp_page([disp_row(6630, "메르세데스벤츠코...", "R-R-MBK-3", "MB-3", "2026-12-18", "시정명령"),
                        disp_row(6600, "다른회사(주)", "R-R-ABC-1", "Z", "2026-12-10", "인증취소")])
        s = Session({c.NEWLIST: page([row("2026-12-18", "A1", "특정소출력 무선기기", "RION 로봇 제어기", "현대자동차(주)")]),
                     c.DISP_LIST: d1, f"{c.DISP_VIEW}6630&nb_type=5": Resp("", 500)})
        sec2, _ = c.collect(sec, NOW + dt.timedelta(hours=12), s, sleep=lambda x: None)
        self.assertNotIn("rrad:6630", {x["id"] for x in sec2["items"]})
        self.assertNotIn("6630", sec2["seenDisp"])                            # 못 열었으니 다음 실행이 다시 본다


if __name__ == "__main__":
    unittest.main()
