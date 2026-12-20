"""출입처 해외 법인·자회사 공식 경영진 페이지 인사 감시(12-10).

왜: 12-10 선배 매체 단독 「CJ슈완스 대표 대행에 '비비고 총괄' 아레올라」 — CJ제일제당 미국 자회사 CJ Schwan's의 공식 경영진 페이지
(schwanscompany.com/leadership)에 'Federico Arreola — Acting CEO of CJ Schwan's and President of Asian Cuisine'이 올라 있고(소개글에
'2026년 12월 대표 대행 선임'), 예전 사본의 이름 하나가 빠져 있었다(12-10 확인 — 그 회사는 출입처가 아니다, 방식만 본뜬다). 출입처 해외
법인도 같은 꼴의 경영진 페이지를 둔다(DL케미칼 Kraton, 한화솔루션 Q ENERGY, 현대차 HMGMA, 두산에너빌리티 Doosan Škoda Power 이사회 표,
고려아연 Ark Energy, ㈜LS Superior Essex 등 — data/leadership_watch.json). 그 페이지의 이름·직함이 바뀌면 인사 변화로 올린다.

- 페이지를 robots.txt 확인 뒤 GET(요청 사이 3초)으로 열어 '이름 — 직함'을 뽑는다: 이름 줄 다음 직함 줄(여러 줄이면 ' / '로 잇는다,
  이사회 표의 임기 날짜 칸은 따로), 직함 줄이 먼저 오는 꼴(둘 중 더 많이 맞는 쪽), 한 줄 'NAME, Title', 국문 '대표이사 홍길동',
  'X is the President of …' 문장. 사람마다 소개글 속 'named/appointed … CEO … in December 2026' 같은 선임 날짜·임기 시작일도 읽는다.
- 직전 상태(기자 전용 저장소)와 비교: 새 이름(직함)·빠진 이름·직함 바뀜. 대표급 직함(CEO·Chief Executive·President 단독·이사회 의장·
  Managing Director·대표·사장·법인장·회장, 대행·임시 포함)이 걸리면 A, 그 밖은 B.
- 처음 보는 페이지는 기준선. 다만 페이지에 적힌 선임일·임기 시작일이 지난 14일 안이거나 앞날이면 새 항목으로 올린다(AGENTS.md 첫 실행 규칙).
  웹 아카이브(Wayback)에 약 45일 전 사본(120일 안)이 있으면 그 사본과도 비교해 그 사이 바뀐 것을 B로 올린다(바뀐 날 미확인).
- 이름 수가 직전의 절반 아래로 줄거나 대부분이 한꺼번에 바뀌면 꼴 바뀜·덜 읽힘으로 보고 올리지 않는다 — 같은 결과가 3번 이어지면 받아들인다.
- 다른 주소로 넘어가면(페이지 없어짐·이전) 비교하지 않는다.
- 페이지 문구 변화는 공식 인사 발표가 아니다 — 발령일·사유·후임은 회사 확인. 공개 로그에는 페이지별 상태·건수·지문만(이름·직함은 안 찍는다).
- --dry-run: 저장하지 않고 페이지별 상태·추출 건수만 찍는다(격리 검증 — AGENTS.md).
- 12-10: 공식 상업 등기(체코 ARES 공공 등기·슬로바키아 RPO — 정부가 키 없이 여는 API)도 출처로 쓴다(page.registry). 출입처 유럽 공장
  법인의 법정 기관(jednatel·konateľ — 등기 이사, 이사회·감사회) 구성원과 선임일을 읽어 같은 방식으로 비교한다. 등기는 공식 기록이라
  웹 아카이브 비교는 하지 않고, 첫 확인은 기준선(등기에 적힌 선임일·등기일이 14일 안이면 새 항목). 감사회 위원 변화는 C.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html as htmllib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import page_watch  # noqa: E402  fetch·wayback·same_page 재사용(같은 차단 판정·웹 아카이브 공식 API)
import robots_rfc  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "leadership_watch/v1"
FEED = "leadership-watch"
WATCH = ROOT / "data" / "leadership_watch.json"
AGENTS = ("seoul-reporting-radar", "claudebot", "anthropic-ai", "claude-web", "claude-user", "claude-searchbot")
PAUSE = 3.0
BASELINE_DAYS = page_watch.BASELINE_DAYS   # 45
BASELINE_MAX_AGE = 120                       # 이보다 오래된 아카이브 사본은 기준으로 쓰지 않는다
RECENT_DAYS = 14                             # 첫 실행 기준선 예외(AGENTS.md)
STALE_END_DAYS = 90                          # 12-11: 등기에 적힌 끝난 날이 이보다 오래된 '빠진 이름'은 오래전 끝난 기록이 늦게 정리된 것(C)
STALE_START_DAYS = 180                       # 12-11: 등기에 적힌 선임일·등기일이 이보다 오래된 '새 이름'은 옛 기록이 새로 나타난 것(C)
                                             #        (선임 뒤 등기까지 몇 달 걸릴 수 있어 넉넉히 — 등기일이 최근이면 새 기록으로 본다)
KEEP_EVENTS_DAYS = 120
SHRINK = 0.5
SHRINK_MIN = 4
ACCEPT_AFTER = 3                             # 꼴 바뀜 의심이 이만큼 이어지면 받아들임
MAX_TITLES = 4
PARSER = 6                                   # 추출 규칙 판 — 바뀌면 그 페이지는 기준선을 다시 잡는다(옛 규칙의 이름과 비교해 가짜 변화를 내지 않게)
                                             # 2(12-10): 같은 페이지에 한두 글자 틀린 같은 사람(Kraton 경영진 위 칸과 소개 칸 — 이름 두 글자가 뒤바뀜, 같은 직함)은 한 사람
                                             # 3(12-10): 'Mr. 이름 Managing Director & Chief Executive Officer'(현대차 인도법인 이사회 — 구분 없이 한 줄)
                                             #           직함 앞 꾸밈말(Managing·Whole Time·Independent …)은 이름이 아니다, 'Mr.'·'Ms.'는 떼고 적는다
                                             # 4(12-10): OCI Energy 팀 화면 — 'Field Engineer'(직무)가 이름으로, 다음 사람(성이 메뉴 낱말 'page'와 같음)은 그 때문에
                                             #           이름이 아니어서 그 사람 직함이 앞 줄 직무에 붙었다. 직무 낱말은 이름이 아니고, 메뉴 낱말은 첫 낱말이거나 절반 넘을 때만 막는다
                                             # 5(12-10): 기아 슬로바키아 경영진 화면 — 이름 제목을 줄 바꿈(<br>)으로 나눠 적었다('이름 이름<br>성'·'이름<br>이름 성'·
                                             #           '이름<br>성'): 8명 중 1명이 빠지고 2명은 이름 반쪽. 같은 칸 안 <br>로 나뉜 이름 조각(대문자 낱말, 한쪽은 한 낱말,
                                             #           합쳐 4낱말 이하, 직함·부서 낱말 아님)은 잇는다
                                             # 6(12-10): 판 5 뒤에도 같은 결과(7명·같은 지문) — 줄 바꿈이 <br>이 아니라 제목(<h3>) 안의 블록 칸(<div> 등)이었다.
                                             #           (또는 글 속 줄 바꿈 문자). 제목 안 블록 경계는 <br>처럼 보고 이름 조각만 잇고, 원문의 줄 바꿈 문자는
                                             #           화면처럼 띄어쓰기로 본다(전에는 줄을 나눴다)

MONTHS = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
          r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
MON = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
TITLE = re.compile(
    r"\b(?:CEO|CFO|COO|CTO|CIO|CHRO|CMO|CSO|CPO|CAO|CCO|CRO|CDO|Chief|President|Chair(?:man|woman|person)?|Director|"
    r"General\s+Manager|Head\s+of|Leader|General\s+Counsel|(?:Corporate|Company)\s+Secretary|Treasurer|EVP|SVP|VP|Officer|"
    r"Board\s+Member|Member\s+of\s+the\s+(?:Board|Supervisory|Management|Executive)|Controller)\b"
    r"|(?:대표이사|대표|부회장|회장|부사장|사장|전무|상무|법인장|본부장|부문장|사업부장|센터장|공장장|사외이사|사내이사|감사위원|이사)(?![가-힣])",
    re.I)
TOP = re.compile(
    r"\b(?:CEO|Chief\s+Executive)\b"
    r"|(?<!Deputy )(?<!Assistant )\bManaging\s+Director\b"
    r"|(?<!Vice )(?<!Vice-)\bChair(?:man|woman|person)?\b(?!\s+of\s+the\s+(?:[\w&-]+\s+){0,3}Committee)"
    r"|^(?:(?:Acting|Interim)\s+)?(?:[A-Z]{2,6}\s+)?President(?:\s*(?:&|and)\s*(?:CEO|Chief\s+Executive\s+Officer))?$"
    r"|(?<!부)사장(?![가-힣])|(?<!부)회장(?![가-힣])|대표이사|대표(?![가-힣])|법인장"
    r"|\bp[řr]edseda\s+p[řr]edstavenstva\b|(?<!wice)(?<!wice-)\bprezes\s+zarz[ąa]du\b", re.I)
HEADINGS = re.compile(r"^(?:our\s+|meet\s+(?:the\s+|our\s+)?)?(?:global\s+|senior\s+|corporate\s+)?(?:executive\s+|leadership\s+|management\s+)*"
                      r"(?:leadership|management|executives?|team|board|committee|directors|officers)(?:\s+team)?$|^board\s+of\s+directors$|"
                      r"^(?:supervisory|management|executive)\s+(?:board|committee)$|^governance$", re.I)
SENTENCE = re.compile(r"\b(?:is|was|were|are|has|have|had|will|our|we|you|your|their|he|she|his|her|they|joined|serves?|served|"
                      r"responsible|prior|before|after|including|where|which|who|years?)\b", re.I)
NAV = {"about", "our", "us", "company", "team", "leadership", "news", "contact", "careers", "career", "investors", "investor", "products",
       "product", "home", "menu", "search", "sustainability", "board", "directors", "management", "governance", "media", "solutions",
       "services", "privacy", "policy", "terms", "cookie", "cookies", "read", "more", "learn", "view", "profile", "bio", "close", "back",
       "next", "previous", "language", "english", "global", "facility", "facilities", "history", "mission", "vision", "values",
       "locations", "location", "suppliers", "supplier", "press", "release", "releases", "the", "and", "of", "for", "with", "all",
       "rights", "reserved", "copyright", "executive", "executives", "people", "overview", "featured", "latest", "follow", "share",
       "download", "downloads", "events", "event", "projects", "project", "markets", "market", "brands", "brand", "jobs",
       "subscribe", "newsletter", "linkedin", "twitter", "facebook", "instagram", "youtube", "map", "site", "sitemap", "accessibility",
       "legal", "notice", "imprint", "disclaimer", "skip", "content", "main", "top", "page", "open", "toggle", "navigation", "submit"}
CORP = {"group", "motor", "motors", "inc", "llc", "corp", "corporation", "company", "co", "ltd", "limited", "gmbh", "plc", "holdings",
        "holding", "power", "energy", "solutions", "america", "americas", "usa", "international", "industries", "industry",
        "technologies", "technology", "systems", "chemical", "chemicals", "polymer", "polymers", "cable", "cables", "wire", "plant",
        "metaplant", "manufacturing", "university", "school", "institute", "award", "awards", "day", "week", "report", "annual",
        "quarter", "renewable", "renewables", "solar", "wind", "hydrogen", "battery", "storage", "development", "division",
        "business", "office", "europe", "asia", "france", "germany", "spain", "portugal", "iberia", "georgia", "alabama", "texas",
        "australia", "korea", "czech", "republic", "insulations", "magnet", "communications", "foundation", "center", "centre"}
PARTICLES = {"de", "da", "di", "del", "della", "dos", "das", "van", "von", "der", "den", "la", "le", "du", "bin", "binti", "al", "el",
             "y", "e", "ter", "ten"}
PREFIX = re.compile(r"^(?:(?:Dr|Mr|Ms|Mrs|Mx|Prof|Ing|Mgr|Bc|JUDr|MUDr|RNDr|PhDr|Doc|Sir|Dame|Dipl\.-Ing)\.?\s+)+")
HONORIFIC = re.compile(r"^(?:(?:Mr|Ms|Mrs|Mx|Miss|Dr|Prof|Shri|Smt)\.?\s+)+")   # 적을 때 뗀다(학위 꼴 Ing.·Mgr.는 이름의 일부로 둔다)
# 직함 앞에 붙는 꾸밈말 — 이름 낱말이 아니다('Mr. Vikram Rao Independent Director'를 'Vikram Rao Independent' + 'Director'로 자르지 않게)
# 직무 낱말 — 이름 낱말이 아니다('Field Engineer'·'Project Analyst'를 사람 이름으로 보지 않게)
JOB_WORDS = {"engineer", "engineers", "manager", "analyst", "associate", "specialist", "coordinator", "operator", "technician", "intern",
             "accountant", "consultant", "advisor", "adviser", "supervisor", "representative", "planner", "developer", "designer", "administrator",
             "assistant", "clerk", "agent", "scientist", "researcher", "architect", "inspector", "estimator", "buyer", "recruiter", "paralegal",
             "attorney", "lawyer", "counsel", "staff", "team", "department", "operations", "sales", "marketing", "finance", "procurement"}
QUALIFIERS = {"independent", "non-executive", "nonexecutive", "non", "whole", "whole-time", "wholetime", "nominee", "additional", "alternate",
              "managing", "senior", "deputy", "acting", "interim", "lead", "joint", "vice", "assistant", "associate", "regional", "general",
              "executive", "chief", "honorary", "emeritus", "founding", "co-founder", "founder"}
CRED = re.compile(r"(?:,?\s+(?:Ph\.?\s?D\.?|MBA|M\.B\.A\.|P\.\s?E\.|CPA|CFA|Esq\.?|J\.D\.|Jr\.?|Sr\.?|II|III|IV|CSc\.?|DrSc\.?|"
                  r"M\.?Sc\.?|B\.?Sc\.?|LL\.?M\.?))+$")
KO_SURNAMES = set("김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민나진지엄채원천방공현함변염여추도소석선설마길연위표명기반라왕금옥육인맹제모탁국어은편용예경봉") | {
    "황보", "남궁", "제갈", "선우", "독고", "사공", "서문"}
KO_STOP = {"이사회", "경영진", "임원진", "인사말", "조직도", "연혁", "비전", "윤리경영", "회사소개", "주주총회", "지배구조", "사업장",
           "오시는길", "고객센터", "채용정보", "공지사항", "보도자료", "홍보센터", "투자정보", "전자공시", "사업분야", "제품소개", "기업정보",
           "경영이념", "위원회", "이사장", "기술연구소", "연구소", "본사", "공장", "지사", "법인", "해외법인", "정보공개", "개인정보", "이용약관",
           "고객문의", "문의하기", "전체메뉴", "검색", "닫기", "더보기", "자세히보기", "주요연혁", "경영철학", "인재채용", "윤리규범", "감사"}
KO_T = r"(?:[가-힣A-Za-z·&\s]{0,20}?(?:대표이사|대표|부회장|회장|부사장|사장|전무|상무|법인장|본부장|부문장|사업부장|사외이사|사내이사|이사))"
KO_INLINE = re.compile(rf"^(?P<t1>{KO_T})\s+(?P<n1>[가-힣]{{2,4}})$|^(?P<n2>[가-힣]{{2,4}})\s+(?P<t2>{KO_T})$")
BIO = re.compile(r"^((?:[^\W\d_][\w'’.\-]*|\([^\W\d_][\w'’.\-]*\))(?:\s+(?:[^\W\d_][\w'’.\-]*|\([^\W\d_][\w'’.\-]*\))){1,4}?)\s+"
                 r"(?:is|serves\s+as|was\s+(?:named|appointed)(?:\s+as)?|has\s+been\s+(?:named|appointed)(?:\s+as)?)\s+"
                 r"(?:the\s+|an?\s+|our\s+)?([^.;]{3,160}?)(?:[,;.]|\s+(?:since|where|and\s+(?:is|has|was|leads|oversees))\b|$)")
DATE_ANY = (rf"(?:\d{{1,2}}\.?\s+{MONTHS}\s+\d{{4}}|{MONTHS}\s+\d{{1,2}},?\s+\d{{4}}|{MONTHS}\s+\d{{4}}|"
            r"\d{4}\s?[-./]\s?\d{1,2}\s?[-./]\s?\d{1,2}|\d{1,2}\.\s?\d{1,2}\.\s?\d{4}|\d{4}년\s?\d{1,2}월(?:\s?\d{1,2}일)?)")
DATE_LINE = re.compile(rf"^{DATE_ANY}\.?$", re.I)
APPOINT = re.compile(rf"\b(?:named|appointed|promoted|elected|became|assumed|took\s+(?:over|on)|joined|effective)\b([^.;\n]{{0,90}}?)"
                     rf"(?:\b(?:in|on|as\s+of|from|effective|starting)\s+)?({DATE_ANY})", re.I)
DROP = re.compile(r"(?is)<(script|style|noscript|svg|nav|footer|form|select|template|iframe)\b[^>]*>.*?</\1\s*>")
BLOCK = re.compile(r"(?is)<\s*/?\s*(?:p|div|li|ul|ol|h[1-6]|td|th|tr|table|thead|tbody|dt|dd|dl|section|article|header|aside|main|figure|"
                   r"figcaption|caption|blockquote|button|label)\b[^>]*>|<\s*br\b[^>]*>|<\s*hr\b[^>]*>")


BR = re.compile(r"(?i)<\s*br\b[^>]*>")
BR_MARK = "\u2028"
HEAD = re.compile(r"(?is)(<h([1-6])\b[^>]*>)(.*?)(</h\2\s*>)")
NAME_PART = re.compile(r"^[A-ZÀ-ÖØ-ÞĀ-Ž][\w'’.\-]*(?:\s+[A-ZÀ-ÖØ-ÞĀ-Ž][\w'’.\-]*){0,2}$")
# 이름 조각으로 잇지 않는 한 낱말(부서·조직 낱말 — 'Gildong Hong<br>Finance'는 이름+부서)
DEPT_WORDS = {"finance", "sales", "marketing", "production", "quality", "procurement", "purchasing", "engineering", "operations", "operation",
              "group", "division", "team", "department", "office", "plant", "manufacturing", "administration", "legal", "hr", "it", "strategy",
              "logistics", "accounting", "communications", "communication", "service", "services", "planning", "research", "development",
              "europe", "america", "asia", "korea", "global", "board", "management", "executive", "corporate", "business", "support"}


def _br_name_part(x):
    return bool(NAME_PART.match(x)) and not is_title(x) and not (len(x.split()) == 1 and (x.lower() in DEPT_WORDS or x.lower() in NAV
                                                                                           or x.lower() in CORP or x.lower() in JOB_WORDS))


def text_lines(raw):
    """HTML → 보이는 글 줄(블록 경계에서 줄 나눔). 스크립트·스타일·메뉴(nav)·바닥(footer)·입력 양식은 뺀다. 그림 대체 글(alt)은 안 본다.
    같은 칸 안 <br>은 줄을 나누되, 이름이 <br>로 쪼개진 조각('Min Ho'·'Bae')은 다시 잇는다(PARSER 5)."""
    t = re.sub(r"(?s)<!--.*?-->", " ", raw or "")
    t = DROP.sub("\n", t)
    t = re.sub(r"[\r\n]+", " ", t)                    # 원문 줄 바꿈 문자는 화면에서 띄어쓰기다(줄은 태그로만 나눈다, PARSER 6)
    t = BR.sub(BR_MARK, t)
    t = HEAD.sub(lambda m: m.group(1) + BLOCK.sub(BR_MARK, m.group(3)) + m.group(4), t)   # 제목 안 블록 칸은 <br>처럼(PARSER 6)
    t = BLOCK.sub("\n", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    out = []
    for ln in htmllib.unescape(t).split("\n"):
        merged = []
        for part in ln.split(BR_MARK):
            part = re.sub(r"[\s\xa0\u200b\ufeff]+", " ", part).strip(" ·•|-–—:")
            if not part:
                continue
            prev = merged[-1] if merged else None
            if (prev and _br_name_part(prev) and _br_name_part(part) and 1 in (len(prev.split()), len(part.split()))
                    and len(prev.split()) + len(part.split()) <= 4):
                merged[-1] = f"{prev} {part}"
            else:
                merged.append(part)
        out.extend(x for x in merged if len(x) <= 400)
    return out


def norm(s):
    """비교 열쇠: 소문자·악센트 뺌(한글은 그대로)·기호는 띄어쓰기."""
    t = unicodedata.normalize("NFKD", str(s or "").lower())
    t = unicodedata.normalize("NFC", "".join(ch for ch in t if not unicodedata.combining(ch)))
    return re.sub(r"[^0-9a-z가-힣]+", " ", t).strip()


def when(s):
    """날짜 글 → (시작일, 끝일, 표기 'YYYY-MM-DD'|'YYYY-MM') 또는 None. 달까지만 적힌 날짜는 그 달 첫날~마지막 날."""
    s = (s or "").strip().rstrip(".")
    day = mon = year = None
    for pat, order in ((rf"^(\d{{1,2}})\.?\s+({MONTHS})\s+(\d{{4}})$", "dmy"), (rf"^({MONTHS})\s+(\d{{1,2}}),?\s+(\d{{4}})$", "mdy"),
                       (rf"^({MONTHS})\s+(\d{{4}})$", "my"), (r"^(\d{4})\s?[-./]\s?(\d{1,2})\s?[-./]\s?(\d{1,2})$", "ymd"),
                       (r"^(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})$", "dmy#"), (r"^(\d{4})년\s?(\d{1,2})월(?:\s?(\d{1,2})일)?$", "ko")):
        m = re.match(pat, s, re.I)
        if not m:
            continue
        g = m.groups()
        try:
            if order == "dmy":
                day, mon, year = int(g[0]), MON[g[1][:3].lower()], int(g[2])
            elif order == "mdy":
                mon, day, year = MON[g[0][:3].lower()], int(g[1]), int(g[2])
            elif order == "my":
                mon, year = MON[g[0][:3].lower()], int(g[1])
            elif order == "ymd":
                year, mon, day = int(g[0]), int(g[1]), int(g[2])
            elif order == "dmy#":
                day, mon, year = int(g[0]), int(g[1]), int(g[2])
            else:
                year, mon, day = int(g[0]), int(g[1]), (int(g[2]) if g[2] else None)
            if day:
                d = dt.date(year, mon, day)
                return d, d, d.isoformat()
            start = dt.date(year, mon, 1)
            end = (dt.date(year + (mon == 12), mon % 12 + 1, 1) - dt.timedelta(days=1))
            return start, end, f"{year:04d}-{mon:02d}"
        except (ValueError, KeyError):
            return None
    return None


def ko_name(s):
    return s not in KO_STOP and not TITLE.search(s) and (s[:2] in KO_SURNAMES or s[0] in KO_SURNAMES)


def is_name(s, stop=frozenset()):
    s = re.sub(r"\s+", " ", s or "").strip(" ,")
    if not s or len(s) > 60:
        return False
    if re.fullmatch(r"[가-힣]{2,4}", s):
        return ko_name(s)
    if re.search(r"[\d@/:;!?\"“”#&+=<>|_*%$©®™…,]", CRED.sub("", s)):
        return False
    core = CRED.sub("", PREFIX.sub("", s)).strip(" ,")
    if TITLE.search(core):
        return False
    toks = core.split()
    if not 2 <= len(toks) <= 5:
        return False
    caps = navs = 0
    for i, t in enumerate(toks):
        w = t[1:-1] if t.startswith("(") and t.endswith(")") else t
        low = w.lower().rstrip(".")
        if low in CORP or low in stop or low in QUALIFIERS or low in JOB_WORDS:
            return False
        if low in NAV:
            if i == 0:
                return False                    # 'Read More'·'Investor Relations'·'Our Team' — 메뉴 문구는 메뉴 낱말로 시작한다
            navs += 1                           # 'Alice Page'의 성(Page)처럼 뒤에 오는 메뉴 낱말은 이름일 수 있다
        if low in PARTICLES:
            continue
        if not w or not w[0].isupper() or not all(ch.isalpha() or ch in "'’.-" for ch in w):
            return False
        caps += 1
    return caps >= 2 and navs * 2 <= len(toks)


def is_title(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    if not s or len(s) > 160 or len(s.split()) > 18 or HEADINGS.match(s) or not TITLE.search(s):
        return False
    return not SENTENCE.search(s) and not (s.endswith(".") and len(s) > 40)


def clean_title(s):
    s = re.sub(r"\s+", " ", s or "")
    s = re.sub(r"(?i)\b(?:learn|read|view)\s+(?:more|bio|profile)\b.*$", "", s)
    s = re.sub(rf"(?i)\s*\b(?:since\s+\d{{4}}|in\s+{MONTHS}\s+\d{{4}})\b.*$", "", s)
    return s.strip(" ,;:-–—|·•")[:160]


def display(name):
    name = HONORIFIC.sub("", re.sub(r"\s+", " ", name or "").strip(" ,"))
    return name.title() if name.isupper() and not re.search(r"[가-힣]", name) else name


def title_start(t):
    """직함으로 시작하는가: 꾸밈말(Managing·Whole Time·Independent …) 두세 개 뒤에 직함 낱말."""
    toks = t.split()
    i = 0
    while i < len(toks) and i < 3 and toks[i].lower().strip(".,") in QUALIFIERS | {"time", "&", "and"}:
        i += 1
    return bool(TITLE.match(" ".join(toks[i:])))


def split_inline(line, stop=frozenset()):
    """한 줄에 붙은 '이름, 직함'(쉼표·대시·세로줄·쌍점) 또는 '이름 직함'·국문 '직함 이름' → (이름, 직함) 또는 None."""
    m = re.match(r"^(.{3,60}?)\s*(?:,|\||–|—|:|\s-\s)\s*(.+)$", line)
    if m and is_name(m.group(1), stop) and is_title(m.group(2)):
        return m.group(1).strip(), m.group(2).strip()
    toks = line.split()
    for k in range(min(5, len(toks) - 1), 1, -1):
        name, title = " ".join(toks[:k]), " ".join(toks[k:])
        if is_name(name, stop) and is_title(title) and title_start(title):
            return name, title
    m = KO_INLINE.match(line)
    if m:
        name = m.group("n1") or m.group("n2")
        if ko_name(name):
            return name, (m.group("t1") or m.group("t2") or "").strip()
    return None


def classify(lines, stop):
    kinds = []
    for ln in lines:
        if is_name(ln, stop):
            kinds.append("name")
        elif is_title(ln):
            kinds.append("title")
        elif DATE_LINE.match(ln):
            kinds.append("date")
        else:
            kinds.append("other")
    return kinds


def pair_forward(lines, kinds, stop):
    """이름 줄 → (짧은 줄 하나 건너뛰고) 이어지는 직함 줄들 → 이어지는 날짜 줄(임기). [(줄 번호, 이름, 직함들, 날짜들)]"""
    pairs, n = [], len(lines)
    for i, k in enumerate(kinds):
        if k != "name":
            continue
        j = i + 1
        if j < n and kinds[j] == "other" and len(lines[j]) <= 40:
            j += 1
        titles = []
        while j < n and kinds[j] == "title" and len(titles) < MAX_TITLES:
            other = split_inline(lines[j], stop)
            if other and norm(other[0]) != norm(lines[i]):
                break                       # 다음 사람의 'NAME, Title' 줄
            titles.append(lines[j])
            j += 1
        if not titles:
            continue
        dates = []
        while j < n and kinds[j] == "date" and len(dates) < 2:
            dates.append(lines[j])
            j += 1
        pairs.append((i, lines[i], titles, dates))
    return pairs


def pair_reverse(lines, kinds):
    """직함 줄(들) → (짧은 줄 하나 건너뛰고) 이름 줄 — 직함이 먼저 오는 꼴. [(줄 번호, 이름, 직함들, [])]"""
    pairs, n, i = [], len(lines), 0
    while i < n:
        if kinds[i] != "title":
            i += 1
            continue
        titles, j = [], i
        while j < n and kinds[j] == "title" and len(titles) < MAX_TITLES:
            titles.append(lines[j])
            j += 1
        if j < n and kinds[j] == "other" and len(lines[j]) <= 40:
            j += 1
        if j < n and kinds[j] == "name":
            pairs.append((j, lines[j], titles, []))
            i = j + 1
        else:
            i = max(j, i + 1)
    return pairs


def appointed(block):
    """소개글 속 선임 날짜: 'named/appointed/promoted … (직함·role) … in December 2026' — 같은 문장(같은 줄)에 직함이나 role·position이
    있어야 한다(수상·입사 날짜는 빼려고). block은 줄을 '\n'으로 이은 글."""
    for m in APPOINT.finditer(block):
        start = max(block.rfind(". ", 0, m.start()) + 2, block.rfind("\n", 0, m.start()) + 1, m.start() - 120, 0)
        ctx = block[start:m.end()]
        if TITLE.search(ctx) or re.search(r"\b(?:role|position)\b", ctx, re.I):
            w = when(m.group(2))
            if w:
                return w
    return None


def lev(a, b):
    """편집 거리(글자 넣기·빼기·바꾸기)."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def near_same(n1, n2):
    """같은 사람의 오타·표기 차이로 볼 이름: 성(끝 낱말)이 같고 전체가 두 글자 안으로 다름(6자 이상 이름만)."""
    a, b = norm(n1), norm(n2)
    if a == b:
        return True
    if min(len(a), len(b)) < 6 or not a.split() or not b.split() or a.split()[-1] != b.split()[-1]:
        return False
    return lev(a, b) <= 2


def entries(raw, stop=frozenset(), detail=False):
    """경영진 페이지 → {이름: 직함}. detail=True면 (이름→직함, 이름→임기, 이름→{date,end}, 진단 건수). 같은 사람이 두 번 나오면 처음 것."""
    stop = frozenset(stop or ())
    lines = text_lines(raw)
    kinds = classify(lines, stop)
    fwd, rev = pair_forward(lines, kinds, stop), pair_reverse(lines, kinds)
    cards, orient = (fwd, "forward") if len(fwd) >= len(rev) else (rev, "reverse")
    inline = [(i, *hit) for i, (ln, k) in enumerate(zip(lines, kinds)) if k in ("title", "other") for hit in [split_inline(ln, stop)] if hit]
    bios = []
    for i, ln in enumerate(lines):
        m = BIO.match(ln)
        if m and is_name(m.group(1), stop) and TITLE.search(m.group(2)):
            bios.append((i, m.group(1), m.group(2)))
    people, terms, anchor = {}, {}, {}

    def put(i, name, titles, dates=()):
        name = display(name)
        key = norm(name)
        parts = []
        for t in titles:
            t = clean_title(t)
            if t.lower().startswith(name.lower()):
                t = t[len(name):].strip(" ,;:-–—|")
            if t and TITLE.search(t) and t not in parts:
                parts.append(t)
        if not key or key in {norm(k) for k in people} or not parts:
            return
        title = " / ".join(parts)
        if any(near_same(name, k) and norm(v) == norm(title) for k, v in people.items()):
            return                              # 같은 페이지의 같은 직함 오타 이름(Dana/Dnaa Holt) — 처음 것만
        people[name] = " / ".join(parts)
        anchor[name] = i
        if dates:
            terms[name] = " – ".join(dates)

    primary = "bio" if len(bios) > len(cards) + len(inline) else "cards"
    if primary == "bio":
        for i, name, title in bios:
            put(i, name, [title])
    for i, name, titles, dates in cards:
        put(i, name, titles, dates)
    for i, name, title in inline:
        put(i, name, [title])
    if primary == "cards" and not people:
        for i, name, title in bios:
            put(i, name, [title])
    if not detail:
        return people
    dated, marks = {}, sorted(anchor.values())
    for name, i in anchor.items():
        nxt = next((j for j in marks if j > i), len(lines))
        w = appointed("\n".join(lines[i:min(nxt, i + 40)]))
        if not w and terms.get(name):
            w = when(terms[name].split(" – ")[0])
        if w:
            dated[name] = {"date": w[2], "end": w[1].isoformat()}
    return people, terms, dated, {"lines": len(lines), "names": kinds.count("name"), "titles": kinds.count("title"),
                                  "forward": len(fwd), "reverse": len(rev), "orientation": orient, "inline": len(inline),
                                  "bio": len(bios), "primary": primary, "dated": len(dated)}


def is_top(title):
    return any(TOP.search(part.strip()) for part in str(title or "").split(" / "))


def diff(old, new):
    """{이름: 직함} 둘 → (새 이름, 빠진 이름, 직함 바뀜[(이름, 전, 후)])."""
    on = {norm(k): (k, v) for k, v in (old or {}).items()}
    nn = {norm(k): (k, v) for k, v in (new or {}).items()}
    added = [nn[k] for k in nn if k not in on]
    removed = [on[k] for k in on if k not in nn]
    changed = [(nn[k][0], on[k][1], nn[k][1]) for k in nn if k in on and norm(on[k][1]) != norm(nn[k][1])]
    # 이름 철자만 고친 것(오타 수정·표기 변경)은 빠짐+새 이름이 아니다 — 직함이 같으면 없던 일, 다르면 직함 바뀜
    for r in list(removed):
        a = next((x for x in added if near_same(r[0], x[0])), None)
        if a:
            removed.remove(r)
            added.remove(a)
            if norm(r[1]) != norm(a[1]):
                changed.append((a[0], r[1], a[1]))
    return added, removed, changed


def suspicious(base, people, added, removed, changed):
    """꼴 바뀜·덜 읽힘 의심: 절반 아래로 줄었거나, 대부분이 한꺼번에 바뀜."""
    if len(base) >= SHRINK_MIN and len(people) < len(base) * SHRINK:
        return f"이름 {len(base)}→{len(people)} 급감"
    moved = len(added) + len(removed) + len(changed)
    if moved > max(4, 0.6 * max(len(base), len(people))):
        return f"이름·직함 {moved}곳이 한꺼번에 바뀜"
    return None


SOURCES = {
    "prev": "직전 확인 {day} 대비",
    "wayback": "웹 아카이브 {day} 사본 대비 — 그 사이 언제 바뀌었는지는 모름",
    "dated": "첫 확인 — 페이지에 적힌 선임·임기 시작 {day}가 최근 14일 안·앞날",
}


# 12-10: 공식 상업 등기 — 정부 공개 API(키 없음). page.registry = cz-ares | sk-rpo, page.ico = 법인 번호. page.url은 사람이 여는 등기 화면.
# 12-11: 폴란드 법원 등기(KRS) — 법무부 공개 API(키 없음, robots 없음 404 — 탐침 #1613). 전체 발췌(OdpisPelny)에 등기 기록별 날짜와
#        사람마다 들어온·지워진 기록 번호(nrWpisuWprow·nrWpisuWykr)가 있다. 사람 이름은 API가 가린다(첫 글자 + 별표) — 이름 열쇠에 들어온 기록 번호를 붙여 가른다.
REGISTRY_API = {"pl-krs": "https://api-krs.ms.gov.pl/api/krs/OdpisPelny/{ico}?rejestr=P&format=json",
                "cz-ares": "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty-vr/{ico}",
                "sk-rpo": "https://api.statistics.sk/rpo/v1/search?identifier={ico}"}
RPO_ENTITY = "https://api.statistics.sk/rpo/v1/entity/{id}?showHistoricalData=true&showOrganizationUnits=false"
REGISTRY_LABEL = {"cz-ares": "체코 상업 등기(ARES 공공 등기)", "sk-rpo": "슬로바키아 법인 등기(RPO)", "pl-krs": "폴란드 법원 등기(KRS 공개 API)"}
REG_WHEN = {"pl-krs": "등기 기록일"}          # KRS에는 선임일이 없고 그 변경을 적은 등기 기록의 날짜만 있다
# 직함 풀이(등기 원어 뒤 괄호) — 직함 원문은 그대로 둔다
GLOSS = {"jednatel": "등기 이사", "konateľ": "등기 이사", "předseda představenstva": "이사회 의장", "predseda predstavenstva": "이사회 의장",
         "místopředseda představenstva": "이사회 부의장", "podpredseda predstavenstva": "이사회 부의장", "člen představenstva": "이사",
         "člen predstavenstva": "이사", "předseda dozorčí rady": "감사회 의장", "predseda dozornej rady": "감사회 의장",
         "člen dozorčí rady": "감사회 위원", "člen dozornej rady": "감사회 위원", "člen dozorného orgánu": "감사회 위원",
         "místopředseda dozorčí rady": "감사회 부의장", "podpredseda dozornej rady": "감사회 부의장",
         "prezes zarządu": "대표이사", "wiceprezes zarządu": "이사회 부의장", "członek zarządu": "이사", "prokurent": "지배인·대리권자",
         "przewodniczący rady nadzorczej": "감사회 의장", "wiceprzewodniczący rady nadzorczej": "감사회 부의장",
         "zastępca przewodniczącego rady nadzorczej": "감사회 부의장", "członek rady nadzorczej": "감사회 위원", "sekretarz rady nadzorczej": "감사회 서기",
         "prokura": "지배인·대리권자", "prokurista": "지배인·대리권자"}
# 감사회(dozorčí rada·dozorný orgán)·지배인(prokura) 바뀜은 등기 이사(jednatel·konateľ) 교체보다 덜 직접적이라 C
MINOR_ROLE = re.compile(r"dozor|prokur|nadzor", re.I)    # 12-11: 폴란드 감사회(rada nadzorcza)
# 12-11: 주식회사(a.s. — 두산스코다파워) 등기 응답에는 직무 이름이 기관 없이 'předseda'·'místopředseda'·'člen'만 적힌 것도 있다(탐침 #1613 — 지금 기록인지 지난 기록인지는 안 가렸다) — 기관 이름을 붙여 푼다
GENERIC_FN = {"předseda", "místopředseda", "člen"}


def fn_with_organ(fn, org):
    low = str(fn or "").strip().lower()
    if low not in GENERIC_FN:
        return fn
    organ = f"{org.get('nazevOrganu') or ''} {org.get('typOrganu') or ''}".lower()
    if "dozor" in organ:
        return f"{str(fn).strip()} dozorčí rady"
    if "statut" in organ or "představenstvo" in organ:
        return f"{str(fn).strip()} představenstva"
    return fn


def reg_name(given, family):
    """등기 이름(대문자 성 'KIM' 등)을 'Gildong Kim'처럼 — 낱말마다 첫 글자만 크게(두 글자 넘는 대문자 낱말·두 글자 대문자 성)."""
    toks = re.sub(r"\s+", " ", f"{given or ''} {family or ''}").strip().split(" ")
    return " ".join(t.capitalize() if t.isupper() and len(t) > 1 else t for t in toks if t)


def reg_title(raw):
    """등기 직함 원어 + 풀이. 'jednatel A'·'jednatel typu B'(넥센타이어 체코 — 유형별 이사)도 jednatel로 푼다."""
    t = re.sub(r"\s+", " ", str(raw or "")).strip()
    low = t.lower()
    g = GLOSS.get(low) or ("등기 이사" if low.startswith(("jednatel", "konateľ")) else None)
    return f"{t} ({g})" if g else t


def _date(v):
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(v or ""))
    return m.group(1) if m else None


def ares_people(body, today):
    """체코 ARES 공공 등기(VR) 응답 → ({이름: 직함}, {이름: {date, end, registered}}). 지금 유효한 기관·구성원만(지운 날·끝난 날이 지난 것은 뺀다).
    기관: statutarniOrgany(법정 기관 — jednatel·představenstvo)·ostatniOrgany(감사회 등). 구성원 이름은 fyzickaOsoba(문서에는 fyzickaPerson)."""
    people, dated = {}, {}
    recs = [z for z in (body or {}).get("zaznamy") or [] if isinstance(z, dict)] if isinstance(body, dict) else []
    for z in [z for z in recs if z.get("primarniZaznam")] or recs[:1]:
        for org in list(z.get("statutarniOrgany") or []) + list(z.get("ostatniOrgany") or []):
            if not isinstance(org, dict) or (_date(org.get("datumVymazu")) or "9999") <= today:
                continue
            for m in org.get("clenoveOrganu") or []:
                if not isinstance(m, dict) or (_date(m.get("datumVymazu")) or "9999") <= today:
                    continue
                cl = m.get("clenstvi") or {}
                fn, mem = cl.get("funkce") or {}, cl.get("clenstvi") or {}
                if (_date(fn.get("zanikFunkce")) or _date(mem.get("zanikClenstvi")) or "9999") <= today:
                    continue
                fo = m.get("fyzickaOsoba") or m.get("fyzickaPerson") or {}
                po = m.get("pravnickaOsoba") or m.get("pravnickaPerson") or {}
                name = reg_name(fo.get("jmeno"), fo.get("prijmeni")) if fo else re.sub(r"\s+", " ", str(po.get("obchodniJmeno") or "")).strip()
                if not name:
                    continue
                title = reg_title(fn_with_organ(fn.get("nazev"), org) or m.get("nazevAngazma") or org.get("nazevOrganu") or "")
                people[name] = f"{people[name]} / {title}" if name in people and title not in people[name] else title
                start = _date(fn.get("vznikFunkce")) or _date(mem.get("vznikClenstvi"))
                reg = _date(m.get("datumZapisu"))
                if start or reg:
                    dated[name] = {"date": start or reg, "end": max(x for x in (start, reg) if x), **({"registered": reg} if reg and reg != start else {})}
    return people, dated


def rpo_people(body, today):
    """슬로바키아 RPO 법인 응답(entity, 지난 기록 포함) → ({이름: 직함}, {이름: {date, end}}). statutoryBodies 가운데 지금 유효한 것(validTo 없음·앞날)만.
    12-10 탐침(#1606 push): statutoryBodies[].stakeholderType.value(Konateľ·Člen dozorného orgánu)·validFrom·validTo·personName.givenNames·familyNames."""
    people, dated = {}, {}
    for sb in (body or {}).get("statutoryBodies") or [] if isinstance(body, dict) else []:
        if not isinstance(sb, dict) or (_date(sb.get("validTo")) or "9999") <= today:
            continue
        pn = sb.get("personName") or {}
        name = reg_name(" ".join(pn.get("givenNames") or []), " ".join(pn.get("familyNames") or [])) or             re.sub(r"\s+", " ", str(pn.get("formatedName") or sb.get("fullName") or "")).strip()
        if not name:
            continue
        title = reg_title((sb.get("stakeholderType") or {}).get("value") or "")
        people[name] = f"{people[name]} / {title}" if name in people and title not in people[name] else title
        start = _date(sb.get("validFrom"))
        if start and (name not in dated or start > dated[name]["date"]):
            dated[name] = {"date": start, "end": start}
    return people, dated


def ares_ended(body, today):
    """체코 ARES 응답 → {지금 없는 이름: 끝난 날}. 끝난 날 = 직무·구성원 끝(zanikFunkce·zanikClenstvi), 없으면 등기에서 지운 날(datumVymazu).
    지금 유효한 기록이 하나라도 있는 이름은 넣지 않는다(다시 선임된 사람)."""
    now, ended = set(ares_people(body, today)[0]), {}
    recs = [z for z in (body or {}).get("zaznamy") or [] if isinstance(z, dict)] if isinstance(body, dict) else []
    for z in [z for z in recs if z.get("primarniZaznam")] or recs[:1]:
        for org in list(z.get("statutarniOrgany") or []) + list(z.get("ostatniOrgany") or []):
            for m in (org.get("clenoveOrganu") or []) if isinstance(org, dict) else []:
                if not isinstance(m, dict):
                    continue
                cl = m.get("clenstvi") or {}
                fn, mem = cl.get("funkce") or {}, cl.get("clenstvi") or {}
                end = _date(fn.get("zanikFunkce")) or _date(mem.get("zanikClenstvi")) or _date(m.get("datumVymazu")) or _date(org.get("datumVymazu"))
                if not end or end > today:
                    continue
                fo = m.get("fyzickaOsoba") or m.get("fyzickaPerson") or {}
                po = m.get("pravnickaOsoba") or m.get("pravnickaPerson") or {}
                name = reg_name(fo.get("jmeno"), fo.get("prijmeni")) if fo else re.sub(r"\s+", " ", str(po.get("obchodniJmeno") or "")).strip()
                if name and name not in now and end > ended.get(name, ""):
                    ended[name] = end
    return ended


def rpo_ended(body, today):
    """슬로바키아 RPO 법인 기록 → {지금 없는 이름: 가장 늦은 끝난 날(validTo)}."""
    now, ended = set(rpo_people(body, today)[0]), {}
    for sb in (body or {}).get("statutoryBodies") or [] if isinstance(body, dict) else []:
        end = _date(sb.get("validTo")) if isinstance(sb, dict) else None
        if not end or end > today:
            continue
        pn = sb.get("personName") or {}
        name = reg_name(" ".join(pn.get("givenNames") or []), " ".join(pn.get("familyNames") or [])) or \
            re.sub(r"\s+", " ", str(pn.get("formatedName") or sb.get("fullName") or "")).strip()
        if name and name not in now and end > ended.get(name, ""):
            ended[name] = end
    return ended


def _pl_date(v):
    m = re.match(r"(\d{2})\.(\d{2})\.(\d{4})", str(v or "").strip())
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else _date(v)


def _hist(v):
    """KRS 칸 → [(값, 들어온 기록 번호, 지워진 기록 번호)]. 전체 발췌는 기록별 목록, 현재 발췌는 값 하나."""
    items = v if isinstance(v, list) else [v] if v not in (None, "") else []
    return [(x, x.get("nrWpisuWprow"), x.get("nrWpisuWykr")) if isinstance(x, dict) else (x, None, None) for x in items]


def _krs_text(x, *keys):
    if isinstance(x, str):
        return x.strip()
    if isinstance(x, dict):
        for k in keys:
            v = x.get(k)
            t = v.strip() if isinstance(v, str) else _krs_text(v, *keys) if isinstance(v, dict) else ""
            if t:
                return t
    return ""


def _num(v):
    return int(v) if str(v or "").strip().isdigit() else None


KRS_ORGANS = (("reprezentacja", None), ("organNadzoru", "CZŁONEK RADY NADZORCZEJ"), ("prokurenci", "PROKURENT"))


def krs_people(body, today):
    """폴란드 KRS 전체 발췌 → ({이름: 직함}, {이름: {date, end}}, {이름: 끝난 날}, 진단). 2장(dzial2)의 이사회(reprezentacja)·감사회(organNadzoru)·지배인(prokurenci).
    이름 = 'J*** K***** (등기 기록 N번)' — API가 가린 이름에 그 사람이 처음 들어온 기록 번호(같은 가림 꼴을 가르고, 다시 선임되면 새 사람으로 보인다).
    날짜 = 그 기록의 등기 기록일(선임일 아님). 지금 유효 = 성 칸에 지워진 번호가 없는 값이 남아 있음."""
    odpis = (body or {}).get("odpis") or {} if isinstance(body, dict) else {}
    head = odpis.get("naglowekP") or odpis.get("naglowekA") or {}
    entries = {_num(w.get("numerWpisu")): _pl_date(w.get("dataWpisu")) for w in head.get("wpis") or [] if isinstance(w, dict)}
    d2 = (odpis.get("dane") or {}).get("dzial2") or {}
    people, dated, ended = {}, {}, {}
    for key, default in KRS_ORGANS:
        organs = d2.get(key)
        for org in organs if isinstance(organs, list) else [organs] if organs else []:
            if not isinstance(org, dict):
                continue
            members = org.get("sklad") if "sklad" in org else [org] if "nazwisko" in org else []
            for m in members if isinstance(members, list) else []:
                if not isinstance(m, dict):
                    continue
                sur, first = _hist(m.get("nazwisko")), _hist(m.get("imiona"))
                if not sur:
                    continue
                cur = [h for h in sur if not h[2]]
                fcur = [h for h in first if not h[2]] or first
                name = f"{_krs_text(fcur[-1][0], 'imie', 'imiona') if fcur else ''} {_krs_text((cur or sur)[-1][0], 'nazwiskoICzlon', 'nazwisko')}".strip()
                if not name:
                    continue
                intro = min((n for n in (_num(h[1]) for h in sur + first) if n is not None), default=None)
                key_name = f"{name} (등기 기록 {intro}번)" if intro else name
                funcs = _hist(m.get("funkcjaWOrganie"))
                fc = [h for h in funcs if not h[2]] or funcs
                title = reg_title(_krs_text(fc[-1][0], "funkcjaWOrganie") if fc else default or _krs_text(org.get("nazwaOrganu"), "nazwaOrganu"))
                if cur:
                    people[key_name] = f"{people[key_name]} / {title}" if key_name in people and title not in people[key_name] else title
                    day = entries.get(intro)
                    if day:
                        dated[key_name] = {"date": day, "end": day}
                else:
                    gone = max((n for n in (_num(h[2]) for h in sur) if n is not None), default=None)
                    if entries.get(gone) and entries[gone] <= today:
                        ended[key_name] = entries[gone]
    last = max((n for n in entries if n is not None), default=None) if entries else _num(head.get("numerOstatniegoWpisu"))
    diag = {"lastEntry": last, "lastEntryDate": entries.get(last) or _pl_date(head.get("dataOstatniegoWpisu")), "asOf": _pl_date(head.get("stanZDnia"))}
    return people, dated, ended, diag


REGISTRY_RETRY_PAUSE = 10.0
# 12-17: 16:32 실행에서 슬로바키아 RPO가 기아·현대모비스·현대제철 법인 3곳 모두 HTTP 503(곧바로 다시 묻기 몫 2번도 다 씀) — 등기 일시 오류로
# 못 읽은 법인은 다른 페이지를 다 본 뒤 REGISTRY_LATER_WAIT초 쉬고 한 번 더(많아야 REGISTRY_LATER_MAX곳). 호출 제한(429)·거절은 다시 묻지 않고,
# 시간 초과도 다시 묻지 않는다(한 번에 60초 — 등기가 종일 멈춘 날 작업 시간 10분을 넘긴다). 곧바로 끝나는 5xx·연결 끊김만
REGISTRY_LATER_WAIT = 30.0
BLANK_LINES = 10                 # 12-17: 이보다 글 줄이 적으면 '거의 빈 화면'(끝에 한 번 더 — 늘 읽히던 페이지만)
BLANK_HINTS = ("captcha", "verify", "just a moment", "checking your browser", "enable javascript", "access denied", "attention required",
               "cloudflare", "litespeed", "maintenance", "service unavailable", "__next", "id=\"root\"", "id=\"app\"")
REGISTRY_LATER_MAX = 6
REGISTRY_TRANSIENT = re.compile(r"HTTP 5\d\d|ConnectionError|SSLError|RemoteDisconnected|ChunkedEncodingError")
# 12-17: 18:50·19:33 실행에서 슬로바키아 RPO가 HTTP 429(호출 제한). 그날 PR 머지로 이 감시가 25분 사이 세 번 돌았다. 429를 받은 등기는
# 이번 실행에서 다른 법인도 더 부르지 않고(다시 묻기·끝에 다시 묻기도 안 함) 다음 실행에 읽는다
REGISTRY_LIMITED = re.compile(r"HTTP 429")
# 12-17: 그날 머지 push 실행·탐침이 겹쳐 슬로바키아 RPO를 짧은 사이 여러 번 불렀다(18:50·19:33 HTTP 429). 등기는 하루 두 번(06:30·16:50 예약)이면
# 충분하다 — 직전 정상 조회가 REGISTRY_MIN_GAP 안이면 그 결과를 그대로 두고 부르지 않는다(조회 시각은 그때 것). 429를 받은 등기는
# 받은 때부터 REGISTRY_MIN_GAP 동안 '대기'(실패 아님 — 미확인)로 두고 부르지 않는다. 저장 없는 시험 실행(--dry-run)은 직전 결과가 없어 늘 부른다
REGISTRY_MIN_GAP = dt.timedelta(hours=3)
# 한 실행에서 다시 묻는 횟수 상한 — 등기 전체가 멈춘 날 법인 11곳마다 기다리면 작업 시간 10분(평소 3~6분)을 넘는다
REGISTRY_RETRIES = 2


def _get_json(get, url, sleep=None, budget=None):
    """(JSON 또는 None, 오류). sleep과 남은 횟수(budget={"left": n})를 주면 일시 오류(연결 끊김·시간 초과·5xx)에 한 번만 잠시 쉬고 다시 묻는다 —
    12-11 10:59 UTC 슬로바키아 RPO가 503·ReadTimeout으로 기아·모비스·현대제철 법인 3곳을 한꺼번에 '일부 실패'로 만들었다(앞뒤 실행은 정상).
    12-17: HTTP 429(호출 제한)는 다시 묻지 않는다 — 그 등기는 이번 실행에서 더 부르지 않는다(run의 REGISTRY_LIMITED)."""
    for attempt in (0, 1):
        try:
            r = get(url, headers={**page_watch.HEADERS, "Accept": "application/json"}, timeout=60)
        except Exception as e:  # noqa: BLE001
            err, transient = type(e).__name__, True
        else:
            code = getattr(r, "status_code", 0)
            if code == 200:
                break
            err, transient = f"HTTP {code}", 500 <= code < 600
        if attempt or not transient or sleep is None or not budget or budget.get("left", 0) <= 0:
            return None, err
        budget["left"] -= 1
        sleep(REGISTRY_RETRY_PAUSE)
    try:
        return r.json(), None
    except ValueError:
        return None, "JSON 아님"


def registry_fetch(page, *, get, today, sleep=time.sleep, budget=None):
    """등기 API GET → dict(status ok|failed, people, dated, diag, error). 슬로바키아 RPO는 IČO로 찾은 법인 번호로 법인 기록(지난 기록 포함)을 한 번 더."""
    reg, label = page["registry"], REGISTRY_LABEL[page["registry"]]
    body, err = _get_json(get, REGISTRY_API[reg].format(ico=page["ico"]), sleep, budget)
    if err:
        return {"status": "failed", "error": f"{label} {err}"}
    if reg == "sk-rpo":
        ids = [x.get("id") for x in (body or {}).get("results") or [] if isinstance(x, dict) and x.get("id") is not None] if isinstance(body, dict) else []
        if len(ids) != 1:
            return {"status": "failed", "error": f"{label} IČO로 찾은 법인 {len(ids)}곳"}
        sleep(PAUSE)
        body, err = _get_json(get, RPO_ENTITY.format(id=ids[0]), sleep, budget)
        if err:
            return {"status": "failed", "error": f"{label} 법인 기록 {err}"}
    if reg == "pl-krs":
        people, dated, ended, extra = krs_people(body, today)
        return {"status": "ok", "people": people, "dated": dated, "ended": ended, "diag": {"registry": reg, "members": len(people), **extra}}
    people, dated = (ares_people if reg == "cz-ares" else rpo_people)(body, today)
    ended = (ares_ended if reg == "cz-ares" else rpo_ended)(body, today)
    return {"status": "ok", "people": people, "dated": dated, "ended": ended, "diag": {"registry": reg, "members": len(people)}}


# 12-17: 폴란드 법원 등기 일일 변경 목록(Biuletyn) — 그날 등기 기록이 오른 법인 번호 목록(앞 0 없는 숫자 글, 하루 4천~5천 개·월말 수만 개).
# 탐침(12-17 eu-registry-probe url-check): 감시 법인 4곳의 마지막 등기 기록일(HL만도 05-25·LS EV 06-25·현대차 06-30·기아 05-21) 목록에
# 그 번호가 있었다. 공개 API 발췌(OdpisPelny)는 기준일(stanZDnia)이 2주쯤 늦어(12-17 실행: 11-30·12-01) 그 뒤 기록이 안 보인다 —
# 목록으로 '등기 기록이 올랐다'는 것만 하루 만에 먼저 잡는다(무엇이 바뀌었는지는 모름 → B). 발췌가 따라잡으면 그 실행에서 사람 변화가 있었는지 붙인다.
KRS_BULLETIN = "https://api-krs.ms.gov.pl/api/krs/Biuletyn/{day}"
BULLETIN_BACK_DAYS = 7          # 첫 실행·오래 멈춘 뒤 거슬러 읽는 날 수(한 실행 호출 상한 = 이것 + 1)
BULLETIN_SOURCE = "폴란드 법원 등기 일일 변경 목록(KRS Biuletyn)"
PERSON_KINDS = ("added", "removed", "changed", "recent")


def warsaw_today(now):
    """폴란드 날짜 — 06:20 KST 실행은 바르샤바 전날 밤이라 '어제' 목록이 아직 하루 중일 수 있다."""
    try:
        from zoneinfo import ZoneInfo
        return now.astimezone(ZoneInfo("Europe/Warsaw")).date()
    except Exception:  # noqa: BLE001 — 시간대 자료가 없으면 겨울 시각(UTC+1)
        return now.astimezone(dt.timezone(dt.timedelta(hours=1))).date()


def bulletin_hits(body, want):
    """목록 → {법인 번호(int): 기록 수}. 원소는 숫자 글('67315')·숫자 어느 쪽이든."""
    hits = {}
    for x in body:
        try:
            n = int(str(x).strip())
        except ValueError:
            continue
        if n in want:
            hits[n] = hits.get(n, 0) + 1
    return hits


def krs_bulletin(pages, out_pages, events, prev_state, *, now, stamp, get, sleep, budget=None, robots=None, limited=None):
    """폴란드 법원 등기 감시 법인(pl-krs)을 일일 변경 목록에서 찾는다 → (state, 새 이벤트, check). 감시 법인이 없으면 (None, [], None).
    읽는 날: 직전에 읽은 마지막 날(한 번 더 — 읽을 때 하루 중이었을 수 있다)부터 바르샤바 어제까지, 많아야 BULLETIN_BACK_DAYS+1일."""
    want = {}
    for p in pages:
        if p.get("registry") == "pl-krs" and str(p.get("ico") or "").isdigit():
            want[int(p["ico"])] = p
    if not want:
        return None, [], None
    state = dict(prev_state) if isinstance(prev_state, dict) else {}
    yesterday = warsaw_today(now) - dt.timedelta(days=1)
    start = yesterday - dt.timedelta(days=BULLETIN_BACK_DAYS - 1)
    try:
        through = dt.date.fromisoformat(str(state.get("through") or ""))
    except ValueError:
        through = None
    if through and through > start:
        start = min(through, yesterday)
    recs = {r.get("id"): r for r in out_pages}
    new, read, err = [], [], None
    # robots.txt — 등기 페이지와 같은 주인(api-krs.ms.gov.pl)이라 실행의 robots 기억을 같이 쓴다(4xx 없음 = 허용, 5xx·연결 실패는 건너뜀)
    robots = robots if robots is not None else {}
    host = urlparse(KRS_BULLETIN).netloc.lower()
    if host not in robots:
        robots[host] = robots_parser(get, KRS_BULLETIN.format(day=yesterday.isoformat()), sleep=sleep)
    rp, rerr = robots[host]
    if rp is None or not robots_allows(rp, KRS_BULLETIN.format(day=yesterday.isoformat())):
        err = rerr or "robots.txt가 막음 — 읽지 않음"
        yesterday = start - dt.timedelta(days=1)          # 이번 실행은 안 읽는다
    elif "pl-krs" in (limited or {}):                     # 12-17: 같은 등기(KRS)가 이번 실행에서 호출 제한(429)을 줬다
        err = f"호출 제한(HTTP 429) — {limited['pl-krs']} 조회에서 받아 이번 실행은 읽지 않음"
        yesterday = start - dt.timedelta(days=1)          # 이번 실행은 안 읽는다
    day = start
    while day <= yesterday:
        body, e = _get_json(get, KRS_BULLETIN.format(day=day.isoformat()), sleep, budget)
        sleep(PAUSE)
        if e is None and not isinstance(body, list):
            e = "목록 꼴 아님"
        if e:
            err = f"{day.isoformat()} {e}"
            break
        read.append(day.isoformat())
        for ico, n in bulletin_hits(body, want).items():
            p = want[ico]
            eid = f"ldr:{p['id']}:bulletin:{day.isoformat()}"
            r = recs.get(p["id"]) or {}
            d = r.get("diag") or {}
            lag = (f" · 공개 API 발췌는 기준일 {d['asOf']}까지라 이 기록이 아직 안 보임(발췌의 마지막 기록 {d.get('lastEntry')}번 {d.get('lastEntryDate')})"
                   if d.get("asOf") and d["asOf"] < day.isoformat() else "")
            text = (f"{p['label']}: 폴란드 법원 등기(KRS {p['ico']}) 일일 변경 목록에 {day.isoformat()} 등기 기록 {n}건이 올라옴 — "
                    f"무엇이 바뀌었는지(이사회·감사회·지배인·주소·자본·재무제표 제출 등)는 이 목록에 없다{lag} · "
                    f"KRS 검색 화면(wyszukiwarka-krs.ms.gov.pl)의 무료 현재 발췌로 내용 확인")
            old = next((x for x in events if x.get("id") == eid), None)
            if old is not None:              # 같은 날을 다시 읽어 기록 수가 늘면 고친다(처음 읽을 때 하루 중이었던 경우)
                if n > int(old.get("count") or 0) and not old.get("resolved"):
                    old.update(count=n, text=text)
                continue
            new.append({"id": eid, "kind": "entry", "pageId": p["id"], "company": p.get("company"), "label": p["label"],
                        "registry": "pl-krs", "day": day.isoformat(), "count": n, "tier": "B", "text": text,
                        "url": KRS_BULLETIN.format(day=day.isoformat()), "press": [], "detectedAt": stamp, "source": "bulletin"})
        day += dt.timedelta(days=1)
    if read:
        state["through"] = read[-1]
    state["checkedAt"] = stamp
    state["read"] = read
    # 발췌가 따라잡았으면(기준일 ≥ 기록일) 그 법인에서 이 목록 신호 뒤 사람 변화(새 이름·빠진 이름·직함)가 잡혔는지 붙인다
    for x in events + new:
        if x.get("kind") != "entry" or x.get("resolved"):
            continue
        r = recs.get(x.get("pageId")) or {}
        d = r.get("diag") or {}
        if r.get("status") != "ok" or not d.get("asOf") or d["asOf"] < x["day"]:
            continue
        # 사람 변화의 등기 기록일: 새 이름·최근 선임은 들어온 기록일(appointed), 빠진 이름은 지워진 기록일(ended). 직함 바뀜은 어느 기록인지 모른다
        later = [y for y in events + new if y.get("pageId") == x["pageId"] and y.get("kind") in PERSON_KINDS
                 and str(y.get("detectedAt")) >= str(x["detectedAt"])]
        exact = any((y.get("appointed") if y["kind"] in ("added", "recent") else y.get("ended")) == x["day"] for y in later)
        loose = any(y["kind"] == "changed" for y in later)
        seen = bool(d.get("lastEntryDate")) and d["lastEntryDate"] >= x["day"]
        x["resolved"] = {"asOf": d["asOf"], "lastEntry": d.get("lastEntry"), "lastEntryDate": d.get("lastEntryDate"),
                         "people": "exact" if exact else "maybe" if loose else None, "at": stamp}
        if exact:
            tail = "그날 기록으로 이사회·감사회·지배인 변화가 잡힘(같은 법인 항목)"
        elif loose:
            tail = "같은 법인에서 직함 바뀜이 잡힘(어느 날 기록인지는 발췌에 없음 — 같은 법인 항목)"
        elif seen:
            tail = "이사회·감사회·지배인 변화 없음 — 다른 기록(재무제표 제출·주소·자본 등)"
            x["tier"] = "C"
        else:
            tail = "발췌에 그날 기록이 안 보임(목록과 발췌가 다름 — 미확인)"
        x["text"] = f"{x['text']} · 발췌 갱신(기준일 {d['asOf']}, 마지막 기록 {d.get('lastEntry')}번 {d.get('lastEntryDate')}) 뒤: {tail}"
    check = {"source": BULLETIN_SOURCE, "status": "ok" if not err else "partial" if read else "failed", "returned": len(read),
             **({"error": err} if err else {})}
    return state, new, check


def make_events(page, added, removed, changed, stamp, src, day, terms=None, dated=None, note="", ended=None):
    """한 페이지의 변화 → 이벤트(사람마다 하나). src: prev(직전 상태)·wayback(웹 아카이브 사본, B로 낮춤)·dated(첫 확인의 최근 날짜).
    ended(등기만): 빠진 이름의 등기에 적힌 끝난 날 — 오래된 끝(STALE_END_DAYS)·오래된 선임일(STALE_START_DAYS)은 늦게 정리된 옛 기록이라 C."""
    terms, dated, ended = terms or {}, dated or {}, ended or {}
    today = dt.date.fromisoformat(str(stamp)[:10])
    old_end = (today - dt.timedelta(days=STALE_END_DAYS)).isoformat()
    old_start = (today - dt.timedelta(days=STALE_START_DAYS)).isoformat()
    reg = bool(page.get("registry"))
    head = page["label"] if reg else f"{page['label']} 공식 페이지"
    where = REG_WHEN.get(page.get("registry"), "등기에 적힌 선임일") if reg else "페이지에 적힌 선임·임기 시작"
    since = f"({SOURCES[src].format(day=day or '날짜 미상').replace('페이지에 적힌 선임·임기 시작', where)}{note})"

    def extra(name):
        bits = []
        if dated.get(name):
            d = dated[name]
            bits.append(f"{where} {d['date']}" + (f"(등기일 {d['registered']})" if d.get("registered") else ""))
        if terms.get(name):
            bits.append(f"임기 {terms[name]}")
        return "".join(f" · {b}" for b in bits)

    out = []
    for name, title in added:
        if src == "dated":           # 첫 확인이라 새로 올라온 이름인지는 모른다 — 적힌 날짜만 말한다
            out.append({"kind": "recent", "name": name, "title": title, "text": f"{head}에 적힌 최근 선임: {name} — 「{title}」{extra(name)} {since}"})
            continue
        out.append({"kind": "added", "name": name, "title": title, "text": f"{head}에 새 이름: {name} — 「{title}」{extra(name)} {since}"})
    for name, title in removed:
        end = f" · 등기에 적힌 끝난 날 {ended[name]}" if reg and ended.get(name) else ""
        out.append({"kind": "removed", "name": name, "title": title, "text": f"{head}에서 빠진 이름: {name}(직전 직함 「{title}」){end} {since}",
                    **({"ended": ended[name]} if reg and ended.get(name) else {})})
    for name, before, after in changed:
        out.append({"kind": "changed", "name": name, "title": after, "before": before,
                    "text": f"{head}의 직함 바뀜: {name} — 「{before}」 → 「{after}」{extra(name)} {since}"})
    for e in out:
        top = is_top(e["title"]) or is_top(e.get("before"))
        h = hashlib.sha1(f"{page['id']}|{norm(e['name'])}|{e['kind']}|{norm(e['title'])}".encode()).hexdigest()[:10]
        # 12-10: 직원 전체가 실린 팀 페이지(OCI Energy 54명 등)는 대표급이 아닌 변화를 page.minor 등급(보통 C — 참고)으로 내린다
        minor = page.get("minor") if page.get("minor") in ("B", "C") else "B"
        if reg and MINOR_ROLE.search(f"{e['title']} {e.get('before') or ''}") and not top:
            minor = "C"                                  # 감사회 위원·지배인 바뀜은 참고
        if reg:
            e.update(registry=page["registry"], terms=["법인장"], either=["법인장", "선임", "교체", "인사", "부임"])
            if page["registry"] == "pl-krs":
                e["masked"] = True                       # 이름은 폴란드 등기 공개 API가 가림 — 실명은 KRS 검색 화면의 무료 발췌
        e.update(id=f"ldr:{page['id']}:{h}", pageId=page["id"], company=page.get("company"), label=page["label"], url=page["url"],
                 press=list(page.get("press") or []), detectedAt=stamp, source=src, baselineDate=day, top=top,
                 tier=("B" if top else minor) if src == "wayback" else ("A" if top else minor))   # 웹 아카이브 비교는 바뀐 날을 모른다
        if dated.get(e["name"]):
            e["appointed"] = dated[e["name"]]["date"]
        # 12-11: 등기가 오래전 끝난 직무를 늦게 지우거나 옛 기록을 새로 올린 경우 — 등기에 적힌 날짜가 오래되면 참고(C), 날짜는 글에 그대로
        stale = None
        if reg and src == "prev":
            if e["kind"] == "removed" and e.get("ended") and e["ended"] < old_end:
                stale = f"등기에 적힌 끝난 날 {e['ended']} — 오래전 끝난 기록이 이제 정리된 것으로 보임"
            elif e["kind"] == "added" and dated.get(e["name"]) and dated[e["name"]]["end"] < old_start:
                stale = f"등기에 적힌 선임일 {dated[e['name']]['date']} — 옛 기록이 새로 나타난 것으로 보임"
        if stale:
            e.update(tier="C", stale=stale, text=f"{e['text']} — 참고: {stale}")
    if src == "prev":
        pair_swaps(out)
    return out


def top_roles(title):
    """직함에서 대표급 자리 낱말({정규화: 그 자리가 적힌 조각}) — 'SEVP, DL Chemical / Chairman of the Board' → {'chairman': 'Chairman of the Board'}."""
    roles = {}
    for part in str(title or "").split(" / "):
        m = TOP.search(part.strip())
        if m:
            roles.setdefault(re.sub(r"\s+", " ", m.group(0)).lower(), part.strip())
    return roles


def pair_swaps(out):
    """12-19 운영: Kraton 이사회 의장 교체(Joongshik Suh 빠짐·Kilsu Kim 새로, 둘 다 「Chairman of the Board」)가 대표급 A 두 줄로 따로 올라
    알림·보도 대조가 두 번 갔다. 한 페이지 한 실행에서 같은 대표급 자리 하나에 빠진 이름 하나·새 이름 하나뿐이면 교체로 묶는다 — 새 이름 줄에
    전임을 붙이고(replaces), 빠진 이름 줄은 참고(C)로 내려 그 줄을 가리킨다(replacedBy). 같은 자리에 둘 이상이면 묶지 않는다(누가 누구 뒤인지 모름)."""
    adds = [(e, top_roles(e["title"])) for e in out if e["kind"] == "added" and e.get("top")]
    rems = [(e, top_roles(e["title"])) for e in out if e["kind"] == "removed" and e.get("top")]
    for key in sorted({k for _, r in adds for k in r} & {k for _, r in rems for k in r}):
        a = [(e, r) for e, r in adds if key in r]
        b = [(e, r) for e, r in rems if key in r]
        if len(a) != 1 or len(b) != 1 or a[0][0].get("replaces") or b[0][0].get("replacedBy"):
            continue
        (new, nr), (gone, _) = a[0], b[0]
        new["replaces"] = {"name": gone["name"], "title": gone["title"], "id": gone["id"]}
        new["text"] += f" — 같은 자리(「{nr[key]}」)에서 같은 때 빠진 이름: {gone['name']} — 교체로 보임"
        gone.update(replacedBy=new["id"], tier="C" if gone["tier"] in ("A", "B") else gone["tier"],
                    text=f"{gone['text']} — 참고: 같은 자리 새 이름 {new['name']} 줄에 교체로 묶음")


def pair_stored_swaps(events):
    """12-20 운영: pair_swaps(12-19)는 새로 잡힌 변화에만 돌아, 그 전에 저장된 12-18 Kraton 의장 교체 두 줄(Kilsu Kim 새로·Joongshik Suh 빠짐)은
    여전히 대표급 A 두 줄로 남았다 — 저장된 직전 상태 비교 줄도 같은 페이지·같은 실행(detectedAt)끼리 묶어 다시 맞춘다(이미 묶인 줄은 그대로)."""
    groups = {}
    for e in events:
        if e.get("source") == "prev" and e.get("kind") in ("added", "removed") and e.get("top") and e.get("pageId"):
            groups.setdefault((e["pageId"], e.get("detectedAt")), []).append(e)
    for group in groups.values():
        if len(group) > 1:
            pair_swaps(group)


# 12-11: 본사 뉴스룸 공식 RSS(page.feed='rss') — 한국 언급과 인사 낱말이 함께 있는 보도자료만 올린다(기자 승인 '전부 업데이트' ④ 본사 인사 발표 감시).
# 12-11 탐침(#1613): GM 옛 미디어 RSS·르노그룹 미디어 /feed/는 robots가 막고, BMW 프레스클럽 /{지역}/rss는 HTML이 왔다 —
# BMW는 프레스클럽 안내 화면에 적힌 공식 RSS 주소(pressclub/p/…/rss.html)를 쓴다. 메르세데스-벤츠·폭스바겐·혼다 본사는 공식 RSS를 찾지 못했다.
FEED_HEADERS = {**page_watch.HEADERS, "Accept": "application/rss+xml, application/xml;q=0.9, text/xml;q=0.9, */*;q=0.5"}
KOREA_WORD = re.compile(r"\bkorea|\bkorean\b|\bseoul\b|corée|coréen|südkorea|코리아|한국", re.I)
PEOPLE_WORD = re.compile(r"\bappoint\w*|\bnamed\b|\bnames\b|\bnominat\w*|\bsucceed\w*|\bsuccessor\b|\btakes? over\b|\bpersonnel\b|"
                         r"\b(?:management|leadership|executive|organi[sz]ational) changes?\b|\bnew (?:ceo|president|head|managing director|chief)\b|"
                         r"ernannt|personalie|übernimmt|\bnommée?\b|\bnomination\b|인사|선임|임명|부임", re.I)
FEED_KEEP = 400                              # 본 보도자료 열쇠를 이만큼 기억(다시 올리지 않게)
# 12-11: BMW는 프레스클럽(press.bmwgroup.com)이 새 뉴스룸(newsroom.bmwgroup.com)으로 넘어가 옛 RSS가 화면(HTML)으로 바뀌었다 — 새 뉴스룸은
# RSS가 없고 robots.txt가 사이트맵(global·emea·apac·americas)을 알려 준다(Crawl-delay 5). feed='sitemap'이면 사이트맵의 새 보도자료 주소(최근 14일)를
# 한 실행 ARTICLE_MAX개까지 열어 본문에서 인사 낱말 앞뒤 300자 안에 한국 언급이 있는 것만 올린다(B).
ARTICLE_MAX = 10                             # 12-11 첫 실행: 14일 안 새 주소가 글로벌 65·아시아태평양 29개(수정일이 바뀐 옛 보도자료 포함) — 6개씩이면 며칠 밀려 10개로
SKIP_SEG = {"media-library", "media", "photos", "photo", "videos", "video", "downloads", "download", "press-kits", "press-kit"}
PEOPLE_STRICT = re.compile(r"\bappoint\w*|\bsucceed\w*|\bsuccessor\b|\btakes? over (?:as|the|from)\b|\bpersonnel\b|"
                           r"\b(?:management|leadership|executive|board) changes?\b|\bnew (?:ceo|president|head|managing director|chief executive)\b|"
                           r"\bnamed (?:as )?(?:the )?(?:new )?(?:ceo|president|head|managing director|chief)\b|ernannt|personalie|übernimmt die leitung|"
                           r"\bnommée?\b|신임\s*(?:대표|사장|CEO|본부장|법인장)|선임(?:했|됐|한|된|하기로)|임명(?:했|됐|한|된)|부임|인사 발령|임원 인사", re.I)


def feed_items(raw):
    """RSS(item)·Atom(entry) → [{id, title, link, date, text}]. RSS가 아니면(HTML 등) None."""
    import email.utils
    import xml.etree.ElementTree as ET
    if not raw or len(raw) > 5_000_000:
        return None
    try:
        root = ET.fromstring(raw.encode("utf-8") if isinstance(raw, str) else raw)
    except ET.ParseError:
        return None
    if root.tag.rsplit("}", 1)[-1].lower() not in ("rss", "feed", "rdf"):    # 잘 짜인 HTML도 XML로 읽힐 수 있다 — 뿌리가 RSS·Atom이어야
        return None
    atom = "{http://www.w3.org/2005/Atom}"
    out = []
    for it in list(root.iter("item")) + list(root.iter(f"{atom}entry")):
        def tx(*names):
            for n in names:
                el = it.find(n)
                if el is not None and (el.text or "").strip():
                    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", el.text))).strip()
            return ""
        link = tx("link")
        if not link:
            el = it.find(f"{atom}link")
            link = el.get("href", "") if el is not None else ""
        raw_date, day = tx("pubDate", f"{atom}updated", f"{atom}published"), None
        if raw_date:
            try:
                day = email.utils.parsedate_to_datetime(raw_date).astimezone(KST).date().isoformat()
            except (TypeError, ValueError, IndexError):
                day = _date(raw_date)
        title = tx("title", f"{atom}title")
        out.append({"id": tx("guid", f"{atom}id") or link or title, "title": title, "link": link, "date": day,
                    "text": tx("description", f"{atom}summary")[:2000]})
    return [x for x in out if x["id"]]


# 12-17: 아우디 미디어센터 사이트맵은 18MB(주소 4만여 개 — 사진 주소가 대부분)라 8MB 상한에 걸린다. 32MB까지 읽는다.
SITEMAP_MAX_BYTES = 32_000_000


def url_key(url):
    """날짜 없는 사이트맵의 '본 주소' 지문(12자) — 주소 수천 개를 기억해도 상태가 가볍게."""
    return hashlib.sha1(str(url).encode("utf-8")).hexdigest()[:12]


def sitemap_urls(raw, prefix):
    """사이트맵(urlset) → [(주소, 게시·수정일)] — 경로가 prefix로 시작하는 보도자료만(미디어·내려받기 경로·첫 화면 뺌). urlset이 아니면 None."""
    import xml.etree.ElementTree as ET
    if not raw or len(raw) > SITEMAP_MAX_BYTES:
        return None
    try:
        root = ET.fromstring(raw.encode("utf-8") if isinstance(raw, str) else raw)
    except ET.ParseError:
        return None
    if root.tag.rsplit("}", 1)[-1] != "urlset":
        return None
    ns = root.tag[:-len("urlset")]
    out = []
    for u in root.iter(f"{ns}url"):
        loc = (u.findtext(f"{ns}loc") or "").strip()
        path = urlparse(loc).path
        segs = [x for x in path.strip("/").split("/") if x]
        if not loc or not path.startswith(prefix) or path.rstrip("/") == prefix.rstrip("/") or any(x in SKIP_SEG for x in segs):
            continue
        out.append((loc, _date(u.findtext(f"{ns}lastmod"))))
    return out


# 12-17: 보도자료 화면 끝의 '관련 글' 묶음(Explore more 등)에 다른 글의 첫머리가 붙어, 현대차 유럽 뉴스룸 「울산 EV 공장 준공」이
# 관련 글 머리의 'appointed'로 인사 보도자료가 됐다 — 본문 뒤 관련 글 묶음 머리부터는 보지 않는다. 바뀌면 FEED_RULE을 올린다
# 3(12-17): 본문은 <body> 안에서만(<head>의 <title>·메타 글이 본문 앞에 붙어 제목이 두 번 보였다), 자사 법인 뉴스룸(korea=false)의 대목은
#           제목 뒤 본문 첫머리 — 현대차 유럽 뉴스룸 첫 항목(12-17)의 대목이 '제목 . 제목 Skip to main content 17.'뿐이었다. 다시 읽으면 대목도 새로 쓴다
# 4(12-17): 대목 첫머리의 공유 단추 글('E-Mail Facebook Twitter LinkedIn' — 현대차 유럽 뉴스룸 운영 첫 항목)은 뗀다
# 5(12-20): 문단·목록 칸 경계를 ' · '로 남긴다 — HMETC 인사 보도자료(12-17) 대목이 요약 목록 두 줄을 'in Europe HMETC will'처럼
#           한 문장으로 붙여 보였다. 다시 읽으면 대목도 새로 쓴다
FEED_RULE = 5
SHARE_HEAD = re.compile(r"^(?:(?:e-?mail|facebook|twitter|x|linkedin|whatsapp|xing|instagram|youtube|share|teilen|partager|print|drucken|"
                        r"copy link|link kopieren|download|pdf)\s*[|·•/]?\s+)+", re.I)
RELATED_HEAD = re.compile(r"(?i)\b(?:explore more|related (?:articles|news|stories|press releases|content|posts)|"
                          r"you (?:may|might) also (?:like|be interested)|"
                          r"weitere (?:artikel|meldungen|pressemitteilungen|beiträge|news)|ähnliche (?:artikel|meldungen)|das könnte sie auch interessieren|"
                          r"à lire aussi|articles similaires|sur le même sujet|lees ook|zobacz (?:także|też)|další články|související články|관련 기사|관련 보도자료)\b")
LEAD_CHARS = 700                 # 자사 법인 뉴스룸(korea=false)은 제목·첫머리에서만 인사 낱말을 본다
RECHECK_MAX = 10                 # 규칙이 바뀐 뒤 한 실행에 다시 읽는 옛 항목 수


BLOCK_END = re.compile(r"(?i)<br\s*/?>|</(?:p|li|h[1-6]|div|dt|dd|tr|td|th|blockquote|figcaption|section|article|ul|ol|main)\s*>")


def block_joins(text):
    """칸 경계 표시(\x01) → 앞 글이 마침표·물음표·느낌표·쌍점으로 끝나면 빈칸, 아니면 ' · '. 겹친 경계·앞뒤 경계는 하나로·없앤다."""
    text = re.sub(r"\s*(?:\x01\s*)+", "\x01", text).strip("\x01 ")
    return re.sub(r"([.!?:;。])?\x01", lambda m: f"{m.group(1)} " if m.group(1) else " · ", text).strip()


def article_text(raw):
    """보도자료 화면 → (제목, 본문 글). 제목은 og:title, 없으면 <title>. 본문은 제목이 나온 뒤 '관련 글' 묶음 머리 앞까지."""
    raw = raw if isinstance(raw, str) else (raw or b"").decode("utf-8", "replace")
    m = re.search(r"<meta[^>]+property=[\"']og:title[\"'][^>]+content=[\"']([^\"']+)", raw, re.I) or re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
    title = re.sub(r"\s+", " ", htmllib.unescape(m.group(1))).strip() if m else ""
    body = re.sub(r"(?is)<head\b[^>]*>.*?</head\s*>", " ", raw)     # 12-17: <title>·메타 글은 본문이 아니다
    body = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header|aside)\b[^>]*>.*?</\1\s*>", " ", body)
    body = BLOCK_END.sub(" \x00 ", body)                          # 12-20: 문단·목록 칸 경계는 대목에서 보이게
    text = re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", body).replace("\x00", "\x01")))
    text = block_joins(text)[:60000]
    start = text.find(title[:60]) if len(title) >= 12 else -1
    # 제목을 본문에서 못 찾으면 앞 1/3(남은 메뉴·안내 글)은 건너뛰고 찾는다 — 관련 글 묶음은 보통 화면 끝에 있다
    cut = RELATED_HEAD.search(text, (start if start >= 0 else len(text) // 3) + 200)
    return title[:200], (text[:cut.start()] if cut else text)


def article_lead(title, text):
    """제목이 본문에 다시 나온 곳부터 LEAD_CHARS자(없으면 앞에서부터 — 남은 메뉴 글을 감안해 조금 더)."""
    start = text.find(title[:60]) if len(title) >= 12 else -1
    return text[start: start + len(title) + LEAD_CHARS] if start >= 0 else text[:LEAD_CHARS + 300]


def korea_personnel(title, text, need_korea=True):
    """인사 낱말 앞뒤 300자 안에 한국 언급 → (낱말, 대목) 또는 None.
    need_korea=False(12-17): 출입처 자사 해외 법인 뉴스룸(현대차 유럽 등)은 법인 인사 자체가 출입처 인사라 한국 언급을 따지지 않는다."""
    # 자사 법인 뉴스룸은 한국 언급 조건이 없는 대신 제목·첫머리에서만 본다(본문 깊은 곳의 지나가는 'appointed'는 인사 보도자료가 아니다)
    lead = "" if need_korea else article_lead(title, text)
    blob = f"{title} . {text}" if need_korea else f"{title} . {lead}"
    for m in PEOPLE_STRICT.finditer(blob):
        win = blob[max(0, m.start() - 300): m.end() + 300]
        if not need_korea:
            # 12-17: 자사 법인 뉴스룸은 인사 낱말이 보통 제목에 있다 — 대목은 제목 뒤 본문 첫머리(제목을 두 번 싣지 않게)
            after = lead[len(title):] if len(title) >= 12 and lead.startswith(title[:60]) else lead
            after = SHARE_HEAD.sub("", re.sub(r"\s+", " ", after).strip(" ·")).strip(" ·")
            return m.group(0), after or re.sub(r"\s+", " ", win).strip()
        if KOREA_WORD.search(win):
            return m.group(0), re.sub(r"\s+", " ", win).strip()
    return None


def release_text(page, day, title, loc, hit, need_korea):
    """본사 보도자료 이벤트 글 — 새 항목과 규칙이 바뀐 뒤 다시 읽은 항목이 같은 꼴."""
    where = "둘레에 한국 언급" if need_korea else "대목(출입처 자사 법인 뉴스룸)"
    return (f"{page['label']} 보도자료({day or '날짜 없음 — 처음 본 주소'}): 「{(title or loc)[:160]}」 — 인사 낱말 '{hit[0]}' {where}: "
            f"«{hit[1][:240]}»")


def feed_events(page, items, seen, first, stamp, recent_from):
    """처음 보는 보도자료 가운데 한국 언급 + 인사 낱말 → 이벤트(B). 첫 확인은 기준선 — 14일 안 보도자료만."""
    out = []
    for it in items:
        blob = f"{it['title']} {it['text']}"
        if it["id"] in seen or not (KOREA_WORD.search(blob) and PEOPLE_WORD.search(blob)):
            continue
        if first and not (it["date"] and it["date"] >= recent_from):
            continue
        words = []
        for m in PEOPLE_WORD.finditer(blob):
            if m.group(0).lower() not in words:
                words.append(m.group(0).lower())
        h = hashlib.sha1(f"{page['id']}|{it['id']}".encode()).hexdigest()[:10]
        out.append({"id": f"ldr:{page['id']}:{h}", "kind": "release", "name": it["title"][:160], "title": "본사 보도자료",
                    "text": f"{page['label']} 보도자료({it['date'] or '날짜 미상'}): 「{it['title'][:160]}」 — 한국 언급·인사 낱말({', '.join(words[:3])})",
                    "tier": "B", "top": False, "pageId": page["id"], "company": page.get("company"), "label": page["label"],
                    "url": it["link"] or page["url"], "press": list(page.get("press") or []), "detectedAt": stamp, "source": "feed",
                    "published": it["date"], "terms": ["대표", "선임"], "either": ["대표", "사장", "선임", "교체", "인사", "부임"]})
    return out


ROBOTS_RETRY_WAIT = 5.0   # 12-17: robots.txt 연결 끊김 한 번으로 BMW 뉴스룸 두 곳이 그 실행 통째로 미확인 — 곧바로 한 번만 더


# 12-17: robots.txt 4xx 가운데 406(요청 꼴 탓 — ORSR이 탐침 머리에 406을 줬는데 실제로는 발췌를 막는 robots.txt가 있었다)과
# 429(호출 제한 — 구글도 서버 오류로 본다)는 '없음 = 허용'이 아니라 미확인으로 보고 이번 실행은 그 누리집을 부르지 않는다
ROBOTS_UNKNOWN = (406, 429)


def robots_parser(get, url, sleep=time.sleep):
    """(파서 또는 'allow-all' 또는 None, 오류). robots.txt 4xx는 없음 = 허용(RFC 9309, 406·429 빼고), 5xx·406·429·연결 실패는 이번 실행 건너뜀.
    연결 끊김·시간 초과는 ROBOTS_RETRY_WAIT초 뒤 한 번만 더 묻는다(5xx·4xx는 받은 대로)."""
    p = urlparse(url)
    r = None
    for attempt in (1, 2):
        try:
            r = get(f"{p.scheme}://{p.netloc}/robots.txt", headers=page_watch.HEADERS, timeout=30)
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 2 or not re.search(r"ConnectionError|Timeout|RemoteDisconnected|ChunkedEncodingError", type(e).__name__):
                return None, f"robots.txt {type(e).__name__}"
            sleep(ROBOTS_RETRY_WAIT)
    code = getattr(r, "status_code", 0)
    if 400 <= code < 500 and code not in ROBOTS_UNKNOWN:
        return "allow-all", None
    if code != 200:
        return None, f"robots.txt HTTP {code}"
    rp = urllib.robotparser.RobotFileParser()
    rp.srr_text = getattr(r, "text", "") or ""
    rp.parse(rp.srr_text.splitlines())
    return rp, None


def robots_allows(rp, url):
    """12-17: 파이썬 3.12 robotparser(처음 맞는 규칙·'*' 글자 그대로)와 RFC 9309(가장 긴 규칙·패턴)가 모두 허용해야 허용."""
    if rp == "allow-all":
        return True
    return (all(rp.can_fetch(a, url) for a in AGENTS) and rp.can_fetch("*", url)
            and robots_rfc.allowed_both(getattr(rp, "srr_text", ""), AGENTS, url))


def stop_words(page):
    words = re.findall(r"[^\W\d_]{3,}", f"{page.get('label', '')} {page.get('company', '')}")
    return frozenset(w.lower() for w in words if not re.search(r"[가-힣]", w)) | frozenset(w.lower() for w in page.get("stop", []))


def same_page(want, got):
    """같은 페이지: 주소가 같거나(page_watch 규칙), 같은 호스트에서 언어 경로만 붙거나 빠진 꼴(/x/y → /en/x/y)."""
    if page_watch.same_page(want, got):
        return True
    (h1, p1), (h2, p2) = page_watch.page_key(want), page_watch.page_key(got)
    lang = re.compile(r"^/[a-z]{2}(?:-[a-z]{2})?(?=/)")
    return h1 == h2 and bool(p1) and bool(p2) and (lang.sub("", p1) == lang.sub("", p2))


# 12-11: 회사 화면 ↔ 등기 짝(page.pair = 짝 페이지 id — 한쪽에만 적어도 양쪽으로 본다). 한쪽만 바뀐 변화를 표시한다:
# 등기만 바뀌면 회사 발표·화면 수정 전일 수 있고, 회사 화면만 바뀌면 등기가 늦게 반영되는 것이 보통이다.
DEGREES = {"ing", "mgr", "bc", "dr", "judr", "mudr", "rndr", "phdr", "doc", "prof", "mba", "phd", "dipl", "csc", "drsc", "mr", "ms",
           "mrs", "sir"}


def _toks(name):
    return [t for t in norm(name).split() if t not in DEGREES]


def same_person(a, b):
    """두 출처의 같은 사람: 성·이름 순서(Kim Jae-hoon ↔ Jaehoon Kim)·띄어쓰기·붙임표·학위(Ing.·Mgr.)가 달라도, 한쪽에 가운데 이름이 더 있어도 같다."""
    ta, tb = _toks(a), _toks(b)
    if not ta or not tb:
        return False

    def forms(t):
        return {"".join(t), "".join(t[1:] + t[:1]), "".join(t[-1:] + t[:-1])}
    if forms(ta) & forms(tb) or near_same(a, b):
        return True
    return len(ta) != len(tb) and min(len(ta), len(tb)) >= 2 and {ta[0], ta[-1]} == {tb[0], tb[-1]}


def pair_map(pages):
    out = {}
    for p in pages.values():
        if p.get("pair") in pages:
            out[p["id"]] = p["pair"]
            out.setdefault(p["pair"], p["id"])
    return out


def annotate_pairs(events, out_pages, pages, stamp):
    """짝이 있는 페이지의 변화(등기는 등기 이사 — 감사회·지배인 뺌, 회사 화면은 대표급만 — 등기에는 법정 기관만 오르므로)에 짝 쪽 상태를 붙인다(매 실행 다시 — 짝이 따라오면 바뀜).
    state: has(짝에도 있음)·missing(짝엔 아직 없음)·still(짝엔 아직 남아 있음)·gone(짝에서도 빠짐)·unknown. first = 처음 붙였을 때 상태."""
    pairs, cur = pair_map(pages), {p["id"]: p for p in out_pages}
    for e in events:
        other = pairs.get(e.get("pageId"))
        if not other or e.get("kind") not in ("added", "recent", "removed") or not (e.get("registry") or e.get("top")):
            continue
        if e.get("registry") and MINOR_ROLE.search(str(e.get("title") or "")):
            continue                                   # 감사회·지배인은 회사 경영진 화면에 없는 것이 보통 — 짝 비교 안 함
        o = cur.get(other) or {}
        people = o.get("people") or {}
        if pages[other].get("registry"):
            people = {n: t for n, t in people.items() if not MINOR_ROLE.search(str(t))}
        if not people:
            state = "unknown"
        else:
            has = any(same_person(e.get("name"), n) for n in people)
            state = ("still" if has else "gone") if e["kind"] == "removed" else ("has" if has else "missing")
        prev = e.get("pair") if isinstance(e.get("pair"), dict) else {}
        e["pair"] = {"id": other, "label": pages[other].get("label") or other, "registry": bool(pages[other].get("registry")),
                     "state": state, "first": prev.get("first") or state, "checkedAt": stamp,
                     **({"basis": "짝 페이지 직전 정상 상태"} if people and o.get("status") != "ok" else {})}


def pair_rows(pages, out_pages):
    """짝마다 지금 명단 대조: 등기 이사(법정 기관 — 감사회·지배인 뺌) 가운데 회사 화면에 없는 이름, 회사 화면 대표급 가운데 등기에 없는 이름."""
    cur, rows = {p["id"]: p for p in out_pages}, []
    for site in pages.values():
        reg = pages.get(site.get("pair") or "")
        if not reg or site.get("registry") or not reg.get("registry"):
            continue
        sp = (cur.get(site["id"]) or {}).get("people") or {}
        rp = {n: t for n, t in ((cur.get(reg["id"]) or {}).get("people") or {}).items() if not MINOR_ROLE.search(str(t))}   # 등기 이사(법정 기관)만
        if not sp or not rp:
            rows.append({"site": site["id"], "registry": reg["id"], "company": site.get("company"), "siteLabel": site.get("label"),
                         "registryLabel": reg.get("label"), "status": "미확인(한쪽 명단 없음)"})
            continue
        reg_only = [n for n in rp if not any(same_person(n, m) for m in sp)]
        top_only = [n for n, t in sp.items() if is_top(t) and not any(same_person(n, m) for m in rp)]
        ok = (cur.get(site["id"]) or {}).get("status") == "ok" and (cur.get(reg["id"]) or {}).get("status") == "ok"
        rows.append({"site": site["id"], "registry": reg["id"], "company": site.get("company"), "siteLabel": site.get("label"),
                     "registryLabel": reg.get("label"), "status": "ok" if ok else "직전 정상 상태 포함", "registryCount": len(rp),
                     "onSite": len(rp) - len(reg_only), "registryOnly": reg_only, "siteTopOnly": top_only})
    return rows


def fingerprint(people):
    return hashlib.sha1("|".join(sorted(norm(k) for k in people)).encode()).hexdigest()[:8] if people else "-"


def run(pages, *, now, previous=None, get=None, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    stamp = now.isoformat(timespec="seconds")
    recent_from = (now - dt.timedelta(days=RECENT_DAYS)).date().isoformat()
    prev_pages = {p.get("id"): p for p in (previous or {}).get("pages", []) if isinstance(p, dict)}
    keep_from = (now - dt.timedelta(days=KEEP_EVENTS_DAYS)).isoformat(timespec="seconds")
    events = [e for e in (previous or {}).get("events", []) if isinstance(e, dict) and str(e.get("detectedAt", "")) >= keep_from]
    pair_stored_swaps(events)
    have = {e.get("id") for e in events}
    robots = {}
    out_pages = []

    def add(new):
        for e in new:
            if e["id"] not in have:
                events.append(e)
                have.add(e["id"])

    retry_budget = {"left": REGISTRY_RETRIES}   # 등기 일시 오류에 다시 묻는 횟수(실행 전체)
    limited = {}                                 # 호출 제한(429)을 준 등기 → 그 법인 이름(이번 실행은 더 부르지 않는다)
    queue, later, slept = list(pages), [], False
    for p in queue:                                  # 등기 일시 오류로 못 읽은 법인은 끝에 한 번 더(queue 뒤에 붙인다)
        again = p.get("_again") is True
        if again:
            p = {k: v for k, v in p.items() if k != "_again"}
            if p.get("registry") in limited:         # 그 사이 같은 등기가 호출 제한(429)을 줬다 — 첫 시도의 실패 줄을 두고 다시 묻지 않는다
                for r in out_pages:
                    if r.get("id") == p["id"] and r.get("status") == "failed":
                        r["error"] = f"{r.get('error')}(끝에 다시 묻지 않음 — 그 사이 이 등기가 호출 제한(HTTP 429))"
                continue
            if not slept:
                sleep(REGISTRY_LATER_WAIT)
                slept = True
            out_pages[:] = [r for r in out_pages if r.get("id") != p["id"]]   # 첫 시도의 실패 줄은 바꾼다
        rec = {k: p[k] for k in ("id", "company", "label", "url", "press", "feed") if p.get(k)}
        rec["checkedAt"] = stamp
        old = prev_pages.get(p["id"]) or {}

        def keep_old(**kw):
            rec.update(kw)
            if old.get("people"):
                rec.update(people=old["people"], terms=old.get("terms") or {}, dated=old.get("dated") or {}, lastOk=old.get("lastOk"),
                           parser=old.get("parser"))
            # 12-17: 본사 뉴스룸은 robots 조회 실패 같은 한 번의 실패에도 본 주소 기억을 이어 간다(잃으면 다음 실행이 같은 글을 다시 연다)
            for key in ("seen", "known"):
                if old.get(key) and key not in rec:
                    rec[key] = old[key]
            rec["count"] = len(rec.get("people") or {})
            out_pages.append(rec)

        reg = p.get("registry")
        if reg and not again and old:
            def _at(x):
                try:
                    t = dt.datetime.fromisoformat(str(x or ""))
                except ValueError:
                    return None
                return t if t.tzinfo else None
            last, hit = _at(old.get("checkedAt")), _at(old.get("limitedAt"))
            if old.get("status") == "ok" and last and dt.timedelta(0) <= now - last < REGISTRY_MIN_GAP:
                out_pages.append({**old, "reused": True})          # 직전 정상 조회를 그대로(조회 시각도 그때 것)
                continue
            if old.get("limited") and hit and dt.timedelta(0) <= now - hit < REGISTRY_MIN_GAP:
                until = (hit + REGISTRY_MIN_GAP).astimezone(KST)
                # 12-19: 이 문구는 다음 실행까지 화면에 남는다(토 09:21 쉼이 끝난 뒤에도 일요일 06:30 실행 전까지 '09:21 뒤 다시') —
                # 지난 시각을 약속처럼 읽히지 않게 쉬는 끝 시각과 '다음 실행에 다시'를 나눠 적는다
                gap_h = int(REGISTRY_MIN_GAP.total_seconds() // 3600)
                keep_old(status="waiting", reason=f"{REGISTRY_LABEL[reg]} 호출 제한(HTTP 429) 뒤 {gap_h}시간 쉼({until:%m-%d %H:%M}까지) — 다음 실행에 다시",
                         limited=True, limitedAt=old["limitedAt"])
                continue
        fetch_url = REGISTRY_API[reg].format(ico=p["ico"]) if reg else p["url"]   # 등기는 API 주소의 robots.txt를 본다
        host = urlparse(fetch_url).netloc.lower()
        if host not in robots:
            robots[host] = robots_parser(get, fetch_url, sleep=sleep)
            sleep(PAUSE)
        rp, rerr = robots[host]
        if rp is None:
            keep_old(status="failed", error=rerr)
            continue
        if not robots_allows(rp, fetch_url):
            keep_old(status="failed", error="robots.txt가 막음 — 읽지 않음")
            continue
        if p.get("feed") == "sitemap":     # 12-11: 본사 뉴스룸 사이트맵 — 새 보도자료 주소를 열어 본문에서 한국 + 인사
            if not robots_allows(rp, p["sitemap"]):
                keep_old(status="failed", error="robots.txt가 사이트맵을 막음 — 읽지 않음")
                continue
            delay = max(PAUSE, (rp.crawl_delay("*") or 0) if not isinstance(rp, str) else 0,
                        robots_rfc.crawl_delay(getattr(rp, "srr_text", ""), AGENTS) if not isinstance(rp, str) else 0)
            try:
                r = get(p["sitemap"], headers=FEED_HEADERS, timeout=90)
                code, raw = getattr(r, "status_code", 0), getattr(r, "content", None) or getattr(r, "text", "")
            except Exception as e:  # noqa: BLE001
                code, raw = None, type(e).__name__
            urls = sitemap_urls(raw, p.get("prefix") or "/") if code == 200 else None
            if urls is None:
                rec.update(status="failed", error=f"사이트맵 HTTP {code}" if code != 200 else "사이트맵(urlset) 아님 — 미확인", seen=old.get("seen") or [], count=0,
                           **({"known": old["known"]} if old.get("known") else {}))
                out_pages.append(rec)
                continue
            seen = list(old.get("seen") or [])
            have_seen = set(seen)
            known = set(old.get("known") or [])
            if p.get("undated"):
                # 12-17: 날짜(lastmod)가 없는 사이트맵(르노그룹 미디어 글 2,642개) — 주소 지문으로 처음 본 주소만 연다.
                # 첫 확인(기억 없음)은 기준선: 지금 주소를 모두 기억하고 열지 않는다(옛 보도자료를 새것으로 올리지 않게)
                if not known:
                    keys = sorted({url_key(u) for u, _ in urls})
                    rec.update(status="ok", seen=seen[-FEED_KEEP:], known=keys, count=0, found=len(urls), lastOk=stamp,
                               fp=fingerprint({u: 1 for u, _ in urls}),
                               diag={"feed": "sitemap", "items": len(urls), "latest": None, "read": 0, "matched": 0, "new": 0, "pending": 0,
                                     "failedReads": 0, "baseline": len(keys)})
                    out_pages.append(rec)
                    continue
                todo = [(u, d) for u, d in urls if url_key(u) not in known and u not in have_seen]
            else:
                todo = sorted([(u, d) for u, d in urls if u not in have_seen and d and d >= recent_from], key=lambda x: x[1], reverse=True)
            need_korea = p.get("korea", True) is not False
            # 12-17: 판정 규칙(FEED_RULE)이 바뀌기 전에 올린 이 페이지의 보도자료 항목은 한 번 다시 읽어 지금 규칙으로 다시 본다 —
            # 이제 맞지 않으면 내린다(잘못 올린 항목이 14일 동안 남지 않게). 한 실행 RECHECK_MAX개까지
            retracted = 0
            for e in [e for e in events if e.get("pageId") == p["id"] and e.get("source") == "sitemap" and e.get("rule") != FEED_RULE][:RECHECK_MAX]:
                if not e.get("url") or not robots_allows(rp, e["url"]):
                    continue
                sleep(delay)
                try:
                    a = get(e["url"], headers=page_watch.HEADERS, timeout=60)
                except Exception:  # noqa: BLE001
                    continue
                if getattr(a, "status_code", 0) != 200:
                    continue
                title, text = article_text(getattr(a, "text", "") or "")
                hit = korea_personnel(title, text, need_korea)
                if hit:
                    e["rule"] = FEED_RULE
                    e["text"] = release_text(p, e.get("published"), title or e.get("name"), e["url"], hit, need_korea)   # 대목도 지금 규칙으로
                else:
                    events.remove(e)
                    have.discard(e["id"])
                    retracted += 1
            new, done, bad = [], [], 0
            for loc, day in todo[:ARTICLE_MAX]:
                if not robots_allows(rp, loc):
                    done.append(loc)
                    continue
                sleep(delay)
                try:
                    a = get(loc, headers=page_watch.HEADERS, timeout=60)
                except Exception:  # noqa: BLE001
                    bad += 1
                    continue
                if getattr(a, "status_code", 0) != 200:
                    bad += 1
                    continue
                done.append(loc)
                title, text = article_text(getattr(a, "text", "") or "")
                hit = korea_personnel(title, text, need_korea)
                if hit:
                    h = hashlib.sha1(f"{p['id']}|{loc}".encode()).hexdigest()[:10]
                    new.append({"id": f"ldr:{p['id']}:{h}", "kind": "release", "name": (title or loc)[:160], "title": "본사 보도자료",
                                "text": release_text(p, day, title, loc, hit, need_korea),
                                "tier": "B", "top": False, "pageId": p["id"], "company": p.get("company"), "label": p["label"], "url": loc,
                                "press": list(p.get("press") or []), "detectedAt": stamp, "source": "sitemap", "published": day, "rule": FEED_RULE,
                                "terms": ["대표", "선임"], "either": ["대표", "사장", "선임", "교체", "인사", "부임"]})
            add(new)
            seen += [u for u in done if u not in have_seen]
            if p.get("undated"):
                # 지금 사이트맵에 있는 주소 가운데 이미 알던 것 + 이번에 읽은 것(못 읽은 것은 다음 실행에 다시) — 빠진 주소는 저절로 잊는다
                done_keys = {url_key(u) for u in done}
                rec["known"] = sorted({k for k in (url_key(u) for u, _ in urls) if k in known or k in done_keys})
            days = sorted(d for _, d in urls if d)
            rec.update(status="ok" if not bad else "partial", seen=seen[-FEED_KEEP:], count=0, found=len(urls), lastOk=stamp,
                       fp=fingerprint({u: 1 for u, _ in urls}),
                       diag={"feed": "sitemap", "items": len(urls), "latest": days[-1] if days else None, "read": len(done), "matched": len(new),
                             "new": len(new), "pending": max(0, len(todo) - ARTICLE_MAX), "failedReads": bad, **({"retracted": retracted} if retracted else {})},
                       **({"note": f"보도자료 화면 {bad}개 못 읽음 — 다음 실행에 다시(미확인)"} if bad else {}))
            out_pages.append(rec)
            continue
        if p.get("feed"):            # 12-11: 본사 뉴스룸 RSS — 사람 명단이 아니라 처음 보는 보도자료
            try:
                r = get(p["url"], headers=FEED_HEADERS, timeout=60)
                code, raw = getattr(r, "status_code", 0), getattr(r, "content", None) or getattr(r, "text", "")
            except Exception as e:  # noqa: BLE001
                code, raw = None, f"{type(e).__name__}"
            sleep(PAUSE)
            items = feed_items(raw) if code == 200 else None
            if items is None:
                rec.update(status="failed", error=f"HTTP {code}" if code != 200 else "RSS 아님(HTML 등) — 미확인", seen=old.get("seen") or [], count=0)
                out_pages.append(rec)
                continue
            seen = list(old.get("seen") or [])
            new = feed_events(p, items, set(seen), not seen, stamp, recent_from)
            add(new)
            seen += [it["id"] for it in items if it["id"] not in set(seen)]
            days = sorted(it["date"] for it in items if it["date"])
            rec.update(status="ok", seen=seen[-FEED_KEEP:], count=0, found=len(items), lastOk=stamp, fp=fingerprint({it["id"]: 1 for it in items}),
                       diag={"feed": p["feed"], "items": len(items), "matched": sum(1 for it in items if KOREA_WORD.search(f"{it['title']} {it['text']}")
                                                                                      and PEOPLE_WORD.search(f"{it['title']} {it['text']}")),
                             "new": len(new), "latest": days[-1] if days else None},
                       baseline={"source": "없음(첫 확인 — 14일 안 보도자료만)" if not old.get("seen") else "직전 확인까지 본 보도자료", "date": None, "count": len(old.get("seen") or [])})
            out_pages.append(rec)
            continue
        if reg:
            if reg in limited:
                keep_old(status="waiting", reason=f"{REGISTRY_LABEL[reg]} 호출 제한(HTTP 429) — {limited[reg]} 조회에서 받아 이번 실행은 더 묻지 않음",
                         limited=True, limitedAt=stamp)
                continue
            res = registry_fetch(p, get=get, today=now.date().isoformat(), sleep=sleep, budget=retry_budget)
            sleep(PAUSE)
            if res["status"] != "ok":
                if REGISTRY_LIMITED.search(str(res.get("error") or "")):
                    limited[reg] = p.get("label") or p.get("company") or p["id"]
                    keep_old(status="failed", error=res["error"] + (f"(끝에 {REGISTRY_LATER_WAIT:.0f}초 뒤 다시 물었을 때)" if again else "")
                             + f" — 이 등기는 {REGISTRY_MIN_GAP.seconds // 3600}시간 쉼", limited=True, limitedAt=stamp)
                    continue
                if not again and len(later) < REGISTRY_LATER_MAX and REGISTRY_TRANSIENT.search(str(res.get("error") or "")):
                    later.append(p["id"])
                    queue.append({**p, "_again": True})
                keep_old(status="failed", error=res["error"] + (f"(끝에 {REGISTRY_LATER_WAIT:.0f}초 뒤 다시 물어도 실패)" if again else ""))
                continue
            if again:
                rec["laterRetry"] = True             # 끝에 다시 물어 읽음
            res["final"] = p["url"]
            stop = frozenset()
            people, terms, dated, diag = res["people"], {}, res["dated"], res["diag"]
            ended = res.get("ended") or {}
        else:
            res = page_watch.fetch(p["url"], get=get)
            sleep(PAUSE)
            if res["status"] != "ok":
                if not again and len(later) < REGISTRY_LATER_MAX and REGISTRY_TRANSIENT.search(str(res.get("error") or "")):
                    later.append(p["id"])
                    queue.append({**p, "_again": True})
                keep_old(status="failed", error=res["error"] + (f"(끝에 {REGISTRY_LATER_WAIT:.0f}초 뒤 다시 물어도 실패)" if again else ""))
                continue
            if not same_page(p["url"], res["final"]):
                keep_old(status="partial", note="다른 주소로 넘어감 — 페이지 없어짐·이전 의심, 비교 안 함", finalUrl=res["final"])
                continue
            stop = stop_words(p)
            people, terms, dated, diag = entries(res["html"], stop, detail=True)
            ended = {}
            if not people:
                # 12-17: Sun Metals 경영진 화면이 두 실행 연달아 '줄 2'(탐침·시험 실행은 줄 105 — 일시 응답) — 무엇이 왔는지 건수·표지만 남긴다(글·이름 없음)
                html_low = res["html"][:200000].lower()
                diag = {**diag, "bytes": len(res["html"]),
                        "hint": [k for k in BLANK_HINTS if k in html_low][:4]}
        rec.update(found=len(people), top=sum(1 for t in people.values() if is_top(t)), diag=diag, fp=fingerprint(people))
        # 12-17: 늘 읽히던 화면이 한 번 거의 빈 채(글 줄 BLANK_LINES 미만)로 왔다(16:45 Sun Metals 경영진 '줄 2' — 앞 6번은 줄 105) —
        # 일시 장애·확인 화면일 수 있어 끝에 한 번 더 본다(등기 일시 오류와 같은 줄, 많아야 REGISTRY_LATER_MAX곳)
        if (not people and not reg and not again and old.get("people") and len(later) < REGISTRY_LATER_MAX
                and int((diag or {}).get("lines") or 0) < BLANK_LINES):
            later.append(p["id"])
            queue.append({**p, "_again": True})
        if not people:
            # 12-19: 12-19 13:48 push 실행에서 Sun Metals 경영진 화면이 다시 '줄 2'(응답 11956바이트 — 직전 예약 실행들은 줄 105·이름 5)로
            # 왔는데 수집 상태에는 '이번 실행 처음 실패'만, 메모에는 '나중에 불러오는 꼴이거나 꼴이 바뀜'만 보였다 — 늘 읽히던 화면이
            # 거의 빈 채로 온 것은 그렇게 적는다(지난 명단은 그대로 두고 비교하지 않는다)
            lines = int((diag or {}).get("lines") or 0)
            if not reg and old.get("people") and lines < BLANK_LINES:
                marks = (diag or {}).get("hint") or []
                note = (f"늘 읽히던 화면이 거의 빈 채로 옴(글 줄 {lines} · 지난번 이름 {len(old['people'])}명"
                        + (f" · 표지 {', '.join(marks)}" if marks else "") + ") — 일시 응답·확인 화면일 수 있음, 지난 명단 그대로 · 다음 실행에 다시")
            else:
                note = ("등기 구성원 0 — 응답 꼴이 바뀌었을 수 있음(미확인)" if reg else
                        "이름·직함 0 — 화면이 나중에 불러오는 꼴이거나 꼴이 바뀜(미확인)")
            keep_old(status="partial", note=note + (f"(끝에 {REGISTRY_LATER_WAIT:.0f}초 뒤 다시 봐도 같음)" if again else ""))
            continue
        if again and not reg:
            rec["laterRetry"] = True                 # 끝에 다시 봐서 읽음
        if old.get("people") and old.get("parser") == PARSER:
            added, removed, changed = diff(old["people"], people)
            why = suspicious(old["people"], people, added, removed, changed)
            note = ""
            if why:
                runs = int(old.get("suspectRuns") or 0) + 1
                if runs < ACCEPT_AFTER:
                    keep_old(status="partial", note=f"{why} — 꼴 바뀜·덜 읽힘 의심, 올리지 않음({runs}/{ACCEPT_AFTER})", suspectRuns=runs)
                    continue
                note = f" · {why} 뒤 {ACCEPT_AFTER}회 연속 같은 결과"
            add(make_events(p, added, removed, changed, stamp, "prev", str(old.get("lastOk") or "")[:10], terms, dated, note, ended))
        else:
            # 첫 확인(또는 추출 규칙이 바뀐 뒤): 기준선. 페이지에 적힌 선임·임기 시작일이 최근 14일 안·앞날인 사람은 새 항목(AGENTS.md).
            if old.get("people"):
                rec["rebaseline"] = f"추출 규칙 판 {old.get('parser') or 0}→{PARSER} — 기준선 다시"
            fresh = [(n, t) for n, t in people.items() if dated.get(n) and dated[n]["end"] >= recent_from]
            for n, t in fresh:
                add(make_events(p, [(n, t)], [], [], stamp, "dated", dated[n]["date"], terms, dated))
            if reg:   # 등기는 공식 기록 — 웹 아카이브 사본과 비교하지 않는다
                rec["baseline"] = {"source": "없음(첫 확인 — 상업 등기)", "date": None, "count": 0}
                rec.update(status="ok", people=people, terms=terms, dated=dated, count=len(people), lastOk=stamp, finalUrl=res["final"], parser=PARSER)
                out_pages.append(rec)
                continue
            wb_day, wb_html = page_watch.wayback(p["url"], (now - dt.timedelta(days=BASELINE_DAYS)).strftime("%Y%m%d"), get=get)
            sleep(PAUSE)
            wb_people = entries(wb_html, stop) if wb_html else {}
            young = bool(wb_day) and wb_day >= (now - dt.timedelta(days=BASELINE_MAX_AGE)).date().isoformat()
            rec["baseline"] = {"source": "웹 아카이브 사본" if wb_people and young else "없음(첫 확인)", "date": wb_day if wb_people else None,
                               "count": len(wb_people)}
            if wb_people and not young:
                rec["baseline"]["note"] = f"{BASELINE_MAX_AGE}일보다 오래된 사본 — 기준으로 안 씀"
            elif wb_people:
                added, removed, changed = diff(wb_people, people)
                why = suspicious(wb_people, people, added, removed, changed)
                if why:
                    rec["baseline"]["note"] = f"{why} — 웹 아카이브 사본과 꼴이 달라 비교 안 함"
                else:
                    shown = {norm(n) for n, _ in fresh}          # 날짜로 이미 올린 사람은 겹쳐 올리지 않는다
                    add(make_events(p, [a for a in added if norm(a[0]) not in shown], removed,
                                    [c for c in changed if norm(c[0]) not in shown], stamp, "wayback", wb_day, terms, dated))
        rec.update(status="ok", people=people, terms=terms, dated=dated, count=len(people), lastOk=stamp, finalUrl=res["final"], parser=PARSER)
        out_pages.append(rec)
    bulletin, b_new, b_check = krs_bulletin(pages, out_pages, events, (previous or {}).get("krsBulletin"), now=now, stamp=stamp, get=get,
                                            sleep=sleep, budget=retry_budget, robots=robots, limited=limited)
    add(b_new)
    by_id = {p["id"]: p for p in pages}
    annotate_pairs(events, out_pages, by_id, stamp)
    pairs = pair_rows(by_id, out_pages)
    events.sort(key=lambda e: e.get("detectedAt", ""), reverse=True)
    bad = [p for p in out_pages if p.get("status") != "ok"]
    # radar_today 수집 상태 줄(digest.mjs는 checks의 실패를 '일부 실패 N건(…) — 해당 부분 0건은 미확인'으로 적는다)
    checks = [{"source": p.get("label") or p["id"], "status": "ok"} if p.get("status") == "ok" else
              {"source": p.get("label") or p["id"], "status": "waiting", "reason": p.get("reason") or "대기"} if p.get("status") == "waiting" else
              {"source": p.get("label") or p["id"], "status": p.get("status") or "failed", "error": p.get("error") or p.get("note") or "미확인"}
              for p in out_pages]
    if b_check:
        checks.append(b_check)
    status = "failed" if out_pages and len(bad) == len(out_pages) else "partial" if bad or (b_check and b_check["status"] != "ok") else "complete"
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "pages": out_pages, "checks": checks, "events": events[:300], "pairs": pairs,
            **({"krsBulletin": bulletin} if bulletin is not None else {}),
            "rules": ["공식 경영진 페이지의 이름·직함 변화는 인사 발표가 아니다 — 발령일·사유·후임은 회사 확인.",
                      "첫 확인은 기준선이다(페이지에 적힌 선임·임기 시작일이 최근 14일 안·앞날인 사람만 새 항목). "
                      "웹 아카이브 사본과 비교한 변화는 그 사이 언제 바뀌었는지 모른다(B).",
                      "열리지 않은 페이지·이름 0인 페이지는 변화 없음이 아니라 미확인.",
                      "이름 수가 절반 아래로 줄거나 대부분이 한꺼번에 바뀌면 꼴 바뀜으로 보고, 3회 연속 같을 때만 받아들인다.",
                      "상업 등기에서 빠진 이름의 끝난 날이 90일보다, 새 이름의 선임일·등기일이 180일보다 오래되면 옛 기록 정리로 보고 참고(C)로 둔다.",
                      "회사 화면과 등기가 짝인 법인은 변화가 한쪽에만 있으면 '한쪽만 바뀜'으로 적는다 — 등기만 바뀌면 회사 발표·화면 수정 전일 수 있고, "
                      "회사 화면만 바뀌면 등기가 늦게 반영되는 것이 보통이다.",
                      "본사 뉴스룸은 한국 언급과 인사 낱말이 함께 있는 보도자료만 올린다(B — RSS는 제목·요약, 사이트맵은 본문의 인사 낱말 앞뒤 300자 안). "
                      "사이트맵은 최근 14일 새 보도자료를 새것부터 한 실행 10개까지 연다(못 연 것은 다음 실행). 한국 법인 인사인지·발령일은 원문·회사 확인.",
                      "폴란드 등기 일일 변경 목록(Biuletyn)에 감시 법인 번호가 오르면 '등기 새 기록'(B)으로 올린다 — 무엇이 바뀌었는지는 모른다. "
                      "공개 API 발췌가 기준일을 따라잡으면 사람 변화가 있었는지 붙이고, 없으면 참고(C)로 내린다."]}


def page_line(p):
    """공개 로그용 한 줄 — 이름·직함 없이 상태·건수·지문만."""
    d = p.get("diag") or {}
    b = p.get("baseline") or {}
    moved = f" → {p['finalUrl']}" if p.get("status") != "ok" and p.get("finalUrl") else ""   # 회사 공개 주소(이름 아님)
    if p.get("feed"):                 # 본사 뉴스룸 RSS·사이트맵 — 건수·날짜만(보도자료 제목·주소는 찍지 않는다)
        return (f"{p['id']} {p.get('status')}{'(' + p['error'] + ')' if p.get('error') else ''}{'(' + p['note'] + ')' if p.get('note') else ''}"
                f" · 보도자료 {d.get('items', 0)}(최근 {d.get('latest')})"
                + (f" · 이번에 연 화면 {d.get('read', 0)}(남은 {d.get('pending', 0)}·실패 {d.get('failedReads', 0)})" if d.get("feed") == "sitemap" else "")
                + f" · 한국·인사 {d.get('matched', 0)} · 새로 올림 {d.get('new', 0)} · 지문 {p.get('fp', '-')}"
                + (f" · 날짜 없는 사이트맵 기준선 {d['baseline']}개(이번엔 안 엶)" if d.get("baseline") else "")
                + (f" · 바뀐 규칙으로 다시 보고 내림 {d['retracted']}" if d.get("retracted") else "")
                + (f" · 기준 {b.get('source')} {b.get('count', 0)}건" if b else ""))
    return (f"{p['id']} {p.get('status')}{'(' + p['error'] + ')' if p.get('error') else ''}{'(' + p['note'] + ')' if p.get('note') else ''}"
            f"{'(' + p['reason'] + ')' if p.get('reason') else ''}{'(직전 조회 ' + str(p.get('checkedAt'))[5:16] + ' 결과 그대로)' if p.get('reused') else ''}{moved}"
            f" · 이번에 읽은 이름 {p.get('found', 0)}(대표급 {p.get('top', 0)}) · 지문 {p.get('fp', '-')}"
            + (f" · 등기 {d.get('registry')} 구성원 {d.get('members')}"
               + (f" · 마지막 등기 기록 {d.get('lastEntry')}번 {d.get('lastEntryDate')} · API 기준일 {d.get('asOf')}" if d.get("lastEntry") else "")
               if d.get("registry") else
               f" · 줄 {d.get('lines')}·이름꼴 {d.get('names')}·직함꼴 {d.get('titles')}·앞뒤 {d.get('forward')}/{d.get('reverse')}"
               f"·한줄 {d.get('inline')}·문장 {d.get('bio')}·{d.get('primary')}·날짜 {d.get('dated')}"
               + (f" · 응답 {d['bytes']}바이트{' · 표지 ' + '/'.join(d['hint']) if d.get('hint') else ''}" if d.get("bytes") is not None else "")
               if d else "")
            + (f" · 기준 {b.get('source')} {b.get('date') or ''} {b.get('count', 0)}명{' — ' + b['note'] if b.get('note') else ''}" if b else "")
            + (f" · {p['rebaseline']}" if p.get("rebaseline") else "")
            + (" · 끝에 다시 물어 읽음" if p.get("laterRetry") else ""))


def summary(doc):
    new = [e for e in doc.get("events", []) if e.get("detectedAt") == doc.get("generatedAt")]
    pages = doc.get("pages", [])
    pairs = doc.get("pairs") or []
    odd = sum(1 for r in pairs if r.get("registryOnly") or r.get("siteTopOnly"))
    one_side = sum(1 for e in doc.get("events", []) if (e.get("pair") or {}).get("state") in ("missing", "still"))
    kb = doc.get("krsBulletin") or {}
    kc = next((c for c in doc.get("checks", []) if c.get("source") == BULLETIN_SOURCE), None)
    # 12-17: 폴란드 등기 일일 변경 목록 — 읽은 날·이번에 잡힌 감시 법인 기록 수만(법인 번호·이름은 안 찍는다)
    kline = (f" · 폴란드 등기 일일 목록 {kc['status']}(읽은 날 {', '.join(d[5:] for d in kb.get('read') or []) or '없음'}"
             f"{' · ' + kc['error'] if kc.get('error') else ''}) 감시 법인 새 기록 {sum(1 for e in new if e.get('kind') == 'entry')}건" if kc else "")
    reused, waiting = sum(1 for p in pages if p.get("reused")), sum(1 for p in pages if p.get("status") == "waiting")
    return (f"상태 {doc.get('status')} · 페이지 {len(pages)}(정상 {sum(1 for p in pages if p.get('status') == 'ok')}"
            f"{f' — 등기 직전 결과 그대로 {reused}' if reused else ''}{f' · 등기 호출 제한 대기 {waiting}' if waiting else ''}) · "
            f"이번 새 변화 {len(new)}(A {sum(1 for e in new if e.get('tier') == 'A')})"
            + (f" · 짝 비교 {len(pairs)}(명단 엇갈림 {odd}) · 한쪽만 바뀐 변화 {one_side}" if pairs else "") + kline)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="저장하지 않고 페이지별 상태·건수만")
    ap.add_argument("--only", default="", help="쉼표로 가른 페이지 id만(--dry-run과 함께 — 새 페이지 격리 검증, 12-17)")
    args = ap.parse_args()
    pages = [p for p in json.loads(WATCH.read_text(encoding="utf-8"))["pages"] if p.get("active", True)]
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    if only:
        if not args.dry_run:
            sys.exit("--only는 --dry-run과 함께만 — 일부 페이지만 저장하면 나머지 페이지 상태가 지워진다")
        pages = [p for p in pages if p["id"] in only]
        missing = only - {p["id"] for p in pages}
        if missing:
            sys.exit(f"--only: 없는 페이지 id {sorted(missing)}")
    now = dt.datetime.now(KST)
    if args.dry_run:
        doc = run(pages, now=now)
        print(f"::notice title=leadership-watch(dry-run)::{summary(doc)}")
        for p in doc["pages"]:
            print(f"::notice title=leadership-page::{page_line(p)}")
        return
    import private_store
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get(FEED, token)
        except private_store.StoreError as e:
            print(f"::warning title=leadership-watch-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    doc = run(pages, now=now, previous=previous)
    print(f"::notice title=leadership-watch::{summary(doc)}")
    for p in doc["pages"]:
        print(f"::notice title=leadership-page::{page_line(p)}")
    if not token:
        print("::warning title=leadership-watch-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed" and not previous:
        sys.exit("경영진 페이지 전부 실패 — 저장하지 않음(0건 아님)")
    status = private_store.put(FEED, doc, token)
    print(f"::notice title=leadership-watch-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
