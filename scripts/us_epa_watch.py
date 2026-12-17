"""미국 EPA 연비·인증 감시: 현대차·기아·제네시스의 새 EPA 등록(새 모델, 전기차 주행거리 변화).

- 원천: fueleconomy.gov 전체 차량 파일(vehicles.csv.zip, EPA 인증 연비·전기차 주행거리, 한 달 남짓마다 갱신). 등록일(createdOn)이 있다.
- 국내 연비 신고(한국에너지공단 수송에너지 누리집)는 해외 러너에서 접속이 거부돼(탐침 10-28 ConnectionError) 대신 미국 인증을 본다.
- 처음 보는 차량 ID만 새 등록. 그중 같은 회사에 이전 연식이 없는 모델(baseModel)은 '새 모델', 전기차는 같은 모델 직전 연식과
  주행거리가 다르면 '주행거리 변화', 이전 연식에 없던 전동화 방식(하이브리드·플러그인·전기·수소)이 처음 붙으면 '새 파워트레인'
  (12-12: 2027 셀토스 하이브리드가 '연식 변경'으로만 보이던 것), 나머지는 '연식 변경'. 첫 실행은 기준선.
- 결과는 기자 전용 저장소(us-epa)로만. 공개 로그는 건수만. 조회 실패는 0건이 아니다.
- 12-17 둘째 원천: EPA 시험 차량 목록(Test Car List, epa.gov — 연식별 엑셀, 몇 주마다 갱신). 제조사가 인증을 위해 시험한
  차량 구성(모델·배기량·변속기·구동·시험 연료)이 fueleconomy.gov 등록보다 먼저 올라온다. fueleconomy.gov가 12-11부터 GitHub 실행에
  503(robots.txt까지)이라 이 원천만 성공해도 저장한다(부분). 최신 두 연식 파일만, 파일 날짜가 바뀔 때만 내려받는다.
  처음 보는 구성 가운데 같은 회사에 없던 모델 이름은 '시험 새 모델'(A), 그 모델에 없던 시험 연료(전기·수소·하이브리드)는
  '시험 새 파워트레인'(B), 나머지는 '시험 새 구성'(C). 첫 실행은 기준선. 시험 자료는 출시·판매 확정이 아니다.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import html
import io
import os
import re
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "us_epa/v1"
DATA = "https://www.fueleconomy.gov/feg/epadata/vehicles.csv.zip"
PAGE = "https://www.fueleconomy.gov/feg/PowerSearch.do?action=noform&path=1&year1={year}&year2={year}&make={make}&baseModel={base}&srchtyp=ymm"
MAKES = {"Hyundai": "현대차", "Kia": "기아", "Genesis": "제네시스"}
KEEP_DAYS = 180
# NHTSA vPIC: makers register VIN decoding (model names) for coming model years before launch. Exact make IDs only —
# 'genesis'/'kia' name searches also return trailer and RV makers (탐침 10-29: GENESIS SUPREME RV, TEKIAR, MGS GRAND SPORT).
VPIC = "https://vpic.nhtsa.dot.gov/api/vehicles/GetModelsForMakeIdYear/makeId/{mid}/modelyear/{year}?format=json"
VPIC_MAKES = {498: ("Hyundai", "현대차"), 499: ("Kia", "기아"), 5083: ("Genesis", "제네시스")}
VPIC_SOURCE = "NHTSA vPIC 모델명(VIN 등록)"
UA = "seoul-reporting-radar (github.com/shhong9173-art/seoul-reporting-radar)"
TESTCAR_PAGE = "https://www.epa.gov/compliance-and-fuel-economy-data/data-cars-used-testing-fuel-economy"
TESTCAR_SOURCE = "EPA 시험 차량 목록(Test Car List, epa.gov)"
TESTCAR_LINK = re.compile(r'href="([^"]*?/(\d{2})-testcar-(\d{4}-\d{2}-\d{2})\.xlsx)"', re.I)
TC_MAKES = {"HYUNDAI": ("Hyundai", "현대차"), "KIA": ("Kia", "기아"), "GENESIS": ("Genesis", "제네시스")}
TC_DRIVE = re.compile(r"\b(?:E-?AWD|AWD|FWD|RWD|2WD|4WD|4X4|HTRAC)\b", re.I)
# 모델 이름의 파워트레인 낱말(연료는 따로 센다) — 'TUCSON HYBRID'·'KONA ELECTRIC'·'NIRO EV'는 같은 모델의 다른 파워트레인. 'EV9'처럼 붙은 이름은 그대로
TC_POWER = re.compile(r"\b(?:PLUG-?IN\s+HYBRID|PLUG-?IN|PHEV|HYBRID|HEV|ELECTRIC|EV)\b", re.I)
TC_COLS = {"year": "Model Year", "make": "Represented Test Veh Make", "model": "Represented Test Veh Model", "disp": "Test Veh Displacement (L)",
           "vtype": "Vehicle Type", "hp": "Rated Horsepower", "trany": "Tested Transmission Type", "gears": "# of Gears", "drive": "Drive System Description",
           "proc": "Test Procedure Description", "fuel": "Test Fuel Type Description", "fe": "RND_ADJ_FE", "unit": "FE_UNIT", "group": "Actual Tested Testgroup"}
TC_PAUSE = 2.0


def created(v):
    """'Wed Sep 16 00:00:00 EDT 2026' → '2026-09-16'."""
    m = re.match(r"\w{3} (\w{3}) (\d{1,2}) [\d:]+ \w+ (\d{4})", str(v or ""))
    if not m:
        return None
    try:
        return dt.datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%b %d %Y").strftime("%Y-%m-%d")
    except ValueError:
        return None


def num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() else round(f, 1)
    except (TypeError, ValueError):
        return None


def rows_of(raw):
    out = []
    for x in csv.DictReader(io.StringIO(raw)):
        if x.get("make") in MAKES and x.get("id"):
            out.append(x)
    return out


# fueleconomy.gov atvType for electrified powertrains; '' is a plain combustion engine.
ATV_KO = {"Hybrid": "하이브리드", "Plug-in Hybrid": "플러그인 하이브리드", "EV": "전기차", "FCV": "수소전기차"}


def atv_ko(v):
    return ATV_KO.get(v or "", v or "내연기관")


def classify(x, rows):
    base, year, make = x.get("baseModel") or x.get("model"), int(x.get("year") or 0), x.get("make")
    earlier = [r for r in rows if r.get("make") == make and (r.get("baseModel") or r.get("model")) == base and int(r.get("year") or 0) < year]
    if not earlier:
        return "새 모델", None
    atv = x.get("atvType") or ""
    if atv in ATV_KO and not any((r.get("atvType") or "") == atv for r in earlier):
        return "새 파워트레인", {"newType": atv_ko(atv), "previousTypes": sorted({atv_ko(r.get("atvType")) for r in earlier}),
                                 "since": min(int(r.get("year") or 0) for r in earlier)}
    if x.get("atvType") == "EV" and num(x.get("range")):
        prev_year = max(int(r.get("year") or 0) for r in earlier)
        prev = [num(r.get("range")) for r in earlier if int(r.get("year") or 0) == prev_year and r.get("atvType") == "EV" and num(r.get("range"))]
        if prev and num(x["range"]) not in prev:
            return "주행거리 변화", {"previousYear": prev_year, "previousRanges": sorted(set(prev))}
    return "연식 변경", None


def vpic_models(now, previous, get):
    """Model names registered with NHTSA for this and the next two model years; a name new to its maker is a lead."""
    prev = previous or {}
    seen = set(prev.get("vpicSeen") or [])
    baseline = "vpicSeen" not in prev
    stamp = now.isoformat(timespec="seconds")
    found = {}
    try:
        for mid, (make, _) in VPIC_MAKES.items():
            for year in (now.year, now.year + 1, now.year + 2):
                r = get(VPIC.format(mid=mid, year=year), headers={"User-Agent": UA}, timeout=40)
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}")
                for x in r.json().get("Results") or []:
                    if x.get("Make_ID") != mid or not x.get("Model_Name"):
                        continue
                    found.setdefault((make, str(x["Model_Name"]).strip()), set()).add(year)
    except Exception as e:  # noqa: BLE001
        return [], sorted(seen), {"source": VPIC_SOURCE, "status": "failed", "error": str(e)[:80] or type(e).__name__}
    keys = {f"{mk.lower()}|{md.lower()}" for mk, md in found}
    items = [x for x in prev.get("vpicModels") or [] if isinstance(x, dict) and x.get("id")]
    have = {x["id"] for x in items}
    if not baseline:
        for (make, model), years in sorted(found.items()):
            k = f"{make.lower()}|{model.lower()}"
            vid = f"vin:{k}"
            if k in seen or vid in have:
                continue
            mid = next(m for m, (mk, _) in VPIC_MAKES.items() if mk == make)
            items.append({"id": vid, "company": VPIC_MAKES[mid][1], "make": make, "model": model, "years": sorted(years),
                          "kind": "VIN 모델명 등록", "url": VPIC.format(mid=mid, year=min(years)), "firstSeen": stamp})
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).isoformat()
    items = [x for x in items if str(x.get("firstSeen")) >= keep_from]
    for x in items:
        x["isNew"] = x["id"] not in have
    return items, sorted(seen | keys), {"source": VPIC_SOURCE, "status": "ok", "models": len(found)}


DATA_TRIES = 2
DATA_RETRY_WAIT = 30


def tc_fuel(model, fuel):
    """시험 연료·모델 이름 → 파워트레인(전기·수소·플러그인·하이브리드·내연)."""
    f, m = str(fuel or "").lower(), str(model or "").upper()
    if "electric" in f:
        return "전기"
    if "hydrogen" in f:
        return "수소"
    if re.search(r"PLUG-?IN|PHEV", m):
        return "플러그인"
    if re.search(r"HYBRID|\bHEV\b", m):
        return "하이브리드"
    return "내연"


def tc_base(model):
    """'IONIQ 5 N AWD' → 'IONIQ 5 N', 'TUCSON HYBRID AWD' → 'TUCSON' — 구동·파워트레인 낱말을 빼고 대문자로(같은 모델의 변형을 한 모델로)."""
    return " ".join(TC_POWER.sub(" ", TC_DRIVE.sub(" ", str(model or ""))).upper().split())


def testcar_rows(raw):
    """시험 차량 목록 엑셀 → 현대차·기아·제네시스 줄(dict, TC_COLS 열쇠). 칸 이름이 바뀌어 못 찾으면 ValueError."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    head = [str(x).strip() if x is not None else "" for x in (next(it, None) or ())]
    idx = {k: next((i for i, h in enumerate(head) if h.lower().startswith(c.lower()[:24])), None) for k, c in TC_COLS.items()}
    missing = [TC_COLS[k] for k in ("year", "make", "model") if idx[k] is None]
    if missing:
        raise ValueError(f"칸 없음: {', '.join(missing)}")
    out = []
    for row in it:
        get = lambda k: row[idx[k]] if idx[k] is not None and idx[k] < len(row) else None  # noqa: E731
        make = str(get("make") or "").strip().upper()
        if make not in TC_MAKES:
            continue
        out.append({k: (str(get(k)).strip() if get(k) is not None else "") for k in TC_COLS})
    return out


def tc_key(x):
    return "|".join([x["year"], x["make"].upper(), x["model"].upper(), x["disp"], x["trany"], x["gears"], x["drive"], tc_fuel(x["model"], x["fuel"])])


def test_cars(now, previous, get, sleep=time.sleep):
    """EPA 시험 차량 목록 → (items, seen, files, check). 최신 두 연식 파일 중 날짜가 바뀐 것만 내려받는다."""
    prev = previous or {}
    stamp = now.isoformat(timespec="seconds")
    items = {x["id"]: x for x in prev.get("testCars") or [] if isinstance(x, dict) and x.get("id")}
    seen = prev.get("testCarSeen") or {}
    configs, models, fuels = set(seen.get("configs") or []), set(seen.get("models") or []), set(seen.get("fuels") or [])
    files = dict(prev.get("testCarFiles") or {})
    baseline = not configs
    check = {"source": TESTCAR_SOURCE, "status": "ok", "read": [], "new": 0}
    try:
        r = get(TESTCAR_PAGE, headers={"User-Agent": UA}, timeout=60)
        if getattr(r, "status_code", 0) != 200:
            raise RuntimeError(f"목록 화면 HTTP {getattr(r, 'status_code', 0)}")
        links = {}
        for href, my, day in TESTCAR_LINK.findall(getattr(r, "text", "") or ""):
            y = 2000 + int(my)
            if y not in links or day > links[y][1]:
                links[y] = (urljoin(TESTCAR_PAGE, html.unescape(href)), day)
        if not links:
            raise RuntimeError("시험 차량 목록 파일 고리 없음(화면 바뀜?)")
        check["files"] = {str(y): links[y][1] for y in sorted(links)[-2:]}
        for y in sorted(links)[-2:]:
            url, day = links[y]
            if files.get(str(y)) == day:
                continue
            sleep(TC_PAUSE)
            f = get(url, headers={"User-Agent": UA}, timeout=120)
            if getattr(f, "status_code", 0) != 200:
                raise RuntimeError(f"{y}년형 파일 HTTP {getattr(f, 'status_code', 0)}")
            rows = testcar_rows(getattr(f, "content", b"") or b"")
            groups = {}
            for x in rows:
                groups.setdefault(tc_key(x), []).append(x)
            for key, xs in groups.items():
                x = xs[0]
                mk, company = TC_MAKES[x["make"].upper()]
                mkey, fuel = f"{mk}|{tc_base(x['model'])}", tc_fuel(x["model"], x["fuel"])
                fkey = f"{mkey}|{fuel}"
                if key in configs:
                    continue
                kind = "시험 새 모델" if mkey not in models else "시험 새 파워트레인" if fkey not in fuels and fuel != "내연" else "시험 새 구성"
                configs.add(key)
                models.add(mkey)
                fuels.add(fkey)
                if baseline:
                    continue
                fe = [f"{(t['proc'] or '?')[:40]} {t['fe']}{(' ' + t['unit']) if t['unit'] else ''}" for t in xs if t["fe"]][:3]
                iid = "tc:" + hashlib.sha1(key.encode()).hexdigest()[:12]
                items[iid] = {"id": iid, "source": "testcar", "company": company, "make": mk, "year": x["year"], "model": x["model"],
                              "baseModel": tc_base(x["model"]), "atvType": fuel, "vclass": x["vtype"], "drive": x["drive"],
                              "trany": f"{x['trany']}{(' ' + x['gears'] + '단') if x['gears'] and x['gears'] not in ('0', '1') else ''}",
                              "disp": x["disp"], "hp": x["hp"], "group": x["group"], "fe": fe, "tests": len(xs), "fileDate": day,
                              "created": day, "kind": kind, "url": TESTCAR_PAGE, "firstSeen": stamp}
                check["new"] += 1
            files[str(y)] = day
            check["read"].append(f"{y}:{day}")
            check["rows"] = check.get("rows", 0) + len(rows)
    except Exception as e:  # noqa: BLE001 — 이 원천만 미확인, 앞 결과는 그대로
        check.update(status="failed", error=str(e)[:80] or type(e).__name__)
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    kept = sorted((v for v in items.values() if (v.get("created") or v["firstSeen"][:10]) >= keep_from),
                  key=lambda v: (v.get("created") or "", v["id"]), reverse=True)
    prev_ids = {x.get("id") for x in prev.get("testCars") or [] if isinstance(x, dict)}
    for v in kept:
        v["isNew"] = v["id"] not in prev_ids
    if baseline and check["status"] == "ok":
        check["baseline"] = len(configs)
    return kept[:300], {"configs": sorted(configs), "models": sorted(models), "fuels": sorted(fuels)}, files, check


def fetch_data(get, *, sleep=time.sleep):
    """12-12: 두 번 연속 1~2초 만에 실패했다 — 한 번 쉬었다 다시 받는다. 4xx(404 등)는 다시 받아도 같으니 바로 실패."""
    last = None
    for i in range(DATA_TRIES):
        try:
            r = get(DATA, headers={"User-Agent": UA}, timeout=120)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code}")
            if r.status_code < 500 and r.status_code != 429:
                break
        except Exception as e:  # noqa: BLE001
            last = e
        if i + 1 < DATA_TRIES:
            sleep(DATA_RETRY_WAIT)
    raise last


def run(*, now, previous=None, get=None, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    stamp = now.isoformat(timespec="seconds")
    vpic_items, vpic_seen, vpic_check = vpic_models(now, previous, get)
    vpic = {"vpicModels": vpic_items, "vpicSeen": vpic_seen}
    tc_items, tc_seen, tc_files, tc_check = test_cars(now, previous, get, sleep=sleep)
    tc = {"testCars": tc_items, "testCarSeen": tc_seen, "testCarFiles": tc_files}
    prev_items = {x["id"]: x for x in (previous or {}).get("vehicles", []) if isinstance(x, dict) and x.get("id")}
    seen = set((previous or {}).get("seenIds") or [])
    baseline = not (previous or {}).get("seenIds")
    try:
        r = fetch_data(get, sleep=sleep)
        z = zipfile.ZipFile(io.BytesIO(r.content))
        rows = rows_of(z.read(z.namelist()[0]).decode("latin-1"))
        if not rows:
            raise RuntimeError("현대차·기아·제네시스 행 없음")
        check = {"source": "EPA fueleconomy.gov 차량 파일", "status": "ok", "rows": len(rows), "fileModified": getattr(r, "headers", {}).get("Last-Modified")}
    except Exception as e:
        # 12-17: fueleconomy.gov만 실패하고 시험 차량 목록이 정상이면 부분 결과로 저장한다(앞 등록 결과는 그대로).
        # 원파일 모터 칸의 겹친 띄어쓰기('160  kW PMSM')는 성공 때만 고쳐 왔다 — 실패가 이어지면 저장분이 그대로라 여기서도 고친다
        for v in prev_items.values():
            if v.get("evMotor"):
                v["evMotor"] = " ".join(str(v["evMotor"]).split())
        return {"schema": SCHEMA, "generatedAt": stamp, "status": "partial" if tc_check["status"] == "ok" else "failed",
                "checks": [{"source": "EPA fueleconomy.gov 차량 파일", "status": "failed", "error": fail_text(e)}, vpic_check, tc_check],
                "vehicles": list(prev_items.values()), "seenIds": sorted(seen), **vpic, **tc, "rules": RULES, "confirmedScoops": 0}
    items = dict(prev_items)
    by_id = {x["id"]: x for x in rows}
    for vid, v in items.items():  # stored before '새 파워트레인' existed: re-read the kind while the row is still in the file
        row = by_id.get(vid.split(":", 1)[-1])
        if v.get("kind") == "연식 변경" and row:
            kind, detail = classify(row, rows)
            if kind == "새 파워트레인":
                items[vid] = {**v, "kind": kind, "compare": detail}
    for x in rows:
        vid = f"epa:{x['id']}"
        if x["id"] in seen or baseline:
            continue
        kind, detail = classify(x, rows)
        items[vid] = {"id": vid, "company": MAKES[x["make"]], "make": x["make"], "year": x.get("year"), "model": x.get("model"),
                      "baseModel": x.get("baseModel") or x.get("model"), "atvType": x.get("atvType") or "", "vclass": x.get("VClass"),
                      "drive": x.get("drive"), "trany": x.get("trany"), "evMotor": " ".join((x.get("evMotor") or "").split()), "range": num(x.get("range")),
                      "comb": num(x.get("comb08")), "created": created(x.get("createdOn")), "kind": kind, **({"compare": detail} if detail else {}),
                      "url": PAGE.format(year=x.get("year"), make=x.get("make"), base=(x.get("baseModel") or x.get("model") or "").replace(" ", "+")),
                      "firstSeen": stamp}
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    vehicles = sorted((v for v in items.values() if (v.get("created") or v["firstSeen"][:10]) >= keep_from),
                      key=lambda v: (v.get("created") or "", v["id"]), reverse=True)
    for v in vehicles:
        v["isNew"] = v["id"] not in prev_items
        if v.get("evMotor"):  # 원파일 '160  kW PMSM'의 겹친 칸 — 저장분도 매번 고친다(12-12 화면)
            v["evMotor"] = " ".join(v["evMotor"].split())
    return {"schema": SCHEMA, "generatedAt": stamp, "status": "complete" if tc_check["status"] == "ok" else "partial",
            "checks": [check, vpic_check, tc_check], "vehicles": vehicles[:300], **vpic, **tc,
            "seenIds": sorted(seen | {x["id"] for x in rows}), "baselineSince": (previous or {}).get("baselineSince") or stamp,
            "rules": RULES, "confirmedScoops": 0}


# 12-17: 수집 상태 줄은 3회 넘게 연속 실패한 원천의 오류에서 ' · ' 뒤를 '확인된 사정'으로 붙인다. fueleconomy.gov는 12-11부터 GitHub 실행기에
# robots.txt까지 HTTP 503을 준다(탐침 12-11·12-17 확인) — 원천 이름이 바뀐 12-17부터 연속 실패를 새로 세어 '3회 연속, 12-17부터'로만 보였다
KNOWN_503 = "12-11부터 GitHub 실행기에 robots.txt까지 HTTP 503(탐침 12-11·12-17 확인) — 신차 인증은 시험 차량 목록(epa.gov)으로 봄"


def fail_text(e):
    text = str(e)[:80] or type(e).__name__
    return f"{text} · {KNOWN_503}" if re.fullmatch(r"HTTP 503", text) else text


RULES = ["미국 EPA 인증 연비·전기차 주행거리 파일(fueleconomy.gov)에 처음 올라온 현대차·기아·제네시스 차량만. 첫 실행은 기준선.",
         "NHTSA vPIC에 현대차·기아·제네시스가 처음 등록한 모델명(VIN 해독용, 올해~2년 뒤 연식)은 'VIN 모델명 등록'. 이름 등록은 출시 확정이 아니다.",
         "'새 모델'은 같은 회사에 이전 연식이 없는 모델 이름, '주행거리 변화'는 전기차의 직전 연식 대비 EPA 주행거리 변화, '새 파워트레인'은 이전 연식에 없던 하이브리드·플러그인·전기·수소 방식(이 파일 기준 — 미국 첫 판매는 회사 확인). 미국 사양이며 국내 인증·출시와 다를 수 있다.",
         "국내 연비 신고(에너지공단)는 kr_fuel(공공데이터포털 API)로 따로 본다. 조회 실패는 0건이 아니라 미확인.",
         "EPA 시험 차량 목록(Test Car List, epa.gov 연식별 엑셀)에 처음 보이는 현대차·기아·제네시스 시험 구성: 같은 회사에 없던 모델 이름 '시험 새 모델', "
         "그 모델에 없던 시험 연료(전기·수소·하이브리드·플러그인) '시험 새 파워트레인', 나머지 '시험 새 구성'. 인증을 위한 시험 자료라 출시·판매 확정이 아니다. 첫 실행은 기준선."]


def main():
    import private_store
    now = dt.datetime.now(KST)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("us-epa", token)
        except private_store.StoreError as e:
            print(f"::warning title=us-epa-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    doc = run(now=now, previous=previous)
    kinds = {}
    for v in doc["vehicles"]:
        if v.get("isNew"):
            kinds[v["kind"]] = kinds.get(v["kind"], 0) + 1
    vc = doc["checks"][1] if len(doc["checks"]) > 1 else {}
    c0 = doc["checks"][0]
    # 실패 때 '행 None'만 찍혀 원인을 몰랐다 — 오류 이름·HTTP 상태를 같이(비밀값 없음)
    rows_note = f"행 {c0.get('rows')}" if c0.get("status") != "failed" else f"EPA 파일 실패({c0.get('error')})"
    tcc = doc["checks"][2] if len(doc["checks"]) > 2 else {}
    tc_note = (f"시험 차량 목록 {tcc.get('status')}({tcc.get('error')})" if tcc.get("status") != "ok" else
               f"시험 차량 목록 ok · 파일 {tcc.get('files')} · 이번에 읽음 {tcc.get('read') or '없음(그대로)'} · 새 구성 {tcc.get('new', 0)}"
               + (f" · 기준선 {tcc['baseline']}" if tcc.get("baseline") else ""))
    print(f"::notice title=us-epa::상태 {doc['status']} · 현대차·기아·제네시스 {rows_note} · 새 등록 {kinds} · 보관 {len(doc['vehicles'])} · "
          f"vPIC {vc.get('status')} 모델 {vc.get('models')} · 새 모델명 {sum(1 for x in doc.get('vpicModels') or [] if x.get('isNew'))} · {tc_note}")
    if not token:
        print("::warning title=us-epa-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        sys.exit("EPA 파일·시험 차량 목록 조회 모두 실패 — 이전 결과 유지(0건 아님)")
    status = private_store.put("us-epa", doc, token)
    print(f"::notice title=us-epa-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
