"""출입처 사업장 인력 감시(국민연금 가입 사업장, 공공데이터 3046071 V2) — 기자 전용 저장소 'kr-workforce'.

- 자사 사업장: data/workforce_watch.json의 이름 규칙에 맞는 출입처 사업장(본사·공장)의 월별 국민연금 가입자 수, 그달 신규 취득·상실.
  지난달 대비 크게 줄면 A, 크게 늘거나 눈에 띄게 변하면 B. 사업장 탈퇴·새 자사 사업장도 이벤트.
- 공사·용역 현장: 시공사가 '시공사/일용/현대제철 당진 ○○ 신설공사'처럼 출입처 이름을 넣어 만든 현장 사업장. 새 이름이 생기면
  신설·증설·신축 같은 투자 낱말(보수·정비 제외)은 A, 그 밖 공사는 출입처별로 묶어 B.
- 자료는 월 단위(자료생성년월). 매 실행은 표지 조회 한 번으로 새 달이 나왔는지 보고, 새 달일 때만 전체를 읽는다. 남는 시간에는
  자사 사업장의 지난 12개월 가입자 수를 조금씩 채운다.
- 첫 실행은 기준선(이벤트 없음). 키 값은 출력하지 않는다. 조회 실패는 0명·0건이 아니라 미확인.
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

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "kr_workforce/v1"
CONFIG = ROOT / "data" / "workforce_watch.json"
API = "https://apis.data.go.kr/B552015/NpsBplcInfoInqireServiceV2/"
ROWS = 100
MAX_PAGES = 8
HISTORY_MONTHS = 13
BUDGET_S = 22 * 60
PROJECT_DETAIL_MAX = 120
KEEP_EVENTS_DAYS = 120
KEEP_PROJECTS = 600
SEEN_MAX = 8000
# 늦게 온 GitHub 예약 실행 건너뛰기 창(시간). 정시 실행은 Cloudflare 요청(평일 15:50)이고 GitHub 예약('50 6 * * 1-5')은 대비용인데,
# 11-20~12-10 예약 실행이 매일 8~17시간 늦게 와(12-10 15:50 예약 → 12-11 08:34) 기본 6시간 창을 넘어 하루 두 번 돌았다.
# 월 자료라 같은 날 두 번 읽을 일이 없다. 20시간이면 늦은 예약은 건너뛰고, Cloudflare 요청이 빠진 날(직전 결과 24시간 이상)은 예약이 대신 돈다.
LATE_SKIP_HOURS = 20
# 표지 조회 한 번 실패(12-11 08:34 ConnectTimeout, 같은 날 15:50은 정상)는 직전 정상 결과가 이 시간 안이면 경고만 남기고 실패로 끝내지 않는다.
# 이보다 오래 정상 결과가 없으면(이틀째 실패) 지금처럼 실패로 끝나 GitHub 알림이 간다. 어느 쪽이든 이전 결과는 그대로 둔다.
SOFT_FAIL_HOURS = 48
SIDO = {"11": "서울", "26": "부산", "27": "대구", "28": "인천", "29": "광주", "30": "대전", "31": "울산", "36": "세종", "41": "경기",
        "42": "강원", "51": "강원", "43": "충북", "44": "충남", "45": "전북", "52": "전북", "46": "전남", "12": "전남광주", "47": "경북",
        "48": "경남", "50": "제주"}
# 시공사·용역사가 출입처 이름을 넣어 만든 현장 사업장의 모양
PROJECT_SHAPE = re.compile(r"/|-\s*\((?:일용|상용)\)|\((?:일용|상용)\)|현장|공사|PJT|프로젝트", re.I)
HOUSING = re.compile(r"아파트|더샵|주택|재개발|재건축|오피스텔|힐스테이트|자이|푸르지오|래미안|어린이집|학교")
# 12-13: 출입처 이름으로 시작하는 '/일용/' 현장('대한전선(주)/일용/24년 현대제철 당진 LNG 자가발전사업, 초고압케이블')은
# 출입처가 직접 낸 공사·납품 현장 사업장이다 — 새 공장·사무소(A)가 아니니 '새 자사 공사 현장'(B)으로 낸다
OWN_FIELD = re.compile(r"/\s*(?:일용|상용|용역)\s*/|\((?:일용|상용)\)")
INVEST = re.compile(r"신설|증설|신축|신공장|신규\s*(?:공장|라인|설비)|공장\s*건설|건설공사|구축|프로젝트|PJT|자가발전|발전소|발전사업", re.I)
# 투자 낱말이 있어도 공장·설비 쪽이어야 A(대리점·서비스센터·기숙사·사옥 신축은 B)
PLANT = re.compile(r"공장|제철소|제련소|라인|플랜트|프로젝트|PJT|설비|전기로|고로|공정|발전|배터리|전지|연구소|생산|사업장|단지|부지|소재|기지|터미널", re.I)
SERVICE = re.compile(r"서비스|쎈터|센터(?!\w*건설)|대리점|판매|전시장|사옥|기숙사|사택|휴게|식당|주차|인증중고차|체험관|홍보관|업무|복합시설|오피스|호텔|상가|"
                     r"사무실|사무동|계근대|경비실|화장실|창고|CCTV|시스템|통신|전산|보안", re.I)
# 공사 이름 끝: 첫 '프로젝트·PJT'(없으면 첫 '건설공사·사업') 뒤의 공종·공구 설명은 같은 공사로 본다
PROJECT_END = re.compile(r"^(.*?(?:프로젝트|PJT))|^(.*?(?:건설공사|사업(?![소장])))", re.I)
MAINT = re.compile(r"보수|개선|교체|정비|유지|철거|해체|청소|도장|단가|보강|이설|수리|점검|관리|용역|방수|조경|석면|폐기물|경비|미화|급식")
CONSTRUCTION = re.compile(r"공사|설치|PJT|프로젝트|건설|구축|현장|신축|신설|증설", re.I)
# 12-12 운영: '미주설비(주)-일용 현대제철 당진제철소 LNG자가발전 사업 / HVAC공사'처럼 괄호 없이 '-일용 '으로 붙인 시공사 이름이
# 공사 이름에 남아 시공사마다 다른 공사로 갈렸다 — '-일용 '·'-상용 '도 나눈다
SPLIT = re.compile(r"/|-?\s*\((?:일용|상용)\)\s*|-\s*(?:일용|상용)\s+")
LEGACY_PREFIX = re.compile(r"-\s*(?:일용|상용)\s+")


# 공공데이터포털 게이트웨이 코드 중 일시 오류: 04 HTTP_ERROR, 05 SERVICE_TIMEOUT_ERROR. 키·권한·한도(20·22·30 등)는 다시 부르지 않는다.
TRANSIENT_GATEWAY = {"04", "05"}

class ApiError(RuntimeError):
    pass


class Api:
    """국민연금 사업장 V2. 실패는 한 번 다시 시도하고(연결 끊김은 15초 뒤 한 번 더), 키 오류(코드 30 등)는 다시 시도하지 않는다. 키 값은 오류에 넣지 않는다."""

    def __init__(self, key, *, get=None, sleep=time.sleep):
        self.key, self.sleep, self.calls = key, sleep, 0
        if get is None:
            import requests
            get = requests.get
        self.get = get

    def call(self, op, params, *, rows=ROWS, page=1):
        err, net = None, False
        # 12-23 운영: 같은 날 세 실행이 검색어 다섯 개씩 ConnectionError로 놓쳤는데, 놓친 검색어·쪽이 실행마다 달랐다
        # (현대위아·포스코·에이치엘만도가 번갈아, 첫 쪽·2쪽째·3쪽째 섞임) — 일시 연결 끊김. 네트워크 예외만 15초 쉬고 한 번 더 부른다.
        for attempt in (0, 1, 2):
            if attempt == 2 and not net:
                break
            if attempt:
                self.sleep(3.0 if attempt == 1 else 15.0)
            self.calls += 1
            net = False
            try:
                r = self.get(API + op, params={"serviceKey": self.key, "pageNo": page, "numOfRows": rows, "dataType": "json", **params}, timeout=60)
            except Exception as e:  # noqa: BLE001 — network failure is recorded by class name only
                # 시간 초과(ConnectTimeout·ReadTimeout)는 한 번에 60초씩 걸리니 세 번째는 부르지 않는다
                err = type(e).__name__
                net = "Timeout" not in err
                continue
            text = r.text or ""
            code = re.search(r'"returnReasonCode"\s*:\s*"?(\d+)', text)
            if code and code.group(1) in TRANSIENT_GATEWAY:  # 게이트웨이 시간 초과·연결 오류(10-30 '코드 05'): 한 번 더
                err = f"코드 {code.group(1)}"
                continue
            if code:  # 게이트웨이 오류(키 미등록·한도 초과 등): 다시 불러도 같다
                raise ApiError(f"코드 {code.group(1)}")
            if r.status_code != 200:
                err = f"HTTP {r.status_code}"
                continue
            try:
                d = json.loads(text)
            except ValueError:
                err = "비JSON 응답"
                continue
            res = d.get("response") or {}
            rc = str((res.get("header") or {}).get("resultCode") or "")
            if rc and rc != "00":
                raise ApiError(f"결과 코드 {rc}")
            body = res.get("body") or {}
            items = body.get("items")
            items = items.get("item") if isinstance(items, dict) else items
            items = items if isinstance(items, list) else ([items] if items else [])
            self.sleep(0.3)
            return body.get("totalCount"), items
        raise ApiError(err or "응답 없음")


def norm(name):
    return re.sub(r"\s+", "", str(name or "").replace("（", "(").replace("）", ")"))


def region_of(x):
    return f"{x.get('ldongAddrMgplDgCd') or ''}{x.get('ldongAddrMgplSgguCd') or ''}"


def region_label(region, addr=None):
    if addr:
        return " ".join(str(addr).split()[:3])
    return f"{SIDO.get(region[:2], '시도 ' + region[:2])} 시군구코드 {region[2:]}" if region else "지역 미상"


def month_before(ym, n=1):
    y, m = int(ym[:4]), int(ym[4:6]) - n
    while m <= 0:
        y, m = y - 1, m + 12
    return f"{y}{m:02d}"


def ym_label(ym):
    return f"{ym[:4]}-{ym[4:6]}" if ym else "?"


def num(v):
    try:
        return int(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def project_key(name, word_rx):
    """현장 사업장 이름에서 공사 이름만: '시공사/일용/현대자동차 0-프로젝트 건설공사 중 일반전기공사' → '현대자동차 0-프로젝트 건설공사'.
    한 공사에 시공사·공종별 현장이 여럿 생기므로(10-30 '0-프로젝트' 20곳 넘음) 이 이름으로 묶는다."""
    parts = [p.strip() for p in SPLIT.split(name) if p and p.strip()]
    seg = next((p for p in parts if word_rx.search(p)), None)
    if not seg:
        return None
    seg = re.sub(r"\s+중\s+.*$|\s*[(（][^)）]*공구[)）]\s*$", "", seg)
    seg = re.sub(r"^(?:\[?\d{2,4}년\]?\s*|\d{4}\s+|\([^)]*공사\)\s*)+", "", seg)
    m = PROJECT_END.match(seg)
    if m:
        seg = m.group(1) or m.group(2)
    return re.sub(r"\s+", " ", seg).strip(" ,-·_") or None


def project_tier(title):
    """공사 이름의 등급: 투자 낱말과 공장·설비 낱말이 있고 보수·정비·서비스센터 낱말이 없으면 A, 그 밖 공사 B, 용역·관리 C."""
    if INVEST.search(title) and PLANT.search(title) and not MAINT.search(title) and not SERVICE.search(title):
        return "A"
    if CONSTRUCTION.search(title) and not MAINT.search(title):
        return "B"
    return "C"


def delta_event(site, month):
    """지난달 대비 가입자 수 변화: 줄어든 폭이 max(30명, 3%) 이상이면 A, 늘어난 폭이 같은 기준 이상이면 B,
    max(15명, 1.5%) 이상 변동이면 줄었을 때 B, 늘었을 때 C(참고 — 공채 입사 같은 달마다의 출렁임: 10-31 운영에서
    한화솔루션 울산1 +15명·기아 본사 +112명·현대위아 창원 +50명이 B로 떴다). 그 밖은 None."""
    h = site.get("history") or {}
    cur, prev = (h.get(month) or {}).get("members"), (h.get(month_before(month)) or {}).get("members")
    if cur is None or prev is None or prev <= 0:
        return None
    d = cur - prev
    pct = d / prev * 100
    big, mid = max(30, prev * 0.03), max(15, prev * 0.015)
    if d <= -big:
        tier, kind = "A", "인력 감소"
    elif d >= big:
        tier, kind = "B", "인력 증가"
    elif abs(d) >= mid:
        tier, kind = ("B" if d < 0 else "C"), "인력 변동"
    else:
        return None
    m = h.get(month) or {}
    flow = f" · 그달 신규 취득 {m['acq']}·상실 {m['loss']}" if m.get("acq") is not None and m.get("loss") is not None else ""
    # 12-23 운영: 한화솔루션 본사 698→681명(-17명)인데 그달 취득 9·상실 8(+1명)이었다 — 가입자 수 차이가 취득·상실과 크게 어긋나면
    # 줄어든(늘어난) 인원이 그달 퇴사(입사)가 아닐 수 있다(소급 신고·사업장 사이 이동·자료 기준 차이). 감원·채용으로 읽지 않게 붙인다
    if flow:
        net = m["acq"] - m["loss"]
        if abs(net - d) >= max(10, abs(d) * 0.5):
            flow += (f"(취득−상실 {net:+,}명 — 가입자 수 차이와 {abs(net - d):,}명 어긋남: 그달 입·퇴사만으로는 설명 안 됨,"
                     " 소급 신고·사업장 사이 이동일 수 있어 회사 확인)")
    text = (f"{site['name']}({region_label(site.get('region', ''), site.get('addr'))}) 국민연금 가입자 {prev:,}→{cur:,}명"
            f"({d:+,}명, {pct:+.1f}%){flow} — {ym_label(month)} 자료")
    return tier, kind, text


def _event(events, stamp, eid, kind, tier, company, month, text, **extra):
    events.append({"id": eid, "kind": kind, "tier": tier, "company": company, "month": month, "text": text[:700], "detectedAt": stamp, **extra})


def run(cfg, *, now, previous=None, api, clock=time.monotonic, budget=BUDGET_S):
    t0 = clock()
    left = lambda: budget - (clock() - t0)  # noqa: E731
    stamp = now.isoformat(timespec="seconds")
    prev = previous if isinstance(previous, dict) else {}
    first = not prev.get("month")
    sites = {s["id"]: s for s in prev.get("sites") or [] if isinstance(s, dict) and s.get("id")}
    seen_projects = set(prev.get("projectSeen") or [])
    projects = {p["id"]: p for p in prev.get("projects") or [] if isinstance(p, dict) and p.get("id")}
    # 위 SPLIT 고침 전에 '시공사(주)-일용 …' 이름 그대로 저장한 공사: 고친 이름의 열쇠로 찾아 같은 공사에 붙인다(새 공사로 다시 알리지 않게)
    legacy = {}
    for p in projects.values():
        if LEGACY_PREFIX.search(str(p.get("title") or "")):
            fixed = re.sub(r"\s+", " ", LEGACY_PREFIX.split(str(p["title"]), maxsplit=1)[-1]).strip(" ,-·_")
            if fixed:
                legacy.setdefault(f"{p['company']}:{norm(fixed).lower()}:{str(p.get('region') or '')[:2]}", p["id"])
    keep_from = (now - dt.timedelta(days=KEEP_EVENTS_DAYS)).isoformat()
    events = [e for e in prev.get("events") or [] if isinstance(e, dict) and e.get("detectedAt", "") >= keep_from]
    known_events = {e["id"] for e in events}
    fresh_events = []
    errors, checks = [], []
    month = prev.get("month")
    scan_status = prev.get("scanStatus")
    # 새로 넣은 출입처(11-01 석유화학·정유 6곳)는 같은 달이어도 그 회사만 한 번 읽어 기준선으로 둔다(이벤트 없음)
    prev_companies = set(prev.get("companies") or []) or ({s["company"] for s in sites.values()} | {p["company"] for p in projects.values()})
    new_set = set() if first else {c["company"] for c in cfg["companies"]} - prev_companies

    def emit(eid, *a, **k):
        if eid not in known_events:
            known_events.add(eid)
            _event(fresh_events, stamp, eid, *a, **k)

    # 1) 표지 조회: 새 달이 나왔나
    try:
        _, it = api.call("getBassInfoSearchV2", {"wkplNm": cfg["sentinel"]}, rows=1)
        latest = it[0].get("dataCrtYm") if it else None
    except ApiError as e:
        latest = None
        errors.append(f"표지 조회 {e}")
    if not latest:
        return _doc(prev, stamp, "failed", [{"source": "국민연금 사업장", "status": "failed", "returned": 0, "error": "; ".join(errors) or "표지 조회 0건"}],
                    month, scan_status, sites, projects, seen_projects, events, api)

    scanned_companies = set()
    held = {k: v for k, v in (prev.get("goneHeld") or {}).items() if v == latest}   # 한꺼번에 빠져 판단을 미룬 회사 → 그 달
    full = latest != month or scan_status != "complete"
    if full or new_set:
        # 2) 새 달 전체 읽기: 출입처별 검색어로 최신 달 줄만(최신 달이 먼저 나오고, 앞 달 줄이 섞이면 멈춘다)
        prior_month, month = month, latest
        seen_now, failed_terms, by_company_new = set(), [], {}
        for comp in (cfg["companies"] if full else [c for c in cfg["companies"] if c["company"] in new_set]):
            comp_first = first or comp["company"] in new_set
            own_rx, word_rx = re.compile(comp["own"]), re.compile(comp["word"])
            ok = True
            for term in comp["terms"]:
                for page in range(1, MAX_PAGES + 1):
                    try:
                        _, items = api.call("getBassInfoSearchV2", {"wkplNm": term}, page=page)
                    except ApiError as e:
                        # 12-23: 12-23 두 실행 모두 같은 다섯 검색어(현대자동차·기아·케이지모빌리티·넥센타이어 등)가 ConnectionError — 몇 쪽째에서
                        # 끊기는지(첫 쪽인지, 앞 쪽은 읽고 깊은 쪽에서인지) 기록이 없어 원인을 좁힐 수 없었다. 둘째 쪽부터는 쪽 번호를 남긴다.
                        failed_terms.append(f"{term}({e})" if page == 1 else f"{term}({page}쪽째 {e}, 앞 {page - 1}쪽은 읽음)")
                        ok = False
                        break
                    cur = [x for x in items if x.get("dataCrtYm") == latest]
                    for x in cur:
                        name = str(x.get("wkplNm") or "").strip()
                        region = region_of(x)
                        if own_rx.search(name):
                            sid = f"{comp['company']}:{norm(name)}:{region}"
                            seen_now.add(sid)
                            s = sites.get(sid)
                            is_new = s is None
                            s = s or {"id": sid, "company": comp["company"], "name": name, "region": region, "firstSeen": stamp, "history": {}, "seqs": {}}
                            sites[sid] = s
                            was = s.get("status")
                            s.update(name=name, status=str(x.get("wkplJnngStcd") or ""), bzno=x.get("bzowrRgstNo"), lastMonth=latest,
                                     addr=(x.get("wkplRoadNmDtlAddr") or "").strip() or s.get("addr"))
                            s["seqs"][latest] = x.get("seq")
                            s["_new"], s["_was"] = is_new, was
                        elif PROJECT_SHAPE.search(name) and word_rx.search(name) and not HOUSING.search(name):
                            pid = f"{norm(name)}:{region}"
                            if pid in seen_projects:
                                continue
                            seen_projects.add(pid)
                            title = project_key(name, word_rx)
                            if not title:
                                continue
                            key = f"{comp['company']}:{norm(title).lower()}:{region[:2]}"
                            key = legacy.get(key, key)
                            if key in projects:  # 이미 아는 공사에 시공사·공종 현장이 하나 더
                                pr = projects[key]
                                pr["sites"] = pr.get("sites", 1) + 1
                                pr["names"] = (pr.get("names") or [])[:9] + [name]
                                continue
                            tier = project_tier(title)
                            if tier == "C":
                                continue
                            rec = {"id": key, "company": comp["company"], "title": title, "names": [name], "sites": 1, "region": region,
                                   "addr": (x.get("wkplRoadNmDtlAddr") or "").strip() or None, "seq": x.get("seq"), "month": latest, "tier": tier,
                                   "firstSeen": stamp, "baseline": comp_first}
                            projects[key] = rec
                            if not comp_first:
                                by_company_new.setdefault(comp["company"], []).append(rec)
                    if len(cur) < len(items) or len(items) < ROWS:
                        break
                else:
                    failed_terms.append(f"{term}({MAX_PAGES}쪽까지만)")
                    ok = False
            if ok:
                scanned_companies.add(comp["company"])

        # 자사 사업장: 최신 달 가입자 수와 그달 취득·상실
        # 12-23 운영: 12-23 실행(202611 자료, 21분)이 이미 아는 자사 사업장 상세에 시간을 다 써 새 공사 현장 상세를 거의 못 읽었다
        # (포스코 새 공사 23건 대부분 '적용일 미확인 · 가입자 ?명'). 새 공사·새 사업장 상세는 이번 실행에만 읽을 수 있고
        # (다음 실행엔 이미 본 현장이라 다시 안 잡힌다), 이미 아는 사업장 상세는 다음 실행·지난 달 채우기가 이어 받는다.
        # 그래서 새 자사 사업장 → 새 공사 현장 → 이미 아는 사업장 순서로 읽는다.
        # 12-23 운영: 자사 사업장 상세 1곳 실패·시간 한도가 '국민연금 사업장(출입처 검색)' 칸 오류로 붙어, 검색을 다 읽은 실행도
        # 수집 상태에 '4회 연속 실패, 15:50부터'로 떴다(19:07 실행: 검색 전부 읽음, 상세 1곳만 실패) — 상세는 칸을 따로 둔다
        site_fail = [0, False]

        def read_sites(sids, room):
            for sid in sids:
                s = sites[sid]
                if latest in s["history"]:
                    continue
                if left() < room:
                    site_fail[1] = True
                    return
                try:
                    _, d = api.call("getDetailInfoSearchV2", {"seq": s["seqs"][latest]}, rows=1)
                    _, p = api.call("getPdAcctoSttusInfoSearchV2", {"seq": s["seqs"][latest]}, rows=1)
                except ApiError:
                    site_fail[0] += 1
                    continue
                d0, p0 = (d[0] if d else {}), (p[0] if p else {})
                s["history"][latest] = {"members": num(d0.get("jnngpCnt")), "acq": num(p0.get("nwAcqzrCnt")), "loss": num(p0.get("lssJnngpCnt"))}
                s.update(industry=d0.get("vldtVlKrnNm") or s.get("industry"), adptDt=d0.get("adptDt") or s.get("adptDt"), scsnDt=d0.get("scsnDt"))

        read_sites([sid for sid in sorted(seen_now) if sites[sid].get("_new")], 90)
        # 새 공사·용역 현장 상세(적용일·가입자·업종): 모든 회사의 A를 먼저
        # 12-20 운영: 상세 읽기 상한(PROJECT_DETAIL_MAX)을 회사 순서대로 쓰니 앞 회사(포스코) B 묶음이 상한을 다 써
        # 뒤 회사(현대제철)의 A 현장이 '적용일 미확인 · 가입자 ?명'으로 떴다 — 모든 회사의 A를 먼저 읽는다
        reads = 0
        for r in sorted((r for recs in by_company_new.values() for r in recs), key=lambda r: r["tier"]):
            if reads >= PROJECT_DETAIL_MAX or left() < 60:
                break
            reads += 1
            try:
                _, d = api.call("getDetailInfoSearchV2", {"seq": r["seq"]}, rows=1)
            except ApiError:
                continue
            d0 = d[0] if d else {}
            r.update(adptDt=d0.get("adptDt"), members=num(d0.get("jnngpCnt")), industry=d0.get("vldtVlKrnNm"))
        read_sites([sid for sid in sorted(seen_now) if not sites[sid].get("_new")], 90)
        left_sites = sum(1 for sid in seen_now if latest not in sites[sid]["history"])
        if site_fail[0]:
            detail_check = {"source": "국민연금 사업장(자사 사업장 상세)", "status": "partial", "returned": len(seen_now) - left_sites,
                            "error": f"자사 사업장 상세 {site_fail[0]}곳 실패" + (" · 시간 한도 — 남은 곳은 다음 실행에서" if site_fail[1] else "")}
        elif site_fail[1]:
            # 시간 한도로 남긴 것은 실패가 아니다(다음 실행·지난 달 채우기가 이어 받음) — 오류 없이 남은 수(pending)만 적는다
            detail_check = {"source": "국민연금 사업장(자사 사업장 상세)", "status": "partial", "returned": len(seen_now) - left_sites,
                            "pending": left_sites, "note": "시간 한도 — 자사 사업장 상세 일부는 다음 실행에서"}
        else:
            detail_check = None

        if not first:
            for sid in sorted(seen_now):
                s = sites[sid]
                if s.get("_new") and s["company"] not in new_set:
                    adpt = str(s.get("adptDt") or "")
                    if adpt and adpt[:6] >= month_before(latest, 6):
                        field = bool(OWN_FIELD.search(s["name"]))
                        emit(f"wf:new:{sid}", "새 자사 공사 현장" if field else "새 자사 사업장", "B" if field else "A", s["company"], latest,
                             f"{s['name']}({region_label(s['region'], s.get('addr'))}) 국민연금 사업장 새로 적용 {adpt[:4]}-{adpt[4:6]}-{adpt[6:8]}"
                             f" · 가입자 {((s['history'].get(latest) or {}).get('members'))}명 · 업종 {s.get('industry') or '미상'} — {ym_label(latest)} 자료"
                             + (" · 이름이 '일용' 현장 꼴 — 새 공장·사무소가 아니라 출입처가 낸 공사·납품 현장으로 보임(공사 내용은 회사 확인)" if field else ""))
                elif s.get("_was") == "1" and s.get("status") == "2":
                    emit(f"wf:quit:{sid}:{latest}", "사업장 탈퇴", "A", s["company"], latest,
                         f"{s['name']}({region_label(s['region'], s.get('addr'))}) 국민연금 사업장 탈퇴로 바뀜(탈퇴일 {s.get('scsnDt') or '미상'}) — {ym_label(latest)} 자료")
            # 지난달 있던 자사 사업장이 이번 달 목록에 없음(그 회사 검색을 다 읽었을 때만).
            # 다시 읽는 실행(검색 일부 실패 뒤)은 저장된 달이 이미 이번 달이라 그 앞 달과 비교한다.
            gone_month = prior_month if prior_month and prior_month != latest else month_before(latest)
            missing, seen_n = {}, {}
            for sid, s in sites.items():
                if sid in seen_now:
                    seen_n[s["company"]] = seen_n.get(s["company"], 0) + 1
                elif s.get("lastMonth") == gone_month and s["company"] in scanned_companies:
                    missing.setdefault(s["company"], []).append(sid)
            for co, sids in missing.items():
                n, k = len(sids), seen_n.get(co, 0)
                # 11-29: 한 회사 자사 사업장이 한꺼번에(전부 또는 4곳 중 3곳 넘게) 안 보이면 원천이 그 회사 이번 달 줄을 아직 덜 낸 것일 수 있다
                # (굴뚝 측정 11-28 원천 끊김에 71곳 '빠짐'). 처음 한 번은 판단을 미루고 다음 실행에서 다시 읽는다 — 그때도 없으면 알린다.
                if n >= 2 and k * 4 < n + k and held.get(co) != latest:
                    held[co] = latest
                    failed_terms.append(f"{co} 자사 사업장 {n}곳이 {ym_label(latest)} 검색에 없음(보인 곳 {k}) — 원천 반영 전일 수 있어 빠짐 판단 미룸·다음 실행에서 다시 읽음")
                    continue
                again = held.pop(co, None) == latest and n >= 2
                for sid in sids:
                    s = sites[sid]
                    emit(f"wf:gone:{sid}:{latest}", "자사 사업장 목록에서 빠짐", "B", s["company"], latest,
                         f"{s['name']}({region_label(s['region'], s.get('addr'))}) — {ym_label(gone_month)}에 있던 사업장이 {ym_label(latest)} 검색 결과에 없음(이름 변경·통합·탈퇴 확인)"
                         + (f" · 이 회사 {n}곳이 한꺼번에 안 보여 한 번 미뤘다가 다시 읽어도 없음" if again else ""))
            for co in [c for c in held if c in scanned_companies and c not in missing]:
                held.pop(co)   # 미뤘던 회사 사업장이 다시 보임

            # 새 공사·용역 현장: 위에서 읽은 상세(적용일·가입자·업종)를 붙여 A는 하나씩, B는 출입처별로 묶어서
            for company, recs in by_company_new.items():
                # 12-23 운영: 투자 낱말(신축·신설) 현장도 첫 현장 적용이 1년 넘었으면(현대차 남양연구소 C지구 2023-10·11, 가입자 0명)
                # 이번에 처음 잡혔을 뿐이라 A(직접 변화)가 아니라 B로 — 줄에는 '1년 넘은 현장, 이번에 처음 잡힘'이 붙는다
                for r in [r for r in recs if r["tier"] == "A"]:
                    emit(f"wf:proj:{r['id']}", "새 공사 현장", "B" if old_site(r) else "A", company, latest, _project_line(r))
                # 1년 넘은 현장(이번에 처음 잡힘)은 묶음 뒤로 — 6곳만 보여 줄 때 실제 새 공사가 먼저 보이게
                bs = sorted([r for r in recs if r["tier"] == "B"], key=old_site)
                if bs:
                    n_old = sum(map(old_site, bs))
                    emit(f"wf:projs:{company}:{latest}:{len(bs)}", "새 공사 현장 묶음", "B", company, latest,
                         f"{company} 이름이 든 새 공사 {len(bs)}건({ym_label(latest)} 자료"
                         + (f", 그중 {n_old}건은 첫 현장 적용이 1년 넘은 현장" if n_old else "") + "): "
                         + " / ".join(_project_line(r, short=True) for r in bs[:6]) + (f" 외 {len(bs) - 6}곳" if len(bs) > 6 else ""))
        for s in sites.values():
            s.pop("_new", None)
            s.pop("_was", None)
        checks.append({"source": "국민연금 사업장(출입처 검색)", "status": "ok" if not failed_terms else ("partial" if scanned_companies else "failed"),
                       "returned": len(seen_now), **({"error": "; ".join(failed_terms[:5])} if failed_terms else {})})
        if detail_check:
            checks.append(detail_check)
        # 검색을 다 읽었으면 완료(자사 사업장 상세가 시간 한도로 남으면 아래 채우기가 이어 받는다 — 검색을 되풀이하지 않는다)
        scan_status = "complete" if not failed_terms else "partial"
    else:
        checks.append({"source": "국민연금 사업장(출입처 검색)", "status": "ok", "returned": 0, "note": f"새 달 없음({ym_label(latest)} 그대로)"})

    # 3) 남는 시간: 자사 사업장 지난 12개월 채우기(이름으로 다시 찾아 달별 seq → 상세). 처음 채워진 지난달 비교도 이벤트로(첫 수집 표시)
    filled = 0
    # 12-23 운영: 19:25·19:38 실행이 채우기 첫 이름 검색부터 ConnectionError로 끊겨(API 5회) 채우기 전체를 멈췄다 — 이번 달 자료가
    # 빠진 사업장이 맨 앞이라 같은 곳이 실행마다 먼저 걸린다. 한 곳 실패는 건너뛰고 다음 사업장으로, 연달아 3곳 실패하면 그때 멈춘다
    bf_fail, bf_run = [], 0
    # 12-23 20:09 운영: 주식회사 영풍 이름 검색이 실행마다 시간 초과(한 번에 약 2분) — 같은 곳이 늘 맨 앞에서 시간을 먼저 쓴다.
    # 두 실행 넘게 연달아 이름 검색이 실패한 사업장은 맨 뒤로 미룬다(건너뛰지는 않는다)
    for s in sorted(sites.values(), key=lambda s: ((s.get("backfillFails") or 0) >= 2, month in (s.get("history") or {}),
                                                   s.get("backfilledMonth") == month, len(s.get("history") or {}))):
        if s.get("backfilledMonth") == month or left() < 75:
            continue
        try:
            _, items = api.call("getBassInfoSearchV2", {"wkplNm": s["name"]})
        except ApiError as e:
            bf_fail.append(f"{s['name']}: {e}")
            s["backfillFails"] = (s.get("backfillFails") or 0) + 1
            bf_run += 1
            if bf_run >= 3:
                break
            continue
        bf_run = 0
        s.pop("backfillFails", None)
        for x in items:
            if norm(x.get("wkplNm")) == norm(s["name"]) and region_of(x) == s["region"] and x.get("dataCrtYm"):
                s.setdefault("seqs", {})[x["dataCrtYm"]] = x.get("seq")
        recent = sorted(s["seqs"], reverse=True)[:2]
        want = [ym for ym in sorted(s["seqs"], reverse=True)[:HISTORY_MONTHS] if ym not in s["history"]]
        done = True
        for ym in want:
            if left() < 45:
                done = False
                break
            try:
                _, d = api.call("getDetailInfoSearchV2", {"seq": s["seqs"][ym]}, rows=1)
                # 그달 취득·상실은 최근 두 달만(오래된 달은 가입자 수만 — 호출 수를 줄인다)
                _, p = api.call("getPdAcctoSttusInfoSearchV2", {"seq": s["seqs"][ym]}, rows=1) if ym in recent else (None, [])
            except ApiError:
                done = False
                continue
            d0, p0 = (d[0] if d else {}), (p[0] if p else {})
            s["history"][ym] = {"members": num(d0.get("jnngpCnt")), "acq": num(p0.get("nwAcqzrCnt")), "loss": num(p0.get("lssJnngpCnt"))}
            filled += 1
        s["seqs"] = {k: v for k, v in sorted(s["seqs"].items(), reverse=True)[:HISTORY_MONTHS + 2]}
        s["history"] = {k: v for k, v in sorted(s["history"].items(), reverse=True)[:HISTORY_MONTHS + 2]}
        if done:
            s["backfilledMonth"] = month
    # 4) 지난달 대비 변화: 최신 달과 그 앞 달 수치가 다 있는 사업장을 한 번씩(첫 실행은 기준선이라 다음 실행에서)
    if not first and month:
        for s in sites.values():
            h = s.get("history") or {}
            if s.get("evaluated") == month or month not in h or month_before(month) not in h:
                continue
            s["evaluated"] = month
            ev = delta_event(s, month)
            if ev:
                tier, kind, text = ev
                emit(f"wf:delta:{s['id']}:{month}", kind, tier, s["company"], month, text, siteId=s["id"])
    # 12-24 운영: LS전선 안양 698→676명(-22명) · 취득 2·상실 5 줄은 12-23 15:50에 만들어져, 그 뒤(#2465) 붙게 된 '취득−상실과 어긋남'
    # 메모가 없다 — 그달은 다시 평가하지 않아(evaluated) 옛 문구가 120일 남고, 오늘의 레이더는 이를 '감원' 미보도 후보로 대조했다.
    # 이미 낸 변화 줄은 같은 사업장·같은 달 수치로 문구만 다시 쓴다(등급·종류가 그대로일 때만 — 다시 알리지 않는다)
    for e in events:
        if not str(e.get("id") or "").startswith("wf:delta:") or e.get("siteId") not in sites or not e.get("month"):
            continue
        ev = delta_event(sites[e["siteId"]], e["month"])
        if ev and ev[0] == e.get("tier") and ev[1] == e.get("kind") and ev[2][:700] != e.get("text"):
            e["text"] = ev[2][:700]
    # 12-23: 채우기 오류도 출입처 검색 칸이 아니라 채우기 칸에 적는다(검색은 다 읽었는데 검색 실패로 세지 않게)
    if bf_fail:
        errors.append(f"지난 달 채우기 {len(bf_fail)}곳 이름 검색 실패({' · '.join(bf_fail[:3])})" + (" — 연달아 3곳 실패로 멈춤" if bf_run >= 3 else ""))
    checks.append({"source": "국민연금 사업장(지난 12개월 채우기)", "status": "partial" if errors else "ok", "returned": filled,
                   "pending": sum(1 for s in sites.values() if s.get("backfilledMonth") != month),
                   **({"error": "; ".join(errors)[:400]} if errors else {})})
    events = fresh_events + events
    status = "failed" if checks[0]["status"] == "failed" else ("partial" if any(c["status"] != "ok" for c in checks) else "complete")
    return _doc(prev, stamp, status, checks, month, scan_status, sites, projects, seen_projects, events, api,
                companies=sorted(prev_companies | scanned_companies), held=held)


OLD_SITE_MONTHS = 12


def old_site(r):
    """12-12 운영: '새 공사' 묶음에 첫 현장 적용이 2024-09처럼 1년도 더 전인 현장이 새 공사처럼 섞였다(이번에 처음 잡혔을 뿐).
    자료 달보다 OLD_SITE_MONTHS개월 넘게 앞서 적용된 현장이면 True — 적용일을 모르면 False."""
    adpt, ym = str(r.get("adptDt") or ""), str(r.get("month") or "")
    if not (len(adpt) == 8 and adpt.isdigit() and len(ym) == 6 and ym.isdigit()):
        return False
    gap = (int(ym[:4]) - int(adpt[:4])) * 12 + int(ym[4:6]) - int(adpt[4:6])
    return gap > OLD_SITE_MONTHS


def _project_line(r, short=False):
    adpt = str(r.get("adptDt") or "")
    when = f"첫 현장 적용 {adpt[:4]}-{adpt[4:6]}-{adpt[6:8]}" if len(adpt) == 8 else "적용일 미확인"
    if old_site(r):
        when += "·1년 넘은 현장, 이번에 처음 잡힘"
    # 12-24 운영: 상세를 못 읽은 현장이 '적용일 미확인, 가입자 ?명'으로 떴다(한국타이어 금산물류창고) — '?명'은 숫자처럼 읽히니 말로 쓴다
    members = f"가입자 {r['members']}명" if r.get("members") is not None else "가입자 수 미확인"
    if len(adpt) != 8 and r.get("members") is None:
        when, members = "상세 못 읽음", "적용일·가입자 수 미확인"
    sites = f", 현장 {r['sites']}곳" if r.get("sites", 1) > 1 else ""
    if short:
        return f"「{r['title']}」({when}, {members}{sites})"
    return (f"「{r['title']}」 · {region_label(r.get('region', ''), r.get('addr'))} · {when} · {members}{sites} · 현장 이름 예 「{r['names'][0]}」"
            f" — {ym_label(r.get('month'))} 자료, 시공사가 붙인 현장 이름만 확인(사업 규모·발주 내용은 회사 확인)")


def _doc(prev, stamp, status, checks, month, scan_status, sites, projects, seen_projects, events, api, companies=None, held=None):
    keep = sorted(projects.values(), key=lambda p: (p.get("month") or "", p.get("firstSeen") or ""), reverse=True)[:KEEP_PROJECTS]
    for p in keep:
        p["names"] = (p.get("names") or [])[:10]
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": checks, "month": month, "scanStatus": scan_status,
            "baselineSince": prev.get("baselineSince") or stamp, "apiCalls": api.calls,
            "companies": companies if companies is not None else prev.get("companies") or [],
            "sites": sorted(sites.values(), key=lambda s: (s["company"], s["name"])), "projects": keep,
            "projectSeen": sorted(seen_projects)[-SEEN_MAX:], "events": events[:400],
            **({"goneHeld": held} if held else {} if held is not None else {"goneHeld": prev["goneHeld"]} if prev.get("goneHeld") else {}),
            "rules": ["국민연금 가입자 수는 사업장 전체 직원 수가 아니다(만 60세 이상·일부 외국인·단시간 근로자 등 빠질 수 있음). 본사 일괄 신고 사업장은 공장별 숫자가 아니다.",
                      "월 자료(자료생성년월)다. 지난달 대비 증감 이유(희망퇴직·전환배치·분할·신규 채용)는 회사 확인 전 미확인.",
                      "공사·용역 현장 이름은 시공사가 국민연금 사업장으로 붙인 이름이다. 사업 규모·발주 금액·착공 여부는 회사·지자체 확인이 필요하다.",
                      "조회 실패·시간 한도로 못 읽은 사업장은 0명이 아니라 미확인."],
            "confirmedScoops": 0}


def recent_good_result(previous, now, hours=SOFT_FAIL_HOURS):
    """직전 저장 결과가 실패가 아니고 `hours` 안이면 그 나이(시간), 아니면 None. 일시 실패를 경고로 낮출지 정한다."""
    if not isinstance(previous, dict) or previous.get("status") == "failed":
        return None
    try:
        age = (now - dt.datetime.fromisoformat(str(previous.get("generatedAt")))).total_seconds() / 3600
    except (TypeError, ValueError):
        return None
    return age if 0 <= age < hours else None


def main():
    argparse.ArgumentParser(description="출입처 사업장 인력 감시(국민연금, 기자 전용 저장소로)").parse_args()
    import private_store
    now = dt.datetime.now(KST)
    key = (os.environ.get("DATA_GO_KR_KEY") or "").strip()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not key:
        print("::warning title=kr-workforce::공공데이터 키(DATA_GO_KR_KEY) 미설정 — 미확인")
        return
    previous = None
    if token:
        try:
            previous = private_store.get("kr-workforce", token)
        except private_store.StoreError as e:
            print(f"::warning title=kr-workforce-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    if private_store.late_scheduled_duplicate(previous, now, hours=LATE_SKIP_HOURS):
        return
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    doc = run(cfg, now=now, previous=previous, api=Api(key))
    new = [e for e in doc["events"] if e["detectedAt"] == doc["generatedAt"]]
    tiers = {t: sum(1 for e in new if e["tier"] == t) for t in "AB"}
    checks = " ;; ".join(f"{c['source']}={c['status']}({c.get('returned', 0)}{', ' + c['error'] if c.get('error') else ''}{', ' + c['note'] if c.get('note') else ''})" for c in doc["checks"])
    filled = sum(1 for s in doc["sites"] if len(s.get("history") or {}) >= 2)
    print(f"::notice title=kr-workforce::상태 {doc['status']} · 자료 {doc['month']} · 자사 사업장 {len(doc['sites'])}(2개월 이상 {filled}) · "
          f"공사 현장 보관 {len(doc['projects'])} · 이번 이벤트 {tiers} · API {doc['apiCalls']}회")
    print(f"::notice title=kr-workforce-checks::{checks}")
    if not token:
        print("::warning title=kr-workforce-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        age = recent_good_result(previous, now)
        if age is not None:
            print(f"::warning title=kr-workforce-failed::국민연금 사업장 조회 실패 — 직전 정상 결과({age:.1f}시간 전) 유지, 다음 실행에서 다시 읽음(0명 아님)")
            return
        sys.exit("국민연금 사업장 조회 실패 — 이전 결과 유지(0명 아님)")
    status = private_store.put("kr-workforce", doc, token)
    print(f"::notice title=kr-workforce-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
