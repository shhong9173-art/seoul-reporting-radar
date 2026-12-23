"""Automatic prior-capture check of competitor exclusives: same group company first seen before publication + event overlap."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import reverse_prior_capture as r  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 28, 19, 20, tzinfo=KST)
# Real titles from digests/reverse_trace_latest.json (10-28).
TRACE = {"generatedAt": "2026-10-28T15:23:05+09:00", "items": [
    {"articleId": "a1", "title": "[단독] LS일렉트릭, 미국 전기차 충전 특허 거절에 불복…연방항소법원 항소 - 뉴스저널리즘", "published": "2026-10-26T08:00:00+09:00",
     "sourceName": "뉴스저널리즘", "companies": ["LS일렉트릭"], "kind": "회생·소송"},
    {"articleId": "a2", "title": "[단독] 포스코, 미국 상계관세 소송서 패소…탄소배출권 무상할당 보조금 인정 - 뉴스저널리즘", "published": "2026-10-28T10:50:00+09:00",
     "sourceName": "뉴스저널리즘", "companies": ["포스코"], "kind": "통상·관세"},
    {"articleId": "a3", "title": "[단독] '中 홀로서기' 속도 내는 현대차…BAIC, 합작 금융사 지분 전량 정리 '대수술'", "published": "2026-10-22T07:00:00+09:00",
     "sourceName": "X", "companies": ["현대차"], "kind": "자본·지배구조"},
    {"articleId": "a4", "title": "[단독] LG그룹, 현대차 로봇사업 수장 품었다", "published": "2026-10-23T09:00:00+09:00", "sourceName": "Y", "companies": ["현대차"], "kind": "노사·인사"},
    {"articleId": "a5", "title": "[단독] 천보 \"美·中에 차세대 배터리 전해액 수출\"", "published": "2026-10-19T09:00:00+09:00", "sourceName": "Z", "companies": ["천보"]},
    {"articleId": "old", "title": "[단독] 오래된 기사", "published": "2026-08-01T09:00:00+09:00", "companies": ["현대차"]},
]}
DOCS = {
    "us-litigation": {"cases": [
        {"id": "cl:75019340", "beat": ["LS일렉트릭"], "caseName": "In re: LS Electric Co., Ltd.", "category": "연방순회항소법원",
         "summary": "LS일렉트릭, 미국 특허청 특허심판원(PTAB) 결정에 불복해 연방순회항소법원에 항소", "firstSeen": "2026-10-24T07:50:00+09:00", "url": "https://cl/1"},
        {"id": "cl:74869986", "beat": ["포스코"], "caseName": "POSCO v. United States", "category": "국제무역법원(무역구제 소송)",
         "summary": "포스코, 미국 정부를 상대로 국제무역법원에 소송 제기", "firstSeen": "2026-10-01T07:50:00+09:00"}],
        "opinions": [{"id": "op:1", "beat": ["포스코"], "caseName": "POSCO v. United States", "holding": "Sustaining the Department of Commerce's ...",
                      "firstSeen": "2026-10-28T14:55:00+09:00"}]},  # after the article: does not count
    "partner-filings": {"items": [{"id": "hkex:01958:1", "beat": ["현대차"], "filer": "BAIC Motor (01958)",
                                   "title": "MAJOR TRANSACTION - EXIT OF BAIC INVESTMENT FROM ITS INVESTMENT IN BHAF", "date": "2026-10-21", "firstSeen": "2026-10-21T19:40:00+09:00"}]},
    "page-watch": {"events": [{"pageId": "hyundai-us", "company": "현대차", "label": "현대차 미국 차종", "added": {"timing": ["Coming 2027"]}, "detectedAt": "2026-10-20T06:30:00+09:00"}]},
}
CLUES = {"items": [{"id": "c1", "companies": ["현대자동차"], "title": "현대자동차 · 주주총회소집공고", "published": "2026-10-15"}]}


class Capture(unittest.TestCase):
    def test_verdicts_and_lead_time(self):
        doc = r.run(TRACE, DOCS, CLUES, now=NOW)
        by = {x["articleId"]: x for x in doc["articles"]}
        self.assertNotIn("old", by)  # outside the 30-day window
        ls = by["a1"]
        self.assertEqual((ls["verdict"], ls["best"]["source"], ls["best"]["leadHours"]), ("먼저 잡은 후보", "us-litigation", 48.2))
        self.assertIn("소송·판결", ls["best"]["why"])
        self.assertIn("특허·상표", ls["best"]["why"])
        posco = by["a2"]
        # 패소(판결) 기사: 기사 뒤에 본 판결은 빼고, 먼저 본 것은 다른 사건번호일 수 있는 소송 접수뿐 → 같은 회사 항목만
        self.assertEqual((posco["verdict"], posco["best"]["id"]), ("같은 회사 항목만", "cl:74869986"))
        baic = by["a3"]
        self.assertEqual((baic["verdict"], baic["best"]["label"]), ("먼저 잡은 후보", "해외 파트너 공시"))
        self.assertIn("지분·합작·거래", baic["best"]["why"])
        robot = by["a4"]
        self.assertEqual(robot["verdict"], "같은 회사 항목만")  # 현대차 items exist but nothing about a hire
        self.assertEqual(robot["best"]["why"], [])
        # 12-19: 천보(배터리 소재)는 기자 직접 출입처가 아니다 — 레이더가 회사 단위로 보지 않아 '없음'이 아니라 '출입처 밖'으로 따로 센다
        self.assertEqual((by["a5"]["verdict"], by["a5"]["best"]), ("출입처 밖", None))
        self.assertEqual(doc["counts"], {"먼저 잡은 후보": 2, "같은 회사 항목만": 2, "없음": 0, "회사 미상": 0, "출입처 밖": 1})
        self.assertEqual(doc["bySource"]["미국 소송·판결"]["caught"], 1)
        self.assertEqual(doc["bySource"]["해외 파트너 공시"]["leadHours"] if "leadHours" in doc["bySource"]["해외 파트너 공시"] else
                         doc["bySource"]["해외 파트너 공시"]["leadHoursMedian"], 11.3)

    def test_clue_label_names_its_real_origin(self):
        # 11-03 역추적: 미국 관보 상계관세 문서가 '공개 원자료 단서(DART 등)'로 보였다
        m = r.mem("clues", "x", ["현대제철"], "Certain Hot-Rolled Steel ... Final Results", "2026-11-01T00:43:00+09:00", origin="미 연방관보")
        self.assertEqual(r.label_of(m), "공개 원자료 단서(미 연방관보)")
        self.assertEqual(r.label_of(r.mem("clues", "y", ["현대제철"], "t", "2026-11-01")), "공개 원자료 단서(DART 등)")
        self.assertEqual(r.label_of(r.mem("kr-stacks", "z", ["포스코"], "t", "2026-11-01")), "굴뚝 측정(가동 신호)")
        self.assertEqual(r.label_of(r.mem("clues", "o", ["현대제철"], "t", "2026-11-01", origin="OVERSEAS")), "공개 원자료 단서(해외 원자료)")

    def test_one_feed_with_an_unexpected_shape_does_not_stop_the_others(self):
        bad = {**DOCS, "kr-signals": {"decisions": [{"id": "d1", "mentions": ["포스코"], "name": "x", "fileDate": "2026-10-01"}]},
               "page-watch": {"events": [{"pageId": "p", "company": ["not", "a", "string"], "added": ["Coming 2027"], "detectedAt": "2026-10-20T06:30:00+09:00"}]}}
        doc = r.run(TRACE, bad, CLUES, now=NOW)
        self.assertEqual(doc["adapterErrors"], {"kr-signals": "AttributeError"})
        self.assertEqual(doc["counts"]["먼저 잡은 후보"], 2)  # litigation and partner filings still read

    def test_group_names_and_missing_times(self):
        self.assertEqual(r.canon("포스코홀딩스"), "포스코")
        self.assertEqual(r.canon("효성중공업(관련)"), "효성중공업")
        self.assertIsNone(r.mem("x", "1", ["현대차"], "t", None))
        self.assertIsNone(r.mem("x", "1", [], "t", "2026-10-01"))
        self.assertEqual(r.parse_time("20261021").isoformat(), "2026-10-21T00:00:00+09:00")


    def test_feed_with_no_stored_result_is_named_separately_from_failures(self):
        import io
        import os
        from contextlib import redirect_stdout
        from unittest.mock import patch
        import private_store
        sent = {}

        def fake_get(name, token, **_):
            if name == "trademarks":
                return None  # 204: 아직 저장된 결과 없음
            if name == "kr-signals":
                raise private_store.StoreError("private store GET HTTP 500")
            return {}

        def fake_put(name, doc, token, **_):
            sent["doc"] = doc
            return 200
        buf = io.StringIO()
        with patch.object(private_store, "get", fake_get), patch.object(private_store, "put", fake_put), \
                patch.dict(os.environ, {"MCP_ACCESS_TOKEN": "x" * 20}), redirect_stdout(buf):
            r.main()
        self.assertEqual(sent["doc"]["feedsEmpty"], ["trademarks"])
        self.assertEqual(sent["doc"]["feedsFailed"], ["kr-signals:StoreError"])
        self.assertIn("저장 결과 없음 ['trademarks']", buf.getvalue())
        self.assertIn("감시 읽음 42/44", buf.getvalue())   # 11-03: 새 감시 7개, 11-04: 지분·자사주 변동, 11-22: 무역구제·환경허가·정기보고서·국회 7개, 11-29: 나라장터 부정당제재, 12-01: NBIM 의결권, 12-07: 중국 무역구제·미국 로비 공개·유럽 공장 환경영향평가, 12-08: 해외 기업결합 심사, 12-10: 해외 법인 경영진, 12-18: 해외 특허 공개

    def test_url_tail_in_an_index_title_is_not_an_event_word_12_07(self):
        # 12-07 운영: 색인 제목 끝 매체 주소('- https://www.the-today.')의 https·www가 일본 특수관세부회 항목 글(주소 포함)과 겹쳐 '먼저 잡은 후보'
        trace = {"generatedAt": "2026-12-07T15:02:00+09:00", "items": [
            {"articleId": "c3", "title": "[단독] 포스코, UAE·일본 3사와 저탄소 철원 합작 추진…간접 지분 2% 참여 - https://www.the-today.",
             "published": "2026-12-07T11:14:00+09:00", "sourceName": "the-today.com", "companies": ["포스코"]}]}
        docs = {"jp-trade-remedy": {"events": [
            {"id": "jpcouncil:20261120", "kind": "일본 무역구제(특수관세부회 자료)", "tier": "A", "company": "포스코·KG스틸·LG화학", "companies": ["포스코", "KG스틸", "LG화학"],
             "text": "일본 재무성 특수관세부회 회의 자료(2026-11-20 개최) — 한국산 안건 3건: ① 용융아연도금강판 관세 부과(확정) https://www.mof.go.jp/x/kanb20261120.html",
             "detectedAt": "2026-11-21T03:42:00+09:00", "url": "https://www.mof.go.jp/x/kanb20261120.html"}]}}
        doc = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 12, 7, 15, 2, tzinfo=r.KST))
        self.assertNotEqual(doc["articles"][0]["verdict"], "먼저 잡은 후보")
        self.assertEqual(r.nouns("[단독] 포스코, 철원 합작 - https://www.the-today."), {"포스코", "철원", "합작"})
        self.assertEqual(r.nouns("현대차 美 로비 - 토요경제"), {"현대차", "로비"})   # 매체 이름 꼬리는 그대로 지운다

    def test_out_of_beat_articles_are_counted_apart_12_19(self):
        # 12-18 '없음' 9건이 모두 배터리 회사(LG에너지솔루션·삼성SDI·BYD) [단독]이었다 — 출입처가 하나라도 나오면 원래대로 판정한다
        trace = {"items": [
            {"articleId": "b1", "title": "[단독] 타타대우, BYD서 삼성SDI로 배터리 교체", "published": "2026-12-17T18:00:00+09:00", "sourceName": "아주경제",
             "companies": ["BYD", "삼성SDI"]},
            {"articleId": "b2", "title": "[단독] LG엔솔에 유치권 걸었던 캐나다법인, 회생절차", "published": "2026-12-18T18:16:00+09:00", "sourceName": "이데일리",
             "companies": ["LG에너지솔루션", "삼성SDI"]},
            {"articleId": "b3", "title": "[단독] 북미 전기차 배터리 지각변동", "published": "2026-12-17T22:14:00+09:00", "sourceName": "X",
             "companies": ["파나소닉", "포드", "현대차"]},
            {"articleId": "b4", "title": "[단독] GM, 부평 공장 매각 검토", "published": "2026-12-17T10:00:00+09:00", "sourceName": "Y", "companies": ["GM"]}]}
        doc = r.run(trace, {}, {"items": []}, now=dt.datetime(2026, 12, 19, 7, 20, tzinfo=r.KST))
        by = {a["articleId"]: a["verdict"] for a in doc["articles"]}
        self.assertEqual(by, {"b1": "출입처 밖", "b2": "출입처 밖", "b3": "없음", "b4": "없음"})
        self.assertEqual(doc["counts"]["출입처 밖"], 2)
        self.assertEqual(doc["counts"]["없음"], 2)
        self.assertEqual(doc["byOutlet"]["이데일리"]["출입처 밖"], 1)
        self.assertTrue(any(x.startswith("출입처 밖:") for x in doc["rules"]))

    def test_outlet_given_as_an_address_is_one_outlet_12_12(self):
        # 12-12 scoop_reverse: 매체별에 'https://www.the-today.com/ 7'과 'the-today.com 5'가 따로 섰다(제목 끝 주소 꼬리는 #1720이 역추적에서 뗀다)
        trace = {"generatedAt": "2026-12-12T12:29:00+09:00", "items": [
            {"articleId": "t1", "title": "[단독] 기아, 에콰도르서 15개월 연속 판매 1위",
             "published": "2026-12-10T10:14:00+09:00", "sourceName": "https://www.the-today.com/", "companies": ["기아"]},
            {"articleId": "t2", "title": "[단독] 세아제강·현대제철, 美 강관 덤핑률 4.20% 제소 - the-today.com",
             "published": "2026-12-09T07:38:00+09:00", "sourceName": "the-today.com", "companies": ["현대제철"]}]}
        doc = r.run(trace, {}, {"items": []}, now=dt.datetime(2026, 12, 12, 12, 29, tzinfo=r.KST))
        self.assertEqual({a["source"] for a in doc["articles"]}, {"the-today.com"})
        self.assertEqual(doc["byOutlet"]["the-today.com"]["total"], 2)
        self.assertEqual(r.outlet_name("뉴스저널리즘"), "뉴스저널리즘")

    def test_japan_council_item_counts_for_a_bpa_exclusive(self):
        # 11-22 운영: 토요경제 [단독](11-21 22:12)이 '같은 회사 항목만' — 레이더는 11-20 일본 특수관세부회 자료를 A로 잡고 11-21 18:43 알림까지 보냈다
        trace = {"generatedAt": "2026-11-22T07:20:00+09:00", "items": [
            {"articleId": "j1", "title": "[단독] LG화학, 日 BPA 반덤핑관세 대상 제외…금호피앤비 7% 권고", "published": "2026-11-21T22:12:00+09:00",
             "sourceName": "sateconomy.co.kr", "companies": ["LG화학"]}]}
        docs = {"jp-trade-remedy": {"events": [
            {"id": "jpcouncil:20261120", "kind": "일본 무역구제(특수관세부회 자료)", "tier": "A", "company": "포스코·KG스틸·LG화학", "companies": ["포스코", "KG스틸", "LG화학"],
             "text": "일본 재무성 특수관세부회 회의 자료(2026-11-20 개최) — 한국산 안건 3건: ① 용융아연도금강판 관세 부과(확정) / ② 비스페놀A 관세 부과(확정) · 부과 대상에서 제외 LG화학",
             "detectedAt": "2026-11-21T03:42:00+09:00", "url": "https://www.mof.go.jp/x/kanb20261120.html"}]}}
        doc = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 11, 22, 7, 20, tzinfo=r.KST))
        a = doc["articles"][0]
        self.assertEqual((a["verdict"], a["best"]["label"], a["best"]["id"]), ("먼저 잡은 후보", "일본 무역구제 공고", "jpcouncil:20261120"))
        self.assertIn("비스페놀A", a["best"]["why"])


    def test_lobbying_registration_counts_for_the_lobbying_exclusive_12_07(self):
        # 12-03 토요경제 [단독] 「현대차, 美 워싱턴 로비 등록 주체 추가…」 — LDA 새 등록(11-25 게시)을 그 전에 봤다면 먼저 잡은 후보
        trace = {"generatedAt": "2026-12-04T07:20:00+09:00", "items": [
            {"articleId": "l1", "title": "[단독] 현대차, 美 워싱턴 로비 등록 주체 추가…커넥티드카 보안법·US 대응 나서", "published": "2026-12-03T09:00:00+09:00",
             "sourceName": "sateconomy.co.kr", "companies": ["현대차"]}]}
        docs = {"us-lobbying": {"items": [
            {"id": "lda:6d7b", "kind": "새 등록(LD-1)", "tier": "A", "company": "현대차", "firstSeen": "2026-11-26T06:00:00+09:00",
             "text": "미국 로비 공개(LDA) 새 등록(LD-1): HYUNDAI MOTOR COMPANY ← 로비 회사 HMG WASHINGTON DC, LLC · 쟁점 자동차·무역 · 구체 쟁점 «H.R. 8730/S. 4429, Connected Vehicle Security Act of 2026»",
             "url": "https://lda.gov/filings/public/filing/6d7b/print/"},
            {"id": "lda:amend", "kind": "정정", "tier": "C", "company": "현대차", "firstSeen": "2026-11-26T06:00:00+09:00", "text": "정정", "url": "x"}]}}
        doc = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 12, 4, 7, 20, tzinfo=r.KST))
        a = doc["articles"][0]
        self.assertEqual((a["verdict"], a["best"]["label"], a["best"]["id"]), ("먼저 잡은 후보", "미국 로비 공개(LDA)", "lda:6d7b"))
        self.assertEqual(sorted(a["best"]["why"]), ["등록", "로비 등록", "커넥티드카"])
        # 노조 성명의 '로비 농성'은 여전히 잇지 않는다(12-06) — 로비 공개 신고 낱말이 없다
        union = {"union-notices": {"events": [{"id": "un:1", "kind": "노조 성명", "tier": "B", "company": "현대차", "text": "현대차 본사 로비 농성 — 교섭에 나서라",
                                               "detectedAt": "2026-11-26T06:00:00+09:00", "url": "u"}]}}
        self.assertEqual(r.run(trace, union, {"items": []}, now=dt.datetime(2026, 12, 4, 7, 20, tzinfo=r.KST))["articles"][0]["verdict"], "같은 회사 항목만")

    def test_foreign_trademark_counts_for_the_essential_exclusive_12_18(self):
        # 12-17 현대경제신문 [단독] 「현대차, 美·유럽에 정비부품 상표 '에센셜' 출원」 — 레이더는 11-23 미국 상표 새 이름으로 먼저 봤다
        trace = {"generatedAt": "2026-12-18T07:20:00+09:00", "items": [
            {"articleId": "t1", "title": "[단독]현대차, 美·유럽에 정비부품 상표 '에센셜' 출원", "published": "2026-12-17T17:39:00+09:00",
             "sourceName": "현대경제신문", "companies": ["현대차"]}]}
        docs = {"trademarks": {"filings": [], "us": {"filings": [
            {"id": "us:99500001", "company": "현대자동차", "title": "HYUNDAI ESSENTIAL PARTS", "isNew": True, "titleNew": True, "tier": "B",
             "firstSeen": "2026-11-23T07:13:00+09:00", "applicationDate": "2026-11-20", "url": "https://tsdr.uspto.gov/#caseNumber=99500001"}]},
            "eu": {"filings": [{"id": "eu:019457088", "company": "현대자동차", "title": "Hyundai Essential Parts", "isNew": False,
                                "firstSeen": "2026-12-01T07:13:00+09:00", "applicationDate": "2026-11-30"}]}}}
        doc = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 12, 18, 7, 20, tzinfo=r.KST))
        a = doc["articles"][0]
        self.assertEqual((a["verdict"], a["best"]["label"], a["best"]["id"]), ("먼저 잡은 후보", "상표 출원", "us:99500001"))
        self.assertIn("상표 새 이름", a["best"]["why"])
        # 12-18 운영: 같은 회사 국내 '새 이름' 상표(11-30 Genesis Magma)가 더 늦게 잡혀 있어도 기사 제목의 출원 나라(美·유럽)와 같은 관청 출원을 고른다
        docs["trademarks"]["filings"] = [{"id": "tm:현대자동차:genesismagma:20261030", "company": "현대자동차", "title": "Genesis Magma", "titleNew": True,
                                          "firstSeen": "2026-11-30T07:13:00+09:00", "applicationDate": "2026-10-30"}]
        a = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 12, 18, 7, 20, tzinfo=r.KST))["articles"][0]
        self.assertEqual((a["verdict"], a["best"]["id"]), ("먼저 잡은 후보", "us:99500001"))
        self.assertIn("상표 출원 나라", a["best"]["why"])
        # 나라 낱말이 없는 기사 제목이면 나라로 고르지 않는다(두 새 이름이 같은 점수 — 늦게 본 쪽)
        trace2 = {**trace, "items": [{**trace["items"][0], "title": "[단독]현대차, 정비부품 상표 '에센셜' 출원"}]}
        a2 = r.run(trace2, docs, {"items": []}, now=dt.datetime(2026, 12, 18, 7, 20, tzinfo=r.KST))["articles"][0]
        self.assertEqual(a2["best"]["id"], "tm:현대자동차:genesismagma:20261030")
        self.assertNotIn("상표 출원 나라", a2["best"]["why"])
        docs["trademarks"]["filings"] = []
        # 새 이름이 아닌(이미 본 이름) 상표 출원만 있으면 같은 회사 항목만
        docs["trademarks"]["us"]["filings"][0]["titleNew"] = False
        self.assertEqual(r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 12, 18, 7, 20, tzinfo=r.KST))["articles"][0]["verdict"], "같은 회사 항목만")

    def test_three_wrong_links_of_12_18(self):
        # 12-18 18:35 역추적 '먼저 잡은 후보' 11건을 열어 본 엉뚱한 연결 셋(실제 제목·레이더 글)
        fr = r.mem("trade-remedy", "fr:2026-25716", ["현대제철", "세아제강"],
                   "Welded Line Pipe From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024 duty 2.35% 0.00% "
                   "Comment 2: Whether to Continue to Find That a Cost-Based Particular Market Situation (PMS) Exists", "2026-12-16T23:00:00+09:00",
                   "https://www.federalregister.gov/d/2026-25716")
        kita = r.mem("trade-remedy", "kita:ROIL2006060007:재심 · 최종판정|2026-11-05", ["세아제강", "현대제철"],
                     "미국 반덤핑 스탠다드 강관 (Circular Welded Non-Alloy Steel Pipes) — 조사개시 1991-10-04 · 상태 규제중 · 업체 현대스틸·휴스틸 4.20%",
                     "2026-11-24T15:25:00+09:00", None, own="미국")
        union = r.mem("union-notices", "un:ce_B12:220890", ["현대차"],
                      "노조 성명·보도자료 금속노조 보도자료/성명 「[취재요청] 노동배제 산업전환·후퇴하는 노동기본권, 투쟁으로 정면 돌파! 금속노동자대회」",
                      "2026-11-05T12:30:00+09:00")
        items = [fr, kita, union]
        v = lambda title, comps, when: r.match({"title": title, "companies": comps, "published": when}, items)  # noqa: E731
        # ① 일본 가격약속 기사 ↔ 미국 관보 — '가격약속'을 무역구제 낱말로 읽어 나라(日 ≠ 미국)로 거른다
        verdict, best, _ = v("[단독] 철강 가격약속 수락 전례 없는 日…13社 전원 퇴짜, 韓 열연·냉...", ["포스코", "현대제철"], "2026-12-17T10:04:00+09:00")
        self.assertEqual(verdict, "같은 회사 항목만")
        # ② 송유관 기사 ↔ 34분 앞 미국 관보 'Welded Line Pipe'(무역협회 '스탠다드 강관'이 아니라)
        verdict, best, _ = v("[단독]현대스틸·휴스틸·넥스틸...美, 한국산 송유관 반덤핑 관세 0%→...", ["세아제강"], "2026-12-16T23:34:00+09:00")
        self.assertEqual((verdict, best["id"]), ("먼저 잡은 후보", "fr:2026-25716"))
        self.assertIn("송유관", best["why"])
        # 강관 기사는 그대로 무역협회 스탠다드 강관(4.20%)과 잇는다
        verdict, best, _ = v("[단독] 세아제강·현대제철, 美 강관 덤핑률 4.20% 제소…\"0% 빼고 계산\"", ["현대제철", "세아제강"], "2026-12-09T07:38:00+09:00")
        self.assertEqual((verdict, best["id"]), ("먼저 잡은 후보", "kita:ROIL2006060007:재심 · 최종판정|2026-11-05"))
        # ③ '투쟁'은 노조 글 거의 모두에 든다 — 40일 앞 금속노조 대회 취재요청은 같은 사건 근거가 아니다
        verdict, _, _ = v("[단독] 현대차 노조, 사내 방송국 '타격' 투쟁…노사 갈등 격화", ["현대차"], "2026-12-15T13:31:00+09:00")
        self.assertEqual(verdict, "같은 회사 항목만")

    def test_federal_register_clue_gets_the_trade_country_filter_12_18(self):
        # #2077 뒤 운영: 가격약속 기사가 무역구제로 읽히자 이번엔 미국 관보에서 온 공개 원자료 단서(무역구제 감시 밖)와 '관세·무역구제·열연'으로 이어졌다
        docs = {"clues": {"items": [{"id": "0bd47926f6e04a3b", "source": "미 연방관보", "companies": ["포스코", "현대제철"],
                                     "title": "Certain Hot-Rolled Steel Flat Products From the Republic of Korea: Preliminary Results and Rescission, in Part, of "
                                              "Countervailing Duty Administrative Review; 2024", "firstSeen": "2026-12-14T08:14:00+09:00",
                                     "url": "https://www.federalregister.gov/d/2026-25000"},
                                    {"id": "dart1", "source": "DART", "companies": ["포스코"], "title": "포스코 · 열연 관세 대응 공시", "firstSeen": "2026-12-14T08:14:00+09:00"}]}}
        items = r.memory(docs, docs["clues"])
        fr = next(m for m in items if m["id"] == "0bd47926f6e04a3b")
        self.assertEqual(fr.get("own"), "미국")
        self.assertNotIn("own", next(m for m in items if m["id"] == "dart1"))          # 미국 관보 밖 단서는 그대로
        v = lambda title, when: r.match({"title": title, "companies": ["포스코", "현대제철"], "published": when}, [fr])[0]  # noqa: E731
        self.assertEqual(v("[단독] 철강 가격약속 수락 전례 없는 日…13社 전원 퇴짜, 韓 열연·냉...", "2026-12-17T10:04:00+09:00"), "같은 회사 항목만")
        self.assertEqual(v("[단독] 美, 포스코·현대제철 열연 상계관세 예비판정…", "2026-12-15T10:04:00+09:00"), "먼저 잡은 후보")

    def test_us_commerce_notice_title_gets_the_country_filter_from_any_watch_12_18(self):
        # #2079 뒤 19:02 운영: 같은 일본 기사가 이번엔 단독 후보 심사 줄(clue:…, 미국 열연 상계관세 예비 판정 제목)과 이어졌다 —
        # 어느 감시에서 왔든 미국 상무부 관보 제목 꼴이면 미국 무역구제 문서로 본다
        m = r.mem("scoop-screen", "clue:0bd47926f6e04a3b", ["포스코", "현대제철"],
                  "Certain Hot-Rolled Steel Flat Products From the Republic of Korea: Preliminary Results and Rescission, in Part, of Countervailing Duty "
                  "Administrative Review; 2024 (포스코·현대제철)", "2026-12-14T00:00:00+09:00", "https://www.federalregister.gov/d/2026-25000")
        self.assertEqual(r.trade_item_countries(m), {"미국"})
        v = lambda title, when: r.match({"title": title, "companies": ["포스코", "현대제철"], "published": when}, [m])[0]  # noqa: E731
        self.assertEqual(v("[단독] 철강 가격약속 수락 전례 없는 日…13社 전원 퇴짜, 韓 열연·냉...", "2026-12-17T10:04:00+09:00"), "같은 회사 항목만")
        self.assertEqual(v("[단독] 美, 포스코·현대제철 열연 상계관세 예비판정…", "2026-12-15T10:04:00+09:00"), "먼저 잡은 후보")
        # 상무부 관보 꼴이 아닌 글('from Korea …:')은 무역구제 문서로 보지 않는다
        self.assertFalse(r.US_NOTICE.search("POSCO from Korea announced: new plant"))
        self.assertFalse(r.US_NOTICE.search("imposing a definitive anti-dumping duty on imports originating in the Republic of Korea"))

    def test_us_only_watches_get_the_trade_country_filter_12_18(self):
        # #2081 뒤 19:23 운영: 같은 일본 가격약속 기사가 이번엔 미국 로비 공개(LDA) POSCO AMERICA 분기 보고와 이어졌다 — 미국 안에서만 나오는
        # 감시 항목은 나라 '미국'
        lda = r.mem("us-lobbying", "lda:posco-america:2026q3", ["포스코"],
                    "분기 보고(LD-2) 로비 미국 미국 로비 공개(LDA) 분기 보고(LD-2): POSCO AMERICA ← 로비 회사 AKIN GUMP STRAUSS HAUER & FELD · "
                    "2026 3rd Quarter · 쟁점 TRD: antidumping and countervailing duties on hot-rolled steel, price", "2026-12-07T11:52:00+09:00")
        self.assertEqual(r.trade_item_countries(lda), {"미국"})
        v = lambda title: r.match({"title": title, "companies": ["포스코", "현대제철"], "published": "2026-12-17T10:04:00+09:00"}, [lda])[0]  # noqa: E731
        self.assertEqual(v("[단독] 철강 가격약속 수락 전례 없는 日…13社 전원 퇴짜, 韓 열연·냉..."), "같은 회사 항목만")
        self.assertEqual(v("[단독] 포스코, 美 열연 상계관세 대응 로비 확대"), "먼저 잡은 후보")

    def test_trade_article_does_not_link_to_factory_product_lists_12_18(self):
        # #2088 뒤 19:35 운영: 같은 일본 가격약속 기사가 이번엔 10-26 포스코 공장 새 등록(주생산품 열연·후판·냉연)과 이어졌다
        fac = r.mem("kr-official", "fac:posco", ["포스코"], "공장 새 등록 (주)포스코 철강재, 열연, 후판, 선재, 냉연, 용융아연, 전기강판", "2026-10-26T22:18:00+09:00")
        v = lambda title: r.match({"title": title, "companies": ["포스코", "현대제철"], "published": "2026-12-17T10:04:00+09:00"}, [fac])[0]  # noqa: E731
        self.assertEqual(v("[단독] 철강 가격약속 수락 전례 없는 日…13社 전원 퇴짜, 韓 열연·냉연"), "같은 회사 항목만")
        self.assertEqual(v("[단독] 포스코, 열연 공장 새로 짓는다…관세 피해 대응"), "먼저 잡은 후보")      # 공장 기사는 그대로
        # BPA 기사: 공장 등록(BPA 품목) 대신 일본 특수관세부회 자료
        bpa_fac = r.mem("kr-official", "fac:lgchem", ["LG화학"], "공장 새 등록 (주)엘지화학 용성1-2단지 BZPG,Cumene,Phenol,Acetone,BPA,SAP,PC", "2026-11-03T14:38:00+09:00")
        council = r.mem("jp-trade-remedy", "jpcouncil:20261120", ["LG화학"], "일본 재무성 특수관세부회 회의 자료 — 비스페놀A 관세 부과(확정) · 부과 대상에서 제외 LG화학",
                        "2026-11-21T03:42:00+09:00")
        verdict, best, _ = r.match({"title": "[단독] LG화학, 日 BPA 반덤핑관세 대상 제외…금호피앤비 7% 권고", "companies": ["LG화학"],
                                    "published": "2026-11-21T22:12:00+09:00"}, [bpa_fac, council])
        self.assertEqual((verdict, best["id"]), ("먼저 잡은 후보", "jpcouncil:20261120"))
        self.assertEqual(r.match({"title": "[단독] LG화학, 日 BPA 반덤핑관세 대상 제외…금호피앤비 7% 권고", "companies": ["LG화학"],
                                  "published": "2026-11-21T22:12:00+09:00"}, [bpa_fac])[0], "같은 회사 항목만")

    def test_us_patent_publication_counts_for_the_patent_exclusive_12_18(self):
        # 12-15 뉴스저널리즘 [단독] 「한화솔루션, 차세대 태양전지 효율 높일 신소재 美 특허 2건 공개」 — 레이더가 그 전에 미국 공개를 새로 봤다면 먼저 잡은 후보
        trace = {"generatedAt": "2026-12-16T07:20:00+09:00", "items": [
            {"articleId": "p1", "title": "[단독] 한화솔루션, 차세대 태양전지 효율 높일 신소재 美 특허 2건 공개", "published": "2026-12-15T18:09:00+09:00",
             "sourceName": "newsj.co.kr", "companies": ["한화솔루션"]}]}
        docs = {"epo-patents": {"filings": [
            {"id": "US2026380001A1", "country": "US", "date": "2026-12-10", "title": "PEROVSKITE SOLAR CELL AND METHOD FOR MANUFACTURING SAME",
             "companies": ["한화솔루션"], "isNew": True, "firstSeen": "2026-12-13T06:40:00+09:00", "url": "https://worldwide.espacenet.com/patent/search?q=pn%3DUS2026380001A1"},
            {"id": "US2026000009A1", "country": "US", "date": "2026-11-01", "title": "OLD BASELINE", "companies": ["한화솔루션"], "isNew": False,
             "firstSeen": "2026-11-14T06:40:00+09:00", "url": "x"}]}}
        doc = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 12, 16, 7, 20, tzinfo=r.KST))
        a = doc["articles"][0]
        self.assertEqual((a["verdict"], a["best"]["label"], a["best"]["id"]), ("먼저 잡은 후보", "해외 특허 공개(EP·WO·US)", "US2026380001A1"))
        self.assertTrue(doc["feedsLoaded"]["epo-patents"])
        # 기준선(첫 조회)으로 받은 옛 공개만 있으면 먼저 잡은 것으로 치지 않는다
        only_old = {"epo-patents": {"filings": [docs["epo-patents"]["filings"][1]]}}
        self.assertNotEqual(r.run(trace, only_old, {"items": []}, now=dt.datetime(2026, 12, 16, 7, 20, tzinfo=r.KST))["articles"][0]["verdict"], "먼저 잡은 후보")

    def test_patent_links_need_the_same_technology_word_12_18(self):
        # 12-18 역추적을 열어 보니 특허 기사 둘이 기술이 다른 특허와 이어졌다 — 기억 글 머리 '특허 공개 patent'의 '공개'·'특허'와
        # 개념(화재·전지)만 겹쳤다. 특허 항목은 같은 기술 낱말(한·영 짝)이 있어야 잇는다
        pat = lambda iid, text, seen, comps: r.mem("epo-patents", iid, comps, f"특허 공개 patent {text}", seen, "https://e/" + iid)  # noqa: E731
        kia = pat("EP4847100A1", "유럽 EP 배터리 소화 시스템 SYSTEMS AND METHODS FOR BATTERY FIRE SUPPRESSION", "2026-12-05T06:40:00+09:00", ["기아"])
        wo = pat("WO2026251420A1", "국제 PCT WO 태양전지 증착 장치 및 이를 포함하는 태양전지 제조 시스템 SOLAR CELL DEPOSITION APPARATUS",
                 "2026-12-12T06:40:00+09:00", ["한화솔루션"])
        us = pat("US2026380001A1", "미국 美 US PEROVSKITE SOLAR CELL AND METHOD FOR MANUFACTURING SAME", "2026-12-13T06:40:00+09:00", ["한화솔루션"])
        v = lambda title, comps, when, items: r.match({"title": title, "companies": comps, "published": when}, items)  # noqa: E731
        # 화재 '감지'로 스스로 대피하는 기술 ≠ 배터리 소화 시스템
        self.assertEqual(v("[단독] 기아차, 주차 중 화재 감지하면 차량 스스로 대피하는 기술 특허...", ["기아"], "2026-12-08T09:14:00+09:00", [kia])[0],
                         "같은 회사 항목만")
        # 소화 특허 기사면 잇는다(한·영 짝 '소화' ↔ fire suppression)
        verdict, best, _ = v("[단독] 기아, 배터리 화재 진압 특허 유럽 공개", ["기아"], "2026-12-08T09:14:00+09:00", [kia])
        self.assertEqual((verdict, best["id"]), ("먼저 잡은 후보", "EP4847100A1"))
        self.assertIn("소화", best["why"])
        # 태양전지 기사: 같은 기술 분야면 잇고, 기사에 더 가까운(늦게 본) 미국 공개를 고른다 — '공개'·'신소재'·'차세대'는 셈에서 뺀다
        verdict, best, _ = v("[단독] 한화솔루션, 차세대 태양전지 효율 높일 신소재 美 특허 2건 공개", ["한화솔루션"], "2026-12-15T18:09:00+09:00", [wo, us])
        self.assertEqual((verdict, best["id"]), ("먼저 잡은 후보", "US2026380001A1"))
        self.assertNotIn("공개", best["why"])
        # 기술 낱말이 하나도 안 겹치면(특허·공개만) 같은 회사 항목만
        self.assertEqual(v("[단독] 한화솔루션, 美 특허 2건 공개", ["한화솔루션"], "2026-12-15T18:09:00+09:00", [wo, us])[0], "같은 회사 항목만")

    def test_distinctive_same_number_is_event_evidence_12_18(self):
        # 「[단독]금호타이어, 베트남산 美 상계관세 3.55% 확정…켄다와 세율 역전」(12-16 03:24) — 레이더는 4.4시간 앞 미국 관보 최종(표 세율 3.55%)을 잡아
        # 12-15 23:45 즉시 알림까지 보냈는데, '관세·무역구제' 개념 하나만 겹쳐 '같은 회사 항목만'이었다
        fr = r.mem("trade-remedy", "fr:2026-25622", ["금호타이어"],
                   "Passenger Vehicle and Light Truck Tires From the Socialist Republic of Vietnam: Final Results of the Countervailing Duty Administrative "
                   "Review; 2023 duty 3.55% 1.23%", "2026-12-15T23:00:00+09:00", "https://www.federalregister.gov/d/2026-25622")
        verdict, best, _ = r.match({"title": "[단독]금호타이어, 베트남산 美 상계관세 3.55% 확정…켄다와 세율 역전", "companies": ["금호타이어"],
                                    "published": "2026-12-16T03:24:00+09:00"}, [fr])
        self.assertEqual((verdict, best["id"]), ("먼저 잡은 후보", "fr:2026-25622"))
        self.assertIn("같은 숫자 3.55%", best["why"])
        self.assertEqual(best["numbers"]["found"], ["3.55%"])
        # 둥근 수(25%)만 같으면 근거로 안 친다
        fr25 = r.mem("trade-remedy", "fr:x", ["현대제철"], "Steel Products From the Republic of Korea: Final Results duty 25.00%", "2026-12-15T23:00:00+09:00")
        self.assertEqual(r.match({"title": "[단독] 美, 현대제철 철강에 관세 25% 부과", "companies": ["현대제철"], "published": "2026-12-16T03:24:00+09:00"},
                                 [fr25])[0], "같은 회사 항목만")
        self.assertTrue(r.distinctive_number("4.20%") and r.distinctive_number("969억"))
        self.assertFalse(r.distinctive_number("25%") or r.distinctive_number("1000억"))

    def test_kipris_patents_from_the_digest_count_12_18(self):
        # 12-16 비즈월드 [단독] 「기아, '작업마다 스스로 행동계획 바꾸는 로봇' 기술 특허 출원」 — 레이더 KIPRIS 감시는 12-14에 '로봇 타스크 제어 방법 및 장치'를
        # 봤다(digests/patent_hunt_latest.json firstObservedAt). 같은 날 본 '로봇 관절용 토크 센서'(12-16)보다 작업(타스크) 특허를 고른다
        row = lambda company, title, pub, appl, seen, **kw: {"company": company, "title": title, "publicationNumber": pub, "applicationNumber": appl,  # noqa: E731
                                                                "firstObservedAt": seen, "initialBaseline": False, "historicalBackfill": False, "themes": [], **kw}
        digest = {"items": [row("기아", "로봇 타스크 제어 방법 및 장치", "1020260175001", "1020250073091", "2026-12-14"),
                            row("현대자동차", "로봇 타스크 제어 방법 및 장치", "1020260175001", "1020250073091", "2026-12-14"),
                            row("기아", "로봇 관절용 토크 센서", "1020260180002", "1020250075122", "2026-12-16"),
                            row("기아", "옛 기준선 로봇", "1020260000003", "1020250000003", "2026-11-01", initialBaseline=True)]}
        items = r.memory({"kipris-patents": digest}, {"items": []})
        k = sorted(m["id"] for m in items if m["source"] == "kipris-patents")
        self.assertEqual(k, ["kipris:1020260175001", "kipris:1020260180002"])          # 공동 출원 한 항목, 기준선 뺌
        task = next(m for m in items if m["id"] == "kipris:1020260175001")
        self.assertEqual((task["companies"], task["seen"].isoformat()), (["기아", "현대차"], "2026-12-14T09:00:00+09:00"))
        verdict, best, _ = r.match({"title": "[단독] 기아, '작업마다 스스로 행동계획 바꾸는 로봇' 기술 특허 출원", "companies": ["기아"],
                                    "published": "2026-12-16T10:44:00+09:00"}, items)
        self.assertEqual((verdict, best["id"], best["label"]), ("먼저 잡은 후보", "kipris:1020260175001", "국내 특허 공개(KIPRIS)"))

    def test_generic_words_do_not_tie_an_entertainment_scoop_to_a_patent_12_22(self):
        # 12-22 오늘의 레이더: 「[단독] 싸이커스 … KGMA 대상 받는 날」(회사 GM·기아로 색인)이 11-30 기아 국내 특허와 '대상·받는'으로 이어졌다
        row = {"company": "기아", "title": "국내 이동식 충전 서비스를 제공받는 충전 대상 차량 및 그의 위치 제공 방법", "publicationNumber": "1020260168994",
               "applicationNumber": "1020250068994", "firstObservedAt": "2026-11-30", "initialBaseline": False, "historicalBackfill": False, "themes": []}
        items = r.memory({"kipris-patents": {"items": [row]}}, {"items": []})
        verdict, _, _ = r.match({"title": "[단독] 싸이커스 “무대 끝나고 숨이 차야 우리답죠…KGMA 대상 받는 날...", "companies": ["GM", "기아"],
                                 "published": "2026-12-21T06:05:00+09:00"}, items)
        self.assertNotEqual(verdict, "먼저 잡은 후보")
        self.assertTrue({"대상", "받는"}.isdisjoint(r.nouns("[단독] 기아 충전 대상 차량 받는 서비스")))

    def test_uk_investee_administration_counts_for_the_envisics_exclusive_12_07(self):
        # 경쟁지 [단독] 「현대모비스, 6년 베팅한 英 '엔비직스' 법정관리…'장부가 969억→0원 위기'」 — 출자 영국 법인 법정관리 서류를 먼저 봤다면 먼저 잡은 후보
        trace = {"generatedAt": "2026-12-06T07:20:00+09:00", "items": [
            {"articleId": "e1", "title": "[단독] 현대모비스, 6년 베팅한 英 '엔비직스' 법정관리…'장부가 969억→0원 위기'", "published": "2026-12-05T09:00:00+09:00",
             "sourceName": "x.co.kr", "companies": ["현대모비스"]}]}
        docs = {"overseas-registry": {"companies": [], "investeeEvents": [
            {"id": "chinv:11089212:AM01x", "tier": "A", "companies": ["현대모비스"], "name": "ENVISICS LTD", "word": "법정관리", "date": "2026-12-01",
             "firstSeen": "2026-12-02T06:00:00+09:00", "url": "https://find-and-update.company-information.service.gov.uk/company/11089212/filing-history",
             "text": "현대모비스(지분 9.6%) 출자 영국 법인 ENVISICS LTD(11089212) — 법정관리인(administrator) 선임 통지(AM01) 2026-12-01"},
            {"id": "chinv:1:DS02x", "tier": "C", "companies": ["현대모비스"], "name": "X LTD", "word": "해산", "firstSeen": "2026-12-02T06:00:00+09:00", "text": "철회"}]}}
        doc = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 12, 6, 7, 20, tzinfo=r.KST))
        a = doc["articles"][0]
        self.assertEqual((a["verdict"], a["best"]["id"]), ("먼저 잡은 후보", "chinv:11089212:AM01x"))
        self.assertIn("회생·파산", a["best"]["why"])
        self.assertNotIn("chinv:1:DS02x", {m["id"] for m in r.memory(docs, {})})   # C(철회 등)는 기억에 넣지 않는다

    def test_kita_event_label_is_not_written_twice_12_19(self):
        ev = {"id": "kita:ROIL2006060007:재심", "pageId": "kita", "country": "미국", "companies": ["세아제강"],
              "label": "미국 반덤핑 스탠다드 강관 (Circular Welded Non-Alloy Steel",
              "text": "미국 반덤핑 · 스탠다드 강관 (Circular Welded Non-Alloy Steel Pipe) — 조사개시 1991-11-13 · 상태 규제중",
              "detectedAt": "2026-11-24T15:25:00+09:00", "url": "https://www.kita.net/x"}
        other = {**ev, "id": "tra:AD0092:1", "label": "영국 TRA S-PVC", "text": "Suspension polyvinylchloride 의견서", "caseId": "AD0092"}
        mem = {m["id"]: m["text"] for m in r.memory({"trade-remedy": {"events": [ev, other]}}, {})}
        self.assertEqual(mem["kita:ROIL2006060007:재심"], ev["text"])                   # 이름이 글 머리와 같으면 한 번만
        self.assertTrue(mem["tra:AD0092:1"].startswith("영국 TRA S-PVC anti-dumping Suspension"))   # 다른 글은 그대로

    def test_china_trade_remedy_event_is_read(self):
        docs = {"cn-trade-remedy": {"events": [{"id": "cntr:64ee", "kind": "중국 무역구제(예비 판정)", "tier": "A", "company": "LG화학", "companies": ["LG화학"],
                                               "text": "중국 상무부 무역구제 공고 — NBR 예비 판정", "detectedAt": "2026-12-01T12:20:00+09:00", "url": "https://trb.mofcom.gov.cn/x.html"}]}}
        mem = r.memory(docs, {})
        self.assertEqual([m["source"] for m in mem if m["id"] == "cntr:64ee"], ["cn-trade-remedy"])

    def test_plant_permit_before_the_article(self):
        trace = {"generatedAt": "2026-11-20T15:00:00+09:00", "items": [
            {"articleId": "b1", "title": "[단독] LS전선, 구미에 희토류 영구자석 공장 증설", "published": "2026-11-18T08:00:00+09:00",
             "sourceName": "X", "companies": ["LS전선"]}]}
        docs = {"kr-building": {"permits": [
            {"id": "bld:1", "company": "LS전선", "companies": ["LS전선"], "archGbCdNm": "신축", "mainPurpsCdNm": "공장", "plot": "경상북도 구미시 공단동 1",
             "tier": "A", "firstSeen": "2026-11-02T07:45:00+09:00", "permitted": "2026-10-20"},
            {"id": "bld:2", "company": "LS전선", "companies": ["LS전선"], "archGbCdNm": "증축", "tier": "C", "firstSeen": "2026-11-02T07:45:00+09:00"}]}}
        doc = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 11, 20, 19, 20, tzinfo=r.KST))
        a = doc["articles"][0]
        self.assertEqual(a["verdict"], "먼저 잡은 후보")
        self.assertEqual((a["best"]["label"], a["best"]["id"]), ("공장 부지 건축허가", "bld:1"))

    def test_stack_emission_value_is_not_a_plant_expansion_but_matches_an_emission_story(self):
        # 11-02: '[단독] 포스코 포항 2열연, 가열로 한 기 더'가 포항제철소 질소산화물 초과 측정값과 '공장·생산·포항'으로 묶였다
        stacks = {"kr-stacks": {"events": [
            {"id": "stk:exceed2:포스코:x:228:nox", "kind": "배출허용기준 초과 지속", "company": "포스코", "detectedAt": "2026-11-01T17:18:00+09:00",
             "tier": "A", "text": "㈜포스코 포항제철소 배출구 228번 질소산화물 측정값 152.71이 배출허용기준 140을 넘음"},
            {"id": "stk:exceed:롯데케미칼:y:916:nox", "kind": "배출허용기준 초과(측정값)", "company": "롯데케미칼", "detectedAt": "2026-11-01T16:00:00+09:00",
             "tier": "B", "text": "롯데케미칼㈜ 여수1공장 배출구 916번 질소산화물 측정값 69.95이 배출허용기준 63.8을 넘음"},
            # 같은 날 C '배출구 목록에서 빠짐 — 이후 다시 나타남'(일시적 누락)은 사건으로 세지 않는다
            {"id": "stk:gone:포스코:x:135:2026-11-01", "kind": "배출구 목록에서 빠짐", "company": "포스코", "detectedAt": "2026-11-01T04:22:00+09:00", "tier": "C",
             "text": "㈜포스코 포항제철소 배출구 135번이 굴뚝 자동측정 목록에서 2번 연속 빠짐 — 이후 다시 나타남(측정 2026-11-01 08:00, 일시적 누락)"},
            {"id": "stk:stop:포스코:x:2026-10-31", "kind": "배출구 멈춤 신호", "company": "포스코", "detectedAt": "2026-10-31T09:17:00+09:00", "tier": "B",
             "text": "㈜포스코 포항제철소: 배출구 3개가 3번 연속 평소의 10% 아래 — 다시 측정 중", "_note": "다시 나타남 없음"}]}}
        trace = {"generatedAt": "2026-11-02T10:46:00+09:00", "items": [
            {"articleId": "s1", "title": "[단독] 포스코 포항 2열연, 가열로 한 기 더…연산 500만 톤 생산체계 다진다", "published": "2026-11-02T05:00:00+09:00",
             "sourceName": "철강금속신문", "companies": ["포스코"]},
            {"articleId": "s2", "title": "[단독] 롯데케미칼 여수1공장 질소산화물 배출 기준 넘겨", "published": "2026-11-02T06:00:00+09:00",
             "sourceName": "X", "companies": ["롯데케미칼"]},
            {"articleId": "s3", "title": "[단독] 롯데케미칼 여수1공장 증설 착수", "published": "2026-11-02T07:00:00+09:00",
             "sourceName": "Y", "companies": ["롯데케미칼"]}]}
        doc = r.run(trace, stacks, {"items": []}, now=dt.datetime(2026, 11, 2, 11, 0, tzinfo=r.KST))
        by = {a["articleId"]: a for a in doc["articles"]}
        # 11-08: 약한 개념('생산')과 지명('포항')만 겹친 멈춤 신호는 가열로 증설 기사와 같은 사건 근거가 못 된다 → 같은 회사 항목만
        self.assertEqual(by["s1"]["verdict"], "같은 회사 항목만")
        stacks["kr-stacks"]["events"] = [e for e in stacks["kr-stacks"]["events"] if e["id"] != "stk:stop:포스코:x:2026-10-31"]
        doc = r.run(trace, stacks, {"items": []}, now=dt.datetime(2026, 11, 2, 11, 0, tzinfo=r.KST))
        by = {a["articleId"]: a for a in doc["articles"]}
        self.assertEqual(by["s1"]["verdict"], "같은 회사 항목만")   # C 일시적 누락·배출 초과만 남으면 묶지 않는다
        self.assertEqual(by["s2"]["verdict"], "먼저 잡은 후보")
        self.assertIn("대기 배출", by["s2"]["best"]["why"])
        self.assertEqual(by["s3"]["verdict"], "같은 회사 항목만")   # 사업장 이름의 '공장'은 증설 기사와 묶지 않는다

    def test_new_car_filing_before_the_article(self):
        trace = {"generatedAt": "2026-10-28T15:00:00+09:00", "items": [
            {"articleId": "n1", "title": "[단독] 현대차, 아반떼 N 2027년형 투입…연비 인증 마쳐", "published": "2026-10-23T08:00:00+09:00",
             "sourceName": "X", "companies": ["현대차"]}]}
        docs = {"kr-fuel": {"vehicles": [{"id": "kf:1", "company": "현대차", "maker": "현대자동차(주)", "model": "아반떼 N 2.0 터보", "year": "2027",
                                           "fuel": "휘발유", "kind": "새 모델명", "firstSeen": "2026-10-21T06:10:00+09:00"}]}}
        doc = r.run(trace, docs, {"items": []}, now=NOW)
        a = doc["articles"][0]
        self.assertEqual(a["verdict"], "먼저 잡은 후보")
        self.assertEqual(a["best"]["label"], "국내 연비 신고")


    def test_epa_rule_docket_is_not_a_new_car_capture(self):
        # 10-30 운영: 신차 낱말 하나로 EPA 규제 의견서와 묶인 오탐(실제 제목·의견서 이름)
        trace = {"generatedAt": "2026-10-30T12:55:00+09:00", "items": [
            {"articleId": "c4", "title": "[단독]현대차 미래항공·새만금 사업 가속..신차로 본업 경쟁력↑ - 머니투데이", "published": "2026-10-29T18:10:00+09:00",
             "sourceName": "머니투데이", "companies": ["현대차"]}]}
        docs = {"us-comments": {"items": [{"id": "EPA-HQ-OAR-2025-3297-0160", "company": "현대차", "agency": "EPA",
                                           "docketTitle": "Revision of Tier 4 Phase-in Schedule for Light-Duty and Medium-Duty Vehicles",
                                           "firstSeen": "2026-10-26T21:04:00+09:00"}]},
                "us-epa": {"vehicles": [{"id": "epa:1", "company": "현대차", "kind": "새 모델", "year": "2027", "make": "Hyundai", "model": "IONIQ 6 N",
                                         "range": 250, "firstSeen": "2026-10-20T06:20:00+09:00"}]}}
        doc = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 10, 30, 13, 0, tzinfo=r.KST))
        a = doc["articles"][0]
        self.assertEqual(a["verdict"], "같은 회사 항목만")
        # 차량 항목은 여전히 신차 낱말로 묶인다(EPA 연비 인증 새 모델)
        trace["items"][0]["title"] = "[단독] 현대차, 아이오닉 6 N 美 출시 임박…EPA 인증 마쳐"
        trace["items"][0]["articleId"] = "c5"
        b = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 10, 30, 13, 0, tzinfo=r.KST))["articles"][0]
        self.assertEqual((b["verdict"], b["best"]["id"]), ("먼저 잡은 후보", "epa:1"))

    def test_one_generic_word_is_not_enough_and_duplicates_count_once(self):
        # 10-28 첫 운영 실행의 오탐 2건(실제 제목): '배터리'·'공장'만 겹침
        trace = {"generatedAt": "2026-10-28T15:00:00+09:00", "items": [
            {"articleId": "m1", "title": "[단독] 폭스바겐 멈춘 배터리 불량…현대모비스 스페인 수장 교체", "published": "2026-10-28T11:24:00+09:00", "companies": ["현대모비스"]},
            {"articleId": "h1", "title": "[단독] '회장 4년차' 이재용, 사장단과 현대차 美공장 방문", "published": "2026-10-27T09:00:00+09:00", "companies": ["현대차"]},
            {"articleId": "h2", "title": "[단독] '회장 4년차' 이재용, 사장단과 현대차 美공장 방문", "published": "2026-10-27T09:00:00+09:00", "companies": ["현대차"]}]}
        docs = {"kr-official": {"factories": [
            {"id": "fac:312002020516159", "company": "현대모비스", "registeredOn": "2026-10-20", "cmpnyNm": "(주)현대모비스", "mainProductCn": "배터리 모듈/팩", "firstSeen": "2026-10-26T22:18:00+09:00"},
            {"id": "fac:442002005098935", "company": "현대차", "registeredOn": "2026-10-20", "cmpnyNm": "(주)현대자동차 충청써비스", "mainProductCn": "건설장비 수리", "firstSeen": "2026-10-26T22:18:00+09:00"}]}}
        doc = r.run(trace, docs, {"items": []}, now=NOW)
        self.assertEqual(len(doc["articles"]), 2)
        self.assertEqual({a["articleId"]: a["verdict"] for a in doc["articles"]}, {"m1": "같은 회사 항목만", "h1": "같은 회사 항목만"})


    def test_quotation_subsidiary_and_schedule_a_trademark_suits_are_not_captures(self):
        # 10-31 운영 오탐 2건(실제 제목·항목 이름)
        trace = {"generatedAt": "2026-10-31T01:43:00+09:00", "items": [
            {"articleId": "t1", "title": "[단독] 현대차, 인도서 부품 관세 분쟁 대법원행…세관, 판정 불복 - 뉴스저널리즘", "published": "2026-10-30T16:31:00+09:00",
             "sourceName": "뉴스저널리즘", "companies": ["현대차"]},
            {"articleId": "t2", "title": "[단독] 현대차·기아 ‘E-pit’ 상표권 현대엔지니어링에 넘긴다…12월1일 충전사업 운영 일원화 - 쿠키뉴스", "published": "2026-10-30T17:28:00+09:00",
             "sourceName": "쿠키뉴스", "companies": ["현대차"]}]}
        docs = {"partner-filings": {"items": [
            {"id": "asx:ARU:2026-10-27:Application for quotation of securities - ARU", "beat": ["현대차", "기아"], "filer": "Arafura Rare Earths (ARU)",
             "title": "Application for quotation of securities - ARU", "date": "2026-10-27", "firstSeen": "2026-10-28T02:00:00+09:00"},
            {"id": "edgar:x", "beat": ["현대차"], "filer": "X", "title": "Hyundai Motor America, a subsidiary of Hyundai Motor Company", "date": "2026-10-27",
             "firstSeen": "2026-10-28T02:00:00+09:00"}]},
            "us-comments": {"items": [{"id": "EPA-HQ-OAR-2025-3297-0160", "company": "현대차", "agency": "EPA",
                                       "docketTitle": "Revision of Tier 4 Phase-in Schedule for Light-Duty and Medium-Duty Vehicles",
                                       "firstSeen": "2026-10-26T21:04:00+09:00"}]},
            "us-litigation": {"cases": [{"id": "cl:75032648", "beat": ["현대차"], "category": "지식재산(상표)",
                                         "caseName": "Hyundai Motor Company v. The Partnerships and Unincorporated Associations Identified on Schedule A",
                                         "summary": "trademark counterfeiting", "firstSeen": "2026-10-29T07:51:00+09:00"}]}}
        doc = r.run(trace, docs, {"items": []}, now=dt.datetime(2026, 10, 31, 1, 43, tzinfo=r.KST))
        self.assertEqual({a["articleId"]: a["verdict"] for a in doc["articles"]}, {"t1": "같은 회사 항목만", "t2": "같은 회사 항목만"})
        # 진짜 쿼터·보조금·상표명 낱말은 여전히 잡는다
        rx = dict((n, x) for n, _, x in r.CONCEPTS)["관세·무역구제"]
        import re as _re
        self.assertTrue(all(_re.search(rx, t, _re.I) for t in ["steel safeguard quotas", "countervailable subsidy", "duties on imports"]))
        self.assertFalse(any(_re.search(rx, t, _re.I) for t in ["Application for quotation of securities", "a subsidiary of Hyundai",
                                                                 "Light-Duty and Medium-Duty Vehicles", "heavy duty trucks", "duty-free shop"]))
        self.assertTrue(_re.search(rx, "Countervailing Duty Administrative Review", _re.I))

    def test_ruling_article_counts_a_ruling_seen_before_it(self):
        docs = {"us-litigation": {"cases": [], "opinions": [{"id": "op:1", "beat": ["포스코"], "caseName": "POSCO v. United States",
                "holding": "Sustaining the Department of Commerce's second remand redetermination", "firstSeen": "2026-10-28T07:50:00+09:00"}]}}
        trace = {"items": [TRACE["items"][1]]}
        a = r.run(trace, docs, {"items": []}, now=NOW)["articles"][0]
        self.assertEqual((a["verdict"], a["best"]["id"]), ("먼저 잡은 후보", "op:1"))
        self.assertNotIn("aka", a["best"])   # 판결 번호가 없으면 옛 id도 없다

    def test_ruling_first_seen_on_the_court_list_keeps_its_old_id_12_18(self):
        # 12-17 12:46 현대제철 Slip Op. 26-150 즉시 알림은 'cit:26-150'으로 기록됐고, CourtListener가 올린 뒤 같은 판결은 'op:11441618' 한 줄이다 —
        # 화면이 알림 기록을 옛 id로도 찾도록 best에 aka로 넘긴다
        docs = {"us-litigation": {"cases": [], "opinions": [
            {"id": "op:1", "slipOp": "26-150", "beat": ["포스코"], "caseName": "POSCO v. United States",
             "holding": "Sustaining the Department of Commerce's second remand redetermination", "firstSeen": "2026-10-28T07:50:00+09:00"},
            {"id": "cit:26-151", "slipOp": "26-151", "beat": ["현대제철"], "caseName": "Hyundai Steel Co. v. United States", "firstSeen": "2026-10-28T07:50:00+09:00"}]}}
        a = r.run({"items": [TRACE["items"][1]]}, docs, {"items": []}, now=NOW)["articles"][0]
        self.assertEqual((a["verdict"], a["best"]["id"], a["best"]["aka"]), ("먼저 잡은 후보", "op:1", ["cit:26-150"]))
        items = []
        r._litigation(docs["us-litigation"], lambda m: m and items.append(m))
        self.assertEqual({m["id"]: m.get("aka") for m in items}, {"op:1": ["cit:26-150"], "cit:26-151": None})   # 법원 목록 줄은 그대로


    def test_tracked_case_entries_join_memory_12_18(self):
        # 12-18 주요 소송 추적: 대법원 회의 배정(12-16 기록, 레이더가 처음 본 때)과 12-17 「현대차 美 도난 소송, 내달 8일 대법원 심의」를 잇는다.
        # 기준선·절차(C) 기록은 기억에 넣지 않는다
        docs = {"cases": [], "opinions": [], "itc": [], "tracked": {"cases": [
            {"id": "scotus-26-661", "label": "현대차·기아 도난 소송 집단 합의 이의 상고(미국 대법원 26-661)", "beat": ["현대차", "기아"], "source": "scotus",
             "url": "https://www.supremecourt.gov/x", "entries": [
                 {"id": "track:scotus-26-661:sc:1", "date": "2026-12-16", "text": "DISTRIBUTED for Conference of 1/8/2027.", "tier": "A",
                  "firstSeen": "2026-12-16T23:50:00+09:00", "baseline": False},
                 {"id": "track:scotus-26-661:sc:0", "date": "2026-05-22", "text": "Petition for a writ of certiorari filed.", "tier": "B",
                  "firstSeen": "2026-12-16T23:50:00+09:00", "baseline": True},
                 {"id": "track:scotus-26-661:sc:2", "date": "2026-12-01", "text": "Application (26A1) to extend the time", "tier": "C",
                  "firstSeen": "2026-12-16T23:50:00+09:00", "baseline": False}]}]}}
        items = []
        r._litigation(docs, lambda m: m and items.append(m))
        self.assertEqual([m["id"] for m in items], ["track:scotus-26-661:sc:1"])
        v = r.match({"title": "[단독] 기각일까 심리일까… 현대차 美 도난 소송, 내달 8일 대법원 심의", "companies": ["현대차"],
                     "published": "2026-12-17T21:06:00+09:00"}, items)
        self.assertEqual(v[0], "먼저 잡은 후보")
        # '대법원 상고' 짝은 레이더 쪽 영문(Supreme Court·certiorari)만 — 국내 문서의 '대법원' 낱말은 이 짝으로 세지 않는다
        en = next(e for n, k, e in r.SPECIFIC_RX if n == "대법원 상고")
        self.assertIsNone(en.search("국회 회의록 현대자동차 대법원 판결"))
        self.assertTrue(en.search("대법원 Supreme Court 상고 DISTRIBUTED for Conference"))

    def test_concept_only_long_filings_are_not_captures_but_bilingual_products_are(self):
        # 11-08: 30일 '먼저' 11건 중 엉뚱한 연결 — 개념 하나만 겹친 긴 영문 공시·다른 소송. 한·영 품목(강관↔pipe)·쟁점(탄소배출권↔KAU)은 센다
        items = [r.mem("partner-filings", "edgar:aptv", ["현대차"], "Aptiv PLC (APTV) 10-Q equity method goodwill investment", "2026-11-04T07:00:00+09:00"),
                 r.mem("partner-filings", "edgar:vrsk", ["현대차"], "Verisk Analytics 10-Q District Courts lawsuit", "2026-11-06T07:00:00+09:00"),
                 r.mem("us-litigation", "cl:posco", ["포스코"], "POSCO v. United States 포스코, 미국 정부를 상대로 국제무역법원에 소송 제기", "2026-11-03T07:50:00+09:00"),
                 r.mem("trade-remedy", "fr:pipe", ["현대제철"], "Circular Welded Non-Alloy Steel Pipe From the Republic of Korea: Final Results of Antidumping Duty duty",
                       "2026-11-05T00:00:00+09:00"),
                 r.mem("trade-remedy", "fr:hr", ["포스코"], "Certain Hot-Rolled Steel Flat Products: Final Results of Countervailing Duty duty Comment 5: Whether the Provision of KAUs Confers a Countervailable Benefit",
                       "2026-10-26T21:32:00+09:00")]
        v = lambda title, comp, when: r.match({"title": title, "companies": [comp], "published": when}, items)[0]  # noqa: E731
        self.assertEqual(v("[단독] 제네시스PE, GS건설 지분 전량 노린다", "제네시스", "2026-11-06T11:04:00+09:00"), "회사 미상")
        self.assertEqual(v("[단독] 교섭 의제 제한 안 둔 중노위…현대차, 다음주 불복 소송 가닥", "현대차", "2026-11-06T09:36:00+09:00"), "같은 회사 항목만")
        self.assertEqual(v("[단독] 포스코인터, 러시아서 '떼인 돈' 받는다…현지 법원 '강제집행 승인'", "포스코", "2026-11-05T10:21:00+09:00"), "같은 회사 항목만")
        self.assertEqual(v("[단독] 美, 현대제철 강관 반덤핑 4.20% 확정…휴스틸은 0%", "현대제철", "2026-11-05T08:35:00+09:00"), "먼저 잡은 후보")
        self.assertEqual(v("[단독] 포스코, 미국 상계관세 소송서 패소…탄소배출권 무상할당 보조금 인정", "포스코", "2026-10-28T10:50:00+09:00"), "먼저 잡은 후보")


    def test_foreign_plant_and_other_country_rulings_are_not_captures_11_21(self):
        # 11-21 역추적 '먼저 잡은 후보' 4건 중 2건이 엉뚱한 연결이었다(실제 제목·항목 글)
        items = [r.mem("kr-official", "fac:481212025226282", ["효성중공업"], "공장 새 등록 효성중공업(주) 팔용공장 변압기", "2026-10-26T22:18:00+09:00"),
                 r.mem("us-litigation", "cit:26-131", ["포스코"], "POSCO v. United States opinion", "2026-10-29T01:21:00+09:00")]
        v = lambda title, comp, when: r.match({"title": title, "companies": [comp], "published": when}, items)[0]  # noqa: E731
        self.assertEqual(v("[단독] AI發 변압기 수요 급증…효성중공업, 中 공장 연산 250대로", "효성중공업", "2026-11-19T16:30:00+09:00"), "같은 회사 항목만")
        self.assertEqual(v("[단독] 포스코, 카자흐서 2500만달러 중재판정 집행 항소 기각", "포스코", "2026-11-14T10:01:00+09:00"), "같은 회사 항목만")
        # 국내 공장 기사·미국 소송 판결 기사는 그대로 잇는다
        self.assertEqual(v("[단독] 효성중공업, 창원 변압기 공장 증설", "효성중공업", "2026-11-19T16:30:00+09:00"), "먼저 잡은 후보")
        self.assertEqual(v("[단독] 포스코, 美 국제무역법원 상계관세 소송서 패소", "포스코", "2026-11-14T10:01:00+09:00"), "먼저 잡은 후보")
        # 계열사 이름 낱말('포스코퓨처엠')은 사건 낱말이 아니다(11-21 실제 제목·항목)
        fut = [r.mem("kr-official", "fac:174611000194701", ["포스코"], "공장 새 등록 (주)포스코퓨처엠 청림공장 정형 내화물 , 부정형 내화물", "2026-10-26T22:18:00+09:00")]
        self.assertEqual(r.match({"title": "[단독]포스코퓨처엠, 광양 양극재 신공장 내년까지 가동 연기…LFP 더 키운다", "companies": ["포스코"],
                                  "published": "2026-11-02T17:00:00+09:00"}, fut)[0], "같은 회사 항목만")
        self.assertEqual(r.match({"title": "[단독]포스코퓨처엠, 청림공장 내화물 증설", "companies": ["포스코"],
                                  "published": "2026-11-02T17:00:00+09:00"}, fut)[0], "먼저 잡은 후보")   # 사건 낱말(청림공장·내화물)이 겹치면 그대로
        self.assertTrue(r.FOREIGN_SITE.search("현대차 인도 공장 증설"))
        self.assertFalse(r.FOREIGN_SITE.search("인도네시아"))

    def test_foreign_site_with_place_word_or_city_12_12(self):
        # 12-12 역추적(실제 제목): 나라와 시설 사이에 주 이름이 있거나 도시 이름만 있는 해외 시설 기사가 국내 건축허가·노조 성명과 묶였다
        items = [r.mem("kr-building", "bld:1000000000000001046383", ["현대차"],
                       "공장 건축허가 증축 자동차관련시설 충청북도 옥천군 옥천읍 구일리 837번지 증설 신축 plant factory", "2026-11-22T03:39:00+09:00"),
                 r.mem("union-notices", "un:ce_B12:220939", ["현대차"],
                       "노조 성명 「[취재요청] 현대차비정규직지회 직접고용·해고자복직 촉구 결의대회」 불법파견 공장 생산 파견", "2026-12-01T12:30:00+09:00")]
        v = lambda title: r.match({"title": title, "companies": ["현대차"], "published": "2026-12-10T06:41:00+09:00"}, items)[0]  # noqa: E731
        self.assertEqual(v("[단독]현대차, 인도 텔랑가나 연구센터 착공...1조2000억 투자"), "같은 회사 항목만")
        self.assertEqual(v("[단독] 현대차 '메이드 인 인디아' 가속…첸나이 생산 앞두고 韓실무통 파견"), "같은 회사 항목만")
        # 국내 공장 기사는 그대로 잇는다
        self.assertEqual(v("[단독] 현대차, 옥천 자동차관련시설 증축 착공"), "먼저 잡은 후보")
        self.assertTrue(r.FOREIGN_SITE.search("현대차 美 조지아 공장"))
        # 사이 낱말이 조사로 끝나거나 수출·관세 같은 말이면 해외 시설로 보지 않는다(국내 공장 기사일 수 있다)
        self.assertFalse(r.FOREIGN_SITE.search("美 관세에 공장 증설"))
        self.assertFalse(r.FOREIGN_SITE.search("美 수출 공장 증설"))

    def test_ev_word_alone_is_not_same_event_12_12(self):
        # 12-12 역추적(실제 제목): '전기차'·'배터리'만 겹친 무상수리 공지가 BYD 배터리 분해 기사와 묶였다
        items = [r.mem("kr-free-repair", "grts:4895", ["현대차"],
                       ("국내 무상수리 무상점검 공지 [현대] 아이오닉6 등 4차종 - 무선충전 유닛(WPC) 관련 무상수리 아이오닉6 (CE PE), 스타리아 (US4 PE), "
                        "스타리아 하이브리드 (US4 HEV PE), 스타리아 전기차 (US4 EV) 무선충전 유닛(WPC) 소프트웨어 로직 설정 미흡으로 인해 12V 배터리 방전 가능성"),
                       "2026-12-01T14:30:00+09:00")]
        v = lambda title: r.match({"title": title, "companies": ["현대차"], "published": "2026-12-10T12:33:00+09:00"}, items)[0]  # noqa: E731
        self.assertEqual(v("[단독] 현대차, BYD 배터리까지 뜯어본다…정의선의 中 전기차 승부수"), "같은 회사 항목만")
        # 같은 사건 낱말(무선충전·아이오닉6)이 겹치면 그대로 잇는다
        self.assertEqual(v("[단독] 현대차 아이오닉6 전기차 무선충전 무상수리"), "먼저 잡은 후보")

    def test_india_land_allotment_filing_matches_korean_article_12_23(self):
        # 12-23 운영(실제 제목·공시 첫머리): 인도 법인 땅 배정 공시(A)가 다음 날 [단독] 부지 확보 기사와 낱말이 안 겹쳤다
        items = [r.mem("india-filings", "nse:HMILNSE_22122026091046_HMIEDISCLOSURE.pdf", ["현대차"],
                       ("인수·설비 Hyundai Motor India Limited NSE 공시(2026-12-22 12:42 KST) · General Updates · 「Sub: Allotment of Land to Wholly Owned "
                        "Subsidiary Pursuant to Regulation 30 of the SEBI Listing Regulations we wish to inform you that Company has received an intimation on "
                        "December 21, 2026 from Hyundai Motor India Engineering Private Limited (HMIE), a wholly owned subsidiary of the Company, that it has "
                        "received a Final Allotment Letter from Telangana Industrial Infrastructure Corporation」"), "2026-12-22T12:42:00+09:00"),
                 r.mem("india-filings", "nse:HMILNSE_22122026165548_Addtionaldetails.pdf", ["현대차"],
                       ("Hyundai Motor India Limited NSE 공시(2026-12-22 20:27 KST) · Updates · 「Subject: Clarification on Announcement dated September 03, 2026 "
                        "Change in Senior Management Personnel」"), "2026-12-22T21:09:00+09:00")]
        v, best, _ = r.match({"title": "[단독]현대차, 인도 텔랑가나주에 165만m² 규모 부지 확보", "companies": ["현대차"],
                              "published": "2026-12-23T06:24:00+09:00"}, items)
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "nse:HMILNSE_22122026091046_HMIEDISCLOSURE.pdf"))
        self.assertIsNone(dict((n, e) for n, _, e in r.SPECIFIC_RX)["부지"].search("Motor buses; land vehicles; Land Rover"))
        # 텔랑가나·땅 배정 낱말이 없는 같은 회사 공시만 있으면 그대로
        v, _, _ = r.match({"title": "[단독]현대차, 인도 텔랑가나주에 165만m² 규모 부지 확보", "companies": ["현대차"],
                           "published": "2026-12-23T06:24:00+09:00"}, items[1:])
        self.assertEqual(v, "같은 회사 항목만")

    def test_complaint_article_is_not_free_repair_notice_12_23(self):
        # 12-23 운영(실제 제목·공지): 부품 의혹 고발 기사가 6일 앞 K5 ECU 무상수리 공지와 '불량·엔진'으로 묶였다. 같은 회사 노조 보도자료
        # (협력사 미승인 부품, 11-10)는 그대로 후보로 남는다
        items = [r.mem("kr-free-repair", "grts:4916", ["기아"],
                       ("국내 무상수리 무상점검 공지 [기아] K5 1.6T - 엔진 제어장치(ECU) 관련 무상수리 K5(DL3) 1.6T 퍼지라인 체크밸브 내부 손상으로 "
                        "인한 작동불량으로 연료탱크로의 터보 압력 역류가 발생할 수 있으며"), "2026-12-16T00:23:00+09:00"),
                 r.mem("union-notices", "un:ce_B12:220899", ["현대차"],
                       ("노조 성명·보도자료 금속노조 보도자료/성명 「[보도자료] 현대차, 발레오 미승인 부품에 제재 결정...지회 \"진상규명, 소비자 보호해야\" "
                        "시위 지속」 회장"), "2026-11-10T15:30:00+09:00")]
        v, best, _ = r.match({"title": "[단독] ‘불량 엔진 부품’ 의혹…시민단체, 정의선 회장 또 고발", "companies": ["기아", "현대차"],
                              "published": "2026-12-22T14:45:00+09:00"}, items)
        self.assertNotEqual(best["id"], "grts:4916")
        # 고장·수리 기사는 그대로 무상수리 공지와 잇는다, 고발 기사라도 제목에 리콜·결함 낱말이 있으면 잇는다
        for title in ("[단독] 기아 K5 1.6T 엔진 ECU 불량…퍼지라인 체크밸브 무상수리", "[단독] 기아 K5 엔진 결함 은폐 의혹 고발…ECU 체크밸브"):
            v, best, _ = r.match({"title": title, "companies": ["기아"], "published": "2026-12-22T14:45:00+09:00"}, items)
            self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "grts:4916"), title)

    def test_duty_word_does_not_tie_emission_breach_to_business_transfer_filing_12_24(self):
        # 12-24 역추적(실제 제목): 대기오염물질 자가측정 의무 위반 기사가 여천NCC 영업양수 공시(의무공시 머리말)와 '공장·생산·의무'로 묶였다
        items = [r.mem("dart-counterparty", "dcp:20261211000418", ["한화솔루션"],
                       ("타사 공시 · 자산·영업·지분 거래 상대 여천NCC 공시 「주요사항보고서(영업양수결정)」(20261211) — 한화솔루션이 거래 상대 · "
                        "금액 901,700,000,000원 · 원문 「영업양수 결정 1. 양수영업 에틸렌 생산 공장 … 거래소 의무공시」"), "2026-12-11T16:50:00+09:00")]
        v, _, _ = r.match({"title": "[단독] 한화솔루션 여수공장, 대기오염물질 자가측정 의무 또 위반해 과...", "companies": ["한화솔루션"],
                           "published": "2026-12-23T16:08:00+09:00"}, items)
        self.assertEqual(v, "같은 회사 항목만")
        # 영업양수 기사는 그대로 잇는다
        v, best, _ = r.match({"title": "[단독] 한화솔루션, 여천NCC 에틸렌 공장 영업양수", "companies": ["한화솔루션"],
                              "published": "2026-12-23T16:08:00+09:00"}, items)
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "dcp:20261211000418"))

    def test_same_article_other_headline_counts_once_12_01(self):
        trace = {"items": [
            {"articleId": "n1", "title": "[단독] 정유사 44조원 담합 심의, 내년으로 미뤄져…SK·HD현대오일뱅크 기한 연장 요청", "published": "2026-10-28T09:34:00+09:00",
             "sourceName": "뉴스핌", "companies": ["SK이노베이션"]},
            {"articleId": "n2", "title": "[단독] 정유사 44조원 담합 심의, 내년으로 미뤄져…HD현대오일뱅크 기...", "published": "2026-10-28T09:34:00+09:00",
             "sourceName": "newspim.com", "companies": ["SK이노베이션"]},
            {"articleId": "n3", "title": "[단독] 정유사 담합 과징금 결정", "published": "2026-10-28T11:00:00+09:00", "sourceName": "X", "companies": ["SK이노베이션"]}]}
        doc = r.run(trace, {}, {"items": []}, now=NOW)
        self.assertEqual([a["articleId"] for a in doc["articles"]], ["n3", "n1"])

    def test_placeless_domestic_item_needs_two_event_words_12_01(self):
        # 12-01 역추적(실제 제목·항목 글): 주소 칸이 빈 공장등록 항목이 리튬 한 낱말로 아르헨티나 광산 로열티 기사와 묶였다
        items = [r.mem("kr-official", "fac:174611000074100:new", ["포스코"], "공장 목록에 다시 나옴 주식회사 포스코 · · 주생산품 고순도니켈 제조, 산업용가스, 리튬분말 니켈 산화물, 아연도금 강판, 후판, 냉.열연코일",
                       "2026-11-05T13:10:00+09:00")]
        v = lambda title: r.match({"title": title, "companies": ["포스코"], "published": "2026-12-01T11:08:00+09:00"}, items)[0]  # noqa: E731
        self.assertEqual(v("[단독] 포스코 리튬, 살타주 생산 2위인데 로열티 263분의 1"), "같은 회사 항목만")
        self.assertEqual(v("[단독] 포스코, 리튬분말 공장 새로 짓는다"), "먼저 잡은 후보")         # 제목이 공장 기사면 그대로

    def test_overseas_award_needs_abroad_title_11_21(self):
        # 11-21 기자 기사 대조(실제 제목·항목 글): 국내 한전 해저케이블 수주 기사 ↔ EU TED 덴마크 Energinet 낙찰
        items = [r.mem("overseas-awards", "ted:655836-2026", ["LS전선"], "해외 낙찰 award EU TED Energinet Eltransmission A/S DNK 220 kV Submarine cable systems for offshore wind — 낙찰자 LS Cable & System 수주 입찰",
                       "2026-10-29T09:33:00+09:00")]
        v = lambda title: r.match({"title": title, "companies": ["LS전선"], "published": "2026-11-20T23:09:00+09:00"}, items)[0]  # noqa: E731
        self.assertEqual(v("LS전선, 한전 '화원-안좌' 해저케이블 2차 증설 수주"), "같은 회사 항목만")
        self.assertEqual(v("[단독] LS전선, 덴마크 에너지넷 해저케이블 수주"), "먼저 잡은 후보")      # 해외 사업 기사는 그대로 잇는다
        self.assertFalse(r.FOREIGN_SITE.search("美 관세에 울산 공장 증설"))

    def test_product_words_inside_company_names_are_not_event_words(self):
        # 11-09: 'LS전선'의 전선 ↔ 'LS Cable & System Ltd.'의 cable, 자회사 설립 ↔ Ltd.로 노동위 재심 사건이 '먼저'가 됐다
        items = [r.mem("kr-labor", "labor:00:2026부노46", ["LS전선"], "노동위 심판 회의 중앙노동위원회 사건 2026부노46 「엘에스전선 주식회사(LS Cable & System Ltd.) 부당노동행위 구제 재심신청」",
                       "2026-11-04T10:28:00+09:00"),
                 r.mem("us-litigation", "cl:kumho", ["금호타이어"], "Kumho Tire U.S.A., Inc. employment complaint", "2026-11-02T09:00:00+09:00"),
                 r.mem("overseas-registry", "ch:ls", ["LS전선"], "영국 법인 설립 Companies House LS SUBSEA CABLES UK LIMITED", "2026-11-01T09:00:00+09:00")]
        v = lambda title, comp, when: r.match({"title": title, "companies": [comp], "published": when}, items)  # noqa: E731
        self.assertEqual(v("[단독] LS전선, 장애인 예술단 자회사 ‘누리이음’ 설립…ESG 경쟁력 강화 포석", "LS전선", "2026-11-03T17:00:00+09:00")[0], "같은 회사 항목만")
        self.assertEqual(v("[단독] 금호타이어, 노조 임단협 결렬", "금호타이어", "2026-11-03T09:00:00+09:00")[0], "같은 회사 항목만")
        # 품목 낱말이 회사 이름 밖에 있으면 센다(기사 해저케이블 ↔ 등기 이름 SUBSEA CABLES — 'LS Cable' 회사 이름이 아님)
        verdict, best, _ = v("[단독] LS전선, 영국에 해저케이블 법인 세운다", "LS전선", "2026-11-03T09:00:00+09:00")
        self.assertEqual((verdict, best["id"]), ("먼저 잡은 후보", "ch:ls"))

    def test_ai_and_latin_words_inside_other_words_are_not_event_words_11_30(self):
        # 11-30: 「[단독분석] 철강 4사 AI 전환 투자, 현대제철·포스코가 택한 길」 ↔ ROZE AI INC. F-1/A가 '먼저 잡은 후보'(겹친 낱말 공장·생산·AI)
        items = [r.mem("partner-filings", "edgar:roze", ["포스코"], "EDGAR ROZE AI INC. (RZAI) F-1/A AMENDMENT — factory production plans with POSCO steel",
                       "2026-11-26T07:00:00+09:00"),
                 r.mem("partner-filings", "edgar:main", ["현대제철"], "EDGAR MAINSTREET CORP 8-K — HYUNDAI STEEL supply", "2026-11-26T07:00:00+09:00")]
        verdict, best, _ = r.match({"title": "[단독분석] 철강 4사 AI 전환 투자, 현대제철·포스코가 택한 길", "companies": ["현대제철", "포스코"],
                                    "published": "2026-11-28T06:00:00+09:00"}, items)
        self.assertEqual(verdict, "같은 회사 항목만")
        # 분석 기사는 사건 낱말이 겹쳐도 '먼저 잡은 후보'로 잇지 않는다(포스코 공장등록 '철강재·열연' ↔ '철강 4사')
        fac = items + [r.mem("kr-official", "fac:1", ["포스코"], "공장 새 등록 (주)포스코 철강재, 열연, 후판 생산 공장", "2026-10-26T22:18:00+09:00")]
        v2, best2, n2 = r.match({"title": "[단독분석] 철강 4사 AI 전환 투자, 현대제철·포스코가 택한 길", "companies": ["현대제철", "포스코"],
                                 "published": "2026-11-28T06:00:00+09:00"}, fac)
        self.assertEqual((v2, best2["why"], n2), ("같은 회사 항목만", [], 3))
        self.assertEqual(r.match({"title": "[단독] 포스코, 열연 공장 새로 짓는다", "companies": ["포스코"], "published": "2026-11-28T06:00:00+09:00"}, fac)[0], "먼저 잡은 후보")
        self.assertTrue(r.has_word("HVDC", "LS Cable HVDC order"))
        self.assertFalse(r.has_word("EV", "EVENT DEVELOPMENT"))
        self.assertTrue(r.has_word("해저케이블", "해저케이블법인"))

    def test_article_numbers_are_checked_against_the_radar_text(self):
        # 11-09: '먼저 잡은 후보'에 같은 분야 다른 사실이 섞인다 — 기사 제목 숫자가 레이더 원문(관보 표 세율)에도 있는지 붙인다
        docs = {"trade-remedy": {"federalRegister": [
            {"id": "fr:2026-22630", "named": [{"company": "현대제철"}], "title": "Circular Welded Non-Alloy Steel Pipe From the Republic of Korea: Final Results",
             "rateTable": {"kind": "반덤핑", "rates": {"현대제철": {"rate": 4.2}}, "othersRate": 0.0}, "memoTopics": ["Comment 1"], "firstSeen": "2026-11-05T00:00:00+09:00"},
            {"id": "fr:core", "named": [{"company": "KG스틸"}], "title": "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Preliminary Results of Countervailing Duty",
             "rateTable": {"kind": "상계관세", "rates": {"KG스틸": {"rate": 1.05}}}, "firstSeen": "2026-10-26T21:32:00+09:00"}]}}
        items = r.memory(docs, {})
        self.assertIn("4.20% 0.00%", next(m["text"] for m in items if m["id"] == "fr:2026-22630"))
        # 관보 다음에 본 단서(세율 없음)보다 숫자까지 같은 관보 항목을 고른다
        items.append(r.mem("clues", "clue:pipe", ["현대제철"], "Circular Welded Non-Alloy Steel Pipe From the Republic of Korea: Final Results duty", "2026-11-05T01:00:00+09:00"))
        v, best, _ = r.match({"title": "[단독] 美, 현대제철 강관 반덤핑 4.20% 확정…휴스틸은 0%", "companies": ["현대제철"], "published": "2026-11-05T08:35:00+09:00"}, items)
        self.assertEqual((v, best["id"], best["numbers"]), ("먼저 잡은 후보", "fr:2026-22630", {"article": ["4.20%"], "found": ["4.20%"], "comparable": True}))
        v, best, _ = r.match({"title": "[단독] 美 도금강판 관세 70%대 위협…동국씨엠·KG스틸, 법적 대응 저울질", "companies": ["KG스틸"], "published": "2026-10-30T05:00:00+09:00"}, items)
        self.assertEqual((v, best["numbers"]), ("먼저 잡은 후보", {"article": ["70%대"], "found": [], "comparable": True}))
        # 기사보다 늦게 본 관보 항목은 후보가 못 되지만, 먼저 본 단서가 같은 문서(관보 번호)를 가리키면 그 글의 세율로 숫자를 본다
        late = r.memory({"trade-remedy": {"federalRegister": [dict(docs["trade-remedy"]["federalRegister"][0], firstSeen="2026-11-05T09:00:00+09:00",
                                                                    url="https://www.federalregister.gov/documents/2026/11/05/2026-22630/circular-welded")]}}, {})
        clue = r.mem("clues", "clue:pipe", ["현대제철"], "Circular Welded Non-Alloy Steel Pipe From the Republic of Korea: Final Results duty", "2026-11-05T00:00:00+09:00",
                     "https://www.federalregister.gov/d/2026-22630")
        v, best, _ = r.match({"title": "[단독] 美, 현대제철 강관 반덤핑 4.20% 확정", "companies": ["현대제철"], "published": "2026-11-05T08:35:00+09:00"}, late + [clue])
        self.assertEqual((v, best["id"], best["numbers"]["found"]), ("먼저 잡은 후보", "clue:pipe", ["4.20%"]))
        v, best, _ = r.match({"title": "[단독] 美, 현대제철 강관 반덤핑 4.20% 확정", "companies": ["현대제철"], "published": "2026-11-05T08:35:00+09:00"},
                             [dict(clue, url=None)])
        self.assertEqual(best["numbers"], {"article": ["4.20%"], "found": [], "comparable": False})     # 세율 없는 글 — 비교 못 함
        v, best, _ = r.match({"title": "[단독] 포스코, 美 변압기 관세 정산 보류", "companies": ["현대제철"], "published": "2026-11-05T08:35:00+09:00"}, items)
        self.assertNotIn("numbers", best or {})                                     # 기사 제목에 숫자가 없으면 안 붙임

    def test_numbers_in(self):
        self.assertEqual([x[2] for x in r.numbers_in("1조2000억원 투자·3500억·504MW·휴스틸 0%")], ["1조2000억원", "3500억", "504MW"])
        self.assertEqual(r.same_numbers("3000억대 증설", "투자 3,450억원"), (["3000억대"], ["3000억대"], True))
        self.assertEqual(r.same_numbers("강관 4.2%", "duty 4.20%"), (["4.2%"], ["4.2%"], True))
        self.assertEqual(r.same_numbers("관세 70%대", "duty 80.10%"), (["70%대"], [], True))
        self.assertEqual(r.same_numbers("관세 70%대", "투자 3,450억원"), (["70%대"], [], False))
        # 11-22: 둥근 제목 금액(10조원)은 5%까지 — 고려아연 '74억달러(약 9조8479억원)' ↔ '10조원 프로젝트'
        item = "Korea Zinc secures U.S. power supply for $7.4 billion · 74억달러(약 9조8479억원)"
        self.assertEqual(r.same_numbers("고려아연, 美 통합제련소 전력 사용 승인…10조원 프로젝트 순항", item), (["10조원"], ["10조원"], True))
        self.assertEqual(r.same_numbers("1조원 투자", "투자 1조2000억원"), (["1조원"], [], True))          # 20% 차이는 다름
        self.assertEqual(r.same_numbers("4882억 공급계약 해지", "계약 4,950억원"), (["4882억"], [], True))   # 둥글지 않은 숫자는 1%
        # 12-13: 제목의 한글 천·백 — '1조5천억'을 1조로, '2천500억'을 500억으로 읽어 같은 금액을 '다름'으로 적던 것
        self.assertEqual(r.same_numbers("포스코 1조5천억 투자", "투자금액 1조5000억원"), (["1조5천억"], ["1조5천억"], True))
        self.assertEqual(r.same_numbers("LG화학 2천500억 매각", "매각 금액 2,500억원"), (["2천500억"], ["2천500억"], True))
        self.assertEqual([x[:2] for x in r.numbers_in("3천억대 증설·4백억·1천2백억원·연 1천만 톤·2천억달러")], [(3000, "억"), (400, "억"), (1200, "억"), (1000, "만톤")])
        self.assertEqual(r.same_numbers("3천억 투자", "투자 1조5000억원"), (["3천억"], [], True))
        self.assertEqual([x[2] for x in r.numbers_in("74억달러(약 9조8479억원) · 3억 유로")], ["9조8479억원"])  # 달러·유로 금액은 원화로 안 셈
        self.assertEqual(r.doc_key("https://www.federalregister.gov/documents/2026/11/05/2026-22630/circular"), "fr:2026-22630")
        self.assertEqual(r.doc_key("https://www.federalregister.gov/d/2026-22630"), "fr:2026-22630")

class GenericOverlaps(unittest.TestCase):
    """11-27 radar_today 역추적 '먼저 잡은 후보' 5건 중 2건이 엉뚱한 연결(실제 제목·항목 글)."""
    FAC = r.mem("kr-official", "fac:415502024161684:new", ["현대차"],
                "공장 목록에 다시 나옴 현대자동차(주) · · 주생산품 자동차용 배터리셀, 고성능 배터리 개발, 디지털 검증체계 적용 · 등록 미기재",
                "2026-11-24T08:10:00+09:00")
    COURT = r.mem("clues", "bfdd2260359dc920", ["현대차"], "현대차 아산공장 기름유출 사고…대법, 회사·직원 벌금형 확정 - 대한민국 법원",
                  "2026-11-06T18:06:00+09:00")

    def test_online_sales_article_is_not_a_factory_item(self):
        v, _, n = r.match({"title": "[단독]온라인 힘 주는 현대차, 英 아마존서 자동차 판매", "companies": ["현대차"],
                           "published": "2026-11-26T06:23:00+09:00"}, [self.FAC])
        self.assertEqual((v, n), ("같은 회사 항목만", 1))
        self.assertEqual(r.kind_of("온라인 힘 주는 현대차, 英 아마존서 자동차 판매"), "통계·시장")
        # 생산 라인은 그대로 공장·생산
        self.assertEqual(r.kind_of("현대차, 울산 전기차 라인 증설"), "투자·공장")
        v, best, _ = r.match({"title": "현대차, 배터리셀 생산라인 갖춘다", "companies": ["현대차"],
                              "published": "2026-11-26T06:23:00+09:00"}, [self.FAC])
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "fac:415502024161684:new"))   # '배터리셀' 낱말이 그대로 겹침

    def test_new_lawsuit_article_is_not_an_old_criminal_ruling(self):
        v, _, _ = r.match({"title": "[단독] '현대차 투자' 美 배터리사, 포스코와 손잡은 韓 배터리사에 특허 소송",
                           "companies": ["현대차", "포스코"], "published": "2026-11-25T16:27:00+09:00"}, [self.COURT])
        self.assertEqual(v, "같은 회사 항목만")
        # 판결·항소 기사는 판결 항목과 잇는다
        v, best, _ = r.match({"title": "현대차, 아산공장 기름유출 사고 벌금형 확정 판결에 재심 청구", "companies": ["현대차"],
                              "published": "2026-11-25T16:27:00+09:00"}, [self.COURT])
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "bfdd2260359dc920"))


class ServiceBulletinsAndFreeRepair(unittest.TestCase):
    """11-27: 「[단독] 제네시스, 엔진오일 6회 무상교환이라더니…」가 11-20 B 미국 제조사 통신(엔진오일 소모)을 못 보고 GV80 볼조인트 리콜과
    '같은 회사 항목만'이었다 — 역추적 기억에 제조사 통신·국내 무상수리 공지가 없었다."""
    DOCS = {"us-recalls": {
        "recalls": [{"id": "nhtsa:26V766000", "why": [{"name": "제네시스", "beat": "현대차"}], "models": "GV80 2026", "component": "SUSPENSION:FRONT:CONTROL ARM:UPPER BALL JOINT",
                     "defect": "the front-left upper control arm ball joint may detach", "firstSeen": "2026-11-26T17:10:00+09:00", "url": "https://www.nhtsa.gov/recalls?nhtsaId=26V766"}],
        "tsbs": {"items": [
            {"id": "HMA:doc:26-EM-019G", "tier": "B", "companies": ["현대차"], "brands": ["제네시스"], "kindName": "서비스 공지(수리 지침)",
             "models": [{"model": "GV80", "years": ["2021"]}, {"model": "G80", "years": ["2019"]}], "components": ["ENGINE"],
             "summary": "Certain vehicles equipped with internal combustion engines may exhibit higher-than-expected engine oil consumption.",
             "firstSeen": "2026-11-20T17:10:00+09:00", "added": "2026-11-20", "url": "https://static.nhtsa.gov/odi/tsbs/2026/MC-11040031-0001.pdf"},
            {"id": "HMA:doc:C", "tier": "C", "companies": ["현대차"], "brands": ["현대차"], "summary": "engine oil level sensor", "firstSeen": "2026-11-20T17:10:00+09:00"}]}},
        "kr-fuel": {"vehicles": [], "freeRepair": {"items": [
            {"id": "grts:4893", "no": "4893", "tier": "A", "company": "현대차", "title": "[현대] 그랜저 - 엔진제어장치(ECU) 관련 무상수리", "model": "그랜저 (GN7)",
             "reason": "엔진제어장치(ECU) 촉매 고장진단 기준설정 문제", "firstSeen": "2026-11-26T15:30:00+09:00", "url": "https://www.car.go.kr/ri/grts/list.do#4893"},
            {"id": "grts:4800", "tier": "C", "company": None, "title": "[포르쉐] 카이엔 - 무상수리", "firstSeen": "2026-11-26T15:30:00+09:00"}]}}}

    def test_engine_oil_article_finds_the_bulletin_and_free_repair_notices_are_remembered(self):
        items = r.memory(self.DOCS, {})
        self.assertEqual(sorted(m["id"] for m in items if m["source"] in ("us-tsbs", "kr-free-repair")), ["HMA:doc:26-EM-019G", "grts:4893"])   # 참고(C)·브랜드 없는 글은 뺀다
        v, best, _ = r.match({"title": "[단독] 제네시스, 엔진오일 6회 무상교환이라더니…'알림 떠야 교체'로 슬그머니 '꼼수' 변경", "companies": ["제네시스"],
                              "published": "2026-11-27T06:17:00+09:00"}, items)
        self.assertEqual((v, best["id"], r.label_of(best)), ("먼저 잡은 후보", "HMA:doc:26-EM-019G", "미국 제조사 통신"))
        v, best, _ = r.match({"title": "[단독] 현대차 그랜저 2만대 무상수리…ECU 촉매 경고등", "companies": ["현대차"], "published": "2026-11-27T09:00:00+09:00"}, items)
        self.assertEqual((v, best["id"], r.label_of(best)), ("먼저 잡은 후보", "grts:4893", "국내 무상점검·수리"))
        # #1188 첫 실행: G80 보증 연장 통신 요약의 'model year'가 신차·인증 개념이 돼 신차 기사 3건과 이어졌다
        z06 = r.memory({"us-recalls": {"tsbs": {"items": [{"id": "HMA:Z06G", "tier": "B", "companies": ["현대차"], "brands": ["제네시스"], "kindName": "보증 연장",
              "models": [{"model": "G80 ELECTRIFIED"}, {"model": "GV60"}], "components": ["FUEL/PROPULSION SYSTEM"],
              "summary": "Certain 2023 – 2025 model year Genesis GV60, 2023 – 2025 model year G80 Electrified vehicles: warranty extension for the ICCU.",
              "firstSeen": "2026-11-01T03:36:00+09:00"}]}}}, {})
        for title in ("[단독] 제네시스 G80 하이브리드 연내 나온다...노사 맨아워 합의로 시험차 투입", "[단독]현대차 울산공장 파업…G80 하이브리드 투입 마찰에 라인 멈춰"):
            v, _, _ = r.match({"title": title, "companies": ["제네시스"], "published": "2026-11-11T06:12:00+09:00"}, z06)
            self.assertEqual(v, "같은 회사 항목만", title)
        v, best, _ = r.match({"title": "[단독] 제네시스 G80 전기차 ICCU 보증 연장…국내는 빠져", "companies": ["제네시스"], "published": "2026-11-11T06:12:00+09:00"}, z06)
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "HMA:Z06G"))
        # '지급보증'·'채무보증'은 무상수리·보증 개념이 아니다
        self.assertNotIn("무상수리·보증", {n for n, ko, _ in r.CONCEPTS if __import__("re").search(ko, "현대차, 미국 법인 차입 지급보증 1조")})
        # 엔진오일 낱말 없는 같은 회사 기사는 그대로
        v, _, _ = r.match({"title": "[단독] 현대차, 英 아마존서 자동차 판매", "companies": ["현대차"], "published": "2026-11-27T09:00:00+09:00"}, items)
        self.assertEqual(v, "같은 회사 항목만")


class Places(unittest.TestCase):
    """11-04 기자 기사 대조: 장소 있는 항목은 기사 제목에 같은 지역 이름이 있어야 '먼저 잡은 후보'."""
    ITEMS = [r.mem("kr-building", "bld:947602", ["LS전선"], "공장 건축허가 경상북도 구미시 진평동 643번지 증설 신축 plant factory", "2026-10-29T16:21:00+09:00"),
             r.mem("kr-building", "bld:857775", ["OCI"], "공장 건축허가 증축 공장 전남광주통합특별시 광양시 태인동 1658번지 증설 신축 plant factory", "2026-10-29T17:14:00+09:00")]

    def verdict(self, title, comp, when):
        return r.match({"title": title, "companies": [comp], "published": when}, [m for m in self.ITEMS if m])

    def test_same_city_matches_other_city_or_none_does_not(self):
        v, best, _ = self.verdict("LS전선, 구미에 3500억원 들여 희토류 영구자석 공장 짓는다", "LS전선", "2026-10-30T10:49:00+09:00")
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "bld:947602"))
        v, best, n = self.verdict("LS전선·LS마린솔루션, 504MW 태안해상풍력 해저케이블 일정 확보", "LS전선", "2026-11-02T11:27:00+09:00")
        self.assertEqual((v, n), ("같은 회사 항목만", 1))                   # 태안 기사 ↔ 구미 허가: 낱말만 겹침
        v, _, _ = self.verdict("OCI그룹, 반도체소재사업본부·AX조직 신설", "OCI", "2026-11-02T11:26:00+09:00")
        self.assertEqual(v, "같은 회사 항목만")                              # 지역 없는 조직 기사 ↔ 광양 허가

    def test_place_names(self):
        self.assertEqual(r.places_in("Hanwha Q Cells Cartersville, Georgia air permit"), {"조지아"})
        self.assertEqual(r.places_in("㈜포스코 포항제철소 배출구 39번"), {"포항"})
        self.assertEqual(r.places_in("2027년 예산 음성 안내"), set())     # 흔한 낱말과 겹치는 지명은 안 셈

class Governance(unittest.TestCase):
    def test_kg_steel_treasury_article_matches_disposal(self):
        docs = {"governance": {"items": [
            {"company": "KG스틸", "kind": "자사주 처분 결정", "date": "2026-10-15", "receiptNo": "20261015000414", "routine": False,
             "reason": '처분목적 "임직원 지급을 위한 자기주식 처분" · 2,461,991주·136.9억원', "tags": ["[처분목적: 임직원 보상]", "[보유 자사주의 100%]"]},
            {"company": "현대자동차", "kind": "자사주 처분 결정", "date": "2026-03-26", "receiptNo": "x", "routine": True, "reason": "임원 대상"}]}}
        items = r.memory(docs, {})
        self.assertEqual([m["id"] for m in items if m["source"] == "governance"], ["20261015000414"])   # 일상 보상은 기억에 안 넣음
        v, best, _ = r.match({"title": "주주가치 높인다며 산 자사주…KG스틸, 임직원 보상에 쓴다", "companies": ["KG스틸"], "published": "2026-10-24T09:00:00+09:00"}, items)
        self.assertEqual((v, best["label"]), ("먼저 잡은 후보", "지분·자사주 변동"))

    def test_labor_mediation_then_bargaining_scoop_12_06(self):
        # 12-06 운영: 중노위 'SK이노베이션 등 7개사 노동쟁의 조정신청사건' 2차 조정(12-03) → 12-04 머니투데이 [단독] 임금교섭 타결(제목 'SK이노')
        docs = {"kr-labor": {"events": [
            {"id": "labor:00:2026조정138:2026-12-03", "tier": "A", "company": "SK이노베이션", "kind": "노동위 조정회의",
             "text": "중앙노동위원회 2차조정회의 2026-12-03 14:00 · 사건 2026조정138 「에스케이이노베이션 주식회사 등 7개사 노동쟁의 조정신청사건」",
             "detectedAt": "2026-11-27T17:50:00+09:00"}]}}
        items = r.memory(docs, {})
        art = {"title": "[단독] SK이노, 연말 격려금 200% 쏜다…정유사 중 첫 임금교섭 타결", "companies": ["SK이노"], "published": "2026-12-04T14:30:00+09:00"}
        v, best, _ = r.match(art, items)
        self.assertEqual((v, best["source"]), ("먼저 잡은 후보", "kr-labor"))
        self.assertIn("노사·쟁의", best["why"])
        late = dict(art, published="2026-12-20T14:30:00+09:00")                       # 회의 뒤 3주 — 개념 하나로는 잇지 않는다
        self.assertEqual(r.match(late, items)[0], "같은 회사 항목만")
        self.assertEqual(r.canon("에쓰오일"), "S-OIL")
        self.assertEqual(r.canon("금호석화"), "금호석유화학")

    def test_trade_remedy_article_skips_other_country_items_12_06(self):
        # 12-06 운영: 12-04 「[단독] LG화학, 英 PVC 반덤핑 조사에 뿔났다…」(영국 조사)가 11-27 일본 재무성 확정 관세 공고와 '먼저 잡은 후보'
        jp = {"id": "jptr:ka20261127-2", "tier": "B", "companies": ["LG화학"], "kind": "일본 무역구제 공고",
              "text": "일본 재무성 무역구제 공고(반덤핑(不当廉売関税)) — 확정 관세 결정: 「大韓民国産水酸化カリウムに対する不当廉売関税」 "
                      "(일본 재무성·경제산업성 공표 — 세율·대상 업체는 원문 확인)", "detectedAt": "2026-11-27T16:40:00+09:00"}
        uk = {"id": "uk:pvc", "tier": "B", "companies": ["LG화학"], "kind": "영국 정부 무역구제 고시(조사 개시)",
              "text": "영국 정부 무역구제 고시 — 조사 개시: 「Suspension PVC from Korea and Mexico: anti-dumping investigation」",
              "detectedAt": "2026-11-20T09:00:00+09:00"}
        art = {"title": "[단독] LG화학, 英 PVC 반덤핑 조사에 뿔났다… \u201c멕시코 단일기업 기준 부당\u201d", "companies": ["LG화학"],
               "published": "2026-12-04T16:24:00+09:00"}
        only_jp = r.memory({"jp-trade-remedy": {"events": [jp]}}, {})
        self.assertEqual(r.match(art, only_jp)[0], "같은 회사 항목만")
        both = r.memory({"jp-trade-remedy": {"events": [jp]}, "uk-trade-notices": {"events": [uk]}}, {})
        v, best, _ = r.match(art, both)
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "uk:pvc"))
        # 일본 기사는 일본 공고와 그대로 잇는다
        jart = dict(art, title="[단독] LG화학, 日 반덤핑 확정 관세에 수출선 바꾼다")
        self.assertEqual(r.match(jart, only_jp)[1]["id"], "jptr:ka20261127-2")
        # 제목에 우회국만 있어도 미국 관보 글에 그 나라가 있으면 잇는다(원산지·우회국)
        fr = [r.mem("trade-remedy", "fr:2026-23001", ["현대제철"], "Corrosion-Resistant Steel Products From the Socialist Republic of Vietnam: "
                    "Affirmative Final Determination of Circumvention duty", "2026-11-25T05:00:00+09:00")]
        v3, b3, _ = r.match({"title": "[단독] 현대제철, 베트남 우회수출 반덤핑 판정에 수출 물량 조정", "companies": ["현대제철"],
                             "published": "2026-12-01T09:00:00+09:00"}, fr)
        self.assertEqual(r.trade_item_countries(fr[0]), {"미국", "베트남"})
        self.assertEqual((v3, b3["id"], b3["why"]), ("먼저 잡은 후보", "fr:2026-23001", ["관세·무역구제", "우회수출"]))
        # 같은 관보 글도 제목 나라가 다르면(영국 조사 기사) 잇지 않는다
        self.assertEqual(r.match({"title": "[단독] 현대제철, 英 우회수출 반덤핑 조사 대응", "companies": ["현대제철"],
                                  "published": "2026-12-01T09:00:00+09:00"}, fr)[0], "같은 회사 항목만")
        self.assertEqual(r.trade_countries("[단독] 포스코, 中 상무부 반덤핑"), {"중국"})
        self.assertEqual(r.trade_countries("[단독] LG화학, 반덤핑 조사 검토 中"), set())

    def test_uk_tra_public_file_submission_counts_for_the_pvc_exclusive_12_07(self):
        # 실제: 11-27 레이더가 A로 잡은 영국 TRA 공개기록 LG화학 제출 문서(무역구제 감시 이벤트) — 관보 줄만 기억에 넣어 놓쳤다
        tra = {"id": "trafile:AD0092:s-0000012782-g3p6", "pageId": "trafile", "country": "영국", "caseId": "AD0092",
               "label": "영국 TRA 공개기록 · AD0092 Suspension Polyvinyl Chloride", "companies": ["LG화학"], "tier": "A",
               "text": "LG Chem, Ltd. 제출 「General」(게시 2026-11-27) · 파일 1개: 20261123-LG-Chem-Comments-on-representative-country.pdf · 본문 대목 "
                       "「Thus, LG Chem respectfully requests further information to enable it to comment meaningfully on the proposed use of Mexico …」",
               "url": "https://public-file.trade-remedies.service.gov.uk/case/ad0092/submission/s-0000012782-g3p6", "detectedAt": "2026-11-27T20:21:00+09:00"}
        art = {"title": "[단독] LG화학, 英 PVC 반덤핑 조사에 뿔났다… \u201c멕시코 단일기업 기준 부당\u201d", "companies": ["LG화학"],
               "published": "2026-12-04T16:24:00+09:00"}
        items = r.memory({"trade-remedy": {"events": [tra], "federalRegister": []}}, {})
        self.assertEqual(len(items), 1)
        v, best, _ = r.match(art, items)
        self.assertEqual((v, best["id"], best["why"]), ("먼저 잡은 후보", tra["id"], ["관세·무역구제", "PVC"]))
        # 회사 이름이 없는 이벤트는 기억에 넣지 않는다
        self.assertEqual(r.memory({"trade-remedy": {"events": [dict(tra, companies=[])]}}, {}), [])

    def test_trade_events_keep_their_own_country_and_steel_product_12_07(self):
        # 12-07 운영 '먼저 잡은 후보' 오탐 2건: ① 영국 TRA 열연 후판 문서 ↔ 「美 열연강판 덤핑마진율」(무역구제 묶음 기본값 '미국'이 붙었다)
        # ② 무역협회 DB '미국 상계관세 냉간압연강판 재심 예비판정' ↔ 「美 열연강판 반덤핑·상계관세 재심」(다른 품목)
        tra = {"id": "trafile:AD0071:1272", "pageId": "trafile", "country": "영국", "caseId": "AD0071", "companies": ["포스코", "현대제철"],
               "label": "영국 TRA 공개기록 · AD0071 Hot-rolled steel plate", "tier": "A",
               "text": "Trade Remedies Authority 제출 「Final recommendation」(게시 2026-11-18) · 관세 무역구제", "detectedAt": "2026-11-19T07:40:00+09:00"}
        kita = {"id": "kita:ROIL2017110008:재심 · 예비판정|2026-11-23", "pageId": "kita", "country": "미국", "companies": ["포스코", "현대제철"],
                "label": "무역협회 수입규제DB · 미국 상계관세 · 냉간압연강판 (Certain Cold-Rolled Steel Flat Products)", "tier": "B",
                "text": "재심 · 예비판정 2026-11-23 · 관세 무역구제 재심", "detectedAt": "2026-11-24T23:00:00+09:00"}
        fr = {"id": "fr:2026-24664", "date": "2026-12-04", "firstSeen": "2026-12-03T23:00:00+09:00",
              "title": "Certain Hot-Rolled Steel Flat Products From the Republic of Korea: Preliminary Results and Rescission, in Part, of Antidumping Duty Administrative Review",
              "named": [{"company": "현대제철"}, {"company": "포스코"}], "url": "https://www.federalregister.gov/d/2026-24664"}
        items = r.memory({"trade-remedy": {"events": [tra, kita], "federalRegister": [fr]}}, {})
        self.assertEqual(r.trade_item_countries(next(m for m in items if m["id"] == tra["id"])), {"영국"})
        hot = {"title": "[단독] 현대제철·포스코, 美 열연강판 덤핑마진율 상승…현대제철 두 배 육박", "companies": ["현대제철", "포스코"],
               "published": "2026-12-03T23:27:00+09:00"}
        only_tra = [m for m in items if m["id"] == tra["id"]]
        self.assertEqual(r.match(hot, only_tra)[0], "같은 회사 항목만")                  # 영국 문서 ↔ 美 기사
        v, best, _ = r.match(hot, items)
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "fr:2026-24664"))           # 미국 관보 열연 예비 판정은 그대로 잇는다
        review = {"title": "[단독]포스코·현대제철, 美 열연강판 반덤핑·상계관세 재심…효성·CJ제일제당도 명단에", "companies": ["포스코", "현대제철"],
                  "published": "2026-12-02T23:50:00+09:00"}
        only_kita = [m for m in items if m["id"] == kita["id"]]
        self.assertEqual(r.match(review, only_kita)[0], "같은 회사 항목만")               # 냉연 재심 항목 ↔ 열연 재심 기사
        cold = dict(review, title="[단독]포스코·현대제철, 美 냉연강판 상계관세 재심 예비판정…세율 하향")
        self.assertEqual(r.match(cold, only_kita)[0], "먼저 잡은 후보")                   # 같은 품목이면 그대로
        self.assertEqual(r.steel_products("미국 상계관세 냉간압연강판"), {"냉연"})
        self.assertEqual(r.steel_products("Certain Cold-Rolled Steel", korean=False), {"냉연"})
        # 국내 무역위 이벤트처럼 아는 나라 이름이 아니면 '미국' 기본값을 붙이지 않는다
        ktc = r.memory({"trade-remedy": {"events": [dict(kita, id="ktc:1", country="KR", label="무역위 새 조사", text="중국산 열연 반덤핑")]}}, {})
        self.assertEqual(r.trade_item_countries(ktc[0]), {"중국"} if "중국" in ktc[0]["text"] else set())

    def test_number_words_and_verb_pieces_are_not_event_words_12_06(self):
        # 12-06 운영 '먼저 잡은 후보' 7건 중 2건이 엉뚱한 연결
        note = r.mem("kr-report-notes", "rptnote:00164788:202611014:dated", ["현대모비스"],
                     "작성기준일 이후 주요사항 현대모비스 2026년 3분기 보고서 — 처분예정주식수: 보통주 96,136주 ▸ 처분 대상 주식가격: 1주당 353,000원",
                     "2026-11-17T04:06:00+09:00")
        art = {"title": "[단독] 현대모비스, 6년 베팅한 英 '엔비직스' 법정관리…'장부가 969억→0원 위기'", "companies": ["현대모비스"],
               "published": "2026-12-04T16:14:00+09:00"}
        self.assertEqual(r.match(art, [note])[0], "같은 회사 항목만")
        self.assertFalse(r.has_word("6년", "2026년 3분기"))
        self.assertTrue(r.has_word("65세", "65세 정년연장 입법 촉구"))
        self.assertTrue(r.has_word("0원", "처분 대상 0원"))
        union = r.mem("union-notices", "un:ce_B12:220921", ["현대차"], "노조 성명·보도자료 금속노조 「[성명] 현대글로비스 하청 노동자 집단해고, 원청이 "
                      "책임져라」 · 앞부분 「KCC글라스는 하청 대표 뒤에 숨지 말고 교섭에 나서라. 본사 로비 농성」", "2026-11-18T12:30:00+09:00")
        lobby = {"title": "[단독] 현대차, 美 워싱턴 로비 등록 주체 추가…커넥티드카 보안법·USMCA 대응 나서", "companies": ["현대차"],
                 "published": "2026-12-03T14:24:00+09:00"}
        self.assertEqual(r.match(lobby, [union])[0], "같은 회사 항목만")
        # 같은 낱말(65세·정년)이 겹친 노조 기자회견 ↔ 정년 기사는 그대로 잇는다
        pc = r.mem("union-notices", "un:ce_B12:220909", ["현대차"], "노조 성명·보도자료 금속노조 「[취재요청] 현대차그룹사 3대 핵심 요구안 공표 및 "
                   "65세 정년연장 입법 촉구 기자회견」", "2026-11-16T12:30:00+09:00")
        self.assertEqual(r.match({"title": "[단독]현대차 ‘65세 정년’ 청구서 … 퇴직 앞둔 4073명에 8810년치 급여 1.15조", "companies": ["현대차"],
                                  "published": "2026-12-03T10:33:00+09:00"}, [pc])[0], "먼저 잡은 후보")

    def test_report_note_needs_a_specific_word_12_12(self):
        # 12-12 운영: 여러 건이 든 정기보고서 숨은 대목이 흔한 낱말만으로 '먼저 잡은 후보'가 됐다
        held = r.mem("kr-report-notes", "rptnote:00631518:202611014:held", ["SK이노베이션"],
                     "매각예정·중단영업 SK이노베이션 2026년 3분기(9-30 기준) 보고서에 새로 적힌 매각예정·중단영업 8줄 — 연결실체는 2026년 8월 19일자로 "
                     "공동기업투자주식 Shandong SK Hightech Oil Co., Ltd.의 지분매각계약을 체결함에 따라 관련 자산을 매각예정자산으로 분류하였습니다. "
                     "합작운영 종료계약을 체결하였습니다. 거래", "2026-11-16T18:11:00+09:00")
        vitol = {"title": "[단독] 글로벌 트레이딩社 비톨, SK인천석화 지분 절반 인수…SK이노와 공동 경영 [시그널]", "companies": ["SK이노베이션"],
                 "published": "2026-12-09T14:15:00+09:00"}
        self.assertEqual(r.match(vitol, [held])[0], "같은 회사 항목만")
        suit = r.mem("kr-report-notes", "rptnote:00356361:202611014:suit", ["LG화학"],
                     "소송 LG화학 2026년 3분기(9-30 기준) 보고서에 새로 적힌 소송 3줄 — ② 상기 소송 이외 계류중인 소송사건은 회사와 일부 종속기업이 "
                     "제소한 건이 14건, 피소 사건이 23건(관련금액 USD 234백만)입니다", "2026-11-16T18:11:00+09:00")
        pl = {"title": "[단독] LG화학·LG에너지솔루션, 美 제조물책임 소송 피소", "companies": ["LG화학", "LG에너지솔루션"],
              "published": "2026-12-09T19:30:00+09:00"}
        self.assertEqual(r.match(pl, [suit])[0], "같은 회사 항목만")
        # 사업 이름처럼 세 글자 넘는 낱말이 겹치면 그대로 잇는다(한화솔루션 시마론 공장 매각)
        tank = r.mem("kr-report-notes", "rptnote:00162461:202611014:held", ["한화솔루션"],
                     "매각예정·중단영업 한화솔루션 2026년 3분기 보고서 — 고압탱크 사업부 라인 가동 중단 및 사업장 매각 결정, 미국 시마론 오펠라이카 공장의 운영 중단",
                     "2026-11-15T18:08:00+09:00")
        self.assertEqual(r.match({"title": "[단독] 美시마론 팔고 공장도 매물로… 한화솔루션, 수소탱크 사업 손뗀다", "companies": ["한화솔루션"],
                                  "published": "2026-12-02T06:00:00+09:00"}, [tank])[0], "먼저 잡은 후보")

    def test_us_state_item_matches_country_only_title_with_two_event_words_12_06(self):
        # 12-03 thetracker 「[단독]현대제철·포스코 美 제철소, 부두 건설 탄력...항만청 5300억 채권 발행 승인」 ↔ 11-24 항만청 공청회 공고(제목에 '루이지애나' 없음)
        port = r.mem("us-state-env", "posl:2026_11_24_PortSL_Notice_Public_Hearing_Hyundai_Bonds", ["현대제철"],
                     "항만청 이사회 안건·공고 포트 오브 사우스 루이지애나(항만청) 공청회 공고(2026-11-24) · 금액 not exceeding Four Hundred Million Dollars "
                     "($400,000,000 · 대목 「…Hyundai-POSCO Louisiana Steel, LLC…」 · 항만청 이사회 공개 안건·공고(심의 대상 — 채권 승인·발행 확정 아님, "
                     "금액은 상한, 발행 주체는 항만청)", "2026-11-25T07:00:00+09:00")
        art = {"title": "[단독]현대제철·포스코 美 제철소, 부두 건설 탄력...항만청 5300억 채권 발행 승인", "companies": ["현대제철"],
               "published": "2026-12-03T06:33:00+09:00"}
        v, best, _ = r.match(art, [port])
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "posl:2026_11_24_PortSL_Notice_Public_Hearing_Hyundai_Bonds"))
        # 다른 주 이름이 제목에 있으면 잇지 않는다
        self.assertEqual(r.match({**art, "title": "[단독]현대제철, 美 조지아 공장 채권 발행 승인"}, [port])[0], "같은 회사 항목만")
        # 사건 낱말이 하나뿐이면 잇지 않는다
        self.assertEqual(r.match({**art, "title": "[단독]현대제철 美 제철소 채권 여파"}, [port])[0], "같은 회사 항목만")

    def test_merger_completion_article_matches_completion_report_11_11(self):
        clues = {"items": [{"id": "c-kumho", "companies": ["금호석유화학"], "title": "금호석유화학 · 합병등종료보고서(합병)", "published": "2026-11-10"}]}
        items = r.memory({}, clues)
        v, best, _ = r.match({"title": "금호석유화학, 특수가스 자회사 흡수합병 마무리", "companies": ["금호석유화학"], "published": "2026-11-11T10:00:00+09:00"}, items)
        self.assertEqual((v, best["id"]), ("먼저 잡은 후보", "c-kumho"))
        self.assertIn("합병 종료", best["why"])
        # 합병을 '추진'한다는 기사는 종료 보고서와 같은 사건이 아니다(개념 '합병' 하나만 겹침)
        v2, _, _ = r.match({"title": "금호석유화학, 특수가스 자회사 흡수합병 추진", "companies": ["금호석유화학"], "published": "2026-11-11T10:00:00+09:00"}, items)
        self.assertEqual(v2, "같은 회사 항목만")


    def test_ktc_product_item_matches_article_lead_11_11(self):
        docs = {"trade-remedy": {"events": [
            {"id": "ktc:case:00000873", "pageId": "ktc", "ktcKind": "case", "product": "아크릴산 2-에틸헥실", "label": "무역위 새 조사 · 구제23-2026-10호",
             "text": "중국, 미국, 말레이시아산 아크릴산 2-에틸헥실 — 품목 아크릴산 2-에틸헥실, 개시 2026-11-05", "detectedAt": "2026-11-05T16:49:00+09:00",
             "url": "https://www.ktc.go.kr/viewInvest.do?menuId=11&masterId=00000873&invstg_type_code=10100001"},
            {"id": "ktc:meeting:1", "pageId": "ktc", "ktcKind": "meeting", "text": "제479차", "detectedAt": "2026-11-05T16:49:00+09:00"}]}}
        items = r.memory(docs, {})
        self.assertEqual([m["id"] for m in items if m["source"] == "ktc"], ["ktc:case:00000873"])   # 회의 안내는 품목 항목 아님
        art = {"title": "[단독] LG화학, 수입산 점착제 원료 반덤핑 조사 신청", "companies": ["LG화학"], "published": "2026-11-06T14:42:00+09:00",
               "lead": "무역위원회가 착수한 중국·미국·말레이시아산 '아크릴산 2-에틸헥실'(2-EHA) 반덤핑 조사의 신청인이 LG화학으로 확인됐다."}
        v, best, _ = r.match(art, items)
        self.assertEqual((v, best["id"], best["label"]), ("먼저 잡은 후보", "ktc:case:00000873", "국내 무역위원회"))
        self.assertIn("품목 아크릴산 2-에틸헥실", best["why"])
        self.assertAlmostEqual(best["leadHours"], 21.9, places=1)
        self.assertEqual(r.match({**art, "lead": ""}, items)[0], "없음")                         # 제목에 품목 없고 첫 문단도 없으면 못 묶음
        self.assertEqual(r.match({**art, "title": "LG화학, 점착제 원료 증설", "lead": art["lead"]}, items)[0], "없음")   # 무역구제 기사 아님
        self.assertEqual(r.match({**art, "published": "2026-11-05T09:00:00+09:00"}, items)[0], "없음")                  # 항목보다 먼저 난 기사


class Tally(unittest.TestCase):
    def test_type_and_outlet_tallies(self):
        trace = {"items": [
            {"articleId": "s1", "title": "[단독] 포스코, 미국 상계관세 소송서 패소 - 뉴스저널리즘", "published": "2026-10-28T10:50:00+09:00", "sourceName": "뉴스저널리즘", "companies": ["포스코"]},
            {"articleId": "s2", "title": "[단독] LG그룹, 현대차 로봇사업 수장 영입", "published": "2026-10-23T09:00:00+09:00", "sourceName": "Y", "companies": ["현대차"]},
            {"articleId": "s3", "title": "[단독] 현대차, 앨라배마 공장 증설", "published": "2026-10-23T09:00:00+09:00", "sourceName": "Y", "companies": ["현대차"]}]}
        doc = r.run(trace, {}, {}, now=NOW)
        self.assertEqual({x["articleId"]: x["type"] for x in doc["articles"]}, {"s1": "논란·법적", "s2": "인사·조직", "s3": "투자·공장"})
        self.assertEqual(doc["byOutlet"]["Y"]["total"], 2)
        self.assertEqual(doc["byType"]["인사·조직"]["없음"], 1)

if __name__ == "__main__":
    unittest.main()


class GroupsAndSuppliers(unittest.TestCase):
    def test_audi_recall_with_sk_battery_counts_for_a_vw_sk_on_article(self):
        # 10-26 '[단독] 아우디, 미국서 Q4 e-트론 9048대 리콜…SK온 배터리 화재 우려'(회사 분류: SK온·폭스바겐)와 NHTSA 26V698000(접수 10-21).
        # 가정: 레이더가 기사 전에 이 리콜을 봤다면(firstSeen은 가상 — 실제 감시는 10-28에 생겨 운영 판정 '없음'이 맞다) 회사가 이어져야 한다.
        trace = {"items": [{"articleId": "audi", "title": "[단독] 아우디, 미국서 Q4 e-트론 9048대 리콜…SK온 배터리 화재 우려 - 한국신용신문",
                            "published": "2026-10-26T10:17:00+09:00", "sourceName": "한국신용신문", "companies": ["SK온", "폭스바겐"]}]}
        docs = {"us-recalls": {"recalls": [{"id": "26V698000", "why": [{"name": "AUDI", "beat": "아우디"}], "models": "Q4 E-TRON",
                                            "component": "ELECTRICAL SYSTEM:PROPULSION SYSTEM:TRACTION BATTERY",
                                            "defect": "The high voltage battery may fail and cause a fire.", "supplierBox": "SK Battery Manufacturing Kft. (Hungary)",
                                            "firstSeen": "2026-10-21T17:10:00+09:00", "url": "https://www.nhtsa.gov/recalls?nhtsaId=26V698"}]}}
        doc = r.run(trace, docs, {}, now=NOW)
        row = doc["articles"][0]
        self.assertEqual(row["verdict"], "먼저 잡은 후보")
        self.assertEqual(row["best"]["id"], "26V698000")
        self.assertGreater(row["best"]["leadHours"], 100)
        self.assertEqual(r.suppliers_in("SK On Co., Ltd.", "LG Energy Solution Michigan"), ["SK온", "LG에너지솔루션"])
        self.assertEqual(r.canon("아우디코리아"), "폭스바겐")
