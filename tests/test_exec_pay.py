import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import exec_pay as ep  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))


class Resp:
    status_code = 200

    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        return None

    def json(self):
        return self.body


def ok(rows):
    return Resp({"status": "000", "list": rows})


NONE = Resp({"status": "013", "message": "조회된 데이타가 없습니다."})

# 칸 이름은 OpenDART 개발 안내(공개 구현 swagger로 확인): nm·ofcps·mendng_totamt / se·nmpr·fyer_salary_totamt·jan_salary_am / fo_bbm·sexdstn·sm
DATA = {
    ("indvdlByPay.json", "2026"): ok([{"rcept_no": "20260814000111", "nm": "갑", "ofcps": "대표이사", "mendng_totamt": "2,400,000,000"},
                                      {"rcept_no": "20260814000111", "nm": "을", "ofcps": "사장", "mendng_totamt": "700,000,000"},
                                      {"rcept_no": "20260814000111", "nm": "병", "ofcps": "부사장", "mendng_totamt": "520,000,000"}]),
    ("hmvAuditIndvdlBySttus.json", "2026"): ok([{"nm": "갑", "ofcps": "대표이사", "mendng_totamt": "2,400,000,000"}]),
    ("unrstExctvMendngSttus.json", "2026"): ok([{"se": "미등기임원", "nmpr": "120", "fyer_salary_totamt": "36,000,000,000", "jan_salary_am": "300,000,000"}]),
    ("empSttus.json", "2026"): ok([{"fo_bbm": "합계", "sexdstn": "합계", "sm": "10,000", "fyer_salary_totamt": "500,000,000,000"}]),
    ("indvdlByPay.json", "2025"): ok([{"nm": "갑", "ofcps": "대표이사", "mendng_totamt": "1,200,000,000"},
                                      {"nm": "정", "ofcps": "부사장", "mendng_totamt": "600,000,000"},
                                      {"nm": "을", "ofcps": "사장", "mendng_totamt": "650,000,000"}]),
    ("hmvAuditIndvdlBySttus.json", "2025"): ok([]),
    ("unrstExctvMendngSttus.json", "2025"): ok([{"se": "미등기임원", "nmpr": "110", "fyer_salary_totamt": "30,800,000,000", "jan_salary_am": "280,000,000"}]),
    ("empSttus.json", "2025"): ok([{"fo_bbm": "합계", "sexdstn": "합계", "sm": "9,800", "fyer_salary_totamt": "470,400,000,000"}]),
}


def fake_get(fail=None):
    def get(url, params=None, **kw):
        ep_name = url.rsplit("/", 1)[-1]
        if params.get("corp_code") == fail:
            return Resp({"status": "100", "message": "잘못된 요청"})
        if params.get("corp_code") == "nf":
            return NONE
        return DATA.get((ep_name, params["bsns_year"]), NONE)
    return get


class ExecPay(unittest.TestCase):
    def test_target_report_by_season(self):
        self.assertEqual(ep.target(dt.datetime(2026, 12, 4, tzinfo=KST)), (2026, "11012"))
        self.assertEqual(ep.target(dt.datetime(2027, 3, 20, tzinfo=KST)), (2026, "11012"))   # 사업보고서 마감 전엔 반기
        self.assertEqual(ep.target(dt.datetime(2027, 4, 2, tzinfo=KST)), (2026, "11011"))
        self.assertEqual(ep.target(dt.datetime(2026, 8, 14, tzinfo=KST)), (2025, "11011"))

    def test_compare_new_gone_big_change_and_gap(self):
        doc = ep.build("k", year=2026, report="11012", now=dt.datetime(2026, 12, 4, tzinfo=KST), get=fake_get(), sleep=lambda s: None,
                       codes=[("자동차", "현대자동차", "001")])
        c = doc["companies"][0]
        self.assertEqual(c["status"], "filed")
        self.assertEqual([p["name"] for p in c["current"]["people"]], ["갑", "을", "병"])   # 두 표의 같은 사람은 한 번
        d = c["diff"]
        self.assertEqual([p["name"] for p in d["new"]], ["병"])
        self.assertEqual([p["name"] for p in d["gone"]], ["정"])
        self.assertEqual([(p["name"], p["pct"]) for p in d["bigChange"]], [("갑", 100.0)])   # 을 +7.7%는 기준 아래
        self.assertEqual(c["current"]["employees"], {"count": 10000, "avg": 50000000})
        self.assertEqual((d["gap"], d["gapPrior"]), (6.0, 5.8))      # 3억/5천만, 2.8억/4.8천만
        self.assertEqual([(x["kind"], x["name"]) for x in doc["leads"]], [("새로 5억 넘음", "병"), ("보수 크게 바뀜", "갑")])
        self.assertEqual(c["url"], "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260814000111")
        self.assertEqual(doc["period"]["compareTo"], "2025년 반기")

    def test_not_filed_and_failed_are_not_zero(self):
        doc = ep.build("k", year=2026, report="11012", get=fake_get(fail="bad"), sleep=lambda s: None,
                       codes=[("자동차", "미제출", "nf"), ("자동차", "실패", "bad")])
        st = {c["company"]: c["status"] for c in doc["companies"]}
        self.assertEqual(st, {"미제출": "not_filed", "실패": "failed"})
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(doc["leads"], [])

    def test_no_prior_year_means_no_new_or_gone(self):
        data = dict(DATA)
        def get(url, params=None, **kw):
            if params["bsns_year"] == "2025":
                return NONE
            return data.get((url.rsplit("/", 1)[-1], params["bsns_year"]), NONE)
        doc = ep.build("k", year=2026, report="11012", get=get, sleep=lambda s: None, codes=[("자동차", "현대자동차", "001")])
        d = doc["companies"][0]["diff"]
        self.assertNotIn("new", d)          # 전년 표가 없으면 '새로 5억'이라고 하지 않는다
        self.assertEqual(doc["leads"], [])


if __name__ == "__main__":
    unittest.main()
