"""출입처 신용평가 내역(정기보고서 '신용평가에 관한 사항' 표) — 12-05.

회사채 증권신고서(bond_ratings.py)는 회사채를 낼 때만 등급을 보여 준다. 반기·사업보고서 'I. 회사의 개요'의
'신용평가에 관한 사항' 표에는 최근 3년 평가 내역(평가일·대상·등급·평가회사·본/정기/수시평가)이 다 적혀 있다
(12-05 확인: LG화학 반기 20260814002655 '사. 신용평가에 관한 사항 평가일 | 평가대상 등 | 평가대상의신용등급 | 평가회사(신용평가등급범위) |
평가구분 | 2026.06.23 | 회사채 | AA+ | NICE신용평가 | 정기평가 | 2026.06.18 | 회사채 | AA | 한국기업평가 | 정기평가 | …',
롯데케미칼 사업보고서 20260312001296 '(7) 신용평가에 관한 사항 … 2023. 2. 16. | 회사채 | AA+/N | 한국신용평가(AAA ~ D) | 본평가 | …').
롯데케미칼(20261113001597)·LG화학(20261116000765) 3분기보고서에는 이 표가 없었다 — 반기·사업보고서만, 가장 최근 것부터 표가 있는 것을 찾는다(최대 3개).

같은 평가사·같은 대상(회사채/기업어음·전단채/해외)에서 앞 평가와 등급·전망이 다른 줄을 '변동'으로 적는다. 평가사 누리집은 읽지 않는다.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import signal
import time

LIST_API = "https://opendart.fss.or.kr/api/list.json"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; rating history)"}
DOC_BUDGET = 45          # 한 실행에 여는 반기·사업보고서 원문(접수번호가 같으면 다시 안 연다) — 첫 실행 35곳+표 없는 곳 몇 개
PARSER = 5   # 5(12-05 다섯째): 머리 없이 이어지는 표(바로 앞이 평가 표일 때 — 한국타이어 한신평·NICE 줄). 4(12-05 넷째 실행): 'AA-/안정적'(HL만도), 표 여러 개 모두, 표 앞 제목 '(1) 회사채'(기아), 칸 안 줄바꿈·붙은 값 풀기(현대제철). 3(12-05 셋째 실행): 원문 XML 표 칸으로 읽기(칸 안 &cr; 줄을 줄별로 — 현대제철·HL만도), 칸 내용으로 역할 나누기. 2(12-05): 표 머리로 칸 순서 읽기·평가사 목록·평정·'24.05·평가월·보증 사채 등급 빼기·원문 명시 없음. 현대차 꼴 — '사. 신용등급 내역 … (1) 신용평가 평가일 | 평가대상유가증권 등 | 신용등급 | 평가회사 | 평가구분 | 2024-01-25 | 기업신용등급(ICR) | BBB+(Positive) | S&P(미국) | 수시평가 | … 2024-04-01 | AAA(안정적) | NICE신용평가 | 정기평가'
             # (20260814003521) — 표 이름이 다르고, 같은 대상이 이어지면 대상 칸을 비워 둔다(합친 칸) → 앞 줄 대상을 이어받는다
# 12-05 첫 수동 실행(47514239629)이 원문을 받다 25분 시간 제한에 걸려 아무것도 못 남겼다(바로 앞 push 실행은 같은 일을 3분 30초에 끝냄) —
# 원문 하나에 DOC_SECONDS, 전체에 TOTAL_SECONDS를 넘기면 그 회사는 '대기'로 두고 다음 실행에 읽는다
DOC_SECONDS = 90
TOTAL_SECONDS = 900   # 12-05: 파서 판을 올리면 35곳을 다시 읽는데 600초로는 23곳쯤에서 끊겼다(워크플로 제한 25분 안)


class _Late(Exception):
    reason = "시간 초과"


def _with_alarm(seconds, fn):
    """메인 스레드면 SIGALRM으로 seconds 뒤 _Late를 던진다(요청이 조금씩 받아 timeout=40이 안 걸리는 경우까지)."""
    try:
        old = signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(_Late()))
    except ValueError:   # 메인 스레드가 아니면 그냥
        return fn()
    signal.alarm(int(seconds))
    try:
        return fn()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
SECTION = re.compile(r"신용\s*평가에\s*관한\s*사항|신용\s*등급\s*(?:내역|현황|에\s*관한\s*사항)")
# 12-05 둘째 실행(47517428892)에서 본 표 꼴 — 칸 순서가 회사마다 다르다:
#   평가일·대상·등급·평가회사·평가구분(LG화학·롯데케미칼·현대차), 대상·평가일·평가회사·등급·평가구분(고려아연),
#   평가일·평가회사·등급·대상·평가구분(현대모비스로 보임), 구분(대상)·평가일·등급·평가기관·비고(영풍), 평가월(포스코홀딩스), ''24.05'(금호타이어),
#   '본평정·정기평정'(HD현대오일뱅크·SK이노베이션), 'A / Stable'(금호타이어), '(U) AA-'(영풍)
# → 표 머리에서 칸 순서를 읽어 그 순서대로 줄을 맞춘다. 평가사 이름은 정해진 목록으로 찾는다(칸 경계가 없는 글에서도 끊기게).
DATE = r"(?:(?P<y>20\d{2})|['’‘`](?P<yy>\d{2}))\s*[.\-/년]\s*(?P<m>\d{1,2})(?:\s*[.\-/월]\s*(?P<d>\d{1,2}))?\s*[.일월]?"
KIND = r"(?P<kind>본\s*평[가정]|정기\s*평[가정]|수시\s*평[가정]|예비\s*평[가정]|정기|수시|본)(?![가-힣])"
OBJ = r"(?P<obj>[가-힣][가-힣()·A-Za-z\s]{1,30}?)"
GRADE = r"(?<![A-Za-z0-9(])(?P<grade>(?:\(\s*[A-Z]\s*\)\s*)?[A-Da-d][A-Za-z]{0,3}[0-9]?[+\-0]?(?:\s*/\s*(?:[A-Za-z]{1,10}|안정적|긍정적|부정적|유동적))?(?:\s*\(\s*[가-힣A-Za-z]{2,10}\s*\))?)(?![A-Za-z0-9+\-])"
AGENCY_RX = (r"(?P<agency>(?:한국기업평가|한국신용평가|NICE\s*신용평가|나이스\s*신용평가|NICE|S\s*&\s*P|Standard\s*&\s*Poor'?s|Moody'?s|무디스|Fitch|피치|한기평|한신평)"
             r"(?:\s*(?:㈜|\(주\)|주식회사))?(?:\s*\(\s*[^)]{1,15}\))?)")
SEP = r"\s*\|?\s*"
HEAD_ROLES = [("date", r"평\s*가\s*[일월]|평\s*정\s*일"), ("grade", r"(?:평가\s*대상\s*(?:유가\s*증권\s*)?의\s*)?신\s*용\s*등\s*급(?!\s*범위)|평가\s*등급"),
              ("agency", r"평\s*가\s*(?:회\s*사|기\s*관)|신용\s*평가\s*(?:회사|기관)"), ("obj", r"평\s*가\s*대\s*상(?!\s*(?:유가\s*증권\s*)?의\s*신용)"),
              ("kind", r"평\s*가\s*구\s*분|구\s*분|비\s*고")]
DEFAULT_ORDER = ["date", "obj", "grade", "agency", "kind"]
# 대목 이름이 '사. 신용평가'뿐인 보고서(두산에너빌리티 20260814003782 '사. 신용평가 당 반기말 현재 …') — 표 머리 자체로 찾는다
FALLBACK = re.compile(r"평\s*가\s*일\s*\|?\s*평\s*가\s*대\s*상[^|]{0,20}?\|?\s*[^|]{0,25}?신\s*용\s*등\s*급[^|]{0,5}\|?\s*평\s*가\s*(?:회\s*사|기\s*관)")


def header_order(head):
    """표 머리 글(첫 날짜 앞)에서 칸 순서. '평가대상'이 있으면 '구분'은 평가구분, 없으면 맨 앞 '구분'은 대상(영풍)."""
    # 표 머리는 첫 칸 이름(평가일·평가월·평가대상·구분)부터 — 그 앞 제목('(1) 국내 신용평가 기관' — SK이노베이션)은 칸 이름이 아니다
    # 같은 대목에 '등급의 정의' 표가 먼저 오기도 한다(넥센타이어 — '평가회사 평가대상유가증권 신용등급 등급의 정의 비고' 뒤에 실제 표) —
    # 날짜 앞 마지막 '평가일' 칸 이름부터, 바로 앞(30자 안)에 '평가대상 …'·'구 분' 칸이 있으면 거기부터(고려아연·영풍)
    ds = list(re.finditer(r"평\s*가\s*[일월]|평\s*정\s*일", head))
    if ds:
        st = ds[-1].start()
        back = re.search(r"(?:평\s*가\s*대\s*상[^|]{0,15}?|구\s*분)\s*\|?\s*$", head[max(0, st - 30): st])
        head = head[max(0, st - 30) + back.start() if back else st:]
    else:
        st = re.search(r"평\s*가\s*대\s*상|구\s*분", head)
        head = head[st.start():] if st else head
    found = []
    taken = []
    for role, rx in HEAD_ROLES:
        for m in re.finditer(rx, head):
            if any(a <= m.start() < b for a, b in taken):
                continue
            found.append((m.start(), role, m.group(0)))
            taken.append((m.start(), m.end()))
            break
    found.sort()
    roles = [r for _, r, _ in found]
    if "obj" not in roles and roles and roles[0] == "kind":     # 영풍: '구 분 | 평가일 | 신용등급 | 평가기관 | 비고'
        roles[0] = "obj"
        k = re.search(r"비\s*고", head)
        if k:
            roles.append("kind")
    if not {"date", "grade", "agency"} <= set(roles):
        return DEFAULT_ORDER
    return list(dict.fromkeys(roles))


def row_regex(order):
    piece = {"date": DATE, "obj": f"(?:{OBJ}{SEP})?", "grade": GRADE, "agency": AGENCY_RX,
             "kind": f"(?:{KIND}|[^0-9|]{{0,30}}?)"}
    parts = []
    for r in order:
        parts.append(piece[r] if r == "obj" else piece[r] + SEP)
    return re.compile("".join(parts))


AGENCY = [("한기평", r"한국기업평가|한기평"), ("한신평", r"한국신용평가|한신평"), ("NICE", r"NICE|나이스"),
          ("S&P", r"S\s*&\s*P|스탠더드|Standard"), ("무디스", r"Moody|무디스"), ("피치", r"Fitch|피치")]
OUT_LETTER = {"S": "안정적", "P": "긍정적", "N": "부정적", "D": "유동적", "STABLE": "안정적", "POSITIVE": "긍정적", "NEGATIVE": "부정적", "DEVELOPING": "유동적"}
ORDER = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-", "B+", "B", "B-", "CCC", "CC", "C", "D"]
MOODY = {"Aaa": "AAA", "Aa1": "AA+", "Aa2": "AA", "Aa3": "AA-", "A1": "A+", "A2": "A", "A3": "A-", "Baa1": "BBB+", "Baa2": "BBB", "Baa3": "BBB-",
         "Ba1": "BB+", "Ba2": "BB", "Ba3": "BB-"}


def agency_of(s):
    for short, pat in AGENCY:
        if re.search(pat, s or "", re.I):
            return short
    return re.sub(r"\(.*", "", s or "").strip()[:12] or "기타"


def split_grade(g):
    """'AA+/N' → ('AA+', '부정적'), 'AA0(안정적)' → ('AA', '안정적'), 'Baa1' → ('Baa1', '')."""
    g = (g or "").strip()
    out = ""
    m = re.search(r"/\s*([A-Za-z가-힣]+)\s*$", g)
    if m:
        out = OUT_LETTER.get(m.group(1).upper(), m.group(1))
        g = g[: m.start()].strip()
    m = re.search(r"\(\s*([가-힣A-Za-z]+)\s*\)\s*$", g) or re.search(r"\s+(안정적|긍정적|부정적|유동적|Stable|Positive|Negative|Developing)\s*$", g, re.I)
    if m:
        out = OUT_LETTER.get(m.group(1).upper(), m.group(1))
        g = g[: m.start()].strip()
    if re.fullmatch(r"(AAA|AA|A|BBB|BB|B)0", g):
        g = g[:-1]
    return g, out


def kind_of_obj(obj):
    o = re.sub(r"\s", "", obj or "")
    if re.search(r"후순위|신종|영구|하이브리드|자본증권", o):
        return "후순위·신종"
    if re.search(r"기업어음|전자단기|단기사채|CP", o):
        return "단기"
    if re.search(r"해외|외화|기업신용|발행자|Issuer|ICR|장기", o, re.I):
        return "기업·해외"
    return "회사채" if re.search(r"회사채|사채|채권", o) else o[:10] or "기타"


NONE_STATED = re.compile(r"평가를\s*받은\s*(?:사실|내역)이\s*없|신용\s*평가\s*(?:를\s*)?받은\s*내역이\s*없|내역이\s*없습니다|해당\s*사항\s*(?:이\s*)?없|기재를\s*생략")


def parse_rows(text):
    """'신용평가에 관한 사항' 표 줄 → [{'date','obj','cat','grade','outlook','agency','kind'}].
    표 이름이 없으면 None, 이름은 있는데 줄이 없으면 []."""
    m = SECTION.search(text or "") or FALLBACK.search(text or "")
    if not m:
        return None
    sec = text[m.end() if m.re is SECTION else m.start(): (m.end() if m.re is SECTION else m.start()) + 25000]
    first = re.search(DATE, sec)
    order = header_order(sec[: first.start()] if first else sec[:600])
    rx = row_regex(order)
    rows, last_obj, prev_end = [], "", 0
    caption = re.compile(r"\(\s*\d\s*\)\s*(회사채|기업어음|전자단기사채|단기사채|기업신용(?:등급|평가)?|해외\s*신용\s*등급|신종자본증권|후순위[가-힣]*)")
    for r in rx.finditer(sec):
        cap = caption.findall(sec[prev_end: r.start()])   # '(1) 회사채 | 평가일 …', '(2) 기업어음 …'(기아) — 대상 칸 대신 표 제목
        if cap:
            last_obj = cap[-1]
        prev_end = r.end()
        try:
            y = int(r.group("y")) if r.group("y") else 2000 + int(r.group("yy"))
            mo, d = int(r.group("m")), int(r.group("d") or 1)
            day = dt.date(y, mo, d)
        except (ValueError, TypeError):
            continue
        date = day.isoformat() if r.group("d") else day.isoformat()[:7]
        grade, outlook = split_grade(re.sub(r"^\(\s*[A-Z]\s*\)\s*", "", r.group("grade")))
        g = r.groupdict()
        obj = re.sub(r"\s+", " ", g.get("obj") or "").strip() or last_obj   # 대상 칸이 비면(합친 칸) 앞 줄 대상
        last_obj = obj
        kind = re.sub(r"\s", "", g.get("kind") or "").replace("평정", "평가")
        rows.append({"date": date, "obj": obj, "cat": kind_of_obj(obj), "grade": grade, "outlook": outlook,
                     "agency": agency_of(r.group("agency")), "kind": kind})
    return rows


# 12-05 셋째 실행(PARSER 2, 표 읽음 25·표 없음 10): 현대제철(20260814003379)은 한 칸에 여러 줄이 &cr;로 들어 있어
# 글로 풀면 '2024.01.092024.06.27…' 처럼 붙고, 현대모비스(20260814004065)는 '평가일 | 신용평가전문기관명 | 신용등급 | 평가대상 | 평가구분' 꼴이었다 —
# 원문 XML의 표 칸(<TD>·<TE>·<TU>·<TH>)을 그대로 읽고, 칸 안 줄(&cr;·<BR>)은 같은 수끼리 줄별로 맞춘다. 칸이 무엇인지는 내용으로 가린다
# (날짜·평가사 이름·평가구분·등급 꼴, 나머지는 대상). 빠진 칸(합친 칸)은 앞 줄 값을 이어받는다.
XTABLE = re.compile(r"(?is)<TABLE\b.*?</TABLE>")
XROW = re.compile(r"(?is)<TR\b.*?</TR>")
XCELL = re.compile(r"(?is)<(TD|TE|TU|TH)\b[^>]*>(.*?)</\1>")
H_DATE = re.compile(r"평\s*가\s*[일월]|평\s*정\s*일")
H_GRADE = re.compile(r"신\s*용\s*등\s*급|평가\s*등급|등\s*급")
H_AGENCY = re.compile(r"평\s*가\s*(?:회\s*사|기\s*관)|전문\s*기관|신용\s*평가\s*사")
F_DATE = re.compile(r"\s*" + DATE.replace("(?P<y>", "(?:").replace("(?P<yy>", "(?:").replace("(?P<m>", "(?:").replace("(?P<d>", "(?:") + r"\s*")
F_GRADE = re.compile(r"\s*(?:\(\s*[A-Z]\s*\)\s*)?[A-Da-d][A-Za-z]{0,3}[0-9]?[+\-0]?(?:\s*/\s*(?:[A-Za-z]{1,10}|안정적|긍정적|부정적|유동적)|\s*\(\s*[가-힣A-Za-z]{2,10}\s*\)"
                     r"|\s+(?:안정적|긍정적|부정적|유동적|Stable|Positive|Negative|Developing))?\s*", re.I)
F_KIND = re.compile(r"\s*(?:본|정기|수시|예비)\s*평[가정]\s*|\s*(?:정기|수시|본)\s*")


OBJ_WORDS = re.compile(r"전자단기사채|단기사채|기업어음|회사채|기업신용등급|기업신용평가|신종자본증권|후순위사채")
G_ANY = re.compile(r"(?:\(\s*[A-Z]\s*\)\s*)?(?<![A-Za-z])[A-Da-d][A-Za-z]{0,3}[0-9]?[+\-0]?(?:\s*/\s*(?:[A-Za-z]{1,10}|안정적|긍정적|부정적|유동적)"
                   r"|\s*\(\s*[가-힣A-Za-z]{2,10}\s*\)|\s+(?:안정적|긍정적|부정적|유동적))?(?![a-z0-9])")


def _explode(v):
    """칸 안 줄이 붙어 버린 값(현대제철 '2024.01.092024.06.27…', '회사채기업어음회사채…', 'AA 안정적A1AA 안정적…')을 같은 종류끼리 나눈다."""
    for rx in (re.compile(DATE), re.compile(AGENCY_RX), re.compile(r"(?:본|정기|수시|예비)\s*평[가정]"), OBJ_WORDS):
        got = [m.group(0).strip() for m in rx.finditer(v)]
        if len(got) >= 2 and len("".join(got).replace(" ", "")) >= len(v.replace(" ", "")) * 0.8:
            return got
    got = [m.group(0).strip() for m in G_ANY.finditer(v)]
    if len(got) >= 2 and len("".join(got).replace(" ", "")) >= len(v.replace(" ", "")) * 0.9:
        return got
    return [v]


def _items(cell):
    c = re.sub(r"(?i)<br\s*/?>|</?P\b[^>]*>|[\r\n]+", "&cr;", cell)
    c = re.sub(r"<[^>]+>", " ", c)
    out = []
    for t in c.split("&cr;"):
        t = re.sub(r"\s+", " ", html.unescape(t)).strip()
        if t:
            out.extend(_explode(t))
    return out


def _role(v):
    if F_DATE.fullmatch(v):
        return "date"
    if re.search(AGENCY_RX, v):
        return "agency"
    if F_KIND.fullmatch(v):
        return "kind"
    if re.fullmatch(r"\s*(?:CP|ABCP|ICR|STB|ABSTB|MTN|FRN)\s*", v, re.I):   # 대상 약어가 등급 꼴로 보이지 않게
        return "obj"
    if F_GRADE.fullmatch(v):
        return "grade"
    return "obj" if re.search(r"[가-힣A-Za-z]", v) else None


def parse_rows_markup(markup):
    """원문 XML에서 '신용평가에 관한 사항'(또는 표 머리로 찾은) 표 → 줄 목록. 표를 못 찾으면 None."""
    if not markup or "<" not in markup:
        return None
    m = SECTION.search(re.sub(r"<[^>]+>", "", markup[:3_000_000]))
    # 태그를 뺀 글에서 찾은 위치는 원문 위치와 다르다 — 대목 이름 앞뒤로 표를 찾되, 머리가 맞는 표만 쓴다
    found = []
    prev_hit, prev_end = False, 0
    for tm in XTABLE.finditer(markup):
        gap = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup[prev_end: tm.start()])).strip() if prev_hit else ""
        near = prev_hit and len(gap) <= 60 and not re.search(r"[IVX]+\.|[가-하]\.\s|\d+\.\s", gap)   # 바로 붙은 표만(사이에 새 대목 제목이 없음)
        prev_end = tm.end()
        t = tm.group(0)
        # 표 바로 앞 제목 '(1) 회사채'·'(2) 기업어음'(기아 — 대상 칸 없이 표마다 대상)
        before = re.sub(r"<[^>]+>", " ", markup[max(0, tm.start() - 300): tm.start()])
        cap = re.findall(r"\(\s*\d\s*\)\s*(회사채|기업어음|전자단기사채|단기사채|기업신용(?:등급|평가)?|신종자본증권|후순위[가-힣]*)", before)
        rows = [[_items(c[1]) for c in XCELL.findall(r)] for r in XROW.findall(t)]
        head_i = next((i for i, cells in enumerate(rows) if (lambda h: H_DATE.search(h) and H_GRADE.search(h) and H_AGENCY.search(h) and not re.search(r"등급의\s*정의", h))(
            " ".join(" ".join(c) for c in cells))), None)
        if head_i is None:
            # 12-05 다섯째 실행: 한국타이어(20260814003878)는 한기평 줄만 읽혔다 — 한신평·NICE 줄이 머리 없는 다음 표로 이어지는 것으로 보인다(가설).
            # 바로 앞 표가 평가 표였을 때만 머리 없는 표도 줄 단위로 읽는다(날짜·등급·평가사가 다 있는 줄만 남으므로 엉뚱한 표는 거의 안 걸린다)
            if not near:
                prev_hit = False
                continue
            head_i = -1
        out, last = [], ({"obj": cap[-1]} if cap else {})
        for cells in rows[head_i + 1:]:
            n = max((len(c) for c in cells), default=0)
            stacked = n > 1 and sum(1 for c in cells if len(c) == n) >= 2
            lines = [[(c[i] if len(c) == n else (c[0] if len(c) == 1 else "")) for c in cells] for i in range(n)] if stacked else [[" ".join(c) for c in cells]]
            for vals in lines:
                rec = {}
                for v in vals:
                    r = _role(v) if v else None
                    if r and r not in rec:
                        rec[r] = v
                if "grade" not in rec or ("agency" not in rec and "agency" not in last):
                    continue
                for k in ("date", "obj", "agency", "kind"):
                    if k not in rec and k in last:
                        rec[k] = last[k]
                if "date" not in rec:
                    continue
                last = dict(rec)
                dm = re.match(DATE, rec["date"].strip())
                try:
                    y = int(dm.group("y")) if dm.group("y") else 2000 + int(dm.group("yy"))
                    day = dt.date(y, int(dm.group("m")), int(dm.group("d") or 1))
                except (ValueError, TypeError, AttributeError):
                    continue
                grade, outlook = split_grade(re.sub(r"^\(\s*[A-Z]\s*\)\s*", "", rec["grade"]))
                obj = rec.get("obj", "")
                out.append({"date": day.isoformat() if dm.group("d") else day.isoformat()[:7], "obj": obj, "cat": kind_of_obj(obj), "grade": grade,
                            "outlook": outlook, "agency": agency_of(rec["agency"]), "kind": re.sub(r"\s", "", rec.get("kind", "")).replace("평정", "평가")})
        prev_hit = bool(out)
        found.extend(out)     # 12-05: 회사채·기업어음 표가 따로인 회사(한국타이어·한화솔루션) — 머리가 맞는 표는 모두
    if found:
        return found
    return None if not m else []


def drop_guaranteed(rows):
    """같은 평가사·같은 날 회사채 등급이 둘 이상이면 높은 쪽은 보증 사채 등급(12-05: 롯데케미칼 2026-06-12 한신평 AAA와 AA-) —
    그 등급의 회사채 줄을 모든 평가사에서 뺀다. (줄, 뺀 등급들)."""
    by = {}
    for r in rows:
        if r["cat"] == "회사채":
            by.setdefault((r["agency"], r["date"]), set()).add(r["grade"])
    g = set()
    for grades in by.values():
        if len(grades) > 1:
            ranked = sorted(grades, key=lambda x: scale(x) if scale(x) is not None else 99)
            g.update(ranked[:-1])
    return [r for r in rows if not (r["cat"] == "회사채" and r["grade"] in g)], sorted(g)


def scale(g):
    g = MOODY.get(g, g)
    return ORDER.index(g) if g in ORDER else None


def changes_of(rows):
    """같은 평가사·같은 대상 묶음에서 앞 평가와 등급·전망이 다른 줄 → [{'date','agency','cat','from','to','kind','dir'}] (날짜 순)."""
    out = []
    groups = {}
    for r in sorted(rows, key=lambda x: x["date"]):
        groups.setdefault((r["agency"], r["cat"]), []).append(r)
    for (ag, cat), rs in groups.items():
        for a, b in zip(rs, rs[1:]):
            if a["grade"] == b["grade"] and (a["outlook"] == b["outlook"] or not a["outlook"] or not b["outlook"]):
                continue
            sa, sb = scale(a["grade"]), scale(b["grade"])
            d = "up" if sa is not None and sb is not None and sb < sa else "down" if sa is not None and sb is not None and sb > sa else \
                "outlook" if a["grade"] == b["grade"] else "other"
            fa = a["grade"] + (f"({a['outlook']})" if a["outlook"] else "")
            fb = b["grade"] + (f"({b['outlook']})" if b["outlook"] else "")
            out.append({"date": b["date"], "agency": ag, "cat": cat, "from": fa, "to": fb, "kind": b["kind"], "dir": d})
    return sorted(out, key=lambda x: x["date"], reverse=True)


def latest_of(rows):
    """대상별·평가사별 가장 최근 등급."""
    last = {}
    for r in sorted(rows, key=lambda x: x["date"]):
        last.setdefault(r["cat"], {})[r["agency"]] = {"grade": r["grade"], "outlook": r["outlook"], "date": r["date"], "kind": r["kind"]}
    return last


def periodic_reports(get, key, code, today, *, sleep):
    """최근 400일 정기공시(A) — 새것부터 [(rcept, report_nm)]. ('ok', list) | ('failed', 사유)."""
    try:
        body = get(LIST_API, params={"crtfc_key": key, "corp_code": code, "bgn_de": (today - dt.timedelta(days=400)).strftime("%Y%m%d"),
                                     "end_de": today.strftime("%Y%m%d"), "pblntf_ty": "A", "page_count": 100}, headers=UA, timeout=30).json()
    except Exception as e:  # noqa: BLE001
        return "failed", type(e).__name__
    sleep(0.3)
    st = str(body.get("status") or "")
    if st == "013":
        return "ok", []
    if st != "000":
        return "failed", f"DART {st}"
    rows = [(str(r.get("rcept_no")), re.sub(r"\s+", " ", str(r.get("report_nm") or "")).strip()) for r in body.get("list") or []
            if re.search(r"사업보고서|반기보고서", str(r.get("report_nm") or ""))]   # 분기보고서는 이 표를 뺀다(12-05: 롯데케미칼·LG화학 3분기 둘 다 없음)
    return "ok", sorted(rows, reverse=True)


def new_changes(changes, old, rcept, now):
    """새 정기보고서에 처음 적힌 등급·전망 변동 — 앞 보고서 결과가 있을 때만(첫 실행은 기준선, AGENTS.md 12-01 규칙).
    앞 보고서 줄에 같은 날짜·평가사·대상 줄이 없던 변동만. 같은 보고서를 다시 읽은 것(파서 판 올림)은 새 보고서가 아니다."""
    if not old.get("rows") or not old.get("rcept") or old.get("rcept") == rcept:
        return []
    seen = {(r.get("date"), r.get("agency"), r.get("cat")) for r in old["rows"]}
    stamp = now.isoformat(timespec="seconds")
    return [{**c, "detectedAt": stamp, "prevRcept": old["rcept"]} for c in changes if (c["date"], c["agency"], c["cat"]) not in seen][:10]


def build_history(key, *, codes, get, documents, plain, now, previous=None, sleep=time.sleep, show_name=lambda x: x, clock=time.monotonic):
    """{'companies': {회사: {...}}, 'checks': [...]} — 회사마다 표가 있는 가장 최근 정기보고서 하나."""
    prev = {c: v for c, v in ((previous or {}).get("companies") or {}).items()}
    budget = DOC_BUDGET
    deadline = clock() + TOTAL_SECONDS
    out, failed, docfail, pending = {}, [], [], []
    for name, code in codes.items():
        show = show_name(name)
        st, reps = periodic_reports(get, key, code, now.date(), sleep=sleep)
        if st != "ok":
            failed.append(f"{show}({reps})")
            if show in prev:
                out[show] = prev[show]
            continue
        old = prev.get(show) or {}
        tried = set(old.get("noTable") or []) if old.get("parser") == PARSER else set()   # 읽기 규칙이 바뀌면 '표 없음'도 다시 본다(12-05: 현대차가 1판 기억에 막힘)
        rec = None
        for rcept, nm in reps[:3]:
            if old.get("rcept") == rcept and old.get("parser") == PARSER:
                rec = old
                break
            if rcept in tried:
                continue
            if budget <= 0 or clock() > deadline:
                pending.append(show)
                rec = old or None
                break
            budget -= 1
            try:
                markup = _with_alarm(DOC_SECONDS, lambda: " ".join(d for d in documents(get, key, rcept) if isinstance(d, str)))
                text = plain(markup)
            except Exception as e:  # noqa: BLE001
                docfail.append(f"{show}({getattr(e, 'reason', type(e).__name__)})")
                rec = old or None
                break
            sleep(0.5)
            rows = parse_rows_markup(markup)
            if not rows:
                rows = parse_rows(text)
            if rows is None:
                tried.add(rcept)
                continue
            if not rows:
                # 12-05 push 실행: 표 읽음 14·표 없음 14 — 표 이름은 있는데 줄 모양이 달라 못 읽은 곳을 '표 없음'과 섞지 않는다(앞부분을 남겨 원문과 대조).
                # '평가 받은 내역이 없습니다'·'해당사항 없음'(KG스틸·동국씨엠·동국제강·동성케미칼)은 원문 명시 없음으로
                m = SECTION.search(text)
                head = re.sub(r"\s+", " ", text[m.end(): m.end() + 400]).strip()
                rec = {"rcept": rcept, "report": nm, "parser": PARSER, "rows": [], "changes": [], "latest": {},
                       "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}",
                       **({"noneStated": True, "note": "신용평가 받은 내역 없음(원문 명시)"} if NONE_STATED.search(head[:300])
                          else {"unparsed": head, "note": "표는 있는데 줄을 못 읽음 — 원문 확인"})}
                break
            kept, gg = drop_guaranteed(rows)
            changes = changes_of(kept)
            rec = {"rcept": rcept, "report": nm, "parser": PARSER, "rows": rows[:80], "changes": changes[:20],
                   "latest": latest_of(kept), **({"guaranteedGrades": gg} if gg else {}),
                   "firstSeen": old.get("firstSeen") if old.get("rcept") == rcept else now.isoformat(timespec="seconds"),
                   "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}"}
            fresh = new_changes(changes, old, rcept, now)
            if fresh:
                rec["newChanges"] = fresh
            elif old.get("rcept") == rcept and old.get("newChanges"):
                rec["newChanges"] = old["newChanges"]      # 같은 보고서를 다시 읽어도(파서 판 올림) 처음 본 시각은 그대로
            break
        if rec:
            out[show] = {**rec, "noTable": sorted(tried)[-6:]}
        elif tried:
            out[show] = {"noTable": sorted(tried)[-6:], "note": "최근 정기보고서 3개에 '신용평가에 관한 사항' 표 없음(등급이 없는 회사일 수 있음)"}
    checks = [{"source": "DART 정기보고서 목록(신용평가 내역)", "status": "partial" if failed else "ok", "failed": failed},
              {"source": "DART 정기보고서 원문(신용평가에 관한 사항)", "status": "partial" if docfail or pending else "ok",
               "failed": docfail, **({"pending": pending} if pending else {})}]
    return {"companies": dict(sorted(out.items())), "checks": checks}
