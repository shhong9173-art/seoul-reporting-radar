"""Connector views restate sources; they never upgrade leads or turn 0 into 미보도."""
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import radar_tool_views as v  # noqa: E402

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 10, 26, 9, 0, tzinfo=KST)


def write(root, rel, data):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def fixture(root, with_index=True):
    write(root, "pre_scoop.json", {"generatedAt": "2026-10-26T08:00:00+09:00", "items": [
        {"officialLabel": "팩토리온", "sourceGroup": "공장·산업단지", "title": "동국씨엠 부산공장 공장등록 변경",
         "url": "https://www.factoryon.go.kr/a", "published": "2026-10-24T00:00:00+09:00", "companies": []},
        {"officialLabel": "한전 전자조달", "sourceGroup": "공기업·조달", "title": "154kV 변압기 구매 입찰",
         "url": "javascript:fnSelectView(1)", "published": "2026-10-23T00:00:00+09:00", "companies": []},
        {"officialLabel": "팩토리온", "sourceGroup": "공장·산업단지", "title": "세아씨엠 군산공장 증설",
         "url": "https://www.factoryon.go.kr/b", "published": "2026-10-24T00:00:00+09:00", "companies": []},
    ]})
    write(root, "digests/dart_beat_monitor_latest.json", {"generatedAt": "2026-10-26T07:00:00+09:00", "records": [
        {"company": "엘에스일렉트릭", "receiptNo": "20261023000111", "published": "20261023",
         "report": "단일판매ㆍ공급계약체결", "category": "공급계약", "sourceUrl": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261023000111"},
        {"company": "현대위아", "receiptNo": "20261022000222", "published": "20261022",
         "report": "주주명부폐쇄기간또는기준일설정", "category": "기타", "sourceUrl": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261022000222"},
    ]})
    write(root, "scoop.json", {"generatedAt": "2026-10-26T08:00:00+09:00", "items": [], "leadSignals": [],
                               "publicSignals": [{"title": "엘에스일렉트릭 단일판매ㆍ공급계약체결", "companies": ["LS일렉트릭"],
                                                  "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261023000111",
                                                  "published": "2026-10-23T00:00:00+09:00", "sourceName": "DART"}],
                               "heldDartResearch": []})
    if with_index:
        write(root, "digests/press_coverage_index_latest.json", {"generatedAt": "2026-10-26T06:00:00+09:00", "items": [
            {"title": "LS일렉트릭, 북미 초고압 변압기 공급계약 체결 - 전기신문", "sourceName": "전기신문",
             "published": "2026-10-23T11:00:00+09:00", "companies": ["LS일렉트릭"], "url": "https://news.example/1"},
        ]})
        write(root, "digests/historical_exclusive_press_index_latest.json", {"generatedAt": "2026-10-26T06:00:00+09:00",
              "status": "ok", "items": [
                  {"title": "[단독] 현대제철, 인천 전기로 신설…2028년 가동 목표 - 매체A", "sourceName": "매체A",
                   "published": "2026-10-25T09:00:00+09:00", "companies": ["현대제철"], "url": "https://news.example/2"},
                  {"title": "[단독] 현대제철, 인천 전기로 신설…2028년...", "sourceName": "news.example",   # 네이버 잘린 제목 — 같은 기사
                   "published": "2026-10-25T10:00:00+09:00", "companies": ["현대제철"], "url": "https://news.example/2n"},
                  {"title": "[단독] 믿었던 제네시스가 ‘펑’··· 현대차, 다이오드 문제 - 매체C", "sourceName": "매체C",   # 제네시스·현대차 → 현대차 한 번
                   "published": "2026-10-24T09:00:00+09:00", "companies": ["제네시스", "현대차"], "url": "https://news.example/3"},
                  {"title": "[단독] 오래된 기사 - 매체B", "sourceName": "매체B",
                   "published": "2026-03-01T09:00:00+09:00", "companies": ["현대차"], "url": "https://news.example/3"},
              ]})
    write(root, "digests/customs_tenday_latest.json", {"generatedAt": "2026-10-21T16:00:00+09:00",
          "observed": [{"series": "exp_item", "month": f"2026{m:02d}", "cutoff": 20,
                        "items": [{"name": "철강제품", "amountKUsd": str(1000 + m)}]} for m in range(1, 10)],
          "focus": [{"series": "exp_item", "item": "철강제품", "month": "202610", "cutoff": 20, "periodLabel": "01~20",
                     "amountKUsd": "2588", "priorYearAmountKUsd": "1814", "yoyPercent": 42.6,
                     "sourceUrl": "https://www.data.go.kr/data/15157908/openapi.do"},
                    # 12-12: 수입 잠정치 줄(원유·같은 이름 승용차)이 '수출'로 적히던 것
                    {"series": "imp_item", "item": "원유", "month": "202610", "cutoff": 20, "periodLabel": "01~20",
                     "amountKUsd": "3322484", "priorYearAmountKUsd": "2060159", "yoyPercent": 61.3,
                     "sourceUrl": "https://www.data.go.kr/data/15157901/openapi.do"},
                    {"series": "exp_item", "item": "승용차", "month": "202610", "cutoff": 20, "periodLabel": "01~20",
                     "amountKUsd": "4100000", "priorYearAmountKUsd": "2500000", "yoyPercent": 64.0,
                     "sourceUrl": "https://www.data.go.kr/data/15157908/openapi.do"},
                    {"series": "imp_item", "item": "승용차", "month": "202610", "cutoff": 20, "periodLabel": "01~20",
                     "amountKUsd": "705443", "priorYearAmountKUsd": "435800", "yoyPercent": 61.9,
                     "sourceUrl": "https://www.data.go.kr/data/15157901/openapi.do"}]})
    write(root, "digests/recent_metric_changes_latest.json", {"generatedAt": "2026-10-23T21:00:00+09:00", "items": [
        {"company": "엘에스일렉트릭", "topic": "productionCapacity", "rowIdentity": ["부산", "변압기"], "priorValue": "100",
         "currentValue": "211", "percentChange": 111.0, "unit": "백만원", "period": "06", "fromYear": 2025, "toYear": 2026,
         "sourceUrls": ["https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260814003088"]},
        {"company": "현대제철", "topic": "segmentSales", "rowIdentity": ["봉형강"], "priorValue": "100", "currentValue": "104",
         "percentChange": 4.0, "unit": "백만원", "fromYear": 2025, "toYear": 2026, "sourceUrls": []},
        # 11-23: 표 제목이 보고 주체로 읽힌 줄('자산항목:비품')과 정렬용 공백이 낀 낱말('운 송')
        {"company": "HL만도", "topic": "segmentSales", "reportingEntity": "자산항목:비품", "rowIdentity": ["인도", "제품, 상품, 기타매출"],
         "priorValue": "743047", "currentValue": "879225", "percentChange": 18.3, "unit": "백만원", "period": "09", "fromYear": 2025, "toYear": 2026, "sourceUrls": []},
        {"company": "금호석유화학", "topic": "segmentSales", "reportingEntity": "주요종속회사:금호티앤엘(주)", "rowIdentity": ["운 송", "서비스"],
         "priorValue": "6757", "currentValue": "8402", "percentChange": 24.4, "unit": "백만원", "period": "09", "fromYear": 2025, "toYear": 2026, "sourceUrls": []},
    ]})
    write(root, "digests/governance_latest.json", {"generatedAt": "2026-10-26T07:40:00+09:00", "status": "complete", "items": [
        {"company": "고려아연", "team": "철강·비철", "kind": "대량보유(5%)", "date": "2026-10-20", "receiptNo": "20261020000111",
         "reporter": "영풍", "ratioChange": -1.45, "tags": ["[지분율 -1.45%p]"], "reason": "보유주식 처분", "routine": False,
         "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261020000111"},
        {"company": "현대차", "team": "자동차", "kind": "대량보유(5%)", "date": "2026-10-21", "receiptNo": "20261021000222",
         "reporter": "국민연금공단", "ratioChange": 0.05, "tags": [], "reason": "단순투자", "routine": True,
         "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261021000222"}]})
    write(root, "digests/earnings_compare_latest.json", {"generatedAt": "2026-10-25T18:40:00+09:00", "status": "complete",
        "period": {"year": 2026, "report": "11014", "label": "2026년 3분기"}, "companies": [
        {"company": "현대제철", "team": "철강·비철", "status": "filed", "basis": "연결", "filedOn": "2026-10-24",
         "receipts": ["20261024000333"], "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261024000333",
         "quarter": {"ratios": {"costRatio": 92.0, "sgaRatio": 6.0, "opMargin": 2.0}}, "tags": ["[원가율 +3.5%p]"]},
        {"company": "기아", "team": "자동차", "status": "filed", "basis": "연결", "filedOn": "2026-10-24",
         "receipts": ["20261024000444"], "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261024000444",
         "quarter": {"ratios": {"costRatio": 78.0}}, "tags": []},
        {"company": "영풍", "team": "철강·비철", "status": "not_filed"}]})
    write(root, "digests/g2b_source_status_latest.json", {"generatedAt": "2026-10-26T01:37:40+09:00",
                                                            "status": "not_connected", "note": "no key"})


class Views(unittest.TestCase):
    def build(self, with_index=True, previous=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, with_index)
        out = Path(tmp.name) / "tools"
        if previous:
            write(out, "clues.json", previous)
        v.build_all(Path(tmp.name), out, now=NOW)
        return {name: json.loads((out / f"{name}.json").read_text(encoding="utf-8"))
                for name in ("clues", "stats", "dandok", "health", "big_picture")}

    def clue(self, views, needle):
        return next(r for r in views["clues"]["items"] if needle in r["title"])

    def test_recall_group_title_carries_the_first_notice_row(self):
        # 10-31 운영 scoop.json publicSignals: 묶음 제목만으로는 차종·부품을 모른다
        rows = v.from_scoop({"publicSignals": [{"id": "r1", "kind": "공개 리콜 공지", "title": "기아, 10월 30일 리콜 공지 1건", "companies": ["기아"],
                                                  "details": ["[기아] 쏘렌토 - 저압연료라인 어셈블리 관련 리콜 중대리콜(화재위험)"],
                                                  "published": "2026-10-30T00:00:00+09:00", "url": "https://car.go.kr/ri/stat/list.do?searchProductName=x"},
                                                 {"id": "r2", "kind": "공개 리콜 공지", "title": "현대차, 10월 14일 리콜 공지 2건", "companies": ["현대차"],
                                                  "details": ["[현대] 아이오닉9 - 전동시트 제어기 관련 리콜", "[현대] 팰리세이드 - 같은 원인"],
                                                  "published": "2026-10-14T00:00:00+09:00", "url": "https://car.go.kr/ri/stat/list.do"}]})
        self.assertEqual([r["title"] for r in rows], ["기아, 10월 30일 리콜 공지 1건 — [기아] 쏘렌토 - 저압연료라인 어셈블리 관련 리콜 중대리콜(화재위험)",
                                                     "현대차, 10월 14일 리콜 공지 2건 — [현대] 아이오닉9 - 전동시트 제어기 관련 리콜 외 1건"])

    def test_scoop_items_take_date_and_url_from_their_source(self):
        # 10-31 운영 scoop.json items: 주소·게시일이 originalSourceUrl·sources[]에만 있다
        rows = v.from_scoop({"items": [{"id": "c5", "kind": "공시", "title": "현대자동차, 주요사항보고서(자기주식처분결정)", "companies": ["현대차"],
                                        "originalSourceUrl": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261029000247",
                                        "sources": [{"source": "DART", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261029000247",
                                                     "published": "2026-10-29T00:00:00+09:00"}]}]})
        # 12-07: 공시가 원천인 후보는 취재 단서로 내린다(일반 공시는 그 자체로 단독 아님)
        self.assertEqual((rows[0]["published"], rows[0]["receiptNo"], rows[0]["tier"]), ("2026-10-29", "20261029000247", v.TIER_LEAD))
        self.assertTrue(rows[0]["note"].startswith("레이더 단독 판정은 후보로 올렸지만 공개 공시 자체는 단독이 아님"))
        self.assertTrue(rows[0]["url"].startswith("https://dart.fss.or.kr/"))
        self.assertEqual(rows[0]["id"], v.clue_id("레이더", "c5"))  # 단서 id는 예전 그대로(판정·처음 본 날 유지)

    def test_industry_hunt_dart_leads_take_the_receipt_date(self):
        # 12-12 운영: 일진전기 수치 단서(접수 2026-11-11)가 '게시일 미표기'로 '최근 3일' 단서에 떴다
        rows = v.from_industry_hunt({"leads": [
            {"source": "DART_METRIC", "headline": "일진전기 · 전력 및 절연선/화성", "fact": "207807 → 322431 (백만원)",
             "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261111000194", "verification": "원문 숫자 변동"},
            {"source": "CUSTOMS", "headline": "관세청 수출", "fact": "변압기", "url": "https://unipass.customs.go.kr/x"},
            {"source": "DART", "headline": "잘못된 번호", "fact": "x", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261399000001"}]})
        self.assertEqual([(r["published"], r["receiptNo"]) for r in rows],
                         [("2026-11-11", "20261111000194"), (None, None), (None, "20261399000001")])
        self.assertEqual(rows[0]["id"], v.clue_id("DART_METRIC", "20261111000194"))  # id는 예전 그대로

    def test_metric_lead_title_names_table_and_segment_12_24(self):
        # 12-24 단독 심사: 한국타이어 「생산설비 65510 → 43158 (백만원)」 — 생산실적 표(기타부문-일반기계)인지 줄만 봐선 몰랐다
        rows = v.from_industry_hunt({"leads": [
            {"source": "DART_METRIC", "headline": "한국타이어앤테크놀로지 · 생산설비",
             "fact": "공식 2025→2026 동일기간·단위 숫자 65510 → 43158 (백만원)", "table": "생산실적", "entity": "기타부문-일반기계",
             "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261113000671"},
            {"source": "DART_METRIC", "headline": "기아 · 완 성 차/인도공장", "fact": "공식 2025→2026 동일기간·단위 숫자 273000 → 324000 (대)",
             "table": "생산능력", "entity": "", "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261114000001"}]})
        self.assertEqual(rows[0]["title"], "한국타이어앤테크놀로지 · 생산설비 — 공식 2025→2026 동일기간·단위 숫자 65510 → 43158 (백만원) · 생산실적 표(기타부문-일반기계)")
        self.assertTrue(rows[1]["title"].endswith("(대) · 생산능력 표"))
        self.assertEqual(rows[0]["id"], v.clue_id("DART_METRIC", "20261113000671"))   # id는 접수번호로 — 그대로

    def test_non_filing_scoop_items_keep_their_label(self):
        rows = v.from_scoop({"items": [{"id": "c6", "kind": "인허가·환경", "title": "고려아연 온산 새 설비 공고", "companies": ["고려아연"],
                                        "originalSource": "울주군", "originalSourceUrl": "https://www.ulju.ulsan.kr/x",
                                        "verification": "원문·출입처 확인 후 단독 확정"}]})
        self.assertEqual((rows[0]["tier"], rows[0]["note"]), (v.TIER_CANDIDATE, "원문·출입처 확인 후 단독 확정"))

    def test_us_recall_clue_title_names_the_models(self):
        rows = v.from_crossborder({"items": [{"id": "usrecall:26V692000", "type": "overseas_safety_domestic_comparison",
            "companyGroup": "현대차·기아·제네시스", "headline": "미국 리콜 26V692000 · 국내 동일 부품/시정조치 대조 필요",
            "officialPublicationDate": "2026-10-20", "reporterPriority": "background_followup",
            "sourceEvidence": [{"url": "https://api.nhtsa.gov/recalls/campaignNumber?campaignNumber=26V692000"}],
            "officialFact": {"usModelYears": [{"model": "ELANTRA", "year": "2026"}, {"model": "TUCSON HYBRID", "year": "2026"}, {"model": "ELANTRA", "year": "2026"}]}}]})
        self.assertEqual(rows[0]["title"], "미국 리콜 26V692000 · ELANTRA·TUCSON HYBRID · 국내 동일 부품/시정조치 대조 필요")

    def test_registry_names_and_exact_beats_pick_the_team(self):
        views = self.build()
        self.assertEqual(self.clue(views, "엘에스일렉트릭")["team"], "전력·에너지")
        self.assertEqual(self.clue(views, "동국씨엠")["team"], "철강·비철")
        # 세아씨엠 is monitored but not a confirmed direct beat.
        self.assertEqual(self.clue(views, "세아씨엠")["team"], "그 외")
        self.assertEqual(self.clue(views, "154kV")["team"], "조달")
        # 11-23: DART 회사명 'POSCO홀딩스'는 출입처 포스코홀딩스(철강·비철) — 'POSCO' 뒤에 한글이 붙어 낱말 경계로는 안 잡혔다
        self.assertEqual(v.beat_name("POSCO홀딩스"), "포스코홀딩스")
        self.assertEqual(v.team_for(v.beats_in("POSCO홀딩스 풍문또는보도에대한해명(미확정)(자회사의 주요경영사항)")), "철강·비철")

    def test_registry_names_match_the_worker_and_the_dart_registry_aliases(self):
        # 11-23: 'POSCO홀딩스'가 dart_corp_registry 별칭에만 있고 이름표(tool views·Worker)엔 없어 radar_clues에서 '그 외'로 떴다.
        # 세 곳이 어긋나지 않게: Worker(common.mjs) REGISTRY_NAMES == 이 파일 REGISTRY_NAMES, 공식 회사명 별칭은 모두 출입처로 읽힌다
        import dart_corp_registry
        src = (ROOT / "cloudflare" / "common.mjs").read_text(encoding="utf-8")
        block = re.search(r"export const REGISTRY_NAMES = \{(.*?)\n\};", src, re.S).group(1)
        worker = dict(re.findall(r"'([^']+)':\s*'([^']+)'", block))
        self.assertEqual(worker, v.REGISTRY_NAMES)
        for canon, aliases in dart_corp_registry.ALIASES.items():
            for alias in aliases:
                self.assertIsNotNone(v.beat_name(alias), f"{canon} 별칭 {alias}")

    def test_same_receipt_merges_without_upgrading_tier(self):
        views = self.build()
        rows = [r for r in views["clues"]["items"] if r["receiptNo"] == "20261023000111"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["tier"], v.TIER_PUBLIC)
        self.assertNotIn(v.TIER_CANDIDATE, {r["tier"] for r in views["clues"]["items"]})

    def test_coverage_labels_never_claim_unreported(self):
        views = self.build()
        ls = self.clue(views, "엘에스일렉트릭")["coverage"]
        self.assertEqual(ls["status"], "similar_headlines")
        self.assertIn("같은 사건인지 원문 확인", ls["label"])
        dk = self.clue(views, "동국씨엠")["coverage"]
        self.assertEqual(dk["status"], "none_in_index")
        self.assertIn("미보도 증거 아님", dk["label"])
        self.assertEqual(self.clue(views, "154kV")["coverage"]["status"], "not_compared")
        blob = json.dumps(views["clues"], ensure_ascii=False)
        self.assertNotIn('"미보도"', blob)

    def test_missing_index_is_unavailable_not_zero(self):
        views = self.build(with_index=False)
        self.assertEqual(self.clue(views, "엘에스일렉트릭")["coverage"]["status"], "index_unavailable")

    def test_published_and_first_seen_are_separate_and_first_seen_persists(self):
        first = self.build()
        row = self.clue(first, "동국씨엠")
        self.assertEqual(row["published"], "2026-10-24")
        old = {"items": [{"id": row["id"], "firstSeen": "2026-10-24T10:00:00+09:00"}]}
        second = self.build(previous=old)
        self.assertEqual(self.clue(second, "동국씨엠")["firstSeen"], "2026-10-24T10:00:00+09:00")

    def test_small_offering_results_report_is_routine_12_24(self):
        self.assertTrue(v.ROUTINE_RE.search("LS전선 · 소액공모실적보고서"))
        self.assertIsNone(v.ROUTINE_RE.search("LS전선 · 소액공모공시서류"))   # 공모를 알리는 서류는 그대로 둔다

    def test_beat_wide_receipt_title_drops_category_label_12_24(self):
        # 12-24 radar_clues: 「LS · 정기·주요공시 · [기재정정]타법인주식및출자증권취득결정(…)」 — 같은 묶음의 다른 DART 줄은 「회사 · 보고서명」이다
        rows = v.from_triage({"freshOfficialReview": [
            {"source": "DART_FILING", "headline": "LS · 정기·주요공시 · [기재정정]타법인주식및출자증권취득결정(자회사의 주요경영사항)",
             "officialReceiptNo": "20261222800898", "officialDate": "2026-12-22", "evidenceClass": "beat_wide_official_receipt",
             "sourceUrl": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261222800898", "company": "LS"},
            {"source": "DART_FILING", "headline": "씨에스윈드 · 공급계약 · 단일판매ㆍ공급계약체결",
             "officialReceiptNo": "20261223000001", "officialDate": "2026-12-23", "evidenceClass": "beat_wide_official_receipt"},
            {"source": "KIND", "headline": "LS · 정기·주요공시 · 다른 출처", "evidenceClass": "other"}]})
        self.assertEqual(rows[0]["title"], "LS · [기재정정]타법인주식및출자증권취득결정(자회사의 주요경영사항)")
        self.assertEqual(rows[0]["id"], v.clue_id("DART", "20261222800898"))   # id는 접수번호로 — 그대로
        self.assertEqual(rows[1]["title"], "씨에스윈드 · 단일판매ㆍ공급계약체결")
        self.assertEqual(rows[2]["title"], "LS · 정기·주요공시 · 다른 출처")    # 다른 묶음 제목은 손대지 않는다

    def test_stake_filings_become_public_clues_with_routine_flag(self):
        views = self.build()
        zinc = self.clue(views, "고려아연 · 대량보유(5%) · 영풍")
        self.assertEqual(zinc["team"], "철강·비철")
        self.assertEqual(zinc["tier"], v.TIER_PUBLIC)
        self.assertIn("-1.45%p", zinc["title"])
        self.assertFalse(zinc["routine"])
        self.assertTrue(self.clue(views, "국민연금공단")["routine"])

    def test_merged_stake_row_keeps_the_reporter(self):
        # 11-22 radar_clues: 같은 접수번호의 DART 공시 줄에 지분공시 줄이 합쳐져 '현대제철 · 임원ㆍ주요주주특정증권등소유상황보고서'만 남고
        # 보고자(국민연금공단)가 사라졌다. 첫 보고는 증감이 보유 전체라 '+10.00%p'로 적지 않는다
        rno = "20261119000277"
        dart = v.from_dart_beat({"records": [{"company": "현대제철", "receiptNo": rno, "published": "20261119",
                                               "report": "임원ㆍ주요주주특정증권등소유상황보고서", "sourceUrl": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + rno}]})
        gov = v.from_governance({"items": [{"company": "현대제철", "team": "철강·비철", "kind": "임원·주요주주", "date": "2026-11-19", "receiptNo": rno,
                                            "reporter": "국민연금공단", "role": "10%이상주주", "ratio": 10.0, "ratioChange": 10.0, "firstReport": True,
                                            "tags": ["[10% 이상 주주로 첫 보고 · 보유 10.00%]"], "routine": False}]})
        self.assertEqual(gov[0]["title"], "현대제철 · 임원·주요주주 · 국민연금공단(10%이상주주)")
        row = v.merge_clues(dart + gov)[0]
        self.assertEqual(row["title"], "현대제철 · 임원ㆍ주요주주특정증권등소유상황보고서")
        self.assertEqual(row["note"], "보고자 국민연금공단(10%이상주주) · [10% 이상 주주로 첫 보고 · 보유 10.00%]")
        # 지분공시 줄이 먼저 오면 제목에 보고자가 이미 있다 — 메모에 다시 적지 않는다
        self.assertNotIn("보고자", v.merge_clues(gov + dart)[0]["note"])

    def test_merged_small_insider_report_stays_routine_12_24(self):
        # 12-24 radar_clues: 포스코홀딩스 임원 소유상황보고서(비율 그대로)가 DART 원장 줄과 합쳐져 일상 판단이 사라졌다
        rno = "20261222000291"
        dart = v.from_dart_beat({"records": [{"company": "POSCO홀딩스", "receiptNo": rno, "published": "20261222",
                                               "report": "임원ㆍ주요주주특정증권등소유상황보고서", "sourceUrl": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + rno}]})
        gov = v.from_governance({"items": [{"company": "포스코홀딩스", "team": "철강·비철", "kind": "임원·주요주주", "date": "2026-12-22", "receiptNo": rno,
                                            "reporter": "천현진", "role": "비등기임원 임원(실장)", "ratio": 0.0, "ratioChange": 0.0,
                                            "tags": [], "routine": True}]})
        self.assertFalse(dart[0]["routine"])
        for rows in (dart + gov, gov + dart):
            row = v.merge_clues(rows)[0]
            self.assertTrue(row["routine"])
            self.assertNotIn("_govRoutine", row)
        # 꼬리표가 붙은 보고(일상 아님)는 합쳐도 보인다
        tagged = [dict(gov[0], routine=False)]
        self.assertFalse(v.merge_clues(dart + tagged)[0]["routine"])
        # 다른 원천이 단서로 올린 줄은 지분공시가 일상으로 봐도 숨기지 않는다
        lead = [dict(dart[0], tier=v.TIER_LEAD)]
        self.assertFalse(v.merge_clues(lead + gov)[0]["routine"])

    def test_beat_monitor_correction_carries_the_issuer_table_12_22(self):
        # 12-22 radar_clues: 지주 LS의 자회사 정정 공시 줄 메모가 '정정공시'뿐이었다(원장엔 정정표가 있었다)
        rno = "20261221800127"
        table = {"changes": [{"fieldLabel": "5. 계약기간 종료일", "before": "2027-02-28", "after": "2027-09-30"}]}
        rows = v.from_dart_beat({"records": [
            {"company": "LS", "receiptNo": rno, "published": "20261221", "isCorrection": True, "issuerCorrectionTable": table,
             "report": "[기재정정]단일판매ㆍ공급계약체결(자회사의 주요경영사항)", "sourceUrl": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + rno},
            {"company": "LS", "receiptNo": "20261221800128", "published": "20261221", "isCorrection": True,
             "report": "[기재정정]타법인주식및출자증권취득결정", "sourceUrl": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261221800128"}]})
        self.assertEqual(rows[0]["note"], "정정공시 · 정정표: 5. 계약기간 종료일 2027-02-28 → 2027-09-30 (발행인 기재, 원공시 독립 대조 전)")
        self.assertEqual(rows[1]["note"], "정정공시")
        # 계약 원장 쪽 줄은 그대로
        con = v.from_contracts({"items": [{"company": "LS", "receiptNo": rno, "report": "x", "issuerCorrectionTable": table}]})
        self.assertTrue(con[0]["note"].startswith("정정표: 5. 계약기간 종료일"))

    def test_correction_note_open_end_date_reads_undecided_12_24(self):
        # 12-24 radar_clues: 두산에너빌리티 정정 메모가 '계약기간 종료일 2026-12-23 → -'로 남았다(오늘의 레이더는 '미정('-')')
        rno = "20261223800550"
        table = {"changes": [{"fieldLabel": "5. 계약기간 종료일", "before": "2026-12-23", "after": "-"}]}
        rows = v.from_dart_beat({"records": [
            {"company": "두산에너빌리티", "receiptNo": rno, "published": "20261223", "isCorrection": True,
             "issuerCorrectionTable": table, "report": "[기재정정]단일판매ㆍ공급계약체결",
             "sourceUrl": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + rno}]})
        self.assertEqual(rows[0]["note"], "정정공시 · 정정표: 5. 계약기간 종료일 2026-12-23 → 미정('-') (발행인 기재, 원공시 독립 대조 전)")
        # 금액 칸의 '-'나 날짜 아닌 앞 칸은 그대로
        amount = {"changes": [{"fieldLabel": "계약금액(원)", "before": "100", "after": "-"}]}
        self.assertTrue(v.correction_note({"issuerCorrectionTable": amount}).startswith("정정표: 계약금액(원) 100 → - "))

    def test_merged_correction_row_drops_compare_tail_when_table_read_12_24(self):
        # 12-24 radar_clues: 엘에스일렉트릭 정정 단서 제목이 '— 변경 항목 대조 필요'인데 메모엔 이미 정정표가 붙어 있었다
        rno = "20261223800475"
        url = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + rno
        screen = v.clue(kind=None, source="DART", title="엘에스일렉트릭 [기재정정]단일판매ㆍ공급계약체결 — 변경 항목 대조 필요",
                        url=url, published="2026-12-23", companies=["LS일렉트릭"], tier=v.TIER_PUBLIC, note="공개 공시 · 단독 아님", receipt=rno)
        table = {"changes": [{"fieldLabel": "계약금액(원)", "before": "138,190,662,343", "after": "115,592,674,853"}]}
        con = v.from_contracts({"items": [{"company": "엘에스일렉트릭", "receiptNo": rno, "report": "[기재정정]단일판매ㆍ공급계약체결",
                                           "sourceUrl": url, "issuerCorrectionTable": table}]})
        row = v.merge_clues([screen] + con)[0]
        self.assertEqual((row["title"], row["id"]), ("엘에스일렉트릭 [기재정정]단일판매ㆍ공급계약체결", screen["id"]))
        self.assertIn("정정표: 계약금액(원) 138,190,662,343 → 115,592,674,853", row["note"])
        # 정정표를 못 읽은 줄은 꼬리를 남긴다
        self.assertTrue(v.merge_clues([dict(screen)])[0]["title"].endswith("변경 항목 대조 필요"))

    def test_merged_correction_table_is_not_repeated_and_issuer_note_kept_12_24(self):
        # 12-24 12:08 radar_clues: DART 원장 줄과 계약 원장 줄이 같은 정정표를 적어 메모에 '정정표: …'가 두 번 붙었다
        rno = "20261223800475"
        url = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=" + rno
        table = {"changes": [{"fieldLabel": "계약금액(원)", "before": "138,190,662,343", "after": "115,592,674,853"}]}
        beat = v.clue(kind=None, source="DART", title="엘에스일렉트릭 [기재정정]단일판매ㆍ공급계약체결", url=url, published="2026-12-23",
                      companies=["LS일렉트릭"], tier=v.TIER_PUBLIC, note="정정공시 · " + v.correction_note({"issuerCorrectionTable": table}), receipt=rno)
        con = v.from_contracts({"items": [{"company": "엘에스일렉트릭", "receiptNo": rno, "report": "[기재정정]단일판매ㆍ공급계약체결",
                                           "sourceUrl": url, "issuerCorrectionTable": {**table, "issuerNote": "관세 납부 주체를 미국 법인으로 바꾼 것입니다."}}]})
        row = v.merge_clues([beat] + con)[0]
        self.assertEqual(row["note"].count("정정표:"), 1)
        self.assertTrue(row["note"].endswith("회사가 적은 정정 설명 「관세 납부 주체를 미국 법인으로 바꾼 것입니다.」"))

    def test_federal_register_body_checked_without_beat_says_so_12_20(self):
        # 12-20 radar_clues: 베트남산 못 상계관세 지속 고시(2026-25714)는 본문을 읽고 출입처가 없었는데 안 본 고시처럼 읽혔다
        url = "https://www.federalregister.gov/documents/2026/12/17/2026-25714/certain-steel-nails"
        fr = v.from_federal_register({"items": [
            {"sourceId": "2026-25714", "published": "2026-12-17", "sourceUrl": url, "status": "body_checked", "companiesMentioned": [],
             "title": "Certain Steel Nails From the Socialist Republic of Vietnam: Continuation of Countervailing Duty Order"},
            {"sourceId": "2026-25716", "published": "2026-12-17", "sourceUrl": url + "-2", "status": "body_checked", "companiesMentioned": ["세아제강"],
             "title": "Welded Line Pipe From the Republic of Korea"},
            {"sourceId": "2026-24848", "published": "2026-12-08", "sourceUrl": url + "-3", "status": "not_queried", "companiesMentioned": [],
             "title": "Oil Country Tubular Goods From the Republic of Korea"}]})
        self.assertEqual([r["note"] for r in fr], ["본문 대조: 출입처 이름 없음", "본문에 기업명 확인", ""])
        over = v.from_overseas({"documents": [{"source": "US Federal Register", "sourceType": "federal_notice", "sourceId": "2026-25714",
                                               "published": "2026-12-17", "sourceUrl": url, "companiesMentioned": [],
                                               "title": fr[0]["title"], "notProven": "무역구제 고시 — 세율·대상 업체·출입처(한국 수출자) 해당 여부 원문 확인"}]})
        row = v.merge_clues(fr[:1] + over)[0]
        self.assertEqual(row["note"], "본문 대조: 출입처 이름 없음 · 무역구제 고시 — 세율·대상 업체·출입처(한국 수출자) 해당 여부 원문 확인")

    def test_governance_zero_change_reads_unchanged_12_12(self):
        # 12-12 운영: LS 구자열 5% 보고(특별관계자 계약 변경) — 증감 0을 '+0.00%p'로 쓰지 않는다
        gov = v.from_governance({"items": [{"company": "LS", "team": "전력·에너지", "kind": "대량보유(5%)", "date": "2026-12-11",
                                            "receiptNo": "20261211000618", "reporter": "구자열", "ratio": 33.11, "ratioChange": 0.0,
                                            "tags": ["[사유: 특별관계자·계약]"], "routine": False}]})
        self.assertEqual(gov[0]["title"], "LS · 대량보유(5%) · 구자열 비율 그대로")
        gov = v.from_governance({"items": [{"company": "LS", "kind": "대량보유(5%)", "date": "2026-12-11", "receiptNo": "1",
                                            "reporter": "구자열", "ratioChange": -0.5}]})
        self.assertEqual(gov[0]["title"], "LS · 대량보유(5%) · 구자열 -0.50%p")

    def test_group_affiliate_disclosures_are_routine(self):
        # 10-29~30 운영 제목(공정거래법 대규모기업집단 정기 공시)
        for t in ["현대자동차 · 특수관계인으로부터채권매수", "현대자동차 · 특수관계인에대한부동산임대", "현대자동차 · 특수관계인과의내부거래",
                  "현대자동차 · 약관에의한금융거래시계열금융회사의거래상대방의공시", "현대자동차 · 공정거래자율준수프로그램운영현황(안내공시)",
                  "GS칼텍스 · 동일인등출자계열회사와의상품ㆍ용역거래변경", "두산에너빌리티 · 특수관계인과의수익증권거래",
                  "현대자동차 · 특수관계인으로부터기타유가증권매수", "기아 · 특수관계인으로부터기타유가증권매수"]:  # 12-12 운영
            self.assertTrue(v.ROUTINE_RE.search(t), t)
        for t in ["현대자동차 · 현금ㆍ현물배당결정", "OCI홀딩스 · 정기·주요공시 · 주식소각결정", "두산에너빌리티 · 풍문또는보도에대한해명",
                  "LS전선 · 정기·주요공시 · [기재정정]주요사항보고서(교환사채권발행결정)", "현대오토에버 · 정기·주요공시 · 타법인주식및출자증권취득결정",
                  "기아 · 특수관계인에대한출자", "현대자동차 · 특수관계인에대한자금대여"]:  # 출자·자금대여는 새 법인·지원일 수 있음
            self.assertFalse(v.ROUTINE_RE.search(t), t)

    def test_only_flagged_filed_companies_become_earnings_clues(self):
        views = self.build()
        steel = self.clue(views, "현대제철 · 2026년 3분기")
        self.assertIn("원가율 92.0%", steel["title"])
        self.assertIn("[원가율 +3.5%p]", steel["note"])
        self.assertEqual(steel["signal"], "earnings")
        titles = [c["title"] for c in views["clues"]["items"]]
        self.assertFalse(any("기아 · 2026년 3분기" in t for t in titles))
        self.assertFalse(any(t.startswith("영풍 · 2026년") for t in titles))

    def test_link_less_list_rows_are_kept_with_a_note(self):
        row = self.clue(self.build(), "154kV")
        self.assertIsNone(row["url"])
        self.assertIn("원문 링크 없음", row["note"])

    def test_procedural_filings_are_flagged_and_sorted_last(self):
        views = self.build()
        routine = self.clue(views, "주주명부폐쇄")
        self.assertTrue(routine["routine"])
        auto = [r for r in views["clues"]["items"] if r["team"] == "자동차"]
        self.assertTrue(auto[-1]["routine"])

    def test_stats_keep_scope_and_only_observed_maximum(self):
        stats = self.build()["stats"]["items"]
        steel = next(s for s in stats if s["kind"] == "customs_tenday" and s["label"].startswith("철강제품"))
        self.assertIn("[급변]", steel["tags"])
        self.assertTrue(any(t.startswith("[관측 구간 최대") for t in steel["tags"]))
        self.assertNotIn("역대", json.dumps(steel["tags"], ensure_ascii=False))
        self.assertIn("기업 실적 아님", steel["caveat"])
        labels = [s["label"] for s in stats]
        tenday = {s["label"]: s for s in stats if s["kind"] == "customs_tenday"}
        self.assertIn("원유 수입 2026.10 01~20일 (관세청 10일 잠정치)", tenday)
        self.assertNotIn("원유 수출 2026.10 01~20일 (관세청 10일 잠정치)", tenday)
        self.assertEqual(tenday["원유 수입 2026.10 01~20일 (관세청 10일 잠정치)"]["team"], "전력·에너지")
        cars = [tenday["승용차 수출 2026.10 01~20일 (관세청 10일 잠정치)"], tenday["승용차 수입 2026.10 01~20일 (관세청 10일 잠정치)"]]
        self.assertNotEqual(cars[0]["id"], cars[1]["id"])   # 같은 품목 이름이라도 수출·수입은 다른 줄
        self.assertTrue(any("LS일렉트릭 생산능력" in x for x in labels))
        self.assertIn("HL만도 부문 매출 (인도 / 제품, 상품, 기타매출)", labels)
        self.assertIn("금호석유화학 부문 매출 (주요종속회사:금호티앤엘(주) / 운송 / 서비스)", labels)
        self.assertEqual(v.tidy_label("한국 공장"), "한국 공장")   # 두 글자 넘는 낱말 사이 공백은 그대로
        self.assertEqual(v.tidy_label("하 역"), "하역")
        self.assertFalse(any("봉형강" in x for x in labels))  # 4% change is not a signal

    def test_dandok_strips_publisher_and_drops_old_rows(self):
        dandok = self.build()["dandok"]
        self.assertEqual([r["title"] for r in dandok["items"]], ["[단독] 현대제철, 인천 전기로 신설…2028년 가동 목표", "[단독] 믿었던 제네시스가 ‘펑’··· 현대차, 다이오드 문제"])
        self.assertEqual(dandok["items"][0]["team"], "철강·비철")
        self.assertEqual(dandok["items"][1]["companies"], ["현대차"])

    def test_dandok_folds_same_outlet_same_day_duplicates(self):
        # 11-22 dandok_monitor: 잘린 제목('...' 없음)과 온전한 제목, 제목 낱말 하나만 바꾼 재게시가 두 줄씩 떴다
        rows = [{"published": "2026-11-20", "source": "이투데이", "title": "[단독] 법원, 현대모비스 램프사업", "url": "u1", "companies": ["현대모비스"]},
                {"published": "2026-11-20", "source": "이투데이", "title": "[단독] 법원, 현대모비스 램프사업 분할 반발 근로자 가처분 기각", "url": "u2", "companies": ["현대모비스"]},
                {"published": "2026-11-20", "source": "전기신문", "title": "[단독] SK온, LFP로 ‘제주 25년 장기계약’ 입찰 도전…초장기 수명 검증 시험대", "url": "u3", "companies": []},
                {"published": "2026-11-20", "source": "전기신문", "title": "[단독] SK온, LFP로 ‘제주 25년 장기계약’ 입찰 참여…초장기 수명 검증 시험대", "url": "u4", "companies": []},
                {"published": "2026-11-19", "source": "mk.co.kr", "title": "[단독] 현대차 '집콕 근무' 사라진다", "url": "u5", "companies": ["현대차"]},
                {"published": "2026-11-19", "source": "매일경제", "title": "[단독] 현대차, 채용 웹사이트서 ‘재택근무’ 항목삭제…집콕 원천차단 속도", "url": "u6", "companies": ["현대차"]}]
        out = v.fold_same_outlet([dict(r) for r in rows])
        self.assertEqual([r["title"] for r in out], ["[단독] 법원, 현대모비스 램프사업 분할 반발 근로자 가처분 기각",
                                                    "[단독] SK온, LFP로 ‘제주 25년 장기계약’ 입찰 도전…초장기 수명 검증 시험대",
                                                    "[단독] 현대차 '집콕 근무' 사라진다",
                                                    "[단독] 현대차, 채용 웹사이트서 ‘재택근무’ 항목삭제…집콕 원천차단 속도"])   # 다른 매체·다른 기사는 그대로
        self.assertEqual(out[0]["url"], "u2")

    def test_dandok_publisher_tails_are_stripped(self):
        # 11-22 dandok_monitor: ' - 머니투데이'가 두 번 붙은 제목, ' By EBN'·' By The Guru - In…' 꼬리
        self.assertEqual(v.strip_publisher("[단독]'TF' 보면 현대차그룹 미래 보인다..대거 신설 - 머니투데이 - 머니투데이"), "[단독]'TF' 보면 현대차그룹 미래 보인다..대거 신설")
        # 12-12: 매체 칸에 주소가 온 줄은 도메인으로, 이름은 그대로
        self.assertEqual(v.outlet_name("https://www.the-today.com/"), "the-today.com")
        self.assertEqual(v.outlet_name("the-today.com"), "the-today.com")
        self.assertEqual(v.outlet_name("한국경제"), "한국경제")
        self.assertIsNone(v.outlet_name(None))
        self.assertEqual(v.strip_publisher("[단독] 현대차, 하이브리드 승부수...열효율 45% ’린번 엔진’ 꺼냈다 By EBN"), "[단독] 현대차, 하이브리드 승부수...열효율 45% ’린번 엔진’ 꺼냈다")
        self.assertEqual(v.strip_publisher("[단독] 포스코인터, 러시아서 ’떼인 돈’ 받는다 By The Guru - In"), "[단독] 포스코인터, 러시아서 ’떼인 돈’ 받는다")
        self.assertEqual(v.strip_publisher("[단독] 현대제철, 인천 전기로 신설…2028년 가동 목표 - 매일경제"), "[단독] 현대제철, 인천 전기로 신설…2028년 가동 목표")
        self.assertEqual(v.strip_publisher("[단독] LS-니꼬동제련 지분 정리"), "[단독] LS-니꼬동제련 지분 정리")     # 제목 속 하이픈은 그대로

    def test_health_marks_missing_and_not_connected_sources(self):
        health = self.build()["health"]
        by = {r["source"]: r for r in health["items"]}
        self.assertTrue(by["나라장터 입찰공고"]["problem"])
        self.assertTrue(by["자동차 뉴스 수집"]["problem"])  # file missing in fixture
        self.assertIn("0건이 아니다", health["rule"])

    def test_direct_source_failure_names_last_ok_and_reason_12_22(self):
        # 12-22 15:26: '직접 원천 scourt-case-releases: failed · 2.5시간 전'의 시간은 마지막 정상 수집부터 잰 것인데 실패 시각처럼 읽혔고,
        # 실패 이유(목록 두 쪽 모두 응답 시간 초과)가 없었다
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "pre_scoop.json", {
            "sourceObservations": {"sources": {"direct:scourt-case-releases": {
                "status": "failed", "lastOk": "2026-12-22T12:55:11+09:00", "lastFail": "2026-12-22T15:05:44+09:00", "failStreak": 1}}},
            "directSourceDiagnostics": {"scourt-case-releases": {"pagesAttempted": 2, "pagesFetched": 0, "errors": [
                "/supreme/news/NewsListAction.work?gubun=702: URLError: <urlopen error timed out>",
                "/portal/news/NewsListAction.work?gubun=6: URLError: <urlopen error timed out>"]}}})
        now = datetime(2026, 12, 22, 15, 26, tzinfo=KST)
        row = {r["source"]: r for r in v.build_health(Path(tmp.name), now)["items"]}["직접 원천 scourt-case-releases"]
        self.assertTrue(row["problem"])
        self.assertEqual(row["ageHours"], 2.5)
        self.assertEqual(row["note"], "시간은 마지막 정상 수집(12-22 12:55)부터 · 연속 실패·부분 1회, 마지막 실패 12-22 15:05"
                                      " · 이번 실행 목록 0/2쪽 읽음 — 오류 2건(응답 시간 초과)")
        # 진단이 없으면 이유 없이, 섞인 오류는 첫 오류 글을 줄여서
        self.assertEqual(v.direct_fail_reason(None), "")
        self.assertEqual(v.direct_fail_reason({"errors": ["detail x: HTTPError: HTTP Error 500", "y: timed out"]}),
                         " · 이번 실행 오류 2건(detail x: HTTPError: HTTP Error 500)")

    def test_direct_sources_failing_together_on_network_errors_say_so_12_23(self):
        # 12-22 20:27: 자동차리콜센터·통합환경허가·노동위 판정 요지가 한 실행에서 함께 응답 시간 초과 → '문제 3곳'으로만 보였다
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        at = "2026-12-22T20:27:26+09:00"
        fail = lambda: {"status": "failed", "lastOk": "2026-12-22T18:04:45+09:00", "lastFail": at, "failStreak": 1}
        to = lambda n: {"pagesAttempted": n, "pagesFetched": 0, "errors": [f"p{i}: URLError: <urlopen error timed out>" for i in range(n)]}
        doc = {"sourceObservations": {"sources": {"direct:car-recalls": fail(), "direct:ieps-permits": fail(), "direct:nlrc-case-summaries": fail(),
                                                  "direct:kepco-enc": {"status": "checked_list_not_exhaustive", "lastOk": at, "failStreak": 0}}},
               "directSourceDiagnostics": {"car-recalls": to(3), "ieps-permits": to(2), "nlrc-case-summaries": to(3)}}
        write(tmp.name, "pre_scoop.json", doc)
        now = datetime(2026, 12, 23, 0, 10, tzinfo=KST)
        by = {r["source"]: r for r in v.build_health(Path(tmp.name), now)["items"]}
        for k in ("car-recalls", "ieps-permits", "nlrc-case-summaries"):
            self.assertTrue(by[f"직접 원천 {k}"]["problem"])
            self.assertTrue(by[f"직접 원천 {k}"]["note"].endswith(
                " · 같은 실행에서 직접 원천 3곳이 함께 접속 실패 — 러너 쪽 접속 장애일 수 있음(원천 고장으로 단정 못 함 · 다음 실행에 다시)"), by[f"직접 원천 {k}"]["note"])
        self.assertNotIn("직접 원천 kepco-enc", by)
        # 접속 오류가 아닌 실패가 섞이면(HTTP 500) 그 원천은 빼고 센다 — 2곳이면 붙이지 않는다
        doc["directSourceDiagnostics"]["ieps-permits"] = {"errors": ["p: HTTPError: HTTP Error 500"]}
        write(tmp.name, "pre_scoop.json", doc)
        by = {r["source"]: r for r in v.build_health(Path(tmp.name), now)["items"]}
        self.assertNotIn("함께 접속 실패", by["직접 원천 car-recalls"]["note"])
        self.assertNotIn("함께 접속 실패", by["직접 원천 ieps-permits"]["note"])

    def test_weekday_only_contract_ledger_does_not_warn_on_sunday(self):
        # 11-22(일) 09:36: 금요일 08:10 판이 49.3시간으로 '⚠ 계약 공시 원장'이 떴다 — 평일(월~금)만 도는 원천이다.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        sunday = datetime(2026, 11, 22, 9, 36, tzinfo=KST)
        write(tmp.name, "digests/recent_contracts_latest.json", {"generatedAt": "2026-11-20T08:20:00+09:00", "status": "ok"})
        row = {r["source"]: r for r in v.build_health(Path(tmp.name), sunday)["items"]}["계약 공시 원장"]
        self.assertFalse(row["problem"])
        self.assertEqual(row["ageHours"], 49.3)
        self.assertIn("주말 33.6시간 빼면 15.7시간", row["note"])
        # 월요일 판을 놓치면 화요일 아침엔 여전히 알린다(주말 48시간을 빼도 48시간 넘음).
        tuesday = datetime(2026, 11, 24, 9, 0, tzinfo=KST)
        row = {r["source"]: r for r in v.build_health(Path(tmp.name), tuesday)["items"]}["계약 공시 원장"]
        self.assertTrue(row["problem"])
        # 평일만 도는 원천이 아닌 것(DART 출입처 공시)은 주말도 그대로 센다.
        write(tmp.name, "digests/dart_beat_run_health_latest.json", {"generatedAt": "2026-11-20T08:20:00+09:00", "status": "ok"})
        row = {r["source"]: r for r in v.build_health(Path(tmp.name), sunday)["items"]}["DART 출입처 공시"]
        self.assertTrue(row["problem"])
        self.assertNotIn("note", row)

    def test_weekday_only_governance_and_earnings_skip_weekend_12_19(self):
        # 12-19(토) 15:58: 지분공시 금요일 07:41 판이 '32.3시간 전'으로만 보였다 — 평일만 도는 원천이라 주말 시간을 빼고 센다
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "digests/governance_latest.json", {"generatedAt": "2026-12-18T07:41:00+09:00", "status": "complete"})
        write(tmp.name, "digests/earnings_compare_latest.json", {"generatedAt": "2026-12-18T21:40:00+09:00", "status": "complete"})
        saturday = datetime(2026, 12, 19, 15, 58, tzinfo=KST)
        by = {r["source"]: r for r in v.build_health(Path(tmp.name), saturday)["items"]}
        gov, earn = by["지분공시(대량보유·임원 소유)"], by["공시 시즌 비교표(원가율·판관비율·직원 수)"]
        self.assertFalse(gov["problem"])
        self.assertIn("평일(월~금)만 갱신 — 주말 16.0시간 빼면 16.3시간", gov["note"])
        self.assertFalse(earn["problem"])
        self.assertIn("평일(월~금)만 갱신", earn["note"])
        # 월요일 판을 놓치면 화요일 아침엔 알린다(예전 96시간 문턱은 목요일에야 알렸다)
        tuesday = datetime(2026, 12, 22, 9, 0, tzinfo=KST)
        by = {r["source"]: r for r in v.build_health(Path(tmp.name), tuesday)["items"]}
        self.assertTrue(by["지분공시(대량보유·임원 소유)"]["problem"])

    def test_patent_rows_skip_weekend_12_20(self):
        # 12-20: 특허 공개 수집은 평일만 돈다 — 금요일 08:34 판이 월요일 08:40엔 72시간을 넘어 월요일 판 전 거짓 ⚠가 될 수 있었다
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "digests/patent_run_health_latest.json", {"generatedAt": "2026-12-18T08:36:00+09:00", "status": "ready"})
        write(tmp.name, "digests/kipris_account_ledger_latest.json", {
            "month": "2026-12", "counted": 632, "monthlyLimit": 900, "effectiveNextProbeAt": {},
            "lastSuccessAt": {"patent": "2026-12-18T08:34:00+09:00", "trademark": "2026-12-14T19:01:00+09:00"}})
        rows = lambda now: {r["source"]: r for r in v.build_health(Path(tmp.name), now)["items"]}
        monday = rows(datetime(2026, 12, 21, 8, 40, tzinfo=KST))
        self.assertFalse(monday["특허 파이프라인"]["problem"])
        self.assertIn("평일(월~금)만 갱신", monday["특허 파이프라인"]["note"])
        self.assertFalse(monday["KIPRIS 특허·상표"]["problem"])
        self.assertIn("평일(월~금)만 갱신 — 주말 48.0시간 빼면 24.1시간", monday["KIPRIS 특허·상표"]["note"])
        # 월요일 판을 놓치고 화요일(쉬는 날)을 지나 수요일 오후까지 없으면 알린다(평일 54시간 넘음)
        wednesday = rows(datetime(2026, 12, 23, 15, 0, tzinfo=KST))
        self.assertTrue(wednesday["특허 파이프라인"]["problem"])
        self.assertTrue(wednesday["KIPRIS 특허·상표"]["problem"])

    def test_g2b_tender_counts_age_on_weekdays_only_12_19(self):
        # 12-19(토): 나라장터 입찰공고는 상태 낱말만 봐서 판이 멈춰도 ⚠가 안 떴다 — 주말을 빼고 30시간 넘으면 문제
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "digests/g2b_source_status_latest.json", {"generatedAt": "2026-12-18T09:40:00+09:00", "status": "checked", "note": "공고≠낙찰"})
        get = lambda now: {r["source"]: r for r in v.build_health(Path(tmp.name), now)["items"]}["나라장터 입찰공고"]
        sunday = get(datetime(2026, 12, 20, 21, 0, tzinfo=KST))
        self.assertFalse(sunday["problem"])
        self.assertIn("공고≠낙찰", sunday["note"])
        self.assertIn("주말 45.0시간 빼면 14.3시간", sunday["note"])
        self.assertFalse(get(datetime(2026, 12, 21, 9, 0, tzinfo=KST))["problem"])   # 월요일 09:35 실행 전
        self.assertTrue(get(datetime(2026, 12, 22, 10, 0, tzinfo=KST))["problem"])    # 월요일 판을 놓침
        weekday = get(datetime(2026, 12, 18, 12, 0, tzinfo=KST))
        self.assertFalse(weekday["problem"])
        self.assertEqual(weekday["note"], "공고≠낙찰")

    def test_scoop_files_do_not_warn_on_weekend_but_still_warn_when_weekday_slot_missed(self):
        # 12-12(토) 15:38: 금요일 밤 판(03:02)이 12.6시간으로 '⚠ 레이더 단독 판정' — 정시 요청은 평일 칸뿐이다
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        for rel in ("scoop.json", "pre_scoop.json"):
            write(tmp.name, rel, {"generatedAt": "2026-12-12T03:02:26+09:00", "status": "ok"})
        saturday = datetime(2026, 12, 12, 15, 38, tzinfo=KST)
        rows = {r["source"]: r for r in v.build_health(Path(tmp.name), saturday)["items"]}
        for label in ("레이더 단독 판정(scoop.json)", "공식 원자료 직접 수집(pre_scoop.json)"):
            self.assertFalse(rows[label]["problem"], label)
            self.assertEqual(rows[label]["ageHours"], 12.6)
            self.assertIn("정시 실행은 평일만(주말엔 늦게 오는 GitHub 예약뿐) — 주말 12.6시간 빼면 0.0시간", rows[label]["note"])
        # 평일 밤 18:00 칸 → 다음 날 06:40 칸(12시간 40분) 사이엔 알리지 않는다
        write(tmp.name, "scoop.json", {"generatedAt": "2026-12-09T18:03:00+09:00", "status": "ok"})
        row = {r["source"]: r for r in v.build_health(Path(tmp.name), datetime(2026, 12, 10, 6, 40, tzinfo=KST))["items"]}["레이더 단독 판정(scoop.json)"]
        self.assertFalse(row["problem"])
        self.assertNotIn("note", row)
        # 월요일 아침 칸까지 놓치면 알린다(금요일 18:00 판, 월요일 08:30: 주말 48시간을 빼도 14.5시간)
        write(tmp.name, "scoop.json", {"generatedAt": "2026-12-11T18:00:00+09:00", "status": "ok"})
        row = {r["source"]: r for r in v.build_health(Path(tmp.name), datetime(2026, 12, 14, 8, 30, tzinfo=KST))["items"]}["레이더 단독 판정(scoop.json)"]
        self.assertTrue(row["problem"])

    def test_coverage_check_reads_month_files_and_refuses_a_broken_one(self):
        # 11-24 월별 분할: 지난 달 기사도 대조에 써야 하고, 달 파일이 어긋나면 색인 없음(0건 아님)으로
        from scripts.press_coverage_index import merge_index, write_split_index
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        dec = datetime(2026, 12, 2, 9, 0, tzinfo=KST)
        rows = [{"title": "현대차 10월 기사", "published": "2026-10-20T09:00:00+09:00", "sourceName": "경제신문",
                 "url": "https://example.com/a", "companies": ["현대차"]},
                {"title": "현대차 12월 기사", "published": "2026-12-01T09:00:00+09:00", "sourceName": "경제신문",
                 "url": "https://example.com/b", "companies": ["현대차"]}]
        write_split_index(root / "digests/press_coverage_index_latest.json", merge_index(None, rows, now=dec), dec)
        full = v.load_press_history(root)
        self.assertEqual(full["itemCount"], 2)
        self.assertEqual(v.CoverageIndex(full, None).ok, True)
        self.assertEqual(len(v.CoverageIndex(full, None).rows), 2)
        shard = root / "digests/press_coverage_index/2026-10.json"
        shard.write_text(shard.read_text(encoding="utf-8").replace("10월", "9월"), encoding="utf-8")
        self.assertIsNone(v.load_press_history(root))
        self.assertEqual(v.CoverageIndex(None, None).check({"companies": ["현대차"], "title": "x"})["status"], "index_unavailable")

    def test_trade_remedy_notice_meets_korean_headline_12_20(self):
        # 12-20 radar_clues: 12-17 미 관보 2026-25716(한국산 용접 송유관 반덤핑 최종 판정)이 하루 앞선 [단독](12-16 23:34,
        # 세아제강)을 두고 '색인 0건'. 영문 제목은 국문 기사와 낱말이 안 겹쳐 고시일 전후 같은 유형 낱말로만 이어진다
        idx = v.CoverageIndex({"items": [
            {"title": "[단독]현대스틸·휴스틸·넥스틸...美, 한국산 송유관 반덤핑 관세 0%→...", "published": "2026-12-16T23:34:00+09:00",
             "sourceName": "sateconomy.co.kr", "url": "https://example.com/a", "companies": ["세아제강"]},
            {"title": "세아제강, 美 관세 50% 부담에 수출 줄어", "published": "2026-12-18T09:00:00+09:00",
             "sourceName": "경제신문", "url": "https://example.com/b", "companies": ["세아제강"]},
        ]}, None)
        item = {"companies": ["현대제철", "세아제강"], "published": "2026-12-17",
                "title": "Welded Line Pipe From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024"}
        got = idx.check(item)
        self.assertEqual(got["status"], "similar_headlines")
        self.assertEqual([m["url"] for m in got["matches"]], ["https://example.com/a"])   # '관세'만 겹친 기사는 안 묶음
        # 내식강(CORE)은 '내식성 철강'으로도 쓴다(12-18 관보 2026-25746 ↔ 12-19 글로벌이코노믹)
        core = v.CoverageIndex({"items": [
            {"title": "미국 상무부, 한국산 냉연강판 사용 태국산 내식성 철강 우회수출 예비...", "published": "2026-12-19T19:32:00+09:00",
             "sourceName": "글로벌이코노믹", "url": "https://example.com/c", "companies": ["포스코"]}]}, None)
        self.assertEqual(core.check({"companies": ["포스코"], "published": "2026-12-18",
                                     "title": "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Preliminary Affirmative "
                                              "Determination of Circumvention of the Antidumping Duty and Countervailing Duty Orders"})["status"],
                         "similar_headlines")
        # 고시일보다 8일 뒤 기사는 같은 유형이어도 안 묶는다
        far = dict(item, published="2026-12-08")
        self.assertEqual(idx.check(far)["status"], "none_in_index")

    def test_supply_chain_headline_is_not_a_supply_contract_story_12_24(self):
        # 12-24 radar_clues(실제 제목): LS일렉트릭 정정 공급계약 단서에 같은 날 '공급망' 기사 두 건이 유사 제목으로 붙었다
        idx = v.CoverageIndex({"items": [
            {"title": "중국, 희토류 통제 해외 장비까지 확대하나…글로벌 공급망 비상", "published": "2026-12-23T10:00:00+09:00",
             "sourceName": "핀포인트뉴스", "url": "https://example.com/a", "companies": ["LS일렉트릭"]},
            {"title": "미중 기술전쟁에 반도체 공급망 휘청…전력 인프라주는 매수 기회될까", "published": "2026-12-23T11:00:00+09:00",
             "sourceName": "핀포인트뉴스", "url": "https://example.com/b", "companies": ["LS일렉트릭"]},
            {"title": "LS일렉트릭, 美 자회사에 초고압변압기 공급…1156억으로 줄어", "published": "2026-12-23T18:00:00+09:00",
             "sourceName": "경제신문", "url": "https://example.com/c", "companies": ["LS일렉트릭"]},
        ]}, None)
        got = idx.check({"companies": ["LS일렉트릭"], "published": "2026-12-23",
                         "title": "엘에스일렉트릭 [기재정정]단일판매ㆍ공급계약체결 — 변경 항목 대조 필요"})
        self.assertEqual([m["url"] for m in got["matches"]], ["https://example.com/c"])

    def test_health_reads_the_result_word_and_flags_failed_runs_12_12(self):
        # 12-12 radar_health: '자동차 뉴스 수집: source_requests_completed'처럼 내부 낱말이 그대로 나왔고, 일부 질의 실패와
        # DART 실행 실패(executionResult — status는 늘 'dart_official_source_execution_health')는 ⚠가 안 붙었다
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        fresh = NOW.isoformat(timespec="seconds")
        write(tmp.name, "digests/auto_news_feed_health_latest.json", {"generatedAt": fresh, "status": "incomplete_queries_or_provider_errors"})
        write(tmp.name, "digests/dart_beat_run_health_latest.json", {"generatedAt": fresh, "status": "dart_official_source_execution_health",
                                                                    "executionResult": "failed_or_skipped_last_execution_old_data_preserved"})
        write(tmp.name, "digests/press_coverage_index_latest.json", {"generatedAt": fresh, "status": "observed_domestic_press_index_not_complete_coverage"})
        rows = {r["source"]: r for r in v.build_health(Path(tmp.name), NOW)["items"]}
        self.assertTrue(rows["자동차 뉴스 수집"]["problem"])
        self.assertEqual(rows["자동차 뉴스 수집"]["status"], "일부 질의 실패·누락")
        self.assertTrue(rows["DART 출입처 공시"]["problem"])
        self.assertEqual(rows["DART 출입처 공시"]["status"], "마지막 실행 실패·건너뜀 — 예전 자료 그대로")
        self.assertEqual(rows["DART 출입처 공시"]["statusCode"], "failed_or_skipped_last_execution_old_data_preserved")
        self.assertFalse(rows["기보도 뉴스 색인"]["problem"])
        self.assertEqual(rows["기보도 뉴스 색인"]["status"], "정상(전수 색인 아님)")
        write(tmp.name, "digests/auto_news_feed_health_latest.json", {"generatedAt": fresh, "status": "source_requests_completed"})
        write(tmp.name, "digests/dart_beat_run_health_latest.json", {"generatedAt": fresh, "status": "dart_official_source_execution_health",
                                                                    "executionResult": "official_list_published"})
        rows = {r["source"]: r for r in v.build_health(Path(tmp.name), NOW)["items"]}
        self.assertEqual((rows["자동차 뉴스 수집"]["status"], rows["자동차 뉴스 수집"]["problem"]), ("정상(질의 모두 응답)", False))
        self.assertEqual((rows["DART 출입처 공시"]["status"], rows["DART 출입처 공시"]["problem"]), ("정상(공시 목록 발행)", False))

    def test_publish_files_near_size_limit_are_flagged(self):
        # 11-24: 1년 기보도 색인이 12MiB 발행 상한을 넘어 Auto Desk가 19회 연속 실패 — 80%부터 미리 알린다
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        root = Path(tmp.name)
        (root / "data.json").write_text("x" * (10 * 1024 * 1024), encoding="utf-8")       # 12MiB의 83%
        (root / "archive.json").write_text("x" * (20 * 1024 * 1024), encoding="utf-8")    # 32MiB의 62% — 아직
        health = v.build_health(root, NOW)
        rows = {r["source"]: r for r in health["items"]}
        row = rows["발행 파일 크기 data.json"]
        self.assertTrue(row["problem"])
        self.assertIn("10.0MiB / 상한 12MiB(83%)", row["note"])
        self.assertIn("'news' 발행 전체가 멈춘다", row["note"])
        self.assertNotIn("발행 파일 크기 archive.json", rows)
        (root / "archive.json").write_text("x" * (27 * 1024 * 1024), encoding="utf-8")    # 84%
        rows = {r["source"]: r for r in v.build_health(root, NOW)["items"]}
        self.assertIn("27.0MiB / 상한 32MiB(84%)", rows["발행 파일 크기 archive.json"]["note"])

    def test_kipris_row_reads_the_shared_ledger_not_the_old_budget_file(self):
        # 11-02: 예전 예산 파일만 읽어 'KIPRIS 특허: ok · 다음 1회 확인 None'이 떴다
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "digests/kipris_source_request_budget_latest.json", {"nextProviderProbeAt": None, "lastProviderResponseAt": "2026-10-20T08:00:00+09:00"})
        write(tmp.name, "digests/kipris_account_ledger_latest.json", {
            "month": "2026-11", "counted": 160, "monthlyLimit": 900, "effectiveNextProbeAt": {},
            "lastSuccessAt": {"patent": (NOW - timedelta(hours=2)).isoformat(), "trademark": (NOW - timedelta(hours=3)).isoformat()}})
        rows = {r["source"]: r for r in v.build_health(Path(tmp.name), NOW)["items"]}
        k = rows["KIPRIS 특허·상표"]
        self.assertNotIn("KIPRIS 특허", rows)
        self.assertFalse(k["problem"])
        self.assertIn("장부 160/900회", k["note"])
        self.assertIn("대기 없음", k["note"])
        self.assertNotIn("None", k["note"])
        write(tmp.name, "digests/kipris_account_ledger_latest.json", {
            "month": "2026-11", "counted": 161, "monthlyLimit": 900, "effectiveNextProbeAt": {"trademark": "2026-11-03T07:10:00+09:00"},
            "lastSuccessAt": {"patent": (NOW - timedelta(hours=110)).isoformat()}})
        k = {r["source"]: r for r in v.build_health(Path(tmp.name), NOW)["items"]}["KIPRIS 특허·상표"]
        self.assertTrue(k["problem"])                       # 특허 평일 62시간(110시간 - 주말 48시간) 성공 없음
        self.assertEqual(k["status"], "waiting")
        self.assertIn("제공기관 대기 상표 2026-11-03T07:10부터", k["note"])
        # 12-18: 묶음별 장부와 특허 한도 닿을 날(이 달 지금까지 속도) — NOW는 10-26
        write(tmp.name, "digests/kipris_account_ledger_latest.json", {
            "month": "2026-10", "counted": 605, "monthlyLimit": 900, "effectiveNextProbeAt": {},
            "groupUsed": {"patent": 468, "trademark": 137}, "groupLimits": {"patent": 700, "trademark": 180, "diagnostic": 20},
            "lastSuccessAt": {"patent": (NOW - timedelta(hours=2)).isoformat()}})
        k = {r["source"]: r for r in v.build_health(Path(tmp.name), NOW)["items"]}["KIPRIS 특허·상표"]
        self.assertIn("묶음별 특허 468/700 · 상표 137/180", k["note"])
        # 특허 공개 수집은 남은 몫이 모자라면 요일을 걸러 쉬며 이어 읽는다 — 하루 속도로 '한도 닿는 날'을 내다보지 않는다
        late = NOW.replace(day=16)
        k = {r["source"]: r for r in v.build_health(Path(tmp.name), late)["items"]}["KIPRIS 특허·상표"]
        self.assertNotIn("쯤 한도", k["note"])

    def test_health_lists_publisher_feeds_refused_repeatedly(self):
        # 12-13: 해외 매체 RSS 두 곳이 11-25부터 21회 연속 거절했는데 원천 상태는 '문제 0곳'이었다
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "digests/global_news_feed_health_latest.json", {"publisherFeedBackoff": {
            "offshoreWIND.biz": {"failures": 21, "since": "2026-11-25T17:30:55+09:00", "errorType": "HTTPError", "until": "2026-12-13T04:31:22+09:00"},
            "Transformers Magazine": {"failures": 1, "since": "2026-12-13T04:11:29+09:00", "errorType": "TimeoutError"},
            "broken": "x"}})
        health = v.build_health(Path(tmp.name), NOW)
        rows = {r["source"]: r for r in health["items"]}
        r = rows["해외 매체 RSS offshoreWIND.biz"]
        self.assertTrue(r["problem"])
        self.assertIn("21회 연속 실패(HTTPError), 2026-11-25 17:30부터", r["note"])
        self.assertIn("다음 재시도 2026-12-13 04:31", r["note"])
        self.assertIn("0건은 미확인", r["note"])
        self.assertNotIn("해외 매체 RSS Transformers Magazine", rows)   # 한 번 시간 초과는 다음 실행에 다시
        self.assertNotIn("해외 매체 RSS broken", rows)
        self.assertEqual(health["problemCount"], sum(1 for x in health["items"] if x["problem"]))

    def test_publisher_refusal_shows_http_status_12_23(self):
        # 12-23: InsideEVs 4회 연속 'HTTPError'만 보여 거절(403)인지 서버 오류(5xx)인지 몰랐다 — 수집기가 붙인 상태 번호를 'HTTP 403'으로
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "digests/global_news_feed_health_latest.json", {"publisherFeedBackoff": {
            "InsideEVs": {"failures": 4, "since": "2026-12-23T01:31:53+09:00", "errorType": "HTTPError_403", "until": "2026-12-23T17:11:36+09:00"},
            "Old": {"failures": 3, "since": "2026-12-23T01:31:53+09:00", "errorType": "HTTPError"}}})
        rows = {r["source"]: r for r in v.build_health(Path(tmp.name), NOW)["items"]}
        self.assertIn("4회 연속 실패(HTTP 403), 2026-12-23 01:31부터", rows["해외 매체 RSS InsideEVs"]["note"])
        self.assertIn("3회 연속 실패(HTTPError)", rows["해외 매체 RSS Old"]["note"])      # 옛 기록은 그대로
        self.assertEqual(v.error_label(None), "오류")
        self.assertEqual(v.error_label("TimeoutError"), "TimeoutError")

    def test_health_says_robots_unknown_instead_of_stale_retry_time_12_17(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "digests/global_news_feed_health_latest.json", {"publisherFeedBackoff": {
            "offshoreWIND.biz": {"failures": 26, "since": "2026-11-25T17:30:55+09:00", "errorType": "HTTPError", "until": "2026-12-18T05:11:49+09:00",
                                 "robotsUnknown": 429, "robotsCheckedAt": "2026-12-18T06:00:00+09:00"}}})
        r = next(x for x in v.build_health(Path(tmp.name), NOW)["items"] if x["source"] == "해외 매체 RSS offshoreWIND.biz")
        self.assertEqual(r["status"], "robots_unknown")
        self.assertIn("robots.txt를 못 읽어(HTTP 429) 피드를 부르지 않음", r["note"])
        self.assertNotIn("다음 재시도", r["note"])

    def test_chronic_robots_unknown_is_info_not_problem_12_18(self):
        # 12-18: 11-25부터 robots.txt가 계속 429인 해상풍력 매체 둘은 알려진 한계 — 안내 줄, 문제 수에 안 셈. 이틀째는 그대로 문제
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        old = (NOW - timedelta(days=20)).isoformat(timespec="seconds")
        new = (NOW - timedelta(days=2)).isoformat(timespec="seconds")
        write(tmp.name, "digests/global_news_feed_health_latest.json", {"publisherFeedBackoff": {
            "offshoreWIND.biz": {"failures": 26, "since": old, "errorType": "HTTPError", "robotsUnknown": 429},
            "Offshore Energy": {"failures": 4, "since": new, "errorType": "HTTPError", "robotsUnknown": 429}}})
        health = v.build_health(Path(tmp.name), NOW)
        rows = {r["source"]: r for r in health["items"]}
        self.assertFalse(rows["해외 매체 RSS offshoreWIND.biz"]["problem"])
        self.assertIn("20일째 같은 상태 — 알려진 한계로 보고 문제 수에는 안 셈", rows["해외 매체 RSS offshoreWIND.biz"]["note"])
        self.assertTrue(rows["해외 매체 RSS Offshore Energy"]["problem"])
        self.assertEqual(health["problemCount"], sum(1 for x in health["items"] if x["problem"]))

    def test_health_lists_robots_blocked_publishers_as_info_12_17(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "digests/global_news_feed_health_latest.json", {"publisherRobots": {
            "Electrek": {"url": "https://electrek.co/feed/", "checkedAt": "2026-12-17T21:00:00+09:00", "allowed": False, "rule": "claudebot ← Disallow: /"},
            "pv magazine": {"url": "https://www.pv-magazine.com/feed/", "checkedAt": "2026-12-17T21:00:00+09:00", "allowed": False},
            "InsideEVs": {"url": "https://insideevs.com/rss/articles/all/", "checkedAt": "2026-12-17T21:00:00+09:00", "allowed": True},
            "offshoreWIND.biz": {"url": "https://www.offshorewind.biz/feed/", "checkedAt": "2026-12-17T21:00:00+09:00", "allowed": None}}})
        health = v.build_health(Path(tmp.name), NOW)
        r = next(x for x in health["items"] if x["status"] == "robots_blocked")
        self.assertEqual(r["source"], "해외 매체 RSS Electrek, pv magazine")
        self.assertFalse(r["problem"])
        self.assertIn("2곳은 robots.txt가 AI 수집기 이름 등을 막아 읽지 않음", r["note"])
        self.assertIn("0건은 미확인", r["note"])

    def test_health_shows_translation_quota_row_only_when_degraded_12_18(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fixture(tmp.name, True)
        write(tmp.name, "digests/global_news_feed_health_latest.json", {"generatedAt": "2026-10-19T17:00:00+09:00", "translation": {
            "statuses": {"translated_ai": 11, "translated_fallback": 30, "translation_failed": 3}, "workerFailures": 2, "quotaOut": True,
            "topReason": "llama-4-scout-17b-16e-instruct: 4006: you have used up your daily free allocation"}})
        r = next(x for x in v.build_health(Path(tmp.name), NOW)["items"] if x["source"] == "외신 번역")
        self.assertEqual((r["status"], r["problem"]), ("quota_out", True))
        self.assertIn("Workers AI 무료 일일 한도 소진(4006)", r["note"])
        self.assertIn("외신 44건 중 AI 번역 11 · 보조 번역(MyMemory) 30 · 번역 안 됨(영어 원제로 실음) 3", r["note"])
        # 모두 AI 번역이면 줄이 없다
        write(tmp.name, "digests/global_news_feed_health_latest.json", {"generatedAt": "2026-10-19T17:00:00+09:00", "translation": {
            "statuses": {"translated_ai": 40, "translated_ai_mt": 2}, "workerFailures": 0, "quotaOut": False}})
        self.assertFalse([x for x in v.build_health(Path(tmp.name), NOW)["items"] if x["source"] == "외신 번역"])
        # 한도는 아닌데 보조 번역만 있으면 문제는 아니고 이유를 적는다
        write(tmp.name, "digests/global_news_feed_health_latest.json", {"generatedAt": "2026-10-19T17:00:00+09:00", "translation": {
            "statuses": {"translated_ai": 40, "translated_fallback": 2}, "workerFailures": 2, "quotaOut": False, "topReason": "HTTP 503"}})
        r = next(x for x in v.build_health(Path(tmp.name), NOW)["items"] if x["source"] == "외신 번역")
        self.assertEqual((r["status"], r["problem"]), ("degraded_translation", False))
        self.assertIn("워커 번역 실패(HTTP 503)", r["note"])

    def test_big_picture_has_no_private_reporter_state(self):
        big = self.build()["big_picture"]
        blob = json.dumps(big, ensure_ascii=False)
        for word in ("package", "feedback", "접음", "발제함"):
            self.assertNotIn(word, blob)
        self.assertTrue(big["topStats"])
        self.assertEqual(big["dandokLast7DaysByCompany"][0]["company"], "현대제철")

    def test_real_operating_files_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = v.build_all(ROOT, Path(tmp), now=NOW)
            self.assertGreater(summary["clues"], 0)
            clues = json.loads((Path(tmp) / "clues.json").read_text(encoding="utf-8"))
            self.assertNotIn(v.TIER_CANDIDATE, {r["tier"] for r in clues["items"]} - {
                r["tier"] for r in clues["items"] if r["source"] in ("레이더",)})
            for row in clues["items"]:
                self.assertIn(row["team"], v.TEAM_ORDER)
                self.assertTrue(row["url"] is None or row["url"].startswith("https://"))


class PatentBuzz(unittest.TestCase):
    """12-18: 국내 공개특허 화제성 — 경쟁지 '특허' 단독이 KIPRIS 공개 3~5일 뒤에 나왔는데 단서엔 날짜 순 5건만 올랐다"""
    def doc(self, items, at="2026-12-18T08:34:00+09:00"):
        return {"generatedAt": at, "items": items}

    def pat(self, app, title, day, *companies):
        return [{"company": c, "applicationNumber": app, "publicationNumber": "10" + app[2:], "publicationDate": day, "title": title}
                for c in companies]

    def test_picks_hot_topics_bulk_and_first_time_tech(self):
        items = []
        items += self.pat("1020250000001", "로봇 타스크 제어 방법 및 장치", "20261211", "현대자동차", "기아")
        items += self.pat("1020250000002", "복수의 차량 간의 화재 확산을 방지하기 위한 방법 및 장치", "20261212", "현대자동차", "기아")
        items += self.pat("1020250000003", "금속 수소화물 기반 저장 시스템의 재생 장치", "20261212", "현대자동차", "기아")   # '소화'가 아니다
        for i in range(7):
            items += self.pat(f"10202500001{i:02d}", "페로브스카이트 태양전지용 페닐계 화합물", "20261211", "한화솔루션")
        items += self.pat("1020250000150", "페로브스카이트 탠덤 태양전지 제조방법", "20261126", "한화솔루션")   # 전에도 낸 기술 — 처음 아님
        items += self.pat("1020250000200", "원자로냉각재펌프용 전동기 고정자의 절연시스템", "20261214", "HD현대일렉트릭")
        # 현대차 연료전지: 다른 날 넷 넘게 낸 무게 1 기술 — 같은 날 넷이어도 빼고, 오래된 공개(8일 넘음)도 뺀다
        for day in ("20261201", "20261203", "20261204", "20261207", "20261208"):
            items += self.pat(f"10202500{day[-4:]}9", "연료전지 스택의 셀 전압 제어 장치", day, "현대자동차")
        for i in range(4):
            items += self.pat(f"102025000300{i}", "연료전지 시스템 및 제어 방법", "20261214", "현대자동차")
        items += self.pat("1020250000400", "로봇 관절용 토크 센서", "20261209", "현대자동차")
        rows = v.from_patent_buzz(self.doc(items))
        got = {(r["signal"], tuple(r["companies"])): r for r in rows}
        self.assertIn(("로봇", ("현대차", "기아")), got)
        self.assertIn(("화재·안전", ("현대차", "기아")), got)
        self.assertFalse([r for r in rows if "수소화물" in r["title"]])
        solar = got[("차세대 태양전지", ("한화솔루션",))]
        self.assertEqual(solar["buzz"], {"score": 6, "topic": "차세대 태양전지", "sameDay": 7})
        self.assertIn("같은 날 같은 기술 7건", solar["note"])
        self.assertEqual(sum(1 for r in rows if r["signal"] == "차세대 태양전지"), 1)       # 무더기는 한 줄
        nuke = got[("원전·초고압", ("HD현대일렉트릭",))]
        self.assertIn("이 회사가 처음 낸 기술", nuke["note"])
        self.assertFalse([r for r in rows if r["signal"] == "수소"])
        self.assertFalse([r for r in rows if "토크 센서" in r["title"]])                     # 12-09 공개는 창(7일) 밖
        r = got[("로봇", ("현대차", "기아"))]
        self.assertEqual((r["kind"], r["source"], r["tier"], r["published"]), ("특허", "KIPRIS 공개특허", v.TIER_LEAD, "2026-12-11"))
        self.assertEqual(r["url"], "https://doi.org/10.8080/1020250000001")
        self.assertIn("특허 공개만으로 사업화·단독 판단 금지", r["note"])

    def test_sound_tech_is_buzz_12_18(self):
        # 경쟁지 [단독] 「전기차 가상 엔진음…현대모비스, AI로 소리 바꾼다」(12-17) ← 12-16 KIPRIS 공개 — 'AI'(무게 2)로만 읽혀 빠졌다
        items = self.pat("1020250000700", "인공지능을 이용한 가상 엔진음 생성 장치 및 그 방법", "20261216", "현대모비스")
        rows = v.from_patent_buzz(self.doc(items))
        self.assertEqual([(r["signal"], r["buzz"]["score"]) for r in rows], [("소리·사운드", 5)])   # 무게 3 + 이 회사 처음 낸 기술 2
        self.assertFalse(v.from_patent_buzz(self.doc(self.pat("1020250000701", "차량용 소음 저감 패널", "20261216", "현대모비스"))))

    def test_three_per_day_and_merge_keeps_buzz(self):
        items = []
        for i, t in enumerate(["로봇 팔", "휴머노이드 손", "화재 감지", "무선 충전 패드", "페로브스카이트 셀"]):
            items += self.pat(f"10202500005{i:02d}", t, "20261216", "기아")
        rows = v.from_patent_buzz(self.doc(items))
        self.assertEqual(len(rows), 3)
        with tempfile.TemporaryDirectory() as root:
            write(root, "digests/patent_hunt_latest.json", self.doc(items))
            write(root, "digests/patent_reporting_triage_latest.json", {"generatedAt": "2026-12-18T10:00:00+09:00", "shortlist": [
                {"publicationNumber": rows[0]["url"].rsplit("/", 1)[-1], "title": "x", "publicationDate": "20261216", "coveredCompanies": ["기아"]}]})
            doc = v.build_clues(Path(root), datetime(2026, 12, 18, 9, 0, tzinfo=KST))
            merged = [x for x in doc["items"] if x["url"] == rows[0]["url"]]
            self.assertEqual(len(merged), 1)
            self.assertIn("buzz", merged[0])                                                # 최근 5건 줄과 합쳐져도 화제성 표시는 남는다


if __name__ == "__main__":
    unittest.main()


class IndustryHuntIds(unittest.TestCase):
    def test_same_title_tenders_get_own_ids_others_keep_theirs(self):
        # 12-12 radar_clues: 같은 제목의 화천군 공고 두 건이 한 단서 id로 떴다
        lead = lambda no: {"source": "나라장터 공공조달", "headline": "접경지역 복합공동체 마을 조성사업 한전선로 세대 인입공사",
                           "fact": "조달청 공개 입찰공고 · 강원특별자치도 화천군 · 낙찰·계약·당사자 공급업체 미확인",
                           "url": f"https://www.g2b.go.kr/link/PNPE027_01/single/?bidPbancNo={no}&bidPbancOrd=000",
                           "verification": f"원문 공고번호 {no} 확인 후 낙찰자·계약·공급사·기보도 대조"}
        other = dict(lead("R26BK01897752"), headline="원전사업처 휴게공간 바닥 타일 설치공사")
        data = {"leads": [lead("R26BK01890275"), lead("R26BK01897221"), other]}
        rows = v.from_industry_hunt_ids(data)
        self.assertEqual(len({r["id"] for r in rows}), 3)
        self.assertEqual(rows[2]["id"], v.from_industry_hunt(data)[2]["id"])   # 겹치지 않는 줄은 id 그대로(처음 본 날 유지)
        self.assertEqual(rows[0]["id"], v.from_industry_hunt_ids(data)[0]["id"])  # 실행마다 같은 id
        with tempfile.TemporaryDirectory() as d:
            write(d, "digests/industry_official_hunt_latest.json", data)
            built = v.build_clues(Path(d), NOW)
            self.assertEqual(len({r["id"] for r in built["items"]}), built["count"])


    def test_first_seen_survives_id_change_for_same_document_12_23(self):
        # 12-23: 11-23 미 관보 냉연 고시가 합쳐진 원천이 바뀌어 id가 바뀌자 firstSeen이 오늘로 — '최근 14시간 새로 잡힌 것'에 올라왔다
        lead = {"source": "나라장터 공공조달", "headline": "변전소 개량 공사", "fact": "조달청 공개 입찰공고",
                "url": "https://www.g2b.go.kr/link/PNPE027_01/single/?bidPbancNo=R26BK01920301&bidPbancOrd=000", "verification": "확인"}
        with tempfile.TemporaryDirectory() as d:
            write(d, "digests/industry_official_hunt_latest.json", {"leads": [lead]})
            first = v.build_clues(Path(d), NOW)
            row = first["items"][0]
            prev = {"items": [dict(row, id="other-source-id", firstSeen="2026-12-14T07:49:47+09:00")]}
            again = v.build_clues(Path(d), NOW + timedelta(days=9), previous=prev)
            self.assertEqual(again["items"][0]["firstSeen"], "2026-12-14T07:49:47+09:00")   # 같은 주소 — 처음 본 시각 이어 받음
            same = v.build_clues(Path(d), NOW + timedelta(days=1), previous={"items": [dict(row, firstSeen="2026-12-15T01:00:00+09:00")]})
            self.assertEqual(same["items"][0]["firstSeen"], "2026-12-15T01:00:00+09:00")   # 같은 id는 그대로
            fresh = v.build_clues(Path(d), NOW + timedelta(days=1), previous={"items": [dict(row, id="x", url="https://other", firstSeen="2026-12-01T00:00:00+09:00")]})
            self.assertEqual(fresh["items"][0]["firstSeen"], (NOW + timedelta(days=1)).isoformat(timespec="seconds"))   # 다른 문서는 새로


class Hs6Monthly(unittest.TestCase):
    def series(self, last_export, last_import=1e6):
        mon = {}
        for y in (2024, 2025, 2026):
            for m in range(1, 13):
                if y == 2026 and m > 10:
                    break
                mon[f"{y}{m:02d}"] = {"exportUsd": "100000000", "exportKg": "1", "importUsd": "10000000", "importKg": "1"}
        mon["202510"]["exportUsd"] = "80000000"
        mon["202610"]["exportUsd"] = str(last_export)
        mon["202610"]["importUsd"] = str(last_import)
        return mon

    def test_regional_customs_month_reads_like_other_stats(self):
        # 12-12: '충남 전기기기(HS85) 수출 202610' → 2026.10, 비교 기준(전년 같은 달)을 주의에
        data = {"generatedAt": "2026-12-12T00:00:00Z", "services": [{"id": "regional", "name": "시도별 품목별", "unit": "천 달러", "rows": [
            {"code": "85", "name": "전기기기", "market": "충남", "flow": "수출", "month": "202610", "current": "16449106",
             "previous": "4596823", "changePercent": 257.8, "sourceUrl": "https://www.data.go.kr/data/15101641/openapi.do"}]}]}
        row = v.from_customs_five(data)[0]
        self.assertEqual(row["label"], "충남 전기기기(HS85) 수출 2026.10")
        self.assertIn("전년 같은 달 대비", row["caveat"])
        self.assertEqual(row["period"], "202610")

    def test_customs_five_reads_hs_only_from_regional_service_12_20(self):
        url = "https://www.data.go.kr/data/15100476/openapi.do"
        data = {"generatedAt": "2026-12-18T18:26:42+09:00", "services": [
            {"id": "regional", "name": "시도별 품목별", "unit": "천 달러", "rows": [
                {"code": "74", "name": "구리", "market": "울산", "flow": "수입", "month": "202611", "current": "427006",
                 "previous": "203901", "changePercent": 109.4, "sourceUrl": url}]},
            {"id": "temper_country", "name": "성질별 국가별", "unit": "달러", "rows": [
                {"code": "27701", "name": "- 기타의 철강재", "market": "중국", "flow": "수입", "month": "202611",
                 "current": "367101435", "previous": "259742022", "changePercent": 41.3, "sourceUrl": url}]},
            {"id": "kind", "name": "종류별", "unit": "달러", "rows": [
                {"code": "27", "name": "기타", "market": "전국", "flow": "수입", "month": "202611",
                 "current": "99999999999", "previous": "1", "changePercent": 900.0, "sourceUrl": url}]}]}
        labels = [r["label"] for r in v.from_customs_five(data)]
        self.assertEqual(labels, ["울산 구리(HS74) 수입 2026.11"])   # 성질별 코드 27701은 HS27이 아니다

    def test_record_month_and_big_yoy_only(self):
        data = {"generatedAt": "2026-11-30T16:59:34+09:00", "items": [
            {"hs6": "854460", "label": "1,000V 초과 전기 도체(HS6)", "team": "전력·에너지", "monthly": self.series(173510000), "sourceUrl": "https://apis.data.go.kr/x"},
            {"hs6": "850423", "label": "변압기", "team": "전력·에너지", "monthly": self.series(99000000), "sourceUrl": "https://apis.data.go.kr/x"},
            {"hs6": "721633", "label": "H형강", "team": "철강·비철", "watchImport": True, "monthly": self.series(99000000, 30000000), "sourceUrl": "https://apis.data.go.kr/x"}]}
        rows = v.from_hs6_monthly(data)
        by = {r["label"]: r for r in rows}
        rec = by["HS854460 1,000V 초과 전기 도체(HS6) 수출 2026.10"]
        self.assertIn("[관측 구간 최대: 2024.01~]", rec["tags"])
        self.assertAlmostEqual(rec["changePercent"], 116.9, places=1)   # 전년 같은 달(8천만 달러) 대비
        self.assertEqual((rec["period"], rec["current"], rec["prior"], rec["unit"]), ("202610", "173510000", "80000000", "달러"))
        self.assertIn("HS721633 H형강 수입 2026.10", by)                  # 수입 지켜보는 품목: 1천만→3천만 달러, 최대
        self.assertNotIn("HS850423 변압기 수출 2026.10", by)              # 전년 대비 +23.8%·최대 아님 → 없음
        self.assertNotIn("HS721633 H형강 수출 2026.10", by)
        self.assertEqual(v.from_hs6_monthly({"items": [{"hs6": "1", "monthly": {"202601": {"exportUsd": "9"}}}]}), [])   # 13달 미만
        # 12-01: 미국향(byCountry.US)도 같은 규칙으로 한 줄
        us = self.series(60000000)
        us["202510"]["exportUsd"] = "27700000"
        data["items"][0]["byCountry"] = {"US": {"monthly": us}}
        by = {r["label"]: r for r in v.from_hs6_monthly(data)}
        self.assertAlmostEqual(by["HS854460 1,000V 초과 전기 도체(HS6) 미국향 수출 2026.10"]["changePercent"], 116.6, places=1)
        self.assertNotEqual(by["HS854460 1,000V 초과 전기 도체(HS6) 미국향 수출 2026.10"]["id"], rec["id"])
        us_row = by["HS854460 1,000V 초과 전기 도체(HS6) 미국향 수출 2026.10"]
        self.assertNotIn("국가 전체", us_row["source"] + us_row["caveat"])   # 12-12: 미국 한정 줄에 '국가 전체'(모든 상대국 합계)를 붙이지 않음
        self.assertIn("미국향", us_row["caveat"])
        self.assertIn("국가 전체", rec["caveat"])
        data["items"][2]["byCountry"] = {"CN": {"monthly": self.series(1, 25000000)}}
        self.assertIn("HS721633 H형강 중국산 수입 2026.10", {r["label"] for r in v.from_hs6_monthly(data)})


class StatsOrder(unittest.TestCase):
    def test_capped_strength_ties_put_the_bigger_change_first(self):
        # 12-12 운영: 2배 넘는 변화는 세기가 같아(100에서 자름) 수집 순서대로 섰다 — [8.3배]가 [2.3배] 뒤
        row = lambda label, change, tags=(): v.stat(kind="hs6", label=label, team="전력·에너지", period="202611", current=1, prior=1,
                                                    unit="달러", change=change, source="관세청", urls=[], generated="", tags=tags)
        ranked = v.rank_stats([row("변압기", 132.9, ("[관측 구간 최대: 2024.01~]",)), row("배전·제어반", 727.6, ("[관측 구간 최대: 2024.01~]",)),
                               row("가스", 116.3), row("H형강", 309.7), row("석탄", 87.7)])
        self.assertEqual([r["label"] for r in ranked], ["배전·제어반", "변압기", "H형강", "가스", "석탄"])
