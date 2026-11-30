"""Detailed official HS6 exports context, separate from broad HS4 dashboard.

Each code is a six-digit internationally defined product GROUP, not a company,
contract, a specific transformer specification or a confirmed price rise.
"""
from __future__ import annotations
import argparse,json,os
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
import customs
from customs_watch import aggregate,fetch_category,last_complete_month
from trade_trends import compare_years
KST=timezone(timedelta(hours=9))
CODES={
 "850421":"액체절연 변압기(650kVA 이하)",
 "850422":"액체절연 변압기(650~1만kVA)",
 "850423":"액체절연 변압기(1만kVA 초과)",
 "850434":"기타 변압기(500kVA 초과)",
 "854460":"1,000V 초과 전기 도체(HS6)",
 "870380":"전기 구동 승용자동차(HS6)",
 # 12-01: 월별 값과 '관측 구간 최대' 신호(radar_stats)용으로 출입 품목을 더함 — 기자가 쓴 '고압 전선(HS 854460) 10월 수출 월간 최대'(11-26 패키지) 꼴
 "853720":"1,000V 초과 배전·제어반(GIS 등)",
 "850440":"정지형 변환기(인버터·충전기 등)",
 "870340":"하이브리드 승용차(플러그인 제외)",
 "401110":"승용차용 신품 공기타이어",
 "790111":"아연괴(순도 99.99% 이상)",
 "740311":"정제구리 음극(캐소드)",
 "721049":"아연도금 평판압연 강재(600mm 이상)",
 "720851":"열연 후판(두께 10mm 초과, 코일 아닌 것)",
 "721633":"H형강(열간, 높이 80mm 이상)",
 "390120":"고밀도 폴리에틸렌(비중 0.94 이상)",
 "290243":"파라자일렌",
 "271019":"경유·중질유 등 석유제품",
}
# 미국향 수출을 따로 보는 품목(전력기기·전선 — 기자 기사 '고압 전선 10월 수출 … 미국향 116%↑' 꼴, 12-01)
US_WATCH={"850422","850423","850434","854460","853720"}
# 수입 급증이 기사거리인 품목(중국산 철강재 등 — 반덤핑·세이프가드 맥락) — 중국산 수입은 따로(byCountry.CN, 12-01)
WATCH_IMPORT={"720851","721633","721049","390120"}
TEAMS={"85":"전력·에너지","87":"자동차","40":"자동차","79":"철강·비철","74":"철강·비철","72":"철강·비철","39":"화학·소재","29":"화학·소재","27":"화학·소재"}
COUNTRIES={"":"전체국가","US":"미국","CN":"중국"}
SOURCE="https://apis.data.go.kr/1220000/nitemtrade/getNitemtradeList"

def fetch_country(key,code,start,end,country,fetch=customs.fetch):
    items=[]
    for begin,finish in customs.chunks(start,end):
        chunk=fetch(key,code,begin,finish,country)
        if not isinstance(chunk,list):
            raise ValueError("관세청 XML item 파싱 결과가 목록 아님")
        items.extend(chunk)
    return aggregate(items,start,end)


def monthly_of(months):
    return {m:{"exportUsd":str(v.get("수출금액(달러)",0)),"exportKg":str(v.get("수출중량(kg)",0)),
               "importUsd":str(v.get("수입금액(달러)",0)),"importKg":str(v.get("수입중량(kg)",0))} for m,v in sorted(months.items())}


def verify_dataset(key,start,end,year,fetch=customs.fetch,sleep=None):
    import time
    sleep=sleep or time.sleep
    if not key:raise ValueError("CUSTOMS_API_KEY missing")
    data=[]
    failed=[]
    for code,label in CODES.items():
        # Split into 12-month windows. The official API's 6-digit code may
        # itself represent several finer national subheadings.
        # 12-01: 품목 하나가 실패해도 나머지는 남긴다(전에는 하나만 실패해도 전체 결과를 버렸다) — 실패한 품목은 failed에 적어 미확인으로
        # 12-01 첫 실행: 18개 중 2개(853720·390120)가 RuntimeError(HTTP·네트워크 또는 API 오류 코드) — 일시 오류는 잠깐 쉬고 한 번만 다시
        exc=None
        for attempt in (1,2):
            try:
                months=fetch_category(key,code,start,end,fetch=fetch)
                comparison=compare_years(months,target_year=year)
                if not comparison.get("totals"):raise ValueError("Missing comparable period HS6 "+code)
                exc=None
                break
            except RuntimeError as e:
                exc=e
                if attempt==1:sleep(3)
            except (ValueError,OSError,TimeoutError) as e:
                exc=e
                break
        if exc is not None:
            failed.append({"hs6":code,"label":label,"errorType":type(exc).__name__})
            continue
        by_country={}
        for cc,watch in (("US",US_WATCH),("CN",WATCH_IMPORT)):
            if code not in watch:
                continue
            try:
                by_country[cc]={"monthly":monthly_of(fetch_country(key,code,start,end,cc,fetch=fetch))}
            except (RuntimeError,ValueError,OSError,TimeoutError) as e:
                by_country[cc]={"errorType":type(e).__name__}   # 그 나라만 미확인 — 전체 값은 그대로
        data.append({"hs6":code,"label":label,"country":"ALL","team":TEAMS.get(code[:2],"그 외"),
          "watchImport":code in WATCH_IMPORT,
          "observedMonths":sorted(months),"comparison":comparison,"monthly":monthly_of(months),
          **({"byCountry":by_country} if by_country else {}),
          "sourceUrl":SOURCE,
          "claimScope":"공식 국가 전체 HS6 수출입. 기업별 수출·해당 사업 납품/기술별 가격이 아님"})
    if not data:
        raise ValueError("HS6 all codes failed")
    return {"generatedAt":datetime.now(KST).isoformat(timespec="seconds"),
       "periodStart":start,"periodEnd":end,"year":year,
       "status":"verified_hs6_country_trade_only",
       "items":data,"failed":failed,"confirmedScoops":0,
       "notes":"관세청 현행 코드/세분 HSK 10단위 분류표 대조 필요. 중량(kg) 기반 단가는 품목 믹스에 따라 달라짐"}

def source_health(*,at,attempted,success,error=None):
    """Explicit source status; never publish stale data as a current observation."""
    if success and error is not None:
        raise ValueError("successful_request_must_not_have_error")
    if not success and attempted and not isinstance(error,BaseException):
        raise ValueError("failed_request_must_report_error_type")
    return {
       "generatedAt":at.isoformat(timespec="seconds"),
       "status":("official_hs6_checked" if success else
                 "official_hs6_request_failed" if attempted else
                 "official_hs6_key_missing"),
       "officialProvider":SOURCE,"requestAttempted":attempted,
       "newSnapshotVerified":success,
       "upstreamErrorType":type(error).__name__ if error else None,
       "sourceComplete":success,
       "zeroRowsProvesNoTrade":False,
       "oldValidatedSnapshotRetained":not success,
       "confirmedScoops":0,
       "warning":"HS6 국가 전체 품목군 자료이며 기업별 수출이 아님. 장애 시 기존 정상 스냅샷은 오래된 참고자료로만 보존하고 이번 실행 값으로 재사용 금지.",
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",default="digests/customs_hs6_latest.json")
    p.add_argument("--health",default="digests/customs_hs6_source_health_latest.json")
    a=p.parse_args()
    key=os.getenv("CUSTOMS_API_KEY","").strip()
    now=datetime.now(KST)
    data=None
    attempted=bool(key)
    error=None
    if attempted:
        try:
            year=now.year
            start=f"{year-2}01"
            end=last_complete_month(now)
            data=verify_dataset(key,start,end,year)
        except (RuntimeError,ValueError,OSError,TimeoutError) as exc:
            error=exc
    health=source_health(at=now,attempted=attempted,
                         success=data is not None,error=error)
    status_path=Path(a.health)
    status_path.parent.mkdir(parents=True,exist_ok=True)
    temp=status_path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(health,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(status_path)
    if data is None:
        # Do not leak provider URLs, keys or raw exception messages.
        print("HS6 official source unavailable:",health["status"],
              health["upstreamErrorType"] or "NotAttempted",
              "; previous trade evidence retained, freshness unverified")
        # Keep failing the workflow step so monitoring sees real outages.
        if attempted:
            raise SystemExit(1)
        return
    path=Path(a.out)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(path)
    print("HS6 official category groups",len(data["items"]),
          "source status current, no firm-specific verification")


if __name__=="__main__":
    main()
