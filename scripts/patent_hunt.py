"""KIPRISPlus official patent-publication reporting hunt.

Requires separately authorized KIPRISPlus 'Patent/Utility Publication' Open API
ServiceKey. No invented discoveries if access unavailable. Patent publication is
NOT a product launch, registration, approval, or proof of a scoop.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from kipris_source_budget import SourceRequestMeter, SourceRequestBudgetExhausted
from kipris_account_ledger import KiprisAccountLedger
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from http.client import IncompleteRead
try:  # 12-18 기자 결정(robots.txt가 막는 원천 정리 ③): 구글 뉴스 RSS 대신 빙 뉴스 RSS — 응답은 구글 꼴로 바꿔 아래 해석 그대로
    from scripts.news_rss_provider import bing_as_google_rss, news_search_url, public_article_url
except ImportError:  # scripts/ 안에서 직접 돌 때
    from news_rss_provider import bing_as_google_rss, news_search_url, public_article_url

KST=timezone(timedelta(hours=9))
# Public KIPRISPlus REST documentation: getAdvancedSearch / applicant / openDate.
BASE="https://plus.kipris.or.kr/kipo-api/kipi/patUtiModInfoSearchSevice/getAdvancedSearch"
LANDING="https://plus.kipris.or.kr/eng/data/service/DBII_000000000000001/view.do?menuNo=300100&subTab=SC001"
LIMIT=100
MAX_PAGES=4
# Explicit Korean corporate names, not labels shortened to "현대", "LS", "포스코".
APPLICANTS={
 "현대자동차":("현대자동차주식회사","현대자동차 주식회사"),
 "기아":("기아주식회사","기아 주식회사"),
 "현대모비스":("현대모비스주식회사","현대모비스 주식회사"),
 "현대위아":("현대위아주식회사","현대위아 주식회사"),
 "HL만도":("주식회사에이치엘만도","주식회사 에이치엘만도"),
 "한국타이어앤테크놀로지":("한국타이어앤테크놀로지주식회사","한국타이어앤테크놀로지 주식회사"),
 "넥센타이어":("넥센타이어주식회사","넥센타이어 주식회사"),
 "금호타이어":("금호타이어주식회사","금호타이어 주식회사"),
 "현대제철":("현대제철주식회사","현대제철 주식회사"),
 "포스코":("주식회사포스코","주식회사 포스코"),
 "포스코홀딩스":("주식회사포스코홀딩스","주식회사 포스코홀딩스"),
 "동국제강":("동국제강주식회사","동국제강 주식회사"),
 "세아제강":("주식회사세아제강","주식회사 세아제강"),
 "고려아연":("고려아연주식회사","고려아연 주식회사"),
 "영풍":("주식회사영풍","주식회사 영풍"),
 "HD현대일렉트릭":("에이치디현대일렉트릭주식회사","에이치디현대일렉트릭 주식회사"),
 "LS일렉트릭":("엘에스일렉트릭주식회사","엘에스일렉트릭 주식회사"),
 "효성중공업":("효성중공업주식회사","효성중공업 주식회사"),
 "일진전기":("일진전기주식회사","일진전기 주식회사"),
 "대한전선":("대한전선주식회사","대한전선 주식회사"),
 "LS전선":("엘에스전선주식회사","엘에스전선 주식회사"),
 "두산에너빌리티":("두산에너빌리티주식회사","두산에너빌리티 주식회사"),
 "한화솔루션":("한화솔루션주식회사","한화솔루션 주식회사"),
 "OCI":("오씨아이주식회사","오씨아이 주식회사"),
}
# 11-09: 출입처지만 매일 묻지 않는 곳 — 월요일에만 한 번(--weekly), 직전 주 묶음 결과 다음 날짜(겹침 2일)부터.
# LG화학 등 석유화학·정유는 11-01 출입처가 됐지만 출원량이 커서 매일 넣으면 실행당 28회·월 650회 한도를 넘는다(그래서 빠져 있었다).
# 이름은 상표 감시(data/trademark_watch.json)에서 KIPRIS로 확인한 특허고객 법인명과 같다. KG스틸·동국씨엠·LS MnM·DL케미칼·태광산업은
# 첫 실행(rawTotal 대 matched)으로 확인한다 — 0이 이어지면 법인명을 다시 본다.
WEEKLY_APPLICANTS={
 "LG화학":("주식회사엘지화학","주식회사 엘지화학"),
 "롯데케미칼":("롯데케미칼주식회사","롯데케미칼 주식회사"),
 "금호석유화학":("금호석유화학주식회사","금호석유화학 주식회사"),
 "S-OIL":("에쓰대시오일주식회사","에쓰대시오일 주식회사"),
 "SK이노베이션":("에스케이이노베이션주식회사","에스케이이노베이션 주식회사"),
 "HD현대오일뱅크":("에이치디현대오일뱅크주식회사","에이치디현대오일뱅크 주식회사"),
 "GS칼텍스":("지에스칼텍스주식회사","지에스칼텍스 주식회사"),
 "KG모빌리티":("케이지모빌리티주식회사","케이지모빌리티 주식회사"),
 "KG스틸":("케이지스틸주식회사","케이지스틸 주식회사"),
 "동국씨엠":("동국씨엠주식회사","동국씨엠 주식회사"),
 "LS MnM":("엘에스엠앤엠주식회사","엘에스엠앤엠 주식회사"),
 "DL케미칼":("디엘케미칼주식회사","디엘케미칼 주식회사"),
 "태광산업":("태광산업주식회사","태광산업 주식회사"),
 # 12-20 기자 명시 출입처(전지박·OLED 소재) — 법인명은 첫 실행 rawTotal 대 matched로 확인
 "솔루스첨단소재":("솔루스첨단소재주식회사","솔루스첨단소재 주식회사"),
}
ALL_APPLICANTS={**APPLICANTS,**WEEKLY_APPLICANTS}
WEEKLY_OUT="digests/patent_hunt_weekly_latest.json"
WEEKLY_MAX_AGE_DAYS=8
# Short, cross-company names are intentionally not queried unguarded.
# Unlisted corporate aliases/renames require manual checking before addition.
TERMS={
 "자율주행·SDV":("자율주행","자율 주행","소프트웨어 정의","차량제어","차량 제어","원격주차","원격 주차","라이다","센서융합","경로계획","모빌리티 서비스"),
 "전기차·배터리":("배터리","전고체","급속충전","초급속","충전제어","열폭주","배터리 관리","셀밸런싱","v2g","양방향 충전","bms",
                  # 12-20 솔루스첨단소재(전지박): 음극 집전체 동박
                  "전지박","동박","집전체"),
 # 12-20 솔루스첨단소재(OLED 소재). 짧은 영문(etl·htl)은 다른 낱말 속에 걸려 넣지 않는다
 "OLED·디스플레이 소재":("유기발광","유기 발광","oled","전자수송","전자 수송","정공수송","정공 수송","발광층","인광 호스트"),
 "수소·연료전지":("수소 저장","수소생산","수전해","연료전지","수소 연소","액화수소"),
 "전력망·HVDC":("hvdc","직류송전","직류 송전","변압기","변압","고압직류","초고압직류","차단기","전력변환","전력 변환","dc-dc","dc/dc"),
 "저탄소 제철":("전기로","직접환원","환원철","수소환원","탄소포집","탄소 포집","저탄소","열연강판","냉연강판","용융아연","도금강판"),
 "순환소재·폐차재활용":("효소","효소적","생분해","해중합","화학적 재활용","재활용","플라스틱","폐플라스틱","폐차","폐자동차","폴리에스테르","폴리에틸렌테레프탈레이트","페트","pet","재생원료","재생 원료","단량체","열분해","자동차 내장재"),
 "공장·제조 자동화":("무인운반","무인이송","협동로봇","공정제어","제조공정","자동화설비","생산라인"),
 # 11-03: 현대모비스 '전력 반도체 소자'(공개 10-07, 레이더 첫 관찰 10-13)가 기술사전에 없어 점수 20 — 11-02 [단독]
 # 「현대모비스, 'SiC 전력반도체 특허' 공개」(비즈월드)가 같은 공보를 다뤘다. 짧은 영문(sic·gan)은 다른 낱말 속에 걸려 넣지 않는다.
 "전력반도체·파워모듈":("전력 반도체","전력반도체","파워 모듈","파워모듈","실리콘 카바이드","탄화규소","질화갈륨","인버터","igbt","mosfet","트렌치 게이트"),
 # 11-01 석유화학·정유 출입처(LG화학·롯데케미칼·금호석유화학·S-OIL·SK이노베이션·HD현대오일뱅크)
 "석유화학·정유 공정":("나프타","분해로","에틸렌","프로필렌","폴리올레핀","폴리프로필렌","합성고무","부타디엔","고흡수성","수첨탈황","탈황","원유 정제","중질유","잔사유","촉매 분해","유동층 접촉분해"),
}
DATE8=re.compile(r"20\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\Z")
PATENT_NUMBER=re.compile(r"[\d-]{10,22}\Z")


def normalize(name):
    return re.sub(r"[\s()（）·ㆍ.,_-]","",str(name or "")).lower()


def applicant_matches(raw,expected):
    if not raw or not expected:
        return False
    # Multiple legal applicants are separated by '|' in the official API;
    # each co-applicant must match a complete allowed legal name.
    actual=[normalize(x) for x in re.split(r"[|;]",raw)]
    return any(normalize(variant) in actual for variant in expected)


SAFE_PROVIDER_MESSAGES={
    'LIMITED_NUMBER_OF_SERVICE_REQUEST_EXCEEDS_ERROR':'request_limit_reported',
    'LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR':'request_limit_reported',
    'SERVICE_ACCESS_DENIED_ERROR':'access_denied_reported',
    'SERVICE_KEY_IS_NOT_REGISTERED_ERROR':'key_not_registered_reported',
    'SERVICE_KEY_IS_EXPIRED_ERROR':'key_expired_reported',
}

class ProviderResponseError(RuntimeError):
    def __init__(self,code,message):
        safe_code=code if re.fullmatch(r'[A-Za-z0-9_-]{1,12}',code or '') else 'unknown'
        super().__init__('KIPRISPlus 응답 오류 코드 '+safe_code)
        # Exact allowlist only: never retain arbitrary response text or URLs.
        normalized=re.sub(r'\s+', '_', (message or '').strip()).upper()
        self.category=SAFE_PROVIDER_MESSAGES.get(normalized,'unrecognized_provider_message')

def public_fact_questions(number):
    return [
        f'공개번호 {number}의 제1항에서 확인할 수 있는 핵심 구성과 해당 문구는 무엇인가?',
        '공개 서지정보에 기재된 우선권·관련 출원·해외 패밀리 번호를 확인해 줄 수 있는가?',
        '이 기술의 제품·설비 적용을 이미 공개한 회사 발표가 있다면 발표일과 공개 URL은 무엇인가?',
        '종전 회사 발표와 달라진 내용이 공개 문헌에 있다면 문서 번호와 해당 부분은 어디인가?',
    ]

def parse_response(xml_bytes):
    if isinstance(xml_bytes,str):
        xml_bytes=xml_bytes.encode("utf-8")
    if len(xml_bytes)>2_000_000:
        raise ValueError("KIPRIS 응답 상한 초과")
    if b"<!DOCTYPE" in xml_bytes.upper() or b"<!ENTITY" in xml_bytes.upper():
        raise ValueError("외부 XML 엔터티 허용 안 함")
    root=ET.fromstring(xml_bytes)
    if root.tag!="response":
        raise ValueError("KIPRIS 공식 API XML response 루트 불일치")
    code=root.findtext("./header/resultCode")
    if code not in (None,"00","0"):
        raise ProviderResponseError(code,root.findtext('./header/resultMsg'))
    n=root.findtext(".//count/totalCount")
    if n is None:
        n=root.findtext(".//totalCount")
    if n is None or not n.strip().isdigit():
        raise ValueError("KIPRIS 특허 결과 totalCount 누락(검색 0건으로 판단 금지)")
    items=[]
    for node in root.findall(".//items/item"):
        row={child.tag:(child.text or "").strip() for child in node}
        items.append(row)
    return {"total":int(n),"items":items}


def request_xml(url):
    # Never log or persist the key embedded in this request URL.
    req=Request(url,headers={"User-Agent":"newsroom-kipris-evidence/1.0",
                             "Accept":"application/xml"})
    with urlopen(req,timeout=20) as answer:
        response=answer.read(2_000_001)
    return response


# 11-16: 월요일 묶음 첫 실행 날, 매일 조회 24곳 중 한 곳(현대제철)의 연결이 응답 없이 끊겨(RemoteDisconnected)
# 그날 매일 조회 전체가 미완료로 끝났다(이전 자료 보존 · 뒤 단계 건너뜀 · 묶음 결과도 못 붙음).
TRANSIENT=(ConnectionError,IncompleteRead,TimeoutError)
RETRY_LIMIT=2
RETRY_PAUSE=3.0


def retry_once(fetch,*,limit=RETRY_LIMIT,pause=RETRY_PAUSE,sleep=time.sleep):
    """연결이 끊기거나 시간 초과된 요청만 한 번 더 보낸다 — 실행당 limit번까지.

    다시 보내는 요청도 fetch(장부·실행 한도)를 그대로 거치므로 1건으로 세고, 한도에 닿으면 장부가 막는다.
    제공기관이 답한 오류(코드 22 등)·장부 중단·형식 오류는 다시 묻지 않는다.
    """
    left=[max(0,int(limit))]

    def send(url):
        try:
            return fetch(url)
        except Exception as error:
            if isinstance(error,SourceRequestBudgetExhausted):
                raise
            reason=getattr(error,"reason",None)
            if not (isinstance(error,TRANSIENT) or isinstance(reason,TRANSIENT)) or left[0]<=0:
                raise
            left[0]-=1
            sleep(pause)
            return fetch(url)
    send.retried=lambda:max(0,int(limit))-left[0]
    return send


STRETCH_SKIP_WEEKDAYS=(1,3)   # 화·목
STRETCH_FRESH=timedelta(hours=36)


def stretch_skip(ledger,previous,now=None):
    """이달 남은 호출 몫이 매일 조회에 모자라면 화·목은 쉰다(격일).

    조회 창은 직전 완료 결과의 날짜 이틀 전부터 이어지므로(validated_incremental_snapshot) 쉬는 날 공개된 공보는
    다음 실행이 읽는다 — 빠지지 않고 하루 늦을 뿐이다. 직전 완료 결과가 36시간보다 오래됐으면(전날 실패 등) 쉬지 않는다.
    """
    now=now or datetime.now(KST)
    if now.astimezone(KST).weekday() not in STRETCH_SKIP_WEEKDAYS or not ledger.source_short():
        return False
    if not isinstance(previous,dict) or previous.get("sourceWindowComplete") is not True:
        return False
    try:
        stamp=datetime.fromisoformat(str(previous.get("generatedAt")))
        return stamp.utcoffset() is not None and timedelta(0)<=now-stamp<=STRETCH_FRESH
    except (TypeError,ValueError):
        return False


def weekly_done_today(path=None,now=None):
    """오늘(KST) 이미 끝난 월요일 묶음 결과가 있으면 True — 같은 날 다시 돌 때 13곳을 또 묻지 않는다(무료 한도)."""
    now=now or datetime.now(KST)
    try:
        data=json.loads(Path(path or WEEKLY_OUT).read_text(encoding="utf-8"))
        stamp=datetime.fromisoformat(str(data.get("generatedAt")))
        if stamp.utcoffset() is None:
            return False
        return (data.get("sourceWindowComplete") is True and isinstance(data.get("items"),list)
                and stamp.astimezone(KST).date()==now.astimezone(KST).date())
    except (OSError,ValueError,TypeError,AttributeError):
        return False


def search_applicant(key,term,from_date,to_date,fetch=request_xml,max_pages=MAX_PAGES):
    """Complete a date range using recursive nonoverlapping windows.

    KIPRISPlus pages are capped at 100 rows. When the four-page budget
    cannot cover a company, split by disclosure date instead of silently
    dropping later records. A single over-capacity day remains explicitly
    INCOMPLETE and must not replace a previously verified snapshot.
    """
    if not key or not term or not DATE8.fullmatch(from_date) or not DATE8.fullmatch(to_date):
        raise ValueError("KIPRIS 검색 인증키/공개일/출원인 값 이상")
    if from_date>to_date or not 1<=max_pages<=4:
        raise ValueError("KIPRIS 기간·페이지 범위 오류")
    first=datetime.strptime(from_date,"%Y%m%d").date()
    last=datetime.strptime(to_date,"%Y%m%d").date()
    total_requests=0
    windows=[]

    def query_day_range(left,right):
        nonlocal total_requests
        begin=left.strftime("%Y%m%d")
        finish=right.strftime("%Y%m%d")
        def page_request(page):
            nonlocal total_requests
            if fetch is request_xml and total_requests:
                time.sleep(0.18)
            params={
                "applicant":term,"openDate":begin+"~"+finish,
                "patent":"true","utility":"false",
                "sortSpec":"OPD","descSort":"true",
                "pageNo":str(page),"numOfRows":str(LIMIT),
                "ServiceKey":key,
            }
            total_requests+=1
            return parse_response(fetch(BASE+"?"+urlencode(params)))
        head=page_request(1)
        raw_total=head["total"]
        # The windows must be disjoint, not paged separately after splitting.
        if raw_total>max_pages*LIMIT and left<right:
            pivot=left+timedelta(days=(right-left).days//2)
            a=query_day_range(left,pivot)
            b=query_day_range(pivot+timedelta(days=1),right)
            return {
                "rows":a["rows"]+b["rows"],
                "total":a["total"]+b["total"],
                "complete":a["complete"] and b["complete"],
            }
        rows=list(head["items"])
        for page in range(2,max_pages+1):
            if len(rows)>=raw_total:
                break
            reply=page_request(page)
            if reply["total"]!=raw_total:
                raise ValueError("페이지 간 공보 건수 변경: 완전 탐색 확인 불가")
            if not reply["items"]:
                raise ValueError("빈 페이지가 있는데 전체 공보 건수는 남아 있음")
            rows.extend(reply["items"])
        # Repeating the same page is not evidence of complete retrieval.
        ids=[(x.get("openNumber") or "",x.get("applicationNumber") or "")
             for x in rows]
        if len(ids)!=len(set(ids)):
            raise ValueError("특허 페이지 간 동일 공개번호 반복: 완전 탐색 실패")
        complete=len(rows)==raw_total
        windows.append({"start":begin,"end":finish,"total":raw_total,
                        "retrieved":len(rows),"complete":complete})
        return {"rows":rows,"total":raw_total,"complete":complete}

    report=query_day_range(first,last)
    return {
        **report,"query":term,"window":from_date+"~"+to_date,
        "requestCount":total_requests,"windows":windows,
        "splitWindowCount":len(windows),
    }


def tech_tags(title,abstract):
    title_norm=normalize(title)
    abstract_norm=normalize(abstract)
    found=[]
    for group,words in TERMS.items():
        title_hits=[word for word in words if normalize(word) in title_norm]
        abstract_hits=[word for word in words if normalize(word) in abstract_norm]
        if title_hits or abstract_hits:
            found.append({
                "theme":group,"titleHits":title_hits[:5],
                "abstractHits":abstract_hits[:5]
            })
    return found


def verified_patent(raw,company,aliases,start,end):
    applicant=raw.get("applicantName","")
    if not applicant_matches(applicant,aliases):
        return None
    published=re.sub(r"[^\d]","",raw.get("openDate",""))
    applied=re.sub(r"[^\d]","",raw.get("applicationDate",""))
    pub_no=str(raw.get("openNumber","")).strip()
    app_no=str(raw.get("applicationNumber","")).strip()
    title=html.unescape(raw.get("inventionTitle","")).strip()
    if (not DATE8.fullmatch(published) or not start<=published<=end
        or not PATENT_NUMBER.fullmatch(pub_no) or not PATENT_NUMBER.fullmatch(app_no)
        or not 2<=len(title)<=250):
        return None
    try:
        real_date=datetime.strptime(published,"%Y%m%d").date()
    except ValueError:
        return None
    if applied:
        if not DATE8.fullmatch(applied):
            return None
        try:
            if datetime.strptime(applied,"%Y%m%d").date()>real_date:
                return None
        except ValueError:
            return None
    tags=tech_tags(title,raw.get("astrtCont",""))
    # Preserve verified publications even without known sector terms:
    # cross-industry technology must not be excluded by a keyword gate.
    title_tags=[t for t in tags if t["titleHits"]]
    score=(min(85,35+14*len(title_tags)+5*len(tags)+(6 if raw.get("astrtCont") else 0))
           if tags else 20)
    return {
        "company":company,"applicants":applicant.split("|"),
        "applicationNumber":app_no,"publicationNumber":pub_no,
        "applicationDate":applied or None,"publicationDate":published,
        "registrationDate":re.sub(r"[^\d]","",raw.get("registerDate","")) or None,
        "registerStatus":raw.get("registerStatus") or "미확인",
        "title":title,"abstract":html.unescape(raw.get("astrtCont","")).strip()[:850],
        "ipc":raw.get("ipcNumber","")[:160],
        "themes":tags,"priorityScore":score,
        "themeMatched":bool(tags),
        "classificationStatus":("기술 키워드 일치 · 별도 원문 검증 필요" if tags
                                 else "기존 기술사전에 없음 · 공동출원인/초록 검토"),
        "source":"KIPRISPlus 특허·실용 공개·등록공보 API",
        "sourceLookup":LANDING,
        "lookupNumber":pub_no,
        "status":"공개된 특허 문헌: 기술 방향 취재 후보",
        "notProven":"실제 제품화·양산·인허가·특허등록/독점권·미보도·단독 여부 미확인",
        "questions":public_fact_questions(pub_no),
        "scoopConfirmed":False
    }


def press_lookup(item,fetch=None):
    # Query an exact publication number; a single broad-company hit is not evidence.
    query=f'"{item["publicationNumber"]}" "{item["company"]}"'
    url=news_search_url(query)
    def public_fetch(uri):
        req=Request(uri,headers={"User-Agent":"newsroom-patent-precoverage/1.0"})
        with urlopen(req,timeout=10) as handle:
            return handle.read(500_001)
    try:
        payload=(fetch or public_fetch)(url)
        if len(payload)>500_000:
            raise ValueError("뉴스 RSS 크기 상한 초과")
        root=ET.fromstring(bing_as_google_rss(payload))
        if root.tag!="rss" or root.find("channel") is None:
            raise ValueError("뉴스 RSS 형식 오류")
        stories=[]
        for node in root.findall("./channel/item")[:12]:
            title=html.unescape(node.findtext("title") or "").strip()[:240]
            link=(node.findtext("link") or "").strip()
            if title and public_article_url(link):
                stories.append({"title":title,"url":link})
            if len(stories)==4:
                break
        return {"status":("검색된 기사 있음: 동일 기술·선행 보도 원문 확인 필요" if stories else
                          "번호 직접 검색 결과 미발견: 미보도 의미 아님"),
                "query":query,"articles":stories}
    except (ValueError,ET.ParseError,OSError,TimeoutError) as error:
        return {"status":"보도 확인 실패: "+type(error).__name__,
                "articles":[],"query":query}


# 12-21: 직전 스냅샷을 이어 받는 날(겹침 델타 창)에도 직전 스냅샷에 없던 회사는 35일 전체를 한 번 읽는다.
# 12-21 월요일 묶음에 처음 들어간 솔루스첨단소재가 델타 창(12-12~)만 읽혀 보고 창 앞부분(11-16~12-11)이 빈 채
# '35일 다 봄'으로 적혔다. 회사 검사 줄에 since(읽은 첫날)를 남기고, 그 기록이 없는 아래 회사는 다음 실행에 한 번 35일 전체.
FULL_WINDOW_ONCE={"솔루스첨단소재"}


def company_start(company,previous,since,api_since):
    """이 회사를 읽을 첫날: 델타 창이 아니면 35일 전체, 델타 창이면 직전에 읽은 회사만 델타(새 회사·since 기록 없는 FULL_WINDOW_ONCE는 전체)."""
    if api_since==since:
        return since
    old=next((c for c in previous.get("companyChecks") or [] if isinstance(c,dict) and c.get("company")==company),None)
    if old is None or old.get("status")!="checked":
        return since
    if company in FULL_WINDOW_ONCE and "since" not in old:
        return since
    return api_since


def validated_incremental_snapshot(previous,now,lower_bound):
    """Only a complete, recent official 35-day snapshot may seed a delta."""
    if (not isinstance(previous,dict) or
        previous.get("status")!="official_search_completed" or
        previous.get("sourceWindowComplete") is not True or
        not isinstance(previous.get("items"),list) or
        not isinstance(previous.get("reportingWindow"),str)):
        return None
    try:
        stamp=datetime.fromisoformat(previous["generatedAt"])
        if stamp.utcoffset() is None: return None
        age=(now.date()-stamp.astimezone(KST).date()).days
        if not 0<=age<=30:return None
        window=previous["reportingWindow"].split("~")
        if len(window)!=2 or not all(DATE8.fullmatch(v) for v in window):
            return None
        if window[1]!=stamp.astimezone(KST).strftime("%Y%m%d"):
            return None
        if window[0]>lower_bound or window[1]<lower_bound:
            return None
        # A two-day overlap catches delayed/batch-published official records.
        requested=max(lower_bound,(stamp.astimezone(KST).date()-timedelta(days=2)).strftime("%Y%m%d"))
        if requested>now.strftime("%Y%m%d"):return None
        return requested
    except (ValueError,KeyError,TypeError):
        return None


def retained_verified_publications(previous,companies,lower_bound,new_start):
    """Keep only originally verified, older-than-delta public records."""
    ret=[]
    for row in previous.get("items",[])[:5000]:
        if not isinstance(row,dict):continue
        comp=row.get("company")
        number=row.get("publicationNumber")
        published=row.get("publicationDate")
        if (comp not in companies or comp not in ALL_APPLICANTS or
            not isinstance(number,str) or not PATENT_NUMBER.fullmatch(number) or
            not isinstance(published,str) or not DATE8.fullmatch(published) or
            not lower_bound<=published<new_start or
            row.get("source")!="KIPRISPlus 특허·실용 공개·등록공보 API" or
            row.get("sourceLookup")!=LANDING or
            row.get("lookupNumber")!=number or
            row.get("scoopConfirmed") is not False or
            not isinstance(row.get("applicants"),list) or
            not applicant_matches("|".join(row["applicants"]),ALL_APPLICANTS[comp])):
            continue
        ret.append({**row,"questions":public_fact_questions(number),
            "previouslyObserved":True,"freshObservation":False,
            "historicalBackfill":False,"reusedFromPriorVerifiedSnapshot":True,
            "observationNote":"이전 검증 공개공보 유지(이번 실행 신규 조회 아님)"})
    return ret


def build(key,previous=None,now=None,search=search_applicant,coverage=None,
          names=None,news_limit=5):
    now=now or datetime.now(KST)
    if not key:
        return {"generatedAt":now.isoformat(),"status":"KIPRIS_SERVICE_KEY 미설정",
                "complete":False,"items":[],"companyChecks":[],"confirmedScoops":0}
    since=(now-timedelta(days=35)).strftime("%Y%m%d")
    until=now.strftime("%Y%m%d")
    previous=previous if isinstance(previous,dict) else {}
    api_since=validated_incremental_snapshot(previous,now,since) or since
    old_seen=previous.get("seen",{})
    if not isinstance(old_seen,dict):
        old_seen={}
    baseline=previous.get("status") not in ("official_search_partial","official_search_completed")
    previous_day=re.sub(r"[^0-9]","",str(previous.get("generatedAt") or "")[:10])
    # Publications older than the previous successful snapshot are backfills
    # (including a previously truncated applicant query), not fresh disclosure.
    companies=names if names is not None else list(APPLICANTS)
    seen=dict(old_seen)
    checks=[]
    candidates={}
    retained=(retained_verified_publications(previous,companies,since,api_since)
              if api_since!=since else [])
    for cached in retained:
        candidates[cached["company"]+"|"+cached["publicationNumber"]]=cached
    provider_failure=None
    for company in companies:
        if provider_failure is not None:
            checks.append({"company":company,"status":"not_attempted_after_provider_error",
                           "errorType":"UpstreamProviderError"})
            continue
        aliases=ALL_APPLICANTS.get(company)
        if not aliases:
            checks.append({"company":company,"status":"unlisted_issuer"})
            continue
        try:
            # Search by distinctive legal stem; verify EXACT official legal
            # applicant name in the response (no false '현대' subsidiaries).
            stem=re.sub(r"(?:주식회사|\s)","",aliases[0])
            start=company_start(company,previous,since,api_since)
            result=search(key,stem,start,until)
            count=0
            for row in result["rows"]:
                candidate=verified_patent(row,company,aliases,start,until)
                if candidate is None:
                    continue
                number=candidate["publicationNumber"]
                identity=company+"|"+number
                if identity in candidates:
                    continue
                candidate["previouslyObserved"]=identity in old_seen
                candidate["firstObservedAt"]=old_seen.get(identity,now.date().isoformat())
                candidate["initialBaseline"]=baseline
                candidate["historicalBackfill"]=bool(not baseline
                    and identity not in old_seen and len(previous_day)==8
                    and candidate["publicationDate"]<=previous_day)
                candidate["freshObservation"]=bool(not baseline
                    and identity not in old_seen and not candidate["historicalBackfill"])
                candidate["observationNote"]=(
                    "직전 스냅샷 이전 공개 공보를 뒤늦게 수집(신규 공개 아님)"
                    if candidate["historicalBackfill"] else
                    "수집 기준선의 과거 공보" if baseline else
                    "이미 관측된 공개공보" if candidate["previouslyObserved"] else
                    "새로 관측한 공개공보(최초 출원·단독 아님)")
                candidates[identity]=candidate
                seen.setdefault(identity,now.date().isoformat())
                count+=1
            checks.append({"company":company,"status":("checked" if result["complete"] else "truncated"),
                           "matched":count,"rawTotal":result["total"],
                           "rawRetrieved":len(result["rows"]),
                           "requests":result.get("requestCount"),
                           "windows":result.get("splitWindowCount"),"since":start})
        except Exception as ex:
            # Do not publish request URL, response body, exception text or API key.
            hit=(re.fullmatch(r"KIPRISPlus 응답 오류 코드 ([A-Za-z0-9_-]{1,12})",
                              str(ex)) if isinstance(ex,RuntimeError) else None)
            code=hit.group(1) if hit else None
            checks.append({"company":company,"status":"source_error",
                           "errorType":type(ex).__name__,
                           "providerResultCode":code,
                           "providerMessageCategory":ex.category if isinstance(ex,ProviderResponseError) else None,
                           "errorDetail":str(ex)[:110] if isinstance(ex,ValueError) else ""})
            # An official nonzero response header stops complete-source publication.
            # Avoid another 23 identical failing official calls.
            if code is not None:
                provider_failure=code
            if isinstance(ex,SourceRequestBudgetExhausted):
                provider_failure="source_request_budget_stop"
    leads=sorted(candidates.values(),key=lambda r:(-r["priorityScore"],-int(r["publicationDate"]),r["company"]))
    # A high-scoring reused old document must not consume the limited
    # press-check budget ahead of newly observed public disclosures.
    media_priority=sorted(leads,key=lambda r:(
        r.get("reusedFromPriorVerifiedSnapshot") is True,
        r.get("freshObservation") is not True,
        -r["priorityScore"],-int(r["publicationDate"])))
    for row in media_priority[:news_limit]:
        row["pressCoverage"]=(coverage or press_lookup)(row)
    # Retain only last 180 days of first-seen history, but never use the
    # first successful run to allege that the patent was just filed or new.
    cutoff=(now.date()-timedelta(days=180)).isoformat()
    seen={k:v for k,v in seen.items() if isinstance(v,str) and v>=cutoff}
    successes=sum(c["status"]=="checked" for c in checks)
    return {
        "generatedAt":now.isoformat(timespec="seconds"),"source":"KIPRISPlus Patent/Utility Publication official Open API",
        "status":("official_search_completed" if successes==len(companies)
                  else "official_search_partial"),
        "reportingWindow":since+"~"+until,
        "actualApiRequestWindow":api_since+"~"+until,
        "windowMode":("verified_snapshot_plus_overlap_delta" if api_since!=since
                       else "full_35_day_official_recheck"),
        "retainedPriorVerifiedDocuments":len(retained),
        "priorVerifiedSnapshotUsed":api_since!=since,
        "applicantCount":len(companies),
        "companyChecks":checks,"candidateCount":len(leads),
        "topicMatchedCount":sum(bool(r["themeMatched"]) for r in leads),
        "unclassifiedCount":sum(not r["themeMatched"] for r in leads),
        "capturePolicy":"35일 공개공보에서 공식 출입처 법인명·공개번호·공개일 검증; 기술 키워드 제외 없음",
        "completelyCheckedCompanies":successes,
        "baselineInitialized":baseline,
        "alertCount":sum(bool(r["freshObservation"]) for r in leads),
        "historicalBackfillCount":sum(bool(r["historicalBackfill"]) for r in leads),
        # No top-500 truncation: keep complete validated records for downstream discovery.
        "items":leads,"seen":seen,"confirmedScoops":0,
        "displayedCount":len(leads),
        "unshownCount":0,
        "sourceWindowComplete":successes==len(companies) and all(c["status"]=="checked" for c in checks),
        "coverageWarning":"첫 조회는 과거 35일 공개공보의 기준선. 출원일과 공개일이 다르고 특허 공개는 출시/양산·단독 확정이 아님. API 미지원/절단/장애는 회사 0건 아님",
    }



def merge_weekly(report,weekly,now=None):
    """월요일 묶음(--weekly) 결과를 매일 결과에 붙인다 — 매일 출입처 완료 여부(sourceWindowComplete)에는 세지 않는다.
    묶음 실행 날이 아니면 새 관측으로 다시 알리지 않는다(이전 검증 공보 유지). 8일 넘은 묶음·이름 안 맞는 줄·창 밖 공보는 버린다."""
    now=now or datetime.now(KST)
    if not isinstance(report,dict) or not isinstance(report.get("items"),list):
        return report
    info={"file":WEEKLY_OUT,"companies":len(WEEKLY_APPLICANTS),"merged":0}
    try:
        stamp=datetime.fromisoformat(str((weekly or {}).get("generatedAt")))
        age=(now.date()-stamp.astimezone(KST).date()).days if stamp.utcoffset() is not None else None
    except (TypeError,ValueError):
        age=None
    if not isinstance(weekly,dict) or age is None or not 0<=age<=WEEKLY_MAX_AGE_DAYS or not isinstance(weekly.get("items"),list):
        report["weeklyGroup"]={**info,"status":"없음·오래됨 — 이 묶음 회사는 미확인(0건 아님)"}
        return report
    window=str(report.get("reportingWindow") or "").split("~")
    have={(r.get("company"),r.get("publicationNumber")) for r in report["items"] if isinstance(r,dict)}
    same_day=age==0
    added=[]
    for row in weekly["items"][:2000]:
        if not isinstance(row,dict):continue
        comp=row.get("company")
        published=str(row.get("publicationDate") or "")
        if (comp not in WEEKLY_APPLICANTS or (comp,row.get("publicationNumber")) in have or
            not isinstance(row.get("applicants"),list) or
            not applicant_matches("|".join(row["applicants"]),WEEKLY_APPLICANTS[comp]) or
            len(window)!=2 or not window[0]<=published<=window[1]):
            continue
        out={**row,"weeklyGroup":True}
        if not same_day:
            out.update(freshObservation=False,reusedFromPriorVerifiedSnapshot=True,
                       observationNote="월요일 묶음 결과 유지(이번 실행 신규 조회 아님)")
        added.append(out)
    report["items"]=sorted(report["items"]+added,key=lambda r:(-r.get("priorityScore",0),-int(r.get("publicationDate") or 0),str(r.get("company"))))
    report["candidateCount"]=report["displayedCount"]=len(report["items"])
    report["alertCount"]=sum(bool(r.get("freshObservation")) for r in report["items"])
    checks=weekly.get("companyChecks") or []
    report["weeklyGroup"]={**info,"generatedAt":weekly.get("generatedAt"),"merged":len(added),
                           "checked":sum(1 for c in checks if isinstance(c,dict) and c.get("status")=="checked"),
                           "status":("완료" if weekly.get("sourceWindowComplete") else "일부 미확인 — 실패한 회사는 0건 아님")}
    return report


def publication_diagnostics(report):
    """Public, secret-free capture diagnostics for incomplete issuer searches."""
    checks=report.get("companyChecks") or []
    safe=[{"company":str(row.get("company") or "")[:55],
           "status":str(row.get("status") or "")[:64],
           "errorType":str(row.get("errorType") or "")[:50] or None,
           "providerResultCode":(str(row.get("providerResultCode"))
              if re.fullmatch(r"[A-Za-z0-9_-]{1,12}",str(row.get("providerResultCode") or ""))
              else None),
           "providerMessageCategory":(row.get('providerMessageCategory')
               if row.get('providerMessageCategory') in set(SAFE_PROVIDER_MESSAGES.values())|{'unrecognized_provider_message'} else None),
           "rawTotal":row.get("rawTotal") if isinstance(row.get("rawTotal"),int) else None,
           "rawRetrieved":row.get("rawRetrieved") if isinstance(row.get("rawRetrieved"),int) else None}
          for row in checks]
    provider=report.get("providerDiagnostics") or {}
    timestamps={}
    for field in ("lastProviderResponseAt","nextProviderProbeAt"):
        try:
            stamp=datetime.fromisoformat(provider.get(field) or "")
            timestamps[field]=stamp.isoformat(timespec="seconds") if stamp.utcoffset() is not None else None
        except (ValueError,TypeError):
            timestamps[field]=None
    return {
        "generatedAt":report.get("generatedAt"),
        "status":("complete" if report.get("sourceWindowComplete") else "incomplete"),
        "totalCompanies":report.get("applicantCount",len(checks)),
        "checkedCompanies":sum(row["status"]=="checked" for row in safe),
        **timestamps,
        "actualApiRequestWindow":report.get("actualApiRequestWindow"),
        "retainedPriorVerifiedDocuments":report.get("retainedPriorVerifiedDocuments"),
        "priorVerifiedSnapshotUsed":report.get("priorVerifiedSnapshotUsed") is True,
        "companyChecks":safe,
        "incompleteCompanies":[row for row in safe if row["status"]!="checked"],
        "warning":"회사 검색 실패는 공개특허 0건을 뜻하지 않음. KIPRIS 인증키·API URL·전체 오류 본문 비공개",
    }


def save_publication_diagnostics(report,output=Path("digests/patent_source_status_latest.json")):
    output.parent.mkdir(parents=True,exist_ok=True)
    temp=output.with_suffix(".json.tmp")
    temp.write_text(json.dumps(publication_diagnostics(report),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(output)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",default=None)
    parser.add_argument("--weekly",action="store_true",help="월요일 묶음: WEEKLY_APPLICANTS만 조회해 별도 파일에")
    parser.add_argument("--max-news",type=int,default=5)
    parser.add_argument("--force-provider-probe",action="store_true",
                        help="Manual only: bypass provider cooldown, NEVER limits")
    args=parser.parse_args()
    if not 0<=args.max_news<=10:
        parser.error("검색 건수는 0~10")
    output=Path(args.out or (WEEKLY_OUT if args.weekly else "digests/patent_hunt_latest.json"))
    names=list(WEEKLY_APPLICANTS) if args.weekly else None
    status_out=Path("digests/patent_source_status_weekly_latest.json" if args.weekly else "digests/patent_source_status_latest.json")
    group=WEEKLY_APPLICANTS if args.weekly else APPLICANTS
    if args.weekly and not args.out and weekly_done_today():
        print("월요일 묶음: 오늘 이미 끝난 결과가 있어 다시 묻지 않음(KIPRIS 호출 0)")
        return
    previous=None
    if output.is_file():
        try:
            previous=json.loads(output.read_text(encoding="utf-8"))
        except (OSError,ValueError):
            pass
    key=os.environ.get("KIPRIS_SERVICE_KEY","").strip()
    if not key:
        save_publication_diagnostics({"generatedAt":datetime.now(KST).isoformat(timespec="seconds"),
                                      "applicantCount":len(group),
                                      "sourceWindowComplete":False,
                                      "companyChecks":[{"company":c,"status":"api_key_missing"}
                                                       for c in group]},status_out)
        print("KIPRIS_SERVICE_KEY 미설정: 기존 공식 특허 데이터 파일 보존")
        raise SystemExit(2)
    # Safe account-independent ceiling; the official provider's actual usage
    # and resultCode 22 meaning must still be checked with KIPRISPlus.
    # Every KIPRIS request (patent, deep, claims, trademark) also goes through one
    # account ledger so the shared free tier is not silently overspent.
    ledger=KiprisAccountLedger()
    if not args.weekly and not args.force_provider_probe and stretch_skip(ledger,previous):
        print("KIPRIS 무료 한도 배분: 이달 남은 몫이 매일 조회에 모자라 오늘(화·목)은 쉼 — "
              "다음 실행이 직전 결과 날짜부터 이어서 읽는다(KIPRIS 호출 0, 이전 자료 그대로)")
        return
    meter=SourceRequestMeter("digests/kipris_source_request_budget_latest.json",
                             fetch=ledger.fetcher("patent_source",request_xml,
                                                  force=args.force_provider_probe))
    meter.provider_probe_override=args.force_provider_probe
    if not (meter.should_probe(force=args.force_provider_probe) and
            ledger.should_probe("patent_source",force=args.force_provider_probe)):
        # No network request; do not turn source failure into zero patents.
        save_publication_diagnostics({
            "generatedAt":datetime.now(KST).isoformat(timespec="seconds"),
            "applicantCount":len(group),
            "sourceWindowComplete":False,
            "companyChecks":[{"company":name,"status":"provider_22_probe_cooldown",
                              "providerResultCode":"22",
                              "providerMessageCategory":meter.provider_message_category}
                             for name in group],
            "providerDiagnostics":meter.public()},status_out)
        meter.persist()
        ledger.persist()
        print("KIPRISPlus 제공기관 응답 22 재확인 대기: 공식 특허 이전 자료 보존")
        raise SystemExit(2)
    resend=retry_once(meter.get)
    try:
        report=build(key,previous=previous,news_limit=args.max_news,names=names,
                     search=lambda k,term,start,end:search_applicant(
                         k,term,start,end,fetch=resend))
        codes=[str(row.get("providerResultCode"))
               for row in report.get("companyChecks",[]) if
               isinstance(row,dict) and row.get("status")=="source_error"]
        if "22" in codes:
            failure=next(row for row in report["companyChecks"]
                         if row.get("providerResultCode")=="22")
            meter.record_provider_code("22",failure.get("providerMessageCategory"))
        elif report.get("sourceWindowComplete") is True:
            meter.clear_provider_backoff()
    finally:
        meter.persist()
        ledger.persist()
    if resend.retried():
        print(f"KIPRIS 연결 끊김·시간 초과로 다시 보낸 요청 {resend.retried()}건(장부에 포함)")
    report["providerDiagnostics"]=meter.public()
    report["kiprisAccountLedger"]=ledger.public()
    save_publication_diagnostics(report,status_out)
    if key and not report.get("sourceWindowComplete"):
        print(f"KIPRISPlus {len(group)}개 출입처{'(월요일 묶음)' if args.weekly else ''} 공식 검색에 오류·누락·페이지 절단 발생: 이전 검증 데이터 보존")
        raise SystemExit(2)
    if not args.weekly:
        # 월요일 묶음(석유화학·정유 등) 결과를 붙인다 — 매일 완료 판정과 별개, 묶음 실행 날이 아니면 새 관측으로 다시 알리지 않음
        try:
            weekly=json.loads(Path(WEEKLY_OUT).read_text(encoding="utf-8")) if Path(WEEKLY_OUT).is_file() else None
        except (OSError,ValueError):
            weekly=None
        merge_weekly(report,weekly)
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp=output.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(output)
    print("KIPRISPlus official",report["status"],
          "issuer checks",len(report["companyChecks"]),"patent evidence",len(report["items"]),
          "exclusive confirmed",report["confirmedScoops"])


if __name__=="__main__":
    main()

