"""Offline reverse-trace review must not fabricate Y/P/N or source reach."""
import copy
import sys
import tempfile
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.exclusive_reverse_trace import build,fold_same_story,kind_for

KST=timezone(timedelta(hours=9))
NOW=datetime(2026,10,18,22,0,tzinfo=KST)


def article(key,title,company="현대차",date="2026-10-17T08:00:00+09:00"):
    return {"id":key*24,"title":title,"published":date,
            "sourceName":"경제뉴스","url":"https://news.example/articles/"+key,
            "companies":[company],"global":False,
            "fulltextReviewed":False,"coverageIndexOnly":True}


def index(*rows):
    return {"status":"observed_domestic_press_index_not_complete_coverage",
            "generatedAt":"2026-10-18T21:10:00+09:00",
            "itemCount":len(rows),"items":list(rows)}


def review(item,verdict="Y"):
    form={"articleId":item["id"],"reviewer":"현장 검증기자",
          "reviewedByHuman":True,"articleFulltextReviewed":True,
          "reviewedAt":"2026-10-18T21:30:00+09:00",
          "publisherOriginalUrl":"https://business.example.com/news/123",
          "publisherFirstPublishedAt":"2026-10-17T07:00:00+09:00",
          "publisherPublicationTimeVerifiedByHuman":True,
          "evidenceReason":"공개 원자료의 대상 범위와 숫자를 기사 전문과 직접 대조했다.",
          "verdict":verdict}
    if verdict in ("Y","P"):
        form.update(primarySourceType="vehicle_recall",
                    primarySourceUrl="https://www.nhtsa.gov/recalls",
                    primaryPublishedAt="2026-10-15T08:00:00+09:00",
                    primaryPublicationTimeVerifiedByHuman=True,
                    primaryTextComparedAgainstArticle=True,
                    publicTraceOverlap="exact" if verdict=="Y" else "partial")
    if verdict=="N":
        form.update(multiplePublicSourcesChecked=True,
                    reporterEvidenceReviewed=True,
                    publicTraceOverlap="none")
    return form


class ExclusiveReverseTrace(unittest.TestCase):
    def test_reviewed_and_official_source_cases_survive_newest_400_limit(self):
        rows=[]
        for i in range(405):
            row=article(chr(97+i%26),"[단독] 현대차 전기차 공장 %d"%i,
                        date="2026-10-18T%02d:00:00+09:00"%(i%24))
            row["id"]=("%024x"%(i+1))
            rows.append(row)
        past=rows[0]
        manual=rows[1]
        trace=build(index(*rows),[review(manual,"N")],now=NOW,
                    max_candidates=400,evidence_priority_ids=[past["id"]])
        ids={x["articleId"] for x in trace["items"]}
        self.assertEqual(trace["totalObservedExclusiveHeadlines"],400)
        self.assertEqual(trace["availableObservedExclusiveHeadlinesBeforeCap"],405)
        self.assertTrue(trace["sampleIncompleteBecauseOfCap"])
        self.assertIn(past["id"],ids)
        self.assertIn(manual["id"],ids)
        self.assertEqual(trace["evidencePriorityObservedItemsRetained"],2)
        self.assertEqual(trace["humanReviewedYPN"],1)
        self.assertEqual(trace["N"],1)
        self.assertEqual(trace["confirmedScoops"],0)

    def test_unobserved_curated_id_not_injected_as_fake_article(self):
        rows=[article("a","[단독] 현대차 전기차 리콜")]
        result=build(index(*rows),now=NOW,evidence_priority_ids=["f"*24])
        self.assertEqual(result["totalObservedExclusiveHeadlines"],1)
        self.assertEqual(result["evidencePriorityObservedItemsRetained"],0)
        self.assertEqual(result["evidencePriorityIdsNotObserved"],1)
        self.assertFalse(result["reliablePopulationReachEstimated"])

    def test_invalid_pin_or_too_many_pins_fails_closed(self):
        rows=[article("a","[단독] 현대차 전기차 리콜")]
        for pins in (["not-an-article-id"],[34],list(range(700))):
            with self.assertRaises(ValueError):
                build(index(*rows),now=NOW,evidence_priority_ids=pins)

    def test_actual_historical_sources_keep_samsung_original_ids_in_latest_sample(self):
        import json
        root=Path(__file__).resolve().parents[1]
        press=json.loads((root/"digests/press_coverage_index_latest.json").read_text(encoding="utf-8"))
        history=json.loads((root/"digests/historical_exclusive_press_index_latest.json").read_text(encoding="utf-8"))
        leads=json.loads((root/"data/reverse_trace_primary_original_leads.json").read_text(encoding="utf-8"))
        ids=[row["articleId"] for row in leads["items"]]
        observed={r["id"] for r in history["items"] if r.get("id")}
        if not set(ids).issubset(observed):
            self.skipTest("source index has not yet observed all pinned articles; do not invent them")
        result=build(press,history=history,now=NOW,evidence_priority_ids=ids)
        selected={row["articleId"] for row in result["items"]}
        self.assertTrue(set(ids).issubset(selected))
        self.assertEqual(result["humanReviewedYPN"],0)
        self.assertEqual(result["confirmedScoops"],0)

    def test_actual_2026_industry_exclusive_titles_have_subject_categories(self):
        actual={
            "[단독] 현대차 새만금 9조 투자 첫삽 코앞…정부 지원 51개 중 4개 완료":
                "공장·생산·투자",
            "[단독]현대차 ‘R&D거점’ 찾는 與野…자율주행 입법 시동 거나":
                "정책·규제·입법",
            "[단독] 현대차 스타리아 EV 모터룸 빗물 유입에 ‘분통’":
                "리콜·안전",
            "[단독] 현대제철 철강 관세 적용 확대":
                "통상·관세",
            "[단독] 현대모비스 사업부 물적분할 추진":
                "자본·지배구조",
            "[단독] 대한전선 신규 수주 계약":
                "수주·입찰",
        }
        for title,category in actual.items():
            self.assertEqual(kind_for(title),category,title)
        rows=[article(key,title,company="현대차")
              for key,title in zip(("a","b","c"),list(actual)[:3])]
        res=build(index(*rows),now=NOW)
        self.assertEqual(res["humanReviewedYPN"],0)
        self.assertEqual(res["unreviewedU"],3)
        self.assertEqual(len(res["byType"]),3)
        self.assertTrue(all(v["measuredSourceReach"] is None
                            for v in res["byType"].values()))
        self.assertEqual(res["confirmedScoops"],0)

    def test_all_unknown_first_baseline_is_not_measured(self):
        rows=[article("a","[단독] 현대차 전기차 리콜 9만대"),
              article("b","[단독] 기아 신차 인증",company="기아"),
              article("c","[단독] KIA 타이거즈 투수 명단"),
              article("d","자동차 공장 발표")]
        result=build(index(*rows),now=NOW)
        self.assertEqual(result["totalObservedExclusiveHeadlines"],2)
        self.assertEqual(result["humanReviewedYPN"],0)
        self.assertEqual(result["unreviewedU"],2)
        self.assertFalse(result["couldMeasureReach"])
        self.assertFalse(result["reliablePopulationReachEstimated"])
        self.assertTrue(all(x["publicTraceClass"]=="U" for x in result["items"]))
        self.assertEqual(result["confirmedScoops"],0)
        self.assertEqual(result["approvedArticles"],0)

    def test_only_manually_verified_Y_P_N_count_as_reviewed(self):
        a=article("a","[단독] 현대차 리콜"),
        b=article("b","[단독] 기아 공장 증설",company="기아")
        c=article("c","[단독] 포스코 공급 계약",company="포스코")
        d=article("d","[단독] 현대모비스 신형 부품",company="현대모비스")
        a=a[0]
        result=build(index(a,b,c,d),[
            review(a,"Y"),review(b,"P"),review(c,"N")],now=NOW)
        self.assertEqual([result[x] for x in ("Y","P","N","unreviewedU")],
                         [1,1,1,1])
        self.assertEqual(result["humanReviewedYPN"],3)
        self.assertFalse(result["couldMeasureReach"])
        self.assertFalse(result["reliablePopulationReachEstimated"])
        self.assertEqual(result["byType"]["리콜·안전"]["Y"],1)
        self.assertIsNone(result["byType"]["리콜·안전"]["measuredSourceReach"])
        self.assertEqual(result["verifiedPublicSourceCategories"]["vehicle_recall"],2)


    def test_google_rss_time_does_not_prove_official_release_before_press(self):
        # Official source falls before indexed RSS but AFTER the publisher's
        # verified first release. Historically this could be mislabeled Y.
        row=article("a","[단독] 현대차 전기차 리콜",
                    date="2026-10-17T15:00:00+09:00")
        form=review(row,"Y")
        form["publisherFirstPublishedAt"]="2026-10-17T06:00:00+09:00"
        form["primaryPublishedAt"]="2026-10-17T10:00:00+09:00"
        out=build(index(row),[form],now=NOW)
        self.assertEqual(out["Y"],0)
        self.assertEqual(out["unreviewedU"],1)
        self.assertIsNone(out["items"][0]["primaryEvidence"])

    def test_verified_publisher_clock_is_required_even_for_N(self):
        row=article("a","[단독] 현대차 차량 결함")
        for missing in ("publisherFirstPublishedAt",
                        "publisherOriginalUrl",
                        "publisherPublicationTimeVerifiedByHuman"):
            form=review(row,"N")
            form.pop(missing)
            out=build(index(row),[form],now=NOW)
            self.assertEqual(out["N"],0,missing)
            self.assertEqual(out["unreviewedU"],1,missing)

    def test_google_news_redirect_is_not_publisher_original(self):
        row=article("a","[단독] 기아 신차 발매",company="기아")
        form=review(row,"P")
        form["publisherOriginalUrl"]="https://news.google.com/rss/articles/abc"
        out=build(index(row),[form],now=NOW)
        self.assertEqual(out["P"],0)

    def test_unverified_or_late_primary_clock_cannot_create_Y(self):
        row=article("a","[단독] 현대차 리콜")
        for key,value in (
            ("primaryPublicationTimeVerifiedByHuman",False),
            ("primaryPublishedAt","2026-10-17T07:00:00+09:00"),
            ("primaryPublishedAt","2026-10-18T22:00:00+09:00"),
        ):
            form=review(row,"Y")
            form[key]=value
            self.assertEqual(build(index(row),[form],now=NOW)["Y"],0,key)

    def test_verified_chronology_retains_reporter_evidence_not_feed_time(self):
        row=article("a","[단독] 현대차 리콜",
                    date="2026-10-17T21:00:00+09:00")
        form=review(row,"Y")
        out=build(index(row),[form],now=NOW)
        proof=out["items"][0]["primaryEvidence"]
        self.assertEqual(out["Y"],1)
        self.assertFalse(proof["rssTimestampUsedForChronology"])
        self.assertEqual(proof["publisherFirstPublishedAt"],
                         "2026-10-17T07:00:00+09:00")
        self.assertTrue(proof["publisherPublicationTimeVerifiedByHuman"])


    def test_real_unclassified_headlines_gain_subject_type_not_YPN(self):
        # These are headline SUBJECTS, not verified article fulltexts or
        # confirmed first-party sources. Exact observed phrasing matters.
        examples={
            "[단독] 포스코, 운송 담합 업체들에 28억 배상 승소":"회생·소송",
            "[단독] 한화솔루션 케미칼 사업총괄 신설, 대표 선임":"노사·인사",
            "[단독] 삼성SDI 원통형 LFP 내년 6월 양산":"공장·생산·투자",
            "[단독] 고려아연 공모채 시장 복귀, 3000억 자금 조달":"자본·지배구조",
            "[단독] 현대차·티머니모빌 로보택시 운영권 확보":"수주·입찰",
            "[단독] 제네시스 플레오스 요금제 공개":"판매·가격·서비스",
            "[단독] 현대차 수소충전소 1년째 사용승인 지연":"신차·인증·허가",
            "[단독] CJ-현대차 폐차 플라스틱 재활용 공동 연구":"기술·연구·사업화",
        }
        for title,kind in examples.items():
            self.assertEqual(kind_for(title),kind,title)
        # A vague forecast must not turn into a verified filing/source.
        x=article("a","[단독] 현대차 기술 협력 확대 전망")
        found=build(index(x),now=NOW)
        self.assertEqual(found["humanReviewedYPN"],0)
        self.assertEqual(found["confirmedScoops"],0)
        self.assertEqual(found["items"][0]["publicTraceClass"],"U")

    def test_actual_operating_corpus_subject_coverage_without_YPN(self):
        import json
        root=Path(__file__).resolve().parents[1]
        snap=json.loads((root/"digests/reverse_trace_latest.json")
                        .read_text(encoding="utf-8"))
        rows=snap["items"]
        if len(rows)<50:
            self.skipTest("operating corpus not sufficiently populated")
        # Before PR #215, many observed stories had unknown subject kinds;
        # after the production digest was rebuilt, those rows are no longer
        # in the unknown subset. Do not assert 40 ALREADY-classified articles
        # must suddenly be reclassified each time CI is run.
        classified=sum(kind_for(x["title"])!="기타·원문 분류 필요"
                       for x in rows)
        self.assertGreaterEqual(classified,40)
        # A classified SUBJECT remains independent of evidentiary Y/P/N.
        self.assertEqual(snap["humanReviewedYPN"],snap["Y"]+snap["P"]+snap["N"])
        self.assertEqual(snap["confirmedScoops"],0)

    def test_false_claim_exact_must_be_unknown_not_Y(self):
        a=article("a","[단독] 현대차 리콜")
        form=review(a)
        form["primaryPublishedAt"]="2026-10-18T20:00:00+09:00"
        out=build(index(a),[form],now=NOW)
        self.assertEqual(out["items"][0]["publicTraceClass"],"U")
        self.assertIsNone(out["items"][0]["primaryEvidence"])

    def test_no_source_research_for_N_cannot_create_synthetic_N(self):
        a=article("a","[단독] 현대차 리콜")
        form=review(a,"N")
        form["multiplePublicSourcesChecked"]=False
        out=build(index(a),[form],now=NOW)
        self.assertEqual(out["N"],0)
        self.assertEqual(out["unreviewedU"],1)

    def test_missing_article_fulltext_or_person_only_stays_unknown(self):
        a=article("a","[단독] 현대차 리콜")
        form=review(a,"Y")
        form["articleFulltextReviewed"]=False
        out=build(index(a),[form],now=NOW)
        self.assertEqual(out["Y"],0)
        self.assertEqual(out["items"][0]["humanReviewStatus"],
                         "not_reviewed_or_invalid_evidence")

    def test_wrong_or_ambiguous_source_must_be_unknown(self):
        a=article("a","[단독] 현대차 리콜")
        for wrong in [
            {"primarySourceUrl":"https://www.nhtsa.gov.evil.example/recalls",
             "primarySourceType":"not-a-recognized-source"},
            {"primaryPublishedAt":"2026-10-17T08:00:00+09:00"},
            {"publicTraceOverlap":"partial"},
            {"primaryTextComparedAgainstArticle":False},
            {"reviewedAt":"unknown"}]:
            candidate=review(a,"Y")
            candidate.update(wrong)
            result=build(index(a),[candidate],now=NOW)
            self.assertEqual(result["items"][0]["publicTraceClass"],"U")

    def test_duplicate_human_review_rejected_and_no_unsafe_guess(self):
        a=article("a","[단독] 현대차 리콜")
        with self.assertRaises(ValueError):
            build(index(a),[review(a),review(a)],now=NOW)

    def test_historical_september_exclusive_adds_to_current_three_without_autovalidation(self):
        from scripts.historical_exclusive_press_collector import (
            STATUS as HISTORY_STATUS)
        september=article(
            "f","[단독] 포스코 제철소 신규 투자 2026년 9월",company="포스코",
            date="2026-09-15T08:00:00+09:00")
        september.update(rssIndexedHeadlineOnly=True,
            publisherOriginalUrlVerified=False,
            publisherPublicationTimeVerified=False)
        history={
            "status":HISTORY_STATUS,"generatedAt":"2026-10-18T21:40:00+09:00",
            "itemCount":1,"items":[september],"windowHealth":{},
            "allDomesticIndustryExclusivesCovered":False,"confirmedScoops":0,
            "failedWindowsThisRun":0}
        current=article("a","[단독] 현대차 전기차 9만대 리콜")
        out=build(index(current),now=NOW,history=history)
        self.assertEqual(out["totalObservedExclusiveHeadlines"],2)
        self.assertEqual(out["historicalSearchObservedRows"],1)
        self.assertEqual(out["historicalSearchIndexAt"],history["generatedAt"])
        self.assertEqual(out["unreviewedU"],2)
        self.assertFalse(out["historicalSearchAllSourcesChecked"])
        self.assertFalse(out["reliablePopulationReachEstimated"])
        old=next(x for x in out["items"] if x["articleId"]==september["id"])
        self.assertTrue(old["historicalSearchHeadlineOnly"])
        self.assertFalse(old["publisherOriginalUrlVerifiedByCollector"])
        self.assertFalse(old["confirmedExclusive"])

    def test_duplicate_article_in_history_and_current_is_one_review_candidate(self):
        row=article("a","[단독] 현대차 차량 리콜")
        row.update(rssIndexedHeadlineOnly=True,
            publisherOriginalUrlVerified=False)
        history={
            "status":"historical_industry_exclusive_rss_partial_index",
            "generatedAt":"2026-10-18T21:00:00+09:00",
            "itemCount":1,"items":[row],"windowHealth":{},
            "allDomesticIndustryExclusivesCovered":False,"confirmedScoops":0}
        out=build(index(row),history=history,now=NOW)
        self.assertEqual(out["totalObservedExclusiveHeadlines"],1)

    def test_title_companies_from_history_are_kept_on_press_row_12_19(self):
        title="[단독] 현대제철·포스코 美 제철소 단지, 사탕수수 농가 반대로 철도 부..."
        hist=article("a",title,company="현대제철")
        hist.update(companies=["현대제철","포스코"],rssIndexedHeadlineOnly=True,
            publisherOriginalUrlVerified=False)
        press=article("a",title,company="기아")
        press["companies"]=["기아","현대차"]
        history={
            "status":"historical_industry_exclusive_rss_partial_index",
            "generatedAt":"2026-10-18T21:00:00+09:00",
            "itemCount":1,"items":[hist],"windowHealth":{},
            "allDomesticIndustryExclusivesCovered":False,"confirmedScoops":0}
        out=build(index(press),history=history,now=NOW)
        self.assertEqual(out["totalObservedExclusiveHeadlines"],1)
        self.assertEqual(out["items"][0]["companies"],["현대제철","포스코","기아","현대차"])
        same=build(index(dict(press,companies=["현대제철","포스코"])),history=history,now=NOW)
        self.assertEqual(same["items"][0]["companies"],["현대제철","포스코"])   # 같으면 그대로

    def test_invalid_historical_data_fails_instead_of_erasing_verified_history(self):
        row=article("a","[단독] 포스코 후판 증설",company="포스코")
        row.update(rssIndexedHeadlineOnly=True,
            publisherOriginalUrlVerified=False)
        history={
            "status":"historical_industry_exclusive_rss_partial_index",
            "itemCount":1,"items":[row],"windowHealth":{},
            "allDomesticIndustryExclusivesCovered":False,"confirmedScoops":0}
        history["items"][0]["fulltextReviewed"]=True
        with self.assertRaises(ValueError):
            build(index(),history=history,now=NOW)

    def test_seed_only_index_yields_no_estimated_reach(self):
        raw=index()
        raw["seedOnly"]=True
        raw["generatedAt"]=None
        result=build(raw,now=NOW)
        self.assertEqual(result["humanReviewedYPN"],0)
        self.assertTrue(result["pressIndexSeedOnly"])
        self.assertFalse(result["couldMeasureReach"])

    def test_reject_invalid_index_without_interpreting_as_zero_stories(self):
        with self.assertRaises(ValueError):
            build({"status":"unavailable","items":[]},now=NOW)
        with self.assertRaises(ValueError):
            build({"status":"observed_domestic_press_index_not_complete_coverage",
                   "itemCount":1,"items":[]},now=NOW)


class SameStory(unittest.TestCase):
    """11-03 역추적: 철강금속신문 = snmnews.com(네이버 '...' 잘린 제목), SBS Biz '[많이 본 경제기사]' 재게시가 2~4줄씩."""
    def row(self,key,title,date,source="경제뉴스",company="포스코"):
        r=article(key,title,company,date);r["sourceName"]=source;return r

    def test_clipped_naver_title_and_republish_fold_into_one(self):
        g=self.row("a","[단독] 포스코 포항 2열연, 가열로 한 기 더…연산 500만 톤 생산체계 다진다 - 철강금속신문","2026-11-02T05:00:00+09:00","철강금속신문")
        n=self.row("b","[단독] 포스코 포항 2열연, 가열로 한 기 더…연산 500만 톤 생산체계 다...","2026-11-02T06:42:00+09:00","snmnews.com")
        r1=self.row("c","[단독] 폭스바겐 멈춘 배터리 불량…현대모비스 스페인 수장 교체 - SBS Biz","2026-10-28T11:24:00+09:00","SBS Biz","현대모비스")
        r2=self.row("d","[단독] 폭스바겐 멈춘 배터리 불량…현대모비스 스페인 수장 교체 [많이 본 경제기사] - SBS Biz","2026-10-29T16:52:00+09:00","SBS Biz","현대모비스")
        late=self.row("e","[단독] 폭스바겐 멈춘 배터리 불량…현대모비스 스페인 수장 교체 - SBS Biz","2026-11-05T08:00:00+09:00","SBS Biz","현대모비스")
        self.assertEqual(fold_same_story([g,n,r1,r2,late]),{"b"*24:"a"*24,"d"*24:"c"*24})   # 3일 넘게 뒤 재게시는 따로
        # 잘린 제목이 먼저 나와 대표가 돼도 화면 제목은 온전한 것
        n["published"]="2026-11-02T04:00:00+09:00"
        d=build(index(g,n),now=datetime(2026,11,3,10,0,tzinfo=KST))
        self.assertEqual(d["sameStoryRowsFolded"],1)
        self.assertEqual([x["articleId"] for x in d["items"]],["b"*24])
        self.assertTrue(d["items"][0]["title"].endswith("생산체계 다진다"))     # 11-22: 화면 제목은 매체 꼬리(' - 철강금속신문')를 뗀다
        self.assertEqual(d["items"][0]["sameStoryElsewhere"][0]["sourceName"],"철강금속신문")

    def test_retitled_repost_folds_and_publisher_tails_are_stripped_11_22(self):
        # 11-22 scoop_reverse: 전기신문 SK온 기사가 '입찰 도전'·'입찰 참여'로 두 줄, 제목 끝 ' - 머니투데이'·' By EBN' 꼬리
        a=self.row("a","[단독] SK온, LFP로 ‘제주 25년 장기계약’ 입찰 도전…초장기 수명 검증 시험대","2026-11-20T08:39:00+09:00","전기신문","SK온")
        b=self.row("b","[단독] SK온, LFP로 ‘제주 25년 장기계약’ 입찰 참여…초장기 수명 검증 시험대","2026-11-20T08:36:00+09:00","전기신문","SK온")
        self.assertEqual(fold_same_story([a,b]),{"a"*24:"b"*24})
        from scripts.exclusive_reverse_trace import strip_publisher
        self.assertEqual(strip_publisher("[단독]'TF' 보면 현대차그룹 미래 보인다..대거 신설 - 머니투데이 - 머니투데이"),"[단독]'TF' 보면 현대차그룹 미래 보인다..대거 신설")
        self.assertEqual(strip_publisher("[단독] 현대차 퇴사 10일만에 BMW 옷 입었다 By The Guru"),"[단독] 현대차 퇴사 10일만에 BMW 옷 입었다")
        self.assertEqual(strip_publisher("[단독] LS-니꼬동제련 지분 정리"),"[단독] LS-니꼬동제련 지분 정리")
        # 꼬리가 둘(한글 매체명 - 영문·주소, 구역 | 기사 - 매체)
        self.assertEqual(strip_publisher("[단독] 현대차증권, 2심도 정몽구재단에 90억 배상 판결 - 조선비즈 - Chosunbiz"),"[단독] 현대차증권, 2심도 정몽구재단에 90억 배상 판결")
        self.assertEqual(strip_publisher("[단독] 현대차, 린번 엔진 - 이비엔(EBN)뉴스센터 - www.ebn.co.kr"),"[단독] 현대차, 린번 엔진")
        self.assertEqual(strip_publisher("[단독] 현대차 GBC - 경제 | 기사 - 더팩트"),"[단독] 현대차 GBC")
        self.assertEqual(strip_publisher("[단독] 포스코 - 현대제철 합작 - 매일경제"),"[단독] 포스코 - 현대제철 합작")   # 앞 꼬리가 매체 표기로 안 보이면 그대로
        # 12-12: 매체 이름 대신 주소 꼬리(주소 속 '-')
        self.assertEqual(strip_publisher("[단독] 기아, 에콰도르서 15개월 연속 판매 1위 - https://www.the-today.com/"),"[단독] 기아, 에콰도르서 15개월 연속 판매 1위")
        # 서로 다른 기사(같은 회사·같은 날)는 그대로
        c=self.row("c","[단독] 현대차 '집콕 근무' 사라진다","2026-11-19T17:47:00+09:00","mk.co.kr","현대차")
        d=self.row("d","[단독] 현대차, 채용 웹사이트서 ‘재택근무’ 항목삭제…집콕 원천차단 속도","2026-11-19T14:38:00+09:00","매일경제","현대차")
        self.assertEqual(fold_same_story([c,d]),{})

    def test_clipped_prefix_does_not_join_two_different_stories_and_reviewed_rows_stay(self):
        a=self.row("a","[단독] 현대차 울산공장 파업…G80 하이브리드 투입 마찰","2026-11-02T13:26:00+09:00",company="현대차")
        b=self.row("b","[단독] 현대차 울산공장 라인정지…노조 특근 거부","2026-11-02T14:00:00+09:00",company="현대차")
        c=self.row("c","[단독] 현대차 울산공장...","2026-11-02T13:00:00+09:00","asiae.co.kr","현대차")
        folded=fold_same_story([a,b,c])
        self.assertLessEqual(len(folded),1)   # 잘린 줄은 하나에만 붙고, 서로 다른 두 기사는 남는다
        self.assertNotIn("a"*24,folded);self.assertNotIn("b"*24,folded)
        self.assertEqual(fold_same_story([a,a|{"id":"f"*24}],keep={"f"*24}),{"a"*24:"f"*24})   # 사람 검토 id가 대표(접히지 않음)

    def test_google_redated_old_article_folds_into_the_original_11_23(self):
        # 11-23 큰 그림 '최근 7일 [단독] 흐름': 구글 뉴스가 쿠키뉴스 옛 기사(10-30 E-pit 상표권·10-09 새만금)를 11-21 날짜로 다시 냈다
        g="https://news.google.com/rss/articles/x"
        n=self.row("a","[단독] 현대차·기아 ‘E-pit’ 상표권 현대엔지니어링에 넘긴다…12월1...","2026-10-30T17:24:00+09:00","kukinews.com","현대차")
        n["url"]="https://www.kukinews.com/article/view/kuk202610300139"
        late=self.row("b","[단독] 현대차·기아 ‘E-pit’ 상표권 현대엔지니어링에 넘긴다…12월1일 충전사업 운영 일원화 - 쿠키뉴스","2026-11-21T15:53:49+09:00","쿠키뉴스","현대차")
        late["url"]=g
        self.assertEqual(fold_same_story([late,n]),{"b"*24:"a"*24})
        s1=self.row("c","[단독] 현대차 새만금 9조 투자 첫삽 코앞…정부 지원 51개 중 4개 완료 - 쿠키뉴스","2026-10-09T09:00:00+09:00","쿠키뉴스","현대차")
        s2=dict(s1,id="d"*24,published="2026-10-12T09:00:00+09:00");s3=dict(s1,id="e"*24,published="2026-11-21T15:00:00+09:00")
        for r in (s1,s2,s3):
            r["url"]=g
        self.assertEqual(fold_same_story([s3,s2,s1]),{"d"*24:"c"*24,"e"*24:"c"*24})
        d=build(index(late,n),now=datetime(2026,11,22,10,0,tzinfo=KST))
        self.assertEqual([x["articleId"] for x in d["items"]],["a"*24])   # 대표는 원래 날짜(10-30) 줄
        # 뒤 줄이 구글 뉴스가 아니면(네이버 날짜는 믿음), 제목 열쇠가 짧으면, 60일 넘게 떨어지면 따로
        self.assertEqual(fold_same_story([dict(late,url="https://www.kukinews.com/x"),n]),{})
        short1=self.row("f","[단독] 포스코 광양 3고로 개수","2026-10-01T09:00:00+09:00");short2=dict(short1,id="g"*24,published="2026-10-20T09:00:00+09:00",url=g)
        self.assertEqual(fold_same_story([short1,short2]),{})
        self.assertEqual(fold_same_story([dict(s3,published="2026-12-20T09:00:00+09:00"),s1]),{})

    def test_title_cut_without_ellipsis_joins_the_same_outlet_same_day_row_11_23(self):
        # 11-22 역추적: 이투데이 「[단독] 법원, 현대모비스 램프사업」('...' 없이 잘림)과 온전한 제목이 두 줄
        cut=self.row("a","[단독] 법원, 현대모비스 램프사업","2026-11-20T12:27:00+09:00","이투데이","현대모비스")
        full=self.row("b","[단독] 법원, 현대모비스 램프사업 분할 반발 근로자 가처분 기각","2026-11-20T09:59:00+09:00","이투데이","현대모비스")
        self.assertEqual(fold_same_story([cut,full]),{"a"*24:"b"*24})
        d=build(index(cut,full),now=datetime(2026,11,21,10,0,tzinfo=KST))
        self.assertEqual([x["title"] for x in d["items"]],["[단독] 법원, 현대모비스 램프사업 분할 반발 근로자 가처분 기각"])
        # 다른 매체·다른 날·너무 짧은 앞부분·회사가 안 겹치면 그대로
        self.assertEqual(fold_same_story([dict(cut,sourceName="아시아경제"),full]),{})
        self.assertEqual(fold_same_story([dict(cut,published="2026-11-21T12:27:00+09:00"),full]),{})
        self.assertEqual(fold_same_story([dict(cut,title="[단독] 법원, 현대"),full]),{})
        self.assertEqual(fold_same_story([dict(cut,companies=["현대차"]),full]),{})
        n1=self.row("c","[단독] 현대차 전기차 공장 1","2026-11-20T09:00:00+09:00","이투데이","현대차")
        n10=self.row("d","[단독] 현대차 전기차 공장 10","2026-11-20T10:00:00+09:00","이투데이","현대차")
        self.assertEqual(fold_same_story([n1,n10]),{})   # 숫자 가운데서 끊긴 것은 다른 제목

    def test_short_titles_need_exact_match(self):
        a=self.row("a","[단독] 포스코 감산","2026-11-02T05:00:00+09:00")
        b=self.row("b","[단독] 포스코 감산 확대","2026-11-02T06:00:00+09:00")
        self.assertEqual(fold_same_story([a,b]),{})

    def test_press_index_names_dropped_by_exclusive_index_rules_are_not_candidates(self):
        # 11-22: 기보도 색인이 붙인 '포스코'(계열사 포스코인터)·'제네시스'(프랑스 제네시스AI)·'기아'(디플러스 기아)가 역추적 후보로 남았다
        from scripts.exclusive_reverse_trace import candidate
        def row(t,c):
            return {"id":"a"*24,"title":t,"published":"2026-11-21T09:00:00+09:00","companies":c,"global":False}
        self.assertFalse(candidate(row("[단독] 포스코인터, 탄자니아 흑연광산 투자계약 개정…3단계 우선매수",["포스코"])))
        self.assertFalse(candidate(row("[단독]삼성전자·엔비디아, 프랑스 AI 로봇기업 '제네시스AI'에 투자",["제네시스"])))
        self.assertFalse(candidate(row("[단독] T1 떠난 '도란' 최현준, 차기 행선지는 디플러스 기아 유력",["기아"])))
        self.assertTrue(candidate(row("[단독] 포스코·현대제철, 美 냉연강판 상계관세 예비 하향",["포스코","현대제철"])))
        self.assertTrue(candidate(row("[단독] 현대자동차, 울산공장 라인 재편",["현대차"])))     # 별칭(제목에 '현대차' 글자 없음)은 그대로

    def test_entertainment_scoops_tagged_by_search_company_are_not_candidates_12_22(self):
        # 12-22: 기보도 색인이 검색어 회사(GM·기아)를 붙인 연예·e스포츠 [단독]이 '먼저 잡은 후보'·'같은 회사 항목만'으로 남았다
        from scripts.exclusive_reverse_trace import candidate
        def row(t,c):
            return {"id":"b"*24,"title":t,"published":"2026-12-21T09:00:00+09:00","companies":c,"global":False}
        self.assertFalse(candidate(row("[단독] 싸이커스 \"무대 끝나고 울었다\"…KGMA 대상 받는 날",["GM","기아"])))
        self.assertFalse(candidate(row("[단독] e스포츠도 임금체불 논란…6개월째 월급 '0원'",["기아"])))
        # 제목에 출입처가 없어도 연예 낱말이 없으면 그대로(정의선 GV90), 출입처가 제목에 있으면 연예 낱말이 있어도 그대로
        self.assertTrue(candidate(row("[단독] 정의선 야심작 GV90…재계 '총수 1호' 고객은 이재용",["제네시스","현대차"])))
        self.assertTrue(candidate(row("[단독] 현대차, 아이돌 광고모델 계약…컴백 무대 차량 협찬",["현대차"])))

if __name__=="__main__":
    unittest.main()
