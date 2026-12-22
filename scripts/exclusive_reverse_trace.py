"""Evidence-first reverse tracing of Korean '[단독]' press to earlier sources.

Candidate headline discovery is automatic. Y/P/N judgments are NEVER automatic:
they require human-reviewed story fulltext, a documented pre-story public trace
(Y exact fact, P partial hint) or an explicit no-public-trace research log (N).
A title "[단독]" does not prove original reporting or exclusive story status.
"""
from __future__ import annotations
import argparse
import json
import re
from difflib import SequenceMatcher
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

KST=timezone(timedelta(hours=9))
STATUS="automotive_industry_exclusive_reverse_trace_unverified_candidates"
LABELS=frozenset({"Y","P","N"})
MAX_ARTICLES=400_000  # 11-24: 1년 기보도 색인 약 23만 건(press_coverage_index.MAX_ENTRIES와 같게)
SCOOP_MARKER=re.compile(r"^\s*(?:\[[^\]]*단독[^\]]*\]|\([^)]*단독[^)]*\)|【[^】]*단독[^】]*】)")
SPORTS=re.compile(r"KIA\s*타이거즈|기아\s*타이거즈|현대모비스\s*(?:피버스|농구|농구단)|프로야구|야구단|프로농구|KBL|KBO|축구단|농구단",re.I)
# 12-22: 기보도 색인은 검색어 회사를 붙여 제목에 출입처가 없는 연예·e스포츠 [단독]도 후보가 됐다 — 「[단독] 싸이커스 "무대 끝나고…KGMA 대상
# 받는 날"」(GM·기아)·「[단독] e스포츠도 임금체불 논란…」(기아, 디플러스 기아 팀). 제목에 출입처 이름이 없을 때만 뺀다
ENTERTAINMENT=re.compile(r"e\s*스포츠|이스포츠|LCK|아이돌|컴백|앨범|가요|KGMA|MAMA|음원|뮤직비디오|팬미팅|예능|걸그룹|보이그룹|K-?팝|케이팝",re.I)
INDUSTRY_COMPANIES={
    "현대차","현대자동차","기아","제네시스","현대모비스","현대위아","HL만도",
    "한국GM","KG모빌리티","르노코리아","한국타이어","넥센타이어","금호타이어",
    "포스코홀딩스","포스코","현대제철","KG스틸","세아제강","고려아연","영풍",
    "HD현대일렉트릭","LS일렉트릭","엘에스일렉트릭","LS전선","대한전선",
    "효성중공업","일진전기","두산에너빌리티","한화솔루션","OCI","OCI홀딩스",
    "SK이노베이션","LG에너지솔루션","삼성SDI","SK온","천보","씨에스윈드",
    # 11-01 기자 명시: 석유화학·정유
    "LG화학","롯데케미칼","금호석유화학","금호석화","S-OIL","에쓰오일","HD현대오일뱅크","현대오일뱅크",
    # 12-06 운영: 머니투데이 「[단독] SK이노, 연말 격려금 200% 쏜다…정유사 중 첫 임금교섭 타결」(12-04)이 [단독] 색인에 없었다 — 제목은 'SK이노'로 줄여 쓴다
    "SK이노",
    # 12-20 기자 명시 출입처
    "솔루스첨단소재",
}
KINDS=(
    # SUBJECT categories detected from article HEADLINES only. They do not
    # establish whether the event occurred, which official source existed,
    # or whether the story was an exclusive. Preserve U/Y/P/N independently.
    ("리콜·안전",re.compile(
        r"리콜|결함|화재|발화|침수|누수|빗물.{0,10}유입|"
        r"에어백|품질불량|안전성|NHTSA|제작결함",re.I)),
    ("정책·규제·입법",re.compile(
        r"입법|법안|시행령|행정예고|규제|법제화|국회|"
        r"환경기준|배출가스 기준|자율주행.{0,12}(법|제도)",re.I)),
    ("통상·관세",re.compile(
        r"관세|반덤핑|상계관세|무역구제|수출규제|세이프가드",re.I)),
    ("회생·소송",re.compile(
        r"회생|파산|소송|법원|법정관리|가처분|채권단|승소|"
        r"배상|구상권|무혐의|검찰|피의자|과태료|세금.{0,8}분쟁|"
        r"개인정보.{0,8}유출|담합",re.I)),
    ("노사·인사",re.compile(
        r"노사|임단협|노조|파업|인사|대표이사|임원|해고|노동자|"
        r"중대재해|임금협상|잠정합의|조직개편|노무조직|영입|"
        r"선임|인재 흡수|사업총괄|경조휴가|TFT.{0,6}신설",re.I)),
    ("자본·지배구조",re.compile(
        r"자사주|자기주식|분할|합병|배당|지분|경영권|인수|매각|"
        r"합작법인|공모채|회사채|자금\s*조달|"
        r"채권.{0,7}(?:발행|승인|심의)",re.I)),
    ("공장·생산·투자",re.compile(
        r"공장|생산중단|생산계획|가동|증설|투자부지|생산라인|"
        r"시설투자|\d+조\s*투자|\d+억\s*투자|"
        r"투자.{0,12}(확대|발표|결정|착수|착공|규모|첫삽)|"
        r"양산|증산|셧다운|생산설비|설비\s*확충|제철소|"
        r"생산량|생산능력|투자",re.I)),
    ("수주·입찰",re.compile(
        r"계약|수주|입찰|낙찰|발주|고객사|공급|납품|운영권|"
        r"전력망.{0,7}구축|시설.{0,7}구축",re.I)),
    ("판매·가격·서비스",re.compile(
        r"판매|가격인상|가격인하|요금제|할인|물량\s*축소|"
        r"단산|내수\s*판매|서비스\s*(?:출시|개시|첫선)|"
        r"국내외\s*판매|수요\s*(?:급감|감소)",re.I)),
    ("신차·인증·허가",re.compile(
        r"신차|차종|출시|전기차|인허가|형식승인|인증|환경영향평가|"
        r"모델 출시|전동화|사용승인|행정.{0,5}승인|상용화",re.I)),
    ("특허·상표",re.compile(
        r"특허|상표|디자인|지식재산",re.I)),
    ("기술·연구·사업화",re.compile(
        r"R&D|로봇|자율주행|전고체|배터리|재활용|수소환원제철|"
        r"기술\s*(?:검증|개발|도입)|검증\s*플랫폼|"
        r"(?<![A-Za-z])AI(?![A-Za-z])|V2C|ESS",re.I)),
)

SOURCE_CLASSES={
    "company_notice","government_notice","court_ruling","regulatory_filing",
    "patent_original","public_tender","overseas_register","corporate_registry",
    "vehicle_recall","other_official",
}


def aware(value):
    if not isinstance(value,str) or not value or len(value)>45:return None
    try:
        v=datetime.fromisoformat(value.replace("Z","+00:00"))
        return v if v.tzinfo is not None and v.utcoffset() is not None else None
    except (ValueError,TypeError,OverflowError):
        return None


def article_id(row):
    if not isinstance(row,dict):return None
    key=row.get("id")
    return key if isinstance(key,str) and re.fullmatch(r"[a-z0-9]{24}",key) else None


def candidate(row):
    if (not isinstance(row,dict) or row.get("global") is True
        or not isinstance(row.get("title"),str)
        or not SCOOP_MARKER.search(row["title"])
        or SPORTS.search(row["title"])):
        return False
    companies=row.get("companies")
    if not isinstance(companies,list):
        return False
    # 11-22: 기보도 색인(press index)이 붙인 회사 이름은 [단독] 색인의 같은 이름 걸러내기를 거치지 않았다 — 「포스코인터, 탄자니아 흑연광산…」(포스코 계열사)·
    # 「프랑스 AI 로봇기업 '제네시스AI'」·「디플러스 기아」가 역추적 후보로 남았다. 제목에 그대로 나온 이름을 [단독] 색인 규칙이 뺐으면 그 이름은 세지 않는다
    off=offbeat_names(row["title"],companies)
    if not any(x in INDUSTRY_COMPANIES and x not in off for x in companies):
        return False
    if ENTERTAINMENT.search(row["title"]) and not title_companies(row["title"]):
        return False
    return article_id(row) is not None and aware(row.get("published")) is not None


def title_companies(title):
    """[단독] 색인 규칙(historical_exclusive_press_collector.tracked_industry_companies — 계열사·같은 이름·후원)이 제목에서 찾은 출입처."""
    import sys
    root=str(Path(__file__).resolve().parent.parent)   # 'python scripts/exclusive_reverse_trace.py'로 돌 때도 scripts 패키지를 찾게
    if root not in sys.path:
        sys.path.insert(0,root)
    from scripts.historical_exclusive_press_collector import tracked_industry_companies
    return tracked_industry_companies(title)


def offbeat_names(title,companies):
    """제목에 글자 그대로 있는데 [단독] 색인 규칙이 뺀 이름."""
    kept=set(title_companies(title))
    return {c for c in companies if isinstance(c,str) and c and c in title and c not in kept}


# 같은 기사(같은 매체의 다른 주소·네이버 잘린 제목·'많이 본 기사' 재게시): 제목 낱말 열의 앞부분이 같으면 하나로 접는다.
# 11-03 역추적 5일 31건 중: 철강금속신문 = snmnews.com(네이버 제목 '...다...'로 잘림), 아시아경제 같은 제목 4건,
# SBS Biz '[많이 본 경제기사]' 10-29·10-31 두 번 — 같은 기사가 2~4줄씩.
STORY_SUFFIX=re.compile(r"\s+-\s+[^-]{1,40}$")
STORY_TAIL=re.compile(r"(?:\s*\[(?!\s*단독)[^\]]{1,20}\]|\s*(?:\.{2,}|…))+\s*$")
STORY_MIN=16
STORY_DAYS=3
# 구글 뉴스 RSS는 옛 기사에 새 날짜를 달아 다시 내기도 한다(11-21 쿠키뉴스: 10-30 'E-pit 상표권'·10-09 '새만금 9조 투자 첫삽'이 11-21로 다시 떠
# 큰 그림 '최근 7일 [단독] 흐름' 맨 위 다섯 줄 중 두 줄이 옛 기사였다). 뒤에 나온 쪽이 구글 뉴스 줄이고 제목이 충분히 길게 같으면 이만큼 떨어져도 같은 기사.
REDATED_DAYS=60
REDATED_MIN=24
# '...' 표시 없이 잘린 제목: 같은 매체·같은 날 다른 줄 제목의 앞부분(제목 열쇠 10자 이상)이면 그 줄에 붙인다
CUT_MIN=10


def story_key(title):
    t=STORY_SUFFIX.sub("",str(title or ""))
    t=STORY_TAIL.sub("",t)
    return re.sub(r"[^0-9A-Za-z가-힣]","",t)


def same_story(a,b):
    ka,kb=story_key(a),story_key(b)
    short,long_=sorted((ka,kb),key=len)
    if len(short)<STORY_MIN:
        return ka==kb
    # 11-22: 전기신문 SK온 기사가 '입찰 도전'·'입찰 참여'로 제목 낱말 하나만 바꿔 두 번 올라 역추적에 두 줄 — 거의 같은 제목(유사도 0.9 이상)도 같은 기사
    return long_.startswith(short) or SequenceMatcher(None,ka,kb).ratio()>=0.9


def strip_publisher(title):
    """구글 뉴스 제목 끝 매체 꼬리 — ' - 머니투데이'(' - 머니투데이 - 머니투데이'처럼 두 번 붙은 것도), ' By EBN'·' By The Guru - …'(11-22 역추적·dandok 화면)."""
    t=str(title or "").strip()
    t=re.sub(r"\s+By\s+(?:The\s+)?[A-Z][\w.]*(?:\s+-\s+[^-]{1,40})?$","",t)
    # 12-12 dandok_monitor: 매체 이름 대신 주소가 붙은 꼬리(' - https://www.the-today.com/')는 주소 속 '-' 때문에 아래 규칙에 안 걸렸다
    t=re.sub(r"\s+-\s+(?:https?://|www\.)\S+$","",t)
    m=re.search(r"\s+-\s+([^-]{1,40})$",t)
    if m:
        tail=m.group(1).strip()
        t=t[:m.start()]
        while t.endswith(f" - {tail}"):
            t=t[:-len(f" - {tail}")]
        # 꼬리가 둘인 것(11-22 역추적: ' - 조선비즈 - Chosunbiz', ' - 이비엔(EBN)뉴스센터 - www.ebn.co.kr', ' - 경제 | 기사 - 더팩트') — 마지막 꼬리가
        # 영문·주소이거나 앞 꼬리가 '구역 | 기사' 꼴이면 앞 꼬리도 매체 표기로 보고 뗀다(제목 속 ' - '는 그대로)
        m2=re.search(r"\s+-\s+([^-]{1,40})$",t)
        if m2 and (re.fullmatch(r"[A-Za-z0-9.\s]+",tail) or "|" in m2.group(1)):
            t=t[:m2.start()]
    return t.strip()


def _clipped(title):
    return bool(re.search(r"(?:\.{2,}|…)\s*$",STORY_SUFFIX.sub("",str(title or ""))))


def close_or_redated(a,b):
    """같은 기사로 볼 만큼 가까운 두 줄인가: 3일 안, 또는 뒤에 나온 줄이 구글 뉴스 RSS(날짜를 새로 달기도 함)이고 60일 안이며 짧은 쪽 제목 열쇠도 24자 이상."""
    ta,tb=aware(a["published"]),aware(b["published"])
    gap=abs((ta-tb).total_seconds())
    if gap<=STORY_DAYS*86400:
        return True
    later=a if ta>tb else b
    return (gap<=REDATED_DAYS*86400 and "news.google.com" in str(later.get("url") or "")
            and min(len(story_key(a.get("title"))),len(story_key(b.get("title"))))>=REDATED_MIN)


def fold_same_story(rows,keep=()):
    """{접힌 id: 대표 id}. 같은 회사가 겹치고 3일 안에(구글 뉴스가 날짜를 새로 단 줄은 60일 안) 나온 같은 기사 묶음에서 사람 검토·우선 id → 가장 이른 것 → 긴 제목을 대표로.
    잘린 제목(네이버 '...')이 서로 다른 두 온전한 제목을 잇지는 않는다 — 묶음 안 온전한 제목끼리도 같은 기사여야 합친다."""
    keep=set(keep)
    buckets={}
    for r in rows:
        k=story_key(r.get("title"))
        buckets.setdefault(k[:STORY_MIN] if len(k)>=STORY_MIN else k,[]).append(r)
    group_of={r["id"]:[r] for r in rows}
    for bucket in buckets.values():
        for i,a in enumerate(bucket):
            for b in bucket[i+1:]:
                ga,gb=group_of[a["id"]],group_of[b["id"]]
                if ga is gb or not (set(a.get("companies") or [])&set(b.get("companies") or [])
                                    and close_or_redated(a,b)
                                    and same_story(a["title"],b["title"])):
                    continue
                full_a=[x for x in ga if not _clipped(x["title"])]
                full_b=[x for x in gb if not _clipped(x["title"])]
                if not all(same_story(x["title"],y["title"]) for x in full_a for y in full_b):
                    continue
                merged=ga+gb
                for x in merged:
                    group_of[x["id"]]=merged
    # 11-22 역추적: 이투데이 「[단독] 법원, 현대모비스 램프사업」('...' 없이 잘린 제목)과 「… 램프사업 분할 반발 근로자 가처분 기각」이 두 줄 —
    # 잘린 쪽 제목 열쇠가 16자 미만이라 같은 통에도 안 들어갔다. 같은 매체·같은 날(KST)이고 회사가 겹치면 홀로 남은 잘린 줄을 붙인다
    by_outlet={}
    for r in rows:
        t=aware(r.get("published"))
        if r.get("sourceName") and t is not None:
            by_outlet.setdefault((str(r["sourceName"]),t.astimezone(KST).date()),[]).append(r)
    # 낱말 경계에서 잘린 것만 — '공장 1'이 '공장 10'의 앞부분인 것처럼 숫자·낱말 가운데서 끊긴 것은 다른 제목이다
    def cut_of(short,long_):
        a,b=strip_publisher(short).strip(),strip_publisher(long_).strip()
        return len(b)>len(a) and b.startswith(a) and not b[len(a)].isalnum()
    for same in by_outlet.values():
        for a in same:
            if len(group_of[a["id"]])>1 or len(story_key(a.get("title")))<CUT_MIN:
                continue
            for b in same:
                if b is a or not cut_of(a.get("title"),b.get("title")) or not set(a.get("companies") or [])&set(b.get("companies") or []):
                    continue
                merged=group_of[b["id"]]+[a]
                for x in merged:
                    group_of[x["id"]]=merged
                break
    folded,done=set(),{}
    for g in group_of.values():
        if id(g) in done or len(g)<2:
            continue
        done[id(g)]=True
        lead=sorted(g,key=lambda r:(r["id"] not in keep,r["published"],-len(story_key(r["title"]))))[0]
        for r in g:
            if r["id"]!=lead["id"] and r["id"] not in keep:
                folded.add((r["id"],lead["id"]))
    return dict(folded)


def best_title(row,others):
    """대표 줄 제목: 같은 기사 중 잘리지 않은 가장 긴 제목(네이버 '...' 제목이 대표가 될 때)."""
    cands=[row]+list(others or [])
    full=[r for r in cands if not _clipped(r["title"])] or cands
    return max(full,key=lambda r:len(story_key(r["title"])))["title"]


def kind_for(headline):
    for label,pattern in KINDS:
        if pattern.search(headline):return label
    return "기타·원문 분류 필요"


def safe_public_url(url):
    if not isinstance(url,str) or len(url)>1600:return False
    try:
        loc=urlsplit(url)
        return loc.scheme=="https" and bool(loc.hostname) and not loc.username and not loc.password
    except ValueError:
        return False


def validate_review(row,original):
    """Accept only an explicit human evidence sheet; fail closed on mistakes."""
    if not isinstance(row,dict) or row.get("articleId")!=original["id"]:
        return None
    verdict=row.get("verdict")
    if verdict not in LABELS or row.get("reviewedByHuman") is not True:
        return None
    if row.get("articleFulltextReviewed") is not True:
        return None
    reviewer=row.get("reviewer")
    notes=row.get("evidenceReason")
    reviewed_at=aware(row.get("reviewedAt"))
    if (not isinstance(reviewer,str) or not 2<=len(reviewer)<=80
        or not isinstance(notes,str) or not 12<=len(notes)<=1500
        or reviewed_at is None):
        return None
    # Google News RSS dates are observation/index timestamps. They cannot
    # establish when a publisher first released the article. A human must
    # inspect the publisher's original and verify its initial publication time
    # before ANY Y/P/N claim enters the measured denominator.
    publisher_url=row.get("publisherOriginalUrl")
    publisher_first=aware(row.get("publisherFirstPublishedAt"))
    publisher_host=(urlsplit(publisher_url).hostname or "").lower() if safe_public_url(publisher_url) else ""
    if (not publisher_first or not publisher_host
        or publisher_host=="news.google.com"
        or publisher_host.endswith(".google.com")
        or row.get("publisherPublicationTimeVerifiedByHuman") is not True
        or publisher_first>reviewed_at):
        return None
    if verdict in ("Y","P"):
        source_dt=aware(row.get("primaryPublishedAt"))
        story_dt=publisher_first
        source=row.get("primarySourceUrl")
        category=row.get("primarySourceType")
        trace=row.get("publicTraceOverlap")
        if (not safe_public_url(source) or source_dt is None or story_dt is None
            or source_dt >= story_dt
            or row.get("primaryPublicationTimeVerifiedByHuman") is not True
            or source_dt > reviewed_at
            or category not in SOURCE_CLASSES
            or trace!=("exact" if verdict=="Y" else "partial")
            or row.get("primaryTextComparedAgainstArticle") is not True):
            return None
    else:
        # 'N' is a recorded human research outcome, NOT logical proof that
        # no public hint anywhere in the world could ever have existed.
        if (row.get("multiplePublicSourcesChecked") is not True
            or row.get("primarySourceUrl")
            or row.get("publicTraceOverlap") not in (None,"none")
            or row.get("reporterEvidenceReviewed") is not True):
            return None
    return {
        "verdict":verdict, "reviewedBy":reviewer[:80],
        "reviewedAt":reviewed_at.isoformat(),
        "publisherOriginalUrl":publisher_url,
        "publisherFirstPublishedAt":publisher_first.isoformat(),
        "publisherPublicationTimeVerifiedByHuman":True,
        "rssTimestampUsedForChronology":False,
        "evidenceReason":notes[:1500],
        "primarySourceType":row.get("primarySourceType") if verdict!="N" else None,
        "primarySourceUrl":row.get("primarySourceUrl") if verdict!="N" else None,
        "primaryPublishedAt":row.get("primaryPublishedAt") if verdict!="N" else None,
        "publicTraceOverlap":row.get("publicTraceOverlap") if verdict!="N" else "none",
        "humanEvidenceAssessment":True,
        "mediaFulltextReviewed":True,
        "priorPublicTraceProvenExhaustive":False,
    }


def build(press, reviews=None, *, now=None, max_candidates=400, history=None,
          evidence_priority_ids=None):
    now=now or datetime.now(KST)
    if now.utcoffset() is None:raise ValueError("need_timezone")
    if not isinstance(press,dict) or press.get("status")!="observed_domestic_press_index_not_complete_coverage":
        raise ValueError("press_index_missing_or_malformed")
    if not isinstance(press.get("items"),list) or len(press["items"])>MAX_ARTICLES:
        raise ValueError("press_index_records_invalid")
    if press.get("itemCount")!=len(press["items"]):
        raise ValueError("press_index_count_mismatch")
    if not 1<=max_candidates<=600:raise ValueError("sample_cap")
    if reviews is not None and (not isinstance(reviews,list) or len(reviews)>MAX_ARTICLES):
        raise ValueError("invalid_review_sheet")
    if evidence_priority_ids is not None and (
        not isinstance(evidence_priority_ids,(list,tuple,set))
        or len(evidence_priority_ids)>600
        or any(not isinstance(x,str) or
               not re.fullmatch("[0-9a-f]{24}",x)
               for x in evidence_priority_ids)):
        raise ValueError("invalid_evidence_priority_ids")
    history_rows=[]
    if history is not None:
        if (not isinstance(history,dict)
            or history.get("status")!="historical_industry_exclusive_rss_partial_index"
            or not isinstance(history.get("items"),list)
            or not isinstance(history.get("itemCount"),int)
            or history["itemCount"]!=len(history["items"])
            or history["itemCount"]>8_000
            or history.get("allDomesticIndustryExclusivesCovered") is not False
            or history.get("confirmedScoops")!=0
            or not isinstance(history.get("windowHealth"),dict)):
            raise ValueError("historical_exclusive_index_invalid_preserve_previous")
        history_rows=history["items"]
        if any(not isinstance(x,dict) or x.get("fulltextReviewed") is not False
               or x.get("rssIndexedHeadlineOnly") is not True
               or x.get("publisherOriginalUrlVerified") is not False
               or not isinstance(x.get("id"),str)
               or not re.fullmatch("[0-9a-f]{24}",x["id"])
               or aware(x.get("published")) is None
               for x in history_rows):
            raise ValueError("invalid_historical_rss_index_row")
    labelled={}
    for row in reviews or []:
        if not isinstance(row,dict) or not isinstance(row.get("articleId"),str):
            raise ValueError("malformed_review_id")
        aid=row["articleId"]
        if aid in labelled:raise ValueError("duplicate_human_verdict")
        labelled[aid]=row
    # Never equate a 72-hour article index with a one-year press census.
    # Historical Google RSS observations are a second, incomplete source.
    # Prefer the independently collected press record when the same URL is
    # present in both, preserving stable article IDs for human review sheets.
    all_candidates={row["id"]:row for row in history_rows if candidate(row)}
    for row in press["items"]:
        if candidate(row):
            # 12-19: 기보도 색인 줄의 회사는 그 기사를 찾은 검색어 회사라 제목의 회사가 빠질 수 있다 — 「[단독] 현대제철·포스코 美 제철소 단지,
            # 사탕수수 농가 반대로…」가 [기아·현대차]로만 남아 역추적이 현대제철·포스코 항목과 맞대지 못했다. 같은 기사가 [단독] 색인에도 있으면
            # 그쪽이 제목에서 읽은 회사를 앞에 붙인다(기보도 색인 회사는 지우지 않는다)
            seen=all_candidates.get(row["id"])
            extra=[c for c in (seen or {}).get("companies") or [] if c not in (row.get("companies") or [])]
            if extra:
                row={**row,"companies":list(dict.fromkeys(extra+list(row["companies"])))[:8]}
            all_candidates[row["id"]]=row
    folded=fold_same_story(list(all_candidates.values()),keep=set(labelled)|set(evidence_priority_ids or ()))
    others={}
    for dup,lead in folded.items():
        others.setdefault(lead,[]).append(all_candidates[dup])
    observed_by_date=sorted((r for r in all_candidates.values() if r["id"] not in folded),
                  key=lambda r:(r["published"],r["id"]),reverse=True)
    # A rolling top-400 newsroom digest must not permanently hide manually
    # investigated historical records as more recent headlines accumulate.
    # Only pin IDs still present in verified ingested press history; no
    # synthetic articles or undocumented source links are introduced.
    priority=set(evidence_priority_ids or ())
    priority.update(labelled)
    selected_ids={row["id"] for row in observed_by_date if row["id"] in priority}
    if len(selected_ids)>max_candidates:
        raise ValueError("reviewed_or_curated_rows_exceed_display_capacity")
    priority_rows=[row for row in observed_by_date if row["id"] in selected_ids]
    other_rows=[row for row in observed_by_date if row["id"] not in selected_ids]
    sample=(priority_rows+other_rows[:max_candidates-len(priority_rows)])
    sample=sorted(sample,key=lambda r:(r["published"],r["id"]),reverse=True)
    items=[]
    for row in sample:
        proof=validate_review(labelled[row["id"]],row) if row["id"] in labelled else None
        items.append({
            "articleId":row["id"],"title":strip_publisher(best_title(row,others.get(row["id"]))),
            "published":row["published"],
            "sourceName":row["sourceName"],
            "articleUrl":row["url"],
            "companies":list(row.get("companies") or [])[:8],
            "sameStoryElsewhere":[{"sourceName":o.get("sourceName"),"published":o.get("published"),"articleId":o["id"]}
                                  for o in sorted(others.get(row["id"],[]),key=lambda o:o["published"])[:5]],
            "kind":kind_for(row["title"]),
            "publicTraceClass":proof["verdict"] if proof else "U",
            "humanReviewStatus":"verified_comparison" if proof else "not_reviewed_or_invalid_evidence",
            "primaryEvidence":proof,
            "historicalSearchHeadlineOnly":row.get("rssIndexedHeadlineOnly") is True,
            "publisherOriginalUrlVerifiedByCollector":False,
            "confirmedExclusive":False,
            "scoopAcquiredBeforeStory":False,
            "warning":"언론의 단독 표기는 원자료의 독점성 증명 아님; Y/P/N은 기사 전문 및 선행 원자료를 비교한 경우에만 인정",
        })
    valid=[x for x in items if x["primaryEvidence"] is not None]
    by_type={}
    for typ in sorted({x["kind"] for x in items}):
        group=[x for x in items if x["kind"]==typ]
        reviewed=[x for x in group if x["primaryEvidence"] is not None]
        counts=Counter(x["publicTraceClass"] for x in reviewed)
        by_type[typ]={
            "articlesObserved":len(group),"reviewed":len(reviewed),
            "Y":counts["Y"],"P":counts["P"],"N":counts["N"],
            "unreviewed":len(group)-len(reviewed),
            "measuredSourceReach": (
                {"anyPublicTraceNumerator":counts["Y"]+counts["P"],
                 "exactFactNumerator":counts["Y"],
                 "reviewedDenominator":len(reviewed),
                 "sampleUnrepresentativeCaution":True}
                if len(reviewed)>=20 else None),
        }
    sources=Counter(x["primaryEvidence"]["primarySourceType"] for x in valid
                    if x["publicTraceClass"] in ("Y","P"))
    return {
        "status":STATUS,"generatedAt":now.astimezone(KST).isoformat(timespec="seconds"),
        "pressIndexGeneratedAt":press.get("generatedAt"),
        "pressIndexSeedOnly":press.get("seedOnly") is True,
        "historicalSearchIndexAt":(history.get("generatedAt") if history else None),
        "historicalSearchIndexStatus":(history.get("status") if history else "not_connected"),
        "historicalSearchObservedRows":len(history_rows),
        "historicalSearchAllSourcesChecked":False,
        "historicalSearchFailuresInLastRun":(history.get("failedWindowsThisRun") if history else None),

        "pressIndexObservationIncomplete":True,
        "targetHistoricalExclusiveArticles":400,
        "totalObservedExclusiveHeadlines":len(sample),
        "availableObservedExclusiveHeadlinesBeforeCap":len(observed_by_date),
        "sameStoryRowsFolded":len(folded),
        "candidateDisplayLimit":max_candidates,
        "evidencePriorityObservedItemsRetained":len(selected_ids),
        "evidencePriorityIdsNotObserved":len(priority-set(all_candidates)),
        "sampleIncompleteBecauseOfCap":len(observed_by_date)>max_candidates,
        "humanReviewedYPN":len(valid),
        "unreviewedU":len(sample)-len(valid),
        "couldMeasureReach":len(valid)>=30,
        "reliablePopulationReachEstimated":False,
        "Y":sum(x["publicTraceClass"]=="Y" for x in valid),
        "P":sum(x["publicTraceClass"]=="P" for x in valid),
        "N":sum(x["publicTraceClass"]=="N" for x in valid),
        "byType":by_type,
        "verifiedPublicSourceCategories":dict(sorted(sources.items())),
        "confirmedScoops":0,
        "approvedArticles":0,
        "warning":"국내 산업 [단독] 전체 표본 아님. 자동 발견은 U 기준선일 뿐; 소스별 도달률 및 향후 수집기 우선순위는 수백 편의 Y/P/N 사람 검증 전 확정 불가.",
        "items":items,
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--press",default="digests/press_coverage_index_latest.json")
    p.add_argument("--history",default="digests/historical_exclusive_press_index_latest.json")
    p.add_argument("--reviews",default="data/reverse_trace_verified_labels.json")
    p.add_argument("--original-leads",default="data/reverse_trace_primary_original_leads.json")
    p.add_argument("--output",default="digests/reverse_trace_latest.json")
    args=p.parse_args()
    # 11-24: 1년 색인은 latest(이번 달·지난달) + 달 파일 — 달 파일이 어긋나면 여기서 멈춘다
    try:
        from scripts.press_coverage_index import load_full_index
    except ModuleNotFoundError:
        from press_coverage_index import load_full_index
    press=load_full_index(args.press)
    if press is None:
        raise ValueError("press_index_missing_or_malformed")
    sheet=json.loads(Path(args.reviews).read_text(encoding="utf-8"))
    if sheet.get("status")!="reviewer_approved_reverse_trace_labels" or not isinstance(sheet.get("items"),list):
        raise ValueError("invalid_human_review_sheet")
    history_path=Path(args.history)
    history=(json.loads(history_path.read_text(encoding="utf-8"))
             if history_path.exists() else None)
    # Invoked as 'python scripts/exclusive_reverse_trace.py' by Auto Desk.
    # A sibling import works regardless of project-root PYTHONPATH.
    from reverse_trace_source_leads import attach_primary_original_leads
    leads=json.loads(Path(args.original_leads).read_text(encoding="utf-8"))
    # Validation belongs before priority selection: a forged curation file
    # must never force arbitrary article IDs into the prominent sample.
    from reverse_trace_source_leads import verify_curated_lead
    if (not isinstance(leads,dict) or
        not isinstance(leads.get("items"),list) or
        any(not verify_curated_lead(row) for row in leads["items"])):
        raise ValueError("invalid_curated_source_priorities")
    pinned=[row["articleId"] for row in leads["items"]]
    result=attach_primary_original_leads(
        build(press,sheet["items"],history=history,
              evidence_priority_ids=pinned),leads)
    dest=Path(args.output)
    dest.parent.mkdir(parents=True,exist_ok=True)
    tmp=dest.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(dest)
    print("reverse trace: observed",[result["totalObservedExclusiveHeadlines"]],
          "human reviewed",result["humanReviewedYPN"],"confirmed scoops 0")


if __name__=="__main__":
    main()
