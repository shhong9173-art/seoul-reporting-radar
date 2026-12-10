"""해외 법인 등기 감시(영국 Companies House): 출입처 영문명이 들어간 새 영국 법인 설립 등기.

- Companies House 공개 API 고급 검색(회사명 포함·설립일 기간)으로 출입처 영문명 법인을 찾고, 새로 본 법인은
  '중요 지배 주주(PSC)' 목록을 읽어 출입처 본사(법인)가 지배 주주로 적혔는지 본다.
  PSC에 출입처 본사·계열 법인 = A, 이름만 같음(딜러·무관 회사일 수 있음) = C.
- 키: GitHub Secret COMPANIES_HOUSE_API_KEY(무료, developer.company-information.service.gov.uk에서 발급).
  없으면 '미설정'(0건이 아님).
- 결과는 기자 전용 저장소(overseas-registry)로만. 공개 로그는 건수만.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "overseas_registry/v1"
API = "https://api.company-information.service.gov.uk"
SITE = "https://find-and-update.company-information.service.gov.uk/company/"
BASELINE_DAYS = 365
OVERLAP_DAYS = 7
KEEP_MAX = 300

# (출입처, 검색 낱말, 회사명 규칙, PSC(지배 주주) 이름 규칙)
COMPANIES = [
    ("현대차", "hyundai", r"\bhyundai\b", r"hyundai\s+motor\s+(?:company|co\b)|hyundai\s+motor\s+europe|hyundai\s+motor\s+uk"),
    ("기아", "kia", r"\bkia\b", r"kia\s+(?:corporation|motors?\s+corporation|europe|uk)"),
    ("현대모비스", "mobis", r"\bmobis\b", r"hyundai\s+mobis"),
    # 지배 주주·본사 이름 규칙은 출입처 법인만: HD현대 계열(건설기계·조선 등)·효성 계열(TNC·화학 등)은 다른 법인이다
    ("HD현대일렉트릭", "hd hyundai", r"\bhd\s+hyundai\b", r"hd\s+hyundai\s+electric"),
    ("효성중공업(관련)", "hyosung", r"\bhyosung\b", r"hyosung\s+heavy"),
    ("LS전선", "ls cable", r"\bls\s+cable", r"ls\s+cable"),
    ("LS일렉트릭", "ls electric", r"\bls\s+electric", r"ls\s+electric"),
    ("대한전선", "taihan", r"\btaihan\b", r"taihan"),
    ("두산에너빌리티", "doosan", r"\bdoosan\b", r"doosan\s+(?:enerbility|heavy)"),
    # 포스코인터내셔널·포스코퓨처엠·포스코이앤씨 등은 포스코가 아니다(AGENTS.md) — 지배 주주는 포스코·포스코홀딩스 자신일 때만
    ("포스코", "posco", r"\bposco\b", r"^posco(?:\s+holdings(?:\s+inc)?|\s+co\b.*|\s+corporation)?\.?$"),
    ("현대제철", "hyundai steel", r"\bhyundai\s+steel", r"hyundai\s+steel"),
    ("한화솔루션", "hanwha", r"\bhanwha\b", r"hanwha\s+(?:solutions|q\s*cells|qcells)"),
    ("고려아연", "korea zinc", r"\bkorea\s+zinc", r"korea\s+zinc"),
    ("한국타이어", "hankook", r"\bhankook\b", r"hankook\s+(?:t[iy]re|&\s*company)"),
    ("넥센타이어", "nexen", r"\bnexen\b", r"nexen\s+t[iy]re"),
    ("금호타이어", "kumho", r"\bkumho\b", r"kumho\s+t[iy]re"),
    ("GS칼텍스", "gs caltex", r"\bgs\s+caltex", r"gs\s+caltex"),
    ("OCI", "oci", r"^oci\b", r"\boci\s+(?:holdings|company|co\b)"),
    ("세아", "seah", r"\bseah\b", r"seah"),
]
RULES = [
    "영국 법인 설립 등기다. 출입처 본사가 지배 주주(PSC)로 적힌 것만 A. 지배 주주가 아직 없고 이름이 본사 전체 이름(예: NEXEN TYRE)이면 B, 그 밖에 이름만 같은 회사(딜러·무관 회사)는 C.",
    "설립 목적(SIC 코드)·주소는 등기 그대로. 사업 내용·투자 규모는 회사 확인.",
    "다른 나라(미국 주 등기 등)는 다루지 않는다.",
]


def norm_space(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


class Client:
    def __init__(self, key, get=None, sleep=time.sleep):
        self.key, self.sleep = key, sleep
        if get is None:
            import requests
            get = requests.get
        self.get = get

    def json(self, path, params=None):
        r = self.get(API + path, params=params, auth=(self.key, ""), headers={"Accept": "application/json"}, timeout=40)
        if r.status_code == 429:
            self.sleep(60)
            r = self.get(API + path, params=params, auth=(self.key, ""), headers={"Accept": "application/json"}, timeout=40)
        if r.status_code == 404:
            return {}
        if r.status_code in (401, 403):
            raise PermissionError(f"HTTP {r.status_code}")
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        self.sleep(0.6)  # 600 requests / 5 min
        return r.json()


def search(client, term, since):
    out, start = [], 0
    while start < 1000:
        d = client.json("/advanced-search/companies", {"company_name_includes": term, "incorporated_from": since, "size": 100, "start_index": start})
        items = d.get("items") or []
        out += items
        if len(items) < 100:
            break
        start += 100
    return out


def psc_names(client, number):
    d = client.json(f"/company/{number}/persons-with-significant-control")
    return [norm_space(x.get("name")) for x in d.get("items") or [] if x.get("name")]


PSC_RX = {beat: psc_rx for beat, _, _, psc_rx in COMPANIES}


# 출입처 이름으로 시작하지만 다른 상장 법인인 계열사 — 이름이 같아도 그 출입처 법인이 아니다
# (10-31 운영: POSCO INTERNATIONAL DEUTSCHLAND GMBH 두 건이 '포스코 · 지배 주주 미기재·본사 이름'(B)으로 보였다)
AFFILIATE = {"포스코": re.compile(r"\bposco\s+(?:international|future\s*m|e\s*&\s*c|dx|ict|a\s*&\s*c|m-?tech|steeleon|wide|chemtech|mobility)\b", re.I)}


def grade(rec, psc_rx):
    other = AFFILIATE.get(rec.get("company"))
    if other and other.search(rec.get("name") or ""):
        rec.update(pscMatch=False, nameStrong=False, tier="C", note=f"출입처 아님 — 별도 법인({other.search(rec['name']).group(0)})")
        return
    rec.pop("note", None)
    rec["pscMatch"] = any(re.search(psc_rx, p, re.I) for p in rec.get("psc") or [])
    # no PSC filed yet but the name is the parent's full name (e.g. 'NEXEN TYRE U.K. LIMITED'): check it
    rec["nameStrong"] = not rec.get("psc") and bool(re.search(psc_rx, rec.get("name") or "", re.I))
    rec["tier"] = "A" if rec["pscMatch"] else "B" if rec["nameStrong"] else "C"


def run(key, *, now, previous=None, get=None, sleep=time.sleep):
    stamp = now.isoformat(timespec="seconds")
    # a stored '미설정' result (no key yet) is not a baseline: the first run that really queries is
    baseline = not (isinstance(previous, dict) and previous.get("lastSuccess"))
    if (isinstance(previous, dict) and previous.get("companies") and not previous.get("baselineMarked")
            and not any(x.get("baseline") for x in previous["companies"]) and len({x.get("firstSeen") for x in previous["companies"]}) == 1):
        # 10-29: the first real run came after a '미설정' result and marked its 21 existing companies as new
        for x in previous["companies"]:
            x["baseline"], x["isNew"] = True, False
    if not key:
        return {"schema": SCHEMA, "generatedAt": stamp, "status": "unset", "companies": (previous or {}).get("companies") or [], "rules": RULES,
                "checks": [{"source": "영국 Companies House", "status": "unset", "error": "COMPANIES_HOUSE_API_KEY 없음(무료 발급)"}]}
    client = Client(key, get=get, sleep=sleep)
    floor = now - dt.timedelta(days=BASELINE_DAYS)
    try:
        last = dt.datetime.fromisoformat(str((previous or {}).get("lastSuccess")))
        since_dt = max(floor, last - dt.timedelta(days=OVERLAP_DAYS))
    except (TypeError, ValueError):
        since_dt = floor
    since = since_dt.date().isoformat()
    old = {x["id"]: x for x in (previous or {}).get("companies") or []}
    out = dict(old)
    checks = []
    for beat, term, name_rx, psc_rx in COMPANIES:
        try:
            rows = search(client, term, since)
        except PermissionError as e:
            return {"schema": SCHEMA, "generatedAt": stamp, "status": "unset", "companies": list(old.values()), "rules": RULES,
                    "lastSuccess": (previous or {}).get("lastSuccess"),
                    "checks": [{"source": "영국 Companies House", "status": "unset", "error": f"키 거부({e}) — COMPANIES_HOUSE_API_KEY 확인"}]}
        except Exception as e:  # noqa: BLE001
            checks.append({"source": f"영국 Companies House {term}", "status": "failed", "error": str(e)[:60] or type(e).__name__})
            continue
        kept = 0
        for x in rows:
            name = norm_space(x.get("company_name"))
            if not re.search(name_rx, name, re.I):
                continue
            num = str(x.get("company_number") or "")
            cid = f"ch:{num}"
            prev = old.get(cid)
            rec = {"id": cid, "company": beat, "name": name, "number": num, "status": x.get("company_status"),
                   "type": x.get("company_type"), "created": x.get("date_of_creation"), "sic": x.get("sic_codes") or [],
                   "address": norm_space(", ".join(v for v in (x.get("registered_office_address") or {}).values() if isinstance(v, str)))[:160],
                   "url": SITE + num}
            if prev and "psc" in prev:
                rec["psc"] = prev["psc"]
            else:
                try:
                    rec["psc"] = psc_names(client, num)
                except Exception as e:  # noqa: BLE001
                    rec["psc"], rec["pscError"] = [], str(e)[:40]
            grade(rec, psc_rx)
            rec["firstSeen"] = prev["firstSeen"] if prev else stamp
            rec["baseline"] = bool(prev.get("baseline")) if prev else baseline
            rec["isNew"] = not prev and not baseline
            out[cid] = rec
            kept += 1
        checks.append({"source": f"영국 Companies House {term}", "status": "ok", "returned": len(rows), "matched": kept})
    for cid, x in out.items():
        if cid in old and x is old[cid]:
            x["isNew"] = False
            if x.get("company") in PSC_RX:  # stored rows outside the search window follow the current rules too
                grade(x, PSC_RX[x["company"]])
    companies = sorted(out.values(), key=lambda x: (str(x.get("created") or ""), x["id"]), reverse=True)[:KEEP_MAX]
    failed = [c for c in checks if c["status"] == "failed"]
    status = "failed" if checks and len(failed) == len(checks) else "partial" if failed else "complete"
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": checks, "companies": companies, "rules": RULES,
            "windowStart": since, "lastSuccess": stamp if status != "failed" else (previous or {}).get("lastSuccess"), "baselineMarked": True}


def investee_corps():
    """출자 현황을 읽을 출입처(DART 법인명·고유번호) — 지분공시 감시와 같은 출입처 목록 + 비상장 출입처. 못 찾은 이름은 뺀다."""
    import json
    import governance_watch as gw
    import uk_investees
    names = [n for _, group in gw.BEATS for n in group] + uk_investees.EXTRA_BEATS
    registry = json.loads((ROOT / "dart_corp_codes.json").read_text(encoding="utf-8"))
    got, _missing = gw.resolve_codes(names, registry, None)
    got.pop("_spellings", None)
    return [(n, got[n]) for n in names if n in got]


def add_investees(doc, previous, key, *, now, get=None, sleep=time.sleep, texts=None):
    """12-07: 출입처 출자 영국 법인 상태(uk_investees). Companies House 키가 없거나 거부되면 이전 상태를 그대로 둔다.
    texts: 정기보고서 종속·관계기업 표 읽기(uk_investees.text_reader, 12-10)."""
    import uk_investees
    if not key or doc.get("status") == "unset":
        for k in ("investees", "investeeEvents", "investeeRefreshed", "investeeCounts", "investeeVersion", "investeeTextRetry"):
            if isinstance(previous, dict) and k in previous:
                doc[k] = previous[k]
        doc["investeeChecks"] = [{"source": "Companies House 출자 법인 상태", "status": "unset", "error": "COMPANIES_HOUSE_API_KEY 없음·거부"}]
        return doc
    if get is None:
        import requests
        get = requests.get
    try:
        corps = investee_corps()
    except Exception as e:  # noqa: BLE001
        corps = []
        doc.setdefault("investeeChecks", []).append({"source": "출입처 DART 고유번호", "status": "failed", "error": str(e)[:60]})
    return uk_investees.update(doc, previous, client=Client(key, get=get, sleep=sleep), dart_key=os.environ.get("DART_API_KEY", "").strip(),
                               corps=corps, now=now, get=get, sleep=sleep, texts=texts)


def main():
    import private_store
    now = dt.datetime.now(KST)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    key = os.environ.get("COMPANIES_HOUSE_API_KEY", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("overseas-registry", token)
        except private_store.StoreError as e:
            print(f"::warning title=overseas-registry-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    doc = run(key, now=now, previous=previous)
    new = [x for x in doc["companies"] if x.get("isNew")]
    print(f"::notice title=overseas-registry::상태 {doc['status']} · 질의 {sum(1 for c in doc['checks'] if c['status'] == 'ok')}/{len(doc['checks'])} · "
          f"새 법인 {len(new)}(지배 주주 확인 {sum(1 for x in new if x.get('pscMatch'))}) · 보관 {len(doc['companies'])}")
    try:
        import uk_investees
        add_investees(doc, previous, key, now=now, texts=uk_investees.text_reader(token))
    except Exception as e:  # noqa: BLE001 — 출자 법인 감시 실패가 새 법인 감시를 막지 않는다
        doc["investeeChecks"] = [{"source": "Companies House 출자 법인 상태", "status": "failed", "error": str(e)[:60] or type(e).__name__}]
        for k in ("investees", "investeeEvents", "investeeRefreshed", "investeeCounts", "investeeVersion", "investeeTextRetry"):
            if isinstance(previous, dict) and k in previous:
                doc[k] = previous[k]
    ic, ich = doc.get("investeeCounts") or {}, doc.get("investeeChecks") or []
    fresh = [e for e in doc.get("investeeEvents") or [] if e.get("isNew")]
    print(f"::notice title=overseas-investees::찾는 이름 {ic.get('listed', 0)}(영국식 {ic.get('listed', 0) - ic.get('base', 0)} · 본이름 {ic.get('base', 0)} · DART 줄 {ic.get('rows', '-')}) · Companies House 일치 {ic.get('matched', 0)} · "
          f"못 찾음 {ic.get('none', 0)} · 동명 여럿 {ic.get('ambiguous', 0)} · 대기 {ic.get('pending', 0)} · 확인 실패 원천 {sum(1 for c in ich if c.get('status') == 'failed')}/{len(ich)} · "
          f"종속·관계기업 표 영국 법인 {ic.get('tableNames', 0)}(약칭 풀이 {ic.get('aliasNames', 0)} · 원문 글자 읽음 {ic.get('textOk', '-')} 없음 {ic.get('textMissing', '-')} 실패 {ic.get('textFailed', '-')}) · "
          f"새 사건 {len(fresh)}(A {sum(1 for e in fresh if e.get('tier') == 'A')})")
    if not token:
        print("::warning title=overseas-registry-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        sys.exit("Companies House 전체 조회 실패 — 이전 결과 유지(0건 아님)")
    status = private_store.put("overseas-registry", doc, token)
    print(f"::notice title=overseas-registry-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
