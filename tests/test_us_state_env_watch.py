"""미국 주 환경청 허가·공고: 11-03 탐침 124~126 실제 응답 글자로 조지아 주간 공고 PDF 항목 나누기(시설·신청 번호·주소·공고 종류·작업·이유·
의견 마감·군), 출입처 이름 규칙(현대트랜시스는 계열사라 뺌), 앨라배마 ADEM·루이지애나 LDEQ 목록, 첫 실행 기준선, 새 PDF 이벤트(신설 낱말 A),
조회 실패는 0이 아니라 미확인."""
import datetime as dt
import json
import html
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_echo  # noqa: E402
import us_spending  # noqa: E402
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


# 12-06 브라우저로 본 브라이언 카운티 군청 문서 목록 HTML 모양(연도 폴더 링크·문서 링크 속성 순서 그대로)
def bc_root(kind, folders):
    return "<ul>" + "".join(f'<li><span class="doc_folder_img default"></span><a id="docfold_321_442_169_{n}" class="content_link" '
                            f'title="Click to open {y} folder" href="/government/board-of-commissioners/{kind}/-folder-{n}#docfold_321_442_169_{n}">{y}</a></li>'
                            for y, n in folders) + "</ul>"


def bc_folder(docs):
    return "<ul>" + "".join(f'<li><img class="thumb_img" alt="application/pdf" src="/DefaultContent/Default/_gfx/document_icons/pdf.png">'
                            f'<a class="content_link" aria-label="Click to download {t} PDF file" title="Click to download {t} PDF file" target="_blank" '
                            f'rel="noopener" href="/home/showpublisheddocument/{i}{v}">{t}</a></li>' for i, v, t in docs) + "</ul>"


BC_AGENDAS = [("16014", "/639316428253670000", "December 1, 2026 Agenda"), ("15960", "/639299205754470000", "November 10, 2026 Agenda "),
              ("15948", "/639293978574330000", "November 17-18, 2026 Workshop Agenda"), ("15401", "/639106355227170000", "April 2, 2026 Agenda - Special Called Meeting")]
BC_MINUTES = [("16000", "", "October 13, 2026 Regular Meeting Minutes"), ("15998", "", "October 6, 2026 Pre-Agenda Meeting Minutes")]
# 2025-08-12 안건(검색 색인 글자)·2024-06-25 특별 회의록·2025 하수 협약 기사 모양의 줄
BC_TEXTS = {"16058": ("TENTATIVE AGENDA December 8, 2026 Aaron Kappler – County Attorney 1. Execute HMGMA Indemnification Agreement and Monitoring "
                      "Station MOU 2. Execute GDOT Genesis Drive Lighting Agreement"),
            "16014": "Approval of Consent Agenda 1. Jernigan Road Improvements CO #3 2. Senior Management 401 A Plan Funding",
            "16000": ("the project has agreed to the creation of Division IIA to accelerate the delivery date of the 2.0 MG Elevated Storage Tank. "
                      "Hyundai Motor Group Metaplant America (HMGMA) has agreed to pay for half of the cost, $1,250,000.")}


# 12-06 브라우저로 본 어센션 IDB 회의 화면 줄 모양(취소된 회의는 링크 없음)
ASC_UP = "https://ascensionedc.com/wp-content/uploads/"
ASC_HTML = ("<ul>\n<li>IDB Meeting March 5, 2026 (CANCELLED)</li>\n"
            f'<li><a href="{ASC_UP}2026/03/IDB-Agenda-3.24.26.pdf">IDB Meeting March 24, 2026</a></li>\n'
            f'<li><a href="{ASC_UP}2026/09/IDB-Agenda-10.1.26.pdf" target="_blank" rel="noopener">IDB Meeting October 1, 2026</a></li>\n'
            "<li>IDB Meeting November 5, 2026 (CANCELLED)</li>\n</ul>")
# 2026-03-24 안건 9번 줄(검색 색인 글자)에 사업 이름을 붙인 모양 — 회사 이름·금액 부분은 시험용으로 만든 줄
ASC_TEXTS = {"IDB-Agenda-12.10.26": ("9. A Resolution authorizing the Industrial Development Board of the Parish of Ascension, Louisiana, Inc. to proceed, "
                                     "subject to certain conditions, with (i) a payment in lieu of tax agreement, and agreement to issue bonds in an amount "
                                     "not to exceed $5,800,000,000 for the HPLS project and (ii) a Cooperative Endeavor Agreement"),
             "IDB-Agenda-10.1.26": "8. Current Agreements Report 9. Adjourn"}


# 12-06 브라우저로 본 테네시 감사원 일정 달력·기금위 회의 화면 HTML 모양
TN_DAM = "/content/dam/cot/tsfb/documents/"


def tn_cal(days):
    return "".join(f'<article aria-label="State Funding Board Meeting Event"><div class="padded"><h2>'
                   f'<a href="/office-functions/sgf/sgf-calendar/{d}/state-funding-board-meeting.html">State Funding Board Meeting</a></h2>'
                   f'<a href="/office-functions/sgf/sgf-calendar/{d}/state-funding-board-meeting.html">View Event</a></div></article>' for d in days)


def tn_event(stamp):
    return (f'<p><a href="{TN_DAM}agendas/2026/SFBAgenda{stamp}.pdf" class="button" target="_blank">Agenda</a></p>'
            f'<p><a href="{TN_DAM}agendas/2026/SFBNoticeofMeeting{stamp}.pdf" class="button" target="_blank">Meeting Notice</a></p>'
            f'<p><a href="{TN_DAM}meeting-packets/2026/SFBMeetingPacket{stamp}.pdf" class="button" target="_blank">Meeting Packet</a></p>')


# 2026-02-23 회의 공고(검색 색인 글자) 모양 — 사업 줄 머리 '•'
TN_KZ = ("3. Report from the Department of Economic and Community Development for consideration and approval of funding for the following "
         "FastTrack projects: • Alu Materials America Inc and Alutec Co LTD – Halls (Lauderdale County) FastTrack Job Training Assistance Grant $1,000,000 "
         "• Korea Zinc Company, Limited and CRUCIBLE METALS, LLC – Clarksville (Montgomery County) FastTrack Job Training Assistance Grant $2,400,000 "
         "• Korea Zinc Company, Limited and CRUCIBLE METALS, LLC – Clarksville (Montgomery County) and Gordonsville (Smith County) FastTrack "
         "Economic Development Grant $45,000,000 • Consideration and approval of revisions to State Funding Board Guidelines")
TN_TEXTS = {"SFBAgenda2026.11.23": "Company Location FastTrack Grant Type Amount Durable Products LLC Crossville Economic Development $900,000",
            "SFBNoticeofMeeting2026.11.23": "Company Location FastTrack Grant Type Amount Durable Products LLC Crossville Economic Development $900,000",
            "SFBAgenda2026.12.14": TN_KZ, "SFBNoticeofMeeting2026.12.14": TN_KZ}


# 12-06 브라우저로 본 TDEC 공고 화면 HTML 모양(날짜 머리 + 목록, 수질은 하위 목록에 링크)
TDEC_AIR = ('<div class="tn-rte"><p><strong>December 3, 2026</strong></p><ul><li>Air Pollution Control Construction Permit Application for the '
            'following facility: The applicant is Jones Bros. Contractors, LLC with a mailing address of 1010 Pleasant Grove Place, Mount Juliet, TN 37122. '
            '<a title="View the Jones Bros. Contractors, LLC Public Notice." href="/content/dam/tn/environment/air/documents/publicnotices/'
            'apc_ppo-jones-bros-contractors-600194-20261203.pdf" target="_blank"><span class="icon-link-ext">View the Jones Bros. Contractors, LLC</span> '
            'Public Notice.</a></li></ul></div>')
TDEC_WATER = ('<p><strong>October 13, 2026</strong></p><ul><li><a title="Notice Requesting Public Comments on Draft Permit Actions" '
              'href="/content/dam/tn/environment/water/water-public-notices/ppo_water_2026-10-13-npdes-mmxxvi-041.pdf">MMXXVI-041</a> -Notice Requesting '
              'Public Comments on Draft Permit Actions</li><li>NRS26.194 – Crucible Metals, LLC proposes unavoidable permanent impacts to 21.5 linear feet '
              'of stream (encapsulation) and fill of 2.08 acres of  wetlands for the constructing of new smelting and refining facility in Montgomery County, '
              'Lake Barkley Watershed.<ul><li><a title="Notice of Public Hearing for Draft Aquatic Resource Alteration Permit NRS26.194 Crucible Metals LLC" '
              'href="/content/dam/tn/environment/water/water-public-notices/ppo_water_2026-10-13-nru-arap-nrs26.194-noph.pdf">NRS26.194 Notice of Public '
              'Hearing</a></li></ul></li></ul>')


# 12-06 브라우저로 본 LED 뉴스 화면 HTML의 __NEXT_DATA__ 글 목록 모양(따옴표가 \"로 이스케이프된 문자열 안)
def led_post(day, slug, title):
    return (f'{{\\"__typename\\":\\"Post\\",\\"contentTypeName\\":\\"post\\",\\"dateGmt\\":\\"{day}T12:43:05\\",\\"id\\":\\"cG9zdA==\\",'
            f'\\"slug\\":\\"{slug}\\",\\"privacy\\":{{\\"__typename\\":\\"Privacy\\",\\"passwordProtection\\":false}},'
            f'\\"uri\\":\\"/news/{slug}\\",\\"title\\":\\"{title}\\",\\"content\\":\\"\\\\u003cp\\\\u003e BOGALUSA, La. –\\"}}')


LED_HTML = ('<script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"apollo":"'
            + led_post("2026-12-04", "hughes-machine-shop-invests-2-85-million", "Hughes Machine Shop Invests $2.85 Million to Expand Precision Manufacturing in Bogalusa")
            + led_post("2026-08-18", "momentum-in-action-hyundai-steel-opportunity-takes-shape", "Momentum in Action: Hyundai Steel Opportunity Takes Shape")
            + '"}}}</script>')


# 12-06 브라우저로 본 Made in Alabama 소식 목록 HTML 모양(제목 h2 링크 뒤 날짜 p)
def al_item(slug, ym, title, day):
    return (f'<div class="fw-recent-news__item is-layout-constrained"><p class="fw-recent-news__category"> <a href="https://www.madeinalabama.com/category/manufacturing/">'
            f'Manufacturing</a></p><h2 class="wp-block-heading"> <a href="https://www.madeinalabama.com/{ym}/{slug}/"> {title} </a></h2>'
            f'<p class="has-tiny-font-size" style="text-transform: uppercase">{day}</p></div>'
            f'<a href="https://www.madeinalabama.com/{ym}/{slug}/">Read story</a>')


AL_HTML = (al_item("niron-magnetics-announces-1-8b-investment", "2026/11", "Niron Magnetics announces $1.8B investment in Alabama, creating 700 jobs", "November 18, 2026")
           + al_item("hyundai-motor-manufacturing-officials-celebrate-major-expansion", "2026/10", "Hyundai Motor Manufacturing, officials celebrate major expansion", "October 28, 2026"))


# 12-06 브라우저로 본 조지아 주지사 보도자료 목록 HTML 모양(teaser 링크 안 h2 제목)
def ga_item(day, slug, title, desc):
    return (f'<div class="contextual-region news-teaser"> <a href="/press-releases/{day}/{slug}" class="global-teaser global-teaser--no-image news-teaser--no-image">'
            f' <span class="global-teaser__content"> <h2 class="global-teaser__title"> {title} </h2> <div class="global-teaser__description">{desc}</div></span></a></div>')


GA_HTML = ('<script type="application/ld+json">{"@type": "ListItem", "position": 5, "url": "https://gov.georgia.gov/press-releases/2026-11-17/gov-kemp-hdi"}</script>'
           + ga_item("2026-11-17", "gov-kemp-hdi-america-invests-47-million-candler-county", "Gov. Kemp: HDI America Invests $47 Million in Candler County", "November 17, 2026")
           + ga_item("2026-10-02", "gov-kemp-hanwha-qcells-expands-cartersville", "Gov. Kemp: Hanwha Qcells Expands Cartersville Solar Campus", "October 2, 2026"))


# 12-06 브라우저로 본 TNECD 소식 목록 HTML 모양(엘리멘터 loop-item: 주소·지역·날짜·제목 칸·요약)
def tn_ecd_item(slug, day, title):
    return (f'<div data-elementor-type="loop-item" data-elementor-id="123471" class="elementor e-loop-item"> <a class="elementor-element e-con" '
            f'href="https://tnecd.com/news/{slug}/"> <div class="e-con-inner"><a href="https://tnecd.com/news/{slug}/"><img src="x.jpg"></a>'
            f'<div class="elementor-widget-text">General</div><div>Middle Tennessee</div><div>{day}</div>'
            f'<div class="elementor-element elementor-page-title elementor-widget-heading" data-widget_type="theme-post-title.default"> '
            f'<h3 class="elementor-heading-title">{title}</h3></div><p>Tennessee Gov. Bill Lee … announced today …</p> Read More </div></a></div>')


TN_ECD_HTML = ("<html>" + tn_ecd_item("c-wood-lumber-to-expand-wood-drying-presence-in-wayne-county", "November 24, 2026",
                                      "C-Wood Lumber to Expand Wood Drying Presence in Wayne County")
               + tn_ecd_item("lg-chem-to-expand-clarksville-cathode-plant", "September 30, 2026", "LG Chem to Expand Clarksville Cathode Plant") + "</html>")


# 12-06 브라우저로 본 루이지애나 연안관리국(DCE) 공고 화면 모양(접힌 칸 단추·단락·링크 속성 순서 그대로)
def lacup_p(no, applicant, did, title, parish, day, until, kind="P"):
    head = (f'<a href="https://sonlite.dnr.state.la.us/ords/f?p=129:570:::::P570_CUP_NUM,P570_SHOW_APPL_EMAIL:{no},N" target="_blank" rel="noopener noreferrer">'
            f'<strong>{no}</strong></a><strong>, </strong>{applicant}, ') if kind == "P" else (
            f'<a href="https://sonlite.dnr.state.la.us/ords/apex/r/sonris_pub/permittrak/consistency-information?p20_consistency_num={no}" target="_blank" '
            f'rel="noopener noreferrer"><strong>{no}</strong></a> {applicant}<strong>, </strong>')
    return (f'<p>{head}<a href="https://sonlite.dnr.state.la.us/dnrservices/redirectUrl.jsp?dID={did}" target="_blank" rel="noopener noreferrer">{title}</a>, '
            f'<strong>{parish}</strong>, Notice Date <strong>{day}</strong>, <a href="mailto:x@la.gov">submit comments</a> until <strong>{until}</strong>.</p>\n')


def lacup_sec(head, body):
    return (f'<div class="clps" data-cui>\r\n  <button class="clps-trigger chevron">{head}</button>\r\n  <div class="clps-body">\r\n    {body or "<p>None</p>"}\r\n'
            '  </div>\r\n</div>\r\n')


LACUP_CUP = (lacup_p("P20260983", "Warren Paving, Inc.", 23531582, "Warren Paving Houma 2 Yard Maintenance Dredging", "Terrebonne Parish", "12/02/2026", "12/27/2026")
             + lacup_p("P20260990", "Port of South Louisiana", 23533001, "Ascension RiverPlex Megadoc - Construct Deep-Water Dock", "Ascension Parish", "12/04/2026", "12/29/2026")
             + lacup_p("P20260901", "Hyundai of Houma", 23500001, "Dealership Parking Lot Fill", "Terrebonne Parish", "11/20/2026", "12/15/2026")
             + lacup_p("P20260700", "Lotte Chemical Louisiana LLC", 23400001, "Westlake Pipeline Maintenance", "Calcasieu Parish", "10/01/2026", "10/26/2026"))
LACUP_HTML = ('<div class="inner wysi">' + lacup_sec("Coastal Use Permit", LACUP_CUP)
              + lacup_sec("Consistency", lacup_p("C20260180", "NOAA", 23525590, "Raccoon Island Restoration Project", "Terrebonne Parish", "11/23/2026", "12/08/2026", kind="C"))
              + lacup_sec("Compliance", "") + lacup_sec("Public Hearings", "") + "</div>")


# 12-06 브라우저로 본 미 공병대 뉴올리언스 지구 공고 목록·공고 글 모양
MVN_ART_URL = "https://www.mvn.usace.army.mil/Missions/Regulatory/Public-Notices/Article/{aid}/{slug}/"


def mvn_li(aid, no, day, exp, summary):
    return (f'<li>\r\n<div class="row"><div class="col-md-12"><div class="desc">\r\n<time class="calendar" pubdate datetime="{day}">\r\n'
            f'<strong class="day"> 1</strong></time>\r\n<h3>\r\n<a class="title" href=\'{MVN_ART_URL.format(aid=aid, slug=no.lower())}\' >{no}</a> \r\n</h3>\r\n'
            f'<p class="standout">Expiration date: {exp}</p>\r\n\r\n{summary}\r\n<p>\r\n<div class="attachments">\r\n<div class="attachment">'
            f"<a href='https://usace.contentdm.oclc.org/utils/getfile/collection/p16021coll15/id/1' target=\"_blank\">Public notice and drawings</a></div></div>\r\n</p>"
            '</div></div></div>\r\n</li>')


MVN_LIST_HTML = ('<div class="pagination"><ul><li class="page-item"><a href="?Page=2">2</a></li></ul></div><ul>'
                 + mvn_li(4661000, "MVN-2025-00371-CF", "12/1/2026", "12/31/2026", "Construct a multi-use deep-water dock on the Mississippi River.")
                 + mvn_li(4655987, "MVN-2015-01826-CF", "11/30/2026", "12/20/2026", "Dredge the Amite River near the confluence of Lake Maurepas.")
                 + mvn_li(4600000, "MVN-2024-00100-EPP", "9/1/2026", "10/1/2026", "Fill wetlands for a warehouse.") + "</ul>")
MVN_BODIES = {
    4661000: ("APPLICANT: Port of South Louisiana<br />1720 LA-44<br />Reserve, LA 70084</p>\r\n<p>LOCATION OF WORK: Mississippi River near mile 185, "
              "westbank, Ascension Parish, Louisiana.</p>\r\n<p>DESCRIPTION OF WORK: The applicant requests authorization to construct the Ascension "
              "RiverPlex Megadoc, a multi-use deep-water dock to accommodate steel and materials shipments to the Hyundai-POSCO Louisiana Steel "
              "facility.</p>"),
    4655987: ("APPLICANT: Randy Delatte<br />Livingston Parish<br />Livingston, LA 70754</p>\r\n<p>LOCATION OF WORK: Amite River and Lake Maurepas."
              "</p>\r\n<p>DESCRIPTION OF WORK: The applicant requests authorization to dredge the Amite River.</p>"),
}


def mvn_article(aid):
    return (f'<div class="body">\r\n<div class="da_black" itemprop="articleBody">\r\n<p>{MVN_BODIES[aid]}\r\n<p>&nbsp;</p>\r\n<br />\r\n</div>\r\n'
            '<div class="related"><span class="subtitle">Related Story:</span></div></div>')


# 12-07 브라우저로 본 앨라배마·테네시 WARN 표 모양(머리 칸 그대로). 조지아는 한국에서 막혀 모양 미확인 — 가짜 머리 칸
def warn_table(head, rows):
    th = "".join(f"<th>{h}</th>" for h in head)
    return ("<table class=\"warn\"><thead><tr>" + th + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>")


AL_WARN_HTML = "<h1>WARN List</h1>" + warn_table(
    ["Closing or Layoff", "Initial Report Date", "Planned Starting Date", "Company", "City", "Planned # of Affected Employees"],
    [["Layoff", "11/20/2026", "01/19/2027", "Hyundai Mobis Alabama, LLC", "Montgomery", "120"],
     ["Closure", "11/06/2026", "01/05/2027", "Children&#8217;s Place Distribution", "Fort Payne", "593"],
     ["Layoff", "06/01/2026", "08/01/2026", "Hyundai WIA Alabama", "Montgomery", "80"]])
TN_WARN_HTML = ("<h2>2026 WARN Notices</h2>" + warn_table(
    ["Date of Posting", "Company", "County", "Affected Workers", "Closure/Layoff Date", "Notice/Type"],
    [["12/1/2026", "Genera Energy INC", "Monroe", "177", "Conditional", "#202600015"],
     ["11/30/2026", "Hankook Tire Manufacturing Tennessee, LP", "Montgomery", "210", "1-31-2027", "#202600016"]])
    + "<p><strong>Date Notice Posted:</strong> 1/2/2024 | <strong>Company:</strong> GH Armor Systems | <strong>County:</strong> Stewart</p>")


# 12-07 브라우저로 본 캘리포니아 EDD 'Latest WARN report' 엑셀 모양: 시트1 안내, 시트3 'Detailed WARN Report' — 1행 설명, 2행 머리 칸(줄바꿈 들어감),
# 날짜는 엑셀 일련번호, 글은 공유 문자열(sharedStrings)
def ca_xlsx(rows):
    import io as _io, zipfile as _zf
    strs, idx = [], {}

    def sid(v):
        if v not in idx:
            idx[v] = len(strs)
            strs.append(v)
        return idx[v]

    def cell(ref, v):
        if isinstance(v, (int, float)):
            return f'<c r="{ref}"><v>{v}</v></c>'
        return f'<c r="{ref}" t="s"><v>{sid(v)}</v></c>'

    def sheet(table):
        out = []
        for i, r in enumerate(table, 1):
            out.append(f'<row r="{i}">' + "".join(cell(f"{chr(65 + j)}{i}", v) for j, v in enumerate(r) if v != "") + "</row>")
        return '<worksheet xmlns="x"><sheetData>' + "".join(out) + "</sheetData></worksheet>"

    head = ["County/Parish", "Notice\r\nDate", "Processed\r\nDate", "Effective \r\nDate", "Company", "Layoff/\r\nClosure", "No. Of\r\nEmployees", "Address", "Related Industry"]
    s1 = sheet([["This worksheet contains 5 sheets."], ["WARN Report Index"]])
    s3 = sheet([["WARN REPORT - 07/01/26 to 12/02/2026"], head] + rows)
    buf = _io.BytesIO()
    with _zf.ZipFile(buf, "w", _zf.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", s1)
        z.writestr("xl/worksheets/sheet3.xml", s3)
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="x">' + "".join(f"<si><t>{html.escape(v)}</t></si>" for v in strs) + "</sst>")
    return buf.getvalue()


CA_WARN_XLSX = ca_xlsx([
    ["Orange County", 46355, 46356, 46416, "Hanwha Q CELLS America Inc.", "Layoff Permanent", 64, "400 Spectrum Center Dr  Irvine CA 92618", "33 Manufacturing"],
    ["San Mateo County", 46199, 46204, 46232, "Genentech, Inc.", "Layoff Permanent", 103, "1 DNA Way  South San Francisco CA 94080", "54 Professional"],
    ["Orange County", 46203, 46204, 46266, "Kia America, Inc.", "Layoff Permanent", 52, "111 Peters Canyon Rd  Irvine CA 92606", "42 Wholesale"]])


def bc_pdf_text(content):
    return BC_TEXTS.get(content.decode().split("bc:", 1)[1], "")


# 버지니아 해양자원위원회(VMRC, 12-07). 일정 화면 링크는 역슬래시·%5C로 적힌다(calendar.shtm 실제 링크 모양).
# 공고·안건 본문은 형식 예시(신청인 머리 'VMRC #번호, 이름.' + 본문 단락, 안건 '2C. 이름, #번호, requests …') — 실제 LS GreenLink 공고가 아니다.
VMRC_ROBOTS = "User-agent: *\nDisallow: /cgi-bin/\n"
VMRC_CAL_HTML = ('<ul><li>Nov 2026 – <a href="\\Notices\\2026\\HM_PN_11-17-2026.shtm">Habitat Notice</a></li>'
                 '<li><a href="https://mrc.virginia.gov/%5CCommission_Agendas%5Cca20261117.shtm">VMRC Final Agenda</a></li>'
                 '<li><a href="\\Commission_Briefing_Packets\\2026\\2026-11-17-Briefing-Packet.pdf">VMRC Briefing Packet</a></li>'
                 '<li>Oct 2026 – <a href="https://mrc.virginia.gov/%5CCommission_Minutes%5CVMRC_FINAL_minutes_10-27-2026.pdf">VMRC Final Minutes</a></li>'
                 '<li>Jun 2026 – <a href="\\Notices\\2026\\HM_PN_06-23-2026.shtm">Habitat Notice</a></li></ul>')
VMRC_PLAIN = ('<p><strong>VMRC #2025-2641, Colonial Pipeline Company.</strong></p><p>Pursuant to Chapter 12 of Title 28.2 of the Code of Virginia, '
              'you are hereby notified that a public hearing will be held to consider an application to perform ongoing maintenance of an existing pipeline.</p>')
VMRC_NOTICE = ('<p><strong>VMRC #2026-1580, LS GreenLink USA, Inc.</strong></p><p>Pursuant to Chapter 12 of Title 28.2 of the Code of Virginia, you are hereby '
               'notified that a public hearing will be held to consider an application to construct a 1,200-foot by 80-foot open-pile pier and to dredge '
               '45,000 cubic yards of state-owned submerged land along the Southern Branch of the Elizabeth River in the City of Chesapeake.</p>' + VMRC_PLAIN)
VMRC_AGENDA = ('<ol><li>2C. LS GREENLINK USA, INC., #26-1580, requests authorization to construct a 1,200-foot by 80-foot open-pile pier along the Southern '
               'Branch of the Elizabeth River in Chesapeake. This project requires a VMRC Subaqueous permit.</li>'
               '<li>2D. KINDER MORGAN, #24-1931, requests authorization to dredge in Chesapeake.</li></ol>')
# 버지니아 경제개발청(VEDP) 보도자료 목록(12-07) — 첫 두 줄은 2025-12 실제 발표 제목(vedp.org/news-releases), 링크 모양은 실제 주소(press-release/2025-12/…)
VAEDP_HTML = ('<div class="views-row"><span class="date">12.12.2025</span><a href="/press-release/2025-12/ls-cable-system-chesapeake">'
              '<h3>LS Cable &amp; System USA Announces $689 Million Investment in Chesapeake</h3></a>'
              '<p>Project is expected to be the largest capital investment in the history of the Hampton Roads region</p></div>'
              '<div class="views-row"><span class="date">12.10.2025</span><a href="https://www.vedp.org/press-release/2025-12/eaton-henrico">'
              '<h3>Eaton Expands with Over $50 Million Investment in Henrico County</h3></a></div>')
# 테네시 몽고메리 카운티 의회 안건 화면(12-07) — 링크 모양은 실제(mcgtn.org·montgomerytn.gov 두 주소가 섞임). 안건 본문은 형식 예시(실제 결의안 아님)
TNMC_HTML = "".join(f'<li>{m.title()} ( <a href="https://{"montgomerytn.gov" if m in ("apr", "may") else "mcgtn.org"}/storage/departments/commission/'
                    f'agendas-and-resolutions/2026/{m}-informal.pdf">Informal</a> | <a href="https://mcgtn.org/storage/departments/commission/'
                    f'agendas-and-resolutions/2026/{m}-formal.pdf">Formal</a> )</li>'
                    for m in ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))


def fake(pdfs, adem=ADEM_HTML, ldeq=LDEQ_HTML, fail=(), gap=None, laci_page=LACI_PAGE_HTML, sbc_doa=SBC_DOA_HTML, sbc_tr=SBC_TR_HTML,
         posl=POSL_HTML, bc_agendas=BC_AGENDAS, bc_minutes=BC_MINUTES, asc=ASC_HTML, tn_days=("2026/11/9", "2026/11/23"),
         tdec_air=TDEC_AIR, tdec_water=TDEC_WATER, led=LED_HTML, al=AL_HTML, ga=GA_HTML, tnecd=TN_ECD_HTML,
         lacup=LACUP_HTML, mvn=MVN_LIST_HTML, mvn_fail=(), alwarn=AL_WARN_HTML, tnwarn=TN_WARN_HTML, gawarn="<div>WARN</div>", cawarn=CA_WARN_XLSX,
         vawarn=None, vmrc_robots=VMRC_ROBOTS, vmrc_cal=VMRC_CAL_HTML, vmrc_docs=None,
         vaedp_robots=VMRC_ROBOTS, vaedp=VAEDP_HTML, tnmc_robots=VMRC_ROBOTS, tnmc_docs=None, echo=None, echo_robots="User-agent: *\nDisallow: /cgi-bin/\n", echo_dfr=None, usasp=None,
         echo_cases=None):   # vawarn: 12-07 버지니아 WARN은 뺐다(robots.txt가 AI 수집기를 막음) — 인자만 남김
    calls = []
    gap = gap or {"Hyundai": GAP_HYUNDAI, "Hanwha": GAP_HANWHA}

    def get(url, headers=None, timeout=None, params=None, stream=False):
        calls.append(url + (f"?Name={params['Name']}" if params and "Name" in params else f"?p_fn={params['p_fn']}" if params and "p_fn" in params else ""))
        if any(f in url for f in fail):
            raise type("ConnectTimeout", (Exception,), {})("x")
        if url == "https://echo.epa.gov/robots.txt":     # 12-17 ECHO 주간 내려받기(echo.epa.gov) — 같은 robots 글을 쓴다
            return echo_robots if isinstance(echo_robots, R) else R(200, echo_robots)
        if url == us_echo.CASES:
            data, etag = cases_zip(echo_cases)
            if (headers or {}).get("If-None-Match") == f'"{etag}"':
                return ZipResp(b"", etag, 304)
            return ZipResp(data, etag)
        if url == us_echo.EXPORTER:
            data, etag = exporter_zip([f for rows in (echo or {}).values() for f in rows])
            if (headers or {}).get("If-None-Match") == f'"{etag}"':
                return ZipResp(b"", etag, 304)
            return ZipResp(data, etag)
        if url == us_spending.TX:   # 12-08 연방 지출: POST 본문(params['json'])의 이름·형식 코드 첫 값으로 거래 줄
            b = json.loads(params["json"])
            rows = (usasp or {}).get((b["filters"]["recipient_search_text"][0], b["filters"]["award_type_codes"][0]), [])
            return R(200, json.dumps({"results": rows, "page_metadata": {"hasNext": False}, "messages": []}))
        if url.startswith(us_echo.ECHO):   # 12-08 EPA ECHO: 낱말 → 시설 줄(가짜 질의 번호는 낱말)
            if url.endswith("/robots.txt"):
                return echo_robots if isinstance(echo_robots, R) else R(200, echo_robots)
            if url == us_echo.FACILITIES:
                facs = (echo or {}).get(params["p_fn"], [])
                return R(200, json.dumps({"Results": {"Message": "Success", "QueryRows": str(len(facs)), "QueryID": params["p_fn"] if facs else None}}))
            if url == us_echo.QID:
                return R(200, json.dumps({"Results": {"Facilities": (echo or {}).get(params["qid"], [])}}))
            if url == us_echo.DFR:
                return R(200, json.dumps({"Results": (echo_dfr or {}).get(params["p_id"], {"Message": "Success"})}))
            return R(404)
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
        if url == w.BC_ROOT.format(kind="agendas"):
            return R(200, bc_root("agendas", [("2026", 323), ("2025", 306)]))
        if url == w.BC_ROOT.format(kind="minutes"):
            return R(200, bc_root("minutes", [("2026", 329), ("2025", 315)]))
        if url.endswith("/agendas/-folder-323"):
            return R(200, bc_folder(bc_agendas))
        if url.endswith("/minutes/-folder-329"):
            return R(200, bc_folder(bc_minutes))
        if url == w.TN_ECD:
            return R(200, tnecd)
        if url == w.TNMC_SITE + "/robots.txt":
            return tnmc_robots if isinstance(tnmc_robots, R) else R(200, tnmc_robots)
        if url == w.TNMC_PAGE:
            return R(200, TNMC_HTML)
        if "/agendas-and-resolutions/" in url:
            name = url.rsplit("/", 1)[1].rsplit(".", 1)[0]
            return R(200, content=f"%PDF-tnmc:{name}:{(tnmc_docs or {}).get(name, '')[:0]}{len((tnmc_docs or {}).get(name, ''))}".encode(),
                     ctype="application/pdf") if name in (tnmc_docs or {}) else R(404)
        if url == w.VAEDP_SITE + "/robots.txt":
            return vaedp_robots if isinstance(vaedp_robots, R) else R(200, vaedp_robots)
        if url == w.VAEDP_LIST:
            return R(200, vaedp)
        if url == w.VMRC_SITE + "/robots.txt":
            return vmrc_robots if isinstance(vmrc_robots, R) else R(200, vmrc_robots)
        if url == w.VMRC_CAL:
            return R(200, vmrc_cal)
        if url.startswith(w.VMRC_SITE + "/"):
            name = url.rsplit("/", 1)[1]
            if name.endswith(".pdf"):
                return R(200, content=b"%PDF-vmrc:" + name.encode(), ctype="application/pdf")
            return R(200, (vmrc_docs or {}).get(name, VMRC_PLAIN))
        for k, _, u, _ in w.WARN_PAGES:
            if url == u:
                page = {"alwarn": alwarn, "tnwarn": tnwarn, "cawarn": cawarn}.get(k, gawarn)   # 탐색 원천(12-07 테스트에서 붙이는 가상 주)은 gawarn 인자
                if isinstance(page, bytes):
                    return R(200, "", page, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                return R(403, "denied") if page is None else page if isinstance(page, R) else R(200, page)
        if url == w.LACUP_PAGE:
            return lacup if isinstance(lacup, R) else R(200, lacup)
        if url == w.MVN_LIST:
            return mvn if isinstance(mvn, R) else R(200, mvn)
        if "/Public-Notices/Article/" in url:
            aid = int(url.split("/Article/")[1].split("/")[0])
            return R(500) if aid in mvn_fail else R(200, mvn_article(aid)) if aid in MVN_BODIES else R(404)
        if url.startswith("https://gov.georgia.gov/press-releases/"):
            return R(200, ga)
        if url == w.AL_NEWS:
            return R(200, al)
        if url == w.LED_NEWS:
            return R(200, led)
        if url == w.TDEC_PAGES[0][2]:
            return R(200, tdec_air)
        if url == w.TDEC_PAGES[1][2]:
            return R(200, tdec_water)
        if url.startswith(w.TN_SITE + "/office-functions/sgf/sgf-calendar."):
            ym = url.rsplit("calendar.", 1)[1][:7].replace("-", "/")
            return R(200, tn_cal([d for d in tn_days if d.startswith(ym.split("/")[0] + "/" + str(int(ym.split("/")[1])) + "/")]))
        if "/state-funding-board-meeting.html" in url:
            y, mo, d = url.split("/sgf-calendar/")[1].split("/")[:3]
            return R(200, tn_event(f"{y}.{int(mo):02d}.{int(d):02d}"))
        if url.startswith(w.TN_SITE + TN_DAM):
            return R(200, content=("%PDF-tn:" + url.rsplit("/", 1)[1].rsplit(".", 1)[0]).encode(), ctype="application/pdf")
        if url == w.ASC_PAGE:
            return R(200, asc)
        if url.startswith(ASC_UP):
            return R(200, content=("%PDF-asc:" + url.rsplit("/", 1)[1].rsplit(".", 1)[0]).encode(), ctype="application/pdf")
        if "/home/showpublisheddocument/" in url:
            return R(200, content=("%PDF-bc:" + url.split("/home/showpublisheddocument/")[1].split("/")[0]).encode(), ctype="application/pdf")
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


# 12-20: writestr(이름)은 항목 시각을 지금 시각(초)으로 적는다 — 두 번 만든 zip이 초 경계를 넘으면 바이트·ETag가 달라
# '파일 그대로(304)' 시험이 가끔 200으로 떨어졌다(전체 실행에서 test_slow_sources_once_a_day_and_exporter_unchanged_12_17 간헐 실패). 시각을 고정한다
ZIP_TIME = (2026, 12, 13, 5, 36, 12)


def exporter_zip(facs):
    """12-17: ECHO 주간 내려받기(echo_exporter.zip) 꼴 — 웹 서비스 칸 이름 시설 줄을 내려받기 칸 이름 CSV로."""
    import csv
    import hashlib
    import io
    import zipfile
    cols = list(dict.fromkeys(us_echo.EXPORTER_COLS.values()))
    back = {v: k for k, v in us_echo.EXPORTER_COLS.items()}
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(cols)
    seen = set()
    for f in facs:
        if f["RegistryID"] in seen:
            continue
        seen.add(f["RegistryID"])
        wr.writerow([f.get(back[c], "") for c in cols])
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(zipfile.ZipInfo("ECHO_EXPORTER.csv", ZIP_TIME), buf.getvalue())
    data = out.getvalue()
    return data, hashlib.sha1(data).hexdigest()[:12]


CASE_COLS = {
    "CASE_DEFENDANTS.csv": ["ACTIVITY_ID", "CASE_NUMBER", "DEFENDANT_NAME", "NAMED_IN_COMPLAINT_FLAG", "NAMED_IN_SETTLEMENT_FLAG"],
    "CASE_FACILITIES.csv": ["ACTIVITY_ID", "CASE_NUMBER", "REGISTRY_ID", "FACILITY_NAME", "LOCATION_ADDRESS", "CITY", "STATE_CODE", "ZIP",
                            "PRIMARY_SIC_CODE", "PRIMARY_NAICS_CODE"],
    "CASE_ENFORCEMENTS.csv": ["ACTIVITY_ID", "ACTIVITY_NAME", "STATE_CODE", "REGION_CODE", "FISCAL_YEAR", "CASE_NUMBER", "CASE_NAME", "ACTIVITY_TYPE_CODE",
                              "ACTIVITY_TYPE_DESC", "ACTIVITY_STATUS_CODE", "ACTIVITY_STATUS_DESC", "ACTIVITY_STATUS_DATE", "LEAD", "CASE_STATUS_DATE",
                              "DOJ_DOCKET_NMBR", "ENF_OUTCOME_CODE", "ENF_OUTCOME_DESC", "TOTAL_PENALTY_ASSESSED_AMT", "TOTAL_COST_RECOVERY_AMT",
                              "TOTAL_COMP_ACTION_AMT", "HQ_DIVISION", "BRANCH", "VOLUNTARY_SELF_DISCLOSURE_FLAG", "MULTIMEDIA_FLAG", "ENF_SUMMARY_TEXT"],
    "CASE_ENFORCEMENT_CONCLUSIONS.csv": ["ACTIVITY_ID", "CASE_NUMBER", "ENF_CONCLUSION_ID", "ENF_CONCLUSION_NMBR", "ENF_CONCLUSION_ACTION_CODE",
                                         "ENF_CONCLUSION_NAME", "SETTLEMENT_LODGED_DATE", "SETTLEMENT_ENTERED_DATE", "SETTLEMENT_FY", "PRIMARY_LAW",
                                         "REGION_CODE", "ACTIVITY_TYPE_CODE", "FED_PENALTY_ASSESSED_AMT", "STATE_LOCAL_PENALTY_AMT", "SEP_AMT",
                                         "COMPLIANCE_ACTION_COST", "COST_RECOVERY_AWARDED_AMT"]}


def cases_zip(tables=None):
    """12-17: EPA 연방 집행 사건 내려받기(case_downloads.zip) 꼴 — 표 이름 → [칸 이름: 값 사전]."""
    import csv
    import hashlib
    import io
    import zipfile
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, cols in CASE_COLS.items():
            buf = io.StringIO()
            wr = csv.writer(buf)
            wr.writerow(cols)
            for row in (tables or {}).get(name, []):
                wr.writerow([row.get(c, "") for c in cols])
            z.writestr(zipfile.ZipInfo(name, ZIP_TIME), buf.getvalue())
    data = out.getvalue()
    return data, hashlib.sha1(data).hexdigest()[:12]


class ZipResp:
    def __init__(self, data, etag, status=200):
        self.status_code, self.data = status, data
        self.headers = {"ETag": f'"{etag}"', "Last-Modified": "Sun, 13 Dec 2026 05:36:13 GMT"}

    def iter_content(self, n):
        yield self.data


def efac(rid, name, state="TN", **kw):
    return {"RegistryID": rid, "FacName": name, "FacStreet": "1 MAIN ST", "FacCity": "CLARKSVILLE", "FacState": state, "FacCounty": "MONTGOMERY",
            "FacComplianceStatus": "No Violation Identified", "FacSNCFlg": "N", **kw}


HK = efac("110000000001", "HANKOOK TIRE MANUFACTURING TENNESSEE LP", FacDateLastPenalty="03/10/2026", FacTotalPenalties="$45,000",
          FacDateLastInspection="10/25/2026", FacInspectionCount="4")
KD = efac("110000000002", "KIA OF CLARKSVILLE")                                       # 딜러 — 출입처 규칙 밖
KG = efac("110000000003", "KIA GEORGIA INC", state="GA", FacSNCFlg="Y", CAAComplianceStatus="High Priority Violation")
TR = efac("110000000004", "HYUNDAI TRANSYS GEORGIA POWERTRAIN", state="GA")           # 계열사 — 출입처 아님
HDE = efac("110000000005", "HD HYUNDAI ELECTRIC AMERICA CORP", state="AL", FacSNCFlg="Y", FacDateLastInformalAction="10/01/2026")


DFR_KG = {"EnforcementComplianceSummaries": {"Summaries": [
    {"Statute": "CWA", "CurrentStatus": "Significant Violation", "Inspections": "3", "InformalActions": "2", "FormalActions": "1", "TotalPenalties": "$30,000",
     "QtrsInSNC": "4", "QtrsInNC": "6", "LastInspection": "09/12/2026", "Cases": "0", "TotalCasePenalties": "$0"},
    {"Statute": "CAA", "CurrentStatus": "No Violation Identified", "Inspections": "1", "InformalActions": "0", "FormalActions": "0", "TotalPenalties": "$0", "QtrsInSNC": "0"}]},
    "ComplianceSummary": {"Source": [{"Statute": "CWA", "SourceID": "GAR100001", "CurrentSNC": "Yes", "Description": "Significant Violation", "QtrsInNC": "6"},
                                     {"Statute": "CAA", "SourceID": "GA0000001", "CurrentSNC": "No", "Description": "No Violation Identified"}]}}


class Echo(unittest.TestCase):
    """12-08 EPA ECHO 집행·준수 이력: 출입처 미국 공장의 새 벌금·SNC·HPV A, 조치·위반 상태 B, 점검 C."""
    def test_dfr_summary_and_exclusion_12_08(self):
        d = us_echo.dfr_summary(DFR_KG)
        self.assertEqual(us_echo.dfr_line(d), "수질(CWA) 「Significant Violation」 정식 1 비정식 2 점검 3 벌금 $30,000 SNC 분기 4 · 위반 출처(허가·시설 번호) 수질(CWA) GAR100001 SNC")
        self.assertEqual(us_echo.dfr_line(us_echo.dfr_summary({})), "")
        lgm = efac("110000000009", "LG CHEM MICHIGAN INC", state="MI", FacSNCFlg="Y")      # LG에너지솔루션 배터리 공장 옛 이름
        facs, check = us_echo.facilities(fake(set(), echo={"LG CHEM": [lgm]})[0], lambda s: None, w.beat_of, term_list=["LG CHEM"])
        self.assertEqual((facs, check["dropped"]), ([], 1))

    def test_no_detailed_report_calls_and_old_reports_kept_12_17(self):
        # 12-17: 상세 보고서(get_dfr)는 웹 서비스(robots.txt가 막음) — 부르지 않고, 예전에 읽어 둔 상세 보고서는 그대로 둔다
        get, calls = fake({"pa1026-1"}, echo={"HANKOOK": [HK], "KIA": [KD, KG]}, echo_dfr={"110000000003": DFR_KG})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertFalse([c for c in calls if "get_dfr" in c])
        kg = next(c for c in doc["echoFacilities"] if c["rid"] == "110000000003")
        self.assertTrue(kg["snc"] and us_echo.flagged(kg))
        prev = {**doc, "echoFacilities": [dict(c, dfr=us_echo.dfr_summary(DFR_KG), dfrAt="2026-11-30T07:00:00+09:00") if c["rid"] == "110000000003" else c
                                          for c in doc["echoFacilities"]]}
        hk2 = {**HK, "FacDateLastPenalty": "10/28/2026", "FacTotalPenalties": "$95,000"}
        get2, calls2 = fake({"pa1026-1"}, echo={"HANKOOK": [hk2], "KIA": [KD, KG]})
        doc2 = w.run(NOW + dt.timedelta(days=1), prev, get=get2, sleep=lambda s: None)
        self.assertFalse([c for c in calls2 if "get_dfr" in c])
        pen = next(e for e in doc2["events"] if e["id"] == "echo:110000000001:pen:2026-10-28")
        self.assertNotIn("법령별(상세 보고서)", pen["text"])
        kg2 = next(c for c in doc2["echoFacilities"] if c["rid"] == "110000000003")
        self.assertEqual(kg2["dfrAt"], "2026-11-30T07:00:00+09:00")                                # 예전 상세 보고서는 그대로

    def test_exporter_rows_map_columns_and_names_12_17(self):
        data, _ = exporter_zip([HK, KD, KG, TR, {**HDE, "CAAHpvFlag": "Y"}])
        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(data)) as z, z.open("ECHO_EXPORTER.csv") as raw:
            facs, dropped = us_echo.exporter_rows(io.TextIOWrapper(raw, encoding="utf-8", newline=""), w.beat_of)
        by = {f["RegistryID"]: f for f in facs}
        self.assertEqual(sorted(by), ["110000000001", "110000000003", "110000000005"])          # 딜러·계열사는 이름 규칙에서 빠짐
        self.assertEqual(dropped, 1)                                                              # 딜러(낱말은 맞고 이름 규칙에서 빠짐) — 계열사는 낱말부터 안 맞음
        self.assertEqual((by["110000000001"]["FacDateLastPenalty"], by["110000000001"]["FacTotalPenalties"]), ("03/10/2026", "$45,000"))
        rows = {r["id"]: r for r in us_echo.fact_rows(facs)}
        self.assertIn("echo:110000000001:pen:2026-03-10", rows)                                   # 웹 서비스 때와 같은 사실 줄 id
        self.assertEqual(rows["echo:110000000005:hpv:Y"]["noticeType"], "EPA ECHO 대기 고위험 위반(HPV) 표시")
        self.assertEqual(rows["echo:110000000003:hpv:Y"]["noticeType"], "EPA ECHO 대기 고위험 위반(HPV) — 「High Priority Violation」")
        with self.assertRaises(ValueError):
            us_echo.exporter_rows(["A,B\n", "1,2\n"], w.beat_of)                                  # 칸 이름이 바뀌면 실패(0건 아님)

    def test_federal_cases_new_case_and_settlement_12_17(self):
        # 12-17: EPA 연방 집행 사건(ICIS FE&C) — 피고·시설 이름이 출입처 미국 법인인 사건(가상 사건 번호·이름)
        def tables(extra_concl=()):
            return {"CASE_DEFENDANTS.csv": [{"CASE_NUMBER": "04-2026-0001", "DEFENDANT_NAME": "HANKOOK TIRE MANUFACTURING TENNESSEE LP"},
                                            {"CASE_NUMBER": "04-2026-0002", "DEFENDANT_NAME": "KIA OF CLARKSVILLE"},          # 딜러 — 규칙 밖
                                            {"CASE_NUMBER": "04-2019-0009", "DEFENDANT_NAME": "KIA GEORGIA INC"}],
                    "CASE_FACILITIES.csv": [{"CASE_NUMBER": "04-2026-0001", "FACILITY_NAME": "HANKOOK TIRE MANUFACTURING TENNESSEE LP",
                                             "LOCATION_ADDRESS": "1 MAIN ST", "CITY": "CLARKSVILLE", "STATE_CODE": "TN"}],
                    "CASE_ENFORCEMENTS.csv": [{"CASE_NUMBER": "04-2026-0001", "CASE_NAME": "HANKOOK TIRE MANUFACTURING TENNESSEE LP", "STATE_CODE": "TN",
                                               "ACTIVITY_TYPE_DESC": "Administrative - Formal", "ACTIVITY_STATUS_DESC": "Active",
                                               "ACTIVITY_STATUS_DATE": "10/01/2026", "LEAD": "EPA", "TOTAL_PENALTY_ASSESSED_AMT": "0"},
                                              {"CASE_NUMBER": "04-2019-0009", "CASE_NAME": "KIA GEORGIA INC", "STATE_CODE": "GA",
                                               "ACTIVITY_STATUS_DESC": "Closed", "ACTIVITY_STATUS_DATE": "03/01/2019"}],
                    "CASE_ENFORCEMENT_CONCLUSIONS.csv": list(extra_concl)}
        doc = w.run(NOW, None, get=fake({"pa1026-1"}, echo_cases=tables())[0], sleep=lambda s: None)
        c = next(x for x in doc["checks"] if x["source"] == us_echo.CASE_SOURCE)
        self.assertEqual((c["status"], c["returned"], c["cases"]), ("ok", 2, 2))
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("echocase:")])        # 첫 실행 기준선(10-01은 14일 밖 — NOW 11-03)
        self.assertIn("echocase:04-2026-0001:case", doc["seen"]["echoCase"])
        settle = {"CASE_NUMBER": "04-2026-0001", "ENF_CONCLUSION_ID": "777", "ENF_CONCLUSION_NAME": "HANKOOK TIRE CAFO",
                  "SETTLEMENT_LODGED_DATE": "10/27/2026", "SETTLEMENT_ENTERED_DATE": "10/30/2026", "PRIMARY_LAW": "CAA",
                  "FED_PENALTY_ASSESSED_AMT": "125000", "SEP_AMT": "0", "COMPLIANCE_ACTION_COST": "40000"}
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=fake({"pa1026-1"}, echo_cases=tables([settle]))[0], sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("echocase:") and e["detectedAt"] == doc2["generatedAt"]]
        self.assertEqual([(e["id"], e["tier"], e["kind"]) for e in ev], [("echocase:04-2026-0001:concl:777", "A", "미국 EPA 연방 집행 사건(ICIS FE&C)")])
        t = ev[0]["text"]
        self.assertIn("테네시 · EPA 연방 집행 사건 · HANKOOK TIRE MANUFACTURING TENNESSEE LP(1 MAIN ST, CLARKSVILLE)", t)
        self.assertIn("결론(합의·명령) HANKOOK TIRE CAFO · 제출 2026-10-27 · 확정 2026-10-30 · 연방 벌금 $125,000 · 이행 비용 $40,000 · 법 CAA", t)
        self.assertIn("ICIS FE&C 주간 내려받기", t)
        self.assertNotIn("신설·증설", t)
        self.assertEqual(ev[0]["url"], "https://echo.epa.gov/enforcement-case-report?id=04-2026-0001")
        # 옛 사건의 결론이 처음 들어오면(180일 넘음) 알리지 않는다
        old = {"CASE_NUMBER": "04-2019-0009", "ENF_CONCLUSION_ID": "555", "SETTLEMENT_ENTERED_DATE": "05/01/2019", "FED_PENALTY_ASSESSED_AMT": "9000"}
        doc3 = w.run(NOW + dt.timedelta(days=2), doc2, get=fake({"pa1026-1"}, echo_cases=tables([settle, old]))[0], sleep=lambda s: None)
        self.assertFalse([e for e in doc3["events"] if e["id"].startswith("echocase:") and e["detectedAt"] == doc3["generatedAt"]])

    def test_federal_cases_rows_and_failures_12_17(self):
        import io
        import zipfile
        data, _ = cases_zip({"CASE_DEFENDANTS.csv": [{"CASE_NUMBER": "X-1", "DEFENDANT_NAME": "HD HYUNDAI ELECTRIC AMERICA CORP"}],
                             "CASE_ENFORCEMENTS.csv": [{"CASE_NUMBER": "X-1", "CASE_NAME": "HD HYUNDAI ELECTRIC AMERICA", "STATE_CODE": "AL",
                                                        "ACTIVITY_STATUS_DATE": "10/20/2026", "TOTAL_PENALTY_ASSESSED_AMT": "$15,500"}]})
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            rows, n = us_echo.case_rows(z, w.beat_of, NOW.date())
        self.assertEqual(n, 1)
        r = rows[0]
        self.assertEqual((r["id"], r["tier"], r["posted"], r["state"]), ("echocase:X-1:case", "A", "2026-10-20", "앨라배마"))
        self.assertIn("부과 벌금 합 $15,500", r["noticeType"])
        broken = io.BytesIO()
        with zipfile.ZipFile(broken, "w") as z:
            z.writestr("CASE_DEFENDANTS.csv", "A,B\n")
        with zipfile.ZipFile(io.BytesIO(broken.getvalue())) as z, self.assertRaises(ValueError):
            us_echo.case_rows(z, w.beat_of, NOW.date())                                          # 칸이 바뀌면 실패(0건 아님)
        get, calls = fake(set(), echo_robots="User-agent: ClaudeBot\nDisallow: /\n")
        rows, check, fs = us_echo.cases(get, w.beat_of, None, today=NOW.date())
        self.assertEqual((rows, check["status"]), ([], "blocked"))
        self.assertNotIn(us_echo.CASES, calls)
        get, calls = fake(set(), fail=("echo.epa.gov/files",))
        rows, check, fs = us_echo.cases(get, w.beat_of, {"etag": '"e"'}, today=NOW.date())
        self.assertEqual((check["status"], fs), ("failed", {"etag": '"e"'}))

    def test_head_says_same_file_so_no_big_download_12_18(self):
        # 12-18 08:02: echo_exporter.zip(428MB)이 12-13자 그대로인데 조건부 요청에 200으로 통째 다시 받았다 — HEAD로 먼저 본다
        fs = {"etag": '"abc"', "lastModified": "Sun, 13 Dec 2026 05:36:13 GMT", "bytes": 448790528}

        class H:
            def __init__(self, status=200, **headers):
                self.status_code, self.headers = status, headers
        same_etag = lambda url, **k: H(ETag='"abc"', **{"Last-Modified": "x"})                     # noqa: E731
        same_date = lambda url, **k: H(**{"Last-Modified": fs["lastModified"], "Content-Length": "448790528"})   # noqa: E731
        new_date = lambda url, **k: H(ETag='"def"', **{"Last-Modified": "Sun, 20 Dec 2026 05:30:00 GMT"})   # noqa: E731
        other_size = lambda url, **k: H(**{"Last-Modified": fs["lastModified"], "Content-Length": "1"})   # noqa: E731
        self.assertTrue(us_echo.same_file(same_etag, us_echo.EXPORTER, fs))
        self.assertTrue(us_echo.same_file(same_date, us_echo.EXPORTER, fs))
        self.assertFalse(us_echo.same_file(new_date, us_echo.EXPORTER, fs))
        self.assertFalse(us_echo.same_file(other_size, us_echo.EXPORTER, fs))
        self.assertFalse(us_echo.same_file(lambda url, **k: H(405), us_echo.EXPORTER, fs))            # HEAD를 안 받으면 조건부 GET으로
        self.assertFalse(us_echo.same_file(same_etag, us_echo.EXPORTER, {}))                          # 지난 파일 기억이 없으면 받는다
        self.assertFalse(us_echo.same_file(None, us_echo.EXPORTER, fs))

        def boom(url, **k):
            raise type("ConnectTimeout", (Exception,), {})("x")
        self.assertFalse(us_echo.same_file(boom, us_echo.EXPORTER, fs))
        # 같은 파일이면 내려받기 주소를 부르지 않고 '그대로'(robots.txt만 본다)
        get, calls = fake(set(), echo={"HANKOOK": [HK]})
        facs, check, out_fs = us_echo.exporter_facilities(get, w.beat_of, fs, head=same_date)
        self.assertEqual((facs, check["unchanged"], out_fs), ([], True, fs))
        self.assertIn("HEAD", check["note"])
        self.assertNotIn(us_echo.EXPORTER, calls)
        rows, check, _ = us_echo.cases(get, w.beat_of, fs, today=NOW.date(), head=same_etag)
        self.assertEqual((rows, check["unchanged"]), ([], True))
        self.assertNotIn(us_echo.CASES, calls)
        # 다른 파일이면 지금처럼 받는다
        facs, check, out_fs = us_echo.exporter_facilities(get, w.beat_of, fs, head=new_date)
        self.assertIn(us_echo.EXPORTER, calls)
        self.assertFalse(check.get("unchanged"))

    def test_exporter_failures_and_robots_12_17(self):
        get, calls = fake(set(), echo={"HANKOOK": [HK]}, echo_robots="User-agent: *\nDisallow: /files/\n")
        facs, check, fs = us_echo.exporter_facilities(get, w.beat_of, None)
        self.assertEqual((facs, check["status"], fs), ([], "blocked", {}))
        self.assertNotIn(us_echo.EXPORTER, calls)
        get, calls = fake(set(), echo={"HANKOOK": [HK]}, fail=("echo.epa.gov/files",))
        facs, check, fs = us_echo.exporter_facilities(get, w.beat_of, {"etag": '"old"'})
        self.assertEqual((check["status"], fs), ("failed", {"etag": '"old"'}))                   # 실패면 파일 기억을 그대로
        get, calls = fake(set(), echo={"HANKOOK": [HK]})
        facs, check, fs = us_echo.exporter_facilities(get, w.beat_of, None, max_bytes=10)
        self.assertEqual(check["status"], "failed")
        self.assertIn("MB를 넘음", check["error"])
        # 웹 서비스에서 바꾼 첫 실행은 기준선 — 날짜가 14일 안인 사실만 올린다
        prev = {"generatedAt": (NOW - dt.timedelta(days=2)).isoformat(), "notices": [], "events": [], "checks": [],
                "seen": {"ga": [], "echo": ["echo:110000000001:pen:2026-03-10"], "echoFacs": ["110000000001"]}}
        hk3 = {**HK, "FacComplianceStatus": "Violation Identified"}                                # 칸 글이 조금 달라 새 id
        doc = w.run(NOW, prev, get=fake({"pa1026-1"}, echo={"HANKOOK": [hk3]})[0], sleep=lambda s: None)
        new = sorted(e["id"] for e in doc["events"] if e["id"].startswith("echo:") and e["detectedAt"] == doc["generatedAt"])
        self.assertEqual(new, ["echo:110000000001:insp:2026-10-25"])                              # 상태 줄은 기준선, 14일 안 점검만
        self.assertEqual(doc["seen"]["echoSrc"], "exporter")

    def test_rows_rules_and_tiers_12_08(self):
        facs, check = us_echo.facilities(fake(set(), echo={"HANKOOK": [HK], "KIA": [KD, KG], "HYUNDAI MOTOR": [TR]})[0], lambda s: None, w.beat_of,
                                         term_list=["HANKOOK", "KIA", "HYUNDAI MOTOR"])
        self.assertEqual(({f["company"] for f in facs}, check["returned"], check["dropped"], check["status"]), ({"한국타이어", "기아"}, 2, 2, "ok"))
        rows = {r["id"]: r for r in us_echo.fact_rows(facs)}
        self.assertEqual(sorted((r["echoKind"], r["tier"], r.get("posted")) for r in rows.values()),
                         [("hpv", "A", None), ("insp", "C", "2026-10-25"), ("pen", "A", "2026-03-10"), ("snc", "A", None)])
        pen = rows["echo:110000000001:pen:2026-03-10"]
        self.assertEqual((pen["state"], pen["address"], pen["county"], pen["url"]),
                         ("테네시", "1 MAIN ST, CLARKSVILLE", "Montgomery", "https://echo.epa.gov/detailed-facility-report?fid=110000000001"))
        self.assertIn("5년 벌금 합 $45,000", pen["noticeType"])
        self.assertIn("5년 점검 4건", pen["reason"])

    def test_first_run_baseline_then_penalty_and_snc_are_a_12_08(self):
        echo1 = {"HANKOOK": [HK], "KIA": [KD, KG], "HYUNDAI MOTOR": [TR]}
        doc = w.run(NOW, None, get=fake({"pa1026-1"}, echo=echo1)[0], sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["id"].startswith("echo:")]
        # 첫 실행: 자기 날짜 14일 안인 점검(10-25)만 새 항목, 3월 벌금·날짜 없는 SNC·HPV는 기준선
        self.assertEqual([(e["id"], e["tier"], e["kind"]) for e in ev], [("echo:110000000001:insp:2026-10-25", "C", "미국 EPA 집행·준수 이력(ECHO)")])
        self.assertIn("echo:110000000001:pen:2026-03-10", doc["seen"]["echo"])
        hk2 = {**HK, "FacDateLastPenalty": "10/28/2026", "FacTotalPenalties": "$95,000", "FacSNCFlg": "Y"}
        kg2 = {**KG, "FacDateLastPenalty": "01/15/2026"}                       # 290일 전 벌금이 처음 들어옴(입력 지연) — 알리지 않음
        echo2 = {"HANKOOK": [hk2], "KIA": [KD, kg2], "HYUNDAI MOTOR": [TR], "HD HYUNDAI": [HDE]}
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=fake({"pa1026-1"}, echo=echo2)[0], sleep=lambda s: None)
        new = sorted((e["id"], e["tier"]) for e in doc2["events"] if e["id"].startswith("echo:") and e["detectedAt"] == doc2["generatedAt"])
        self.assertEqual(new, [("echo:110000000001:pen:2026-10-28", "A"), ("echo:110000000001:snc:Y", "A")])   # 새로 잡힌 HD현대일렉트릭 시설은 기준선
        pen = next(e for e in doc2["events"] if e["id"] == "echo:110000000001:pen:2026-10-28")
        self.assertIn("테네시 · EPA ECHO 집행·준수 이력 · HANKOOK TIRE MANUFACTURING TENNESSEE LP(1 MAIN ST, CLARKSVILLE) · EPA ECHO 새 벌금(최근 벌금일 2026-10-28 · 5년 벌금 합 $95,000)", pen["text"])
        self.assertIn("EPA ECHO 공개 자료", pen["text"])
        self.assertNotIn("신설·증설", pen["text"])
        self.assertIn("echo:110000000001:pen:2026-10-28", {x["id"] for x in doc2["notices"]})       # 알릴 줄만 목록에
        self.assertNotIn("echo:110000000003:pen:2026-01-15", {x["id"] for x in doc2["notices"]})
        # ECHO 조회 실패 — 기억은 그대로, 다음 정상 실행에 옛 사실을 새것으로 올리지 않는다
        doc3 = w.run(NOW + dt.timedelta(days=2), doc2, get=fake({"pa1026-1"}, echo=echo2, fail=("echo.epa.gov/files",))[0], sleep=lambda s: None)
        self.assertEqual(next(c["status"] for c in doc3["checks"] if c["source"] == "EPA ECHO 집행·준수 이력"), "failed")
        self.assertEqual(doc3["seen"]["echo"], doc2["seen"]["echo"])
        doc4 = w.run(NOW + dt.timedelta(days=3), doc3, get=fake({"pa1026-1"}, echo=echo2)[0], sleep=lambda s: None)
        self.assertFalse([e for e in doc4["events"] if e["id"].startswith("echo:") and e["detectedAt"] == doc4["generatedAt"]])

    def test_429_waits_once_then_stops_and_rotates_12_08(self):
        base_get, _ = fake(set(), echo={"HANKOOK": [HK], "KIA": [KD, KG], "SEAH": []})
        hits, waits, order = {"n": 0}, [], []

        def get(url, headers=None, timeout=None, params=None):
            if url == us_echo.FACILITIES:
                order.append(params["p_fn"])
            if url == us_echo.FACILITIES and params["p_fn"] == "KIA":
                hits["n"] += 1
                if hits["n"] <= 1:
                    return R(429, "slow down")                    # 한 번 429 → 60초 쉬고 다시(성공)
            if url == us_echo.FACILITIES and params["p_fn"] == "SEAH":
                return R(429, "slow down")                        # 두 번 다 429 → 거기서 멈춤
            return base_get(url, headers=headers, timeout=timeout, params=params)
        facs, check = us_echo.facilities(get, waits.append, w.beat_of, term_list=["HANKOOK", "KIA", "SEAH", "POSCO"], start=1)
        self.assertEqual(order, ["KIA", "KIA", "SEAH", "SEAH"])   # 돌린 순서(KIA부터) · 429면 한 번만 다시 · SEAH 두 번 429 뒤 멈춤
        self.assertIn(us_echo.WAIT_429, waits)
        self.assertEqual(({f["company"] for f in facs}, check["status"]), ({"기아"}, "partial"))
        self.assertTrue(check["error"].startswith("호출 제한(HTTP 429) — SEAH부터 낱말 3개는 다음 실행"))   # POSCO·HANKOOK은 부르지 않음

    def test_facility_list_keeps_flagged_first_and_survives_failure_12_08(self):
        doc = w.run(NOW, None, get=fake({"pa1026-1"}, echo={"HANKOOK": [HK], "KIA": [KD, KG]})[0], sleep=lambda s: None)
        self.assertEqual([(c["company"], c["snc"], c["caa"], us_echo.flagged(c)) for c in doc["echoFacilities"]],
                         [("기아", True, "High Priority Violation", True), ("한국타이어", False, "", False)])
        self.assertEqual((doc["echoFacilities"][1]["lastPenalty"], doc["echoFacilities"][1]["penalties"]), ("2026-03-10", 45000))
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=fake({"pa1026-1"}, echo={}, fail=("echo.epa.gov/files",))[0], sleep=lambda s: None)
        self.assertEqual(doc2["echoFacilities"], doc["echoFacilities"])            # 실패한 실행은 직전 목록을 둔다

    def test_full_exporter_read_replaces_the_facility_list_12_18(self):
        # 12-18 화면: 12-08부터 이름 규칙에서 뺀 'LG CHEM MICHIGAN INC'가 지난 목록에 남아 'LG화학 … 중대 위반(SNC)' 배경 줄로 보였다
        doc = w.run(NOW, None, get=fake({"pa1026-1"}, echo={"HANKOOK": [HK], "KIA": [KD, KG]})[0], sleep=lambda s: None)
        stale = [{"rid": "110000000009", "company": "LG화학", "facility": "LG CHEM MICHIGAN INC", "state": "미시간", "snc": True},
                 {"rid": "110000000777", "company": "기아", "facility": "KIA OLD SITE", "state": "조지아", "snc": False}]
        prev = {**doc, "echoFacilities": doc["echoFacilities"] + stale}
        # 다음 날 파일이 바뀜(한국타이어 시설만) → 그 파일이 지금 목록
        doc2 = w.run(NOW + dt.timedelta(days=1), prev, get=fake({"pa1026-1"}, echo={"HANKOOK": [HK]})[0], sleep=lambda s: None)
        self.assertEqual([c["company"] for c in doc2["echoFacilities"]], ["한국타이어"])
        # 파일이 그대로(304)면 지난 목록을 두되, 이름 규칙에 걸리는 지난 줄은 뺀다
        prev3 = {**doc2, "echoFacilities": doc2["echoFacilities"] + stale}
        doc3 = w.run(NOW + dt.timedelta(days=2), prev3, get=fake({"pa1026-1"}, echo={"HANKOOK": [HK]})[0], sleep=lambda s: None)
        self.assertEqual(sorted(c["facility"] for c in doc3["echoFacilities"]), sorted([doc2["echoFacilities"][0]["facility"], "KIA OLD SITE"]))

    def test_slow_sources_once_a_day_and_exporter_unchanged_12_17(self):
        # 12-08 하루 한 번(늦은 원천) — 12-17부터 ECHO는 주간 내려받기 파일: 파일이 그대로면(304) 시설·사실 줄을 그대로 둔다
        get, calls = fake({"pa1026-1"}, echo={"HANKOOK": [HK]})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertTrue([c for c in calls if c == us_echo.EXPORTER] and [c for c in calls if "spending_by_transaction" in c])
        self.assertFalse([c for c in calls if c.startswith(us_echo.ECHO)])                       # 웹 서비스(robots.txt가 막음)는 안 부른다
        self.assertEqual((doc["seen"]["echoRun"]["fullAt"], doc["seen"]["usaspRun"]["fullAt"]), (doc["generatedAt"], doc["generatedAt"]))
        self.assertEqual((doc["seen"]["echoSrc"], bool(doc["seen"]["echoFile"]["etag"])), ("exporter", True))
        get2, calls2 = fake({"pa1026-1"}, echo={"HANKOOK": [HK]})
        doc2 = w.run(NOW + dt.timedelta(hours=2), doc, get=get2, sleep=lambda s: None)            # 하루 안 — 부르지 않고 직전 목록
        self.assertFalse([c for c in calls2 if c == us_echo.EXPORTER or "spending_by_transaction" in c or "robots.txt" in c and "epa.gov" in c])
        ec = next(c for c in doc2["checks"] if c["source"] == "EPA ECHO 집행·준수 이력")
        self.assertEqual((ec["status"], ec.get("skipped"), ec["returned"]), ("ok", True, 1))
        self.assertEqual(doc2["echoFacilities"], doc["echoFacilities"])
        # 다음 날: 파일이 그대로(ETag 같음 → 304) — 새 사실 없음, 시설 목록 그대로, 원천 정상
        get3, calls3 = fake({"pa1026-1"}, echo={"HANKOOK": [HK]})
        doc3 = w.run(NOW + dt.timedelta(days=1), doc2, get=get3, sleep=lambda s: None)
        ec3 = next(c for c in doc3["checks"] if c["source"] == "EPA ECHO 집행·준수 이력")
        self.assertEqual((ec3["status"], ec3.get("unchanged")), ("ok", True))
        self.assertEqual(doc3["echoFacilities"], doc["echoFacilities"])
        self.assertFalse([e for e in doc3["events"] if e["id"].startswith("echo:") and e["detectedAt"] == doc3["generatedAt"]])
        self.assertEqual(doc3["seen"]["echoFile"], doc["seen"]["echoFile"])

    def test_slow_state_inherited_from_earlier_checks_12_08(self):
        prev = {"generatedAt": (NOW - dt.timedelta(hours=1)).isoformat(), "seen": {"ga": [], "echo": []}, "notices": [], "events": [],
                "checks": [{"source": "EPA ECHO 집행·준수 이력", "status": "partial", "returned": 7}]}
        get, calls = fake({"pa1026-1"}, echo={"HANKOOK": [HK]})
        doc = w.run(NOW, prev, get=get, sleep=lambda s: None)                                     # 1시간 전 429로 멈춘 실행 — 3시간 안이라 안 부름
        self.assertFalse([c for c in calls if "get_facilities" in c or c == us_echo.EXPORTER])
        self.assertEqual(doc["seen"]["echoRun"], {"tryAt": prev["generatedAt"], "next": 0})
        get2, calls2 = fake({"pa1026-1"}, echo={"HANKOOK": [HK]})
        w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertTrue([c for c in calls2 if c == us_echo.EXPORTER])

    def test_robots_block_reads_nothing_12_08(self):
        get, calls = fake(set(), echo={"HANKOOK": [HK]}, echo_robots="User-agent: *\nDisallow: /echo/\n")
        facs, check = us_echo.facilities(get, lambda s: None, w.beat_of, term_list=["HANKOOK"])
        self.assertEqual((facs, check["status"]), ([], "blocked"))
        self.assertFalse([c for c in calls if "get_facilities" in c])
        # 12-17: echodata.epa.gov robots.txt 'Disallow: *' — 3.12 robotparser는 못 읽지만 RFC 9309로는 전부 막힘 → 부르지 않는다
        get, calls = fake(set(), echo={"HANKOOK": [HK]}, echo_robots="User-agent: *\nDisallow: *\n")
        self.assertFalse(us_echo.robots_ok(get))
        facs, check = us_echo.facilities(get, lambda s: None, w.beat_of, term_list=["HANKOOK"])
        self.assertEqual((facs, check["status"]), ([], "blocked"))
        self.assertFalse([c for c in calls if "get_facilities" in c])
        get, calls = fake(set(), echo={"HANKOOK": [HK]}, echo_robots="User-agent: ClaudeBot\nDisallow: /\n")
        self.assertFalse(us_echo.robots_ok(get))                                               # AI 수집기 이름을 막아도 안 읽는다
        for code in (406, 429):                                # 12-17: 요청 꼴 탓·호출 제한은 '없음'이 아니라 미확인 — 부르지 않는다
            get, calls = fake(set(), echo={"HANKOOK": [HK]}, echo_robots=R(code))
            self.assertIsNone(us_echo.robots_ok(get))
            facs, check = us_echo.facilities(get, lambda s: None, w.beat_of, term_list=["HANKOOK"])
            self.assertEqual(facs, [])
            self.assertNotEqual(check["status"], "ok")
            self.assertFalse([c for c in calls if "get_facilities" in c])


def tx(gid, name, day, amt, mod="0", desc="", agency="Department of Energy"):
    return {"Award ID": gid.split("_", 2)[-1], "Mod": mod, "Recipient Name": name, "Action Date": day, "Transaction Amount": amt,
            "Transaction Description": desc, "Awarding Agency": agency, "Awarding Sub Agency": "", "Award Type": "", "generated_internal_id": gid}


class Spending(unittest.TestCase):
    """12-08 미국 연방 지출(USAspending): 출입처 미국 법인 보조금·대출 감액 A·새 지급 B, 큰 계약 B, 나머지 C."""
    def test_rows_and_tiers_12_08(self):
        rows = {(r["group"], r["tier"], r["noticeType"]) for r in (
            us_spending.fact(tx("ASST_NON_DE-EE001_8900", "LG CHEM AMERICA INC", "2026-10-28", -12500000.0, mod="3", desc="DEOBLIGATE FUNDS"), "보조금", "LG화학"),
            us_spending.fact(tx("ASST_NON_DE-EE002_8900", "HANWHA QCELLS USA CORP", "2026-10-29", 5000000.0), "보조금", "한화솔루션"),
            us_spending.fact(tx("CONT_AWD_W91_9700", "SUPERIOR ESSEX INC", "2026-10-30", 42000.0, agency="Department of Defense"), "계약", "LS전선(자회사)"),
            us_spending.fact(tx("CONT_AWD_W92_9700", "SUPERIOR ESSEX INC", "2026-10-30", 15000000.0, mod="2"), "계약", "LS전선(자회사)"))}
        self.assertEqual(rows, {("보조금", "A", "연방 보조금 감액(음수 의무액) -12,500,000달러(거래일 2026-10-28)"),
                                ("보조금", "B", "연방 보조금 새 지급 +5,000,000달러(거래일 2026-10-29)"),
                                ("계약", "C", "연방 계약 새 계약 +42,000달러(거래일 2026-10-30)"),
                                ("계약", "B", "연방 계약 변경 +15,000,000달러(거래일 2026-10-30)")})
        self.assertIsNone(us_spending.fact(tx("", "LG CHEM AMERICA INC", "2026-10-28", 1.0), "보조금", "LG화학"))

    def test_first_run_baseline_then_cut_is_a_and_dealers_dropped_12_08(self):
        lg_old = tx("ASST_NON_DE-EE001_8900", "LG CHEM AMERICA INC", "2026-09-01", 30000000.0, desc="CATHODE MATERIALS GRANT")
        dealer = tx("CONT_AWD_GS1_4732", "ALL STAR HYUNDAI", "2026-10-30", 31000.0, agency="General Services Administration")
        u1 = {("LG CHEM", "02"): [lg_old], ("HYUNDAI", "A"): [dealer]}
        doc = w.run(NOW, None, get=fake({"pa1026-1"}, usasp=u1)[0], sleep=lambda s: None)
        c = next(c for c in doc["checks"] if c["source"].startswith("미국 연방 지출"))
        self.assertEqual((c["status"], c["returned"], c["dropped"]), ("ok", 1, 1))                    # 딜러는 출입처 규칙 밖
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("usasp:")])                   # 9-01 거래는 14일 밖 — 기준선
        cut = tx("ASST_NON_DE-EE001_8900", "LG CHEM AMERICA INC", "2026-11-02", -12500000.0, mod="1", desc="DEOBLIGATE FUNDS")
        late = tx("ASST_NON_DE-EE009_8900", "LG CHEM AMERICA INC", "2026-07-01", 2000000.0)             # 늦게 보고된 옛 거래 — 알리지 않음
        u2 = {("LG CHEM", "02"): [cut, late, lg_old], ("HYUNDAI", "A"): [dealer]}
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=fake({"pa1026-1"}, usasp=u2)[0], sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("usasp:")]
        self.assertEqual([(e["tier"], e["company"], e["kind"]) for e in ev], [("A", "LG화학", "미국 연방 지출(계약·보조금·대출)")])
        self.assertIn("미국 연방 지출(USAspending) · LG CHEM AMERICA INC · 연방 보조금 감액(음수 의무액) -12,500,000달러(거래일 2026-11-02) · Department of Energy · 지급 번호 DE-EE001_8900 · 변경 1 · 거래 설명 「DEOBLIGATE FUNDS」", ev[0]["text"])
        self.assertIn("https://www.usaspending.gov/award/ASST_NON_DE-EE001_8900", ev[0]["url"])
        self.assertNotIn("신설·증설", ev[0]["text"])

    def test_429_stops_the_rest_12_08(self):
        posts = []

        def post(url, data=None, headers=None, timeout=None):
            posts.append(json.loads(data)["filters"]["recipient_search_text"][0])
            return R(429, "slow")
        rows, check = us_spending.transactions(post, lambda s: None, w.beat_of, NOW.date(), terms=["HYUNDAI", "KIA"])
        self.assertEqual((rows, check["status"], posts), ([], "partial", ["HYUNDAI", "HYUNDAI"]))
        self.assertTrue(check["error"].startswith("호출 제한(HTTP 429) — HYUNDAI 계약부터 6묶음은 다음 실행"))


    def test_connection_drop_is_retried_once_12_23(self):
        class ConnectionError(Exception):
            pass
        calls, waits = [], []

        def post(url, data=None, headers=None, timeout=None):
            calls.append(json.loads(data)["filters"]["recipient_search_text"][0])
            if len(calls) == 1:
                raise ConnectionError("HTTPSConnectionPool(host='api.usaspending.gov', port=443): Max retries exceeded")
            return R(200, json.dumps({"results": [], "page_metadata": {"hasNext": False}}))
        rows, check = us_spending.transactions(post, waits.append, w.beat_of, NOW.date(), terms=["POSCO"])
        self.assertEqual((rows, check["status"], calls), ([], "ok", ["POSCO"] * 4))   # 계약 두 번(한 번 다시) + 보조금 + 대출
        self.assertIn(us_spending.RETRY_WAIT, waits)

    def test_connection_drop_twice_stays_a_failure_and_other_errors_are_not_retried_12_23(self):
        class ConnectionError(Exception):
            pass
        calls = []

        def post(url, data=None, headers=None, timeout=None):
            calls.append(1)
            if len(calls) <= 2:
                raise ConnectionError("down")
            raise ValueError("bad body")
        rows, check = us_spending.transactions(post, lambda s: None, w.beat_of, NOW.date(), terms=["POSCO"])
        self.assertEqual((check["status"], len(calls)), ("failed", 4))   # 계약 2번, 보조금 1번(ValueError는 다시 안 함), 대출 1번
        self.assertTrue(check["error"].startswith("POSCO 계약 down"))


    def test_retries_are_capped_per_run_when_the_source_is_down_12_23(self):
        class ReadTimeout(Exception):
            pass
        calls = []

        def post(url, data=None, headers=None, timeout=None):
            calls.append(1)
            raise ReadTimeout("slow")
        rows, check = us_spending.transactions(post, lambda s: None, w.beat_of, NOW.date(), terms=["POSCO", "KIA"])
        self.assertEqual((check["status"], len(calls)), ("failed", 6 + us_spending.RETRY_BUDGET))


class Run(unittest.TestCase):
    def setUp(self):
        self.texts = {"pa1026-1": GA_1026_1, "pa0126-1": GA_0126_1, "pa1126-1": GA_0126_1.replace("Week of January 5, 2026", "Week of November 2, 2026")}
        self.orig = w.pdf_text
        w.pdf_text = lambda content: LACI_TEXT if content.startswith(b"laci:") else sbc_pdf_text(content) if content.startswith(b"%PDF-lasbc:") \
            else bc_pdf_text(content) if content.startswith(b"%PDF-bc:") else ASC_TEXTS.get(content.decode()[9:], "") if content.startswith(b"%PDF-asc:") \
            else self.texts[content.decode()]

    def tearDown(self):
        w.pdf_text = self.orig

    def test_first_run_is_baseline_then_new_pdf_and_notice_are_events(self):
        get, calls = fake({"pa1026-1"}, adem=ADEM_HTML.replace('<li><a href="/sites/default/files/2026-11/11-26hpt.html">Hyundai Power Transformers USA, Inc.</a></li>', ""))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        # 12-06 AGENTS.md: 첫 실행이라도 자기 날짜가 14일 안인 항목은 새 항목 — 앨라배마 10-28 글(실행 11-03)만 올라오고 날짜 없는 공고는 기준선
        self.assertEqual([e["id"] for e in doc["events"] if not e["id"].startswith(("lacup:", "mvn:", "alwarn:", "tnwarn:", "cawarn:"))],   # 연안·공병대·WARN 가짜 공고는 11월 말·12월(앞날)
                         ["alcom:hyundai-motor-manufacturing-officials-celebrate-major-expansion"])
        self.assertEqual(sorted((x["company"], x["source"], x.get("baseline")) for x in doc["notices"] if x["source"] in ("ga", "ldeq")),
                         [("한화솔루션", "ga", True), ("현대제철", "ldeq", True)])
        self.assertEqual(doc["seen"]["ga"], ["pa1026-1"])
        self.assertTrue(doc["seen"]["adem"] and doc["seen"]["ldeq"])
        # 다음 실행: 새 주간 공고(메타플랜트 2차 도장 공장 — 신설 낱말 A), ADEM 새 공고(동의명령 → B), 본 PDF는 다시 안 받음
        get2, calls2 = fake({"pa1026-1", "pa1126-1"})
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        self.assertNotIn(w.GA_PDF.format(code="pa1026-1"), calls2)
        ev = {e["company"]: e for e in doc2["events"] if e["id"].startswith(("ga:", "adem:"))}
        self.assertEqual((ev["현대차"]["tier"], ev["현대차"]["kind"]), ("A", "주 환경청 허가·공고"))
        self.assertIn("조지아 주간 공고 pa1126-1 · Hyundai Motor Group Metaplant America LLC(Bryan County · 9728 Hwy 280 E., Ellabell, 31308) · Proposed Permit · 신청 29866", ev["현대차"]["text"])
        self.assertIn("의견 마감 2026-02-04", ev["현대차"]["text"])
        self.assertIn("허가 신청≠착공·투자 확정", ev["현대차"]["text"])
        self.assertEqual((ev["HD현대일렉트릭"]["tier"], ev["HD현대일렉트릭"]["kind"]), ("B", "주 환경청 제재 공고"))
        self.assertEqual(len([e for e in doc2["events"] if e["id"].startswith(("ga:", "adem:"))]), 2)

    def test_recent_baseline_items_are_lifted_once_and_old_ones_stay_12_06(self):
        """12-06: 14일 예외가 없던 때 첫 실행 기준선에 들어간 최근 항목(항만청 12-02 특별 회의 안건)은 다음 실행에서 한 번 올린다."""
        get, _ = fake({"pa1026-1"})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        stamp = "2026-11-02T07:00:00+09:00"
        recent = {"id": "posl:2026_10_30_PortSL_Special_Meeting_Agenda.pdf:현대제철", "source": "posl", "state": "루이지애나", "company": "현대제철",
                  "facility": "Port of South Louisiana", "meeting": "2026-10-30", "agenda": "특별 회의 안건", "amount": None, "noticeType": "항만청 이사회 안건",
                  "operation": "", "reason": "Agreement to construct and lease facilities … Hyundai-Posco Louisiana Steel, LLC", "url": "https://portsl.com/x.pdf",
                  "firstSeen": stamp, "lastSeen": stamp, "baseline": True}
        old = {**recent, "id": "posl:2026_09_01_PortSL_Agenda.pdf:현대제철", "meeting": "2026-09-01"}
        doc["notices"] = [recent, old] + doc["notices"]
        get2, _ = fake({"pa1026-1"})
        doc2 = w.run(NOW, doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("posl:2026_")]
        self.assertEqual([e["id"] for e in ev], [recent["id"]])
        self.assertEqual((ev[0]["kind"], ev[0]["tier"]), ("항만청 이사회 안건·공고", "B"))
        self.assertIn("첫 실행 기준선에 가려졌던 최근 항목", ev[0]["text"])
        notes = {x["id"]: x for x in doc2["notices"]}
        self.assertNotIn("baseline", notes[recent["id"]])
        self.assertTrue(notes[old["id"]]["baseline"])      # 9-01 회의는 14일 밖 — 기준선 그대로
        get3, _ = fake({"pa1026-1"})
        doc3 = w.run(NOW + dt.timedelta(hours=6), doc2, get=get3, sleep=lambda s: None)
        self.assertEqual(len([e for e in doc3["events"] if e["id"] == recent["id"]]), 1)   # 한 번만

    def test_failures_are_unconfirmed_and_do_not_set_a_baseline(self):
        get, _ = fake({"pa1026-1"}, fail=("adem.alabama.gov", "deq.louisiana.gov"))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual([c["status"] for c in doc["checks"]], ["ok", "failed", "failed", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok", "ok"])   # 12-06: 브라이언 카운티는 열린 날만(가짜 응답 200) · 12-08 끝은 EPA ECHO·(12-17 연방 집행 사건)·연방 지출
        self.assertEqual(doc["status"], "partial")
        self.assertNotIn("adem", doc["seen"])   # 실패한 실행은 기준선이 아니다 — 다음 성공 실행이 기준선
        get2, _ = fake({"pa1026-1"})
        doc2 = w.run(NOW + dt.timedelta(hours=1), doc, get=get2, sleep=lambda s: None)
        self.assertFalse([e for e in doc2["events"] if e["id"].startswith(("adem:", "ldeq:"))])
        get3, _ = fake(set(), fail=("epd.georgia.gov", "adem.alabama.gov", "deq.louisiana.gov", "air.gaepd.org", "opportunitylouisiana.gov", "doa.louisiana.gov", "treasury.la.gov", "portsl.com", "bryancountyga.gov", "ascensionedc.com", "comptroller.tn.gov", "www.tn.gov", "madeinalabama.com", "gov.georgia.gov", "tnecd.com", "dce.louisiana.gov", "mvn.usace.army.mil",
                                    "workforce.alabama.gov", "www.tn.gov/workforce", "edd.ca.gov", "mrc.virginia.gov", "vedp.org", "montgomerytn.gov", "echodata.epa.gov", "echo.epa.gov/files", "api.usaspending.gov"))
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
        # 12-06: 부두를 'Riverplex Megadoc'·'HPLS'로만 적은 항만청 문서(공병대 허가 신청서·진입로 입찰 공고)도 현대제철, 단지 이름만은 아님
        doc = ("On behalf of the Port of South Louisiana, please see enclosed the USACE permit application for the proposed Ascension Riverplex Megadoc, "
               "a multi-use, deep-water dock on the Westbank of Ascension Parish (MVN-2025-00371-CF).")
        self.assertEqual(w.posl_rows(doc, "2026_07_22_PortSL_AdForBids_Riverplex_Megapark_Heavy_Haul_Road.pdf", "u", "2026-07-22")[0]["company"], "현대제철")
        self.assertEqual(w.posl_rows("lease for the HPLS dock", "x.pdf", "u", "2026-07-22")[0]["company"], "현대제철")
        self.assertEqual(w.posl_rows("Riverplex MegaPark roadway lighting", "x.pdf", "u", "2026-07-22"), [])
        self.assertEqual(w.posl_rows("", "2026_08_01_PortSL_Megadoc_Bid_Tab.pdf", "u", "2026-08-01")[0]["company"], "현대제철")

    def test_excerpts_start_and_end_on_word_edges_12_12(self):
        # 12-12 운영: 항만청 특별 회의 안건 대목이 'sh Riverpark Megadock …'처럼 낱말 가운데서 시작했다
        t = ("Resolution authorizing the Ascension Parish Riverpark Megadock Project (Project Henry) to include: 1) Exhibit A: Master trust indenture "
             "2) Exhibit B: Agreement to construct and lease facilities by and between the Port of South Louisiana and Hyundai-Posco Louisiana Steel, LLC "
             "3) Exhibit C: Cooperative Endeavor Agreement by and among the Port, the State of Louisiana and the Parish of Ascension, together with other matters relating thereto; "
             "and further providing for the execution of all documents necessary in connection with the foregoing by the Executive Director and Chairman")
        snip = w.posl_rows(t, "2026_12_02_PortSL_Special_Meeting_Agenda.pdf", "u", "2026-12-02")[0]["snippet"]
        self.assertTrue(snip.startswith("… "), snip)
        self.assertTrue(snip.endswith(" …"), snip)
        core = snip.removeprefix("… ").removesuffix(" …")
        words = set(t.split())
        self.assertIn(core.split()[0], words)      # 첫 낱말·끝 낱말이 원문 낱말 그대로(조각 아님)
        self.assertIn(core.split()[-1], words)
        self.assertIn("Hyundai-Posco Louisiana Steel", snip)
        self.assertEqual(w.posl_rows("lease for the HPLS dock", "x.pdf", "u", "2026-07-22")[0]["snippet"], "lease for the HPLS dock")   # 짧으면 표시 없음
        row = w.bc_rows("x" * 5 + " " + t.replace("Hyundai-Posco", "Hyundai Steel"), w.ASC_BEAT)[0]["snippet"]
        self.assertIn(row.removeprefix("… ").split()[0], words | {"xxxxx"})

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

    def test_list_server_error_or_connect_failure_is_retried_once_12_12(self):
        # 12-12 20:48 실행: 행정청 게시판 HTTP 503 한 번으로 '일부 실패' — 5xx·연결 실패는 20초 쉬고 한 번 더, 4xx는 그대로
        def flaky(first, host):
            get, calls = fake({"pa1026-1"})
            hit = []

            def g(url, headers=None, timeout=None, params=None):
                if host in url and not hit and "MeetingNotices/" not in url and "usrfiles" not in url:
                    hit.append(url)
                    calls.append(url)
                    if isinstance(first, int):
                        return R(first)
                    raise type(first, (Exception,), {})("x")
                return get(url, headers=headers, timeout=timeout, params=params)
            return g, calls
        for first, host in ((503, "doa.louisiana.gov"), ("ConnectionError", "doa.louisiana.gov"), (502, "treasury.la.gov")):
            g, calls = flaky(first, host)
            naps = []
            doc = w.run(NOW, None, get=g, sleep=naps.append)
            c = [x for x in doc["checks"] if x["source"] == "루이지애나 채권위원회 안건"][0]
            self.assertEqual(c["status"], "ok", (first, host, c))
            self.assertEqual(len([u for u in calls if host in u and "MeetingNotices/" not in u and "usrfiles" not in u]), 2)
            self.assertIn(20, naps)
        g, calls = flaky(403, "doa.louisiana.gov")
        c = [x for x in w.run(NOW, None, get=g, sleep=lambda s: None)["checks"] if x["source"] == "루이지애나 채권위원회 안건"][0]
        self.assertEqual((c["status"], c["error"]), ("partial", "행정청 게시판:HTTP 403"))   # 4xx는 다시 묻지 않는다
        self.assertEqual(len([u for u in calls if "doa.louisiana.gov" in u and "MeetingNotices/" not in u]), 1)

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


class AdemRetry(unittest.TestCase):
    """12-07: ADEM 공고 목록이 최근 10번 중 2번 ReadTimeout — 연결 단계 실패만 한 번 더."""

    def test_one_retry_after_a_timeout(self):
        calls, naps = [], []

        class ReadTimeout(Exception):
            pass

        class Resp:
            status_code, text = 200, ADEM_HTML

        def get(url, headers=None, timeout=None):
            calls.append(timeout)
            if len(calls) == 1:
                raise ReadTimeout("slow")
            return Resp()
        rows, check = w.adem(get, naps.append)
        self.assertEqual((check["status"], calls[:2], naps[0]), ("ok", [40, 75], 20))   # 그 뒤는 상세 쪽
        self.assertTrue(rows)

    def test_second_failure_and_http_errors_are_not_retried_twice(self):
        class ReadTimeout(Exception):
            pass

        def down(url, headers=None, timeout=None):
            raise ReadTimeout("slow")
        rows, check = w.adem(down, lambda s: None)
        self.assertEqual((rows, check["error"]), ([], "ReadTimeout — 다시 시도도 실패"))
        calls = []

        class R403:
            status_code, text = 403, "Forbidden"

        def forbidden(url, headers=None, timeout=None):
            calls.append(url)
            return R403()
        rows, check = w.adem(forbidden, lambda s: None)
        self.assertEqual((check["error"], len(calls)), ("HTTP 403", 1))


if __name__ == "__main__":
    unittest.main()


class BryanCounty(unittest.TestCase):
    """조지아 브라이언 카운티 의회 안건·회의록(12-06 기자 '추천대로 계속' — 현대차 메타플랜트 부지 군). 같은 날 GitHub에서 403이라 운영은 꺼 둠."""
    def setUp(self):
        self.orig, self.enabled = w.pdf_text, w.BC_ENABLED
        w.pdf_text = lambda content: bc_pdf_text(content) if content.startswith(b"%PDF-bc:") else ""
        w.BC_ENABLED = True

    def tearDown(self):
        w.pdf_text, w.BC_ENABLED = self.orig, self.enabled

    def test_auto_mode_probes_once_and_collects_only_when_open_12_06(self):
        w.BC_ENABLED = None
        now = dt.datetime(2026, 12, 4, 7, 0, tzinfo=KST)
        get, calls = fake({"pa1026-1"}, fail=("bryancountyga.gov/government",))
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        self.assertEqual(len([c for c in calls if "bryancountyga" in c]), 1)                       # 막힌 날: 목록 첫 화면 한 번뿐
        self.assertFalse([c for c in doc["checks"] if c["source"].startswith("조지아 브라이언")])    # 원천 상태엔 안 넣음
        self.assertEqual(doc["probes"]["bcboc"]["result"], "ConnectTimeout")
        self.assertNotIn("bcboc", doc["seen"])

        def blocked(url, headers=None, timeout=None, params=None):
            return R(403, "denied") if "bryancountyga" in url else get(url, headers=headers, timeout=timeout, params=params)
        doc = w.run(now, None, get=blocked, sleep=lambda s: None)
        self.assertEqual(doc["probes"]["bcboc"]["result"], "HTTP 403")
        get2, calls2 = fake({"pa1026-1"})                                                           # 열린 날: 평소 수집(처음이면 기준선)
        doc2 = w.run(now, doc, get=get2, sleep=lambda s: None)
        bc = next(c for c in doc2["checks"] if c["source"].startswith("조지아 브라이언"))
        self.assertEqual((bc["status"], doc2["probes"]["bcboc"]["result"]), ("ok", "HTTP 200"))
        self.assertTrue(doc2["seen"]["bcboc"])
        self.assertFalse([e for e in doc2["events"] if e["id"].startswith("bcboc:")])

    def test_disabled_source_is_not_fetched_or_listed_12_06(self):
        w.BC_ENABLED = False
        get, calls = fake({"pa1026-1"})
        doc = w.run(dt.datetime(2026, 12, 4, 7, 0, tzinfo=KST), None, get=get, sleep=lambda s: None)
        self.assertFalse([c for c in calls if "bryancountyga" in c])
        self.assertFalse([c for c in doc["checks"] if c["source"].startswith("조지아 브라이언")])
        self.assertNotIn("bcboc", doc["seen"])

    def test_dates_kinds_and_beat_snippets(self):
        self.assertEqual([w.bc_date(t) for t in ("December 1, 2026 Agenda", "November 17-18, 2026 Workshop Agenda", "10-12-2021 Agenda", "Agenda")],
                         ["2026-12-01", "2026-11-17", "2021-10-12", None])
        self.assertEqual([w.bc_kind(t, "안건") for t in ("November 19, 2026 BCPFA Agenda", "April 2, 2026 Agenda - Special Called Meeting",
                                                         "November 17-18, 2026 Workshop Agenda", "December 1, 2026 Agenda")],
                         ["공공시설청(BCPFA) 안건", "특별 회의 안건", "워크숍 안건", "정기 회의 안건"])
        self.assertEqual(w.bc_kind("October 6, 2026 Pre-Agenda Meeting Minutes", "회의록"), "사전 회의 회의록")
        row = w.bc_rows(BC_TEXTS["16058"])[0]
        self.assertEqual((row["company"], row["amount"]), ("현대차", None))
        self.assertIn("Execute HMGMA Indemnification Agreement and Monitoring Station MOU", row["snippet"])
        row = w.bc_rows(BC_TEXTS["16000"])[0]          # 법인 이름과 (HMGMA)가 붙어 있으면 한 대목
        self.assertEqual((row["company"], row["amount"], row["snippet"].count(" … ")), ("현대차", "$1,250,000", 0))
        # 군 문서 낱말: 'Hyundai Megasite'·'Megasite'·홀로 쓴 'Hyundai'는 현대차, 합작 배터리는 규칙대로, 다른 법인·길 이름은 뺀다
        self.assertEqual(w.bc_rows("Portions of the Hyundai Megasite are in the floodplain")[0]["company"], "현대차")
        self.assertEqual(w.bc_rows("Water and Sewer Agreement with Hyundai, as presented")[0]["company"], "현대차")
        self.assertEqual(w.bc_rows("service agreement with HL-GA Battery Company, LLC")[0]["company"], "현대차(관련 합작)")
        self.assertEqual(w.bc_rows("Hyundai Mobis Georgia water connection")[0]["company"], "현대모비스")
        self.assertEqual([w.bc_rows(t) for t in ("Hyundai Transys Georgia Seating System", "resurfacing of Hyundai Way", "Hyundai Glovis yard",
                                                 "Jernigan Road Improvements")], [[], [], [], []])
        far = "Megasite water tank. " + "x " * 400 + "HL-GA Battery Company sewer agreement."
        self.assertEqual(w.bc_rows(far)[0]["snippet"].count(" … "), 1)      # 멀리 떨어진 두 대목은 둘 다

    def test_first_run_baseline_then_new_agenda_is_b_event_and_seen_docs_are_not_downloaded(self):
        now = dt.datetime(2026, 12, 4, 7, 0, tzinfo=KST)
        get, calls = fake({"pa1026-1"})
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        bc = next(c for c in doc["checks"] if c["source"].startswith("조지아 브라이언"))
        self.assertEqual((bc["status"], bc["returned"]), ("ok", 2))
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("bcboc:")])                       # 첫 실행은 기준선
        self.assertEqual([c.rsplit("/showpublisheddocument/", 1)[1] for c in calls if "showpublisheddocument" in c],
                         ["16014/639316428253670000", "15948/639293978574330000"])                      # 최근 2개만 목록용으로 읽음
        base = [x for x in doc["notices"] if x["source"] == "bcboc"]
        self.assertEqual(base, [])                                                                          # 12-01 안건엔 출입처 줄 없음
        self.assertEqual(sorted(doc["seen"]["bcboc"]), ["15401", "15948", "15960", "15998", "16000", "16014"])
        # 다음 실행: 12-08 안건이 새로 올라옴(HMGMA 배상 협약) → B 이벤트, 본 PDF는 다시 안 받음
        agendas = [("16058", "", "December 8, 2026 Agenda")] + BC_AGENDAS
        get2, calls2 = fake({"pa1026-1"}, bc_agendas=agendas)
        doc2 = w.run(now + dt.timedelta(days=2), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("bcboc:")]
        self.assertEqual([(e["id"], e["tier"], e["kind"], e["company"], e["state"]) for e in ev],
                         [("bcboc:16058", "B", "카운티 의회 안건·회의록", "현대차", "조지아")])
        self.assertIn("조지아 브라이언 카운티 의회 정기 회의 안건(2026-12-08) 「December 8, 2026 Agenda」 · 대목 「", ev[0]["text"])
        self.assertIn("HMGMA Indemnification Agreement", ev[0]["text"])
        self.assertIn("안건은 심의 대상 — 의결·계약 확정은 회의록", ev[0]["text"])
        self.assertEqual(ev[0]["url"], "https://www.bryancountyga.gov/home/showpublisheddocument/16058")
        self.assertEqual([c for c in calls2 if "showpublisheddocument" in c], ["https://www.bryancountyga.gov/home/showpublisheddocument/16058"])
        # 그다음 실행: 새 문서 없음 → 안 받음
        get3, calls3 = fake({"pa1026-1"}, bc_agendas=agendas)
        doc3 = w.run(now + dt.timedelta(days=3), doc2, get=get3, sleep=lambda s: None)
        self.assertFalse([c for c in calls3 if "showpublisheddocument" in c])
        self.assertEqual(len([e for e in doc3["events"] if e["id"].startswith("bcboc:")]), 1)

    def test_new_minutes_with_cost_share_and_old_documents_are_seen_without_download(self):
        now = dt.datetime(2026, 12, 4, 7, 0, tzinfo=KST)
        prev = {"seen": {"bcboc": ["16014", "15960", "15948", "15998"]}}
        minutes = BC_MINUTES + [("12000", "", "June 25, 2024 Special Called Meeting Minutes")]
        get, calls = fake({"pa1026-1"}, bc_minutes=minutes)
        doc = w.run(now, prev, get=get, sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["id"].startswith("bcboc:")]
        self.assertEqual([(e["id"], e["company"]) for e in ev], [("bcboc:16000", "현대차")])
        self.assertIn("정기 회의 회의록(2026-10-13)", ev[0]["text"])
        self.assertIn("금액 $1,250,000", ev[0]["text"])
        got = [c.rsplit("/", 1)[1] for c in calls if "showpublisheddocument" in c]
        self.assertEqual(got, ["16000"])
        self.assertTrue({"12000", "15401"} <= set(doc["seen"]["bcboc"]))   # 회의일이 100일 넘은 문서(4월 특별 회의 안건·2024 회의록)는 받지 않고 본 것으로

    def test_list_failures_are_unconfirmed(self):
        now = dt.datetime(2026, 12, 4, 7, 0, tzinfo=KST)
        get, _ = fake({"pa1026-1"}, fail=("bryancountyga.gov",))
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        bc = next(c for c in doc["checks"] if c["source"].startswith("조지아 브라이언"))
        self.assertEqual(bc["status"], "failed")
        self.assertNotIn("bcboc", doc["seen"])                     # 실패한 실행은 기준선이 아니다
        get2, _ = fake({"pa1026-1"}, fail=("board-of-commissioners/minutes",))
        bc2 = next(c for c in w.run(now, None, get=get2, sleep=lambda s: None)["checks"] if c["source"].startswith("조지아 브라이언"))
        self.assertEqual((bc2["status"], bc2["error"]), ("partial", "minutes:ConnectTimeout"))


class AscensionIdb(unittest.TestCase):
    """루이지애나 어센션 패리시 산업개발위원회(IDB) 안건(12-06 — 현대제철·포스코 루이지애나 제철소 PILOT·채권)."""
    def setUp(self):
        self.orig = w.pdf_text
        w.pdf_text = lambda content: ASC_TEXTS.get(content.decode()[9:], "") if content.startswith(b"%PDF-asc:") else ""

    def tearDown(self):
        w.pdf_text = self.orig

    def test_beat_words_in_parish_documents(self):
        self.assertEqual(w.bc_rows("PILOT agreement with Hyundai Steel Company", w.ASC_BEAT)[0]["company"], "현대제철")
        self.assertEqual(w.bc_rows("Hyundai-POSCO Louisiana Steel, LLC", w.ASC_BEAT)[0]["company"], "현대제철")
        self.assertEqual(w.bc_rows("bonds for the HPLS project", w.ASC_BEAT)[0]["company"], "현대제철")
        self.assertEqual(w.bc_rows("the Hyundai project on the West Bank", w.ASC_BEAT)[0]["company"], "현대제철")
        self.assertEqual(w.bc_rows("Hyundai Glovis logistics yard", w.ASC_BEAT), [])
        self.assertEqual(w.bc_rows("CF Industries Blue Point ammonia PILOT", w.ASC_BEAT), [])
        self.assertEqual(w.bc_rows("bonds for the HPLS project"), [])          # 'HPLS'는 패리시 문서 규칙에만

    def test_first_run_baseline_then_new_agenda_with_crawl_delay(self):
        now = dt.datetime(2026, 10, 20, 7, 0, tzinfo=KST)
        waits = []
        get, calls = fake({"pa1026-1"})
        doc = w.run(now, None, get=get, sleep=waits.append)
        ac = next(c for c in doc["checks"] if c["source"].startswith("루이지애나 어센션"))
        self.assertEqual((ac["status"], ac["returned"]), ("ok", 1))
        self.assertEqual([c for c in calls if c.startswith(ASC_UP)], [f"{ASC_UP}2026/09/IDB-Agenda-10.1.26.pdf"])   # 최근 1개만 목록용
        self.assertIn(w.ASC_DELAY, waits)
        self.assertEqual(sorted(doc["seen"]["ascidb"]), [f"{ASC_UP}2026/03/IDB-Agenda-3.24.26.pdf", f"{ASC_UP}2026/09/IDB-Agenda-10.1.26.pdf"])
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("ascidb:")])
        page = ASC_HTML.replace("</ul>", f'<li><a href="{ASC_UP}2026/12/IDB-Agenda-12.10.26.pdf">IDB Meeting December 10, 2026</a></li>\n</ul>')
        get2, calls2 = fake({"pa1026-1"}, asc=page)
        doc2 = w.run(now + dt.timedelta(days=2), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("ascidb:")]
        self.assertEqual([(e["id"], e["tier"], e["kind"], e["company"], e["state"]) for e in ev],
                         [("ascidb:IDB-Agenda-12.10.26", "B", "패리시 산업개발위원회 안건", "현대제철", "루이지애나")])
        self.assertIn("루이지애나 어센션 패리시 산업개발위원회(IDB) 안건(2026-12-10) 「IDB Meeting December 10, 2026」 · 금액 $5,800,000,000 · 대목 「", ev[0]["text"])
        self.assertIn("PILOT·채권 승인·발행 확정 아님", ev[0]["text"])
        self.assertEqual([c for c in calls2 if c.startswith(ASC_UP)], [f"{ASC_UP}2026/12/IDB-Agenda-12.10.26.pdf"])

    def test_page_without_links_or_error_is_unconfirmed(self):
        now = dt.datetime(2026, 12, 4, 7, 0, tzinfo=KST)
        get, _ = fake({"pa1026-1"}, asc="<p>maintenance</p>")
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        ac = next(c for c in doc["checks"] if c["source"].startswith("루이지애나 어센션"))
        self.assertEqual((ac["status"], ac["error"]), ("failed", "안건 링크 없음(화면 바뀜?)"))
        self.assertNotIn("ascidb", doc["seen"])


class TennesseeFundingBoard(unittest.TestCase):
    """테네시 주 기금위원회 안건·회의 공고(12-06 — 고려아연 미국 제련소 FastTrack 보조금 4500만 달러가 실린 기관)."""
    def setUp(self):
        self.orig = w.pdf_text
        w.pdf_text = lambda content: TN_TEXTS.get(content.decode()[8:], "") if content.startswith(b"%PDF-tn:") else ""

    def tearDown(self):
        w.pdf_text = self.orig

    def test_project_lines_grants_and_months(self):
        rows = w.tn_rows(TN_KZ)
        self.assertEqual([(r["company"], r["amount"]) for r in rows],
                         [("고려아연", "FastTrack Job Training Assistance Grant $2,400,000 · FastTrack Economic Development Grant $45,000,000")])
        self.assertNotIn("$1,000,000", rows[0]["snippet"])                 # 앞 사업(알루 머티리얼즈) 금액이 섞이지 않는다
        self.assertTrue(rows[0]["snippet"].startswith("Korea Zinc Company, Limited and CRUCIBLE METALS"))
        table = ("Company Location FastTrack Grant Type Amount Durable Products LLC Crossville Economic Development $900,000 LG Chem Tennessee, Inc. "
                 "Clarksville Job Training Assistance $3,000,000 Acme Corp Nashville Economic Development $500,000")
        self.assertEqual([(r["company"], r["snippet"], r["amount"]) for r in w.tn_rows(table)],
                         [("LG화학", "LG Chem Tennessee, Inc. Clarksville Job Training Assistance $3,000,000", "Job Training Assistance $3,000,000")])
        self.assertEqual(w.tn_rows("Crucible Metals, LLC – Clarksville Site Development Grant $5,000,000")[0]["company"], "고려아연")
        self.assertEqual(w.tn_months(dt.datetime(2026, 12, 6, tzinfo=KST)), ["2026-11", "2026-12", "2027-01"])
        self.assertEqual(w.tn_months(dt.datetime(2026, 1, 31, tzinfo=KST)), ["2025-12", "2026-01", "2026-02"])

    def test_first_run_baseline_then_new_meeting_notice_and_agenda_make_one_event_per_company(self):
        now = dt.datetime(2026, 12, 6, 7, 0, tzinfo=KST)
        get, calls = fake({"pa1026-1"})
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        tc = next(c for c in doc["checks"] if c["source"].startswith("테네시 주 기금"))
        self.assertEqual((tc["status"], tc["returned"]), ("ok", 1))
        self.assertFalse([c for c in calls if "meeting-packets" in c])                # 회의 자료집(수백 쪽)은 받지 않는다
        self.assertEqual(len(doc["seen"]["tnsfb"]), 4)                                 # 11-09·11-23 안건·공고 — 기준선
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("tnsfb:")])
        get2, calls2 = fake({"pa1026-1"}, tn_days=("2026/11/9", "2026/11/23", "2026/12/14"))
        doc2 = w.run(now + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("tnsfb:")]
        self.assertEqual([(e["id"], e["tier"], e["kind"], e["company"], e["state"]) for e in ev],
                         [("tnsfb:2026-12-14:고려아연", "B", "주 기금위원회 안건(보조금)", "고려아연", "테네시")])
        self.assertIn("테네시 주 기금위원회 안건(2026-12-14 회의) · 보조금 FastTrack Job Training Assistance Grant $2,400,000 · "
                      "FastTrack Economic Development Grant $45,000,000 · 사업 줄 「Korea Zinc Company", ev[0]["text"])
        self.assertIn("보조금은 일자리·투자 조건부", ev[0]["text"])
        self.assertEqual(sorted(c.rsplit("/", 1)[1] for c in calls2 if "/tsfb/documents/" in c), ["SFBAgenda2026.12.14.pdf", "SFBNoticeofMeeting2026.12.14.pdf"])

    def test_calendar_failures_are_unconfirmed(self):
        now = dt.datetime(2026, 12, 6, 7, 0, tzinfo=KST)
        get, _ = fake({"pa1026-1"}, fail=("sgf-calendar.",))
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        tc = next(c for c in doc["checks"] if c["source"].startswith("테네시 주 기금"))
        self.assertEqual(tc["status"], "failed")
        self.assertNotIn("tnsfb", doc["seen"])


class TennesseeTdec(unittest.TestCase):
    """테네시 환경보존부(TDEC) 대기·수질 공고(12-06 — 고려아연 미국 제련소 하천 변경 허가 공청회가 실린 화면)."""
    def test_items_take_dated_heads_and_child_links(self):
        items = w.tdec_items(TDEC_WATER)
        crucible = [x for x in items if "Crucible" in x[1]]
        self.assertEqual(len(crucible), 1)                                     # 상위 항목 글(더 긴 글)과 하위 링크가 한 줄로
        day, text, u = crucible[0]
        self.assertEqual(day, "2026-10-13")
        self.assertTrue(text.startswith("NRS26.194 – Crucible Metals, LLC proposes unavoidable permanent impacts"))
        self.assertEqual(u, "https://www.tn.gov/content/dam/tn/environment/water/water-public-notices/ppo_water_2026-10-13-nru-arap-nrs26.194-noph.pdf")
        self.assertEqual([x[0] for x in w.tdec_items(TDEC_AIR)], ["2026-12-03"])

    def test_baseline_then_new_beat_notice_is_event_and_old_one_is_list_only(self):
        now = dt.datetime(2026, 12, 6, 7, 0, tzinfo=KST)
        get, _ = fake({"pa1026-1"}, tdec_water="<p>x</p>")
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        self.assertEqual(next(c for c in doc["checks"] if c["source"].startswith("테네시 환경"))["status"], "partial")
        self.assertEqual(doc["seen"]["tdec"], ["air"])                           # 12-06: 읽은 화면만 기준선 — 못 읽은 수질 화면은 다음에
        get, _ = fake({"pa1026-1"})
        doc = w.run(now, doc, get=get, sleep=lambda s: None)
        self.assertEqual(doc["seen"]["tdec"], ["air", "water"])                  # 수질 화면은 이 실행이 기준선(이벤트 없음)
        base = [x for x in doc["notices"] if x["source"] == "tdec"]
        self.assertEqual([(x["company"], x.get("baseline")) for x in base], [("고려아연", True)])
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("tdec:")])
        air = TDEC_AIR.replace("<p><strong>December 3, 2026</strong></p><ul>", (
            "<p><strong>December 5, 2026</strong></p><ul><li>Air Pollution Control Construction Permit Application for the following facility: "
            "The applicant is Crucible Metals, LLC with a mailing address of 1800 Zinc Plant Road, Clarksville, TN 37040. The applicant seeks to obtain an "
            "air contaminant permit for construction of a new zinc smelter. <a title=\"View\" href=\"/content/dam/tn/environment/air/documents/publicnotices/"
            "apc_ppo-crucible-metals-631234.pdf\">View</a></li></ul><p><strong>December 3, 2026</strong></p><ul>"))
        old_water = (TDEC_WATER.replace("NRS26.194", "NRS25.100").replace("nrs26.194", "nrs25.100").replace("October 13, 2026", "June 2, 2026")
                     .replace("2026-10-13", "2026-06-02"))
        get2, _ = fake({"pa1026-1"}, tdec_air=air, tdec_water=TDEC_WATER + old_water)
        doc2 = w.run(now + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("tdec:")]
        self.assertEqual([(e["id"], e["tier"], e["company"], e["state"]) for e in ev], [("tdec:air:apc_ppo-crucible-metals-631234", "A", "고려아연", "테네시")])
        self.assertIn("테네시 환경보존부(TDEC) 대기 공고(2026-12-05) · 「Air Pollution Control Construction Permit Application", ev[0]["text"])
        old = next(x for x in doc2["notices"] if x["id"] == "tdec:water:ppo_water_2026-06-02-nru-arap-nrs25.100-noph")   # 6월 게시 공고 — 목록에만
        self.assertEqual((old["posted"], old["company"]), ("2026-06-02", "고려아연"))

    def test_connection_error_retries_once_and_old_true_seen_means_both_pages_12_06(self):
        tries, waits = [], []

        def get(url, headers=None, timeout=None, params=None):
            tries.append(url)
            if url == w.TDEC_PAGES[0][2] and tries.count(url) == 1:
                raise type("ConnectionError", (Exception,), {})("reset")
            return R(200, TDEC_AIR if url == w.TDEC_PAGES[0][2] else TDEC_WATER)
        rows, check = w.tdec(get, waits.append)
        self.assertEqual((check["status"], check["okPages"], waits.count(w.TDEC_RETRY_SECONDS)), ("ok", ["air", "water"], 1))
        self.assertEqual([r["company"] for r in rows], ["고려아연"])
        # 옛 저장 결과(seen tdec=True)는 두 화면 모두 기준선이 잡힌 것으로 — 새 공고는 이벤트
        now = dt.datetime(2026, 12, 6, 7, 0, tzinfo=KST)
        get2, _ = fake({"pa1026-1"})
        doc = w.run(now, {"seen": {"tdec": True}}, get=get2, sleep=lambda s: None)
        self.assertEqual(doc["seen"]["tdec"], ["air", "water"])


class LouisianaLedNews(unittest.TestCase):
    """루이지애나 경제개발청(LED) 보도자료(12-06)."""
    def test_posts_from_page_data_and_beat_titles(self):
        posts = w.led_posts(LED_HTML)
        self.assertEqual([(d, u) for d, u, _ in posts], [("2026-12-04", "/news/hughes-machine-shop-invests-2-85-million"),
                                                       ("2026-08-18", "/news/momentum-in-action-hyundai-steel-opportunity-takes-shape")])
        self.assertEqual(posts[0][2], "Hughes Machine Shop Invests $2.85 Million to Expand Precision Manufacturing in Bogalusa")
        rows, check = w.led_news(lambda url, headers=None, timeout=None: R(200, LED_HTML))
        self.assertEqual(([r["company"] for r in rows], check["returned"]), (["현대제철"], 2))
        rows, check = w.led_news(lambda url, headers=None, timeout=None: R(200, "<html></html>"))
        self.assertEqual((rows, check["status"]), ([], "failed"))

    def test_baseline_then_new_beat_post_is_event_old_post_list_only(self):
        now = dt.datetime(2026, 12, 6, 7, 0, tzinfo=KST)
        get, _ = fake({"pa1026-1"})
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        self.assertTrue(doc["seen"]["ledn"])
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("ledn:")])
        page = LED_HTML.replace('"}}}</script>', led_post("2026-12-05", "lotte-chemical-louisiana-expands-lake-charles",
                                                          "Lotte Chemical Louisiana Expands Lake Charles Complex") + '"}}}</script>')
        page = page.replace(led_post("2026-08-18", "momentum-in-action-hyundai-steel-opportunity-takes-shape", "Momentum in Action: Hyundai Steel Opportunity Takes Shape"),
                            led_post("2026-08-18", "hyundai-steel-workforce", "Hyundai Steel Workforce Update"))
        get2, _ = fake({"pa1026-1"}, led=page)
        doc2 = w.run(now + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("ledn:")]
        self.assertEqual([(e["id"], e["tier"], e["kind"], e["company"]) for e in ev],
                         [("ledn:lotte-chemical-louisiana-expands-lake-charles", "B", "주 경제개발청 보도자료", "롯데케미칼")])   # 8월 글은 목록에만
        self.assertIn("루이지애나 경제개발청(LED) 보도자료(2026-12-05) 「Lotte Chemical Louisiana Expands Lake Charles Complex」", ev[0]["text"])


class AlabamaCommerceNews(unittest.TestCase):
    """앨라배마 상무부(Made in Alabama) 소식(12-06)."""
    def test_posts_dates_and_beat_titles(self):
        posts = w.al_posts(AL_HTML)
        self.assertEqual([(d, t) for d, _, t in posts], [("2026-11-18", "Niron Magnetics announces $1.8B investment in Alabama, creating 700 jobs"),
                                                       ("2026-10-28", "Hyundai Motor Manufacturing, officials celebrate major expansion")])
        self.assertEqual(next(k for k, rx in w.AL_BEAT if rx.search("Hyundai Motor Manufacturing, officials celebrate major expansion")), "현대차")
        self.assertEqual(next(k for k, rx in w.AL_BEAT if rx.search("Hyundai Power Transformers adds Montgomery line")), "HD현대일렉트릭")
        self.assertEqual(next(k for k, rx in w.AL_BEAT if rx.search("Hyundai to build new parts center in Montgomery")), "현대차")
        self.assertIsNone(next((k for k, rx in w.AL_BEAT if rx.search("Hyundai Glovis opens yard")), None))

    def test_baseline_then_new_beat_post_is_event(self):
        now = dt.datetime(2026, 12, 6, 7, 0, tzinfo=KST)
        get, _ = fake({"pa1026-1"})
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        self.assertTrue(doc["seen"]["alcom"])
        self.assertEqual([(x["company"], x.get("baseline")) for x in doc["notices"] if x["source"] == "alcom"], [("현대차", True)])
        page = al_item("hl-mando-expands-opelika-plant", "2026/12", "HL Mando expands Opelika plant, adding 120 jobs", "December 5, 2026") + AL_HTML
        get2, _ = fake({"pa1026-1"}, al=page)
        doc2 = w.run(now + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("alcom:")]
        self.assertEqual([(e["id"], e["tier"], e["kind"], e["company"]) for e in ev], [("alcom:hl-mando-expands-opelika-plant", "B", "주 경제개발청 보도자료", "HL만도")])
        self.assertIn("앨라배마 상무부(Made in Alabama) 소식(2026-12-05) 「HL Mando expands Opelika plant, adding 120 jobs」", ev[0]["text"])

    def test_zero_rows_say_whether_page_was_a_check_screen_12_22(self):
        # 12-22: 앨라배마 두 곳이 'HTTP 200인데 0줄'로만 실패 — 형식 바뀜인지 확인 화면인지 기록에 남긴다
        now = dt.datetime(2026, 12, 22, 7, 0, tzinfo=KST)
        check = "<html><head><title>Just a moment...</title></head><body><div id='cf-chl-widget'></div></body></html>"
        get, _ = fake({"pa1026-1"}, al=check, alwarn="<html><head><title>WARN List | Alabama</title></head><body><p>moved</p></body></html>")
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        al = next(c for c in doc["checks"] if c["source"].startswith("앨라배마 상무부"))
        self.assertEqual(al["status"], "failed")
        self.assertIn("글 목록 0줄 — 형식 바뀜일 수 있음(제목 Just a moment... · ", al["error"])
        self.assertIn("확인 화면 표시: Cloudflare 확인 화면", al["error"])
        aw = next(c for c in doc["checks"] if c["source"].startswith("앨라배마 대량 해고"))
        self.assertEqual(aw["status"], "failed")
        self.assertIn("표 0줄 — 형식 바뀜일 수 있음(제목 WARN List | Alabama · ", aw["error"])
        self.assertNotIn("확인 화면", aw["error"])

    def test_http_403_pages_are_probes_not_failures_12_06(self):
        now = dt.datetime(2026, 12, 6, 7, 0, tzinfo=KST)
        base, _ = fake({"pa1026-1"})

        def air_blocked(url, headers=None, timeout=None, params=None):
            return R(403, "denied") if url == w.TDEC_PAGES[0][2] else base(url, headers=headers, timeout=timeout, params=params)
        doc = w.run(now, None, get=air_blocked, sleep=lambda s: None)
        tc = next(c for c in doc["checks"] if c["source"].startswith("테네시 환경"))
        self.assertEqual((tc["status"], tc["blocked"], doc["probes"]["tdec"]["result"]), ("ok", ["air"], "HTTP 403 · 대기"))
        self.assertEqual(doc["seen"]["tdec"], ["water"])                       # 읽은 화면만 기준선

        def all_blocked(url, headers=None, timeout=None, params=None):
            return R(403, "denied") if "www.tn.gov/environment" in url else base(url, headers=headers, timeout=timeout, params=params)
        doc2 = w.run(now, doc, get=all_blocked, sleep=lambda s: None)
        self.assertFalse([c for c in doc2["checks"] if c["source"].startswith("테네시 환경")])   # 원천 상태 경고에 안 넣음
        self.assertEqual(doc2["probes"]["tdec"]["result"], "HTTP 403 · 대기·수질")
        self.assertEqual(doc2["seen"]["tdec"], ["water"])


class GeorgiaGovernorNews(unittest.TestCase):
    """조지아 주지사 보도자료(12-06)."""
    def test_posts_and_beat_words(self):
        posts = w.ga_gov_posts(GA_HTML)
        self.assertEqual([(d, t) for d, _, t in posts], [("2026-11-17", "Gov. Kemp: HDI America Invests $47 Million in Candler County"),
                                                       ("2026-10-02", "Gov. Kemp: Hanwha Qcells Expands Cartersville Solar Campus")])
        co = lambda t: next((k for k, rx in w.GA_BEAT if rx.search(t)), None)    # noqa: E731
        self.assertEqual([co(t) for t in ("Gov. Kemp: Hanwha Qcells Expands Cartersville Solar Campus", "Kia Celebrates 20 Years in West Point",
                                          "Hyundai Mobis to Build Second Plant in Richmond Hill", "Hyundai Metaplant supplier Seoyon E-Hwa adds jobs",
                                          "Hyundai Transys expands in West Point", "HDI America Invests $47 Million")],
                         ["한화솔루션", "기아", "현대모비스", "현대차", None, None])

    def test_baseline_then_new_beat_release_and_old_list_only(self):
        now = dt.datetime(2026, 12, 6, 7, 0, tzinfo=KST)
        get, _ = fake({"pa1026-1"})
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        self.assertTrue(doc["seen"]["gagov"])
        self.assertEqual([(x["company"], x.get("baseline")) for x in doc["notices"] if x["source"] == "gagov"], [("한화솔루션", True)])
        page = ga_item("2026-12-05", "gov-kemp-kumho-tire-georgia-expands-macon", "Gov. Kemp: Kumho Tire Georgia Expands Macon Plant", "December 5, 2026") + GA_HTML
        get2, _ = fake({"pa1026-1"}, ga=page)
        doc2 = w.run(now + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("gagov:")]
        self.assertEqual([(e["id"], e["company"], e["tier"]) for e in ev], [("gagov:gov-kemp-kumho-tire-georgia-expands-macon", "금호타이어", "B")])
        self.assertIn("조지아 주지사 보도자료(2026-12-05) 「Gov. Kemp: Kumho Tire Georgia Expands Macon Plant」", ev[0]["text"])


class TennesseeEcdNews(unittest.TestCase):
    """테네시 경제개발부(TNECD) 소식(12-06)."""
    def test_posts_and_baseline_then_new_beat_post(self):
        self.assertEqual([(d, s_, t) for d, s_, t in w.tn_ecd_posts(TN_ECD_HTML)],
                         [("2026-11-24", "c-wood-lumber-to-expand-wood-drying-presence-in-wayne-county", "C-Wood Lumber to Expand Wood Drying Presence in Wayne County"),
                          ("2026-09-30", "lg-chem-to-expand-clarksville-cathode-plant", "LG Chem to Expand Clarksville Cathode Plant")])
        now = dt.datetime(2026, 12, 6, 7, 0, tzinfo=KST)
        get, _ = fake({"pa1026-1"})
        doc = w.run(now, None, get=get, sleep=lambda s: None)
        self.assertEqual([(x["company"], x.get("baseline")) for x in doc["notices"] if x["source"] == "tnecd"], [("LG화학", True)])
        page = tn_ecd_item("crucible-metals-breaks-ground-in-clarksville", "December 5, 2026", "Crucible Metals Breaks Ground in Clarksville") + TN_ECD_HTML
        get2, _ = fake({"pa1026-1"}, tnecd=page)
        doc2 = w.run(now + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("tnecd:")]
        self.assertEqual([(e["id"], e["company"], e["tier"]) for e in ev], [("tnecd:crucible-metals-breaks-ground-in-clarksville", "고려아연", "B")])
        self.assertIn("테네시 경제개발부(TNECD) 소식(2026-12-05) 「Crucible Metals Breaks Ground in Clarksville」", ev[0]["text"])


class LouisianaCoastal(unittest.TestCase):
    """루이지애나 연안관리국(DCE) 공고(12-06)."""
    NOW = dt.datetime(2026, 12, 6, 22, 0, tzinfo=KST)

    def test_items_fields_and_beat_rule(self):
        items, sections = w.lacup_items(LACUP_HTML)
        self.assertEqual(sections, 4)
        self.assertEqual([(x["no"], x["applicant"], x["parish"], x["posted"], x["deadline"]) for x in items][:2],
                         [("P20260983", "Warren Paving, Inc.", "Terrebonne Parish", "2026-12-02", "2026-12-27"),
                          ("P20260990", "Port of South Louisiana", "Ascension Parish", "2026-12-04", "2026-12-29")])
        self.assertEqual((items[-1]["no"], items[-1]["applicant"], items[-1]["title"], items[-1]["kind"]),
                         ("C20260180", "NOAA", "Raccoon Island Restoration Project", "연방 사업 일치성 검토 공고"))
        rows, check = w.la_coastal(lambda url, headers=None, timeout=None: R(200, LACUP_HTML))
        self.assertEqual((check["status"], check["returned"]), ("ok", 5))
        # RiverPlex 부두 → 현대제철, 롯데케미칼 루이지애나 → 롯데케미칼, 현대차 딜러('Hyundai of Houma')는 뺀다
        self.assertEqual([(x["id"], x["company"]) for x in rows], [("lacup:P20260990", "현대제철"), ("lacup:P20260700", "롯데케미칼")])
        self.assertEqual(rows[0]["url"], "https://sonlite.dnr.state.la.us/dnrservices/redirectUrl.jsp?dID=23533001")

    def test_first_run_recent_beat_notice_is_new_old_one_list_only_then_new_notice(self):
        get, _ = fake({"pa1026-1"})
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["id"].startswith("lacup:")]
        self.assertEqual([(e["id"], e["company"], e["tier"], e["kind"]) for e in ev], [("lacup:P20260990", "현대제철", "A", "주 연안 이용 허가 공고")])
        self.assertIn("루이지애나 연안관리국(DCE) 연안 이용 허가(CUP) 신청 공고(2026-12-04) · P20260990 · 신청 Port of South Louisiana · "
                      "사업 「Ascension RiverPlex Megadoc - Construct Deep-Water Dock」 · Ascension Parish · 의견 마감 2026-12-29", ev[0]["text"])
        self.assertTrue({x["id"]: x for x in doc["notices"]}["lacup:P20260700"]["baseline"])   # 10-01 공고는 14일 밖 — 기준선
        self.assertTrue(doc["seen"]["lacup"])
        page = LACUP_HTML.replace(LACUP_CUP, lacup_p("P20261001", "LOTTE CHEMICAL LOUISIANA, LLC", 23540000, "Ethane Cracker Expansion Fill", "Calcasieu Parish",
                                                     "12/06/2026", "12/31/2026") + LACUP_CUP)
        get2, _ = fake({"pa1026-1"}, lacup=page)
        doc2 = w.run(self.NOW + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        ev2 = [e for e in doc2["events"] if e["id"].startswith("lacup:") and e["detectedAt"] == doc2["generatedAt"]]
        self.assertEqual([(e["id"], e["company"], e["tier"]) for e in ev2], [("lacup:P20261001", "롯데케미칼", "A")])

    def test_http_403_is_probe_not_failure_and_no_baseline(self):
        get, _ = fake({"pa1026-1"}, lacup=R(403, "blocked"), mvn=R(403, "blocked"))
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual({k: v["result"] for k, v in doc["probes"].items() if k in ("lacup", "mvn")}, {"lacup": "HTTP 403", "mvn": "HTTP 403"})
        self.assertEqual(doc["probes"]["mvn"]["label"], "미 육군 공병대 뉴올리언스 지구 허가 공고")
        self.assertFalse([c for c in doc["checks"] if c["source"].startswith(("루이지애나 연안", "미 육군"))])
        self.assertNotIn("lacup", doc["seen"])
        self.assertNotIn("mvn", doc["seen"])


class UsaceMvn(unittest.TestCase):
    """미 육군 공병대 뉴올리언스 지구 허가 신청 공고(12-06)."""
    NOW = dt.datetime(2026, 12, 6, 22, 0, tzinfo=KST)

    def test_list_and_article_fields(self):
        items = w.mvn_list(MVN_LIST_HTML)
        self.assertEqual([(x["aid"], x["no"], x["posted"], x["deadline"]) for x in items],
                         [("4661000", "MVN-2025-00371-CF", "2026-12-01", "2026-12-31"), ("4655987", "MVN-2015-01826-CF", "2026-11-30", "2026-12-20"),
                          ("4600000", "MVN-2024-00100-EPP", "2026-09-01", "2026-10-01")])
        self.assertEqual(items[0]["summary"], "Construct a multi-use deep-water dock on the Mississippi River.")
        text, applicant, work = w.mvn_fields(mvn_article(4661000))
        self.assertEqual(applicant, "Port of South Louisiana 1720 LA-44 Reserve, LA 70084")
        self.assertTrue(work.startswith("The applicant requests authorization to construct the Ascension RiverPlex Megadoc"))

    def test_first_run_opens_only_recent_new_notices_with_delay_then_skips_seen(self):
        get, calls = fake({"pa1026-1"})
        waits = []
        doc = w.run(self.NOW, None, get=get, sleep=waits.append)
        opened = [c for c in calls if "/Public-Notices/Article/" in c]
        self.assertEqual(opened, [MVN_ART_URL.format(aid=4661000, slug="mvn-2025-00371-cf"), MVN_ART_URL.format(aid=4655987, slug="mvn-2015-01826-cf")])
        self.assertEqual(waits.count(w.MVN_DELAY), 2)
        ev = [e for e in doc["events"] if e["id"].startswith("mvn:")]
        self.assertEqual([(e["id"], e["company"], e["tier"], e["kind"]) for e in ev], [("mvn:4661000", "현대제철", "A", "미 공병대 허가 신청 공고")])
        self.assertIn("미 육군 공병대 뉴올리언스 지구 허가 신청 공고(2026-12-01) · MVN-2025-00371-CF · 신청인 Port of South Louisiana", ev[0]["text"])
        self.assertIn("의견 마감 2026-12-31", ev[0]["text"])
        self.assertEqual(sorted(doc["seen"]["mvn"]), ["4600000", "4655987", "4661000"])   # 9-01 공고는 열지 않고 본 것으로
        get2, calls2 = fake({"pa1026-1"})
        w.run(self.NOW + dt.timedelta(hours=12), doc, get=get2, sleep=lambda s: None)
        self.assertFalse([c for c in calls2 if "/Public-Notices/Article/" in c])

    def test_failed_article_is_retried_next_run_and_cap(self):
        get, _ = fake({"pa1026-1"}, mvn_fail=(4661000,))
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        c = next(c for c in doc["checks"] if c["source"].startswith("미 육군"))
        self.assertEqual((c["status"], c["read"]), ("partial", 1))
        self.assertNotIn("4661000", doc["seen"]["mvn"])
        get2, calls2 = fake({"pa1026-1"})
        doc2 = w.run(self.NOW + dt.timedelta(hours=12), doc, get=get2, sleep=lambda s: None)
        self.assertEqual([c for c in calls2 if "/Public-Notices/Article/" in c], [MVN_ART_URL.format(aid=4661000, slug="mvn-2025-00371-cf")])
        self.assertEqual([e["id"] for e in doc2["events"] if e["id"].startswith("mvn:")], ["mvn:4661000"])
        many = "<ul>" + "".join(mvn_li(4670000 + i, f"MVN-2026-0090{i}-CF", "12/5/2026", "12/30/2026", "Fill.") for i in range(6)) + "</ul>"
        rows, got, check = w.usace_mvn(self.NOW, set(), fake({"pa1026-1"}, mvn=many)[0], lambda s: None, False)
        self.assertEqual((check["read"], check["pending"]), (0, 2))   # 본문 없는 공고(404)는 실패로 다음에 — 넷까지만 연다


class VirginiaMrc(unittest.TestCase):
    """버지니아 해양자원위원회(VMRC) 습지·수면 허가 공고·안건(12-07) — LS전선 미국 법인 체서피크 공장 부두."""
    NOW = dt.datetime(2026, 12, 7, 7, 0, tzinfo=KST)
    DOCS = {"HM_PN_11-17-2026.shtm": VMRC_NOTICE, "ca20261117.shtm": VMRC_AGENDA}

    def test_links_paragraphs_and_rows(self):
        links = w.vmrc_links(VMRC_CAL_HTML)
        self.assertEqual(links, [("https://mrc.virginia.gov/Notices/2026/HM_PN_11-17-2026.shtm", "습지·수면 허가 공청회 공고", "2026-11-17"),
                                 ("https://mrc.virginia.gov/Commission_Agendas/ca20261117.shtm", "위원회 안건", "2026-11-17"),
                                 ("https://mrc.virginia.gov/Commission_Minutes/VMRC_FINAL_minutes_10-27-2026.pdf", "위원회 회의록(의결)", "2026-10-27"),
                                 ("https://mrc.virginia.gov/Notices/2026/HM_PN_06-23-2026.shtm", "습지·수면 허가 공청회 공고", "2026-06-23")])
        rows, n = w.vmrc_rows(VMRC_NOTICE)
        self.assertEqual(n, 2)
        self.assertEqual([(x["company"], x["no"], x["applicant"]) for x in rows], [("LS전선", "2026-1580", "LS GreenLink USA")])
        self.assertIn("open-pile pier", rows[0]["text"])                   # 짧은 머리에 다음 단락(공사 설명)을 붙인다
        self.assertNotIn("Colonial", rows[0]["text"])
        rows, n = w.vmrc_rows(VMRC_AGENDA)
        self.assertEqual((n, [(x["company"], x["no"], x["applicant"]) for x in rows]), (2, [("LS전선", "26-1580", "LS GREENLINK USA")]))
        self.assertEqual(w.vmrc_rows(VMRC_PLAIN)[0], [])

    def test_first_run_is_baseline_then_new_document_is_an_event(self):
        get, calls = fake({"pa1026-1"}, vmrc_docs=self.DOCS)
        waits = []
        doc = w.run(self.NOW, None, get=get, sleep=waits.append)
        opened = [c for c in calls if c.startswith(w.VMRC_SITE) and c.endswith(".shtm") and "calendar" not in c]
        self.assertEqual(len(opened), 2)                                    # 첫 실행은 최근 둘만 목록용으로
        c = next(c for c in doc["checks"] if c["source"].startswith("버지니아 해양"))
        self.assertEqual((c["status"], c["returned"], c["documents"]), ("ok", 4, 2))
        rows = [x for x in doc["notices"] if x["source"] == "vamrc"]
        self.assertEqual(sorted(x["appNo"] for x in rows), ["VMRC #2026-1580", "VMRC #26-1580"])
        self.assertTrue(all(x.get("baseline") for x in rows))               # 회의 11-17 — 14일 넘어 기준선
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("vamrc:")])
        self.assertEqual(len(doc["seen"]["vamrc"]), 4)                      # 6-23 공고는 120일 밖 — 열지 않고 본 것으로(10-27 회의록은 기준선)
        cal2 = VMRC_CAL_HTML.replace("<ul>", '<ul><li><a href="\\Notices\\2026\\HM_PN_12-01-2026.shtm">Habitat Notice</a></li>')
        get2, calls2 = fake({"pa1026-1"}, vmrc_cal=cal2, vmrc_docs={"HM_PN_12-01-2026.shtm": VMRC_NOTICE.replace("2026-1580", "2026-1702")})
        doc2 = w.run(self.NOW + dt.timedelta(hours=24), doc, get=get2, sleep=lambda s: None)
        self.assertEqual([c for c in calls2 if c.endswith(".shtm") and "calendar" not in c], ["https://mrc.virginia.gov/Notices/2026/HM_PN_12-01-2026.shtm"])
        ev = [e for e in doc2["events"] if e["id"].startswith("vamrc:")]
        self.assertEqual([(e["id"], e["company"], e["tier"], e["kind"]) for e in ev], [("vamrc:2026-1702:2026-12-01", "LS전선", "A", "주 해양자원위원회 허가 공고·안건")])
        self.assertIn("버지니아 해양자원위원회(VMRC) 습지·수면 허가 공청회 공고(2026-12-01 회의) · VMRC #2026-1702 · 신청 LS GreenLink USA", ev[0]["text"])
        self.assertIn("허가·착공 확정 아님", ev[0]["text"])

    def test_robots_that_block_ai_agents_stop_collection(self):
        for robots in ("User-agent: ClaudeBot\nDisallow: /\n", "User-agent: anthropic-ai\nDisallow: /Notices/\n"):
            get, calls = fake({"pa1026-1"}, vmrc_robots=robots)
            rows, got, check = w.va_mrc(self.NOW, set(), get, lambda s: None, True)
            self.assertEqual((rows, got, check["status"]), ([], [], "blocked"))
            self.assertIn("robots.txt가", check["error"])
            self.assertNotIn(w.VMRC_CAL, calls)                             # 일정 화면도 열지 않는다
        get, _ = fake({"pa1026-1"}, vmrc_robots="User-agent: ClaudeBot\nDisallow: /\n")
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        self.assertFalse([c for c in doc["checks"] if c["source"].startswith("버지니아 해양")])   # 원천 경고 대신 probes
        self.assertEqual(doc["probes"]["vamrc"]["label"], "버지니아 해양자원위원회(VMRC) 습지·수면 허가 공고·안건")
        # robots.txt가 없으면(404) 읽고, 서버 오류면 판단 보류(이번 실행은 안 읽음 — 실패로 남김)
        self.assertEqual(w.va_mrc(self.NOW, set(), fake({"pa1026-1"}, vmrc_robots=R(404))[0], lambda s: None, True)[2]["status"], "ok")
        self.assertEqual(w.va_mrc(self.NOW, set(), fake({"pa1026-1"}, vmrc_robots=R(503))[0], lambda s: None, True)[2]["status"], "failed")
        for code in (406, 429):                                # 12-17: 요청 꼴 탓·호출 제한은 '없음'이 아니라 판단 보류
            self.assertEqual(w.va_mrc(self.NOW, set(), fake({"pa1026-1"}, vmrc_robots=R(code))[0], lambda s: None, True)[2]["status"], "failed")
        # 12-17: 'Allow: /' 다음 'Disallow: /calendar' — 3.12 robotparser는 처음 맞는 Allow로 허용, RFC 9309(가장 긴 규칙)는 막음
        ok, why, _ = w.robots_allows(lambda *a, **k: R(200, "User-agent: *\nAllow: /\nDisallow: /calendar\n"), w.VMRC_SITE, ("/calendar.shtm",))
        self.assertFalse(ok)
        self.assertIn("/calendar.shtm를 막음", why)                     # 3.12에선 RFC 쪽 규칙('Disallow: /calendar')이 괄호로 붙는다
        self.assertEqual(w.robots_allows(lambda *a, **k: R(200, "User-agent: *\nCrawl-delay: 7\n"), w.VMRC_SITE, ("/calendar.shtm",))[2], 7.0)
        waits = []
        w.va_mrc(self.NOW, set(), fake({"pa1026-1"}, vmrc_robots="User-agent: *\nCrawl-delay: 8\n")[0], waits.append, True)
        self.assertIn(8.0, waits)                                           # 요청 간격을 따른다

    def test_calendar_rolled_to_next_year_reads_the_year_pages_12_17(self):
        """12-17: 일정 화면이 2027 일정으로 넘어가고 지난 공고·안건은 calendar2026.shtm으로 — 12-16 22시부터 '링크 0개'였다.
        해마다 쪽 링크 모양은 탐침(고리 꼴)에서 본 'calendarYYYY.shtm', 공고 링크는 역슬래시 대신 '/'."""
        cal = ('<h2>2027 Meeting Schedule</h2><ul><li>Jan 26, 2027</li></ul>'
               + "".join(f'<a href="calendar{y}.shtm">{y}</a>' for y in range(2026, 2001, -1)))
        year = VMRC_CAL_HTML.replace("\\", "/").replace("%5C", "/")
        get, calls = fake({"pa1026-1"}, vmrc_cal=cal, vmrc_docs={"calendar2026.shtm": year, "ca20261117.shtm": VMRC_AGENDA})
        with mock.patch.object(w, "pdf_text", lambda content: ""):
            rows, got, check = w.va_mrc(self.NOW, set(), get, lambda s: None, False)
        self.assertEqual((check["status"], check["yearPages"]), ("ok", [2026]))
        self.assertIn("https://mrc.virginia.gov/calendar2026.shtm", calls)
        self.assertNotIn("https://mrc.virginia.gov/calendar2025.shtm", calls)        # 조회 창(120일) 밖의 해는 안 연다
        self.assertIn("vamrc:26-1580:2026-11-17", {x["id"] for x in rows})
        # 해 쪽이 안 열리면 실패(0건 아님)
        get2, _ = fake({"pa1026-1"}, vmrc_cal=cal, vmrc_docs={"calendar2026.shtm": year})
        def broken(url, headers=None, timeout=None, params=None):
            return R(500) if url.endswith("/calendar2026.shtm") else get2(url, headers=headers, timeout=timeout, params=params)
        check2 = w.va_mrc(self.NOW, set(), broken, lambda s: None, False)[2]
        self.assertEqual((check2["status"], check2["error"]), ("failed", "2026년 일정 쪽 HTTP 500"))

    def test_final_minutes_pdf_rows(self):
        """12-07: 최종 회의록 PDF의 출입처 대목과 VMRC 번호(형식 예시 — 실제 회의록 아님)."""
        minutes = ("2C. LS GREENLINK USA, INC., #26-1580, requests authorization to construct a 1,200-foot by 80-foot open-pile pier ... "
                   "Motion to approve the project as recommended by staff carried 8-0. 2D. KINDER MORGAN, #24-1931, approved.")
        cal = '<a href="https://mrc.virginia.gov/%5CCommission_Minutes%5CVMRC_FINAL_minutes_11-17-2026.pdf">VMRC Final Minutes</a>'
        get, _ = fake({"pa1026-1"}, vmrc_cal=cal)
        with mock.patch.object(w, "pdf_text", lambda content: minutes if content.startswith(b"%PDF-vmrc:") else ""):
            rows, got, check = w.va_mrc(self.NOW, set(), get, lambda s: None, False)
        self.assertEqual((check["status"], check["returned"]), ("ok", 2))
        self.assertEqual([(x["id"], x["company"], x["appNo"], x["agenda"]) for x in rows],
                         [("vamrc:26-1580:2026-11-17", "LS전선", "VMRC #26-1580", "위원회 회의록(의결)")])
        self.assertIn("carried 8-0", rows[0]["reason"])

    def test_document_without_numbers_leaves_a_hint_not_a_failure(self):
        get, _ = fake({"pa1026-1"}, vmrc_docs={"HM_PN_11-17-2026.shtm": "<html><body>moved</body></html>", "ca20261117.shtm": VMRC_AGENDA})
        with mock.patch.object(w, "pdf_text", lambda content: "2D. KINDER MORGAN, #24-1931, approved."):   # 10-27 회의록 PDF
            rows, got, check = w.va_mrc(self.NOW, set(), get, lambda s: None, False)
        self.assertEqual((check["status"], check["hint"]), ("ok", "VMRC 번호 0개 문서 1개(HM_PN_11-17-2026.shtm)"))


class VirginiaEdpNews(unittest.TestCase):
    """버지니아 경제개발청(VEDP) 보도자료(12-07)."""
    NOW = dt.datetime(2026, 12, 7, 7, 0, tzinfo=KST)

    def test_posts_rows_and_events(self):
        self.assertEqual(w.vaedp_posts(VAEDP_HTML), [
            ("2025-12-12", "2025-12/ls-cable-system-chesapeake", "LS Cable & System USA Announces $689 Million Investment in Chesapeake"),
            ("2025-12-10", "2025-12/eaton-henrico", "Eaton Expands with Over $50 Million Investment in Henrico County")])
        self.assertEqual(w.vaedp_posts('<a href="/press-release/2026-11/ls-greenlink-pier"><img src="x.jpg"></a>'),
                         [("2026-11-01", "2026-11/ls-greenlink-pier", "ls greenlink pier")])   # 제목·날짜가 없으면 주소 이름·달 첫날
        after = ('<div><a href="/press-release/2025-12/ls-cable-system-chesapeake"><h3>LS Cable</h3></a><span>12.12.2025</span></div>'
                 '<div><a href="/press-release/2025-12/eaton-henrico"><h3>Eaton</h3></a><span>12.10.2025</span></div>')
        self.assertEqual([d for d, *_ in w.vaedp_posts(after)], ["2025-12-12", "2025-12-10"])   # 날짜가 제목 뒤에 오는 화면도 앞 글 날짜를 안 잡는다
        get, _ = fake({"pa1026-1"})
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        rows = [x for x in doc["notices"] if x["source"] == "vaedp"]
        self.assertEqual([(x["id"], x["company"], x.get("baseline")) for x in rows], [("vaedp:2025-12/ls-cable-system-chesapeake", "LS전선", True)])
        self.assertTrue(doc["seen"]["vaedp"])
        # 다음 실행에 새 글(게시 30일 안)은 B 이벤트 — 형식 예시(실제 발표 아님)
        new = '<div><span>12.01.2026</span><a href="/press-release/2026-12/ls-greenlink-expansion"><h3>LS GreenLink USA Expands Chesapeake Pier Complex</h3></a></div>'
        get2, _ = fake({"pa1026-1"}, vaedp=new + VAEDP_HTML)
        doc2 = w.run(self.NOW + dt.timedelta(hours=6), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e["id"].startswith("vaedp:")]
        self.assertEqual([(e["id"], e["tier"], e["kind"], e["company"]) for e in ev],
                         [("vaedp:2026-12/ls-greenlink-expansion", "B", "주 경제개발청 보도자료", "LS전선")])
        self.assertIn("버지니아 경제개발청(VEDP) 보도자료(2026-12-01) 「LS GreenLink USA Expands Chesapeake Pier Complex」", ev[0]["text"])

    def test_robots_block_goes_to_probes(self):
        get, calls = fake({"pa1026-1"}, vaedp_robots="User-agent: Claude-Web\nDisallow: /press-release/\n")
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        self.assertNotIn(w.VAEDP_LIST, calls)
        self.assertEqual(doc["probes"]["vaedp"]["label"], "버지니아 경제개발청(VEDP) 보도자료")
        self.assertFalse([c for c in doc["checks"] if c["source"].startswith("버지니아 경제")])


class TennesseeMontgomeryCounty(unittest.TestCase):
    """테네시 몽고메리 카운티(클라크스빌) 의회 안건(12-07) — 크루서블 메탈스·LG화학·한국타이어."""
    NOW = dt.datetime(2026, 12, 7, 7, 0, tzinfo=KST)
    TEXTS = {"nov-formal": "FORMAL COMMISSION MEETING AGENDA NOVEMBER 9, 2026 RESOLUTIONS 26-11-5* Resolution Approving an Agreement with "
                           "Crucible Metals, LLC for road improvements in the amount of $40,000,000 (형식 예시)",
             "dec-informal": "INFORMAL COMMISSION MEETING AGENDA DECEMBER 1, 2026 RESOLUTIONS 26-12-3* Resolution Approving an Amended PILOT "
                             "Agreement among the Industrial Development Board and LG Chem Tennessee, Inc. (형식 예시)",
             "dec-formal": "FORMAL COMMISSION MEETING AGENDA DECEMBER 8, 2026 26-12-9* Resolution regarding Hankook Tire Manufacturing Tennessee, LP (형식 예시)",
             "oct-formal": "no beat names"}

    def setUp(self):
        self.orig = w.pdf_text
        self.edits = {}
        w.pdf_text = lambda content: self.edits.get(content.decode().split(":")[1], self.TEXTS.get(content.decode().split(":")[1], "")) \
            if content.startswith(b"%PDF-tnmc:") else ""

    def tearDown(self):
        w.pdf_text = self.orig

    def test_window_404_baseline_and_new_or_changed_pdfs(self):
        self.assertEqual(w.tnmc_day("INFORMAL COMMISSION MEETING AGENDA FEBRUARY 2, 2026", "2026", "feb"), "2026-02-02")
        self.assertEqual(w.tnmc_day("no date", "2026", "dec"), "2026-12-01")
        docs = {k: self.TEXTS[k] for k in ("nov-formal", "dec-informal")}
        get, calls = fake({"pa1026-1"}, tnmc_docs=docs)
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        opened = [c for c in calls if "/agendas-and-resolutions/" in c]
        self.assertEqual(sorted(c.rsplit("/", 1)[1] for c in opened), ["dec-formal.pdf", "dec-informal.pdf", "nov-formal.pdf", "nov-informal.pdf"])  # 10월은 창 밖
        c = next(c for c in doc["checks"] if c["source"].startswith("테네시 몽고메리"))
        self.assertEqual((c["status"], c["returned"], c["notYet"]), ("ok", 2, 2))   # 아직 안 올라온 PDF(404)는 실패가 아니다
        rows = {x["id"]: x for x in doc["notices"] if x["source"] == "tnmc"}
        self.assertEqual(sorted(rows), ["tnmc:2026-dec-informal:LG화학", "tnmc:2026-nov-formal:고려아연"])
        self.assertTrue(rows["tnmc:2026-nov-formal:고려아연"]["baseline"])           # 11-09 회의 — 14일 밖
        self.assertEqual(rows["tnmc:2026-nov-formal:고려아연"]["amount"], "$40,000,000")
        ev = [e for e in doc["events"] if e["id"].startswith("tnmc:")]
        self.assertEqual([(e["id"], e["tier"], e["kind"]) for e in ev], [("tnmc:2026-dec-informal:LG화학", "B", "카운티 의회 안건·회의록")])   # 12-01 — 14일 안
        self.assertIn("테네시 몽고메리 카운티(클라크스빌) 의회 비공식 회의 안건(2026-12-01) · 대목 「", ev[0]["text"])
        # 다음 실행: 12월 공식 안건이 올라오고(한국타이어), 비공식 안건이 바뀌어도 같은 회사면 다시 안 냄. 그대로인 PDF는 다시 안 읽는다
        docs2 = {**docs, "dec-formal": self.TEXTS["dec-formal"], "dec-informal": self.TEXTS["dec-informal"] + " revised"}
        reads = []
        orig = w.pdf_text
        w.pdf_text = lambda content: (reads.append(content.decode().split(":")[1]), orig(content))[1]
        get2, _ = fake({"pa1026-1"}, tnmc_docs=docs2)
        doc2 = w.run(self.NOW + dt.timedelta(hours=6), doc, get=get2, sleep=lambda s: None)
        self.assertEqual(sorted(r for r in reads if r in self.TEXTS), ["dec-formal", "dec-informal"])   # 11월 공식 안건은 지문이 같아 안 읽음
        ev2 = [e["id"] for e in doc2["events"] if e["id"].startswith("tnmc:")]
        self.assertEqual(sorted(ev2), ["tnmc:2026-dec-formal:한국타이어", "tnmc:2026-dec-informal:LG화학"])

    def test_robots_block_goes_to_probes(self):
        get, calls = fake({"pa1026-1"}, tnmc_robots="User-agent: ClaudeBot\nDisallow: /storage/\n")
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        self.assertNotIn(w.TNMC_PAGE, calls)
        self.assertEqual(doc["probes"]["tnmc"]["label"], "테네시 몽고메리 카운티(클라크스빌) 의회 안건")


class UsWarn(unittest.TestCase):
    """미국 주 대량 해고 신고(WARN) 목록(12-07)."""
    NOW = dt.datetime(2026, 12, 6, 22, 0, tzinfo=KST)
    # 표 모양을 모르는 탐색 원천(조지아·버지니아는 12-07에 뺐다) — 가상 주로 probes·단서·칸 나열 읽기를 시험한다
    PROBE = (("xxwarn", "가상주", "https://warn.example.test/list", False),)

    def probe_pages(self):
        return mock.patch.multiple(w, WARN_PAGES=w.WARN_PAGES + self.PROBE, WARN_KEYS=w.WARN_KEYS + ("xxwarn",))

    def test_california_xlsx_detailed_sheet(self):
        """캘리포니아 EDD WARN 엑셀: 시트3 2행 머리 칸(줄바꿈), 엑셀 날짜 일련번호, 공유 문자열."""
        rows, heads = w.warn_xlsx(CA_WARN_XLSX)
        self.assertEqual(heads[:2], ["County/Parish", "Notice Date"])
        self.assertEqual(rows[0], {"date": "46355", "company": "Hanwha Q CELLS America Inc.", "place": "Orange County", "workers": "64",
                                   "effective": "46416", "type": "Layoff Permanent"})
        self.assertEqual((w.any_date("46355"), w.any_date("46416")), ("2026-11-29", "2027-01-29"))
        get, _ = fake({"pa1026-1"})
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["id"].startswith("cawarn:")]
        # 11-29 한화큐셀 미국 본사(14일 안)는 새 항목 A, 6-30 기아 미국 법인은 60일 밖이라 목록에도 없음
        self.assertEqual([(e["company"], e["tier"]) for e in ev], [("한화솔루션", "A")])
        self.assertIn("캘리포니아 대량 해고 신고(WARN) · 신고 2026-11-29 · 회사 Hanwha Q CELLS America Inc. · Orange County · 대상 64명 · 시행 예정 46416", ev[0]["text"])
        c = next(x for x in doc["checks"] if x["source"].startswith("캘리포니아"))
        self.assertEqual((c["status"], c["returned"], c["recent"]), ("ok", 3, 1))

    def test_connection_error_retried_once_after_30s(self):
        """12-08: 테네시 표(tn.gov) 12-07 17:55·22:00 ConnectionError — 같은 호스트 TDEC처럼 30초 뒤 한 번만 더. 두 번째도 실패면 failed."""
        base, _ = fake({"pa1026-1"})
        tn = next(u for k, _s, u, _kn in w.WARN_PAGES if k == "tnwarn")
        for fails, want in ((1, "ok"), (2, "failed")):
            n, waits = [], []

            def get(url, headers=None, timeout=None, **kw):
                if url == tn:
                    n.append(timeout)
                    if len(n) <= fails:
                        raise type("ConnectionError", (Exception,), {})("reset")
                return base(url, headers=headers, timeout=timeout, **kw)
            _, checks, _ = w.warn_notices(self.NOW, get, waits.append)
            c = next(x for x in checks if x["key"] == "tnwarn")
            self.assertEqual((c["status"], n, waits.count(w.TDEC_RETRY_SECONDS)), (want, [40, 60], 1))
            if want == "failed":
                self.assertEqual(c["error"], "ConnectionError")

    def test_tables_map_columns_by_header(self):
        rows, heads = w.warn_tables(AL_WARN_HTML)
        self.assertEqual(heads[:2], ["Closing or Layoff", "Initial Report Date"])
        self.assertEqual(rows[0], {"date": "11/20/2026", "company": "Hyundai Mobis Alabama, LLC", "place": "Montgomery", "workers": "120",
                                   "effective": "01/19/2027", "type": "Layoff"})
        rows, _ = w.warn_tables(TN_WARN_HTML)
        self.assertEqual([(r["date"], r["company"], r["place"], r["workers"], r["effective"], r["type"]) for r in rows][1],
                         ("11/30/2026", "Hankook Tire Manufacturing Tennessee, LP", "Montgomery", "210", "1-31-2027", "#202600016"))
        self.assertEqual(w.any_date("2026/11/06"), "2026-11-06")
        self.assertEqual(w.any_date("November 6, 2026"), "2026-11-06")

    def test_first_run_recent_beat_rows_are_new_a_and_unknown_pages_are_probes(self):
        get, calls = fake({"pa1026-1"})
        doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["id"].split(":")[0] in ("alwarn", "tnwarn")]   # 캘리포니아 엑셀은 따로 시험
        # 첫 실행: 11-30 테네시 신고(14일 안)는 새 항목, 11-20 앨라배마 신고(16일 전)는 기준선(목록에만)
        self.assertEqual([(e["id"], e["company"], e["tier"], e["kind"]) for e in ev],
                         [("tnwarn:2026-11-30:hankook-tire-manufacturing-tennessee-lp", "한국타이어", "A", "미국 주 대량 해고 신고(WARN)")])
        mobis = {x["id"]: x for x in doc["notices"]}["alwarn:2026-11-20:hyundai-mobis-alabama-llc"]
        self.assertTrue(mobis["baseline"])
        self.assertIn("앨라배마 대량 해고 신고(WARN) · 신고 2026-11-20 · 회사 Hyundai Mobis Alabama, LLC · Montgomery · 대상 120명 · 시행 예정 01/19/2027 · Layoff",
                      w.line(mobis))
        self.assertIn("테네시 대량 해고 신고(WARN) · 신고 2026-11-30 · 회사 Hankook Tire Manufacturing Tennessee, LP · Montgomery County · 대상 210명 · "
                      "시행 예정 1-31-2027 · #202600016", ev[0]["text"])
        self.assertIn("주 정부 WARN 공개 목록", ev[0]["text"])
        self.assertFalse([x for x in doc["notices"] if "wia" in x["id"]])   # 06-01 신고는 60일 밖
        self.assertEqual(w.WARN_KEYS, ("alwarn", "tnwarn", "cawarn"))   # 조지아(표 대부분을 화면이 나중에 불러옴)·버지니아(robots.txt가 AI 수집기를 막음)는 뺐다
        # 표 모양을 모르는 탐색 원천: 표가 없으면 제목·자료 링크를 probes에 남긴다
        page = "<html><head><title>WARN Notices | TEST</title></head><body><a href=\"/files/warn-2026.xlsx\">2026</a></body></html>"
        with self.probe_pages():
            _, _, probes = w.warn_notices(self.NOW, fake({"pa1026-1"}, gawarn=page)[0], lambda s: None)
        self.assertEqual(probes["xxwarn"]["result"], "표 모양 미확인(머리 칸: 표 없음 · 제목 WARN Notices | TEST · 링크 /files/warn-2026.xlsx)")
        c = {x["source"]: x for x in doc["checks"] if "WARN" in x["source"]}
        self.assertEqual(sorted(c), ["앨라배마 대량 해고 신고(WARN) 목록", "캘리포니아 대량 해고 신고(WARN) 목록", "테네시 대량 해고 신고(WARN) 목록"])
        self.assertEqual((c["앨라배마 대량 해고 신고(WARN) 목록"]["returned"], c["앨라배마 대량 해고 신고(WARN) 목록"]["recent"]), (3, 2))
        self.assertTrue(doc["seen"]["alwarn"] and doc["seen"]["tnwarn"])

    def test_field_blocks_without_table(self):
        """표가 아닌 칸 나열 화면(12-07 검색 결과로 본 VEC 옛 화면 모양): 'Notice Date: … Company / 이름 … Location / …'."""
        page = ("<div class=\"views-row\"><div><span>Notice Date: 11/25/2026</span></div><div><span>Impact Date: 01/30/2027</span></div>"
                "<div><span>Employees Affected: 85</span></div><div><strong>Company</strong></div><div>LS GreenLink USA Inc.</div>"
                "<div>4001 Bainbridge Blvd</div><div>Chesapeake, VA 23324</div><div><strong>Type of Reduction</strong></div><div>Layoff</div>"
                "<div><strong>Location</strong></div><div>Chesapeake, VA</div><div>Eastern Region</div><a href=\"/warn-notices\">View All Warn Notices</a></div>"
                "<div class=\"views-row\"><div><span>Notice Date: 11/20/2026</span></div><div><span>Employees Affected: 40</span></div>"
                "<div><strong>Company</strong></div><div>Kaleo</div></div>")
        rows = w.warn_blocks(page)
        self.assertEqual(rows[0], {"date": "11/25/2026", "company": "LS GreenLink USA Inc.", "place": "Chesapeake, VA", "workers": "85",
                                   "effective": "01/30/2027", "type": "Layoff"})
        get, _ = fake({"pa1026-1"}, gawarn=page)   # 칸 나열 모양은 탐색 원천 화면에 쓴다
        with self.probe_pages():
            doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["id"].startswith("xxwarn:")]
        self.assertEqual([(e["company"], e["tier"]) for e in ev], [("LS전선", "A")])
        self.assertIn("가상주 대량 해고 신고(WARN) · 신고 2026-11-25 · 회사 LS GreenLink USA Inc. · Chesapeake, VA · 대상 85명 · 시행 예정 01/30/2027 · Layoff", ev[0]["text"])

    def test_probe_table_read_when_it_appears_and_failed_page_sets_no_baseline(self):
        # 12-07 운영 Actions 기록의 조지아 머리 칸 그대로
        ga = warn_table(["GA WARN ID", "Company Name", "Submitted Date", "Total Number of Affected Employees", ""],
                        [["WARN-2026-0412", "Hanwha Q CELLS Georgia, Inc.", "12/02/2026", "300", "<a href=\"/warn/412\">View</a>"]])
        get, _ = fake({"pa1026-1"}, gawarn=ga, alwarn=R(500))
        with self.probe_pages():
            doc = w.run(self.NOW, None, get=get, sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["id"].startswith("xxwarn:")]
        self.assertEqual([(e["company"], e["tier"]) for e in ev], [("한화솔루션", "A")])
        c = next(x for x in doc["checks"] if x["source"].startswith("앨라배마 대량"))
        self.assertEqual((c["status"], c["error"]), ("failed", "HTTP 500"))
        g = next(x for x in doc["checks"] if x["source"].startswith("가상주 대량"))
        self.assertEqual(g["hint"], "1줄뿐 · 첫 줄 12/02/2026 Hanwha Q CELLS Georgia, Inc.")   # 줄이 적으면 다음 고침에 쓸 단서
        self.assertNotIn("alwarn", doc["seen"])
        self.assertNotIn("xxwarn", doc["probes"])


class LogTag(unittest.TestCase):
    def test_public_log_tells_skipped_unchanged_and_file_date_12_18(self):
        # 12-18 07:00: 'EPA ECHO 집행·준수 이력 ok(198)'만으로는 건너뜀·새로 내려받음·304를 가릴 수 없었다
        self.assertEqual(w.check_tag({"source": "EPA ECHO 집행·준수 이력", "status": "ok", "returned": 198, "skipped": True,
                                      "lastFull": "2026-12-17T21:51:00+09:00"}),
                         "EPA ECHO 집행·준수 이력 ok(198, 건너뜀 — 마지막 전체 12-17 21:51)")
        self.assertEqual(w.check_tag({"source": "EPA ECHO 집행·준수 이력", "status": "ok", "returned": 0, "via": "exporter", "unchanged": True,
                                      "note": "주간 파일 그대로(Sun, 14 Dec 2026 06:00:00 GMT)"}),
                         "EPA ECHO 집행·준수 이력 ok(0, 파일 그대로(304))")
        self.assertEqual(w.check_tag({"source": "EPA 연방 집행 사건(ICIS FE&C)", "status": "ok", "returned": 2, "via": "download",
                                      "note": "주간 파일 Sun, 14 Dec 2026 06:00:00 GMT"}),
                         "EPA 연방 집행 사건(ICIS FE&C) ok(2, 주간 파일 Sun, 14 Dec 2026 06:00:00 GMT)")
        self.assertEqual(w.check_tag({"source": "앨라배마 ADEM 공고", "status": "failed", "returned": 0, "error": "HTTP 503"}),
                         "앨라배마 ADEM 공고 failed(0, HTTP 503)")
        self.assertEqual(w.check_tag({"source": "조지아 EPD 주간 공고", "status": "ok", "returned": 3, "note": "새 주 없음"}),
                         "조지아 EPD 주간 공고 ok(3)")                                     # 다른 원천의 설명은 찍지 않는다(지금과 같음)
