"""Scoop screening: queries from real-looking clues, same-number vs related vs not-found, failures stay 미확인."""
import datetime as dt
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import scoop_screen as s  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 27, 7, 10, tzinfo=KST)

CLUES = {"items": [
    {"id": "a1", "team": "자동차", "published": None, "source": "DART_METRIC", "companies": ["현대차"], "routine": False,
     "tier": "취재 단서·단독 미확정", "url": "https://dart.fss.or.kr/x",
     "title": "현대자동차 · HMTR/튀르키예 — 공식 2025→2026 동일기간·단위 숫자 117600 → 95900 (대)"},
    {"id": "a2", "team": "자동차", "published": "2026-10-19", "source": "DART", "companies": ["현대위아"], "routine": False,
     "tier": "공개 원자료 추적", "url": "https://dart.fss.or.kr/y", "title": "현대위아 · 영업양도결정"},
    {"id": "a3", "team": "자동차", "published": "2026-08-01", "source": "DART", "companies": ["기아"], "routine": False,
     "tier": "공개 원자료 추적", "title": "기아 · 오래된 공시"},
    {"id": "a4", "team": "자동차", "published": "2026-10-25", "source": "DART", "companies": ["기아"], "routine": True,
     "tier": "공개 원자료 추적", "title": "기아 · 기업설명회(IR)개최"},
    {"id": "a5", "team": "철강·비철", "published": "2026-10-22", "source": "미 연방관보", "companies": ["포스코"], "routine": False,
     "tier": "공개 원자료 추적", "title": "Certain Hot-Rolled Steel Flat Products From Korea"},
]}
STATS = {"items": [
    {"id": "s1", "team": "전력·에너지", "company": "LS일렉트릭", "label": "LS일렉트릭 생산능력 (부산 / 초고압변압기, 배전변압기)",
     "period": "2025→2026 06월 누적", "current": "484052", "prior": "228651", "unit": "백만원", "changePercent": 111.7,
     "strength": 120, "source": "DART 분기·반기 사업의 내용", "sourceUrls": ["https://dart.fss.or.kr/z"]},
    {"id": "s2", "team": "전력·에너지", "company": "LS일렉트릭", "label": "약한 변화", "current": "10", "prior": "9", "strength": 10},
]}


class Numbers(unittest.TestCase):
    def test_forms_cover_comma_man_and_eok(self):
        self.assertTrue({"117,600", "11만7600"} <= s.num_forms("117600", "대"))
        self.assertTrue({"4,840억", "4840억"} <= s.num_forms("484052", "백만원"))
        self.assertIn("1조2345억", s.num_forms("1234500", "백만원"))
        self.assertIn("12조3450억", s.num_forms("12345000", "백만원"))
        self.assertEqual(s.num_forms("42", "대"), set())  # too common to be evidence
        self.assertIn("2.1배", s.ratio_forms("228651", "484052"))


class EnglishTradeTitles(unittest.TestCase):
    def test_trade_remedy_words_become_korean_query_words(self):
        # 11-01 운영: 미국 관보 열연 상계관세 단서를 '포스코 문서'·'포스코 문서 명시적'으로 찾아 '미보도 후보' A
        # (같은 고시는 10-23·10-28 경쟁지 [단독]이 있었다)
        t = ("Certain Hot-Rolled Steel Flat Products From the Republic of Korea: Final Results of Countervailing Duty "
             "Administrative Review; 2023 — 공식 문서 명시적 법인명 언급 (단서)")
        c = s.from_clue({"id": "x", "companies": ["포스코"], "title": t, "url": "https://www.federalregister.gov/x",
                         "source": "OVERSEAS", "tier": "취재 단서·단독 미확정"})
        self.assertEqual(c["terms"][:3], ["상계관세", "열연", "연례재심"])
        self.assertEqual(s.queries(c), ["포스코 상계관세", "포스코 상계관세 열연"])
        # 레이더 항목의 필수 낱말(품목)이 질의에 없으면 마지막 질의로 — 빙·구글은 마지막 질의만 쓴다(11-09 강관 관보 최종)
        pipe = {"company": "현대제철", "terms": ["관세", "판정"], "must": ["강관"]}
        self.assertEqual(s.queries(pipe), ["현대제철 관세", "현대제철 관세 판정", "현대제철 강관 관세"])
        self.assertEqual(s.queries({"company": "기아", "terms": ["쏘렌토", "리콜"], "must": ["쏘렌토"]}), ["기아 쏘렌토", "기아 쏘렌토 리콜"])
        self.assertNotIn("명시적", c["terms"])
        self.assertEqual(s.terms_from("Large Power Transformers From the Republic of Korea: Preliminary Results of Antidumping "
                                      "Duty Administrative Review", "HD현대일렉트릭")[:2], ["반덤핑", "변압기"])

    def test_remedy_notice_needs_its_product_not_just_remedy_word_in_title_12_20(self):
        # 12-20 04:33 심사: 'Welded Line Pipe' 반덤핑 연례재심 최종(현대제철)이 제목에 '반덤핑'만 있는 브라질 냉연 조사 기사로 관련 보도
        t = ("Welded Line Pipe From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024 (단서)")
        c = s.from_clue({"id": "x", "companies": ["현대제철"], "title": t, "url": "https://www.federalregister.gov/x",
                         "source": "FOREIGN_NOTICE", "tier": "취재 단서·단독 미확정", "published": "2026-12-17"})
        now = dt.datetime(2026, 12, 20, 4, 33, tzinfo=KST)
        brazil = {"title": "“中 때리더니 韓까지”… 브라질, 한국산 냉연 반덤핑 조사", "url": "b1", "date": "2026-12-17",
                  "text": "현대제철 등 한국산 냉연강판"}
        self.assertEqual(s.judge(c, channels([brazil]), now=now)[0], "미보도 후보")
        # 품목(강관)이 제목에 있거나 본문까지 두 낱말이면 그대로 관련 보도
        for a in [{**brazil, "url": "b2", "title": "현대제철 강관, 美 반덤핑 관세 최종"},
                  {**brazil, "url": "b3", "text": "현대제철 강관 반덤핑 연례재심"}]:
            with self.subTest(url=a["url"]):
                self.assertEqual(s.judge(c, channels([a]), now=now)[0], "관련 보도 있음")


class Selection(unittest.TestCase):
    def test_strong_and_fresh_clues_and_strong_stats_only(self):
        rows = s.select(CLUES, STATS, now=NOW)
        ids = [r["id"] for r in rows]
        self.assertIn("clue:a1", ids)
        self.assertIn("clue:a2", ids)
        self.assertNotIn("clue:a3", ids)  # stale and weak
        self.assertNotIn("clue:a4", ids)  # routine
        self.assertNotIn("clue:a5", ids)  # English prose only → no usable Korean query
        self.assertIn("stat:s1", ids)
        self.assertNotIn("stat:s2", ids)
        hmtr = next(r for r in rows if r["id"] == "clue:a1")
        self.assertEqual(s.queries(hmtr), ["현대차 튀르키예", "현대차 튀르키예 HMTR"])
        self.assertIn("95,900", hmtr["numbers"])
        wia = next(r for r in rows if r["id"] == "clue:a2")
        self.assertEqual(wia["terms"], ["영업양도"])  # 양도 keeps its last syllable

    def test_old_table_numbers_are_labelled_and_ranked_down(self):
        rows = s.select(CLUES, STATS, now=NOW)
        stat = next(r for r in rows if r["id"] == "stat:s1")
        self.assertIsNone(stat.get("staleDays"))  # fixture URL has no receipt number
        old = dict(STATS["items"][0], id="s3", sourceUrls=["https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260814003088"])
        rows = s.select(CLUES, {"items": [old]}, now=NOW)
        stale = next(r for r in rows if r["id"] == "stat:s3")
        self.assertEqual(stale["filedOn"], "2026-08-14")
        self.assertEqual(stale["staleDays"], 74)
        self.assertEqual(stale["strength"], 1.5)

    def test_procedural_filings_patents_and_news_vocabulary(self):
        clues = {"items": [
            {"id": "m1", "team": "자동차", "published": "2026-10-22", "source": "DART", "companies": ["현대모비스"], "routine": False,
             "tier": "공개 원자료 추적", "title": "현대모비스 · 특수관계인으로부터기타유가증권매수"},
            {"id": "m2", "team": "철강·비철", "published": "2026-10-21", "source": "DART", "companies": ["동국제강"], "routine": False,
             "tier": "공개 원자료 추적", "title": "동국제강 · 정기·주요공시 · 기업가치제고계획(자율공시)"},
            {"id": "m3", "team": "전력·에너지", "published": "2026-10-21", "source": "DART", "companies": ["대한전선"], "routine": False,
             "tier": "공개 원자료 추적", "title": "대한전선 · 대표이사(대표집행임원)변경(안내공시)"},
            {"id": "m4", "team": "전력·에너지", "published": "2026-10-20", "source": "DART", "companies": ["HD현대일렉트릭"], "routine": False,
             "tier": "공개 원자료 추적", "title": "HD현대일렉트릭 · 중대재해발생(종속회사의주요경영사항)"},
            {"id": "m5", "team": "특허", "published": "2026-10-12", "source": "KIPRIS 공개특허", "companies": ["기아"], "routine": False,
             "tier": "취재 단서·단독 미확정", "title": "고정자 냉각 장치 (기아, 현대자동차)"},
        ]}
        # 10-30 radar_today A에 매일 올라온 형식 공시(계열사 상품·용역거래, 의결권 권유, 실적 전망 정정)
        clues["items"] += [
            {"id": "m6", "team": "화학", "published": "2026-10-29", "source": "DART", "companies": ["한화솔루션"], "routine": False,
             "tier": "취재 단서·단독 미확정", "title": "한화솔루션 · 동일인등출자계열회사와의상품ㆍ용역거래변경"},
            {"id": "m7", "team": "자동차", "published": "2026-10-28", "source": "DART", "companies": ["현대모비스"], "routine": False,
             "tier": "취재 단서·단독 미확정", "title": "현대모비스 · 의결권대리행사권유참고서류"},
            {"id": "m8", "team": "자동차", "published": "2026-10-29", "source": "DART", "companies": ["현대차"], "routine": False,
             "tier": "취재 단서·단독 미확정", "title": "현대자동차 · 정기·주요공시 · [기재정정]영업실적등에대한전망(공정공시)"},
            {"id": "m9", "team": "자동차", "published": "2026-10-29", "source": "DART", "companies": ["현대모비스"], "routine": False,
             "tier": "취재 단서·단독 미확정", "title": "현대모비스 · 약관에의한금융거래시계열금융회사의거래상대방의공시"}]
        rows = {r["id"]: r for r in s.select(clues, {}, now=NOW)}
        self.assertEqual(set(rows), {"clue:m4", "clue:m5"})
        accident = rows["clue:m4"]
        self.assertEqual(s.queries(accident), ["HD현대일렉트릭 중대재해"])
        art = {"title": "HD현대일렉트릭 자회사 공장서 사망 사고", "text": "", "url": "a", "date": "2026-10-20"}
        self.assertEqual(s.judge(accident, channels([art]), now=NOW)[0], "관련 보도 있음")
        patent = rows["clue:m5"]
        self.assertEqual(patent["kind"], "특허")
        self.assertIn("단독이 아니다", patent["note"])
        self.assertEqual(patent["strength"], 0.5)

    def test_disclosure_form_names_become_headline_words(self):
        # 10-31 운영 질의: 'LS전선 교환사채권발행'·'HD현대일렉트릭 타인에대한채무보증'·'영풍 임원'·'현대모비스 분할 항목'·'두산에너빌리티 항목'
        def q(title, company):
            return s.news_terms(s.terms_from(title, company))
        self.assertEqual(q("LS전선 · 정기·주요공시 · [기재정정]주요사항보고서(교환사채권발행결정)", "LS전선"),
                         (["교환사채"], {"교환사채": ["교환사채", "교환사채권"]}))
        self.assertEqual(q("HD현대일렉트릭 · 타인에대한채무보증결정", "HD현대일렉트릭")[0], ["채무보증"])
        self.assertEqual(q("포스코홀딩스 · 주요사항보고서(전환사채권발행결정)", "포스코홀딩스")[0], ["전환사채"])
        self.assertEqual(q("영풍 · 임원ㆍ주요주주특정증권등거래계획보고서", "영풍")[0], ["거래계획"])
        self.assertIn("매도 계획", q("영풍 · 임원ㆍ주요주주특정증권등거래계획보고서", "영풍")[1]["거래계획"])
        self.assertEqual(q("현대모비스 [기재정정]주요사항보고서(회사분할결정) — 변경 항목 대조 필요", "현대모비스")[0], ["분할"])
        self.assertEqual(q("두산에너빌리티 [기재정정]단일판매ㆍ공급계약체결 — 변경 항목 대조 필요", "두산에너빌리티")[0], [])
        # BW 발행 결정은 자금 조달 기사라 심사 대상, 신주인수권 행사는 계속 형식 공시
        self.assertIsNone(s.ADMIN.search("X · 주요사항보고서(신주인수권부사채권발행결정)"))
        self.assertTrue(s.ADMIN.search("X · 신주인수권행사"))
        # 12-24: 소액공모 결과 보고(LS전선 K-OTC 매출 약 1억원)는 증권발행실적보고서처럼 형식 공시
        self.assertTrue(s.ADMIN.search("LS전선 · 소액공모실적보고서"))
        self.assertIsNone(s.ADMIN.search("X · 소액공모공시서류"))
        # 영문 약어는 대조 낱말로 쓰지 않는다(EBITDA 기사에 'EB'가 섞인다)
        self.assertFalse(any(w in ("EB", "CB", "BW") for v in s.NEWS_TERMS.values() for w in v))

    def test_form_only_titles_wait_for_the_filing_subject(self):
        def clue(i, company, title, rcp):
            return {"id": i, "team": "t", "published": "2026-10-29", "source": "DART", "companies": [company], "routine": False,
                    "tier": "공개 원자료 추적", "title": title, "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcp}"}
        clues = {"items": [clue("o1", "OCI홀딩스", "OCI홀딩스 · [기재정정]수시공시의무관련사항(공정공시)", "20261029800315"),
                           clue("h1", "현대차", "현대자동차 · [기재정정]장래사업ㆍ경영계획(공정공시)", "20261029800231"),
                           clue("h2", "현대차", "현대자동차 · 기타경영사항(자율공시)", "20261029800999"),
                           clue("x1", "현대차", "현대자동차 · 투자판단관련주요경영사항", "20261029800998")]}
        rows = {r["id"]: r for r in s.select(clues, {}, now=dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST))}
        self.assertEqual(set(rows), {"clue:o1", "clue:h1", "clue:h2", "clue:x1"})  # same company, different filings: not merged
        self.assertTrue(all(r["bodyTitle"] and r["terms"] == [] for r in rows.values()))
        # 원문 제목(2026-10-31 실제 공시에서 읽은 값)
        rows["clue:o1"]["filing"] = {"type": "공정공시", "facts": [["공시제목", "2024년 ~ 2026년 자기주식 취득 및 소각 계획"]]}
        rows["clue:h1"]["filing"] = {"type": "공정공시", "facts": [["장래계획사항", "2026년 현대자동차 가이던스"]]}
        rows["clue:h2"]["filing"] = {"type": "공정공시", "error": "원문 조회 실패(ValueError) — 미확인"}
        kept, count = s.apply_body_titles(list(rows.values()))
        self.assertEqual(count, {"read": 1, "procedural": 1, "unread": 2})  # x1: no filing read at all (no DART key)
        self.assertEqual([r["id"] for r in kept], ["clue:h1"])
        self.assertEqual((kept[0]["terms"], kept[0]["subject"]), (["가이던스"], "2026년 현대자동차 가이던스"))
        self.assertEqual(s.queries(kept[0]), ["현대차 가이던스"])
        art = {"title": "현대차, 올해 판매 가이던스 400만대로 하향", "text": "", "url": "g", "date": "2026-10-29"}
        self.assertEqual(s.judge(kept[0], channels([art]), now=dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST))[0], "관련 보도 있음")
        # 기존 후보는 그대로
        plain = {"id": "clue:p", "terms": ["분할"]}
        self.assertEqual(s.apply_body_titles([plain]), ([plain], {"read": 0, "procedural": 0, "unread": 0}))

    def test_supply_contracts_are_searched_by_the_contract_name(self):
        # 10-31: 단일판매ㆍ공급계약 공시는 제목 낱말이 모두 상투어라 심사에서 빠졌다(대한전선 10-27·두산 10-26·효성 10-27)
        def clue(i, company, title, source="DART"):
            return {"id": i, "team": "t", "published": "2026-10-27", "source": source, "companies": [company] if company else [],
                    "routine": False, "tier": "공개 원자료 추적", "title": title,
                    "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo=2026102780{i[-4:]}"}
        clues = {"items": [clue("c0001", "대한전선", "대한전선 단일판매ㆍ공급계약체결"),
                           # 회사 칸이 빈 '그 외' 팀 공시: 제목 앞 이름이 심사 대상 회사면 그 회사
                           clue("c0002", None, "일진전기 · 공급계약 · 단일판매ㆍ공급계약체결"),
                           clue("c0003", None, "효성중공업 · 건설/주상복합 — 공식 2025→2026 동일기간·단위 숫자 793315 → 101198", "DART_METRIC"),
                           clue("c0004", None, "효성중공업 · 임원ㆍ주요주주특정증권등소유상황보고서"),
                           clue("c0005", None, "씨에스윈드 · [기재정정]단일판매ㆍ공급계약체결")]}
        rows = {r["id"]: r for r in s.select(clues, {}, now=dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST))}
        self.assertEqual(set(rows), {"clue:c0001", "clue:c0002"})  # 수치 단서·소유상황 형식명·대상 밖 회사는 그대로 뺀다
        self.assertEqual((rows["clue:c0002"]["company"], rows["clue:c0002"]["bodyTitle"]), ("일진전기", True))
        # 원문 체결계약명(엘에스일렉트릭 20261019800108 형식)
        rows["clue:c0001"]["filing"] = {"type": "공급계약", "facts": [["체결계약명", "765kV 초고압 전력케이블 공급"], ["계약상대", "한국전력공사"]]}
        rows["clue:c0002"]["filing"] = {"type": "공급계약", "facts": [["체결계약명", "-"], ["계약상대", "비공개"]]}
        kept, count = s.apply_body_titles(list(rows.values()))
        self.assertEqual(count, {"read": 1, "procedural": 0, "unread": 1})  # 계약명 '-'는 못 읽은 것과 같다
        self.assertEqual(s.queries(kept[0]), ["대한전선 초고압", "대한전선 초고압 전력케이블"])  # 한글 낱말 먼저
        art = {"title": "대한전선, 한전에 765kV 초고압 전력케이블 1200억 공급", "text": "", "url": "k", "date": "2026-10-28"}
        self.assertEqual(s.judge(kept[0], channels([art]), now=dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST))[0], "관련 보도 있음")
        # 긴 회사 이름부터 지운다(한국타이어앤테크놀로지 → '앤테크놀로지'가 낱말로 남던 것)
        self.assertEqual(s.terms_from("한국타이어앤테크놀로지 · 생산설비", "한국타이어"), ["생산설비"])
        # 다른 회사 이름에 붙은 법인 표시는 떼고 검색한다
        self.assertEqual(s.terms_from("한화솔루션, 여천NCC㈜ 지분 취득", "한화솔루션"), ["여천NCC", "지분", "취득"])
        self.assertEqual(s.terms_from("주식회사 대한유화 (주)효성 합작", "LG화학"), ["대한유화", "효성", "합작"])

    def test_scout_contract_headline_is_searched_by_the_contract_name_12_12(self):
        # 12-12 운영: 레이더 기사 틀 「S-OIL, 신규 계약 28.46조원…고객사·물량은」을 'S-OIL 신규 계약'으로 찾아, 요약에 '신규'·'계약'이 있는
        # 온산공장 자가발전 기사가 근거로 붙었다(관련 보도 있음). 원문(20261211800354) 체결계약명은 '정유제품 공급계약'
        now = dt.datetime(2026, 12, 12, 8, 18, tzinfo=KST)
        clues = {"items": [{"id": "soil", "team": "t", "published": "2026-12-11", "source": "레이더", "companies": ["S-OIL"],
                            "routine": False, "tier": "공개 원자료 추적", "title": "S-OIL, 신규 계약 28.46조원…고객사·물량은",
                            "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261211800354"}]}
        row = next(r for r in s.select(clues, {}, now=now) if r["id"] == "clue:soil")
        self.assertEqual((row["bodyTitle"], row["terms"]), (True, []))   # 틀 말로 찾지 않는다
        # 원문 요점 읽기가 공급계약 공시로 읽는다(제목은 공시 이름이 아니다)
        import dart_filing_facts as f
        def fail(*a, **k):
            raise OSError("offline")
        f.enrich([row], "k", {}, fetch_documents=fail, get=None)
        self.assertEqual(row["filing"]["type"], "공급계약")
        row["filing"] = {"type": "공급계약", "facts": [["체결계약명", "정유제품 공급계약"], ["계약상대", "Aramco Trading Singapore PTE. LTD."]]}
        kept, count = s.apply_body_titles([row])
        self.assertEqual(count["read"], 1)
        self.assertEqual(s.queries(kept[0])[0], "S-OIL 정유제품")
        other = {"title": "S-OIL, 온산공장 자가발전 확대…샤힌 가동 앞두고 전력비 부담 낮춘다",
                 "text": "S-OIL이 신규 발전설비 계약을 맺고", "url": "o", "date": "2026-12-11"}
        self.assertEqual(s.judge(kept[0], channels([other]), now=now)[0], "미보도 후보")
        same = {"title": "S-OIL, 아람코 트레이딩에 28조 정유제품 공급", "text": "", "url": "a", "date": "2026-12-11"}
        self.assertEqual(s.judge(kept[0], channels([same]), now=now)[0], "관련 보도 있음")
        # 원문 링크가 없는 같은 틀은 그대로(형식 공시가 아니다)
        clues["items"][0]["url"] = "https://example.com/x"
        self.assertFalse(next(r for r in s.select(clues, {}, now=now) if r["id"] == "clue:soil").get("bodyTitle"))

    def test_english_contract_names_search_by_supply_region(self):
        # 11-22 운영: 대한전선 20261116800835 'SUPPLY AND INSTALLATION OF 400kV POWER CABLES …(NDC460)'을 '대한전선 SUPPLY',
        # '대한전선 SUPPLY AND'로 찾았다 — 기사는 「대한전선, 2,717억원 규모 싱가포르 400kV 초고압 케이블 수주」
        name = "SUPPLY AND INSTALLATION OF 400kV POWER CABLES, AUXILIARY CABLES AND ACCESSORIES (NDC460)"
        self.assertEqual(s.terms_from(name, "대한전선"), ["NDC460"])   # 대문자 보통 낱말은 약어가 아니다
        self.assertEqual(s.terms_from("HVDC 변환설비 ESS", "LS일렉트릭"), ["변환설비", "HVDC", "ESS"])   # 진짜 약어는 그대로
        row = {"id": "clue:x", "company": "대한전선", "bodyTitle": True, "terms": [], "alts": {}, "title": "대한전선 단일판매ㆍ공급계약체결",
               "filing": {"type": "공급계약", "facts": [["체결계약명", name], ["계약상대", "싱가포르 전력청 (SP POWERASSETS LIMITED)"],
                                                         ["판매ㆍ공급지역", "싱가포르"]]}}
        kept, count = s.apply_body_titles([row])
        self.assertEqual(count["read"], 1)
        self.assertEqual(kept[0]["terms"], ["싱가포르", "수주", "NDC460"])
        self.assertEqual(s.queries(kept[0]), ["대한전선 싱가포르", "대한전선 싱가포르 수주"])
        art = {"title": "대한전선, 2,717억원 규모 싱가포르 400kV 초고압 케이블 수주", "text": "", "url": "k", "date": "2026-11-16"}
        self.assertEqual(s.judge(kept[0], channels([art]), now=dt.datetime(2026, 11, 16, 15, 10, tzinfo=KST))[0], "관련 보도 있음")
        # 한글 계약명은 그대로(지역을 덧붙이지 않는다) · 국내·대한민국은 지역으로 안 쓴다
        ko = {**row, "filing": {"type": "공급계약", "facts": [["체결계약명", "카자흐스탄 Shymkent CCPP(복합화력)"], ["판매ㆍ공급지역", "카자흐스탄 Shymkent(카자흐스탄 남부)"]]}}
        self.assertEqual(s.apply_body_titles([ko])[0][0]["terms"][:2], ["카자흐스탄", "복합화력"])
        self.assertIsNone(s.contract_place({"filing": {"type": "공급계약", "facts": [["판매ㆍ공급지역", "대한민국"]]}}))
        self.assertEqual(s.contract_place({"filing": {"type": "공급계약", "facts": [["판매ㆍ공급지역", "미국 등"]]}}), "미국")

    def test_contract_amount_change_is_searched_by_the_contract_item(self):
        # 11-27 운영: OCI홀딩스·OCI 계약금액 변경(전자급 과산화수소 공급 4902억→6181억)을 'OCI홀딩스 계약금액'으로만 찾았다
        body = ("- 계약금액 변경 1) 판매ㆍ공급계약 구분: 전자급 과산화수소 공급 2) 계약금액: 618,153,402,866원 -'20년 9월 24일 최초계약금액 : "
                "490,206백만원 -'26년 10월 31일 기준 공급금액 : 323,324백만원 (최초 계약금액 대비 이행률 : 66%) 3)")
        row = {"id": "clue:oci", "company": "OCI홀딩스", "bodyTitle": True, "terms": [], "alts": {}, "title": "OCI홀딩스, 투자판단관련주요경영사항(자회사의 주요경영사항)",
               "filing": {"type": "공정공시", "facts": [["제목", "단일판매·공급계약 계약금액 변경"], ["주요내용", body]]}}
        kept, count = s.apply_body_titles([row])
        self.assertEqual(count["read"], 1)
        self.assertEqual(kept[0]["terms"][:2], ["과산화수소", "전자급"])
        self.assertEqual(s.queries(kept[0])[0], "OCI홀딩스 과산화수소")
        art = {"title": "OCI, 삼성전자 과산화수소 공급계약 6181억으로 늘려", "text": "", "url": "k", "date": "2026-11-25"}
        self.assertEqual(s.judge({**kept[0], "company": "OCI"}, channels([art]), now=dt.datetime(2026, 11, 27, 15, 10, tzinfo=KST))[0], "관련 보도 있음")
        # 계약금액 변경이 아닌 제목은 그대로
        other = {**row, "filing": {"type": "공정공시", "facts": [["제목", "신규 시설투자"], ["주요내용", body]]}}
        self.assertNotIn("과산화수소", s.apply_body_titles([other])[0][0]["terms"])

    def test_first_seen_is_carried_so_old_candidates_are_not_new(self):
        rows = [{"id": "clue:a"}, {"id": "clue:b"}, {"id": "clue:c"}]
        prev = {"generatedAt": "2026-10-29T07:10:00+09:00",
                "candidates": [{"id": "clue:a", "firstSeen": "2026-10-12T07:10:00+09:00"}, {"id": "clue:b"}]}
        out = {r["id"]: r["firstSeen"] for r in s.carry_first_seen(rows, prev, NOW)}
        self.assertEqual(out["clue:a"], "2026-10-12T07:10:00+09:00")
        self.assertEqual(out["clue:b"], "2026-10-29T07:10:00+09:00")  # 이전 결과에 시각이 없으면 이전 실행 시각
        self.assertEqual(out["clue:c"], NOW.isoformat(timespec="seconds"))
        self.assertEqual(s.carry_first_seen([{"id": "x"}], None, NOW)[0]["firstSeen"], NOW.isoformat(timespec="seconds"))

    def test_first_seen_survives_a_run_without_the_candidate(self):
        # 12-18: DART 원문 연결 오류 실행에서 빠졌다 다음 실행에 돌아온 후보가 '처음 본 것'이 되면 안 된다
        t1, t2 = "2026-11-16T15:10:00+09:00", "2026-12-18T07:10:00+09:00"
        run1 = {"generatedAt": t1, "candidates": [{"id": "clue:a", "firstSeen": t1}, {"id": "clue:b", "firstSeen": t1}]}
        run1["firstSeenById"] = s.first_seen_memory(run1["candidates"], None, s.dt.datetime.fromisoformat(t1))
        gap_now = s.dt.datetime.fromisoformat(t2)
        gap_rows = s.carry_first_seen([{"id": "clue:b"}], run1, gap_now)          # clue:a 빠짐
        run2 = {"generatedAt": t2, "candidates": gap_rows, "firstSeenById": s.first_seen_memory(gap_rows, run1, gap_now)}
        self.assertEqual(run2["firstSeenById"]["clue:a"], [t1, t1])               # 목록엔 없어도 기억
        back = s.carry_first_seen([{"id": "clue:a"}, {"id": "clue:b"}, {"id": "clue:new"}], run2, NOW)
        self.assertEqual([r["firstSeen"] for r in back], [t1, t1, NOW.isoformat(timespec="seconds")])

    def test_first_seen_memory_forgets_after_keep_days_and_reads_old_docs(self):
        old = {"generatedAt": "2026-10-01T07:10:00+09:00", "candidates": [{"id": "clue:z", "firstSeen": "2026-09-01T07:10:00+09:00"}],
               "firstSeenById": {"clue:gone": ["2026-08-01T07:10:00+09:00", "2026-09-01T07:10:00+09:00"], "bad": "x"}}
        now = s.dt.datetime.fromisoformat("2026-12-18T07:10:00+09:00")
        mem = s.first_seen_memory([], old, now)
        self.assertNotIn("clue:gone", mem)                                         # 60일 넘게 목록에 없음
        self.assertNotIn("bad", mem)
        self.assertNotIn("clue:z", mem)                                            # 마지막 실행(10-01)도 60일 넘음
        mem = s.first_seen_memory([], old, s.dt.datetime.fromisoformat("2026-10-02T07:10:00+09:00"))
        self.assertEqual(mem["clue:z"], ["2026-09-01T07:10:00+09:00", "2026-10-01T07:10:00+09:00"])
        # 기억이 없는 옛 저장본(직전 목록만)도 그대로 이어진다
        self.assertEqual(s.carry_first_seen([{"id": "clue:z"}], {"generatedAt": "2026-10-01T07:10:00+09:00", "candidates": old["candidates"]}, now)[0]["firstSeen"],
                         "2026-09-01T07:10:00+09:00")
        big = {"generatedAt": "2026-12-17T07:10:00+09:00", "firstSeenById": {f"c{i}": ["2026-12-01T07:10:00+09:00", f"2026-12-{10 + i % 7:02d}T07:10:00+09:00"] for i in range(50)}}
        self.assertEqual(len(s.first_seen_memory([], big, now, cap=10)), 10)

    def test_qcells_headline_names_hanwha_solutions(self):
        self.assertTrue(s.company_in_text("한화솔루션", "퍼스트솔라, 한화큐셀 등 특허침해 ITC 제소"))

    def test_particles_and_stopwords(self):
        self.assertEqual(s.terms_from("두산에너빌리티 압력용기의 내외부를 이를", "두산에너빌리티"), ["압력용기", "내외부"])
        # 11-27: '[첨부추가]' 공시 꼬리표·'실제 … 내용은' 안내 낱말로 찾지 않는다(예전 질의 '한화솔루션 첨부추가')
        t = s.terms_from("한화솔루션, [첨부추가]주요사항보고서(회사합병결정)…실제 사업재편 내용은", "한화솔루션")
        self.assertEqual((t, s.news_terms(t)[0][0]), (["회사합병", "사업재편"], "합병"))


def channels(naver_items=(), bing_items=(), google_status="ok", naver_status="ok"):
    return {"naver": {"status": naver_status, "items": list(naver_items)},
            "bing": {"status": "ok", "items": list(bing_items)}, "google": {"status": google_status, "items": []}}


class Judge(unittest.TestCase):
    def setUp(self):
        self.c = s.select(CLUES, STATS, now=NOW)[0] if False else next(
            r for r in s.select(CLUES, STATS, now=NOW) if r["id"] == "clue:a1")

    def test_same_number_without_period_is_only_related(self):
        art = {"title": "현대차 튀르키예 공장 생산 9만5900대로 감소", "text": "", "url": "u1", "date": "2026-09-01"}
        verdict, ev = s.judge(self.c, channels([art]), now=NOW)
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertIn("동일 사건 미확정", ev[0]["why"])

    def test_related_needs_company_and_terms(self):
        rel = {"title": "현대차 HMTR 튀르키예 공장 감산", "text": "", "url": "u2", "date": "2026-09-01"}
        other = {"title": "기아 HMTR 튀르키예", "text": "", "url": "u3", "date": "2026-09-01"}
        old = {"title": "현대차 HMTR 튀르키예 9만5900대", "text": "", "url": "u4", "date": "2025-01-01"}
        verdict, ev = s.judge(self.c, channels([rel, other, old]), now=NOW)
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertEqual([e["url"] for e in ev], ["u2"])

    def test_same_article_from_two_channels_listed_once_12_20(self):
        # 12-20 운영: 네이버 http://www.… 와 빙 https://www.… 가 같은 기사 — 관련 보도에 두 번 찍혔다
        a = {"title": "현대차 HMTR 튀르키예 공장 감산", "text": "", "url": "http://www.inews24.com/view/2036249", "date": "2026-09-01"}
        b = {**a, "url": "https://inews24.com/view/2036249/?utm_source=naver&utm_medium=article"}
        other = {**a, "url": "https://www.inews24.com/view/2036250"}
        verdict, ev = s.judge(self.c, channels([a], [b, other]), now=NOW)
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertEqual([e["url"] for e in ev], ["http://www.inews24.com/view/2036249", "https://www.inews24.com/view/2036250"])
        self.assertEqual(s.article_key("https://www.etnews.com/news/articleView.html?idxno=1&utm_campaign=x"), "etnews.com/news/articleView.html?idxno=1")

    def test_lead_term_in_a_headline_with_the_company_counts_as_related(self):
        art = {"title": "현대차, 튀르키예산 아이오닉3 9월 판매 6486대", "text": "", "url": "u5", "date": "2026-10-25"}
        body_only = {"title": "현대차 유럽 전략", "text": "튀르키예 공장도 언급", "url": "u6", "date": "2026-10-25"}
        verdict, ev = s.judge(self.c, channels([art, body_only]), now=NOW)
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertEqual([e["url"] for e in ev], ["u5"])

    def test_generic_first_word_alone_is_not_related(self):
        c = {"company": "HD현대일렉트릭", "terms": ["변압기", "철심공장"], "numbers": [], "ratios": []}
        self.assertEqual(s.lead(c["terms"]), "철심공장")
        generic = {"title": "HD현대일렉트릭, 美 변압기 수주", "text": "", "url": "g1", "date": "2026-10-01"}
        specific = {"title": "HD현대일렉트릭 철심공장 준공 연기", "text": "", "url": "g2", "date": "2026-10-01"}
        self.assertEqual(s.judge(c, channels([generic]), now=NOW)[0], "미보도 후보")
        self.assertEqual(s.judge(c, channels([specific]), now=NOW)[0], "관련 보도 있음")

    def test_not_found_only_when_naver_and_a_web_index_answered(self):
        self.assertEqual(s.judge(self.c, channels(), now=NOW)[0], "미보도 후보")
        self.assertEqual(s.judge(self.c, channels(naver_status="failed"), now=NOW)[0], "미확인")
        self.assertEqual(s.judge(self.c, channels(naver_status="not_configured"), now=NOW)[0], "미확인")
        both_web_down = channels()
        both_web_down["bing"]["status"] = "failed"
        both_web_down["google"]["status"] = "failed"
        self.assertEqual(s.judge(self.c, both_web_down, now=NOW)[0], "미확인")

    def test_entity_number_and_date_false_positives(self):
        c = {"company": "포스코", "terms": ["투자", "공장"], "numbers": ["100억원"], "ratios": []}
        for title in ["포스코인터내셔널 공장 투자 100억원", "포스코 기부 100억원", "포스코퓨처엠 투자 100억원"]:
            with self.subTest(title=title):
                art = {"title": title, "date": "2026-10-26", "url": "test"}
                self.assertEqual(s.judge(c, channels([art]), now=NOW), ("미보도 후보", []))
        for date in ["2030-01-01", None, "2026-02-30", "bad"]:
            art = {"title": "포스코 공장 투자 100억원", "date": date, "url": "test"}
            self.assertEqual(s.judge(c, channels([art]), now=NOW), ("미확인", []))

    def test_legal_entities_and_particles(self):
        for company, wrong in [("LS지주", "LS전선"), ("GS", "GS칼텍스"), ("OCI", "OCI홀딩스"),
                               ("세아제강", "세아제강지주"), ("태광", "태광산업"), ("현대차", "현대차그룹")]:
            self.assertFalse(s.company_in_text(company, wrong + " 투자"))
        self.assertTrue(s.company_in_text("포스코", "포스코는 공장에 투자했다"))
        self.assertTrue(s.company_in_text("현대차", "현대자동차, 공장 증설"))
        self.assertFalse(s.company_in_text("기아", "기아차량부품회사"))

    def test_matching_numbers_need_unit_period_and_event_context(self):
        c = {**self.c, "terms": ["튀르키예", "생산"], "period": "2026년 상반기", "unit": "대"}
        art = {"title": "현대차 2026년 상반기 튀르키예 생산 9만5900대", "date": "2026-10-26", "url": "test"}
        self.assertEqual(s.judge(c, channels([art]), now=NOW)[0], "같은 수치 선행")
        for title in [art["title"].replace("대", "억원"), art["title"].replace("2026년", "2025년"),
                      art["title"].replace("9만5900대", "19만5900대")]:
            self.assertNotEqual(s.judge(c, channels([{**art, "title": title}]), now=NOW)[0], "같은 수치 선행")
        self.assertEqual(s.judge(c, channels([art], naver_status="failed"), now=NOW)[0], "미확인")


class R:
    def __init__(self, code=200, body=None, content=b""):
        self.status_code, self.body, self.content = code, body or {}, content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self.body


class BingBreaker(unittest.TestCase):
    """12-18: 구글을 끈 뒤 웹 색인은 빙 하나 — 빙이 429·503으로 막기 시작하면 세 번째부터 이번 실행은 더 부르지 않는다."""
    def setUp(self):
        s.reset_bing()

    def tearDown(self):
        s.reset_bing()

    def test_stops_after_three_blocks_and_resets_on_success(self):
        calls = []

        class R:
            def __init__(self, code, body=b""):
                self.status_code, self.content = code, body

        ok = b"<rss><channel><item><title>t</title><link>https://a.example/1</link></item></channel></rss>"
        answers = [503, 200, 200, 429, 503, 429]

        def get(url, headers=None, timeout=None):
            calls.append(url)
            code = answers.pop(0) if answers else 200
            return R(code, ok if code == 200 else b"")
        self.assertEqual(s.bing("포스코 철강", get=get, sleep=lambda x: None)["error"], "HTTP 503")
        self.assertEqual(s.bing("포스코 철강", get=get, sleep=lambda x: None)["status"], "ok")      # 관련도 순 + 최신순 두 번, 셈을 처음부터
        for _ in range(3):
            s.bing("포스코 철강", get=get, sleep=lambda x: None)                                    # 429·503·429 — 세 번 잇따름
        self.assertEqual(len(calls), 6)
        r = s.bing("포스코 철강", get=get, sleep=lambda x: None)
        self.assertEqual((r["status"], len(calls)), ("failed", 6))                                  # 더 부르지 않는다
        self.assertIn("이번 실행은 더 안 부름", r["error"])
        self.assertIn("1번 더 부르지 않음", s.bing_note())
        s.reset_bing()
        self.assertIsNone(s.bing_note())


class GoogleBreaker(unittest.TestCase):
    """12-18: 구글이 이 실행을 429·503으로 막기 시작하면 세 번째부터 더 부르지 않는다(호출 제한 존중)."""
    def setUp(self):
        s.reset_google()

    def tearDown(self):
        s.reset_google()

    def test_stops_after_three_blocks_and_resets_on_success(self):
        calls = []

        class R:
            def __init__(self, code, body=b""):
                self.status_code, self.content = code, body

        ok = b"<rss><channel><item><title>t</title><link>https://a.example/1</link></item></channel></rss>"
        answers = [503, 200, 429, 429, 503]

        def get(url, headers=None, timeout=None):
            calls.append(url)
            code = answers.pop(0) if answers else 200
            return R(code, ok if code == 200 else b"")
        self.assertEqual(s.google("포스코 철강", get=get)["error"], "HTTP 503")
        self.assertEqual(s.google("포스코 철강", get=get)["status"], "ok")          # 성공하면 셈을 처음부터
        for _ in range(3):
            s.google("포스코 철강", get=get)                                           # 429·429·503 — 세 번 잇따름
        self.assertEqual(len(calls), 5)
        r = s.google("포스코 철강", get=get)
        self.assertEqual((r["status"], len(calls)), ("failed", 5))                     # 더 부르지 않는다
        self.assertIn("이번 실행은 더 안 부름", r["error"])
        self.assertIn("1번 더 부르지 않음", s.google_note())
        s.reset_google()
        self.assertIsNone(s.google_note())

    def test_other_failures_do_not_trip_it(self):
        class R:
            status_code, content = 404, b""
        for _ in range(5):
            s.google("포스코", get=lambda *a, **k: R())
        self.assertIsNone(s.google_note())


class BingNewest(unittest.TestCase):
    """11-03 탐침 127: 빙 RSS 기본 결과는 관련도 순이라 최근 기사가 빠질 수 있다 — 최신순도 받아 겹침을 빼고 붙인다."""
    @staticmethod
    def rss(*items):
        body = "".join(f"<item><title>{t}</title><link>https://www.bing.com/news/apiclick.aspx?url={u}</link><pubDate>{d}</pubDate></item>"
                       for t, u, d in items)
        return f"<rss><channel>{body}</channel></rss>".encode()

    def test_newest_first_results_are_added_without_duplicates(self):
        old = ("동국씨엠 컬러강판 증설", "https%3a%2f%2fa.kr%2f1", "Mon, 01 Dec 2025 03:00:00 GMT")
        fresh = ("동국씨엠 컬러강판 라인 가동", "https%3a%2f%2fb.kr%2f2", "Mon, 26 Oct 2026 03:00:00 GMT")
        urls, waits = [], []
        def get(url, headers=None, timeout=None):
            urls.append(url)
            return R(200, content=self.rss(old, fresh) if "sortbydate" in url else self.rss(old))
        r = s.bing("동국씨엠 컬러강판", get=get, sleep=waits.append)
        self.assertEqual([x["url"] for x in r["items"]], ["https://a.kr/1", "https://b.kr/2"])
        self.assertEqual((r["status"], len(urls), waits), ("ok", 2, [0.3]))
        self.assertTrue(urls[1].endswith("&qft=sortbydate%3d%221%22"))

    def test_newest_first_failure_keeps_the_relevance_channel_and_notes_it(self):
        def get(url, headers=None, timeout=None):
            return R(503, content=b"x") if "sortbydate" in url else R(200, content=b"<rss><channel></channel></rss>")
        r = s.bing("동국씨엠 컬러강판", get=get, sleep=lambda x: None)
        self.assertEqual((r["status"], r["note"]), ("ok", "최신순 실패(HTTP 503)"))
        def down(url, headers=None, timeout=None):
            return R(503, content=b"x")
        calls = []
        r = s.bing("동국씨엠 컬러강판", get=lambda u, **k: calls.append(u) or down(u), sleep=lambda x: None)
        self.assertEqual((r["status"], len(calls)), ("failed", 1))   # 기본이 실패하면 최신순은 묻지 않는다


class EarlierOnly(unittest.TestCase):
    def test_evidence_all_well_before_the_filing_is_flagged_not_rejudged_12_06(self):
        # 12-06 운영: 12-02 접수 현대모비스 대량보유(일반) 단서의 '관련 보도' 근거가 3월·2월 다른 지분 공시 기사뿐이었다
        c = {"company": "현대모비스", "terms": ["주식등의대량보유상황", "일반"], "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261202000150"}
        ev = [{"date": "2026-03-18", "title": "현대모비스 최대주주 기아, 현대모비스 주식등의 수 40주 감소"}, {"date": "2026-02-23", "title": "…"}]
        self.assertEqual(s.earlier_only(c, ev), {"anchor": "2026-12-02", "latest": "2026-03-18"})
        self.assertIsNone(s.earlier_only(c, ev + [{"date": "2026-11-30"}]))          # 문서 사흘 안 기사가 하나라도 있으면 아님
        self.assertIsNone(s.earlier_only({**c, "url": None}, ev))                     # 문서 날짜를 모르면 아님
        self.assertIsNone(s.earlier_only(c, []))
        rows = [{"verdict": "관련 보도 있음", "earlierOnly": {"anchor": "2026-12-02", "latest": "2026-03-18"}}, {"verdict": "관련 보도 있음"}]
        doc = s.report(rows, now=NOW, inputs={})
        self.assertEqual((doc["counts"]["관련 보도 있음"], doc["earlierOnly"]), (2, 1))   # 판정 수는 그대로, 따로 센다


    def test_official_filing_with_only_earlier_articles_is_promoted_holdings_are_not_12_06(self):
        # 12-06 기자 결정(추천대로): 앞선 기사만 겹친 공식 문서는 '미보도 후보', 대량보유·임원 소유 보고서·소비자 신고는 그대로
        early = {"anchor": "2026-12-02", "latest": "2026-03-18"}
        dart = {"url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261202000150"}
        self.assertTrue(s.promote_earlier({**dart, "title": "OCI홀딩스 · [기재정정]투자판단관련주요경영사항"}, early))
        self.assertFalse(s.promote_earlier({**dart, "title": "현대모비스 · 주식등의대량보유상황보고서(일반)"}, early))
        self.assertFalse(s.promote_earlier({**dart, "title": "넥센타이어 · 임원·주요주주 · 넥센(사실상지배주주) +0.31%p"}, early))
        self.assertFalse(s.promote_earlier({"url": "https://api.nhtsa.gov/complaints/x", "title": "Hyundai IONIQ 5 · 11730691"}, early))
        self.assertTrue(s.promote_earlier({"url": "https://www.federalregister.gov/documents/2026/11/23/x", "title": "Cold-Rolled"}, early))
        self.assertFalse(s.promote_earlier({**dart, "title": "OCI홀딩스"}, None))
        rows = [{"verdict": "미보도 후보", "earlierOnly": {**early, "promoted": True}},
                {"verdict": "관련 보도 있음", "earlierOnly": early}, {"verdict": "관련 보도 있음"}]
        doc = s.report(rows, now=NOW, inputs={})
        self.assertEqual((doc["counts"]["미보도 후보"], doc["earlierOnly"], doc["promotedEarlier"]), (1, 1, 1))

    def test_weak_later_evidence_does_not_block_earlier_only_12_20(self):
        # 12-20 03:51 심사: LS일렉트릭 '부산/초고압변압기' 3분기 실적(11-16 공시)의 판정 근거는 09-22 「부산사업장에 보행로봇 투입」뿐 —
        # 판정에 안 센 12-02·12-03 '본문에만' 기사 날짜가 '앞선 기사만'을 막아 '관련 보도 있음'에 남았다
        clue = {"id": "9ac3c43b6a41df9b", "team": "전력·에너지", "published": "2026-11-16", "source": "DART_METRIC", "companies": ["LS일렉트릭"],
                "tier": "취재 단서·단독 미확정", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261116002011",
                "title": "엘에스일렉트릭 · 부산/초고압변압기, 배전변압기, HVDC Valve, FACTS — 공식 2025→2026 동일기간·단위 숫자 359092 → 737368 (백만원)"}
        c = s.from_clue(clue)
        now = dt.datetime(2026, 12, 20, 3, 51, tzinfo=KST)
        robot = {"title": "LS일렉트릭, 부산사업장에 4족 보행로봇 '스팟' 투입···스마트 제조", "text": "초고압변압기 공장에 로봇을 투입했다",
                 "url": "r1", "date": "2026-09-22"}
        later = {"title": "구자균 LS일렉트릭 회장의 '북미 승부수'…전력기기 호황 속 결실", "text": "부산 사업장 HVDC 설비", "url": "r2", "date": "2026-12-03"}
        verdict, ev = s.judge(c, {"naver": {"status": "ok", "items": [robot, later]}, "bing": {"status": "ok", "items": []}}, now=now)
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertEqual([bool(e.get("weak")) for e in ev], [False, True])
        early = s.earlier_only(c, ev)
        self.assertEqual(early, {"anchor": "2026-11-16", "latest": "2026-09-22"})
        self.assertTrue(s.promote_earlier(c, early))
        # 판정에 센 기사가 문서 날짜 뒤에 하나라도 있으면 그대로
        self.assertIsNone(s.earlier_only(c, ev + [{"date": "2026-11-20"}]))

    def test_screen_promotes_dart_clue_whose_articles_all_predate_it(self):
        def get(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:
                items = [{"title": "<b>현대위아</b> 영업양도 추진", "description": "", "originallink": "https://n/old",
                          "pubDate": "Mon, 01 Sep 2026 09:00:00 +0900"}] if "현대위아" in params["query"] else []
                return R(200, {"items": items})
            return R(200, content=b"<rss><channel></channel></rss>")
        cands = [c for c in s.select(CLUES, STATS, now=NOW) if c["id"] == "clue:a2"]
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            row = s.screen(cands, now=NOW, get=get, sleep=lambda x: None)[0]
        self.assertEqual((row["verdict"], row["earlierOnly"]), ("미보도 후보", {"anchor": "2026-10-19", "latest": "2026-09-01", "promoted": True}))
        self.assertTrue(all(e["before"] for e in row["evidence"]))


class Screen(unittest.TestCase):
    def test_end_to_end_with_fake_channels_and_counts_only_log(self):
        rss_empty = b"<rss><channel></channel></rss>"
        def get(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:
                q = params["query"]
                items = [{"title": "<b>현대위아</b> 영업양도 결정", "description": "", "originallink": "https://n/1",
                          "pubDate": "Mon, 20 Oct 2026 09:00:00 +0900"}] if "현대위아" in q else []
                return R(200, {"items": items})
            return R(200, content=rss_empty)
        cands = s.select(CLUES, STATS, now=NOW)
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            rows = s.screen(cands, now=NOW, get=get, sleep=lambda x: None)
        by = {r["id"]: r for r in rows}
        self.assertEqual(by["clue:a2"]["verdict"], "관련 보도 있음")
        self.assertEqual(by["clue:a1"]["verdict"], "미보도 후보")
        self.assertEqual(by["clue:a1"]["channels"]["naver"]["via"], "API HUB")
        self.assertEqual(rows[0]["verdict"], "미보도 후보")  # unreported first
        doc = s.report(rows, now=NOW, inputs={})
        self.assertEqual(doc["schema"], "scoop_screen/v1")
        self.assertEqual(doc["confirmedScoops"], 0)
        self.assertEqual(sum(doc["counts"].values()), len(rows))

    def test_google_channel_is_off_and_never_called_12_18(self):
        # 12-18 기자 결정: 구글 뉴스 robots.txt — 보도 대조 구글 채널 끔. 부르지 않고 'off', 판정은 네이버 + 빙
        called = []
        def get(url, params=None, headers=None, timeout=None):
            called.append(url)
            if "naverapihub" in url:
                return R(200, {"items": []})
            return R(200, content=b"<rss><channel></channel></rss>")
        cands = [c for c in s.select(CLUES, STATS, now=NOW) if c["id"] == "clue:a1"]
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            row = s.screen(cands, now=NOW, get=get, sleep=lambda x: None)[0]
        self.assertFalse(any("news.google.com" in u for u in called))
        self.assertEqual((row["channels"]["google"]["status"], row["verdict"]), ("off", "미보도 후보"))
        # 빙이 실패하면 구글이 메워 주지 않는다 — 미확인
        def bing_down(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:
                return R(200, {"items": []})
            return R(503, content=b"")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            row = s.screen(cands, now=NOW, get=bing_down, sleep=lambda x: None)[0]
        self.assertEqual(row["verdict"], "미확인")

    def test_share_deal_closing_date_correction_is_checked_as_closing_12_12(self):
        # 12-12 운영: 포스코홀딩스 20261211800322 정정(취득예정일자 확정)이 '착공'으로 찾아 「…지분 30% 취득…1조원 투자 마무리」를 못 봤다
        now = dt.datetime(2026, 12, 12, 8, 0, tzinfo=KST)
        fix = {"reason": "회사명, 대표자, 자본금, 발행주식수, 취득주식수 등 확정에 따른 정정",
               "changes": [["취득예정일자", "-", "2026-12-11"]], "material": ["취득예정일자 확정"]}
        row = {"id": "clue:mp", "kind": "단서", "company": "포스코홀딩스", "title": "포스코홀딩스 [기재정정]타법인주식및출자증권취득결정(자율공시)",
               "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261211800322", "published": "2026-12-11",
               "terms": ["MinPos Pty Ltd.", "지분"], "alts": {}, "verdict": "관련 보도 있음", "filing": {"type": "타법인주식취득", "correction": fix}}
        cc = s.correction_check_of(row)
        self.assertEqual((cc["terms"], cc["queries"][1]), (["완료"], "포스코홀딩스 지분 완료"))

        def get(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:
                return R(200, {"items": [{"title": "포스코홀딩스, 호주 리튬 중간지주사 지분 30% 취득…1조원 투자 마무리",
                                          "description": "MinPos Pty Ltd. 지분 30%를 1조94억원에 취득", "originallink": "https://n/mp",
                                          "pubDate": "Fri, 11 Dec 2026 17:00:00 +0900"}]})
            return R(200, content=b"<rss><channel></channel></rss>")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            rows, n = s.check_corrections([row], now=now, get=get, sleep=lambda x: None)
        self.assertEqual((n, rows[0]["correctionCheck"]["word"], rows[0]["correctionCheck"]["verdict"]), (1, "완료", "관련 보도 있음"))

    def test_contract_end_date_turned_undetermined_is_checked_as_delay_12_24(self):
        # 12-24 운영: 두산에너빌리티 20261223800550 카자흐스탄 Shymkent 복합화력 정정(종료일 2026-12-23 → 미정)이 변경 낱말이 없어
        # 정정 내용 대조를 건너뛰고, 원 계약 낱말로만 찾은 KOTRA 산업 정보·재무제표 해설 기사로 '관련 보도 있음'이 됐다
        now = dt.datetime(2026, 12, 24, 8, 0, tzinfo=KST)
        fix = {"reason": "계약기간 종료일 변경", "changes": [["계약기간 - 종료일", "2026-12-23", "-"]], "material": ["계약기간 종료일 미정으로 바뀜"]}
        row = {"id": "clue:kz", "kind": "단서", "company": "두산에너빌리티", "title": "두산에너빌리티 · [기재정정]단일판매ㆍ공급계약체결",
               "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261223800550", "published": "2026-12-23",
               "terms": ["카자흐스탄", "복합화력"], "alts": {}, "verdict": "관련 보도 있음", "filing": {"type": "공급계약", "correction": fix}}
        cc = s.correction_check_of(row)
        self.assertEqual((cc["terms"], cc["queries"][1]), (["지연"], "두산에너빌리티 복합화력 지연"))

        def get(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:
                return R(200, {"items": [{"title": "두산에너빌리티, 카자흐스탄 복합화력 납기 미정…발주처와 변경계약 협의",
                                          "description": "1.2조원 규모 Shymkent 복합화력 계약기간 종료일을 미정으로 정정", "originallink": "https://n/kz",
                                          "pubDate": "Wed, 23 Dec 2026 18:00:00 +0900"}]})
            return R(200, content=b"<rss><channel></channel></rss>")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            rows, n = s.check_corrections([row], now=now, get=get, sleep=lambda x: None)
        self.assertEqual((n, rows[0]["correctionCheck"]["word"], rows[0]["correctionCheck"]["verdict"]), (1, "지연", "관련 보도 있음"))

    def test_holding_subsidiary_filing_is_searched_by_the_subsidiary_12_22(self):
        # 12-22 운영: LS(지주)와 엘에스일렉트릭이 같은 날 같은 정정(Widow Hill BESS 종료일 2027-02-28 → 2027-09-30)을 냈다
        facts = [["체결계약명", "Widow Hill BESS PJT"], ["계약금액(원)", "121,729,345,200"], ["계약상대", "BURNLEY BESS LIMITED"]]
        fix = {"reason": "계약기간 종료일 변경", "changes": [["계약기간 - 종료일", "2027-02-28", "2027-09-30"]], "material": ["종료일 +7개월"]}
        holding = {"id": "clue:ls", "kind": "단서", "company": "LS지주", "published": "2026-12-21",
                   "title": "LS · [기재정정]단일판매ㆍ공급계약체결(자회사의 주요경영사항)", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261221800127",
                   "terms": ["영국", "BESS"], "alts": {}, "filing": {"type": "공급계약", "facts": facts, "correction": fix}}
        sub = {"id": "clue:lse", "kind": "단서", "company": "LS일렉트릭", "published": "2026-12-21",
               "title": "엘에스일렉트릭 [기재정정]단일판매ㆍ공급계약체결", "terms": ["영국", "BESS"], "alts": {},
               "filing": {"type": "공급계약", "facts": facts, "correction": fix}}
        sub["filing"]["facts"] = facts + [["매출액대비(%)", "3.6"]]   # 비율 칸은 지주·자회사 기준이 달라 비교하지 않는다
        holding["filing"]["facts"] = facts + [["매출액대비(%)", "0.9"]]
        other = {**sub, "id": "clue:x", "company": "대한전선", "filing": {"type": "공급계약", "facts": [["체결계약명", "다른 계약"], ["계약상대", "BURNLEY BESS LIMITED"]]}}
        self.assertEqual(s.same_filing_aka([holding, sub, other]), 1)
        self.assertEqual((holding["aka"], sub.get("aka")), (["LS일렉트릭"], None))
        self.assertIn("LS일렉트릭 영국", s.queries(holding))
        cc = s.correction_check_of(holding)
        self.assertEqual((cc["company"], cc["aka"], cc["queries"]), ("LS지주", ["LS일렉트릭"], ["LS일렉트릭 영국 BESS", "LS일렉트릭 BESS 연장"]))
        art = {"title": "LS일렉트릭, 1217억 영국 ESS 계약 세 번째 연장", "text": "영국 Widow Hill BESS 프로젝트", "url": "https://n/ls", "date": "2026-12-21"}
        self.assertEqual(s.judge(cc, channels([art]), now=dt.datetime(2026, 12, 22, 7, 10, tzinfo=KST))[0], "관련 보도 있음")
        # 날짜가 다르면 붙이지 않는다
        late = {**holding, "aka": None, "published": "2026-12-22"}
        late.pop("sameFilingAs", None)
        self.assertEqual(s.same_filing_aka([late, sub]), 0)

    def test_material_correction_is_checked_for_its_own_coverage(self):
        # 두산에너빌리티 20261026800529(10-31 운영): 원 계약 기사는 있으나 정정(계약기간 종료일 +7개월) 기사는 따로 찾아야 했다
        now = dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST)
        fix = {"reason": "계약기간 종료일 변경", "changes": [["계약기간 - 종료일", "2029-07-01", "2030-01-28"]], "material": ["종료일 +7개월"]}
        row = {"id": "clue:ds", "kind": "단서", "company": "두산에너빌리티", "title": "두산에너빌리티 [기재정정]단일판매ㆍ공급계약체결",
               "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261026800529", "published": "2026-10-26",
               "terms": ["영광", "야월", "해상풍력"], "alts": {}, "verdict": "관련 보도 있음", "filing": {"type": "공급계약", "correction": fix}}
        cc = s.correction_check_of(row)
        self.assertEqual((cc["terms"], cc["must"], cc["since"], cc["queries"]),
                         (["연장"], ["영광", "야월"], "2026-10-26", ["두산에너빌리티 영광 야월", "두산에너빌리티 야월 연장"]))
        seen = []

        def get(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:
                seen.append(params["query"])
                return R(200, {"items": [
                    {"title": "두산에너빌리티, 영광 야월 해상풍력 EPC 5750억 수주", "description": "", "originallink": "https://n/old",
                     "pubDate": "Wed, 31 Dec 2025 09:00:00 +0900"},
                    {"title": "두산에너빌리티 해상풍력 공사기간 연장", "description": "신안 우이 해상풍력", "originallink": "https://n/other",
                     "pubDate": "Tue, 27 Oct 2026 09:00:00 +0900"}]})
            return R(200, content=b"<rss><channel></channel></rss>")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            rows, n = s.check_corrections([row], now=now, get=get, sleep=lambda x: None)
        got = rows[0]["correctionCheck"]
        self.assertEqual((n, seen, got["word"], got["verdict"]), (1, cc["queries"], "연장", "미보도 후보"))
        # 원 계약 기사(정정 전)는 판정에 안 세고, 다른 해상풍력(신안 우이) 연장 기사는 사업 낱말이 없어 약한 근거
        self.assertEqual([e["url"] for e in got["evidence"]], ["https://n/other"])
        self.assertIn("영광·야월 없음", got["evidence"][0]["why"])

        def hit(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:
                return R(200, {"items": [{"title": "두산에너빌리티, 영광 야월 해상풍력 계약기간 7개월 연장", "description": "",
                                          "originallink": "https://n/hit", "pubDate": "Thu, 29 Oct 2026 09:00:00 +0900"}]})
            return R(200, content=b"<rss><channel></channel></rss>")
        row.pop("correctionCheck")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            rows, _ = s.check_corrections([row], now=now, get=hit, sleep=lambda x: None)
        self.assertEqual(rows[0]["correctionCheck"]["verdict"], "관련 보도 있음")
        # 가이던스 정정(공정공시): '하향' 낱말, 실적 기사의 '매출 축소'는 근거가 아니고, 제목에 사업 낱말이 있는 기사가 앞
        guide = {"id": "clue:hm", "kind": "단서", "company": "현대차", "title": "현대자동차 · [기재정정]장래사업ㆍ경영계획(공정공시)",
                 "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261029800231", "published": "2026-10-29", "terms": ["가이던스"],
                 "alts": {}, "verdict": "관련 보도 있음",
                 "filing": {"type": "공정공시", "correction": {"reason": "2026년 가이던스 업데이트", "material": ["예상투자금액 -10%"]}}}
        self.assertEqual(s.correction_check_of(guide)["queries"], ["현대차 가이던스", "현대차 가이던스 하향"])

        def news(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:  # 10-31 운영에서 실제로 잡힌 제목들
                return R(200, {"items": [
                    {"title": "파업 차질 현실화…현대차, 3분기 영업익 늘었지만 매출 축소", "description": "연간 가이던스는 유지",
                     "originallink": "https://n/strike", "pubDate": "Thu, 29 Oct 2026 15:00:00 +0900"},
                    {"title": "현대차, 매출 줄었지만 영업익 증가…연간 목표 판매량은 '하향조정'", "description": "가이던스를 낮췄다",
                     "originallink": "https://n/hk", "pubDate": "Thu, 29 Oct 2026 16:00:00 +0900"},
                    {"title": "현대차, 2026년 연간 영업이익률 가이던스 하향 조정", "description": "",
                     "originallink": "https://n/g", "pubDate": "Fri, 30 Oct 2026 09:00:00 +0900"}]})
            return R(200, content=b"<rss><channel></channel></rss>")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            rows, _ = s.check_corrections([guide], now=now, get=news, sleep=lambda x: None)
        g = rows[0]["correctionCheck"]
        self.assertEqual((g["word"], g["verdict"], [e["url"] for e in g["evidence"]]), ("하향", "관련 보도 있음", ["https://n/g", "https://n/hk"]))
        # 사업 낱말의 다른 표기도 필수 낱말로 맞는다(11-03 운영: 영풍 생산중단 정정 '조업정지처분취소 소송 1심 판결' —
        # 「영풍, 석포제련소 10일 조업정지 취소소송 1심 승소」가 '생산 중단 없음'으로 약한 근거였다)
        yp = {"id": "clue:yp", "kind": "단서", "company": "영풍", "title": "영풍 [기재정정]생산중단", "published": "2026-11-02",
              "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261102800394", "terms": ["생산 중단"],
              "alts": {"생산 중단": ["생산 중단", "가동 중단", "생산중단", "조업정지", "조업 정지", "가동중단"]}, "verdict": "관련 보도 있음",
              "filing": {"type": "생산중단", "correction": {"reason": "조업정지처분취소 소송 1심 판결에 따른 정정", "material": ["사유에 해지·취소"]}}}

        def yp_news(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:
                return R(200, {"items": [{"title": "영풍, 석포제련소 10일 조업정지 취소소송 1심 승소 [공시pick]", "description": "",
                                          "originallink": "https://n/yp", "pubDate": "Mon, 02 Nov 2026 17:00:00 +0900"}]})
            return R(200, content=b"<rss><channel></channel></rss>")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            rows, _ = s.check_corrections([yp], now=dt.datetime(2026, 11, 3, 15, 10, tzinfo=KST), get=yp_news, sleep=lambda x: None)
        y = rows[0]["correctionCheck"]
        self.assertEqual((y["word"], y["verdict"], y["evidence"][0]["url"]), ("해지", "관련 보도 있음", "https://n/yp"))
        # 낱말 고르기: 해지 > 금액 > 기간, 취득완료로 당겨지면 '완료'
        self.assertEqual(s.change_word({"material": ["계약금액 -40%", "사유에 해지·취소"]}), "해지")
        self.assertEqual(s.change_word({"material": ["예상투자금액 -10%"]}), "감액")
        self.assertEqual(s.change_word({"material": ["취득예정일자 -36개월"], "reason": "취득완료(취득가액 및 취득일자 확정)에 따른 정정"}), "완료")
        self.assertIsNone(s.change_word({"changes": [["a", "1", "2"]]}))
        # 12-23 고려아연 올인원 니켈 정정(공정공시, 양산 2027→2028): 계획 일정이 뒤로 가면 '연기', 계약기간은 그대로 '연장'
        self.assertEqual(s.change_word({"material": ["추진일정 종료일 +12개월"]}, "공정공시"), "연기")
        self.assertIn("늦춰", s.CHANGE_WORDS["연기"])
        self.assertEqual(s.change_word({"material": ["계약기간 종료일 +7개월"]}, "단일판매ㆍ공급계약체결"), "연장")
        nickel = {"id": "clue:kz", "kind": "단서", "company": "고려아연", "title": "고려아연 · [기재정정]장래사업ㆍ경영계획(공정공시)",
                  "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261222800526", "published": "2026-12-22", "terms": ["올인원", "니켈"],
                  "alts": {}, "verdict": "관련 보도 있음",
                  "filing": {"type": "공정공시", "correction": {"reason": "추진일정 변경", "material": ["추진일정 종료일 +12개월"]}}}
        self.assertEqual(s.correction_check_of(nickel)["queries"], ["고려아연 올인원 니켈", "고려아연 니켈 연기"])
        # 12-24: 끝 날짜가 미정이 된 정정(두산에너빌리티 카자흐스탄 복합화력)은 '지연'으로 찾는다
        self.assertEqual(s.change_word({"material": ["계약기간 종료일 미정으로 바뀜"]}, "단일판매ㆍ공급계약체결"), "지연")
        self.assertIn("연기", s.CHANGE_WORDS["지연"])
        self.assertIn("미정", s.CHANGE_WORDS["지연"])
        self.assertEqual(s.change_word({"material": ["계약기간 확정"]}), "착공")  # 착공지시서 수령으로 기간이 정해짐
        # 12-12 포스코홀딩스 MinPos 지분 취득 정정: 취득예정일자가 정해짐 → 거래 마무리('완료'), 계약기간이 섞이면 그대로 착공
        self.assertEqual(s.change_word({"material": ["취득예정일자 확정"]}, "타법인주식취득"), "완료")
        self.assertIn("마무리", s.CHANGE_WORDS[s.change_word({"material": ["취득예정일자 확정"]})])
        self.assertEqual(s.change_word({"material": ["계약기간 - 시작일 확정", "취득예정일자 확정"]}), "착공")
        self.assertEqual(s.change_word({"material": ["사유에 소송·판결"]}), "판결")  # 11-11 영풍 조업정지 취소소송 1심 정정
        self.assertIn("승소", s.CHANGE_WORDS["판결"])
        self.assertIsNone(s.change_word({"material": ["계약상대 공개(현대건설)", "공시유보 해제"]}))  # 기사는 상대 이름을 쓴다
        # 미보도 후보(원 공시도 못 찾음)·큰 변경 없음·사업 낱말 없음은 다시 찾지 않는다
        for other in ({**row, "verdict": "미보도 후보"}, {**row, "filing": {"correction": {"material": []}}}, {**row, "terms": ["수주", "공급계약"]}):
            self.assertEqual(s.check_corrections([dict(other)], now=now, get=get, sleep=lambda x: None)[1], 0)

    def test_without_naver_everything_is_unconfirmed(self):
        def get(url, params=None, headers=None, timeout=None):
            return R(200, content=b"<rss><channel></channel></rss>")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "", "NAVER_CLIENT_SECRET": ""}):
            rows = s.screen(s.select(CLUES, STATS, now=NOW), now=NOW, get=get, sleep=lambda x: None)
        self.assertTrue(all(r["verdict"] == "미확인" for r in rows))

    def test_lawsuit_filing_is_rechecked_with_case_name_and_outcome(self):
        facts = [["사건의명칭", "주주대표소송(손해배상)"], ["사건번호", "2025가합10683"],
                 ["판결ㆍ결정내용", "[주문] 1. 원고 공동소송참가인의 공동소송참가신청을 각하한다. 2. 원고의 주위적 및 예비적 청구를 모두 기각한다."]]
        row = {"id": "clue:kz", "kind": "단서", "company": "고려아연", "title": "고려아연 · 소송등의판결ㆍ결정", "terms": ["소송등의판결"],
               "alts": {}, "numbers": [], "ratios": [], "unit": "", "strength": 3, "verdict": "미보도 후보",
               "queries": ["고려아연 소송등의판결"], "filing": {"type": "소송판결", "facts": facts}}
        terms, alts = s.lawsuit_terms(row)
        self.assertEqual(terms, ["주주대표소송", "기각"])  # 기각 is the main ruling here; 각하 was only for the joint-party motion
        self.assertIn("손해배상", alts["주주대표소송"])
        self.assertIn("승소", alts["기각"])

        def get(url, params=None, headers=None, timeout=None):
            if "naverapihub" in url:
                hit = "주주대표소송" in params["query"]
                items = [{"title": "고려아연 8300억 주주대표소송 1심 기각…영풍, 즉각 항소", "description": "", "originallink": "https://n/kz",
                          "pubDate": "Thu, 22 Oct 2026 15:00:00 +0900"}] if hit else []
                return R(200, {"items": items})
            return R(200, content=b"<rss><channel></channel></rss>")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            out, n = s.recheck_lawsuits([row], now=NOW, get=get, sleep=lambda x: None)
        self.assertEqual(n, 1)
        self.assertEqual(out[0]["verdict"], "미확인")
        self.assertEqual(out[0]["queries"], ["고려아연 2025가합10683", "고려아연 주주대표소송"])
        self.assertEqual((out[0]["firstVerdict"], out[0]["firstQueries"]), ("미보도 후보", ["고려아연 소송등의판결"]))
        self.assertEqual(out[0]["filing"]["type"], "소송판결")

    def test_appeal_filing_is_searched_and_matched_by_case_name_and_appeal_12_20(self):
        # 12-20 04:47 심사: 고려아연 「신주발행무효의 소에 대한 상고」(원고 유한회사 와이피씨, 사건번호 칸 없음)를 사건 이름 전체로 찾아 미확인.
        # 12-16 딜사이트 「고려아연, 신주발행무효 소송 상고심 피소 外」가 있었다
        facts = [["사건의명칭", "신주발행무효의 소에 대한 상고"], ["원고ㆍ신청인", "유한회사 와이피씨"]]
        c = {"id": "clue:kz2", "company": "고려아연", "title": "고려아연 [기재정정]주요사항보고서(소송등의제기)",
             "filing": {"type": "소송제기", "facts": facts}, "numbers": [], "unit": "", "since": "2026-12-16"}
        terms, alts = s.lawsuit_terms(c)
        self.assertEqual(terms, ["신주발행무효", "상고"])
        self.assertIn("신주발행 무효", alts["신주발행무효"])
        c.update(terms=terms, alts=alts)
        self.assertEqual(s.queries(c), ["고려아연 신주발행무효", "고려아연 신주발행무효 상고"])
        now = dt.datetime(2026, 12, 20, 4, 47, tzinfo=KST)
        hit = {"title": "고려아연, 신주발행무효 소송 상고심 피소 外", "url": "d1", "date": "2026-12-16", "text": "고려아연 신주발행무효 소송"}
        verdict, ev = s.judge(c, channels([hit]), now=now)
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertIn("사건 이름·상고", ev[0]["why"])
        # 제목에 상고가 없는 다른 소송 기사는 여전히 미확인
        other = {"title": "고려아연 신주발행무효 소송 1심 판결", "url": "d2", "date": "2026-12-16", "text": "고려아연 소송"}
        self.assertEqual(s.judge(c, channels([other]), now=now)[0], "미확인")

    def test_group_headline_short_names_count_when_the_body_names_the_company(self):
        # 10-28 아이뉴스24 「0%→19.87%로 뛴 美 관세…세아·현대, 국제무역법원 제소」 — 10-31 운영에서 세아제강·현대제철 소송이
        # '본문에만' 약한 근거로 미보도 후보(A)에 남았다
        art = {"title": "0%→19.87%로 뛴 美 관세…세아·현대, 국제무역법원 제소", "url": "https://www.inews24.com/view/2020330", "date": "2026-10-28",
               "text": "세아제강과 현대제철이 미국 국제무역법원(CIT)에 소송을 냈다."}
        now = dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST)
        for who in ("세아제강", "현대제철"):
            c = {"id": f"cl:{who}", "company": who, "terms": ["국제무역법원", "소송"], "alts": {"소송": ["소송", "제소", "판결", "항소"]},
                 "numbers": [], "unit": "", "strict": True, "generic": [], "since": "2026-10-20", "title": "x"}
            verdict, ev = s.judge(c, channels([art]), now=now)
            self.assertEqual((verdict, ev[0]["why"]), ("관련 보도 있음", "제목에 회사·낱말(국제무역법원, 소송) — 동일 사건 미확정"), who)
        # 줄임만 있고 본문에 정식 이름이 없으면 그 회사로 보지 않는다(현대 → 현대차·현대모비스일 수 있음)
        other = {**art, "text": "현대자동차그룹 계열사가 소송을 냈다."}
        c = {"id": "cl:h", "company": "현대제철", "terms": ["국제무역법원", "소송"], "alts": {"소송": ["소송", "제소"]}, "numbers": [], "unit": "",
             "strict": True, "generic": [], "since": "2026-10-20", "title": "x"}
        self.assertEqual(s.judge(c, channels([other]), now=now)[0], "미보도 후보")
        self.assertFalse(s.company_in_title("현대제철", "현대차, 국제무역법원 제소", "현대제철도"))  # '현대차'의 '현대'는 줄임이 아님

    def test_supply_chain_is_not_a_supply_deal_12_22(self):
        # 12-22 운영: EU TED 스페인 승용차 공동구매 낙찰(현대차 스페인 법인, 계약 12-16)의 근거가 공급망 기사였다
        c = {"id": "ted:888119-2026", "company": "현대차", "terms": ["스페인", "수주"],
             "alts": {"수주": ["수주", "입찰", "낙찰", "공급", "계약"]}, "must": ["스페인"],
             "numbers": [], "unit": "", "strict": True, "generic": ["스페인"], "since": "2026-12-21", "title": "x"}
        now = dt.datetime(2026, 12, 22, 12, 50, tzinfo=KST)
        chain = {"title": "프랑스, 한국산 車부품에 제동…현대차·기아 유럽 공급망 변수", "url": "https://www.example.co.kr/c", "date": "2026-12-22",
                 "text": "현대차는 스페인 등 유럽 판매를 늘려 왔다."}
        self.assertEqual(s.judge(c, channels([chain]), now=now)[0], "미보도 후보")
        deal = {"title": "현대차, 스페인 정부 관용차 공급 계약", "url": "https://www.example.co.kr/d", "date": "2026-12-22", "text": "스페인 정부"}
        self.assertEqual(s.judge(c, channels([chain, deal]), now=now)[0], "관련 보도 있음")
        self.assertEqual(s.event_text("유럽 공급망 변수 · 부품 공급"), "유럽 · 변수 · 부품 공급")

    def test_india_must_word_ignores_vehicle_delivery_12_22(self):
        # 12-22 운영: '현대차 인도 부지'(인도 법인 NSE 공시) 항목에 「현대차 울산EV공장…빈 땅에서…」가 앞선 기사로 붙었다.
        # 본문 '고객 인도'(출고)가 필수 낱말 '인도'(나라)로 맞았다
        c = {"id": "nse:x", "company": "현대차", "terms": ["인도", "부지"], "alts": {"부지": ["부지", "땅", "용지", "토지"]}, "must": ["인도"],
             "numbers": [], "unit": "", "strict": True, "generic": ["인도"], "since": "2026-12-21", "title": "x"}
        now = dt.datetime(2026, 12, 22, 12, 50, tzinfo=KST)
        ulsan = {"title": "현대차, 울산EV공장 빈 땅에 출고센터…내년 고객 인도 시작", "url": "https://www.example.co.kr/u", "date": "2026-12-22",
                 "text": "신차 인도 지연을 줄이고 3개월 인도분을 소화한다."}
        self.assertEqual(s.judge(c, channels([ulsan]), now=now)[0], "미보도 후보")
        self.assertEqual(s.earlier_coverage(c, [("naver", "2026-12-01", {**ulsan, "date": "2026-12-01"})]), [])
        india = {"title": "현대차 인도법인, 푸네 공장 옆 부지 추가 확보", "url": "https://www.example.co.kr/i", "date": "2026-12-22", "text": "현대차 인도 법인이…"}
        self.assertEqual(s.judge(c, channels([ulsan, india]), now=now)[0], "관련 보도 있음")
        self.assertEqual(len(s.earlier_coverage(c, [("naver", "2026-12-01", {**india, "date": "2026-12-01"})])), 1)
        for t in ["현대차 인도법인", "인도에서 판매", "대인도 수출", "인도식", "인도 일본 협력", "인도 정부"]:
            self.assertIn("인도", s.must_text(t), t)
        for t in ["고객 인도를 시작", "차량 인도", "인도받은", "인도 시점", "인도네시아 공장", "인도일정"]:
            self.assertNotIn("인도", s.must_text(t), t)

    def test_australia_case_needs_australia_in_article_12_22(self):
        # 12-22 운영: 호주 사건 698 종료재심 장관 결정(KG스틸)에 「[모닝 리포트] "KG스틸, 中 철강 반덤핑 수혜…"」가 앞선 기사로 붙었다.
        # '호주'가 사건 낱말이라 제목에 회사와 '반덤핑'만 있으면 다른 나라 반덤핑 기사도 같은 건이 됐다 — 호주는 지명(places)·필수 낱말(must)
        import radar_press_check as rpc
        hint = {"who": "KG스틸", "terms": ["호주", "반덤핑"], "places": ["호주"], "must": ["호주"],
                "alts": {"반덤핑": ["반덤핑", "덤핑"], "호주": ["호주", "濠", "오스트레일리아"]}}
        now = dt.datetime(2026, 12, 22, 21, 31, tzinfo=KST)
        c = rpc.candidates([{"id": "au-trn:2026/158", "tier": "B", "watch": "trade-remedy", "fact": "698", "date": "2026-12-22T09:13:00+09:00",
                             "check": hint}], now=now)[0]
        china = {"title": "[모닝 리포트] \"KG스틸, 中 철강 반덤핑 수혜…4분기 영업이익 흑자전환\"", "url": "https://www.example.co.kr/c",
                 "date": "2026-12-22", "text": "중국산 철강 반덤핑 관세로 KG스틸 수혜가 예상된다."}
        self.assertEqual(s.judge(c, channels([china]), now=now)[0], "미보도 후보")
        self.assertEqual(s.earlier_coverage(c, [("naver", "2026-12-18", {**china, "date": "2026-12-18"})]), [])
        au = {"title": "濠, 한국산 도금강판 반덤핑 5년 연장…KG스틸 영향", "url": "https://www.example.co.kr/a", "date": "2026-12-22",
              "text": "호주 무역구제위원회가…"}
        self.assertEqual(s.judge(c, channels([china, au]), now=now)[0], "관련 보도 있음")
        # 예전 대조(호주가 사건 낱말)는 중국 기사를 같은 건으로 셌다
        old = rpc.candidates([{"id": "au-trn:2026/158", "tier": "B", "watch": "trade-remedy", "fact": "698", "date": "2026-12-22T09:13:00+09:00",
                               "check": {"who": "KG스틸", "terms": ["호주", "반덤핑"], "alts": {"반덤핑": ["반덤핑", "덤핑"]}}}], now=now)[0]
        self.assertEqual(s.judge(old, channels([china]), now=now)[0], "관련 보도 있음")

    def test_import_brands_are_searched_and_matched_by_brand_name_12_07(self):
        # 12-07 운영: 벤츠 E 200 AV 등 타이어 무상수리(대상 18,386대) 알림이 '메르세데스-벤츠 코리아 E'로 찾고 제목에 법인 이름이 없어 '기사 없음'
        c = {"id": "grts:4910", "company": "메르세데스-벤츠 코리아", "terms": ["E클래스", "무상수리"],
             "alts": {"E클래스": ["E클래스", "E-클래스", "E200", "E 200"], "무상수리": ["무상수리", "무상 수리"]}, "must": ["E클래스"],
             "numbers": [], "unit": "", "strict": True, "generic": [], "since": "2026-12-01", "title": "x"}
        self.assertEqual(s.queries(c)[0], "벤츠 E클래스")
        art = {"title": "벤츠 E200 등 1만8천대 타이어 무상수리", "url": "https://www.example.co.kr/1", "date": "2026-12-06", "text": "메르세데스-벤츠 코리아가…"}
        verdict, ev = s.judge(c, channels([art]), now=dt.datetime(2026, 12, 7, 15, 0, tzinfo=KST))
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertTrue(s.company_in_text("BMW코리아", "BMW 523d V벨트 무상수리"))
        self.assertEqual(s.queries({**c, "company": "현대차", "terms": ["K8", "무상수리"], "alts": {}, "must": []})[0], "현대차 K8")   # 법인 이름 그대로인 곳은 그대로

    def test_sports_articles_are_not_coverage_11_30(self):
        # 11-30: KT 6-K 항목에 「…지명권 승자는 KT·현대모비스」(한겨레 스포츠 — 프로농구 드래프트)가 앞선 기사로 붙었다
        now = dt.datetime(2026, 11, 30, 12, 50, tzinfo=KST)
        c = {"id": "edgar:x", "company": "현대모비스", "terms": ["KT", "계약"], "alts": {}, "numbers": [], "unit": "", "strict": True, "generic": [],
             "since": "2026-11-24", "title": "x"}
        ball = {"title": "“절에 가고” “부적 달고”…간절했던 지명권 승자는 KT·현대모비스", "url": "https://www.hani.co.kr/arti/sports/basketball/1286438.html",
                "date": "2026-11-25", "text": "프로농구 신인 드래프트에서 KT와 현대모비스가…"}
        verdict, ev = s.judge(c, channels([ball]), now=now)
        self.assertEqual((verdict, ev), ("미보도 후보", []))
        biz = {**ball, "title": "현대모비스, KT와 지분 맞교환 계약 정리", "url": "https://www.hani.co.kr/arti/economy/car/1.html", "text": "현대모비스와 KT가 계약…"}
        self.assertEqual(s.judge(c, channels([biz]), now=now)[0], "관련 보도 있음")
        self.assertTrue(s.sports_article({"url": "https://sports.donga.com/article/1", "title": "x"}))
        self.assertTrue(s.sports_article({"url": "https://n.news.naver.com/x", "title": "KBL 현대모비스 3연승"}))
        self.assertFalse(s.sports_article({"url": "https://www.etnews.com/2026/1", "title": "현대차 노조, 파업 시즌 돌입"}))

    def test_counterparty_deal_headline_words(self):
        # 12-11 운영: 여천NCC 「영업양수결정」(한화솔루션 여수 PE)이 '미보도 후보' — 기사 제목은 '인수·매각'이 아니라 '투입·통합'으로 썼다.
        # 레이더(digest.mjs)가 타사 공시 양수도 항목의 '인수' 낱말 묶음을 넓혀 보낸다(통합·재편·출자·양수·양도 …)
        art = {"title": "한화솔루션, 여천NCC에 2725억 투입…석화 통합 속도", "url": "https://example.com/news/1", "date": "2026-12-11",
               "text": "한화솔루션이 여수 PE 사업을 여천NCC에 넘기는 석유화학 재편을 진행한다."}
        now = dt.datetime(2026, 12, 11, 21, 30, tzinfo=KST)
        old = {"id": "dcp:20261211000375", "company": "한화솔루션", "terms": ["인수"], "alts": {"인수": ["인수", "매각", "M&A"]}, "must": ["여천NCC"],
               "numbers": [], "unit": "", "strict": True, "generic": [], "since": "2026-12-11", "title": "x"}
        self.assertEqual(s.judge(old, channels([art]), now=now)[0], "미보도 후보")
        deal = ["인수", "매각", "M&A", "양수", "양도", "넘겨", "넘긴", "넘기", "통합", "재편", "출자", "합병", "분할", "이관", "사업 이전", "구조조정"]
        verdict, ev = s.judge({**old, "alts": {"인수": deal}}, channels([art]), now=now)
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertTrue(ev[0]["why"].startswith("제목에 회사·낱말(인수)"))
        # 공시 회사(must)가 없는 기사는 여전히 다른 건일 수 있다
        other = {**art, "title": "한화솔루션, 태양광 사업 통합 속도", "text": "한화솔루션이 태양광 사업을 재편한다."}
        self.assertEqual(s.judge({**old, "alts": {"인수": deal}}, channels([other]), now=now)[0], "미보도 후보")

    def test_roundup_headline_counts_when_the_body_names_the_item(self):
        # 11-30 운영: 일본 수산화칼륨 일몰 연장 항목에 묶음 기사 「…日 반덤핑 3건 최종 결정」이 '본문에만'으로 붙어 미보도 후보
        art = {"title": "LG화학은 제외, 포스코·KG스틸·유니드는 관세 유지…日 반덤핑 3건 최종 결정", "url": "https://sateconomy.co.kr/news/view/1",
               "date": "2026-11-29", "text": "일본 재무성이 한국산 수산화칼륨에 대한 반덤핑 관세 부과 기간을 연장했다."}
        now = dt.datetime(2026, 11, 30, 8, 50, tzinfo=KST)
        c = {"id": "jptr:ka20261127-3", "company": "수산화칼륨", "terms": ["일본", "반덤핑"], "alts": {"일본": ["일본", "日"], "반덤핑": ["반덤핑", "덤핑"]},
             "numbers": [], "unit": "", "strict": True, "generic": [], "since": "2026-11-24", "title": "x"}
        verdict, ev = s.judge(c, channels([art]), now=now)
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertTrue(ev[0]["why"].startswith("묶음 기사(제목 '3건')"))
        # 'N건'이 없는 제목은 예전처럼 약한 근거
        plain = {**art, "title": "LG화학은 제외, 포스코·KG스틸·유니드는 관세 유지…日 반덤핑 최종 결정"}
        verdict, ev = s.judge(c, channels([plain]), now=now)
        self.assertEqual((verdict, ev[0]["why"][:4]), ("미보도 후보", "본문에만"))
        # 필수 낱말이 있는 항목(사업장 지명 등)은 묶음 기사도 본문에 그 낱말이 있어야 관련 보도(11-30)
        c_must = {**c, "must": ["울산"]}
        verdict, ev = s.judge(c_must, channels([art]), now=now)
        self.assertEqual((verdict, ev[0]["why"][:4]), ("미보도 후보", "본문에만"))
        verdict, _ = s.judge(c_must, channels([{**art, "text": art["text"] + " 울산 공장 제품이다."}]), now=now)
        self.assertEqual(verdict, "관련 보도 있음")
        self.assertEqual(s.roundup_title("리콜 12만3000건"), "")      # 큰 수·숫자 뒤 낱말은 묶음이 아님
        self.assertEqual(s.roundup_title("수출 2.5건"), "")
        self.assertEqual(s.roundup_title("반덤핑 3건 확정"), "3건")
        # 조사 '에'·'로'·'에도'(11-30: 본문 '한국산 수산화칼륨에 대한'을 이름으로 못 봤다) — 이름 뒤에 다른 글자가 붙으면 여전히 아님
        self.assertTrue(s.company_in_text("수산화칼륨", "한국산 수산화칼륨에 대한 관세"))
        self.assertTrue(s.company_in_text("현대제철", "현대제철로 넘어간"))
        self.assertFalse(s.company_in_text("LS", "LS에코에너지가"))
        # 12-23 운영: LS지주 타법인주식취득 정정에 LS증권 리포트 기사(「LS證 "…"」·「"…목표가 유지"-LS」)가 붙었다
        self.assertFalse(s.company_in_text("LS지주", 'LS證 "한국금융지주, 카디프생명 인수 재무 영향 미미…중장기 시너지"'))
        self.assertFalse(s.company_in_text("LS지주", '"한국금융지주, 카디프생명 인수에도 재무부담 미미… 목표가 유지"-LS'))
        self.assertFalse(s.company_in_text("현대차", "현대차證, 목표가 상향"))
        self.assertTrue(s.company_in_text("LS지주", "LS, 美 전선 자회사 지분 인수"))
        self.assertTrue(s.company_in_text("LS지주", '"지분 인수 마무리" LS-LS일렉트릭'))
        self.assertTrue(s.company_in_text("포스코", "포스코 - 제철소 화재"))

    def test_business_report_number_clue_takes_its_numbers_from_the_note(self):
        # 11-22 운영 단서(clues.json a2a371769b1f77c0): 제목 'SK이노베이션 · 해외판매'에 숫자가 없어 숫자 대조 없이 '미보도 후보'
        clue = {"id": "a2a371769b1f77c0", "team": "전력·에너지", "published": "2026-11-16", "source": "DART_METRIC",
                "title": "SK이노베이션 · 해외판매", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261116000957",
                "companies": ["SK이노베이션"], "tier": "공개 원자료 추적",
                "note": "동일 회계기간·단위 DART 기재 수치 5643930 → 5090699 (백만원), 실제 제품 출하량·사업 확정 아님"}
        c = s.from_clue(clue)
        self.assertEqual(c["title"], "SK이노베이션 · 해외판매 숫자 5,643,930 → 5,090,699 (백만원)")
        self.assertEqual(c["unit"], "백만원")
        self.assertIn("5조907억", c["numbers"])
        self.assertIn("5조6439억", c["numbers"])
        self.assertIn("9.8%", c["ratios"])
        self.assertEqual(c["terms"][0], "해외판매")
        # 설명에 숫자가 없거나 다른 원천이면 그대로
        self.assertEqual(s.from_clue({**clue, "note": None})["numbers"], [])
        self.assertEqual(s.from_clue({**clue, "source": "DART"})["title"], "SK이노베이션 · 해외판매")

    def test_spaced_table_cell_is_joined_before_query_12_18(self):
        # 12-18 07:10 미보도 후보: '금호석유화학 · 운 송/서비스' — '운'·'송'이 한 글자라 빠지고 "금호석유화학 서비스"로 찾았다
        clue = {"id": "3cc5591e", "team": "화학·소재", "published": "2026-11-16", "source": "DART_METRIC", "companies": ["금호석유화학"],
                "tier": "공개 원자료 추적", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261116001188",
                "title": "금호석유화학 · 운 송/서비스 — 공식 2025→2026 동일기간·단위 숫자 6757 → 8402 (백만원)"}
        c = s.from_clue(clue)
        self.assertEqual(c["id"], "clue:3cc5591e")                       # 후보 id는 그대로(새 항목으로 다시 뜨지 않게)
        self.assertIn("운송/서비스", c["title"])
        self.assertEqual(c["terms"][0], "운송")
        self.assertTrue(all("운송" in q for q in s.queries(c)), s.queries(c))
        # 여러 글자 낱말 사이 한 글자(및·등)는 붙이지 않는다
        self.assertEqual(s.SPACED_CELL.sub(lambda m: m.group(0).replace(" ", ""), "임원 및 주요주주 · 매 출 액/기 타"), "임원 및 주요주주 · 매출액/기타")
        self.assertIn("운 송", s.from_clue({**clue, "source": "DART"})["title"])   # 다른 원천은 그대로

    def test_metric_clue_with_decimal_values_12_24(self):
        # 12-24 08:36 미보도 후보: '고려아연 · 금 — … 숫자 9.29 → 7.34 (톤) · 생산실적 표(지배회사)' — 소수를 못 읽어 수치 대조가 없었고
        # 표 머리의 보고 주체까지 낱말로 써서 "고려아연 생산실적 지배회사"로 찾았다
        clue = {"id": "c43bd7f4", "team": "철강·비철", "published": "2026-11-16", "source": "DART_METRIC", "companies": ["고려아연"],
                "tier": "공개 원자료 추적", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261116000994",
                "title": "고려아연 · 금 — 공식 2025→2026 동일기간·단위 숫자 9.29 → 7.34 (톤) · 생산실적 표(지배회사)"}
        c = s.from_clue(clue)
        self.assertEqual(c["unit"], "톤")
        self.assertEqual(c["numbers"], ["7.34", "9.29"])
        self.assertEqual(c["ratios"], ["21.0%"])
        self.assertEqual(c["terms"], ["생산실적"])
        self.assertFalse(any("지배회사" in q for q in s.queries(c)), s.queries(c))
        # 낱말이 남는 표 칸은 숫자 뒤 표 이름을 쓰지 않는다
        tire = s.from_clue({**clue, "companies": ["한국타이어"],
                            "title": "한국타이어앤테크놀로지 · 생산설비 — 공식 2025→2026 동일기간·단위 숫자 65510 → 43158 (백만원) · 생산실적 표(기타부문-일반기계)"})
        self.assertEqual(tire["terms"], ["생산설비"])
        self.assertIn("655억", tire["numbers"])

    def test_metric_clue_words_only_in_article_body_are_not_coverage_12_20(self):
        # 12-20 03:13 심사: '금호석유화학 · 운송/서비스' 6757→8402(백만원)가 자회사 석탄 붕괴 사고 기사(본문 '운송·서비스')로 '관련 보도 있음'
        clue = {"id": "3cc5591e", "team": "화학·소재", "published": "2026-11-16", "source": "DART_METRIC", "companies": ["금호석유화학"],
                "tier": "공개 원자료 추적", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261116001188",
                "title": "금호석유화학 · 운 송/서비스 — 공식 2025→2026 동일기간·단위 숫자 6757 → 8402 (백만원)"}
        c = s.from_clue(clue)
        now = dt.datetime(2026, 12, 20, 3, 13, tzinfo=KST)
        accident = {"title": "[사이렌] 금호석유화학 종속사서 석탄 붕괴 참변…1명 사망", "url": "k1", "date": "2026-12-03",
                    "text": "금호티앤엘은 운송 서비스와 석탄 하역을 맡는다"}
        verdict, ev = s.judge(c, channels([accident]), now=now)
        self.assertEqual(verdict, "미보도 후보")
        self.assertIn("본문에만", ev[0]["why"])
        # 제목에 사업 낱말이 있거나, 기사에 수치(84억·24.3%)가 있으면 그대로 관련 보도
        for art in [{**accident, "url": "k2", "title": "금호석유화학 운송 매출 늘었다"},
                    {**accident, "url": "k3", "text": "금호석유화학 운송 서비스 매출이 84억원으로 늘었다"},
                    {**accident, "url": "k4", "text": "금호석유화학 운송 서비스 매출이 24.3% 늘었다"}]:
            with self.subTest(url=art["url"]):
                self.assertEqual(s.judge(c, channels([art]), now=now)[0], "관련 보도 있음")
        # 다른 단서(공시)는 본문 낱말 두 개면 그대로 관련 보도
        other = {**c, "source": "DART", "kind": "단서"}
        self.assertEqual(s.judge(other, channels([accident]), now=now)[0], "관련 보도 있음")
        # 수치 변화(사업의 내용 표)도 같은 규칙
        stat = next(r for r in s.select(CLUES, STATS, now=NOW) if r["id"] == "stat:s1")
        body = {"title": "LS일렉트릭 구자균 회장의 북미 승부수", "text": "부산 사업장 초고압변압기 증설", "url": "l1", "date": "2026-10-26"}
        self.assertEqual(s.judge(stat, channels([body]), now=NOW)[0], "미보도 후보")
        self.assertEqual(s.judge(stat, channels([{**body, "text": "부산 초고압변압기 생산 4840억 규모"}]), now=NOW)[0], "관련 보도 있음")

    def test_metric_table_and_sector_words_alone_are_not_coverage_12_20(self):
        # 12-20 04:15 심사: 'LS일렉트릭 생산능력 (LS이모빌리티솔루션 / 전력 / 청주 / EV-Relay)'가 표 이름·부문 낱말만 겹친
        # 회장 경영 기사(제목 '전력기기')로 '관련 보도 있음'
        stats = {"items": [{"id": "e1", "team": "전력·에너지", "company": "LS일렉트릭",
                            "label": "LS일렉트릭 생산능력 (LS이모빌리티솔루션 / 전력 / 청주 / EV-Relay)",
                            "period": "2025→2026 09월 누적", "current": "37935", "prior": "26132", "unit": "백만원",
                            "changePercent": 45.2, "strength": 120, "source": "DART 분기·반기 사업의 내용",
                            "sourceUrls": ["https://dart.fss.or.kr/z"]}]}
        stat = next(r for r in s.select({"clues": []}, stats, now=NOW) if r["id"] == "stat:e1")
        art = {"title": "구자균 LS일렉트릭 회장의 '북미 승부수'…전력기기 슈퍼사이클", "url": "e1", "date": "2026-10-26",
               "text": "LS일렉트릭은 전력기기 생산능력을 늘리고 있다"}
        verdict, ev = s.judge(stat, channels([art]), now=NOW)
        self.assertEqual(verdict, "미보도 후보")
        self.assertIn("표 이름·부문 낱말", ev[0]["why"])
        # 사업장·품목 낱말(청주·이모빌리티)이 있거나 수치가 있으면 그대로 관련 보도
        for a in [{**art, "url": "e2", "text": "LS이모빌리티솔루션 청주 공장 생산능력을 늘렸다"},
                  {**art, "url": "e3", "text": "전력기기 생산능력이 379억원으로 늘었다"}]:
            with self.subTest(url=a["url"]):
                self.assertEqual(s.judge(stat, channels([a]), now=NOW)[0], "관련 보도 있음")

    def test_metric_plant_cell_is_searched_by_place_and_plant_12_20(self):
        # 12-20 03:25 심사: '기아 · 완성차/인도공장' 생산능력 273,000→324,000대를 앞 칸 '완성차'로 "기아 완성차"를 찾아 미보도 후보 —
        # 11-13 「기아, 인도에 20억달러 추가 투자… 제2공장 신설」이 있었다
        clue = {"id": "70184b069323c2b8", "team": "자동차", "published": "2026-11-16", "source": "DART_METRIC", "companies": ["기아"],
                "tier": "취재 단서·단독 미확정", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261116001529",
                "title": "기아 · 완 성 차/인도공장 — 공식 2025→2026 동일기간·단위 숫자 273000 → 324000 (대)"}
        c = s.from_clue(clue)
        self.assertEqual((c["terms"], c["must"], s.queries(c)), (["인도", "공장"], ["공장"], ["기아 인도", "기아 인도 공장"]))
        now = dt.datetime(2026, 12, 20, 3, 25, tzinfo=KST)
        plant = {"title": "기아, 인도에 20억달러 추가 투자… 제2공장 신설", "text": "기아가 인도 아난타푸르에 두 번째 공장을 짓는다",
                 "url": "p1", "date": "2026-11-13"}
        self.assertEqual(s.judge(c, channels([plant]), now=now)[0], "관련 보도 있음")
        # '인도'가 차량 인도(배송)인 기사는 '공장'이 없어 근거가 아니다
        delivery = {"title": "기아 EV4 첫 고객 인도", "text": "기아가 전기차 EV4를 고객에게 인도했다", "url": "p2", "date": "2026-12-01"}
        self.assertEqual(s.judge(c, channels([delivery]), now=now)[0], "미보도 후보")
        # 다른 칸(지명·품목)은 그대로
        ls = s.from_clue({**clue, "companies": ["LS일렉트릭"], "title": "엘에스일렉트릭 · 부산/초고압변압기 — 공식 숫자 1 → 2 (억원)"})
        self.assertEqual((ls["terms"][:2], ls.get("must")), (["부산", "초고압변압기"], None))

    def test_dart_list_stake_report_is_searched_by_stake_words_12_18(self):
        clue = {"id": "x1", "team": "전력·에너지", "published": "2026-12-15", "source": "DART", "companies": ["두산에너빌리티"],
                "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261215000001", "tier": "공개 원자료 추적",
                "title": "두산에너빌리티 · 주식등의대량보유상황보고서(일반)"}
        c = s.from_clue(clue)
        self.assertEqual(c["terms"][0], "지분")
        self.assertFalse(any("대량보유상황" in q or "일반" in q.split() for q in s.queries(c)), s.queries(c))

    def test_stake_filing_clue_is_searched_by_holder_and_stake_12_12(self):
        # 12-12 운영: '영풍 · 대량보유(5%) · 영풍개발 +0.13%p'가 회사 이름을 지운 '개발'로 "영풍 개발"을 찾았다
        base = {"id": "a47ece68528d3173", "team": "철강·비철", "published": "2026-12-03", "source": "DART 지분공시",
                "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261203000018", "companies": ["영풍"], "tier": "공개 원자료 추적"}
        c = s.from_clue({**base, "title": "영풍 · 대량보유(5%) · 영풍개발 +0.13%p"})
        self.assertEqual((c["terms"], c["must"], c["since"], s.queries(c)), (["영풍개발", "지분"], ["영풍개발"], "2026-12-03",
                                                                          ["영풍 영풍개발", "영풍 영풍개발 지분"]))
        insider = s.from_clue({**base, "title": "영풍 · 임원·주요주주 · 장세환(10%이상주주) +1.47%p"})
        self.assertEqual(insider["terms"], ["장세환", "지분"])
        self.assertEqual(s.from_clue({**base, "companies": ["현대모비스"], "title": "현대모비스 · 대량보유(5%) · 기아 +0.33%p"})["terms"], ["기아", "지분"])
        self.assertEqual(s.from_clue({**base, "companies": ["현대차"], "title": "현대차 · 대량보유(5%) · 국민연금공단 -1.02%p"})["alts"]["국민연금공단"],
                         ["국민연금공단", "국민연금"])
        # 12-18: 증감 0 보고('비율 그대로')도 보고자 이름만으로 찾는다
        zero = s.from_clue({**base, "companies": ["금호석유화학"], "title": "금호석유화학 · 임원·주요주주 · 홍길동(비등기임원 부사장 사실상지배주주) 비율 그대로"})
        self.assertEqual((zero["terms"], zero["must"]), (["홍길동", "지분"], ["홍길동"]))
        self.assertEqual(s.from_clue({**base, "companies": ["KG스틸"], "title": "KG스틸 · 대량보유(5%) · KG에코솔루션 비율 그대로"})["terms"], ["KG에코솔루션", "지분"])
        # 보고자가 그 회사 자신이면 지금처럼 제목 낱말
        self.assertNotEqual(s.from_clue({**base, "title": "영풍 · 대량보유(5%) · 영풍 +0.10%p"}).get("must"), ["영풍"])
        ch = lambda *items: channels([{"title": t, "text": d, "date": "2026-12-03", "url": f"https://n/{i}"}
                                      for i, (t, d) in enumerate(items)])
        now = dt.datetime(2026, 12, 12, 8, 0, tzinfo=KST)
        self.assertEqual(s.judge(c, ch(("영풍개발 등, 영풍 지분 56.42%로 확대", "경영권 영향 목적")), now=now)[0], "관련 보도 있음")
        # 회사 이름과 '개발'만 겹친 다른 기사는 근거가 아니다
        self.assertEqual(s.judge(c, ch(("영풍, 석포제련소 신기술 개발 착수", "환경 개선")), now=now)[0], "미보도 후보")
        self.assertEqual(s.judge(insider, ch(("주요주주 장세환, 영풍 주식 보유 증가", "")), now=now)[0], "관련 보도 있음")

    def test_patent_is_searched_by_its_technical_word_not_generic_words_12_12(self):
        # 12-12 운영: 특허 제목의 일반 낱말("기아 차량", "기아 차량 도어용")로 찾아 PBV 기술 공개·대통령 표창 기사가 '관련 보도 있음' 근거가 됐다
        base = {"team": "특허", "published": "2026-12-09", "source": "KIPRIS 공개특허", "companies": ["기아"], "tier": "공개 원자료 추적",
                "url": "https://doi.org/10.8080/1020260174333"}
        hinge = s.from_clue({**base, "id": "p1", "title": "차량 도어용 힌지 모듈 및 이를 포함하는 차량 (기아, 현대자동차)"})
        self.assertEqual((hinge["terms"], hinge["must"]), (["힌지", "도어"], ["힌지"]))
        self.assertEqual(s.queries(hinge)[:2], ["기아 힌지", "기아 힌지 도어"])
        anode = s.from_clue({**base, "id": "p2", "title": "이차전지용 음극재 및 이의 제조방법 (기아, 현대자동차)"})
        self.assertEqual(anode["terms"][:2], ["음극재", "이차전지"])
        # 기술 낱말이 없는 특허는 심사하지 않는다(낱말 없는 단서와 같음)
        self.assertEqual(s.from_clue({**base, "id": "p3", "title": "차량 제어 시스템 및 이를 이용하는 차량 제어 방법 (기아, 현대자동차)"})["terms"], [])
        ch = lambda *items: channels([{"title": t, "text": d, "date": "2026-12-09", "url": f"https://n/{i}"} for i, (t, d) in enumerate(items)])
        now = dt.datetime(2026, 12, 12, 8, 0, tzinfo=KST)
        self.assertNotEqual(s.judge(hinge, ch(("현대차·기아, 코리아 테크 페스티벌서 PBV 핵심 기술 공개", "차량 도어 모듈 등")), now=now)[0], "관련 보도 있음")
        self.assertEqual(s.judge(hinge, ch(("기아, 차량 도어 힌지 신기술 특허", "도어 힌지 모듈")), now=now)[0], "관련 보도 있음")
        # 기술 낱말이 있는 특허 단서(10-12 고정자 냉각 장치)는 지금처럼
        self.assertEqual(s.from_clue({**base, "id": "p4", "title": "고정자 냉각 장치 (기아, 현대자동차)"})["terms"], ["고정자", "냉각"])

    def test_three_letter_participles_are_not_patent_terms_12_20(self):
        # 12-20 심사 화면: '인공지능을 이용한 가상 엔진음 생성 장치'가 "현대모비스 인공지능 이용한"으로 찾았다
        self.assertEqual(s.patent_terms("인공지능을 이용한 가상 엔진음 생성 장치 및 그 방법", "현대모비스"), ["인공지능", "가상", "엔진음"])
        self.assertEqual(s.patent_terms("배터리를 포함한 차량 및 이를 통한 충전 방법", "기아"), ["배터리", "충전"])
        self.assertEqual(s.patent_terms("로봇 관절용 토크 센서", "기아"), ["토크", "로봇", "관절", "센서"])     # 그대로
        # 12-24: '함유'도 꾸밈말 — "기아 함유" 대신 고분자·재가공으로 찾는다
        self.assertEqual(s.patent_terms("황-함유 고분자의 재가공 방법", "기아"), ["고분자", "재가공"])
        self.assertEqual(s.patent_terms("니켈 함유된 양극재", "기아"), ["니켈", "양극재"])

    def test_buzz_patent_is_ranked_up_dated_and_labelled_12_18(self):
        # 12-18: 화제성 특허(radar_tool_views.patent_buzz)는 강도 1.5, 공개일 이후 기사만 대조, 제목 뒤에 왜 골랐는지
        base = {"team": "자동차", "published": "2026-12-11", "source": "KIPRIS 공개특허", "companies": ["기아"], "tier": "취재 단서·단독 미확정",
                "url": "https://doi.org/10.8080/1020260180001", "routine": False}
        plain = s.from_clue({**base, "id": "q1", "title": "로봇 타스크 제어 방법 및 장치 (기아, 현대자동차)"})
        buzz = s.from_clue({**base, "id": "q2", "title": "로봇 타스크 제어 방법 및 장치 (기아, 현대자동차)",
                            "buzz": {"score": 4, "topic": "로봇", "sameDay": 2}})
        self.assertEqual((plain["strength"], buzz["strength"]), (0.5, 1.5))
        self.assertNotIn("since", plain)
        self.assertEqual(buzz["since"], "2026-12-11")
        self.assertEqual(buzz["terms"], plain["terms"])                         # 대조 낱말은 원래 제목에서
        self.assertTrue(buzz["title"].endswith("〔화제성: 로봇〕"))
        self.assertEqual(s.queries(buzz)[-1], "기아 로봇 특허")                    # 특허 기사는 '특허'를 쓴다 — 빙은 마지막 질의
        self.assertNotIn("기아 로봇 특허", s.queries(plain))
        bulk = s.from_clue({**base, "id": "q3", "companies": ["한화솔루션"], "title": "페로브스카이트 태양전지용 페닐계 화합물 (한화솔루션)",
                            "buzz": {"score": 6, "topic": "차세대 태양전지", "sameDay": 7}})
        self.assertIn("〔화제성: 차세대 태양전지 · 같은 날 같은 기술 7건〕", bulk["title"])
        # 공개일 전 기사(그 회사 로봇 기사)는 근거가 아니다 — 공개 뒤 기사만
        ch = lambda *items: channels([{"title": t, "text": d, "date": day, "url": f"https://n/{i}"} for i, (t, d, day) in enumerate(items)])
        now = dt.datetime(2026, 12, 14, 8, 0, tzinfo=KST)
        before = ch(("기아, 로봇 제어 기술 공개", "로봇 타스크 제어", "2026-12-01"))
        self.assertEqual(s.judge(plain, before, now=now)[0], "관련 보도 있음")
        self.assertEqual(s.judge(buzz, before, now=now)[0], "미보도 후보")
        after = ch(("기아, 로봇 타스크 제어 특허 출원", "로봇 타스크 제어", "2026-12-13"))
        self.assertEqual(s.judge(buzz, after, now=now)[0], "관련 보도 있음")
        # 12-16 경쟁지 실제 제목 — 기술을 다른 말로 풀어 썼어도 제목에 '특허'·'로봇'이면 관련 보도(같은 특허인지는 미확정)
        rival = ch(("[단독] 기아, '작업마다 스스로 행동계획 바꾸는 로봇' 기술 특허 출원", "", "2026-12-16"))
        v, ev = s.judge(buzz, rival, now=dt.datetime(2026, 12, 18, 8, 0, tzinfo=KST))
        self.assertEqual(v, "관련 보도 있음")
        self.assertIn("같은 특허인지 미확정", ev[0]["why"])
        self.assertEqual(s.judge(plain, rival, now=dt.datetime(2026, 12, 18, 8, 0, tzinfo=KST))[0], "미보도 후보")   # 날짜 순 특허는 그대로
        # '특허'가 없는 로봇 기사는 여전히 근거가 아니다
        robot = ch(("기아, 로봇 사업 확대", "아틀라스", "2026-12-16"))
        self.assertEqual(s.judge(buzz, robot, now=dt.datetime(2026, 12, 18, 8, 0, tzinfo=KST))[0], "미보도 후보")

    def test_patent_terms_only_in_article_body_are_weak_12_20(self):
        # 12-20 05:01 심사: 기아 '로봇 관절용 토크 센서' 공개가 현대차·기아 소식 모음 기사(제목 「기아·제네시스·보스턴다이나믹스, 잇단
        # 성과…수상·G80 출시·아틀라스 공개」 — 본문에만 G80 '토크'·아틀라스 '로봇')로 '관련 보도 있음'이 됐다
        base = {"team": "특허", "published": "2026-12-16", "source": "KIPRIS 공개특허", "companies": ["기아"], "tier": "취재 단서·단독 미확정",
                "url": "https://doi.org/10.8080/1020260176432", "routine": False, "buzz": {"score": 4, "topic": "로봇", "sameDay": 2}}
        torque = s.from_clue({**base, "id": "t1", "title": "로봇 관절용 토크 센서 (기아, 현대자동차)"})
        ch = lambda *items: channels([{"title": t, "text": d, "date": "2026-12-17", "url": f"https://n/{i}"} for i, (t, d) in enumerate(items)])
        now = dt.datetime(2026, 12, 20, 5, 0, tzinfo=KST)
        roundup = ch(("[현대차·기아 포커스] 기아·제네시스·보스턴다이나믹스, 잇단 성과…수상·G80 출시·아틀라스 공개",
                      "G80 최대 토크 개선 … 휴머노이드 로봇 아틀라스 공개"))
        v, ev = s.judge(torque, roundup, now=now)
        self.assertEqual(v, "미보도 후보")
        self.assertIn("본문에만", ev[0]["why"])
        # 제목에 기술 낱말이 있으면 지금처럼
        self.assertEqual(s.judge(torque, ch(("기아, 로봇 관절 토크 센서 개발", "로봇 관절용 토크 센서")), now=now)[0], "관련 보도 있음")
        # 12-20 05:15: 같은 회사 다른 로봇 특허 단독(로봇 타스크 제어)은 화제 낱말 '로봇'만 겹쳐 근거가 아니다 — 앞 낱말 '토크'가 제목에 있어야
        rival = ch(("[단독] 기아, '작업마다 스스로 행동계획 바꾸는 로봇' 기술 특허 출원", ""))
        self.assertEqual(s.judge(torque, rival, now=now)[0], "미보도 후보")
        self.assertEqual(s.judge(torque, ch(("기아, 로봇 토크 센서 특허 출원", "")), now=now)[0], "관련 보도 있음")

    def test_nhtsa_single_complaint_is_not_screened(self):
        # 12-18 20:33 심사 '미보도 후보' 4번째(clues.json 266d6c3eab239ea2) — 번호뿐인 미국 소비자 불만 한 건
        complaint = {"id": "266d6c3eab239ea2", "team": "해외", "published": "2026-12-04", "source": "NHTSA", "tier": "취재 단서·단독 미확정",
                     "title": "Hyundai IONIQ 5 · 11730691", "companies": ["현대차"],
                     "url": "https://api.nhtsa.gov/complaints/complaintsByVehicle?make=Hyundai&model=IONIQ+5&modelYear=2026",
                     "note": "이미 공개된 미국 complaints · API 검색 결과(원문 상세 공고 링크 아님)"}
        self.assertIsNone(s.from_clue(complaint))
        # 리콜 번호(26V047000)는 그대로 심사 대상
        recall = {**complaint, "title": "Hyundai IONIQ 5 · 26V047000",
                  "url": "https://api.nhtsa.gov/recalls/recallsByVehicle?make=Hyundai&model=IONIQ+5&modelYear=2026"}
        self.assertIsNotNone(s.from_clue(recall))

    def test_domestic_recall_is_searched_by_model_strictly(self):
        # 10-31 운영 단서(clues.json 384a5fb21a248f1e) + 공지 줄(scoop.json details)
        clue = {"id": "384a5fb21a248f1e", "team": "자동차", "published": "2026-10-30", "source": "자동차리콜센터(국토교통부·자동차안전연구원)",
                "title": "기아, 10월 30일 리콜 공지 1건 — [기아] 쏘렌토 - 저압연료라인 어셈블리 관련 리콜 중대리콜(화재위험)",
                "url": "https://car.go.kr/ri/stat/list.do?ctype=O&currentPageNo=1&searchProductName=%EC%8F%98%EB%A0%8C%ED%86%A0",
                "companies": ["기아"], "tier": "공개 원자료 추적"}
        c = s.from_clue(clue)
        self.assertEqual((c["kind"], c["terms"], c["must"], c["since"]), ("리콜", ["쏘렌토", "리콜", "저압연료라인"], ["쏘렌토"], "2026-10-27"))
        self.assertEqual(s.queries(c), ["기아 쏘렌토", "기아 쏘렌토 리콜"])
        now = dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST)
        iccu = {"title": "전기차 리콜 후에도 결함 재발…현대차·기아 ICCU 부실 대응 도마 위", "text": "", "url": "i", "date": "2026-10-27"}
        launch = {"title": "기아, 쏘렌토 하이브리드 판매 호조", "text": "", "url": "l", "date": "2026-10-28"}
        verdict, ev = s.judge(c, channels([iccu, launch]), now=now)
        self.assertEqual(verdict, "미보도 후보")  # 다른 차종 리콜(ICCU)·리콜 아닌 쏘렌토 기사는 같은 리콜이 아니다
        self.assertEqual([e["url"] for e in ev], ["i"])  # 약한 근거로만
        hit = {"title": "기아 쏘렌토 1만대 리콜…저압연료라인 화재 위험", "text": "", "url": "h", "date": "2026-10-30"}
        self.assertEqual(s.judge(c, channels([iccu, hit]), now=now)[0], "관련 보도 있음")
        # 차종을 못 읽으면 일반 단서, 다른 줄 형식의 부품 낱말
        self.assertIsNone(s.recall_candidate({**clue, "url": "https://car.go.kr/ri/stat/list.do", "title": "기아, 10월 30일 리콜 공지 1건"}, "기아", "기아, 10월 30일 리콜 공지 1건"))
        ion = s.recall_candidate({**clue, "url": "https://car.go.kr/x?searchProductName=%EC%95%84%EC%9D%B4%EC%98%A4%EB%8B%89"}, "현대차",
                                 "현대차, 10월 14일 리콜 공지 1건 — [현대] 아이오닉9 - 2열 및 3열 전동시트 제어기 관련 리콜")
        self.assertEqual(ion["terms"], ["아이오닉", "리콜", "전동시트"])
        # 미국 리콜 단서(해외 원자료, 10-31 운영 26V692000): 차종으로 찾고, 같은 차종이 기사에 있어야
        us = {"id": "e33ee9a7dca58d62", "team": "해외", "published": "2026-10-20", "source": "해외 원자료", "tier": "취재 단서·단독 미확정",
              "title": "미국 리콜 26V692000 · ELANTRA·TUCSON HYBRID · 국내 동일 부품/시정조치 대조 필요", "companies": ["현대차", "기아"],
              "url": "https://api.nhtsa.gov/recalls/campaignNumber?campaignNumber=26V692000"}
        uc = s.from_clue(us)
        self.assertEqual((uc["kind"], uc["terms"], uc["must"]), ("리콜", ["아반떼", "리콜"], ["아반떼", "엘란트라", "투싼"]))
        self.assertEqual(s.queries(uc), ["현대차 아반떼", "현대차 아반떼 리콜"])
        airbag = {"title": "현대차 '측면 에어백 센서' 리콜 남아공 확산…美·호주 이어 투싼 253대", "text": "", "url": "a", "date": "2026-10-21"}
        # 같은 차종(투싼)이 있으면 관련 보도로 남는다 — 차종 수준 대조의 한계(결함 부품은 맞추지 않음)
        self.assertEqual(s.judge(uc, channels([airbag]), now=now)[0], "관련 보도 있음")
        other = {"title": "현대차, 美서 팰리세이드 리콜", "text": "", "url": "o", "date": "2026-10-21"}
        self.assertEqual(s.judge(uc, channels([other]), now=now)[0], "미보도 후보")
        self.assertEqual(s.us_recall_models("G80 · GENESIS"), ["G80"])
        self.assertIsNone(s.recall_candidate({**us, "title": "미국 리콜 26V692000 · 국내 동일 부품/시정조치 대조 필요"}, "현대차",
                                             "미국 리콜 26V692000 · 국내 동일 부품/시정조치 대조 필요"))

    def test_brand_recall_roundup_is_searched_by_company_and_recall_12_20(self):
        # 12-20 03:25 심사: 브랜드로 찾은 모음 공지(searchProductName=BMW)가 브랜드를 차종 자리에 넣어 "BMW BMW"로 찾았다
        clue = {"id": "de07881247312750", "team": "자동차", "published": "2026-12-18", "source": "자동차리콜센터(국토교통부·자동차안전연구원)",
                "title": "BMW코리아, 최근 30일간 리콜 공지 2건…대상 차종·결함 부위는", "companies": ["BMW코리아"], "tier": "취재 단서·단독 미확정",
                "url": "https://car.go.kr/ri/stat/list.do?ctype=O&currentPageNo=1&searchProductName=BMW"}
        c = s.from_clue(clue)
        self.assertEqual((c["kind"], c["terms"], c.get("must"), c["since"], s.queries(c)), ("리콜", ["리콜"], None, "2026-12-15", ["BMW 리콜"]))
        now = dt.datetime(2026, 12, 20, 3, 25, tzinfo=KST)
        hit = {"title": "BMW, 520i 등 2개 차종 리콜", "text": "", "url": "b1", "date": "2026-12-18"}
        self.assertEqual(s.judge(c, channels([hit]), now=now)[0], "관련 보도 있음")
        # 리콜 낱말이 제목에 없는 BMW 기사는 근거가 아니다
        launch = {"title": "BMW, 뉴 X3 출시", "text": "리콜 이력", "url": "b2", "date": "2026-12-18"}
        self.assertEqual(s.judge(c, channels([launch]), now=now)[0], "미보도 후보")

    def test_asset_filing_is_searched_by_its_place(self):
        # 금호타이어 20261027800641 [기재정정]유형자산취득결정(자율공시) — 10-31 운영 원문 요점 그대로
        facts = [["취득물건구분", "토지 및 건물"], ["취득물건명", "전라남도 함평군 빛그린국가산업단지 2단계 사업구역 소재 토지"],
                 ["취득가액(원)", "116,081,801,890"], ["거래상대", "한국토지주택공사(LH)"], ["취득목적", "금호타이어 광주공장 이전 신부지 확보"]]
        row = {"id": "clue:kt", "kind": "단서", "company": "금호타이어", "title": "금호타이어 · [기재정정]유형자산취득결정(자율공시)",
               "terms": ["투자"], "alts": {"투자": ["투자", "취득", "증설"]}, "numbers": [], "ratios": [], "unit": "", "strength": 1,
               "published": "2026-10-27", "filing": {"type": "유형자산취득", "facts": facts}}
        terms, alts = s.asset_terms(row)
        self.assertEqual(terms, ["부지", "함평", "투자"])
        row.update(terms=terms, alts=alts)
        self.assertEqual(s.queries(row), ["금호타이어 부지", "금호타이어 부지 함평"])
        hit = {"title": "금호타이어 함평 이전 부지 1160억원에 취득 완료", "text": "", "url": "v", "date": "2026-10-28"}
        report = {"title": "[리포트 브리핑]금호타이어, '마진 방어 상에서 EU 반덤핑 관세 영향이라는 변수' 목표가 8,300원",
                  "text": "투자 의견", "url": "r", "date": "2026-10-30"}
        verdict, ev = s.judge(row, channels([report, hit]), now=dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST))
        self.assertEqual((verdict, [e["url"] for e in ev]), ("관련 보도 있음", ["v"]))  # 리포트 기사는 근거가 아님
        # 시·군을 못 읽으면 그대로, 토지가 아니면 제목 낱말 + 시·군
        self.assertIsNone(s.asset_terms({**row, "filing": {"type": "유형자산취득", "facts": [["취득물건명", "기계장치"]]}}))
        plant = {**row, "terms": ["투자"], "filing": {"type": "신규시설투자", "facts": [["투자구분", "신규시설투자"],
                 ["투자대상", "충청북도 청주시 흥덕구 배전 공장 증설"], ["투자목적", "생산능력 확대"]]}}
        self.assertEqual(s.asset_terms(plant)[0], ["투자", "청주"])
        self.assertEqual(s.asset_terms({**plant, "filing": {"type": "유형자산처분", "facts": [["처분물건구분", "토지"],
                         ["처분물건명", "광주광역시 광산구 소촌동 공장 부지"]]}})[0], ["부지", "광주", "투자"])
        self.assertIsNone(s.asset_terms({**row, "filing": {"type": "공급계약", "facts": facts}}))
        # '투자'는 증권사 이름·투자의견 속에서 맞지 않는다(그 전에는 '금호타이어 투자' 질의의 근거가 이 리포트 기사였다)
        plain_row = {**row, "terms": ["투자"], "alts": {"투자": ["투자", "취득", "증설"]}}
        broker = {"title": "[리포트 브리핑]금호타이어, 목표가 8,300원 - 한화투자증권 - 뉴스핌", "text": "투자의견 매수", "url": "b", "date": "2026-10-30"}
        self.assertEqual(s.judge(plain_row, channels([broker]), now=dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST))[1], [])
        real = {"title": "금호타이어, 함평 신공장에 4천억 투자", "text": "", "url": "i", "date": "2026-10-30"}
        self.assertEqual([e["url"] for e in s.judge(plain_row, channels([broker, real]), now=dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST))[1]], ["i"])
        self.assertEqual(s.event_text("투자자산 투자자 보호"), "투자자산 · 보호")

    def test_stake_sale_is_searched_by_the_target_company(self):
        # LG화학 20261028800407 타법인주식및출자증권처분결정 — 11-01 운영 원문 요점 그대로
        facts = [["회사명", "㈜LG에너지솔루션"], ["회사와관계", "자회사"], ["처분금액(원)", "2,499,996,667,500"],
                 ["자기자본대비(%)", "5.31"], ["지분비율(%)", "76.59"], ["처분목적", "재무구조 개선 및 주주가치 제고"]]
        row = {"id": "clue:lg", "kind": "단서", "company": "LG화학", "title": "LG화학 · 정기·주요공시 · 타법인주식및출자증권처분결정",
               "terms": ["타법인주식및출자증권처분"], "alts": {}, "numbers": [], "ratios": [], "unit": "", "strength": 1,
               "published": "2026-10-28", "filing": {"type": "타법인주식처분", "facts": facts}}
        terms, alts = s.stake_terms(row)
        self.assertEqual(terms[:2], ["LG에너지솔루션", "지분"])
        row.update(terms=terms, alts=alts)
        self.assertEqual(s.queries(row)[:2], ["LG화학 LG에너지솔루션", "LG화학 LG에너지솔루션 지분"])
        hit = {"title": "LG화학, LG엔솔 지분 2.5조원 어치 매각. 재무건전성 강화", "text": "", "url": "h", "date": "2026-10-28"}
        verdict, ev = s.judge(row, channels([hit]), now=dt.datetime(2026, 10, 29, 7, 10, tzinfo=KST))
        self.assertEqual((verdict, [e["url"] for e in ev]), ("관련 보도 있음", ["h"]))
        self.assertIsNone(s.stake_terms({**row, "filing": {"type": "타법인주식처분", "facts": [["회사명", "-"]]}}))
        self.assertIsNone(s.stake_terms({**row, "filing": {"type": "공급계약", "facts": facts}}))
        # 원문을 못 읽어도 제목 낱말은 기사 말로 바뀐다
        self.assertEqual(s.news_terms(["타법인주식및출자증권처분"])[0], ["지분 매각"])

    def test_yeosu_restructuring_filings_use_headline_words(self):
        # 12-12 운영: 여수 석화 재편 공시 단서(한화솔루션 영업양수결정·DL케미칼 비유동자산처분·타인을위한채무보증)가 공시 말 그대로 찾아 '미보도 후보'
        for body, company, first in [("영업양수결정(자율공시)(종속회사의주요경영사항)", "한화솔루션", "인수"), ("비유동자산처분결정", "DL케미칼", "매각"),
                                     ("타인을위한채무보증결정", "DL케미칼", "채무보증")]:
            self.assertEqual(s.news_terms(s.terms_from(body, company))[0], [first], body)
        self.assertEqual(s.news_terms(["영업양도"])[0], ["영업양도"])      # 영업양도는 그대로
        terms, alts = s.news_terms(s.terms_from("영업양수결정(자율공시)(종속회사의주요경영사항)", "한화솔루션"))
        row = {"id": "clue:a2e2", "kind": "단서", "company": "한화솔루션", "title": "한화솔루션 · 영업양수결정(자율공시)", "terms": terms, "alts": alts,
               "numbers": [], "ratios": [], "unit": "", "strength": 1, "published": "2026-12-11"}
        hit = {"title": "한화솔루션, 여천NCC에 2725억 투입…석화 통합 속도", "text": "", "url": "y", "date": "2026-12-11"}
        verdict, ev = s.judge(row, channels([hit]), now=dt.datetime(2026, 12, 12, 11, 55, tzinfo=KST))
        self.assertEqual((verdict, [e["url"] for e in ev]), ("관련 보도 있음", ["y"]))

    def test_production_halt_matches_shutdown_order_headlines(self):
        # 11-02 운영: 영풍 [기재정정]생산중단(석포 조업정지)이 '미보도 후보' — 같은 날 [단독] '영풍, 조업정지 10일 취소소송 1심 승소'
        terms, alts = s.news_terms(["생산중단"])
        row = {"id": "clue:yp2", "kind": "단서", "company": "영풍", "title": "영풍 · [기재정정]생산중단", "terms": terms, "alts": alts,
               "numbers": [], "ratios": [], "unit": "", "strength": 1, "published": "2026-11-02"}
        hit = {"title": "[단독] 영풍, '조업정지 10일' 취소소송 1심 승소… 法 \"가중처분 위법\"", "text": "", "url": "c", "date": "2026-11-02"}
        verdict, ev = s.judge(row, channels([hit]), now=dt.datetime(2026, 11, 2, 18, 50, tzinfo=KST))
        self.assertEqual((verdict, [e["url"] for e in ev]), ("관련 보도 있음", ["c"]))

    def test_trade_plan_is_searched_by_the_reporting_holder(self):
        row = {"id": "clue:yp", "kind": "단서", "company": "영풍", "title": "영풍 · 임원ㆍ주요주주특정증권등거래계획보고서",
               "terms": ["거래계획"], "alts": {}, "numbers": [], "ratios": [], "unit": "", "strength": 1,
               "filing": {"type": "거래계획", "facts": [["보고자", "장세환"], ["거래시작일(결제일)", "2026년 11월 27일"]]}}
        terms, alts = s.holder_terms(row)
        self.assertEqual(terms, ["장세환", "지분"])
        row.update(terms=terms, alts=alts)
        self.assertEqual(s.queries(row), ["영풍 장세환", "영풍 장세환 지분"])
        art = {"title": "영풍 오너일가 장세환, 75억 원 규모 지분 매수 추진", "text": "", "url": "f", "date": "2026-10-29"}
        self.assertEqual(s.judge(row, channels([art]), now=dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST))[0], "관련 보도 있음")
        # 이름을 못 읽은 표지·회사 자신·다른 종류는 None
        for facts in ([["보고자", "(성 명)"]], [["보고자", "영풍"]], []):
            self.assertIsNone(s.holder_terms({**row, "filing": {"type": "거래계획", "facts": facts}}))
        self.assertEqual(s.holder_terms({**row, "filing": {"type": "거래계획", "facts": [["보고자", "주식회사 에이치씨"]]}})[0],
                         ["에이치씨", "지분"])
        # '성명' 칸(연락 담당자일 수 있음)은 보고자로 쓰지 않는다
        self.assertIsNone(s.holder_terms({**row, "filing": {"type": "거래계획", "facts": [["보고자", "(성 명)"], ["성명", "권순광"]]}}))
        self.assertIsNone(s.holder_terms({**row, "filing": {"type": "채무보증", "facts": [["보고자", "장세환"]]}}))
        # 근거 기사 순서: 공시 날짜(10-28) 이후 기사가 앞, 그 전 기사는 최근 순 — 3~4월 지분 기사가 이번 기사를 밀어내지 않게
        row["published"] = "2026-10-28"
        old = [{"title": f"주요주주 장세환, 영풍 주식 보유 증가 {i}", "text": "", "url": f"o{i}", "date": f"2026-0{i}-10"} for i in range(3, 9)]
        verdict, ev = s.judge(row, channels(old + [art]), now=dt.datetime(2026, 10, 31, 7, 10, tzinfo=KST))
        self.assertEqual([e["url"] for e in ev], ["f", "o8", "o7", "o6", "o5"])
        self.assertIsNone(s.holder_terms({**row, "filing": {"type": "거래계획", "error": "원문 조회 실패 — 미확인"}}))

    def test_lawsuit_filing_variants_and_non_lawsuits(self):
        sue = {"filing": {"type": "소송제기", "facts": [["사건의명칭", "손해배상청구의 소"]]}}
        self.assertEqual(s.lawsuit_terms(sue)[0], ["손해배상청구", "소송"])
        paid = {"filing": {"type": "소송판결", "facts": [["사건의명칭", "물품대금"], ["판결ㆍ결정내용", "피고는 원고에게 10억원을 지급하라."]]}}
        self.assertEqual(s.lawsuit_terms(paid)[0], ["물품대금", "인용"])
        self.assertIsNone(s.lawsuit_terms({"filing": {"type": "채무보증", "facts": []}}))
        self.assertIsNone(s.lawsuit_terms({"filing": {"type": "소송판결", "facts": [["사건의명칭", "()"]]}}))
        rows, n = s.recheck_lawsuits([{"id": "x", "terms": ["a"], "verdict": "미보도 후보", "strength": 1}], now=NOW, get=None)
        self.assertEqual(n, 0)

    def test_push_sends_bearer_token_to_private_ingest(self):
        seen = {}
        def post(url, data, headers, timeout):
            seen.update(url=url, auth=headers["Authorization"], body=data)
            return R(200)
        self.assertEqual(s.push({"schema": "scoop_screen/v1"}, "tok", post=post), 200)
        self.assertTrue(seen["url"].endswith("/ingest/scoop-screen"))
        self.assertEqual(seen["auth"], "Bearer tok")


class DartOutage(unittest.TestCase):
    def test_all_dart_reads_lost_to_connection_errors_mark_outage_12_18(self):
        # 12-18 07:10: 원문 9건 모두 '원문 조회 실패(URLError)' — 20분 뒤 Auto Desk에선 DART 정상(러너 쪽 장애)
        net = {"type": "단일판매ㆍ공급계약", "error": "원문 조회 실패(URLError) — 미확인"}
        self.assertEqual(s.dart_outage([net] * 9), {"source": "DART 원문", "down": 9, "of": 9})
        self.assertEqual(s.dart_outage([{**net, "error": "원문 조회 실패(TimeoutError) — 미확인"}] * 3)["down"], 3)
        self.assertIsNone(s.dart_outage([net] * 2))                                                   # 두 건은 장애로 보지 않는다
        self.assertIsNone(s.dart_outage([net] * 8 + [{"type": "x", "facts": [], "related": []}]))   # 하나라도 읽혔으면 아님
        key = {"type": "x", "error": "원문 조회 실패(ValueError) — 미확인"}                          # ZIP 아님·키 오류는 다시 해도 같다
        self.assertIsNone(s.dart_outage([net] * 8 + [key]))
        self.assertIsNone(s.dart_outage([{"type": "x", "error": "원문 조회 예산 초과 — 미확인"}] * 5))
        self.assertIsNone(s.dart_outage([]))


if __name__ == "__main__":
    unittest.main()


def test_same_day_corrections_with_same_facts_fold_to_the_later_receipt_12_24():
    facts = [["사건의명칭", "신주발행무효의 소에 대한 상고"], ["원고ㆍ신청인", "유한회사 와이피씨"], ["관할법원", "대법원"]]
    def cand(cid, rcp, title, f=facts):
        return {"id": cid, "company": "고려아연", "title": title, "published": "2026-12-16",
                "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcp}", "filing": {"type": "소송제기", "facts": f}}
    a = cand("a", "20261216000019", "고려아연 [기재정정]주요사항보고서(소송등의제기) — 변경 항목 대조 필요")
    b = cand("b", "20261216000001", "고려아연 · [기재정정]주요사항보고서(소송등의제기)")
    other = cand("c", "20261216000002", "고려아연 · [기재정정]주요사항보고서(소송등의제기)",
                 [["사건의명칭", "손해배상"], ["원고ㆍ신청인", "다른 회사"]])
    plain = cand("d", "20261216000003", "고려아연 · 주요사항보고서(소송등의제기)")
    cands = [a, b, other, plain]
    assert s.fold_same_day_corrections(cands) == 1
    assert [c["id"] for c in cands] == ["a", "c", "d"]
    assert a["sameDayCorrections"] == 2
    # 원문을 못 읽은 정정은 합치지 않는다
    e = cand("e", "20261216000004", "고려아연 · [기재정정]주요사항보고서(소송등의제기)")
    f = cand("f", "20261216000005", "고려아연 · [기재정정]주요사항보고서(소송등의제기)")
    e["filing"] = {"error": "원문 조회 예산 초과 — 미확인"}
    assert s.fold_same_day_corrections([e, f]) == 0
