"""영국 TRA 공개기록 수집(scripts/tra_file_watch.py) — 11-13 탐침에서 본 실제 꼴로."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import tra_file_watch as t  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 13, 7, 40, tzinfo=KST)
H = '<span class="govuk-visually-hidden--mobile">{}</span>'


def td(label, value):
    return f'<td class="govuk-table__cell" style="width: 175px;"> {H.format(label)} {value} </td>'


def case_row(cid, case, commodity, country, initiated, updated=None, closed=None):
    last = td("Updated ", f"<span>{updated}</span> 12 Nov 2026") + td("Action ", f'<a href="{t.BASE}//case/{cid.lower()}/registration-of-interest">Register interest</a>') if updated else td("Closed ", closed)
    return ("<tr>" + td("No. ", f'<a href="{t.BASE}/case/{cid.lower()}">{cid}</a>') + td("Case ", case) + td("Commodity ", commodity) + td("Country ", country)
            + td("Type ", "Dumping Investigation") + td("Initiated ", f"<span>{initiated}</span> 04 Aug 2026") + last + "</tr>")


LIST = "<table>" + case_row("AD0092", "Suspension Polyvinyl Chloride from China, Mexico, and South Korea", "Suspension polyvinylchloride (S-PVC)", "China / Korea (the Republic of) / Mexico", "2026-08-04", "2026-11-12") \
    + case_row("AD0071", "Hot-rolled steel plate from South Korea", "Hot-rolled steel plate", "Korea (the Republic of)", "2025-06-06", "2026-08-12") \
    + case_row("NE0095", "Certain Excavators from China", "Excavators", "China", "2026-01-10", "2026-10-01") \
    + case_row("TD0034", "Steel Ropes and Cables", "Steel Ropes and Cables", "China / Morocco / Korea (the Republic of)", "2023-03-30", closed="28 Mar 2025") + "</table>"


def sub_row(cid, sid, title, party, ptype, published, files=1):
    return ("<tr>" + td("Submission: ", f'<a class="govuk-link" href = "{t.BASE}/case/{cid.lower()}/submission/{sid}">{title}</a>') + td("Party: ", party)
            + td("Type: ", ptype) + td("Published: ", published) + td("No. of files: ", str(files)) + "</tr>")


ROWS92 = [
    sub_row("AD0092", "s-0000012417-j7d0", "General", "LG Chem, Ltd.", "Exporter", "<span>2026-09-10</span> 10 Sep 2026", 8),
    sub_row("AD0092", "s-0000012360-j7s6", "Pre-Sampling Questionnaire", "LG Chem, Ltd.", "Exporter", "<span>2026-09-10</span> 10 Sep 2026"),
    sub_row("AD0092", "s-0000012235-r0t7", "Pre-Sampling Questionnaire", "Government of Korea, MOTIR(Ministry of Trade, Industry and Resources)", "Foreign government", "<span>2026-09-10</span> 10 Sep 2026"),
    sub_row("AD0092", "s-0000012374-j8y2", "Pre-Sampling Questionnaire", "Tianjin Bohua Chemical Development Co.,Ltd", "Exporter", "<span>2026-09-10</span> 10 Sep 2026"),
    sub_row("AD0092", "1172", "Questionnaire extensions", "Trade Remedies Authority", "TRA", "<span>2026-10-26</span> 26 Oct 2026"),
    sub_row("AD0092", "1239", "Supplementary submission (S/K PMS)", "Trade Remedies Authority", "TRA", "09 Nov 2026"),
    sub_row("AD0092", "1244", "Note to the public file &#8211; proposed representative third country", "Trade Remedies Authority", "TRA", "12 Nov 2026"),
]
CASE92 = "<h1>AD0092</h1><table><tr><th>Submission</th><th>Party</th></tr>" + "".join(ROWS92) + "</table>"
CASE71 = "<table>" + sub_row("AD0071", "s-0000001704-m2y9", "General", "STEMCOR DISTRIBUTION LIMITED", "Importer", "<span>2025-07-01</span> 01 Jul 2025") \
    + sub_row("AD0071", "s-0000001800-a1b2", "General", "POSCO", "Exporter", "<span>2025-07-03</span> 03 Jul 2025") + "</table>"
SUB1244 = f'<a href="{t.BASE}/case/ad0092">AD0092</a> <a href="https://afd-x.a02.azurefd.net/content/CD-01890_Note_third_country.pdf">CD-01890_Note_third_country.pdf</a> (120 KB)'
PDF_TEXT = ("NOTE TO THE PUBLIC FILE. " * 3 + "The TRA is considering whether a particular market situation exists in South Korea. "
            "If so, the normal value for LG Chem, Ltd. and Hanwha Solutions Corporation may be constructed using costs from a representative third country. "
            "The TRA proposes Mexico as the representative third country and invites comments by 22 November 2026. " + "Filler sentence about procedure and timetable for the case team. " * 6)


class Resp:
    def __init__(self, text="", status=200, content=b""):
        self.text, self.status_code, self.content, self.encoding = text, status, content, None


def getter(pages, log=None):
    def get(url, headers=None, timeout=None):
        if log is not None:
            log.append(url)
        v = pages.get(url)
        if v is None:
            return Resp("nf", 404)
        return Resp(content=v) if isinstance(v, bytes) else Resp(v)
    return get


class TraFile(unittest.TestCase):
    def setUp(self):
        self._pdf = t.pdf_text
        t.pdf_text = lambda data, limit=t.PDF_PAGES: (3, PDF_TEXT)

    def tearDown(self):
        t.pdf_text = self._pdf

    def pages(self, case92=CASE92):
        return {t.BASE + "/": LIST, t.BASE + "/case/ad0092": case92, t.BASE + "/case/ad0071": CASE71,
                t.BASE + "/case/ad0092/submission/1244": SUB1244, "https://afd-x.a02.azurefd.net/content/CD-01890_Note_third_country.pdf": b"%PDF-1.7 fake"}

    def test_parsers_read_the_real_shapes(self):
        cases = t.parse_cases(LIST)
        self.assertEqual([(c["id"], c["active"], c["initiated"], c["updated"]) for c in cases],
                         [("AD0092", True, "2026-08-04", "2026-11-12"), ("AD0071", True, "2025-06-06", "2026-08-12"), ("NE0095", True, "2026-01-10", "2026-10-01"), ("TD0034", False, "2023-03-30", "")])
        self.assertEqual(cases[0]["url"], t.BASE + "/case/ad0092")       # 'Register interest'의 겹슬래시 주소가 아니라 사건 주소
        rows = t.parse_case_page(CASE92, "AD0092")
        self.assertEqual(len(rows), 7)
        self.assertEqual((rows[0]["sid"], rows[0]["title"], rows[0]["party"], rows[0]["ptype"], rows[0]["published"], rows[0]["files"]),
                         ("s-0000012417-j7d0", "General", "LG Chem, Ltd.", "Exporter", "2026-09-10", 8))
        self.assertEqual((rows[5]["published"], rows[6]["published"]), ("2026-11-09", "2026-11-12"))   # '09 Nov 2026' 꼴
        self.assertEqual(rows[6]["title"], "Note to the public file – proposed representative third country")
        self.assertEqual(t.parse_submission(SUB1244), [{"name": "CD-01890_Note_third_country.pdf", "url": "https://afd-x.a02.azurefd.net/content/CD-01890_Note_third_country.pdf"}])

    def test_tiers_from_party_and_title(self):
        got = {r["sid"]: t.classify(r)[:2] for r in t.parse_case_page(CASE92, "AD0092")}
        self.assertEqual(got["s-0000012417-j7d0"], ("A", "출입처가 낸 문서"))                       # LG화학이 낸 일반 제출(즉시 종결 요청 등)
        self.assertEqual(got["s-0000012360-j7s6"], ("B", "출입처가 낸 절차 문서(질문서 답변·등록)"))
        self.assertEqual(got["s-0000012235-r0t7"], ("B", "한국 정부가 낸 절차 문서(질문서 답변·등록)"))
        self.assertEqual(got["s-0000012374-j8y2"], ("C", "다른 당사자 문서"))                        # 중국 수출자
        self.assertEqual(got["1172"], ("C", "조사기관의 일상 문서"))                                 # 기한 연장
        self.assertEqual(got["1239"], ("A", "조사기관의 판단·쟁점 문서"))                             # 11-10 기자 단독의 근거 문서
        self.assertEqual(got["1244"], ("A", "조사기관의 판단·쟁점 문서"))                             # 대표 제3국 메모
        self.assertEqual(t.classify({"party": "Korea Iron and Steel Association(KOSA)", "title": "General"})[:2], ("A", "한국 업계 단체가 낸 문서"))
        self.assertEqual(t.classify({"party": "Trade Remedies Authority", "title": "Final sampling notice"})[0], "B")   # '최종 표본'은 판정이 아니다
        # 11-20 실제 제목: 질문서 기한 연장 메모 — 제목의 PMS 때문에 A·즉시 알림이 갔다
        tra = lambda title: t.classify({"party": "Trade Remedies Authority", "title": title})[:2]  # noqa: E731
        self.assertEqual(tra("Note to public file - PMS (SK) Questionnaire response extension"), ("C", "조사기관의 일상 문서"))
        self.assertEqual(tra("Note to public file - deficiency notice PMS questionnaire"), ("C", "조사기관의 일상 문서"))
        self.assertEqual(tra("Extension of the deadline for the Statement of Essential Facts")[0], "A")   # 판정 일정은 그대로
        self.assertEqual(tra("Supplementary submission (S/K PMS)")[0], "A")
        # 출입처가 낸 기한 연장 요청은 기존대로 B(절차 문서)
        self.assertEqual(t.classify({"party": "LG Chem, Ltd.", "title": "Request for extension"})[0], "B")

    def test_stored_docs_and_events_are_lowered_by_the_current_title_rule(self):
        # 11-22 운영: 11-20 저장분 'Note to public file - PMS (SK) Questionnaire response extension'(규칙 고친 11-21 전)이 아직 A
        doc = {"id": "tra:AD0092:1282", "case": "AD0092", "sid": "1282", "party": "Trade Remedies Authority", "tier": "A", "why": "조사기관의 판단·쟁점 문서",
               "title": "Note to public file - PMS (SK) Questionnaire response extension", "published": "2026-11-20"}
        keep = {"id": "tra:AD0092:1239", "case": "AD0092", "sid": "1239", "party": "Trade Remedies Authority", "tier": "A", "why": "조사기관의 판단·쟁점 문서",
                "title": "Note to public file - Particular Market Situation", "published": "2026-11-05"}
        events = [{"id": "trafile:AD0092:1282", "pageId": "trafile", "tier": "A", "why": "조사기관의 판단·쟁점 문서"},
                  {"id": "trafile:AD0092:1239", "pageId": "trafile", "tier": "A", "why": "조사기관의 판단·쟁점 문서"}]
        tra = {"docs": [doc, keep]}
        t.retier_stored(events, tra)
        t.retier_stored(events, tra)
        self.assertEqual((doc["tier"], doc["tierWas"], doc["why"]), ("C", "A", "조사기관의 일상 문서"))
        self.assertEqual([e["tier"] for e in events], ["C", "A"])
        self.assertEqual(events[0]["tierWas"], "A")
        self.assertNotIn("tierWas", keep)

    def test_first_run_is_baseline_and_only_recent_docs_are_announced(self):
        log = []
        sec, events, check = t.collect(None, NOW, get=getter(self.pages(), log), sleep=lambda s: None)
        self.assertEqual(check["status"], "ok")
        self.assertEqual([c["id"] for c in sec["cases"]], ["AD0092", "AD0071"])               # 한국이 든 진행 조사만(종료·다른 나라 제외)
        self.assertEqual(sec["cases"][0]["beatParties"], ["LG화학"])
        self.assertTrue(sec["cases"][0]["govParty"])
        self.assertEqual(sec["cases"][1]["beatParties"], ["포스코"])
        self.assertEqual(len(sec["docs"]), 7)                                                  # 200일 넘은 문서(AD0071의 2025년 줄)는 화면에 안 남긴다 — 본 적은 기억한다
        self.assertEqual(len(sec["seen"]["AD0071"]), 2)
        # 최근 사흘(11-10 이후)에 올라온 것만 새 문서: 11-12 대표 제3국 메모 하나. 11-09 PMS 제출은 기준선
        self.assertEqual([e["id"] for e in events], ["trafile:AD0092:1244"])
        e = events[0]
        self.assertEqual((e["tier"], e["companies"], e["pageId"], e["country"]), ("A", ["한화솔루션", "LG화학"], "trafile", "영국"))
        self.assertIn("Trade Remedies Authority 제출 「Note to the public file – proposed representative third country」(게시 2026-11-12) · 파일 1개: CD-01890_Note_third_country.pdf", e["text"])
        self.assertIn("본문 대목 「The TRA is considering whether a particular market situation exists in South Korea.」 / 「If so, the normal value for LG Chem, Ltd. and Hanwha Solutions Corporation may be constructed", e["text"])
        self.assertEqual(sum(1 for u in log if "/submission/" in u), 1)                       # 기준선 문서의 제출 페이지는 열지 않는다
        self.assertEqual(check["pdfsRead"], 1)

    def test_next_run_announces_new_rows_and_upgrades_on_beat_mentions(self):
        sec, _, _ = t.collect(None, NOW, get=getter(self.pages()), sleep=lambda s: None)
        new_rows = sub_row("AD0092", "s-0000013000-z9z9", "General", "INOVYN ChlorVinyls Limited", "Applicant", "<span>2026-11-13</span> 13 Nov 2026") \
            + sub_row("AD0092", "s-0000013001-q1q1", "General", "Hanwha Solutions Corporation", "Exporter", "<span>2026-11-13</span> 13 Nov 2026") \
            + sub_row("AD0092", "s-0000013002-c3c3", "Questionnaire", "Wanhua Chemical (Fujian) Co., Ltd.", "Exporter", "<span>2026-11-13</span> 13 Nov 2026")
        pages = self.pages(CASE92.replace("</table>", new_rows + "</table>"))
        pages[t.BASE + "/case/ad0092/submission/s-0000013000-z9z9"] = '<a href="https://afd-x.a02.azurefd.net/content/INOVYN_comments.pdf">f</a>'
        pages["https://afd-x.a02.azurefd.net/content/INOVYN_comments.pdf"] = b"%PDF-1.7 fake"
        pages[t.BASE + "/case/ad0092/submission/s-0000013001-q1q1"] = '<a href="https://afd-x.a02.azurefd.net/content/HSC%20response.pdf">f</a>'
        pages["https://afd-x.a02.azurefd.net/content/HSC%20response.pdf"] = b"not a pdf"
        later = NOW + dt.timedelta(days=1)
        sec2, events, check = t.collect(sec, later, get=getter(pages), sleep=lambda s: None)
        by = {e["id"].rsplit(":", 1)[-1]: e for e in events}
        self.assertEqual(sorted(by), ["s-0000013000-z9z9", "s-0000013001-q1q1"])              # 중국 수출자 질문서(C)는 화면에만
        self.assertEqual((by["s-0000013000-z9z9"]["tier"], by["s-0000013000-z9z9"]["why"]), ("B", "다른 당사자 문서에 출입처 이름"))
        self.assertEqual((by["s-0000013001-q1q1"]["tier"], by["s-0000013001-q1q1"]["why"]), ("A", "출입처가 낸 문서"))
        self.assertIn("본문 못 읽음(HSC response.pdf: HTTP 200)", by["s-0000013001-q1q1"]["text"])   # PDF가 아니면 못 읽었다고 적는다
        self.assertEqual(check["newDocs"], 3)
        self.assertEqual(len(sec2["docs"]), 10)
        # 같은 문서를 다시 알리지 않는다
        _, again, _ = t.collect(sec2, later + dt.timedelta(days=1), get=getter(pages), sleep=lambda s: None)
        self.assertEqual(again, [])

    def test_list_failure_keeps_last_state_and_is_not_zero(self):
        sec, _, _ = t.collect(None, NOW, get=getter(self.pages()), sleep=lambda s: None)
        kept, events, check = t.collect(sec, NOW + dt.timedelta(days=1), get=getter({}), sleep=lambda s: None)
        self.assertEqual((check["status"], events), ("failed", []))
        self.assertTrue(kept["stale"])
        self.assertEqual(len(kept["docs"]), 7)
        # 사건 하나만 안 열리면 그 사건은 지난 상태 그대로, 나머지는 읽는다
        pages = self.pages()
        del pages[t.BASE + "/case/ad0071"]
        sec3, _, check3 = t.collect(sec, NOW + dt.timedelta(days=1), get=getter(pages), sleep=lambda s: None)
        self.assertEqual(check3["status"], "partial")
        self.assertTrue(next(c for c in sec3["cases"] if c["id"] == "AD0071")["stale"])

    def test_budget_leaves_pending_for_the_next_run(self):
        sec, _, _ = t.collect(None, NOW, get=getter(self.pages()), sleep=lambda s: None)
        many = "".join(sub_row("AD0092", f"s-00000140{i:02d}-aaaa", "General", "POSCO", "Exporter", "<span>2026-11-13</span> 13 Nov 2026") for i in range(t.PAGE_BUDGET + 3))
        pages = self.pages(CASE92.replace("</table>", many + "</table>"))
        sec2, events, check = t.collect(sec, NOW + dt.timedelta(days=1), get=getter(pages), sleep=lambda s: None)
        self.assertEqual(check["pagesRead"], t.PAGE_BUDGET)
        self.assertEqual(sum(1 for d in sec2["docs"] if d.get("detail") == "pending"), 3)
        self.assertEqual(len(events), t.PAGE_BUDGET + 3)                                       # 알림은 한다(파일 목록은 다음 실행)



# 탐침 27(11-21): AD0092 개시 문서 묶음의 CD-01395 'External Timeline (S-PVC)' 본문(pypdf로 뽑은 글자 그대로)
TL_TEXT = ("Note to the file AD0092: Dumping investigation into Suspension Polyvinyl Chloride (S-PVC) originating in China, Mexico and South Korea External "
           "timeline This is an indicative timetable for interested parties and contributors and is in no way legally binding. We may need, at times, to "
           "deviate from the suggested timeline below if the specific circumstances of the case so demand. Milestone Date Case Initiation 04 August 2026 "
           "Deadline to register an interest 21 August 2026 Issue of Questionnaires* September 2026 Business survey* open for responses September 2026 "
           "Deadline for return of Questionnaires* October 2026 Business survey* deadline October 2026 Verification October – December 2026 Provisional "
           "Determination (if required) November – December 2026 Publication of Statement of Essential Facts April 2027 Final Recommendation June 2027 * UK "
           "producers, exporters and importers should complete a questionnaire, upstream and downstream businesses, should complete a survey")


class ThirdCountry(unittest.TestCase):
    """12-07: 다른 나라산 조사(영국 도금강판 — 인도·대만·튀르키예·베트남)에 출입처 해외 법인이 당사자로 등록하면 그 사건 문서도 본다."""
    LIST3 = LIST.replace("</table>", "") + case_row("AD0099", "Coated steel products from India, Taiwan, Turkey and Vietnam", "Coated steel products",
                                                    "India / Taiwan / Türkiye / Viet Nam", "2026-12-02", "2026-12-06") \
        + case_row("AD0098", "Aluminium extrusions from China", "Aluminium extrusions", "China", "2026-10-01", "2026-12-01") + "</table>"
    CASE99 = "<table>" + sub_row("AD0099", "s-9901", "Registration of interest", "POSCO Maharashtra Steel Private Limited", "Exporter",
                                 "<span>2026-11-12</span> 12 Nov 2026") \
        + sub_row("AD0099", "s-9900", "Initiation documents", "Trade Remedies Authority", "TRA", "<span>2026-10-02</span> 02 Oct 2026") + "</table>"
    CASE98 = "<table>" + sub_row("AD0098", "s-9801", "General", "Some Aluminium Co", "Exporter", "<span>2026-11-12</span> 12 Nov 2026") + "</table>"

    def setUp(self):
        self._pdf = t.pdf_text
        t.pdf_text = lambda data, limit=t.PDF_PAGES: (3, PDF_TEXT)

    def tearDown(self):
        t.pdf_text = self._pdf

    def test_third_country_case_with_a_beat_overseas_unit_is_watched_12_07(self):
        pages = {t.BASE + "/": self.LIST3, t.BASE + "/case/ad0092": CASE92, t.BASE + "/case/ad0071": CASE71, t.BASE + "/case/ad0099": self.CASE99,
                 t.BASE + "/case/ad0098": self.CASE98, t.BASE + "/case/ad0092/submission/1244": SUB1244,
                 "https://afd-x.a02.azurefd.net/content/CD-01890_Note_third_country.pdf": b"%PDF-1.7 fake"}
        log = []
        sec, events, check = t.collect(None, NOW, get=getter(pages, log), sleep=lambda s: None)
        byid = {c["id"]: c for c in sec["cases"]}
        self.assertEqual(list(byid), ["AD0092", "AD0071", "AD0099"])               # 알루미늄(출입처 당사자 없음)은 지켜보지 않는다
        self.assertEqual((byid["AD0099"].get("third"), byid["AD0099"]["beatParties"]), (True, ["포스코"]))
        self.assertEqual(sec["third"]["watch"], ["AD0099"])
        self.assertEqual(set(sec["third"]["checked"]), {"AD0098", "AD0099"})
        self.assertEqual(log.count(t.BASE + "/case/ad0099"), 1)                      # 사건 페이지는 한 번만 받는다
        ev = [e for e in events if e["caseId"] == "AD0099"]
        self.assertEqual([(e["tier"], e["third"], e["caseCountry"], e["companies"]) for e in ev], [("B", True, "India / Taiwan / Türkiye / Viet Nam", ["포스코"])])   # 등록은 정해진 절차 문서(B)
        self.assertNotIn("third", [e for e in events if e["caseId"] == "AD0092"][0])   # 한국산 사건 문서는 그대로
        # 다음 실행: 지켜보는 곳을 먼저 다시 본다
        log2 = []
        sec2, _, _ = t.collect(sec, NOW + dt.timedelta(hours=6), get=getter(pages, log2), sleep=lambda s: None)
        self.assertEqual(sec2["third"]["watch"], ["AD0099"])
        self.assertEqual([u for u in log2 if u.endswith(("/case/ad0099", "/case/ad0098"))][0], t.BASE + "/case/ad0099")

class Timeline(unittest.TestCase):
    def test_parse_real_timeline(self):
        got = t.parse_timeline(TL_TEXT)
        self.assertEqual([(x["label"], x["from"], x["to"], x["exact"]) for x in got], [
            ("Case Initiation", "2026-08-04", "2026-08-04", True), ("Deadline to register an interest", "2026-08-21", "2026-08-21", True),
            ("Issue of Questionnaires", "2026-09-01", "2026-09-30", False), ("Business survey open for responses", "2026-09-01", "2026-09-30", False),
            ("Deadline for return of Questionnaires", "2026-10-01", "2026-10-31", False), ("Business survey deadline", "2026-10-01", "2026-10-31", False),
            ("Verification", "2026-10-01", "2026-12-31", False), ("Provisional Determination (if required)", "2026-11-01", "2026-12-31", False),
            ("Publication of Statement of Essential Facts", "2027-04-01", "2027-04-30", False), ("Final Recommendation", "2027-06-01", "2027-06-30", False)])

    def test_collect_reads_latest_timeline_once(self):
        init = sub_row("AD0092", "1048", "Initiation documents", "Trade Remedies Authority", "Trade Remedies Authority", "<span>2026-08-05</span> 05 Aug 2026", 3)
        case = CASE92.replace("</table>", init + "</table>")
        sub = (f'<a href="https://afd-x.a02.azurefd.net/content/CD-01395_External%20Timeline%20%28S-PVC%29.pdf">CD-01395_External Timeline (S-PVC).pdf</a> '
               f'<a href="https://afd-x.a02.azurefd.net/content/CD-01382_Notice%20of%20Initiation.pdf">CD-01382_Notice of Initiation (S-PVC).pdf</a>')
        pages = {t.BASE + "/": LIST, t.BASE + "/case/ad0092": case, t.BASE + "/case/ad0071": CASE71, t.BASE + "/case/ad0092/submission/1048": sub,
                 "https://afd-x.a02.azurefd.net/content/CD-01395_External%20Timeline%20%28S-PVC%29.pdf": b"%PDF-1.7 timeline"}
        old = t.pdf_text
        t.pdf_text = lambda data, limit=t.PDF_PAGES: (1, TL_TEXT if b"timeline" in data else PDF_TEXT)
        try:
            log = []
            sec, _, _ = t.collect(None, NOW, get=getter(pages, log), sleep=lambda s: None)
            tl = next(c for c in sec["cases"] if c["id"] == "AD0092")["timeline"]
            self.assertEqual((tl["sid"], tl["file"], len(tl["items"]), tl["items"][-1]["label"]), ("1048", "CD-01395_External Timeline (S-PVC).pdf", 10, "Final Recommendation"))
            self.assertIn("https://afd-x.a02.azurefd.net/content/CD-01395_External%20Timeline%20%28S-PVC%29.pdf", log)
            # 다음 실행: 같은 예정표는 다시 안 읽는다. 바뀐 예정표('External timeline 2')가 올라오면 그것을 읽는다
            log2 = []
            sec2, _, _ = t.collect(sec, NOW + dt.timedelta(hours=10), get=getter(pages, log2), sleep=lambda s: None)
            self.assertNotIn(t.BASE + "/case/ad0092/submission/1048", log2)
            self.assertEqual(next(c for c in sec2["cases"] if c["id"] == "AD0092")["timeline"]["sid"], "1048")
            tl2 = sub_row("AD0092", "1301", "Note to file: External timeline 2", "Trade Remedies Authority", "Trade Remedies Authority", "21 Nov 2026")
            pages2 = {**pages, t.BASE + "/case/ad0092": case.replace("</table>", tl2 + "</table>"),
                      t.BASE + "/case/ad0092/submission/1301": '<a href="https://afd-x.a02.azurefd.net/content/CD-02000_External_timeline_2.pdf">CD-02000_External timeline 2.pdf</a>',
                      "https://afd-x.a02.azurefd.net/content/CD-02000_External_timeline_2.pdf": b"%PDF-1.7 timeline 2"}
            t.pdf_text = lambda data, limit=t.PDF_PAGES: (1, TL_TEXT.replace("April 2027", "May 2027") if b"timeline" in data else PDF_TEXT)
            sec3, _, _ = t.collect(sec2, NOW + dt.timedelta(days=8), get=getter(pages2), sleep=lambda s: None)
            tl3 = next(c for c in sec3["cases"] if c["id"] == "AD0092")["timeline"]
            self.assertEqual((tl3["sid"], [x["from"] for x in tl3["items"] if "Essential" in x["label"]]), ("1301", ["2027-05-01"]))
        finally:
            t.pdf_text = old


if __name__ == "__main__":
    unittest.main()
