"""나라장터 부정당제재(입찰참가자격 제한) 감시 — 출입처 사업자번호로 평일 하루 한 번 조회(11-29).

기자가 공공데이터포털 15129466(조달청_나라장터 사용자정보 서비스)을 활용신청했고, 11-29 첫 확인 실행(#1221)에서
G2B_API_KEY가 승인돼 있었다(60곳 조회, 지금 유효한 제재 0곳). getUnptRsttCorpInfo02는 사업자등록번호(inqryDiv=1,
bizno)로 '조회 시점에 유효한' 제재만 준다 — 끝난·취소된 제재 이력은 없다. 그래서 이 감시는 매일 같은 회사를 다시
불러 줄이 생기고 바뀌고 사라지는 것을 잡는다.

- 대상: scoop_scout.DIRECT_BEAT_COMPANIES(기자가 정한 출입처, 협회 제외) + 관련 기업(효성중공업·일진전기·세아씨엠, C).
  사업자번호는 DART 회사 기본정보(company.json bizr_no) — corp_code는 dart_corp_codes.json, 거기 없는 비상장 출입처는
  DART 회사 목록(corpCode.xml)에서 법인 이름이 정확히 하나로 맞을 때만(30일마다 다시 확인). 같은 법인(아우디·폭스바겐
  = 폭스바겐그룹코리아)은 한 번만 부른다.
- 응답 칸 이름을 문서로 확인하지 못했다(첫 확인 실행 때 줄 0). 칸을 고정하지 않고 받은 줄을 그대로 저장한다.
  줄 지문 = 칸 전체. 새 지문이 앞 줄과 칸 2개 이하만 다르면 '바뀜'(종료일 연장·단축 등), 아니면 '새 제재'.
- 사라진 줄은 두 번 연속(정상 조회에서) 안 보일 때만 알린다 — 한 번은 제공기관 응답 흔들림일 수 있다.
  종료일로 보이는 칸(End·종료·만료)이 오늘보다 앞이면 기간 끝남(C), 아니면 '종료일 전에 빠짐'(B: 효력정지
  가처분 인용·처분 취소·정정 가능성).
- 회사마다 첫 정상 조회는 기준선(이미 걸린 제재는 알림 없이 목록에만).
- 결과는 기자 전용 저장소로만. 공개 로그에는 개수·칸 이름만(회사 이름·사업자번호·제재 내용 없음).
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from g2b_sanction_probe import API, bizno_of, call, keys_from  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "procurement_sanctions/v1"
SOURCE = "조달청 나라장터 사용자정보 서비스 — 부정당제재업체(공공데이터포털 15129466)"
SITE = "https://www.g2b.go.kr"
PAUSE = 1.0                      # 12-17: 0.4초 → 1초(조달청 API가 호출 6번에 한 번꼴 연결을 끊었다)
RETRY_PAUSE = 3.0
SECOND_WAIT = 30.0               # 첫 차례에서 일시 오류가 난 곳은 모두 끝난 뒤 이만큼 쉬고 한 번 더
SECOND_PAUSE = 2.0
# 12-17 첫 실행: 간격 1초에서도 첫 차례 49곳 중 10곳이 끊기고 둘째 차례(30초 뒤)에 6곳만 회복 — 호출마다 끊길 확률이 있는 꼴이라
# 남은 곳은 한 차례 더(60초 뒤). 차례마다 쉬는 시간
SECOND_ROUNDS = (SECOND_WAIT, 60.0)
# 12-17 오후: 조달청 API가 느려져 응답 없이 20초 시간 초과가 이어지자 둘째·셋째 차례까지 더해 작업 상한(15분)에 걸려 취소됐다(저장 없음).
# 한 번 부를 때 12초까지만 기다리고(관문이 10초쯤 연결을 끊는다 — 탐침), 실행 전체에 시간 상한을 둔다
CALL_TIMEOUT = 12
RUN_BUDGET = 9 * 60              # 이 시간을 넘기면 남은 회사는 '시간 상한 — 다음 실행'(미확인)으로 두고 저장한다
ROUND_BUDGET = 7 * 60            # 다시 묻기 차례는 이 시간 안에서만 시작한다
# 12-23 11:20 실행: 조달청 API에 아예 닿지 않아 첫 19곳이 ConnectTimeout(회사마다 12초씩 두 번)으로 끝나고 남은 31곳은 시간 상한 —
# 9분을 다 쓰고 실패했다. 정상 조회가 한 곳도 없이 이만큼 연달아 연결 오류면 원천 장애로 보고 남은 곳은 부르지 않는다
# (평소 연결 오류는 호출 6번에 한 번꼴이라 정상 없이 6번 연달아 나올 일은 드물다)
OUTAGE_STOP = 6
SLOW_CALL = 10.0                 # 로그에 '10초 넘은 곳'으로 세는 회사당 시간
OUTAGE_STATUS = "조달청 접속 불가 — 다음 실행"
REFRESH_DAYS = 30
EVENT_DAYS = 60
GONE_KEEP_DAYS = 400
HOLD_RUNS = 2
NEAR_FIELDS = 2
RELATED = ("효성중공업", "일진전기", "세아씨엠")
# 출입처 이름 → dart_corp_codes.json 열쇠(같은 법인의 다른 표기만)
CODE_KEY = {"현대차": "현대자동차", "한국타이어": "한국타이어앤테크놀로지", "LS일렉트릭": "엘에스일렉트릭", "LS지주": "LS",
            "S-OIL": "S-Oil", "태광": "태광산업"}
# dart_corp_codes.json에 없는 출입처 → DART 회사 목록의 법인 이름 후보(앞에서부터; 정확히 하나로 맞거나, 같은 이름이 여럿이면
# 상장 법인이 하나일 때만 쓴다 — 11-29 첫 실행: 디엘케미칼·동성케미칼을 못 정했다. DART 법인 이름은 'DL케미칼'·'동성케미컬'
# — governance_watch.DART_SPELLINGS와 같다)
LEGAL = {"BMW코리아": ("비엠더블유코리아",), "아우디코리아": ("폭스바겐그룹코리아",), "폭스바겐코리아": ("폭스바겐그룹코리아",),
         "DL케미칼": ("디엘케미칼", "DL케미칼"), "동성케미칼": ("동성케미컬", "동성케미칼"), "세아씨엠": ("세아씨엠",)}
REJECTED = re.compile(r"(?:code|resultCode) \d+|HTTP 40[13]")
# 12-12: 12-11 20:00 UTC 실행이 49곳 중 3곳 SSLError로 partial — SSLError는 다시 묻는 목록에 없어 한 번도 다시 안 물었다.
# 서버 쪽 일시 오류(HTTP 502·503·504)도 같이 한 번 더 묻는다(열쇠 거절 'HTTP 401·403'은 그대로 다음 열쇠로)
TRANSIENT = ("ReadTimeout", "ConnectTimeout", "ConnectionError", "Timeout", "ChunkedEncodingError", "SSLError", "HTTP 502", "HTTP 503", "HTTP 504")
END_KEY = re.compile(r"end|종료|만료", re.I)
DATE = re.compile(r"(20\d\d)[-./]?(\d\d)[-./]?(\d\d)")


def now_kst():
    return dt.datetime.now(KST).replace(microsecond=0)


def beat_targets(direct=None):
    """[(출입처 이름, 관련 기업 여부)] — 협회·진흥회는 뺀다(입찰 참가 회사가 아니다)."""
    if direct is None:
        from scoop_scout import DIRECT_BEAT_COMPANIES as direct
    names = sorted(n for n in direct if not re.search(r"(?:협회|진흥회)$", n))
    return [(n, False) for n in names] + [(n, True) for n in RELATED if n not in names]


def clean(row):
    return {str(k)[:40]: str(v).strip()[:300] for k, v in list(row.items())[:40] if v is not None and str(v).strip() != ""}


def fingerprint(row):
    return hashlib.sha1(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def date_of(value):
    m = DATE.search(str(value or ""))
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None


def end_date(row):
    """종료일로 보이는 칸의 날짜. 칸 이름에 End·종료·만료가 있으면 그것, 없으면 'A~B' 꼴 값의 B."""
    for k, v in row.items():
        if END_KEY.search(k) and date_of(v):
            return date_of(v)
    for v in row.values():
        parts = re.split(r"\s*[~∼]\s*", str(v))
        if len(parts) == 2 and date_of(parts[0]) and date_of(parts[1]):
            return date_of(parts[1])
    return None


def diff(a, b):
    keys = sorted(set(a) | set(b))
    return [k for k in keys if a.get(k) != b.get(k)]


def summary(row, bizno=None, n=10):
    """칸=값 몇 개(이름·기관 칸 먼저, 날짜 칸, 나머지). 사업자번호 값은 뺀다."""
    def rank(k):
        return 0 if re.search(r"nm$|명$", k, re.I) else 1 if re.search(r"dt$|date|일자|일$", k, re.I) else 2
    keys = sorted((k for k, v in row.items() if not (bizno and re.sub(r"\D", "", v) == bizno)), key=lambda k: (rank(k), k))
    shown = [f"{k}={row[k][:60]}" for k in keys[:n]]
    return " · ".join(shown) + (f" 외 {len(keys) - n}칸" if len(keys) > n else "")


def load_codes(path=ROOT / "dart_corp_codes.json"):
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("companies") or {}
    except (OSError, ValueError):
        return {}


def registry_codes(dart_key, names, *, fetch=None):
    """DART corpCode.xml에서 법인 이름이 맞는 corp_code. 반환 (found {이름: code|None}, why {이름: 까닭}). 실패는 예외.
    하나로 맞으면 그것, 같은 이름이 여럿이면 상장 법인(종목코드 있음)이 정확히 하나일 때 그것, 아니면 못 정함."""
    import io
    import xml.etree.ElementTree as ET
    import zipfile
    from collections import defaultdict
    import dart_corp_registry as reg
    payload = (fetch or reg.official_bytes)(dart_key)
    if not isinstance(payload, (bytes, bytearray)) or not zipfile.is_zipfile(io.BytesIO(payload)):
        raise ValueError("not_official_registry_zip")
    want = {reg.issuer_name(n): n for n in names}
    hits, count = defaultdict(set), 0
    with zipfile.ZipFile(io.BytesIO(payload)) as bundle:
        members = [m for m in bundle.infolist() if m.filename.upper().endswith(".XML") and not m.is_dir()]
        if len(members) != 1 or members[0].file_size > reg.MAX_XML:
            raise ValueError("unexpected_registry_xml_layout")
        with bundle.open(members[0]) as stream:
            for _, el in ET.iterparse(stream, events=("end",)):   # ElementTree는 외부 참조를 풀지 않는다
                if el.tag != "list":
                    continue
                count += 1
                if count > reg.MAX_COMPANIES:
                    raise ValueError("unexpected_registry_company_count")
                n = want.get(reg.issuer_name(el.findtext("corp_name") or ""))
                code = (el.findtext("corp_code") or "").strip()
                if n and reg.CODE.fullmatch(code):
                    hits[n].add((code, (el.findtext("stock_code") or "").strip()))
                el.clear()
    if count < 1000:
        raise ValueError("incomplete_registry")
    found, why = {}, {}
    for n in names:
        xs = sorted(hits.get(n) or ())
        listed = [c for c, stock in xs if stock]
        if len(xs) == 1:
            found[n] = xs[0][0]
        elif len(xs) > 1 and len(listed) == 1:
            found[n], why[n] = listed[0], f"같은 이름 {len(xs)}곳 중 상장 법인"
        else:
            found[n], why[n] = None, "이름 없음" if not xs else f"같은 이름 {len(xs)}곳(상장 {len(listed)}곳)"
    return found, why


def call_once_more(key, bizno, *, get, sleep):
    st, items = call(key, bizno, get=get, timeout=CALL_TIMEOUT)
    if st in TRANSIENT:
        sleep(RETRY_PAUSE)
        st, items = call(key, bizno, get=get, timeout=CALL_TIMEOUT)
    return st, items


def run(now, previous=None, env=None, *, get=None, sleep=time.sleep, direct=None, codes=None, fetch_registry=None, clock=time.monotonic):
    env = os.environ if env is None else env
    if get is None:
        import requests
        get = requests.get
    prev = previous if isinstance(previous, dict) and previous.get("schema") == SCHEMA else {}
    stamp = now.isoformat(timespec="seconds")
    today = now.date().isoformat()
    stale = (now - dt.timedelta(days=REFRESH_DAYS)).date().isoformat()
    dart_key = str(env.get("DART_API_KEY") or "").strip()
    keys = keys_from(env)
    codes = load_codes() if codes is None else codes
    targets = beat_targets(direct)

    # 1) 비상장 출입처 corp_code(30일마다 DART 회사 목록에서 다시)
    reg = dict(prev.get("registry") or {})
    want = sorted({x for n, _ in targets if n in LEGAL and CODE_KEY.get(n, n) not in codes for x in LEGAL[n]})
    reg_err = None
    if want and dart_key and (str(reg.get("at") or "") < stale or any(w not in (reg.get("found") or {}) for w in want)):
        try:
            got, why = registry_codes(dart_key, want, fetch=fetch_registry)
            reg = {"at": today, "found": got, "why": why}
        except Exception as e:  # noqa: BLE001 — 실패하면 지난 값을 쓰고 다음 실행에 다시
            reg_err = f"DART 회사 목록 {type(e).__name__}"[:80]
    found = reg.get("found") or {}
    why = reg.get("why") or {}

    # 2) 대상 법인(같은 corp_code는 하나로)
    ents = {}
    for name, related in targets:
        c = (codes.get(CODE_KEY.get(name, name)) or {}).get("corp_code")
        legal = next((x for x in LEGAL.get(name, ()) if found.get(x)), None) if not c else None
        c = c or (found.get(legal) if legal else None)
        k = c or f"name:{name}"
        e = ents.setdefault(k, {"name": name, "names": [], "corpCode": c, "related": related})
        e["names"].append(name)
        e["related"] = e["related"] and related
        if legal:
            e["legal"] = legal
    for e in ents.values():
        if len(e["names"]) > 1:
            e["name"] = "·".join(e["names"]) + (f"({e['legal']})" if e.get("legal") else "")

    # 3) 사업자번호(30일마다 DART에서 다시, 실패하면 지난 값)
    biz = dict(prev.get("bizno") or {})
    biz_calls = 0
    for e in ents.values():
        c = e["corpCode"]
        if not c or not dart_key:
            continue
        old = biz.get(c) or {}
        if old.get("no") and str(old.get("at") or "") >= stale:
            continue
        b = bizno_of(dart_key, c, get=get)
        biz_calls += 1
        sleep(PAUSE)
        if b:
            biz[c] = {"no": b, "at": today}

    # 4) 제재 조회 — 승인된 열쇠는 첫 번째 정상 응답으로 고른다
    prevc = {c.get("name"): c for c in prev.get("companies") or [] if isinstance(c, dict)}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict) and str(e.get("detectedAt") or "") >= (now - dt.timedelta(days=EVENT_DAYS)).isoformat()]
    counts = {"targets": len(ents), "bizno": 0, "calls": 0, "ok": 0, "rows": 0, "withRows": 0, "new": 0, "changed": 0, "gone": 0, "held": 0,
              "bizCalls": biz_calls, "errors": {}}
    fields = set(prev.get("fields") or [])
    key, key_name, key_status = None, None, {}
    out = []
    def apply(e, rec, b, st, items):
        """한 회사의 조회 결과를 반영(정상이면 True). 실패 상태는 둘째 차례가 끝난 뒤 센다."""
        attempted.append(rec)
        rec["status"] = st
        if st != "ok":
            return False
        counts["ok"] += 1
        baseline = not rec["checkedAt"]
        rec["checkedAt"] = stamp
        rec["since"] = rec["since"] or stamp
        cur = {}
        for x in items:
            row = clean(x)
            fields.update(row)
            cur[fingerprint(row)] = row
        before = {r["fp"]: r for r in rec["rows"] if isinstance(r, dict) and r.get("fp")}
        missing = [r for f, r in before.items() if f not in cur]
        rows = []
        tier_new = "C" if e["related"] else "A"
        tier_more = "C" if e["related"] else "B"
        who = e["name"]
        for f, row in cur.items():
            if f in before:
                rows.append({**before[f], "lastSeen": stamp, "missing": 0})
                continue
            near = sorted(((len(diff(m["row"], row)), i) for i, m in enumerate(missing) if set(m["row"]) == set(row)), key=lambda t: t[0])
            if near and near[0][0] <= NEAR_FIELDS and not baseline:
                m = missing.pop(near[0][1])
                ch = diff(m["row"], row)
                rows.append({"fp": f, "row": row, "firstSeen": m.get("firstSeen") or stamp, "lastSeen": stamp, "changedAt": stamp, "missing": 0,
                             "changes": [[k, m["row"].get(k), row.get(k)] for k in ch]})
                counts["changed"] += 1
                events.append({"id": f"unptchg:{b}:{f}", "tier": tier_more, "kind": "부정당제재 내용 바뀜", "company": who, "related": e["related"],
                               "detectedAt": stamp, "url": SITE, "agency": agency_of(row),
                               "text": f"나라장터 부정당제재 줄 바뀜 — {who}: " + " · ".join(f"{k} {m['row'].get(k, '(없음)')}→{row.get(k, '(없음)')}" for k in ch)
                                       + f" (지금 줄: {summary(row, b)})"})
                continue
            rows.append({"fp": f, "row": row, "firstSeen": stamp, "lastSeen": stamp, "missing": 0, **({"baseline": True} if baseline else {})})
            if not baseline:
                counts["new"] += 1
                events.append({"id": f"unpt:{b}:{f}", "tier": tier_new, "kind": "나라장터 부정당제재", "company": who, "related": e["related"],
                               "detectedAt": stamp, "url": SITE, "agency": agency_of(row), "end": end_date(row),
                               "text": f"나라장터 부정당제재(입찰참가자격 제한) 새 줄 — {who}{'(관련 기업)' if e['related'] else ''}: {summary(row, b)}"})
        for m in missing:
            n = int(m.get("missing") or 0) + 1
            if n < HOLD_RUNS:
                rows.append({**m, "missing": n})
                counts["held"] += 1
                continue
            end = end_date(m["row"])
            over = bool(end and end < today)
            counts["gone"] += 1
            rec["gone"].append({**m, "goneAt": stamp, "end": end, "expired": over})
            note = (f"종료일 {end}이 지나 목록에서 빠짐(기간 끝남)" if over else
                    f"종료일 {end} 전에 목록에서 빠짐 — 효력정지 가처분 인용·처분 취소·정정 가능성(나라장터·제재 기관 확인)" if end else
                    "목록에서 빠짐 — 종료일 칸을 못 찾음(기간 끝남인지 취소인지 나라장터·제재 기관 확인)")
            events.append({"id": f"unptgone:{b}:{m['fp']}", "tier": "C" if over or e["related"] else "B", "kind": "부정당제재 줄 사라짐", "company": who,
                           "related": e["related"], "detectedAt": stamp, "url": SITE, "agency": agency_of(m["row"]), "end": end,
                           "text": f"나라장터 부정당제재 줄 사라짐 — {who}: {note} (두 번 연속 조회에 없음; 마지막 줄: {summary(m['row'], b)})"})
        rec["rows"] = rows
        if cur:
            counts["withRows"] += 1
            counts["rows"] += len(cur)
        return True

    retry_later, attempted = [], []
    started = clock()
    run_out, outage = 0, False
    spent = []      # 첫 차례 회사마다 걸린 시간(다시 묻기 3초 포함)

    # 12-22: 12-18부터 매 실행 같은 2곳(폭스바겐그룹코리아·현대위아)이 30초·60초 뒤 다시 묻기까지 ConnectionError로 남았다.
    # 이름순으로 늘 같은 차례에 불려 '그 회사 문제'인지 '그 차례(호출이 쌓인 뒤) 문제'인지 갈리지 않으므로, 지난 실행에서 일시 오류로
    # 끝난 곳을 이번엔 맨 앞에(호출이 쌓이기 전) 묻고, 연속 실패 횟수를 남긴다
    def failed_before(x):
        return str((prevc.get(x["name"]) or {}).get("status") or "") in TRANSIENT
    for e in sorted(ents.values(), key=lambda x: (not failed_before(x), x["related"], x["name"])):
        old = prevc.get(e["name"]) or {}
        b = (biz.get(e["corpCode"]) or {}).get("no") if e["corpCode"] else None
        rec = {**e, "bizno": b, "rows": list(old.get("rows") or []), "gone": [g for g in old.get("gone") or [] if str(g.get("goneAt") or "") >= (now - dt.timedelta(days=GONE_KEEP_DAYS)).isoformat()],
               "checkedAt": old.get("checkedAt"), "since": old.get("since")}
        out.append(rec)
        if not e["corpCode"]:
            n0 = e["names"][0]
            reasons = "; ".join(f"{x} {why.get(x) or '미확인'}" for x in LEGAL.get(n0, ()))
            rec["status"] = f"DART 법인 못 찾음({reasons})" if n0 in LEGAL else "corp_code 없음"
            continue
        if not b:
            rec["status"] = "사업자번호 없음" if dart_key else "DART 열쇠 없음"
            continue
        counts["bizno"] += 1
        if outage:
            rec["status"] = OUTAGE_STATUS
            counts["outageSkipped"] = counts.get("outageSkipped", 0) + 1
            attempted.append(rec)
            continue
        if clock() - started > RUN_BUDGET:
            rec["status"] = "시간 상한 — 다음 실행"
            counts["overBudget"] = counts.get("overBudget", 0) + 1
            attempted.append(rec)
            continue
        if key is None:
            st, items = None, []
            for name, k in keys:
                if name in key_status:
                    continue
                st, items = call_once_more(k, b, get=get, sleep=sleep)
                counts["calls"] += 1
                sleep(PAUSE)
                if st == "ok":
                    key, key_name = k, name
                    break
                if REJECTED.match(st):     # 승인 전·거절된 열쇠 — 다음 이름의 열쇠로
                    key_status[name] = st
                    st = None
                    continue
                break                      # 시간 초과 등 — 이 회사는 미확인, 다음 회사에서 열쇠를 다시 고른다
            if st is None:
                rec["status"] = "열쇠 승인 안 됨" if keys else "열쇠 없음"
                continue
        else:
            t0 = clock()
            st, items = call_once_more(key, b, get=get, sleep=sleep)
            spent.append(clock() - t0)
            counts["calls"] += 1
            sleep(PAUSE)
        if not apply(e, rec, b, st, items) and st in TRANSIENT:
            retry_later.append((e, rec, b))
        run_out = run_out + 1 if st in TRANSIENT and not counts["ok"] else 0
        if run_out >= OUTAGE_STOP:
            outage = True
            counts["outageAfter"] = run_out

    # 12-23 14:42 실행: 첫 차례에 6분 넘게 걸려 다시 묻기(7분 안에서만 시작)를 못 하고 10곳이 미확인으로 남았다 — 어디서 시간이
    # 드는지(응답이 느린지, 연결 오류 다시 묻기인지) 보이게 첫 차례 시간과 회사당 최장·10초 넘은 곳 수를 로그에 남긴다
    counts["firstPassSecs"] = round(clock() - started)
    if spent:
        counts["callMaxSecs"] = round(max(spent), 1)
        counts["slowCalls"] = sum(1 for x in spent if x >= SLOW_CALL)
    # 12-17: 12-12부터 같은 8곳이 매 실행 ConnectionError(호출 6번에 한 번꼴 — 다시 묻기 3초 뒤도 실패). 조달청 API가 잠깐씩 연결을
    # 끊는 것으로 보고, 한 번에 몰아 묻지 않게 간격을 늘리고 실패한 곳은 모두 끝난 뒤 SECOND_WAIT초 쉬었다가 한 번 더 묻는다
    for wait in SECOND_ROUNDS:
        if outage or not (retry_later and key) or clock() - started + wait > ROUND_BUDGET:
            break
        sleep(wait)
        left = []
        for i, (e, rec, b) in enumerate(retry_later):
            if clock() - started > RUN_BUDGET:
                left += retry_later[i:]
                break
            st, items = call(key, b, get=get, timeout=CALL_TIMEOUT)
            counts["calls"] += 1
            counts["secondPass"] = counts.get("secondPass", 0) + 1
            sleep(SECOND_PAUSE)
            if apply(e, rec, b, st, items):
                counts["recovered"] = counts.get("recovered", 0) + 1
            elif st in TRANSIENT:
                left.append((e, rec, b))
        retry_later = left
    for rec in {id(r): r for r in attempted}.values():      # API를 부른 곳만 — 마지막 상태로 센다
        if rec["status"] != "ok":
            counts["errors"][rec["status"]] = counts["errors"].get(rec["status"], 0) + 1
        old = prevc.get(rec["name"]) or {}
        if str(old.get("status") or "") in TRANSIENT:
            counts["priorFailed"] = counts.get("priorFailed", 0) + 1
            counts["priorRecovered"] = counts.get("priorRecovered", 0) + (rec["status"] == "ok")
        if rec["status"] in TRANSIENT:
            rec["failStreak"] = int(old.get("failStreak") or (1 if str(old.get("status") or "") in TRANSIENT else 0)) + 1
        else:
            rec.pop("failStreak", None)
    checked = [r for r in out if r.get("bizno")]
    # 12-23: 수집 상태가 원천 전체를 '5회 연속 실패, 12-18부터'로 셌지만 못 읽은 곳은 실행마다 달랐다(12-23 동국씨엠·르노코리아는
    # 12-22까지 정상). 한 회사가 연달아 실패한 가장 긴 횟수를 남겨, 특정 회사가 막힌 것인지 호출마다 끊기는 것인지 보이게 한다
    streaks = [int(r.get("failStreak") or 0) for r in out if r.get("status") in TRANSIENT]
    company_streak = max(streaks) if streaks else 0
    if not keys or not checked and not dart_key:
        status = "unset"
    elif not counts["ok"]:
        status = "failed"
    else:
        status = "partial" if counts["ok"] < len(checked) else "ok"
    checks = [{"source": SOURCE, "status": status, "returned": counts["rows"], "calls": counts["calls"], "ok": counts["ok"], "of": len(checked),
               **({"keyName": key_name} if key_name else {}), **({"keyStatus": key_status} if not key and key_status else {}),
               **({"errors": counts["errors"]} if counts["errors"] else {}),
               **({"companyStreak": company_streak} if company_streak else {})}]
    if reg_err:
        checks.append({"source": "DART 회사 목록(비상장 출입처 corp_code)", "status": "failed", "error": reg_err})
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "baselineAt": prev.get("baselineAt") or stamp,
            "api": API, "checks": checks, "counts": counts, "fields": sorted(fields), "registry": reg, "bizno": biz,
            "companies": out, "events": events,
            "rules": ["대상: 기자가 정한 출입처(협회 제외)와 관련 기업(효성중공업·일진전기·세아씨엠, C). 사업자번호는 DART 회사 기본정보.",
                      "이 API는 조회 시점에 유효한 제재만 준다(공공데이터포털 15129466 문서) — 0줄은 '지금 걸린 제재 없음'이고 과거 이력이 아니다. 끝난 제재는 나라장터 화면에서.",
                      "새 줄 A(관련 기업 C), 칸 2개 이하가 바뀐 줄 B, 두 번 연속 안 보인 줄은 종료일 전이면 B·지났으면 C. 회사마다 첫 정상 조회는 기준선(알림 없음).",
                      "응답 칸 이름은 문서로 확인하지 못해 받은 그대로 보여 준다. 제재 기관·사유·기간은 나라장터 '부정당제재업체' 화면과 제재 기관 공고로 확인.",
                      "조회 실패·사업자번호 없음은 0건이 아니라 미확인."]}


def agency_of(row):
    """제재 기관으로 보이는 칸 값(칸 이름에 Instt·기관). 없으면 None."""
    for k, v in row.items():
        if re.search(r"instt|기관", k, re.I) and re.search(r"[가-힣]", v):
            return v[:40]
    return None


def log_line(doc, first=False):
    """공개 로그 한 줄 — 개수·칸 이름만(회사 이름·사업자번호·제재 내용 없음)."""
    c = doc["counts"]
    errs = ", ".join(f"{k} ×{n}" for k, n in sorted(c["errors"].items(), key=lambda kv: -kv[1]))
    second = f" · 다시 묻기(30초·60초 뒤) {c['secondPass']}번 중 회복 {c.get('recovered', 0)}곳" if c.get("secondPass") else ""
    second += f" · 시간 상한으로 못 부른 곳 {c['overBudget']}" if c.get("overBudget") else ""
    second += (f" · 첫 차례 {c['firstPassSecs']}초(회사당 최장 {c['callMaxSecs']}초 · {SLOW_CALL:g}초 넘은 곳 {c.get('slowCalls', 0)})"
               if "callMaxSecs" in c else "")
    second += (f" · 조달청 접속 불가로 멈춤(정상 없이 앞 {c['outageAfter']}곳 연속 연결 오류) · 못 부른 곳 {c.get('outageSkipped', 0)}"
               if c.get("outageAfter") else "")
    second += f" · 지난 실행 실패 {c['priorFailed']}곳 먼저 물음(회복 {c.get('priorRecovered', 0)})" if c.get("priorFailed") else ""
    return (f"상태 {doc['status']} · 대상 {c['targets']}곳(사업자번호 {c['bizno']}곳) · 정상 {c['ok']}/{c['bizno']}"
            f"{' · 실패 ' + errs if errs else ''}{second} · 지금 제재 줄 {c['rows']}줄({c['withRows']}곳) · 새 {c['new']} · 바뀜 {c['changed']} · 사라짐 {c['gone']}"
            f"(보류 {c['held']}) · 사업자번호 다시 받음 {c['bizCalls']} · 칸 {', '.join(doc['fields']) or '없음'}{' · 첫 실행 기준선' if first else ''}")


def main():
    import private_store
    now = now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("procurement-sanctions", token)
        except private_store.StoreError as e:
            print(f"::warning title=g2b-sanctions-state::이전 상태 조회 실패({e}) — 기준선부터 다시")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    doc = run(now, previous)
    print(f"::notice title=g2b-sanctions::{log_line(doc, first=not previous)}")
    for chk in doc["checks"][1:]:
        print(f"::warning title=g2b-sanctions-registry::{chk['source']} {chk['error']}")
    if not token:
        print("::warning title=g2b-sanctions-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] in ("failed", "unset"):
        sys.exit(f"부정당제재 조회 {doc['status']} — 이전 결과 유지(0 아님)")
    status = private_store.put("procurement-sanctions", doc, token)
    print(f"::notice title=g2b-sanctions-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
