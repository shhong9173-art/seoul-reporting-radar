"""타사 공시 속 출입처 — 출입처가 아닌 회사의 DART 공시에 출입처가 거래상대·계약상대로 적힌 것(기자 전용 저장소 dart-counterparty).

- 왜: 「LG화학 대산 BPA 국도화학에 매각」(10-08·10-22 경쟁지 [단독])은 출입처 공시가 아니라 상대 회사(국도화학)의 '영업양수 결정
  (종속회사의 주요경영사항)'에 나왔다(10-26 접수, 「1. 양수영업 ㈜LG화학 대산 BPA 생산 및 판매 사업일체 … 3. 양수가액(원) 78,437,000,000」).
  출입처 공시 감시(dart_beat_monitor)는 이런 타사 공시를 보지 않는다.
- 원천: OpenDART 공시검색(list.json, 시장 전체 — 주요사항보고 B·거래소공시 I, 최근 2일)에서 종류 낱말(양수·양도·취득·처분·합병·분할·
  영업·공급계약·생산중단·투자판단)로 거른 뒤 원문(document.xml) 앞부분을 읽는다. 11-03 탐침 144~146: 10월 한 달 거른 공시 중
  에스트래픽 [기재정정] 영업양수결정의 「거래상대방 회사명(성명) 엘에스일렉트릭 주식회사 … 총 양수대금 74,536,000,000원」,
  국도화학 위 공시를 잡았다(2일치 60건은 0건 — 드물다).
- 판정: 양수·양도·취득·처분·합병·분할·영업 공시는 원문 앞 4,000자(서식 본문)에 출입처 이름이 나오면, 공급계약은 '계약상대' 칸
  (dart_contract_tables) 또는 그 낱말 뒤 200자에 나오면, 생산중단은 앞 4,000자 어디든. 출입처 자신의 공시는 뺀다(출입처 공시 감시 몫).
  같은 그룹 계열사의 공시(현대글로비스↔현대차 등)는 그룹 내 거래라 참고(C).
- 등급: 자산·영업·지분 거래 상대 A, 공급계약 해지 A, 영업정지 공시에 이름 A, 공급계약 500억원 이상 A·그 미만 B, 생산중단(출입처 언급)·투자판단 B.
- 첫 실행은 기준선. 결과는 기자 전용 저장소로만. 공개 로그는 건수만. 조회 실패는 0건이 아니라 미확인.
"""
from __future__ import annotations

import datetime as dt
import html
import io
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "dart_counterparty/v1"
LIST_API = "https://opendart.fss.or.kr/api/list.json"
DOC_API = "https://opendart.fss.or.kr/api/document.xml"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; counterparty filings)"}
DAYS = 2
MAX_PAGES = 20         # 유형별 최대 쪽(100건씩)
DOC_BUDGET = 80        # 한 실행에 여는 원문 수
PAUSE = 0.6
KEEP_DAYS = 120
SEEN_DAYS = 7
# 11-27 운영: 후보 24건 중 16건이 실행마다 'DART 014 파일 없음' — 원문 API가 내주지 않는 공시는 다시 불러도 같다.
# 같은 접수번호가 NO_DOC_TRIES번(다른 실행) 파일 없음이면 더 부르지 않고, 제목·링크를 '원문을 못 읽은 공시'로 남긴다(거래상대 판정 못 함 — 미확인)
NO_DOC_TRIES = 3
# 세 번 '파일 없음'이어도 첫 '파일 없음'에서 이만큼 지나야 그만 부른다 — 11-30 11:02~11:15 코드 머지 push 실행 네 번이 25분 안에 돌아
# 그날 아침 새 공시 4건(현대건설·HDC·IPARK현대산업개발·디바이스)이 아직 원문이 안 나온 채 '세 번'을 채워 제목만 남았다(정규 실행은 3시간 간격)
# 11-30 20:15 GitHub 탐침: 그날 접수한 DART 전자공시(00 계열, 예: 현대모비스 대량보유 20261130001504)는 저녁에도 'DART 014 파일 없음',
# 거래소 공시(80 계열)는 받힘. 16:50 원문 대기 55건 → 19:50 71건, 그사이 읽힌 것 0건(#1277 lateRead) — 6시간이면 오전 접수분이 그날 오후
# 세 번째 실행(10:50→13:50→16:50)에 제목만 남는다. 수시 임원 공시(kr_exec_market)와 같게 하루
NO_DOC_SPAN_H = 24
# 첨부만 고친 정정([첨부정정]·[첨부추가]): 원문 API가 본문 파일을 주지 않는다 — 11-27~11-30 '세 번 파일 없음'으로 그만 부른 공시 5건이
# 모두 [첨부정정]이었고, 그동안 실행마다 '공시 원문 일부 실패'(5회 연속)가 수집 상태 맨 위에 떴다. 본문은 원 공시에 있으니 첫 '파일 없음'에서
# 바로 제목만 남긴다(거래상대 판정 못 함, 미확인 — 원 공시로 확인)
ATTACH_ONLY = re.compile(r"^\s*\[\s*첨부(?:정정|추가)\s*\]")
UNREADABLE_DAYS = 14
HEAD = 4000            # 서식 본문(앞부분)
# 공시 서식 표지의 연락처 줄(작성책임자·전화·홈페이지) — 발췌 앞머리가 여기 걸리면 그 뒤부터 보인다
COVER_TAIL = re.compile(r"\(\s*전\s*화\s*\)\s*[\d()\s-]{6,}|\(\s*홈\s*페\s*이\s*지\s*\)\s*\S+|\(\s*(?:직\s*책|성\s*명)\s*\)\s*\S+|작\s*성\s*책\s*임\s*자\s*:?")
BIG_CONTRACT = 50_000_000_000

# 출입처 한국어 법인 이름(어디서든 볼 때) — 계열사가 붙는 이름은 뒤를 막는다
# 12-20 kr_signals(counterparty): SGC E&C 「[기재정정]단일판매ㆍ공급계약체결」(20261130901061 — 계약상대 OCI TOKUYAMA SEMICONDUCTOR
# MATERIALS, OCI홀딩스·도쿠야마의 말레이시아 합작사)이 '→ OCI'로 떴다. OCI(주)가 아니라 OCI홀딩스 쪽이고 OCI홀딩스는 따로 없었다 —
# 홀딩스·말레이시아 자회사(OCI TerraSus·OCI TOKUYAMA)는 OCI홀딩스로 적는다
BEAT_KO = [
    ("현대차", r"현대자동차(?!써비스|정비|판매|부품|증권|해상|그룹)"), ("기아", r"기아\s*(?:주식회사|㈜|\(주\))|기아자동차|(?:주식회사|㈜|\(주\))\s*기아(?![가-힣])"),
    ("현대모비스", r"현대모비스"), ("현대위아", r"현대위아"), ("HL만도", r"(?:에이치엘|HL)\s?만도"), ("한국GM", r"한국지엠(?!디)"),
    ("KG모빌리티", r"(?:케이지|KG)\s?모빌리티"), ("르노코리아", r"르노코리아"), ("한국타이어", r"한국타이어앤테크놀로지"), ("넥센타이어", r"넥센타이어"),
    ("금호타이어", r"금호타이어"), ("포스코홀딩스", r"포스코홀딩스|POSCO\s?(?:홀딩스|Holdings)"), ("포스코", r"포스코(?![가-힣A-Za-z])|\bPOSCO\b(?!\s?(?:홀딩스|Holdings|퓨처엠|Future|인터내셔널|International|이앤씨|E&C|DX))"), ("현대제철", r"현대제철"),
    ("KG스틸", r"(?:케이지|KG)\s?스틸"), ("세아제강", r"세아제강(?!지주)"), ("세아홀딩스", r"세아홀딩스"), ("동국제강", r"동국제강"), ("동국씨엠", r"동국씨엠"),
    ("고려아연", r"고려아연"), ("영풍", r"(?:주식회사\s*|㈜\s*|\(주\)\s*)영풍(?![가-힣])|영풍\s*(?:주식회사|㈜|\(주\))"),
    ("HD현대일렉트릭", r"(?:HD|에이치디)\s?현대일렉트릭"), ("LS일렉트릭", r"(?:LS|엘에스)\s?(?:일렉트릭|ELECTRIC)"), ("대한전선", r"대한전선"),
    ("LS전선", r"(?:LS|엘에스)\s?전선"), ("LS MnM", r"(?:LS|엘에스)\s?(?:MnM|엠앤엠)"), ("두산에너빌리티", r"두산에너빌리티"),
    ("GS칼텍스", r"(?:GS|지에스)\s?칼텍스"), ("한화솔루션", r"한화솔루션"), ("OCI홀딩스", r"오씨아이\s?(?:홀딩스|테라서스)|\bOCI\s?(?:홀딩스|Holdings|TOKUYAMA|TerraSus|테라서스)"),
    ("OCI", r"오씨아이(?!\s?(?:홀딩스|테라서스))|\bOCI\b(?!\s?(?:홀딩스|Holdings|TOKUYAMA|TerraSus|테라서스))"),
    ("태광", r"태광산업"), ("동성케미칼", r"동성케미칼"), ("DL케미칼", r"(?:DL|디엘)\s?케미칼"), ("LG화학", r"(?:LG|엘지)\s?화학"),
    ("롯데케미칼", r"롯데케미칼"), ("금호석유화학", r"금호석유화학"), ("S-OIL", r"에쓰-?오일|S-?OIL"),
    ("SK이노베이션", r"(?:SK|에스케이)\s?이노베이션"), ("HD현대오일뱅크", r"현대오일뱅크"),
    ("솔루스첨단소재", r"솔루스첨단소재"),   # 12-20 기자 명시
]
# DART 회사명은 영문 섞인 이름(S-Oil·POSCO홀딩스·LS ELECTRIC)이라 대소문자를 가리지 않는다(11-03 탐침 147: 출입처 자신의 실적 공시가 걸렸다)
BEAT_RX = [(k, re.compile(v, re.I)) for k, v in BEAT_KO]
# 계약상대 칸에선 '기아'처럼 짧은 이름도 그 회사다
LOOSE = {"기아": re.compile(r"기아(?![가-힣])")}
# 같은 그룹(계열사가 출입처와 거래한 공시는 그룹 내 거래 — 참고)
GROUP = {"현대차": r"^(?:현대|기아|에이치엘|HL)", "기아": r"^(?:현대|기아)", "현대모비스": r"^(?:현대|기아)", "현대위아": r"^(?:현대|기아)",
         "현대제철": r"^(?:현대|기아)", "포스코": r"^포스코", "포스코홀딩스": r"^포스코", "LS일렉트릭": r"^(?:LS|엘에스)", "LS전선": r"^(?:LS|엘에스)",
         "LS MnM": r"^(?:LS|엘에스)", "GS칼텍스": r"^(?:GS|지에스)", "한화솔루션": r"^한화", "LG화학": r"^(?:LG|엘지)", "롯데케미칼": r"^롯데",
         "SK이노베이션": r"^(?:SK|에스케이)", "HD현대일렉트릭": r"^(?:HD|에이치디)", "HD현대오일뱅크": r"^(?:HD|에이치디)", "두산에너빌리티": r"^두산",
         "세아제강": r"^세아", "세아홀딩스": r"^세아", "동국제강": r"^동국", "동국씨엠": r"^동국", "고려아연": r"^(?:고려|영풍)", "영풍": r"^(?:영풍|고려아연)",
         "KG스틸": r"^(?:KG|케이지)", "KG모빌리티": r"^(?:KG|케이지)", "금호석유화학": r"^금호", "OCI": r"^(?:OCI|오씨아이)", "OCI홀딩스": r"^(?:OCI|오씨아이)", "DL케미칼": r"^(?:DL|디엘)",
         "태광": r"^(?:태광|흥국)"}
KIND = re.compile(r"단일판매|공급계약|생산중단|양수|양도|취득|처분|합병|분할|영업정지|투자판단")
DEAL = re.compile(r"양수|양도|취득|처분|합병|분할")
LABEL = re.compile(r"계약\s*상대|거래\s*상대|상대방|양수인|양도인|매수인|매도인|발행회사|고객사|납품처|발주처")
PARTY = re.compile(r"거래\s*상대방\s*(?:회사명\s*\(\s*성명\s*\)|회사명|성명)")
# 12-19 kr_signals(counterparty): 한국내화 「주요사항보고서(영업정지)」(20261217000378 — 「현대제철이 고로 조업 축로 용역거래를 2026년 12월 31일을
# 기점으로 더 이상 연장하지 않고 종료하기로 결정함」)이 '→ 현대제철 · 자산·영업·지분 거래 상대'로 떴다. 영업정지는 양수도가 아니다 —
# 출입처가 거래를 끊어 공시 회사가 그 영업을 멈춘 것이라 공급계약 해지와 같은 무게(A)로 두고, 이름만 바르게 적는다
# 12-19 kr_signals(counterparty): DL 「타법인주식및출자증권취득결정(자회사의 주요경영사항)」(20261210800995 — 「1. 발행회사 회사명 여천NCC(주)」,
# 한화솔루션은 13번 기타 칸의 「한화솔루션(주)도 현금 및 이전대상 사업을 여천NCC(주)에 출자하며」에만)이 '→ 한화솔루션 · 자산·영업·지분 거래 상대'로
# 떴다. 주식 취득·처분 서식엔 거래상대방 칸이 없어 '발행회사 회사명' 칸을 본다 — 출입처면 그 회사 지분 거래(맨 앞), 다른 회사이고 출입처가
# 판 쪽(양도인·매도인·'~로부터')이나 합작 상대로도 안 적혔으면 본문에 이름만 나온 것
STAKE = re.compile(r"주식.*(?:취득|처분)|(?:취득|처분).*주식")
ISSUER = re.compile(r"발행\s*회사\s*회사명")
SELLER = re.compile(r"양도인|매도인|로부터|에게서|합작")
ISSUER_ROLE = "거래 공시 본문에 이름(발행회사는 다른 회사)"
SUSPEND = re.compile(r"영업\s*정지")
SUSPEND_ROLE = "영업정지 공시에 이름(사유 확인)"
SKIP_KIND = re.compile(r"전환사채|신주인수권|교환사채|자기주식|자기사채|기업설명회|투자유의|조회공시|임원|최대주주등소유주식|실적|배당|주주총회|감사보고서")



def subject_josa(word):
    """주격 조사 '이'·'가'를 앞 글자 받침으로 고른다(11-23 단독 데스크: '두산에너빌리티이(가) 공급계약 상대'). 한글이 아니면 '이(가)' 그대로."""
    w = str(word or "").rstrip()
    if not w or not ("가" <= w[-1] <= "힣"):
        return f"{w}이(가)"
    return w + ("이" if (ord(w[-1]) - 0xAC00) % 28 else "가")

def beats_in(text, loose=False):
    out = []
    for k, rx in BEAT_RX:
        if (rx.search(text or "") or (loose and k in LOOSE and LOOSE[k].search(text or ""))) and k not in out:
            out.append(k)
    return out


def plain(markup):
    t = re.sub(r"(?is)<(style|script)[^>]*>.*?</\1>", " ", markup or "")
    t = re.sub(r"\.xforms[^{]*\{[^}]*\}", " ", t)   # 서식 CSS가 태그 밖에 남는 공시가 있다
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def decode(b):
    for enc in ("utf-8", "euc-kr", "cp949"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", "replace")


# OpenDART 오류 코드(공개 개발 안내) — 원문 읽기 실패 사유를 건수와 함께 적는다
DART_STATUS = {"013": "조회 자료 없음", "014": "파일 없음", "020": "요청 제한 초과", "100": "요청 값 오류", "101": "부적절한 접근", "800": "시스템 점검", "900": "정의 안 된 오류"}


class DocError(RuntimeError):
    """원문 ZIP이 아닌 응답 — reason은 'DART 014 파일 없음'·'HTTP 503'처럼 공개 응답 코드만(키·본문 없음)."""
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def doc_error_reason(status_code, data):
    """원문 API가 ZIP 대신 돌려준 응답 → 사유 낱말. 11-27 운영: 후보 29건 중 23건이 '원문 ZIP 아님'으로만 적혀 원인을 알 수 없었다."""
    if status_code and status_code != 200:
        return f"HTTP {status_code}"
    head = bytes(data or b"")[:2000].decode("utf-8", "replace")
    code = None
    try:
        code = str((json.loads(head) or {}).get("status") or "") or None
    except (ValueError, AttributeError):
        m = re.search(r"<status>\s*(\d{3})\s*</status>", head)
        code = m.group(1) if m else None
    if code:
        return f"DART {code} {DART_STATUS.get(code, '')}".strip()
    return "ZIP 아닌 응답" if head.strip() else "빈 응답"


def documents(get, key, rcept):
    r = get(DOC_API, params={"crtfc_key": key, "rcept_no": rcept}, headers=UA, timeout=40)
    data = r.content
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise DocError(doc_error_reason(getattr(r, "status_code", 200), data))
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist()[:40]:
            if info.filename.lower().endswith((".xml", ".htm", ".html")) and info.file_size < 20_000_000:
                out.append(decode(z.read(info)))
    return out


def judge(filing, docs):
    """(출입처 목록, 역할, 맥락, 금액) — 해당 없으면 None."""
    from dart_contract_tables import extract_contract_terms
    name = filing["report_nm"]
    text = " ".join(plain(d) for d in docs)
    head = text[:HEAD]
    if "공급계약" in name or "단일판매" in name:
        terms = extract_contract_terms(docs).get("fields", {})
        party = str(terms.get("counterparty") or "")
        found = beats_in(party, loose=True)
        ctx = party
        if not found and not party:   # 계약상대 칸을 읽었는데 출입처가 아니면 거기서 끝(회사 소개의 '주요 고객' 같은 이름은 안 센다)
            for m in LABEL.finditer(head):
                hit = beats_in(head[m.end(): m.end() + 200], loose=True)
                if hit:
                    found, ctx = hit, head[m.start(): m.end() + 160]
                    break
        if not found:
            return None
        digits = re.sub(r"[^\d]", "", str(terms.get("contract_amount") or ""))
        amount = int(digits) if digits else None
        subject = terms.get("contract_subject") or ""
        return found, "공급계약 해지 상대" if "해지" in name else "공급계약 상대", (f"계약상대 {party}" if party else ctx)[:200] + (f" · 계약명 {subject}" if subject else ""), amount
    found = beats_in(head)
    if not found:
        return None
    # 12-12: '거래상대방 회사명(성명)' 칸이 있으면 그 칸의 회사를 맨 앞에 — 출입처 이름 표 순서로 고르면 여천NCC의 DL케미칼 PE 사업 영업양수
    # (20261211000375, 거래상대방 DL케미칼(주))가 본문 '향후 회사구조개편' 문장에 먼저 나오는 '한화솔루션이 거래 상대'로 떴다.
    # 칸을 읽었는데 출입처가 아니면(여천NCC 등) 본문에 이름만 나온 것 — 거래 상대라고 하지 않는다
    party_named = None
    pm = PARTY.search(head)
    if pm and DEAL.search(name):
        seg = re.split(r"자본금|주요\s*사업|본점|회사와의", head[pm.end(): pm.end() + 80])[0]
        if seg.strip():
            party_named = beats_in(seg, loose=True)
            found = party_named + [k for k in found if k not in party_named]
    im = ISSUER.search(head) if party_named is None and STAKE.search(name) else None
    issuer_other = False
    if im:
        seg = re.split(r"국적|대표자|자본금", head[im.end(): im.end() + 80])[0]
        if seg.strip():
            issuer = beats_in(seg, loose=True)
            found = issuer + [k for k in found if k not in issuer]
            issuer_other = not issuer and not any(
                SELLER.search(head[max(0, x.start() - 40): x.end() + 40])
                for k, rx in BEAT_RX if k in found for x in rx.finditer(head))
    m = next(rx.search(head) for k, rx in BEAT_RX if k == found[0]) or LOOSE[found[0]].search(head)
    lead = head[max(0, m.start() - 120): m.start()]
    cover = list(COVER_TAIL.finditer(lead))
    if cover:   # 12-23: 여천NCC 영업양수 발췌가 표지 '(전 화) (02) 6370-5360 …' 연락처로 시작했다 — 표지 끝 뒤부터
        lead = lead[cover[-1].end():]
    ctx = lead + head[m.start(): m.end() + 140]
    role = ("생산중단 공시에 이름" if "생산중단" in name else "투자판단 공시에 이름" if "투자판단" in name
            else SUSPEND_ROLE if SUSPEND.search(name) and not DEAL.search(name)
            else "거래 공시 본문에 이름(거래상대방은 다른 회사)" if party_named == [] else ISSUER_ROLE if issuer_other
            else "자산·영업·지분 거래 상대")
    amt = re.search(r"(?:양수|양도|취득|처분)\s*(?:가액|금액|대금)[^0-9]{0,30}([\d,]{6,})", head)
    return found, role, ctx, int(amt.group(1).replace(",", "")) if amt else None


CORRECTION = re.compile(r"정정")


def correction_of(filing, docs):
    """정정 공시면 (한 줄, 정정 표) — 정정 표를 못 읽으면 ('정정 — 바뀐 항목 표 못 읽음(원문 확인)', None). 정정이 아니면 (None, None).
    12-01 운영: SGC E&C [기재정정]단일판매ㆍ공급계약(20261130901061, 계약상대 OCI TOKUYAMA SEMICONDUCTOR MATERIALS)이 '금액 약 1,287억원'으로만
    A에 떴다 — 정정 표에는 계약금액 총액 101,433,466,057 → 128,764,176,527(+26.9%), 말레이시아 법인 계약분 1,082억 → 1,895억이 있었다."""
    if not CORRECTION.search(filing.get("report_nm") or ""):
        return None, None
    from dart_filing_facts import correction, correction_short
    try:
        fix = correction(docs)
    except Exception:  # noqa: BLE001 — 정정 표를 못 읽어도 거래상대 판정은 그대로
        fix = None
    if not fix:
        return "정정 — 바뀐 항목 표 못 읽음(원문 확인)", None
    big = fix.get("material") or []
    return (correction_short(fix) + (f" · 큰 변경: {', '.join(big)}" if big else " · 큰 변경 없음(금액 ±10%·기간 90일 미만)"))[:300], fix


REDO_DAYS = 30        # 12-01: 사흘 → 30일 — kr_signals 거래상대 목록(30일)의 옛 정정(11-24 한전기술 → 두산에너빌리티 '계약기간 연장')도 정정 줄을
REDO_MAX = 4          # 한 실행 원문 다시 읽기 한도(가장 최근 접수부터)
REDO_KEEP_TIER_DAYS = 3   # 접수 사흘 안 항목은 이미 오늘의 레이더·알림에 나갔다 — 등급은 그대로, 그보다 오래된 항목만 다시 매긴다


def redo_corrections(known, events, now, *, get, key, sleep):
    """정정 줄(12-01 #1308)을 붙이기 전에 저장된 정정 공시 — 접수 30일 안 A·B면 원문을 한 번 다시 읽어 정정 줄을 붙인다(알림 글에도).
    접수 사흘 안 항목은 등급을 다시 매기지 않는다(이미 나간 항목). 그보다 오래된 항목은 새 항목과 같은 규칙(큰 변경 없는 정정은
    한 단계 내림)으로 다시 매긴다 — 레이더 창은 지났고 kr_signals 거래상대 목록에만 남아 있다. 원문을 못 받으면 다음 실행에 다시. 고친 수를 돌려준다."""
    since = (now - dt.timedelta(days=REDO_DAYS)).strftime("%Y%m%d")
    keep_tier = (now - dt.timedelta(days=REDO_KEEP_TIER_DAYS)).strftime("%Y%m%d")
    todo = sorted((r for r in known.values() if r.get("tier") in ("A", "B") and "correction" not in r and not r.get("correctionTried")
                   and CORRECTION.search(r.get("report") or "") and not ATTACH_ONLY.search(r.get("report") or "") and str(r.get("date") or "") >= since),
                  key=lambda r: str(r.get("date") or ""), reverse=True)
    n = 0
    for r in todo[:REDO_MAX]:
        sleep(PAUSE)
        try:
            docs = documents(get, key, r["rceptNo"])
        except Exception:  # noqa: BLE001 — 다음 실행에 다시
            continue
        note, fix = correction_of({"report_nm": r["report"]}, docs)
        r["correctionTried"] = True
        if not note:
            continue
        r["correction"] = note
        lower = None
        if fix is not None and not fix.get("material") and str(r.get("date") or "") < keep_tier:
            lower = {"A": "B", "B": "C"}[r["tier"]]
            r.update(retiered=r["tier"], tier=lower)
        for e in events:
            if e.get("id") == r["id"] and note not in str(e.get("text") or ""):
                e["text"] = str(e["text"]).replace(" · 원문 「", f" · {note} · 원문 「", 1)
            if e.get("id") == r["id"] and lower:
                e["tier"] = lower
        n += 1
    return n


PARTY_ROLE = "자산·영업·지분 거래 상대"


def redo_parties(known, events, now, *, get, key, sleep):
    """'거래상대방 회사명(성명)' 칸을 먼저 보는 규칙(12-12) 전에 저장된 거래 공시 — 접수 30일 안 '자산·영업·지분 거래 상대' 항목은
    원문을 한 번 다시 읽어 출입처·역할을 지금 규칙으로 다시 정한다(알림 글에도). 12-19 04:30 kr_signals(counterparty): 여천NCC 영업양수
    (20261211000375, 거래상대방 DL케미칼(주))가 여전히 '→ 한화솔루션(외 DL케미칼·롯데케미칼) · 자산·영업·지분 거래 상대'로, DL의 영업양도결정
    (20261210800991, 거래상대방 여천NCC)도 '자산·영업·지분 거래 상대'로 남아 있었다 — 저장된 항목은 다시 판정하지 않았기 때문.
    등급은 정정 다시 읽기와 같이 접수 사흘 안이면 그대로, 그보다 오래된 항목만 새 역할로 다시 매긴다. 원문을 못 받으면 다음 실행에 다시."""
    since = (now - dt.timedelta(days=REDO_DAYS)).strftime("%Y%m%d")
    keep_tier = (now - dt.timedelta(days=REDO_KEEP_TIER_DAYS)).strftime("%Y%m%d")
    todo = sorted((r for r in known.values() if r.get("role") == PARTY_ROLE and r.get("rceptNo")
                   and (not r.get("partyRead") or (STAKE.search(r.get("report") or "") and not r.get("issuerRead")))
                   and not ATTACH_ONLY.search(r.get("report") or "") and str(r.get("date") or "") >= since),
                  key=lambda r: str(r.get("date") or ""), reverse=True)
    n = 0
    for r in todo[:REDO_MAX]:
        sleep(PAUSE)
        try:
            docs = documents(get, key, r["rceptNo"])
        except Exception:  # noqa: BLE001 — 다음 실행에 다시
            continue
        r["partyRead"] = True
        if STAKE.search(r.get("report") or ""):
            r["issuerRead"] = True   # 발행회사 칸 규칙(12-19) 뒤 한 번 더 — 그 전에 읽힌 주식 취득·처분 공시도 다시 본다
        res = judge({"report_nm": r.get("report") or "", "corp_name": r.get("filer") or ""}, docs)
        if not res:
            continue
        found, role, ctx, _ = res
        if found[0] == r.get("company") and role == r.get("role"):
            continue
        old = f" — {subject_josa(r.get('company'))} {r.get('role')}"
        same = bool(GROUP.get(found[0]) and re.search(GROUP[found[0]], re.sub(r"^(?:주식회사|㈜|\(주\))\s*", "", r.get("filer") or "")))
        tier = r.get("tier")
        if str(r.get("date") or "") < keep_tier:
            tier = tier_of(role, r.get("amount"), same)
            if tier in ("A", "B") and "큰 변경 없음" in str(r.get("correction") or ""):
                tier = {"A": "B", "B": "C"}[tier]
        r.update(company=found[0], others=found[1:], role=role, context=re.sub(r"\s+", " ", ctx)[:260], sameGroup=same,
                 reparty={"company": r.get("company"), "role": r.get("role"), "tier": r.get("tier")}, tier=tier)
        for e in events:
            if e.get("id") != r["id"]:
                continue
            e.update(company=found[0], kind=f"타사 공시 · {role}", tier=tier)
            e["text"] = str(e.get("text") or "").replace(old, f" — {subject_josa(found[0])} {role}", 1)
        n += 1
    return n


def relabel_suspensions(known, events):
    """영업정지 역할(12-19) 전에 저장된 영업정지 공시 — '자산·영업·지분 거래 상대'로 남은 항목의 역할 이름만 고친다(알림 글에도).
    역할은 공시 제목만으로 정해지고 등급은 같은 A라 원문을 다시 읽지 않는다. 고친 수를 돌려준다."""
    n = 0
    for r in known.values():
        rep = r.get("report") or ""
        if r.get("role") != PARTY_ROLE or not SUSPEND.search(rep) or DEAL.search(rep):
            continue
        old = f" — {subject_josa(r.get('company'))} {PARTY_ROLE}"
        r["role"] = SUSPEND_ROLE
        for e in events:
            if e.get("id") == r.get("id"):
                e["kind"] = f"타사 공시 · {SUSPEND_ROLE}"
                e["text"] = str(e.get("text") or "").replace(old, f" — {subject_josa(r.get('company'))} {SUSPEND_ROLE}", 1)
        n += 1
    return n


def tidy_covers(known, events):
    """12-23 규칙(#2438) 전에 저장된 발췌가 공시 표지 연락처('화) (02) 6370 - 5300 (홈페이지) … (전 화) …')로 시작하면 그 뒤부터로 고친다
    (알림 글의 '원문 「…」'도). 발췌 첫머리 25자 안에서 표지가 시작하고 앞 140자 안에서 끝날 때만 고친다. 고친 수를 돌려준다."""
    n = 0
    for r in known.values():
        ctx = str(r.get("context") or "")
        hits = list(COVER_TAIL.finditer(ctx[:140]))
        ends = [m.end() for m in hits]
        if not hits or hits[0].start() > 25 or len(ctx) - ends[-1] < 40:   # 발췌가 표지로 시작할 때만(본문 뒤쪽 연락처는 두기)
            continue
        new = ctx[ends[-1]:].lstrip()
        for e in events:
            if e.get("id") == r.get("id"):
                e["text"] = str(e.get("text") or "").replace(f"원문 「{ctx[:200]}」", f"원문 「{new[:200]}」", 1)
        r["context"] = new
        n += 1
    return n


def tier_of(role, amount, same_group):
    if same_group:
        return "C"
    if role in ("자산·영업·지분 거래 상대", "공급계약 해지 상대", SUSPEND_ROLE):
        return "A"
    if role == "공급계약 상대":
        return "A" if (amount or 0) >= BIG_CONTRACT else "B"
    return "B"


def eok(n):
    if not n:
        return ""
    jo, rest = divmod(int(n) // 100_000_000, 10_000)
    return f"약 {jo}조{rest}억원" if jo else f"약 {rest:,}억원"


HOLIDAYS_FILE = Path(__file__).resolve().parent.parent / "data" / "kr_holidays.json"


def rest_window(now, holidays=None):
    """공시검색 창(어제·오늘, KST)에 평일 업무 시간이 없는 실행: 토·일·공휴일, 또는 쉬는 날 다음 날 08시 전.
    이런 실행의 목록·원문 줄 수는 조용한 0 감시(screen.mjs returnedWatch)에 세지 않는다(restDay). 11-23 radar_today '형식 변경 의심 2곳' —
    토요일 03:52 늦은 예약 실행(목록 190·새 후보 0)과 월요일 02:54·03:34 push 실행(목록 1)이 평일 줄 수와 견줘졌다."""
    if holidays is None:
        try:
            holidays = frozenset(json.loads(HOLIDAYS_FILE.read_text(encoding="utf-8")).get("dates") or [])
        except (OSError, ValueError):
            holidays = frozenset()
    k = now.astimezone(KST) if now.tzinfo else now
    off = lambda d: d.weekday() >= 5 or d.strftime("%Y-%m-%d") in holidays  # noqa: E731
    return off(k) or (k.hour < 8 and off(k - dt.timedelta(days=1)))


def _age_h(iso, now):
    try:
        t = dt.datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return 0.0
    if t.tzinfo is None:
        t = t.replace(tzinfo=KST)
    return (now - t).total_seconds() / 3600


def _when(iso):
    try:
        t = dt.datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=KST)


def window_start(now, holidays=None):
    """공시검색 창 시작일: 어제(DAYS-1일 전)와 바로 앞 평일 중 이른 날. 11-30(월) 10:50·11:02·11:10 실행: 창이 일·월이라 목록이
    18~23줄(금요일 실행 476줄) — '형식 변경 의심(급감)'으로 떴고, 금요일 마지막 실행(19:50) 뒤 공시는 월요일 창에 없었다.
    이미 연 공시는 seen으로 다시 열지 않는다."""
    if holidays is None:
        try:
            holidays = frozenset(json.loads(HOLIDAYS_FILE.read_text(encoding="utf-8")).get("dates") or [])
        except (OSError, ValueError):
            holidays = frozenset()
    k = (now.astimezone(KST) if now.tzinfo else now).date()
    day = k - dt.timedelta(days=1)
    for _ in range(14):
        if not (day.weekday() >= 5 or day.isoformat() in holidays):
            break
        day -= dt.timedelta(days=1)
    return min(k - dt.timedelta(days=DAYS - 1), day)


def list_filings(get, sleep, key, now, holidays=None):
    bgn = window_start(now, holidays).strftime("%Y%m%d")
    end = now.date().strftime("%Y%m%d")
    rows, errors = [], []
    for ty in ("B", "I"):
        page = 1
        while True:
            try:
                r = get(LIST_API, params={"crtfc_key": key, "bgn_de": bgn, "end_de": end, "pblntf_ty": ty, "page_no": page, "page_count": 100},
                        headers=UA, timeout=40).json()
            except Exception as e:  # noqa: BLE001
                errors.append(f"{ty}{page}:{type(e).__name__}")
                break
            if r.get("status") == "013":   # 조회된 데이터 없음 — 정상 0건
                break
            if r.get("status") != "000":
                errors.append(f"{ty}:{r.get('status')}")
                break
            rows += r.get("list") or []
            if page >= int(r.get("total_page") or 1):
                break
            if page >= MAX_PAGES:
                errors.append(f"{ty}: {MAX_PAGES}쪽 상한")
                break
            page += 1
            sleep(PAUSE)
    return rows, errors


def run(now, previous=None, *, key=None, get=None, sleep=time.sleep, holidays=None):
    if get is None:
        import requests
        get = requests.get
    key = key if key is not None else os.environ.get("DART_API_KEY", "").strip()
    prev = previous if isinstance(previous, dict) and previous.get("schema") == SCHEMA else {}
    stamp = now.isoformat(timespec="seconds")
    if not key:
        return {**prev, "schema": SCHEMA, "generatedAt": stamp, "status": "failed",
                "checks": [{"source": "OpenDART 공시검색", "status": "not_configured", "error": "DART_API_KEY 미설정"}]}
    seen_from = (now - dt.timedelta(days=SEEN_DAYS)).strftime("%Y%m%d")
    seen = {k: v for k, v in (prev.get("seen") or {}).items() if str(v) >= seen_from}
    known = {x["id"]: x for x in prev.get("items") or [] if isinstance(x, dict) and x.get("id")}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict)]
    fails = {k: v for k, v in (prev.get("docFails") or {}).items() if isinstance(v, dict) and str(v.get("date") or "") >= seen_from}
    unread_from = (now - dt.timedelta(days=UNREADABLE_DAYS)).strftime("%Y%m%d")
    unreadable = [u for u in prev.get("unreadable") or [] if isinstance(u, dict) and str(u.get("date") or "") >= unread_from]
    # 시간 조건 전 기록(firstAt 없음)이나 지금 기준(NO_DOC_SPAN_H)보다 일찍 그만 부른 기록(11-30 6시간 규칙): 하루 안이면
    # (첨부정정·창에서 빠짐 제외) 한 번 되살려 다시 본다
    revive = [u for u in unreadable if not u.get("left") and not u.get("attachOnly") and not ATTACH_ONLY.search(str(u.get("report") or ""))
              and (_age_h(u.get("at"), now) < 24 if not u.get("firstAt") else _age_h(u.get("firstAt"), _when(u.get("at")) or now) < NO_DOC_SPAN_H)]
    for u in revive:
        unreadable.remove(u)
        seen.pop(str(u.get("rceptNo")), None)
    first = not prev.get("baselineAt")
    rows, errors = list_filings(get, sleep, key, now, holidays)
    redone = redo_corrections(known, events, now, get=get, key=key, sleep=sleep)
    tidy_covers(known, events)
    reparty = relabel_suspensions(known, events) + redo_parties(known, events, now, get=get, key=key, sleep=sleep)
    cand = [x for x in rows if KIND.search(x.get("report_nm") or "") and not SKIP_KIND.search(x.get("report_nm") or "")
            and not beats_in(x.get("corp_name") or "") and x.get("rcept_no") not in seen]
    cand.sort(key=lambda x: (0 if DEAL.search(x["report_nm"]) else 1, x["rcept_no"]), reverse=False)
    opened, doc_errors, pending, gave_up, not_ready = 0, 0, max(0, len(cand) - DOC_BUDGET), 0, 0
    reasons = {}
    # '파일 없음' 뒤 이번에 읽힌 공시의 걸린 시간(첫 '파일 없음'부터, 시간) — NO_DOC_SPAN_H를 맞추는 근거(11-30 16:50: 원문 대기 55건)
    lags = []
    for x in cand[:DOC_BUDGET]:
        sleep(PAUSE)
        opened += 1
        rc = x["rcept_no"]
        try:
            docs = documents(get, key, rc)
        except Exception as e:  # noqa: BLE001
            why = getattr(e, "reason", None) or type(e).__name__
            f = fails.get(rc) or {}
            n = (f.get("n") or 0) + 1 if str(why).startswith("DART 014") else 0
            attach_only = bool(n and ATTACH_ONLY.search(x.get("report_nm") or ""))
            first_at = (f.get("firstAt") or stamp) if n else None
            if (n >= NO_DOC_TRIES and _age_h(first_at, now) >= NO_DOC_SPAN_H) or attach_only:
                gave_up += 1
                seen[rc] = x.get("rcept_dt") or now.strftime("%Y%m%d")
                fails.pop(rc, None)
                unreadable.append({"rceptNo": rc, "filer": x.get("corp_name"), "report": re.sub(r"\s+", " ", x.get("report_nm") or "").strip(),
                                   "date": x.get("rcept_dt"), "reason": why, "tries": n, "at": stamp, "firstAt": first_at, **({"attachOnly": True} if attach_only else {}),
                                   "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rc}"})
                continue
            # 'DART 014 파일 없음'(세 번 전)은 실패가 아니라 대기다 — 11-30 10:50·11:02 실행: 월요일 아침 새 공시 후보 5건 중 4건이 014였고,
            # 11-27부터 세 번 '파일 없음'으로 그만 부른 공시는 첨부정정 5건뿐(나머지 014는 뒤 실행에서 읽혔다). 실패로 세면 '공시 원문 —
            # 5회 연속 실패'가 수집 상태 맨 위에 남는다. 다른 실패(HTTP 503·DART 020 등)는 그대로 실패
            if n:
                not_ready += 1
            else:
                doc_errors += 1
                reasons[why] = reasons.get(why, 0) + 1
            fails[rc] = {"n": n, "date": x.get("rcept_dt") or now.strftime("%Y%m%d"), "reason": why, **({"firstAt": first_at} if n else {}),
                         "filer": x.get("corp_name"), "report": re.sub(r"\s+", " ", x.get("report_nm") or "").strip()}
            continue   # 다음 실행에 다시(본 것으로 치지 않음)
        was = fails.pop(rc, None)
        if isinstance(was, dict) and was.get("firstAt") and str(was.get("reason") or "").startswith("DART 014"):
            lags.append(round(_age_h(was["firstAt"], now), 1))
        seen[x["rcept_no"]] = x.get("rcept_dt") or now.strftime("%Y%m%d")
        res = judge(x, docs)
        if not res:
            continue
        found, role, ctx, amount = res
        beat = found[0]
        same = bool(GROUP.get(beat) and re.search(GROUP[beat], re.sub(r"^(?:주식회사|㈜|\(주\))\s*", "", x["corp_name"])))
        tier = tier_of(role, amount, same)
        fix_note, fix = correction_of(x, docs)
        if fix is not None and not fix.get("material") and tier in ("A", "B"):
            tier = {"A": "B", "B": "C"}[tier]   # 이미 낸 계약·거래를 고친 공시인데 큰 변경(금액 ±10%·기간 90일·해지)이 없다
        fid = f"dcp:{x['rcept_no']}"
        rec = {"id": fid, "company": beat, "others": found[1:], "filer": x["corp_name"], "report": re.sub(r"\s+", " ", x["report_nm"]).strip(),
               "rceptNo": x["rcept_no"], "date": x.get("rcept_dt"), "role": role, "context": re.sub(r"\s+", " ", ctx)[:260],
               "amount": amount, "tier": tier, "sameGroup": same, "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={x['rcept_no']}",
               **({"correction": fix_note} if fix_note else {}), "firstSeen": stamp, **({"baseline": True} if first else {}),
               **({"partyRead": True} if role == PARTY_ROLE else {})}
        known[fid] = rec
        if not first and tier in ("A", "B"):
            events.append({"id": fid, "tier": tier, "kind": f"타사 공시 · {role}", "company": beat, "filer": x["corp_name"], "report": rec["report"],
                           "detectedAt": stamp, "url": rec["url"],
                           "text": (f"{x['corp_name']} 공시 「{rec['report']}」({x.get('rcept_dt')}) — {subject_josa(beat)} {role}"
                                    + (f" · 금액 {amount:,}원({eok(amount)})" if amount else "") + (f" · {fix_note}" if fix_note else "")
                                    + f" · 원문 「{rec['context'][:200]}」"
                                    + " · 상대 회사 공시(출입처 공시 아님) — 거래 조건·시점은 원문과 출입처 확인")})
    # 공시검색 창(어제·오늘)에서 빠질 때까지 '파일 없음'이던 공시도 제목만 남긴다 — 금요일 오후 공시는 월요일 창에 없어 세 번을 못 채운다.
    # 목록을 온전히 읽은 실행에서만(목록 실패로 안 보인 공시를 빠졌다고 치지 않는다)
    if not errors:
        listed = {x.get("rcept_no") for x in rows}
        for rc, f in list(fails.items()):
            if rc not in listed and str(f.get("reason") or "").startswith("DART 014") and (f.get("n") or 0) >= 1:
                fails.pop(rc)
                gave_up += 1
                unreadable.append({"rceptNo": rc, "filer": f.get("filer"), "report": f.get("report"), "date": f.get("date"), "reason": f.get("reason"),
                                   "tries": f.get("n"), "at": stamp, "left": True, "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rc}"})
    keep = (now - dt.timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    failed_list = bool(errors) and not rows
    rest = {"restDay": True} if rest_window(now, holidays) else {}
    status = "failed" if failed_list else "partial" if (errors or doc_errors or pending or not_ready) else "complete"
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "baselineAt": prev.get("baselineAt") or stamp,
            "checks": [{"source": "OpenDART 공시검색(시장 전체 B·I)", "status": "failed" if failed_list else "partial" if errors else "ok",
                        "returned": len(rows), **rest, **({"error": "; ".join(errors[:4])} if errors else {})},
                       # 열어 볼 새 후보 공시(종류가 맞고 아직 안 본 것)가 없으면 0줄이 정상이다 — 사유를 적어 '형식 변경 의심'(조용한 0건 감시)에서 빼게 한다
                       # (11-23 radar_today: '공시 원문: 정상 응답인데 0줄, 이전 19·9·20·3줄' — 공시검색 목록은 정상이고 새 후보만 없던 실행)
                       {"source": "공시 원문", "status": "partial" if (doc_errors or pending or not_ready) else "ok", "returned": opened, **rest,
                        **({"note": f"새로 열어 볼 후보 공시 없음(공시검색 {len(rows)}건 중 거래·계약 종류의 새 공시 0건)"} if not cand and not errors else {}),
                        **({"error": f"원문 읽기 실패 {doc_errors}건("
                                     + " · ".join(f"{k} {n}" for k, n in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))[:4]) + ")"} if doc_errors else {}),
                        **({"pending": pending + not_ready} if (pending or not_ready) else {}),
                        **({"notReady": not_ready, "pendingWhy": "DART 원문 API가 아직 파일을 안 줌(파일 없음 — 다음 실행에서 다시, "
                                                                   f"{NO_DOC_TRIES}번째이고 첫 '파일 없음'에서 {NO_DOC_SPAN_H}시간 지나면 제목만 남김)" + (" · 실행당 읽기 한도" if pending else "")}
                           if not_ready else {}),
                        **({"unreadable": gave_up, "note": f"원문 API가 {NO_DOC_TRIES}번(다른 실행) '파일 없음'이거나 그대로 공시검색 창에서 빠진 공시, 첨부만 고친 정정([첨부정정]·[첨부추가] — 본문 파일 없음) {gave_up}건은 더 부르지 않음 — 제목만 남김(거래상대 판정 못 함, 미확인)"}
                           if gave_up else {})}],
            "counts": {"listed": len(rows), "candidates": len(cand), "opened": opened, "matched": sum(1 for x in known.values() if x["firstSeen"] == stamp),
                       **({"reparty": reparty} if reparty else {}),
                       **({"lateRead": len(lags), "lateReadMaxH": max(lags), "lateReadH": sorted(lags)[:20]} if lags else {})},
            "seen": seen,
            "docFails": fails,
            "unreadable": sorted(unreadable, key=lambda u: (str(u.get("date") or ""), str(u.get("rceptNo") or "")), reverse=True)[:60],
            "items": sorted((x for x in known.values() if str(x.get("firstSeen")) >= keep), key=lambda x: str(x.get("date")), reverse=True)[:300],
            "events": sorted((e for e in events if str(e.get("detectedAt")) >= keep), key=lambda e: e["detectedAt"], reverse=True)[:200],
            "rules": ["출입처가 아닌 회사의 공시(양수·양도·취득·처분·합병·분할·영업·공급계약·생산중단)에 출입처가 거래상대·계약상대로 적힌 것. 출입처 자신의 공시는 출입처 공시 감시 몫이라 뺀다.",
                      "자산·영업·지분 거래 상대와 공급계약 해지·영업정지 공시에 이름은 A, 공급계약은 500억원 이상 A·그 밖 B, 생산중단·투자판단 공시에 이름이 나온 것 B, 같은 그룹 계열사 공시는 참고(C).",
                      "상대 회사 공시는 그 회사의 발표다. 출입처 쪽 조건(매각 가격·시점·사유)은 출입처 공시·회사 확인 전 미확인. 이름만 겹친 다른 회사일 수 있어 원문 확인.",
                      "첫 실행은 기준선. 원문 읽기 실패·한 실행 상한(60건)을 넘은 공시는 다음 실행에 다시 본다(미확인).",
                      f"원문 API가 {NO_DOC_TRIES}번(다른 실행) '파일 없음'(DART 014)인 공시는 더 부르지 않고 제목·링크만 남긴다 — 거래상대를 못 본 공시(미확인)."]}


def main():
    import private_store
    now = dt.datetime.now(KST).replace(microsecond=0)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("dart-counterparty", token)
        except private_store.StoreError as e:
            print(f"::warning title=dart-counterparty-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
        if private_store.late_scheduled_duplicate(previous, now, hours=2):
            return
    doc = run(now, previous)
    c = doc.get("counts") or {}
    new = [e for e in doc.get("events") or [] if e["detectedAt"] == doc["generatedAt"]]
    print(f"::notice title=dart-counterparty::상태 {doc['status']} · 목록 {c.get('listed', 0)} · 후보 {c.get('candidates', 0)} · 원문 {c.get('opened', 0)}"
          f" · 출입처 거래상대 {c.get('matched', 0)} · 이번 새 이벤트 {len(new)}"
          + (f" · '파일 없음' 뒤 이번에 읽힘 {c['lateRead']}건(첫 '파일 없음'부터 최대 {c['lateReadMaxH']}시간)" if c.get("lateRead") else ""))
    if not token:
        print("::warning title=dart-counterparty-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        sys.exit("OpenDART 공시검색 실패 — 이전 결과 유지(0 아님)")
    status = private_store.put("dart-counterparty", doc, token)
    print(f"::notice title=dart-counterparty-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
