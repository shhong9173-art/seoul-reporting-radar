import datetime as dt
import re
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


# 현대차 반기 20260814003521(12-05 dart_find_text) — 표 이름 '신용등급 내역', 대상 칸을 합쳐 비운 줄. 앞 4줄·회사채 줄은 원문 그대로, 가운데는 시험용
HMC = ("사. 신용등급 내역 당사는 회사채 및 기업어음 발행 등의 목적에 의하여 … 신용평가 현황은 다음과 같습니다. (1) 신용평가 평가일 | 평가대상유가증권 등 | 신용등급 | 평가회사 | 평가구분 | "
       "2024-01-25 | 기업신용등급(ICR) | BBB+(Positive) | S&P(미국) | 수시평가 | 2026-01-22 | A-(Stable) | S&P(미국) | 수시평가 | "
       "2024-03-18 | 회사채 | AA+(긍정적) | 한국신용평가 | 정기평가 | 2024-04-01 | AAA(안정적) | NICE신용평가 | 정기평가 | "
       "2024-09-10 | AAA(안정적) | 한국신용평가 | 수시평가 | 2026-06-10 | AAA(안정적) | 한국신용평가 | 정기평가 |")


# 12-05 둘째 실행 digest의 unparsed·dart_find_text로 본 실제 꼴(앞부분은 원문 그대로, 뒤 줄은 시험용)
KOREA_ZINC = ("사. 신용평가에 관한 사항 (1) 신용평가 내용 평가대상 유가증권 등 | 평가일 | 평가회사 | 신용등급 | 평가구분 | 기업신용등급(ICR) | 2024.09.09 | "
              "한국기업평가 | AA+(안정적) | 수시평가 | 2024.09.20 | NICE신용평가 | AA+(안정적) | 수시평가 | 2026.05.12 | NICE신용평가 | AA(안정적) | 수시평가 |")
OILBANK = ("신용평가에 관한 사항 (1) 신용평가 평가일 평가대상 유가증권 신용등급 평가회사 비 고 2026. 06. 24 기업어음(CP) A1 NICE신용평가 본평정 "
           "2026. 06. 24 회사채 AA- NICE신용평가 정기평정 2026. 06. 18 기업어음(CP) A1 한국기업평가 본평정")
KUMHO = ("신용평가에 관한 사항 평가일 평가대상유가증권 등 신용등급 평가회사 구분 '24.05 기업신용등급(ICR) A / Stable 한국기업평가 본평가 "
         "'24.05 기업신용등급(ICR) A / Stable 한국신용평가 본평가 '24.05 기업신용등급(ICR) A / Stable NICE신용평가 본평가 '26.05 기업신용등급(ICR) A+ / Stable 한국기업평가 정기평가")
SKI = ("신용평가에 관한 사항 (1) 국내 신용평가 기관 평가일 평가대상유가증권 평가대상의 신용등급 평가회사 (신용평가등급범위) 평가구분 2024.05.10 회사채 AA(Stable) 한국기업평가 정기평정 "
       "2024.05.13 회사채 AA(Stable) 한국신용평가 정기평정 2025.11.20 회사채 AA-(Stable) 한국기업평가 수시평정")
KIA = ("신용평가에 관한 사항 당사는 회사채 및 기업어음을 발행의 목적, 기타 수시평가에 의하여 신용평가 전문기관으로부터 평가 받고 있으며, 공시대상기간 동안의 평가내역은 다음과 같습니다."
       "(1) 회사채 평 가 일 신용등급 평가회사 평가구분 2024.01.24 BBB+ (Positive) S&P 정기평가 2025.03.10 A- (Stable) S&P 수시평가 "
       "(2) 기업어음 평 가 일 신용등급 평가회사 평가구분 2025.06.01 A1 한국기업평가 본평가")
YOUNGPOONG = ("신용평가에 관한 사항 당사는 신용평가 전문기관으로부터 다음과 같이 신용평가 등급을 받았습니다. 구 분 평가일 신용등급 평가기관 비고 기업신용평가(Issuer Rating) "
              "2023.12.28 (U) AA- 한국신용평가 원화 및 외화기준 기업신용평가(Issuer Rating) 2024.07.10 (U) A+ 한국신용평가 원화 및 외화기준")
LOTTE_G = ("나. 신용평가에 관한 사항 평가일 | 평가대상 | 신용등급 | 평가회사 | 평가구분 | 2024.06.26 | 회사채 | AA/N | 한국신용평가 | 정기평가 | "
           "2025.01.22 | AAA | 한국신용평가 | 수시평가 | 2026.06.12 | AAA | 한국신용평가 | 정기평가 | 2026.06.12 | AA- | 한국신용평가 | 정기평가 | "
           "2025.01.23 | AAA | 한국기업평가 | 수시평가 |")


DOOSAN = ("사. 신용평가 당 반기말 현재 당사는 NICE신용평가 등으로부터 A- 등급을 받고 있습니다. 최근 3개 사업연도의 신용평가 내역은 아래와 같습니다. 평가일 | 평가대상 | "
          "평가대상 신용등급 | 평가회사(신용평가등급범위) | 평가구분 | 2024년 02월 15일 | 회사채 | BBB+ | 한국기업평가 | 본평가 | 2024년 02월 15일 | 회사채 | BBB+ | "
          "NICE 신용평가 | 본평가 | 2024년 02월 15일 | 기업어음 | A3+ | NICE 신용평가 | 수시평가 |")
NEXEN = ("신용평가에 관한 사항 ■신용등급 체계 및 등급정의 평가회사 평가대상유가증권 신용등급 등급의 정의 비 고 한국신용평가 회사채 AAA 원리금 지급능력이 최상급임 "
         "| B | 적기상환능력은 인정되지만 투기적 요소가 내재되어있음. | D | 지급불능상태에 있음. | ■넥센타이어 신용등급(최근 3년) 평가일 | 평가대상유가증권 등 | "
         "평가대상 유가증권의신용등급 | 평가회사(신용평가등급범위) | 평가구분 | 2026.05.15 | 회사채 | A | NICE신용평가 (AAA~D) | 정기평정 | 2026.05.15 | 기업어음 | A2 | "
         "NICE신용평가 (A1～D) | 본평정 | 2026.05.13 | 회사채 | A | 한국신용평가 (AAA~D) | 정기평정 |")


# 원문 XML 꼴(dart4.xsd: 칸 <TE>·<TH>, 칸 안 줄바꿈 &cr;). 현대제철 20260814003379의 날짜 6개·대상 6개·'AA 안정적', 현대모비스 20260814004065의
# 칸 순서와 앞 2줄은 12-05 dart_find_text 그대로, 나머지 칸 값은 시험용
HSTEEL_XML = ("<P>사. 신용평가에 관한 사항</P><P>(1) 최근 3년간 신용평가 내역</P><TABLE><TBODY><TR><TH>평가일</TH><TH>평가대상유가증권 등</TH>"
              "<TH>평가대상 유가증권의신용등급</TH><TH>평가회사(신용평가등급범위)</TH><TH>평가구분</TH></TR>"
              "<TR><TE>2024.01.09&cr;2024.06.27&cr;2025.01.08&cr;2025.06.20&cr;2025.08.27&cr;2026.06.19</TE>"
              "<TE>회사채&cr;기업어음&cr;회사채&cr;회사채&cr;회사채&cr;회사채</TE><TE>AA 안정적&cr;A1&cr;AA 안정적&cr;AA 안정적&cr;AA 부정적&cr;AA 부정적</TE>"
              "<TE>한국신용평가(AAA~D)&cr;한국신용평가(A1~D)&cr;NICE신용평가(AAA~D)&cr;한국기업평가(AAA~D)&cr;한국기업평가(AAA~D)&cr;한국신용평가(AAA~D)</TE>"
              "<TE>정기평가&cr;본평가&cr;본평가&cr;정기평가&cr;수시평가&cr;정기평가</TE></TR></TBODY></TABLE>")
MOBIS_XML = ("<P>사. 신용평가에 관한 사항</P><TABLE><TR><TD>평가일</TD><TD>평가회사</TD><TD>신용등급</TD><TD>등급의 정의</TD></TR>"
             "<TR><TE>-</TE><TE>한국신용평가</TE><TE>AAA</TE><TE>원리금 지급능력이 최상급</TE></TR></TABLE>"   # 등급 체계 표 — 건너뜀
             "<TABLE><TR><TH>평가일</TH><TH>신용평가전문기관명</TH><TH>신용등급</TH><TH>평가대상</TH><TH>평가구분</TH></TR>"
             "<TR><TE>2026.06.26</TE><TE>NICE신용평가</TE><TE>AA+ (안정적)</TE><TE>회사채</TE><TE>정기평가</TE></TR>"
             "<TR><TE>2026.06.23</TE><TE>한국신용평가</TE><TE>AA+ (안정적)</TE><TE>회사채</TE><TE>정기평가</TE></TR>"
             "<TR><TE>2026.06.20</TE><TE>CP</TE><TE>한국기업평가</TE><TE>A1</TE><TE>본평가</TE></TR>"
             "<TR><TE>한국기업평가</TE><TE>AA</TE><TE>정기평가</TE></TR></TABLE>")   # 날짜·대상 칸을 합친 줄 — 앞 줄 값을 이어받음


# 넷째 실행에서 본 꼴: HL만도 20260814004041 '2024.01.03 | 회사채 | AA-/안정적 | NICE신용평가 (AAA ~ D) | 본평가'(원문 그대로),
# 현대제철처럼 칸 안 줄이 붙어 버린 칸, 기아처럼 표 앞 제목 '(1) 회사채'·'(2) 기업어음'과 표가 따로(값은 시험용)
HLMANDO_XML = ("<P>7. 신용평가에 관한 사항</P><P>(1) 최근 3년간 신용평가 내역</P><TABLE><TR><TH>평가일</TH><TH>평가대상유가증권 등</TH><TH>평가대상 유가증권의신용등급</TH>"
               "<TH>평가회사(신용평가등급범위)</TH><TH>평가구분</TH></TR><TR><TE>2024.01.03</TE><TE>회사채</TE><TE>AA-/안정적</TE><TE>NICE신용평가 (AAA ~ D)</TE><TE>본평가</TE></TR>"
               "<TR><TE>2026.06.10</TE><TE>회사채</TE><TE>AA-/부정적</TE><TE>NICE신용평가 (AAA ~ D)</TE><TE>정기평가</TE></TR></TABLE>")
GLUED_XML = ("<P>사. 신용평가에 관한 사항</P><TABLE><TR><TH>평가일</TH><TH>평가대상유가증권 등</TH><TH>평가대상 유가증권의신용등급</TH><TH>평가회사(신용평가등급범위)</TH><TH>평가구분</TH></TR>"
             "<TR><TE>2024.01.092024.06.272025.01.08</TE><TE>회사채기업어음회사채</TE><TE>AA 안정적A1AA 안정적</TE>"
             "<TE>한국신용평가(AAA~D)한국신용평가(A1~D)NICE신용평가(AAA~D)</TE><TE>정기평가본평가본평가</TE></TR></TABLE>")
KIA_XML = ("<P>사. 신용평가에 관한 사항</P><P>(1) 회사채</P><TABLE><TR><TH>평 가 일</TH><TH>신용등급</TH><TH>평가회사</TH><TH>평가구분</TH></TR>"
           "<TR><TE>2025.06.10</TE><TE>AAA</TE><TE>한국신용평가</TE><TE>정기평가</TE></TR></TABLE>"
           "<P>(2) 기업어음</P><TABLE><TR><TH>평 가 일</TH><TH>신용등급</TH><TH>평가회사</TH><TH>평가구분</TH></TR>"
           "<TR><TE>2025.06.11</TE><TE>A1</TE><TE>한국기업평가</TE><TE>본평가</TE></TR></TABLE>")


class NewChanges(unittest.TestCase):
    def test_only_new_report_rows_and_baseline(self):
        lists = {"r": "20260814000001"}

        def get(url, params=None, **kw):
            return Resp({"status": "000", "list": [{"rcept_no": lists["r"], "report_nm": "반기보고서 (2026.06)"}]})
        old_rows = rh.parse_rows(LOTTE)[:3]          # 앞 보고서: 2023년 줄 3개
        docs = {"20260814000001": LOTTE}
        # 첫 실행(앞 결과 없음)은 기준선 — newChanges 없음
        h = rh.build_history("k", codes={"롯데케미칼": "2"}, get=get, documents=lambda _g, _k, r: [docs[r]], plain=lambda t: t, now=NOW, sleep=lambda *_: None)
        self.assertNotIn("newChanges", h["companies"]["롯데케미칼"])
        # 앞 보고서(다른 접수번호)에 2023년 줄만 있었다면 2024-12-20 수시평가 하향만 새로 적힌 것
        prev = {"companies": {"롯데케미칼": {"rcept": "20260313000001", "parser": rh.PARSER, "rows": old_rows, "changes": [], "latest": {}}}}
        h = rh.build_history("k", codes={"롯데케미칼": "2"}, get=get, documents=lambda _g, _k, r: [docs[r]], plain=lambda t: t, now=NOW, previous=prev,
                             sleep=lambda *_: None)
        nc = h["companies"]["롯데케미칼"]["newChanges"]
        self.assertEqual([(c["date"], c["agency"], c["from"], c["to"], c["prevRcept"]) for c in nc], [("2024-12-20", "한신평", "AA(안정적)", "AA-(부정적)", "20260313000001")])
        self.assertEqual(nc[0]["detectedAt"], NOW.isoformat(timespec="seconds"))
        # 같은 보고서를 파서 판만 올려 다시 읽으면 처음 본 시각을 지킨다
        prev2 = {"companies": {"롯데케미칼": {**h["companies"]["롯데케미칼"], "parser": rh.PARSER - 1}}}
        later = NOW + dt.timedelta(days=3)
        h2 = rh.build_history("k", codes={"롯데케미칼": "2"}, get=get, documents=lambda _g, _k, r: [docs[r]], plain=lambda t: t, now=later, previous=prev2,
                              sleep=lambda *_: None)
        self.assertEqual(h2["companies"]["롯데케미칼"]["newChanges"][0]["detectedAt"], NOW.isoformat(timespec="seconds"))


# 한국타이어 20260814003878 꼴(12-05 dart_find_text: '2024-06-28 | 회사채 | AA | 한국신용평가 | (AAA ~ D) | 정기' — 평가사와 등급 범위가 다른 칸).
# 둘째 표가 머리 없이 이어지는 것은 가설이라 시험용으로 만든 꼴
HANKOOK_XML = ("<P>사. 신용평가에 관한 사항</P><TABLE><TR><TH>평가일</TH><TH>평가대상</TH><TH>신용등급</TH><TH>평가회사</TH><TH>등급범위</TH><TH>평가구분</TH></TR>"
               "<TR><TE>2026-06-24</TE><TE>회사채</TE><TE>AA</TE><TE>한국기업평가</TE><TE>(AAA ~ D)</TE><TE>정기</TE></TR></TABLE>"
               "<TABLE><TR><TE>2024-06-28</TE><TE>회사채</TE><TE>AA</TE><TE>한국신용평가</TE><TE>(AAA ~ D)</TE><TE>정기</TE></TR>"
               "<TR><TE>2026-06-29</TE><TE>회사채</TE><TE>AA</TE><TE>한국신용평가</TE><TE>(AAA~D)</TE><TE>정기</TE></TR></TABLE>"
               "<P>III. 재무에 관한 사항</P><TABLE><TR><TE>2026-03-01</TE><TE>회사채</TE><TE>AA</TE><TE>한국기업평가</TE></TR></TABLE>")   # 떨어진 다른 표는 안 읽음


class Markup3(unittest.TestCase):
    def test_headless_continuation_table(self):
        rows = [(r["date"], r["grade"], r["agency"], r["kind"]) for r in rh.parse_rows_markup(HANKOOK_XML)]
        self.assertEqual(rows, [("2026-06-24", "AA", "한기평", "정기"), ("2024-06-28", "AA", "한신평", "정기"), ("2026-06-29", "AA", "한신평", "정기")])


class Markup2(unittest.TestCase):
    def rows(self, x):
        return [(r["date"], r["cat"], r["grade"], r["outlook"], r["agency"], r["kind"]) for r in rh.parse_rows_markup(x)]

    def test_slash_korean_outlook_glued_cells_captions_and_all_tables(self):
        self.assertEqual(self.rows(HLMANDO_XML), [("2024-01-03", "회사채", "AA-", "안정적", "NICE", "본평가"), ("2026-06-10", "회사채", "AA-", "부정적", "NICE", "정기평가")])
        self.assertEqual(self.rows(GLUED_XML), [("2024-01-09", "회사채", "AA", "안정적", "한신평", "정기평가"), ("2024-06-27", "단기", "A1", "", "한신평", "본평가"),
                                                ("2025-01-08", "회사채", "AA", "안정적", "NICE", "본평가")])
        self.assertEqual(self.rows(KIA_XML), [("2025-06-10", "회사채", "AAA", "", "한신평", "정기평가"), ("2025-06-11", "단기", "A1", "", "한기평", "본평가")])
        self.assertEqual(rh.split_grade("AA-/안정적"), ("AA-", "안정적"))


class Markup(unittest.TestCase):
    def rows(self, x):
        return [(r["date"], r["cat"], r["grade"], r["outlook"], r["agency"], r["kind"]) for r in rh.parse_rows_markup(x)]

    def test_stacked_cells_zip_into_rows(self):
        self.assertEqual(self.rows(HSTEEL_XML), [
            ("2024-01-09", "회사채", "AA", "안정적", "한신평", "정기평가"), ("2024-06-27", "단기", "A1", "", "한신평", "본평가"),
            ("2025-01-08", "회사채", "AA", "안정적", "NICE", "본평가"), ("2025-06-20", "회사채", "AA", "안정적", "한기평", "정기평가"),
            ("2025-08-27", "회사채", "AA", "부정적", "한기평", "수시평가"), ("2026-06-19", "회사채", "AA", "부정적", "한신평", "정기평가")])
        ch = rh.changes_of(rh.parse_rows_markup(HSTEEL_XML))
        self.assertEqual([(c["date"], c["agency"], c["from"], c["to"], c["dir"]) for c in ch], [("2026-06-19", "한신평", "AA(안정적)", "AA(부정적)", "outlook"),
                                                                                         ("2025-08-27", "한기평", "AA(안정적)", "AA(부정적)", "outlook")])

    def test_cells_by_content_definitions_table_skipped_merged_cells(self):
        self.assertEqual(self.rows(MOBIS_XML), [
            ("2026-06-26", "회사채", "AA+", "안정적", "NICE", "정기평가"), ("2026-06-23", "회사채", "AA+", "안정적", "한신평", "정기평가"),
            ("2026-06-20", "단기", "A1", "", "한기평", "본평가"), ("2026-06-20", "단기", "AA", "", "한기평", "정기평가")])

    def test_no_table_falls_back_to_text(self):
        self.assertIsNone(rh.parse_rows_markup(LG))               # 태그 없는 글 — build_history가 글 파서로 넘어간다
        self.assertEqual(rh.parse_rows_markup("<P>사. 신용평가에 관한 사항</P><P>해당사항 없음</P>"), [])

    def test_build_uses_markup_and_rereads_old_no_table(self):
        def get(url, params=None, **kw):
            return Resp({"status": "000", "list": [{"rcept_no": "20260814003379", "report_nm": "반기보고서 (2026.06)"}]})
        prev = {"companies": {"현대제철": {"noTable": ["20260814003379"], "parser": 2}}}
        h = rh.build_history("k", codes={"현대제철": "1"}, get=get, documents=lambda *_: [HSTEEL_XML], now=NOW, previous=prev, sleep=lambda *_: None,
                             plain=lambda m: re.sub(r"<[^>]+>", " ", m))
        x = h["companies"]["현대제철"]
        self.assertEqual((x["rcept"], len(x["rows"])), ("20260814003379", 6))   # 옛 판의 '표 없음' 기억은 버리고 다시 읽음


class Formats(unittest.TestCase):
    def test_section_named_only_credit_and_definitions_table_first(self):
        rows = [(r["date"], r["cat"], r["grade"], r["agency"], r["kind"]) for r in rh.parse_rows(DOOSAN)]
        self.assertEqual(rows, [("2024-02-15", "회사채", "BBB+", "한기평", "본평가"), ("2024-02-15", "회사채", "BBB+", "NICE", "본평가"),
                                ("2024-02-15", "단기", "A3+", "NICE", "수시평가")])
        rows = [(r["date"], r["cat"], r["grade"], r["agency"], r["kind"]) for r in rh.parse_rows(NEXEN)]
        self.assertEqual(rows, [("2026-05-15", "회사채", "A", "NICE", "정기평가"), ("2026-05-15", "단기", "A2", "NICE", "본평가"),
                                ("2026-05-13", "회사채", "A", "한신평", "정기평가")])


class Formats2(unittest.TestCase):
    def rows(self, text):
        return [(r["date"], r["cat"], r["grade"], r["outlook"], r["agency"], r["kind"]) for r in rh.parse_rows(text)]

    def test_column_orders_and_variants(self):
        self.assertEqual(self.rows(KOREA_ZINC)[:3], [("2024-09-09", "기업·해외", "AA+", "안정적", "한기평", "수시평가"),
                                                     ("2024-09-20", "기업·해외", "AA+", "안정적", "NICE", "수시평가"),
                                                     ("2026-05-12", "기업·해외", "AA", "안정적", "NICE", "수시평가")])
        self.assertEqual(self.rows(OILBANK), [("2026-06-24", "단기", "A1", "", "NICE", "본평가"), ("2026-06-24", "회사채", "AA-", "", "NICE", "정기평가"),
                                              ("2026-06-18", "단기", "A1", "", "한기평", "본평가")])
        self.assertEqual(self.rows(KUMHO)[0], ("2024-05", "기업·해외", "A", "안정적", "한기평", "본평가"))
        self.assertEqual(self.rows(KUMHO)[3], ("2026-05", "기업·해외", "A+", "안정적", "한기평", "정기평가"))
        self.assertEqual(self.rows(SKI), [("2024-05-10", "회사채", "AA", "안정적", "한기평", "정기평가"), ("2024-05-13", "회사채", "AA", "안정적", "한신평", "정기평가"),
                                          ("2025-11-20", "회사채", "AA-", "안정적", "한기평", "수시평가")])
        self.assertEqual(self.rows(KIA), [("2024-01-24", "회사채", "BBB+", "긍정적", "S&P", "정기평가"), ("2025-03-10", "회사채", "A-", "안정적", "S&P", "수시평가"),
                                          ("2025-06-01", "단기", "A1", "", "한기평", "본평가")])
        self.assertEqual(self.rows(YOUNGPOONG), [("2023-12-28", "기업·해외", "AA-", "", "한신평", ""), ("2024-07-10", "기업·해외", "A+", "", "한신평", "")])
        for t in (KOREA_ZINC, OILBANK, KUMHO, SKI, KIA, YOUNGPOONG):     # '|' 없는 글도 같게
            self.assertEqual(self.rows(t.replace(" | ", " ")), self.rows(t))

    def test_guaranteed_bond_grade_dropped(self):
        kept, gg = rh.drop_guaranteed(rh.parse_rows(LOTTE_G))
        self.assertEqual(gg, ["AAA"])
        self.assertEqual([(r["date"], r["grade"], r["agency"]) for r in kept if r["cat"] == "회사채"],
                         [("2024-06-26", "AA", "한신평"), ("2026-06-12", "AA-", "한신평")])
        self.assertEqual([(c["agency"], c["from"], c["to"], c["dir"]) for c in rh.changes_of(kept)], [("한신평", "AA(부정적)", "AA-", "down")])

    def test_none_stated(self):
        def get(url, params=None, **kw):
            return Resp({"status": "000", "list": [{"rcept_no": "20260814004122", "report_nm": "반기보고서 (2026.06)"}]})
        kg = ("신용평가에 관한 사항 당사는 회사채 및 기업어음 발행의 목적에 의하여 또는 기타 수시평가에 의하여 신용평가 전문기관으로부터 평가를 받고 있으나, "
              "최근 3년간 회사채 및 기업어음 발행의 목적으로 신용평가 전문기관으로부터 평가를 받은 내역이 없습니다. 아. 회사의 주권상장")
        h = rh.build_history("k", codes={"KG스틸": "1"}, get=get, documents=lambda *_: [kg], plain=lambda t: t, now=NOW, sleep=lambda *_: None)
        x = h["companies"]["KG스틸"]
        self.assertEqual((x["noneStated"], x["note"]), (True, "신용평가 받은 내역 없음(원문 명시)"))
        self.assertNotIn("unparsed", x)


class Parse(unittest.TestCase):
    def test_hyundai_format_merged_object_cells(self):
        for text in (HMC, HMC.replace(" | ", " ")):
            rows = rh.parse_rows(text)
            self.assertEqual([(r["date"], r["cat"], r["grade"], r["outlook"], r["agency"], r["kind"]) for r in rows],
                             [("2024-01-25", "기업·해외", "BBB+", "긍정적", "S&P", "수시평가"), ("2026-01-22", "기업·해외", "A-", "안정적", "S&P", "수시평가"),
                              ("2024-03-18", "회사채", "AA+", "긍정적", "한신평", "정기평가"), ("2024-04-01", "회사채", "AAA", "안정적", "NICE", "정기평가"),
                              ("2024-09-10", "회사채", "AAA", "안정적", "한신평", "수시평가"), ("2026-06-10", "회사채", "AAA", "안정적", "한신평", "정기평가")])
        ch = rh.changes_of(rh.parse_rows(HMC))
        self.assertEqual([(c["date"], c["agency"], c["cat"], c["from"], c["to"], c["dir"]) for c in ch],
                         [("2026-01-22", "S&P", "기업·해외", "BBB+(긍정적)", "A-(안정적)", "up"), ("2024-09-10", "한신평", "회사채", "AA+(긍정적)", "AAA(안정적)", "up")])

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
