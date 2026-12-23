"""무역구제 감시: EU 철강 쿼터(TARIC) 한국 몫 소진, 미국 관보의 한국산 무역구제·ITC 고시, 호주·캐나다·인도 공고 목록,
국내 무역위원회(진행 사건·진행일정·회의 안건·보도자료, scripts/ktc_watch.py), 무역협회 대한 수입규제DB(세계 각국, scripts/kita_watch.py),
미국 ITC 문서 시스템 EDIS(한국산 제소·출입처가 당사자인 서면·출입처 이름이 표지에 든 337 제소장, scripts/edis_watch.py).

- EU TARIC: 이번 분기 한국 관련 관세쿼터(09xxxx) 초기 물량·잔량·소진일·CN 코드. 사용률 80% 이상·소진을 표시하고
  직전 확인 대비 사용률 변화를 남긴다.
- 미국 관보(Federal Register API): 상무부(ITA)·ITC 고시 중 'Republic of Korea'가 들어간 것. 조사 개시·예비·최종 판정을 구분한다.
- 호주·캐나다·인도: 공고 목록 페이지에서 'Korea'가 들어간 줄이 새로 생기면 변경으로 남긴다.
- 무역위원회: 새 조사·진행일정 새 줄·진행 목록에서 빠짐·회의 안건(회의 약 1주 전 개요 PDF)·보도자료. 첫 실행은 기준선.
- 결과는 기자 전용 저장소(trade-remedy)로만. 공개 로그는 건수만. 조회 실패는 0건이 아니다.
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
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "trade_remedy/v1"
CONFIG = ROOT / "data" / "trade_remedy_pages.json"
TARIC = "https://ec.europa.eu/taxation_customs/dds2/taric"
FR_API = "https://www.federalregister.gov/api/v1/documents.json"
FR_DAYS = 45
KEEP_DAYS = 120
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
HEADERS = {"User-Agent": UA, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"}
# CN chapter prefix → product (Korean). Longest prefix wins.
PRODUCTS = [("721070", "컬러강판(유기코팅)"), ("721240", "컬러강판(유기코팅)"), ("720851", "후판"), ("720852", "후판"),
            ("7208", "열연"), ("7211", "열연"), ("7209", "냉연"), ("7210", "도금·기타 표면처리"), ("7212", "도금·기타 표면처리"),
            ("7219", "스테인리스 판재"), ("7220", "스테인리스 판재"), ("7213", "선재"), ("7214", "봉강"), ("7215", "봉강"),
            ("7216", "형강"), ("7217", "강선"), ("7221", "스테인리스 선재"), ("7222", "스테인리스 봉강"), ("7225", "합금강 판재"),
            ("7226", "합금강 판재"), ("7228", "합금강 봉형강"), ("7304", "강관(무계목)"), ("7305", "강관(대구경)"), ("7306", "강관(용접)"),
            ("7301", "시트파일"), ("7302", "철도용 강재")]
BEAT_PRODUCTS = re.compile(r"steel|iron|pipe|tube|tubular|wire|rebar|plate|sheet|coil|stainless|transformer|cable|conductor|aluminum|"
                           r"zinc|copper|tire|tyre|polysilicon|solar|silicon|chemical|resin|polyethylene|terephthal|fiber|"
                           r"rod|bar|strip|electrical|vehicle|automotive|battery|graphite|lithium|"
                           r"rubber|polypropylene|polyvinyl|polystyrene|acrylonitrile", re.I)
# Beat companies as they appear in US trade notices (respondents, rate tables). 동국제강 and 동국씨엠 are separate companies;
# POSCO International / POSCO Future M are not 포스코.
BEAT_NAMES = [
    ("포스코", r"\bPOSCO\b(?!\s*(?:International|Future|E&C|DX|Holdings))"), ("포스코홀딩스", r"POSCO Holdings"),
    ("현대제철", r"Hyundai Steel"), ("동국제강", r"Dongkuk Steel"), ("동국씨엠", r"Dongkuk (?:CM|Coated)"),
    ("세아제강", r"SeAH Steel(?! Holdings)"), ("세아홀딩스", r"SeAH (?:Steel )?Holdings"), ("KG스틸", r"\bKG (?:Dongbu )?Steel|KG Dongbu"),
    ("고려아연", r"Korea Zinc"), ("영풍", r"Young ?Poong"), ("현대차", r"Hyundai Motor"), ("기아", r"\bKia\b"),
    ("현대모비스", r"Hyundai Mobis"), ("현대위아", r"Hyundai WIA"), ("HL만도", r"\bMando\b"),
    ("한국타이어", r"Hankook Tire"), ("넥센타이어", r"Nexen Tire"), ("금호타이어", r"Kumho Tire"),
    ("HD현대일렉트릭", r"HD Hyundai Electric|Hyundai Electric (?:&|and) Energy|Hyundai Power Transformers"),
    ("LS일렉트릭", r"\bLS Electric|\bLSIS\b"), ("LS전선", r"\bLS Cable"), ("대한전선", r"Taihan"), ("LS MnM", r"\bLS MnM|LS-Nikko"),
    ("두산에너빌리티", r"Doosan Enerbility|Doosan Heavy"), ("효성중공업(관련)", r"Hyosung Heavy"), ("일진전기(관련)", r"Iljin Electric"),
    ("한화솔루션", r"Hanwha Solutions|Hanwha Q ?CELLS|\bQcells\b"),
    # 네덜란드 비료·메탄올 OCI(OCI N.V.·OCI Global·OCI Nitrogen)는 OCI가 아니다 — 미국 ITC 비료(UAN) 사건에 나온다
    ("OCI", r"\bOCI\b(?!\s*(?:N\.?\s?V\b|Global|Nitrogen|Methanol|Partners|Fertili[sz]er|Agro|Beaumont|Iowa))"), ("GS칼텍스", r"GS Caltex"),
    ("태광", r"Taekwang"), ("DL케미칼", r"DL Chemical"), ("동성케미칼", r"Dongsung Chemical"), ("KG모빌리티", r"KG Mobility"),
    ("솔루스첨단소재", r"Solus Advanced Materials"),   # 12-20 기자 명시
    # 11-01 기자 명시: 석유화학·정유. 자회사(LG Energy Solution·Kumho P&B·Lotte Chemical Titan·SK Energy·SK Geo Centric)는 아니다.
    # S-Oil은 하이픈을 꼭 둔다(대소문자 무시라 'soil'이 걸린다).
    ("LG화학", r"\bLG Chem(?:ical)?\b"), ("롯데케미칼", r"Lotte Chemical(?!\s*Titan)"), ("금호석유화학", r"Kumho Petrochemical"),
    ("S-OIL", r"\bS-Oil\b"), ("HD현대오일뱅크", r"Hyundai Oil ?bank"), ("SK이노베이션", r"\bSK Innovation"),
]
# 12-07: 'termination'이 'Determinations' 안에도 있어 ITC 판정(「Welded Line Pipe From South Korea and Turkey; Determinations」 — 일몰 재심 '유지')이
# '철회·종료'로, ITC 「…; Scheduling of the Final Phase of Antidumping Duty Investigations」(일정 공고)가 '최종 판정'으로 떴다(최종 판정 다음 절차 안내까지 붙음).
# 일정 공고·ITC 판정을 먼저 보고, 철회·종료는 낱말 경계로만.
STAGE = [("일정 공고", r"\bScheduling of\b"), ("ITC 판정", r";\s*Determinations?\b"),
         ("개시", r"initiation|institution of|commencement"), ("예비 판정", r"preliminary"), ("최종 판정", r"final"),
         ("연례 재심", r"administrative review"), ("일몰 재심", r"sunset|five-year|expiry"), ("범위 판정", r"scope"),
         ("철회·종료", r"\brevocation\b|\btermination\b|\brescission\b|\brescind")]


# 12-07: 연방관보는 자동 접속으로 본 요청을 API 밖 주소(문서 본문 등)에서 확인 화면(unblock.federalregister.gov, HTTP 200)으로 넘긴다
# (같은 날 워커에서 문서 본문 하나가 이 화면으로 넘어감). 그 화면을 본문으로 읽으면 '출입처 없음·세율 표 못 읽음'으로 잘못 남는다 —
# 실패로 돌려주고(호출부는 429처럼 이번 실행 본문 읽기를 멈춘다) 확인 화면은 넘지 않는다.
FR_BLOCK = re.compile(r"flagged as potentially automated|Federal Register :: Request Access", re.I)
FR_BLOCK_ERR = "관보 자동 접속 확인 화면"


# 12-08: 게재된 관보 문서 본문은 GPO govinfo 공식판(같은 글자 — 2026-19529 내용 해시가 관보 full_text와 같음)에서 먼저 읽는다. 연방관보는
# '자동 접속이 많아 프로그램 접속은 API로만'이라며 API 밖 주소(full_text)에 확인 화면을 띄웠다(12-08 00:06 Actions). govinfo robots.txt는
# /content/를 막지 않는다. govinfo에 아직 없으면(게재 당일 등) 연방관보 주소로 한 번. 사전 공개본(public-inspection raw_text)은 연방관보에만 있다.
FR_FULLTEXT = re.compile(r"^https://www\.federalregister\.gov/documents/full_text/text/(\d{4})/(\d{2})/(\d{2})/(\d{4}-\d{4,6})\.txt$")
GOVINFO_HTML = "https://www.govinfo.gov/content/pkg/FR-{y}-{mo}-{d}/html/{no}.htm"


def govinfo_of(url):
    m = FR_FULLTEXT.match(str(url or ""))
    return GOVINFO_HTML.format(y=m[1], mo=m[2], d=m[3], no=m[4]) if m else None


def _get_once(url, params, get, headers, timeout):
    try:
        r = get(url, params=params or {}, headers=headers, timeout=timeout)
    except Exception as e:
        return None, type(e).__name__
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    # 12-08: 사전 공개본 원문(text/plain, 문자셋 표시 없음)을 requests가 ISO-8859-1로 풀어 제목이 'TÃ¼rkiye'로 깨졌다 — UTF-8로 다시 푼다
    raw, enc = getattr(r, "content", None), (getattr(r, "encoding", None) or "").lower()
    body = None
    if isinstance(raw, (bytes, bytearray)) and enc in ("", "iso-8859-1", "latin-1", "latin1"):
        try:
            body = bytes(raw).decode("utf-8")
        except UnicodeDecodeError:
            body = None
    if body is None:
        body = r.text if hasattr(r, "text") else r.content.decode("utf-8", "replace")
    if "unblock.federalregister.gov" in str(getattr(r, "url", "") or "") or ("federalregister.gov" in str(url) and FR_BLOCK.search(body[:3000])):
        return None, FR_BLOCK_ERR
    return body, None


def unmojibake(t):
    """UTF-8을 ISO-8859-1로 잘못 푼 글자('TÃ¼rkiye')를 되돌린다 — 저장된 사전 공개본 제목(12-08). 아니면 그대로."""
    if not re.search(r"[ÃÂ][\x80-\xbf]", t or ""):
        return t
    try:
        return t.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return t


# 12-08: 한 실행 안에서 연방관보가 확인 화면을 띄우면 그 뒤 연방관보 API 밖 주소(사전 공개본 원문·govinfo에 없는 문서)는 부르지 않는다 —
# 게재 문서는 govinfo로 계속 읽는다. federal_register()가 실행마다 되돌린다.
FR_STATE = {"blocked": False}


def get_text(url, *, params=None, get=None, headers=HEADERS, timeout=40):
    if get is None:
        import requests
        get = requests.get
    alt = govinfo_of(url) if not params else None
    if alt:
        body, _ = _get_once(alt, None, get, headers, timeout)
        if body is not None and "FR Doc" in body[:8000]:
            return body, None
    if FR_STATE["blocked"] and "federalregister.gov" in str(url) and "/api/" not in str(url):
        return None, FR_BLOCK_ERR
    body, err = _get_once(url, params, get, headers, timeout)
    if err == FR_BLOCK_ERR:
        FR_STATE["blocked"] = True
    return body, err


def plain(raw):
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", t))).strip()


def text_lines(raw):
    """Tags removed but line breaks kept (FR full text comes as <pre> or plain text)."""
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    t = re.sub(r"(?i)<br\s*/?>|</(?:p|tr|li|div|h\d)>", "\n", t)
    return html.unescape(re.sub(r"(?s)<[^>]+>", " ", t))


# ---------- EU TARIC ----------

def quarter_start(day):
    return dt.date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)


def previous_quarter(start):
    return quarter_start(start - dt.timedelta(days=1))


def number(s):
    """TARIC prints plain numbers with a dot decimal and no thousands separator ('15126425.659')."""
    try:
        return float(str(s).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def iso(dmy):
    return f"{dmy[6:]}-{dmy[3:5]}-{dmy[:2]}" if dmy else None


def product_of(codes):
    for code in (re.sub(r"\D", "", c) for c in codes):
        for prefix, name in sorted(PRODUCTS, key=lambda x: -len(x[0])):
            if code.startswith(prefix):
                return name
    return None


def parse_quota_detail(raw):
    """quota_tariff_details.jsp → amounts in tonnes (kg/1000), exhaustion date, origin scope, CN codes."""
    t = plain(raw)
    def g(rx):
        m = re.search(rx, t, re.I)
        return m.group(1).strip() if m else None
    initial, balance = number(g(r"Initial amount\s*([\d.,]+)")), number(g(r"\bBalance\s*([\d.,]+)"))
    if initial is None or balance is None:
        return None
    unit = g(r"Initial amount\s*[\d.,]+\s*([A-Za-z]+(?: metre)?)") or ""
    k = 1 / 1000 if unit.lower().startswith("kilogram") else 1
    awaiting = number(g(r"awaiting allocation\s*(?:\(\s*indicative\s*\))?\s*([\d.,]+)"))
    origin = g(r"\bOrigin\s*(.*?)\s*Initial amount") or ""
    others = re.sub(r"European Union|Korea, Republic of \(South Korea\)", "", origin).strip(" ,")
    tail = t.split("Associated TARIC code", 1)[1] if "Associated TARIC code" in t else ""
    codes = re.findall(r"\b(\d{4} \d{2} \d{2}(?: \d{2})?)\b", tail)
    validity = re.search(r"Validity period\s*(\d{2}-\d{2}-\d{4})\s*-\s*(\d{2}-\d{2}-\d{4})", t)
    return {"origin": origin, "scope": "한국 전용" if re.search(r"Korea", origin) and not others else
            ("공동(한국 포함)" if re.search(r"Korea", origin) else "공동"),
            "unit": "t" if k != 1 else unit, "initialT": round(initial * k, 1), "balanceT": round(balance * k, 1),
            "awaitingT": round(awaiting * k, 1) if awaiting is not None else None,
            "usedPct": round((initial - balance) / initial * 100, 1) if initial else None,
            "exhaustedOn": iso(g(r"Exhaustion date\s*(\d{2}-\d{2}-\d{4})")),
            "critical": (g(r"\bCritical\s*(Yes|No)\b") or "").lower() == "yes",
            "periodStart": iso(validity.group(1)) if validity else None, "periodEnd": iso(validity.group(2)) if validity else None,
            "cn": codes[:6], "product": product_of(codes)}


def taric_orders(year, start, *, get=None, sleep=time.sleep):
    """Steel quota order numbers (099xxx) listed for Korea whose period starts on `start` (quota_list.jsp, 20 rows a page)."""
    found, errors, pages = set(), [], 0
    want = start.strftime("%d-%m-%Y")
    for origin in ("KR", "1011"):
        rows_seen = 0
        for offset in range(0, 400, 20):
            raw, err = get_text(f"{TARIC}/quota_list.jsp", params={"Lang": "en", "Year": year, "Origin": origin, "Expand": "true",
                                                                 "Critical": "", "Status": "", "Code": "", "Offset": offset}, get=get)
            sleep(0.5)
            pages += 1
            if err:
                errors.append(f"목록 {origin} {err}")
                break
            n = 0
            for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", raw):
                cells = [plain(c) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)]
                if not cells or not re.fullmatch(r"09\d{4}", cells[0]):
                    continue
                n += 1
                if cells[0].startswith("099") and want in cells:
                    found.add(cells[0])
            rows_seen += n
            if n < 20:
                break
        if rows_seen:
            break  # the ISO code worked; the numeric geo code is only a fallback
    return sorted(found), errors, pages


def quota_tags(d):
    tags = []
    if d.get("exhaustedOn"):
        tags.append(f"[소진 {d['exhaustedOn']} · 분기 {d['daysToExhaust'] + 1}일째]")
    elif d.get("usedPct") is not None and d["usedPct"] >= 80:
        tags.append(f"[사용률 {d['usedPct']}%]")
    if d.get("awaitingT"):
        tags.append(f"[배정 대기 {d['awaitingT']:,}t]")
    if d.get("prevUsedPct") is not None and d.get("usedPct") is not None and d["usedPct"] - d["prevUsedPct"] >= 10:
        tags.append(f"[직전 확인 대비 +{round(d['usedPct'] - d['prevUsedPct'], 1)}%p]")
    last = d.get("lastQuarter") or {}
    if d.get("daysToExhaust") is not None and last.get("daysToExhaust") is not None and d["daysToExhaust"] < last["daysToExhaust"]:
        tags.append(f"[직전 분기보다 {last['daysToExhaust'] - d['daysToExhaust']}일 빨리 소진]")
    return tags


def taric(now, seeds, previous, *, get=None, sleep=time.sleep):
    start = quarter_start(now.date() if isinstance(now, dt.datetime) else now)
    last_start = previous_quarter(start)
    orders, errors, pages = taric_orders(start.year, start, get=get, sleep=sleep)
    prev = {q["order"]: q for q in (previous or {}).get("quotas", []) if isinstance(q, dict) and q.get("status") == "ok"}
    history = {k: dict(v) for k, v in ((previous or {}).get("quotaHistory") or {}).items() if isinstance(v, dict)}
    # 운영 11-21(토) 09:30: 목록이 비어(유지보수 화면으로 보임) 저장분이 30개 → 3개(시드)로 줄었다. 이번 분기에 이미 알던 쿼터(직전 저장분·이력)는
    # 목록에 안 나와도 다시 조회한다
    known = {q["order"] for q in (previous or {}).get("quotas", []) if isinstance(q, dict) and q.get("periodStart") == start.isoformat() and q.get("order")}
    known |= {o for o, h in history.items() if start.isoformat() in h}
    orders = sorted(set(orders) | set(seeds) | known)
    had_state = bool(prev) or any(start.isoformat() in h for h in history.values())
    seen_before = {o: dict(h.get(start.isoformat()) or {}) for o, h in history.items()}   # 이번 실행이 이력을 고치기 전
    out = []

    def detail(order, period):
        raw, err = get_text(f"{TARIC}/quota_tariff_details.jsp", params={"Lang": "en", "StartDate": period.isoformat(), "Code": order}, get=get)
        sleep(0.5)
        if err:
            return None, err
        d = parse_quota_detail(raw)
        if d:
            return d, None
        # 12-19(토) 09:30: 30개 모두 '형식 불일치' — 무엇이 왔는지(유지보수 화면 등) 남기지 않아 원인을 못 가렸다. 페이지 제목이나 첫 글자를 짧게 붙인다
        title = plain((re.search(r"(?is)<title[^>]*>(.*?)</title>", raw or "") or [None, ""])[1])
        # 12-19 11:59: 제목은 정상 화면과 같은 'TARIC / QUOTA'였다 — 본문 첫머리(메뉴 뒤 안내 문구)까지 붙여야 무엇이 왔는지 보인다
        body = plain(re.sub(r"(?is)<(?:title|nav|header)[^>]*>.*?</(?:title|nav|header)>", " ", (raw or "").replace("\ufeff", "")))
        hint = " — ".join(x for x in (title[:40], body[:100]) if x)
        # 12-19 12:27: 받은 화면 첫머리가 새 누리집 틀의 메뉴 글('Title of the site Accessibility tools …')뿐이라 쿼터 칸이 있는지 몰랐다 —
        # 쿼터 칸 이름(Initial amount·Balance 등) 둘레를 붙이고, 없으면 없다고 적는다(칸 이름이 바뀐 것인지 숫자 꼴이 바뀐 것인지 가리려고)
        t = plain((raw or "").replace("\ufeff", ""))
        m = re.search(r"Initial amount|\bBalance\b|Order number|Validity period", t, re.I)
        near = (f"; 쿼터 칸 둘레: {t[max(0, m.start() - 20):m.start() + 120].strip()}" if m
                else "; 쿼터 칸 이름(Initial amount·Balance) 없음" + no_fields(raw, body)) if t else ""
        return None, "형식 불일치" + (f"(받은 화면: {hint})" if hint else "(빈 응답)") + near

    for o in orders:
        d, err = detail(o, start)
        if err:
            out.append({"order": o, "status": "failed", "error": err, "periodStart": start.isoformat()})
            continue
        d["daysToExhaust"] = (dt.date.fromisoformat(d["exhaustedOn"]) - start).days if d.get("exhaustedOn") else None
        # the previous quarter is final once it ends, so it is fetched once and kept in history
        last = (history.get(o) or {}).get(last_start.isoformat())
        if last is None and d["scope"] != "공동":
            ld, lerr = detail(o, last_start)
            if ld:
                last = {k: ld.get(k) for k in ("initialT", "balanceT", "usedPct", "exhaustedOn")}
                last["daysToExhaust"] = (dt.date.fromisoformat(ld["exhaustedOn"]) - last_start).days if ld.get("exhaustedOn") else None
                history.setdefault(o, {})[last_start.isoformat()] = last
        p = prev.get(o) or {}
        same = p.get("periodStart") == start.isoformat()
        d.update(order=o, status="ok", periodStart=d.get("periodStart") or start.isoformat(), lastQuarter=last,
                 url=f"{TARIC}/quota_tariff_details.jsp?Lang=en&StartDate={start.isoformat()}&Code={o}",
                 prevUsedPct=p.get("usedPct") if same else None)
        d["tags"] = quota_tags(d)
        # 직전 저장분에 없더라도(직전 실행 조회 실패) 이력에 이번 분기 소진일이 있으면 새 소진이 아니다
        seen_exhausted = p.get("exhaustedOn") if same else (seen_before.get(o) or {}).get("exhaustedOn")
        d["newlyExhausted"] = had_state and bool(d.get("exhaustedOn")) and not seen_exhausted
        # 12-19: 범위·품목도 남긴다 — 상세가 모두 안 읽히는 날 이력에서 직전 값을 되살릴 때 줄에 '품목 미분류 · 범위 미확인'만 보이지 않게
        history.setdefault(o, {})[start.isoformat()] = {k: d.get(k) for k in ("initialT", "balanceT", "usedPct", "exhaustedOn", "daysToExhaust", "scope", "product")}
        out.append(d)
    keep = {start.isoformat(), last_start.isoformat(), previous_quarter(last_start).isoformat()}
    history = {o: {q: v for q, v in h.items() if q in keep} for o, h in history.items()}
    return out, errors, {"periodStart": start.isoformat(), "listPages": pages, "listed": len(orders)}, history


# ---------- US Federal Register ----------

OMNIBUS = re.compile(r"Initiation of Antidumping and Countervailing Duty Administrative Reviews|Initiation of Five-Year \(Sunset\) Reviews|"
                     r"Notice of Receipt of Complaint|Notice of Institution of Investigation", re.I)
BODY_BUDGET = 40
STALE_BUDGET = 8   # 12-08: 세율 규칙(RATE_RULES)을 올린 뒤 저장된 고시 다시 읽기 — 실행당 이만큼만(관보 부담·자동 접속 확인 화면)


def stage_of(title):
    for name, rx in STAGE:
        if re.search(rx, title, re.I):
            return name
    return "기타"


def is_337(title):
    """Section 337 (ITC IP) notices: 'Certain X; Notice of …' or complaint receipt. AD/CVD notices also start with
    'Certain … From <country>: … Review; 2023', so anything naming a country of origin or AD/CVD is not 337."""
    if re.search(r"Section 337|Receipt of Complaint", title, re.I):
        return True
    if re.search(r"\bFrom\b|Antidumping|Countervailing|Anti-Dumping|Five-Year|Sunset", title, re.I):
        return False
    return bool(re.match(r"Certain .*;", title))


# 12-24 운영: 독일산 단조 유체 끝 블록 법원 판결 고시(2026-26339, 제목에 한국 없음)가 '본문에 현대제철'로 B·단독 데스크에 올랐다.
# 본문의 현대제철은 앞선 판례 인용뿐이었다 — "Federal Circuit) in Hyundai Steel and" · "… v. United States, 19 F.4th 1346, 1352
# (Fed. Cir. 2021) (Hyundai Steel))." 다른 나라산 고시에서 이름이 판례 인용 줄에만 나오면 출입처가 나온 것으로 세지 않는다.
CITATION_LINE = re.compile(r"\bv\.\s+United States\b|\bF\.\s?(?:2d|3d|4th)\b|\bF\.\s?Supp\.|\bFed\.\s?Cir\.|Federal Circuit|"
                           r"Court of Appeals|\bSlip Op\.|Court of International Trade|Ct\.\s?Int'?l Trade", re.I)
NAMED_RULES = 2   # 다른 나라산 고시의 저장된 이름은 이 규칙 전 것이면 본문을 한 번 다시 읽는다


def citation_only(lines, rx):
    """이름이 나온 줄이 모두 판례 인용인가 — 인용 줄(사건명 v. United States·판례집·법원 이름)과, 인용이 있을 때 그 짧은 이름을
    다시 부르는 줄('In Hyundai Steel, the court …')."""
    cited = any(re.search(r"\bv\.\s+United States\b|\bF\.\s?(?:2d|3d|4th)\b|\bFed\.\s?Cir\.", ln, re.I) for ln in lines)
    short = re.compile(r"(?:\b[Ii]n|\b[Ss]ee|\bcf\.|\bunder|\bciting|\bquoting)\s+(?:" + rx + r")(?!\s+(?:Co\b|Corp|Ltd))", re.I)
    return bool(lines) and all(CITATION_LINE.search(ln) or (cited and short.search(ln)) for ln in lines)


def named_companies(text, third=False):
    """Beat companies named in a notice body, with up to two short lines each (rate tables, respondent lists).
    third=True(제목에 한국 없는 다른 나라산 고시): 판례 인용 줄에만 나온 이름은 뺀다."""
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in re.split(r"[\r\n]+", text)]
    out = []
    for name, rx in BEAT_NAMES:
        full = [ln for ln in lines if re.search(rx, ln, re.I)]
        if third and citation_only(full, rx):
            continue
        hits = [ln[:220] for ln in full]
        if hits:
            out.append({"company": name, "lines": hits[:2], "mentions": len(hits)})
    return out


# Decision memo topics are public in the FR notice itself ('List of Topics Discussed in the … Decision Memorandum' appendix);
# the memo PDFs moved behind a script-rendered ACCESS page (탐침 10-28: 옛 PDF 주소 404). 운영 근거: 10-09 열연 상계관세 최종
# 판정 부록 'Comment 8: Whether the Constructing and Operation of Workplace Nursery Program is Countervailable' → 10-23
# 경쟁지 [단독] '애들 보육비가 철강 보조금?…포스코·현대제철 직장어린이집까지 겨눈 美'.
TOPICS_HEAD = re.compile(r"List of Topics Discussed in the (?:Preliminary |Final )?(?:Issues and )?Decision Memorandum", re.I)
TOPIC_START = re.compile(r"^(?:[IVX]{1,5}\.|[A-Z]\.|\d{1,2}\.|Comment \d+[A-Za-z]?:)\s")
BOILER = re.compile(r"^(?:[IVX]{1,5}\.)\s+(?:Summary|Background|Scope|Period of|Recommendation|Subsidies Valuation|Analysis of Programs|"
                    r"Discussion of the|Currency Conversion|Discussion of the Methodology|Affiliation|Methodology|Use of Facts|"
                    r"Non-Selected|Rate for|Diversification|Changes Since|Margin|Attribution of Subsidies|Final Determination|Preliminary)", re.I)
# Programs and arguments that come up in most Korean steel CVD reviews; a topic with none of these words is shown as unusual.
COMMON = re.compile(r"electricity|K-?ETS|emission|KEXIM|Export-Import|KDB|Korea Development Bank|IBK|KORES|KEPCO|benchmark|interest rate|"
                    r"tax|RSTA|Restriction of Special|loan|cross-own|attribut|LTAR|MTAR|adequate remuneration|uncreditworth|equityworth|"
                    r"debt|grant|R&D|research|port|harbor|land|industrial complex|guarantee|insurance|K-?SURE|currency|exchange rate|"
                    r"sales denominator|de minimis|specificity|financial contribution|facts available|AFA|verification|respondent|"
                    r"rate|scope|ministerial|clerical|sampl|duty absorption|cash deposit|liquidat|"
                    # 반덤핑 결정문의 일상 계산 쟁점(11-08): 11-05 강관 최종의 'Comment 1: Whether Commerce Inadvertently Excluded U.S. Sales
                    # from Hyundai Steel/HSP's Margin Calculation'이 '흔치 않은 항목'으로 A에 올랐다 — 판매·원가·마진 계산 다툼은 늘 나온다.
                    # 특별시장상황(PMS)·탄소배출권(KAU)·직장어린이집처럼 계산이 아닌 쟁점만 남긴다.
                    r"U\.S\. sales|home market|comparison market|differential pricing|Cohen|cost of production|\bCOP\b|constructed value|"
                    r"\bCEP\b|offset|major input|freight|packing|drawback|inventory|level of trade|zeroing|arm'?s[- ]length|downstream|"
                    r"programming|margin calculation|calculation|adjustment|expense|revenue|by-?product|reconcil|"
                    # 11-09 운영: 강관 최종 세율을 다시 읽자 'Comment 3: Whether Commerce Used the Incorrect U.S. and Production Quantity Variables'가
                    # 흔치 않은 항목으로 올라왔다 — 변수·수량·무게·자료 보고 다툼도 계산 쟁점이다
                    r"variable|quantit|weight|database|reported|reporting|conversion|control number|product characteristic|\bCONNUM", re.I)


# 12-07: 사전 공개본은 목차가 '번호만 줄줄이(I. II. … VIII.) → 제목만 줄줄이'로 풀려 온다 — 번호 하나하나가 항목이 되어
# 유정용 강관 예비(2026-24848) A 줄에 '결정문 목차에 흔치 않은 항목: "I." 외 5'가 붙었다. 같은 수면 짝짓고, 아니면 번호만 있는 줄을 버린다.
COMPANY_ITEM = re.compile(r"^\d{1,3}\.\s+(?P<name>[A-Z][\w&.,'()/ -]{1,60}?\b(?:Co\.?,?\s*(?:Ltd|Limited)|Corporation|Corp|Inc|LLC|Limited|S\.A|GmbH|Sdn\.?\s*Bhd|JSC|PLC)\b\.?)\d{0,2}(?:\s|$)")


def company_item(t):
    """부록 업체 목록 줄('1. AJU Besteel Co., Ltd.')인가 — 쟁점 제목('Loans from … Insurance Corporation')은 이름 안에 of·to·from·and 같은 낱말이 있다."""
    m = COMPANY_ITEM.match(t or "")
    return bool(m) and not re.search(r"\b(?:of|to|for|from|and|the|in|by|with|at|on)\b", m.group("name"))
BARE_MARK = re.compile(r"^(?:[IVX]{1,5}\.|[A-Z]\.|\d{1,2}\.|Comment \d+[A-Za-z]?:)$")


def _pair_bare_marks(lines):
    out, i = [], 0
    while i < len(lines):
        j = i
        while j < len(lines) and BARE_MARK.match(lines[j]):
            j += 1
        if j - i >= 2:
            k, texts = j, []
            while k < len(lines) and not BARE_MARK.match(lines[k]) and not TOPIC_START.match(lines[k] + " ") and not re.match(r"Appendix\s+[IVX]+\b", lines[k]):
                texts.append(lines[k])
                k += 1
            if len(texts) == j - i:
                out += [f"{a} {b}" for a, b in zip(lines[i:j], texts)]
                i = k
            else:
                i = j   # 수가 안 맞으면 번호 줄만 버린다(어림해 짝짓지 않음)
            continue
        out.append(lines[i])
        i += 1
    return out


def memo_topics(text):
    """Substantive topics (programs, comments) of the decision-memo appendix, wrapped lines joined. None when there is no appendix."""
    m = TOPICS_HEAD.search(text or "")
    if not m:
        return None
    # 12-08: 사전 공개본은 'Appendix II' 앞에 빈칸이 붙어 와 목차 끝을 못 찾고 부록 II(비선정 업체 목록)까지 목차로 읽었다
    # (12-08 둘째: 쪽 넘김 문자(\f)가 붙은 '\fAppendix II'도 — \s는 \f를 포함한다)
    seg = re.split(r"\[FR Doc\.|BILLING CODE|\n\s*Appendix\s+(?:I{1,3}|IV|VI{0,3})\b", text[m.end(): m.end() + 8000])[0]
    items, cur = [], ""
    for ln in _pair_bare_marks([y for y in (re.sub(r"\s+", " ", x).strip() for x in seg.splitlines()) if y]):
        if not ln:
            continue
        if TOPIC_START.match(ln + " "):
            if cur:
                items.append(cur)
            cur = ln
        else:
            cur = f"{cur} {ln}".strip()
    if cur:
        items.append(cur)
    return [t[:300] for t in items if not BOILER.match(t)][:40]


def topic_flags(topics):
    """(beat-named topics, unusual topics) — word tests on the appendix text only."""
    # 12-08: 저장된 목차에 다음 부록(비선정 업체 목록 등)이 섞였으면 'Appendix II…'가 든 항목부터 버린다(본문 다시 안 읽음)
    cut = next((i for i, t in enumerate(topics) if re.search(r"\bAppendix\s+[IVX]+\b", t)), None)
    topics = topics[:cut] if cut is not None else topics
    # 12-08 둘째: 부록 업체 목록 줄('1. AJU Besteel Co., Ltd.' · '3. Hyundai Steel Pipe Co., Ltd.21 …')은 목차 항목이 아니다 — 저장된 목차에도 바로 적용
    topics = [t for t in topics if not company_item(t)]
    named = [t for t in topics if any(re.search(rx, t, re.I) for _, rx in BEAT_NAMES)]
    # 번호만 있는 항목('I.')은 목차 꼴이 깨진 것 — 흔치 않은 항목으로 세지 않는다(저장된 목차에도 바로 적용)
    unusual = [t for t in topics if re.match(r"(?:Comment \d|\d{1,2}\.|[A-Z]\.)", t) and not BARE_MARK.match(t.strip()) and not COMMON.search(t)]
    return named[:6], unusual[:6]


# ---------- Duty rates in AD/CVD results (rate table rows: "KG Dongbu Steel Co., Ltd.......... 23.40") ----------
# 11-01 경쟁지 단독 역추적: 레이더가 먼저 잡은 단독 2건이 모두 미국 관보였는데(37~80시간 앞) 레이더 줄에는 회사 이름만 있었다.
# 10-08 도금강판 반덤핑 예비 KG스틸(KG Dongbu) 23.40%·동국씨엠 19.43%(직전 최종 2026-05-14 모두 0.00%) → 10-30 경쟁지
# 「[단독] 美 도금강판 관세 70%대 위협…동국씨엠·KG스틸」. 세율과 같은 사건 직전 판정 세율을 함께 남긴다.
# 12-19: 세율 뒤에 '(de minimis)'(미소 마진)가 붙은 줄 — 유정용 강관 상계관세 예비(12-14 관보)의 'SeAH Steel Corporation *…… 0.25 (de minimis).'를
# 못 읽어 화면이 '세율 표 못 읽음'이었다
DE_MINIMIS = r"(?:\(\s*de\s+minimis\s*\)[^A-Za-z]*)?"
RATE_ROW = re.compile(r"^(?P<name>[A-Za-z0-9(].*?)\s*\.{3,}\s*(?P<val>\d{1,3}(?:\.\d+)?)\b(?P<rest>[^A-Za-z]*" + DE_MINIMIS + r")$", re.I)
# 점선 없이 빈칸만으로 세율을 붙인 줄(11-05 강관 반덤핑 최종: 'Husteel Co., Ltd........ 0.00' 다음 줄이
# 'Hyundai Steel Company; Hyundai Steel Pipe Co.,                      4.20' — 경쟁지 [단독] '현대제철 강관 4.20% 확정' 그 숫자를 못 읽었다).
# 표 안(구분선·표 줄 바로 다음)에서만 받는다 — 본문 문장의 숫자와 섞이지 않게.
RATE_ROW_GAP = re.compile(r"^(?P<name>[A-Za-z(](?:(?!\.{3}).)*?[A-Za-z.,)])\s{6,}(?P<val>\d{1,3}\.\d{2})\s*(?P<rest>[^A-Za-z]*" + DE_MINIMIS + r")$", re.I)
FOOTNOTE = re.compile(r"\\\s*\d+\s*\\")
SEPARATOR = re.compile(r"^-{20,}$")
OTHERS = re.compile(r"Not Selected|Non-Selected|Non-Examined|All[- ]Others|Review-Specific", re.I)
RATE_STAGE = re.compile(r"Final Results|Final Determination|Amended Final", re.I)
RATE_TITLE = re.compile(r"Preliminary Results|Final Results|Preliminary Determination|Final Determination|Amended Final", re.I)
# 일몰 재심(조사 당시 마진을 다시 적는다)·우회·범위 판정은 직전 연례 재심 세율과 견주지 않는다
NOT_RATE_CASE = re.compile(r"Sunset|Five-Year|Circumvention|Scope Ruling|Changed Circumstances", re.I)
INVESTIGATION = re.compile(r"Less-Than-Fair-Value|Less Than Fair Value|Countervailing Duty Investigation|Antidumping Duty Investigation|"
                           r"Affirmative (?:Preliminary|Final) Determination", re.I)


def duty_kind(title):
    ad, cvd = bool(re.search(r"Antidumping|Anti-Dumping", title or "", re.I)), bool(re.search(r"Countervailing", title or "", re.I))
    return "반덤핑" if ad and not cvd else "상계관세" if cvd and not ad else "관세"


def rate_rows(text):
    """[(이름, 세율)] — 관보 원문(raw text) 표의 점선 줄. 두 줄로 나뉜 이름은 앞줄과 붙인다."""
    lines = [ln.rstrip() for ln in re.split(r"\r?\n", text or "")]
    out, prev_kind = [], "other"   # prev_kind: row | sep | text
    pending = None
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if SEPARATOR.match(s):
            prev_kind, pending = "sep", None
            continue
        if re.match(r"^\[\[Page \d+\]\]$", s):
            continue   # 쪽 표시는 표 중간에도 끼어든다
        m = RATE_ROW.match(s) or (RATE_ROW_GAP.match(ln.strip()) if prev_kind in ("row", "sep") else None)
        if m:
            name = FOOTNOTE.sub(" ", m.group("name")).strip(" .;:*")
            if pending:
                name = f"{pending} {name}"
            out.append((re.sub(r"\s+", " ", name), float(m.group("val"))))
            prev_kind, pending = "row", None
            continue
        # 표 안에서 다음 줄로 넘어간 이름 앞부분(앞줄이 표 줄·구분선일 때만)
        pending = s if prev_kind in ("row", "sep") and len(s) < 80 and not re.search(r"percent|margin|rate|\(|\)", s, re.I) else None
        prev_kind = "text"
    return out


# 12-07: 사전 공개본(public-inspection raw_text)은 표가 세로로 풀려 온다 — '회사' 머리, 회사 이름들, '세율' 머리(두 줄일 수 있음), 숫자들.
# 운영: 유정용 강관 2024-2025 연례 재심 예비(2026-24848, 12-07 22:45 공개) 'Producer/Exporter / ILJIN … / SeAH Steel Corporation /
# Review-Specific Rate … / Weighted-Average Dumping / Margin (percent) / 1.22 / 0.00 / 1.22'를 못 읽어 A 줄이 '세율 표 못 읽음'이었다
# (세아제강 0.00% — 직전 최종 9.80%). 게재본(GPO 글자)은 점선 줄이라 rate_rows가 읽는다. 이름 수와 숫자 수가 맞을 때만 짝짓는다(어림하지 않음).
COL_NAME_HDR = re.compile(r"^(?:Producers?|Exporters?|Manufacturers?|Compan(?:y|ies)|Respondents?)"
                          r"(?:\s*(?:/|and/or|or|and|,)\s*(?:Producers?|Exporters?|Manufacturers?))*\s*:?$", re.I)
COL_VAL_HDR = re.compile(r"\b(?:margins?|subsid(?:y|ies)|rates?|percent|ad valorem|weighted|average|dumping|deposit)\b", re.I)
# 이름 줄이 끝나고 세율 머리가 시작하는 줄('Weighted-Average Dumping' / 'Margin (percent)' / 'Subsidy Rate (percent ad valorem)')
COL_HDR_START = re.compile(r"^(?:(?:Estimated\s+)?Weighted[- ]?Average|Dumping\b|Margins?\b|(?:Net |Total |Countervailable )?Subsid(?:y|ies)\b|"
                           r"Cash Deposit|Ad Valorem|Rates?\b)|\(percent|percent\)|ad valorem", re.I)
COL_NUM = re.compile(r"^\*?\s*(\d{1,3}(?:\.\d+)?)\s*(?:\*+|\((?:de minimis|percent)\))?$", re.I)
COL_TAIL = re.compile(r"^(?:Ltd|Limited|Inc|Co\b|Co\.|Corp|Corporation|LLC|S\.A|GmbH|Sdn|Bhd|Pvt|JSC|[a-z(])")


def _col_names(block):
    """세로 표의 이름 줄 — 두 줄로 나뉜 이름을 잇는다(앞줄이 , ; and & 로 끝나거나 다음 줄이 Ltd·Co.·소문자로 시작)."""
    out = []
    for t in block:
        if out and (re.search(r"(?:,|;|&|\band)$", out[-1]) or COL_TAIL.match(t)):
            out[-1] = f"{out[-1]} {t}"
        else:
            out.append(t)
    return out


def column_rows(text):
    """[(이름, 세율)] — 세로로 풀린 표(사전 공개본). 꼴 ①: 회사 머리 → 이름들 → 세율 머리 → 숫자들(같은 수).
    꼴 ②: 회사 머리·세율 머리 다음 이름과 숫자가 번갈아. 둘 다 아니면 []."""
    lines = [ln.strip() for ln in re.split(r"\r?\n", text or "")]
    lines = [t for t in lines if t and not re.match(r"^\[\[Page \d+\]\]$", t)]
    out = []
    for i, s in enumerate(lines):
        if not COL_NAME_HDR.match(s):
            continue
        rest = lines[i + 1:i + 120]
        # 꼴 ②: 머리 둘 다 먼저(세율 머리 1~3줄) → 이름·숫자 번갈아
        k, hdr = 0, []
        while k < len(rest) and k < 3 and COL_VAL_HDR.search(rest[k]) and not COL_NUM.match(rest[k]) and len(rest[k]) < 60:
            hdr.append(rest[k])
            k += 1
        if hdr and re.search(r"percent|ad valorem", " ".join(hdr), re.I):
            pairs, k0 = [], k
            while k + 1 < len(rest) and not COL_NUM.match(rest[k]) and COL_NUM.match(rest[k + 1]) and len(rest[k]) < 150:
                pairs.append((rest[k], float(COL_NUM.match(rest[k + 1]).group(1))))
                k += 2
            if not pairs:
                # 꼴 ③: 머리 둘 다 먼저 → 이름들 → 숫자들
                k, names, vals = k0, [], []
                while k < len(rest) and not COL_NUM.match(rest[k]) and len(rest[k]) <= 150 and len(names) < 40:
                    names.append(rest[k])
                    k += 1
                while k < len(rest) and COL_NUM.match(rest[k]):
                    vals.append(float(COL_NUM.match(rest[k]).group(1)))
                    k += 1
                if names and len(names) != len(vals):
                    names = _col_names(names)
                pairs = list(zip(names, vals)) if names and len(names) == len(vals) else []
            out += pairs
            continue
        # 꼴 ①: 이름들 → 세율 머리 → 숫자들
        names, k = [], 0
        while k < len(rest) and not COL_NUM.match(rest[k]) and not (COL_HDR_START.search(rest[k]) and not OTHERS.search(rest[k])):
            if len(rest[k]) > 150 or len(names) >= 40:
                names = []
                break
            names.append(rest[k])
            k += 1
        hdr = []
        while k < len(rest) and not COL_NUM.match(rest[k]) and COL_VAL_HDR.search(rest[k]) and len(rest[k]) < 60 and len(hdr) < 3:
            hdr.append(rest[k])
            k += 1
        vals = []
        while k < len(rest) and COL_NUM.match(rest[k]):
            vals.append(float(COL_NUM.match(rest[k]).group(1)))
            k += 1
        if not names or not hdr or not re.search(r"percent|ad valorem", " ".join(hdr), re.I):
            continue
        if len(names) != len(vals):
            names = _col_names(names)
        if names and len(names) == len(vals):
            out += list(zip(names, vals))
    # 이름 끝에 붙은 각주 번호('Ltd.21')를 뗀다
    return [(re.sub(r"\s+", " ", re.sub(r"(?<=[.)A-Za-z])\d{1,2}$", "", n)).strip(" .;:*"), v) for n, v in out]


def nonselected_beat(text):
    """비선정 업체 세율을 받는 출입처 — 제목에 'Not Selected·Non-Selected·Non-Examined'가 든 부록의 목록.
    11-01 운영: 10-08 반덤핑 예비 부록 II 제목이 'Review-Specific Rate Applicable to Companies Not Selected for / Individual Review'
    (현대제철·포스코·세아제강), 부록 III 'Companies With No Reviewable Entries'(동국제강 등, 재심 취소)는 세율을 받지 않는다."""
    for seg in re.split(r"\n\s*Appendix\s+[IVX]+\b\s*[-—:.]?\s*", "\n" + (text or ""))[1:]:
        seg = re.split(r"\[FR Doc\.|BILLING CODE", seg)[0]
        title = " ".join(ln.strip() for ln in seg.strip().splitlines()[:2] if not re.match(r"\s*\d+\.\s", ln))
        if re.search(r"Not Selected|Non-Selected|Non-Examined", title, re.I) and not re.search(r"No Reviewable|Rescind", title, re.I):
            return [name for name, rx in BEAT_NAMES if re.search(rx, seg, re.I)]
    return []


def nonselected_items(text):
    """비선정 부록의 번호 붙은 업체 줄('3. Hyundai Steel Pipe Co., Ltd.21') — 각주 줄은 뺀다."""
    for seg in re.split(r"\n\s*Appendix\s+[IVX]+\b\s*[-—:.]?\s*", "\n" + (text or ""))[1:]:
        seg = re.split(r"\[FR Doc\.|BILLING CODE", seg)[0]
        title = " ".join(ln.strip() for ln in seg.strip().splitlines()[:2] if not re.match(r"\s*\d+\.\s", ln))
        if re.search(r"Not Selected|Non-Selected|Non-Examined", title, re.I) and not re.search(r"No Reviewable|Rescind", title, re.I):
            return [ln.strip() for ln in seg.splitlines() if re.match(r"\s*\d+\.\s", ln)]
    return []


# 12-19: 비선정 부록에 출입처 본사는 없고 자회사만 있는 경우 — 유정용 강관 반덤핑 연례재심 예비(12-08 관보)의 부록 II는
# '3. Hyundai Steel Pipe Co., Ltd.'(각주: 현대제철 승계 법인)뿐인데 화면이 '현대제철 1.22%(비선정 업체 세율)'로 적었다.
# 세율 표 줄(affiliate_of, 12-18)과 같이 '현대제철 자회사 현대스틸파이프'로 적는다. 본사 줄도 있으면(2023-2024 최종 부록) 그대로.
def nonselected_affiliate(company, items):
    hits = [ln for ln in items if any(re.search(rx, ln, re.I) for c, rx in BEAT_NAMES if c == company)]
    subs = [affiliate_of(company, ln) for ln in hits]
    return subs[0] if hits and all(subs) and len({x["affiliate"] for x in subs}) == 1 else {}


# 12-08: 같은 고시에 나온 출입처 아닌 한국 업체 — 보도 대조가 그 업체 중심 기사도 같은 판정의 보도로 잡게 한다.
# 운영: 유정용 강관 예비(12-08)의 개별 조사 대상은 일진제강·세아제강인데, 뉴스필드 「…일진제강…미국선 '1.22% 덤핑' 예비판정」을
# '세아제강 관세' 질의가 못 찾아 '미보도 후보'로 남았다. 이름은 보도 대조에만 쓴다(출입처로 세지 않는다).
PEER_NAMES = [("일진제강", r"\bILJIN Steel"), ("넥스틸", r"\bNEXTEEL\b"), ("휴스틸", r"\bHusteel\b"), ("동아스틸", r"\bDong-?A Steel"),
              ("아주베스틸", r"\bAJU Besteel"), ("금강공업", r"\bKumkang Kind"), ("하이스틸", r"\bHi-?Steel\b"), ("현대알비", r"\bHyundai RB\b"),
              ("현대스틸파이프", r"\bHyundai Steel Pipe"), ("세아창원특수강", r"\bSeAH Changwon"), ("고려제강", r"\bKiswire\b"),
              ("포스코인터내셔널", r"\bPOSCO International")]


def peers(text):
    """본문에 나온 출입처 아닌 한국 업체의 기사 이름(보도 대조용) — 본문에 처음 나온 순서."""
    hits = []
    for ko, rx in PEER_NAMES:
        m = re.search(rx, text or "", re.I)
        if m:
            hits.append((m.start(), ko))
    return [ko for _, ko in sorted(hits)][:6]


ALIAS = re.compile(r"([A-Z][A-Za-z0-9&.,'/\- ]{2,90}?)\s*\((?:``)?([A-Z][A-Za-z0-9&\- ]{1,30}?)(?:'')?\)")


def aliases(text):
    """본문이 정한 줄임말 → 출입처('SeAH Steel Corporation (SeAH)' → SeAH: 세아제강). 그 고시 안에서만 쓴다."""
    out = {}
    for full, short in ALIAS.findall(re.sub(r"\s+", " ", text or "")):
        if any(re.search(rx, short, re.I) for _, rx in BEAT_NAMES):
            continue   # 줄임말이 이미 출입처 이름이면 그대로 맞는다
        # 괄호 바로 앞 회사 이름만(뒤에 'Co., Ltd.' 같은 꼬리만 남을 때) — 'Hyundai Steel and Dongbu Incheon (Dongbu Incheon)'은 아님
        best = None
        for name, rx in BEAT_NAMES:
            for m in re.finditer(rx, full, re.I):
                tail = full[m.end():]
                if len(tail) <= 40 and not re.search(r"\b(?:and|or|with|to)\b|[;:]", tail, re.I) and (best is None or m.end() > best[1]):
                    best = (name, m.end())
        if best and short.strip() not in out:
            out[short.strip()] = best[0]
    return out


# 12-18: 세율 표 줄이 출입처 본사가 아니라 자회사 이름뿐인 경우 — 美 용접 라인파이프 반덤핑 연례재심 최종(12-17 관보)의 줄은
# 'Hyundai Steel Pipe Co., Ltd. 2.35'(현대스틸파이프, 현대제철 강관 자회사)인데 'Hyundai Steel' 규칙에 걸려 레이더가 '현대제철 2.35%'로 적었다.
# 출입처 묶음(보도 대조·등급)은 그대로 두고, 세율 줄에 자회사 이름을 붙여 '현대제철 자회사 현대스틸파이프 2.35%'로 보이게 한다.
# 'Hyundai Steel Company; Hyundai Steel Pipe Co.'(한 줄에 둘 다, 묶음 세율)는 본사 줄이라 붙이지 않는다.
SUBSIDIARY_ROWS = [("현대제철", r"Hyundai Steel Pipe", "현대스틸파이프")]


def affiliate_of(company, name):
    """세율 표 줄 이름이 출입처 자회사만 가리키면 {'affiliate': 자회사 한글 이름}, 아니면 {}."""
    for parent, rx, ko in SUBSIDIARY_ROWS:
        if company != parent or not re.search(rx, name, re.I):
            continue
        rest = re.sub(rx, " ", name, flags=re.I)
        if not any(re.search(prx, rest, re.I) for c, prx in BEAT_NAMES if c == parent):
            return {"affiliate": ko}
    return {}


def rate_table(text, title):
    """{'kind', 'rates': {출입처: {'rate', 'name', 'via'}}, 'othersRate', 'rows'} 또는 None(세율 표 없음)."""
    rows = rate_rows(text) or column_rows(text)
    if not rows:
        return None
    rates, others, short = {}, None, aliases(text)
    for name, val in rows:
        if OTHERS.search(name):
            others = val if others is None else others
            continue
        hits = [company for company, rx in BEAT_NAMES if re.search(rx, name, re.I)] or ([short[name]] if name in short else [])
        for company in hits:
            if company not in rates:
                rates[company] = {"rate": val, "name": name[:120], "via": "표", **affiliate_of(company, name)}
    if others is not None:
        items = nonselected_items(text)
        for company in nonselected_beat(text):
            rates.setdefault(company, {"rate": others, "name": "비선정 업체", "via": "비선정", **nonselected_affiliate(company, items)})
    pe = peers(text)
    return {"kind": duty_kind(title), "rates": rates, "othersRate": others, "rows": len(rows), "v": RATE_RULES, **({"peers": pe} if pe else {})}


# 정정 고시(11-15): 본문에 세율 표도 회사 목록도 없이 "correct … for: (1) NEXTEEL Co., Ltd. to 29.18 percent; and (2) the non-examined
# companies to 19.49 percent" 한 문장뿐이다. 고쳐진 세율이 어느 출입처에 닿는지는 정정 대상 판정(같은 사건 직전 최종)의 세율 표로만 안다.
# 운영: 유정용 강관 2023-2024 최종(9-24) 정정(게재 11-16) — 비선정 업체 19.87%→19.49%, 그 목록에 현대제철. 이름이 없어 C(접힘)로 떨어져 있었다.
CORRECTION = re.compile(r"\bCorrection\b", re.I)
FIX_ITEM = re.compile(r"\(\d+\)\s*(?:the\s+)?(.+?)\s+to\s+(\d+(?:\.\d+)?)\s+percent", re.I)
FIX_ONE = re.compile(r"\bfor:?\s+(?:the\s+)?(.+?)\s+to\s+(\d+(?:\.\d+)?)\s+percent", re.I)


def correction_rates(lines):
    """정정 고시의 '… to N percent' 대목 → ([(이름, 세율)], 원문 대목). 없으면 ([], '')."""
    text = re.sub(r"\s+", " ", " ".join(lines) if isinstance(lines, (list, tuple)) else str(lines))
    m = re.search(r"\bcorrect (?:the|a|an)\b.{0,700}?(?=Notification to|Dated:|$)", text, re.I)
    if not m:
        return [], ""
    span = m.group(0).strip()
    fixes = [(n.strip(" ,;"), float(v)) for n, v in FIX_ITEM.findall(span)] or [(n.strip(" ,;"), float(v)) for n, v in FIX_ONE.findall(span)]
    return [(n[:120], v) for n, v in fixes if 2 <= len(n) <= 160], span[:400]


def corrected_table(base, fixes, title):
    """정정 대상 판정(base: prior_rates의 final)의 세율에 정정을 입힌 표 → (rateTable, named, 이름 출처). 바뀐 출입처만 named에 든다."""
    old = base.get("rates") or {}
    rates = {c: {"rate": v, "name": "정정 대상 판정 그대로", "via": "직전"} for c, v in old.items()}
    others, changed = base.get("othersRate"), []
    for name, val in fixes:
        if OTHERS.search(name):
            for c, v in old.items():
                if base.get("othersRate") is not None and v == base["othersRate"]:
                    rates[c] = {"rate": val, "name": "비선정 업체", "via": "비선정"}
                    changed.append(c)
            others = val
            continue
        for company, rx in BEAT_NAMES:
            if re.search(rx, name, re.I):
                rates[company] = {"rate": val, "name": name[:120], "via": "정정"}
                changed.append(company)
    table = {"kind": duty_kind(title), "rates": rates, "othersRate": others, "rows": len(fixes), "v": RATE_RULES, "correction": True}
    where = f"정정 대상 판정({base.get('date')})의 세율 표"
    named = [{"company": c, "mentions": 0, "lines": [where]} for c in dict.fromkeys(changed)]
    return table, named, where


PRIOR_BUDGET = 6   # 직전 판정 원문 읽기(실행당)
RATE_RULES = 8     # 세율 읽는 규칙을 바꾸면 올린다 — 저장된 세율·직전 판정을 다시 읽는다(v2: 비선정 부록 제목·본문 줄임말, v3: 점선 없는 줄, v4: 사전 공개본 세로 표, v5: 직전 최종에 정정 입힘, v6: 자회사 줄 표시, v7: 비선정 부록의 자회사, v8: 세율 뒤 '(de minimis)')


def review_period(title):
    """제목 끝의 재심 기간('…; 2023-2024' · '…; 2023') — 정정 고시와 정정 대상 판정을 맞출 때."""
    m = re.findall(r"\b(20\d{2}(?:[-–]20\d{2})?)\b", title or "")
    return m[-1].replace("–", "-") if m else None


PRIOR_LATER = "실행당 읽기 한도 — 다음 실행에 이어 읽음"


def prior_rates(row, dockets, *, get, sleep, budget):
    """같은 사건(docket) 직전 판정의 세율: 최근 최종 판정 하나(그 사이 예비 판정이 있으면 그것도). (prior, 읽은 수, 오류).
    12-08: 읽기 한도에 걸려 끝까지 못 본 채 못 찾았으면 '못 찾음'으로 남기지 않고 (None, …, PRIOR_LATER) — 다음 실행에 다시 본다."""
    used, stopped = 0, False
    for docket in dockets[:2]:
        params = [("conditions[docket_id]", docket), ("order", "newest"), ("per_page", "12")]
        for f in ("title", "publication_date", "html_url", "document_number", "raw_text_url"):
            params.append(("fields[]", f))
        try:
            r = get(FR_API, params=params, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=40)
            if r.status_code != 200:
                return None, used, f"사건 목록 HTTP {r.status_code}"
            docs = r.json().get("results") or []
        except Exception as e:  # noqa: BLE001
            return None, used, f"사건 목록 {type(e).__name__}"
        out = {"docket": docket}
        # 12-07: 최종 판정보다 나중에 난 정정 고시('… to N percent', 같은 재심 기간)는 찾은 최종 세율에 입힌다 — 유정용 강관 2023-2024 최종(09-24)
        # 비선정 19.87%는 11-16 정정으로 19.49%인데 직전 비교에 19.87%가 남았다
        fixes, fixed_at, fix_period = [], None, None
        for d in docs:
            if f"fr:{d.get('document_number')}" == row["id"] or str(d.get("publication_date") or "") >= str(row.get("date") or "9"):
                continue
            title = d.get("title") or ""
            if not RATE_TITLE.search(title) or NOT_RATE_CASE.search(title) or not d.get("raw_text_url"):
                continue
            final = bool(RATE_STAGE.search(title))
            if (final and "final" in out) or (not final and ("prelim" in out or "final" in out)):
                continue
            if used >= budget:
                stopped = True
                break
            used += 1
            body, err = get_text(d["raw_text_url"], get=get, headers={"User-Agent": UA, "Accept": "text/plain,text/html"})
            sleep(0.5)
            if err in ("HTTP 429", FR_BLOCK_ERR):
                return None, used, f"직전 판정 원문 {'HTTP 429' if err == 'HTTP 429' else err}"
            table = rate_table(text_lines(body), title) if body is not None else None
            if table is None:
                if body is not None and final and CORRECTION.search(title) and "final" not in out:
                    fx, _ = correction_rates(text_lines(body))
                    if fx and not fixes:
                        fixes, fixed_at, fix_period = fx, d.get("publication_date"), review_period(title)
                continue
            rates_, others_ = {k: v["rate"] for k, v in table["rates"].items()}, table["othersRate"]
            corrected = None
            if final and fixes and not CORRECTION.search(title) and fix_period and fix_period == review_period(title):
                fixed, _, _ = corrected_table({"rates": rates_, "othersRate": others_, "date": d.get("publication_date")}, fixes, title)
                rates_, others_, corrected = {k: v["rate"] for k, v in fixed["rates"].items()}, fixed["othersRate"], fixed_at
            out["final" if final else "prelim"] = {"id": f"fr:{d.get('document_number')}", "date": d.get("publication_date"), "title": title[:200],
                                                    "url": d.get("html_url"), "rates": rates_, "othersRate": others_,
                                                    **({"corrected": corrected} if corrected else {})}
            if final:
                break
        if "final" in out or "prelim" in out:
            return out, used, None
        if stopped:
            return None, used, PRIOR_LATER
    return {"docket": dockets[0] if dockets else None, "none": True, "complete": True}, used, None


DEMIN_JUMP = 2.0   # 12-19: 미소마진(0.5% 미만)과 이 세율 이상 사이를 오가면 '크게 바뀜'(관세가 사라짐·새로 붙음)


def prior_wait_note(frs):
    """12-19: 세율 표는 있는데 이번 실행에 직전 판정을 못 찾아본 고시 — 이유별 수와 문서 번호(앞 5개)."""
    wait = [x for x in frs if x.get("priorWait")]
    if not wait:
        return ""
    why = {}
    for x in wait:
        why.setdefault(x["priorWait"], []).append(str(x.get("id") or "").replace("fr:", ""))
    return " · 직전 판정 대기 " + " · ".join(f"{k} {len(v)}({', '.join(v[:5])}{' 외' if len(v) > 5 else ''})" for k, v in why.items())


def rate_change(row):
    """출입처 세율이 직전 최종(없으면 직전 예비) 판정보다 크게 바뀐 회사: [(회사, 지금, 직전)]. 5%p 이상 차이, 또는 0.5% 미만↔2% 이상.
    12-19: 0.5% 미만(행정재심 미소마진 — 현금 예치 없음)↔5% 이상만 보던 것을 2% 이상으로 낮췄다. 용접 송유관 최종(12-16, 세아제강
    4.55%→0.00%)이 B로 남았는데 0.6시간 뒤 다른 매체가 '[단독] 美, 한국산 송유관 반덤핑 관세 0%→…'를 냈다 — 관세가 사라지거나 새로 붙는 것이 기사다."""
    table, prior = row.get("rateTable") or {}, row.get("prior") or {}
    if not table.get("rates") or NOT_RATE_CASE.search(row.get("title") or ""):
        return []
    base = prior.get("final") or prior.get("prelim")
    if not base:
        # 새 조사(덤핑·보조금 조사 예비·최종)에서 처음 매겨진 출입처 세율 5% 이상
        if INVESTIGATION.search(row.get("title") or "") and prior.get("none"):
            return [(c, v["rate"], None) for c, v in table["rates"].items() if v["rate"] >= 5]
        return []
    out = []
    for company, v in table["rates"].items():
        before = base["rates"].get(company)
        if before is None and v.get("via") == "비선정":
            before = base.get("othersRate")
        if before is None:
            continue
        now_r = v["rate"]
        if abs(now_r - before) >= 5 or (before < 0.5 and now_r >= DEMIN_JUMP) or (now_r < 0.5 and before >= DEMIN_JUMP):
            out.append((company, now_r, before))
    return out


# ---------- ITC injury votes ('…; Determinations') ----------
# 판정 고시 본문 첫 문단('the Commission determines … that …')에서 한국산에 대한 결과를 읽는다. 일몰 재심 '유지 안 함'(철폐)·
# 조사 '피해 없음'(종결)·조사 최종 '피해 있음'(관세 부과)이 기사다. ITC 고시에는 회사 이름이 거의 없어 예전에는 C로 묻혔다
# (09-29 'Oil Country Tubular Goods From India, South Korea, …; Determinations' — 한국산 유정용 강관 반덤핑 유지).
ITC_TITLE = re.compile(r";\s*Determinations?\b|Determinations?$", re.I)
KOREA = re.compile(r"\b(?:South\s+)?Korea\b|Republic of Korea", re.I)
NEG = re.compile(r"would not be likely|not materially injured|is not threatened|no reasonable indication|not threatened with material injury", re.I)
POS = re.compile(r"would be likely to lead|is materially injured|threatened with material injury|reasonable indication that an industry", re.I)


def itc_outcome(text, title=""):
    """{'phase': 일몰 재심|예비|최종, 'korea': 긍정|부정|섞임|None, 'quote': 첫 판정 문장, 'dissent': 한국 관련 반대표 각주}.
    None when the notice has no 'determines' paragraph."""
    flat = re.sub(r"\s+", " ", text or "")
    # 12-12: 사전 공개본 본문은 둥근 따옴표(“Commission”)라 이 문단을 못 찾았다 — 「Forged Steel Fittings from India and South Korea;
    # Determinations」가 판정 없이 넘어가 '한국산 상계관세 명령 철폐'(A·즉시 알림)로 잘못 나갔다. 관보 문서의 ``…''·곧은 따옴표도 같이
    m = re.search(r"(?:Commission|Commission''|Commission[”\"])\)?\s*(?:\((?:``|“|\")Commission(?:''|”|\")\))?\s*determines?,?\s.*?(?=\\\d+\\\s*-{5,}|-{20,}|Background\b|$)", flat)
    if not m:
        return None
    body = re.sub(r"\\\d+\\", " ", m.group(0))
    bracket = re.search(r"\((Preliminary|Final|(?:First|Second|Third|Fourth|Fifth) Review|Review)\)", flat[:1500], re.I)
    phase = ("일몰 재심" if (bracket and "review" in bracket.group(1).lower()) or re.search(r"revocation of", body, re.I)
             else "예비" if (bracket and bracket.group(1).lower() == "preliminary") or re.search(r"reasonable indication", body, re.I)
             else "최종")
    verdicts = set()
    for clause in re.split(r";|\.\s+(?=[A-Z])", body):
        if not KOREA.search(clause):
            continue
        if NEG.search(clause):
            verdicts.add("부정")
        elif POS.search(clause):
            verdicts.add("긍정")
    korea = None if not verdicts else verdicts.pop() if len(verdicts) == 1 else "섞임"
    dissent = [d.strip()[:200] for d in re.findall(r"Commissioner[^.]{0,120}voted in the (?:negative|affirmative)[^.]{0,200}\.", flat)
               if KOREA.search(d)]
    return {"phase": phase, "korea": korea, "quote": body.strip()[:400], "dissent": dissent[:2]}


# 관보 사전 공개본(public inspection, 11-15): 게재 전 영업일 08:45(미 동부 — 한국 22:45, 여름 21:45)에 공개된다. 문서 API도 다음 호 문서를
# 게재 전에 주지만(탐침 247) 평일에 얼마나 일찍인지는 모른다 — 사전 공개본 목록은 공개 시각이 정해져 있다. 같은 문서 번호라 게재되면 같은 줄로 이어진다.
# 탐침 245·246: current.json 한 번에 그날 전부(약 100건), 칸은 toc_doc(줄인 제목 — '…; Correction'처럼 판정 단계가 빠진다)·raw_text_url·filed_at.
# 진짜 제목과 사건 번호는 본문 머리('[A-580-870]' 다음 줄부터 'AGENCY:' 전까지)에 있다.
PI_API = "https://www.federalregister.gov/api/v1/public-inspection-documents/current.json"
PI_AGENCIES = {"international-trade-administration", "international-trade-commission"}
CASE_NO = re.compile(r"\b[AC]-\d{3}-\d{3}\b")


# 12-12: ITC 판정 사전 공개본은 제목 뒤에 AGENCY 줄이 없어 본문 첫 문단('On the basis of the record …')까지 제목이 됐고, 그 안의
# 'revocation of the countervailing duty order'가 상무부 일몰 끝 공고처럼 읽혔다. 저장된 제목도 같은 자리에서 자른다
ITC_BODY = re.compile(r"On the basis of (?:the )?(?:record|information)", re.I)


def pi_title_trim(title):
    t = str(title or "")
    m = ITC_BODY.search(t)
    return t[:m.start()].strip() if m and m.start() >= 12 else t


def pi_head(lines):
    """사전 공개본 본문 머리 → (제목, [사건 번호]). 꼴이 다르면 (None, [])."""
    rows = [str(l).strip() for l in (lines.split("\n") if isinstance(lines, str) else lines) if str(l).strip()][:40]
    for i, line in enumerate(rows):
        if re.fullmatch(r"\[[^\]]{3,200}\]", line):
            title = []
            for nxt in rows[i + 1:i + 9]:
                if re.match(r"(?:AGENCY|ACTION|SUMMARY)\s*:", nxt) or ITC_BODY.match(nxt):
                    break
                title.append(nxt)
                if ITC_TITLE.search(nxt):
                    break   # ITC 판정 고시는 AGENCY 줄 없이 제목 다음 줄부터 본문('On the basis of the record …')
            text = re.sub(r"\s+", " ", " ".join(title)).strip()
            return (text[:400] if len(text) >= 12 else None), CASE_NO.findall(line)
    return None, []


# 12-06: 12-03(목) 23:00 실행(미 동부 09:00)이 사전 공개본을 0건으로 봤다 — 그날 08:45 정규 제출된 「Certain Hot-Rolled Steel Flat
# Products from the Republic of Korea」 예비 판정(2026-24664, 현대제철 2.95%·포스코 1.95%)은 이튿날 06:47 실행에야 잡혔고, 토요경제는
# 12-03 23:27 「[단독] 현대제철·포스코, 美 열연강판 덤핑마진율 상승」을 썼다. 목록의 가장 늦은 제출 시각이 그날(평일) 08:45 정규 제출보다
# 앞이면 아직 지난 호 목록이다 — 3분 뒤 다시(최대 세 번). 연방 공휴일엔 정규 제출이 없어 세 번 묻고 그대로 간다(오류로 적지 않는다).
PI_RETRIES = 3
PI_RETRY_SECONDS = 180


def pi_regular_due(now):
    """지금이 미 동부 평일 08:45(정규 사전 공개) 뒤면 그 시각, 아니면 None."""
    from zoneinfo import ZoneInfo
    et = now.astimezone(ZoneInfo("America/New_York"))
    due = et.replace(hour=8, minute=45, second=0, microsecond=0)
    return due if et.weekday() < 5 and et >= due else None


def pi_newest(res):
    times = []
    for x in res:
        try:
            t = dt.datetime.fromisoformat(str(x.get("filed_at") or ""))
        except ValueError:
            continue
        if t.tzinfo:
            times.append(t)
    return max(times) if times else None


def pi_documents(get, have, now=None, sleep=None, others=None):
    """사전 공개본 가운데 무역 기관 문서이고 줄인 제목에 Korea가 든 것(문서 API에 아직 없는 번호만) → (문서 API와 같은 꼴의 줄, 오류).
    others(목록)를 주면 줄인 제목에 Korea가 없는 상무부(ITA) 문서도 같은 꼴로 담는다(다른 나라산 사건 — 본문의 출입처 해외 법인, 12-07)."""
    due = pi_regular_due(now) if now and sleep else None
    for attempt in range(PI_RETRIES + 1):
        try:
            r = get(PI_API, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=40)
            if r.status_code != 200:
                return [], f"사전 공개본 HTTP {r.status_code}"
            res = r.json().get("results") or []
        except Exception as e:  # noqa: BLE001
            return [], f"사전 공개본 {type(e).__name__}"
        newest = pi_newest(res)
        if not due or (newest and newest >= due) or attempt == PI_RETRIES:
            break
        print(f"사전 공개본 목록이 아직 지난 호(가장 늦은 제출 {newest.isoformat() if newest else '없음'}) — "
              f"{PI_RETRY_SECONDS // 60}분 뒤 다시({attempt + 1}/{PI_RETRIES})")
        sleep(PI_RETRY_SECONDS)
    out = []
    for x in res:
        no = x.get("document_number")
        slugs = {a.get("slug") for a in x.get("agencies") or [] if isinstance(a, dict)}
        toc = x.get("toc_doc") or x.get("title") or ""
        if not no or no in have or not (slugs & PI_AGENCIES) or not x.get("raw_text_url"):
            continue
        if not re.search(r"korea", toc, re.I):
            # 다른 나라산 사건 후보: 상무부 문서만(ITC 337 특허 문서·연례 재심 개시 묶음 고시는 뺀다)
            if others is not None and "international-trade-administration" in slugs and not OMNIBUS.search(toc) and not is_337(toc):
                others.append({"title": toc, "publication_date": x.get("publication_date"), "html_url": x.get("html_url"), "document_number": no,
                               "agencies": x.get("agencies") or [], "raw_text_url": x["raw_text_url"], "docket_ids": x.get("docket_numbers") or [],
                               "pi": True, "filed_at": x.get("filed_at")})
            continue
        out.append({"title": toc, "publication_date": x.get("publication_date"), "html_url": x.get("html_url"), "document_number": no,
                    "agencies": x.get("agencies") or [], "raw_text_url": x["raw_text_url"], "docket_ids": x.get("docket_numbers") or [],
                    "pi": True, "filed_at": x.get("filed_at")})
    return out, None


# 12-07 다른 나라산 사건에 출입처 해외 법인이 수출자로 나온 상무부·ITC 고시: 관보 질의가 'Korea' 낱말 하나라 본문에 한국이 없는 고시
# (예: 말레이시아산 태양광 셀 행정재심의 한화큐셀 말레이시아, 베트남산 승용차 타이어의 금호타이어 베트남, 베트남·멕시코산 철강의 포스코 현지 법인)를
# 못 봤다 — EU 관보 감시는 2026/2547(포스코 베트남)처럼 본문 이름으로 잡는데 미국만 비어 있었다. 출입처 영문 이름(관보 검색 구문: 큰따옴표 구절을
# | 로 잇는다)으로 한 번 더 묻고, 첫 질의에 없던 문서 가운데 제목에 한국이 없고 omnibus도 아닌 것은 본문에 출입처 이름이 나올 때만 남긴다
# (이름이 없으면 문서 번호만 기억해 다시 읽지 않는다). 세율 표·결정문 목차도 같은 방식으로 읽는다. 처음 본 문서가 게재 14일보다 오래됐으면
# 기준선(AGENTS.md — 질의를 넓혀 처음 읽은 것). 둘째 질의 실패는 목록 실패가 아니다(첫 질의로 다 봤다).
THIRD_NAMES = ("POSCO", "Hyundai Steel", "SeAH Steel", "Dongkuk", "Kumho Tire", "Hankook Tire", "Nexen Tire", "Hanwha Q CELLS", "Hanwha Qcells",
               "LS Cable", "Taihan", "LS Electric", "HD Hyundai Electric", "Hyundai Power Transformers", "Doosan Enerbility", "LG Chem",
               "Lotte Chemical", "Kumho Petrochemical", "SK Innovation", "S-Oil", "Hyundai Oilbank", "GS Caltex", "Hyundai Mobis")
THIRD_TERM = " | ".join(f'"{n}"' for n in THIRD_NAMES)
THIRD_LATE_DAYS = 14
THIRD_CHECKED_MAX = 400
# 12-07: 다른 나라산 사건도 관보 사전 공개본(게재 전 영업일 08:45 미 동부)에서 — 12-03 열연 예비 판정은 사전 공개 뒤 2시간 반 만에 경쟁지 단독이 났다.
# 줄인 제목에 Korea가 없는 상무부 사전 공개본은 본문에 출입처 영문 이름이 있을 때만 남긴다(실행마다 THIRD_PI_BUDGET건, 이름 없던 번호는 기억해 다시 안 읽음)
THIRD_PI_BUDGET = 6


def federal_register(now, previous=None, *, get=None, sleep=time.sleep, third_query=False):
    """ITA·ITC notices from the last FR_DAYS that name Korea in the title, plus omnibus notices (review initiations,
    337 complaints) — bodies are scanned once for beat company names and the result is cached by document number.
    12-07: 출입처 영문 이름으로 한 번 더 물어 다른 나라산 사건에 출입처 해외 법인이 나온 고시도(thirdCountry)."""
    since = (now - dt.timedelta(days=FR_DAYS)).strftime("%Y-%m-%d")
    params = [("conditions[term]", "Korea"), ("conditions[publication_date][gte]", since),
              ("conditions[agencies][]", "international-trade-administration"),
              ("conditions[agencies][]", "international-trade-commission"),
              ("order", "newest"), ("per_page", "100")]
    for f in ("title", "publication_date", "html_url", "document_number", "type", "agencies", "raw_text_url", "docket_ids"):
        params.append(("fields[]", f))
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(FR_API, params=params, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=40)
        if r.status_code != 200:
            return [], f"HTTP {r.status_code}", 0
        data = r.json()
    except Exception as e:
        return [], type(e).__name__, 0
    prev = {x["id"]: x for x in (previous or {}).get("federalRegister", []) if isinstance(x, dict) and x.get("id")}
    rows, budget, prior_budget, throttled = [], BODY_BUDGET, PRIOR_BUDGET, False
    FR_STATE["blocked"] = False
    stale_left = STALE_BUDGET
    block_seen = []   # 12-07: 호출 제한 대신 확인 화면(FR_BLOCK_ERR)으로 멈췄는지 — 공지 문구용
    listed = list(data.get("results") or [])
    pi_others = [] if third_query else None
    early, pi_err = pi_documents(get, {x.get("document_number") for x in listed}, now=now, sleep=sleep, others=pi_others)
    # 둘째 질의: 출입처 영문 이름(다른 나라산 사건의 출입처 해외 법인)
    third_checked = [str(d) for d in (previous or {}).get("frThirdChecked") or [] if d]
    third, third_err, third_info = [], None, {"returned": 0, "candidates": 0, "kept": 0, "noName": 0}
    have = {x.get("document_number") for x in listed + early}
    if third_query:   # 끈 호출(시험·직접 호출)은 지난 기억만 잇는다
        try:
            p2 = [(k, THIRD_TERM if k == "conditions[term]" else v) for k, v in params]
            r2 = get(FR_API, params=p2, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=40)
            if r2.status_code != 200:
                third_err = f"출입처 이름 질의 HTTP {r2.status_code}"
            else:
                got = list(r2.json().get("results") or [])
                third_info["returned"] = len(got)
                for y in got:
                    no = y.get("document_number")
                    t2 = y.get("title") or ""
                    if not no or no in have or re.search(r"korea", t2, re.I) or OMNIBUS.search(t2):
                        continue
                    if f"fr:{no}" not in prev and no in third_checked:
                        continue   # 앞서 본문을 읽었는데 출입처 이름이 없던 문서
                    third.append({**y, "third": True})
                third_info["candidates"] = len(third)
        except Exception as e:  # noqa: BLE001
            third_err = f"출입처 이름 질의 {type(e).__name__}"
        # 사전 공개본의 다른 나라산 후보(게재 전) — 이름 질의(게재본)에 이미 있거나, 앞서 읽어 이름이 없던 번호는 뺀다
        seen3 = {y.get("document_number") for y in third}
        pi3 = [y for y in pi_others or [] if y["document_number"] not in have and y["document_number"] not in seen3
               and (f"fr:{y['document_number']}" in prev or y["document_number"] not in third_checked)][:THIRD_PI_BUDGET]
        third += [{**y, "third": True} for y in pi3]
        third_info["pi"] = len(pi3)
    late_from = (now - dt.timedelta(days=THIRD_LATE_DAYS)).strftime("%Y-%m-%d")
    # 12-08: 사전 공개본(게재 전 — 기사 시간)부터 본다. 게재 문서부터 돌면 실행당 본문·직전 판정 한도를 옛 문서 다시 읽기가 먼저 써서
    # 유정용 강관 예비(2026-24848)가 두 실행 내리 직전 최종(9.80%) 비교를 못 받았다
    for x in early + listed + third:
        title = x.get("title") or ""
        pre = None   # 사전 공개본: 제목을 알려고 먼저 읽은 본문(아래에서 다시 받지 않는다)
        if x.get("pi"):
            kept = prev.get(f"fr:{x.get('document_number')}") or {}
            if kept.get("pi") and kept.get("title"):
                title, x = pi_title_trim(unmojibake(kept["title"])), {**x, "docket_ids": kept.get("dockets") or x.get("docket_ids")}
            elif budget > 0 and not throttled:
                budget -= 1
                pre, perr = get_text(x["raw_text_url"], get=get, headers={"User-Agent": UA, "Accept": "text/plain,text/html"})
                sleep(0.5)
                throttled = throttled or perr == "HTTP 429"   # 확인 화면은 연방관보 주소만 멈춘다(get_text) — 게재 문서는 govinfo로 계속
                block_seen += [1] if perr == FR_BLOCK_ERR else []
                if pre is None:
                    continue   # 이번에는 못 읽었다 — 다음 실행에 다시(줄을 만들지 않는다)
                head, cases = pi_head(text_lines(pre))
                title = head or title
                if cases and not x.get("docket_ids"):
                    x = {**x, "docket_ids": cases}
            else:
                continue
        in_title = bool(re.search(r"korea", title, re.I))
        is_third = bool(x.get("third")) and not in_title and not OMNIBUS.search(title)
        if not in_title and not OMNIBUS.search(title) and not is_third:
            continue  # Korea only in the body of another country's case
        did = f"fr:{x.get('document_number')}"
        agency = ", ".join(a.get("name", "") for a in x.get("agencies") or [] if isinstance(a, dict))
        row = {"id": did, "date": x.get("publication_date"), "title": title, "agency": agency, "url": x.get("html_url"),
               "stage": stage_of(title), "koreaInTitle": in_title, "omnibus": not in_title and not is_third,
               "section337": is_337(title),
               "beatProduct": bool(BEAT_PRODUCTS.search(title))}
        if is_third:
            row["thirdCountry"] = True
            old3 = prev.get(did) or {}
            if old3.get("baseline") or (not old3 and prev and str(row["date"] or "") < late_from):
                row["baseline"] = True   # 질의를 넓혀 처음 읽은, 게재 14일보다 오래된 문서(AGENTS.md)
        if x.get("pi"):
            row["pi"], row["filedAt"] = True, x.get("filed_at")
        dockets = [d.strip() for v in x.get("docket_ids") or [] for d in str(v).split(",") if d.strip()]
        if dockets:
            row["dockets"] = dockets
        old = prev.get(did) or {}
        if old.get("pi") and not x.get("pi"):
            old = {}   # 사전 공개본으로 읽어 둔 줄이 게재됐다 — 게재본 글자로 다시 읽는다(표 꼴이 다르다). 처음 본 때는 run()이 이어 준다
        for k in ("named", "namedRule", "memoTopics", "memoNamed", "memoUnusual", "rateTable", "prior", "itcOutcome", "correction", "namedVia", "schedule"):
            if k in old:
                row[k] = old[k]
        if row.get("memoTopics"):
            row["memoNamed"], row["memoUnusual"] = topic_flags(row["memoTopics"])   # 규칙을 바꾸면 저장된 목차에도 다시 적용(본문 다시 안 읽음)
        # 예전 규칙으로 읽은 세율은 다시 읽되, 다시 읽기에 실패하면 예전 값을 그대로 둔다
        # (11-01 14:00 운영: 규칙을 올린 뒤 본문 읽기가 HTTP 429로 막혀 13:55에 읽은 세율이 모두 빠졌다)
        stale_rates = (row.get("rateTable") or {}).get("v") != RATE_RULES and "rateTable" in row
        results = (in_title or is_third) and bool(RATE_TITLE.search(title))
        itc_vote = in_title and bool(ITC_TITLE.search(title)) and "International Trade Commission" in agency
        wants_memo = (in_title or is_third) and bool(re.search(r"Results|Determination", title)) and "memoTopics" not in row
        # 세율 규칙 전에 읽은 고시도 한 번 다시 읽는다 — 12-08: 규칙을 올리면 저장된 고시를 한꺼번에 다시 읽어(실행당 본문 40건) 관보가 자동 접속
        # 확인 화면을 띄웠다. 다시 읽기는 실행당 STALE_BUDGET건까지(새 고시는 그대로 BODY_BUDGET)
        stale_now = stale_rates and stale_left > 0
        wants_rates = results and ("rateTable" not in row or stale_now)
        # 정정 고시 규칙(11-15) 전에 읽어 둔 정정 고시도 한 번 다시 읽는다
        wants_fix = results and bool(CORRECTION.search(title)) and "correction" not in row and not (row.get("rateTable") or {}).get("rates")
        # 12-07: 다른 나라산 사건(출입처 해외 법인)의 판정 시한도 일정에 — 말레이시아 태양광 행정재심 최종 시한 등
        wants_sched = (in_title or is_third) and (row.get("schedule") or {}).get("v") != SCHED_RULES   # 11-20 일정 규칙 전에 읽은 고시도 한 번 다시 읽는다
        wants_named = is_third and bool(row.get("named")) and row.get("namedRule") != NAMED_RULES
        if ("named" not in row or wants_memo or wants_rates or wants_fix or wants_sched or wants_named) and x.get("raw_text_url") and (pre is not None or (budget > 0 and not throttled)):
            if pre is not None:
                body, err = pre, None
            else:
                budget -= 1
                body, err = get_text(x["raw_text_url"], get=get, headers={"User-Agent": UA, "Accept": "text/plain,text/html"})
                sleep(0.5)
            if err == "HTTP 429":
                throttled = True   # 관보가 호출을 막으면 이번 실행은 본문·직전 판정 읽기를 멈춘다(다음 실행에 이어 읽음)
            block_seen += [1] if err == FR_BLOCK_ERR else []   # 확인 화면: 연방관보 주소만 멈춤(get_text), govinfo 읽기는 계속
            if stale_now and "rateTable" in row:
                stale_left -= 1
            if body is not None:
                if stale_now:
                    row.pop("prior", None)
                lines = text_lines(body)
                if (in_title or is_third) and row.get("date"):
                    row["schedule"] = {"v": SCHED_RULES, "items": schedule_items(lines, str(row["date"])[:10], title, agency)}
                row["named"] = named_companies(lines, third=is_third)
                if is_third:
                    row["namedRule"] = NAMED_RULES
                topics = memo_topics(lines)
                if topics is not None:
                    row["memoTopics"] = topics
                    row["memoNamed"], row["memoUnusual"] = topic_flags(topics)
                elif wants_memo:
                    row["memoTopics"] = []
                if results:
                    row["rateTable"] = rate_table(lines, title) or {"kind": duty_kind(title), "rates": {}, "othersRate": None, "rows": 0, "v": RATE_RULES}
                if itc_vote:
                    row["itcOutcome"] = itc_outcome(lines, title) or {"phase": None, "korea": None, "quote": "", "dissent": []}
                if results and CORRECTION.search(title) and not row["rateTable"].get("rates"):
                    fixes, quote = correction_rates(lines)
                    row["correction"] = {"fixes": [[n, v] for n, v in fixes], "quote": quote} if fixes else {}
            else:
                row["bodyError"] = err
        # 정정 고시: 정정 대상 판정(같은 사건 직전 최종)의 세율 표에 정정을 입혀 어느 출입처 세율이 바뀌었는지 본다
        fix = row.get("correction") or {}
        if fix.get("fixes") and not (row.get("rateTable") or {}).get("correction") and dockets and prior_budget > 0 and not throttled:
            prior, used, perr = prior_rates(row, dockets, get=get, sleep=sleep, budget=prior_budget)
            prior_budget -= max(used, 1)
            throttled = throttled or "429" in str(perr)
            block_seen += [1] if FR_BLOCK_ERR in str(perr) else []
            base = (prior or {}).get("final")
            if base:
                row["prior"] = prior
                row["rateTable"], named, row["namedVia"] = corrected_table(base, [(n, v) for n, v in fix["fixes"]], title)
                if named:
                    row["named"] = named
                row.pop("priorError", None)
            else:
                row["priorError"] = perr or "정정 대상 판정을 찾지 못함"   # 다음 실행에 다시 본다
        table = row.get("rateTable") or {}
        # 12-08: 읽기 한도에 걸려 '못 찾음'으로 남은 예전 줄(complete 표시 없음)은 한 번 다시 본다
        retry_none = (row.get("prior") or {}).get("none") and not (row.get("prior") or {}).get("complete")
        if (table.get("rates") or table.get("othersRate") is not None) and ("prior" not in row or retry_none) and dockets and prior_budget > 0 and not throttled:
            prior, used, perr = prior_rates(row, dockets, get=get, sleep=sleep, budget=prior_budget)
            prior_budget -= max(used, 1)
            if prior is not None:
                row["prior"] = prior
                row.pop("priorError", None)
            else:
                row["priorError"] = perr   # 다음 실행에 다시 본다
                throttled = throttled or "429" in str(perr)
                block_seen += [1] if FR_BLOCK_ERR in str(perr) else []
        elif (table.get("rates") or table.get("othersRate") is not None) and ("prior" not in row or retry_none):
            # 12-19: 직전 판정을 이번에 못 찾아본 이유를 남긴다 — 베트남산 타이어 상계관세 최종(12-16, 금호타이어 3.55%)이
            # 나흘째 '직전 판정 아직 안 읽음'인데 로그에는 못 찾음·조회 실패 모두 0이라 왜 안 읽는지 알 수 없었다
            row["priorWait"] = "사건 번호 없음" if not dockets else "호출 제한" if throttled else "실행당 한도"
        if itc_vote and "itcOutcome" not in row and x.get("raw_text_url") and budget > 0 and not throttled:
            budget -= 1
            body, err = get_text(x["raw_text_url"], get=get, headers={"User-Agent": UA, "Accept": "text/plain,text/html"})
            sleep(0.5)
            throttled = throttled or err == "HTTP 429"
            block_seen += [1] if err == FR_BLOCK_ERR else []
            if body is not None:
                row["itcOutcome"] = itc_outcome(text_lines(body), title) or {"phase": None, "korea": None, "quote": "", "dissent": []}
        changed = rate_change(row)
        if changed:
            sub = {c: v.get("affiliate") for c, v in (row["rateTable"].get("rates") or {}).items() if v.get("affiliate")}
            row["rateChange"] = [{"company": c, "rate": a, "before": b, **({"affiliate": sub[c]} if c in sub else {})} for c, a, b in changed]
        if row["omnibus"] and "named" in row and not row["named"]:
            continue  # omnibus notice that names no beat company
        if is_third:
            if "named" not in row:
                continue   # 본문을 아직 못 읽음(한도·호출 제한) — 다음 실행에 다시
            if not row["named"]:
                third_info["noName"] += 1
                third_checked.append(x.get("document_number"))
                continue   # 출입처 이름 없음 — 문서 번호만 기억
            third_info["kept"] += 1
        rows.append(row)
    federal_register.pi_error = pi_err   # 사전 공개본만 못 읽은 것은 목록 실패가 아니다 — run()이 '일부'로 적는다
    federal_register.third = {**third_info, **({"error": third_err} if third_err else {}),
                              "checked": list(dict.fromkeys(third_checked))[-THIRD_CHECKED_MAX:]}
    if throttled:
        why = "본문 HTTP 429(관보 호출 제한) — 이번 실행은 본문 읽기 멈춤, 다음 실행에 이어 읽음"
    elif block_seen:
        why = f"본문 {FR_BLOCK_ERR}(자동 접속으로 봄 — 넘지 않음) — 게재 문서 본문은 GPO govinfo 공식판으로 읽음, 사전 공개본 본문은 다음 실행에 이어 읽음"
    else:
        why = None
    return rows, why, BODY_BUDGET - budget


# ---------- 미국 판정 일정(11-20 기자 "다음업데이트 진행해") ----------
# 관보 본문에 적힌 날짜만 쓴다: (1) 명시 날짜('no later than March 3, 2027', 공청회 'beginning at 9:30 a.m. on January 20, 2027'),
# (2) 게재일 기준 상대 날짜('no later than 135 days after the date of publication of this preliminary determination'),
# (3) 행정재심 예비 결과에 최종 시한 문장이 없을 때만 법정 시한 — 19 U.S.C. 1675(a)(3)(A): 예비 결과 게재일부터 120일(연장 최대 180일).
#     탐침 25(11-20): 반덤핑 행정재심 예비 결과(대형 변압기 2026-22343·도금강판 2026-20698)는 최종 시한 문장이 없고, 상계관세(2026-20699)는 '120 days of publication'.
# 게재일보다 앞선 날짜는 버린다(지난 경과 — 'On May 12, 2026, we extended …', 관보 오타 'January 6, 2026'도 같이 걸러진다).
SCHED_RULES = 2   # v2(11-20 운영): 각주 구분선('-----')·각주 번호('\\2\\')가 문장을 이어 붙여 도금강판 상계관세 '120 days' 문장을 놓쳤다
MONTHS_EN = "January|February|March|April|May|June|July|August|September|October|November|December"
EN_DATE = re.compile(rf"\b({MONTHS_EN})\s+(\d{{1,2}}),\s+(20\d\d)\b")
# 서면·출석·APO 같은 절차 기한 문장은 판정 일정이 아니다. '…issues raised in the case briefs, within 120 days …'(최종 시한 문장)는 남겨야 해서
# 브리프는 '브리프가 주어인 기한 문장'만 잡음으로 본다(11-20 상계관세 도금강판 예비 결과)
SCHED_NOISE = re.compile(r"assessment instructions|\b(?:case|rebuttal|prehearing|posthearing) briefs?\b(?:\s+\w+){0,5}\s+(?:may|must|should|shall|are|is|due)\b|"
                         r"deadline for filing|administrative protective order|\bAPO\b|requests? to appear|written testimony|prehearing conference|"
                         r"staff report|notice of appearance|presentation slides|disclose its calculations|liquidat|written questions|cash deposit|summons", re.I)
SCHED_ANCHOR = re.compile(r"no later than|not later than|is now|until|on or before|deadline|beginning at|will (?:make|issue|hold)|intends? to issue|within \d+ days|i\.e\.,", re.I)


def en_date(m):
    try:
        return dt.date(int(m.group(3)), list(MONTHS_EN.split("|")).index(m.group(1)) + 1, int(m.group(2))).isoformat()
    except ValueError:
        return ""


def sched_kind(sent, itc):
    if itc:
        if re.search(r"\bhearing\b", sent, re.I) and re.search(r"will hold|beginning at", sent, re.I):
            return "hearing"
        if re.search(r"\bvote\b", sent, re.I):
            return "vote"
        if re.search(r"Commission(?:'s)? (?:will )?(?:make|issue|transmit)\w* (?:its )?(?:final )?determinations?|determinations? (?:are|is) due", sent, re.I):
            return "itcDet"
        return None
    if re.search(r"final (?:determination|results)", sent, re.I):
        return "final"
    if re.search(r"preliminary (?:determination|results)", sent, re.I):
        return "prelim"
    return None


def schedule_items(text, pub, title, agency):
    """관보 본문 → [{kind, date, how, quote}] (게재일 뒤 날짜만, 같은 종류는 가장 늦게 적힌 문장의 날짜)."""
    t = re.sub(r"-{4,}", " . ", text or "")              # 각주 구분선은 문장 끝으로
    t = re.sub(r"\\\d+\\", " ", t)                       # 각주 번호 \2\
    t = re.sub(r"\[\[Page \d+\]\]", " ", t)
    t = re.sub(r"\s+", " ", t)
    itc = "International Trade Commission" in (agency or "")
    pub_d = dt.date.fromisoformat(pub)
    out = {}
    for sent in re.split(r"(?<=[.;])\s+(?=[A-Z])", t):
        sent = sent.strip(" .")
        if len(sent) > 900 or SCHED_NOISE.search(sent) or not SCHED_ANCHOR.search(sent):
            continue
        kind = sched_kind(sent, itc)
        if not kind:
            continue
        rel = re.search(r"(?:within|no later than|not later than|until not later than)\s+(?:the\s+)?(\d{2,3})(?:th)?\s+days?\s+(?:after|of|from)\s+(?:the\s+date\s+(?:of|on which it published notice of)\s+)?"
                        r"(?:the\s+)?(?:publication\s+of\s+)?(?:this|these|its)\s+(?:notice|preliminary (?:determination|results))", sent, re.I)
        dates = [d for d in (en_date(m) for m in EN_DATE.finditer(sent)) if d and d > pub]
        if dates:
            date, how = dates[-1], "관보 명시"
        elif rel and re.search(r"publication|published", rel.group(0), re.I):
            date, how = (pub_d + dt.timedelta(days=int(rel.group(1)))).isoformat(), f"관보 게재일+{rel.group(1)}일"
        else:
            continue
        out[kind] = {"kind": kind, "date": date, "how": how, "quote": sent[:320] + (" …" if len(sent) > 320 else "")}
    if not itc and "final" not in out and re.search(r"Preliminary Results", title or "") and re.search(r"Administrative Review", title or "", re.I):
        out["final"] = {"kind": "final", "date": (pub_d + dt.timedelta(days=120)).isoformat(), "how": "법정 시한(게재일+120일, 연장 최대 180일)",
                        "quote": "19 U.S.C. 1675(a)(3)(A) — 최종 결과는 예비 결과 게재일부터 120일 안(연장하면 180일까지). 이 고시 본문에서 최종 시한 문장을 못 찾아 법정 시한으로 적음",
                        "statutory": True}
    return list(out.values())


US_PUB_LAG = 10    # 상무부가 시한날 서명한 판정이 관보에 실리기까지 보통 며칠 — 그 사이는 '연장'으로 보지 않는다
SCHED_KO = {"prelim": "상무부 예비 판정·결과 시한", "final": "상무부 최종 판정·결과 시한", "hearing": "ITC 공청회", "vote": "ITC 표결", "itcDet": "ITC 판정 시한"}


def case_key(row):
    # 행정재심은 같은 사건 번호에 해마다 기간이 다르다('…Review; 2024-2025') — 기간까지 붙여 다른 해 판정과 섞지 않는다
    per = re.search(r";\s*(20\d\d(?:\s*[-–]\s*20\d\d)?)\s*(?:;\s*Correction)?\s*$", row.get("title") or "")
    tail = ":" + re.sub(r"\s", "", per.group(1)) if per else ""
    # 12-07: 다른 나라산 사건(말레이시아 A-557-…·베트남 A-552-…)도 사건 번호로 — 품목 이름만 보면 나라가 다른 같은 품목 사건이 섞인다
    ds = sorted(d for d in row.get("dockets") or [] if re.match(r"[AC]-\d{3}-\d{3}|731-TA-\d+|701-TA-\d+", d))
    if ds:
        return ds[0] + tail
    m = re.match(r"(?:Certain\s+)?(.+?)\s+(?:From|from)\b", row.get("title") or "")
    return "t:" + re.sub(r"[^a-z0-9]+", " ", (m.group(1) if m else row.get("title") or "").lower()).strip()[:60] + tail


def us_ahead(rows, previous, today):
    """관보 줄의 일정 → 사건별 다가오는 날짜(관보 45일 창을 벗어나도 남긴다). 같은 사건·종류는 늦게 게재된 고시가 이긴다.
    그 사건의 예비·최종 판정이 게재되면 해당 종류 일정은 끝난 것으로 뺀다."""
    items = {f"{x.get('case')}|{x.get('kind')}": x for x in previous or [] if isinstance(x, dict) and x.get("case")}
    done = {}
    for r in sorted(rows, key=lambda r: str(r.get("date") or "")):
        if not r.get("koreaInTitle") and not r.get("thirdCountry"):
            continue
        ck = case_key(r)
        title = r.get("title") or ""
        # 제목 콜론 뒤가 판정 자체일 때만('…: Extension of Time Limit for the Final Results …'는 판정이 아니다)
        if re.search(r":\s*Preliminary (?:Results|Affirmative|Negative|Determination)", title):
            done[f"{ck}|prelim"] = r.get("date")
        if re.search(r":\s*Final (?:Results|Affirmative|Negative|Determination)", title) and not re.search(r"Correction|Amended", title):
            done[f"{ck}|final"] = r.get("date")
        for it in (r.get("schedule") or {}).get("items") or []:
            key = f"{ck}|{it['kind']}"
            old = items.get(key)
            if old and str(old.get("pub") or "") > str(r.get("date") or ""):
                continue
            items[key] = {**it, "case": ck, "pub": r.get("date"), "title": title[:220], "url": r.get("url"), "doc": r.get("id"),
                          "named": [n.get("company") if isinstance(n, dict) else n for n in r.get("named") or []][:6], "beat": bool(r.get("beatProduct") or r.get("named")),
                          **({"third": True} if r.get("thirdCountry") else {})}
    out = []
    for key, it in items.items():
        if key in done and str(done[key]) >= str(it.get("pub") or ""):
            continue                      # 그 뒤 판정이 게재됨
        # 법정 120일이 지났는데(서명 뒤 관보 게재까지 걸리는 날 US_PUB_LAG 감안) 판정 고시가 없으면 연장으로 본다 — 연장 메모는 관보에 안 나온다(11-20)
        if it.get("statutory") and not it.get("extended") and str(it.get("date") or "") < (today - dt.timedelta(days=US_PUB_LAG)).isoformat() and it.get("pub"):
            it = {**it, "first": it["date"], "extended": True,
                  "date": (dt.date.fromisoformat(str(it["pub"])[:10]) + dt.timedelta(days=180)).isoformat(),
                  "how": f"법정 120일({it['date']}) 지나고 {US_PUB_LAG}일 넘게 판정 고시 없음 → 연장 추정(법정 최대 180일)"}
        lag = US_PUB_LAG if it.get("statutory") else 3
        if str(it.get("date") or "") < (today - dt.timedelta(days=lag)).isoformat():
            continue
        out.append(it)
    return sorted(out, key=lambda x: x["date"])[:80]


# ---------- Foreign listing pages ----------

LINE_PARSER = 2
KOREA_RX = re.compile(r"korea", re.I)
# 목록 표의 일련번호 칸("4 - Ongoing Investigation …"). 위에 새 사건이 끼면 번호만 밀려 같은 줄이 새 줄로 잡혔다
# (인도 DGTR 10-28·10-31: 한국 줄 6개 그대로인데 '새 줄' 2건씩). 번호를 떼고 비교·저장한다.
SERIAL = re.compile(r"^\d{1,3}\s*[-–—.)]\s+")


def serial_free(t):
    return SERIAL.sub("", t, count=1)


# 12-22: 호주 TRN 줄에는 첨부 용량이 붙는다('2026/158 [PDF 1.22 MB] 698 …'). 11-23 운영: 5월 공지 「2026/053 [PDF 169.98 KB] Hollow
# structural sections … 04/05/2026」이 파일만 다시 올라가(_1.pdf) 용량 글자가 바뀌자 '새 줄'로 잡혔다. 새 줄을 가를 때만 용량을 떼고 본다
# (저장 열쇠·항목 id는 그대로 — 바꾸면 지난 줄이 한꺼번에 새 줄이 된다)
FILE_SIZE = re.compile(r"\s*\[\s*(?:pdf|docx?|xlsx?|rtf|zip)\s+[\d.,]+\s*(?:bytes|[KMG]i?B)\s*\]", re.I)


def same_line(t):
    return FILE_SIZE.sub("", serial_free(t)).strip()


def new_lines(lines, old_lines):
    """이번 줄 중 지난 목록에 없던 것. 지난 목록 열쇠도 번호·첨부 용량을 떼고 본다(번호 붙은 열쇠로 저장된 지난 실행과 비교)."""
    seen = {same_line(k) for k in old_lines or {}}
    return [t for t in lines if same_line(t) not in seen]


def keyed(lines):
    out = {}
    for t, href in lines.items():
        out.setdefault(serial_free(t), href)
    return out
BLOCK_END = re.compile(r"(?i)<br\s*/?>|</(?:p|tr|li|div|h\d|dt|dd|td|th|summary|section|article)>")


ROW_CAP = 400


def titled_tables(raw):
    """사건마다 표 하나, 품목 이름은 표 바로 앞 문단인 목록(대만 관무서 近年調查案件 — 11-30 탐침: 표 21개, 품목명이 표 앞 <p>).
    표의 각 줄 앞에 그 품목 이름 칸을 끼워, 한국이 든 줄이 어느 사건인지 줄 글자만으로 알게 한다."""
    out, pos = [], 0
    for m in re.finditer(r"(?is)<table\b.*?</table>", raw):
        before = raw[max(pos, m.start() - 1500):m.start()]
        chunks = [plain(c) for c in BLOCK_END.split(before)]
        title = next((c for c in reversed(chunks) if c), "")
        body = m.group(0)
        if title and len(title) <= 60:
            cell = "<td>" + html.escape(title) + " —</td>"
            body = re.sub(r"(?i)(<tr\b[^>]*>)", lambda t: t.group(1) + cell, body)
        out.append(raw[pos:m.start()] + body)
        pos = m.end()
    return "".join(out) + raw[pos:]


def korea_lines(raw, rx=None, capped=None):
    """Lines that mention Korea — table rows, list items, headings, paragraphs, link texts — with the first link inside.
    rx: the page's own word for Korea (베트남 'Hàn Quốc' 등); default 'korea'.
    capped: a set that collects the keys of table rows longer than ROW_CAP (kept cut to ROW_CAP)."""
    rx = rx or KOREA_RX
    raw = re.sub(r"(?is)<(script|style|noscript|nav|header|footer)[^>]*>.*?</\1>", " ", raw)
    out = {}
    for href, inner in re.findall(r"""(?is)<a[^>]+href=["']([^"']+)["'][^>]*>(.*?)</a>""", raw):
        t = plain(inner)
        if rx.search(t) and 8 <= len(t) <= 300:
            out.setdefault(t, href)
    # rows first so a table row keeps its link; then any other block-level line
    for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", raw):
        t = plain(row)
        if rx.search(t) and len(t) >= 8:
            # 긴 표 줄(품목명 긴 조치 — 말레이시아 MITI 525자·사우디 GAFT 424·524자, 11-30 탐침)은 버리지 않고 앞부분을 열쇠로
            if len(t) > ROW_CAP:
                t = t[:ROW_CAP - 1].rstrip() + "…"
                if capped is not None:
                    capped.add(t)
            m = re.search(r"""href=["']([^"']+)["']""", row)
            out.setdefault(t, m.group(1) if m else None)
    prev_text = ""
    for chunk in BLOCK_END.split(re.sub(r"(?is)<tr[^>]*>.*?</tr>", "\n", raw)):
        t = plain(chunk)
        if not t:
            continue
        if rx.search(t) and 8 <= len(t) <= 400:
            # a bare country list ("China, South Korea and Vietnam") is keyed with the line before it (the case name)
            key = f"{prev_text[:120]} — {t}" if len(t) < 60 and prev_text else t
            if not any(key in k for k in out):  # already kept as a link or table row
                m = re.search(r"""href=["']([^"']+)["']""", chunk)
                out.setdefault(key, m.group(1) if m else None)
        prev_text = t
    return out


# 해외 IP에서 막히는 목록(via=browser): 기자 컴퓨터 예약 작업이 브라우저로 한국 줄의 칸 글자·링크만 올린다(trade-remedy-browser).
# 평일 08:40·16:40 수집 → 이 감시(평일 07:40)는 전날 16:40 것을 읽는다. 30시간(월요일 오전은 금요일 수집까지 78시간)보다 오래되면 미확인.
BROWSER_PARSER = "browser-v1"
BROWSER_FRESH_HOURS = 30
BROWSER_FRESH_MONDAY = 78


def browser_lines(doc, page, now):
    """(lines, None) 또는 (None, 이유). lines: 한국이 든 줄 글자 → 링크(그 사이트 경로, PDF 먼저)."""
    entry = next((x for x in (doc or {}).get("pages") or [] if isinstance(x, dict) and x.get("id") == page["id"]), None)
    if not entry:
        return None, "브라우저 수집 없음(예약 작업 전이거나 컴퓨터·앱이 꺼짐)"
    try:
        age = (now - dt.datetime.fromisoformat(str(entry.get("fetchedAt")))).total_seconds() / 3600
    except (TypeError, ValueError):
        return None, "브라우저 수집 시각 미상"
    # 예약 작업은 평일 오전뿐: 토·일과 월요일 오전에는 금요일 수집까지(11-01 일요일 병합 실행에 '호주 TRN 실패'로 떴다)
    limit = BROWSER_FRESH_MONDAY if now.weekday() >= 5 or (now.weekday() == 0 and now.hour < 12) else BROWSER_FRESH_HOURS
    if age > limit:
        return None, f"브라우저 수집이 {age:.0f}시간 전 — 컴퓨터·앱이 꺼졌을 수 있음"
    if entry.get("error"):
        return None, f"브라우저 수집 실패({str(entry['error'])[:40]})"
    rx = re.compile(page["pattern"], re.I) if page.get("pattern") else KOREA_RX
    lines = {}
    for r in entry.get("rows") or []:
        if not isinstance(r, dict):
            continue
        t = re.sub(r"\s+", " ", " ".join(str(c) for c in r.get("cells") or [])).strip()
        if not rx.search(t) or not 8 <= len(t) <= 400:
            continue
        links = [str(x) for x in r.get("links") or [] if isinstance(x, str) and x.startswith("/")]
        lines.setdefault(serial_free(t), next((x for x in links if x.lower().endswith(".pdf")), links[0] if links else None))
    if not lines:
        return None, "브라우저 수집에 한국 줄 0줄(형식 변경 가능)"
    return dict(list(lines.items())[:200]), None


# 튀르키예 관보(Resmî Gazete, 11-21 기자 "너 추천대로 멈추지말고 계속 업데이트"): 무역부의 반덤핑·상계관세·세이프가드 고시는 관보 '고시(Tebliğ)'로
# 나오고 제목은 'İthalatta Haksız Rekabetin Önlenmesine İlişkin Tebliğ (Tebliğ No: 2026/32)'처럼 나라 이름이 없다 — 본문에 'Kore'가 있는 것만.
# 11-21 탐침: 평일 12일 목록에 무역구제 고시 2건, 그중 1건(2025/4 개정) 본문에 Kore. 관보는 토·일에도 나온다 — 실행마다 오늘 포함 3일 목록.
TR_GAZETTE = "https://www.resmigazete.gov.tr/eskiler/{d:%Y}/{d:%m}/{d:%Y%m%d}.htm"
TR_REMEDY = re.compile(r"Haks[ıi]z\s+Rekabetin\s+[ÖO]nlenmesi|Korunma\s+[ÖO]nlem|S[üu]bvansiyon|Damping", re.I)
TR_KOREA = re.compile(r"Kore\b|Kore\s+Cumhuriyeti", re.I)
TR_PARSER = "tr-gazette-v1"


def tr_text(get, url, timeout=40):
    """관보 쪽 글자(인코딩: utf-8, 안 되면 windows-1254)."""
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(url, headers=HEADERS, timeout=timeout)
    except Exception as e:  # noqa: BLE001
        return None, type(e).__name__
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    raw = getattr(r, "content", None)
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        return r.text, None
    for enc in ("utf-8", "windows-1254"):
        try:
            return raw.decode(enc), None
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), None


def turkey_gazette(old, now, *, get=None, sleep=time.sleep, days=3):
    """오늘 포함 days일 관보 목록 → 무역구제 고시 중 본문에 Kore가 든 것 {줄: 원문 주소}. 이미 연 고시는 다시 안 연다(docs)."""
    seen = list(old.get("docs") or [])
    lines = dict(old.get("lines") or {}) if old.get("parser") == TR_PARSER else {}
    errors, listed, opened = [], 0, 0
    day = now.date()
    for i in range(days):
        d = day - dt.timedelta(days=i)
        url = TR_GAZETTE.format(d=d)
        if i:
            sleep(1.2)
        raw, err = tr_text(get, url)
        if err:
            if err != "HTTP 404":   # 404 = 그날 관보가 아직 없음(새벽에 올라온다) — 실패로 세지 않는다. 사흘 다 못 읽으면 실패
                errors.append(f"{d:%m-%d} 목록 {err}")
            continue
        listed += 1
        for href, inner in re.findall(r"""(?is)<a[^>]+href=["']([^"']+)["'][^>]*>(.*?)</a>""", raw):
            title = re.sub(r"^[–—\-\s]+", "", plain(inner))
            if not TR_REMEDY.search(title):
                continue
            u = urljoin(url, href)
            if u in seen:
                continue
            sleep(1.2)
            body, e2 = tr_text(get, u)
            if e2:
                errors.append(f"{d:%m-%d} 고시 {e2}")
                continue
            seen.append(u)
            opened += 1
            text = plain(body)
            m = TR_KOREA.search(text)
            if not m:
                continue
            a, b = max(0, m.start() - 160), min(len(text), m.end() + 200)
            lines[f"{d:%Y-%m-%d} 튀르키예 관보 「{title[:120]}」 — …{text[a:b]}…"] = u
    return dict(list(lines.items())[-200:]), errors, seen[-400:], listed, opened


# 캐나다 관보 2부(Canada Gazette Part II, 11-30 기자 '새 원천은 언제든지 환영'): 철강 품목관세(surtax)·쿼터(TRQ) 명령은 관세위원회 판정이 아니라
# 내각 명령(Order)으로 관보 2부에 나온다 — 'Order Amending the Order Imposing a Surtax on the Importation of Certain Steel Goods'(SOR/2026-119:
# 비CUSMA FTA 상대(한국 포함) 2024년 물량 75% 쿼터·초과분 50%). 격주 수요일 호 목차에서 제목에 철강·알루미늄·한국·쿼터가 든 줄만.
CA_YEAR = "https://gazette.gc.ca/rp-pr/p2/{y}/index-eng.html"
CA_ISSUE = re.compile(r"""href=["']((?:https://gazette\.gc\.ca)?/rp-pr/p2/\d{4}/(\d{4}-\d{2}-\d{2})/html/index-eng\.html)["']""", re.I)
CA_TITLE = re.compile(r"\bsteel\b|\balumin(?:i)?um\b|\bKorea|tariff rate quota", re.I)
CA_PARSER = "ca-gazette-v1"
CA_ISSUES = 2   # 격주 발행 — 최근 두 호(약 4주)


def ca_gazette(now, *, get=None, sleep=time.sleep):
    """올해(1월 초면 작년도) 관보 2부 호 목록 → 최근 CA_ISSUES호 목차에서 CA_TITLE이 든 줄 {'YYYY-MM-DD 캐나다 관보 2부 — 줄': 주소}."""
    errors, issues = [], {}
    for y in (now.year, now.year - 1) if now.month == 1 else (now.year,):
        raw, err = get_text(CA_YEAR.format(y=y), get=get, timeout=40)
        if err:
            errors.append(f"{y} 호 목록 {err}")
            continue
        for href, day in CA_ISSUE.findall(raw):
            issues.setdefault(day, urljoin("https://gazette.gc.ca/", href))
    lines, read = {}, 0
    for day in sorted(issues, reverse=True)[:CA_ISSUES]:
        sleep(1.0)
        raw, err = get_text(issues[day], get=get, timeout=40)
        if err:
            errors.append(f"{day} 목차 {err}")
            continue
        read += 1
        got = korea_lines(raw, CA_TITLE)
        for t, href in got.items():
            if any(t != k and t in k for k in got):   # 링크 글자만 든 줄은 번호(SOR/…)까지 든 같은 줄에 맡긴다
                continue
            href = href or next((h for k, h in got.items() if k != t and k in t and h), None)
            lines[f"{day} 캐나다 관보 2부 — {t}"] = urljoin(issues[day], href) if href else issues[day]
    return lines, errors, len(issues), read


# 미국 관보의 232조(11-30): 대통령 포고문('Adjusting Imports of …' — 11-02 로봇·산업기계, 10-28 풍력터빈)·상무부 BIS 규칙·고시(09-24 폴리실리콘
# 비축 제한)·ITA 고시(11-27 USMCA 자동차 원산지). 한국이라는 낱말이 없어도 출입 업종(철강·자동차·전선·변압기·폴리실리콘)에 바로 걸린다.
# 'Section 232' 검색(공개 API)에서 FTZ 생산 신고·정보수집(OMB) 고시는 뺀다 — 11-30 탐침: 최근 3개월 42건 중 FTZ 26건.
FR232_AGENCY = re.compile(r"Executive Office of the President|Industry and Security Bureau|International Trade Administration", re.I)
FR232_SKIP = re.compile(r"^Agency Information Collection|Foreign-Trade Zone|Products of Canada", re.I)
FR232_TYPE = {"Presidential Document": "대통령 포고문·명령", "Rule": "규칙", "Proposed Rule": "규칙안", "Notice": "고시"}
FR232_PARSER = "fr-232-v1"


# 12-06: 폴리실리콘 232조 HTSUS 정정 고시(2026-24712, 12-07 게재 — 온쇼어링 계획 승인 업체용 9903.45.51 신설)는 12-02 17:10(미 동부)
# 사전 공개본에 올랐는데 레이더는 문서 API 목록에 뜬 12-06 02:53에야 봤다. 그 사이 토요경제가 「[단독] 한화큐셀·OCI홀딩스, 美 관세 면제
# 구체화」(12-03)·「…美, 폴리실리콘 관세 면제 8일 접수」(12-05)를 썼다. 사전 공개본 목록(current.json — 게재 전 문서가 며칠씩 남는다)에서
# 대통령·BIS·ITA 문서 중 제목이 232조 꼴인 것도 줄로 넣는다. 게재되면 문서 API 줄이 같은 문서 번호의 사전 공개본 줄 이름을 이어 받는다(알림 한 번).
FR232_PI_AGENCIES = {"executive-office-of-the-president", "industry-and-security-bureau", "international-trade-administration"}
FR232_PI_TITLE = re.compile(r"Section\s+232|Adjusting Imports|Harmonized Tariff Schedule|Proclamation\s+\d{4,5}|Inclusions?\s+(?:Process|Requests?)", re.I)
FR_DOC_NO = re.compile(r"/(\d{4}-\d{4,6})(?:/|$|\.)")


def fr232_pi(get):
    """사전 공개본 목록의 232조 꼴 문서 → ([{번호·제목·종류·게재일·제출·주소·기관}], 오류)."""
    try:
        r = get(PI_API, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=40)
        if r.status_code != 200:
            return [], f"사전 공개본 HTTP {r.status_code}"
        res = r.json().get("results") or []
    except Exception as e:  # noqa: BLE001
        return [], f"사전 공개본 {type(e).__name__}"
    out = []
    for x in res:
        slugs = {a.get("slug") for a in x.get("agencies") or [] if isinstance(a, dict)}
        title = re.sub(r"\s+", " ", str(x.get("title") or x.get("toc_doc") or "")).strip()
        if not x.get("document_number") or not (slugs & FR232_PI_AGENCIES) or not FR232_PI_TITLE.search(title) or FR232_SKIP.search(title):
            continue
        short = ("대통령" if "executive-office-of-the-president" in slugs else "상무부 BIS" if "industry-and-security-bureau" in slugs else "상무부 ITA")
        out.append({"no": str(x["document_number"]), "title": title, "type": str(x.get("type") or ""), "pub": str(x.get("publication_date") or "")[:10],
                    "filed": str(x.get("filed_at") or ""), "url": str(x.get("html_url") or "") or None, "short": short})
    return out, None


def fr_232(now, *, get=None, days=45, old=None):
    """연방관보 'Section 232' 문서 중 대통령·BIS·ITA 것 {'YYYY-MM-DD 미국 관보 종류 — 제목 (기관)': 주소}, 오류.
    사전 공개본 목록의 232조 꼴 문서도 넣는다(fr_232.pi_error: 사전 공개본만 못 읽음)."""
    if get is None:
        import requests
        get = requests.get
    fr_232.pi_error = None
    since = (now - dt.timedelta(days=days)).date().isoformat()
    params = [("conditions[term]", '"Section 232"'), ("conditions[publication_date][gte]", since), ("order", "newest"), ("per_page", "100"),
              ("fields[]", "title"), ("fields[]", "html_url"), ("fields[]", "publication_date"), ("fields[]", "type"), ("fields[]", "agency_names"),
              ("fields[]", "document_number")]
    try:
        r = get(FR_API, params=params, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=40)
    except Exception as e:  # noqa: BLE001
        return None, type(e).__name__
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    try:
        data = r.json()
    except ValueError:
        return None, "JSON 아님"
    if not isinstance(data.get("results"), list):
        return ({}, None) if data.get("count") == 0 else (None, "results 없음")
    # 지난 실행의 사전 공개본 줄: 문서 번호 → 줄 이름
    pi_keys = {}
    for k, u in (old or {}).items():
        m = FR_DOC_NO.search(str(u or ""))
        if m and "사전 공개본" in k:
            pi_keys[m.group(1)] = k
    lines, seen = {}, set()
    for d in data["results"]:
        title = re.sub(r"\s+", " ", str(d.get("title") or "")).strip()
        agencies = ", ".join(d.get("agency_names") or [])
        if not title or FR232_SKIP.search(title) or FR232_SKIP.search(agencies) or not FR232_AGENCY.search(agencies):
            continue
        short = "대통령" if "President" in agencies else "상무부 BIS" if "Industry and Security" in agencies else "상무부 ITA"
        kind = FR232_TYPE.get(str(d.get("type") or ""), str(d.get("type") or "문서"))
        no = str(d.get("document_number") or "") or (FR_DOC_NO.search(str(d.get("html_url") or "")) or [None, ""])[1]
        seen.add(no)
        key = pi_keys.get(no) or f"{str(d.get('publication_date') or '')[:10]} 미국 관보 {kind} — {title[:300]} ({short})"
        lines[key] = str(d.get("html_url") or "") or None
    pi, fr_232.pi_error = fr232_pi(get)
    for x in pi:
        if x["no"] in seen:
            continue
        kind = FR232_TYPE.get(x["type"], x["type"] or "문서")
        filed = re.sub(r"T(\d{2}:\d{2}).*", r" \1", x["filed"])[5:] if x["filed"] else "?"
        lines[pi_keys.get(x["no"]) or f"{x['pub']} 미국 관보 {kind} — {x['title'][:300]} ({x['short']} · 사전 공개본 {filed} 미 동부 제출)"] = x["url"]
    return lines, None


CONN_ERRS = ("ReadTimeout", "ConnectTimeout", "ConnectionError")


def foreign_pages(pages, previous, now, *, get=None, sleep=time.sleep, relay_token=None, browser=None):
    prev = {p["id"]: p for p in (previous or {}).get("pages", []) if isinstance(p, dict)}
    out, events = [], []
    for p in pages:
        rec = {k: p[k] for k in ("id", "country", "label", "url")}
        old = prev.get(p["id"]) or {}
        if p.get("disabled"):
            out.append({**rec, "status": "disabled", "error": p["disabled"], "lines": old.get("lines", {})})
            continue
        if p.get("via") == "browser":
            lines, err = browser_lines(browser, p, now)
            if err:
                rec.update(status="failed", error=err, lines=old.get("lines", {}), parser=old.get("parser"))
                out.append(rec)
                continue
            rec.update(status="ok", lines=lines, checkedAt=now.isoformat(timespec="seconds"), parser=BROWSER_PARSER, via="기자 컴퓨터 브라우저")
            if old.get("parser") == BROWSER_PARSER and old.get("lines"):
                for t in new_lines(lines, old["lines"]):
                    href = urljoin(p["url"], lines[t]) if lines[t] else None
                    events.append({"id": f"{p['id']}:{t[:80]}", "pageId": p["id"], "country": p["country"], "label": p["label"],
                                   "text": t, "url": href or p["url"], "detectedAt": now.isoformat(timespec="seconds")})
            out.append(rec)
            continue
        if p.get("via") == "tr-gazette":
            lines, errs, docs, listed, opened = turkey_gazette(old, now, get=get, sleep=sleep)
            if not listed:
                rec.update(status="failed", error="; ".join(errs[:2]) or "관보 목록 못 읽음", lines=old.get("lines", {}), parser=old.get("parser"), docs=old.get("docs", []))
                out.append(rec)
                continue
            rec.update(status="partial" if errs else "ok", lines=lines, docs=docs, checkedAt=now.isoformat(timespec="seconds"), parser=TR_PARSER,
                       note=f"관보 목록 {listed}일 · 새로 연 무역구제 고시 {opened}건", **({"error": "; ".join(errs[:2])} if errs else {}))
            if old.get("parser") == TR_PARSER:
                for t in new_lines(lines, old.get("lines")):
                    events.append({"id": f"{p['id']}:{t[:80]}", "pageId": p["id"], "country": p["country"], "label": p["label"],
                                   "text": t, "url": lines[t] or p["url"], "detectedAt": now.isoformat(timespec="seconds")})
            out.append(rec)
            continue
        if p.get("via") == "fr-232":
            lines, err = fr_232(now, get=get, old=old.get("lines"))
            if err:
                rec.update(status="failed", error=err, lines=old.get("lines", {}), parser=old.get("parser"))
                out.append(rec)
                continue
            pi_err = getattr(fr_232, "pi_error", None)
            rec.update(status="partial" if pi_err else "ok", lines=lines, checkedAt=now.isoformat(timespec="seconds"), parser=FR232_PARSER,
                       **({"error": pi_err} if pi_err else {}))
            if old.get("parser") == FR232_PARSER:
                for t in new_lines(lines, old.get("lines")):
                    events.append({"id": f"{p['id']}:{t[:80]}", "pageId": p["id"], "country": p["country"], "label": p["label"],
                                   "text": t, "url": lines[t] or p["url"], "detectedAt": now.isoformat(timespec="seconds")})
            out.append(rec)
            continue
        if p.get("via") == "ca-gazette":
            lines, errs, listed, read = ca_gazette(now, get=get, sleep=sleep)
            if not read:
                rec.update(status="failed", error="; ".join(errs[:2]) or "관보 목차 못 읽음", lines=old.get("lines", {}), parser=old.get("parser"))
                out.append(rec)
                continue
            rec.update(status="partial" if errs else "ok", lines=lines, checkedAt=now.isoformat(timespec="seconds"), parser=CA_PARSER,
                       note=f"관보 2부 호 {listed}개 중 최근 {read}호 목차", **({"error": "; ".join(errs[:2])} if errs else {}))
            if old.get("parser") == CA_PARSER:
                for t in new_lines(lines, old.get("lines")):
                    events.append({"id": f"{p['id']}:{t[:80]}", "pageId": p["id"], "country": p["country"], "label": p["label"],
                                   "text": t, "url": lines[t] or p["url"], "detectedAt": now.isoformat(timespec="seconds")})
            out.append(rec)
            continue
        if p.get("via") == "relay":
            if not relay_token:
                raw, err = None, "중계 토큰 없음"
            else:
                import private_store
                _, raw, err = private_store.relay(p["url"], relay_token, get=get)
        else:
            raw, err = get_text(p["url"], get=get, timeout=60)
            if err in CONN_ERRS:
                sleep(5.0)
                raw, err = get_text(p["url"], get=get, timeout=60)
            # 12-19: 인도 DGTR 목록 두 곳이 GitHub 실행기에서 두 번 연속 ConnectTimeout(앞 실행들은 열림) — 중계 허용 호스트면
            # 직접 연결이 두 번 다 안 될 때만 Worker 중계로 한 번 더 읽는다(cn_trade_remedy_watch.fetcher와 같은 방식, 403·챌린지는 중계 안 함)
            if err in CONN_ERRS and relay_token:
                import private_store
                if urlparse(p["url"]).hostname in private_store.RELAY_HOSTS:
                    _, rraw, rerr = private_store.relay(p["url"], relay_token, get=get)
                    if rerr:
                        err = f"{err} · {rerr}"
                    else:
                        raw, err = rraw, None
                        rec["via"] = "중계(직접 연결 실패)"
        sleep(1.0)
        if err:
            rec.update(status="failed", error=err, lines=old.get("lines", {}), parser=old.get("parser"),
                       **({"rowCap": old["rowCap"]} if old.get("rowCap") else {}))
            out.append(rec)
            continue
        if p.get("tableTitle"):
            raw = titled_tables(raw)
        capped = set()
        lines = dict(list(keyed(korea_lines(raw, re.compile(p["pattern"], re.I) if p.get("pattern") else None, capped)).items())[:200])
        rec.update(status="ok", lines=lines, checkedAt=now.isoformat(timespec="seconds"), parser=LINE_PARSER, rowCap=ROW_CAP)
        # 긴 줄을 버리던 때 찍은 기준선에는 긴 줄이 없다 — 그 줄들은 이번엔 새 줄로 치지 않는다(옛 줄 '새 줄' 오보 방지)
        fresh_cap = {serial_free(t) for t in capped} if old.get("rowCap") != ROW_CAP else set()
        # a baseline taken by another version of the line reader is not compared (its keys differ)
        if old.get("parser") == LINE_PARSER and (old.get("status") == "ok" or old.get("lines")):
            for t in new_lines(lines, old.get("lines")):
                if t in fresh_cap:
                    continue
                href = urljoin(p["url"], lines[t]) if lines[t] else None
                # robots.txt가 막은 첨부 경로(대만 관무서 /download/)는 링크로 주지 않고 목록 쪽 주소로
                if href and p.get("skipHref") and re.search(p["skipHref"], href):
                    href = None
                events.append({"id": f"{p['id']}:{t[:80]}", "pageId": p["id"], "country": p["country"], "label": p["label"],
                               "text": t, "url": href or p["url"], "detectedAt": now.isoformat(timespec="seconds")})
        out.append(rec)
    return out, events


def mark_renumbered(events, page_ids):
    """번호 열쇠 시절 잡힌 같은 줄의 재감지(번호만 밀림)는 renumbered로 표시해 화면에서 뺀다(지우지 않음).
    가장 이른 감지는 남기고 repeats(번호만 바뀌어 다시 잡힌 횟수)를 붙인다 — 그 처음 감지도 번호 이동이었을 수 있다."""
    first = {}
    for e in sorted(events, key=lambda e: str(e.get("detectedAt", ""))):
        if e.get("pageId") not in page_ids or not isinstance(e.get("text"), str):
            continue
        key = (e["pageId"], serial_free(e["text"]))
        if key not in first:
            first[key] = e
            continue
        e["renumbered"] = True
        head = first[key]
        head["repeats"] = len([x for x in events if x is not head and x.get("pageId") == e["pageId"]
                               and isinstance(x.get("text"), str) and serial_free(x["text"]) == key[1]])


def no_fields(raw, body):
    """쿼터 칸이 없는 상세 화면에 무엇이 있는지 — 글 길이, 큰 제목(h1~h3), 안내 낱말 둘레.
    12-19 14:3x push 실행: '쿼터 칸 이름 없음'까지는 보였으나 화면이 점검·오류 안내인지, 주소·조회 조건이 바뀌어 빈 틀만 온 것인지 몰랐다."""
    heads = [h for h in (plain(x)[:40] for x in re.findall(r"(?is)<h[1-3][^>]*>(.*?)</h[1-3]>", raw or "")) if h][:3]
    m = re.search(r"[^.;]{0,60}\b(?:quota|no (?:data|result)|not found|error|unavailable|maintenance|moved|invalid|redirect)\w*\b[^.;]{0,80}", body or "", re.I)
    return (f" — 글 {len(body or '')}자" + (f", 큰 제목: {' / '.join(heads)}" if heads else ", 큰 제목 없음")
            + (f", 안내 낱말 둘레: {m.group(0).strip()[:140]}" if m else ", 안내 낱말(quota·error·not found 등) 없음"))


def from_history(quotas, history, start):
    """상세가 모두 실패한 실행에서, 쿼터 이력(quotaHistory)에 이번 분기 값이 있는 쿼터는 그 값을 '이번 조회 실패, 직전 값'(stale)으로 되살린다.
    이력이 없는 쿼터는 실패 줄 그대로. 소진 알림은 이번 실행에서 읽은 값에서만 나오므로 다시 울리지 않는다."""
    last_start = previous_quarter(dt.date.fromisoformat(start)).isoformat()
    out = []
    for q in quotas:
        h = (history.get(q.get("order")) or {}).get(start) or {}
        if h.get("usedPct") is None:
            out.append(q)
            continue
        d = {**{k: h.get(k) for k in ("initialT", "balanceT", "usedPct", "exhaustedOn", "daysToExhaust", "scope", "product")},
             "order": q["order"], "status": "ok", "stale": True, "periodStart": start,
             "lastQuarter": (history.get(q["order"]) or {}).get(last_start),
             "url": f"{TARIC}/quota_tariff_details.jsp?Lang=en&StartDate={start}&Code={q['order']}"}
        d["tags"] = quota_tags(d)
        out.append({k: v for k, v in d.items() if v is not None or k in ("exhaustedOn", "daysToExhaust")})
    return out


def detail_failed(quotas):
    """목록은 열렸는데 상세가 하나도 안 읽힌 실행의 오류 글 — 첫 상세 오류를 붙인다(12-19 운영: 원천 줄이 'EU TARIC failed(0, 상세 조회 실패)'로만
    보여 30개가 모두 형식 불일치인지 연결 실패인지 안 보였다). ' · '는 화면이 '확인된 사정' 구분으로 읽으므로 쉼표로 바꾼다."""
    errs = [str(q.get("error")) for q in quotas if q.get("error")]
    if not errs:
        return "상세 조회 실패"
    # 12-19 14:5x push 실행(#2203): 받은 화면 안내가 'The web site is currently under maintenance'였다 — 원천 누리집 점검이다.
    # 모두 점검 안내면 ' · ' 뒤에 확인된 사정으로 적는다(화면이 '확인된 사정'으로 붙이고, 7일 넘게 이어지면 알려진 한계로 내린다)
    notice = [re.search(r"(?:The )?(?:web ?site|service|page|application)[^.;:—]{0,40}?(?:under maintenance|temporarily unavailable)|under maintenance", e, re.I)
              for e in errs]
    if len(errs) == len(quotas) and all(notice):
        return f"상세 {len(quotas)}개 모두 못 읽음 · 원천 누리집 점검 중(받은 화면 안내 '{notice[0].group(0).strip()[:80]}')"
    same = all(e == errs[0] for e in errs)
    head = f"상세 {len(quotas)}개 모두 못 읽음" + ("" if same else f"(오류 {len(set(errs))}가지, 첫 오류)")
    return f"{head} — {errs[0][:500]}".replace(" · ", ", ")


def run(cfg, *, now, previous=None, get=None, sleep=time.sleep, relay_token=None, ktc_http=None, kita_http=None, browser=None,
        edis_get=None, edis_token="", tra_get=None, cbsa_get=None, citt_get=None):
    stamp = now.isoformat(timespec="seconds")
    had_state = bool(previous)
    checks = []
    quotas, terr, tinfo, history = taric(now, cfg.get("taricSeeds", []), previous, get=get, sleep=sleep)
    ok_q = [q for q in quotas if q["status"] == "ok"]
    checks.append({"source": "EU TARIC", "status": ("ok" if len(ok_q) == len(quotas) else "partial") if ok_q else "failed",
                   "returned": len(ok_q), "listed": tinfo["listed"], "listPages": tinfo["listPages"],
                   **({"error": "; ".join(terr[:3]) or detail_failed(quotas)} if terr or not ok_q else {})})
    federal_register.third = None
    fr, ferr, bodies = federal_register(now, previous, get=get, sleep=sleep, third_query=True)
    throttled = bool(ferr) and ("429" in ferr or FR_BLOCK_ERR in ferr) and bool(fr)
    pi_err = getattr(federal_register, "pi_error", None)
    third = getattr(federal_register, "third", None) or {}
    checks.append({"source": "미국 관보", "status": "partial" if throttled or (pi_err and not ferr) else "failed" if ferr else "ok", "returned": len(fr), "bodiesRead": bodies,
                   **({"error": ferr} if ferr else {"error": f"{pi_err} — 게재 전 문서는 문서 API로만 봄"} if pi_err else {})})
    if throttled:
        ferr = None   # 목록은 읽었다 — 본문만 일부 못 읽음
    pages, page_events = foreign_pages(cfg.get("pages", []), previous, now, get=get, sleep=sleep, relay_token=relay_token, browser=browser)
    for p in pages:
        if p["status"] == "disabled":
            continue
        checks.append({"source": p["label"], "status": p["status"], "returned": len(p.get("lines") or {}),
                       **({"error": p["error"]} if p["status"] != "ok" else {})})
    ktc, ktc_events = (previous or {}).get("ktc"), []
    if ktc_http is not None:
        import ktc_watch
        ktc, ktc_events, kcheck = ktc_watch.collect(ktc, now, ktc_http, sleep=sleep)
        if kcheck["status"] == "failed" and (previous or {}).get("ktc"):
            ktc = dict(previous["ktc"], stale=True)  # 누리집이 안 열리면 지난 목록을 그대로(0건 아님)
        checks.append(kcheck)
    kita, kita_events = (previous or {}).get("kita"), []
    if kita_http is not None:
        import kita_watch
        kita, kita_events, kcheck2 = kita_watch.collect(kita, now, kita_http, sleep=sleep)
        checks.append(kcheck2)
    edis, edis_events = (previous or {}).get("edis"), []
    if edis_get is not None:
        import edis_watch
        edis, edis_events, echeck = edis_watch.collect(edis, now, get=edis_get, token=edis_token, sleep=sleep)
        if echeck["status"] == "failed" and (previous or {}).get("edis"):
            edis = dict(previous["edis"], stale=True)  # 목록이 안 열리면 지난 상태 그대로(0건 아님, 다음 실행이 이어 읽음)
        checks.append(echeck)
    # 영국 TRA 공개기록(11-13, tra_file_watch.py): 한국산 조사에 당사자들이 낸 문서 — 기자의 英 S-PVC 단독이 나온 곳
    tra, tra_events = (previous or {}).get("tra"), []
    if tra_get is not None:
        import tra_file_watch
        tra, tra_events, tcheck = tra_file_watch.collect(tra, now, get=tra_get, sleep=sleep, extra_cases=tuple(cfg.get("traCases", [])))
        checks.append(tcheck)
    # 캐나다 CBSA 사건 문서·시행 중 조치(11-14, cbsa_cases.py): 조사·종료재심·행정재심 목록의 한국 사건 문서 줄, 조치 쪽의 한국 수출자 표
    cbsa, cbsa_events = (previous or {}).get("cbsa"), []
    if cbsa_get is not None:
        import cbsa_cases
        cbsa, cbsa_events, ccheck = cbsa_cases.collect(cbsa, now, get=cbsa_get, sleep=sleep)
        checks.append(ccheck)
    # 캐나다 CITT 진행 사건 일정(11-15, citt_cases.py): 한국산 피해 조사·종료재심의 질문서·공청회·결정 예정일, 문서가 나오면 링크
    citt, citt_events = (previous or {}).get("citt"), []
    if citt_get is not None:
        import citt_cases
        citt, citt_events, tcheck2 = citt_cases.collect(citt, now, get=citt_get, sleep=sleep)
        checks.append(tcheck2)
    # 호주 ATRC 진행 사건 공개기록(11-14, au_epr_cases.py): 기자 컴퓨터 브라우저 수집의 au-epr 줄(사건 정보·주요 일정·문서 표). 처음 읽은 것은 기준선
    au_epr, au_events = (previous or {}).get("auEpr"), []
    if browser is not None:
        import au_epr_cases
        au_epr, au_events, acheck = au_epr_cases.collect(browser, au_epr, now)
        checks.append(acheck)
    prev_fr = {x["id"]: x for x in (previous or {}).get("federalRegister", []) if isinstance(x, dict)}
    if ferr:  # keep the last good list rather than showing an empty one
        fr = list(prev_fr.values())
    for x in fr:
        x["firstSeen"] = prev_fr.get(x["id"], {}).get("firstSeen") or stamp
        x["isNew"] = had_state and x["id"] not in prev_fr and not x.get("baseline")
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).isoformat()
    events = [e for e in (previous or {}).get("events", []) if isinstance(e, dict) and e.get("detectedAt", "") >= keep_from]
    seen = {e.get("id") for e in events}
    fresh = page_events + ktc_events + kita_events + edis_events + tra_events + cbsa_events + citt_events + au_events + [
        {"id": f"taric:{q['order']}:{q['periodStart']}", "pageId": "taric", "country": "EU",
         "label": f"EU 쿼터 {q['order']} {q.get('product') or ''}({q['scope']}) 소진", "text": " ".join(q["tags"]),
         "url": q["url"], "detectedAt": stamp} for q in ok_q if q.get("newlyExhausted")]
    events += [e for e in fresh if e["id"] not in seen]
    if tra:
        import tra_file_watch
        tra_file_watch.retier_stored(events, tra)   # 규칙을 고친 뒤 남은 옛 등급(내리기만)
    if cbsa:
        import cbsa_cases
        cbsa_cases.retract_stale(events, cbsa, now)   # 잘못 나간 옛 사건 '새 사건' 표시는 화면에서 뺀다(지우지 않음)
    mark_renumbered(events, {p["id"] for p in cfg.get("pages", [])})
    events.sort(key=lambda e: e["detectedAt"], reverse=True)
    if terr and not ok_q and previous:  # TARIC down: keep last quotas, marked as stale
        quotas = [dict(q, stale=True) for q in previous.get("quotas", []) if isinstance(q, dict)]
    elif quotas and not ok_q and previous:
        # 12-19(토) 09:30: 목록은 열리고 상세 30개가 모두 형식 불일치 — 목록 오류(terr)가 없어 위 분기를 비껴, 직전 사용률·잔량이 '조회 실패' 30줄로 덮였다.
        # 이번 분기 직전 값이 있으면 그것을 '이번 조회 실패, 직전 값'으로 남긴다(소진 알림은 ok_q에서만 나오므로 다시 울리지 않음)
        carry = [dict(q, stale=True) for q in previous.get("quotas", []) if isinstance(q, dict) and q.get("periodStart") == tinfo["periodStart"] and q.get("status") == "ok"]
        # 12-19 14:52: 직전 저장분도 이미 실패 줄뿐이면(09:31부터 세 번째 실패 — #2191 전 실행이 직전 값을 덮었다) 쿼터 이력의 이번 분기 값을 되살린다
        quotas = carry or from_history(quotas, history, tinfo["periodStart"])
    failed = [c for c in checks if c["status"] != "ok"]
    return {"schema": SCHEMA, "generatedAt": stamp, "status": "partial" if failed else "complete", "checks": checks,
            "baselineSince": (previous or {}).get("baselineSince") or ((previous or {}).get("generatedAt") if previous else None) or stamp,
            "quarter": tinfo["periodStart"], "quotas": quotas, "quotaHistory": history, "federalRegister": fr,
            "frThirdChecked": third.get("checked") if "checked" in third else (previous or {}).get("frThirdChecked") or [],
            **({"frThird": {k: v for k, v in third.items() if k != "checked"}} if third else {}),
            "usAhead": us_ahead(fr, (previous or {}).get("usAhead"), now.date()),
            "pages": pages, "events": events[:300], **({"ktc": ktc} if ktc else {}), **({"kita": kita} if kita else {}),
            **({"edis": edis} if edis else {}), **({"tra": tra} if tra else {}), **({"cbsa": cbsa} if cbsa else {}),
            **({"citt": citt} if citt else {}), **({"auEpr": au_epr} if au_epr else {}),
            "rules": ["쿼터 수치는 EU TARIC 집계(마지막 갱신일 기준)다. 통관 신고 정산·배정 대기 물량 배분으로 바뀔 수 있다.",
                      "'한국 전용'은 원산지가 한국만인 쿼터, '공동'은 인도·튀르키예 등과 나눠 쓰는 쿼터다. 공동 쿼터 소진을 한국 물량 소진으로 쓰지 않는다.",
                      "쿼터 소진이 곧 수출 타격은 아니다(선적 시점 조정·선계약). 업체별 물량·영향은 회사 확인이 필요하다.",
                      "미국 고시에 업체명이 나와도 판정 결과·세율은 원문 표에서 직접 확인한다. 회사명 일치만으로 해당 회사 사건으로 단정하지 않는다.",
                      "무역위원회 누리집에는 신청인(국내 생산자)·피신청인 이름이 대개 없다. 품목이 출입 업종이어도 회사 사건으로 단정하지 않는다.",
                      "무역위 회의 안건은 회의 전 공개 개요다. 판정 결과(긍정·부정·세율)는 회의 뒤 보도자료·의결서로 확인한다.",
                      "무역협회 수입규제DB는 각국 조치를 무역협회가 정리한 2차 자료다. 마진·판정은 단계마다 붙은 원문 링크(관보·WTO 통보 등)로 확인한다.",
                      "조회 실패는 0건이 아니라 미확인."],
            "confirmedScoops": 0}


def emit(line):
    """공개 로그 알림 한 줄. GitHub은 한 단계에서 알림을 10개까지만 보여 준다(11-14: 13번째 '저장소 전송' 알림이 잘릴 뻔했다) —
    TRADE_NOTICE_FILE이 있으면 파일에 모아 두고 워크플로의 다음 단계들이 나눠 찍는다. 없으면(로컬·테스트) 바로 찍는다."""
    path = os.environ.get("TRADE_NOTICE_FILE", "").strip()
    if not path:
        print(line)
        return
    with open(path, "a", encoding="utf-8") as f:
        f.write(line.replace("\n", " ") + "\n")


def main():
    argparse.ArgumentParser(description="무역구제 감시(해외·국내 무역위원회, 기자 전용 저장소로)").parse_args()
    now = dt.datetime.now(KST)
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    import private_store
    previous = None
    if token:
        try:
            previous = private_store.get("trade-remedy", token)
        except private_store.StoreError as e:
            emit(f"::warning title=trade-state::이전 상태 조회 실패({e}) — 신규 표시는 이번 실행 기준")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    browser = None
    if token and any(p.get("via") == "browser" for p in cfg.get("pages", [])):
        try:
            browser = private_store.get("trade-remedy-browser", token)
        except private_store.StoreError as e:
            emit(f"::warning title=trade-remedy-browser::브라우저 수집 문서 조회 실패({e}) — 그 목록은 미확인")
    import kita_watch
    import ktc_watch
    import requests
    doc = run(cfg, now=now, previous=previous, relay_token=token or None, ktc_http=ktc_watch.Http(), kita_http=kita_watch.Http(),
              browser=browser, edis_get=requests.get, edis_token=os.environ.get("EDIS_API_TOKEN", "").strip(), tra_get=requests.get, cbsa_get=requests.get, citt_get=requests.get)
    # 호주 사건 공개기록 본문(11-15, scripts/au_epr_docs.py): 기자 컴퓨터가 올린 PDF를 레이더에서 받아 한국·출입처 대목을 남기고 칸을 비운다. 공개 로그에는 건수만
    if token and isinstance(doc.get("auEpr"), dict):
        try:
            import au_epr_docs
            fc = au_epr_docs.read_files(doc["auEpr"], token, now, events=doc["events"])
            emit(f"::notice title=trade-remedy-au-epr-files::호주 사건 문서 PDF — 이번에 읽음 {fc['read']}(스캔본 {fc['scan']}) · 실패 {fc['failed']} · 덜 올라옴 {fc['waiting']} · "
                 f"칸 비움 {fc['cleared']} · 본문 알림 {fc['events']} · 저장된 본문 {len(doc['auEpr'].get('pdf') or {})}건 · 다음 수집에 받아 달라고 한 문서 {len(doc['auEpr'].get('want') or [])}건")
        except Exception as e:  # noqa: BLE001 — 본문을 못 읽어도 문서 줄 감시는 그대로
            emit(f"::warning title=trade-remedy-au-epr-files::호주 사건 문서 PDF 읽기 실패({str(e)[:80] or type(e).__name__}) — 다음 실행에 다시")
    # 무역위 새 조사 품목 → 출입처 사업보고서 '사업의 내용' 대조(11-11, scripts/ktc_producers.py) — 신청인 확인 질문용 원문 단서
    import ktc_producers
    try:
        pc, pr = ktc_producers.attach(doc, previous, os.environ.get("DART_API_KEY", "").strip(), now)
        prods = (doc.get("ktc") or {}).get("producers") or {}
        emit(f"::notice title=trade-remedy-ktc-producers::새 조사 품목 사업보고서 대조 이번 {pc}건(보고서 {pr}곳) · 저장 {len(prods)}건 · "
              f"낱말 찾은 회사 {sum(1 for v in prods.values() for c in v.get('companies', []) if c.get('status') == 'found')}"
              + ("" if os.environ.get("DART_API_KEY", "").strip() else " · DART 키 없음(대조 안 함)"))
    except Exception as e:  # noqa: BLE001 — 대조 실패가 무역구제 저장을 막지 않는다
        emit(f"::warning title=trade-remedy-ktc-producers::사업보고서 대조 실패({type(e).__name__}) — 미확인")
    # 해외 조사 목록 새 줄(영문 품목) → 그 품목 낱말이 나온 출입처 사업보고서(11-14, scripts/listing_producers.py).
    # 여기서는 저장된 낱말 색인으로만 대조한다(DART 안 부름). 보고서를 새로 받는 일은 본 결과를 저장한 뒤 맨 끝에서 한다 —
    # 11-14 첫 운영에서 보고서 8곳에 6분 반이 걸려 평소 2분인 실행이 8분 반이 됐다(20분 상한을 넘기면 결과 전체가 저장되지 않는다).
    import listing_producers
    try:
        listing_producers.attach(doc, previous, os.environ.get("DART_API_KEY", "").strip(), now, fetch=False)
    except Exception as e:  # noqa: BLE001 — 대조 실패가 무역구제 저장을 막지 않는다(지난 결과는 이어 간다)
        doc["listingProducers"] = (previous or {}).get("listingProducers") or {}
        doc["producerIndex"] = (previous or {}).get("producerIndex") or {}
        emit(f"::warning title=trade-remedy-listing-producers::사업보고서 대조 실패({type(e).__name__}) — 미확인")
    # 인도 DGTR 사건 페이지 일정표(11-14, scripts/dgtr_cases.py): 목록의 '새 줄'이 새 조사인지 진행 중인 조사의 절차 공지인지, 이해관계자 명단의 한국 줄
    import dgtr_cases
    try:
        dg = dgtr_cases.attach(doc, previous, now, get=requests.get)
        emit(f"::notice title=trade-remedy-dgtr-cases::인도 DGTR 사건 페이지 — 최근 줄의 사건 {dg['cases']}건 · 이번에 읽음 {dg['read']} · 실패 {dg['failed']} · 다음 실행으로 {dg['waiting']} · "
              f"갈래 {dg['kinds']} · 명단 PDF 이번 {dg['pdfs']} · 한국 줄 있는 사건 {dg['korea']} · 출입처 이름 있는 사건 {dg['beat']}")
        emit(f"::notice title=trade-remedy-dgtr-docs::인도 DGTR 판정문·개시 고시 PDF — 이번에 읽음 판정문 {dg['findings']}·개시 고시 {dg['initiations']}(글자 인식 {dg['ocr']}) · 실패 {dg['docFailed']} · "
              f"다음 실행으로 {dg['docWaiting']}")
    except Exception as e:  # noqa: BLE001 — 사건 페이지 읽기 실패가 무역구제 저장을 막지 않는다
        doc["dgtrCases"] = (previous or {}).get("dgtrCases") or {}
        emit(f"::warning title=trade-remedy-dgtr-cases::사건 페이지 읽기 실패({type(e).__name__}) — 미확인")
    q = [x for x in doc["quotas"] if x["status"] == "ok"]
    exhausted = sum(1 for x in q if x.get("exhaustedOn"))
    hot = sum(1 for x in q if x.get("tags"))
    new_events = sum(1 for e in doc["events"] if e["detectedAt"] == doc["generatedAt"])
    checks = " ;; ".join(f"{c['source']}={c['status']}({c.get('returned', 0)}{', ' + c['error'] if c.get('error') else ''})" for c in doc["checks"])
    named = sum(1 for x in doc["federalRegister"] if x.get("named"))
    # 관보 문서 API는 다음 호 문서를 게재 전에 준다(11-15 탐침 247: 월요일 호 104건이 일요일에 이미 있었다 — 사전 공개본과 무역 기관 26건 일치).
    # 평일에 몇 시간 전부터 주는지는 이 숫자를 실행 시각별로 며칠 보면 안다(07:40·21:30 실행).
    us_today = (now.astimezone(dt.timezone(dt.timedelta(hours=-5)))).strftime("%Y-%m-%d")
    ahead = sum(1 for x in doc["federalRegister"] if str(x.get("date") or "") > us_today)
    fixed = sum(1 for x in doc["federalRegister"] if (x.get("rateTable") or {}).get("correction"))
    early = sum(1 for x in doc["federalRegister"] if x.get("pi"))
    emit(f"::notice title=trade-remedy::{doc['quarter']} 분기 쿼터 {len(q)}/{len(doc['quotas'])} 조회 · 소진 {exhausted} · 표시 {hot} · "
          f"미국 관보 {len(doc['federalRegister'])}건(출입처 이름 {named} · 게재 전 다음 호 문서 {ahead}(그중 사전 공개본으로만 본 것 {early}) · 정정 고시 읽음 {fixed}) · 이번 신규 이벤트 {new_events}")
    t3, frs_all = doc.get("frThird") or {}, doc.get("federalRegister") or []
    emit(f"::notice title=trade-remedy-third::미국 관보 출입처 이름 질의(다른 나라산 사건) {t3.get('returned', 0)}건 · 첫 질의에 없고 제목에 한국 없음 {t3.get('candidates', 0)} · "
         f"(그중 사전 공개본 {t3.get('pi', 0)}) · 본문에 출입처 있어 남김 {t3.get('kept', 0)} · 이름 없음 {t3.get('noName', 0)} · 저장된 다른 나라산 고시 {sum(1 for x in frs_all if x.get('thirdCountry'))}"
         f"(사전 공개본 {sum(1 for x in frs_all if x.get('thirdCountry') and x.get('pi'))})"
         f"(기준선 {sum(1 for x in frs_all if x.get('thirdCountry') and x.get('baseline'))})" + (f" · {t3['error']}" if t3.get("error") else ""))
    emit(f"::notice title=trade-remedy-checks::{checks}")
    frs = doc.get("federalRegister") or []
    emit(f"::notice title=trade-remedy-rates::관보 판정 세율 표 {sum(1 for x in frs if (x.get('rateTable') or {}).get('rows'))}건(출입처 줄 "
          f"{sum(1 for x in frs if (x.get('rateTable') or {}).get('rates'))}건) · 직전 판정 찾음 {sum(1 for x in frs if (x.get('prior') or {}).get('final') or (x.get('prior') or {}).get('prelim'))} · "
          f"못 찾음 {sum(1 for x in frs if (x.get('prior') or {}).get('none'))} · 조회 실패 {sum(1 for x in frs if x.get('priorError'))} · 크게 바뀜 {sum(1 for x in frs if x.get('rateChange'))}건"
         + prior_wait_note(frs))
    k = doc.get("ktc") or {}
    kev = [e for e in doc["events"] if e.get("pageId") == "ktc" and e["detectedAt"] == doc["generatedAt"]]
    emit(f"::notice title=trade-remedy-ktc::무역위 진행 사건 {len([c for c in k.get('cases', []) if not c.get('stale')])} · "
          f"회의 {len(k.get('meetings', []))}(안건 읽음 {sum(1 for m in k.get('meetings', []) if m.get('agenda'))}) · 보도자료 {len(k.get('news', []))}"
          f"(첨부 신청인 읽음 {sum(1 for n in k.get('news', []) if 'applicants' in n)}, 신청인 있음 {sum(1 for n in k.get('news', []) if n.get('applicants'))}, "
          f"출입처 신청 {sum(1 for n in k.get('news', []) if any(a.get('beat') for a in n.get('applicants') or []))}, 한글 파일로 읽음 {sum(1 for n in k.get('news', []) if str(n.get('applicantsFrom') or '').startswith('hwp'))}, "
          f"첨부 실패 {sum(1 for n in k.get('news', []) if n.get('applicantsError'))}, 새 규칙으로 읽기 대기 "
          f"{sum(1 for n in k.get('news', []) if ktc_watch.APPLICANT_TITLE.search(n.get('title') or '') and n.get('applicantsV') != ktc_watch.APPLICANTS_V and not (n.get('applicantsError') and n.get('applicantsErrorV') == ktc_watch.APPLICANTS_V))})"
          f" · 이번 이벤트 {len(kev)}")
    cchk = next((x for x in doc["checks"] if x["source"] == "캐나다 CBSA 사건 문서·시행 중 조치"), {})
    emit(f"::notice title=trade-remedy-cbsa::캐나다 CBSA 한국 관련 사건 {cchk.get('cases', 0)}건(진행 중 {cchk.get('open', 0)}) · 문서 줄 {cchk.get('docs', 0)} · 조치 쪽 {cchk.get('measures', 0)} · 한국 수출자 줄 {cchk.get('exporters', 0)} · "
          f"이번 이벤트 {cchk.get('events', 0)}(새 문서 {cchk.get('newDocs', 0)}·상태 바뀜 {cchk.get('stateChanges', 0)}·새 사건 {cchk.get('newCases', 0)}) · 판정 이유서 이번에 읽음 {cchk.get('sorRead', 0)}(한국 수출자 줄 {cchk.get('sorRows', 0)})·실패 {cchk.get('sorFailed', 0)}·다음 실행으로 {cchk.get('sorWaiting', 0)}"
          f" · 상태 {cchk.get('status', '?')}")
    tchk = next((x for x in doc["checks"] if x["source"] == "캐나다 CITT 진행 사건 일정"), None)
    if tchk:
        emit(f"::notice title=trade-remedy-citt::캐나다 CITT 진행 사건 {tchk.get('total', '?')}건 중 한국산 {tchk.get('returned', 0)}건 · 쪽 갱신일 {tchk.get('updated') or '?'} · "
             f"이번 이벤트 {tchk.get('events', 0)}(새 사건 {tchk.get('newCases', 0)}·문서 나옴 {tchk.get('issued', 0)}·일정 바뀜 {tchk.get('moved', 0)}·목록에서 빠짐 {tchk.get('gone', 0)}) · "
             f"{'기준선(처음 읽음) · ' if tchk.get('baseline') else ''}상태 {tchk.get('status', '?')}{' — ' + str(tchk.get('error')) if tchk.get('error') else ''}")
    achk = next((x for x in doc["checks"] if x["source"] == "호주 ATRC 사건 공개기록(EPR)"), None)
    if achk:  # 공개 로그에는 건수만
        emit(f"::notice title=trade-remedy-au-epr::호주 ATRC 한국 관련 진행 사건 {achk.get('cases', 0)}건(진행 목록 {achk.get('listTotal', '?')}건 중) · 문서 줄 {achk.get('returned', 0)} · "
             f"이번 이벤트 {achk.get('events', 0)}(새 문서 {achk.get('newDocs', 0)}·새 사건 {achk.get('newCases', 0)}·단계·일정 바뀜 {achk.get('changes', 0)}·목록에서 빠짐 {achk.get('gone', 0)}) · "
             f"{'기준선(처음 읽음) · ' if achk.get('baseline') else ''}상태 {achk.get('status', '?')}{' — ' + str(achk.get('error')) if achk.get('error') else ''}")
    tr = doc.get("tra") or {}
    trev = [e for e in doc["events"] if e.get("pageId") == "trafile" and e["detectedAt"] == doc["generatedAt"]]
    tchk = next((c for c in doc["checks"] if c["source"] == "영국 TRA 공개기록"), {})
    # 공개 로그에는 건수만(문서 제목·당사자는 기자 전용 저장소로만)
    emit(f"::notice title=trade-remedy-tra::영국 TRA 공개기록 한국산 조사 {len(tr.get('cases', []))} · 문서 줄 {tchk.get('returned', 0)} · 이번에 새로 본 문서 {tchk.get('newDocs', 0)}"
          f" · 제출 페이지 {tchk.get('pagesRead', 0)} · PDF {tchk.get('pdfsRead', 0)} · 이번 이벤트 {len(trev)}(A {sum(1 for e in trev if e.get('tier') == 'A')}·B {sum(1 for e in trev if e.get('tier') == 'B')})"
          f" · 본문 못 읽음 {sum(1 for d in tr.get('docs', []) if d.get('pdfError'))} · 읽기 대기 {sum(1 for d in tr.get('docs', []) if d.get('detail') == 'pending')}"
          # 12-07 다른 나라산 조사(출입처 해외 법인 당사자) — 건수만
          f" · 다른 나라산 출입 업종 진행 조사 {(tr.get('third') or {}).get('pool', 0)}곳 중 확인 {len((tr.get('third') or {}).get('checked') or {})}"
          f" · 출입처 당사자로 지켜봄 {len((tr.get('third') or {}).get('watch') or [])}"
          + (f"({(tr.get('third') or {}).get('error')})" if (tr.get('third') or {}).get('error') else "") +
          f" · 저장 문서 전체 {len(json.dumps(doc, ensure_ascii=False)) // 1000}천 자(한도 2,000천 자)")
    ki = doc.get("kita") or {}
    kiev = [e for e in doc["events"] if e.get("pageId") == "kita" and e["detectedAt"] == doc["generatedAt"]]
    emit(f"::notice title=trade-remedy-kita::무역협회 수입규제DB 사건 {len(ki.get('cases', {}))} · 이번 이벤트 {len(kiev)}"
          f"({', '.join(sorted({e['tier'] for e in kiev}))})")
    ed = doc.get("edis") or {}
    edev = [e for e in doc["events"] if e.get("pageId") == "edis" and e["detectedAt"] == doc["generatedAt"]]
    fresh_docs = [x for x in ed.get("docs", []) if x.get("firstSeen") == doc["generatedAt"]]
    emit(f"::notice title=trade-remedy-edis::USITC EDIS 새로 본 관련 문서 {len(fresh_docs)}(A·B {sum(1 for x in fresh_docs if x.get('tier') in ('A', 'B'))})"
          f" · 본문 읽음 {sum(1 for x in fresh_docs if 'pages' in x)} · 이번 이벤트 {len(edev)} · 지켜보는 337 조사 {len(ed.get('watched') or {})}")
    # 기자 11-15: EDIS 토큰은 필요할 때만 갱신 — 없거나 만료된 것은 경고가 아니라 상태 한 줄(본문 읽기 꺼짐)
    emit(f"::notice title=trade-remedy-edis-token::EDIS 첨부 본문 읽기 {'꺼짐(토큰 없음·만료·거부 — 필요할 때만 갱신)' if ed.get('tokenNote') else '켜짐'}"
         f"{' · 토큰 만료 ' + str(ed['tokenExpires'])[:10] if ed.get('tokenExpires') else ''} · 표지를 못 읽고 적어 둔 새 337 제소장 {len(ed.get('pendingComplaints') or [])}건")
    if not token:
        emit("::warning title=trade-remedy-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if all(c["status"] != "ok" for c in doc["checks"]):
        sys.exit("모든 원천 조회 실패 — 이전 결과 유지(0건 아님)")
    status = private_store.put("trade-remedy", doc, token)
    emit(f"::notice title=trade-remedy-push::기자 전용 저장소 전송 HTTP {status}")
    if status == 404:
        emit(f"::warning title=trade-remedy-token::토큰 거부 가능성 — {private_store.token_shape(private_store.normalize_token(token))}")
    if status != 200:
        sys.exit(1)
    # 본 결과를 저장한 뒤: 낱말 색인에 없는 회사의 사업보고서를 받는다(한 실행 TIME_BUDGET초까지). 받은 게 있으면 줄을 다시 대조해 한 번 더 저장한다.
    try:
        lc, lr = listing_producers.attach(doc, doc, os.environ.get("DART_API_KEY", "").strip(), now)
        store, pidx = doc.get("listingProducers") or {}, doc.get("producerIndex") or {}
        emit(f"::notice title=trade-remedy-listing-producers::해외 조사 목록 품목 사업보고서 대조 {lc}줄 · 이번에 받은 보고서 {lr}곳 · "
              f"낱말 색인 {sum(1 for v in pidx.values() if v.get('status') == 'found')}/{len(pidx)}곳 · 저장 {len(store)}줄 · "
              f"낱말 찾은 줄 {sum(1 for v in store.values() if v.get('line'))}")
        if lr:
            emit(f"::notice title=trade-remedy-push-2::낱말 색인 반영 뒤 다시 저장 HTTP {private_store.put('trade-remedy', doc, token)}")
    except Exception as e:  # noqa: BLE001 — 본 결과는 이미 저장됐다
        emit(f"::warning title=trade-remedy-listing-producers::사업보고서 색인 만들기 실패({type(e).__name__}) — 다음 실행에서 다시")


if __name__ == "__main__":
    main()
