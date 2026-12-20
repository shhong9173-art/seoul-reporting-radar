"""미국 로비 공개(LDA.gov — 연방 로비공개법 등록·분기 보고) — 출입처(미국 법인 포함)가 고객(client)·등록자(registrant)인 새 신고.

근거(12-07 기자 "새 원천은 언제든지 환영"): 12-03 경쟁지 단독 「[단독] 현대차, 美 워싱턴 로비 등록 주체 추가…커넥티드카 보안법…」의 원천은
연방 로비공개법(LDA) 등록(LD-1)이었다 — 레이더에 없던 원천(역추적은 노조 성명과 '로비' 낱말로만 엮였다). 분기 보고(LD-2)는
로비 금액·쟁점(관세·IRA·커넥티드카 등)·접촉 기관을 적는다(1월 20일·4월 20일·7월 20일·10월 20일 마감 — 그 무렵 몰린다).

원천: 상원·하원 공동 LDA.gov 공개 REST API(https://lda.gov/api/v1/filings/ — 문서화된 공개 API, 익명 분당 15회. lda.senate.gov는 2026-06-30 뒤
LDA.gov로 옮김). 회사 낱말마다 client_name(부분 일치)으로 최근 게시순 한 쪽(25건)만 묻는다. 질의 사이 PAUSE초.
12-07 기자 컴퓨터(한국)에서는 lda.gov가 Akamai 'Access Denied'(403) — GitHub 실행기(미국)에서 읽는다. 403·챌린지는 우회하지 않는다.

하는 일: 고객·등록자 이름이 출입처(미국 법인 포함, 계열사 제외) 규칙에 맞는 신고 중 처음 보는 것을 이벤트로.
등급: 새 등록(LD-1, 새 로비 회사·자체 로비 시작) A · 종료 B · 분기 보고 B(금액·쟁점·접촉 기관) · 정정 C.
첫 실행은 기준선이지만 게시일이 14일 안이면 새 항목(AGENTS.md). 결과는 기자 전용 저장소(us-lobbying)로만 — 공개 로그에는 건수만.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SCHEMA = "us_lobbying/v1"
KST = dt.timezone(dt.timedelta(hours=9))
API = "https://lda.gov/api/v1/filings/"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; LDA public API)", "Accept": "application/json"}
PAUSE = 5.0            # 익명 분당 15회
WINDOW_DAYS = 60       # 이 기간 안에 게시된 신고만 본다
RECENT_DAYS = 14       # 첫 실행 기준선 예외(AGENTS.md)
KEEP_DAYS = 180
# 고객 이름 부분 일치 질의(LDA client_name). 결과는 아래 규칙으로 다시 거른다(Hyundai Rotem·Hanwha Aerospace 같은 계열사·남의 회사는 버림)
# 짧은 낱말은 남의 이름 속에 든다('Kia' ⊂ NOKIA·SLOVAKIA, 'OCI' ⊂ ASSOCIATION) — 첫 쪽이 남의 신고로 차지 않게 긴 이름으로 묻는다
# 12-07 첫 집계: 기아 본사는 'KIA CORPORATION'으로 신고한다('HYUNDAI MOTOR COMPANY, FORMERLY REPORTED AS KIA CORPORATION' 고객 이름도 있다),
# 한화큐셀은 'Hanwha' 없이 'QCELLS'·'Q CELLS'로만 적힐 수 있다
QUERIES = ["Hyundai", "Kia America", "Kia Georgia", "Kia Motors", "Kia Corporation", "Hanwha", "Qcells", "Q Cells", "POSCO", "LG Chem", "Korea Zinc", "Crucible Metals", "LS Cable",
           "LS Electric", "LS GreenLink", "Doosan", "Lotte Chemical", "SK Innovation", "Hankook", "Kumho", "Nexen", "SeAH", "Dongkuk", "Mobis"]
MAX_PAGES = 3          # 한 낱말 최근 게시순 25건 × 최대 3쪽(분기 보고 마감 무렵 'Hyundai'·'Hanwha'는 한 쪽을 넘는다)
# 출입처 규칙(미국 법인 포함). 위에서부터 첫 일치. 계열사(현대로템·현대건설·현대글로비스·HD현대중공업·한화에어로스페이스·한화오션·SK온·SK배터리·
# 포스코인터내셔널·포스코퓨처엠 등)는 출입처가 아니다.
BEAT_RULES = [
    ("현대모비스", r"Hyundai Mobis|Mobis (?:North America|Alabama|Parts)"),
    ("현대제철", r"Hyundai Steel"),
    ("HD현대일렉트릭", r"HD Hyundai Electric|Hyundai Power Transformers|Hyundai Electric (?:&|and) Energy"),
    ("HD현대오일뱅크", r"Hyundai Oil ?bank"),
    ("현대위아", r"Hyundai WIA"),
    ("현대차", r"Hyundai Motor|HMG Metaplant|Hyundai Metaplant|Genesis Motor|Hyundai Motor Group"),
    ("기아", r"\bKia\b(?! ?Industrial)"),
    ("한화솔루션", r"Hanwha (?:Solutions|Q ?CELLS|Qcells|Advanced Materials)|\bQcells\b|Q CELLS"),
    ("포스코", r"\bPOSCO\b(?!\s*(?:International|Future|E&C|DX|Holdings))"),
    ("포스코홀딩스", r"POSCO Holdings"),
    ("LG화학", r"\bLG Chem(?:ical)?\b"),
    ("고려아연", r"Korea Zinc|Crucible Metals"),
    ("LS전선", r"\bLS Cable|LS GreenLink"),
    ("LS일렉트릭", r"\bLS Electric"),
    ("두산에너빌리티", r"Doosan Enerbility|Doosan Heavy"),
    ("롯데케미칼", r"Lotte Chemical(?!\s*Titan)"),
    ("SK이노베이션", r"\bSK Innovation"),
    ("한국타이어", r"Hankook Tire"),
    ("금호타이어", r"Kumho Tire"),
    ("금호석유화학", r"Kumho Petrochemical"),
    ("넥센타이어", r"Nexen Tire"),
    ("세아제강", r"SeAH Steel(?! Holdings)"),
    ("OCI", r"\bOCI\b(?!\s*(?:N\.?\s?V\b|Global|Nitrogen|Methanol|Partners|Fertili[sz]er|Agro|Beaumont|Iowa))"),
    ("동국제강", r"Dongkuk Steel"),
]
# 쟁점 코드(LDA general_issue_code) 한국어 — 자주 나오는 것만. 없으면 영문 그대로
ISSUE_KO = {"TRD": "무역", "TAX": "세제", "AUT": "자동차", "ENG": "에너지", "TRA": "교통", "ENV": "환경", "MAN": "제조업", "HOM": "국토안보",
            "DEF": "국방", "IMM": "이민", "LBR": "노동", "CSP": "소비자 안전", "SCI": "과학기술", "BUD": "예산", "FUE": "연료", "CHM": "화학",
            "FOR": "외교", "CPI": "컴퓨터·정보", "TEC": "통신", "ECN": "경제", "FIN": "금융", "GOV": "정부", "INT": "정보", "TAR": "관세",
            "CAW": "청정 대기·수질", "NAT": "천연자원", "SMB": "중소기업", "UTI": "전력·공공요금", "ROD": "도로", "CDT": "상품"}


def now_kst():
    return dt.datetime.now(KST)


def beat_of(*names):
    for n in names:
        for ko, rx in BEAT_RULES:
            if n and re.search(rx, n, re.I):
                return ko
    return None


def kind_of(f):
    t = f"{f.get('filing_type_display') or ''} {f.get('filing_type') or ''}"
    if re.search(r"amendment", t, re.I):
        return "정정", "C"
    if re.search(r"termination", t, re.I):
        return "종료", "B"
    if re.search(r"registration", t, re.I) or (f.get("filing_type") or "").upper() == "RR":
        return "새 등록(LD-1)", "A"
    if re.search(r"report|quarter", t, re.I):
        return "분기 보고(LD-2)", "B"
    return (f.get("filing_type_display") or f.get("filing_type") or "신고"), "C"


def posted_day(f):
    s = str(f.get("dt_posted") or "")
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
    return m.group(1) if m else ""


def money(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return int(round(x))


def row_of(f):
    reg = f.get("registrant") or {}
    cli = f.get("client") or {}
    acts = [a for a in f.get("lobbying_activities") or [] if isinstance(a, dict)]
    issues = []
    for a in acts:
        code = a.get("general_issue_code") or ""
        label = ISSUE_KO.get(code) or a.get("general_issue_code_display") or code
        if label and label not in issues:
            issues.append(label)
    descs = [re.sub(r"\s+", " ", str(a.get("description") or "")).strip()[:300] for a in acts if a.get("description")]
    ents = []
    for a in acts:
        for g in a.get("government_entities") or []:
            n = (g or {}).get("name") if isinstance(g, dict) else None
            if n and n not in ents:
                ents.append(n)
    foreign = [str((x or {}).get("name") or "") for x in f.get("foreign_entities") or [] if isinstance(x, dict) and x.get("name")]
    kind, tier = kind_of(f)
    return {"id": f"lda:{f.get('filing_uuid')}", "uuid": f.get("filing_uuid"), "kind": kind, "tier": tier,
            "filingType": f.get("filing_type"), "filingTypeDisplay": f.get("filing_type_display"), "year": f.get("filing_year"),
            "period": f.get("filing_period_display") or f.get("filing_period"), "registrant": reg.get("name") or "", "client": cli.get("name") or "",
            "clientDesc": (cli.get("general_description") or "")[:160], "selfFiled": bool(reg.get("name")) and (reg.get("name") or "").strip().lower() == (cli.get("name") or "").strip().lower(),
            "income": money(f.get("income")), "expenses": money(f.get("expenses")), "issues": issues[:8], "descriptions": descs[:4], "entities": ents[:8],
            "foreign": foreign[:4], "posted": posted_day(f), "effective": f.get("effective_date") or f.get("termination_date") or "",
            "url": f.get("filing_document_url") or f"https://lda.gov/filings/public/filing/{f.get('filing_uuid')}/print/"}


def usd(n):
    return f"${n:,}" if isinstance(n, int) else None


# 등록자가 고객과 같은 그룹 법인(현대차그룹 워싱턴 대관 법인 'HMG WASHINGTON DC, LLC' 등)이면 외부 로비 회사가 아니다(12-07 첫 실행)
GROUP_REGISTRANT = re.compile(r"\bHMG\b|Hyundai|\bKia\b|Hanwha|\bPOSCO\b|\bLG\b|\bSK\b|Lotte|Doosan|\bLS\b|Korea Zinc|Hankook|Kumho|SeAH", re.I)


# ---------- 지난 분기에 없던 쟁점(12-07, 다음 분기 보고 마감 2027-01-20용) ----------
# 분기 보고(LD-2)의 '구체 쟁점'에 처음 적힌 법안 번호와 처음 적힌 접촉 기관은 '○○, 美 의회에 △△법 로비 착수'의 근거다(토요경제 12-03 [단독]은 새 등록).
# 같은 등록자·고객의 바로 앞 분기 보고(연간 합계용으로 읽는 그해 분기 보고 목록)와 견준다 — 앞 분기 보고가 저장에 없으면 견주지 않는다.
BILL = re.compile(r"(?<![\w.])(H\.?\s?J\.?\s?Res|S\.?\s?J\.?\s?Res|H\.?\s?Res|S\.?\s?Res|H\.?\s?R|S)\.?\s?(\d{1,5})\b", re.I)
ISSUE_KEEP_YEARS = 2


def bill_keys(text):
    """'H.R. 8730'·'H.R.8730'·'S. 4429'·'H. Res. 12' → {'HR 8730', 'S 4429', 'HRES 12'}."""
    out = set()
    for m in BILL.finditer(text or ""):
        kind = re.sub(r"[\s.]", "", m.group(1)).upper()
        n = int(m.group(2))
        if kind == "S" and n < 10:
            continue   # 'S. 1'처럼 짧은 것은 문장 속 다른 뜻일 때가 많다
        out.add(f"{kind} {n}")
    return out


def bill_label(k):
    kind, n = k.split(" ")
    return {"HR": "H.R.", "S": "S.", "HRES": "H.Res.", "SRES": "S.Res.", "HJRES": "H.J.Res.", "SJRES": "S.J.Res."}.get(kind, kind) + f" {n}"


def norm_party(name):
    return re.sub(r"[^a-z0-9]+", " ", str(name or "").lower()).strip()


def issue_of(f):
    """신고 하나의 (법안 열쇠, 접촉 기관) — 구체 쟁점 글 전체에서."""
    acts = [a for a in f.get("lobbying_activities") or [] if isinstance(a, dict)]
    bills = bill_keys(" ".join(str(a.get("description") or "") for a in acts))
    ents = {str((g or {}).get("name") or "").strip() for a in acts for g in a.get("government_entities") or [] if isinstance(g, dict) and (g or {}).get("name")}
    return bills, ents


def issue_slot(f):
    q = quarter_of(f)
    reg = norm_party((f.get("registrant") or {}).get("name"))
    cli = norm_party((f.get("client") or {}).get("name"))
    return f"{reg}|{cli}|{f.get('filing_year')}{q}" if q and reg and cli else None


def issue_keys_of(filings, years):
    """그해 분기 보고들 → {등록자|고객|연도분기: {bills, entities}} (정정 보고는 합친다)."""
    out = {}
    for f in filings:
        if not isinstance(f, dict) or str(f.get("filing_year")) not in {str(y) for y in years}:
            continue
        kind, _ = kind_of(f)
        slot = issue_slot(f)
        if not slot or kind.startswith("새 등록") or kind == "종료":
            continue
        bills, ents = issue_of(f)
        v = out.setdefault(slot, {"bills": set(), "entities": set()})
        v["bills"] |= bills
        v["entities"] |= ents
    return {k: {"bills": sorted(v["bills"]), "entities": sorted(v["entities"])} for k, v in out.items()}


def prev_slot(slot):
    head, yq = slot.rsplit("|", 1)
    y, q = int(yq[:4]), int(yq[-1])
    return f"{head}|{y - 1}Q4" if q == 1 else f"{head}|{y}Q{q - 1}"


def new_issues(f, keys):
    """앞 분기 보고와 견준 새 법안·새 접촉 기관. 앞 분기 보고가 없으면 None."""
    slot = issue_slot(f)
    if not slot or not keys:
        return None
    before = keys.get(prev_slot(slot))
    if before is None:
        return None
    bills, ents = issue_of(f)
    return {"bills": sorted(bills - set(before.get("bills") or [])), "entities": sorted(ents - set(before.get("entities") or []))}


def event_text(r):
    own = not r["selfFiled"] and bool(GROUP_REGISTRANT.search(r.get("registrant") or ""))
    who = r["client"] if r["selfFiled"] else f"{r['client']} ← {'등록자(같은 그룹 대관 법인)' if own else '로비 회사'} {r['registrant']}"
    bits = [f"미국 로비 공개(LDA) {r['kind']}: {who}"]
    if r["selfFiled"]:
        bits.append("자체 로비(회사가 직접 등록)")
    if r.get("period") and r["kind"].startswith("분기"):
        bits.append(f"{r.get('year')} {r['period']}")
    amt = usd(r.get("income")) or usd(r.get("expenses"))
    if amt:
        bits.append(f"보고 금액 {amt}({'로비 회사 수입' if r.get('income') is not None else '자체 지출'})")
    elif r["kind"].startswith("분기"):
        bits.append("보고 금액 $5,000 미만(또는 미기재)")   # LD-2는 5천 달러 미만이면 금액 칸을 비운다
    if r.get("issues"):
        bits.append("쟁점 " + "·".join(r["issues"][:6]))
    if r.get("descriptions"):
        # 12-12: 220자에서 자른 쟁점이 «… Review of the United St»처럼 낱말 중간에서 끝나 원문이 거기까지인 것처럼 보였다 — 자르면 … 표시
        d = str(r["descriptions"][0])
        bits.append(f"구체 쟁점 «{d[:220].rstrip()}{' …' if len(d) > 220 else ''}»")
    if r.get("entities"):
        bits.append("접촉 기관 " + ", ".join(r["entities"][:4]))
    ni = r.get("newIssues")
    if ni and (ni.get("bills") or ni.get("entities")):
        parts = ([f"법안 {', '.join(bill_label(b) for b in ni['bills'][:4])}"] if ni.get("bills") else []) + \
                ([f"접촉 기관 {', '.join(ni['entities'][:3])}"] if ni.get("entities") else [])
        bits.append("지난 분기 보고에 없던 " + " · ".join(parts))
    elif ni is not None and r["kind"].startswith("분기"):
        bits.append("지난 분기 보고와 법안·접촉 기관 같음")
    if r.get("foreign"):
        bits.append("외국 지배 법인 " + ", ".join(r["foreign"][:2]))
    if r.get("effective") and r["kind"] in ("새 등록(LD-1)", "종료"):
        bits.append(f"{'효력' if r['kind'].startswith('새') else '종료'}일 {r['effective']}")
    bits.append(f"게시 {r['posted']}")
    return " · ".join(bits) + " (연방 로비공개법 신고 — 금액은 신고 구간값, 쟁점은 신고자 기재. 실제 로비 내용·목적은 회사 확인)"


def fetch(get, q, since, key=None, sleep=time.sleep):
    """한 낱말의 최근 게시순 신고 — 다음 쪽은 마지막 신고가 창 안일 때만(MAX_PAGES까지). 반환 (신고 목록, 읽은 쪽 수)."""
    params = {"client_name": q, "ordering": "-dt_posted", "filing_dt_posted_after": since, "page_size": 25}
    headers = dict(UA)
    if key:
        headers["Authorization"] = f"Token {key}"
    out, url, pages = [], API, 0
    while url and pages < MAX_PAGES:
        if pages:
            sleep(PAUSE)
        r = get(url, params=params if pages == 0 else None, headers=headers, timeout=60)
        pages += 1
        if r.status_code != 200:
            if out:
                break   # 다음 쪽 실패 — 읽은 쪽까지만
            raise RuntimeError(f"HTTP {r.status_code}")
        data = r.json()
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            raise RuntimeError("응답 모양 다름(results 없음)")
        res = [f for f in data["results"] if isinstance(f, dict)]
        out += res
        last = posted_day(res[-1]) if res else ""
        url = data.get("next") if (res and last >= since and str(data.get("next") or "").startswith("https://lda.gov/")) else None
    return out, pages


# ---------- 연간 로비 금액(분기 보고 합계) ----------
# 12-07: 분기 보고(LD-2) 금액을 회사별·연도별로 더한다 — '현대차그룹 올해 美 로비 지출 …(작년 같은 분기보다 …)' 기획의 출발점.
# 이중 계산을 막는다: 고객이 직접 낸 분기 보고(자체 지출)는 외부 로비 회사에 준 돈을 포함한다(LDA 지침) — 그 분기 그 고객은
# 자체 지출만 세고 외부 회사 수입은 세지 않는다. 같은 등록자·고객·분기의 정정 보고는 마지막 게시본만.
TOTALS_EVERY_DAYS = 6       # 평소 주 1회
TOTALS_MAX_PAGES = 6        # 한 낱말·한 해 최대 6쪽(150건)
QUARTER = {"first_quarter": "Q1", "second_quarter": "Q2", "third_quarter": "Q3", "fourth_quarter": "Q4"}


def quarter_of(f):
    q = QUARTER.get(str(f.get("filing_period") or ""))
    if q:
        return q
    m = re.match(r"(?:Q([1-4])|([1-4])[A-Z@])$", str(f.get("filing_type") or "").upper())
    if m:
        return f"Q{m.group(1) or m.group(2)}"
    m = re.search(r"([1-4])(?:st|nd|rd|th) Quarter", str(f.get("filing_period_display") or f.get("filing_type_display") or ""), re.I)
    return f"Q{m.group(1)}" if m else None


# 12-12: 한 로비 회사가 여러 회사를 한 고객 칸으로 맡은 신고 — 「YULCHON, LLC (FOR LG ENERGY SOLUTION, LTD. AND HANWHA
# SOLUTIONS CORP.)」의 금액이 한화솔루션 합계에 통째로 들어갔다. 금액을 회사별로 나눌 수 없으니 합계에 넣되 그 몫을 따로 적는다.
JOINT = re.compile(r"\((?:FOR|ON BEHALF OF)\b[^)]*\b(?:LTD|CORP|INC|CO|LLC|COMPANY|CORPORATION)\.?,?\s+(?:AND|&)\s+[^)]+\)", re.I)


# 12-20: 「CHARTWELL STRATEGY GROUP ON BEHALF OF HYUNDAI MOTOR COMPANY」(Capitol Resources 하도급)는 현대차가 낸 돈이라
# 현대차 자체 지출에 이미 들어 있다 — 고객 칸이 달라 따로 더해져 2026 Q3의 $45,000이 두 번 세어졌다(12-20 화면 $435,000).
# 'ON BEHALF OF·FOR 한 회사' 신고는 그 회사 칸으로 모아, 그 회사가 직접 낸 분기엔 자체 지출만 센다.
ON_BEHALF = re.compile(r"\b(?:ON BEHALF OF|FOR)\s+(.+)$", re.I)


def owner_key(cli):
    m = None if JOINT.search(cli) else ON_BEHALF.search(cli)
    return re.sub(r"\([^)]*\)|[^a-z0-9]", "", (m.group(1) if m else cli).lower())


def totals_of(filings, year):
    """분기 보고 목록 → {회사: {total, quarters{Q1..}, clients, filings}} (중복·이중 계산 제거)."""
    latest = {}
    for f in filings:
        if str(f.get("filing_year")) != str(year) or not isinstance(f, dict):
            continue
        q = quarter_of(f)
        kind, _ = kind_of(f)
        if not q or kind.startswith("새 등록"):
            continue
        reg = ((f.get("registrant") or {}).get("name") or "").strip()
        cli = ((f.get("client") or {}).get("name") or "").strip()
        self_filed = reg.lower() == cli.lower()
        beat = beat_of(cli, reg if self_filed else "")
        if not beat:
            continue
        key = (reg.lower(), cli.lower(), q)
        if key not in latest or posted_day(f) >= posted_day(latest[key][0]):
            latest[key] = (f, beat, self_filed)
    per = {}
    for (reg, cli, q), (f, beat, self_filed) in latest.items():
        amt = money(f.get("expenses")) if self_filed else money(f.get("income"))
        slot = per.setdefault((beat, owner_key(cli), q), {"self": None, "outside": 0, "n": 0, "under": 0, "joint": False, "names": []})
        slot["joint"] = slot["joint"] or bool(JOINT.search(cli))
        if cli not in slot["names"]:
            slot["names"].append(cli)
        slot["n"] += 1
        if amt is None:
            slot["under"] += 1   # 5천 달러 미만(금액 칸 비움) — 0으로 더하고 따로 센다
        if self_filed:
            slot["self"] = (slot["self"] or 0) + (amt or 0)
        else:
            slot["outside"] += amt or 0
    out = {}
    for (beat, _, q), v in per.items():
        amt = v["self"] if v["self"] is not None else v["outside"]
        c = out.setdefault(beat, {"total": 0, "quarters": {}, "clients": [], "filings": 0, "under": {}})
        c["total"] += amt
        c["quarters"][q] = c["quarters"].get(q, 0) + amt
        c["filings"] += v["n"]
        if v["under"]:
            c["under"][q] = c["under"].get(q, 0) + v["under"]
        if v["joint"] and amt:
            c.setdefault("joint", {})
            c["joint"][q] = c["joint"].get(q, 0) + amt
        for cli in v["names"]:
            if cli.upper() not in c["clients"]:
                c["clients"].append(cli.upper())
    for c in out.values():
        c["clients"] = c["clients"][:6]
        c["quarters"] = dict(sorted(c["quarters"].items()))
        if not c["under"]:
            del c["under"]
    return out


def totals_due(prev, now):
    at = str(prev.get("totalsAt") or "")
    if not at or not prev.get("totals"):
        return True
    try:
        last = dt.datetime.fromisoformat(at)
    except ValueError:
        return True
    # 분기 보고 마감(1·4·7·10월 20일) 뒤 열흘은 매일
    season = now.month in (1, 4, 7, 10) and 19 <= now.day <= 31
    return (now - last) >= dt.timedelta(days=1 if season else TOTALS_EVERY_DAYS)


def annual_totals(get, sleep, now, key=None):
    """올해·지난해 분기 보고 금액(출입처별). 반환 (totals, checks). 질의가 하나라도 실패하면 그 해는 '일부'로 적는다.
    읽은 분기 보고의 법안·접촉 기관 열쇠는 annual_totals.issue_keys에 둔다(지난 분기 비교용)."""
    annual_totals.issue_keys = {}
    headers = dict(UA)
    if key:
        headers["Authorization"] = f"Token {key}"
    # 1~2월엔 지난해 4분기 보고가 막 들어온다 — 지난해·그 전 해를 견주려고 세 해
    years = [now.year, now.year - 1] + ([now.year - 2] if now.month <= 2 else [])
    got = {y: [] for y in years}
    checks = []
    for y in years:
        failed = 0
        for q in QUERIES:
            url, params, pages = API, {"client_name": q, "filing_year": y, "page_size": 25, "ordering": "-dt_posted"}, 0
            while url and pages < TOTALS_MAX_PAGES:
                sleep(PAUSE)
                try:
                    r = get(url, params=params if pages == 0 else None, headers=headers, timeout=60)
                except Exception:  # noqa: BLE001
                    failed += 1
                    break
                pages += 1
                if r.status_code != 200:
                    failed += 1
                    if r.status_code == 429:
                        checks.append({"source": f"LDA 연간 합계 {y}", "status": "failed", "error": "HTTP 429"})
                        return None, checks
                    break
                data = r.json() if hasattr(r, "json") else {}
                res = [f for f in (data or {}).get("results") or [] if isinstance(f, dict)]
                got[y] += res
                nxt = (data or {}).get("next")
                url = nxt if str(nxt or "").startswith("https://lda.gov/") else None
        checks.append({"source": f"LDA 연간 합계 {y}", "status": "ok" if not failed else "partial", "returned": len(got[y]),
                       **({"error": f"질의 {failed}개 실패"} if failed else {})})
    annual_totals.issue_keys = issue_keys_of([f for y in years for f in got[y]], years)
    return {str(y): totals_of(got[y], y) for y in years}, checks


def last_deadline(day):
    """가장 최근 분기 보고 마감(1·4·7·10월 20일, 오늘 포함)."""
    return max(dt.date(y, m, 20) for y in (day.year - 1, day.year) for m in (1, 4, 7, 10) if dt.date(y, m, 20) <= day)


def run(now, previous=None, *, get=None, sleep=time.sleep, key=None):
    if get is None:
        import requests
        get = requests.get
    stamp = now.isoformat(timespec="seconds")
    prev = previous or {}
    first = "seen" not in prev
    seen = set(prev.get("seen") or [])
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).isoformat()
    items = {x["id"]: x for x in prev.get("items") or [] if isinstance(x, dict) and x.get("id") and str(x.get("firstSeen", "")) >= keep_from}
    since = (now.date() - dt.timedelta(days=WINDOW_DAYS)).isoformat()
    recent_from = (now.date() - dt.timedelta(days=RECENT_DAYS)).isoformat()
    checks, fresh, unordered = [], 0, 0
    for i, q in enumerate(QUERIES):
        if i:
            sleep(PAUSE)
        c = {"source": f"LDA client_name={q}", "status": "ok", "returned": 0, "beat": 0}
        try:
            res, pages = fetch(get, q, since, key, sleep)
        except Exception as ex:  # noqa: BLE001
            c.update(status="failed", error=str(ex)[:60] if isinstance(ex, RuntimeError) else type(ex).__name__)
            checks.append(c)
            if "HTTP 429" in c["error"]:
                break   # 호출 제한 — 이번 실행은 멈춘다(다음 실행에 다시)
            continue
        c["returned"], c["pages"] = len(res), pages
        # 12-20 radar_health: 'LDA client_name=POSCO: 정상 응답인데 0줄, 이전 4·4·4·4줄'이 형식 변경 의심으로 떴다 — 포스코는
        # 10-20 분기 보고뿐이라 60일 창에서 빠진 것. 마지막 분기 마감이 창 밖이면 0줄은 분기 사이 빈 기간이다(quietOk, screen.mjs returnedWatch)
        if not res and str(last_deadline(now.date())) < since:
            c["quietOk"] = "마지막 분기 보고 마감이 60일 창 밖 — 분기 사이 빈 기간"
        days = [posted_day(f) for f in res]
        if days != sorted(days, reverse=True):
            unordered += 1   # ordering이 안 먹으면(형식 변경) 알 수 있게 — 공개 로그엔 건수만
        for f in res:
            r = row_of(f)
            if not r["uuid"] or not r["posted"] or r["posted"] < since:
                continue
            beat = beat_of(r["client"], r["registrant"] if r["selfFiled"] else "")
            if not beat:
                continue
            c["beat"] += 1
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            r["company"] = beat
            r["baseline"] = first and r["posted"] < recent_from
            r["firstSeen"] = stamp
            if r["kind"].startswith("분기"):
                ni = new_issues(f, prev.get("issueKeys"))
                if ni is not None:
                    r["newIssues"] = ni
                    if ni["bills"] and r["tier"] != "A":
                        r["tier"] = "A"   # 처음 적힌 법안 — '△△법 로비 착수'
                        r["tierWhy"] = "지난 분기 보고에 없던 법안"
            r["text"] = event_text(r)
            items[r["id"]] = r
            if not r["baseline"]:
                fresh += 1
        checks.append(c)
    for x in items.values():   # 글 규칙을 고치면 저장된 신고 글도 새 규칙으로(신고 칸은 그대로 남아 있다)
        if x.get("client") and x.get("kind"):
            x["text"] = event_text(x)
    ok = [c for c in checks if c["status"] == "ok"]
    status = "ok" if len(ok) == len(QUERIES) else ("partial" if ok else "failed")
    if not ok and prev:
        return {**prev, "schema": SCHEMA, "generatedAt": stamp, "status": "failed", "checks": checks, "stale": True, "fresh": 0}
    kept = sorted(items.values(), key=lambda x: (x.get("posted") or "", x["id"]), reverse=True)[:300]
    totals, totals_at = prev.get("totals"), prev.get("totalsAt")
    issue_keys = dict(prev.get("issueKeys") or {})
    if ok and totals_due(prev, now) and not any("429" in str(c.get("error")) for c in checks):
        t, tchecks = annual_totals(get, sleep, now, key)
        checks += tchecks
        if t is not None and all(c["status"] == "ok" for c in tchecks):
            totals, totals_at = t, stamp   # 일부만 읽은 합계로 지난 합계를 덮지 않는다
        # 쟁점 열쇠는 읽은 만큼 더한다(앞 분기 비교용 — 일부만 읽어도 있는 칸은 맞다)
        issue_keys.update(annual_totals.issue_keys or {})
        floor = str(now.year - ISSUE_KEEP_YEARS)
        issue_keys = {k: v for k, v in issue_keys.items() if k.rsplit("|", 1)[-1][:4] >= floor}
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": checks, "baselineAt": prev.get("baselineAt") or stamp,
            **({"totals": totals, "totalsAt": totals_at} if totals else {}), **({"issueKeys": issue_keys} if issue_keys else {}),
            "windowDays": WINDOW_DAYS, "items": kept, "seen": sorted(seen)[-3000:], "fresh": fresh, "unordered": unordered,
            "rules": ["연방 로비공개법(LDA) 공개 신고(LDA.gov API). 새 등록(LD-1)은 로비 회사 고용·자체 로비 시작, 분기 보고(LD-2)는 금액·쟁점·접촉 기관.",
                      "금액은 신고 구간값(로비 회사 수입 또는 자체 지출) — 실제 지출 총액과 다를 수 있다. 쟁점 설명은 신고자가 쓴 글.",
                      "고객·등록자 이름이 출입처(미국 법인 포함) 규칙에 맞는 것만 — 계열사(현대로템·한화에어로스페이스·SK온 등)는 뺀다.",
                      "첫 실행은 기준선(게시일 14일 안은 새 항목). 조회 실패는 0건이 아니라 미확인."]}


def main():
    ap = argparse.ArgumentParser(description="미국 로비 공개(LDA) 감시(기자 전용 저장소로)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    import private_store
    now = now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    key = os.environ.get("LDA_API_KEY", "").strip() or None
    previous = None
    if token and not a.dry_run:
        try:
            previous = private_store.get("us-lobbying", token)
        except private_store.StoreError as e:
            print(f"::warning title=us-lobbying-state::이전 상태 조회 실패({e}) — 이번에는 저장하지 않는다(기준선을 다시 잡지 않으려고)")
            return 0
    doc = run(now, previous, key=key)
    ok = sum(1 for c in doc["checks"] if c["status"] == "ok")
    errs = sorted({c.get("error", "") for c in doc["checks"] if c["status"] != "ok"})
    # 공개 로그에는 건수만(회사·금액·쟁점은 찍지 않는다)
    print(f"::notice title=us-lobbying::상태 {doc['status']} · 질의 {ok}/{len(doc['checks'])} · 받은 신고 {sum(c.get('returned', 0) for c in doc['checks'])}"
          f" · 출입처 규칙 {sum(c.get('beat', 0) for c in doc['checks'])} · 저장 {len(doc.get('items') or [])} · 이번 새 신고 {doc.get('fresh', 0)}"
          f"{' · 게시순 아님 ' + str(doc.get('unordered')) if doc.get('unordered') else ''}{' · 오류 ' + ', '.join(errs)[:120] if errs else ''}"
          f" · 키 {'있음' if key else '없음(익명)'}")
    if a.dry_run or not token:
        if not token and not a.dry_run:
            print("::warning title=us-lobbying-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return 0
    if doc["status"] == "failed" and not previous:
        print("::warning title=us-lobbying::첫 실행 조회 실패 — 저장하지 않음(기준선을 실패로 잡지 않으려고)")
        return 0
    status = private_store.put("us-lobbying", doc, token)
    print(f"::notice title=us-lobbying-push::기자 전용 저장소 전송 HTTP {status}")
    return 0 if status == 200 else 1


if __name__ == "__main__":
    sys.exit(main())
