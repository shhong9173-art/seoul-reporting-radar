"""출입처 유럽(EP)·국제(WO)·미국(US) 특허 공개 감시 — EPO OPS 3.2(Open Patent Services), 주 1회(토 06:40 KST).

- EP 공개는 보통 수요일, WO(PCT) 공개는 목요일이라 금요일 밤(유럽 시간) 뒤에 읽는다.
- 검색: GET /rest-services/published-data/search/biblio?q=pa="…" and pd within "시작 끝" and (pn=EP or pn=WO)
  — 한 쪽 100건(X-OPS-Range), 회사당 최대 3쪽. 0건은 HTTP 404(SERVER.EntityNotFound)로 온다.
- 공정 이용(Fair use charter): 응답마다 X-Throttling-Control('idle|busy|overloaded (… search=green:30)')을 읽어
  검색이 red·black이거나 403(CLIENT.RobotDetected 등)이면 그 자리에서 멈춘다. 남은 회사는 대기(0건 아님 — 미확인)로 두고
  같은 주말 재시도 칸(토 14:40·일 06:40)에 그 회사들만 다시 묻는다. 회피·반복 호출은 하지 않는다(11-10 탐침: 1.2초 간격에서 robot 판정).
  12-20: EPO가 연속 두 번 거절하면(403·검색 black) 그 주말 남은 재시도는 쉬고 다음 정기 칸(토 06:40)에 전체 한 번만 묻는다.
- OPS 약관 3.2: 자료 그 자체를 공개하지 않는다 — 결과는 기자 전용 저장소(epo-patents)에만, Actions 로그엔 건수만.
- 키·토큰은 저장·출력하지 않는다.
- 12-18 미국 공개(US): 경쟁지 '美 특허 공개' [단독](8~12월 출입처 5건 — 현대차·기아 다중 로봇 제어·말로 하는 차량 제어·운전 손잡이,
  한화솔루션 태양전지 신소재 2건)을 레이더가 못 잡았다. 같은 OPS 검색을 pn=US로 회사마다 따로 묻는다(EP·WO와 묶으면 현대차·기아가
  3쪽을 넘는다). 미국 공개는 건수가 많아 짧게 읽고(21일 창, 4쪽까지) 짧게 둔다(35일). 회사마다 첫 미국 조회는 기준선(새 공개로 안 셈).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "data" / "epo_ops_watch.json"
TOKEN_URL = "https://ops.epo.org/3.2/auth/accesstoken"
SEARCH_URL = "https://ops.epo.org/3.2/rest-services/published-data/search/biblio"
UA = "seoul-reporting-radar/1.0 (+https://github.com/shhong9173-art/seoul-reporting-radar)"
KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "epo_patents/v1"
FEED = "epo-patents"
PAGE = 100
MAX_PAGES = 3
FIRST_DAYS = 120     # 회사 기준선(처음 성공한 실행)
WINDOW_DAYS = 35     # 이후 주간 창 — 색인이 늦게 붙는 공개까지 5주 겹쳐 읽는다
KEEP_DAYS = 200
MAX_FILINGS = 4000
SEEN_KEEP = 8000
RETRY_DAYS = 3       # 직전 결과가 3일 안이고 완료가 아니면 실패·대기한 회사만 다시
MIN_GAP = 3.0
RECENT_NEW_DAYS = 14   # 첫 실행 기준선에서도 공개일이 이 안이면 새 공개(AGENTS.md 12-01)
US_WINDOW_DAYS = 21  # 미국 공개 창(매주 3주를 겹쳐 읽음 — 색인이 늦게 붙는 공개까지)
US_MAX_PAGES = 4
US_KEEP_DAYS = 35
RUN_BUDGET_SEC = 25 * 60   # 12-18: 실행 시간 예산 — 넘으면 남은 회사는 묻지 않고 대기(같은 주말 재시도 칸에서 그 회사만 이어 읽음).
                           # 작업 제한(45분)에 걸려 그때까지 읽은 결과까지 통째로 잃지 않게(EPO가 바쁘면 검색 간격이 10~24초로 늘어난다)
MAX_BYTES = 1_800_000   # Worker 저장 한도 2,000,000바이트 아래로

KIPRIS_FILES = (ROOT / "digests" / "patent_hunt_latest.json", ROOT / "digests" / "patent_hunt_weekly_latest.json")
KIPRIS_ALIAS = {"한국타이어앤테크놀로지": "한국타이어", "포스코홀딩스": "포스코"}   # 특허 감시(KIPRIS) 회사 이름 → 이 감시 이름
NEW_FIELD_AFTER_DAYS = 180   # 기술 분야 이력이 이만큼 쌓인 뒤부터 '처음 보는 기술 분야'를 붙인다(짧은 이력의 헛신호 막기)

RULES = [
    "특허 공개는 출원 뒤 약 18개월(또는 조기 공개)에 나오는 공보다. 개발 완료·양산·사업 진출이 아니다.",
    "미국(US) 공개는 미국 특허청 출원 공개(A1)·등록(B)이다. 회사마다 따로 최근 21일을 읽고 35일만 둔다(건수가 많다). 첫 미국 조회는 기준선.",
    "EP는 유럽특허청 공개, WO는 PCT 국제출원 공개다. 같은 패밀리의 국내(KR) 출원이 KIPRIS에 먼저 공개됐을 수 있다 — 우선권 번호로 확인.",
    "'새 공개'는 이 감시가 처음 본 공개번호다. 회사마다 처음 성공한 조회(최근 120일, 미국은 21일)는 기준선이라 새 공개로 치지 않는다 — 단 공개일이 지난 14일 안인 공개는 첫 조회에서도 새 공개다.",
    "출원인 검색(pa=)은 낱말로 넓게 맞아 회사 규칙으로 다시 거른다. 공동 출원(현대차·기아, 대학·연구소)은 해당 회사 모두에 붙는다.",
    "조회 실패·EPO 서버 과부하로 멈춘 회사는 0건이 아니라 미확인.",
    "국내 공개 연결: 우선권의 한국 출원번호가 레이더 특허 감시(KIPRIS, 최근 약 35일 공개)에 있으면 그 국내 공개(한글 제목)를 붙인다. 없으면 '국내 우선권(레이더 창 밖)' — 국내 미공개이거나 창 밖, KIPRIS에서 출원번호로 확인.",
    "우선권 갈래: 한국 출원이 없으면 한국 특허청에 낸 PCT(국내 출원 먼저일 수 있음) → 국제사무국 등 다른 수리관청 PCT(먼저 낸 곳 미확인) → 외국 출원(유럽·미국 등에 먼저 냈을 수 있음 — 해외 연구소 출원 등, 회사 확인).",
    "처음 보는 기술 분야: 회사의 EP·WO·국내 공개 IPC(앞 네 자리) 이력에 없던 분야. 이력이 180일 쌓인 뒤부터 붙인다. 새 사업 단서일 뿐 진출 확정이 아니다.",
    "EPO OPS 약관 3.2: 자료 그 자체를 공개하지 않는다 — 기자 전용 저장소에만 둔다(공개 저장소·Pages·공개 도구에 싣지 않음).",
]


class TokenError(RuntimeError):
    pass


def now_kst():
    return dt.datetime.now(KST)


def as_list(x):
    return x if isinstance(x, list) else ([x] if x else [])


def _t(v):
    if isinstance(v, dict):
        v = v.get("$")
    return str(v).strip() if isinstance(v, (str, int)) and str(v).strip() else None


def iso(d):
    d = str(d or "")
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if re.fullmatch(r"\d{8}", d) else (d or None)


THROTTLE_STATE = re.compile(r"^\s*([A-Za-z]+)")
THROTTLE_SERVICE = re.compile(r"(\w+)=(\w+):(\d+)")


def throttle(header):
    """'overloaded (images=green:50, …, search=black:0)' → (서버 상태, 검색 신호, 분당 허용)."""
    h = str(header or "")
    m = THROTTLE_STATE.match(h)
    svc = {k.lower(): (c.lower(), int(n)) for k, c, n in THROTTLE_SERVICE.findall(h)}
    color, per_min = svc.get("search", (None, None))
    return (m.group(1).lower() if m else None), color, per_min


# 12-19: 검색 사이를 더 넉넉히 — 12-19 06:40·14:40 두 번 다 첫 회사 하나(요청 두세 번)를 읽은 뒤 EPO가 'busy' 상태에서
# CLIENT.RobotDetected(검색 black)로 막았다. 그때 간격은 busy 5초였고, 끝까지 읽은 12-12 실행은 overloaded 10초 간격이었다
# (11-10 탐침: 1.2초 간격에서 robot 판정). 바쁨 12초·과부하 15초·여유 6초 — 회사 25곳 EP·WO와 미국을 다 읽어도 바쁨 13분 안팎
# (실행 예산 25분 안). 회피가 아니라 더 천천히 묻는 것이다 — red·black·403이면 예전처럼 그 자리에서 멈춘다
IDLE_GAP, BUSY_GAP, LOADED_GAP = 6.0, 12.0, 15.0
# 12-20: 넓힌 간격(바쁨 12초)에서도 일요일 06:40 재시도가 회사 둘(요청 세 번, 27초) 만에 다시 RobotDetected — 주말 세 번 연속.
# EP·WO 요청 꼴은 끝까지 읽은 12-12와 같다(설정·키 사용처 그대로). 우리 간격 문제로 보기 어렵고 까닭은 EPO만 안다(EPO 지원창구 문의 — 기자 조치).
# 그래서 EPO가 연속 두 번 거절(403·검색 black)하면 같은 주말 남은 재시도는 쉬고, 다음 정기 칸(토 06:40, 전체 조회)에 한 번만 다시 묻는다.
# 거절이 이어지는 동안 주 1회·요청 몇 번 — 'try again later'를 같은 주말에 거듭 어기지 않는다. 성공 응답이 오면 연속 수는 0으로.
ROBOT_PAUSE = 2


def robot_streak(doc):
    """직전까지 EPO가 연속으로 거절(403·검색 black)한 실행 수 — 없으면 0.
    'robot' 기록이 생기기 전 결과(12-19·12-20 RobotDetected)는 멈춘 까닭(throttle.stopped)이 403·검색 black이면 1로 친다."""
    if not isinstance(doc, dict):
        return 0
    r = doc.get("robot")
    if not isinstance(r, dict):
        why = str((doc.get("throttle") or {}).get("stopped") or "")
        return 1 if any(k in why for k in ("RobotDetected", "HTTP 403", "검색 black")) else 0
    try:
        return int(r.get("streak") or 0)
    except (TypeError, ValueError):
        return 0


def robot_since(doc):
    """연속 거절을 센 첫 실행 시각(MM-DD HH:MM). 'robot' 기록 전 결과는 그 결과의 실행 시각."""
    r = (doc or {}).get("robot") if isinstance(doc, dict) else None
    at = (r or {}).get("since") if isinstance(r, dict) else (doc or {}).get("generatedAt")
    return str(at or "?")[5:16].replace("T", " ")


def gap(state, color, per_min):
    """다음 검색까지 쉴 초. None이면 멈춤(검색 red·black — 공정 이용 규칙)."""
    if color in ("red", "black"):
        return None
    base = 60.0 / per_min if per_min else MIN_GAP
    if color == "yellow" or state == "overloaded":
        return max(LOADED_GAP, base * 2.5)
    if state == "busy":
        return max(BUSY_GAP, base * 2)
    return max(IDLE_GAP, MIN_GAP, base * 1.2)


def fault(text):
    m = re.search(r"<code>([^<]+)</code>", str(text or ""))
    return m.group(1).strip() if m else None


def get_token(key, secret, post):
    r = post(TOKEN_URL, auth=(key, secret), data={"grant_type": "client_credentials"},
             headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded"}, timeout=60)
    if r.status_code != 200:
        raise TokenError(f"토큰 HTTP {r.status_code}")
    tok = (r.json() or {}).get("access_token")
    if not tok:
        raise TokenError("토큰 응답에 access_token 없음")
    return tok


def priorities(bd):
    """우선권 주장 전부(최대 5) → [{number, date, country}]. 번호 꼴: EPODOC(KR20250055682) > DOCDB(국가+20250055682) > 원문."""
    out = []
    for p in as_list((bd.get("priority-claims") or {}).get("priority-claim")):
        ids = [d for d in as_list((p or {}).get("document-id")) if isinstance(d, dict)]
        by = {d.get("@document-id-type"): d for d in ids}
        ep, dd, og = by.get("epodoc") or {}, by.get("docdb") or {}, by.get("original") or {}
        cc = _t(dd.get("country")) or _t(og.get("country"))
        num = (_t(ep.get("doc-number")) or (f"{cc or ''}{_t(dd.get('doc-number'))}" if _t(dd.get("doc-number")) else None)
               or _t(og.get("doc-number")))
        if not num:
            continue
        cc = cc or (num[:2].upper() if num[:2].isalpha() else None)
        date = _t(ep.get("date")) or _t(dd.get("date")) or _t(og.get("date"))
        row = {"number": num, "date": iso(date), "country": cc}
        if row not in out:
            out.append(row)
    return out[:5]


KR_APP = re.compile(r"(?:KR)?(10|20|30)?((?:19|20)\d{2})(\d{7})([UF])?")
# 출원 종류 꼬리(DOCDB): U 실용신안(20) · F 디자인(30). 12-26 운영: 현대차·기아 미국 디자인 특허(USD1161036S 「Front bumper for automobile」)의
# 우선권 KR20250007762F(2025-03-04 한국 디자인 출원)를 한국 출원으로 못 읽어 '외국 출원 우선권(KR) — 해외에서 먼저 냈을 수 있음'으로 적었다(15건)
KR_KIND_PREFIX = {"U": "20", "F": "30"}


def kr_application(p):
    """우선권 → 한국 출원번호 13자리(1020250055682) 또는 None. EPODOC KR20250055682·원문 10-2025-0055682 모두.
    실용신안 KR…U → 20…, 디자인 KR…F → 30…(국내 디자인 출원 — 레이더 특허 감시(KIPRIS 특허·실용신안)에는 없다)."""
    if not isinstance(p, dict):
        return None
    num = re.sub(r"[^0-9A-Za-z]", "", str(p.get("number") or "")).upper()
    cc = str(p.get("country") or "").upper()
    if not (num.startswith("KR") or cc == "KR"):
        return None
    m = KR_APP.fullmatch(num)
    if not m:
        return None
    return f"{m.group(1) or KR_KIND_PREFIX.get(m.group(4), '10')}{m.group(2)}{m.group(3)}"


def _doc(e):
    bd = e.get("bibliographic-data") or {}
    ids = as_list((bd.get("publication-reference") or {}).get("document-id"))
    pub = next((d for d in ids if isinstance(d, dict) and d.get("@document-id-type") == "docdb"), None) or {}
    cc, no, kind = _t(pub.get("country")) or e.get("@country"), _t(pub.get("doc-number")) or e.get("@doc-number"), _t(pub.get("kind")) or e.get("@kind")
    if not (cc and no and kind):
        return None
    titles = [t for t in as_list(bd.get("invention-title")) if _t(t)]
    en = next((t for t in titles if isinstance(t, dict) and t.get("@lang") == "en"), None)
    pick = en or (titles[0] if titles else None)
    names = []
    for a in as_list(((bd.get("parties") or {}).get("applicants") or {}).get("applicant")):
        n = _t(((a or {}).get("applicant-name") or {}).get("name"))
        if n:
            n = re.sub(r"\s*\[[A-Z]{2}\]\s*$", "", n).strip().rstrip(",").strip()
            if n and n not in names:
                names.append(n)
    ipc = []
    for c in as_list((bd.get("classifications-ipcr") or {}).get("classification-ipcr")):
        m = re.match(r"\s*([A-H]\d{2}[A-Z])\s*(\d+)\s*/\s*(\d+)", _t((c or {}).get("text")) or "")
        code = f"{m.group(1)} {m.group(2)}/{m.group(3)}" if m else None
        if code and code not in ipc:
            ipc.append(code)
    app = next((_t(d.get("date")) for d in as_list((bd.get("application-reference") or {}).get("document-id"))
                if isinstance(d, dict) and _t(d.get("date"))), None)
    prios = priorities(bd)
    prio = prios[0] if prios else None
    pid = f"{cc}{no}{kind}"
    return {"id": pid, "country": cc, "number": no, "kind": kind, "date": iso(_t(pub.get("date"))),
            "title": _t(pick), "titleLang": (pick or {}).get("@lang") if isinstance(pick, dict) else None,
            "applicants": names, "ipc": ipc[:4], "applicationDate": iso(app), "priority": prio, "priorities": prios,
            "family": e.get("@family-id"), "url": f"https://worldwide.espacenet.com/patent/search?q=pn%3D{pid}"}


def parse(body):
    bs = ((body or {}).get("ops:world-patent-data") or {}).get("ops:biblio-search") or {}
    try:
        total = int(bs.get("@total-result-count") or 0)
    except (TypeError, ValueError):
        total = 0
    rows = []
    for ed in as_list((bs.get("ops:search-result") or {}).get("exchange-documents")):
        for e in as_list((ed or {}).get("exchange-document")):
            row = _doc(e) if isinstance(e, dict) else None
            if row:
                rows.append(row)
    return total, rows


def accepted(names, c):
    acc = re.compile(c["accept"], re.I)
    exc = re.compile(c["exclude"], re.I) if c.get("exclude") else None
    return [n for n in names if acc.search(n) and not (exc and exc.search(n))]


CAPS_NAME = re.compile(r"^[A-Z0-9 ,.&()'/-]+$")


def outside_applicants(names, rules):
    """어느 출입처 규칙에도 안 맞는 공동 출원인(외부 회사·대학·연구소 등). EPO가 같은 출원인을 대문자 약칭(epodoc)과
    원래 표기로 두 번 주므로 원래 표기가 있으면 그것만, 같은 이름은 한 번만 (12-13: 현대차·기아 수소 저장 특허의 GRZ TECH SA)."""
    out = [n for n in names or [] if n and not any(accepted([n], c) for c in rules)]
    orig = [n for n in out if not CAPS_NAME.match(n)]
    seen, uniq = set(), []
    for n in orig or out:
        k = re.sub(r"[^0-9A-Z]", "", n.upper())
        if k and k not in seen:
            seen.add(k)
            uniq.append(n)
    return uniq[:4]


def recheck(filings, cfg):
    """저장된 공개에 지금의 출원인 규칙을 다시 적용한다 — 규칙을 고친 뒤에도 예전 규칙으로 붙은 회사 표시가 남지 않게
    (11-14: 출원인 'POSCO MOBILITY SOLUTION CORP'인 공개가 포스코로 붙어 있었다 — 계열사는 출입처가 아니다).
    출원인 이름이 저장된 공개만 본다. 어느 회사 규칙에도 안 맞게 된 공개는 뺀다. 반환: (남긴 목록, 회사 표시를 고친 수, 뺀 수)."""
    rules = {c["company"]: c for c in cfg.get("companies") or []}
    out, fixed, dropped = [], 0, 0
    for f in filings:
        names, cos = f.get("applicants") or [], f.get("companies") or []
        if names:
            outside = outside_applicants(names, list(rules.values()))
            if outside:
                f = {**f, "outsideApplicants": outside}
            elif f.get("outsideApplicants"):
                f = {k: v for k, v in f.items() if k != "outsideApplicants"}
        if not names or not cos:
            out.append(f)
            continue
        keep = [n for n in cos if n not in rules or accepted(names, rules[n])]
        if keep == cos:
            out.append(f)
        elif keep:
            out.append({**f, "companies": keep})
            fixed += 1
        else:
            dropped += 1
    return out, fixed, dropped


def pa_clause(c):
    """출원인 검색 — query가 목록이면 OR(12-20 솔루스첨단소재: 모회사와 전지박 자회사 Volta Energy Solutions 이름)."""
    names = c["query"] if isinstance(c["query"], list) else [c["query"]]
    clause = " or ".join(f'pa="{n}"' for n in names)
    return clause if len(names) == 1 else f"({clause})"


def query(c, start, end):
    return f'{pa_clause(c)} and pd within "{start:%Y%m%d} {end:%Y%m%d}" and (pn=EP or pn=WO)'


def query_us(c, start, end):
    return f'{pa_clause(c)} and pd within "{start:%Y%m%d} {end:%Y%m%d}" and pn=US'


def subclasses(ipc):
    """'H01M 8/04858|B60L 58/40' 또는 ['H01M 50/204'] → ['H01M', 'B60L'] (IPC 앞 네 자리)."""
    items = ipc if isinstance(ipc, list) else re.split(r"[|,;]", str(ipc or ""))
    out = []
    for c in items:
        m = re.match(r"\s*([A-H]\d{2}[A-Z])", str(c))
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


def kipris_index(paths=KIPRIS_FILES):
    """레이더 특허 감시(KIPRIS 공개, 공개 저장소의 digests) → {한국 출원번호 13자리: 국내 공개 요약}. 파일이 없거나 깨지면 건너뜀."""
    idx = {}
    for path in paths:
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for x in d.get("items") or [] if isinstance(d, dict) else []:
            app = re.sub(r"\D", "", str(x.get("applicationNumber") or ""))
            if len(app) != 13 or app in idx:
                continue
            idx[app] = {"applicationNumber": app, "publicationNumber": x.get("publicationNumber"),
                        "publicationDate": iso(x.get("publicationDate")), "title": x.get("title"),
                        "company": KIPRIS_ALIAS.get(x.get("company"), x.get("company")),
                        "status": x.get("registerStatus"), "ipc": subclasses(x.get("ipc"))}
    return idx


PCT_RO = re.compile(r"WO(?:19|20)\d{2}([A-Z]{2})\d+")


def prio_kind(p):
    """우선권 갈래: 'KR'(한국 출원) · 'WO-KR'(한국 특허청에 낸 PCT) · 'WO'(국제사무국 등 다른 수리관청 PCT) · 그 밖 국가 코드."""
    if kr_application(p):
        return "KR"
    num = re.sub(r"[^0-9A-Za-z]", "", str((p or {}).get("number") or "")).upper()
    cc = str((p or {}).get("country") or "").upper() or (num[:2] if num[:2].isalpha() else "?")
    if cc == "WO" or num.startswith("WO"):
        m = PCT_RO.match(num)
        return "WO-KR" if m and m.group(1) == "KR" else "WO"
    return cc


def link_kr(filings, idx):
    """우선권 한국 출원번호를 KIPRIS 감시 자료와 잇는다 — 매 실행 다시(KIPRIS 창이 날마다 움직임). → 집계.
    한국 출원이 없으면: 한국 특허청 PCT(krPct, 국내 출원 먼저일 수 있음) → 다른 수리관청 PCT(pctPriority, 출처 미확인) → 외국 출원(priorityAbroad)."""
    tally = {"linked": 0, "krOutside": 0, "krPct": 0, "pct": 0, "abroad": 0, "none": 0}
    for f in filings:
        for k in ("kr", "krPriority", "krPct", "pctPriority", "priorityAbroad"):
            f.pop(k, None)
        prios = f.get("priorities") or ([f["priority"]] if f.get("priority") else [])
        kinds = [(prio_kind(p), p) for p in prios]
        apps = [a for a in (kr_application(p) for p in prios) if a]
        hit = next((idx[a] for a in apps if a in idx), None)
        if hit:
            f["kr"] = {k: v for k, v in hit.items() if k != "ipc" and v}
            tally["linked"] += 1
        elif apps:
            f["krPriority"] = apps[0]
            tally["krOutside"] += 1
        elif any(k == "WO-KR" for k, _ in kinds):
            f["krPct"] = next(str(p.get("number")) for k, p in kinds if k == "WO-KR")
            tally["krPct"] += 1
        elif any(k == "WO" for k, _ in kinds):
            f["pctPriority"] = [str(p.get("number")) for k, p in kinds if k == "WO"][:2]
            tally["pct"] += 1
        elif prios:
            f["priorityAbroad"] = sorted({k for k, _ in kinds})
            tally["abroad"] += 1
        else:
            tally["none"] += 1
    return tally


def prio_shapes(filings):
    """우선권 번호 꼴(숫자는 9로) 분포 — 로그 진단용, 실제 번호는 찍지 않는다."""
    c = {}
    for f in filings:
        for p in f.get("priorities") or ([f["priority"]] if f.get("priority") else []):
            shape = f"{prio_kind(p)}:{re.sub(r'[0-9]', '9', re.sub(r'[^0-9A-Za-z]', '', str(p.get('number') or '')))[:16]}"
            c[shape] = c.get(shape, 0) + 1
    return sorted(c.items(), key=lambda kv: -kv[1])[:6]


# 12-18: 화제성 기술(영문 제목) — 국내 공개특허 화제성 고르기(radar_tool_views.PATENT_BUZZ_TOPICS)와 같은 무게. 경쟁지 '美 특허 공개' 단독
# (8~12월 5건)이 고른 기술: 로봇 제어·말로 하는 차량 제어·운전 손잡이·태양전지 신소재. 무게 3 이상만 표시한다(레이더 B — 특허 공개만으로는
# 단독이 아님). word는 보도 대조 낱말(한글).
BUZZ_EN = (
    ("로봇", 4, "로봇", re.compile(r"\bROBOT|HUMANOID|EXOSKELETON|MANIPULATOR|로봇|휴머노이드", re.I)),
    # 방염·내화 소재(FIRE-RESISTANT 수지 등 화학 출입처의 일상 공개)는 빼고, 소화·열폭주·화재 감지만
    ("화재·안전", 4, "화재", re.compile(r"\bFIRE\b(?![- ]?(?:RESIST|RETARD|PROOF))|THERMAL RUNAWAY|EXTINGUISH|화재|열폭주|소화\s*(?:시스템|장치|약제|설비)", re.I)),
    ("차세대 태양전지", 4, "페로브스카이트", re.compile(r"PEROVSKITE|TANDEM (?:SOLAR|CELL|PHOTOVOLTAIC)|페로브스카이트|탠덤", re.I)),
    ("새 충전 방식", 3, "충전", re.compile(r"WIRELESS (?:CHARG|POWER TRANS)|CHARGING ROBOT|MOBILE CHARG|AUTOMATIC CHARG|BATTERY (?:SWAP|EXCHANG)|"
                                       r"VEHICLE[- ]TO[- ]GRID|\bV2G\b|BIDIRECTIONAL CHARG|이동형\s*충전|무선\s*충전|충전\s*로봇|자동\s*충전|배터리\s*(?:교체|교환)", re.I)),
    ("원전·초고압", 3, "원전", re.compile(r"NUCLEAR|REACTOR COOLANT|SMALL MODULAR REACTOR|\bSMR\b|\bFUSION REACTOR|\bHVDC\b|SUPERCONDUCT|원자로|원자력|원전|초전도", re.I)),
    # 12-18: 소리 기술(가상 엔진음·차량 사운드) — KIPRIS 쪽과 같은 주제(radar_tool_views.PATENT_BUZZ_TOPICS)
    ("소리·사운드", 3, "사운드", re.compile(r"ENGINE SOUND|VIRTUAL SOUND|SOUND (?:GENERAT|SYNTHES|DESIGN)|ACOUSTIC VEHICLE ALERT|\bAVAS\b|"
                                         r"엔진\s*음|가상\s*(?:엔진\s*)?음|사운드", re.I)),
    ("AI", 2, "AI", re.compile(r"ARTIFICIAL INTELLIGENCE|MACHINE LEARNING|DEEP LEARNING|NEURAL NETWORK|LANGUAGE MODEL|GENERATIVE MODEL", re.I)),
    ("항공 모빌리티", 2, "UAM", re.compile(r"AIR MOBILITY|\bUAM\b|\bEVTOL\b|\bDRONE|UNMANNED AERIAL|FLIGHT CONTROL|VERTICAL TAKE", re.I)),
)
BUZZ_MIN = 3


def buzz_of(title):
    """영문(또는 한글) 제목 → 가장 무거운 화제성 기술 {topic, weight, word} 또는 None(무게 BUZZ_MIN 미만 포함)."""
    hits = [(t, w, word) for t, w, word, rx in BUZZ_EN if rx.search(str(title or ""))]
    if not hits:
        return None
    t, w, word = max(hits, key=lambda h: h[1])
    return {"topic": t, "weight": w, "word": word} if w >= BUZZ_MIN else None


def annotate(doc, prev, idx, now, *, fresh=()):
    """국내 공개 연결 + 회사별 기술 분야(IPC) 이력. fresh(이번에 새로 본 공개)만 '처음 보는 기술 분야' 판정."""
    filings = doc.get("filings") or []
    tally = link_kr(filings, idx)
    for f in filings:   # 화제성 기술 표시(12-18) — 저장된 공개에도 매번 다시(규칙을 고치면 따라 바뀐다)
        b = buzz_of(f.get("title")) or buzz_of((f.get("kr") or {}).get("title"))
        if b:
            f["buzz"] = b
        else:
            f.pop("buzz", None)
    since = (prev or {}).get("ipcHistorySince") or (now.date() - dt.timedelta(days=FIRST_DAYS)).isoformat()
    flag_from = (dt.date.fromisoformat(since) + dt.timedelta(days=NEW_FIELD_AFTER_DAYS)).isoformat()
    hist = {c: set(v) for c, v in ((prev or {}).get("ipcHistory") or {}).items() if isinstance(v, list)}
    fresh = set(fresh)
    mine = {f["kr"]["applicationNumber"] for f in filings if f.get("id") in fresh and f.get("kr")}

    def add(companies, scs):
        for c in companies:
            if c:
                hist.setdefault(c, set()).update(scs)
    for f in filings:
        if f.get("id") not in fresh:
            add(f.get("companies") or [], subclasses(f.get("ipc")))
    for app, x in idx.items():
        if app not in mine:   # 이번 새 공개의 국내 짝은 판정 뒤에 더한다(같은 주 국내 공개가 '처음'을 가리지 않게)
            add([x.get("company")], x.get("ipc") or [])
    newf = 0
    for f in filings:
        if f.get("id") not in fresh:
            continue
        f.pop("newField", None)
        new = {c: [sc for sc in subclasses(f.get("ipc")) if sc not in hist.get(c, set())] for c in f.get("companies") or []}
        new = {c: v for c, v in new.items() if v}
        if new and now.date().isoformat() >= flag_from:
            f["newField"] = new
            newf += 1
    for f in filings:
        if f.get("id") in fresh:
            add(f.get("companies") or [], subclasses(f.get("ipc")))
    for app in mine:
        add([idx[app].get("company")], idx[app].get("ipc") or [])
    doc["ipcHistory"] = {c: sorted(v) for c, v in sorted(hist.items())}
    doc["ipcHistorySince"], doc["newFieldFrom"] = since, flag_from
    doc["krLinks"] = {**tally, "kiprisDocs": len(idx), "newField": newf, "at": now.isoformat(timespec="seconds")}
    return tally


def event_plan(only, previous, *, force=False, event=""):
    """12-19: 병합(push) 실행은 요일과 상관없이 EPO를 부르지 않는다(이전 결과가 있을 때) — 주말 재시도 칸 사이에 병합하면 push 실행이
    재시도 계획대로 EPO를 다시 불렀다(RobotDetected 뒤 'try again later'를 40분 만에 어길 뻔). 저장된 공개를 국내 공개와 다시 잇기만 한다."""
    return set() if event == "push" and previous and not force else only


def skip_reason(previous, now, event=""):
    """EPO를 부르지 않은 까닭 — 12-19 15:22 병합 실행 기록이 직전 결과가 partial(대기 24, RobotDetected)인데도 '직전 결과(3일 안)가 정상'이라고 적었다."""
    if event == "push":
        return "병합(push) 실행"
    if now.astimezone(KST).weekday() < 5:
        return "평일 실행(국내 공개 다시 잇기만)"
    if (previous or {}).get("status") == "complete":
        return "직전 결과(3일 안)가 완료"
    n = robot_streak(previous)
    if n >= ROBOT_PAUSE:
        r = previous.get("robot") or {}
        return (f"EPO 거절({r.get('code') or '403'}) 연속 {n}번({robot_since(previous)} 실행부터) — "
                "같은 주말 남은 재시도는 쉼, 다음 정기 칸(토 06:40)에 전체 한 번")
    return "다시 부를 회사 없음"


def plan(previous, now, *, force=False):
    """None = 전체, set() = EPO 안 부름(국내 공개 연결만 다시), {회사} = 그 회사만(직전 실행이 3일 안이고 완료가 아닐 때).
    평일(KST)은 EPO를 부르지 않는다 — 평일 실행(10:50)은 날마다 바뀌는 KIPRIS 감시와 다시 잇기만 한다(병합 때 실행도 같음)."""
    if force or not isinstance(previous, dict) or previous.get("schema") != SCHEMA:
        return None
    if now.astimezone(KST).weekday() < 5:
        return set()
    try:
        age = (now - dt.datetime.fromisoformat(str(previous.get("generatedAt")))).total_seconds() / 86400
    except (TypeError, ValueError):
        return None
    if not 0 <= age < RETRY_DAYS:
        return None
    if previous.get("status") == "complete":
        return set()
    if robot_streak(previous) >= ROBOT_PAUSE:
        return set()   # 12-20: EPO가 연속으로 거절 — 같은 주말 남은 재시도는 쉼(3일 지나 다음 정기 칸은 위에서 전체 조회)
    return {c["company"] for c in (previous.get("checks") or []) + (previous.get("usChecks") or []) if c.get("status") != "ok"}


def run(cfg, previous, now, *, key, secret, post, get, sleep=time.sleep, only=None, kipris=None,
        clock=time.monotonic, budget=RUN_BUDGET_SEC):
    t0 = clock()
    over = f"실행 시간 예산({int(budget // 60)}분)을 넘겨 남은 회사는 대기 — EPO 거절 아님"
    prev = previous if isinstance(previous, dict) and previous.get("schema") == SCHEMA else {}
    baselined = set(prev.get("baselinedCompanies") or [])
    stamp = now.isoformat(timespec="seconds")
    end = now.date()
    companies = [c for c in cfg["companies"] if only is None or c["company"] in only]
    prev_checks = {c.get("company"): c for c in prev.get("checks") or []}
    # 기준선 조회가 300건(3쪽)을 넘어 잘린 회사(11-10 포스코 331건): 다음 조회에서 그 기준선 창 끝 이전 공개는 기준선으로 친다
    # (못 읽은 31건이 다음 주 '새 공개'로 뜨지 않게). 한 번만 — 그 뒤 검사는 baseline이 아니라 다시 걸리지 않는다.
    catchup = {name: str((pc.get("window") or {}).get("to") or "") for name, pc in prev_checks.items()
               if pc.get("status") == "ok" and pc.get("baseline") and pc.get("truncated") and (pc.get("window") or {}).get("to")}
    token, tok_err = None, None
    if not key or not secret:
        tok_err = "EPO_OPS_KEY·EPO_OPS_SECRET 없음"
    else:
        try:
            token = get_token(key, secret, post)
        except Exception as e:  # noqa: BLE001 — 키 값이 섞이지 않게 종류만
            tok_err = str(e)[:120] if isinstance(e, TokenError) else f"토큰 요청 실패({type(e).__name__})"
    refreshed = False
    stopped = None
    refused = None   # 12-20: EPO가 거절한 까닭(403 코드·검색 black) — 연속 거절 수(robot)에 쓴다
    answered = 0     # 검색 요청에 EPO가 응답한 수(토큰 실패로 한 번도 못 물었으면 연속 수를 건드리지 않는다)
    last = {}
    found = {}
    checks = []
    for i, c in enumerate(companies):
        if token is None:
            checks.append({"company": c["company"], "query": c["query"], "status": "failed", "error": tok_err, "checkedAt": stamp})
            continue
        if not stopped and clock() - t0 > budget:
            stopped = over
        if stopped:
            checks.append({"company": c["company"], "query": c["query"], "status": "waiting", "reason": stopped, "checkedAt": stamp})
            continue
        first = c["company"] not in baselined
        start = end - dt.timedelta(days=FIRST_DAYS if first else WINDOW_DAYS)
        q = query(c, start, end)
        rows, total, err, pos, wait = [], 0, None, 1, MIN_GAP
        while True:
            r = get(SEARCH_URL, params={"q": q}, timeout=90,
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": UA,
                             "X-OPS-Range": f"{pos}-{pos + PAGE - 1}"})
            st, col, pm = throttle((getattr(r, "headers", None) or {}).get("X-Throttling-Control"))
            answered += 1
            if st or col:
                last = {"state": st, "search": col, "perMinute": pm, "at": stamp}
            code = fault(getattr(r, "text", ""))
            if r.status_code in (400, 401) and code and "token" in code.lower() and not refreshed:
                refreshed = True
                try:
                    token = get_token(key, secret, post)
                    continue
                except Exception:  # noqa: BLE001
                    err = "토큰 재발급 실패"
                    break
            if r.status_code == 200:
                t, rs = parse(r.json())
                total = t
                rows += rs
            elif r.status_code == 404 and code == "SERVER.EntityNotFound":
                total = 0
            elif r.status_code == 403:
                stopped = f"EPO {code or 'HTTP 403'} — 공정 이용 규칙상 이번 실행 멈춤"
                refused = code or "HTTP 403"
                err = stopped
                break
            else:
                err = f"HTTP {r.status_code}{f' {code}' if code else ''}"
                break
            wait = gap(st, col, pm)
            if wait is None:
                stopped = f"EPO 검색 {col}(서버 {st}) — 공정 이용 규칙상 이번 실행 멈춤"
                if col == "black":
                    refused = refused or "검색 black"
            if wait is None or pos + PAGE > total or pos + PAGE > PAGE * MAX_PAGES:
                break
            sleep(wait)
            pos += PAGE
        if err:
            checks.append({"company": c["company"], "query": c["query"], "status": "waiting" if err == stopped else "failed",
                           **({"reason": err} if err == stopped else {"error": err}), "checkedAt": stamp})
            continue
        mine, others, caught = 0, {}, 0
        cut_to = catchup.get(c["company"]) if not first else None
        for row in rows:
            ok = accepted(row["applicants"], c)
            if ok:
                mine += 1
                f = found.setdefault(row["id"], {**row, "companies": []})
                if c["company"] not in f["companies"]:
                    f["companies"].append(c["company"])
                f.setdefault("baselineFor", set())
                if first or (cut_to and str(row.get("date") or "") <= cut_to):
                    f["baselineFor"].add(c["company"])
                    caught += 0 if first else 1
            else:
                for n in row["applicants"][:2]:
                    others[n] = others.get(n, 0) + 1
        checks.append({"company": c["company"], "query": c["query"], "status": "ok", "total": total, "got": len(rows), "matched": mine,
                       "window": {"from": start.isoformat(), "to": end.isoformat()}, "baseline": first,
                       **({"truncated": True} if total > PAGE * MAX_PAGES else {}),
                       **({"catchup": {"to": cut_to, "asBaseline": caught}} if cut_to else {}),
                       **({"otherApplicants": sorted(others, key=lambda n: -others[n])[:3]} if others else {}), "checkedAt": stamp})
        if first:
            baselined.add(c["company"])
        if i < len(companies) - 1 and not stopped:
            sleep(wait if wait else MIN_GAP)

    # 미국 공개(US, 12-18): EP·WO 다음에 회사마다 따로 — 공정 이용 신호·멈춤·토큰은 같이 쓴다
    baselined_us = set(prev.get("baselinedUs") or [])
    us_checks = []
    # 미국 기준선이 400건(4쪽)을 넘어 잘린 회사: 다음 조회에서 그 기준선 창 끝 이전 공개는 기준선으로 친다(EP·WO의 catchup과 같은 규칙 — 한 번만)
    us_catchup = {pc.get("company"): str((pc.get("window") or {}).get("to") or "") for pc in prev.get("usChecks") or []
                  if pc.get("status") == "ok" and pc.get("baseline") and pc.get("truncated") and (pc.get("window") or {}).get("to")}

    def page_through(q, max_pages):
        nonlocal token, refreshed, stopped, last, refused, answered
        rows, total, pos, wait = [], 0, 1, MIN_GAP
        while True:
            r = get(SEARCH_URL, params={"q": q}, timeout=90,
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": UA,
                             "X-OPS-Range": f"{pos}-{pos + PAGE - 1}"})
            st, col, pm = throttle((getattr(r, "headers", None) or {}).get("X-Throttling-Control"))
            answered += 1
            if st or col:
                last = {"state": st, "search": col, "perMinute": pm, "at": stamp}
            code = fault(getattr(r, "text", ""))
            if r.status_code in (400, 401) and code and "token" in code.lower() and not refreshed:
                refreshed = True
                try:
                    token = get_token(key, secret, post)
                    continue
                except Exception:  # noqa: BLE001
                    return rows, total, "토큰 재발급 실패", wait
            if r.status_code == 200:
                total, rs = parse(r.json())
                rows += rs
            elif r.status_code == 404 and code == "SERVER.EntityNotFound":
                total = 0
            elif r.status_code == 403:
                stopped = f"EPO {code or 'HTTP 403'} — 공정 이용 규칙상 이번 실행 멈춤"
                refused = code or "HTTP 403"
                return rows, total, stopped, wait
            else:
                return rows, total, f"HTTP {r.status_code}{f' {code}' if code else ''}", wait
            wait = gap(st, col, pm)
            if wait is None:
                stopped = f"EPO 검색 {col}(서버 {st}) — 공정 이용 규칙상 이번 실행 멈춤"
                if col == "black":
                    refused = refused or "검색 black"
            if wait is None or pos + PAGE > total or pos + PAGE > PAGE * max_pages:
                return rows, total, None, wait
            sleep(wait)
            pos += PAGE

    us_wait = MIN_GAP
    for c in companies:
        if c.get("us") is False:
            continue
        if token is None:
            us_checks.append({"company": c["company"], "status": "failed", "error": tok_err, "checkedAt": stamp})
            continue
        if not stopped and clock() - t0 > budget:
            stopped = over
        if stopped:
            us_checks.append({"company": c["company"], "status": "waiting", "reason": stopped, "checkedAt": stamp})
            continue
        sleep(us_wait or MIN_GAP)
        first = c["company"] not in baselined_us
        start = end - dt.timedelta(days=US_WINDOW_DAYS)
        rows, total, err, us_wait = page_through(query_us(c, start, end), US_MAX_PAGES)
        if err:
            us_checks.append({"company": c["company"], "status": "waiting" if err == stopped else "failed",
                              **({"reason": err} if err == stopped else {"error": err}), "checkedAt": stamp})
            continue
        mine, caught = 0, 0
        cut_to = us_catchup.get(c["company"]) if not first else None
        for row in rows:
            if not accepted(row["applicants"], c):
                continue
            mine += 1
            row = {**row, "priorities": (row.get("priorities") or [])[:1]}   # 저장 크기 — 미국 공개는 첫 우선권만
            f = found.setdefault(row["id"], {**row, "companies": []})
            if c["company"] not in f["companies"]:
                f["companies"].append(c["company"])
            f.setdefault("baselineFor", set())
            if first or (cut_to and str(row.get("date") or "") <= cut_to):
                f["baselineFor"].add(c["company"])
                caught += 0 if first else 1
        us_checks.append({"company": c["company"], "status": "ok", "total": total, "got": len(rows), "matched": mine,
                          "window": {"from": start.isoformat(), "to": end.isoformat()}, "baseline": first,
                          **({"truncated": True} if total > PAGE * US_MAX_PAGES else {}),
                          **({"catchup": {"to": cut_to, "asBaseline": caught}} if cut_to else {}), "checkedAt": stamp})
        if first:
            baselined_us.add(c["company"])
    us_asked = {c["company"] for c in us_checks}
    us_checks += [pc for pc in prev.get("usChecks") or [] if pc.get("company") not in us_asked
                  and any(x["company"] == pc.get("company") and x.get("us") is not False for x in cfg["companies"])]

    # 이번에 묻지 않은 회사(재시도 실행)는 직전 결과를 그대로 둔다
    asked = {c["company"] for c in checks}
    checks += [pc for name, pc in prev_checks.items() if name not in asked and any(x["company"] == name for x in cfg["companies"])]
    order = {c["company"]: i for i, c in enumerate(cfg["companies"])}
    checks.sort(key=lambda c: order.get(c.get("company"), 999))
    us_checks.sort(key=lambda c: order.get(c.get("company"), 999))

    seen = list(prev.get("seen") or [])
    seen_set = set(seen)
    filings = {f["id"]: f for f in prev.get("filings") or [] if isinstance(f, dict) and f.get("id")}
    fresh = []
    # 12-18(AGENTS.md 12-01): 첫 실행·밀린 기록 채우기는 기준선이지만 공개일이 지난 14일 안이면 새 공개로 올린다 — 12-19 첫 미국(US) 조회에서
    # 12-05 뒤 미국 공개(경쟁지 '美 특허 공개' 단독이 나오는 그 공개)가 기준선에 묻히지 않게
    recent_from = (end - dt.timedelta(days=RECENT_NEW_DAYS)).isoformat()
    for pid, row in found.items():
        base_for = row.pop("baselineFor", set())
        old = filings.get(pid)
        if old:
            merged = {**old, **{k: v for k, v in row.items() if v not in (None, [], "")}}
            merged["companies"] = sorted(set(old.get("companies") or []) | set(row["companies"]), key=lambda n: order.get(n, 999))
            merged["firstSeen"], merged["isNew"] = old.get("firstSeen"), old.get("isNew", False)
            filings[pid] = merged
        else:
            is_new = pid not in seen_set and (not set(row["companies"]) <= base_for or str(row.get("date") or "") >= recent_from)
            filings[pid] = {**row, "firstSeen": stamp, "isNew": is_new}
            if is_new:
                fresh.append(pid)
        if pid not in seen_set:
            seen.append(pid)
            seen_set.add(pid)
    cut = (end - dt.timedelta(days=KEEP_DAYS)).isoformat()
    cut_us = (end - dt.timedelta(days=US_KEEP_DAYS)).isoformat()
    rechecked, refixed, redropped = recheck(list(filings.values()), cfg)
    fresh = [pid for pid in fresh if any(f["id"] == pid for f in rechecked)]
    kept = sorted((f for f in rechecked if str(f.get("date") or f.get("firstSeen") or "")[:10] >= (cut_us if f.get("country") == "US" else cut)),
                  key=lambda f: (str(f.get("date") or ""), f["id"]), reverse=True)[:MAX_FILINGS]

    prev_robot = prev.get("robot") if isinstance(prev.get("robot"), dict) else None
    if refused:
        robot = {"streak": robot_streak(prev) + 1, "last": stamp, "code": refused,
                 "since": (prev_robot or {}).get("since") or (prev.get("generatedAt") if robot_streak(prev) else None) or stamp}
    else:
        robot = prev_robot if not answered else None   # 한 번도 못 물었으면(토큰 실패 등) 직전 연속 수 그대로

    every = checks + us_checks
    oks = [c for c in every if c.get("status") == "ok"]
    waits = [c for c in every if c.get("status") == "waiting"]
    status = ("complete" if len(oks) == len(every) and every else
              "failed" if not oks and not waits else
              "waiting" if not oks else "partial")
    doc = {
        "schema": SCHEMA, "generatedAt": stamp, "status": status,
        "source": "EPO OPS 3.2(Open Patent Services) — 유럽특허(EP)·국제특허(WO·PCT)·미국특허(US) 공개 서지",
        "terms": RULES[-1],
        "window": {"to": end.isoformat(), "field": "공개일", "firstDays": FIRST_DAYS, "weeklyDays": WINDOW_DAYS,
                   "usDays": US_WINDOW_DAYS, "usKeepDays": US_KEEP_DAYS},
        "baselineSince": prev.get("baselineSince") or (stamp if oks else None),
        "baselinedCompanies": sorted(baselined, key=lambda n: order.get(n, 999)),
        "baselinedUs": sorted(baselined_us, key=lambda n: order.get(n, 999)),
        "usChecks": us_checks,
        "throttle": {**last, **({"stopped": stopped} if stopped else {})},
        **({"robot": robot} if robot else {}),
        **({"retry": {"at": stamp, "companies": sorted(only, key=lambda n: order.get(n, 999))}} if only is not None else {}),
        "checks": checks, "filings": kept, "fresh": fresh, "seen": seen[-SEEN_KEEP:],
        "rules": RULES, "confirmedScoops": 0, "elapsedSec": round(clock() - t0),
    }
    if refixed or redropped:
        doc["rechecked"] = {"at": stamp, "fixed": refixed, "dropped": redropped}
    annotate(doc, prev, kipris or {}, now, fresh=fresh)
    return doc


def robot_note(doc):
    n = robot_streak(doc)
    if not n:
        return ""
    tail = ("같은 주말 남은 재시도는 쉬고 다음 정기 칸(토 06:40)에 한 번" if n >= ROBOT_PAUSE else "같은 주말 재시도 칸에 대기 회사만 다시")
    return f" · EPO 거절 연속 {n}번({robot_since(doc)} 실행부터) — {tail}"


def link_note(t, kipris):
    return (f"이어짐 {t.get('linked', 0)} · 국내 우선권(창 밖) {t.get('krOutside', 0)} · 한국 특허청 PCT {t.get('krPct', 0)}"
            f" · 다른 수리관청 PCT {t.get('pct', 0)} · 외국 출원 우선권 {t.get('abroad', 0)}"
            f" · 우선권 없음 {t.get('none', 0)} · KIPRIS 감시 문서 {len(kipris)}")


def size_note(doc):
    n = len(json.dumps(doc, ensure_ascii=False).encode("utf-8"))
    return f"문서 {n / 1e6:.2f}MB(저장 한도 2MB)"


def fit(doc, limit=MAX_BYTES):
    """저장 한도(Worker 2MB) 안으로 — 넘으면 오래된 기존(새 공개 아님) 공개부터 덜어 낸다. seen은 그대로라 다시 '새 공개'로 뜨지 않는다."""
    filings = doc.get("filings") or []
    while filings and len(json.dumps(doc, ensure_ascii=False).encode("utf-8")) > limit:
        old = [f for f in filings if not f.get("isNew")] or filings
        drop = min(old, key=lambda f: (str(f.get("date") or ""), f.get("id") or ""))
        filings.remove(drop)
        doc["trimmed"] = doc.get("trimmed", 0) + 1
    return doc


def main():
    argparse.ArgumentParser(description="출입처 유럽·국제 특허 공개 감시(EPO OPS, 기자 전용 저장소로)").parse_args()
    now = now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    key = os.environ.get("EPO_OPS_KEY", "").strip()
    secret = os.environ.get("EPO_OPS_SECRET", "").strip()
    force = str(os.environ.get("FORCE_RUN", "")).lower() in ("1", "true", "yes")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    import private_store
    previous = None
    if token:
        try:
            previous = private_store.get(FEED, token)
        except private_store.StoreError as e:
            print(f"::warning title=epo-patents-state::이전 상태 조회 실패({e}) — 저장하지 않고 끝냄(기준선 재설정 방지)")
            sys.exit(1)
    if private_store.late_scheduled_duplicate(previous, now):
        return
    kipris = kipris_index()
    only = event_plan(plan(previous, now, force=force), previous, force=force, event=os.environ.get("GITHUB_EVENT_NAME", ""))
    if only is not None and not only:
        # EPO는 부르지 않고 저장된 공개만 국내 공개(KIPRIS 감시, 날마다 바뀜)와 다시 잇는다
        doc = {k: v for k, v in previous.items() if not k.startswith("_")}
        doc["filings"], refixed, redropped = recheck(doc.get("filings") or [], cfg)      # 출원인 규칙이 바뀌었으면 저장된 공개에도 적용
        outside_changed = ({f.get("id"): f.get("outsideApplicants") for f in previous.get("filings") or [] if isinstance(f, dict)}
                           != {f.get("id"): f.get("outsideApplicants") for f in doc["filings"]})
        if refixed or redropped:
            doc["rechecked"] = {"at": now.isoformat(timespec="seconds"), "fixed": refixed, "dropped": redropped}
            print(f"::notice title=epo-patents-recheck::출원인 규칙 다시 적용 — 회사 표시 고침 {refixed} · 뺀 공개 {redropped}")
        before = json.dumps([(f.get("kr"), f.get("krPriority"), f.get("priorityAbroad"), f.get("buzz")) for f in doc.get("filings") or []], ensure_ascii=False)
        tally = annotate(doc, previous, kipris, now)
        after = json.dumps([(f.get("kr"), f.get("krPriority"), f.get("priorityAbroad"), f.get("buzz")) for f in doc.get("filings") or []], ensure_ascii=False)
        print(f"::notice title=epo-patents::{skip_reason(previous, now, os.environ.get('GITHUB_EVENT_NAME', ''))} — EPO를 부르지 않음"
              f" · 직전 상태 {previous.get('status')} · 국내 공개 다시 잇기 {link_note(tally, kipris)}"
              f" · 우선권 꼴 {prio_shapes(doc.get('filings') or [])}")
        if token and (before != after or "ipcHistory" not in previous or refixed or redropped or outside_changed):
            status = private_store.put(FEED, fit(doc), token)
            print(f"::notice title=epo-patents-push::국내 공개 연결만 바꿔 저장 HTTP {status} · {size_note(doc)}")
            if status != 200:
                sys.exit(1)
        return
    if only:
        print(f"::notice title=epo-patents-retry::직전에 실패·대기한 회사만 다시: {len(only)}곳")
    import requests
    doc = run(cfg, previous, now, key=key, secret=secret, post=requests.post, get=requests.get, only=only, kipris=kipris)
    counts = {}
    for c in doc["checks"]:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    th = doc.get("throttle") or {}
    print(f"::notice title=epo-patents::상태 {doc['status']} · 회사 {' · '.join(f'{k} {v}' for k, v in sorted(counts.items()))}"
          f" · 저장 공개 {len(doc['filings'])} · 새 공개 {len(doc['fresh'])} · 기준선 회사 {len(doc['baselinedCompanies'])}"
          f" · EPO 서버 {th.get('state') or '?'}/검색 {th.get('search') or '?'}{' · ' + th['stopped'] if th.get('stopped') else ''}"
          f" · 걸린 시간 {doc.get('elapsedSec', '?')}초(예산 {RUN_BUDGET_SEC}초)"
          f"{robot_note(doc)}")
    us = doc.get("usChecks") or []
    us_ok = [c for c in us if c.get("status") == "ok"]
    print(f"::notice title=epo-patents-us::미국 공개 조회 정상 {len(us_ok)}/{len(us)} · 받은 {sum(c.get('got', 0) for c in us_ok)}"
          f" · 출입처 {sum(c.get('matched', 0) for c in us_ok)} · 기준선 {sum(1 for c in us_ok if c.get('baseline'))}곳"
          f" · {PAGE * US_MAX_PAGES}건 넘어 잘림 {sum(1 for c in us_ok if c.get('truncated'))}곳 · 저장 미국 공개 {sum(1 for f in doc['filings'] if f.get('country') == 'US')}"
          f" · 새 미국 공개 {sum(1 for f in doc['filings'] if f.get('country') == 'US' and f['id'] in set(doc['fresh']))}")
    print(f"::notice title=epo-patents-kr::국내 공개 연결 {link_note(doc.get('krLinks') or {}, kipris)} · 우선권 꼴 {prio_shapes(doc['filings'])}")
    errors = sorted({c.get("error") for c in doc["checks"] + (doc.get("usChecks") or []) if c.get("error")})
    if errors:
        print(f"::notice title=epo-patents-errors::{', '.join(errors)[:300]}")
    if not token:
        print("::warning title=epo-patents-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    status = private_store.put(FEED, fit(doc), token)
    print(f"::notice title=epo-patents-push::기자 전용 저장소 전송 HTTP {status} · {size_note(doc)}")
    if status != 200:
        sys.exit(1)
    if any(c["status"] == "failed" for c in doc["checks"] + (doc.get("usChecks") or [])):
        sys.exit("일부 회사 조회 실패 — 해당 회사는 미확인(0건 아님)")


if __name__ == "__main__":
    main()
