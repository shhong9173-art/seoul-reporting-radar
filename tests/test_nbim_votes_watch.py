import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import nbim_votes_watch as w  # noqa: E402

KST = w.KST
NOW = dt.datetime(2026, 12, 1, 18, 40, tzinfo=KST)
CFG = {"companies": {"고려아연": "010130", "현대차": "005380", "동국제강": "460860"}, "related": {"효성중공업": "298040"}}


class R:
    def __init__(self, payload, code=200):
        self.payload, self.status_code = payload, code

    def json(self):
        return self.payload


def vote(no, text, mgmt, ins, proponent="Management", why=None):
    return {"proposalNumber": no, "proposalSequence": no, "proposalText": text, "proponent": proponent, "managementRec": mgmt,
            "voteInstruction": ins, "voterRationale": why, "itemOnAgendaId": 1, "meetingId": 1}


# 12-01 탐침 꼴(칸 이름 그대로, 값은 가상)
KZ_SPECIAL = [vote("1", "Elect Director A", "For", "Against", why="Board independence concerns"),
              vote("2", "Elect Director B", "For", "Against"), vote("3", "Amend Articles", "For", "Against"),
              vote("4", "Approve Treasury Share Cancellation", "For", "For"),
              vote("5", "Shareholder Proposal: Cumulative Voting", "None", "For", proponent="Shareholder")]
HM_ANNUAL = [vote("1", "Approve Financial Statements", "For", "For"), vote("2", "Elect Inside Director", "For", "For")]
HY_ANNUAL = [vote("1", "Elect Outside Director", "For", "Abstain")]


def routes(meetings=None, fail=(), votes=None):
    meetings = meetings or {
        "010130": [{"meetingId": 9001, "meetingDate": "2026-09-09 00:00:00", "meetingType": "Special"},
                   {"meetingId": 9002, "meetingDate": "2026-12-05 00:00:00", "meetingType": "Special"}],
        "005380": [{"meetingId": 8001, "meetingDate": "2026-03-26 00:00:00", "meetingType": "Annual"}],
        "298040": [{"meetingId": 7001, "meetingDate": "2026-11-25 00:00:00", "meetingType": "Annual"}]}
    votes = votes or {"9001": KZ_SPECIAL, "9002": KZ_SPECIAL[:2], "8001": HM_ANNUAL, "7001": HY_ANNUAL}
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append(url)
        assert headers["x-api-key"] == "k"
        path = url.replace(w.BASE, "")
        if any(f in path for f in fail):
            return R({}, 502)
        if path.startswith("/v1/query/ticker/"):
            code = path.rsplit("/", 1)[-1]
            if code not in meetings:
                return R({"companies": "", "message": "Not found", "status": "ok"})
            return R({"companies": [{"id": int(code), "name": f"Co {code}", "country": "South Korea", "Ticker": code, "isin": "KR", "meetings": meetings[code]}],
                      "message": None, "status": "ok"})
        if path.startswith("/v1/query/meeting/"):
            mid = path.rsplit("/", 1)[-1]
            return R({"meeting": {"companyName": "Korea Zinc Co., Ltd.", "meetingDate": "x", "meetingType": "x", "meetingVotes": votes.get(mid, [])},
                      "message": None, "status": "ok"})
        return R({}, 404)
    return get, calls


class Rules(unittest.TestCase):
    def test_contrary(self):
        self.assertEqual(w.contrary(vote("1", "x", "For", "Against")), "against")
        self.assertEqual(w.contrary(vote("1", "x", "Against", "For", proponent="Shareholder")), "against")
        self.assertEqual(w.contrary(vote("1", "x", "For", "Abstain")), "soft")
        self.assertIsNone(w.contrary(vote("1", "x", "For", "For")))
        self.assertIsNone(w.contrary(vote("1", "x", "None", "For")))       # 회사 권고 없음(주주 제안 일부)


class Run(unittest.TestCase):
    def test_first_run_surfaces_only_upcoming_or_recent_then_new_meetings(self):
        get, calls = routes()
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None, config=CFG)
        c = doc["checks"][0]
        self.assertEqual((doc["status"], c["companies"], c["found"], c["notInNbim"]), ("ok", 4, 3, ["동국제강"]))   # 기록 없음은 실패 아님
        ev = {e["id"].split(":")[1]: e for e in doc["events"]}
        # 첫 실행: 9-09 임시주총(84일 전)·3-26 정기주총은 기준선, 12-05(앞으로)·11-25(관련 기업, 6일 전)는 올린다
        self.assertEqual(set(ev), {"9002", "7001"})
        up = ev["9002"]
        self.assertEqual((up["tier"], up["ahead"], up["company"]), ("A", True, "고려아연"))
        self.assertIn("회의일 전 공개된 투표 의사(표결 결과 아님)", up["text"])
        self.assertIn("「1 Elect Director A」(회사 안건, 회사 For → NBIM Against; 사유 「Board independence concerns」)", up["text"])
        self.assertEqual(ev["7001"]["tier"], "B")                                    # 관련 기업 기권
        kz = {m["id"]: m for m in doc["meetings"]}["9001"]
        self.assertEqual((kz["items"], kz["against"], kz["soft"], kz["tier"]), (5, 3, 0, "A"))   # 주주 제안(권고 None)은 다름으로 안 센다
        # 다음 실행: 새 주총은 기준선과 상관없이 올리고, 지난 주총은 다시 읽지 않는다
        meetings = {"010130": [{"meetingId": 9001, "meetingDate": "2026-09-09 00:00:00", "meetingType": "Special"},
                               {"meetingId": 9002, "meetingDate": "2026-12-05 00:00:00", "meetingType": "Special"}],
                    "005380": [{"meetingId": 8001, "meetingDate": "2026-03-26 00:00:00", "meetingType": "Annual"},
                               {"meetingId": 8002, "meetingDate": "2026-12-18 00:00:00", "meetingType": "Special"}]}
        get2, calls2 = routes(meetings=meetings, votes={"9001": KZ_SPECIAL, "9002": KZ_SPECIAL[:3], "8001": HM_ANNUAL, "8002": HM_ANNUAL})
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, key="k", get=get2, sleep=lambda s: None, config=CFG)
        new = [e for e in doc2["events"] if e["detectedAt"] == doc2["generatedAt"]]
        self.assertEqual(sorted(e["id"].split(":")[1] for e in new), ["8002", "9002"])
        hm = next(e for e in new if e["id"].startswith("nbim:8002"))
        self.assertEqual(hm["tier"], "C")
        self.assertIn("안건 2건 모두 회사 권고대로", hm["text"])
        kz2 = next(e for e in new if e["id"].startswith("nbim:9002"))
        self.assertEqual(kz2["kind"], "NBIM 의결권 바뀜")                              # 회의일 앞 투표 의사가 늘어남(반대 2 → 3)
        self.assertIn("앞서 본 기록과 달라짐", kz2["text"])
        self.assertFalse([u for u in calls2 if u.endswith("/meeting/9001") or u.endswith("/meeting/8001")])

    def test_failures_and_unset(self):
        get, _ = routes(fail=("/v1/query/ticker/",))
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None, config=CFG)
        self.assertEqual(doc["status"], "failed")
        self.assertIn("HTTP 502", doc["checks"][0]["error"])
        get, _ = routes(fail=("/v1/query/meeting/9002",))
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None, config=CFG)
        self.assertEqual(doc["status"], "partial")
        self.assertIn("고려아연 주총 HTTP 502", doc["checks"][0]["error"])

    def test_rationale_list_shape_and_old_records(self):
        # 12-01 첫 실행: voterRationale이 [{'publicRationaleOutgoing': '…'}] 꼴 목록으로 왔다 — 글만 남긴다
        why = [{"publicRationaleOutgoing": "Mergers, acquisitions and other corporate transactions should maximise\u202fshareholder returns."}]
        votes = {"9001": [vote("1", "Approve Split-Off Agreement", "For", "Against", why=why)], "9002": [], "8001": HM_ANNUAL}
        get, _ = routes(votes=votes)
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None, config=CFG)
        rec = next(m for m in doc["meetings"] if str(m["id"]) == "9001")
        self.assertEqual(rec["contrary"][0]["why"], "Mergers, acquisitions and other corporate transactions should maximise shareholder returns.")
        # 앞선 실행이 str(목록)으로 저장한 사유(잘린 것)와 항목 글도 고친다
        old = {"schema": w.SCHEMA, "baselineAt": "2026-12-01T16:06:00+09:00",
               "meetings": [{"id": "6001", "date": "2026-09-09", "items": 1, "against": 1, "soft": 0, "sig": "1:1:0",
                             "contrary": [{"no": "1", "why": str(why)[:60]}]}],
               "events": [{"id": "nbim:6001:1:1:0", "text": "… 사유 「[{'publicRationaleOutgoing': 'Mergers, acq」 …"}]}
        doc2 = w.run(NOW, old, key="k", get=get, sleep=lambda s: None, config=CFG)
        rec2 = next(m for m in doc2["meetings"] if str(m["id"]) == "6001")
        self.assertEqual(rec2["contrary"][0]["why"], "Mergers, acquisitions and othe")
        self.assertNotIn("publicRationale", next(e for e in doc2["events"] if e["id"] == "nbim:6001:1:1:0")["text"])
        self.assertEqual(w.rationale(None), "")
        self.assertEqual(w.rationale("Board independence concerns"), "Board independence concerns")


if __name__ == "__main__":
    unittest.main()
