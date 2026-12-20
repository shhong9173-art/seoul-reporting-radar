"""미국 소송·ITC 337조 감시: 출입처가 당사자인 미국 연방법원 사건(CourtListener)과 출입처 이름이 나오는 ITC 337조 고시.

- CourtListener v4 검색(RECAP 사건 목록): 회사 영문명으로 최근 사건을 찾고, 당사자(party) 목록에 출입처가 있을 때만 남긴다.
  본문에 이름만 나오는 다른 회사 사건은 버린다.
- 분류: 국제무역법원(CIT)·연방순회항소법원(CAFC) 사건, 특허·계약·반독점·증권·노동 등은 먼저 보여 주고,
  소비자 제조물책임·개인 고용 소송·위조품 단속(Schedule A)은 '일상'으로 접는다.
- 판결(10-28 추가): 국제무역법원·연방순회항소법원 판결 검색(type=o, court=cit cafc, 최근 21일)에서 사건명·판결문 첫머리
  당사자 줄(OPINION 앞)에 출입처가 있을 때만 남긴다(판례로 인용만 한 판결은 버림). 새 판결은 판결문을 한 번 읽어
  국제무역법원은 첫머리 괄호 요지, 연방순회항소법원은 끝의 대문자 주문(AFFIRMED 등)을 원문 그대로 붙이고 낱말 풀이를 단다.
- 새 연방순회항소법원 사건은 사건 상세(원심·사건 유형)를 한 번 읽어 사실만으로 한 줄 설명을 만든다.
- ITC 337조: 미국 관보에서 ITC 고시 중 'Certain …' 337조 사건(제소 접수·조사 개시·판정)을 찾아 본문을 한 번 읽고
  출입처 영문명이 나오면 남긴다(문서번호로 캐시).
- 결과는 기자 전용 저장소(us-litigation)로만. 공개 로그는 건수만. 조회 실패는 0건이 아니다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import trade_remedy_watch as trw  # noqa: E402  (BEAT_NAMES, named_companies, text_lines, get_text)
import uk_investees as ukinv  # noqa: E402  (base_of, norm_co — 출자 법인 본이름)

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "us_litigation/v1"
CL_API = "https://www.courtlistener.com/api/rest/v4/search/"
CL_SITE = "https://www.courtlistener.com"
CL_BASE = "https://www.courtlistener.com/api/rest/v4"
# Rulings: a new filing is a claim, a ruling is the news (운영 10-28: CIT 'POSCO v. United States' 판결 10-27 →
# 경쟁지 [단독] 10-28 오전). Trade court and Federal Circuit opinions naming a beat party are read every run.
OPINION_COURTS = ("cit", "cafc")
OPINION_DAYS = 21
OPINION_SOURCE = "CourtListener 판결(국제무역법원·연방순회항소법원)"
DETAIL_BUDGET = 3   # docket details (원심·사건 유형) of new Federal Circuit cases per run
TEXT_BUDGET = 3     # opinion texts (판결 요지 한 줄) per run
HOLDING = re.compile(r"\[\s*((?:Sustain|Remand|Grant|Den(?:y|ie)|Affirm|Revers|Vacat|Dismiss|Amend|Enter)[^\]]{0,600})\]", re.I)
# 12-18: 판결문 첫머리 요지는 늘 '[…ing …]'(동명사)로 시작한다. 위 동사가 아니면(Ordering·Holding 등) 동명사 괄호를 요지로 쓰고
# 낱말 풀이는 '기타'로 둔다(KG스틸 Slip Op. 26-130 '요지 미추출' — 항소법원 판결 뒤 앞선 판결을 고친 판결).
HOLDING_ANY = re.compile(r"\[\s*([A-Z][a-z]+ing\b[^\]]{20,600})\]")
# Federal Circuit opinions end with the disposition in capitals ("AFFIRMED", "REVERSED AND REMANDED").
_D = r"(?:AFFIRMED|REVERSED|VACATED|DISMISSED|REMANDED)(?:-IN-PART| IN PART)?"
DISPOSITION = re.compile(rf"^[ \t]*({_D}(?:(?:,[ \t]*|[ \t]+)(?:AND[ \t]+)?{_D})*)[ \t]*\.?[ \t]*$", re.M)
VERB = re.compile(r"(Sustain|Remand|Grant|Den(?:y|ie)|Affirm|Revers|Vacat|Dismiss|Amend|Enter)\w*(\s*-?\s*in\s*-?\s*part)?", re.I)
VERB_KO = {"sustain": "유지", "remand": "재검토 환송", "grant": "신청 인용", "deny": "신청 기각", "denie": "신청 기각",
           "affirm": "원심 확정", "revers": "원심 파기", "vacat": "취소", "dismiss": "기각·각하", "amend": "판결 고침", "enter": "판결 등록"}
# The court's own list is same-day (POSCO 26-131: PDF 10-27 14:57 GMT, 경쟁지 [단독] 10-28 10:50 KST). One GET a run.
CIT_LIST = "https://www.cit.uscourts.gov/content/slip-opinions-{year}"
CIT_SITE = "https://www.cit.uscourts.gov"
# 판결 PDF 자리(robots.txt 허용 — 12-18 탐침). 주 1회 robots 점검(robots_audit)이 이 호스트를 보도록 경로가 있는 상수로 둔다
CIT_FILES = "https://www.cit.uscourts.gov/sites/cit/files/"
CIT_PDF_TRIES = 3          # 법원 PDF에서 요지를 못 뽑으면 판결마다 이만큼만 다시
CIT_PDF_RULE = 2           # 요지 규칙이 바뀌면(12-18 동명사 괄호) 지난 규칙으로 다 읽은 판결도 한 번 더 — 시도 수를 새로 센다
CIT_PDF_MAX = 8_000_000
CIT_SOURCE = "국제무역법원 누리집 판결 목록"
CIT_ROW = re.compile(r"<tr>\s*<td[^>]*>\s*<a href=\"([^\"]+\.pdf)\">\s*(\d{2}-\d{1,3})\s*</a>\s*</td>\s*<td[^>]*>(.*?)</td>\s*"
                     r"<td[^>]*>\s*(\d{1,2}/\d{1,2}/\d{4})\s*</td>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>", re.S | re.I)
WINDOW_DAYS = 45
KEEP_DAYS = 120
MAX_PAGES = 5
ITC_BODY_BUDGET = 40

# CourtListener allows an authenticated account 5 requests a minute, 50 an hour and 125 a day (v4 overview, 2026-10).
# So the company phrases are OR-ed into a few group queries, calls are spaced, and parties decide which company a case is about.
GROUPS = [
    ("자동차", ["Hyundai Motor", "Genesis Motor America", "Kia America", "Kia Corporation", "Kia Georgia", "Hyundai Mobis",
              "Mobis Alabama", "Hyundai WIA", "HL Mando", "Hankook Tire", "Nexen Tire", "Kumho Tire", "KG Mobility"]),
    ("철강·비철", ["POSCO", "Hyundai Steel", "SeAH Steel", "Dongkuk", "Korea Zinc", "KG Dongbu Steel", "KG Steel"]),
    ("전력·에너지·화학", ["Hyundai Power Transformers", "HD Hyundai Electric", "LS Electric", "LS Cable", "LS GreenLink", "Taihan",
                    "Doosan Enerbility", "Hanwha Q Cells", "Qcells", "Mission Solar", "GS Caltex", "Hyosung HICO", "Iljin Electric",
                    # 12-20 기자 명시 출입처 솔루스첨단소재 — 미국 소송 피고에 전지박 자회사 Volta Energy Solutions 4개 법인이 함께 적힌다
                    "Solus Advanced Materials", "Volta Energy Solutions"]),
    # 11-01 기자 명시: 석유화학·정유. 따로 묶어 LG Chem 배터리 상해 소송(다수, 제조물책임 C)이 위 묶음의 쪽수를 밀어내지 않게 한다.
    # 'S-Oil'만 쓰면 낱말이 쪼개져(s oil) 엉뚱한 사건이 쏟아질 수 있어 법인명으로 찾는다.
    ("석유화학·정유", ["LG Chem", "Lotte Chemical", "Kumho Petrochemical", "S-Oil Corporation", "SK Innovation", "Hyundai Oilbank",
                   "Kraton Corporation", "Kraton Polymers", "Kraton Chemical"]),   # 12-08 DL케미칼 미국 자회사(지분 100%)
]
# (출입처, 당사자 판정 정규식). 계열사·약어 오인을 막기 위해 당사자 이름으로 확인한다.
PARTIES = [
    ("현대차", r"Hyundai Motor|Genesis Motor"), ("기아", r"\bKia\b"), ("현대모비스", r"Hyundai Mobis|\bMobis\b"),
    ("현대위아", r"Hyundai WIA"), ("HL만도", r"\bMando\b"), ("한국타이어", r"Hankook"), ("넥센타이어", r"Nexen Tire"),
    ("금호타이어", r"Kumho(?!\s*(?:Petrochemical|P&B))"), ("KG모빌리티", r"KG Mobility|SsangYong"),
    ("포스코", r"\bPOSCO\b(?!\s*(?:International|Future|E&C|DX))"), ("현대제철", r"Hyundai Steel"), ("세아제강", r"SeAH"),
    ("동국제강·동국씨엠", r"Dongkuk"), ("고려아연", r"Korea Zinc"),
    # KG스틸(옛 동부제철): CIT 사건명은 'KG Dongbu Steel Co. v. United States'(Slip Op. 26-130, 10-20) — 10-29까지 빠져 있었다.
    ("KG스틸", r"\bKG (?:Dongbu )?Steel\b|\bKG Dongbu\b|\bDongbu Steel\b"),
    ("HD현대일렉트릭", r"Hyundai Power Transformers|HD Hyundai Electric|Hyundai Electric"), ("LS일렉트릭", r"\bLS Electric"),
    ("LS전선", r"\bLS Cable|LS GreenLink"), ("대한전선", r"Taihan"), ("두산에너빌리티", r"Doosan"), ("한화솔루션", r"Hanwha|Q ?Cells"),
    ("OCI", r"Mission Solar|\bOCI\b"), ("GS칼텍스", r"GS Caltex"), ("효성중공업(관련)", r"Hyosung"),
    # 12-07: 'Iljin'만 보면 일진제강(ILJIN Steel Corporation — 유정관, CIT 사건 26-…)이 일진전기(관련)로 A에 떴다. 법인 이름으로만
    ("일진전기(관련)", r"Iljin Electric"),
    ("LG화학", r"\bLG Chem\b"), ("롯데케미칼", r"Lotte Chemical"), ("금호석유화학", r"Kumho Petrochemical"), ("S-OIL", r"\bS-Oil\b"),
    ("HD현대오일뱅크", r"Hyundai Oil ?bank"), ("SK이노베이션", r"\bSK Innovation"),
    ("DL케미칼(자회사)", r"\bKraton\b"),   # 12-08 DL케미칼 미국 자회사 크레이튼(지분 100%)
    ("솔루스첨단소재", r"Solus Advanced Materials|Volta Energy Solutions"),   # 12-20 기자 명시(전지박 자회사 포함)
]
# 12-07 AGENTS.md(뒤늦게 처음 읽은 항목도 자기 날짜가 14일 안일 때만 새 항목): 45일 다시 읽기(#1515)가 10-23 접수 사건을 12-07에
# 처음 읽어 오늘의 레이더 A로 올렸다. 앞 실행 기록이 있는데 처음 본 사건의 접수일이 14일보다 오래됐으면 기준선(화면에만).
LATE_DAYS = 14
CALL_GAP = 13.0      # seconds between CourtListener calls (5 a minute)
MAX_CALLS = 30       # per run (daily cap 125, hourly 50) — 12-07 출자 법인 파산 질의 4개 몫 6 더함
# 12-07 출자 법인 미국 파산: 영국 법인 등기 감시(uk_investees.py)가 모은 출입처 출자 법인(DART '타법인 출자 현황')의 영문 본이름을
# CourtListener 사건명(caseName)으로 찾는다 — 파산 법원 사건이고 채무자 이름의 본이름이 정확히 같을 때만(이름 일치 ≠ 같은 법인 확정).
# 영국 엔비직스(현대모비스 출자) 법정관리를 레이더가 못 본 일(12-06 역추적)의 미국판 — 미국 스타트업 출자 법인은 11·7장 신청이 첫 공개 기록이다.
INV_CHUNK = 25       # 한 질의의 본이름 수(OR가 많은 질의는 느리다 — v4 문서)
INV_QUERIES = 4      # 실행마다 질의 수 — 나머지 본이름은 다음 실행(차례로 돈다)
INV_DAYS = 30        # 접수 30일 안 사건(차례가 한 바퀴 도는 주기보다 길게)
ET_AL = re.compile(r"[,\s]+(?:et\s+al\.?|\(?jointly\s+administered\)?|\(?lead\s+case\)?)\s*$", re.I)
MAX_RETRY_AFTER = 90
# 12-08: CourtListener 검색이 느린 날(12-03 21:51·22:50 질의 2/7, 12-07 22:50 4/8 — 전부 ReadTimeout) 40초 안에 답이 없으면
# 30초 쉬고 90초 기다려 한 번만 다시. 실행 전체에서 세 번까지(워크플로 20분 안, 호출 예산 MAX_CALLS 안에서)
CL_TIMEOUT, CL_RETRY_TIMEOUT, CL_RETRY_PAUSE, CL_SLOW_RETRIES = 40, 90, 30.0, 3
# 12-08: 그래도 10:04 실행이 3/8(90초 다시도 시간 초과) — CourtListener가 한동안 느리면 같은 실행 안 재시도로는 안 된다.
# 낮 재시도 칸(Cloudflare 13:50 KST): 오늘 결과가 정상이면 건너뛰고, 일부만이면 다시 읽는다(미국 OSHA 12:40과 같은 방식)
RETRY_FROM_HOUR = 12
SLOW_ERRORS = ("ReadTimeout", "ConnectTimeout", "Timeout", "ConnectionError")


# Nature-of-suit code → (분류, 우선순위). Lower is shown first; 3 = 일상(접힘).
NOS = [
    (r"^83[05]", "특허", 1), (r"^840", "상표", 2), (r"^410", "반독점", 1), (r"^85[0-9]", "증권", 1),
    (r"^89[03]", "환경·기타 법령", 1), (r"^470", "부패·RICO", 1), (r"^19[0-6]|^11[0-9]", "계약", 1),
    (r"^7[0-9]{2}", "노동", 2), (r"^89[0-9]", "기타 법령", 2), (r"^3[0-9]{2}", "제조물책임·상해", 3),
    (r"^44[0-9]", "고용 차별(개인)", 3), (r"^4[0-9]{2}", "기타 민사", 2),
]
MMWA = re.compile(r"Magnuson|Lemon", re.I)
CONSUMER_CAUSE = re.compile(r"Magnuson|Warranty|Product Liabil|Personal Inj|Motor Vehicle|Lemon", re.I)
# 11-21: 소송 종류·사유 칸이 빈 접수 직후 사건 'Scott Cooper as conservator for Nathan Ballenger v. Hyundai Motor America'가 '분류 없음'(B)으로
# 이틀 연달아(사건번호 둘) 떴다. 후견인·유족·유산관리인이 원고인 사건명은 상해·사망 사고 소송(제조물책임) — 소비자 소송과 같이 일상(C)
INDIVIDUAL_V_SALES = re.compile(r"^.{2,80}?\sv\.\s+(?:Hyundai|Kia|Genesis)\s+(?:Motor\s+)?America\b", re.I)
ENTITY = re.compile(r"\b(?:Inc|LLC|L\.L\.C|Corp|Corporation|Co\.|Company|Ltd|L\.P|LP|LLP|PLLC|Association|Authority|Trust|Bank|Insurance|"
                    r"State|States|County|City|Commonwealth|People|Department|Commission|Union|Group|Holdings|Partners|Dealers?|Motors?)\b", re.I)
INJURY_PARTY = re.compile(r"\bas (?:the )?(?:conservator|guardian|next friend|personal representative|administrat(?:or|rix)|executor|executrix|(?:natural )?parents?)\b"
                          r"|\bEstate of\b|\bwrongful death\b|\bdeceased\b", re.I)

# 12-07 미국 파산 법원(법원 코드 끝 'b' — deb·txsb·njb·nysb …) 사건. 출입처 미국 법인이 채무자면 A, 관리인·채무자가 출입처를 상대로 낸
# 파산 법원 소송(부인권·반환 청구)은 A, 출입처가 채권자·이해관계인(송달 요청 등)인 사건은 B. 'In re: ○○ Inc.'가 '병합·집단 소송'으로 읽히던 것도 바로잡는다.
# 당사자가 아닌 파산 사건은 따로(bankruptcy): 문서 검색 대목(하이라이트 <mark>)에 출입처 이름이 나온 회사 채무자 사건 —
# 2018-10 미국 최대 타이어 유통사 ATD(American Tire Distributors) 11장 신청서의 30대 무담보 채권자 명단에 넥센타이어 미국($52.8M)·
# 한국타이어 미국($14.4M)·금호타이어 미국($11.8M) 법인이 올랐던 유형(Modern Tire Dealer 보도). 같은 질의 결과라 호출이 늘지 않는다.
BK_COURT_ID = re.compile(r"^[a-z]{2,10}b$")
BK_KEEP_DAYS = 120
BK_RECENT_DAYS = 14
# 회사 채무자(개인 파산 7·13장은 뺀다): 사건명에 법인·업종 낱말
BUSINESS = re.compile(r"\b(?:Inc|Incorporated|LLC|L\.L\.C|Corp|Corporation|Company|Co|Ltd|Limited|LP|L\.P|LLP|PLLC|PLC|Holdings?|Group|Partners|"
                      r"Enterprises|Industries|Technologies|Energy|Solar|Power|Motors?|Automotive|Trust|Distributors?|Manufacturing|Systems|"
                      r"Solutions|Services|Logistics|Materials|Metals?|Steel|Tires?|Batter(?:y|ies)|Electric|Chemicals?)\b", re.I)
# 출입처 아닌 금융 계열(현대캐피탈 미국의 현대·기아·제네시스 파이낸스 브랜드) — 개인·딜러 파산 채권자 명단에 흔하다
FINANCE_ARM = re.compile(r"\b(?:Hyundai|Kia|Genesis)\s+(?:Motors?\s+)?(?:Finance|Financial|Capital|Lease|Leasing)\b|\bHyundai\s+Capital\b", re.I)
# 딜러('Kia of Irvine'·'Hyundai of …')는 독립 사업자 — 채무자 판정에서 뺀다
DEALER = re.compile(r"^\s*(?:In re:?\s*)?(?:Hyundai|Kia|Genesis)\s+(?:of|at)\b", re.I)
# 파산 사건 채무자·문서 대목의 출입처 이름은 당사자 규칙(PARTIES)보다 좁게 — 'Hanwha'만으로는 한화오션·한화에어로스페이스 미국 법인,
# 'Doosan'만으로는 두산밥캣, 'Kia'만으로는 딜러 이름까지 걸린다. 출입처 미국 법인·본사의 법인 이름 꼴로만.
BK_NAMES = [
    ("현대차", r"Hyundai Motor (?:America|Company|Co\b|Manufacturing|Group Metaplant)|Genesis Motor America"),
    ("기아", r"\bKia (?:America|Corporation|Corp\b|Georgia|Motors (?:America|Corporation|Manufacturing))"), ("현대모비스", r"\bMobis\b"),
    ("현대위아", r"Hyundai WIA"), ("HL만도", r"\bMando\b"), ("한국타이어", r"Hankook Tire"), ("넥센타이어", r"Nexen Tire"),
    ("금호타이어", r"Kumho Tire"), ("KG모빌리티", r"KG Mobility|SsangYong Motor"),
    ("포스코", r"\bPOSCO\b(?!\s*(?:International|Future|E&C|DX))"), ("현대제철", r"Hyundai Steel"), ("세아제강", r"SeAH Steel"),
    ("동국제강·동국씨엠", r"Dongkuk"), ("고려아연", r"Korea Zinc"), ("KG스틸", r"\bKG (?:Dongbu )?Steel\b|\bDongbu Steel\b"),
    ("HD현대일렉트릭", r"Hyundai Power Transformers|HD Hyundai Electric"), ("LS일렉트릭", r"\bLS Electric"), ("LS전선", r"\bLS Cable|LS GreenLink"),
    ("대한전선", r"Taihan"), ("두산에너빌리티", r"Doosan Enerbility|Doosan Heavy Industries"),
    ("한화솔루션", r"Hanwha Q ?CELLS|\bQ ?CELLS\b|Hanwha Solutions|Hanwha Advanced Materials|Hanwha Azdel"),
    ("OCI", r"Mission Solar|\bOCI (?:Energy|Solar|Holdings|Company|Co\b)"), ("GS칼텍스", r"GS Caltex"),
    ("효성중공업(관련)", r"Hyosung HICO|Hyosung Heavy"), ("일진전기(관련)", r"Iljin Electric"),
    ("LG화학", r"\bLG Chem\b"), ("롯데케미칼", r"Lotte Chemical"), ("금호석유화학", r"Kumho Petrochemical"), ("S-OIL", r"\bS-Oil\b"),
    ("HD현대오일뱅크", r"Hyundai Oil ?bank"), ("SK이노베이션", r"\bSK Innovation"), ("DL케미칼(자회사)", r"\bKraton\b"),
    ("솔루스첨단소재", r"Solus Advanced Materials|Volta Energy Solutions"),   # 12-20 기자 명시(전지박 자회사 포함)
]
MARK = re.compile(r"</?mark>", re.I)
ADVERSARY = re.compile(r"\sv\.?\s|\svs\.?\s", re.I)
# 문서 설명(docket 줄) → (종류, 등급). 앞의 것부터.
BK_DOCS = [
    (re.compile(r"Largest\s+Unsecured|Top\s+\d+\s+Unsecured|Unsecured\s+Claims?\s+and\s+Are\s+Not\s+Insiders", re.I), "대형 무담보 채권자 명단", "A"),
    (re.compile(r"Voluntary\s+Petition|Chapter\s+(?:7|11|15)\s+Petition|Involuntary\s+Petition", re.I), "파산 신청서(대형 무담보 채권자 명단이 붙는 서류)", "A"),
    (re.compile(r"Creditor\s+Matrix|Mailing\s+Matrix|List\s+of\s+(?:All\s+)?(?:Creditors|Equity)|Schedules?\b|Statement\s+of\s+Financial\s+Affairs", re.I),
     "채권자 목록·재산 목록", "B"),
    (re.compile(r"Executory\s+Contract|Unexpired\s+Lease|\bAssum|\bReject|\bCure\b", re.I), "계약 인수·거절(채무자의 계약 상대)", "B"),
    (re.compile(r"\bSale\b|Bid(?:ding)?\s+Procedures|Asset\s+Purchase|Stalking", re.I), "자산 매각(입찰)", "B"),
    (re.compile(r"Proof\s+of\s+Claim|\bClaims?\b", re.I), "채권 신고·채권 목록", "B"),
    (re.compile(r"Notice\s+of\s+Appearance|Request\s+for\s+(?:Special\s+)?Notice|Pro\s+Hac", re.I), "출입처 쪽 송달 요청·대리인", "C"),
]


def is_bankruptcy(x):
    return bool(BK_COURT_ID.match(str(x.get("court_id") or x.get("courtId") or "").lower())) or "bankruptcy" in str(x.get("court") or "").lower()


def debtor_name(case):
    return re.sub(r"^\s*In re:?\s*", "", case or "", flags=re.I).strip()


def beat_debtor(case):
    """출입처 미국 법인이 채무자인 파산 사건명(소송·딜러·금융 계열 제외) → 출입처 이름들."""
    if ADVERSARY.search(case or "") or DEALER.search(case or "") or FINANCE_ARM.search(case or ""):
        return []
    name = debtor_name(case)
    return sorted({c for c, rx in BK_NAMES if re.match(rf"(?:{rx})", name, re.I)})


def classify(x):
    court = (x.get("court_id") or "").lower()
    case = x.get("caseName") or ""
    nos = (x.get("suitNature") or "").strip()
    cause = x.get("cause") or ""
    if court == "cit":
        return "국제무역법원(무역구제 소송)", 0
    if court == "cafc":
        return "연방순회항소법원", 0
    if is_bankruptcy(x):
        if beat_debtor(case):
            return "미국 파산 신청(출입처 미국 법인이 채무자)", 0
        if ADVERSARY.search(case):
            return "미국 파산 법원 소송(관리인·채무자 제기 — 부인권·반환 청구 등)", 1
        if DEALER.search(case):
            return "딜러 파산(독립 사업자 — 출입처 아님)", 3
        return "미국 파산 사건 채권자·이해관계인", 2
    if re.search(r"^In re\b|Multidistrict|MDL", case, re.I):
        return "병합·집단 소송", 1
    if re.search(r"Schedule A|Unincorporated Associations", case, re.I):
        return "위조품 단속(상표)", 3
    # 12-13: 'Liu v. Kia America'(190 계약)·'Thibodeaux v. Kia America'(890 기타 법령)처럼 근거가 매그너슨-모스 보증법(소비자 제품 보증 —
    # 레몬법 소송)인 사건이 종류 칸만 보고 계약·기타 법령(B)으로 떴다. 이 법은 소비자만 쓰는 법이라 종류 칸보다 먼저 소비자 소송으로 접는다
    if MMWA.search(cause):
        return "소비자·제조물책임", 3
    for rx, name, pri in NOS:
        if re.match(rx, nos):
            return name, pri
    if CONSUMER_CAUSE.search(cause) or INJURY_PARTY.search(case):
        return "소비자·제조물책임", 3
    # 11-21: 'Vierra v. Hyundai Motor America'처럼 개인 원고가 판매법인(현대·기아·제네시스 미국)을 상대로 낸 접수 직후 사건은 종류·사유 칸이 비어
    # '분류 없음'(B)으로 떴다 — 대부분 차량 결함·보증(레몬법) 소송이다. 칸이 채워지면 다음 실행에서 다시 분류한다(사건 목록은 실행마다 다시 분류)
    if not nos and not cause and INDIVIDUAL_V_SALES.match(case) and not ENTITY.search(case.split(" v. ")[0]):
        return "분류 대기(개인 원고 — 소비자 소송일 수 있음)", 3
    return "분류 없음", 2


class Budget:
    def __init__(self, n):
        self.left = n
        self.stop = None   # set when a refused token / long throttle should end every later CourtListener call
        self.slow = CL_SLOW_RETRIES   # 시간 초과 뒤 한 번 더 — 실행 전체에서 남은 횟수
        self.slowed = 0               # 그렇게 다시 한 횟수(공개 로그 건수)

    def take(self):
        if self.left <= 0:
            return False
        self.left -= 1
        return True

    def retry_slow(self, err):
        """시간 초과·연결 오류면 한 번 더 할지(실행 전체 CL_SLOW_RETRIES번까지)."""
        if err not in SLOW_ERRORS or self.slow <= 0:
            return False
        self.slow -= 1
        self.slowed += 1
        return True


def cl_search(query, since, token, budget, *, get=None, sleep=time.sleep):
    """One group query, following `next` up to MAX_PAGES. Returns (rows, error, complete)."""
    if get is None:
        import requests
        get = requests.get
    headers = {"User-Agent": "seoul-reporting-radar (github.com/shhong9173-art)", "Accept": "application/json",
               "Authorization": f"Token {token}"}
    # highlight=on(12-07): 문서 검색 대목에 <mark> — 파산 사건 문서에 출입처 이름이 나온 자리를 원문 그대로 남긴다. 다른 칸은 꼬리표를 걷어 예전과 같게
    rows, url, params = [], CL_API, {"q": query, "type": "r", "order_by": "dateFiled desc", "filed_after": since, "highlight": "on"}
    for _ in range(MAX_PAGES):
        retried, slow = False, False
        while True:
            if not budget.take():
                return rows, "호출 예산 소진", False
            try:
                r = get(url, params=params, headers=headers, timeout=CL_RETRY_TIMEOUT if slow else CL_TIMEOUT)
            except Exception as e:
                sleep(CALL_GAP)
                if not slow and budget.retry_slow(type(e).__name__):
                    slow = True
                    sleep(CL_RETRY_PAUSE)
                    continue
                return rows, type(e).__name__ + (f"(한 번 더 {CL_RETRY_TIMEOUT}초 기다려도)" if slow else ""), False
            sleep(CALL_GAP)
            if r.status_code == 429 and not retried:
                wait = int(re.sub(r"\D", "", str((getattr(r, "headers", None) or {}).get("Retry-After", ""))) or 0)
                if 0 < wait <= MAX_RETRY_AFTER:
                    sleep(wait)
                    retried = True
                    continue
                return rows, f"HTTP 429 호출 한도(재시도 {wait or '?'}초 뒤)", False
            break
        if r.status_code == 401:
            return rows, "HTTP 401 토큰 거부", False
        if r.status_code == 429:
            return rows, "HTTP 429 호출 한도", False
        if r.status_code != 200:
            return rows, f"HTTP {r.status_code}", False
        try:
            body = r.json()
        except ValueError:
            return rows, "JSON 아님", False
        rows += [{**unmark(x), "_raw": x} for x in body.get("results") or [] if isinstance(x, dict)]
        url, params = body.get("next"), None
        if not url:
            return rows, None, True
    return rows, None, False  # more pages than MAX_PAGES


def cl_call(url, token, budget, *, params=None, get=None, sleep=time.sleep):
    """One CourtListener API call with the same spacing and 429 handling as the searches. Returns (body, error)."""
    if get is None:
        import requests
        get = requests.get
    headers = {"User-Agent": "seoul-reporting-radar (github.com/shhong9173-art)", "Accept": "application/json",
               "Authorization": f"Token {token}"}
    slow = False
    for attempt in (1, 2, 3):
        if not budget.take():
            return None, "호출 예산 소진"
        try:
            r = get(url, params=params, headers=headers, timeout=CL_RETRY_TIMEOUT if slow else CL_TIMEOUT)
        except Exception as e:
            sleep(CALL_GAP)
            if not slow and budget.retry_slow(type(e).__name__):
                slow = True
                sleep(CL_RETRY_PAUSE)
                continue
            return None, type(e).__name__ + (f"(한 번 더 {CL_RETRY_TIMEOUT}초 기다려도)" if slow else "")
        sleep(CALL_GAP)
        if r.status_code == 429 and attempt == 1:
            wait = int(re.sub(r"\D", "", str((getattr(r, "headers", None) or {}).get("Retry-After", ""))) or 0)
            if 0 < wait <= MAX_RETRY_AFTER:
                sleep(wait)
                continue
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}" + (" 토큰 거부" if r.status_code == 401 else "")
        try:
            return r.json(), None
        except ValueError:
            return None, "JSON 아님"
    return None, "HTTP 429 호출 한도"


def clean_text(v, n=400):
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(v or ""))).strip()[:n]


HOLDING_MAX = 300


def clip(v, n):
    """clean_text, but a cut text ends in '…' so a clause cut mid-word ('… antidumping an') isn't read as the whole ruling."""
    t = clean_text(v, 10 ** 6)
    return t if len(t) <= n else t[:n].rstrip() + "…"


def marked(holding):
    """A summary stored before the cut mark: exactly HOLDING_MAX characters means it was cut (12-12 SeAH Slip Op. 26-141)."""
    h = holding or None
    return h + "…" if h and len(h) == HOLDING_MAX and not h.endswith("…") else h


def beat_in(text):
    return sorted({c for c, rx in PARTIES if re.search(rx, text or "", re.I)})


def unmark(v):
    """하이라이트 꼬리표(<mark>)를 걷은 값(목록·사전 안까지). 하이라이트된 칸만 HTML 글자 참조(&amp; 등)를 푼다."""
    if isinstance(v, str):
        return html.unescape(MARK.sub("", v)) if "<mark" in v.lower() else v
    if isinstance(v, list):
        return [unmark(y) for y in v]
    if isinstance(v, dict):
        return {k: unmark(y) for k, y in v.items()}
    return v


def mark_spans(text):
    """하이라이트된 글 → (꼬리표 뺀 글, 꼬리표가 감싼 자리들)."""
    out, spans, pos, start = [], [], 0, None
    for part in re.split(r"(</?mark>)", text or "", flags=re.I):
        low = part.lower()
        if low == "<mark>":
            start = pos
        elif low == "</mark>":
            if start is not None:
                spans.append((start, pos))
            start = None
        elif part:
            part = html.unescape(part)
            out.append(part)
            pos += len(part)
    return "".join(out), spans


def bk_kind(text):
    for rx, kind, tier in BK_DOCS:
        if rx.search(text or ""):
            return kind, tier
    return "기타 문서", "C"


def bk_docs(raw):
    """파산 사건의 하이라이트된 문서들 → ([문서 줄], 출입처 이름들). 출입처 이름이 하이라이트 자리와 겹칠 때만, 금융 계열 이름은 빼고.
    대목은 원문 그대로(앞뒤만 자름)."""
    docs, beats = [], set()
    for d in (raw or {}).get("recap_documents") or []:
        if not isinstance(d, dict):
            continue
        quotes = []
        for field in ("snippet", "description", "short_description"):
            text = d.get(field)
            if not isinstance(text, str) or "<mark" not in text.lower():
                continue
            plain, spans = mark_spans(text)
            masked = FINANCE_ARM.sub(lambda f: " " * len(f.group(0)), plain)
            for s0, e0 in spans:
                for c, rx in BK_NAMES:
                    hit = next((h for h in re.finditer(rx, masked, re.I) if h.start() < e0 and h.end() > s0), None)
                    if not hit or c in {q[0] for q in quotes}:
                        continue
                    a, b = max(0, hit.start() - 90), min(len(plain), hit.end() + 150)
                    q = re.sub(r"\s+", " ", plain[a:b]).strip()
                    quotes.append((c, ("…" if a > 0 else "") + q + ("…" if b < len(plain) else "")))
        if not quotes:
            continue
        beats.update(c for c, _ in quotes)
        about = " ".join(clean_text(unmark(d.get(k)), 300) for k in ("description", "short_description", "document_type"))
        kind, tier = bk_kind(about)
        docs.append({k: v for k, v in {
            "entry": d.get("entry_number"), "doc": d.get("document_number"),
            "desc": clean_text(unmark(d.get("description") or d.get("short_description")), 200) or None,
            "date": str(d.get("entry_date_filed") or "")[:10] or None, "kind": kind, "tier": tier,
            "quotes": [{"beat": c, "text": q} for c, q in quotes[:3]],
            "url": CL_SITE + d["absolute_url"] if d.get("absolute_url") else None}.items() if v is not None})
    return docs, sorted(beats)


def bk_mention(x, group, now, stamp, prev):
    """당사자가 아닌 파산 법원 사건 → (기록, None) 또는 (None, 버린 까닭). 회사 채무자(개인 7·13장·소송 사건 제외)만."""
    if not is_bankruptcy(x):
        return None, None
    case = x.get("caseName") or ""
    chapter = str(x.get("chapter") or "").strip()
    if ADVERSARY.search(case):
        return None, "소송"
    if chapter == "13" or not BUSINESS.search(debtor_name(case)):
        return None, "개인"
    docs, beats = bk_docs(x.get("_raw") or x)
    if not docs:
        return None, "대목 없음"
    rid = f"clbk:{x.get('docket_id')}"
    old = prev.get(rid) or {}
    order = {"A": 0, "B": 1, "C": 2}
    best = min(docs, key=lambda d: order.get(d["tier"], 3))
    latest = max([str(x.get("dateFiled") or "")] + [d.get("date") or "" for d in docs])
    rec = {"id": rid, "beat": beats, "groups": [group], "debtor": debtor_name(case)[:160], "caseName": case[:200],
           "court": x.get("court"), "courtId": x.get("court_id"), "chapter": chapter or None, "docketNumber": x.get("docketNumber"),
           "dateFiled": x.get("dateFiled"), "latest": latest or None, "docs": docs[:5], "moreDocs": bool(x.get("more_docs")),
           "kind": best["kind"], "tier": best["tier"], "url": CL_SITE + (x.get("docket_absolute_url") or ""),
           "firstSeen": old.get("firstSeen") or stamp}
    recent_from = (now - dt.timedelta(days=BK_RECENT_DAYS)).strftime("%Y-%m-%d")
    # 처음 보는 사건의 날짜(문서 날짜 포함)가 14일보다 오래됐으면 기준선(AGENTS.md — 감시 첫 실행·나중 읽기 같은 규칙)
    if old.get("baseline") or (not old and (latest or "") < recent_from):
        rec["baseline"] = True
    return rec, None


def merge_mention(found, rec):
    have = found.get(rec["id"])
    if not have:
        found[rec["id"]] = rec
        return
    have["beat"] = sorted(set(have["beat"]) | set(rec["beat"]))
    have["groups"] = sorted(set(have["groups"]) | set(rec["groups"]))
    keys = {(d.get("entry"), d.get("doc"), d.get("desc")) for d in have["docs"]}
    have["docs"] = (have["docs"] + [d for d in rec["docs"] if (d.get("entry"), d.get("doc"), d.get("desc")) not in keys])[:5]
    order = {"A": 0, "B": 1, "C": 2}
    best = min(have["docs"], key=lambda d: order.get(d["tier"], 3))
    have["kind"], have["tier"] = best["kind"], best["tier"]
    have["latest"] = max(have.get("latest") or "", rec.get("latest") or "") or None


def explain(x):
    """One factual line from docket fields (원심·사건 유형·역할). None when the fields say nothing more than the title."""
    court, src, kind = x.get("courtId"), x.get("appealFrom") or "", x.get("caseType") or ""
    who = "·".join(x.get("beat") or [])
    if court == "cafc":
        if re.search(r"Patent and Trademark", src, re.I):
            board = "특허심판원(PTAB) " if re.search(r"Patent Trial", kind, re.I) else ""
            return f"{who}, 미국 특허청 {board}결정에 불복해 연방순회항소법원에 항소(사건 {x.get('docketNumber')}, {x.get('dateFiled')} 접수)"
        if re.search(r"International Trade Commission", src, re.I):
            return f"{who}, 미국 ITC 결정 관련 연방순회항소법원 항소(사건 {x.get('docketNumber')}, {x.get('dateFiled')} 접수)"
        if re.search(r"Court of International Trade", src, re.I):
            return f"{who}, 국제무역법원 판결 관련 연방순회항소법원 항소(사건 {x.get('docketNumber')}, {x.get('dateFiled')} 접수)"
        if src:
            return f"{who}, 연방순회항소법원 항소(원심: {src[:60]}, {x.get('dateFiled')} 접수)"
        return None
    if court == "cit" and x.get("role") == "원고" and re.search(r"\bv\.?\s+United States", x.get("caseName") or "", re.I):
        return f"{who}, 미국 정부를 상대로 국제무역법원에 소송 제기({x.get('dateFiled')} 접수, 다툰 판정은 소장에서 확인)"
    return None


def gloss(holding):
    """Word-for-word gloss of the ruling verbs that open a clause ('Sustaining in part and remanding in part …' →
    '일부 유지·일부 재검토 환송'). A verb inside the object ('… motion to dismiss') is not read."""
    text, out = holding or "", []
    for m in VERB.finditer(text):
        before = text[:m.start()].rstrip()
        word = re.match(r"[A-Za-z]+", m.group(0)).group(0)
        if before and not re.search(r"(?:\band|[,;])$", before, re.I):
            continue
        if not (word.isupper() or re.search(r"(?:ing|ed)$", word, re.I)):
            continue
        ko = ("일부 " if m.group(2) else "") + VERB_KO[m.group(1).lower()]
        if ko not in out:
            out.append(ko)
    return "·".join(out) or None


def reading(row):
    """What the gloss implies for a beat plaintiff against the government — labelled as a reading, never as the result."""
    ko, h = row.get("holdingKo") or "", row.get("holding") or ""
    if row.get("courtId") != "cit" or row.get("role") != "원고" or not ko:
        return None
    agency = re.search(r"Commerce|Commission|\bITC\b|Customs|agency", h, re.I)
    if ko == "유지" and agency:
        return "원고 쪽 청구가 받아들여지지 않았다는 뜻으로 읽힘(판결문 본문 확인 전)"
    if "재검토 환송" in ko and agency:
        return "원고 주장 일부 이상을 받아들여 기관에 재검토를 돌려보냈다는 뜻으로 읽힘(판결문 본문 확인 전)"
    return None


def opinions(token, now, previous, budget, *, get=None, sleep=time.sleep):
    """Trade court / Federal Circuit opinions of the last OPINION_DAYS naming a beat party (case name or caption)."""
    since = (now - dt.timedelta(days=OPINION_DAYS)).strftime("%Y-%m-%d")
    query = " OR ".join(f'"{p}"' for _, phrases in GROUPS for p in phrases)
    prev = {x["id"]: x for x in (previous or {}).get("opinions", []) if isinstance(x, dict) and x.get("id")}
    if budget.stop:
        return list(prev.values()), {"source": OPINION_SOURCE, "kind": "opinions", "status": "failed", "error": f"앞 질의 중단({budget.stop})"}
    body, err = cl_call(CL_API, token, budget, params={"q": query, "type": "o", "order_by": "dateFiled desc", "filed_after": since,
                                                     "court": " ".join(OPINION_COURTS)}, get=get, sleep=sleep)
    if err:
        return list(prev.values()), {"source": OPINION_SOURCE, "kind": "opinions", "status": "failed", "error": err}
    rows, texts = [], TEXT_BUDGET
    for x in body.get("results") or []:
        if (x.get("court_id") or "").lower() not in OPINION_COURTS:
            continue
        op = (x.get("opinions") or [{}])[0] or {}
        # Parties come from the caption only: a slip opinion that merely cites 'POSCO v. United States' is not POSCO's case.
        caption = re.split(r"\bOPINION\b|\bDated:|\bBefore:", clean_text(op.get("snippet"), 600))[0]
        beat = beat_in(f"{x.get('caseName') or ''} {x.get('caseNameFull') or ''} {caption}")
        if not beat:
            continue
        oid = f"op:{x.get('cluster_id')}"
        old = prev.get(oid, {})
        plaintiff = any(re.match(rf"^\s*(?:{rx})", x.get("caseName") or "", re.I) for c, rx in PARTIES if c in beat)
        row = {"id": oid, "beat": beat, "court": x.get("court"), "courtId": (x.get("court_id") or "").lower(),
               "caseName": x.get("caseName") or "", "docketNumber": x.get("docketNumber"), "dateFiled": x.get("dateFiled"),
               "slipOp": slip_of(caption, op.get("download_url")) or old.get("slipOp"), "role": "원고" if plaintiff else "피고·참가인 등",
               "url": CL_SITE + (x.get("absolute_url") or ""), "pdf": op.get("download_url"),
               "holding": marked(old.get("holding")), "holdingKo": old.get("holdingKo"), "reading": old.get("reading"),
               "firstSeen": old.get("firstSeen") or now.isoformat(timespec="seconds")}
        if not old and texts > 0 and op.get("id") and not budget.stop:
            texts -= 1
            got, terr = cl_call(f"{CL_BASE}/opinions/{op['id']}/", token, budget, params={"fields": "plain_text"}, get=get, sleep=sleep)
            raw = str((got or {}).get("plain_text") or "")
            m = HOLDING.search(clean_text(raw[:8000], 8000)) if row["courtId"] == "cit" else None
            d = DISPOSITION.findall(raw[-6000:]) if row["courtId"] == "cafc" else []
            if m or d:
                full = clean_text(m.group(1) if m else d[-1], 1000)
                row["holding"] = clip(full, HOLDING_MAX)
                row["holdingKo"] = gloss(full)    # verbs past the shown cut ('…, and remanding in part') still count
                row["reading"] = reading(row)
            elif terr:
                row["holdingError"] = terr
        rows.append(row)
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    have = {r["id"] for r in rows}
    rows += [x for x in prev.values() if x["id"] not in have and str(x.get("dateFiled") or "") >= keep_from]
    rows.sort(key=lambda r: str(r.get("dateFiled") or ""), reverse=True)
    return rows, {"source": OPINION_SOURCE, "kind": "opinions", "status": "ok", "returned": len(body.get("results") or []),
                  "own": len(have), "since": since}


def cit_direct(now, previous, *, get=None, sleep=None):
    """Beat-party rulings from the trade court's own slip-opinion list (same day; CourtListener can lag)."""
    if get is None:
        import requests
        get = requests.get
    if sleep is None:
        import time
        sleep = time.sleep
    since = (now - dt.timedelta(days=OPINION_DAYS)).date()
    prev = {x.get("slipOp"): x for x in (previous or {}).get("opinions", []) if isinstance(x, dict) and x.get("slipOp")}
    years = [now.year - 1, now.year] if now.month == 1 else [now.year]
    rows = []
    for y in years:
        r = err = None
        for attempt in (1, 2):  # 10-29 22:50 한 번 ConnectionError(앞뒤 실행 정상): 연결 오류·5xx만 한 번 다시
            try:
                r, err = get(CIT_LIST.format(year=y), headers={"User-Agent": "Mozilla/5.0 seoul-reporting-radar"}, timeout=40), None
            except Exception as e:  # noqa: BLE001
                r, err = None, type(e).__name__
            if attempt == 1 and (err or r.status_code >= 500):
                sleep(10.0)
                continue
            break
        if err:
            return rows, {"source": CIT_SOURCE, "kind": "opinions-direct", "status": "failed", "error": err}
        if r.status_code != 200:
            return rows, {"source": CIT_SOURCE, "kind": "opinions-direct", "status": "failed", "error": f"HTTP {r.status_code}"}
        for pdf, slip, caption, date, court_no, judge in CIT_ROW.findall(r.text):
            caption = clean_text(re.sub(r"<[^>]+>", " ", caption), 300)
            try:
                filed = dt.datetime.strptime(date, "%m/%d/%Y").date()
            except ValueError:
                continue
            if filed < since:
                continue
            beat = beat_in(caption)
            if not beat:
                continue
            old = prev.get(slip, {})
            plaintiff = any(re.match(rf"^\s*(?:{rx})", caption, re.I) for c, rx in PARTIES if c in beat)
            rows.append({"id": f"cit:{slip}", "beat": beat, "court": "Court of International Trade", "courtId": "cit", "caseName": caption,
                         "docketNumber": clean_text(re.sub(r"<[^>]+>", " ", court_no), 40), "dateFiled": filed.isoformat(), "slipOp": slip,
                         "judge": clean_text(re.sub(r"<[^>]+>", " ", judge), 40), "role": "원고" if plaintiff else "피고·참가인 등",
                         "url": CIT_SITE + pdf if pdf.startswith("/") else pdf, "pdf": CIT_SITE + pdf if pdf.startswith("/") else pdf,
                         "holding": marked(old.get("holding")), "holdingKo": old.get("holdingKo"), "reading": old.get("reading"),
                         "firstSeen": old.get("firstSeen") or now.isoformat(timespec="seconds"), "via": "cit"})
    return rows, {"source": CIT_SOURCE, "kind": "opinions-direct", "status": "ok", "own": len(rows)}


def slip_of(caption, pdf=None):
    """판결 번호(Slip Op.) — 첫머리 글에 없으면 국제무역법원 PDF 주소('…/files/26-131.pdf')에서.
    11-21 운영: CourtListener 'POSCO v. United States' 첫머리 글에 번호가 없어 법원 목록의 같은 판결(26-131)과 두 줄로 나왔다."""
    m = re.search(r"Slip Op\.?\s*(\d{2}-\d{1,3})", caption or "")
    if m:
        return m.group(1)
    m = re.search(r"cit\.uscourts\.gov/\S*?/(\d{2}-\d{1,3})\.pdf$", str(pdf or ""), re.I)
    return m.group(1) if m else None


HOLDING_RETRIES = 3   # 요지를 못 뽑은 판결은 다음 실행들에서 이만큼 더 읽는다


def retry_holdings(rows, token, now, previous, budget, *, get=None, sleep=time.sleep, limit=TEXT_BUDGET):
    """12-12 운영: KG스틸(KG Dongbu Steel) Slip Op. 26-130 요지가 '미추출'로 남았다 — 판결문 전문은 처음 본 실행에 한 번만
    읽는데, 그때 CourtListener 전문(plain_text)이 비었거나 요지 괄호가 없으면 다시 읽지 않았다. 요지 없는 CourtListener 판결을
    다음 실행들에서 몇 번 더 읽는다(이번 실행에 처음 본 줄은 opinions()가 이미 읽었으니 뺀다)."""
    stamp = now.isoformat(timespec="seconds")
    prev = {x.get("id"): x for x in (previous or {}).get("opinions", []) if isinstance(x, dict)}
    for row in rows:
        if limit <= 0 or budget.stop:
            break
        rid = str(row.get("id") or "")
        if row.get("holding") or not rid.startswith("op:") or row.get("courtId") not in ("cit", "cafc"):
            continue
        if str(row.get("firstSeen") or "") >= stamp:
            continue
        tries = max(int(row.get("holdingTries") or 0), int((prev.get(rid) or {}).get("holdingTries") or 0))
        if tries >= HOLDING_RETRIES:
            row["holdingTries"] = tries
            continue
        limit -= 1
        row["holdingTries"] = tries + 1
        got, err = cl_call(f"{CL_BASE}/opinions/", token, budget, params={"cluster": rid[3:], "fields": "plain_text"}, get=get, sleep=sleep)
        raw = " ".join(str((o or {}).get("plain_text") or "") for o in (got or {}).get("results") or [])
        m = HOLDING.search(clean_text(raw[:8000], 8000)) if row["courtId"] == "cit" else None
        d = DISPOSITION.findall(raw[-6000:]) if row["courtId"] == "cafc" else []
        if m or d:
            row["holding"] = clean_text(m.group(1) if m else d[-1], 300)
            row["holdingKo"] = gloss(row["holding"])
            row["reading"] = reading(row)
            row.pop("holdingError", None)
        elif err:
            row["holdingError"] = err
    return rows


def pdf_head_text(content, pages=2):
    import io
    from pypdf import PdfReader
    doc = PdfReader(io.BytesIO(content)).pages
    return " ".join((doc[i].extract_text() or "") for i in range(min(pages, len(doc))))


def cit_pdf_holdings(rows, previous, *, get, sleep=time.sleep, limit=TEXT_BUDGET, text_of=pdf_head_text):
    """12-18: 법원 목록에서만 본 판결(cit:…)은 CourtListener가 늦게 올려 요지가 '미추출'로 남았다(12-16 현대제철 Slip Op. 26-150 —
    radar_today A에 '요지 미추출(판결문 확인)'). 법원 PDF 첫 두 쪽의 대괄호 요지('[Sustaining …]')를 읽는다. CourtListener 줄과 합쳐진
    판결은 그 줄의 법원 PDF(citPdf)로. 판결마다 CIT_PDF_TRIES번까지, 실행마다 limit건까지."""
    prev = {x.get("id"): x for x in (previous or {}).get("opinions", []) if isinstance(x, dict)}
    for row in rows:
        if limit <= 0:
            break
        url = row.get("citPdf") or (row.get("pdf") if row.get("courtId") == "cit" else None)
        if row.get("holding") or not str(url or "").startswith((CIT_FILES, CIT_FILES.replace("https://", "http://"))):
            continue
        old = prev.get(row.get("id")) or {}
        same_rule = lambda x: int(x.get("pdfRule") or 1) == CIT_PDF_RULE
        tries = max(int(row.get("pdfTries") or 0) if same_rule(row) else 0, int(old.get("pdfTries") or 0) if same_rule(old) else 0)
        if tries >= CIT_PDF_TRIES:
            row["pdfTries"], row["pdfRule"] = tries, CIT_PDF_RULE
            continue
        limit -= 1
        row["pdfTries"], row["pdfRule"] = tries + 1, CIT_PDF_RULE
        try:
            r = get(url.replace("http://", "https://", 1), headers={"User-Agent": "Mozilla/5.0 seoul-reporting-radar"}, timeout=60)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            if len(r.content or b"") > CIT_PDF_MAX:
                raise RuntimeError("PDF 8MB 넘음")
            text = text_of(r.content)
        except Exception as e:  # noqa: BLE001
            row["holdingError"] = f"법원 PDF {str(e)[:40] or type(e).__name__}"
            sleep(1.0)
            continue
        head = clean_text(text[:8000], 8000)
        m = HOLDING.search(head) or HOLDING_ANY.search(head)
        if m:
            full = clean_text(m.group(1), 1000)
            row["holding"] = clip(full, HOLDING_MAX)
            row["holdingKo"] = gloss(full) or "기타(원문 확인)"
            row["reading"] = reading(row)
            row["holdingFrom"] = "법원 PDF"
            row.pop("holdingError", None)
        else:
            # 왜 못 뽑았는지 남긴다(글자가 없는 스캔 PDF인지, 괄호 요지가 없는 판결인지)
            row["holdingError"] = "법원 PDF 글자 없음(스캔 가능)" if len(head.strip()) < 200 else "법원 PDF 첫 두 쪽에 괄호 요지 없음"
        sleep(1.0)
    return rows


def merge_opinions(cl_rows, cit_rows):
    """One row per slip opinion: the CourtListener row (holding text) wins, but keeps the earliest firstSeen."""
    by_slip = {r["slipOp"]: r for r in cit_rows if r.get("slipOp")}
    out = []
    # 예전에 번호 없이 저장된 CourtListener 줄도 PDF 주소로 번호를 채운다(21일 조회 창을 지나면 다시 안 읽는다)
    cl_rows = [r if r.get("slipOp") or not slip_of("", r.get("pdf")) else {**r, "slipOp": slip_of("", r.get("pdf"))} for r in cl_rows]
    for r in cl_rows:
        c = by_slip.pop(r.get("slipOp"), None) if r.get("slipOp") else None
        if c:
            r = {**r, "firstSeen": min(str(r.get("firstSeen") or "9"), str(c.get("firstSeen") or "9")), "citPdf": c.get("pdf"), "judge": c.get("judge")}
        out.append(r)
    out += list(by_slip.values())
    # a CIT-list row seen earlier and now matched by CourtListener under another id must not appear twice
    seen, uniq = set(), []
    for r in sorted(out, key=lambda r: (str(r.get("dateFiled") or ""), r["id"].startswith("op:")), reverse=True):
        k = r.get("slipOp") or r["id"]
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    return uniq


# 12-07 파산 사건 문서 대목(#1508)의 첫 실행은 이어 읽기 창(1주)뿐이었다 — 한 번은 45일 창으로 다시 읽어 그 사이 회사 파산 사건 문서도 본다
# (14일보다 오래된 것은 기준선). 다 읽은(묶음 질의 모두 정상) 실행 뒤에는 다시 하지 않는다.
BK_BACKFILL_V = 1


def window_start(now, previous):
    """45 days on a first or failed run; afterwards a week before the last complete run (fewer pages, same coverage)."""
    floor = now - dt.timedelta(days=WINDOW_DAYS)
    if previous and "bankruptcy" in previous and previous.get("bankruptcyBackfill") != BK_BACKFILL_V:
        return floor.strftime("%Y-%m-%d")
    try:
        last = dt.datetime.fromisoformat(str((previous or {}).get("coveredThrough") or ""))
    except ValueError:
        last = None
    if last and last.tzinfo:
        return max(floor, last - dt.timedelta(days=7)).strftime("%Y-%m-%d")
    return floor.strftime("%Y-%m-%d")


def late_first_read(x):
    """처음 본 때(firstSeen)가 접수일보다 14일 넘게 늦으면 True — AGENTS.md 기준선 규칙."""
    try:
        filed = dt.date.fromisoformat(str(x.get("dateFiled") or "")[:10])
        seen = dt.date.fromisoformat(str(x.get("firstSeen") or "")[:10])
    except ValueError:
        return False
    return (seen - filed).days > LATE_DAYS


def litigation(token, now, previous, *, get=None, sleep=time.sleep, budget=None, mentions=None):
    """mentions(12-07): 넘기면 당사자가 아닌 파산 법원 사건의 출입처 문서 대목을 모은다({id: 기록}, '_dropped': {까닭: 건수})."""
    since = window_start(now, previous)
    stamp = now.isoformat(timespec="seconds")
    prev_bk = {x["id"]: x for x in (previous or {}).get("bankruptcy", []) if isinstance(x, dict) and x.get("id")}
    # 감시 도중 더한 질의 묶음(11-01 '석유화학·정유')의 첫 읽기: 접수 3일보다 오래된 사건은 기준선(baseline) —
    # 미국 의견서·파트너 공시와 같은 규칙. 레이더는 baseline 항목을 접수일로만 센다.
    known = {c.get("source") for c in (previous or {}).get("checks") or [] if c.get("status") == "ok"}
    recent_from = (now - dt.timedelta(days=3)).strftime("%Y-%m-%d")
    late_from = (now - dt.timedelta(days=LATE_DAYS)).strftime("%Y-%m-%d")
    prev = {x["id"]: x for x in (previous or {}).get("cases", []) if isinstance(x, dict) and x.get("id")}
    found, checks = {}, []
    budget = budget or Budget(MAX_CALLS)
    for group, phrases in GROUPS:
        query = " OR ".join(f'"{p}"' for p in phrases)
        rows, err, complete = cl_search(query, since, token, budget, get=get, sleep=sleep)
        own = 0
        # 하이라이트가 실제로 붙는지(12-07 진단): 문서 대목에 <mark>가 있는 결과 수 — 0이면 파산 문서 대목도 못 만든다
        marked = sum(1 for x in rows if any("<mark" in str(d.get(k) or "").lower() for d in (x.get("_raw") or {}).get("recap_documents") or []
                                            if isinstance(d, dict) for k in ("snippet", "description", "short_description")))
        bk_rows = sum(1 for x in rows if is_bankruptcy(x))
        for x in rows:
            parties = [p for p in (x.get("party") or []) if isinstance(p, str)]
            hits = [(company, [p for p in parties if re.search(rx, p, re.I)]) for company, rx in PARTIES]
            hits = [(c, m) for c, m in hits if m]
            if not hits and not parties and is_bankruptcy(x) and ADVERSARY.search(x.get("caseName") or ""):
                # 파산 법원 소송(관리인 v. 출입처)은 법원 공지(RSS)로만 들어와 당사자 칸이 빈 것이 많다 — 사건명 피고 쪽 이름으로 본다(12-07)
                side = ADVERSARY.split(x.get("caseName") or "")[-1]
                side = FINANCE_ARM.sub(" ", side)
                hits = [(c, [side.strip()[:120]]) for c, rx in BK_NAMES if re.search(rx, side, re.I)]
            if not hits:
                # the company is only mentioned in a filing of someone else's case — kept only for a business bankruptcy (12-07)
                if mentions is not None:
                    rec, why = bk_mention(x, group, now, stamp, prev_bk)
                    if rec:
                        merge_mention(mentions, rec)
                    elif why:
                        drop = mentions.setdefault("_dropped", {})
                        drop[why] = drop.get(why, 0) + 1
                continue
            did = f"cl:{x.get('docket_id')}"
            own += 1
            beat = sorted({c for c, _ in hits})
            matched = sorted({p for _, m in hits for p in m})[:6]
            if did in found:
                found[did]["beat"] = sorted(set(found[did]["beat"]) | set(beat))
                continue
            category, pri = classify(x)
            # 출입처가 송달을 요청한 파산 사건이라도 대형 무담보 채권자 명단·신청서 대목에 이름이 있으면 먼저(A)
            if pri == 2 and is_bankruptcy(x) and any(d.get("tier") == "A" for d in bk_docs(x.get("_raw") or x)[0]):
                pri = 1
            case = x.get("caseName") or ""
            plaintiff = any(re.match(rf"^\s*(?:{rx})", case, re.I) for c, rx in PARTIES if c in beat)
            # 'In re: LS Electric Co., Ltd.' at the Federal Circuit is the company's own appeal (e.g. from the patent board).
            in_re = any(re.match(rf"^\s*In re:?\s*(?:{rx})", case, re.I) for c, rx in PARTIES if c in beat)
            found[did] = {
                "id": did, "beat": beat, "group": group, "caseName": case, "court": x.get("court"), "courtId": x.get("court_id"),
                "docketNumber": x.get("docketNumber"), "dateFiled": x.get("dateFiled"), "dateTerminated": x.get("dateTerminated"),
                "suitNature": x.get("suitNature") or "", "cause": x.get("cause") or "", "category": category, "priority": pri,
                "role": "원고" if plaintiff else "신청·항소인(In re)" if in_re else "피고·기타 당사자", "matchedParties": matched, "partyCount": len(parties),
                "url": CL_SITE + (x.get("docket_absolute_url") or ""),
                # 파산 사건이면 출입처 이름이 나온 문서 대목(12-07)
                **({"bkDocs": bk_docs(x.get("_raw") or x)[0][:3]} if is_bankruptcy(x) else {}),
                **({"chapter": str(x.get("chapter"))} if is_bankruptcy(x) and x.get("chapter") else {}),
                "firstSeen": prev.get(did, {}).get("firstSeen") or now.isoformat(timespec="seconds"),
                **({"baseline": True} if (prev.get(did, {}).get("baseline") or (did not in prev and (
                    (known and f"CourtListener {group}" not in known and str(x.get("dateFiled") or "") < recent_from)
                    or (prev and str(x.get("dateFiled") or "") < late_from)))) else {}),
            }
        status = "failed" if err and not rows else ("partial" if err or not complete else "ok")
        checks.append({"source": f"CourtListener {group}", "status": status, "returned": len(rows), "own": own, "since": since, "marked": marked,
                       "bankruptcyRows": bk_rows,
                       **({"error": err} if err else {}), **({} if complete or err else {"error": f"{MAX_PAGES}쪽 초과 — 이후 미조회"})})
        if err and ("401" in err or "429" in err or "예산" in err):
            for g2, _ in GROUPS[GROUPS.index((group, phrases)) + 1:]:
                checks.append({"source": f"CourtListener {g2}", "status": "failed", "error": f"앞 질의 중단({err})", "returned": 0})
            budget.stop = err
            break
    return found, checks


def enrich(cases, prev_cases, token, budget, *, get=None, sleep=time.sleep):
    """Origin and case type of Federal Circuit dockets (one call each, DETAIL_BUDGET per run), and the one-line summary
    for every kept case — including ones carried over from earlier runs (운영 10-28: 기존 사건은 설명 없이 남았다)."""
    details = DETAIL_BUDGET
    for x in cases:
        old = prev_cases.get(x["id"]) or {}
        for k in ("appealFrom", "caseType", "detailTried"):
            if old.get(k) and not x.get(k):
                x[k] = old[k]
        if x.get("courtId") == "cafc" and not x.get("detailTried") and details > 0 and not budget.stop:
            details -= 1
            got, err = cl_call(f"{CL_BASE}/dockets/{x['id'].split(':', 1)[1]}/", token, budget,
                               params={"fields": "appeal_from_str,appellate_case_type_information,nature_of_suit"}, get=get, sleep=sleep)
            if got:
                x["appealFrom"] = clean_text(got.get("appeal_from_str"), 120) or None
                x["caseType"] = clean_text(got.get("appellate_case_type_information"), 120) or None
            if got or (err or "").startswith("HTTP 404"):
                x["detailTried"] = True  # timeouts and throttling are tried again next run
        x["summary"] = explain(x)


def is_337(title):
    return trw.is_337(title)


def itc_337(now, previous, *, get=None, sleep=time.sleep):
    """ITC notices of the last WINDOW_DAYS that are Section 337 matters, kept when the body names a beat company."""
    since = (now - dt.timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
    params = [("conditions[agencies][]", "international-trade-commission"), ("conditions[publication_date][gte]", since),
              ("order", "newest"), ("per_page", "200")]
    for f in ("title", "publication_date", "html_url", "document_number", "raw_text_url", "type"):
        params.append(("fields[]", f))
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(trw.FR_API, params=params, headers={"User-Agent": trw.UA, "Accept": "application/json"}, timeout=40)
        if r.status_code != 200:
            return [], f"HTTP {r.status_code}", 0
        data = r.json()
    except Exception as e:
        return [], type(e).__name__, 0
    prev = {x["id"]: x for x in (previous or {}).get("itc", []) if isinstance(x, dict) and x.get("id")}
    seen = set((previous or {}).get("itcChecked") or [])
    rows, budget, checked = [], ITC_BODY_BUDGET, []
    for x in data.get("results") or []:
        title = x.get("title") or ""
        if not is_337(title):
            continue
        did = f"fr:{x.get('document_number')}"
        checked.append(did)
        if did in prev:
            rows.append(prev[did])
            continue
        if did in seen or budget <= 0 or not x.get("raw_text_url"):
            continue
        budget -= 1
        body, err = trw.get_text(x["raw_text_url"], get=get, headers={"User-Agent": trw.UA, "Accept": "text/plain,text/html"})
        sleep(0.5)
        if body is None:
            checked.pop()  # retry next time
            continue
        named = trw.named_companies(trw.text_lines(body))
        if named:
            rows.append({"id": did, "date": x.get("publication_date"), "title": title, "url": x.get("html_url"),
                         "stage": "제소 접수" if re.search(r"Receipt of Complaint", title, re.I) else
                                  ("조사 개시" if re.search(r"Institution", title, re.I) else
                                   ("최종 판정" if re.search(r"Final", title, re.I) else
                                    ("예비 판정" if re.search(r"Initial Determination", title, re.I) else "절차 고시"))),
                         "named": named, "firstSeen": now.isoformat(timespec="seconds")})
    return rows, None, sorted(set(checked) | seen)[-600:]


def investee_names(investees):
    """출자 법인 기록(overseas-registry investees) → [(본이름, 정규화 열쇠, 출자 출입처 줄)]. 단순투자(스타트업 지분) 먼저."""
    out, seen = [], set()
    for rec in investees or []:
        if not isinstance(rec, dict):
            continue
        name = rec.get("name") if rec.get("mode") == "base" else ukinv.base_of(rec.get("name"))
        key = ukinv.norm_co(name) if name else ""
        if not key or key in seen or '"' in name or "\\" in name:
            continue
        seen.add(key)
        holders = [{k: h.get(k) for k in ("company", "stake", "book", "purpose", "report", "raw", "since") if h.get(k)}
                   for h in rec.get("holders") or [] if isinstance(h, dict)]
        if holders:
            out.append((name, key, holders))
    out.sort(key=lambda t: (not any(str(h.get("purpose") or "").startswith("단순") for h in t[2]), t[1]))
    return out


def debtor_key(case):
    """파산 사건명 → 채무자 본이름의 정규화 열쇠('In re: Envisics, Inc., et al.' → 'ENVISICS')."""
    name = ET_AL.sub("", debtor_name(case))
    base = ukinv.base_of(name)
    return ukinv.norm_co(base) if base else ""


def investee_bankruptcy(token, now, previous, investees, budget, *, get=None, sleep=time.sleep):
    """출자 법인 본이름으로 파산 법원 사건 찾기(차례로) → (기록들, 확인 줄, 다음 차례)."""
    names = investee_names(investees)
    prev = {x["id"]: x for x in (previous or {}).get("investeeBankruptcy", []) if isinstance(x, dict) and x.get("id")}
    if not names:
        return list(prev.values()), {"source": "출자 법인 미국 파산(CourtListener 사건명)", "status": "unset", "error": "출자 법인 목록 없음(영국 법인 등기 감시 결과)"}, \
            int((previous or {}).get("investeeCursor") or 0)
    chunks = [names[i:i + INV_CHUNK] for i in range(0, len(names), INV_CHUNK)]
    start = int((previous or {}).get("investeeCursor") or 0) % len(chunks)
    since = (now - dt.timedelta(days=INV_DAYS)).strftime("%Y-%m-%d")
    recent_from = (now - dt.timedelta(days=BK_RECENT_DAYS)).strftime("%Y-%m-%d")
    stamp = now.isoformat(timespec="seconds")
    found, done, err = dict(prev), 0, None
    for n in range(min(INV_QUERIES, len(chunks))):
        if budget.stop:
            err = f"앞 질의 중단({budget.stop})"
            break
        chunk = chunks[(start + n) % len(chunks)]
        index = {key: (name, holders) for name, key, holders in chunk}
        query = "caseName:(" + " OR ".join(f'"{name}"' for name, _, _ in chunk) + ")"
        rows, err, _ = cl_search(query, since, token, budget, get=get, sleep=sleep)
        if err and not rows:
            break
        done += 1
        for x in rows:
            if not is_bankruptcy(x) or ADVERSARY.search(x.get("caseName") or ""):
                continue
            key = debtor_key(x.get("caseName") or "")
            if key not in index:
                continue
            name, holders = index[key]
            rid = f"clinv:{x.get('docket_id')}"
            old = prev.get(rid) or {}
            rec = {"id": rid, "investee": name, "holders": holders[:4], "debtor": debtor_name(x.get("caseName") or "")[:160],
                   "court": x.get("court"), "courtId": x.get("court_id"), "chapter": str(x.get("chapter") or "") or None,
                   "docketNumber": x.get("docketNumber"), "dateFiled": x.get("dateFiled"), "tier": "A",
                   "url": CL_SITE + (x.get("docket_absolute_url") or ""), "firstSeen": old.get("firstSeen") or stamp}
            if old.get("baseline") or (not old and str(x.get("dateFiled") or "") < recent_from):
                rec["baseline"] = True
            found[rid] = rec
        if err:
            break
    keep_from = (now - dt.timedelta(days=BK_KEEP_DAYS)).strftime("%Y-%m-%d")
    rows = sorted([x for x in found.values() if str(x.get("dateFiled") or "") >= keep_from], key=lambda x: str(x.get("dateFiled") or ""), reverse=True)
    check = {"source": "출자 법인 미국 파산(CourtListener 사건명)", "status": "failed" if err and not done else ("partial" if err else "ok"),
             "names": len(names), "chunks": len(chunks), "queried": done, "from": start, "since": since, **({"error": err} if err else {})}
    return rows, check, (start + done) % len(chunks)


def run(token, *, now, previous=None, get=None, sleep=time.sleep, investees=None, investee_error=None, pdf_get=None, tracked_cfg=None,
        discover_scotus=False):
    stamp = now.isoformat(timespec="seconds")
    had_state = bool(previous)
    budget = Budget(MAX_CALLS)
    mentions = {}
    found, checks = litigation(token, now, previous, get=get, sleep=sleep, budget=budget, mentions=mentions)
    dropped = mentions.pop("_dropped", {})
    rulings, ocheck = opinions(token, now, previous, budget, get=get, sleep=sleep)
    rulings = retry_holdings(rulings, token, now, previous, budget, get=get, sleep=sleep)
    checks.append(ocheck)
    cit_rows, ccheck = cit_direct(now, previous, get=get, sleep=sleep)
    checks.append(ccheck)
    rulings = merge_opinions(rulings, cit_rows)
    if pdf_get is not None:   # 운영(main)만 — 시험의 가짜 get은 PDF를 주지 않는다
        rulings = cit_pdf_holdings(rulings, previous, get=pdf_get, sleep=sleep)
    prev_ops = {x["id"] for x in (previous or {}).get("opinions", []) if isinstance(x, dict)}
    prev_slips = {x.get("slipOp") for x in (previous or {}).get("opinions", []) if isinstance(x, dict) and x.get("slipOp")}
    for x in rulings:
        x["isNew"] = bool((previous or {}).get("opinions") is not None and had_state and x["id"] not in prev_ops
                          and not (x.get("slipOp") and x["slipOp"] in prev_slips))
    itc, ierr, checked = itc_337(now, previous, get=get, sleep=sleep)
    checks.append({"source": "미국 관보 ITC 337조", "status": "failed" if ierr else "ok", "returned": len(itc), **({"error": ierr} if ierr else {})})
    # 12-18 진행 중인 주요 소송의 새 기록(tracked_cases.py — 도난 소송 MDL 3052·대법원 상고 26-661). 설정이 없으면(시험) 지난 구역 그대로
    tracked = (previous or {}).get("tracked")
    if tracked_cfg:
        import tracked_cases
        tracked, tchecks = tracked_cases.collect(tracked_cfg, token, now, tracked, cl_call=cl_call, budget=budget, get=get, sleep=sleep,
                                                 discover_new=discover_scotus)
        checks += tchecks
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    prev_cases = {x["id"]: x for x in (previous or {}).get("cases", []) if isinstance(x, dict) and x.get("id")}
    # cases outside this run's window (or from failed queries) stay until KEEP_DAYS
    # 12-07: 남겨 두는 사건도 지금 당사자 규칙으로 다시 본다(규칙이 좁아져 출입처가 아니게 된 것은 뺀다) — 처음 본 때가 접수보다
    # 14일 넘게 늦은 것은 기준선으로(그때 규칙이 없던 기록)
    rule_dropped = 0
    for did, x in prev_cases.items():
        if did in found or str(x.get("dateFiled") or "") < keep_from:
            continue
        parties = [p for p in x.get("matchedParties") or [] if isinstance(p, str)]
        beat = sorted({c for c, rx in PARTIES if any(re.search(rx, p, re.I) for p in parties)})
        if parties and not beat:
            rule_dropped += 1
            continue
        if parties and beat != sorted(x.get("beat") or []):
            x = {**x, "beat": beat}
        if not x.get("baseline") and late_first_read(x):
            x = {**x, "baseline": True}
        if MMWA.search(str(x.get("cause") or "")) and x.get("priority") != 3:   # 12-13: 남겨 둔 레몬법 사건도 접는다
            x = {**x, "category": "소비자·제조물책임", "priority": 3}
        found[did] = x
    cases = sorted(found.values(), key=lambda x: (x["priority"], -int(re.sub(r"\D", "", x.get("dateFiled") or "0") or 0)))
    for x in cases:
        x["isNew"] = bool(had_state and x["id"] not in prev_cases and not x.get("baseline"))
    enrich(cases, prev_cases, token, budget, get=get, sleep=sleep)
    # 12-07 출자 법인 미국 파산(본이름 일치, 차례로) — 남은 호출 예산으로
    # investees=None(목록을 넘기지 않음): 질의도 확인 줄도 없이 지난 기록만 잇는다. 목록 조회 실패는 investee_error로 확인 줄에
    prev_inv = {x["id"] for x in (previous or {}).get("investeeBankruptcy", []) if isinstance(x, dict)}
    if investees is None:
        inv_rows = [x for x in (previous or {}).get("investeeBankruptcy", []) if isinstance(x, dict)]
        inv_cursor = int((previous or {}).get("investeeCursor") or 0)
        if investee_error:
            checks.append({"source": "출자 법인 미국 파산(CourtListener 사건명)", "status": "failed", "error": investee_error})
    else:
        inv_rows, inv_check, inv_cursor = investee_bankruptcy(token, now, previous, investees, budget, get=get, sleep=sleep)
        checks.append(inv_check)
    for x in inv_rows:
        x["isNew"] = bool(had_state and x["id"] not in prev_inv and not x.get("baseline"))
    prev_itc = {x["id"] for x in (previous or {}).get("itc", []) if isinstance(x, dict)}
    if ierr:
        itc = list((previous or {}).get("itc") or [])
    for x in itc:
        x["isNew"] = had_state and x["id"] not in prev_itc
    # 파산 사건 문서 속 출입처(12-07): 이번 창 밖·실패한 질의의 기록은 접수 120일까지 남긴다
    prev_bk = {x["id"]: x for x in (previous or {}).get("bankruptcy", []) if isinstance(x, dict) and x.get("id")}
    bk_from = (now - dt.timedelta(days=BK_KEEP_DAYS)).strftime("%Y-%m-%d")
    for rid, x in prev_bk.items():
        if rid not in mentions and str(x.get("dateFiled") or "") >= bk_from:
            mentions[rid] = x
    order = {"A": 0, "B": 1, "C": 2}
    bankruptcy = sorted(mentions.values(), key=lambda x: (order.get(x.get("tier"), 3), -int(re.sub(r"\D", "", x.get("latest") or "0") or 0)))
    for x in bankruptcy:
        x["isNew"] = bool(had_state and x["id"] not in prev_bk and not x.get("baseline"))
    failed = [c for c in checks if c["status"] != "ok"]
    cl_ok = all(c["status"] == "ok" for c in checks if c["source"].startswith("CourtListener") and c.get("kind") != "opinions")
    covered = stamp if cl_ok else (previous or {}).get("coveredThrough")
    return {"schema": SCHEMA, "generatedAt": stamp, "windowDays": WINDOW_DAYS, "status": "partial" if failed else "complete",
            "coveredThrough": covered, "checks": checks, "cases": cases, "opinions": rulings, "itc": itc, "itcChecked": checked,
            "bankruptcy": bankruptcy, "bankruptcyDropped": dropped, "investeeBankruptcy": inv_rows, "investeeCursor": inv_cursor,
            "casesRuleDropped": rule_dropped, "slowRetries": budget.slowed, **({"tracked": tracked} if tracked else {}),
            # 45일 다시 읽기는 묶음 질의가 모두 정상일 때 끝난 것으로 적는다(실패하면 다음 실행에 다시)
            "bankruptcyBackfill": BK_BACKFILL_V if cl_ok else (previous or {}).get("bankruptcyBackfill"),
            "rules": ["당사자 목록에 출입처(미국 법인 포함)가 있는 사건만. 서류에 이름만 나온 남의 사건은 제외.",
                      "소장 접수는 주장일 뿐 사실 확정이 아니다. 청구 내용·금액은 소장 원문(PACER)으로 확인하고 회사 입장을 듣는다.",
                      "CourtListener에 아직 안 올라온 사건이 있을 수 있다. 0건은 소송 없음이 아니다.",
                      "ITC 337조 고시의 회사명은 제소인·피제소인·제3자일 수 있다. 원문에서 역할을 확인한다.",
                      "판결 요지는 판결문 첫머리 괄호 줄(원문)이다. '결정 유지'·'환송' 같은 풀이는 그 낱말의 뜻일 뿐, 승패와 세율은 판결문 본문에서 확인한다.",
                      "출자 법인 미국 파산은 채무자 이름의 본이름이 출입처 정기보고서 출자 법인 본이름과 같다는 뜻일 뿐이다 — 같은 법인인지는 신청서의 주소·대표자로, 손상·회수 영향은 회사 확인.",
                      "파산 사건 문서에 출입처 이름이 나온 것(당사자 아님)은 채무자가 적은 채권자·계약 상대 목록 등의 한 줄일 뿐이다 — 금액·분쟁 여부·회수 전망은 문서 원문(PDF)과 회사 확인. CourtListener에 올라온 문서만 검색된다.",
                      "조회 실패는 0건이 아니라 미확인."],
            "confirmedScoops": 0}


def main():
    argparse.ArgumentParser(description="미국 소송·ITC 337조 감시(기자 전용 저장소로)").parse_args()
    now = dt.datetime.now(KST)
    cl_token = os.environ.get("COURTLISTENER_TOKEN", "").strip()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not cl_token:
        sys.exit("COURTLISTENER_TOKEN 미설정 — 실행하지 않음(0건 아님)")
    import private_store
    previous = None
    if token:
        try:
            previous = private_store.get("us-litigation", token)
        except private_store.StoreError as e:
            print(f"::warning title=us-litigation-state::이전 상태 조회 실패({e}) — 신규 표시는 이번 실행 기준")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    if private_store.midday_retry_done(previous, now, from_hour=RETRY_FROM_HOUR):
        return
    investees, investee_error = None, None
    if token:
        try:
            investees = (private_store.get("overseas-registry", token) or {}).get("investees") or []
        except private_store.StoreError as e:
            investee_error = f"출자 법인 목록 조회 실패({str(e)[:60]})"
            print(f"::warning title=us-litigation-investees::{investee_error} — 출자 법인 파산 질의는 미확인")
    import requests
    import tracked_cases
    doc = run(cl_token, now=now, previous=previous, investees=investees, investee_error=investee_error, pdf_get=requests.get,
              tracked_cfg=tracked_cases.load_config(), discover_scotus=True)
    tr = doc.get("tracked") or {}
    disc = next((c for c in doc["checks"] if c["source"] == "주요 사건 추적 대법원 새 사건 찾기"), {})
    print(f"::notice title=us-litigation-tracked::대법원 새 사건 찾기 {disc.get('status', '안 함')} · 검색 {disc.get('searched', 0)} · 후보 번호 {disc.get('candidates', 0)} · "
          f"출입처 당사자 새 사건 {disc.get('found', 0)}{' · ' + disc['error'] if disc.get('error') else ''}")
    print(f"::notice title=us-litigation-tracked::주요 사건 추적 {len(tr.get('cases') or [])}건 · "
          + " · ".join(f"{c['id']} {c['status']} 기록 {len(c.get('entries') or [])}(새 {sum(1 for e in c.get('entries') or [] if e.get('isNew') and e.get('firstSeen') == tr.get('generatedAt'))})"
                       f"{' 대법원 회의 ' + c['conference'] if c.get('conference') else ''}" for c in tr.get("cases") or []))
    ok = sum(1 for c in doc["checks"] if c["status"] == "ok")
    shown = sum(1 for x in doc["cases"] if x["priority"] < 3)
    errors = sorted({c.get("error") for c in doc["checks"] if c.get("error")})
    print(f"::notice title=us-litigation::질의 정상 {ok}/{len(doc['checks'])} · 출입처 당사자 사건 {len(doc['cases'])}건(우선 {shown}, "
          f"신규 {sum(1 for x in doc['cases'] if x['isNew'])}, 한 줄 설명 {sum(1 for x in doc['cases'] if x.get('summary'))}) · "
          f"판결 {len(doc['opinions'])}건(신규 {sum(1 for x in doc['opinions'] if x['isNew'])}, 요지 {sum(1 for x in doc['opinions'] if x.get('holding'))}) · "
          f"ITC 337조 출입처 이름 {len(doc['itc'])}건 · "
          f"파산 사건 문서 속 출입처 {len(doc['bankruptcy'])}건(신규 {sum(1 for x in doc['bankruptcy'] if x['isNew'])}, "
          f"A {sum(1 for x in doc['bankruptcy'] if x.get('tier') == 'A')}, 기준선 {sum(1 for x in doc['bankruptcy'] if x.get('baseline'))}) · "
          f"출자 법인 파산 {len(doc['investeeBankruptcy'])}건(신규 {sum(1 for x in doc['investeeBankruptcy'] if x['isNew'])}) · "
          f"파산 법원 결과 중 뺀 것 {sum(doc['bankruptcyDropped'].values())}건 · 당사자 규칙이 바뀌어 뺀 지난 사건 {doc.get('casesRuleDropped', 0)}건 · "
          f"기준선(뒤늦게 처음 읽음) {sum(1 for x in doc['cases'] if x.get('baseline'))}건"
          f" · 하이라이트 대목 있는 결과 {sum(c.get('marked', 0) for c in doc['checks'])}건 · 파산 법원 결과 {sum(c.get('bankruptcyRows', 0) for c in doc['checks'])}건"
          f" · 질의 창 시작 {min((c['since'] for c in doc['checks'] if c.get('since') and c['source'].startswith('CourtListener ')), default='?')}"
          f"({', '.join(f'{k} {v}' for k, v in sorted(doc['bankruptcyDropped'].items())) or '없음'})"
          f" · 느린 응답에 한 번 더 한 호출 {doc.get('slowRetries', 0)}번"
          f"{' · 오류 ' + ', '.join(errors) if errors else ''}")
    if not token:
        print("::warning title=us-litigation-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if ok == 0:
        sys.exit("모든 질의 실패 — 이전 결과 유지(0건 아님)")
    status = private_store.put("us-litigation", doc, token)
    print(f"::notice title=us-litigation-push::기자 전용 저장소 전송 HTTP {status}")
    if status == 404:
        print(f"::warning title=us-litigation-token::토큰 거부 또는 배포 전 — {private_store.token_shape(private_store.normalize_token(token))}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
