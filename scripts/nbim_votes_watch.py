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
투자 제외·관찰 목록(12-01 추가): NBIM 누리집의 '제외 기업' 표(서버가 그린 표 하나, 회사·분류·기준·결정·공개일 — robots 허용)를
실행마다 한 번 읽어 앞 실행과 비교한다. 출입처 이름이면 A(새로 오름·빠짐·결정 바뀜), 한국 회사로 보이는 영문 이름이면 B.
빠짐은 재편입일 수도, 상장폐지·합병·이름 변경일 수도 있다(확인 필요). 12-01 현재 출입처 중 포스코홀딩스가 2015-08-17부터
'심각한 환경 피해'로 제외돼 있다 — 이 회사의 NBIM 의결권 기록이 끊긴 까닭.
결과는 기자 전용 저장소(nbim-votes)로만. 공개 로그에는 건수만(회사·안건·표는 찍지 않는다).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as htmllib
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
MEETING_BUDGET = 40    # 12-01 첫 실행 25건으로 2건 남음 — 3월 정기주총 철에는 출입처 30여 곳이 한꺼번에 몰린다
RECHECK_DAYS = 10      # 회의일 앞뒤 이만큼은 실행마다 다시 읽는다(투표 의사가 늦게 올라오거나 바뀔 수 있다)
FIRST_RUN_DAYS = 14    # 첫 실행이라도 회의일이 앞으로거나 이 안이면 올린다
KEEP_DAYS = 400
EXCLUSION_URL = "https://www.nbim.no/en/responsible-investment/ethical-exclusions/exclusion-of-companies/"
KOREAN_NAME = re.compile(r"^(?:Korea|Korean|Hyundai|Kia\b|POSCO|Posco|LG\b|SK\b|Samsung|Hanwha|Lotte|Doosan|GS\b|Kumho|Hankook|KT&G|KT\b|"
                         r"Pan Ocean|Hyosung|HD\b|HL\b|SeAH|Seah|Dongkuk|Young ?Poong|KEPCO|Kepco|S-Oil|S-OIL|Daewoo|CJ\b|Shinsegae|"
                         r"Kakao|Naver|Celltrion|Ecopro|EcoPro|Hanjin|Hanon|Taihan|Taekwang|Nexen|Mando|OCI\b|KG\b|Halla|Kolon|Hanssem|Ssangyong|SsangYong)")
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
        # 12-01 16:38 실행이 지난 주총(예산 밖 기준선)을 새 항목으로 올린 것 — 지우지 않고 C(지난 기록)로 내린다
        if (isinstance(e, dict) and str(e.get("id", "")).startswith("nbim:") and e.get("kind") == "NBIM 의결권" and e.get("tier") != "C"
                and str(e.get("date") or "") < _days_before(e.get("detectedAt"), FIRST_RUN_DAYS)):
            e.update(tier="C", kind="NBIM 의결권(지난 기록)",
                     text=str(e.get("text") or "") + " · 지난 주총을 첫 실행 뒤 늦게 읽은 기록 — 새 변화 아님(12-01 수정 전 실행이 새 항목으로 올림)")


def _days_before(stamp, days):
    try:
        return (dt.datetime.fromisoformat(str(stamp)) - dt.timedelta(days=days)).date().isoformat()
    except ValueError:
        return ""


def _cell(raw):
    t = htmllib.unescape(re.sub(r"(?s)<[^>]+>", " ", raw or "")).replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


def parse_exclusions(page):
    """NBIM '제외 기업' 표 → [{company, note, category, criterion, decision, date, url}] + 갱신 문구."""
    rows = []
    for tr in re.findall(r"(?is)<tr\b.*?</tr>", page or ""):
        tds = re.findall(r"(?is)<td\b[^>]*>(.*?)</td>", tr)
        if len(tds) < 6:
            continue
        name = _cell(tds[0])
        if not name:
            continue
        href = re.search(r'href="([^"]+)"', tds[0])
        day = _cell(tds[5])
        m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", day)
        rows.append({"company": name, "note": _cell(tds[1])[:120], "category": _cell(tds[2]), "criterion": _cell(tds[3])[:160],
                     "decision": _cell(tds[4]), "date": f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else day,
                     "url": ("https://www.nbim.no" + href.group(1)) if href and href.group(1).startswith("/") else (href.group(1) if href else "")})
    upd = re.search(r"(?i)last updated on\s*([^<.]{3,40})", page or "")
    return rows, (_cell(upd.group(1)) if upd else "")


def name_key(name):
    t = re.sub(r"\(.*?\)", " ", str(name or "")).lower()
    words = [w for w in re.sub(r"[^a-z0-9&]+", " ", t).split() if w not in {"inc", "corp", "corporation", "co", "ltd", "limited", "plc", "company", "the"}]
    return " ".join(words)


def exclusion_events(rows, old_rows, beat_names, *, stamp, now, first, have):
    """앞 실행 표와 비교 — 새로 오름·빠짐·결정 바뀜. 출입처 A, 한국 회사로 보이는 이름 B, 나머지는 항목 없이 표만."""
    def who(name):
        k = name_key(name)
        for beat, keys in beat_names.items():
            if k and k in keys:
                return beat, "A"
        return (name, "B") if KOREAN_NAME.match(name or "") else (None, None)

    cur = {r["company"]: r for r in rows}
    old = {r["company"]: r for r in old_rows or []}
    recent = (now - dt.timedelta(days=FIRST_RUN_DAYS)).date().isoformat()
    out = []
    for name, r in cur.items():
        o = old.get(name)
        if first or not old_rows:
            if not (r.get("date", "") >= recent):
                continue
            kind = "NBIM 투자 " + ("관찰" if r["decision"].lower().startswith("obs") else "제외")
        elif o is None:
            kind = "NBIM 투자 " + ("관찰" if r["decision"].lower().startswith("obs") else "제외") + " 새로"
        elif (o.get("decision"), o.get("criterion")) != (r.get("decision"), r.get("criterion")):
            kind = "NBIM 투자 제외·관찰 바뀜"
        else:
            continue
        beat, tier = who(name)
        if not beat:
            continue
        eid = f"nbimx:{name_key(name)}:{r.get('decision')}:{r.get('date')}"
        if eid in have:
            continue
        was = f" · 앞서 {o.get('decision')}({o.get('criterion')}, {o.get('date')})" if o and kind.endswith("바뀜") else ""
        out.append({"id": eid, "tier": tier, "kind": kind, "company": beat, "related": tier != "A", "date": r.get("date") or stamp[:10], "ahead": False,
                    "detectedAt": stamp, "url": r.get("url") or EXCLUSION_URL,
                    "text": (f"노르웨이 국부펀드(NBIM) {kind.replace('NBIM ', '', 1)} — {r['company']}{'' if tier == 'A' else '(출입처 아님 — 한국 회사로 보이는 이름)'}: "
                             f"{r.get('decision')} · {r.get('category')} · 기준 「{r.get('criterion')}」 · 공개일 {r.get('date')}{was}"
                             f" · NBIM 제외 기업 표(누리집) — 결정 보도자료·윤리위원회 권고문 확인")[:900]})
    if old_rows and not first:
        for name, o in old.items():
            if name in cur:
                continue
            beat, tier = who(name)
            if not beat:
                continue
            eid = f"nbimx:{name_key(name)}:removed:{stamp[:10]}"
            if eid in have:
                continue
            out.append({"id": eid, "tier": tier, "kind": "NBIM 투자 제외 목록에서 빠짐", "company": beat, "related": tier != "A", "date": stamp[:10], "ahead": False,
                        "detectedAt": stamp, "url": EXCLUSION_URL,
                        "text": (f"노르웨이 국부펀드(NBIM) 제외·관찰 목록에서 빠짐 — {name}{'' if tier == 'A' else '(출입처 아님 — 한국 회사로 보이는 이름)'}: "
                                 f"앞서 {o.get('decision')} · 기준 「{o.get('criterion')}」 · 공개일 {o.get('date')} · 재편입일 수도, 상장폐지·합병·이름 변경일 수도 있다 — "
                                 f"NBIM 보도자료·목록 머리말 확인")[:900]})
    return out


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
    # 읽는 순서(12-01): 2주 안 다가오는 주총(가까운 날부터 — 투표 의사가 먼저 올라오고 단독이 나는 곳, 블로터 11-23 현대모비스) →
    # 지난 10일(늦게 올라오거나 바뀐 표) → 더 먼 다가오는 주총 → 처음 보는 지난 주총(최근부터). 예전에는 날짜 내림차순이라
    # 두 달 뒤 주총을 먼저 읽고, 정기주총 철에 예산이 모자라면 코앞 주총을 남길 수 있었다.
    today = now.date().isoformat()
    soon = (now + dt.timedelta(days=14)).date().isoformat()

    def order(t):
        day = str(t[2].get("meetingDate") or "")[:10]
        try:
            o = dt.date.fromisoformat(day).toordinal()
        except ValueError:
            o = 0
        if today <= day <= soon:
            return (0, o)
        if lo <= day < today:
            return (1, -o)
        if day > soon:
            return (2, o)
        return (3, -o)
    todo.sort(key=order)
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
        # 처음 보는 주총은 회의일이 앞으로거나 지난 14일 안일 때만 올린다 — 첫 실행뿐 아니라 그 뒤에도.
        # 12-01 16:38 두 번째 실행: 첫 실행 예산(25건) 밖이던 2026-03 정기주총 2건(효성중공업·현대모비스)이 '처음 봄'이라 새 항목으로 올라왔다.
        # 새로 생긴 주총은 회의 전에 목록에 오르므로 이 조건으로 놓치지 않는다.
        if (old is None and not recent) or (old is not None and not changed):
            continue
        eid = f"nbim:{mid}:{sig}"
        if eid in have:
            continue
        events.append({"id": eid, "tier": rec["tier"], "kind": "NBIM 의결권" + (" 바뀜" if changed else ""), "company": beat, "related": related,
                       "date": rec["date"], "ahead": rec["ahead"], "detectedAt": stamp, "url": "https://www.nbim.no/en/responsible-investment/voting/our-voting-records/",
                       "text": event_text(rec) + (f" · 앞서 본 기록과 달라짐(안건 {old.get('items')}·반대 {old.get('against')}·기권 등 {old.get('soft')} → 지금 {sig.replace(':', '·')})" if changed else "")})
        have.add(eid)
    # 투자 제외·관찰 목록(누리집 표 한 장) — 의결권 API와 따로 센다
    xcheck = {"source": "NBIM 투자 제외 목록", "status": "ok", "rows": 0}
    exclusions = list(prev.get("exclusions") or [])
    beat_names = {}
    for c in companies + [c for c in prev.get("companies") or [] if isinstance(c, dict)]:
        beat_names.setdefault(c.get("beat"), set()).add(name_key(c.get("name")))
    for beat, names in (cfg.get("english") or {}).items():
        beat_names.setdefault(beat, set()).update(name_key(n) for n in names)
    beat_names = {b: {k for k in ks if k} for b, ks in beat_names.items() if b}
    try:
        r = get(EXCLUSION_URL, headers={"User-Agent": UA, "Accept": "text/html"}, timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        rows, updated = parse_exclusions(r.text)
        if len(rows) < 50:
            raise RuntimeError(f"표 {len(rows)}줄(모양 바뀜?)")
        for e in exclusion_events(rows, prev.get("exclusions"), beat_names, stamp=stamp, now=now, first=first or "exclusions" not in prev, have=have):
            events.append(e)
            have.add(e["id"])
        exclusions = rows
        xcheck.update(rows=len(rows), updated=updated)
    except Exception as e:  # noqa: BLE001
        xcheck.update(status="failed", error=f"제외 목록 {str(e)[:40] or type(e).__name__}")   # 앞 실행 표 유지(비교하지 않음)
    xcheck["beatListed"] = [{"beat": b, "company": r["company"], "decision": r["decision"], "criterion": r["criterion"], "date": r["date"]}
                            for r in exclusions for b, ks in beat_names.items() if name_key(r["company"]) in ks]
    if len(todo) > MEETING_BUDGET:
        check["pending"] = len(todo) - MEETING_BUDGET
    if errors:
        check.update(status="failed" if check["found"] == 0 else "partial", error="; ".join(errors[:4]))
    if missing:
        check["notInNbim"] = missing
    kept = sorted((m for m in meetings.values() if str(m.get("date")) >= keep), key=lambda m: m.get("date") or "", reverse=True)
    status = check["status"] if check["status"] != "ok" or xcheck["status"] == "ok" else "partial"
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": [check, xcheck], "baselineAt": prev.get("baselineAt") or stamp,
            "companies": companies, "meetings": kept[:300], "events": events[-120:], "exclusions": exclusions,
            "rules": ["NBIM(노르웨이 국부펀드) 공개 의결권 기록이다 — 회의일 전에 올라온 것은 투표 의사(표결 결과 아님).",
                      "안건·사유는 영문 원문 그대로다. 회사 권고(managementRec)와 다른 표만 짚는다. 지분율·보유 여부는 이 기록에 없다.",
                      "NBIM 기록에 없는 출입처는 조회 실패가 아니라 기록 없음(보유 안 함·상장 전 등)이다.",
                      "투자 제외·관찰은 NBIM 누리집 표다. 목록에서 빠짐은 재편입일 수도, 상장폐지·합병·이름 변경일 수도 있다."]}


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
    c, x = doc["checks"][0], doc["checks"][1]
    fresh = sum(1 for e in doc["events"] if e.get("detectedAt") == doc["generatedAt"])
    # 공개 로그에는 건수만(회사·안건·표는 찍지 않는다)
    print(f"::notice title=nbim-votes::상태 {doc['status']} · 출입처 {c['companies']}곳 중 NBIM 기록 {c['found']}곳 · 주총 읽음 {c['meetingsRead']}"
          f" · 저장 주총 {len(doc['meetings'])} · 이번 새 항목 {fresh}" + (f" · 못 읽은 주총 {c['pending']}" if c.get("pending") else "")
          + (f" · {c['error']}" if c.get("error") else "") + f" · 제외 목록 {x['status']} {x.get('rows', 0)}줄"
          + (f"(출입처 {len(x.get('beatListed') or [])}곳)" if x.get("beatListed") is not None else "") + (f" · {x['error']}" if x.get("error") else ""))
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
