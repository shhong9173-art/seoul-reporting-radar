"""인도 경쟁위원회(CCI) 기업결합 승인 보도자료 — GitHub 실행에서 닿는지·꼴 첫 확인(12-08 탐침).

왜: POSCO·JSW 인도 합작(오디샤 일관제철소 — Saffron Resources·POSCO Maharashtra 공동 지배)을 EU가 11-12 승인했고 경쟁지가 12-01에 단독으로 썼다.
인도 승인은 CCI가 그날 'CCI approves …' 보도자료로 알린다(당사자 이름이 제목에 있다). 레이더의 해외 기업결합 감시(EU·중국 지방)에 인도가 없다.
- 목록 화면(media-gallery/press-release)은 표 머리만 있고 줄은 화면이 나중에 불러온다(12-08 확인). 그 숨은 주소는 쓰지 않는다.
- 상세 화면은 서버가 그린다: /combination/press-release/details/{번호}/0 — 제목·날짜(DD/MM/YYYY)·첨부(PDF). 번호는 날짜 순으로 는다
  (검색으로 본 예: 622=2026-02-12, 651=05-12, 668=06-30, 679=07-28, 682=08-18).
- 탐침: robots.txt → 아는 번호 682(결합 주소)·668(반독점 주소) 꼴 → 없는 번호의 응답 꼴 → 지금 마지막 번호 찾기(계단 → 사이 좁히기, 호출 한도).
- 공개 로그: HTTP 상태·크기·날짜(공개 날짜)·승인 낱말 있음·출입처 이름이 든 화면 수(건수만)·제목과 첨부 부분의 꼴(글자 가림)·메뉴의 결합 화면 경로.
  제목 글은 찍지 않는다(무엇을 지켜보는지 공개 로그로 드러내지 않는다).
"""
from __future__ import annotations

import re
import sys
import time
import urllib.robotparser

HOST = "https://www.cci.gov.in"
UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; competition authority press release reachability probe)"}
TIMEOUT = 40
PAUSE = 3.0
DETAIL = "/combination/press-release/details/{n}/0"
ANTITRUST = "/antitrust/press-release/details/{n}"
KNOWN = 682                                   # 2026-08-18(검색으로 본 마지막 번호)
LADDER = (700, 715, 730, 745, 760, 780, 800, 840)
MAX_FIND = 14                                 # 마지막 번호 찾기 호출 한도
DATE = re.compile(r"\b(\d{2})/(\d{2})/(20\d{2})\b")
APPROVE = re.compile(r"\bapprov|\bcombination\b|\bacquisition\b|\bmerger\b|\bamalgamation\b", re.I)
BEAT = re.compile(r"POSCO|Hyundai|\bKia\b|LG\s?Chem|Lotte|Hanwha|SK\s?Innovation|Kumho|Hankook|Nexen|SeAH|Dongkuk|Korea\s?Zinc|"
                  r"LS\s?(?:Cable|Electric|MnM)|Doosan|S-?Oil|GS\s?Caltex|Hyosung|\bOCI\b|Mando|Mobis|Taihan|Young\s?Poong|KG\s?Mobility", re.I)
NAV = re.compile(r"""href=["'](?:https?://(?:www\.)?cci\.gov\.in)?(/(?:public/index\.php/)?combination/[^"'#?]*)["']""", re.I)


def robots_ok(text, path):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA_NAME, path)


def masked(html):
    """태그·숫자는 두고 글자는 x로(속성 값 title·alt·aria-label도). 파싱 설계용 — 이름을 찍지 않는다."""
    html = re.sub(r"""(\b(?:title|alt|aria-label)\s*=\s*["'])([^"']*)(["'])""", lambda m: m.group(1) + re.sub(r"[^\W\d_]", "x", m.group(2)) + m.group(3), html, flags=re.I)
    return re.sub(r">([^<]*)<", lambda m: ">" + re.sub(r"[^\W\d_]", "x", m.group(1)) + "<", html)


def text_of(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", html or "", flags=re.I)))


def look(html):
    """상세 화면 한 장: 날짜·승인 낱말·출입처 이름(있음/없음)."""
    body = text_of(html)
    d = DATE.search(body)
    return {"bytes": len(html or ""), "date": f"{d.group(3)}-{d.group(2)}-{d.group(1)}" if d else None,
            "approve": bool(APPROVE.search(body)), "beat": bool(BEAT.search(body))}


def around(html, pattern, width=240):
    """pattern이 처음 나온 곳 앞뒤 HTML 꼴(글자 가림)."""
    m = re.search(pattern, html or "", re.I)
    if not m:
        return ""
    s = max(0, m.start() - width)
    return masked(re.sub(r"\s+", " ", html[s:m.end() + width]))


def probe(get=None, out=print, clock=time.monotonic, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    rep = {"calls": 0}

    def fetch(path, label):
        sleep(PAUSE)
        t1 = clock()
        rep["calls"] += 1
        try:
            r = get(HOST + path, headers=UA, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=cci-probe::{label} {type(e).__name__}({round(clock() - t1, 1)}초)")
            return None, {}
        info = look(r.text) if r.status_code == 200 else {"bytes": len(r.text or "")}
        if info.get("beat") and info.get("date"):
            rep["beatPages"] = rep.get("beatPages", 0) + 1
        out(f"::notice title=cci-probe::{label} HTTP {r.status_code}({round(clock() - t1, 1)}초) · {info}")
        return r, info

    t0 = clock()
    try:
        rb = get(HOST + "/robots.txt", headers=UA, timeout=TIMEOUT)
        allowed = {p: (robots_ok(rb.text, p) if rb.status_code == 200 else (True if 400 <= rb.status_code < 500 else None))
                   for p in (DETAIL.format(n=KNOWN), ANTITRUST.format(n=668))}
        out(f"::notice title=cci-probe::robots HTTP {rb.status_code}({round(clock() - t0, 1)}초) · 허용 {allowed}")
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=cci-probe::robots {type(e).__name__}")
        return {"robots": None}
    if not all(v is True for v in allowed.values()):
        out("::notice title=cci-probe::robots가 막거나 못 읽음 — 더 부르지 않음")
        return {"robots": allowed}
    rep["robots"] = True

    # 1) 아는 번호: 결합 주소·반독점 주소(같은 번호를 두 주소로) — 주소가 종류를 가리는지
    r, info = fetch(DETAIL.format(n=KNOWN), f"결합 주소 {KNOWN}")
    rep["known"] = info
    if r is not None and r.status_code == 200:
        html = r.text or ""
        out(f"::notice title=cci-probe::{KNOWN} 제목 부분 꼴(글자 가림) 「{around(html, r'CCI approves|Commission approves|approves', 200)[:520]}」")
        out(f"::notice title=cci-probe::{KNOWN} 첨부 부분 꼴(글자 가림) 「{around(html, r'Press Release \(', 260)[:620]}」")
        nav = sorted(set(NAV.findall(html)))
        out(f"::notice title=cci-probe::메뉴의 결합 화면 경로 {len(nav)}개 {nav[:20]}")
        rep["nav"] = nav
    fetch(ANTITRUST.format(n=KNOWN), f"반독점 주소 {KNOWN}")
    fetch(DETAIL.format(n=668), "결합 주소 668(반독점 보도자료)")
    _, miss = fetch(DETAIL.format(n=99999), "없는 번호 99999")
    rep["missing"] = miss

    # 2) 지금 마지막 번호: 계단으로 올라가다 처음 없는 번호에서 멈추고, 사이를 좁힌다(번호 빠짐이 있으면 근사)
    def exists(n):
        rr, inf = fetch(DETAIL.format(n=n), f"번호 {n}")
        ok = rr is not None and rr.status_code == 200 and bool(inf.get("date"))
        rep.setdefault("seen", {})[n] = inf.get("date") if ok else None
        return ok

    lo, hi, used = KNOWN, None, 0
    for n in LADDER:
        used += 1
        if exists(n):
            lo = n
        else:
            hi = n
            break
    while hi is not None and hi - lo > 1 and used < MAX_FIND:
        mid = (lo + hi) // 2
        used += 1
        if exists(mid):
            lo = mid
        else:
            hi = mid
    dates = {n: d for n, d in sorted((rep.get("seen") or {}).items()) if d}
    rep.update(last=lo, upper=hi)
    out(f"::notice title=cci-probe::마지막 번호 근사 {lo}(다음 없는 번호 {hi}) · 찾기 호출 {used}번 · 본 번호의 날짜 {dates}"
        f" · 출입처 이름이 든 상세 화면 {rep.get('beatPages', 0)}장 · 전체 호출 {rep['calls'] + 1}번(robots 포함)")
    return rep


def main():
    rep = probe()
    if rep.get("robots") is None:
        sys.exit(0)


if __name__ == "__main__":
    main()
