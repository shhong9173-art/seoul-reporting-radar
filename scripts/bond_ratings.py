"""출입처 신용등급 — DART 회사채 증권신고서(채무증권)에 적힌 신용평가 등급을 발행마다 모아 앞 발행과 비교(12-04 기자 '전부 다 바로 시작해').

왜: 출입처 체크리스트 '분기별 신용등급 조정(한기평·한신평·나이스신평)'. 평가사 누리집을 직접 읽으려 했지만 한국신용평가 robots.txt가
자동 수집을 막고(12-04 확인), NICE신용평가는 robots.txt를 못 읽었고, 한국기업평가는 robots.txt 주소가 오류 화면으로 넘어간다 —
평가사 누리집은 읽지 않는다. 대신 회사가 회사채를 낼 때 DART에 내는 증권신고서(채무증권)의 '신용평가' 칸(평가회사·등급)을 읽는다.

한계: 회사채를 내지 않는 사이의 등급 조정(정기평가·수시평가)은 여기 안 잡힌다 — 평가사 발표·보도로 따로 확인. 등급은 신고서에
적힌 그대로(평가일 기준)이고, 앞 신고서와 다르면 '바뀜'으로만 적는다(왜 바뀌었는지는 평가사 보고서·회사 확인).

원천: OpenDART list.json(출입처별 발행공시 C, 최근 LOOKBACK_DAYS일) → 증권신고서(채무증권)·일괄신고추가서류(채무증권) 원본(정정 빼고)
원문(document.xml)의 제1부 '평가의 결과' 표. 은행 지급보증 사채(롯데케미칼 63·64회 AAA 등)는 회사 자체 등급이 아니라 비교하지 않는다.
결과: digests/bond_ratings_latest.json(공개 — 공시에 적힌 등급만). 워커 kr_signals section=ratings, radar_today에는 등급이 바뀐 새 신고서만.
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
sys.path.insert(0, str(ROOT / "scripts"))

import beat_calendar as bc  # noqa: E402  (BEAT 목록·고유번호·이름·목록 조회)

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "bond_ratings/v1"
OUT = ROOT / "digests" / "bond_ratings_latest.json"
LOOKBACK_DAYS = 400
DOC_BUDGET = 20
# 읽기 규칙이 바뀌면 올린다 — 앞 결과의 parser가 다르면 원문을 다시 읽는다(12-04 v2: 보증기관 칸·'회사명 | 평정등급' 표 머리·영문 전망, v3: 원문 전체 보증 문구, v4: 강한 문구를 보증기관 칸보다 먼저·판정 근거 기록)
PARSER = 4
HEAD = 60000          # '평가의 결과' 칸을 못 찾을 때만 앞부분을 본다
# 12-04 확인(dart_find_text): 제1부 '다. 평가의 결과' 표가 '평 정 사 | 평정등급 | 등급의 정의 | 등급전망(Rating Outlook) | NICE신용평가㈜ | AAA | …'
# (롯데케미칼 20260722000570·20260420000489), '평정사 | 평정등급 | 등급의 정의 | Outlook | 한국신용평가(주) | AA0 | …'(현대제철 20260112000464) 꼴이다.
# '평가의 결과'라는 말은 재무제표 주석(필라2 법인세 '수행한 평가의 결과')에도 나와서, 뒤 400자 안에 평정사·평가회사 칸이 붙은 곳만 쓴다
RESULT = re.compile(r"평가의\s*결과")
# 12-04 첫 운영: 고려아연 제14회(20260929000558)는 표 머리가 '회사명 | 평정등급 | 등급의 정의 | 전망(Outlook)'이라 평정사 칸 이름이 없었다 — 평정등급도 표 머리로 본다
TABLE = re.compile(r"평\s*정\s*사|평가\s*회사|신용평가\s*기관|평\s*정\s*등\s*급")
REGION = 2500
# 롯데케미칼 63·64회는 은행 지급보증 사채라 AAA — 신고서가 '동사의 자체적인 신용등급으로 보기는 어려우니'라고 적는다.
# 이런 등급을 회사 등급으로 읽어 'AA- → AAA 상향'으로 내면 오보다 — 보증 사채는 비교에서 뺀다
GUARANTEE = re.compile(r"지급보증을\s*제공|(?<!무)보증\s*사채|자체적인\s*신용등급으로\s*보기는?\s*어려")
# 12-04 첫 운영: 금호타이어 제16-1·16-2회(20260413002809)를 보증 사채로 잘못 걸렀다 — 요약정보 '보증을 받은 경우 | 보증기관 | -'(보증 없음)가
# 신고서가 직접 적은 칸이다. 이 칸이 있으면 이것으로 정하고(값이 '-'면 무보증), 없을 때만 평정 사유 글로 본다
GUARANTOR = re.compile(r"보증을\s*받은\s*경우\s*\|?\s*보증\s*기관\s*\|?\s*([^\s|]+)")
# 12-04 셋째 실행: 롯데케미칼 64회 원문에는 '보증기관' 칸이 없고(dart_find_text 23개 장 전부), 평정등급을 표 머리로 넓힌 뒤 앞쪽 '평가의 결과'를
# 집으면서 평정 사유 2000자 안에서 보증 문구를 놓쳤다 — 이 사채 자체의 보증을 말하는 문구는 원문 전체에서 찾는다
GUARANTEE_DOC = re.compile(r"사채\s*보증\s*약정에\s*근거하여\s*발행|원리금\s*상환에\s*대한\s*지급보증을\s*제공함에\s*따라|자체적인\s*신용등급으로\s*보기는?\s*어려")
SERIES = re.compile(r"제\s*(\d+(?:-\d+)?)\s*회")
BOND_SERIES = re.compile(r"제\s*(\d+(?:-\d+)?)\s*회(?:\s*및\s*제\s*[\d-]+\s*회)?\s*(?:무보증|보증)?\s*(?:공모|사모)?\s*(?:회사채|사채)")
PAUSE = 0.5
BOND = re.compile(r"증권신고서\s*\(\s*채무증권\s*\)|일괄신고추가서류\s*\(\s*채무증권\s*\)")
# 같은 발행의 정정·발행조건확정 신고서는 등급이 같다 — 원본만 읽는다(정정은 원문이 수 MB라 예산만 쓴다)
AMEND = re.compile(r"^\s*\[(?:기재정정|발행조건확정|첨부정정|첨부추가|정정제출요구)")
AGENCIES = [("한기평", r"한국기업평가|한기평"), ("한신평", r"한국신용평가|한신평"), ("NICE", r"NICE\s*신용평가|나이스\s*신용평가|NICE신평")]
GRADE = r"(AAA|AA[+0-]?|A[+0-]?|BBB[+0-]?|BB[+0-]?|B[+0-]?|CCC|CC|C|D)(?![0-9A-Za-z+])"
ORDER = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-", "B+", "B", "B-", "CCC", "CC", "C", "D"]
OUTLOOK = re.compile(r"(안정적|긍정적|부정적|유동적|Stable|Positive|Negative|Developing)", re.I)
OUTLOOK_KO = {"stable": "안정적", "positive": "긍정적", "negative": "부정적", "developing": "유동적"}


def locate(text):
    """'평가의 결과' 표가 시작하는 자리 — 평정사·평가회사 칸이 뒤 400자 안에 붙은 첫 곳. 없으면 None."""
    for m in RESULT.finditer(text or ""):
        if TABLE.search(text[m.end(): m.end() + 400]):
            return m.start()
    m = re.search(r"평\s*정\s*사\s*\|?\s*평\s*정\s*등\s*급", text or "")
    return m.start() if m else None


def ratings_in(text):
    """{평가사: {'grade': 'AA-', 'outlook': '안정적'|''}} — '평가의 결과' 표에서 평가사 이름 뒤 40자 안의 첫 등급.
    표를 못 찾으면 앞부분(HEAD)에서 찾는다. AA0처럼 0을 붙인 표기는 AA로."""
    text = text or ""
    a = locate(text)
    head = text[a: a + REGION] if a is not None else text[:HEAD]
    out = {}
    for short, pat in AGENCIES:
        for m in re.finditer(rf"(?:{pat})\s*(?:\(주\)|㈜|주식회사)?", head):
            tail = head[m.end(): m.end() + 40]
            g = re.search(GRADE, tail)
            if not g or re.search(r"[가-힣]{3,}", tail[:g.start()]):
                continue
            grade = g.group(1).replace("0", "")
            # 전망(Outlook)은 '등급의 정의' 글 뒤 칸이라 200자 안에서, 다음 평가사 이름 앞까지만 본다
            rest = head[m.end() + g.end(): m.end() + g.end() + 200]
            nxt = re.search("|".join(p for _, p in AGENCIES), rest)
            o = OUTLOOK.search(rest[: nxt.start()] if nxt else rest)
            out[short] = {"grade": grade, "outlook": OUTLOOK_KO.get(o.group(1).lower(), o.group(1)) if o else ""}
            break
    return out


def bond_meta(text):
    """{'guaranteed': 은행 등 지급보증 사채인가, 'series': '64'|'', 'basis': 판정 근거} —
    1) 이 사채의 보증을 말하는 강한 문구(원문 전체) → 보증, 2) 요약정보 '보증기관' 칸 값이 있으면 그것('-'이면 무보증),
    3) 칸이 없으면 표 앞 2000자(평정 사유)의 약한 문구. 회차는 표 첫 200자, 없으면 표 앞 1500자의 '제N회 무보증 공모사채'.
    12-04 넷째 실행: 롯데케미칼 63·64회가 v3에서도 무보증으로 나왔다 — '보증기관' 칸이 '-'로 먼저 걸린 것으로 보여(가설) 강한 문구를 칸보다 앞에 둔다.
    판정 근거(basis)를 결과에 남겨 다음에 원문과 대조한다."""
    text = text or ""
    a = locate(text)
    m = (SERIES.search(text[a: a + 200]) or BOND_SERIES.search(text[max(0, a - 1500): a])) if a is not None else None
    series = m.group(1) if m else ""
    strong = GUARANTEE_DOC.search(text)
    if strong:
        return {"guaranteed": True, "series": series, "basis": f"문구 「{strong.group(0)[:30]}」"}
    f = GUARANTOR.search(text)
    if f:
        val = f.group(1)
        return {"guaranteed": val not in ("-", "－", "해당사항없음"), "series": series, "basis": f"보증기관 칸 「{val[:20]}」"}
    weak = GUARANTEE.search(text[max(0, a - 2000): a]) if a is not None else None
    return {"guaranteed": bool(weak), "series": series, "basis": f"평정 사유 문구 「{weak.group(0)[:30]}」" if weak else "보증 문구·칸 없음"}


def list_bond_filings(get, key, code, start, end, *, sleep=time.sleep):
    """출입처 한 곳의 발행공시(C) 목록(최대 3쪽). ('ok', rows) | ('failed', 사유). 전체 공시를 받으면 큰 회사는 400일에 300건을 넘는다."""
    rows, page = [], 1
    while page <= 3:
        try:
            r = get(bc.LIST_API, params={"crtfc_key": key, "corp_code": code, "bgn_de": start.strftime("%Y%m%d"),
                                         "end_de": end.strftime("%Y%m%d"), "pblntf_ty": "C", "page_no": page, "page_count": 100},
                    headers=bc.UA, timeout=30)
            body = r.json()
        except Exception as e:  # noqa: BLE001
            return "failed", type(e).__name__
        st = str(body.get("status") or "")
        if st == "013":
            break
        if st != "000":
            return "failed", f"DART {st}"
        rows += body.get("list") or []
        if page >= int(body.get("total_page") or 1):
            break
        page += 1
        sleep(PAUSE)
    return "ok", rows


def notch(a, b):
    """a→b 몇 단계(양수 = 올라감). 모르는 등급이면 None."""
    if a not in ORDER or b not in ORDER:
        return None
    return ORDER.index(a) - ORDER.index(b)


def change_of(cur, prev):
    """평가사별 앞 신고서 대비 — ('down'|'up'|'same'|'first'|'outlook', 줄)."""
    if not prev:
        return "first", ""
    parts, kinds = [], set()
    for ag, r in cur.items():
        p = prev.get(ag)
        if not p:
            continue
        n = notch(p["grade"], r["grade"])
        if n:
            kinds.add("up" if n > 0 else "down")
            parts.append(f"{ag} {p['grade']}→{r['grade']}")
        elif p.get("outlook") and r.get("outlook") and p["outlook"] != r["outlook"]:
            kinds.add("outlook")
            parts.append(f"{ag} 전망 {p['outlook']}→{r['outlook']}")
    if "down" in kinds and "up" in kinds:
        return "mixed", " · ".join(parts)
    for k in ("down", "up", "outlook"):
        if k in kinds:
            return k, " · ".join(parts)
    return "same", ""


def build(key, *, now=None, get=None, sleep=time.sleep, codes=None, previous=None, documents=None):
    now = now or dt.datetime.now(KST)
    today = now.date()
    prev = {f["rcept"]: f for f in (previous or {}).get("filings", [])}
    if documents is None:
        from dart_counterparty_watch import documents as documents_  # noqa: E402
        documents = documents_
    from dart_counterparty_watch import plain  # noqa: E402
    checks, found = [], []
    if key and codes:
        if get is None:
            import requests
            get = requests.get
        failed = []
        start = today - dt.timedelta(days=LOOKBACK_DAYS)
        for name, code in codes.items():
            st, rows = list_bond_filings(get, key, code, start, today, sleep=sleep)
            if st != "ok":
                failed.append(f"{bc.show_name(name)}({rows})")
                continue
            found += [(name, r) for r in rows if BOND.search(r.get("report_nm") or "") and not AMEND.search(r.get("report_nm") or "")]
            sleep(PAUSE)
        checks.append({"source": "DART 출입처 발행공시 목록", "status": "partial" if failed else "ok", "companies": len(codes),
                       "failed": failed, "matched": len(found)})
    else:
        checks.append({"source": "DART 출입처 발행공시 목록", "status": "unset" if not key else "failed",
                       "error": "DART_API_KEY 없음" if not key else "고유번호 없음"})
        found = [(None, {"rcept_no": r, "_prev": f}) for r, f in prev.items()]
    filings, read, docfail = [], 0, 0
    for name, r in sorted(found, key=lambda t: str(t[1].get("rcept_no")), reverse=False):
        rcept = str(r.get("rcept_no"))
        old = prev.get(rcept) or r.get("_prev")
        if old and (old.get("parser") == PARSER or name is None) and (old.get("ratings") or old.get("triesLeft", 1) <= 0):
            filings.append(old)
            continue
        if name is None:
            continue
        base = {"rcept": rcept, "parser": PARSER, "company": bc.show_name(name), "report": r.get("report_nm", ""),
                "filed": dt.datetime.strptime(str(r.get("rcept_dt")), "%Y%m%d").date().isoformat(),
                "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}"}
        if read >= DOC_BUDGET:
            filings.append({**base, "ratings": {}, "note": "원문 아직 안 읽음(다음 실행)", "triesLeft": (old or {}).get("triesLeft", 3)})
            continue
        read += 1
        try:
            text = " ".join(plain(d) for d in documents(get, key, rcept))
        except Exception as e:  # noqa: BLE001
            docfail += 1
            filings.append({**base, "ratings": {}, "note": f"원문 못 읽음({getattr(e, 'reason', type(e).__name__)})",
                            "triesLeft": (old or {}).get("triesLeft", 3) - 1})
            sleep(PAUSE)
            continue
        got, meta = ratings_in(text), bond_meta(text)
        filings.append({**base, "ratings": got, **({"guaranteed": True} if meta["guaranteed"] else {}), "guaranteeBasis": meta["basis"],
                        **({"series": meta["series"]} if meta["series"] else {}),
                        "firstSeen": (old or {}).get("firstSeen") or now.isoformat(timespec="seconds"),
                        **({} if got else {"note": "원문 '평가의 결과' 표에서 등급을 못 읽음 — 원문 확인", "triesLeft": 0})})
        sleep(PAUSE)
    checks.append({"source": "DART 신고서 원문(신용평가 칸)", "status": "partial" if docfail else "ok", "read": read, "failed": docfail})
    # 회사마다 접수 순서로 앞 신고서(등급을 읽은 것)와 비교 — 같은 발행의 정정 신고서는 같은 등급이 보통이다
    filings.sort(key=lambda f: f["rcept"])
    last = {}
    for f in filings:
        if not f.get("ratings"):
            continue
        if f.get("guaranteed"):
            f["change"], f["changeText"] = "guaranteed", "지급보증 사채 — 보증 기관 신용도로 받은 등급(회사 자체 등급 아님), 비교 안 함"
            f.pop("prevRatings", None)
            continue
        k, line = change_of(f["ratings"], last.get(f["company"]))
        f["change"], f["changeText"] = k, line
        if last.get(f["company"]):
            f["prevRatings"] = last[f["company"]]
        last[f["company"]] = f["ratings"]
    filings.sort(key=lambda f: f["rcept"], reverse=True)
    status = "complete" if all(c["status"] == "ok" for c in checks) else "partial"
    return {"schema": SCHEMA, "generatedAt": now.isoformat(timespec="seconds"), "status": status, "checks": checks,
            "filings": filings, "latest": {c: r for c, r in sorted(last.items())},
            "rules": ["회사채 증권신고서에 적힌 등급(평가일 기준)이다 — 회사채를 내지 않는 사이의 등급 조정은 안 잡힌다.",
                      "은행 등 지급보증 사채의 등급(예: AAA)은 회사 자체 등급이 아니라 비교에서 뺀다.",
                      "정정·발행조건확정 신고서는 원본과 등급이 같아 읽지 않는다.",
                      "앞 신고서와 다르면 '바뀜'으로만 적는다 — 이유는 평가사 보고서·회사 확인.",
                      "평가사 누리집은 읽지 않는다(한국신용평가 robots.txt가 자동 수집 금지, 12-04).",
                      "조회 실패·원문 미확인은 0건이 아니다.",
                      "정기보고서 '신용평가에 관한 사항' 표(최근 3년, 반기·사업보고서 — 분기보고서는 빼기도 함)로 회사채를 안 낸 사이 평가도 본다(history)."]}


def main():
    ap = argparse.ArgumentParser(description="출입처 회사채 신고서 신용등급")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--annotate-only", action="store_true")
    a = ap.parse_args()
    key = os.environ.get("DART_API_KEY", "").strip()
    previous = None
    try:
        previous = json.loads(Path(a.out).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = None
    codes, missing = bc.resolve(key)
    doc = build(key, codes=codes, previous=previous)
    if missing:
        doc["unresolvedCompanies"] = missing
    # 12-05: 정기보고서 '신용평가에 관한 사항' 표(최근 3년 평가 내역 — 회사채를 안 낸 사이의 정기·수시 평가까지) — rating_history.py
    if key and codes:
        import requests
        import rating_history as rh
        from dart_counterparty_watch import documents, plain
        doc["history"] = rh.build_history(key, codes=codes, get=requests.get, documents=documents, plain=plain, now=dt.datetime.now(KST),
                                          previous=(previous or {}).get("history"), show_name=bc.show_name)
    elif (previous or {}).get("history"):
        doc["history"] = previous["history"]
    moved = [f for f in doc["filings"] if f.get("change") in ("down", "up", "mixed", "outlook")]
    print(f"::notice title=bond-ratings::신고서 {len(doc['filings'])}건 · 등급 읽음 {sum(1 for f in doc['filings'] if f.get('ratings'))} · 바뀜 {len(moved)} · "
          + " · ".join(f"{c['source']} {c['status']}" for c in doc["checks"]))
    if doc.get("history"):
        hc = doc["history"]["companies"]
        print(f"::notice title=rating-history::정기보고서 신용평가 표 {sum(1 for x in hc.values() if x.get('rows'))}곳 · 표 없음 {sum(1 for x in hc.values() if not x.get('rows'))}곳"
              f" · 1년 안 변동 {sum(1 for x in hc.values() for c in x.get('changes') or [] if c['date'] >= (dt.date.today() - dt.timedelta(days=365)).isoformat())}건 · "
              + " · ".join(f"{c['source']} {c['status']}" for c in doc["history"]["checks"]))
    if a.annotate_only:
        return 0
    if key and doc["checks"][0]["status"] != "ok" and len(doc["checks"][0].get("failed", [])) * 2 > max(1, len(codes)):
        print("목록 조회 절반 넘게 실패 — 이전 결과 유지(0 아님)")
        return 0
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
