"""EPA certification watch: new IDs only after the baseline, new model / EV range change / carryover."""
import csv
import datetime as dt
import io
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_epa_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 29, 6, 20, tzinfo=KST)
COLS = ["id", "make", "model", "baseModel", "year", "atvType", "range", "comb08", "createdOn", "VClass", "drive", "trany", "evMotor"]


def row(i, make, model, year, atv="", rng="0", created="Wed Sep 16 00:00:00 EDT 2026", base=None):
    return {"id": str(i), "make": make, "model": model, "baseModel": base or model, "year": str(year), "atvType": atv, "range": rng, "comb08": "30",
            "createdOn": created, "VClass": "Small SUV", "drive": "All-Wheel Drive", "trany": "Automatic", "evMotor": ""}


BASE = [row(1, "Kia", "Sorento AWD", 2026, base="Sorento"), row(2, "Hyundai", "Ioniq 5", 2025, "EV", "303", base="Ioniq 5"),
        row(3, "Toyota", "Camry", 2026)]


def zipped(rows):
    s = io.StringIO()
    wr = csv.DictWriter(s, fieldnames=COLS)
    wr.writeheader()
    wr.writerows(rows)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("vehicles.csv", s.getvalue().encode("latin-1"))
    return b.getvalue()


class R:
    def __init__(self, code=200, content=b""):
        self.status_code, self.content, self.headers = code, content, {"Last-Modified": "Tue, 29 Sep 2026 19:47:00 GMT"}


def go(rows, previous=None, code=200):
    return w.run(now=NOW, previous=previous, get=lambda *a, **k: R(code, zipped(rows)), sleep=lambda s: None)


class Epa(unittest.TestCase):
    def test_baseline_then_new_entries_classified(self):
        first = go(BASE)
        self.assertEqual((first["vehicles"], first["checks"][0]["rows"]), ([], 2))  # baseline; Toyota ignored
        rows = BASE + [row(4, "Kia", "Sorento Hybrid AWD", 2027, base="Sorento"),
                       row(5, "Hyundai", "Ioniq 5", 2026, "EV", "318", "Mon Oct 26 00:00:00 EDT 2026", base="Ioniq 5"),
                       row(6, "Genesis", "GV90 AWD", 2027, "EV", "300", "Tue Oct 27 00:00:00 EDT 2026", base="GV90")]
        doc = go(rows, previous=first)
        by = {v["id"]: v for v in doc["vehicles"]}
        self.assertEqual(by["epa:6"]["kind"], "새 모델")
        self.assertEqual((by["epa:6"]["company"], by["epa:6"]["created"], by["epa:6"]["range"]), ("제네시스", "2026-10-27", 300))
        self.assertEqual(by["epa:5"]["kind"], "주행거리 변화")
        self.assertEqual(by["epa:5"]["compare"], {"previousYear": 2025, "previousRanges": [303]})
        self.assertEqual(by["epa:4"]["kind"], "연식 변경")
        self.assertTrue(all(v["isNew"] for v in doc["vehicles"]))
        again = go(rows, previous=doc)
        self.assertFalse(any(v["isNew"] for v in again["vehicles"]))
        self.assertEqual(len(again["vehicles"]), 3)

    def test_new_powertrain_on_existing_model_12_12(self):
        # 2027 Seltos Hybrid: Seltos existed only as a combustion model, so the hybrid is a new powertrain, not a year change.
        first = go(BASE + [row(7, "Kia", "Seltos AWD", 2025, base="Seltos"), row(8, "Kia", "Sorento Hybrid", 2025, "Hybrid", base="Sorento")])
        rows = BASE + [row(7, "Kia", "Seltos AWD", 2025, base="Seltos"), row(8, "Kia", "Sorento Hybrid", 2025, "Hybrid", base="Sorento"),
                       row(9, "Kia", "Seltos Hybrid AWD", 2027, "Hybrid", base="Seltos"),
                       row(10, "Kia", "Sorento Hybrid AWD", 2027, "Hybrid", base="Sorento"),
                       row(11, "Kia", "Seltos FWD", 2027, base="Seltos")]
        by = {v["id"]: v for v in go(rows, previous=first)["vehicles"]}
        self.assertEqual(by["epa:9"]["kind"], "새 파워트레인")
        self.assertEqual(by["epa:9"]["compare"], {"newType": "하이브리드", "previousTypes": ["내연기관"], "since": 2025})
        self.assertEqual(by["epa:10"]["kind"], "연식 변경")  # Sorento had a hybrid before
        self.assertEqual(by["epa:11"]["kind"], "연식 변경")  # combustion is never a new powertrain

    def test_stored_year_change_upgraded_to_new_powertrain(self):
        rows = BASE + [row(7, "Kia", "Seltos AWD", 2025, base="Seltos"), row(9, "Kia", "Seltos Hybrid AWD", 2027, "Hybrid", base="Seltos")]
        prev = {"vehicles": [{"id": "epa:9", "kind": "연식 변경", "created": "2026-10-20", "firstSeen": "2026-10-21T06:20:00+09:00"},
                             {"id": "epa:5", "kind": "연식 변경", "created": "2026-10-20", "firstSeen": "2026-10-21T06:20:00+09:00"}],
                "seenIds": ["1", "2", "3", "5", "7", "9"]}
        by = {v["id"]: v for v in go(rows, previous=prev)["vehicles"]}
        self.assertEqual((by["epa:9"]["kind"], by["epa:9"]["compare"]["newType"]), ("새 파워트레인", "하이브리드"))
        self.assertFalse(by["epa:9"]["isNew"])
        self.assertEqual(by["epa:5"]["kind"], "연식 변경")  # row gone from the file: left as stored

    def test_failure_keeps_previous(self):
        prev = {"vehicles": [{"id": "epa:9", "created": "2026-10-01", "firstSeen": "2026-10-01T06:20:00+09:00", "evMotor": "160  kW PMSM"}], "seenIds": ["9"]}
        doc = go(BASE, previous=prev, code=503)
        self.assertEqual((doc["status"], doc["checks"][0]["error"].split(" · ")[0]), ("failed", "HTTP 503"))   # 12-17: 뒤에 확인된 사정
        self.assertEqual([v["id"] for v in doc["vehicles"]], ["epa:9"])
        self.assertEqual(doc["vehicles"][0]["evMotor"], "160 kW PMSM")        # 12-17: 실패가 이어져도 저장분 띄어쓰기는 고친다

    def test_created_dates(self):
        self.assertEqual(w.created("Wed Sep 16 00:00:00 EDT 2026"), "2026-09-16")
        self.assertIsNone(w.created("bad"))


    def test_vpic_new_model_names_after_baseline(self):
        import json as _json
        models = {498: ["Elantra", "Ioniq 5"], 499: ["EV3", "K4"], 5083: ["GV70"]}

        class J:
            def __init__(self, mid, names):
                self.status_code = 200
                self._j = {"Results": [{"Make_ID": mid, "Model_Name": n} for n in names] + [{"Make_ID": 6840, "Model_Name": "Tahoe"}]}

            def json(self):
                return self._j

        def get(url, **k):
            if "vpic" in url:
                mid = int(url.split("/makeId/")[1].split("/")[0])
                return J(mid, models[mid])
            return R(200, zipped(BASE))
        first = w.run(now=NOW, previous=None, get=get)
        self.assertEqual((first["vpicModels"], first["checks"][1]["status"]), ([], "ok"))
        self.assertIn("kia|ev3", first["vpicSeen"])
        self.assertNotIn("genesis|tahoe", " ".join(first["vpicSeen"]))  # 동명 RV 업체 제외
        models[499] = ["EV3", "K4", "EV4"]
        second = w.run(now=NOW, previous=first, get=get)
        self.assertEqual([(x["company"], x["model"], x["kind"], x["isNew"]) for x in second["vpicModels"]], [("기아", "EV4", "VIN 모델명 등록", True)])
        third = w.run(now=NOW, previous=second, get=get)
        self.assertEqual([x["isNew"] for x in third["vpicModels"]], [False])

    def test_motor_text_double_spaces_collapsed(self):
        # 12-12 화면: 원파일 evMotor '160  kW PMSM'이 그대로 나와 '모터 160  kW PMSM'
        first = go(BASE)
        ev9 = dict(row(7, "Kia", "EV9 Long Range RWD", 2027, "EV", "305", base="EV9"), evMotor="160  kW PMSM")
        doc = go(BASE + [ev9], previous=first)
        self.assertEqual({v["id"]: v for v in doc["vehicles"]}["epa:7"]["evMotor"], "160 kW PMSM")
        prev = dict(doc, vehicles=[dict(v, evMotor="74 and 165  kW PMSM (IPM)") for v in doc["vehicles"]])
        again = go(BASE + [ev9], previous=prev)
        self.assertEqual(again["vehicles"][0]["evMotor"], "74 and 165 kW PMSM (IPM)")


if __name__ == "__main__":
    unittest.main()



HEAD = ["Model Year", "Vehicle Manufacturer Name", "Veh Mfr Code", "Represented Test Veh Make", "Represented Test Veh Model", "Test Vehicle ID",
        "Test Veh Configuration #", "Test Veh Displacement (L)", "Actual Tested Testgroup", "Vehicle Type", "Rated Horsepower", "# of Cylinders and Rotors",
        "Engine Code", "Tested Transmission Type Code", "Tested Transmission Type", "# of Gears", "Transmission Lockup?", "Drive System Code",
        "Drive System Description", "Test Procedure Cd", "Test Procedure Description", "Test Fuel Type Cd", "Test Fuel Type Description",
        "RND_ADJ_FE", "FE_UNIT"]


def tc_row(year, make, model, disp="2.5", trany="Automatic", gears="8", drive="All Wheel Drive", fuel="Tier 2 Cert Gasoline", proc="FTP", fe="28.1"):
    vals = {"Model Year": year, "Represented Test Veh Make": make, "Represented Test Veh Model": model, "Test Veh Displacement (L)": disp,
            "Vehicle Type": "Car", "Rated Horsepower": 190, "Tested Transmission Type": trany, "# of Gears": gears, "Drive System Description": drive,
            "Test Procedure Description": proc, "Test Fuel Type Description": fuel, "RND_ADJ_FE": fe, "FE_UNIT": "MPG", "Actual Tested Testgroup": "THXXV02.5"}
    return [vals.get(h) for h in HEAD]


def xlsx(rows):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "MY2027 Test Car List"
    ws.append(HEAD)
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


class Page:
    def __init__(self, text, code=200):
        self.status_code, self.text, self.content, self.headers = code, text, text.encode(), {}


def tc_get(files, page_code=200):
    """files: {(연식2자리, 날짜): 줄 목록}. 연식 파일 고리가 있는 EPA 화면 + 엑셀."""
    links = "".join(f'<a href="/system/files/documents/{d[:7]}/{y}-testcar-{d}.xlsx">MY20{y}</a>' for (y, d) in files)

    def get(url, **k):
        if "vpic" in url:
            raise RuntimeError("vpic off")
        if url == w.TESTCAR_PAGE:
            return Page(f"<html>{links}</html>", page_code)
        for (y, d), rows in files.items():
            if url.endswith(f"/{y}-testcar-{d}.xlsx"):
                return R(200, xlsx(rows))
        return R(503, b"")       # fueleconomy.gov 503(12-17)
    return get


class TestCars(unittest.TestCase):
    def test_baseline_then_new_model_new_powertrain_and_config(self):
        base = [tc_row(2027, "KIA", "K4"), tc_row(2027, "HYUNDAI", "TUCSON AWD"), tc_row(2027, "TOYOTA", "RAV4")]
        first = w.run(now=NOW, previous=None, get=tc_get({("26", "2026-11-24"): [tc_row(2026, "HYUNDAI", "IONIQ 5", fuel="Electricity", disp="0")],
                                                          ("27", "2026-11-24"): base}), sleep=lambda s: None)
        self.assertEqual(first["status"], "partial")                       # fueleconomy.gov 503, 시험 목록 정상
        self.assertEqual((first["checks"][0]["status"], first["checks"][2]["status"]), ("failed", "ok"))
        self.assertEqual((first["testCars"], first["checks"][2]["baseline"]), ([], 3))  # 기준선 — 토요타 빼고 3구성
        self.assertEqual(first["testCarFiles"], {"2026": "2026-11-24", "2027": "2026-11-24"})
        # 같은 파일이면 다시 받지 않는다
        calls = []
        g = tc_get({("26", "2026-11-24"): [], ("27", "2026-11-24"): base})
        same = w.run(now=NOW, previous=first, get=lambda url, **k: (calls.append(url), g(url, **k))[1], sleep=lambda s: None)
        self.assertFalse(any(u.endswith(".xlsx") for u in calls))
        self.assertEqual((same["checks"][2]["read"], same["testCars"]), ([], []))
        # 2027 파일 갱신: 새 모델(EV2) A, 투싼 하이브리드 B, K4 새 구성(수동 6단) C
        newer = base + [tc_row(2027, "KIA", "EV2", disp="0", fuel="Electricity", proc="Multi-Day EV Test", fe="120.5"),
                        tc_row(2027, "HYUNDAI", "TUCSON HYBRID AWD", disp="1.6", gears="6"),
                        tc_row(2027, "KIA", "K4", trany="Manual", gears="6")]
        doc = w.run(now=NOW, previous=first, get=tc_get({("26", "2026-11-24"): [], ("27", "2026-12-15"): newer}), sleep=lambda s: None)
        by = {(x["model"], x["kind"]) for x in doc["testCars"]}
        self.assertEqual(by, {("EV2", "시험 새 모델"), ("TUCSON HYBRID AWD", "시험 새 파워트레인"), ("K4", "시험 새 구성")})
        ev2 = next(x for x in doc["testCars"] if x["model"] == "EV2")
        self.assertEqual((ev2["company"], ev2["atvType"], ev2["fileDate"], ev2["isNew"]), ("기아", "전기", "2026-12-15", True))
        self.assertEqual(ev2["fe"], ["Multi-Day EV Test 120.5 MPG"])
        self.assertEqual(doc["testCarFiles"]["2027"], "2026-12-15")
        again = w.run(now=NOW, previous=doc, get=tc_get({("26", "2026-11-24"): [], ("27", "2026-12-15"): newer}), sleep=lambda s: None)
        self.assertFalse(any(x["isNew"] for x in again["testCars"]))

    def test_page_or_file_failure_is_unconfirmed_and_keeps_state(self):
        base = [tc_row(2027, "KIA", "K4")]
        first = w.run(now=NOW, previous=None, get=tc_get({("27", "2026-11-24"): base}), sleep=lambda s: None)
        broken = w.run(now=NOW, previous=first, get=tc_get({("27", "2026-11-24"): base}, page_code=503), sleep=lambda s: None)
        self.assertEqual((broken["status"], broken["checks"][2]["status"]), ("failed", "failed"))   # 두 원천 모두 실패 — 저장 안 함
        self.assertEqual(broken["testCarSeen"], first["testCarSeen"])
        self.assertEqual(broken["testCarFiles"], first["testCarFiles"])

    def test_powertrain_names(self):
        self.assertEqual(w.tc_fuel("IONIQ 9", "Electricity"), "전기")
        self.assertEqual(w.tc_fuel("NEXO", "Hydrogen 5"), "수소")
        self.assertEqual(w.tc_fuel("SORENTO PLUG-IN HYBRID AWD", "Tier 2 Cert Gasoline"), "플러그인")
        self.assertEqual(w.tc_fuel("SANTA FE HYBRID", "Tier 2 Cert Gasoline"), "하이브리드")
        self.assertEqual(w.tc_base("IONIQ 5 N AWD"), "IONIQ 5 N")
        self.assertEqual((w.tc_base("TUCSON HYBRID AWD"), w.tc_base("KONA ELECTRIC"), w.tc_base("EV9 GT AWD")), ("TUCSON", "KONA", "EV9 GT"))


class KnownCause(unittest.TestCase):
    def test_503_carries_the_confirmed_cause_after_a_dot_12_17(self):
        # 수집 상태 줄은 3회 넘게 연속 실패한 원천의 오류에서 ' · ' 뒤를 '확인된 사정'으로 붙인다
        self.assertEqual(w.fail_text(RuntimeError("HTTP 503")).split(" · ")[1].split(" — ")[0],
                         "12-11부터 GitHub 실행기에 robots.txt까지 HTTP 503(탐침 12-11·12-17 확인)")
        self.assertEqual(w.fail_text(RuntimeError("HTTP 404")), "HTTP 404")
        self.assertEqual(w.fail_text(TimeoutError()), "TimeoutError")
