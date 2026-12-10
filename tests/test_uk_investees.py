"""출입처 출자 영국 법인 상태(uk_investees) — DART 타법인 출자 현황 → Companies House 상태·법정관리·청산 서류."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import overseas_registry_watch as orw  # noqa: E402
import uk_investees as ui  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 7, 6, 0, tzinfo=KST)


class R:
    def __init__(self, body, code=200):
        self.status_code, self.body = code, body

    def json(self):
        return self.body


def dart_row(name, stake="9.6", book="96,900", rcept="20261114000123"):
    return {"rcept_no": rcept, "inv_prm": name, "frst_acqs_de": "2020.01.15", "invstmnt_purps": "경영참여",
            "trmend_blce_qota_rt": stake, "trmend_blce_acntbk_amount": book, "recent_bsns_year_fnnr_sttus_thstrm_ntpf": "-55,000"}


class Fake:
    """DART와 Companies House 응답을 주소로 나눠 돌려준다. calls에 부른 주소를 남긴다."""

    def __init__(self, dart=None, search=None, profiles=None, filings=None, cases=None, dart_fail=(), psc=None):
        self.dart, self.search, self.profiles, self.filings, self.cases = dart or {}, search or {}, profiles or {}, filings or {}, cases or {}
        self.dart_fail, self.calls, self.psc = set(dart_fail), [], psc or {}

    def __call__(self, url, params=None, **kw):
        self.calls.append((url, dict(params or {})))
        if url == ui.DART_INV:
            code = params["corp_code"]
            if code in self.dart_fail:
                return R({}, 500)
            rows = self.dart.get((code, params["bsns_year"], params["reprt_code"]))
            return R({"status": "000", "list": rows} if rows else {"status": "013", "message": "조회된 데이타가 없습니다."})
        path = url.replace(orw.API, "")
        if path == "/search/companies":
            return R({"items": self.search.get(params["q"], [])})
        num = path.split("/")[2]
        if path.endswith("/filing-history"):
            return R({"items": self.filings.get(num, [])})
        if path.endswith("/insolvency"):
            return R(self.cases.get(num, {}))
        if path.endswith("/persons-with-significant-control"):
            return R({"items": [{"name": n} for n in self.psc.get(num, [])]})
        if num in self.profiles:
            return R(self.profiles[num])
        return R({}, 404)


MOBIS = ("현대모비스", "00164788")
KIA = ("기아", "00106641")


def envisics_fake(**over):
    base = dict(
        dart={("00164788", "2026", "11014"): [dart_row("Envisics Ltd.(비상장)"), dart_row("MOBIS PARTS EUROPE N.V."), dart_row("현대캐피탈(주)"),
                                               dart_row("Hyundai Mobis India Private Limited")],
              ("00106641", "2025", "11011"): [dart_row("ENVISICS LIMITED", stake="1.2", book="10,000", rcept="20260317000456")]},
        search={"Envisics Ltd": [{"title": "ENVISICS LTD", "company_number": "11089212", "company_status": "administration"},
                                 {"title": "ENVISICS HOLDINGS LTD", "company_number": "12000000", "company_status": "active"}]},
        profiles={"11089212": {"company_name": "ENVISICS LTD", "company_status": "administration", "has_insolvency_history": True,
                               "accounts": {"overdue": False}}},
        filings={"11089212": [{"transaction_id": "AM01x", "type": "AM01", "category": "insolvency", "date": "2026-12-01",
                               "description": "liquidation-in-administration-appointment-of-administrator"},
                              {"transaction_id": "CS01x", "type": "CS01", "category": "confirmation-statement", "date": "2026-06-01"}]},
        cases={"11089212": {"cases": [{"type": "in-administration", "dates": [{"type": "administration-started-on", "date": "2026-11-28"}],
                                       "practitioners": [{"name": "Jane Doe", "role": "practitioner"}, {"name": "John Roe", "role": "practitioner"}]}]}})
    base.update(over)
    return Fake(**base)


def run(fake, previous=None, now=NOW, corps=(MOBIS, KIA), dart_key="k"):
    doc = {"schema": "overseas_registry/v1", "status": "complete", "companies": []}
    client = orw.Client("ch", get=fake, sleep=lambda s: None)
    return ui.update(doc, previous, client=client, dart_key=dart_key, corps=list(corps), now=now, get=fake, sleep=lambda s: None)


class Names(unittest.TestCase):
    def test_uk_names_only(self):
        self.assertEqual(ui.uk_name("Envisics Ltd.(비상장)"), "Envisics Ltd")
        self.assertEqual(ui.uk_name("엔비직스(Envisics Ltd.)"), "Envisics Ltd")
        self.assertEqual(ui.uk_name("Hyundai Motor UK Limited"), "Hyundai Motor UK Limited")
        self.assertEqual(ui.uk_name("ARRIVAL PLC"), "ARRIVAL PLC")
        for raw in ("Hyundai Motor Company Australia Pty Ltd", "Beijing Hyundai Motor Co., Ltd.", "Hyundai Mobis India Private Limited",
                    "현대캐피탈(주)", "MOBIS PARTS EUROPE N.V.", "Kia Georgia, Inc.", "PT Hyundai Motor Manufacturing Indonesia", "Hyundai Malaysia Sdn Bhd"):
            self.assertIsNone(ui.uk_name(raw), raw)

    def test_name_compare(self):
        self.assertEqual(ui.norm_co("Envisics Ltd"), ui.norm_co("ENVISICS LIMITED"))
        self.assertEqual(ui.norm_co("The A & B Company Limited"), ui.norm_co("A AND B COMPANY LTD"))
        self.assertNotEqual(ui.norm_co("Envisics Ltd"), ui.norm_co("Envisics Holdings Ltd"))


class Update(unittest.TestCase):
    def test_first_run_lists_finds_and_raises_recent_administration(self):
        fake = envisics_fake()
        doc = run(fake)
        recs = {r["id"]: r for r in doc["investees"]}
        self.assertEqual(set(recs), {"inv:envisics-ltd", "inv:mobis-parts-europe-base", "inv:hyundai-mobis-india-private-base"})   # 같은 법인을 현대모비스·기아가 함께(이름 표기 달라도 하나)
        self.assertEqual({recs[k]["match"] for k in recs if k.endswith("-base")}, {"none"})
        rec = recs["inv:envisics-ltd"]
        self.assertEqual([h["company"] for h in rec["holders"]], ["현대모비스", "기아"])
        self.assertEqual((rec["match"], rec["number"], rec["status"]), ("exact", "11089212", "administration"))
        self.assertEqual(rec["holders"][0]["report"], "2026 3분기보고서")
        self.assertEqual(rec["holders"][1]["report"], "2025 사업보고서")
        [ev] = doc["investeeEvents"]
        self.assertEqual((ev["id"], ev["tier"], ev["date"], ev["isNew"]), ("chinv:11089212:AM01x", "A", "2026-12-01", True))
        self.assertEqual(ev["companies"], ["현대모비스", "기아"])
        self.assertIn("현대모비스(지분 9.6% · 장부가액 96,900(보고서 표 단위) · 2026 3분기보고서), 기아(지분 1.2%", ev["text"])
        self.assertIn("출자 영국 법인 ENVISICS LTD(11089212) — 법정관리인(administrator) 선임 통지(AM01) 2026-12-01", ev["text"])
        self.assertIn("지금 상태 법정관리(administration)", ev["text"])
        self.assertIn("법정관리 개시 2026-11-28 · 관리인 Jane Doe, John Roe", ev["text"])
        self.assertIn("이름 일치로 찾은 법인", ev["text"])
        self.assertEqual(ev["word"], "법정관리")
        c = doc["investeeCounts"]
        # 영국식 이름 1곳(두 출입처) + 본이름 찾기 2곳(MOBIS PARTS EUROPE·Hyundai Mobis India Private — 같은 이름 영국 법인 없음)
        self.assertEqual((c["listed"], c["matched"], c["none"], c["rows"], c["uk"], c["baseNames"]), (3, 1, 2, 5, 2, 2))
        self.assertEqual(doc["investeeRefreshed"], NOW.isoformat(timespec="seconds"))

    def test_non_uk_investee_finds_the_same_named_uk_company_12_07(self):
        # 12-07 첫 실행: 현대모비스 반기보고서의 엔비직스는 'ENVISICS, INC.'(미국 지주) — 법정관리는 영국 운영 법인 ENVISICS LTD
        fake = envisics_fake(dart={("00164788", "2026", "11012"): [dart_row("ENVISICS, INC.", stake="15", book="96,870", rcept="20260814004065"),
                                                                   dart_row("Smart World Innovation Fund LP"), dart_row("SK")]},
                             search={"ENVISICS": [{"title": "ENVISICS LTD", "company_number": "11089212", "company_status": "administration"},
                                                  {"title": "ENVISICS HOLDINGS LTD", "company_number": "12000000", "company_status": "active"},
                                                  {"title": "ENVISICS", "company_number": "13000000", "company_status": "active"}]},
                             psc={"11089212": ["Envisics Holdings Ltd"]})
        doc = run(fake, corps=(MOBIS,))
        [rec] = doc["investees"]                       # 펀드(Smart World Innovation Fund LP)·짧은 이름(SK)은 찾지 않는다
        self.assertEqual((rec["mode"], rec["name"], rec["match"], rec["number"]), ("base", "ENVISICS", "exact", "11089212"))
        [ev] = doc["investeeEvents"]
        self.assertIn("현대모비스(출자 법인 ENVISICS, INC. · 지분 15% · 장부가액 96,870(보고서 표 단위) · 2026 반기보고서) 출자 법인과 이름이 같은 영국 법인 ENVISICS LTD(11089212)", ev["text"])
        self.assertIn("본이름 일치로 찾은 영국 법인(출자 법인의 자회사·관계사인지 등기 원문의 주주·임원으로 확인)", ev["text"])
        self.assertEqual(ev["mode"], "base")
        self.assertEqual([c for c in fake.calls if c[0].endswith("/search/companies")][0][1]["q"], "ENVISICS")

    def test_company_renamed_in_administration_is_found_by_its_previous_name_12_07(self):
        # 12-07 3판 운영: 엔비직스 영국 운영 법인 ENVISICS LTD.(09958534)는 법정관리 뒤 'E REALISATIONS 2026 LTD.'로 이름이 바뀌어
        # 지금 이름으로는 '못 찾음'이었다(Companies House 검색 화면: 'Matching previous names: ENVISICS LTD.').
        fake = envisics_fake(dart={("00164788", "2026", "11012"): [dart_row("ENVISICS, INC.", stake="15", book="96,870", rcept="20260814004065")]},
                             search={"ENVISICS": [{"title": "ENVISICS HOLDINGS LTD", "company_number": "09957955", "company_status": "administration"},
                                                  {"title": "E REALISATIONS 2026 LTD.", "snippet": "ENVISICS LTD.", "company_number": "09958534",
                                                   "company_status": "administration"}]},
                             psc={"09958534": ["Envisics Holdings Ltd"]},
                             profiles={"09958534": {"company_name": "E REALISATIONS 2026 LTD.", "company_status": "administration", "has_insolvency_history": True,
                                                    "accounts": {"overdue": False}}},
                             filings={"09958534": [{"transaction_id": "AM01e", "type": "AM01", "category": "insolvency", "date": "2026-12-01",
                                                    "description": "liquidation-in-administration-appointment-of-administrator"}]},
                             cases={})
        doc = run(fake, corps=(MOBIS,))
        [rec] = doc["investees"]
        self.assertEqual((rec["mode"], rec["match"], rec["number"], rec["renamedFrom"], rec["status"]),
                         ("base", "exact", "09958534", "ENVISICS LTD.", "administration"))   # 'ENVISICS HOLDINGS LTD'는 본이름이 다르다
        [ev] = doc["investeeEvents"]
        self.assertEqual(ev["renamedFrom"], "ENVISICS LTD.")
        self.assertIn("영국 법인 E REALISATIONS 2026 LTD.(09958534, 옛 이름 ENVISICS LTD.) — 법정관리인(administrator) 선임 통지(AM01) 2026-12-01", ev["text"])
        # 옛 이름이 같아도 지배 주주가 남의 계열이면 동명 남의 회사
        fake2 = envisics_fake(dart={("00164788", "2026", "11012"): [dart_row("ENVISICS, INC.")]},
                              search={"ENVISICS": [{"title": "X REALISATIONS LTD", "snippet": "ENVISICS LTD", "company_number": "1", "company_status": "liquidation"}]},
                              psc={"1": ["John Smith"]})
        self.assertEqual(run(fake2, corps=(MOBIS,))["investees"][0]["match"], "namesake")

    def test_not_found_names_are_searched_again_once_under_new_rules(self):
        fake = envisics_fake(dart={("00164788", "2026", "11012"): [dart_row("ENVISICS, INC.")]}, search={})
        first = run(fake, corps=(MOBIS,))
        self.assertEqual(first["investees"][0]["match"], "none")
        old = {**first, "investees": [{**r, "searchV": 2} for r in first["investees"]]}   # 3판 전(옛 이름 안 봄)의 '못 찾음'
        n = len([c for c in fake.calls if c[0].endswith("/search/companies")])
        again = run(fake, previous=old, now=NOW + dt.timedelta(hours=1), corps=(MOBIS,))
        self.assertEqual(len([c for c in fake.calls if c[0].endswith("/search/companies")]), n + 1)
        self.assertEqual(again["investees"][0]["searchV"], ui.SEARCH_V)
        run(fake, previous=again, now=NOW + dt.timedelta(hours=2), corps=(MOBIS,))
        self.assertEqual(len([c for c in fake.calls if c[0].endswith("/search/companies")]), n + 1)   # 한 번만

    def test_base_namesakes_and_companies_dissolved_before_the_stake_are_not_watched_12_07(self):
        # 2판 운영: SUPERNAL LTD(해산 동명 법인 ↔ 현대차·기아·현대모비스의 미국 Supernal)·HMMI LTD 등이 '지금 정상 아닌 출자 법인'으로 떴다
        fake = envisics_fake(dart={("00164788", "2026", "11012"): [dart_row("Supernal, LLC"), dart_row("Tekion Corp"), dart_row("Audioburst Ltd.")]},
                             search={"Supernal": [{"title": "SUPERNAL LTD", "company_number": "05771118", "company_status": "dissolved", "date_of_cessation": "2010-05-04"}],
                                     "Tekion": [{"title": "TEKION LIMITED", "company_number": "09000001", "company_status": "active"}],
                                     "Audioburst Ltd": [{"title": "AUDIOBURST LTD", "company_number": "09175145", "company_status": "dissolved", "date_of_cessation": "2018-01-02"}]},
                             psc={"09000001": ["John Smith"]})
        doc = run(fake, corps=(MOBIS,))
        recs = {r["name"]: r for r in doc["investees"]}
        self.assertEqual(recs["Supernal"]["match"], "none")                 # 본이름 찾기는 해산 법인을 안 본다
        self.assertEqual(recs["Tekion"]["match"], "namesake")              # 지배 주주가 남(개인) — 같은 계열 아님
        self.assertEqual(recs["Audioburst Ltd"]["match"], "none")          # 출자(2020-01-15) 전에 해산(2018)
        self.assertEqual(doc["investeeCounts"]["namesake"], 1)
        self.assertEqual(doc["investeeEvents"], [])

    def test_matches_from_the_old_rules_are_checked_again_once(self):
        fake = envisics_fake()
        first = run(fake)
        rec = next(r for r in first["investees"] if r["id"] == "inv:envisics-ltd")
        self.assertEqual(rec["searchV"], ui.SEARCH_V)
        old = {**first, "investees": [{**r, "searchV": 1} if r["id"] == "inv:envisics-ltd" else r for r in first["investees"]]}
        n = len([c for c in fake.calls if c[0].endswith("/search/companies")])
        again = run(fake, previous=old, now=NOW + dt.timedelta(hours=1))
        self.assertEqual(len([c for c in fake.calls if c[0].endswith("/search/companies")]), n + 1)
        self.assertEqual(next(r for r in again["investees"] if r["id"] == "inv:envisics-ltd")["match"], "exact")

    def test_names_and_bases(self):
        self.assertEqual(ui.base_of("ENVISICS, INC."), "ENVISICS")
        self.assertEqual(ui.base_of("Motional AD LLC"), "Motional AD")
        self.assertEqual(ui.base_of("Hyundai Motor Europe GmbH"), "Hyundai Motor Europe")
        for raw in ("Smart World Innovation Fund LP", "SK Inc.", "Hyundai Motor Group Innovation Center in Israel Ltd", "ABC Capital Partners"):
            self.assertIsNone(ui.base_of(raw), raw)
        self.assertEqual(ui.candidate("엔비직스(Envisics Ltd.)"), ("ENVISICS LTD", "Envisics Ltd", "exact"))
        self.assertEqual(ui.candidate("ENVISICS, INC.(비상장)"), ("ENVISICS BASE", "ENVISICS", "base"))
        self.assertIsNone(ui.candidate("현대캐피탈(주)"))

    def test_january_reads_last_years_quarterly_reports_and_keeps_rows_without_reports(self):
        # 1~3월: 지난해 사업보고서가 아직 없다 — 지난해 3분기·반기를 읽는다. 보고서를 하나도 못 찾은 출입처의 기존 줄은 남긴다
        fake = envisics_fake()
        first = run(fake)
        jan = NOW + dt.timedelta(days=31)
        later = run(fake, previous=first, now=jan)
        self.assertIn("inv:envisics-ltd", {r["id"] for r in later["investees"]})
        asked = [(c[1]["bsns_year"], c[1]["reprt_code"]) for c in fake.calls if c[0] == ui.DART_INV and c[1]["corp_code"] == "00164788"][-5:]
        self.assertEqual(asked, [("2027", "11014"), ("2027", "11012"), ("2026", "11011"), ("2026", "11014"), ("2026", "11012")])
        rec = next(r for r in later["investees"] if r["id"] == "inv:envisics-ltd")
        self.assertEqual(sorted(h["company"] for h in rec["holders"]), ["기아", "현대모비스"])   # 기아(2025 사업보고서뿐) — 2027년 1월엔 못 찾음, 기존 줄 유지
        self.assertIn({"source": "DART 출자 현황 기아", "status": "ok", "reports": [], "rows": 0, "candidates": 0, "note": "출자 현황 있는 보고서 없음"},
                      later["investeeChecks"])

    def test_new_version_reads_the_dart_list_again_at_once(self):
        fake = envisics_fake()
        first = run(fake)
        n = len([c for c in fake.calls if c[0] == ui.DART_INV])
        old = {**first, "investeeVersion": 1}
        run(fake, previous=old, now=NOW + dt.timedelta(hours=3))
        self.assertGreater(len([c for c in fake.calls if c[0] == ui.DART_INV]), n)

    def test_old_distress_is_baseline_context_not_a_new_item(self):
        fake = envisics_fake(filings={"11089212": [{"transaction_id": "AM01x", "type": "AM01", "category": "insolvency", "date": "2026-10-01"}]},
                             cases={"11089212": {"cases": [{"type": "in-administration", "dates": [{"type": "administration-started-on", "date": "2026-09-30"}]}]}})
        doc = run(fake)
        self.assertEqual(doc["investeeEvents"], [])
        rec = doc["investees"][0]
        self.assertEqual(rec["status"], "administration")
        self.assertIn("법정관리 개시 2026-09-30", rec["case"])
        self.assertEqual(rec["seen"], ["AM01x"])

    def test_recent_start_without_filing_is_raised_on_first_watch(self):
        fake = envisics_fake(filings={"11089212": []})
        [ev] = run(fake)["investeeEvents"]
        self.assertEqual((ev["kind"], ev["tier"], ev["date"]), ("상태", "A", "2026-11-28"))
        self.assertIn("회사 상태 법정관리(administration)", ev["text"])

    def test_later_runs_raise_new_filings_and_status_changes(self):
        fake = envisics_fake(profiles={"11089212": {"company_name": "ENVISICS LTD", "company_status": "active", "has_insolvency_history": False}},
                             filings={"11089212": [{"transaction_id": "CS01x", "type": "CS01", "date": "2026-06-01"}]})
        first = run(fake)
        self.assertEqual(first["investeeEvents"], [])
        # 이튿날: 강제 해산 예고(GAZ1)가 새로 — B
        fake.filings["11089212"] = [{"transaction_id": "GAZ1x", "type": "GAZ1", "category": "gazette", "date": "2026-12-08"}] + fake.filings["11089212"]
        nxt = NOW + dt.timedelta(days=1)
        second = run(fake, previous=first, now=nxt)
        [ev] = second["investeeEvents"]
        self.assertEqual((ev["id"], ev["tier"], ev["isNew"]), ("chinv:11089212:GAZ1x", "B", True))
        self.assertIn("해산 예고 관보 1차 공고(강제 해산)(GAZ1) 2026-12-08", ev["text"])
        self.assertEqual(ev["word"], "해산")
        # 사흘째: 서류 없이 상태가 청산으로 — A, 앞 사건은 새 항목 아님
        fake.profiles["11089212"] = {"company_name": "ENVISICS LTD", "company_status": "liquidation", "has_insolvency_history": True}
        third = run(fake, previous=second, now=nxt + dt.timedelta(days=1))
        new = [e for e in third["investeeEvents"] if e["isNew"]]
        self.assertEqual([(e["kind"], e["tier"]) for e in new], [("상태", "A")])
        self.assertIn("회사 상태 정상(active) → 청산(liquidation)", new[0]["text"])
        self.assertEqual(new[0]["word"], "청산")
        self.assertFalse(next(e for e in third["investeeEvents"] if e["id"].endswith("GAZ1x"))["isNew"])
        # 같은 상태로 다시 보면 새 사건 없음
        fourth = run(fake, previous=third, now=nxt + dt.timedelta(days=2))
        self.assertFalse(any(e["isNew"] for e in fourth["investeeEvents"]))

    def test_director_appointment_and_resignation_are_personnel_items_12_10(self):
        fake = envisics_fake(profiles={"11089212": {"company_name": "ENVISICS LTD", "company_status": "active", "has_insolvency_history": False}},
                             filings={"11089212": [{"transaction_id": "AP01old", "type": "AP01", "category": "officers", "date": "2026-09-01",
                                                    "description_values": {"officer_name": "Mr Old Director", "appointment_date": "2026-08-30"}}]})
        first = run(fake)
        self.assertEqual(first["investeeEvents"], [])                       # 처음 보는 법인의 14일 넘은 임원 서류는 기준선
        fake.filings["11089212"] = [
            {"transaction_id": "AP01x", "type": "AP01", "category": "officers", "date": "2026-12-08",
             "description": "appointment-director-company-with-name-date",
             "description_values": {"officer_name": "Mr Jinwoo Park", "appointment_date": "2026-12-01"}},
            {"transaction_id": "TM01x", "type": "TM01", "category": "officers", "date": "2026-12-08",
             "description_values": {"officer_name": "Mr Old Director", "termination_date": "2026-11-30"}},
            {"transaction_id": "TM02x", "type": "TM02", "category": "officers", "date": "2026-12-08",
             "description_values": {"officer_name": "Jane Secretary", "termination_date": "2026-11-30"}}] + fake.filings["11089212"]
        second = run(fake, previous=first, now=NOW + dt.timedelta(days=1))
        ev = {e["form"]: e for e in second["investeeEvents"]}
        self.assertEqual((ev["AP01"]["kind"], ev["AP01"]["tier"], ev["AP01"]["change"], ev["AP01"]["officer"], ev["AP01"]["effective"]),
                         ("임원", "B", "선임", "Mr Jinwoo Park", "2026-12-01"))   # 경영참여 출자 법인의 이사 = B
        self.assertIn("ENVISICS LTD(11089212) — 이사 선임 등기(AP01): Mr Jinwoo Park · 선임일 2026-12-01 · 접수 2026-12-08", ev["AP01"]["text"])
        self.assertIn("사임일 2026-11-30", ev["TM01"]["text"])
        self.assertEqual(ev["TM02"]["tier"], "C")                          # 회사 비서는 참고
        self.assertEqual(ev["AP01"]["word"], "법인장")

    def test_director_change_at_simple_investment_is_minor_and_old_filings_are_not_new(self):
        fake = envisics_fake(dart={("00164788", "2026", "11014"): [dict(dart_row("Envisics Ltd.(비상장)", stake="3.0"), invstmnt_purps="단순투자")]},
                             profiles={"11089212": {"company_name": "ENVISICS LTD", "company_status": "active", "has_insolvency_history": False}},
                             filings={"11089212": []})
        first = run(fake, corps=(MOBIS,))
        fake.filings["11089212"] = [{"transaction_id": "AP01y", "type": "AP01", "category": "officers", "date": "2026-12-07",
                                     "description_values": {"officer_name": "Ms New Director", "appointment_date": "2026-12-06"}},
                                    {"transaction_id": "AP01z", "type": "AP01", "category": "officers", "date": "2026-10-01",
                                     "description_values": {"officer_name": "Mr Late Filing", "appointment_date": "2026-09-30"}}]
        second = run(fake, previous=first, now=NOW + dt.timedelta(days=1), corps=(MOBIS,))
        self.assertEqual([(e["form"], e["tier"]) for e in second["investeeEvents"]], [("AP01", "C")])   # 단순투자 3% = C, 30일 넘은 서류는 안 올림
        self.assertIn("Ms New Director", second["investeeEvents"][0]["text"])

    def test_dart_list_refreshes_every_six_days_and_keeps_failed_holders(self):
        fake = envisics_fake()
        first = run(fake)
        n = len([c for c in fake.calls if c[0] == ui.DART_INV])
        run(fake, previous=first, now=NOW + dt.timedelta(days=2))
        self.assertEqual(len([c for c in fake.calls if c[0] == ui.DART_INV]), n)   # 엿새 안에는 DART를 다시 부르지 않는다
        fake2 = envisics_fake(dart_fail={"00106641"})
        later = run(fake2, previous=first, now=NOW + dt.timedelta(days=7))
        rec = later["investees"][0]
        self.assertEqual(sorted(h["company"] for h in rec["holders"]), ["기아", "현대모비스"])   # 기아 조회 실패 — 기존 줄 유지
        self.assertIn({"source": "DART 출자 현황 기아", "status": "failed", "error": "HTTP 500"}, later["investeeChecks"])

    def test_ambiguous_names_are_not_watched_and_retried_monthly(self):
        both = [{"title": "ENVISICS LTD", "company_number": "1", "company_status": "active"},
                {"title": "ENVISICS LIMITED", "company_number": "2", "company_status": "active"}]
        fake = envisics_fake(search={"Envisics Ltd": both})
        doc = run(fake)
        rec = doc["investees"][0]
        self.assertEqual((rec["match"], rec["candidates"]), ("ambiguous", 2))
        self.assertEqual(doc["investeeEvents"], [])
        searches = lambda: len([c for c in fake.calls if c[0].endswith("/search/companies") and c[1]["q"] == "Envisics Ltd"])  # noqa: E731
        k = searches()
        run(fake, previous=doc, now=NOW + dt.timedelta(days=3))
        self.assertEqual(searches(), k)
        run(fake, previous=doc, now=NOW + dt.timedelta(days=31))
        self.assertEqual(searches(), k + 1)

    def test_no_dart_key_keeps_list_and_marks_unset(self):
        first = run(envisics_fake())
        later = run(envisics_fake(), previous=first, now=NOW + dt.timedelta(days=8), dart_key="")
        self.assertEqual(len(later["investees"]), 3)
        self.assertIn({"source": "DART 출자 현황", "status": "unset", "error": "DART_API_KEY 없음"}, later["investeeChecks"])


# 12-10: 정기보고서 종속·관계기업 표(가상 회사) — 표 한 줄이 한 줄인 꼴과 칸마다 줄이 바뀌는 꼴 둘 다
TABLE_ROWS = "\n".join([
    "회사명 | 업종 | 소재지 | 지분율 | 비고 |",
    "Hanbit Motor Europe GmbH (HME) | 마케팅 및 완성차 판매 | 독일 | 100.00% | |",
    "HANBIT MOTOR UK LIMITED (HBUK) | 완성차 및 부품 판매 | 영국 | 100.00% | |",
    "HANBIT MOTOR ITALY S.R.L. (HBI) | 〃 | 이탈리아 | 100.00% | |",
    "DAON MOTOR UK LIMITED (DMUK) | 〃 | 영국 | 100.00% | HME 100.00% |",
    "Hanbit Engineering Ltd. | 엔지니어링 | 영국 | 70.00 | 70.00 |",
    "Hanbit Singapore Pte. Ltd. | 싱가포르 | 100.00 |",
    "HB UK Pension Company Ltd. | 전문서비스업 | 영국 | 100.00 | 100.00 |",
    "Hanbit Capital Services UK Ltd(*1) | 영국 | 10.00 | 78,865 | 10.00 | 81,035 |",
    "Hanbit Canada Inc. | 캐나다 | 30.00 |",
])
TABLE_CELLS = "\n".join([
    "otors UK Limited |", "판매 |", "영국 |", "100.00 |",          # 대목 첫 칸은 잘린 이름일 수 있다 — 버린다
    "종속기업명 |", "주요영업활동 |", "영업소재지 |",
    "Hanbit Tyre (UK) Ltd |", "타이어 판매 |", "영국 |", "Hanbit Tire America Corp. |", "타이어 판매 |", "미국 |",   # 소재지 표(지분율 없음)
    "Hanbit Tyre (UK) Ltd |", "영국 |", "〃 |", "100.00 |", "100.00 |",
    "Shellby Energy UK Ltd |", "전력 케이블 공급계약 |", "2025.01.01 ~ 2027.12.31 |",   # 계약 상대 — 지분율 칸 없음
    "Hanbit Austria GmbH (HAT) |", "오스트리아 |", "100.00 |", "끝 |",
])


def table_texts(segments=(TABLE_ROWS, TABLE_CELLS), state="ok", calls=None):
    def read(rcp):
        if calls is not None:
            calls.append(rcp)
        return (list(segments), "ok") if state == "ok" else (None, state)
    return read


class SubsidiaryTables(unittest.TestCase):
    def test_uk_rows_need_a_uk_place_or_mark_and_a_stake(self):
        got = {x["name"]: x for x in ui.uk_subsidiaries([TABLE_ROWS, TABLE_CELLS])}
        self.assertEqual(set(got), {"HANBIT MOTOR UK LIMITED", "DAON MOTOR UK LIMITED", "Hanbit Engineering Ltd", "HB UK Pension Company Ltd",
                                    "Hanbit Capital Services UK Ltd", "Hanbit Tyre UK Ltd"})
        self.assertEqual((got["HANBIT MOTOR UK LIMITED"]["abbr"], got["HANBIT MOTOR UK LIMITED"]["stake"]), ("HBUK", "100.00"))
        self.assertEqual(got["DAON MOTOR UK LIMITED"]["abbr"], "DMUK")                 # 간접 보유(HME 100%)도
        self.assertEqual(got["Hanbit Engineering Ltd"]["stake"], "70.00")             # 이름에 UK가 없어도 소재지 칸 '영국'
        self.assertEqual(got["Hanbit Capital Services UK Ltd"]["stake"], "10.00")     # 관계기업
        self.assertNotIn("abbr", got["Hanbit Tyre UK Ltd"])                           # '(UK)'는 약칭이 아니라 이름

    def test_names_with_uk_in_brackets_tyre_and_singapore(self):
        self.assertEqual(ui.uk_name("Kumho Tyre (UK) Ltd"), "Kumho Tyre UK Ltd")      # 전에는 'Ltd'만 남았다
        self.assertIsNone(ui.uk_name("(주)한빛 (Ltd.)"))
        self.assertIsNone(ui.uk_name("Hanbit Singapore Pte. Ltd."))
        self.assertEqual(ui.norm_co("Hanbit Tire U.K. Ltd."), ui.norm_co("HANBIT TYRE UK LIMITED"))

    def test_abbreviation_in_the_investment_list_becomes_the_full_uk_name_and_indirect_ones_are_added(self):
        fake = Fake(dart={("00164788", "2026", "11014"): [dart_row("HBUK", stake="100.0", book="38,214"), dart_row("Hanbit Canada Inc.")]},
                    search={"HANBIT MOTOR UK LIMITED": [{"title": "HANBIT MOTOR UK LIMITED", "company_number": "01234567", "company_status": "active"}],
                            "HBUK": [{"title": "HBUK LTD", "company_number": "16000001", "company_status": "active"}]},
                    profiles={"01234567": {"company_name": "HANBIT MOTOR UK LIMITED", "company_status": "active"}})
        calls = []
        doc = ui.update({}, None, client=orw.Client("ch", get=fake, sleep=lambda s: None), dart_key="k", corps=[MOBIS], now=NOW, get=fake,
                        sleep=lambda s: None, texts=table_texts(calls=calls))
        recs = {r["id"]: r for r in doc["investees"]}
        self.assertNotIn("inv:hbuk-base", recs)                                       # 같은 이름 남의 회사(HBUK LTD)를 찾지 않는다
        rec = recs["inv:hanbit-motor-uk-ltd"]
        [h] = rec["holders"]
        self.assertEqual((rec["mode"], rec["match"], rec["number"]), ("exact", "exact", "01234567"))
        self.assertEqual((h["alias"], h["stake"], h["book"], h.get("via")), ("HBUK", "100.0", "38,214", None))   # 출자 현황 줄(장부가액)을 옮김
        indirect = recs["inv:daon-motor-uk-ltd"]["holders"][0]
        self.assertEqual((indirect["via"], indirect["stake"], indirect["report"]), ("종속·관계기업 표", "100.00", "2026 3분기보고서"))
        self.assertIn("inv:hanbit-tyre-uk-ltd", recs)
        self.assertNotIn("inv:hanbit-singapore-pte-ltd", recs)
        self.assertEqual(calls, ["20261114000123"])                                   # 출자 현황과 같은 보고서 원문
        check = next(c for c in doc["investeeChecks"] if c["source"] == "DART 출자 현황 현대모비스")
        self.assertEqual((check["text"], check["ukRows"]), ("ok", 6))
        c = doc["investeeCounts"]
        self.assertEqual((c["tableNames"], c["aliasNames"], c["aliasRows"], c["subRows"], c["textOk"]), (5, 1, 1, 5, 1))
        self.assertIs(doc["investeeTextRetry"], False)
        self.assertIn("현대모비스(출자 현황 약칭 HBUK · 지분 100.0%", ui.holders_text(rec))
        self.assertIn("현대모비스(지분 100.00% · 2026 3분기보고서 종속·관계기업 표)", ui.holders_text(recs["inv:daon-motor-uk-ltd"]))

    def test_pension_trustee_director_changes_stay_minor(self):
        rec = {"name": "HB UK Pension Company Ltd", "holders": [{"company": "현대모비스", "stake": "100.00", "via": "종속·관계기업 표"}]}
        self.assertFalse(ui.managing(rec))
        self.assertTrue(ui.managing({**rec, "name": "HANBIT MOTOR UK LIMITED"}))

    def test_tables_not_readable_yet_reads_the_list_again_next_run(self):
        fake = Fake(dart={("00164788", "2026", "11014"): [dart_row("HBUK")]})
        client = orw.Client("ch", get=fake, sleep=lambda s: None)
        first = ui.update({}, None, client=client, dart_key="k", corps=[MOBIS], now=NOW, get=fake, sleep=lambda s: None,
                          texts=table_texts(state="failed"))
        self.assertIs(first["investeeTextRetry"], True)
        self.assertEqual(next(c for c in first["investeeChecks"] if c["source"].startswith("DART 출자 현황"))["text"], "failed")
        n = len([c for c in fake.calls if c[0] == ui.DART_INV])
        second = ui.update({}, first, client=client, dart_key="k", corps=[MOBIS], now=NOW + dt.timedelta(hours=3), get=fake, sleep=lambda s: None,
                           texts=table_texts())
        self.assertGreater(len([c for c in fake.calls if c[0] == ui.DART_INV]), n)    # 엿새를 기다리지 않고 다시 읽음
        self.assertIs(second["investeeTextRetry"], False)
        self.assertIn("inv:hanbit-motor-uk-ltd", {r["id"] for r in second["investees"]})
        # 표를 읽은 뒤에는 엿새 규칙대로
        third = ui.update({}, second, client=client, dart_key="k", corps=[MOBIS], now=NOW + dt.timedelta(hours=6), get=fake, sleep=lambda s: None,
                          texts=table_texts())
        self.assertEqual(third["investeeRefreshed"], second["investeeRefreshed"])

    def test_one_company_failing_its_table_read_reads_the_list_again_next_run_12_10(self):
        # 3판 첫 실행: 작업자 배포 전에 앞쪽 두 출입처의 표 읽기가 실패했다 — 다른 곳은 읽었어도 다음 실행에 다시
        fake = Fake(dart={("00164788", "2026", "11014"): [dart_row("HBUK")], ("00106641", "2026", "11014"): [dart_row("Kia Other Ltd.", rcept="20261114000456")]})
        client = orw.Client("ch", get=fake, sleep=lambda s: None)
        flaky = lambda rcp: (None, "failed") if rcp == "20261114000123" else ([TABLE_ROWS], "ok")  # noqa: E731
        first = ui.update({}, None, client=client, dart_key="k", corps=[MOBIS, KIA], now=NOW, get=fake, sleep=lambda s: None, texts=flaky)
        self.assertIs(first["investeeTextRetry"], True)
        self.assertEqual((first["investeeCounts"]["textOk"], first["investeeCounts"]["textFailed"]), (1, 1))
        n = len([c for c in fake.calls if c[0] == ui.DART_INV])
        second = ui.update({}, first, client=client, dart_key="k", corps=[MOBIS, KIA], now=NOW + dt.timedelta(hours=20), get=fake, sleep=lambda s: None,
                           texts=table_texts())
        self.assertGreater(len([c for c in fake.calls if c[0] == ui.DART_INV]), n)
        self.assertIs(second["investeeTextRetry"], False)
        self.assertEqual(next(r for r in second["investees"] if r["id"] == "inv:hanbit-motor-uk-ltd")["holders"][0].get("alias"), "HBUK")

    def test_same_company_found_under_two_names_is_watched_once_12_10(self):
        # 4판 운영: 출자 현황 'LS Cable & System UK Ltd.'와 표의 옛 이름 'LS Cable UK' 줄이 같은 등기 번호를 두 번 지켜봤다
        recs = [{"id": "inv:a", "name": "Hanbit Cable & System UK Ltd", "match": "exact", "number": "06000001",
                 "holders": [{"company": "LS전선", "book": "1,000", "report": "2026 3분기보고서"}]},
                {"id": "inv:b", "name": "Hanbit Cable UK Ltd", "match": "exact", "number": "06000001", "watchedSince": "2026-12-10T06:00:00+09:00",
                 "holders": [{"company": "LS", "stake": "100.00", "via": "종속·관계기업 표", "report": "2026 3분기보고서"},
                             {"company": "LS전선", "stake": "100.00", "via": "종속·관계기업 표", "report": "2026 3분기보고서"}]},
                {"id": "inv:c", "name": "Other UK Ltd", "match": "exact", "number": "07000002", "holders": [{"company": "기아"}]}]
        self.assertEqual(ui.dedupe(recs), 1)
        a, b, c = recs
        self.assertEqual((a["match"], b["match"], b["dupOf"], c["match"]), ("exact", "dup", "inv:a", "exact"))   # 장부가액 있는 출자 현황 줄을 남김
        self.assertEqual([h["company"] for h in a["holders"]], ["LS전선", "LS", "LS전선"])
        self.assertEqual(ui.dedupe(recs), 1)                                           # 매 실행 다시 정해도 같음(출자 줄 겹치지 않음)
        self.assertEqual(len(a["holders"]), 3)

    def test_text_reader_posts_windows_and_reads_states(self):
        sent = []

        def post(url, data=None, headers=None, timeout=None):
            sent.append((url, data, headers))
            body = {"20261114000123": {"status": "ok", "segments": ["a | b"]}, "20261114000999": {"status": "missing"}}.get(__import__("json").loads(data)["rcp"])
            return R(body) if body else R({}, 500)
        read = ui.text_reader("t" * 32, post=post)
        self.assertEqual(read("20261114000123"), (["a | b"], "ok"))
        self.assertEqual(read("20261114000999"), (None, "missing"))
        self.assertEqual(read("20261114000555"), (None, "failed"))
        body = __import__("json").loads(sent[0][1])
        self.assertEqual((sent[0][0].endswith("/ingest/dart-text-scan"), body["mode"], body["words"][0]), (True, "windows", "영국"))
        self.assertIsNone(ui.text_reader(""))


class Registry(unittest.TestCase):
    def test_missing_companies_house_key_keeps_previous_investees(self):
        prev = {"investees": [{"id": "inv:x"}], "investeeEvents": [{"id": "chinv:1:a"}], "investeeRefreshed": "2026-12-01T06:00:00+09:00"}
        doc = orw.add_investees({"status": "unset"}, prev, "", now=NOW)
        self.assertEqual((doc["investees"], doc["investeeEvents"]), (prev["investees"], prev["investeeEvents"]))
        self.assertEqual(doc["investeeChecks"][0]["status"], "unset")

    def test_beat_corps_resolve_from_committed_registry(self):
        corps = dict(orw.investee_corps())
        self.assertEqual(corps["현대모비스"], "00164788")
        self.assertEqual(corps["포스코"], "01620971")
        self.assertNotIn("효성중공업", corps)   # 관련 기업은 출입처 아님


if __name__ == "__main__":
    unittest.main()
