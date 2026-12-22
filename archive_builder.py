import hashlib,json
from datetime import datetime,timedelta
from pathlib import Path
from scripts.press_coverage_index import update_from_news
from scripts.archive_shards import load_full_archive, write_split
RAW=Path('data.js').read_text(encoding='utf-8')
items=json.loads(RAW.split('=',1)[1].strip().rstrip(';'))
strong=['수주','계약','공급','증설','투자','공장','관세','리콜','화재','파업','임단협','배터리','자율주행','철수','매각','tariff','battery','recall','fire','investment','contract','autonomous']

def stable_id(x):
    if x.get('id'): return str(x['id'])
    return hashlib.sha1((str(x.get('url',''))+'|'+str(x.get('title',''))).encode('utf-8')).hexdigest()[:12]

for x in items:
    x['id']=stable_id(x)
    text=(x.get('title','')+' '+x.get('summary','')).lower()
    signal=sum(w.lower() in text for w in strong)
    if x.get('global'):
        company=set(x.get('companies') or [])
        domestic=[d for d in items if not d.get('global') and company.intersection(d.get('companies') or [])]
        if not domestic: score=92+min(5,signal)
        elif len(domestic)==1: score=78+min(5,signal)
        else: score=48+min(8,signal)
        reasons=['해외 주요 매체 신호','국내 동일 기업 관련 보도 공백' if not domestic else f'국내 관련 보도 {len(domestic)}건']
    else:
        spread=int(x.get('clusterCount') or 1)
        if x.get('exclusive'): score=25
        elif spread==1 and signal>=1: score=74+min(10,signal*2)
        elif spread==1: score=52
        else: score=max(20,55-spread*7+min(8,signal*2))
        reasons=['국내 단일 매체만 확인' if spread==1 else f'국내 확산 {spread}개 매체']
    x['pitchScore']=min(99,int(score)); x['pitchReasons']=reasons

# 12-22 월별 분할: archive.json(이번 달) + archive_shards.json 목록의 지난 달 파일을 합쳐 읽는다.
# 분할 파일이 없거나 sha256·건수가 다르면 멈춘다 — 일부만 읽고 덮어써 기록을 잃지 않게.
path=Path('archive.json')
try: archive=load_full_archive('.') if Path('archive_shards.json').exists() else (json.loads(path.read_text(encoding='utf-8')) if path.exists() else [])
except ValueError:
    if Path('archive_shards.json').exists(): raise
    archive=[]
byid={stable_id(x):x for x in archive}
for x in items:
    if x.get('exclusive') or x.get('pitchScore',0)>=70 or (x.get('global') and x.get('score',0)>=70):
        y=dict(x); y['archivedAt']=y.get('archivedAt') or datetime.now().astimezone().isoformat(); byid[stable_id(y)]=y
cut=datetime.now().astimezone()-timedelta(days=90)
out=[]
for x in byid.values():
    try: dt=datetime.fromisoformat(x.get('published','').replace('Z','+00:00'))
    except Exception: dt=datetime.now().astimezone()
    if dt>=cut: out.append(x)
out.sort(key=lambda x:x.get('published',''),reverse=True)
# This is a separate, lightweight 365-day NEGATIVE-evidence press index.
# Do not gate this by pitchScore, exclusive, publisher count or cluster size.
# If an earlier index is corrupt, abort rather than quietly erasing history.
press_coverage=update_from_news(items)
manifest=write_split('.',out,datetime.now().astimezone())
Path('data.json').write_text(json.dumps(items,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
Path('data.js').write_text('window.ITEMS = '+json.dumps(items,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
print(f'archive: {len(out)} items (this month {manifest["hotItemCount"]} + month files {len(manifest["coldShards"])}); pitch candidates: {sum(x.get("pitchScore",0)>=70 and not x.get("exclusive") for x in items)}')
print(f'press coverage metadata: {press_coverage["itemCount"]} records, new {press_coverage["newlyIndexedArticleCount"]}, undated {press_coverage["malformedOrUndatedInputCount"]}; no exclusive proof')
