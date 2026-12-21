"""KIPRIS applicant/date checks: no phantom patents or invented scoops."""
import sys
import unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import patent_hunt as p

KST=timezone(timedelta(hours=9))
NOW=datetime(2026,10,13,8,0,tzinfo=KST)


def row(applicant="현대자동차주식회사",pubdate="20261012",
        title="자율주행 차량의 경로 제어 방법",
        abstract="센서융합으로 자율주행 중 충돌 위험을 줄이는 제어"):
    return {"applicantName":applicant,"openDate":pubdate,
            "applicationDate":"20250412","openNumber":"10-2026-0123456",
            "applicationNumber":"10-2025-0054321","inventionTitle":title,
            "astrtCont":abstract,"ipcNumber":"B60W",
            "registerStatus":"공개"}


def doc(rows,total=None):
    total=len(rows) if total is None else total
    data=''.join("<item>"+''.join(f"<{k}>{v}</{k}>" for k,v in r.items())+"</item>" for r in rows)
    return (f"<response><header><resultCode>00</resultCode></header>"
            f"<body><items>{data}</items><count><totalCount>{total}</totalCount>"
            "</count></body></response>").encode("utf-8")


class PatentScoutTests(unittest.TestCase):
    def test_enzymatic_plastic_recycling_is_in_scope_for_vehicle_beat(self):
        official=row(
            applicant="현대자동차주식회사|기아 주식회사|씨제이제일제당 주식회사",
            title="폐차 플라스틱의 효소적 해중합 및 재생 원료 제조 방법",
            abstract="폐플라스틱 PET 재활용과 효소 분해 공정")
        found=p.verified_patent(official,"현대자동차",p.APPLICANTS["현대자동차"],
                                "20260908","20261013")
        self.assertIsNotNone(found)
        self.assertEqual(len(found["applicants"]),3)
        self.assertTrue(any(t["theme"]=="순환소재·폐차재활용" for t in found["themes"]))
        self.assertFalse(found["scoopConfirmed"])

    def test_exact_issuer_identity_not_a_partial_hyundai_hit(self):
        variants=p.APPLICANTS["현대자동차"]
        self.assertTrue(p.applicant_matches("현대자동차 주식회사|기아 주식회사",variants))
        self.assertFalse(p.applicant_matches("현대모비스주식회사",variants))
        self.assertFalse(p.applicant_matches("현대자동차정비주식회사",variants))
        self.assertFalse(p.applicant_matches("현대자동차서비스",variants))

    def test_publication_date_matters_not_filing_date(self):
        x=p.verified_patent(row(pubdate="20261012"),"현대자동차",
                             p.APPLICANTS["현대자동차"],"20260908","20261013")
        self.assertEqual(x["publicationDate"],"20261012")
        self.assertEqual(x["applicationDate"],"20250412")
        self.assertIn("미확인",x["notProven"])
        self.assertFalse(x["scoopConfirmed"])

    def test_old_publication_is_not_new_because_it_was_filed_recently(self):
        r=row(pubdate="20250103");r["applicationDate"]="20240103"
        self.assertIsNone(p.verified_patent(r,"현대자동차",p.APPLICANTS["현대자동차"],
                                             "20260908","20261013"))

    def test_no_grant_or_launch_inferred(self):
        x=p.verified_patent(row(),"현대자동차",p.APPLICANTS["현대자동차"],
                             "20260908","20261013")
        self.assertEqual(x["registerStatus"],"공개")
        self.assertIn("제품화",x["notProven"])
        self.assertIn("단독",x["notProven"])

    def test_wrong_applicant_even_with_identical_title_rejected(self):
        r=row(applicant="현대모비스주식회사")
        self.assertIsNone(p.verified_patent(r,"현대자동차",p.APPLICANTS["현대자동차"],
                                             "20260908","20261013"))

    def test_keyword_free_valid_patent_preserved_but_not_breakthrough(self):
        r=p.verified_patent(
            row(title="베어링 제조 방법",abstract="프레스와 금형"),
            "현대자동차",p.APPLICANTS["현대자동차"],"20260908","20261013")
        self.assertIsNotNone(r)
        self.assertFalse(r["themeMatched"])
        self.assertEqual(r["priorityScore"],20)
        self.assertFalse(r["scoopConfirmed"])

    def test_full_source_is_not_silently_truncated_at_500(self):
        def search(key,term,start,end):
            docs=[]
            for i in range(510):
                patent=row(title="베어링 제조 방법",abstract="기술적 검토 필요")
                patent["openNumber"]=f"1020260{i:06d}"
                docs.append(patent)
            return {"rows":docs,"total":len(docs),"complete":True}
        result=p.build("key",now=NOW,names=["현대자동차"],search=search,news_limit=0)
        self.assertEqual(result["candidateCount"],510)
        self.assertEqual(len(result["items"]),510)
        self.assertEqual(result["unshownCount"],0)
        self.assertEqual(result["unclassifiedCount"],510)

    def test_malformed_publication_number_rejected(self):
        r=row();r["openNumber"]="!"
        self.assertIsNone(p.verified_patent(r,"현대자동차",p.APPLICANTS["현대자동차"],
                                             "20260908","20261013"))

    def test_full_api_xml_with_explicit_zero_is_not_failure(self):
        result=p.parse_response(doc([]))
        self.assertEqual(result,{"total":0,"items":[]})

    def test_missing_total_is_api_error_not_no_publications(self):
        with self.assertRaises(ValueError):
            p.parse_response(b"<response><body><items/></body></response>")

    def test_api_error_code_is_not_empty_results(self):
        with self.assertRaises(RuntimeError):
            p.parse_response(b"<response><header><resultCode>30</resultCode></header>"
                             b"<body><count><totalCount>0</totalCount></count></body></response>")

    def test_reject_doctype_entities(self):
        with self.assertRaises(ValueError):
            p.parse_response(b'<!DOCTYPE test [ <!ENTITY x SYSTEM "file:///etc/passwd"> ]><response/>')

    def test_search_bounded_and_service_key_last(self):
        captured=[]
        def fetch(url):
            captured.append(url)
            return doc([row()])
        result=p.search_applicant("fake-key","현대자동차","20260908","20261013",fetch=fetch)
        self.assertTrue(result["complete"])
        self.assertEqual(len(result["rows"]),1)
        self.assertIn("openDate=20260908~20261013",captured[0])
        self.assertIn("ServiceKey=fake-key",captured[0])

    def test_incomplete_pagination_cannot_be_claimed_all_checked(self):
        from urllib.parse import parse_qs,urlparse
        def fetch(url):
            page=int(parse_qs(urlparse(url).query)["pageNo"][0])
            r=row()
            r["openNumber"]=f"1020260{page:06d}"
            return doc([r],total=201)
        result=p.search_applicant("fake-key","현대자동차","20260908","20261013",
                                  fetch=fetch,max_pages=2)
        self.assertFalse(result["complete"])

    def test_oversubscribed_search_is_split_by_disclosure_date(self):
        from urllib.parse import parse_qs,urlparse
        docs=[]
        for date,n in (("20261012",225),("20261013",225)):
            for i in range(n):
                r=row(pubdate=date)
                r["openNumber"]=f"102026{int(date[-2:]):02d}{i:05d}"
                r["applicationNumber"]=f"102025{int(date[-2:]):02d}{i:05d}"
                docs.append(r)
        calls=[]
        def fetch(url):
            q=parse_qs(urlparse(url).query)
            left,right=q["openDate"][0].split("~")
            page=int(q["pageNo"][0])
            matching=[r for r in docs if left<=r["openDate"]<=right]
            calls.append((left,right,page))
            return doc(matching[(page-1)*100:page*100],total=len(matching))
        report=p.search_applicant("key","현대자동차","20261012","20261013",fetch=fetch)
        self.assertTrue(report["complete"])
        self.assertEqual(len(report["rows"]),450)
        self.assertEqual(report["total"],450)
        self.assertEqual(report["splitWindowCount"],2)
        self.assertGreater(report["requestCount"],5)
        self.assertIn(("20261012","20261013",1),calls)

    def test_overcapacity_single_day_stays_incomplete(self):
        from urllib.parse import parse_qs,urlparse
        def fetch(url):
            page=int(parse_qs(urlparse(url).query)["pageNo"][0])
            records=[]
            for i in range((page-1)*100,min(page*100,425)):
                r=row(pubdate="20261013")
                r["openNumber"]=f"1020260{i:06d}"
                records.append(r)
            return doc(records,total=425)
        report=p.search_applicant("key","현대자동차","20261013","20261013",fetch=fetch)
        self.assertFalse(report["complete"])
        self.assertEqual(len(report["rows"]),400)
        self.assertEqual(report["splitWindowCount"],1)

    def test_api_page_repeating_earlier_records_is_not_complete(self):
        def fetch(_url):
            r=row()
            return doc([r],total=2)
        with self.assertRaisesRegex(ValueError,"반복"):
            p.search_applicant("key","현대자동차","20261012","20261012",fetch=fetch)

    def test_incremental_patent_lookup_retains_only_old_verified_official_publications(self):
        oldtime=datetime(2026,10,13,8,0,tzinfo=KST)
        newtime=datetime(2026,10,16,8,0,tzinfo=KST)
        earlier=row(pubdate="20261009")
        earlier["openNumber"]="10-2026-0000009"
        current=row(pubdate="20261014")
        current["openNumber"]="10-2026-0000014"
        prior=p.build("fake",now=oldtime,names=["현대자동차"],news_limit=0,
                      search=lambda *_:{"rows":[earlier],"total":1,"complete":True})
        self.assertTrue(prior["sourceWindowComplete"])
        windows=[]
        def delta(k,term,start,end):
            windows.append((start,end))
            return {"rows":[current],"total":1,"complete":True}
        updated=p.build("fake",previous=prior,now=newtime,
                        names=["현대자동차"],news_limit=0,search=delta)
        self.assertEqual(windows,[("20261011","20261016")])
        self.assertEqual(updated["retainedPriorVerifiedDocuments"],1)
        self.assertTrue(updated["sourceWindowComplete"])
        self.assertEqual(updated["candidateCount"],2)
        older=next(x for x in updated["items"] if x["publicationDate"]=="20261009")
        self.assertTrue(older["reusedFromPriorVerifiedSnapshot"])
        self.assertFalse(older["freshObservation"])
        self.assertFalse(older["scoopConfirmed"])
        newest=next(x for x in updated["items"] if x["publicationDate"]=="20261014")
        self.assertTrue(newest["freshObservation"])
        self.assertFalse(newest["scoopConfirmed"])

    def test_company_new_to_the_snapshot_reads_the_full_window_12_21(self):
        # 12-21: 월요일 묶음에 처음 들어간 솔루스첨단소재가 델타 창(직전 스냅샷 이틀 겹침)만 읽혀 보고 창 앞부분이 비었다
        oldtime=datetime(2026,10,13,8,0,tzinfo=KST)
        newtime=datetime(2026,10,16,8,0,tzinfo=KST)
        prior=p.build("fake",now=oldtime,names=["현대자동차"],news_limit=0,
                      search=lambda *_:{"rows":[],"total":0,"complete":True})
        self.assertEqual(prior["companyChecks"][0]["since"],"20260908")      # 검사 줄에 읽은 첫날
        early=row(applicant="솔루스첨단소재 주식회사",pubdate="20260920",title="전해 동박 및 이를 포함하는 이차전지")
        early["openNumber"]="10-2026-0000920"
        windows={}
        def search(k,term,start,end):
            windows[term]=(start,end)
            return {"rows":[early] if term=="솔루스첨단소재" else [],"total":1 if term=="솔루스첨단소재" else 0,"complete":True}
        out=p.build("fake",previous=prior,now=newtime,names=["현대자동차","솔루스첨단소재"],news_limit=0,search=search)
        self.assertEqual(windows["현대자동차"],("20261011","20261016"))             # 직전에 읽은 회사는 델타
        self.assertEqual(windows["솔루스첨단소재"],("20260911","20261016"))         # 새 회사는 35일 전체
        found=next(x for x in out["items"] if x["company"]=="솔루스첨단소재")
        self.assertFalse(found["freshObservation"])                                  # 직전 스냅샷보다 옛 공개는 뒤늦게 모은 것
        self.assertTrue(found["historicalBackfill"])
        battery=next(t for t in found["themes"] if t["theme"]=="전기차·배터리")
        self.assertEqual(battery["titleHits"],["동박"])                                # 12-20 꼬리표(전지박·동박·집전체)
        # since 기록 없이 '읽음'으로 남은 FULL_WINDOW_ONCE 회사(12-21 솔루스 첫 실행)도 한 번 전체, since가 남으면 다음부터 델타
        legacy={**out,"companyChecks":[{k:v for k,v in c.items() if k!="since"} for c in out["companyChecks"]]}
        self.assertEqual(p.company_start("솔루스첨단소재",legacy,"20260911","20261014"),"20260911")
        self.assertEqual(p.company_start("현대자동차",legacy,"20260911","20261014"),"20261014")
        self.assertEqual(p.company_start("솔루스첨단소재",out,"20260911","20261014"),"20261014")
        self.assertEqual(p.company_start("솔루스첨단소재",out,"20260911","20260911"),"20260911")   # 델타 창이 아니면 모두 전체

    def test_new_patent_gets_press_budget_before_reused_higher_score(self):
        oldtime=datetime(2026,10,13,8,0,tzinfo=KST)
        newtime=datetime(2026,10,16,8,0,tzinfo=KST)
        older=row(pubdate="20261009")
        older["openNumber"]="10-2026-0000009"
        newer=row(pubdate="20261014",title="차량 장치",abstract="기술 확인 대기")
        newer["openNumber"]="10-2026-0000014"
        prior=p.build("fake",now=oldtime,names=["현대자동차"],news_limit=0,
              search=lambda *_:{"rows":[older],"total":1,"complete":True})
        seen=[]
        out=p.build("fake",previous=prior,now=newtime,
            names=["현대자동차"],news_limit=1,
            search=lambda *_:{"rows":[newer],"total":1,"complete":True},
            coverage=lambda obj:(seen.append(obj["publicationNumber"]) or
              {"status":"색인 미확인","articles":[]}))
        self.assertEqual(seen,["10-2026-0000014"])
        self.assertEqual(out["candidateCount"],2)
        self.assertEqual(out["confirmedScoops"],0)

    def test_unverified_previous_cache_forces_full_window_and_no_fabricated_history(self):
        oldtime=datetime(2026,10,13,8,0,tzinfo=KST)
        newtime=datetime(2026,10,16,8,0,tzinfo=KST)
        prior=p.build("fake",now=oldtime,names=["현대자동차"],news_limit=0,
                      search=lambda *_:{"rows":[row(pubdate="20261009")],
                                       "total":1,"complete":True})
        prior["sourceWindowComplete"]=False
        windows=[]
        report=p.build("fake",previous=prior,now=newtime,
            names=["현대자동차"],news_limit=0,
            search=lambda k,t,start,end:(
                windows.append((start,end)) or {"rows":[],"total":0,"complete":True}))
        self.assertEqual(windows,[("20260911","20261016")])
        self.assertEqual(report["retainedPriorVerifiedDocuments"],0)
        self.assertEqual(report["candidateCount"],0)
        self.assertFalse(report["priorVerifiedSnapshotUsed"])

    def test_initial_baseline_not_fake_first_found(self):
        def search(key,term,start,end):
            return {"rows":[row()],"total":1,"complete":True}
        report=p.build("fake",now=NOW,search=search,names=["현대자동차"],
                       coverage=lambda _:{"status":"미검증","articles":[]})
        self.assertEqual(report["candidateCount"],1)
        self.assertEqual(report["alertCount"],0)
        self.assertTrue(report["baselineInitialized"])
        self.assertEqual(report["confirmedScoops"],0)

    def test_second_run_no_alert_when_previously_seen(self):
        def search(key,term,start,end):
            return {"rows":[row()],"total":1,"complete":True}
        old=p.build("fake",now=NOW,search=search,names=["현대자동차"],
                    coverage=lambda _:{"status":"미검증","articles":[]})
        new=p.build("fake",previous=old,now=NOW,search=search,names=["현대자동차"],
                    coverage=lambda _:{"status":"미검증","articles":[]})
        self.assertEqual(new["alertCount"],0)
        self.assertTrue(new["items"][0]["previouslyObserved"])
        self.assertFalse(new["baselineInitialized"])

    def test_new_publication_is_newly_seen_not_first_ever(self):
        def search(key,term,start,end):
            patent=row()
            patent["openNumber"]="10-2026-0777777"
            return {"rows":[patent],"total":1,"complete":True}
        old={"status":"official_search_completed","seen":{}}
        report=p.build("fake",previous=old,now=NOW,search=search,
                       names=["현대자동차"],coverage=lambda _:{"status":"미검증","articles":[]})
        self.assertEqual(report["alertCount"],1)
        self.assertTrue(report["items"][0]["alreadyPublic"] if "alreadyPublic" in report["items"][0] else True)
        self.assertFalse(report["items"][0]["scoopConfirmed"])

    def test_prior_truncated_query_backfill_is_not_today_disclosure(self):
        def search(key,term,start,end):
            return {"rows":[row(pubdate="20261008")],"total":1,"complete":True}
        previous={"status":"official_search_partial",
                  "generatedAt":"2026-10-13T03:39:28+09:00",
                  "seen":{}}
        out=p.build("fake",previous=previous,now=NOW,
                    search=search,names=["현대자동차"],news_limit=0)
        self.assertEqual(out["candidateCount"],1)
        self.assertEqual(out["historicalBackfillCount"],1)
        self.assertEqual(out["alertCount"],0)
        self.assertTrue(out["items"][0]["historicalBackfill"])
        self.assertFalse(out["items"][0]["freshObservation"])

    def test_newer_published_after_previous_date_is_fresh_observation(self):
        later=datetime(2026,10,15,8,0,tzinfo=KST)
        patent=row(pubdate="20261014")
        def search(key,term,start,end):
            return {"rows":[patent],"total":1,"complete":True}
        previous={"status":"official_search_completed",
                  "generatedAt":"2026-10-13T03:39:28+09:00",
                  "seen":{}}
        out=p.build("fake",previous=previous,now=later,
                    search=search,names=["현대자동차"],news_limit=0)
        self.assertEqual(out["alertCount"],1)
        self.assertEqual(out["historicalBackfillCount"],0)
        self.assertTrue(out["items"][0]["freshObservation"])

    def test_missing_api_key_not_zero_patent_fact(self):
        result=p.build("",now=NOW)
        self.assertFalse(result["complete"])
        self.assertEqual(result["status"],"KIPRIS_SERVICE_KEY 미설정")
        self.assertEqual(result["confirmedScoops"],0)

    def test_source_diagnostics_expose_issuer_errors_without_secrets(self):
        sample={"generatedAt":"2026-10-13T09:44:09+09:00",
                "applicantCount":2,"sourceWindowComplete":False,
                "companyChecks":[
                  {"company":"현대자동차","status":"checked","rawTotal":2,"rawRetrieved":2},
                  {"company":"기아","status":"source_error","errorType":"TimeoutError",
                   "errorDetail":"ServiceKey=secret-must-not-leak"}]}
        report=p.publication_diagnostics(sample)
        self.assertEqual(report["status"],"incomplete")
        self.assertEqual(report["checkedCompanies"],1)
        self.assertEqual(report["incompleteCompanies"][0]["company"],"기아")
        import json
        self.assertNotIn("secret-must-not-leak",json.dumps(report))
        self.assertEqual(report["incompleteCompanies"][0]["errorType"],"TimeoutError")

    def test_provider_error_records_only_safe_result_code_and_stops_redundant_calls(self):
        calls=[]
        def failing(key,term,start,end):
            calls.append(term)
            raise RuntimeError("KIPRISPlus 응답 오류 코드 99")
        result=p.build("fake",now=NOW,names=["현대자동차","기아"],
                       news_limit=0,search=failing)
        self.assertEqual(len(calls),1)
        self.assertFalse(result["sourceWindowComplete"])
        self.assertEqual(result["companyChecks"][0]["providerResultCode"],"99")
        self.assertEqual(result["companyChecks"][1]["status"],"not_attempted_after_provider_error")
        diagnostic=p.publication_diagnostics(result)
        self.assertEqual(diagnostic["checkedCompanies"],0)
        self.assertEqual(diagnostic["companyChecks"][0]["providerResultCode"],"99")
        self.assertIsNone(diagnostic["companyChecks"][1]["providerResultCode"])

    def test_provider_error_never_exports_url_or_key(self):
        report=p.build("fake",now=NOW,names=["현대자동차"],
            news_limit=0,search=lambda *a:(_ for _ in ()).throw(
                RuntimeError("KIPRISPlus 응답 오류 코드 ServiceKey=PRIVATE")))
        import json
        public=json.dumps(p.publication_diagnostics(report),ensure_ascii=False)
        self.assertNotIn("PRIVATE",public)
        self.assertNotIn("ServiceKey=",public)
        self.assertIsNone(report["companyChecks"][0]["providerResultCode"])

    def test_failed_issuer_does_not_zero_fill(self):
        report=p.build("fake",now=NOW,names=["현대자동차"],
                       search=lambda *a:(_ for _ in ()).throw(ValueError("API error")))
        self.assertEqual(report["companyChecks"][0]["status"],"source_error")
        self.assertEqual(report["completelyCheckedCompanies"],0)

    def test_publication_number_search_no_hits_doesnt_prove_unreported(self):
        item={"publicationNumber":"10-2026-0123456","company":"현대자동차"}
        found=p.press_lookup(item,fetch=lambda url:b"<rss><channel/></rss>")
        self.assertIn("미보도 의미 아님",found["status"])

    def test_critical_titles_require_technical_clue(self):
        tags=p.tech_tags("HVDC 변환기 제어","고압직류 시스템")
        self.assertTrue(any(t["theme"]=="전력망·HVDC" for t in tags))
        self.assertFalse(p.tech_tags("차량의 컵홀더","컵 음료 수납"))
        # 11-03: 현대모비스 '전력 반도체 소자'(공개 10-07)가 기술사전 밖이라 점수 20 — 11-02 [단독] 'SiC 전력반도체 특허 공개'
        self.assertEqual([t["theme"] for t in p.tech_tags("전력 반도체 소자","제1 전극 상의 반도체층")], ["전력반도체·파워모듈"])
        self.assertIn("석유화학·정유 공정", [t["theme"] for t in p.tech_tags("나프타 분해로의 코크 제거 방법","에틸렌 수율")])
        self.assertFalse(p.tech_tags("기본 차량 음악 재생 장치","basic music system"))   # 짧은 영문 sic·gan 오탐 없음


class SafeDiagnosticTests(unittest.TestCase):
    def test_message_allowlist_preserves_only_fixed_categories(self):
        import json
        for message,category in [
            ('LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR','request_limit_reported'),
            ('Limited Number Of Service Request Exceeds Error','request_limit_reported'),
            ('unknown ServiceKey=PRIVATE https://private','unrecognized_provider_message')]:
            def search(*args):
                return p.parse_response(('<response><header><resultCode>22</resultCode><resultMsg>'+message+'</resultMsg></header></response>').encode())
            report=p.build('fake',now=NOW,names=['현대자동차','기아'],news_limit=0,search=search)
            safe=p.publication_diagnostics(report)
            self.assertEqual(safe['companyChecks'][0]['providerMessageCategory'],category)
            self.assertEqual(safe['companyChecks'][1]['status'],'not_attempted_after_provider_error')
            self.assertNotIn('PRIVATE',json.dumps(safe))
            self.assertEqual(safe['companyChecks'][0]['providerResultCode'],'22')
    def test_code_alone_does_not_establish_quota_cause(self):
        with self.assertRaises(p.ProviderResponseError) as caught:
            p.parse_response(b'<response><header><resultCode>22</resultCode></header></response>')
        self.assertEqual(caught.exception.category,'unrecognized_provider_message')
    def test_questions_require_public_document_or_announcement(self):
        candidate=p.verified_patent(row(),'현대자동차',p.APPLICANTS['현대자동차'],'20260908','20261013')
        self.assertEqual(candidate['questions'],p.public_fact_questions(candidate['publicationNumber']))
        self.assertTrue(all('공개' in q for q in candidate['questions']))
        self.assertNotIn('현재 양산',' '.join(candidate['questions']))

class WeeklyGroupTests(unittest.TestCase):
    """11-09: 석유화학·정유 등은 월요일 묶음(--weekly)만 — 매일 목록·완료 판정과 분리."""
    def test_weekly_companies_are_not_in_the_daily_list(self):
        self.assertFalse(set(p.WEEKLY_APPLICANTS)&set(p.APPLICANTS))
        self.assertIn("LG화학",p.WEEKLY_APPLICANTS)
        asked=[]
        def search(key,term,start,end):
            asked.append(term)
            return {"rows":[],"total":0,"complete":True}
        daily=p.build("fake",now=NOW,search=search,news_limit=0)
        self.assertEqual(len(asked),len(p.APPLICANTS))
        self.assertNotIn("엘지화학",asked)
        self.assertEqual(daily["applicantCount"],len(p.APPLICANTS))

    def test_weekly_build_verifies_its_own_legal_names(self):
        def search(key,term,start,end):
            if term=="엘지화학":
                return {"rows":[row(applicant="주식회사 엘지화학",title="양극재 제조 방법"),
                                row(applicant="주식회사 엘지에너지솔루션",title="이차전지")],"total":2,"complete":True}
            return {"rows":[],"total":0,"complete":True}
        weekly=p.build("fake",now=NOW,search=search,names=list(p.WEEKLY_APPLICANTS),news_limit=0)
        self.assertEqual([r["company"] for r in weekly["items"]],["LG화학"])   # LG에너지솔루션(계열사)은 버림
        self.assertTrue(weekly["sourceWindowComplete"])
        self.assertEqual(next(c for c in weekly["companyChecks"] if c["company"]=="LG화학")["rawTotal"],2)

    def _weekly(self,when):
        def search(key,term,start,end):
            return {"rows":[row(applicant="주식회사 엘지화학",title="양극재 제조 방법")] if term=="엘지화학" else [],
                    "total":1 if term=="엘지화학" else 0,"complete":True}
        prior=p.build("fake",now=when-timedelta(days=7),search=lambda *a:{"rows":[],"total":0,"complete":True},
                      names=list(p.WEEKLY_APPLICANTS),news_limit=0)
        return p.build("fake",previous=prior,now=when,search=search,names=list(p.WEEKLY_APPLICANTS),news_limit=0)

    def test_merge_marks_fresh_only_on_the_weekly_day(self):
        weekly=self._weekly(NOW)
        self.assertTrue(weekly["items"][0]["freshObservation"])
        daily=lambda: p.build("fake",now=NOW,search=lambda *a:{"rows":[row()],"total":1,"complete":True},
                              names=["현대자동차"],news_limit=0)
        same=p.merge_weekly(daily(),weekly,now=NOW)
        lg=next(r for r in same["items"] if r["company"]=="LG화학")
        self.assertTrue(lg["freshObservation"] and lg["weeklyGroup"])
        self.assertEqual(same["weeklyGroup"]["merged"],1)
        self.assertTrue(same["sourceWindowComplete"])                       # 묶음은 매일 완료 판정에 안 셈
        later=p.merge_weekly(daily(),weekly,now=NOW+timedelta(days=2))
        lg=next(r for r in later["items"] if r["company"]=="LG화학")
        self.assertFalse(lg["freshObservation"])
        self.assertTrue(lg["reusedFromPriorVerifiedSnapshot"])
        stale=p.merge_weekly(daily(),weekly,now=NOW+timedelta(days=9))
        self.assertFalse(any(r["company"]=="LG화학" for r in stale["items"]))
        self.assertIn("미확인",stale["weeklyGroup"]["status"])
        none=p.merge_weekly(daily(),None,now=NOW)
        self.assertEqual(none["weeklyGroup"]["merged"],0)

    def test_merge_drops_rows_that_do_not_match_the_legal_name(self):
        weekly=self._weekly(NOW)
        weekly["items"].append({**weekly["items"][0],"publicationNumber":"10-2026-0999999","applicants":["주식회사 엘지에너지솔루션"]})
        merged=p.merge_weekly(p.build("fake",now=NOW,search=lambda *a:{"rows":[],"total":0,"complete":True},names=["현대자동차"],news_limit=0),
                              weekly,now=NOW)
        self.assertEqual([r["publicationNumber"] for r in merged["items"] if r["company"]=="LG화학"],[weekly["items"][0]["publicationNumber"]])



class TransientRetryTests(unittest.TestCase):
    """11-16: 한 회사의 연결 끊김(RemoteDisconnected) 하나로 매일 조회 전체가 미완료가 됐다."""
    def test_dropped_connection_is_sent_once_more_and_counted(self):
        from http.client import RemoteDisconnected
        calls=[];naps=[]
        def fetch(url):
            calls.append(url)
            if len(calls)==1:
                raise RemoteDisconnected("closed")
            return b"ok"
        send=p.retry_once(fetch,sleep=naps.append)
        self.assertEqual(send("u"),b"ok")
        self.assertEqual(len(calls),2)          # 다시 보낸 것도 fetch(장부)를 거친다
        self.assertEqual(naps,[p.RETRY_PAUSE])
        self.assertEqual(send.retried(),1)

    def test_url_error_wrapping_a_timeout_is_transient(self):
        from urllib.error import URLError
        calls=[]
        def fetch(url):
            calls.append(url)
            if len(calls)==1:
                raise URLError(TimeoutError("timed out"))
            return b"ok"
        self.assertEqual(p.retry_once(fetch,sleep=lambda s:None)("u"),b"ok")

    def test_provider_answer_and_budget_stop_are_never_asked_again(self):
        for error in (RuntimeError("KIPRISPlus 응답 오류 코드 22"),
                      p.SourceRequestBudgetExhausted("source_request_budget_exhausted"),
                      ValueError("빈 페이지")):
            calls=[]
            def fetch(url,error=error):
                calls.append(url)
                raise error
            with self.assertRaises(type(error)):
                p.retry_once(fetch,sleep=lambda s:None)("u")
            self.assertEqual(len(calls),1)

    def test_second_failure_and_run_limit_stop_retrying(self):
        calls=[]
        def fetch(url):
            calls.append(url)
            raise ConnectionResetError("reset")
        send=p.retry_once(fetch,limit=2,sleep=lambda s:None)
        for _ in range(3):
            with self.assertRaises(ConnectionResetError):
                send("u")
        # 1·2번째 요청은 한 번씩 더(4건), 3번째는 실행 한도(2번)를 다 써서 그대로 실패(1건)
        self.assertEqual(len(calls),5)
        self.assertEqual(send.retried(),2)

    def test_weekly_group_is_not_asked_twice_on_the_same_day(self):
        import json,tempfile
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"weekly.json"
            self.assertFalse(p.weekly_done_today(path,now=NOW))
            good={"generatedAt":NOW.isoformat(timespec="seconds"),"sourceWindowComplete":True,"items":[]}
            path.write_text(json.dumps(good),encoding="utf-8")
            self.assertTrue(p.weekly_done_today(path,now=NOW))
            self.assertFalse(p.weekly_done_today(path,now=NOW+timedelta(days=1)))   # 다음 날은 다시 묻는다
            path.write_text(json.dumps({**good,"sourceWindowComplete":False}),encoding="utf-8")
            self.assertFalse(p.weekly_done_today(path,now=NOW))                     # 미완료였으면 다시 묻는다
            path.write_text("{broken",encoding="utf-8")
            self.assertFalse(p.weekly_done_today(path,now=NOW))


class StretchWhenShort(unittest.TestCase):
    """11-16: 이달 남은 몫(195건)이 남은 10평일 매일 조회(266건)에 모자라다 — 화·목을 쉬어 월말까지 끊기지 않게."""
    class Book:
        def __init__(self,short): self.short=short
        def source_short(self): return self.short

    def prev(self,when,complete=True):
        return {"generatedAt":when.isoformat(timespec="seconds"),"sourceWindowComplete":complete}

    def test_skips_tuesday_and_thursday_only_when_short_and_fresh(self):
        tue=datetime(2026,11,17,8,30,tzinfo=KST)
        fresh=self.prev(tue-timedelta(hours=24))
        self.assertTrue(p.stretch_skip(self.Book(True),fresh,now=tue))
        self.assertFalse(p.stretch_skip(self.Book(False),fresh,now=tue))          # 몫이 넉넉하면 매일
        wed=tue+timedelta(days=1)
        self.assertFalse(p.stretch_skip(self.Book(True),self.prev(wed-timedelta(hours=24)),now=wed))
        thu=tue+timedelta(days=2)
        self.assertTrue(p.stretch_skip(self.Book(True),self.prev(thu-timedelta(hours=24)),now=thu))

    def test_does_not_skip_after_a_failed_or_old_run(self):
        tue=datetime(2026,11,17,8,30,tzinfo=KST)
        self.assertFalse(p.stretch_skip(self.Book(True),self.prev(tue-timedelta(days=4)),now=tue))   # 11-13 결과뿐(월요일 실패)
        self.assertFalse(p.stretch_skip(self.Book(True),self.prev(tue-timedelta(hours=24),complete=False),now=tue))
        self.assertFalse(p.stretch_skip(self.Book(True),None,now=tue))
        self.assertFalse(p.stretch_skip(self.Book(True),{"generatedAt":"broken","sourceWindowComplete":True},now=tue))

    def test_ledger_shares_match_the_company_lists(self):
        import kipris_account_ledger as book
        self.assertEqual(book.SOURCE_PER_WEEKDAY,len(p.APPLICANTS))
        self.assertEqual(book.SOURCE_PER_MONDAY,len(p.WEEKLY_APPLICANTS))

if __name__=="__main__":
    unittest.main()

