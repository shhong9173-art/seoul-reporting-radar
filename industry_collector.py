from __future__ import annotations
import html, json, re, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from scripts.news_headline_identity import normalize_title
from scripts.industry_news_guard import inspect_rss_date, summarize_queries, publish_decision
from scripts.historical_exclusive_press_collector import tracked_industry_companies
from scripts.news_rss_provider import NAVER_MIN_ROWS, feed_url, item_link, item_source, naver_rss, query_relevant, query_terms

KST=ZoneInfo('Asia/Seoul')
OUT=Path('industry.json')
FEED_CHECKS=[]

FEEDS=[
 ('철강','철강 OR 포스코 OR 포스코홀딩스 OR 현대제철 OR 동국제강 OR 세아제강 OR 열연 OR 냉연 OR 후판 OR 철근'),
 ('비철금속','고려아연 OR 영풍 OR LS MnM OR 풍산 OR 구리 OR 아연 OR 니켈 OR 알루미늄 OR 희소금속 OR 비철금속'),
 ('전력기기','두산에너빌리티 OR HD현대일렉트릭 OR LS ELECTRIC OR 효성중공업 OR 일진전기 OR 변압기 OR 차단기 OR HVDC OR 전력망'),
 ('전선·전력','LS전선 OR 대한전선 OR 가온전선 OR 대원전선 OR 해저케이블 OR 초고압케이블 OR HVDC 케이블 OR 전력케이블'),
 ('에너지','두산에너빌리티 OR GS OR GS칼텍스 OR 풍력 OR 해상풍력 OR 풍력터빈 OR 풍력발전'),
 ('에너지','S-OIL OR 에쓰오일 OR SK이노베이션 OR HD현대오일뱅크 OR 정유사 OR 정제마진'),
 ('재생에너지','한화솔루션 OR OCI홀딩스 OR 씨에스윈드 OR 해상풍력 OR 육상풍력 OR 태양광 OR 재생에너지'),
 ('화학·소재','LG화학 OR 롯데케미칼 OR 금호석유화학 OR 효성첨단소재 OR 코오롱인더 OR 석유화학 OR 화학소재 OR 스페셜티소재 OR 합성고무'),
 # Focused industry [단독] feeds must not compete with general searches for
 # the same top Google RSS results. These remain *already reported* headlines.
 ('철강','[단독] (포스코 OR 포스코홀딩스 OR 현대제철 OR KG스틸 OR 세아제강)'),
 ('비철금속','[단독] (고려아연 OR 영풍 OR LS MnM)'),
 ('전력기기','[단독] (HD현대일렉트릭 OR LS일렉트릭 OR 효성중공업 OR 일진전기)'),
 ('전선·전력','[단독] (LS전선 OR 대한전선 OR HVDC OR 해저케이블)'),
 ('에너지','[단독] (두산에너빌리티 OR 한화솔루션 OR OCI홀딩스 OR GS칼텍스)'),
]

COMPANIES=[
 '포스코홀딩스','포스코','현대제철','동국제강','세아제강','고려아연','영풍','LS MnM','풍산',
 '두산에너빌리티','HD현대일렉트릭','LS ELECTRIC','효성중공업','일진전기','LS전선','대한전선','가온전선','대원전선',
 'GS','GS칼텍스','S-OIL','HD현대오일뱅크','SK이노베이션','한화솔루션','OCI홀딩스','씨에스윈드','LG화학','롯데케미칼','금호석유화학','효성첨단소재','코오롱인더'
]

KEY=[
 '수주','계약','공급','증설','투자','공장','생산중단','가동','감산','철수','매각','인수','합작','관세','반덤핑','통상',
 '가격','원가','마진','LME','구리','아연','니켈','전력망','변압기','HVDC','해저케이블','전력기기','해상풍력','풍력','태양광',
 'ESS','석유화학','구조조정','스페셜티','배터리소재','미국','중국','유럽','북미'
]

EXCLUSIVE_PATTERNS=(r'^\s*\[[^\]]*단독[^\]]*\]',r'^\s*\([^\)]*단독[^\)]*\)',r'(?:^|[^가-힣A-Za-z0-9])본지\s*(?:단독|취재(?:결과)?)',r'(?:^|[^가-힣A-Za-z0-9])단독(?:보도|취재|입수|확인|포착|인터뷰)(?=$|[^가-힣A-Za-z0-9])',r'(?:^|[^가-힣A-Za-z0-9])단독\s*[:：]')
STRATEGY_WORDS=('증설','투자','신규공장','공장','생산능력','생산중단','가동','감산','철수','매각','인수','합작','구조조정','수주','계약','공급','가격','원가','마진','관세','반덤핑','통상','해상풍력','HVDC','변압기','전력망','석유화학','스페셜티','배터리소재')
EVENT_WORDS=('인베스터데이','주주총회','설명회','세미나','포럼','엑스포','컨퍼런스','부스투어','기조연설','발표회')

def get(url,timeout=18):
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 AutoIndustryDesk/6.0','Accept':'application/rss+xml,application/xml,text/xml,*/*'})
    with urllib.request.urlopen(req,timeout=timeout) as r:return r.read()

def clean(s):
    s=html.unescape(s or '')
    s=re.sub(r'<script.*?</script>|<style.*?</style>|<[^>]+>',' ',s,flags=re.I|re.S)
    return re.sub(r'\s+',' ',s).strip()

def _company_in(name,text):
    # 'GS' must not match inside a longer Latin word such as 'KCGS'; a following
    # Korean character ('GS칼텍스', 'GS건설') still counts.
    if not re.search(r'[A-Za-z]',name[:1]+name[-1:]):return name in text
    pre=r'(?<![A-Za-z])' if re.match(r'[A-Za-z]',name[0]) else ''
    post=r'(?![A-Za-z])' if re.match(r'[A-Za-z]',name[-1]) else ''
    return re.search(pre+re.escape(name)+post,text) is not None

def company_list(text):return [c for c in COMPANIES if _company_in(c,text)]

def classify(title,desc):
    blob=(title+' '+desc).lower()
    exclusive=any(re.search(p,title,re.I) for p in EXCLUSIVE_PATTERNS)
    event=any(w in title for w in EVENT_WORDS)
    signal=sum(1 for k in KEY if k.lower() in blob)
    strategy=sum(1 for k in STRATEGY_WORDS if k.lower() in blob)
    concrete=bool(re.search(r'(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?:조원|억원|만원|달러|만대|천대|대|명|%|톤|MW|GW|GWh|MWh)',blob))
    priority=0
    if exclusive: priority+=60
    if concrete: priority+=15
    priority+=min(15,signal*2)
    priority+=min(10,strategy)
    if event: priority-=20
    return exclusive,event,signal,strategy,concrete,max(0,priority)

def parse_feed(category,query,provider='bing'):
    # 12-18: 구글 뉴스 RSS는 부르지 않는다(robots.txt) — 네이버 1순위·빙 대체(collect_naver_first)
    dedicated_exclusive=query.startswith("[단독]")
    terms=query_terms(query) if provider=='naver' else []
    try:
        root=ET.fromstring(naver_rss(query) if provider=='naver' else get(feed_url(provider,query)))
        if root.tag!="rss" or root.find("channel") is None:
            raise ValueError("rss_channel_missing")
    except Exception as exc:
        code=getattr(exc,"code",None)
        FEED_CHECKS.append({"category":category,"status":"failed","provider":provider,
                            "errorType":type(exc).__name__,
                            "httpStatus":code if type(code) is int else None,
                            "recentRows":None,"rejectedUndated":None,
                            "dedicatedExclusiveQuery":dedicated_exclusive})
        return []
    now=datetime.now(KST);out=[];rejected_undated=0;rejected_future=0;dated_older=0
    dated_valid=0
    for item in root.findall('./channel/item'):
        title=(item.findtext('title') or '').strip();link=item_link(provider,item.findtext('link'));pub=(item.findtext('pubDate') or '').strip();desc=clean(item.findtext('description') or '')
        source=item_source(item,provider)
        if not title or not link:continue
        # 네이버는 'A | B' 묶음을 다르게 읽을 수 있다 — 검색어 갈래가 제목·요약에 없는 기사는 버린다
        if provider=='naver' and not query_relevant(title,desc,terms):continue
        dt,date_status=inspect_rss_date(pub,now=now)
        if date_status=="outside_window":
            dated_older+=1
            dated_valid+=1
            continue
        if dt is None:
            rejected_undated+=1
            if date_status=="future":rejected_future+=1
            continue
        dated_valid+=1
        text=(title+' '+desc).lower(); keyhits=sum(1 for k in KEY if k.lower() in text)
        # Already-published [단독] stories can lack a list of transaction
        # keywords (e.g. ownership or governance facts). Preserve them ONLY
        # if the title itself explicitly names a tracked industrial entity.
        headline_exclusive=any(re.search(p,title,re.I) for p in EXCLUSIVE_PATTERNS)
        explicit_industry_exclusive=bool(headline_exclusive and
                                          tracked_industry_companies(title))
        if keyhits==0 and not explicit_industry_exclusive:continue
        exclusive,event,signal,strategy,concrete,priority=classify(title,desc)
        if event and not exclusive and signal<3:continue
        companies=company_list(title+' '+desc)
        out.append({'category':category,'title':title,'url':link,'published':dt.isoformat(),'sourceName':source or {'bing':'Bing News','naver':'Naver News'}.get(provider,'Google News'),'summary':desc[:900],'global':False,'companies':companies,'industrySource':True,'signalCount':keyhits,'exclusive':exclusive,'event':event,'strategySignalCount':strategy,'concreteNumber':concrete,'industryPriorityScore':priority})
    date_status=("checked_partial_dates" if rejected_undated and dated_valid else
                 "failed" if rejected_undated else
                 "checked_recent_rows" if out else "checked_no_relevant_recent")
    FEED_CHECKS.append({"category":category,"provider":provider,
        "status":date_status,
        "errorType":"InvalidPublishedDate" if rejected_undated else None,
        "recentRows":len(out) if date_status!="failed" else None,
        "rejectedUndated":rejected_undated,
        "rejectedFuture":rejected_future,
        "outsideWindowDatedRows":dated_older,
        "dedicatedExclusiveQuery":dedicated_exclusive})
    return out

def collect_naver_first(feeds,parse,checks):
    """(기사 목록, 검색처별 건수). 12-18 기자 결정: 검색어마다 네이버 뉴스 API 먼저, 실패하거나 최근 관련 기사가 NAVER_MIN_ROWS개도
    안 되면 그 검색어만 빙 뉴스 RSS로 다시 묻는다. 진단은 검색어마다 마지막으로 쓴 한 줄만(빙으로 넘기면 fallbackFrom='naver')."""
    items=[];used={"naver":0,"bing":0}
    for category,query in feeds:
        rows=parse(category,query,provider='naver')
        mine=checks.pop()
        if mine.get("status")!="failed" and (mine.get("recentRows") or 0)>=NAVER_MIN_ROWS:
            checks.append(mine);items.extend(rows);used["naver"]+=1
            continue
        other=parse(category,query,provider='bing')
        alt=checks.pop()
        naver_rows=mine.get("recentRows") if mine.get("status")!="failed" else -1
        if alt.get("status")!="failed" and (alt.get("recentRows") or 0)>=(naver_rows if naver_rows is not None else -1):
            checks.append({**alt,"fallbackFrom":"naver"});items.extend(other);used["bing"]+=1
        else:
            checks.append(mine);items.extend(rows);used["naver"]+=1
    return items,used

all_items,USED=collect_naver_first(FEEDS,parse_feed,FEED_CHECKS)
print(f"::notice title=industry-collect-providers::산업 뉴스 검색 {len(FEEDS)}개 — 네이버 {USED['naver']} · 빙 {USED['bing']} · 구글 끔(12-18 robots.txt)")
health=summarize_queries(FEED_CHECKS,len(FEEDS))
health["providers"]=USED
health["googleNews"]="off(12-18 robots.txt)"
if not health["allCoreFeedsHealthy"]:
    # 11-17: 핵심 검색 일부만 실패하면 실패한 범주를 적고 발행한다(과반 실패면 예전처럼 이전 자료 유지).
    # Dedicated recent scoop searches are additive; their isolated failure never blocks.
    ok,failed_core=publish_decision(FEED_CHECKS)
    if not ok:
        raise SystemExit("Core industrial RSS source failed; previously published industry data preserved. "+
                         "Failed categories: "+", ".join(failed_core))
    health["status"]="core_partial_published_failed_categories_unverified"
    health["publishedWithFailedCategories"]=failed_core
    print(f"::warning title=industry-collect-partial::산업 뉴스 핵심 검색 {len(failed_core)}개 실패({', '.join(failed_core)}) — 나머지로 발행, 실패 범주는 미확인")


seen=set();items=[]
for x in sorted(all_items,key=lambda z:(z['exclusive'],z['industryPriorityScore'],z['published']),reverse=True):
    sig=(x['sourceName'],normalize_title(x['title'],x['sourceName']))
    if sig in seen:continue
    seen.add(sig);items.append(x)

OUT.write_text(json.dumps({'generatedAt':datetime.now(KST).isoformat(),'count':len(items),'items':items,'sourceHealth':health},ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print(f'industry radar: {len(items)} items / exclusive {sum(1 for x in items if x["exclusive"])} / event-only filtered')
