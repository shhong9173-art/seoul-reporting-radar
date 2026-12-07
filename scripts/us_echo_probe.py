"""미국 EPA ECHO(집행·준수 이력) 공개 웹 서비스 — GitHub 실행에서 닿는지·응답 꼴 첫 확인(12-08 탐침).

왜: 출입처 미국 공장(현대차 앨라배마·기아 조지아·한국타이어 테네시·한화큐셀 조지아·세아제강 미국 법인 등)의 연방·주 환경 집행 기록
(점검·위반 통지·정식 집행 조치·벌금, 대기 고위험 위반)을 한곳에서 본다. 주 환경청 공고(us_state_env_watch.py)는 허가 신청·허가안
중심이고, OSHA는 산업안전만 본다. ECHO는 EPA가 공개 문서로 안내하는 조회 서비스다(echo.epa.gov/tools/web-services — 'Public web
services ... available to web developers').

- robots.txt를 호스트마다 한 번 읽어 우리가 쓸 경로(/echo/…)를 막는지 본다(urllib.robotparser). 막으면 그 호스트는 더 부르지 않는다.
- 허용되면 문서에 적힌 서비스만 차례로 한 번씩: get_facilities(시설 이름 'HANKOOK', 주 TN) → get_qid(그 질의 번호의 첫 쪽) →
  get_dfr(찾은 시설 하나의 상세 보고서). 호출 사이 PAUSE초. 다시 부르지 않는다. 로그인·양식 제출·숨은 API 찾기 없음.
- 공개 로그에는 HTTP 상태·걸린 시간·응답 크기·JSON 키 이름·건수·날짜 칸의 꼴(숫자를 9로 바꾼 것)만 남긴다. 값(시설 이름·주소·금액)은 안 찍는다.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.robotparser

HOSTS = ("https://echodata.epa.gov", "https://ofmpub.epa.gov")
PATHS = ("/echo/echo_rest_services.get_facilities", "/echo/echo_rest_services.get_qid", "/echo/dfr_rest_services.get_dfr")
UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; EPA ECHO reachability probe)"}
TIMEOUT = 40
PAUSE = 3.0
NAME, STATE = "HANKOOK", "TN"
DATEISH = re.compile(r"date|dt$|_dt|year|qtr", re.I)


def robots_allows(text, paths=PATHS):
    """robots.txt 글 → {경로: 허용 여부}. 읽을 수 없으면 None."""
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return {p: rp.can_fetch(UA_NAME, p) for p in paths}


def shape(v):
    """값의 꼴만(숫자→9, 글자→a) — 날짜 형식을 보려고. 긴 값은 앞 12자."""
    return re.sub(r"[A-Za-z]", "a", re.sub(r"\d", "9", str(v)))[:12]


def keys_of(obj, depth=0):
    """JSON 키 이름과 목록 길이만 — 값은 남기지 않는다."""
    if isinstance(obj, dict):
        if depth >= 2:
            return sorted(obj)[:60]
        return {k: keys_of(v, depth + 1) for k, v in sorted(obj.items())[:60]}
    if isinstance(obj, list):
        return {"len": len(obj), "first": keys_of(obj[0], depth + 1) if obj else None}
    return type(obj).__name__


def first_facility(doc):
    res = (doc or {}).get("Results") or {}
    facs = res.get("Facilities") or res.get("facilities") or []
    return facs[0] if facs and isinstance(facs[0], dict) else None


def date_shapes(fac):
    return {k: shape(v) for k, v in sorted((fac or {}).items()) if DATEISH.search(k) and v not in (None, "")}


def probe(get=None, out=print, clock=time.monotonic, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    report = {"hosts": {}}
    host_ok = None
    for host in HOSTS:
        t0 = clock()
        row = {}
        try:
            r = get(host + "/robots.txt", headers=UA, timeout=TIMEOUT, allow_redirects=True)
            row["robots"] = f"HTTP {r.status_code}"
            if r.status_code == 200:
                row["allows"] = robots_allows(r.text)
            elif 400 <= r.status_code < 500:
                row["allows"] = {p: True for p in PATHS}        # robots.txt 없음(4xx) = 허용
        except Exception as e:  # noqa: BLE001
            row["robots"] = type(e).__name__
        row["sec"] = round(clock() - t0, 1)
        report["hosts"][host] = row
        allowed = row.get("allows") and all(row["allows"].values())
        out(f"::notice title=echo-probe::{host} robots {row['robots']}({row['sec']}초) · 쓸 경로 허용 {row.get('allows')}")
        if allowed and host_ok is None:
            host_ok = host
    if not host_ok:
        out("::notice title=echo-probe::robots.txt가 허용하는 호스트 없음(또는 못 읽음) — 서비스는 부르지 않음")
        return report

    def call(path, params):
        sleep(PAUSE)
        t0 = clock()
        try:
            r = get(host_ok + path, params=params, headers=UA, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            return {"status": type(e).__name__, "sec": round(clock() - t0, 1)}, None
        info = {"status": f"HTTP {r.status_code}", "sec": round(clock() - t0, 1), "bytes": len(r.content or b"")}
        try:
            doc = json.loads(r.text)
        except ValueError:
            info["json"] = False
            return info, None
        return info, doc

    info, doc = call(PATHS[0], {"output": "JSON", "p_fn": NAME, "p_st": STATE, "responseset": "5"})
    res = (doc or {}).get("Results") or {}
    report["get_facilities"] = {**info, "keys": keys_of(doc) if doc else None}
    out(f"::notice title=echo-probe::get_facilities {info} · Results 키 {sorted(res)[:40]} · 질의 줄 수 {res.get('QueryRows')}")
    fac = first_facility(doc)
    qid = res.get("QueryID")
    if qid:
        info2, doc2 = call(PATHS[1], {"output": "JSON", "qid": qid, "pageno": "1"})
        fac = fac or first_facility(doc2)
        report["get_qid"] = {**info2, "keys": keys_of(doc2) if doc2 else None}
        out(f"::notice title=echo-probe::get_qid {info2} · 시설 줄 {len(((doc2 or {}).get('Results') or {}).get('Facilities') or [])}")
    if fac:
        out(f"::notice title=echo-probe::시설 칸 이름 {sorted(fac)}")
        out(f"::notice title=echo-probe::날짜·분기 칸 꼴 {date_shapes(fac)}")
        rid = fac.get("RegistryID") or fac.get("RegistryId") or fac.get("FRSId")
        if rid:
            info3, doc3 = call(PATHS[2], {"output": "JSON", "p_id": rid})
            report["get_dfr"] = {**info3, "keys": keys_of(doc3) if doc3 else None}
            top = ((doc3 or {}).get("Results") or {})
            out(f"::notice title=echo-probe::get_dfr {info3} · 상세 보고서 칸 {sorted(top)[:60]}")
            for sec in ("EnforcementComplianceSummaries", "Inspections", "FormalActions", "InformalActions", "CaaFormalActions", "Penalties",
                        "ComplianceSummary", "CAAComplianceStatus"):
                if sec in top:
                    out(f"::notice title=echo-probe::get_dfr {sec} 꼴 {json.dumps(keys_of(top[sec]), ensure_ascii=False)[:600]}")
    else:
        out("::notice title=echo-probe::시설 줄을 못 찾음 — 응답 꼴 확인 필요")
    return report


if __name__ == "__main__":
    probe()
    sys.exit(0)
