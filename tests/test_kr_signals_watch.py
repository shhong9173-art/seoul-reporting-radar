"""KR signals watch: FTC decision list/text parsing (live layout of case.ftc.go.kr, 2026-10-27), whole-name matching
(포스코 vs 포스코이앤씨, 발주처 vs 피심인), KEPCO bid filtering and state changes, KOMIS price signals (range records with
dates, one-month moves, LME stock), baseline and budget handling, failures kept as failures."""
import datetime as dt
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_signals_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 27, 15, 20, tzinfo=KST)
CFG = json.loads((Path(__file__).resolve().parents[1] / "data" / "kr_signals.json").read_text(encoding="utf-8"))


def row(csno, blno, name, action, apdate, file_id, doc=None):
    """One <tr> of ltfr.do as served on 2026-10-27 (hidden inputs, then PDF and open-document cells)."""
    view = ("" if doc is None else
            f'<td><a class="down_files html" href="#view" onclick="javascript:fn_htmlView(this);" title="{name} 개방문서를 미리보기 합니다"></a>\n'
            f'    \t                    <input type="hidden" value="{doc[0]}">\n        \t                <input type="hidden" value="{doc[1]}">\n'
            f'        \t                <input type="hidden" value="{doc[2]}">\n                        </td>')
    return (f'<tr>\n<td class="rwd_hidden">{csno}</td>\n<td class="rwd_hidden">{blno}</td>\n'
            f'<td><a href="#link" onclick="javascript:fn_ltfrView(this);">{name}</a>\n'
            f'<input type="hidden" name="csno" value="{csno}">\n<input type="hidden" name="blno" value="{blno}">\n'
            f'<input type="hidden" name="csname" value="{name}">\n<input type="hidden" name="ttcnts" value="{action}">\n'
            f'<input type="hidden" name="apdate" value="{apdate}">\n<input type="hidden" name="fileId" value="{file_id}">\n'
            f'<input type="hidden" name="fileSn" value="2">\n<input type="hidden" name="fileNm" value="의결서.pdf">\n</td>\n'
            f'<td>{action}</td>\n<td class="rwd_hidden">{apdate}</td>\n<td><a class="down_files pdf" href="#down"></a></td>\n{view}\n</tr>')


def page(rows):
    return f"<html><table><thead><tr><th>사건명</th></tr></thead><tbody>{''.join(rows)}</tbody></table></html>"


KUMHO = row("2023유대1720", "약식2025-129", "금호타이어(주)의 대리점법 등 위반행위에 대한 건", "시정명령", "2026-10-12", "20261021105938510993",
            ("20261021105938510993", "15089", "OCPLTFR1"))
POSCO = row("2024구사0058", "약식2025-053", "(주)포스코 및 포스코홀딩스(주)의 부당한 광고행위에 대한 건", "과징금", "2026-10-02", "20261020141800570306",
            ("20261020141800570306", "14879", "OCPLTFR2"))
BUYER = row("2025국카2422", "의결2026-200", "현대자동차(주) 및 기아(주) 발주 차량용 내장재 표면처리 입찰 관련 3개 사업자의 부당한 공동행위에 대한 건",
            "과징금", "2026-09-30", "20261015100000000001", ("20261015100000000001", "15001", "OCPLTFR3"))
POSCO_ENC = row("2025서카0001", "의결2026-150", "㈜포스코이앤씨 발주 시스템 가구 입찰 관련 9개 사업자의 부당한 공동행위에 대한 건", "고발", "2026-09-01",
                "20261001100000000002", ("20261001100000000002", "15002", "OCPLTFR4"))
SCHOOL = [row(f"2026입담{n}", "의결2026-204", "용인시 영문중학교 발주 교복 학교주관구매 입찰 관련 4개 사업자의 부당한 공동행위에 대한 건", "과징금",
              "2026-10-01", "20261016105000140602", ("20261016105000140602", "15417", "OCPLTFR5")) for n in ("1265", "0347")]
INSTALL = row("2026기결0100", "결정2026-040", "6개 강관 제조사의 부당한 공동행위에 대한 건 관련 현대제철(주)의 과징금 납부기한 연장 및 분할납부 신청에 대한 건",
              "인용", "2026-10-10", "20261022090000000003")  # no open document (PDF only)

DOCS = {
    "15089": "<html><script>var x=1;</script><div>목차 주요사항 주문 이유 1. 기초사실 4 피심인의 대리점은 전부 비전속</div><div>주요사항 공 정 거 래 위 원 회 "
             "사건번호2023유대1720 사건명금호타이어(주)의 대리점법 등 위반행위에 대한 건 피 심 인금호타이어 주식회사 광주광역시 광산구 어등대로 658 "
             "대표이사 정ㅇㅇ 심 의 종 결 일2025. 9. 27. 주문 1. 피심인은 대리점에게 판매금액 정보를 제공하도록 요구하는 행위를 다시 하여서는 아니 된다. "
             "이유 1. 기초사실 가. 피심인 적격성</div></html>",
    "14879": "<div>사건명(주)포스코 및 포스코홀딩스(주)의 부당한 광고행위에 대한 건 피 심 인1. 주식회사 포스코 포항시 남구 동해안로6261 대표이사 이○○ "
             "2. 포스코홀딩스 주식회사 포항시 남구 동해안로6261 심의종결일2025. 4. 7. 주문 1. 피심인 주식회사 포스코는 거짓·과장의 광고 행위를 다시 하여서는 "
             "아니 된다. 2. 피심인 주식회사 포스코는 과징금 1,234백만원을 납부하여야 한다. 이유 1. 기초사실 가. 포스코퓨처엠과 포스코인터내셔널은 이 사건과 무관</div>",
    "15001": "<div>사건명현대자동차(주) 및 기아(주) 발주 차량용 내장재 표면처리 입찰 관련 3개 사업자의 부당한 공동행위에 대한 건 피 심 인1. 주식회사 갑을 2. 을병(주) "
             "심의종결일2026. 9. 1. 주문 1. 피심인들은 다시 하여서는 아니 된다. 이유 1. 기초사실 현대자동차 주식회사와 기아 주식회사가 발주한</div>",
    "15002": "<div>사건명㈜포스코이앤씨 발주 시스템 가구 입찰 관련 9개 사업자의 부당한 공동행위에 대한 건 피 심 인1. 가구(주) 심의종결일2026. 8. 1. "
             "주문 1. 피심인은 아니 된다. 이유 1. 기초사실 포스코이앤씨가 발주한</div>",
    "15417": "<div>사건명용인시 처인구 소재 8개 중고등학교 발주 교복 입찰 관련 4개 사업자의 부당한 공동행위에 대한 건 피 심 인1. ㅇㅇㅇ(스마트학생복 대표) "
             "심의종결일2026. 9. 4. 주문 피심인 ㅇㅇㅇ는 과징금 39,000,000원 이유 1. 기초사실</div>",
}


class Resp:
    def __init__(self, text="", status=200, payload=None):
        self.text, self.status_code, self._payload = text, status, payload

    def json(self):
        if self._payload is None:
            return json.loads(self.text)
        return self._payload


class FakeSession:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def request(self, method, url, *, timeout=None, **kw):
        self.calls.append((method, url, kw.get("params") or kw.get("data")))
        for prefix, fn in self.routes.items():
            if url.startswith(prefix):
                out = fn(method, url, kw)
                if isinstance(out, Exception):
                    raise out
                return out
        return Resp("blocked", 599)


def ftc_routes(rows, docs=DOCS, fail_list=False):
    def lst(method, url, kw):
        if fail_list:
            return Resp("", 503)
        p = int((kw.get("params") or {}).get("pageIndex", 1))
        return Resp(page(rows if p == 1 else []))  # page 2 is empty: end of list

    def doc(method, url, kw):
        return Resp(docs.get(kw["params"]["docCnvrMnNo"], ""))
    return {w.FTC_LIST: lst, w.FTC_TEXT: doc}


def komis_series(start, end, step=1.0, base=3000.0, stock=200000.0, stock_step=0.0):
    """Daily rows newest first, like getMnrlPrcByMnrkndUnqCd (crtrYmd, cmercPrc, invt)."""
    rows, d, v, s = [], dt.date.fromisoformat(start), base, stock
    while d <= dt.date.fromisoformat(end):
        if d.weekday() < 5:
            rows.append({"crtrYmd": d.strftime("%Y%m%d"), "cmercPrc": f"{v:.2f}", "invt": f"{s:.2f}"})
            v += step
            s += stock_step
        d += dt.timedelta(days=1)
    return list(reversed(rows))


def komis_routes(series_by_code, fail=()):
    def crtr(method, url, kw):
        code = kw["data"]["mnrkndUnqCd"]
        basis = next(c["basis"] for c in CFG["commodities"] if c["code"] == code)
        return Resp(payload={"data": [{"cdVal": basis + " suffix", "cdKey": 500}, {"cdVal": "LME 3개월", "cdKey": 503}]})

    def price(method, url, kw):
        code = kw["data"]["srchMnrkndUnqCd"]
        if code in fail:
            return Resp("", 500)
        return Resp(payload={"dataAvg": {"INFO": {"prcUnitCdNm": "USD", "weigUnitCd": "ton", "prcCrtr": "LME CASH", "archNm": "광물자원공사"}},
                             "data": {"defaultMnrl": series_by_code.get(code, [])}})
    return {w.KOMIS_PAGE: lambda *a: Resp("<html></html>"), w.KOMIS_CRTR: crtr, w.KOMIS_PRICE: price}


def http(routes):
    return w.Http(FakeSession(routes), sleep=lambda s: None, gap=0)


def flat_cfg(**over):
    cfg = json.loads(json.dumps(CFG))
    cfg["commodities"] = over.get("commodities", cfg["commodities"][:1])
    return cfg


class NameMatching(unittest.TestCase):
    def setUp(self):
        self.pats = w.company_patterns(CFG)

    def who(self, name, text=""):
        return [(m["company"], m["role"]) for m in w.mentions(w._norm(name), w.doc_text(text) if text else "", self.pats)]

    def test_whole_names_only(self):
        self.assertEqual(self.who("(주)포스코에이앤씨건축사사무소 발주 빌트인 특판가구"), [])
        self.assertEqual(self.who("㈜포스코이앤씨 발주 시스템 가구 입찰"), [])
        self.assertEqual(self.who("(주)GS리테일의 가맹사업법 위반"), [])
        self.assertEqual(self.who("GS25 가맹점"), [])
        self.assertEqual(self.who("엘에스 기업집단 계열회사의 부당한 지원행위"), [])  # LS지주 only by legal form
        self.assertEqual(self.who("주식회사 엘에스의 부당 지원"), [("LS지주", "사건명 언급")])
        self.assertEqual(self.who("현대제철이 발주한"), [("현대제철", "발주처")])

    def test_buyer_is_not_respondent(self):
        found = self.who(BUYER.split('name="csname" value="')[1].split('"')[0], DOCS["15001"])
        self.assertEqual(sorted(found), [("기아", "발주처"), ("현대차", "발주처")])

    def test_respondent_block_skips_table_of_contents(self):
        resp, order = w.sections(w.doc_text(DOCS["15089"]))
        self.assertTrue(resp.startswith("금호타이어 주식회사 광주광역시"))
        self.assertTrue(order.startswith("1. 피심인은 대리점에게"))
        m = w.mentions(w._norm("금호타이어(주)의 대리점법 등 위반행위에 대한 건"), w.doc_text(DOCS["15089"]), self.pats)
        self.assertEqual([(x["company"], x["role"]) for x in m], [("금호타이어", "피심인")])
        self.assertTrue(m[0]["snippet"].startswith("금호타이어 주식회사"))

    def test_order_amount_is_quoted_not_computed(self):
        m = {x["company"]: x for x in w.mentions(w._norm("(주)포스코 및 포스코홀딩스(주)의 부당한 광고행위에 대한 건"), w.doc_text(DOCS["14879"]), self.pats)}
        self.assertEqual(m["포스코"]["role"], "피심인")
        self.assertEqual(m["포스코홀딩스"]["role"], "피심인")
        self.assertEqual(m["포스코"]["orderAmounts"], ["1,234백만원"])
        self.assertNotIn("포스코퓨처엠", m)


class FtcWatch(unittest.TestCase):
    def test_list_parsing_groups_case_numbers_and_reads_open_document_ids(self):
        rows, last = w.parse_ftc_list(page([KUMHO, *SCHOOL, INSTALL]))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["doc"], {"docId": "20261021105938510993", "docCnvrMnNo": "15089", "id": "OCPLTFR1"})
        self.assertIsNone(rows[3]["doc"])
        self.assertEqual(w.file_date("20261016105000140602"), "2026-10-16 10:50")

    def test_first_run_is_baseline_keeps_only_named_decisions(self):
        h = http(ftc_routes([KUMHO, POSCO, BUYER, POSCO_ENC, *SCHOOL, INSTALL]))
        decisions, seen, check = w.ftc(CFG, NOW, None, h)
        ids = {d["id"]: d for d in decisions}
        self.assertEqual(sorted(ids), ["ftc:결정2026-040", "ftc:약식2025-053", "ftc:약식2025-129", "ftc:의결2026-200"])
        self.assertTrue(all(not d["isNew"] for d in decisions))
        self.assertEqual(check["status"], "ok")
        self.assertEqual((check["listed"], check["decisions"], check["read"]), (7, 6, 5))  # school case: 2 case numbers, 1 decision
        install = ids["ftc:결정2026-040"]
        self.assertEqual(install["flags"], ["과징금 납부기한 연장·분할납부", "이의신청 재결"])
        self.assertEqual(install["mentions"][0]["company"], "현대제철")
        self.assertIn("개방문서 없음", install["note"])
        self.assertTrue(install["url"].endswith("caseNo=2026기결0100"))
        self.assertEqual(ids["ftc:약식2025-129"]["fileDate"], "2026-10-21 10:59")
        self.assertIn("openDocView.do?docTy=LTFR&docId=20261021105938510993", ids["ftc:약식2025-129"]["url"])
        self.assertIn("ftc:의결2026-204", seen)  # read once, never again

    def test_next_run_reads_only_new_decisions_and_marks_them_new(self):
        h1 = http(ftc_routes([KUMHO, *SCHOOL]))
        d1, seen, _ = w.ftc(CFG, NOW, None, h1)
        prev = {"decisions": d1, "ftcSeen": seen}
        s2 = FakeSession(ftc_routes([POSCO, KUMHO, *SCHOOL]))
        d2, _, check = w.ftc(CFG, NOW + dt.timedelta(hours=7), prev, w.Http(s2, sleep=lambda s: None, gap=0))
        docs_read = [c for c in s2.calls if c[1].startswith(w.FTC_TEXT)]
        self.assertEqual(len(docs_read), 1)
        new = {d["id"]: d for d in d2}
        self.assertTrue(new["ftc:약식2025-053"]["isNew"])
        self.assertFalse(new["ftc:약식2025-129"]["isNew"])
        self.assertEqual(check["read"], 1)

    def test_budget_leaves_rest_pending_and_list_failure_is_not_zero(self):
        old = w.FTC_DOC_BUDGET
        w.FTC_DOC_BUDGET = 1
        try:
            _, seen, check = w.ftc(CFG, NOW, None, http(ftc_routes([KUMHO, POSCO])))
        finally:
            w.FTC_DOC_BUDGET = old
        self.assertEqual((check["status"], check["pending"]), ("partial", 1))
        self.assertNotIn("ftc:약식2025-053", seen)  # retried next run
        decisions, _, check = w.ftc(CFG, NOW, None, http(ftc_routes([], fail_list=True)))
        self.assertEqual((check["status"], check["error"]), ("failed", "HTTP 503"))
        self.assertEqual(decisions, [])


class KepcoWatch(unittest.TestCase):
    def data(self, state="PreAttendProgress"):
        return {"data": [
            {"companyId": "COM01", "no": "R26-1", "name": "154kV 지중 전력케이블 구매", "presumedPrice": "12,300,000,000", "noticeDate": "20261024103000",
             "progressState": state, "purchaseType": "Product", "competitionType": "Open", "bidType": "LowestPrice", "placeName": "한국전력공사",
             "filename1": "공고_구매규격서.pdf"},
            {"companyId": "COM04", "no": "R26-2", "name": "사옥 청소 용역", "presumedPrice": "300000000", "noticeDate": "20261024", "progressState": "Close"},
            {"companyId": "COM05", "no": "R26-3", "name": "배전용 변압기 단가계약", "presumedPrice": "900000000", "noticeDate": "20261023", "progressState": "Close",
             "purchaseType": "Product"},
            # live examples from 2026-10-26 that are construction or services, not equipment purchases
            {"companyId": "COM01", "no": "E1", "name": "154kV 남광명분기 지중T/L 건설공사", "presumedPrice": "1969674000", "noticeDate": "20261026",
             "progressState": "PreAttendProgress", "purchaseType": "ConstructionService"},
            {"companyId": "COM01", "no": "E2", "name": "인제 다미뷔페~회전교차로 지중화공사 감리용역", "presumedPrice": "200701931", "noticeDate": "20261026",
             "progressState": "AttendProgress", "purchaseType": "ConstructionService"},
            {"companyId": "COM01", "no": "E3", "name": "보호배전반,SHUNT REACTOR용,345/154/23KV 1면 (서서울2SS) - 지역제한", "presumedPrice": "35000000",
             "noticeDate": "20261026", "progressState": "AttendProgress", "purchaseType": "Product"},
            {"companyId": "COM01", "no": "E4", "name": "서해안 HVDC 해저케이블 건설공사", "presumedPrice": "250000000000", "noticeDate": "20261025",
             "progressState": "PreAttendProgress", "purchaseType": "ConstructionService"}]}

    def test_unset_key_is_not_a_failure_and_not_zero(self):
        rows, events, check = w.kepco(CFG, "", NOW, None, http({}))
        self.assertEqual((check["status"], rows, events), ("unset", [], []))

    def test_keeps_power_equipment_marks_big_and_tracks_state(self):
        routes = {w.KEPCO_API: lambda m, u, kw: Resp(payload=self.data())}
        rows, events, check = w.kepco(CFG, "k" * 40, NOW, None, http(routes))
        self.assertEqual(sorted(r["name"] for r in rows), sorted(["154kV 지중 전력케이블 구매", "배전용 변압기 단가계약",
                                                                  "보호배전반,SHUNT REACTOR용,345/154/23KV 1면 (서서울2SS) - 지역제한", "서해안 HVDC 해저케이블 건설공사"]))
        rows = sorted(rows, key=lambda r: r["name"])  # equipment purchases plus HVDC-class projects; plain construction and 감리 dropped
        cable = next(r for r in rows if r["name"].startswith("154kV 지중"))
        self.assertEqual((cable["price"], cable["big"], cable["state"], cable["company"]), (12_300_000_000, True, "공고진행", "한국전력공사"))
        self.assertFalse(next(r for r in rows if r["name"].startswith("배전용"))["big"])
        self.assertEqual((check["returned"], check["kept"]), (7, 4))
        routes2 = {w.KEPCO_API: lambda m, u, kw: Resp(payload=self.data("Fail"))}
        rows2, events2, _ = w.kepco(CFG, "k" * 40, NOW + dt.timedelta(days=1), {"kepco": rows}, http(routes2))
        self.assertEqual(len(events2), 1)
        self.assertIn("공고진행 → 유찰", events2[0]["text"])

    def test_bad_answer_keeps_previous_rows(self):
        prev = {"kepco": [{"id": "kepco:COM01:X", "noticeDate": "20261020", "name": "x"}]}
        rows, _, check = w.kepco(CFG, "k" * 40, NOW, prev, http({w.KEPCO_API: lambda m, u, kw: Resp(payload={"errCd": 401})}))
        self.assertEqual(check["status"], "failed")
        self.assertEqual([r["id"] for r in rows], ["kepco:COM01:X"])
        self.assertNotIn("lastOk", check)

    def test_last_successful_query_time_is_kept_through_failures(self):
        # 11-29: 11-24부터 ConnectTimeout — 화면이 예전 목록을 지금 목록처럼 보였다
        _, _, ok = w.kepco(CFG, "k" * 40, NOW, None, http({w.KEPCO_API: lambda m, u, kw: Resp(payload=self.data())}))
        self.assertEqual(ok["lastOk"], NOW.isoformat(timespec="seconds"))
        prev = {"kepco": [], "kepcoAt": ok["lastOk"]}
        _, _, bad = w.kepco(CFG, "k" * 40, NOW + dt.timedelta(days=1), prev, http({w.KEPCO_API: lambda m, u, kw: Resp(payload={"errCd": 401})}))
        self.assertEqual((bad["status"], bad["lastOk"]), ("failed", ok["lastOk"]))
        # 11-30: 확인한 사정(outageNote)은 실패 때만 사유 뒤에
        cfg = {**CFG, "kepco": {**CFG["kepco"], "outageNote": "국내에서도 포털 503"}}
        _, _, bad2 = w.kepco(cfg, "k" * 40, NOW, prev, http({w.KEPCO_API: lambda m, u, kw: Resp(payload={"errCd": 401})}))
        self.assertTrue(bad2["error"].endswith(" · 국내에서도 포털 503"))
        _, _, ok2 = w.kepco(cfg, "k" * 40, NOW, None, http({w.KEPCO_API: lambda m, u, kw: Resp(payload=self.data())}))
        self.assertNotIn("error", ok2)


class PriceSignals(unittest.TestCase):
    def test_range_record_and_month_move_with_dates(self):
        zinc = komis_series("2024-01-01", "2026-10-26", step=1.0)  # steady rise: latest is the highest since 2024-01-01
        cfg = flat_cfg()
        prices, events, checks = w.komis(cfg, NOW, None, http(komis_routes({"MNRL0023": zinc})))
        p = prices[0]
        self.assertEqual(checks[0]["status"], "ok")
        self.assertEqual(p["summary"]["date"], "2026-10-26")
        self.assertEqual(p["basis"], "LME CASH suffix")
        self.assertEqual(p["unit"], "USD/ton")
        kinds = {s["kind"]: s["text"] for s in p["signals"]}
        self.assertIn("조회 범위 최고", kinds)
        self.assertEqual(kinds["조회 범위 최고"], "2024-01-01 이후 최고(조회 범위 안)")
        self.assertNotIn("한 달 큰 변동", kinds)  # ~21/3700 per month, far below 10%
        self.assertEqual(len(events), 1)
        self.assertIn("아연(LME CASH suffix, USD/ton)", events[0]["text"])

    def test_since_date_with_gap_and_no_repeat_within_two_weeks(self):
        rows = komis_series("2024-01-01", "2026-10-26", step=0.0, base=3000.0)
        for r in rows:  # one old spike above today's level, then flat, then a jump today
            if r["crtrYmd"] == "20250303":
                r["cmercPrc"] = "4000.00"
        rows[0]["cmercPrc"] = "3600.00"
        cfg = flat_cfg()
        prices, events, _ = w.komis(cfg, NOW, None, http(komis_routes({"MNRL0023": rows})))
        texts = [s["text"] for s in prices[0]["signals"]]
        self.assertTrue(any(t.startswith("2025-03-03(4,000.00) 이후 최고") for t in texts), texts)
        self.assertTrue(any(t.startswith("2026-09-25 대비 +20.0%") for t in texts), texts)
        prices2, events2, _ = w.komis(cfg, NOW + dt.timedelta(days=1), {"prices": prices, "events": events}, http(komis_routes({"MNRL0023": rows})))
        self.assertEqual(events2, [])  # same signals within repeatDays are not new events

    def test_new_source_items_compare_only_after_since_and_lme_stock_move(self):
        cfg = flat_cfg(commodities=[c for c in CFG["commodities"] if c["id"] in ("iron-ore", "copper")])
        old_and_new = komis_series("2025-06-01", "2026-10-26", step=0.0, base=100.0)
        copper = komis_series("2024-01-01", "2026-10-26", step=0.0, base=9000.0, stock=100000.0)
        copper[0]["invt"] = "140000.00"  # LME stock +40% against 21 trading days earlier
        prices, _, _ = w.komis(cfg, NOW, None, http(komis_routes({"MNRL1011": old_and_new, "MNRL0008": copper})))
        iron = next(p for p in prices if p["id"] == "iron-ore")
        self.assertEqual(iron["summary"]["span"][0], "2026-01-05")
        self.assertIn("자료원", iron["sinceNote"])
        cu = next(p for p in prices if p["id"] == "copper")
        self.assertEqual([s["text"] for s in cu["signals"] if s["kind"] == "LME 재고 큰 변동"], ["재고 100,000 → 140,000(+40.0%, 2026-09-25 대비)"])
        self.assertEqual(cu["summary"]["stockMonth"], 40.0)

    def test_failure_keeps_previous_value_marked_stale(self):
        cfg = flat_cfg()
        prev = {"prices": [{"id": "zinc", "name": "아연", "summary": {"date": "2026-10-20"}}]}
        prices, events, checks = w.komis(cfg, NOW, prev, http(komis_routes({}, fail=("MNRL0023",))))
        self.assertEqual(checks[0]["status"], "failed")
        self.assertTrue(prices[0]["stale"])
        self.assertEqual(events, [])


def motir_row(aid, title, dept, date, kind="보도자료", attach=None):
    """One <tr> of the 산업통상부 보도·참고자료 board as the server sends it on 2026-10-27 (no data-cell-header labels — the page script adds them)."""
    att = ("" if attach is None else f'<td>\n<a href="/attach/down/095a2dda/b8b95622" title="{attach} 다운로드">\n'
           f'<img src="/images/ico/ico_file_pdf.png" alt="PDF 파일"></a></td>')
    return (f'<tr>\n<td>\n30,162\n</td>\n<td>\t\n<span class="badge-category"><i>{kind}</i></span>\n</td>\n'
            f'<td class="ta-l">\n<div class="board-link">\n<a href="/kor/article/ATCL3f49a5a8c/{aid}/view?mno=&amp;pageIndex=1" '
            f'onclick="article.view(\'{aid}\'); return false;">\n<i>{title}</i>\n</a>\n<span class="badge-new"><i><img src="/images/ico/ico_new01.png" alt="새글"></i></span>\n</div>\n</td>\n<td><i>{dept}</i></td>\n'
            f'<td>{date}</td>\n<td>579</td>\n{att}\n</tr>')


MOTIR_PAGE = page([
    motir_row("172335", "자동차·가전부터 한우·수산물까지...최대 50% 할인 정부, 「제2회 코리아 그랜드 페스티벌」 시작(10.29~11.15)", "유통물류과", "2026-10-27",
              attach="1026(27석간, 27일(화) 국무회의 종료시 엠바고)유통물류과, 자동차·가전부터 한우·수산물까지.pdf"),
    motir_row("172158", "국민이 직접 뽑은 기업 사회공헌 맛집은 어디?", "산업정책과", "2026-10-26"),
    motir_row("172155", "무역위, 중국산 아연도금냉연, 옵셋인쇄판 덤핑조사 최종판정", "무역구제정책과", "2026-10-23"),
    motir_row("172254", "2026년 9월 수출입 동향", "수출입과", "2026-10-01"),
    motir_row("172300", "현대제철, 포스코와 탄소중립 공동연구 협약", "철강세라믹과", "2026-10-20")])
TRADE_BODY = ("<div>2026년 9월 수출입 동향 담당부서수출입과 * 9월 수출 1,209.4억 달러(+83.5%), 수입 710.9억 달러(+26.0%), 수지 498.5억 달러 흑자 "
              "【품목】9월에는 20대 주력 수출품목 중 11개 품목 수출이 증가했다. 【9월 20대 주요품목별 수출액(억달러) 및 증감률(%)】 반도체 디스플레이 무선통신기기 "
              "컴퓨터 자동차 자동차부품 선박 603 (+263) 16 (△9) 21 (+23) 70 (+435) 61 (△5) 18 (△7) 38 (+30) 석유제품 석유화학 이차전지 일반기계 전기기기 철강 "
              "비철금속 72 (+72) 40 (+5) 7 (+14) 41 (△3) 18 (+23) 22 (+3) 17 (+34) 농수산식품 화장품 생활용품 섬유 가전 바이오헬스 총 수출액 11 (△5) 15 (+31) "
              "7 (△5) 9 (△7) 6 (△13) 15 (△9) 1,209 (+84) (IT) 반도체 수출(603.0억 달러, +262.8)은 … 자동차(60.5억 달러, △5.5%) 수출은 …</div>")


def motir_routes(trade_body=TRADE_BODY):
    return {w.MOTIR_LIST + "/172254/view": lambda m, u, kw: Resp(trade_body),
            w.MOTIR_LIST: lambda m, u, kw: Resp(MOTIR_PAGE if (kw.get("params") or {}).get("pageIndex") == 1 else page([]))}


class MotirWatch(unittest.TestCase):
    def test_list_parsing_embargo_and_beat_filter(self):
        rows = w.parse_motir_list(MOTIR_PAGE)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["id"], "motir:172335")
        self.assertEqual(rows[0]["embargo"], "27석간, 27일(화) 국무회의 종료시 엠바고")
        self.assertEqual((rows[2]["dept"], rows[2]["date"], rows[2]["kind"]), ("무역구제정책과", "2026-10-23", "보도자료"))
        items, check = w.motir(CFG, NOW, None, http(motir_routes()))
        ids = [x["id"] for x in items]
        self.assertNotIn("motir:172158", ids)  # no beat topic or name
        self.assertNotIn("motir:172335", ids)  # '자동차' 낱말이 있어도 할인 행사(페스티벌)는 업종 밖
        self.assertIn("motir:172155", ids)
        named = next(x for x in items if x["id"] == "motir:172300")
        self.assertEqual(named["companies"], ["포스코", "현대제철"])
        self.assertEqual((check["status"], check["listed"]), ("ok", 5))

    def test_off_beat_releases_with_beat_words_are_dropped(self):
        # 10-31 운영 제목들: 직함 속 '통상', 바이오 회사의 '화학', 할인 행사의 '자동차'
        for title in ("통상교섭본부장, K-콘텐츠 기업과 함께중국 시장 진출 전략 모색",
                      "글로벌 화학 기업 독일 머크(Merck), 대전 바이오 원부자재 제조 거점 개소",
                      "자동차·가전부터 한우·수산물까지...최대 50% 할인 정부, 「제2회 코리아 그랜드 페스티벌」 시작(10.29~11.15)"):
            self.assertFalse(w.motir_topic(title), title)
        for title in ("(참고자료)EU, 수입 하이브리드 자동차에 대한 글로벌 세이프가드 조사 개시", "외국의 통상조치로 인한 피해까지 지원대상 늘린다",
                      "민관 원팀으로 중동發 공급망 위기 넘어, 구조개편 가속화로 화학산업 재도약 다짐", "K-원전, 글로벌 공급망에 올라탄다!"):
            self.assertTrue(w.motir_topic(title), title)

    def test_refining_titles_are_beat_topics(self):
        # 11-01 출입처에 정유 3사(S-OIL·SK이노베이션·HD현대오일뱅크) 추가 — 정유·원유·나프타 제목도 업종 안
        for title in ("정유업계 간담회 개최, 중동 정세에 따른 석유제품 수급 점검", "나프타 수입선 다변화 지원", "국제유가 급등 대비 원유 비축 방출 검토"):
            self.assertTrue(w.motir_topic(title), title)
        for title in ("유가족 지원 협약 체결", "K-뷰티 수출 상담회 개최"):
            self.assertFalse(w.motir_topic(title), title)
        # 예전 실행이 남긴 업종 밖 줄도 걸러진다(출입처 이름이 있으면 둔다)
        prev = {"motir": [{"id": "motir:1", "title": "통상교섭본부장, K-콘텐츠 기업과 함께", "date": "2026-10-30", "companies": []},
                          {"id": "motir:2", "title": "현대차, 바이오 연료 실증", "date": "2026-10-30", "companies": ["현대차"]}]}
        items, _ = w.motir(CFG, NOW, prev, http(motir_routes()))
        ids = [x["id"] for x in items]
        self.assertNotIn("motir:1", ids)
        self.assertIn("motir:2", ids)

    def test_trade_release_items_quoted_as_published(self):
        t = w.parse_trade(TRADE_BODY)
        self.assertEqual(t["exports"], {"value": "1,209.4", "yoy": "+83.5"})
        self.assertEqual(t["items"]["자동차"], {"value": "61", "yoy": "-5"})
        self.assertEqual(t["items"]["철강"], {"value": "22", "yoy": "+3"})
        self.assertEqual(t["items"]["비철금속"], {"value": "17", "yoy": "+34"})
        self.assertNotIn("반도체", t["items"])
        bad = w.parse_trade(TRADE_BODY.replace("자동차부품 선박", "자동차부품"))  # names and values no longer line up
        self.assertIn("표 해석 실패", bad["tableError"])
        self.assertEqual(bad["items"]["자동차"], {"value": "60.5", "yoy": "-5.5", "from": "본문"})  # prose fallback
        items, _ = w.motir(CFG, NOW, None, http(motir_routes()))
        trade = next(x for x in items if x["id"] == "motir:172254")["trade"]
        self.assertEqual(trade["period"], "2026-09")
        self.assertEqual(trade["items"]["석유화학"], {"value": "40", "yoy": "+5"})


def ftc_row(no, kind, ntt, title, dept, date, key="12", ctg="01,02", new=False):
    badge = '\n<!--<span class="krds-badge bg4">New</span>--> ' if new else "\n"
    return (f'<tr>\n<td>{no}</td>\n<td>{kind}</td>\n<td class="p-subject">\n'
            f'<a href="./selectBbsNttView.do?pageUnit=10&amp;pageIndex=1&amp;searchCnd=all&amp;key={key}&amp;bordCd=3&amp;searchCtgry={ctg}&amp;nttSn={ntt}">\n'
            f'<span class="p-table__text">{title}</span>{badge}</a>\n</td>\n<td>{dept}</td>\n<td>{date}</td>\n<td class="p-file">\n'
            f'<a href="./downloadBbsFileAll.do?atchmnflNo={ntt}" class="btn btn-txt ico-down">파일다운로드</a>\n</td>\n</tr>')


def ftc_page(rows):
    return f"<table><thead><tr><th>번호</th></tr></thead><tbody>\n{''.join(rows)}\n</tbody></table>"


# 11-01 운영 목록 형식(probe 80): 제목 뒤 주석 처리된 New 배지, 설명자료 제목 앞 날짜
FTC_PRESS_PAGE = ftc_page([
    ftc_row("9811", "보도", "48168", "한세모빌리티㈜의 기술자료 관련 하도급법 위반행위 제재", "기술유용조사과", "2026-10-30", new=True),
    ftc_row("9810", "참고", "48165", "2026년 공정거래 학술연구 지원사업 최종발표회 개최", "경쟁정책과", "2026-10-29"),
    ftc_row("9808", "보도", "48163", "현대자동차㈜의 하도급법 위반행위 제재", "제조하도급과", "2026-10-29"),
    ftc_row("9807", "보도", "48160", "정유 4사의 석유제품 가격 담합 제재", "카르텔조사국", "2026-10-28"),
    ftc_row("9700", "보도", "47000", "한국전력공사 발주 변압기 입찰 담합 제재", "입찰담합조사과", "2026-08-01")])
FTC_EXPLAIN_PAGE = ftc_page([
    ftc_row("1146", "설명", "48166", "20261029 [설명] 국민일보(10.29.) 기업 때리니 로펌대박 공정위 發 기이한 호황 등 기사 관련", "심판총괄담당관", "2026-10-29", key="13", ctg="03"),
    ftc_row("1145", "설명", "48161", "[설명] 한국경제(10.28.) 포스코 하도급 대금 관련 기사", "제조하도급과", "2026-10-28", key="13", ctg="03")])


def ftc_press_routes(fail=False, empty12=False):
    def lst(method, url, kw):
        p = kw.get("params") or {}
        if fail:
            return Resp("", 503)
        if p.get("key") == "13":
            return Resp(FTC_EXPLAIN_PAGE)
        return Resp(ftc_page([]) if empty12 or int(p.get("pageIndex", 1)) > 1 else FTC_PRESS_PAGE)
    return {w.FTC_PRESS: lst}


class FtcPressWatch(unittest.TestCase):
    def test_list_parsing(self):
        rows = w.parse_ftc_press(FTC_PRESS_PAGE, "12", "01,02")
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0], {"id": "ftcpress:48168", "title": "한세모빌리티 (주) 의 기술자료 관련 하도급법 위반행위 제재", "kind": "보도",
                                   "dept": "기술유용조사과", "date": "2026-10-30",
                                   "url": "https://www.ftc.go.kr/www/selectBbsNttView.do?bordCd=3&key=12&searchCtgry=01,02&nttSn=48168"})
        ex = w.parse_ftc_press(FTC_EXPLAIN_PAGE, "13", "03")
        self.assertEqual(ex[0]["title"], "[설명] 국민일보(10.29.) 기업 때리니 로펌대박 공정위 發 기이한 호황 등 기사 관련")  # 앞 날짜 뗌
        self.assertEqual(ex[0]["kind"], "설명")

    def test_beat_filter_names_and_window(self):
        items, check = w.ftc_press(CFG, NOW, None, http(ftc_press_routes()))
        by = {x["id"]: x for x in items}
        self.assertEqual(by["ftcpress:48163"]["companies"], ["현대차"])  # 출입처 이름
        self.assertIn("ftcpress:48160", by)  # 정유 업종 낱말
        self.assertEqual(by["ftcpress:48161"]["companies"], ["포스코"])  # 설명자료도 출입처 이름이면
        self.assertNotIn("ftcpress:48168", by)  # 출입처 밖 하도급 제재(회사 이름 속 '모빌리티'는 업종 낱말로 보지 않음)
        self.assertNotIn("ftcpress:48165", by)
        self.assertNotIn("ftcpress:48166", by)
        self.assertNotIn("ftcpress:47000", by)  # 60일 밖
        self.assertEqual((check["status"], check["listed"], check["kept"]), ("ok", 7, 3))
        self.assertFalse(any(x["isNew"] for x in items))  # 첫 실행은 기준선

    def test_new_only_after_baseline_and_failures_are_unconfirmed(self):
        first, _ = w.ftc_press(CFG, NOW, None, http(ftc_press_routes()))
        prev = {"ftcPress": [x for x in first if x["id"] != "ftcpress:48160"]}
        items, _ = w.ftc_press(CFG, NOW, prev, http(ftc_press_routes()))
        self.assertEqual([x["id"] for x in items if x["isNew"]], ["ftcpress:48160"])
        items, check = w.ftc_press(CFG, NOW, prev, http(ftc_press_routes(fail=True)))
        self.assertEqual(check["status"], "failed")
        self.assertEqual(len(items), len(prev["ftcPress"]))  # 이전 줄 유지
        _, check = w.ftc_press(CFG, NOW, None, http(ftc_press_routes(empty12=True)))
        self.assertEqual(check["status"], "partial")
        self.assertIn("보도·참고자료 목록 형식(행 없음)", check["error"])


# 11-01 운영 '2026년 10월 수출입 동향'(172360) 본문 형식(probe 83·84): 낱말마다 띄어 나오고 끝의 총 수출액에 괄호가 없다
OCT_BODY = ("<div>- 수출 2 개월 연속 1,100 억 달러 상회 * 10 월 수출 1,153 억 달러 (+93.7%) , 수입 728 억 달러 (+36.0%) , 수지 425 억 달러 흑자 "
            "* 1~10 월 누적 수출 9,300 억 달러 (+60.6%) , 수입 6,351 억 달러 (+21.4%) 【 품목 】 10 월에는 20 대 주력 수출품목 중 18 개 품목 수출이 증가했다 . "
            "【 10 월 20 대 주요품목별 수출액 ( 억 달러 ) 및 증감률 (%) 】 반도체 디스플레이 무선통신기기 컴퓨터 자동차 자동차부품 선박 564 (+259) 19 (+29) "
            "19 (+7) 59 (+497) 65 (+18) 17 (+15) 26 ( △ 44) 석유제품 석유화학 이차전지 일반기계 전기기기 철강 비철금속 69 (+80) 40 (+28) 7 (+38) 41 (+24) "
            "20 (+74) 23 (+22) 17 (+38) 농수산식품 화장품 생활용품 섬유 가전 바이오헬스 총 수출액 11 (+12) 14 (+58) 7 ( △ 13) 10 (+25) 6 (+6) 15 (+30) "
            "1,153 +94 (IT) 반도체 수출 (564.4 억 달러 , +259.4%) 은 … ( 모빌리티 ) 자동차 (65.5 억 달러 , +18.1%) 수출은 … 선박 (26.4 억 달러 , △ 43.6%) "
            "수출은 … 철강 (22.9 억 달러 , +22.3%) 수출은 … 전기기기 수출 (19.9 억 달러 , +74.0%) 은 …</div>")


class TradeOctoberFormat(unittest.TestCase):
    def test_spaced_body_parses(self):
        t = w.parse_trade(OCT_BODY)
        self.assertEqual(t["exports"], {"value": "1,153", "yoy": "+93.7"})
        self.assertEqual(t["imports"], {"value": "728", "yoy": "+36.0"})
        self.assertNotIn("tableError", t)
        self.assertEqual(t["items"]["자동차"], {"value": "65", "yoy": "+18"})
        self.assertEqual(t["items"]["선박"], {"value": "26", "yoy": "-44"})
        self.assertEqual(t["items"]["전기기기"], {"value": "20", "yoy": "+74"})
        self.assertEqual(len(t["items"]), 10)
        bad = w.parse_trade(OCT_BODY.replace("자동차부품 선박", "자동차부품"))
        self.assertIn("표 해석 실패", bad["tableError"])
        self.assertEqual(bad["items"]["자동차"], {"value": "65.5", "yoy": "+18.1", "from": "본문"})
        self.assertEqual(bad["items"]["전기기기"], {"value": "19.9", "yoy": "+74.0", "from": "본문"})  # '전기기기 수출 (…)'

    def test_failed_parse_is_read_again(self):
        prev = {"motir": [{"id": "motir:172254", "title": "2026년 9월 수출입 동향", "date": "2026-10-01", "companies": [],
                           "trade": {"period": "2026-09", "items": {}, "tableError": "표 해석 실패(이름 21·값 20)"}}]}
        items, _ = w.motir(CFG, NOW, prev, http(motir_routes()))
        trade = next(x for x in items if x["id"] == "motir:172254")["trade"]
        self.assertNotIn("tableError", trade)
        self.assertEqual(trade["exports"], {"value": "1,209.4", "yoy": "+83.5"})
        ok = {"motir": [{**prev["motir"][0], "trade": trade}]}
        calls = http(motir_routes())
        w.motir(CFG, NOW, ok, calls)
        self.assertFalse(any("/172254/view" in c[1] for c in calls.s.calls))  # 해석된 것은 다시 읽지 않음


def brief_row(nid, title, date, dept, code="A00019"):
    return (f'<li> <a href="/briefing/pressReleaseView.do?newsId={nid}&amp;pageIndex=1&amp;repCodeType={code[0]}&amp;repCode={code}&amp;startDate=2025-11-01'
            f'&amp;endDate=2026-11-01&srchWord=&amp;period="> <span class="text"> <strong>{title}</strong> <span class="lead"> ▷ 요약 문장 … </span> '
            f'<span class="source"> <span>{date}</span> <span>{dept}</span> </span> </span> </a> </li>')


def brief_page(rows):
    return f'<div class="list_type"> <ul> {"".join(rows)} </ul> </div>'


# 11-01 운영 목록 형식(probe 82·85): 부처 코드로 거른 쪽은 날짜가 '2026-10-30', 거르지 않은 쪽은 '2026.11.01'
ME_PAGE = brief_page([
    brief_row("156787389", "2026년 수소발전 입찰시장 개설", "2026-10-30", "기후에너지환경부"),
    brief_row("156787339", "고준위위원회, 고준위 방사성폐기물 관리시설 부적합지역 배제기준 확정", "2026-10-30", "기후에너지환경부"),
    brief_row("156786947", "국립생물자원관, 도시 야생동물과의 안전한 공존을 위한 과학적 관리 방안 모색", "2026-10-29", "기후에너지환경부"),
    brief_row("156786456", "자동차 연료첨가제, 민간 전문기관과 함께 철저히 관리한다", "2026-10-26", "기후에너지환경부"),
    brief_row("156786000", "현대제철 당진공장 배출권 할당 변경 공고", "2026-10-20", "기후에너지환경부")])
MOLIT_PAGE = brief_page([
    brief_row("156787238", "울산화력발전소 보일러타워 붕괴사고 조사결과", "2026-10-30", "국토교통부", "A00006"),
    brief_row("156787184", "&#039;26년 9월 주택통계", "2026-10-30", "국토교통부", "A00006"),
    brief_row("156787100", "기아 등 5개사 12개 차종 3만 2천여 대 자발적 시정조치(리콜)", "2026.10.29", "국토교통부", "A00006")])
CUSTOMS_PAGE = brief_page([brief_row("156787106", "관세청, 특송물품 악용한 마약밀수 차단을 위한 검사 강화 현장점검 실시", "2026-10-29", "관세청", "B00003")])
PPS_PAGE = brief_page([brief_row("156786754", "조달청, 한국수출입은행과 함께 공공비축 확대 나선다", "2026-10-28", "조달청", "B00013")])
# 11-21 탐침: 정책브리핑 고용노동부(A00001) 실제 제목
MOEL_PAGE = brief_page([
    brief_row("156790101", "(참고) 고용노동부 서산지청, 부당노동행위 혐의 압수·수색 실시", "2026-11-09", "고용노동부", "A00001"),
    brief_row("156790102", "고용노동부, 포항·서산 고용위기 선제대응지역 지정 연장", "2026-11-11", "고용노동부", "A00001"),
    brief_row("156790103", "「2026 울산 공공기관 합동 혁신 경진대회」 개최", "2026-11-10", "고용노동부", "A00001"),
    brief_row("156790104", "건설근로자공제회, SK 용인 반도체 클러스터 건설현장 방문", "2026-11-18", "고용노동부", "A00001"),
    brief_row("156790105", "㈜아워홈 산업안전·근로기준 합동 감독·점검 결과 발표", "2026-11-09", "고용노동부", "A00001"),
    brief_row("156790106", "(참고) 노동부 장관-전국 지방노동관서장, 중대재해 취약현장 일제 불시점검", "2026-11-12", "고용노동부", "A00001")])
# 11-30: 정책브리핑 재정경제부(A00041) — 관세·세제와 출입 업종 낱말만
MOF_PAGE = brief_page([
    brief_row("156791001", "중국산 석도강판 덤핑방지관세 부과 규칙 입법예고", "2026-11-27", "재정경제부", "A00041"),
    brief_row("156791002", "유류세 인하 2개월 연장", "2026-11-28", "재정경제부", "A00041"),
    brief_row("156791003", "11월 최근 경제동향(그린북)", "2026-11-14", "재정경제부", "A00041")])
MOHW_PAGE = brief_page([
    brief_row("156789634", "국민연금, KB금융지주 주주총회에 대한 의결권 행사 방향 결정", "2026-11-17", "보건복지부", "A00012"),
    brief_row("156789635", "2027년 기초연금 선정기준액 고시", "2026-11-16", "보건복지부", "A00012")])
MIXED_PAGE = brief_page([brief_row("156787418", "[연구행정 혁신+-⑨] 협력의 문은 넓게", "2026.11.01", "과학기술정보통신부")])


def briefing_routes(fail=None, mixed=None):
    def lst(method, url, kw):
        p = kw.get("params") or {}
        if p.get("repCode") == fail:
            return Resp("", 503)
        if int(p.get("pageIndex", 1)) > 1:
            return Resp(brief_page([]))
        if p.get("repCode") == mixed:
            return Resp(MIXED_PAGE)
        return Resp({"A00019": ME_PAGE, "A00006": MOLIT_PAGE, "B00003": CUSTOMS_PAGE, "B00013": PPS_PAGE, "A00001": MOEL_PAGE, "A00041": MOF_PAGE, "A00012": MOHW_PAGE}[p.get("repCode")])
    return {w.BRIEFING_LIST: lst}


class BriefingWatch(unittest.TestCase):
    def test_parse_and_filter(self):
        rows = w.parse_briefing(MOLIT_PAGE)
        self.assertEqual(rows[2], {"id": "briefing:156787100", "title": "기아 등 5개사 12개 차종 3만 2천여 대 자발적 시정조치(리콜)", "date": "2026-10-29",
                                   "ministry": "국토교통부", "url": "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156787100"})
        self.assertEqual(rows[1]["title"], "'26년 9월 주택통계")
        self.assertNotIn("요약", json.dumps(rows, ensure_ascii=False))  # 요약(lead)은 남기지 않는다
        items, check = w.briefing(CFG, NOW, None, http(briefing_routes()))
        by = {x["id"]: x for x in items}
        self.assertEqual(by["briefing:156787100"]["companies"], ["기아"])
        self.assertEqual(by["briefing:156786000"]["companies"], ["현대제철"])
        for kept in ("briefing:156787389", "briefing:156786456", "briefing:156787238"):
            self.assertIn(kept, by)  # 부처별 업종 낱말(수소발전·자동차·발전소)
        for dropped in ("briefing:156786947", "briefing:156787184", "briefing:156787339"):
            self.assertNotIn(dropped, by)
        self.assertIn("briefing:156786754", by)  # 조달청 공공비축
        self.assertNotIn("briefing:156787106", by)  # 관세청 마약 단속
        self.assertEqual((check["status"], check["listed"], check["kept"]), ("ok", 21, 11))   # 12-01 보건복지부 2줄 중 의결권 1줄
        self.assertIn("briefing:156789634", by)
        self.assertNotIn("briefing:156789635", by)   # 기초연금 고시
        self.assertFalse(any(x["isNew"] for x in items))
        # 11-30 재정경제부: 덤핑방지관세 부과 규칙·유류세는 남기고 경제동향은 뺀다
        self.assertIn("briefing:156791001", by)
        self.assertIn("briefing:156791002", by)
        self.assertNotIn("briefing:156791003", by)

    def test_unfiltered_page_and_failure_are_unconfirmed(self):
        items, check = w.briefing(CFG, NOW, None, http(briefing_routes(mixed="A00006")))
        self.assertEqual(check["status"], "partial")
        self.assertIn("국토교통부 목록 형식(다른 부처 섞임)", check["error"])
        self.assertFalse(any(x["ministry"] == "국토교통부" for x in items))  # 섞인 쪽은 버림
        first, _ = w.briefing(CFG, NOW, None, http(briefing_routes()))
        prev = {"briefing": [x for x in first if x["id"] != "briefing:156787100"]}
        items, check = w.briefing(CFG, NOW, prev, http(briefing_routes(fail="A00019")))
        self.assertEqual(check["status"], "partial")
        self.assertEqual([x["id"] for x in items if x["isNew"]], ["briefing:156787100"])
        self.assertIn("briefing:156787389", {x["id"] for x in items})  # 실패한 부처의 이전 줄 유지


class HyundaiKiaPair(unittest.TestCase):
    def test_hyundai_kia_pair_names_hyundai_motor_12_12(self):
        """12-12 운영: 국토부 「현대·기아 등 자발적 시정조치(리콜)」에 출입처 이름이 기아만 붙었다 — '현대·기아'의 현대는 현대차다.
        '현대' 홀로는 현대제철·현대모비스 등과 섞여 세지 않는다."""
        pats = w.company_patterns(CFG)

        def names(title):
            return sorted({c for c, rx, rel in pats if not rel and rx.search(title)})
        self.assertEqual(names("현대·기아 등 자발적 시정조치(리콜)"), ["기아", "현대차"])
        self.assertEqual(names("현대기아차 노조 공동 파업"), ["기아", "현대차"])
        self.assertEqual(names("현대·기아차, 전기차 판매 증가"), ["기아", "현대차"])
        self.assertEqual(names("현대 중공업 계열 조선소 점검"), [])
        self.assertEqual(names("현대제철 당진 공장"), ["현대제철"])

    def test_other_middle_dots_and_kept_rows_12_19(self):
        """12-19 운영: 12-03 국토부 「현대·기아 등 자발적 시정조치(리콜)」 줄이 12-12 규칙 뒤에도 '기아'만 — 목록 두 쪽 밖으로 밀린
        예전 줄은 출입처 이름을 다시 붙이지 않았다. 가운뎃점도 원문마다 글자가 다르다(ㆍ U+318D·‧·・)."""
        pats = w.company_patterns(CFG)

        def names(title):
            return sorted({c for c, rx, rel in pats if not rel and rx.search(title)})
        for dot in "ㆍ‧・･":
            self.assertEqual(names(f"현대{dot}기아 등 자발적 시정조치(리콜)"), ["기아", "현대차"], dot)
        old = {"id": "briefing:156792045", "title": "현대ㆍ기아 등 자발적 시정조치(리콜)", "date": NOW.date().isoformat(),
               "ministry": "국토교통부", "url": "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156792045",
               "companies": ["기아"], "firstSeen": "2026-12-03T09:00:00+09:00", "isNew": False}
        items, _ = w.briefing(CFG, NOW, {"briefing": [old]}, http(briefing_routes()))
        by = {x["id"]: x for x in items}
        self.assertEqual(by["briefing:156792045"]["companies"], ["기아", "현대차"])
        self.assertEqual(by["briefing:156792045"]["firstSeen"], "2026-12-03T09:00:00+09:00")

class BriefingLabor(unittest.TestCase):
    """11-21: 노사·안전 갈래 경쟁지 단독 20건 중 레이더가 먼저 잡은 것 0 — 고용노동부 보도자료(정책브리핑 A00001)를 더한다.
    출입처 공장 지역 지청의 감독·압수수색·부당노동행위, 고용·산업위기 지역(포항·서산), 출입 업종 낱말만(일반 고용정책은 뺀다)."""

    def test_labor_topics_and_names(self):
        items, check = w.briefing(CFG, NOW, None, http(briefing_routes()))
        labor = {x["id"]: x for x in items if x["ministry"] == "고용노동부"}
        self.assertEqual(set(labor), {"briefing:156790101", "briefing:156790102"})       # 서산지청 압수수색 · 포항·서산 고용위기
        self.assertIn("고용노동부", check["read"])
        topic = re.compile(next(m["topic"] for m in CFG["briefing"]["ministries"] if m["name"] == "고용노동부"))
        for title in ("고용노동부, 현대제철 당진제철소 특별감독 결과 발표", "(참고) 여수지청, 석유화학단지 사망사고 사업장 작업중지 명령", "울산지청, 완성차 협력사 불법파견 감독"):
            self.assertIsNotNone(topic.search(title), title)
        for title in ("「2026 울산 공공기관 합동 혁신 경진대회」 개최", "(참고) '26.10월 취업자수는 13.9만명 증가하여 4개월 연속 두 자릿수 증가",
                      # 11-22 운영 첫 새 줄(11-16): 협회 이름 속 '자동차' — 출입 업종 고용 문제가 아니다
                      "노사발전재단-한국자동차진단보증협회, '자동차 진단평가 분야 광역형 특화 고용서비스' 맞손"):
            self.assertIsNone(topic.search(title), title)
        for title in ("자동차 부품업계 고용위기 대응 지원", "자동차산업 노사 상생 협약"):
            self.assertIsNotNone(topic.search(title), title)
        # 출입처 이름이 제목에 있으면 업종 낱말이 없어도 둔다
        named = brief_page([brief_row("156790200", "포스코 광양제철소 산업안전 감독 결과 발표", "2026-11-20", "고용노동부", "A00001")])
        routes = briefing_routes()
        base = routes[w.BRIEFING_LIST]
        routes[w.BRIEFING_LIST] = lambda m, u, kw: Resp(named) if (kw.get("params") or {}).get("repCode") == "A00001" and int((kw.get("params") or {}).get("pageIndex", 1)) == 1 else base(m, u, kw)
        items, _ = w.briefing(CFG, NOW, None, http(routes))
        self.assertEqual(next(x for x in items if x["id"] == "briefing:156790200")["companies"], ["포스코"])


class BriefingTopicNarrowing(unittest.TestCase):
    def test_carbon_neutral_slogans_dropped_and_old_rows_refiltered(self):
        # 11-01 운영: '탄소'가 '탄소중립' 구호마다 걸려 친환경 가방·쓰레기 에너지 보도자료까지 잡혔다
        topic = re.compile(next(m["topic"] for m in CFG["briefing"]["ministries"] if m["name"] == "기후에너지환경부"))
        for title in ("친환경 가방 다시 쓰고, 잔반 줄이고… 미래세대의 탄소중립 제안 시범 적용", "쓰레기도 에너지가 된다… 탄소중립 시대, 새로운 해법 찾는다"):
            self.assertIsNone(topic.search(title), title)
        for title in ("기후대응위, 민관 협력으로 철강산업 저탄소 전환 해법 모색", "2026년 수소발전 입찰시장 개설", "석탄발전 폐지에 대응한 고용 안정과 일자리 전환 방안 논의"):
            self.assertIsNotNone(topic.search(title), title)
        prev = {"briefing": [{"id": "briefing:1", "title": "쓰레기도 에너지가 된다… 탄소중립 시대", "date": "2026-10-20", "ministry": "기후에너지환경부", "companies": []},
                             {"id": "briefing:2", "title": "현대차 사회공헌 협약", "date": "2026-10-20", "ministry": "기후에너지환경부", "companies": ["현대차"]}]}
        items, _ = w.briefing(CFG, NOW, prev, http(briefing_routes()))
        ids = {x["id"] for x in items}
        self.assertNotIn("briefing:1", ids)
        self.assertIn("briefing:2", ids)  # 출입처 이름이 있으면 둔다


class BriefingAgencies(unittest.TestCase):
    def test_customs_and_procurement_topics(self):
        # 11-01 운영 첫 쪽(probe 86): 마약·짝퉁·면세점은 빠지고 공공비축·원산지 세탁·우회수출은 남는다
        topic = {m["name"]: re.compile(m["topic"]) for m in CFG["briefing"]["ministries"]}
        self.assertEqual({m["code"] for m in CFG["briefing"]["ministries"]} >= {"B00003", "B00013"}, True)
        for title in ("관세청, 특송물품 악용한 마약밀수 차단을 위한 검사 강화 현장점검 실시", "2026년 면세점 쇼핑 축제 「코리아 듀티프리 페스타」 개막",
                      "관세청, 해외 관세당국과 'K-브랜드' 짝퉁 합동단속 및 마약 밀수 정보교환 체계 구축 추진"):
            self.assertIsNone(topic["관세청"].search(title), title)
        for title in ("중국산 철강재 원산지 세탁 우회수출 업체 적발", "관세청, 수입 강판 원산지 표시 위반 일제 점검"):
            self.assertIsNotNone(topic["관세청"].search(title), title)
        self.assertIsNotNone(topic["조달청"].search("조달청, 한국수출입은행과 함께 공공비축 확대 나선다"))
        for title in ("조달청, 11월 대형사업 총 342건, 2조 9,938억 원 상당 입찰 예정", "우리 아이들이 사용하는 칠판, 더 안전해진다"):
            self.assertIsNone(topic["조달청"].search(title), title)


class BriefingWelfare(unittest.TestCase):
    def test_nps_voting_decisions_only(self):
        # 12-01: 보건복지부 발표 중 국민연금 의결권 행사 방향 결정(주총 전)만 — 11-17 운영 제목 그대로
        topic = {m["name"]: re.compile(m["topic"]) for m in CFG["briefing"]["ministries"]}
        self.assertIn("A00012", {m["code"] for m in CFG["briefing"]["ministries"]})
        for title in ("국민연금, KB금융지주 주주총회에 대한 의결권 행사 방향 결정", "국민연금기금 수탁자책임전문위원회 개최 결과"):
            self.assertIsNotNone(topic["보건복지부"].search(title), title)
        for title in ("2027년 기초연금 선정기준액 고시", "의료개혁 추진 상황 브리핑", "국민연금 2026년 3분기 기금적립금 1,664조원"):
            self.assertIsNone(topic["보건복지부"].search(title), title)


class BriefingNewMinistryBaseline(unittest.TestCase):
    def test_added_ministry_first_read_is_baseline_and_sale_campaign_dropped(self):
        # 11-01 운영: 관세청·조달청을 더한 첫 실행 줄이 [신규]로 떴고, 관세청이 함께 낸 할인 행사 보도자료가 '자동차'로 잡혔다
        old_doc = {"briefing": [{"id": "briefing:156787389", "title": "2026년 수소발전 입찰시장 개설", "date": "2026-10-30", "ministry": "기후에너지환경부",
                                 "companies": []}],
                   "briefingRead": ["국토교통부", "기후에너지환경부"]}
        items, check = w.briefing(CFG, NOW, old_doc, http(briefing_routes()))
        new = {x["id"]: x["ministry"] for x in items if x["isNew"]}
        self.assertNotIn("조달청", new.values())  # 처음 읽은 청은 기준선
        self.assertNotIn("고용노동부", new.values())  # 11-21 더한 고용노동부도 첫 읽기는 기준선
        self.assertNotIn("재정경제부", new.values())  # 11-30 더한 재정경제부도 첫 읽기는 기준선
        self.assertNotIn("보건복지부", new.values())  # 12-01 더한 보건복지부도
        self.assertIn("briefing:156787100", new)  # 이미 읽던 국토부의 새 줄은 신규
        self.assertEqual(check["read"], ["고용노동부", "관세청", "국토교통부", "기후에너지환경부", "보건복지부", "재정경제부", "조달청"])
        sale = brief_page([brief_row("156786670", "자동차·가전부터 한우·수산물까지...최대 50% 할인 정부, 「제2회 코리아 그랜드 페스티벌」 시작(10.29~11.15)",
                                     "2026-10-27", "관세청", "B00003")])
        routes = briefing_routes()
        base = routes[w.BRIEFING_LIST]

        def with_sale(m, u, kw):
            p = kw.get("params") or {}
            return Resp(sale) if p.get("repCode") == "B00003" and int(p.get("pageIndex", 1)) == 1 else base(m, u, kw)
        routes[w.BRIEFING_LIST] = with_sale
        items, _ = w.briefing(CFG, NOW, None, http(routes))
        self.assertNotIn("briefing:156786670", {x["id"] for x in items})
        stale = {"briefing": [{"id": "briefing:156786670", "title": "자동차·가전부터 한우·수산물까지...최대 50% 할인", "date": "2026-10-27", "ministry": "관세청", "companies": []}]}
        items, _ = w.briefing(CFG, NOW, stale, http(briefing_routes()))
        self.assertNotIn("briefing:156786670", {x["id"] for x in items})  # 저장된 줄도 다시 거름


def ulsan_row(no, did, title, dept, date):
    return (f'<tr> <td class="re_blind7">{no}</td> <td class="ta_l" style="padding-left:0px;"> <a href="./view.do?mId=001004003001000000&amp;'
            f'bbsId=BBS_0000000000000027&amp;dataId={did}" onclick="fn_view(\'{did}\');return false;"> {title}</a> </td> '
            f'<td class="re_blind7">{dept}</td> <td> {date}</td> <td class="re_blind7">247</td> </tr>')


def cn_row(no, nid, title, dept, date):
    return (f'<tr> <td> {no} </td> <td class="td-subj"> <a href="/cnportal/cnapcPressList/cnapcPress/view.do?nttId={nid}&menuNo=500498&pageIndex=1" '
            f'class="tit" title="{title}">{title}</a> </td> <td> {dept}</td> <td>{date}</td> <td>99</td> </tr>')


def table(rows):
    return f"<table><tbody>{''.join(rows)}</tbody></table>"


# 11-01 운영 목록 형식(probe 88)
ULSAN_PAGE = table([ulsan_row("51814", "184854", "‘2026 KOREA 울산 세계궁도대회’개막", "체육지원과", "2026.10.30"),
                    ulsan_row("51813", "184850", "울산시, 고려아연과 온산제련소 이차전지 소재 증설 투자협약", "투자유치과", "2026.10.30"),
                    ulsan_row("51812", "184849", "석유화학 산업위기 대응 지역 협의회 개최", "산업정책과", "2026.10.29")])
CN_PAGE = table([cn_row("3089", "2185409", "충남도립대 건축인테리어학과, 강의실 밖에서 건축의 답 찾다", "충남도립대학교 교무학생처", "2026-10-31"),
                 cn_row("3088", "2185400", "도, 현대제철 당진제철소와 탄소중립 업무협약", "기후환경정책과", "2026-10-30")])


def jg_row(no, seq, title, date):
    return (f'<tr> <td data-title="번호" class="num"> {no}</td> <td data-title="제목" class="subject"> <a href="/boardView.do?pageId=jngj22&amp;'
            f'boardId=JG_0000000003&amp;seq={seq}&amp;movePage=1&amp;recordCnt=10" data-view="L" data-seq="{seq}"> {title}</a> </td> '
            f'<td data-title="작성일" class="date"> {date}</td> <td data-title="조회" class="hit"> 79</td> </tr>')


# 11-01 운영 형식(probe 91): 부서 칸 없음
JG_PAGE = table([jg_row("1066", "1081", "광주 우치동물원, 해남서 일본원숭이 중성화수술 지원", "2026-11-01"),
                 jg_row("1065", "1080", "여수산단 석유화학 구조개편 지원 협약 체결…LG화학·롯데케미칼 참여", "2026-10-31")])
ULSAN_PAGE2 = table([ulsan_row("51804", "184800", "울산시, 에쓰오일 샤힌 프로젝트 준공 지원 점검", "산업정책과", "2026.10.29")])


def province_routes(fail=None, seen=None):
    def make(page, name, param, page2):
        def fn(method, url, kw):
            if seen is not None:
                seen.append((name, dict(kw.get("params") or {})))
            if name == fail:
                return ConnectionError("blocked")
            p = int((kw.get("params") or {}).get(param, 1))
            return Resp(page if p == 1 else page2 if p == 2 else table([]))
        return fn
    return {"https://www.ulsan.go.kr/u/rep/bbs/list.ulsan": make(ULSAN_PAGE, "울산광역시", "page", ULSAN_PAGE2),
            "https://www.chungnam.go.kr/cnportal/cnapcPressList/cnapcPress/list.do": make(CN_PAGE, "충청남도", "pageIndex", table([])),
            "https://www.jeonnam-gwangju.go.kr/boardList.do": make(JG_PAGE, "전남광주통합특별시", "movePage", table([]))}


class ProvincePress(unittest.TestCase):
    def test_parse_filter_and_links(self):
        rows = w.parse_province(ULSAN_PAGE, CFG["provinces"]["sites"][0])
        self.assertEqual(rows[1], {"id": "province:울산광역시:184850", "site": "울산광역시", "title": "울산시, 고려아연과 온산제련소 이차전지 소재 증설 투자협약",
                                   "dept": "투자유치과", "date": "2026-10-30",
                                   "url": "https://www.ulsan.go.kr/u/rep/bbs/view.do?mId=001004003001000000&bbsId=BBS_0000000000000027&dataId=184850"})
        cn = w.parse_province(CN_PAGE, CFG["provinces"]["sites"][1])
        self.assertEqual(cn[1]["url"], "https://www.chungnam.go.kr/cnportal/cnapcPressList/cnapcPress/view.do?nttId=2185400&menuNo=500498&pageIndex=1")
        items, check = w.province(CFG, NOW, None, http(province_routes()))
        by = {x["id"]: x for x in items}
        self.assertEqual(by["province:울산광역시:184850"]["companies"], ["고려아연"])
        self.assertEqual(by["province:충청남도:2185400"]["companies"], ["현대제철"])
        self.assertIn("province:울산광역시:184849", by)  # 석유화학 + 위기
        self.assertNotIn("province:울산광역시:184854", by)
        self.assertNotIn("province:충청남도:2185409", by)
        self.assertEqual(by["province:울산광역시:184800"]["companies"], ["S-OIL"])  # 울산 2쪽('page' 칸)
        jg = by["province:전남광주통합특별시:1080"]
        self.assertEqual((jg["companies"], jg["dept"], jg["date"]), (["LG화학", "롯데케미칼"], "", "2026-10-31"))
        self.assertEqual(jg["url"], "https://www.jeonnam-gwangju.go.kr/boardView.do?pageId=jngj22&boardId=JG_0000000003&seq=1080&movePage=1&recordCnt=10")
        self.assertNotIn("province:전남광주통합특별시:1081", by)
        self.assertEqual((check["status"], check["listed"], check["kept"]), ("ok", 8, 5))
        self.assertFalse(any(x["isNew"] for x in items))
        seen = []
        w.province(CFG, NOW, None, http(province_routes(seen=seen)))
        self.assertEqual(seen, [("울산광역시", {}), ("울산광역시", {"page": 2}), ("울산광역시", {"page": 3}), ("충청남도", {"pageUnit": "30"}),
                                ("전남광주통합특별시", {"recordCnt": "30"}), ("전남광주통합특별시", {"recordCnt": "30", "movePage": 2})])

    def test_blocked_runner_is_unconfirmed_and_keeps_rows(self):
        first, _ = w.province(CFG, NOW, None, http(province_routes()))
        items, check = w.province(CFG, NOW, {"province": first, "provinceRead": ["울산광역시", "충청남도"]}, http(province_routes(fail="울산광역시")))
        self.assertEqual(check["status"], "partial")
        self.assertIn("울산광역시 ConnectionError", check["error"])
        self.assertIn("province:울산광역시:184850", {x["id"] for x in items})


def g2b_item(no, title, winner, bizno, amount, buyer, date="2026-10-27"):
    return {"bidNtceNo": no, "bidNtceOrd": "000", "bidClsfcNo": "1", "rbidNo": "0", "bidNtceNm": title, "bidwinnrNm": winner,
            "bidwinnrBizno": bizno, "sucsfbidAmt": str(amount), "sucsfbidRate": "87.745", "dminsttNm": buyer, "fnlSucsfDate": date, "prtcptCnum": "5"}


# 11-02 probe 98(10-26~30 물품 낙찰) 운영 줄 형식
G2B_THNG = [g2b_item("R26BK01", "다목적 방사광가속기 전력인입공사 관급자재(전력케이블 부속재) 구입", "엘에스전선 주식회사", "1388147634", 2073720000, "충청북도"),
            g2b_item("R26BK02", "수원시 장안구청 대형버스 교체 구입", "현대자동차 주식회사", "1018109147", 228480000, "경기도 수원시 장안구"),
            g2b_item("R26BK03", "탈취제 구매", "세아화학", "5034870161", 85840170, "수도권매립지관리공사"),
            g2b_item("R26BK04", "부식 구매", "(주)씨엘에스푸드", "1428601419", 3720900, "법무부 부산소년원"),
            g2b_item("R26BK05", "배전반 구매", "효성중공업 주식회사", "1234567890", 1500000000, "한국수자원공사")]


def g2b_routes(fail=False, code="00"):
    def fn(method, url, kw):
        if fail:
            return Resp("", 503)
        op = url.rsplit("/", 1)[-1]
        items = G2B_THNG if op == "getScsbidListSttusThng" else []
        return Resp(payload={"response": {"header": {"resultCode": code, "resultMsg": "정상"},
                                          "body": {"items": items, "totalCount": len(items), "numOfRows": 999, "pageNo": 1}}})
    return {w.G2B_AWARD: fn}


class G2bAwards(unittest.TestCase):
    def test_beat_winners_only_big_flag_and_baseline(self):
        items, check = w.g2b_awards(CFG, "k", NOW, None, http(g2b_routes()))
        by = {x["winner"]: x for x in items}
        self.assertEqual(set(by), {"엘에스전선 주식회사", "현대자동차 주식회사", "효성중공업 주식회사"})  # 세아화학·씨엘에스푸드는 이름 규칙 밖
        ls = by["엘에스전선 주식회사"]
        self.assertEqual((ls["companies"], ls["amount"], ls["big"], ls["kind"], ls["buyer"]), (["LS전선"], 2073720000, True, "물품", "충청북도"))
        self.assertFalse(by["현대자동차 주식회사"]["big"])                  # 2.3억 관용차
        hy = by["효성중공업 주식회사"]
        self.assertEqual((hy["companies"], hy["related"], hy["big"]), ([], ["효성중공업"], False))  # 관련 기업은 큰 낙찰로 안 올림
        self.assertEqual((check["status"], check["read"], check["kept"]), ("ok", 5, 3))
        self.assertFalse(any(x["isNew"] for x in items))
        again, _ = w.g2b_awards(CFG, "k", NOW, {"g2bAwards": [x for x in items if x["winner"] != "현대자동차 주식회사"]}, http(g2b_routes()))
        self.assertEqual([x["winner"] for x in again if x["isNew"]], ["현대자동차 주식회사"])

    def test_unset_failure_and_provider_code(self):
        _, check = w.g2b_awards(CFG, "", NOW, None, http(g2b_routes()))
        self.assertEqual(check["status"], "unset")
        prev = {"g2bAwards": [{"id": "g2baward:x", "date": "2026-10-27", "winner": "엘에스전선 주식회사"}]}
        items, check = w.g2b_awards(CFG, "k", NOW, prev, http(g2b_routes(fail=True)))
        self.assertEqual(check["status"], "failed")
        self.assertEqual([x["id"] for x in items], ["g2baward:x"])  # 이전 줄 유지
        _, check = w.g2b_awards(CFG, "k", NOW, None, http(g2b_routes(code="22")))
        self.assertIn("결과코드 22", check["error"])


def cntrct(no, title, corps, amount, total="0", method="수의계약", buyer="조달청", date="2026-10-27"):
    corp = ",".join(f"[{i + 1}^주계약업체^국내^{n}^홍길동^대기업^999^{n}^^{b}]" for i, (n, b) in enumerate(corps))
    return {"untyCntrctNo": no, "cntrctNm": title, "corpList": corp, "thtmCntrctAmt": str(amount), "totCntrctAmt": total,
            "cntrctCnclsMthdNm": method, "dminsttList": f"[1^1234567^{buyer}^중앙행정기관^^^]", "cntrctInsttNm": "조달청 서울지방조달청",
            "cntrctCnclsDate": date, "cntrctDate": date, "cntrctPrd": "2026.10.27~2027.10.26", "ntceNo": "", "rgstDt": f"{date} 10:00:00"}


# 12-01 탐침(계약정보서비스) 업체 칸 꼴: '[1^주계약업체^국내^업체명^대표자^업체구분^999^업체명^^사업자번호]'
CNTRCT_THNG = [cntrct("R26TA0000001", "철근 단가계약(2026년 하반기)", [("현대제철 주식회사", "6108111111")], 52_300_000_000, "52300000000", "제한경쟁"),
               cntrct("R26TA0000002", "관용차 구매", [("현대자동차 주식회사", "1018109147")], 45_000_000),
               cntrct("R26TA0000003", "탈취제 구매", [("세아화학", "5034870161")], 85_840_170),
               cntrct("R26TA0000004", "배전반 공동구매", [("(주)대한전기", "1111111111"), ("효성중공업 주식회사", "1234567890")], 1_500_000_000)]


def contract_routes(items=None, code="00", fail=False, total=None, seen=None):
    def fn(method, url, kw):
        if seen is not None:
            seen.append((url.rsplit("/", 1)[-1], kw["params"]["inqryBgnDt"], kw["params"]["pageNo"]))
        if fail:
            return Resp("", 503)
        rows = (CNTRCT_THNG if items is None else items) if url.endswith("getCntrctInfoListThng") else []
        return Resp(payload={"response": {"header": {"resultCode": code, "resultMsg": "정상"},
                                          "body": {"items": rows, "totalCount": total if total is not None else len(rows), "numOfRows": 999, "pageNo": 1}}})
    return {w.G2B_CONTRACT: fn}


class G2bContracts(unittest.TestCase):
    def test_beat_contractors_amounts_and_baseline(self):
        items, cur, check = w.g2b_contracts(CFG, "k", NOW, None, http(contract_routes()))
        by = {x["contractNo"]: x for x in items}
        self.assertEqual(set(by), {"R26TA0000001", "R26TA0000002", "R26TA0000004"})   # 세아화학은 이름 규칙 밖
        hs = by["R26TA0000001"]
        self.assertEqual((hs["companies"], hs["amount"], hs["total"], hs["big"], hs["method"], hs["buyer"], hs["kind"]),
                         (["현대제철"], 52_300_000_000, 52_300_000_000, True, "제한경쟁", "조달청", "물품"))
        self.assertFalse(by["R26TA0000002"]["big"])                    # 4,500만원 관용차
        joint = by["R26TA0000004"]
        self.assertEqual((joint["companies"], joint["related"], joint["big"], joint["partners"], joint["corp"]),
                         ([], ["효성중공업"], False, 2, "효성중공업 주식회사"))    # 공동계약 — 관련 기업은 큰 계약으로 안 올림
        self.assertFalse(any(x["isNew"] for x in items))               # 첫 실행은 기준선
        self.assertEqual((check["status"], check["read"], check["kept"]), ("ok", 4, 3))
        self.assertEqual(cur["물품"], NOW.strftime("%Y%m%d%H%M"))
        # 다음 실행: 새 계약은 isNew, 같은 계약번호의 금액이 바뀌면 앞 금액을 남긴다
        later = NOW + dt.timedelta(hours=7)
        rows = [cntrct("R26TA0000001", "철근 단가계약(2026년 하반기)", [("현대제철 주식회사", "6108111111")], 60_100_000_000, "60100000000", "제한경쟁"),
                cntrct("R26TA0000009", "전력케이블 구매", [("엘에스전선 주식회사", "1388147634")], 2_073_720_000)]
        seen = []
        again, cur2, _ = w.g2b_contracts(CFG, "k", later, {"g2bContracts": items, "g2bContractsCursor": cur}, http(contract_routes(rows, seen=seen)))
        by = {x["contractNo"]: x for x in again}
        self.assertTrue(by["R26TA0000009"]["isNew"] and by["R26TA0000009"]["big"])
        self.assertEqual((by["R26TA0000001"]["prevAmount"], by["R26TA0000001"]["amount"], by["R26TA0000001"]["isNew"]), (52_300_000_000, 60_100_000_000, False))
        start = (NOW - dt.timedelta(minutes=30)).strftime("%Y%m%d%H%M")
        self.assertEqual({b for op, b, _ in seen}, {start})           # 지난 실행 끝 − 30분부터
        self.assertEqual(cur2["물품"], later.strftime("%Y%m%d%H%M"))

    def test_same_reference_number_is_a_change_not_a_new_contract_12_01(self):
        # 12-01 운영: 효성중공업 「광주제1하수처리장 … DCS 부품 개량 공사」가 R26TE20390721(약 0.6억) 뒤 R26TE20431170(약 1억)으로 다시 —
        # 계약참조번호(cntrctRefNo)가 같으면 새 계약이 아니라 그 계약의 변경(앞 금액을 남김)
        first = [dict(cntrct("R26TE20390721", "하수처리장 DCS 부품 개량 공사", [("현대제철 주식회사", "6108111111")], 62_958_500), cntrctRefNo="R26BK01800001")]
        items, cur, _ = w.g2b_contracts(CFG, "k", NOW, None, http(contract_routes(first)))
        later = NOW + dt.timedelta(hours=7)
        rows = [dict(cntrct("R26TE20431170", "하수처리장 DCS 부품 개량 공사", [("현대제철 주식회사", "6108111111")], 100_000_000), cntrctRefNo="R26BK01800001"),
                dict(cntrct("R26TE20431171", "철근 구매", [("현대제철 주식회사", "6108111111")], 2_000_000_000), cntrctRefNo="R26BK01800002")]
        again, _, _ = w.g2b_contracts(CFG, "k", later, {"g2bContracts": items, "g2bContractsCursor": cur}, http(contract_routes(rows)))
        by = {x["contractNo"]: x for x in again}
        nxt = by["R26TE20431170"]
        self.assertEqual((nxt["isNew"], nxt["sameRef"], nxt["prevAmount"], nxt["amount"]), (False, "R26TE20390721", 62_958_500, 100_000_000))
        self.assertTrue(nxt["changedAt"])
        self.assertTrue(by["R26TE20431171"]["isNew"])                     # 참조번호가 다르면 새 계약
        self.assertNotIn("sameRef", by["R26TE20431171"])

    def test_page_cap_keeps_cursor_and_failures(self):
        prev_cur = {"물품": "202610270800"}
        items, cur, check = w.g2b_contracts(CFG, "k", NOW, {"g2bContracts": [], "g2bContractsCursor": prev_cur}, http(contract_routes(total=99_999)))
        self.assertEqual(cur["물품"], "202610270800")                 # 다 못 읽으면 시작점을 옮기지 않는다
        self.assertIn("물품 99999건 중", check["error"])
        _, _, check = w.g2b_contracts(CFG, "", NOW, None, http(contract_routes()))
        self.assertEqual(check["status"], "unset")
        prev = {"g2bContracts": [{"id": "g2bcntrct:x", "date": "2026-10-27", "corp": "엘에스전선 주식회사"}]}
        items, _, check = w.g2b_contracts(CFG, "k", NOW, prev, http(contract_routes(fail=True)))
        self.assertEqual((check["status"], [x["id"] for x in items]), ("failed", ["g2bcntrct:x"]))
        _, _, check = w.g2b_contracts(CFG, "k", NOW, None, http(contract_routes(code="22")))
        self.assertIn("결과코드 22", check["error"])
        # 계약일이 90일보다 오래됐어도 이번에 등록된 줄은 남긴다(변경계약 — 12-01 탐침)
        old_row = [cntrct("R26TA0000010", "전선 단가계약 변경", [("대한전선 주식회사", "1")], 300_000_000, date="2026-03-02")]
        items, _, _ = w.g2b_contracts(CFG, "k", NOW, None, http(contract_routes(old_row)))
        self.assertEqual([x["contractNo"] for x in items], ["R26TA0000010"])
        # 오래 쉬었어도 이틀 전보다 앞은 읽지 않는다
        seen = []
        w.g2b_contracts(CFG, "k", NOW, {"g2bContracts": [], "g2bContractsCursor": {"물품": "202609010000"}}, http(contract_routes(seen=seen)))
        self.assertEqual(seen[0][1], (NOW - dt.timedelta(days=2)).strftime("%Y%m%d%H%M"))

    def test_corp_entries(self):
        self.assertEqual(w.corp_entries("[1^주계약업체^국내^(주)동국제강^홍^대기업^999^(주)동국제강^^104-81-12345]"),
                         [{"name": "(주) 동국제강", "bizno": "1048112345", "role": "주계약업체"}])
        self.assertEqual(w.corp_entries(""), [])
        self.assertEqual(w.buyer_names("[1^1234567^조달청^중앙^^^],[2^7654321^국방부^중앙^^^]"), ["조달청", "국방부"])


def nps_row(no, name, code, day, kind="임시주총", sn=""):
    return (f'<tr> <td class="no">{no}</td> <td class="title"><a href="javascript:fnc_goDetail(\'{sn}\',\'0095000\',\'{code}\',\'{day.replace("/", "")}\',\'2\');">{name}</a></td>'
            f' <td>{code}</td> <td>{day}</td> <td>{kind}</td> </tr>')


# 12-01 운영 그대로(목록 첫 쪽 일부·현대위아 상세 표)
NPS_HEAD = '<table><tr><th>번호</th><th>회사명</th><th>코드</th><th>주총일자</th><th>구분</th></tr><tr> <td class="no">공지</td> <td class="title"><a href="#">(주)크리스에프엔씨 N</a></td> <td>11079</td> <td>2023-09-22</td> <td>임시주총</td> </tr>'
NPS_DETAIL = ('<table> <caption>의결권행사내역 표</caption> <thead> <tr> <th scope="col">의안번호</th> <th scope="col">의안내용</th> <th scope="col">행사내용</th>'
              ' <th scope="col">반대시 사유</th> <th scope="col">근거조항</th> </tr> </thead> <tbody> <tr> <td>제1호</td><!-- 의안번호 --> <td>영업양도 승인의 건</td>'
              '<!-- 의안내용 --> <td>기권</td><!-- 행사내용 --> <td>주식매수청구권 확보</td><!-- 반대시사유 --> <td>세부기준 39조</td><!-- 근거조항 --> </tr> </tbody> </table>')


def nps_routes(pages, details=None, fail_list=False):
    def lst(method, url, kw):
        if fail_list:
            return Resp("", 503)
        p = int((kw.get("params") or {}).get("pageIndex", 1))
        return Resp(NPS_HEAD + "".join(pages.get(p, [])) + "</table>")

    def det(method, url, kw):
        code = (kw.get("params") or {}).get("pblcnInstCdVl")
        return Resp((details or {}).get(code, NPS_DETAIL))
    return {w.NPS_LIST: lst, w.NPS_DETAIL: det}


class NpsVotes(unittest.TestCase):
    PAGE1 = [nps_row(705, "현대위아(주)", "01121", "2026/11/27"), nps_row(704, "에이치엠엠(주)", "01120", "2026/11/25"),
             nps_row(703, "현대로템(주)", "06435", "2026/11/25"), nps_row(702, "현대모비스(주)", "01233", "2026/11/24")]

    def test_parse_list_and_detail(self):
        rows = w.parse_nps_list(NPS_HEAD + "".join(self.PAGE1))
        self.assertEqual([r["no"] for r in rows], [705, 704, 703, 702])   # '공지' 줄은 뺌
        self.assertEqual(rows[0], {"no": 705, "name": "현대위아 (주)", "code": "01121", "kind": "임시주총", "meetingDate": "2026-11-27",
                                   "args": {"edwmVtrtUseSn": "", "dataPvsnInstCdVl": "0095000", "pblcnInstCdVl": "01121", "gmosYmd": "20261127", "gmosKindCd": "2"}})
        self.assertEqual(w.parse_nps_detail(NPS_DETAIL), [{"no": "제1호", "title": "영업양도 승인의 건", "vote": "기권", "reason": "주식매수청구권 확보", "basis": "세부기준 39조"}])

    def test_beat_rows_only_baseline_then_new(self):
        cfg = flat_cfg()
        first = http(nps_routes({1: self.PAGE1}))
        items, top, chk = w.nps_votes(cfg, NOW, None, first)
        self.assertEqual(sorted(x["companies"][0] for x in items), ["현대모비스", "현대위아"])   # 현대로템(계열사)·HMM은 출입처 아님
        self.assertEqual((top, chk["status"], chk["read"]), (705, "ok", 2))
        self.assertFalse(any(x["isNew"] for x in items))                    # 첫 실행은 기준선
        mob = next(x for x in items if x["companies"] == ["현대모비스"])
        self.assertEqual((mob["meetingDate"], mob["votes"], mob["agenda"][0]["reason"]), ("2026-11-24", ["기권"], "주식매수청구권 확보"))
        self.assertIn("getOHEF0010M0.do?", mob["url"])
        self.assertIn("pblcnInstCdVl=01233", mob["url"])
        prev = {"npsVotes": items, "npsTopNo": top}
        page = [nps_row(706, "엘지화학(주)", "05191", "2026/12/03", "정기주총")] + self.PAGE1
        det = {"05191": NPS_DETAIL.replace("영업양도 승인의 건", "사외이사 선임의 건").replace("<td>기권</td>", "<td>반대</td>").replace("주식매수청구권 확보", "독립성 훼손 우려")}
        h = http(nps_routes({1: page}, det))
        items2, top2, chk2 = w.nps_votes(cfg, NOW + dt.timedelta(hours=8), prev, h)
        new = [x for x in items2 if x["isNew"]]
        self.assertEqual([x["companies"] for x in new], [["LG화학"]])
        self.assertEqual((new[0]["votes"], new[0]["agenda"][0]["reason"], top2, chk2["read"]), (["반대"], "독립성 훼손 우려", 706, 1))   # 이미 읽은 상세는 다시 안 읽음
        self.assertEqual(chk2["kept"], 1)
        _, _, chk3 = w.nps_votes(cfg, NOW + dt.timedelta(hours=16), {"npsVotes": items2, "npsTopNo": top2}, http(nps_routes({1: page}, det)))
        self.assertEqual(chk3["kept"], 0)   # 12-23: 지난 실행에 처음 본 줄은 이번 실행 '신규'로 세지 않는다

    def test_more_pages_until_seen_and_failures_unconfirmed(self):
        cfg = flat_cfg()
        pages = {p: [nps_row(800 - (p - 1) * 10 - i, f"회사{p}{i}(주)", "99999", "2026/11/20") for i in range(10)] for p in range(1, 5)}
        pages[4][3] = nps_row(767, "포스코홀딩스(주)", "00549", "2026/11/20")
        sess = FakeSession(nps_routes(pages))
        items, top, chk = w.nps_votes(cfg, NOW, {"npsVotes": [], "npsTopNo": 765}, w.Http(sess, sleep=lambda s: None, gap=0))
        asked = [c[2]["pageIndex"] for c in sess.calls if c[1] == w.NPS_LIST]
        self.assertEqual(asked, [1, 2, 3, 4])   # 765가 4쪽(770~761)에 나올 때까지
        self.assertEqual([x["companies"] for x in items], [["포스코홀딩스"]])
        self.assertEqual(chk["status"], "ok")
        items, top, chk = w.nps_votes(cfg, NOW, {"npsVotes": items, "npsTopNo": 800}, http(nps_routes({}, fail_list=True)))
        self.assertEqual((chk["status"], top, len(items)), ("failed", 800, 1))   # 실패는 미확인 — 저장분 그대로
        self.assertIn("HTTP 503", chk["error"])

    def test_numbering_reset_reads_more_and_remembers_new_top(self):
        cfg = flat_cfg()
        pages = {p: [nps_row(40 - (p - 1) * 10 - i, f"회사{p}{i}(주)", "99999", "2027/01/10") for i in range(10)] for p in range(1, 5)}
        pages[3][2] = nps_row(18, "현대제철(주)", "00402", "2027/01/09")
        sess = FakeSession(nps_routes(pages))
        items, top, chk = w.nps_votes(cfg, NOW, {"npsVotes": [], "npsTopNo": 812}, w.Http(sess, sleep=lambda s: None, gap=0))
        self.assertEqual([c[2]["pageIndex"] for c in sess.calls if c[1] == w.NPS_LIST], [1, 2, 3, 4, 5])   # 5쪽은 빈 쪽(끝)
        self.assertEqual((top, [x["companies"] for x in items]), (40, [["현대제철"]]))
        self.assertEqual(chk["status"], "partial")
        self.assertIn("번호가 다시 매겨짐", chk["error"])

    def test_few_deleted_rows_are_not_a_numbering_reset_12_23(self):
        # 12-23 08:30: 맨 위 번호가 지난 실행보다 조금 작아졌다(지워진 글) — 15쪽을 더 읽고 '다시 매겨짐'으로 남기지 않는다
        cfg = flat_cfg()
        pages = {p: [nps_row(810 - (p - 1) * 10 - i, f"회사{p}{i}(주)", "99999", "2026/12/20") for i in range(10)] for p in range(1, 4)}
        pages[1][0] = nps_row(810, "현대제철(주)", "00402", "2026/12/19")
        sess = FakeSession(nps_routes(pages))
        items, top, chk = w.nps_votes(cfg, NOW, {"npsVotes": [], "npsTopNo": 812}, w.Http(sess, sleep=lambda s: None, gap=0))
        self.assertEqual([c[2]["pageIndex"] for c in sess.calls if c[1] == w.NPS_LIST], [1, 2])
        self.assertEqual((chk["status"], top, [x["companies"] for x in items]), ("ok", 810, [["현대제철"]]))
        self.assertNotIn("error", chk)

    def test_holding_companies_by_code(self):
        cfg = json.loads(json.dumps(CFG))
        items, _, _ = w.nps_votes(cfg, NOW, None, http(nps_routes({1: [nps_row(10, "(주)엘에스", "00626", "2026/03/20", "정기주총"),
                                                                        nps_row(9, "엘에스바이오(주)", "12345", "2026/03/20", "정기주총")]})))
        self.assertEqual([x["companies"] for x in items], [["LS지주"]])


def agenda_row(no, kind, sn, title, date, posted):
    return (f'<tr> <td>{no}</td> <td>{kind}</td> <td class="p-subject"> <!-- 의안 클릭시 상세화면으로 이동 --> <a href="./selectDlbrMtrView.do?pageUnit=10&amp;pageIndex=1'
            f'&amp;searchCnd=all&amp;key=9&amp;dlbrMtrSn={sn}"> <span class="p-table__text">{title}</span> </a> </td> <td>{date}</td> <td>심판총괄담당관</td> <td>{posted}</td> <td>215</td> </tr>')


def hwpx(text):
    import io as _io
    import zipfile as _zf
    buf = _io.BytesIO()
    with _zf.ZipFile(buf, "w") as z:
        z.writestr("Contents/section0.xml", f"<hs:sec><hp:p><hp:t>{text}</hp:t></hp:p></hs:sec>")
    return buf.getvalue()


class FileResp(Resp):
    def __init__(self, content):
        super().__init__("", 200)
        self.content = content


# 12-01 운영 글자 꼴(제33회 제3소회의 의안 — 한글 파일 배분 정렬 빈칸·제어 문자 찌꺼기 포함)
AGENDA_TEXT = ("捤獥 汤捯 제33회 제3소회의 의안 1. 회의일시: 2026. 11. 30.(월) 10:00 ~ 3. 의결사항 번호 사건번호 안건명 담당부서 시간 1 2026하도0981 "
               "(주)OO의 하 도 급 거래행위 관련 동의의결 절차 개시 신청의 건 제조하도급조사과 10:00 2 2026신하1422 우 람종합건설(주)의 시정조치불이행에 대한 건 "
               "신산업하도급조사과 10:30 3 2026서감0777 [구술] 현 대제철(주)의 부당한 공동행위에 대한 건 카르텔조사과 11:00 4 2026경제0102 포스코이앤씨(주)의 "
               "하도급법 위반행위에 대한 건 건설하도급과 ※ 위 의안은 공정거래위원회 기자단 규약에 따라 엠바고가 설정되어 있을 수 있으므로")


def agenda_routes(rows, text=AGENDA_TEXT, fail=False):
    def lst(method, url, kw):
        return Resp("", 503) if fail else Resp("<table>" + "".join(rows) + "</table>")

    def view(method, url, kw):
        sn = (kw.get("params") or {}).get("dlbrMtrSn")
        return Resp(f'<a href="/downloadPrgrmAtflFile.do?atflNo=1&amp;atflSeCd=DLBR&amp;atflMnno=DLBR_000000{sn}&amp;atflTyCd=IN" class="p-attach__link">의안.hwpx</a>')

    def file(method, url, kw):
        return FileResp(hwpx(text))
    return {w.FTC_AGENDA_LIST: lst, w.FTC_AGENDA_VIEW: view, "https://www.ftc.go.kr/downloadPrgrmAtflFile.do": file}


class FtcAgenda(unittest.TestCase):
    ROWS = [agenda_row(2161, "제3소회의", "2173", "제33회 제3소회의 의안", "2026-11-30", "2026-11-27")]

    def test_list_cases_and_spaced_names(self):
        rows = w.parse_agenda_list("".join(self.ROWS))
        self.assertEqual(rows, [{"no": 2161, "kind": "제3소회의", "sn": "2173", "title": "제33회 제3소회의 의안", "date": "2026-11-30", "posted": "2026-11-27"}])
        cases = w.agenda_cases(AGENDA_TEXT)
        self.assertEqual([c["no"] for c in cases], ["2026하도0981", "2026신하1422", "2026서감0777", "2026경제0102"])
        self.assertEqual(cases[1]["name"], "우 람종합건설(주)의 시정조치불이행에 대한 건")
        self.assertEqual(cases[2]["name"], "현 대제철(주)의 부당한 공동행위에 대한 건")   # '[구술]' 머리표는 뗌
        # 12-01 운영: 병합 심리는 사건번호만 잇달아 나오고 이름은 마지막에 한 번
        merged = w.agenda_cases("번호 사건번호 안건명 1 2026기결0601 2026기결0152 2026기결0153 2026기결0154 [구술] (병합심리) ㈜대한항공 등 5개 항공운송사업자의 "
                                "기업결합 제한규정위반행위에 대한 건 기업결합과 2 2026기결0572 대한항공 및 소속 직원들의 조사방해행위에 대한 건")
        self.assertEqual([c["name"][:9] for c in merged], ["㈜대한항공 등 5"] * 4 + ["대한항공 및 소속"])
        self.assertEqual([c.get("merged", False) for c in merged], [True, True, True, False, False])

    def test_beat_cases_baseline_then_new(self):
        cfg = json.loads(json.dumps(CFG))
        items, chk = w.ftc_agenda(cfg, NOW, None, http(agenda_routes(self.ROWS)))
        self.assertEqual((chk["status"], chk["listed"], chk["read"], chk["kept"]), ("ok", 1, 1, 1))
        a = items[0]
        self.assertFalse(a["isNew"])                                         # 첫 실행은 기준선
        named = [c for c in a["cases"] if c["companies"]]
        self.assertEqual([(c["no"], c["companies"]) for c in named], [("2026서감0777", ["현대제철"])])   # 포스코이앤씨는 계열사 — 포스코 아님
        self.assertIn("dlbrMtrSn=2173", a["url"])
        rows = [agenda_row(2162, "전원회의", "2174", "제34회 전원회의 의안", "2026-12-04", "2026-11-30")] + self.ROWS
        sess = FakeSession(agenda_routes(rows))
        items2, chk2 = w.ftc_agenda(cfg, NOW, {"ftcAgenda": items}, w.Http(sess, sleep=lambda s: None, gap=0))
        self.assertEqual([x["sn"] for x in items2 if x["isNew"]], ["2174"])
        self.assertEqual(chk2["read"], 1)                                    # 읽은 의안은 다시 안 읽음

    def test_failures_are_unconfirmed_and_retried(self):
        cfg = json.loads(json.dumps(CFG))
        items, chk = w.ftc_agenda(cfg, NOW, {"ftcAgenda": []}, http(agenda_routes(self.ROWS, fail=True)))
        self.assertEqual((chk["status"], items), ("failed", []))
        items, chk = w.ftc_agenda(cfg, NOW, {"ftcAgenda": []}, http(agenda_routes(self.ROWS, text="")))
        self.assertEqual(chk["status"], "partial")
        self.assertIn("파일 형식 미상", items[0]["fileError"])
        items2, chk2 = w.ftc_agenda(cfg, NOW, {"ftcAgenda": items}, http(agenda_routes(self.ROWS)))
        self.assertEqual((chk2["read"], "fileError" in items2[0], items2[0]["isNew"]), (1, False, True))   # 다음 실행에 다시 읽고, 신규 표시는 처음 잡힌 때 것


class RunDoc(unittest.TestCase):
    def test_document_shape_and_unset_kepco_not_partial(self):
        routes = {**ftc_routes([KUMHO]), **komis_routes({"MNRL0023": komis_series("2026-01-01", "2026-10-26")}), **motir_routes(), **ftc_press_routes(), **briefing_routes(), **province_routes(),
                  **nps_routes({1: NpsVotes.PAGE1}), **agenda_routes(FtcAgenda.ROWS)}
        hp = http(routes)
        prev = {"decisions": [{"id": "ftc:옛의결서", "title": "앞서 받은 의결서"}], "ftcSeen": ["ftc:옛의결서"]}
        doc = w.run(flat_cfg(), now=NOW, previous=prev, http=hp, kepco_key="")
        self.assertEqual(doc["schema"], "kr_signals/v1")
        self.assertEqual(doc["status"], "complete")                          # 끈 원천('off')은 일부 실패가 아니다
        # 12-18 기자 결정: 공정위 의결서(case.ftc.go.kr — robots.txt가 막음)는 부르지 않고, 받아 둔 목록은 그대로
        self.assertFalse([c for c in hp.s.calls if "case.ftc.go.kr" in c[1]])
        self.assertEqual((doc["checks"][0]["status"], doc["decisions"][0]["id"], doc["ftcSeen"]), ("off", "ftc:옛의결서", ["ftc:옛의결서"]))
        self.assertEqual([c["source"] for c in doc["checks"]], ["공정위 의결서", "한전 전자입찰", "산업통상부 보도자료", "공정위 보도자료", "정책브리핑 부처 보도자료", "시·도 보도자료", "나라장터 낙찰", "나라장터 계약", "국민연금 의결권 행사", "공정위 심의안건", "KOMIS 아연"])
        self.assertEqual(doc["confirmedScoops"], 0)
        self.assertTrue(isinstance(doc["prices"], list) and doc["prices"])
        # 12-13: 규칙 문장의 부처도 설정에서 — 재정경제부·보건복지부를 더한 뒤에도 다섯 부처만 적혀 있었다
        rule = next(r for r in doc["rules"] if r.startswith("정책브리핑 부처 보도자료"))
        self.assertIn("재정경제부·보건복지부", rule)


if __name__ == "__main__":
    unittest.main()


class RefreshOldRowNames(unittest.TestCase):
    """12-19: 남겨 둔 예전 줄은 규칙을 고쳐도 옛 출입처 이름 그대로였다(부처 보도자료 12-03 '기아'만) — 공정위 보도·산업부·시·도 보도자료도 같다."""

    def old(self, iid, title, **extra):
        return {"id": iid, "title": title, "date": NOW.date().isoformat(), "url": "https://example.invalid/x",
                "companies": ["기아"], "firstSeen": "2026-12-03T09:00:00+09:00", "isNew": False, **extra}

    def test_old_rows_get_current_names_12_19(self):
        title = "현대·기아 등 자발적 시정조치(리콜)"
        prev = self.old("ftcpress:old", title, related=[], dept="기업집단정책과")
        items, _ = w.ftc_press(CFG, NOW, {"ftcPress": [prev]}, http(ftc_press_routes()))
        row = {x["id"]: x for x in items}["ftcpress:old"]
        self.assertEqual((row["companies"], row["firstSeen"]), (["기아", "현대차"], "2026-12-03T09:00:00+09:00"))
        prev = self.old("motir:old", title, dept="자동차과", kind="보도자료", trade=None)
        items, _ = w.motir(CFG, NOW, {"motir": [prev]}, http(motir_routes()))
        self.assertEqual({x["id"]: x for x in items}["motir:old"]["companies"], ["기아", "현대차"])
        prev = self.old("province:울산광역시:old", title, site="울산광역시")
        items, _ = w.province(CFG, NOW, {"province": [prev], "provinceRead": ["울산광역시"]}, http(province_routes()))
        self.assertEqual({x["id"]: x for x in items}["province:울산광역시:old"]["companies"], ["기아", "현대차"])
