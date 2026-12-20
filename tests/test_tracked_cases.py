"""주요 소송 추적(12-18): 대법원 JSON·CourtListener 사건 기록 꼴(탐침 #2108), 새 기록·기준선(14일), 등급, 실패는 0건 아님."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tracked_cases as t  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 18, 22, 0, tzinfo=KST)
CASES = [{"id": "mdl", "label": "도난 소송(MDL)", "beat": ["현대차", "기아"], "source": "courtlistener", "docket": 111, "url": "https://example.test/d/111",
          "checkTerms": ["도난", "소송"]},
         {"id": "sc", "label": "도난 소송 상고", "beat": ["현대차", "기아"], "source": "scotus", "case": "26-661", "url": "https://example.test/sc",
          "checkTerms": ["대법원", "도난"]}]


class R:
    def __init__(self, body=None, status=200):
        self._body, self.status_code = body, status
        self.text = body if isinstance(body, str) else ""

    def json(self):
        return self._body


class text_html(str):
    """검색 쪽(글) — R(body)로 넘기면 .text로 읽는다."""


def sc_body(rows):
    return {"CaseNumber": "26-661", "ProceedingsandOrder": [{"Date": d, "Text": x} for d, x in rows]}


def cl_entries(rows):
    return {"results": [{"id": i, "entry_number": n, "date_filed": d, "description": x} for i, n, d, x in rows]}


class Budget:
    def take(self):
        return True


def make_cl(body, err=None):
    calls = []

    def cl_call(url, token, budget, params=None, get=None, sleep=None):
        calls.append((url, params))
        return (None, err) if err else (body, None)
    cl_call.calls = calls
    return cl_call


class Tracked(unittest.TestCase):
    def run_once(self, prev, cl_body, sc_rows, now=NOW, cl_err=None, sc_status=200):
        cl = make_cl(cl_body, cl_err)
        got = []

        def get(url, headers=None, timeout=None):
            got.append(url)
            return R(sc_body(sc_rows), sc_status)
        sec, checks = t.collect(CASES, "tok", now, prev, cl_call=cl, budget=Budget(), get=get, sleep=lambda s: None)
        return sec, checks, cl, got

    def test_first_run_baseline_and_14_day_rule_then_new(self):
        cl1 = cl_entries([(9, 2088, "2026-12-10", "JOINT MOTION for Approval of Settlement with Governmental Entities"),
                          (8, 2050, "2026-10-01", "NOTICE OF APPEARANCE by counsel")])
        sc1 = [("Nov 23 2026", "Petition for a writ of certiorari filed."), ("Dec 16 2026", "DISTRIBUTED for Conference of 1/8/2027.")]
        sec, checks, cl, got = self.run_once(None, cl1, sc1)
        self.assertEqual([c["status"] for c in checks], ["ok", "ok"])
        self.assertEqual(cl.calls[0][1], {"docket": 111, "order_by": "-date_filed"})
        self.assertEqual(got, ["https://www.supremecourt.gov/RSS/Cases/JSON/26-661.json"])
        mdl, sc = sec["cases"]
        e = {x["key"]: x for x in mdl["entries"]}
        self.assertEqual((e["cle:9"]["isNew"], e["cle:9"]["tier"]), (True, "A"))          # 12-10은 14일 안 — 첫 실행에도 새 기록
        self.assertEqual((e["cle:8"]["isNew"], e["cle:8"]["baseline"], e["cle:8"]["tier"]), (False, True, "C"))
        conf = next(x for x in sc["entries"] if x.get("conference"))
        self.assertEqual((conf["date"], conf["conference"], conf["tier"], conf["isNew"]), ("2026-12-16", "2027-01-08", "A", True))
        self.assertEqual(sc["conference"], "2027-01-08")
        old = next(x for x in sc["entries"] if not x.get("conference"))
        self.assertEqual((old["isNew"], old["tier"]), (False, "B"))                        # 11-23은 14일 밖
        # 둘째 실행: 새 기록만 새로
        cl2 = cl_entries([(10, 2089, "2026-12-18", "ORDER GRANTING Final Approval of Settlement"), *[(i, n, d, x) for i, n, d, x in
                          [(9, 2088, "2026-12-10", "JOINT MOTION for Approval of Settlement with Governmental Entities")]]])
        sc2 = sc1 + [("Jan 11 2027", "Petition DENIED.")]
        sec2, _, _, _ = self.run_once(sec, cl2, sc2, now=NOW + dt.timedelta(days=24))
        new = [x["key"] for c in sec2["cases"] for x in c["entries"] if x["firstSeen"] != sec["generatedAt"]]
        self.assertEqual(len(new), 2)
        denied = next(x for x in sec2["cases"][1]["entries"] if "DENIED" in x["text"])
        self.assertEqual((denied["tier"], denied["isNew"], denied["date"]), ("A", True, "2027-01-11"))

    def test_failure_is_not_zero_and_keeps_previous(self):
        sec, _, _, _ = self.run_once(None, cl_entries([(9, 2088, "2026-12-01", "JOINT MOTION for Approval of Settlement")]), [])
        sec2, checks, _, _ = self.run_once(sec, None, [], cl_err="HTTP 403", sc_status=503)
        self.assertEqual([(c["status"], c.get("error")) for c in checks], [("failed", "HTTP 403"), ("failed", "HTTP 503")])
        mdl = sec2["cases"][0]
        self.assertEqual((mdl["status"], mdl["checkedAt"], [x["key"] for x in mdl["entries"]]), ("failed", sec["generatedAt"], ["cle:9"]))
        self.assertEqual(sec2["seen"]["mdl"], ["cle:9"])

    def test_tiers(self):
        self.assertEqual(t.tier_of("courtlistener", "NOTICE OF APPEARANCE by counsel")[0], "C")
        self.assertEqual(t.tier_of("courtlistener", "STIPULATION to Extend Time to file objection")[0], "A")   # 이의 기한은 합의 절차
        self.assertEqual(t.tier_of("courtlistener", "MINUTES OF Status Conference")[0], "B")
        self.assertEqual(t.tier_of("scotus", "Brief of respondent in opposition filed.")[0], "B")
        # 12-18 운영: 기한 연장 신청·허가는 절차(C), 집행 정지 신청 결정은 A
        self.assertEqual(t.tier_of("scotus", "Application (26A342) granted by Justice Kagan extending the time to file until November 26, 2026.")[0], "C")
        self.assertEqual(t.tier_of("scotus", "Application (26A342) to extend the time to file a petition for a writ of certiorari from September 27, 2026 to October 28, 2026, submitted to Justice Kagan.")[0], "C")
        self.assertEqual(t.tier_of("scotus", "Application (26A999) for stay of mandate granted by Justice Kagan.")[0], "A")
        self.assertEqual(t.tier_of("scotus", "Amicus brief of Washington Legal Foundation submitted.")[0], "B")
        self.assertEqual(t.conference_of("DISTRIBUTED for Conference of 1/8/2027."), "2027-01-08")
        self.assertEqual(t.scotus_date("Dec 16 2026"), "2026-12-16")

    def test_discovery_adds_beat_party_cases_only_and_remembers_others(self):
        page = ('<a href="/search.aspx?filename=/docket/docketfiles/html/public/26-697.html">26-697</a>'
                '<a href="/search.aspx?filename=/docket/docketfiles/html/public/26-700.html">26-700</a>'
                '<a href="/search.aspx?filename=/docket/docketfiles/html/public/26-661.html">26-661</a>'          # 이미 추적(설정 sc)
                '<a href="/search.aspx?filename=/docket/docketfiles/html/public/19-1234.html">19-1234</a>')       # 오래된 해
        jsons = {"26-697": {"PetitionerTitle": "Hyundai Motor America, Inc., Petitioner", "DocketedDate": "December 2, 2026",
                            "ProceedingsandOrder": [{"Date": "Nov 25 2026", "Text": "Petition for a writ of certiorari filed."}]},
                 "26-700": {"PetitionerTitle": "Acme Widgets LLC, Petitioner", "DocketedDate": "December 3, 2026", "ProceedingsandOrder": []},
                 "26-661": {"ProceedingsandOrder": []}}
        got = []

        def get(url, headers=None, timeout=None):
            got.append(url)
            if "search.aspx" in url:
                return R(text_html(page))
            no = url.rsplit("/", 1)[1].replace(".json", "")
            return R(jsons.get(no, {"ProceedingsandOrder": []}))
        cl = make_cl({"results": []})
        sec, checks = t.collect(CASES, "tok", NOW, None, cl_call=cl, budget=Budget(), get=get, sleep=lambda s: None, discover_new=True)
        self.assertEqual([c["case"] for c in sec["discovered"]], ["26-697"])
        self.assertEqual(sec["discovered"][0]["beat"], ["현대차"])
        self.assertEqual(sec["notBeat"], ["scotus-26-700"])
        found = next(c for c in sec["cases"] if c["id"] == "scotus-26-697")
        f = next(e for e in found["entries"] if e["key"] == "found")
        self.assertEqual((f["tier"], f["isNew"], f["date"]), ("A", True, "2026-12-02"))
        disc = next(c for c in checks if c["source"] == "주요 사건 추적 대법원 새 사건 찾기")
        self.assertEqual((disc["status"], disc["found"], disc["candidates"]), ("ok", 1, 2))
        # 다음 실행: 찾은 사건·출입처 아닌 번호는 다시 JSON을 읽지 않는다(추적은 계속)
        got.clear()
        sec2, _ = t.collect(CASES, "tok", NOW, sec, cl_call=cl, budget=Budget(), get=get, sleep=lambda s: None, discover_new=True)
        self.assertFalse(any(u.endswith("/26-700.json") for u in got))
        self.assertEqual(sum(1 for u in got if u.endswith("/26-697.json")), 1)          # 추적 읽기 한 번
        self.assertEqual(len([e for e in next(c for c in sec2["cases"] if c["id"] == "scotus-26-697")["entries"] if e["key"] == "found"]), 1)

    def test_linked_application_is_not_tracked_separately_12_18(self):
        # 12-18 첫 운영: 상고 기한 연장 신청 26A342(26-697과 이어짐)가 따로 추적 사건이 됐다 — 이어진 번호는 빼고 기억만
        cases = [{"id": "scotus-26-697", "label": "상고", "beat": ["현대차"], "source": "scotus", "case": "26-697", "url": "u", "checkTerms": ["대법원"]}]
        prev = {"discovered": [{"id": "scotus-26a342", "label": "자동 발견", "beat": ["현대차"], "source": "scotus", "case": "26A342", "url": "u2",
                                "checkTerms": ["대법원", "미국"], "discovered": "2026-12-18T23:00:00+09:00", "docketed": "2026-09-09"}],
                "cases": [], "seen": {}, "notBeat": []}

        def get(url, headers=None, timeout=None):
            if url.endswith("/26-697.json"):     # 실제 꼴: 이어진 번호가 RelatedCaseNumber가 아니라 기록 글에만
                return R({"CaseNumber": "26-697", "LowerCourtCaseNumbers": "(24-7823, 25-656)", "ProceedingsandOrder": [
                    {"Date": "Sep 09 2026", "Text": "Application (26A342) to extend the time to file a petition for a writ of certiorari from September 27, 2026 to October 28, 2026, submitted to Justice Kagan."}]})
            return R({"ProceedingsandOrder": [{"Date": "Sep 09 2026", "Text": "Application (26A342) to extend the time."}]})
        sec, _ = t.collect(cases, "tok", NOW, prev, cl_call=make_cl({"results": []}), budget=Budget(), get=get, sleep=lambda s: None)
        self.assertEqual([c["id"] for c in sec["cases"]], ["scotus-26-697"])
        self.assertEqual(sec["discovered"], [])
        self.assertIn("scotus-26a342", sec["notBeat"])
        self.assertEqual(t.related_of({"RelatedCaseNumber": "26a342"}), ["26A342"])
        self.assertEqual(t.related_of({"CaseNumber": "26-697", "LowerCourtCaseNumbers": "(24-7823, 25-656)", "LinkedWith": "26A342"}), ["26A342"])

    def test_config_file(self):
        cases = t.load_config()
        self.assertEqual({c["id"] for c in cases}, {"mdl3052", "scotus-26-661", "scotus-26-697", "sknexilis-solus-patent", "sknexilis-solus-dtsa"})
        for c in cases:
            self.assertTrue(c["beat"] and c["label"] and c["url"].startswith("https://") and c["checkTerms"] and c["why"])
            if c["source"] == "courtlistener":
                self.assertTrue(c.get("docket") or (c.get("court") and c.get("docketNumber")))   # id 또는 법원·사건 번호

    def test_docket_found_by_court_and_number_once_12_20(self):
        # 12-20 솔루스첨단소재: SK넥실리스 대 솔루스(텍사스 동부 2:23-cv-00539) — CourtListener id를 몰라 법원·사건 번호로 한 번 찾는다
        case = [{"id": "sk", "label": "특허 소송", "beat": ["솔루스첨단소재"], "source": "courtlistener", "court": "txed",
                 "docketNumber": "2:23-cv-00539", "url": "https://example.test/sk", "checkTerms": ["솔루스"], "why": "시험"}]
        search = {"results": [{"docket_id": 6801, "court_id": "txed", "docketNumber": "2:23-cv-00539-JRG-RSP", "caseName": "SK nexilis v. Solus"},
                              {"docket_id": 9999, "court_id": "nysd", "docketNumber": "2:23-cv-00539", "caseName": "다른 법원 같은 번호"}]}
        entries = cl_entries([(77, 420, "2026-12-15", "FINAL JUDGMENT entered"), (76, 400, "2026-06-01", "VERDICT FORM")])
        calls = []

        def cl(url, token, budget, params=None, get=None, sleep=None):
            calls.append((url, params))
            return (search if url.endswith("/search/") else entries), None
        sec, checks = t.collect(case, "tok", NOW, None, cl_call=cl, budget=Budget(), get=None, sleep=lambda s: None)
        self.assertEqual([c["status"] for c in checks], ["ok"])
        self.assertEqual(calls[0][1], {"q": 'docketNumber:"2:23-cv-00539"', "type": "r", "court": "txed"})
        self.assertEqual(calls[1][1], {"docket": 6801, "order_by": "-date_filed"})     # 같은 법원·같은 번호(판사 꼬리 뗌)만
        got = sec["cases"][0]
        self.assertEqual((got["docket"], got["court"], got["docketNumber"]), (6801, "txed", "2:23-cv-00539"))
        e = {x["key"]: x for x in got["entries"]}
        self.assertEqual((e["cle:77"]["isNew"], e["cle:77"]["tier"]), (True, "A"))    # 14일 안 판결 — 첫 실행에도 새 기록
        self.assertFalse(e["cle:76"]["isNew"])
        # 다음 실행은 저장한 id로 — 검색을 다시 부르지 않는다
        calls.clear()
        t.collect(case, "tok", NOW + dt.timedelta(days=1), sec, cl_call=cl, budget=Budget(), get=None, sleep=lambda s: None)
        self.assertEqual([c[0].rsplit("/", 2)[-2] for c in calls], ["docket-entries"])
        # 못 찾거나(0건) 여럿이면 실패 — 0건이 아니라 미확인
        for body, n in (({"results": []}, 0), ({"results": [{"docket_id": 1, "court_id": "txed", "docketNumber": "2:23-cv-539"},
                                                             {"docket_id": 2, "court_id": "txed", "docketNumber": "2:23-cv-00539"}]}, 2)):
            sec3, checks3 = t.collect(case, "tok", NOW, None, cl_call=lambda *a, body=body, **k: (body, None), budget=Budget(), get=None,
                                      sleep=lambda s: None)
            self.assertEqual((checks3[0]["status"], checks3[0]["error"]), ("failed", f"사건 번호 2:23-cv-00539 찾기 {n}건"))
            self.assertIsNone(sec3["cases"][0]["docket"])
        self.assertEqual(t.norm_docket_no("2:23-cv-00539-JRG-RSP"), t.norm_docket_no("2:23-cv-539"))
        self.assertNotEqual(t.norm_docket_no("2:23-cv-00539"), t.norm_docket_no("2:25-cv-01096"))


if __name__ == "__main__":
    unittest.main()
