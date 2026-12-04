import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import bond_ratings as br  # noqa: E402


def meta(text):
    return {k: v for k, v in br.bond_meta(text).items() if k != "basis"}

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 4, 18, 0, tzinfo=KST)

# 표 머리·칸 순서는 12-04 dart_find_text로 본 실제 신고서 꼴(현대제철 20260112000464 '평정사 | 평정등급 | 등급의 정의 | Outlook |
# 한국신용평가(주) | AA0 |', 롯데케미칼 20260722000570 '평 정 사 | … | NICE신용평가㈜ | AAA |')을 따랐고, 나머지 칸 글은 시험용으로 지어 넣었다
NOTES_FIRST = "지금까지 수행한 평가의 결과, 지배기업이 지배하는 법인을 포함한 모든 합산단위에서 추가세액이 발생하지 않는 것으로 평가했습니다. "
UNSECURED = ("다. 평가의 결과 - 본 신용평가등급은 제301-1회 회사채 발행을 위하여 받은 등급입니다. 평정사 | 평정등급 | 등급의 정의 | Outlook | "
             "한국신용평가(주) | AA0 | 원리금 상환가능성이 매우 높지만 상위등급에 비해 다소 열위한 요소가 있음 | 안정적 | "
             "한국기업평가(주) | AA0 | 원리금 상환가능성이 매우 높지만 상위등급에 비해 다소 열위한 요소가 있음 | 부정적 | ")
HISTORY = " I. 회사의 개요 최근 3년간 신용평가 내역 평가일 | 평가대상 | 평가등급 | 평가회사 | 2024.01.05 | 회사채 | AA+ | 한국신용평가 | "
GUARANTEED = ("가. 평정 사유 (주)국민은행, (주)신한은행, (주)하나은행 및 (주)우리은행이 원리금상환에 대한 지급보증을 제공함에 따라 평정 대상 회사채의 "
              "신용도를 은행의 신용도와 동일한 수준으로 평가한 것으로, 동사의 자체적인 신용등급으로 보기는 어려우니 이점 유념하여 주시기 바랍니다. "
              "다. 평가의 결과 - 본 신용평가등급은 제64회 회사채 발행을 위하여 받은 등급입니다. 평 정 사 | 평정등급 | 등급의 정의 | "
              "등급전망(Rating Outlook) | NICE신용평가㈜ | AAA | 원리금 지급확실성이 최고 수준임 | - | ")


class Parse(unittest.TestCase):
    def test_reads_result_table_not_notes_or_history(self):
        text = NOTES_FIRST + UNSECURED + HISTORY
        self.assertEqual(br.ratings_in(text), {"한기평": {"grade": "AA", "outlook": "부정적"}, "한신평": {"grade": "AA", "outlook": "안정적"}})
        self.assertEqual(meta(text), {"guaranteed": False, "series": "301-1"})
        # 수집기의 원문 글(plain)은 표 칸 사이에 '|'가 없다 — 칸 구분 없이도 같게 읽는다
        flat = text.replace(" | ", " ")
        self.assertEqual(br.ratings_in(flat), br.ratings_in(text))
        self.assertEqual(meta(GUARANTEED.replace(" | ", " ")), {"guaranteed": True, "series": "64"})

    def test_bank_guaranteed_bond_is_flagged(self):
        self.assertEqual(br.ratings_in(GUARANTEED), {"NICE": {"grade": "AAA", "outlook": ""}})
        self.assertEqual(meta(GUARANTEED), {"guaranteed": True, "series": "64"})
        # '무보증사채'는 보증 사채가 아니다
        self.assertFalse(meta("본 사채는 무보증사채입니다. " + UNSECURED)["guaranteed"])

    def test_first_live_run_cases(self):
        # 12-04 첫 운영(18:12): 고려아연 — 표 머리 '회사명 | 평정등급', 금호타이어 — 보증기관 칸 '-'인데 평정 사유 글 때문에 보증 사채로 걸림
        korea_zinc = ("마. 본사채의 신용등급 … 제14회 무보증 공모사채에 대한 신용등급을 결정하기 위해 2개 신용평가기관으로부터 평정을 실시했습니다. "
                      "신용평가의 결과 및 정의는 다음과 같습니다. 회사명 | 평정등급 | 등급의 정의 | 전망(Outlook) | 한국신용평가(주) | AA0 | "
                      "원리금 지급확실성이 매우 높지만 상위등급에 비해 다소 열위한 요소가 있음 | Stable | NICE신용평가(주) | AA0 | 같은 정의 | 안정적 | ")
        self.assertEqual(br.ratings_in(korea_zinc), {"한신평": {"grade": "AA", "outlook": "안정적"}, "NICE": {"grade": "AA", "outlook": "안정적"}})
        self.assertEqual(meta(korea_zinc)["series"], "14")
        kumho = ("보증을 받은 경우 | 보증기관 | - | 지분증권과 연계된 경우 | 행사대상증권 | - | … 계열회사에 지급보증을 제공하고 있어 … "
                 "제16-1회 및 제16-2회 보증 공모사채에 대하여 … 다. 평가의 결과 평정사 | 평정등급 | 등급의 정의 | 평정요지 | 한국신용평가(주) | A+(안정적) | "
                 "원리금 지급확실성이 높지만 | - 글로벌 사업기반 | NICE신용평가(주) | A0(긍정적) | 원리금 지급확실성이 높지만 |")
        self.assertFalse(meta(kumho)["guaranteed"])
        self.assertEqual(br.ratings_in(kumho), {"한신평": {"grade": "A+", "outlook": "안정적"}, "NICE": {"grade": "A", "outlook": "긍정적"}})
        lotte = "보증을 받은 경우 | 보증기관 | (주)국민은행 외 3 | 지분증권과 연계된 경우 | " + GUARANTEED
        self.assertTrue(meta(lotte)["guaranteed"])
        self.assertTrue(meta(lotte.replace(" | ", " "))["guaranteed"])

    def test_guarantee_phrase_far_from_table(self):
        # 12-04 셋째 실행: 롯데케미칼 64회 — 보증기관 칸이 없고, 앞쪽(요약정보 등)에 '평가의 결과 … 평정등급' 표가 먼저 나와 평정 사유와 멀었다
        early = "신용평가의 결과 및 정의는 다음과 같습니다. 회사명 | 평정등급 | 등급의 정의 | 한국신용평가(주) | AAA | 최고 수준 | "
        risk = ("(3-2) 원리금 상환 및 보증기관에 관한위험 본 사채는 당사와 (주)국민은행, (주)신한은행, (주)하나은행, (주)우리은행 사이의 "
                "사채보증약정에 근거하여 발행되며, 상기 금융기관들이 사채의 원금상환과 이자지급 등 지급의무에 대하여 … ")
        text = early + "가" * 3000 + risk + "나" * 3000 + GUARANTEED
        self.assertTrue(meta(text)["guaranteed"])
        self.assertFalse(meta(early + "가" * 3000 + UNSECURED)["guaranteed"])

    def test_strong_phrase_beats_dash_guarantor_cell_and_basis_is_kept(self):
        # 12-04 넷째 실행: 롯데케미칼 63·64회가 v3에서도 무보증 — 보증기관 칸 '-'가 먼저 걸린 것으로 보인다(가설). 강한 문구가 있으면 보증
        text = "보증을 받은 경우 | 보증기관 | - | " + "가" * 500 + "사채보증약정에 근거하여 발행되며, " + GUARANTEED
        got = br.bond_meta(text)
        self.assertTrue(got["guaranteed"])
        self.assertTrue(got["basis"].startswith("문구 「사채보증약정에 근거하여 발행"))
        self.assertEqual(br.bond_meta("보증을 받은 경우 | 보증기관 | - | " + UNSECURED)["basis"], "보증기관 칸 「-」")
        self.assertEqual(br.bond_meta(UNSECURED)["basis"], "보증 문구·칸 없음")

    def test_no_table_means_unread_not_zero(self):
        self.assertEqual(br.ratings_in("신용평가 관련 내용 없음"), {})

    def test_change_of(self):
        prev = {"한신평": {"grade": "AA", "outlook": "안정적"}, "NICE": {"grade": "AA", "outlook": "안정적"}}
        self.assertEqual(br.change_of({"한신평": {"grade": "AA-", "outlook": "안정적"}}, prev), ("down", "한신평 AA→AA-"))
        self.assertEqual(br.change_of({"NICE": {"grade": "AA+", "outlook": "안정적"}}, prev)[0], "up")
        self.assertEqual(br.change_of({"NICE": {"grade": "AA", "outlook": "부정적"}}, prev), ("outlook", "NICE 전망 안정적→부정적"))
        self.assertEqual(br.change_of({"한신평": {"grade": "AA-", "outlook": ""}, "NICE": {"grade": "AA+", "outlook": ""}}, prev)[0], "mixed")
        self.assertEqual(br.change_of({"한기평": {"grade": "A", "outlook": ""}}, prev)[0], "same")
        self.assertEqual(br.change_of({"한기평": {"grade": "A", "outlook": ""}}, None)[0], "first")


class Resp:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


def lister(rows):
    calls = []

    def get(url, params=None, **_):
        calls.append(dict(params))
        return Resp({"status": "000", "total_page": 1, "list": rows})
    return get, calls


def row(rcept, name, day):
    return {"rcept_no": rcept, "report_nm": name, "rcept_dt": day}


class Build(unittest.TestCase):
    def test_compares_unsecured_only_and_skips_amendments(self):
        rows = [row("20260115000001", "증권신고서(채무증권)", "20260115"),
                row("20260120000002", "[발행조건확정]증권신고서(채무증권)", "20260120"),
                row("20260420000003", "증권신고서(채무증권)", "20260420"),
                row("20260722000004", "증권신고서(채무증권)", "20260722"),
                row("20260722000005", "투자설명서", "20260722")]
        texts = {"20260115000001": UNSECURED,
                 "20260420000003": GUARANTEED,
                 "20260722000004": UNSECURED.replace("한국신용평가(주) | AA0", "한국신용평가(주) | AA-")}
        get, calls = lister(rows)
        read = []

        def documents(_get, _key, rcept):
            read.append(rcept)
            return [texts[rcept]]
        doc = br.build("k", now=NOW, get=get, sleep=lambda *_: None, codes={"현대제철": "00000001"}, documents=documents)
        self.assertEqual(calls[0]["pblntf_ty"], "C")
        self.assertEqual(read, ["20260115000001", "20260420000003", "20260722000004"])   # 정정·투자설명서는 안 읽음
        f = {x["rcept"]: x for x in doc["filings"]}
        self.assertEqual(f["20260115000001"]["change"], "first")
        self.assertEqual(f["20260420000003"]["change"], "guaranteed")
        self.assertTrue(f["20260420000003"]["guaranteed"])
        # 보증 사채 AAA를 건너뛰고 1월 무보증과 비교 — 'AAA → AA-'가 아니라 'AA → AA-'
        self.assertEqual((f["20260722000004"]["change"], f["20260722000004"]["changeText"]), ("down", "한신평 AA→AA-"))
        self.assertEqual(doc["latest"]["현대제철"]["한신평"]["grade"], "AA-")
        self.assertEqual(doc["status"], "complete")

    def test_budget_failures_and_cache(self):
        rows = [row(f"2026010{i}00000{i}", "증권신고서(채무증권)", f"2026010{i}") for i in range(1, 4)]
        get, _ = lister(rows)
        old = br.DOC_BUDGET
        br.DOC_BUDGET = 1

        class Boom(Exception):
            reason = "HTTP 503"

        def documents(_get, _key, rcept):
            raise Boom()
        try:
            doc = br.build("k", now=NOW, get=get, sleep=lambda *_: None, codes={"현대제철": "1"}, documents=documents)
        finally:
            br.DOC_BUDGET = old
        notes = sorted(x["note"] for x in doc["filings"])
        self.assertEqual(notes[0], "원문 못 읽음(HTTP 503)")
        self.assertEqual(notes[1:], ["원문 아직 안 읽음(다음 실행)"] * 2)
        self.assertEqual(doc["status"], "partial")
        # 다음 실행: 읽은 것은 다시 읽지 않는다
        seen = []
        prev = {"filings": [{"rcept": "20260101000001", "parser": br.PARSER, "company": "현대제철", "ratings": {"한신평": {"grade": "AA", "outlook": ""}}},
                            {"rcept": "20260102000002", "parser": 1, "company": "현대제철", "guaranteed": True, "ratings": {"한신평": {"grade": "AAA", "outlook": ""}}}]}

        def documents2(_get, _key, rcept):
            seen.append(rcept)
            return [UNSECURED]
        doc2 = br.build("k", now=NOW, get=get, sleep=lambda *_: None, codes={"현대제철": "1"}, previous=prev, documents=documents2)
        self.assertNotIn("20260101000001", seen)
        self.assertIn("20260102000002", seen)        # 옛 읽기 규칙(parser 1)으로 읽은 것은 다시 읽는다
        self.assertNotIn("guaranteed", {x["rcept"]: x for x in doc2["filings"]}["20260102000002"])
        self.assertEqual(len(doc2["filings"]), 3)

    def test_no_key_keeps_previous_and_says_unset(self):
        prev = {"filings": [{"rcept": "20260101000001", "company": "현대제철", "ratings": {"한신평": {"grade": "AA", "outlook": ""}}}]}
        doc = br.build("", now=NOW, previous=prev, documents=lambda *_: [])
        self.assertEqual(doc["checks"][0]["status"], "unset")
        self.assertEqual(len(doc["filings"]), 1)
        self.assertEqual(doc["status"], "partial")


if __name__ == "__main__":
    unittest.main()
