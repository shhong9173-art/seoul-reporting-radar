"""국립전파연구원 적합성평가(전파인증) — 출입처 상호의 새 인증과 인증 처분을 올라온 날 잡는다(12-18).

⚠ 12-18 21:17 첫 실제 실행: robots.txt가 요청 간격(Crawl-delay) 86400초 — 하루 한 번만 부르라는 뜻이라 이 수집기는 읽지 않고 멈췄다
(robots_allows가 5초 넘는 간격을 막음). 정기 실행에서는 꺼 둔다(kr_fuel_watch.RADIO_ON=False). 규칙이 바뀌면 다시 켠다.

근거: 12-16 경쟁지 단독 「현대차, 로봇 두뇌 모델 'RION' 첫 전파인증…대량생산 기반 확보」는 적합성평가 공개 기록이 출처인데 레이더에
이 원천이 없었다(역추적 '같은 회사 항목만'). 전파를 쓰는 새 기기(로봇·차량 통신 모듈·스마트키·충전기·레이더 센서)는 출시 전에
적합성평가를 받고, 그 기록(날짜·구분·기자재명칭·모델명·상호·제조국가)이 공개된다.

탐침(12-18 20:53·21:01, GitHub에서 로그인 없이 GET만 — scripts/rra_probe.py):
- robots.txt: / · /ko/ 허용(실행마다 다시 본다).
- 새 인증 목록 https://www.rra.go.kr/ko/license/A_b_newlist.do — 한 쪽 10건, 쪽 넘김은 GET cpage. 칸: 날짜·구분·기자재명칭·모델명·상호·
  제조국가. 기자재명칭 링크가 상세 창 /ko/license/A_b_popup.do?app_no=…(GET). 모델명은 길면 '...'로 잘린다(상세에 전체).
- 처분 목록 https://www.rra.go.kr/ko/license/A_d_list.do — 칸: 번호·상호·인증/등록/수정 번호·모델명·처분일자·조치결과·첨부·소비자고지.
  글 링크 /ko/license/A_d_list_view.do?nb_seq=…(GET). 상호도 길면 잘린다.
- 검색 양식(A_c_search·S_c_search)은 POST라 쓰지 않는다.

규칙
- 새 인증 목록은 첫 쪽부터 읽어, 지난 실행에 본 인증(app_no)만 나온 쪽이나 지난 실행 가장 늦은 날짜보다 이틀 넘게 이른 쪽에서 멈춘다.
  한 실행 MAX_PAGES쪽까지 — 그 아래 새 인증은 '못 읽음'으로 남긴다(0건 아님). 첫 실행은 FIRST_PAGES쪽(기준선이지만 날짜가 지난 14일
  안이면 새 항목 — AGENTS.md 12-01).
- 상호에서 (주)·주식회사 같은 꼬리를 떼고 출입처 이름과 같을 때만 출입처(부분 일치·계열사 아님 — 현대오토에버·HL클레무브 등은 넣지 않음).
  잘린 상호('...')는 앞부분이 출입처 이름과 맞으면 상세 창의 전체 상호로 다시 확인한다(맞지 않으면 버린다).
- 등급: 기자재명칭·모델명에 화제성 낱말(로봇·휴머노이드·드론·UAM·위성·자율주행 등)이 있으면 A, 나머지 출입처 인증은 B.
  처분 목록의 출입처 줄은 A(조치 결과 그대로 — 인증 취소·시정·판매 중지 등).
- 요청 간격 GAP초, 상세 창은 한 실행 DETAIL_BUDGET개. HTTP 429·403이면 그 실행은 거기서 멈추고(다시 두드리지 않는다) 남은 것은 다음 실행.
- 전파인증은 출시 확정이 아니다. 결과는 기자 전용 저장소(kr-fuel의 radioCerts 구역)로만, 공개 로그는 건수만.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import time
import urllib.robotparser

import robots_rfc

HOST = "https://www.rra.go.kr"
NEWLIST = HOST + "/ko/license/A_b_newlist.do"
POPUP = HOST + "/ko/license/A_b_popup.do?app_no="
DISP_LIST = HOST + "/ko/license/A_d_list.do"
DISP_VIEW = HOST + "/ko/license/A_d_list_view.do?nb_seq="
ROBOTS = HOST + "/robots.txt"
SOURCE = "국립전파연구원 적합성평가(전파인증) 새 목록·처분 목록"
UA = "seoul-reporting-radar"
HEADERS = {"User-Agent": f"{UA} (newsroom research; radio certification list)", "Accept-Language": "ko,en;q=0.8"}
FIRST_PAGES = 15        # 첫 실행: 최근 150건
MAX_PAGES = 40          # 그 뒤 한 실행(본 적 있는 인증만 나오는 쪽에서 멈춤)
DISP_PAGES = 2          # 처분 목록은 앞 두 쪽(한 쪽 10건, 처분은 하루 몇 건)
DETAIL_BUDGET = 8       # 한 실행에 여는 상세 창·처분 글
DETAIL_TRIES = 3
GAP = 2.5
THROTTLED = ("HTTP 429", "HTTP 403")
KEEP_DAYS = 180
SEEN_MAX = 4000         # 쪽 넘김을 멈추는 데 쓰는 본 인증 번호(가장 최근 것부터)
RECENT_NEW_DAYS = 14
FLOOR_DAYS = 2

# 출입처 상호(꼬리 뗀 꼴) → 출입처 이름. 계열사(현대오토에버·현대로템·HL클레무브·포스코퓨처엠 등)는 넣지 않는다(AGENTS.md).
NAMES = {
    "현대자동차": "현대차", "HYUNDAI MOTOR COMPANY": "현대차", "HYUNDAI MOTOR": "현대차",
    "기아": "기아", "기아자동차": "기아", "KIA CORPORATION": "기아", "KIA": "기아",
    "현대모비스": "현대모비스", "HYUNDAI MOBIS": "현대모비스",
    "현대위아": "현대위아", "HYUNDAI WIA": "현대위아",
    "에이치엘만도": "HL만도", "HL만도": "HL만도", "만도": "HL만도", "HL MANDO": "HL만도",
    "한국지엠": "한국GM", "GM KOREA": "한국GM",
    "케이지모빌리티": "KG모빌리티", "KG모빌리티": "KG모빌리티",
    "르노코리아": "르노코리아", "르노코리아자동차": "르노코리아",
    "메르세데스벤츠코리아": "메르세데스-벤츠 코리아",
    "비엠더블유코리아": "BMW코리아", "BMW코리아": "BMW코리아",
    "폭스바겐그룹코리아": "폭스바겐코리아",
    "혼다코리아": "혼다코리아",
    "한국타이어앤테크놀로지": "한국타이어", "넥센타이어": "넥센타이어", "금호타이어": "금호타이어",
    "엘에스일렉트릭": "LS일렉트릭", "LS일렉트릭": "LS일렉트릭", "LS ELECTRIC": "LS일렉트릭",
    "엘에스전선": "LS전선", "LS전선": "LS전선",
    "에이치디현대일렉트릭": "HD현대일렉트릭", "HD현대일렉트릭": "HD현대일렉트릭",
    "대한전선": "대한전선",
    "한화솔루션": "한화솔루션",
    "엘지화학": "LG화학", "LG화학": "LG화학",
    "포스코": "포스코", "포스코홀딩스": "포스코홀딩스",
    "현대제철": "현대제철",
    "두산에너빌리티": "두산에너빌리티",
    "고려아연": "고려아연",
    "에쓰오일": "S-OIL", "S-OIL": "S-OIL", "지에스칼텍스": "GS칼텍스", "GS칼텍스": "GS칼텍스",
    "에스케이이노베이션": "SK이노베이션", "SK이노베이션": "SK이노베이션",
    "롯데케미칼": "롯데케미칼", "금호석유화학": "금호석유화학",
    "에이치디현대오일뱅크": "HD현대오일뱅크", "HD현대오일뱅크": "HD현대오일뱅크",
    "오씨아이": "OCI", "OCI": "OCI",
}
TAIL = re.compile(r"\(주\)|㈜|주식\s*회사|\(유\)|유한\s*회사|\(株\)|株式會社|\bco\.?,?\s*ltd\.?|\bcorporation\b|\bcorp\.?|\binc\.?|\blimited\b|\bltd\.?", re.I)
BUZZ = re.compile(r"로봇|휴머노이드|드론|UAM|도심\s*항공|비행체|위성|자율\s*주행|로보\s*택시|웨어러블|착용\s*로봇|ROBOT|HUMANOID|DRONE|SATELLITE|AUTONOMOUS", re.I)
DATE = re.compile(r"(20\d{2})[-./](\d{1,2})[-./](\d{1,2})")
CUT = re.compile(r"(?:\.\.\.|…)\s*$")


class Throttled(RuntimeError):
    pass


def norm(name):
    s = TAIL.sub("", html.unescape(str(name or "")))
    return re.sub(r"[\s.,·\-()\[\]]", "", s).upper()


BEAT = {norm(k): v for k, v in NAMES.items()}


def beat_of(firm):
    """(출입처 이름, 확실한가). 잘린 상호는 앞부분이 맞는 출입처 이름이 하나뿐일 때 (이름, False) — 상세로 다시 확인."""
    raw = str(firm or "").strip()
    if CUT.search(raw):
        base = norm(CUT.sub("", raw))
        if len(base) < 3:
            return None, False
        hits = {v for k, v in BEAT.items() if k.startswith(base) or base.startswith(k) and len(k) >= 3}
        return (hits.pop(), False) if len(hits) == 1 else (None, False)
    name = BEAT.get(norm(raw))
    return (name, True) if name else (None, False)


def plain(raw):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw or "")).replace("\xa0", " ")).strip()


def ymd(text):
    m = DATE.search(str(text or ""))
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ""


def parse_list(page):
    """새 인증 목록 → [{appNo, date, kind, device, model, firm, nation}] (칸 6개·날짜·상세 번호가 있는 줄만)."""
    out = []
    for row in re.findall(r"<tr\b[^>]*>([\s\S]*?)</tr>", page or "", re.I):
        cells = re.findall(r"<td\b[^>]*>([\s\S]*?)</td>", row, re.I)
        if len(cells) < 6:
            continue
        app = re.search(r"A_b_popup\.do\?app_no=(\w{1,40})", cells[2])
        date = ymd(plain(cells[0]))
        if not app or not date:
            continue
        out.append({"appNo": app.group(1), "date": date, "kind": plain(cells[1])[:20], "device": plain(cells[2])[:160],
                    "model": plain(cells[3])[:160], "firm": plain(cells[4])[:120], "nation": plain(cells[5])[:40]})
    return out


def parse_disp_list(page):
    """처분 목록 → [{seq, firm, certNo, model, date, result, notice}] (글 번호 링크가 있는 줄만)."""
    out = []
    for row in re.findall(r"<tr\b[^>]*>([\s\S]*?)</tr>", page or "", re.I):
        cells = re.findall(r"<td\b[^>]*>([\s\S]*?)</td>", row, re.I)
        seq = re.search(r"A_d_list_view\.do\?nb_seq=(\d+)", row)
        if len(cells) < 6 or not seq:
            continue
        out.append({"seq": seq.group(1), "firm": plain(cells[1])[:120], "certNo": plain(cells[2])[:80], "model": plain(cells[3])[:120],
                    "date": ymd(plain(cells[4])), "result": plain(cells[5])[:80], "notice": plain(cells[7])[:60] if len(cells) > 7 else ""})
    return out


def pairs(page):
    """상세 창·처분 글의 표 → {머리 낱말(빈칸 없앰): 값}."""
    got = {}
    for row in re.findall(r"<tr\b[^>]*>([\s\S]*?)</tr>", page or "", re.I):
        cells = re.findall(r"<(th|td)\b[^>]*>([\s\S]*?)</\1>", row, re.I)
        for (t1, k), (t2, v) in zip(cells, cells[1:]):
            if t1.lower() == "th" and t2.lower() == "td":
                key = plain(k).replace(" ", "")[:30]
                if key and key not in got:
                    got[key] = plain(v)[:300]
    return got


def pick(got, *keys):
    for k in keys:
        for key, v in got.items():
            if k in key and v:
                return v
    return ""


def parse_popup(page):
    got = pairs(page)
    return {"firmFull": pick(got, "상호", "신청인")[:120], "deviceFull": pick(got, "기자재명칭", "기기명칭")[:200],
            "modelFull": pick(got, "모델명")[:200], "certNo": pick(got, "인증번호", "등록번호", "인증/등록번호")[:80],
            "maker": pick(got, "제조자", "제조사")[:120], "nation": pick(got, "제조국")[:40], "certDate": ymd(pick(got, "인증일", "등록일", "일자")),
            "fields": len(got)}


def parse_disp_view(page):
    got = pairs(page)
    return {"firmFull": pick(got, "상호", "업체")[:120], "reason": pick(got, "처분사유", "위반", "사유")[:300],
            "result": pick(got, "조치결과", "처분내용", "처분")[:120], "fields": len(got)}


def classify(rec):
    if rec.get("disposition"):
        return "A", f"전파인증 처분({rec.get('result') or '조치 결과 미확인'})"
    text = " ".join(str(rec.get(k) or "") for k in ("device", "model", "deviceFull", "modelFull"))
    m = BUZZ.search(text)
    if m:
        return "A", f"화제성 낱말 '{m.group(0)}'"
    return "B", "출입처 새 전파인증"


ROBOTS_RETRY_WAIT = 10.0


def robots_allows(session, sleep=time.sleep):
    """(읽어도 되나, 메모). kr_free_repair.robots_allows와 같은 규칙 — 없으면 허용, 막으면 불가, 서버 오류·접속 실패는 이번 실행 보류."""
    paths = (NEWLIST, POPUP + "1", DISP_LIST, DISP_VIEW + "1")
    r = None
    for attempt in (1, 2):
        try:
            r = session.get(ROBOTS, headers=HEADERS, timeout=20)
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                return False, f"robots.txt 확인 실패({type(e).__name__})"
            sleep(ROBOTS_RETRY_WAIT)
            continue
        if 500 <= r.status_code < 600 and attempt == 1:
            sleep(ROBOTS_RETRY_WAIT)
            continue
        break
    body = getattr(r, "text", "") or ""
    if (400 <= r.status_code < 500 and r.status_code not in (406, 429)) or (r.status_code == 200 and "<html" in body[:400].lower()):
        return True, "robots.txt 없음"
    if r.status_code != 200:
        return False, f"robots.txt 확인 실패(HTTP {r.status_code})"
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(body.splitlines())
    if not all(rp.can_fetch(UA, u) for u in paths):
        return False, "robots.txt가 이 경로를 막음"
    if not all(robots_rfc.allowed_both(body, robots_rfc.OUR_AGENTS, u) for u in paths):
        return False, "robots.txt가 이 경로를 막음(AI 수집기 이름 또는 RFC 9309 규칙)"
    delay = rp.crawl_delay(UA)
    if delay and float(delay) > 5:
        return False, f"robots.txt 요청 간격 {delay}초 — 한 실행에 여러 쪽을 읽을 수 없음"
    return True, "robots.txt 허용"


def _get(session, url):
    r = session.get(url, headers=HEADERS, timeout=40)
    if r.status_code in (429, 403):
        raise Throttled(f"HTTP {r.status_code}")
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    try:
        r.encoding = r.apparent_encoding if not r.encoding or r.encoding.lower() == "iso-8859-1" else r.encoding
    except Exception:  # noqa: BLE001 — 테스트용 응답
        pass
    return r.text


def collect(prev, now, session, *, sleep=time.sleep):
    """prev: 지난 doc['radioCerts'] 또는 None. 돌려줌: (radioCerts 구역 또는 None, 점검 한 줄)."""
    stamp = now.isoformat(timespec="seconds")
    baseline = not (prev or {}).get("seen")     # 목록을 한 번도 못 읽었으면(첫 실행이 호출 제한으로 멈춘 경우 포함) 아직 기준선
    prev = prev or {}
    seen = [s for s in prev.get("seen") or [] if isinstance(s, str)]
    seen_set = set(seen)
    seen_disp = [s for s in prev.get("seenDisp") or [] if isinstance(s, str)]
    seen_disp_set = set(seen_disp)
    items = {x["id"]: x for x in prev.get("items") or [] if isinstance(x, dict) and x.get("id")}
    check = {"source": SOURCE, "status": "ok", "pages": 0, "rows": 0, "newRows": 0, "newBeat": 0, "dispRows": 0, "newDisp": 0}
    allowed, robots_note = robots_allows(session, sleep=sleep)
    check["robots"] = robots_note
    if not allowed:
        check.update(status="failed", error=robots_note)
        return (dict(prev, stale=True) if prev else None), check
    latest_prev = prev.get("latest")
    floor = (dt.date.fromisoformat(latest_prev) - dt.timedelta(days=FLOOR_DAYS)).isoformat() if latest_prev else None
    listed, errors, throttled, stop = [], [], "", None
    limit = FIRST_PAGES if baseline else MAX_PAGES
    for n in range(1, limit + 1):
        if n > 1:
            sleep(GAP)
        try:
            rows = parse_list(_get(session, NEWLIST if n == 1 else f"{NEWLIST}?cpage={n}"))
        except Throttled as e:
            throttled = str(e)
            break
        except Exception as e:  # noqa: BLE001
            errors.append(f"새 목록 {n}쪽 {str(e)[:50] or type(e).__name__}")
            break
        if not rows:
            if n == 1:
                errors.append("새 목록 1쪽에 줄이 없음(형식 변경 의심)")
            else:
                stop = "목록 끝"
            break
        check["pages"] = n
        listed += rows
        if not baseline and all(r["appNo"] in seen_set for r in rows):
            stop = "본 인증만 나온 쪽"
            break
        if floor and all(r["date"] < floor for r in rows):
            stop = f"{floor}보다 이른 쪽"
            break
    if not baseline and not stop and not errors and not throttled and check["pages"] >= MAX_PAGES:
        check["truncated"] = True    # 한 실행 쪽 한도 — 그 아래 새 인증은 못 읽음(0건 아님)
    if errors and not listed:
        check.update(status="failed", error="; ".join(errors))
        return (dict(prev, stale=True) if prev else None), check
    check["rows"] = len(listed)
    recent_from = (now.date() - dt.timedelta(days=RECENT_NEW_DAYS)).isoformat()
    dates = [r["date"] for r in listed] + ([latest_prev] if latest_prev else [])
    latest = max(dates) if dates else None
    for r in listed:
        if r["appNo"] in seen_set:
            continue
        seen.append(r["appNo"])
        seen_set.add(r["appNo"])
        check["newRows"] += 1
        company, sure = beat_of(r["firm"])
        if not company:
            continue
        announce = not baseline or r["date"] >= recent_from
        rec = {"id": f"rra:{r['appNo']}", **r, "company": company, "firstSeen": stamp, "isNew": bool(announce),
               "baseline": not announce, "detail": "pending", "url": POPUP + r["appNo"], **({} if sure else {"nameCheck": True})}
        items[rec["id"]] = rec
    budget = DETAIL_BUDGET
    todo = [x for x in items.values() if not x.get("disposition") and (x.get("detail") == "pending" or
            (x.get("detail") == "failed" and (x.get("detailTries") or 0) < DETAIL_TRIES))]
    todo.sort(key=lambda x: str(x.get("date") or ""), reverse=True)     # 최근 것부터
    todo.sort(key=lambda x: 0 if x.get("nameCheck") else 1)               # 잘린 상호 확인이 먼저(안정 정렬)
    for rec in todo:
        if budget <= 0 or throttled:
            break
        budget -= 1
        sleep(GAP)
        try:
            d = parse_popup(_get(session, rec["url"]))
        except Throttled as e:
            throttled = str(e)
            break
        except Exception as e:  # noqa: BLE001
            rec["detail"] = "failed"
            rec["detailTries"] = (rec.get("detailTries") or 0) + 1
            rec["detailError"] = str(e)[:50] or type(e).__name__
            continue
        rec.update({k: v for k, v in d.items() if v and k != "fields"}, detail="ok")
        rec.pop("detailError", None)
        if rec.pop("nameCheck", None):
            company, sure = beat_of(d.get("firmFull") or "")
            if not (company and sure):
                items.pop(rec["id"], None)      # 잘린 상호가 출입처가 아니었다
                continue
            rec["company"] = company
    # 처분 목록(앞 DISP_PAGES쪽)
    disp_errors = []
    for n in range(1, (DISP_PAGES if not throttled else 0) + 1):
        sleep(GAP)
        try:
            rows = parse_disp_list(_get(session, DISP_LIST if n == 1 else f"{DISP_LIST}?cpage={n}"))
        except Throttled as e:
            throttled = str(e)
            break
        except Exception as e:  # noqa: BLE001
            disp_errors.append(f"처분 목록 {n}쪽 {str(e)[:50] or type(e).__name__}")
            break
        if n == 1 and not rows:
            disp_errors.append("처분 목록 1쪽에 줄이 없음(형식 변경 의심)")
            break
        check["dispRows"] += len(rows)
        fresh = [r for r in rows if r["seq"] not in seen_disp_set]
        for r in fresh:
            seen_disp.append(r["seq"])
            seen_disp_set.add(r["seq"])
            check["newDisp"] += 1
            company, sure = beat_of(r["firm"])
            if not company:
                continue
            announce = not baseline or (r["date"] or "") >= recent_from
            rec = {"id": f"rrad:{r['seq']}", **r, "disposition": True, "company": company, "firstSeen": stamp, "isNew": bool(announce),
                   "baseline": not announce, "url": f"{DISP_VIEW}{r['seq']}&nb_type=5"}
            if not sure:      # 잘린 상호는 처분 글에서 전체 상호로 확인 — 못 열면 다음 실행에서 다시(본 글로 치지 않음)
                v = None
                if budget > 0 and not throttled:
                    budget -= 1
                    sleep(GAP)
                    try:
                        v = parse_disp_view(_get(session, rec["url"]))
                    except Throttled as e:
                        throttled = str(e)
                    except Exception:  # noqa: BLE001
                        v = None
                if not v:
                    seen_disp.remove(r["seq"])
                    seen_disp_set.discard(r["seq"])
                    check["newDisp"] -= 1
                    continue
                company, sure = beat_of(v.get("firmFull") or "")
                if not (company and sure):
                    continue
                rec.update(company=company, firmFull=v.get("firmFull"), **({"reason": v["reason"]} if v.get("reason") else {}))
            items[rec["id"]] = rec
        if not baseline and fresh != rows:     # 본 글이 섞인 쪽 — 그 뒤는 볼 필요 없다
            break
    if disp_errors:
        check["dispError"] = "; ".join(disp_errors)
    if throttled:
        check["throttled"] = throttled
    for rec in items.values():
        rec["tier"], rec["why"] = classify(rec)
    if errors or disp_errors or throttled or check.get("truncated"):
        check["status"] = "partial"
        why = errors + ([f"쪽 한도({MAX_PAGES}쪽) — 그 아래 새 인증 못 읽음(0건 아님)"] if check.get("truncated") else []) \
            + ([f"{throttled} 호출 제한 — 다음 실행에 이어 읽음"] if throttled else [])
        if why:
            check["error"] = "; ".join(why)
    check["newBeat"] = sum(1 for x in items.values() if x.get("firstSeen") == stamp and not x.get("disposition"))
    check["newBeatDisp"] = sum(1 for x in items.values() if x.get("firstSeen") == stamp and x.get("disposition"))
    if stop:
        check["stop"] = stop
    keep_from = (now.date() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    kept = sorted((x for x in items.values() if str(x.get("date") or x.get("firstSeen") or "")[:10] >= keep_from),
                  key=lambda x: (str(x.get("date") or ""), x["id"]), reverse=True)
    return {"source": SOURCE, "generatedAt": stamp, "since": prev.get("since") or stamp, "latest": latest,
            "items": kept, "seen": seen[-SEEN_MAX:], "seenDisp": seen_disp[-600:],
            "rules": ["전파인증(적합성평가)은 전파를 쓰는 기기를 팔기 전에 받는 인증이다 — 출시·양산 확정이 아니다.",
                      "상호가 출입처 이름과 같을 때만 출입처 인증(계열사·부분 일치 제외). 기자재명칭은 제도상 기기 분류 이름이라 제품 이름이 아니다 — 모델명·상세로 무엇인지 본다.",
                      "처분 목록은 인증 취소·시정·판매 중지 같은 행정 조치다 — 조치 결과와 처분 사유는 원문 그대로."]}, check
