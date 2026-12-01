"""노르웨이 국부펀드(NBIM, 노르웨이 정부연기금 운용사) 의결권 — 출입처 주총 안건별 찬성·반대·기권과 반대 사유.

근거(12-01, 기자 'NBIM 키' — API 접근 신청 뒤 키를 저장소 secret NBIM_API_KEY로 넣음): NBIM은 세계 최대 단일 기관투자가로
출입처 대부분의 주주다. 주총 전에 투표 의사를 공개하고(누리집·API), 반대하면 사유(voterRationale)를 적는다 — 국민연금
의결권 감시(kr_signals section=nps)와 같은 갈래의 해외 기관 의결권이다.
API(기자가 받은 안내, 12-01): https://vd.a.nbim.no — 머리 x-api-key. 경로
  /v1/ds/tickers · /v1/ds/companies · /v1/query/ticker/<ticker> · /v1/query/company/<companyname> ·
  /v1/query/companyid/<companyid> · /v1/query/isin/<isin> · /v1/query/meeting/<meetingid>
탐침(12-01, GitHub 실행 — 상태·칸 이름·건수만):
- /v1/query/ticker/005380 → companies[0]{id, name, country, Ticker, isin, meetings[{meetingId, meetingDate, meetingType}]}.
  거래소 6자리 숫자로 찾는다(회사 이름에 쉼표가 있으면 company 경로는 'Error! Invalid input!').
- /v1/query/meeting/<id> → meeting{companyName, meetingDate, meetingType, meetingVotes[{proposalNumber, proposalText, proponent,
  managementRec, voteInstruction, voterRationale}]}. 고려아연 2026-09-09 임시주총: 7개 안건 중 회사 권고 For에 NBIM Against 3.
- 데이터는 보통 매일 오전 10시(CET, 한국 18시 무렵) 갱신 — 한국 시각 저녁에 한 번 돈다.

하는 일: 출입처 상장사(data/nbim_votes.json — 기자 출입처 목록의 상장사 거래소 번호)마다 회사 기록을 받고, 처음 보는 주총과
회의일 10일 안팎(앞으로 + 지난 10일)의 주총은 표결 기록을 읽는다(실행마다 MEETING_BUDGET건).
등급: A = 출입처 주총에서 회사 권고와 다르게 반대(또는 주주 제안에 회사 반대인데 NBIM 찬성) — 회의일 전이면 '투표 의사 공개(주총 전)'
      B = 기권·불행사만 다르거나, 관련 기업(효성중공업 등)의 회사 권고와 다른 표
      C = 모두 회사 권고대로
첫 실행은 기준선 — 다만 회의일이 앞으로거나 지난 14일 안인 주총은 올린다(12-01 EU 기업결합 교훈: 첫 실행 기준선이 최근 결정을 가렸다).
결과는 기자 전용 저장소(nbim-votes)로만. 공개 로그에는 건수만(회사·안건·표는 찍지 않는다).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SCHEMA = "nbim_votes/v1"
KST = dt.timezone(dt.timedelta(hours=9))
BASE = "https://vd.a.nbim.no"
CONFIG = Path(__file__).resolve().parent.parent / "data" / "nbim_votes.json"
UA = "seoul-reporting-radar (newsroom research; NBIM voting API)"
PAUSE = 0.6
MEETING_BUDGET = 25
RECHECK_DAYS = 10      # 회의일 앞뒤 이만큼은 실행마다 다시 읽는다(투표 의사가 늦게 올라오거나 바뀔 수 있다)
FIRST_RUN_DAYS = 14    # 첫 실행이라도 회의일이 앞으로거나 이 안이면 올린다
KEEP_DAYS = 400
AGAINST = {"against", "withhold"}
SOFT = {"abstain", "do not vote", "none", "take no action", ""}


def now_kst():
    return dt.datetime.now(KST)


def load_config(path=CONFIG):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def norm_vote(v):
    return re.sub(r"\s+", " ", str(v or "")).strip().lower()


def contrary(vote):
    """한 안건이 회사 권고와 어떻게 다른가: 'against'(회사 권고 반대로 표), 'soft'(기권·불행사), None(같음·권고 없음)."""
    mgmt, ins = norm_vote(vote.get("managementRec")), norm_vote(vote.get("voteInstruction"))
    if mgmt in ("for", "against") and ins in ("for", "against", "withhold") and ins != mgmt:
        return "against"
    if mgmt in ("for", "against") and ins in SOFT - {""}:
        return "soft"
    return None


def rationale(raw):
    """voterRationale은 글이 아니라 [{'publicRationaleOutgoing': '…'}] 꼴 목록으로 온다(12-01 첫 실행에서 확인) — 글만 꺼낸다.
    예전 실행이 목록을 그대로 str()로 저장한 값('[{'publicRationaleOutgoing': '…' 꼴, 잘린 것 포함)도 글로 되돌린다."""
    out = []

    def walk(x):
        if isinstance(x, dict):
            for k in ("publicRationaleOutgoing", "publicRationale", "rationale", "text"):
                if x.get(k):
                    walk(x[k])
                    return
            for v in x.values():
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
        elif x is not None:
            text = str(x)
            m = re.match(r"^\s*\[\s*\{\s*'[A-Za-z]+'\s*:\s*['\"](.*?)(?:['\"]\s*\}\s*\])?\s*$", text, re.S)
            parts = re.split(r"['\"]\s*\}\s*,\s*\{\s*'[A-Za-z]+'\s*:\s*['\"]", m.group(1)) if m else [text]
            for t in parts:
                t = re.sub(r"\s+", " ", t.replace("\\u202f", " ").replace("\\xa0", " ").replace("\u202f", " ")).strip()
                if t and t not in out:
                    out.append(t)

    walk(raw)
    return " / ".join(out)


def _clean_old(meetings, events):
    """앞선 실행이 남긴 목록 꼴 사유를 글로 고친다(저장소의 지난 기록 — 다시 읽지 않는 주총도)."""
    for m in meetings.values():
        for c in m.get("contrary") or []:
            if isinstance(c, dict) and c.get("why"):
                c["why"] = rationale(c["why"])[:400]
    for e in events:
        if isinstance(e, dict) and "[{'" in str(e.get("text") or ""):
            e["text"] = re.sub(r"\[\{'[A-Za-z]+':\s*['\"]", "", e["text"]).replace("\\u202f", " ")


def get_json(get, path, key):
    r = get(BASE + path, headers={"x-api-key": key, "Accept": "application/json", "User-Agent": UA}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    return r.json()


def summarize(meeting, votes, beat, related, *, now):
    cons = [(v, contrary(v)) for v in votes]
    against = [v for v, c in cons if c == "against"]
    soft = [v for v, c in cons if c == "soft"]
    day = str(meeting.get("meetingDate") or "")[:10]
    ahead = bool(day) and day > now.date().isoformat()
    if against and not related:
        tier = "A"
    elif against or soft:
        tier = "B"
    else:
        tier = "C"
    return {"against": len(against), "soft": len(soft), "items": len(votes), "ahead": ahead, "tier": tier,
            "contrary": [{"no": str(v.get("proposalNumber") or v.get("proposalSequence") or ""), "text": str(v.get("proposalText") or "")[:200],
                          "proponent": str(v.get("proponent") or ""), "mgmt": str(v.get("managementRec") or ""), "vote": str(v.get("voteInstruction") or ""),
                          "why": rationale(v.get("voterRationale"))[:400]} for v in against + soft][:12]}


def event_text(rec):
    kind = {"Annual": "정기주총", "Special": "임시주총"}.get(rec.get("type"), rec.get("type") or "주총")
    head = (f"노르웨이 국부펀드(NBIM) 의결권 — {rec['beat']}{'(관련 기업)' if rec.get('related') else ''} {kind} {rec['date']}: "
            f"안건 {rec['items']}건 중 회사 권고와 다른 표 {rec['against'] + rec['soft']}건(반대 {rec['against']}·기권 등 {rec['soft']})")
    if not rec["against"] and not rec["soft"]:
        head = (f"노르웨이 국부펀드(NBIM) 의결권 — {rec['beat']}{'(관련 기업)' if rec.get('related') else ''} {kind} {rec['date']}: "
                f"안건 {rec['items']}건 모두 회사 권고대로")
    parts = []
    for c in rec.get("contrary") or []:
        if len(parts) >= 3:
            break
        who = "주주 제안" if c["proponent"].lower().startswith("share") else "회사 안건"
        parts.append(f"「{c['no']} {c['text'][:90]}」({who}, 회사 {c['mgmt']} → NBIM {c['vote']}{'; 사유 「' + c['why'][:120] + '」' if c['why'] else ''})")
    tail = (" · 회의일 전 공개된 투표 의사(표결 결과 아님)" if rec.get("ahead") else "") + " · NBIM 공개 의결권 기록(영문 원문 그대로) — 회사 확인"
    return (head + (" · " + " / ".join(parts) if parts else "") + tail)[:1200]


def run(now, previous=None, *, key, get=None, sleep=time.sleep, config=None):
    if get is None:
        import requests
        get = requests.get
    cfg = config or load_config()
    prev = previous if isinstance(previous, dict) and previous.get("schema") == SCHEMA else {}
    first = not prev
    stamp = now.isoformat(timespec="seconds")
    check = {"source": "NBIM 의결권 API", "status": "ok", "companies": 0, "found": 0, "meetingsRead": 0}
    errors, missing = [], []
    meetings = {str(m["id"]): m for m in prev.get("meetings") or [] if isinstance(m, dict) and m.get("id")}
    events = list(prev.get("events") or [])
    _clean_old(meetings, events)
    have = {e.get("id") for e in events}
    companies = []
    targets = [(b, c, False) for b, c in (cfg.get("companies") or {}).items()] + [(b, c, True) for b, c in (cfg.get("related") or {}).items()]
    todo = []
    lo = (now - dt.timedelta(days=RECHECK_DAYS)).date().isoformat()
    hi = (now + dt.timedelta(days=60)).date().isoformat()
    keep = (now - dt.timedelta(days=KEEP_DAYS)).date().isoformat()
    for beat, code, related in targets:
        check["companies"] += 1
        try:
            j = get_json(get, f"/v1/query/ticker/{code}", key)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{beat} {str(e)[:30] or type(e).__name__}")
            sleep(PAUSE)
            continue
        sleep(PAUSE)
        cs = j.get("companies") if isinstance(j.get("companies"), list) else []
        if not cs:
            missing.append(beat)   # NBIM 기록에 없음(보유 안 함·상장 전 등) — 조회 실패 아님
            continue
        c = cs[0]
        check["found"] += 1
        ms = sorted(c.get("meetings") or [], key=lambda m: str(m.get("meetingDate")))
        companies.append({"beat": beat, "code": code, "related": related, "nbimId": c.get("id"), "name": c.get("name"),
                          "meetings": len(ms), "last": str(ms[-1].get("meetingDate"))[:10] if ms else None})
        for m in ms:
            mid, day = str(m.get("meetingId")), str(m.get("meetingDate") or "")[:10]
            if not mid or day < keep:
                continue
            old = meetings.get(mid)
            if old is None or lo <= day <= hi:
                todo.append((beat, related, m, old))
    todo.sort(key=lambda t: str(t[2].get("meetingDate")), reverse=True)
    for beat, related, m, old in todo[:MEETING_BUDGET]:
        mid = str(m["meetingId"])
        try:
            j = get_json(get, f"/v1/query/meeting/{mid}", key)
            meet = j.get("meeting") or {}
            votes = meet.get("meetingVotes") or []
        except Exception as e:  # noqa: BLE001
            errors.append(f"{beat} 주총 {str(e)[:30] or type(e).__name__}")
            sleep(PAUSE)
            continue
        sleep(PAUSE)
        check["meetingsRead"] += 1
        s = summarize(m, votes, beat, related, now=now)
        rec = {"id": mid, "beat": beat, "related": related, "company": meet.get("companyName") or "", "date": str(m.get("meetingDate"))[:10],
               "type": m.get("meetingType") or "", **s, "firstSeen": (old or {}).get("firstSeen") or stamp, "readAt": stamp}
        sig = f"{rec['items']}:{rec['against']}:{rec['soft']}"
        changed = old is not None and old.get("sig") != sig
        rec["sig"] = sig
        meetings[mid] = rec
        recent = rec["date"] >= (now - dt.timedelta(days=FIRST_RUN_DAYS)).date().isoformat()
        if not rec["items"]:
            continue   # 표결 기록이 아직 없는 주총(회의 목록에만 있음) — 다음 실행에서 다시
        if (first and not recent) or (old is not None and not changed):
            continue
        eid = f"nbim:{mid}:{sig}"
        if eid in have:
            continue
        events.append({"id": eid, "tier": rec["tier"], "kind": "NBIM 의결권" + (" 바뀜" if changed else ""), "company": beat, "related": related,
                       "date": rec["date"], "ahead": rec["ahead"], "detectedAt": stamp, "url": "https://www.nbim.no/en/responsible-investment/voting/our-voting-records/",
                       "text": event_text(rec) + (f" · 앞서 본 기록과 달라짐(안건 {old.get('items')}·반대 {old.get('against')}·기권 등 {old.get('soft')} → 지금 {sig.replace(':', '·')})" if changed else "")})
        have.add(eid)
    if len(todo) > MEETING_BUDGET:
        check["pending"] = len(todo) - MEETING_BUDGET
    if errors:
        check.update(status="failed" if check["found"] == 0 else "partial", error="; ".join(errors[:4]))
    if missing:
        check["notInNbim"] = missing
    kept = sorted((m for m in meetings.values() if str(m.get("date")) >= keep), key=lambda m: m.get("date") or "", reverse=True)
    return {"schema": SCHEMA, "generatedAt": stamp, "status": check["status"], "checks": [check], "baselineAt": prev.get("baselineAt") or stamp,
            "companies": companies, "meetings": kept[:300], "events": events[-120:],
            "rules": ["NBIM(노르웨이 국부펀드) 공개 의결권 기록이다 — 회의일 전에 올라온 것은 투표 의사(표결 결과 아님).",
                      "안건·사유는 영문 원문 그대로다. 회사 권고(managementRec)와 다른 표만 짚는다. 지분율·보유 여부는 이 기록에 없다.",
                      "NBIM 기록에 없는 출입처는 조회 실패가 아니라 기록 없음(보유 안 함·상장 전 등)이다."]}


def main():
    ap = argparse.ArgumentParser(description="NBIM 의결권(기자 전용 저장소로)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    import private_store
    key = os.environ.get("NBIM_API_KEY", "").strip()
    if not key:
        print("::warning title=nbim-votes::NBIM_API_KEY 미설정 — 조회하지 않음")
        return 0
    now = now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token and not a.dry_run:
        try:
            previous = private_store.get("nbim-votes", token)
        except private_store.StoreError as e:
            print(f"::warning title=nbim-votes-state::이전 상태 조회 실패({e}) — 이번에는 저장하지 않는다(기준선을 다시 잡지 않으려고)")
            return 0
    doc = run(now, previous, key=key)
    c = doc["checks"][0]
    fresh = sum(1 for e in doc["events"] if e.get("detectedAt") == doc["generatedAt"])
    # 공개 로그에는 건수만(회사·안건·표는 찍지 않는다)
    print(f"::notice title=nbim-votes::상태 {doc['status']} · 출입처 {c['companies']}곳 중 NBIM 기록 {c['found']}곳 · 주총 읽음 {c['meetingsRead']}"
          f" · 저장 주총 {len(doc['meetings'])} · 이번 새 항목 {fresh}" + (f" · 못 읽은 주총 {c['pending']}" if c.get("pending") else "")
          + (f" · {c['error']}" if c.get("error") else ""))
    if a.dry_run or not token:
        if not token and not a.dry_run:
            print("::warning title=nbim-votes-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return 0
    if doc["status"] == "failed" and previous:
        print("::warning title=nbim-votes::조회 실패 — 이전 결과 유지(0건 아님)")
        return 0
    status = private_store.put("nbim-votes", doc, token)
    print(f"::notice title=nbim-votes-push::기자 전용 저장소 전송 HTTP {status}")
    return 0 if status == 200 else 1


if __name__ == "__main__":
    sys.exit(main())
