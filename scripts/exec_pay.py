"""임원 보수 5억 이상·미등기임원 평균·직원 평균 급여 — 사업·반기보고서 같은 보고서끼리 전년 비교(12-04 기자 '전부 다 바로 시작해').

왜: 출입처 체크리스트의 반기 항목('임원 보수 5억 원 이상 공개, 미등기 임원 현황, 직원 수와 평균 연봉')과 3월 사업보고서 시즌
'등기임원 보수 공개'. 공시 시즌 비교표(earnings_compare)는 직원 수·평균 급여만 있었다.

원천(OpenDART 정기보고서 주요정보 — 공개 자료)
- indvdlByPay: 개인별 보수지급 금액(5억 이상 상위 5인) — nm(이름)·ofcps(직위)·mendng_totamt(보수 총액)
- hmvAuditIndvdlBySttus: 이사·감사의 개인별 보수현황(5억 이상) — 같은 칸
- unrstExctvMendngSttus: 미등기임원 보수현황 — nmpr(인원)·fyer_salary_totamt(연간급여 총액)·jan_salary_am(1인 평균)
- empSttus: 직원 현황 — 1인 평균 급여 = 연간급여 총액 합 ÷ 직원 수(earnings_compare.headcount와 같은 셈)
엔드포인트·칸 이름은 OpenDART 개발 안내를 옮긴 공개 구현(OpenDartReader dart_report.py·mcp-opendart swagger)으로 확인했다(12-04).

비교: 같은 보고서 종류의 전년(반기는 전년 반기, 사업보고서는 전년 사업보고서) — 새로 5억 넘은 사람·빠진 사람·보수 크게 바뀐 사람,
미등기임원 평균 ÷ 직원 평균(배수). 반기 보수는 1~6월 누적이라 사업보고서(연간)와 섞지 않는다.
원칙: 공시 수치 그대로. 퇴직금·성과급이 한 해에 몰리면 크게 뛴다 — 원인은 보고서 '산정기준'과 회사 확인. 미제출·실패는 0이 아니다.
결과: digests/exec_pay_latest.json(공개). 워커 earnings_compare 도구 아래 '임원 보수' 구역.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import earnings_compare as ec  # noqa: E402  (call, amount, headcount, gw)

KST = dt.timezone(dt.timedelta(hours=9))
OUT = ROOT / "digests" / "exec_pay_latest.json"
SCHEMA = "exec_pay/v1"
BIG_CHANGE = 0.3          # 보수 30% 넘게 바뀜
BIG_CHANGE_MIN = 100_000_000   # 그리고 1억원 넘게
REPORTS = {"11012": "반기", "11011": "사업보고서"}


def target(now):
    """보수 공개 보고서(반기·사업보고서) 가운데 지금 나와 있을 것: 4/1~8/14 → 전년 사업보고서, 8/15~ → 올해 반기, ~3/31 → 전년 반기."""
    if (now.month, now.day) >= (8, 15):
        return now.year, "11012"
    if now.month >= 4:
        return now.year - 1, "11011"
    return now.year - 1, "11012"


def people(rows):
    """두 표(상위 5인·이사감사 5억 이상)를 이름+직위로 합친다. 같은 사람이 두 표에 있으면 한 번만."""
    out = {}
    for src, rs in rows:
        for r in rs:
            nm = str(r.get("nm") or "").strip()
            if not nm or nm in ("-", "합계"):
                continue
            amt = ec.amount(r.get("mendng_totamt"))
            key = (nm, str(r.get("ofcps") or "").strip())
            cur = out.get(key)
            if cur is None or (amt or 0) > (cur["amount"] or 0):
                out[key] = {"name": nm, "position": key[1], "amount": amt, "table": src}
    return sorted(out.values(), key=lambda x: -(x["amount"] or 0))


def unregistered(body):
    rs = [r for r in (body or {}).get("list") or [] if isinstance(r, dict)]
    r = next((x for x in rs if "미등기" in str(x.get("se") or "")), rs[0] if rs else None)
    if not r:
        return None
    return {"count": ec.amount(r.get("nmpr")), "total": ec.amount(r.get("fyer_salary_totamt")), "avg": ec.amount(r.get("jan_salary_am"))}


def year_record(code, year, report, *, get, sleep):
    rec, errs = {"year": year}, []
    tables = []
    for ep, label in (("indvdlByPay.json", "상위 5인"), ("hmvAuditIndvdlBySttus.json", "이사·감사 5억 이상")):
        sleep(0.15)
        try:
            st, b = ec.call(ep, {"corp_code": code, "bsns_year": str(year), "reprt_code": report}, get=get, sleep=sleep)
        except (ec.TransientError, RuntimeError) as e:
            errs.append(f"{label} {str(e)[:60]}")
            continue
        if st == "ok":
            tables.append((label, b.get("list") or []))
            rec.setdefault("rcept", next((str(r.get("rcept_no")) for r in b.get("list") or [] if r.get("rcept_no")), None))
    rec["people"] = people(tables)
    rec["tablesRead"] = [t for t, _ in tables]
    sleep(0.15)
    try:
        st, b = ec.call("unrstExctvMendngSttus.json", {"corp_code": code, "bsns_year": str(year), "reprt_code": report}, get=get, sleep=sleep)
        rec["unregistered"] = unregistered(b) if st == "ok" else None
    except (ec.TransientError, RuntimeError) as e:
        errs.append(f"미등기임원 {str(e)[:60]}")
    sleep(0.15)
    try:
        st, b = ec.call("empSttus.json", {"corp_code": code, "bsns_year": str(year), "reprt_code": report}, get=get, sleep=sleep)
        if st == "ok":
            n, _, how = ec.headcount(b, explain=True)
            pay = (how or {}).get("salaryTotal")
            rec["employees"] = {"count": n, "avg": round(pay / n) if pay and n else None}
    except (ec.TransientError, RuntimeError) as e:
        errs.append(f"직원 현황 {str(e)[:60]}")
    if errs:
        rec["errors"] = errs
    return rec


def compare(cur, pri):
    """새로 5억 넘은 사람·빠진 사람·크게 바뀐 사람, 미등기임원/직원 배수."""
    out = {}
    if not cur.get("tablesRead"):
        return out
    pk = {(p["name"], p["position"]): p for p in (pri or {}).get("people", [])}
    names_pri = {p["name"]: p for p in (pri or {}).get("people", [])}
    if pri and pri.get("tablesRead"):
        out["new"] = [p for p in cur["people"] if p["name"] not in names_pri]
        cur_names = {p["name"] for p in cur["people"]}
        out["gone"] = [p for p in pri["people"] if p["name"] not in cur_names]
        big = []
        for p in cur["people"]:
            q = pk.get((p["name"], p["position"])) or names_pri.get(p["name"])
            if q and p["amount"] and q["amount"]:
                d = p["amount"] - q["amount"]
                if abs(d) >= BIG_CHANGE_MIN and abs(d) / q["amount"] >= BIG_CHANGE:
                    big.append({**p, "prior": q["amount"], "pct": round(d / q["amount"] * 100, 1)})
        out["bigChange"] = big
    u, e = cur.get("unregistered") or {}, cur.get("employees") or {}
    if u.get("avg") and e.get("avg"):
        out["gap"] = round(u["avg"] / e["avg"], 1)
        pu, pe = (pri or {}).get("unregistered") or {}, (pri or {}).get("employees") or {}
        if pu.get("avg") and pe.get("avg"):
            out["gapPrior"] = round(pu["avg"] / pe["avg"], 1)
    return out


def company(name, team, code, year, report, *, get, sleep):
    cur = year_record(code, year, report, get=get, sleep=sleep)
    pri = year_record(code, year - 1, report, get=get, sleep=sleep)
    status = "filed" if cur.get("tablesRead") or cur.get("employees") else ("failed" if cur.get("errors") else "not_filed")
    rec = {"company": name, "team": team, "corpCode": code, "status": status, "current": cur, "prior": pri, "diff": compare(cur, pri)}
    if cur.get("rcept"):
        rec["url"] = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={cur['rcept']}"
    return rec


def build(key, *, year, report, now=None, get=None, sleep=time.sleep, codes=None):
    now = now or dt.datetime.now(KST)
    if get is None:
        import requests
        base = requests.get
    else:
        base = get

    def keyed(url, params, **kw):
        return base(url, params={"crtfc_key": key, **params}, **kw)
    rows = []
    for team, name, code in codes:
        rows.append(company(name, team, code, year, report, get=keyed, sleep=sleep))
    counts = {s: sum(1 for c in rows if c["status"] == s) for s in ("filed", "not_filed", "failed")}
    leads = []
    for c in rows:
        d = c["diff"]
        for p in d.get("new", []):
            leads.append({"company": c["company"], "kind": "새로 5억 넘음", "name": p["name"], "position": p["position"], "amount": p["amount"]})
        for p in d.get("bigChange", []):
            leads.append({"company": c["company"], "kind": "보수 크게 바뀜", "name": p["name"], "position": p["position"], "amount": p["amount"],
                          "prior": p["prior"], "pct": p["pct"]})
    return {"schema": SCHEMA, "generatedAt": now.isoformat(timespec="seconds"),
            "period": {"year": year, "report": report, "label": f"{year}년 {REPORTS[report]}", "compareTo": f"{year - 1}년 {REPORTS[report]}"},
            "status": "partial" if counts["failed"] else "complete", "counts": counts, "companies": rows, "leads": leads,
            "rules": ["같은 보고서 종류의 전년과만 비교(반기는 1~6월 누적 — 사업보고서와 섞지 않는다).",
                      "보수 총액은 공시 값 그대로 — 퇴직금·성과급이 한 해에 몰리면 크게 뛴다(산정기준은 보고서 원문).",
                      "5억 미만은 공시 의무가 없어 '빠짐'이 보수 감소인지 퇴임인지는 원문·회사 확인.",
                      "미제출·조회 실패는 0이 아니다."]}


def main():
    ap = argparse.ArgumentParser(description="임원 보수 5억 이상·미등기임원·직원 평균 급여 비교")
    ap.add_argument("--year", type=int)
    ap.add_argument("--report", choices=sorted(REPORTS))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--annotate-only", action="store_true")
    a = ap.parse_args()
    key = os.environ.get("DART_API_KEY", "").strip()
    if not key:
        print("DART_API_KEY 없음 — 이전 결과 유지")
        return 0
    year, report = target(dt.datetime.now(KST))
    year, report = a.year or year, a.report or report
    registry = json.loads((ROOT / "dart_corp_codes.json").read_text(encoding="utf-8"))
    try:
        import dart_watch
        table = dart_watch.load_corp_codes(key)
    except SystemExit:
        table = None
    codes, unresolved = [], []
    for team, names in list(ec.gw.BEATS) + ec.EXTRA:
        got, missing = ec.gw.resolve_codes(names, registry, table)
        got.pop("_spellings", None)
        unresolved += missing
        codes += [(team, n, got[n]) for n in names if n in got]
    doc = build(key, year=year, report=report, codes=codes)
    doc["unresolvedCompanies"] = unresolved
    c = doc["counts"]
    print(f"::notice title=exec-pay::{doc['period']['label']} · 제출 {c['filed']} · 미제출 {c['not_filed']} · 실패 {c['failed']} · 후보 {len(doc['leads'])}")
    if a.annotate_only:
        return 0
    if c["failed"] * 2 > max(1, len(codes)):
        print("조회 실패 절반 넘음 — 이전 결과 유지(0 아님)")
        return 0
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
