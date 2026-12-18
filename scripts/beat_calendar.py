"""출입처 일정 달력 — 앞으로 열릴 출입처 일정을 미리 모은다(12-04 기자 '전부 다 바로 시작해 너가 추천한대로').

왜: 레이더는 '바뀐 것'을 잡는 도구라 미리 잡힌 일정(창업주 기일·창립 n주년·실적 발표 예정·IR·주총·공시 기한)을 따로 보지 않았다.
기자가 보낸 출입처 체크리스트(일간·주간·월간·분기·연간 캘린더·기념일)의 핵심이 이 달력이다.

원천(모두 공개 자료)
1) 고정 일정(data/beat_calendar.json): 창업주·선대회장 기일과 회사가 기념하는 창립기념일 — 줄마다 출처 URL, 출처끼리 엇갈리면 넣지 않음.
   공시 기한은 자본시장법(사업보고서 90일·분기·반기 45일)으로 계산한다(주말·공휴일이면 다음 영업일 — 민법 제161조).
2) DART 출입처 공시(list.json, 최근 LOOKBACK_DAYS일): 기업설명회(IR)개최·결산실적공시 예고·주주총회 소집(결의·공고) —
   원문(document.xml) 앞부분의 '일시·예정일' 칸에서 날짜를 읽는다. 못 읽으면 날짜 없이 '원문 확인'으로 남긴다(0건 아님).
3) DART 기업개황(company.json est_dt, 12-06) + 정기보고서(사업·반기) I. 회사의 개요 '설립일자': 출입처 법인 설립일 → 5·10단위 '법인 설립 n주년'만(기획 기사 준비용).
   기업개황과 보고서가 다르면(현대모비스 07-01 ↔ 06-25) 보고서 날짜를 쓰고 둘 다 적는다.
   회사가 기념하는 창립기념일과 다를 수 있다(분할 신설 법인은 분할일) — 줄마다 그렇게 적는다. 고유번호별 캐시, 석 달에 한 번만 다시 묻는다.

결과: digests/beat_calendar_latest.json(공개 저장소 — 공시·연혁·법령만 담는다). 워커 radar_today '앞으로 14일 · 출입처 일정' 칸.
규칙: 회사 일정은 바뀔 수 있다(IR·주총 연기). 공시에 적힌 날짜만 쓰고, 날짜를 만들지 않는다. 조회 실패는 0건이 아니라 미확인.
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
SCHEMA = "beat_calendar/v1"
FIXED = ROOT / "data" / "beat_calendar.json"
OUT = ROOT / "digests" / "beat_calendar_latest.json"
LIST_API = "https://opendart.fss.or.kr/api/list.json"
COMPANY_API = "https://opendart.fss.or.kr/api/company.json"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; beat calendar)"}
LOOKBACK_DAYS = 45     # 이 기간에 낸 공시의 앞날 일정
# 12-04 첫 실행(push, 건수만): 일정 공시 대부분이 지난 IR(3분기 실적 설명회)이라 원문 예산 30건이 지난 일정에 쓰였고, 지난 일정은 결과에서
# 빠져 다음 실행에 또 읽혔다(날짜 못 읽은 공시 27건 = 대부분 '아직 안 읽음'). 이제 읽은 공시는 날짜가 지났어도 접수번호 캐시에 남기고,
# 원문은 새 접수부터 읽는다. 파서가 바뀌면(PARSER) 날짜 못 읽은 것만 다시 읽는다
PARSER = 3
AHEAD_DAYS = 400       # 고정 일정을 펼치는 범위(다가오는 5·10단위 주년을 1년 넘게 본다)
DOC_BUDGET = 30        # 한 실행에 여는 원문 수(앞서 읽은 접수번호는 다시 안 연다)
PAUSE = 0.4
KEEP_PAST_DAYS = 2     # 지난 일정은 이틀 뒤 뺀다
# 12-06: 법인 설립일(DART 기업개황). 현대모비스 2025 사업보고서 '설립일자: 법인 등기부등본 상 1977년 6월 25일'(20260309001878) → 2027-06-25 50주년.
# 손으로 넣는 창립기념일(data/beat_calendar.json)은 출처가 엇갈리면 뺐다(현대차·기아) — 설립일은 공식 등기일이라 '법인 설립'으로 따로 적는다
EST_REFRESH_DAYS = 90  # 설립일은 안 바뀐다 — 석 달에 한 번만 다시 묻는다
EST_BUDGET = 40        # 한 실행에 묻는 기업개황 수
EST_SOURCE = "DART 정기보고서 '설립일자'·기업개황 설립일"
# 12-06 첫 운영 실행: DART 기업개황(est_dt)이 현대모비스를 1977-07-01로 줬는데 사업보고서는 '법인 등기부등본 상 설립일자 1977년 6월 25일'.
# 기업개황만 믿으면 안 된다 — 회사가 낸 정기보고서(사업·반기) I. 회사의 개요 '설립일자'를 읽어 맞춰 보고, 보고서 날짜를 쓴다(다르면 둘 다 적음).
# 한 번 읽으면 접수번호와 함께 남긴다(설립일자는 안 바뀜). 못 찾으면 더 새 보고서가 나왔을 때만 다시 본다.
EST_DOC_BUDGET = 12     # 한 실행에 여는 정기보고서 원문 수(다가오는 5·10단위 회사 먼저)
EST_DOC_SECONDS = 90
EST_TOTAL_SECONDS = 300
FOUND_RX = [
    # '다. 설립일자 및 존속기간 법인 등기부등본 상 당사의 설립일자는 '1977년 6월 25일''(현대모비스)·'다. 설립 일자 - 당사는 1976년 12월 10일에'(금호석유화학)
    re.compile(r"설립\s*일\s*자[^0-9]{0,60}?(\d{4})\s*[.\-년]\s*(\d{1,2})\s*[.\-월]\s*(\d{1,2})"),
    re.compile(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일\s*(?:에\s*)?설립되"),
]

# 출입처(지분공시 감시와 같은 목록 + 비상장 공모채 발행사) — DART 법인명
try:
    import governance_watch as gw
    BEAT_NAMES = [n for _, names in gw.BEATS for n in names] + ["HD현대오일뱅크"]
except Exception:  # noqa: BLE001 — 시험에서 모듈 없이도 돈다
    gw = None
    BEAT_NAMES = []
# 화면 이름(기자가 쓰는 이름)
SHOW = {"현대자동차": "현대차", "한국타이어앤테크놀로지": "한국타이어", "엘에스일렉트릭": "LS일렉트릭", "S-Oil": "S-OIL", "태광": "태광산업"}
# 태광산업(DART 00153393 — dart_beat_monitor 11-04 확인): 지분공시 목록 이름 '태광'은 DART 표에 없다
EXTRA_CODES = {"태광": "00153393"}

KINDS = [
    ("IR", re.compile(r"기업설명회\s*\(?\s*IR\s*\)?\s*개최")),
    ("실적 발표 예정", re.compile(r"결산실적\s*공시\s*예고|실적\s*발표\s*예고|영업\s*\(?잠정\)?\s*실적\s*공시\s*예고")),
    ("주총", re.compile(r"주주총회\s*소집\s*(?:결의|공고)|임시\s*주주총회")),
]
LABELS = {
    "IR": r"개최\s*일\s*시|개최\s*일\s*자|일\s*시|일\s*자|개최\s*예정\s*일",
    "실적 발표 예정": r"공시\s*예정\s*일(?:\s*시)?|발표\s*예정\s*일(?:\s*시)?|예정\s*일\s*시|예정\s*일",
    "주총": r"(?:주주총회|총회)?\s*(?:개최\s*)?일\s*시|일\s*자",
}
PURPOSE = re.compile(r"(?:개최\s*목적|IR\s*목적|목\s*적)\s*[:：]?\s*(.{4,80}?)(?=\s+(?:\d\.|[가-하]\.|참가\s*대상|개최\s*방법|개최\s*장소|주요\s*내용|$))")
DATE = re.compile(r"(20\d{2})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*일?")
# 12-18: 현대모비스 「[기재정정]주주총회소집결의」의 '정정일자 2026-12-18'을 '일자' 라벨로 읽어 주총을 12-18로 띄웠다(실제 2027-01-14 09:00).
# 라벨 바로 앞이 정정·기준·결의·결정·제출·작성·보고·공시·변경이면 일정 날짜가 아니다.
NOT_EVENT_LABEL = re.compile(r"(?:정정|기준|결의|결정|제출|작성|보고|공시|변경)\s*$")
TEMP_MEETING = re.compile(r"구\s*분\s*[|:：]?\s*임시\s*주주총회")
TIME = re.compile(r"(오전|오후|AM|PM)?\s*(\d{1,2})\s*(?:[:시]\s*(\d{2})?\s*분?)")


def load_holidays(path=ROOT / "data" / "kr_holidays.json"):
    try:
        return frozenset(json.loads(Path(path).read_text(encoding="utf-8")).get("dates") or [])
    except (OSError, ValueError):
        return frozenset()


def kst_now():
    return dt.datetime.now(KST)


def show_name(name):
    return SHOW.get(name, name)


def add_days(d, n):
    return d + dt.timedelta(days=n)


def next_business_day(d, holidays=frozenset()):
    """주말·공휴일이면 다음 영업일(민법 제161조: 기간 말일이 토요일·공휴일이면 그 다음 날 만료)."""
    while d.weekday() >= 5 or d.isoformat() in holidays:
        d = add_days(d, 1)
    return d


def fixed_events(spec, today, *, ahead=AHEAD_DAYS, holidays=frozenset()):
    """고정 일정(기일·창립·공시 기한) → 오늘(이틀 전)부터 ahead일 안의 날짜들."""
    start, end = add_days(today, -KEEP_PAST_DAYS), add_days(today, ahead)
    out = []
    for e in spec.get("events", []):
        for y in range(start.year, end.year + 1):
            try:
                d = dt.date(y, int(e["month"]), int(e["day"]))
            except (KeyError, ValueError):
                continue
            if not (start <= d <= end):
                continue
            n = y - int(e["year"]) if e.get("year") else None
            if n is not None and n <= 0:
                continue
            unit = "주기" if e.get("kind") == "기일" else "주년"
            out.append({"id": f"{e['id']}:{y}", "date": d.isoformat(), "time": "", "kind": e.get("kind", ""),
                        "company": "·".join(e.get("companies", [])), "title": e.get("title", ""),
                        "n": n, "nLabel": f"{n}{unit}" if n else "", "round": bool(n and n % 5 == 0),
                        "detail": e.get("note", ""), "url": e.get("source", ""), "source": "고정 일정(출처 확인)"})
    for e in spec.get("deadlines", []):
        for y in range(start.year - 1, end.year + 1):
            try:
                mm, dd = [int(x) for x in str(e["periodEnd"]).split("-")]
                base = dt.date(y, mm, dd)
            except (KeyError, ValueError):
                continue
            due = add_days(base, int(e["days"]))
            shown = next_business_day(due, holidays)
            if not (start <= shown <= end):
                continue
            out.append({"id": f"{e['id']}:{base.isoformat()}", "date": shown.isoformat(), "time": "", "kind": "공시 기한",
                        "company": "출입처 전체", "title": e.get("title", ""), "n": None, "nLabel": "", "round": False,
                        "detail": e.get("basis", "") + ("" if shown == due else f" · 법정 말일 {due.isoformat()}이 주말·공휴일이라 다음 영업일"),
                        "url": "https://www.law.go.kr/법령/자본시장과금융투자업에관한법률", "source": "법령 계산"})
    return out


def establishments(get, key, codes, previous, today, *, sleep=time.sleep):
    """출입처 법인 설립일(OpenDART 기업개황 est_dt) → ({고유번호: {company, estDt, checked}}, 점검 줄). 실패는 앞서 받은 값을 지킨다."""
    old = dict((previous or {}).get("established") or {})
    if not codes:
        return old, {"source": "DART 기업개황(법인 설립일)", "status": "unset" if not key else "failed",
                     "error": "DART_API_KEY 없음" if not key else "고유번호 없음", "kept": len(old)}
    fresh_from = add_days(today, -EST_REFRESH_DAYS).isoformat()
    table, failed, nodate = {}, [], []
    asked = cached = 0
    for name, code in codes.items():
        o = old.get(code)
        if o and (o.get("checked", "") >= fresh_from or not key or asked >= EST_BUDGET):
            table[code] = {**o, "company": show_name(name)}
            cached += 1
            continue
        if not key or asked >= EST_BUDGET:
            continue
        asked += 1
        try:
            body = get(COMPANY_API, params={"crtfc_key": key, "corp_code": code}, headers=UA, timeout=20).json()
        except Exception as e:  # noqa: BLE001
            failed.append(f"{show_name(name)}({type(e).__name__})")
            if o:
                table[code] = o
            sleep(PAUSE)
            continue
        st = str(body.get("status") or "")
        raw = re.sub(r"\D", "", str(body.get("est_dt") or ""))
        est = None
        if len(raw) == 8:
            try:
                est = dt.date(int(raw[:4]), int(raw[4:6]), int(raw[6:])).isoformat()
            except ValueError:
                est = None
        if st != "000":
            failed.append(f"{show_name(name)}(DART {st})")
            if o:
                table[code] = o
        else:
            if not est:
                nodate.append(show_name(name))
            keep = {"report": o["report"]} if o and o.get("report") and o.get("estDt") == est else {}   # 보고서 대조 결과는 기업개황이 그대로면 남긴다
            table[code] = {"company": show_name(name), "estDt": est, "checked": today.isoformat(), **keep}
        sleep(PAUSE)
    check = {"source": "DART 기업개황(법인 설립일)", "status": "unset" if not key else ("partial" if failed else "ok"),
             "companies": len(codes), "asked": asked, "cached": cached, "failed": failed, "noDate": nodate,
             "left": sum(1 for c in codes.values() if c not in table)}
    if not key:
        check["error"] = "DART_API_KEY 없음 — 앞서 받은 설립일만"
    return table, check


def founding_in(texts):
    """정기보고서 글(여러 파일) → ('YYYY-MM-DD', 인용) 또는 None. '회사의 개요'가 든 본문 파일부터, '설립일자' 꼴 → '…에 설립되었' 꼴 순.
    종속회사 표의 '설립일' 칸(XII. 상세표 — '설립일 | 주소 | …')은 '설립일자'가 아니라 안 잡힌다."""
    order = sorted(texts, key=lambda t: "회사의 개요" not in t)
    for rx in FOUND_RX:
        for t in order:
            for m in rx.finditer(t):
                try:
                    d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                except ValueError:
                    continue
                if 1880 <= d.year <= dt.date.today().year:
                    return d.isoformat(), re.sub(r"\s+", " ", t[max(0, m.start() - 10): m.end() + 4]).strip()[:100]
    return None


def due_for_report(t, today, ahead=AHEAD_DAYS):
    """기업개황 설립일로 보아 달력 범위 안에 5·10단위 주년이 있는가(보고서 대조를 먼저 할 곳)."""
    if not t.get("estDt"):
        return False
    est = dt.date.fromisoformat(t["estDt"])
    start, end = add_days(today, -KEEP_PAST_DAYS), add_days(today, ahead)
    return any((y - est.year) > 0 and (y - est.year) % 5 == 0 and start <= dt.date(y, est.month, min(est.day, 28 if est.month == 2 else est.day)) <= end
               for y in range(start.year, end.year + 1))


def verify_founding(table, codes, get, key, today, *, documents, plain, sleep=time.sleep, clock=time.monotonic):
    """정기보고서(사업·반기) '설립일자'를 읽어 table[code]['report']에 남긴다 → 점검 줄. 다가오는 5·10단위 회사 먼저, 실행당 EST_DOC_BUDGET건."""
    import rating_history as rh   # 정기보고서 목록(최근 400일 사업·반기)·시간 제한을 같이 쓴다
    show = {c: show_name(n) for n, c in (codes or {}).items()}
    todo = []
    for code, t in table.items():
        r = t.get("report") or {}
        if r.get("readAt") and r["readAt"] >= add_days(today, -30).isoformat():
            continue            # 30일 안에 읽어 봤다(찾았든 못 찾았든) — 목록도 다시 안 묻는다
        if t.get("estDt") and code in show and not r.get("date"):
            todo.append(code)
    todo.sort(key=lambda c: (not due_for_report(table[c], today), c))
    read = found = conflict = 0
    failed, notfound = [], []
    began = clock()
    seen = set()
    for code in todo:
        if read >= EST_DOC_BUDGET or clock() - began > EST_TOTAL_SECONDS:
            break
        seen.add(code)
        st, reps = rh.periodic_reports(get, key, code, today, sleep=sleep)
        if st != "ok":
            failed.append(f"{show[code]}({reps})")
            continue
        if not reps:
            notfound.append(f"{show[code]}(정기보고서 없음)")
            continue
        rcept, report = reps[0]
        if (table[code].get("report") or {}).get("rcept") == rcept:
            continue            # 이 보고서에선 이미 못 찾았다 — 새 보고서가 나오면 다시
        read += 1
        try:
            texts = [plain(d) for d in rh._with_alarm(EST_DOC_SECONDS, lambda: documents(get, key, rcept))]
        except Exception as e:  # noqa: BLE001
            failed.append(f"{show[code]}({getattr(e, 'reason', type(e).__name__)})")
            sleep(PAUSE)
            continue
        got = founding_in(texts)
        rec = {"rcept": rcept, "reportName": report, "readAt": today.isoformat(), "date": None, "quote": ""}
        if got:
            rec["date"], rec["quote"] = got
            found += 1
            conflict += rec["date"] != table[code]["estDt"]
        else:
            notfound.append(show[code])
        table[code]["report"] = rec
        sleep(PAUSE)
    left = len([c for c in todo if c not in seen])
    return {"source": "DART 정기보고서 설립일자(기업개황 대조)", "status": "partial" if failed else "ok", "read": read, "found": found,
            "differs": sorted(show[c] for c, t in table.items() if c in show and (t.get("report") or {}).get("date") not in (None, t.get("estDt"))),
            "notFound": notfound, "failed": failed, "left": left}


def establishment_events(table, spec, today, *, ahead=AHEAD_DAYS):
    """법인 설립 n주년 — 5·10단위만(해마다 넣으면 달력이 붐빈다). 손으로 넣은 창립기념일과 같은 해 설립이면 뺀다(같은 일을 두 번 적지 않는다)."""
    start, end = add_days(today, -KEEP_PAST_DAYS), add_days(today, ahead)
    manual = {(c, int(e["year"])) for e in spec.get("events", []) if e.get("kind") == "창립" and e.get("year") for c in e.get("companies", [])}
    # 12-06: 회사가 다른 해를 창립으로 치는 곳(금호석유화학 1970 ↔ 법인 1976-12-10 '50주년')은 법인 설립 n주년을 만들지 않는다 — 기획 기사에 잘못 쓰인다
    elsewhere = {x.get("company") for x in spec.get("foundedElsewhere", [])}
    out = []
    for code, t in sorted(table.items()):
        if not t.get("estDt") or t.get("company") in elsewhere:
            continue
        rep_ = t.get("report") or {}
        # 회사 정기보고서의 '설립일자'가 있으면 그 날짜(회사가 공시한 날), 없으면 기업개황
        est = dt.date.fromisoformat(rep_.get("date") or t["estDt"])
        if (t.get("company"), est.year) in manual:
            continue
        url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rep_['rcept']}" if rep_.get("date") else ""
        if not rep_.get("date"):
            detail = f"DART 기업개황 설립일 {t['estDt']} — 회사 정기보고서 '설립일자'는 아직 못 맞춰 봄"
        elif rep_["date"] == t["estDt"]:
            detail = f"설립일 {rep_['date']} — {rep_.get('reportName', '정기보고서')} '설립일자'와 DART 기업개황이 같음"
        else:
            detail = (f"{rep_.get('reportName', '정기보고서')} '설립일자' {rep_['date']} · DART 기업개황 설립일 {t['estDt']} — 두 날짜가 다름(회사 확인)")
        detail += " · 회사가 기념하는 창립기념일과 다를 수 있음(분할 신설 법인은 분할일)"
        for y in range(start.year, end.year + 1):
            n = y - est.year
            if n <= 0 or n % 5:
                continue
            try:
                d = dt.date(y, est.month, est.day)
            except ValueError:          # 2월 29일 설립
                d = dt.date(y, 2, 28)
            if not (start <= d <= end):
                continue
            out.append({"id": f"est:{code}:{y}", "date": d.isoformat(), "time": "", "kind": "설립", "company": t["company"],
                        "title": f"{t['company']} 법인 설립", "n": n, "nLabel": f"{n}주년", "round": True,
                        "detail": detail, "quote": rep_.get("quote", ""), "url": url, "source": EST_SOURCE})
    return out


def parse_event_date(text, kind, filed):
    """원문 글(공백 정리)에서 일정 날짜·시각 → (YYYY-MM-DD, 'HH:MM' 또는 '', 인용) 또는 None.
    라벨('일시'·'예정일') 뒤 80자 안의 날짜만 본다. 접수일 30일 전~150일 뒤 밖의 날짜는 버린다(작성일·기준일 오인 방지)."""
    lab = re.compile(rf"(?:{LABELS[kind]})\s*[:：]?")
    lo, hi = add_days(filed, -30), add_days(filed, 150)
    for m in lab.finditer(text or ""):
        if NOT_EVENT_LABEL.search(text[max(0, m.start() - 6): m.start()]):
            continue
        tail = text[m.end(): m.end() + 80]
        dm = DATE.search(tail)
        if not dm:
            continue
        try:
            d = dt.date(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
        except ValueError:
            continue
        if not (lo <= d <= hi):
            continue
        hhmm = ""
        tm = TIME.search(tail[dm.end(): dm.end() + 30])
        if tm and tm.group(2):
            h, mi = int(tm.group(2)), int(tm.group(3) or 0)
            if (tm.group(1) or "") in ("오후", "PM") and h < 12:
                h += 12
            if 0 <= h <= 23 and 0 <= mi <= 59:
                hhmm = f"{h:02d}:{mi:02d}"
        quote = re.sub(r"\s+", " ", text[m.start(): m.end() + dm.end() + 20]).strip()[:100]
        return d.isoformat(), hhmm, quote
    return None


def purpose_of(text):
    m = PURPOSE.search((text or "")[:4000])
    return re.sub(r"\s+", " ", m.group(1)).strip(" :·-")[:80] if m else ""


def kind_of(report_nm):
    for k, rx in KINDS:
        if rx.search(report_nm or ""):
            return k
    return None


def list_filings(get, key, code, start, end, *, sleep=time.sleep):
    """출입처 한 곳의 공시 목록(최대 3쪽). ('ok', rows) | ('failed', 사유)."""
    rows, page = [], 1
    while page <= 3:
        try:
            r = get(LIST_API, params={"crtfc_key": key, "corp_code": code, "bgn_de": start.strftime("%Y%m%d"),
                                      "end_de": end.strftime("%Y%m%d"), "page_no": page, "page_count": 100},
                    headers=UA, timeout=30)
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


def build(key, *, now=None, get=None, sleep=time.sleep, codes=None, spec=None, previous=None, holidays=frozenset(), documents=None):
    now = now or kst_now()
    today = now.date()
    spec = spec if spec is not None else json.loads(FIXED.read_text(encoding="utf-8"))
    events = fixed_events(spec, today, holidays=holidays)
    checks, filings = [], []
    prev = {e["rcept"]: e for e in (previous or {}).get("filingEvents", []) if e.get("rcept")}
    if documents is None:
        from dart_counterparty_watch import documents as documents_  # noqa: E402
        documents = documents_
    from dart_counterparty_watch import plain  # noqa: E402
    if key and codes:
        if get is None:
            import requests
            get = requests.get
        start = add_days(today, -LOOKBACK_DAYS)
        failed = []
        for name, code in codes.items():
            st, rows = list_filings(get, key, code, start, today, sleep=sleep)
            if st != "ok":
                failed.append(f"{show_name(name)}({rows})")
                continue
            for r in rows:
                k = kind_of(r.get("report_nm"))
                if k:
                    filings.append((name, k, r))
            sleep(PAUSE)
        checks.append({"source": "DART 출입처 공시 목록", "status": "partial" if failed else "ok",
                       "companies": len(codes), "failed": failed, "matched": len(filings)})
        read = unparsed = cached = docfail = 0
        out_f = []
        for name, k, r in sorted(filings, key=lambda t: t[2].get("rcept_no", ""), reverse=True):
            rcept = str(r.get("rcept_no") or "")
            filed = dt.datetime.strptime(str(r.get("rcept_dt") or today.strftime("%Y%m%d")), "%Y%m%d").date()
            # DART 보고서명은 뒤에 빈칸이 붙어 온다(12-04 화면: 「기업설명회(IR)개최(안내공시)              」) — 빈칸을 줄인다
            base = {"rcept": rcept, "company": show_name(name), "kind": k, "report": re.sub(r"\s+", " ", r.get("report_nm") or "").strip(),
                    "filed": filed.isoformat(), "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}"}
            old = prev.get(rcept)
            if old and old.get("parser") != PARSER and (not old.get("date") or re.match(r"일\s*자", old.get("quote") or "")
                                                       or (k == "주총" and old["date"] >= today.isoformat() and "임시" not in base["report"])):
                # 파서가 바뀌었으면 날짜 못 읽은 공시·맨 '일자' 라벨로 읽은 공시(12-18 정정일자 오인)는 다시 읽는다.
                # 12-19: 앞으로 열릴 주총도 — 파서 3이 원문의 '구분 임시주주총회'를 읽는데, 옛 파서로 읽은 동국제강·동국씨엠 12-29 주총이 '주주총회'로 남았다
                old = None
            if old and (old.get("date") or old.get("triesLeft", 1) <= 0):
                out_f.append({**old, **{k2: base[k2] for k2 in ("company", "kind", "report", "filed", "url")}})
                cached += 1
                continue
            if read >= DOC_BUDGET:
                out_f.append({**base, "date": None, "note": "원문 아직 안 읽음(다음 실행)", "triesLeft": (old or {}).get("triesLeft", 3)})
                continue
            read += 1
            try:
                text = " ".join(plain(d) for d in documents(get, key, rcept))
            except Exception as e:  # noqa: BLE001
                docfail += 1
                out_f.append({**base, "date": None, "note": f"원문 못 읽음({getattr(e, 'reason', type(e).__name__)})",
                              "triesLeft": (old or {}).get("triesLeft", 3) - 1})
                sleep(PAUSE)
                continue
            got = parse_event_date(text, k, filed)
            if got:
                d, hhmm, quote = got
                out_f.append({**base, "date": d, "time": hhmm, "quote": quote, "purpose": purpose_of(text) if k == "IR" else "", "parser": PARSER,
                              **({"temporary": True} if k == "주총" and TEMP_MEETING.search(text) else {})})
            else:
                unparsed += 1
                out_f.append({**base, "date": None, "note": "원문에서 일정 날짜를 못 읽음 — 원문 확인", "triesLeft": 0, "parser": PARSER})
            sleep(PAUSE)
        pending = sum(1 for f in out_f if f.get("note", "").startswith("원문 아직 안 읽음"))
        checks.append({"source": "DART 공시 원문(일정 날짜)", "status": "partial" if docfail else "ok",
                       "read": read, "cached": cached, "unparsed": unparsed, "failed": docfail, "pending": pending})
        filings_out = out_f
    else:
        checks.append({"source": "DART 출입처 공시 목록", "status": "unset" if not key else "failed",
                       "error": "DART_API_KEY 없음" if not key else "고유번호 없음"})
        filings_out = list((previous or {}).get("filingEvents", []))
    est_table, est_check = establishments(get, key, codes, previous, today, sleep=sleep)
    checks.append(est_check)
    if key and codes and est_table:
        checks.append(verify_founding(est_table, codes, get, key, today, documents=documents, plain=plain, sleep=sleep))
    events += establishment_events(est_table, spec, today)
    keep_from = add_days(today, -KEEP_PAST_DAYS).isoformat()
    # 접수번호 캐시: 날짜가 지난 일정 공시도 LOOKBACK 동안 남긴다(빼면 다음 실행에 또 읽는다) — 화면 일정에서만 뺀다
    filings_out = [f for f in filings_out if f.get("filed", "") >= add_days(today, -LOOKBACK_DAYS).isoformat()]
    seen = set()
    for f in sorted(filings_out, key=lambda x: x.get("rcept", ""), reverse=True):
        # 같은 회의를 소집결의·소집공고·정정으로 여러 번 낸다 — 회사·종류·날짜가 같으면 가장 새 공시 하나만
        if f.get("date") and f["date"] >= keep_from and (f["company"], f["kind"], f["date"]) not in seen:
            seen.add((f["company"], f["kind"], f["date"]))
            title = {"IR": "기업설명회(IR)", "실적 발표 예정": "실적 발표 예정(공시 예고)", "주총": "주주총회"}[f["kind"]]
            if f["kind"] == "주총" and ("임시" in f.get("report", "") or f.get("temporary")):
                title = "임시주주총회"
            events.append({"id": f"dart:{f['rcept']}", "date": f["date"], "time": f.get("time", ""), "kind": f["kind"],
                           "company": f["company"], "title": title, "n": None, "nLabel": "", "round": False,
                           "detail": f.get("purpose") or "", "quote": f.get("quote", ""), "url": f["url"],
                           "source": f"DART 공시 {f['filed']} 접수 「{f['report']}」"})
    events = [e for e in events if e["date"] >= keep_from]
    events.sort(key=lambda e: (e["date"], e.get("time") or "99:99", e["kind"], e["company"]))
    status = "complete" if all(c["status"] == "ok" for c in checks) else "partial"
    return {"schema": SCHEMA, "generatedAt": now.isoformat(timespec="seconds"), "status": status,
            "window": {"from": keep_from, "to": add_days(today, AHEAD_DAYS).isoformat()},
            "counts": {"events": len(events), "fixed": sum(1 for e in events if e["source"] in ("고정 일정(출처 확인)", "법령 계산", EST_SOURCE)),
                       "filings": sum(1 for f in filings_out if f.get("date") and f["date"] >= keep_from),
                       "past": sum(1 for f in filings_out if f.get("date") and f["date"] < keep_from),
                       "undated": sum(1 for f in filings_out if not f.get("date") and not f.get("note", "").startswith("원문 아직 안 읽음")),
                       "pending": sum(1 for f in filings_out if f.get("note", "").startswith("원문 아직 안 읽음"))},
            "checks": checks, "events": events, "filingEvents": filings_out, "established": est_table,
            "excluded": spec.get("excluded", []) + [{"title": f"{x['company']} 법인 설립 n주년(자동)", "why": x["why"], "source": x.get("source", "")}
                                                     for x in spec.get("foundedElsewhere", [])],
            "rules": ["회사 일정은 바뀔 수 있다(IR·주총 연기) — 공시에 적힌 날짜만 쓴다.",
                      "기일·창립일은 출처를 확인한 것만, 출처끼리 엇갈리면 뺀다(excluded).",
                      "법인 설립 n주년은 5·10단위만 — 회사 정기보고서 '설립일자'(못 읽으면 DART 기업개황 설립일)로, 둘이 다르면 둘 다 적는다. 회사가 기념하는 창립기념일과 다를 수 있다.",
                      "공시 기한은 법정 말일(주말·공휴일이면 다음 영업일)이다 — 실제 제출일은 회사마다 다르다.",
                      "조회 실패·원문 미확인은 0건이 아니다."]}


def resolve(key):
    codes = {}
    if gw is None:
        return codes, []
    registry = json.loads((ROOT / "dart_corp_codes.json").read_text(encoding="utf-8"))
    table = None
    if key:
        try:
            import dart_watch
            table = dart_watch.load_corp_codes(key)
        except SystemExit:
            table = None
    got, missing = gw.resolve_codes(BEAT_NAMES, registry, table)
    got.pop("_spellings", None)
    for n, c in EXTRA_CODES.items():
        if n in missing:
            got[n] = c
            missing.remove(n)
    return got, missing


def main():
    ap = argparse.ArgumentParser(description="출입처 일정 달력")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--annotate-only", action="store_true", help="운영 파일을 쓰지 않고 건수만")
    a = ap.parse_args()
    key = os.environ.get("DART_API_KEY", "").strip()
    previous = None
    try:
        previous = json.loads(Path(a.out).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = None
    codes, missing = resolve(key)
    doc = build(key, codes=codes, previous=previous, holidays=load_holidays())
    if missing:
        doc["unresolvedCompanies"] = missing
    c = doc["counts"]
    print(f"::notice title=beat-calendar::일정 {c['events']}건(고정 {c['fixed']} · 앞날 공시 {c['filings']}) · 지난 일정 공시 {c['past']} · "
          f"날짜 못 읽은 공시 {c['undated']} · 원문 아직 안 읽음 {c['pending']} · "
          + " · ".join(f"{x['source']} {x['status']}" for x in doc["checks"])
          # 12-06: 설립일자 대조 결과(공개 공시 자료) — 읽은 수·찾은 수·기업개황과 다른 회사·못 찾은 회사
          + "".join(f" · 설립일자 대조 읽음 {x['read']}·찾음 {x['found']}·남음 {x['left']}·기업개황과 다름 {','.join(x['differs']) or '없음'}"
                    f"·못 찾음 {','.join(x['notFound']) or '없음'}" for x in doc["checks"] if x["source"].startswith("DART 정기보고서 설립일자")))
    if a.annotate_only:
        return 0
    if key and doc["checks"] and doc["checks"][0]["status"] != "ok" and len(doc["checks"][0].get("failed", [])) * 2 > len(codes or {1: 1}):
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
