"""미국 주 환경청 허가·공고: 11-03 탐침 124~126 실제 응답 글자로 조지아 주간 공고 PDF 항목 나누기(시설·신청 번호·주소·공고 종류·작업·이유·
의견 마감·군), 출입처 이름 규칙(현대트랜시스는 계열사라 뺌), 앨라배마 ADEM·루이지애나 LDEQ 목록, 첫 실행 기준선, 새 PDF 이벤트(신설 낱말 A),
조회 실패는 0이 아니라 미확인."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_state_env_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 3, 7, 0, tzinfo=KST)

# 11-03 탐침 126: pa1026-1 PDF 글자(줄바꿈은 공백으로)
GA_1026_1 = ("Georgia Environmental Protection Division Air Protection Branch EPD Public Advisory Week of October 5, 2026 "
             "Any comments should be received by November 6, 2026. SIP PUBLIC ADVISORIES BARTOW COUNTY "
             "Facility Name: Hanwha Q Cells Georgia, Inc. Application No: 30376 Facility Address: 100 Qcells Pkwy, White, 30184 "
             "EPD Notice Type: Permit Application Description of Operation: Semiconductors and Related Devices "
             "Reason for Application: The addition of a rotary concentrator, a regenerative thermal oxidizer and new coating lines. "
             "TROUP COUNTY Facility Name: Hyundai Transys Georgia Seating System LLC Application No: 30365 "
             "Facility Address: 3735 Kia Parkway, West Point, 31833 EPD Notice Type: Permit Application "
             "Description of Operation: Motor Vehicle Seating and Interior Trim Mfg. Reason for Application: Continued operation of an automobile seating plant.")
GA_0126_1 = ("EPD Public Advisory Week of January 5, 2026 MAJOR SOURCE SIP PERMITS BRYAN COUNTY Facility Name: Hyundai Motor Group Metaplant America LLC "
             "Application No: 29866 Facility Address: 9728 Hwy 280 E., Ellabell, 31308 EPD Notice Type: Proposed Permit "
             "Description of Operation: Electrical Vehicle Assembly Plant Reason for Application: Construction of a second paint shop to expand production. "
             "Comments on the proposed permit must be received by February 4, 2026.")
ADEM_HTML = """<ul><li><a href="/sites/default/files/2026-10/10-26scotch.html">Scotch Plywood Company</a></li>
<li><a href="/sites/default/files/2026-10/10-26hikae.html">Hikae Aluminum Processing, L.L.C.</a></li>
<li><a href="/sites/default/files/2026-11/11-26hpt.html">Hyundai Power Transformers USA, Inc.</a></li></ul>"""
ADEM_DETAIL = "<html><body><h1>Public Notice</h1><p>Proposed Consent Order ... Hyundai Power Transformers USA ... civil penalty of $12,000</p></body></html>"
LDEQ_HTML = ('<a href="https://internet.deq.louisiana.gov/portal/DIVISIONS/PPPSD/PUBLIC-COMMENTS?AIName=Valero Refining - New Orleans, LLC - St. Charles Refinery&amp;Subject=DRAFT AIR PERMIT&amp;AI=1406">Comment URL</a>'
             '<a href="https://internet.deq.louisiana.gov/portal/DIVISIONS/PPPSD/PUBLIC-COMMENTS?AIName=Hyundai Steel Louisiana, LLC - Donaldsonville Steel Mill&amp;Subject=PROPOSED PART 70 AIR PERMIT&amp;AI=245566">Comment URL</a>')


# 11-03 탐침 138b: 조지아 허가 검색 결과 줄(실제 HTML 모양)
def gap_row(fid, name, permit, op, date, ptype, narrative=True):
    docs = f'<a target="_blank" href="/Permits/View/ON-{op}">Narrative</a>' if narrative else ""
    return (f'<tr> <th scope="row" class="text-nowrap fw-normal" data-label="Facility ID">{fid}</th> <td data-label="Facility Name">{name}</td> '
            f'<td data-label="Permit" class="text-nowrap"> <a target="_blank" href="/Permits/View/OP-{op}">{permit}</a> </td> '
            f'<td data-label="Issuance Date">{date}</td> <td data-label="Other Documents"> {docs} </td> <td data-label="Permit Type">{ptype}</td> </tr>')


GAP_HEAD = ('<table><tr> <th scope="col" class="text-nowrap">Facility ID</th> <th scope="col" class="text-nowrap">Facility Name</th> '
            '<th scope="col" class="text-nowrap">Permit</th> <th scope="col">Issuance Date</th> <th scope="col">Other Documents</th> <th scope="col">Permit Type</th> </tr>')
GAP_HYUNDAI = (GAP_HEAD + gap_row("029-00015", "Hyundai Motor Group Metaplant America LLC", "3711-029-0015-P-01-0", "21001", "22&#x2011;Dec&#x2011;2022", "PSD/NSR")
               + gap_row("029-00015", "Hyundai Motor Group Metaplant America LLC", "3711-029-0015-P-01-4", "29001", "12&#x2011;Feb&#x2011;2026", "SIP")
               + gap_row("285-00087", "Hyundai-Transys Georgia Powertrain Inc.", "3714-285-0087-B-02-0", "29500", "16&#x2011;Jun&#x2011;2026", "SIP")
               + gap_row("029-00022", "SRM Hyundai Plant 4", "3273-029-0022-R-01-0", "25000", "10&#x2011;Oct&#x2011;2023", "SIP", False) + "</table>")
GAP_HANWHA = (GAP_HEAD + gap_row("313-00165", "Hanwha Q Cells USA, Inc.", "3674-313-0165-E-02-0", "29300", "1&#x2011;Jun&#x2011;2026", "SIP") + "</table>")
# 11-03 탐침 137·138b: 루이지애나 상공위원회 04-22 안건 글자(줄 모양)
LACI_TEXT = ("LOUISIANA BOARD OF COMMERCE AND INDUSTRY April 22, 2026 9:30 a.m. AGENDA 7. Industrial Tax Exemption Program NEW 2018 Rules Application "
             "20240073-ITE Valero Refining-New Orleans, LLC St. Charles $41,850,000 Renewal Applications 20240515-A-ITE Lotte Chemical Louisiana LLC "
             "Calcasieu $3,902,899 $95,000 12 20220056-C-ITE ASH Industries, Inc. Lafayette $1,130,237")
LACI_PAGE_HTML = ('<a href="https://admin.opportunitylouisiana.gov/wp-content/uploads/2026/10/CI-Agenda-PUBVer-OCT-29-2026-compressed.pdf">Agenda</a>'
                  '<a href="https://admin.opportunitylouisiana.gov/wp-content/uploads/2026/09/CI-Agenda-PUBVer-SEPT-23-2026_reduced.pdf">Agenda</a>'
                  '<a href="https://admin.opportunitylouisiana.gov/wp-content/uploads/2024/05/CI-RULES-AGENDA-MAY-3-2024.pdf">Rules</a>'
                  '<a href="https://admin.opportunitylouisiana.gov/wp-content/uploads/2026/04/CI-Board-Agenda-PUBVer-Apr-22-2026.pdf">Agenda</a>')

# 11-18 탐침 15·16: 루이지애나 채권위원회 09-17 회의 게시 안건 글자(안건 줄 두 개는 실제 글자, 머리와 다른 줄은 모양만 맞춘 줄임)
SBC_0917 = ("STATE BOND COMMISSION AGENDA September 17, 2026 10:00 a.m. LOCAL GOVERNMENTAL UNITS - ELECTIONS (APRIL 17, 2027) "
            "3. L26-328 - Ascension Parish Council, Road Lighting District No. 7 - 5.0 mills tax, 10 years, 2027-2036, acquire, improve and equip "
            "PORT, HARBOR AND/OR TERMINAL DISTRICTS 61. L26-302 - Port of South Louisiana (Hyundai Steel Project/FastSites Program) - Not exceeding "
            "$400,000,000 Lease Revenue Bonds, approximately $385,000,000 not exceeding 9% fixed rate or 12% variable rate "
            "PUBLIC TRUSTS - FINAL APPROVAL 65. S26-027 - Louisiana Public Facilities Authority (HYUNDAI-POSCO Louisiana Steel LLC Project) - Not exceeding "
            "$900,000,000 Exempt Facility Revenue Bonds (Volume Cap), not exceeding 12%, not exceeding 40 years, acquiring, constructing, developing and "
            "equipping of a recycled steel mill and related improvements, including equipment and other assets for the operations of the facility located in "
            "Donaldsonville, funding a reserve fund, if necessary, and paying capitalized interest. 66. S26-031 - Louisiana Local Government Environmental "
            "Facilities and Community Development Authority - Not exceeding $5,000,000 Revenue Bonds")
SBC_DOA_HTML = ('<a href="MeetingNotices/422_09-17-2026 SBC Meeting Posted Agenda.pdf">View Notice</a>'
                '<a href="MeetingNotices/422_10-30-2025 Special Meeting Notice Cancellation.pdf">View Notice</a>')
SBC_TR = "https://22ee8665-1961-49e0-9ce1-092e2a0b49d3.usrfiles.com/ugd/"
SBC_TR_HTML = (f'<a href="{SBC_TR}a_sep_pre.pdf"><span>Preliminary</span></a><a href="{SBC_TR}a_sep_post.pdf"><span>Posted</span></a>'
               f'<a href="{SBC_TR}a_sep_min.pdf"><span>Minutes</span></a>'
               f'<a href="{SBC_TR}a_oct_pre.pdf"><span>Preliminary</span></a><a href="{SBC_TR}a_oct_post.pdf"><span>Posted</span></a>')
SBC_TEXTS = {f"{SBC_TR}a_sep_pre.pdf": SBC_0917, f"{SBC_TR}a_sep_post.pdf": SBC_0917,
             f"{SBC_TR}a_oct_pre.pdf": SBC_0917.replace("September 17, 2026", "October 15, 2026").replace("61. L26-302 -", "61. L26-399 -"),
             f"{SBC_TR}a_oct_post.pdf": SBC_0917.replace("September 17, 2026", "October 15, 2026").replace("61. L26-302 -", "61. L26-399 -")}


def sbc_pdf_text(content):
    return SBC_TEXTS.get(content.decode().split("lasbc:", 1)[1], "")


class R:
    def __init__(self, status=200, text="", content=b"", ctype="text/html"):
        self.status_code, self.text, self.content, self.headers = status, text, content, {"content-type": ctype}


POSL_UP = "https://portsl.com/wp-content/uploads/"
POSL_HTML = (f'<a href="{POSL_UP}2026/10/2026_10_27_PortSL_Regular_Cmsn_Meeting_Agenda.pdf">Agenda</a>'
             f'<a href="{POSL_UP}2026/11/2026_11_16_PortSL_Airport_Comm_Meeting_Agenda.pdf">Agenda</a>')
POSL_TEXT = ("NOTICE OF PUBLIC HEARING The Board of Commissioners of the Port of South Louisiana will hold a public hearing on December 2, 2026 "
             "regarding the issuance of not exceeding Four Hundred Million Dollars ($400,000,000) of Revenue Bonds to finance a deepwater dock "
             "to be leased to Hyundai-POSCO Louisiana Steel, LLC in Ascension Parish.")


def fake(pdfs, adem=ADEM_HTML, ldeq=LDEQ_HTML, fail=(), gap=None, laci_page=LACI_PAGE_HTML, sbc_doa=SBC_DOA_HTML, sbc_tr=SBC_TR_HTML,
         posl=POSL_HTML):
    calls = []
    gap = gap or {"Hyundai": GAP_HYUNDAI, "Hanwha": GAP_HANWHA}

    def get(url, headers=None, timeout=None, params=None):
        calls.append(url + (f"?Name={params['Name']}" if params else ""))
        if any(f in url for f in fail):
            raise type("ConnectTimeout", (Exception,), {})("x")
        if url == w.GAP_SEARCH:
            return R(200, gap.get(params["Name"], GAP_HEAD + "</table>"))
        if url == w.LACI_PAGE:
            return R(200, laci_page)
        if url == w.LASBC_DOA:
            return R(200, sbc_doa)
        if url == w.LASBC_TREASURY:
            return R(200, sbc_tr)
        if url == w.POSL_PAGE:
            return R(200, posl)
        if url.startswith(POSL_UP):
            return R(200, content=("%PDF-posl:" + url).encode(), ctype="application/pdf")
        if "MeetingNotices/422_" in url or "usrfiles.com" in url:
            return R(200, content=("%PDF-lasbc:" + url).encode(), ctype="application/pdf")
        if "admin.opportunitylouisiana.gov" in url:
            return R(200, content=("laci:" + url).encode(), ctype="application/pdf")
        if "epd.georgia.gov" in url:
            code = url.split("/document/document/")[1].split("/")[0]
            return R(200, content=code.encode(), ctype="application/pdf") if code in pdfs else R(404, "missing")
        if url.endswith("/public-notices") and "adem" in url:
            return R(200, adem)
        if "adem.alabama.gov/sites" in url:
            return R(200, ADEM_DETAIL)
        if "deq.louisiana.gov" in url:
            return R(200, ldeq)
        return R(404)
    return get, calls


class Parse(unittest.TestCase):
    def test_georgia_entries_fields_county_deadline_and_beat_rule(self):
        rows = w.ga_entries(GA_1026_1, "pa1026-1")
        self.assertEqual([(x["facility"], x["appNo"], x["county"], x["noticeType"], x["deadline"], x["week"]) for x in rows],
                         [("Hanwha Q Cells Georgia, Inc.", "30376", "Bartow", "Permit Application", "2026-11-06", "2026-10-05"),
                          ("Hyundai Transys Georgia Seating System LLC", "30365", "Troup", "Permit Application", "2026-11-06", "2026-10-05")])
        self.assertIn("rotary concentrator", rows[0]["reason"])
        self.assertNotIn("TROUP", rows[0]["reason"])   # 다음 군 머리에서 자름
        self.assertEqual(w.beat_of(rows[0]["facility"]), "한화솔루션")
        self.assertIsNone(w.beat_of(rows[1]["facility"]))   # 현대트랜시스는 계열사 — 출입처 아님
        self.assertEqual(w.beat_of("Hyundai Motor Group Metaplant America LLC"), "현대차")
        meta = w.ga_entries(GA_0126_1, "pa0126-1")[0]
        self.assertEqual((meta["deadline"], meta["county"]), ("2026-02-04", "Bryan"))   # 뒤에 오는 마감도 잡음

    def test_codes_are_this_and_last_month(self):
        self.assertEqual(w.ga_codes(NOW)[:2] + w.ga_codes(NOW)[-1:], ["pa1026-1", "pa1026-2", "pa1126-5"])
        self.assertEqual(w.ga_codes(dt.datetime(2026, 1, 9, tzinfo=KST))[0], "pa1225-1")


class Run(unittest.TestCase):
    def setUp(self):
        self.texts = {"pa1026-1": GA_1026_1, "pa0126-1": GA_0126_1, "pa1126-1": GA_0126_1.replace("Week of January 5, 2026", "Week of November 2, 2026")}
        self.orig = w.pdf_text
        w.pdf_text = lambda content: LACI_TEXT if content.startswith(b"laci:") else sbc_pdf_text(content) if content.startswith(b"%PDF-lasbc:") \
            else self.texts[content.decode()]

    def tearDown(self):
        w.pdf_text = self.orig

    def test_first_run_is_baseline_then_new_pdf_and_notice_are_events(self):
        get, calls = fake({"pa1026-1"}, adem=ADEM_HTML.replace('<li><a href="/sites/default/files/2026-11/11-26hpt.html">Hyundai Power Transformers USA, Inc.</a></li>', ""))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual(doc["events"], [])
        self.assertEqual(sorted((x["company"], x["source"], x.get("baseline")) for x in doc["notices"] if x["source"] in ("ga", "ldeq")),
                         [("한화솔루션", "ga", True), ("현대제철", "ldeq", True)])
        self.assertEqual(doc["seen"]["ga"], ["pa1026-1"])
        self.assertTrue(doc["seen"]["adem"] and doc["seen"]["ldeq"])
        # 다음 실행: 새 주간 공고(메타플랜트 2차 도장 공장 — 신설 낱말 A), ADEM 새 공고(동의명령 → B), 본 PDF는 다시 안 받음
        get2, calls2 = fake({"pa1026-1", "pa1126-1"})
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        self.assertNotIn(w.GA_PDF.format(code="pa1026-1"), calls2)
        ev = {e["company"]: e for e in doc2["events"]}
        self.assertEqual((ev["현대차"]["tier"], ev["현대차"]["kind"]), ("A", "주 환경청 허가·공고"))
        self.assertIn("조지아 주간 공고 pa1126-1 · Hyundai Motor Group Metaplant America LLC(Bryan County · 9728 Hwy 280 E., Ellabell, 31308) · Proposed Permit · 신청 29866", ev["현대차"]["text"])
        self.assertIn("의견 마감 2026-02-04", ev["현대차"]["text"])
        self.assertIn("허가 신청≠착공·투자 확정", ev["현대차"]["text"])
        self.assertEqual((ev["HD현대일렉트릭"]["tier"], ev["HD현대일렉트릭"]["kind"]), ("B", "주 환경청 제재 공고"))
        self.assertEqual(len([e for e in doc2["events"] if e["id"].startswith(("ga:", "adem:"))]), 2)

    def test_failures_are_unconfirmed_and_do_not_set_a_baseline(self):
        get, _ = fake({"pa1026-1"}, fail=("adem.alabama.gov", "deq.louisiana.gov"))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual([c["status"] for c in doc["checks"]], ["ok", "failed", "failed", "ok", "ok", "ok", "ok"])
        self.assertEqual(doc["status"], "partial")
        self.assertNotIn("adem", doc["seen"])   # 실패한 실행은 기준선이 아니다 — 다음 성공 실행이 기준선
        get2, _ = fake({"pa1026-1"})
        doc2 = w.run(NOW + dt.timedelta(hours=1), doc, get=get2, sleep=lambda s: None)
        self.assertFalse([e for e in doc2["events"] if e["id"].startswith(("adem:", "ldeq:"))])
        get3, _ = fake(set(), fail=("epd.georgia.gov", "adem.alabama.gov", "deq.louisiana.gov", "air.gaepd.org", "opportunitylouisiana.gov", "doa.louisiana.gov", "treasury.la.gov", "portsl.com"))
        self.assertEqual(w.run(NOW, None, get=get3, sleep=lambda s: None)["status"], "failed")



class PermitsAndIncentives(unittest.TestCase):
    def setUp(self):
        self.orig = w.pdf_text
        w.pdf_text = lambda content: (LACI_TEXT.replace("April 22, 2026", "December 10, 2026") if b"DEC-10" in content else LACI_TEXT) \
            if content.startswith(b"laci:") else sbc_pdf_text(content) if content.startswith(b"%PDF-lasbc:") \
            else POSL_TEXT if content.startswith(b"%PDF-posl:") and b"Hyundai" in content else ""

    def tearDown(self):
        w.pdf_text = self.orig

    def test_ga_permit_connect_timeout_retries_once_then_skips_the_rest_12_06(self):
        class ConnectTimeout(Exception):
            pass
        calls, waits = [], []

        def down(url, params=None, headers=None, timeout=None):
            calls.append(params["Name"])
            raise ConnectTimeout()
        rows, check = w.ga_permits(down, waits.append)
        self.assertEqual((rows, check["status"], calls, waits), ([], "failed", ["Hanwha", "Hanwha"], [30]))
        self.assertEqual(check["error"], f"Hanwha:ConnectTimeout; 나머지 {len(w.GAP_NAMES) - 1}곳 건너뜀(연결 안 됨)")
        # 다시 묻기에서 붙으면 그대로 모두 읽는다
        state, calls2 = {"n": 0}, []

        def flaky(url, params=None, headers=None, timeout=None):
            calls2.append(params["Name"])
            state["n"] += 1
            if state["n"] == 1:
                raise ConnectTimeout()
            return type("R", (), {"status_code": 200, "text": GAP_HYUNDAI if params["Name"] == "Hyundai" else "<table></table>"})()
        rows2, check2 = w.ga_permits(flaky, lambda s: None)
        self.assertEqual((check2["status"], len(calls2), {r["company"] for r in rows2}), ("ok", len(w.GAP_NAMES) + 1, {"현대차"}))

    def test_ga_permit_goes_through_relay_when_direct_connection_keeps_failing_12_06(self):
        class ConnectTimeout(Exception):
            pass

        def down(url, params=None, headers=None, timeout=None):
            raise ConnectTimeout()
        asked, waits = [], []

        def relay(url):
            asked.append(url)
            return 200, (GAP_HYUNDAI if url.endswith("Name=Hyundai") else GAP_HEAD + "</table>"), None
        rows, check = w.ga_permits(down, waits.append, relay)
        self.assertEqual((check["status"], check.get("via"), waits.count(30)), ("ok", "중계", 1))
        self.assertEqual(asked, [f"{w.GAP_SEARCH}?Name={n}" for n in w.GAP_NAMES])        # 첫 이름부터 모두 중계로
        self.assertEqual({r["company"] for r in rows}, {"현대차"})
        # 중계도 실패하면 실패 그대로(0건 아님)
        rows2, check2 = w.ga_permits(down, lambda s: None, lambda url: (0, None, "중계 ReadTimeout"))
        self.assertEqual((rows2, check2["status"]), ([], "failed"))
        self.assertIn("Hanwha:중계 ReadTimeout", check2["error"])

    def test_gap_rows_parse_real_layout_and_beat_rule(self):
        rows = w.gap_rows(GAP_HYUNDAI)
        self.assertEqual([(r["fid"], r["permit"], r["issued"], r["type"]) for r in rows][:2],
                         [("029-00015", "3711-029-0015-P-01-0", "2022-12-22", "PSD/NSR"), ("029-00015", "3711-029-0015-P-01-4", "2026-02-12", "SIP")])
        self.assertEqual(rows[1]["permitUrl"], "https://air.gaepd.org/Permits/View/OP-29001")
        self.assertEqual(rows[1]["docs"], [{"label": "Narrative", "url": "https://air.gaepd.org/Permits/View/ON-29001"}])
        self.assertEqual([w.beat_of(r["facility"]) for r in rows], ["현대차", "현대차", None, None])   # 현대트랜시스·레미콘 'SRM Hyundai' 제외
        self.assertEqual(w.beat_of("HYUNDAI-POSCO Louisiana Steel LLC"), "현대제철")   # 합작 법인은 포스코가 아니라 현대제철(최대주주)

    def test_laci_rows_find_beat_lines_only(self):
        rows = w.laci_rows(LACI_TEXT, "u")
        self.assertEqual([(r["appNo"], r["company"], r["meeting"], r["amount"]) for r in rows],
                         [("20240515-A-ITE", "롯데케미칼", "2026-04-22", "$3,902,899")])
        self.assertTrue(rows[0]["row"].startswith("20240515-A-ITE Lotte Chemical Louisiana LLC Calcasieu"))
        self.assertNotIn("ASH Industries", rows[0]["row"])   # 다음 신청 번호 앞에서 자름

    def test_baseline_then_new_permit_and_new_agenda_events(self):
        waits = []
        get, calls = fake({"pa1026-1"})
        doc = w.run(NOW, None, get=get, sleep=waits.append)
        self.assertFalse([e for e in doc["events"] if e["id"].startswith(("gap:", "laci:"))])   # 첫 실행은 기준선
        gap = [x for x in doc["notices"] if x["source"] == "gap"]
        self.assertEqual(sorted(x["permit"] for x in gap), ["3674-313-0165-E-02-0", "3711-029-0015-P-01-0", "3711-029-0015-P-01-4"])
        self.assertTrue(all(x.get("baseline") for x in gap))
        # 최근 120일 안 안건만(04월 안건·위원회 규칙 안건은 안 받음), PDF 사이 10초
        self.assertEqual([c for c in calls if "admin.opportunitylouisiana" in c],
                         ["https://admin.opportunitylouisiana.gov/wp-content/uploads/2026/09/CI-Agenda-PUBVer-SEPT-23-2026_reduced.pdf",
                          "https://admin.opportunitylouisiana.gov/wp-content/uploads/2026/10/CI-Agenda-PUBVer-OCT-29-2026-compressed.pdf"])
        self.assertEqual(waits.count(10.0), 2)
        self.assertEqual(len(doc["seen"]["laci"]), 2)
        # 다음 실행: 메타플랜트 새 PSD 허가(발급 60일 안) → A, 오래된 새 번호는 목록에만, 새 안건의 롯데케미칼 줄 → B
        new_hyundai = GAP_HYUNDAI.replace("</table>", gap_row("029-00015", "Hyundai Motor Group Metaplant America LLC", "3711-029-0015-P-02-0", "31000",
                                                              "20&#x2011;Oct&#x2011;2026", "PSD/NSR")
                                          + gap_row("199-00028", "HL Mando America Corporation", "3714-199-0028-S-01-0", "18000", "2&#x2011;Mar&#x2011;2019", "SIP")
                                          + "</table>")
        page2 = LACI_PAGE_HTML + '<a href="https://admin.opportunitylouisiana.gov/wp-content/uploads/2026/11/CI-Agenda-PUBVer-DEC-10-2026.pdf">Agenda</a>'
        get2, calls2 = fake({"pa1026-1"}, gap={"Hyundai": new_hyundai, "Hanwha": GAP_HANWHA}, laci_page=page2)
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        ev = {e["id"]: e for e in doc2["events"] if e["id"].startswith(("gap:", "laci:"))}
        self.assertEqual(sorted(ev), ["gap:3711-029-0015-P-02-0", "laci:20240515-A-ITE:2026-12-10"])
        g = ev["gap:3711-029-0015-P-02-0"]
        self.assertEqual((g["tier"], g["kind"], g["company"]), ("A", "주 대기 허가 발급", "현대차"))
        self.assertIn("조지아 대기 허가 발급 · Hyundai Motor Group Metaplant America LLC(시설 029-00015) · 허가 3711-029-0015-P-02-0 · 발급 2026-10-20 · 종류 PSD/NSR", g["text"])
        self.assertIn("발급≠착공·가동", g["text"])
        self.assertEqual(g["url"], "https://air.gaepd.org/Permits/View/OP-31000")
        self.assertIn("gap:3714-199-0028-S-01-0", {x["id"] for x in doc2["notices"]})   # 2019년 발급 — 목록에만
        lc = ev["laci:20240515-A-ITE:2026-12-10"]
        self.assertEqual((lc["tier"], lc["kind"], lc["company"]), ("B", "주 상공위원회 안건", "롯데케미칼"))
        self.assertIn("심의 대상 — 승인·투자 확정 아님", lc["text"])
        self.assertEqual([c for c in calls2 if "admin.opportunitylouisiana" in c],
                         ["https://admin.opportunitylouisiana.gov/wp-content/uploads/2026/11/CI-Agenda-PUBVer-DEC-10-2026.pdf"])   # 본 안건은 다시 안 받음


class BondCommission(unittest.TestCase):
    """루이지애나 채권위원회 안건(11-18 기자 '추천대로' — 해외 현지 공공문서)."""
    def setUp(self):
        self.orig = w.pdf_text
        w.pdf_text = lambda content: sbc_pdf_text(content) if content.startswith(b"%PDF-lasbc:") else (LACI_TEXT if content.startswith(b"laci:") else
                                                                                                   POSL_TEXT if content.startswith(b"%PDF-posl:") and b"Hyundai" in content else "")

    def tearDown(self):
        w.pdf_text = self.orig

    def test_port_south_louisiana_public_hearing_notice_is_new_b_line_12_06(self):
        # 12-06: 11-24 게시 「Notice Public Hearing Hyundai Bonds」(12-02 공청회 — 부두용 상한 4억 달러 수익채권)를 못 봤고 12-03 경쟁지 [단독]
        now = dt.datetime(2026, 11, 20, 7, 0, tzinfo=KST)
        get, calls = fake({"pa1026-1"})
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("posl:")])                       # 첫 실행은 기준선
        self.assertNotIn("Airport", " ".join(c for c in calls if "portsl.com/wp-content" in c))        # 공항 위원회 안건은 안 받음
        page = POSL_HTML + f'<a href="{POSL_UP}2026/11/2026_11_24_PortSL_Notice_Public_Hearing_Hyundai_Bonds.pdf">NOTICE OF PUBLIC HEARING</a>'
        get2, calls2 = fake({"pa1026-1"}, posl=page)
        doc2 = w.run(now + dt.timedelta(days=5), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("posl:")]
        self.assertEqual([(e["id"], e["tier"], e["kind"], e["company"]) for e in ev],
                         [("posl:2026_11_24_PortSL_Notice_Public_Hearing_Hyundai_Bonds", "B", "항만청 이사회 안건·공고", "현대제철")])
        self.assertIn("포트 오브 사우스 루이지애나(항만청) 공청회 공고(2026-11-24) · 금액 not exceeding Four Hundred Million Dollars ($400,000,000", ev[0]["text"])
        self.assertIn("Hyundai-POSCO Louisiana Steel", ev[0]["text"])
        self.assertIn("채권 승인·발행 확정 아님", ev[0]["text"])
        self.assertEqual([c for c in calls2 if "portsl.com/wp-content" in c], [f"{POSL_UP}2026/11/2026_11_24_PortSL_Notice_Public_Hearing_Hyundai_Bonds.pdf"])
        # 다음 실행: 새 링크 없음 → 안 받음
        get3, calls3 = fake({"pa1026-1"}, posl=page)
        w.run(now + dt.timedelta(days=6), doc2, get=get3, sleep=lambda s: None)
        self.assertFalse([c for c in calls3 if "portsl.com/wp-content" in c])
        # PDF 글을 못 읽어도 파일 이름에 Hyundai·Bonds가 있으면 현대제철 줄
        self.assertEqual(w.posl_rows("", "2026_11_24_PortSL_Notice_Public_Hearing_Hyundai_Bonds.pdf", "u", "2026-11-24")[0]["company"], "현대제철")
        self.assertEqual(w.posl_rows("", "2026_10_27_PortSL_Regular_Cmsn_Meeting_Agenda.pdf", "u", "2026-10-27"), [])

    def test_sbc_rows_real_items_beat_names_and_cap(self):
        rows = w.sbc_rows(SBC_0917, "u")
        self.assertEqual([(r["itemNo"], r["company"], r["meeting"], r["amount"]) for r in rows],
                         [("L26-302", "현대제철", "2026-09-17", "상한 $400,000,000"), ("S26-027", "현대제철", "2026-09-17", "상한 $900,000,000")])
        self.assertTrue(rows[0]["row"].startswith("61. L26-302 - Port of South Louisiana (Hyundai Steel Project/FastSites Program)"))
        self.assertNotIn("S26-027", rows[0]["row"])            # 다음 안건 번호 앞에서 자름
        self.assertIn("Donaldsonville", rows[1]["row"])
        # 11-18 탐침 17: 실제 PDF를 pypdf로 읽으면 'HYUNDAI- POSCO'처럼 줄바꿈이 끼어 포스코로 잡혔다 — 합작 법인은 현대제철
        self.assertEqual(w.sbc_rows(SBC_0917.replace("HYUNDAI-POSCO", "HYUNDAI- POSCO"), "u")[1]["company"], "현대제철")
        self.assertEqual(w.sbc_rows(SBC_0917.replace("September 17, 2026", ""), "u", "2026-09-17")[0]["meeting"], "2026-09-17")   # 머리에 날짜 없으면 파일 이름 날짜

    def test_first_run_baseline_then_only_new_agenda_alerts(self):
        now = dt.datetime(2026, 10, 10, 7, 0, tzinfo=KST)
        get, calls = fake({"pa1026-1"}, sbc_tr=SBC_TR_HTML.split(f'<a href="{SBC_TR}a_oct_pre.pdf">')[0])
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        sb = [x for x in doc["notices"] if x["source"] == "lasbc"]
        self.assertTrue(sb and all(x.get("baseline") for x in sb))           # 첫 실행은 기준선 — 09-17 현대제철 안건은 목록에만
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("lasbc:")])
        self.assertNotIn("Minutes", " ".join(c for c in calls if "usrfiles" in c))
        # 한 실행 2개: 행정청 게시판(파일 이름 회의일이 늦은 것)부터, 그다음 재무부 화면 맨 아래(최근)
        self.assertEqual([c for c in calls if "usrfiles" in c or "MeetingNotices/422_" in c],
                         [w.LASBC_DOA.split("viewMeetingNotices")[0] + "MeetingNotices/422_09-17-2026%20SBC%20Meeting%20Posted%20Agenda.pdf", f"{SBC_TR}a_sep_post.pdf"])
        self.assertIn("lasbc", doc["seen"])
        # 다음 실행: 10-15 회의 예비 안건이 새로 올라옴 → 출입처 줄 B, 본 안건은 다시 안 받음
        get2, calls2 = fake({"pa1026-1"})
        doc2 = w.run(now + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        got = [c for c in calls2 if "usrfiles" in c or "MeetingNotices/422_" in c]
        self.assertEqual(got, [f"{SBC_TR}a_oct_post.pdf", f"{SBC_TR}a_oct_pre.pdf"])
        ev = {e["id"]: e for e in doc2["events"] if e["id"].startswith("lasbc:")}
        self.assertEqual(sorted(ev), ["lasbc:L26-399:2026-10-15", "lasbc:S26-027:2026-10-15"])
        e = ev["lasbc:L26-399:2026-10-15"]
        self.assertEqual((e["tier"], e["kind"], e["company"], e["state"]), ("B", "주 채권위원회 안건", "현대제철", "루이지애나"))
        self.assertIn("루이지애나 채권위원회 ", e["text"])
        self.assertIn("(2026-10-15 회의) · L26-399 · 금액 상한 $400,000,000 · 안건 줄 「61. L26-399 - Port of South Louisiana (Hyundai Steel Project", e["text"])
        self.assertIn("심의 대상 — 채권 승인·발행 확정 아님, 금액은 상한", e["text"])
        # 셋째 실행: 새 링크 없음 → PDF 안 받음
        get3, calls3 = fake({"pa1026-1"})
        w.run(now + dt.timedelta(days=2), doc2, get=get3, sleep=lambda s: None)
        self.assertFalse([c for c in calls3 if "usrfiles" in c or "MeetingNotices/422_" in c])

    def test_many_old_doa_notices_do_not_push_out_seen_agendas_12_06(self):
        # 12-06: 본 주소 80개 한도 — 행정청 옛 공고가 많으면 재무부 안건 주소가 밀려나 같은 PDF를 다시 받았다
        old = "".join(f'<a href="MeetingNotices/422_{m:02d}-15-{y} SBC Meeting Posted Agenda.pdf">View Notice</a>'
                      for y in range(2015, 2025) for m in range(1, 13))           # 120개
        now = dt.datetime(2026, 10, 10, 7, 0, tzinfo=KST)
        doc, pdfs = None, []
        for day in range(6):
            get, calls = fake({"pa1026-1"}, sbc_doa=old + SBC_DOA_HTML)
            doc = w.run(now + dt.timedelta(days=day), doc, get=get, sleep=lambda s: None)
            pdfs.append([c for c in calls if "usrfiles" in c or "MeetingNotices/422_" in c])
        self.assertTrue(pdfs[0])                       # 첫 실행은 최근 2개를 목록용으로 읽는다
        self.assertEqual(pdfs[2:], [[], [], [], []])   # 그 뒤로는 새 링크가 없으면 PDF를 다시 받지 않는다

    def test_old_meeting_agenda_is_list_only_and_old_doa_notice_not_downloaded(self):
        now = dt.datetime(2026, 11, 18, 7, 0, tzinfo=KST)
        prev = {"seen": {"lasbc": ["x"]}, "notices": [], "events": []}
        get, calls = fake({"pa1026-1"}, sbc_tr=SBC_TR_HTML.split(f'<a href="{SBC_TR}a_oct_pre.pdf">')[0])
        doc = w.run(now, prev, get=get, sleep=lambda s: None)
        self.assertFalse([c for c in calls if "MeetingNotices/422_" in c])        # 09-17 회의 공고는 45일 넘어 받지 않음
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("lasbc:")])   # 09-17 안건(60일 전 회의)은 목록에만
        self.assertTrue([x for x in doc["notices"] if x["id"] == "lasbc:S26-027:2026-09-17"])

    def test_list_failures_are_unconfirmed(self):
        get, _ = fake({"pa1026-1"}, fail=("doa.louisiana.gov", "treasury.la.gov"))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        c = [x for x in doc["checks"] if x["source"] == "루이지애나 채권위원회 안건"][0]
        self.assertEqual(c["status"], "failed")
        self.assertNotIn("lasbc", doc["seen"])                                # 실패한 실행은 기준선이 아니다
        get2, _ = fake({"pa1026-1"}, fail=("treasury.la.gov",))
        c2 = [x for x in w.run(NOW, None, get=get2, sleep=lambda s: None)["checks"] if x["source"] == "루이지애나 채권위원회 안건"][0]
        self.assertEqual(c2["status"], "partial")
        self.assertTrue(c2["error"].startswith("재무부 화면:"))


if __name__ == "__main__":
    unittest.main()
