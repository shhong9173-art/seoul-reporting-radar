"""진행 중인 주요 소송 추적(12-18): 이미 있는 사건의 새 기록(합의·승인·판결·대법원 회의 배정)을 본다.

왜: 미국 소송 감시(us_litigation_watch.py)는 새 사건만 찾는다. 현대차·기아 차량 도난 소송(MDL 3052)은 12-02 「美 지방정부 28곳과 도난 소송
합의」, 12-17 「현대차 美 도난 소송, 내달 8일 대법원 심의」(상고 26-661) 같은 경쟁지 단독으로 이어졌는데 레이더에는 그 기록이 없었다.
탐침 #2108(12-18): 대법원 사건 JSON(robots 허용·요청 간격 1초)과 CourtListener 사건 기록 API(토큰, 최근 20줄)가 모두 열린다.

- 설정: data/tracked_cases.json(사건마다 출입처·근거·보도 대조 낱말). 실행마다 사건 하나에 한 번씩 부른다.
- 새 기록: 처음 보는 기록(CourtListener 기록 id, 대법원은 날짜+글)만. 사건을 처음 읽을 때는 기준선이지만 날짜가 지난 14일 안이면 새 기록(AGENTS.md 12-01).
- 등급: 대법원 회의 배정·결정(기각·허가·의견 요청)과 합의·승인·판결·기각·병합 재판 일정은 A, 대리인·기록 사본·기한 연장 같은 절차 기록은 C, 나머지 B.
- 결과는 기자 전용 저장소(us-litigation의 tracked 구역)로만. 공개 로그는 건수만. 조회 실패는 0건이 아니다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "data" / "tracked_cases.json"
CL_BASE = "https://www.courtlistener.com/api/rest/v4"
SCOTUS_JSON = "https://www.supremecourt.gov/RSS/Cases/JSON/{case}.json"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; tracked court dockets)", "Accept": "application/json"}
RECENT_NEW_DAYS = 14
KEEP_ENTRIES = 40
SEEN_MAX = 400
MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
CONFERENCE = re.compile(r"DISTRIBUTED for Conference of (\d{1,2})/(\d{1,2})/(20\d{2})", re.I)
SCOTUS_A = re.compile(r"DISTRIBUTED for Conference|Petition DENIED|Petition GRANTED|certiorari (?:is )?(?:denied|granted)|"
                      r"invit\w* the Solicitor General|JUDGMENT ISSUED|Rehearing DENIED|Application .* (?:granted|denied)", re.I)
CL_A = re.compile(r"settle|approv|judgment|verdict|dismiss|certif|injunction|sanction|bellwether|trial|remand|mandate|appeal|"
                  r"objection|fairness hearing|final order|summary judgment|mediat", re.I)
CL_C = re.compile(r"notice of appearance|pro hac vice|substitution of attorney|withdraw\w* (?:as )?(?:attorney|counsel)|transcript|"
                  r"courtesy cop|clerk'?s? notice|notice of (?:change|lodging)|extend (?:the )?time|extension of time|stipulation to (?:continue|extend)|"
                  r"application for leave to file under seal|errata", re.I)


def load_config(path=CONFIG):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [c for c in doc.get("cases") or [] if isinstance(c, dict) and c.get("id") and c.get("source") in ("courtlistener", "scotus")]


def scotus_date(text):
    m = re.match(r"\s*([A-Z][a-z]{2})\w*\s+(\d{1,2})\s+(20\d{2})", str(text or ""))
    if not m or m.group(1) not in MONTHS:
        return None
    return f"{m.group(3)}-{MONTHS[m.group(1)]:02d}-{int(m.group(2)):02d}"


def conference_of(text):
    m = CONFERENCE.search(str(text or ""))
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None


def tier_of(source, text):
    if source == "scotus":
        return ("A", "대법원 회의 배정·결정") if SCOTUS_A.search(text) else ("B", "대법원 사건 기록")
    if CL_C.search(text) and not CL_A.search(text):
        return "C", "절차 기록(대리인·기한·사본 등)"
    if CL_A.search(text):
        return "A", "합의·승인·판결·재판 일정 낱말"
    return "B", "사건 기록"


def _scotus(case, get, sleep):
    r = get(SCOTUS_JSON.format(case=case["case"]), headers=UA, timeout=40)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    doc = r.json() or {}
    out = []
    for x in doc.get("ProceedingsandOrder") or []:
        if not isinstance(x, dict):
            continue
        text = re.sub(r"\s+", " ", str(x.get("Text") or "")).strip()
        date = scotus_date(x.get("Date"))
        if not text or not date:
            continue
        key = "sc:" + hashlib.sha1(f"{date}|{text}".encode("utf-8")).hexdigest()[:16]
        out.append({"key": key, "date": date, "text": text[:600], **({"conference": conference_of(text)} if conference_of(text) else {})})
    return out


def _courtlistener(case, token, cl_call, budget, get, sleep):
    body, err = cl_call(f"{CL_BASE}/docket-entries/", token, budget, params={"docket": case["docket"], "order_by": "-date_filed"},
                        get=get, sleep=sleep)
    if err:
        raise RuntimeError(err)
    out = []
    for e in (body or {}).get("results") or []:
        if not isinstance(e, dict) or not e.get("id"):
            continue
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(e.get("description") or ""))).strip()
        date = str(e.get("date_filed") or "")[:10]
        if not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", date):
            continue
        out.append({"key": f"cle:{e['id']}", "date": date, "number": e.get("entry_number"), "text": text[:600] or "(기록 설명 없음)"})
    return out


def collect(cases, token, now, previous, *, cl_call, budget, get=None, sleep=time.sleep):
    """cases: load_config() 결과. previous: 지난 doc['tracked'] 또는 None. 돌려줌: (tracked 구역, 점검 줄 목록)."""
    if get is None:
        import requests
        get = requests.get
    stamp = now.isoformat(timespec="seconds")
    prev = previous or {}
    prev_cases = {c.get("id"): c for c in prev.get("cases") or [] if isinstance(c, dict)}
    seen = {k: list(v) for k, v in (prev.get("seen") or {}).items() if isinstance(v, list)}
    recent_from = (now.date() - dt.timedelta(days=RECENT_NEW_DAYS)).isoformat()
    out_cases, checks = [], []
    for case in cases:
        old = prev_cases.get(case["id"]) or {}
        first = case["id"] not in seen
        order = list(seen.get(case["id"]) or [])
        known = set(order)
        try:
            rows = _scotus(case, get, sleep) if case["source"] == "scotus" else _courtlistener(case, token, cl_call, budget, get, sleep)
            err = None
        except Exception as e:  # noqa: BLE001
            rows, err = [], str(e)[:80] or type(e).__name__
        checks.append({"source": f"주요 사건 추적 {case['id']}", "status": "failed" if err else "ok", "returned": len(rows), **({"error": err} if err else {})})
        entries = {x["key"]: x for x in old.get("entries") or [] if isinstance(x, dict) and x.get("key")}
        for r in rows:
            if r["key"] in known:
                continue
            known.add(r["key"])
            order.append(r["key"])
            announce = not first or r["date"] >= recent_from
            tier, why = tier_of(case["source"], r["text"])
            entries[r["key"]] = {**r, "id": f"track:{case['id']}:{r['key']}", "tier": tier, "why": why, "firstSeen": stamp,
                                 "isNew": bool(announce), "baseline": not announce}
        if not err:
            seen[case["id"]] = order[-SEEN_MAX:]
        kept = sorted(entries.values(), key=lambda x: (x.get("date") or "", x.get("number") or 0), reverse=True)[:KEEP_ENTRIES]
        conf = next((x.get("conference") for x in kept if x.get("conference")), None)
        out_cases.append({**{k: case.get(k) for k in ("id", "label", "beat", "source", "url", "checkTerms", "why", "docket", "case")},
                          "checkedAt": stamp if not err else old.get("checkedAt"), "status": "failed" if err else "ok",
                          **({"error": err} if err else {}), **({"conference": conf} if conf else {}), "entries": kept})
        if case is not cases[-1]:
            sleep(1.0)
    return {"generatedAt": stamp, "cases": out_cases, "seen": seen}, checks
