"""US litigation watch: party-only matching, classification, paging, first run vs later runs, ITC 337 body scan."""
import datetime as dt
import sys
import unittest
from unittest import mock
import unittest.mock
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_litigation_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 27, 8, 0, tzinfo=KST)


def case(did, name, parties, date="2026-10-20", court="vaed", nos="", cause=""):
    # Field names as returned by CourtListener v4 search type=r on 2026-10-26.
    return {"docket_id": did, "caseName": name, "party": parties, "court_id": court, "court": court.upper(), "dateFiled": date,
            "dateTerminated": None, "docketNumber": f"1:26-cv-{did}", "docket_absolute_url": f"/docket/{did}/x/", "suitNature": nos,
            "cause": cause, "recap_documents": []}


RESULTS = {
    "자동차": [
        case(1, "Summers v. Hyundai Motor America Inc", ["Summers", "Hyundai Motor America Inc"], cause="15:2301 Magnuson-Moss Warranty Act"),
        case(2, "Hyundai Motor Company v. The Partnerships and Unincorporated Associations Identified on Schedule A",
             ["Hyundai Motor Company", "The Partnerships and Unincorporated Associations Identified on Schedule A"], court="ilnd", nos="840 Trademark"),
        case(3, "Acme Robotics v. Hyundai Motor Manufacturing Alabama, LLC", ["Acme Robotics", "Hyundai Motor Manufacturing Alabama, LLC"],
             nos="190 Contract: Other"),
    ],
    "철강": [case(4, "POSCO v. United States", ["POSCO", "United States"], date="2026-09-29", court="cit"),
            case(5, "Smith v. POSCO International America", ["Smith", "POSCO International America Corp"])],
}
RESULTS["자동차"].append(case(6, "Qingdao Transamerica Tire Industrial Co., Ltd. v. United States",
                             ["Qingdao Transamerica Tire Industrial Co., Ltd.", "United States"], court="cit"))


RESULTS["전력"] = [case(8, "In re: LS Electric Co., Ltd.", ["LS Electric Co., Ltd."], date="2026-10-22", court="cafc")]
# Field names as returned by CourtListener v4 search type=o on 2026-10-28 (court=cit cafc).
CAPTION = ("Slip Op. 26- UNITED STATES COURT OF INTERNATIONAL TRADE POSCO, Plaintiff, GOVERNMENT OF THE REPUBLIC OF KOREA, "
           "Plaintiff-Intervenor, v. Before: Jane A. Restani, Judge UNITED STATES, Court No. 24-00006 Defendant, and NUCOR CORPORATION, "
           "Defendant-Intervenor. OPINION AND ORDER Dated: October 27, 2026")


def opinion(cluster, op, name, snippet, court="cit", date="2026-10-27", dn="24-00006"):
    return {"cluster_id": cluster, "caseName": name, "caseNameFull": "", "court_id": court, "court": court.upper(), "dateFiled": date,
            "docketNumber": dn, "absolute_url": f"/opinion/{cluster}/x/", "opinions": [{"id": op, "snippet": snippet, "download_url": f"https://pdf/{op}.pdf"}]}


OPINIONS = {"count": 4, "next": None, "results": [
    opinion(11046079, 11513853, "POSCO v. United States", CAPTION),
    # Cites 'POSCO v. United States' in the body only: not POSCO's case.
    opinion(11040617, 11508314, "Baroque Timber Indus. (Zhongshan) Co. v. United States",
            "Slip Op. 26-120 UNITED STATES COURT OF INTERNATIONAL TRADE BAROQUE TIMBER, Plaintiff, v. UNITED STATES, Defendant. "
            "OPINION ... see POSCO v. United States, 296 F. Supp. 3d 1320", date="2026-10-20"),
    opinion(500, 501, "Nucor Corporation v. United States", "NOTE: This disposition is nonprecedential. United States Court of Appeals "
            "for the Federal Circuit NUCOR CORPORATION, Plaintiff-Appellant v. UNITED STATES, Defendant-Appellee HYUNDAI STEEL COMPANY, "
            "Defendant-Appellee 2025-1234 Appeal from the United States Court of International Trade", court="cafc", date="2026-10-21", dn="25-1234"),
    opinion(600, 601, "People v. Kia America", "Kia", court="cal", date="2026-10-22"),
]}
TEXTS = {11513853: "Slip Op. 26-\x14\x16\x14 UNITED STATES COURT OF INTERNATIONAL TRADE POSCO, Plaintiff ... OPINION AND ORDER\n"
                   "[Sustaining the Department of Commerce\u2019s second remand redetermination in its countervailing duty order review of "
                   "certain carbon and alloy steel cut-to-length plate from the Republic of Korea.]\nDated: October 27, 2026",
         501: "... For the foregoing reasons, we affirm.\n\nAFFIRMED\n"}
DOCKETS = {8: {"appeal_from_str": "United States Patent and Trademark Office",
               "appellate_case_type_information": "BCA or PTO, Patent Trial and Appeal Board", "nature_of_suit": ""}}


def group_of(q):
    return "자동차" if '"Hyundai Motor"' in q else ("철강" if '"POSCO"' in q else "전력")
FR = {"results": [
    {"title": "Certain Automotive Headlamps and Components Thereof; Notice of Institution of Investigation", "publication_date": "2026-10-15",
     "html_url": "https://www.federalregister.gov/d/2026-1", "document_number": "2026-1", "raw_text_url": "https://fr/full/2026-1.txt"},
    {"title": "Certain Corrosion-Resistant Steel Products From Korea; Institution of Five-Year Reviews", "publication_date": "2026-10-10",
     "html_url": "https://www.federalregister.gov/d/2026-2", "document_number": "2026-2", "raw_text_url": "https://fr/full/2026-2.txt"},
    {"title": "Certain Wireless Earbuds; Notice of Receipt of Complaint; Solicitation of Comments", "publication_date": "2026-10-12",
     "html_url": "https://www.federalregister.gov/d/2026-3", "document_number": "2026-3", "raw_text_url": "https://fr/full/2026-3.txt"},
]}
BODIES = {"2026-1": "<pre>The respondents are:\nHyundai Mobis Co., Ltd., Seoul, Republic of Korea\nAcme Lighting Inc.\n</pre>",
          "2026-2": "<pre>POSCO\n</pre>", "2026-3": "<pre>Respondent: Earbud Co.\n</pre>"}


class R:
    def __init__(self, code=200, body=None, text="", headers=None):
        self.status_code, self.body, self.text, self.headers = code, body, text, headers or {}

    def json(self):
        return self.body


def fake(cl_code=200, calls=None, pages=None, throttle=None, log=None, opinions=None):
    throttle = list(throttle or [])
    def get(url, params=None, headers=None, timeout=None):
        if calls is not None:
            calls.append(url)
        if log is not None:
            log.append((url, dict(params or {})))
        if url.startswith(w.CL_BASE):
            assert headers["Authorization"] == "Token t"
            if throttle:
                return R(429, {"detail": "Request was throttled."}, headers={"Retry-After": throttle.pop(0)})
            if cl_code != 200:
                return R(cl_code, {"detail": "x"})
            if url.startswith(f"{w.CL_BASE}/opinions/"):
                return R(body={"plain_text": TEXTS.get(int(url.rstrip("/").rsplit("/", 1)[1]), "")})
            if url.startswith(f"{w.CL_BASE}/dockets/"):
                did = int(url.rstrip("/").rsplit("/", 1)[1])
                return R(body=DOCKETS[did]) if did in DOCKETS else R(404, {"detail": "Not found."})
            if (params or {}).get("type") == "o":
                return R(body=opinions if opinions is not None else OPINIONS)
            if pages and url in pages:
                return R(body=pages[url])
            g = group_of(params["q"])
            if pages and g in pages:
                return R(body=pages[g])
            return R(body={"count": len(RESULTS.get(g, [])), "next": None, "results": RESULTS.get(g, [])})
        if url == w.trw.FR_API:
            return R(body=FR)
        if url.startswith("https://fr/full/"):
            doc = url.rsplit("/", 1)[1].replace(".txt", "")
            return R(text=BODIES[doc])
        return R(404)
    return get


def dockets_checks(doc):
    return [c for c in doc["checks"] if c["source"].startswith("CourtListener") and c.get("kind") != "opinions"]


def run(previous=None, **k):
    return w.run("t", now=NOW, previous=previous, get=fake(**k), sleep=lambda s: None)


class Litigation(unittest.TestCase):
    def test_group_added_later_reads_old_cases_as_baseline(self):
        # 11-01 '석유화학·정유' 묶음처럼 감시 도중 더한 묶음의 첫 읽기: 접수 3일보다 오래된 사건은 기준선
        prev = {"cases": [], "checks": [{"source": f"CourtListener {g}", "status": "ok"} for g, _ in w.GROUPS if g != "전력·에너지·화학"]}
        doc = run(previous=prev)
        cases = {x["id"]: x for x in doc["cases"]}
        self.assertTrue(cases["cl:8"].get("baseline"))            # 전력 묶음이 새 묶음, 10-22 접수
        self.assertNotIn("baseline", cases["cl:4"])               # 아는 묶음(철강)의 사건은 그대로
        again = w.run("t", now=NOW, previous=doc, get=fake(), sleep=lambda s: None)
        self.assertTrue({x["id"]: x for x in again["cases"]}["cl:8"].get("baseline"))   # 이어짐

    def test_party_matching_and_classification(self):
        doc = run()
        cases = {x["id"]: x for x in doc["cases"]}
        self.assertNotIn("cl:5", cases)  # POSCO International is not 포스코
        self.assertNotIn("cl:6", cases)  # Hankook only mentioned in someone else's case
        self.assertEqual(cases["cl:4"]["category"], "국제무역법원(무역구제 소송)")
        self.assertEqual(cases["cl:4"]["role"], "원고")
        self.assertEqual(cases["cl:3"]["category"], "계약")
        self.assertEqual(cases["cl:3"]["role"], "피고·기타 당사자")
        self.assertEqual(cases["cl:1"]["category"], "소비자·제조물책임")
        self.assertEqual(cases["cl:1"]["priority"], 3)
        self.assertEqual(cases["cl:2"]["category"], "위조품 단속(상표)")
        self.assertEqual([x["id"] for x in doc["cases"]][:3], ["cl:8", "cl:4", "cl:3"])  # Federal Circuit / trade court first, then contract
        self.assertEqual(cases["cl:4"]["url"], "https://www.courtlistener.com/docket/4/x/")
        self.assertFalse(any(x["isNew"] for x in doc["cases"]))  # first run is a baseline

    def test_injury_party_names_are_consumer_cases_11_21(self):
        # 11-18·11-19 D. Colorado 접수(종류·사유 칸 빈 채) — 후견인이 원고인 상해 소송이 '분류 없음'(B)으로 두 번 떴다
        c = lambda name, **kw: w.classify({"court_id": "cod", "caseName": name, **kw})  # noqa: E731
        self.assertEqual(c("Scott Cooper as conservator for Nathan Ballenger v. Hyundai Motor America Corporation"), ("소비자·제조물책임", 3))
        self.assertEqual(c("Estate of Jane Roe v. Kia America, Inc."), ("소비자·제조물책임", 3))
        self.assertEqual(c("Doe, as next friend of J.D. v. Hyundai Motor Company")[1], 3)
        self.assertEqual(c("Acme Parts LLC v. Hyundai Motor America"), ("분류 없음", 2))          # 회사끼리 사건은 그대로
        self.assertEqual(c("Smith as executor v. Hyundai Motor America", suitNature="190 Contract: Other")[0], "계약")   # 종류 칸이 있으면 그것
        # 개인 원고 ↔ 판매법인, 종류·사유 칸 빈 접수 직후(11-20 'Vierra v. Hyundai Motor America') — 분류 대기 C, 칸이 채워지면 다시 분류
        self.assertEqual(c("Vierra v. Hyundai Motor America"), ("분류 대기(개인 원고 — 소비자 소송일 수 있음)", 3))
        self.assertEqual(c("Jane Doe v. Kia America, Inc.")[1], 3)
        self.assertEqual(c("Acme Logistics LLC v. Hyundai Motor America"), ("분류 없음", 2))     # 회사 원고는 그대로
        self.assertEqual(c("State of Minnesota v. Hyundai Motor America")[1], 2)
        self.assertEqual(c("Vierra v. Hyundai Motor America", suitNature="442 Civil Rights: Jobs")[0], "고용 차별(개인)")
        self.assertEqual(c("Vierra v. Hyundai Motor Company")[1], 2)                              # 본사 상대는 그대로

    def test_magnuson_moss_cases_fold_whatever_the_suit_type_12_13(self):
        # 12-13 운영: 레몬법(매그너슨-모스 보증법) 사건이 종류 칸 때문에 계약·기타 법령(B)으로 떴다
        c = lambda name, **kw: w.classify({"court_id": "vawd", "caseName": name, **kw})  # noqa: E731
        self.assertEqual(c("Liu v. Kia America, Inc.", suitNature="190 Contract: Other", cause="15:2301 Magnuson-Moss Warranty Act"), ("소비자·제조물책임", 3))
        self.assertEqual(c("Thibodeaux v. Kia America, Inc.", suitNature="890 Other Statutory Actions", cause="15:2301 Magnuson-Moss Warranty Act"), ("소비자·제조물책임", 3))
        # 회사끼리 계약 다툼(근거가 보증법이 아닌 것)은 그대로 계약
        self.assertEqual(c("Pereira v. Kia America, Inc.", suitNature="190 Contract: Other", cause="28:1332 Diversity-Other Contract"), ("계약", 1))
        self.assertEqual(c("Acme Parts LLC v. Hyundai Motor America", suitNature="190 Contract: Other", cause="28:1332 Breach of Warranty"), ("계약", 1))

    def test_later_run_marks_new_and_keeps_older_cases(self):
        first = run()
        first["cases"] = [x for x in first["cases"] if x["id"] != "cl:3"]
        first["cases"].append(dict(first["cases"][0], id="cl:99", dateFiled="2026-08-01", caseName="Old v. Hyundai Motor America"))
        doc = run(previous=first)
        cases = {x["id"]: x for x in doc["cases"]}
        self.assertTrue(cases["cl:3"]["isNew"])
        self.assertFalse(cases["cl:4"]["isNew"])
        self.assertIn("cl:99", cases)  # outside the 45-day window, inside 120-day retention

    def test_paging_follows_next(self):
        nxt = "https://www.courtlistener.com/api/rest/v4/search/?page=2"
        pages = {"자동차": {"count": 4, "next": nxt, "results": RESULTS["자동차"]},
                 nxt: {"count": 4, "next": None, "results": [case(7, "Lee v. Hyundai Motor America", ["Lee", "Hyundai Motor America"])]}}
        doc = run(pages=pages)
        self.assertIn("cl:7", {x["id"] for x in doc["cases"]})

    def test_refused_token_stops_and_is_failed(self):
        calls = []
        doc = run(cl_code=401, calls=calls)
        cl = dockets_checks(doc)
        self.assertEqual(len(cl), len(w.GROUPS))
        self.assertEqual(cl[0]["error"], "HTTP 401 토큰 거부")
        self.assertTrue(all(c["status"] == "failed" for c in cl))
        op = next(c for c in doc["checks"] if c.get("kind") == "opinions")
        self.assertEqual((op["status"], op["error"]), ("failed", "앞 질의 중단(HTTP 401 토큰 거부)"))
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(sum(1 for u in calls if u.startswith(w.CL_BASE)), 1)  # no opinion search, no details after a refusal
        self.assertIsNone(doc["coveredThrough"])

    def test_group_queries_spaced_and_or_joined(self):
        log, sleeps = [], []
        doc = w.run("t", now=NOW, get=fake(log=log), sleep=sleeps.append)
        searches = [p for u, p in log if u.startswith(w.CL_API) and p.get("type") == "r"]
        self.assertEqual(len(searches), 4)  # 자동차·철강·전력/에너지/화학·석유화학/정유(11-01)
        cl_all = [u for u, _ in log if u.startswith(w.CL_BASE)]
        # 4 docket searches + 1 Federal Circuit docket detail + 1 opinion search + 2 opinion texts, all spaced
        self.assertEqual(len(cl_all), 8)
        self.assertEqual(sleeps.count(w.CALL_GAP), 8)
        self.assertEqual(doc["coveredThrough"], NOW.isoformat(timespec="seconds"))
        self.assertTrue(all(c["since"] == "2026-09-12" for c in dockets_checks(doc)))

    def test_short_retry_after_is_waited_once(self):
        sleeps = []
        doc = w.run("t", now=NOW, get=fake(throttle=["30"]), sleep=sleeps.append)
        self.assertIn(30, sleeps)
        self.assertTrue(all(c["status"] == "ok" for c in doc["checks"] if c["source"].startswith("CourtListener")))

    def test_long_retry_after_stops_remaining_groups(self):
        calls = []
        doc = run(throttle=["85774"], calls=calls)
        cl = [c for c in doc["checks"] if c["source"].startswith("CourtListener")]
        self.assertEqual(cl[0]["error"], "HTTP 429 호출 한도(재시도 85774초 뒤)")
        self.assertTrue(all(c["status"] == "failed" for c in cl))
        self.assertEqual(len(cl), len(w.GROUPS) + 1)  # groups + rulings
        self.assertEqual(sum(1 for u in calls if u.startswith(w.CL_BASE)), 1)

    def test_window_narrows_after_a_complete_run(self):
        self.assertEqual(w.window_start(NOW, None), "2026-09-12")
        self.assertEqual(w.window_start(NOW, {"coveredThrough": "2026-10-26T07:50:00+09:00"}), "2026-10-19")
        self.assertEqual(w.window_start(NOW, {"coveredThrough": "2026-01-01T07:50:00+09:00"}), "2026-09-12")


class Rulings(unittest.TestCase):
    def test_trade_court_ruling_with_holding_and_reading(self):
        log = []
        doc = w.run("t", now=NOW, get=fake(log=log), sleep=lambda s: None)
        q = next(p for u, p in log if p.get("type") == "o")
        self.assertEqual((q["court"], q["filed_after"], q["order_by"]), ("cit cafc", "2026-10-06", "dateFiled desc"))
        self.assertIn('"POSCO"', q["q"])
        self.assertIn('"LS Electric"', q["q"])
        self.assertIn('"S-Oil Corporation"', q["q"])
        ops = {x["id"]: x for x in doc["opinions"]}
        self.assertEqual(sorted(ops), ["op:11046079", "op:500"])  # citing-only CIT case and a state court left out
        posco = ops["op:11046079"]
        self.assertEqual((posco["beat"], posco["role"], posco["courtId"], posco["docketNumber"]), (["포스코"], "원고", "cit", "24-00006"))
        self.assertTrue(posco["holding"].startswith("Sustaining the Department of Commerce\u2019s second remand redetermination"))
        self.assertEqual(posco["holdingKo"], "유지")
        self.assertIn("받아들여지지 않았다는 뜻으로 읽힘(판결문 본문 확인 전)", posco["reading"])
        self.assertIsNone(posco["slipOp"])  # control characters in the slip number are dropped, not guessed
        self.assertEqual(posco["pdf"], "https://pdf/11513853.pdf")
        nucor = ops["op:500"]
        self.assertEqual((nucor["beat"], nucor["role"], nucor["holding"], nucor["holdingKo"]), (["현대제철"], "피고·참가인 등", "AFFIRMED", "원심 확정"))
        self.assertIsNone(nucor["reading"])  # a reading is only offered for a beat plaintiff against the government
        self.assertFalse(any(x["isNew"] for x in doc["opinions"]))  # first run is a baseline
        self.assertTrue(any(c.get("kind") == "opinions" and c["status"] == "ok" and c["own"] == 2 for c in doc["checks"]))

    def test_long_holding_is_cut_with_mark_and_glossed_whole(self):
        long = ("Sustaining in part the U.S. Department of Commerce\u2019s affirmative findings of circumvention of the antidumping duty "
                "orders on certain circular welded steel pipe products from the Republic of Korea and India, " + "including the scope "
                "rulings on the subject merchandise, " * 4 + "and remanding in part the U.S. Department of Commerce\u2019s negative finding")
        self.assertGreater(long.index("remanding"), w.HOLDING_MAX)
        saved = TEXTS[11513853]
        TEXTS[11513853] = f"Slip Op. 26-141 UNITED STATES COURT OF INTERNATIONAL TRADE POSCO, Plaintiff ... OPINION\n[{long}.]\nDated: x"
        try:
            doc = w.run("t", now=NOW, get=fake(), sleep=lambda s: None)
        finally:
            TEXTS[11513853] = saved
        posco = next(x for x in doc["opinions"] if x["id"] == "op:11046079")
        self.assertTrue(posco["holding"].endswith("…"))
        self.assertLessEqual(len(posco["holding"]), w.HOLDING_MAX + 1)
        self.assertEqual(posco["holdingKo"], "일부 유지·일부 재검토 환송")  # the verb past the cut still read
        self.assertEqual(w.marked("x" * w.HOLDING_MAX), "x" * w.HOLDING_MAX + "…")   # a row stored before the mark
        self.assertEqual((w.marked("AFFIRMED"), w.marked(None)), ("AFFIRMED", None))

    def test_later_run_marks_new_ruling_and_does_not_reread_texts(self):
        first = w.run("t", now=NOW, get=fake(), sleep=lambda s: None)
        first["opinions"] = [x for x in first["opinions"] if x["id"] != "op:500"]
        log = []
        doc = w.run("t", now=NOW + dt.timedelta(days=1), previous=first, get=fake(log=log), sleep=lambda s: None)
        ops = {x["id"]: x for x in doc["opinions"]}
        self.assertTrue(ops["op:500"]["isNew"])
        self.assertFalse(ops["op:11046079"]["isNew"])
        self.assertEqual(ops["op:11046079"]["holdingKo"], "유지")  # kept from the previous run
        texts = [u for u, _ in log if "/opinions/" in u]
        self.assertEqual(texts, [f"{w.CL_BASE}/opinions/501/"])

    def test_failed_ruling_search_keeps_previous_and_does_not_block_case_window(self):
        first = w.run("t", now=NOW, get=fake(), sleep=lambda s: None)
        bad = fake(opinions=None)

        def get(url, params=None, headers=None, timeout=None):
            if (params or {}).get("type") == "o":
                return R(500, {"detail": "x"})
            return bad(url, params, headers, timeout)
        doc = w.run("t", now=NOW + dt.timedelta(days=1), previous=first, get=get, sleep=lambda s: None)
        op = next(c for c in doc["checks"] if c.get("kind") == "opinions")
        self.assertEqual((op["status"], op["error"]), ("failed", "HTTP 500"))
        self.assertEqual({x["id"] for x in doc["opinions"]}, {x["id"] for x in first["opinions"]})
        self.assertEqual(doc["status"], "partial")
        self.assertIsNotNone(doc["coveredThrough"])  # docket searches were complete

    def test_gloss_reads_only_clause_opening_verbs(self):
        self.assertEqual(w.gloss("Sustaining in part and remanding in part Commerce's final results"), "일부 유지·일부 재검토 환송")
        self.assertEqual(w.gloss("Granting defendant's motion to dismiss"), "신청 인용")
        self.assertEqual(w.gloss("AFFIRMED-IN-PART, VACATED-IN-PART, AND REMANDED"), "일부 원심 확정·일부 취소·재검토 환송")
        self.assertEqual(w.gloss("Sustaining Commerce's remand redetermination, which was remanded twice"), "유지")
        self.assertIsNone(w.gloss("Opinion and order"))


class Explain(unittest.TestCase):
    def test_federal_circuit_appeal_from_patent_board(self):
        doc = run()
        ls = next(x for x in doc["cases"] if x["id"] == "cl:8")
        self.assertEqual(ls["role"], "신청·항소인(In re)")
        self.assertEqual((ls["appealFrom"], ls["caseType"]), ("United States Patent and Trademark Office", "BCA or PTO, Patent Trial and Appeal Board"))
        self.assertEqual(ls["summary"], "LS일렉트릭, 미국 특허청 특허심판원(PTAB) 결정에 불복해 연방순회항소법원에 항소(사건 1:26-cv-8, 2026-10-22 접수)")
        posco = next(x for x in doc["cases"] if x["id"] == "cl:4")
        self.assertEqual(posco["summary"], "포스코, 미국 정부를 상대로 국제무역법원에 소송 제기(2026-09-29 접수, 다툰 판정은 소장에서 확인)")
        self.assertNotIn("appealFrom", posco)  # no detail call for trade-court dockets
        self.assertIsNone(next(x for x in doc["cases"] if x["id"] == "cl:3")["summary"])

    def test_cases_kept_from_earlier_runs_get_details_and_summaries(self):
        # State as stored before summaries existed: no appealFrom/detailTried/summary on any case.
        first = run()
        bare = {**first, "cases": [{k: v for k, v in x.items() if k not in ("appealFrom", "caseType", "detailTried", "summary")}
                                   for x in first["cases"]]}
        bare["cases"].append({"id": "cl:77", "beat": ["포스코"], "caseName": "POSCO v. United States", "courtId": "cit", "court": "CIT",
                              "docketNumber": "1:26-cv-04229", "dateFiled": "2026-09-29", "category": "국제무역법원(무역구제 소송)",
                              "priority": 0, "role": "원고", "url": "https://cl/77", "firstSeen": "2026-09-30T07:50:00+09:00"})
        log = []
        doc = w.run("t", now=NOW + dt.timedelta(hours=1), previous=bare, get=fake(log=log), sleep=lambda s: None)
        by = {x["id"]: x for x in doc["cases"]}
        self.assertEqual(sum(1 for u, _ in log if "/dockets/" in u), 1)
        self.assertTrue(by["cl:8"]["summary"].startswith("LS일렉트릭, 미국 특허청 특허심판원(PTAB) 결정에 불복해"))
        self.assertEqual(by["cl:77"]["summary"], "포스코, 미국 정부를 상대로 국제무역법원에 소송 제기(2026-09-29 접수, 다툰 판정은 소장에서 확인)")

    def test_failed_detail_is_tried_again_but_missing_docket_is_not(self):
        def flaky(status):
            base = fake()

            def get(url, params=None, headers=None, timeout=None):
                if "/dockets/" in url:
                    return R(status, {"detail": "x"})
                return base(url, params, headers, timeout)
            return get
        doc = w.run("t", now=NOW, get=flaky(500), sleep=lambda s: None)
        ls = next(x for x in doc["cases"] if x["id"] == "cl:8")
        self.assertFalse(ls.get("detailTried"))
        self.assertIsNone(ls["summary"])
        gone = w.run("t", now=NOW, get=flaky(404), sleep=lambda s: None)
        self.assertTrue(next(x for x in gone["cases"] if x["id"] == "cl:8")["detailTried"])

    def test_details_are_read_once(self):
        first = run()
        log = []
        doc = w.run("t", now=NOW, previous=first, get=fake(log=log), sleep=lambda s: None)
        self.assertFalse(any("/dockets/" in u for u, _ in log))
        self.assertEqual(next(x for x in doc["cases"] if x["id"] == "cl:8")["appealFrom"], "United States Patent and Trademark Office")


class Itc(unittest.TestCase):
    def test_337_only_and_named_companies(self):
        doc = run()
        itc = {x["id"]: x for x in doc["itc"]}
        self.assertEqual(list(itc), ["fr:2026-1"])  # AD/CVD 'From Korea' notice and unnamed complaint left out
        self.assertEqual(itc["fr:2026-1"]["stage"], "조사 개시")
        self.assertEqual(itc["fr:2026-1"]["named"][0]["company"], "현대모비스")
        self.assertIn("fr:2026-3", doc["itcChecked"])
        self.assertNotIn("fr:2026-2", doc["itcChecked"])

    def test_checked_bodies_are_not_read_again(self):
        first = run()
        calls = []
        w.run("t", now=NOW, previous=first, get=fake(calls=calls), sleep=lambda s: None)
        self.assertFalse(any(u.startswith("https://fr/full/") for u in calls))


    def test_kg_steel_old_and_new_names(self):
        self.assertEqual(w.beat_in("KG Dongbu Steel Co. v. United States"), ["KG스틸"])
        self.assertEqual(w.beat_in("Dongbu Steel Co., Ltd. v. United States"), ["KG스틸"])
        self.assertEqual(w.beat_in("KG Steel Corporation"), ["KG스틸"])
        self.assertEqual(w.beat_in("KG Mobility America"), ["KG모빌리티"])


    def test_cit_slip_opinion_list_same_day(self):
        # 실제 CIT 목록 행 형식(10-29 열람)
        html = """<table><tr><th>Number</th></tr>
<tr>
<td class="rtecenter"><a href="/sites/cit/files/26-132.pdf">26-132</a></td>
<td style="vertical-align:middle">In re Raj K. Patel</td>
<td class="rtecenter">10/27/2026</td>
<td class="rtecenter">26-04703</td>
<td class="rtecenter">Restani</td>
<td class="rtecenter">1581(i)</td>
</tr>
<tr>
<td class="rtecenter"><a href="/sites/cit/files/26-131.pdf">26-131</a></td>
<td style="vertical-align:middle">POSCO v. United States</td>
<td class="rtecenter">10/27/2026</td>
<td class="rtecenter">24-00006</td>
<td class="rtecenter">Restani</td>
<td class="rtecenter">1581(c)</td>
</tr>
<tr>
<td class="rtecenter"><a href="/sites/cit/files/26-130.pdf">26-130</a></td>
<td style="vertical-align:middle">KG Dongbu Steel Co. v. United States</td>
<td class="rtecenter">10/20/2026</td>
<td class="rtecenter">22-00047</td>
<td class="rtecenter">Choe-Groves</td>
<td class="rtecenter">1581(c)</td>
</tr>
<tr>
<td class="rtecenter"><a href="/sites/cit/files/26-12.pdf">26-12</a></td>
<td style="vertical-align:middle">Hyundai Steel Co. v. United States</td>
<td class="rtecenter">01/20/2026</td>
<td class="rtecenter">23-00001</td>
<td class="rtecenter">Barnett</td>
<td class="rtecenter">1581(c)</td>
</tr></table>"""

        class R:
            status_code, text = 200, html
        now = dt.datetime(2026, 10, 28, 7, 50, tzinfo=w.KST)
        rows, check = w.cit_direct(now, None, get=lambda *a, **k: R())
        self.assertEqual(check["status"], "ok")
        by = {r["slipOp"]: r for r in rows}
        self.assertEqual(sorted(by), ["26-130", "26-131"])  # 사건 당사자만, 21일 안만
        self.assertEqual((by["26-131"]["beat"], by["26-131"]["role"], by["26-131"]["dateFiled"]), (["포스코"], "원고", "2026-10-27"))
        self.assertEqual(by["26-131"]["pdf"], "https://www.cit.uscourts.gov/sites/cit/files/26-131.pdf")
        self.assertEqual(by["26-130"]["beat"], ["KG스틸"])
        # CourtListener가 나중에 같은 판결을 주면 한 줄로, 먼저 본 시각 유지
        cl = [{"id": "op:9", "slipOp": "26-131", "dateFiled": "2026-10-27", "holding": "Sustaining ...", "firstSeen": "2026-10-28T14:55:00+09:00"}]
        merged = w.merge_opinions(cl, rows)
        posco = [r for r in merged if r.get("slipOp") == "26-131"]
        self.assertEqual(len(posco), 1)
        self.assertEqual((posco[0]["id"], posco[0]["firstSeen"], posco[0]["holding"]), ("op:9", "2026-10-28T07:50:00+09:00", "Sustaining ..."))
        # 11-21 운영: CourtListener 첫머리 글에 'Slip Op.'가 없어 같은 판결이 두 줄로 나왔다 — PDF 주소에서 번호를 읽는다
        self.assertEqual(w.slip_of("POSCO v. United States Court No. 24-00006", "http://www.cit.uscourts.gov/sites/cit/files/26-131.pdf"), "26-131")
        self.assertEqual(w.slip_of("Slip Op. 26-130 KG Dongbu", None), "26-130")
        self.assertIsNone(w.slip_of("no number", "https://www.courtlistener.com/pdf/abc.pdf"))
        cl2 = [{"id": "op:11046079", "slipOp": w.slip_of("POSCO v. United States", "http://www.cit.uscourts.gov/sites/cit/files/26-131.pdf"),
                "dateFiled": "2026-10-27", "holding": "Sustaining ...", "firstSeen": "2026-10-29T01:21:00+09:00"}]
        self.assertEqual(len([r for r in w.merge_opinions(cl2, rows) if r.get("slipOp") == "26-131"]), 1)
        stored = [{"id": "op:11046079", "slipOp": None, "pdf": "http://www.cit.uscourts.gov/sites/cit/files/26-131.pdf", "dateFiled": "2026-10-27",
                   "holding": "Sustaining ...", "firstSeen": "2026-10-29T01:21:00+09:00"}]      # 예전에 번호 없이 저장된 줄
        merged = w.merge_opinions(stored, rows)
        self.assertEqual([r["id"] for r in merged if r.get("slipOp") == "26-131"], ["op:11046079"])

    def test_cit_pdf_holding_when_courtlistener_lags_12_18(self):
        # 12-16 현대제철 Slip Op. 26-150: 법원 목록에서만 보여 '요지 미추출' — 법원 PDF 첫머리 대괄호 요지를 읽는다
        rows = [{"id": "cit:26-150", "courtId": "cit", "caseName": "Hyundai Steel Co. v. United States", "beat": ["현대제철"],
                 "pdf": "https://www.cit.uscourts.gov/sites/cit/files/26-150.pdf", "holding": None},
                {"id": "op:7", "courtId": "cit", "caseName": "POSCO v. United States", "beat": ["포스코"], "holding": None,
                 "pdf": "https://storage.courtlistener.com/pdf/x.pdf", "citPdf": "http://www.cit.uscourts.gov/sites/cit/files/26-131.pdf"},
                {"id": "op:8", "courtId": "cafc", "caseName": "SeAH Steel v. United States", "beat": ["세아"], "holding": None,
                 "pdf": "https://cafc.uscourts.gov/x.pdf"}]
        asked = []

        class R:
            status_code, content = 200, b"%PDF"

        def get(url, headers=None, timeout=None):
            asked.append(url)
            return R()
        texts = {0: "Slip Op. 26-150 UNITED STATES COURT OF INTERNATIONAL TRADE HYUNDAI STEEL CO., Plaintiff [Sustaining in part and remanding in part "
                    "Commerce's final results of the administrative review.] Dated: December 16, 2026",
                 1: "POSCO v. United States OPINION AND ORDER (no bracket summary)"}
        n = iter(range(9))
        out = w.cit_pdf_holdings(rows, None, get=get, sleep=lambda s: None, text_of=lambda c: texts.get(next(n), ""))
        self.assertEqual(asked, ["https://www.cit.uscourts.gov/sites/cit/files/26-150.pdf", "https://www.cit.uscourts.gov/sites/cit/files/26-131.pdf"])
        self.assertTrue(out[0]["holding"].startswith("Sustaining in part and remanding in part Commerce"))
        self.assertEqual((out[0]["holdingFrom"], out[0]["pdfTries"]), ("법원 PDF", 1))
        self.assertIsNone(out[1]["holding"])                       # 요지 괄호가 없으면 그대로(다음 실행에 다시)
        self.assertEqual(out[1]["pdfTries"], 1)
        self.assertNotIn("pdfTries", out[2])                       # 항소법원·CourtListener PDF는 이 경로로 안 읽는다
        # 지금 규칙으로 세 번 못 뽑은 판결은 더 안 읽는다
        prev = {"opinions": [{"id": "op:7", "pdfTries": 3, "pdfRule": w.CIT_PDF_RULE}]}
        asked.clear()
        w.cit_pdf_holdings([dict(rows[1])], prev, get=get, sleep=lambda s: None, text_of=lambda c: "")
        self.assertEqual(asked, [])
        # 12-18: 요지 규칙이 바뀌기 전(pdfRule 없음)에 세 번 읽은 판결은 새 규칙으로 한 번 더(KG스틸 26-130)
        asked.clear()
        fresh = {k: v for k, v in rows[1].items() if k not in ("pdfTries", "pdfRule", "holdingError")}   # 저장분에서 다시 읽은 줄
        again = w.cit_pdf_holdings([fresh], {"opinions": [{"id": "op:7", "pdfTries": 3}]}, get=get, sleep=lambda s: None,
                                   text_of=lambda c: "KG DONGBU STEEL CO. v. UNITED STATES [Amending the court's prior judgments in light of the "
                                                     "Federal Circuit's decision in KG Dongbu Steel Co. v. Nucor Corp.] " + "x" * 300)
        self.assertEqual(len(asked), 1)
        self.assertEqual((again[0]["holdingKo"], again[0]["pdfTries"], again[0]["pdfRule"]), ("판결 고침", 1, w.CIT_PDF_RULE))

    def test_any_gerund_bracket_is_the_holding_and_misses_say_why_12_18(self):
        row = {"id": "cit:26-200", "courtId": "cit", "caseName": "x", "pdf": "https://www.cit.uscourts.gov/sites/cit/files/26-200.pdf", "holding": None}

        class R:
            status_code, content = 200, b"%PDF"
        get = lambda *a, **k: R()  # noqa: E731
        body = "Slip Op. 26-200 [Ordering the parties to file a joint status report on the remand redetermination schedule.] " + "y" * 300
        out = w.cit_pdf_holdings([dict(row)], None, get=get, sleep=lambda s: None, text_of=lambda c: body)
        self.assertTrue(out[0]["holding"].startswith("Ordering the parties"))
        self.assertEqual((out[0]["holdingKo"], out[0]["holdingFrom"]), ("기타(원문 확인)", "법원 PDF"))
        miss = w.cit_pdf_holdings([dict(row)], None, get=get, sleep=lambda s: None, text_of=lambda c: "OPINION AND ORDER " + "z" * 400)
        self.assertEqual((miss[0]["holding"], miss[0]["holdingError"]), (None, "법원 PDF 첫 두 쪽에 괄호 요지 없음"))
        scan = w.cit_pdf_holdings([dict(row)], None, get=get, sleep=lambda s: None, text_of=lambda c: "")
        self.assertEqual(scan[0]["holdingError"], "법원 PDF 글자 없음(스캔 가능)")
        # 짧은 대괄호·대문자 표기([PROPOSED])는 요지가 아니다
        short = w.cit_pdf_holdings([dict(row)], None, get=get, sleep=lambda s: None, text_of=lambda c: "[PROPOSED] [Pending] " + "q" * 400)
        self.assertIsNone(short[0]["holding"])

    def test_cit_pdf_failure_is_noted_not_fatal_12_18(self):
        rows = [{"id": "cit:26-151", "courtId": "cit", "caseName": "x", "pdf": "https://www.cit.uscourts.gov/sites/cit/files/26-151.pdf", "holding": None}]

        class R:
            status_code, content = 503, b""
        out = w.cit_pdf_holdings(rows, None, get=lambda *a, **k: R(), sleep=lambda s: None, text_of=lambda c: "")
        self.assertEqual(out[0]["holdingError"], "법원 PDF HTTP 503")

    def test_cit_list_failure_is_reported_not_zero(self):
        class R:
            status_code, text = 503, ""
        calls, waits = [], []
        rows, check = w.cit_direct(dt.datetime(2026, 10, 28, tzinfo=w.KST), None, get=lambda *a, **k: calls.append(1) or R(), sleep=waits.append)
        self.assertEqual((rows, check["status"], check["error"]), ([], "failed", "HTTP 503"))
        self.assertEqual((len(calls), waits), (2, [10.0]))  # 5xx는 한 번만 다시

    def test_cit_connection_error_retried_once_then_ok(self):
        class R:
            status_code, text = 200, "<table></table>"
        state = {"n": 0}

        def flaky(*a, **k):
            state["n"] += 1
            if state["n"] == 1:
                raise type("ConnectionError", (Exception,), {})("reset")
            return R()
        rows, check = w.cit_direct(dt.datetime(2026, 10, 28, tzinfo=w.KST), None, get=flaky, sleep=lambda s: None)
        self.assertEqual((check["status"], state["n"]), ("ok", 2))
        # 404 같은 4xx는 다시 하지 않는다
        class N:
            status_code, text = 404, ""
        calls = []
        _, check = w.cit_direct(dt.datetime(2026, 10, 28, tzinfo=w.KST), None, get=lambda *a, **k: calls.append(1) or N(), sleep=lambda s: None)
        self.assertEqual((check["error"], len(calls)), ("HTTP 404", 1))




class MiddayRetry(unittest.TestCase):
    """12-08: 낮 재시도 칸(13:50)은 오늘 아침 결과가 정상이면 건너뛴다 — main()이 CourtListener를 부르기 전에 돌아온다."""
    def test_main_skips_when_today_is_complete(self):
        import private_store
        good = {"generatedAt": "2026-12-08T07:50:00+09:00", "status": "complete", "checks": [{"source": "CourtListener 자동차", "status": "ok"}]}
        calls = []
        with mock.patch.dict("os.environ", {"COURTLISTENER_TOKEN": "t", "MCP_ACCESS_TOKEN": "m", "GITHUB_EVENT_NAME": "workflow_dispatch"}, clear=False), \
                mock.patch.object(private_store, "get", lambda name, token: good), \
                mock.patch.object(w, "run", lambda *a, **k: calls.append(1)), \
                mock.patch.object(w.dt, "datetime", wraps=w.dt.datetime) as fake_dt, \
                mock.patch("sys.argv", ["us_litigation_watch.py"]):
            fake_dt.now.return_value = w.dt.datetime(2026, 12, 8, 13, 50, tzinfo=w.KST)
            w.main()
        self.assertEqual(calls, [])
        self.assertEqual(w.RETRY_FROM_HOUR, 12)


class KratonParty(unittest.TestCase):
    """12-08: DL케미칼 미국 자회사 크레이튼 — 석유화학·정유 묶음 질의 낱말과 당사자 판정(파산 법원 사건명 피고 쪽 포함)."""
    def test_kraton_is_dl_chemical_subsidiary(self):
        self.assertIn("Kraton Corporation", dict(w.GROUPS)["석유화학·정유"])
        self.assertEqual([c for c, rx in w.PARTIES if __import__("re").search(rx, "Kraton Polymers U.S. LLC", __import__("re").I)], ["DL케미칼(자회사)"])
        self.assertEqual([c for c, rx in w.BK_NAMES if __import__("re").search(rx, "Kraton Chemical, LLC", __import__("re").I)], ["DL케미칼(자회사)"])


class SlowCourtListener(unittest.TestCase):
    """12-08: CourtListener 검색이 느린 날(12-03 질의 2/7, 12-07 22:50 4/8 — 전부 ReadTimeout) 30초 쉬고 90초 기다려 한 번만 다시, 실행 전체 세 번까지."""
    def test_timeout_then_ok_waits_longer_once(self):
        seen, waits = [], []

        def get(url, params=None, headers=None, timeout=None):
            seen.append(timeout)
            if len(seen) == 1:
                raise type("ReadTimeout", (Exception,), {})("slow")
            return R(body={"results": [], "next": None})
        b = w.Budget(10)
        rows, err, complete = w.cl_search('"Hyundai"', "2026-11-01", "t", b, get=get, sleep=waits.append)
        self.assertEqual((rows, err, complete, seen, b.slowed, b.left), ([], None, True, [40, 90], 1, 8))
        self.assertIn(30.0, waits)

    def test_second_timeout_fails_and_run_cap(self):
        def get(url, params=None, headers=None, timeout=None):
            raise type("ReadTimeout", (Exception,), {})("slow")
        b = w.Budget(30)
        errs = [w.cl_search('"X"', "2026-11-01", "t", b, get=get, sleep=lambda s: None)[1] for _ in range(4)]
        self.assertEqual(errs, ["ReadTimeout(한 번 더 90초 기다려도)"] * 3 + ["ReadTimeout"])   # 네 번째부터는 다시 안 함
        self.assertEqual((b.slowed, b.left), (3, 30 - 7))
        # HTTP 오류·JSON 아님은 다시 하지 않는다(시간 초과·연결 오류만)
        b2 = w.Budget(5)
        self.assertEqual(w.cl_search('"X"', "2026-11-01", "t", b2, get=lambda *a, **k: R(500, {}), sleep=lambda s: None)[1], "HTTP 500")
        self.assertEqual((b2.slowed, b2.left), (0, 4))

    def test_cl_call_retries_connection_error_once(self):
        n = []

        def get(url, params=None, headers=None, timeout=None):
            n.append(timeout)
            if len(n) == 1:
                raise type("ConnectionError", (Exception,), {})("reset")
            return R(body={"plain_text": "ok"})
        body, err = w.cl_call(w.CL_BASE + "/opinions/1/", "t", w.Budget(5), get=get, sleep=lambda s: None)
        self.assertEqual((body, err, n), ({"plain_text": "ok"}, None, [40, 90]))

def bk(did, name, docs, parties=(), court="deb", chapter="11", date="2026-10-22"):
    # v4 search type=r with highlight=on: nested recap_documents carry <mark> in snippet/description (12-07)
    x = case(did, name, list(parties), date=date, court=court)
    x.update({"court": "United States Bankruptcy Court, D. Delaware" if court == "deb" else court.upper(), "chapter": chapter, "recap_documents": docs})
    return x


def rd(entry, desc, snippet, date="2026-10-22"):
    return {"id": entry * 10, "entry_number": entry, "document_number": entry, "description": desc, "short_description": "",
            "entry_date_filed": date, "absolute_url": f"/docket/9/{entry}/x/", "snippet": snippet}


ATD = bk(900, "American Tire Distributors, Inc.", [rd(1, "Voluntary Petition (Chapter 11). Fee Amount $1738",
         "Official Form 204 Chapter 11 or Chapter 9 Cases: List of Creditors Who Have the 30 Largest Unsecured Claims ... "
         "14 <mark>Hankook</mark> <mark>Tire</mark> America Corp. 333 Commerce St, Nashville, TN Trade Payable $14,437,944 "
         "15 Bridgestone Americas Tire Operations Trade Payable $12,535,712")])
PERSONAL = bk(901, "John Q Public", [rd(3, "Schedules A/B, D, E/F", "Creditor: <mark>Hyundai</mark> <mark>Motor</mark> Finance PO Box 20809")],
              court="gamb", chapter="13")
FINANCE_ONLY = bk(902, "Smith Auto Sales LLC", [rd(4, "Schedules A/B, D, E/F", "Secured: <mark>Hyundai</mark> <mark>Motor</mark> Finance floor plan")],
                  court="txnb")
ADV = bk(903, "Rice (Trustee) v. Hankook Tire America Corp.", [], court="txsb", chapter="")
CREDITOR = bk(904, "In re: Sunrise Solar Installers LLC", [rd(12, "Notice of Appearance and Request for Notice filed by Hanwha Q CELLS America Inc.",
              "")], parties=["Sunrise Solar Installers LLC", "Hanwha Q CELLS America Inc."], court="njb")
CREDITOR["recap_documents"][0]["description"] = "Notice of Appearance and Request for Notice filed by <mark>Hanwha</mark> Q CELLS America Inc."
DEALER = bk(905, "Kia of Irvine LLC", [], parties=["Kia of Irvine LLC"], court="cacb")
OLD = bk(906, "Old Steel Service Center Inc.", [rd(20, "List of Creditors", "<mark>POSCO</mark> America Corporation 2440 Trade Payable $2,100,000",
         date="2026-08-30")], court="ohnb", date="2026-08-30")


def bk_pages():
    return {"자동차": {"count": 6, "next": None, "results": [ATD, PERSONAL, FINANCE_ONLY, ADV, DEALER, case(1, "Summers v. Hyundai Motor America Inc",
            ["Summers", "Hyundai Motor America Inc"], cause="15:2301 Magnuson-Moss Warranty Act")]},
            "전력": {"count": 2, "next": None, "results": [CREDITOR, OLD]}}


class Bankruptcy(unittest.TestCase):
    """12-07 미국 파산 법원: 출입처 채무자·소송·채권자 분류와, 당사자 아닌 회사 파산 사건 문서 대목의 출입처(ATD 2018 30대 무담보 채권자 유형)."""

    def test_creditor_list_quote_is_kept_verbatim_and_personal_or_finance_arm_dropped(self):
        log = []
        doc = run(pages=bk_pages(), log=log)
        self.assertTrue(all(p.get("highlight") == "on" for u, p in log if p.get("type") == "r"))
        mentions = {x["id"]: x for x in doc["bankruptcy"]}
        self.assertEqual(sorted(mentions), ["clbk:900", "clbk:906"])
        atd = mentions["clbk:900"]
        self.assertEqual((atd["beat"], atd["tier"], atd["chapter"], atd["debtor"]), (["한국타이어"], "A", "11", "American Tire Distributors, Inc."))
        quote = atd["docs"][0]["quotes"][0]["text"]
        self.assertIn("Hankook Tire America Corp. 333 Commerce St, Nashville, TN Trade Payable $14,437,944", quote)
        self.assertNotIn("<mark>", quote)
        self.assertTrue(atd["docs"][0]["kind"].startswith("파산 신청서"))
        self.assertEqual(atd["docs"][0]["url"], "https://www.courtlistener.com/docket/9/1/x/")
        self.assertFalse(atd["isNew"])                                  # 첫 실행(이전 상태 없음)
        self.assertNotIn("baseline", atd)                               # 14일 안 접수 — 새 항목
        self.assertTrue(mentions["clbk:906"].get("baseline"))           # 08-30 접수·문서 — 기준선
        self.assertEqual(doc["bankruptcyDropped"], {"개인": 1, "대목 없음": 1})

    def test_debtor_adversary_creditor_and_dealer_cases(self):
        doc = run(pages=bk_pages())
        cases = {x["id"]: x for x in doc["cases"]}
        self.assertEqual((cases["cl:903"]["category"], cases["cl:903"]["priority"], cases["cl:903"]["beat"]),
                         ("미국 파산 법원 소송(관리인·채무자 제기 — 부인권·반환 청구 등)", 1, ["한국타이어"]))   # 당사자 칸 빈 RSS 사건 — 사건명 피고 쪽
        self.assertEqual((cases["cl:904"]["category"], cases["cl:904"]["priority"]), ("미국 파산 사건 채권자·이해관계인", 2))
        self.assertEqual(cases["cl:904"]["bkDocs"][0]["kind"], "출입처 쪽 송달 요청·대리인")
        self.assertEqual((cases["cl:905"]["category"], cases["cl:905"]["priority"]), ("딜러 파산(독립 사업자 — 출입처 아님)", 3))
        c = lambda name, court="deb": w.classify({"court_id": court, "caseName": name})  # noqa: E731
        self.assertEqual(c("In re: Hankook Tire America Corp."), ("미국 파산 신청(출입처 미국 법인이 채무자)", 0))
        self.assertEqual(c("Kia Georgia, Inc."), ("미국 파산 신청(출입처 미국 법인이 채무자)", 0))
        self.assertEqual(c("In re: Hyundai Motor Finance Co. Receivables")[1], 2)   # 금융 계열은 채무자 판정 안 함
        self.assertEqual(c("In re: Hyundai Motor America Seat Belt Litigation", "cand"), ("병합·집단 소송", 1))   # 지방법원은 예전대로

    def test_later_run_marks_new_mentions_and_keeps_older_ones(self):
        prev = {"cases": [], "checks": [{"source": f"CourtListener {g}", "status": "ok"} for g, _ in w.GROUPS], "bankruptcy": []}
        first = w.run("t", now=NOW, previous=prev, get=fake(pages=bk_pages()), sleep=lambda s: None)
        bks = {x["id"]: x for x in first["bankruptcy"]}
        self.assertTrue(bks["clbk:900"]["isNew"])
        self.assertFalse(bks["clbk:906"]["isNew"])                     # 기준선은 새 항목 아님
        later = w.run("t", now=NOW + dt.timedelta(days=1), previous=first, get=fake(), sleep=lambda s: None)
        kept = {x["id"]: x for x in later["bankruptcy"]}
        self.assertEqual(sorted(kept), ["clbk:900", "clbk:906"])       # 이번 창에 안 나와도 120일까지
        self.assertFalse(kept["clbk:900"]["isNew"])
        self.assertEqual(kept["clbk:900"]["firstSeen"], bks["clbk:900"]["firstSeen"])

    def test_mentions_use_company_name_forms_not_bare_group_words(self):
        # 'Hanwha'(한화오션 미국 조선소)·'Kia of …'(딜러)는 출입처 미국 법인이 아니다 — 같은 명단의 Hanwha Q CELLS만
        docs = [rd(1, "Voluntary Petition (Chapter 11)", "6 <mark>Hanwha</mark> Philly Shipyard Inc. Trade $3,000,000 7 <mark>Kia</mark> of Irvine Trade $90,000 "
                   "8 <mark>Hanwha</mark> <mark>Q</mark> <mark>CELLS</mark> America Inc. Module supply $41,200,000")]
        got, beats = w.bk_docs(bk(920, "Sunrise Solar Installers LLC", docs))
        self.assertEqual(beats, ["한화솔루션"])
        self.assertIn("Hanwha Q CELLS America Inc. Module supply $41,200,000", got[0]["quotes"][0]["text"])
        self.assertEqual(w.classify({"court_id": "vaeb", "caseName": "Hanwha Philly Shipyard Inc."})[0], "미국 파산 사건 채권자·이해관계인")

    def test_one_backfill_run_reads_45_days_then_narrows_and_counts_highlights(self):
        prev = {"coveredThrough": "2026-10-26T07:50:00+09:00", "bankruptcy": [], "cases": [],
                "checks": [{"source": f"CourtListener {g}", "status": "ok"} for g, _ in w.GROUPS]}
        self.assertEqual(w.window_start(NOW, prev), "2026-09-12")                 # #1508 뒤 저장본: 한 번은 45일
        doc = w.run("t", now=NOW, previous=prev, get=fake(pages=bk_pages()), sleep=lambda s: None)
        self.assertEqual(doc["bankruptcyBackfill"], w.BK_BACKFILL_V)
        self.assertEqual(w.window_start(NOW + dt.timedelta(days=1), doc), "2026-10-20")   # 그 뒤로는 1주 겹쳐 읽기
        cl = {c["source"]: c for c in doc["checks"]}
        self.assertEqual((cl["CourtListener 자동차"]["marked"], cl["CourtListener 자동차"]["bankruptcyRows"]), (3, 5))
        self.assertEqual(w.window_start(NOW, {"coveredThrough": "2026-10-26T07:50:00+09:00"}), "2026-10-19")   # 예전 저장본은 예전대로

    def test_highlight_tags_and_entities_are_removed_from_case_fields(self):
        x = case(910, "<mark>Hankook</mark> Tire America Corp. v. Smith &amp; Sons <mark>Tire</mark>", ["Hankook Tire America Corp.", "Smith & Sons Tire"],
                 nos="190 Contract: Other")
        doc = run(pages={"자동차": {"count": 1, "next": None, "results": [x]}})
        got = {y["id"]: y for y in doc["cases"]}["cl:910"]
        self.assertEqual((got["caseName"], got["role"]), ("Hankook Tire America Corp. v. Smith & Sons Tire", "원고"))



INVESTEES = [
    {"id": "inv:envisics-base", "name": "Envisics", "mode": "base", "holders": [
        {"company": "현대모비스", "report": "2026 반기보고서", "raw": "ENVISICS, INC.", "stake": "15.00", "book": "96,870", "purpose": "단순투자", "since": "2019-07-04"}]},
    {"id": "inv:supernal-base", "name": "Supernal", "mode": "base", "holders": [{"company": "현대차", "raw": "Supernal, LLC", "stake": "100.00", "purpose": "경영참여"}]},
    {"id": "inv:acme-robotics-ltd", "name": "ACME ROBOTICS LTD", "mode": "exact", "holders": [{"company": "기아", "raw": "Acme Robotics Ltd", "purpose": "단순투자"}]},
    {"id": "inv:no-holder-base", "name": "Nobody", "mode": "base", "holders": []},
]


def inv_get(rows, log, **k):
    base = fake(**k)

    def get(url, params=None, headers=None, timeout=None):
        if url == w.CL_API and str((params or {}).get("q", "")).startswith("caseName:("):
            log.append(dict(params))
            return R(body={"count": len(rows), "next": None, "results": rows})
        return base(url, params=params, headers=headers, timeout=timeout)
    return get


class InvesteeBankruptcy(unittest.TestCase):
    """12-07 출자 법인 미국 파산: 출입처 정기보고서 출자 법인 본이름 = 파산 법원 채무자 본이름."""

    def test_investee_debtor_name_in_a_bankruptcy_court_is_kept_with_holders(self):
        rows = [bk(950, "Envisics, Inc., et al.", [], date="2026-10-21"),                        # 본이름 일치·파산 법원
                case(951, "Supernal LLC v. Joby Aero", ["Supernal LLC", "Joby Aero"], court="cand"),  # 지방법원 소송 — 뺌
                bk(952, "Envisionics Corp.", [], date="2026-10-21"),                              # 다른 이름 — 뺌
                bk(953, "Acme Robotics Ltd", [], court="nysb", chapter="15", date="2026-09-01")]  # 영국식 이름도 본이름으로 — 오래돼 기준선
        log = []
        doc = w.run("t", now=NOW, previous=None, get=inv_get(rows, log), sleep=lambda s: None, investees=INVESTEES)
        self.assertEqual(log[0]["q"], 'caseName:("ACME ROBOTICS" OR "Envisics" OR "Supernal")')   # 단순투자 먼저(이름순), 출자 줄 없는 법인 뺌
        self.assertEqual(log[0]["filed_after"], "2026-09-27")
        got = {x["id"]: x for x in doc["investeeBankruptcy"]}
        self.assertEqual(sorted(got), ["clinv:950", "clinv:953"])
        env = got["clinv:950"]
        self.assertEqual((env["investee"], env["debtor"], env["chapter"], env["tier"]), ("Envisics", "Envisics, Inc., et al.", "11", "A"))
        self.assertEqual(env["holders"][0]["company"], "현대모비스")
        self.assertEqual(env["holders"][0]["book"], "96,870")
        self.assertNotIn("baseline", env)
        self.assertTrue(got["clinv:953"].get("baseline"))
        chk = [c for c in doc["checks"] if c["source"].startswith("출자 법인 미국 파산")][0]
        self.assertEqual((chk["status"], chk["names"], chk["queried"]), ("ok", 3, 1))
        self.assertEqual(doc["coveredThrough"], NOW.isoformat(timespec="seconds"))   # 출자 법인 질의는 묶음 질의 범위(coveredThrough)에 안 섞인다

    def test_names_rotate_across_runs_and_old_rows_are_kept(self):
        rows = [bk(950, "In re: Envisics, Inc.", [], date="2026-10-21")]
        log = []
        with unittest.mock.patch.object(w, "INV_CHUNK", 1), unittest.mock.patch.object(w, "INV_QUERIES", 2):
            first = w.run("t", now=NOW, previous=None, get=inv_get(rows, log), sleep=lambda s: None, investees=INVESTEES)
            self.assertEqual([p["q"] for p in log], ['caseName:("ACME ROBOTICS")', 'caseName:("Envisics")'])
            self.assertEqual(first["investeeCursor"], 2)
            log.clear()
            later = w.run("t", now=NOW + dt.timedelta(days=1), previous=first, get=inv_get([], log), sleep=lambda s: None, investees=INVESTEES)
        self.assertEqual([p["q"] for p in log], ['caseName:("Supernal")', 'caseName:("ACME ROBOTICS")'])
        self.assertEqual(later["investeeCursor"], 1)
        kept = {x["id"]: x for x in later["investeeBankruptcy"]}
        self.assertEqual(list(kept), ["clinv:950"])
        self.assertFalse(kept["clinv:950"]["isNew"])
        self.assertEqual(kept["clinv:950"]["firstSeen"], first["investeeBankruptcy"][0]["firstSeen"])

    def test_no_list_means_no_query_and_a_failed_list_read_is_reported(self):
        log = []
        doc = w.run("t", now=NOW, previous=None, get=inv_get([], log), sleep=lambda s: None)
        self.assertEqual((log, doc["investeeBankruptcy"]), ([], []))
        self.assertFalse([c for c in doc["checks"] if c["source"].startswith("출자 법인 미국 파산")])
        doc = w.run("t", now=NOW, previous=None, get=inv_get([], log), sleep=lambda s: None, investee_error="출자 법인 목록 조회 실패(HTTP 500)")
        chk = [c for c in doc["checks"] if c["source"].startswith("출자 법인 미국 파산")][0]
        self.assertEqual((chk["status"], chk["error"]), ("failed", "출자 법인 목록 조회 실패(HTTP 500)"))


if __name__ == "__main__":
    unittest.main()


class LateBaseline(unittest.TestCase):
    """12-07: 45일 다시 읽기가 10-23 접수 사건(ILJIN Steel Corporation v. United States)을 12-07에 처음 읽어 '일진전기(관련)' A로 올렸다."""
    LATE_NOW = dt.datetime(2026, 12, 7, 19, 19, tzinfo=KST)

    def run_at(self, previous, results):
        def get(url, params=None, headers=None, timeout=None):
            if url.startswith(w.CL_BASE):
                if (params or {}).get("type") == "o":
                    return R(body={"count": 0, "next": None, "results": []})
                if url.startswith(f"{w.CL_BASE}/dockets/"):
                    return R(404, {"detail": "Not found."})
                g = group_of(params["q"])
                rows = results.get(g, [])
                return R(body={"count": len(rows), "next": None, "results": rows})
            if url == w.trw.FR_API:
                return R(body={"results": []})
            return R(404)
        return w.run("t", now=self.LATE_NOW, previous=previous, get=get, sleep=lambda s: None)

    def test_old_case_first_read_later_is_baseline_and_iljin_steel_is_not_iljin_electric(self):
        prev = {"cases": [dict(case(7, "Kept v. Hyundai Motor America", ["Kept", "Hyundai Motor America"], date="2026-11-30"), id="cl:7",
                               beat=["현대차"], matchedParties=["Hyundai Motor America"], priority=2, firstSeen="2026-11-30T08:00:00+09:00")],
                "checks": [{"source": f"CourtListener {g}", "status": "ok"} for g, _ in w.GROUPS]}
        old = case(41, "POSCO v. United States", ["POSCO", "United States"], date="2026-10-23", court="cit")
        fresh = case(42, "Hyundai Steel Company v. United States", ["Hyundai Steel Company", "United States"], date="2026-12-01", court="cit")
        iljin = case(43, "ILJIN Steel Corporation v. United States", ["ILJIN Steel Corporation", "United States"], date="2026-10-23", court="cit")
        doc = self.run_at(prev, {"철강": [old, fresh], "전력": [iljin]})
        cases = {x["id"]: x for x in doc["cases"]}
        self.assertEqual((cases["cl:41"].get("baseline"), cases["cl:41"]["isNew"]), (True, False))   # 10-23 접수를 12-07에 처음 — 기준선
        self.assertEqual((cases["cl:42"].get("baseline"), cases["cl:42"]["isNew"]), (None, True))    # 14일 안 접수 — 새 항목
        self.assertNotIn("cl:43", cases)                                                             # 일진제강 ≠ 일진전기
        self.assertIn("cl:7", cases)

    def test_stored_lemon_law_case_is_folded_12_13(self):
        # 창 밖으로 남겨 둔 사건(11-18 Liu v. Kia America — 190 계약)도 근거가 매그너슨-모스 보증법이면 소비자 소송으로 접는다
        stored = dict(case(45, "Liu v. Kia America, Inc.", ["Liu", "Kia America, Inc."], date="2026-11-18", court="vawd"),
                      id="cl:45", beat=["기아"], matchedParties=["Kia America, Inc."], category="계약", priority=1,
                      suitNature="190 Contract: Other", cause="15:2301 Magnuson-Moss Warranty Act", firstSeen="2026-11-19T07:50:00+09:00")
        prev = {"cases": [stored], "checks": [{"source": f"CourtListener {g}", "status": "ok"} for g, _ in w.GROUPS]}
        cases = {x["id"]: x for x in self.run_at(prev, {})["cases"]}
        self.assertEqual((cases["cl:45"]["category"], cases["cl:45"]["priority"]), ("소비자·제조물책임", 3))

    def test_stored_cases_are_rechecked_against_current_party_rules(self):
        stored_iljin = dict(case(43, "ILJIN Steel Corporation v. United States", ["ILJIN Steel Corporation", "United States"], date="2026-10-23", court="cit"),
                            id="cl:43", beat=["일진전기(관련)"], matchedParties=["ILJIN Steel Corporation"], priority=1, firstSeen="2026-12-07T19:19:00+09:00")
        stored_late = dict(case(44, "POSCO v. United States", ["POSCO", "United States"], date="2026-10-23", court="cit"),
                           id="cl:44", beat=["포스코"], matchedParties=["POSCO"], priority=1, firstSeen="2026-12-07T19:19:00+09:00")
        prev = {"cases": [stored_iljin, stored_late], "checks": [{"source": f"CourtListener {g}", "status": "ok"} for g, _ in w.GROUPS]}
        doc = self.run_at(prev, {})
        cases = {x["id"]: x for x in doc["cases"]}
        self.assertNotIn("cl:43", cases)                                     # 지금 규칙으로는 출입처 사건이 아님 — 뺀다
        self.assertEqual(doc["casesRuleDropped"], 1)
        self.assertTrue(cases["cl:44"]["baseline"])                          # 처음 본 때가 접수보다 14일 넘게 늦음
        self.assertFalse(cases["cl:44"]["isNew"])
        self.assertTrue(re.search(dict(w.PARTIES)["일진전기(관련)"], "Iljin Electric Co., Ltd.", re.I))


class TrackedCasesInRun(unittest.TestCase):
    """12-18: 진행 중인 주요 소송(tracked_cases.py)은 같은 실행·같은 호출 예산으로 — 구역 tracked, 점검 줄 '주요 사건 추적 …'."""

    def test_run_adds_tracked_section_and_checks(self):
        base = fake()
        cfg = [{"id": "mdl", "label": "도난 소송(MDL)", "beat": ["현대차", "기아"], "source": "courtlistener", "docket": 111,
                "url": "https://example.test/d/111", "checkTerms": ["도난", "소송"]},
               {"id": "sc", "label": "도난 소송 상고", "beat": ["현대차", "기아"], "source": "scotus", "case": "26-661",
                "url": "https://example.test/sc", "checkTerms": ["대법원", "도난"]}]

        def get(url, params=None, headers=None, timeout=None):
            if url == f"{w.CL_BASE}/docket-entries/":
                return R(body={"results": [{"id": 7, "entry_number": 2090, "date_filed": "2026-12-15",
                                            "description": "ORDER GRANTING Preliminary Approval of Settlement"}]})
            if url.endswith("/26-661.json"):
                return R(body={"ProceedingsandOrder": [{"Date": "Dec 16 2026", "Text": "DISTRIBUTED for Conference of 1/8/2027."}]})
            return base(url, params=params, headers=headers, timeout=timeout)
        now = dt.datetime(2026, 12, 18, 22, 0, tzinfo=KST)
        doc = w.run("t", now=now, get=get, sleep=lambda s: None, tracked_cfg=cfg)
        checks = {c["source"]: c for c in doc["checks"] if c["source"].startswith("주요 사건 추적")}
        self.assertEqual({k: v["status"] for k, v in checks.items()}, {"주요 사건 추적 mdl": "ok", "주요 사건 추적 sc": "ok"})
        mdl, sc = doc["tracked"]["cases"]
        self.assertEqual([(e["tier"], e["isNew"]) for e in mdl["entries"]], [("A", True)])
        self.assertEqual(sc["conference"], "2027-01-08")
        # 설정 없이 돈 실행(시험·예전 호출)은 지난 구역을 그대로 싣는다
        again = w.run("t", now=now, previous=doc, get=fake(), sleep=lambda s: None)
        self.assertEqual(again["tracked"]["cases"][0]["entries"][0]["key"], "cle:7")
