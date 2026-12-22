"""Conservative public KONEPS bid notices; NO award/contract assertions.

PPS official API (data.go.kr dataset 15129394) requires explicit permission.
A response error, incomplete pagination, or missing key is NOT "zero tenders".
"""
from __future__ import annotations
import argparse,json,os,re,time
from datetime import datetime,timedelta,timezone
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.parse import unquote,urlencode,urlsplit
from urllib.request import Request,urlopen

KST=timezone(timedelta(hours=9))
BASE="https://apis.data.go.kr/1230000/ad/BidPublicInfoService"
OPERATIONS={"goods":"getBidPblancListInfoThng",
            "construction":"getBidPblancListInfoCnstwk"}
TECH={
 "transformer":("변압기","변전소","배전반"),
 # 12-18: 송전 전압(765·345·154kV)과 송전용 연선 — 한전 건설본부·발전사가 조달청에 맡긴 공고(탐침: 6일 17건, 「345kV 신장성S/S
 # 건설공사 전기용연동연선구매」)가 기술 낱말에 안 걸렸다. 한전 자체 전자조달(SRM) 공고는 조달청 API에 없다(전력데이터개방포털은 11월 말부터 중단).
 # 22.9kV(배전·건물 수전설비)는 넣지 않는다 — 시·군 전기공사마다 나온다.
 "grid":("초고압","송전선","HVDC","GIS","전력망","전력케이블","전선","765kV","345kV","154kV","연동연선","알루미늄연선","ACSR"),
 "storage":("ESS","BESS","에너지저장장치"),
 "energy":("원자력발전","원전","수소연료전지","풍력발전"),
 "mobility":("전기버스","전기차충전","전기차 충전"),
}
NOTICE=re.compile(r"^[A-Za-z0-9-]{7,35}$")
class ProviderError(ValueError):
 """A provider/gateway refusal with its own code. Never carries the key or URL."""
GATEWAY=re.compile(r"<(returnReasonCode|returnAuthMsg|errMsg|resultCode|resultMsg)>\s*([^<]{1,120})<")
def provider_message(text):
 found={}
 for tag,value in GATEWAY.findall(text or ""):
  found.setdefault(tag,value.strip())
 if not found:
  # With type=json the gateway refusal is JSON: {"OpenAPI_ServiceResponse":{"cmmMsgHeader":{...}}}
  try:
   header=((json.loads(text) or {}).get("OpenAPI_ServiceResponse") or {}).get("cmmMsgHeader") or {}
  except (ValueError,AttributeError,TypeError):
   header={}
  for tag in ("returnReasonCode","returnAuthMsg","errMsg"):
   if isinstance(header,dict) and header.get(tag):found[tag]=str(header[tag]).strip()[:120]
 if not found:return None
 code=found.get("returnReasonCode") or found.get("resultCode") or "?"
 msg=found.get("returnAuthMsg") or found.get("resultMsg") or found.get("errMsg") or ""
 return f"{code} {msg}".strip()
def body_shape(text):
 """비JSON 응답의 모양만(빈 응답·HTML 제목·XML 뿌리 태그·길이). 본문·주소·키는 남기지 않는다."""
 t=(text or "").strip()
 if not t:return "empty"
 m=re.search(r"<title[^>]*>\s*([^<]{1,60})",t,re.I)
 if m:
  title=re.sub(r"[^\w\s.:()-]","",m.group(1)).strip()[:40]
  if re.search(r"key|[A-Za-z0-9]{20,}",title,re.I):title="(제목 생략)"
  return f"HTML '{title}' {len(t)}B"
 m=re.match(r"(?:<\?xml[^>]*>\s*)?<([A-Za-z_][\w:.-]{0,40})",t)
 if m:return f"XML <{m.group(1)}> {len(t)}B"
 return f"text {len(t)}B"
def fetch(url):
 try:
  with urlopen(Request(url,headers={"Accept":"application/json","User-Agent":"official-industry-reporter/1.0"}),
               timeout=18) as r:
   raw=r.read(1_500_001)
 except HTTPError as e:
  body=e.read(4000).decode("utf-8","replace") if e.fp else ""
  raise ProviderError(f"HTTP {e.code} {provider_message(body) or ''}".strip()) from None
 if len(raw)>1_500_000:raise ValueError("Official response truncated")
 text=raw.decode("utf-8-sig","replace")
 try:
  payload=json.loads(text)
 except ValueError:
  # data.go.kr gateway refusals come back as XML even when type=json.
  raise ProviderError("gateway "+(provider_message(text) or f"non-JSON response ({body_shape(text)})")) from None
 if isinstance(payload,dict) and "OpenAPI_ServiceResponse" in payload:
  raise ProviderError("gateway "+(provider_message(text) or "refusal"))
 return payload
def unpack(body):
 if not isinstance(body,dict):raise ValueError("Missing provider body")
 rows=body.get("items")
 if isinstance(rows,dict):rows=rows.get("item")
 if isinstance(rows,dict):rows=[rows]
 if rows in (None,""):rows=[]
 if not isinstance(rows,list):raise ValueError("Unexpected provider items structure")
 try:total=int(body.get("totalCount",0))
 except (ValueError,TypeError):raise ValueError("Provider totalCount invalid")
 if total<0:raise ValueError("Provider totalCount negative")
 return rows,total
def parse_result(payload):
 if not isinstance(payload,dict):raise ValueError("Invalid provider response")
 resp=payload.get("response")
 if not isinstance(resp,dict):raise ValueError("Missing response")
 header=resp.get("header") or {}
 if str(header.get("resultCode")) not in ("00","000"):
  raise ProviderError(f"provider {header.get('resultCode')} {str(header.get('resultMsg') or '')[:120]}".strip())
 return unpack(resp.get("body"))
# 낱말 경계: 영문 약어는 대소문자 그대로 앞뒤에 영문자가 없을 때만, '전선'은 철도 노선·수전선로·전선관이 아닐 때만.
# 10-30 운영: 'GIST 공간구축공사'(GIS)·'Precession software'·'Wellness Care'(ess)·'경전선 강형도장'·'수전선로 맨홀 청소'(전선)가
# 23건 중 7건(나라장터 단서로 radar_clues 조달 칸에 올라감).
def _term(t):
 if re.fullmatch(r"[A-Za-z]+",t):return re.compile(rf"(?<![A-Za-z]){t}(?![A-Za-z])")
 # 11-27: '2026년 황전선변 소규모 산사태 복구사업'(순천 황전면 선변)의 '전선'이 전력망으로 잡혔다 — 지명 앞 글자 '황'도 막는다
 # 12-12 운영: 화천군 '마을 조성사업 한전선로 세대 인입공사'의 '한전+선로'도 전력망으로 잡혔다 — '한' 앞은 막되 회사명 '대한전선'은 둔다
 if t=="전선":return re.compile(r"(?<![경수배충황])(?<!(?<!대)한)전선(?!관)")
 # 12-12 운영: 한전KDN '원전사업처 휴게공간 바닥 타일…'·'원전사업처 북카페 환경개선공사'가 부서 이름 속 '원전'만으로 조달 칸 취재 단서에 올라갔다 —
 # 부서·조직 이름(원전사업처·원전사업본부·원전사업단·원전사업실)은 원전 사업 공고가 아니다. 다른 낱말(변압기 등)이 함께 맞으면 그대로
 if t=="원전":return re.compile(r"원전(?!사업(?:처|본부|단|실))")
 # 송전 전압: '345kV'·'345 kV'·'345KV' — 앞에 숫자·점이 붙은 '1345kV'·'22.9kV'는 아님
 m=re.fullmatch(r"(\d{3})kV",t)
 if m:return re.compile(rf"(?<![\d.]){m.group(1)}\s?[kK][vV](?![A-Za-z])")
 return re.compile(re.escape(t))
TECH_RX={name:[_term(t) for t in terms] for name,terms in TECH.items()}
def tags(title):
 val=str(title or "")
 return [name for name,rxs in TECH_RX.items() if any(rx.search(val) for rx in rxs)]
# 학교·교육청이 사는 배전반·충전기·실습 장비는 출입 업종 기사가 아니다(11-22 운영: 11-20 공고 16건 중 7건이 초·중·고·교육지원청 —
# '솔터초 전기용량증설 배전반', '참샘초 외 18교 전기차 충전시설', '한국기술부사관고 주상변압기 실습장치' — 가 radar_clues 조달 칸 '취재 단서'로 올라감).
SCHOOL=re.compile(r"교육청|교육지원청|학교|유치원|교육원")
SCHOOL_TITLE=re.compile(r"실습\s*장(?:치|비)|외\s*\d+\s*교\s")   # 제목의 '초·중·고' 낱자는 '최고·중고'에도 걸려 쓰지 않는다(발주처 칸으로 가른다)
def school_notice(title,row):
 agency=f"{row.get('dminsttNm') or ''} {row.get('ntceInsttNm') or ''}"
 return bool(SCHOOL.search(agency) or SCHOOL_TITLE.search(str(title or "")))
# 민간 충전사업자가 보조금 사업으로 낸 충전기 설치 공사도 출입 업종 기사가 아니다(11-27 운영: radar_clues 조달 칸 11건 중 4건이
# '26년 완속보조사업(1차)_안심3동행정복지센터 전기차충전시설 구축공사'처럼 수요기관 채비(주)·원익피앤이 같은 민간 회사). 전기차 충전 낱말만 맞고
# 수요기관이 회사(주식회사·(주)·㈜)일 때만 — 변압기·전력망 낱말이 함께 맞거나 공공기관이 사는 충전 인프라는 그대로
PRIVATE_DEMAND=re.compile(r"주식회사|\(주\)|㈜")
def private_charger(sectors,row):
 return sectors==["mobility"] and bool(PRIVATE_DEMAND.search(str(row.get("dminsttNm") or "")))
def official_link(value):
 if not isinstance(value,str):return None
 p=urlsplit(value)
 if p.scheme!="https" or not p.hostname:return None
 if p.hostname.lower() not in ("www.g2b.go.kr","g2b.go.kr","www.g2b.nara.go.kr","g2b.nara.go.kr"):
  return None
 return value[:450]

# 일일 공고가 많은 날은 이틀 창이 1,000건을 넘는다(10-27 물품 921건). 상한 20쪽(2,000건), 하루 1회 실행.
# 연결 오류(URLError·시간 초과·연결 끊김)만 한 번 다시: 10-30 공사 목록 1쪽이 URLError로 실패해 그날 상태가 source_error가 됐다.
# 응답이 온 거절(HTTP 4xx·게이트웨이 키·한도 거절·형식 오류)은 다시 부르지 않는다.
# 11-01: 게이트웨이가 코드 없는 비JSON(물품·공사 둘 다, 10-31 14:55)이나 04 HTTP_ERROR·05 SERVICE_TIMEOUT·HTTP 5xx를 주면
# 거절이 아니라 일시 장애로 보고 30초 뒤 한 번만 다시 부른다(굴뚝 측정 감시와 같은 기준). 키·한도 거절(20·22·30·31·32 등)은 그대로.
RETRY_WAIT=5
GATEWAY_WAIT=30
TRANSIENT=(URLError,TimeoutError,ConnectionError)
def transient_gateway(e):
 msg=str(e)
 return bool(re.match(r"gateway non-JSON response|gateway 0?[45]\b|HTTP 5\d\d",msg))
def call_once_more(get,url,sleep):
 try:
  return get(url)
 except ProviderError as e:
  if not transient_gateway(e):raise
  sleep(GATEWAY_WAIT)
  return get(url)
 except TRANSIENT as e:
  if isinstance(e,HTTPError):raise
  sleep(RETRY_WAIT)
  return get(url)
def query(kind,key,start,end,get=fetch,max_pages=20,per_page=100,sleep=time.sleep):
 if kind not in OPERATIONS or not key:raise ValueError("Provider kind/key missing")
 if not re.fullmatch(r"20\d{10}",start) or not re.fullmatch(r"20\d{10}",end) or end<start:
  raise ValueError("Invalid 12-digit period")
 if not 1<=max_pages<=20:raise ValueError("Excessive provider pagination")
 collected=[];pages=0;count=None
 for page in range(1,max_pages+1):
  params={"serviceKey":key,"pageNo":page,"numOfRows":per_page,
          "type":"json","inqryDiv":"1","inqryBgnDt":start,"inqryEndDt":end}
  url=BASE+"/"+OPERATIONS[kind]+"?"+urlencode(params)
  rows,total=parse_result(call_once_more(get,url,sleep))
  if count is not None and total!=count:
   raise ValueError("Official totalCount changed mid-pagination")
  count=total;pages=page
  collected.extend(rows)
  if len(collected)>=total:break
  if not rows:raise ValueError("Provider pagination ended prematurely")
 if len(collected)<count:raise ValueError("Official result truncated by pagination cap")
 data=[];skipped=0;private=0
 for row in collected:
  if not isinstance(row,dict):continue
  number=str(row.get("bidNtceNo") or "")
  title=str(row.get("bidNtceNm") or "").strip()
  if not NOTICE.fullmatch(number) or not title:continue
  sectors=tags(title)
  if not sectors:continue
  if school_notice(title,row):
   skipped+=1;continue
  if private_charger(sectors,row):
   private+=1;continue
  data.append({"noticeId":number,"revision":str(row.get("bidNtceOrd") or ""),
   "title":title[:230],"issueDate":str(row.get("bidNtceDt") or "")[:32],
   "issuingAgency":str(row.get("ntceInsttNm") or "")[:100],
   "demandAgency":str(row.get("dminsttNm") or "")[:100],
   "technologyTopics":sectors,"workType":kind,
   "sourceUrl":official_link(row.get("bidNtceDtlUrl") or row.get("bidNtceUrl")),
   "status":"public_tender_notice_not_award_or_contract",
   "namedSupplierVerified":False,"scoopConfirmed":False})
 return data,{"workType":kind,"status":"checked","total":count,
              "pages":pages,"matched":len(data),"skippedSchools":skipped,"skippedPrivateChargers":private}

# Fixed messages raised by this module (no key, no URL): safe to keep in the public status file.
SAFE_MESSAGES={"Official response truncated","Missing provider body","Unexpected provider items structure",
               "Provider totalCount invalid","Provider totalCount negative","Invalid provider response",
               "Missing response","Official totalCount changed mid-pagination","Provider pagination ended prematurely",
               "Official result truncated by pagination cap","Provider kind/key missing","Invalid 12-digit period",
               "Excessive provider pagination"}
class ProviderCallsFailed(ValueError):
 def __init__(self,checks):
  super().__init__("Provider calls failed; old complete snapshot must be preserved")
  self.checks=checks
# 12-17: 하루 1회(평일 09:35) 실행이 물품·공사 둘 다 URLError로 실패해 그날 입찰공고가 통째로 미확인이었다(조달청·법제처·에너지공단 등
# apis.data.go.kr가 12-12부터 불안정 — 부정당제재 #1930, 법령 #1936과 같은 방식). 연결 오류·일시 게이트웨이 장애로 실패한 업무 구분만
# 다른 구분을 다 물은 뒤 ROUNDS초 쉬고 다시 묻는다(작업 상한 16분 안). 거절(HTTP 4xx·키·한도·형식)은 다시 부르지 않는다
ROUNDS=(60,120)
# 12-22: 12-21·12-22 아침 실행이 물품·공사 모두 URLError(늦게 다시 묻기 2번까지)였는데 까닭이 안 남아 원인을 가를 수 없었다.
# 키가 든 주소가 새지 않게 원문 대신 정해진 낱말로만 남긴다.
REASON_MARKS=(("timed out","시간 초과"),("reset by peer","연결 끊김"),("remote end closed","응답 없이 끊김"),
              ("refused","연결 거부"),("name or service","주소 찾기 실패"),("temporary failure in name","주소 찾기 실패"),
              ("nodename nor servname","주소 찾기 실패"),("certificate","보안 연결 오류"),("ssl","보안 연결 오류"),
              ("unreachable","망 닿지 않음"))
def connection_reason(e):
 r=getattr(e,"reason",None) if isinstance(e,URLError) else e
 if isinstance(r,TimeoutError) or isinstance(e,TimeoutError):return "시간 초과"
 text=(type(r).__name__+" "+str(r)).lower()
 return next((why for mark,why in REASON_MARKS if mark in text),"기타")
def retryable(e):
 if isinstance(e,ProviderError):return transient_gateway(e)
 return isinstance(e,TRANSIENT) and not isinstance(e,HTTPError)
def build(key,get=fetch,now=None,previous=None,sleep=time.sleep):
 now=now or datetime.now(KST)
 # 창 끝을 '오늘 23:59'가 아니라 실행 5분 전으로: 넘기는 사이 새 공고가 붙어 totalCount가 바뀌는 일을 줄인다.
 end=(now-timedelta(minutes=5)).strftime("%Y%m%d%H%M")
 start=(now-timedelta(days=1)).strftime("%Y%m%d")+"0000"
 def attempt(kind):
  try:
   try:
    rows,check=query(kind,key,start,end,get=get,sleep=sleep)
   except ValueError as e:
    if str(e)!="Official totalCount changed mid-pagination":raise
    rows,check=query(kind,key,start,end,get=get,sleep=sleep)  # 한 번만 처음부터 다시
    check["restarted"]=True
   return rows,check,None
  except (OSError,TimeoutError,ValueError,TypeError) as e:
   check={"workType":kind,"status":"source_error","errorType":type(e).__name__}
   if isinstance(e,ProviderError):check["providerMessage"]=str(e)[:160]
   elif str(e) in SAFE_MESSAGES:check["errorMessage"]=str(e)
   if isinstance(e,TRANSIENT) and not isinstance(e,HTTPError):check["errorReason"]=connection_reason(e)
   return [],check,e
 results={kind:attempt(kind) for kind in OPERATIONS}
 for n,wait in enumerate(ROUNDS,1):
  again=[k for k,(_,_,e) in results.items() if e is not None and retryable(e)]
  if not again:break
  sleep(wait)
  for kind in again:
   rows,check,e=attempt(kind)
   check["laterRounds"]=n   # 늦게 다시 물은 횟수(이 번째에 성공했거나 여기까지 실패)
   results[kind]=(rows,check,e)
 checks=[results[k][1] for k in OPERATIONS]
 leads=[r for k in OPERATIONS for r in results[k][0]]
 if any(results[k][2] is not None for k in OPERATIONS):raise ProviderCallsFailed(checks)
 seen=set();unique=[]
 for row in leads:
  k=(row["noticeId"],row["revision"],row["workType"])
  if k in seen:continue
  seen.add(k)
  unique.append(row)
 old={(x.get("noticeId"),x.get("revision"),x.get("workType")) for x in
      (previous or {}).get("notices",[]) if isinstance(x,dict)}
 for row in unique:
  row["firstSeenInMonitor"]=(
      False if previous is None else
      (row["noticeId"],row["revision"],row["workType"]) not in old)
 return {"generatedAt":now.isoformat(timespec="seconds"),
         "from":start,"to":end,"source":"PPS official KONEPS tender notices",
         "checks":checks,"notices":unique[:180],
         "totalRelevant":len(unique),
         "newnessComparable":previous is not None,
         "confirmedAwards":0,"confirmedContracts":0,"confirmedScoops":0,
         "warning":"공고 공개/품명 일치만 확인. 낙찰·계약·국내 출입기업 공급·독점성 모두 미확인."}

def normalize_key(key):
 """data.go.kr shows an Encoding and a Decoding key. urlencode() encodes once,
 so an Encoding key (with %2B, %3D...) would be double-encoded: decode it first."""
 key=str(key or "").strip()
 if re.search(r"%[0-9A-Fa-f]{2}",key):return unquote(key),"url_encoded_input_decoded"
 return key,"decoded"
def resolve_key(env):
 """Return (key, secret name). Never the value in any output."""
 dedicated=str(env.get("G2B_API_KEY") or "").strip()
 if dedicated:return dedicated,"G2B_API_KEY"
 shared=str(env.get("DATA_GO_KR_SHARED_KEY") or "").strip()
 if shared:return shared,"CUSTOMS_API_KEY (shared data.go.kr account key)"
 return "",None
def failure_note(source):
 """Say what the failure actually was; a key-permission note only when the provider said so."""
 texts=[str(c.get("providerMessage") or "") for c in source.get("providerChecks") or []]+[str(source.get("providerMessage") or "")]
 if any(re.search(r"(^|\D)30(\D|$)|등록되지 않은|SERVICE_KEY|SERVICE ACCESS DENIED",t) for t in texts):
  return "조달청이 이 데이터셋 키를 거절함(활용 승인 전이거나 등록 안 된 키) — 0건이 아니라 미확인."
 names={"goods":"물품","construction":"공사","service":"용역","foreign":"외자"}
 why=[f"{names.get(c.get('workType'),c.get('workType'))} {c['errorReason']}" for c in source.get("providerChecks") or [] if c.get("errorReason")]
 if why:  # 12-22: 수집 상태 화면에서 바로 까닭이 보이게
  return f"조달청 연결 실패({'·'.join(why)}) — 이것만으로 키 권한 문제는 아님. 0건이 아니라 미확인."
 return "조달청 조회 실패(providerChecks의 errorType·errorMessage 참고) — 이것만으로 키 권한 문제는 아님. 0건이 아니라 미확인."
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--out",default="digests/g2b_tender_latest.json")
 p.add_argument("--status",default="digests/g2b_source_status_latest.json")
 args=p.parse_args()
 key,key_source=resolve_key(os.environ)
 key,key_form=normalize_key(key)
 prev=None
 out=Path(args.out);out.parent.mkdir(parents=True,exist_ok=True)
 try:
  if out.exists():prev=json.loads(out.read_text(encoding="utf-8"))
 except (ValueError,OSError):pass
 source={"generatedAt":datetime.now(KST).isoformat(timespec="seconds"),
         "status":"not_connected" if not key else "unverified",
         "source":"PPS KONEPS dataset 15129394",
         "keySource":key_source,
         "keyForm":key_form if key else None,
         "note":("이번 실행에 G2B_API_KEY·공공데이터포털 공용 키가 없음 — 0건이 아니라 미확인."
                 if not key else
                 "키는 있음 — 조달청 오류면 이 키의 데이터셋 활용 승인이 아직 안 된 것. 0건이 아니라 미확인.")}
 if key:
  try:
   report=build(key,previous=prev)
   temp=out.with_suffix(".json.tmp")
   temp.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
   temp.replace(out)
   source["status"]="checked";source["checkedKinds"]=len(report["checks"])
   # 12-12: radar_health 나라장터 입찰공고 줄에 영어 메모가 그대로 나왔다 — 기자가 읽는 메모는 한국어로
   source["note"]="조회 기간의 모든 업무 구분(물품·공사·용역 등)에 조달청이 답함 — 입찰공고는 낙찰·계약이 아님."
  except (ValueError,OSError,TimeoutError,TypeError) as e:
   source["status"]="source_error";source["errorType"]=type(e).__name__
   if isinstance(e,ProviderCallsFailed):source["providerChecks"]=e.checks
   elif isinstance(e,ProviderError):source["providerMessage"]=str(e)[:160]
   source["note"]=failure_note(source)
 path=Path(args.status);path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_suffix(".json.tmp")
 temp.write_text(json.dumps(source,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 temp.replace(path)
 print("KONEPS source",source["status"],"contract/award claims: none")
 if source["status"]=="source_error":raise SystemExit(1)
if __name__=="__main__":main()
