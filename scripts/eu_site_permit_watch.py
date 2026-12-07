"""유럽 출입처 공장 부지 환경영향평가(EIA) 공고 — 슬로바키아 질리나 지방청(Okresný úrad Žilina) 환경과 게시 목록.

12-07 기자 "새 원천은 언제든지 환영이야". 기아 슬로바키아 공장(Teplička nad Váhom)과 현대모비스 슬로바키아 공장(Gbeľany)이 있는
질리나의 환경영향평가(슬로바키아 법 24/2006) 공고·결정은 내무부 누리집 한 화면(https://www.minv.sk/?EIA_za_oszp)에
'제목, zverejnené dňa D.M.YYYY (PDF, N kB)' 링크로 올라온다(12-07 확인: 80줄, 2025-01~, 한 달 서너 건. robots.txt는 '/?poslat-stranku'만 막는다).
제목에 회사 이름이 없는 공고가 많다 — 2026-02-03 정보 공개 'EPP (Výroba elektronických súčiastok)'의 PDF 표 신청인(Navrhovateľ) 칸은
'MOBIS Slovakia s. r. o.'였고, 같은 문서 a) 문단에는 앞 공고의 사업 이름('Fotovoltická elektráreň Kia Slovakia')이 남아 있었다.
그래서 새로 보인 PDF를 받아 표 칸(사업 이름·장소·사업 종류·신청인)을 먼저 읽고, 문단 따옴표는 표가 없을 때만 쓴다.

- 한 실행에 새 PDF 4건까지(요청 사이 3초). 못 받은 PDF는 다음 실행에 다시(3번까지).
- 출입처 이름이 신청인 칸이나 사업 이름에 있으면 출입처 공고. 신청인이 다르고 본문에만 나오면 '본문 언급'(C).
- 등급: 주민 알림(선별 절차 시작)·(변경) 신고·사업 계획서(zámer) 접수 = A(출입처 공장 변경 계획의 첫 공식 기록),
  선별 절차 결론(구속 의견·결정)·최종 의견·이의 = B, 본문 언급 = C. 공고는 허가·착공 확정이 아니다.
- 첫 실행은 기준선: 옛 공고는 PDF를 받지 않고 제목에 출입처 이름이 있는 것만 목록에 남긴다 — 게시일이 14일 안·앞날이면 첫 실행이라도
  읽고 새 항목으로 다룬다(AGENTS.md). 게시일이 45일 넘은 공고가 새로 보이면 목록에만.
- 결과는 기자 전용 저장소(eu-site-permits)로만. 공개 로그에는 건수만(회사·사업 이름은 찍지 않는다).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import io
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "eu_site_permits/v1"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; EU plant-site environmental notices)"}
SK_SITE = "https://www.minv.sk"
SK_LIST = SK_SITE + "/?EIA_za_oszp"
SK_LABEL = "슬로바키아 질리나 지방청 환경영향평가 게시 목록"
SK_LINK = re.compile(r'<a\b[^>]*href="(/swift_data/source/miestna_statna_sprava/[^"]+?\.pdf)"[^>]*>(.*?)</a>', re.S | re.I)
SK_POSTED = re.compile(r"zverejn\S*\s+(?:d[ňn]a\s*)?(\d{1,2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{4})", re.I)
PDF_MAX = 4
PAUSE = 3.0
RETRY_MAX = 3
FRESH_DAYS = 14
STALE_DAYS = 45
SEEN_MAX = 600
KEEP_NOTICES = 200
KEEP_EVENTS_DAYS = 400
# 12-07 첫 실행 뒤: 실제 PDF에서 표 칸이 읽히는지 한 번 시험한다 — 2026-02-03 주민 알림(EPP, 표 신청인 칸 MOBIS Slovakia, 문단엔 앞 공고 이름).
# 첫 실행에서 읽은 PDF 2건은 출입처가 아니라 저장하지 않아, 실제 문서로 칸 읽기가 맞는지 알 길이 없었다. 시험은 한 번(실패면 3번까지).
PROBE_URL = SK_SITE + "/swift_data/source/miestna_statna_sprava/l_rybarik_cp_za/oszp_za/2026/2026_1.pdf"
PROBE_TITLE = "Informácia pre verejnosť: „EPP (Výroba elektronických súčiastok)“"
PROBE_WANT = "현대모비스"
PROBE_TRIES = 3

# 출입처 이름(신청인 칸·사업 이름). 계열사(현대트랜시스·현대글로비스 등)는 출입처가 아니다. 포스코인터내셔널·포스코퓨처엠은 포스코가 아니다.
BEATS = [
    ("현대모비스", re.compile(r"\bMOBIS\b", re.I)),
    ("기아", re.compile(r"\bKia\b", re.I)),
    ("현대차", re.compile(r"\bHyundai\s+Motor\b", re.I)),
    ("현대제철", re.compile(r"\bHyundai\s+Steel\b", re.I)),
    ("현대위아", re.compile(r"\bHyundai\s+WIA\b", re.I)),
    ("HL만도", re.compile(r"\b(?:HL\s+)?Mando\b", re.I)),
    ("한국타이어", re.compile(r"\bHankook\b", re.I)),
    ("넥센타이어", re.compile(r"\bNexen\b", re.I)),
    ("포스코", re.compile(r"\bPOSCO\b(?!\s*(?:International|Future|E\s?&\s?C|DX)\b)", re.I)),
    ("LS전선", re.compile(r"\bLS\s+Cable\b", re.I)),
]

# (코드, 한국어, 등급) — 제목(없으면 본문 첫머리)의 문서 종류. 순서가 중요하다: 이의 알림·전략 문서가 '알림'·'결정'보다 먼저.
KINDS = [
    ("appeal", re.compile(r"odvolan", re.I), "이의(항고) 알림", "B"),
    ("sea", re.compile(r"strategick|územn\w*\s+plán|zmeny\s+a\s+doplnky", re.I), "전략 문서(국토·도시계획 등, SEA)", "C"),
    ("final", re.compile(r"záverečn\w*\s+stanovisk", re.I), "최종 의견(전면 평가 결론)", "B"),
    ("binding", re.compile(r"záväzn\w*\s+stanovisk", re.I), "선별 절차 구속 의견(전면 평가가 필요한지 결론)", "B"),
    ("decision", re.compile(r"\brozhodnuti", re.I), "선별 절차 결정", "B"),
    ("zamer", re.compile(r"\bzámer", re.I), "사업 계획서(zámer) 접수", "A"),
    ("change", re.compile(r"oznámeni\w*\s+o\s+zmene", re.I), "변경 신고 접수", "A"),
    ("notice", re.compile(r"oznámeni\w*\s+o\s+navrhovanej", re.I), "사업 신고 접수", "A"),
    ("info", re.compile(r"informáci\w*\s+(?:pre\s+verejnosť|o\s+navrhovanej)", re.I), "주민 알림(선별 절차 시작)", "A"),
]
OTHER = ("other", "공고", "B")

# PDF 표 칸 이름(pypdf는 표를 '칸 이름 값' 순서로 푼다; 좁은 칸은 'Názov navrhovanej\nčinnosti'처럼 줄이 나뉜다)
# 문단 표시 'b) Okresný…'는 큰 글자로 시작한다 — 칸 안의 'a) zemného plynu' 같은 하위 항목에서 끊지 않는다
PARA = r"[a-j]\)\s+[A-ZÁÄČĎÉÍĹĽŇÓÔŔŠŤÚÝŽ]"
FIELD_END = r"(?=\s+(?:Príslušný\s+orgán|Názov\s+navrhovanej|Miesto\s+realizácie|Predmet\s+činnosti|Navrhovateľ|Povoľujúci\s+orgán|" + PARA + r")|$)"
F_NAME = re.compile(r"Názov\s+(?:zmeny\s+)?navrhovanej\s+činnosti\s*:?\s*(.{3,240}?)" + FIELD_END, re.S)
F_PLACE = re.compile(r"Miesto\s+realizácie\s*:?\s*(.{3,500}?)" + FIELD_END, re.S)
F_SUBJECT = re.compile(r"Predmet\s+činnosti\s*:?\s*(.{3,500}?)" + FIELD_END, re.S)
# 표의 '신청인 이름, 주소 IČO: …' 또는 결정문의 'Navrhovateľ, 이름, 주소, IČO: … (ďalej len „navrhovateľ“)'
F_PROPOSER = re.compile(r"Navrhovateľ\s*[:,]?\s+(?!podľa|je\s|bol|môže|doručil|predložil)(.{3,220}?)"
                        r"(?=,?\s*IČO\b|\s+\(ďalej|\s+doručil|\s+predložil|\s+" + PARA + r"|$)", re.S)
# 신청인 칸 뒤에 이어 붙은 문단 낱말(pypdf가 표 뒤 문장을 붙여 푸는 경우) — 여기서 자른다
PROPOSER_TAIL = re.compile(r"\s+(?:oznámeni\w*|doručil\w*|predložil\w*|navrhovateľ\w*|ktor\w+|zastúpen\w*|podľa)\b.*$", re.S)
F_AUTHORITY = re.compile(r"Povoľujúci\s+orgán\s*:?\s*(.{3,160}?)(?=\s+(?:-\s|" + PARA + r"|Informácie|Rozhodnutie|Stavebné|výsledkom)|,?\s*$)", re.S)
F_STARTED = re.compile(r"(\d{1,2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{4})\s+sa\s+začalo\s+zisťovacie\s+konanie", re.I)
# 사업 이름 따옴표: 'činnosť „…“'·'činnosti: „…“' 가 먼저 — 결정문 첫 따옴표는 대개 '(ďalej len „zákon EIA“)'라 쓰지 않는다
ACT_QUOTE = re.compile(r"činnos\w*\s*:?\s*(?:„|,,|\")\s*(.{3,200}?)\s*[“”\"]", re.S)
TITLE_QUOTE = re.compile(r"(?:„|,,|\")\s*(.{3,200}?)\s*[“”\"]", re.S)
RESULT = [("assess", re.compile(r"\bsa\s+bude\s+posudzovať", re.I), "전면 평가 대상(sa bude posudzovať)"),
          ("no_assess", re.compile(r"\bsa\s+nebude\s+posudzovať", re.I), "전면 평가 안 함(sa nebude posudzovať) — 다른 법의 허가 절차로")]

# 사업 이름·종류에 자주 나오는 낱말(뜻 풀이 — 번역이 아니라 낱말 대응)
GLOSS = [
    (r"fotovoltick", "태양광"), (r"elektráre[ňn]", "발전소"), (r"výrob\w*", "생산"), (r"elektronick\w*\s+súčiast\w*", "전자부품"),
    (r"\bhal[ay]\b", "동(공장 건물)"), (r"sklad\w*", "창고"), (r"rozšíren\w*", "확장"), (r"zmen[ay]\b", "변경"), (r"prístavb\w*", "증축"),
    (r"novostavb\w*", "신축"), (r"lakovn\w*", "도장 공장"), (r"lisovn\w*", "프레스 공장"), (r"zvarovn\w*", "용접 공장"),
    (r"montáž\w*", "조립"), (r"batéri\w*", "배터리"), (r"akumulátor\w*", "축전지"), (r"elektromobil\w*", "전기차"),
    (r"parkov\w*", "주차"), (r"stojísk", "주차면"), (r"kotol\w*", "보일러"), (r"čistiar\w*\s+odpadových\s+vôd", "폐수처리장"),
    (r"odpad\w*", "폐기물"), (r"plynov\w*\s+zariaden\w*", "가스 설비"), (r"logistick\w*", "물류"), (r"administratívn\w*\s+budov\w*", "사무동"),
    (r"skúšobn\w*", "시험"), (r"kapacit\w*", "용량"), (r"strojársk\w*", "기계"), (r"elektrotechnick\w*", "전기·전자"),
    (r"zlievar\w*", "주조"), (r"pneumatik\w*", "타이어"), (r"vodík\w*", "수소"), (r"energetick\w*", "에너지"),
]


def tidy(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", str(s or "")))).strip()


def iso(d, m, y):
    try:
        return dt.date(int(y), int(m), int(d)).isoformat()
    except ValueError:
        return None


def sk_items(page):
    """목록 화면의 공고 링크 → [{id, path, url, title, posted, raw}] (게시 순서 그대로, 쿠키 안내 등 다른 PDF는 뺀다)."""
    out, seen = [], set()
    for path, label in SK_LINK.findall(page or ""):
        path = html.unescape(path)
        if path in seen:
            continue
        seen.add(path)
        raw = tidy(label)
        m = SK_POSTED.search(raw)
        title = re.sub(r"\s*\((?:PDF|DOCX?|ZIP)[^)]*\)\s*$", "", raw, flags=re.I)
        title = re.sub(r"[\s,.;]*\bzverejn\S*\s+(?:d[ňn]a\s*)?\d{1,2}\s*\.\s*\d{1,2}\s*\.\s*\d{4}.*$", "", title, flags=re.I).strip(" ,;")
        out.append({"id": "skza:" + hashlib.sha1(path.encode("utf-8")).hexdigest()[:12], "path": path, "url": SK_SITE + path,
                    "title": title or raw, "posted": iso(*m.groups()) if m else None})
    return out


def title_name(title):
    """목록 제목의 사업 이름(따옴표 안, 닫는 따옴표가 없으면 끝까지) — 기준선 줄은 PDF를 안 읽어 이것만 있다."""
    m = re.search(r"(?:„|,,|\")\s*(.{3,200}?)\s*(?:[“”\"]|$)", title or "")
    return m.group(1).strip(" ,") if m else None


def beat_of(s):
    for name, rx in BEATS:
        if rx.search(s or ""):
            return name
    return None


def kind_of(title, text=""):
    for code, rx, ko, tier in KINDS:
        if rx.search(title or ""):
            return code, ko, tier
    head = (text or "")[:700]
    for code, rx, ko, tier in KINDS:
        if code in ("binding", "decision", "final", "appeal") and rx.search(head):
            return code, ko, tier
    return OTHER


def _one(rx, text, n=400):
    m = rx.search(text)
    return re.sub(r"\s+", " ", m.group(1)).strip(" ,;:")[:n] if m else None


def fields(text, title=""):
    """PDF 본문 → 표 칸·결론. 칸 이름이 없는 결정문은 신청인 문장, 사업 이름은 목록 제목의 따옴표·'činnosti „…“' 순서로."""
    t = re.sub(r"[ \t ]+", " ", unicodedata.normalize("NFC", text or ""))
    t = re.sub(r"\s*\n\s*", "\n", t)
    flat = re.sub(r"\s+", " ", t)
    f = {"name": _one(F_NAME, flat, 240), "place": _one(F_PLACE, flat, 300), "subject": _one(F_SUBJECT, flat, 300),
         "proposer": _one(F_PROPOSER, flat, 200), "authority": _one(F_AUTHORITY, flat, 160)}
    if f["name"]:
        f["name"] = f["name"].strip("„“\"” ,")
    if f["proposer"]:
        f["proposer"] = PROPOSER_TAIL.sub("", f["proposer"]).strip(" ,;:") or None
    m = F_STARTED.search(flat)
    f["started"] = iso(*m.groups()) if m else None
    f["result"] = next((ko for code, rx, ko in RESULT if rx.search(flat)), None)
    f["table"] = bool(f["name"] and (f["proposer"] or f["place"]))
    if not f["name"]:
        q = TITLE_QUOTE.search(title or "") or ACT_QUOTE.search(flat)
        if q:
            f["name"] = q.group(1).strip(" ,")[:240] or None
    return {k: v for k, v in f.items() if v not in (None, "")}


def gloss(*texts):
    s = " ".join(t for t in texts if t)
    out = []
    for rx, ko in GLOSS:
        m = re.search(rx, s, re.I)
        if m and ko not in [k for _, k in out]:
            out.append((m.group(0), ko))
    return " · ".join(f"{w}={ko}" for w, ko in out[:8])


def mention(text, company):
    rx = dict(BEATS)[company]
    m = rx.search(text or "")
    if not m:
        return None
    flat = re.sub(r"\s+", " ", text)
    m = rx.search(flat)
    return flat[max(0, m.start() - 140):m.end() + 140].strip()


def pdf_text(content):
    from pypdf import PdfReader
    return "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(content)).pages[:6])


def assess(item, text):
    """새 공고 하나 → 출입처 기록(dict) 또는 None. 신청인 칸·사업 이름이 먼저, 본문 언급은 C."""
    f = fields(text, item["title"]) if text else {}
    code, ko, tier = kind_of(item["title"], text)
    company = beat_of(f.get("proposer")) or beat_of(f.get("name")) or beat_of(item["title"])
    how = "신청인" if beat_of(f.get("proposer")) else "사업 이름" if company else None
    rec = {**{k: item[k] for k in ("id", "url", "title", "posted")}, "country": "슬로바키아", "office": "질리나 지방청",
           "docKind": code, "kindKo": ko, **f}
    g = gloss(f.get("name") or item["title"], f.get("subject"))
    if g:
        rec["gloss"] = g
    if company:
        if f.get("proposer") and not beat_of(f["proposer"]) and how == "사업 이름":
            how = "사업 이름(신청인은 다른 회사)"
        return {**rec, "company": company, "matchedBy": how, "tier": tier}
    hit = next((name for name, rx in BEATS if rx.search(text or "")), None)
    if hit:
        return {**rec, "company": hit, "matchedBy": "본문 언급", "tier": "C", "quote": mention(text, hit)}
    return None


def line(x):
    name = x.get("name") or x.get("title") or ""
    parts = [f"{x.get('country', '슬로바키아')} {x.get('office', '질리나 지방청')} 환경영향평가 {x.get('kindKo') or '공고'}"
             f"({x.get('posted') or '게시일 미기재'} 게시) · 사업 「{name[:200]}」"]
    if x.get("proposer"):
        parts.append(f"신청인 {x['proposer'][:160]}")
    if x.get("place"):
        parts.append(f"장소 {x['place'][:140]}")
    if x.get("subject"):
        parts.append(f"사업 종류 {x['subject'][:200]}")
    if x.get("started"):
        parts.append(f"선별 절차 시작 {x['started']}")
    if x.get("result"):
        parts.append(f"결론 {x['result']}")
    if x.get("authority"):
        parts.append(f"허가 기관 {x['authority'][:100]}")
    if x.get("matchedBy") == "본문 언급":
        parts.append(f"출입처는 본문에만 나옴 「{(x.get('quote') or '')[:300]}」")
    elif x.get("matchedBy") and x["matchedBy"] != "신청인":
        parts.append(f"출입처 이름은 {x['matchedBy']}에")
    g = gloss(name, x.get("subject"))
    if g:
        parts.append(f"낱말 풀이 {g}")
    return " · ".join(parts)


def event_of(x, stamp):
    return {"id": x["id"], "kind": f"{x.get('country', '슬로바키아')} 공장 환경영향평가 {x.get('kindKo') or '공고'}",
            "tier": x["tier"], "company": x["company"], "country": x.get("country", "슬로바키아"), "date": x.get("posted"),
            "detectedAt": stamp, "url": x["url"],
            "text": line(x) + " · 슬로바키아 정부 공개 공고(선별 절차·의견 — 허가·착공·투자 확정 아님, 규모·일정은 원문 PDF·회사 확인)"}


def run(now, previous=None, *, get=None, sleep=time.sleep, pdf=pdf_text):
    if get is None:
        import requests
        get = requests.get
    prev = previous or {}
    stamp = now.isoformat(timespec="seconds")
    seen = [s for s in prev.get("seen") or [] if isinstance(s, str)]
    seen_set = set(seen)
    retry = {k: v for k, v in (prev.get("retry") or {}).items() if isinstance(v, int)}
    known = {x["id"]: x for x in prev.get("notices") or [] if isinstance(x, dict) and x.get("id")}
    for x in known.values():   # 12-07 첫 실행 기준선 줄에는 사업 이름이 없었다 — 제목 따옴표에서 채운다
        if x.get("baseline") and not x.get("name") and title_name(x.get("title")):
            x["name"] = title_name(x["title"])
    events = [e for e in prev.get("events") or [] if isinstance(e, dict)]
    have = {e["id"] for e in events}
    first = not prev.get("baselineAt")
    check = {"source": SK_LABEL, "status": "ok", "listed": 0, "new": 0, "read": 0, "beat": 0, "mention": 0, "unread": 0, "deferred": 0,
             "table": 0, "proposer": 0, "textless": 0}

    def keep(status, error):
        check.update(status=status, error=error)
        return {**{k: v for k, v in prev.items() if k not in ("generatedAt", "status", "checks")},
                "schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": [check], "rules": RULES}

    try:
        r = get(SK_LIST, headers=UA, timeout=40)
    except Exception as e:  # noqa: BLE001
        return keep("failed", type(e).__name__)
    if r.status_code != 200:
        return keep("failed", f"HTTP {r.status_code}")
    items = sk_items(r.text)
    check["listed"] = len(items)
    if not items:
        return keep("failed", "목록 0줄(화면 모양 바뀜?)")
    fresh_from = (now.date() - dt.timedelta(days=FRESH_DAYS)).isoformat()
    stale_from = (now.date() - dt.timedelta(days=STALE_DAYS)).isoformat()

    def mark(i):
        if i not in seen_set:
            seen_set.add(i)
            seen.append(i)
        retry.pop(i, None)

    todo = []
    for it in items:
        if it["id"] in seen_set:
            if it["id"] in known:
                known[it["id"]]["lastSeen"] = stamp
            continue
        check["new"] += 1
        if first and not ((it.get("posted") or "") >= fresh_from):
            mark(it["id"])   # 기준선: 옛 공고는 PDF를 받지 않는다 — 제목에 출입처 이름이 있는 것만 목록에
            co = beat_of(it["title"])
            if co:
                code, ko, tier = kind_of(it["title"])
                known[it["id"]] = {**{k: it[k] for k in ("id", "url", "title", "posted")}, "country": "슬로바키아", "office": "질리나 지방청",
                                   "docKind": code, "kindKo": ko, "company": co, "matchedBy": "제목", "tier": tier,
                                   **({"name": title_name(it["title"])} if title_name(it["title"]) else {}),
                                   "baseline": True, "firstSeen": stamp, "lastSeen": stamp}
            continue
        todo.append(it)
    read = 0
    for it in todo:
        if read >= PDF_MAX:
            check["deferred"] += 1   # 다음 실행에
            continue
        if read:
            sleep(PAUSE)
        read += 1
        text, err = None, None
        try:
            pr = get(it["url"], headers=UA, timeout=60)
            if pr.status_code != 200:
                err = f"HTTP {pr.status_code}"
            else:
                text = pdf(pr.content) or ""
        except Exception as e:  # noqa: BLE001
            err = type(e).__name__
        if err is not None:
            retry[it["id"]] = retry.get(it["id"], 0) + 1
            if retry[it["id"]] < RETRY_MAX:
                continue
            check["unread"] += 1   # 세 번 못 받으면 제목만으로
            text = ""
        check["read"] += 1 if err is None else 0
        mark(it["id"])
        if err is None:   # 실제 PDF에서 칸이 읽히는지(출입처 아닌 공고 포함) — 건수만
            f = fields(text, it["title"]) if text.strip() else {}
            check["textless"] += 0 if text.strip() else 1
            check["table"] += 1 if f.get("table") else 0
            check["proposer"] += 1 if f.get("proposer") else 0
        rec = assess(it, text)
        if rec is None:
            continue
        if not text:
            rec["unreadPdf"] = err or "본문 글자 없음(스캔)"
        rec.update(firstSeen=stamp, lastSeen=stamp)
        known[rec["id"]] = rec
        check["mention" if rec["matchedBy"] == "본문 언급" else "beat"] += 1
        stale = bool(rec.get("posted")) and rec["posted"] < stale_from
        if stale:
            rec["stale"] = True
        elif rec["id"] not in have:
            events.append(event_of(rec, stamp))
            have.add(rec["id"])
    probe = probe_of(prev.get("probe"), get, sleep, pdf, stamp, bool(todo))
    failed_reads = sum(1 for it in todo[:PDF_MAX] if it["id"] in retry)
    status = "partial" if failed_reads else "ok"
    check["status"] = status
    if failed_reads:
        check["error"] = f"PDF {failed_reads}건 못 받음(다음 실행에 다시)"
    keep_from = (now - dt.timedelta(days=KEEP_EVENTS_DAYS)).isoformat()
    notices = sorted(known.values(), key=lambda x: (x.get("posted") or "", x.get("firstSeen") or ""), reverse=True)[:KEEP_NOTICES]
    events = sorted((e for e in events if str(e.get("detectedAt")) >= keep_from), key=lambda e: e["detectedAt"], reverse=True)[:100]
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "baselineAt": prev.get("baselineAt") or stamp,
            "checks": [check], "seen": seen[-SEEN_MAX:], "retry": retry, "notices": notices, "events": events,
            "list": SK_LIST, "rules": RULES, **({"probe": probe} if probe else {})}


def probe_of(prev, get, sleep, pdf, stamp, paused):
    """알려진 출입처 PDF로 칸 읽기 시험(한 번). 이미 끝났거나 세 번 실패했으면 이전 결과 그대로."""
    if isinstance(prev, dict) and (prev.get("status") == "ok" or int(prev.get("tries") or 0) >= PROBE_TRIES):
        return prev
    tries = int((prev or {}).get("tries") or 0) + 1
    if paused:
        sleep(PAUSE)
    try:
        r = get(PROBE_URL, headers=UA, timeout=60)
        if r.status_code != 200:
            return {"status": f"HTTP {r.status_code}", "tries": tries, "at": stamp, "url": PROBE_URL}
        text = pdf(r.content) or ""
    except Exception as e:  # noqa: BLE001
        return {"status": type(e).__name__, "tries": tries, "at": stamp, "url": PROBE_URL}
    f = fields(text, PROBE_TITLE) if text.strip() else {}
    rec = assess({"id": "probe", "url": PROBE_URL, "title": PROBE_TITLE, "posted": "2026-02-03"}, text) or {}
    return {"status": "ok", "tries": tries, "at": stamp, "url": PROBE_URL, "chars": len(text), "table": bool(f.get("table")),
            "name": f.get("name"), "proposer": f.get("proposer"), "started": f.get("started"), "company": rec.get("company"),
            "matchedBy": rec.get("matchedBy"), "want": PROBE_WANT, "pass": rec.get("company") == PROBE_WANT and rec.get("matchedBy") == "신청인"}


RULES = [
    "슬로바키아 질리나 지방청(Okresný úrad Žilina) 환경과 EIA 게시 목록(minv.sk/?EIA_za_oszp): 기아 슬로바키아(Teplička nad Váhom)·현대모비스 슬로바키아(Gbeľany) 공장이 있는 곳. "
    "새 공고 PDF의 표 칸(사업 이름·장소·사업 종류·신청인)과 선별 절차 시작일·결론을 읽는다.",
    "출입처 이름이 신청인 칸이나 사업 이름에 있으면 출입처 공고 — 주민 알림·(변경) 신고·사업 계획서 접수는 A(공장 변경 계획의 첫 공식 기록), "
    "선별 절차 결론(구속 의견·결정)·최종 의견·이의는 B. 신청인이 다르고 본문에만 나오면 C(본문 언급).",
    "공고는 허가·착공·투자 확정이 아니다(선별 절차는 전면 환경영향평가가 필요한지 정하는 단계). 규모·일정은 원문 PDF와 회사로 확인.",
    "첫 실행은 기준선(옛 공고는 PDF를 받지 않고 제목에 출입처 이름이 있는 것만 목록에) — 게시일 14일 안·앞날은 첫 실행이라도 새 항목. "
    "게시일 45일 넘은 공고가 새로 보이면 목록에만. 조회 실패는 0건이 아니라 미확인.",
]


def main():
    import private_store
    now = dt.datetime.now(KST)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("eu-site-permits", token)
        except private_store.StoreError as e:
            print(f"::warning title=eu-site-permits-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    doc = run(now, previous)
    c = doc["checks"][0]
    new = [e for e in doc.get("events") or [] if e.get("detectedAt") == doc["generatedAt"]]
    print(f"::notice title=eu-site-permits::상태 {doc['status']} · {c['source']} {c['listed']}줄 · 새 공고 {c['new']} · PDF 읽음 {c['read']}"
          f"(표 칸 {c.get('table', 0)} · 신청인 칸 {c.get('proposer', 0)} · 글자 없음 {c.get('textless', 0)})"
          f" · 출입처 {c['beat']} · 본문 언급 {c['mention']} · 못 읽음 {c['unread']} · 다음 실행으로 {c['deferred']} · 이번 새 이벤트 {len(new)}"
          + (f" · {c['error']}" if c.get("error") else ""))
    pb = doc.get("probe") or {}
    if pb and pb.get("at") == doc["generatedAt"]:   # 시험한 실행에만(회사·사업 이름은 찍지 않는다)
        print(f"::notice title=eu-site-permits-probe::확인용 PDF(2026-02-03 공고) {pb['status']} · 글자 {pb.get('chars', 0)}자"
              f" · 표 칸 {'예' if pb.get('table') else '아니오'} · 신청인 칸 {'예' if pb.get('proposer') else '아니오'}"
              f" · 기대한 출입처와 신청인 칸 일치 {'예' if pb.get('pass') else '아니오'} · 시도 {pb.get('tries')}")
    if not token:
        print("::warning title=eu-site-permits-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed" and not previous:
        sys.exit("유럽 공장 환경영향평가 목록 조회 실패 — 저장하지 않음(0건 아님)")
    status = private_store.put("eu-site-permits", doc, token)
    print(f"::notice title=eu-site-permits-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
