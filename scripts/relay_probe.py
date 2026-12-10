"""GitHub 실행에서 연결이 안 되는 공식 화면 두 곳 — Worker 중계로 닿는지·꼴(12-08 탐침).

- 튀르키예 코자엘리 환경도시부 지방청(kocaeli.csb.gov.tr): 현대차 튀르키예(Hyundai Assan, 이즈미트)·포스코 튀르키예(POSCO Assan TST) 공장
  증설의 ÇED(환경영향평가) 결정·공청회 공고. 12-08 tr_ced_probe(#1576 push): GitHub에서 robots.txt부터 연결 시간 초과.
- 충칭 시장감독국 기업결합 간이 사건 공시(scjgj.cq.gov.cn — 총국 위임 사건): 12-08 merger_probe 1차(#1572 push): 연결 오류(80초).

중계는 연결 실패 때만 쓴다(private_store.relay — 정해진 호스트, GET, https, 크기 한도. 일반 프록시 아님). 직접 한 번 → 연결 오류·시간 초과면 중계로.
12-08 결과(#1578 push): 코자엘리 직접 ConnectTimeout → 중계 원 사이트 HTTP 522, 충칭 직접 ConnectionError → 중계 HTTP 504 — 중계로도 닿지 않았다.
12-10: 두 호스트를 중계 허용 목록에서 뺐다(이 탐침을 다시 돌리면 중계는 '목록에 없음'으로 적고 넘어간다).
robots.txt부터 같은 길로 읽고, 막으면 그 호스트는 더 부르지 않는다. 공개 로그는 길(직접/중계)·상태·크기·건수·글자 가린 HTML 꼴만.
"""
from __future__ import annotations

import os
import re
import sys
import time
from urllib.parse import urljoin, urlparse

import merger_probe as mp
import private_store
import tr_ced_probe as tr

UA = {"User-Agent": "seoul-reporting-radar (newsroom research; official notice reachability probe)"}
TIMEOUT = 30
PAUSE = 3.0
DEPLOY_WAIT = 60          # 중계 호스트 목록이 Worker에 아직 안 올라갔으면(403 host not allowed) 기다렸다 다시 — 두 번까지
KOCAELI = "https://kocaeli.csb.gov.tr"
CHONGQING = "https://scjgj.cq.gov.cn"
CQ_LIST = CHONGQING + "/zt_225/jyzjzfldsc/ajgs/jyzjzjyajgs/"
CONNECT_ERRORS = ("ConnectTimeout", "ConnectionError", "ReadTimeout", "Timeout", "SSLError")


class Page:
    def __init__(self, status, text, route):
        self.status_code, self.text, self.route = status, text or "", route


def make_fetch(get, relay, token, out, clock, sleep):
    def fetch(url, label):
        t0 = clock()
        try:
            r = get(url, headers=UA, timeout=TIMEOUT)
            out(f"::notice title=relay-probe::{label} 직접 HTTP {r.status_code}({round(clock() - t0, 1)}초, {len(r.text or '')}자)")
            return Page(r.status_code, r.text, "직접")
        except Exception as e:  # noqa: BLE001
            name = type(e).__name__
            out(f"::notice title=relay-probe::{label} 직접 {name}({round(clock() - t0, 1)}초)")
            if not token or not any(k in name for k in CONNECT_ERRORS):
                return None
        for attempt in range(3):
            t1 = clock()
            status, text, err = relay(url, token)
            out(f"::notice title=relay-probe::{label} 중계 {err or f'HTTP {status}'}({round(clock() - t1, 1)}초, {len(text or '')}자)")
            if err == "중계 HTTP 403" and attempt < 2:      # Worker 배포 전(호스트 목록) — 기다렸다 다시
                sleep(DEPLOY_WAIT)
                continue
            return Page(status, text, "중계") if text is not None else (Page(status, "", "중계") if status else None)
        return None
    return fetch


def allowed(page, path):
    if page is None:
        return None
    if page.status_code == 200:
        return mp.robots_ok(page.text, path)
    return True if 400 <= page.status_code < 500 else None


def probe(get=None, relay=None, token=None, out=print, clock=time.monotonic, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    if relay is None:
        def relay(url, tok):
            try:
                return private_store.relay(url, tok)
            except ValueError:
                return 0, None, "중계 목록에 없음(12-10 뺌)"
    token = token if token is not None else os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not token:
        out("::notice title=relay-probe::MCP_ACCESS_TOKEN 없음 — 직접만 시도")
    fetch = make_fetch(get, relay, token, out, clock, sleep)
    rep = {}

    # 1) 코자엘리 지방청: robots → 첫 화면 → ÇED 메뉴 링크 두 개까지
    ok = allowed(fetch(KOCAELI + "/robots.txt", "코자엘리 robots"), "/")
    out(f"::notice title=relay-probe::코자엘리 / 허용 {ok}")
    rep["kocaeli"] = {"robots": ok}
    if ok is True:
        sleep(PAUSE)
        home = fetch(KOCAELI + "/", "코자엘리 첫 화면")
        if home is not None and home.status_code == 200:
            links = []
            for href, text in tr.ANCHOR.findall(home.text):
                u = urljoin(KOCAELI + "/", href)
                if urlparse(u).netloc.endswith("csb.gov.tr") and (tr.CED.search(re.sub(r"<[^>]+>", " ", text)) or tr.CED.search(urlparse(u).path)) and u not in links:
                    links.append(u)
            out(f"::notice title=relay-probe::코자엘리 첫 화면({home.route}) ÇED 메뉴 링크 {len(links)}개 · 경로 {[urlparse(u).path for u in links[:8]]}")
            rep["kocaeli"]["links"] = len(links)
            for u in links[:2]:
                if urlparse(u).hostname != "kocaeli.csb.gov.tr":
                    continue
                sleep(PAUSE)
                pg = fetch(u, f"코자엘리 {urlparse(u).path}")
                if pg is not None and pg.status_code == 200:
                    st, first = tr.shape(pg.text)
                    out(f"::notice title=relay-probe::코자엘리 {urlparse(u).path}({pg.route}) {st}")
                    if first:
                        out(f"::notice title=relay-probe::코자엘리 {urlparse(u).path} 첫 날짜 줄 꼴(글자 가림) 「{first}」")
                    rep["kocaeli"].setdefault("pages", []).append(st)

    # 2) 충칭 시장감독국 간이 사건 공시 목록: robots → 목록 첫 쪽
    sleep(PAUSE)
    ok = allowed(fetch(CHONGQING + "/robots.txt", "충칭 robots"), "/zt_225/")
    out(f"::notice title=relay-probe::충칭 /zt_225/ 허용 {ok}")
    rep["chongqing"] = {"robots": ok}
    if ok is True:
        sleep(PAUSE)
        pg = fetch(CQ_LIST, "충칭 간이 사건 목록")
        if pg is not None and pg.status_code == 200:
            st, first = mp.shape(pg.text)
            out(f"::notice title=relay-probe::충칭 간이 사건 목록({pg.route}) {st}")
            if first:
                out(f"::notice title=relay-probe::충칭 첫 날짜 줄 꼴(글자 가림) 「{first}」")
            rep["chongqing"]["list"] = st
    return rep


if __name__ == "__main__":
    probe()
    sys.exit(0)
