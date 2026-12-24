"""단독 후보 자동 심사: 레이더 단서·수치 변화의 기보도 여부를 네이버·빙으로 대조한다(구글 뉴스는 12-18부터 끔 — robots.txt).

결과는 공개 저장소에 쓰지 않는다. 기자 전용 커넥터 저장소(Cloudflare Durable Object)로만 보낸다.
로그(공개)에는 건수만 남긴다.

판정(후보별)
- 같은 수치 선행: 기업·사건 낱말·수치 단위·기간이 함께 일치한 기사다(동일 사건 최종 확인 필요).
- 관련 보도 있음: 회사명과 핵심 낱말이 함께 나온 기사가 있다(같은 사건인지는 열어 봐야 한다).
  사업보고서 수치 단서·수치 변화는 사업 낱말이 기사 제목에 있거나 수치가 기사에 있어야 한다(본문에만 낱말은 약한 근거).
- 미보도 후보: 네이버와 웹 색인(빙 또는 구글)이 모두 정상 응답했고 관련 기사가 없다.
  검색 범위 안에서 못 찾았다는 뜻이지 미보도 증거나 단독 판정이 아니다.
- 미확인: 채널 조회 실패·미설정. 0건이 아니다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote, parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from title_numbers import same_numbers  # noqa: E402  (역추적과 같은 숫자 규칙)

KST = dt.timezone(dt.timedelta(hours=9))
WORKER = "https://seoul-reporting-radar.shhong9173.workers.dev"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SCHEMA = "scoop_screen/v1"
MAX_CANDIDATES = 45
WINDOW_DAYS = 365

# Display/common names → aliases used in articles.
ALIASES = {
    "현대차": ["현대차", "현대자동차"], "기아": ["기아"], "현대모비스": ["현대모비스"], "현대위아": ["현대위아"],
    "한전": ["한전", "한국전력", "한국전력공사"],  # 한전 입찰 항목의 보도 대조(digest kepcoHint)
    "HL만도": ["HL만도", "만도"], "KG모빌리티": ["KG모빌리티", "KGM"], "한국타이어": ["한국타이어", "한국타이어앤테크놀로지"],
    "넥센타이어": ["넥센타이어"], "금호타이어": ["금호타이어"], "포스코홀딩스": ["포스코홀딩스"], "포스코": ["포스코"],
    "현대제철": ["현대제철"], "KG스틸": ["KG스틸"], "세아홀딩스": ["세아홀딩스"], "세아제강": ["세아제강"],
    "동국제강": ["동국제강"], "동국씨엠": ["동국씨엠"], "고려아연": ["고려아연"], "영풍": ["영풍"],
    "HD현대일렉트릭": ["HD현대일렉트릭", "현대일렉트릭"], "LS일렉트릭": ["LS일렉트릭", "LS ELECTRIC", "엘에스일렉트릭"],
    "대한전선": ["대한전선"], "LS전선": ["LS전선"], "LS지주": ["LS지주", "(주)LS", "㈜LS", "LS"], "LS MnM": ["LS MnM", "LS엠앤엠"],
    "두산에너빌리티": ["두산에너빌리티"], "GS": ["(주)GS", "㈜GS", "GS"], "GS칼텍스": ["GS칼텍스"],
    # 태양광 부문(한화큐셀) 기사는 '한화큐셀'로 쓴다(10-31 퍼스트솔라 특허 건)
    "한화솔루션": ["한화솔루션", "한화큐셀"], "OCI": ["OCI"], "OCI홀딩스": ["OCI홀딩스"], "태광": ["태광"],
    "동성케미칼": ["동성케미칼", "동성케미컬"], "DL케미칼": ["DL케미칼"], "솔루스첨단소재": ["솔루스첨단소재"], "효성중공업": ["효성중공업"], "일진전기": ["일진전기"],
    # 11-01 기자 명시: 석유화학 3·정유 3
    "LG화학": ["LG화학"], "롯데케미칼": ["롯데케미칼"], "금호석유화학": ["금호석유화학", "금호석화"],
    "S-OIL": ["S-OIL", "에쓰오일", "S-Oil"], "SK이노베이션": ["SK이노베이션"], "HD현대오일뱅크": ["HD현대오일뱅크", "현대오일뱅크"],
    # 12-07: 수입차 법인은 기사 제목에 브랜드로 쓴다(「벤츠 E클래스 타이어 무상수리」) — 알림 화면에서 '메르세데스-벤츠 코리아 E'로 찾고
    # 제목에 법인 이름이 없어 기사 없음으로 보였다
    "메르세데스-벤츠 코리아": ["메르세데스-벤츠 코리아", "메르세데스벤츠코리아", "벤츠코리아", "메르세데스-벤츠", "메르세데스벤츠", "벤츠"],
    "메르세데스벤츠코리아": ["메르세데스벤츠코리아", "메르세데스-벤츠 코리아", "벤츠코리아", "메르세데스-벤츠", "메르세데스벤츠", "벤츠"],
    "BMW코리아": ["BMW코리아", "BMW"], "폭스바겐코리아": ["폭스바겐코리아", "폭스바겐"], "아우디코리아": ["아우디코리아", "아우디"],
    "혼다코리아": ["혼다코리아", "혼다"], "한국GM": ["한국GM", "한국지엠", "GM 한국사업장"], "르노코리아": ["르노코리아"],
}
# 질의에 쓰는 이름(기사 제목에 실제로 쓰는 이름) — 법인 이름과 다를 때만
PRESS_NAME = {"메르세데스-벤츠 코리아": "벤츠", "메르세데스벤츠코리아": "벤츠", "BMW코리아": "BMW", "폭스바겐코리아": "폭스바겐",
              "아우디코리아": "아우디", "혼다코리아": "혼다"}
LEGAL = {"현대자동차": "현대차", "엘에스일렉트릭": "LS일렉트릭", "한국타이어앤테크놀로지": "한국타이어", "LS": "LS지주"}
BOILER = re.compile(
    r"정기·주요공시|주요사항보고서|공정공시|안내공시|자율공시|자회사의\s*주요경영사항|종속회사의\s*주요경영사항|"
    # 11-27: 「한화솔루션, [첨부추가]주요사항보고서(회사합병결정)…」을 '한화솔루션 첨부추가'로 찾아 미보도 후보였다 — 공시 꼬리표다
    r"기재정정|첨부정정|첨부추가|발행조건확정|연결재무제표기준|공식|동일기간|단위|숫자|공시상|원문|보고서|결정|체결|변경|관련|"
    r"사업의\s*내용|분기|반기|누적|전년|대비|기준|현황|정보|제출|기업|계획|PBR\s*개선|주요|단일판매ㆍ공급계약|"
    r"단일판매·공급계약|특수관계인(?:에대한|으로부터)?|대량보유\(5%\)|임원[·ㆍ]\s*주요주주|"
    # 레이더가 붙인 안내 문구(10-31 운영: '두산에너빌리티 항목 대조'·'현대모비스 분할 항목'으로 검색)
    r"항목\s*대조\s*필요|"
    # 해외 단서 꼬리표(11-01 운영: 미국 관보 열연 상계관세 단서를 '포스코 문서'·'포스코 문서 명시적'으로 찾아 '미보도 후보' A)
    r"명시적\s*법인명\s*언급|법인명\s*언급|명시적|단서")
# 영어 원문 제목의 사건·품목 낱말 → 국내 기사 낱말. 영어 낱말은 국내 제목에 안 나오니 버리기 전에 바꿔 둔다(무역구제 먼저, 품목, 단계).
EN_EVENTS = [(re.compile(rx, re.I), ko) for rx, ko in (
    (r"countervailing", "상계관세"), (r"anti-?dumping", "반덤핑"), (r"safeguard", "세이프가드"), (r"circumvention", "우회수출"),
    (r"hot-rolled", "열연"), (r"cold-rolled", "냉연"), (r"corrosion-resistant", "도금강판"), (r"oil country tubular", "유정용강관"),
    (r"power transformers?", "변압기"), (r"rebar|reinforcing bar", "철근"), (r"cut-to-length plate", "후판"), (r"stainless", "스테인리스"),
    (r"welded (?:line )?pipe|line pipe|pipe and tube", "강관"), (r"rubber", "합성고무"), (r"polyethylene terephthalate|\bPET resin", "PET"),
    (r"administrative review", "연례재심"), (r"sunset review|five-year review|expedited sunset", "일몰재심"))]
EN_REMEDY = {"상계관세", "반덤핑", "세이프가드", "우회수출"}
EN_PRODUCTS = {ko for _, ko in EN_EVENTS} - EN_REMEDY - {"연례재심", "일몰재심"}
STOP = {"공급계약", "공시", "회사", "국내", "해외", "기타", "합계", "제품", "사업", "부문", "대한", "관한", "통해", "실제", "내용", "내용은",
        "에서", "으로", "그리고", "보고", "건", "등", "및", "의", "수", "약", "총", "이를", "위한", "통한", "있는", "하는",
        "따른", "대해", "관련된", "포함", "이상", "이하", "경우", "방법", "장치", "시스템",
        "일반", "약식"}   # 12-18: 대량보유 보고 종류 꼬리표('(일반)'·'(약식)') — 낱말 하나로는 기사 제목에 안 나온다
# Procedural or always-covered filings are not scoop candidates (first real run, 10/26: 특수관계인 거래·
# 공정거래 자율준수·밸류업 계획·대표 변경이 '미보도 후보'로 올라왔다).
NHTSA_COMPLAINT = re.compile(r"·\s*\d{8}\s*$")
ADMIN = re.compile(r"특수관계인|공정거래자율준수|기업설명회|IR\)?개최|주주총회|최대주주등소유주식|자기주식취득결과|"
                   r"증권발행실적|소액공모실적|투자설명서|기업지배구조보고서|감사보고서|결산실적공시예고|조회공시|풍문|매매거래정지|"
                   r"발행조건확정|증권신고서|영업\(잠정\)실적|잠정\)?실적|기업가치제고|대표이사|대표집행임원|사외이사|"
                   # 신주인수권 행사·가액 조정은 형식 공시지만 신주인수권부사채(BW) 발행 결정은 자금 조달 기사다
                   r"주식소각|자기주식처분|자기주식취득|배당|정관변경|명의개서|전환가액|신주인수권(?!부사채)|"
                   # 10-30 radar_today A에 매일 올라온 형식 공시: 공정거래법 계열사 상품·용역거래 이사회 의결, 주총 의결권 권유,
                   # 실적 발표와 함께 나오는 실적 전망 공정공시(정정 포함), 기업집단 현황
                   r"동일인등출자계열회사|상품ㆍ?용역거래|의결권대리행사권유|영업실적등에대한전망|기업집단현황|"
                   # 금융 계열사와의 약관 거래 상대방 공시(공정거래법 정기 형식, 10-29 현대차·현대모비스)
                   r"약관에의한금융거래|"
                   # 임원·주요주주 소유상황 보고 원본(사람·증감은 지분공시 단서가 따로 붙인다 — 10-26 효성중공업 형식명만)
                   r"특정증권등소유상황보고서")
# Disclosure vocabulary → words news headlines actually use (queries use the first, matching accepts all).
NEWS_TERMS = {
    "중대재해발생": ["중대재해", "사망", "사고"], "중대재해": ["중대재해", "사망", "사고"],
    # 11-02 운영: 영풍 [기재정정]생산중단(석포 조업정지)이 '미보도 후보'였지만 같은 날 [단독] '영풍, 조업정지 10일 취소소송 1심 승소'(조선비즈)
    "영업양도": ["영업양도", "양도", "매각"], "생산중단": ["생산 중단", "가동 중단", "생산중단", "조업정지", "조업 정지", "가동중단"],
    "회사분할": ["분할"], "회사합병": ["합병"], "타법인주식및출자증권취득": ["지분 인수", "인수", "취득"],
    "타법인주식및출자증권처분": ["지분 매각", "매각", "처분"],
    "유형자산취득": ["투자", "취득", "증설"], "유형자산처분": ["매각", "처분"], "신규시설투자": ["투자", "증설"],
    "단일판매ㆍ공급계약체결": ["수주", "공급계약"], "공급계약": ["수주", "공급계약"],
    # 10-31 운영: 'LS전선 교환사채권발행'·'HD현대일렉트릭 타인에대한채무보증'으로 찾아 미보도 후보 — 기사는 '교환사채'·'채무보증'
    # (LS전선 5,000억 교환사채는 9월에 여러 매체가 보도). 영문 약어(EB·CB·BW)는 다른 낱말(EBITDA 등)에 섞여 대조 낱말로 쓰지 않는다.
    "교환사채권발행": ["교환사채", "교환사채권"], "전환사채권발행": ["전환사채", "전환사채권"],
    "신주인수권부사채권발행": ["신주인수권부사채"], "타인에대한채무보증": ["채무보증", "지급보증"],
    "타인에대한담보제공": ["담보 제공", "담보제공"],
    # 12-12 운영: 여수 석화 재편(여천NCC 통합) 공시가 단서 심사에서 '미보도 후보' — 알림 검토는 '이미 기사 있어 안 보냄'.
    # 한화솔루션 「영업양수결정」·DL케미칼 「비유동자산처분결정」·「타인을위한채무보증결정」은 위 낱말 묶음에 없어 공시 말 그대로 찾았다
    # (기사 제목은 「한화솔루션, 여천NCC에 2725억 투입…석화 통합 속도」처럼 인수·통합·출자로 쓴다)
    "영업양수": ["인수", "영업양수", "양수", "통합", "재편", "출자"], "비유동자산처분": ["매각", "처분", "양도", "현물출자", "출자"],
    "타인을위한채무보증": ["채무보증", "지급보증"], "타인을위한담보제공": ["담보 제공", "담보제공"],
    "특정증권등거래": ["거래계획", "지분 매수", "지분 매도", "지분 매입", "매도 계획", "매수 계획", "처분 계획", "취득 계획"],
    # 12-18: DART 목록 단서 「두산에너빌리티 · 주식등의대량보유상황보고서(일반)」를 "두산에너빌리티 주식등의대량보유상황 일반"으로 찾았다 —
    # 보고 이름은 기사 제목에 안 나온다. 같은 공시는 지분공시 단서(보고자 이름)로도 따로 심사한다
    "주식등의대량보유상황": ["지분", "지분율", "대량보유", "5% 이상"],
    "특정증권등소유상황": ["지분", "주식", "매수", "매도", "매입"],
}
# 형식 공시명만 있는 제목(공정공시·자율공시·투자판단 주요경영사항·장래사업 계획): 제목 낱말로는 기사를 찾을 수 없다.
# 원문의 공시제목·장래계획 사항·제목 칸을 읽어 질의를 만든다(10-31 운영: 'OCI홀딩스 수시공시의무'로 찾아 미보도 후보 —
# 원문은 2024년 자기주식 취득·소각 계획의 이행 완료 정정, '현대차 장래사업'은 2026년 가이던스 하향 정정).
BODY_TITLE_FORMS = re.compile(r"수시공시의무\s*관련\s*사항|장래사업\s*[ㆍ·]?\s*경영\s*계획|기타\s*경영\s*사항|"
                              r"투자판단\s*관련\s*주요\s*경영\s*사항")
BODY_TITLE_KEYS = ("공시제목", "장래계획사항", "제목", "체결계약명")
# 단일판매ㆍ공급계약 공시는 제목 낱말이 모두 상투어라 낱말이 비어 심사에서 빠졌다(10-31: 대한전선 10-27·두산에너빌리티
# 10-26 공급계약이 단독 후보 심사·오늘의 레이더 어디에도 없었다). 원문 체결계약명으로 질의한다.
CONTRACT_FORM = re.compile(r"단일판매\s*[ㆍ·]?\s*공급계약")
# 12-12 운영: 레이더(scoop_scout)가 공급계약 공시에 붙인 기사 틀 「S-OIL, 신규 계약 28.46조원…고객사·물량은」을 그대로 낱말로 써서
# 'S-OIL 신규 계약'으로 찾았다 — 낱말이 틀 말(신규·계약·고객사·물량)뿐이라 요약에 '신규'·'계약'이 있는 다른 기사(온산공장 자가발전·
# 삼성 기사)가 근거로 붙어 '관련 보도 있음'이었다. 원문(20261211800354) 체결계약명은 '정유제품 공급계약'. DART 원문이 있으면 공급계약
# 공시로 읽어 체결계약명으로 찾는다(못 읽으면 다른 형식명 후보처럼 심사하지 않는다 — 틀 말 질의의 결과는 근거가 아니다)
SCOUT_CONTRACT = re.compile(r"…\s*고객사·물량(?:·기간)?은\s*$")
PATENT_SOURCES = re.compile(r"KIPRIS|특허", re.I)
PARTICLE = re.compile(r"(으로|에서|에게|까지|부터|의|을|를)$")  # only unambiguous endings (양도·원가·회로 stay intact)
ACRONYM = re.compile(r"[A-Z][A-Z0-9&]{1,5}")
# 대문자 영어 계약명의 보통 낱말은 약어가 아니다(11-22 운영: 대한전선 'SUPPLY AND INSTALLATION OF 400kV POWER CABLES …(NDC460)'을
# '대한전선 SUPPLY', '대한전선 SUPPLY AND'로 찾았다 — 근거 낱말도 'SUPPLY, AND, OF'). ACRONYM(2~6자 대문자)에 걸리는 보통 낱말만 적는다.
EN_CAPS_STOP = {"AND", "OF", "THE", "FOR", "TO", "IN", "ON", "AT", "BY", "OR", "AN", "WITH", "FROM", "SUPPLY", "POWER", "CABLE", "CABLES",
                "WORK", "WORKS", "PHASE", "PLANT", "LINE", "LINES", "NEW", "TERM", "PARTS", "DESIGN", "SITE", "UNIT", "UNITS"}


def now_kst():
    return dt.datetime.now(KST)


def canon(name):
    name = str(name or "").strip()
    return LEGAL.get(name, name)


def aliases(company):
    return ALIASES.get(company, [company])


# ---------- numbers ----------

def num_forms(value, unit=""):
    """Ways an article might print the same number (exact-ish; no rounding to round thousands)."""
    try:
        n = float(str(value).replace(",", ""))
    except ValueError:
        return set()
    forms = set()
    if n != int(n):
        forms.add(f"{n:g}")
        return forms
    n = int(abs(n))
    if n < 100:
        return forms  # too common to be evidence
    if unit in ("백만원", "백만 원"):
        eok = n / 100  # 억원
        for v in {int(eok), int(round(eok))}:
            if v >= 10000:
                jo, rest = divmod(v, 10000)
                forms |= {f"{jo}조{rest}억", f"{jo}조 {rest}억", f"{jo}조{rest:,}억", f"{jo}조 {rest:,}억"} if rest else {f"{jo}조"}
                forms.add(f"{v / 10000:.1f}조")
            elif v >= 1:
                forms |= {f"{v}억", f"{v:,}억"}
        return {f for f in forms if f}
    forms |= {f"{n:,}", str(n)}
    if n >= 10000:
        man, rest = divmod(n, 10000)
        forms |= {f"{man}만{rest}", f"{man}만 {rest}"} if rest else {f"{man}만"}
        if rest and rest % 1000 == 0:
            forms.add(f"{man}만{rest // 1000}천")
    return forms


def ratio_forms(prior, current):
    try:
        a, b = float(prior), float(current)
    except (TypeError, ValueError):
        return set()
    if a <= 0 or b <= 0:
        return set()
    pct = (b - a) / a * 100
    forms = {f"{abs(pct):.1f}%"}
    if b / a >= 1.5:
        forms |= {f"{b / a:.1f}배"}
        if 1.95 <= b / a <= 2.05:
            forms |= {"두 배", "2배"}
    return forms


# ---------- candidates ----------

def terms_from_all(text, company):
    return terms_from(text, company, cap=None)


def terms_from(text, company, cap=4):
    t = html.unescape(str(text or ""))
    # 긴 이름부터 지운다: '한국타이어'를 먼저 지우면 '한국타이어앤테크놀로지'에서 '앤테크놀로지'가 낱말로 남는다
    for a in sorted(set(aliases(company) + [company] + list(LEGAL)), key=len, reverse=True):
        t = t.replace(a, " ")
    # 12-20: 다른 회사 이름에 붙은 법인 표시('여천NCC㈜')가 그대로 보도 검색어가 됐다 — 기사 제목엔 거의 안 붙는다
    t = re.sub(r"㈜|\(주\)|주식회사", " ", t)
    t = BOILER.sub(" ", t)
    en = [ko for rx, ko in EN_EVENTS if rx.search(t)]
    if set(en) & EN_REMEDY:   # 품목만('Hot-Rolled Steel From Korea')으로는 '포스코 열연' 같은 넓은 검색이 된다 — 무역구제 낱말이 있을 때만
        t = " ".join(en) + " " + t
    t = re.sub(r"[\[\](){}<>·ㆍ—\-–/,:;|~→+%=\"'“”‘’…]", " ", t)
    words = []
    for w in t.split():
        w = w.strip(".")
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9&.]*", w) and (not ACRONYM.fullmatch(w) or w in EN_CAPS_STOP):
            continue  # English prose words never match Korean headlines; acronyms (HMTR, HVDC, ESS) do
        if re.search(r"[가-힣]", w) and len(w) >= 3:
            w = PARTICLE.sub("", w)
        if len(w) < 2 or w in STOP or re.fullmatch(r"[\d.,]+[a-zA-Z가-힣]{0,2}", w) or re.fullmatch(r"\d{4}", w):
            continue
        if w not in words:
            words.append(w)
    # Korean words first: Korean headlines rarely use plant codes (HMTR) or acronyms alone.
    words.sort(key=lambda w: 0 if re.search(r"[가-힣]", w) else 1)
    return words[:cap] if cap else words


def news_terms(terms):
    """Replace disclosure jargon with headline words; keep alternatives for matching."""
    out, alts = [], {}
    for t in terms:
        key = next((k for k in NEWS_TERMS if k in t), None)
        if key:
            words = NEWS_TERMS[key]
            out.append(words[0])
            alts[words[0]] = words
        else:
            out.append(t)
    return list(dict.fromkeys(out)), alts


# 12-12 운영: 특허 제목의 일반 낱말('차량 제어 시스템 및 이를 이용하는 차량 제어 방법' → "기아 차량", '차량 도어용 힌지 모듈' →
# "기아 차량 도어용")로 찾아 PBV 기술 공개·대통령 표창 기사가 '관련 보도 있음' 근거가 됐다. 특허 공통 낱말은 빼고 '…용'은 떼어
# 기술 낱말(음극재·힌지·복사 냉각)로 찾고, 그 낱말이 기사에 있어야 근거로 친다. 기술 낱말이 없는 특허는 낱말 없는 단서처럼 심사하지 않는다.
PATENT_GENERIC = {"차량", "자동차", "장치", "방법", "시스템", "모듈", "제어", "제어방법", "제조방법", "이용", "이용하는", "포함", "포함하는",
                  "이를", "이의", "위한", "구비", "구비한", "구조", "기술", "어셈블리", "유닛", "부재", "부품", "모빌리티", "차량용",
                  "그의", "그를", "갖는", "가지는", "따른", "기반", "기반한", "적용", "적용한", "사용", "사용하는", "제공", "제공하는",
                  "운용", "작동", "동작", "관리", "판단", "결정", "생성", "처리", "수행", "프로그램", "기록매체", "매체", "서버", "단말",
                  # 12-20 심사: 세 글자 꾸밈말은 '…한' 떼기(네 글자 이상만)에 안 걸려 질의에 남았다 — '인공지능을 이용한 가상 엔진음…'이
                  # "현대모비스 인공지능 이용한"으로 찾아 둘째 질의를 버렸다(기술 낱말 '가상'·'엔진음'은 뒤로 밀림)
                  "이용한", "사용한", "포함한", "구비된", "적용된", "장착된", "설치된", "연결된", "갖춘", "가진", "의한", "통한",
                  # 12-24 심사: '황-함유 고분자의 재가공 방법'이 "기아 함유", "기아 함유 고분자"로 찾았다 — '함유'는 '포함'처럼 꾸밈말
                  "함유", "함유한", "함유된", "함유하는"}


def patent_terms(text, company):
    t = re.sub(r"\b및\b", " ", str(text or ""))
    out, head, after_use = [], [], False
    for w in terms_from_all(t, company):
        use = len(w) >= 3 and w.endswith("용") and bool(re.search(r"[가-힣]", w))
        w = w[:-1] if use else w
        w = re.sub(r"(?:하는|되는|된|한)$", "", w) if len(w) >= 4 else w
        if len(w) < 2 or w in PATENT_GENERIC or w in out:
            after_use = after_use or use
            continue
        (head if after_use and not head else out).append(w)
        after_use = use
    # '…용 X'의 X가 발명 자체다(이차전지용 음극재 → 음극재) — 질의 앞·필수 낱말로
    return (head + out)[:4]


SPACED_CELL = re.compile(r"(?<![가-힣])(?:[가-힣] )+[가-힣](?![가-힣])")


def from_clue(x):
    companies = [canon(c) for c in x.get("companies") or [] if c]
    if not companies:
        # 단서 목록이 회사 칸을 비운 DART 공시('그 외' 팀): 제목 앞 회사 이름이 심사 대상 회사면 그 회사로 본다
        # (10-31: 효성중공업 10-27·일진전기 10-02 공급계약이 회사 칸이 비어 빠졌다)
        # 사건 공시만(DART). 사업보고서 수치 단서(DART_METRIC)는 그 팀 선정 그대로 둔다.
        lead = canon(str(x.get("title") or "").split(" · ")[0].strip())
        if x.get("source") == "DART" and "dart.fss.or.kr" in str(x.get("url") or "") and lead in ALIASES:
            companies = [lead]
    if not companies:
        return None
    if ADMIN.search(str(x.get("title") or "")):
        return None
    # 12-19: 미국 NHTSA 소비자 불만 한 건(ODI 번호 8자리 — 'Hyundai IONIQ 5 · 11730691')은 심사하지 않는다. 내용 요약 없이 번호뿐인 개인 신고라
    # "현대차 IONIQ"로 찾아 늘 '미보도 후보' 1순위권에 올랐다(12-18 20:33 심사 4번째). 불만은 결함 확인이 아니고, 리콜은 따로 심사한다(US_RECALL_TITLE)
    if x.get("source") == "NHTSA" and NHTSA_COMPLAINT.search(str(x.get("title") or "")):
        return None
    company = companies[0]
    title = str(x.get("title") or "")
    recall = recall_candidate(x, company, title)
    if recall:
        return recall
    dart = bool(re.search(r"rcpNo=\d{14}", str(x.get("url") or "")))
    holder = governance_holder(x, company, title)
    if holder:
        return holder
    if BODY_TITLE_FORMS.search(title) and dart:
        return body_pending(x, company, title)
    if SCOUT_CONTRACT.search(title) and dart:
        return {**body_pending(x, company, title), "report": "단일판매ㆍ공급계약체결"}
    nums, unit = set(), ""
    # 사업보고서 수치 단서(DART_METRIC)는 숫자가 제목이 아니라 설명(note)에 있다 — 'SK이노베이션 · 해외판매'만으로 찾아 숫자 대조를 못 했다
    # (11-22: SK온 3분기 누적 해외판매 5,643,930→5,090,699백만원이 제목에 없어 '같은 수치 선행' 판정이 불가능). 설명의 첫 숫자 쌍을 제목에 붙인다.
    if x.get("source") == "DART_METRIC":
        # 사업보고서 표 칸의 글자 띄우기('운 송/서비스')는 붙인다 — '운'·'송'이 한 글자라 질의에서 빠지고 '서비스'만 남아
        # "금호석유화학 서비스"로 찾았다(12-18 미보도 후보). official_event_triage.unspace_cell처럼 앞뒤가 한글이 아닌 한 글자 띄우기만
        title = SPACED_CELL.sub(lambda m: m.group(0).replace(" ", ""), title)
    if x.get("source") == "DART_METRIC" and "숫자" not in title:
        pair = re.search(r"수치\s*(-?[\d,]+)\s*→\s*(-?[\d,]+)\s*\(([^)]*)\)", str(x.get("note") or ""))
        if pair:
            fmt = lambda v: f"{int(v.replace(',', '')):,}"
            title = f"{title} 숫자 {fmt(pair.group(1))} → {fmt(pair.group(2))} ({pair.group(3).strip()})"
    # 12-24: 소수 값('금 9.29 → 7.34 (톤)')도 읽는다 — 못 읽으면 제목 전체가 낱말 재료가 되어 숫자 뒤 표 이름으로
    # "고려아연 생산실적 지배회사"를 찾았고(12-24 08:36 미보도 후보), 수치 대조도 못 했다
    m = re.search(r"숫자\s*(-?[\d,]+(?:\.\d+)?)\s*→\s*(-?[\d,]+(?:\.\d+)?)\s*\(([^)]*)\)", title)
    if m:
        unit = m.group(3).strip()
        nums |= num_forms(m.group(1), unit) | num_forms(m.group(2), unit)
        ratios = ratio_forms(m.group(1).replace(",", ""), m.group(2).replace(",", ""))
        body = title[:m.start()]
    else:
        body, ratios = title, set()
    patent = bool(PATENT_SOURCES.search(str(x.get("source") or "")))
    terms, alts = news_terms(patent_terms(body, company) if patent else terms_from(body, company))
    # 12-20: 사업보고서 표 칸이 '…/인도공장'이면 그 공장이 단서의 주인공이다. 앞 칸(구분 '완성차')으로 "기아 완성차"를 찾아
    # 기아 인도공장 생산능력 273,000→324,000대가 미보도 후보로 남았다(11-13 「기아, 인도에 20억달러 추가 투자… 제2공장 신설」).
    # 지명과 '공장'으로 찾고, '공장'이 없는 기사('기아 EV 고객 인도')는 근거로 치지 않는다
    # 표 칸이 한 글자('금')라 낱말이 하나도 안 남으면 숫자 뒤 표 이름('생산실적 표')만 쓴다 — 괄호 안 보고 주체('지배회사')는 기사에 안 나온다
    if not terms and m and x.get("source") == "DART_METRIC":
        table = re.search(r"·\s*([가-힣]{2,8})\s*표", title[m.end():])
        terms, alts = ([table.group(1)], {}) if table else (terms, alts)
    plant = re.search(r"(?<![가-힣])([가-힣]{2,6})공장(?![가-힣])", body) if x.get("source") == "DART_METRIC" else None
    plant_must = []
    if plant and canon(plant.group(1)) != company:
        terms, alts, plant_must = [plant.group(1), "공장"], {}, ["공장"]
    if not terms and dart and CONTRACT_FORM.search(title):
        return body_pending(x, company, title)
    # 12-18: 화제성 특허(radar_tool_views.patent_buzz — 로봇·화재·페로브스카이트·원전 등, 무더기 공개, 회사 첫 기술)는 날짜 순 최근 공개보다
    # 앞에 두고(후보 상한 45에 밀리지 않게), 왜 골랐는지를 제목 뒤에 붙인다(레이더 B 줄에 보이게 — 보도 대조 낱말은 위에서 이미 뽑았다)
    buzz = x.get("buzz") if patent and isinstance(x.get("buzz"), dict) else None
    if buzz:
        why = str(buzz.get("topic") or "")
        if (buzz.get("sameDay") or 0) >= 4:
            why += f" · 같은 날 같은 기술 {buzz['sameDay']}건"
        title = f"{title} 〔화제성: {why}〕"
    return {"id": f"clue:{x.get('id')}", "kind": "특허" if patent else "단서", "team": x.get("team"), "company": company,
            "title": title, "url": x.get("url"), "published": x.get("published"), "source": x.get("source"),
            "tier": x.get("tier"), "terms": terms, "alts": alts, "unit": unit, "numbers": sorted(nums), "ratios": sorted(ratios),
            **({"must": terms[:1]} if patent and terms else {"must": plant_must} if plant_must else {}),
            "note": "특허 공개는 그 자체로 단독이 아니다 — 사업화·생산·수주 연결 확인 필요" if patent else None,
            # 화제성 특허는 공개일 이후 기사만 대조한다 — 공개 전 기사는 이 공개를 다룰 수 없다(365일 창이면 그 회사 로봇·태양전지 기사가
            # 늘 '관련 보도 있음'으로 붙는다)
            **({"buzz": buzz, "since": x.get("published")} if buzz and x.get("published") else {"buzz": buzz} if buzz else {}),
            "strength": (1.5 if buzz else 0.5) if patent else (3 if x.get("tier") == "취재 단서·단독 미확정" else 1)}


# 지분공시 단서('영풍 · 대량보유(5%) · 영풍개발 +0.13%p'): 제목 낱말로 찾으면 회사 이름을 지운 뒤 '개발'만 남아 "영풍 개발"로 찾았다
# (12-12 운영 — 같은 날 「영풍개발 등, 영풍 지분 56.42%로 확대」가 있었는데 다른 '개발' 기사가 근거로 붙음). '현대모비스 · 대량보유(5%) · 기아'도
# "현대모비스 기아"로 찾아 두 회사가 함께 나온 아무 기사나 붙었다. 보고자 이름과 '지분'(주식·보유·매수…)으로 찾는다.
GOV_TITLE = re.compile(r"^[^·]+·\s*(?P<kind>대량보유\(5%\)|임원·주요주주)\s*·\s*(?P<who>[^·]+?)\s*$")
GOV_STAKE = ["지분", "주식", "보유", "매수", "매도", "매입", "처분", "증여", "지분율"]
GOV_SHORT = {"국민연금공단": ["국민연금"]}


def governance_holder(x, company, title):
    if x.get("source") != "DART 지분공시":
        return None
    m = GOV_TITLE.match(title)
    if not m:
        return None
    # 12-18: 증감이 0이면 단서 제목 끝이 '비율 그대로'(radar_tool_views, 12-12) — 이것까지 떼야 보고자 이름만 남는다. 안 떼면
    # '홍길동(사실상지배주주) 비율 그대로'로 찾아 늘 '미보도 후보'가 나왔다(12-18 단독 데스크 금호석유화학·KG스틸 지분공시 A)
    who = re.sub(r"\s*(?:[+-]\d+(?:\.\d+)?%p|비율\s*그대로)$", "", m.group("who"))
    who = re.sub(r"\([^)]*\)$|\s*외\s*\d+\s*(?:인|명)$", "", who).strip()
    who = re.sub(r"^(?:주식회사|\(주\)|㈜)\s*|\s*(?:주식회사|\(주\)|㈜)$", "", who).strip()
    if len(who) < 2 or canon(who) == company:
        return None
    names = list(dict.fromkeys([who] + GOV_SHORT.get(who, [])))
    return {"id": f"clue:{x.get('id')}", "kind": "단서", "team": x.get("team"), "company": company, "title": title, "url": x.get("url"),
            "published": x.get("published"), "source": x.get("source"), "tier": x.get("tier"), "terms": [who, "지분"],
            "alts": {who: names, "지분": GOV_STAKE}, "strict": True, "generic": [who], "must": [who],
            **({"since": str(x["published"])[:10]} if article_day(x.get("published")) else {}),
            "unit": "", "numbers": [], "ratios": [], "note": None,
            "strength": 3 if x.get("tier") == "취재 단서·단독 미확정" else 1}


# 국내 리콜 공지(자동차리콜센터): 차종으로 찾고, 제목에 회사·'리콜'(또는 결함 부품), 제목·요약에 차종이 있어야 같은 리콜 기사로 센다.
# 10-31 운영: '기아, 10월 30일 리콜 공지 1건'(쏘렌토 저압연료라인, 중대리콜·화재위험)을 '기아 리콜'로 찾아 ICCU 리콜 재발 기사
# (10-27·28)가 근거로 붙었다. 차종은 수집이 검색한 이름(목록 주소의 searchProductName) — 기사가 쓰는 짧은 이름이다.
RECALL_ROW = re.compile(r"\[[^\]]+\]\s*(?P<model>[^\[\]]+?)\s+[-–]\s+(?P<rest>[^—\[]+)")
RECALL_STOP = {"관련", "리콜", "제작결함", "결함", "중대리콜", "화재위험", "어셈블리"}


# 미국 리콜(NHTSA) 단서: 차종 미국 이름 → 국내 기사가 쓰는 이름(digest.mjs US_MODEL_KO와 같은 표)
US_MODEL_KO = {"elantra": ["아반떼", "엘란트라"], "sonata": ["쏘나타"], "tucson": ["투싼"], "santa fe": ["싼타페"], "santa cruz": ["싼타크루즈"],
               "palisade": ["팰리세이드"], "kona": ["코나"], "venue": ["베뉴"], "ioniq": ["아이오닉"], "nexo": ["넥쏘"], "sorento": ["쏘렌토"],
               "sportage": ["스포티지"], "telluride": ["텔루라이드"], "carnival": ["카니발"], "forte": ["포르테", "K3"], "soul": ["쏘울"],
               "niro": ["니로"], "seltos": ["셀토스"], "trax": ["트랙스"], "trailblazer": ["트레일블레이저"], "envista": ["엔비스타"], "encore": ["앙코르"]}
US_BRANDS = {"HYUNDAI", "KIA", "GENESIS", "AUDI", "VOLKSWAGEN", "VW", "BMW", "MINI", "MERCEDES-BENZ", "MERCEDES", "HONDA", "ACURA",
             "CHEVROLET", "BUICK", "GMC"}
US_RECALL_TITLE = re.compile(r"^미국 리콜 (\d{2}V\d{6}) · (?P<models>.+?) · 국내")


def us_recall_models(models):
    s = f" {str(models or '').lower()} "
    out = [ko for k, v in US_MODEL_KO.items() if re.search(rf"[^a-z0-9]{re.escape(k)}[^a-z0-9]", s) for ko in v]
    if not out:
        w = next((t for t in re.split(r"[\s,·]+", str(models or "")) if re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{1,9}", t, re.I)
                  and t.upper() not in US_BRANDS and not re.fullmatch(r"\d{4}(~\d{4})?", t)), None)
        out = [w.upper()] if w else []
    return list(dict.fromkeys(out))


def recall_candidate(x, company, title):
    url = str(x.get("url") or "")
    us = US_RECALL_TITLE.match(title)
    if us:
        models = us_recall_models(us.group("models"))
        if not models:
            return None
        day = article_day(x.get("published"))
        # 미국 리콜 기사는 차종 국문·미국 이름을 쓴다. 제목에 회사·'리콜', 제목·요약에 차종이 있어야 같은 리콜(us_recalls 보도 대조와 같은 규칙)
        return {"id": f"clue:{x.get('id')}", "kind": "리콜", "team": x.get("team"), "company": company, "title": title,
                "url": url, "published": x.get("published"), "source": x.get("source"), "tier": x.get("tier"),
                "terms": [models[0], "리콜"], "alts": {"리콜": ["리콜", "시정조치"]}, "unit": "", "numbers": [], "ratios": [],
                "strict": True, "generic": [models[0]], "must": models,
                **({"since": (day - dt.timedelta(days=3)).isoformat()} if day else {}),
                "note": "미국 리콜은 국내 판매 차량 해당 여부를 알 수 없다 — 국내 같은 부품·시정조치는 회사·국토부 확인",
                "strength": 1}
    if "car.go.kr" not in url and "리콜센터" not in str(x.get("source") or ""):
        return None
    q = parse_qs(urlparse(url).query).get("searchProductName") or []
    row = RECALL_ROW.search(title)
    model = (q[0].strip() if q else "") or (row.group("model").split()[-1] if row else "")
    if not model or model == company:
        return None
    day = article_day(x.get("published"))
    # 12-20: 브랜드 이름으로 찾은 모음 공지('BMW코리아, 최근 30일간 리콜 공지 2건…', searchProductName=BMW)는 차종이 없다 — 브랜드를
    # 차종 자리에 넣어 "BMW BMW"·"BMW BMW 리콜"로 찾았다(12-20 03:25 심사). 회사·'리콜'로 찾고 제목에 회사·'리콜'이 있어야 근거로 친다
    if model in aliases(company) or model == PRESS_NAME.get(company):
        return {"id": f"clue:{x.get('id')}", "kind": "리콜", "team": x.get("team"), "company": company, "title": title,
                "url": url, "published": x.get("published"), "source": x.get("source"), "tier": x.get("tier"),
                "terms": ["리콜"], "alts": {"리콜": ["리콜", "시정조치", "무상수리"]}, "unit": "", "numbers": [], "ratios": [],
                "strict": True, **({"since": (day - dt.timedelta(days=3)).isoformat()} if day else {}),
                "note": "리콜 공지 자체는 단독이 아니다 — 차종을 못 읽은 모음 공지라 같은 리콜인지는 기사·공지 원문을 열어 볼 것",
                "strength": 1}
    # 결함 부품: 공지 줄의 앞 낱말 중 가장 긴 한글 낱말('저압연료라인 어셈블리 관련' → 저압연료라인, '2열 및 3열 전동시트 제어기' → 전동시트)
    words = re.findall(r"[가-힣]{2,}", re.sub(r"\(.*?\)", " ", row.group("rest")))[:5] if row else []
    words = [w for w in words if w not in RECALL_STOP and w != model]
    part = max(words, key=len) if words else None
    terms = [model, "리콜"] + ([part] if part and len(part) >= 3 else [])
    return {"id": f"clue:{x.get('id')}", "kind": "리콜", "team": x.get("team"), "company": company, "title": title,
            "url": url, "published": x.get("published"), "source": x.get("source"), "tier": x.get("tier"),
            "terms": terms, "alts": {"리콜": ["리콜", "시정조치", "무상수리"]}, "unit": "", "numbers": [], "ratios": [],
            "strict": True, "generic": [model], "must": [model],
            **({"since": (day - dt.timedelta(days=3)).isoformat()} if day else {}),
            "note": "리콜 공지 자체는 단독이 아니다 — 대상 대수·생산기간·국내외 같은 결함 반복 확인 필요",
            "strength": 1}


def body_pending(x, company, title):
    """원문 제목(공시제목·장래계획 사항·제목·체결계약명)을 읽기 전에는 질의 낱말이 없다 — main()이 DART 원문을 읽은 뒤
    apply_body_titles로 채우고, 못 읽으면 심사하지 않는다."""
    return {"id": f"clue:{x.get('id')}", "kind": "단서", "team": x.get("team"), "company": company, "title": title,
            "url": x.get("url"), "published": x.get("published"), "source": x.get("source"), "tier": x.get("tier"),
            "terms": [], "alts": {}, "unit": "", "numbers": [], "ratios": [], "note": None, "bodyTitle": True,
            "strength": 3 if x.get("tier") == "취재 단서·단독 미확정" else 1}


def from_stat(x):
    company = canon(x.get("company"))
    if not company:
        return None
    unit = str(x.get("unit") or "")
    nums = num_forms(x.get("current"), unit) | num_forms(x.get("prior"), unit)
    label = str(x.get("label") or "")
    urls = x.get("sourceUrls") or []
    return {"id": f"stat:{x.get('id')}", "kind": "수치", "team": x.get("team"), "company": company,
            "title": f"{label} · {x.get('period', '')} {x.get('prior')}→{x.get('current')} {unit} ({x.get('changePercent')}%)",
            "url": urls[-1] if urls else None, "published": None, "source": x.get("source"), "tier": "수치 변화",
            "terms": terms_from(label, company), "unit": unit, "period": str(x.get("period") or ""), "numbers": sorted(nums),
            "ratios": sorted(ratio_forms(x.get("prior"), x.get("current"))),
            "strength": min(4, float(x.get("strength") or 0) / 40)}


STALE_DAYS = 45


def filed_on(url):
    m = re.search(r"rcpNo=(\d{4})(\d{2})(\d{2})\d{6}", str(url or ""))
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def age_mark(c, now):
    """Half-year/annual table numbers lose their news hook with time: halve the weight and label the age."""
    day = c.get("published") or filed_on(c.get("url"))
    c["filedOn"] = filed_on(c.get("url"))
    if not day:
        return c
    age = (now.date() - dt.date.fromisoformat(day)).days
    if age > STALE_DAYS:
        c["staleDays"] = age
        c["strength"] = c["strength"] / 2
    return c


def select(clues, stats, *, now, limit=MAX_CANDIDATES):
    recent = (now - dt.timedelta(days=10)).strftime("%Y-%m-%d")
    rows = []
    for x in clues.get("items", []) if isinstance(clues, dict) else []:
        if not isinstance(x, dict) or x.get("routine"):
            continue
        strong = x.get("tier") == "취재 단서·단독 미확정"
        fresh = (x.get("published") or "") >= recent
        if not (strong or fresh):
            continue
        c = from_clue(x)
        if c and (c["terms"] or c.get("bodyTitle")):
            c["strength"] += 1 if fresh else 0
            rows.append(c)
    for x in stats.get("items", []) if isinstance(stats, dict) else []:
        if not isinstance(x, dict) or float(x.get("strength") or 0) < 60:
            continue
        c = from_stat(x)
        if c and c["terms"]:
            rows.append(c)
    rows = [age_mark(c, now) for c in rows]
    seen, out = set(), []
    for c in sorted(rows, key=lambda r: -r["strength"]):
        key = (c["company"], tuple(c["numbers"])) if c["numbers"] else (c["company"], tuple(c["terms"][:2]))
        if c.get("bodyTitle"):
            key = (c["company"], c.get("url") or c["id"])  # 낱말이 아직 없다 — 같은 회사의 다른 공정공시끼리 합치지 않는다
        if is_lawsuit(c):
            key=(c["company"],c.get("url") or c["id"])
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out[:limit]


def body_subject(c):
    """원문에서 읽은 공시 제목(공시제목·장래계획 사항·제목 칸). 못 읽었으면 None."""
    f = c.get("filing") or {}
    if f.get("error"):
        return None
    got = {k: v for k, v in (f.get("facts") or []) if isinstance(k, str)}
    return next((got[k] for k in BODY_TITLE_KEYS if str(got.get(k) or "").strip() not in ("", "-")), None)


CONTRACT_PLACE_SKIP = {"대한민국", "한국", "국내", "해외", "기타", "미정", "전세계", "세계", "글로벌", "국내외"}


def contract_place(c):
    """공급계약 원문 '판매ㆍ공급지역'의 첫 한글 지명(싱가포르·카자흐스탄 등). 국내·대한민국처럼 넓은 말이면 None."""
    f = c.get("filing") or {}
    if f.get("type") != "공급계약" or f.get("error"):
        return None
    got = {k: str(v or "") for k, v in (f.get("facts") or []) if isinstance(k, str)}
    for w in re.findall(r"[가-힣]{2,}", got.get("판매ㆍ공급지역", "")):
        w = re.sub(r"(?:등|외)$", "", w)
        if len(w) >= 2 and w not in CONTRACT_PLACE_SKIP:
            return w
    return None


# 계약금액 변경 공정공시(투자판단관련주요경영사항): 제목 칸이 '단일판매·공급계약 계약금액 변경'뿐이라 낱말이 '계약금액' 하나다
# (11-27 운영: OCI홀딩스·OCI 20261124800539 「전자급 과산화수소 공급」 6181억 증액을 'OCI홀딩스 계약금액'으로만 찾아 미보도 후보).
# 주요내용의 '판매ㆍ공급계약 구분: …' 품목 낱말을 앞에 둔다
CONTRACT_ITEM = re.compile(r"(?:판매\s*[ㆍ·]?\s*공급\s*계약|공급\s*계약|계약)\s*구분\s*[:：]\s*([^\d:：)]{2,40}?)\s*(?:\d\)|$)")


def contract_item_terms(c):
    f = c.get("filing") or {}
    got = {k: str(v or "") for k, v in (f.get("facts") or []) if isinstance(k, str)}
    m = CONTRACT_ITEM.search(got.get("주요내용", ""))
    if not m:
        return []
    words = [w for w in terms_from(re.sub(r"\s*(?:공급|판매)$", "", m.group(1).strip()), c.get("company") or "") if w not in ("공급", "판매")]
    return sorted(words, key=lambda w: -len(w))[:2]


def apply_body_titles(cands):
    """형식 공시명만 있는 후보에 원문 제목 낱말을 넣는다. 원문을 못 읽었거나 낱말이 없으면 심사에서 뺀다(형식명 질의의 0건은
    미보도 증거가 아니다). 원문 제목이 형식 공시(자기주식·배당 등)면 다른 형식 공시처럼 뺀다. (남길 후보, 집계)"""
    kept, count = [], {"read": 0, "procedural": 0, "unread": 0}
    for c in cands:
        if not c.get("bodyTitle"):
            kept.append(c)
            continue
        subject = body_subject(c)
        if not subject:
            count["unread"] += 1
            continue
        if ADMIN.search(re.sub(r"\s+", "", subject)):
            count["procedural"] += 1
            continue
        terms, alts = news_terms(terms_from(subject, c["company"]))
        item = contract_item_terms(c) if re.search(r"계약\s*금액\s*변경", subject) else []
        if item:
            terms = item + [t for t in terms if t not in item]
        # 영어 계약명이라 한글 낱말이 없으면 원문 판매ㆍ공급지역(나라·도시)과 '수주'로 — 기사 제목은 「대한전선, 싱가포르 2717억 수주」
        place = contract_place(c) if not any(re.search(r"[가-힣]", t) for t in terms) else None
        if place:
            terms = [place, "수주"] + [t for t in terms if t not in (place, "수주")][:2]
            alts = {**alts, "수주": ["수주", "공급계약", "공급 계약", "계약"]}
        if not terms:
            count["unread"] += 1
            continue
        count["read"] += 1
        kept.append({**c, "terms": terms, "alts": alts, "subject": subject})
    return kept, count


def lead(terms):
    """The more specific of the first two terms (longer Korean word wins)."""
    korean = [t for t in terms[:2] if re.search(r"[가-힣]", t)]
    pool = korean or terms[:1]
    return max(pool, key=len) if pool else None


# Lawsuit filings name the case and the outcome; headlines use those words, not the filing type
# (운영 10-28: '고려아연 소송등의판결'로 찾아 '미보도 후보' — 같은 날 '주주대표소송 1심 기각' 속보가 여러 건 있었다).
OUTCOME_WORDS = ["기각", "각하", "인용", "승소", "패소", "판결", "선고"]

CASE_NUMBER = re.compile(r"(?<!\d)(20\d{2})\s*(가합|가단|가소|카합|카단|구합|구단|나|다|누|두|허|마)\s*(\d{2,9})(?!\d)")


def case_numbers(text):
    return {"".join(m.groups()) for m in CASE_NUMBER.finditer(str(text or ""))}


def is_lawsuit(c):
    return ((c.get("filing") or {}).get("type") in ("소송판결", "소송제기")
            or bool(re.search(r"소송\s*등의\s*(?:판결|제기)", c.get("title", ""))))


def case_identity(c):
    f=c.get("filing") or {}
    got=dict(f.get("facts") or [])
    numbers=case_numbers(got.get("사건번호")) if not f.get("error") else set()
    plaintiff=re.split(r"원고공동|공동소송|피고|신청인",got.get("원고ㆍ신청인", ""))[0]
    plaintiff=re.sub(r"^(?:원고\s*[:：]?\s*)?(?:주식회사\s*|\(주\)\s*)?", "", plaintiff).strip()
    if not re.fullmatch(r"[A-Za-z가-힣][A-Za-z가-힣0-9 ]{1,60}",plaintiff):
        plaintiff=""
    return numbers,plaintiff


APPEAL_WORDS = {"상고": ["상고", "대법원", "상고심"], "항소": ["항소", "항소심", "2심"]}


def lawsuit_terms(c):
    """(terms, alts) from the filing's own case name and outcome, or None when this is not a lawsuit filing."""
    f = c.get("filing") or {}
    if f.get("type") not in ("소송판결", "소송제기"):
        return None
    got = {k: v for k, v in (f.get("facts") or []) if isinstance(k, str)}
    name = str(got.get("사건의명칭") or "")
    main = re.sub(r"\s*의\s*소$", "", re.sub(r"\(.*?\)", "", name)).strip()
    # 12-20: 「신주발행무효의 소에 대한 상고」 — 사건 이름 전체로 찾아 기사 0~4건, 미확인. 기사는 「신주발행 무효 소송 대법원으로」
    appeal = re.fullmatch(r"(.+?)\s*의\s*소\s*에\s*대한\s*(상고|항소)", main)
    if appeal:
        main = appeal.group(1).strip()
    inner = [w.strip() for w in re.findall(r"\((.*?)\)", name) if len(w.strip()) >= 2]
    if len(main) < 2:
        return None
    spaced = re.sub(r"(?<=[가-힣])(무효|취소|확인)$", r" \1", main)
    alts = {main: [main] + ([spaced] if spaced != main else []) + inner}
    if appeal and f["type"] == "소송제기":
        word = appeal.group(2)
        alts[word] = APPEAL_WORDS[word]
        return [main, word], alts
    if f["type"] == "소송판결":
        text = str(got.get("판결ㆍ결정내용") or "")
        outcome = next((w for w in ("기각", "각하", "인용") if w in text), "판결")
        if outcome == "판결" and re.search(r"지급하라|이행하라", text):
            outcome = "인용"
        alts[outcome] = [outcome] + [w for w in OUTCOME_WORDS if w != outcome]
        return [main, outcome], alts
    alts["소송"] = ["소송", "소 제기", "제기", "청구"]
    return [main, "소송"], alts


HOLDER_STAKE = ["지분", "주식", "매수", "매도", "매입", "처분"]


def holder_terms(c):
    """임원·주요주주 거래계획 보고: 원문의 보고자 이름으로 찾는다(10-31 운영: '영풍 거래계획'으로 찾아 미보도 후보 —
    페로타임즈 10-29 「영풍 오너일가 장세환, 75억 원 규모 지분 매수 추진」이 이미 있었다). (terms, alts) 또는 None."""
    f = c.get("filing") or {}
    if f.get("type") != "거래계획" or f.get("error"):
        return None
    got = {k: v for k, v in (f.get("facts") or []) if isinstance(k, str)}
    for key in ("보고자",):  # '성명' 칸은 연락 담당자일 수 있다(10-31 운영: 영풍 거래계획 '성명 권순광')
        name = re.sub(r"\s+", " ", str(got.get(key) or "")).strip()
        if re.fullmatch(r"\(?\s*성\s*명\s*\)?", name) or not re.fullmatch(r"[가-힣A-Za-z][가-힣A-Za-z0-9&.() ]{1,40}", name):
            continue
        name = re.sub(r"^(?:주식회사\s*|\(주\)\s*|㈜\s*)|(?:\s*주식회사|\s*\(주\)|\s*㈜)$", "", name).strip()
        if len(name) >= 2 and name != c.get("company"):
            return [name, "지분"], {"지분": HOLDER_STAKE}
    return None


# 타법인주식 취득·처분: 기사는 상대 회사 이름과 '지분'으로 쓴다(11-01 운영: LG화학 10-28 LG에너지솔루션 지분 2.5조원 처분을
# 'LG화학 타법인주식및출자증권처분'으로 찾아 '미보도 후보' — 같은 날 「LG화학, 2.5조 규모 LG에너지솔루션 지분 매각」 등 수십 건).
STAKE_EVENT = {"타법인주식처분": ["지분", "매각", "처분", "블록딜", "교환사채", "유동화"],
               "타법인주식취득": ["지분", "인수", "취득", "출자", "투자"]}
TARGET_SHORT = {"LG에너지솔루션": ["LG엔솔"]}   # 기사가 흔히 쓰는 줄임말


def stake_terms(c):
    """(terms, alts) 또는 None. 원문 '회사명'(상대 회사)을 못 읽으면 None."""
    f = c.get("filing") or {}
    words = STAKE_EVENT.get(f.get("type"))
    if not words or f.get("error"):
        return None
    got = {k: str(v or "") for k, v in (f.get("facts") or []) if isinstance(k, str)}
    target = re.sub(r"\s+", " ", got.get("회사명", "")).strip()
    target = re.sub(r"^(?:주식회사|\(주\)|㈜)\s*|\s*(?:주식회사|\(주\)|㈜)$", "", target).strip()
    if len(target) < 2 or len(target) > 40 or target == c.get("company"):
        return None
    names = [target] + TARGET_SHORT.get(target, []) + [a for a in aliases(target) if a != target]
    terms = [target, "지분"] + [t for t in c.get("terms") or [] if t not in (target, "지분")]
    return terms, {**(c.get("alts") or {}), target: list(dict.fromkeys(names)), "지분": words}


# 유형자산 취득·처분·신규시설투자: 제목 낱말('투자')만으로는 다른 기사를 잡는다(10-31 운영: 금호타이어 함평 부지 취득 정정을
# '금호타이어 투자'로 찾아 증권사 리포트 기사가 근거로 붙었다 — 실제로는 10-28 「금호타이어 함평 이전 부지 1160억원에 취득 완료」가
# 있었다). 원문 물건명·목적의 시·군과 토지면 '부지'를 질의에 넣는다.
ASSET_FIELDS = {"유형자산취득": ("취득물건구분", "취득물건명", "취득목적"), "유형자산처분": ("처분물건구분", "처분물건명", "처분목적"),
                "신규시설투자": ("투자구분", "투자대상", "투자목적")}
ASSET_PLACE = re.compile(r"(?:특별시|광역시|특별자치시|특별자치도|도)\s+([가-힣]{1,4}?)[시군](?![가-힣])")
ASSET_METRO = re.compile(r"(?<![가-힣])(부산|대구|인천|광주|대전|울산)광역시")
LAND = ["부지", "토지"]


def asset_terms(c):
    """(terms, alts) 또는 None. 시·군을 못 읽으면 None(제목 낱말 그대로)."""
    f = c.get("filing") or {}
    keys = ASSET_FIELDS.get(f.get("type"))
    if not keys or f.get("error"):
        return None
    got = {k: str(v or "") for k, v in (f.get("facts") or []) if isinstance(k, str)}
    kind, obj, purpose = (got.get(k, "") for k in keys)
    m = ASSET_PLACE.search(obj) or ASSET_PLACE.search(purpose) or ASSET_METRO.search(obj)
    if not m:
        return None
    place = m.group(1)
    land = "토지" in kind or bool(re.search(r"토지|부지", obj))
    event = "부지" if land else (c.get("terms") or [None])[0]
    if not event or event == place:
        return None
    terms = [event, place] + [t for t in c.get("terms") or [] if t not in (event, place)]
    return terms, {**(c.get("alts") or {}), **({"부지": LAND} if land else {})}


def recheck_lawsuits(rows, *, now, get=None, sleep=time.sleep):
    """Screen lawsuit filings again with the case words read from the original filing."""
    redo = []
    for r in rows:
        better = lawsuit_terms(r)
        if better and better[0] != r.get("terms"):
            redo.append({**r, "terms": better[0], "alts": {**(r.get("alts") or {}), **better[1]},
                         "firstQueries": r.get("queries"), "firstVerdict": r.get("verdict")})
    if not redo:
        return rows, 0
    again = {x["id"]: x for x in screen(redo, now=now, get=get, sleep=sleep)}
    out = [again.get(r["id"], r) for r in rows]
    order = {"미보도 후보": 0, "관련 보도 있음": 1, "미확인": 2, "같은 수치 선행": 3}
    out.sort(key=lambda r: (order[r["verdict"]], -r["strength"]))
    return out, len(redo)


def unlike_of(c):
    """다른 단계 낱말 → 그 낱말이 있어도 같은 건으로 볼 예외 낱말(목록이면 예외 없음)."""
    u = c.get("unlike") or {}
    return {str(k): [str(e) for e in v or []] for k, v in u.items()} if isinstance(u, dict) else {str(k): [] for k in u}


def queries(c):
    a, t = c["company"], c["terms"]
    if is_lawsuit(c):
        numbers,plaintiff=case_identity(c)
        if numbers:
            better=lawsuit_terms(c)
            name=better[0][0] if better else "소송"
            return [f"{a} {sorted(numbers)[0]}", f"{a} {plaintiff} {name}".replace("  "," ")]
    a = PRESS_NAME.get(a, a)
    qs = [f"{a} {t[0]}"]
    names = c.get("names") or []
    if len(names) > 1 and names[-1] != a:
        # 법안: 줄임말과 정식 이름 기사가 따로 잡힌다(10-31 운영: '국가첨단전략산업법 개정안'으로 바꾸자 정식 이름으로 찾던
        # 「반도체·배터리 기술유출 사전 차단 강화…」가 빠졌다). 네이버는 둘 다, 빙·구글은 마지막(줄임말+대표발의자).
        qs.append(f"{names[-1]} {t[0]}")
    if len(t) > 1:
        qs.append(f"{a} {t[0]} {t[1]}")
    # 같은 사건을 기사가 다른 회사 이름으로 쓰는 경우(aka) — 12-07: 국제무역법원 「Hyundai Steel Pipe Co., Ltd. v. United States」는
    # 기사가 '현대스틸파이프'(현대제철 강관 분할 법인)로 쓴다(10-29 「…세아·현대, 국제무역법원 제소」 본문 '현대스틸파이프·현대제철')
    for k in [x for x in c.get("aka") or [] if x and x != a][:1]:
        if not any(q.startswith(f"{k} ") for q in qs):
            qs.append(f"{k} {t[0]}")
    # 필수 낱말(품목·사업장 지명·공시 회사)이 질의에 없으면 마지막 질의로 넣는다 — 빙·구글은 마지막 질의만 쓴다.
    # 11-09: 강관 관보 최종(현대제철 4.20%)은 '현대제철 관세'로만 찾아 실제 보도 「美, 현대제철 강관 반덤핑 4.20% 확정」 대신
    # 품목 없는 관세 일반 기사가 걸렸다(필수 낱말은 걸러 내기에만 쓰였다).
    must = [m for m in c.get("must") or [] if m]
    if must and not any(must[0] in q for q in qs):
        qs.append(f"{a} {must[0]} {t[0]}")
    # 같은 품목의 다른 이름(11-19: 영국 'hot-rolled steel plate'를 기자는 '후판', 글로벌이코노믹은 '열연강판'으로 썼다) — 이름마다 질의
    for e in [x for x in c.get("either") or [] if x][:2]:
        if not any(e in q for q in qs):
            qs.append(f"{a} {e} {t[0]}")
    # 12-18: 화제성 특허는 '회사 + 기술 낱말 + 특허'를 마지막 질의로(빙은 마지막 질의만) — 특허 기사는 제목에 '특허'를 쓰고 기술은
    # 다른 말로 풀어 쓴다(12-16 경쟁지 「기아, '작업마다 스스로 행동계획 바꾸는 로봇' 기술 특허 출원」 ↔ 공개 제목 「로봇 타스크 제어」:
    # "기아 로봇 타스크"로는 안 걸렸다)
    if c.get("buzz") and c.get("kind") == "특허" and f"{a} {t[0]} 특허" not in qs:
        qs.append(f"{a} {t[0]} 특허")
    return qs


# ---------- channels ----------

def strip(s):
    return html.unescape(re.sub(r"<[^>]+>", "", str(s or ""))).strip()


def kst_day(s):
    try:
        return parsedate_to_datetime(s).astimezone(KST).strftime("%Y-%m-%d")
    except (TypeError, ValueError, IndexError):
        return None


def naver(q, *, get=None):
    cid, sec = os.environ.get("NAVER_CLIENT_ID", "").strip(), os.environ.get("NAVER_CLIENT_SECRET", "").strip()
    if not cid or not sec:
        return {"status": "not_configured", "items": []}
    import naver_api
    try:
        via, items = naver_api.news_search(cid, sec, {"query": q, "display": 50, "sort": "sim"}, timeout=15, get=get)
    except naver_api.NaverKeyRefused as e:
        return {"status": "failed", "error": str(e)[:100], "items": []}
    except Exception as e:  # network/HTTP: failure, not zero
        code = getattr(getattr(e, "response", None), "status_code", None)   # 12-19: 429(호출 제한)인지 5xx인지 남긴다
        return {"status": "failed", "error": f"{type(e).__name__} {code}" if code else type(e).__name__, "items": []}
    return {"status": "ok", "via": via, "items": [
        {"title": strip(x.get("title")), "text": strip(x.get("description")), "url": x.get("originallink") or x.get("link"),
         "date": kst_day(x.get("pubDate")),
         # 네이버 제휴 기사(n.news.naver.com)는 본문 구조가 하나라 본문 확인에 먼저 쓴다(원문 주소는 url 그대로)
         **({"naverUrl": x["link"]} if re.match(r"https://n\.news\.naver\.com/", str(x.get("link") or "")) and x.get("link") != x.get("originallink") else {})}
        for x in items]}


def rss(url, *, get=None, unwrap=False):
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(url, headers={"User-Agent": UA, "Accept": "application/rss+xml,application/xml;q=0.9,*/*;q=0.8",
                              "Accept-Language": "ko-KR,ko;q=0.9"}, timeout=15)
        if getattr(r, "status_code", 200) != 200:
            return {"status": "failed", "error": f"HTTP {r.status_code}", "items": []}
        root = ET.fromstring(r.content)
        if root.tag != "rss":
            return {"status": "failed", "error": "RSS 아님", "items": []}
    except Exception as e:
        return {"status": "failed", "error": type(e).__name__, "items": []}
    items = []
    for it in root.iter("item"):
        link = it.findtext("link") or ""
        if unwrap:
            link = (parse_qs(urlparse(link).query).get("url") or [link])[0]
        items.append({"title": strip(it.findtext("title")), "text": strip(it.findtext("description")), "url": link,
                      "date": kst_day(it.findtext("pubDate"))})
    return {"status": "ok", "items": items}


# 빙 RSS 기본 결과는 관련도 순 10여 건이라 날짜가 섞인다(11-03 탐침 127: '동국씨엠 컬러강판' 11건 중 60일 안 5건, 최신순은 11건 모두
# 10-30~11-02). 보도 대조는 항목 날짜 3일 전 이후 기사를 보므로 최신순(빙 화면의 '최신순' 선택)도 받아 겹침을 빼고 붙인다.
# 채널 상태는 관련도 순 기준 그대로 — 최신순이 실패하면 그 사실만 남긴다.
BING_NEWEST = "&qft=sortbydate%3d%221%22"


# 12-18: 구글 뉴스를 끈 뒤 웹 색인은 빙 하나다 — 빙이 이 실행을 HTTP 429·503으로 막기 시작하면(BING_STOP_AFTER번 잇따르면) 이번 실행에서는
# 더 부르지 않는다(호출 제한에 걸린 곳을 계속 두드리지 않는다). 그 뒤 빙 채널은 '실패'(0건 아님)라 판정은 '미확인'. 성공 한 번이면 셈을 처음부터
BING_STOP_AFTER = 3
_BING = {"blocked": 0, "stopped": False, "skipped": 0}


def reset_bing():
    _BING.update(blocked=0, stopped=False, skipped=0)


def bing_note():
    """공개 로그 한 줄(건수만) — 이번 실행에서 빙을 멈췄으면."""
    return (f"빙 뉴스가 {BING_STOP_AFTER}번 잇따라 HTTP 429·503 — 이번 실행에서 {_BING['skipped']}번 더 부르지 않음(빙 채널은 실패, 판정은 미확인)"
            if _BING["stopped"] else None)


def bing(q, *, get=None, sleep=time.sleep):
    if _BING["stopped"]:
        _BING["skipped"] += 1
        return {"status": "failed", "error": "빙 차단 — 이번 실행은 더 안 부름", "items": []}
    url = f"https://www.bing.com/news/search?q={quote(q)}&format=rss&setlang=ko-KR&cc=KR"
    base = rss(url, get=get, unwrap=True)
    if base["status"] != "ok":
        if base.get("error") in ("HTTP 429", "HTTP 503"):
            _BING["blocked"] += 1
            _BING["stopped"] = _BING["blocked"] >= BING_STOP_AFTER
        return base
    _BING["blocked"] = 0
    sleep(0.3)
    new = rss(url + BING_NEWEST, get=get, unwrap=True)
    if new["status"] != "ok":
        return {**base, "note": f"최신순 실패({new.get('error')})"}
    seen = {x["url"] for x in base["items"]}
    extra = [x for x in new["items"] if x["url"] not in seen and not seen.add(x["url"])]
    return {**base, "items": base["items"] + extra}


# 12-18: 구글 뉴스가 이 실행을 HTTP 429·503으로 막기 시작하면(GOOGLE_STOP_AFTER번 잇따르면) 이번 실행에서는 더 부르지 않는다 —
# 호출 제한에 걸린 곳을 계속 두드리지 않는다(12-17 18:50 Auto Desk: 22개 모두 503·429). 그 뒤 구글 채널은 '실패'(0건 아님)로 남고
# 판정은 네이버 + 빙으로 한다(구글만 실패면 판정에 영향 없음). 성공 한 번이면 셈을 처음부터.
GOOGLE_STOP_AFTER = 3
_GOOGLE = {"blocked": 0, "stopped": False, "skipped": 0}


def reset_google():
    _GOOGLE.update(blocked=0, stopped=False, skipped=0)


def google_note():
    """공개 로그 한 줄(건수만) — 이번 실행에서 구글을 멈췄으면."""
    return (f"구글 뉴스가 {GOOGLE_STOP_AFTER}번 잇따라 HTTP 429·503 — 이번 실행에서 {_GOOGLE['skipped']}번 더 부르지 않음(구글 채널은 실패로, 판정은 네이버·빙)"
            if _GOOGLE["stopped"] else None)


# 12-18 기자 결정(robots.txt가 막는 원천 정리 ①): 자동 보도 대조의 구글 뉴스 채널을 끈다 — news.google.com robots.txt가 우리 수집기 이름을
# 막고, 지난 점검에서 구글만 찾아낸 관련 기사는 109건 중 0건이었다. 끈 채널은 '실패'가 아니라 '끔'(off)이고 판정에 쓰지 않는다 —
# '미보도 후보'는 네이버 + 빙이 모두 정상일 때만(judge web_ok), 빙이 실패하면 '미확인'
GOOGLE_OFF = True
GOOGLE_OFF_NOTE = "끔(12-18 — robots.txt가 막는 원천, 네이버·빙으로 대조)"


def google_channel(queries, *, get=None):
    """보도 대조용 구글 채널 — 꺼져 있으면 부르지 않고 {'status': 'off'}."""
    if GOOGLE_OFF:
        return {"status": "off", "note": GOOGLE_OFF_NOTE, "items": []}
    return merge_channel([google(q, get=get) for q in queries])


def google(q, *, get=None):
    if _GOOGLE["stopped"]:
        _GOOGLE["skipped"] += 1
        return {"status": "failed", "error": "구글 차단 — 이번 실행은 더 안 부름", "items": []}
    out = rss(f"https://news.google.com/rss/search?q={quote(q + ' when:365d')}&hl=ko&gl=KR&ceid=KR:ko", get=get)
    if out["status"] != "ok" and out.get("error") in ("HTTP 429", "HTTP 503"):
        _GOOGLE["blocked"] += 1
        _GOOGLE["stopped"] = _GOOGLE["blocked"] >= GOOGLE_STOP_AFTER
    elif out["status"] == "ok":
        _GOOGLE["blocked"] = 0
    return out


# ---------- judging ----------

# 12-23: 증권사 리포트 기사는 증권사를 '○○證'으로 쓰거나 제목 끝에 「"…목표가 유지"-LS」로 붙인다(LS증권). 'LS'가 LS지주 이름이라
# LS지주 타법인주식취득 정정의 보도 대조에 「LS證 "한국금융지주, 카디프생명 인수 재무 영향 미미…"」 같은 기사가 붙었다.
# 이름 뒤에 '證'이 오거나 따옴표 뒤 '-이름'으로 끝나는 출처 표시는 회사 이름이 아니다
BROKER_TAG = re.compile(r"(?<=[\"”'’])\s?-\s?[A-Za-z가-힣]+\s*$")


def company_in_text(company, text):
    # Legal entity boundaries: 포스코 != 포스코인터내셔널; LS != LS전선.
    # Permit Korean particles only at a token end, not arbitrary suffixes.
    text = BROKER_TAG.sub("", str(text or ""))
    for name in aliases(company):
        pattern = r"(?<![A-Za-z0-9가-힣])" + re.escape(name) + r"(?:(?:에서는|으로|에서|에게|에도|까지|부터|은|는|이|가|의|을|를|와|과|도|에|로))?(?![A-Za-z0-9가-힣證])"
        if re.search(pattern, text, re.I):
            return True
    return False


# 여러 회사를 한 제목에 묶을 때 쓰는 줄임(「…세아·현대, 국제무역법원 제소」 — 10-28 아이뉴스24, 10-31 운영에서 세아제강·현대제철
# 국제무역법원 소송이 '본문에만'으로 미보도 후보 A에 남았다). 줄임은 제목에서 낱말로 떨어져 있고(뒤에 한글이 붙지 않음) 본문·요약에
# 정식 이름이 있을 때만 그 회사로 본다 — '현대'만으로 현대차·현대모비스와 섞이지 않게.
SHORT_NAMES = {"세아제강": ["세아"], "세아홀딩스": ["세아"], "현대제철": ["현대"], "동국제강": ["동국"], "동국씨엠": ["동국"],
               "한화솔루션": ["한화"], "두산에너빌리티": ["두산"], "효성중공업": ["효성"], "LS일렉트릭": ["LS"], "LS전선": ["LS"],
               "현대모비스": ["모비스"], "현대위아": ["위아"], "금호타이어": ["금호"], "넥센타이어": ["넥센"], "KG스틸": ["KG"],
               # 12-06 운영: 「[단독] SK이노, 연말 격려금 200% 쏜다…임금교섭 타결」 — 기사 제목은 'SK이노'·'HD현대일렉'으로 줄여 쓴다
               "SK이노베이션": ["SK이노"], "HD현대일렉트릭": ["HD현대일렉"]}


def company_in_title(company, title, text):
    if company_in_text(company, title):
        return True
    shorts = SHORT_NAMES.get(company) or []
    return any(re.search(r"(?<![A-Za-z0-9가-힣])" + re.escape(x) + r"(?![A-Za-z0-9가-힣])", title) for x in shorts) \
        and company_in_text(company, text)


# 판정 규칙 판(11-30): judge()의 판정 규칙을 바꾸면 올린다 — 보도 대조(radar_press_check)가 72시간 지난 '미보도 후보'를 새 규칙으로 한 번 다시 본다
# (11-30 묶음 기사 규칙: 일본 수산화칼륨 항목은 이미 범위를 지나 새 규칙으로 다시 보지 않았다)
# 더 엄격하게만 바꾼 경우(관련 보도 → 미보도 쪽, 11-30 묶음 기사 필수 낱말)는 올리지 않는다 — 다시 보는 건 미보도 후보뿐이라 바뀔 게 없다
JUDGE_VERSION = "2026-12-07"   # 12-07: 수입차 브랜드 이름(벤츠·BMW·폭스바겐·아우디·혼다) — 미보도 후보를 한 번 다시 본다
ROUNDUP = re.compile(r"(?<![\d.])([2-9]|1\d)\s*건(?![가-힣])")


def roundup_title(title):
    """여러 사건을 묶은 제목의 'N건'(2~19건) — '반덤핑 3건 최종 결정'. 없으면 ''."""
    m = ROUNDUP.search(str(title or ""))
    return m.group(0) if m else ""


def article_day(value):
    try:
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return None
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


# 사건 낱말 '투자'가 증권사 이름·투자의견 속에서 맞지 않게(10-31 운영: 금호타이어 유형자산취득 정정의 근거가
# 「…목표가 8,300원 - 한화투자증권」이었다). 회사 이름 대조에는 원문 그대로 쓴다.
# 12-22: '공급망'(공급 사슬)은 '공급'(납품 계약)이 아니다 — 스페인 정부 승용차 공동구매 낙찰(EU TED, 현대차 스페인 법인)이
# 「프랑스, 한국산 車부품에 제동…현대차·기아 유럽 공급망 변수」(본문에 '스페인')로 '관련 보도 있음'이 됐다
# 12-23: '인사'(임원 변경)가 「[글로벌 자동차 인사이드] 중국차 연 5000만대 전망…현대차·기아 해외…」의 '인사이드'에 맞아
# 현대차 인도법인 임원 변경 공시 3건이 '관련 보도 있음'이 됐다 — 인사이드·인사이트는 사건 낱말 '인사'가 아니다. 판정을 좁히기만 해서 JUDGE_VERSION은 그대로
NOT_EVENT = re.compile(r"투자(?:증권|의견|금융|자(?![산본]))|공급망|인사이[드트]")
# 12-22: 인도 법인 공시(현대차 NSE)의 필수 낱말 '인도'가 차량 '인도'(출고)·'인도네시아'에도 맞아, 「현대차 울산EV공장…빈 땅에서…」
# 같은 국내 기사가 '현대차 인도 부지' 항목의 앞선 보도로 붙었다. 필수 낱말을 볼 때만 출고 뜻의 '인도'와 인도네시아를 지운다
# ('현대차 인도법인'·'대인도 수출'·'인도식'은 나라 뜻이라 남긴다). 판정을 좁히기만 해서 JUDGE_VERSION은 그대로
NOT_INDIA = re.compile(r"인도네시아|인도(?=(?:받|하|했|해|된|될|되|분|량|일(?!본))|\s?(?:시점|지연|완료|대수|물량|일정))"
                       r"|(?:고객|출고|납품|선박|물량|기체|조기|순차|차량|신차|항공기)\s?인도")


def must_text(text):
    return NOT_INDIA.sub(" ", text) if "인도" in text else text




def event_text(s):
    return NOT_EVENT.sub("·", str(s or ""))


# 스포츠 기사(11-30): 출입처 이름이 프로 구단 이름이기도 하다(현대모비스 피버스·KT 소닉붐·GS칼텍스 KIXX·기아 타이거즈·포항 스틸러스) —
# KT 6-K 재무제표 주석 항목에 「…지명권 승자는 KT·현대모비스」(한겨레 스포츠, 프로농구 드래프트)가 '항목 날짜 전 기사'로 붙었다.
# 기사 주소가 스포츠 꼭지이거나 제목에 프로 리그 낱말이 있으면 보도 대조에서 뺀다
SPORTS_URL = re.compile(r"/(?:sports?|spo)/|//sports?\.|//spo\.|[?&](?:sc|section)=sports?\b", re.I)
SPORTS_TITLE = re.compile(r"프로농구|프로야구|프로배구|프로축구|KBL|KBO|V-?리그|K리그|WKBL|드래프트|지명권|구단")


def sports_article(a):
    return bool(SPORTS_URL.search(str(a.get("url") or "")) or SPORTS_TITLE.search(str(a.get("title") or "")))


def anchor_day(c):
    """항목·문서 날짜(레이더 항목 since, 공시 게시·접수일)."""
    return article_day(c.get("since")) or article_day(c.get("published")) or article_day(filed_on(c.get("url")))


# 12-06 운영: 단서 심사 39건이 모두 '관련 보도 있음'이었는데, 12-01~12-03 접수 대량보유 보고서 다섯 건의 근거는 3~4월 다른 지분 공시
# 기사였다(365일 창). 판정 규칙(문턱)은 그대로 두고, 겹친 기사가 모두 이 문서 날짜보다 EARLIER_ONLY_DAYS일 넘게 앞서면 그렇다고 적는다.
EARLIER_ONLY_DAYS = 3


def earlier_only(c, evidence):
    """'관련 보도 있음'의 근거 기사가 모두 문서 날짜보다 한참 앞선 기사인가 → {anchor, latest} 또는 None."""
    # 12-20 운영: LS일렉트릭 '부산/초고압변압기' 3분기 실적(11-16 공시)의 판정 근거는 09-22 「부산사업장에 보행로봇 투입」뿐이었는데,
    # 판정에 안 센 약한 근거(본문에만 낱말 — 12-02·12-03 기사)의 날짜가 '앞선 기사만'을 막아 '관련 보도 있음'에 남았다. 약한 근거는 빼고 본다.
    anchor = anchor_day(c)
    days = [article_day(e.get("date")) for e in evidence if not e.get("weak")]
    if not anchor or not days or any(d is None or d >= anchor - dt.timedelta(days=EARLIER_ONLY_DAYS) for d in days):
        return None
    return {"anchor": anchor.isoformat(), "latest": max(days).isoformat()}


# 12-06 기자 결정(추천대로): 앞선 기사만 겹친 '관련 보도 있음' 중 공식 문서(DART 공시·미국 관보·정부 누리집)는 '미보도 후보'로 올린다 —
# 그 문서 날짜 뒤 기사를 검색에서 못 찾았다는 뜻이다. 대량보유·임원 소유 보고서(지분 공시 자동 기사가 늘 따라붙는 일상 공시)와
# 소비자 불만 신고 같은 비공식 단서는 그대로 '관련 보도 있음'(주의 표시만).
PROMOTE_DOC = re.compile(r"dart\.fss\.or\.kr|federalregister\.gov|\.go\.kr(?:/|$)|\.gov\.kr(?:/|$)")
HOLDING_FILING = re.compile(r"대량보유|소유상황|임원[·ㆍ]\s*주요주주|특정증권등|지분\s*공시")


def promote_earlier(c, early):
    """앞선 기사만 겹친 공식 문서 단서인가(대량보유·임원 소유 보고서 제외)."""
    return bool(early) and bool(PROMOTE_DOC.search(str(c.get("url") or ""))) \
        and not HOLDING_FILING.search(f"{c.get('title') or ''} {c.get('source') or ''}")


# 12-20 운영: 한화솔루션 여천NCC 후보의 관련 보도에 같은 기사가 두 번 — 네이버가 준 http://www.inews24.com/view/2036249 와
# 빙이 준 https://www.inews24.com/view/2036249. 주소를 견줄 때 http/https·www.·끝 '/'·utm 꼬리표는 같은 것으로 본다(기사 번호 쿼리는 그대로).
def article_key(url):
    u = str(url or "").strip()
    if not u:
        return ""
    p = urlparse(u)
    if not p.netloc:
        return u
    host = p.netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    query = "&".join(q for q in p.query.split("&") if q and not q.lower().startswith("utm_"))
    return f"{host}{p.path.rstrip('/')}{'?' + query if query else ''}"


def judge(c, channels, *, now):
    since = (now - dt.timedelta(days=WINDOW_DAYS)).date()
    if article_day(c.get("since")):
        # A dated event (radar item): articles from before it cannot be reports of it.
        since = max(since, article_day(c.get("since")))
    terms = c["terms"]
    alts = c.get("alts") or {}
    key_term = lead(terms)
    # 12-20 04:33 심사: 美 관보 'Welded Line Pipe' 반덤핑 연례재심 최종(현대제철)이 제목에 '반덤핑'만 있는 「브라질, 한국산 냉연 반덤핑 조사」로,
    # 'Cut-to-Length Plate'(포스코)가 「대만, 韓·中 냉연강판 반덤핑 조사」로 관련 보도 근거가 됐다 — 무역구제 단서는 품목이 사건을 가른다
    product = [t for t in terms if t in EN_PRODUCTS]
    if key_term in EN_REMEDY and product:
        key_term = product[0]
    evidence = {}
    invalid_dates = False
    ambiguous_case = False
    lawsuit=is_lawsuit(c)
    expected,plaintiff=case_identity(c)
    item_since = article_day(c.get("since"))
    earlier = []
    appeal_case = len(terms) >= 2 and terms[1] in APPEAL_WORDS
    if lawsuit and not expected and not appeal_case:   # 상고·항소는 사건 이름·단계로 맞춘다(12-20, 아래 appeal_match)
        return "미확인", []
    for ch, res in channels.items():
        if res.get("status") != "ok":
            continue  # partial/failed channel items cannot certify absence or precedence
        for a in res.get("items", []):
            if sports_article(a):
                continue
            day = article_day(a.get("date"))
            if not day or day > now.date():
                invalid_dates = True
                continue
            if day < since:
                if c.get("strict") and item_since and day >= item_since - dt.timedelta(days=EARLIER_DAYS):
                    earlier.append((ch, day, a))
                continue
            text = f"{a.get('title', '')} {a.get('text', '')}"
            # 법안: 기사는 줄임말('산업기술보호법')·정식 이름 어느 쪽이든 쓴다(names, 법 이름이라 낱말 경계 없이 맞춘다)
            names = c.get("names") or []
            aka = [k for k in c.get("aka") or [] if k]
            if not (any(n in text for n in names) if names else
                    company_in_text(c["company"], text) or any(company_in_text(k, text) for k in aka)):
                continue
            if c.get("strict"):
                # Radar items (radar_press_check): the company and an event word must be in the headline. Body-only
                # matches are kept as weak evidence and do not make an item 'covered' (운영 10-28: 현대제철 국제무역법원
                # 소송이 포스코 판결 기사 본문에 이름이 나와 '관련 보도 있음'으로 내려갔다).
                generic = set(c.get("generic") or [])
                title = a.get("title", "")
                words = [t for t in terms if t not in generic]
                title_e, text_e = event_text(title), event_text(text)
                t_hits = [t for t in words if any(w in title_e for w in alts.get(t, [t]))]
                x_hits = [t for t in words if any(w in text_e for w in alts.get(t, [t]))]
                must = [m for m in c.get("must") or [] if m]
                # 필수 낱말도 그 낱말의 다른 표기로 맞춘다(정정 대조의 사업 낱말 '생산 중단' ↔ 기사 '조업정지' — 11-03 영풍 1심 승소 기사)
                # 이름이 여럿인 대상(법안 줄임말·정식 이름, 11-27 일본 품목 '용융아연도금강판'·'아연도금'·'도금강판')은 제목에 그중 하나면 된다
                in_title = any(n in title for n in names) if names else (
                    company_in_title(c["company"], title, text) or any(company_in_title(k, title, text) for k in aka))
                if in_title and (t_hits or len(x_hits) >= 2) and must \
                        and not any(any(w in must_text(text) for w in alts.get(m, [m])) for m in must):
                    # 사업장이 여럿인 회사: 그 사업장 지명이 없는 기사는 다른 사업장 이야기일 수 있다(10-31 포스코 광양 ↔ 포항 기사).
                    # 해외 파트너 공시: 공시 회사 이름(퍼스트솔라 등)이 없는 기사는 다른 건이다(10-31 한화솔루션 특허 기사).
                    why, rank = f"제목에 회사·낱말({', '.join((t_hits or x_hits)[:3])})이 있으나 {'·'.join(must)} 없음 — 다른 사업장·다른 건 기사일 수 있음", 0
                elif in_title and (t_hits or len(x_hits) >= 2):
                    why, rank = f"제목에 회사·낱말({', '.join((t_hits or x_hits)[:3])}) — 동일 사건 미확정", 1
                elif roundup_title(title) and t_hits and len(x_hits) >= 2 \
                        and not (must and not all(any(w in must_text(text) for w in alts.get(m, [m])) for m in must)):
                    # 필수 낱말(사업장 지명·공시 회사 등)이 있는 항목은 묶음 기사도 그 낱말이 본문에 있어야 한다(11-30 — 제목에 회사가 있는 길은 위에서 거른다)
                    # 11-30: 「LG화학은 제외, 포스코·KG스틸·유니드는 관세 유지…日 반덤핑 3건 최종 결정」 — 일본 반덤핑 3건을 묶은 기사가
                    # 수산화칼륨 일몰 연장 항목에 '본문에만'(약한 근거)으로 붙어 미보도 후보에 남았다. 제목이 여러 건을 묶었다고 밝히고
                    # (… N건) 사건 낱말이 제목에, 품목·회사와 낱말이 본문에 있으면 관련 보도로 센다
                    why, rank = f"묶음 기사(제목 '{roundup_title(title)}') — 품목·회사는 본문에, 사건 낱말({', '.join(t_hits[:3])})은 제목에 — 동일 사건 미확정", 1
                elif len(x_hits) >= 2:
                    why, rank = f"본문에만 회사·낱말({', '.join(x_hits[:3])}) — 제목 불일치, 같은 사건 가능성 낮음", 0
                else:
                    continue
                # 같은 품목의 다른 단계 기사(unlike: 낱말 → 예외 낱말) — 12-07 관보 「중국산 아연 … 냉간압연 제품에 대한 덤핑방지관세 부과에 관한
                # 규칙」 제정안(5년 확정 관세) 입법예고가 12-04 「재경부, 중국산 아연도금강판 잠정덤핑관세 부과 3개월 연장」으로 '관련 보도 있음'
                odd = [u for u, unless in unlike_of(c).items() if u in title and not any(e in title for e in unless)]
                if rank and odd:
                    why, rank = f"제목에 회사·낱말({', '.join((t_hits or x_hits)[:3])})이 있으나 '{odd[0]}' — 같은 품목의 다른 단계 기사일 수 있음", 0
                key = a.get("url") or a.get("title")
                if key not in evidence or evidence[key]["rank"] < rank:
                    evidence[key] = {"title": a.get("title", "")[:160], "url": a.get("url"), "date": a.get("date"),
                                     "channel": ch, "why": why, "rank": rank, **title_numbers(a.get("title", ""), c)}
                continue
            if lawsuit:
                observed=case_numbers(text)
                # Same issuer, date and generic case name cannot identify a
                # lawsuit. An article can cover multiple cases; require this
                # case's number or named plaintiff in its actual snippet.
                exact=bool(expected & observed)
                party_match=bool(plaintiff and company_in_text(plaintiff,text))
                # 12-20: 상고·항소 제기 공시는 원고가 계열 법인(고려아연 신주발행무효 상고의 '유한회사 와이피씨' — 기사는 '영풍')이라
                # 원고 이름이 기사에 잘 안 나온다. 사건 이름과 상고·항소가 제목에 함께 있으면 같은 사건 후보로 본다
                title_now = event_text(a.get("title", ""))
                appeal_match = (appeal_case and all(any(w in title_now for w in alts.get(t, [t])) for t in terms[:2]))
                if observed and not exact:
                    continue
                if not exact and not party_match and not appeal_match:
                    if any(w in text for w in ("소송","판결","기각","승소")):
                        ambiguous_case=True
                    continue
            def has(t, where):
                where = event_text(where)
                return any(w in where for w in alts.get(t, [t]))
            # Numbers alone are never evidence of the same event. Preserve
            # related coverage for human review even without period/unit proof.
            term_hits = [t for t in terms if has(t, text)]
            # 12-18: 화제성 특허 — 특허 기사는 기술을 다른 말로 풀어 쓴다(공개 「로봇 타스크 제어」 ↔ 12-16 경쟁지 「기아, '작업마다 스스로
            # 행동계획 바꾸는 로봇' 기술 특허 출원」). 제목에 '특허'와 앞 기술 낱말(로봇)이 있으면 관련 보도로 본다(같은 특허인지는 미확정)
            # 12-20 05:15 심사: '로봇 관절용 토크 센서'(앞 낱말 토크, 화제 낱말 로봇)가 다른 특허 단독 「기아, '작업마다 스스로 행동계획
            # 바꾸는 로봇' 기술 특허 출원」(로봇 타스크 제어)으로 관련 보도 — 화제 낱말(로봇)은 회사의 여러 특허에 걸치는 넓은 낱말이라,
            # 그 낱말이 앞 낱말일 때만 혼자 근거가 된다. 둘째 낱말이 화제 낱말이면 앞 낱말(토크)이 제목에 있어야 한다
            topic = str((c.get("buzz") or {}).get("topic") or "")
            patent_hit = bool(c.get("buzz")) and "특허" in a.get("title", "") and any(
                has(t, a.get("title", "")) for i, t in enumerate(terms[:2]) if i == 0 or t != topic)
            related = (lawsuit and (exact or party_match or appeal_match)) or len(term_hits) >= 2 or (key_term and has(key_term, a.get("title", ""))) or patent_hit
            if not related:
                continue
            unit = re.sub(r"\s+", "", c.get("unit") or "")
            period = c.get("period") or ""
            num_hits = [f for f in c["numbers"] if re.search(
                r"(?<![\d,.])" + re.escape(f) + r"\s*" + re.escape(unit) + r"(?![A-Za-z0-9])", text)] if unit else []
            # Require an explicit reporting period and multiple event terms.
            # Approximate money conversions in num_forms are search hints only.
            specific = [t for t in term_hits if t not in {"투자", "공장", "생산", "수주", "계약", "매출", "수출", "판매", "증설", "변압기"}]
            same_context = (len(term_hits) >= 2 and specific and period and period in text
                            and unit not in ("백만원", "백만 원"))
            if lawsuit:
                why,rank=("사건번호 일치 — 기사 원문 최종 확인 필요" if exact else "원고 일치 — 사건번호·거래 대상 추가 확인 필요" if party_match
                          else f"제목에 사건 이름·{terms[1]} — 사건번호·원고 추가 확인 필요"),1
            elif num_hits and same_context:
                why, rank = f"같은 수치·단위·기간 및 사건 낱말({', '.join(num_hits[:2])}; {period}) — 동일 사건 최종 확인 필요", 2
            elif patent_hit and len(term_hits) < 2:
                why, rank = f"제목에 '특허'·기술 낱말({', '.join([t for t in terms[:2] if has(t, a.get('title', ''))][:2])}) — 같은 특허인지 미확정", 1
            else:
                why, rank = f"낱말({', '.join(term_hits[:3])}) — 동일 사건 미확정", 1
            # 12-20: 사업보고서 수치 단서(DART_METRIC)·수치 변화는 사업장·품목 낱말이 기사 본문에만 있고 제목에도 없고 수치도 없으면
            # 같은 변화 기사로 보지 않는다(본문에만 — 약한 근거). 12-20 03:13 심사: 금호석유화학 '운송/서비스' 6757→8402가 자회사 석탄
            # 붕괴 사고 기사(본문 '운송·서비스')로, LS일렉트릭 '부산/…HVDC' 3590억→7374억이 회장 경영 기사(본문 '부산'·'HVDC')로 '관련 보도 있음'
            metric = c.get("source") == "DART_METRIC" or c.get("kind") == "수치"
            # 12-20 04:15 심사: LS일렉트릭 '생산능력 (LS이모빌리티솔루션 / 전력 / 청주 / EV-Relay)'가 표 이름·부문 낱말(생산능력·전력)만 겹친
            # 「구자균 LS일렉트릭 회장의 '북미 승부수'…전력기기 호황」으로 '관련 보도 있음' — 사업장·품목 낱말이 하나도 없으면 제목 낱말이 있어도 약한 근거
            specific_hits = [t for t in term_hits if t not in METRIC_GENERIC]
            if rank and metric and not lawsuit and not patent_hit \
                    and (not any(has(t, a.get("title", "")) for t in terms) or not specific_hits) \
                    and not any(re.search(r"(?<![\d,.])" + re.escape(f) + r"(?!\d)", text)
                                for f in list(c.get("numbers") or []) + list(c.get("ratios") or [])):
                why, rank = (f"본문에만 낱말({', '.join(term_hits[:3])}) — 제목에 사업 낱말·기사에 수치 없음, 같은 변화 기사일 가능성 낮음" if specific_hits
                             else f"표 이름·부문 낱말({', '.join(term_hits[:3])})만 겹침 — 사업장·품목 낱말·수치 없음, 같은 변화 기사일 가능성 낮음"), 0
            # 12-20 05:01 심사: 기아 '로봇 관절용 토크 센서' 공개가 소식 모음 기사(제목 「기아·제네시스·보스턴다이나믹스, 잇단 성과…」, 본문에만
            # G80 '토크'·아틀라스 '로봇')로 '관련 보도 있음' — 특허는 기술 낱말이 제목에 하나도 없으면(제목 '특허' 근거도 없으면) 약한 근거
            if rank and c.get("kind") == "특허" and not patent_hit and not any(has(t, a.get("title", "")) for t in terms):
                why, rank = f"본문에만 기술 낱말({', '.join(term_hits[:3])}) — 제목에 기술 낱말 없음, 같은 특허 기사일 가능성 낮음", 0
            must = [m for m in c.get("must") or [] if m]
            if rank and must and not patent_hit and not any(m in must_text(text) for m in must):
                # 같은 법의 다른 의원 개정안 기사(10-31 운영: 박덕흠 전기사업법 개정안 ↔ 박성훈 개정안 기사)
                why, rank = f"낱말({', '.join(term_hits[:3])})은 겹치나 {'·'.join(must[:3])} 없음 — 다른 건 기사일 수 있음", 0
            key = article_key(a.get("url")) or a.get("title")
            if key not in evidence or evidence[key]["rank"] < rank:
                evidence[key] = {"title": a.get("title", "")[:160], "url": a.get("url"), "date": a.get("date"),
                                 "channel": ch, "why": why, "rank": rank, **title_numbers(a.get("title", ""), c)}
    # 같은 등급 안에서는 항목 날짜(레이더 항목 since, 공시 게시·접수일) 이후 기사를 먼저(먼저 난 순), 그 전 기사는 최근 순.
    # 365일 창의 단서 심사에서 몇 달 전 다른 사건 기사가 앞을 채워 이번 공시 기사가 잘리던 것(10-31 운영: 영풍 장세환 거래계획 —
    # 10-29 페로타임즈 기사 대신 3~4월 지분 공시 기사 3건이 보였다).
    anchor = anchor_day(c)

    def order(e):
        d = article_day(e.get("date"))
        same = 0 if (e.get("numbers") or {}).get("found") else 1   # 같은 등급 안에서 제목 숫자가 항목과 같은 기사 먼저
        if not d:
            return (-e["rank"], 2, same, 0)
        if anchor and d < anchor:
            return (-e["rank"], 1, same, -d.toordinal())
        return (-e["rank"], 0, same, d.toordinal())
    ev = sorted(evidence.values(), key=order)
    web_ok = any(channels.get(k, {}).get("status") == "ok" for k in ("bing", "google"))
    naver_ok = channels.get("naver", {}).get("status") == "ok"
    if any(e["rank"] == 2 for e in ev):
        verdict = "같은 수치 선행"
    elif any(e["rank"] >= 1 for e in ev):
        verdict = "관련 보도 있음"
    elif naver_ok and web_ok and not invalid_dates and not ambiguous_case:
        verdict = "미보도 후보"
    else:
        verdict = "미확인"
    # 12-20: 판정에 안 센 약한 근거(rank 0)는 표시해 둔다 — '앞선 기사만' 판단이 이 기사 날짜로 막히지 않게
    out = [{**{k: v for k, v in e.items() if k != "rank"}, **({"weak": True} if not e["rank"] else {})} for e in ev[:5]]
    if verdict == "미보도 후보" and earlier:
        out += earlier_coverage(c, earlier)
    return verdict, out


EARLIER_DAYS = 120
# 사업보고서 수치 표의 표 이름·부문 낱말 — 이것만 겹친 기사는 같은 사업장·품목 변화의 근거가 아니다(12-20)
METRIC_GENERIC = {"생산능력", "생산실적", "가동률", "생산", "전력", "매출", "판매", "공장"}


def earlier_coverage(c, earlier, limit=2):
    """항목 날짜(since)보다 앞선 기사 중 제목에 회사·사건 낱말이 함께 있는 것 — 판정에는 안 세고 맥락으로만 붙인다.
    10-31 운영: 울주 '#2ASU O2 COMPRESSOR ROOM 토건공사' 안전점검 공고(10-30)는 창(10-27~) 안에 기사가 없어 미보도 후보가 맞지만,
    산소공장 증설 자체는 10-20 전자신문 「고려아연, 산소공장 증설 발주 87% 완료」로 보도됐다 — 같은 사업의 후속 절차일 수 있다."""
    generic = set(c.get("generic") or [])
    alts = c.get("alts") or {}
    words = [t for t in c["terms"] if t not in generic]
    must = [m for m in c.get("must") or [] if m]
    seen, out = set(), []
    for ch, day, a in sorted(earlier, key=lambda x: x[1], reverse=True):
        title, text = a.get("title", ""), f"{a.get('title', '')} {a.get('text', '')}"
        key = a.get("url") or title
        if key in seen or not company_in_title(c["company"], title, text):
            continue
        hits = [t for t in words if any(w in event_text(title) for w in alts.get(t, [t]))]
        if not hits or (must and not any(m in must_text(text) for m in must)):
            continue
        seen.add(key)
        out.append({"title": title[:160], "url": a.get("url"), "date": a.get("date"), "channel": ch, "before": True,
                    "why": f"항목 날짜보다 앞선 기사({', '.join(hits[:2])}) — 판정에 안 셈, 같은 사업의 앞선 보도일 수 있음"})
        if len(out) >= limit:
            break
    return out


# 근거 기사 제목의 숫자(세율·금액·규모)가 레이더 항목 글에도 있는지(11-09) — 판정은 바꾸지 않고 근거 줄에만 붙인다.
# 숫자까지 같으면 같은 사건일 가능성이 높고(강관 관보 '현대제철 4.20%' ↔ 「美, 현대제철 강관 반덤핑 4.20% 확정」), 다르면 다른 건일 수 있다.
# 항목 글의 '(직전 최종 …·예비 …)'는 앞 단계 숫자라 뺀다 — 예비 판정 기사(4.19%)를 이번 최종 기사로 읽지 않게.
PRIOR_STAGE = re.compile(r"\((?:직전|예비)[^)]*\)")


def title_numbers(title, c):
    item = PRIOR_STAGE.sub(" ", str(c.get("title") or ""))
    art, found, comparable = same_numbers(title, item)
    if not art or not comparable:
        return {}   # 기사 제목에 숫자가 없거나 항목 글에 같은 단위 숫자가 없으면 아무것도 안 붙임
    return {"numbers": {"article": art, "found": found}}


def merge_channel(rs):
    """질의 여러 개의 한 채널 결과를 하나로(상태는 하나라도 실패면 실패, 글은 주소로 겹침 뺌)."""
    if len(rs) == 1:
        return rs[0]
    out = dict(rs[-1])
    seen, items = set(), []
    for r in rs:
        for a in r.get("items") or []:
            k = a.get("url") or a.get("link") or a.get("title")
            if k not in seen:
                seen.add(k)
                items.append(a)
    out["items"] = items
    bad = [r for r in rs if r.get("status") != "ok"]
    if bad:
        out["status"], out["error"] = bad[0].get("status"), bad[0].get("error")
    return out


def screen(cands, *, now, get=None, sleep=time.sleep):
    out = []
    for c in cands:
        qs = queries(c)
        channels = {"naver": {"status": "ok", "items": []}, "bing": {}, "google": {}}
        n_status, via = [], None
        for q in qs:
            r = naver(q, get=get)
            n_status.append(r["status"])
            via = r.get("via") or via
            channels["naver"]["items"] += r["items"]
            sleep(0.12)
        channels["naver"]["status"] = ("ok" if all(s == "ok" for s in n_status)
                                       else "not_configured" if "not_configured" in n_status else "failed")
        if via:
            channels["naver"]["via"] = via
        # 빙·구글은 마지막 질의만 — 같은 품목 다른 이름이 둘이면 그 두 질의 모두(11-19)
        web = [q for q in qs if any(e in q for e in (c.get("either") or [])[:2])][-2:] if len(c.get("either") or []) > 1 else []
        web = web if len(web) > 1 else qs[-1:]
        channels["bing"] = merge_channel([bing(q, get=get, sleep=sleep) for q in web])
        sleep(0.3)
        channels["google"] = google_channel(web, get=get)
        if not GOOGLE_OFF:
            sleep(0.3)
        verdict, evidence = judge(c, channels, now=now)
        early = earlier_only(c, evidence) if verdict == "관련 보도 있음" else None
        if promote_earlier(c, early):
            verdict, early = "미보도 후보", {**early, "promoted": True}
            evidence = [e if e.get("weak") else {**e, "before": True} for e in evidence]
        out.append({**c, "queries": qs, "verdict": verdict, "evidence": evidence, **({"earlierOnly": early} if early else {}),
                    "channels": {k: {"status": v.get("status"), "returned": len(v.get("items", [])),
                                     "invalidDates": sum(article_day(a.get("date")) is None or article_day(a.get("date")) > now.date() for a in v.get("items", [])),
                                     **({"via": v["via"]} if v.get("via") else {}),
                                     **({"error": v["error"]} if v.get("error") else {}),
                                     **({"note": v["note"]} if v.get("note") else {})} for k, v in channels.items()}})
    order = {"미보도 후보": 0, "관련 보도 있음": 1, "미확인": 2, "같은 수치 선행": 3}
    out.sort(key=lambda r: (order[r["verdict"]], -r["strength"]))
    return out


# 정정 중 큰 변경(dart_filing_facts.material)의 보도 대조: 원 공시 기사가 있어도 정정 내용(기간 연장·감액·해지)은 새 사실일 수
# 있다(10-31 운영: 두산에너빌리티 영광 야월 해상풍력 EPC 정정 — 계약기간 종료일 +7개월, 기자가 따로 '야월 해상풍력 두산에너빌리티
# 계약기간'으로 찾아야 했다). 제목에 회사와 변경 낱말, 제목·요약에 그 사업 낱말이 함께 있어야 정정 내용 기사로 센다.
CHANGE_WORDS = {
    "해지": ["해지", "해제", "취소", "무산", "철회", "중단", "파기"],
    "감액": ["감액", "축소", "하향", "삭감", "줄어", "줄여", "줄인", "조정"],
    "증액": ["증액", "확대", "상향", "늘어", "늘려", "늘린", "조정"],
    "연장": ["연장", "연기", "지연", "늘어", "늘려", "미뤄", "변경"],
    # 계획 공시(공정공시)의 일정이 뒤로 가면 기사는 '연장'이 아니라 '연기'로 쓴다(12-23 고려아연 올인원 니켈 양산 2027→2028 —
    # 「…'올인원 니켈 제련소' 양산 또 연기」를 '고려아연 니켈 연장'으로 찾았다)
    "연기": ["연기", "지연", "미뤄", "늦춰", "늦어", "연장", "변경"],
    # 끝 날짜가 비거나 미정이 된 정정(dart_filing_facts '… 미정으로 바뀜')은 기사가 '지연'·'연기'·'불투명'으로 쓴다(12-24 아래 change_word)
    "지연": ["지연", "연기", "미정", "미뤄", "늦어", "늦춰", "불투명", "변경"],
    "완료": ["완료", "마무리", "조기", "앞당"],
    "단축": ["단축", "앞당", "조기", "변경"],
    # 가이던스·전망 같은 계획 공시(공정공시)는 '감액·증액'이 아니라 '하향·상향 조정'으로 쓴다. '축소'는 빼고 —
    # 10-31 운영: 현대차 가이던스 정정의 첫 근거가 「…3분기 영업익 늘었지만 매출 축소」였다(실적 기사).
    "착공": ["착공", "착수", "NTP", "공사 시작", "본격"],
    "하향": ["하향", "낮춰", "낮춘", "낮췄", "줄여", "줄인", "줄였", "조정"],
    "상향": ["상향", "높여", "높인", "높였", "늘려", "늘린", "늘렸", "조정"],
    # 소송·판결로 고친 정정(11-11 영풍 조업정지 취소소송 1심 정정 — 기사 제목은 '승소'·'취소'·'1심')
    "판결": ["판결", "승소", "패소", "1심", "2심", "항소", "기각", "인용", "취소", "집행정지"],
}
PLAN_TYPES = ("공정공시",)
NOT_SUBJECT = {"투자", "공장", "생산", "수주", "계약", "공급계약", "매출", "수출", "판매", "증설", "취득", "변압기"}
MAX_CORRECTION_CHECKS = 6


def change_word(fix, kind=None):
    """큰 변경 목록 → 기사가 쓰는 변경 낱말(해지 > 금액 > 기간). 계획 공시(공정공시)의 금액은 하향·상향. 없으면 None."""
    big = (fix or {}).get("material") or []
    if any("소송·판결" in m for m in big):
        return "판결"
    if any("해지" in m for m in big):
        return "해지"
    for m in big:
        x = re.search(r"([+-])\d+%$", m)
        if x and kind in PLAN_TYPES:
            return "상향" if x.group(1) == "+" else "하향"
        if x:
            return "증액" if x.group(1) == "+" else "감액"
    for m in big:
        x = re.search(r"([+-])\d+개월$", m)
        if x:
            if x.group(1) == "+":
                return "연기" if kind in PLAN_TYPES else "연장"
            return "완료" if "완료" in str(fix.get("reason") or "") else "단축"
    # 12-24 운영: 두산에너빌리티 카자흐스탄 Shymkent 복합화력(1.21조원) 정정 — 계약기간 종료일 2026-12-23 → 미정(발주처와 변경계약 협의 중).
    # 큰 변경은 '계약기간 종료일 미정으로 바뀜'으로 잡혔는데(12-23 #2527 앞) 변경 낱말이 없어 정정 내용 대조를 건너뛰었고, 원 계약 낱말로만 찾아
    # KOTRA 카자흐스탄 산업 정보·재무제표 해설 기사로 '관련 보도 있음'이 됐다. 끝 날짜가 미정이 되면 일정이 밀린 것이라 '지연'으로 찾는다
    if any(m.endswith(" 미정으로 바뀜") for m in big):
        return "지연"
    fixed = [m for m in big if m.endswith(" 확정")]
    if fixed:
        # 12-12: 포스코홀딩스 타법인주식취득 정정(MinPos 지분 30%)의 큰 변경이 '취득예정일자 확정'뿐이었는데 '착공'으로 찾아
        # 「…1조원 투자 마무리」 기사를 못 보고 미보도 후보가 됐다 — 취득·처분·양수도 예정일이 정해진 건 거래 마무리다
        if all("예정일" in m for m in fixed):
            return "완료"
        return "착공"  # 비어 있던 계약기간이 정해짐(착공지시서 수령 등)
    return None  # 계약상대 공개·공시유보 해제: 기사는 상대 이름을 쓴다 — 변경 낱말로 찾지 않는다


SUB_FILING = re.compile(r"자회사의\s*주요경영사항")


def same_filing_aka(cands):
    """지주가 낸 '자회사의 주요경영사항' 공시에, 같은 날 같은 원문 요점(계약명·금액·상대)을 낸 출입처 자회사 이름을 aka로 붙인다.
    12-22 운영: LS 「[기재정정]단일판매ㆍ공급계약체결(자회사의 주요경영사항)」(Widow Hill BESS 계약기간 연장)이 'LS지주 영국'으로만
    찾아 근거가 ETF·물가 기사였고, 정정 내용 대조는 「LS일렉트릭, 1217억 영국 ESS 계약 세 번째 연장」을 못 찾아 미보도 후보였다
    — 같은 정정을 낸 엘에스일렉트릭 줄은 같은 기사로 관련 보도 있음. 기사는 자회사 이름으로 쓴다. 붙인 수를 돌려준다."""
    def body(r):   # 비율 칸(매출액·자기자본 대비)은 지주·자회사 기준이 달라 뺀다
        return {k: str(v or "").strip() for k, v in ((r.get("filing") or {}).get("facts") or [])
                if isinstance(k, str) and "대비" not in k and str(v or "").strip()}

    def same(a, b):
        shared = set(a) & set(b)
        return len(shared) >= 2 and all(a[k] == b[k] for k in shared)

    n = 0
    for c in cands:
        facts = body(c)
        if not facts or not SUB_FILING.search(str(c.get("title") or "")):
            continue
        for d in cands:
            if d is c or d.get("company") == c.get("company") or not same(facts, body(d)) \
                    or str(d.get("published") or "") != str(c.get("published") or "") or SUB_FILING.search(str(d.get("title") or "")):
                continue
            c["aka"] = [d["company"], *[k for k in c.get("aka") or [] if k != d["company"]]]
            c["sameFilingAs"] = d["company"]
            n += 1
            break
    return n


def fold_same_day_corrections(cands):
    """같은 회사가 같은 날 같은 공시를 두 번 이상 정정했고 두 정정의 원문 요점이 같으면 접수번호가 늦은 것 하나만 남긴다. 뺀 수를 돌려준다.
    12-24 운영: 고려아연 「[기재정정]주요사항보고서(소송등의제기)」 12-16 정정 2건(오기정정·사건번호 부여, 접수 20261216000001·
    20261216000019)이 원문 요점·보도 대조까지 똑같은 두 줄로 '관련 보도 있음'에 나란히 떴다. 원문 요점이 하나라도 다르면 합치지 않는다."""
    def body(r):
        f = r.get("filing") or {}
        if f.get("error"):
            return None
        got = {k: str(v or "").strip() for k, v in (f.get("facts") or []) if isinstance(k, str) and str(v or "").strip()}
        return got if len(got) >= 2 else None

    def rcp(r):
        m = re.search(r"rcpNo=(\d{14})", str(r.get("url") or ""))
        return m.group(1) if m else ""

    keep, dropped = {}, 0
    for c in cands:
        name = re.search(r"\[기재정정\]\s*([^—·]+)", str(c.get("title") or ""))   # 단서 제목 앞뒤 꾸밈(' · ', '— 변경 항목 대조 필요')은 뺀다
        facts = body(c)
        if not name or not facts or not rcp(c):
            continue
        k = (c.get("company"), str(c.get("published") or "")[:10], re.sub(r"\s+", "", name.group(1)), tuple(sorted(facts.items())))
        keep.setdefault(k, []).append(c)
    drop = set()
    for group in keep.values():
        if len(group) < 2:
            continue
        group.sort(key=rcp)
        last = group[-1]
        last["sameDayCorrections"] = len(group)
        for c in group[:-1]:
            drop.add(id(c))
            dropped += 1
    if drop:
        cands[:] = [c for c in cands if id(c) not in drop]
    return dropped


def correction_check_of(c):
    """정정 내용 보도 대조용 후보(심사 함수에 그대로 넣는다). 큰 변경·사업 낱말이 없으면 None."""
    fix = (c.get("filing") or {}).get("correction")
    word = change_word(fix, (c.get("filing") or {}).get("type"))
    subject = [t for t in (c.get("terms") or [])[:3] if t not in NOT_SUBJECT and t not in CHANGE_WORDS][:2]
    since = article_day(c.get("published")) or article_day(filed_on(c.get("url")))
    if not word or not subject or not since:
        return None
    who = c.get("sameFilingAs") or c["company"]   # 지주의 '자회사의 주요경영사항'은 기사가 쓰는 자회사 이름으로 찾는다(same_filing_aka)
    qs = [f"{who} {' '.join(subject)}", f"{who} {subject[-1]} {word}"]
    own = c.get("alts") or {}
    return {"id": c["id"], "company": c["company"], **({"aka": c["aka"]} if c.get("aka") else {}), "title": c.get("title", ""), "kind": c.get("kind"), "terms": [word],
            "alts": {word: CHANGE_WORDS[word], **{t: own[t] for t in subject if own.get(t)}}, "strict": True, "must": subject, "generic": [], "names": [], "numbers": [],
            "unit": "", "since": since.isoformat(), "queries": qs}


def check_corrections(rows, *, now, get=None, sleep=time.sleep, limit=MAX_CORRECTION_CHECKS):
    """정정 중 큰 변경이 있는데 원 공시 대조가 '관련 보도 있음'인 후보만 정정 내용으로 한 번 더 찾는다. (rows, 대조 수)"""
    n = 0
    for r in rows:
        if n >= limit or r.get("verdict") == "미보도 후보":
            continue
        cc = correction_check_of(r)
        if not cc:
            continue
        n += 1
        channels = {"naver": {"status": "ok", "items": []}}
        for q in cc["queries"]:
            got = naver(q, get=get)
            if got["status"] != "ok":
                channels["naver"]["status"] = got["status"]
            channels["naver"]["items"] += got["items"]
            sleep(0.12)
        channels["bing"] = bing(cc["queries"][-1], get=get, sleep=sleep)
        sleep(0.3)
        channels["google"] = google_channel(cc["queries"][-1:], get=get)
        if not GOOGLE_OFF:
            sleep(0.3)
        verdict, evidence = judge(cc, channels, now=now)
        # 같은 등급 안에서는 제목에 사업 낱말까지 있는 기사를 앞에(요약에만 있는 기사는 다른 각도일 수 있다)
        evidence.sort(key=lambda e: (bool(e.get("before")) or "동일 사건 미확정" not in str(e.get("why") or ""),
                                     not any(any(w in str(e.get("title") or "") for w in cc["alts"].get(m, [m])) for m in cc["must"])))
        r["correctionCheck"] = {"word": cc["terms"][0], "subject": cc["must"], "since": cc["since"], "queries": cc["queries"],
                                "verdict": verdict, "evidence": evidence[:3],
                                "channels": {k: v.get("status") for k, v in channels.items()}}
    return rows, n


SEEN_KEEP_DAYS = 60     # 목록에서 빠진 후보의 처음 심사 시각을 이만큼 기억한다
SEEN_CAP = 3000


def _remembered(prev):
    """이전 결과가 기억하는 처음 심사 시각 {id: firstSeen} — 직전 후보 목록 + 그 전부터 이어 온 기억(firstSeenById)."""
    out = {}
    for k, v in (prev.get("firstSeenById") or {}).items():
        first = v[0] if isinstance(v, list) and v else v
        if isinstance(k, str) and isinstance(first, str) and first:
            out[k] = first
    for c in prev.get("candidates") or []:
        if not isinstance(c, dict) or not c.get("id"):
            continue
        first = c.get("firstSeen") or prev.get("generatedAt")
        if first and (c["id"] not in out or str(first) < out[c["id"]]):
            out[c["id"]] = first
    return out


def carry_first_seen(rows, previous, now):
    """후보마다 처음 심사한 시각을 남긴다 — radar_today는 이 시각이 최근인 후보만 '새 항목'으로 센다(10-30: 10-07·10-12 특허 후보가
    판정 전까지 매일 A에 다시 올라옴). 이전 결과에 시각이 없으면 이전 실행 시각을 쓴다.
    12-18: 직전 실행 목록만 보면 한 번 빠졌다 돌아온 후보가 '처음 본 것'이 됐다 — 07:10 실행은 DART 원문이 모두 연결 오류라 원문 제목이
    필요한 후보를 심사에서 뺐고(apply_body_titles), 다음 실행에 돌아온 11-13·11-16 단서가 오늘의 레이더 24시간 A·B에 새 항목으로 올랐다.
    그래서 이전 결과의 기억(firstSeenById, 60일)도 본다."""
    prev = previous if isinstance(previous, dict) else {}
    seen = _remembered(prev)
    stamp = now.isoformat(timespec="seconds")
    for r in rows:
        r["firstSeen"] = seen.get(r.get("id")) or stamp
    return rows


def first_seen_memory(rows, previous, now, *, keep_days=SEEN_KEEP_DAYS, cap=SEEN_CAP):
    """다음 실행에 넘길 기억 {id: [처음 심사, 마지막으로 목록에 있던 실행]} — 목록에 없는 채 keep_days가 지나면 지운다."""
    prev = previous if isinstance(previous, dict) else {}
    stamp = now.isoformat(timespec="seconds")
    cut = (now - dt.timedelta(days=keep_days)).isoformat(timespec="seconds")
    mem = {}
    for k, v in (prev.get("firstSeenById") or {}).items():
        if isinstance(v, list) and len(v) == 2 and all(isinstance(x, str) for x in v) and v[1] >= cut:
            mem[k] = list(v)
    last = prev.get("generatedAt") or stamp
    for c in (prev.get("candidates") or []) if last >= cut else []:
        if isinstance(c, dict) and c.get("id") and c.get("firstSeen"):
            old = mem.get(c["id"])
            mem[c["id"]] = [min(c["firstSeen"], old[0]) if old else c["firstSeen"], max(last, old[1]) if old else last]
    for r in rows:
        if r.get("id") and r.get("firstSeen"):
            old = mem.get(r["id"])
            mem[r["id"]] = [min(r["firstSeen"], old[0]) if old else r["firstSeen"], stamp]
    if len(mem) > cap:
        mem = dict(sorted(mem.items(), key=lambda kv: kv[1][1], reverse=True)[:cap])
    return mem


DART_NET_FAIL = re.compile(r"원문 조회 실패\((?:URLError|TimeoutError|timeout|ConnectTimeout|ConnectionError|ReadTimeout|"
                           r"RemoteDisconnected|ConnectionResetError|ConnectionRefusedError|IncompleteRead)\)")


def dart_outage(filings):
    """DART 원문 읽기가 하나도 안 되고 3건 이상이 모두 연결 오류면 {'source','down','of'} — 러너 쪽 접속 장애로 본다.
    12-18 07:10 실행: 원문 9건 모두 URLError(20분 뒤 07:30 Auto Desk에선 DART 정상) — 다음 칸 15:10까지 아침 내내 원문 요점이 비었다.
    저장본에 이 표시가 있으면 Cloudflare가 20분~3시간 뒤 한 번 다시 요청한다(cloudflare/gh_runs.mjs RERUN_ON_OUTAGE).
    키 오류·ZIP 아님 같은 다른 실패가 섞이면 표시하지 않는다(다시 해도 같다)."""
    errs = [str(x.get("error") or "") for x in filings if isinstance(x, dict) and x.get("error")]
    read = sum(1 for x in filings if isinstance(x, dict) and x.get("facts") is not None and not x.get("error"))
    net = [e for e in errs if DART_NET_FAIL.search(e)]
    if read or len(net) < 3 or len(net) != len(errs):
        return None
    return {"source": "DART 원문", "down": len(net), "of": len(filings)}


def report(rows, *, now, inputs):
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in ("미보도 후보", "관련 보도 있음", "같은 수치 선행", "미확인")}
    return {"schema": SCHEMA, "generatedAt": now.isoformat(timespec="seconds"), "inputs": inputs,
            "counts": counts, "earlierOnly": sum(1 for r in rows if r.get("earlierOnly") and not r["earlierOnly"].get("promoted")),
            "promotedEarlier": sum(1 for r in rows if (r.get("earlierOnly") or {}).get("promoted")), "windowDays": WINDOW_DAYS, "candidates": rows,
            "rules": ["미보도 후보는 검색 범위(네이버 뉴스 API·빙 최근 365일, 질의 2개 — 구글 뉴스는 12-18부터 끔) 안에서 못 찾았다는 뜻이다. 단독 판정이 아니다.",
                      "화제성 특허(〔화제성: …〕)는 공개일 뒤 기사만 대조한다. 다른 낱말로 쓴 기사(예: '타스크' 대신 '행동계획')는 못 찾을 수 있다 — news_check로 낱말을 바꿔 다시 볼 것.",
                      "관련 보도 있음은 회사명+낱말이 겹친 기사. 같은 사건·같은 각도인지는 열어 봐야 한다.",
                      "같은 수치 선행은 기업·사건 낱말·수치 단위·기간이 함께 일치한 기사. 동일 사건인지는 원문 확인 전 미확정이다.",
                      "미확인은 채널 실패·미설정 또는 기사 날짜 오류. 0건이 아니다. 최종 단독 판단은 기자가 한다."],
            "confirmedScoops": 0}


def push(doc, token, *, post=None):
    import private_store
    return private_store.put("scoop-screen", doc, token, post=post)


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description="단독 후보 자동 심사(결과는 기자 전용 저장소로만)")
    ap.add_argument("--limit", type=int, default=MAX_CANDIDATES)
    ap.add_argument("--out", help="로컬 확인용 파일(공개 저장소에 커밋하지 않는다)")
    ap.add_argument("--dry-run", action="store_true", help="검색 없이 후보·질의만 만든다")
    a = ap.parse_args()
    now = now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token and not a.dry_run:
        import private_store
        try:
            previous = private_store.get("scoop-screen", token)
        except private_store.StoreError:
            previous = None  # cannot tell — run; first-seen times start now
        if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and private_store.late_scheduled_duplicate(previous, now):
            return
    clues, stats = load(ROOT / "tools/clues.json") or {}, load(ROOT / "tools/stats.json") or {}
    cands = select(clues, stats, now=now, limit=a.limit)
    inputs = {"cluesGeneratedAt": clues.get("generatedAt"), "statsGeneratedAt": stats.get("generatedAt"),
              "selected": len(cands)}
    if a.dry_run:
        for c in cands:
            print(c["company"], "|", queries(c) if c["terms"] else "(원문 공시 제목을 읽은 뒤 질의)", "|", c["numbers"][:4])
        return
    dart_key = os.environ.get("DART_API_KEY", "").strip()
    outage = None
    if dart_key:
        # Original filing facts and same-company prior comparison for DART leads that could reach the reporter.
        import requests
        import dart_filing_facts
        from dart_lineage import zip_documents
        # Fetch identity before any news query. A generic lawsuit title is
        # never enough to certify either prior reporting or its absence.
        # 원문 제목·계약명이 있어야 심사할 수 있는 후보(bodyTitle)는 소송 다음으로 먼저 읽는다(예산 40건)
        targets = sorted(cands, key=lambda r: (not is_lawsuit(r), not r.get("bodyTitle")))
        dart_filing_facts.enrich(targets, dart_key, dart_filing_facts.load_corp_codes(), fetch_documents=zip_documents, get=requests.get)
        for c in cands:
            better=lawsuit_terms(c) or holder_terms(c) or stake_terms(c) or asset_terms(c)
            if better:
                c["terms"],c["alts"]=better
        inputs["lawsuitIdentityRead"] = sum(bool(case_identity(c)[0]) for c in cands if is_lawsuit(c))
        got = [r["filing"] for r in cands if r.get("filing")]
        inputs["filingFacts"] = {"read": sum(1 for x in got if x.get("facts") is not None and not x.get("error")),
                                 "routine": sum(1 for x in got if x.get("routine")), "failed": sum(1 for x in got if x.get("error"))}
        print(f"::notice title=scoop-screen-filings::DART 원문 요점 {inputs['filingFacts']['read']}건 · 일상 {inputs['filingFacts']['routine']}건 · 실패 {inputs['filingFacts']['failed']}건")
        outage = dart_outage(got)
        if outage:
            print(f"::warning title=scoop-screen-outage::DART 원문 {outage['down']}건 모두 연결 오류 — 러너 쪽 접속 장애로 보고 Cloudflare가 20분 뒤 한 번 다시 요청")
    else:
        print("::warning title=scoop-screen-filings::DART_API_KEY 미설정 — 원문 요점·직전 비교 생략")
    inputs["sameFilingAka"] = same_filing_aka(cands)
    inputs["sameDayCorrectionsFolded"] = fold_same_day_corrections(cands)
    cands, inputs["bodyTitles"] = apply_body_titles(cands)
    b = inputs["bodyTitles"]
    if any(b.values()):
        print(f"::notice title=scoop-screen-body-titles::형식 공시명 후보 원문 제목 읽음 {b['read']} · 형식 공시라 뺌 {b['procedural']}"
              f" · 원문 제목 못 읽어 심사 안 함(미확인) {b['unread']}")
    rows = carry_first_seen(screen(cands, now=now), previous, now)
    rows, inputs["correctionChecks"] = check_corrections(rows, now=now)
    if inputs["correctionChecks"]:
        print(f"::notice title=scoop-screen-corrections::정정 중 큰 변경 {inputs['correctionChecks']}건 정정 내용으로 다시 대조")
    doc = report(rows, now=now, inputs=inputs)
    doc["firstSeenById"] = first_seen_memory(rows, previous, now)
    if outage:
        doc["networkOutage"] = outage
    if a.out:
        Path(a.out).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    ch = {k: sum(1 for r in rows if r["channels"][k]["status"] == "ok") for k in ("naver", "bing", "google")}
    ch_line = (f" · 채널 정상 naver {ch['naver']}/{len(rows)} bing {ch['bing']}/{len(rows)} "
               + ("google 끔(robots.txt)" if GOOGLE_OFF else f"google {ch['google']}/{len(rows)}"))
    if google_note():
        print(f"::warning title=scoop-screen-google::{google_note()}")
    if bing_note():
        print(f"::warning title=scoop-screen-bing::{bing_note()}")
    # Public log: counts only — never titles, companies or queries.
    print(f"::notice title=scoop-screen::후보 {len(rows)} · " + " · ".join(f"{k} {v}" for k, v in doc["counts"].items()) + ch_line)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not token:
        print("::warning title=scoop-screen-push::MCP_ACCESS_TOKEN 미설정 — 결과를 기자 전용 저장소로 보내지 않음(공개 저장소에도 쓰지 않음)")
        return
    import private_store
    status = push(doc, token)
    print(f"::notice title=scoop-screen-push::기자 전용 저장소 전송 HTTP {status}")
    if status == 404:
        print(f"::warning title=scoop-screen-push-token::토큰 거부 가능성 — {private_store.token_shape(private_store.normalize_token(token))}. GitHub Secret MCP_ACCESS_TOKEN이 Cloudflare 값과 같아야 함")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
