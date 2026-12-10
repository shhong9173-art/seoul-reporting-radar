"""출입처 출자 영국 법인 상태(12-07) — DART '타법인 출자 현황'의 영국식 법인 이름 → Companies House 회사 상태·서류.
12-10: 이사·회사 비서 선임·사임 등기(AP01·TM01 등 — 이름·선임일)도 본다(인사 감시).
12-10: 정기보고서 종속·관계기업 표에서 소재지가 영국인 법인(정식 이름·간접 보유 포함)도 찾는다 — 출자 현황의 약칭(HMUK 등)을 정식 이름으로.

운영: 경쟁지 [단독] 「현대모비스, 6년 베팅한 英 '엔비직스' 법정관리…'장부가 969억→0원 위기'」를 레이더가 못 봤다(12-06 역추적).
영국 법인의 법정관리(administration)·청산(liquidation)·해산(strike-off)은 Companies House의 회사 상태와 서류(AM01 법정관리인
선임 통지·600 청산인 선임 통지·GAZ1 해산 예고 등)에 먼저 오른다. 출입처 정기보고서의 출자 법인 가운데 영국식 이름(… Ltd·Limited·
PLC·LLP)을 Companies House에서 같은 이름으로 찾고(정규화한 이름이 정확히 같은 법인 1곳만), 그 법인의 상태·최근 서류를 매일 본다.

- DART 출자 목록은 엿새마다 다시 읽는다(최근 3분기·반기·사업보고서 중 먼저 있는 것). 이름이 안 맞은 법인은 30일마다 다시 찾는다.
- 이름 일치 ≠ 같은 법인 확정(동명 법인일 수 있다) — 항목에 '이름 일치'로 적는다.
- 처음 보는 법인은 기준선: 그때 이미 있던 상태·서류는 새 항목이 아니다. 단 14일 안 서류·사건은 새 항목(AGENTS.md).
- 장부가액·지분율은 정기보고서 표 값 그대로(단위는 보고서 표 머리 — API가 단위를 주지 않는다).
- 결과는 기자 전용 저장소(overseas-registry 문서의 investees·investeeEvents)로만. 공개 로그는 건수만.
"""
from __future__ import annotations

import datetime as dt
import re
import time

DART_INV = "https://opendart.fss.or.kr/api/otrCprInvstmntSttus.json"
SITE = "https://find-and-update.company-information.service.gov.uk/company/"
REFRESH_DAYS = 6
RETRY_DAYS = 30
RECENT_DAYS = 14
KEEP_EVENT_DAYS = 120
FILINGS = 15
SEEN_MAX = 60
SEARCH_MAX = 150         # 한 번 실행에 Companies House 이름 찾기 상한(나머지는 다음 실행 — 영국식 이름·단순투자 먼저)
# 12-07 첫 실행: 현대모비스 반기보고서의 엔비직스는 'ENVISICS, INC.'(미국 지주 법인, 지분 15%·장부가액 96,870백만원)였고 법정관리에 들어간
# 곳은 영국 운영 법인 ENVISICS LTD — 영국식 이름만 보면 놓친다. 그래서 모든 영문 출자 법인의 '본이름'(법인 꼬리 뺀 이름)과 정확히 같은
# 영국 법인(본이름 + LTD·LIMITED·PLC·LLP)도 지켜본다(mode 'base' — 자회사·관계사인지는 등기 원문으로 확인). 판이 바뀌면 출자 목록을 곧바로 다시 읽는다.
# 12-10: 3판 — 종속·관계기업 표의 영국 법인(아래 UK_WORDS)·싱가포르 Pte. Ltd. 제외·Tire/Tyre·U.K./UK 같게 비교 — 출자 목록을 곧바로 다시 읽는다.
# 4판(같은 날): 3판 첫 실행(#1604 push)은 작업자 배포가 끝나기 전에 앞쪽 두 출입처(현대차·기아 — 출입처 목록 첫 두 곳)의 표를 읽어 실패했다
# (원문 글자 읽음 33·실패 2 — 현대차 HMUK·제네시스 영국·기아 영국 법인이 빠짐). 한 곳이라도 표 읽기에 실패하면 다음 실행에 출자 목록을 다시 읽는다.
VERSION = 4
REPORT_KO = {"11011": "사업보고서", "11012": "반기보고서", "11013": "1분기보고서", "11014": "3분기보고서"}
# 기자가 쓰는 이름(DART 법인명 → 화면)
SHOW = {"현대자동차": "현대차", "한국타이어앤테크놀로지": "한국타이어", "엘에스일렉트릭": "LS일렉트릭", "S-Oil": "S-OIL", "태광": "태광산업"}
EXTRA_BEATS = ["포스코", "LS전선", "HD현대오일뱅크"]

STATUS_KO = {"active": "정상(active)", "administration": "법정관리(administration)", "liquidation": "청산(liquidation)",
             "receivership": "관리인 관리(receivership)", "voluntary-arrangement": "채무조정(CVA)", "insolvency-proceedings": "도산 절차",
             "dissolved": "해산(dissolved)", "converted-closed": "전환·폐쇄", "closed": "폐쇄", "removed": "삭제", "open": "정상(open)"}
DISTRESS_A = {"administration", "liquidation", "receivership", "voluntary-arrangement", "insolvency-proceedings"}
DISTRESS_B = {"dissolved", "converted-closed", "closed", "removed"}
# Companies House 서류 종류(type) — 법정관리·청산·해산 서류만 본다. (뜻, 등급)
FORMS = {
    "AM01": ("법정관리인(administrator) 선임 통지", "A"),
    "AM02": ("법정관리 회사 상황 보고서(statement of affairs)", "B"),
    "AM03": ("법정관리인 계획서(proposals)", "B"),
    "AM06": ("채권자 결정 결과 통지", "B"),
    "AM07": ("채권자 결정 결과 통지", "B"),
    "AM10": ("법정관리 경과 보고", "C"),
    "AM16": ("법정관리 기간 연장 통지", "C"),
    "AM19": ("법정관리 기간 연장 통지", "C"),
    "AM22": ("법정관리 → 해산 전환 통지", "B"),
    "AM23": ("법정관리 → 채권자 자진 청산 전환 통지", "B"),
    "LIQ01": ("지급 능력 선언(주주 자진 청산 시작)", "B"),
    "LIQ02": ("청산 회사 상황 보고서(채권자 자진 청산)", "A"),
    "LIQ03": ("청산 경과 보고", "C"),
    "LIQ13": ("주주 자진 청산 종결 보고", "B"),
    "LIQ14": ("채권자 자진 청산 종결 보고", "B"),
    "600": ("자진 청산인 선임 통지", "A"),
    "LRESSP": ("청산 특별결의", "A"),
    "LRESEX": ("청산 결의", "A"),
    "LRESC": ("청산 결의", "A"),
    "COCOMP": ("법원 청산 명령", "A"),
    "WU01": ("법원 청산 명령 통지", "A"),
    "WU04": ("법원 청산인 선임 통지", "A"),
    "WU07": ("법원 청산 경과 보고", "C"),
    "REC1": ("관리인(receiver) 선임 통지", "A"),
    "RM01": ("관리인(receiver·manager) 선임 통지", "A"),
    "CVA1": ("채무조정(CVA) 효력 발생 통지", "A"),
    "DS01": ("자진 해산 신청(strike-off)", "B"),
    "DS02": ("자진 해산 신청 철회", "C"),
    "GAZ1": ("해산 예고 관보 1차 공고(강제 해산)", "B"),
    "GAZ1(A)": ("해산 예고 관보 1차 공고(자진 해산)", "B"),
    "GAZ2": ("해산 관보 공고(강제 해산 완료)", "B"),
    "GAZ2(A)": ("해산 관보 공고(자진 해산 완료)", "B"),
    "DISS40": ("강제 해산 절차 중단", "C"),
    "DISS16(SOAS)": ("강제 해산 보류", "C"),
}
WATCH_CATEGORIES = {"insolvency", "liquidation"}
# 12-10: 이사·회사 비서 선임·사임 등기(인사) — 출입처 영국 법인의 법인장·이사 교체 신호(선배 매체 단독 'CJ슈완스 대표 대행' 뒤 인사 감시 넓히기).
# 서류에 이름·선임일(사임일)이 적힌다. 등급: 경영참여 목적이거나 지분 50% 이상인 출자 법인의 이사 = B, 단순투자 법인·회사 비서 = C.
# (뜻, 바뀜, 이사인가)
OFFICER_FORMS = {"AP01": ("이사 선임 등기", "선임", True), "AP02": ("법인 이사 선임 등기", "선임", True), "TM01": ("이사 사임·해임 등기", "사임", True),
                 "AP03": ("회사 비서 선임 등기", "선임", False), "AP04": ("법인 회사 비서 선임 등기", "선임", False), "TM02": ("회사 비서 사임·해임 등기", "사임", False)}
OFFICER_DAYS = 30        # 이미 지켜보던 법인도 접수 30일보다 오래된 임원 서류는 새 항목으로 올리지 않는다(판 바뀜·목록 밀림 대비)
UK_SUFFIX = re.compile(r"\b(?:ltd|limited|plc|llp)$", re.I)
# 아시아·호주·인도식 법인 표기(… Co., Ltd.·Pty Ltd·Private Limited·Sdn Bhd)는 영국 법인이 아니다
# 12-10: 싱가포르 'Pte. Ltd.'도 영국 법인이 아니다(3판 전에는 영국식 이름으로 찾았다)
NOT_UK = re.compile(r"\bpty\b|\bpvt\b|\bpte\b|\bprivate\s+limited\b|\bco\s*\.?\s*,?\s*(?:ltd|limited)\b|\bsdn\b|\bbhd\b|\(pty\)", re.I)
CASE_DATE_KO = {"administration-started-on": "개시", "administration-ended-on": "종료", "wound-up-on": "청산 결의·명령",
                "voluntary-arrangement-started-on": "개시", "voluntary-arrangement-ended-on": "종료", "instrumented-on": "결의",
                "declaration-solvent-on": "지급 능력 선언", "dissolved-on": "해산", "concluded-winding-up-on": "청산 종결",
                "due-to-be-dissolved-on": "해산 예정", "case-end-on": "종결", "petitioned-on": "청산 신청", "ordered-to-wind-up-on": "청산 명령"}
CASE_TYPE_KO = {"administration": "법정관리", "creditors-voluntary-liquidation": "채권자 자진 청산", "members-voluntary-liquidation": "주주 자진 청산",
                "compulsory-liquidation": "법원 청산", "receivership": "관리인 관리", "administrative-receiver": "관리인 관리",
                "corporate-voluntary-arrangement": "채무조정(CVA)", "in-administration": "법정관리"}


def norm_space(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def norm_co(s):
    """회사 이름 비교용: 대문자·기호 없앰·LIMITED→LTD·앞의 THE 뺌."""
    s = str(s or "").upper().replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    s = re.sub(r"\bPUBLIC LIMITED COMPANY\b", "PLC", s)
    s = re.sub(r"\bLIMITED\b", "LTD", s)
    s = re.sub(r"^THE\s+", "", s.strip())
    # 12-10: 정기보고서는 'Tire'·'U.K.', 영국 등기는 'TYRE'·'UK'로 적기도 한다(Hankook Tyre U.K. Ltd. 등) — 같게 본다
    s = re.sub(r"\bU K\b", "UK", s)
    s = re.sub(r"\bTIRE(S?)\b", r"TYRE\1", s)
    return re.sub(r"\s+", " ", s).strip()


def uk_name(raw):
    """출자 법인 이름 칸에서 영국식 법인 이름(… Ltd·Limited·PLC·LLP)만 — 한글·괄호 메모는 뺀다. 아니면 None.
    12-10: 이름 가운데 '(UK)'는 괄호만 푼다('Kumho Tyre (UK) Ltd' → 'Kumho Tyre UK Ltd' — 전에는 'Ltd'만 남았다). 꼬리만 남은 조각은 이름이 아니다."""
    text = re.sub(r"[(（]\s*(U\.?\s?K\.?|England|Scotland|Wales)\s*[)）]", r" \1 ", str(raw or ""), flags=re.I)
    for part in re.split(r"[()（）\[\]]|[가-힣]+", text):
        p = norm_space(part).strip(" ,-·/:;").rstrip(".").strip()
        if (re.search(r"[A-Za-z]{2}", p) and UK_SUFFIX.search(p) and not NOT_UK.search(p)
                and len(re.findall(r"[A-Za-z]", UK_SUFFIX.sub("", p))) >= 3):
            return p
    return None


LEGAL_TAIL = re.compile(r"(?:[\s,]+(?:inc|incorporated|llc|l\.l\.c|ltd|limited|plc|llp|corp|corporation|co|company|gmbh|ag|sa|s\.a|bv|b\.v|nv|n\.v|"
                        r"ab|as|a/s|oy|sas|sarl|srl|spa|s\.p\.a|kg|pte|pty|sdn\s+bhd|bhd|jsc|lp|l\.p|kft|s\.r\.o|zrt|sp\.\s*z\s*o\.o|holdings?)\.?)+$", re.I)
# 펀드·조합·기금 이름은 운영 법인이 아니다(같은 이름 영국 법인을 찾지 않는다)
FUNDISH = re.compile(r"\b(?:fund|partners|capital|ventures?|investments?|investment|equity|lp|l\.p|trust|innovation\s+center|foundation)\b", re.I)


def latin_name(raw):
    """출자 법인 이름 칸에서 영문 이름(라틴 글자 셋 이상) — 한글·괄호 메모는 뺀다. 아니면 None."""
    for part in re.split(r"[()（）\[\]]|[가-힣]+", str(raw or "")):
        p = norm_space(part).strip(" ,-·/:;").rstrip(".").strip()
        if len(re.findall(r"[A-Za-z]", p)) >= 3:
            return p
    return None


def base_of(name):
    """법인 꼬리(Inc.·LLC·GmbH·Ltd …)를 뺀 본이름. 너무 짧거나 펀드·조합이면 None."""
    b = norm_space(LEGAL_TAIL.sub("", str(name or ""))).strip(" ,.-")
    if len(re.sub(r"[^A-Za-z]", "", b)) < 4 or FUNDISH.search(b):
        return None
    return b


def strip_uk(normed):
    return re.sub(r"\s+(?:LTD|PLC|LLP)$", "", normed)


def show(name):
    return SHOW.get(name, name)


def dart_reports(key, corp_code, year, get, sleep=time.sleep):
    """최근 정기보고서 가운데 출자 현황이 있는 것 둘 — [(보고서 이름, 접수번호, 줄)] 새 보고서 먼저.
    12-07 첫 실행: 한 보고서만 읽으면 줄이 크게 모자랐다(출입처 35곳 182줄 — 현대모비스 반기 하나만 83줄)."""
    out = []
    # 새 보고서부터 둘까지 — 1~3월에는 지난해 사업보고서가 아직 없어 지지난 3분기·반기를 읽는다(12-07 시험: 1월에 목록이 비었다)
    for y, code in [(year, "11014"), (year, "11012"), (year - 1, "11011"), (year - 1, "11014"), (year - 1, "11012")]:
        if len(out) >= 2:
            break
        r = get(DART_INV, params={"crtfc_key": key, "corp_code": corp_code, "bsns_year": str(y), "reprt_code": code}, timeout=30)
        sleep(0.3)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        body = r.json()
        st = str(body.get("status") or "")
        if st == "013":
            continue
        if st != "000":
            raise RuntimeError(f"DART {st}")
        rows = body.get("list") or []
        if rows:
            out.append((f"{y} {REPORT_KO[code]}", str(rows[0].get("rcept_no") or ""), rows))
    return out


def holder_of(company, report, rcept, row):
    def v(k, n=30):
        x = norm_space(row.get(k))
        return x[:n] if x and x != "-" else None
    return {k: x for k, x in {"company": company, "report": report, "rcept": rcept, "raw": norm_space(row.get("inv_prm"))[:120],
                             "stake": v("trmend_blce_qota_rt", 12), "book": v("trmend_blce_acntbk_amount"), "since": v("frst_acqs_de", 12),
                             "purpose": v("invstmnt_purps"), "netIncome": v("recent_bsns_year_fnnr_sttus_thstrm_ntpf")}.items() if x}


def candidate(raw):
    """(키, 찾을 이름, 방식) — 영국식 이름이면 그 이름 그대로(exact), 다른 영문 이름이면 본이름(base). 아니면 None."""
    uk = uk_name(raw)
    if uk:
        return norm_co(uk), uk, "exact"
    lat = latin_name(raw)
    b = base_of(lat) if lat else None
    if b:
        return f"{norm_co(b)} BASE", b, "base"
    return None


# 12-10: 종속·관계기업 표의 영국 법인. 타법인 출자 현황은 본사가 직접 가진 법인만, 그것도 약칭으로 적기도 한다(현대차 'HMUK' — 약칭과
# 같은 이름의 영국 법인은 다른 회사일 수 있다). 정기보고서 주석의 종속기업·관계기업 표에는 정식 이름과 소재지가 있고 간접 보유 법인도 있다
# ('HYUNDAI MOTOR UK LIMITED (HMUK) | 완성차 및 부품 판매 | 영국 | 100.00%', 'GENESIS MOTOR UK LIMITED (GMUK) | 〃 | 영국 | 100.00% | GME 100.00%').
# 정기보고서 감시가 미리 넣어 둔 원문 글자(기자 전용 저장소)에서 영국 낱말 앞뒤 대목만 받아, 영국식 법인 이름 칸 뒤(다음 법인 칸 전)에
# 소재지 영국(또는 이름에 UK)과 지분율 칸이 있는 것만 영국 법인으로 본다 — 계약 상대·고객·기술 제휴사 이름에는 지분율 칸이 없다.
# 약칭이 출자 현황의 본이름과 같으면 그 줄(지분·장부가액)을 정식 이름으로 옮긴다.
UK_WORDS = ["영국", "UK", "U.K.", "United Kingdom", "England", "Scotland", "Wales", "London", "런던", "잉글랜드", "스코틀랜드"]
UK_MARK = re.compile(r"(?<![A-Za-z0-9])U\.?\s?K\.?(?![A-Za-z])|\b(?:Britain|British|England|Scotland|Wales|London)\b", re.I)
UK_PLACE = re.compile(r"(?:영국|잉글랜드|스코틀랜드|웨일스|런던|united\s+kingdom|great\s+britain|u\.?\s?k\.?|england|scotland|wales|london)"
                      r"(?:\s*[,(（/·]\s*[^|]{0,30})?", re.I)
STAKE = re.compile(r"(\d{1,3}(?:\.\d{1,4})?)\s*%?")
ABBR = re.compile(r"[(（]\s*([A-Z][A-Z0-9&.\-]{1,11})\s*[)）]")
KO_CORP = re.compile(r"㈜|\(주\)|주식회사")
TEXT_BEFORE, TEXT_AFTER, TEXT_MAX = 400, 160, 300
# 연금 신탁·명의 법인·휴면 법인의 이사 교체는 인사 기사가 아니다(지분 100%여도 C)
NOISE_NAME = re.compile(r"\bpension\b|\btrustees?\b|\bnominees?\b|\bdormant\b", re.I)


def entity_like(cell):
    """표 칸이 법인 이름처럼 보이나(영국식·다른 나라 법인 꼬리·한국 회사 표기) — 한 법인의 칸이 어디서 끝나는지."""
    c = re.sub(r"[(（][^)）]*[)）]", " ", str(cell or "")).strip(" .,")
    return bool(uk_name(cell) or (re.search(r"[A-Za-z]{2}", c) and LEGAL_TAIL.search(c)) or KO_CORP.search(str(cell or "")))


def stake_of(cell):
    m = STAKE.fullmatch(str(cell or "").strip())
    return m.group(1) if m and 0 < float(m.group(1)) <= 100 else None


def uk_subsidiaries(segments):
    """원문 대목들에서 영국 법인 줄 [{name, abbr?, stake}]. 표 칸(' | ')과 줄 바꿈으로 칸을 나눈다(대목 앞뒤 칸은 잘렸을 수 있어 뺀다)."""
    found = {}
    for seg in segments or []:
        cells = [norm_space(c) for c in re.split(r"\s*\|\s*|\n+", str(seg))][1:-1]
        for i, cell in enumerate(cells):
            name = uk_name(cell) if len(cell) <= 160 else None
            if not name:
                continue
            located, stake, looked = bool(UK_MARK.search(name)), None, 0
            for nxt in cells[i + 1:]:
                if not nxt:
                    continue
                if entity_like(nxt) or looked >= 6:
                    break
                looked += 1
                if UK_PLACE.fullmatch(nxt):
                    located = True
                elif stake_of(nxt):
                    stake = stake_of(nxt)
                    break
            if not (located and stake):
                continue
            abbr = next((a for a in ABBR.findall(cell) if not UK_MARK.fullmatch(a)), None)
            got = found.setdefault(norm_co(name), {"name": name, "stake": stake})
            if abbr and not got.get("abbr"):
                got["abbr"] = abbr
    return list(found.values())


def text_reader(token, *, post=None):
    """rcp → (대목들, 'ok'|'missing'|'failed'): 정기보고서 감시가 미리 넣어 둔 원문 글자에서 영국 낱말 앞뒤만(/ingest/dart-text-scan, mode windows).
    토큰이 없으면 None(종속·관계기업 표를 읽지 않는다)."""
    if not token:
        return None
    import json
    import private_store as ps
    if post is None:
        import requests
        post = requests.post
    headers = ps._headers(token)

    def read(rcp):
        try:
            r = post(f"{ps.WORKER}/ingest/dart-text-scan", data=json.dumps({"mode": "windows", "rcp": rcp, "words": UK_WORDS, "before": TEXT_BEFORE,
                                                                             "after": TEXT_AFTER, "max": TEXT_MAX}), headers=headers, timeout=60)
            body = r.json() if getattr(r, "status_code", 0) == 200 else None
        except Exception:  # noqa: BLE001 — 다음 출자 목록 읽기에 다시
            body = None
        if not isinstance(body, dict):
            return None, "failed"
        if body.get("status") != "ok":
            return None, "missing"
        return [str(x) for x in body.get("segments") or []], "ok"
    return read


def add_table_rows(mine, company, reports, texts, counts):
    """종속·관계기업 표의 영국 법인을 출자 줄(mine)에 더한다 — 약칭이 출자 현황 본이름과 같으면 그 줄을 정식 이름으로 옮긴다. (읽은 상태, 영국 줄 수)"""
    subs, src, states = [], None, []
    for report, rcept, _ in reports:          # 새 보고서 먼저 — 미리 넣은 원문이 없으면 앞 보고서
        segs, st = texts(rcept)
        states.append(st)
        if st == "ok":
            subs, src = uk_subsidiaries(segs), (report, rcept)
            break
    note = "ok" if src else "failed" if "failed" in states else "missing"
    counts["text" + {"ok": "Ok", "failed": "Failed", "missing": "Missing"}[note]] += 1
    for x in subs:
        c = candidate(x["name"])
        if not c:
            continue
        short = f"{norm_co(x['abbr'])} BASE" if x.get("abbr") else None
        if short and short in mine and c[0] not in mine:
            _, h = mine.pop(short)
            mine[c[0]] = (c, {**h, "alias": x["abbr"]})
            counts["aliasRows"] += 1
        elif c[0] not in mine:
            mine[c[0]] = (c, {"company": company, "report": src[0], "rcept": src[1], "raw": x["name"][:120], "stake": x["stake"], "via": "종속·관계기업 표"})
            counts["subRows"] += 1
    return note, len(subs)


def refresh(previous, corps, dart_key, *, now, get, sleep=time.sleep, texts=None):
    """출자 목록 다시 읽기. 조회에 실패한 출입처의 기존 출자 줄은 그대로 둔다. (records, checks, counts)
    texts(rcp)가 있으면 정기보고서 종속·관계기업 표의 영국 법인도 더한다(12-10)."""
    old = {x["id"]: x for x in previous or []}
    holders, ok, checks = {}, set(), []
    counts = {"rows": 0, "uk": 0, "base": 0, **({"subRows": 0, "aliasRows": 0, "textOk": 0, "textMissing": 0, "textFailed": 0} if texts else {})}
    for company, code in corps:
        try:
            reports = dart_reports(dart_key, code, now.year, get, sleep)
        except Exception as e:  # noqa: BLE001
            checks.append({"source": f"DART 출자 현황 {company}", "status": "failed", "error": str(e)[:60] or type(e).__name__})
            continue
        if not reports:
            # 출자 현황이 있는 보고서를 못 찾음 — 기존 출자 줄은 그대로 둔다(없음 ≠ 출자 없음)
            checks.append({"source": f"DART 출자 현황 {company}", "status": "ok", "reports": [], "rows": 0, "candidates": 0, "note": "출자 현황 있는 보고서 없음"})
            continue
        ok.add(company)
        mine = {}
        n = 0
        for report, rcept, rows in reports:          # 새 보고서 먼저 — 같은 법인은 가장 새 보고서 줄
            for row in rows:
                n += 1
                c = candidate(row.get("inv_prm"))
                if not c or c[0] in mine:
                    continue
                mine[c[0]] = (c, holder_of(company, report, rcept, row))
        table = add_table_rows(mine, company, reports, texts, counts) if texts else None
        counts["rows"] += n
        for key, ((_, name, mode), h) in mine.items():
            counts["uk" if mode == "exact" else "base"] += 1
            holders.setdefault(key, {"name": name, "mode": mode, "holders": []})["holders"].append(h)
        checks.append({"source": f"DART 출자 현황 {company}", "status": "ok", "reports": [r[0] for r in reports], "rows": n, "candidates": len(mine),
                       **({"text": table[0], "ukRows": table[1]} if table else {})})
    out = {}
    for key, h in holders.items():
        rid = f"inv:{key.replace(' ', '-').lower()}"
        rec = dict(old.get(rid) or {"id": rid, "firstListed": now.isoformat(timespec="seconds")})
        rec.update(name=h["name"], mode=h["mode"])
        # 같은 법인을 여러 출입처가 출자했으면 함께 — 이번에 못 읽은 출입처의 기존 줄은 남긴다
        rec["holders"] = h["holders"] + [x for x in rec.get("holders") or [] if x.get("company") not in ok]
        out[rid] = rec
    for rid, rec in old.items():
        if rid in out:
            continue
        kept = [x for x in rec.get("holders") or [] if x.get("company") not in ok]
        if kept:
            out[rid] = {**rec, "holders": kept}
    return list(out.values()), checks, counts


DEAD = ("dissolved", "converted-closed", "closed", "removed")
# 12-07 2판 운영: 본이름으로 해산된 동명 법인을 잡았다 — SUPERNAL LTD(현대차·기아·현대모비스의 미국 Supernal ↔ 영국 해산 법인)·HMMI LTD·AMP UP LIMITED 등
# '지금 정상 아닌 출자 법인' 11곳이 대부분 남의 회사였다. 본이름 찾기는 살아 있는 법인만, 그리고 지배 주주(PSC)에 본이름이나 출입처 영문 이름이 있어야
# 같은 계열로 본다. 이름 그대로 찾기(영국식 이름)도 출자(최초 취득) 전에 이미 해산된 법인은 남의 회사다.
# 12-07 3판 뒤: 법정관리에 들어간 영국 법인은 흔히 'OO REALISATIONS LTD'로 이름을 바꾼다 — 엔비직스 영국 운영 법인 ENVISICS LTD.(09958534)는
# 'E REALISATIONS 2026 LTD.'가 돼 지금 이름으로는 못 찾았다(찾기 결과 '못 찾음'). Companies House 검색 결과의 옛 이름(snippet)도 맞춰 본다.
# 규칙이 바뀌었으니 못 찾음·동명 여럿·동명 남의 회사도 한 번 다시 찾는다(SEARCH_V 3).
SEARCH_V = 3
BEAT_EN = re.compile(r"hyundai|\bkia\b|mobis|posco|hanwha|\blg\b|lotte|doosan|\bls\b|korea zinc|hankook|kumho|nexen|seah|\bsk\b|\bgs\b|\boci\b|taihan|kg ", re.I)


def _acq_date(since):
    """DART 최초 취득일('2020.08.20'·'2020-08-20') → date 또는 None."""
    m = re.match(r"(\d{4})\D?(\d{1,2})\D?(\d{1,2})", str(since or ""))
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
    except ValueError:
        return None


def related_psc(client, number, base):
    """지배 주주(PSC) 이름에 본이름이나 출입처 영문 이름이 있는지. 목록을 못 읽으면 None(확인 못 함)."""
    try:
        d = client.json(f"/company/{number}/persons-with-significant-control")
    except Exception:  # noqa: BLE001
        return None
    names = [norm_co((x or {}).get("name")) for x in d.get("items") or [] if isinstance(x, dict)]
    want = norm_co(base)
    return any(want and want in n for n in names) or any(BEAT_EN.search(n) for n in names)


def find_uk(client, name, mode="exact", since=None):
    """exact: 정규화 이름이 같은 영국 법인. base: 본이름 + LTD·PLC·LLP(LIMITED 포함)와 같은 살아 있는 영국 법인 — 지배 주주가 같은 계열일 때만.
    1곳(또는 살아 있는 1곳)만. since(DART 최초 취득일) 전에 해산된 법인은 뺀다."""
    d = client.json("/search/companies", {"q": name, "items_per_page": 20})
    want = norm_co(name)
    same = (lambda t: norm_co(t) == want) if mode == "exact" else (lambda t: strip_uk(norm_co(t)) == want and strip_uk(norm_co(t)) != norm_co(t))
    acq = _acq_date(since)
    hits = []
    for x in d.get("items") or []:
        if not same(x.get("title")):
            if not (x.get("snippet") and same(x.get("snippet"))):
                continue
            x = {**x, "_renamedFrom": norm_space(x.get("snippet"))[:120]}   # 옛 이름이 같은 법인(지금 이름은 다름)
        ceased = _date(x.get("date_of_cessation"))
        if acq and ceased and ceased < acq:
            continue   # 출자 전에 이미 해산 — 남의 회사
        if mode == "base" and x.get("company_status") in DEAD:
            continue
        hits.append(x)
    live = [x for x in hits if x.get("company_status") not in DEAD]
    pick = hits if len(hits) == 1 else live if len(live) == 1 else []
    if not pick:
        return {"match": "ambiguous" if hits else "none", "candidates": len(hits)}
    x = pick[0]
    out = {"match": "exact", "number": str(x.get("company_number") or ""), "title": norm_space(x.get("title"))[:120],
           **({"renamedFrom": x["_renamedFrom"]} if x.get("_renamedFrom") else {})}
    if mode == "base":
        rel = related_psc(client, out["number"], name)
        if rel is False:
            return {"match": "namesake", "candidates": 1, "number": out["number"], "title": out["title"]}
        if rel is None:
            out["pscUnchecked"] = True
    return out


def _date(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def case_summary(client, number):
    """법정관리·청산 사건(종류·날짜·관리인 이름 둘까지)."""
    d = client.json(f"/company/{number}/insolvency")
    parts = []
    for c in (d.get("cases") or [])[-2:]:
        kind = CASE_TYPE_KO.get(c.get("type"), c.get("type") or "사건")
        dates = " · ".join(f"{CASE_DATE_KO.get(x.get('type'), x.get('type'))} {x.get('date')}" for x in c.get("dates") or [] if x.get("date"))
        who = ", ".join(norm_space(p.get("name")) for p in (c.get("practitioners") or [])[:2] if p.get("name"))
        parts.append(f"{kind}{f' {dates}' if dates else ''}{f' · 관리인 {who}' if who else ''}")
    starts = [_date(x.get("date")) for c in d.get("cases") or [] for x in c.get("dates") or []
              if str(x.get("type") or "").endswith("started-on") or x.get("type") in ("wound-up-on", "instrumented-on", "ordered-to-wind-up-on")]
    starts = [s for s in starts if s]
    return " / ".join(parts), (max(starts).isoformat() if starts else None)


def holders_text(rec):
    hs = rec.get("holders") or []
    def one(h):
        bits = [f"출자 법인 {h['raw']}" if rec.get("mode") == "base" and h.get("raw") else None,
                f"출자 현황 약칭 {h['alias']}" if h.get("alias") else None,
                f"지분 {h['stake']}%" if h.get("stake") else None, f"장부가액 {h['book']}(보고서 표 단위)" if h.get("book") else None,
                f"{h.get('report') or ''} {h['via']}".strip() if h.get("via") else h.get("report")]
        return f"{show(h['company'])}({' · '.join(b for b in bits if b)})"
    return ", ".join(one(h) for h in hs[:3]) + (f" 외 {len(hs) - 3}곳" if len(hs) > 3 else "")


def _stake(h):
    try:
        return float(str(h.get("stake") or "").replace(",", "").strip("% "))
    except ValueError:
        return 0.0


def managing(rec):
    """경영참여 목적이거나 지분 50% 이상 — 이 법인의 이사 교체는 출입처 인사로 볼 만하다(연금 신탁·명의·휴면 법인은 빼고)."""
    if NOISE_NAME.search(str(rec.get("title") or rec.get("name") or "")):
        return False
    return any(str(h.get("purpose") or "").startswith("경영") or _stake(h) >= 50 for h in rec.get("holders") or [])


def watch(client, rec, *, now, stamp):
    """한 법인의 상태·서류를 보고 새 사건 목록을 돌려준다(rec는 제자리에서 갱신)."""
    number = rec["number"]
    prof = client.json(f"/company/{number}")
    if not prof:
        raise RuntimeError("회사 정보 없음(404)")
    fh = client.json(f"/company/{number}/filing-history", {"items_per_page": FILINGS})
    filings = [x for x in fh.get("items") or [] if x.get("transaction_id")]
    first = not rec.get("watchedSince")
    seen = set(rec.get("seen") or [])
    floor = (now - dt.timedelta(days=RECENT_DAYS)).date()
    status, before = prof.get("company_status"), rec.get("status")
    title = norm_space(prof.get("company_name")) or rec.get("title") or rec.get("name")
    events = []
    for f in filings:
        form = str(f.get("type") or "")
        if form in OFFICER_FORMS:
            if f["transaction_id"] in seen:
                continue
            d = _date(f.get("date"))
            if not d or d < (floor if first else (now - dt.timedelta(days=OFFICER_DAYS)).date()):
                continue  # 처음 보는 법인은 14일, 지켜보던 법인은 30일보다 오래된 임원 서류를 새 항목으로 올리지 않는다
            what, change, director = OFFICER_FORMS[form]
            vals = f.get("description_values") or {}
            events.append({"kind": "임원", "form": form, "formKo": what, "tier": "B" if director and managing(rec) else "C",
                           "date": str(f.get("date") or "")[:10], "txn": f["transaction_id"], "change": change,
                           "officer": norm_space(vals.get("officer_name"))[:80] or None,
                           "effective": str(vals.get("appointment_date") or vals.get("termination_date") or "")[:10] or None})
            continue
        if form not in FORMS and str(f.get("category") or "") not in WATCH_CATEGORIES:
            continue
        if f["transaction_id"] in seen:
            continue
        d = _date(f.get("date"))
        if first and (not d or d < floor):
            continue  # 처음 보는 법인의 오래된 서류는 기준선
        what, tier = FORMS.get(form, (f"도산 관련 서류({norm_space(f.get('description')).replace('-', ' ')[:60]})", "B"))
        events.append({"kind": "서류", "form": form, "formKo": what, "tier": tier, "date": str(f.get("date") or "")[:10],
                       "txn": f["transaction_id"]})
    changed = bool(before) and status != before
    if changed and not events:
        tier = "A" if status in DISTRESS_A else "B" if status in DISTRESS_B else "C"
        events.append({"kind": "상태", "form": None, "formKo": f"회사 상태 {STATUS_KO.get(before, before)} → {STATUS_KO.get(status, status)}",
                       "tier": tier, "date": now.date().isoformat(), "txn": f"st-{status}"})
    case, started = (None, None)
    if (events or (first and status in DISTRESS_A)) and (prof.get("has_insolvency_history") or status in DISTRESS_A):
        try:
            case, started = case_summary(client, number)
        except Exception:  # noqa: BLE001 — 사건 줄은 덧붙임일 뿐
            case = None
    if first and not events and status in DISTRESS_A and started and _date(started) and _date(started) >= floor:
        # 처음 보는 법인이 14일 안에 법정관리·청산에 들어갔으면 새 항목(서류가 아직 목록에 없을 수 있다)
        events.append({"kind": "상태", "form": None, "formKo": f"회사 상태 {STATUS_KO.get(status, status)}", "tier": "A", "date": started,
                       "txn": f"st-{status}"})
    rec.update({"title": title[:120], "status": status, "statusDetail": prof.get("company_status_detail"),
                "insolvency": bool(prof.get("has_insolvency_history")), "accountsOverdue": bool((prof.get("accounts") or {}).get("overdue")),
                "checkedAt": stamp, "seen": ([f["transaction_id"] for f in filings] + [x for x in rec.get("seen") or [] if x not in {f["transaction_id"] for f in filings}])[:SEEN_MAX]})
    if case:
        rec["case"] = case[:300]
    if first:
        rec["watchedSince"] = stamp
    out = []
    for e in events:
        extra = {k: e[k] for k in ("change", "officer", "effective") if e.get(k)}
        out.append({"id": f"chinv:{number}:{e['txn']}", "number": number, "name": rec["title"], **({"renamedFrom": rec["renamedFrom"]} if rec.get("renamedFrom") else {}), **extra,
                    "companies": [show(h["company"]) for h in rec.get("holders") or []],
                    "holders": holders_text(rec), "kind": e["kind"], "form": e["form"], "formKo": e["formKo"], "tier": e["tier"], "date": e["date"],
                    "status": status, "statusKo": STATUS_KO.get(status, status), "case": case, "url": f"{SITE}{number}/filing-history",
                    "mode": rec.get("mode") or "exact", "firstSeen": stamp, "isNew": True})
    return out


def press_word(e):
    """보도 대조 낱말: 법정관리(administration·관리인)·청산(청산 서류·상태)·해산(해산 신청·관보·해산 상태)·법인장(임원 선임·사임 등기)."""
    if e.get("kind") == "임원":
        return "법인장"
    form, status = str(e.get("form") or ""), str(e.get("status") or "")
    if form.startswith(("DS", "GAZ", "DISS")) or form in ("AM22",) or (not form and status in DISTRESS_B):
        return "해산"
    if form.startswith(("LIQ", "WU", "LRES")) or form in ("600", "COCOMP", "AM23") or (not form and status == "liquidation"):
        return "청산"
    return "법정관리"


def event_text(e):
    """레이더 항목 글: 누가 출자한 어떤 영국 법인에 무슨 서류·상태가 나왔나."""
    base = e.get("mode") == "base"
    if e.get("kind") == "임원":
        when = f"{'선임일' if e.get('change') == '선임' else '사임일'} {e['effective']}" if e.get("effective") else "날짜 서류에 미기재"
        return (f"{e['holders']} {'출자 법인과 이름이 같은 영국 법인' if base else '출자 영국 법인'} {e['name']}({e['number']}) — "
                f"{e['formKo']}({e['form']}): {e.get('officer') or '이름 미기재'} · {when} · 접수 {e['date']}"
                " · 법인장·이사 교체일 수 있음(직책·후임은 회사 확인 — 등기에는 이사 여부만 적힌다)"
                + (" · 본이름 일치로 찾은 영국 법인" if base else " · 이름 일치로 찾은 법인(같은 법인인지 등기 원문 확인)"))
    return (f"{e['holders']} {'출자 법인과 이름이 같은 영국 법인' if base else '출자 영국 법인'} {e['name']}({e['number']}"
            f"{', 옛 이름 ' + e['renamedFrom'] if e.get('renamedFrom') else ''}) — "
            f"{e['formKo']}{f'({e['form']})' if e.get('form') else ''} {e['date']}"
            f"{' · 지금 상태 ' + e['statusKo'] if e.get('statusKo') and e.get('kind') == '서류' else ''}{' · ' + e['case'] if e.get('case') else ''}"
            + (" · 본이름 일치로 찾은 영국 법인(출자 법인의 자회사·관계사인지 등기 원문의 주주·임원으로 확인)" if base
               else " · 이름 일치로 찾은 법인(같은 법인인지 등기 원문 확인)"))


def dedupe(recs):
    """같은 등기 번호로 찾은 줄을 한 줄로(12-10 4판 운영: LS전선 출자 현황 'LS Cable & System UK Ltd.'와 ㈜LS·LS전선 표의 옛 이름
    'LS Cable UK' 줄이 같은 법인 06482270을 두 번 지켜봤다 — 이름이 바뀐 법인은 옛 이름으로도 찾힌다). 출자 현황 줄(장부가액)이 있는 것,
    지켜보던 기록 순으로 하나를 남기고 출자 줄을 모은다. 나머지는 match 'dup'(지켜보지 않음, 매 실행 다시 정한다)."""
    groups = {}
    for r in recs:
        if r.get("match") in ("exact", "dup") and r.get("number"):
            groups.setdefault(r["number"], []).append(r)
    n = 0
    for rs in groups.values():
        rs.sort(key=lambda r: (not any(h.get("book") for h in r.get("holders") or []), not r.get("watchedSince"), r["id"]))
        main = rs[0]
        main["match"] = "exact"
        main.pop("dupOf", None)
        seen = {(h.get("company"), h.get("alias"), h.get("via"), h.get("report")) for h in main.get("holders") or []}
        for r in rs[1:]:
            r["match"], r["dupOf"] = "dup", main["id"]
            n += 1
            for h in r.get("holders") or []:
                k = (h.get("company"), h.get("alias"), h.get("via"), h.get("report"))
                if k not in seen:
                    main.setdefault("holders", []).append(h)
                    seen.add(k)
    return n


def update(doc, previous, *, client, dart_key, corps, now, get=None, sleep=time.sleep, texts=None):
    """registry 문서(doc)에 investees·investeeEvents·investeeChecks·investeeRefreshed를 채운다. 실패는 checks에만.
    texts: text_reader()가 만든 함수(정기보고서 종속·관계기업 표 읽기) — 없으면 출자 현황만."""
    prev = previous or {}
    stamp = now.isoformat(timespec="seconds")
    recs = [dict(x) for x in prev.get("investees") or []]
    checks, counts = [], {}
    refreshed = prev.get("investeeRefreshed")
    retry = prev.get("investeeTextRetry")
    # 종속·관계기업 표를 한 곳이라도 못 읽었으면(작업자 배포 전·저장소 오류) 다음 실행에 출자 목록을 다시 읽는다 — 엿새를 기다리지 않는다
    due = (not recs or not refreshed or prev.get("investeeVersion") != VERSION or (texts is not None and bool(retry))
           or (now - dt.datetime.fromisoformat(refreshed)) >= dt.timedelta(days=REFRESH_DAYS))
    if due and dart_key and get is not None:
        recs, dchecks, counts = refresh(recs, corps, dart_key, now=now, get=get, sleep=sleep, texts=texts)
        checks += dchecks
        if any(c["status"] == "ok" for c in dchecks):
            refreshed = stamp
            if texts is not None:
                retry = counts.get("textFailed", 0) > 0 or counts.get("textOk", 0) == 0
    elif due and not dart_key:
        checks.append({"source": "DART 출자 현황", "status": "unset", "error": "DART_API_KEY 없음"})
    events = [dict(x, isNew=False) for x in prev.get("investeeEvents") or []]
    known = {e["id"] for e in events}
    searched = 0
    if client is not None:
        def stale(rec):
            return (rec.get("match") in ("none", "ambiguous", "namesake") and rec.get("searchMode", "exact") == (rec.get("mode") or "exact")
                    and (now - dt.datetime.fromisoformat(rec.get("searchedAt") or "2000-01-01T00:00:00+09:00")) >= dt.timedelta(days=RETRY_DAYS))
        # 찾기 규칙이 바뀐 뒤(SEARCH_V) 이미 맞춘 법인은 새 규칙으로 다시 본다(해산 동명 법인·남의 회사 걸러 내기)
        recheck = lambda r: r.get("match") in ("exact", "none", "ambiguous", "namesake") and (r.get("searchV") or 1) < SEARCH_V  # noqa: E731
        todo = [r for r in recs if r.get("match") is None or stale(r) or recheck(r) or r.get("searchMode", "exact") != (r.get("mode") or "exact")]
        # 다시 볼 일치 먼저, 영국식 이름, 그다음 단순투자(스타트업 지분) — 한 실행 상한을 넘으면 나머지는 다음 실행
        todo.sort(key=lambda r: (not recheck(r), (r.get("mode") or "exact") != "exact",
                                 not any((h.get("purpose") or "").startswith("단순") for h in r.get("holders") or [])))
        for rec in todo[:SEARCH_MAX]:
            searched += 1
            since = min((h.get("since") for h in rec.get("holders") or [] if h.get("since")), default=None)
            try:
                got = find_uk(client, rec["name"], rec.get("mode") or "exact", since)
                if got.get("match") != "exact" or got.get("number") != rec.get("number"):
                    for k in ("number", "title", "status", "statusDetail", "insolvency", "accountsOverdue", "seen", "watchedSince", "case", "pscUnchecked", "checkedAt", "error",
                              "renamedFrom"):
                        rec.pop(k, None)   # 다른 법인(또는 남의 회사)으로 바뀌면 지켜보던 기록을 버린다
                rec.update(got, searchedAt=stamp, searchMode=rec.get("mode") or "exact", searchV=SEARCH_V)
            except Exception as e:  # noqa: BLE001
                checks.append({"source": "Companies House 이름 찾기", "status": "failed", "error": str(e)[:60] or type(e).__name__})
        dedupe(recs)
        # 이미 해산·폐쇄된 법인은 상태를 한 번 본 뒤로는 다시 묻지 않는다(새 서류가 나올 일이 없다)
        watched = [r for r in recs if r.get("match") == "exact" and r.get("number") and not (r.get("status") in DEAD and r.get("watchedSince"))]
        bad = 0
        for rec in watched:
            try:
                for e in watch(client, rec, now=now, stamp=stamp):
                    if e["id"] not in known:
                        events.append(e)
                        known.add(e["id"])
            except Exception as e:  # noqa: BLE001
                bad += 1
                rec["error"] = str(e)[:60] or type(e).__name__
        checks.append({"source": "Companies House 출자 법인 상태", "status": "failed" if watched and bad == len(watched) else "ok",
                       "watched": len(watched), "failed": bad, "searched": searched})
    cutoff = (now - dt.timedelta(days=KEEP_EVENT_DAYS)).isoformat()
    events = sorted([e for e in events if str(e.get("firstSeen") or "") >= cutoff], key=lambda e: (str(e.get("date") or ""), e["id"]), reverse=True)
    for e in events:
        e["text"] = event_text(e)
        e["word"] = press_word(e)
    via = lambda r, k: any(h.get(k) for h in r.get("holders") or [])  # noqa: E731
    doc.update({"investees": recs, "investeeEvents": events, "investeeChecks": checks, "investeeRefreshed": refreshed, "investeeVersion": VERSION,
                **({"investeeTextRetry": retry} if retry is not None else {}),
                "investeeCounts": {"listed": len(recs), "matched": sum(1 for r in recs if r.get("match") == "exact"),
                                   "tableNames": sum(1 for r in recs if via(r, "via")), "aliasNames": sum(1 for r in recs if via(r, "alias")),
                                   "none": sum(1 for r in recs if r.get("match") == "none"), "ambiguous": sum(1 for r in recs if r.get("match") == "ambiguous"),
                                   "namesake": sum(1 for r in recs if r.get("match") == "namesake"),
                                   "duplicates": sum(1 for r in recs if r.get("match") == "dup"),
                                   "pending": sum(1 for r in recs if r.get("match") is None), "base": sum(1 for r in recs if r.get("mode") == "base"),
                                   **{k: v for k, v in counts.items() if k != "base"}, **({"baseNames": counts["base"]} if "base" in counts else {})}})
    return doc
