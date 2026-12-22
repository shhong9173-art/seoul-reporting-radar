import json,sys,unittest
def json_dump(x):return json.dumps(x,ensure_ascii=False)
from datetime import datetime,timedelta,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import g2b_tender_watch as p
NOW=datetime(2026,10,13,15,tzinfo=timezone(timedelta(hours=9)))
def make(title="초고압 변압기 장비 구매",total=1):
 return {"response":{"header":{"resultCode":"00"},
       "body":{"totalCount":total,"items":[{"bidNtceNo":"R26BK00123456",
          "bidNtceOrd":"000","bidNtceNm":title,"ntceInsttNm":"한국전력",
          "dminsttNm":"전력기관","bidNtceDtlUrl":"https://www.g2b.go.kr/"}]}}}
class Tender(unittest.TestCase):
 def test_key_resolution_prefers_dedicated_and_never_returns_value_as_source(self):
  self.assertEqual(p.resolve_key({"G2B_API_KEY":" a ","DATA_GO_KR_SHARED_KEY":"b"}),("a","G2B_API_KEY"))
  key,source=p.resolve_key({"G2B_API_KEY":"","DATA_GO_KR_SHARED_KEY":"shared-secret"})
  self.assertEqual(key,"shared-secret")
  self.assertNotIn("shared-secret",source)
  self.assertEqual(p.resolve_key({}),("",None))
 def test_encoding_key_is_decoded_once(self):
  self.assertEqual(p.normalize_key("abc%2Bdef%3D%3D"),("abc+def==","url_encoded_input_decoded"))
  self.assertEqual(p.normalize_key("abc+def=="),("abc+def==","decoded"))
 def test_gateway_xml_refusal_keeps_code_not_zero(self):
  xml=("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE ERROR</errMsg>"
       "<returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg>"
       "<returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
  self.assertEqual(p.provider_message(xml),"30 SERVICE_KEY_IS_NOT_REGISTERED_ERROR")
  def refused(url):raise p.ProviderError("gateway 30 SERVICE_KEY_IS_NOT_REGISTERED_ERROR")
  with self.assertRaises(p.ProviderCallsFailed) as ctx:
   p.build("k",get=refused,now=datetime(2026,10,26,9,tzinfo=timezone(timedelta(hours=9))))
  self.assertTrue(all(c["status"]=="source_error" for c in ctx.exception.checks))
  self.assertIn("SERVICE_KEY_IS_NOT_REGISTERED_ERROR",ctx.exception.checks[0]["providerMessage"])
  self.assertNotIn("serviceKey",json_dump(ctx.exception.checks))
 def test_json_gateway_refusal_keeps_code(self):
  body=json.dumps({"OpenAPI_ServiceResponse":{"cmmMsgHeader":{"errMsg":"SERVICE ERROR",
        "returnAuthMsg":"SERVICE_KEY_IS_NOT_REGISTERED_ERROR","returnReasonCode":"30"}}})
  self.assertEqual(p.provider_message(body),"30 SERVICE_KEY_IS_NOT_REGISTERED_ERROR")
 def test_provider_result_code_is_reported(self):
  with self.assertRaises(p.ProviderError) as ctx:
   p.parse_result({"response":{"header":{"resultCode":"12","resultMsg":"NO_OPENAPI_SERVICE_ERROR"}}})
  self.assertIn("12 NO_OPENAPI_SERVICE_ERROR",str(ctx.exception))
 def test_official_notice_is_not_award(self):
  out=p.build("fake-key",get=lambda u:make(),now=NOW)
  self.assertEqual(len(out["checks"]),2)
  self.assertEqual(out["confirmedAwards"],0)
  self.assertEqual(out["confirmedContracts"],0)
  self.assertEqual(out["confirmedScoops"],0)
  self.assertEqual(len(out["notices"]),2)
  self.assertTrue(all(not x["namedSupplierVerified"] for x in out["notices"]))
 def test_school_and_education_office_notices_are_skipped(self):
  # 11-22 운영: 11-20 공고 16건 중 7건이 초·중·고·교육지원청 배전반·충전기·실습 장비
  def one(title,dmin,ntce="조달청"):
   return {"response":{"header":{"resultCode":"00"},"body":{"totalCount":1,"items":[{"bidNtceNo":"R26BK01845530","bidNtceOrd":"000",
          "bidNtceNm":title,"ntceInsttNm":ntce,"dminsttNm":dmin,"bidNtceDtlUrl":"https://www.g2b.go.kr/"}]}}}
  q=lambda t,d,n="조달청":p.query("goods","fake","202611200000","202611202359",get=lambda _:one(t,d,n))
  rows,check=q("솔터초 전기용량증설 전기공사 관급자재(배전반) 구매","경기도교육청 경기도김포교육지원청")
  self.assertEqual((rows,check["skippedSchools"]),([],1))
  self.assertEqual(q("2026년 한국기술부사관고등학교 주상변압기 실습장치 및 소프트웨어 구매","전북특별자치도교육청 한국기술부사관고등학교")[0],[])
  self.assertEqual(q("참샘초 외 18교 전기차 충전시설 설치 전기공사 입찰공고","세종특별자치시교육청")[0],[])
  # 학교 아닌 발주처는 그대로(진도군 발전소 변압기·한전)
  self.assertEqual(len(q("서거차도발전소 노후변압기 교체공사 관급자재 구매","전남광주통합특별시 진도군")[0]),1)
  self.assertEqual(len(q("초고압 변압기 장비 구매","한국전력","한국전력")[0]),1)
  self.assertEqual(len(q("최고 효율 변압기 및 중고 배전반 교체","한국수자원공사")[0]),1)   # 제목의 '고 '·'중고'로는 빼지 않는다
 def test_private_charger_subsidy_notices_are_skipped(self):
  # 11-27 운영: 수요기관이 민간 충전사업자(채비(주)·주식회사 원익피앤이)인 완속보조사업 충전시설 공사
  def one(title,dmin,ntce="조달청"):
   return {"response":{"header":{"resultCode":"00"},"body":{"totalCount":1,"items":[{"bidNtceNo":"R26BK01861979","bidNtceOrd":"000",
          "bidNtceNm":title,"ntceInsttNm":ntce,"dminsttNm":dmin,"bidNtceDtlUrl":"https://www.g2b.go.kr/"}]}}}
  q=lambda t,d,n="조달청":p.query("construction","fake","202611270000","202611272359",get=lambda _:one(t,d,n))
  rows,check=q("26년 완속보조사업(1차)_안심3동행정복지센터 전기차충전시설 구축공사","채비(주)")
  self.assertEqual((rows,check["skippedPrivateChargers"]),([],1))
  self.assertEqual(q("26년 전기버스 충전 인프라 구축 공사_5차(재공고)","주식회사 원익피앤이")[0],[])
  # 공공기관이 사는 충전 인프라·변압기 낱말이 함께 맞는 공고는 그대로
  self.assertEqual(len(q("전기버스 충전 인프라 구축 공사","부산광역시")[0]),1)
  self.assertEqual(len(q("전기차 충전소 수전설비 변압기 구매","㈜한국전력기술")[0]),1)
  # 지명 속 '전선'(순천 황전면 선변)은 전력망이 아니다
  self.assertEqual(p.tags("2026년 황전선변 소규모 산사태 복구사업"),[])
  self.assertEqual(p.tags("창동신창시장 노후전선정비사업"),["grid"])
 def test_department_names_and_kepco_line_are_not_sector_words_12_12(self):
  # 12-12 운영: 부서 이름 속 '원전'·'한전+선로'가 조달 칸 취재 단서로 올라갔다
  self.assertEqual(p.tags("원전사업처 휴게공간 바닥 타일, 필름 및 블라인드 설치공사"),[])
  self.assertEqual(p.tags("원전사업처 북카페(휴게실, 회의실 등) 환경개선공사"),[])
  self.assertEqual(p.tags("접경지역 복합공동체 마을 조성사업 한전선로 세대 인입공사"),[])
  # 진짜 원전·전선 공고와 회사 이름 '대한전선'은 그대로
  self.assertEqual(p.tags("신한울 원전 3,4호기 주기기 운송"),["energy"])
  self.assertEqual(p.tags("원전사업 해외 시험설비 구축"),["energy"])
  self.assertEqual(p.tags("원전사업처 154kV 변압기 교체"),["transformer","grid"])   # 12-18: 송전 전압도 전력망
  self.assertEqual(p.tags("대한전선 지중 전력케이블 구매"),["grid"])
  self.assertEqual(p.tags("노후전선 교체공사"),["grid"])
 def test_no_results_are_valid_only_with_provider_zero(self):
  rows,checked=p.query("goods","fake","202610130000","202610132359",get=lambda _:{"response":{"header":{"resultCode":"00"},"body":{"items":[],"totalCount":0}}})
  self.assertEqual(rows,[])
  self.assertEqual(checked["total"],0)
 def test_no_results_when_positive_total_must_fail(self):
  with self.assertRaises(ValueError):
   p.query("goods","fake","202610130000","202610132359",
           get=lambda _:{"response":{"header":{"resultCode":"00"},"body":{"items":[],"totalCount":5}}})
 def test_page_cap_fail_closed(self):
  with self.assertRaisesRegex(ValueError,"truncated"):
   p.query("goods","fake","202610130000","202610132359",get=lambda _:make(total=200),max_pages=1)
 def test_permission_denied_is_not_zero(self):
  with self.assertRaises(ValueError):
   p.parse_result({"response":{"header":{"resultCode":"20"},"body":{"items":[],"totalCount":0}}})
 def test_word_boundaries_from_operations(self):
  # 10-30 운영 제목: 부분 문자열로 걸린 것
  for t in ["GIST 기술창업활성화사업 공간구축공사(전기)","STEMx OIM & Precession software license",
            "앵커사업단 ULB+센터 전략산업 인센티브 과제 Wellness Care Park Lab 환경개선 (긴급공사)",
            "경전선 원창-벌교간 벌교천교 외 1개소 강형도장 공사","2026년 1, 2호선 수전선로 맨홀 청소 및 보수공사(오수처리장비 보유)"]:
   self.assertEqual(p.tags(t),[],t)
  # 제대로 걸리는 것
  self.assertEqual(p.tags("BESS 극한환경 복합시험 챔버 구매"),["storage"])
  self.assertEqual(p.tags("횡간도 자가발전시설 ESS 축전지 구매설치"),["storage"])
  self.assertEqual(p.tags("2026년 전력케이블 22.9kV TR CNCE-W 325SQ 예비품 구매"),["grid"])
  self.assertEqual(p.tags("345kV GIS 교체공사"),["grid"])
  self.assertEqual(p.tags("지중 전선 구매(22.9kV)"),["grid"])
 def test_irrelevant_and_spurious_urls(self):
  self.assertEqual(p.tags("회사 사무용 의자"),[])
  # 12-18: 한전 건설본부가 조달청에 맡긴 송전 자재(탐침 6일 17건 중) — 송전 전압·연선. 22.9kV 건물 수전설비는 아님
  self.assertEqual(p.tags("345kV 신장성S/S 건설공사 전기용연동연선구매"),["grid"])
  self.assertEqual(p.tags("154 KV 송변전 자재 구매"),["grid"])
  self.assertEqual(p.tags("강심알루미늄연선(ACSR) 410SQ 구매"),["grid"])
  self.assertEqual(p.tags("○○초 22.9kV 수전설비 교체"),[])
  self.assertEqual(p.tags("1345kVA 발전기 구매"),[])
  self.assertIn("grid",p.tags("HVDC 송전선 건설"))
  self.assertIsNone(p.official_link("https://example.com/tender"))
 def test_partial_provider_failure_not_publishable(self):
  def fake(uri):
   if "Cnstwk" in uri:raise OSError("provider failure")
   return make()
  with self.assertRaises(ValueError):p.build("fake-key",get=fake,now=NOW,sleep=lambda s:None)
 def test_connection_reason_is_a_fixed_word_not_the_raw_message_12_22(self):
  # 12-22: 물품·공사 모두 URLError로만 남아 까닭을 못 갈랐다 — 정해진 낱말로만(키 든 주소가 새지 않게)
  import socket,ssl
  from urllib.error import URLError
  self.assertEqual(p.connection_reason(URLError(ConnectionResetError(104,"Connection reset by peer"))),"연결 끊김")
  self.assertEqual(p.connection_reason(URLError(socket.gaierror(-2,"Name or service not known"))),"주소 찾기 실패")
  self.assertEqual(p.connection_reason(URLError(ssl.SSLError(1,"[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"))),"보안 연결 오류")
  self.assertEqual(p.connection_reason(URLError(socket.timeout("timed out"))),"시간 초과")
  self.assertEqual(p.connection_reason(URLError("https://apis.data.go.kr/x?serviceKey=SECRET odd")),"기타")
  def reset(uri):
   raise URLError(ConnectionResetError(104,"Connection reset by peer"))
  with self.assertRaises(p.ProviderCallsFailed) as ctx:p.build("fake-key",get=reset,now=NOW,sleep=lambda s:None)
  self.assertEqual({c["errorReason"] for c in ctx.exception.checks},{"연결 끊김"})
  self.assertNotIn("SECRET",str(ctx.exception.checks))
  note=p.failure_note({"providerChecks":ctx.exception.checks})
  self.assertTrue(note.startswith("조달청 연결 실패(물품 연결 끊김·공사 연결 끊김)"),note)
  self.assertIn("errorType·errorMessage",p.failure_note({"providerChecks":[{"workType":"goods","errorType":"ValueError"}]}))
 def test_connection_error_is_retried_once_but_a_refusal_is_not(self):
  # 10-30 운영: 공사 목록이 URLError로 한 번 실패해 그날 상태 source_error
  from urllib.error import URLError
  calls=[];waits=[]
  def flaky(uri):
   calls.append(uri)
   if "Cnstwk" in uri and sum("Cnstwk" in c for c in calls)==1:raise URLError("timed out")
   return make()
  out=p.build("fake-key",get=flaky,now=NOW,sleep=waits.append)
  self.assertEqual([c["status"] for c in out["checks"]],["checked","checked"])
  self.assertEqual(waits,[p.RETRY_WAIT])
  def down(uri):
   if "Cnstwk" in uri:raise URLError("timed out")
   return make()
  with self.assertRaises(p.ProviderCallsFailed) as ctx:p.build("fake-key",get=down,now=NOW,sleep=lambda s:None)
  self.assertEqual(ctx.exception.checks[-1]["errorType"],"URLError")
  self.assertEqual(ctx.exception.checks[-1]["errorReason"],"시간 초과")
  refusals=[]
  def refused(uri):
   refusals.append(uri);raise p.ProviderError("HTTP 403")
  with self.assertRaises(p.ProviderCallsFailed):p.build("fake-key",get=refused,now=NOW,sleep=lambda s:None)
  self.assertEqual(len(refusals),2)  # 물품·공사 한 번씩만(거절은 다시 부르지 않음)
 def test_gateway_hiccup_is_retried_once_after_30s_but_key_refusal_is_not(self):
  # 11-01: 10-31 14:55 물품·공사 둘 다 'gateway non-JSON response' — 다음 실행(10-30 16:08 등)엔 정상인 일시 장애
  calls=[];waits=[]
  def hiccup(uri):
   calls.append(uri)
   if sum("Cnstwk" in c for c in calls)==1 and "Cnstwk" in uri:raise p.ProviderError("gateway non-JSON response (HTML 'Service Unavailable' 512B)")
   return make()
  out=p.build("fake-key",get=hiccup,now=NOW,sleep=waits.append)
  self.assertEqual([c["status"] for c in out["checks"]],["checked","checked"])
  self.assertEqual(waits,[p.GATEWAY_WAIT])
  for msg in ("gateway 05 SERVICE_TIMEOUT","HTTP 503"):
   self.assertTrue(p.transient_gateway(p.ProviderError(msg)))
  for msg in ("gateway 22 LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR","gateway 30 SERVICE_KEY_IS_NOT_REGISTERED_ERROR","HTTP 403"):
   self.assertFalse(p.transient_gateway(p.ProviderError(msg)))
 def test_both_kinds_down_are_asked_again_later_12_17(self):
  # 12-17 09:33 운영: 물품·공사 둘 다 URLError(apis.data.go.kr 불안정) — 하루 1회라 그날 통째로 미확인이었다
  from urllib.error import URLError
  state={"down":True};calls=[];waits=[]
  def flaky(uri):
   calls.append(uri)
   if state["down"]:raise URLError("closed")
   return make()
  def sleep(s):
   waits.append(s)
   if s==p.ROUNDS[0]:state["down"]=False   # 1분 뒤 다시 열림
  out=p.build("fake-key",get=flaky,now=NOW,sleep=sleep)
  self.assertEqual([(c["status"],c.get("laterRounds")) for c in out["checks"]],[("checked",1),("checked",1)])
  self.assertEqual(waits,[p.RETRY_WAIT,p.RETRY_WAIT,p.ROUNDS[0]])
  self.assertEqual(len(calls),6)        # 구분마다 처음 2번(곧바로 한 번 더 포함) + 늦게 1번
  # 끝까지 안 열리면 두 번(1분·2분 뒤)까지만 묻고 실패
  waits2=[]
  def down(uri):raise URLError("closed")
  with self.assertRaises(p.ProviderCallsFailed) as ctx:p.build("fake-key",get=down,now=NOW,sleep=waits2.append)
  self.assertEqual([c.get("laterRounds") for c in ctx.exception.checks],[2,2])
  self.assertEqual([w for w in waits2 if w>=60],list(p.ROUNDS))
  # 한도·키 거절은 늦게도 다시 부르지 않는다
  n=[]
  def limited(uri):
   n.append(uri);raise p.ProviderError("gateway 22 LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR")
  with self.assertRaises(p.ProviderCallsFailed) as ctx:p.build("fake-key",get=limited,now=NOW,sleep=lambda s:None)
  self.assertEqual((len(n),[c.get("laterRounds") for c in ctx.exception.checks]),(2,[None,None]))
 def test_non_json_body_shape_has_no_url_or_key(self):
  self.assertEqual(p.body_shape(""),"empty")
  self.assertEqual(p.body_shape("<html><head><title>Service Unavailable</title></head><body>x</body></html>")[:27],"HTML 'Service Unavailable' ")
  self.assertTrue(p.body_shape("<?xml version='1.0'?><OpenAPI_ServiceResponse>").startswith("XML <OpenAPI_ServiceResponse>"))
  self.assertNotIn("abc",p.body_shape("<title>serviceKey=abc</title>"))
  self.assertEqual(p.body_shape("plain serviceKey=abc"),"text 20B")   # 본문 글자는 남기지 않는다
 def test_window_ends_before_run_time_not_midnight(self):
  seen=[]
  def fake(uri):
   seen.append(uri);return make()
  out=p.build("fake-key",get=fake,now=NOW)
  self.assertEqual(out["to"],"202610131455")
  self.assertIn("inqryEndDt=202610131455",seen[0])
 def test_total_changing_mid_pagination_restarts_once(self):
  calls={"n":0}
  def fake(uri):
   calls["n"]+=1
   if "Cnstwk" in uri:return make()
   # 1차: 1쪽 total 150 → 2쪽 total 151(새 공고) → 처음부터 다시: 150, 150
   totals=[150,151,150,150]
   total=totals[min(calls["n"]-1,3)]
   return make(total=total) if calls["n"] in (1,3) else {"response":{"header":{"resultCode":"00"},"body":{"totalCount":total,"items":[
     {"bidNtceNo":f"R26BK00{i:06d}","bidNtceOrd":"000","bidNtceNm":"사무용품","bidNtceDtlUrl":"https://www.g2b.go.kr/"} for i in range(149)]}}}
  out=p.build("fake-key",get=fake,now=NOW)
  goods=[c for c in out["checks"] if c["workType"]=="goods"][0]
  self.assertTrue(goods["restarted"])
  self.assertEqual(goods["total"],150)
 def test_more_than_1000_rows_fit_in_20_pages(self):
  page={"response":{"header":{"resultCode":"00"},"body":{"totalCount":1500,"items":[
    {"bidNtceNo":f"R26BK00{i:06d}","bidNtceOrd":"000","bidNtceNm":"사무용품"} for i in range(100)]}}}
  rows,check=p.query("goods","fake","202610130000","202610131455",get=lambda _:page)
  self.assertEqual(check["pages"],15)
 def test_failure_records_fixed_message_and_honest_note(self):
  def fake(uri):
   return {"response":{"header":{"resultCode":"00"},"body":{"totalCount":5000,"items":[
     {"bidNtceNo":f"R26BK00{i:06d}","bidNtceOrd":"000","bidNtceNm":"사무용품"} for i in range(100)]}}}
  with self.assertRaises(p.ProviderCallsFailed) as ctx:p.build("fake-key",get=fake,now=NOW)
  checks=ctx.exception.checks
  self.assertEqual(checks[0]["errorMessage"],"Official result truncated by pagination cap")
  note=p.failure_note({"providerChecks":checks})
  self.assertIn("키 권한 문제는 아님",note)
  self.assertIn("키를 거절함",p.failure_note({"providerChecks":[{"providerMessage":"HTTP 403 30 등록되지 않은 서비스키"}]}))
 def test_success_status_does_not_carry_failure_note(self):
  import os,tempfile
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as d:
   out=os.path.join(d,"t.json");st=os.path.join(d,"s.json")
   with patch.dict(os.environ,{"G2B_API_KEY":"fake-key"}),patch.object(p,"build",lambda key,previous=None:{"checks":[{},{}]}),\
        patch.object(sys,"argv",["x","--out",out,"--status",st]):
    p.main()
   status=json.loads(Path(st).read_text(encoding="utf-8"))
  self.assertEqual(status["status"],"checked")
  self.assertNotIn("승인",status["note"])
  # 12-12: radar_health에 그대로 나가는 메모 — 영어가 아니라 한국어, 낙찰·계약 아님을 밝힌다
  self.assertNotRegex(status["note"],r"[A-Za-z]{4,}")
  self.assertIn("낙찰·계약이 아님",status["note"])
if __name__=="__main__":unittest.main()
