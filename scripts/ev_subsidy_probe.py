"""무공해차 통합누리집(ev.or.kr) 차종별 보조금 화면 — GitHub 실행에서 닿는지·꼴 첫 확인(12-08 탐침).

왜: 전기·수소차 국고 보조금 대상 차종 목록에 새 모델이 오르면(제작·수입사가 증빙을 내고 환경부가 금액을 정함) 출시가 가깝다는 공식 신호다
(예: 2026-01-13 지침 시행과 함께 차종별 국비 공개 — 해마다 큰 기사, 연중 새 차종 추가는 덜 보인다). 레이더에는 아직 이 원천이 없다.

- robots.txt를 한 번 읽어 쓸 경로(/nportal/)를 막는지 본다. 막으면 더 부르지 않는다.
- 허용되면 첫 화면 한 번 → 메뉴 링크 중 구매 보조금(buySupprt) 화면만 최대 MAX_PAGES개 GET. 양식 제출(POST)·로그인 없음.
- 공개 로그: HTTP 상태·크기, 메뉴에서 찾은 보조금 화면 경로(공개 메뉴 주소), 화면마다 표 줄 수·양식(method·action 경로)·
  연도/지역 고르기 칸 수·차종 낱말(EV·일렉트릭·아이오닉 등)이 든 줄 수. 회사·개인 정보는 없다(차종 이름도 건수만).
"""
from __future__ import annotations

import re
import sys
import time
import urllib.robotparser
from urllib.parse import urljoin, urlparse

HOST = "https://ev.or.kr"
START = HOST + "/nportal/main.do"
UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; EV subsidy page reachability probe)"}
TIMEOUT = 40
PAUSE = 3.0
MAX_PAGES = 4
LINK = re.compile(r"""href=["']([^"'#]*buySupprt[^"'#]*)["']""", re.I)
# 12-08 1차(#1570 push): 첫 화면 200(47만 자)·robots 허용인데 href의 buySupprt 링크 0 — 메뉴가 자바스크립트 문자열(onclick·메뉴 배열)에 있을 수 있다.
# 2차: 첫 화면 어디에든 적힌 '/nportal/….do' 경로를 모아 보조금·차종·가격 낱말이 든 것만 찍고(경로만), 차종·가격 화면으로 보이는 것 최대 3개를 GET
DO_PATH = re.compile(r"/nportal/[A-Za-z0-9_/]+\.do")
WANT = re.compile(r"buy|supprt|subsid|price|pirce|car|model|psLocal", re.I)
PRICE = re.compile(r"pirce|price|carmodel|model", re.I)
FORM = re.compile(r"<form\b([^>]*)>", re.I)
ATTR = lambda name: re.compile(rf"""\b{name}\s*=\s*["']([^"']*)["']""", re.I)
MODEL = re.compile(r"EV\d?|일렉트릭|아이오닉|IONIQ|넥쏘|Model\s?[3Y]|전기", re.I)


def robots_ok(text, path):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA_NAME, path)


def shape(html):
    forms = []
    for m in FORM.finditer(html):
        method = (ATTR("method").search(m.group(1)) or [None, "get"])[1].lower()
        action = urlparse((ATTR("action").search(m.group(1)) or [None, ""])[1]).path
        forms.append(f"{method} {action or '(같은 주소)'}")
    rows = re.findall(r"<tr\b", html, re.I)
    model_rows = sum(1 for r in re.split(r"<tr\b", html, flags=re.I)[1:] if MODEL.search(re.sub(r"<[^>]+>", " ", r)))
    return {"bytes": len(html), "tables": len(re.findall(r"<table\b", html, re.I)), "rows": len(rows), "modelRows": model_rows,
            "selects": len(re.findall(r"<select\b", html, re.I)), "options": len(re.findall(r"<option\b", html, re.I)),
            "forms": forms[:5], "ajax": len(re.findall(r"\$\.ajax|ajax\(|fetch\(", html))}


def probe(get=None, out=print, clock=time.monotonic, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    rep = {}
    t0 = clock()
    try:
        r = get(HOST + "/robots.txt", headers=UA, timeout=TIMEOUT)
        ok = robots_ok(r.text, "/nportal/") if r.status_code == 200 else (True if 400 <= r.status_code < 500 else None)
        out(f"::notice title=ev-subsidy-probe::robots HTTP {r.status_code}({round(clock() - t0, 1)}초) · /nportal/ 허용 {ok}")
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=ev-subsidy-probe::robots {type(e).__name__}")
        return rep
    rep["robots"] = ok
    if ok is not True:
        return rep
    sleep(PAUSE)
    t1 = clock()
    try:
        r = get(START, headers=UA, timeout=TIMEOUT)
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=ev-subsidy-probe::첫 화면 {type(e).__name__}")
        return rep
    html = r.text or ""
    links = []
    for href in LINK.findall(html):
        u = urljoin(START, href)
        if urlparse(u).netloc.endswith("ev.or.kr") and u not in links:
            links.append(u)
    # 12-08 2차(#1575 push): 47만 자 화면에 '/nportal/….do' 경로 0개 — 3차: 낱말이 어디 어떻게 적혔는지(앞뒤 80자, 공개 화면 메뉴·스크립트 글자)와 href 꼴
    for word in ("Supprt", "subsid", "보조금", ".do"):
        hits = [m.start() for m in re.finditer(re.escape(word), html, re.I)]
        out(f"::notice title=ev-subsidy-probe::낱말 「{word}」 {len(hits)}곳")
        for h in hits[:3]:
            ctx = re.sub(r"\s+", " ", html[max(0, h - 80):h + 80])
            out(f"::notice title=ev-subsidy-probe::낱말 「{word}」 앞뒤 「{ctx}」")
    hrefs = list(dict.fromkeys(re.findall(r"""href=["']([^"'#][^"']{0,80})["']""", html, re.I)))
    out(f"::notice title=ev-subsidy-probe::href {len(hrefs)}종 · 앞 25개 {[h[:60] for h in hrefs[:25]]}")
    paths = list(dict.fromkeys(DO_PATH.findall(html)))
    wanted = [x for x in paths if WANT.search(x)]
    out(f"::notice title=ev-subsidy-probe::첫 화면 HTTP {r.status_code}({round(clock() - t1, 1)}초, {len(html)}자) · 보조금 메뉴 링크 {len(links)}개"
        f" · 화면 안 .do 경로 {len(paths)}개(보조금·차종·가격 낱말 {len(wanted)}개)")
    for x in wanted[:30]:
        out(f"::notice title=ev-subsidy-probe::.do 경로 {x}")
    for x in [x for x in wanted if PRICE.search(x)][:3]:
        u = urljoin(START, x)
        if u not in links:
            links.append(u)
    for u in links[:12]:
        out(f"::notice title=ev-subsidy-probe::메뉴 링크 {urlparse(u).path}{'?' + urlparse(u).query if urlparse(u).query else ''}")
    rep["links"] = links
    rep["pages"] = []
    for u in links[:MAX_PAGES]:
        sleep(PAUSE)
        t2 = clock()
        try:
            rr = get(u, headers=UA, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=ev-subsidy-probe::{urlparse(u).path} {type(e).__name__}")
            continue
        st = shape(rr.text or "")
        rep["pages"].append({"path": urlparse(u).path, "status": rr.status_code, **st})
        out(f"::notice title=ev-subsidy-probe::{urlparse(u).path} HTTP {rr.status_code}({round(clock() - t2, 1)}초) · {st}")
    return rep


if __name__ == "__main__":
    probe()
    sys.exit(0)
