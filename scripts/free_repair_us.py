"""자동차리콜센터 무상수리 공지 ↔ 미국 NHTSA 리콜 자동 대조(같은 차종·같은 연식·같은 부품 낱말).

근거: 11-04 아이뉴스24 「구형 팰리세이드 9만대 ABS 무상수리⋯美보다 11개월 늦어」 — 국내 무상수리 공지와 미국 리콜의
시점·조치 차이가 기사였다. 레이더는 국내 공지(kr_free_repair.py)와 미국 리콜(us_recall_watch.py, 최근 접수분)을 따로 보여 줘
둘을 잇는 일은 기자가 손으로 했다 — 미국 리콜이 몇 달 먼저인 경우가 많아 최근 접수분만으로는 이어지지 않는다.

NHTSA 공개 API(recallsByVehicle — nhtsa.gov 'Datasets and APIs'에 적힌 것, nhtsa_official_watch.py와 같은 길)로 공지 차종의
미국 판매 이름·생산기간 연식을 조회해, 부품 낱말이 맞는 리콜만 남긴다. 같은 결함이라는 확인이 아니다(원문 대조·회사 확인).
- 조회는 출입처 공지마다 한 번(차종 2개 × 연식 3개까지), 실행당 BUDGET번, 요청 사이 GAP초. 실패는 TRIES번까지 다음 실행이 다시.
- 미국 판매 이름을 모르는 차종(국내 전용·수입차)은 조회하지 않는다 — '미국 리콜 없음'이 아니라 '조회 안 함'.
- 리콜 접수일(ReportReceivedDate)은 '일/월/연' 꼴이다(저장소 digests/nhtsa_official_latest.json의 '27/01/2026').
결과는 기자 전용 저장소(kr-fuel의 freeRepair 구역 항목의 us 칸)로만. 공개 로그는 건수만.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
from urllib.parse import urlencode

API = "https://api.nhtsa.gov/recalls/recallsByVehicle"
UA = "Mozilla/5.0 seoul-reporting-radar (reporter research)"
BUDGET = 12          # 한 실행의 조회 수
GAP = 1.0            # 조회 사이 간격(초)
TRIES = 3            # 실패한 공지는 이 횟수까지 다음 실행이 다시
MAX_MODELS, MAX_YEARS, MAX_MATCHES = 2, 3, 3
LEAD_DAYS = 60       # 미국 리콜이 국내 공지보다 이만큼 앞서면 A(kr_free_repair.classify)
PARTS_VERSION = 8     # 부품 낱말 판: 바뀌면 지금 낱말이 저장된 낱말과 다른 공지만 다시 본다(2: 11-27 주행·주차 보조·스프링, 3: 12-01 무선충전·스타터, 제목 부품 우선, '브레이크 페달을 떼어도' 뺌, 4: 12-12 흡기·진공 펌프·공조, 5: 12-19 전원 분배·핸들 열선, 열선은 조향 아님, 6: 12-24 퍼지 밸브·연료탱크, 제목이 제어기뿐이면 원인 대목 부품도, 7: 12-24 체크 밸브, 8: 12-24 가변 배기, 원인 대목 '문제로'·'불량으로'도)
MODEL_VERSION = 2    # 차종 목록 판: 바뀌면 '조회 안 함'(no-model)으로 적은 공지를 다시 본다(2: 11-22 혼다·한국GM·폭스바겐·아우디)

# (국내 차명 규칙, 미국 제조사, 미국 차명, 하이브리드 차명, 전기차 차명). 국내 전용 차종(그랜저·캐스퍼·스타리아·레이·모닝·K8·K9·타스만 등)은 없다.
US_MODELS = [
    (r"아반떼|엘란트라", "HYUNDAI", "ELANTRA", "ELANTRA HYBRID", None),
    (r"쏘나타", "HYUNDAI", "SONATA", "SONATA HYBRID", None),
    (r"투싼", "HYUNDAI", "TUCSON", "TUCSON HYBRID", None),
    (r"싼타페", "HYUNDAI", "SANTA FE", "SANTA FE HYBRID", None),
    (r"팰리세이드", "HYUNDAI", "PALISADE", None, None),
    (r"코나", "HYUNDAI", "KONA", None, "KONA ELECTRIC"),
    (r"베뉴", "HYUNDAI", "VENUE", None, None),
    (r"아이오닉\s*5|IONIQ\s*5", "HYUNDAI", "IONIQ 5", None, None),
    (r"아이오닉\s*6|IONIQ\s*6", "HYUNDAI", "IONIQ 6", None, None),
    (r"아이오닉\s*9|IONIQ\s*9", "HYUNDAI", "IONIQ 9", None, None),
    (r"넥쏘", "HYUNDAI", "NEXO", None, None),
    (r"쏘렌토", "KIA", "SORENTO", "SORENTO HYBRID", None),
    (r"스포티지", "KIA", "SPORTAGE", "SPORTAGE HYBRID", None),
    (r"카니발", "KIA", "CARNIVAL", None, None),
    (r"셀토스", "KIA", "SELTOS", None, None),
    (r"니로", "KIA", "NIRO", None, "NIRO EV"),
    (r"쏘울", "KIA", "SOUL", None, None),
    (r"(?<![A-Z0-9])K5(?![0-9])", "KIA", "K5", None, None),
    (r"(?<![A-Z0-9])K4(?![0-9])", "KIA", "K4", None, None),
    (r"(?<![A-Z0-9])EV\s*6(?![0-9])", "KIA", "EV6", None, None),
    (r"(?<![A-Z0-9])EV\s*9(?![0-9])", "KIA", "EV9", None, None),
    (r"(?<![A-Z0-9])G70(?![0-9])", "GENESIS", "G70", None, None),
    (r"(?<![A-Z0-9])G80(?![0-9])", "GENESIS", "G80", None, "ELECTRIFIED G80"),
    (r"(?<![A-Z0-9])G90(?![0-9])", "GENESIS", "G90", None, None),
    (r"(?<![A-Z0-9])GV60(?![0-9])", "GENESIS", "GV60", None, None),
    (r"(?<![A-Z0-9])GV70(?![0-9])", "GENESIS", "GV70", None, "ELECTRIFIED GV70"),
    (r"(?<![A-Z0-9])GV80(?![0-9])", "GENESIS", "GV80", None, None),
    # 11-22: 미국에서 만들거나 미국에도 파는 수입·한국GM 차종 — 혼다(어코드·CR-V·파일럿·오딧세이는 미국 생산), 한국GM 수출 차종, 폭스바겐·아우디 일부.
    # BMW·벤츠는 국내 차명(520i·E 300)과 미국 차명(530I·E350)이 달라 뺐다.
    (r"어코드|ACCORD", "HONDA", "ACCORD", "ACCORD HYBRID", None),
    (r"(?<![A-Z])CR-?V(?![A-Z0-9])", "HONDA", "CR-V", "CR-V HYBRID", None),
    (r"(?<![A-Z])HR-?V(?![A-Z0-9])", "HONDA", "HR-V", None, None),
    (r"파일럿|PILOT", "HONDA", "PILOT", None, None),
    (r"오딧세이|오디세이|ODYSSEY", "HONDA", "ODYSSEY", None, None),
    (r"시빅|CIVIC", "HONDA", "CIVIC", "CIVIC HYBRID", None),
    (r"프롤로그|PROLOGUE", "HONDA", "PROLOGUE", None, None),
    (r"트랙스|TRAX", "CHEVROLET", "TRAX", None, None),
    (r"트레일블레이저|TRAILBLAZER", "CHEVROLET", "TRAILBLAZER", None, None),
    (r"이쿼녹스|EQUINOX", "CHEVROLET", "EQUINOX", None, "EQUINOX EV"),
    (r"타호|TAHOE", "CHEVROLET", "TAHOE", None, None),
    (r"콜로라도|COLORADO", "CHEVROLET", "COLORADO", None, None),
    (r"아틀라스|ATLAS", "VOLKSWAGEN", "ATLAS", None, None),
    (r"티구안|TIGUAN", "VOLKSWAGEN", "TIGUAN", None, None),
    (r"제타|JETTA", "VOLKSWAGEN", "JETTA", None, None),
    (r"(?<![A-Z])ID\.?\s*4(?![0-9])", "VOLKSWAGEN", "ID.4", None, None),
    (r"Q4\s*(?:\d{2}\s*)?(?:Sportback\s*)?e-?tron", "AUDI", "Q4 E-TRON", None, None),
]
# 12-19: 미국 차명이 연식에 따라 달랐던 차종 — (제조사, 지금 미국 차명) → (이 연식까지, 그때 미국 차명).
# 기아 K5 1.6T 무상수리(4916, 생산 2019-07~)를 'K5 2019'로 조회해 NHTSA가 모른다(HTTP 400)고만 적었다 — 미국은 2020년형까지 옵티마, K4는 2024년형까지 포르테
US_OLD_NAMES = {("KIA", "K5"): (2020, "OPTIMA"), ("KIA", "K4"): (2024, "FORTE")}


# 12-20: 국내 차대 코드로 미국 같은 세대의 첫 연식을 정한다 — (제조사, 국내 코드) → 미국 첫 연식.
# 기아 K5(DL3) 1.6T 무상수리(4916, 생산 2019-07~)를 생산 해대로 'K5 2019→OPTIMA'로 조회하고 OPTIMA 2019·2020 배출가스 캠페인(SC367)과
# 맞췄다. 미국 옵티마 2016~2020년형은 앞 세대(JF)이고 DL3는 미국에서 2021년형 K5부터다 — 그 앞 연식·옛 차명은 다른 세대라 보지 않는다.
US_GEN_FROM = {("KIA", "DL3"): 2021}


def gen_floor(item, make):
    """공지 차명·제목의 국내 차대 코드 → (코드, 미국 첫 연식) 또는 None."""
    text = f"{item.get('model') or ''} {item.get('title') or ''}"
    for (mk, code), year in US_GEN_FROM.items():
        if mk == make and re.search(rf"(?<![A-Z0-9]){code}(?![A-Z0-9])", text, re.I):
            return code, year
    return None


def years_for(item):
    """조회할 미국 연식 — 생산기간 연식에서 국내 차대 코드의 미국 첫 연식 앞은 뺀다(12-20 K5 DL3)."""
    got = _family(item)
    floor = gen_floor(item, got[0]) if got else None
    return model_years(produced_for(item), floor[1] if floor else None)


def us_name(make, model, year):
    """그 연식의 미국 차명(연식에 따라 달랐던 차종만 바뀜)."""
    old = US_OLD_NAMES.get((make, model))
    return old[1] if old and int(year) <= old[0] else model


def old_names(make, names):
    """지금 미국 차명들 → {그때 미국 차명: 그 이름을 쓴 마지막 연식}. 12-19: 통신·결함조사 대조도 옛 차명(OPTIMA·FORTE) 연식을 본다."""
    out = {}
    for n in names:
        old = US_OLD_NAMES.get((make, str(n).upper()))
        if old:
            out[old[1]] = max(old[0], out.get(old[1], 0))
    return out


def renamed(us):
    """저장된 '모르는 차명·연식'에 지금이면 다른 미국 차명으로 조회할 것이 있는가 — 한 번 다시 본다."""
    make = us.get("make")
    for u_ in us.get("unknown") or []:
        m = re.match(r"(.+) (\d{4})$", str(u_))
        if m and us_name(make, m.group(1), m.group(2)) != m.group(1):
            return True
    return False


HYBRID = re.compile(r"하이브리드|HEV(?!\w)|\bHybrid\b", re.I)
ELECTRIC = re.compile(r"일렉트릭|전기차|(?<![A-Z])EV(?![0-9A-Z])|Electric", re.I)

# (표시 낱말, 국내 공지 낱말, 미국 리콜 낱말, 강한 낱말인가). 약한 낱말(시트·도어)만 맞은 리콜은 남기지 않는다.
PARTS = [
    ("레이더", r"레이더", r"RADAR", True),
    ("웨더스트립", r"웨더\s*스트립", r"WEATHER\s*-?\s*STRIP", True),
    ("DPF", r"DPF|매연\s*저감", r"\bDPF\b|PARTICULATE", True),
    ("ECU", r"\bECU\b|엔진\s*제어", r"\bECU\b|\bECM\b|ENGINE CONTROL", True),
    ("BDC", r"\bBDC\b|바디\s*도메인", r"\bBDC\b|BODY DOMAIN", True),
    ("HPCU", r"HPCU|하이브리드\s*통합\s*제어", r"HPCU|HYBRID POWER CONTROL", True),
    ("ICCU", r"ICCU|통합\s*충전", r"ICCU|INTEGRATED CHARGING CONTROL", True),
    ("ABS", r"\bABS\b|잠김\s*방지", r"\bABS\b|ANTI-?\s*LOCK", True),
    ("에어백", r"에어백", r"AIR\s*BAG", True),
    ("래치", r"래치", r"LATCH", True),
    ("안전벨트", r"안전벨트|좌석안전띠|시트\s*벨트", r"SEAT\s*BELT", True),
    ("와이어링", r"와이어링|배선", r"WIRING|HARNESS", True),
    ("USB", r"USB", r"\bUSB\b", True),
    ("룸미러", r"룸미러|실내\s*미러", r"REAR\s*-?\s*VIEW MIRROR|INSIDE MIRROR|INTERIOR MIRROR", True),
    ("타이어 밸브", r"에어\s*밸브|타이어\s*밸브", r"VALVE STEM|TIRE VALVE", True),
    ("VCU", r"\bVCU\b|차량\s*제어", r"\bVCU\b|VEHICLE CONTROL UNIT", True),
    ("EGR", r"EGR", r"\bEGR\b", True),
    ("엔진오일", r"엔진\s*오일", r"OIL CONSUMPTION|ENGINE OIL", True),
    ("브레이크", r"브레이크|제동", r"BRAKE", True),
    ("연료펌프", r"연료\s*펌프", r"FUEL PUMP", True),
    # 12-24: 4916 K5 1.6T '엔진 제어장치(ECU)' 공지의 원인은 '퍼지라인 체크밸브'(연료탱크 미세변형) — 미국 리콜 요약은 purge·fuel tank로 적는다
    ("퍼지 밸브", r"퍼지|캐니스터|(?<![A-Z])PCSV(?![A-Z])", r"PURGE|CANISTER|(?<![A-Z])PCSV(?![A-Z])", True),
    ("연료탱크", r"연료\s*탱크", r"FUEL TANK", True),
    # 12-24 운영(#2550 조회 번호): 4916 K5가 조회한 7건 안에 25V794000(K5 2021~2024 연료 계통)이 있었는데 안 맞았다 — 미국 요약은
    # purge 없이 'A damaged check valve can allow air to enter the fuel tank'로 적는다(cars.com 리콜 요약). 체크밸브를 부품 낱말로 둔다
    ("체크 밸브", r"체크\s*밸브", r"CHECK\s*-?\s*VALVE", True),
    ("가변 배기", r"가변\s*배기", r"(?:VARIABLE|ACTIVE)\s*EXHAUST|EXHAUST\s*(?:VALVE|FLAP)", True),
    # 12-19: 4915 카니발 '전원 분배 제어장치(PDC)' — 제목 부품이 표에 없어 원인 문장의 '스티어링 휠 열선'이 '조향'으로 잡혔다(열선은 조향 장치가 아니다)
    ("전원 분배", r"전원\s*분배|(?<![A-Z])PDC(?![A-Z])", r"POWER DISTRIBUTION|(?<![A-Z])PDC(?![A-Z])", True),
    ("핸들 열선", r"(?:스티어링\s*휠|핸들)\s*열선|열선\s*(?:스티어링|핸들)", r"HEATED STEERING", True),
    ("조향", r"조향|(?<!열선 )(?<!열선)스티어링(?!\s*휠\s*열선)", r"(?<!HEATED )STEERING(?!\s*WHEEL\s*HEAT)", True),
    ("트렁크", r"트렁크|테일\s*게이트|리프트\s*게이트", r"TRUNK|TAILGATE|LIFTGATE", True),
    ("선루프", r"선루프|파노라마\s*루프", r"SUNROOF|PANORAMIC ROOF", True),
    ("와이퍼", r"와이퍼", r"WIPER", True),
    ("계기판", r"계기판|클러스터", r"INSTRUMENT (?:PANEL|CLUSTER)|\bCLUSTER\b", True),
    ("전조등", r"전조등|헤드\s*램프", r"HEADLAMP|HEADLIGHT", True),
    ("후방카메라", r"후방\s*카메라", r"REAR\s*-?\s*VIEW CAMERA|BACKUP CAMERA|REAR CAMERA", True),
    ("변속기", r"변속기", r"TRANSMISSION", True),
    ("터보", r"터보", r"TURBO", True),
    ("고전압 배터리", r"고전압\s*배터리", r"HIGH\s*-?\s*VOLTAGE BATTERY", True),
    ("12V 배터리", r"12\s*V(?![0-9])|12\s*볼트|보조\s*배터리", r"12\s*-?\s*V(?:OLT)?\b", True),
    ("스마트키", r"스마트\s*키|UWB|\bFOB\b", r"SMART KEY|KEY FOB|\bFOB\b|\bUWB\b|ULTRA\s*-?\s*WIDE", True),
    # 12-01: 4902 혼다 ODYSSEY·PILOT '스타터 모터' — 부품 낱말이 없어 원인 문장의 '브레이크 페달을 떼어도'로 브레이크 리콜(23V458000)과 맞았다
    ("스타터", r"스타터(?:\s*모터)?|시동\s*모터", r"\bSTARTER\b", True),
    # 12-01: 4895 '무선충전 유닛(WPC)' — 제목의 부품 이름이 낱말 표에 없어 원인 문장의 증상('12V 배터리 방전')으로만 맞췄다
    ("무선충전", r"무선\s*충전|(?<![A-Z])WPC(?![A-Z])", r"WIRELESS (?:PHONE |DEVICE )?CHARG|(?<![A-Z])WPC(?![A-Z])", True),
    ("연료 누유", r"연료\s*누|누유", r"FUEL LEAK", True),
    # 11-27: GV60 '운전자 주행 보조 제어기'·'운전자 주차 보조 제어기'(4891·4890), 니로 '리어 스프링'(4894)이 부품 낱말 없음으로 대조를 건너뛰었다
    # 주행 보조의 미국 낱말은 뒤 30자 안에 PARK·PRK가 오면 아님 — 'Advanced Driver Assistance System Parking (ADAS PRK)'는 주차 보조(11-27 GV60 통신 L10G)
    ("주행 보조", r"주행\s*보조|운전자\s*보조|(?<![A-Z])ADAS(?![A-Z])|스마트\s*크루즈|차로\s*유지", r"(?:DRIVER\s*-?\s*ASSIST|(?<![A-Z])ADAS(?![A-Z]))(?![^.]{0,30}(?:PARK|PRK))|FORWARD COLLISION|LANE KEEP|LANE DEPARTURE|SMART CRUISE|ADAPTIVE CRUISE|HIGHWAY DRIVING", True),
    ("주차 보조", r"주차\s*보조|주차\s*거리|초음파\s*센서", r"PARK(?:ING)?\s*(?:ASSIST|AID|DISTANCE)|PARKING SENSOR|ULTRASONIC", True),
    ("스프링", r"(?:리어|프런트|프론트|코일|현가)\s*스프링", r"SUSPENSION\S*?SPRING|COIL SPRINGS?|(?:REAR|FRONT)\s*(?:COIL\s*)?SPRINGS?", True),
    # 12-12: 4913 쏘렌토 '엔진 인테이크 호스'(EVP 부하)·4904 투싼 하이브리드 '공조 제어기(ATCU)'가 부품 낱말 없음으로 대조를 건너뛰었다
    ("흡기", r"인테이크|흡기", r"INTAKE", True),
    ("진공 펌프", r"진공\s*펌프|(?<![A-Z])EVP(?![A-Z])", r"VACUUM PUMP|(?<![A-Z])EVP(?![A-Z])", True),
    ("공조", r"공조|에어컨|(?<![A-Z])F?ATCU?(?![A-Z])", r"(?<![A-Z])HVAC(?![A-Z])|CLIMATE CONTROL|AIR\s*-?\s*CONDITION|(?<![A-Z])ATCU(?![A-Z])", True),
    ("시트", r"시트(?!\s*벨트)", r"\bSEATS?\b(?!\s*BELT)", False),
    ("도어", r"도어", r"\bDOORS?\b", False),
]
_PARTS = [(label, re.compile(ko, re.I), re.compile(en, re.I), strong) for label, ko, en, strong in PARTS]
PEDAL_ACTION = re.compile(r"브레이크\s*페달\s*(?:을|를)?\s*(?:떼|밟|놓)\w*")
_MODELS = [(re.compile(p, re.I), make, base, hyb, ev) for p, make, base, hyb, ev in US_MODELS]
SEGMENT = re.compile(r"\s-\s(.+?)(?:\s관련)?\s*무상(?:수리|점검)")
# 제목 부품이 소프트웨어를 고치는 제어기뿐이면 고장 난 부품은 원인 대목('…(으)로 인해/인한' 앞)에 있다(12-24 4916 K5 ECU ← 퍼지라인 체크밸브)
CONTROLLERS = {"ECU", "VCU", "BDC", "HPCU", "ICCU"}
# 12-24 kr_fuel: 4918 아반떼 N 'ECU' 공지의 원인 '가변배기 밸브 제어 조건 설정 문제로 배기소음 기준 초과'는 '(으)로 인해' 없이 '문제로'로 끝나 ECU로만 맞췄다
CAUSE = re.compile(r"^(.{2,80}?)\s*(?:(?:으로|로)\s*인(?:해|한|하여)|(?:문제|불량|오류|결함|미흡)(?:으로|로)\s)")


# 미국 제조사 → 공지의 출입처(kr_free_repair.BRANDS 이름). 다른 브랜드 공지에 든 낱말('아틀라스' 배터리 등)로 엉뚱한 차종을 조회하지 않게.
MAKER_OF = {"HYUNDAI": "현대차", "GENESIS": "현대차", "KIA": "기아", "HONDA": "혼다코리아", "CHEVROLET": "한국GM",
            "VOLKSWAGEN": "폭스바겐코리아", "AUDI": "아우디코리아"}


def _family(item):
    """(제조사, [미국 차명 ≤2], 국내 차명 규칙) 또는 None.
    12-12: 차명 칸·제목에 먼저 적힌 차종을 고른다 — 4902 「ODYSSEY 등 2차종」(차명 ODYSSEY, PILOT)이 표 순서대로 PILOT만 조회했다."""
    text = f"{item.get('model') or ''} {item.get('title') or ''}"
    company = item.get("company")
    best = None
    for rx, make, base, hyb, ev in _MODELS:
        if company and MAKER_OF.get(make) != company:
            continue
        m = rx.search(text)
        if not m or (best and best[0] <= m.start()):
            continue
        names = [base]
        if hyb and HYBRID.search(text):
            names.append(hyb)
        if ev and ELECTRIC.search(text):
            names = [ev] + names
        best = (m.start(), make, names[:MAX_MODELS], rx)
    return best[1:] if best else None


def us_models(item):
    """(제조사, [미국 차명 ≤2]) 또는 None. 차명 칸·제목에서 찾는다. 공지에 출입처가 적혀 있으면 그 브랜드 차종만."""
    got = _family(item)
    return got[:2] if got else None


PER_MODEL = re.compile(r"([^:<>~]{1,40}?)\s*:\s*(20\d{2}[.-]\d{1,2}[.-]\d{1,2}\s*~\s*20\d{2}[.-]\d{1,2}[.-]\d{1,2})")


def produced_for(item):
    """조회할 차종의 생산기간 — 공지 내용의 '<대상차량별 생산일자> 차명: 시작~끝'에 그 차종 줄이 있으면 그것, 없으면 공지 전체 생산기간.
    12-12: 4902는 전체 2017-06~2026-02(ODYSSEY) 안에 PILOT 2018-09~2022-08이 들어 있었다."""
    got = _family(item)
    reason = str(item.get("reason") or "")
    at = reason.find("대상차량별")
    if got and at >= 0:
        for label, span in PER_MODEL.findall(reason[at:]):
            if got[2].search(label):
                return span
    return item.get("produced")


def model_years(produced, floor=None):
    """생산기간 'YYYY-MM-DD ~ YYYY-MM-DD' → 미국 연식 후보(≤3). 하반기 생산은 다음 연식일 수 있어 끝 해 +1까지.
    12-13: 달을 보지 않고 처음·가운데·끝을 골라 카니발(2023-11~2026-05)을 2023·2025·2027년형으로 조회했다 — 실제 연식 2024·2026을 건너뜀.
    10월 이후에 시작한 생산은 그해 연식을 빼고, 끝 해 +1은 자리가 남을 때만 붙인다. 생산 해가 3개를 넘으면 그 안에서 처음·가운데·끝."""
    ym = [(int(y), int(m)) for y, m in re.findall(r"(20\d{2})[-.](\d{1,2})", str(produced or ""))]
    if not ym:
        return []
    (ly, lm), (hy, _hm) = min(ym), max(ym)
    lo = ly + 1 if lm >= 10 else ly
    if floor:
        lo = max(lo, int(floor))      # 12-20: 국내 차대 코드의 미국 첫 연식 앞은 다른 세대(K5 DL3 → 2021년형부터)
    core = list(range(lo, max(lo, hy) + 1))
    if len(core) > MAX_YEARS:
        return sorted({core[0], core[len(core) // 2], core[-1]})
    cand = core + ([hy + 1] if hy + 1 > core[-1] else [])
    return cand if len(cand) <= MAX_YEARS else core


def domestic_parts(item):
    """국내 공지의 부품 낱말 — 제목의 부품 이름(' - … 관련 무상수리')에서 잡히면 그것만, 아니면 원인 문장(조치 칸은 안 본다).
    12-01: 제목이 부품을 밝히면(무선충전 유닛) 원인 문장의 증상 낱말(12V 배터리 방전)로 다른 부품 리콜과 맞추지 않는다."""
    seg = SEGMENT.search(str(item.get("title") or ""))
    if seg:
        head = [(label, en, strong) for label, ko, en, strong in _PARTS if ko.search(seg.group(1))]
        if any(strong for _, _, strong in head):
            cause = CAUSE.search(str(item.get("reason") or "").strip())
            if cause and all(label in CONTROLLERS for label, _, _ in head):
                labels = {label for label, _, _ in head}
                head += [(label, en, strong) for label, ko, en, strong in _PARTS
                         if strong and label not in labels and label not in CONTROLLERS and ko.search(cause.group(1))]
            return head
    text = f"{seg.group(1) if seg else ''} {item.get('reason') or ''}"
    text = PEDAL_ACTION.sub(" ", text)    # '브레이크 페달을 떼어도 재시동이 안 됨'은 운전 동작이지 제동 부품이 아니다(12-01 4902)
    return [(label, en, strong) for label, ko, en, strong in _PARTS if ko.search(text)]


def recall_date(raw):
    """'27/01/2026' → '2026-01-27'. ISO('2026-01-27…')도 받는다. 못 읽으면 None."""
    s = str(raw or "").strip()
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})$", s)
    if m:
        d, mo, y = map(int, m.groups())
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError:
            return None
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    return m.group(0) if m else None


def recall_url(campaign):
    c = str(campaign or "")
    return f"https://www.nhtsa.gov/recalls?nhtsaId={c[:-3] if c.endswith('000') and len(c) > 6 else c}"


def match_rows(rows, parts, domestic_date=None):
    """조회 결과 줄들 → 부품 낱말이 맞은 리콜(캠페인별로 연식·차명을 합침), 접수일 이른 순."""
    by = {}
    for r in rows:
        camp = str(r.get("NHTSACampaignNumber") or "").strip()
        if not camp:
            continue
        hay = f"{r.get('Component') or ''} {r.get('Summary') or ''}"
        hit = [label for label, en, strong in parts if en.search(hay)]
        if not any(strong for label, en, strong in parts if label in hit):
            continue
        rec = by.setdefault(camp, {"campaign": camp, "received": recall_date(r.get("ReportReceivedDate")), "models": [], "years": [],
                                   "component": str(r.get("Component") or "")[:100], "summary": str(r.get("Summary") or "")[:240],
                                   "parts": hit, "url": recall_url(camp)})
        for k, v in (("models", str(r.get("Model") or r.get("_model") or "").upper()), ("years", str(r.get("ModelYear") or r.get("_year") or ""))):
            if v and v not in rec[k]:
                rec[k].append(v)
    out = sorted(by.values(), key=lambda x: (x["received"] or "9999", x["campaign"]))
    if domestic_date:
        for x in out:
            try:
                x["leadDays"] = (dt.date.fromisoformat(domestic_date[:10]) - dt.date.fromisoformat(x["received"])).days if x["received"] else None
            except ValueError:
                x["leadDays"] = None
    for x in out:
        x["years"] = sorted(x["years"])
    return out[:MAX_MATCHES]


CAMPAIGN_IDS = 15   # 조회한 캠페인 번호를 남기는 최대 개수


class Unknown(Exception):
    """NHTSA가 모르는 차명·연식(HTTP 400) — 11-22 첫 운영: SANTA FE·SONATA 2027년형이 400(아직 등록 전 연식). 조회 실패가 아니다."""


def _fetch(get, make, model, year):
    url = f"{API}?{urlencode({'make': make, 'model': model, 'modelYear': year})}"
    r = get(url, headers={"User-Agent": UA, "Accept": "application/json"}, timeout=20)
    if getattr(r, "status_code", 200) == 400:
        raise Unknown("HTTP 400")
    if getattr(r, "status_code", 200) != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    data = r.json() if hasattr(r, "json") else json.loads(r.text)
    rows = data.get("results") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise RuntimeError("results 없음")
    return [{**x, "_model": model, "_year": year} for x in rows if isinstance(x, dict)]


def repicked(x):
    """저장된 조회 차종·연식이 지금 고를 차종·연식과 다른가."""
    got = us_models(x)
    return bool(got) and (got[1] != x["us"].get("models") or years_for(x) != x["us"].get("years"))


def link(items, get, now, *, sleep=time.sleep, budget=BUDGET):
    """출입처·상세 읽은 공지에 us 칸을 채운다(새 글부터, 한 번). 돌려줌: 점검 {calls, checked, linked, failed, waiting}."""
    stamp = now.isoformat(timespec="seconds")
    recent = (now - dt.timedelta(days=90)).date().isoformat()
    for x in items:   # 11-22 첫 운영 저장분: HTTP 400(모르는 연식)을 실패로 적었다 — 한 번 고쳐 둔다
        us = x.get("us") or {}
        bits = [b.strip() for b in str(us.get("error") or "").split(";") if b.strip()]
        if us.get("status") in ("partial", "failed") and bits and all(b.endswith("HTTP 400") for b in bits):
            us.update(status="ok", unknown=[b[:-len(" HTTP 400")] for b in bits])
            us.pop("error", None)
            us.pop("tries", None)
    todo = [x for x in items if x.get("company") and x.get("detail") == "ok"
            and (not x.get("us") or (x["us"].get("status") == "failed" and (x["us"].get("tries") or 0) < TRIES)
                 or (x["us"].get("status") == "no-model" and x["us"].get("v") != MODEL_VERSION)
                 or (x["us"].get("status") in ("ok", "partial") and "parts" in x["us"] and x["us"].get("pv") != PARTS_VERSION
                     and sorted(label for label, _, _ in domestic_parts(x)) != sorted(x["us"].get("parts") or []))
                 # 12-01: 게시판 브랜드 오기를 고친 공지(kr_free_repair.fix_brand — 4902 '[기아] ODYSSEY'→혼다)는 고친 브랜드 차종으로 한 번 다시 본다
                 or (x.get("brandConflict") and x["us"].get("company") != x.get("company"))
                 # 12-12: 고를 차종·연식 규칙이 바뀐 공지(먼저 적힌 차종·차종별 생산일자)는 한 번 다시 본다
                 or (x["us"].get("status") in ("ok", "partial") and x["us"].get("models") and repicked(x))
                 # 12-19: 지난 연식의 다른 미국 차명(K5→OPTIMA)으로 조회할 '모르는 연식'이 남은 공지는 한 번 다시 본다
                 or (x["us"].get("status") in ("ok", "partial") and renamed(x["us"]))
                 # 12-24: 맞는 리콜이 없던 최근 90일 공지는 조회한 캠페인 번호(ids)를 남기려 한 번 다시 본다
                 or (x["us"].get("status") in ("ok", "partial") and x["us"].get("parts") and not x["us"].get("matches")
                     and "ids" not in x["us"] and str(x.get("date") or "") >= recent))]
    todo.sort(key=lambda x: (x.get("date") or "", int(x.get("no") or 0)), reverse=True)
    calls = checked = linked = failed = waiting = 0
    for x in todo:
        found = us_models(x)
        if not found:
            x["us"] = {"at": stamp, "status": "no-model", "v": MODEL_VERSION, "company": x.get("company")}
            continue
        years = years_for(x)
        if not years:
            x["us"] = {"at": stamp, "status": "no-years", "models": found[1], "company": x.get("company")}
            continue
        make, names = found
        pairs = list(dict.fromkeys((us_name(make, m, y), y) for m in names for y in years))
        asked = sorted({f"{m} {y}→{us_name(make, m, y)}" for m in names for y in years if us_name(make, m, y) != m})
        if calls + len(pairs) > budget:
            waiting += 1
            continue
        rows, errors, unknown = [], [], []
        for m, y in pairs:
            if calls:
                sleep(GAP)
            calls += 1
            try:
                rows += _fetch(get, make, m, y)
            except Unknown:
                unknown.append(f"{m} {y}")
            except Exception as e:  # noqa: BLE001
                errors.append(f"{m} {y} {str(e)[:40] or type(e).__name__}")
        parts = domestic_parts(x)
        status = "failed" if len(errors) == len(pairs) else "partial" if errors else "ok"
        prev_tries = (x.get("us") or {}).get("tries") or 0
        gen = gen_floor(x, make)
        x["us"] = {"at": stamp, "status": status, "company": x.get("company"), "make": make, "models": names, "years": years,
                   **({"gen": f"{gen[0]} {gen[1]}"} if gen else {}),
                   "parts": [label for label, _, _ in parts], "pv": PARTS_VERSION, "campaigns": len({r.get("NHTSACampaignNumber") for r in rows if r.get("NHTSACampaignNumber")}),
                   # 12-24: K5 4916이 '조회한 리콜 7건 · 맞는 리콜 없음'이었는데 보도된 미국 퍼지 밸브 리콜이 7건 안에 있었는지 알 수 없었다 —
                   # 조회한 캠페인 번호를 남겨 '안 걸렸다'와 '조회 결과에 없었다'를 가린다
                   "ids": sorted({str(r.get("NHTSACampaignNumber")).strip() for r in rows if str(r.get("NHTSACampaignNumber") or "").strip()})[:CAMPAIGN_IDS],
                   "matches": match_rows(rows, parts, x.get("date")) if parts else [],
                   **({"unknown": unknown} if unknown else {}), **({"asked": asked} if asked else {}),
                   **({"error": "; ".join(errors)[:160], "tries": prev_tries + 1} if errors else {})}
        checked += 1
        failed += status == "failed"
        linked += bool(x["us"]["matches"])
    return {"calls": calls, "checked": checked, "linked": linked, "failed": failed, "waiting": waiting}


def link_tsbs(items, tsbs):
    """미국 제조사 통신(us-recalls 저장소의 tsbs.items — 서비스 캠페인·보증 연장·서비스 공지, 최근 120일)과 같은 차종·연식·부품 낱말.
    조회 없이 저장소끼리 맞춘다. 실행마다 다시 보고, 한 번 맞은 통신은 보관 기간이 지나도 남긴다.
    11-27: 아직 창(이번 tsbs)에 있는 통신은 지금 규칙으로 다시 맞춰 — 낱말을 고쳐 안 맞게 된 것은 뺀다(창에서 빠진 통신은 그대로). 돌려줌: 맞은 공지 수."""
    hit = 0
    for x in items:
        if not (x.get("company") and x.get("detail") == "ok"):
            continue
        found = us_models(x)
        parts = domestic_parts(x) if found else []
        if not found or not parts:
            continue
        names = set(found[1])
        years = {str(y) for y in years_for(x)}
        keep = {m["key"]: m for m in x.get("usTsb") or [] if isinstance(m, dict) and m.get("key")}
        # 12-13: 리콜 조회는 호출 수 때문에 연식을 처음·가운데·끝만 고르지만, 통신은 저장소 안 대조라 그 사이 연식도 다 본다
        # (예: 팰리세이드 2019~2022 생산은 2019·2021·2023만으로 걸러 2020·2022년형만 적힌 통신을 놓칠 수 있었다)
        years = {str(y) for y in range(min(map(int, years)), max(map(int, years)) + 1)} if years else years
        gen = gen_floor(x, found[0])
        # 12-20: 국내 차대 코드의 미국 첫 연식 앞에서 끝난 옛 차명(K5 DL3 → OPTIMA 2020년형까지)은 다른 세대라 안 본다
        olds = {o: last for o, last in old_names(found[0], names).items() if not gen or last >= gen[1]}
        # 12-19: K5 1.6T(생산 2019-07~)는 미국에선 2020년형까지 OPTIMA — 통신에 'OPTIMA 2020'으로 적힌 것도 맞춘다(그 이름을 쓴 연식까지만)
        def row_ok(m):
            model, ys = str(m.get("model") or "").upper(), {str(y) for y in m.get("years") or []}
            if model in names:
                return not years or bool(years & ys)
            if model in olds:
                return bool({y for y in (years or ys) if int(y) <= olds[model]} & ys)
            return False
        for t in tsbs or []:
            keep.pop(t.get("campaign") or t.get("doc") or t.get("id"), None)    # 창에 있는 통신은 아래에서 다시 맞춘다
            rows = [m for m in t.get("models") or [] if row_ok(m)]
            if not rows:
                continue
            hay = f"{' '.join(t.get('components') or [])} {t.get('summary') or ''}"
            got = [label for label, en, strong in parts if en.search(hay)]
            if not any(strong for label, en, strong in parts if label in got):
                continue
            key = t.get("campaign") or t.get("doc") or t.get("id")
            when = t.get("mfrDate") or t.get("added") or ""
            lead = None
            try:
                lead = (dt.date.fromisoformat(str(x.get("date"))[:10]) - dt.date.fromisoformat(str(when)[:10])).days
            except ValueError:
                pass
            keep[key] = {"key": key, "campaign": t.get("campaign") or "", "doc": t.get("doc") or "", "kind": t.get("kindName") or t.get("type") or "",
                         "date": str(when)[:10], "models": [m["model"] for m in rows], "years": sorted({y for m in rows for y in (m.get("years") or [])})[-4:],
                         "parts": got, "summary": str(t.get("summary") or "")[:240], "url": t.get("url") or "", "leadDays": lead}
        if keep:
            x["usTsb"] = sorted(keep.values(), key=lambda m: (m.get("date") or "9999", m["key"]))[:MAX_MATCHES]
            hit += 1
        else:
            x.pop("usTsb", None)
    return hit



# 12-12: 4902 혼다 ODYSSEY·PILOT 스타터 모터 무상수리(재시동 안 됨)와 같은 증상의 NHTSA 공학분석 EA26007(혼다 오토 스타트·스톱
# 재시동 안 됨, PILOT·ODYSSEY 2024~2026, 부품 STARTER ASSEMBLY, 11-13 개시)이 us_recalls에만 있고 무상수리 줄에는 안 붙었다 — 리콜·통신만 맞췄다.
# us-recalls 저장소의 결함조사(investigations, 최근 120일)도 같은 차종·연식·부품 낱말로 맞춘다. 조사는 결함 확정이 아니라 등급은 그대로.
_INV_MODEL = re.compile(r"^(.+?)\s+(\d{4})(?:~(\d{4}))?$")


def _inv_models(line):
    """us_recall_watch.model_line 꼴 'HONDA PILOT 2024~2026, HYUNDAI ELANTRA 2016 외 2' → [(MAKE MODEL, 처음 해, 끝 해)]."""
    out = []
    for part in re.sub(r"\s외\s\d+$", "", str(line or "")).split(", "):
        m = _INV_MODEL.match(part.strip())
        if m:
            out.append((m.group(1).upper(), int(m.group(2)), int(m.group(3) or m.group(2))))
    return out


def link_investigations(items, invs):
    """미국 결함조사(us-recalls 저장소 investigations — 최근 120일 개시·종결)와 같은 차종·연식·부품 낱말.
    공지 차명·제목에 나온 미국 차명은 전부 본다(us_models는 첫 차종 하나). 창에 있는 조사는 지금 규칙으로 다시 맞추고, 창에서 빠진 기록은 남긴다.
    invs가 비면(저장소 조회 실패 등) 아무것도 바꾸지 않는다. 돌려줌: 맞은 공지 수."""
    if not invs:
        return sum(1 for x in items if x.get("usInv"))
    hit = 0
    for x in items:
        if not (x.get("company") and x.get("detail") == "ok"):
            continue
        text = f"{x.get('model') or ''} {x.get('title') or ''}"
        names = set()
        for rx, make, base, hyb, ev in _MODELS:
            if MAKER_OF.get(make) == x["company"] and rx.search(text):
                names |= {f"{make} {n}" for n in (base, hyb, ev) if n}
        parts = domestic_parts(x) if names else []
        if not names or not parts:
            x.pop("usInv", None)
            continue
        ys = [int(y) for y in re.findall(r"(20\d{2})[-.]\d{1,2}", str(x.get("produced") or ""))]
        lo, hi = (min(ys), max(ys) + 1) if ys else (0, 9999)
        olds = {}                                     # 12-19: 옛 미국 차명(KIA OPTIMA 등)은 그 이름을 쓴 연식까지만
        for full in names:
            mk, n = full.split(" ", 1)
            gen = gen_floor(x, mk)                    # 12-20: 국내 차대 코드의 미국 첫 연식 앞은 다른 세대(K5 DL3 → 2021년형부터)
            if gen:
                lo = max(lo, gen[1])
            for o, last in old_names(mk, [n]).items():
                if not gen or last >= gen[1]:
                    olds[f"{mk} {o}"] = max(last, olds.get(f"{mk} {o}", 0))
        keep = {m["key"]: m for m in x.get("usInv") or [] if isinstance(m, dict) and m.get("key")}
        for v in invs:
            key = v.get("action") or v.get("id")
            keep.pop(key, None)
            rows = [(n, a, b) for n, a, b in _inv_models(v.get("models"))
                    if (n in names and a <= hi and b >= lo) or (n in olds and a <= min(hi, olds[n]) and b >= lo)]
            if not key or not rows:
                continue
            hay = f"{v.get('component') or ''} {v.get('subject') or ''} {v.get('summary') or ''}"
            got = [label for label, en, strong in parts if en.search(hay)]
            if not any(strong for label, en, strong in parts if label in got):
                continue
            lead = None
            try:
                lead = (dt.date.fromisoformat(str(x.get("date"))[:10]) - dt.date.fromisoformat(str(v.get("opened"))[:10])).days
            except ValueError:
                pass
            keep[key] = {"key": key, "type": v.get("type") or "", "kind": v.get("kind") or "", "opened": v.get("opened") or "", "closed": v.get("closed") or "",
                         "models": [f"{n.split(' ', 1)[1]} {a}" + (f"~{b}" if b != a else "") for n, a, b in rows], "parts": got,
                         "subject": str(v.get("subject") or "")[:160], "url": v.get("url") or "", "leadDays": lead}
        if keep:
            x["usInv"] = sorted(keep.values(), key=lambda m: (m.get("opened") or "9999", m["key"]))[:MAX_MATCHES]
            hit += 1
        else:
            x.pop("usInv", None)
    return hit

# 넓은 부품 낱말: 같은 차종의 다른 결함 리콜에도 흔히 나온다(제동 계통·배선·변속기·조향) — 화면엔 보이되 이 낱말만 맞은 대조로는 A로 올리지 않는다
# 11-27 '주행 보조'도 넓다(전방 충돌·차로 유지·적응형 크루즈를 한데 묶은 낱말)
# 12-01: '12V 배터리'는 방전 증상 낱말이라 원인 부품이 달라도 겹친다 — 4895 아이오닉6 무선충전 유닛(WPC) 무상수리(12V 배터리 방전)가
# 2024-11 ICCU 리콜(24V868000, 12V 배터리 충전 안 됨)과 '743일 앞'으로 맞아 A가 됐다. 넓은 낱말로 둔다(화면에는 남고 A로 올리지 않음).
BROAD = {"브레이크", "와이어링", "변속기", "조향", "주행 보조", "12V 배터리"}


def build_start(item):
    """공지 생산기간의 시작일(YYYY-MM-DD), 못 읽으면 None."""
    m = re.search(r"(\d{4})[.-](\d{1,2})[.-](\d{1,2})", str(item.get("produced") or ""))
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else None


def lead_note(item):
    """미국 리콜이 국내 공지보다 LEAD_DAYS일 넘게 앞선 첫 대조 결과(넓은 낱말만 맞은 것 빼고) → 등급 이유 문장, 없으면 ''.
    12-19: 미국 접수가 국내 대상 생산 시작보다 앞인 리콜은 다른 생산분일 수 있어 A 근거로 쓰지 않는다(4907 투싼 생산 08-25~,
    미국 26V316000 05-19 접수)."""
    start = build_start(item)
    for m in (item.get("us") or {}).get("matches") or []:
        if start and str(m.get("received") or "")[:10] and str(m.get("received"))[:10] < start:
            continue
        if (m.get("leadDays") or 0) >= LEAD_DAYS and set(m.get("parts") or []) - BROAD:
            return f"미국 같은 차종·부품 낱말 리콜 {m['campaign']}이 국내 공지보다 {m['leadDays']}일 앞(같은 결함인지 미확인)"
    return ""
