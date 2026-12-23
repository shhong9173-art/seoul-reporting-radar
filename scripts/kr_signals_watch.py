"""국내 신호 감시: 공정위 의결서, 한전 전자입찰 공고, 원자재 가격(KOMIS).

- 공정위 의결서(case.ftc.go.kr, 열쇠 없음): 의결일 최근 120일 목록 → 처음 보는 의결서는 개방문서 전문을 읽어
  출입처·관련 기업 법인명이 피심인/발주처/본문 언급 중 어디에 나오는지와 주문 발췌를 남긴다. 이름 없는 의결서는 버린다.
- 한전 전자입찰(전력데이터개방포털 electContract, KEPCO_API_KEY): 최근 14일 공고 중 전력기기·전선 품목만. 열쇠 없으면 '미설정'.
- 산업통상부 보도·참고자료(motir.go.kr, 열쇠 없음): 최근 두 쪽에서 출입처 업종 낱말·출입처 이름이 제목에 있는 것. '○년 ○월 수출입 동향'은
  본문의 주요 품목 표에서 출입처 품목(자동차·부품·철강·비철·석유화학·이차전지·전기기기 등) 수출액·증감률을 적힌 그대로 남긴다.
- 공정위 보도·참고자료(두 쪽)와 설명자료(한 쪽)(ftc.go.kr 게시판, 열쇠 없음): 제목에 출입처 이름이나 출입 업종 낱말이 있는 것.
  정책브리핑 RSS·API가 끊겨 부처 게시판을 직접 읽는다. 이 구역 첫 실행은 기준선(신규 표시 없음).
- 기후에너지환경부·국토교통부·관세청·조달청·고용노동부·재정경제부·보건복지부 보도자료(정책브리핑 목록을 부처 코드로 거름, 두 쪽씩): 제목에 출입처 이름이나 부처별 업종 낱말이 있는 것.
  고용노동부(11-21): 노사·안전 갈래 경쟁지 단독 20건 중 레이더가 먼저 잡은 것 0 — 출입처 공장 지역 지청의 감독·압수수색·중대재해·부당노동행위, 고용·산업위기 지역.
  제목·날짜·부처·주소만 남긴다(정책브리핑이 7-1 RSS를 권리 보호로 끊음 — 요약·본문은 남기지 않음).
- 나라장터 낙찰(조달청 낙찰정보 서비스, G2B_API_KEY 또는 CUSTOMS_API_KEY): 최근 3일 물품·공사·용역·외자 낙찰 중 낙찰자 칸에 출입처 법인명이 있는 것.
- 나라장터 계약(조달청 계약정보 서비스, G2B_API_KEY — 12-01): 지난 실행 이후 등록된 물품·공사·용역·외자 계약 중 업체 칸에 출입처 법인명이 있는 것
  (수의계약·단가계약 포함, 금회·총 계약금액, 같은 계약번호의 금액이 바뀌면 앞 금액을 남김).
  10억원 이상이면 큰 낙찰. 낙찰은 계약 체결이 아니다.
- 시·도 보도자료(울산광역시 세 쪽·충청남도 30줄·전남광주통합특별시 임시 누리집 30줄씩 두 쪽): 제목에 출입처 이름, 또는 투자협약·증설·산업위기 낱말과 출입 업종 낱말이 함께 있는 것.
  러너에 따라 접속이 막히는 날이 있어 실패는 미확인(이전 줄 유지).
- 원자재 가격(KOMIS 광물자원가격, 열쇠 없음): 설정한 광종·가격 기준(LME CASH 등)의 일별 가격·LME 재고.
  같은 기준·같은 단위로만 비교하고, 설정한 since 이전 값과는 비교하지 않는다. 'N개월 만에 최고'는 조회 범위 안의 사실만.
- 결과는 기자 전용 저장소(kr-signals)로만. 공개 로그는 건수만. 조회 실패는 0건이 아니다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as htmllib
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "kr_signals/v1"
CONFIG = ROOT / "data" / "kr_signals.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}

# 12-18 기자 결정(robots.txt가 막는 원천 정리): 공정위 의결서(case.ftc.go.kr — robots.txt가 모든 수집기를 막음)는 부르지 않는다.
# 같은 감시의 공정위 보도자료·심의안건(www.ftc.go.kr, 허용)이 대신한다. 잃는 것: 의결서가 공개되자마자 잡는 기능. 이미 받은 의결서 목록은 그대로 둔다
FTC_CASE_OFF = True
FTC_CASE_OFF_NOTE = "끔(12-18 기자 결정 — robots.txt가 막는 원천, 공정위 보도자료·심의안건으로 대신)"
FTC_LIST = "https://case.ftc.go.kr/ocp/co/ltfr.do"
FTC_TEXT = "https://case.ftc.go.kr/com/dscv/dscvHtmlView.do"
FTC_VIEW = "https://case.ftc.go.kr/ocp/co/openDocView.do"
FTC_DAYS = 120
FTC_MAX_PAGES = 30
FTC_DOC_BUDGET = 40
FTC_SEEN_KEEP = 1500

KEPCO_API = "https://bigdata.kepco.co.kr/openapi/v1/electContract.do"
KEPCO_COMPANIES = {"COM01": "한국전력공사", "COM02": "한국서부발전", "COM04": "한국남부발전", "COM05": "한국중부발전", "COM06": "한국남동발전",
                   "COM08": "한국동서발전", "COM09": "한국전력기술", "COM10": "한전KPS", "COM11": "한국전력거래소", "COM12": "한국원자력연료",
                   "COM16": "한국해상풍력", "COM19": "KAPES"}
KEPCO_STATES = {"PreAttendProgress": "공고진행", "AttendProgress": "입찰진행", "Close": "마감", "Fail": "유찰", "OpenTimed": "개찰", "Final": "공고종료"}

KOMIS = "https://www.komis.or.kr"
KOMIS_PAGE = KOMIS + "/Komis/RsrcPrice/BaseMetals"
KOMIS_CRTR = KOMIS + "/Komis/RsrcPrice/ajax/getMnrlPriceCrtr"
KOMIS_PRICE = KOMIS + "/Komis/RsrcPrice/ajax/getMnrlPrcByMnrkndUnqCd"
KEEP_ROWS = 70
EVENT_KEEP_DAYS = 120


def now_kst():
    return dt.datetime.now(KST)


class Http:
    """requests wrapper: spacing between calls, one slower retry on timeouts, failures returned as text."""

    def __init__(self, session=None, sleep=time.sleep, gap=0.6):
        if session is None:
            import requests
            session = requests.Session()
        self.s, self.sleep, self.gap = session, sleep, gap

    def call(self, method, url, *, timeout=40, **kw):
        kw.setdefault("headers", UA)
        for attempt in (1, 2):
            try:
                r = self.s.request(method, url, timeout=timeout if attempt == 1 else 70, **kw)
            except Exception as e:  # noqa: BLE001 — reported as 미확인
                self.sleep(self.gap)
                if attempt == 1 and type(e).__name__ in ("ReadTimeout", "ConnectTimeout", "ConnectionError"):
                    self.sleep(5.0)
                    continue
                return None, type(e).__name__
            self.sleep(self.gap)
            if r.status_code != 200:
                return None, f"HTTP {r.status_code}"
            return r, None
        return None, "error"


# ---------- 공정위 의결서 ----------

def _norm(text):
    t = htmllib.unescape(str(text or ""))
    t = t.replace("㈜", " (주) ").replace("(주)", " (주) ").replace("（주）", " (주) ").replace("주식회사", " 주식회사 ")
    return re.sub(r"\s+", " ", t).strip()


PARTICLE = r"(?:의|가|이|은|는|을|를|에|에게|에서|와|과|로|으로|도|만|등|및)?"
EDGE = r"(?![가-힣A-Za-z0-9])"


# 가운뎃점은 원문마다 글자가 다르다 — 정책브리핑·관보는 한글 자모 'ㆍ'(U+318D)를 흔히 쓴다. 설정의 '현대·기아'(U+00B7)가
# 그런 제목을 못 잡아 12-03 국토부 「현대ㆍ기아 등 자발적 시정조치(리콜)」에 출입처 이름이 '기아'만 붙었다(12-19 운영).
MIDDLE_DOT = "[·ㆍ‧・･]"


def _dots(pattern):
    return pattern.replace(re.escape("·"), MIDDLE_DOT)


def name_rx(names):
    """Whole-name match: no letter/digit before, an optional particle, then no letter/digit after
    ('포스코' does not match 포스코퓨처엠·포스코이앤씨; '현대제철이' matches)."""
    alts = sorted({_norm(n) for n in names}, key=len, reverse=True)
    body = "|".join(_dots(re.escape(a).replace(r"\ ", r"\s?")) for a in alts)
    return re.compile(rf"(?<![가-힣A-Za-z0-9])(?:{body}){PARTICLE}{EDGE}")


def company_patterns(cfg):
    f = cfg["ftc"]
    out = [(c, name_rx(n), False) for c, n in f["companies"].items()]
    out += [(c, name_rx(n), False) for c, n in f.get("legalOnly", {}).items()]  # LS·GS: legal forms only
    out += [(c, name_rx(n), True) for c, n in f.get("related", {}).items()]
    return out


def refresh_names(kept, patterns, related=False, all_names=False):
    """남겨 둔 예전 줄(지금 읽은 목록 밖)도 출입처 이름을 지금 규칙으로 다시 붙인다 — 규칙을 고쳐도 지난 줄은 옛 이름 그대로였다
    (12-19: 부처 보도자료 12-03 「현대·기아 등 자발적 시정조치(리콜)」 '기아'만. 공정위 보도·산업부·시·도 보도자료도 같은 꼴)."""
    for iid, x in kept.items():
        t = str(x.get("title") or "")
        names = sorted({c for c, rx, rel in patterns if (all_names or not rel) and rx.search(t)})
        row = {**x, "companies": names}
        if related:
            row["related"] = sorted({c for c, rx, rel in patterns if rel and rx.search(t)} - set(names))
        kept[iid] = row


def _input(row, name):
    m = re.search(rf'name="{name}"\s+value="([^"]*)"', row)
    return htmllib.unescape(m.group(1)).strip() if m else ""


def parse_ftc_list(text):
    body = text.split("<tbody", 1)[-1].split("</tbody>", 1)[0]
    rows = []
    for row in re.split(r"<tr[\s>]", body)[1:]:
        csno = _input(row, "csno")
        if not csno:
            continue
        view = re.search(r'fn_htmlView\(this\);"[^>]*>\s*</a>\s*<input type="hidden" value="([^"]*)">\s*<input type="hidden" value="([^"]*)">\s*'
                         r'<input type="hidden" value="([^"]*)">', row)
        rows.append({"csno": csno, "blno": _input(row, "blno"), "name": _norm(_input(row, "csname")), "action": _input(row, "ttcnts"),
                     "decidedOn": _input(row, "apdate"), "fileId": _input(row, "fileId"), "fileNm": _input(row, "fileNm"),
                     "doc": {"docId": view.group(1), "docCnvrMnNo": view.group(2), "id": view.group(3)} if view else None})
    last = re.search(r"fn_goPage\((\d+)\);\s*return false;\"[^>]*>\s*마지막", text)
    return rows, int(last.group(1)) if last else None


def file_date(file_id):
    m = re.match(r"(20\d{2})(\d{2})(\d{2})(\d{2})(\d{2})", file_id or "")
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)} {m.group(4)}:{m.group(5)}" if m else None


LABELS = re.compile(r"(사\s?건\s?명|피\s?심\s?인|사\s?건\s?번\s?호|의\s?결\s?번\s?호|신\s?청\s?인|대\s?리\s?인)(?=[가-힣A-Za-z(])(?!(?:은|는|의|이|을|를|에|들|과|와|으로|로)[\s,.])")


def doc_text(raw):
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw or "")
    # headings are glued to the next word in the open document ('사건명금호타이어(주)의…', '피 심 인금호타이어 주식회사')
    return _norm(LABELS.sub(r"\1 ", _norm(re.sub(r"(?s)<[^>]+>", " ", t))))


RESP = re.compile(r"사\s?건\s?명.{0,800}?피\s?심\s?인(.{0,6000}?)(?=심\s?의\s?종\s?결\s?일|주\s?문\s)")
ORDER = re.compile(r"주\s?문\s(.{0,4000}?)\s이\s?유\s?1\.")


def sections(text):
    """Respondent block and order block of a decision. Anchored after '사건명' so the table of contents
    ('주문 이유 1. 기초사실 … 피심인의 …') is skipped; headings may be spaced ('피 심 인', '심 의 종 결 일')."""
    resp = RESP.search(text)
    order = ORDER.search(text, resp.end() if resp else 0)
    return (resp.group(1).strip() if resp else ""), (order.group(1).strip() if order else "")


def mentions(name, text, patterns):
    resp, order = sections(text)
    out = []
    for company, rx, related in patterns:
        in_name, in_resp, in_text = rx.search(name), rx.search(resp), rx.search(text)
        if not (in_name or in_resp or in_text):
            continue
        if in_resp:
            role = "피심인"
        elif in_name and re.search(rx.pattern + r".{0,25}?발주", name):
            role = "발주처"
        elif in_name:
            role = "사건명 언급"
        else:
            role = "본문 언급"
        where = (order if rx.search(order) else resp) if role == "피심인" else text
        m = rx.search(where)
        snip = where[max(0, m.start() - 60): m.end() + 160] if m else ""
        money = []
        if role == "피심인":
            for mm in rx.finditer(order):
                tail = order[mm.end(): mm.end() + 90]
                hit = re.search(r"([\d,]{4,})\s*(백만원|천원|원)", tail)
                if hit and f"{hit.group(1)}{hit.group(2)}" not in money:
                    money.append(f"{hit.group(1)}{hit.group(2)}")
        out.append({"company": company, "role": role, "related": related, "snippet": snip.strip()[:300], "orderAmounts": money[:3]})
    return out


def flags_of(name, action):
    f = []
    if re.search(r"납부기한\s?연장|분할\s?납부", name):
        f.append("과징금 납부기한 연장·분할납부")
    if re.search(r"이의신청", name) or action in ("인용", "일부인용", "재결기각", "재결각하"):
        f.append("이의신청 재결")
    if "동의의결" in name or "동의의결" in action:
        f.append("동의의결")
    if action == "고발":
        f.append("고발")
    if re.search(r"기업결합", name):
        f.append("기업결합")
    return f


def ftc(cfg, now, previous, http):
    prev = {d["id"]: d for d in (previous or {}).get("decisions", []) if isinstance(d, dict) and d.get("id")}
    seen = set((previous or {}).get("ftcSeen", []))
    baseline = previous is None or "ftcSeen" not in (previous or {})
    stamp = now.isoformat(timespec="seconds")
    params = {"startRceptDt": (now.date() - dt.timedelta(days=FTC_DAYS)).isoformat(), "endRceptDt": now.date().isoformat()}
    rows, err, page, last = [], None, 1, None
    while page <= FTC_MAX_PAGES:
        r, err = http.call("GET", FTC_LIST, params={**params, "pageIndex": page})
        if err:
            break
        got, last_page = parse_ftc_list(r.text)
        last = last_page or last
        have = {x["csno"] for x in rows}
        if not got or all(x["csno"] in have for x in got):  # past the end (some boards repeat the last page)
            break
        rows += got
        if last and page >= last:
            break
        page += 1
    groups = {}
    for x in rows:
        did = f"ftc:{x['blno'] or x['csno']}"
        g = groups.setdefault(did, {**x, "id": did, "caseNos": []})
        g["caseNos"].append(x["csno"])
        if not g.get("doc") and x.get("doc"):
            g["doc"] = x["doc"]
    patterns = company_patterns(cfg)
    kept, budget, read, pending, doc_err = dict(prev), FTC_DOC_BUDGET, 0, 0, 0
    for did, g in groups.items():
        if did in seen or did in prev:
            if did in kept:
                kept[did] = {**kept[did], "caseNos": sorted(set(kept[did].get("caseNos", [])) | set(g["caseNos"]))}
            continue
        text, note = "", None
        if g.get("doc"):
            if budget <= 0:
                pending += 1
                continue
            budget -= 1
            r, e = http.call("GET", FTC_TEXT, params={"docId": g["doc"]["docId"], "docCnvrMnNo": g["doc"]["docCnvrMnNo"]}, timeout=60)
            if e:
                doc_err += 1
                pending += 1
                continue
            text, read = doc_text(r.text), read + 1
        else:
            note = "개방문서 없음(PDF만) — 사건명만 대조"
        found = mentions(g["name"], text, patterns)
        seen.add(did)
        if not found:
            continue
        resp, order = sections(text)
        kept[did] = {"id": did, "decisionNo": g["blno"], "caseNos": sorted(set(g["caseNos"])), "name": g["name"], "action": g["action"],
                     "decidedOn": g["decidedOn"], "fileDate": file_date(g["fileId"]), "fileNm": g["fileNm"],
                     "mentions": found, "flags": flags_of(g["name"], g["action"]), "orderExcerpt": order[:500],
                     "respondentsExcerpt": resp[:400], **({"note": note} if note else {}),
                     "url": (f"{FTC_VIEW}?docTy=LTFR&docId={g['doc']['docId']}&docCnvrMnNo={g['doc']['docCnvrMnNo']}&id={g['doc']['id']}"
                             if g.get("doc") else f"{FTC_LIST}?caseNo={g['csno']}"),
                     "firstSeen": stamp,
                     # new = posted lately (file date), not merely read late: the first runs read older decisions under the budget
                     "isNew": not baseline and (file_date(g["fileId"]) or "") >= (now.date() - dt.timedelta(days=14)).isoformat()}
    keep_from = (now.date() - dt.timedelta(days=365)).isoformat()
    decisions = sorted((d for d in kept.values() if str(d.get("decidedOn") or "") >= keep_from),
                       key=lambda d: (d.get("decidedOn") or "", d["id"]), reverse=True)
    status = "failed" if err and not rows else ("partial" if err or pending else "ok")
    check = {"source": "공정위 의결서", "status": status, "listed": len(rows), "decisions": len(groups), "read": read,
             "pending": pending, "kept": len(decisions), **({"error": err} if err else {}),
             **({"docErrors": doc_err} if doc_err else {})}
    return decisions, sorted(seen)[-FTC_SEEN_KEEP:], check


# ---------- 한전 전자입찰 ----------

def won(v):
    digits = re.sub(r"[^\d]", "", str(v or ""))
    return int(digits) if digits else None


def kepco(cfg, key, now, previous, http):
    prev = {x["id"]: x for x in (previous or {}).get("kepco", []) if isinstance(x, dict) and x.get("id")}
    if not key:
        return list(prev.values()), [], {"source": "한전 전자입찰", "status": "unset", "error": "KEPCO_API_KEY 미설정"}
    kc = cfg["kepco"]
    rx = re.compile(kc["keywords"], re.I)
    project = re.compile(kc.get("projectKeywords") or r"(?!)", re.I)
    skip = re.compile(kc.get("exclude") or r"(?!)")

    def wanted(d):
        """Equipment purchases (자재구매) for power-equipment and cable makers; construction only for HVDC/765kV-class projects."""
        name = str(d.get("name") or "")
        if skip.search(name):
            return False
        if str(d.get("purchaseType")) == "Product":
            return bool(rx.search(name))
        return bool(project.search(name))
    stamp = now.isoformat(timespec="seconds")
    fr = (now.date() - dt.timedelta(days=kc.get("windowDays", 14))).strftime("%Y%m%d")
    r, err = http.call("GET", KEPCO_API, params={"noticeBeginDate": fr, "noticeEndDate": now.date().strftime("%Y%m%d"), "apiKey": key,
                                                 "returnType": "json"}, timeout=90)
    events, kept = [], dict(prev)
    # 11-29: 11-24부터 ConnectTimeout인데 화면은 예전 목록(입찰진행·신청 마감 11-10 등)을 그대로 보였다 — 마지막 성공 조회 시각을 남긴다
    last_ok = (previous or {}).get("kepcoAt")
    # 11-30: 국내에서도 포털 전체가 503 — 실패 사유 뒤에 확인한 사정(설정 outageNote)을 붙인다. 성공하면 붙지 않는다
    note = f" · {kc['outageNote']}" if kc.get("outageNote") else ""
    if err:
        return sorted(prev.values(), key=lambda x: x.get("noticeDate") or "", reverse=True), [], \
            {"source": "한전 전자입찰", "status": "failed", "error": err + note, **({"lastOk": last_ok} if last_ok else {})}
    try:
        body = r.json()
        data = body.get("data") if isinstance(body, dict) else None
    except ValueError:
        data = None
    if not isinstance(data, list):
        return list(prev.values()), [], {"source": "한전 전자입찰", "status": "failed", "error": "응답 형식(data 목록 없음)" + note, **({"lastOk": last_ok} if last_ok else {})}
    for d in data:
        name = re.sub(r"\s+", " ", str(d.get("name") or "")).strip()
        if not wanted(d):
            continue
        iid = f"kepco:{d.get('companyId')}:{d.get('no')}"
        price = won(d.get("presumedPrice")) or won(d.get("presumedAmount"))
        state = KEPCO_STATES.get(str(d.get("progressState") or ""), str(d.get("progressState") or ""))
        old = prev.get(iid)
        row = {"id": iid, "no": d.get("no"), "company": KEPCO_COMPANIES.get(str(d.get("companyId")), str(d.get("companyId") or "")),
               "name": name, "price": price, "big": bool(price and price >= kc.get("bigWon", 10_000_000_000)),
               "noticeDate": str(d.get("noticeDate") or "")[:8], "closeAt": str(d.get("bidAttendReqCloseDatetime") or "")[:12],
               "state": state, "purchaseType": d.get("purchaseType"), "competition": d.get("competitionType"), "bidType": d.get("bidType"),
               "place": d.get("placeName"), "delivery": str(d.get("deliveryLocation") or "")[:80],
               "files": [str(d.get(f"filename{i}")) for i in range(1, 6) if d.get(f"filename{i}")][:5],
               "firstSeen": (old or {}).get("firstSeen") or stamp, "isNew": bool(previous) and old is None}
        if old and old.get("state") != state:
            events.append({"id": f"{iid}:{state}", "kind": "한전 입찰 상태 변화", "company": row["company"], "detectedAt": stamp,
                           "text": f"{name} · {old.get('state')} → {state}" + (f" · 추정가격 {price:,}원" if price else "")})
        kept[iid] = row
    keep_from = (now.date() - dt.timedelta(days=EVENT_KEEP_DAYS)).strftime("%Y%m%d")
    rows = sorted((x for x in kept.values() if (x.get("noticeDate") or "") >= keep_from), key=lambda x: x.get("noticeDate") or "", reverse=True)
    return rows, events, {"source": "한전 전자입찰", "status": "ok", "returned": len(data), "kept": sum(1 for d in data if wanted(d)), "lastOk": stamp}


# ---------- 원자재 가격(KOMIS) ----------

def _f(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def komis_rows(body, since):
    rows = []
    for x in ((body or {}).get("data") or {}).get("defaultMnrl") or []:
        d = str(x.get("crtrYmd") or "")
        p = _f(x.get("cmercPrc"))
        if len(d) != 8 or p is None or p <= 0:
            continue
        day = f"{d[:4]}-{d[4:6]}-{d[6:]}"
        if day < since:
            continue
        rows.append({"date": day, "price": p, "stock": _f(x.get("invt")) or None})
    return sorted(rows, key=lambda r: r["date"], reverse=True)


def pct(a, b):
    return round((a - b) / b * 100, 2) if a is not None and b else None


def record(rows, key, *, high=True):
    """Latest value vs history: the last earlier date at or beyond it (for '그 날 이후 최고'), or None if it is a range record."""
    cur = rows[0][key]
    for r in rows[1:]:
        v = r[key]
        if v is not None and ((v >= cur) if high else (v <= cur)):
            return r
    return None


def price_signals(c, rows, rules):
    """Explicit, checkable statements only: 'since D (that day's value) the highest/lowest', one-month moves, LME stock moves."""
    if len(rows) < 2:
        return {}, []
    out = []
    latest = rows[0]
    gap = rules.get("recordGapDays", 90)
    span_days = (dt.date.fromisoformat(latest["date"]) - dt.date.fromisoformat(rows[-1]["date"])).days
    for high in (True, False):
        prior = record(rows, "price", high=high)
        word = "최고" if high else "최저"
        if prior is None and span_days >= gap:
            out.append({"kind": f"조회 범위 {word}", "text": f"{c['since']} 이후 {word}(조회 범위 안)"})
        elif prior is not None:
            days = (dt.date.fromisoformat(latest["date"]) - dt.date.fromisoformat(prior["date"])).days
            if days >= gap and prior is not rows[1]:
                out.append({"kind": f"{word}(기간)", "text": f"{prior['date']}({prior['price']:,.2f}) 이후 {word} — {days}일 만"})
    n = rules.get("monthRows", 21)
    month = rows[n] if len(rows) > n else None
    mchg = pct(latest["price"], month["price"]) if month else None
    if mchg is not None and abs(mchg) >= rules.get("monthMovePct", 10):
        out.append({"kind": "한 달 큰 변동", "text": f"{month['date']} 대비 {mchg:+.1f}%"})
    schg = None
    if c.get("lme") and month and latest.get("stock") and month.get("stock"):
        schg = pct(latest["stock"], month["stock"])
        if schg is not None and abs(schg) >= rules.get("stockMovePct", 25):
            out.append({"kind": "LME 재고 큰 변동", "text": f"재고 {month['stock']:,.0f} → {latest['stock']:,.0f}({schg:+.1f}%, {month['date']} 대비)"})
    week = rows[5] if len(rows) > 5 else None
    year_start = next((r for r in reversed(rows) if r["date"][:4] == latest["date"][:4]), None)
    summary = {"date": latest["date"], "price": latest["price"], "stock": latest.get("stock"),
               "day": pct(latest["price"], rows[1]["price"]), "week": pct(latest["price"], week["price"]) if week else None,
               "month": mchg, "monthFrom": month["date"] if month else None, "ytd": pct(latest["price"], year_start["price"]) if year_start else None,
               "ytdFrom": year_start["date"] if year_start else None, "stockMonth": schg,
               "high": max(rows, key=lambda r: r["price"]), "low": min(rows, key=lambda r: r["price"]), "span": [rows[-1]["date"], latest["date"]]}
    return summary, out


def komis(cfg, now, previous, http):
    prev = {x["id"]: x for x in (previous or {}).get("prices", []) if isinstance(x, dict) and x.get("id")}
    prev_events = [e for e in (previous or {}).get("events", []) if isinstance(e, dict)]
    stamp = now.isoformat(timespec="seconds")
    rules = cfg.get("priceSignals", {})
    r, err = http.call("GET", KOMIS_PAGE)  # session cookie
    hdr = {**UA, "X-Requested-With": "XMLHttpRequest", "Referer": KOMIS_PAGE}
    prices, events, checks = [], [], []
    for c in cfg["commodities"]:
        old = prev.get(c["id"])
        try:
            if err:
                raise RuntimeError(err)
            cr, e = http.call("POST", KOMIS_CRTR, data={"HP000": c["group"], "mnrkndUnqCd": c["code"]}, headers=hdr)
            if e:
                raise RuntimeError(e)
            crtr = next((x for x in (cr.json().get("data") or []) if str(x.get("cdVal", "")).startswith(c["basis"])), None)
            if not crtr:
                raise RuntimeError(f"가격 기준 '{c['basis']}' 없음")
            y0 = c["since"][:4]
            pr, e = http.call("POST", KOMIS_PRICE, headers=hdr, timeout=60, data={
                "mnrkndUnqRadioCd": c["code"], "srchMnrkndUnqCd": c["code"], "srchPrcCrtr": crtr["cdKey"], "srchAvgOpt": "DAY",
                "srchField": "year", "srchStartDate": y0, "srchEndDate": str(now.year), "srchCompareMnrkndUnqCd": "",
                "lmeInvt": "Y" if c.get("lme") else "N"})
            if e:
                raise RuntimeError(e)
            body = pr.json()
            info = ((body.get("dataAvg") or {}).get("INFO") or ((body.get("dataAvg") or {}).get("stdMap") or {}).get("INFO") or {})
            rows = komis_rows(body, c["since"])
            if not rows:
                raise RuntimeError("가격 행 없음")
        except Exception as ex:  # noqa: BLE001 — 미확인
            checks.append({"source": f"KOMIS {c['name']}", "status": "failed", "error": str(ex)[:120]})
            if old:
                prices.append({**old, "stale": True})
            continue
        summary, sig = price_signals(c, rows, rules)
        unit = f"{info.get('prcUnitCdNm') or ''}/{info.get('weigUnitCd') or ''}".strip("/")
        prices.append({"id": c["id"], "name": c["name"], "basis": crtr["cdVal"], "basisDetail": info.get("prcCrtr"), "source": info.get("archNm"),
                       "unit": unit, "beats": c.get("beats", []), "since": c["since"], "sinceNote": c.get("sinceNote"),
                       "summary": summary, "signals": sig, "rows": rows[:KEEP_ROWS]})
        checks.append({"source": f"KOMIS {c['name']}", "status": "ok", "rows": len(rows), "latest": rows[0]["date"]})
        repeat = dt.timedelta(days=rules.get("repeatDays", 14))
        for s in sig:
            recent = any(e.get("commodity") == c["id"] and e.get("signal") == s["kind"] and
                         now - dt.datetime.fromisoformat(e["detectedAt"]) < repeat for e in prev_events + events)
            if recent:
                continue
            events.append({"id": f"px:{c['id']}:{s['kind']}:{rows[0]['date']}", "kind": "원자재 가격", "signal": s["kind"], "commodity": c["id"],
                           "company": "·".join(c.get("beats", [])), "detectedAt": stamp, "priceDate": rows[0]["date"],
                           "text": f"{c['name']}({crtr['cdVal']}, {unit}) {rows[0]['price']:,.2f} · {s['text']}"})
    return prices, events, checks


# ---------- 산업통상부 보도·참고자료 ----------

MOTIR = "https://www.motir.go.kr"
MOTIR_LIST = MOTIR + "/kor/article/ATCL3f49a5a8c"
MOTIR_PAGES = 2
MOTIR_KEEP_DAYS = 60
TOPIC = re.compile(r"자동차|완성차|부품|모빌리티|미래차|전기차|수소차|철강|강판|강관|철근|아연|비철|구리|알루미늄|광물|희토류|전력|변압기|전선|케이블|송전|"
                   r"전력망|원전|원자력|수소|석유화학|화학|석유|정유|나프타|에틸렌|원유|국제유가|정제마진|배터리|이차전지|무역위|덤핑|상계|세이프가드|관세|통상|수출입|공급망|타이어|소재")
TRADE_TITLE = re.compile(r"^(\d{4})년\s*(\d{1,2})월\s*수출입\s*동향$")
# 출입 업종 낱말이 있어도 업종 밖인 보도자료(10-31 운영: 「통상교섭본부장, K-콘텐츠 기업과…」·「글로벌 화학 기업 독일 머크, 대전 바이오
# 원부자재…」·「자동차·가전부터 한우·수산물까지…최대 50% 할인」이 출입 업종으로 잡혔다). 출입처 이름이 나오면 그대로 둔다.
OFF_BEAT = re.compile(r"콘텐츠|바이오|제약|의약|한우|수산물|농식품|관광|게임|뷰티|페스티벌|할인\s*행사|사회공헌")
NOT_TOPIC = re.compile(r"통상교섭본부장|통상차관보")  # 직함 속 '통상'은 업종 낱말이 아니다


def motir_topic(title):
    return bool(TOPIC.search(NOT_TOPIC.sub(" ", title))) and not OFF_BEAT.search(title)
TRADE_ITEMS = ("자동차", "자동차부품", "철강", "비철금속", "석유화학", "석유제품", "이차전지", "전기기기", "일반기계", "선박")


def parse_motir_list(text):
    """Server HTML of the board (the data-cell-header labels are added later by the page script, so cells are read by position:
    번호, 분류, 제목, 담당부서, 등록일, 조회수, 첨부파일)."""
    body = text.split("<tbody", 1)[-1].split("</tbody>", 1)[0]
    rows = []
    for row in re.split(r"<tr[\s>]", body)[1:]:
        link = re.search(r'<a href="(/kor/article/ATCL3f49a5a8c/(\d+)/view)[^"]*"[^>]*>(.*?)</a>', row, re.S)
        if not link:
            continue
        cells = [_norm(re.sub(r"(?s)<[^>]+>", " ", c)) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        di = next((i for i, c in enumerate(cells) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", c)), None)
        kind = re.search(r'class="badge-category"[^>]*>\s*<i>([^<]+)</i>', row)
        attach = re.search(r'<a href="/attach/down/[^"]+" title="([^"]+)"', row)
        att = htmllib.unescape(attach.group(1)) if attach else ""
        embargo = re.search(r"\(([^()]{0,60}(?:조간|석간|엠바고)[^()]{0,60}(?:\([^()]*\)[^()]{0,40})*)\)", att)
        rows.append({"id": f"motir:{link.group(2)}", "title": _norm(re.sub(r"(?s)<[^>]+>", " ", link.group(3))),
                     "kind": kind.group(1).strip() if kind else "", "dept": cells[di - 1] if di else "", "date": cells[di] if di is not None else "",
                     "url": MOTIR + link.group(1), "embargo": embargo.group(1)[:120] if embargo else None})
    return rows


def _tight(t):
    """11-01 '10월 수출입 동향'부터 본문이 낱말마다 태그로 쪼개져 '10 월 수출 1,153 억 달러 (+93.7%) ,'·'( △ 44)'처럼 띄어 나온다.
    9월까지의 붙은 형식('9월 수출 1,209.4억 달러(+83.5%),')으로 되돌린다."""
    t = re.sub(r"(\d)\s+월", r"\1월", t)
    t = re.sub(r"\s*억\s*달러", "억 달러", t)
    t = re.sub(r"\(\s+", "(", t)
    t = re.sub(r"\s+\)", ")", t)
    t = re.sub(r"달러\s+\(", "달러(", t)
    t = re.sub(r"\s+([,%])", r"\1", t)
    return re.sub(r"△\s+", "△", t)


def parse_trade(text):
    """'○년 ○월 수출입 동향' body: totals and the main-items table (names then '값 (증감)' cells, in the same order)."""
    t = _tight(_norm(text))
    out = {}
    tot = re.search(r"\*\s*\d{1,2}월\s*수출\s*([\d,.]+)억\s*달러\(([+△\-]?[\d.]+)%\),\s*수입\s*([\d,.]+)억\s*달러\(([+△\-]?[\d.]+)%\)", t)
    if tot:
        out["exports"] = {"value": tot.group(1), "yoy": tot.group(2).replace("△", "-")}
        out["imports"] = {"value": tot.group(3), "yoy": tot.group(4).replace("△", "-")}
    seg = re.search(r"【\s*\d{1,2}월\s*\d+\s*대\s*주요\s*품목별\s*수출액[^】]*】(.*?)(?:\(IT\)|【)", t)
    items = {}
    if seg:
        chunk = seg.group(1).replace("총 수출액", "총수출액")
        chunk = re.sub(r"([\d,.]+)\s+([+△\-][\d.]+)\s*$", r"\1 (\2)", chunk.strip())  # 10월: 끝의 총 수출액이 '1,153 +94'(괄호 없음)
        names = re.findall(r"[가-힣]+", re.sub(r"[\d,.]+\s*\([+△\-]?[\d.]+\)", " ", chunk))
        vals = re.findall(r"([\d,.]+)\s*\(([+△\-]?[\d.]+)\)", chunk)
        if names and len(names) == len(vals):
            for n, (v, y) in zip(names, vals):
                if n in TRADE_ITEMS:
                    items[n] = {"value": v, "yoy": y.replace("△", "-")}
        else:
            out["tableError"] = f"표 해석 실패(이름 {len(names)}·값 {len(vals)})"
    for n in TRADE_ITEMS:  # prose fallback: '자동차(60.5억 달러, △5.5%)'
        if n in items:
            continue
        m = re.search(rf"(?<![가-힣]){n}(?:\s*수출)?\s*\(([\d,.]+)억\s*달러,\s*([+△\-]?[\d.]+)%\)", t)
        if m:
            items[n] = {"value": m.group(1), "yoy": m.group(2).replace("△", "-"), "from": "본문"}
    out["items"] = items
    return out


def motir(cfg, now, previous, http):
    prev = {x["id"]: x for x in (previous or {}).get("motir", []) if isinstance(x, dict) and x.get("id")}
    stamp = now.isoformat(timespec="seconds")
    patterns = company_patterns(cfg)
    rows, err = [], None
    for page in range(1, MOTIR_PAGES + 1):
        r, err = http.call("GET", MOTIR_LIST, params={"pageIndex": page})
        if err:
            break
        got = parse_motir_list(r.text)
        if not got:
            if page == 1:
                err = "목록 형식(행 없음)"  # the first page always has rows; later pages may simply end
            break
        rows += got
    kept = dict(prev)
    for x in rows:
        trade = TRADE_TITLE.match(x["title"])
        names = sorted({c for c, rx, _ in patterns if rx.search(x["title"])})
        if not (trade or names or motir_topic(x["title"])):
            continue
        old = prev.get(x["id"])
        row = {**x, "companies": names, "trade": (old or {}).get("trade"), "firstSeen": (old or {}).get("firstSeen") or stamp,
               "isNew": bool(previous) and old is None}
        stale = row["trade"] and (row["trade"].get("error") or row["trade"].get("tableError") or not row["trade"].get("exports"))
        if trade and (not row["trade"] or stale):  # 해석 실패·조회 실패분은 다음 실행에서 다시 읽는다
            d, e = http.call("GET", x["url"])
            row["trade"] = {"period": f"{trade.group(1)}-{int(trade.group(2)):02d}", **(parse_trade(re.sub(r"(?s)<[^>]+>", " ", d.text)) if not e else {"error": e})}
        kept[x["id"]] = row
    refresh_names(kept, patterns, all_names=True)
    keep_from = (now.date() - dt.timedelta(days=MOTIR_KEEP_DAYS)).isoformat()
    # 예전 실행이 남긴 업종 밖 줄도 같은 기준으로 다시 거른다
    items = sorted((x for x in kept.values() if str(x.get("date") or "") >= keep_from
                    and (TRADE_TITLE.match(str(x.get("title") or "")) or x.get("companies") or motir_topic(str(x.get("title") or "")))),
                   key=lambda x: (x.get("date") or "", x["id"]), reverse=True)
    status = "failed" if err and not rows else ("partial" if err else "ok")
    return items, {"source": "산업통상부 보도자료", "status": status, "listed": len(rows), "kept": sum(1 for x in items if x["id"] in {r["id"] for r in rows}),
                   **({"error": err} if err else {})}


# ---------- 공정위 보도·참고·설명자료 ----------
# 정책브리핑(korea.kr) RSS는 2026-07-01 중단, 공공데이터포털 정책브리핑 API(policyNewsService2)는 '서비스 없거나 폐기됨'(코드 12, 11-01 확인)이라
# 공정위 누리집 게시판 목록 첫 쪽들을 직접 읽는다(robots.txt는 /www/search.do만 막음). 보도자료는 보통 의결서 공개보다 몇 달 먼저 나온다.

FTC_HOME = "https://www.ftc.go.kr/www/"
FTC_PRESS = FTC_HOME + "selectBbsNttList.do"
FTC_PRESS_VIEW = FTC_HOME + "selectBbsNttView.do"
FTC_BOARDS = (("12", "01,02", 2, "보도·참고자료"), ("13", "03", 1, "설명자료"))  # key, searchCtgry, 읽을 쪽 수, 이름
FTC_PRESS_KEEP_DAYS = 60
FTC_TOPIC = re.compile(r"자동차|완성차|차량|부품|철강|강판|강관|철근|고철|비철|아연|구리|전력|변압기|전선|케이블|"
                       r"석유화학|화학|석유|정유|타이어|배터리|이차전지|수소|원전")
_COMMENT = re.compile(r"(?s)<!--.*?-->")


def _cell(html):
    return _norm(re.sub(r"(?s)<[^>]+>", " ", _COMMENT.sub(" ", html)))


def parse_ftc_press(text, key, ctg):
    """공정위 게시판 목록(서버 HTML): 번호, 분류(보도·참고·설명), 제목, 담당부서, 등록일, 첨부."""
    body = text.split("<tbody", 1)[-1].split("</tbody>", 1)[0]
    rows = []
    for row in re.split(r"<tr[\s>]", body)[1:]:
        link = re.search(r'<a href="\./selectBbsNttView\.do\?[^"]*?nttSn=(\d+)[^"]*"[^>]*>(.*?)</a>', row, re.S)
        if not link:
            continue
        cells = [_cell(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        di = next((i for i, c in enumerate(cells) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", c)), None)
        title = re.sub(r"^\d{6,8}\s+", "", _cell(link.group(2)))  # 설명자료 앞의 '20261029 ' 같은 날짜
        rows.append({"id": f"ftcpress:{link.group(1)}", "title": title, "kind": cells[1] if len(cells) > 1 else "",
                     "dept": cells[di - 1] if di else "", "date": cells[di] if di is not None else "",
                     "url": f"{FTC_PRESS_VIEW}?bordCd=3&key={key}&searchCtgry={ctg}&nttSn={link.group(1)}"})
    return rows


def ftc_press(cfg, now, previous, http):
    had = isinstance((previous or {}).get("ftcPress"), list)  # 이 구역 첫 실행은 모두 기준선(신규 표시 없음)
    prev = {x["id"]: x for x in (previous or {}).get("ftcPress", []) if isinstance(x, dict) and x.get("id")}
    stamp = now.isoformat(timespec="seconds")
    patterns = company_patterns(cfg)
    rows, errs, seen = [], [], set()
    for key, ctg, pages, label in FTC_BOARDS:
        for page in range(1, pages + 1):
            r, err = http.call("GET", FTC_PRESS, params={"bordCd": "3", "key": key, "searchCtgry": ctg, "pageIndex": page})
            if err:
                errs.append(f"{label} {err}")
                break
            got = [x for x in parse_ftc_press(r.text, key, ctg) if x["id"] not in seen]
            if not got:
                if page == 1:
                    errs.append(f"{label} 목록 형식(행 없음)")  # 첫 쪽에는 늘 글이 있다
                break
            seen.update(x["id"] for x in got)
            rows += got
    kept = dict(prev)
    for x in rows:
        names = sorted({c for c, rx, rel in patterns if not rel and rx.search(x["title"])})
        related = sorted({c for c, rx, rel in patterns if rel and rx.search(x["title"])} - set(names))
        if not (names or related or FTC_TOPIC.search(x["title"])):
            continue
        old = prev.get(x["id"])
        kept[x["id"]] = {**x, "companies": names, "related": related, "firstSeen": (old or {}).get("firstSeen") or stamp,
                         "isNew": had and old is None}
    refresh_names(kept, patterns, related=True)
    keep_from = (now.date() - dt.timedelta(days=FTC_PRESS_KEEP_DAYS)).isoformat()
    items = sorted((x for x in kept.values() if str(x.get("date") or "") >= keep_from),
                   key=lambda x: (x.get("date") or "", x["id"]), reverse=True)
    status = "failed" if errs and not rows else ("partial" if errs else "ok")
    listed = {x["id"] for x in rows}
    return items, {"source": "공정위 보도자료", "status": status, "listed": len(rows), "kept": sum(1 for x in items if x["id"] in listed),
                   **({"error": "; ".join(errs)} if errs else {})}


# ---------- 정책브리핑 부처별 보도자료(기후에너지환경부·국토교통부·관세청·조달청·고용노동부 — data/kr_signals.json briefing) ----------
# 부처 누리집이 GitHub 러너에서 막힌 곳(me.go.kr 접속 실패)은 정책브리핑 목록 쪽을 부처 코드로 걸러 읽는다(robots.txt 전부 허용).
# 정책브리핑은 2026-07-01 RSS를 '저작권 등 권리 보호'로 끊었다 — 제목·날짜·부처·주소만 남기고 본문·요약은 남기지 않는다.

BRIEFING = "https://www.korea.kr"
BRIEFING_LIST = BRIEFING + "/briefing/pressReleaseList.do"
BRIEFING_KEEP_DAYS = 60
_BRIEF_ROW = re.compile(r'<a href="/briefing/pressReleaseView\.do\?newsId=(\d+)[^"]*"[^>]*>(.*?)</a>', re.S)


def parse_briefing(text):
    rows = []
    for m in _BRIEF_ROW.finditer(text):
        inner = m.group(2)
        title = re.search(r"<strong[^>]*>(.*?)</strong>", inner, re.S)
        src = re.search(r'<span class="source">\s*<span>\s*([\d.\-]+)\s*</span>\s*<span>\s*([^<]+?)\s*</span>', inner, re.S)
        if not (title and src):
            continue
        rows.append({"id": f"briefing:{m.group(1)}", "title": _cell(title.group(1)), "date": src.group(1).replace(".", "-"),
                     "ministry": _norm(src.group(2)), "url": f"{BRIEFING}/briefing/pressReleaseView.do?newsId={m.group(1)}"})
    return rows


def briefing(cfg, now, previous, http):
    bc = cfg.get("briefing") or {}
    prev = {x["id"]: x for x in (previous or {}).get("briefing", []) if isinstance(x, dict) and x.get("id")}
    # 부처마다 처음 읽은 실행은 기준선(신규 표시 없음) — 11-01 관세청·조달청을 더하자 첫 실행 줄이 [신규]로 떴다.
    # briefingRead가 없던 예전 결과는 저장된 줄의 부처를 이미 읽은 부처로 본다.
    seen_before = set((previous or {}).get("briefingRead") or []) | {x.get("ministry") for x in prev.values()}
    read_ok = set()
    stamp = now.isoformat(timespec="seconds")
    patterns = company_patterns(cfg)
    rows, errs = [], []
    topics = {}
    for mi in bc.get("ministries", []):
        topics[mi["name"]] = re.compile(mi["topic"])
        for page in range(1, int(bc.get("pages", 2)) + 1):
            r, err = http.call("GET", BRIEFING_LIST, params={"repCodeType": mi["code"][0], "repCode": mi["code"], "pageIndex": page})
            if err:
                errs.append(f"{mi['name']} {err}")
                break
            got = parse_briefing(r.text)
            wrong = [x for x in got if x["ministry"] != mi["name"]]
            if page == 1 and (not got or wrong):  # 거르기가 풀리면 다른 부처가 섞여 나온다 — 그 쪽은 버리고 미확인
                errs.append(f"{mi['name']} 목록 형식({'행 없음' if not got else '다른 부처 섞임'})")
                break
            rows += [x for x in got if x["ministry"] == mi["name"]]
            read_ok.add(mi["name"])
            if not got:
                break
    def on_topic(x):  # 업종 낱말이 있어도 할인 행사·한우 같은 업종 밖 공동 보도자료는 뺀다(산업부 구역과 같은 기준)
        t = topics.get(x.get("ministry"))
        title = str(x.get("title") or "")
        return bool(t and t.search(title)) and not OFF_BEAT.search(title)

    kept = dict(prev)
    for x in rows:
        names = sorted({c for c, rx, rel in patterns if not rel and rx.search(x["title"])})
        if not (names or on_topic(x)):
            continue
        old = prev.get(x["id"])
        kept[x["id"]] = {**x, "companies": names, "firstSeen": (old or {}).get("firstSeen") or stamp,
                         "isNew": x["ministry"] in seen_before and old is None}
    keep_from = (now.date() - dt.timedelta(days=BRIEFING_KEEP_DAYS)).isoformat()

    refresh_names(kept, patterns)
    # 설정 낱말을 좁히면 예전 실행이 남긴 줄도 같은 기준으로 다시 거른다
    items = sorted((x for x in kept.values() if str(x.get("date") or "") >= keep_from and (x.get("companies") or on_topic(x))),
                   key=lambda x: (x.get("date") or "", x["id"]), reverse=True)
    listed = {x["id"] for x in rows}
    status = "unset" if not bc.get("ministries") else ("failed" if errs and not rows else ("partial" if errs else "ok"))
    return items, {"source": "정책브리핑 부처 보도자료", "status": status, "listed": len(rows), "kept": sum(1 for x in items if x["id"] in listed),
                   "read": sorted(n for n in seen_before | read_ok if n), **({"error": "; ".join(errs)} if errs else {})}


# ---------- 시·도 보도자료(울산·충남·전남광주 — data/kr_signals.json provinces) ----------
# 출입처 공장이 있는 시·도는 투자협약·증설·산업위기 대응을 회사 공시·중앙 보도보다 먼저 발표하기도 한다. 제목·날짜·부서·주소만 남긴다.
# 러너에 따라 접속이 막히는 날이 있다(11-01 probe 87·88) — 실패한 시·도는 미확인, 이전 줄 유지.


def parse_province(text, site):
    body = text.split("<tbody", 1)[-1].split("</tbody>", 1)[0]
    rows = []
    for row in re.split(r"<tr[\s>]", body)[1:]:
        link = re.search(rf'<a[^>]+href="([^"]*[?&](?:amp;)?{re.escape(site["idParam"])}=(\d+)[^"]*)"[^>]*>(.*?)</a>', row, re.S)
        if not link:
            continue
        cells = [_cell(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        di = next((i for i, c in enumerate(cells) if re.fullmatch(r"\d{4}[.\-]\d{2}[.\-]\d{2}", c)), None)
        title = _cell(link.group(3))
        dept = cells[di - 1] if di else ""
        rows.append({"id": f"province:{site['name']}:{link.group(2)}", "site": site["name"], "title": title,
                     "dept": "" if dept == title else dept,  # 전남광주 목록은 부서 칸 없이 제목 다음이 날짜
                     "date": cells[di].replace(".", "-") if di is not None else "",
                     "url": urljoin(site["list"], htmllib.unescape(link.group(1)))})
    return rows


def province(cfg, now, previous, http):
    pc = cfg.get("provinces") or {}
    prev = {x["id"]: x for x in (previous or {}).get("province", []) if isinstance(x, dict) and x.get("id")}
    seen_before = set((previous or {}).get("provinceRead") or []) | {x.get("site") for x in prev.values()}
    invest, industry = re.compile(pc.get("invest") or r"(?!)"), re.compile(pc.get("industry") or r"(?!)")
    stamp = now.isoformat(timespec="seconds")
    patterns = company_patterns(cfg)
    rows, errs, read_ok = [], [], set()
    for site in pc.get("sites", []):
        got_ids = set()
        for page in range(1, int(site.get("pages", 1)) + 1):
            # 쪽 넘김 칸 이름은 시·도마다 다르다(11-01 probe 89: 울산 listForm 'page', 충남 'pageIndex'·'pageUnit')
            params = {**(site.get("params") or {}), **({site.get("pageParam", "pageIndex"): page} if page > 1 else {})}
            r, err = http.call("GET", site["list"], params=params or None, timeout=30)
            if err:
                errs.append(f"{site['name']} {err}")
                break
            got = [x for x in parse_province(r.text, site) if x["id"] not in got_ids]
            if not got:
                if page == 1:
                    errs.append(f"{site['name']} 목록 형식(행 없음)")
                break  # 쪽 번호가 무시되면 같은 줄만 다시 온다
            got_ids.update(x["id"] for x in got)
            rows += got
            read_ok.add(site["name"])

    def on_topic(x):
        t = str(x.get("title") or "")
        return bool(invest.search(t) and industry.search(t)) and not OFF_BEAT.search(t)

    kept = dict(prev)
    for x in rows:
        names = sorted({c for c, rx, rel in patterns if not rel and rx.search(x["title"])})
        if not (names or on_topic(x)):
            continue
        old = prev.get(x["id"])
        kept[x["id"]] = {**x, "companies": names, "firstSeen": (old or {}).get("firstSeen") or stamp,
                         "isNew": x["site"] in seen_before and old is None}
    refresh_names(kept, patterns)
    keep_from = (now.date() - dt.timedelta(days=BRIEFING_KEEP_DAYS)).isoformat()
    items = sorted((x for x in kept.values() if str(x.get("date") or "") >= keep_from and (x.get("companies") or on_topic(x))),
                   key=lambda x: (x.get("date") or "", x["id"]), reverse=True)
    listed = {x["id"] for x in rows}
    status = "unset" if not pc.get("sites") else ("failed" if errs and not rows else ("partial" if errs else "ok"))
    return items, {"source": "시·도 보도자료", "status": status, "listed": len(rows), "kept": sum(1 for x in items if x["id"] in listed),
                   "read": sorted(n for n in seen_before | read_ok if n), **({"error": "; ".join(errs)} if errs else {})}


# ---------- 나라장터 낙찰(출입처가 낙찰자) ----------
# 조달청 낙찰정보 서비스. 낙찰자 칸에 출입처 법인명이 있는 줄만 남긴다(공정위 이름표·이름 규칙 — '세아화학'·'씨엘에스푸드'는 안 걸림).
# 낙찰은 계약 체결이 아니고 한전 자체 조달·수의계약은 없다. 사업자번호(공개 법인 번호)는 같은 이름 다른 회사 확인용으로 남긴다.

G2B_AWARD = "https://apis.data.go.kr/1230000/as/ScsbidInfoService"
G2B_ROWS = 999
G2B_MAX_PAGES = 4
G2B_KEEP_DAYS = 60


def _won(v):
    try:
        return int(float(str(v).replace(",", "")))
    except (TypeError, ValueError):
        return None


def g2b_awards(cfg, key, now, previous, http):
    gc = cfg.get("g2bAwards") or {}
    had = isinstance((previous or {}).get("g2bAwards"), list)  # 이 구역 첫 실행은 기준선
    prev = {x["id"]: x for x in (previous or {}).get("g2bAwards", []) if isinstance(x, dict) and x.get("id")}
    if not key:
        return list(prev.values()), {"source": "나라장터 낙찰", "status": "unset", "error": "G2B_API_KEY·CUSTOMS_API_KEY 미설정"}
    stamp = now.isoformat(timespec="seconds")
    patterns = company_patterns(cfg)
    start = (now - dt.timedelta(days=int(gc.get("days", 3)))).strftime("%Y%m%d0000")
    end = now.strftime("%Y%m%d%H%M")
    big = int(gc.get("bigWon", 1_000_000_000))
    kept, errs, read, found = dict(prev), [], 0, set()
    for kind, op in (gc.get("ops") or {}).items():
        got, total = [], None
        for page in range(1, G2B_MAX_PAGES + 1):
            r, err = http.call("GET", f"{G2B_AWARD}/{op}", params={"serviceKey": key, "numOfRows": G2B_ROWS, "pageNo": page, "inqryDiv": "1",
                                                                  "inqryBgnDt": start, "inqryEndDt": end, "type": "json"}, timeout=60)
            if err:
                errs.append(f"{kind} {err}")
                break
            try:
                j = r.json()
            except ValueError:
                errs.append(f"{kind} 응답 형식(JSON 아님)")
                break
            head = (j.get("response") or {}).get("header") or {}
            body = (j.get("response") or {}).get("body") or {}
            if str(head.get("resultCode")) not in ("00", "0"):
                errs.append(f"{kind} 결과코드 {head.get('resultCode')}")
                break
            items = body.get("items") or []
            if isinstance(items, dict):
                items = items.get("item") or []
            if isinstance(items, dict):
                items = [items]
            total = int(body.get("totalCount") or 0)
            got += items
            if len(got) >= total or not items:
                break
        else:
            if total is not None and len(got) < total:
                errs.append(f"{kind} {total}건 중 {len(got)}건만 읽음(쪽 한도)")
        read += len(got)
        for x in got:
            winner = _norm(x.get("bidwinnrNm"))
            names = sorted({c for c, rx, rel in patterns if not rel and rx.search(winner)})
            related = sorted({c for c, rx, rel in patterns if rel and rx.search(winner)} - set(names))
            if not (names or related):
                continue
            iid = "g2baward:" + "-".join(str(x.get(k) or "") for k in ("bidNtceNo", "bidNtceOrd", "bidClsfcNo", "rbidNo"))
            amount = _won(x.get("sucsfbidAmt"))
            found.add(iid)
            old = prev.get(iid)
            kept[iid] = {"id": iid, "kind": kind, "noticeNo": f"{x.get('bidNtceNo')}-{x.get('bidNtceOrd')}", "title": _norm(x.get("bidNtceNm"))[:160],
                         "winner": winner, "bizno": str(x.get("bidwinnrBizno") or ""), "companies": names, "related": related,
                         "amount": amount, "rate": str(x.get("sucsfbidRate") or ""), "buyer": _norm(x.get("dminsttNm")),
                         "date": str(x.get("fnlSucsfDate") or x.get("rlOpengDt") or "")[:10], "bidders": str(x.get("prtcptCnum") or ""),
                         "big": bool(names and amount and amount >= big),
                         "firstSeen": (old or {}).get("firstSeen") or stamp, "isNew": had and old is None}
    keep_from = (now.date() - dt.timedelta(days=G2B_KEEP_DAYS)).isoformat()
    items = sorted((x for x in kept.values() if str(x.get("date") or "") >= keep_from), key=lambda x: (x.get("date") or "", x["id"]), reverse=True)
    status = "failed" if errs and not read else ("partial" if errs else "ok")
    return items, {"source": "나라장터 낙찰", "status": status, "read": read, "kept": len(found),
                   **({"error": "; ".join(errs)} if errs else {})}


# ---------- 나라장터 계약(출입처가 계약 상대 업체) ----------
# 12-01: 조달청 나라장터 계약정보서비스(data.go.kr 15129427, /1230000/ao/CntrctInfoService — 기자 활용신청 12-01, G2B_API_KEY로 승인 확인).
# 낙찰 목록에 없는 수의계약·단가계약(관급 철근·전선 등)과 실제 계약 금액이 나온다. 업체 칸(corpList)은
# '[순번^주계약업체^국내^업체명^대표자^업체구분^코드^업체명^^사업자번호]'(공동계약이면 여러 묶음) — 이름 규칙(공정위 이름표)으로 출입처를 고른다.
# 12-01 탐침: 등록일시 기준 하루 물품 약 4천~8천·공사 약 8천·용역 약 8천 건(999줄씩 쪽). 개발 계정 하루 1,000회 — 실행마다
# 지난 실행 이후(겹침 30분)만 읽고, 업무마다 끝까지 읽은 때만 다음 시작점을 옮긴다.
G2B_CONTRACT = "https://apis.data.go.kr/1230000/ao/CntrctInfoService"
G2B_CONTRACT_MAX_PAGES = 15
G2B_CONTRACT_KEEP_DAYS = 90
_CORP = re.compile(r"\[([^\[\]]*)\]")


def corp_entries(text):
    """업체 칸 → [{name, bizno, role}] (빈 이름은 뺀다)."""
    out = []
    for m in _CORP.finditer(str(text or "")):
        parts = m.group(1).split("^")
        name = _norm(parts[3] if len(parts) > 3 and parts[3] else (parts[7] if len(parts) > 7 else ""))
        if name:
            out.append({"name": name, "bizno": re.sub(r"\D", "", parts[9]) if len(parts) > 9 else "", "role": parts[1] if len(parts) > 1 else ""})
    return out


def buyer_names(text):
    names = []
    for m in _CORP.finditer(str(text or "")):
        parts = m.group(1).split("^")
        n = _norm(parts[2]) if len(parts) > 2 else ""
        if n and n not in names:
            names.append(n)
    return names


def g2b_contracts(cfg, key, now, previous, http):
    gc = cfg.get("g2bContracts") or {}
    had = isinstance((previous or {}).get("g2bContracts"), list)  # 이 구역 첫 실행은 기준선
    prev = {x["id"]: x for x in (previous or {}).get("g2bContracts", []) if isinstance(x, dict) and x.get("id")}
    cursor = dict((previous or {}).get("g2bContractsCursor") or {})
    if not key:
        return list(prev.values()), cursor, {"source": "나라장터 계약", "status": "unset", "error": "G2B_API_KEY 미설정"}
    stamp = now.isoformat(timespec="seconds")
    patterns = company_patterns(cfg)
    big = int(gc.get("bigWon", 1_000_000_000))
    end = now.strftime("%Y%m%d%H%M")
    floor = now - dt.timedelta(days=int(gc.get("maxDays", 2)))
    kept, errs, read, found = dict(prev), [], 0, set()
    # 계약참조번호(cntrctRefNo)가 같은 줄은 같은 계약의 차수·변경이다(12-01 탐침: 하루 공사 2,997줄 중 참조번호를 나눠 쓰는 묶음 351 —
    # '같은 제목·업체·수요기관' 묶음 377과 거의 같다. 운영: 효성중공업 「광주제1하수처리장 … DCS 부품 개량 공사」가 R26TE20390721(약 0.6억)
    # 뒤 R26TE20431170(약 1억)으로 다시 올라왔다). 새 계약번호라도 참조번호가 앞 줄과 같으면 새 항목이 아니라 그 계약의 변경으로 본다
    by_ref = {}
    for r in sorted(prev.values(), key=lambda r: str(r.get("firstSeen") or "")):
        if r.get("ref"):
            by_ref[r["ref"]] = r
    for kind, op in (gc.get("ops") or {}).items():
        try:
            since = dt.datetime.strptime(cursor[kind], "%Y%m%d%H%M").replace(tzinfo=KST) - dt.timedelta(minutes=30)
        except (KeyError, TypeError, ValueError):
            since = now - dt.timedelta(days=1)
        start = max(since, floor).strftime("%Y%m%d%H%M")
        got, total, broke = [], None, False
        for page in range(1, G2B_CONTRACT_MAX_PAGES + 1):
            r, err = http.call("GET", f"{G2B_CONTRACT}/{op}", params={"serviceKey": key, "numOfRows": G2B_ROWS, "pageNo": page, "inqryDiv": "1",
                                                                     "inqryBgnDt": start, "inqryEndDt": end, "type": "json"}, timeout=60)
            if err:
                errs.append(f"{kind} {err}")
                broke = True
                break
            try:
                j = r.json()
            except ValueError:
                errs.append(f"{kind} 응답 형식(JSON 아님)")
                broke = True
                break
            head = (j.get("response") or {}).get("header") or {}
            body = (j.get("response") or {}).get("body") or {}
            if str(head.get("resultCode")) not in ("00", "0"):
                errs.append(f"{kind} 결과코드 {head.get('resultCode')}")
                broke = True
                break
            items = body.get("items") or []
            if isinstance(items, dict):
                items = items.get("item") or []
            if isinstance(items, dict):
                items = [items]
            total = int(body.get("totalCount") or 0)
            got += items
            if len(got) >= total or not items:
                break
        else:
            if total is not None and len(got) < total:
                errs.append(f"{kind} {total}건 중 {len(got)}건만 읽음(쪽 한도 — 다음 실행에서 이어 읽음)")
                broke = True
        if not broke:
            cursor[kind] = end
        read += len(got)
        for x in got:
            corps = corp_entries(x.get("corpList"))
            hit = []
            for c in corps:
                names = sorted({co for co, rx, rel in patterns if not rel and rx.search(c["name"])})
                related = sorted({co for co, rx, rel in patterns if rel and rx.search(c["name"])} - set(names))
                if names or related:
                    hit.append((c, names, related))
            if not hit or not x.get("untyCntrctNo"):
                continue
            iid = f"g2bcntrct:{x.get('untyCntrctNo')}"
            amount, total_amt = _won(x.get("thtmCntrctAmt")), _won(x.get("totCntrctAmt"))
            top = max(v for v in (amount or 0, total_amt or 0))
            names = sorted({n for _, ns, _ in hit for n in ns})
            related = sorted({n for _, _, rs in hit for n in rs} - set(names))
            found.add(iid)
            old = prev.get(iid)
            rec = {"id": iid, "kind": kind, "contractNo": str(x.get("untyCntrctNo")), "title": _norm(x.get("cntrctNm") or x.get("cnstwkNm"))[:160],
                   "corp": "·".join(c["name"] for c, _, _ in hit)[:120], "bizno": ",".join(c["bizno"] for c, _, _ in hit if c["bizno"]),
                   "partners": len(corps), "companies": names, "related": related, "amount": amount, "total": total_amt,
                   "method": _norm(x.get("cntrctCnclsMthdNm"))[:30], "buyer": "·".join(buyer_names(x.get("dminsttList")))[:120],
                   "agency": _norm(x.get("cntrctInsttNm"))[:60], "date": str(x.get("cntrctCnclsDate") or x.get("cntrctDate") or "")[:10],
                   "period": _norm(x.get("cntrctPrd"))[:40], "noticeNo": str(x.get("ntceNo") or ""), "longTerm": _norm(x.get("lngtrmCtnuDivNm"))[:20],
                   "registered": str(x.get("rgstDt") or "")[:19], "big": bool(names and top >= big),
                   "firstSeen": (old or {}).get("firstSeen") or stamp, "isNew": (old or {}).get("isNew", had and old is None)}
            ref = str(x.get("cntrctRefNo") or "").strip()
            if ref:
                rec["ref"] = ref
            twin = by_ref.get(ref) if ref and old is None else None
            if twin is not None and twin.get("id") != iid and (set(twin.get("companies") or []) | set(twin.get("related") or [])) & set(names + related):
                rec.update(isNew=False, sameRef=twin.get("contractNo"))
                if twin.get("amount") not in (None, amount) and amount is not None:
                    rec.update(prevAmount=twin.get("amount"), changedAt=stamp)
            elif old and old.get("amount") not in (None, amount) and amount is not None:
                rec.update(prevAmount=old.get("amount"), changedAt=stamp)
            elif old and old.get("prevAmount") is not None:
                rec.update(prevAmount=old["prevAmount"], changedAt=old.get("changedAt"))
            if old and old.get("sameRef"):
                rec["sameRef"] = old["sameRef"]
            kept[iid] = rec
            if ref:
                by_ref[ref] = rec
    keep_from = (now.date() - dt.timedelta(days=G2B_CONTRACT_KEEP_DAYS)).isoformat()
    # 계약일이 오래돼도 이번에 등록된 줄(변경계약 등 — 12-01 탐침: 하루치 4건 중 1건)은 처음 본 날로 남긴다
    items = sorted((x for x in kept.values() if max(str(x.get("date") or ""), str(x.get("firstSeen") or "")[:10]) >= keep_from),
                   key=lambda x: (x.get("date") or "", x["id"]), reverse=True)
    status = "failed" if errs and not read else ("partial" if errs else "ok")
    return items, cursor, {"source": "나라장터 계약", "status": status, "read": read, "kept": len(found),
                           **({"error": "; ".join(errs)} if errs else {})}


# ---------- run ----------

# ---------- 공정위 심의안건(전원회의·소회의 의안 게시판 — 심의 전에 사건명이 공개된다) ----------
# 12-01: 공정위 누리집 '심의안건'(www.ftc.go.kr/www/selectDlbrMtrList.do?key=9, robots.txt는 검색만 막음)은 전원회의·소회의 며칠 전
# 의안(사건번호·사건명·담당부서)을 한글 파일로 올린다 — 의결서·보도자료보다 먼저다(12-01 확인: 제33회 제3소회의 11-30 의안 11-27 등록,
# '2026신하1422 우람종합건설㈜의 시정조치불이행에 대한 건'). 한글 파일은 글자 사이에 빈칸이 끼어(배분 정렬) 이름을 글자마다 빈칸 허용으로 맞춘다.
# 의안 안내문: '공정위 기자단 규약에 따라 엠바고가 설정되어 있을 수 있음 — 기사화 전 대변인실 문의'.
FTC_AGENDA_LIST = FTC_HOME + "selectDlbrMtrList.do"
FTC_AGENDA_VIEW = FTC_HOME + "selectDlbrMtrView.do"
FTC_AGENDA_KEEP_DAYS = 60
FTC_AGENDA_BUDGET = 10
_AGENDA_ROW = re.compile(r'<tr>\s*<td>\s*(\d+)\s*</td>\s*<td>\s*([^<]+?)\s*</td>\s*<td class="p-subject">.*?dlbrMtrSn=(\d+)[^>]*>\s*<span[^>]*>\s*([^<]+?)\s*</span>'
                         r'.*?</td>\s*<td>\s*(\d{4}-\d\d-\d\d)\s*</td>\s*<td>[^<]*</td>\s*<td>\s*(\d{4}-\d\d-\d\d)\s*</td>', re.S)
_CASE_NO = re.compile(r"(?<![0-9])(20\d{2}\s?[가-힣]{2,3}\s?\d{4})(?![0-9])")
_CASE_END = re.compile(r"에\s?대\s?한\s?건|관련\s?동\s?의\s?의\s?결.{0,20}?건|신\s?청\s?의\s?건|요\s?청\s?에\s?대\s?한\s?건")


def parse_agenda_list(text):
    return [{"no": int(m.group(1)), "kind": _norm(m.group(2)), "sn": m.group(3), "title": _norm(m.group(4)), "date": m.group(5), "posted": m.group(6)}
            for m in _AGENDA_ROW.finditer(text or "")]


def spaced_rx(names):
    """한글 파일 글자 사이 빈칸(배분 정렬: '우 람종합건설')을 허용한 법인명 정규식 — 앞뒤 경계는 name_rx와 같다."""
    alts = sorted({re.sub(r"\s+", "", _norm(n)) for n in names}, key=len, reverse=True)
    body = "|".join(r"\s?".join(_dots(re.escape(ch)) for ch in a) for a in alts)
    return re.compile(rf"(?<![가-힣A-Za-z0-9])(?:{body}){PARTICLE}{EDGE}")


def agenda_cases(text):
    """의안 글자 → [{no, name}] — 사건번호부터 '…에 대한 건'까지(없으면 다음 사건번호 전 120자)."""
    t = re.sub(r"[\u3400-\u4dbf\u4e00-\u9fff]{2,}", " ", text or "")   # 한글 파일 제어 문자 찌꺼기(한자처럼 보임)
    t = re.sub(r"\s+", " ", t)
    marks = list(_CASE_NO.finditer(t))
    out = []
    for i, m in enumerate(marks):
        chunk = t[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(t)]
        chunk = re.sub(r"^\s*(?:\[[^\]]{1,6}\]\s*|\([^)]{1,8}\)\s*)*", "", chunk)
        end = _CASE_END.search(chunk)
        name = (chunk[:end.end()] if end else chunk[:120]).strip(" ,")
        out.append({"no": re.sub(r"\s", "", m.group(1)), "name": name})
    # 병합 심리(12-01 제33회 전원회의: '2026기결0601 2026기결0152 2026기결0153 2026기결0154 ㈜대한항공 등 5개 …에 대한 건')는 사건번호만
    # 잇달아 나오고 이름은 마지막에 한 번 — 이름 빈 사건은 뒤 사건의 이름을 함께 쓴다
    for i in range(len(out) - 2, -1, -1):
        if len(re.sub(r"[\s,·및]", "", out[i]["name"])) < 4 and out[i + 1]["name"]:
            out[i]["name"], out[i]["merged"] = out[i + 1]["name"], True
    return out


def agenda_text(raw):
    import kr_local_notice_watch as kl
    if raw[:2] == b"PK":
        return kl.hwpx_text(raw)
    if raw[:4] == b"\xd0\xcf\x11\xe0":
        return kl.hwp_text(raw)
    return None


def ftc_agenda(cfg, now, previous, http):
    had = isinstance((previous or {}).get("ftcAgenda"), list)   # 이 구역 첫 실행은 모두 기준선(신규 표시 없음)
    prev = {x["id"]: x for x in (previous or {}).get("ftcAgenda", []) if isinstance(x, dict) and x.get("id")}
    stamp = now.isoformat(timespec="seconds")
    f = cfg["ftc"]
    beat = [(c, spaced_rx(n)) for c, n in {**f["companies"], **f.get("legalOnly", {})}.items()]
    rel = [(c, spaced_rx(n)) for c, n in f.get("related", {}).items()]
    r, err = http.call("GET", FTC_AGENDA_LIST, params={"key": "9"})
    if err:
        return list(prev.values()), {"source": "공정위 심의안건", "status": "failed", "error": f"목록 {err}"}
    rows = parse_agenda_list(r.text)
    if not rows:
        return list(prev.values()), {"source": "공정위 심의안건", "status": "failed", "error": "목록 형식(행 없음)"}
    kept, read, errs = dict(prev), 0, []
    for x in rows:
        iid = f"ftcagenda:{x['sn']}"
        old = prev.get(iid)
        if old and not old.get("fileError"):
            continue
        if read >= FTC_AGENDA_BUDGET:
            errs.append("읽기 한도 — 다음 실행에서")
            break
        read += 1
        url = f"{FTC_AGENDA_VIEW}?key=9&dlbrMtrSn={x['sn']}"
        v, verr = http.call("GET", FTC_AGENDA_VIEW, params={"key": "9", "dlbrMtrSn": x["sn"]})
        link = re.search(r'href="(/downloadPrgrmAtflFile\.do\?[^"]+)"', v.text) if v is not None else None
        cases, ferr = [], verr or (None if link else "첨부 없음")
        if link:
            fr, ferr = http.call("GET", "https://www.ftc.go.kr" + htmllib.unescape(link.group(1)), headers={**UA, "Referer": url}, timeout=60)
            if fr is not None:
                try:
                    text = agenda_text(fr.content)
                    ferr = None if text else "파일 형식 미상(hwp·hwpx 아님)"
                    cases = agenda_cases(text or "")
                except Exception as e:  # noqa: BLE001 — 판독 실패는 그 의안만 미확인
                    ferr = f"파일 판독 실패({type(e).__name__})"
        for c in cases:
            c["companies"] = sorted({n for n, rx in beat if rx.search(_norm(c["name"]))})
            c["related"] = sorted({n for n, rx in rel if rx.search(_norm(c["name"]))} - set(c["companies"]))
        if ferr:
            errs.append(f"{x['title']} {ferr}")
        kept[iid] = {"id": iid, **x, "cases": cases, "url": url, **({"fileError": ferr} if ferr else {}),
                     "tries": int((old or {}).get("tries") or 0) + (1 if ferr else 0),
                     "firstSeen": (old or {}).get("firstSeen") or stamp, "isNew": (old or {}).get("isNew", had and old is None)}
    keep_from = (now.date() - dt.timedelta(days=FTC_AGENDA_KEEP_DAYS)).isoformat()
    items = sorted((v for v in kept.values() if str(v.get("date") or "") >= keep_from), key=lambda v: (v.get("date") or "", v.get("sn") or ""), reverse=True)
    status = "partial" if errs else "ok"
    return items, {"source": "공정위 심의안건", "status": status, "listed": len(rows), "read": read,
                   "kept": sum(1 for v in items if any(c.get("companies") for c in v.get("cases") or [])), **({"error": "; ".join(errs[:3])} if errs else {})}


# ---------- 국민연금 의결권 행사내역(기금운용본부 '주주권 행사내역' 국내 목록) ----------
# 12-01 경쟁지 단독 역추적: 「[단독] 노르웨이 국부펀드, 현대모비스 램프 분할에 '반대'」(11-23)를 놓쳤다 — 큰 투자자의 의결권 행사는 공개
# 기록이다. 국민연금은 출입처 주총 안건마다 찬성·반대·기권과 반대 사유를 누리집 목록(서버가 그린 표, robots.txt 없음)에 올린다
# (12-01 확인: 현대모비스 11-24 임시주총 '분할계획서 승인' 기권·현대위아 11-27 '영업양도 승인' 기권 — 사유 '주식매수청구권 확보').
# 목록 한 쪽 10건, 번호가 내림차순 — 지난 실행에서 본 번호가 나올 때까지 몇 쪽 더 읽는다(3월 정기주총 철에는 하루 수십 건).
NPS = "https://fund.nps.or.kr"
NPS_LIST = NPS + "/impa/edwmpblnt/getOHEF0007M0.do"
NPS_DETAIL = NPS + "/impa/edwmpblnt/getOHEF0010M0.do"
NPS_PAGES = 2            # 처음·평소
NPS_GAP_PAGES = 15       # 지난 실행 번호가 안 보이면 여기까지
NPS_KEEP_DAYS = 120
_NPS_ROW = re.compile(r'<td class="no">\s*(\d+)\s*</td>\s*<td class="title">\s*<a href="javascript:fnc_goDetail\(([^)]*)\);?">(.*?)</a>\s*</td>'
                      r'\s*<td>\s*([^<]*?)\s*</td>\s*<td>\s*([^<]*?)\s*</td>\s*<td>\s*([^<]*?)\s*</td>', re.S)
_NPS_AGENDA = re.compile(r"^제\s*\d+(?:\s*-\s*\d+)*\s*호")


def parse_nps_list(text):
    rows = []
    for m in _NPS_ROW.finditer(text or ""):
        args = re.findall(r"'([^']*)'", m.group(2))
        if len(args) != 5:
            continue
        day = re.sub(r"\D", "", m.group(5))
        rows.append({"no": int(m.group(1)), "name": _cell(m.group(3)), "code": m.group(4).strip(), "kind": m.group(6).strip(),
                     "meetingDate": f"{day[:4]}-{day[4:6]}-{day[6:8]}" if len(day) == 8 else m.group(5).strip(),
                     "args": dict(zip(("edwmVtrtUseSn", "dataPvsnInstCdVl", "pblcnInstCdVl", "gmosYmd", "gmosKindCd"), args))})
    return rows


def parse_nps_detail(text):
    """의결권 행사내역 표 → [{no, title, vote, reason, basis}] (의안번호 칸이 '제n호'인 줄만)."""
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", text or "", re.S):
        cells = [_cell(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) >= 3 and _NPS_AGENDA.match(cells[0]):
            out.append({"no": cells[0], "title": cells[1], "vote": cells[2], "reason": cells[3] if len(cells) > 3 else "",
                        "basis": cells[4] if len(cells) > 4 else ""})
    return out


def nps_url(args):
    from urllib.parse import urlencode
    return f"{NPS_DETAIL}?{urlencode({**args, 'menuId': 'MN24000636'})}"


def nps_votes(cfg, now, previous, http):
    had = isinstance((previous or {}).get("npsVotes"), list)  # 이 구역 첫 실행은 모두 기준선(신규 표시 없음)
    prev = {x["id"]: x for x in (previous or {}).get("npsVotes", []) if isinstance(x, dict) and x.get("id")}
    seen_no = int((previous or {}).get("npsTopNo") or 0)
    stamp = now.isoformat(timespec="seconds")
    patterns = [(c, rx) for c, rx, rel in company_patterns(cfg) if not rel]
    codes = (cfg.get("nps") or {}).get("codes") or {}
    rows, errs = [], []
    last = NPS_GAP_PAGES if seen_no else NPS_PAGES
    for page in range(1, last + 1):
        if page > NPS_PAGES and any(r["no"] <= seen_no for r in rows):
            break
        r, err = http.call("GET", NPS_LIST, params={"menuId": "MN24000636", "pageIndex": page})
        if err:
            errs.append(f"목록 {page}쪽 {err}")
            break
        got = parse_nps_list(r.text)
        if not got:
            if page == 1:
                errs.append("목록 형식(행 없음)")
            break
        rows += got
    # 12-23: 번호는 목록 전체 건수에서 매기는 순번이라 글이 몇 건 지워지면 맨 위 번호가 지난 실행보다 조금 작아진다(12-23 08:30 실행이
    # 이것을 '다시 매겨짐'으로 보고 15쪽을 더 읽고 '일부 실패'로 남겼다). 늘 읽는 첫 2쪽(20줄)보다 적게 줄었으면 지워진 글로 보고 그대로 둔다 —
    # 새 글은 맨 위에 오고 새 글 여부는 번호가 아니라 회사·주총일로 가린다.
    if seen_no and rows and max(r["no"] for r in rows) < seen_no - NPS_PAGES * 10:
        # 번호가 다시 1부터 매겨졌다(해가 바뀌어 새로 매기는 경우 대비) — 지난 번호로는 멈출 곳을 모르니 15쪽까지 읽고 새 번호로 기억
        seen_no = 0
        for page in range(NPS_PAGES + 1, NPS_GAP_PAGES + 1):
            r, err = http.call("GET", NPS_LIST, params={"menuId": "MN24000636", "pageIndex": page})
            got = parse_nps_list(r.text) if r is not None else []
            if err or not got:
                if err:
                    errs.append(f"목록 {page}쪽 {err}")
                break
            rows += got
        errs.append("목록 번호가 다시 매겨짐 — 최신 %d건까지 봄, 그 앞은 미확인" % len(rows))
    gap = bool(seen_no) and bool(rows) and not errs and min(r["no"] for r in rows) > seen_no + 1 and len(rows) >= NPS_GAP_PAGES * 10
    kept, read, detail_errs = dict(prev), 0, []
    for x in rows:
        names = sorted({c for c, rx in patterns if rx.search(_norm(x["name"]))} | {c for c, code in codes.items() if x["code"] == code})
        if not names:
            continue
        iid = f"nps:{x['code']}:{x['meetingDate']}:{x['kind']}"
        old = prev.get(iid)
        if old and old.get("agenda"):
            continue
        d, err = http.call("GET", NPS_DETAIL, params={**x["args"], "menuId": "MN24000636"})
        agenda = parse_nps_detail(d.text) if d is not None else []
        read += 1
        if err or not agenda:
            detail_errs.append(f"{x['name']} {err or '표 없음'}")
        kept[iid] = {"id": iid, "no": x["no"], "name": x["name"], "companies": names, "code": x["code"], "meetingDate": x["meetingDate"],
                     "kind": x["kind"], "agenda": agenda, **({"detailError": err or "표 없음"} if (err or not agenda) else {}),
                     "votes": sorted({a["vote"] for a in agenda}), "url": nps_url(x["args"]),
                     "firstSeen": (old or {}).get("firstSeen") or stamp, "isNew": had and old is None}
    keep_from = (now.date() - dt.timedelta(days=NPS_KEEP_DAYS)).isoformat()
    items = sorted((v for v in kept.values() if str(v.get("firstSeen") or "")[:10] >= keep_from or str(v.get("meetingDate") or "") >= keep_from),
                   key=lambda v: (v.get("firstSeen") or "", v.get("no") or 0), reverse=True)
    errs += detail_errs[:3]
    if gap:
        errs.append(f"최신 {len(rows)}건 안에 지난 실행 번호가 없음 — 그 사이 일부 미확인")
    status = "failed" if errs and not rows else ("partial" if errs else "ok")
    # 12-23: 실행 알림의 '신규'는 이번 실행에서 처음 본 줄만 센다 — 저장된 줄의 isNew는 남아 있어 12-01·02 줄이 매번 '신규 8'로 셌다
    # 맨 위 번호는 이번 목록 그대로 기억한다(글이 지워져 작아졌어도) — 지난 번호를 붙들면 지워진 글이 쌓여 언젠가 '다시 매겨짐'으로 잘못 본다
    top = max(r["no"] for r in rows) if rows else int((previous or {}).get("npsTopNo") or 0)
    return items, top, {"source": "국민연금 의결권 행사", "status": status, "listed": len(rows), "read": read,
                        "kept": sum(1 for v in items if v.get("isNew") and v.get("firstSeen") == stamp), **({"error": "; ".join(errs)} if errs else {})}


def run(cfg, *, now, previous=None, http=None, kepco_key="", g2b_key=""):
    http = http or Http()
    stamp = now.isoformat(timespec="seconds")
    if FTC_CASE_OFF:
        decisions = [d for d in (previous or {}).get("decisions", []) if isinstance(d, dict)]
        seen = list((previous or {}).get("ftcSeen", []))
        fcheck = {"source": "공정위 의결서", "status": "off", "note": FTC_CASE_OFF_NOTE}
    else:
        decisions, seen, fcheck = ftc(cfg, now, previous, http)
    bids, bid_events, kcheck = kepco(cfg, kepco_key, now, previous, http)
    prices, px_events, pchecks = komis(cfg, now, previous, http)
    releases, mcheck = motir(cfg, now, previous, http)
    press, pcheck = ftc_press(cfg, now, previous, http)
    briefs, bcheck = briefing(cfg, now, previous, http)
    provs, rcheck = province(cfg, now, previous, http)
    awards, acheck = g2b_awards(cfg, g2b_key, now, previous, http)
    contracts, ccursor, ccheck = g2b_contracts(cfg, g2b_key, now, previous, http)
    nps, nps_top, ncheck = nps_votes(cfg, now, previous, http)
    agenda, gcheck = ftc_agenda(cfg, now, previous, http)
    checks = [fcheck, kcheck, mcheck, pcheck, bcheck, rcheck, acheck, ccheck, ncheck, gcheck, *pchecks]
    keep_from = (now - dt.timedelta(days=EVENT_KEEP_DAYS)).isoformat()
    events = [e for e in (previous or {}).get("events", []) if isinstance(e, dict) and e.get("detectedAt", "") >= keep_from]
    have = {e.get("id") for e in events}
    events += [e for e in bid_events + px_events if e["id"] not in have]
    events.sort(key=lambda e: e["detectedAt"], reverse=True)
    failed = [c for c in checks if c["status"] not in ("ok", "unset", "off")]
    return {"schema": SCHEMA, "generatedAt": stamp, "status": "partial" if failed else "complete", "checks": checks,
            "baselineSince": (previous or {}).get("baselineSince") or stamp,
            "decisions": decisions, "ftcSeen": seen, "kepco": bids, **({"kepcoAt": kcheck["lastOk"]} if kcheck.get("lastOk") else {}), "motir": releases, "ftcPress": press, "briefing": briefs, "briefingRead": bcheck.get("read", []),
            "province": provs, "provinceRead": rcheck.get("read", []), "g2bAwards": awards, "g2bContracts": contracts, "g2bContractsCursor": ccursor, "npsVotes": nps, "npsTopNo": nps_top, "ftcAgenda": agenda, "prices": prices, "events": events[:400],
            "rules": ["공정위 의결서는 의결일과 파일 등록(파일번호 앞자리)이 다르다. 보도자료는 보통 의결 전후에 먼저 나오니 news_check로 선행 보도를 본다.",
                      "'발주처'는 출입처가 입찰을 낸 쪽(피해·구매자)이라는 뜻이다. 제재 대상(피심인)과 섞어 쓰지 않는다.",
                      "주문 발췌의 금액은 의결서에 적힌 그대로다. 합계·감경 전후는 원문에서 확인한다.",
                      "한전 공고의 추정가격은 발주 예정 금액이다. 낙찰 금액·낙찰사가 아니다.",
                      "공정위 보도·참고자료는 공개 발표다(의결서보다 먼저 나온다). 설명자료는 기사에 대한 공정위 해명이다. 단독 근거가 아니다.",
                      f"정책브리핑 부처 보도자료({'·'.join(m.get('name', '') for m in (cfg.get('briefing') or {}).get('ministries', []) if m.get('name'))})도 공개 발표다. 제목만 남긴다 — 내용·수치는 원문에서 확인한다.",
                      "시·도 보도자료(울산·충남·전남광주)는 지자체 발표다. 투자 규모·일정은 회사 확인 전 지자체 주장으로 쓴다.",
                      "나라장터 낙찰은 계약 체결이 아니다. 낙찰자 이름이 같아도 사업자번호로 같은 회사인지 확인한다. 한전 자체 조달·수의계약은 이 목록에 없다.",
                      "나라장터 계약은 조달청 계약정보(지난 실행 이후 등록분)다. 업체 칸 이름이 같아도 사업자번호로 같은 회사인지 확인한다. 단가계약의 금액은 계약 한도일 수 있어 실제 납품액이 아니다.",
                      "산업통상부 보도자료는 공개 발표다. 단독 근거가 아니라 확인할 공식 변화이며, 첨부 파일명의 엠바고(조간·석간)를 지킨다.",
                      "공정위 심의안건은 심의 전 의안(사건명)이다 — 결과(제재 여부·과징금)는 미정. 공정위 기자단 규약상 엠바고가 걸려 있을 수 있어 기사화 전 대변인실 확인이 필요하다.",
                      "국민연금 의결권 행사내역은 기금운용본부 공개 기록이다(주총 뒤 올라오는 것이 많다 — 사전 공개인지는 게시 시점과 주총일로 본다). 반대 사유·근거 조항은 표에 적힌 그대로다.",
                      "원자재 가격은 KOMIS 게시값(같은 가격 기준·단위)이다. '이후 최고'는 조회 범위 안의 사실이고, 역대 최고가 아니다.",
                      "조회 실패는 0건이 아니라 미확인."],
            "confirmedScoops": 0}


def main():
    argparse.ArgumentParser(description="공정위 의결서·보도자료·한전 입찰·산업부 보도자료·원자재 가격 감시(기자 전용 저장소로)").parse_args()
    now = now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    import private_store
    previous = None
    if token:
        try:
            previous = private_store.get("kr-signals", token)
        except private_store.StoreError as e:
            print(f"::warning title=kr-signals-state::이전 상태 조회 실패({e}) — 새 의결서 판단은 다음 실행부터")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    doc = run(cfg, now=now, previous=previous, kepco_key=os.environ.get("KEPCO_API_KEY", "").strip(),
              g2b_key=(os.environ.get("G2B_API_KEY") or os.environ.get("CUSTOMS_API_KEY") or "").strip())
    f = next(c for c in doc["checks"] if c["source"] == "공정위 의결서")
    k = next(c for c in doc["checks"] if c["source"] == "한전 전자입찰")
    p = [c for c in doc["checks"] if c["source"].startswith("KOMIS ")]
    m = next(c for c in doc["checks"] if c["source"] == "산업통상부 보도자료")
    fp = next(c for c in doc["checks"] if c["source"] == "공정위 보도자료")
    bp = next(c for c in doc["checks"] if c["source"] == "정책브리핑 부처 보도자료")
    rp = next(c for c in doc["checks"] if c["source"] == "시·도 보도자료")
    ga = next(c for c in doc["checks"] if c["source"] == "나라장터 낙찰")
    gk = next(c for c in doc["checks"] if c["source"] == "나라장터 계약")
    nv = next(c for c in doc["checks"] if c["source"] == "국민연금 의결권 행사")
    gv = next(c for c in doc["checks"] if c["source"] == "공정위 심의안건")
    new_ev = sum(1 for e in doc["events"] if e["detectedAt"] == doc["generatedAt"])
    print(f"::notice title=kr-signals::공정위 의결서 {f['status']} 목록 {f.get('listed', 0)}건·의결 {f.get('decisions', 0)}건·전문 {f.get('read', 0)}건 읽음·"
          f"대기 {f.get('pending', 0)}·출입처 관련 {f.get('kept', 0)}건 · 한전 {k['status']} {k.get('kept', 0)}/{k.get('returned', 0)} · "
          f"산업부 {m['status']} {m.get('kept', 0)}/{m.get('listed', 0)} · 공정위 보도 {fp['status']} {fp.get('kept', 0)}/{fp.get('listed', 0)} · 부처 보도 {bp['status']} {bp.get('kept', 0)}/{bp.get('listed', 0)} · 시·도 보도 {rp['status']} {rp.get('kept', 0)}/{rp.get('listed', 0)} · 나라장터 낙찰 {ga['status']} {ga.get('kept', 0)}/{ga.get('read', 0)} · 나라장터 계약 {gk['status']} {gk.get('kept', 0)}/{gk.get('read', 0)} · 공정위 심의안건 {gv['status']} 목록 {gv.get('listed', 0)}·읽음 {gv.get('read', 0)}·출입처 의안 {gv.get('kept', 0)} · 국민연금 의결권 {nv['status']} 목록 {nv.get('listed', 0)}·출입처 상세 {nv.get('read', 0)}·신규 {nv.get('kept', 0)} · 원자재 {sum(1 for c in p if c['status'] == 'ok')}/{len(p)} · 새 이벤트 {new_ev}")
    errors = sorted({c.get("error") for c in doc["checks"] if c.get("error")})
    if errors:
        print(f"::notice title=kr-signals-errors::{', '.join(errors)[:400]}")
    if not token:
        print("::warning title=kr-signals-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if f["status"] == "failed" and not any(c["status"] == "ok" for c in p):
        sys.exit("모든 질의 실패 — 이전 결과 유지(0건 아님)")
    status = private_store.put("kr-signals", doc, token)
    print(f"::notice title=kr-signals-push::기자 전용 저장소 전송 HTTP {status}")
    if status == 404:
        print(f"::warning title=kr-signals-token::토큰 거부 또는 배포 전 — {private_store.token_shape(private_store.normalize_token(token))}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
