import datetime as dt
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import rating_history as rh  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 5, 21, 0, tzinfo=KST)

# 12-05 dart_find_text로 본 실제 표 꼴: LG화학 반기 20260814002655(앞 4줄은 원문 그대로, 뒤 줄은 시험용),
# 롯데케미칼 사업보고서 20260312001296('2023. 2. 16. | 회사채 | AA+/N | 한국신용평가(AAA ~ D) | 본평가' — 앞 2줄 원문, 뒤는 시험용)
LG = ("사. 신용평가에 관한 사항 평가일 | 평가대상 등 | 평가대상의신용등급 | 평가회사(신용평가등급범위) | 평가구분 | "
      "2026.06.23 | 회사채 | AA+ | NICE신용평가 | 정기평가 | 2026.06.18 | 회사채 | AA | 한국기업평가 | 정기평가 | "
      "2026.04.23 | 회사채 | AA+ | 한국신용평가 | 정기평가 | 2026.03.05 | 회사채 | BBB0 | S&P (미국) | 정기평가 | "
      "2025.11.20 | 회사채 | AA+ | 한국기업평가 | 수시평가 | 2025.06.10 | 기업어음 | A1 | 한국기업평가 | 정기평가 | 2026.06.18 | 기업어음 | A1 | 한국기업평가 | 정기평가 | "
      "아. 주식의 총수 등")
LOTTE = ("(7) 신용평가에 관한 사항 평가일 | 평가대상 유가증권 등 | 평가대상 유가증권의 신용등급 | 평가회사 (신용평가등급범위) | 평가구분 | "
         "2023. 2. 16. | 회사채 | AA+/N | 한국신용평가(AAA ~ D) | 본평가 | 2023. 2. 17. | 회사채 | AA+/N | 한국기업평가(AAA ~ D) | 본평가 | "
         "2023. 6. 19. | 회사채 | AA/S | 한국신용평가(AAA ~ D) | 수시평가 | 2024. 12. 20. | 회사채 | AA-(부정적) | 한국신용평가(AAA ~ D) | 수시평가 | ")


class Parse(unittest.TestCase):
    def test_rows_both_formats_plain_and_pipes(self):
        for text in (LG, LG.replace(" | ", " ")):
            rows = rh.parse_rows(text)
            self.assertEqual([(r["date"], r["cat"], r["grade"], r["agency"], r["kind"]) for r in rows[:4]],
                             [("2026-06-23", "회사채", "AA+", "NICE", "정기평가"), ("2026-06-18", "회사채", "AA", "한기평", "정기평가"),
                              ("2026-04-23", "회사채", "AA+", "한신평", "정기평가"), ("2026-03-05", "회사채", "BBB", "S&P", "정기평가")])
            self.assertEqual(rows[5]["cat"], "단기")
        rows = rh.parse_rows(LOTTE.replace(" | ", " "))
        self.assertEqual([(r["date"], r["grade"], r["outlook"], r["agency"], r["kind"]) for r in rows],
                         [("2023-02-16", "AA+", "부정적", "한신평", "본평가"), ("2023-02-17", "AA+", "부정적", "한기평", "본평가"),
                          ("2023-06-19", "AA", "안정적", "한신평", "수시평가"), ("2024-12-20", "AA-", "부정적", "한신평", "수시평가")])
        self.assertIsNone(rh.parse_rows("표 없음"))

    def test_changes_and_latest(self):
        ch = rh.changes_of(rh.parse_rows(LOTTE))
        self.assertEqual([(c["date"], c["agency"], c["from"], c["to"], c["dir"], c["kind"]) for c in ch],
                         [("2024-12-20", "한신평", "AA(안정적)", "AA-(부정적)", "down", "수시평가"),
                          ("2023-06-19", "한신평", "AA+(부정적)", "AA(안정적)", "down", "수시평가")])
        ch = rh.changes_of(rh.parse_rows(LG))
        self.assertEqual([(c["date"], c["agency"], c["from"], c["to"], c["dir"]) for c in ch], [("2026-06-18", "한기평", "AA+", "AA", "down")])
        last = rh.latest_of(rh.parse_rows(LG))
        self.assertEqual({k: v["grade"] for k, v in last["회사채"].items()}, {"NICE": "AA+", "한기평": "AA", "한신평": "AA+", "S&P": "BBB"})
        self.assertEqual(last["단기"]["한기평"]["grade"], "A1")


class Resp:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


class Build(unittest.TestCase):
    def test_newest_report_with_table_cache_and_failures(self):
        lists = {"1": [{"rcept_no": "20261113000001", "report_nm": "분기보고서 (2026.09)"}, {"rcept_no": "20260814000001", "report_nm": "반기보고서 (2026.06)"},
                       {"rcept_no": "20260814800001", "report_nm": "기업설명회(IR)개최"}],
                 "2": [{"rcept_no": "20260814000002", "report_nm": "반기보고서 (2026.06)"}]}

        def get(url, params=None, **kw):
            if params["corp_code"] == "3":
                raise OSError("x")
            return Resp({"status": "000", "list": lists[params["corp_code"]]})
        texts = {"20260814000001": LG, "20260814000002": LOTTE}
        read = []

        def documents(_g, _k, rcept):
            read.append(rcept)
            return [texts[rcept]]
        h = rh.build_history("k", codes={"LG화학": "1", "롯데케미칼": "2", "X": "3"}, get=get, documents=documents, plain=lambda t: t, now=NOW,
                             sleep=lambda *_: None)
        self.assertEqual(read, ["20260814000001", "20260814000002"])   # 분기보고서는 열지 않는다(12-05: 3분기 둘 다 표 없음)
        lg = h["companies"]["LG화학"]
        self.assertEqual((lg["rcept"], lg["noTable"]), ("20260814000001", []))
        self.assertEqual(h["companies"]["롯데케미칼"]["changes"][0]["to"], "AA-(부정적)")
        self.assertEqual(h["checks"][0]["failed"], ["X(OSError)"])
        # 다음 실행: 같은 접수번호·같은 파서면 원문을 다시 열지 않고, 표 없던 분기보고서도 다시 안 연다
        read.clear()
        h2 = rh.build_history("k", codes={"LG화학": "1", "롯데케미칼": "2"}, get=get, documents=documents, plain=lambda t: t, now=NOW,
                              previous=h, sleep=lambda *_: None)
        self.assertEqual(read, [])
        self.assertEqual(h2["companies"]["LG화학"]["rcept"], "20260814000001")

    def test_falls_back_to_older_report_and_remembers_no_table(self):
        def get(url, params=None, **kw):
            return Resp({"status": "000", "list": [{"rcept_no": "20260814000003", "report_nm": "반기보고서 (2026.06)"},
                                                   {"rcept_no": "20260313000003", "report_nm": "사업보고서 (2025.12)"}]})
        texts = {"20260814000003": "반기 — 표 없음", "20260313000003": LOTTE}
        h = rh.build_history("k", codes={"롯데케미칼": "2"}, get=get, documents=lambda _g, _k, r: [texts[r]], plain=lambda t: t, now=NOW,
                             sleep=lambda *_: None)
        x = h["companies"]["롯데케미칼"]
        self.assertEqual((x["rcept"], x["noTable"]), ("20260313000003", ["20260814000003"]))

    def test_slow_document_and_total_deadline(self):
        # 12-05 첫 수동 실행이 원문 받다 25분 제한에 걸림 — 원문 하나는 DOC_SECONDS, 전체는 TOTAL_SECONDS
        def get(url, params=None, **kw):
            return Resp({"status": "000", "list": [{"rcept_no": f"2026081400000{params['corp_code']}", "report_nm": "반기보고서 (2026.06)"}]})
        old = rh.DOC_SECONDS
        rh.DOC_SECONDS = 1

        def documents(_g, _k, rcept):
            if rcept.endswith("1"):
                time.sleep(3)          # 느린 원문 → 1초에 끊김
            return [LG]
        try:
            h = rh.build_history("k", codes={"A": "1", "B": "2"}, get=get, documents=documents, plain=lambda t: t, now=NOW, sleep=lambda *_: None)
        finally:
            rh.DOC_SECONDS = old
        self.assertEqual(h["checks"][1]["failed"], ["A(시간 초과)"])
        self.assertEqual(h["companies"]["B"]["rcept"], "20260814000002")
        ticks = iter([0, 0, rh.TOTAL_SECONDS + 1, rh.TOTAL_SECONDS + 2])
        h = rh.build_history("k", codes={"A": "1", "B": "2"}, get=get, documents=lambda *_: [LG], plain=lambda t: t, now=NOW, sleep=lambda *_: None,
                             clock=lambda: next(ticks))
        self.assertEqual(h["checks"][1]["pending"], ["B"])
        self.assertIn("A", h["companies"])

    def test_section_without_readable_rows_is_not_no_table(self):
        def get(url, params=None, **kw):
            return Resp({"status": "000", "list": [{"rcept_no": "20260814000004", "report_nm": "반기보고서 (2026.06)"}]})
        odd = "다. 신용평가에 관한 사항 당사는 최근 3년간 신용평가를 받은 사실이 있으며 내역은 별첨과 같습니다."
        h = rh.build_history("k", codes={"X": "4"}, get=get, documents=lambda *_: [odd], plain=lambda t: t, now=NOW, sleep=lambda *_: None)
        x = h["companies"]["X"]
        self.assertEqual((x["rows"], x["note"]), ([], "표는 있는데 줄을 못 읽음 — 원문 확인"))
        self.assertTrue(x["unparsed"].startswith("당사는 최근 3년간"))

    def test_budget_pending_keeps_previous(self):
        def get(url, params=None, **kw):
            return Resp({"status": "000", "list": [{"rcept_no": "20260814000009", "report_nm": "반기보고서 (2026.06)"}]})
        old = rh.DOC_BUDGET
        rh.DOC_BUDGET = 0
        try:
            prev = {"companies": {"LG화학": {"rcept": "20260313000001", "parser": rh.PARSER, "rows": [], "changes": [], "latest": {}}}}
            h = rh.build_history("k", codes={"LG화학": "1"}, get=get, documents=lambda *_: [LG], plain=lambda t: t, now=NOW, previous=prev,
                                 sleep=lambda *_: None)
        finally:
            rh.DOC_BUDGET = old
        self.assertEqual(h["companies"]["LG화학"]["rcept"], "20260313000001")
        self.assertEqual(h["checks"][1]["pending"], ["LG화학"])
        self.assertEqual(h["checks"][1]["status"], "partial")


if __name__ == "__main__":
    unittest.main()
