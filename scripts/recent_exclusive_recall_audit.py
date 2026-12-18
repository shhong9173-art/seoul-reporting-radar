"""Compare observed recent [단독] headlines across two INCOMPLETE RSS indexes.

This is a missing-observation diagnostic, not a claim that a publisher's
story did not exist, that any source beat was exhaustively searched, or that
the story is an original unreported scoop.
"""
from __future__ import annotations
import json
import re
from datetime import datetime,timedelta,timezone
from pathlib import Path

from scripts.exclusive_reverse_trace import SCOOP_MARKER
from scripts.news_rss_provider import public_article_url

KST=timezone(timedelta(hours=9))
STATUS="recent_exclusive_rss_cross_index_gap_not_exhaustive"
OUTPUT=Path("digests/recent_exclusive_recall_audit_latest.json")


def _when(v):
    try:
        d=datetime.fromisoformat(v.replace("Z","+00:00"))
        return d if d.tzinfo is not None and d.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError,OverflowError):
        return None


def _observed(row,now,hours):
    if not isinstance(row,dict) or row.get("global") is True:
        return None
    title=row.get("title","")
    when=_when(row.get("published"))
    link=row.get("url")
    if not isinstance(title,str) or not SCOOP_MARKER.search(title) or not when:
        return None
    if not (now-timedelta(hours=hours)<=when<=now+timedelta(minutes=5)):
        return None
    # 12-18: 구글 뉴스를 끈 뒤 메인 뉴스·색인의 주소는 매체 원문(네이버 originallink·빙 원문)이다 — 구글 주소만 받던 검사는 11:03부터
    # 메인 뉴스 쪽 [단독]을 0건으로 만들었다(그 전 실행 35건). 주소 꼴만 본다.
    if not public_article_url(link):
        return None
    name=str(row.get("sourceName") or "").strip()
    if not name or len(name)>120:
        return None
    return {"title":title[:300],"url":link,"sourceName":name,
            "published":when.isoformat(timespec="seconds")}


def title_key(title):
    """같은 기사를 다른 검색 창구(구글 주소·매체 원문)로 받아도 맞춰 보는 제목 열쇠: 끝의 ' - 매체' 떼고 글자·숫자만 40자."""
    return re.sub(r"[^0-9A-Za-z가-힣]","",re.sub(r"\s+-\s+[^-]{1,40}$","",title or ""))[:40]


def audit(news,history,*,now,hours=72,limit=25):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("aware_now_required")
    if not 12<=hours<=168 or not 1<=limit<=50:
        raise ValueError("unbounded_recent_audit")
    if not isinstance(news,list) or len(news)>35000:
        raise ValueError("news_index_missing")
    if (not isinstance(history,dict)
        or history.get("status")!="historical_industry_exclusive_rss_partial_index"
        or not isinstance(history.get("items"),list)
        or history.get("itemCount")!=len(history["items"])
        or not _when(history.get("generatedAt"))
        or history.get("allDomesticIndustryExclusivesCovered") is not False):
        raise ValueError("history_not_verifiably_current")
    def selected(rows):
        out={}
        for raw in rows:
            a=_observed(raw,now,hours)
            if a:
                out[a["url"]]=a
        return out
    from_news=selected(news)
    from_history=selected(history["items"])
    # 같은 주소, 없으면 같은 제목 열쇠로 한 줄씩 짝짓는다(12-18: 구글 시절 색인 줄과 매체 원문 주소 줄을 제목으로 잇는다).
    # 한 줄은 한 번만 짝지어 '양쪽 + 한쪽만 = 그쪽 전체'가 늘 맞는다(발행 검사 publish_newsroom_outputs가 이 셈을 본다 —
    # 12-18 11:56 Auto Desk: 같은 제목 색인 줄 둘이 메인 뉴스 한 줄에 함께 걸려 셈이 어긋나 발행이 멈췄다)
    hist_left=dict(from_history)
    by_title={}
    for k,a in from_history.items():
        by_title.setdefault(title_key(a["title"]),[]).append(k)
    joint=[]
    for k,a in from_news.items():
        hit=k if k in hist_left else next((h for h in by_title.get(title_key(a["title"]),[]) if h in hist_left),None)
        if hit is not None:
            del hist_left[hit]
            joint.append(k)
    joined=set(joint)
    news_only=sorted((a for k,a in from_news.items() if k not in joined),
                      key=lambda a:a["published"],reverse=True)
    historical_only=sorted(hist_left.values(),key=lambda a:a["published"],reverse=True)
    return {
       "status":STATUS,"generatedAt":now.astimezone(KST).isoformat(timespec="seconds"),
       "historySourceAt":history["generatedAt"],
       "lookbackHours":hours,
       "newsIndexObservedExclusive":len(from_news),
       "historyIndexObservedExclusive":len(from_history),
       "observedInBoth":len(joint),
       "newsOnlyObserved":len(news_only),
       "historyOnlyObserved":len(historical_only),
       "newsOnlyExamples":news_only[:limit],
       "historyOnlyExamples":historical_only[:limit],
       "fullArticleTextsReviewed":False,
       "rssCoverageExhaustive":False,
       "domesticUnreportedProved":False,
       "confirmedScoops":0,
       "warning":"메인 뉴스/과거 [단독] RSS 색인 사이의 관측 차이. 한쪽 미관측은 실제 미보도·단독의 증거가 아니며 언론사 원문과 발행일은 별도 확인",
    }


def main():
    news=json.loads(Path("data.json").read_text(encoding="utf-8"))
    history=json.loads(Path("digests/historical_exclusive_press_index_latest.json")
                       .read_text(encoding="utf-8"))
    result=audit(news,history,now=datetime.now(KST))
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    tmp=OUTPUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n",
                   encoding="utf-8")
    tmp.replace(OUTPUT)
    print("Recent scoop RSS cross-index comparison:",
          result["newsIndexObservedExclusive"],"news observed,",
          result["historyIndexObservedExclusive"],"history observed,",
          result["observedInBoth"],"same article (URL or title),",
          result["newsOnlyObserved"],"news only,",
          result["historyOnlyObserved"],"history only (not proof of no story)")


if __name__=="__main__":
    main()
