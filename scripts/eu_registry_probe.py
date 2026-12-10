"""체코·슬로바키아 공식 법인 등기 API 탐침(12-10) — GitHub 실행에서 닿는지·응답 꼴 첫 확인.

왜: 해외 법인 경영진(인사) 감시는 회사 소개 화면만 본다. 출입처 유럽 공장 법인(현대차 체코 노소비체 공장·현대모비스 체코·
넥센타이어 체코·현대제철 체코, 기아 슬로바키아·현대모비스 슬로바키아·현대제철 슬로바키아)의 법인장(jednatel·konateľ — 등기 이사)은
상업 등기에 이름·선임일이 오른다. 두 나라는 정부가 키 없이 쓰는 공개 API를 둔다.
- 체코 ARES(재무부 경제 주체 행정 등기) REST v3 — 공공 등기(VR) 조회: 법정 기관(statutarniOrgany)·구성원·선임일.
- 슬로바키아 RPO(통계청 법인 등기) API v1 — IČO로 찾기, 법정 기관(statutoryBodies)·유효 기간.

- 호스트마다 robots.txt를 한 번 읽어 쓸 경로를 막는지 본다. 막으면 그 호스트는 더 부르지 않는다. GET만.
- 공개 로그: HTTP 상태·크기·걸린 시간과 JSON 꼴(열쇠 이름·형·목록 길이)만, 기관·직책 이름 같은 칸 값 일부(사람 이름은 찍지 않는다).
"""
from __future__ import annotations

import json
import sys
import time
import urllib.robotparser
from urllib.parse import urlparse

UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; official company register API reachability probe)", "Accept": "application/json"}
TIMEOUT = 90
PAUSE = 3.0
ARES = "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty-vr/{ico}"
RPO_SEARCH = "https://api.statistics.sk/rpo/v1/search?identifier={ico}"
RPO_ENTITY = "https://api.statistics.sk/rpo/v1/entity/{id}?showHistoricalData=true&showOrganizationUnits=false"
# (나라, 표시 이름, IČO) — 공개 자료로 확인(체코: 회사·등록 자료의 IČO, 슬로바키아: 경제부 투자 지원 결정문·연례 보고서의 IČO)
CZ = [("현대차 체코 공장(HMMC)", "27773035"), ("넥센타이어 체코", "03614131")]
SK = [("기아 슬로바키아", "35876832")]
# 값을 찍어도 되는 칸(기관·직책 이름 — 사람 이름 칸이 아님): 이 열쇠의 문자열 값, 또는 ROLE_PARENTS 아래 ROLE_CHILD 열쇠의 값
SHOW_VALUES = {"nazevOrganu", "typOrganu", "nazevAngazma", "typAngazma"}
ROLE_PARENTS = {"funkce", "stakeholderType", "type", "organ", "typAngazma"}
ROLE_CHILD = {"nazev", "value", "code", "codelistCode", "kod"}
PERSONAL = {"fyzickaOsoba", "adresa", "sidlo", "personName", "address", "physicalAddress", "deliveryAddress", "jmeno", "prijmeni"}


def robots_ok(text, path):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA_NAME, path)


def tree(obj, path="", depth=0, out=None, limit=7):
    """JSON 꼴: 경로 → 형(목록은 본 것 가운데 가장 긴 길이). 목록 원소들의 열쇠를 합쳐 본다. 값은 담지 않는다."""
    out = {} if out is None else out
    if depth > limit:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if isinstance(v, list):
                prev = out.get(p, "")
                n = max(len(v), int(prev[5:-1]) if prev.startswith("list[") else 0)
                out[p] = f"list[{n}]"
                for x in v[:30]:
                    tree(x, p + "[]", depth + 1, out, limit)
            else:
                out.setdefault(p, type(v).__name__)
                tree(v, p, depth + 1, out, limit)
    elif isinstance(obj, list):
        out[path or "[]"] = f"list[{len(obj)}]"
        for x in obj[:30]:
            tree(x, (path or "") + "[]", depth + 1, out, limit)
    return out


def role_values(obj, parent="", acc=None):
    """기관·직책 이름 값만(사람 이름·주소 칸 아래는 보지 않는다)."""
    acc = set() if acc is None else acc
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in PERSONAL:
                continue
            if isinstance(v, str):
                if (k in SHOW_VALUES or (parent in ROLE_PARENTS and k in ROLE_CHILD)) and len(v) <= 60:
                    acc.add(f"{parent + '.' if parent else ''}{k}={v}")
            elif isinstance(v, dict) and k in ROLE_PARENTS:
                role_values(v, k, acc)
            else:
                role_values(v, k, acc)
    elif isinstance(obj, list):
        for x in obj:
            role_values(x, parent, acc)
    return acc


def dates(obj, acc=None, key=""):
    """날짜 꼴 값이 든 열쇠별 개수(값은 찍지 않는다)."""
    acc = {} if acc is None else acc
    if isinstance(obj, dict):
        for k, v in obj.items():
            dates(v, acc, k)
    elif isinstance(obj, list):
        for x in obj:
            dates(x, acc, key)
    elif isinstance(obj, str) and len(obj) >= 10 and obj[:4].isdigit() and obj[4] == "-":
        acc[key] = acc.get(key, 0) + 1
    return acc


def robots(get, url, out, seen):
    u = urlparse(url)
    host = f"{u.scheme}://{u.netloc}"
    if host in seen:
        return seen[host]
    try:
        r = get(host + "/robots.txt", headers=UA, timeout=30)
        ok = robots_ok(r.text, u.path) if r.status_code == 200 else (True if 400 <= r.status_code < 500 else None)
        out(f"::notice title=eu-registry-probe::{u.netloc} robots HTTP {r.status_code} · {u.path.rsplit('/', 1)[0]}/ 허용 {ok}")
    except Exception as e:  # noqa: BLE001
        ok = None
        out(f"::notice title=eu-registry-probe::{u.netloc} robots {type(e).__name__}")
    seen[host] = ok
    return ok


def show(label, r, body, out, clock_used):
    out(f"::notice title=eu-registry-probe::{label} HTTP {r.status_code}({clock_used}초, {len(r.text or '')}자)")
    if not isinstance(body, (dict, list)):
        return
    t = tree(body)
    items = [f"{k}:{v}" for k, v in t.items()]
    for i in range(0, len(items), 40):
        out(f"::notice title=eu-registry-probe::{label} 꼴 {i // 40 + 1} — " + " · ".join(items[i:i + 40])[:1800])
    vals = sorted(role_values(body))
    if vals:
        out(f"::notice title=eu-registry-probe::{label} 기관·직책 값 — " + " · ".join(vals)[:1500])
    out(f"::notice title=eu-registry-probe::{label} 날짜 칸 — {dates(body)}")


def call(get, label, url, out, clock):
    t0 = clock()
    try:
        r = get(url, headers=UA, timeout=TIMEOUT)
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=eu-registry-probe::{label} {type(e).__name__}({round(clock() - t0, 1)}초)")
        return None, None
    try:
        body = r.json()
    except ValueError:
        body = None
    show(label, r, body, out, round(clock() - t0, 1))
    return r, body


def probe(get=None, out=print, clock=time.monotonic, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    seen = {}
    for label, ico in CZ:
        url = ARES.format(ico=ico)
        if robots(get, url, out, seen) is not True:
            continue
        sleep(PAUSE)
        call(get, f"체코 ARES 공공 등기 {label}", url, out, clock)
    for label, ico in SK:
        url = RPO_SEARCH.format(ico=ico)
        if robots(get, url, out, seen) is not True:
            continue
        sleep(PAUSE)
        r, body = call(get, f"슬로바키아 RPO 찾기 {label}", url, out, clock)
        ids = [x.get("id") for x in (body or {}).get("results") or [] if isinstance(x, dict) and x.get("id") is not None] if isinstance(body, dict) else []
        out(f"::notice title=eu-registry-probe::슬로바키아 RPO 찾기 {label} 결과 {len(ids)}곳")
        if ids:
            sleep(PAUSE)
            call(get, f"슬로바키아 RPO 법인 {label}", RPO_ENTITY.format(id=ids[0]), out, clock)
    return 0


if __name__ == "__main__":
    sys.exit(probe())
