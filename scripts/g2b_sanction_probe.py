"""나라장터 부정당제재업체 조회 — 첫 확인 실행(11-29, 기자가 공공데이터포털 15129466 활용신청).

조달청_나라장터 사용자정보 서비스(UsrInfoService02) getUnptRsttCorpInfo02: 사업자등록번호(inqryDiv=1, bizno)로
부정당제재(입찰참가자격 제한) 업체 정보를 준다. 응답 칸 이름을 문서로 확인하지 못해, 감시를 붙이기 전에 한 번
실제 응답의 '칸 이름·줄 수'만 본다.

- 출입처 사업자등록번호는 DART 회사 기본정보(company.json bizr_no)로 받는다(dart_corp_codes.json의 corp_code).
- 공공데이터포털 키는 계정마다 하나라 여러 비밀값 이름(G2B_API_KEY·DATA_GO_KR_KEY·CUSTOMS_API_KEY·KR_FUEL_API_KEY)을
  차례로 시험해 어느 이름이 이 API에 승인됐는지 적는다 — 값이 같은 키는 한 번만.
- 공개 로그에는 열쇠 이름·호출 수·오류 코드·제재 줄이 있는 회사 수·줄 수·칸 이름만 남긴다. 회사 이름·사업자번호·
  제재 내용(값)은 남기지 않는다. 저장도 하지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
API = "https://apis.data.go.kr/1230000/ao/UsrInfoService02/getUnptRsttCorpInfo02"
DART = "https://opendart.fss.or.kr/api/company.json"
KEY_NAMES = ("G2B_API_KEY", "DATA_GO_KR_KEY", "CUSTOMS_API_KEY", "KR_FUEL_API_KEY")
TIMEOUT = 20
PAUSE = 0.3


def normalize_key(key):
    """공공데이터포털 인코딩 키(%2B·%3D …)는 한 번 풀어서 쓴다(requests가 다시 인코딩한다) — g2b_tender_watch와 같은 규칙."""
    key = str(key or "").strip()
    return unquote(key) if re.search(r"%[0-9A-Fa-f]{2}", key) else key


def keys_from(env):
    """(이름, 키) — 값이 같은 키는 처음 이름 하나만."""
    out, seen = [], set()
    for name in KEY_NAMES:
        k = normalize_key(env.get(name))
        if k and k not in seen:
            seen.add(k)
            out.append((name, k))
    return out


def bizno_of(dart_key, corp_code, *, get):
    try:
        r = get(DART, params={"crtfc_key": dart_key, "corp_code": corp_code}, timeout=TIMEOUT)
        j = r.json()
    except Exception:  # noqa: BLE001
        return None
    if str(j.get("status")) != "000":
        return None
    b = re.sub(r"\D", "", str(j.get("bizr_no") or ""))
    return b if len(b) == 10 else None


def items_of(body):
    """응답 body의 items → 줄 목록(dict 하나·{'item': …}·목록 모두 받는다)."""
    items = (body or {}).get("items")
    if isinstance(items, dict):
        items = items.get("item", [])
    if isinstance(items, dict):
        items = [items]
    return [x for x in (items or []) if isinstance(x, dict)]


def call(key, bizno, *, get, timeout=TIMEOUT):
    """(상태, 줄 목록). 상태: 'ok' · 'code NN' · 'HTTP NNN' · 'nonjson' · 예외 이름."""
    try:
        r = get(API, params={"serviceKey": key, "type": "json", "numOfRows": 100, "pageNo": 1, "inqryDiv": 1, "bizno": bizno}, timeout=timeout)
    except Exception as e:  # noqa: BLE001 — class name only
        return type(e).__name__, []
    text = r.text or ""
    code = re.search(r"<returnReasonCode>(\d+)</returnReasonCode>|\"returnReasonCode\"\s*:\s*\"?(\d+)", text)
    if code:
        return f"code {code.group(1) or code.group(2)}", []
    if r.status_code != 200:
        return f"HTTP {r.status_code}", []
    try:
        j = json.loads(text)
    except ValueError:
        return "nonjson", []
    resp = j.get("response") or {}
    head = resp.get("header") or {}
    rc = str(head.get("resultCode") or "")
    if rc and rc not in ("00", "0"):
        return f"resultCode {rc}", []
    return "ok", items_of(resp.get("body"))


def probe(env, *, get, sleep=time.sleep, codes=None):
    """줄 수·칸 이름만 담은 요약 dict(값 없음)."""
    dart_key = str(env.get("DART_API_KEY") or "").strip()
    keys = keys_from(env)
    if not dart_key or not keys:
        return {"status": "unset", "dartKey": bool(dart_key), "keyNames": [n for n, _ in keys]}
    codes = codes if codes is not None else json.loads((ROOT / "dart_corp_codes.json").read_text(encoding="utf-8"))["companies"]
    biznos = []
    for name, c in codes.items():
        b = bizno_of(dart_key, (c or {}).get("corp_code"), get=get) if (c or {}).get("corp_code") else None
        if b:
            biznos.append(b)
        sleep(PAUSE)
    out = {"status": "ok", "companies": len(codes), "biznoFound": len(biznos), "keys": []}
    for name, key in keys:
        stat, rows, hit, fields = {}, 0, 0, set()
        first = None
        for i, b in enumerate(biznos):
            st, items = call(key, b, get=get)
            stat[st] = stat.get(st, 0) + 1
            if st == "ok" and items:
                hit += 1
                rows += len(items)
                for x in items:
                    fields.update(x.keys())
            sleep(PAUSE)
            if i == 0:
                first = st
                if st != "ok":   # 이 이름의 키는 승인 전·거절 — 나머지는 부르지 않는다
                    break
        out["keys"].append({"name": name, "calls": sum(stat.values()), "status": stat, "firstStatus": first,
                            "companiesWithRows": hit, "rows": rows, "fields": sorted(fields)})
    return out


def summary_lines(res):
    if res.get("status") == "unset":
        return [f"부정당제재 확인: 열쇠 없음 — DART {'있음' if res.get('dartKey') else '없음'} · 공공데이터포털 열쇠 이름 {res.get('keyNames') or '없음'}"]
    lines = [f"부정당제재 확인: 회사 {res['companies']}곳 중 사업자번호 {res['biznoFound']}곳"]
    for k in res["keys"]:
        st = ", ".join(f"{s} ×{n}" for s, n in sorted(k["status"].items(), key=lambda kv: -kv[1]))
        lines.append(f"- {k['name']}: 호출 {k['calls']} ({st}) · 제재 줄이 있는 회사 {k['companiesWithRows']}곳 · 줄 {k['rows']}"
                     f" · 칸 {', '.join(k['fields']) if k['fields'] else '없음'}")
    return lines


def main():
    import requests
    res = probe(os.environ, get=requests.get)
    for line in summary_lines(res):
        print(f"::notice title=g2b-sanction-probe::{line}")
    ok = any(k["firstStatus"] == "ok" for k in res.get("keys", []))
    return 0 if ok or res.get("status") == "unset" else 1


if __name__ == "__main__":
    sys.exit(main())
