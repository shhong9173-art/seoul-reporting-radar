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

    def json(self):
        return self._body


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
        self.assertEqual(t.conference_of("DISTRIBUTED for Conference of 1/8/2027."), "2027-01-08")
        self.assertEqual(t.scotus_date("Dec 16 2026"), "2026-12-16")

    def test_config_file(self):
        cases = t.load_config()
        self.assertEqual({c["id"] for c in cases}, {"mdl3052", "scotus-26-661", "scotus-26-697"})
        for c in cases:
            self.assertTrue(c["beat"] and c["label"] and c["url"].startswith("https://") and c["checkTerms"] and c["why"])


if __name__ == "__main__":
    unittest.main()
