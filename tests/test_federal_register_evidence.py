import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import federal_register_evidence as f

ROW={'source':'US Federal Register','sourceId':'2026-20699','published':'2026-10-08',
     'sourceUrl':'https://www.federalregister.gov/documents/2026/10/08/2026-20699/steel'}
META={'document_number':ROW['sourceId'],'publication_date':ROW['published'],'html_url':ROW['sourceUrl'],
      'body_html_url':'https://www.federalregister.gov/documents/full_text/html/2026/10/08/2026-20699.html'}

def request(url):
    if url.endswith('.json'):return json.dumps(META).encode()
    return ('<p>Official notice with a sufficiently long introduction. This table identifies named respondents but does not prove the impact on sales.</p>'
            '<table><tr><td>Hyundai Steel Company</td><td>3.50</td></tr></table>').encode()

class Tests(unittest.TestCase):
    def test_actual_future_publication_does_not_consume_body_budget(self):
        future={**ROW,'sourceId':'2026-21362','published':'2026-10-19'}
        calls=[]
        def fetch(url):calls.append(url);return request(url)
        d=f.build({'generatedAt':'2026-10-17','documents':[future,ROW]},fetch,
                  limit=1,now=datetime(2026,10,17,tzinfo=f.KST))
        self.assertEqual(d['status'],'checked')
        self.assertEqual(d['unpublishedDocumentCount'],1)
        self.assertEqual(d['unqueriedDocuments'],0)
        self.assertEqual(d['items'][0]['sourceId'],ROW['sourceId'])
        self.assertFalse(any('2026-21362' in url for url in calls))

    def test_original_row_is_retained_without_inferred_duties(self):
        d=f.inspect(ROW,request)
        self.assertEqual(d['companiesMentioned'],['현대제철'])
        self.assertIn('3.50',d['evidence'][0]['text'])
        self.assertFalse(d['confirmedScoop'])
        self.assertFalse(d['companyImpactVerified'])
    def test_mismatched_document_never_becomes_evidence(self):
        for key,value in [('document_number','2026-00000'),('publication_date','2026-10-09'),
                          ('body_html_url','https://evil.invalid/body'),('html_url','https://evil.invalid/')]:
            meta={**META,key:value}
            with self.assertRaises(ValueError):f.inspect(ROW,lambda u:json.dumps(meta).encode())
    def test_failure_is_unknown_not_zero(self):
        d=f.build({'generatedAt':'2026-10-17','documents':[ROW]},lambda u:(_ for _ in ()).throw(OSError()))
        self.assertEqual(d['status'],'incomplete')
        self.assertIsNone(d['companyMentionDocumentCount'])
        self.assertEqual(d['failedDocuments'],1)
    def test_company_identity_and_script_text(self):
        self.assertEqual(f.companies('Hyundai Motor North America'),[])
        self.assertEqual(f.companies('Hyundai Motor Company'),['현대자동차'])
        self.assertEqual(f.companies('POSCO Holdings and POSCO International'),['포스코홀딩스'])
        self.assertEqual(f.companies('POSCO Future M'),[])
        self.assertEqual(f.companies('POSCO and Hyundai Steel Company'),['현대제철','포스코'])
        p=f.Blocks();p.feed('<script>Hyundai Steel</script><p>normal text</p>');p.flush()
        self.assertNotIn('Hyundai',str(p.blocks))
    def test_body_only_steel_respondents_12_20(self):
        # 12-20: 미 관보 2026-25716 본문의 'SeAH Steel Corporation (SeAH)'가 세아제강으로 안 붙었다
        self.assertEqual(f.companies('case briefs from Hyundai Steel Pipe Co., Ltd. (Hyundai Pipe); SeAH Steel Corporation (SeAH); and Axis'),
                         ['현대제철','세아제강'])
        self.assertEqual(f.companies('SeAH Steel Holdings Corporation'),[])
        self.assertEqual(f.companies('Dongkuk Steel Mill Co., Ltd.'),['동국제강'])
        self.assertEqual(f.companies('Dongkuk Holdings Co., Ltd.'),[])
        self.assertEqual(f.companies('KG Dongbu Steel Co., Ltd.'),['KG스틸'])
        long='x '*300+'respondent SeAH Steel Corporation 0.00'
        def fetch(url):
            if url.endswith('.json'):return json.dumps(META).encode()
            return ('<p>Official notice with a sufficiently long introduction for the body length check to pass here.</p><p>'+long+'</p>').encode()
        d=f.inspect(ROW,fetch)
        self.assertEqual(d['companiesMentioned'],['세아제강'])
        self.assertIn('SeAH Steel Corporation',d['evidence'][0]['text'])
    def test_actual_coated_color_subsidiary_not_parent(self):
        self.assertEqual(f.companies('3. POSCO Coated & Color Steel Co., Ltd.'),[])
        self.assertEqual(f.companies('POSCO and POSCO Coated and Color Steel Co., Ltd.'),['포스코'])
    def test_no_mention_no_company_question(self):
        def fetch(url):
            if url.endswith('.json'):return json.dumps(META).encode()
            return ('<p>'+'Unrelated official notice with no named beat company. '*4+'</p>').encode()
        self.assertIsNone(f.inspect(ROW,fetch)['publicFactQuestion'])
    def test_prior_coverage_requires_same_document_body_and_id(self):
        reviews=json.loads(f.REVIEWS.read_text())
        row=reviews[0]
        self.assertEqual(f.prior_coverage(row['sourceId'],row['sourceUrl'],row['bodySha256']),row)
        self.assertIsNone(f.prior_coverage(row['sourceId'],row['sourceUrl'],'changed'))
        self.assertIsNone(f.prior_coverage('2026-00000',row['sourceUrl'],row['bodySha256']))
        self.assertIsNone(f.prior_coverage(row['sourceId'],'https://example.com',row['bodySha256']))

    def test_duplicate_and_missing_source(self):
        d=f.build({'generatedAt':'2026-10-17','documents':[ROW,ROW]},request)
        self.assertEqual(len(d['items']),1)
        self.assertEqual(f.build({})['status'],'incomplete')
        self.assertEqual(f.build([])['status'],'incomplete')
        out=f.build({'generatedAt':'2026-10-17','documents':[ROW]},lambda u:b'[]')
        self.assertIsNone(out['companyMentionDocumentCount'])
    def test_checked_bodies_are_reused_so_older_notices_get_budget_12_20(self):
        # 12-20: 실행마다 최근 8건만 다시 열어 12-08 OCTG 고시(9번째)는 본문을 한 번도 못 봤다
        rows=[{**ROW,'sourceId':f'2026-{20000+i}','published':f'2026-10-{17-i:02d}',
               'sourceUrl':f'https://www.federalregister.gov/documents/2026/10/{17-i:02d}/2026-{20000+i}/steel'} for i in range(9)]
        def req(url):
            for r in rows:
                if r['sourceId'] in url:
                    if url.endswith('.json'):
                        d=r['published'].replace('-','/')
                        return json.dumps({'document_number':r['sourceId'],'publication_date':r['published'],'html_url':r['sourceUrl'],
                                           'body_html_url':f"https://www.federalregister.gov/documents/full_text/html/{d}/{r['sourceId']}.html"}).encode()
                    return request(url)
            raise OSError(url)
        first=f.build({'generatedAt':'2026-10-17','documents':rows},req)
        self.assertEqual((len(first['items']),first['unqueriedDocuments'],first['reusedDocumentCount']),(8,1,0))
        seen=[]
        second=f.build({'generatedAt':'2026-10-17','documents':rows},lambda u:(seen.append(u),req(u))[1],previous=first)
        self.assertEqual((len(second['items']),second['unqueriedDocuments'],second['reusedDocumentCount']),(9,0,8))
        self.assertEqual(second['status'],'checked')
        self.assertTrue(all('2026-20008' in u for u in seen))                 # 예산은 아직 못 본 문서에만
        self.assertEqual([x['companiesMentioned'] for x in second['items']][-1],['현대제철'])
        # 기업명 규칙이 바뀌면(지문이 다르면) 다시 연다
        stale={'items':[{**x,'rulesFingerprint':'old'} for x in first['items']]}
        again=f.build({'generatedAt':'2026-10-17','documents':rows},req,previous=stale)
        self.assertEqual(again['reusedDocumentCount'],0)
        # 문서 주소가 다르면 다시 쓰지 않는다
        moved={'items':[{**first['items'][0],'sourceUrl':'https://www.federalregister.gov/documents/x'}]}
        self.assertIsNone(f.reusable(moved,rows[0],f.rules_fingerprint()))

    def test_companies_ordered_by_body_blocks_not_alphabet_12_24(self):
        # 12-24: 2026-26207 강관 연례재심 예비 — 현대스틸파이프 세율 대목이 여럿인데 가나다순이라 해지 대목에 한 번 나온 KG스틸이 첫 출입처였다
        def fetch(url):
            if url.endswith('.json'):return json.dumps(META).encode()
            return ('<p>Official notice with a sufficiently long introduction for the body length check to pass here.</p>'
                    '<p>Hyundai Steel Pipe Co., Ltd. (Hyundai Pipe) is a mandatory respondent.</p>'
                    '<p>We calculated a margin for Hyundai Steel Pipe Co., Ltd. of 0.73 percent.</p>'
                    '<p>SeAH Steel Corporation (SeAH) receives the non-selected rate.</p>'
                    '<p>We are rescinding the review for KG Dongbu Steel Co., Ltd.</p>').encode()
        d=f.inspect(ROW,fetch)
        self.assertEqual(d['companiesMentioned'],['현대제철','세아제강','KG스틸'])
        self.assertEqual(d['companyBlocks'],{'현대제철':2,'세아제강':1,'KG스틸':1})
        # 출입처가 둘 이상인데 대목 수가 없는 옛 기록(가나다순)은 다시 연다. 하나뿐이면 그대로 쓴다
        rules=f.rules_fingerprint()
        old={**d,'companiesMentioned':['KG스틸','세아제강','현대제철'],'rulesFingerprint':rules}
        old.pop('companyBlocks')
        self.assertIsNone(f.reusable({'items':[old]},ROW,rules))
        one={**old,'companiesMentioned':['현대제철']}
        self.assertIsNotNone(f.reusable({'items':[one]},ROW,rules))
        self.assertIsNotNone(f.reusable({'items':[{**d,'rulesFingerprint':rules}]},ROW,rules))

    def test_budget_reports_unqueried(self):
        rows=[{**ROW,'sourceId':f'2026-{20000+i}'} for i in range(9)]
        d=f.build({'generatedAt':'2026-10-17','documents':rows},request)
        self.assertEqual(d['unqueriedDocuments'],1)
        self.assertIsNone(d['companyMentionDocumentCount'])

if __name__=='__main__':unittest.main()
