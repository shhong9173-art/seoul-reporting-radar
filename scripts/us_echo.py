"""미국 EPA ECHO(Enforcement and Compliance History Online) — 출입처 미국 공장의 연방·주 환경 집행·준수 이력 새 줄(12-08).

왜: 주 환경청 공고(us_state_env_watch.py)는 허가 신청·허가안 중심이고 OSHA 감시는 산업안전만 본다. ECHO는 EPA와 주 환경청의
점검·위반 통지·정식 집행 조치·벌금·중대 위반(SNC)·대기 고위험 위반(HPV)을 시설마다 한곳에 모은 공개 자료다.

- 원천: EPA가 개발자용으로 안내하는 공개 웹 서비스(echo.epa.gov/tools/web-services) — get_facilities(시설 이름 검색 → 질의 번호)
  → get_qid(그 질의의 시설 줄). 12-08 탐침(#1557): echodata.epa.gov robots.txt가 /echo/ 경로를 막지 않음, 응답 0.2~0.5초,
  시설 줄 칸 FacDateLastPenalty·FacTotalPenalties·FacDateLastInformalAction·FacDateLastInspection·FacSNCFlg·FacComplianceStatus·
  CAAComplianceStatus·CAADateLastFormalAction 등.
- 검색 낱말은 OSHA 감시(us_osha_watch.LIKES)와 같은 묶음 + 고려아연 미국 법인(크루서블 메탈스). 결과 시설 이름은 출입처 이름 규칙
  (us_osha_watch.RULES — us_state_env_watch.beat_of)으로 다시 거른다. 딜러·이름 겹침은 버린다.
- 사실 줄(id에 날짜·상태를 넣는다 — 바뀌면 새 id): 새 벌금일(A), 중대 위반 지정(SNC, A), 대기 고위험 위반(HPV, A),
  대기 정식 집행 조치일(B), 위반 통지 등 비정식 조치일(B), 위반 확인 상태로 바뀜(B), 새 점검일(C).
- 점검≠위반, 위반 통지≠벌금 확정. ECHO 자료는 주 환경청 입력을 거쳐 몇 주~몇 달 늦게 들어온다 — 날짜가 오래된 사실은 목록에만.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.robotparser

import robots_rfc

ECHO = "https://echodata.epa.gov"
FACILITIES = ECHO + "/echo/echo_rest_services.get_facilities"
QID = ECHO + "/echo/echo_rest_services.get_qid"
DFR = ECHO + "/echo/dfr_rest_services.get_dfr"
DFR_MAX = 8           # 12-08: 한 실행에 상세 보고서를 읽는 시설 수(지금 위반 표시·새 알림 시설, 7일마다 다시)
DFR_EVERY_DAYS = 7
# 12-08 첫 실행 화면: 'LG CHEM MICHIGAN INC'(미시간 홀랜드)는 2020년 LG에너지솔루션으로 넘어간 배터리 공장의 옛 이름 — 계열사라 출입처 아님
EXCLUDE = [(re.compile(r"\bLG CHEM MICHIGAN\b", re.I), "LG에너지솔루션 배터리 공장 옛 이름(계열사)")]
STATUTE_KO = {"CAA": "대기(CAA)", "CWA": "수질(CWA)", "RCRA": "폐기물(RCRA)", "SDWA": "먹는물(SDWA)", "TRI": "배출량 보고(TRI)", "EPCRA": "EPCRA",
              "FIFRA": "농약(FIFRA)", "TSCA": "화학물질(TSCA)", "GHG": "온실가스 보고"}
DFR_PAGE = "https://echo.epa.gov/detailed-facility-report?fid={rid}"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; EPA ECHO public web services)"}
UA_NAME = "seoul-reporting-radar"
PAGE = 500            # 한 쪽 시설 줄 수(responseset)
MAX_PAGES = 2
PAUSE = 5.0           # 12-08 첫 실행: 2초 간격에 낱말 3개(HMGMA·POSCO·SEAH)가 HTTP 429 — 넉넉히 5초
TIMEOUT = 60
WAIT_429 = 60         # 429면 Retry-After(최대 120초) 또는 60초 쉬고 한 번만 다시. 또 429면 이번 실행은 거기서 멈춘다(호출 제한을 넘지 않음)
EXTRA_TERMS = ("CRUCIBLE METALS",)
# 사실 줄의 날짜가 이보다 오래되면 새로 보여도 알리지 않는다(ECHO 입력 지연 — 옛 조치가 처음 들어온 것은 목록에만)
STALE_DAYS = {"pen": 120, "caafa": 120, "inf": 90, "insp": 60}
STATE_KO = {"AL": "앨라배마", "GA": "조지아", "TN": "테네시", "LA": "루이지애나", "VA": "버지니아", "TX": "텍사스", "SC": "사우스캐롤라이나",
            "NC": "노스캐롤라이나", "CA": "캘리포니아", "MI": "미시간", "OH": "오하이오", "IN": "인디애나", "KY": "켄터키", "IL": "일리노이",
            "NY": "뉴욕", "NJ": "뉴저지", "PA": "펜실베이니아", "WA": "워싱턴", "OR": "오리건", "AZ": "애리조나", "NV": "네바다", "CO": "콜로라도",
            "FL": "플로리다", "MS": "미시시피", "AR": "아칸소", "MO": "미주리", "WI": "위스콘신", "MN": "미네소타", "IA": "아이오와", "DE": "델라웨어",
            "MD": "메릴랜드", "MA": "매사추세츠", "CT": "코네티컷", "OK": "오클라호마", "KS": "캔자스", "NE": "네브래스카", "UT": "유타", "WV": "웨스트버지니아"}
MONTHS3 = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}


def terms():
    from us_osha_watch import LIKES
    out = [re.sub(r"\s+", " ", t.strip("%")).strip() for t in LIKES]
    return list(dict.fromkeys([t for t in out if t] + list(EXTRA_TERMS)))


def echo_date(v):
    """ECHO 날짜 → YYYY-MM-DD. 'MM/DD/YYYY'·'YYYY-MM-DD'·'DD-MON-YY(YY)'. 못 읽으면 None."""
    s = str(v or "").strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        y, mo, d = int(m.group(3)), int(m.group(1)), int(m.group(2))
    else:
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?", s)
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            m = re.fullmatch(r"(\d{1,2})-([A-Za-z]{3})-(\d{2}|\d{4})", s)
            if not m or m.group(2).upper() not in MONTHS3:
                return None
            y = int(m.group(3)) + (2000 if len(m.group(3)) == 2 else 0)
            mo, d = MONTHS3[m.group(2).upper()], int(m.group(1))
    try:
        return dt.date(y, mo, d).isoformat()
    except ValueError:
        return None


def money(v):
    """'$12,000'·'12000'·12000.0 → 12000(정수 달러). 없거나 못 읽으면 None."""
    if v is None or v == "":
        return None
    s = re.sub(r"[$,\s]", "", str(v))
    try:
        return int(round(float(s)))
    except ValueError:
        return None


def robots_ok(get):
    """echodata.epa.gov robots.txt가 쓸 경로를 막지 않는지. 4xx(없음)는 허용, 5xx·406·429·연결 실패는 None(이번 실행 건너뜀)."""
    try:
        r = get(ECHO + "/robots.txt", headers=UA, timeout=30)
    except Exception:  # noqa: BLE001
        return None
    if 400 <= r.status_code < 500 and r.status_code not in (406, 429):      # 12-17: 406(요청 꼴 탓)·429(호출 제한)는 미확인
        return True
    if r.status_code != 200:
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(r.text.splitlines())
    paths = ("/echo/echo_rest_services.get_facilities", "/echo/echo_rest_services.get_qid", "/echo/dfr_rest_services.get_dfr")
    # 12-17: 이 수집기 이름에 더해 AI 수집기 이름·모든 로봇(*)까지, 3.12 robotparser와 RFC 9309 둘 다 허용해야 읽는다.
    # echodata.epa.gov robots.txt의 'Disallow: *'를 3.12 robotparser는 못 읽어 12-08부터 허용으로 봤다(탐침 12-17: RFC 9309로는 전부 막힘)
    return all(rp.can_fetch(UA_NAME, p) for p in paths) and all(robots_rfc.allowed_both(r.text, robots_rfc.OUR_AGENTS, p) for p in paths)


class Throttled(RuntimeError):
    pass


# 12-17: ECHO 웹 서비스(echodata.epa.gov)는 robots.txt 'Disallow: *'로 모든 수집기를 막는다(3.12 robotparser는 못 읽어 12-08부터 읽어 왔다 —
# #1972로 멈춤). EPA가 같은 시설 줄을 주 1회 공식 내려받기 파일(ECHO Exporter, echo.epa.gov/files/echodownloads — robots 허용)로 낸다.
# 탐침(12-17 mode:zip-header): echo_exporter.zip 428MB · ETag·Last-Modified 있음 · 안의 ECHO_EXPORTER.csv 2066MB·325만 줄·133칸.
# 웹 서비스 칸 이름(FacName 등)으로 바꿔 fact_rows·compact·summary를 그대로 쓴다(사실 줄 id가 같다). 상세 보고서(DFR)는 웹 서비스라 부르지 않는다.
EXPORTER = "https://echo.epa.gov/files/echodownloads/echo_exporter.zip"
EXPORTER_CSV = "ECHO_EXPORTER.csv"
EXPORTER_MAX_BYTES = 900 * 1024 * 1024
EXPORTER_COLS = {"RegistryID": "REGISTRY_ID", "FacName": "FAC_NAME", "FacStreet": "FAC_STREET", "FacCity": "FAC_CITY", "FacState": "FAC_STATE",
                 "FacZip": "FAC_ZIP", "FacCounty": "FAC_COUNTY", "FacComplianceStatus": "FAC_COMPLIANCE_STATUS", "FacSNCFlg": "FAC_SNC_FLG",
                 "FacQtrsWithNC": "FAC_QTRS_WITH_NC", "FacInspectionCount": "FAC_INSPECTION_COUNT", "FacDateLastInspection": "FAC_DATE_LAST_INSPECTION",
                 "FacDateLastInformalAction": "FAC_DATE_LAST_INFORMAL_ACTION", "FacFormalActionCount": "FAC_FORMAL_ACTION_COUNT",
                 "FacDateLastPenalty": "FAC_DATE_LAST_PENALTY", "FacTotalPenalties": "FAC_TOTAL_PENALTIES",
                 "CAAComplianceStatus": "CAA_COMPLIANCE_STATUS", "CAADateLastFormalAction": "CAA_DATE_LAST_FORMAL_ACTION",
                 "CAALastPenaltyDate": "CAA_LAST_PENALTY_DATE", "CWAComplianceStatus": "CWA_COMPLIANCE_STATUS",
                 "RCRAComplianceStatus": "RCRA_COMPLIANCE_STATUS", "RCRAPenalties": "RCRA_PENALTIES", "CAAHpvFlag": "CAA_HPV_FLAG"}
EXPORTER_NEED = ("REGISTRY_ID", "FAC_NAME")
DFR_ON = False          # 상세 보고서(get_dfr)는 웹 서비스(robots.txt가 막음) — 12-17부터 부르지 않는다


def exporter_robots(get):
    """echo.epa.gov robots.txt가 내려받기 파일을 막지 않는지(옛 robotparser·RFC 9309 모두). 4xx(406·429 빼고)는 없음 = 허용, 그 밖은 None."""
    try:
        r = get("https://echo.epa.gov/robots.txt", headers={**UA, "Accept": "text/plain, */*;q=0.8"}, timeout=30)
    except Exception:  # noqa: BLE001
        return None
    if 400 <= r.status_code < 500 and r.status_code not in (406, 429):
        return True
    if r.status_code != 200:
        return None
    return robots_rfc.allowed_both(r.text, robots_rfc.OUR_AGENTS, EXPORTER)


def exporter_rows(lines, beat_of, term_list=None):
    """ECHO_EXPORTER.csv 줄(머리 포함) → (웹 서비스 칸 이름의 시설 줄 목록, 이름 규칙에서 빠진 수). 낱말은 시설 이름에 포함되면(대소문자 무시)."""
    import csv
    tl = [t for t in (term_list or terms()) if t]
    rx = re.compile("|".join(re.escape(t) for t in sorted(tl, key=len, reverse=True)), re.I)
    reader = csv.reader(lines)
    head = next(reader, None) or []
    idx = {name: i for i, name in enumerate(h.strip().strip('"') for h in head)}
    missing = [c for c in EXPORTER_NEED if c not in idx]
    if missing:
        raise ValueError(f"칸 없음 {','.join(missing)}")
    cols = {k: idx[v] for k, v in EXPORTER_COLS.items() if v in idx}
    name_i = idx["FAC_NAME"]
    out, dropped = {}, 0
    for row in reader:
        if len(row) <= name_i:
            continue
        name = row[name_i]
        hits = [m.group(0).upper() for m in rx.finditer(name)]
        if not hits:
            continue
        company = beat_of(name)
        if not company or any(x.search(name) for x, _ in EXCLUDE):
            dropped += 1
            continue
        f = {k: (row[i].strip() if i < len(row) else "") for k, i in cols.items()}
        rid = str(f.get("RegistryID") or "").strip()
        if not rid:
            continue
        out.setdefault(rid, {**{k: f.get(k) for k in (*KEEP, "CAAHpvFlag")}, "company": company,
                             "terms": [t for t in tl if t.upper() in name.upper()][:4]})
    return list(out.values()), dropped


# 12-17: EPA 연방 집행 사건(ICIS FE&C) — 주 1회 공식 내려받기(case_downloads.zip, 탐침 78MB·22개 CSV). 피고·시설 이름이 출입처 미국 법인인
# 사건만: 새 사건(상태일 180일 안 A, 그 밖 C)과 새 결론(합의·명령 — 제출·확정일 180일 안 A). 사건 보고서 주소는 내려받기 설명서의 꼴
# (https://echo.epa.gov/enforcement-case-report?id=사건 번호).
CASES = "https://echo.epa.gov/files/echodownloads/case_downloads.zip"
CASES_MAX_BYTES = 300 * 1024 * 1024
CASE_RECENT_DAYS = 180
CASE_PAGE = "https://echo.epa.gov/enforcement-case-report?id={case}"
CASE_SOURCE = "EPA 연방 집행 사건(ICIS FE&C)"


def _csv_rows(zf, name):
    import csv
    import io
    member = next((i for i in zf.infolist() if i.filename.upper().endswith(name.upper())), None)
    if member is None:
        raise ValueError(f"{name} 없음")
    raw = zf.open(member)
    reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=""))
    head = [h.strip().strip('"') for h in next(reader, None) or []]
    return head, reader


def case_rows(zf, beat_of, today, term_list=None):
    """case_downloads.zip(열린 ZipFile) → (사실 줄, 맞은 사건 수). 피고(CASE_DEFENDANTS)·시설(CASE_FACILITIES) 이름 → 출입처."""
    tl = [t for t in (term_list or terms()) if t]
    rx = re.compile("|".join(re.escape(t) for t in sorted(tl, key=len, reverse=True)), re.I)
    hits = {}

    def scan(name, cols, where):
        head, reader = _csv_rows(zf, name)
        idx = {c: head.index(c) for c in cols if c in head}
        if "CASE_NUMBER" not in idx or cols[1] not in idx:
            raise ValueError(f"{name} 칸 없음")
        for row in reader:
            nm = row[idx[cols[1]]] if idx[cols[1]] < len(row) else ""
            if not nm or not rx.search(nm):
                continue
            company = beat_of(nm)
            if not company or any(x.search(nm) for x, _ in EXCLUDE):
                continue
            case = row[idx["CASE_NUMBER"]].strip()
            h = hits.setdefault(case, {"company": company, "names": [], "facility": None})
            if nm not in h["names"]:
                h["names"].append(nm[:120])
            if where == "fac" and not h["facility"]:
                h["facility"] = {k: (row[idx[k]].strip() if k in idx and idx[k] < len(row) else "") for k in ("CITY", "STATE_CODE", "LOCATION_ADDRESS")}
    scan("CASE_DEFENDANTS.csv", ("CASE_NUMBER", "DEFENDANT_NAME"), "def")
    scan("CASE_FACILITIES.csv", ("CASE_NUMBER", "FACILITY_NAME", "CITY", "STATE_CODE", "LOCATION_ADDRESS"), "fac")
    if not hits:
        return [], 0
    cases = {}
    head, reader = _csv_rows(zf, "CASE_ENFORCEMENTS.csv")
    want = ("CASE_NUMBER", "CASE_NAME", "STATE_CODE", "ACTIVITY_TYPE_DESC", "ACTIVITY_STATUS_DESC", "ACTIVITY_STATUS_DATE", "CASE_STATUS_DATE",
            "ENF_OUTCOME_DESC", "TOTAL_PENALTY_ASSESSED_AMT", "LEAD", "ENF_SUMMARY_TEXT")
    idx = {c: head.index(c) for c in want if c in head}
    if "CASE_NUMBER" not in idx:
        raise ValueError("CASE_ENFORCEMENTS.csv 칸 없음")
    for row in reader:
        case = row[idx["CASE_NUMBER"]].strip() if idx["CASE_NUMBER"] < len(row) else ""
        if case in hits:
            cases[case] = {k: (row[i].strip() if i < len(row) else "") for k, i in idx.items()}
    concl = {}
    head, reader = _csv_rows(zf, "CASE_ENFORCEMENT_CONCLUSIONS.csv")
    want = ("CASE_NUMBER", "ENF_CONCLUSION_ID", "ENF_CONCLUSION_NAME", "SETTLEMENT_LODGED_DATE", "SETTLEMENT_ENTERED_DATE", "PRIMARY_LAW",
            "FED_PENALTY_ASSESSED_AMT", "STATE_LOCAL_PENALTY_AMT", "SEP_AMT", "COMPLIANCE_ACTION_COST")
    idx = {c: head.index(c) for c in want if c in head}
    if "CASE_NUMBER" in idx and "ENF_CONCLUSION_ID" in idx:
        for row in reader:
            case = row[idx["CASE_NUMBER"]].strip() if idx["CASE_NUMBER"] < len(row) else ""
            if case in hits:
                concl.setdefault(case, []).append({k: (row[i].strip() if i < len(row) else "") for k, i in idx.items()})
    recent = (today - dt.timedelta(days=CASE_RECENT_DAYS)).isoformat()
    rows = []
    for case, h in hits.items():
        c = cases.get(case) or {}
        st = STATE_KO.get((c.get("STATE_CODE") or (h["facility"] or {}).get("STATE_CODE") or "").upper(),
                          c.get("STATE_CODE") or (h["facility"] or {}).get("STATE_CODE") or "미국")
        fac = h["facility"] or {}
        base = {"source": "echocase", "state": st, "company": h["company"], "facility": (c.get("CASE_NAME") or ", ".join(h["names"][:2]))[:160],
                "address": ", ".join(x for x in (fac.get("LOCATION_ADDRESS"), fac.get("CITY")) if x)[:120],
                "case": case, "url": CASE_PAGE.format(case=case), "names": h["names"][:4],
                "reason": " · ".join(x for x in (f"사건 종류 {c['ACTIVITY_TYPE_DESC']}" if c.get("ACTIVITY_TYPE_DESC") else "",
                                                 f"상태 {c['ACTIVITY_STATUS_DESC']}" if c.get("ACTIVITY_STATUS_DESC") else "",
                                                 f"결과 {c['ENF_OUTCOME_DESC']}" if c.get("ENF_OUTCOME_DESC") else "",
                                                 f"주도 {c['LEAD']}" if c.get("LEAD") else "",
                                                 f"요약 {c['ENF_SUMMARY_TEXT'][:240]}" if c.get("ENF_SUMMARY_TEXT") else "") if x)}
        day = echo_date(c.get("ACTIVITY_STATUS_DATE")) or echo_date(c.get("CASE_STATUS_DATE"))
        pen = money(c.get("TOTAL_PENALTY_ASSESSED_AMT"))
        rows.append({**base, "id": f"echocase:{case}:case", "noticeType": f"EPA 연방 집행 사건 {case}" + (f"(상태일 {day})" if day else "")
                     + (f" · 부과 벌금 합 ${pen:,}" if pen else ""), "tier": "A" if day and day >= recent else "C", **({"posted": day} if day else {})})
        for k in concl.get(case, []):
            d = echo_date(k.get("SETTLEMENT_ENTERED_DATE")) or echo_date(k.get("SETTLEMENT_LODGED_DATE"))
            fed, stl, sep, cac = (money(k.get(x)) for x in ("FED_PENALTY_ASSESSED_AMT", "STATE_LOCAL_PENALTY_AMT", "SEP_AMT", "COMPLIANCE_ACTION_COST"))
            money_bits = " · ".join(x for x in (f"연방 벌금 ${fed:,}" if fed else "", f"주·지방 벌금 ${stl:,}" if stl else "",
                                                f"환경 보완 사업(SEP) ${sep:,}" if sep else "", f"이행 비용 ${cac:,}" if cac else "") if x)
            rows.append({**base, "id": f"echocase:{case}:concl:{k.get('ENF_CONCLUSION_ID')}",
                         "noticeType": f"EPA 연방 집행 사건 {case} 결론(합의·명령) {k.get('ENF_CONCLUSION_NAME') or ''}".strip()
                         + (f" · 제출 {echo_date(k.get('SETTLEMENT_LODGED_DATE'))}" if echo_date(k.get("SETTLEMENT_LODGED_DATE")) else "")
                         + (f" · 확정 {echo_date(k.get('SETTLEMENT_ENTERED_DATE'))}" if echo_date(k.get("SETTLEMENT_ENTERED_DATE")) else "")
                         + (f" · {money_bits}" if money_bits else "") + (f" · 법 {k['PRIMARY_LAW']}" if k.get("PRIMARY_LAW") else ""),
                         "tier": "A" if d and d >= recent else "C", **({"posted": d} if d else {})})
    return rows, len(hits)


def same_file(head, url, fs):
    """HEAD 머리로 지난번 받은 파일과 같은지 — ETag가 같거나, Last-Modified와 크기가 같으면 True.
    12-18 08:02 실행: 내려받기 파일(echo_exporter.zip 428MB)이 12-13자 그대로인데 조건부 요청에 304가 아니라 200으로 통째 다시 받았다.
    HEAD를 못 쓰면(없음·예외·200 아님) False — 그때는 지금처럼 조건부 GET."""
    if head is None or not (fs.get("etag") or fs.get("lastModified")):
        return False
    try:
        r = head(url, headers=UA, timeout=TIMEOUT, allow_redirects=True)
    except Exception:  # noqa: BLE001
        return False
    if getattr(r, "status_code", 0) != 200:
        return False
    h = getattr(r, "headers", None) or {}
    if fs.get("etag") and h.get("ETag") and h.get("ETag") == fs["etag"]:
        return True
    if fs.get("lastModified") and h.get("Last-Modified") == fs["lastModified"]:
        size = h.get("Content-Length")
        return not fs.get("bytes") or not size or str(size) == str(fs["bytes"])
    return False


def cases(get, beat_of, file_state=None, *, today=None, term_list=None, max_bytes=CASES_MAX_BYTES, head=None):
    """연방 집행 사건 내려받기 → (사실 줄, 원천 상태, 새 파일 상태). 파일이 그대로면(304) 줄 없음(직전 기억 그대로)."""
    import tempfile
    import zipfile
    today = today or dt.date.today()
    check = {"source": CASE_SOURCE, "status": "ok", "returned": 0, "via": "download"}
    fs = dict(file_state or {})
    allowed = exporter_robots(get)
    if allowed is not True:
        return [], {**check, "status": "failed" if allowed is None else "blocked",
                    "error": "robots.txt 못 읽음" if allowed is None else "robots.txt가 막음 — 읽지 않음"}, fs
    if same_file(head, CASES, fs):
        return [], {**check, "unchanged": True, "note": f"주간 파일 그대로(HEAD · {fs.get('lastModified') or '?'})"}, fs
    headers = dict(UA)
    if fs.get("etag"):
        headers["If-None-Match"] = fs["etag"]
    if fs.get("lastModified"):
        headers["If-Modified-Since"] = fs["lastModified"]
    try:
        r = get(CASES, headers=headers, timeout=TIMEOUT, stream=True)
    except Exception as e:  # noqa: BLE001
        return [], {**check, "status": "failed", "error": f"내려받기 {type(e).__name__}"}, fs
    if r.status_code == 304:
        return [], {**check, "unchanged": True, "note": f"주간 파일 그대로({fs.get('lastModified') or '?'})"}, fs
    if r.status_code != 200:
        return [], {**check, "status": "failed", "error": f"내려받기 HTTP {r.status_code}"}, fs
    h = getattr(r, "headers", None) or {}
    with tempfile.TemporaryFile() as fh:
        n = 0
        for chunk in r.iter_content(1 << 20):
            n += len(chunk)
            if n > max_bytes:
                return [], {**check, "status": "failed", "error": f"파일이 {max_bytes >> 20}MB를 넘음 — 읽지 않음"}, fs
            fh.write(chunk)
        fh.seek(0)
        try:
            with zipfile.ZipFile(fh) as zf:
                rows, matched = case_rows(zf, beat_of, today, term_list)
        except (zipfile.BadZipFile, ValueError) as e:
            return [], {**check, "status": "failed", "error": f"파일 꼴 {str(e)[:40] or type(e).__name__}"}, fs
    return rows, {**check, "returned": len(rows), "cases": matched, "note": f"주간 파일 {h.get('Last-Modified') or '?'}"}, \
        {"etag": h.get("ETag"), "lastModified": h.get("Last-Modified"), "bytes": n}


def exporter_facilities(get, beat_of, file_state=None, *, term_list=None, max_bytes=EXPORTER_MAX_BYTES, head=None):
    """ECHO 공식 내려받기 파일 → (시설 목록, 원천 상태, 새 파일 상태{etag, lastModified, checkedAt}). 파일이 그대로면(304) 시설 목록은 []
    (직전 시설 줄·사실 줄을 그대로 둔다 — 새 사실 없음). 실패는 상태로만."""
    import tempfile
    import zipfile
    check = {"source": "EPA ECHO 집행·준수 이력", "status": "ok", "returned": 0, "via": "exporter"}
    fs = dict(file_state or {})
    allowed = exporter_robots(get)
    if allowed is not True:
        return [], {**check, "status": "failed" if allowed is None else "blocked",
                    "error": "robots.txt 못 읽음" if allowed is None else "robots.txt가 막음 — 읽지 않음"}, fs
    if same_file(head, EXPORTER, fs):
        return [], {**check, "unchanged": True, "note": f"주간 파일 그대로(HEAD · {fs.get('lastModified') or '?'})"}, fs
    headers = dict(UA)
    if fs.get("etag"):
        headers["If-None-Match"] = fs["etag"]
    if fs.get("lastModified"):
        headers["If-Modified-Since"] = fs["lastModified"]
    try:
        r = get(EXPORTER, headers=headers, timeout=TIMEOUT, stream=True)
    except Exception as e:  # noqa: BLE001
        return [], {**check, "status": "failed", "error": f"내려받기 {type(e).__name__}"}, fs
    if r.status_code == 304:
        return [], {**check, "unchanged": True, "note": f"주간 파일 그대로({fs.get('lastModified') or '?'})"}, fs
    if r.status_code != 200:
        return [], {**check, "status": "failed", "error": f"내려받기 HTTP {r.status_code}"}, fs
    h = getattr(r, "headers", None) or {}
    with tempfile.TemporaryFile() as fh:
        n = 0
        for chunk in r.iter_content(1 << 20):
            n += len(chunk)
            if n > max_bytes:
                return [], {**check, "status": "failed", "error": f"파일이 {max_bytes >> 20}MB를 넘음 — 읽지 않음"}, fs
            fh.write(chunk)
        fh.seek(0)
        try:
            with zipfile.ZipFile(fh) as zf:
                member = next((i for i in zf.infolist() if i.filename.upper().endswith(EXPORTER_CSV.upper())), None)
                if member is None:
                    return [], {**check, "status": "failed", "error": f"{EXPORTER_CSV} 없음"}, fs
                import io
                with zf.open(member) as raw:
                    facs, dropped = exporter_rows(io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=""), beat_of, term_list)
        except (zipfile.BadZipFile, ValueError) as e:
            return [], {**check, "status": "failed", "error": f"파일 꼴 {str(e)[:40] or type(e).__name__}"}, fs
    new_fs = {"etag": h.get("ETag"), "lastModified": h.get("Last-Modified"), "bytes": n}
    return facs, {**check, "returned": len(facs), "dropped": dropped, "note": f"주간 파일 {h.get('Last-Modified') or '?'}"}, new_fs


def call(get, sleep, url, params):
    """한 번 부르고, 429면 기다렸다 한 번만 다시. 또 429면 Throttled."""
    r = get(url, params=params, headers=UA, timeout=TIMEOUT)
    if r.status_code != 429:
        return r
    ra = str((getattr(r, "headers", None) or {}).get("Retry-After") or "")
    sleep(min(int(ra), 120) if ra.isdigit() else WAIT_429)
    r = get(url, params=params, headers=UA, timeout=TIMEOUT)
    if r.status_code == 429:
        raise Throttled("HTTP 429")
    return r


def _json(r):
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    try:
        doc = json.loads(r.text)
    except ValueError as e:
        raise RuntimeError("JSON 아님") from e
    res = doc.get("Results") if isinstance(doc, dict) else None
    if not isinstance(res, dict):
        raise RuntimeError("Results 없음")
    if res.get("Error"):
        raise RuntimeError(str((res["Error"] or {}).get("ErrorMessage") if isinstance(res["Error"], dict) else res["Error"])[:60])
    return res


def search(get, sleep, term):
    """시설 이름 낱말 하나 → (시설 줄 목록, 질의 줄 수). 실패는 예외."""
    res = _json(call(get, sleep, FACILITIES, {"output": "JSON", "p_fn": term, "responseset": str(PAGE)}))
    qid, total = res.get("QueryID"), int(res.get("QueryRows") or 0)
    facs = list(res.get("Facilities") or [])
    if not qid or not total:
        return facs, total
    facs = []
    for page in range(1, MAX_PAGES + 1):
        sleep(PAUSE)
        r2 = _json(call(get, sleep, QID, {"output": "JSON", "qid": qid, "pageno": str(page)}))
        rows = list(r2.get("Facilities") or [])
        facs += rows
        if len(facs) >= total or not rows:
            break
    return facs, total


def facilities(get, sleep, beat_of, term_list=None, start=0):
    """출입처 이름 규칙에 맞는 시설 줄(RegistryID로 겹침 제거) → (시설 목록, 원천 상태).
    start: 낱말 순서를 돌리는 시작 자리(호출 제한으로 멈춰도 날마다 다른 낱말부터 읽게)."""
    check = {"source": "EPA ECHO 집행·준수 이력", "status": "ok", "returned": 0}
    allowed = robots_ok(get)
    if allowed is not True:
        return [], {**check, "status": "failed" if allowed is None else "blocked",
                    "error": "robots.txt 못 읽음" if allowed is None else "robots.txt가 막음 — 읽지 않음"}
    out, errors, dropped, cut = {}, [], 0, 0
    tl = term_list or terms()
    tl = tl[start % len(tl):] + tl[:start % len(tl)] if tl else tl
    for i, term in enumerate(tl):
        if i:
            sleep(PAUSE)
        try:
            facs, total = search(get, sleep, term)
        except Throttled:
            left = len(tl) - i
            errors.append(f"호출 제한(HTTP 429) — {term}부터 낱말 {left}개는 다음 실행")
            errors += [f"{t} 안 읽음" for t in tl[i + 1:]]
            check["next"] = (start + i) % len(tl)       # 다음 실행은 여기서부터(원래 목록 자리)
            break
        except Exception as e:  # noqa: BLE001
            errors.append(f"{term} {str(e)[:40] or type(e).__name__}")
            continue
        cut += max(0, total - len(facs))
        for f in facs:
            rid = str(f.get("RegistryID") or "").strip()
            company = beat_of(f.get("FacName") or "")
            if not rid:
                continue
            if not company or any(rx.search(str(f.get("FacName") or "")) for rx, _ in EXCLUDE):
                dropped += 1
                continue
            out.setdefault(rid, {**{k: f.get(k) for k in KEEP}, "company": company, "terms": []})["terms"].append(term)
    check["returned"] = len(out)
    check["dropped"] = dropped
    if cut:
        check["cut"] = cut
    if errors:
        check.update(status="failed" if len(errors) == len(tl) else "partial", error="; ".join(errors[:3]))
    return list(out.values()), check


KEEP = ("RegistryID", "FacName", "FacStreet", "FacCity", "FacState", "FacZip", "FacCounty", "FacComplianceStatus", "FacSNCFlg", "FacQtrsWithNC",
        "FacInspectionCount", "FacDateLastInspection", "FacDateLastInformalAction", "FacFormalActionCount", "FacDateLastPenalty", "FacTotalPenalties",
        "CAAComplianceStatus", "CAADateLastFormalAction", "CAALastPenaltyDate", "CWAComplianceStatus", "RCRAComplianceStatus", "RCRAPenalties")
VIOLATION = re.compile(r"violation|noncomplian|non-complian|significant", re.I)
NO_VIOLATION = re.compile(r"no violation|no significant|^\s*$", re.I)


def compact(f):
    """저장용 시설 줄(기자 전용 저장소) — 지금 위반 표시를 화면에 보이려고."""
    return {"rid": str(f.get("RegistryID") or ""), "company": f.get("company"), "facility": str(f.get("FacName") or "")[:120],
            "state": STATE_KO.get(str(f.get("FacState") or "").upper(), str(f.get("FacState") or "")), "city": str(f.get("FacCity") or "")[:60],
            "status": str(f.get("FacComplianceStatus") or "")[:80], "snc": str(f.get("FacSNCFlg") or "").upper() == "Y",
            "caa": str(f.get("CAAComplianceStatus") or "")[:80], "cwa": str(f.get("CWAComplianceStatus") or "")[:80], "rcra": str(f.get("RCRAComplianceStatus") or "")[:80],
            "qtrsNC": f.get("FacQtrsWithNC"), "penalties": money(f.get("FacTotalPenalties")), "lastPenalty": echo_date(f.get("FacDateLastPenalty")),
            "lastInspection": echo_date(f.get("FacDateLastInspection")), "lastInformal": echo_date(f.get("FacDateLastInformalAction")),
            "caaLastFormal": echo_date(f.get("CAADateLastFormalAction")),
            **({"hpv": True} if str(f.get("CAAHpvFlag") or "").upper() == "Y" else {})}


def dfr_summary(res):
    """상세 보고서(get_dfr Results) → 법령별 요약·위반 출처(허가·시설 번호) — ECHO 칸 그대로(번역 아님)."""
    ecs = (res or {}).get("EnforcementComplianceSummaries") or {}
    rows = []
    for x in ecs.get("Summaries") or []:
        if not isinstance(x, dict):
            continue
        rows.append({"statute": str(x.get("Statute") or "")[:12], "status": str(x.get("CurrentStatus") or "")[:80],
                     "insp": x.get("Inspections"), "informal": x.get("InformalActions"), "formal": x.get("FormalActions"),
                     "penalties": str(x.get("TotalPenalties") or "")[:20], "qtrsSNC": x.get("QtrsInSNC"), "qtrsNC": x.get("QtrsInNC"),
                     "lastInspection": echo_date(x.get("LastInspection")) or (str(x.get("LastInspection"))[:20] if x.get("LastInspection") else None)})
    cs = (res or {}).get("ComplianceSummary") or {}
    srcs = []
    for x in cs.get("Source") or []:
        if not isinstance(x, dict):
            continue
        snc = str(x.get("CurrentSNC") or "").upper() in ("Y", "YES")
        if snc or (VIOLATION.search(str(x.get("Description") or "")) and not NO_VIOLATION.search(str(x.get("Description") or ""))):
            srcs.append({"statute": str(x.get("Statute") or "")[:12], "source": str(x.get("SourceID") or "")[:30], "snc": snc,
                         "desc": str(x.get("Description") or "")[:80], "qtrsNC": x.get("QtrsInNC")})
    return {"statutes": rows[:8], "sources": srcs[:8]}


def dfr(get, sleep, rid):
    """시설 하나의 상세 보고서 요약. 실패는 예외(Throttled 포함)."""
    return dfr_summary(_json(call(get, sleep, DFR, {"output": "JSON", "p_id": rid})))


def dfr_line(d):
    """법령별 요약 한 줄."""
    bits = []
    for x in (d or {}).get("statutes") or []:
        if not any(x.get(k) not in (None, "", "0", 0, "$0") for k in ("formal", "informal", "penalties", "qtrsSNC")) and NO_VIOLATION.search(x.get("status") or ""):
            continue
        part = [f"「{x['status']}」" if x.get("status") else ""]
        for k, ko in (("formal", "정식"), ("informal", "비정식"), ("insp", "점검")):
            if x.get(k) not in (None, "", "0", 0):
                part.append(f"{ko} {x[k]}")
        if x.get("penalties") not in (None, "", "$0", "0"):
            part.append(f"벌금 {x['penalties']}")
        if x.get("qtrsSNC") not in (None, "", "0", 0):
            part.append(f"SNC 분기 {x['qtrsSNC']}")
        bits.append(f"{STATUTE_KO.get(x['statute'], x['statute'])} " + " ".join(p for p in part if p))
    src = [f"{STATUTE_KO.get(x['statute'], x['statute'])} {x['source']}{' SNC' if x['snc'] else ''}" for x in (d or {}).get("sources") or [] if x.get("source")]
    return " / ".join(bits) + (f" · 위반 출처(허가·시설 번호) {', '.join(src[:4])}" if src else "")


def flagged(c):
    """지금 위반 표시(SNC·HPV·위반 확인 상태·대기/수질/폐기물 위반)가 있는 시설인지."""
    st = " ".join(str(c.get(k) or "") for k in ("status", "caa", "cwa", "rcra"))
    return bool(c.get("snc") or c.get("hpv") or re.search(r"high priority", st, re.I)
                or any(VIOLATION.search(str(c.get(k) or "")) and not NO_VIOLATION.search(str(c.get(k) or "")) for k in ("status", "caa", "cwa", "rcra")))


def summary(f):
    """집행·준수 요약 한 줄(ECHO 시설 줄 칸 그대로 — 번역 아님)."""
    bits = []
    if f.get("FacComplianceStatus"):
        bits.append(f"준수 상태 「{f['FacComplianceStatus']}」")
    for k, ko in (("CAAComplianceStatus", "대기(CAA)"), ("CWAComplianceStatus", "수질(CWA)"), ("RCRAComplianceStatus", "폐기물(RCRA)")):
        if f.get(k) and not NO_VIOLATION.search(str(f[k])):
            bits.append(f"{ko} 「{f[k]}」")
    if str(f.get("FacSNCFlg") or "").upper() == "Y":
        bits.append("중대 위반(SNC) 표시")
    if f.get("FacQtrsWithNC") not in (None, "", "0", 0):
        bits.append(f"최근 3년 중 위반 분기 {f['FacQtrsWithNC']}")
    pen = money(f.get("FacTotalPenalties"))
    if pen:
        bits.append(f"5년 벌금 합 ${pen:,}")
    if f.get("FacFormalActionCount") not in (None, "", "0", 0):
        bits.append(f"5년 정식 집행 조치 {f['FacFormalActionCount']}건")
    if f.get("FacInspectionCount") not in (None, "", "0", 0):
        bits.append(f"5년 점검 {f['FacInspectionCount']}건")
    return " · ".join(bits)


def fact_rows(facs):
    """시설 줄 → 사실 줄(notices 꼴). id에 날짜·상태가 들어가 바뀌면 새 id가 된다."""
    rows = []
    for f in facs:
        rid = str(f["RegistryID"])
        st = str(f.get("FacState") or "").upper()
        base = {"source": "echo", "state": STATE_KO.get(st, st or "미국"), "company": f["company"], "facility": str(f.get("FacName") or "")[:160],
                "address": ", ".join(x for x in (str(f.get("FacStreet") or "").strip(), str(f.get("FacCity") or "").strip()) if x),
                **({"county": str(f["FacCounty"]).title()} if f.get("FacCounty") else {}),
                "rid": rid, "url": DFR_PAGE.format(rid=rid), "reason": summary(f), "terms": list(f.get("terms") or [])}

        def add(kind, key, label, tier, day=None):
            rows.append({**base, "id": f"echo:{rid}:{kind}:{key}", "echoKind": kind, "noticeType": label, "tier": tier,
                         **({"posted": day} if day else {})})
        pd_raw = f.get("FacDateLastPenalty")
        if pd_raw:
            d = echo_date(pd_raw)
            amt = money(f.get("FacTotalPenalties"))
            add("pen", d or str(pd_raw), f"EPA ECHO 새 벌금(최근 벌금일 {d or pd_raw}{f' · 5년 벌금 합 ${amt:,}' if amt else ''})", "A", d)
        if str(f.get("FacSNCFlg") or "").upper() == "Y":
            add("snc", "Y", "EPA ECHO 중대 위반(SNC) 표시", "A")
        if re.search(r"high priority", str(f.get("CAAComplianceStatus") or ""), re.I):
            add("hpv", "Y", f"EPA ECHO 대기 고위험 위반(HPV) — 「{f['CAAComplianceStatus']}」", "A")
        elif str(f.get("CAAHpvFlag") or "").upper() == "Y":          # 12-17 내려받기 파일은 HPV를 따로 칸(CAA_HPV_FLAG)으로 준다
            add("hpv", "Y", "EPA ECHO 대기 고위험 위반(HPV) 표시", "A")
        fa = f.get("CAADateLastFormalAction")
        if fa:
            d = echo_date(fa)
            add("caafa", d or str(fa), f"EPA ECHO 대기(CAA) 정식 집행 조치(최근 조치일 {d or fa})", "B", d)
        inf = f.get("FacDateLastInformalAction")
        if inf:
            d = echo_date(inf)
            add("inf", d or str(inf), f"EPA ECHO 위반 통지 등 비정식 조치(최근 조치일 {d or inf})", "B", d)
        status = str(f.get("FacComplianceStatus") or "").strip()
        if status and VIOLATION.search(status) and not NO_VIOLATION.search(status):
            add("st", re.sub(r"\W+", "-", status.lower())[:40], f"EPA ECHO 준수 상태 「{status}」", "B")
        insp = f.get("FacDateLastInspection")
        if insp:
            d = echo_date(insp)
            add("insp", d or str(insp), f"EPA ECHO 새 점검(최근 점검일 {d or insp})", "C", d)
    return rows


def stale(x, now):
    days = STALE_DAYS.get(x.get("echoKind"))
    return bool(days and x.get("posted") and x["posted"] < (now.date() - dt.timedelta(days=days)).isoformat())
