from __future__ import annotations
import hashlib, html, json, re, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from scripts.auto_news_feed_health import build as build_feed_health, persist as persist_feed_health
from scripts.rss_concurrent import collect_feeds
from scripts.news_rss_provider import NAVER_MIN_ROWS, feed_url, item_link, item_source, naver_rss, query_relevant, query_terms
from scripts.news_headline_identity import normalize_title, obvious_sports_homonym

KST=ZoneInfo('Asia/Seoul'); OUT=Path('data.js'); JSON_OUT=Path('data.json')
FEED_CHECKS=[]
FEEDS=[
 ('완성차','현대차 OR 기아 OR 제네시스 OR 현대자동차 OR 기아자동차'),
 ('부품','자동차부품 OR 현대모비스 OR 현대위아 OR 현대트랜시스 OR HL만도 OR 전장부품'),
 ('배터리','전기차 배터리 OR LG에너지솔루션 OR 삼성SDI OR SK온 OR CATL OR 배터리소재'),
 ('정책·관세','자동차 관세 OR 자동차 정책 OR 미국 관세 자동차 OR 전기차 정책 OR IRA 자동차 OR 산업부 자동차 OR 국토부 자동차'),
 ('중국차','BYD OR 중국 전기차 OR 중국 자동차 OR 샤오미 자동차 OR 샤오펑 OR 지커 OR 니오'),
 ('노조·생산','현대차 노조 OR 기아 노조 OR 자동차 파업 OR 자동차 임단협 OR 자동차 생산중단 OR 공장 휴업'),
 ('수주·투자','자동차 수주 OR 배터리 수주 OR 자동차 공급계약 OR 배터리 공급계약 OR 자동차 공장 증설 OR 배터리 공장 투자'),
 ('리콜·안전','자동차 리콜 OR 전기차 화재 OR 자동차 결함 OR 전기차 안전 OR 국토부 리콜'),
 ('단독','[단독] (현대차 OR 현대자동차 OR 기아 OR 제네시스 OR 한국GM OR KG모빌리티)'),
 ('단독','[단독] (현대모비스 OR 현대위아 OR HL만도 OR 현대트랜시스 OR 자동차부품)'),
 ('단독','[단독] (LG에너지솔루션 OR 삼성SDI OR SK온 OR 전기차 OR 배터리)'),
 ('단독','[단독] (BYD OR 테슬라 OR 르노코리아 OR BMW OR 벤츠)'),
 ('미국·글로벌','미국 자동차 시장 OR 미국 자동차 공장 OR 유럽 자동차 규제 OR 글로벌 자동차 공급망'),
 ('단독','[단독] (현대차 OR 기아 OR 제네시스 OR 현대모비스 OR 배터리 OR 자동차)')]
GLOBAL_FEEDS=[
 ('Reuters','site:reuters.com (automotive OR car OR EV OR battery OR tariff)'),
 ('Automotive News','site:autonews.com (automotive OR EV OR battery OR supplier)'),
 ('Automotive World','site:automotiveworld.com (EV OR battery OR OEM OR supplier)'),
 ('InsideEVs','site:insideevs.com (EV OR battery OR Tesla OR BYD)'),
 ('Electrek','site:electrek.co (EV OR Tesla OR battery)'),
 ('Nikkei Asia','site:asia.nikkei.com (automotive OR EV OR battery)'),
 ('The Verge','site:theverge.com (EV OR Tesla OR autonomous)'),
 ('Bloomberg','site:bloomberg.com (automotive OR EV OR battery OR tariff)')]
COMPANIES=['현대차','기아','제네시스','현대모비스','현대위아','현대트랜시스','HL만도','LG에너지솔루션','삼성SDI','SK온','CATL','BYD','테슬라','폭스바겐','GM','포드','토요타','BMW','벤츠','르노코리아','한국GM','KG모빌리티','볼보','파나소닉','노스볼트']
SOURCE_TIERS={'연합뉴스':5,'한국경제':5,'매일경제':5,'서울경제':5,'이데일리':5,'머니투데이':5,'전자신문':5,'조선비즈':5,'뉴스1':4,'뉴시스':4,'더팩트':4,'오토타임즈':5,'오토뷰':4,'카가이':4,'모터그래프':4}
GLOBAL_TIERS={'Reuters':8,'Bloomberg':8,'Nikkei Asia':7,'Automotive News':7,'Automotive World':6,'The Verge':5,'InsideEVs':5,'Electrek':4}
HIGH=['수주','계약','공급','증설','투자','공장','생산중단','생산 중단','파업','임단협','관세','보조금','리콜','인증','화재','배터리','소송','매각','철수','출시','판매','실적','가격','노조','자율주행','tariff','battery','recall','fire','autonomous','investment','contract']
FOLLOW=['수주','공급','계약','증설','투자','공장','노조','파업','임단협','관세','리콜','판매','실적','배터리','화재','가격','자율주행','tariff','battery','autonomous']
STOP=set('자동차 자동차산업 산업 업계 관련 시장 올해 오늘 최근 전망 기자 보도 밝혔다 따르면 대한 통해 위한 국내 글로벌 전기차 차량 기업 사업 계획 등 및 의 과 에서 으로 위한 the and for with from this that auto automotive'.split())

PRESS_SOURCE_RE=re.compile(r'뉴스와이어|Newswire|PRNewswire|Business Wire|GlobeNewswire|EIN Presswire|PRWeb|Accesswire|Press Release',re.I)
OFFICIAL_RELEASE_SOURCE_RE=re.compile(r'뉴스룸|미디어센터|프레스센터|press room|media center',re.I)
PRESS_TITLE_RE=re.compile(r'(?:^|[\s|｜·\-:：\[\(])(보도자료|자료제공|자료배포|보도자료 배포)(?=$|[\s|｜·\-:：\]\)])',re.I)
PRESS_REPOST_RE=re.compile(r'(?:보도자료|자료제공|자료배포)\s*(?:\|\s*기사|\|\s*배포|기사\s*\|)',re.I)
PRESS_TEMPLATE_RE=re.compile(r'언론보도자료|본 자료는 .*보도자료|배포일시|담당부서\s*[:：].*(?:홍보|커뮤니케이션)|문의처\s*[:：].*(?:홍보|커뮤니케이션)',re.I)

def is_press_release(title,source,summary):
    t,su,sr=str(title or ''),str(source or ''),str(summary or '')
    return bool(PRESS_SOURCE_RE.search(sr) or OFFICIAL_RELEASE_SOURCE_RE.search(sr) or PRESS_TITLE_RE.search(t) or PRESS_REPOST_RE.search(t) or PRESS_TEMPLATE_RE.search(t+' '+su))

def get(url,timeout=18):
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 AutoIndustryDesk/4.0','Accept':'application/rss+xml,application/xml,text/xml,*/*'})
    with urllib.request.urlopen(req,timeout=timeout) as r:return r.read()

def clean(s):
    s=re.sub(r'<script.*?</script>|<style.*?</style>|<[^>]+>',' ',s or '',flags=re.I|re.S)
    return re.sub(r'\s+',' ',html.unescape(s)).strip()

def norm_title(t,source_name=''):
    return normalize_title(t,source_name)

def company_list(text):return [c for c in COMPANIES if c in text]

AUTO_SCOOP_RE=re.compile(r'현대차|현대자동차|기아|제네시스|현대모비스|현대위아|현대트랜시스|HL만도|LG에너지솔루션|삼성SDI|SK온|CATL|BYD|테슬라|폭스바겐|GM|포드|토요타|BMW|벤츠|르노코리아|한국GM|KG모빌리티|볼보|파나소닉|노스볼트|전기차|자동차|차량|배터리|자율주행|충전기|리콜|결함',re.I)

def tokens(t):return {w for w in re.findall(r'[가-힣A-Za-z0-9]{2,}',t.lower()) if w not in STOP and not w.isdigit()}

def exclusive(t):
    s=str(t or '')
    pats=[
        r'^\s*\[[^\]]*단독[^\]]*\]',
        r'^\s*\([^\)]*단독[^\)]*\)',
        r'(?:^|[^가-힣A-Za-z0-9])본지\s*(?:단독|취재(?:결과)?)',
        r'(?:^|[^가-힣A-Za-z0-9])단독(?:보도|취재|입수|확인|포착|인터뷰)(?=$|[^가-힣A-Za-z0-9])',
        r'(?:^|[^가-힣A-Za-z0-9])단독\s*[:：]'
    ]
    return any(re.search(p,s,re.I) for p in pats)

def error_label(exc):
    """Class name plus the HTTP status when there is one ('HTTPError_503') — counts-only diagnostics, no URL or query.
    The feed-health check only accepts identifier-like error types: 'HTTPError 503' (with a space) made every run crash
    with ValueError('invalid_row') once Google News started answering 503/429 (11-17 04:30~ KST, auto-desk 8 runs)."""
    code=getattr(exc,'code',None)
    return f"{type(exc).__name__}_{code}" if isinstance(code,int) else type(exc).__name__

def failure_summary(checks,items,threshold=10):
    """One counts-only line for the Actions log: why the run stopped (11-01: 11:30·12:10 KST runs stopped with no visible cause)."""
    bad=[c for c in checks if c.get('status') in ('transport_or_xml_error','malformed_rss')]
    kinds={}
    for c in bad:
        k=(c.get('errorType') or c.get('status') or '').replace('_',' ')
        kinds[k]=kinds.get(k,0)+1
    empty=sum(1 for c in checks if c.get('status')=='checked_no_recent_rows')
    detail=', '.join(f'{k} ×{v}' for k,v in sorted(kinds.items(),key=lambda kv:-kv[1]))
    return (f"국내 뉴스 수집 {items}건(문턱 {threshold}) — 검색 {len(checks)}개 중 실패 {len(bad)}"
            f"{f'({detail})' if detail else ''} · 최근 기사 없음 {empty}")

def parse_feed(category,query,global_feed=False,source_hint='',provider='bing',checks=None,retry_wait=2.0):
    # 12-18: 구글 뉴스 RSS는 부르지 않는다(robots.txt) — 국내는 네이버 1순위(parse_domestic), 외신 묶음은 빙
    checks=FEED_CHECKS if checks is None else checks
    start=time.monotonic()
    terms=query_terms(query) if provider=='naver' else []
    def read(body):
        # 12-19 17:11: 2초 뒤 다시 물어도 외신(빙) 검색 2개가 또 ParseError 4(invalid token)로 끝났다 — 제목·요약에 섞인 XML 금지
        # 제어 문자(\x0b 등)면 매번 같은 답이라 다시 물어도 소용없다. 그 문자만 지우고 한 번 더 읽는다(나머지 글자는 그대로, 다른 형식 오류는 그대로 오류)
        try:
            return ET.fromstring(body)
        except ET.ParseError as first:
            bare=(re.sub(rb'[\x00-\x08\x0b\x0c\x0e-\x1f]',b'',body) if isinstance(body,bytes)
                  else re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',str(body)))
            if bare==body:raise
            try:
                return ET.fromstring(bare)
            except ET.ParseError:
                raise first from None   # 처음 오류 코드를 남긴다(진단용)
    try:
        raw=naver_rss(query) if provider=='naver' else get(feed_url(provider,query,global_feed))
        try:
            root=read(raw)
        except ET.ParseError:
            # 12-19 운영: 외신(빙) 검색 8개 중 하나가 09:31·10:11·13:11 실행에서 75~126ms 만에 XML 해석 오류(ParseError 4)로 끝나
            # 자동차 뉴스 수집이 '일부 질의 실패'로 떴다(앞뒤 실행·나머지 검색은 정상). 받은 본문은 남지 않아 원인은 미확인 —
            # 빙만 잠깐 뒤 한 번 더 묻는다. 두 번째도 깨지면 그대로 형식 오류(0건 아님)로 남긴다.
            if provider!='bing' or not retry_wait:raise
            time.sleep(retry_wait)
            raw=get(feed_url(provider,query,global_feed))
            root=read(raw)
        if root.tag!="rss" or root.find("channel") is None:
            raise ValueError("rss_channel_missing")
    except Exception as exc:
        checks.append({"category":category,"globalFeed":bool(global_feed),"provider":provider,
            "status":"malformed_rss" if isinstance(exc,(ET.ParseError,ValueError))
                 else "transport_or_xml_error",
            "recentRows":0,"errorType":error_label(exc),
            "exclusiveQuery":category=="단독",
            "durationMs":min(600000,int((time.monotonic()-start)*1000))})
        return []
    now=datetime.now(KST)
    cutoff=now-timedelta(hours=72);out=[]
    bad_dates=0;future_dates=0;valid_dates=0
    for item in root.findall('./channel/item'):
        title=(item.findtext('title') or '').strip();link=item_link(provider,item.findtext('link'));pub=(item.findtext('pubDate') or '').strip();desc=clean(item.findtext('description') or '')
        source=item_source(item,provider) or source_hint
        if not title or not link:continue
        # 네이버는 'A | B' 묶음을 다르게 읽을 수 있다 — 검색어 갈래가 제목·요약에 없는 기사는 버린다
        if provider=='naver' and not query_relevant(title,desc,terms):continue
        if not global_feed and obvious_sports_homonym(title,desc):continue
        # Dedicated scoop feed must stay in the automotive beat. Google News can
        # otherwise return unrelated "[단독]" articles that happen to contain
        # the generic scoop token.
        if category=='단독' and (
            not exclusive(title) or
            not AUTO_SCOOP_RE.search(title+' '+desc)):
            continue
        try:
            if not pub:
                raise ValueError("missing_pubdate")
            parsed=parsedate_to_datetime(pub)
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise ValueError("missing_timezone")
            dt=parsed.astimezone(KST)
        except (ValueError,TypeError,OverflowError,IndexError,AttributeError):
            bad_dates+=1
            continue
        if dt>now+timedelta(minutes=5):
            bad_dates+=1
            future_dates+=1
            continue
        valid_dates+=1
        if dt<cutoff:continue
        out.append({'category':category,'title':title,'url':link,'published':dt.isoformat(),'sourceName':source or source_hint,'summary':desc[:900],'global':global_feed})
    # A partial RSS response is NOT equivalent to an empty successful feed.
    status=("checked_partial_dates" if bad_dates and valid_dates else
            "malformed_rss" if bad_dates else
            "checked_recent_rows" if out else "checked_no_recent_rows")
    checks.append({"category":category,"globalFeed":bool(global_feed),"provider":provider,
        "status":status,
        "recentRows":min(100,len(out)),
        "errorType":"InvalidPublishedDate" if bad_dates else None,
        "invalidPubDateRows":bad_dates,"futurePubDateRows":future_dates,
        "exclusiveQuery":category=="단독",
        "durationMs":min(600000,int((time.monotonic()-start)*1000))})
    return out

def translate(text):
    """12-17: 구글 비공식 번역 주소(translate.googleapis.com/translate_a)는 robots.txt가 막고 공식 API도 아니다 — 워커(Workers AI)만.
    워커 토큰이 없거나 번역이 안 되면 원문 그대로(전에도 Actions에서 구글 주소가 막혀 대부분 원문 그대로였다)."""
    text=clean(text)[:900]
    if not text:return ''
    try:
        from global_collector import worker_translate
        return worker_translate(text) or text
    except Exception:return text

def same_issue(a,b):
    at=tokens(a['title']);bt=tokens(b['title']);sim=len(at&bt)/max(1,len(at|bt))
    ac=set(company_list(a['title']+' '+a.get('summary','')));bc=set(company_list(b['title']+' '+b.get('summary','')))
    ai=any(w.lower() in (a['title']+' '+a.get('summary','')).lower() for w in HIGH);bi=any(w.lower() in (b['title']+' '+b.get('summary','')).lower() for w in HIGH)
    return (bool(ac&bc) and sim>=0.28) or (sim>=0.45 and ai and bi)

def dedupe(items):
    seen=set();out=[]
    for x in sorted(items,key=lambda z:z['published'],reverse=True):
        # Different newsrooms independently covering the same event are
        # separate prior-coverage observations, not duplicate ingest rows.
        k=(str(x.get('sourceName') or '').strip().casefold(),
           norm_title(x['title'],x.get('sourceName','')))
        if k in seen:continue
        seen.add(k);out.append(x)
    return out

def clusters(items):
    cs=[]
    for x in sorted(items,key=lambda z:z['published']):
        hit=next((c for c in cs[-100:] if same_issue(x,c['head'])),None)
        if hit:hit['items'].append(x)
        else:cs.append({'head':x,'items':[x]})
    return cs

def enrich(items):
    for ci,c in enumerate(clusters(items),1):
        members=sorted(c['items'],key=lambda z:z['published']); earliest=members[0]; sources=list(dict.fromkeys(m['sourceName'] for m in members if m.get('sourceName')))
        companies=sorted(set(sum((company_list(m['title']+' '+m.get('summary','')) for m in members),[])))
        for x in members:
            text=(x['title']+' '+x.get('summary','')).lower(); ex=exclusive(x['title']); hc=sum(w.lower() in text for w in HIGH); fc=sum(w.lower() in text for w in FOLLOW); tier=GLOBAL_TIERS.get(x.get('sourceName',''),4) if x.get('global') else SOURCE_TIERS.get(x.get('sourceName',''),3)
            age=max(0,(datetime.now(KST)-datetime.fromisoformat(x['published'])).total_seconds()/3600); fresh=max(0,8-int(age//12)); coverage=min(18,max(0,(len(members)-1)*4)); competition=12 if len(sources)>=3 else (8 if len(sources)==2 else 0)
            score=max(38,min(99,44+min(28,hc*4)+min(15,len(companies)*3)+(16 if ex else 0)+tier+competition+fresh-coverage))
            follow=(not is_press_release(x['title'],x['sourceName'],x.get('summary',''))) and fc>=1 and (bool(companies) or any(w in x['title'] for w in ['관세','리콜','파업','수주','공장','tariff','battery','autonomous']))
            priority='must' if ex or score>=78 else ('follow' if follow else 'normal')
            if x.get('global'):
                x['koTitle']=translate(x['title']);x['koSummary']=translate(x.get('summary',''))[:700];x['translationStatus']='translated';why='해외 주요 매체의 자동차·배터리 이슈입니다. 국내 업체·공급망 파급효과를 먼저 확인하세요.'
            elif ex:why='제목 형식상 단독·속보 후보입니다. 최초 보도 여부와 취재원·회사 공식 확인을 먼저 점검하세요.'
            elif len(sources)>=2:why=f'같은 이슈가 {len(sources)}개 매체에서 확인됐습니다. 최초 관측 매체와 후속 확인 포인트를 비교할 가치가 있습니다.'
            elif any(w in x['title'] for w in ['수주','계약','공장','관세','리콜','파업','화재']):why='산업 파급력이 큰 핵심 키워드가 포함돼 있어 후속 확인 가치가 높습니다.'
            else:why='자동차 업계의 주요 동향으로 관련 기업·정책 변화 여부를 확인할 가치가 있습니다.'
            points=[]
            if ex:points.append('최초 보도 근거와 취재원 층위를 확인')
            if any(w in text for w in ['수주','계약','공급','deal','contract']):points.append('수주 규모·계약 기간·공급 차종·고객사를 확인')
            if any(w in text for w in ['공장','증설','투자','plant','investment']):points.append('투자액·생산능력·가동 시점·고용 효과를 확인')
            if '배터리' in text or 'battery' in text:points.append('셀·소재·장비 중 어느 단계의 이슈인지 확인')
            if '관세' in text or 'tariff' in text:points.append('적용 시점·대상 차종·현지 생산 비중·가격 전가 여부를 확인')
            if '리콜' in text or '화재' in text or 'recall' in text or 'fire' in text:points.append('대상 대수·결함 원인·조치 방법·국내 동일 차종 여부를 확인')
            if not points:points=['회사 공식자료와 업계 취재를 교차 확인']
            x.update({'id':hashlib.sha1((x['url']+'|'+x['title']).encode()).hexdigest()[:12],'companies':companies,'tags':[x['category']]+(['글로벌'] if x.get('global') else [])+(['단독'] if ex else []),'exclusive':ex,'exclusiveScore':95 if ex else max(10,min(70,score-18)),'followUp':follow,'followScore':max(10,min(95,38+fc*9+len(companies)*5)),'priority':priority,'score':score,'whyNow':why,'points':points,'questions':['회사 또는 정부의 공식 확인은 나왔는가?','전날·전주 대비 새롭게 달라진 숫자는 무엇인가?','경쟁사 또는 공급망에 미치는 영향은 무엇인가?']+([f"관련 기업 {', '.join(companies[:3])}의 입장은 무엇인가?"] if companies else []),'publishedLabel':x['published'][:16].replace('T',' '),'clusterId':f'A{ci:03d}','clusterCount':len(members),'earliestObservedAt':earliest['published'],'earliestObservedSource':earliest.get('sourceName',''),'coveredBy':sources[:10],'coverageGap':len(sources)==1,'sourceTier':tier})
    return items

FAILED_STATUS=("transport_or_xml_error","malformed_rss")

def parse_domestic(category,query,global_feed=False,source_hint=''):
    """12-18 기자 결정: 국내 검색어는 네이버 뉴스 API 먼저, 실패하거나 최근 기사가 NAVER_MIN_ROWS개도 안 되면 그 검색어만 빙 뉴스 RSS로.
    외신 묶음(global_feed)은 빙. 검색어마다 진단은 마지막으로 쓴 한 줄만 남긴다(빙으로 넘어가면 fallbackFrom='naver')."""
    if global_feed:
        return parse_feed(category,query,True,source_hint,provider='bing')
    mine=[]
    rows=parse_feed(category,query,False,source_hint,provider='naver',checks=mine)
    if mine and mine[0]["status"] not in FAILED_STATUS and mine[0]["recentRows"]>=NAVER_MIN_ROWS:
        FEED_CHECKS.extend(mine)
        return rows
    alt=[]
    other=parse_feed(category,query,False,source_hint,provider='bing',checks=alt)
    naver_rows=mine[0]["recentRows"] if mine and mine[0]["status"] not in FAILED_STATUS else -1
    if alt and alt[0]["status"] not in FAILED_STATUS and alt[0]["recentRows"]>=naver_rows:
        FEED_CHECKS.append({**alt[0],"fallbackFrom":"naver"})
        return other
    FEED_CHECKS.extend(mine or alt)
    return rows

def record_unexpected_feed_failure(category,global_feed,error_type):
    FEED_CHECKS.append({'category':category,'globalFeed':bool(global_feed),
       'status':'transport_or_xml_error','recentRows':0,'errorType':error_type})

# 12-18 기자 결정(robots.txt가 막는 원천 정리 ②): 구글 뉴스 RSS는 부르지 않는다 — 국내 검색어는 네이버 1순위·빙 대체, 외신 묶음은 빙
raw,global_items=collect_feeds(FEEDS,GLOBAL_FEEDS,parse_domestic,
       on_error=record_unexpected_feed_failure,workers=3)
global_items=dedupe(global_items)[:30]
items=enrich(dedupe(raw)+global_items);items.sort(key=lambda x:(x.get('global',False),x['priority']!='must',-x['score'],x['published']));items=items[:220]
# Always write source diagnostics before the existing fail-closed publication gate.
# Do not silently convert a failed RSS request into "no news".
health=build_feed_health(FEED_CHECKS,expected=len(FEEDS)+len(GLOBAL_FEEDS),
    news_items=len(items),now=datetime.now(KST),threshold=10)
# 검색처별 건수(건수만): 국내 네이버·빙 대체, 외신 빙. 구글은 끔
health["providers"]={k:sum(1 for c in FEED_CHECKS if c.get("provider")==k) for k in ("naver","bing")}
health["naverFallbacks"]=sum(1 for c in FEED_CHECKS if c.get("fallbackFrom")=="naver")
health["googleNews"]="off(12-18 robots.txt)"
print(f"::notice title=news-collect-providers::검색 {len(FEED_CHECKS)}개 — 네이버 {health['providers']['naver']} · 빙 {health['providers']['bing']}"
      f"(그중 네이버에서 빙으로 넘긴 국내 검색 {health['naverFallbacks']}) · 구글 끔")
persist_feed_health(health,Path("digests/auto_news_feed_health_latest.json"))
if len(items)<10:
    print(f"::error title=news-collect-stopped::{failure_summary(FEED_CHECKS,len(items))} — 이전 결과 유지(발행 안 함)")
    raise SystemExit(f'collection returned only {len(items)} items; feed health: {health["status"]}, errors {health["errorQueries"]}')
if health.get("errorQueries"):
    print(f"::warning title=news-collect-partial::{failure_summary(FEED_CHECKS,len(items))}")
payload=json.dumps(items,ensure_ascii=False,separators=(',',':'))
JSON_OUT.write_text(payload,encoding='utf-8');OUT.write_text('window.ITEMS = '+payload+';\n',encoding='utf-8')
print(f'wrote {len(items)} items including {len(global_items)} global items')
