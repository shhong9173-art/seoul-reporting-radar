"""Bounded original-body follow-up; a company mention is never a scoop."""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from overseas_official import ALIASES, exact_mention

KST=timezone(timedelta(hours=9))
REVIEWS=Path(__file__).resolve().parents[1]/'data/official_prior_coverage_reviews.json'

def prior_coverage(no,source_url,body_hash):
    try:rows=json.loads(REVIEWS.read_text(encoding='utf-8'))
    except (OSError,ValueError):return None
    if not isinstance(rows,list):return None
    for row in rows:
        if (isinstance(row,dict) and row.get('sourceId')==no
            and row.get('sourceUrl')==source_url and row.get('bodySha256')==body_hash
            and row.get('reviewMethod')=='article_fulltext_and_official_evidence_comparison'
            and isinstance(row.get('coveredFacts'),list) and row['coveredFacts']
            and isinstance(row.get('articleUrl'),str) and row['articleUrl'].startswith('https://')):
            return row
    return None


def official_url(url, prefix):
    try:
        u=urlsplit(url)
        return u.scheme=='https' and u.netloc=='www.federalregister.gov' and u.path.startswith(prefix) and not u.query and not u.fragment
    except (TypeError, ValueError):
        return False


def fetch(url):
    if not official_url(url,'/'):
        raise ValueError('untrusted official URL')
    with urlopen(Request(url,headers={'User-Agent':'newsroom-public-document-evidence/1.0'}),timeout=18) as r:
        if not official_url(r.geturl(),'/'):
            raise ValueError('unexpected redirect')
        data=r.read(3_000_001)
    if len(data)>3_000_000:raise ValueError('document size limit')
    return data


class Blocks(HTMLParser):
    def __init__(self):
        super().__init__();self.blocks=[];self.parts=[];self.ignored=0
    def flush(self):
        text=re.sub(r'\s+',' ',' '.join(self.parts)).strip()
        if text:self.blocks.append(text)
        self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.ignored+=1
        if tag in ('p','tr','h1','h2','h3'):self.flush()
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.ignored=max(0,self.ignored-1)
        if tag in ('p','tr','h1','h2','h3'):self.flush()
    def handle_data(self,data):
        if not self.ignored:self.parts.append(data)


# 12-20: 본문에서만 찾는 철강 출입처(검색어 ALIASES에 넣으면 해외 공고 조회가 늘어 여기만). 12-17 미 관보 2026-25716(한국산 용접 송유관
# 반덤핑 최종 판정) 본문에 'SeAH Steel Corporation (SeAH)'가 응답 기업으로 나오는데 현대제철만 붙어, 세아제강 쪽 선행 [단독](12-16 23:34)과
# 이어지지 않았다. 지주사·다른 법인 이름(SeAH Steel Holdings, Dongkuk Holdings 등)은 뺀다.
BODY_ALIASES=(
    ("세아제강",r"SeAH Steel(?:\s+(?:Corporation|Corp\.?|Co\.?))?(?!\s+Holdings)"),
    ("동국제강",r"Dongkuk Steel(?:\s+Mill)?(?!\s+Holdings)"),
    ("KG스틸",r"KG (?:Dongbu )?Steel"),
)


def companies(text):
    # Do not turn POSCO Holdings/International/Future M into POSCO steel.
    found=[]
    for company,aliases in ALIASES.items():
        if company=='현대자동차':
            # US subsidiaries and regional operations are not the parent legal entity.
            aliases=('Hyundai Motor Company',)
        if company=='포스코':
            clean=re.sub(r'\bPOSCO\s+(?:Holdings|International|Future\s*M|Chemical|Coated\s*(?:&|and)\s*Color\s*Steel)\b','',text,flags=re.I)
            if exact_mention(clean,'POSCO'):found.append(company)
        elif any(exact_mention(text,a) for a in aliases):found.append(company)
    if exact_mention(text,'POSCO Holdings'):found.append('포스코홀딩스')
    for company,pattern in BODY_ALIASES:
        if re.search(r"(?<![A-Za-z0-9])"+pattern+r"(?![A-Za-z0-9])",text):found.append(company)
    return found


def inspect(row,request=fetch):
    no=str(row.get('sourceId') or '')
    date=str(row.get('published') or '')
    if not re.fullmatch(r'20\d{2}-\d{4,6}',no):raise ValueError('invalid document number')
    datetime.strptime(date,'%Y-%m-%d')
    expected_path='/documents/'+date.replace('-','/')+'/'+no+'/'
    if not official_url(row.get('sourceUrl'),expected_path):raise ValueError('list identity mismatch')
    meta=json.loads(request('https://www.federalregister.gov/api/v1/documents/'+no+'.json'))
    if (not isinstance(meta,dict) or meta.get('document_number')!=no or meta.get('publication_date')!=date
        or meta.get('html_url')!=row['sourceUrl']):raise ValueError('detail identity mismatch')
    body_url=meta.get('body_html_url')
    expected='/documents/full_text/html/'+date.replace('-','/')+'/'+no+'.html'
    if not official_url(body_url,expected) or urlsplit(body_url).path!=expected:
        raise ValueError('official body identity unavailable')
    raw=request(body_url)
    parser=Blocks();parser.feed(raw.decode('utf-8-sig'));parser.flush()
    if not parser.blocks or sum(map(len,parser.blocks))<100:
        raise ValueError('official body incomplete')
    evidence=[]
    for block in parser.blocks:
        hits=companies(block)
        if not hits:continue
        # Retain a short source quotation, never inferred duties or award totals.
        excerpt=block[:450]
        if not companies(excerpt):
            matches=[m.start() for aliases in ALIASES.values() for alias in aliases
                     for m in re.finditer(re.escape(alias),block,re.I)]
            matches+=[m.start() for _,pattern in BODY_ALIASES for m in re.finditer(pattern,block)]
            start=max(0,min(matches)-80) if matches else 0
            excerpt=block[start:start+450]
        evidence.append({'companies':hits,'text':excerpt,
                         'truncated':len(block)>450})
    # 12-24 운영: 가나다순이라 「Circular Welded Non-Alloy Steel Pipe From Korea」(2026-26207, 현대스틸파이프 0.73% 세율 표)의 첫 출입처가
    # 해지 대목에 한 번 나온 KG스틸이 돼 단독 후보 심사가 'KG스틸 반덤핑'으로 찾았다. 본문 대목에 많이 나온 회사(같으면 먼저 나온 회사)부터 적는다.
    blocks={}
    for i,e in enumerate(evidence):
        for c in e['companies']:
            n,first=blocks.get(c,(0,i))
            blocks[c]=(n+1,first)
    all_hits=sorted(blocks,key=lambda c:(-blocks[c][0],blocks[c][1],c))
    body_hash=hashlib.sha256(raw).hexdigest()
    coverage=prior_coverage(no,row['sourceUrl'],body_hash)
    return {'sourceId':no,'published':date,'sourceUrl':row['sourceUrl'],
            'bodyUrl':body_url,'title':row.get('title'),
            'status':'body_checked','bodySha256':body_hash,
            'companiesMentioned':all_hits,'companyBlocks':{c:blocks[c][0] for c in all_hits},'evidence':evidence[:4],
            'evidenceBlocksTotal':len(evidence),'bodyCompanyMentionVerified':bool(all_hits),
            'sameEventPressCoverage':'covered_facts_verified' if coverage else 'not_checked',
            'priorCoverageReview':coverage,'confirmedScoop':False,
            'companyImpactVerified':False,
            'publicFactQuestion':('이 공식 공보에서 귀사가 명시된 항목과 적용 대상에 관해 이미 공개한 설명·정정 자료가 있습니까?' if all_hits else None),
            'warning':'본문 기업명과 짧은 문맥만 확인. 세율·계약·효력·국내 영향·미보도는 별도 검증'}


# 12-20 radar_clues: 12-08 OCTG 연례재심 예비(2026-24848 — SeAH Steel 0.00%·Hyundai Steel Pipe 1.22% 본문)가 '대조 안 함'·출입처 없음으로 떴다.
# 실행마다 최근 8건 본문만 다시 열어(예산 8) 그보다 오래된 고시는 한 번도 본문을 못 봤다. 연방관보 문서는 게재 뒤 본문이 바뀌지 않으므로
# 같은 문서 번호·주소·기업명 규칙으로 이미 본문을 본 결과는 다시 쓰고, 예산은 아직 못 본 문서에 쓴다(규칙이 바뀌면 다시 연다).
def rules_fingerprint():
    spec=json.dumps([sorted((k,list(v)) for k,v in ALIASES.items()),list(BODY_ALIASES)],ensure_ascii=False)
    return hashlib.sha256(spec.encode()).hexdigest()[:16]


def reusable(previous,row,rules):
    for x in (previous or {}).get('items',[]) if isinstance(previous,dict) else []:
        if (isinstance(x,dict) and x.get('sourceId')==row.get('sourceId') and x.get('sourceUrl')==row.get('sourceUrl')
                and x.get('published')==row.get('published') and x.get('status')=='body_checked'
                and x.get('rulesFingerprint')==rules and x.get('bodySha256')
                # 출입처가 둘 이상인데 본문 대목 수가 없는 옛 기록(가나다순)은 한 번 다시 연다(12-24)
                and not (len(x.get('companiesMentioned') or [])>=2 and 'companyBlocks' not in x)):
            coverage=prior_coverage(x['sourceId'],x['sourceUrl'],x['bodySha256'])
            return {**x,'title':row.get('title') or x.get('title'),'reused':True,
                    'sameEventPressCoverage':'covered_facts_verified' if coverage else 'not_checked','priorCoverageReview':coverage}
    return None


def build(source,request=fetch,limit=8,now=None,previous=None):
    now=now or datetime.now(KST)
    rules=rules_fingerprint()
    if not isinstance(source,dict):source={}
    if not 1<=limit<=8:raise ValueError('document budget 1..8')
    docs=source.get('documents')
    valid=bool(source.get('generatedAt') and isinstance(docs,list))
    eligible=[];seen=set();held=[]
    for row in docs if valid else []:
        if not isinstance(row,dict) or row.get('source')!='US Federal Register':continue
        key=row.get('sourceId')
        if key in seen:continue
        seen.add(key)
        try:
            published=datetime.strptime(str(row.get('published') or ''),'%Y-%m-%d').date()
        except ValueError:
            held.append({'sourceId':key,'published':row.get('published'),'reason':'invalid_publication_date'})
            continue
        if published>now.date():
            held.append({'sourceId':key,'published':row['published'],'reason':'not_yet_published'})
            continue
        eligible.append(row)
    eligible.sort(key=lambda x:str(x.get('published') or ''),reverse=True)
    items=[];checks=[];fetched=0;unqueried=0
    for row in eligible:
        kept=reusable(previous,row,rules)
        if kept:
            items.append(kept)
            checks.append({'sourceId':row.get('sourceId'),'status':'body_checked','reused':True})
            continue
        if fetched>=limit:
            unqueried+=1
            continue
        fetched+=1
        try:
            evidence={**inspect(row,request),'rulesFingerprint':rules}
            items.append(evidence)
            checks.append({'sourceId':row.get('sourceId'),'status':'body_checked'})
        except (OSError,ValueError,TypeError,UnicodeError) as e:
            reasons={'invalid document number','list identity mismatch','detail identity mismatch',
                     'official body identity unavailable','official body incomplete','document size limit','unexpected redirect'}
            checks.append({'sourceId':row.get('sourceId'),'status':'source_error','errorType':type(e).__name__,
                           'reason':str(e) if str(e) in reasons else 'network_or_response_format_error'})
    failures=sum(c['status']=='source_error' for c in checks)
    source_incomplete=bool(source.get('sourceErrors') or any(c.get('status')!='checked' for c in source.get('checks',[])))
    invalid_dates=any(x['reason']=='invalid_publication_date' for x in held)
    complete=valid and not source_incomplete and not invalid_dates and not failures and not unqueried
    return {'generatedAt':now.isoformat(timespec='seconds'),
        'sourceGeneratedAt':source.get('generatedAt'),'status':('checked' if complete else 'incomplete'),
        'checks':checks,'items':items,'sourceSearchIncomplete':source_incomplete,
        'heldDocuments':held,
        'unpublishedDocumentCount':sum(x['reason']=='not_yet_published' for x in held),
        'failedDocuments':failures,'unqueriedDocuments':unqueried,
        'verifiedDocumentCount':len(items),'reusedDocumentCount':sum(bool(x.get('reused')) for x in items),
        'companyMentionDocumentCount':sum(bool(x['companiesMentioned']) for x in items) if complete else None,
        'confirmedScoops':0,'warning':'검색 목록 안의 제한된 문서 본문 대조. 원천 오류·미조회는 0건이 아니며 수집일은 발표일이 아님'}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',default='digests/overseas_official_latest.json')
    p.add_argument('--output',default='digests/federal_register_evidence_latest.json')
    a=p.parse_args()
    try:source=json.loads(Path(a.input).read_text())
    except (OSError,ValueError):source={}
    out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
    try:previous=json.loads(out.read_text())
    except (OSError,ValueError):previous={}
    d=build(source,previous=previous)
    if d['status']!='checked':
        failed={c['sourceId'] for c in d['checks'] if c['status']=='source_error'}
        prior=previous.get('items',[])+previous.get('retainedEvidence',[])
        retained={x['sourceId']:x for x in prior if x.get('sourceId') in failed or not d['checks']}
        d['retainedEvidence']=list(retained.values())
        d['retainedEvidenceIsCurrent']=False
    tmp=out.with_suffix('.json.tmp');tmp.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');tmp.replace(out)
    print('FR body verification',d['status'],'checked',d['verifiedDocumentCount'],'reused',d['reusedDocumentCount'],'errors',d['failedDocuments'],'unqueried',d['unqueriedDocuments'])
    print('Document checks',json.dumps(d['checks']))
    print('Held publication dates',json.dumps(d['heldDocuments']))
    for x in d['items']:
        print(x['sourceId'],x['published'],','.join(x['companiesMentioned']),json.dumps(x['evidence'][:1],ensure_ascii=False))


if __name__=='__main__':main()
