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


# 2026년 반기보고서 원문 표 꼴(12-04 dart_find_text, LG화학 20260814002655): '1. 개인별 보수지급금액 | (단위 : 백만원, 주) | 이름 | 사업연도 | 직위 |
# 보수총액 | …시장가치** | 신학철 | 당기 | 고문 | 2,824 | - | … | 전기 | 부회장 | 1,887 | …'. 김동춘·성 김 줄과 비고 글은 시험용으로 지어 넣었다
HEAD26 = ("1. 개인별 보수지급금액 | (단위 : 백만원, 주) | 이름 | 사업연도 | 직위 | 보수총액 | 보수총액 중주식기준보상 지급액 | "
          "보수총액에포함되지않는 보수(잔액기준) | 비고 | 종류 | 수량 | 금액 | 주식매수선택권 | 그 외주식기준 보상 | 행사가능수량 | 행사불가수량 | "
          "행사가격 | 잔여금액* | 미지급수량 | 시장가치** | ")
DOC26 = ("나. 이사ㆍ감사 전체의 보수현황 | (단위 : 백만원) | 인원수 | 보수총액 | 시장가치** | 당기 | 8 | 3,892 | 487 | - | "
         + HEAD26 + "신학철 | 당기 | 고문 | 2,824 | - | - | - | 퇴직금 포함 | 전기 | 부회장 | 1,887 | - | - | 전전기 | 부회장 | 2,300 | - | 고문 위촉 | "
         "김동춘 | 당기 | 대표이사 | 1,200 | - | 전기 | 사장 | 900 | - | 2. 산정기준 및 방법 | (단위 : 백만원) | 사업연도 | 이름 | 보수의 종류 | "
         "총액 | 당기(2026년 반기) | 신학철 | 근로소득 | 급여 | 357 | "
         + HEAD26 + "신학철 | 당기 | 고문 | 2,943 | - | 전기 | 부회장 | 1,887 | - | 성 김 | 당기 | 전)사장 | 610 | - | "
         "2. 산정기준 및 방법 | 당기(2026년 반기) | 성 김 | 근로소득 | 급여 | 300 |")


class Doc2026(unittest.TestCase):
    def test_doc_table_current_rows_only(self):
        for text in (DOC26, DOC26.replace(" | ", " ")):    # 수집기의 원문 글(plain)은 칸 사이에 '|'가 없다
            rows = ep.doc_people(text)
            self.assertEqual([(r["nm"], r["ofcps"], r["amount"]) for r in rows],
                             [("신학철", "고문", 2_824_000_000), ("김동춘", "대표이사", 1_200_000_000),
                              ("신학철", "고문", 2_943_000_000), ("성 김", "전)사장", 610_000_000)])
        merged = ep.people([("원문 표(당기)", ep.doc_people(DOC26))])
        self.assertEqual([(p["name"], p["amount"]) for p in merged], [("신학철", 2_943_000_000), ("김동춘", 1_200_000_000), ("성 김", 610_000_000)])

    def test_people_merges_same_name_different_position(self):
        rows = ep.people([("상위 5인", [{"nm": "정의선", "ofcps": "회장", "mendng_totamt": "2,250,000,000"}]),
                          ("이사·감사 5억 이상", [{"nm": "정의선", "ofcps": "대표이사", "mendng_totamt": "2,250,000,000"}])])
        self.assertEqual(rows, [{"name": "정의선", "position": "회장·대표이사", "amount": 2_250_000_000, "table": "상위 5인"}])

    def test_people_names_with_line_breaks_are_one_line(self):
        rows = ep.people([("상위 5인", [{"nm": "무뇨스 바르셀로\n호세 안토니오", "ofcps": "대표이사\r\n사장",
                                        "mendng_totamt": "1,500,000,000"}]),
                          ("이사·감사 5억 이상", [{"nm": "무뇨스 바르셀로 호세  안토니오", "ofcps": "대표이사 사장",
                                              "mendng_totamt": "1,500,000,000"}])])
        self.assertEqual(rows, [{"name": "무뇨스 바르셀로 호세 안토니오", "position": "대표이사 사장",
                                 "amount": 1_500_000_000, "table": "상위 5인"}])

    def test_api_empty_reads_report_table_and_caches(self):
        def get(url, params=None, **kw):
            name = url.rsplit("/", 1)[-1]
            if name == "list.json":
                self.assertEqual((params["pblntf_ty"], params["bgn_de"]), ("A", "20260701"))
                return ok([{"rcept_no": "20260814002655", "report_nm": "반기보고서 (2026.06)"},
                           {"rcept_no": "20260901000001", "report_nm": "[기재정정]반기보고서 (2026.06)"},
                           {"rcept_no": "20251114000001", "report_nm": "분기보고서 (2025.09)"}])
            if name in ("indvdlByPay.json", "hmvAuditIndvdlBySttus.json") and params["bsns_year"] == "2026":
                return NONE                       # 2026년 반기: API 자료 없음(12-04 운영 35곳 모두)
            if name == "indvdlByPay.json":
                return ok([{"nm": "신학철", "ofcps": "부회장", "mendng_totamt": "1,500,000,000"}, {"nm": "차동석", "ofcps": "사장", "mendng_totamt": "800,000,000"}])
            return DATA.get((name, params["bsns_year"]), NONE)
        read = []

        def documents(_get, _key, rcept):
            read.append(rcept)
            return [DOC26]
        doc = ep.build("k", year=2026, report="11012", get=get, sleep=lambda s: None, codes=[("화학", "LG화학", "00356361")], documents=documents)
        c = doc["companies"][0]
        self.assertEqual(read, ["20260901000001"])       # 정정본(가장 늦은 접수)
        self.assertEqual(c["current"]["tablesRead"], ["원문 표(당기)"])
        self.assertEqual([p["name"] for p in c["diff"]["new"]], ["김동춘", "성 김"])
        self.assertEqual([p["name"] for p in c["diff"]["gone"]], ["차동석"])
        self.assertEqual([(p["name"], p["pct"]) for p in c["diff"]["bigChange"]], [("신학철", 96.2)])
        self.assertEqual(c["url"], "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260901000001")
        # 다음 실행: 같은 접수번호면 원문을 다시 받지 않는다
        doc2 = ep.build("k", year=2026, report="11012", get=get, sleep=lambda s: None, codes=[("화학", "LG화학", "00356361")],
                        documents=documents, previous=doc)
        self.assertEqual(read, ["20260901000001"])
        self.assertEqual([p["name"] for p in doc2["companies"][0]["current"]["people"]], ["신학철", "김동춘", "성 김"])

    def test_none_stated_in_report(self):
        # 12-04 둘째 실행: 현대위아 반기보고서는 '라. 보수지급금액 5억원 이상 보수현황 | 당반기 중 개인별 보수로 5억원 이상을 지급받은 이사는 없습니다.'
        text = ("라. 보수지급금액 5억원 이상 보수현황 | 당반기 중 개인별 보수로 5억원 이상을 지급받은 이사는 없습니다. | (단위 : 백만원, 천주) | 이름 | "
                "사업연도 | 직위 | 보수총액 | 보수총액 중주식기준보상 지급액 | 마. 산정기준 및 방법")
        self.assertEqual(ep.doc_people(text), [])
        self.assertTrue(ep.doc_none(text))
        self.assertFalse(ep.doc_none(DOC26))
        self.assertTrue(ep.doc_none("라. 보수지급금액 5억원 이상 보수현황 | - 해당사항 없음 |"))
        # 12-04 넷째 실행에서 본 실제 문구(HD현대일렉트릭 20260814003228, KG스틸 20260814004122)
        self.assertTrue(ep.doc_none("※ 해당사항 없음 2. 산정기준 및 방법※ 2026년 공시대상기간동안 5억원 이상 보수를 지급받은 인원은 없습니다. |"))
        self.assertTrue(ep.doc_none("1. 개인별 보수지급금액- 당사는 개인별 보수가 5억원 이상에 해당하는 이사. 감사가 없습니다. | (단위 : 원, 주)"))
        self.assertTrue(ep.doc_none("1. 개인별 보수지급금액- 당사는 개인별 보수가 5억원 이상에 해당하는 개인이 없습니다. |"))
        self.assertFalse(ep.doc_none("주식매수선택권 행사가격이 5억원 이상인 경우는 없습니다"))   # 이사·임원 말이 없으면 '없음'으로 보지 않는다

        def get(url, params=None, **kw):
            if url.endswith("list.json"):
                return ok([{"rcept_no": "20260814002618", "report_nm": "반기보고서 (2026.06)"}])
            if params["bsns_year"] == "2026" and ("Pay" in url or "Indvdl" in url):
                return NONE
            return DATA.get((url.rsplit("/", 1)[-1], params["bsns_year"]), NONE)
        read = []

        def documents(_get, _key, rcept):
            read.append(rcept)
            return [text]
        doc = ep.build("k", year=2026, report="11012", get=get, sleep=lambda s: None, codes=[("자동차", "현대위아", "1")], documents=documents)
        c = doc["companies"][0]
        self.assertTrue(c["current"]["noneStated"])
        self.assertEqual((c["current"]["tablesRead"], c["current"]["people"]), (["원문 표(당기)"], []))
        self.assertEqual([p["name"] for p in c["diff"]["gone"]], ["갑", "을", "정"])
        self.assertEqual(doc["leads"], [])
        doc2 = ep.build("k", year=2026, report="11012", get=get, sleep=lambda s: None, codes=[("자동차", "현대위아", "1")], documents=documents, previous=doc)
        self.assertEqual(read, ["20260814002618"])           # 다음 실행은 저장된 '없음'을 쓴다
        self.assertTrue(doc2["companies"][0]["current"]["noneStated"])

    def test_empty_table_is_not_none_stated(self):
        # 12-04 다섯째 실행: 동국제강 20260814001702 — 표는 있고 당기 줄이 '-'뿐, '없다'는 문장은 없음
        text = (HEAD26.replace("1. 개인별", "가. 개인별") + "당기 | - | - | - | - | - | - | 전기 | - | - | - | 전전기 | - | - | - | "
                "(*) 잔여금액 = 각 사업연도말 및 공시서류작성기준일 개인별 보수가 5억원 이상인 이사ㆍ감사를 대상으로 … | 2. 산정기준 및 방법")
        self.assertEqual(ep.doc_people(text), [])
        self.assertFalse(ep.doc_none(text))
        self.assertTrue(ep.doc_empty_table(text))
        self.assertFalse(ep.doc_empty_table(DOC26))

        def get(url, params=None, **kw):
            if url.endswith("list.json"):
                return ok([{"rcept_no": "20260814001702", "report_nm": "반기보고서 (2026.06)"}])
            if params["bsns_year"] == "2026" and ("Pay" in url or "Indvdl" in url):
                return NONE
            return DATA.get((url.rsplit("/", 1)[-1], params["bsns_year"]), NONE)
        doc = ep.build("k", year=2026, report="11012", get=get, sleep=lambda s: None, codes=[("철강", "동국제강", "1")], documents=lambda *_: [text])
        cur = doc["companies"][0]["current"]
        self.assertTrue(cur["emptyTable"])
        self.assertNotIn("noneStated", cur)
        self.assertEqual(cur["tablesRead"], ["원문 표(당기)"])

    def test_table_unreadable_is_recorded(self):
        def get(url, params=None, **kw):
            if url.endswith("list.json"):
                return ok([{"rcept_no": "20260814000222", "report_nm": "반기보고서 (2026.06)"}])
            if params["bsns_year"] == "2026" and "Pay" in url or "Indvdl" in url:
                return NONE
            return DATA.get((url.rsplit("/", 1)[-1], params["bsns_year"]), NONE)
        doc = ep.build("k", year=2026, report="11012", get=get, sleep=lambda s: None, codes=[("화학", "X", "1")],
                       documents=lambda *_: ["표 없음"])
        cur = doc["companies"][0]["current"]
        self.assertEqual(cur["tablesRead"], [])
        self.assertIn("원문 표 '개인별 보수지급금액' 당기 줄 못 읽음", cur["errors"])
        self.assertEqual(doc["leads"], [])

if __name__ == "__main__":
    unittest.main()
