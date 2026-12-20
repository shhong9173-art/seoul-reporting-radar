"""진행 중인 주요 소송 추적(12-18): 이미 있는 사건의 새 기록(합의·승인·판결·대법원 회의 배정)을 본다.

왜: 미국 소송 감시(us_litigation_watch.py)는 새 사건만 찾는다. 현대차·기아 차량 도난 소송(MDL 3052)은 12-02 「美 지방정부 28곳과 도난 소송
합의」, 12-17 「현대차 美 도난 소송, 내달 8일 대법원 심의」(상고 26-661) 같은 경쟁지 단독으로 이어졌는데 레이더에는 그 기록이 없었다.
탐침 #2108(12-18): 대법원 사건 JSON(robots 허용·요청 간격 1초)과 CourtListener 사건 기록 API(토큰, 최근 20줄)가 모두 열린다.

- 설정: data/tracked_cases.json(사건마다 출입처·근거·보도 대조 낱말). 실행마다 사건 하나에 한 번씩 부른다.
  12-20: CourtListener 사건 id를 모르면 법원·사건 번호(court·docketNumber)만 적는다 — 첫 실행에 검색 API(RECAP)로 한 번 찾아 저장하고 다음부터 그 id.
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
                      r"invit\w* the Solicitor General|JUDGMENT ISSUED|Rehearing DENIED|Application .*\b(?:stay|injunction)\b.* (?:granted|denied)", re.I)
# 12-18 운영: 상고 기한 연장 신청·허가('Application (26A342) granted by Justice Kagan extending the time …')가 A로 떴다 — 기한 연장은 절차(C)
SCOTUS_C = re.compile(r"extend(?:ing)? (?:further )?the time|extension of time|Blanket Consent|consent to the filing of amicus", re.I)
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
        if SCOTUS_A.search(text):
            return "A", "대법원 회의 배정·결정"
        return ("C", "절차 기록(기한 연장 등)") if SCOTUS_C.search(text) else ("B", "대법원 사건 기록")
    if CL_C.search(text) and not CL_A.search(text):
        return "C", "절차 기록(대리인·기한·사본 등)"
    if CL_A.search(text):
        return "A", "합의·승인·판결·재판 일정 낱말"
    return "B", "사건 기록"


RELATED = re.compile(r"\b\d{2}[-A]\d{1,5}\b", re.I)


APPLICATION_REF = re.compile(r"Application\s*\((\d{2}A\d{1,5})\)", re.I)


def related_of(doc):
    """대법원 사건 JSON의 이어진 사건 번호 — RelatedCaseNumber·'Linked…' 칸, 그리고 기록 글의 'Application (26A342)'(상고 26-697 기록에
    기한 연장 신청 26A342가 적힌다 — 12-18 23:00 운영에서 RelatedCaseNumber만으로는 못 이었다). 하급심 사건 번호 칸은 보지 않는다(번호가 겹칠 수 있음)."""
    doc = doc or {}
    text = " ".join(str(v) for k, v in doc.items() if k == "RelatedCaseNumber" or str(k).lower().startswith("linked"))
    nums = {x.upper() for x in RELATED.findall(text)}
    for x in doc.get("ProceedingsandOrder") or []:
        if isinstance(x, dict):
            nums |= {m.upper() for m in APPLICATION_REF.findall(str(x.get("Text") or ""))}
    nums.discard(str(doc.get("CaseNumber") or "").upper())
    return sorted(nums)


def _scotus(case, get, sleep, linked=None):
    r = get(SCOTUS_JSON.format(case=case["case"]), headers=UA, timeout=40)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    doc = r.json() or {}
    if linked is not None:
        linked.update(related_of(doc))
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


def norm_docket_no(value):
    """연방지법 사건 번호 꼴 맞추기: '2:23-cv-00539-JRG-RSP'·'2:23-cv-539' → '2:23-cv-539'(판사 꼬리·앞자리 0을 뗀다)."""
    m = re.search(r"(\d+):(\d{2})-([a-z]{2,3})-0*(\d+)", str(value or ""), re.I)
    return f"{m.group(1)}:{m.group(2)}-{m.group(3).lower()}-{int(m.group(4))}" if m else str(value or "").strip().lower()


def _resolve_docket(case, token, cl_call, budget, get, sleep):
    """12-20: 설정에 CourtListener 사건 id가 없고 법원·사건 번호만 있으면 검색 API(type=r)로 한 번 찾는다.
    법원 id와 사건 번호가 꼭 같은 결과의 사건 id가 하나일 때만 쓴다(없거나 여럿이면 실패 — 0건이 아니라 미확인)."""
    want, court = norm_docket_no(case.get("docketNumber")), str(case.get("court") or "").strip().lower()
    body, err = cl_call(f"{CL_BASE}/search/", token, budget, params={"q": f'docketNumber:"{case.get("docketNumber")}"', "type": "r", "court": court},
                        get=get, sleep=sleep)
    if err:
        raise RuntimeError(err)
    ids = {r.get("docket_id") for r in (body or {}).get("results") or [] if isinstance(r, dict) and r.get("docket_id")
           and str(r.get("court_id") or "").lower() == court and norm_docket_no(r.get("docketNumber")) == want}
    if len(ids) != 1:
        raise RuntimeError(f"사건 번호 {case.get('docketNumber')} 찾기 {len(ids)}건")
    return ids.pop()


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


# 12-18 대법원 새 사건 찾기: 사건 검색(GET search.aspx?Search=…&type=Docket — robots 허용·요청 간격 1초, 탐침 #2112: 'Hyundai Motor'로
# 26-697·26-661이 나옴)에서 최근 두 해 사건 번호를 모아, 처음 보는 번호는 사건 JSON을 한 번 읽어 당사자 칸에 출입처 법인 이름이 있을 때만
# 추적 사건으로 더한다(자동 발견 — 기자 전용 저장소에만, 설정 파일은 그대로). 출입처가 아닌 번호는 기억해 다시 읽지 않는다.
SEARCH = "https://www.supremecourt.gov/search.aspx?Search={q}&type=Docket"
SEARCH_NAMES = (("현대차", "Hyundai Motor"), ("기아", "Kia America"), ("기아", "Kia Corporation"), ("포스코", "POSCO"),
                ("현대제철", "Hyundai Steel"), ("LG화학", "LG Chem"), ("한화솔루션", "Hanwha"), ("한국타이어", "Hankook"))
PARTY_NAMES = [
    ("현대차", r"Hyundai Motor (?:America|Company|Co\b|Manufacturing)|Genesis Motor America"),
    ("기아", r"\bKia (?:America|Corporation|Corp\b|Motors (?:America|Corporation|Manufacturing)|Georgia)"),
    ("포스코", r"\bPOSCO\b(?!\s*(?:International|Future|E&C|DX))"), ("현대제철", r"Hyundai Steel"), ("LG화학", r"\bLG Chem\b"),
    ("한화솔루션", r"Hanwha (?:Q ?CELLS|Solutions)|\bQ ?CELLS\b"), ("한국타이어", r"Hankook Tire"), ("현대모비스", r"Hyundai Mobis|\bMobis\b"),
    ("세아제강", r"SeAH Steel"), ("고려아연", r"Korea Zinc"), ("SK이노베이션", r"\bSK Innovation"),
]
DOCKET_NO = re.compile(r"docketfiles/html/public/(\d{2}[-A]\d{1,5})\.html", re.I)
DISCOVER_GAP = 1.5      # robots 요청 간격 1초보다 넉넉히
NEW_CASE_DAYS = 60      # 사건 등록이 이보다 최근이면 '새 사건 찾음'을 A로


def party_beats(doc):
    text = " ".join(str(doc.get(k) or "") for k in ("PetitionerTitle", "RespondentTitle", "AttorneyHeaderPetitioner", "AttorneyHeaderRespondent"))
    for k in ("Petitioner", "Respondent", "Other"):
        for x in doc.get(k) or []:
            if isinstance(x, dict):
                text += " " + " ".join(str(v) for v in x.values() if isinstance(v, str))
    return sorted({ko for ko, rx in PARTY_NAMES if re.search(rx, text, re.I)})


def discover(known_nos, prev, now, get, sleep, years=None):
    """known_nos: 이미 추적하는 대법원 사건 번호. 돌려줌: (새로 찾은 사건 설정 목록, 출입처 아님으로 본 번호 목록, 점검 줄)."""
    years = years or {str(now.year % 100), str((now.year - 1) % 100)}
    skip = {f"scotus-{str(n).lower()}" for n in known_nos} | set(prev.get("notBeat") or [])
    found_nos, errors, searched = [], [], 0
    for ko, q in SEARCH_NAMES:
        sleep(DISCOVER_GAP)
        try:
            r = get(SEARCH.format(q=q.replace(" ", "+")), headers=UA, timeout=40)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{q} {str(e)[:40] or type(e).__name__}")
            continue
        searched += 1
        for no in DOCKET_NO.findall(r.text or ""):
            no = no.upper()
            if no[:2] in years and f"scotus-{no.lower()}" not in skip and no not in found_nos:
                found_nos.append(no)
    new_cases, not_beat = [], []
    for no in found_nos[:10]:
        sleep(DISCOVER_GAP)
        try:
            r = get(SCOTUS_JSON.format(case=no), headers=UA, timeout=40)
            doc = r.json() if r.status_code == 200 else None
        except Exception:  # noqa: BLE001
            doc = None
        if not isinstance(doc, dict):
            continue          # 못 읽은 번호는 다음 실행에 다시
        beats = party_beats(doc)
        # 12-18 첫 운영: 상고 기한 연장 신청 26A342가 이미 추적하는 상고 26-697과 이어진 사건인데 따로 더해졌다 — 이어진 사건은 기억만
        if not beats or set(related_of(doc)) & {str(n).upper() for n in known_nos}:
            not_beat.append(f"scotus-{no.lower()}")
            continue
        docketed = scotus_date(re.sub(r",", "", str(doc.get("DocketedDate") or ""))) or ""
        title = re.sub(r"\s+", " ", str(doc.get("PetitionerTitle") or "")).strip()
        new_cases.append({"id": f"scotus-{no.lower()}", "label": f"미국 대법원 {no} — {'·'.join(beats)} 당사자(자동 발견)", "beat": beats, "source": "scotus",
                          "case": no, "url": f"https://www.supremecourt.gov/search.aspx?filename=/docket/docketfiles/html/public/{no}.html",
                          "checkTerms": ["대법원", "미국"], "why": f"대법원 사건 검색으로 {now.date().isoformat()} 찾음 · 사건 등록 {docketed or '?'} · 상고인 칸 「{title[:120]}」",
                          "discovered": now.isoformat(timespec="seconds"), "docketed": docketed})
    check = {"source": "주요 사건 추적 대법원 새 사건 찾기", "status": "failed" if not searched else ("partial" if errors else "ok"),
             "searched": searched, "candidates": len(found_nos), "found": len(new_cases), **({"error": "; ".join(errors)} if errors else {})}
    return new_cases, not_beat, check


def collect(cases, token, now, previous, *, cl_call, budget, get=None, sleep=time.sleep, discover_new=False):
    """cases: load_config() 결과. previous: 지난 doc['tracked'] 또는 None. 돌려줌: (tracked 구역, 점검 줄 목록)."""
    if get is None:
        import requests
        get = requests.get
    stamp = now.isoformat(timespec="seconds")
    prev = previous or {}
    prev_cases = {c.get("id"): c for c in prev.get("cases") or [] if isinstance(c, dict)}
    discovered = [c for c in prev.get("discovered") or [] if isinstance(c, dict) and c.get("id")]
    not_beat = list(prev.get("notBeat") or [])
    disc_check = None
    if discover_new:
        found, nb, disc_check = discover({c.get("case") for c in list(cases) + discovered if c.get("source") == "scotus" and c.get("case")},
                                         prev, now, get, sleep)
        discovered += found
        not_beat = (not_beat + nb)[-500:]
    cases = list(cases) + [c for c in discovered if c["id"] not in {x["id"] for x in cases}]
    seen = {k: list(v) for k, v in (prev.get("seen") or {}).items() if isinstance(v, list)}
    recent_from = (now.date() - dt.timedelta(days=RECENT_NEW_DAYS)).isoformat()
    out_cases, checks = [], []
    linked = set()          # 추적 중인 대법원 사건과 이어진 번호 — 자동 발견 목록에서 뺀다
    for case in cases:
        last = case is cases[-1]
        old = prev_cases.get(case["id"]) or {}
        first = case["id"] not in seen
        order = list(seen.get(case["id"]) or [])
        known = set(order)
        try:
            if case["source"] == "courtlistener" and not case.get("docket"):
                # 12-20: 법원·사건 번호만 적은 사건 — 지난 실행에 찾은 id가 있으면 그것, 없으면 이번에 한 번 찾는다
                case = {**case, "docket": old.get("docket") or _resolve_docket(case, token, cl_call, budget, get, sleep)}
            rows = _scotus(case, get, sleep, linked) if case["source"] == "scotus" else _courtlistener(case, token, cl_call, budget, get, sleep)
            err = None
        except Exception as e:  # noqa: BLE001
            rows, err = [], str(e)[:80] or type(e).__name__
        checks.append({"source": f"주요 사건 추적 {case['id']}", "status": "failed" if err else "ok", "returned": len(rows), **({"error": err} if err else {})})
        entries = {x["key"]: x for x in old.get("entries") or [] if isinstance(x, dict) and x.get("key")}
        if case.get("discovered") and case["id"] not in prev_cases:
            # 자동 발견한 사건은 '찾음' 한 줄을 먼저 — 등록이 NEW_CASE_DAYS일 안이면 A(출입처가 당사자인 대법원 새 사건)
            recent_case = (case.get("docketed") or "") >= (now.date() - dt.timedelta(days=NEW_CASE_DAYS)).isoformat()
            entries["found"] = {"key": "found", "id": f"track:{case['id']}:found", "date": case.get("docketed") or now.date().isoformat(),
                                "text": f"출입처가 당사자인 대법원 사건을 새로 찾음 — {case.get('why') or ''}", "tier": "A" if recent_case else "B",
                                "why": "대법원 새 사건(자동 발견)", "firstSeen": stamp, "isNew": True, "baseline": False}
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
        for x in entries.values():     # 등급 규칙을 고치면 저장된 기록도 따라 바뀐다('찾음' 줄은 그대로)
            if x.get("key") != "found":
                x["tier"], x["why"] = tier_of(case["source"], x.get("text") or "")
        kept = sorted(entries.values(), key=lambda x: (x.get("date") or "", x.get("number") or 0), reverse=True)[:KEEP_ENTRIES]
        conf = next((x.get("conference") for x in kept if x.get("conference")), None)
        out_cases.append({**{k: case.get(k) for k in ("id", "label", "beat", "source", "url", "checkTerms", "why", "docket", "case", "discovered")},
                          **{k: case[k] for k in ("court", "docketNumber") if case.get(k)},
                          "checkedAt": stamp if not err else old.get("checkedAt"), "status": "failed" if err else "ok",
                          **({"error": err} if err else {}), **({"conference": conf} if conf else {}), "entries": kept})
        if not last:
            sleep(1.0)
    if disc_check:
        checks.append(disc_check)
    # 자동 발견한 사건이 추적 중인 다른 대법원 사건과 이어진 번호면(연장 신청 ↔ 상고) 따로 추적하지 않는다 — 기억만
    drop = {c["id"] for c in discovered if str(c.get("case") or "").upper() in linked
            and any(str(o.get("case") or "").upper() != str(c.get("case") or "").upper() for o in out_cases if o.get("source") == "scotus")}
    if drop:
        discovered = [c for c in discovered if c["id"] not in drop]
        out_cases = [c for c in out_cases if c["id"] not in drop]
        not_beat = (not_beat + sorted(drop))[-500:]
    return {"generatedAt": stamp, "cases": out_cases, "seen": seen, "discovered": discovered, "notBeat": not_beat}, checks
