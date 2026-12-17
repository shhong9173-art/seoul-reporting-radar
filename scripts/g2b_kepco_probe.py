"""한전(자체전자조달) 입찰이 조달청 API로 들어오는지 탐침(12-18).

왜: 한전 전자입찰 감시(kr_signals_watch)가 읽는 전력데이터개방포털(bigdata.kepco.co.kr)은 11월 말부터 전체가 503(공공데이터포털
안내문도 '(복구중)'). 조달청 '자체전자조달시스템 입찰공고'(15159273)는 한국전력 전자조달시스템 공고를 나라장터로 연계받는다고
적었다 — 이미 쓰는 조달청 API(입찰공고정보서비스 15129394)와 공공데이터개방표준서비스(15058815, 활용신청 자동 승인)에 한전·발전사
공고·낙찰이 들어오는지, 우리 열쇠로 부를 수 있는지 본다.
찍는 것: HTTP 상태·결과 코드·전체 건수·읽은 줄·발주 기관 이름 상위·한전 계열 줄 수와 공고번호 앞머리·칸 이름. 저장 안 함.
공고 제목은 한전 계열 줄만 3개까지(공개 입찰 공고 제목 — 사람 이름 없음).
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import re
import sys
import time

KST = dt.timezone(dt.timedelta(hours=9))
BID = "https://apis.data.go.kr/1230000/ad/BidPublicInfoService/getBidPblancListInfoThng"
STD = "https://apis.data.go.kr/1230000/ao/PubDataOpnStdService/"
# '대한전문건설협회'의 '한전'은 빼고(12-18 1차 탐침), 한전 계열 이름만
KEPCO = re.compile(r"한국전력공사|(?<!대)한전(?!문)|한국수력원자력|한국(?:남동|중부|서부|남부|동서)발전")
PAGES = 3
ROWS = 999
# 기관 이름 칸만 — 담당자 이름 칸(ntceInsttOfclNm 등)은 공개 로그에 찍지 않는다(12-18 1차 탐침이 담당자 이름까지 붙여 찍어 실행 기록을 지웠다)
AGENCY_FIELDS = ("ntceInsttNm", "dminsttNm", "dmndInsttNm", "ntceInsttNm1", "cntrctInsttNm")


def agency_of(row):
    seen = []
    for k in AGENCY_FIELDS:
        v = str(row.get(k) or "").strip()
        if v and v not in seen:
            seen.append(v)
    return " · ".join(seen)


def rows_of(payload):
    resp = (payload or {}).get("response") or {}
    head = resp.get("header") or {}
    body = resp.get("body") or {}
    items = body.get("items")
    if isinstance(items, dict):
        items = items.get("item")
    if isinstance(items, dict):
        items = [items]
    return str(head.get("resultCode") or ""), str(head.get("resultMsg") or "")[:60], body.get("totalCount"), items or []


def probe(get, key, label, url, params, out=print, sleep=time.sleep, rows_per_page=ROWS, pages=PAGES):
    rows, total, code, msg, status = [], None, "", "", None
    for page in range(1, pages + 1):
        try:
            r = get(url, params={"serviceKey": key, "pageNo": page, "numOfRows": rows_per_page, "type": "json", **params}, timeout=90)
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=g2b-kepco-probe::{label} {page}쪽 예외 {type(e).__name__}")
            break
        status = r.status_code
        text = getattr(r, "text", "") or ""
        try:
            payload = json.loads(text)
        except ValueError:
            m = re.search(r"<(?:returnReasonCode|resultCode)>\s*([^<]{1,20})<", text)
            n = re.search(r"<(?:returnAuthMsg|resultMsg|errMsg)>\s*([^<]{1,80})<", text)
            out(f"::notice title=g2b-kepco-probe::{label} HTTP {status} · JSON 아님 · 결과 {m.group(1) if m else '-'} {n.group(1) if n else ''}".rstrip())
            return
        code, msg, total, got = rows_of(payload)
        rows += got
        if code not in ("00", "000") or len(got) < rows_per_page:
            break
        sleep(1.0)
    k = [x for x in rows if KEPCO.search(agency_of(x))]
    top = collections.Counter(agency_of(x)[:40] for x in rows).most_common(8)
    prefixes = collections.Counter(re.sub(r"\d.*$", "", str(x.get("bidNtceNo") or ""))[:4] or "?" for x in k).most_common(5)
    fields = sorted(rows[0].keys()) if rows else []
    out(f"::notice title=g2b-kepco-probe::{label} HTTP {status} · 결과 {code or '-'} {msg} · 전체 {total} · 읽은 줄 {len(rows)} · 한전 계열 {len(k)}"
        f" · 공고번호 앞머리 {dict(prefixes)}")
    out(f"::notice title=g2b-kepco-probe::{label} 발주 기관 상위 " + " / ".join(f"{a} {n}" for a, n in top)[:700])
    out(f"::notice title=g2b-kepco-probe::{label} 칸 " + ",".join(fields)[:900])
    for x in k[:3]:
        title = str(x.get("bidNtceNm") or x.get("bidNtceNm".lower()) or "")[:60]
        out(f"::notice title=g2b-kepco-probe::{label} 한전 계열 줄 · {agency_of(x)[:40]} · {str(x.get('bidNtceNo') or '')[:20]} · {title}")


def main():
    key = (os.environ.get("G2B_API_KEY") or "").strip()
    if not key:
        sys.exit("G2B_API_KEY 미설정")
    import requests
    now = dt.datetime.now(KST)
    begin = (now - dt.timedelta(days=6)).strftime("%Y%m%d0000")
    end = now.strftime("%Y%m%d%H%M")
    probe(requests.get, key, "입찰공고정보서비스(물품)", BID, {"inqryDiv": 1, "inqryBgnDt": begin, "inqryEndDt": end})
    # 12-18 1차: 개방표준 두 오퍼레이션이 ConnectionError — 하루치·100줄로 줄여 접근 여부부터
    day = (now - dt.timedelta(days=1)).strftime("%Y%m%d0000")
    for label, op, ps in (("개방표준 입찰공고", "getDataSetOpnStdBidPblancInfo", {"bidNtceBgnDt": day, "bidNtceEndDt": end}),
                          ("개방표준 낙찰(물품)", "getDataSetOpnStdScsbidInfo", {"bsnsDivCd": 1, "opengBgnDt": day, "opengEndDt": end})):
        for attempt in (1, 2):
            lines = []
            probe(requests.get, key, label, STD + op, ps, out=lines.append, rows_per_page=100, pages=2)
            if attempt == 1 and any("예외 ConnectionError" in x for x in lines):
                time.sleep(20)
                continue
            for x in lines:
                print(x)
            break


if __name__ == "__main__":
    main()
