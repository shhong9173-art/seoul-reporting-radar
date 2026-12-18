import unittest
from datetime import datetime,timezone
from scripts.recent_exclusive_recall_audit import audit,STATUS

KST=timezone.utc
NOW=datetime(2026,10,19,17,30,tzinfo=KST)
def item(title,ref,when="2026-10-19T15:30:00+00:00"):
    return {"title":title,"sourceName":"언론사",
            "url":"https://news.google.com/rss/articles/"+ref,
            "published":when,"global":False}
def hist(items):
    return {"status":"historical_industry_exclusive_rss_partial_index",
            "generatedAt":"2026-10-19T16:00:00+00:00",
            "itemCount":len(items),"items":items,
            "allDomesticIndustryExclusivesCovered":False}

class CompareRecentObservedExclusives(unittest.TestCase):
    def test_reports_two_way_misses_but_never_scoop(self):
        a=item("[단독] 현대제철 사고","steel")
        b=item("[단독] 천보 배터리 수출","chem")
        c=item("[단독] 현대차 새 공장","auto")
        out=audit([a,b],hist([a,c]),now=NOW)
        self.assertEqual(out["status"],STATUS)
        self.assertEqual(out["newsIndexObservedExclusive"],2)
        self.assertEqual(out["historyIndexObservedExclusive"],2)
        self.assertEqual(out["observedInBoth"],1)
        self.assertEqual(out["newsOnlyObserved"],1)
        self.assertEqual(out["historyOnlyObserved"],1)
        self.assertEqual(out["newsOnlyExamples"][0]["title"],b["title"])
        self.assertFalse(out["domesticUnreportedProved"])
        self.assertFalse(out["rssCoverageExhaustive"])
        self.assertEqual(out["confirmedScoops"],0)

    def test_invalid_or_old_dates_and_nonexclusive_not_new_competitor(self):
        old=item("[단독] 포스코 작년 계약","old","2026-10-01T12:00:00+00:00")
        naive=item("[단독] 기아 신차","naive","2026-10-19T12:00:00")
        normal=item("기아 어제 뉴스","normal")
        out=audit([old,naive,normal],hist([]),now=NOW)
        self.assertEqual(out["newsIndexObservedExclusive"],0)
        self.assertEqual(out["newsOnlyObserved"],0)
        self.assertFalse(out["domesticUnreportedProved"])

    def test_publisher_urls_after_google_off_12_18(self):
        # 구글을 끈 뒤 메인 뉴스는 매체 원문 주소(네이버 originallink) — 버리지 않는다
        pub=dict(item("[단독] 현대제철 사고 - 한국경제","x"),url="https://www.hankyung.com/article/2026101912345")
        http=dict(item("[단독] 천보 배터리 수출","y"),url="http://www.newsis.com/view/?id=NISX20261019")
        out=audit([pub,http],hist([]),now=NOW)
        self.assertEqual(out["newsIndexObservedExclusive"],2)
        self.assertEqual(out["newsOnlyObserved"],2)
        for bad in ("https://example.test/a","https://127.0.0.1/a","javascript:alert(1)","https://u:p@news.example.com/a"):
            self.assertEqual(audit([dict(pub,url=bad)],hist([]),now=NOW)["newsIndexObservedExclusive"],0,bad)

    def test_same_story_matched_by_title_across_google_and_publisher_urls(self):
        g=item("[단독] 현대제철 사고 - 한국경제","steel")                                      # 구글 시절 색인 줄
        pub=dict(item("[단독] 현대제철 사고","z"),url="https://www.hankyung.com/article/2026101912345")
        other=dict(item("[단독] 기아 새 공장","k"),url="https://www.mk.co.kr/news/1")
        out=audit([pub,other],hist([g]),now=NOW)
        self.assertEqual(out["observedInBoth"],1)
        self.assertEqual(out["newsOnlyObserved"],1)
        self.assertEqual(out["historyOnlyObserved"],0)
        self.assertEqual(out["newsOnlyExamples"][0]["title"],"[단독] 기아 새 공장")

    def test_counts_always_add_up_one_to_one_12_18(self):
        # 같은 기사 색인 줄 둘(구글 시절 주소·매체 원문 주소)이 메인 뉴스 한 줄에 걸려도 셈이 맞아야 발행 검사를 지난다
        g=item("[단독] 현대제철 사고 - 한국경제","steel")
        n=dict(item("[단독] 현대제철 사고","n"),url="https://www.hankyung.com/article/2026101912345")
        pub=dict(item("[단독] 현대제철 사고","z"),url="https://www.hankyung.com/article/2026101912345")
        dup=dict(item("[단독] 현대제철 사고","w"),url="https://m.hankyung.com/article/2026101912345")
        for news,history in (([pub],[g,n]),([pub],[g,dup]),([pub,dup],[g]),([pub],[n,g,dup])):
            out=audit(news,history and hist(history),now=NOW)
            self.assertEqual(out["observedInBoth"]+out["newsOnlyObserved"],out["newsIndexObservedExclusive"])
            self.assertEqual(out["observedInBoth"]+out["historyOnlyObserved"],out["historyIndexObservedExclusive"])
            self.assertEqual(out["observedInBoth"],1)

    def test_corrupt_historical_source_never_marked_empty(self):
        for bad in [None,{},{"status":"unavailable","items":[],"itemCount":0},
                    {**hist([]),"itemCount":4},
                    {**hist([]),"allDomesticIndustryExclusivesCovered":True}]:
            with self.assertRaises(ValueError):
                audit([],bad,now=NOW)
        with self.assertRaises(ValueError):
            audit([],hist([]),now=datetime(2026,10,20,2,0))

if __name__=="__main__":
    unittest.main()
