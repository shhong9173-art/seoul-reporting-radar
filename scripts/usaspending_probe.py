"""미국 연방 지출(USAspending.gov) 공개 API — GitHub 실행에서 닿는지·응답 꼴 첫 확인(12-08 탐침).

왜: 출입처 미국 법인(한화큐셀·LG화학 테네시·고려아연 크루서블 메탈스·현대차·기아·현대제철 루이지애나 등)이 받는 연방 계약·보조금·대출과
그 변경(증액·감액·취소 — 음수 의무액)을 공식 지출 기록으로 본다. 보조금 회수·감액은 회사 발표보다 지출 기록에 먼저 나올 수 있다.
USAspending API는 재무부가 문서로 안내하는 공개 API다(api.usaspending.gov/docs — 키 없음).

- robots.txt를 한 번 읽어 우리가 쓸 경로(/api/v2/search/…)를 막는지 본다. 막으면 더 부르지 않는다.
- 허용되면 문서에 적힌 검색만 두 번(spending_by_transaction — 계약 묶음·보조금 묶음, 받는 곳 이름 'HANWHA', 최근 120일).
  호출 사이 3초. 다시 부르지 않는다. 로그인·숨은 API 찾기 없음.
- 공개 로그에는 HTTP 상태·걸린 시간·응답 크기·JSON 키 이름·건수·날짜 칸 꼴(숫자를 9로)만 남긴다. 받는 곳 이름·금액·설명은 찍지 않는다.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
import urllib.robotparser

HOST = "https://api.usaspending.gov"
PATH = "/api/v2/search/spending_by_transaction/"
UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; USAspending reachability probe)", "Content-Type": "application/json"}
TIMEOUT = 60
PAUSE = 3.0
NAME = "HANWHA"
GROUPS = (("계약", ["A", "B", "C", "D"]), ("보조금", ["02", "03", "04", "05"]))
# 12-08 2차: 1차(HANWHA·120일)는 계약·보조금 모두 0줄이라 칸 꼴을 못 봤다 — 넓은 이름·2년으로 한 번 더, messages(요청 꼴 안내)도 찍는다
WIDE = (("계약(HYUNDAI·2년)", ["A", "B", "C", "D"], "HYUNDAI"), ("보조금(LG CHEM·2년)", ["02", "03", "04", "05"], "LG CHEM"))
AWARD_PATH = "/api/v2/search/spending_by_award/"
AWARD_FIELDS = ["Award ID", "Recipient Name", "Start Date", "End Date", "Award Amount", "Awarding Agency", "Award Type", "generated_internal_id",
                "Last Modified Date", "Description"]
FIELDS = ["Award ID", "Mod", "Recipient Name", "Action Date", "Transaction Amount", "Transaction Description", "Awarding Agency",
          "Awarding Sub Agency", "Award Type", "internal_id", "generated_internal_id"]


def robots_allows(text, path=PATH):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA_NAME, path)


def shape(v):
    return re.sub(r"[A-Za-z]", "a", re.sub(r"\d", "9", str(v)))[:12]


def body(codes, today, name=NAME, days=120):
    return {"filters": {"award_type_codes": codes, "recipient_search_text": [name],
                        "time_period": [{"start_date": (today - dt.timedelta(days=days)).isoformat(), "end_date": today.isoformat()}]},
            "fields": FIELDS, "page": 1, "limit": 10, "sort": "Action Date", "order": "desc"}


def award_body(codes, today, name, days=730):
    return {"filters": {"award_type_codes": codes, "recipient_search_text": [name],
                        "time_period": [{"start_date": (today - dt.timedelta(days=days)).isoformat(), "end_date": today.isoformat()}]},
            "fields": AWARD_FIELDS, "page": 1, "limit": 10, "sort": "Award Amount", "order": "desc"}


def probe(get=None, post=None, out=print, clock=time.monotonic, sleep=time.sleep, today=None):
    if get is None or post is None:
        import requests
        get, post = get or requests.get, post or requests.post
    today = today or dt.date.today()
    t0 = clock()
    try:
        r = get(HOST + "/robots.txt", headers=UA, timeout=TIMEOUT)
        robots = f"HTTP {r.status_code}"
        allowed = robots_allows(r.text) if r.status_code == 200 else (True if 400 <= r.status_code < 500 else None)
    except Exception as e:  # noqa: BLE001
        robots, allowed = type(e).__name__, None
    out(f"::notice title=usaspending-probe::robots {robots}({round(clock() - t0, 1)}초) · {PATH} 허용 {allowed}")
    report = {"robots": robots, "allowed": allowed}
    if allowed is not True:
        out("::notice title=usaspending-probe::robots.txt가 막거나 못 읽음 — 검색은 부르지 않음")
        return report
    plan = [(label, PATH, body(codes, today)) for label, codes in GROUPS]
    plan += [(f"거래 {label}", PATH, body(codes, today, name, 730)) for label, codes, name in WIDE]
    plan += [(f"지급 단위 {label}", AWARD_PATH, award_body(codes, today, name)) for label, codes, name in WIDE]
    for label, path, req in plan:
        sleep(PAUSE)
        t1 = clock()
        try:
            r = post(HOST + path, data=json.dumps(req), headers=UA, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=usaspending-probe::{label} {type(e).__name__}")
            report[label] = type(e).__name__
            continue
        info = f"HTTP {r.status_code} · {round(clock() - t1, 1)}초 · {len(r.content or b'')}바이트"
        try:
            doc = json.loads(r.text)
        except ValueError:
            out(f"::notice title=usaspending-probe::{label} {info} · JSON 아님")
            report[label] = info
            continue
        res = doc.get("results") if isinstance(doc, dict) else None
        first = res[0] if isinstance(res, list) and res and isinstance(res[0], dict) else {}
        out(f"::notice title=usaspending-probe::{label} {info} · 최상위 키 {sorted(doc)[:20] if isinstance(doc, dict) else type(doc).__name__}"
            f" · 줄 {len(res) if isinstance(res, list) else '?'} · page_metadata {sorted((doc.get('page_metadata') or {}))[:10] if isinstance(doc, dict) else ''}")
        if first:
            out(f"::notice title=usaspending-probe::{label} 줄 칸 이름 {sorted(first)}")
            keys = ("Action Date", "Transaction Amount", "Mod", "Start Date", "Award Amount", "Last Modified Date")
            out(f"::notice title=usaspending-probe::{label} 날짜·금액 꼴 { {k: shape(first.get(k)) for k in keys if k in first} }")
        if isinstance(doc, dict) and doc.get("messages"):
            out(f"::notice title=usaspending-probe::{label} messages {str(doc['messages'])[:300]}")   # API 안내문(값 없음)
        if isinstance(doc, dict) and doc.get("detail"):
            out(f"::notice title=usaspending-probe::{label} detail {str(doc['detail'])[:200]}")   # 요청 꼴 오류 설명(값 없음)
        report[label] = info
    return report


if __name__ == "__main__":
    probe()
    sys.exit(0)
