"""출입처 신용평가 내역(정기보고서 '신용평가에 관한 사항' 표) — 12-05.

회사채 증권신고서(bond_ratings.py)는 회사채를 낼 때만 등급을 보여 준다. 반기·사업보고서 'I. 회사의 개요'의
'신용평가에 관한 사항' 표에는 최근 3년 평가 내역(평가일·대상·등급·평가회사·본/정기/수시평가)이 다 적혀 있다
(12-05 확인: LG화학 반기 20260814002655 '사. 신용평가에 관한 사항 평가일 | 평가대상 등 | 평가대상의신용등급 | 평가회사(신용평가등급범위) |
평가구분 | 2026.06.23 | 회사채 | AA+ | NICE신용평가 | 정기평가 | 2026.06.18 | 회사채 | AA | 한국기업평가 | 정기평가 | …',
롯데케미칼 사업보고서 20260312001296 '(7) 신용평가에 관한 사항 … 2023. 2. 16. | 회사채 | AA+/N | 한국신용평가(AAA ~ D) | 본평가 | …').
롯데케미칼(20261113001597)·LG화학(20261116000765) 3분기보고서에는 이 표가 없었다 — 반기·사업보고서만, 가장 최근 것부터 표가 있는 것을 찾는다(최대 3개).

같은 평가사·같은 대상(회사채/기업어음·전단채/해외)에서 앞 평가와 등급·전망이 다른 줄을 '변동'으로 적는다. 평가사 누리집은 읽지 않는다.
"""
from __future__ import annotations

import datetime as dt
import re
import signal
import time

LIST_API = "https://opendart.fss.or.kr/api/list.json"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; rating history)"}
DOC_BUDGET = 45          # 한 실행에 여는 반기·사업보고서 원문(접수번호가 같으면 다시 안 연다) — 첫 실행 35곳+표 없는 곳 몇 개
PARSER = 1
# 12-05 첫 수동 실행(47514239629)이 원문을 받다 25분 시간 제한에 걸려 아무것도 못 남겼다(바로 앞 push 실행은 같은 일을 3분 30초에 끝냄) —
# 원문 하나에 DOC_SECONDS, 전체에 TOTAL_SECONDS를 넘기면 그 회사는 '대기'로 두고 다음 실행에 읽는다
DOC_SECONDS = 90
TOTAL_SECONDS = 600


class _Late(Exception):
    reason = "시간 초과"


def _with_alarm(seconds, fn):
    """메인 스레드면 SIGALRM으로 seconds 뒤 _Late를 던진다(요청이 조금씩 받아 timeout=40이 안 걸리는 경우까지)."""
    try:
        old = signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(_Late()))
    except ValueError:   # 메인 스레드가 아니면 그냥
        return fn()
    signal.alarm(int(seconds))
    try:
        return fn()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
SECTION = re.compile(r"신용\s*평가에\s*관한\s*사항")
DATE = r"(20\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*[.일]?"
KIND = r"(?P<kind>본\s*평가|정기\s*평가|수시\s*평가|예비\s*평가|정기|수시|본)(?![가-힣])"
ROW = re.compile(DATE + r"\s*\|?\s*(?P<obj>[가-힣()·\s]{2,24}?)\s*\|?\s*"
                 r"(?P<grade>[A-Da-d][A-Za-z]{0,3}[0-9]?[+\-0]?(?:\s*/\s*[A-Za-z]{1,3})?(?:\s*\(\s*[가-힣A-Za-z]{2,10}\s*\))?)\s*\|?\s*"
                 r"(?P<agency>[^|]{2,40}?)\s*\|?\s*" + KIND)
AGENCY = [("한기평", r"한국기업평가|한기평"), ("한신평", r"한국신용평가|한신평"), ("NICE", r"NICE|나이스"),
          ("S&P", r"S\s*&\s*P|스탠더드|Standard"), ("무디스", r"Moody|무디스"), ("피치", r"Fitch|피치")]
OUT_LETTER = {"S": "안정적", "P": "긍정적", "N": "부정적", "D": "유동적", "STABLE": "안정적", "POSITIVE": "긍정적", "NEGATIVE": "부정적"}
ORDER = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-", "B+", "B", "B-", "CCC", "CC", "C", "D"]
MOODY = {"Aaa": "AAA", "Aa1": "AA+", "Aa2": "AA", "Aa3": "AA-", "A1": "A+", "A2": "A", "A3": "A-", "Baa1": "BBB+", "Baa2": "BBB", "Baa3": "BBB-",
         "Ba1": "BB+", "Ba2": "BB", "Ba3": "BB-"}


def agency_of(s):
    for short, pat in AGENCY:
        if re.search(pat, s or "", re.I):
            return short
    return re.sub(r"\(.*", "", s or "").strip()[:12] or "기타"


def kind_of_obj(obj):
    o = re.sub(r"\s", "", obj or "")
    if re.search(r"기업어음|전자단기|단기사채|CP", o):
        return "단기"
    if re.search(r"해외|외화|기업신용|발행자|Issuer|장기", o):
        return "기업·해외"
    return "회사채" if re.search(r"회사채|사채|채권", o) else o[:10] or "기타"


def split_grade(g):
    """'AA+/N' → ('AA+', '부정적'), 'AA0(안정적)' → ('AA', '안정적'), 'Baa1' → ('Baa1', '')."""
    g = (g or "").strip()
    out = ""
    m = re.search(r"/\s*([A-Za-z]+)\s*$", g)
    if m:
        out = OUT_LETTER.get(m.group(1).upper(), m.group(1))
        g = g[: m.start()].strip()
    m = re.search(r"\(\s*([가-힣A-Za-z]+)\s*\)\s*$", g)
    if m:
        out = OUT_LETTER.get(m.group(1).upper(), m.group(1))
        g = g[: m.start()].strip()
    if re.fullmatch(r"(AAA|AA|A|BBB|BB|B)0", g):
        g = g[:-1]
    return g, out


def parse_rows(text):
    """'신용평가에 관한 사항' 표 줄 → [{'date','obj','cat','grade','outlook','agency','kind'}] (표가 없으면 None)."""
    m = SECTION.search(text or "")
    if not m:
        return None
    sec = text[m.end(): m.end() + 15000]
    rows = []
    for r in ROW.finditer(sec):
        try:
            d = dt.date(int(r.group(1)), int(r.group(2)), int(r.group(3)))
        except ValueError:
            continue
        grade, outlook = split_grade(r.group("grade"))
        obj = re.sub(r"\s+", " ", r.group("obj")).strip()
        rows.append({"date": d.isoformat(), "obj": obj, "cat": kind_of_obj(obj), "grade": grade, "outlook": outlook,
                     "agency": agency_of(r.group("agency")), "kind": re.sub(r"\s", "", r.group("kind"))})
    return rows


def scale(g):
    g = MOODY.get(g, g)
    return ORDER.index(g) if g in ORDER else None


def changes_of(rows):
    """같은 평가사·같은 대상 묶음에서 앞 평가와 등급·전망이 다른 줄 → [{'date','agency','cat','from','to','kind','dir'}] (날짜 순)."""
    out = []
    groups = {}
    for r in sorted(rows, key=lambda x: x["date"]):
        groups.setdefault((r["agency"], r["cat"]), []).append(r)
    for (ag, cat), rs in groups.items():
        for a, b in zip(rs, rs[1:]):
            if a["grade"] == b["grade"] and (a["outlook"] == b["outlook"] or not a["outlook"] or not b["outlook"]):
                continue
            sa, sb = scale(a["grade"]), scale(b["grade"])
            d = "up" if sa is not None and sb is not None and sb < sa else "down" if sa is not None and sb is not None and sb > sa else \
                "outlook" if a["grade"] == b["grade"] else "other"
            fa = a["grade"] + (f"({a['outlook']})" if a["outlook"] else "")
            fb = b["grade"] + (f"({b['outlook']})" if b["outlook"] else "")
            out.append({"date": b["date"], "agency": ag, "cat": cat, "from": fa, "to": fb, "kind": b["kind"], "dir": d})
    return sorted(out, key=lambda x: x["date"], reverse=True)


def latest_of(rows):
    """대상별·평가사별 가장 최근 등급."""
    last = {}
    for r in sorted(rows, key=lambda x: x["date"]):
        last.setdefault(r["cat"], {})[r["agency"]] = {"grade": r["grade"], "outlook": r["outlook"], "date": r["date"], "kind": r["kind"]}
    return last


def periodic_reports(get, key, code, today, *, sleep):
    """최근 400일 정기공시(A) — 새것부터 [(rcept, report_nm)]. ('ok', list) | ('failed', 사유)."""
    try:
        body = get(LIST_API, params={"crtfc_key": key, "corp_code": code, "bgn_de": (today - dt.timedelta(days=400)).strftime("%Y%m%d"),
                                     "end_de": today.strftime("%Y%m%d"), "pblntf_ty": "A", "page_count": 100}, headers=UA, timeout=30).json()
    except Exception as e:  # noqa: BLE001
        return "failed", type(e).__name__
    sleep(0.3)
    st = str(body.get("status") or "")
    if st == "013":
        return "ok", []
    if st != "000":
        return "failed", f"DART {st}"
    rows = [(str(r.get("rcept_no")), re.sub(r"\s+", " ", str(r.get("report_nm") or "")).strip()) for r in body.get("list") or []
            if re.search(r"사업보고서|반기보고서", str(r.get("report_nm") or ""))]   # 분기보고서는 이 표를 뺀다(12-05: 롯데케미칼·LG화학 3분기 둘 다 없음)
    return "ok", sorted(rows, reverse=True)


def build_history(key, *, codes, get, documents, plain, now, previous=None, sleep=time.sleep, show_name=lambda x: x, clock=time.monotonic):
    """{'companies': {회사: {...}}, 'checks': [...]} — 회사마다 표가 있는 가장 최근 정기보고서 하나."""
    prev = {c: v for c, v in ((previous or {}).get("companies") or {}).items()}
    budget = DOC_BUDGET
    deadline = clock() + TOTAL_SECONDS
    out, failed, docfail, pending = {}, [], [], []
    for name, code in codes.items():
        show = show_name(name)
        st, reps = periodic_reports(get, key, code, now.date(), sleep=sleep)
        if st != "ok":
            failed.append(f"{show}({reps})")
            if show in prev:
                out[show] = prev[show]
            continue
        old = prev.get(show) or {}
        tried = set(old.get("noTable") or [])
        rec = None
        for rcept, nm in reps[:3]:
            if old.get("rcept") == rcept and old.get("parser") == PARSER:
                rec = old
                break
            if rcept in tried:
                continue
            if budget <= 0 or clock() > deadline:
                pending.append(show)
                rec = old or None
                break
            budget -= 1
            try:
                text = _with_alarm(DOC_SECONDS, lambda: " ".join(plain(d) for d in documents(get, key, rcept)))
            except Exception as e:  # noqa: BLE001
                docfail.append(f"{show}({getattr(e, 'reason', type(e).__name__)})")
                rec = old or None
                break
            sleep(0.5)
            rows = parse_rows(text)
            if rows is None:
                tried.add(rcept)
                continue
            if not rows:
                # 12-05 push 실행: 표 읽음 14·표 없음 14 — 표 이름은 있는데 줄 모양이 달라 못 읽은 곳을 '표 없음'과 섞지 않는다(앞부분을 남겨 원문과 대조)
                m = SECTION.search(text)
                rec = {"rcept": rcept, "report": nm, "parser": PARSER, "rows": [], "changes": [], "latest": {},
                       "unparsed": re.sub(r"\s+", " ", text[m.end(): m.end() + 400]).strip(), "note": "표는 있는데 줄을 못 읽음 — 원문 확인",
                       "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}"}
                break
            rec = {"rcept": rcept, "report": nm, "parser": PARSER, "rows": rows[:80], "changes": changes_of(rows)[:20],
                   "latest": latest_of(rows), "firstSeen": old.get("firstSeen") if old.get("rcept") == rcept else now.isoformat(timespec="seconds"),
                   "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}"}
            break
        if rec:
            out[show] = {**rec, "noTable": sorted(tried)[-6:]}
        elif tried:
            out[show] = {"noTable": sorted(tried)[-6:], "note": "최근 정기보고서 3개에 '신용평가에 관한 사항' 표 없음(등급이 없는 회사일 수 있음)"}
    checks = [{"source": "DART 정기보고서 목록(신용평가 내역)", "status": "partial" if failed else "ok", "failed": failed},
              {"source": "DART 정기보고서 원문(신용평가에 관한 사항)", "status": "partial" if docfail or pending else "ok",
               "failed": docfail, **({"pending": pending} if pending else {})}]
    return {"companies": dict(sorted(out.items())), "checks": checks}
