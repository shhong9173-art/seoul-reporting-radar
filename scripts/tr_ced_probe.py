"""튀르키예 코자엘리(Kocaeli) 환경도시부 지방청 환경영향평가(ÇED) 공고 — GitHub 실행에서 닿는지·꼴 첫 확인(12-08 탐침).

왜: 현대차 튀르키예 공장(Hyundai Assan Otomotiv, 이즈미트)과 포스코 튀르키예 냉연·도금 공장(POSCO Assan TST)이 코자엘리에 있다.
튀르키예는 공장 증설·신설 전에 ÇED(환경영향평가) 절차를 밟고, 지방청이 'ÇED Olumlu'(환경영향평가 긍정) 결정·공청회·최종 보고서 공람을
누리집 공고(PDF — webdosya.csb.gov.tr/v2/kocaeli/…)로 올린다(검색으로 본 2026-06 공고들). 해외 공장 환경영향평가 감시(슬로바키아·체코·헝가리·멕시코)에 없는 나라다.

- robots.txt를 한 번 읽어 쓸 경로(/)를 막는지 본다. 막으면 더 부르지 않는다.
- 허용되면 지방청 첫 화면 한 번 → 글자·주소에 'ÇED'·'ced'가 든 메뉴 링크만 최대 2개 GET. 로그인·양식 없음.
- 공개 로그: HTTP 상태·크기·찾은 메뉴 경로·목록 줄 수·날짜 있는 줄·PDF 링크 수·출입처 이름(HYUNDAI·POSCO·ASSAN)이 든 줄 수(건수만),
  첫 날짜 줄의 HTML 꼴(글자는 x로 가림).
"""
from __future__ import annotations

import re
import sys
import time
import urllib.robotparser
from urllib.parse import urljoin, urlparse

HOST = "https://kocaeli.csb.gov.tr"
UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; EIA notice list reachability probe)"}
TIMEOUT = 40
PAUSE = 3.0
ANCHOR = re.compile(r"""<a\b[^>]*href=["']([^"'#]+)["'][^>]*>([\s\S]{0,200}?)</a>""", re.I)
CED = re.compile(r"ÇED|\bced\b|ced-|çevresel\s+etki", re.I)
BEAT = re.compile(r"HYUNDAI|POSCO|ASSAN|HANKOOK|KIA\b|MOBIS", re.I)
DATE = re.compile(r"\b\d{1,2}[./]\d{1,2}[./]20\d{2}\b|\b20\d{2}-\d{2}-\d{2}\b|\b\d{1,2}\s+(?:Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık)\s+20\d{2}", re.I)


def robots_ok(text, path):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA_NAME, path)


def masked(html):
    return re.sub(r">([^<]*)<", lambda m: ">" + re.sub(r"[^\W\d_]", "x", m.group(1)) + "<", html)


def shape(html):
    items = re.findall(r"<li\b[\s\S]*?</li>|<tr\b[\s\S]*?</tr>|<div class=\"[^\"]*(?:item|card|row|duyuru)[^\"]*\"[\s\S]*?</div>", html, re.I)
    dated = [x for x in items if DATE.search(re.sub(r"<[^>]+>", " ", x))]
    first = re.sub(r"\s+", " ", dated[0])[:300] if dated else ""
    return {"bytes": len(html), "items": len(items), "dated": len(dated), "pdf": len(re.findall(r"\.pdf[\"']", html, re.I)),
            "cedWords": len(CED.findall(re.sub(r"<[^>]+>", " ", html))), "beatLines": sum(1 for x in items if BEAT.search(re.sub(r"<[^>]+>", " ", x))),
            "nextPage": bool(re.search(r"sonraki|page=\d|sayfa=\d|»", html, re.I))}, masked(first)


def probe(get=None, out=print, clock=time.monotonic, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    rep = {}
    t0 = clock()
    try:
        r = get(HOST + "/robots.txt", headers=UA, timeout=TIMEOUT)
        ok = robots_ok(r.text, "/") if r.status_code == 200 else (True if 400 <= r.status_code < 500 else None)
        out(f"::notice title=tr-ced-probe::robots HTTP {r.status_code}({round(clock() - t0, 1)}초) · / 허용 {ok}")
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=tr-ced-probe::robots {type(e).__name__}")
        return rep
    rep["robots"] = ok
    if ok is not True:
        return rep
    sleep(PAUSE)
    t1 = clock()
    try:
        r = get(HOST + "/", headers=UA, timeout=TIMEOUT)
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=tr-ced-probe::첫 화면 {type(e).__name__}")
        return rep
    html = r.text or ""
    links = []
    for href, text in ANCHOR.findall(html):
        u = urljoin(HOST + "/", href)
        if urlparse(u).netloc.endswith("csb.gov.tr") and (CED.search(re.sub(r"<[^>]+>", " ", text)) or CED.search(urlparse(u).path)) and u not in links:
            links.append(u)
    out(f"::notice title=tr-ced-probe::첫 화면 HTTP {r.status_code}({round(clock() - t1, 1)}초, {len(html)}자) · ÇED 메뉴 링크 {len(links)}개 · 경로 {[urlparse(u).path for u in links[:8]]}")
    rep["links"] = links
    rep["pages"] = []
    for u in links[:2]:
        sleep(PAUSE)
        t2 = clock()
        try:
            rr = get(u, headers=UA, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=tr-ced-probe::{urlparse(u).path} {type(e).__name__}")
            continue
        st, first = shape(rr.text or "") if rr.status_code == 200 else ({}, "")
        rep["pages"].append({"path": urlparse(u).path, "status": rr.status_code, **st})
        out(f"::notice title=tr-ced-probe::{urlparse(u).path} HTTP {rr.status_code}({round(clock() - t2, 1)}초) · {st}")
        if first:
            out(f"::notice title=tr-ced-probe::{urlparse(u).path} 첫 날짜 줄 꼴(글자 가림) 「{first}」")
    return rep


if __name__ == "__main__":
    probe()
    sys.exit(0)
