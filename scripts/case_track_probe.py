"""주요 소송 사건 추적 탐침(12-18): 미국 대법원 사건 기록(JSON)과 CourtListener 사건 기록(API·RSS)이 GitHub 실행에서 닿는지·꼴.

왜: 현대차·기아 차량 도난 소송(MDL 3052, 캘리포니아 중부 연방지법 8:22-ml-03052)이 경쟁지 단독으로 이어졌다 — 12-02 「현대차·기아, 美
지방정부 28곳과 도난 소송 합의」, 12-17 「현대차 美 도난 소송, 내달 8일 대법원 심의」(대법원 상고 사건 26-661 — 집단소송 합의에 이의를
낸 사람이 낸 상고). 레이더 미국 소송 감시(us_litigation_watch.py)는 새 사건만 찾고 진행 중인 사건의 새 기록(합의·승인·회의 배정)은 보지 않는다.

- robots.txt를 먼저 읽는다 — 쓸 경로를 막거나 요청 간격(Crawl-delay)이 5초를 넘으면 그 갈래는 더 부르지 않는다(12-18 rra.go.kr 교훈).
- 대법원: 사건 26-661 JSON 한 번 — 기록 줄 수·마지막 세 줄의 날짜·'회의 배정(DISTRIBUTED for Conference)' 여부와 그 날짜(글은 가림).
- CourtListener: API(토큰) 검색으로 MDL 사건 번호의 사건 id → 사건 기록(docket-entries) API가 열리는지(상태·줄 수·날짜) → 사건 RSS가 열리는지.
공개 로그: 상태·건수·날짜·id만(당사자 이름·기록 글 없음). 저장 안 함.
"""
from __future__ import annotations

import os
import re
import sys
import time
import urllib.robotparser

UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; court docket reachability probe)", "Accept": "application/json, text/xml, */*;q=0.8"}
SCOTUS = "https://www.supremecourt.gov"
SCOTUS_CASE = "26-661"
CL = "https://www.courtlistener.com"
MDL_NO = "8:22-ml-03052"
TIMEOUT = 40
PAUSE = 3.0
MAX_DELAY = 5.0
DATE = re.compile(r"\b(?:\d{1,2}/\d{1,2}/20\d{2}|20\d{2}-\d{2}-\d{2}|[A-Z][a-z]{2} \d{1,2} 20\d{2})\b")


def masked(text):
    return re.sub(r"[^\W\d_]", "x", str(text or ""))[:160]


def robots(get, host, paths, out, tag, need=None):
    """need: 이 경로만 허용되면 된다(나머지는 기록만). 없으면 paths 전부."""
    need = need or paths
    try:
        r = get(host + "/robots.txt", headers=UA, timeout=TIMEOUT)
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=case-track-probe::{tag} robots {type(e).__name__}")
        return False
    if r.status_code != 200 or "<html" in (r.text or "")[:300].lower():
        ok = 400 <= r.status_code < 500 and r.status_code not in (406, 429)
        out(f"::notice title=case-track-probe::{tag} robots HTTP {r.status_code} · {'없음(허용)' if ok else '판단 보류'}")
        return ok
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(r.text.splitlines())
    allowed = {p: rp.can_fetch(UA_NAME, host + p) for p in paths}
    delay = rp.crawl_delay(UA_NAME)
    slow = delay is not None and float(delay) > MAX_DELAY
    out(f"::notice title=case-track-probe::{tag} robots HTTP 200 · 허용 {allowed} · 요청 간격 {delay}{' — 더 부르지 않음' if slow else ''}")
    return all(allowed[p] for p in need) and not slow


def probe_scotus(get, out, sleep):
    path = f"/RSS/Cases/JSON/{SCOTUS_CASE}.json"
    if not robots(get, SCOTUS, [path, f"/search.aspx?filename=/docket/docketfiles/html/public/{SCOTUS_CASE}.html", "/search.aspx?Search=Hyundai&type=Docket"],
                  out, "대법원", need=[path]):
        return {}
    sleep(PAUSE)
    try:
        r = get(SCOTUS + path, headers=UA, timeout=TIMEOUT)
        doc = r.json() if r.status_code == 200 else {}
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=case-track-probe::대법원 JSON {type(e).__name__}")
        return {}
    rows = doc.get("ProceedingsandOrder") or doc.get("ProceedingsandOrders") or []
    last = rows[-3:] if isinstance(rows, list) else []
    conf = [m.group(0) for x in rows if isinstance(x, dict) for m in [re.search(r"Conference of (\d{1,2}/\d{1,2}/20\d{2})", str(x.get("Text") or ""))] if m]
    out(f"::notice title=case-track-probe::대법원 {SCOTUS_CASE} JSON HTTP {r.status_code} · 칸 {sorted(doc)[:12]} · 기록 {len(rows)}줄 · "
        f"마지막 날짜 {[x.get('Date') for x in last if isinstance(x, dict)]} · 회의 배정 {conf[-2:]} · "
        f"마지막 줄 꼴 「{masked((last[-1] or {}).get('Text') if last and isinstance(last[-1], dict) else '')}」")
    return {"status": r.status_code, "rows": len(rows), "conference": conf}


def probe_courtlistener(get, out, sleep, token):
    rep = {}
    ok = robots(get, CL, ["/docket/1/feed/", "/api/rest/v4/search/", "/api/rest/v4/docket-entries/"], out, "CourtListener", need=["/docket/1/feed/"])
    if not token:
        out("::notice title=case-track-probe::CourtListener 토큰 없음 — API 갈래 건너뜀")
        return rep
    h = {**UA, "Authorization": f"Token {token}"}
    sleep(PAUSE)
    try:
        r = get(f"{CL}/api/rest/v4/search/", params={"type": "r", "q": f'docketNumber:"{MDL_NO}"'}, headers=h, timeout=TIMEOUT)
        res = (r.json() or {}).get("results") or [] if r.status_code == 200 else []
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=case-track-probe::CourtListener 검색 {type(e).__name__}")
        return rep
    ids = [(x.get("docket_id"), x.get("court_id"), "kia hyundai" in str(x.get("caseName") or "").lower()) for x in res[:5]]
    out(f"::notice title=case-track-probe::CourtListener 검색 HTTP {r.status_code} · {len(res)}건 · (사건 id, 법원, 사건명에 Kia Hyundai) {ids}")
    did = next((d for d, c, k in ids if k and d), None) or (ids[0][0] if ids else None)
    rep["docket"] = did
    if not did:
        return rep
    sleep(PAUSE)
    try:
        r = get(f"{CL}/api/rest/v4/docket-entries/", params={"docket": did, "order_by": "-date_filed", "page_size": 5}, headers=h, timeout=TIMEOUT)
        body = r.json() if r.status_code == 200 else {}
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=case-track-probe::CourtListener 사건 기록 API {type(e).__name__}")
        body, r = {}, None
    if r is not None:
        ents = body.get("results") or []
        out(f"::notice title=case-track-probe::CourtListener 사건 기록 API HTTP {r.status_code} · {len(ents)}줄 · 날짜 {[e.get('date_filed') for e in ents]} · "
            f"번호 {[e.get('entry_number') for e in ents]}{' · ' + masked(str(body)[:120]) if r.status_code != 200 else ''}")
        rep["entriesApi"] = r.status_code
    if ok:
        sleep(PAUSE)
        try:
            f = get(f"{CL}/docket/{did}/feed/", headers=UA, timeout=TIMEOUT)
            items = re.findall(r"<item\b", f.text or "")
            dates = re.findall(r"<pubDate>([^<]+)</pubDate>", f.text or "")[:3]
            out(f"::notice title=case-track-probe::CourtListener 사건 RSS HTTP {f.status_code} · 항목 {len(items)} · 앞 날짜 {dates}")
            rep["feed"] = f.status_code
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=case-track-probe::CourtListener 사건 RSS {type(e).__name__}")
    return rep


SEARCH_NAMES = ("Hyundai Motor", "Kia America", "POSCO")
DOCKET_NO = re.compile(r"docketfiles/html/public/(\d{2}[-A]\d{1,5})\.html", re.I)


def probe_scotus_search(get, out, sleep):
    """12-18 둘째: 대법원 사건 검색(GET search.aspx?Search=…&type=Docket)이 사건 번호를 주는지 — 새 상고를 찾을 수 있나(26-697은 12-02 등록)."""
    paths = [f"/search.aspx?Search={n.replace(' ', '+')}&type=Docket" for n in SEARCH_NAMES]
    if not robots(get, SCOTUS, paths, out, "대법원 검색"):
        return {}
    rep = {}
    for n, path in zip(SEARCH_NAMES, paths):
        sleep(PAUSE)
        try:
            r = get(SCOTUS + path, headers=UA, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=case-track-probe::대법원 검색 {n} {type(e).__name__}")
            continue
        nos = list(dict.fromkeys(DOCKET_NO.findall(r.text or "")))
        recent = [x for x in nos if x.startswith(("26-", "26A", "25-", "25A"))]
        rep[n] = nos
        out(f"::notice title=case-track-probe::대법원 검색 {n} HTTP {r.status_code}({len(r.text or '')}자) · 사건 번호 {len(nos)}개 · 2025~26년 {recent[:12]}"
            f" · 쪽 넘김 낱말 {'있음' if re.search(r'Next|page=|pg=', r.text or '', re.I) else '없음'}")
    return rep


def probe(get=None, out=print, sleep=time.sleep, token=None, search_only=False):
    if get is None:
        import requests
        get = requests.get
    if search_only:
        return {"search": probe_scotus_search(get, out, sleep)}
    return {"scotus": probe_scotus(get, out, sleep), "cl": probe_courtlistener(get, out, sleep, token)}


if __name__ == "__main__":
    # 12-18 둘째 실행: 사건 기록 갈래는 첫 실행(#2108)에서 확인했다 — 이번에는 검색만
    probe(token=os.environ.get("COURTLISTENER_TOKEN", "").strip(), search_only=True)
    sys.exit(0)
