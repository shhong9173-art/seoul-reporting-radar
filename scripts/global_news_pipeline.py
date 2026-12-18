"""Deduplicate and prioritize verified international-news *headlines* BEFORE translation.

Translation is a presentation step and not independent sourcing or a scoop.
Cached translations only apply when original URL, title AND summary match.
"""
from concurrent.futures import ThreadPoolExecutor
import re

try:
    from scripts.number_check import unmatched_numbers
except ImportError:   # tests put scripts/ itself on sys.path
    from number_check import unmatched_numbers


def norm_title(title):
    return re.sub(r"\s+"," ",str(title or "").strip()).casefold()


def shortlist(raw,*,limit=40):
    if not isinstance(raw,list) or not 1<=limit<=80:
        raise ValueError("invalid_global_shortlist")
    # Prefer the newest exact headline, then rank by public source-linked score.
    ranked=sorted((x for x in raw if isinstance(x,dict)
        and isinstance(x.get("title"),str) and x.get("title")
        and isinstance(x.get("url"),str) and x["url"].startswith("https://")
        and isinstance(x.get("published"),str)),
        key=lambda x:x["published"],reverse=True)
    seen=set()
    unique=[]
    for x in ranked:
        key=norm_title(x["title"])
        if key in seen:continue
        seen.add(key)
        unique.append(x)
    return sorted(unique,key=lambda x:(
        x.get("globalScore",0),x["published"]),reverse=True)[:limit]


def shortlist_with_beats(raw,*,limit=60,beat_limit=20):
    """점수 상위 limit개 + 그 밖의 직접 출입처 외신(beatCompanies 있는 출입처 검색 결과) 최신 beat_limit개.
    11-01: 출입처 외신은 점수가 낮은 편(석유화학·정유는 업종 낱말이 적다)이라 자동차 일반 외신 60개에 밀려 번역·저장에서 빠질 수 있었다."""
    picked=shortlist(raw,limit=limit)
    have={norm_title(x["title"]) for x in picked}
    beats=[x for x in raw if isinstance(x,dict) and x.get("globalBeat") and x.get("beatCompanies")]
    extra=[x for x in sorted(shortlist(beats,limit=80),key=lambda x:x["published"],reverse=True)
           if norm_title(x["title"]) not in have][:beat_limit]
    return picked+extra


# AI 번역 규칙(프롬프트·매체 이름 떼기)을 바꾸면 올린다 — 예전 규칙으로 만든 번역은 다시 번역한다(11-01: v1 번역에 매체 이름·없는 사실이 섞임).
# v3(11-01): v2는 제목의 ' – 뒤 글'을 매체 이름으로 보고 잘라 번역했다('Three in a row – Nexen Tire …' → '3연패').
# v4(11-21): 워커가 통화 금액을 모델에 보내기 전에 조·억·만 단위로 바꾼다('KRW 10 billion'이 '1조원'으로 번역됨) — 예전 번역 다시
# v5(12-06): Hyundai-POSCO가 '현대차-포스코'로 옮겨졌다 — 루이지애나 합작 제철소·메타플랜트·크루서블 메탈스 표기 추가
AI_TRANSLATION_VERSION=5


def same_text_identity(new,old):
    return (isinstance(old,dict) and
        all(new.get(k)==old.get(k) for k in ("title","url","summary")) and
        isinstance(old.get("koTitle"),str) and old["koTitle"].strip() and
        # 보조 번역기(MyMemory) 결과는 다시 쓰지 않고 다음 실행에 주 번역기로 다시 번역한다(11-01: 품질이 낮았다)
        (old.get("translationStatus") in ("translated","already_ko") or
         (old.get("translationStatus")=="translated_ai" and old.get("translationVersion")==AI_TRANSLATION_VERSION)) and
        isinstance(old.get("koSummary"),str))


# 12-18: 처리 차례는 출입처 외신(beatCompanies 있음) 먼저, 결과 순서는 그대로 — shortlist_with_beats가 출입처 추가분(점수 밖)을 맨 뒤에
# 붙여서, Workers AI 무료 일일 한도가 실행 중간에 바닥나면 레이더로 가는 출입처 외신이 늘 마지막(번역·요약 못 받음)이었다
def beat_first_map(pool,fn,rows):
    order=sorted(range(len(rows)),key=lambda i:(not(isinstance(rows[i],dict) and rows[i].get("beatCompanies")),i))
    done=dict(zip(order,pool.map(fn,[rows[i] for i in order])))
    return [done[i] for i in range(len(rows))]


def translate_selected(rows,translator,*,previous=None,workers=3):
    if not callable(translator) or not 1<=workers<=4 or not isinstance(rows,list):
        raise ValueError("invalid_translation_task")
    previous=previous if isinstance(previous,list) else []
    cache={x.get("url"):x for x in previous
        if isinstance(x,dict) and isinstance(x.get("url"),str)}
    def translate_one(row):
        out=dict(row)
        old=cache.get(out.get("url"))
        if same_text_identity(out,old):
            for field in ("koTitle","koSummary","translationStatus","summaryTranslationStatus","translationVersion"):
                if field in old:out[field]=old[field]
            out["translationCacheUsed"]=True
            return out
        # 12-18: 번역기가 모두 실패한 기사는 버리지 않고 영어 원제로 남긴다(koTitle 빈 값, translationStatus 'translation_failed') —
        # 12-17 밤부터 워커 번역이 안 되고 보조 번역기 한도까지 닿자 외신이 실행마다 번역된 지난 11건만 남았다(12-18 12:03).
        # 지난 번역을 다시 쓰는 것은 번역된 것만이라(same_text_identity) 다음 실행에서 다시 번역한다
        failed={**out,"koTitle":"","koSummary":"","translationStatus":"translation_failed","translationCacheUsed":False}
        try:
            ko_title,title_status=translator(out["title"])
            if title_status=="translation_failed" or not ko_title:
                return failed
            summary=(out.get("summary") or "")[:900]
            # 본문 설명이 없는 항목(구글 뉴스는 제목뿐)은 요약을 번역하지 않는다 — 제목 번역을 요약처럼 되풀이하지 않게
            ko_summary,summary_status=translator(summary) if summary.strip() else ("","no_summary")
        except Exception:
            return failed
        out["koTitle"]=ko_title
        out["koSummary"]=ko_summary if summary_status!="translation_failed" else ""
        out["translationStatus"]=title_status
        if title_status=="translated_ai":out["translationVersion"]=AI_TRANSLATION_VERSION
        out["summaryTranslationStatus"]=summary_status
        out["translationCacheUsed"]=False
        return out
    with ThreadPoolExecutor(max_workers=workers,thread_name_prefix="global-translate") as pool:
        all_rows=beat_first_map(pool,translate_one,rows)
    return [x for x in all_rows if x is not None]


# 한국어 요약(11-01 기자 요청: 외신을 한국어로 요약·번역). 매체 RSS 본문 발췌(articleText)가 있는 항목만 — 본문이 없으면 요약하지 않는다.
# 같은 주소·같은 제목·같은 요약 규칙 버전이면 지난 요약을 다시 쓴다. 영어 본문(articleText)은 결과에서 지운다(공개 저장소에 원문을 싣지 않게).
# v2(11-21): 워커가 통화 금액을 모델에 보내기 전에 조·억·만 단위로 바꾼다(#929). 제목(AI_TRANSLATION_VERSION 4)만 다시 번역되고
# 요약은 v1 그대로 남아 Tyrepress 'KRW 10 billion' 요약이 계속 '1조원'(실제 100억원)으로 보였다 — 예전 요약 다시
SUMMARY_VERSION=2


def summarize_selected(rows,summarizer,*,previous=None,workers=2):
    if not callable(summarizer) or not 1<=workers<=4 or not isinstance(rows,list):
        raise ValueError("invalid_summary_task")
    cache={x.get("url"):x for x in (previous if isinstance(previous,list) else [])
        if isinstance(x,dict) and isinstance(x.get("url"),str)}
    def one(row):
        out=dict(row)
        text=str(out.pop("articleText","") or "")
        old=cache.get(out.get("url"))
        if (isinstance(old,dict) and old.get("title")==out.get("title") and old.get("summaryTranslationStatus")=="summarized_ai"
                and old.get("summaryVersion")==SUMMARY_VERSION and isinstance(old.get("koSummary"),str) and old["koSummary"].strip()):
            out.update(koSummary=old["koSummary"],summaryTranslationStatus="summarized_ai",summaryVersion=SUMMARY_VERSION)
        # 11-21(#937 뒤): 제목 번역 캐시(translate_selected)가 지난 행의 koSummary를 같이 옮겨 와 판이 바뀐 요약도 다시 안 만들었다
        # (금호타이어 'KRW 10 billion' 요약이 '1조원' 그대로). 옮겨 온 요약이 옛 판 AI 요약이면 본문이 있을 때 다시 만든다
        elif text.strip() and (not out.get("koSummary") or (
                isinstance(old,dict) and old.get("summaryTranslationStatus")=="summarized_ai" and old.get("summaryVersion")!=SUMMARY_VERSION
                and out.get("koSummary")==old.get("koSummary"))):
            try:
                ko=summarizer(out.get("title",""),text)
            except Exception:
                ko=""
            if ko:
                out.update(koSummary=ko,summaryTranslationStatus="summarized_ai",summaryVersion=SUMMARY_VERSION)
        return check_numbers(out,text)
    with ThreadPoolExecutor(max_workers=workers,thread_name_prefix="global-summary") as pool:
        return beat_first_map(pool,one,rows)


# 11-01 기자 승인: AI 번역·요약에 원문에 없는 숫자가 들어가면 표시. AI가 받은 영어(제목·구글 설명·매체 RSS 발췌)와 맞춰 본다.
# 기사 발행 연도는 '올해'를 연도로 옮긴 것일 수 있어 허용한다. 영어 발췌는 저장하지 않으므로 여기(발췌가 있을 때)서 한 번 본다.
def check_numbers(out,text=""):
    korean="\n".join(str(out.get(k) or "") for k in ("koTitle","koSummary"))
    source="\n".join(str(out.get(k) or "") for k in ("title","summary"))+"\n"+(text or "")
    year=str(out.get("published") or "")[:4]
    out["numbersNotInSource"]=unmatched_numbers(korean,source,allow=[int(year)] if year.isdigit() else [])
    return out
