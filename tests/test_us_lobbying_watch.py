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


class Run(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
