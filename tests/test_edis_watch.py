"""USITC EDIS 감시: 10-31 탐침의 실제 XML 모양(results/documents/document, 값 이중 이스케이프)·문서 종류 이름 그대로의 가짜 응답으로
분류(한국산 청원 A, 출입처 서면 B, 지켜보는 337 결정 B, 질문서·출석 통지·상대방 서면·OUII 서면 C, 네덜란드 OCI 아님),
첫 실행 기준선, 다음 실행의 새 문서만 이벤트, 337 제소장 표지의 출입처 이름(A)·지켜보기 추가, 본문 발췌(요청 문장 먼저, 목차 건너뜀),
토큰 미설정·만료·거부·3일 안 만료, 목록 실패는 미확인, 쪽 상한 공백 표시."""
import base64
import datetime as dt
import json
import sys
import unittest
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import edis_watch as w  # noqa: E402
import trade_remedy_watch as trw  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 2, 7, 40, tzinfo=KST)
NOSLEEP = lambda s: None  # noqa: E731
INV337 = "Certain TOPCon Solar Cells, Modules, Panels, Components Thereof, and Products Containing Same"


def jwt(exp):
    part = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")  # noqa: E731
    return f"{part({'alg': 'HS256'})}.{part({'sub': 'x', 'exp': int(exp.timestamp())})}.sig"


TOKEN = jwt(NOW + dt.timedelta(days=12))


def doc(i, dtype, received, *, title="", inv="337-1494", itype="Sec 337", ititle=INV337, phase="Violation", status="Active",
        firm="Sidley Austin LLP", by="", sec="Public"):
    vals = {"id": str(i), "documentType": dtype, "documentTitle": title or dtype, "securityLevel": sec, "investigationNumber": inv,
            "investigationPhase": phase, "investigationStatus": status, "investigationTitle": ititle, "investigationType": itype,
            "firmOrganization": firm, "filedBy": "A. Lawyer", "onBehalfOf": by, "documentDate": received[:10] + " 00:00:00",
            "officialReceivedDate": received, "actionJacketControlNumber": "", "memorandumControlNumber": "",
            "attachmentListUri": f"https://edis.usitc.gov/data/attachment/{i}", "modifiedDate": received}
    # EDIS는 값을 두 번 이스케이프해 보낸다(탐침: XML 해석 뒤에도 &amp;)
    return "<document>" + "".join(f"<{k}>{escape(escape(v))}</{k}>" for k, v in vals.items()) + "</document>"


def listing(docs):
    return "<results><documents>" + "".join(docs) + "</documents></results>"


HANWHA = "Hanwha Solutions Corporation; Hanwha Q CELLS USA, Inc.; Hanwha Q CELLS America Inc. & others"


def pdf(lines_per_page):
    """pypdf가 읽을 수 있는 최소 PDF(쪽마다 글줄)."""
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", None, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in lines_per_page:
        stream = "BT /F1 9 Tf 20 760 Td 11 TL " + " ".join(f"({x.replace('(', '').replace(')', '')}) '" for x in lines) + " ET"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objs)} 0 R /Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(len(objs))
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>"
    body, offs = "%PDF-1.4\n", []
    for n, o in enumerate(objs, 1):
        offs.append(len(body.encode("latin-1")))
        body += f"{n} 0 obj\n{o}\nendobj\n"
    x = len(body.encode("latin-1"))
    body += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offs)
    body += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n"
    return body.encode("latin-1")


PETITION_PDF = pdf([
    ["UNITED STATES INTERNATIONAL TRADE COMMISSION", "Washington, D.C.", "TABLE OF CONTENTS ........................ 1"],
    ["Respondents Hanwha Solutions Corporation and Hanwha Q CELLS USA, Inc. join this petition.",
     "Respondents respectfully request that the Commission review the ID and terminate the investigation with prejudice.",
     "The Commission should not permit Complainant to refile the same claims."],
])
COMPLAINT_PDF = pdf([
    ["COMPLAINT UNDER SECTION 337 OF THE TARIFF ACT OF 1930", "Proposed Respondents:", "Hyundai Mobis Co., Ltd., Seoul, Republic of Korea"],
    ["Complainant requests that the Commission issue a limited exclusion order against the Proposed Respondents."],
    ["Background of the technology."], ["Infringement chart."],
])


class R:
    def __init__(self, code=200, text="", content=b""):
        self.status_code, self.text, self.content = code, text, content


def fake(pages, by_inv=None, *, attach=None, files=None, calls=None, list_code=200):
    """pages: [[doc xml...], ...] 전체 목록 쪽. by_inv: 조사번호 → [doc xml]. attach: 문서 id → 첨부 XML. files: 다운로드 URL → (코드, 바이트)."""
    def get(url, params=None, headers=None, timeout=None):
        if calls is not None:
            calls.append((url, dict(params or {}), "Authorization" in (headers or {})))
        if url.endswith("/document") and params and params.get("investigationNumber"):
            return R(text=listing((by_inv or {}).get(params["investigationNumber"], [])))
        if url.endswith("/document"):
            if list_code != 200:
                return R(list_code, "error")
            p = int(params["pageNumber"])
            return R(text=listing(pages[p - 1] if p <= len(pages) else []))
        if "/attachment/" in url:
            i = url.rsplit("/", 1)[1]
            return R(text=(attach or {}).get(i, "<results><attachments></attachments></results>"))
        code, data = (files or {}).get(url, (404, b""))
        if code == 200 and not (headers or {}).get("Authorization"):
            return R(401, "", b"")
        if code == 200 and "xml" in (headers or {}).get("Accept", ""):
            return R(406, "", b"")  # 탐침 29: 다운로드에 Accept: application/xml이면 406
        return R(code, "", data)
    return get


def att(i, size=400000):
    return (f"<results><attachments><attachment><id>9{i}</id><documentId>{i}</documentId><title>x.pdf</title><fileSize>{size}</fileSize>"
            f"<pageCount>2</pageCount><downloadUri>https://edis.usitc.gov/data/download/{i}/9{i}</downloadUri></attachment></attachments></results>")


def dl(i):
    return f"https://edis.usitc.gov/data/download/{i}/9{i}"


class Parse(unittest.TestCase):
    def test_double_escaped_values_and_namespace(self):
        xml = listing([doc(898408, "Petition", "2026/10/21 16:30:00", by=HANWHA)]).replace("<results>", '<results xmlns="urn:x">')
        d = w.parse_docs(xml)[0]
        self.assertEqual(d["onBehalfOf"], HANWHA)
        self.assertEqual(d["officialReceivedDate"], "2026/10/21 16:30:00")

    def test_token_expiry(self):
        self.assertEqual(w.token_expiry(TOKEN), (NOW + dt.timedelta(days=12)).astimezone(dt.timezone.utc))
        self.assertIsNone(w.token_expiry("not-a-jwt"))


class Classify(unittest.TestCase):
    def c(self, x, watched=("337-1494",)):
        return w.classify(w.parse_docs(listing([x]))[0], dict.fromkeys(watched, "seed"))

    def test_korea_petition_is_a(self):
        t, why, _ = self.c(doc(1, "Petition", "2026/10/30 10:00:00", inv="731-TA-1800", itype="Import Injury", phase="Prelim",
                               ititle="Certain Cold-Rolled Steel Flat Products from Korea", firm="Wiley Rein LLP", by="Steel Dynamics"))
        self.assertEqual(t, "A")

    def test_beat_party_petition_is_b(self):
        t, why, who = self.c(doc(898408, "Petition", "2026/10/21 16:30:00", title="Respondents' Petition for Review", by=HANWHA))
        self.assertEqual((t, who), ("B", ["한화솔루션"]))

    def test_commission_notice_in_watched_case_is_b(self):
        t, why, _ = self.c(doc(899140, "Notice", "2026/10/29 09:00:00", firm="USITC", title="Commission Determination to Extend the Due Date for Determining Whether to Review an Initial Determination"))
        self.assertEqual(t, "B")

    def test_routine_and_other_side_are_c(self):
        for x in (doc(2, "Questionnaire - Foreign Producer", "2026/10/30 10:00:00", inv="731-TA-1800", itype="Import Injury",
                      ititle="Certain Cold-Rolled Steel Flat Products from Korea", firm="USITC", by="POSCO", sec="Confidential"),
                  doc(3, "Notice of Appearance", "2026/10/30 10:00:00", by="Hyundai Steel Company"),
                  doc(4, "Motion Response/Reply", "2026/10/30 10:00:00", firm="Alston & Bird", by="First Solar, Inc."),
                  doc(5, "Motion Response/Reply", "2026/10/30 10:00:00", firm="USITC", title="OUII response")):
            self.assertEqual(self.c(x)[0], "C", x)

    def test_procedural_alj_orders_are_c_but_termination_order_and_commission_order_b(self):
        self.assertEqual(self.c(doc(20, "Order", "2026/10/30 10:00:00", firm="USITC", title="Order No. 41: Granting Motion for Leave to File Reply"))[0], "C")
        self.assertEqual(self.c(doc(21, "Order", "2026/10/30 10:00:00", firm="USITC", title="Order No. 42: Initial Determination Terminating Respondent"))[0], "B")
        self.assertEqual(self.c(doc(22, "Order, Commission", "2026/10/30 10:00:00", firm="USITC", title="Commission Order"))[0], "B")
        self.assertEqual(self.c(doc(23, "ID/RD - Other Than Final on Violation", "2026/10/30 10:00:00", firm="USITC"))[0], "B")

    def test_procedural_notice_and_staff_filings_are_c(self):
        # 운영 10-31 첫 실행: 판사 '대리 자문관 교체 안내'·OUII 'Notice of Prior Art'가 B였다
        self.assertEqual(self.c(doc(24, "Notice", "2026/09/11 08:59:00", firm="USITC", title="Notice to the Parties regarding Substitute Attorney Advisor"))[0], "C")
        self.assertEqual(self.c(doc(25, "Notice of Prior Art", "2026/08/07 13:27:00", firm="USITC", title="Commission Investigative Staff's Notice of Prior Art"))[0], "C")
        self.assertEqual(self.c(doc(26, "Notice", "2026/10/29 16:14:00", firm="USITC",
                                    title="Commission Determination to Extend the Due Date for Determining Whether to Review an Initial Determination"))[0], "B")

    def test_party_hits_name_the_beat_entities_in_a_long_joint_list(self):
        ob = ("Canadian Solar Inc., Canadian Solar (USA) Inc., JinkoSolar Holding Co., Ltd., Hanwha Solutions Corporation, "
              "Hanwha Q CELLS USA, Inc., Trina Solar Co., Ltd.")
        self.assertEqual(w.party_hits(ob), ["Hanwha Solutions Corporation", "Hanwha Q CELLS USA, Inc."])

    def test_korea_title_vii_schedule_notice_is_c_but_views_b(self):
        base = dict(inv="731-TA-1800", itype="Import Injury", ititle="Certain Cold-Rolled Steel Flat Products from Korea", firm="USITC")
        self.assertEqual(self.c(doc(6, "Notice", "2026/10/30 10:00:00", **base))[0], "C")
        self.assertEqual(self.c(doc(7, "Opinion, Commission", "2026/10/30 10:00:00", **base))[0], "B")

    def test_dutch_oci_is_not_oci(self):
        x = doc(8, "Brief - Post-Hearing/Conference", "2026/10/30 10:00:00", inv="731-TA-1600", itype="Import Injury", phase="Final",
                ititle="Urea Ammonium Nitrate Solutions from Russia and Trinidad", by="OCI N.V.; OCI Nitrogen B.V.")
        self.assertIsNone(self.c(x)[0])
        self.assertEqual(trw.BEAT_NAMES[[n for n, _ in trw.BEAT_NAMES].index("OCI")][0], "OCI")
        self.assertTrue(w.companies_in("OCI Company Ltd. and OCI Holdings"))


class Snippets(unittest.TestCase):
    def test_all_caps_caption_is_skipped(self):
        text = ("In the Matter of CERTAIN TOPCON SOLAR CELLS, MODULES, PANELS INVESTIGATION NO. 337-TA-1494 RESPONDENTS PETITION TO TERMINATE THE "
                "INVESTIGATION PUBLIC VERSION. Respondents seek review of Order No. 47, which rejected the request to terminate with prejudice.")
        self.assertEqual(w.snippets(text, []), ["Respondents seek review of Order No. 47, which rejected the request to terminate with prejudice."])

    def test_request_sentences_first_and_toc_skipped(self):
        text = ("TABLE OF CONTENTS ........................ 1. Respondents Hanwha Solutions Corporation join this petition in full. "
                "Respondents respectfully request that the Commission review the ID. The ALJ erred in law here and there. "
                "The Commission should not permit Complainant to refile the same claims.")
        s = w.snippets(text, ["한화솔루션"])
        self.assertEqual(len(s), 3)
        self.assertTrue(s[0].startswith("Respondents Hanwha"))
        self.assertFalse(any("....." in x for x in s))

    def test_determination_outcome_clause_is_kept(self):
        # 11-29 운영: 701-525 용접 강관 일몰재심 판정(EDIS 901574) 첫 문장이 'determines, pursu …'에서 잘려 결론이 안 보였다
        s = w.snippets(WELDED_TEXT, [])
        self.assertTrue(s[0].startswith("… the United States International Trade Commission (“Commission”) determines … that revocation of the countervailing duty order"))
        self.assertIn("would be likely to lead to continuation or recurrence of material injury to an industry in the United States within a reasonably foreseeable time.", s[0])
        self.assertNotIn("BACKGROUND", s[0])
        self.assertLess(len(s[0]), 460)
        # 한국 조사 판정 공고는 한국산 결과도 읽는다(관보 고시와 같은 규칙) — 의견서·한국 조사 아닌 문서는 안 읽는다
        rec = {"why": "한국 조사 위원회 판정", "documentTitle": "Determinations",
               "investigationTitle": "Welded Line Pipe from South Korea and Turkey; Inv. No. 701-TA-525 and 731-TA-1260-1261 (Review 2)"}
        o = w.outcome_of(rec, WELDED_TEXT)
        self.assertEqual((o["phase"], o["korea"]), ("일몰 재심", "긍정"))
        self.assertTrue(o["quote"].startswith("Commission (``Commission'') determines, pursuant to section 751(c)"))
        self.assertEqual(w.outcome_of(rec, WELDED_TEXT.replace("“", '"').replace("”", '"'))["korea"], "긍정")
        self.assertIsNone(w.outcome_of({**rec, "documentTitle": "Opinion"}, WELDED_TEXT))
        self.assertIsNone(w.outcome_of({**rec, "why": "관련 일상 문서"}, WELDED_TEXT))
        self.assertEqual(w.clip("x" * 300), "x" * 280 + " …")   # 결론 절이 없으면 예전처럼 280자


WELDED_TEXT = ("Investigation Nos. 701-TA-525 and 731-TA-1260-1261 (Second Review) Welded Line Pipe from South Korea and Turkey DETERMINATIONS "
               "On the basis of the record1 developed in the subject five-year reviews, the United States International Trade Commission (“Commission”) determines, "
               "pursuant to section 751(c) of the Tariff Act of 1930 (19 U.S.C. 1675(c)), that revocation of the countervailing duty order on welded line pipe from "
               "Turkey and antidumping duty orders on welded line pipe from South Korea and Turkey would be likely to lead to continuation or recurrence of "
               "material injury to an industry in the United States within a reasonably foreseeable time.2 BACKGROUND The Commission instituted these reviews on "
               "July 1, 2025 (90 F.R. 28000) and determined on October 6, 2025 that it would conduct full reviews. "
               "It completed and filed its determinations in these reviews on November 23, 2026.")


def first_run(**k):
    pages = [[doc(898800, "Response", "2026/10/31 06:00:00", firm="Alston & Bird", by="First Solar, Inc."),
              doc(10, "PO Subscription", "2026/10/30 12:00:00", inv="337-1500", firm="X LLP")],
             [doc(11, "Notice", "2026/10/29 09:00:00", inv="701-TA-700", itype="Import Injury", firm="USITC", ititle="Steel Nails from Vietnam")]]
    by_inv = {"337-1494": [doc(899140, "Notice", "2026/10/29 09:00:00", firm="USITC", title="Commission Determination to Extend the Due Date for Determining Whether to Review an Initial Determination"),
                           doc(898408, "Petition", "2026/10/21 16:30:00", title="Respondents' Petition for Review", by=HANWHA),
                           doc(898800, "Response", "2026/10/31 06:00:00", firm="Alston & Bird", by="First Solar, Inc.")]}
    calls = []
    get = fake(pages, by_inv, attach={"898408": att(898408), "899140": att(899140)},
               files={dl(898408): (200, PETITION_PDF), dl(899140): (200, pdf([["The Commission has determined to extend the date."]]))}, calls=calls)
    return w.collect(None, NOW, get=get, token=k.get("token", TOKEN), sleep=NOSLEEP), calls


REVIEW_TEXT = ("International Trade Commission has determined to review an initial determination (Order No. 47) terminating the investigation. "
               "Order No. 45 at 2 (Sept. 4, 2026), unreviewed by Comm'n Notice (Oct. 6, 2026). On September 17, 2026, Complainant filed a motion. "
               "The parties are requested to file written submissions on the issues under review no later than close of business on December 4, 2026. "
               "Reply submissions must be filed on or before December 11, 2026. The target date remains unchanged.")


class Schedule(unittest.TestCase):
    def test_deadlines_after_receipt_with_anchor_only(self):
        got = w.schedule_from(REVIEW_TEXT, "2026/11/20 14:05:00")
        self.assertEqual([x["date"] for x in got], ["2026-12-04", "2026-12-11"])
        self.assertIn("written submissions", got[0]["quote"])
        self.assertEqual(w.schedule_from("The Commission decided on October 6, 2026 to extend.", "2026/11/20"), [])   # 지난 날짜
        self.assertEqual(w.schedule_from("A hearing was held. The weather on December 25, 2026 will be cold.", "2026/11/20"), [])   # 기한 낱말 없음

    def test_stored_watched_decision_is_reread_once_for_deadlines(self):
        (ed, _, _), _ = first_run()
        later = NOW + dt.timedelta(days=19)
        for x in ed["docs"]:
            x.pop("schedV", None)          # 기한 규칙 전에 읽어 둔 문서
        review = doc(901438, "Notice", "2026/11/20 14:05:00", firm="USITC",
                     title="Commission Decision to Review an Initial Determination Terminating the Investigation in its Entirety")
        get = fake([[review]], {"337-1494": [review]}, attach={"901438": att(901438), "899140": att(899140)},
                   files={dl(901438): (200, pdf([[REVIEW_TEXT]])), dl(899140): (200, pdf([["The Commission has determined to extend the due date until November 23, 2026."]]))})
        ed2, events, check = w.collect(ed, later, get=get, token=jwt(later + dt.timedelta(days=7)), sleep=NOSLEEP)
        by = {x["id"]: x for x in ed2["docs"]}
        self.assertEqual([x["date"] for x in by["901438"]["schedule"]], ["2026-12-04", "2026-12-11"])
        self.assertEqual(by["899140"]["schedule"], [{"date": "2026-11-23", "quote": "The Commission has determined to extend the due date until November 23, 2026."}])
        self.assertEqual(by["899140"]["schedV"], w.SCHED_V)
        self.assertNotIn("schedV", by["898408"])   # 당사자 서면은 다시 읽지 않는다

    def test_stored_decision_is_reread_once_when_excerpt_rule_changes(self):
        (ed, _, _), _ = first_run()
        later = NOW + dt.timedelta(days=19)
        old = next(x for x in ed["docs"] if x["id"] == "899140")
        old.pop("snipV")
        old["snippets"] = ["the Commission determines, pursu …"]   # 발췌 규칙 전에 읽어 둔 결정 문서
        get = fake([[]], {}, attach={"899140": att(899140)}, files={dl(899140): (200, pdf([[WELDED_TEXT.replace("“", '"').replace("”", '"')]]))})
        ed2, events, _ = w.collect(ed, later, get=get, token=jwt(later + dt.timedelta(days=7)), sleep=NOSLEEP)
        by = {x["id"]: x for x in ed2["docs"]}
        self.assertIn("would be likely to lead to continuation or recurrence of material injury", by["899140"]["snippets"][0])
        self.assertEqual(by["899140"]["snipV"], w.SNIP_V)
        self.assertEqual(events, [])   # 다시 읽기는 알림을 새로 만들지 않는다

    def test_new_korea_determination_notice_carries_outcome_on_event(self):
        (ed, _, _), _ = first_run()
        later = NOW + dt.timedelta(days=19)
        notice = doc(901574, "Notice", "2026/11/23 12:31:00", inv="701-525", itype="Import Injury", firm="USITC", title="Determinations",
                     ititle="Welded Line Pipe from South Korea and Turkey; Inv. No. 701-TA-525 and 731-TA-1260-1261 (Review 2)")
        get = fake([[notice]], {}, attach={"901574": att(901574)},
                   files={dl(901574): (200, pdf([[WELDED_TEXT.replace("“", '"').replace("”", '"')]]))})
        ed2, events, _ = w.collect(ed, later, get=get, token=jwt(later + dt.timedelta(days=7)), sleep=NOSLEEP)
        rec = next(x for x in ed2["docs"] if x["id"] == "901574")
        self.assertEqual((rec["tier"], rec["why"], rec["itcOutcome"]["korea"]), ("B", "한국 조사 위원회 판정", "긍정"))
        ev = next(e for e in events if e["id"] == "edis:901574")
        self.assertEqual((ev["itcOutcome"]["phase"], ev["itcOutcome"]["korea"]), ("일몰 재심", "긍정"))


    def test_federal_register_copy_of_a_determination_is_c_12_01(self):
        # 12-01 운영: 701-525 판정 공고(11-23, 901574) 뒤 관보 게재본(11-30, 901988)이 다시 B로 — 앞선 공고가 있으면 C, 본문도 다시 안 읽는다
        (ed, _, _), _ = first_run()
        later = NOW + dt.timedelta(days=19)
        title = "Welded Line Pipe from South Korea and Turkey; Inv. No. 701-TA-525 and 731-TA-1260-1261 (Review 2)"
        notice = doc(901574, "Notice", "2026/11/23 12:31:00", inv="701-525", itype="Import Injury", firm="USITC", title="Determinations", ititle=title)
        get = fake([[notice]], {}, attach={"901574": att(901574)},
                   files={dl(901574): (200, pdf([[WELDED_TEXT.replace("“", '"').replace("”", '"')]]))})
        ed2, _, _ = w.collect(ed, later, get=get, token=jwt(later + dt.timedelta(days=7)), sleep=NOSLEEP)
        fr = doc(901988, "Notice", "2026/11/30 09:08:00", inv="701-525", itype="Import Injury", firm="USITC", title="F.R. Notice of Determinations", ititle=title)
        calls = []
        get = fake([[fr]], {}, attach={"901988": att(901988)}, files={dl(901988): (200, pdf([["x"]]))}, calls=calls)
        ed3, events, _ = w.collect(ed2, later + dt.timedelta(days=7), get=get, token=jwt(later + dt.timedelta(days=14)), sleep=NOSLEEP)
        rec = next(x for x in ed3["docs"] if x["id"] == "901988")
        self.assertEqual((rec["tier"], rec["why"]), ("C", "관보 게재본 — 앞선 판정 공고(11-23 접수, 문서 901574)와 같은 판정"))
        self.assertFalse([e for e in events if e["id"] == "edis:901988"])
        self.assertFalse([c for c in calls if "/attachment/901988" in c[0]])
        # 앞선 공고가 없으면(관보 게재본이 처음) 판정 공고로 읽고 B
        ed4, events4, _ = w.collect(ed, later + dt.timedelta(days=7), get=fake([[fr]], {}, attach={"901988": att(901988)},
                                    files={dl(901988): (200, pdf([[WELDED_TEXT.replace("“", '"').replace("”", '"')]]))}),
                                    token=jwt(later + dt.timedelta(days=14)), sleep=NOSLEEP)
        ev = next(e for e in events4 if e["id"] == "edis:901988")
        self.assertEqual((ev["tier"], ev["itcOutcome"]["korea"]), ("B", "긍정"))


class Collect(unittest.TestCase):
    def test_first_run_is_a_baseline_with_bodies_but_no_events(self):
        (ed, events, check), calls = first_run()
        self.assertEqual(events, [])
        self.assertEqual(check["status"], "ok")
        tiers = {x["id"]: x["tier"] for x in ed["docs"]}
        self.assertEqual(tiers, {"899140": "B", "898408": "B", "898800": "C"})
        pet = next(x for x in ed["docs"] if x["id"] == "898408")
        self.assertEqual(pet["pages"], 2)
        self.assertTrue(any("with prejudice" in s for s in pet["snippets"]))
        self.assertTrue(any("refile" in s for s in pet["snippets"]))
        self.assertEqual(ed["lastReceived"], "2026/10/31 06:00:00")
        self.assertIn("337-1494", ed["watched"])
        self.assertEqual(ed["tokenExpires"], "2026-11-13T22:40:00+00:00")
        # 다운로드에만 토큰을 붙인다(목록·첨부 목록은 익명)
        self.assertTrue(all(auth == ("/download/" in url) for url, _, auth in calls))

    def test_next_run_events_only_for_new_docs_and_complaint_cover_names(self):
        (ed, _, _), _ = first_run()
        later = NOW + dt.timedelta(days=1)
        pages = [[doc(900100, "Brief on Review/Remedy", "2026/11/02 15:00:00", title="Respondents' brief", by=HANWHA),
                  doc(900101, "Complaint", "2026/11/02 14:00:00", inv="337-3900", status="Preinstitution", title="Complaint", by="Acme Corp."),
                  doc(900102, "Complaint", "2026/11/02 13:00:00", inv="337-3901", status="Preinstitution", title="Complaint", by="Other Inc."),
                  doc(899140, "Notice", "2026/10/29 09:00:00", firm="USITC", title="Commission Determination to Extend the Due Date for Determining Whether to Review an Initial Determination"),
                  doc(898800, "Response", "2026/10/31 06:00:00", firm="Alston & Bird", by="First Solar, Inc.")]]
        get = fake(pages, attach={"900100": att(900100), "900101": att(900101), "900102": att(900102)},
                   files={dl(900100): (200, PETITION_PDF), dl(900101): (200, COMPLAINT_PDF),
                          dl(900102): (200, pdf([["COMPLAINT", "Proposed Respondents: Foo Ltd."]]))})
        ed2, events, check = w.collect(ed, later, get=get, token=TOKEN, sleep=NOSLEEP)
        self.assertEqual(check["status"], "ok", check)
        by = {e["id"]: e for e in events}
        self.assertEqual(sorted(by), ["edis:900100", "edis:900101"])
        self.assertEqual(by["edis:900101"]["tier"], "A")
        self.assertEqual(by["edis:900101"]["companies"], ["현대모비스"])
        self.assertIn("피제소인 후보", by["edis:900101"]["text"])
        self.assertIn("exclusion order", by["edis:900101"]["text"])
        self.assertEqual(by["edis:900100"]["tier"], "B")
        self.assertIn("337-3900", ed2["watched"])
        self.assertNotIn("337-3901", ed2["watched"])
        self.assertIn("900102", ed2["seen"])  # 이름 없는 제소장은 다시 읽지 않음
        self.assertEqual(ed2["lastReceived"], "2026/11/02 15:00:00")

    def test_old_backfill_docs_of_a_newly_watched_case_are_not_events(self):
        (ed, _, _), _ = first_run()
        pages = [[doc(900200, "Answer to Complaint", "2026/11/02 15:00:00", inv="337-1450", by="Hyundai Mobis Co., Ltd.",
                      title="Response of Hyundai Mobis to the Complaint"),
                  doc(898800, "Response", "2026/10/31 06:00:00", firm="Alston & Bird", by="First Solar, Inc.")]]
        by_inv = {"337-1450": [doc(900200, "Answer to Complaint", "2026/11/02 15:00:00", inv="337-1450", by="Hyundai Mobis Co., Ltd."),
                               doc(880000, "Order", "2026/09/01 09:00:00", inv="337-1450", firm="USITC", title="Order No. 3")]}
        calls = []
        ed2, events, _ = w.collect(ed, NOW + dt.timedelta(days=1), get=fake(pages, by_inv, calls=calls), token="", sleep=NOSLEEP)
        self.assertEqual([e["id"] for e in events], ["edis:900200"])
        self.assertIn("337-1450", ed2["watched"])
        self.assertTrue(any(x["id"] == "880000" and not x["isNew"] for x in ed2["docs"]))
        self.assertEqual([p.get("investigationNumber") for _, p, _ in calls if p.get("investigationNumber")], ["337-1450"])

    def test_no_token_expired_and_rejected_are_not_failures(self):
        # 기자 11-15: 토큰은 필요할 때만 갱신한다 — 없거나 만료된 것은 고장이 아니라 본문 읽기가 꺼진 상태(목록·당사자는 그대로 읽힌다)
        (ed, _, check), calls = first_run(token="")
        self.assertEqual((check["status"], check["bodyReading"]), ("ok", False))
        self.assertNotIn("error", check)
        self.assertIn("EDIS 토큰 없음 — 첨부 본문·337 제소장 표지 읽기 꺼짐(토큰은 필요할 때만 갱신)", ed["tokenNote"])
        self.assertFalse(any("/download/" in u for u, _, _ in calls))
        # 본문을 못 읽은 A·B 문서에는 그 사실을 적는다
        self.assertTrue(next(x for x in ed["docs"] if x["id"] == "898408")["bodyError"].startswith("토큰 없음"))
        (ed, _, check), calls = first_run(token=jwt(NOW - dt.timedelta(hours=1)))
        self.assertEqual(check["status"], "ok")
        self.assertIn("EDIS 토큰 만료(", ed["tokenNote"])
        self.assertFalse(any("/download/" in u for u, _, _ in calls))
        get = fake([[doc(898408, "Petition", "2026/10/31 16:30:00", by=HANWHA)]], attach={"898408": att(898408)},
                   files={dl(898408): (401, b"")})
        ed, _, check = w.collect(None, NOW, get=get, token=TOKEN, sleep=NOSLEEP)
        self.assertEqual((check["status"], check["bodyReading"]), ("ok", False))
        self.assertIn("토큰 거부", ed["tokenNote"])
        self.assertTrue(next(x for x in ed["docs"] if x["id"] == "898408")["bodyError"].startswith("토큰 거부"))

    def test_expiry_soon_is_silent_and_still_reads(self):
        # 만료 3일 전 경고는 없앴다(필요할 때만 갱신)
        (ed, _, check), calls = first_run(token=jwt(NOW + dt.timedelta(days=2)))
        self.assertEqual((check["status"], check["bodyReading"]), ("ok", True))
        self.assertIsNone(ed["tokenNote"])
        self.assertEqual(ed["tokenExpires"][:10], (NOW + dt.timedelta(days=2)).astimezone(dt.timezone.utc).date().isoformat())
        self.assertTrue(any("/download/" in u for u, _, _ in calls))

    def test_complaints_unread_without_token_wait_and_are_read_after_renewal(self):
        (ed, _, _), _ = first_run()
        d1 = NOW + dt.timedelta(days=1)
        pages = [[doc(900100, "Brief on Review/Remedy", "2026/11/02 15:00:00", title="Respondents' brief", by=HANWHA),
                  doc(900101, "Complaint", "2026/11/02 14:00:00", inv="337-3900", status="Preinstitution", title="Complaint", by="Acme Corp."),
                  doc(900102, "Complaint", "2026/11/02 13:00:00", inv="337-3901", status="Preinstitution", title="Complaint", by="Other Inc."),
                  doc(898800, "Response", "2026/10/31 06:00:00", firm="Alston & Bird", by="First Solar, Inc.")]]
        calls = []
        ed2, events, check = w.collect(ed, d1, get=fake(pages, calls=calls), token="", sleep=NOSLEEP)
        # 토큰 없음: 출입처가 낸 서면은 제목·당사자로 그대로 알리고(본문 미확인 표시), 제소장 두 건은 적어 둔다.
        # 사건 제목(태양광 셀)이 출입 업종 낱말과 겹쳐 두 건 모두 B로 한 번 알린다(기자 11-15 02:54) — 피제소인은 미확인
        self.assertEqual([e["id"] for e in events], ["edis:unread:900102", "edis:unread:900101", "edis:900100"])
        un = events[1]
        self.assertEqual((un["tier"], un["label"], un.get("companies")), ("B", "USITC 337-3900 Complaint", None))
        self.assertIn("새 337 제소장 — 피제소인 미확인(토큰이 꺼져 표지를 못 읽음)", un["text"])
        self.assertIn("품목이 출입 업종 낱말과 겹침: 태양광(topcon)(출입처가 피제소인이라는 뜻이 아님", un["text"])
        self.assertIn("문서 번호 900101", un["text"])
        self.assertEqual(ed2["pendingComplaints"][0]["products"], ["태양광(topcon)"])
        self.assertNotIn("fresh", ed2["pendingComplaints"][0])
        self.assertIn("본문 미확인(토큰 없음 — 필요하면 새로 받거나 EDIS 누리집에서 문서 번호로)", events[2]["text"])
        # 같은 제소장을 다음 실행에서 다시 알리지 않는다
        _, again, _ = w.collect(ed2, d1 + dt.timedelta(hours=6), get=fake(pages), token="", sleep=NOSLEEP)
        self.assertEqual(again, [])
        self.assertEqual((check["status"], check["pendingComplaints"]), ("ok", 2))
        self.assertEqual([x["id"] for x in ed2["pendingComplaints"]], ["900101", "900102"])
        self.assertFalse(any("/download/" in u or "/attachment" in u for u, _, _ in calls))
        # 며칠 뒤 토큰을 새로 받음: 그사이 목록에서 밀려난 제소장도 적어 둔 것에서 읽어 알린다
        d5 = NOW + dt.timedelta(days=5)
        later = [[doc(900300, "Notice of Appearance", "2026/11/05 10:00:00", by="Hyundai Steel Company"),
                  doc(900100, "Brief on Review/Remedy", "2026/11/02 15:00:00", title="Respondents' brief", by=HANWHA)]]   # 지난 실행의 마지막 문서
        get = fake(later, attach={"900101": att(900101), "900102": att(900102)},
                   files={dl(900101): (200, COMPLAINT_PDF), dl(900102): (200, pdf([["COMPLAINT", "Proposed Respondents: Foo Ltd."]]))})
        ed3, events, check = w.collect(ed2, d5, get=get, token=TOKEN, sleep=NOSLEEP)
        self.assertEqual([e["id"] for e in events], ["edis:900101"])
        self.assertEqual((events[0]["tier"], events[0]["companies"]), ("A", ["현대모비스"]))
        rec = next(x for x in ed3["docs"] if x["id"] == "900101")
        self.assertIn("토큰을 새로 받은 뒤 뒤늦게 읽음", rec["why"])
        self.assertNotIn("late", rec)
        self.assertEqual((ed3["pendingComplaints"], check["pendingComplaints"], check["status"]), ([], 0, "ok"))
        self.assertIn("337-3900", ed3["watched"])
        # 45일 넘게 못 읽은 것은 버린다
        old = dict(ed2, pendingComplaints=[dict(ed2["pendingComplaints"][0], officialReceivedDate="2026/09/01 10:00:00")])
        ed4, _, _ = w.collect(old, d5, get=fake(later), token="", sleep=NOSLEEP)
        self.assertEqual(ed4["pendingComplaints"], [])

    def test_beat_product_words(self):
        self.assertEqual(w.beat_products("Certain Electric Vehicle Battery Packs and Components Thereof; DN 3950"), ["자동차·부품(vehicle)", "배터리·소재(battery)"])
        self.assertEqual(w.beat_products("Certain Power Transformers and Circuit Breakers"), ["전력기기·전선(transformers)"])
        self.assertEqual(w.beat_products("Certain TOPCon Solar Cells, Modules, Panels"), ["태양광(topcon)"])
        self.assertEqual(w.beat_products("Certain Wearable Devices and Smartwatches"), [])
        self.assertEqual(w.beat_products("Certain Carbon and Alloy Steel Products"), ["철강·비철(steel)"])
        self.assertEqual(w.beat_products("Certain Tired Wheels"), [])           # 낱말 경계: tired는 tire가 아니다
        # 넓게 잡히는 낱말은 뺐다: 충전 케이블·전원 공급 장치·플라스틱 용기 같은 가전·생활용품 제소가 섞인다
        self.assertEqual(w.beat_products("Certain USB Charging Cables and Power Supplies"), [])
        self.assertEqual(w.beat_products("Certain High-Voltage Power Cables"), ["전력기기·전선(power cables)"])
        self.assertEqual(w.beat_products("Certain Plastic Food Containers"), [])
        self.assertEqual(w.beat_products(None), [])

    def test_unread_complaint_without_beat_product_or_with_token_is_not_an_event(self):
        (ed, _, _), _ = first_run()
        pages = [[doc(900500, "Complaint", "2026/11/02 14:00:00", inv="337-3960", status="Preinstitution", title="Complaint", by="Acme Corp.", ititle="Certain Wearable Devices; DN 3960"),
                  doc(900501, "Complaint", "2026/11/02 13:00:00", inv="337-3961", status="Preinstitution", title="Complaint", by="Other Inc.", ititle="Certain Steel Wheels; DN 3961")]]
        ed2, events, _ = w.collect(ed, NOW + dt.timedelta(days=1), get=fake(pages), token="", sleep=NOSLEEP)
        self.assertEqual([e["id"] for e in events], ["edis:unread:900501"])                 # 웨어러블은 적어만 둔다
        self.assertEqual(len(ed2["pendingComplaints"]), 2)
        # 토큰이 살아 있으면 표지를 읽으므로 품목만으로 알리지 않는다(표지에 출입처 이름이 없으면 조용히 넘어간다)
        get = fake(pages, attach={"900500": att(900500), "900501": att(900501)},
                   files={dl(900500): (200, pdf([["COMPLAINT", "Proposed Respondents: Foo Ltd."]])), dl(900501): (200, pdf([["COMPLAINT", "Proposed Respondents: Bar Ltd."]]))})
        ed3, events, _ = w.collect(ed, NOW + dt.timedelta(days=1), get=get, token=TOKEN, sleep=NOSLEEP)
        self.assertEqual((events, ed3["pendingComplaints"]), ([], []))

    def test_complaint_download_failures_are_retried_three_times(self):
        (ed, _, _), _ = first_run()
        pages = [[doc(900101, "Complaint", "2026/11/02 14:00:00", inv="337-3900", status="Preinstitution", title="Complaint", by="Acme Corp.")]]
        get = fake(pages, attach={"900101": att(900101)}, files={dl(900101): (503, b"")})
        state = ed
        for n in (1, 2):
            state, events, check = w.collect(state, NOW + dt.timedelta(days=n), get=get, token=TOKEN, sleep=NOSLEEP)
            self.assertEqual((events, [x["id"] for x in state["pendingComplaints"]], state["pendingComplaints"][0]["tries"]), ([], ["900101"], n))
            self.assertIn("337 제소장 1건 표지 미확인(다음 실행)", check["error"])
        state, _, check = w.collect(state, NOW + dt.timedelta(days=3), get=get, token=TOKEN, sleep=NOSLEEP)
        self.assertEqual(state["pendingComplaints"], [])

    def test_stored_procedural_b_docs_are_retiered_c_and_get_party_hits(self):
        (ed, _, _), _ = first_run()
        stored = dict(next(x for x in ed["docs"] if x["id"] == "899140"), id="894502", tier="B",
                      documentTitle="Notice to the Parties regarding Substitute Attorney Advisor")
        stored.pop("partyHits", None)
        ed["docs"].append(stored)
        pages = [[doc(898800, "Response", "2026/10/31 06:00:00", firm="Alston & Bird", by="First Solar, Inc.")]]
        ed2, events, _ = w.collect(ed, NOW + dt.timedelta(days=1), get=fake(pages), token="", sleep=NOSLEEP)
        x = next(x for x in ed2["docs"] if x["id"] == "894502")
        self.assertEqual((x["tier"], x["retiered"], x["partyHits"]), ("C", "B", []))
        self.assertEqual(next(x for x in ed2["docs"] if x["id"] == "899140")["tier"], "B")
        self.assertEqual(next(x for x in ed2["docs"] if x["id"] == "898408")["partyHits"], ["Hanwha Solutions Corporation", "Hanwha Q CELLS USA, Inc.",
                                                                                           "Hanwha Q CELLS America Inc."])

    def test_list_failure_is_unconfirmed_and_run_keeps_previous_state(self):
        (ed, _, _), _ = first_run()
        _, events, check = w.collect(ed, NOW + dt.timedelta(days=1), get=fake([], list_code=503), token=TOKEN, sleep=NOSLEEP)
        self.assertEqual((check["status"], events), ("failed", []))
        cfg = {"taricSeeds": [], "pages": []}
        get = fake([], list_code=503)

        def any_get(url, params=None, headers=None, timeout=None):
            if "edis.usitc.gov" in url:
                return get(url, params=params, headers=headers, timeout=timeout)
            return R(503, "down")
        doc_ = trw.run(cfg, now=NOW + dt.timedelta(days=1), previous={"edis": ed, "generatedAt": NOW.isoformat()}, get=any_get,
                       sleep=NOSLEEP, edis_get=get, edis_token=TOKEN)
        self.assertTrue(doc_["edis"]["stale"])
        self.assertEqual(doc_["edis"]["lastReceived"], ed["lastReceived"])
        self.assertIn("USITC EDIS 문서", [c["source"] for c in doc_["checks"]])

    def test_page_cap_without_reaching_last_run_is_partial(self):
        (ed, _, _), _ = first_run()
        pages = [[doc(950000 + p * 10 + i, "PO Subscription", f"2026/11/0{5 - p} 1{i}:00:00", inv="337-1500", firm="X LLP") for i in range(3)]
                 for p in range(w.MAX_PAGES)]
        with mock.patch.object(w, "MAX_PAGES", 3):
            _, _, check = w.collect(ed, NOW + dt.timedelta(days=4), get=fake(pages), token=TOKEN, sleep=NOSLEEP)
        self.assertEqual(check["status"], "partial")
        self.assertIn("일부 미확인", check["error"])

    def test_second_petition_of_the_same_new_korea_case_is_c(self):
        base = dict(inv="731-TA-1800", itype="Import Injury", phase="Prelim", ititle="Certain Cold-Rolled Steel Flat Products from Korea",
                    firm="Wiley Rein LLP", by="Steel Dynamics")
        (ed, _, _), _ = first_run()
        pages = [[doc(960001, "Petition", "2026/11/02 10:00:00", title="Petition Volume I", **base),
                  doc(960002, "Petition", "2026/11/02 10:05:00", title="Petition Volume II", **base),
                  doc(898800, "Response", "2026/10/31 06:00:00", firm="Alston & Bird", by="First Solar, Inc.")]]
        _, events, _ = w.collect(ed, NOW + dt.timedelta(days=1), get=fake(pages), token="", sleep=NOSLEEP)
        self.assertEqual([(e["id"], e["tier"]) for e in events], [("edis:960001", "A")])


if __name__ == "__main__":
    unittest.main()
