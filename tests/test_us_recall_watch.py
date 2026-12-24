"""NHTSA full recall watch: flat-file parsing, beat brands / GM Korea / Korean tires / Korean suppliers, Part 573 supplier box, baseline."""
import datetime as dt
import io
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import us_recall_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 28, 17, 10, tzinfo=KST)


def row(camp, make, model, year, comp, maker, rc, pot, defect, typ="V", part="Part", **kw):
    d = dict.fromkeys(w.FIELDS, "")
    d.update(RECORD_ID="1", CAMPNO=camp, MAKETXT=make, MODELTXT=model, YEARTXT=year, COMPNAME=comp, MFGNAME=maker, RCLTYPECD=typ,
             POTAFF=str(pot), RCDATE=rc, DESC_DEFECT=defect, CONEQUENCE_DEFECT="Fire risk.", CORRECTIVE_ACTION="Dealers will replace.",
             MFR_COMP_NAME=part, DO_NOT_DRIVE="No", PARK_OUTSIDE="Y" if kw.get("park") else "No")
    return "\t".join(d[f] for f in w.FIELDS)


LINES = [
    row("26V698000", "AUDI", "Q4 E-TRON", "2024", "ELECTRICAL SYSTEM:PROPULSION", "Volkswagen Group of America, Inc.", "20261021", 9048,
        "Volkswagen Group of America, Inc. (Audi) is recalling certain 2024-2025 Q4 E-Tron vehicles. The high voltage battery may fail.",
        part="High Voltage Battery Module", park=True),
    row("26V698000", "AUDI", "Q4 E-TRON", "2025", "ELECTRICAL SYSTEM:PROPULSION", "Volkswagen Group of America, Inc.", "20261021", 9048, "same"),
    row("26V700000", "KIA", "SORENTO", "2026", "STEERING", "Kia America, Inc.", "20261022", 1200, "The steering gear may fail."),
    row("26V539000", "CHEVROLET", "TRAX", "2025", "AIR BAGS", "General Motors, LLC", "20261015", 50000, "The air bag may not deploy."),
    row("26T009000", "KUMHO", "SOLUS TA31", "9999", "TIRES", "Kumho Tire U.S.A., Inc.", "20261020", 3000, "Sidewall may crack.", typ="T"),
    row("26E056000", "FORD", "ACCESSORY", "9999", "ELECTRICAL", "Ford Motor Company", "20261019", 400,
        "Cells supplied by Samsung SDI may short circuit.", typ="E"),
    row("26V600000", "TOYOTA", "CAMRY", "2026", "BRAKES", "Toyota", "20261023", 90000, "Brake booster."),          # not ours
    row("26V100000", "HYUNDAI", "TUCSON", "2025", "AIR BAGS", "Hyundai Motor America", "20260301", 100, "Old."),  # outside window
    "short\tline",
]
PART573 = b"%PDF-fake"
SAFETY = '{"results":[{"associatedDocuments":[{"fileName":"RCLRPT-26V698-3069.pdf"}]}]}'


class R:
    def __init__(self, code=200, content=b"", text="", headers=None):
        self.status_code, self.content, self.text, self.headers = code, content, text, headers or {}


def flat_zip(lines):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("FLAT_RCL_POST_2010.txt", "\n".join(lines).encode("latin-1"))
    return b.getvalue()


# Supplier box text as pypdf extracts it from RCLRPT-26V698-3069.pdf (probe 10-28).
P573 = ("A technical defect may not be immediately detectable. Component Manufacturer Tier of Supplier: Supplier Type: Name: SK Battery "
        "Manufacturing Kft. Address: Irinyi János utca 9 Komárom Foreign States, 2903 Country: Hungary Involved Components Component Name 1: "
        "High Voltage Battery Module")
P573_KR = ("Component Manufacturer Tier of Supplier: Tier 1 Supplier Type: OEM Name: NIDEC MOBILITY KOREA CORPORATION Address: 790-12, "
           "Bogaewonsam-ro Gyeonggi-do Foreign States, 17507 Country: Korea, Republic Of Involved Components Component Name 1: SWITCH ASSY")


def inv(action, make, model, year, comp, opened, closed="", subject="Fire", summary="Summary.", maker="Maker", camp=""):
    return "\t".join([action, make, model, year, comp, maker, opened, closed, camp, subject, summary])


INV_LINES = [
    inv("PE26010", "HYUNDAI", "TUCSON", "2025", "ELECTRICAL", "20261020", subject="ICCU failure"),
    inv("DP26009", "BMW", "540I", "2022", "DRIVESHAFT", "20260914", "20261026"),
    inv("PE26012", "FORD", "F-150", "2025", "STEERING", "20261001", summary="Steering racks supplied by Hyundai Mobis may crack."),
    inv("EA26006", "BUICK", "ENCLAVE", "2025", "SERVICE BRAKES", "20260821"),           # not a GM Korea model
    inv("EA26007", "CHEVROLET", "TRAX", "2025", "AIR BAGS", "20260901"),               # GM Korea builds it
    # 11-22 운영 꼴: 혼다 조사(6줄)에 HYUNDAI ELANTRA 한 줄 — 직접 조사 아님(수입 브랜드 조사 B)
    *[inv("EA26097", mk, md, yr, "ELECTRICAL SYSTEM:STARTER ASSEMBLY", "20261025", subject="No Restart After Auto Start/Stop Engages", maker="Honda")
      for mk, md, yr in (("HONDA", "ACCORD", "2025"), ("HONDA", "ODYSSEY", "2024"), ("HONDA", "PASSPORT", "2022"), ("HONDA", "PILOT", "2024"),
                         ("HONDA", "RIDGELINE", "2024"), ("HYUNDAI", "ELANTRA", "2016"))],
    # 12-20 운영 꼴: 출입처 아닌 ACURA 줄도 조사 대상이다 — 버리면 현대 1줄이 3줄 중 1줄이 돼 직접 조사(A)로 오른다(실제는 5줄 중 1줄)
    *[inv("EA26098", mk, md, yr, "ELECTRICAL SYSTEM:STARTER ASSEMBLY", "20261026", subject="No Restart", maker="Honda")
      for mk, md, yr in (("ACURA", "MDX", "2024"), ("ACURA", "MDX", "2025"), ("HONDA", "PILOT", "2024"), ("HONDA", "PILOT", "2025"),
                         ("HYUNDAI", "ELANTRA", "2016"))],
]


def inv_zip(lines):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("FLAT_INV.txt", "\n".join(lines).encode("utf-8"))
    return b.getvalue()


def fake(calls=None, flat=None, issues=SAFETY, pdf_text=P573, inv_lines=None):
    import pypdf  # noqa: F401  (patched below)

    def get(url, params=None, headers=None, timeout=None):
        if calls is not None:
            calls.append((url, params))
        if url == w.FLAT:
            return R(200, content=flat if flat is not None else flat_zip(LINES), headers={"Last-Modified": "Wed, 28 Oct 2026 07:05:14 GMT"})
        if url == w.ISSUES:
            return R(200, text=issues)
        if url == w.INV_FLAT:
            return R(200, content=inv_zip(INV_LINES if inv_lines is None else inv_lines))
        if url.startswith(w.PDF_ROOT):
            return R(200, content=PART573 + pdf_text.encode())
        if "tsbs/TSBS_RECEIVED_2025-2026" in url:
            return R(200, content=tsb_zip(TSB))
        return R(404)
    return get


class FakeReader:
    def __init__(self, stream):
        self.pages = [type("P", (), {"extract_text": lambda self, t=stream.getvalue()[len(PART573):].decode(): t})()]


class Watch(unittest.TestCase):
    def setUp(self):
        import pypdf
        self._orig, pypdf.PdfReader = pypdf.PdfReader, FakeReader

    def tearDown(self):
        import pypdf
        pypdf.PdfReader = self._orig

    def go(self, **k):
        return w.run(now=NOW, get=fake(**{x: k.pop(x) for x in list(k) if x in ("calls", "flat", "issues", "pdf_text")}), sleep=lambda s: None, **k)

    def test_selection_and_roles(self):
        doc = self.go(issues='{"results":[]}')  # roles from the flat file only
        by = {x["campaign"]: x for x in doc["recalls"]}
        self.assertEqual(sorted(by), ["26E056000", "26T009000", "26V539000", "26V698000", "26V700000"])
        self.assertEqual(by["26V698000"]["why"][0], {"role": "제조사(출입처 브랜드)", "beat": "아우디코리아", "name": "아우디"})
        self.assertEqual((by["26V698000"]["affected"], by["26V698000"]["models"], by["26V698000"]["parkOutside"]), (9048, "Q4 E-TRON 2024~2025", True))
        self.assertEqual(by["26V539000"]["why"][0]["beat"], "한국GM")
        self.assertEqual(by["26T009000"]["why"][0], {"role": "타이어 제조사", "beat": "금호타이어", "name": "금호타이어"})
        self.assertEqual(by["26E056000"]["why"], [{"role": "부품사 이름(결함 설명, 출입처 아님)", "beat": None, "name": "삼성SDI"}])
        self.assertEqual(by["26E056000"]["beat"], [])
        self.assertEqual(by["26V698000"]["url"], "https://www.nhtsa.gov/recalls?nhtsaId=26V698")
        self.assertEqual(doc["checks"][0]["badRows"], 1)
        self.assertFalse(any(x["isNew"] for x in doc["recalls"]))  # baseline

    def test_models_grouped_by_make_when_two_makes_12_19(self):
        # 12-19 혼다 26V765: 'ACURA·HONDA ACCORD 2013, CIVIC …'로 어코드가 아큐라 차종처럼 읽혔다
        def r(make, model, year):
            d = dict.fromkeys(w.FIELDS, "")
            d.update(CAMPNO="26V765000", MAKETXT=make, MODELTXT=model, YEARTXT=year, RCDATE="20261119", POTAFF="810592", RCLTYPECD="V")
            return d
        found = w.campaigns([r("ACURA", "RDX", "2013"), r("ACURA", "ILX", "2013"), r("HONDA", "ACCORD", "2013"),
                             r("HONDA", "CIVIC", "2012"), r("HONDA", "CIVIC", "2013")], "2026-11-01")
        c = found["26V765000"]
        self.assertEqual(w.models_by_make(c), "ACURA ILX 2013, RDX 2013 · HONDA ACCORD 2013, CIVIC 2012~2013")
        self.assertIsNone(w.models_by_make(w.campaigns([r("HONDA", "CIVIC", "2013")], "2026-11-01")["26V765000"]))

    def test_kept_recall_past_window_gets_models_by_make_12_19(self):
        # 12-19 운영: 21일 창을 지난 혼다 26V765(11-19 접수)는 이전 기록을 옮겨 제조사별 차종이 비었다
        lines = LINES + [row("26V765000", "ACURA", "RDX", "2013", "AIR BAGS", "Honda", "20261001", 810592, "Takata."),
                         row("26V765000", "HONDA", "ACCORD", "2013", "AIR BAGS", "Honda", "20261001", 810592, "Takata.")]
        old = {"id": "nhtsa:26V765000", "campaign": "26V765000", "received": "2026-10-01", "makes": ["ACURA", "HONDA"],
               "models": "ACCORD 2013, RDX 2013", "affected": 810592, "why": [{"role": "제조사(출입처 브랜드)", "beat": "혼다코리아", "name": "혼다"}]}
        solo = {"id": "nhtsa:26V700001", "campaign": "26V700001", "received": "2026-10-01", "makes": ["KIA"], "models": "K5 2020",
                "affected": 10, "why": [{"role": "제조사(출입처 브랜드)", "beat": "기아", "name": "기아"}]}
        doc = self.go(flat=flat_zip(lines), previous={"recalls": [old, solo]})
        honda = next(x for x in doc["recalls"] if x["id"] == "nhtsa:26V765000")
        self.assertEqual(honda["modelsByMake"], "ACURA RDX 2013 · HONDA ACCORD 2013")
        self.assertEqual(honda["models"], "ACCORD 2013, RDX 2013")
        kia = next(x for x in doc["recalls"] if x["id"] == "nhtsa:26V700001")
        self.assertNotIn("modelsByMake", kia)

    def test_part573_supplier_box_names_a_korean_supplier(self):
        calls = []
        doc = self.go(calls=calls)
        audi = next(x for x in doc["recalls"] if x["campaign"] == "26V698000")
        self.assertEqual(audi["report"], "https://static.nhtsa.gov/odi/rcl/2026/RCLRPT-26V698-3069.pdf")
        self.assertEqual(audi["supplierBox"], "SK Battery Manufacturing Kft. (Hungary)")
        self.assertEqual(audi["suppliers"], [{"name": "SK Battery Manufacturing Kft.", "country": "Hungary"}])
        self.assertEqual(audi["supplierKorean"], ["SK온"])
        self.assertIn({"role": "부품 공급사(원보고서, 출입처 아님)", "beat": None, "name": "SK온"}, audi["why"])
        self.assertIn(("https://api.nhtsa.gov/safetyIssues/byNhtsaId", {"filter": "recalls", "nhtsaId": "26V698000"}), calls)
        self.assertLessEqual(sum(1 for u, _ in calls if u.startswith(w.PDF_ROOT)), w.PDF_BUDGET)

    def test_supplier_located_in_korea_is_named_even_if_not_listed(self):
        doc = self.go(pdf_text=P573_KR)
        kia = next(x for x in doc["recalls"] if x["campaign"] == "26V700000")
        self.assertEqual(kia["supplierBox"], "NIDEC MOBILITY KOREA CORPORATION (Korea, Republic Of)")
        self.assertIn({"role": "부품 공급사(원보고서, 한국 소재)", "beat": None, "name": "NIDEC MOBILITY KOREA CORPORATION"}, kia["why"])

    def test_page_break_header_is_not_part_of_the_supplier(self):
        # 26V663 (Honda) as extracted on 10-28: the next page's form header sits between Name and Address.
        text = ("Component Manufacturer Tier of Supplier: Tier 1 Supplier Type: OEM Name: TEK CORPORATION Part 573 Safety Recall Report 26V663 "
                "The information contained in this report was submitted pursuant to 49 CFR Address: 1-2-3 Osaka Country: Japan Involved Components")
        doc = self.go(pdf_text=text)
        honda_like = next(x for x in doc["recalls"] if x["campaign"] == "26V698000")
        self.assertEqual(honda_like["suppliers"], [{"name": "TEK CORPORATION", "country": "Japan"}])

    def test_empty_country_does_not_take_the_next_box_12_12(self):
        # 26V791 (Mercedes-Benz) and 26V765 (Takata) on 12-12: the Country box was empty, and the next box's header was read as the country.
        text = ("Component Manufacturer Tier of Supplier: Tier 1 Supplier Type: OEM Name: Mercedes-Benz AG Address: Mercedesstrasse 120 Stuttgart "
                "Country: Involved Components Component Name 1: STEERING COLUMN Component Description: locking pawl")
        doc = self.go(pdf_text=text)
        x = next(x for x in doc["recalls"] if x["campaign"] == "26V698000")
        self.assertEqual(x["suppliers"], [{"name": "Mercedes-Benz AG", "country": ""}])
        self.assertEqual(x["supplierBox"], "Mercedes-Benz AG")
        text = ("Component Manufacturer Tier of Supplier: Supplier Type: Name: Takata (no longer exists) Address: n/a Country: "
                "Part 573 Safety Recall Report 26V765 Page 4")
        x = next(x for x in self.go(pdf_text=text)["recalls"] if x["campaign"] == "26V698000")
        self.assertEqual(x["supplierBox"], "Takata (no longer exists)")

    def test_an_empty_first_supplier_box_does_not_prefix_the_next_name_12_22(self):
        # 26V821 (MINI) on 12-22: the first Component Manufacturer box was blank, so its Name ran into the next box's labels.
        text = ("Component Manufacturer Tier of Supplier: Supplier Type: Name: Address: Country: Component Manufacturer Tier of Supplier: "
                "Supplier Type: Name: Visteon Corporation Address: Visteonstrasse 4 Kerpen Country: Germany Involved Components")
        x = next(x for x in self.go(pdf_text=text)["recalls"] if x["campaign"] == "26V698000")
        self.assertEqual(x["suppliers"], [{"name": "Visteon Corporation", "country": "Germany"}])
        self.assertEqual(x["supplierBox"], "Visteon Corporation (Germany)")

    def test_reports_are_read_once_and_new_items_marked(self):
        first = self.go()
        first["recalls"] = [x for x in first["recalls"] if x["campaign"] != "26V700000"]
        calls = []
        doc = self.go(calls=calls, previous=first)
        self.assertTrue(next(x for x in doc["recalls"] if x["campaign"] == "26V700000")["isNew"])
        self.assertFalse(next(x for x in doc["recalls"] if x["campaign"] == "26V698000")["isNew"])
        self.assertNotIn(("https://api.nhtsa.gov/safetyIssues/byNhtsaId", {"filter": "recalls", "nhtsaId": "26V698000"}), calls)
        # 원보고서는 다시 읽지 않아도 공급사 관계는 남는다(10-31 운영: 26V698000 SK온이 두 번째 실행부터 빠졌다)
        audi = next(x for x in doc["recalls"] if x["campaign"] == "26V698000")
        self.assertIn({"role": "부품 공급사(원보고서, 출입처 아님)", "beat": None, "name": "SK온"}, audi["why"])
        self.assertEqual(sum(1 for w in audi["why"] if w["name"] == "SK온"), 1)
        again = self.go(previous=doc)
        audi = next(x for x in again["recalls"] if x["campaign"] == "26V698000")
        self.assertEqual(sum(1 for w in audi["why"] if w["name"] == "SK온"), 1)

    def test_missing_report_and_failures(self):
        doc = self.go(issues='{"results":[]}')
        self.assertTrue(all(x.get("reportError") == "Part 573 보고서 없음" for x in doc["recalls"] if "report" not in x))
        bad = w.run(now=NOW, get=lambda *a, **k: R(503), sleep=lambda s: None, previous={"recalls": [{"id": "nhtsa:X", "received": "2026-10-01"}]})
        self.assertEqual((bad["status"], bad["checks"][0]["error"]), ("failed", "HTTP 503"))
        self.assertEqual([x["id"] for x in bad["recalls"]], ["nhtsa:X"])  # previous result kept, not zero


class Investigations(unittest.TestCase):
    def setUp(self):
        import pypdf
        self._r = pypdf.PdfReader
        pypdf.PdfReader = FakeReader

    def tearDown(self):
        import pypdf
        pypdf.PdfReader = self._r

    def test_korean_row_not_hidden_behind_rest(self):
        # 12-20: 조사 대상 차종이 8개를 넘으면 가나다순으로 잘려 화면에 올린 이유(HYUNDAI 줄)가 '외 N'에 묻혔다
        mds = ("CL", "ILX", "MDX", "RDX", "TLX", "ZDX")
        lines = [inv("EA26099", "ACURA", md, "2024", "STARTER", "20261021", subject="No Restart", maker="Honda") for md in mds]
        lines += [inv("EA26099", "FORD", md, "2015", "STARTER", "20261021", subject="No Restart", maker="Honda") for md in ("EDGE", "ESCAPE", "FUSION")]
        lines += [inv("EA26099", "HYUNDAI", "SONATA", "2016", "STARTER", "20261021", subject="No Restart", maker="Honda")]
        got = {x["action"]: x for x in w.run(now=NOW, previous=None, get=fake(inv_lines=lines), sleep=lambda s: None)["investigations"]}
        m = got["EA26099"]["models"]
        self.assertIn("HYUNDAI SONATA 2016", m)
        self.assertTrue(m.endswith(" 외 2"), m)
        self.assertEqual(m.count(", ") + 1, 8)
        self.assertLess(m.index("ACURA"), m.index("HYUNDAI"))  # 순서는 가나다순 그대로

    def test_model_line_keep(self):
        ms = [(f"A{i}", "2024") for i in range(10)] + [("Z", "2020")]
        self.assertEqual(w.model_line(ms), ", ".join(f"A{i} 2024" for i in range(8)) + " 외 3")
        self.assertEqual(w.model_line(ms, keep=lambda m: m == "Z"), ", ".join(f"A{i} 2024" for i in range(7)) + ", Z 2020 외 3")

    def test_beat_probes_tiers_and_baseline(self):
        first = w.run(now=NOW, previous=None, get=fake(), sleep=lambda s: None)
        got = {x["action"]: x for x in first["investigations"]}
        self.assertEqual(set(got), {"PE26010", "DP26009", "PE26012", "EA26007", "EA26097", "EA26098"})  # Enclave is not built by GM Korea
        self.assertEqual({a: x["tier"] for a, x in got.items()}, {"PE26010": "A", "DP26009": "C", "PE26012": "A", "EA26007": "A", "EA26097": "B", "EA26098": "B"})
        self.assertEqual(got["EA26097"]["minorShare"], "1/6")
        self.assertEqual(got["EA26098"]["minorShare"], "1/5")
        self.assertIn("ACURA MDX 2024~2025", got["EA26098"]["models"])
        self.assertNotIn("minorShare", got["PE26010"])
        self.assertEqual(got["PE26012"]["beat"], ["현대모비스"])
        self.assertEqual((got["PE26010"]["type"], got["PE26010"]["kind"], got["PE26010"]["opened"]), ("예비조사(PE)", "조사 개시", "2026-10-20"))
        self.assertEqual(got["DP26009"]["kind"], "조사 종결")
        self.assertFalse(any(x["isNew"] for x in first["investigations"]))  # first read: baseline
        self.assertTrue(any(c["source"] == "NHTSA 결함조사(ODI)" for c in first["checks"]))
        # next day: a new probe and the Hyundai probe closed
        lines = INV_LINES + [inv("EA26008", "KIA", "EV9", "2025", "SEATS", "20261028")]
        lines[0] = inv("PE26010", "HYUNDAI", "TUCSON", "2025", "ELECTRICAL", "20261020", "20261028", subject="ICCU failure", camp="26V701000")
        second = w.run(now=NOW + dt.timedelta(days=1), previous=first, get=fake(inv_lines=lines), sleep=lambda s: None)
        new = {x["action"]: x for x in second["investigations"] if x["isNew"]}
        self.assertEqual(set(new), {"EA26008", "PE26010"})
        self.assertEqual((new["PE26010"]["kind"], new["PE26010"]["tier"], new["PE26010"]["recallCampaigns"]), ("조사 종결", "B", ["26V701000"]))
        self.assertEqual(new["EA26008"]["type"], "공학분석(EA, 격상 단계)")

    def test_investigation_file_failure_keeps_previous(self):
        first = w.run(now=NOW, previous=None, get=fake(), sleep=lambda s: None)

        def broken(url, **kw):
            return R(503) if url == w.INV_FLAT else fake()(url, **kw)
        doc = w.run(now=NOW + dt.timedelta(days=1), previous=first, get=broken, sleep=lambda s: None)
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(len(doc["investigations"]), len(first["investigations"]))
        self.assertEqual(next(c for c in doc["checks"] if c["source"] == "NHTSA 결함조사(ODI)")["status"], "failed")


import nhtsa_complaints as cm  # noqa: E402


def cmpl(odino, make, model, year, comp, datea, fire="N", crash="N", injured="0", text="The car lost power while driving."):
    cells = [""] * 51
    cells[0], cells[1], cells[2], cells[3], cells[4], cells[5] = "1", odino, "Maker", make, model, year
    cells[6], cells[8], cells[9], cells[10], cells[11], cells[15], cells[19] = crash, fire, injured, "0", comp, datea, text
    return "\t".join(cells)


def cmpl_zip(lines):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("COMPLAINTS_RECEIVED_2025-2026.txt", "\n".join(lines).encode("latin-1"))
    return b.getvalue()


def day(n):
    return (dt.date(2026, 10, 28) - dt.timedelta(days=n)).strftime("%Y%m%d")


# 10-31 탐침 모양: 싼타페 하이브리드는 최근 28일 신고가 부품 세 칸에 걸쳐 튀고(한 신고가 두 칸), 투싼 엔진은 평소 수준, 쏘렌토 조향은 같은 부품 리콜 뒤
CMPL = (
    [cmpl(f"SF{i}", "HYUNDAI", "SANTA FE HYBRID", "2025", "FUEL/PROPULSION SYSTEM", day(i)) for i in range(1, 11)]
    + [cmpl(f"SF{i}", "HYUNDAI", "SANTA FE HYBRID", "2025", "POWER TRAIN", day(i)) for i in range(1, 9)]
    + [cmpl(f"SFB{i}", "HYUNDAI", "SANTA FE HYBRID", "2025", "FUEL/PROPULSION SYSTEM", day(40 + 12 * i)) for i in range(12)]
    + [cmpl(f"TU{i}", "HYUNDAI", "TUCSON", "2022", "ENGINE", day(i * 2 + 1)) for i in range(10)]
    + [cmpl(f"TUB{i}", "HYUNDAI", "TUCSON", "2022", "ENGINE", day(30 + 3 * i)) for i in range(55)]
    + [cmpl(f"SO{i}", "KIA", "SORENTO", "2026", "STEERING", day(i), crash="Y" if i < 2 else "N") for i in range(1, 10)]
    + [cmpl(f"FD{i}", "FORD", "ESCAPE", "2025", "ENGINE", day(i)) for i in range(1, 30)]             # 출입처 아님
    + [cmpl(f"TV{i}", "CHEVROLET", "TRAX", "2025", "ELECTRICAL SYSTEM", day(i), fire="Y") for i in range(1, 5)]  # 한국GM 화재 몰림
    + ["short\tline"])
RECALL_ROWS = [dict(CAMPNO="26V700000", MAKETXT="KIA", MODELTXT="SORENTO", RCDATE="20261022", COMPNAME="STEERING:GEAR BOX")]


def cget(blob=None, status=200):
    def get(url, headers=None, timeout=None):
        if "2025-2026" in url:
            return R(status, content=blob if blob is not None else cmpl_zip(CMPL), headers={"Last-Modified": "Fri, 30 Oct 2026 09:24:41 GMT"})
        return R(404)
    return get


class Complaints(unittest.TestCase):
    def test_spikes_by_model_with_recall_overlap_and_fire(self):
        doc, check = cm.collect(NOW, None, RECALL_ROWS, get=cget())
        self.assertEqual((check["status"], doc["files"], doc["window"]), ("ok", ["2025-2026"], ["2026-09-30", "2026-10-27"]))
        # 12-20: 적는 창의 첫날·끝날을 모두 세면 WINDOW_DAYS(28)일 — 전엔 첫날을 하루 앞으로 적어 29일로 읽혔다
        a, b = (dt.date.fromisoformat(x) for x in doc["window"])
        self.assertEqual((b - a).days + 1, cm.WINDOW_DAYS)
        by = {x["model"]: x for x in doc["spikes"]}
        self.assertEqual(set(by), {"SANTA FE HYBRID", "SORENTO", "TRAX"})  # 투싼(평소 수준)·포드(출입처 아님) 없음
        sf = by["SANTA FE HYBRID"]
        self.assertEqual((sf["brand"], sf["complaints"], sf["tier"], sf["years"]), ("현대차", 10, "B", "2025(10)"))
        self.assertEqual([(p["component"], p["recent"], p["baselinePer28"]) for p in sf["parts"]],
                         [("FUEL/PROPULSION SYSTEM", 10, 2.0), ("POWER TRAIN", 8, 0.0)])
        self.assertEqual(sf["url"], "https://api.nhtsa.gov/complaints/complaintsByVehicle?make=HYUNDAI&model=SANTA%20FE%20HYBRID&modelYear=2025")
        self.assertEqual(len(sf["samples"]), 3)
        so = by["SORENTO"]
        self.assertEqual((so["tier"], so["sameComponentRecall"], so["crash"]), ("C", ["26V700000"], 1))  # 같은 부품 리콜 뒤
        tv = by["TRAX"]
        self.assertEqual((tv["beat"], tv["fire"], tv["parts"][0]["component"], tv["tier"]), ("한국GM", 4, "화재 신고(FIRE=Y)", "C"))  # 화재만 4건 → 참고
        self.assertFalse(any(x["isNew"] for x in doc["spikes"]))  # 첫 실행은 신규 표시 안 함

    def test_years_text_counts_years_beyond_top_three_12_24(self):
        # 12-24 팰리세이드: 신고 8건인데 연식 칸이 2024(3)·2021(2)·2023(1)만 보여 합이 6이었다
        lines = [cmpl(f"PA{i}", "HYUNDAI", "PALISADE", y, "STEERING", day(i))
                 for i, y in enumerate(["2024", "2024", "2024", "2021", "2021", "2023", "2022", "2020"], 1)]
        doc, _ = cm.collect(NOW, None, [], get=cget(cmpl_zip(lines)))
        x = doc["spikes"][0]
        self.assertEqual((x["complaints"], x["years"]), (8, "2024(3)·2021(2)·2023(1) 외 2건"))
        self.assertEqual(cm.years_text(cm.collections.Counter({"2025": 4}), 4), "2025(4)")

    def test_same_text_filed_twice_counts_once_12_24(self):
        # 12-24 운영: 카니발 2022년형 신고 11786334·11786335가 같은 날 같은 글 — 8건 문턱을 그 겹친 한 건으로 넘겼다
        long_text = "I own a 2022 Kia Carnival and am a mother of three children. While pressing the button to open my sliding door I heard a loud pop."
        lines = ([cmpl(f"CA{i}", "KIA", "CARNIVAL", "2022", "STRUCTURE", day(i), text=f"Sliding door case {i}: the power sliding door cable snapped while opening the door.")
                  for i in range(1, 8)]
                 + [cmpl(o, "KIA", "CARNIVAL", "2022", "STRUCTURE", day(8), text=long_text) for o in ("11786335", "11786334")])
        doc, _ = cm.collect(NOW, None, [], get=cget(cmpl_zip(lines)))
        x = doc["spikes"][0]
        self.assertEqual((x["complaints"], x["duplicates"], x["parts"][0]["recent"]), (8, 1, 8))
        self.assertEqual([s["odino"] for s in x["samples"]].count("11786335"), 0)   # 앞 번호만 남긴다
        # 겹친 한 건을 빼면 7건 — 문턱(8건) 밑이라 급증이 아니다
        doc, _ = cm.collect(NOW, None, [], get=cget(cmpl_zip(lines[1:])))
        self.assertEqual(doc["spikes"], [])
        # 짧은 글(80자 미만)은 우연히 같을 수 있어 묶지 않는다
        self.assertEqual(cm.duplicate_map([c.split("\t") for c in (cmpl("A1", "KIA", "K5", "2022", "ENGINE", day(1)),
                                                                    cmpl("A2", "KIA", "K5", "2022", "ENGINE", day(1)))]), {})

    def test_fire_only_cluster_is_B_only_when_large(self):
        lines = [cmpl(f"FV{i}", "KIA", "FORTE", "2023", "ENGINE", day(i), fire="Y") for i in range(1, 7)]
        doc, _ = cm.collect(NOW, None, [], get=cget(cmpl_zip(lines)))
        self.assertEqual(doc["spikes"][0]["tier"], "B")  # 6건, 평소 0
        doc, _ = cm.collect(NOW, None, [], get=cget(cmpl_zip(lines[:3])))
        self.assertEqual(doc["spikes"][0]["tier"], "C")

    def test_continuing_spike_keeps_first_seen_and_failure_keeps_previous(self):
        first, _ = cm.collect(NOW, None, RECALL_ROWS, get=cget())
        second, _ = cm.collect(NOW + dt.timedelta(days=1), first, RECALL_ROWS, get=cget())
        sf = next(x for x in second["spikes"] if x["model"] == "SANTA FE HYBRID")
        self.assertEqual((sf["firstSeen"], sf["isNew"]), (first["spikes"][0]["firstSeen"], False))
        down, check = cm.collect(NOW + dt.timedelta(days=2), second, RECALL_ROWS, get=cget(status=503))
        self.assertEqual(check["status"], "failed")
        self.assertEqual(len(down["spikes"]), len(second["spikes"]))
        self.assertTrue(down["stale"])

    def test_text_excerpt_is_short_and_utf8_repaired(self):
        self.assertEqual(cm.short("doesn\u00e2\u0080\u0099t   work"), "doesn\u2019t work")
        self.assertLessEqual(len(cm.short("word " * 200)), 222)

    def test_text_excerpt_drops_complaint_form_prompts(self):
        raw = ("What component or system failed or malfunctioned, and is it available for inspection upon request? "
               "Unable to determine cause, Yes it's available at body shop How was your safety or the safety of others "
               "put at risk? Yes, the car lost power")
        self.assertEqual(cm.short(raw), "Unable to determine cause, Yes it's available at body shop · Yes, the car lost power")
        self.assertEqual(cm.short("Power sliding door closed on my hand."), "Power sliding door closed on my hand.")

    def test_file_spans_cover_the_baseline(self):
        self.assertEqual(cm.spans(NOW), ["2025-2026", "2026-2027"])
        self.assertEqual(cm.spans(dt.datetime(2027, 2, 1, tzinfo=KST)), ["2025-2026", "2026-2027", "2027-2028"])


import nhtsa_tsbs as tb  # noqa: E402


def tsb(nid, make, model, year, ctype, summary, added="20261020", comp="ELECTRICAL SYSTEM", doc="26-EE-007H", campaign=""):
    return "\t".join([nid, "", added, doc, added, campaign, ctype, make, model, year, comp, "Electrical", "", summary])


def tsb_zip(lines):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("TSBS_RECEIVED_2025-2026.txt", "\n".join(lines).encode("latin-1"))
    return b.getvalue()


# 11-01 탐침·운영 모양: 통신 종류 칸은 빗금 둘레에 띄어쓰기가 없다. 한 통신이 차종×연식마다 한 줄, 한 캠페인이 문서 여러 건.
ICCU = "Kia is extending the New Vehicle Limited Warranty coverage for the Integrated Charging Control Unit (ICCU) to 15 years / 150,000 miles."
TSB = [
    tsb("11012001", "KIA", "EV6", "2023", "Warranty Program/Extension", "WARRANTY EXTENSION CAMPAIGN: OWNER NOTIFICATION (WTY050) - " + ICCU, doc="WTY050_OWNR", campaign="WTY050"),
    tsb("11012001", "KIA", "EV6", "2024", "Warranty Program/Extension", "same", doc="WTY050_OWNR", campaign="WTY050"),
    tsb("11012002", "KIA", "EV6", "2023", "Warranty Program/Extension", "WARRANTY EXTENSION CAMPAIGN: DEALER PRINCIPAL MEMO (WTY050) - " + ICCU,
        doc="WTY050_DP", campaign="WTY050"),
    tsb("11012003", "KIA", "EV6", "2023", "Warranty Program/Extension", "WARRANTY EXTENSION CAMPAIGN: REIMBURSEMENT FORM (WTY050) - This document is a "
        "Reimbursement Request form that was mailed with the customer letter.", doc="WTY050_REIMB", campaign="WTY050", added="20261021"),
    tsb("11012004", "KIA", "STINGER", "2022", "Warranty Program/Extension", "WARRANTY EXTENSION CAMPAIGN: OWNER NOTIFICATION (WTY046) - Kia is extending "
        "the New Vehicle Limited Warranty coverage for the HVAC blower motor from 5 years / 60,000 miles to 15 years / 180,000 miles.", doc="WTY046_OWNR",
        campaign="WTY046", comp="ELECTRICAL SYSTEM"),
    tsb("11012005", "KIA", "SORENTO", "2026", "Service Campaign", "VOLUNTARY SERVICE CAMPAIGN: OWNER NOTIFICATION (SC380) - replace the trailer hitch module.",
        doc="SC380_OWNR", campaign="SC380"),
    tsb("11012006", "KIA", "SORENTO", "2017", "Service Campaign", "VOLUNTARY SERVICE CAMPAIGN: OWNER RENOTIFICATION (SC330 Flight 301) - replace the "
        "multi-function switch knob.", doc="SC330_OWNR_301", campaign="SC330"),
    tsb("11012007", "GENESIS", "GV80", "2025", "Warranty Program/Extension", "Certain GV80 vehicles may not display the navigation map on the cluster.",
        doc="26-01-084G TSB", campaign="L22G"),
    tsb("11012008", "GENESIS", "GV80", "2025", "Warranty Program/Extension", "Certain GV80 vehicles may not display the navigation map.", doc="26-01-084G DL",
        campaign="L22G"),
    tsb("11012009", "HYUNDAI", "IONIQ 5", "2025", "Warranty Program/Extension", "False battery overtemperature fault caused by water ingress into the high "
        "voltage battery system; update the BMS software.", doc="26-01-082H TSB", campaign="LA42", comp="ENGINE"),
    tsb("11012010", "HYUNDAI", "PALISADE", "2026", "Warranty Program/Extension", "Check Active Air Flap System warning, Engine MIL ON and/or Low Engine Oil "
        "warning due to water ingress at the AAF wiring.", doc="26-01-026H-1 TSB", campaign="LA13", comp="ENGINE"),
    tsb("11012011", "GENESIS", "GV70", "2025", "Service Bulletin/Repair Instructions", "Vehicle may stall at low speed; reprogram the ECM.", doc="26-01-090G"),
    tsb("11012012", "HYUNDAI", "TUCSON", "2025", "Service Bulletin/Repair Instructions", "Radio display software update. Air bubbles on the dashboard "
        "(crash pad) surface.", doc="26-AV-011H"),
    tsb("11012013", "CHEVROLET", "TRAX", "2025", "Service Bulletin/Repair Instructions", "Vehicle may stall; reprogram.", doc="25-NA-123"),
    tsb("11012013", "CHEVROLET", "SILVERADO", "2025", "Service Bulletin/Repair Instructions", "Vehicle may stall; reprogram.", doc="25-NA-123"),
    tsb("11012014", "BUICK", "ENCORE GX", "2022", "Warranty Program/Extension", "Special Coverage. Certain 2022 Encore GX and Trailblazer vehicles may have a "
        "condition that could cause the turbocharger to fail. This special coverage covers the condition for 15 years or 150,000 miles.",
        doc="N242484750-02", campaign="N242484750-02", comp="ENGINE"),
    tsb("11012014", "CHEVROLET", "TRAILBLAZER", "2022", "Warranty Program/Extension", "same", doc="N242484750-02", campaign="N242484750-02", comp="ENGINE"),
    tsb("11012015", "KIA", "EV9", "2025", "Warranty Program / Extension", "Warranty extension for the 12V auxiliary battery doesn\u00e2\u0080\u0099t charge.",
        doc="WTY051_OWNR", campaign="WTY051"),
    tsb("11012016", "FORD", "ESCAPE", "2025", "Service Campaign", "Not ours.", doc="F1"),
    tsb("11011000", "KIA", "K5", "2025", "Service Campaign", "Too old.", added="20260301", doc="SC100_OWNR", campaign="SC100"),
    "short\tline",
]


def tget(lines=None, status=200, seen=None):
    def get(url, headers=None, timeout=None):
        if seen is not None:
            seen.append(url)
        if "2025-2026" in url:
            return R(status, content=tsb_zip(TSB if lines is None else lines), headers={"Last-Modified": "Sat, 31 Oct 2026 10:08:16 GMT"})
        return R(404)
    return get


class Tsbs(unittest.TestCase):
    def test_campaign_groups_tiers_and_links(self):
        doc, check = tb.collect(NOW, None, get=tget())
        self.assertEqual((check["status"], check["rows"], check["campaigns"], check["new"]), ("ok", 15, 12, 0))
        by = {x["id"]: x for x in doc["items"]}
        self.assertEqual(sorted(by), ["GM:N242484750-02", "GM:doc:25-NA-123", "HMA:L22G", "HMA:LA13", "HMA:LA42", "HMA:doc:26-01-090G", "HMA:doc:26-AV-011H",
                                      "KIA:SC330", "KIA:SC380", "KIA:WTY046", "KIA:WTY050", "KIA:WTY051"])
        self.assertNotIn("KIA:SC100", by)   # 120일 밖
        iccu = by["KIA:WTY050"]
        self.assertEqual((iccu["tier"], iccu["kindName"], iccu["docCount"], iccu["ids"]), ("B", "보증 연장", 3, ["11012001", "11012002", "11012003"]))   # 11-12: 동력계통 보증 연장 A→B
        self.assertEqual((iccu["doc"], iccu["added"], iccu["lastAdded"]), ("WTY050_DP", "2026-10-20", "2026-10-21"))   # 환급 양식 말고 가장 긴 통지문 요약
        self.assertEqual(iccu["models"], [{"model": "EV6", "years": ["2023", "2024"]}])
        self.assertEqual(iccu["url"], "https://static.nhtsa.gov/odi/tsbs/2026/MC-11012002-0001.pdf")
        self.assertEqual((by["KIA:WTY046"]["tier"], by["KIA:WTY046"]["kindName"]), ("C", "보증 연장"))   # 공조 송풍 모터는 동력계통 아님 — 11-12: 그 밖 보증 연장 B→C
        self.assertEqual((by["KIA:SC380"]["tier"], by["KIA:SC380"]["kindName"]), ("C", "서비스 캠페인"))   # 11-12: 서비스 캠페인 B→C
        self.assertEqual((by["KIA:SC330"]["tier"], by["KIA:SC330"].get("renotice")), ("C", True))      # 지난 캠페인 재통지
        self.assertEqual((by["HMA:L22G"]["tier"], by["HMA:L22G"]["docCount"], by["HMA:L22G"]["brands"]), ("C", 2, ["제네시스"]))
        self.assertEqual((by["HMA:LA42"]["tier"], by["HMA:LA42"]["kindName"]), ("C", "보증 프로그램·캠페인"))    # 고전압 배터리 침수 캠페인(보증 연장 문구 없음) — 11-12: 보증 프로그램 캠페인 B→C
        self.assertEqual(by["HMA:LA13"]["tier"], "C")    # 분류 칸 'ENGINE'만으로는 안 올림
        self.assertEqual((by["HMA:doc:26-01-090G"]["tier"], by["HMA:doc:26-01-090G"]["kindName"]), ("B", "서비스 공지(수리 지침)"))   # 캠페인 아닌 서비스 공지의 시동 꺼짐 — 그대로 B
        self.assertEqual(by["HMA:doc:26-AV-011H"]["tier"], "C")
        self.assertEqual((by["GM:doc:25-NA-123"]["tier"], by["GM:doc:25-NA-123"]["otherRows"]), ("C", 1))   # GM 공통 통신
        gm = by["GM:N242484750-02"]
        self.assertEqual((gm["tier"], gm["companies"], gm["modelCount"]), ("B", ["한국GM"], 2))           # 한국 생산 차종만의 터보 특별 보증 — 11-12: A→B(11-09 기자가 킬한 유형)
        ev9 = by["KIA:WTY051"]
        self.assertEqual((ev9["type"], ev9["tier"]), ("WARRANTY PROGRAM/EXTENSION", "C"))   # 띄어쓴 종류 이름도 같게, 12V 보조 배터리는 동력계통 아님 — 11-12: B→C
        self.assertIn("doesn\u2019t", ev9["summary"])
        self.assertTrue(all(not x["isNew"] for x in doc["items"]))

    def test_new_campaigns_after_baseline_not_new_documents(self):
        first, _ = tb.collect(NOW, None, get=tget())
        more = TSB + [tsb("11012100", "KIA", "TELLURIDE", "2026", "Warranty Program/Extension", "WARRANTY EXTENSION CAMPAIGN (WTY052): Kia is extending the "
                          "warranty for engine damage caused by connecting rod bearing wear.", added="20261027", doc="WTY052_OWNR", campaign="WTY052"),
                      tsb("11012101", "KIA", "EV6", "2023", "Warranty Program/Extension", "WARRANTY EXTENSION CAMPAIGN: QUESTION AND ANSWER (WTY050)",
                          added="20261027", doc="WTY050_QA", campaign="WTY050")]
        second, check = tb.collect(NOW + dt.timedelta(days=1), first, get=tget(more))
        new = [x["id"] for x in second["items"] if x["isNew"]]
        self.assertEqual((new, check["new"]), (["KIA:WTY052"], 1))            # 이미 본 캠페인의 새 문서(Q&A)는 신규 아님
        tel = next(x for x in second["items"] if x["id"] == "KIA:WTY052")
        self.assertEqual(tel["tier"], "B")   # 엔진 손상 보증 연장 — 11-12: A→B
        self.assertFalse([x["id"] for x in second["items"] if x["tier"] == "A"])   # 제조사 통신에 A는 없다
        iccu = next(x for x in second["items"] if x["id"] == "KIA:WTY050")
        self.assertEqual((iccu["docCount"], iccu["firstSeen"]), (4, next(x for x in first["items"] if x["id"] == "KIA:WTY050")["firstSeen"]))
        self.assertEqual(second["baselineSince"], first["baselineSince"])
        down, dcheck = tb.collect(NOW + dt.timedelta(days=2), second, get=tget(status=503))
        self.assertEqual((dcheck["status"], len(down["items"]), down["stale"]), ("failed", len(second["items"]), True))
        self.assertFalse(any(x["isNew"] for x in down["items"]))

    def test_first_result_with_one_item_per_document_migrates_without_new_flags(self):
        # 11-01 첫 운영 결과는 문서 한 건씩(id=NHTSA ID, seen=NHTSA ID) — 묶음으로 바뀌어도 이미 본 문서의 캠페인은 신규가 아니고 처음 본 날을 잇는다
        legacy = {"baselineSince": "2026-11-01T12:36:00+09:00", "seen": [f"110120{i:02d}" for i in range(1, 16)],
                  "items": [{"id": "11012001", "firstSeen": "2026-11-01T12:36:00+09:00", "added": "2026-10-20"}]}
        doc, check = tb.collect(NOW + dt.timedelta(days=4), legacy, get=tget())
        self.assertEqual(check["new"], 0)
        self.assertFalse(any(not x.get("ids") for x in doc["items"]))
        self.assertEqual(next(x for x in doc["items"] if x["id"] == "KIA:WTY050")["firstSeen"], "2026-11-01T12:36:00+09:00")

    def test_ota_notice_sharing_a_campaign_code_joins_that_campaign_12_12(self):
        # 12-12 운영: 기아 EV6 PI2605(8월 TSB)와 11월 OTA 공지(캠페인 칸 'PI2605/PI2606')가 두 건으로 떴다
        bms = [tsb("11036781", "KIA", "EV6", "2025", "Service Bulletin/Repair Instructions", "TECHNICAL SERVICE BULLETIN: PRODUCT IMPROVEMENT CAMPAIGN: "
                   "BMU LOGIC IMPROVEMENT (PI2605) - BMS software update for moisture intrusion into the high-voltage battery.", added="20260828",
                   doc="PI2605_TSB", campaign="PI2605")]
        ota = [tsb("11040228", "KIA", "EV6", "2026", "Over the Air", "RELEASE NOTES: OVER-THE-AIR: PRODUCT IMPROVEMENT CAMPAIGN: BMS and Advance 12V Battery "
                   "Diagnosis OTA Software Update (PI2605/PI2606)", added="20261124", doc="OTA_PI2605_PI2606_RELEASE", campaign="PI2605/PI2606")]
        first, _ = tb.collect(NOW, None, get=tget(TSB + bms))
        self.assertIn("KIA:PI2605", {x["id"] for x in first["items"]})
        # 옛 실행이 따로 담아 둔 'PI2605/PI2606' 묶음도 합쳐지면 사라진다
        stale = dict(first, items=first["items"] + [{"id": "KIA:PI2605/PI2606", "ids": ["11040228"], "added": "2026-11-24", "lastAdded": "2026-11-24",
                                                     "firstSeen": "2026-11-30T09:00:00+09:00"}])
        second, check = tb.collect(NOW + dt.timedelta(days=40), stale, get=tget(TSB + bms + ota))
        ids = [x["id"] for x in second["items"] if "PI2605" in x["id"]]
        self.assertEqual(ids, ["KIA:PI2605"])
        pi = next(x for x in second["items"] if x["id"] == "KIA:PI2605")
        self.assertEqual((pi["docCount"], pi["ids"], pi["isNew"]), (2, ["11036781", "11040228"], False))
        self.assertEqual(pi["firstSeen"], next(x for x in first["items"] if x["id"] == "KIA:PI2605")["firstSeen"])
        self.assertEqual(tb.campaign_codes("pi2605 / PI2606"), ["PI2605", "PI2606"])

    def test_kia_product_improvement_campaign_bulletin_is_a_campaign_12_19(self):
        # 12-19 운영: 기아 EV9 PI2604(3열 안전띠)·EV6 PI2606이 NHTSA 종류 '서비스 공지'라 서비스 공지 B로 떴다 — 캠페인이다(11-12 결정대로 C)
        pi = [tsb("11038746", "KIA", "EV9", "2025", "Service Bulletin/Repair Instructions", "TECHNICAL SERVICE BULLETIN: PRODUCT IMPROVEMENT CAMPAIGN: "
                  "3RD ROW SEAT BELT REPLACEMENT (PI2604) - replace both third-row seat belt retractor assemblies.", doc="PI2604_TSB", campaign="PI2604"),
              tsb("11038747", "KIA", "EV9", "2025", "Service Bulletin/Repair Instructions", "PRODUCT IMPROVEMENT CAMPAIGN: OWNER NOTIFICATION (PI2604) - "
                  "seat belt retractor.", doc="PI2604_OWNR", campaign="PI2604"),
              # 캠페인 번호가 있어도 요약이 캠페인 이름으로 시작하지 않는 수리 지침은 그대로(안전 낱말이면 B)
              tsb("11036630", "KIA", "TELLURIDE", "2027", "Service Bulletin/Repair Instructions", "TECHNICAL SERVICE BULLETIN: ELECTRIC OIL PUMP "
                  "REPLACEMENT (CA2604) - may enter into a reduced power mode with the transaxle in 5th gear.", doc="TSB_TRA117", campaign="CA2604"),
              # 본문 중간에 캠페인을 언급만 한 서비스 공지도 그대로
              tsb("11036631", "HYUNDAI", "TUCSON", "2025", "Service Bulletin/Repair Instructions", "Engine may stall at idle. Confirm that "
                  "Service Campaign 9C7 has been completed before diagnosis.", doc="26-EM-001H")]
        doc, _ = tb.collect(NOW, None, get=tget(pi))
        by = {x["id"]: x for x in doc["items"]}
        self.assertEqual((by["KIA:PI2604"]["tier"], by["KIA:PI2604"]["kindName"], by["KIA:PI2604"]["docCount"]), ("C", "서비스 캠페인", 2))
        self.assertEqual((by["KIA:CA2604"]["tier"], by["KIA:CA2604"]["kindName"]), ("B", "서비스 공지(수리 지침)"))
        self.assertEqual(by["HMA:doc:26-EM-001H"]["tier"], "B")

    def test_spans_and_missing_files(self):
        self.assertEqual(tb.spans(NOW), ["2025-2026", "2026-2027"])
        self.assertEqual(tb.spans(dt.datetime(2027, 3, 1, tzinfo=KST)), ["2026-2027", "2027-2028", "2025-2027"])
        _, check = tb.collect(NOW, None, get=lambda url, headers=None, timeout=None: R(404))
        self.assertEqual(check["status"], "failed")

    def test_run_carries_tsbs(self):
        doc = w.run(now=NOW, previous=None, get=fake(), sleep=lambda s: None)
        self.assertEqual(next(c for c in doc["checks"] if c["source"] == "NHTSA 제조사 통신(TSB)")["status"], "ok")
        self.assertEqual(len(doc["tsbs"]["items"]), 12)


if __name__ == "__main__":
    unittest.main()


class TsbRuleTextTest(unittest.TestCase):
    def test_rule_names_powertrain_words_that_make_service_bulletin_b_12_24(self):
        # 12-24 화면: 엔진 오일 소모 TSB(26-EM-015H 등)가 B인데 규칙 줄은 안전 낱말(화재·시동 꺼짐·에어백…)만 적어 왜 B인지 안 보였다
        text = "Certain vehicles equipped with internal combustion engines may exhibit higher-than-expected engine oil consumption."
        self.assertEqual(tb.tier_of(text, {"Service Bulletin/Repair Instructions"}, {"현대차"}, 0), "B")
        self.assertIn("엔진 오일 소모", tb.RULES[1])
        self.assertIn("동력계통 낱말이 든 통신은 B", tb.RULES[1])
