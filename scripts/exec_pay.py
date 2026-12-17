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
2026년 반기부터 보수 API가 비어(서식 개정 뒤로 보임) 보고서 원문 '개인별 보수지급금액' 표의 당기 줄을 읽는다 — PAY_HEAD·doc_people 주석.
결과: digests/exec_pay_latest.json(공개). 워커 earnings_compare 도구 아래 '임원 보수' 구역.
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
LIST_API = "https://opendart.fss.or.kr/api/list.json"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; exec pay)"}
# 12-04 운영: 2026년 반기는 출입처 35곳 모두 indvdlByPay·hmvAuditIndvdlBySttus가 '자료 없음'인데 2025년 반기는 35곳 다 나왔다.
# 2026년 반기보고서 원문 표는 서식이 바뀌었다(LG화학 20260814002655: '1. 개인별 보수지급금액 (단위 : 백만원, 주) 이름 | 사업연도 | 직위 |
# 보수총액 | 보수총액 중 주식기준보상 지급액 | …' — 한 사람마다 당기·전기·전전기 줄). API가 새 서식을 아직 안 담는 것으로 보인다(가설) —
# API가 비면 보고서 원문 표의 '당기' 줄을 읽는다. '전기'·'전전기'는 연간이라 반기와 비교하지 않는다(전년 같은 보고서는 API로)
# 12-04 둘째 실행: 현대위아(20260814002618)는 '라. 보수지급금액 5억원 이상 보수현황 | 당반기 중 개인별 보수로 5억원 이상을 지급받은 이사는 없습니다.'
# — 표 이름이 달랐고 '없다'를 원문이 직접 적었다. 이런 회사를 '표 못 읽음'으로 두지 않고 '5억 이상 없음(원문 명시)'으로 적는다
PAY_HEAD = re.compile(r"개인별\s*보수\s*지급\s*금액|보수\s*지급\s*금액\s*5\s*억\s*원?\s*이상")
# 12-04 넷째 실행: HD현대일렉트릭 '5억원 이상 보수를 지급받은 인원은 없습니다', KG스틸 '5억원 이상에 해당하는 이사. 감사가 없습니다'·'해당하는 개인이 없습니다'
PAY_NONE = re.compile(r"5\s*억\s*원?\s*이상[^|]{0,40}?(?:이사|임원|감사|인원|임직원|개인|대상자)[^|]{0,15}?(?:없습니다|없음)"
                      r"|5\s*억\s*원?\s*이상\s*(?:보수\s*)?현황\s*\|?\s*(?:-\s*)?(?:해당\s*사항\s*(?:이\s*)?없|없음)")
PAY_END = re.compile(r"산정\s*기준\s*및\s*방법")
UNIT = re.compile(r"단위\s*:\s*(백만원|천원|원)")
MULT = {"백만원": 1_000_000, "천원": 1_000, "원": 1}
DOC_ROW = re.compile(r"(?:(?<=\s)(?P<pre>[가-힣])\s)?(?<![가-힣])(?P<name>[가-힣]{1,4})\s*\|?\s+당기\s*\|?\s+"
                     r"(?P<pos>[^\d\s|][^\s|]*(?:\s[^\d\s|-][^\s|]*){0,2}?)\s*\|?\s+(?P<amt>[\d,]+)(?=[\s|]|$)")


def target(now):
    """보수 공개 보고서(반기·사업보고서) 가운데 지금 나와 있을 것: 4/1~8/14 → 전년 사업보고서, 8/15~ → 올해 반기, ~3/31 → 전년 반기."""
    if (now.month, now.day) >= (8, 15):
        return now.year, "11012"
    if now.month >= 4:
        return now.year - 1, "11011"
    return now.year - 1, "11012"


def people(rows):
    """두 표(상위 5인·이사감사 5억 이상)를 이름으로 합친다. 같은 사람이 두 표에 직위를 달리 적어도 한 번만
    (12-04 운영: 현대차 2025 반기 정의선이 '회장'(상위 5인)·'대표이사'(이사·감사)로 두 번 나왔다) — 직위는 둘 다 적는다."""
    out = {}
    for src, rs in rows:
        for r in rs:
            # 12-12 운영: 현대차 2025 반기 표의 '무뇨스 바르셀로\n호세 안토니오'처럼 칸 안 줄바꿈이 이름에 남아
            # '전년 명단에서 빠짐' 줄이 두 줄로 끊겼다 — 이름·직위 안 공백은 한 칸으로
            nm = re.sub(r"\s+", " ", str(r.get("nm") or "")).strip()
            if not nm or nm in ("-", "합계"):
                continue
            amt = r["amount"] if "amount" in r else ec.amount(r.get("mendng_totamt"))
            pos = re.sub(r"\s+", " ", str(r.get("ofcps") or "")).strip()
            cur = out.get(nm)
            if cur is None:
                out[nm] = {"name": nm, "position": pos, "amount": amt, "table": src}
                continue
            if pos and pos not in cur["position"].split("·"):
                cur["position"] = "·".join(x for x in (cur["position"], pos) if x)
            if (amt or 0) > (cur["amount"] or 0):
                cur["amount"], cur["table"] = amt, src
    return sorted(out.values(), key=lambda x: -(x["amount"] or 0))


def doc_people(text):
    """보고서 원문 '개인별 보수지급금액' 표(2026년 서식)의 '당기' 줄 → [{'nm','ofcps','amount'(원)}]. 표마다(이사·감사 / 상위 5명) 읽어 합친다."""
    out = []
    for h in PAY_HEAD.finditer(text or ""):
        end = PAY_END.search(text, h.end())
        sec = text[h.end(): end.start() if end else h.end() + 20000]
        u = UNIT.search(sec[:200])
        mult = MULT[u.group(1)] if u else MULT["백만원"]
        for m in DOC_ROW.finditer(sec):
            name = f"{m.group('pre')} {m.group('name')}" if m.group("pre") else m.group("name")
            if name in ("합계", "이름"):
                continue
            out.append({"nm": name, "ofcps": m.group("pos"), "amount": int(m.group("amt").replace(",", "")) * mult})
    return out


def doc_empty_table(text):
    """'개인별 보수지급금액' 표는 있는데 당기 줄에 이름 없이 '-'만 있는가(12-04 다섯째 실행: 동국제강 20260814001702 —
    '없다'는 문장 없이 '당기 | - | - | …'만). 원문이 '없다'고 적은 것과 구분해 '빈 표'로 적는다."""
    for h in PAY_HEAD.finditer(text or ""):
        end = PAY_END.search(text, h.end())
        sec = text[h.end(): end.start() if end else h.end() + 20000]
        if re.search(r"당기\s*\|?\s*-\s*\|?\s*-", sec) and not DOC_ROW.search(sec):
            return True
    return False


def doc_none(text):
    """보고서가 '5억원 이상 받은 이사(임원)는 없다'고 직접 적었는가."""
    return bool(PAY_NONE.search(text or ""))


def report_rcept(get, code, year, report, *, sleep):
    """그 보고서(반기 YYYY.06·사업보고서 YYYY.12)의 접수번호 — 정정본이 있으면 가장 늦은 것. 못 찾으면 None."""
    tag = f"({year}.06)" if report == "11012" else f"({year}.12)"
    word = "반기보고서" if report == "11012" else "사업보고서"
    start, end = (f"{year}0701", f"{year}1231") if report == "11012" else (f"{year + 1}0101", f"{year + 1}0630")
    try:
        body = get(LIST_API, params={"corp_code": code, "bgn_de": start, "end_de": end, "pblntf_ty": "A", "page_count": 100},
                   headers=UA, timeout=30).json()
    except Exception:  # noqa: BLE001
        return None
    sleep(0.15)
    hits = [r for r in body.get("list") or [] if word in str(r.get("report_nm")) and tag in str(r.get("report_nm"))]
    return max((str(r.get("rcept_no")) for r in hits), default=None)


def unregistered(body):
    rs = [r for r in (body or {}).get("list") or [] if isinstance(r, dict)]
    r = next((x for x in rs if "미등기" in str(x.get("se") or "")), rs[0] if rs else None)
    if not r:
        return None
    return {"count": ec.amount(r.get("nmpr")), "total": ec.amount(r.get("fyer_salary_totamt")), "avg": ec.amount(r.get("jan_salary_am"))}


def year_record(code, year, report, *, get, sleep, doc_reader=None):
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
    if not tables and doc_reader is not None:
        # API가 비었을 때만 원문 표(2026년 서식) — 접수번호가 앞 결과와 같으면 다시 읽지 않는다
        rcept = report_rcept(get, code, year, report, sleep=sleep)
        if rcept:
            rec["rcept"] = rcept
            try:
                got = doc_reader(rcept)
            except Exception as e:  # noqa: BLE001
                errs.append(f"원문 표 {getattr(e, 'reason', type(e).__name__)}")
                got = None
            if got == "none":
                tables.append(("원문 표(당기)", []))
                rec["noneStated"] = True
            elif got == "empty":
                tables.append(("원문 표(당기)", []))
                rec["emptyTable"] = True
            elif got:
                tables.append(("원문 표(당기)", got))
            elif got is not None:
                errs.append("원문 표 '개인별 보수지급금액' 당기 줄 못 읽음")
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


def company(name, team, code, year, report, *, get, sleep, doc_reader=None):
    cur = year_record(code, year, report, get=get, sleep=sleep, doc_reader=doc_reader)
    pri = year_record(code, year - 1, report, get=get, sleep=sleep)
    status = "filed" if cur.get("tablesRead") or cur.get("employees") else ("failed" if cur.get("errors") else "not_filed")
    rec = {"company": name, "team": team, "corpCode": code, "status": status, "current": cur, "prior": pri, "diff": compare(cur, pri)}
    if cur.get("rcept"):
        rec["url"] = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={cur['rcept']}"
    return rec


def build(key, *, year, report, now=None, get=None, sleep=time.sleep, codes=None, previous=None, doc_reader=None, documents=None):
    now = now or dt.datetime.now(KST)
    if get is None:
        import requests
        base = requests.get
    else:
        base = get

    def keyed(url, params, **kw):
        return base(url, params={"crtfc_key": key, **params}, **kw)
    cache = {}
    if previous and (previous.get("period") or {}).get("year") == year and (previous.get("period") or {}).get("report") == report:
        for c in previous.get("companies") or []:
            cur = c.get("current") or {}
            if cur.get("rcept") and "원문 표(당기)" in (cur.get("tablesRead") or []):
                cache[cur["rcept"]] = "none" if cur.get("noneStated") else "empty" if cur.get("emptyTable") else [
                    {"nm": p["name"], "ofcps": p["position"], "amount": p["amount"]} for p in cur.get("people") or []]
    if doc_reader is None:
        from dart_counterparty_watch import plain  # noqa: E402
        if documents is None:
            from dart_counterparty_watch import documents  # noqa: E402

        def doc_reader(rcept):
            if rcept in cache:
                return cache[rcept]
            text = " ".join(plain(d) for d in documents(base, key, rcept))
            sleep(0.5)
            rows = doc_people(text)
            return rows if rows else ("none" if doc_none(text) else "empty" if doc_empty_table(text) else [])
    rows = []
    for team, name, code in codes:
        rows.append(company(name, team, code, year, report, get=keyed, sleep=sleep, doc_reader=doc_reader))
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
                      "미제출·조회 실패는 0이 아니다.",
                      "OpenDART 보수 API가 비면(2026년 반기 — 서식 개정 뒤) 보고서 원문 '개인별 보수지급금액' 표의 당기 줄을 읽는다(백만원 단위 → 원)."]}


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
    previous = None
    try:
        previous = json.loads(Path(a.out).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = None
    doc = build(key, year=year, report=report, codes=codes, previous=previous)
    doc["unresolvedCompanies"] = unresolved
    c = doc["counts"]
    src = sum(1 for x in doc["companies"] if "원문 표(당기)" in (x["current"].get("tablesRead") or [])
              and not x["current"].get("noneStated") and not x["current"].get("emptyTable"))
    none = sum(1 for x in doc["companies"] if x["current"].get("noneStated"))
    empty = sum(1 for x in doc["companies"] if x["current"].get("emptyTable"))
    api = sum(1 for x in doc["companies"] if x["current"].get("tablesRead") and "원문 표(당기)" not in x["current"]["tablesRead"])
    print(f"::notice title=exec-pay::{doc['period']['label']} · 제출 {c['filed']} · 미제출 {c['not_filed']} · 실패 {c['failed']} · 후보 {len(doc['leads'])}"
          f" · 보수 표 API {api}곳 · 원문 표 {src}곳 · 원문에 '5억 이상 없음' {none}곳 · 빈 표 {empty}곳 · 표 못 읽음 {len(doc['companies']) - api - src - none - empty}곳")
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
