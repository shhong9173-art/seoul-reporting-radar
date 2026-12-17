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


def probe(get, key, target, query="*", out=print, rows=5):
    try:
        r = get(BASE, params={"serviceKey": key, "target": target, "query": query, "numOfRows": rows, "pageNo": 1}, timeout=40)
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
    dates = sorted({norm_day(c.text) for el in items for c in el if DATE_TAG.search(c.tag) and norm_day(c.text)}, reverse=True)[:5]
    label = target if query == "*" else f"{target}(질의 {len(query)}자)"
    out(f"::notice title=law-target-probe::{label} HTTP {r.status_code} · 결과 {code or '-'} {msg} · 전체 {total or '?'} · 줄 {len(items)} · 칸 "
        + ",".join(tags)[:600] + f" · 가장 늦은 날짜 {', '.join(dates) or '-'}")


def norm_day(v):
    """'2011.2.22.'·'20261201'·'2026-12-01' → YYYY-MM-DD(못 읽으면 '')."""
    s = (v or "").strip()
    m = re.fullmatch(r"(\d{4})[.\-]\s*(\d{1,2})[.\-]\s*(\d{1,2})\.?", s) or re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
    return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ""


def main():
    key = (os.environ.get("G2B_API_KEY") or "").strip()
    if not key:
        sys.exit("G2B_API_KEY 미설정")
    import requests
    # 12-17 2차: 공정위 결정문(ftc)이 얼마나 최근 것까지 있는지 — 회사 이름 질의(로그엔 글자 수만)마다 100줄의 가장 늦은 날짜
    queries = [q.strip() for q in os.environ.get("FTC_QUERIES", "").split(",") if q.strip()]
    if queries:
        for q in queries[:12]:
            probe(requests.get, key, "ftc", query=q, rows=100)
            time.sleep(2)
        return
    for t in TARGETS:
        probe(requests.get, key, t)
        time.sleep(2)


if __name__ == "__main__":
    main()
