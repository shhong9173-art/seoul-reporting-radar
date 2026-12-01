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
    def __init__(self, payload, code=200, text=""):
        self.payload, self.status_code, self.text = payload, code, text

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


def xrow(name, decision, criterion, day, href=""):
    a = f'<a href="{href}"><span>{name}</span></a>' if href else name
    return (f'<tr> <td style="text-align: left">{a}</td> <td style="text-align: left">&nbsp;</td> <td style="text-align: left">Conduct-based&nbsp;</td>'
            f' <td style="text-align: left"><span>{criterion}</span></td> <td style="text-align: left">{decision}</td> <td style="text-align: left">{day}</td> </tr>')


def xpage(rows, filler=60):
    head = ('<p>The list was last updated on 11 August 2026.&nbsp; In this update…</p><table> <thead> <tr> <th>&nbsp;Company</th> <th>&nbsp;</th> <th>Category</th>'
            ' <th>Criterion</th> <th>Decision</th> <th>Publishing date</th> </tr></thead><tbody>')
    pad = [xrow(f"Foreign Filler {i} Plc", "Exclusion", "Production of tobacco", "19.01.2010") for i in range(filler)]
    return head + "".join(rows + pad) + "</tbody></table>"


XDAY = lambda d: (NOW + dt.timedelta(days=d)).strftime("%d.%m.%Y")  # noqa: E731
XPAGE = xpage([xrow("POSCO Holdings Inc", "Exclusion", "Severe environmental damage", "17.08.2015",
                    "/en/news-and-insights/the-press/press-releases/2015/decision-on-exclusion-of-companies-from-the-government-pension-fund-global/"),
               xrow("Korea Electric Power Corp", "Exclusion", "Production of coal or coal-based energy", "07.03.2017")])


def routes(meetings=None, fail=(), votes=None, page=None):
    meetings = meetings or {
        "010130": [{"meetingId": 9001, "meetingDate": "2026-09-09 00:00:00", "meetingType": "Special"},
                   {"meetingId": 9002, "meetingDate": "2026-12-05 00:00:00", "meetingType": "Special"}],
        "005380": [{"meetingId": 8001, "meetingDate": "2026-03-26 00:00:00", "meetingType": "Annual"}],
        "298040": [{"meetingId": 7001, "meetingDate": "2026-11-25 00:00:00", "meetingType": "Annual"}]}
    votes = votes or {"9001": KZ_SPECIAL, "9002": KZ_SPECIAL[:2], "8001": HM_ANNUAL, "7001": HY_ANNUAL}
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append(url)
        if url == w.EXCLUSION_URL:
            assert "x-api-key" not in headers                     # API 키를 누리집에 보내지 않는다
            if "exclusion" in fail:
                return R(None, 503, "")
            return R(None, 200, XPAGE if page is None else page)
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

    def test_read_order_soon_first(self):
        # 예산이 모자라면 코앞 주총 → 지난 10일 → 먼 주총 → 처음 보는 지난 주총 순으로 읽는다
        ms = {"010130": [{"meetingId": 1, "meetingDate": "2027-01-20 00:00:00", "meetingType": "Special"},   # +50일
                         {"meetingId": 2, "meetingDate": "2026-12-04 00:00:00", "meetingType": "Special"},   # +3일
                         {"meetingId": 3, "meetingDate": "2026-11-29 00:00:00", "meetingType": "Special"},   # -2일
                         {"meetingId": 4, "meetingDate": "2026-05-15 00:00:00", "meetingType": "Annual"}]}  # 처음 보는 지난 주총
        get, calls = routes(meetings=ms, votes={"1": HM_ANNUAL, "2": HM_ANNUAL, "3": HM_ANNUAL, "4": HM_ANNUAL})
        old = w.MEETING_BUDGET
        try:
            w.MEETING_BUDGET = 3
            doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None, config={"companies": {"고려아연": "010130"}})
        finally:
            w.MEETING_BUDGET = old
        self.assertEqual([u.rsplit("/", 1)[-1] for u in calls if "/meeting/" in u], ["2", "3", "1"])
        self.assertEqual(doc["checks"][0]["pending"], 1)

    def test_backlog_after_first_run_is_not_new(self):
        # 첫 실행 예산 밖이던 지난 주총을 다음 실행에서 읽어도 새 항목이 아니다(12-01 16:38 실행: 2026-03 정기주총 2건이 올라옴)
        ms = {"010130": [{"meetingId": 11, "meetingDate": "2026-11-28 00:00:00", "meetingType": "Special"},
                         {"meetingId": 12, "meetingDate": "2026-03-19 00:00:00", "meetingType": "Annual"}]}
        votes = {"11": KZ_SPECIAL[:2], "12": KZ_SPECIAL[:3]}
        get, _ = routes(meetings=ms, votes=votes)
        old = w.MEETING_BUDGET
        try:
            w.MEETING_BUDGET = 1
            doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None, config={"companies": {"고려아연": "010130"}})
            self.assertEqual(doc["checks"][0]["pending"], 1)
            w.MEETING_BUDGET = 2                                                              # 다음 실행에서 남은 지난 주총까지 읽음
            doc2 = w.run(NOW + dt.timedelta(days=1), doc, key="k", get=get, sleep=lambda s: None, config={"companies": {"고려아연": "010130"}})
        finally:
            w.MEETING_BUDGET = old
        self.assertIn("12", [str(m["id"]) for m in doc2["meetings"]])                      # 읽어서 저장은 한다
        self.assertFalse([e for e in doc2["events"] if e["id"].startswith("nbim:12:")])      # 항목은 아님
        # 수정 전 실행이 이미 올린 지난 주총 항목은 C(지난 기록)로 내린다(지우지 않음)
        bad = {"id": "nbim:2044888:9:2:0", "tier": "B", "kind": "NBIM 의결권", "company": "효성중공업", "date": "2026-03-19",
               "detectedAt": "2026-12-01T16:38:00+09:00", "text": "노르웨이 국부펀드(NBIM) 의결권 — 효성중공업(관련 기업) 정기주총 2026-03-19"}
        fresh = {"id": "nbim:2125275:1:1:0", "tier": "A", "kind": "NBIM 의결권", "company": "현대위아", "date": "2026-11-27",
                 "detectedAt": "2026-12-01T16:06:00+09:00", "text": "현대위아"}
        doc3 = w.run(NOW + dt.timedelta(days=2), dict(doc2, events=doc2["events"] + [bad, fresh]), key="k", get=get, sleep=lambda s: None,
                     config={"companies": {"고려아연": "010130"}})
        got = {e["id"]: e for e in doc3["events"]}
        self.assertEqual((got[bad["id"]]["tier"], got[bad["id"]]["kind"]), ("C", "NBIM 의결권(지난 기록)"))
        self.assertIn("새 변화 아님", got[bad["id"]]["text"])
        self.assertEqual(got[fresh["id"]]["tier"], "A")

    def test_exclusion_list(self):
        cfg = dict(CFG, english={"고려아연": ["Korea Zinc Co., Ltd."], "포스코홀딩스": ["POSCO Holdings Inc."]})
        page1 = xpage([xrow("POSCO Holdings Inc", "Exclusion", "Severe environmental damage", "17.08.2015", "/en/x/"),
                       xrow("Korea Zinc Co Ltd", "Observation", "Severe environmental damage", XDAY(-3)),
                       xrow("Korea Line Corp", "Exclusion", "Severe environmental damage", "01.01.2020")])
        get, _ = routes(page=page1)
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None, config=cfg)
        x = doc["checks"][1]
        self.assertEqual((x["source"], x["status"], x["rows"], x["updated"]), ("NBIM 투자 제외 목록", "ok", 63, "11 August 2026"))
        self.assertEqual(sorted(b["beat"] for b in x["beatListed"]), ["고려아연", "포스코홀딩스"])
        self.assertEqual(doc["exclusions"][0]["url"], "https://www.nbim.no/en/x/")
        xs = [e for e in doc["events"] if e["id"].startswith("nbimx:")]
        # 첫 실행은 기준선 — 지난 14일 안 공개분(고려아연 관찰)만 올린다. 2015 포스코·2020 대한해운은 안 올림
        self.assertEqual([(e["company"], e["tier"], e["kind"]) for e in xs], [("고려아연", "A", "NBIM 투자 관찰")])
        self.assertIn("기준 「Severe environmental damage」", xs[0]["text"])
        # 다음 실행: 포스코 빠짐(A), 고려아연 관찰 → 제외(A 바뀜), 한화솔루션 새로(출입처 설정에 영문 이름 없음 — 한국 이름 B), 외국 회사 새로(항목 없음)
        page2 = xpage([xrow("Korea Zinc Co Ltd", "Exclusion", "Severe environmental damage", XDAY(0)),
                       xrow("Korea Line Corp", "Exclusion", "Severe environmental damage", "01.01.2020"),
                       xrow("Hanwha Solutions Corp", "Exclusion", "Serious violations of individuals' rights in situations of war or conflict", XDAY(0)),
                       xrow("Acme Mining Plc", "Exclusion", "Severe environmental damage", XDAY(0))])
        get2, _ = routes(page=page2)
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, key="k", get=get2, sleep=lambda s: None, config=cfg)
        new = [e for e in doc2["events"] if e["id"].startswith("nbimx:") and e["detectedAt"] == doc2["generatedAt"]]
        got = sorted((e["company"], e["tier"], e["kind"]) for e in new)
        self.assertEqual(got, [("Hanwha Solutions Corp", "B", "NBIM 투자 제외 새로"), ("고려아연", "A", "NBIM 투자 제외·관찰 바뀜"),
                               ("포스코홀딩스", "A", "NBIM 투자 제외 목록에서 빠짐")])
        kz = next(e for e in new if e["company"] == "고려아연")
        self.assertIn("앞서 Observation(Severe environmental damage", kz["text"])
        self.assertIn("재편입일 수도, 상장폐지·합병·이름 변경일 수도", next(e for e in new if e["company"] == "포스코홀딩스")["text"])
        # 같은 표로 한 번 더 — 새 항목 없음
        doc3 = w.run(NOW + dt.timedelta(days=2), doc2, key="k", get=get2, sleep=lambda s: None, config=cfg)
        self.assertFalse([e for e in doc3["events"] if e["id"].startswith("nbimx:") and e["detectedAt"] == doc3["generatedAt"]])
        # 누리집 실패: 미확인, 앞 표 유지, 비교 안 함, 의결권은 그대로라 상태 partial
        get4, _ = routes(page=page1, fail=("exclusion",))
        doc4 = w.run(NOW + dt.timedelta(days=3), doc3, key="k", get=get4, sleep=lambda s: None, config=cfg)
        self.assertEqual((doc4["status"], doc4["checks"][1]["status"]), ("partial", "failed"))
        self.assertIn("HTTP 503", doc4["checks"][1]["error"])
        self.assertEqual(len(doc4["exclusions"]), len(doc3["exclusions"]))
        self.assertFalse([e for e in doc4["events"] if e["id"].startswith("nbimx:") and e["detectedAt"] == doc4["generatedAt"]])
        # 모양이 바뀐 표(줄이 너무 적음)는 실패로
        get5, _ = routes(page="<table><tr><td>x</td></tr></table>")
        doc5 = w.run(NOW + dt.timedelta(days=4), doc3, key="k", get=get5, sleep=lambda s: None, config=cfg)
        self.assertIn("모양 바뀜", doc5["checks"][1]["error"])


if __name__ == "__main__":
    unittest.main()
