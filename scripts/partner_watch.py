"""해외 파트너 공시 감시: 출입처와 계약한 해외 상장사(ASX)와 미국 공시 전반(SEC EDGAR 전문 검색).

- ASX: data/overseas_partners.json의 관계 근거가 있는 회사만. 최근 공시 제목을 읽고 공급·계약·조건·가격·
  출입처 이름 같은 낱말이 있으면 표시한다.
- EDGAR: 출입처 영문명을 큰따옴표로 묶어 최근 공시(8-K·6-K·10-Q·10-K·20-F·S-1·F-1 등)를 찾는다.
  출입처 자신이 낸 공시(포스코홀딩스 6-K 등)는 뺀다. 새로 잡힌 문서는 이름 주변 문장을 덧붙인다(예산 안에서).
- 결과는 기자 전용 저장소(partner-filings)로만. 공개 로그는 건수만. 조회 실패는 0건이 아니다.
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "partner_filings/v1"
PARTNERS = ROOT / "data" / "overseas_partners.json"
WINDOW_DAYS = 30
KEEP_DAYS = 120
NEW_DAYS = 7
BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SEC_UA = os.environ.get("SEC_USER_AGENT", "").strip() or "seoul-reporting-radar research (github.com/shhong9173-art/seoul-reporting-radar)"
FORMS = "8-K,6-K,10-Q,10-K,20-F,40-F,S-1,F-1,424B4,DEF 14A"
# Name used in an unrelated sense (first real run, 10/26: 'POSCO Center' building address in a Beijing proxy statement).
# 11-21 partner_filings 실제 화면: Factorial 8-K 'our partnership with POSCO Future M'이 포스코로 떴다 — 포스코퓨처엠·포스코인터내셔널 등
# 계열사는 출입처가 아니다(AGENTS.md). 그 이름으로만 나오면 무관한 뜻으로 센다(POSCO Holdings는 출입처라 뺀다)
# 계열사 이름 뒤 약칭 정의('a subsidiary of POSCO International Corporation (“POSCO”)' — 11-21 Chord Energy 10-Q)도 그 계열사다
UNRELATED = {"POSCO": re.compile(r"POSCO\s+(?:Center|Centre|Tower|Plaza|E&C\s+Tower|(?:Future\s*M\b|International|E&C|DX|Flow|M-?Tech|A&C|Wide|Chemtech|ICT|"
                                 r"Mobility\s+Solution|Steeleon|Energy)(?:\s+(?:Corporation|Corp\.?|Co\.,?\s*Ltd\.?|Inc\.?|America|USA))?"
                                 r"(?:\s*\(\s*(?:the\s+)?[“\"']POSCO[”\"']\s*\))?)", re.I),
             # EDGAR 전문 검색은 대소문자를 가리지 않아 말레이시아·싱가포르 성씨 'Seah'도 걸린다(10-29 Global Engine Group 20-F → '세아' A).
             # 세아는 'SeAH'로만 쓴다 — 다른 대소문자 'Seah·SEAH'는 무관한 뜻으로 센다.
             "SeAH": re.compile(r"\b(?!SeAH\b)[Ss][Ee][Aa][Hh]\b")}
# 문서가 출입처 낱말을 계열사 약칭으로 정의하면('a subsidiary of POSCO International Corporation (“POSCO”)') 그 뒤 맨 'POSCO'도 모두
# 그 계열사다 — 11-22 확인: Chord Energy 10-Q(11-05) 9번 주석의 'cash deposit of $ 55.0 million from POSCO'가 정의 문장 뒤라 발췌에
# 정의가 빠져 포스코 A로 남았다. 문서에 출입처 본사 이름(POSCO Holdings·POSCO Co., Ltd.)이 함께 나오면 가리지 않는다.
ALIAS_BEAT = {"POSCO": re.compile(r"POSCO\s+Holdings|POSCO\s+(?:Co|Company)\b|Pohang\s+Iron", re.I)}


def affiliate_alias(ph, text):
    """문서 전체에서 출입처 낱말이 계열사 약칭으로 정의됐고 출입처 본사 이름은 없으면 그 계열사 이름(아니면 None)."""
    rx, beat = UNRELATED.get(ph), ALIAS_BEAT.get(ph)
    if not rx or not beat or beat.search(text or ""):
        return None
    for m in rx.finditer(text or ""):
        if re.search(rf"[“\"']{re.escape(ph)}[”\"']", m.group(0), re.I):
            return re.sub(r"\s*\(.*$", "", m.group(0)).strip()
    return None


def unrelated_count(ph, text):
    """무관한 뜻으로 쓰인 출입처 낱말 수 — 한 대목 안의 낱말을 모두 센다('POSCO International Corporation (“POSCO”)'는 2)."""
    rx = UNRELATED.get(ph)
    return sum(len(re.findall(re.escape(ph), m.group(0), re.I)) for m in rx.finditer(text or "")) if rx else 0


# EDGAR hits that name a beat company without any dealing with it (첫 실운영 10/27: 미국 보험사 투자 보유 표의
# 'Top Ten Exposures by Issuer … Hyundai Motor Company', KT 분기 재무제표 주석의 기존 지분 약정 문구).
HOLDINGS = re.compile(r"top\s+(?:ten|10)\s+(?:exposures|holdings|issuers)|exposures?\s+by\s+issuer|fixed\s+maturit|schedule\s+of\s+investments|"
                      r"portfolio\s+holdings|corporate\s+(?:bonds|debt\s+securities)|%\s+of\s+(?:total|net\s+assets|invested)|amortized\s+cost|"
                      r"unrealized\s+(?:gains?|loss)|principal\s+amount\s+held", re.I)
FIN_NOTE = re.compile(r"\(\d{1,2}\)\s+the\s+(?:company|group)\s+(?:has|had|have|is|entered)|commitments\s+and\s+contingenc|"
                      r"\bnote\s+\d{1,2}\b|review\s+report|separate\s+financial\s+statements|consolidated\s+financial\s+statements", re.I)
FIN_DOC = re.compile(r"(?:review|financ|consolidat|separate|interim|10-?q|annual|20-?f)", re.I)


# 계약 낱말은 출입처 이름이 든 문장 안에 있어야 거래 문구로 본다(운영 10-29: Nexa Resources 3분기 실적 6-K의
# 'annually negotiated contracts'(제3자 공급사 일반 서술)와 '…reportedly agreed between Korea Zinc and Teck…'(업계 기준가
# 보도 인용)이 한 발췌에 있어 A로 떴다). 낱말 목록은 cloudflare/digest.mjs DEAL_WORDS와 같다.
DEAL = re.compile(r"\b(agreement|supply|offtake|off-take|joint venture|JV|memorandum|MOU|partnership|collaborat\w*|acquisition|"
                  r"acquire[sd]?|merger|purchase order|contract\w*|guarantee\w*|licen[cs]e|investment in|strategic|customer|order[s]? from)\b", re.I)
# 전망·위험 고지(forward-looking statements·risk factors) 문구: 'any potential transaction arising out of our Memorandum of Understanding
# with POSCO'처럼 이미 있던 약정을 위험 요인으로 적은 것 — 새 거래 공시가 아니다(10-31 운영: Cleveland-Cliffs 8-K EX-99.1이 A)
BOILERPLATE = re.compile(r"forward-looking|risks?\s+and\s+uncertaint|could\s+cause\s+(?:our\s+)?actual\s+results|safe\s+harbor|cautionary\s+statement|"
                         r"\brisk\s+factors\b|factors\s+that\s+(?:could|may)\s+cause", re.I)
HEARSAY = re.compile(r"\breportedly\b|\baccording to (?:media|press|news|industry|market) reports?\b|\bas reported (?:by|in)\b|\bit was reported\b", re.I)
SENTENCE = re.compile(r"(?<=[.;!?])\s+(?=[A-Z0-9(\"'“])")
# 임원·이사 경력 소개(11-01 운영: Beyond Air 주총 안내서 DEF 14A '…Chief Financial Officer of AVEO Oncology … when it was acquired by
# LG Chem'이 LG화학 새 공시로 떴다) — 출입처가 예전 거래의 상대로 이름만 나온다.
BIO = re.compile(r"\b(?:was|served|serves|has served|previously served|prior to (?:joining|that)|formerly)\b.{0,160}?"
                 r"\b(?:officer|director|president|chairman|ceo|cfo|coo|cto|vice president|general counsel|partner)\b", re.I)


# 계약서 서명란(11-01 운영: Forge Nano 8-K EX-10.3 등록권 계약 끝 'LG CHEM FUND I LLC By: LG Technology Ventures LLC, its Manager
# By: /s/ … Name: … Title: …') — 출입처(계열 투자 법인 포함)가 계약 당사자로 서명했다는 뜻이다. 접지 않고 이름표를 붙인다.
SIGNATURE = re.compile(r"\bBy:\s*/s/|\bName:\s*[A-Z][^:]{1,60}\bTitle:", re.I)


def beat_windows(sn, phrases, width=220):
    """출입처 이름 앞뒤 글(문장 나누기는 'Inc.'·'Ltd.' 뒤에서 잘못 끊긴다 — 11-01 Verastem 'AVEO …, an LG Chem, Ltd. Company')."""
    out = []
    for ph in phrases:
        for m in re.finditer(re.escape(ph), sn, re.I):
            out.append(sn[max(0, m.start() - width):m.end() + width])
    return out


def beat_sentences(sn, phrases):
    return [x for x in SENTENCE.split(sn) if any(ph.lower() in x.lower() for ph in phrases)]


# 정기 보고서 앞머리의 용어·약어 풀이 목록(10-31 운영: Cleveland-Cliffs 10-Q 'NOES Non-oriented electrical steel N/M Not meaningful
# OPEB Other postretirement benefits POSCO POSCO Holdings Inc., a publicly traded South Korean steel manufacturer…'가 B)
GLOSS_ENTRY = re.compile(r"\b[A-Z][A-Z0-9&/]{1,7}\s+(?:[A-Z][a-z]+|[A-Z][A-Z0-9&]+\s+[A-Z][a-z]+)")


def glossary(sn, phrases):
    if any(re.search(rf"\b{re.escape(ph)}\s+{re.escape(ph)}\b", sn, re.I) for ph in phrases):  # 'POSCO POSCO Holdings Inc.'
        return True
    return len(GLOSS_ENTRY.findall(sn)) >= 6 and not re.search(r"[a-z]{3,}\.\s+[A-Z][a-z]", sn)  # 문장 없이 풀이만 이어짐


# 11-21 partner_filings 실제 화면에서 [신규]로 뜬 일상 공시:
#  ① 한국 금융지주(KB·우리·신한) 6-K 재무 표 — 'Hyundai Steel Company 908 … Hanwha Solutions Corporation 735'(대출·투자 노출 표),
#     'POSCO-KB Shipbuilding Fund Fee and commission income'(관계사 거래 표)
#  ② 고객사 이름 나열 — Adient 10-K 'longstanding relationships with … BMW, Mercedes-Benz Group, Ford …, Hyundai Motor Company, … Kia Corporation'
FIN_GROUP = re.compile(r"KB Financial Group|Woori Financial Group|Shinhan Financial Group|Hana Financial Group", re.I)
# 12-12: 지역 은행 8-K의 지역 소개 'Key Employers : Maxwell Gunter Air Force Base, …, Hyundai Motor Manufacturing, …'(ServisFirst)가 B로 떴다
LIST_CUE = re.compile(r"\b(?:including|such as|customers?\b|OEMs?\b|partners?\b|employers?\b|relationships with|include[sd]?(?=\s*:))", re.I)
BULLET = re.compile(r"[●•▪◦■]")


# 보증 표(보증 기관·종류·금액·수혜자 칸)의 수혜자 칸에 출입처가 든 것 — 고객 계약에 딸린 이행·하자·선급금 보증 줄이다(11-16 Evolution
# Metals 10-Q 'SGI (Seoul Guarantee Insurance) Contract Performance Guarantee 13 LS ELECTRIC Co., Ltd. … 37 Hyundai Motor Company'; 같은
# 표가 10-05 S-1에도 있었다). 표 줄이 두 개 넘게 이어질 때만.
GUARANTEE_ROW = re.compile(r"(?:Performance|Payment|Defects?(?:\s+Liability)?|Warranty|Bid)\s+Guarantee(?:\s+Insurance)?\s+[\d,.]+\s+[A-Z]", re.I)


def name_list(sent):
    """쉼표나 글머리표(●)로 회사 이름 여럿을 늘어놓은 문장(고객·거래처·협력사 목록) — 출입처는 그중 하나.
    11-22: Forge Nano S-1 'partners … include: ● Volkswagen ● Hanwha Aerospace ● General Motors ● LG Chem ● Air Liquide ●
    Mitsui Kinzoku'가 뒤따른 'commercial agreements' 낱말 때문에 A로 떴다(같은 회사 10-27 8-K 투자 계약은 이미 잡힘)."""
    return sent.count(",") + len(BULLET.findall(sent)) >= 5 and bool(LIST_CUE.search(sent))


# 업계 일반 서술 속 이름(12-12 partner_filings 실제 화면: GrowHub F-1 '…continued growth in EV sales by Hyundai Motor, Kia and other
# manufacturers'가 같은 문장의 'investment in EV production capacity' 때문에 A로 떴다) — 출입처 이름 바로 뒤에 'and other
# manufacturers'처럼 '그 밖의 업체들'이 붙으면 시장 설명이다. 두 회사 사이 계약 낱말(agreement·contract 등)이 같은 문장에 있으면 접지 않는다.
OTHERS_TAIL = re.compile(r"(?:\s*,?\s*(?:and\s+)?[A-Z][\w&.-]*(?:\s+[A-Z][\w&.-]*){0,3}){0,3}"   # 'Group'·', Kia' 같은 이어진 이름
                         r"(?:,\s*|\s+)(?:and|or)\s+other\s+(?:[a-z-]+\s+){0,2}"
                         r"(?:manufacturers|automakers|carmakers|OEMs|producers|steelmakers|companies|suppliers|players|brands)\b")
STRONG_DEAL = re.compile(r"\b(?:agreements?|contracts?|purchase orders?|orders?|offtake|off-take|joint ventures?|memorandum|MOU|licen[cs]e|"
                         r"acquisition|acquired?|merger)\b", re.I)


def industry_mention(sent, phrases):
    """출입처 이름(쉼표로 이어진 다른 이름 몇 개 포함) 바로 다음에 'and other manufacturers' 꼴이 붙고, 계약 낱말이 없는 문장."""
    if STRONG_DEAL.search(sent):
        return False
    return any(OTHERS_TAIL.match(sent, m.end()) for ph in phrases for m in re.finditer(re.escape(ph), sent, re.I))


def classify(it):
    """routine: no dealing with the beat company (holdings tables) → C. finNote: periodic financial-statement
    notes, often restating an existing arrangement → never A. dealNear: a deal word in a sentence that names the
    beat company. hearsay: that sentence cites press reports. Text only; the original decides."""
    sn = it.get("snippet") or ""
    for k in ("routine", "finNote", "dealNear", "hearsay", "boilerplate", "signer"):
        it.pop(k, None)
    near = beat_windows(sn, it.get("phrases") or [], width=160)
    if near and any(SIGNATURE.search(x) for x in near):
        it["signer"] = "출입처(계열 투자 법인 포함) 이름이 계약 서명란에 나옴 — 계약 당사자. 계약 종류(등록권·투자·공급 등)는 원문 제목·첫머리에서 확인"
        return
    sents = beat_sentences(sn, it.get("phrases") or [])
    if sents:  # 발췌가 잘려 이름이 안 보이면 판단하지 않는다(예전 규칙: 발췌 전체의 낱말)
        it["dealNear"] = any(DEAL.search(x) for x in sents)
        if any(HEARSAY.search(x) for x in sents):
            it["hearsay"] = "출입처 이름이 보도 인용 문장(reportedly 등)에만 나옴 — 두 회사 간 거래 공시가 아님"
        elif all(BOILERPLATE.search(x) for x in sents):
            it["boilerplate"] = "출입처 이름이 전망·위험 고지 문구(risks and uncertainties 등)에만 나옴 — 새 거래 공시가 아님(이미 있던 약정 언급일 수 있음)"
        elif all(BIO.search(x) for x in beat_windows(sn, it.get("phrases") or [])):
            it["routine"] = "임원·이사 경력 소개 문장에만 나옴 — 출입처와의 거래 아님"
            return
        if all(name_list(x) for x in sents):
            it["routine"] = "여러 회사 이름 나열(고객사·거래처 목록) 속 하나 — 출입처와의 새 거래 문구 아님"
            return
        if all(industry_mention(x, it.get("phrases") or []) for x in sents):
            it["routine"] = "업계 일반 서술('출입처 등 그 밖의 업체들') 속 이름 — 출입처와의 거래 문구 아님"
            return
    if len(GUARANTEE_ROW.findall(sn)) >= 3:
        it["routine"] = "보증 표(보증 종류·금액·수혜자 칸) 속 수혜자 이름 — 고객 계약에 딸린 이행·하자 보증 줄, 새 거래 문구 아님"
        return
    if FIN_GROUP.search(str(it.get("filer") or "")) and str(it.get("form") or "").upper().startswith("6-K"):
        it["routine"] = "한국 금융지주 재무 표(대출·투자·관계사 거래 줄) — 출입처와의 새 거래 아님"
        return
    digits = sum(ch.isdigit() for ch in sn)
    if HOLDINGS.search(sn) or (len(sn) > 200 and digits / len(sn) > 0.18):
        it["routine"] = "투자 보유 목록(채권·주식 보유 표) — 출입처와의 거래 아님"
    elif glossary(sn, it.get("phrases") or []):
        it["routine"] = "용어·약어 풀이나 이름 나열(문장 없음) — 출입처와의 거래 문구 아님"
    elif FIN_NOTE.search(sn) or (FIN_DOC.search(str(it.get("url") or "")) and str(it.get("form") or "").upper() in ("6-K", "6-K/A", "10-Q", "10-K", "20-F")
                                 and re.search(r"\bthe\s+(?:company|group)\s+has\b", sn, re.I)):
        it["finNote"] = "재무제표 주석 — 이미 있던 약정을 다시 적은 것일 수 있음(이전 분기 보고서와 대조)"


def fingerprint(it):
    """Same sentence in another filing of the same filer (amounts and dates ignored)."""
    sn = re.sub(r"[\d,.%$₩]+", " ", (it.get("snippet") or "").lower())
    sn = re.sub(r"\s+", " ", sn).strip()
    if len(sn) < 80:
        return None
    import hashlib
    return hashlib.sha1(f"{(it.get('filer') or '').lower()}|{sn}".encode()).hexdigest()[:16]


# 11-30 radar_today B: KT 3분기 6-K(11-27)의 '(12) The Group has an agreement related to a stock sale contract with HYUNDAI MOBIS
# Co., Ltd., and HYUNDAI MOTOR COMPANY.'가 10-23 6-K/A에도 그대로 있었는데, 발췌 창(이름 앞뒤 280자)의 앞뒤 문장이 조금 달라
# 통째 지문이 달랐다('If the Group' ↔ 'If the Company'). 출입처 이름이 든 문장만으로도 지문을 만든다 — 숫자·문장부호·'company'·'group'
# 낱말 차이는 무시. 너무 짧은 문장('HYUNDAI MOTOR COMPANY.' 같은 표 칸)은 만들지 않는다.
# 11-30 #1286 뒤 운영: 그래도 안 접혔다 — 발췌 끝(이름 뒤 280자)에서 잘린 다음 문장에도 이름이 있었고, 앞 글자 수가 2자 달라('Group'↔
# 'Company') 잘린 자리가 달랐다. 발췌 끝에서 잘린 조각은 앞 12낱말, 발췌 첫 조각(문장 중간에서 시작)은 끝 12낱말로 비교한다.
SENT_MIN = 60
EDGE_WORDS = 12


def _sent_words(s):
    return [x for x in re.findall(r"[a-z]+", s.lower()) if x not in ("company", "group")]


def sentence_prints(it, *, store=False):
    """출입처 이름이 든 문장(조각)마다 지문. store=True면 온전한 문장의 앞·끝 12낱말 지문도 더한다(뒤 공시의 잘린 조각과 맞추려고).
    이름 든 조각 하나라도 지문을 못 만들면(짧음·앞뒤 모두 잘림) 빈 목록 — 문장 비교를 하지 않는다."""
    import hashlib
    filer = (it.get("filer") or "").lower()
    phrases = [ph.lower() for ph in it.get("phrases") or []]
    segs = SENTENCE.split(it.get("snippet") or "")
    h = lambda tag, ws: hashlib.sha1(f"{tag}|{filer}|{' '.join(ws)}".encode()).hexdigest()[:16]  # noqa: E731
    out = []
    for k, seg in enumerate(segs):
        if not any(ph in seg.lower() for ph in phrases):
            continue
        ws = _sent_words(seg)
        start_cut = k == 0
        end_cut = k == len(segs) - 1 and not re.search(r"[.;!?][\"'”)]?\s*$", seg)
        if start_cut and end_cut:
            return []
        if end_cut or start_cut:
            if len(ws) < EDGE_WORDS:
                return []
            out.append(h("p", ws[:EDGE_WORDS]) if end_cut else h("q", ws[-EDGE_WORDS:]))
            continue
        if len(seg.strip()) < SENT_MIN or len(ws) < 8:
            return []
        out.append(h("s", ws))
        if store and len(ws) >= EDGE_WORDS:
            out += [h("p", ws[:EDGE_WORDS]), h("q", ws[-EDGE_WORDS:])]
    return out


FLAG = re.compile(r"offtake|supply|agreement|contract|binding|conditions? precedent|amend|variation|terminat|price|pricing|"
                  r"hyundai|kia|posco|seah|korea|korean|mou|memorandum|strategic|investment|placement|financ|partner", re.I)


def get_json(url, *, params=None, headers=None, get=None):
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(url, params=params or {}, headers=headers or {"User-Agent": BROWSER, "Accept": "application/json"}, timeout=30)
    except Exception as e:
        return "failed", type(e).__name__
    if r.status_code != 200:
        return "failed", f"HTTP {r.status_code}"
    try:
        return "ok", r.json()
    except ValueError:
        return "failed", "JSON 아님"


def transient(err):
    """다시 해 볼 만한 일시 오류: 연결 끊김·시간 초과·서버 5xx. 4xx·형식 오류는 다시 해도 같다."""
    e = str(err or "")
    return bool(re.match(r"HTTP 5\d\d$", e)) or e in ("ConnectionError", "ReadTimeout", "ConnectTimeout", "Timeout", "ChunkedEncodingError")


# ---------- ASX ----------

def asx_items(body):
    """Normalise the two public ASX JSON shapes (markitdigital research API, legacy asx.com.au API)."""
    rows = []
    data = body.get("data") if isinstance(body, dict) else None
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        for x in data["items"]:
            key = x.get("documentKey")
            rows.append({"date": str(x.get("date") or "")[:10], "headline": x.get("headline") or "",
                         "url": x.get("url") or (f"https://cdn-api.markitdigital.com/apiman-gateway/ASX/asx-research/1.0/file/{key}" if key else None),
                         "priceSensitive": bool(x.get("isPriceSensitive"))})
    elif isinstance(data, list):
        for x in data:
            rows.append({"date": str(x.get("document_release_date") or x.get("document_date") or "")[:10],
                         "headline": x.get("header") or "", "url": x.get("url"),
                         "priceSensitive": bool(x.get("market_sensitive"))})
    return rows


def asx(partner, *, get=None):
    code = partner["code"]
    tried = []
    for url, params in ((f"https://asx.api.markitdigital.com/asx-research/1.0/companies/{code.lower()}/announcements", {"count": 30}),
                        (f"https://www.asx.com.au/asx/1/company/{code}/announcements", {"count": 30, "market_sensitive": "false"})):
        status, body = get_json(url, params=params, get=get)
        if status == "ok":
            rows = asx_items(body)
            if rows:
                return {"status": "ok", "via": url.split("/")[2], "items": rows}
            tried.append(f"{url.split('/')[2]} 형식 불일치")
        else:
            tried.append(f"{url.split('/')[2]} {body}")
    return {"status": "failed", "error": "; ".join(tried), "items": []}


# ---------- HKEX ----------
# Hong Kong-listed partners (운영 10-22 경쟁지 [단독] 'BAIC, 현대차 합작 금융사 지분 정리' — BAIC Motor(01958)가 전날
# 10-21 18:33 HKEX에 'MAJOR TRANSACTION - EXIT OF BAIC INVESTMENT FROM ITS INVESTMENT IN BHAF'를 냈다).
HKEX_SEARCH = "https://www1.hkexnews.hk/search/titleSearchServlet.do"
HKEX_SITE = "https://www1.hkexnews.hk"
HKEX_DEAL = re.compile(r"major transaction|very substantial|discloseable|connected transaction|disposal|acquisition|exit|transfer|"
                       r"joint venture|equity interest|capital (?:increase|injection)|subscription|framework agreement|termination|"
                       r"hyundai|kia|posco", re.I)
HKEX_ROUTINE = re.compile(r"monthly return|next day disclosure|notice of board meeting|interim report|annual report|"
                          r"proxy form|form of proxy|date of board meeting|list of directors|poll results|"
                          r"change of company secretary|corporate governance|esg report|environmental, social", re.I)


def hkex_rows(body):
    """titleSearchServlet answers {'result': '<JSON string of rows>', ...}. Rows: DATE_TIME 'dd/mm/yyyy HH:MM' (HKT), TITLE, FILE_LINK."""
    import json as _json
    try:
        rows = _json.loads(body.get("result") or "[]") if isinstance(body, dict) else []
    except ValueError:
        return None
    out = []
    for x in rows if isinstance(rows, list) else []:
        m = re.match(r"(\d{2})/(\d{2})/(\d{4})(?:\s+(\d{2}:\d{2}))?", str(x.get("DATE_TIME") or ""))
        out.append({"date": f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else "", "time": (m.group(4) if m else None),
                    # 12-12: 제목이 HTML 문자 참조 그대로 왔다('BHAF &#x2f; PROPOSED …', 'SHAREHOLDERS&#x27; MEETINGS') — 풀어서 저장
                    "title": re.sub(r"\s+", " ", html.unescape(str(x.get("TITLE") or ""))).strip(), "category": re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(x.get("LONG_TEXT") or "")))).strip()[:200],
                    "url": HKEX_SITE + x["FILE_LINK"] if str(x.get("FILE_LINK") or "").startswith("/") else x.get("FILE_LINK"),
                    "newsId": str(x.get("NEWS_ID") or "")})
    return out


def hkex(partner, start, end, *, get=None):
    params = {"sortDir": 0, "sortByOptions": "DateTime", "category": 0, "market": "SEHK", "stockId": partner["stockId"], "documentType": -1,
              "fromDate": start.replace("-", ""), "toDate": end.replace("-", ""), "title": "", "searchType": 0, "t1code": -2, "t2Gcode": -2,
              "t2code": -2, "rowRange": 100, "lang": "E"}
    status, body = get_json(HKEX_SEARCH, params=params, get=get)
    if status != "ok":
        return {"status": "failed", "error": body, "items": []}
    rows = hkex_rows(body)
    if rows is None:
        return {"status": "failed", "error": "결과 형식 불일치", "items": []}
    return {"status": "ok", "items": rows}


# ---------- EDGAR ----------

def own_filer(filer, beat_names):
    """제출자 이름이 출입처 영문명(질의 문구) 중 하나와 낱말 단위로 맞으면 출입처 자신의 공시다.
    12-01 partner_filings: 포스코홀딩스 6-K(11-30 분기 보고서 주석의 현대차그룹 루이지애나 제철소 투자)가 'Hyundai Motor'·'Hyundai Steel'·'SeAH'
    질의로 잡혀 [신규]로 떴다 — 예전엔 잡힌 질의 문구로만 자기 공시를 걸렀다. 국문 원문은 DART 감시가 본다."""
    return any(re.search(rf"\b{re.escape(ph)}\b", str(filer or ""), re.I) for ph in beat_names)


def edgar_search(phrase, start, end, *, get=None):
    return get_json("https://efts.sec.gov/LATEST/search-index",
                    params={"q": f'"{phrase}"', "dateRange": "custom", "startdt": start, "enddt": end, "forms": FORMS},
                    headers={"User-Agent": SEC_UA, "Accept": "application/json"}, get=get)


def edgar_title(h):
    """서식과 문서 설명. 본문 문서는 설명이 서식 이름 그대로라 '10-Q 10-Q'로 두 번 나오던 것(12-13)을 한 번만."""
    form, desc = str(h.get("form") or "").strip(), str(h.get("description") or "").strip()
    return form if not desc or desc.upper() == form.upper() else f"{form} {desc}".strip()


def edgar_hits(body, phrase):
    rows = []
    for h in ((body or {}).get("hits") or {}).get("hits") or []:
        src = h.get("_source") or {}
        adsh = src.get("adsh") or ""
        doc_id = str(h.get("_id") or "")
        filename = doc_id.split(":", 1)[1] if ":" in doc_id else ""
        ciks = src.get("ciks") or []
        names = src.get("display_names") or []
        filer = re.sub(r"\s*\(CIK \d+\)\s*$", "", names[0]).strip() if names else ""
        url = None
        if ciks and adsh and filename:
            url = f"https://www.sec.gov/Archives/edgar/data/{int(ciks[0])}/{adsh.replace('-', '')}/{filename}"
        rows.append({"id": f"edgar:{adsh}:{filename}", "filer": filer, "form": src.get("form") or src.get("file_type"),
                     "date": src.get("file_date"), "description": src.get("file_description") or "", "url": url,
                     "phrase": phrase})
    return rows


def snippet(text, phrase, width=280):
    i = text.lower().find(phrase.lower())
    if i < 0:
        return None
    return text[max(0, i - width): i + len(phrase) + width].strip()


def doc_text(url, *, get=None):
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(url, headers={"User-Agent": SEC_UA, "Accept": "text/html,*/*"}, timeout=40)
    except Exception as e:
        return None, type(e).__name__
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    raw = r.text if hasattr(r, "text") else r.content.decode("utf-8", "replace")
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))), None


# ---------- run ----------

def run(cfg, *, now, previous=None, get=None, sleep=time.sleep, snippet_budget=25):
    prev = {x["id"]: x for x in (previous or {}).get("items", []) if isinstance(x, dict) and x.get("id")}
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    items = {k: v for k, v in prev.items() if (v.get("date") or "") >= keep_from}
    checks = []
    stamp = now.isoformat(timespec="seconds")
    start = (now - dt.timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
    for p in cfg.get("asx", []):
        res = asx(p, get=get)
        sleep(1.0)
        checks.append({"source": "ASX", "target": f"{p['name']}({p['code']})", "status": res["status"],
                       **({"via": res["via"], "returned": len(res["items"])} if res["status"] == "ok" else {"error": res["error"]})})
        for a in res["items"]:
            if not a["date"] or a["date"] < start:
                continue
            iid = f"asx:{p['code']}:{a['date']}:{a['headline'][:60]}"
            flags = sorted({m.group(0).lower() for m in FLAG.finditer(a["headline"])})
            items[iid] = {**items.get(iid, {}), "id": iid, "source": "ASX", "filer": f"{p['name']} ({p['code']})",
                          "beat": p["beat"], "relation": p["relation"], "relationEvidence": p["evidence"],
                          "date": a["date"], "title": a["headline"], "url": a["url"], "priceSensitive": a["priceSensitive"],
                          "flags": flags, "firstSeen": items.get(iid, {}).get("firstSeen") or stamp}
    end = now.strftime("%Y-%m-%d")
    for p in cfg.get("hkex", []):
        res = hkex(p, start, end, get=get)
        sleep(1.0)
        checks.append({"source": "HKEX", "target": f"{p['name']}({p['code']})", "status": res["status"],
                       **({"returned": len(res["items"])} if res["status"] == "ok" else {"error": res["error"]})})
        for a in res["items"]:
            if not a["date"] or a["date"] < start or not a["title"]:
                continue
            iid = f"hkex:{p['code']}:{a['newsId'] or a['date'] + ':' + a['title'][:60]}"
            old = items.get(iid, {})
            routine = "정기·형식 공시(월간 증권 변동·이사회 일정·정기보고서 등)" if HKEX_ROUTINE.search(a["title"]) else None
            flags = [] if routine else sorted({m.group(0).lower() for m in HKEX_DEAL.finditer(a["title"])})
            items[iid] = {**old, "id": iid, "source": "HKEX", "filer": f"{p['name']} ({p['code']})", "beat": p["beat"],
                          "relation": p["relation"], "relationEvidence": p["evidence"], "date": a["date"], "time": a["time"],
                          "title": a["title"], "category": a["category"], "url": a["url"], "flags": flags,
                          **({"routine": routine} if routine else {}), "firstSeen": old.get("firstSeen") or stamp}
    # 조회 창(30일)을 벗어나 다시 읽지 않는 저장분 HKEX 제목도 문자 참조를 푼다
    for it in items.values():
        if it.get("source") == "HKEX" and "&" in str(it.get("title") or ""):
            it["title"] = html.unescape(it["title"])
    beat_names = [ph for _, ph in cfg.get("edgarPhrases", [])]
    # 저장분 중 출입처 자신의 공시(이 규칙 전에 다른 출입처 이름으로 잡힌 것)는 화면에서 뺀다
    for it in items.values():
        if it.get("source") == "EDGAR" and own_filer(it.get("filer"), beat_names):
            it["noise"] = "출입처 자신의 공시 — 국문 원문은 DART 감시가 본다"
    # 감시 도중 더한 문구(11-01 석유화학·정유 6곳): 그 문구로만 처음 잡힌, NEW_DAYS보다 오래된 공시는 기준선
    known = {c.get("target") for c in (previous or {}).get("checks") or [] if c.get("source") == "EDGAR" and c.get("status") == "ok"}
    new_from = (now - dt.timedelta(days=NEW_DAYS)).strftime("%Y-%m-%d")
    def take_edgar(beat, phrase, body):
        hits = edgar_hits(body, phrase)
        kept = 0
        for h in hits:
            if own_filer(h["filer"], beat_names):
                continue  # a beat company's own filing (e.g. POSCO Holdings 6-K) — 다른 출입처 이름으로 잡혀도; whole-phrase match only
            kept += 1
            old = items.get(h["id"], {})
            beats = sorted(set(old.get("beat", [])) | {beat})
            phrases = sorted(set(old.get("phrases", [])) | {phrase})
            base = (bool(old.get("baseline")) if h["id"] in prev else
                    bool(known) and all(p not in known for p in phrases) and (h.get("date") or "") < new_from)
            items[h["id"]] = {**old, **h, "source": "EDGAR", "beat": beats, "phrases": phrases,
                              "title": edgar_title(h), "firstSeen": old.get("firstSeen") or stamp,
                              **({"baseline": True} if base else {})}
        checks.append({"source": "EDGAR", "target": phrase, "status": "ok", "returned": len(hits), "kept": kept})

    later = []
    for beat, phrase in cfg.get("edgarPhrases", []):
        status, body = edgar_search(phrase, start, end, get=get)
        sleep(0.4)
        if status != "ok" and transient(body):
            # 10-30 'OCI Holdings' 한 질의만 HTTP 500(앞뒤 실행은 정상): 일시 오류는 한 번만 다시
            sleep(5.0)
            status, body = edgar_search(phrase, start, end, get=get)
        if status != "ok":
            if transient(body):
                later.append((beat, phrase, body))
            else:
                checks.append({"source": "EDGAR", "target": phrase, "status": "failed", "error": body})
            continue
        take_edgar(beat, phrase, body)
    # 12-23: 5초 뒤 다시 묻기로도 HTTP 500이 남는 날이 있다(12-07·12-08·12-16 1곳, 12-23 07:00 27곳 중 4곳 — 하루 한 번 감시라
    # 다음 조회가 하루 뒤). 일시 오류로 남은 문구만 모든 질의가 끝난 뒤 30초 쉬고 한 번 더 묻는다.
    if later:
        sleep(30.0)
    for beat, phrase, _ in later:
        status, body = edgar_search(phrase, start, end, get=get)
        sleep(0.4)
        if status != "ok":
            checks.append({"source": "EDGAR", "target": phrase, "status": "failed", "error": body})
            continue
        take_edgar(beat, phrase, body)
    # Context sentences for new EDGAR documents (budgeted). 발췌를 받은 문서도 약칭 정의를 아직 안 본 것은 한 번 다시 연다(실행당 8건).
    alias_budget = 8
    for it in sorted(items.values(), key=lambda x: x.get("date") or "", reverse=True):
        if it["source"] != "EDGAR" or it.get("snippetError") or not it.get("url") or it.get("noise"):
            continue
        recheck = bool(it.get("snippet")) and not it.get("aliasChecked") and any(ph in ALIAS_BEAT for ph in it.get("phrases", []))
        if it.get("snippet") and not recheck:
            continue
        if (alias_budget if recheck else snippet_budget) <= 0:
            continue
        if recheck:
            alias_budget -= 1
        else:
            snippet_budget -= 1
        text, err = doc_text(it["url"], get=get)
        sleep(0.4)
        if err:
            if not recheck:
                it["snippetError"] = err
            continue
        it["aliasChecked"] = True
        related, aliased = [], []
        for ph in it.get("phrases", []):
            total = len(re.findall(re.escape(ph), text, re.I))
            unrelated = unrelated_count(ph, text)
            alias = affiliate_alias(ph, text)
            if alias:
                aliased.append(alias)
            elif total and total > unrelated:
                related.append(ph)
        if it.get("phrases") and not related:
            it["noise"] = (f"문서가 출입처 낱말을 계열사 약칭으로 정의({', '.join(aliased)} → 맨 이름도 그 계열사) — 출입처 아님" if aliased
                           else "출입처 이름이 무관한 뜻(건물 주소 등)으로만 쓰임")
            continue
        if recheck:
            continue
        for ph in related:
            sn = snippet(UNRELATED[ph].sub(" ", text) if ph in UNRELATED else text, ph)
            if sn:
                it["snippet"] = sn[:700]
                break
    # Saved snippets from earlier runs get the same unrelated-sense check.
    for it in items.values():
        sn = it.get("snippet") or ""
        if it.get("source") == "EDGAR" and sn and not it.get("noise"):
            unrelated = sum(unrelated_count(ph, sn) for ph in it.get("phrases", []))
            total = sum(len(re.findall(re.escape(ph), sn, re.I)) for ph in it.get("phrases", []))
            if unrelated and total == unrelated:  # only when the unrelated sense is actually visible
                it["noise"] = "출입처 이름이 무관한 뜻(건물 주소 등)으로만 쓰임"
    # Classify every EDGAR item with a snippet, then mark repeats of the same sentence by the same filer.
    text_seen = {k: v for k, v in ((previous or {}).get("textSeen") or {}).items()
                 if isinstance(v, dict) and (v.get("date") or "") >= (now - dt.timedelta(days=400)).strftime("%Y-%m-%d")}
    for it in sorted(items.values(), key=lambda x: (x.get("date") or "", x["id"])):
        if it.get("source") != "EDGAR" or not it.get("snippet") or it.get("noise"):
            continue
        classify(it)
        it.pop("repeatOf", None)
        fp, sps = fingerprint(it), sentence_prints(it)
        if not fp and not sps:
            continue
        first = text_seen.get(fp) if fp else None
        if not (first and first.get("id") != it["id"]) and sps:
            # 이름이 든 문장이 모두 같은 회사의 앞선 다른 문서에 있었으면 반복(그중 가장 이른 것)
            olds = [text_seen.get(x) for x in sps]
            if all(o and o.get("id") != it["id"] for o in olds):
                first = min(olds, key=lambda o: (o.get("date") or "", o.get("id") or ""))
        if first and first.get("id") != it["id"]:
            same_filing = first["id"].split(":")[1:2] == it["id"].split(":")[1:2]
            it["routine"] = it.get("routine") or ("같은 제출의 다른 문서와 같은 문구" if same_filing else
                                                 f"같은 회사 이전 공시({first.get('date')})와 같은 문구 — 반복 기재")
            it["repeatOf"] = first["id"]
        else:
            for x in ([fp] if fp else []) + (sentence_prints(it, store=True) if sps else []):
                text_seen.setdefault(x, {"id": it["id"], "date": it.get("date")})
    out = sorted((x for x in items.values() if not x.get("noise")), key=lambda x: (x.get("date") or "", x["id"]), reverse=True)
    for x in out:
        x["isNew"] = (x.get("date") or "") >= new_from or (x["id"] not in prev and not x.get("baseline"))
    failed = [c for c in checks if c["status"] != "ok"]
    return {"schema": SCHEMA, "generatedAt": stamp, "windowDays": WINDOW_DAYS, "status": "partial" if failed else "complete",
            "checks": checks, "items": out[:400], "textSeen": dict(list(text_seen.items())[-3000:]),
            "rules": ["파트너 공시는 그 회사의 발표다. 출입처와의 계약 변경인지는 문구로만 판단하지 않고 출입처 확인이 필요하다.",
                      "ASX·HKEX는 관계 근거가 확인된 회사만 본다. EDGAR는 출입처 이름이 들어간 공시 전반(출입처 자신의 공시 제외).",
                      "HKEX 제목의 거래 낱말(주요 거래·처분·합작 등)은 제목 분류일 뿐이다. 거래 상대·지분·금액은 공시 PDF에서 확인한다.",
                      "EDGAR 투자 보유 표·같은 회사의 반복 문구는 일상으로 접고, 재무제표 주석은 기존 약정일 수 있어 A로 올리지 않는다(문구 분류일 뿐 원문이 기준).",
                      "조회 실패는 0건이 아니라 미확인."],
            "confirmedScoops": 0}


def main():
    argparse.ArgumentParser(description="해외 파트너 공시 감시(기자 전용 저장소로)").parse_args()
    now = dt.datetime.now(KST)
    cfg = json.loads(PARTNERS.read_text(encoding="utf-8"))
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    import private_store
    previous = None
    if token:
        try:
            previous = private_store.get("partner-filings", token)
        except private_store.StoreError as e:
            print(f"::warning title=partner-state::이전 상태 조회 실패({e}) — 신규 표시는 이번 실행 기준")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    doc = run(cfg, now=now, previous=previous)
    by = {}
    for c in doc["checks"]:
        key = f"{c['source']} {'ok' if c['status'] == 'ok' else 'fail'}"
        by[key] = by.get(key, 0) + 1
    errors = sorted({c.get("error", "") for c in doc["checks"] if c["status"] != "ok"})[:4]
    new = sum(1 for x in doc["items"] if x["isNew"])
    print(f"::notice title=partner-filings::질의 {json.dumps(by, ensure_ascii=False)} · 항목 {len(doc['items'])}(신규 {new})"
          + (f" · 오류 유형 {errors}" if errors else ""))
    if not token:
        print("::warning title=partner-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음(공개 저장소에도 쓰지 않음)")
        return
    if not any(c["status"] == "ok" for c in doc["checks"]):
        sys.exit("모든 질의 실패 — 이전 결과 유지(0건 아님)")
    status = private_store.put("partner-filings", doc, token)
    print(f"::notice title=partner-push::기자 전용 저장소 전송 HTTP {status}")
    if status == 404:
        print(f"::warning title=partner-push-token::토큰 거부 가능성 — {private_store.token_shape(private_store.normalize_token(token))}. GitHub Secret MCP_ACCESS_TOKEN이 Cloudflare 값과 같아야 함")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
