import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import industry_official_hunt as h
import nhtsa_public_watch as n
class Sources(unittest.TestCase):
 def test_official_dart_deltas_and_missing_provider_are_distinct(self):
  out=h.build([("DART",{"generatedAt":"2026-10-13","investigations":[{"company":"현대제철","projects":[{"project":"신규 철강설비","originalUrls":["https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260316000000","https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260814000000"]}]}]},"investigations"),("CUSTOMS",{},"items")])
  self.assertEqual(out["feeds"][0]["status"],"ready")
  self.assertEqual(out["feeds"][1]["status"],"missing")
  self.assertIsNone(out["feeds"][1]["rows"])
  self.assertEqual(len(out["leads"]),1)
  self.assertEqual(out["confirmedScoops"],0)
 def test_same_period_dart_metric_is_distinct_from_real_output(self):
  rows=[("DART_METRIC",{"generatedAt":"2026-10-13","items":[
   {"company":"엘에스일렉트릭","rowIdentity":["부산","변압기"],
    "fromYear":2025,"toYear":2026,"priorValue":"228651","currentValue":"484052",
    "unit":"백만원","sourceUrls":["https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20250814001952",
                                    "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260814003088"]}]},"items")]
  doc=h.build(rows)
  self.assertEqual(doc["feeds"][0]["status"],"ready")
  self.assertIn("숫자",doc["leads"][0]["fact"])
  self.assertIn("실제 물량",doc["leads"][0]["verification"])
  self.assertEqual((doc["leads"][0]["table"],doc["leads"][0]["entity"]),("",""))   # 표 종류 없는 옛 줄
  rows[0][1]["items"][0].update(topic="productionActual",reportingEntity="LSELECTRIC")
  lead=h.build(rows)["leads"][0]
  self.assertEqual((lead["table"],lead["entity"]),("생산실적","LSELECTRIC"))
 def test_g2b_tender_requires_current_validated_provider_status(self):
  sample={"generatedAt":"2026-10-13T15:00:00+09:00",
          "notices":[{"title":"초고압 변압기 조달 공고","noticeId":"R26BK0012345","demandAgency":"한전",
                      "sourceUrl":"https://www.g2b.go.kr/"}],
          "checks":[{"status":"checked"},{"status":"checked"}]}
  missing=h.build([],g2b=sample,g2b_status={"status":"not_connected"})
  self.assertEqual(missing["feeds"][0]["status"],"not_connected")
  self.assertEqual(len(missing["leads"]),0)
  available=h.build([],g2b=sample,g2b_status={"status":"checked"})
  self.assertEqual(available["feeds"][0]["status"],"ready")
  self.assertIn("낙찰·계약",available["leads"][0]["fact"])
 def test_g2b_revisions_of_one_notice_are_one_lead(self):
  # 11-27 운영: 같은 공고 차수 000·001이 radar_clues 조달 칸에 두 줄
  n=lambda rev:{"title":"「전기차 충전인프라 해외시험인증 종합지원센터 건립(증축)공사」도급자 관급자재(PHC파일)","noticeId":"R26BK01858390","revision":rev,
                "demandAgency":"한국산업기술시험원","sourceUrl":f"https://www.g2b.go.kr/link/PNPE027_01/single/?bidPbancNo=R26BK01858390&bidPbancOrd={rev}"}
  sample={"generatedAt":"2026-11-27T22:00:00+09:00","notices":[n("000"),n("001"),{**n("000"),"noticeId":"R26BK01860684","title":"배수장 배전반 계측기 공사"}],
          "checks":[{"status":"checked"},{"status":"checked"}]}
  leads=h.build([],g2b=sample,g2b_status={"status":"checked"})["leads"]
  self.assertEqual([(l["headline"][:12],l["url"][-3:]) for l in leads],[("「전기차 충전인프라 해","001"),("배수장 배전반 계측기 ","000")])
 def test_nhtsa_public_us_recalls_not_scoops(self):
  def fake(url):
   return {"results":[{"NHTSACampaignNumber":"26V100000"}]} if "/recalls/" in url else {"results":[{"odiNumber":"12345678"}]}
  a=n.collect(fetch=fake)
  self.assertEqual(len(a["checks"]),8)
  self.assertFalse(a["scoopConfirmed"])
  self.assertTrue(all(x["alreadyPublic"] for x in a["records"]))
 def test_nhtsa_source_partial_errors(self):
  def fake(uri):
   if "complaints" in uri:raise OSError("offline")
   return {"results":[]}
  a=n.collect(fetch=fake)
  self.assertEqual(sum(x["status"]=="source_error" for x in a["checks"]),4)
 def test_partial_results_cannot_be_reported_as_complete(self):
  source={"generatedAt":"2026-10-13","records":[{"make":"Kia","model":"SORENTO","id":"26V123000","kind":"recalls","officialApi":"https://api.nhtsa.gov/recalls/recallsByVehicle"}],
          "checks":[{"status":"checked"},{"status":"source_error"}]}
  output=h.build([("NHTSA",source,"records")])
  self.assertEqual(output["feeds"][0]["status"],"partial")
  self.assertEqual(output["feeds"][0]["failedQueries"],1)
  self.assertEqual(output["feeds"][0]["checkedQueries"],1)
 def test_nhtsa_all_failure_does_not_overwrite(self):
  with self.assertRaises(ValueError):n.collect(fetch=lambda uri:(_ for _ in ()).throw(OSError("offline")))
if __name__=="__main__":unittest.main()
