"""출입처 출자 영국 법인 상태(12-07) — DART '타법인 출자 현황'의 영국식 법인 이름 → Companies House 회사 상태·서류.

운영: 경쟁지 [단독] 「현대모비스, 6년 베팅한 英 '엔비직스' 법정관리…'장부가 969억→0원 위기'」를 레이더가 못 봤다(12-06 역추적).
영국 법인의 법정관리(administration)·청산(liquidation)·해산(strike-off)은 Companies House의 회사 상태와 서류(AM01 법정관리인
선임 통지·600 청산인 선임 통지·GAZ1 해산 예고 등)에 먼저 오른다. 출입처 정기보고서의 출자 법인 가운데 영국식 이름(… Ltd·Limited·
PLC·LLP)을 Companies House에서 같은 이름으로 찾고(정규화한 이름이 정확히 같은 법인 1곳만), 그 법인의 상태·최근 서류를 매일 본다.

- DART 출자 목록은 엿새마다 다시 읽는다(최근 3분기·반기·사업보고서 중 먼저 있는 것). 이름이 안 맞은 법인은 30일마다 다시 찾는다.
- 이름 일치 ≠ 같은 법인 확정(동명 법인일 수 있다) — 항목에 '이름 일치'로 적는다.
- 처음 보는 법인은 기준선: 그때 이미 있던 상태·서류는 새 항목이 아니다. 단 14일 안 서류·사건은 새 항목(AGENTS.md).
- 장부가액·지분율은 정기보고서 표 값 그대로(단위는 보고서 표 머리 — API가 단위를 주지 않는다).
- 결과는 기자 전용 저장소(overseas-registry 문서의 investees·investeeEvents)로만. 공개 로그는 건수만.
"""
from __future__ import annotations

import datetime as dt
import re
import time

DART_INV = "https://opendart.fss.or.kr/api/otrCprInvstmntSttus.json"
SITE = "https://find-and-update.company-information.service.gov.uk/company/"
REFRESH_DAYS = 6
RETRY_DAYS = 30
RECENT_DAYS = 14
KEEP_EVENT_DAYS = 120
FILINGS = 15
SEEN_MAX = 60
SEARCH_MAX = 80          # 한 번 실행에 Companies House 이름 찾기 상한(나머지는 다음 실행)
REPORT_KO = {"11011": "사업보고서", "11012": "반기보고서", "11013": "1분기보고서", "11014": "3분기보고서"}
# 기자가 쓰는 이름(DART 법인명 → 화면)
SHOW = {"현대자동차": "현대차", "한국타이어앤테크놀로지": "한국타이어", "엘에스일렉트릭": "LS일렉트릭", "S-Oil": "S-OIL", "태광": "태광산업"}
EXTRA_BEATS = ["포스코", "LS전선", "HD현대오일뱅크"]

STATUS_KO = {"active": "정상(active)", "administration": "법정관리(administration)", "liquidation": "청산(liquidation)",
             "receivership": "관리인 관리(receivership)", "voluntary-arrangement": "채무조정(CVA)", "insolvency-proceedings": "도산 절차",
             "dissolved": "해산(dissolved)", "converted-closed": "전환·폐쇄", "closed": "폐쇄", "removed": "삭제", "open": "정상(open)"}
DISTRESS_A = {"administration", "liquidation", "receivership", "voluntary-arrangement", "insolvency-proceedings"}
DISTRESS_B = {"dissolved", "converted-closed", "closed", "removed"}
# Companies House 서류 종류(type) — 법정관리·청산·해산 서류만 본다. (뜻, 등급)
FORMS = {
    "AM01": ("법정관리인(administrator) 선임 통지", "A"),
    "AM02": ("법정관리 회사 상황 보고서(statement of affairs)", "B"),
    "AM03": ("법정관리인 계획서(proposals)", "B"),
    "AM06": ("채권자 결정 결과 통지", "B"),
    "AM07": ("채권자 결정 결과 통지", "B"),
    "AM10": ("법정관리 경과 보고", "C"),
    "AM16": ("법정관리 기간 연장 통지", "C"),
    "AM19": ("법정관리 기간 연장 통지", "C"),
    "AM22": ("법정관리 → 해산 전환 통지", "B"),
    "AM23": ("법정관리 → 채권자 자진 청산 전환 통지", "B"),
    "LIQ01": ("지급 능력 선언(주주 자진 청산 시작)", "B"),
    "LIQ02": ("청산 회사 상황 보고서(채권자 자진 청산)", "A"),
    "LIQ03": ("청산 경과 보고", "C"),
    "LIQ13": ("주주 자진 청산 종결 보고", "B"),
    "LIQ14": ("채권자 자진 청산 종결 보고", "B"),
    "600": ("자진 청산인 선임 통지", "A"),
    "LRESSP": ("청산 특별결의", "A"),
    "LRESEX": ("청산 결의", "A"),
    "LRESC": ("청산 결의", "A"),
    "COCOMP": ("법원 청산 명령", "A"),
    "WU01": ("법원 청산 명령 통지", "A"),
    "WU04": ("법원 청산인 선임 통지", "A"),
    "WU07": ("법원 청산 경과 보고", "C"),
    "REC1": ("관리인(receiver) 선임 통지", "A"),
    "RM01": ("관리인(receiver·manager) 선임 통지", "A"),
    "CVA1": ("채무조정(CVA) 효력 발생 통지", "A"),
    "DS01": ("자진 해산 신청(strike-off)", "B"),
    "DS02": ("자진 해산 신청 철회", "C"),
    "GAZ1": ("해산 예고 관보 1차 공고(강제 해산)", "B"),
    "GAZ1(A)": ("해산 예고 관보 1차 공고(자진 해산)", "B"),
    "GAZ2": ("해산 관보 공고(강제 해산 완료)", "B"),
    "GAZ2(A)": ("해산 관보 공고(자진 해산 완료)", "B"),
    "DISS40": ("강제 해산 절차 중단", "C"),
    "DISS16(SOAS)": ("강제 해산 보류", "C"),
}
WATCH_CATEGORIES = {"insolvency", "liquidation"}
UK_SUFFIX = re.compile(r"\b(?:ltd|limited|plc|llp)$", re.I)
# 아시아·호주·인도식 법인 표기(… Co., Ltd.·Pty Ltd·Private Limited·Sdn Bhd)는 영국 법인이 아니다
NOT_UK = re.compile(r"\bpty\b|\bpvt\b|\bprivate\s+limited\b|\bco\s*\.?\s*,?\s*(?:ltd|limited)\b|\bsdn\b|\bbhd\b|\(pty\)", re.I)
CASE_DATE_KO = {"administration-started-on": "개시", "administration-ended-on": "종료", "wound-up-on": "청산 결의·명령",
                "voluntary-arrangement-started-on": "개시", "voluntary-arrangement-ended-on": "종료", "instrumented-on": "결의",
                "declaration-solvent-on": "지급 능력 선언", "dissolved-on": "해산", "concluded-winding-up-on": "청산 종결",
                "due-to-be-dissolved-on": "해산 예정", "case-end-on": "종결", "petitioned-on": "청산 신청", "ordered-to-wind-up-on": "청산 명령"}
CASE_TYPE_KO = {"administration": "법정관리", "creditors-voluntary-liquidation": "채권자 자진 청산", "members-voluntary-liquidation": "주주 자진 청산",
                "compulsory-liquidation": "법원 청산", "receivership": "관리인 관리", "administrative-receiver": "관리인 관리",
                "corporate-voluntary-arrangement": "채무조정(CVA)", "in-administration": "법정관리"}


def norm_space(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def norm_co(s):
    """회사 이름 비교용: 대문자·기호 없앰·LIMITED→LTD·앞의 THE 뺌."""
    s = str(s or "").upper().replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    s = re.sub(r"\bPUBLIC LIMITED COMPANY\b", "PLC", s)
    s = re.sub(r"\bLIMITED\b", "LTD", s)
    s = re.sub(r"^THE\s+", "", s.strip())
    return re.sub(r"\s+", " ", s).strip()


def uk_name(raw):
    """출자 법인 이름 칸에서 영국식 법인 이름(… Ltd·Limited·PLC·LLP)만 — 한글·괄호 메모는 뺀다. 아니면 None."""
    for part in re.split(r"[()（）\[\]]|[가-힣]+", str(raw or "")):
        p = norm_space(part).strip(" ,-·/:;").rstrip(".").strip()
        if re.search(r"[A-Za-z]{2}", p) and UK_SUFFIX.search(p) and not NOT_UK.search(p):
            return p
    return None


def show(name):
    return SHOW.get(name, name)


def dart_rows(key, corp_code, year, get, sleep=time.sleep):
    """최근 정기보고서(3분기→반기→사업보고서→지난해 3분기·반기) 중 출자 현황이 있는 첫 보고서. (보고서 이름, 접수번호, 줄)."""
    for y, code in [(year, "11014"), (year, "11012"), (year - 1, "11011"), (year - 1, "11014"), (year - 1, "11012")]:
        r = get(DART_INV, params={"crtfc_key": key, "corp_code": corp_code, "bsns_year": str(y), "reprt_code": code}, timeout=30)
        sleep(0.3)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        body = r.json()
        st = str(body.get("status") or "")
        if st == "013":
            continue
        if st != "000":
            raise RuntimeError(f"DART {st}")
        rows = body.get("list") or []
        if rows:
            return f"{y} {REPORT_KO[code]}", str(rows[0].get("rcept_no") or ""), rows
    return None, "", []


def holder_of(company, report, rcept, row):
    def v(k, n=30):
        x = norm_space(row.get(k))
        return x[:n] if x and x != "-" else None
    return {k: x for k, x in {"company": company, "report": report, "rcept": rcept, "raw": norm_space(row.get("inv_prm"))[:120],
                             "stake": v("trmend_blce_qota_rt", 12), "book": v("trmend_blce_acntbk_amount"), "since": v("frst_acqs_de", 12),
                             "purpose": v("invstmnt_purps"), "netIncome": v("recent_bsns_year_fnnr_sttus_thstrm_ntpf")}.items() if x}


def refresh(previous, corps, dart_key, *, now, get, sleep=time.sleep):
    """출자 목록 다시 읽기. 조회에 실패한 출입처의 기존 출자 줄은 그대로 둔다. (records, checks, counts)"""
    old = {x["id"]: x for x in previous or []}
    holders, ok, checks, counts = {}, set(), [], {"rows": 0, "uk": 0}
    for company, code in corps:
        try:
            report, rcept, rows = dart_rows(dart_key, code, now.year, get, sleep)
        except Exception as e:  # noqa: BLE001
            checks.append({"source": f"DART 출자 현황 {company}", "status": "failed", "error": str(e)[:60] or type(e).__name__})
            continue
        ok.add(company)
        uk = 0
        for row in rows:
            name = uk_name(row.get("inv_prm"))
            counts["rows"] += 1
            if not name:
                continue
            uk += 1
            key = norm_co(name)
            holders.setdefault(key, {"name": name, "holders": []})["holders"].append(holder_of(company, report, rcept, row))
        counts["uk"] += uk
        checks.append({"source": f"DART 출자 현황 {company}", "status": "ok", "report": report, "rows": len(rows), "uk": uk})
    out = {}
    for key, h in holders.items():
        rid = f"inv:{key.replace(' ', '-').lower()}"
        rec = dict(old.get(rid) or {"id": rid, "firstListed": now.isoformat(timespec="seconds")})
        rec["name"] = h["name"]
        # 같은 법인을 여러 출입처가 출자했으면 함께 — 이번에 못 읽은 출입처의 기존 줄은 남긴다
        rec["holders"] = h["holders"] + [x for x in rec.get("holders") or [] if x.get("company") not in ok]
        out[rid] = rec
    for rid, rec in old.items():
        if rid in out:
            continue
        kept = [x for x in rec.get("holders") or [] if x.get("company") not in ok]
        if kept:
            out[rid] = {**rec, "holders": kept}
    return list(out.values()), checks, counts


def find_uk(client, name):
    d = client.json("/search/companies", {"q": name, "items_per_page": 20})
    hits = [x for x in d.get("items") or [] if norm_co(x.get("title")) == norm_co(name)]
    live = [x for x in hits if x.get("company_status") not in ("dissolved", "converted-closed", "closed", "removed")]
    pick = hits if len(hits) == 1 else live if len(live) == 1 else []
    if pick:
        x = pick[0]
        return {"match": "exact", "number": str(x.get("company_number") or ""), "title": norm_space(x.get("title"))[:120]}
    return {"match": "ambiguous" if hits else "none", "candidates": len(hits)}


def _date(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def case_summary(client, number):
    """법정관리·청산 사건(종류·날짜·관리인 이름 둘까지)."""
    d = client.json(f"/company/{number}/insolvency")
    parts = []
    for c in (d.get("cases") or [])[-2:]:
        kind = CASE_TYPE_KO.get(c.get("type"), c.get("type") or "사건")
        dates = " · ".join(f"{CASE_DATE_KO.get(x.get('type'), x.get('type'))} {x.get('date')}" for x in c.get("dates") or [] if x.get("date"))
        who = ", ".join(norm_space(p.get("name")) for p in (c.get("practitioners") or [])[:2] if p.get("name"))
        parts.append(f"{kind}{f' {dates}' if dates else ''}{f' · 관리인 {who}' if who else ''}")
    starts = [_date(x.get("date")) for c in d.get("cases") or [] for x in c.get("dates") or []
              if str(x.get("type") or "").endswith("started-on") or x.get("type") in ("wound-up-on", "instrumented-on", "ordered-to-wind-up-on")]
    starts = [s for s in starts if s]
    return " / ".join(parts), (max(starts).isoformat() if starts else None)


def holders_text(rec):
    hs = rec.get("holders") or []
    def one(h):
        bits = [f"지분 {h['stake']}%" if h.get("stake") else None, f"장부가액 {h['book']}(보고서 표 단위)" if h.get("book") else None, h.get("report")]
        return f"{show(h['company'])}({' · '.join(b for b in bits if b)})"
    return ", ".join(one(h) for h in hs[:3]) + (f" 외 {len(hs) - 3}곳" if len(hs) > 3 else "")


def watch(client, rec, *, now, stamp):
    """한 법인의 상태·서류를 보고 새 사건 목록을 돌려준다(rec는 제자리에서 갱신)."""
    number = rec["number"]
    prof = client.json(f"/company/{number}")
    if not prof:
        raise RuntimeError("회사 정보 없음(404)")
    fh = client.json(f"/company/{number}/filing-history", {"items_per_page": FILINGS})
    filings = [x for x in fh.get("items") or [] if x.get("transaction_id")]
    first = not rec.get("watchedSince")
    seen = set(rec.get("seen") or [])
    floor = (now - dt.timedelta(days=RECENT_DAYS)).date()
    status, before = prof.get("company_status"), rec.get("status")
    title = norm_space(prof.get("company_name")) or rec.get("title") or rec.get("name")
    events = []
    for f in filings:
        form = str(f.get("type") or "")
        if form not in FORMS and str(f.get("category") or "") not in WATCH_CATEGORIES:
            continue
        if f["transaction_id"] in seen:
            continue
        d = _date(f.get("date"))
        if first and (not d or d < floor):
            continue  # 처음 보는 법인의 오래된 서류는 기준선
        what, tier = FORMS.get(form, (f"도산 관련 서류({norm_space(f.get('description')).replace('-', ' ')[:60]})", "B"))
        events.append({"kind": "서류", "form": form, "formKo": what, "tier": tier, "date": str(f.get("date") or "")[:10],
                       "txn": f["transaction_id"]})
    changed = bool(before) and status != before
    if changed and not events:
        tier = "A" if status in DISTRESS_A else "B" if status in DISTRESS_B else "C"
        events.append({"kind": "상태", "form": None, "formKo": f"회사 상태 {STATUS_KO.get(before, before)} → {STATUS_KO.get(status, status)}",
                       "tier": tier, "date": now.date().isoformat(), "txn": f"st-{status}"})
    case, started = (None, None)
    if (events or (first and status in DISTRESS_A)) and (prof.get("has_insolvency_history") or status in DISTRESS_A):
        try:
            case, started = case_summary(client, number)
        except Exception:  # noqa: BLE001 — 사건 줄은 덧붙임일 뿐
            case = None
    if first and not events and status in DISTRESS_A and started and _date(started) and _date(started) >= floor:
        # 처음 보는 법인이 14일 안에 법정관리·청산에 들어갔으면 새 항목(서류가 아직 목록에 없을 수 있다)
        events.append({"kind": "상태", "form": None, "formKo": f"회사 상태 {STATUS_KO.get(status, status)}", "tier": "A", "date": started,
                       "txn": f"st-{status}"})
    rec.update({"title": title[:120], "status": status, "statusDetail": prof.get("company_status_detail"),
                "insolvency": bool(prof.get("has_insolvency_history")), "accountsOverdue": bool((prof.get("accounts") or {}).get("overdue")),
                "checkedAt": stamp, "seen": ([f["transaction_id"] for f in filings] + [x for x in rec.get("seen") or [] if x not in {f["transaction_id"] for f in filings}])[:SEEN_MAX]})
    if case:
        rec["case"] = case[:300]
    if first:
        rec["watchedSince"] = stamp
    out = []
    for e in events:
        out.append({"id": f"chinv:{number}:{e['txn']}", "number": number, "name": rec["title"], "companies": [show(h["company"]) for h in rec.get("holders") or []],
                    "holders": holders_text(rec), "kind": e["kind"], "form": e["form"], "formKo": e["formKo"], "tier": e["tier"], "date": e["date"],
                    "status": status, "statusKo": STATUS_KO.get(status, status), "case": case, "url": f"{SITE}{number}/filing-history",
                    "firstSeen": stamp, "isNew": True})
    return out


def press_word(e):
    """보도 대조 낱말: 법정관리(administration·관리인)·청산(청산 서류·상태)·해산(해산 신청·관보·해산 상태)."""
    form, status = str(e.get("form") or ""), str(e.get("status") or "")
    if form.startswith(("DS", "GAZ", "DISS")) or form in ("AM22",) or (not form and status in DISTRESS_B):
        return "해산"
    if form.startswith(("LIQ", "WU", "LRES")) or form in ("600", "COCOMP", "AM23") or (not form and status == "liquidation"):
        return "청산"
    return "법정관리"


def event_text(e):
    """레이더 항목 글: 누가 출자한 어떤 영국 법인에 무슨 서류·상태가 나왔나."""
    return (f"{e['holders']} 출자 영국 법인 {e['name']}({e['number']}) — {e['formKo']}{f'({e['form']})' if e.get('form') else ''} {e['date']}"
            f"{' · 지금 상태 ' + e['statusKo'] if e.get('statusKo') and e.get('kind') == '서류' else ''}{' · ' + e['case'] if e.get('case') else ''}"
            " · 이름 일치로 찾은 법인(같은 법인인지 등기 원문 확인)")


def update(doc, previous, *, client, dart_key, corps, now, get=None, sleep=time.sleep):
    """registry 문서(doc)에 investees·investeeEvents·investeeChecks·investeeRefreshed를 채운다. 실패는 checks에만."""
    prev = previous or {}
    stamp = now.isoformat(timespec="seconds")
    recs = [dict(x) for x in prev.get("investees") or []]
    checks, counts = [], {}
    refreshed = prev.get("investeeRefreshed")
    due = not recs or not refreshed or (now - dt.datetime.fromisoformat(refreshed)) >= dt.timedelta(days=REFRESH_DAYS)
    if due and dart_key and get is not None:
        recs, dchecks, counts = refresh(recs, corps, dart_key, now=now, get=get, sleep=sleep)
        checks += dchecks
        if any(c["status"] == "ok" for c in dchecks):
            refreshed = stamp
    elif due and not dart_key:
        checks.append({"source": "DART 출자 현황", "status": "unset", "error": "DART_API_KEY 없음"})
    events = [dict(x, isNew=False) for x in prev.get("investeeEvents") or []]
    known = {e["id"] for e in events}
    searched = 0
    if client is not None:
        for rec in recs:
            stale = rec.get("match") in ("none", "ambiguous") and (now - dt.datetime.fromisoformat(rec.get("searchedAt") or "2000-01-01T00:00:00+09:00")) >= dt.timedelta(days=RETRY_DAYS)
            if (rec.get("match") is None or stale) and searched < SEARCH_MAX:
                searched += 1
                try:
                    rec.update(find_uk(client, rec["name"]), searchedAt=stamp)
                except Exception as e:  # noqa: BLE001
                    checks.append({"source": "Companies House 이름 찾기", "status": "failed", "error": str(e)[:60] or type(e).__name__})
        watched = [r for r in recs if r.get("match") == "exact" and r.get("number")]
        bad = 0
        for rec in watched:
            try:
                for e in watch(client, rec, now=now, stamp=stamp):
                    if e["id"] not in known:
                        events.append(e)
                        known.add(e["id"])
            except Exception as e:  # noqa: BLE001
                bad += 1
                rec["error"] = str(e)[:60] or type(e).__name__
        checks.append({"source": "Companies House 출자 법인 상태", "status": "failed" if watched and bad == len(watched) else "ok",
                       "watched": len(watched), "failed": bad, "searched": searched})
    cutoff = (now - dt.timedelta(days=KEEP_EVENT_DAYS)).isoformat()
    events = sorted([e for e in events if str(e.get("firstSeen") or "") >= cutoff], key=lambda e: (str(e.get("date") or ""), e["id"]), reverse=True)
    for e in events:
        e["text"] = event_text(e)
        e["word"] = press_word(e)
    doc.update({"investees": recs, "investeeEvents": events, "investeeChecks": checks, "investeeRefreshed": refreshed,
                "investeeCounts": {"listed": len(recs), "matched": sum(1 for r in recs if r.get("match") == "exact"),
                                   "none": sum(1 for r in recs if r.get("match") == "none"), "ambiguous": sum(1 for r in recs if r.get("match") == "ambiguous"),
                                   "pending": sum(1 for r in recs if r.get("match") is None), **counts}})
    return doc
