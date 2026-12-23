"""출입처 공장 굴뚝 측정(가동 신호) 감시 — 한국환경공단 굴뚝 자동측정기기(TMS, CleanSYS) 실시간 측정결과, 기자 전용 저장소 'kr-stacks'.

- 출입처 사업장(data/stack_watch.json 이름 규칙)의 배출구별 최신 측정값(먼지·SOx·NOx 등 중 가장 큰 값)을 실행마다(3시간 간격)
  쌓는다. API는 지금 값만 주므로 이력은 이 감시가 쌓은 것이다.
- 배출구 멈춤 신호: 평소 값(직전 관측 중앙값)이 1 이상이던 배출구가 연달아 STOP_RUNS번 평소의 10% 아래(또는 0.3 아래)로 떨어지면
  '멈춤'. 사업장에서 평소 움직이던 배출구 절반 이상(2개 이상)이 멈추면 A(사업장 가동 중단 신호). 새로 멈춘 배출구가 평소 움직이던 것의
  5%(최소 2개) 이상이거나, 큰 배출구(평소 값 상위 3)이거나, 평소 값 합이 사업장 전체의 10% 이상이면 B(10-31: 포스코 광양 137개 중 2개가 B로 뜸).
- 새 배출구 번호·새 사업장: 실시간 값만 오는 자료라 쉬던 설비가 다시 측정되기 시작해도 '새 번호'로 보인다. 그 사업장을 14일 넘게
  지켜본 뒤 처음 보인 번호만 A(새 설비 또는 오래 쉬던 설비 재가동), 7~14일 B, 그 전은 C(간헐 가동·자료 지연일 수 있음).
  (10-31 운영: 영풍 석포 5·6번이 감시 하루 만에 A로 떴다.) 목록에서 빠진 배출구(두 번 연속) B. 멈췄던 사업장이 다시 움직이면 B.
- 평일 교대 공장(설정 schedule=weekday: 완성차·타이어·전선·변압기·중공업)은 주말·공휴일·밤(0~7시) 관측을 멈춤 판단과 평소 값에서 빼고,
  그 시간에는 목록에서 빠짐도 세지 않는다(10-31 토요일: 현대차 울산·기아 화성 '멈춤', 기아 광주2공장 '빠짐'이 B로 뜸 — 주말 휴무).
- 측정값 0 근처는 설비 정지·정비·측정기 점검·연료 전환일 수 있다. 어느 설비인지(배출구 이름)는 자료에 없다 — 회사 확인.
- 키는 공공데이터 공유 키(DATA_GO_KR_KEY). 키 값은 출력하지 않는다. 조회 실패는 0이 아니라 미확인.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "kr_stacks/v1"
CONFIG = ROOT / "data" / "stack_watch.json"
HOLIDAYS_FILE = ROOT / "data" / "kr_holidays.json"
API = "https://apis.data.go.kr/B552584/cleansys/rltmMesureResult"
POLLUTANTS = ("tsp", "sox", "nox", "hcl", "hf", "nh3", "co")
OBS_KEEP = 32          # 3시간 간격이면 4일치(평일 교대 공장은 주말을 빼고도 평소 값을 정할 만큼)
MIN_OBS = 6            # 평소 값을 정할 최소 관측 수(첫 실행 뒤 하루쯤)
MATURE_RUNS = 6        # 새 배출구·새 사업장을 '새것'으로 볼 만큼 그 사업장(감시)을 지켜본 실행 수
NEW_A_DAYS = 14        # 새 배출구·새 사업장 A: 그 사업장(새 사업장은 감시)을 이만큼 지켜본 뒤 처음 보인 것
NEW_B_DAYS = 7         # 이만큼~NEW_A_DAYS면 B, 그 전은 C
BURST = 3              # 한 실행에 이만큼 이상 새로 보이면 새 설비가 아니라 목록 보강으로 본다(10-30 고려아연 온산 24개)
STOP_RUNS = 3          # 연달아 이만큼 낮으면 멈춤(3시간 간격이면 9시간)
STOP_B_SHARE = 0.05    # 배출구가 많은 사업장: 새로 멈춘 수가 평소 움직이던 배출구의 이 비율(최소 2개) 이상이어야 B
STOP_B_LOAD = 0.10     # 또는 새로 멈춘 배출구들의 평소 값 합이 사업장 전체 평소 값 합의 이 비율 이상
MEANINGFUL = 1.0       # 평소 값이 이보다 작으면 멈춤 판단을 하지 않는다(원래 거의 0인 배출구)
LOW_ABS = 0.3
LOW_REL = 0.10
MISSING_RUNS = 2
KEEP_EVENTS_DAYS = 60


# 공공데이터포털 게이트웨이 코드 중 일시 오류: 04 HTTP_ERROR, 05 SERVICE_TIMEOUT_ERROR. 키·권한·한도(20·22·30 등)는 다시 부르지 않는다.
TRANSIENT_GATEWAY = {"04", "05"}

class ApiError(RuntimeError):
    pass


def load_holidays(path=HOLIDAYS_FILE):
    try:
        return frozenset(json.loads(Path(path).read_text(encoding="utf-8")).get("dates") or [])
    except (OSError, ValueError):
        return frozenset()


HOLIDAYS = load_holidays()
WORK_FROM_HOUR = 7  # 평일 교대 공장: 이 시각 전(밤)은 쉬는 시간으로 본다


def working(t, holidays=None):
    """평일 교대 공장이 도는 시간인가: 월~금, 공휴일 아님, 7시 이후(KST)."""
    hol = HOLIDAYS if holidays is None else holidays
    t = t.astimezone(KST) if t.tzinfo else t.replace(tzinfo=KST)
    return t.weekday() < 5 and t.date().isoformat() not in hol and t.hour >= WORK_FROM_HOUR


def obs_time(mdt):
    try:
        return dt.datetime.strptime(str(mdt), "%Y-%m-%d %H:%M").replace(tzinfo=KST)
    except ValueError:
        return None


def working_hours_between(start, end, judge):
    """start~end 사이 judge가 참인 시간 수(시간 단위로 셈)."""
    hours, t = 0, start
    while t < end and hours < 24 * 14:
        if judge(t):
            hours += 1
        t += dt.timedelta(hours=1)
    return hours


def age_days(since, now):
    try:
        return (now - dt.datetime.fromisoformat(str(since))).total_seconds() / 86400
    except (TypeError, ValueError):
        return 0.0


def new_tier(days):
    return "A" if days >= NEW_A_DAYS else "B" if days >= NEW_B_DAYS else "C"


OFFHOUR_KINDS = ("배출구 멈춤 신호", "사업장 가동 중단 신호", "사업장 목록에서 빠짐(굴뚝 측정)", "배출구 목록에서 빠짐")


def retier_offhours(events, weekday_companies, judge=None):
    """평일 교대 공장의 멈춤·빠짐 이벤트가 쉬는 시간(주말·공휴일·밤)에 잡혔으면 C로 내린다(예전 규칙으로 토요일에 B가 된 것)."""
    judge = judge or working
    for e in events:
        if e.get("company") not in weekday_companies or e.get("kind") not in OFFHOUR_KINDS or e.get("tier") == "C":
            continue
        try:
            at = dt.datetime.fromisoformat(str(e.get("detectedAt")))
        except (TypeError, ValueError):
            continue
        if not judge(at):
            e["tier"] = "C"
            e["text"] = (e.get("text") or "") + " — 평일 교대 공장의 주말·휴일·밤에 잡힌 것이라 휴무일 수 있어 C로 바로잡음"


GONE_KINDS = ("사업장 목록에서 빠짐(굴뚝 측정)", "배출구 목록에서 빠짐")
# 11-23: '쉬는 동안 측정 값이 없어'는 평일 교대 공장 얘기다 — S-OIL 온산·고려아연 같은 연속 가동 사업장의 밤 빠짐에도 붙었다.
# 이 API는 값이 안 들어온 배출구를 목록에 싣지 않으니, 쉬는 공장이든 자료 전송이 늦은 것이든 같은 문구로 적는다
REST_NOTE = (" — 주말·공휴일·밤(0~7시)에 빠진 것이라 그 시간 측정 값이 안 들어와(쉬는 공장이거나 자료 전송이 늦음) 목록에 안 나온 것일 수 있음"
             "(평일 일하는 시간에도 2번 연속 빠지면 B로 다시 알림)")


def retier_rest_gone(events, judge=None):
    """목록에서 빠짐(사업장·배출구)이 쉬는 시간에 잡혔으면 회사와 상관없이 C로 내린다(평일 일하는 시간 확인 B는 그대로).
    11-01(일) 운영: 04:22 현대제철 포항1공장 배출구 3개, 09:13 동국제강 포항·KG스틸 당진·세아제강 창원 사업장이 '빠짐' B —
    포스코 포항 135번은 같은 날 다시 나타났다. 이 API는 값이 없는 배출구·사업장을 목록에 싣지 않는다."""
    judge = judge or working
    for e in events:
        if e.get("kind") not in GONE_KINDS or e.get("tier") == "C" or ":work" in str(e.get("id", "")):
            continue
        try:
            at = dt.datetime.fromisoformat(str(e.get("detectedAt")))
        except (TypeError, ValueError):
            continue
        if not judge(at):
            e["tier"] = "C"
            e["text"] = (e.get("text") or "") + REST_NOTE


def retier_new(events, sites, baseline_since):
    """저장된 '새 배출구'·'새 사업장' 이벤트를 지켜본 기간 규칙으로 다시 매긴다(예전 규칙으로 하루 만에 A가 된 것 바로잡기)."""
    for e in events:
        kind, at = e.get("kind"), e.get("detectedAt")
        if kind == "새 배출구":
            sid = ":".join(str(e.get("id", "")).split(":")[2:-1])
            since = (sites.get(sid) or {}).get("firstSeen") or baseline_since
        elif kind == "새 사업장(굴뚝 측정)":
            since = baseline_since
        else:
            continue
        try:
            days = age_days(since, dt.datetime.fromisoformat(str(at)))
        except (TypeError, ValueError):
            continue
        tier = new_tier(days)
        if tier != e.get("tier") and {"A": 0, "B": 1, "C": 2}.get(tier, 2) > {"A": 0, "B": 1, "C": 2}.get(e.get("tier"), 2):
            e["tier"] = tier
            e["text"] = (e.get("text") or "") + f" — 이 사업장을 {days:.1f}일만 지켜본 때라 간헐 가동·측정 자료 지연일 수 있어 {tier}로 바로잡음"


EXCEED_TEXT = re.compile(r"측정값 ([\d.]+)(?:이|가) 배출허용기준 ([\d.]+)(?:을|를) 넘음")


def num_josa(value, pair):
    """12-19: 숫자 뒤 조사 — 끝자리를 읽은 소리로(2·4·5·9는 받침 없음: '85.09가', '14를'). 10·100처럼 0으로 끝나면 십·백(받침)."""
    text = f"{value:g}" if isinstance(value, (int, float)) else str(value)
    return text + (pair[1] if text[-1:] in "2459" else pair[0])


# 상태 글자 전환·해제는 아직 관찰 중 — C. 11-03 11:45 첫 읽기에서 17개 사업장이 한꺼번에 '전환' B로 떴다. 같은 배출구 글자가
# 몇 시간 안에 바뀌었다(S-OIL 온산 8개: 09:20 숫자 → 10:50 탐침 '기기점검' → 11:45 '보수중'; 포스코 광양 '기기점검' 6→13개).
# 최근 측정값에 붙는 잠정 표시일 수 있어, 여러 실행 동안 유지되는지 확인하기 전에는 B로 올리지 않는다.
STATUS_TRANSITION_TIER = "C"
STATUS_OBSERVE_NOTE = (" — 상태 글자는 11-03부터 읽기 시작해 검증 전(같은 배출구 글자가 몇 시간 안에 '기기점검'↔'보수중'으로 바뀐 사례) — "
                       "다음 실행들에도 유지되는지 보고 판단(C)")
STATUS_KINDS = ("배출구 보수·가동중지 전환", "배출구 보수·가동중지 해제")


MAINT_NOTE = " — '보수중'은 측정기 보수 상태로 바로잡음(11-03): 그 배출구는 멈춤 근거가 아닐 수 있음"
STOP_KINDS_ALL = ("배출구 멈춤 신호", "사업장 가동 중단 신호", "배출구 오래 멈춤")


SIZE_RULE_FROM = "2026-10-31T09:30"   # #422(사업장 크기에 맞춘 멈춤 B 문턱) 병합 시각
SIZE_NOTE_RX = re.compile(r" — 평소 움직이던 \d+개 중 \d+개라 일상 정비 수준일 수 있어 C로 바로잡음\(사업장 크기 기준: 5%·상위 3·평소 값 10%\)")


def restore_size_retier(events):
    """사업장 크기 규칙 뒤에 생긴 멈춤 B를 다시 보다가 C로 내린 것(11-03 13:47 실행)을 되돌린다: 설명을 지우고 B로."""
    n = 0
    for e in events:
        text = e.get("text") or ""
        if e.get("kind") == "배출구 멈춤 신호" and str(e.get("detectedAt") or "") >= SIZE_RULE_FROM and SIZE_NOTE_RX.search(text):
            e["text"], e["tier"] = SIZE_NOTE_RX.sub("", text), "B"
            n += 1
    return n


LATE_START_NOTE = " — 멈춤 시작(끝에서부터 연달아 낮은 첫 측정): "
LATE_START_TAIL = " — 상태 글자를 11-03부터 읽어 이때 처음 멈춤으로 잡혔지만 그 전부터 멈춰 있었음"
LATE_START_HOURS = 12   # 3번 연속(6~9시간)·자료 지연(1.5시간)보다 넉넉히


def annotate_late_starts(events, sites, now, hours=48):
    """상태 글자를 읽기 시작한 뒤 처음 멈춤으로 잡힌 저장 알림(멈춤 시작을 안 적던 때)에 실제 멈춤 시작을 한 번 덧붙인다.
    11-03 11:45 현대제철 순천 81~83번 A — 알림은 오늘이지만 숫자는 10-31 13:30·20:30부터 끊겨 있었다.
    멈춤은 3번 연속 낮아야 알리므로 시작은 원래 알림보다 6~9시간 이르다 — LATE_START_HOURS 넘게 이른 것만, 끝 설명은 그 배출구가
    지금 '가동중지'일 때만 상태 글자 이야기를 쓴다."""
    cut = (now - dt.timedelta(hours=hours)).isoformat(timespec="seconds")
    for e in events:
        text, eid = e.get("text") or "", str(e.get("id") or "")
        if e.get("kind") not in ("배출구 멈춤 신호", "사업장 가동 중단 신호") or LATE_START_NOTE in text or str(e.get("detectedAt") or "") < cut:
            continue
        m = re.match(r"stk:(?:stop|down):(.+):\d{4}-\d{2}-\d{2}$", eid)
        site = sites.get(m.group(1)) if m else None
        seen = obs_time(str(e.get("detectedAt") or "")[:16].replace("T", " "))
        if not site or seen is None:
            continue
        early, halted, lead = [], True, 0.0
        for code in re.findall(r"(\S+?)번\(평소", text):
            st = site.get("stacks", {}).get(code) or {}
            since = st.get("stoppedSince")
            t = obs_time(since) if since else None
            if t is not None and (seen - t).total_seconds() > LATE_START_HOURS * 3600 and f"멈춤 {str(since)[5:16]}부터" not in text:
                early.append(f"{code}번 {str(since)[5:16]}")
                halted = halted and (st.get("status") or [None])[0] in STOP_STATUS
                lead = max(lead, (seen - t).total_seconds() / 3600)
        if early:
            e["text"] = text + LATE_START_NOTE + ", ".join(early) + (LATE_START_TAIL if halted else f" — 알림보다 최대 {lead:.0f}시간 앞서 멈춰 있었음")


# 사업장 메모(설정 siteNotes): 굴뚝 자료에는 업종이 없다 — 발전 사업장처럼 멈춤의 뜻이 다른 곳은 다른 공식 자료로 확인한 범위만 적어 둔다
# (11-03: SK이노베이션 전남 사업장 배출구 4개 '가동중지' — 공장등록에 같은 회사 광양시 금호동 '화력 발전업'이 있다. 같은 곳인지는 미확인).
NOTE_KINDS = ("배출구 멈춤 신호", "사업장 가동 중단 신호", "배출구 오래 멈춤", "배출구 가동중지 전환", "배출구 가동중지 해제", "사업장 재가동 신호",
              "배출구 목록에서 빠짐", "사업장 목록에서 빠짐(굴뚝 측정)", "배출구 오래 빠짐", "사업장 오래 빠짐(굴뚝 측정)")


# 12-19 radar_today: '동국제강㈜: 평소 움직이던 배출구 5개 중 3개가…' B 줄이 어느 공장인지 안 보였다 — 같은 회사에 '동국제강㈜ 포항공장'·
# '당진공장'이 따로 있고 이 줄은 인천(지역 칸 '인천광역시')인데, 자동 보도 대조는 12-11 '포항공장 화재 가동 중단' 기사를 앞선 보도로 붙였다.
# 사업장 이름에 공장·제철소 같은 자리 낱말이 없으면 줄 첫머리 이름 뒤에 지역 칸을 붙인다(이름에 지역이 이미 있으면 그대로).
PLACE_WORD = re.compile(r"공장|제철소|제련소|사업장|사업소|발전소|단지|센터|연구소|캠퍼스|본부|\(.+?(?:시|도|군)\)$")


def with_area(text, site, area):
    """'사업장 이름: …'으로 시작하는 줄에, 이름만으로 자리를 알 수 없으면 '사업장 이름(지역): …'."""
    if not site or not area or not str(text or "").startswith(f"{site}:") or PLACE_WORD.search(site) or area in site:
        return text
    return f"{site}({area}){text[len(site):]}"


def site_note(comp, name, area):
    """설정 siteNotes 가운데 이 사업장(이름 정규식·시도)에 맞는 메모. 없으면 None."""
    for n in comp.get("siteNotes") or []:
        if re.search(n["site"], name or "") and (not n.get("area") or n["area"] == area):
            return n["note"]
    return None


def retier_maintenance_stops(events):
    """#599~#614 동안 '보수중'을 멈춤으로 센 저장 이벤트: 든 배출구가 모두 '보수중'이면 C, 섞였으면 설명만(한 번)."""
    for e in events:
        text = e.get("text") or ""
        if e.get("kind") not in STOP_KINDS_ALL or "상태 '보수중'" not in text or MAINT_NOTE in text:
            continue
        parts = re.findall(r"\S+?번\(평소[^)]*(?:\([^)]*\)[^)]*)*\)", text)
        if parts and all("상태 '보수중'" in x for x in parts):
            e["tier"] = "C"
        e["text"] = text + MAINT_NOTE


# '가동중지' 전환·해제(11-03 저녁부터): 사업장이 보낸 시설 멈춤 신고라 글자가 오래 간다 — 11-03 확인에서 10:30에 '가동중지'로 바뀐
# 17개 중 16개가 12:30에, 17개 모두가 13:00에 그대로였다(측정기 쪽 '보수중'은 42개 중 11~13개가 숫자로 돌아왔다 다시 바뀌기도 했다). 멈춤 신호(3번 연속, 6~9시간 뒤)보다
# 먼저 알 수 있어, 멈춤 B와 같은 사업장 크기 기준(5%·최소 2개, 큰 배출구, 평소 값 합 10%)이면 B. 예전 '보수·가동중지' 이름 이벤트는 그대로 C.
HALT_KINDS = ("배출구 가동중지 전환", "배출구 가동중지 해제")
HALT_NOTE = (" — '가동중지'는 사업장이 보낸 시설 멈춤 신고(11-03 확인: 10:30에 바뀐 17개가 13:00에도 모두 그대로, 측정기 쪽 '보수중'은 42개 중 11~13개가 숫자로 돌아왔다 다시 바뀌기도 함)")
HALT_SMALL_NOTE = " — 사업장 크기 기준(5%·최소 2개, 큰 배출구, 평소 값 합 10%)에 못 미쳐 C"


def size_rule(codes, judged, top_base):
    """멈춤 B와 같은 사업장 크기 기준: 평소 값이 있는 배출구 수의 5%(최소 2개) 이상, 큰 배출구(상위 3), 또는 2개 이상이 평소 값 합의 10% 이상."""
    based = {c: b for c, (_, b) in judged.items() if b is not None and b >= MEANINGFUL}
    load = sum(based.values()) or 1
    return (len(codes) >= max(2, math.ceil(len(based) * STOP_B_SHARE)) or any(c in top_base for c in codes)
            or (len(codes) >= 2 and sum(based.get(c) or 0 for c in codes) >= STOP_B_LOAD * load))


def announced_halts(events, sid, now, hours=24):
    """이 사업장에서 최근 hours시간 안에 B로 알린 '가동중지 전환'의 배출구 → 알린 시각."""
    cut = (now - dt.timedelta(hours=hours)).isoformat(timespec="seconds")
    told = {}
    for e in events:
        if e.get("kind") == HALT_KINDS[0] and e.get("tier") == "B" and str(e.get("id", "")).startswith(f"stk:halt:{sid}:") \
                and str(e.get("detectedAt") or "") >= cut:
            for c in re.findall(r"(\S+?)번\(직전 값", e.get("text") or ""):
                told.setdefault(c, str(e.get("detectedAt")))
    return told


def retier_status_transitions(events):
    """예전 규칙으로 B가 된 상태 글자 전환·해제를 C로(한 번만 설명을 붙인다)."""
    for e in events:
        if e.get("kind") in STATUS_KINDS and e.get("tier") != STATUS_TRANSITION_TIER:
            e["tier"] = STATUS_TRANSITION_TIER
            if "검증 전" not in (e.get("text") or ""):
                e["text"] = (e.get("text") or "") + STATUS_OBSERVE_NOTE


DOWN_STACK = re.compile(r"(\S+?)번\(평소 [^()]*?멈춤 (\d\d-\d\d \d\d:\d\d)부터")
REPEAT_DOWN_NOTE = "같은 멈춤을 먼저 알림"
PARTIAL_DOWN_NOTE = "앞서 알린 멈춤 다시 적힘"
# 끝에 묶지 않는다 — 뒤에 다른 꼬리말(새로 멈춘 배출구가 곧 다시 값)이 붙어도 이 대목만 떼어 다시 적는다
PARTIAL_TAIL = re.compile(r" — 앞서 알린 멈춤 다시 적힘: [^—]*")


def retier_repeat_downs(events):
    """저장된 '사업장 가동 중단 신호' 가운데 앞서 알린 멈춤(배출구 번호·멈춤 시작이 모두 같음)만 다시 적힌 것을 C로 — 측정 쪽 상태 글자로
    판단 안 함이 됐다가 다시 멈춤으로 잡힐 때마다 새 신호가 났다(11-16~11-21 OCI 군산공장 17번 11-15부터·3번 11-12부터, 엿새 연속 B)."""
    told = {}
    for e in sorted(events, key=lambda e: str(e.get("detectedAt") or "")):
        if e.get("kind") != "사업장 가동 중단 신호":
            continue
        sid = str(e.get("id") or "").rsplit(":", 1)[0]
        text = LATER_BACK_TAIL.sub("", str(e.get("text") or ""))   # 뒤에 돌아온 배출구 꼬리말은 note_later_resumes가 다시 붙인다
        if text != e.get("text"):
            e["text"] = text
        pairs = DOWN_STACK.findall(text)
        seen = told.setdefault(sid, {})
        if pairs and len(pairs) == len(re.findall(r"(\S+?)번\(평소", text)) and all(c in seen and seen[c][0] == since for c, since in pairs):
            if REPEAT_DOWN_NOTE not in text:
                first = min(seen[c][1] for c, _ in pairs)
                e["tier"] = "C"
                e["text"] = text + f" — {first[5:10]}에 {REPEAT_DOWN_NOTE}(배출구 번호·멈춤 시작 같음) — 반복이라 C로 바로잡음"
            continue
        # 일부만 반복: B는 그대로 두고 무엇이 새것인지 적는다(11-22 운영: KG스틸 당진 11-21·11-22 B — 8번·6번은 같은 멈춤, 새로 멈춘 것은 13번)
        codes_all = re.findall(r"(\S+?)번\(평소", text)
        rep = [c for c, since in pairs if c in seen and seen[c][0] == since]
        if rep and len(rep) < len(codes_all):
            # 저장된 예전 꼴('8번·6번(11-18에 먼저 알림)')은 떼고 다시 적는다(규칙이 바뀌면 저장분도 다시 본다 — 같으면 그대로)
            text = PARTIAL_TAIL.sub("", text)
            new = [c for c in codes_all if c not in rep]
            # 배출구마다 먼저 알린 날(11-22 운영: '8번·6번(11-18에 먼저 알림)' — 6번은 11-21에 처음 알렸다). 날이 모두 같으면 한 번만
            days = {seen[c][1][5:10] for c in rep}
            first_told = (f"{'·'.join(f'{c}번' for c in rep)}({days.pop()}에 먼저 알림)" if len(days) == 1
                          else f"{'·'.join(f'{c}번({seen[c][1][5:10]})' for c in rep)}에 먼저 알림")
            e["text"] = text + (f" — {PARTIAL_DOWN_NOTE}: {first_told} · 새로 멈춘 배출구 "
                                f"{'·'.join(f'{c}번' for c in new)}")
        for c, since in pairs:
            if c not in seen or seen[c][0] != since:
                seen[c] = (since, str(e.get("detectedAt") or ""))


# 알린 뒤 곧 돌아온 사업장 멈춤(11-22 운영: 세아창원특수강 00:20 B '배출구 6개 중 3개 멈춤' → 03:20 재가동 신호(3개 중 2개 평소 수준) ·
# 05:20 194번 해제 — 194번은 최근 30일 멈췄다 돈 게 5번인 간헐 가동). 재가동 신호가 B를 알린 뒤 하루 안에 나고, 측정기 쪽 상태가 아닌 멈춘 배출구가
# 모두 재가동 때까지 사흘(LONG_STOP_HOURS) 안쪽으로 멈췄으면 C — 사흘 넘게 멈췄던 배출구가 있으면 긴 멈춤이 끝난 것이라 B 그대로 둔다.
SHORT_DOWN_HOURS = 24
SHORT_DOWN_NOTE = "짧은 멈춤이라 C로 바로잡음"
INSTRUMENT_STATUS = ("보수중", "기기점검", "미수신", "측정자료확인중")
DOWN_PART = re.compile(r"(\S+?)번\(평소[^)]*(?:\([^)]*\)[^)]*)*\)")


def _event_time(v):
    try:
        t = dt.datetime.fromisoformat(str(v or ""))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=KST)


# 재가동으로 센 배출구(평소의 10% 넘음) 중 평소의 반에 못 미치는 값은 '평소 수준'이 아니다
PARTIAL_BACK = 0.5


def partial_share(c, stacks, judged):
    """돌아온 배출구의 지금 값이 평소의 PARTIAL_BACK 아래면 평소 대비 %(정수), 아니면 None."""
    obs = stacks[c].get("obs") or []
    base = judged[c][1] or 0
    v = obs[-1][1] if obs else None
    if v is None or base <= 0 or v >= base * PARTIAL_BACK:
        return None
    return round(v / base * 100)


def restart_head(back, stacks, judged):
    """재가동 신호 머리말: 돌아온 배출구가 모두 평소의 반 넘으면 '평소 수준', 하나라도 못 미치면 '평소의 10% 위'."""
    if any(partial_share(c, stacks, judged) is not None for c in back):
        return "측정값이 평소의 10% 위로 돌아옴"
    return "측정값이 평소 수준으로 돌아옴"


def restart_detail(back, stacks, judged, present):
    """재가동 신호에 붙일 문구: 돌아온 배출구(평소→지금)와 아직 멈춤이 이어지는 배출구(멈춤 시작).
    11-18 12:20·11-20 20:54·11-21 11:30 KG스틸 당진 '멈췄던 배출구 2개 중 2개 측정값이 평소 수준으로 돌아옴'은 어느 배출구인지 없이 났고,
    그동안 가장 큰 8번(11-15 20:00부터)·6번(11-19 23:00부터)은 값이 비거나 '가동중지'로 계속 멈춰 있었다(멈춤 시작이 그대로 남음)."""
    def last(c):
        obs = stacks[c].get("obs") or []
        return f"{obs[-1][1]:g}" if obs and obs[-1][1] is not None else "?"
    came = sorted(back, key=lambda c: -(judged[c][1] or 0))
    def share(c):
        # 12-20 운영: 세아제강 창원 1번 '평소 41.0→지금 5.27'(평소의 13%)이 '평소 수준으로 돌아옴'으로 났다 — 반이 안 되면 몇 %인지 적는다
        p = partial_share(c, stacks, judged)
        return f", 평소의 {p}%" if p is not None else ""
    text = " — " + ", ".join(f"{c}번(평소 {judged[c][1]:.1f}→지금 {last(c)}{share(c)})" for c in came[:6]) + (" 외" if len(came) > 6 else "")
    still = sorted((c for c, st in stacks.items() if st.get("stoppedSince") and not st.get("longGoneFor") and c not in back),
                   key=lambda c: -(stacks[c].get("usual") or 0))
    if not still:
        return text + " · 지금 멈춤이 이어지는 배출구 없음"
    def where(c):
        if c not in present:
            return ", 이번 목록에 없음"
        return ", 이번 값 없음" if (judged.get(c) or ("",))[0] == "unknown" else ""
    return (text + f" · 아직 멈춤 {len(still)}개: "
            + ", ".join(f"{c}번({str(stacks[c]['stoppedSince'])[5:16]}부터{where(c)})" for c in still[:6]) + (" 외" if len(still) > 6 else "")
            + " — 사업장 전체 재가동은 아님")


RESTART_NAMED = re.compile(r"돌아옴 — (.+?)(?: · |$)")


def retier_short_downs(events, hours=SHORT_DOWN_HOURS):
    """B '사업장 가동 중단 신호' 뒤 hours시간 안에 같은 사업장 '사업장 재가동 신호'가 나고 멈춘 배출구가 모두 사흘 안쪽 멈춤이면 C(한 번)."""
    downs = {}
    for e in sorted(events, key=lambda e: str(e.get("detectedAt") or "")):
        eid = str(e.get("id") or "")
        if e.get("kind") == "사업장 가동 중단 신호" and eid.startswith("stk:down:"):
            downs[eid[len("stk:down:"):].rsplit(":", 1)[0]] = e
            continue
        if e.get("kind") != "사업장 재가동 신호" or not eid.startswith("stk:up:"):
            continue
        d = downs.pop(eid[len("stk:up:"):].rsplit(":", 1)[0], None)
        text = str((d or {}).get("text") or "")
        a, b = _event_time((d or {}).get("detectedAt")), _event_time(e.get("detectedAt"))
        if not d or d.get("tier") != "B" or SHORT_DOWN_NOTE in text or not a or not b or not 0 <= (b - a).total_seconds() <= hours * 3600:
            continue
        # 재가동 신호가 돌아온 배출구를 적었으면(11-23부터) 중단 신호의 멈춘 배출구가 모두 그 안에 있어야 짧은 멈춤이다 —
        # 작은 배출구 둘이 돌아오는 동안 큰 배출구는 계속 멈춰 있을 수 있다(11-18~11-21 KG스틸 당진 8번)
        named = RESTART_NAMED.search(str(e.get("text") or ""))
        came = set(re.findall(r"(\S+?)번\(평소", named.group(1))) if named else None
        spans, missing = [], False
        for m in DOWN_PART.finditer(text):
            part = m.group(0)
            st = re.search(r"상태 '([^']+)'", part)
            if st and st.group(1) in INSTRUMENT_STATUS:
                continue  # 측정기 쪽 상태는 설비 멈춤으로 세지 않는다
            if came is not None and m.group(1) not in came:
                missing = True
            since = re.search(r"멈춤 (\d\d-\d\d \d\d:\d\d)부터", part)
            t0 = obs_time(f"{b.year}-{since.group(1)}") if since else a
            if t0 and t0 > b:
                t0 = t0.replace(year=t0.year - 1)
            spans.append((b - t0).total_seconds() / 3600 if t0 else None)
        if missing or not spans or any(h is None or h > LONG_STOP_HOURS for h in spans):
            continue
        back = re.search(r"(멈췄던 배출구 \d+개 중 \d+개) 측정값이 (평소 수준|평소의 10% 위)(?:으로|로) 돌아옴", str(e.get("text") or ""))
        d["tier"] = "C"
        d["text"] = text + (f" — {b:%m-%d %H:%M} 재가동 신호({back.group(1) + ' ' + back.group(2) if back else '평소 수준으로 돌아옴'}) — 알린 뒤 "
                            f"{(b - a).total_seconds() / 3600:.0f}시간 · 멈춘 배출구 모두 사흘 안쪽(가장 긴 {max(spans):.0f}시간) {SHORT_DOWN_NOTE}")


# 알린 뒤 일부 배출구만 돌아온 사업장 멈춤(12-19 운영: 동국제강 12-18 17:00 B '배출구 5개 중 3개(7·11·9번) 멈춤' → 21:20 11번 '가동중지 해제'(C)
# — 재가동 신호(절반 이상)는 안 나서 B 줄은 여전히 셋 다 멈춘 것으로 읽혔다). B 줄 끝에 뒤에 다시 값을 보낸 배출구를 적는다(등급은 그대로).
LATER_BACK_NOTE = "이후 다시 값"
# 꼬리말 안에는 ' — '를 쓰지 않는다 — 다른 꼬리말(같은 멈춤 반복·짧은 멈춤)이 뒤에 붙어도 이 대목만 떼어 다시 적는다
LATER_BACK_TAIL = re.compile(r" — 이후 다시 값: [^—]*")
RESUMED_CODE = re.compile(r"(\S+?)번\('")


# 12-19 운영: 숫자가 평소의 10% 아래로 떨어졌다 다시 오른 배출구(가동중지 신고가 아님)는 '가동중지 해제' 이벤트가 없고, 사업장 절반이
# 안 돌아오면 '재가동 신호'도 안 난다 — 동국제강 인천 9번(12-14 08:00부터)이 지금은 멈춤이 아닌데 B 줄은 '아직 멈춤 2개'로 남았다.
# 배출구 멈춤 기록(stopLog: [시작, 끝])에서 그 줄의 멈춤 시작과 같은 멈춤이 줄 뒤에 끝났으면 돌아온 것으로 센다.
STOP_START = re.compile(r"(\S+?)번\(평소[^)]*?멈춤 (\d\d-\d\d \d\d:\d\d)부터")


def note_later_resumes(events, sites=None):
    """B '사업장 가동 중단 신호' 뒤에 같은 사업장 '가동중지 해제'·'재가동 신호'가 그 중단 줄의 배출구를 다시 적으면 꼬리말로 남긴다.
    sites를 주면 이벤트 없이 숫자로 돌아온 배출구도 멈춤 기록(stopLog)에서 찾는다."""
    downs = [e for e in events if e.get("kind") == "사업장 가동 중단 신호" and str(e.get("id") or "").startswith("stk:down:")]
    for d in downs:
        sid = str(d["id"])[len("stk:down:"):].rsplit(":", 1)[0]
        text = LATER_BACK_TAIL.sub("", str(d.get("text") or ""))
        codes = re.findall(r"(\S+?)번\(평소", text)
        at = str(d.get("detectedAt") or "")
        back = {}
        stacks = ((sites or {}).get(sid) or {}).get("stacks") or {}
        starts = dict(STOP_START.findall(text))

        def log_end(c):
            """그 줄의 멈춤(같은 시작)이 줄 뒤에 끝난 측정 시각 — 없으면 None."""
            if c not in starts or not isinstance(stacks.get(c), dict):
                return None
            ends = [str(e[1]) for e in stacks[c].get("stopLog") or [] if isinstance(e, list) and len(e) == 2
                    and str(e[0])[5:16] == starts[c] and str(e[1]).replace(" ", "T")[:16] > at[:16]]
            return ends[0] if ends else None
        for e in sorted(events, key=lambda e: str(e.get("detectedAt") or "")):
            eid, when = str(e.get("id") or ""), str(e.get("detectedAt") or "")
            if when <= at:
                continue
            if e.get("kind") == HALT_KINDS[1] and eid.startswith(f"stk:resume:{sid}:"):
                got = RESUMED_CODE.findall(str(e.get("text") or ""))
            elif e.get("kind") == "사업장 재가동 신호" and eid.startswith(f"stk:up:{sid}:"):
                named = RESTART_NAMED.search(str(e.get("text") or ""))
                got = re.findall(r"(\S+?)번\(평소", named.group(1)) if named else []
            else:
                continue
            for c in got:
                if c in codes and c not in back:
                    # 12-19: 이벤트 시각은 감시 실행 시각(OCI 군산 3번 '12-19 12:52')이라 측정 시각처럼 읽혔다 — 멈춤 기록에 끝난 측정이 있으면 그것을 쓴다
                    back[c] = log_end(c) or when
        for c in codes:
            if c not in back and log_end(c):
                back[c] = log_end(c)
        if back:
            d["text"] = text + f" — {LATER_BACK_NOTE}: " + " · ".join(f"{c}번({back[c][5:16].replace('T', ' ')})" for c in codes if c in back) + (
                " · 멈춘 배출구 모두 다시 값" if len(back) == len(codes) else f" · 아직 멈춤 {len(codes) - len(back)}개(이 감시가 본 범위)")
        elif text != d.get("text"):
            d["text"] = text


# 12-24 운영: 두산에너빌리티 12-23 15:20 B '배출구 6개 중 3개 멈춤' — 30번·25번은 12-22에 먼저 알린 멈춤이고 새로 멈춘 것은 31번(12-23 08:00부터)
# 하나였는데, 31번은 17:00에 다시 값을 보냈다(멈춤 9시간). 새 사실(31번 멈춤)이 곧 끝났으니 남은 멈춤은 앞서 알린 것뿐 — 반복 멈춤과 같이 C.
NEW_PART_BACK_NOTE = "새로 멈춘 배출구가 곧 다시 값 — 남은 멈춤은 앞서 알린 것이라 C로 바로잡음"
NEW_PART = re.compile(r"앞서 알린 멈춤 다시 적힘: [^—]*· 새로 멈춘 배출구 ([^—]+?)(?: — |$)")
BACK_AT = re.compile(r"(\S+?)번\((\d\d-\d\d \d\d:\d\d)\)")


def retier_new_part_back(events, hours=SHORT_DOWN_HOURS):
    """일부만 반복인 B 멈춤 줄에서 새로 멈춘 배출구가 모두 알린 뒤 hours시간 안에 다시 값을 보냈고 그 멈춤이 사흘 안쪽이면 C(한 번).
    note_later_resumes가 붙인 '이후 다시 값' 꼬리말을 읽는다."""
    for e in events:
        text = str(e.get("text") or "")
        if e.get("kind") != "사업장 가동 중단 신호" or e.get("tier") != "B" or NEW_PART_BACK_NOTE in text:
            continue
        m, tail = NEW_PART.search(text), re.search(r"이후 다시 값: ([^—]*)", text)
        a = _event_time(e.get("detectedAt"))
        if not (m and tail and a):
            continue
        new = re.findall(r"(\S+?)번", m.group(1))
        back = dict(BACK_AT.findall(tail.group(1)))
        starts = dict(STOP_START.findall(text))
        spans = []
        for c in new:
            t1 = obs_time(f"{a.year}-{back[c]}") if c in back else None
            t0 = obs_time(f"{a.year}-{starts[c]}") if c in starts else None
            if not t1 or not t0:
                break
            if t1 < a - dt.timedelta(days=300):
                t1 = t1.replace(year=t1.year + 1)
            if t0 > t1:
                t0 = t0.replace(year=t0.year - 1)
            if not (t1 - a).total_seconds() <= hours * 3600 or (t1 - t0).total_seconds() > LONG_STOP_HOURS * 3600:
                break
            spans.append((t1 - t0).total_seconds() / 3600)
        else:
            if spans:
                e["tier"] = "C"
                e["text"] = text + f" — {NEW_PART_BACK_NOTE}(가장 긴 {max(spans):.0f}시간)"


# 12-20 운영: 포스코 포항 14·15번 '장기 초과'(B)는 알린 때(12-19 23:00 측정) 글 그대로라, 12-20 11:00에도 넘고 있는지(76.87·86.21)
# 그 줄만 봐선 몰랐다. 줄 끝에 그 뒤 형편을 적는다 — 아직 같은 초과가 이어지면 '이후 계속 초과', 끝났으면 '이후 기준 안'.
EXCEED_AFTER_TAIL = re.compile(r" — 이후 (?:계속 초과|기준 안)\([^()]*\)")
EXCEED_LONG_ID = re.compile(r"^stk:exceedlong:(.+):([^:]+):([^:]+):(\d{4}-\d\d-\d\d \d\d:\d\d)$")
EXCEED_TAIL_AT = " · 실시간 자동측정 값"


def note_exceed_progress(events, sites):
    """'배출허용기준 장기 초과' 줄에 알린 뒤 형편을 꼬리말로 붙인다(다시 돌려도 꼬리말 하나). 사업장·배출구 기록이 없으면 그대로 둔다."""
    for e in events:
        m = EXCEED_LONG_ID.match(str(e.get("id") or ""))
        if not m:
            continue
        sid, code, pol, start = m.groups()
        site = (sites or {}).get(sid)
        st = ((site or {}).get("stacks") or {}).get(code) if isinstance(site, dict) else None
        if not isinstance(st, dict):
            continue
        text = str(e.get("text") or "")
        had = EXCEED_AFTER_TAIL.search(text)
        base = EXCEED_AFTER_TAIL.sub("", text)
        log = [x for x in site.get("exceedLog") or [] if isinstance(x, dict) and str(x.get("stack")) == code
               and x.get("pollutant") == pol and str(x.get("at") or "")[:16] >= start]
        last = log[-1] if log else None
        lv = f"{str(last['at'])[5:16]} {last['value']:g}" if last and isinstance(last.get("value"), (int, float)) else None
        ep = (st.get("exceed") or {}).get(pol)
        if isinstance(ep, dict) and str(ep.get("start"))[:16] == start and int(ep.get("count") or 0) <= LONG_EXCEED_RUNS:
            tail = ""   # 알린 그 실행 — 줄 글이 곧 지금 형편
        elif isinstance(ep, dict) and str(ep.get("start"))[:16] == start:
            tail = f" — 이후 계속 초과({'마지막 측정 ' + lv + ' · ' if lv else ''}실행 {ep.get('count')}번"
            tail += f"·{span_text(start, last['at'])}" if last else ""
            tail += ")"
        elif lv:
            tail = f" — 이후 기준 안(마지막 초과 측정 {lv})"
        elif had and had.group(0).startswith(" — 이후 기준 안"):
            tail = had.group(0)
        else:
            tail = " — 이후 기준 안(마지막 초과 측정은 기록 밖)"
        i = base.find(EXCEED_TAIL_AT)
        e["text"] = base[:i] + tail + base[i:] if i >= 0 else base + tail


def ratio_text(m, lim):
    """기준 대비 배수 글자. 1.1배 아래는 소수 둘째 자리까지 — 12-12 운영: OCI 광양 12번 일산화탄소 50.55/50이
    '기준의 1.0배'로 나와 넘지 않은 것처럼 읽혔다(1.01배)."""
    r = m / lim
    return f"{r:.2f}" if r < 1.1 else f"{r:.1f}"


def retier_marginal(events):
    """저장된 배출허용기준 초과 이벤트 중 기준을 5% 안쪽으로 넘은 것을 한 단계 내린다(예전 규칙으로 B·A가 된 것 바로잡기)."""
    lower = {"배출허용기준 초과(측정값)": ("B", "C"), "배출허용기준 초과 지속": ("A", "B")}
    for e in events:
        pair = lower.get(e.get("kind"))
        if not pair or e.get("tier") != pair[0] or "한 단계 낮춤" in str(e.get("text")):
            continue
        vals = [(float(a), float(b)) for a, b in EXCEED_TEXT.findall(str(e.get("text") or "")) if float(b) > 0]
        first = re.search(r"\(처음 ([\d.]+)\)", str(e.get("text") or ""))
        ratios = [a / b for a, b in vals] + ([float(first.group(1)) / vals[0][1]] if first and vals else [])
        if ratios and max(ratios) < MARGINAL:
            e["tier"] = pair[1]
            e["text"] = (e.get("text") or "") + f" — 기준을 {MARGINAL - 1:.0%} 안쪽으로 넘은 값이라 {pair[1]}로 바로잡음"


# 11-01 오후 운영: 검색어 30개로 늘린 병합 직후 첫 실행이 API 응답 없이 10분 작업 한도에 걸려 아무것도 저장하지 못했다(15분 뒤 다시 돌리니 36초).
# 검색 한 번은 연결 10초·응답 45초까지, 실행 전체는 RUN_BUDGET초까지만 새 검색을 시작한다 — 남은 검색어는 실패(일부)로 두고 읽은 것은 저장한다.
FETCH_TIMEOUT = (10, 45)
RUN_BUDGET = 360
# 12-17: 실행마다 다른 검색어 2~3개가 ConnectionError로 실패해(12-17 09:12 엘에스엠앤엠·기아·롯데케미칼, 12:20 고려아연·금호타이어 — 27~28/30)
# 그 회사의 사업장 빠짐 판단을 못 했다. 검색을 먼저 다 하고, 일시 오류로 실패한 검색어만 끝에 이만큼 쉬고 한 번 더(실행 시간 한도 안)
RETRY_WAIT = 30.0
# 12-19: 전체 실패 실행(12-15~12-19 7번)은 모두 첫 검색부터 30개 다 ConnectTimeout — 그 실행기에서 원천에 못 닿는 것이라 6분(실행 시간 한도)을
# 다 쓰고 끝났다. 성공한 검색 없이 연결 실패가 이만큼 이어지면 남은 검색을 멈춘다(실패로 끝나 자동 다시 요청이 더 빨리 돈다)
UNREACHABLE_STOP = 4
UNREACHABLE = ("ConnectTimeout", "ConnectionError")
UNREACHABLE_NOTE = f"연결 안 됨 — 앞 검색 {UNREACHABLE_STOP}개 모두 연결 실패, 이번 실행 멈춤"


def transient(err):
    """다시 물어볼 만한 실패인가 — 연결 끊김·시간 초과(예외 이름)·HTTP 5xx·게이트웨이 코드·비JSON·응답 없음. 호출 제한·열쇠·결과 코드 오류는 아니다."""
    m = re.match(r"코드 (\d+)$", err)
    if m:
        return m.group(1) in TRANSIENT_GATEWAY
    if err.startswith("결과 코드") or err.startswith("실행 시간") or err.startswith("연결 안 됨"):
        return False
    m = re.match(r"HTTP (\d+)$", err)
    if m:
        return int(m.group(1)) >= 500
    return True


def fetch(term, key, *, get=None, sleep=time.sleep):
    """사업장명 포함 검색 한 번(이 API는 한 번에 전체를 준다). 실패는 한 번 더."""
    if get is None:
        import requests
        get = requests.get
    err = None
    for attempt in (0, 1):
        if attempt:
            sleep(3.0)
        try:
            r = get(API, params={"serviceKey": key, "type": "json", "numOfRows": 1000, "pageNo": 1, "factManageNm": term}, timeout=FETCH_TIMEOUT)
        except Exception as e:  # noqa: BLE001 — class name only
            err = type(e).__name__
            continue
        code = re.search(r'"returnReasonCode"\s*:\s*"?(\d+)', r.text or "")
        if code and code.group(1) in TRANSIENT_GATEWAY:  # 게이트웨이 시간 초과·연결 오류: 한 번 더
            err = f"코드 {code.group(1)}"
            continue
        if code:
            raise ApiError(f"코드 {code.group(1)}")
        if r.status_code != 200:
            err = f"HTTP {r.status_code}"
            continue
        try:
            d = json.loads(r.text)
        except ValueError:
            err = "비JSON 응답"
            continue
        res = d.get("response") or {}
        rc = str((res.get("header") or {}).get("resultCode") or "")
        if rc not in ("", "0", "00"):
            raise ApiError(f"결과 코드 {rc}")
        items = (res.get("body") or {}).get("items") or []
        items = items.get("item") if isinstance(items, dict) else items
        return items if isinstance(items, list) else ([items] if items else [])
    raise ApiError(err or "응답 없음")


def site_josa(name):
    """사업장 이름 + 주격 조사(11-29 '고려아연㈜온산제련소이' → '…온산제련소가'). ㈜·(주)로 끝나면 '주식회사'로 읽어 '가', 한글이 아니면 '이(가)'."""
    w = str(name or "").rstrip()
    if re.search(r"(?:㈜|\(주\))$", w):
        return w + "가"
    if not w or not ("가" <= w[-1] <= "힣"):
        return f"{w}이(가)"
    return w + ("이" if (ord(w[-1]) - 0xAC00) % 28 else "가")


def probe_total(key, *, get=None):
    """원천 끊김이 의심될 때 한 번만: 사업장 이름 없이 1줄을 달라고 해 본다(11-29 — 11-27 21:20부터 검색 30/30이 정상 응답인데 0줄).
    이름 없이는 줄이 오면 이름 검색 칸이 바뀐 것, 그래도 0줄이면 원천 전체가 빈 것(제공기관 장애·점검). 줄 수만 적는다(사업장 이름은 안 남김)."""
    if get is None:   # fetch처럼 실행 때만 불러온다(#1216 첫 운영 실행: 모듈 위에 import가 없어 NameError로 멈춤)
        import requests
        get = requests.get
    try:
        r = get(API, params={"serviceKey": key, "type": "json", "numOfRows": 1, "pageNo": 1}, timeout=FETCH_TIMEOUT)
    except Exception as e:  # noqa: BLE001 — class name only
        return f"이름 없이 확인 조회 실패({type(e).__name__})"
    code = re.search(r'"returnReasonCode"\s*:\s*"?(\d+)', r.text or "")
    if code:
        return f"이름 없이 확인 조회 코드 {code.group(1)}"
    try:
        body = ((json.loads(r.text) or {}).get("response") or {}).get("body") or {}
    except ValueError:
        return f"이름 없이 확인 조회 비JSON 응답(HTTP {r.status_code})"
    total = body.get("totalCount")
    items = body.get("items") or []
    items = items.get("item") if isinstance(items, dict) else items
    n = len(items) if isinstance(items, list) else (1 if items else 0)
    shown = total if total not in (None, "") else "?"
    if n or (str(total).isdigit() and int(total) > 0):
        return f"이름 없이 조회하면 줄이 온다(전체 {shown}줄) — 사업장 이름 검색 칸(factManageNm)이 바뀐 것으로 의심"
    return f"이름 없이 조회해도 0줄(전체 {shown}) — 원천 전체가 비어 있음(제공기관 장애·점검 의심)"


def peak(x):
    """배출구 한 줄의 측정값 중 가장 큰 값(없으면 None)."""
    vals = []
    for p in POLLUTANTS:
        v = x.get(f"{p}_mesure_value")
        try:
            vals.append(float(v))
        except (TypeError, ValueError):
            continue
    return max(vals) if vals else None


# 측정값 칸에 숫자 대신 오는 상태 글자(11-03 탐침 113: 출입처 932줄 중 176줄).
# '측정자료확인중(가동중지)'만 배출시설이 멈췄다는 신고로 본다. '보수중'·'기기점검'·'미수신'·'측정자료확인중'은 측정기 쪽 상태다 —
# 굴뚝 원격감시 특허(KR100896018B1)는 측정기 상태를 '정상·교정중·동작불량·전원단절·보수중'으로 적고, 11-03 운영에서 S-OIL 온산
# 8개가 09:20 숫자 → '기기점검' → 10:30 측정 '보수중'으로 바뀌었다(측정기 점검·보수 흐름). 처음(#599)엔 '보수중'도 멈춤으로 셌다.
# 예전에는 숫자만 읽어, 가동중지라고 적힌 배출구(포스코 광양 135번 등)가 값 없음(판단 안 함)으로 남았다.
STOP_STATUS = ("가동중지",)
SHOWN_STATUS = ("가동중지", "보수중")   # 설명에 수를 함께 적는 글자
NUM_RX = re.compile(r"^-?\d+(?:\.\d+)?$")


def status_of(x):
    """측정값 칸의 상태 글자 → '가동중지'·'보수중'·'기기점검'·'미수신'·'측정자료확인중' (숫자만 있으면 None)."""
    texts = [str(x.get(f"{p}_mesure_value")).strip() for p in POLLUTANTS
             if x.get(f"{p}_mesure_value") not in (None, "") and not NUM_RX.match(str(x.get(f"{p}_mesure_value")).strip())]
    if not texts:
        return None
    for key in ("가동중지", "보수", "점검", "미수신", "확인중"):
        if any(key in t for t in texts):
            return {"보수": "보수중", "점검": "기기점검", "확인중": "측정자료확인중"}.get(key, key)
    return texts[0][:20]


def reading(x):
    """관측으로 쌓을 값: 숫자 최댓값. 숫자가 없고 '가동중지'면 0(시설이 멈췄다고 사업장이 보냄), 측정기 쪽 상태면 None."""
    v = peak(x)
    if v is None and status_of(x) in STOP_STATUS:
        return 0.0
    return v


def status_note(st):
    """상태 글자와 이 감시가 그 글자를 처음 본 측정 시각(그 전부터였을 수 있다)."""
    stt = st.get("status")
    return f", 상태 '{stt[0]}'(처음 본 측정 {str(stt[1])[5:]})" if stt else ""


def backfill_status_gap(st, stt):
    """'가동중지' 줄이 왔을 때, 바로 앞의 값 없는 관측(예전엔 상태 글자를 못 읽어 None으로 쌓임)을 0으로 바꾼다 —
    멈춤 시작·평소 값이 상태 글자를 읽기 시작한 날(11-03)이 아니라 실제로 숫자가 끊긴 때를 가리키게. 바꾼 수를 돌려준다."""
    if stt not in STOP_STATUS:
        return 0
    n = 0
    for o in reversed(st.get("obs") or []):
        if o[1] is not None:
            break
        o[1] = 0.0
        n += 1
    return n


POL_KO = {"tsp": "먼지", "sox": "황산화물", "nox": "질소산화물", "hcl": "염화수소", "hf": "불화수소", "nh3": "암모니아", "co": "일산화탄소"}
EXCEED_KEEP = 20


def fnum(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


MARGINAL = 1.05  # 측정값/기준이 이 아래면 '조금 넘은 값'


RESTART_NOTE = " — 직전까지 '가동중지'·멈춤이던 배출구가 다시 값을 보내며 넘은 것이라 가동 개시 직후 값일 수 있음(처음 넘은 값은 한 단계 낮춤)"
# 장기 초과(실행 8번·약 하루)에는 '가동 개시 직후 값일 수 있음'이 맞지 않는다 — 처음 넘은 값만 재가동 직후였다는 사실을 적는다
# (11-22 운영: LG화학 여수 용성1단지 52번 일산화탄소, 11-21 17:00 재가동 직후 626.38부터 하루 넘게 기준 200의 1.8~1.9배)
# 12-20: 꼬리말의 '(그 뒤 약 하루 계속 넘음)'이 #2244로 앞에 적힌 실제 측정 시간('측정 19시간')과 어긋났다 — 기간은 앞 글자에 맡긴다
LONG_RESTART_NOTE = " — 처음 넘은 값은 '가동중지'·멈춤이던 배출구가 다시 값을 보낸 직후였다(그 뒤로 계속 넘음)"


OLD_LONG_RESTART_NOTE = " — 처음 넘은 값은 '가동중지'·멈춤이던 배출구가 다시 값을 보낸 직후였다(그 뒤 약 하루 계속 넘음)"
# 12-20 운영: #2244 전에 저장된 장기 초과 줄(포스코 포항 15번, 12-19 21:31)이 '실행 8번(약 하루)'로 남아,
# 같은 화면 바로 위 14번 줄의 '실행 8번(측정 19시간)'과 기간 적는 법이 달랐다 — 저장된 글자의 첫 초과·마지막 측정 시각으로 다시 적는다
LONG_SPAN_OLD = re.compile(r"측정 (\d{4}-\d{2}-\d{2} \d{2}:\d{2})\).*?— (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) 측정부터 이 감시의 실행 (\d+)번\(약 하루\)")


# 12-20 화면: #2187(12-19 10:58 KST) 전에 저장된 초과 줄이 '85.09이 배출허용기준 14을'·'134.54이 … 42을'로 남았다 — 저장된 글자도 지금 규칙으로
OLD_JOSA = re.compile(r"측정값 (\d+(?:\.\d+)?)[이가] 배출허용기준 (\d+(?:\.\d+)?)[을를] 넘음")


def fix_stored_josa(events):
    """저장해 둔 배출허용기준 초과 줄(처음·지속·장기)의 숫자 뒤 조사를 num_josa로 다시 붙인다."""
    for e in events:
        if not str(e.get("kind") or "").startswith("배출허용기준"):
            continue
        text = str(e.get("text") or "")
        fixed = OLD_JOSA.sub(lambda m: f"측정값 {num_josa(m.group(1), '이가')} 배출허용기준 {num_josa(m.group(2), '을를')} 넘음", text)
        if fixed != text:
            e["text"] = fixed


def fix_long_restart_notes(events):
    """저장해 둔 '배출허용기준 장기 초과'의 재가동 꼬리말을 장기 초과용으로 고쳐 쓴다(11-22 12:20에 나온 LG화학 52번).
    12-20: 옛 꼬리말 '(그 뒤 약 하루 계속 넘음)'과 #2244 전 기간 글자 '실행 8번(약 하루)'도 지금 글자로 고친다."""
    for e in events:
        if e.get("kind") != "배출허용기준 장기 초과":
            continue
        text = str(e.get("text") or "")
        text = text.replace(RESTART_NOTE, LONG_RESTART_NOTE).replace(OLD_LONG_RESTART_NOTE, LONG_RESTART_NOTE)
        m = LONG_SPAN_OLD.search(text)
        if m:
            span = span_text(m.group(2), m.group(1))
            if span != "약 하루":
                text = text.replace(f"실행 {m.group(3)}번(약 하루)", f"실행 {m.group(3)}번({span})", 1)
        if text != str(e.get("text") or ""):
            e["text"] = text

# 기자 판정 반영(11-08): 11-04~11-07 굴뚝 항목 16건이 모두 킬이었다(정기보수 확인 8·'실시간 기준 초과 값만으로는 애매' 3·
# '굴뚝 실시간 신호만 있고 뒷받침할 증거가 없음' 5), 즉시 알림으로 보낸 굴뚝 21건도 킬 9·판정 없음 12. 기자: '굴뚝 측정 쓸데없는게 너무 많이 와'.
# 실시간 신호만으로는 A를 주지 않고, 배출구 하나하나의 신호(초과·멈춤·전환·빠짐)는 C로 둔다 — kr_official section=stacks 화면에는 그대로 남는다.
# 남는 B: 사업장 가동 중단 신호(평소 움직이던 배출구 다수가 멈춤), 새 배출구·새 사업장, 사업장 오래 빠짐, 24시간 넘게 기준의 1.5배 넘게 이어진 초과.
TIER_CAP = {
    "배출허용기준 초과(측정값)": "C", "배출허용기준 초과 지속": "C",
    "배출구 오래 멈춤": "C", "배출구 멈춤 신호": "C", "배출구 가동중지 전환": "C", "배출구 가동중지 해제": "C",
    "사업장 재가동 신호": "C", "배출구 목록에서 빠짐": "C", "배출구 오래 빠짐": "C", "사업장 목록에서 빠짐(굴뚝 측정)": "C",
    "사업장 가동 중단 신호": "B", "새 배출구": "B", "새 사업장(굴뚝 측정)": "B", "사업장 오래 빠짐(굴뚝 측정)": "B",
    "배출허용기준 장기 초과": "B",
}
TIER_ORDER = {"A": 0, "B": 1, "C": 2}
LONG_EXCEED_RUNS = 8      # 이 감시의 실행 8번(3시간마다, 약 하루) 연달아 넘으면 '장기 초과'를 한 번


def span_text(start, end):
    """장기 초과 줄의 기간 글자 — 첫 초과 측정부터 지금 측정까지 실제 시간. 12-19 운영: 포스코 포항 15번은
    01:30→20:00(18.5시간)인데 '실행 8번(약 하루)'로 적혔다(실행 간격이 3시간보다 짧을 때가 있다). 못 읽으면 예전 글자."""
    try:
        a, b = (dt.datetime.strptime(str(x)[:16], "%Y-%m-%d %H:%M") for x in (start, end))
    except ValueError:
        return "약 하루"
    h = (b - a).total_seconds() / 3600
    return "약 하루" if h < 0 else f"측정 {h:g}시간"
LONG_EXCEED_RATIO = 1.5   # 그때 값이 기준의 1.5배 이상이면 B, 아니면 C


def cap_tiers(events):
    """굴뚝 실시간 신호의 등급 상한(11-08 기자 판정). 저장된 옛 이벤트에도 적용한다(이전 등급은 tierWas)."""
    for e in events:
        cap = TIER_CAP.get(e.get("kind"))
        if cap and TIER_ORDER.get(e.get("tier"), 2) < TIER_ORDER[cap]:
            e.setdefault("tierWas", e.get("tier"))
            e["tier"] = cap



EXCEED_ID = re.compile(r"^stk:exceed:(.+):([^:]+):(tsp|sox|nox|hcl|hf|nh3|co):(\d{4}-\d{2}-\d{2} \d{2}:\d{2})$")


def retier_restart_exceed(events, sites, now, hours=48):
    """재가동 직후 처음 넘은 값을 B로 저장한 것(규칙 전)을 C로: 그 측정 바로 앞 관측이 0 근처('가동중지'는 0으로 쌓임)면."""
    cut = (now - dt.timedelta(hours=hours)).isoformat(timespec="seconds")
    for e in events:
        if e.get("kind") != "배출허용기준 초과(측정값)" or e.get("tier") != "B" or "가동 개시 직후 값일 수 있음" in str(e.get("text") or "") \
                or str(e.get("detectedAt") or "") < cut:
            continue
        m = EXCEED_ID.match(str(e.get("id") or ""))
        st = ((sites.get(m.group(1)) or {}).get("stacks") or {}).get(m.group(2)) if m else None
        obs = (st or {}).get("obs") or []
        i = next((k for k, o in enumerate(obs) if o[0] == m.group(4)), None) if m else None
        if i and obs[i - 1][1] is not None and obs[i - 1][1] <= LOW_ABS:
            e["tier"] = "C"
            e["text"] = str(e.get("text") or "") + RESTART_NOTE.replace("(처음 넘은 값은 한 단계 낮춤)", "(처음 넘은 값이라 C로 바로잡음)")


def exceedances(x):
    """측정값이 그 배출구의 배출허용기준(같은 줄의 *_exhst_perm_stdr_value)을 넘은 오염물질: [(물질, 측정값, 기준)]."""
    out = []
    for p in POLLUTANTS:
        m, s = fnum(x.get(f"{p}_mesure_value")), fnum(x.get(f"{p}_exhst_perm_stdr_value"))
        if m is not None and s is not None and s > 0 and m > s:
            out.append((p, m, s))
    return out


GONE_BURST_NOTE = (" — 같은 실행에 이 사업장 배출구 {n}개가 한꺼번에 빠져 측정 자료 지연일 수 있어 C로 바로잡음"
                   "(이 API는 멈춘 배출구도 '가동중지' 상태 글자로 싣는다. 11-03 09:20 한 제련소에서 이렇게 빠진 15개가 같은 날 오전 값과 함께 다시 나옴)")
# 11-22: 예시에 다른 회사 이름('고려아연 온산')이 있으면 radar_today 회사 거르기(고려아연)에 포스코 광양 줄이 걸려 나왔다 — 저장분도 바꾼다
OLD_BURST_EXAMPLE = "11-03 09:20 고려아연 온산 15개가 같은 날 오전 값과 함께 다시 나옴"
NEW_BURST_EXAMPLE = "11-03 09:20 한 제련소에서 이렇게 빠진 15개가 같은 날 오전 값과 함께 다시 나옴"


GONE_ID = re.compile(r"^stk:gone:(.+):([^:]+):(\d{4}-\d{2}-\d{2})(?::work)?$")
BACK_TAIL = re.compile(r" — 이후 \d+개 다시 나타남(?:\([^)]*\))?$")


def _code_key(c):
    return (0, int(c), "") if str(c).isdigit() else (1, 0, str(c))


def fold_gone_bursts(events):
    """배출구 '목록에서 빠짐'이 같은 사업장·같은 실행에 BURST개 이상이면 C 한 줄(stk:goneburst)로 접는다 — 목록이 한꺼번에 줄어든 것(자료 지연).
    11-21 20:25 운영: 포스코 광양제철소 배출구 102개가 한꺼번에 빠져 C 102줄이 생겼다 — 레이더 C 목록을 덮고, 저장 이벤트 상한(300)에서
    다른 이벤트를 밀어낼 수 있었다. 접은 줄은 원래 id(ids)·번호(codes)를 지녀 같은 날 다시 만들지 않고, 다시 나타난 번호를 센다."""
    groups = {}
    for e in events:
        if e.get("kind") == "배출구 목록에서 빠짐" and GONE_ID.match(str(e.get("id", ""))):
            groups.setdefault((e.get("company"), e.get("site"), e.get("detectedAt")), []).append(e)
    first, members = {}, {}
    for key, es in groups.items():
        if len(es) < BURST:
            continue
        ms = [GONE_ID.match(e["id"]) for e in es]
        codes = sorted({m.group(2) for m in ms}, key=_code_key)
        back = sorted({m.group(2) for m, e in zip(ms, es) if "다시 나타남" in (e.get("text") or "")}, key=_code_key)
        company, site, at = key
        folded = {"id": f"stk:goneburst:{ms[0].group(1)}:{at}", "kind": "배출구 목록에서 빠짐", "tier": "C", "company": company, "site": site,
                  "detectedAt": at, "codes": codes, "ids": sorted(e["id"] for e in es), "backCodes": back,
                  "text": f"{site} 배출구 {len(codes)}개가 같은 실행에 한꺼번에 굴뚝 자동측정 목록에서 빠짐({', '.join(codes[:12])}{' 외' if len(codes) > 12 else ''})"
                          + GONE_BURST_NOTE.format(n=len(codes)).replace("C로 바로잡음", "C 한 줄로 접음")
                          + (f" — 이후 {len(back)}개 다시 나타남" if back else "")}
        first[es[0]["id"]] = folded
        members.update({e["id"]: key for e in es})
    out = []
    for e in events:
        eid = e.get("id")
        if eid in first:
            out.append(first[eid])
        elif eid in members:
            continue
        else:
            if str(eid or "").startswith("stk:goneburst:"):
                e["tier"] = "C"
            if OLD_BURST_EXAMPLE in (e.get("text") or ""):
                e["text"] = e["text"].replace(OLD_BURST_EXAMPLE, NEW_BURST_EXAMPLE)
            out.append(e)
    return out


def settle_burst(events, sid, code, when):
    """접은 '한꺼번에 빠짐' 줄의 번호가 다시 보이면 센다(한 번만)."""
    for e in events:
        if str(e.get("id", "")).startswith(f"stk:goneburst:{sid}:") and code in (e.get("codes") or []) and code not in (e.get("backCodes") or []):
            e["backCodes"] = sorted({*(e.get("backCodes") or []), code}, key=_code_key)
            e["text"] = BACK_TAIL.sub("", e.get("text") or "") + f" — 이후 {len(e['backCodes'])}개 다시 나타남(마지막 측정 {when})"
            e["tier"] = "C"


def collapse_long_gone(events):
    """같은 사업장·같은 실행에 '배출구 오래 빠짐'이 BURST개 이상이면 첫 줄만 B, 나머지는 C(같은 설비 묶음일 수 있음)."""
    groups = {}
    for e in events:
        if e.get("kind") == "배출구 오래 빠짐":
            groups.setdefault((e.get("company"), e.get("site"), e.get("detectedAt")), []).append(e)
    for es in groups.values():
        if len(es) < BURST:
            continue
        for e in sorted(es, key=lambda e: e.get("id") or "")[1:]:
            if "함께 사흘 넘게 빠짐" not in (e.get("text") or ""):
                e["text"] = (e.get("text") or "") + f" — 같은 실행에 이 사업장 배출구 {len(es)}개가 함께 사흘 넘게 빠짐(한 줄만 B)"
            e["tier"] = "C"


def collapse_bursts(events):
    """저장된 '새 배출구' 이벤트 가운데 같은 사업장·같은 실행에 BURST개 이상이면 C '배출구 목록 보강' 한 줄로 바꾼다
    (10-30 13:36: 고려아연 온산제련소 배출구 24개가 한꺼번에 A로 뜸 — 첫 실행 기준선 때 일부 배출구 값이 아직 없었던 것)."""
    groups = {}
    for e in events:
        if e.get("kind") == "새 배출구":
            groups.setdefault((e.get("company"), e.get("site"), e.get("detectedAt")), []).append(e)
    drop, add = set(), []
    for (company, site, at), es in groups.items():
        if len(es) < BURST:
            continue
        drop |= {e["id"] for e in es}
        codes = sorted((re.search(r"새 배출구 (\S+)번", e.get("text") or "") or [None, "?"])[1] for e in es)
        add.append({"id": f"stk:burst:{company}:{site}:{at}", "kind": "배출구 목록 보강", "tier": "C", "company": company, "site": site, "detectedAt": at,
                    "text": f"{site} 굴뚝 자동측정 목록에 배출구 {len(es)}개가 한꺼번에 새로 보임({', '.join(codes[:12])}{' 외' if len(codes) > 12 else ''}) — "
                            "측정 자료가 늦게 들어온 것일 수 있어 새 설비로 보지 않음(처음엔 A로 띄웠다가 바로잡음)"})
    return [e for e in events if e["id"] not in drop] + add


def norm(name):
    return re.sub(r"\s+", "", str(name or "").replace("（", "(").replace("）", ")").replace("㈜", "(주)"))


def judged_obs(obs, judge):
    """평일 교대 공장은 일하는 시간에 잰 관측만(판단 창·평소 값 모두)."""
    if judge is None:
        return obs
    return [o for o in obs if (lambda t: t is not None and judge(t))(obs_time(o[0]))]


def baseline(obs):
    """멈춤 판단 창(마지막 STOP_RUNS개) 앞의 관측 중앙값. 관측이 모자라면 None."""
    prior = [v for _, v in obs[:-STOP_RUNS] if v is not None]
    return statistics.median(prior) if len(prior) >= MIN_OBS else None


def is_low(v, base):
    return v is not None and v < max(LOW_ABS, base * LOW_REL)


STALE_HOURS = 12
# 오래 멈춘 배출구: 일상 정비는 보통 하루 안이다. 사흘(평일 교대 공장은 일하는 시간 72시간) 넘게 평소의 10% 아래면
# 사업장 크기와 상관없이 B — 11-02 경향 [단독] '포스코, 광양 2고로 전면 개수'(10-30): 광양 129·135번이 10-31부터 멈췄지만
# 137개 중 2개라 '일상 정비 수준' C로만 남았다(어느 설비인지는 자료에 없음).
LONG_STOP_HOURS = 72


# 오래 빠진 배출구·사업장: 멈춘 배출구는 목록에 '가동중지'로 남는다 — 사흘(평일 교대 공장은 일하는 시간 72시간) 넘게 목록에 없으면
# 측정 대상에서 빠진 것(설비 폐쇄·철거·측정 대상 제외)일 가능성이 2번 빠짐보다 훨씬 크다. 한 번만 B로 알린다
# (11-03 롯데케미칼 울산1공장 3·4·129번, 금호석유화학 울산고무공장 — 이틀 안팎 빠짐은 자료 지연과 가르기 어렵다).
LONG_GONE_HOURS = 72


def pre_stop_base(obs):
    """끝의 낮은 관측(STOP_RUNS개 이상)이 시작되기 전 관측의 중앙값 — 멈추기 전 평소 값. 그런 꼴이 아니면 None.
    평소 값을 붙들어 두기 전(11-02 전)에 멈춘 배출구를 되살린다: 포스코 광양 129·135번(10-31부터)이 11-02 11시 목록에서 빠졌다."""
    vals = [v for _, v in obs]
    for k in range(MIN_OBS, len(vals) - STOP_RUNS + 1):
        pre = [v for v in vals[:k] if v is not None]
        if len(pre) < MIN_OBS:
            continue
        b = statistics.median(pre)
        if b >= MEANINGFUL and not is_low(vals[k - 1], b) and all(is_low(v, b) for v in vals[k:]):
            return b
    return None


def stopped_since(st, base, judge=None):
    """끝에서부터 연달아 낮은 관측의 첫 측정 시각(멈춤 판단 창 관측만). 없으면 None."""
    obs = judged_obs(st.get("obs") or [], judge)
    # 12-19: 앞선 멈춤이 끝난 측정(stopLog 마지막 끝) 앞으로는 거슬러 가지 않는다 — 다시 움직였다 곧 멈춘 배출구의 평소 값이 바뀌면
    # 4일 관측 창 맨 앞까지 낮게 보여, 여수 용성1단지 52번이 '멈춤 11-23 05:00부터'인데 앞선 멈춤 기록은 11-23 23:00~11-26 02:00였다
    # (새 멈춤이 앞선 멈춤보다 먼저 시작한 꼴, 그 자리에서 '오래 멈춤' B가 날 수 있다)
    log = [e for e in st.get("stopLog") or [] if isinstance(e, list) and len(e) == 2]
    floor = obs_time(str(log[-1][1])[:16]) if log else None
    first = None
    for mdt, v in reversed(obs):
        t = obs_time(mdt)
        if not is_low(v, base) or (floor is not None and t is not None and t <= floor):
            break
        first = mdt
    return obs_time(first) if first else None


def clamp_stop_start(st):
    """저장된 멈춤 시작이 앞선 멈춤 끝(stopLog 마지막 끝)보다 앞이면 그 끝으로 당긴다. 바꿨으면 True.
    12-22 운영: #2156은 새로 잡는 멈춤 시작만 고쳐, 그 전에 저장된 여수 용성1단지 52번 '멈춤 11-23 05:00부터'가 앞선 멈춤
    11-23 23:00~11-26 02:00과 함께 그대로 보였다(다시 움직여야 지워지는 값). 새 멈춤은 그 끝 뒤에 시작했으니 끝 시각이 가장 이른 시작이다.
    '오래 멈춤' B는 같은 멈춤이라 다시 내지 않는다(longStopFor도 함께 옮김)."""
    since = st.get("stoppedSince")
    log = [e for e in st.get("stopLog") or [] if isinstance(e, list) and len(e) == 2]
    if not since or not log:
        return False
    end = str(log[-1][1] or "")[:16]
    if not end or str(since) >= end:
        return False
    if st.get("longStopFor") == since:
        st["longStopFor"] = end
    st["stoppedSince"] = end
    return True


# 배출구 멈춤 기록: 멈췄다 다시 움직이면 시작·끝을 남긴다. 같은 배출구가 자주 짧게 멈췄다면 일상 정비·간헐 가동일 수 있어
# 멈춤 알림에 앞선 멈춤을 함께 적는다(11-03: 현대제철 순천 81~83번처럼 처음 보는 멈춤인지 되풀이인지 화면에서 알 수 없었다).
# 관측은 4일치만 쌓여 그 전 멈춤은 이 기록으로만 안다 — 기록은 11-03부터라 그 전 멈춤은 없다고 단정하지 않는다.
STOP_LOG_KEEP = 8
STOP_LOG_DAYS = 90


def log_stop_end(st, end, now):
    """멈춤이 끝난 배출구(running으로 돌아옴): [시작, 끝]을 stopLog에 더한다(최근 STOP_LOG_KEEP번·STOP_LOG_DAYS일). 시작이 없으면 그대로."""
    start = st.get("stoppedSince")
    if not start:
        return False
    cut = f"{now - dt.timedelta(days=STOP_LOG_DAYS):%Y-%m-%d %H:%M}"
    log = [e for e in st.get("stopLog") or [] if isinstance(e, list) and len(e) == 2 and str(e[1]) >= cut]
    if not log or log[-1][0] != start:
        log.append([start, str(end or "")[:16]])
    st["stopLog"] = log[-STOP_LOG_KEEP:]
    return True


def stop_history(st, now, days=30):
    """멈춤 알림에 붙일 앞선 멈춤 문구 — 최근 days일 안에 끝난 멈춤만. 없으면 ''(기록 시작 전은 모름)."""
    cut = f"{now - dt.timedelta(days=days):%Y-%m-%d %H:%M}"
    log = [e for e in st.get("stopLog") or [] if isinstance(e, list) and len(e) == 2 and str(e[1]) >= cut]
    if not log:
        return ""
    def span(e):
        a, b = obs_time(e[0]), obs_time(e[1])
        hours = f" {((b - a).total_seconds() / 3600):.0f}시간" if a and b and b >= a else ""
        end = str(e[1])[11:16] if str(e[1])[:10] == str(e[0])[:10] else str(e[1])[5:16]
        return f"{str(e[0])[5:16]}~{end}{hours}"
    shown = " · ".join(span(e) for e in log[-3:])
    return f", 최근 {days}일 앞선 멈춤 {len(log)}번({shown}{' 등' if len(log) > 3 else ''})"


# 평일 교대 공장의 매일 같은 시각 멈춤(12-12 운영: 현대차 울산 509·519·520·535번이 평일마다 17:00~다음 날 08:00 멈춤 — '배출구 멈춤 신호'가
# 12-08·12-09·12-11·12-12 밤마다 떴다). 최근 30일 멈춤 기록에 같은 시각(±1시간)에 시작해 사흘 안에 끝난 멈춤이 2번 넘게 있으면 일과로 보고
# 새 멈춤 신호로 내지 않는다. 길어지면 '배출구 오래 멈춤'(일하는 시간 72시간)이 그대로 알린다. 연속 가동 사업장에는 쓰지 않는다.
DAILY_STOP_MIN = 2
DAILY_STOP_SLACK_MIN = 60


def daily_stop(st, now, days=30):
    since = obs_time(st.get("stoppedSince")) if st.get("stoppedSince") else None
    if since is None:
        return False
    cut = f"{now - dt.timedelta(days=days):%Y-%m-%d %H:%M}"
    at = since.hour * 60 + since.minute
    n = 0
    for e in st.get("stopLog") or []:
        if not (isinstance(e, list) and len(e) == 2 and str(e[1]) >= cut and str(e[0]) != str(st.get("stoppedSince"))):
            continue
        a, b = obs_time(e[0]), obs_time(e[1])
        if not a or not b or b < a or b - a > dt.timedelta(hours=72):
            continue
        diff = abs(a.hour * 60 + a.minute - at)
        if min(diff, 1440 - diff) <= DAILY_STOP_SLACK_MIN:
            n += 1
    return n >= DAILY_STOP_MIN


def stack_state(st, now=None, judge=None):
    """'stopped' | 'running' | 'unknown'(관측 부족·원래 거의 0). 측정 시각이 STALE_HOURS 넘게 그대로면(값이 안 들어옴) 멈춤으로 본다.
    judge가 있으면(평일 교대 공장) 일하는 시간 관측만 보고, 측정 시각 멈춤도 일하는 시간으로 센다."""
    obs = judged_obs(st.get("obs") or [], judge)
    prior = baseline(obs)
    # 멈춤이 이어지는 동안은 멈추기 전 평소 값으로 본다 — 관측이 4일치만 쌓여, 이틀쯤 지나면 낮은 값이 중앙값을 끌어내려
    # '원래 거의 0'(판단 안 함)으로 바뀌고 멈춤 목록에서 조용히 빠졌다.
    usual = st.get("usual") if st.get("stoppedSince") else pre_stop_base(obs)
    if usual is not None and (prior is None or prior < usual):
        prior = usual
    # 사흘 넘게 멈췄다 다시 켠 배출구: 관측이 4일치만 쌓여 멈춤 동안 값이 없던 배출구는 다시 켠 직후 값(점화 때 일산화탄소 등)만으로
    # 평소 값이 정해진다 — 12-19 00:21 OCI 군산공장 3번이 771시간 멈춤 뒤 12-14 17:00 다시 켜며 일산화탄소 475~825를 보내자
    # 평소 값이 475.8로 잡혀, 멈추기 전 평소(34.4)의 28%인 9.72를 '멈춤'으로 보고 '사업장 가동 중단 신호' B를 냈다.
    # 다시 켠 뒤 관측이 4일치 다 찰 때까지는 멈추기 전 평소 값을 넘지 않게 한다(멈춤 판단이 더 느슨해지는 쪽).
    rb = st.get("restartBase")
    if isinstance(rb, list) and len(rb) == 2 and isinstance(rb[0], (int, float)) and rb[0] >= MEANINGFUL \
            and prior is not None and prior > rb[0]:
        prior = float(rb[0])
    vals = [v for _, v in obs if v is not None]
    base = prior if prior is not None else (statistics.median(vals) if len(vals) >= MIN_OBS else None)
    if base is None or base < MEANINGFUL:
        return "unknown", base
    if now is not None and st.get("lastDt"):
        last_t = obs_time(st["lastDt"])
        if last_t is not None:
            age = working_hours_between(last_t, now, judge) if judge else (now - last_t).total_seconds() / 3600
            if age > STALE_HOURS:
                return "stopped", base
    last = [v for _, v in obs[-STOP_RUNS:]]
    if prior is not None and len(last) == STOP_RUNS and all(is_low(v, base) for v in last):
        return "stopped", base
    if last and last[-1] is not None and not is_low(last[-1], base):
        return "running", base
    return "unknown", base


OUTAGE_MARK = "원천 자료가 끊긴 실행(검색은 정상 응답인데 사업장이 한꺼번에 0곳)에 생긴 빠짐"


def sid_seen_before(site):
    return bool(site.get("lastSeen"))


def run(cfg, *, now, previous=None, key, get=None, sleep=time.sleep, clock=time.monotonic):
    started = clock()
    stamp = now.isoformat(timespec="seconds")
    prev = previous if isinstance(previous, dict) else {}
    first = not prev.get("sites")
    # 새로 넣은 출입처(11-01 석유화학·정유 6곳)는 그 회사의 첫 실행을 기준선으로 — 사업장·배출구가 모두 '새것'으로 뜨지 않게
    known_companies = {s.get("company") for s in (prev.get("sites") or []) if isinstance(s, dict)}
    sites = {s["id"]: s for s in prev.get("sites") or [] if isinstance(s, dict) and s.get("id")}
    keep_from = (now - dt.timedelta(days=KEEP_EVENTS_DAYS)).isoformat()
    events = fold_gone_bursts(collapse_bursts([e for e in prev.get("events") or [] if isinstance(e, dict) and e.get("detectedAt", "") >= keep_from]))
    retier_new(events, sites, prev.get("baselineSince"))
    weekday_companies = {c["company"] for c in cfg["companies"] if c.get("schedule") == "weekday"}
    restore_size_retier(events)
    retier_offhours(events, weekday_companies)
    retier_rest_gone(events)
    retier_marginal(events)
    retier_restart_exceed(events, sites, now)
    retier_status_transitions(events)
    retier_maintenance_stops(events)
    known = {e["id"] for e in events} | {i for e in events for i in e.get("ids") or []}   # 접은 줄의 원래 id도(같은 날 다시 만들지 않게)
    fresh, errors, ok_terms, seen_sites = [], [], 0, set()
    day = now.date().isoformat()

    def settle(prefix, note, marker="다시 나타남"):
        """목록에서 빠졌다던 것이 다시 나타나면 그 이벤트를 C로 내리고 '다시 나타남'을 붙인다(일시적 누락).
        이미 C인 것(주말·밤에 빠진 것)에도 붙인다 — 11-02 동국제강 포항·KG스틸 당진·세아제강 창원이 다시 측정됐는지 화면에서 안 보였다."""
        for e in fresh + events:
            eid = str(e.get("id", ""))
            if eid == prefix or eid.startswith(prefix + ":"):
                if marker not in (e.get("text") or ""):
                    e["text"] = (e.get("text") or "") + note
                e["tier"] = "C"

    notes = {x["name"]: x["note"] for x in sites.values() if x.get("note") and x.get("name")}

    def emit(eid, kind, tier, company, site, text):
        text = with_area(text, site, (sites.get(f"{company}:{norm(site)}") or {}).get("area"))
        if kind in NOTE_KINDS and notes.get(site):
            text = f"{text} · ⓘ {notes[site]}"
        if eid not in known:
            known.add(eid)
            fresh.append({"id": eid, "kind": kind, "tier": tier, "company": company, "site": site, "text": text[:1000], "detectedAt": stamp})

    # 12-17: 검색을 먼저 다 한다(회사 차례대로). 일시 오류로 실패한 검색어는 끝에 RETRY_WAIT초 쉬고 한 번 더(실행 시간 한도 안)
    got = [[] for _ in cfg["companies"]]
    failed = [[] for _ in cfg["companies"]]
    unreachable = 0
    for i, comp in enumerate(cfg["companies"]):
        for term in comp["terms"]:
            if clock() - started > RUN_BUDGET:
                failed[i].append((term, "실행 시간 한도 — 다음 실행에"))
                continue
            if not ok_terms and unreachable >= UNREACHABLE_STOP:
                failed[i].append((term, UNREACHABLE_NOTE))
                continue
            try:
                got[i] += fetch(term, key, get=get, sleep=sleep)
                ok_terms += 1
            except ApiError as e:
                failed[i].append((term, str(e)))
                unreachable += str(e) in UNREACHABLE
            sleep(0.3)
    stopped = not ok_terms and unreachable >= UNREACHABLE_STOP
    again = [(i, t) for i, xs in enumerate(failed) for t, e in xs if transient(e)]
    retried = recovered = 0
    if again and not stopped and clock() - started + RETRY_WAIT < RUN_BUDGET:
        sleep(RETRY_WAIT)
        for i, t in again:
            if clock() - started > RUN_BUDGET:
                break
            retried += 1
            try:
                got[i] += fetch(t, key, get=get, sleep=sleep)
            except ApiError as e:
                failed[i] = [(tt, f"{ee}, {RETRY_WAIT:.0f}초 뒤 다시 물어도 {e}" if tt == t else ee) for tt, ee in failed[i]]
                continue
            finally:
                sleep(0.3)
            ok_terms += 1
            recovered += 1
            failed[i] = [(tt, ee) for tt, ee in failed[i] if tt != t]

    scanned = set()
    for i, comp in enumerate(cfg["companies"]):
        own = re.compile(comp["own"])
        comp_first = first or comp["company"] not in known_companies
        judge = working if comp.get("schedule") == "weekday" else None
        off = judge is not None and not judge(now)  # 평일 교대 공장의 쉬는 시간: 빠짐을 세지 않는다
        rows, ok = got[i], not failed[i]
        errors += [f"{t}({e})" for t, e in failed[i]]
        if ok:
            scanned.add(comp["company"])
        by_site = {}
        for x in rows:
            name = str(x.get("fact_manage_nm") or "").strip()
            if name and own.search(name):
                by_site.setdefault(name, []).append(x)
        for name, xs in by_site.items():
            sid = f"{comp['company']}:{norm(name)}"
            seen_sites.add(sid)
            s = sites.get(sid)
            if s is None:
                s = {"id": sid, "company": comp["company"], "name": name, "area": xs[0].get("area_nm"), "firstSeen": stamp, "stacks": {}}
                sites[sid] = s
                watched = age_days(prev.get("baselineSince"), now) if prev.get("baselineSince") else 0.0
                if not comp_first:
                    # 감시를 14일 넘게 돌린 뒤 처음 나타난 사업장만 A(초기에는 검색 결과가 덜 차거나 쉬던 사업장일 수 있다)
                    tier = new_tier(watched)
                    emit(f"stk:newsite:{sid}", "새 사업장(굴뚝 측정)", tier, comp["company"], name,
                         f"{name}({xs[0].get('area_nm') or '지역 미상'}) 굴뚝 자동측정 목록에 새로 나타남 — 배출구 {len(xs)}개. 새 공장·설비 가동 또는 이름 변경일 수 있음(회사 확인)"
                         + ("" if tier == "A" else f" · 감시 {watched:.1f}일째라 쉬던 사업장이 다시 측정된 것일 수 있음"))
            s.update(name=name, area=xs[0].get("area_nm") or s.get("area"), lastSeen=stamp)
            note = site_note(comp, name, s.get("area"))
            if note:
                s["note"], notes[name] = note, note
            else:
                s.pop("note", None)
                notes.pop(name, None)
            stacks = s.setdefault("stacks", {})
            # 이 사업장을 본 실행 수(예전 저장본에는 없으니 배출구 관측 수 가운데 가장 큰 값으로 시작)
            s["runs"] = s.get("runs", max([len(v.get("obs") or []) for v in stacks.values()] or [0])) + 1
            present, new_codes, halted, resumed = set(), [], [], []
            for x in xs:
                code = str(x.get("stack_code") or "").strip()
                if not code:
                    continue
                present.add(code)
                st = stacks.get(code)
                if st is not None:  # 빠졌다던 배출구가 지금 있으면(예전 저장본에서 이미 돌아온 것도) 그 이벤트에 '다시 나타남'
                    settle(f"stk:gone:{sid}:{code}", f" — 이후 다시 나타남(측정 {x.get('mesure_dt')}, 일시적 누락)")
                    settle_burst(fresh + events, sid, code, x.get("mesure_dt"))
                    if st.get("longGoneFor"):
                        settle(f"stk:longgone:{sid}:{code}", f" — 이후 다시 나타남(측정 {x.get('mesure_dt')})")
                        st.pop("longGoneFor", None)
                if st is None:
                    st = {"firstSeen": stamp, "obs": []}
                    stacks[code] = st
                    if not comp_first and not s.get("firstSeen") == stamp:
                        new_codes.append((code, x))
                mdt = x.get("mesure_dt")
                st.pop("workMissing", None)
                stt = status_of(x)
                before = (st.get("status") or [None])[0]
                last_v = (st.get("obs") or [[None, None]])[-1][1]
                if stt is None or (before in STOP_STATUS and stt not in STOP_STATUS):
                    # '가동중지'였던 배출구가 다시 평소 같은 숫자를 보냄 — 재가동일 수 있다(아래에서 사업장 단위로 묶음).
                    # 평일 교대 공장은 세지 않는다(아침마다 가동중지 → 숫자가 일상)
                    cur = peak(x)
                    if before in STOP_STATUS and cur is not None and cur >= MEANINGFUL and judge is None:
                        resumed.append((code, before, str((st.get("status") or [None, ""])[1]), cur))
                if stt is None:
                    st.pop("status", None)
                elif before != stt:
                    st["status"] = [stt, mdt]
                    # 숫자로 돌던 배출구가 이번 측정에 '가동중지'로 바뀐 것(사업장이 보낸 시설 멈춤 신고) — 아래에서 사업장 단위로 묶는다.
                    # 평일 교대 공장은 세지 않는다(교대가 끝난 저녁의 가동중지는 일상). 다른 칸 숫자가 평소처럼 남아 있으면 세지 않는다.
                    cur = peak(x)
                    if (stt in STOP_STATUS and before not in STOP_STATUS and last_v is not None and last_v >= MEANINGFUL
                            and (cur is None or is_low(cur, last_v)) and judge is None):
                        halted.append((code, stt, last_v))
                if st.get("lastDt") == mdt and st.get("obs"):
                    st["missing"] = 0
                    continue  # 측정 시각이 그대로면 같은 관측을 두 번 쌓지 않는다
                if backfill_status_gap(st, stt):
                    st["statusBackfilled"] = True
                st["obs"] = (st.get("obs") or [])[-(OBS_KEEP - 1):] + [[mdt, reading(x)]]
                st["lastDt"], st["missing"] = mdt, 0
                # 배출허용기준 초과: 새 측정 시각마다 한 번. 처음 넘으면 B, 다음 측정(이 감시의 다음 실행)에도 넘으면 A(지속)
                over = {p: (m, lim) for p, m, lim in exceedances(x)}
                runs = st.setdefault("exceed", {})
                for p in list(runs):
                    if p not in over:
                        del runs[p]
                # 직전까지 '가동중지'였거나 멈춤으로 판단하던 배출구가 다시 값을 보내며 넘은 것: 가동 개시 직후 값일 수 있다
                # (11-03 13:47 금호석유화학 여수제1에너지 4번: 10:30 '가동중지' → 12:30 먼지 47.99/20·질소산화물 88.24/59.5)
                restarting = before in STOP_STATUS or bool(st.get("stoppedSince"))
                for p, (m, lim) in over.items():
                    ep = runs.get(p) or {"start": mdt, "count": 0, "first": [m, lim], **({"restart": True} if restarting else {})}
                    ep["count"] += 1
                    runs[p] = ep
                    s.setdefault("exceedLog", [])
                    s["exceedLog"] = (s["exceedLog"] + [{"stack": code, "pollutant": p, "value": m, "limit": lim, "at": mdt}])[-EXCEED_KEEP:]
                    odd = " — 기준의 20배 넘는 값이라 측정기 이상값일 수 있음" if m > lim * 20 else ""
                    what = f"{name} 배출구 {code}번 {POL_KO[p]} 측정값 {num_josa(m, '이가')} 배출허용기준 {num_josa(lim, '을를')} 넘음(기준의 {ratio_text(m, lim)}배, 측정 {mdt}){odd}"
                    tail = " · 실시간 자동측정 값(확정 전). 측정기 점검·교정 중 값일 수 있음 — 초과 판정·행정처분은 한국환경공단·관할 지자체 확인"
                    if comp_first:
                        continue
                    # 기준을 5% 안쪽으로 넘은 값은 한 단계 낮춘다(처음 C, 지속 B) — 실시간 값의 반올림·교정 오차 범위일 수 있다
                    # (10-31 운영: 고려아연 온산제련소 77번 황산화물 141.58/140, 기준의 1.01배 한 번이 B로 떴다).
                    small = max(m / lim, ep["first"][0] / ep["first"][1]) < MARGINAL
                    note = f" — 기준을 {MARGINAL - 1:.0%} 안쪽으로 넘은 값이라 한 단계 낮춤" if small else ""
                    # 재가동 직후 처음 넘은 값은 한 단계 낮춘다(B→C). 다음 실행에도 넘으면(지속) 그대로 A — 가동 개시 값만으로 설명되지 않는다.
                    if ep.get("restart"):
                        note += RESTART_NOTE
                    if ep["count"] == 1:
                        emit(f"stk:exceed:{sid}:{code}:{p}:{ep['start']}", "배출허용기준 초과(측정값)", "C" if small or ep.get("restart") else "B",
                             comp["company"], name, what + note + tail)
                    elif ep["count"] == 2:
                        emit(f"stk:exceed2:{sid}:{code}:{p}:{ep['start']}", "배출허용기준 초과 지속", "B" if small else "A", comp["company"], name,
                             f"{what} — {ep['start']} 측정부터 이 감시의 실행 2번 연속 초과(처음 {ep['first'][0]:g}){note}" + tail)
                    elif ep["count"] == LONG_EXCEED_RUNS:
                        # 약 하루 이어진 초과(11-08): 실시간 값 한두 번보다 강한 신호 — 그래도 확정 전 값이라 B까지
                        strong = m / lim >= LONG_EXCEED_RATIO and not small
                        emit(f"stk:exceedlong:{sid}:{code}:{p}:{ep['start']}", "배출허용기준 장기 초과", "B" if strong else "C", comp["company"], name,
                             f"{what} — {ep['start']} 측정부터 이 감시의 실행 {LONG_EXCEED_RUNS}번({span_text(ep['start'], mdt)}) 연속 초과(처음 {ep['first'][0]:g})"
                             + ("" if strong else f" — 기준의 {LONG_EXCEED_RATIO}배 아래라 C") + note.replace(RESTART_NOTE, LONG_RESTART_NOTE) + tail)
            if new_codes:
                days = age_days(s.get("firstSeen"), now)
                tier = new_tier(days)
                if s["runs"] > MATURE_RUNS and len(new_codes) < BURST and tier != "C":
                    for code, x in new_codes:
                        emit(f"stk:newstack:{sid}:{code}", "새 배출구", tier, comp["company"], name,
                             f"{name} 굴뚝 자동측정에 새 배출구 {code}번이 생김(측정 {x.get('mesure_dt')}, 가장 큰 측정값 {peak(x)}, "
                             f"이 사업장을 {days:.0f}일·{s['runs'] - 1}번 지켜보는 동안 없던 번호) — "
                             + ("새 설비 가동 또는 오래 쉬던 설비 재가동 가능성" if tier == "A" else "간헐 가동 설비가 다시 측정된 것일 수 있음(새 설비 여부 미확인)")
                             + ", 어떤 설비인지는 회사 확인")
                else:
                    codes = [c for c, _ in new_codes]
                    emit(f"stk:burst:{comp['company']}:{name}:{stamp}", "배출구 목록 보강", "C", comp["company"], name,
                         f"{name} 굴뚝 자동측정 목록에 배출구 {len(codes)}개가 새로 보임({', '.join(codes[:12])}{' 외' if len(codes) > 12 else ''}) — "
                         + ("한꺼번에 여러 개라 " if len(codes) >= BURST else f"이 사업장을 {days:.1f}일·{s['runs'] - 1}번만 봐서 ")
                         + "간헐 가동·측정 자료 지연일 수 있어 새 설비로 보지 않음")
            # 사업장이 직전 실행에 통째로 목록에서 빠졌다가 돌아왔으면, 그 전에 빠졌던 배출구 횟수를 이어 세지 않는다
            # (11-03 09:20 고려아연 온산 15개: 11-02 18:20 빠짐 → 21:20~06:20 사업장 통째 빠짐 → 09:20 '2번 연속' B. 15시간 사이 두 번이었다)
            came_back = s.get("missingRuns", 0) > 0
            for code, st in stacks.items():
                if code not in present and not off:
                    if came_back:
                        st["missing"], st["workMissing"] = 0, 0
                    st["missing"] = st.get("missing", 0) + 1
                    if working(now):
                        st["workMissing"] = st.get("workMissing", 0) + 1
                    wm = st.get("workMissing", 0)
                    what = f"{name} 배출구 {code}번이 굴뚝 자동측정 목록에서 {MISSING_RUNS}번 연속 빠짐 — 설비 폐쇄·측정 대상 변경일 수 있음(회사 확인)"
                    # 6번 넘게 관측된 배출구만(초기에는 측정 자료가 늦게 들어와 목록이 들쑥날쑥하다).
                    # B는 평일 일하는 시간에 2번 연속 빠졌을 때만 — 쉬는 시간에 빠진 것은 C로 알리고 평일에 다시 본다.
                    if not comp_first and len(st.get("obs") or []) >= MIN_OBS:
                        if st["missing"] == MISSING_RUNS:
                            emit(f"stk:gone:{sid}:{code}:{day}", "배출구 목록에서 빠짐", "B" if wm >= MISSING_RUNS else "C", comp["company"], name,
                                 what + ("" if wm >= MISSING_RUNS else REST_NOTE))
                        elif wm == MISSING_RUNS:
                            emit(f"stk:gone:{sid}:{code}:{day}:work", "배출구 목록에서 빠짐", "B", comp["company"], name,
                                 f"{name} 배출구 {code}번이 쉬는 시간부터 {st['missing']}번 연속 굴뚝 자동측정 목록에서 빠졌고 평일 일하는 시간에도 "
                                 f"{MISSING_RUNS}번 연속 없음 — 설비 폐쇄·측정 대상 변경일 수 있음(회사 확인)")
                    last_t = obs_time(st.get("lastDt"))
                    if not comp_first and len(st.get("obs") or []) >= MIN_OBS and last_t is not None and st["missing"] >= MISSING_RUNS \
                            and st.get("longGoneFor") != st.get("lastDt"):
                        gone_h = working_hours_between(last_t, now, judge) if judge else (now - last_t).total_seconds() / 3600
                        if gone_h >= LONG_GONE_HOURS:
                            st["longGoneFor"] = st.get("lastDt")
                            vals = [v for _, v in st.get("obs") or [] if v is not None]
                            usual = statistics.median(vals) if vals else None
                            emit(f"stk:longgone:{sid}:{code}:{str(st.get('lastDt'))[:10]}", "배출구 오래 빠짐", "B", comp["company"], name,
                                 f"{name} 배출구 {code}번이 사흘 넘게 굴뚝 자동측정 목록에 없음 — 마지막 측정 {st.get('lastDt')}"
                                 + (f"(평소 {usual:.1f})" if usual is not None else "") + f", 그 뒤 {'일하는 시간 ' if judge else ''}{gone_h:.0f}시간. "
                                 "멈춘 배출구는 목록에 '가동중지'로 남으므로 측정 대상에서 빠진 것일 수 있음 — 설비 폐쇄·철거·측정 대상 변경인지 회사·환경공단 확인")

            # 사업장 가동 판단: 평소 움직이던 배출구 가운데 멈춘 것
            judged = {code: stack_state(st, now, judge) for code, st in stacks.items() if code in present}
            meaningful = {c: b for c, (state, b) in judged.items() if state in ("running", "stopped")}
            stopped = sorted((c for c, (state, _) in judged.items() if state == "stopped"), key=lambda c: -(judged[c][1] or 0))
            was = set(s.get("stopped") or [])
            # 같은 멈춤이 이어지는 배출구는 새로 멈춘 것이 아니다 — 측정 쪽 상태 글자('측정자료확인중' 등, 값 없음)로 한두 번 판단 안 함이
            # 됐다가 다시 0으로 잡혀도 멈춤 시작(stoppedSince)은 그대로다(다시 움직여야 지워진다). 11-16~11-21 OCI 군산공장 17번(11-15부터)·
            # 3번(11-12부터)이 매일 오전 판단 안 함 → 오후 다시 멈춤이 되며 '사업장 가동 중단 신호' B가 엿새 연속 났다.
            newly = [c for c in stopped if c not in was and not stacks[c].get("stoppedSince")]
            s["stopped"], s["meaningful"] = stopped, len(meaningful)
            # 오래 멈춘 배출구(사흘 넘게): 사업장 크기와 상관없이 B 한 번. 멈춤 시작 시각은 배출구에 남긴다(관측은 4일치만 쌓여
            # 다시 셀 때마다 시작이 밀린다) — 다시 움직이면 지운다.
            for c, (state, _) in judged.items():
                if state == "running":
                    st = stacks[c]
                    if st.get("longStopFor") and isinstance(st.get("usual"), (int, float)) and st["usual"] >= MEANINGFUL:
                        st["restartBase"] = [st["usual"], st.get("lastDt")]   # 멈추기 전 평소 값 — 다시 켠 직후 값이 평소 값이 되지 않게
                    elif st.get("restartBase"):
                        obs_c = st.get("obs") or []
                        if len(obs_c) >= OBS_KEEP and str(obs_c[0][0]) >= str(st["restartBase"][1] or ""):
                            st.pop("restartBase")   # 다시 켠 뒤 관측만 4일치 쌓임 — 그 값으로 평소를 정한다
                    clamp_stop_start(st)   # 예전에 저장된 시작이 앞선 멈춤 끝보다 앞이면 기록 차례가 꼬인다
                    log_stop_end(st, st.get("lastDt"), now)
                    for k in ("stoppedSince", "usual", "longStopFor"):
                        st.pop(k, None)
            fresh_long = []
            for c in stopped:
                st = stacks[c]
                clamp_stop_start(st)
                since = obs_time(st.get("stoppedSince")) if st.get("stoppedSince") else None
                if since is None:
                    since = stopped_since(st, judged[c][1] or 0, judge) or obs_time(st.get("lastDt"))
                    if since is None:
                        continue
                    st["stoppedSince"], st["usual"] = f"{since:%Y-%m-%d %H:%M}", round(judged[c][1] or 0, 3)
                hours = working_hours_between(since, now, judge) if judge else (now - since).total_seconds() / 3600
                if hours >= LONG_STOP_HOURS and st.get("longStopFor") != st["stoppedSince"]:
                    st["longStopFor"] = st["stoppedSince"]
                    fresh_long.append((c, since, hours))
            if fresh_long and not comp_first:
                emit(f"stk:longstop:{sid}:{','.join(c for c, _, _ in fresh_long[:6])}:{day}", "배출구 오래 멈춤", "B", comp["company"], name,
                     f"{name}: 배출구 {len(fresh_long)}개가 사흘 넘게 평소의 10% 아래 — "
                     + ", ".join(f"{c}번(평소 {judged[c][1]:.1f}→최근 {stacks[c]['obs'][-1][1] if stacks[c].get('obs') else '?'}, "
                                 f"{since:%m-%d %H:%M}부터 {'일하는 시간 ' if judge else ''}{h:.0f}시간{status_note(stacks[c])})" for c, since, h in fresh_long[:6])
                     + f" · 사업장 전체 평소 움직이던 {len(meaningful)}개 중 지금 멈춤 {len(stopped)}개. 일상 정비보다 긴 멈춤 — "
                     "설비 정지·개수·연료 전환·측정기 이상 중 무엇인지는 회사 확인(배출구 번호만 있고 설비 이름은 자료에 없음)")
            top = sorted(meaningful, key=lambda c: -(meaningful[c] or 0))[:3]
            # 상태 글자 전환: 한 실행에 3개 이상, 또는 큰 배출구(평소 값 상위 3)가 '보수중'·'가동중지'로 바뀌면 B(11-03 탐침 117:
            # 포스코 광양 배출구 34개 '보수중'·8개 '가동중지' — 예전엔 숫자만 읽어 보이지 않았다. 언제부터인지는 이 감시가 본 뒤부터만 안다)
            # 큰 배출구는 평소 값 기준(방금 바뀐 배출구는 아직 '멈춤' 판단 전이라 meaningful에 없다)
            top_base = sorted((c for c, (_, b) in judged.items() if b is not None and b >= MEANINGFUL), key=lambda c: -(judged[c][1] or 0))[:3]
            halt_b = bool(halted) and size_rule([c for c, _, _ in halted], judged, top_base)
            if halted and not comp_first and not off and (halt_b or len(halted) >= 3):
                now_halt = {k: sum(1 for v in stacks.values() if (v.get("status") or [None])[0] == k) for k in SHOWN_STATUS}
                emit(f"stk:halt:{sid}:{day}:{','.join(c for c, _, _ in halted[:6])}", HALT_KINDS[0], "B" if halt_b else "C", comp["company"], name,
                     f"{name}: 배출구 {len(halted)}개가 이번 측정에서 상태 글자 '가동중지'로 바뀜(사업장이 보낸 시설 멈춤 신고) — "
                     + ", ".join(f"{c}번(직전 값 {v:g}→'{t}')" for c, t, v in halted[:8])
                     + f" · 사업장 전체 지금 가동중지 {now_halt['가동중지']}개(측정기 보수중 {now_halt['보수중']}개). 정기보수·설비 개수·가동 조정 중 무엇인지는 회사 확인"
                     + HALT_NOTE + ("" if halt_b else HALT_SMALL_NOTE))
            resume_b = bool(resumed) and size_rule([c for c, _, _, _ in resumed], judged, top_base)
            if resumed and not comp_first and not off and (resume_b or len(resumed) >= 3):
                now_halt = {k: sum(1 for v in stacks.values() if (v.get("status") or [None])[0] == k) for k in SHOWN_STATUS}
                emit(f"stk:resume:{sid}:{day}:{','.join(c for c, _, _, _ in resumed[:6])}", HALT_KINDS[1], "B" if resume_b else "C", comp["company"], name,
                     f"{name}: '가동중지'였던 배출구 {len(resumed)}개가 다시 측정값을 보냄 — "
                     + ", ".join(f"{c}번('{t}', 처음 본 측정 {since[5:] or '?'} → 지금 {v:g})" for c, t, since, v in resumed[:8])
                     + f" · 사업장 전체 지금 가동중지 {now_halt['가동중지']}개(측정기 보수중 {now_halt['보수중']}개). 재가동인지는 회사 확인"
                     + HALT_NOTE + ("" if resume_b else HALT_SMALL_NOTE))
            share = len(stopped) / len(meaningful) if meaningful else 0
            load = sum(v or 0 for v in meaningful.values()) or 1
            # 예전 규칙(2개 이상이면 B)으로 저장된 작은 멈춤은 사업장 크기 기준으로 다시 본다(10-31 09:17 포스코 광양 137개 중 2개).
            # 사업장 크기 규칙(SIZE_RULE_FROM) 뒤에 생긴 이벤트는 그 규칙으로 이미 판정했다 — 다시 보면 그때그때 평소 움직이던 수가
            # 달라져(배출구가 목록에서 빠지거나 상태 글자로 판단 안 함이 되면) '1개 중 1개'처럼 엉뚱하게 내려간다(11-03 13:47 현대제철 포항1공장 7번).
            for e in events:
                if e.get("tier") != "B" or e.get("kind") != "배출구 멈춤 신호" or not str(e.get("id", "")).startswith(f"stk:stop:{sid}:"):
                    continue
                if str(e.get("detectedAt") or "") >= SIZE_RULE_FROM:
                    continue
                codes = re.findall(r"(\S+?)번\(평소", e.get("text") or "")
                if (codes and len(codes) < max(2, math.ceil(len(meaningful) * STOP_B_SHARE)) and not any(c in top for c in codes)
                        and sum(meaningful.get(c) or 0 for c in codes) < STOP_B_LOAD * load):
                    e["tier"] = "C"
                    e["text"] = (e.get("text") or "") + (f" — 평소 움직이던 {len(meaningful)}개 중 {len(codes)}개라 일상 정비 수준일 수 있어 C로 바로잡음"
                                                         "(사업장 크기 기준: 5%·상위 3·평소 값 10%)")
            if judge and newly:
                newly = [c for c in newly if not daily_stop(stacks[c], now)]
            if newly:
                # 멈춤 시작(끝에서부터 연달아 낮은 첫 측정)을 함께 적는다 — 상태 글자를 11-03에야 읽기 시작해, 그 전부터 '가동중지'였던
                # 배출구가 오늘 처음 멈춤으로 잡혔다(11-03 11:45 현대제철 순천 81~83번 A: 실제로는 10-31 13:30·20:30부터).
                def desc(c):
                    st = stacks[c]
                    began = f", 멈춤 {str(st['stoppedSince'])[5:16]}부터" if st.get("stoppedSince") and st.get("stoppedSince") != st.get("lastDt") else ""
                    return (f"{c}번(평소 {judged[c][1]:.1f}→최근 {st['obs'][-1][1] if st.get('obs') else '?'}, 측정 {st.get('lastDt')}{began}"
                            f"{status_note(st)}{stop_history(st, now)})")
                # 사업장 가동 중단(A)은 측정기 쪽 상태 글자('기기점검'·'보수중' 등)인 배출구를 세지 않는다 — 12-12 운영: 세아창원특수강
                # '4개 중 2개' A가 193번('가동중지')과 5번('기기점검', 값 0.12)으로 났다. 측정기 점검 중인 배출구의 낮은 값은 설비 멈춤 근거가 아니다.
                inst = [c for c in stopped if (stacks[c].get("status") or [None])[0] in INSTRUMENT_STATUS]
                real = [c for c in stopped if c not in inst]
                # 배출구 멈춤 신호도 같다 — 12-24 00:20 운영: 동국제강(인천) 9번 '기기점검'(값 0.29)이 멈춤 신호 C로 났고 '5개 중 멈춤 3개'에 셌다
                newly = [c for c in newly if c not in inst]
                if len(real) >= 2 and len(real) / len(meaningful) >= 0.5:
                    emit(f"stk:down:{sid}:{day}", "사업장 가동 중단 신호", "A", comp["company"], name,
                         f"{name}: 평소 움직이던 배출구 {len(meaningful)}개 중 {len(stopped)}개가 {STOP_RUNS}번 연속 평소의 10% 아래 — "
                         + ", ".join(desc(c) for c in stopped[:6]) + " · 설비 정지·정비·측정기 점검일 수 있음(회사 확인)"
                         + (f" — 측정기 쪽 상태 {len(inst)}개({', '.join(c + '번' for c in inst[:6])})는 멈춤 수에 넣지 않고도 절반 이상" if inst else ""))
                # 배출구 100개 넘는 제철소에서 2개 멈춤은 일상 정비일 수 있다(10-31 포스코 광양 137개 중 2개 B) — 사업장 크기에 맞춘다
                elif newly and (len(newly) >= max(2, math.ceil(len(meaningful) * STOP_B_SHARE)) or any(c in top for c in newly)
                      or (len(newly) >= 2 and sum(judged[c][1] or 0 for c in newly) >= STOP_B_LOAD * (sum(v or 0 for v in meaningful.values()) or 1))):
                    told = announced_halts(fresh + events, sid, now)
                    early = told and all(c in told for c in newly)
                    emit(f"stk:stop:{sid}:{day}", "배출구 멈춤 신호", "C" if early else "B", comp["company"], name,
                         f"{name}: 배출구 {len(newly)}개가 {STOP_RUNS}번 연속 평소의 10% 아래(사업장 전체 평소 움직이던 {len(meaningful)}개 중 멈춤 {len(real)}개) — "
                         + ", ".join(desc(c) for c in newly[:6]) + " · 정비·점검일 수 있음(회사 확인)"
                         + (f" — 같은 배출구를 {min(told[c] for c in newly)[5:16].replace('T', ' ')} '가동중지 전환'(B)으로 먼저 알려 C" if early else ""))
            # 재가동은 실제로 평소 수준 값이 돌아온 배출구로만 센다(값 없이 판단 안 함이 된 것은 재가동이 아니다 — 11-17~11-21 OCI 군산
            # '멈췄던 배출구 2개 중 2개 측정값이 평소 수준으로 돌아옴'이 매일 오전 났지만 멈춤 시작은 11-12·11-15 그대로였다).
            back = [c for c in was if c in judged and judged[c][0] == "running"]
            if was and len(was) >= 2 and len(back) >= len(was) / 2 and s.get("downFlag"):
                emit(f"stk:up:{sid}:{day}", "사업장 재가동 신호", "B", comp["company"], name,
                     f"{name}: 멈췄던 배출구 {len(was)}개 중 {len(back)}개 {restart_head(back, stacks, judged)}"
                     + restart_detail(back, stacks, judged, present))
            # 판단 안 함이 된 배출구도 멈춤이 이어지는 동안(멈춤 시작이 남아 있는 동안)은 멈춘 배출구로 둔다(재가동 판정의 바탕)
            held = [c for c in was if c not in stopped and c in judged and judged[c][0] == "unknown" and stacks[c].get("stoppedSince")]
            if held:
                s["stopped"], s["meaningful"] = stopped + held, len(meaningful) + len(held)
                share = len(s["stopped"]) / s["meaningful"]
            s["downFlag"] = bool(len(s["stopped"]) >= 2 and share >= 0.5)

    # 원천 자료 끊김(11-29 운영): 11-27 21:20 실행부터 검색 30/30이 정상 응답인데 0줄 — 사업장 64곳이 한꺼번에 '목록에서 빠짐'(C 71건)이
    # 되고, 평일 일하는 시간·사흘이 지나면 B('빠짐'·'오래 빠짐')로 쏟아질 참이었다. 예전에 본 사업장이 있는데 이번에 하나도 안 보이거나
    # 직전에 본 사업장의 4분의 1도 안 보이면 공장이 아니라 원천이 끊긴 것 — 빠짐을 세지 않고, 끊긴 뒤 생긴 빠짐 이벤트에 그 사실을 적는다
    # 비율은 연속 가동 사업장끼리만 본다 — 평일 교대 공장은 밤·주말에 값이 없어 목록에서 빠지는 게 평소다
    last_good = max((str(x.get("lastSeen") or "") for x in sites.values() if sid_seen_before(x)), default="")
    prev_seen = sum(1 for x in sites.values() if last_good and str(x.get("lastSeen") or "") == last_good)
    prev_cont = sum(1 for x in sites.values() if last_good and str(x.get("lastSeen") or "") == last_good and x.get("company") not in weekday_companies)
    seen_cont = sum(1 for sid in seen_sites if (sites.get(sid) or {}).get("company") not in weekday_companies)
    outage = bool(ok_terms and prev_seen and not first and (not seen_sites or (prev_cont >= 4 and seen_cont * 4 < prev_cont)))
    if outage:
        for e in fresh + events:
            if str(e.get("id", "")).startswith(("stk:sitegone:", "stk:longsitegone:")) and str(e.get("detectedAt") or "") > last_good \
                    and OUTAGE_MARK not in (e.get("text") or ""):
                e["text"] = (e.get("text") or "") + f" — {OUTAGE_MARK}(마지막 정상 실행 {last_good[:16]}) — 사업장 빠짐 아님"
                e["tier"] = "C"
        for x in sites.values():
            if str(x.get("lastSeen") or "") >= last_good:
                x["missingRuns"] = 0
                x.pop("workMissing", None)
    # 목록에서 사라진 사업장(그 회사 검색을 다 읽었을 때만): 배출구 누락 횟수로 센다
    for sid, s in sites.items():
        if outage:
            break
        if sid not in seen_sites and s["company"] in scanned:
            if s["company"] in weekday_companies and not working(now):
                continue  # 평일 교대 공장은 쉬는 시간에 목록에서 빠져도 세지 않는다(값이 없으면 목록에 안 나온다)
            s["missingRuns"] = s.get("missingRuns", 0) + 1
            if working(now):
                s["workMissing"] = s.get("workMissing", 0) + 1
            wm = s.get("workMissing", 0)
            if s.get("runs", 0) < MATURE_RUNS:  # 예전 규칙으로 B가 된 이른 사업장의 '빠짐'도 C로(10-30 엘에스엠앤엠)
                settle(f"stk:sitegone:{sid}", f" — 이 사업장을 {s.get('runs', 0) or '몇'}번만 봐서 일시적 누락일 수 있음", marker="일시적 누락일 수 있음")
            mature = s.get("runs", 0) >= MATURE_RUNS
            # B는 평일 일하는 시간에 2번 연속 빠졌을 때만. 주말·공휴일·밤에 빠진 것은 C로 먼저 알리고, 평일에도 빠져 있으면 그때 B.
            if s["missingRuns"] == MISSING_RUNS and not first:
                emit(f"stk:sitegone:{sid}:{day}", "사업장 목록에서 빠짐(굴뚝 측정)", "B" if mature and wm >= MISSING_RUNS else "C", s["company"], s["name"],
                     f"{site_josa(s['name'])} 굴뚝 자동측정 목록에서 {MISSING_RUNS}번 연속 빠짐 — "
                     + (("폐쇄·이름 변경·측정 대상 제외 확인" + ("" if wm >= MISSING_RUNS else REST_NOTE)) if mature
                        else f"이 사업장을 {s.get('runs', 0)}번만 봐서 일시적 누락일 수 있음"))
            elif mature and wm == MISSING_RUNS and s["missingRuns"] > MISSING_RUNS and not first:
                emit(f"stk:sitegone:{sid}:work:{day}", "사업장 목록에서 빠짐(굴뚝 측정)", "B", s["company"], s["name"],
                     f"{site_josa(s['name'])} 쉬는 시간부터 {s['missingRuns']}번 연속 굴뚝 자동측정 목록에서 빠졌고 평일 일하는 시간에도 {MISSING_RUNS}번 연속 없음 — "
                     "폐쇄·이름 변경·측정 대상 제외 확인")
            seen_t = dt.datetime.fromisoformat(s["lastSeen"]) if s.get("lastSeen") else None
            if mature and not first and seen_t is not None and s["missingRuns"] >= MISSING_RUNS and s.get("longGoneFor") != s.get("lastSeen"):
                weekday = s["company"] in weekday_companies
                gone_h = working_hours_between(seen_t, now, working) if weekday else (now - seen_t).total_seconds() / 3600
                if gone_h >= LONG_GONE_HOURS:
                    s["longGoneFor"] = s.get("lastSeen")
                    emit(f"stk:longsitegone:{sid}:{str(s.get('lastSeen'))[:10]}", "사업장 오래 빠짐(굴뚝 측정)", "B", s["company"], s["name"],
                         f"{site_josa(s['name'])} 사흘 넘게 굴뚝 자동측정 목록에 없음 — 마지막으로 보인 실행 {str(s.get('lastSeen'))[:16]}, "
                         f"그 뒤 {'일하는 시간 ' if weekday else ''}{gone_h:.0f}시간·{s['missingRuns']}번 연속(배출구 {len(s.get('stacks') or {})}개). "
                         "폐쇄·이름 변경(새 이름 사업장으로 다시 나타났는지)·측정 대상 제외인지 회사·환경공단 확인")
        elif sid in seen_sites:
            # 지금 목록에 있으면 그 사업장의 '빠짐' 이벤트는 모두 풀린 것 — 예전 실행에서 이미 돌아와 표시가 빠진 것도 여기서 붙인다
            settle(f"stk:sitegone:{sid}", f" — 이후 다시 나타남(확인 {stamp[:16]}, 일시적 누락)")
            if s.get("longGoneFor"):
                settle(f"stk:longsitegone:{sid}", f" — 이후 다시 나타남(확인 {stamp[:16]})")
                s.pop("longGoneFor", None)
            s["missingRuns"] = 0
            s.pop("workMissing", None)

    annotate_late_starts(events, sites, now)
    allev = fold_gone_bursts(fresh + events)
    collapse_long_gone(allev)
    retier_repeat_downs(allev)
    retier_short_downs(allev)
    note_later_resumes(allev, sites)
    retier_new_part_back(allev)
    note_exceed_progress(allev, sites)
    fix_long_restart_notes(allev)
    fix_stored_josa(allev)
    cap_tiers(allev)
    total_terms = sum(len(c["terms"]) for c in cfg["companies"])
    if stopped:
        errors = [f"이 실행에서 원천에 연결 안 됨 — 처음 검색 {UNREACHABLE_STOP}개 모두 연결 실패, 남은 {total_terms - UNREACHABLE_STOP}개는 묻지 않고 멈춤"] + \
                 [x for x in errors if UNREACHABLE_NOTE not in x]
    if outage:
        errors.insert(0, f"원천 자료 끊김 의심 — 검색 {ok_terms}/{total_terms} 정상 응답인데 사업장 {len(seen_sites)}곳(직전 {prev_seen}곳) — 빠짐 판단 안 함"
                         f" · {probe_total(key, get=get)}")
    # 끊김은 '일부 실패'로 저장한다 — 전체 실패(failed)는 main이 저장하지 않아(#1197 첫 실행) 끊긴 뒤 쌓인 빠짐 표시·누락 횟수 되돌림이 안 남는다
    status = "failed" if ok_terms == 0 else ("partial" if errors else "complete")
    checks = [{"source": "굴뚝 자동측정(CleanSYS)", "status": "failed" if outage else "ok" if not errors else ("failed" if not ok_terms else "partial"),
               "returned": len(seen_sites), "terms": f"{ok_terms}/{total_terms}", **({"error": "; ".join(errors[:5])} if errors else {}),
               **({"retried": retried, "recovered": recovered} if retried else {})}]
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": checks,
            "baselineSince": prev.get("baselineSince") or stamp,
            "sites": sorted(sites.values(), key=lambda s: (s["company"], s["name"])), "events": allev[:300],
            "rules": ["굴뚝 자동측정(TMS) 실시간 값을 이 감시가 3시간마다 쌓은 이력이다. 배출구 이름·설비 종류는 자료에 없다(번호만).",
                      "등급 상한(11-08 기자 판정 — 굴뚝 항목 16건 모두 킬): 실시간 신호만으로는 A를 주지 않는다. 배출구 하나하나의 기준 초과·멈춤·'가동중지' 전환·목록 빠짐은 C로 이 화면에만 남긴다. 레이더 B로 남는 것은 사업장 가동 중단 신호·새 배출구·새 사업장·사업장 오래 빠짐·약 하루(실행 8번) 넘게 기준의 1.5배 넘게 이어진 '장기 초과'뿐이다. 아래 규칙의 A·B는 이 상한 전 등급이다.",
                      "측정값이 평소의 10% 아래로 떨어진 것은 설비 정지·정비·측정기 점검·연료 전환일 수 있다. 가동 중단은 회사 확인 전 미확인.",
                      "평소 값이 1 미만인 배출구(원래 거의 0)는 멈춤 판단을 하지 않는다. 관측이 6번 모이기 전에는 판단하지 않는다.",
                      "멈췄다 다시 움직인 배출구는 시작·끝을 남겨(11-03부터, 최근 8번·90일) 다음 멈춤 알림에 최근 30일 앞선 멈춤을 함께 적는다 — 되풀이되는 짧은 멈춤은 일상 정비·간헐 가동일 수 있다. 기록 시작 전 멈춤은 모른다.",
                      "사업장 가동 중단 신호(B)를 알린 뒤 하루 안에 같은 사업장 재가동 신호(멈췄던 배출구 절반 넘게 평소 수준)가 나고, 측정기 쪽 상태가 아닌 멈춘 배출구가 모두 사흘 안쪽 멈춤이었으면 C로 바로잡는다(짧은 멈춤). 사흘 넘게 멈췄던 배출구가 있으면 B 그대로.",
                      "배출구 멈춤 B는 새로 멈춘 배출구가 사업장 평소 움직이던 배출구의 5%(최소 2개) 이상, 큰 배출구(평소 값 상위 3), 또는 평소 값 합의 10% 이상일 때. 큰 제철소의 배출구 한두 개는 일상 정비일 수 있어 화면 목록에만 보인다.",
                      "측정값 칸에 숫자 대신 상태 글자가 오면 그대로 남긴다: '측정자료확인중(가동중지)'는 사업장이 보낸 시설 멈춤 신고(값 0으로 셈), '보수중'·'기기점검'·'미수신'·'측정자료확인중'은 측정기 쪽 상태(판단 안 함).",
                      "숫자로 돌던 배출구가 '가동중지'(사업장이 보낸 시설 멈춤 신고)로 바뀐 순간을 알린다(연속 가동 사업장만): 멈춤 B와 같은 사업장 크기 기준(5%·최소 2개, 큰 배출구, 평소 값 합 10%)이면 B, 아니면 3개 이상일 때 C. 거꾸로 다시 숫자를 보내면 '해제'(같은 기준). 먼저 B로 알린 배출구의 멈춤 신호(3번 연속)는 C. 11-03 확인: '가동중지'는 2시간 뒤에도 17개 중 16개 그대로였다.",
                      "한 사업장 배출구가 같은 실행에 3개 이상 한꺼번에 목록에서 빠지면 측정 자료 지연일 수 있어 C 한 줄로 접는다(멈춘 배출구는 목록에 '가동중지'로 남는다). 다시 나타난 번호 수를 그 줄에 센다.",
                      "배출구·사업장이 사흘(평일 교대 공장은 일하는 시간 72시간) 넘게 목록에 없으면 '오래 빠짐' B 한 번 — 멈춘 배출구는 '가동중지'로 남으므로 측정 대상에서 빠진 것(폐쇄·철거·측정 대상 변경)일 수 있다. 같은 사업장 같은 실행 3개 이상이면 한 줄만 B. 다시 나타나면 C.",
                      f"다만 사흘(평일 교대 공장은 일하는 시간 {LONG_STOP_HOURS}시간) 넘게 멈춘 배출구는 사업장 크기와 상관없이 '배출구 오래 멈춤' B로 한 번 알린다. 멈춤이 이어지는 동안은 멈추기 전 평소 값으로 본다.",
                      "평일 교대 공장(완성차·타이어·전선·변압기·중공업)은 주말·공휴일·밤(0~7시) 관측을 멈춤 판단·평소 값에서 빼고, 그 시간의 목록 빠짐도 세지 않는다. 제철·제련·석유화학 같은 연속 가동 사업장은 주말 멈춤도 그대로 본다.",
                      f"새 배출구 번호·새 사업장은 쉬던 설비가 다시 측정돼도 생긴다. 그 사업장을 {NEW_A_DAYS}일 넘게 지켜본 뒤 처음 보인 것만 A, {NEW_B_DAYS}~{NEW_A_DAYS}일 B, 그 전은 C.",
                      "배출허용기준 초과는 같은 줄에 실린 그 배출구의 물질별 기준과 실시간 측정값을 비교한 것이다. 처음 넘으면 B, 다음 실행에도 넘으면 A(기준을 5% 안쪽으로 넘은 값은 한 단계 낮춰 C·B). 측정기 점검·교정 값일 수 있고 초과 판정·처분은 환경공단·지자체 확인.",
                      "직전까지 '가동중지'·멈춤이던 배출구가 다시 값을 보내며 처음 넘은 값은 가동 개시 직후 값일 수 있어 한 단계 낮춘다(B→C). 다음 실행에도 넘으면 지속 A 그대로.",
                      "조회 실패는 0이 아니라 미확인."],
            "confirmedScoops": 0}


# 실행 간격: '연달아 N번'(멈춤 3번·빠짐 2번)을 실행 수로 세므로, 실행이 몰리면(Cloudflare 예약 요청 뒤 늦게 온 GitHub 예약, 코드 push)
# 몇 분 만에 '2번 연속 빠짐'이 된다. 직전 실행이 이만큼 안이면 건너뛴다(수동 실행 force는 예외).
MIN_GAP_MINUTES = 100
# 코드 병합(push)으로 돈 실행은 정기 실행(3시간 칸)을 밀어내지 않는다 — 11-03 13:47 push 실행 때문에 15:20 정기 실행이 100분 문턱에
# 걸려 건너뛰어져 다음 실행이 18:20(6시간 반 간격)이 될 뻔했다. 직전 실행이 push면 정기 실행은 PUSH_GAP_MINUTES만 지나면 돈다.
PUSH_GAP_MINUTES = 45


def gap_for(previous, event):
    """이번 실행의 최소 간격(분): 직전이 push 실행이고 이번이 정기·수동 실행이면 PUSH_GAP_MINUTES, 아니면 MIN_GAP_MINUTES."""
    prev_trigger = (previous or {}).get("trigger") if isinstance(previous, dict) else None
    return PUSH_GAP_MINUTES if prev_trigger == "push" and event and event != "push" else MIN_GAP_MINUTES


def too_soon(previous, now, gap=MIN_GAP_MINUTES):
    """직전 실행이 gap분 안이면 그 경과 분(int), 아니면 None."""
    stamp = (previous or {}).get("generatedAt") if isinstance(previous, dict) else None
    if not stamp:
        return None
    try:
        last = dt.datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if last.tzinfo is None:
        last = last.replace(tzinfo=KST)
    minutes = (now - last).total_seconds() / 60
    return int(minutes) if 0 <= minutes < gap else None


def main():
    argparse.ArgumentParser(description="출입처 공장 굴뚝 측정(가동 신호) 감시(기자 전용 저장소로)").parse_args()
    import private_store
    now = dt.datetime.now(KST)
    key = (os.environ.get("DATA_GO_KR_KEY") or "").strip()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not key:
        print("::warning title=kr-stacks::공공데이터 키(DATA_GO_KR_KEY) 미설정 — 미확인")
        return
    previous = None
    if token:
        try:
            previous = private_store.get("kr-stacks", token)
        except private_store.StoreError as e:
            print(f"::warning title=kr-stacks-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    event = os.environ.get("GITHUB_EVENT_NAME", "").strip()
    need = gap_for(previous, event)
    gap = too_soon(previous, now, need)
    if gap is not None and not os.environ.get("STACKS_FORCE", "").strip():
        print(f"::notice title=kr-stacks::직전 실행 {gap}분 전 — 건너뜀(실행 간격 {need}분 이상 유지: '연달아 N번' 판단이 몇 분 만에 차지 않게)")
        return
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    doc = run(cfg, now=now, previous=previous, key=key)
    if event:
        doc["trigger"] = event
    new = [e for e in doc["events"] if e["detectedAt"] == doc["generatedAt"]]
    stacks = sum(len(s.get("stacks") or {}) for s in doc["sites"])
    stopped = sum(len(s.get("stopped") or []) for s in doc["sites"])
    print(f"::notice title=kr-stacks::상태 {doc['status']} · 사업장 {len(doc['sites'])} · 배출구 {stacks} · 지금 멈춤 판단 {stopped} · "
          f"이번 이벤트 {{'A': {sum(1 for e in new if e['tier'] == 'A')}, 'B': {sum(1 for e in new if e['tier'] == 'B')}}}")
    print(f"::notice title=kr-stacks-checks::{doc['checks'][0]}")
    if not token:
        print("::warning title=kr-stacks-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        sys.exit("굴뚝 측정 조회 전체 실패 — 이전 결과 유지(0 아님)")
    status = private_store.put("kr-stacks", doc, token)
    print(f"::notice title=kr-stacks-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
