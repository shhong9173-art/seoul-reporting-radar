"""미국 로비 공개(LDA) 감시 — LDA 공개 API(DRF) 응답 모양(lda.senate.gov 시절 공개 예시: filing_uuid·filing_type_display·registrant·client·
income·lobbying_activities·dt_posted·filing_document_url)으로."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_lobbying_watch as w  # noqa: E402

NOW = dt.datetime(2026, 12, 7, 9, 0, tzinfo=w.KST)


def filing(uuid, client, registrant, posted, typ="RR", display="Registration", income=None, expenses=None, acts=None, year=2026, period=None,
           foreign=None, effective=None):
    return {"filing_uuid": uuid, "filing_type": typ, "filing_type_display": display, "filing_year": year, "filing_period_display": period,
            "registrant": {"id": 1, "name": registrant}, "client": {"id": 2, "name": client, "general_description": "Automobile manufacturer"},
            "income": income, "expenses": expenses, "lobbying_activities": acts or [], "foreign_entities": foreign or [],
            "dt_posted": f"{posted}T10:00:00-05:00", "effective_date": effective,
            "filing_document_url": f"https://lda.gov/filings/public/filing/{uuid}/print/"}


CONNECTED = {"general_issue_code": "TRD", "general_issue_code_display": "Trade (domestic/foreign)",
             "description": "Issues related to the Department of Commerce connected vehicle rule (ICTS), Section 232 tariffs on automobiles and parts.",
             "government_entities": [{"name": "U.S. SENATE"}, {"name": "Commerce, Dept of (DOC)"}]}
HMA_NEW = filing("aaa-1", "HYUNDAI MOTOR AMERICA", "CAPITOL COUNSEL LLC", "2026-12-01", acts=[CONNECTED],
                 foreign=[{"name": "Hyundai Motor Company", "country": "KOR"}], effective="2026-11-20")
KIA_Q3 = filing("bbb-2", "KIA AMERICA, INC.", "KIA AMERICA, INC.", "2026-10-20", typ="Q3", display="3rd Quarter - Report", expenses="420000.00",
                acts=[{"general_issue_code": "AUT", "general_issue_code_display": "Automotive Industry", "description": "Vehicle theft; EV tax credits.",
                       "government_entities": [{"name": "Transportation, Dept of (DOT)"}]}], period="3rd Quarter (Jul 1 - Sep 30)")
ROTEM = filing("ccc-3", "HYUNDAI ROTEM USA", "SOME FIRM", "2026-12-02")              # 계열사 — 출입처 아님
AERO = filing("ddd-4", "HANWHA AEROSPACE USA", "SOME FIRM", "2026-12-02")             # 계열사 — 출입처 아님
QCELLS_AMEND = filing("eee-5", "HANWHA QCELLS USA CORP", "AKIN GUMP", "2026-12-03", typ="RA", display="Registration Amendment")
POSCO_INTL = filing("fff-6", "POSCO INTERNATIONAL AMERICA", "SOME FIRM", "2026-12-03")  # 포스코인터내셔널 — 포스코 아님
OLD = filing("ggg-7", "HYUNDAI MOTOR AMERICA", "OLD FIRM", "2026-10-01", typ="RT", display="Termination", effective="2026-09-30")


PAGES = {}


class R:
    def __init__(self, status, data=None):
        self.status_code, self._data = status, data

    def json(self):
        return self._data


def fake(by_q, fail=None, log=None):
    def get(url, params=None, headers=None, timeout=None):
        if params is None:   # 다음 쪽
            if log is not None:
                log.append((url, None, headers.get("Authorization")))
            return R(200, PAGES[url])
        q = params["client_name"]
        if log is not None:
            log.append((url, dict(params), headers.get("Authorization")))
        if fail and q in fail:
            v = fail[q]
            if isinstance(v, Exception):
                raise v
            return R(v)
        return R(200, {"count": len(by_q.get(q, [])), "next": None, "previous": None, "results": by_q.get(q, [])})
    return get


class Rules(unittest.TestCase):
    def test_beat_rules_skip_affiliates(self):
        self.assertEqual([w.beat_of(n) for n in ("HYUNDAI MOTOR AMERICA", "Hyundai Motor Group Metaplant America", "HYUNDAI ROTEM USA",
                                                  "KIA AMERICA, INC.", "HANWHA QCELLS USA CORP", "HANWHA AEROSPACE USA", "POSCO AMERICA",
                                                  "POSCO INTERNATIONAL AMERICA", "LS GREENLINK USA", "Hyundai Power Transformers USA", "SK BATTERY AMERICA",
                                                  "CRUCIBLE METALS")],
                         ["현대차", "현대차", None, "기아", "한화솔루션", None, "포스코", None, "LS전선", "HD현대일렉트릭", None, "고려아연"])

    def test_kinds(self):
        self.assertEqual([w.kind_of(f) for f in (HMA_NEW, KIA_Q3, QCELLS_AMEND, OLD)],
                         [("새 등록(LD-1)", "A"), ("분기 보고(LD-2)", "B"), ("정정", "C"), ("종료", "B")])

    def test_event_text(self):
        r = w.row_of(HMA_NEW)
        t = w.event_text(r)
        self.assertIn("미국 로비 공개(LDA) 새 등록(LD-1): HYUNDAI MOTOR AMERICA ← 로비 회사 CAPITOL COUNSEL LLC", t)
        self.assertIn("쟁점 무역 · 구체 쟁점 «Issues related to the Department of Commerce connected vehicle rule (ICTS)", t.replace("쟁점 무역 · ", "쟁점 무역 · "))
        self.assertIn("접촉 기관 U.S. SENATE, Commerce, Dept of (DOC) · 외국 지배 법인 Hyundai Motor Company · 효력일 2026-11-20 · 게시 2026-12-01", t)
        hmg = w.event_text(w.row_of(filing("x", "HYUNDAI MOTOR COMPANY", "HMG WASHINGTON DC, LLC", "2026-11-25")))   # 12-07 실제 첫 실행 신고
        self.assertIn("HYUNDAI MOTOR COMPANY ← 등록자(같은 그룹 대관 법인) HMG WASHINGTON DC, LLC", hmg)
        k = w.event_text(w.row_of(KIA_Q3))
        self.assertIn("자체 로비(회사가 직접 등록) · 2026 3rd Quarter (Jul 1 - Sep 30) · 보고 금액 $420,000(자체 지출) · 쟁점 자동차", k)

    def test_long_specific_issue_is_marked_cut(self):   # 12-12 기아·현대차 LD-1(HMG WASHINGTON DC) 쟁점이 'Review of the United St'에서 끊겨 보임
        long_desc = ("H.R. 8730/S. 4429, Connected Vehicle Security Act of 2026, Emerging technology policy; Trade and tariff issues impacting "
                     "the automotive industry, Section 232 investigation on industrial machinery, Review of the United States-Mexico-Canada Agreement.")
        acts = [{"general_issue_code": "TRD", "general_issue_code_display": "Trade (domestic/foreign)", "description": long_desc, "government_entities": []}]
        t = w.event_text(w.row_of(filing("y", "KIA CORPORATION", "HMG WASHINGTON DC, LLC", "2026-12-04", acts=acts)))
        self.assertIn("Review of the United St …»", t)
        short = w.event_text(w.row_of(HMA_NEW))
        self.assertIn("Section 232 tariffs on automobiles and parts.»", short)
        self.assertNotIn(" …»", short)


class Run(unittest.TestCase):
    def setUp(self):   # 연간 합계 질의는 Totals에서 따로 본다
        self._due = w.totals_due
        w.totals_due = lambda prev, now: False

    def tearDown(self):
        w.totals_due = self._due

    def test_first_run_baseline_with_14_day_rule_and_affiliates_out(self):
        by_q = {"Hyundai": [QCELLS_AMEND, ROTEM, HMA_NEW, KIA_Q3, OLD], "Hanwha": [QCELLS_AMEND, AERO], "POSCO": [POSCO_INTL], "Kia America": [KIA_Q3]}
        log = []
        doc = w.run(NOW, None, get=fake(by_q, log=log), sleep=lambda s: None)
        self.assertEqual(doc["status"], "ok")
        got = {x["id"]: x for x in doc["items"]}
        self.assertEqual(sorted(got), ["lda:aaa-1", "lda:bbb-2", "lda:eee-5"])   # 로템·에어로스페이스·포스코인터내셔널 빠짐, 10-01 종료는 60일 창 밖
        self.assertEqual((got["lda:aaa-1"]["baseline"], got["lda:eee-5"]["baseline"], got["lda:bbb-2"]["baseline"]), (False, False, True))
        self.assertEqual(doc["fresh"], 2)
        self.assertEqual((got["lda:aaa-1"]["company"], got["lda:aaa-1"]["tier"]), ("현대차", "A"))
        self.assertEqual(log[0][1], {"client_name": "Hyundai", "ordering": "-dt_posted", "filing_dt_posted_after": "2026-10-08", "page_size": 25})
        self.assertIsNone(log[0][2])   # 키 없으면 익명
        self.assertEqual(len(log), len(w.QUERIES))

    def test_zero_rows_between_quarters_is_quiet_not_format_change_12_20(self):
        self.assertEqual([str(w.last_deadline(dt.date.fromisoformat(d))) for d in ("2026-12-20", "2026-10-19", "2027-01-20", "2026-01-01")],
                         ["2026-10-20", "2026-07-20", "2027-01-20", "2025-10-20"])
        late = dt.datetime(2026, 12, 20, 9, 0, tzinfo=w.KST)        # 60일 창 10-21~ — 10-20 마감 분이 빠진다
        doc = w.run(late, None, get=fake({"Hyundai": [HMA_NEW]}), sleep=lambda s: None)
        ck = {c["source"]: c for c in doc["checks"]}
        self.assertIn("분기 사이", ck["LDA client_name=POSCO"]["quietOk"])
        self.assertNotIn("quietOk", ck["LDA client_name=Hyundai"])   # 줄이 온 질의는 그대로
        doc = w.run(NOW, None, get=fake({}), sleep=lambda s: None)   # 12-07: 10-20 마감이 창 안 — 0줄이면 형식 감시에 센다
        self.assertFalse(any("quietOk" in c for c in doc["checks"]))

    def test_next_run_only_new_filings(self):
        first = w.run(NOW, None, get=fake({"Hyundai": [HMA_NEW]}), sleep=lambda s: None)
        new = filing("hhh-8", "HYUNDAI MOTOR AMERICA", "NEW FIRM", "2026-12-08")
        doc = w.run(NOW + dt.timedelta(days=1), first, get=fake({"Hyundai": [new, HMA_NEW]}), sleep=lambda s: None)
        self.assertEqual(doc["fresh"], 1)
        self.assertEqual(len(doc["items"]), 2)

    def test_failures_are_unconfirmed_and_429_stops(self):
        log = []
        doc = w.run(NOW, None, get=fake({}, fail={"Kia America": 429}, log=log), sleep=lambda s: None)
        self.assertEqual(doc["status"], "partial")
        self.assertEqual([c["status"] for c in doc["checks"]], ["ok", "failed"])   # 429에서 멈춤
        self.assertEqual(doc["checks"][1]["error"], "HTTP 429")
        prev = w.run(NOW, None, get=fake({"Hyundai": [HMA_NEW]}), sleep=lambda s: None)
        down = w.run(NOW, prev, get=fake({}, fail={q: ConnectionError("x") for q in w.QUERIES}), sleep=lambda s: None)
        self.assertEqual((down["status"], down["stale"], [x["id"] for x in down["items"]]), ("failed", True, ["lda:aaa-1"]))

    def test_next_pages_while_inside_the_window(self):
        nxt = "https://lda.gov/api/v1/filings/?client_name=Hyundai&page=2"
        PAGES[nxt] = {"count": 3, "next": "https://lda.gov/api/v1/filings/?client_name=Hyundai&page=3",
                      "results": [filing("p2-1", "HYUNDAI STEEL AMERICA", "FIRM", "2026-11-01"), filing("p2-2", "HYUNDAI MOTOR AMERICA", "FIRM2", "2026-09-01")]}

        def get(url, params=None, headers=None, timeout=None):
            if params is None:
                log.append(url)
                return R(200, PAGES[url])
            if params["client_name"] != "Hyundai":
                return R(200, {"count": 0, "next": None, "results": []})
            return R(200, {"count": 3, "next": nxt, "results": [HMA_NEW, filing("p1-2", "HYUNDAI ROTEM USA", "X", "2026-11-20")]})
        log = []
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual(log, [nxt])                      # 셋째 쪽은 안 감(둘째 쪽 마지막이 창 밖)
        self.assertEqual(sorted(x["company"] for x in doc["items"]), ["현대제철", "현대차"])
        self.assertEqual(doc["checks"][0]["pages"], 2)

    def test_stored_text_follows_the_current_rule(self):
        first = w.run(NOW, None, get=fake({"Hyundai": [filing("x1", "HYUNDAI MOTOR COMPANY", "HMG WASHINGTON DC, LLC", "2026-11-25")]}), sleep=lambda s: None)
        first["items"][0]["text"] = "옛 글 ← 로비 회사 HMG WASHINGTON DC, LLC"
        again = w.run(NOW + dt.timedelta(hours=12), first, get=fake({}), sleep=lambda s: None)
        self.assertIn("등록자(같은 그룹 대관 법인)", again["items"][0]["text"])

    def test_api_key_is_sent_as_token_header(self):
        log = []
        w.run(NOW, None, get=fake({}, log=log), sleep=lambda s: None, key="k" * 20)
        self.assertEqual(log[0][2], "Token " + "k" * 20)

    def test_shape_change_is_a_failure_not_zero(self):
        def get(url, params=None, headers=None, timeout=None):
            return R(200, {"detail": "moved"})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["status"], doc["checks"][0]["error"]), ("failed", "응답 모양 다름(results 없음)"))


def q_report(uuid, client, registrant, q, posted, income=None, expenses=None, typ=None, year=2026):
    period = {"Q1": "first_quarter", "Q2": "second_quarter", "Q3": "third_quarter", "Q4": "fourth_quarter"}[q]
    f = filing(uuid, client, registrant, posted, typ=typ or q, display=f"{q[1]}th Quarter - Report", income=income, expenses=expenses, year=year)
    f["filing_period"] = period
    return f


def act(desc, *ents):
    return {"general_issue_code": "TRD", "general_issue_code_display": "Trade (domestic/foreign)", "description": desc,
            "government_entities": [{"name": n} for n in ents]}


class NewIssues(unittest.TestCase):
    def test_bill_numbers(self):
        self.assertEqual(w.bill_keys("H.R. 8730/S. 4429, Connected Vehicle Security Act of 2026; H.R.1 One Big Beautiful Bill; H. Res. 12"),
                         {"HR 8730", "S 4429", "HR 1", "HRES 12"})
        self.assertEqual(w.bill_keys("Section 232 tariffs; U.S. 2026 trade policy; S. 3 short"), set())
        self.assertEqual(w.bill_label("HR 8730"), "H.R. 8730")

    def test_previous_quarter_comparison(self):
        q3 = q_report("q3", "HYUNDAI MOTOR COMPANY", "HMG WASHINGTON DC, LLC", "Q3", "2026-10-20", income="50000.00")
        q3["lobbying_activities"] = [act("H.R. 1 tax provisions; Section 232", "U.S. SENATE", "Commerce, Dept of (DOC)")]
        keys = w.issue_keys_of([q3], [2026])
        self.assertEqual(keys, {"hmg washington dc llc|hyundai motor company|2026Q3": {"bills": ["HR 1"], "entities": ["Commerce, Dept of (DOC)", "U.S. SENATE"]}})
        q4 = q_report("q4", "Hyundai Motor Company", "HMG Washington DC, LLC", "Q4", "2027-01-20", income="60000.00")
        q4["lobbying_activities"] = [act("H.R. 1; H.R. 8730/S. 4429 Connected Vehicle Security Act", "U.S. SENATE", "Transportation, Dept of (DOT)")]
        self.assertEqual(w.new_issues(q4, keys), {"bills": ["HR 8730", "S 4429"], "entities": ["Transportation, Dept of (DOT)"]})
        q1 = q_report("q1", "HYUNDAI MOTOR COMPANY", "HMG WASHINGTON DC, LLC", "Q1", "2027-04-20", year=2027)
        self.assertIsNone(w.new_issues(q1, keys))                                   # 앞 분기(2026 Q4) 열쇠 없음 — 견주지 않는다
        self.assertEqual(w.prev_slot("a|b|2027Q1"), "a|b|2026Q4")

    def test_run_marks_new_bill_reports_a(self):
        q4 = q_report("q4", "HYUNDAI MOTOR COMPANY", "HMG WASHINGTON DC, LLC", "Q4", "2027-01-20", income="60000.00")
        q4["lobbying_activities"] = [act("H.R. 1; H.R. 8730/S. 4429 Connected Vehicle Security Act", "U.S. SENATE")]
        same = q_report("q4b", "HYUNDAI MOTOR COMPANY", "STEPTOE LLP", "Q4", "2027-01-20", income="20000.00")
        same["lobbying_activities"] = [act("H.R. 1", "U.S. SENATE")]
        prev = {"seen": ["lda:x"], "items": [], "issueKeys": {
            "hmg washington dc llc|hyundai motor company|2026Q3": {"bills": ["HR 1"], "entities": ["U.S. SENATE"]},
            "steptoe llp|hyundai motor company|2026Q3": {"bills": ["HR 1"], "entities": ["U.S. SENATE"]}},
            "totals": {"2027": {}}, "totalsAt": "2027-01-21T08:00:00+09:00"}
        now = dt.datetime(2027, 1, 21, 9, 0, tzinfo=w.KST)
        doc = w.run(now, prev, get=fake({"Hyundai": [q4, same]}), sleep=lambda s: None)
        it = {x["id"]: x for x in doc["items"]}
        a, b = it["lda:q4"], it["lda:q4b"]
        self.assertEqual((a["tier"], a["newIssues"]["bills"]), ("A", ["HR 8730", "S 4429"]))
        self.assertIn("지난 분기 보고에 없던 법안 H.R. 8730, S. 4429", a["text"])
        self.assertEqual(b["tier"], "B")
        self.assertIn("지난 분기 보고와 법안·접촉 기관 같음", b["text"])
        self.assertIn("hmg washington dc llc|hyundai motor company|2026Q3", doc["issueKeys"])   # 앞 분기 열쇠는 이어서 둔다


class Totals(unittest.TestCase):
    def test_self_filed_expenses_replace_outside_income_and_amendments_supersede(self):
        rows = [
            q_report("a", "HYUNDAI MOTOR COMPANY", "HYUNDAI MOTOR COMPANY", "Q3", "2026-10-20", expenses="390000.00"),   # 자체 지출(외부 회사 몫 포함)
            q_report("b", "HYUNDAI MOTOR COMPANY", "STEPTOE LLP", "Q3", "2026-10-20", income="80000.00"),                # 자체 신고가 있어 안 셈
            q_report("c", "HYUNDAI MOTOR AMERICA", "AKIN GUMP", "Q3", "2026-10-18", income="100000.00"),
            q_report("c2", "HYUNDAI MOTOR AMERICA", "AKIN GUMP", "Q3", "2026-11-02", income="120000.00", typ="3A"),       # 정정 — 이 값만
            q_report("d", "HYUNDAI MOTOR COMPANY", "HYUNDAI MOTOR COMPANY", "Q2", "2026-07-20", expenses="300000.00"),
            q_report("e", "HYUNDAI ROTEM USA", "X", "Q3", "2026-10-20", income="50000.00"),                               # 계열사 — 안 셈
            q_report("f", "HYUNDAI STEEL COMPANY", "ARNOLD & PORTER", "Q3", "2026-10-20", income="70000.00"),
            q_report("g", "HYUNDAI MOTOR COMPANY", "HMG WASHINGTON DC, LLC", "Q3", "2026-10-20", typ="RR", income=None),   # 등록 — 안 셈
            q_report("h", "HYUNDAI MOTOR COMPANY", "HYUNDAI MOTOR COMPANY", "Q3", "2025-10-20", expenses="250000.00", year=2025)]
        t = w.totals_of(rows, 2026)
        self.assertEqual(t["현대차"]["quarters"], {"Q2": 300000, "Q3": 510000})
        self.assertEqual(t["현대차"]["total"], 810000)
        self.assertEqual(t["현대제철"]["total"], 70000)
        self.assertNotIn("현대로템", str(t))
        self.assertEqual(w.totals_of(rows, 2025)["현대차"]["total"], 250000)
        self.assertNotIn("under", t["현대차"])
        # 5천 달러 미만(금액 칸 비움)은 0으로 더하고 따로 센다(12-07 HD현대일렉트릭 Q2·Q3)
        small = w.totals_of([q_report("s", "HD HYUNDAI ELECTRIC CO. LTD.", "SQUIRE PATTON BOGGS", "Q3", "2026-10-15")], 2026)
        self.assertEqual(small["HD현대일렉트릭"], {"total": 0, "quarters": {"Q3": 0}, "clients": ["HD HYUNDAI ELECTRIC CO. LTD."], "filings": 1, "under": {"Q3": 1}})
        self.assertIn("보고 금액 $5,000 미만(또는 미기재)", w.event_text(w.row_of(q_report("s", "HD HYUNDAI ELECTRIC CO. LTD.", "SQUIRE PATTON BOGGS", "Q3", "2026-10-15"))))

    def test_joint_client_amount_kept_but_noted_12_12(self):
        rows = [q_report("j", "YULCHON, LLC (FOR LG ENERGY SOLUTION, LTD. AND HANWHA SOLUTIONS CORP.)", "YULCHON, LLC", "Q3", "2026-10-20", income="120000.00"),
                q_report("k", "HANWHA Q CELLS AMERICA INC.", "AKIN GUMP", "Q3", "2026-10-20", income="220000.00"),
                q_report("l", "LS CABLE AND SYSTEM LTD.", "X", "Q3", "2026-10-20", income="80000.00")]
        t = w.totals_of(rows, 2026)
        self.assertEqual((t["한화솔루션"]["total"], t["한화솔루션"]["joint"]), (340000, {"Q3": 120000}))
        self.assertNotIn("joint", t["LS전선"])   # 회사 이름 속 AND는 여러 회사가 아니다

    def test_on_behalf_of_client_folds_into_self_filed_quarter_12_20(self):
        rows = [q_report("a", "HYUNDAI MOTOR COMPANY", "HYUNDAI MOTOR COMPANY", "Q3", "2026-10-20", expenses="390000.00"),
                q_report("b", "CHARTWELL STRATEGY GROUP ON BEHALF OF HYUNDAI MOTOR COMPANY", "CAPITOL RESOURCES, LLC", "Q3", "2026-10-20", income="45000.00"),
                q_report("c", "CHARTWELL STRATEGY GROUP ON BEHALF OF HYUNDAI MOTOR COMPANY", "CAPITOL RESOURCES, LLC", "Q2", "2026-07-20", income="45000.00"),
                q_report("d", "HYUNDAI MOTOR COMPANY, FORMERLY REPORTED AS KIA CORPORATION", "X", "Q2", "2026-07-20", income="10000.00")]
        t = w.totals_of(rows, 2026)["현대차"]
        self.assertEqual(t["quarters"], {"Q2": 55000, "Q3": 390000})   # Q3는 자체 지출만, Q2는 자체 신고가 없어 외부 몫을 더한다
        self.assertEqual(t["filings"], 4)
        self.assertIn("CHARTWELL STRATEGY GROUP ON BEHALF OF HYUNDAI MOTOR COMPANY", t["clients"])
        self.assertEqual(w.owner_key("YULCHON, LLC (FOR LG ENERGY SOLUTION, LTD. AND HANWHA SOLUTIONS CORP.)"), "yulchonllc")

    def test_weekly_and_daily_in_report_season(self):
        now = dt.datetime(2026, 12, 7, 9, 0, tzinfo=w.KST)
        self.assertTrue(w.totals_due({}, now))
        self.assertFalse(w.totals_due({"totals": {"2026": {}}, "totalsAt": "2026-12-05T09:00:00+09:00"}, now))
        self.assertTrue(w.totals_due({"totals": {"2026": {}}, "totalsAt": "2026-11-30T09:00:00+09:00"}, now))
        jan = dt.datetime(2027, 1, 22, 9, 0, tzinfo=w.KST)
        self.assertTrue(w.totals_due({"totals": {"2026": {}}, "totalsAt": "2027-01-21T08:00:00+09:00"}, jan))

    def test_run_keeps_last_totals_when_a_year_is_partial(self):
        rows = {"Hyundai": [q_report("a", "HYUNDAI MOTOR COMPANY", "HYUNDAI MOTOR COMPANY", "Q3", "2026-10-20", expenses="390000.00")]}
        doc = w.run(NOW, None, get=fake(rows), sleep=lambda s: None)
        self.assertEqual((doc["totals"]["2026"]["현대차"]["total"], doc["totalsAt"][:10]), (390000, "2026-12-07"))
        self.assertEqual([c["source"] for c in doc["checks"][-2:]], ["LDA 연간 합계 2026", "LDA 연간 합계 2025"])

        def flaky(url, params=None, headers=None, timeout=None):
            if params and params.get("filing_year") == 2025 and params["client_name"] == "Kia America":
                raise ConnectionError("x")
            return fake(rows)(url, params, headers, timeout)
        later = w.run(NOW + dt.timedelta(days=7), doc, get=flaky, sleep=lambda s: None)
        self.assertEqual(later["totalsAt"], doc["totalsAt"])   # 일부만 읽은 합계로 덮지 않음
        self.assertEqual(later["checks"][-1]["status"], "partial")


if __name__ == "__main__":
    unittest.main()
