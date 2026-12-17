"""법제처 국가법령정보 공유서비스(공공데이터포털 15000115)에 위원회 결정문 목록(target)이 있는지 탐침(12-17).

왜: 공정위 의결서 감시(kr_signals_watch)가 읽는 case.ftc.go.kr는 robots.txt가 모든 수집기를 막는다(Disallow: /, 12-17 탐침).
공정위 결정문은 2022년부터 국가법령정보센터 공개 API로도 열린다 — 이미 쓰는 공유서비스 창구에서 받을 수 있는지 본다.
찍는 것: HTTP 상태·결과 코드·전체 건수·첫 줄의 칸 이름·날짜 칸 값(최근 몇 개)만. 제목·사건명·회사 이름은 찍지 않는다. 저장 안 함.
"""
from __future__ import annotations

import os
import re
import sys
import time
import xml.etree.ElementTree as ET

BASE = "https://apis.data.go.kr/1170000/law/lawSearchList.do"
TARGETS = ("ftc", "nlrc", "ppc", "acr", "fsc")
DATE_TAG = re.compile(r"(일자|날짜|Date|date|일$)")


def probe(get, key, target, query="*", out=print):
    try:
        r = get(BASE, params={"serviceKey": key, "target": target, "query": query, "numOfRows": 5, "pageNo": 1}, timeout=40)
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=law-target-probe::{target} 예외 {type(e).__name__}")
        return
    body = getattr(r, "text", "") or ""
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        out(f"::notice title=law-target-probe::{target} HTTP {r.status_code} · XML 아님({len(body)}자)")
        return
    code = (root.findtext(".//resultCode") or root.findtext(".//returnReasonCode") or "").strip()
    msg = (root.findtext(".//resultMsg") or root.findtext(".//returnAuthMsg") or "").strip()[:60]
    total = (root.findtext(".//totalCnt") or root.findtext(".//totalCount") or "").strip()
    items = [el for el in root.iter() if len(el) and all(len(c) == 0 for c in el) and el.tag not in ("header", "cmmMsgHeader")]
    first = items[0] if items else None
    tags = [c.tag for c in first] if first is not None else []
    dates = sorted({(c.text or "").strip() for el in items for c in el if DATE_TAG.search(c.tag) and (c.text or "").strip()}, reverse=True)[:5]
    out(f"::notice title=law-target-probe::{target} HTTP {r.status_code} · 결과 {code or '-'} {msg} · 전체 {total or '?'} · 줄 {len(items)} · 칸 "
        + ",".join(tags)[:600] + f" · 날짜 칸 값 {', '.join(dates) or '-'}")


def main():
    key = (os.environ.get("G2B_API_KEY") or "").strip()
    if not key:
        sys.exit("G2B_API_KEY 미설정")
    import requests
    for t in TARGETS:
        probe(requests.get, key, t)
        time.sleep(2)


if __name__ == "__main__":
    main()
