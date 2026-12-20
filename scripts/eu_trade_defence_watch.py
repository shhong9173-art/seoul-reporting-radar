"""EU 관보(Official Journal) 무역구제 시행규정·공고 — 한국산 조치와, 다른 나라 조치에 출입처(해외 법인 포함)가 수출자로 이름 오른 것.

근거(11-19 기자 "다음발전해" — 영국 정부 고시를 놓친 뒤 다른 나라 '최종 결정 문서'가 비어 있는지 점검): 레이더는 EU 철강 쿼터(TARIC)만 보고
EU 반덤핑·상계관세 규정 자체는 보지 않았다. 탐침 19(11-19): 11-13자 「Commission Implementing Regulation (EU) 2026/2547 … imposing a definitive
anti-dumping duty on imports of certain cold-rolled flat steel products originating in India, Japan, Taiwan, …」 본문에 'POSCO VIETNAM Co., Ltd'가
수출자로 나왔고, 파이낸셜뉴스가 11-17 'EU, 베트남산 냉연강판에 16% 반덤핑 관세 부과…포스코도 포함'으로 썼다. 같은 기간 한국산 PVC 수입 등록
(2026/2345)·한국산 아크릴산 에스테르 잠정 관세(2026/2512) 규정도 있었다.

원천(로그인 없음, 공식 기계 접근 경로):
- 목록: 유럽연합 출판청 Cellar SPARQL(publications.europa.eu/webapi/rdf/sparql) — 영어 제목에 anti-dumping·countervailing·anti-subsidy·
  safeguard가 든 최근 문서(CELEX 3…=시행규정, 5…=C 시리즈 공고). 탐침: 0.8초, 21일 32건
- 본문: publications.europa.eu/resource/celex/<CELEX> (영어 XHTML, 1~2MB) — 출입처 이름·제1조 세율 대목
- 빠른 목록(12-07): 출판청 Cellar 적재 알림(publications.europa.eu/webapi/notification/ingestion — 새 법령의 CELEX)과 Cellar 서지(제목) —
  SPARQL 목록이 관보보다 며칠 늦어(12-05 관보 2026/2650이 12-07 저녁에도 없음) 적재 즉시 무역구제 제목만 더한다. 실패는 감시 실패 아님
  (EUR-Lex RSS는 GitHub 러너에 확인 화면(HTTP 202)이라 쓰지 않는다)

판정 일정(11-19 기자 "단독을 위해서 더 노력해봐"): 하루 한 번 최근 HISTORY_DAYS일 목록을 한 번 더 받아(탐침 22: 470일 268건, 21초)
제목에 Korea가 든 개시 공고와 출입 업종 품목 세이프가드 개시 공고를 '진행 사건'으로 묶고, 그 뒤 같은 품목 규정(수입 등록·잠정·확정·종료)으로
단계를 매긴다. 기한은 규정에 적힌 것만 계산한다(반덤핑 기본규정 2016/1036 — 2018/825·2020/1173 개정 반영):
  반덤핑 조사: 잠정 관세 개시 60일 뒤부터, 보통 7개월·늦어도 8개월(제7조 1항), 잠정 관세 4주 전 당사자 사전 공개(제19a조), 끝 14개월(제6조 9항)
  반덤핑 재심(종료·중간): 보통 12개월·늦어도 15개월(제11조 5항) / 상계관세 조사: 끝 13개월(2016/1037 제11조 9항)
  세이프가드 조사: 공고 8항 '개시일부터 9개월, 예외 때 최대 2개월 연장' / 우회 조사·세이프가드 재심: 계산하지 않음(공고 원문)
개시 공고 본문의 일정 문장(Schedule of the investigation)도 원문 그대로 붙인다. 날짜는 '규정상 시한'이지 발표 예정일이 아니다.

잡는 것: 제목에 Korea가 든 출입 업종 품목의 규정·공고, 그리고 제목에 Korea가 없어도 본문에 출입처 이름이 나온 확정·잠정 관세 규정
(포스코 베트남처럼 출입처 해외 법인이 수출자). 등급 A = 출입처 이름 + 확정·잠정·개시·종료, 또는 한국산 출입 업종 품목의 확정·잠정·개시.
B = 수입 등록·재심 개시·변경·정정 등. 첫 실행은 기준선. 결과는 기자 전용 저장소(eu-trade-defence)로만 — 공개 로그에는 건수만.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))

SCHEMA = "eu_trade_defence/v1"
KST = dt.timezone(dt.timedelta(hours=9))
SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
CELLAR = "https://publications.europa.eu/resource/celex/"
EURLEX = "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:"
UA = {"User-Agent": "Mozilla/5.0 seoul-reporting-radar (reporter research)"}
LOOKBACK_DAYS = 21
BODY_BUDGET = 5          # 한 실행에 받는 본문 수(1~2MB씩)
PAUSE = 2.0
KEEP_DAYS = 400
EVENT_DAYS = 60
MAX_RECORDS = 80
HISTORY_DAYS = 470       # 재심 15개월 + 여유
HISTORY_EVERY_H = 20     # 긴 목록은 하루 한 번
HISTORY_V = 2            # 12-08: 긴 목록에 다른 나라산 출입처 해외 공장 품목도 — 판이 바뀌면 긴 목록을 바로 다시 받는다
SCHEDULE_BUDGET = 2      # 한 실행에 일정 문장을 읽을 개시 공고 수
DONE_KEEP_DAYS = 60
SAFEGUARD = re.compile(r"\bsafeguard", re.I)
KOREA = re.compile(r"\bKorea\b", re.I)
# 출입 업종 품목(철강·비철·전선·전력기기·타이어·자동차·석유화학·정유) — 제목만 보고 본문을 받을지 정한다
# 12-12: 흔한 영어 낱말 속에 든 품목 낱말은 앞 낱말 경계를 둔다 — 'applicable'의 cable로 감열지(heavyweight thermal paper) 종료재심이
# 출입 업종 품목이 됐다(같은 결: entire·retire의 tire, environment의 iron, misleading의 lead, absence의 ABS, template의 plate)
BEAT_PRODUCT = re.compile(
    r"steel|\biron|stainless|\bplate|coil|\btube|pipe|wire rod|rebar|tinplate|tin mill|ferro|electrical steel|grain-oriented|zinc|\blead\b|copper|alumin|"
    r"\bcable|\bwire|transformer|\btyre|\btire|vehicle|\bcar\b|battery|lithium|polyvinyl|PVC|polyethylene|polypropylene|polyethylene terephthalate|\bPET\b|"
    r"acryl|epoxy|styrene|\bABS\b|rubber|glycol|ethylene|propylene|butadiene|phenol|acetone|caprolactam|polycarbonate|polyamide|methyl|alcohol|"
    r"fuel|biodiesel|gasoline|naphtha|solar|silicon|polysilicon", re.I)


def now_kst():
    return dt.datetime.now(KST)


def plain(raw):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))).strip()


def kind_of(title):
    """제목 → (종류, 기본 등급). 순서가 중요하다: 확정 규정 제목에도 'provisional duty'(잠정 관세 확정 징수)·'expiry review'(종료재심 결과)가 들어간다."""
    t = title or ""
    has = lambda rx: re.search(rx, t, re.I) is not None
    if has(r"impending expiry"):
        return "만료 예정 공고", "B"
    # 세이프가드는 원산지 구분 없이 모든 수입(한국산 포함)에 걸린다 — 제목에 Korea가 없어도 출입 업종 품목이면 본다(11-19: 하이브리드차 조사 개시를 못 잡음)
    if SAFEGUARD.search(t) and has(r"notice of initiation|initiation of an?\b"):
        return ("세이프가드 재심 개시", "B") if has(r"review") else ("세이프가드 조사 개시", "A")
    if has(r"notice of initiation|initiation of an?\b"):
        return ("재심·우회 조사 개시", "B") if has(r"review|circumvention") else ("조사 개시", "A")
    # 12-07 운영: 중국산 승용차·경트럭 타이어 확정 상계관세(2026/2650 「… imposing a definitive countervailing duty … and amending Implementing
    # Regulation (EU) 2026/1540 …」)가 뒤쪽 'amending'에 먼저 걸려 '변경·정정'(본문 안 받음)이 됐다 — 본문에 한국타이어 중국 법인이 나오는 규정을
    # 놓쳤고 토요경제가 12-06 「[단독] EU, 한국타이어 개별 심사 요청 불수용…中 생산분 상계관세 23.94% 확정」을 썼다. 제목의 첫 동사가 imposing이면
    # 그 뒤 낱말(definitive·provisional)이 이 규정의 종류다('amending … imposing a definitive'처럼 고치는 규정 제목 속 imposing은 그대로 변경)
    first = re.search(r"\b(imposing|amending|correcting|repealing|terminating|extending|making)\b", t, re.I)
    if first and first.group(1).lower() == "imposing" and not SAFEGUARD.search(t):
        m = re.match(r"imposing\s+(?:an?\s+)?(definitive|provisional)", t[first.start():], re.I)
        if m and m.group(1).lower() == "definitive":
            return ("확정 관세 연장(종료재심 결과)", "A") if has(r"following an expiry review") else ("확정 관세", "A")
        if m:
            return "잠정 관세", "A"
    if has(r"\bcorrecting\b|\bamending\b|corrigendum"):
        return "변경·정정", "B"
    if has(r"subject to registration"):
        return "수입 등록", "B"
    if has(r"\brepealing\b|\bterminating\b|termination of"):
        return "조사 종료·조치 폐지", "A"
    if SAFEGUARD.search(t) and has(r"\bprovisional"):
        return "세이프가드 잠정 조치", "A"
    if SAFEGUARD.search(t) and has(r"\bimposing|\bextending|\bdefinitive"):
        return "세이프가드 조치", "A"
    if has(r"\bdefinitive"):
        return ("확정 관세 연장(종료재심 결과)", "A") if has(r"following an expiry review") else ("확정 관세", "A")
    if has(r"\bprovisional"):
        return "잠정 관세", "A"
    if has(r"review|circumvention"):
        return "재심·우회 조사", "B"
    return "고시", "B"


# 종류 규칙 판 — 바꾸면 올린다(올리면 지난 21일 목록에서 새 규칙으로 본문을 받아야 하는 문서를 한 번 더 본다). 2: 12-07 첫 동사 imposing
KIND_RULES = 2


def wanted(d):
    """본문을 받을 문서: 한국산 출입 업종 품목, 출입 업종 품목의 확정·잠정 관세(출입처 해외 법인이 수출자일 수 있다), 만료 예정 공고, 출입 업종 세이프가드."""
    kind, _ = kind_of(d["title"])
    korea = bool(KOREA.search(d["title"]))
    beat_product = bool(BEAT_PRODUCT.search(d["title"]))
    sg_beat = bool(SAFEGUARD.search(d["title"])) and beat_product
    return (korea and beat_product) or (beat_product and kind in ("확정 관세", "잠정 관세", "확정 관세 연장(종료재심 결과)")) or kind == "만료 예정 공고" or sg_beat


def number_of(title, celex):
    m = re.search(r"\((?:EU|Euratom)\)\s*(?:No\s*)?(\d{4}/\d{1,5})", title or "")
    return m.group(1) if m else celex


def product_of(title):
    m = re.search(r"imports? of (?:certain )?(.+?)(?:,?\s+originating in|$)", title or "", re.I)
    return (m.group(1) if m else "").strip(" ,")[:100]


def companies_in(text):
    from tra_file_watch import companies_in as ci
    return ci(text)


def query(since):
    return f"""PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>
SELECT DISTINCT ?celex ?date ?title WHERE {{
 ?work cdm:resource_legal_id_celex ?celex ; cdm:work_date_document ?date .
 ?expr cdm:expression_belongs_to_work ?work ; cdm:expression_title ?title ;
       cdm:expression_uses_language <http://publications.europa.eu/resource/authority/language/ENG> .
 FILTER(?date >= "{since}"^^<http://www.w3.org/2001/XMLSchema#date>)
 FILTER(REGEX(?title, "anti-dumping|countervailing|anti-subsidy|safeguard", "i"))
}} ORDER BY DESC(?date) LIMIT 200"""


def list_docs(get, since, limit=200):
    r = get(SPARQL, params={"query": query(since).replace("LIMIT 200", f"LIMIT {limit}"), "format": "application/sparql-results+json"}, headers=UA, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    out = {}
    for b in r.json()["results"]["bindings"]:
        celex = b["celex"]["value"]
        # 3…=규정·결정(L), 5…=C 시리즈 공고. 0…(통합본)·6…(법원 판결)은 뺀다
        if not re.match(r"^[35]\d{4}", celex):
            continue
        out.setdefault(celex, {"celex": celex, "date": b["date"]["value"][:10], "title": plain(b["title"]["value"])[:400]})
    return list(out.values())


def article1(text):
    """제1조(관세 표) — 본문 결정부('HAS ADOPTED THIS REGULATION:') 뒤 'Article 1'부터 'Article 2' 전까지. 없으면 ''.
    (전문(前文)에도 'Article 1(4) of the basic Regulation' 같은 인용이 많아 결정부부터 찾는다 — 탐침 20)"""
    m = re.search(r"HAS ADOPTED TH(?:IS|E PRESENT) (?:REGULATION|DECISION)\s*:?(.*)", text, re.S)
    part = m.group(1) if m else ""
    m = re.search(r"\bArticle 1\b(.{0,30000}?)\bArticle 2\b", part, re.S)
    return m.group(1) if m else part[:30000]


def rates_for(text, names):
    """제1조 표에서 출입처 이름 뒤 첫 세율 — [{company, exporter, rate, code}]. EU 영어 본문 표는 '%' 없이 쉼표 소수와 TARIC 추가 코드
    ('Vietnam POSCO VIETNAM CO., LTD 16,0 88GO' — 탐침 20). 본문 문장에는 '16,0 %'처럼 쓴다."""
    from trade_remedy_watch import BEAT_NAMES
    art = article1(text)
    out = []
    for name, rx in BEAT_NAMES:
        if name not in names:
            continue
        for m in re.finditer(rx, art, re.I):
            tail = art[m.end(): m.end() + 160]
            r = re.search(r"(\d{1,3}(?:[.,]\d{1,2})?)\s+([0-9A-Z]{4})\b(?!\s*(?:mm|kg|tonnes))", tail) or re.search(r"(\d{1,3}(?:[.,]\d{1,2})?)\s?%()", tail)
            if r:
                exporter = (art[m.start(): m.end()] + tail[:r.start()]).strip(" ,;:")[:70]
                out.append({"company": name, "exporter": exporter, "rate": r.group(1).replace(",", ".") + "%", "code": r.group(2) or None})
                break
    return out[:6]


def snippets(text, names, limit=2, cap=260):
    from trade_remedy_watch import BEAT_NAMES
    want = [rx for n, rx in BEAT_NAMES if n in names]
    out = []
    for s in re.split(r"(?<=[.;])\s+(?=[A-Z(])", text):
        if 40 <= len(s) <= 1200 and any(re.search(rx, s, re.I) for rx in want):
            out.append(s[:cap] + (" …" if len(s) > cap else ""))
        if len(out) >= limit:
            break
    return out


def read_html(get, celex):
    r = get(CELLAR + celex, headers={**UA, "Accept": "application/xhtml+xml, text/html", "Accept-Language": "eng"}, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    return r.text


def read_body(get, celex):
    return plain(read_html(get, celex))


def expiry_rows(raw, limit=4):
    """만료 예정 공고 표에서 한국이 든 줄 — (품목, 원산지, 조치, 만료일, 우회 확대 여부). 11-22 운영: 52026XC06045가 '본문에 출입처 이름 없음(한국산 품목)'으로만
    떠 무슨 품목인지 원문을 열어야 했다(표의 한국 줄은 중국산 실리콘 — 한국·대만은 우회 수출 확대 적용). 표 칸은 품목·원산지·조치·참조 규정·만료일 차례."""
    out = []
    for tr in re.findall(r"<tr\b.*?</tr>", raw or "", re.S | re.I):
        # 칸 안 문단(나라 이름마다 <p>)은 '; '로 잇는다 — 그냥 지우면 'China Republic of Korea Taiwan'으로 붙는다
        cells = ["; ".join(t for t in (plain(x) for x in re.split(r"</p>|<br\s*/?>", c, flags=re.I)) if t)
                 for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
        if len(cells) < 5 or not any(KOREA.search(c) for c in cells[:2]):
            continue
        m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", cells[4])
        out.append({"product": cells[0][:120], "countries": cells[1][:160], "measure": cells[2][:60],
                    "expiry": f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else cells[4][:30],
                    # 참조 규정에 'consigned from … Korea'(우회 수출 확대 적용)면 한국산 원산지 조치가 아니다
                    "consigned": bool(re.search(r"consigned from[^.;]{0,60}\bKorea\b", cells[3], re.I))})
        if len(out) >= limit:
            break
    return out


def expiry_consigned_only(rec):
    """만료 예정 공고의 한국 줄이 전부 우회 확대 적용('consigned from … Korea')이고 출입처 이름도 없으면 참고(C) —
    11-22 운영: 52026XC06045(중국산 실리콘, 한국·대만 경유 확대)가 B로 떠 단독 데스크 후보에 올랐다. 한국산 원산지 조치가 아니다."""
    rows = rec.get("expiryRows") or []
    return rec.get("kind") == "만료 예정 공고" and bool(rows) and all(r.get("consigned") for r in rows) and not rec.get("companies")


def expiry_note(rows):
    def one(r):
        via = " — 참조 규정에 'consigned from … Korea'(다른 나라산 조치를 한국 경유 수출에 확대 적용)" if r.get("consigned") else ""
        return f"{r['product']}(원산지 {r['countries']} · {r['measure']}) 만료 {r['expiry']}{via}"
    tail = " · 한국 줄이 모두 우회 확대 적용이라 참고(C) — 한국산 원산지 조치 아님" if rows and all(r.get("consigned") for r in rows) else ""
    return (" · 표에서 한국이 든 줄: " + " / ".join(one(r) for r in rows)
            + " — 종료재심 요청은 만료 3개월 전까지(EU 생산자 측, 공고 본문). 요청이 없으면 만료" + tail)


def record_of(d, body, stamp, raw=None):
    kind, tier = kind_of(d["title"])
    korea = bool(KOREA.search(d["title"]))
    names = companies_in(body) if body is not None else []
    rec = {"id": f"euoj:{d['celex']}", "celex": d["celex"], "number": number_of(d["title"], d["celex"]), "date": d["date"], "title": d["title"],
           "product": product_of(d["title"]), "kind": kind, "korea": korea, "companies": names, "url": EURLEX + d["celex"], "firstSeen": stamp}
    if body is not None:
        rec["chars"] = len(body)
        rec["koreaMentions"] = len(KOREA.findall(body))
        rec["rates"] = rates_for(body, names) if names else []
        rec["snippets"] = snippets(body, names) if names else []
        if kind == "만료 예정 공고" and raw is not None:
            rec["expiryRows"] = expiry_rows(raw)
    else:
        rec["note"] = "본문 미읽음(실행 한도) — 원문 열기"
    beat_product = bool(BEAT_PRODUCT.search(d["title"]))
    if SAFEGUARD.search(d["title"]) and beat_product:
        rec["safeguard"] = True
    if names and tier == "A":
        rec["tier"] = "A"
    elif expiry_consigned_only(rec):
        rec["tier"] = "C"
    elif rec.get("safeguard") and kind in ("세이프가드 조사 개시", "세이프가드 잠정 조치", "세이프가드 조치"):
        rec["tier"] = "A"
    elif korea and beat_product and kind in ("확정 관세", "잠정 관세", "조사 개시", "확정 관세 연장(종료재심 결과)", "조사 종료·조치 폐지"):
        rec["tier"] = "A"
    else:
        rec["tier"] = "B"
    return rec


def event_of(rec, stamp):
    rates = " · ".join(f"{r['exporter']} {r['rate']}" + (f"({r['code']})" if r.get("code") else "") for r in rec.get("rates") or [])
    text = (f"EU 관보 무역구제 — {rec['kind']}: {rec['number']} 「{rec['title'][:240]}」({rec['date']})"
            + (f" · 본문에 출입처 {'·'.join(rec['companies'])}" if rec.get("companies")
               else " · 세이프가드 — 원산지 구분 없이 모든 수입(한국산 포함) 대상, 나라별 예외·쿼터는 원문" if rec.get("safeguard") and not rec.get("korea")
               else expiry_note(rec["expiryRows"]) if rec.get("expiryRows")
               else " · 본문에 출입처 이름 없음(한국산 품목)")
            + (f" · 제1조 세율 {rates}" if rates else "")
            + (f" · 본문 대목 「{rec['snippets'][0]}」" if rec.get("snippets") else "")
            + (f" · {rec['note']}" if rec.get("note") else "")
            + " (EU 집행위원회 시행규정·공고 — 세율·대상 업체는 본문 제1조 표로. 출입처 해외 법인이 수출자로 나온 것은 그 나라산 조치)")
    return {"id": rec["id"], "kind": f"EU 관보 무역구제({rec['kind']})", "tier": rec["tier"], "company": "·".join(rec.get("companies") or []),
            "companies": rec.get("companies") or [], "product": rec.get("product"), "number": rec.get("number"), "date": rec.get("date"),
            "korea": rec.get("korea"), **({"safeguard": True} if rec.get("safeguard") else {}), "url": rec["url"], "text": text, "detectedAt": stamp}


# ── 판정 일정(진행 사건) ──────────────────────────────────────────────
def add_months(day, n):
    y, m = divmod(day.month - 1 + n, 12)
    y, m = day.year + y, m + 1
    last = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(y, m, min(day.day, last))


def norm_product(p):
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"\(.*?\)", " ", (p or "").lower())).replace("certain ", "").strip()


def proc_type(title):
    """개시 공고 제목 → (갈래, 한국어). 개시 공고가 아니면 None."""
    t = title or ""
    if not re.search(r"^notice of initiation", t, re.I):
        return None                      # 'Notice amending the notice of initiation …' 등은 사건이 아니다
    if SAFEGUARD.search(t):
        return ("sgr", "세이프가드 재심") if re.search(r"review", t, re.I) else ("sg", "세이프가드 조사")
    if re.search(r"circumvention", t, re.I):
        return "circ", "우회 조사"
    if re.search(r"expiry review", t, re.I):
        return "er", "종료재심"
    if re.search(r"review", t, re.I):
        return "ir", "재심"
    if re.search(r"anti-subsidy|countervailing", t, re.I):
        return "as", "상계관세 조사"
    return "ad", "반덤핑 조사"


def deadlines(kind, start):
    d = dt.date.fromisoformat(start)
    iso = lambda x: x.isoformat()
    if kind == "ad":
        p7, p8 = add_months(d, 7), add_months(d, 8)
        return [{"key": "pre", "label": "잠정 관세 사전 공개(보통 시점 — 잠정 관세 4주 전 당사자에게)", "date": iso(p7 - dt.timedelta(days=28)), "basis": "기본규정 제19a조(4주)·제7조 1항(보통 7개월)"},
                {"key": "prov", "label": "잠정 관세 보통 시한(7개월)", "date": iso(p7), "basis": "기본규정 제7조 1항"},
                {"key": "provMax", "label": "잠정 관세 최종 시한(8개월)", "date": iso(p8), "basis": "기본규정 제7조 1항"},
                {"key": "final", "label": "조사 종료 시한(14개월)", "date": iso(add_months(d, 14)), "basis": "기본규정 제6조 9항"}]
    if kind in ("er", "ir"):
        return [{"key": "final", "label": "재심 보통 종료(12개월)", "date": iso(add_months(d, 12)), "basis": "기본규정 제11조 5항"},
                {"key": "finalMax", "label": "재심 종료 시한(15개월)", "date": iso(add_months(d, 15)), "basis": "기본규정 제11조 5항"}]
    if kind == "as":
        return [{"key": "final", "label": "조사 종료 시한(13개월)", "date": iso(add_months(d, 13)), "basis": "상계관세 기본규정 2016/1037 제11조 9항"}]
    if kind == "sg":
        return [{"key": "final", "label": "조치 결정 시한(9개월)", "date": iso(add_months(d, 9)), "basis": "개시 공고 8항(예외 때 최대 2개월 연장 — 연장하면 관보 공고)"},
                {"key": "finalMax", "label": "연장 때 최대(11개월)", "date": iso(add_months(d, 11)), "basis": "개시 공고 8항"}]
    return []


# 세이프가드 재심(11-30): 규정에 정한 기한이 없어 '다음 시한'이 비었다 — 11-13 개시 ferro-alloying elements 재심 공고는
# 'The Commission will normally conclude the review investigation within 6 months of the date of publication'이라 적었다.
# 개시 공고 문장(읽어 둔 일정 문장)에 적힌 달 수로만 계산한다(문장이 없으면 비움)
WORD_MONTHS = {"three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}


def review_deadline(kind, start, schedule):
    if kind != "sgr":
        return []
    for sent in schedule or []:
        m = re.search(r"conclude the review(?: investigation)? within (\d{1,2}|[a-z]+) months", str(sent), re.I)
        n = (int(m.group(1)) if m.group(1).isdigit() else WORD_MONTHS.get(m.group(1).lower())) if m else None
        if n:
            return [{"key": "final", "label": f"보통 종료({n}개월 — 개시 공고 문장)", "date": add_months(dt.date.fromisoformat(start), n).isoformat(),
                     "basis": "개시 공고('normally conclude the review investigation within … months' — 보통 시점, 시한 아님)"}]
    return []


def step_kind(title):
    k, _ = kind_of(title)
    if k in ("수입 등록",):
        return "registration", k
    if k in ("잠정 관세", "세이프가드 잠정 조치"):
        return "provisional", k
    if k in ("확정 관세", "확정 관세 연장(종료재심 결과)", "조사 종료·조치 폐지", "세이프가드 조치"):
        return "done", k
    return None, k


# 12-08: 다른 나라산 신규 조사(반덤핑·상계관세 개시)도 출입처 해외 공장이 만드는 품목이면 일정에 — 12-04 관보 중국산 승용차 타이어 상계관세 확정
# (한국타이어 중국 공장)을 출판청 적재가 멈춰 못 봤고, 11-13 베트남 등 냉연 반덤핑 확정(포스코 베트남 16%)은 경쟁지가 썼다. 시한을 미리 보인다.
# 12-08 둘째: 'steel'만 보면 강철 선반·용접 철망·규소망간 강선(중국산) 같은 하공정 제품이 들어왔다 — 출입처가 해외 공장에서 만드는 품목만
# (타이어, 열연·냉연·도금·주석도금·전기강판·스테인리스 판재 — 포스코 베트남·인도네시아·인도·태국·멕시코, 태양광·폴리실리콘 — 한화큐셀·OCI테라서스 말레이시아, 전력 케이블)
THIRD_PRODUCT = re.compile(r"\btyre|\btire|flat[- ]rolled|flat products|hot[- ]rolled|cold[- ]rolled|coated steel|galvani[sz]ed|organic[- ]coated|tinplate|tin mill|"
                           r"electrical steel|grain[- ]oriented|stainless steel (?:flat|cold|hot)|solar|photovoltaic|polysilicon|power cables?", re.I)
ORIGINS = [("중국", r"China"), ("베트남", r"Viet ?Nam"), ("인도", r"\bIndia\b"), ("인도네시아", r"Indonesia"), ("튀르키예", r"T[üu]rkiye|Turkey"),
           ("일본", r"\bJapan\b"), ("대만", r"Taiwan"), ("말레이시아", r"Malaysia"), ("태국", r"Thailand"), ("이집트", r"Egypt"), ("멕시코", r"Mexic"),
           ("브라질", r"Brazil"), ("러시아", r"Russia"), ("우크라이나", r"Ukraine"), ("사우디", r"Saudi"), ("UAE", r"United Arab Emirates")]


def origins_of(title):
    part = re.split(r"originating in", title or "", flags=re.I)
    return {ko for ko, rx in ORIGINS if re.search(rx, part[-1] if len(part) > 1 else "", re.I)}


def sparql_rows(get, q, sleep):
    """SPARQL 결과 줄 — 5xx·연결 끊김(예외)은 RETRY_WAIT 뒤 한 번 더(12-08: CBAM 목록이 'HTTPSConnectionPool(host=…'로 감시 일부 실패)."""
    for attempt in (0, 1):
        try:
            r = get(SPARQL, params={"query": q, "format": "application/sparql-results+json"}, headers=UA, timeout=180)
        except Exception as e:  # noqa: BLE001
            if attempt == 0:
                sleep(RETRY_WAIT)
                continue
            raise RuntimeError(type(e).__name__) from None
        if r.status_code >= 500 and attempt == 0:
            sleep(RETRY_WAIT)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        return r.json()["results"]["bindings"]
    raise RuntimeError("응답 없음")


# ── EU 집행위 무역총국 소식(12-08) ────────────────────────────────────
# 출판청(Cellar) 관보 적재가 12-04부터 멈춰 12-04 관보 규정을 못 봤다. 무역총국 소식 화면(policy.trade.ec.europa.eu/news_en, robots.txt는
# 소식을 막지 않음)은 확정·잠정 관세·세이프가드·조사 개시를 그날 영어로 알린다(12-04 「Commission imposes duties on unfairly subsidised imports
# of lightweight thermal paper」, 11-24 하이브리드차 세이프가드 잠정 쿼터, 11-16 냉연 반덤핑 확정). 첫 화면(최근 10건) 하나만 읽는다.
# 무역구제 낱말이 든 소식 가운데 출입 업종 품목·한국이 든 것은 B, 나머지는 C. 첫 실행은 기준선. 관보 규정 본문·세율은 따로(이 소식은 요약).
DG_NEWS = "https://policy.trade.ec.europa.eu/news_en"
DG_SITE = "https://policy.trade.ec.europa.eu"
DG_TD = re.compile(r"anti-dumping|dumped|countervailing|anti-subsidy|subsidised|subsidized|safeguard|import quotas?|duties on|trade defence", re.I)
DG_MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], 1)}
DATE_TXT = re.compile(r"\b(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (20\d{2})\b")


def dg_items(html_text):
    """무역총국 소식 첫 화면 → [{url, title, date, type, summary}] — 'news/…' 링크마다 앞쪽 가장 가까운 날짜·종류와 뒤쪽 첫 문단."""
    out, seen = [], set()
    for m in re.finditer(r'<a\b[^>]*href="((?:https://policy\.trade\.ec\.europa\.eu)?/news/[^"#?]+)"[^>]*>(.*?)</a>', html_text or "", re.S | re.I):
        href = m.group(1) if m.group(1).startswith("http") else DG_SITE + m.group(1)
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        if href in seen or len(title) < 15:
            continue
        before = re.sub(r"<[^>]+>", " ", html_text[max(0, m.start() - 1500):m.start()])
        after = html_text[m.end():m.end() + 2000]
        dates = DATE_TXT.findall(before)
        if not dates:
            continue                       # 날짜 없는 링크(메뉴·관련 글)는 목록 항목이 아니다
        d, mo, y = dates[-1]
        kinds = re.findall(r"(News article|Press release|News announcement|Statement|Speech|General publications|Supplementary information)", before)
        para = re.search(r"<p[^>]*>(.*?)</p>", after, re.S | re.I)
        summary = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", para.group(1)))).strip() if para else ""
        seen.add(href)
        out.append({"url": href, "title": title[:300], "date": f"{y}-{DG_MONTHS[mo]:02d}-{int(d):02d}", "type": kinds[-1] if kinds else "",
                    "summary": summary[:400]})
    return out


def dg_product(title):
    """소식 제목의 품목 — 'imports of X', 없으면 'duties/quotas/measures on X'(11-24 「…provisional import quotas on hybrid passenger vehicles」)."""
    t = title or ""
    m = (re.search(r"imports? (?:into the EU )?of (.+?)(?: from | originating |$)", t, re.I)
         or re.search(r"(?:duties|quotas?|measures?|tariffs?|investigations?|safeguards?|review) (?:on|into|concerning|of) (?:imports? of )?(.+?)(?: from | originating |$)", t, re.I))
    return re.sub(r"^(?:certain|unfairly subsidised|dumped)\s+", "", m.group(1).strip(), flags=re.I)[:160] if m else ""


DG_FRESH_DAYS = 14     # AGENTS.md: 새 감시 첫 실행도 자기 날짜가 지난 14일 안이면 새 항목(12-01 EU 기업결합 교훈)
DG_SAME_DAYS = 10      # 소식 날짜와 관보 문서 날짜(채택일)가 이 안이고 품목 낱말이 겹치면 같은 조치로 본다
DG_GENERIC = {"steel", "products", "product", "flat", "rolled", "certain", "new", "the", "and", "for", "from", "with", "other", "than", "kind", "used",
              "made", "type", "types", "imports", "import", "originating", "transport", "persons", "not", "whether", "its", "parts", "thereof"}


def dg_words(s):
    return {w for w in re.findall(r"[a-z]+", (s or "").lower()) if len(w) > 2}


def dg_same_doc(product, date, docs):
    """이번 실행 출판청 21일 목록에 같은 조치 문서(품목 낱말 2개 이상·흔한 낱말 아닌 것 하나 이상 겹침, 날짜 ±DG_SAME_DAYS)가 있으면 그 문서."""
    a = dg_words(product)
    try:
        d0 = dt.date.fromisoformat(str(date)[:10])
    except ValueError:
        return None
    for d in docs or []:
        try:
            dd = dt.date.fromisoformat(str(d.get("date") or "")[:10])
        except ValueError:
            continue
        common = a & dg_words(product_of(d.get("title")) or d.get("title"))
        if abs((dd - d0).days) <= DG_SAME_DAYS and len(common) >= 2 and common - DG_GENERIC:
            return d
    return None


def dg_origins(text):
    """소식 요약의 'from …' 뒤 나라 — 한국산이 아닌 조치인지 보이려고."""
    part = re.split(r"\bfrom\b", text or "", flags=re.I)
    return [ko for ko, rx in ORIGINS if len(part) > 1 and re.search(rx, part[-1], re.I)]


def dg_news_run(get, now, prev, stamp, docs=()):
    """(소식 목록 — 무역구제 낱말 든 것, 새 소식 이벤트, 오류). docs: 이번 실행 출판청 21일 목록(같은 조치를 관보로 이미 봤으면 C)."""
    first = "dgNews" not in (prev or {})
    fresh_from = (now.date() - dt.timedelta(days=DG_FRESH_DAYS)).isoformat()
    old = {x["url"]: x for x in (prev or {}).get("dgNews") or [] if isinstance(x, dict) and x.get("url")}
    try:
        r = get(DG_NEWS, headers=UA, timeout=40)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        items = dg_items(r.text)
    except Exception as e:  # noqa: BLE001
        return list(old.values()), [], f"집행위 소식 {type(e).__name__ if not str(e).startswith('HTTP') else str(e)}"
    if not items:
        return list(old.values()), [], "집행위 소식 목록 꼴 아님(링크·날짜를 못 읽음)"
    events = []
    for it in items:
        if not DG_TD.search(f"{it['title']} {it['summary']}") or it["url"] in old:
            continue
        both = f"{it['title']} {it['summary']}"
        korea, sg = bool(KOREA.search(both)), bool(SAFEGUARD.search(both))
        # 출입 업종: 세이프가드(모든 나라산, 한국 포함)는 넓은 품목 낱말, 다른 나라산 관세는 출입처 해외 공장 품목만(#1553과 같은 기준)
        beat = bool(BEAT_PRODUCT.search(both)) if (korea or sg) else bool(THIRD_PRODUCT.search(both))
        product = dg_product(it["title"])
        same = dg_same_doc(product, it["date"], docs)
        origins = [] if korea or sg else dg_origins(it["summary"] or it["title"])
        base = first and it["date"] < fresh_from
        rec = {**it, "korea": korea, "beat": beat, "safeguard": sg, "product": product, "firstSeen": stamp, "baseline": base,
               **({"origins": origins} if origins else {}), **({"oj": same["celex"]} if same else {})}
        old[it["url"]] = rec
        if base:
            continue
        note = (f" · 관보 문서 {number_of(same['title'], same['celex'])}로 출판청 목록에 이미 들어옴(관보 감시가 본문을 봄)" if same
                else " · 세이프가드 — 원산지 구분 없이 모든 수입(한국산 포함)" if sg
                else f" · 다른 나라산({'·'.join(origins)}) — 한국산 조치 아님, 출입처 해외 공장이 수출자인지는 관보 본문" if origins and not korea else "")
        events.append({"id": "eunews:" + it["url"].rsplit("/", 1)[-1][:120], "kind": "EU 집행위 무역 소식", "tier": "B" if (korea or beat) and not same else "C",
                       "company": "", "companies": [], "product": product, "korea": korea, **({"safeguard": True} if sg else {}),
                       "date": it["date"], "url": it["url"], "detectedAt": stamp,
                       "text": f"EU 집행위 무역총국 소식({it['type'] or '소식'} {it['date']}): 「{it['title']}」" + (f" — {it['summary'][:240]}" if it["summary"] else "")
                               + note + " (관보 규정 본문·업체별 세율은 관보 원문 — 출판청 적재가 늦으면 이 소식이 먼저)"})
    keep_from = (now.date() - dt.timedelta(days=60)).isoformat()
    kept = sorted((x for x in old.values() if (x.get("date") or "") >= keep_from), key=lambda x: (x.get("date") or "", x["url"]), reverse=True)[:40]
    return kept, events, None


def keep_history(title):
    """긴 목록(판정 일정)에 남길 문서 — 제목에 한국, 세이프가드, 또는 출입처 해외 공장 품목의 다른 나라산(원산지가 적힌) 문서(12-08)."""
    return bool(KOREA.search(title or "") or SAFEGUARD.search(title or "") or (THIRD_PRODUCT.search(title or "") and origins_of(title)))


def proceedings(rows, prev_procs, now):
    """개시 공고(제목에 Korea, 또는 출입 업종 품목 세이프가드, 또는 출입처 해외 공장 품목의 다른 나라산 신규 조사) → 진행 사건. rows: [{celex, date, title}]"""
    old = {p["celex"]: p for p in prev_procs or [] if isinstance(p, dict) and p.get("celex")}
    out = []
    for d in sorted(rows, key=lambda r: r["date"]):
        pt = proc_type(d["title"])
        if not pt:
            continue
        korea = bool(KOREA.search(d["title"]))
        beat = bool(BEAT_PRODUCT.search(d["title"]))
        origin = origins_of(d["title"])
        third = not korea and pt[0] in ("ad", "as") and bool(THIRD_PRODUCT.search(d["title"])) and bool(origin)
        if not (korea or third or (pt[0] in ("sg", "sgr") and beat)):
            continue
        prod = product_of(d["title"])
        key = norm_product(prod)
        steps = []
        for r in rows:
            if r["date"] < d["date"] or r["celex"] == d["celex"] or r["title"].lower().startswith("notice"):
                continue
            rk = norm_product(product_of(r["title"]))
            if not key or not rk or not (key in rk or rk in key):
                continue
            if korea and not KOREA.search(r["title"]):
                continue
            if third and not (origins_of(r["title"]) & origin):
                continue                  # 같은 품목이라도 다른 나라산 사건 규정은 붙이지 않는다
            if pt[0] in ("sg", "sgr") and not SAFEGUARD.search(r["title"]):
                continue
            if pt[0] not in ("sg", "sgr") and SAFEGUARD.search(r["title"]):
                continue
            if pt[0] == "er" and kind_of(r["title"])[0] == "확정 관세":
                continue                  # 종료재심은 '종료재심 결과' 확정·폐지만
            if pt[0] in ("ad", "as") and kind_of(r["title"])[0] == "확정 관세 연장(종료재심 결과)":
                continue
            sk, ko = step_kind(r["title"])
            if sk:
                steps.append({"date": r["date"], "celex": r["celex"], "number": number_of(r["title"], r["celex"]), "kind": ko, "step": sk, "url": EURLEX + r["celex"]})
        steps.sort(key=lambda x: x["date"])
        stage = "done" if any(x["step"] == "done" for x in steps) else "provisional" if any(x["step"] == "provisional" for x in steps) else "open"
        last = steps[-1]["date"] if steps else d["date"]
        if stage == "done" and last < (now.date() - dt.timedelta(days=DONE_KEEP_DAYS)).isoformat():
            continue
        prev = old.get(d["celex"]) or {}
        dl = deadlines(pt[0], d["date"]) or review_deadline(pt[0], d["date"], prev.get("schedule"))
        if stage == "provisional":
            dl = [x for x in dl if x["key"] not in ("pre", "prov", "provMax")]
        out.append({"id": f"euproc:{d['celex']}", "celex": d["celex"], "date": d["date"], "title": d["title"][:400], "product": prod, "type": pt[0], "typeKo": pt[1],
                    "korea": korea, "beat": beat, **({"third": True, "origins": sorted(origin)} if third else {}), "stage": stage, "steps": steps[-4:], "deadlines": [] if stage == "done" else dl,
                    "schedule": prev.get("schedule"), **({"scheduleError": prev["scheduleError"]} if prev.get("scheduleError") else {}),
                    "url": EURLEX + d["celex"]})
    return out


def schedule_quote(text):
    """개시 공고 본문의 일정 문장(원문 그대로, 최대 3개). 'Schedule of the investigation' 절, 없으면 'months'가 든 기한 문장."""
    m = re.search(r"schedule of the (?:investigation|review|proceeding)(.{0,2500})", text, re.I | re.S)
    part = m.group(1) if m else text
    out = []
    for sent in re.split(r"(?<=[.;])\s+(?=[A-Z(])", part):
        if re.search(r"\b(?:\d+|nine|seven|eight|twelve|thirteen|fourteen|fifteen) months?\b|\b(?:4|four|3|three) weeks\b|\b200 days", sent, re.I) and 30 <= len(sent) <= 900:
            # 12-12: 문장 끝에 다음 절 번호가 붙어 나왔다("… shall not exceed 200 days. 9.", "… Official Journal of the European Union . 7.")
            sent = re.sub(r"(?<=\.)\s+\d{1,2}\.$", "", sent.strip())
            out.append(sent[:420] + (" …" if len(sent) > 420 else ""))
        if len(out) >= 3:
            break
    return out


# ── EU 기업결합(11-21) ─────────────────────────────────────────────
# 경쟁지 11-14 [단독] '포스코·JSW 인도 합작제철소, EU 기업결합 승인'은 EU 관보 공고였다 — 사전 신고(10-30, 52026M12449)와
# 승인 결정(11-12, 32026M12449)이 같은 출판청 목록에 있었다. 탐침(11-21): 5월 뒤 'concentration' 제목 592건(사전 신고 212·이의 없음 177·결정·철회).
# 제목의 당사자('Case M.12449 – POSCO / JSW / SAFFRON / PMH')에 출입처 영문 이름이 있을 때만. 계열사는 뺀다(POSCO FLOW·POSCO International 등,
# 'TMUS / KIA / I3 BROADBAND'의 KIA는 기아가 아니다 — 기아는 KIA CORPORATION·KIA MOTORS만).
MERGER_DAYS = 30
MERGER_NAMES = [
    ("포스코", r"\bPOSCO\b(?!\s*(?:INTERNATIONAL|FUTURE|E&C|DX|FLOW|HOLDINGS|A&C|M-TECH|WIDE|ICT|ENERGY|STEELEON|MOBILITY))"),
    ("포스코홀딩스", r"POSCO HOLDINGS"), ("현대차", r"HYUNDAI MOTOR"), ("기아", r"\bKIA (?:CORPORATION|MOTORS|CORP)\b"), ("현대모비스", r"HYUNDAI MOBIS"),
    ("현대위아", r"HYUNDAI WIA"), ("HL만도", r"\bHL MANDO\b|\bMANDO CORP"), ("현대제철", r"HYUNDAI STEEL"), ("동국제강", r"DONGKUK STEEL"),
    ("동국씨엠", r"DONGKUK (?:CM|COATED)"), ("세아제강", r"SEAH STEEL(?! HOLDINGS)"), ("세아홀딩스", r"SEAH (?:STEEL )?HOLDINGS"), ("KG스틸", r"\bKG STEEL"),
    ("고려아연", r"KOREA ZINC"), ("영풍", r"YOUNG ?POONG"), ("한국타이어", r"HANKOOK TIRE|HANKOOK & COMPANY"), ("넥센타이어", r"NEXEN TIRE"),
    ("금호타이어", r"KUMHO TIRE"), ("HD현대일렉트릭", r"HD HYUNDAI ELECTRIC"), ("LS일렉트릭", r"LS ELECTRIC"), ("LS전선", r"LS CABLE"),
    ("대한전선", r"TAIHAN"), ("LS MnM", r"LS MNM"), ("두산에너빌리티", r"DOOSAN ENERBILITY"), ("GS칼텍스", r"GS CALTEX"),
    ("한화솔루션", r"HANWHA SOLUTIONS|HANWHA Q ?CELLS|\bQCELLS\b"), ("OCI", r"\bOCI (?:HOLDINGS|COMPANY|CO)\b"), ("LG화학", r"\bLG CHEM"),
    ("롯데케미칼", r"LOTTE CHEMICAL(?!\s*TITAN)"), ("금호석유화학", r"KUMHO PETROCHEMICAL"), ("S-OIL", r"\bS-OIL\b"), ("SK이노베이션", r"SK INNOVATION"),
    ("HD현대오일뱅크", r"HYUNDAI OILBANK"), ("태광", r"TAEKWANG"), ("DL케미칼", r"DL CHEMICAL"), ("동성케미칼", r"DONGSUNG CHEMICAL"),
    # 12-20 기자 명시: 솔루스첨단소재 — 전지박 자회사 Volta Energy Solutions(룩셈부르크·헝가리·캐나다, 2026.09 분기보고서 주요 종속회사)도 당사자로
    ("솔루스첨단소재", r"SOLUS ADVANCED MATERIALS|VOLTA ENERGY SOLUTIONS"),
]


def merger_query(since):
    return query(since).replace('"anti-dumping|countervailing|anti-subsidy|safeguard"', '"concentration"').replace("LIMIT 200", "LIMIT 400")


def merger_kind(title):
    t = title or ""
    if re.search(r"Prior notification", t, re.I):
        return "사전 신고", "notified"
    if re.search(r"Withdrawal of notification", t, re.I):
        return "신고 철회", "withdrawn"
    if re.search(r"incompatible|prohibit", t, re.I):
        return "불허", "prohibited"
    if re.search(r"initiation of proceedings|open(?:ing)? proceedings|Article 6\(1\)\(c\)", t, re.I):
        return "2단계 심사 개시", "phase2"
    if re.search(r"Non-opposition|declaring a concentration to be compatible", t, re.I):
        return "승인(이의 없음)", "cleared"
    return None, None


def merger_parts(title):
    """'(Case M.12449 – POSCO / JSW / SAFFRON / PMH)' → ('M.12449', 'POSCO / JSW / SAFFRON / PMH'). 못 읽으면 (None, '')."""
    m = re.search(r"Case (?:No\s*)?(?:COMP/)?(M\.\d{4,6})\s*[–—-]\s*([^)]{2,200})\)", title or "")
    return (m.group(1), re.sub(r"\s+", " ", m.group(2)).strip()) if m else (None, "")


def merger_names(parties):
    return [ko for ko, rx in MERGER_NAMES if re.search(rx, parties or "", re.I)]


# 사전 신고 공고 본문(11-21 탐침: publications.europa.eu/resource/celex/52026M12609, 영어 XHTML 10KB) — '1. On 10 November 2026, the Commission received
# notification …'·당사자 줄('— Certares Management LLC (‘Certares Management’, US),')·거래 문장(… will acquire within the meaning of Article 3(1)(b) …)·
# '2. The business activities …'·'Observations must reach the Commission not later than 10 days following the date of this publication'.
# 포스코 건(M.12449)은 10-19 접수 → 10-30 관보 → 11-12 승인 → 11-14 경쟁지 단독. 제목만으로는 거래가 무엇인지 몰라 기사 판단을 못 한다.
# 'TMUS / KIA …'처럼 이름만 같은 회사를 거르려고 본문에 Korea가 있는지도 본다(탐침: 기아로 잡힌 M.12477 본문에 Korea 없음).
MERGER_BODY_BUDGET = 3
FACTS_VERSION = 2        # 본문 읽는 규칙을 바꾸면 올린다 — 예전 판으로 읽은 사전 신고는 남은 예산으로 다시 읽는다(v2 11-21: 거래 문장 시작)
MONTHS_EN = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                                         "November", "December"], 1)}


ABBREV = re.compile(r"^(?:\(?(?:[A-Za-z]\.)+[A-Za-z]?|Inc|Co|Ltd|Corp|Ltda|Pte|Pty|Plc|Bhd|Tbk|No|Art|St|Mr|Dr|Jr|Sr|vs|cf|e\.g|i\.e)$")


def merger_facts(text, published=""):
    """사전 신고 본문 → {notifiedOn, deadline, undertakings[], transaction, activities, korea}. 못 읽은 칸은 비운다(만들지 않는다)."""
    t = re.sub(r"\s+", " ", text or "")
    out = {"korea": bool(re.search(r"\bKorea\b", t))}
    m = re.search(r"On (\d{1,2}) ([A-Z][a-z]+) (20\d\d),? the Commission received (?:a )?notification", t)
    if m and m.group(2) in MONTHS_EN:
        out["notifiedOn"] = f"{m.group(3)}-{MONTHS_EN[m.group(2)]:02d}-{int(m.group(1)):02d}"
    m = re.search(r"not later than (\d{1,2}) days following the date of this publication", t)
    if m and re.match(r"\d{4}-\d\d-\d\d$", published or ""):
        out["deadline"] = (dt.date.fromisoformat(published) + dt.timedelta(days=int(m.group(1)))).isoformat()
    head = t.split("2. The business activities", 1)[0]
    parties = list(re.finditer(r"[—–]\s*([A-Z0-9][^—–(]{1,120}?)\s*\(\s*[‘'\"“]([^’'\"”]{1,60})[’'\"”]\s*,\s*([A-Za-z][A-Za-z .&-]{1,40}?)\s*\)", head))
    out["undertakings"] = [f"{p.group(1).strip()} ({p.group(3).strip()})" for p in parties][:6]
    if parties:
        tail = head[parties[-1].end():].lstrip(" ,.;")
        key = re.search(r"within the meaning of Article 3|\bwill (?:acquire|merge)|\bacquires?\b", tail)
        if key:
            # 문장 처음: '. 대문자' 앞 낱말이 약칭(S.p.A.·N.V.·Inc.·Ltd.)이 아니면 문장 끝. 11-21 운영: M.12449는 '… (‘PMH’, India), controlled by
            # POSCO. POSCO and JSW will acquire …'라 대문자 낱말(POSCO) 뒤 점을 문장 끝으로 못 봐 'controlled by POSCO.'부터 잘렸다
            starts = [m.end() for m in re.finditer(r"(\S+)\.\s+(?=[A-Z])", tail[:key.start()]) if not ABBREV.match(m.group(1))]
            end = re.search(r"(?<=[a-z)\d])\.(?=\s+[A-Z]|\s*$)", tail[key.end():])
            sent = tail[starts[-1] if starts else 0: key.end() + (end.end() if end else 300)].strip()
            more = re.match(r"\s*(The concentration is accomplished[^.]*\.)", tail[key.end() + (end.end() if end else 300):])
            out["transaction"] = (sent + (" " + more.group(1) if more else ""))[:500]
    m = re.search(r"2\. The business activities of the undertakings? concerned (?:are|is) the following:\s*(.*?)(?:\s4\. On preliminary examination|\s4\. The Commission|$)", t)
    if m:
        out["activities"] = m.group(1).strip()[:700]
    return out


def merger_fact_text(f):
    if not f:
        return ""
    bits = []
    if f.get("notifiedOn"):
        bits.append(f"신고 접수 {f['notifiedOn']}")
    if f.get("deadline"):
        bits.append(f"제3자 의견 마감 {f['deadline']}")
    if f.get("undertakings"):
        bits.append("당사자: " + " / ".join(f["undertakings"][:4]))
    if f.get("transaction"):
        bits.append(f"거래(원문): 「{f['transaction'][:300]}」")
    if f.get("activities"):
        bits.append(f"사업 내용(원문): 「{f['activities'][:400]}」")
    if not f.get("korea"):
        bits.append("본문에 한국(Korea) 없음 — 이름만 같은 다른 회사일 수 있음")
    return " · ".join(bits)


def mergers_run(get, now, prev, stamp, sleep):
    """EU 기업결합 공고(사전 신고·승인·철회·2단계·불허) 중 당사자에 출입처가 든 것 → (mergers, events, error). 첫 실행은 기준선."""
    first = "mergers" not in (prev or {})
    cases = {m["case"]: m for m in (prev or {}).get("mergers") or [] if isinstance(m, dict) and m.get("case")}
    since = (now.date() - dt.timedelta(days=MERGER_DAYS)).isoformat()
    try:
        rows = sparql_rows(get, merger_query(since), sleep)
    except Exception as e:  # noqa: BLE001
        return list(cases.values()), [], f"기업결합 목록 {str(e)[:40] or type(e).__name__}"
    events = []
    budget, tried = [MERGER_BODY_BUDGET], set()

    def read_facts(rec):
        st = rec["stages"]["notified"]
        fresh = rec.get("facts") and rec["facts"].get("v") == FACTS_VERSION
        if budget[0] <= 0 or fresh or rec["case"] in tried or rec.get("factsError", {}).get("tries", 0) >= 3:
            return
        budget[0] -= 1
        tried.add(rec["case"])
        sleep(PAUSE)
        try:
            rec["facts"] = {**merger_facts(read_body(get, st["celex"]), st["date"]), "v": FACTS_VERSION}
            rec.pop("factsError", None)
        except Exception as e:  # noqa: BLE001 — 본문 실패는 제목 줄만 남기고 다음 실행에 다시(3번까지)
            rec["factsError"] = {"error": str(e)[:40] or type(e).__name__, "tries": rec.get("factsError", {}).get("tries", 0) + 1}

    for b in sorted(rows, key=lambda b: b["date"]["value"]):
        celex, title, date = b["celex"]["value"], plain(b["title"]["value"]), b["date"]["value"][:10]
        if not re.match(r"^[35]\d{4}M", celex):
            continue
        kind, stage = merger_kind(title)
        case, parties = merger_parts(title)
        if not kind or not case:
            continue
        names = merger_names(parties)
        if not names:
            continue
        rec = cases.setdefault(case, {"case": case, "parties": parties, "companies": names, "stages": {}, "firstSeen": stamp})
        if stage in rec["stages"]:
            continue
        url = f"https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{celex}"
        rec["stages"][stage] = {"date": date, "celex": celex, "url": url, "kind": kind, "simplified": bool(re.search(r"simplified procedure", title, re.I))}
        rec["latest"] = stage
        if first:
            continue
        if stage == "notified":
            read_facts(rec)
        facts = rec.get("facts") or {}
        ft = merger_fact_text(facts)
        text = (f"EU 기업결합 — {kind}: {case} 「{parties}」({date}) · 출입처 {'·'.join(names)}"
                + (" · 간이 절차 대상(통상 신고 뒤 25영업일 안 결정)" if rec["stages"][stage]["simplified"] else "")
                + (f" · 사전 신고 {rec['stages']['notified']['date']}" if stage != "notified" and rec["stages"].get("notified") else "")
                + (f" · {ft}" if ft else "")
                + " (EU 집행위원회 경쟁총국 공고 — 사전 신고는 심사 시작, 승인은 '이의 없음' 결정. 거래 구조·지분·금액은 회사 확인)")
        tier = "C" if facts and not facts.get("korea") else "A"
        events.append({"id": f"eumerger:{case}:{stage}", "kind": f"EU 기업결합({kind})", "tier": tier, "company": "·".join(names), "companies": names,
                       "product": "", "number": case, "date": date, "korea": False, "merger": True, "url": url, "text": text, "detectedAt": stamp})
    # 예전에 잡힌(본문 읽기 전) 사전 신고도 남은 예산으로 채운다
    for rec in sorted(cases.values(), key=lambda m: m["stages"].get("notified", {}).get("date", ""), reverse=True):
        if rec["stages"].get("notified") and (rec.get("facts") or {}).get("v") != FACTS_VERSION:
            read_facts(rec)
    keep_from = (now.date() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    kept = [m for m in cases.values() if max((s["date"] for s in m["stages"].values()), default="") >= keep_from]
    return sorted(kept, key=lambda m: max(s["date"] for s in m["stages"].values()), reverse=True)[:40], events, None


# ── EU CBAM(탄소국경조정, 12-07) ─────────────────────────────────────
# 기자가 11-25 'EU CBAM 이행규정 2026/2498 K-ETS 공제 인정'을 다뤘는데(보류·답변 완료·발제 대기) 레이더에 CBAM 감시가 없었다. 같은 출판청 목록에서
# 제목에 CBAM 규정 번호(2023/956)·'carbon border adjustment'·CBAM이 든 법령·공고(최근 CBAM_DAYS일)를 모아 B로 올린다 — 철강·알루미늄·비료·수소
# 수출 업종(포스코·현대제철·동국제강·고려아연 등)에 걸리는 규칙(기본값·제3국 탄소 가격 공제·검증·신고인·간소화). 정정은 C. 첫 실행은 기준선.
CBAM_DAYS = 60       # 12-07: 30일 → 60일. 날짜가 관보 게재일이 아니라 채택일(work_date_document)이라 2026/2498(11-05 채택·11-16 게재)이 첫 실행 30일 창 밖이었다
CBAM_OLD_DAYS = 30   # cbamDays가 없는 저장본(12-07 첫 실행)의 창 — 창을 넓힌 첫 실행에서 옛 창 밖 문서는 기준선(이미 나온 문서를 새 알림으로 올리지 않는다)
CBAM_TITLE = "2023/956|carbon border adjustment|CBAM"
CBAM_TOPICS = [(r"carbon price (?:effectively )?paid|price paid in (?:a )?third countr", "제3국에서 낸 탄소 가격 공제"), (r"default values?", "기본값(내재 배출량)"),
               (r"free allocation", "무상 할당 조정"), (r"verif|accredit", "검증·검증기관"), (r"authori[sz]ed (?:CBAM )?declarant|declarant", "신고인(수입자) 자격"),
               (r"simplif|threshold|de minimis", "간소화·면제 기준"), (r"benchmark", "벤치마크"), (r"indirect emission", "간접 배출"),
               (r"downstream|scope|Annex I\b", "대상 품목(부속서 I)"), (r"certificate|price of CBAM", "CBAM 인증서·가격"), (r"registry", "CBAM 등록부"),
               (r"penalt", "벌칙"), (r"anti-?circumvention|circumvent", "우회 방지")]


def cbam_query(since):
    return query(since).replace('"anti-dumping|countervailing|anti-subsidy|safeguard"', f'"{CBAM_TITLE}"')


def cbam_kind(title):
    t = title or ""
    if re.search(r"^Corrigendum", t, re.I):
        return "정정"
    if re.search(r"Delegated Regulation", t, re.I):
        return "위임규정"
    if re.search(r"Implementing Regulation", t, re.I):
        return "시행규정"
    if re.search(r"Decision", t, re.I):
        return "결정"
    if re.search(r"of the European Parliament and of the Council", t, re.I):
        return "규정 개정(의회·이사회)"
    return "공고·기타"


def cbam_run(get, now, prev, stamp, sleep):
    """제목에 CBAM이 든 출판청 목록 문서 → (records, events, error). 첫 실행(저장된 cbam 없음)은 기준선."""
    first = "cbam" not in (prev or {})
    recs = {r["celex"]: r for r in (prev or {}).get("cbam") or [] if isinstance(r, dict) and r.get("celex")}
    since = (now.date() - dt.timedelta(days=CBAM_DAYS)).isoformat()
    try:
        old_days = int((prev or {}).get("cbamDays") or CBAM_OLD_DAYS)
    except (TypeError, ValueError):
        old_days = CBAM_OLD_DAYS
    widened_from = (now.date() - dt.timedelta(days=old_days)).isoformat() if not first and CBAM_DAYS > old_days else ""
    try:
        rows = sparql_rows(get, cbam_query(since), sleep)
    except Exception as e:  # noqa: BLE001
        return list(recs.values()), [], f"CBAM 목록 {str(e)[:40] or type(e).__name__}"
    events = []
    for b in sorted(rows, key=lambda b: b["date"]["value"]):
        celex, title, date = b["celex"]["value"], plain(b["title"]["value"]), b["date"]["value"][:10]
        if not re.match(r"^[35]\d{4}[A-Z]", celex) or celex in recs:
            continue                       # 법원 판결·통합본(0…)은 뺀다
        kind = cbam_kind(title)
        topics = [ko for rx, ko in CBAM_TOPICS if re.search(rx, title, re.I)]
        url = EURLEX + celex
        base = first or bool(widened_from and date < widened_from)
        recs[celex] = {"celex": celex, "date": date, "title": title[:400], "kind": kind, "topics": topics, "url": url, "firstSeen": stamp,
                       "number": number_of(title, celex), "baseline": base}
        if base:
            continue
        text = (f"EU 관보 CBAM(탄소국경조정) {kind}: {number_of(title, celex)} 「{title[:300]}」(문서 날짜 {date} — 채택일, 관보 게재일 아님)"
                + (f" · 제목 낱말 풀이: {' · '.join(topics)}" if topics else "")
                + " (철강·알루미늄 수출에 걸리는 규칙 — 적용 시점·대상 품목·한국 탄소 가격 공제 여부는 본문 확인)")
        events.append({"id": f"eucbam:{celex}", "kind": f"EU 관보 CBAM({kind})", "tier": "C" if kind == "정정" else "B", "company": "", "companies": [],
                       "product": "CBAM", "number": number_of(title, celex), "date": date, "korea": False, "cbam": True, "url": url, "text": text,
                       "detectedAt": stamp})
    keep_from = (now.date() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    kept = sorted((r for r in recs.values() if (r.get("date") or "") >= keep_from), key=lambda r: (r.get("date") or "", r["celex"]), reverse=True)[:40]
    return kept, events, None


# 출판청 SPARQL은 가끔 504·503을 낸다(11-21 07:00 실행 HTTP 504 — 다음 17:50 실행까지 EU 관보가 비었다).
# 서버 오류(5xx)·시간 초과·연결 끊김이면 RETRY_WAIT초 뒤 한 번만 다시 묻는다(4xx·형식 오류는 다시 묻지 않는다).
RETRY_WAIT = 20


def list_docs_retry(get, since, sleep, limit=200):
    try:
        return list_docs(get, since, limit)
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if not (msg.startswith("HTTP 5") or type(e).__name__ in ("ReadTimeout", "ConnectTimeout", "ConnectionError", "Timeout")):
            raise
        sleep(RETRY_WAIT)
        return list_docs(get, since, limit)


# 12-07 빠른 목록: 출판청 SPARQL 목록은 관보 게재보다 며칠 늦다 — 중국산 승용차·경트럭 타이어 확정 상계관세(로이터 12-04 보도: 그날 관보,
# 23.89~24.01% · 7월 반덤핑 관세는 0~27.99%로 낮춤 — 규정 번호·부속서 업체는 원문 미확인)가 12-07 17:50에도 목록에 없었다(목록의 가장 새 문서 12-01).
# 첫 시도(#1516, EUR-Lex 관보 RSS)는 GitHub 러너에 robots.txt부터 HTTP 202(확인 화면)가 와서 우회하지 않고 뺐다.
# 이번에는 같은 출판청(Cellar)이 공식으로 내는 '적재 알림'(op.europa.eu 'Cellar RSS and ATOM feeds' — /webapi/notification/ingestion,
# type=CREATE·wemiClasses=work)을 지난 실행 뒤부터 받아 새 법령의 CELEX(규정·결정 3YYYYR/D····, C 시리즈 공고 5YYYYXC····)만 고르고,
# 처음 보는 CELEX는 Cellar 서지(branch notice, 영어)에서 제목·문서 날짜를 한 번 읽어 무역구제 제목이면 목록에 더한다.
# SPARQL은 적재 뒤 따로 싣는다(그래서 늦다). 같은 서버·같은 공식 경로. 알림·서지 실패는 감시 실패로 세지 않는다(원래 목록은 정상).
NOTIF = "https://publications.europa.eu/webapi/notification/ingestion"
NOTIF_PAGES = 4            # 한 실행에 알림 쪽 수(쪽당 1,000건)
# 12-07: 판을 바꿔 커서를 되돌리자 하루 2,700건 남짓을 실행마다 4쪽씩만 따라가 사흘 넘게 뒤처졌다 — 커서가 하루 넘게 뒤면(재시작·장애 뒤)
# 한 실행에 10쪽(약 사흘 치)·제목 30건까지 이어 읽는다. 따라잡으면 다시 4쪽·15건.
NOTIF_CATCHUP_PAGES = 10
NOTIF_BEHIND_H = 24
TITLE_BUDGET_CATCHUP = 30
NOTIF_FIRST_DAYS = 6       # 커서가 없으면 엿새 전부터 — SPARQL이 늦는 만큼
# 12-07: 첫 운영(#1518)은 알림 꼴을 좁게 읽어 12-02 10:49~12-03 14:43 구간(4,000건)에서 CELEX를 하나도 못 골랐는데 커서는 지나갔다.
# 관보 법령은 게재 하루이틀 전에 적재되는 것으로 보여(12-05~07 구간 3,567건에 관보 법령 0, 12-03~05 구간에 28) 그 구간에 12-05 관보
# 2026/2650(중국산 타이어 확정 상계관세)이 있었을 수 있다(가설). 판이 바뀌면 커서를 한 번 처음(엿새 전)으로 되돌린다 — 제목을 이미 읽은
# CELEX(fastChecked)는 다시 안 읽는다.
FAST_V = 3
# 12-07 판 3: 서지 제목을 '첫 EXPRESSION_TITLE'이 아니라 자기 번호(2026/NNNN)가 든 제목으로 고른다(서지에 다른 법령 제목이 먼저 오면 무역구제
# 규정을 놓칠 수 있다 — 12-04 관보 타이어 상계관세가 제목 29건에 없었다). 판이 바뀌면 커서를 되돌리고, 제목을 읽은 CELEX 가운데 마지막
# RECHECK_ON_V건은 한 번 다시 읽는다(제목 고르는 법이 바뀌었으니).
RECHECK_ON_V = 60
NOTIF_OVERLAP_H = 6        # 다 받았으면 커서를 지금보다 여섯 시간 앞으로(적재·알림 시각 차이를 겹쳐 본다)
TITLE_BUDGET = 15          # 한 실행에 서지(제목)를 읽는 새 CELEX 수 — 남으면 다음 실행(fastPending)
FAST_CELEX = re.compile(r"^(?:3\d{4}[RD]\d{4}|5\d{4}XC\d{4,5})$")
TD_TITLE = re.compile(r"anti-dumping|countervailing|anti-subsidy|safeguard", re.I)
MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                                       "november", "december"), 1)}


def title_date(title):
    m = re.search(r"\bof (\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})\b", title or "", re.I)
    return dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))).isoformat() if m else None


def notif_items(xml):
    """적재 알림 RSS → [(CELEX, 알림 시각)] — CELEX가 없는 항목은 (None, 시각). 앞붙이(notifEntry: 등)·칸 이름은 가리지 않고
    항목 안의 'celex:…'를 모두 읽는다(12-07 첫 운영: 4,000건에서 고른 CELEX 0 — 꼴 확인용으로 넓힘)."""
    out = []
    for item in re.findall(r"<item\b.*?</item>|<entry\b.*?</entry>", xml or "", re.S | re.I):
        when = re.search(r"<(?:[\w.-]+:)?(?:date|updated)>\s*([^<\s]+)\s*</", item)
        w = when.group(1) if when else None
        cs = list(dict.fromkeys(c.strip().upper() for c in re.findall(r"celex:([0-9A-Za-z][0-9A-Za-z()_.\-]*)", item, re.I)))
        out += [(c, w) for c in cs] or [(None, w)]
    return out


def notif_stats(found):
    """진단(공개 로그용 건수·날짜만): CELEX가 있는 항목 수, CELEX 첫 글자(분야)별 수, 알림 시각 처음·끝·가장 이른·가장 늦은."""
    cs = [c for c, _ in found if c]
    sectors = {}
    for c in cs:
        sectors[c[0]] = sectors.get(c[0], 0) + 1
    times = [w for _, w in found if w]
    parsed = [t for t in (_utc(w) for w in times) if t]
    fmt = lambda t: t.strftime("%m-%dT%H:%M") if t else None   # noqa: E731
    nums = lambda t: [int(c[6:]) for c in cs if re.match(rf"^3\d{{4}}{t}\d{{4}}$", c)]   # noqa: E731
    return {"withCelex": len(cs), "sectors": dict(sorted(sectors.items())), "maxR": max(nums("R"), default=None), "maxD": max(nums("D"), default=None),
            "first": fmt(_utc(times[0])) if times else None,
            "last": fmt(_utc(times[-1])) if times else None, "earliest": fmt(min(parsed)) if parsed else None, "latest": fmt(max(parsed)) if parsed else None}


ID_TOKEN = re.compile(r">\s*([A-Za-z][A-Za-z0-9_]{1,15}):([^<\s]{1,80})\s*<")


def notif_ids(xml):
    """진단(12-07, 공개 로그에는 건수만): 알림 항목마다 값이 'xxx:…'인 원소(식별자)의 (앞붙이, 값) — http·https·urn은 뺀다.
    무역구제 규정이 CELEX 없이(oj: 같은 다른 식별자로만) 적재 알림에 오는지 보려고."""
    out = []
    for item in re.findall(r"<item\b.*?</item>|<entry\b.*?</entry>", xml or "", re.S | re.I):
        out.append([(p.lower(), v) for p, v in ID_TOKEN.findall(item) if p.lower() not in ("http", "https", "urn")])
    return out


def id_stats(per_item):
    """식별자 앞붙이별 항목 수(전체·CELEX 없는 항목) + celex·cellar 밖 식별자의 꼴(숫자는 9로) 상위 6개 — 값 자체는 남기지 않는다."""
    pre, nocx, shapes = {}, {}, {}
    for ids in per_item:
        ps = {p for p, _ in ids}
        for p in ps:
            pre[p] = pre.get(p, 0) + 1
            if "celex" not in ps:
                nocx[p] = nocx.get(p, 0) + 1
        for p, v in ids:
            if p not in ("celex", "cellar"):
                k = f"{p}:{re.sub(r'[0-9]', '9', v)[:28]}"
                shapes[k] = shapes.get(k, 0) + 1
    return {"prefixes": dict(sorted(pre.items())), "noCelex": dict(sorted(nocx.items())),
            "shapes": dict(sorted(shapes.items(), key=lambda kv: (-kv[1], kv[0]))[:6])}


def self_titled(celex, title):
    """규정·결정 서지 제목에 자기 번호(2026/2650)가 있나 — 제목을 제대로 읽었는지 보는 진단(공고 XC는 번호가 제목에 없어 셈하지 않음)."""
    m = re.match(r"^3(\d{4})[RD](\d{4})$", celex or "")
    return bool(m) and f"{m.group(1)}/{int(m.group(2))}" in (title or "")


def notif_more(xml):
    return bool(re.search(r"<(?:[\w.-]+:)?moreEntries>\s*true\s*<", xml or "", re.I))


def cellar_title(get, celex):
    """Cellar 서지(branch notice, 영어) → (제목, 문서 날짜). 제목이 없으면 (None, None)."""
    r = get(CELLAR + celex, headers={**UA, "Accept": "application/xml;notice=branch", "Accept-Language": "eng"}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    t = getattr(r, "text", "") or ""
    titles = [plain(html.unescape(v))[:400] for v in re.findall(r"<EXPRESSION_TITLE\b[^>]*>.*?<VALUE>(.*?)</VALUE>", t, re.S)]
    own = [x for x in titles if self_titled(celex, x)]
    title = (own or titles or [None])[0]
    d = re.search(r"<(?:WORK_)?DATE_DOCUMENT\b[^>]*>.*?<VALUE>(\d{4}-\d{2}-\d{2})", t, re.S)
    return title, (d.group(1) if d else title_date(title))


def _utc(s):
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone(dt.timezone.utc) if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def max_act(found, year):
    """적재 알림에서 올해 관보 법령(규정·결정) 가장 큰 번호와 그 알림 시각(UTC) — {celex, num, at}. 12-07 진단: 12-04 01:31(UTC) 뒤
    사흘 넘게 2026/2705보다 큰 번호가 안 들어왔다(그 뒤 관보 법령은 출판청에 아직 없어 이 감시가 못 본다 — 0건 아님)."""
    best = None
    for c, w in found:
        m = re.match(rf"^3{year}[RD](\d{{4}})$", c or "")
        if m and (not best or int(m.group(1)) > best["num"]):
            t = _utc(w)
            best = {"celex": c, "num": int(m.group(1)), "at": t.strftime("%Y-%m-%dT%H:%M:%SZ") if t else None}
    return best


def merge_max(old, cur, stamp):
    """실행마다 본 가장 큰 번호를 이어 붙인다(같은 해 더 큰 번호만, 해가 바뀌면 새 해) — seenAt은 이 감시가 처음 본 실행 시각."""
    key = lambda m: (str(m.get("celex", ""))[1:5], int(m.get("num") or 0))   # noqa: E731
    if cur and (not isinstance(old, dict) or key(cur) > key(old)):
        return {**cur, "seenAt": stamp}
    return old if isinstance(old, dict) else None


def update_probe(get, start, now_utc, create_set, known, checked):
    """진단(12-07, 건수만): 같은 시작점의 UPDATE 알림(work) 한 쪽 — 올해 규정·결정 CELEX가 CREATE 알림에 없이 UPDATE에만 붙어 오나.
    12-04 관보 타이어 상계관세 등 무역구제 규정이 12-01~12-07 CREATE 알림(CELEX 29건 제목)에 하나도 없었다. 실패해도 감시에 영향 없음."""
    try:
        r = get(NOTIF, params={"startDate": start, "type": "UPDATE", "wemiClasses": "work"}, headers={**UA, "Accept": "application/rss+xml"}, timeout=120)
    except Exception as e:  # noqa: BLE001
        return {"error": type(e).__name__}
    text = getattr(r, "text", "") or ""
    if r.status_code != 200 or not re.search(r"<rss\b|<feed\b|<channel\b", text[:3000], re.I):
        return {"error": f"HTTP {r.status_code}"}
    uf = notif_items(text)
    yr = str(now_utc.year)
    rd = {c for c, _ in uf if c and re.match(rf"^3{yr}[RD]\d{{4}}$", c)}
    only = rd - set(create_set)
    st = notif_stats(uf)
    return {"items": len(re.findall(r"<item\b", text, re.I)), "more": notif_more(text), "rd": len(rd), "notInCreate": len(only),
            "unseen": len([c for c in only if c not in known and c not in checked]), "maxNum": max((int(c[6:]) for c in rd), default=None),
            "range": f"{st.get('earliest')}~{st.get('latest')}"}


def fast_docs(get, cursor, known, checked, now, pending=()):
    """Cellar 적재 알림 → (무역구제 제목 문서 [{celex, date, title, via}], 상태, 새 커서, 제목을 읽은 CELEX, 다음 실행에 읽을 CELEX)."""
    now_utc = now.astimezone(dt.timezone.utc)
    start = cursor or (now_utc - dt.timedelta(days=NOTIF_FIRST_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
    info = {"source": "출판청 Cellar 적재 알림", "status": "ok", "from": start, "items": 0, "celex": 0, "titles": 0, "td": 0, "noTitle": 0, "pages": 0}
    behind = (_utc(start) or now_utc) < now_utc - dt.timedelta(hours=NOTIF_BEHIND_H)
    page_limit, title_budget = (NOTIF_CATCHUP_PAGES, TITLE_BUDGET_CATCHUP) if behind else (NOTIF_PAGES, TITLE_BUDGET)
    if behind:
        info["catchup"] = True
    found, more, per_item = [], False, []
    for page in range(1, page_limit + 1):
        params = {"startDate": start, "type": "CREATE", "wemiClasses": "work", **({"page": str(page)} if page > 1 else {})}
        try:
            r = get(NOTIF, params=params, headers={**UA, "Accept": "application/rss+xml"}, timeout=120)
        except Exception as e:  # noqa: BLE001
            return [], {**info, "status": "failed", "error": f"알림 {type(e).__name__}"}, cursor, [], list(pending)
        text = getattr(r, "text", "") or ""
        if r.status_code != 200:
            return [], {**info, "status": "failed", "error": f"알림 HTTP {r.status_code}"}, cursor, [], list(pending)
        if not re.search(r"<rss\b|<feed\b|<channel\b", text[:3000], re.I):
            return [], {**info, "status": "failed", "error": "알림 꼴 아님"}, cursor, [], list(pending)
        info["items"] += len(re.findall(r"<item\b", text, re.I))
        info["pages"] = page
        found += notif_items(text)
        per_item += notif_ids(text)
        more = notif_more(text)
        if not more:
            break
    info["truncated"] = more
    info["maxAct"] = max_act(found, now_utc.year)
    info["diag"] = {**notif_stats(found), "ids": id_stats(per_item)}
    info["diag"]["update"] = update_probe(get, start, now_utc, {c for c, _ in found if c}, known, checked)
    if more:   # 쪽 한도에 걸렸다 — 받은 알림 중 가장 늦은 시각에서 한 시간 앞부터 다음 실행이 이어 받는다
        last = max((t for t in (_utc(w) for _, w in found if w) if t), default=None)
        new_cursor = (last - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S") if last else start
    else:
        new_cursor = (now_utc - dt.timedelta(hours=NOTIF_OVERLAP_H)).strftime("%Y-%m-%dT%H:%M:%S")
    cands = []
    for c in list(pending) + [c for c, _ in found if c]:
        if FAST_CELEX.match(c) and c not in cands and c not in known and c not in checked:
            cands.append(c)
    info["celex"] = len(cands)
    out, read, later = [], [], []
    info["selfTitle"] = 0
    for c in cands:
        if len(read) + info["noTitle"] >= title_budget:
            later.append(c)
            continue
        try:
            title, day = cellar_title(get, c)
        except Exception as e:  # noqa: BLE001 — 서지가 아직 없을 수 있다(다음 실행에 다시)
            info["noTitle"] += 1
            info.setdefault("error", f"서지 {str(e)[:30] or type(e).__name__}")
            later.append(c)
            continue
        if not title:
            info["noTitle"] += 1
            later.append(c)
            continue
        read.append(c)
        info["titles"] += 1
        info["selfTitle"] += self_titled(c, title)
        if TD_TITLE.search(title):
            info["td"] += 1
            out.append({"celex": c, "date": day or now.date().isoformat(), "title": title, "via": "cellar-notif"})
    info["titleLater"] = len(later)
    return out, info, new_cursor, read, later


def run(now, previous=None, *, get=None, sleep=time.sleep, fast=False):
    """fast(12-07): EUR-Lex 관보 RSS로 SPARQL 목록에 아직 없는 무역구제 규정을 더한다 — main은 켠다."""
    if get is None:
        import requests
        get = requests.get
    stamp = now.isoformat(timespec="seconds")
    prev = previous or {}
    first = not prev.get("seen")
    seen = list(prev.get("seen") or [])
    recs = {r["id"]: r for r in prev.get("records") or [] if isinstance(r, dict) and r.get("id")}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict)
              and str(e.get("detectedAt", "")) >= (now - dt.timedelta(days=EVENT_DAYS)).isoformat()]
    check = {"source": "EU 관보(Cellar SPARQL)", "status": "ok", "returned": 0}
    since = (now.date() - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    try:
        docs = list_docs_retry(get, since, sleep)
    except Exception as e:  # noqa: BLE001
        check.update(status="failed", error=f"목록 {str(e)[:60] or type(e).__name__}")
        return {**prev, "schema": SCHEMA, "generatedAt": stamp, "status": "failed", "checks": [check], "stale": True} if prev else \
            {"schema": SCHEMA, "generatedAt": stamp, "status": "failed", "checks": [check], "records": [], "events": []}
    check["returned"] = len(docs)
    # 12-07 운영: 출판청 목록(Cellar)은 관보 게재보다 며칠 늦다 — 12-05 관보의 중국산 타이어 확정 상계관세(2026/2650)가 12-07 15:42에도 목록에 없었다.
    # 목록에 든 가장 새 문서 날짜를 남겨 화면에 '목록이 어디까지 왔나'를 보인다(0건 ≠ 그 뒤 문서 없음)
    check["newest"] = max((str(d.get("date") or "") for d in docs), default="") or None
    fast_state, extra = {}, []
    if fast:
        listed, seen_set = {d["celex"] for d in docs}, set(seen)
        rewind = prev.get("fastV") != FAST_V
        old_checked = [c for c in prev.get("fastChecked") or [] if isinstance(c, str)]
        if rewind:
            old_checked = old_checked[:-RECHECK_ON_V]           # 판이 바뀌면 마지막 RECHECK_ON_V건 제목을 한 번 다시 읽는다
        fdocs, finfo, cursor, read, later = fast_docs(get, None if rewind else prev.get("fastCursor"), listed | seen_set, set(old_checked), now,
                                                     [c for c in prev.get("fastPending") or [] if isinstance(c, str)])
        pool = {d["celex"]: d for d in [x for x in prev.get("fastDocs") or [] if isinstance(x, dict) and x.get("celex")] + fdocs}
        extra = [d for c, d in pool.items() if c not in listed and c not in seen_set and str(d.get("date") or "") >= since]
        finfo["added"] = len(extra)
        check["fast"] = finfo
        docs = docs + extra
        if rewind:
            finfo["rewound"] = True
        fmax = merge_max(prev.get("fastMax"), finfo.get("maxAct"), stamp)
        finfo["maxAct"] = fmax
        fast_state = {"fastCursor": cursor, "fastChecked": list(dict.fromkeys(old_checked + read))[-800:], "fastPending": later[-200:], "fastV": FAST_V,
                      **({"fastMax": fmax} if fmax else {})}
    have = set(seen)
    # 종류 규칙이 바뀌면(KIND_RULES) 지난 21일 목록에서 새 규칙으로 본문을 받아야 하는데 기록이 없는 문서를 한 번 더 본다(12-07 타이어 상계관세).
    # 자기 날짜가 14일보다 오래된 문서는 기준선으로(AGENTS.md — 뒤늦게 처음 읽은 항목도 같은 날짜 조건)
    redo = set()
    if not first and prev.get("kindRules") != KIND_RULES:
        redo = {d["celex"] for d in docs if d["celex"] in have and f"euoj:{d['celex']}" not in recs and wanted(d)}
        have -= redo
    recent_floor = (now.date() - dt.timedelta(days=14)).isoformat()
    new = sorted([d for d in docs if d["celex"] not in have], key=lambda d: d["date"], reverse=True)
    errors, budget, fresh, skipped, rss_later = [], BODY_BUDGET, 0, 0, set()
    for d in new:
        kind, _ = kind_of(d["title"])
        # 본문을 볼 것: 한국산 출입 업종 품목, 또는 출입 업종 품목의 확정·잠정 관세(출입처 해외 법인이 수출자일 수 있다)·만료 예정 공고
        want = wanted(d)
        if not want:
            skipped += 1
            seen.append(d["celex"])
            continue
        if budget <= 0:
            continue                      # 다음 실행에(본 것으로 두지 않음)
        budget -= 1
        sleep(PAUSE)
        try:
            raw = read_html(get, d["celex"])
        except Exception as e:  # noqa: BLE001
            if d.get("via") and str(e) == "HTTP 404":
                rss_later.add(d["celex"])          # 출판청에 아직 안 들어옴(또는 만든 번호가 틀림) — 오류로 세지 않고 다음 실행에
                check["fast"]["bodyLater"] = len(rss_later)
                continue
            errors.append(f"{d['celex']} {str(e)[:30] or type(e).__name__}")
            continue
        if d["celex"] not in seen:
            seen.append(d["celex"])
        rec = record_of(d, plain(raw), stamp, raw)
        # 만료 예정 공고는 본문에 한국이 나올 때만, 제목에 한국이 없는 규정은 출입처 이름이 나올 때만 남긴다
        if not rec["korea"] and not rec["companies"] and not rec.get("safeguard") and not (kind == "만료 예정 공고" and rec.get("koreaMentions")):
            skipped += 1
            continue
        late_old = d["celex"] in redo and str(d.get("date") or "") < recent_floor
        rec["baseline"], rec["isNew"] = first or late_old, not (first or late_old)
        recs[rec["id"]] = rec
        if not first and not late_old:
            events.append(event_of(rec, stamp))
            fresh += 1
    # 11-22: 표의 한국 줄을 읽기 전에 저장된 만료 예정 공고는 한 번만 다시 읽어 줄을 채운다(남은 본문 한도 안에서) — 규칙이 바뀌면 저장분도 다시 본다
    for rec in recs.values():
        if budget <= 0:
            break
        if rec.get("kind") != "만료 예정 공고" or "expiryRows" in rec or rec.get("expiryTries", 0) >= 2:
            continue
        budget -= 1
        sleep(PAUSE)
        try:
            rec["expiryRows"] = expiry_rows(read_html(get, rec["celex"]))
        except Exception as e:  # noqa: BLE001
            rec["expiryTries"] = rec.get("expiryTries", 0) + 1     # 두 번 실패하면 그만(원문 열기)
            errors.append(f"{rec['celex']} 표 {str(e)[:30] or type(e).__name__}")
            continue
        if expiry_consigned_only(rec):
            rec["tier"] = "C"
        for e in events:
            if e.get("id") == rec["id"] and rec["expiryRows"]:
                e["text"] = event_of(rec, e.get("detectedAt") or stamp)["text"]
                e["tier"] = rec["tier"]
    # 이미 표를 읽은 저장분도 규칙(우회 확대뿐이면 C)으로 다시 매긴다 — 본문을 다시 받지 않는다
    for rec in recs.values():
        if expiry_consigned_only(rec) and rec.get("tier") != "C":
            rec["tier"] = "C"
            for e in events:
                if e.get("id") == rec["id"]:
                    e["tier"], e["text"] = "C", event_of(rec, e.get("detectedAt") or stamp)["text"]
    pending = sum(1 for d in new if d["celex"] not in set(seen) and d["celex"] not in rss_later)
    if pending:
        errors.append(f"본문 {pending}건은 다음 실행(한도)")
    if errors:
        check.update(status="partial", error="; ".join(errors[:3]))
    # 판정 일정 — 긴 목록은 하루 한 번(실패하면 직전 목록), 진행 사건은 매번 다시 묶는다(새 21일 목록의 잠정·확정 규정을 바로 반영)
    history, history_at, history_err = list(prev.get("history") or []), prev.get("historyAt"), None
    if not history_at or prev.get("historyV") != HISTORY_V or (now - dt.datetime.fromisoformat(history_at)).total_seconds() >= HISTORY_EVERY_H * 3600:
        try:
            got = list_docs(get, (now.date() - dt.timedelta(days=HISTORY_DAYS)).isoformat(), limit=2000)
            history = [d for d in got if keep_history(d["title"])]
            history_at = stamp
        except Exception as e:  # noqa: BLE001
            history_err = f"판정 일정 목록 {str(e)[:40] or type(e).__name__} — 직전 목록"
    rows = {d["celex"]: d for d in history}
    for d in docs:
        if keep_history(d["title"]):
            rows.setdefault(d["celex"], d)
    procs = proceedings(list(rows.values()), prev.get("proceedings"), now)
    budget = SCHEDULE_BUDGET
    for pr in procs:
        if budget <= 0 or pr["stage"] == "done" or pr.get("schedule") is not None or pr.get("scheduleError", {}).get("tries", 0) >= 3:
            continue
        budget -= 1
        sleep(PAUSE)
        try:
            pr["schedule"] = schedule_quote(read_body(get, pr["celex"]))
            pr.pop("scheduleError", None)
        except Exception as e:  # noqa: BLE001
            pr["scheduleError"] = {"error": str(e)[:40] or type(e).__name__, "tries": pr.get("scheduleError", {}).get("tries", 0) + 1}
    if history_err:
        errors.append(history_err)
        check.update(status="partial", error="; ".join(errors[:3]))
    mergers, mevents, merr = mergers_run(get, now, prev, stamp, sleep)
    cbam, cevents, cerr = cbam_run(get, now, prev, stamp, sleep)
    dg_news, nevents, nerr = dg_news_run(get, now, prev, stamp, docs)
    mevents = mevents + cevents + nevents
    if cerr:
        errors.append(cerr)
        check.update(status="partial", error="; ".join(errors[:3]))
    known = {e["id"] for e in events}
    for e in mevents:
        if e["id"] not in known:
            events.append(e)
            fresh += 1
    if merr:
        errors.append(merr)
        check.update(status="partial", error="; ".join(errors[:3]))
    if nerr:
        errors.append(nerr)
        check.update(status="partial", error="; ".join(errors[:3]))
    keep_from = (now.date() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    kept = sorted((r for r in recs.values() if (r.get("date") or "") >= keep_from), key=lambda r: (r.get("date") or "", r.get("celex")), reverse=True)[:MAX_RECORDS]
    for r in kept:
        if r.get("firstSeen") != stamp:
            r["isNew"] = False
    if fast:
        fast_state["fastDocs"] = [d for d in extra if d["celex"] not in set(seen)][-50:]   # 본문이 아직 없던 것 — 다음 실행에 다시 더한다
    return {"schema": SCHEMA, "generatedAt": stamp, "status": check["status"], "checks": [check], "baselineAt": prev.get("baselineAt") or stamp, "kindRules": KIND_RULES,
            **fast_state, "seen": seen[-800:], "records": kept, "events": events[-60:], "fresh": fresh, "skipped": skipped,
            "history": history[-400:], "historyAt": history_at, "historyV": HISTORY_V, "proceedings": procs, "mergers": mergers, "cbam": cbam, "cbamDays": CBAM_DAYS, "dgNews": dg_news, **({"dgNewsError": nerr} if nerr else {}),
            "rules": ["EU 관보의 무역구제 규정·공고(유럽연합 출판청 목록, 최근 21일). 제목에 Korea가 든 출입 업종 품목과, 본문에 출입처 이름이 나온 확정·잠정 관세 규정만.",
                      "출입처 해외 법인(포스코 베트남 등)이 수출자로 나온 규정은 그 나라산 조치다 — 한국산 조치가 아니다.",
                      "세율은 본문 제1조에서 출입처 이름 뒤 첫 % 값을 자동으로 읽은 것 — 기사 전 원문 표 대조. 첫 실행은 기준선.",
                      "판정 일정의 날짜는 규정상 시한(개시일부터 계산)이지 발표 예정일이 아니다 — 실제 발표는 더 이르거나(보통) 연장 공고로 늦어질 수 있다.",
                      "EU 기업결합: 관보 공고 제목의 당사자에 출입처 영문 이름이 든 사전 신고·승인·철회·2단계·불허만(최근 30일). 계열사(POSCO FLOW·POSCO International 등)는 뺀다."]}


def main():
    ap = argparse.ArgumentParser(description="EU 관보 무역구제(기자 전용 저장소로)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    import private_store
    now = now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token and not a.dry_run:
        try:
            previous = private_store.get("eu-trade-defence", token)
        except private_store.StoreError as e:
            print(f"::warning title=eu-trade-defence-state::이전 상태 조회 실패({e}) — 이번에는 저장하지 않는다(기준선을 다시 잡지 않으려고)")
            return 0
    doc = run(now, previous, fast=True)
    c = doc["checks"][0]
    f = c.get("fast") or {}
    # 공개 로그에는 건수만(규정 제목·업체·세율은 찍지 않는다)
    print(f"::notice title=eu-trade-defence::상태 {doc['status']} · 목록 {c.get('returned', 0)}건 · 저장 {len(doc.get('records') or [])} · "
          f"이번 새 항목 {doc.get('fresh', 0)} · 업종 밖·무관 {doc.get('skipped', 0)} · 진행 사건 {len(doc.get('proceedings') or [])}"
          + (f" · {c['error']}" if c.get("error") else "")
          + f" · 출판청 목록 가장 새 {c.get('newest') or '-'}"
          + (f" · 빠른 목록(Cellar 적재 알림) {f.get('status')} {f.get('pages', 0)}쪽 {f.get('items', 0)}건(시작 {f.get('from')}{', 쪽 한도' if f.get('truncated') else ''})"
             f" · 새 법령·공고 CELEX {f.get('celex', 0)} · 제목 읽음 {f.get('titles', 0)} · 무역구제 제목 {f.get('td', 0)} · 출판청 목록에 없어 더함 {f.get('added', 0)}"
             f" · 제목 못 읽음 {f.get('noTitle', 0)} · 다음 실행 {f.get('titleLater', 0)} · 본문 아직 {f.get('bodyLater', 0)}"
             f" · 진단: CELEX 있는 항목 {(f.get('diag') or {}).get('withCelex', 0)} · 분야 {(f.get('diag') or {}).get('sectors') or {}}"
             f" · 알림 시각 처음 {(f.get('diag') or {}).get('first')} 끝 {(f.get('diag') or {}).get('last')}"
             f" · 범위 {(f.get('diag') or {}).get('earliest')}~{(f.get('diag') or {}).get('latest')}"
             f" · 가장 큰 규정·결정 번호 R{(f.get('diag') or {}).get('maxR')}·D{(f.get('diag') or {}).get('maxD')}{' · 커서 처음으로 되돌림(판 바뀜)' if f.get('rewound') else ''}"
             f"{' · 따라잡기(커서 하루 넘게 뒤 — 10쪽·제목 30건까지)' if f.get('catchup') else ''} · 제목에 자기 번호 {f.get('selfTitle', 0)}/{f.get('titles', 0)}"
             f" · 적재된 올해 법령 번호 최대 {(f.get('maxAct') or {}).get('num')}(알림 {(f.get('maxAct') or {}).get('at')})"
             f" · 식별자 앞붙이(항목 수) {((f.get('diag') or {}).get('ids') or {}).get('prefixes')} · CELEX 없는 항목 {((f.get('diag') or {}).get('ids') or {}).get('noCelex')}"
             f" · 식별자 꼴 {((f.get('diag') or {}).get('ids') or {}).get('shapes')} · UPDATE 한 쪽 {(f.get('diag') or {}).get('update')}"
             + (f"({f['error']})" if f.get("error") else "") if f else "")
          + f" · CBAM 목록 {len(doc.get('cbam') or [])}건(채택일 최근 {doc.get('cbamDays')}일 창, 이번 새 알림 {sum(1 for e in doc.get('events') or [] if e.get('cbam') and e.get('detectedAt') == doc.get('generatedAt'))})"
          + f" · 집행위 무역 소식(무역구제) {len(doc.get('dgNews') or [])}건(이번 새 {sum(1 for e in doc.get('events') or [] if str(e.get('id', '')).startswith('eunews:') and e.get('detectedAt') == doc.get('generatedAt'))})"
          + (f"({doc['dgNewsError']})" if doc.get("dgNewsError") else ""))
    if a.dry_run or not token:
        if not token and not a.dry_run:
            print("::warning title=eu-trade-defence-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return 0
    status = private_store.put("eu-trade-defence", doc, token)
    print(f"::notice title=eu-trade-defence-push::기자 전용 저장소 전송 HTTP {status}")
    return 0 if status == 200 else 1


if __name__ == "__main__":
    sys.exit(main())
