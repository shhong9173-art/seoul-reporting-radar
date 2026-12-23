"""국내 자동차 표시연비 신고 감시: 출입처 브랜드(국산 5사·수입 법인)의 새 연비 신고.

- 원천: 공공데이터포털 '한국에너지공단_자동차 표시연비 목록 조회 서비스'(데이터 15139827, 개발계정 자동승인·일 10,000회)
  GET apis.data.go.kr/B553530/CAREFF/CAREFF_LIST — 업체명·모델명·출시년도·연료·배기량·변속기·표시/도심/고속 연비·CO2·등급·
  1회 충전 주행거리·등록일(DATA_REG_DT). 에너지공단 누리집(bpms.kemco.or.kr)은 해외 러너에서 접속이 안 돼 이 API를 쓴다.
- 전체 목록을 1,000행씩 받아 업체명·모델명으로 출입처 브랜드만 고른다. 처음 보는 행(사양 묶음)만 새 신고. 첫 실행은 기준선.
- 분류: 같은 업체에 처음 보는 모델명이면 '새 모델명', 전기차 1회 충전 주행거리가 같은 모델명의 이전 행과 다르면 '주행거리 변화',
  나머지는 '사양·연식 추가'. 한 번에 너무 많이 바뀌면(자료 일괄 갱신) 모두 참고로만 둔다.
- 연비 신고는 출시 전에 나오는 경우가 많지만 출시 확정이 아니다. 결과는 기자 전용 저장소(kr-fuel)로만, 공개 로그는 건수만.
- 키가 이 데이터에 활용신청되지 않았으면 '미설정(활용신청 필요)'로 남긴다 — 0건이 아니다.
- 같은 저장소(kr-fuel)의 freeRepair 구역에 자동차리콜센터 '무상점검·수리' 게시판 새 글(kr_free_repair.py, 11-14)을 함께 싣는다.
  게시판은 낮에도 본다(평일 11:30·14:30·16:30) — 그 실행들은 연비 목록을 다시 받지 않는다(18시간 안에 정상으로 받았으면 건너뜀).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "kr_fuel/v1"
API = "https://apis.data.go.kr/B553530/CAREFF/CAREFF_LIST"
DATASET = "https://www.data.go.kr/data/15139827/openapi.do"
SOURCE = "에너지공단 자동차 표시연비(공공데이터포털 15139827)"
ROWS = 1000
MAX_PAGES = 40
# 12-22: 12-22 실행이 '쪽 상한 40 초과(전체 4363행)'로 2번 멈췄다 — 1000행을 달라고 해도 원천이 한 쪽에 그보다 적게(110행 미만) 준다.
# 첫 쪽에서 실제로 받은 행 수로 필요한 쪽 수를 다시 셈하고, 그래도 HARD_MAX_PAGES(하루 호출 한도 10,000회 안)를 넘으면 예전처럼 멈춘다.
HARD_MAX_PAGES = 120
KEEP_DAYS = 180
BULK_LIMIT = 150
FIELDS = ["COMP_NM", "MODEL_NM", "YEAR", "CAR_KIND", "CAR_TYPE", "FUEL_NM", "ENGINE_DISPLACEMENT", "GEAR_TYPE",
          "DISPLAY_EFF", "URBAN_EFF", "HIGHWAY_EFF", "CO2_OUTPUT", "GRADE", "RANGE_PER_CHARGE", "ESTIMATED_FUEL_COST", "DATA_REG_DT"]
# 행을 가르는 칸(등록일은 빼서 일괄 재등록에 흔들리지 않게).
KEY_FIELDS = [f for f in FIELDS if f not in ("DATA_REG_DT", "ESTIMATED_FUEL_COST")]
AUDI_MODEL = re.compile(r"(^|[\s(])(A[1-8]|Q[2-8]|S[3-8]|RS\s?\d|e-tron|TT)(\b|$)", re.I)
# (출입처 이름, 업체명·모델명 규칙). 순서대로 첫 일치. 제네시스는 현대차 브랜드.
BRANDS = [
    ("현대차", re.compile(r"현대자동차|현대차|HYUNDAI|제네시스|GENESIS", re.I)),
    ("기아", re.compile(r"^\s*(\(주\)|㈜|주식회사)?\s*기아|KIA", re.I)),
    ("KG모빌리티", re.compile(r"KG\s*모빌리티|케이지모빌리티|KG\s*MOBILITY|쌍용자동차", re.I)),
    ("르노코리아", re.compile(r"르노", re.I)),
    ("한국GM", re.compile(r"한국지엠|한국GM|지엠코리아|쉐보레|CHEVROLET|캐딜락|CADILLAC|GMC", re.I)),
    ("메르세데스-벤츠 코리아", re.compile(r"벤츠|메르세데스|MERCEDES", re.I)),
    ("BMW코리아", re.compile(r"비엠더블유|BMW", re.I)),
    ("폭스바겐그룹", re.compile(r"폭스바겐|VOLKSWAGEN|아우디|AUDI", re.I)),
    ("혼다코리아", re.compile(r"혼다|HONDA", re.I)),
]
GATEWAY = re.compile(r"<(returnReasonCode|returnAuthMsg|errMsg|resultCode|resultMsg)>\s*([^<]{1,120})<")
NOT_REGISTERED = re.compile(r"(^|\D)(30|20)(\D|$)|SERVICE_KEY_IS_NOT_REGISTERED|SERVICE ACCESS DENIED|등록되지 않은|접근 거부")


class NotApproved(RuntimeError):
    pass


def company_of(row):
    comp, model = str(row.get("COMP_NM") or ""), str(row.get("MODEL_NM") or "")
    for name, rx in BRANDS:
        if rx.search(comp) or (name in ("현대차",) and re.search(r"제네시스|GENESIS", model, re.I)):
            if name == "폭스바겐그룹":
                return "아우디코리아" if re.search(r"아우디|AUDI", comp + " " + model, re.I) or AUDI_MODEL.search(model) else "폭스바겐코리아"
            return name
    return None


def ymd(v):
    d = re.sub(r"\D", "", str(v or ""))
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) >= 8 else None


def num(v):
    try:
        f = float(str(v).replace(",", ""))
        return int(f) if f.is_integer() else round(f, 1)
    except (TypeError, ValueError):
        return None


def row_key(row):
    raw = "|".join(str(row.get(f) or "").strip() for f in KEY_FIELDS)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# 12-17: 공공데이터포털 게이트웨이의 일시 오류(04 HTTP 오류·05 응답 시간 초과)와 호출 제한(22)은 '활용신청 필요'가 아니다 —
# 전에는 모두 NotApproved라 다른 계정 열쇠로 넘어가고(호출 제한이면 우회가 된다) '미설정'으로 보였다
GATEWAY_TRANSIENT = {"04": "게이트웨이 HTTP 오류(코드 04)", "05": "게이트웨이 응답 시간 초과(코드 05)"}


def gateway_error(code):
    if code in GATEWAY_TRANSIENT:
        raise RuntimeError(GATEWAY_TRANSIENT[code])
    if code == "22":
        raise RuntimeError("호출 제한(코드 22) — 다음 실행에")


# 12-17: 목록 조회가 일시 오류(연결 끊김·시간 초과·5xx·게이트웨이 04/05)로 멈추면 이만큼 쉬고 멈춘 쪽부터 다시(12-17 11:30·14:30 ConnectionError —
# 조달청·법제처와 같은 apis.data.go.kr 불안정, #1930·#1936과 같은 방식). 호출 제한·결과 코드·쪽 상한은 다시 묻지 않는다
RETRY_ROUNDS = (30.0, 60.0)


def transient(err):
    err = str(err)
    if err.startswith("게이트웨이 "):
        return True
    m = re.match(r"HTTP (\d+)$", err)
    if m:
        return int(m.group(1)) >= 500
    return bool(re.fullmatch(r"[A-Za-z]*(?:Error|Timeout|Exception)", err))   # requests 예외 이름(ConnectionError·ReadTimeout …)


def parse(text):
    """(resultCode, totalCount, rows). Gateway refusals come back as XML even with apiType=JSON."""
    t = (text or "").strip()
    if t.startswith("{"):
        d = json.loads(t)
        resp = d.get("response", d)
        header, body = resp.get("header") or {}, resp.get("body") or {}
        if not header and "OpenAPI_ServiceResponse" in d:
            h = (d["OpenAPI_ServiceResponse"] or {}).get("cmmMsgHeader") or {}
            gateway_error(str(h.get("returnReasonCode", "?")).strip())
            raise NotApproved(f"{h.get('returnReasonCode', '?')} {h.get('returnAuthMsg', '')}".strip())
        items = body.get("items") or {}
        items = items.get("item", []) if isinstance(items, dict) else items
        items = items if isinstance(items, list) else [items]
        rows = [{k: str((x or {}).get(k) or "").strip() for k in FIELDS} for x in items if isinstance(x, dict)]
        return str(header.get("resultCode") or ""), int(body.get("totalCount") or 0), rows, str(header.get("resultMsg") or "")
    found = dict((k, v.strip()) for k, v in GATEWAY.findall(t))
    if found:
        code = found.get("returnReasonCode") or found.get("resultCode") or "?"
        msg = found.get("returnAuthMsg") or found.get("resultMsg") or found.get("errMsg") or ""
        if "returnReasonCode" in found or "returnAuthMsg" in found:
            gateway_error(code)
            raise NotApproved(f"{code} {msg}".strip())
        import xml.etree.ElementTree as ET
        root = ET.fromstring(t)
        rows = [{k: (it.findtext(k) or "").strip() for k in FIELDS} for it in root.iter("item")]
        return code, int((root.findtext(".//totalCount") or "0").strip() or 0), rows, msg
    raise ValueError("응답 형식을 알 수 없음")


def fetch_all(key, *, get, sleep=time.sleep, state=None):
    """목록 전체(쪽 넘김). state(dict)를 주면 받은 줄·전체 수·쪽을 거기 두어, 일시 오류로 멈춘 뒤 같은 state로 부르면 멈춘 쪽부터 잇는다."""
    st = state if state is not None else {}
    rows, total, page = st.setdefault("rows", []), st.get("total"), st.get("page", 1)
    while True:
        st["page"] = page
        params = {"serviceKey": key, "pageNo": page, "numOfRows": ROWS, "apiType": "JSON"}
        r = None
        for attempt, timeout in ((1, 40), (2, 70)):
            try:
                r = get(API, params=params, headers={"User-Agent": "seoul-reporting-radar"}, timeout=timeout)
                break
            except Exception as e:  # noqa: BLE001 — network: one slower retry, then 미확인
                if attempt == 2:
                    raise RuntimeError(type(e).__name__)
                sleep(5)
        if r.status_code in (401, 403):
            msg = " ".join(f"{a} {b}" for a, b in GATEWAY.findall(r.text or ""))[:80]
            plain = (r.text or "").strip()
            if not msg and plain.startswith("{"):
                # apis.data.go.kr의 새 게이트웨이는 403 거부를 JSON으로 준다(10-28 국내 접속 확인: 30 등록되지 않은 서비스키).
                try:
                    h = (json.loads(plain).get("OpenAPI_ServiceResponse") or {}).get("cmmMsgHeader") or {}
                    msg = f"{h.get('returnReasonCode', '')} {h.get('errMsg') or h.get('returnAuthMsg') or ''}".strip()[:80]
                except (ValueError, AttributeError):
                    msg = ""
            if not msg and re.fullmatch(r"[A-Za-z _.]{1,40}", plain):  # 'Forbidden' 같은 짧은 문구만(키·주소 없음)
                msg = plain
            if not msg:
                msg = f"본문 형식 미상({len(plain)}자)"  # 해외 접속 차단 등 다른 거부와 구분하려고 길이만
            raise NotApproved(f"HTTP {r.status_code} {msg}".strip())
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        code, count, got, msg = parse(r.text)
        if code == "03":  # 데이터 없음
            count, got = 0, []
        elif code not in ("00", "0", "000"):
            if NOT_REGISTERED.search(f"{code} {msg}"):
                raise NotApproved(f"{code} {msg}".strip())
            raise RuntimeError(f"결과코드 {code} {msg}".strip()[:80])
        total = count if total is None else total
        st["total"] = total
        if got and not st.get("perPage"):
            st["perPage"] = len(got)   # 원천이 실제로 한 쪽에 준 행 수(요청한 ROWS보다 적을 수 있다)
        rows.extend(got)
        if len(rows) >= total or not got:
            break
        page += 1
        st["page"] = page
        per = st.get("perPage") or ROWS
        limit = min(HARD_MAX_PAGES, max(MAX_PAGES, -(-total // per)))
        if page > limit:
            raise RuntimeError(f"쪽 상한 {limit} 초과(전체 {total}행·한 쪽 {per}행) — 일부만 받으면 새 신고를 잘못 셀 수 있어 멈춤")
        sleep(0.4)
    if total and len(rows) < total:
        raise RuntimeError(f"목록이 중간에 끝남({len(rows)}/{total}행)")
    return rows, total or 0


def classify(x, earlier):
    same = [r for r in earlier if r["company"] == x["company"] and r["model"] == x["model"]]
    if not same:
        return "새 모델명", None
    rng = num(x.get("range"))
    if rng:
        prev = sorted({num(r.get("range")) for r in same if num(r.get("range"))})
        if prev and rng not in prev:
            return "주행거리 변화", {"previousRanges": prev}
    return "사양·연식 추가", None


def slim(row, company):
    return {"company": company, "maker": row["COMP_NM"], "model": row["MODEL_NM"], "year": row["YEAR"], "carKind": row["CAR_KIND"],
            "carType": row["CAR_TYPE"], "fuel": row["FUEL_NM"], "displacement": row["ENGINE_DISPLACEMENT"], "gear": row["GEAR_TYPE"],
            "eff": row["DISPLAY_EFF"], "urban": row["URBAN_EFF"], "highway": row["HIGHWAY_EFF"], "co2": row["CO2_OUTPUT"],
            "grade": row["GRADE"], "range": row["RANGE_PER_CHARGE"], "registered": ymd(row["DATA_REG_DT"])}


def run(key, *, now, previous=None, get=None, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    stamp = now.isoformat(timespec="seconds")
    prev = previous if isinstance(previous, dict) else {}
    prev_items = {x["id"]: x for x in prev.get("vehicles", []) if isinstance(x, dict) and x.get("id")}
    seen = set(prev.get("seenKeys") or [])
    keep = {"vehicles": list(prev_items.values()), "seenKeys": sorted(seen), "baselineSince": prev.get("baselineSince")}

    def stop(status, check):
        return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": [check], **keep,
                "rules": RULES, "dataset": DATASET, "confirmedScoops": 0}
    if not key:
        return stop("unset", {"source": SOURCE, "status": "unset", "error": "공공데이터포털 키 없음"})
    state, retried = {}, []
    for wait in (0.0,) + RETRY_ROUNDS:
        if wait:
            sleep(wait)
        try:
            rows, total = fetch_all(key, get=get, sleep=sleep, state=state)
            break
        except NotApproved as e:
            return stop("unset", {"source": SOURCE, "status": "unset", "error": f"공공데이터포털 활용신청 필요(15139827) — 응답 {str(e)[:60]}"})
        except Exception as e:  # noqa: BLE001
            err = str(e)[:100] or type(e).__name__
            if not isinstance(e, RuntimeError) or not transient(err) or wait == RETRY_ROUNDS[-1]:
                note = f"({', '.join(f'{x:.0f}초' for x in RETRY_ROUNDS[:len(retried)])} 뒤 {len(retried)}번 다시 물어도 실패)" if retried else ""
                return stop("failed", {"source": SOURCE, "status": "failed", "error": f"{err}{note}",
                                       **({"retried": len(retried), "page": state.get("page")} if retried else {})})
            retried.append(err)
    beat = []
    for row in rows:
        c = company_of(row)
        if c:
            beat.append((row_key(row), slim(row, c)))
    # 12-12 kr_fuel: '새 신고 0건'만으로는 출입처가 안 냈는지 원천 목록이 멈췄는지 모른다 — 목록 전체의 가장 늦은 등록일을 남긴다
    regs = [d for d in (ymd(r.get("DATA_REG_DT")) for r in rows) if d]
    check = {"source": SOURCE, "status": "ok", "rows": total, "beatRows": len(beat), **({"latestRegistered": max(regs)} if regs else {}),
             **({"recovered": f"{retried[0]} 뒤 {len(retried)}번째 다시 묻기에서 이어 받음"} if retried else {})}
    baseline = not seen
    fresh = [(k, x) for k, x in beat if k not in seen]
    bulk = not baseline and len(fresh) > BULK_LIMIT
    old_rows = [x for k, x in beat if k in seen]
    items = dict(prev_items)
    if not baseline:
        for k, x in fresh:
            kind, cmp_ = classify(x, old_rows)
            items[f"kf:{k}"] = {"id": f"kf:{k}", **x, "kind": kind, **({"compare": cmp_} if cmp_ else {}),
                                "bulk": bulk, "url": DATASET, "firstSeen": stamp}
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    vehicles = sorted((v for v in items.values() if (v.get("registered") or v["firstSeen"][:10]) >= keep_from),
                      key=lambda v: (v.get("registered") or "", v["id"]), reverse=True)
    for v in vehicles:
        v["isNew"] = v["id"] not in prev_items
    if bulk:
        check["note"] = f"새 행 {len(fresh)}개 — 자료 일괄 갱신으로 보고 모두 참고로만"
    return {"schema": SCHEMA, "generatedAt": stamp, "status": "complete", "checks": [check], "vehicles": vehicles[:300],
            "seenKeys": sorted(seen | {k for k, _ in beat}), "baselineSince": prev.get("baselineSince") or stamp,
            "bulk": bulk, "rules": RULES, "dataset": DATASET, "confirmedScoops": 0}


RULES = ["에너지공단 자동차 표시연비 목록(공공데이터포털)에 처음 올라온 출입처 브랜드 행만. 첫 실행은 기준선.",
         "'새 모델명'은 같은 업체에 처음 보는 모델명(새 차종·새 파워트레인·새 트림 이름), '주행거리 변화'는 전기차 1회 충전 주행거리가 같은 모델명 이전 행과 다른 것.",
         "연비 신고는 출시 확정이 아니다. 출시 시점·가격은 회사 확인. 조회 실패·활용신청 전은 0건이 아니라 미확인."]


FUEL_EVERY_HOURS = 18


def fuel_is_fresh(previous, now):
    """연비 목록을 이 시간 안에 정상으로 받았으면 True — 낮 실행(무상점검 게시판용)에서 연비 API를 다시 부르지 않는다."""
    if not isinstance(previous, dict) or not previous.get("fuelAt") or not isinstance(previous.get("vehicles"), list):
        return False
    fuel_check = next((c for c in previous.get("checks", []) if c.get("source") == SOURCE), {})
    if fuel_check.get("status") != "ok":
        return False
    try:
        age = (now - dt.datetime.fromisoformat(str(previous["fuelAt"]))).total_seconds() / 3600
    except (TypeError, ValueError):
        return False
    return 0 <= age < FUEL_EVERY_HOURS


def resolve_keys(env):
    """Every configured data.go.kr account key, in order (several accounts may exist; the dataset may be approved on only one)."""
    out, seen = [], set()
    # KR_FUEL_API_KEY: 연비 자료만 다른 공공데이터포털 계정에서 승인받았을 때(다른 감시의 키는 건드리지 않음)
    for name in ("KR_FUEL_API_KEY", "DATA_GO_KR_KEY", "CUSTOMS_API_KEY", "G2B_API_KEY"):
        v = str(env.get(name) or "").strip()
        if v:
            v = unquote(v) if re.search(r"%[0-9A-Fa-f]{2}", v) else v
            if v not in seen:
                seen.add(v)
                out.append((v, name))
    return out


def run_any(keys, **kw):
    """Try each key until one is not refused for this dataset. Returns (doc, key name, refused names)."""
    refused = []
    for key, name in keys:
        doc = run(key, **kw)
        if doc["status"] != "unset":
            return doc, name, refused
        refused.append(name)
    return (doc if keys else run("", **kw)), None, refused


# 12-18 첫 실제 실행: 국립전파연구원 robots.txt가 요청 간격(Crawl-delay) 86400초 — 하루 한 번만 부르라는 뜻이라 쪽을 넘겨 읽을 수 없다.
# 수집기(kr_radio_cert.py)는 그 규칙을 보고 읽지 않았다. 규칙이 바뀌거나 쪽 넘김 없는 공개 경로(인증 목록 파일·API)가 생길 때까지 끈다.
RADIO_ON = False


def build(previous, now, keys, *, get=None, session=None, sleep=time.sleep, us_get=None, tsbs=None, invs=None, radio=False):
    """한 번 실행의 저장 문서. 돌려줌: (doc, {keyName, refused, fuelFailed, free, radio}).
    연비 목록과 무상점검·수리 게시판(kr_free_repair.py)은 따로 읽는다 — 한쪽이 실패해도 다른 쪽은 저장한다.
    radio=True면 국립전파연구원 전파인증 새 목록·처분 목록(kr_radio_cert.py, 12-18)도 읽어 radioCerts 구역에 싣는다(정기 실행은 RADIO_ON — 지금 꺼 둠)."""
    import kr_free_repair
    stamp = now.isoformat(timespec="seconds")
    prev = previous if isinstance(previous, dict) else None
    if fuel_is_fresh(prev, now):
        # 연비 쪽은 아침 결과 그대로([신규] 표시도 그대로 — 다시 받지 않았으니 '직전 수집 뒤 새 신고'가 바뀌지 않았다)
        doc, key_name, refused = dict(prev, generatedAt=stamp, status="complete"), "건너뜀(연비 목록은 오늘 받음)", []
        doc["checks"] = [c for c in prev.get("checks", []) if c.get("source") == SOURCE][:1]
    else:
        doc, key_name, refused = run_any(keys, now=now, previous=prev, get=get, sleep=sleep)
        doc["fuelAt"] = stamp if doc["status"] == "complete" else (prev or {}).get("fuelAt")
    if refused:
        doc["checks"][0]["keysRefused"] = refused  # 이름만(값 없음)
    if session is None:
        import requests
        session = requests.Session()
    free, fcheck = kr_free_repair.collect((prev or {}).get("freeRepair"), now, session, sleep=sleep)
    if free:
        # 출입처 공지 ↔ 미국 NHTSA 리콜(같은 차종·연식·부품 낱말) 자동 대조(free_repair_us.py, 11-22) — 결과에 따라 등급을 다시 매긴다
        import free_repair_us
        fcheck["us"] = free_repair_us.link(free.get("items") or [], us_get or session.get, now, sleep=sleep)
        # 미국 제조사 통신(서비스 캠페인·보증 연장, us-recalls 저장소 120일)과도 맞춘다 — 조회 없이 저장소끼리
        if tsbs is not None:
            fcheck["us"]["tsbLinked"] = free_repair_us.link_tsbs(free.get("items") or [], tsbs)
        # 12-12: 미국 결함조사(ODI, us-recalls 저장소 120일)도 — 4902 혼다 스타터 무상수리 ↔ EA26007 재시동 안 됨 조사가 안 이어졌다
        if invs is not None:
            fcheck["us"]["invLinked"] = free_repair_us.link_investigations(free.get("items") or [], invs)
        for x in free.get("items") or []:
            x["tier"], x["why"] = kr_free_repair.classify(x)
        doc["freeRepair"] = free
    doc["checks"] = [doc["checks"][0], fcheck]
    certs, ccheck = None, None
    if radio:
        import kr_radio_cert
        certs, ccheck = kr_radio_cert.collect((prev or {}).get("radioCerts"), now, session, sleep=sleep)
        doc["checks"].append(ccheck)
    if certs:
        doc["radioCerts"] = certs
    elif (prev or {}).get("radioCerts"):
        doc["radioCerts"] = prev["radioCerts"]          # 이번에 안 읽었으면(낮 실행 끔 등) 직전 구역 그대로
    fuel_failed = doc["status"] == "failed" and bool(prev)
    if fuel_failed:
        # 연비 목록만 실패: 연비 쪽은 이전 결과 그대로 두고(0건 아님) 무상점검 구역과 실패 표시만 새로 저장한다
        doc = {**prev, "generatedAt": stamp, "status": "partial", "checks": doc["checks"], **({"freeRepair": doc["freeRepair"]} if doc.get("freeRepair") else {}),
               **({"radioCerts": doc["radioCerts"]} if doc.get("radioCerts") else {})}
    elif doc["status"] == "complete" and fcheck["status"] != "ok" and (fcheck.get("error") or not fcheck.get("pending")):
        doc["status"] = "partial"   # 상세 읽기 대기뿐인 '일부'는 실패가 아니다(다음 실행이 이어 읽음)
    elif doc["status"] == "complete" and ccheck and (ccheck["status"] == "failed" or ccheck.get("error") or ccheck.get("truncated")):
        doc["status"] = "partial"   # 전파인증 목록 실패·한도에 걸린 쪽은 미확인(호출 제한으로 멈춘 것은 다음 실행이 이어 읽음)
    return doc, {"keyName": key_name, "refused": refused, "fuelFailed": fuel_failed, "free": free, "radio": ccheck}


def fuel_log_line(doc, info):
    """연비 목록 한 줄 요약(::notice). 12-23: 12-23 06:10 KST 실행은 연비 목록 연결 오류로 앞 결과를 그대로 두었는데(build의 fuel_failed)
    로그가 '전체 None행 · 출입처 None행 · 새 신고 {'새 모델명': 267, …}'로 나와, 앞 실행의 [신규] 표시를 이번에 새로 잡은 신고처럼 읽혔다."""
    c = doc["checks"][0]
    refused_note = f" (거부: {info['refused']})" if info["refused"] else ""
    head = f"::notice title=kr-fuel::상태 {doc['status']} · 키 {info['keyName'] or '없음'}{refused_note} · "
    tail = f"{' · ' + c['error'] if c.get('error') else ''}{' · ' + c['recovered'] if c.get('recovered') else ''}"
    if info.get("fuelFailed"):
        return head + "연비 목록 못 읽음 — 저장본의 연비 쪽은 앞 실행 결과 그대로(새 신고 표시도 앞 실행 것)" + tail
    kinds = {}
    for v in doc.get("vehicles", []):
        if v.get("isNew"):
            kinds[v["kind"]] = kinds.get(v["kind"], 0) + 1
    new = "·".join(f"{k} {n}" for k, n in kinds.items()) or "0"
    return (head + f"전체 {c.get('rows')}행 · 출입처 {c.get('beatRows')}행 · 새 신고 {new}"
            f"{' · 일괄 갱신' if doc.get('bulk') else ''}" + tail)


def main():
    import private_store
    now = dt.datetime.now(KST)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    keys = resolve_keys(os.environ)
    previous = None
    if token:
        try:
            previous = private_store.get("kr-fuel", token)
        except private_store.StoreError as e:
            print(f"::warning title=kr-fuel-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    tsbs = invs = None
    if token:
        try:   # 미국 제조사 통신·결함조사(us_recall_watch.py가 저장) — 무상수리 공지와 맞추는 데만 쓴다
            us_doc = private_store.get("us-recalls", token) or {}
            tsbs = (us_doc.get("tsbs") or {}).get("items") or []
            invs = us_doc.get("investigations") or []
        except private_store.StoreError as e:
            print(f"::warning title=kr-fuel-tsbs::미국 제조사 통신 저장소 조회 실패({e}) — 이번 실행은 통신 대조 안 함")
    doc, info = build(previous, now, keys, tsbs=tsbs, invs=invs, radio=RADIO_ON)
    fcheck = doc["checks"][1]
    fitems = (info["free"] or {}).get("items", [])
    print(f"::notice title=kr-free-repair::무상점검·수리 게시판 상태 {fcheck['status']} · 목록 {fcheck.get('pages', 0)}쪽 {fcheck.get('returned', 0)}건(전체 {fcheck.get('total')}) · "
          f"새 글 {fcheck.get('newPosts', 0)}(출입처 {fcheck.get('newBeat', 0)}) · 상세 {fcheck.get('detailsRead', 0)} · 읽기 대기 {fcheck.get('pending', 0)} · "
          f"저장 {len(fitems)}건(A {sum(1 for x in fitems if x.get('tier') == 'A')}·B {sum(1 for x in fitems if x.get('tier') == 'B')})"
          f"{' · 미국 리콜 대조 조회 {calls}번(공지 {checked}건 · 맞음 {linked}건 · 실패 {failed} · 다음 실행 {waiting})'.format(**fcheck['us']) if fcheck.get('us') else ''}"
          f"{' · 제조사 통신 맞음 공지 ' + str(fcheck['us']['tsbLinked']) + '건' if 'tsbLinked' in (fcheck.get('us') or {}) else ''}"
          f"{' · ' + fcheck['robots'] if fcheck.get('robots') else ''}{' · ' + fcheck['note'] if fcheck.get('note') else ''}{' · ' + fcheck['error'] if fcheck.get('error') else ''}")
    rc = info.get("radio")
    if rc:
        print(f"::notice title=kr-radio-cert::전파인증 상태 {rc['status']} · 새 목록 {rc.get('pages', 0)}쪽 {rc.get('rows', 0)}건(처음 본 {rc.get('newRows', 0)}) · "
              f"출입처 새 인증 {rc.get('newBeat', 0)} · 처분 목록 {rc.get('dispRows', 0)}건(처음 본 {rc.get('newDisp', 0)}, 출입처 {rc.get('newBeatDisp', 0)})"
              f"{' · 멈춤: ' + rc['stop'] if rc.get('stop') else ''}{' · ⚠ 쪽 한도 — 그 아래 새 인증 못 읽음' if rc.get('truncated') else ''}"
              f"{' · 호출 제한 ' + rc['throttled'] if rc.get('throttled') else ''}{' · ' + rc['robots'] if rc.get('robots') else ''}"
              f"{' · ' + rc['error'] if rc.get('error') else ''}{' · ' + rc['dispError'] if rc.get('dispError') else ''}")
    print(fuel_log_line(doc, info))
    if not token:
        print("::warning title=kr-fuel-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    status = private_store.put("kr-fuel", doc, token)
    print(f"::notice title=kr-fuel-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)
    if info["fuelFailed"]:
        sys.exit("연비 목록 조회 실패 — 연비는 이전 결과 유지(0건 아님), 무상점검 구역은 저장함")


if __name__ == "__main__":
    main()
