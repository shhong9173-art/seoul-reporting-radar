"""인도 상장 법인 공시 — 현대차 인도법인(Hyundai Motor India Limited, NSE 상장)의 거래소 공시(기자 전용 저장소 india-filings).

- 원천: NSE 공시 RSS(nsearchives.nseindia.com/content/RSS/Online_announcements.xml, 전 상장사 최신 공시 약 1,400건).
  11-03 탐침 141~142: www.nseindia.com robots.txt는 전체 허용, nsearchives는 robots.txt 없음(404). 정직한 이름(UA)으로 열림.
  BSE API는 Access Denied(403)라 쓰지 않는다(머리글 바꿔 우회하지 않음).
- 항목: 회사 이름(title)·첨부 PDF 주소(link)·설명('… |SUBJECT: 공시 종류')·게시 시각(IST, '03-Nov-2026 17:30:45').
  11-03 실제 항목: 「Hyundai Motor India Limited has informed the Exchange about Transcript |SUBJECT: Analysts/Institutional Investor Meet…」.
- 등급: 인수·합병·설비·공장·생산능력·로열티·특수관계 거래 낱말 A, 이사회 결과·보도자료·임원 변경·신용등급·규정 30조 공시 등 B,
  녹취록·거래 제한 기간·신문 공고·애널리스트 미팅 안내·매달 판매 보도자료(12-01) 등 C. A·B는 첨부 PDF 첫머리 글자(600자)를 붙인다(하루 몇 건).
- 첫 실행은 기준선(목록에만, 이벤트 없음). RSS는 최신 약 1,400건뿐이라 실행 사이에 밀려난 공시는 못 볼 수 있다(덮는 시간 폭을 기록).
- 현대차 인도법인은 현대차 자회사(별도 상장사)다 — 레이더에는 '현대차(인도 법인)'으로 적고, 기사에는 인도법인으로 구분해 쓴다.
- 결과는 기자 전용 저장소로만. 공개 로그는 건수만. 조회 실패는 0건이 아니라 미확인.
"""
from __future__ import annotations

import datetime as dt
import io
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
SCHEMA = "india_filings/v1"
RSS = "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; exchange announcements)"}
PAUSE = 3.0
KEEP_DAYS = 120
PDF_MAX = 4          # 한 실행에 첨부 PDF를 읽는 최대 수
COMPANIES = [("현대차(인도 법인)", re.compile(r"^Hyundai Motor India\b", re.I))]
A_WORDS = re.compile(r"acqui|amalgamat|merger|scheme of arrangement|expansion|capacity|new plant|plant|commencement of (?:commercial )?production|"
                     r"capital expenditure|capex|royalt|related party|joint venture|investment in", re.I)
C_WORDS = re.compile(r"transcript|trading window|newspaper|analysts?/institutional investor meet|investor meet|investor presentation|"
                     r"loss of share|duplicate share|certificate under reg|reg(?:ulation)? 74|copy of newspaper|audio recording|"
                     r"shareholders? meeting|postal ballot|book closure|record date|esop|esos|"
                     # 11-21: '…Change In the address of the Corporate Office of the RTA'(명의개서 대리인 주소 변경)가 B — 주주 사무 대리인 공지는 일상
                     r"\bRTA\b|registrar (?:and|&) (?:share )?transfer agent|share transfer agent|investor complaints?|compliance certificate|"
                     r"reg(?:ulation)?\.? ?40\s*\(\s*9\s*\)|reg(?:ulation)?\.? ?7\s*\(\s*3\s*\)|"
                     # 12-01: 「…Achieves Total Monthly Sales of 70,550 units in November 2026」(매달 1일 판매 보도자료)가 B·단독 데스크 후보로 떴다 —
                     # 같은 시각 모든 매체에 배포되는 정기 판매 실적이라 참고(C). 공장·설비 낱말이 같이 있으면 A가 먼저다
                     r"monthly sales|sales of [\d,]+\s*units|\bsales (?:figures|numbers|update)\b", re.I)


def ist_time(s):
    try:
        return dt.datetime.strptime((s or "").strip(), "%d-%b-%Y %H:%M:%S").replace(tzinfo=IST)
    except ValueError:
        return None


def items_of(xml_bytes):
    root = ET.fromstring(xml_bytes)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("RSS 아님")
    out = []
    for it in root.findall("./channel/item"):
        title = (it.findtext("title") or "").strip()
        desc = re.sub(r"\s+", " ", it.findtext("description") or "").strip()
        subject = desc.split("|SUBJECT:", 1)[1].strip() if "|SUBJECT:" in desc else ""
        when = ist_time(it.findtext("pubDate"))
        out.append({"company": title, "url": (it.findtext("link") or "").strip(), "desc": desc.split(" |SUBJECT:")[0].strip(),
                    "subject": subject, "published": when.astimezone(KST).isoformat(timespec="seconds") if when else None})
    return out


def beat_of(name):
    return next((ko for ko, rx in COMPANIES if rx.search(name or "")), None)


# 12-10 인사 감시: 이사·핵심 임원(KMP)·고위 경영진 변경 공시 가운데 MD·CEO·회장(이사회 의장)의 선임·사임이면 A(그 밖 임원 변경은 B 그대로).
# 공시 설명(RSS)에 직함이 있거나, 첨부 PDF 첫머리에 '… appointed as Managing Director'·'cessation of Mr X as CEO'처럼 그 직함의 선임·사임이 적힌 것만 —
# 'will report to the Managing Director'처럼 직함이 곁들여 나온 것은 아니다.
# 12-13: 'kmp' 앞뒤의 \b가 원시 문자열 안에서 글자 그대로가 아니라 백스페이스 문자(\x08)로 들어가 있어 'KMP'만 적힌 공시를 임원 변경으로 못 봤다
PERSONNEL = re.compile(r"change in (?:directors?|key managerial|management|senior management)|\bkmp\b|appointment|cessation|resignation|"
                       r"re-?designation|succession", re.I)
TOP_ROLE = r"(?:managing director|chief executive(?: officer)?|\bceo\b|chair(?:man|person)\b)"
TOP_IN_DESC = re.compile(TOP_ROLE, re.I)
TOP_CHANGE = re.compile(r"(?:appointed|appointment|re-?designated|re-?designation|cessation|resign(?:ed|ation)|elevated|elected|succe(?:ed|ssor|ssion))"
                        r"(?:\s+of)?(?:\s+(?:Mr|Ms|Mrs|Dr)\.?)?[^.;]{0,60}?\s+as\s+(?:the\s+|our\s+)?(?:new\s+)?" + TOP_ROLE, re.I)


SERVICE_ONLY = re.compile(r"\bRTA\b|registrar|share transfer agent|statutory auditor|secretarial auditor|cost auditor", re.I)
PEOPLE_WORDS = re.compile(r"director|key managerial|\bkmp\b|management|chief|officer|\bceo\b|\bcfo\b|\bcoo\b|company secretary", re.I)


def personnel(x):
    """임원 변경 공시인가. NSE의 공시 종류 이름은 'Change in Directors/ Key Managerial Personnel/ Auditor/ Compliance Officer/ Share Transfer Agent'로
    하나라서, 설명이 명의개서 대리인·감사인 얘기뿐이면 임원 변경이 아니다."""
    desc = x.get("desc") or ""
    if SERVICE_ONLY.search(desc) and not PEOPLE_WORDS.search(SERVICE_ONLY.sub("", desc)):
        return False
    return bool(PERSONNEL.search(f"{x.get('subject') or ''} {desc}"))


# 12-22 운영: 「Allotment of Land to Wholly Owned Subsidiary」(텔랑가나 산업단지 165만㎡ 최종 배정)가 공시 종류 'General Updates'라
# 제목·설명에 낱말이 없어 B였다 — 땅 배정·취득은 공장·시설 투자 단서라 첨부 첫머리까지 보고 A(신문 공고 등 참고 종류는 빼고)
LAND = re.compile(r"\b(?:allotment|acquisition|purchase|lease) of (?:the )?land\b|\bland (?:allotment|parcel|acquisition)\b", re.I)


def tier_of(x):
    text = f"{x.get('subject') or ''} {x.get('desc') or ''}"
    if A_WORDS.search(text) or (LAND.search(f"{text} {x.get('excerpt') or ''}") and not C_WORDS.search(text)):
        return "A"
    if personnel(x):
        # 12-10 확인: 임원 변경 공시 종류 이름에 'Share Transfer Agent'가 붙어 11-21 명의개서 대리인 규칙(C)에 걸려 참고로 숨었다 — 임원 변경은 B,
        # MD·CEO·회장 선임·사임은 A
        return "A" if TOP_IN_DESC.search(x.get("desc") or "") or TOP_CHANGE.search(x.get("excerpt") or "") else "B"
    if C_WORDS.search(text):
        return "C"
    return "B"


# 공시 PDF 첫머리의 회사 머리글(등록 주소·CIN·전화·누리집) — 11-27 운영: 「Hyundai Motor India Ltd. Regd. Office: Plot No. H-1, SIPCOT …
# CIN … www.hyundai.com/in/en」이 첫머리 400자를 다 채워 본문(가격 인상 안내)이 안 보였다. 머리글 뒤부터 적는다.
LETTERHEAD = re.compile(r"^.{0,120}?\b(?:Regd\.?|Registered)\s*Office\s*:.{0,600}?\bwww\.[A-Za-z0-9.-]+(?:/[\w./-]*)?\s*", re.S | re.I)


# 머리글 다음의 받는 곳(「Date: … To, National Stock Exchange of India Limited … BSE Limited … Dalal Street, Mumbai」)도 떼고 제목(Sub:)부터 —
# 600자 안에 'Sub:'·'Subject:'·'Dear Sir'가 있을 때만(#1190 첫 실행: 머리글을 떼자 받는 곳 주소가 첫머리를 채웠다)
SUBJECT_START = re.compile(r"\b(?:Sub(?:ject)?\s*[:.\-–]|Dear\s+Sir)", re.I)


# 12-12 운영: 보도자료·공시를 붙여 보내는 공문(「Dear Sir/Ma'am Sub: Press Release Please find enclosed herewith a copy … Company Secretary &
# Compliance Officer Encl: As above」)이 첫머리 400자를 채워 보도자료 본문이 안 보였다 — 'Please find enclosed … Encl: As above'까지 떼고 그 뒤부터
COVER_LETTER = re.compile(r"^.{0,200}?\bPlease find (?:enclosed|attached)\b.{0,500}?\bEncl(?:osures?)?\s*[:.]?\s*(?:As above|a/a)\b\s*", re.S | re.I)
# 거래소 받는 곳 주소(「Date: … To, National Stock Exchange … Dalal Street,」)로 시작하고 어디에도 제목(Sub:)이 없으면 본문이 없는 것
ADDRESS_ONLY = re.compile(r"^(?:Date\s*:.{0,40}?)?\s*To,?\s.{0,400}(?:Stock Exchange|Dalal Street|Exchange Plaza)", re.S | re.I)


# 12-19 운영: 현대차그룹 보도자료 첨부는 그룹 머리글(「Hyundai Motor Group 12 Heolleung-ro, Seocho-gu … www.hyundaimotorgroup.com」)과
# 면책 문구(「Disclaimer: Hyundai Motor Group believes the information … not liable for the accuracy …」)로 시작해 첫머리 600자가 본문(인도 R&D센터
# 착공)을 못 보였다 — 면책 문구 끝 문장까지 떼고 그 뒤부터(뒤가 너무 짧으면 그대로)
GROUP_DISCLAIMER = re.compile(r"^.{0,300}?\bDisclaimer\s*:.{0,500}?\b(?:liable|liability)\b[^.]{0,300}\.\s*", re.S | re.I)


EVENT_HEAD = re.compile(r"( · 첨부 첫머리 「)[^」]*」")
# 12-20 운영: 12-09 보도자료 저장분은 예전 규칙(첫머리 400자에서 떼기)으로 저장돼 면책 문구 끝 문장이 없어 다시 떼도 그대로였다 —
# 저장분 첫머리가 여전히 면책 문구로 시작하면 그 PDF를 한 번만 다시 받아 첫머리를 새로 적는다(새 공시가 먼저, 실행당 PDF 상한 안에서)
HEADER_ONLY = re.compile(r"^.{0,300}?\bDisclaimer\s*:", re.S | re.I)


# 12-22 운영: 「Dear Sir/Ma'am Sub: Intimation under Regulation 30 of the SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015
# ("SEBI Listing Regulations") – Allotment of Land to Wholly Owned Subsidiary …」 — 제목 앞 150자가 모든 공시에 붙는 규정 문구라 진짜 제목(땅 배정)이
# 첫머리 240자 끝에 겨우 걸렸다. 'Sub:' 뒤 규정 문구와 대시까지 떼고 진짜 제목부터(대시 뒤 제목이 없으면 그대로)
# 12-22 운영(2): ESG 등급 공시는 「Sub: Disclosure under Regulation 30 … Regulations, 2015 (‘Listing Regulations’) – ESG Rating(s)」 —
# 'Disclosure under'와 홑따옴표(‘’) 약칭도 같은 규정 문구로 본다
REG30_SUBJECT = re.compile(r"^(?:Dear\s+Sir[^S]{0,20}?\s*)?(Sub(?:ject)?\s*[:.\-–]\s*)(?:Intimation|Disclosure) under Regulation 30 of (?:the )?SEBI\s*"
                           r"(?:\(Listing Obligations and Disclosure Requirements\)\s*Regulations,?\s*2015\s*(?:\(\s*[“‘\"']?(?:SEBI )?Listing Regulations[”’\"']?\s*\)\s*)?"
                           r"|Listing Regulations,?\s*)[-–—:]\s*(?=\w)", re.I)
# 공시 설명이 「… has informed the Exchange about Intimation under Regulation 30 of the SEBI (…) Regulations, 2015 …」뿐이면 아무 내용이 없다 —
# 첨부 첫머리가 있으면 줄에서 뺀다(12-22 운영: 땅 배정 공시 줄의 200자를 규정 문구가 차지)
BOILER_DESC = re.compile(r"^[^.]{0,120}?\bhas informed the Exchange about Intimation under Regulation 30 of (?:the )?SEBI\b[^.]{0,200}$", re.I)


# 12-23 운영: 이사회 결과 공시 첫머리가 「Sub: Outcome of Board Meeting – December 23, 2026 Ref: Intimation under SEBI (Listing Obligations and
# Disclosure Requirements) Regulations, 2015 (“SEBI Listing Regulations”) Pursuant to Regulation 30 read with Schedule III of SEBI Listing Regulations,
# we hereby inform that that the Board of Directors of the Company at their meeting held today i.e. on December 23, 2026, has, inter-alia, transacted…」 —
# 제목 뒤 240자가 모두 규정 인용·인사 문구라 이사회가 무엇을 정했는지 줄에 안 보였다. 제목(Sub: …) 뒤의 'Ref: … Regulations' 인용과
# 'Pursuant to Regulation 30 … we hereby inform that … the Board … has, inter-alia, transacted the following business:'까지 뗀다(뒤가 너무 짧으면 그대로)
REF_LINE = re.compile(r"\s*\bRef(?:erence)?\s*[:.]\s*Intimation under (?:the )?SEBI\s*\(Listing Obligations and Disclosure Requirements\)\s*Regulations,?\s*2015"
                      r"\s*(?:\(\s*[“‘\"']?(?:SEBI )?Listing Regulations[”’\"']?\s*\))?\s*", re.I)
BOARD_PREAMBLE = re.compile(r"\bPursuant to Regulation 30\b[^.]{0,160}?\bwe (?:hereby )?(?:wish to )?inform(?: you)?(?: that)?(?: that)?\s*"
                            r"(?:the )?Board of Directors of the Company\b[^:]{0,160}?\b(?:has|have),?\s*inter[- ]alia,?\s*"
                            r"(?:(?:transacted|considered(?: and approved)?|approved)\s*)?(?:the following(?: business(?:es)?| items?)?\s*)?[:\-–]?\s*", re.I)


def drop_board_preamble(t):
    if not re.match(r"Sub(?:ject)?\s*[:.\-–]", t, re.I):
        return t
    u = REF_LINE.sub(" ", t, count=1)
    m = BOARD_PREAMBLE.search(u, 0, 700)
    if m and len(u) - m.end() >= 40:
        u = u[:m.start()].rstrip() + " " + u[m.end():]
    return re.sub(r"\s{2,}", " ", u).strip() if u != t else t


# 제목 앞 인사말(「Dear Sir/Ma’am Sub: Advance Intimation …」)은 모든 공문에 붙어 첫머리만 차지한다 — 바로 뒤에 제목(Sub:)이 올 때만 뗀다
SALUTATION = re.compile(r"^Dear\s+Sir[^S]{0,20}?\s*(?=Sub(?:ject)?\s*[:.\-–])", re.I)


def head_cut(text, n=240):
    """줄에 넣는 첨부 첫머리. 12-22 운영: 240자에서 그냥 잘라 「… Hyundai Motor India Engineering Private Limi」처럼 단어 중간에서 끊겼다 —
    넘치면 마지막 띄어쓰기에서 자르고 '…'를 붙인다(띄어쓰기가 너무 앞이면 그대로 자르고 '…')."""
    t = text or ""
    if len(t) <= n:
        return t
    cut = t[:n]
    sp = cut.rfind(" ")
    if sp >= n - 40:
        cut = cut[:sp]
    return cut.rstrip(" ,;:-–—(") + "…"


def desc_part(desc, excerpt):
    desc = desc or ""
    return "" if excerpt and BOILER_DESC.match(desc.strip()) else f" · 「{desc[:200]}」"


def strip_letterhead(text):
    t = LETTERHEAD.sub("", text, count=1).strip()
    m = SUBJECT_START.search(t[:600])
    if m and re.search(r"Stock Exchange|BSE Limited|Dalal Street", t[:m.start()], re.I):
        t = t[m.start():]
    elif not SUBJECT_START.search(t) and ADDRESS_ONLY.match(t):
        return ""
    rest = COVER_LETTER.sub("", t, count=1).strip()
    t = rest if len(rest) >= 40 else t
    d = GROUP_DISCLAIMER.sub("", t, count=1).strip()   # 붙여 보내는 공문 뒤의 그룹 머리글·면책 문구도
    t = d if d != t and len(d) >= 40 else t
    t = REG30_SUBJECT.sub(r"\1", t, count=1)
    return drop_board_preamble(SALUTATION.sub("", t, count=1))


# 12-24 운영: #2495(이사회 결과 공시 규정 문구 떼기)가 600자에서 잘린 저장분을 다시 떼자 첫머리가 약 200자로 줄어 「… - (Resignatio」처럼
# 단어 중간에서 끝났다 — 다시 떼어 짧아진 저장분은 PDF를 한 번만 다시 받아 떼기 뒤 600자를 채운다
SHORT_RESTRIPPED = 400


def short_restripped(rec):
    return bool(rec.get("restripped")) and len(rec.get("excerpt") or "") < SHORT_RESTRIPPED


def pdf_head(content, n=600):
    from pypdf import PdfReader
    pages = PdfReader(io.BytesIO(content)).pages
    text = " ".join((pages[i].extract_text() or "") for i in range(min(2, len(pages))))
    return strip_letterhead(re.sub(r"\s+", " ", text).strip())[:n]


IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


FULL_DAY_MAX = 1200   # RSS(최신 약 1,400건)가 이보다 적으면 인도 자정부터 지금까지 하루치를 다 담은 것으로 본다


def span_note(times):
    """RSS가 덮는 시간. 12-20: 일요일 아침 RSS에 공시가 1건뿐이라 '덮는 시간 04:20 ~ 04:20'으로 나와 폭이 0인 것처럼 읽혔다 — 1건·0건은 그렇게 적는다."""
    if not times:
        return "RSS 공시 0건(인도 하루가 막 시작됐거나 RSS가 비어 옴)"
    if len(times) == 1:
        return f"RSS 공시 1건뿐(게시 {times[0][:16]})"
    return f"RSS가 덮는 시간 {times[0][:16]} ~ {times[-1][:16]}"


def weekend_only(last, oldest, day_start=None):
    """직전 실행~이번 RSS의 가장 오래된 공시 사이(못 본 구간)가 인도 토·일에만 걸치면 True. 03:10 칸(인도 자정 전 마지막 실행)은 화~토만이라
    일·월요일 첫 실행은 늘 앞 구간을 못 본다 — 11-22(일) 18:40 '일부 실패 1건(NSE 공시 RSS)'이 수집 상태 맨 위에 떴다(인도 토요일 저녁 몇 시간).
    자정 직후 첫 공시까지 몇 분은 새 날로 치지 않는다."""
    # day_start(11-30): RSS가 그날 인도 자정부터 다 담았으면(줄 수가 상한보다 적음) 자정~가장 오래된 공시 사이엔 공시가 없었던 것 —
    # 11-30(월) 13:10 실행: 가장 오래된 공시가 인도 07:01이라 월요일 새벽 7시간이 '못 본 구간'으로 잡혀 '일부 실패'가 됐다
    a = last.astimezone(IST)
    b = (day_start.astimezone(IST) - dt.timedelta(minutes=1)) if day_start else oldest.astimezone(IST) - dt.timedelta(hours=1)
    d = a.date()
    while d <= max(a, b).date():
        if d.weekday() < 5:
            return False
        d += dt.timedelta(days=1)
    return True


def run(now, previous=None, *, get=None, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    prev = previous if isinstance(previous, dict) and previous.get("schema") == SCHEMA else {}
    stamp = now.isoformat(timespec="seconds")
    known = {x["id"]: x for x in prev.get("filings") or [] if isinstance(x, dict) and x.get("id")}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict)]
    first = not prev.get("baselineAt")
    try:
        # 11-03 탐침 143: 첫 요청이 한 번 실패하고 바로 다음 실행은 정상 — 10초 뒤 한 번만 다시 묻는다
        for attempt in (1, 2):
            try:
                r = get(RSS, headers=UA, timeout=60)
                if r.status_code != 200:
                    raise RuntimeError(f"HTTP {r.status_code}")
                rows = items_of(r.content)
                break
            except Exception:  # noqa: BLE001
                if attempt == 2:
                    raise
                sleep(10)
    except Exception as e:  # noqa: BLE001
        return {**prev, "schema": SCHEMA, "generatedAt": stamp, "status": "failed",
                "checks": [{"source": "NSE 공시 RSS", "status": "failed", "returned": 0, "error": f"{type(e).__name__}: {str(e)[:60]}"}],
                "filings": list(known.values()), "events": events, **({"baselineAt": prev["baselineAt"]} if prev.get("baselineAt") else {})}
    times = sorted(x["published"] for x in rows if x["published"])
    span = {"oldest": times[0] if times else None, "newest": times[-1] if times else None}
    # 직전 실행의 가장 새 공시보다 이번 RSS의 가장 오래된 공시가 늦으면 그 사이를 못 봤을 수 있다
    gap = bool(prev.get("span", {}).get("newest") and span["oldest"] and span["oldest"] > prev["span"]["newest"])
    # 11-04: RSS는 인도 자정(03:30 KST)에 하루치를 새로 시작한다(05:04 실행이 13건, 03:34부터). 직전 실행이 자정 전 60분 안(03:10 칸)이면
    # 그 뒤 몇 분만 못 본 것이라 '일부'로 올리지 않고 메모로 남긴다. 그보다 앞(22:10 칸)이면 그날 인도 저녁 공시를 못 봤을 수 있어 '일부'.
    reset_note = None
    if gap:
        try:
            last = dt.datetime.fromisoformat(str(prev.get("generatedAt")))
            reset = last.astimezone(KST).replace(hour=3, minute=30, second=0, microsecond=0)
            if reset <= last:
                reset += dt.timedelta(days=1)
            oldest = dt.datetime.fromisoformat(span["oldest"]).astimezone(KST)
            if oldest >= reset and (reset - last) <= dt.timedelta(minutes=60):
                gap = False
                # 12-20: 분은 올림 — 실행 시각이 03:10:50이면 내림(19분)과 화면의 '03:10'이 맞지 않았다(03:10+19분=03:29)
                reset_note = f"RSS가 인도 자정(03:30 KST)에 새로 시작 — 직전 실행({last.astimezone(KST):%H:%M}) 뒤 {-int(-(reset - last).total_seconds() // 60)}분은 못 봄"
            elif weekend_only(last, oldest, oldest.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0) if len(rows) < FULL_DAY_MAX else None):
                gap = False
                reset_note = (f"RSS가 인도 자정(03:30 KST)에 새로 시작 — 직전 실행({last.astimezone(KST):%m-%d %H:%M}) 뒤 인도 토·일 구간만 못 봄"
                              "(03:10 칸은 화~토만 — 주말엔 공시가 드물어 '일부'로 올리지 않음)")
        except (TypeError, ValueError):
            pass
    # 저장분도 지금 규칙으로 다시 매긴다 — 11-21 RTA(명의개서 대리인) 주소 변경을 C로 바꾼 뒤에도 11-20 저장분이 B로 radar_today·역추적에 남았다
    # 12-20 운영: #2218(그룹 머리글·면책 문구 떼기) 전에 저장된 12-09 보도자료 첫머리가 여전히 「Hyundai Motor Group 12 Heolleung-ro …
    # Disclaimer: …」로 보였다 — 저장분 첫머리에도 지금 떼기 규칙을 다시 적용한다(떼기는 거듭 적용해도 그대로)
    for rec in known.values():
        if isinstance(rec.get("excerpt"), str) and rec["excerpt"]:
            ex = strip_letterhead(rec["excerpt"])
            if ex and ex != rec["excerpt"]:
                rec["excerpt"], rec["restripped"] = ex, stamp
        t = tier_of(rec)
        if t != rec.get("tier"):
            rec["tier"], rec["retiered"] = t, stamp
    for e in events:
        rec = known.get(e.get("id"))
        if rec and e.get("tier") != rec["tier"]:
            e["tier"] = rec["tier"]
        if rec and rec.get("excerpt") and isinstance(e.get("text"), str):
            e["text"] = EVENT_HEAD.sub(lambda m: f"{m.group(1)}{head_cut(rec['excerpt'])}」", e["text"], count=1)
    pdfs = 0
    for x in rows:
        comp = beat_of(x["company"])
        if not comp or not x["url"]:
            continue
        fid = "nse:" + x["url"].rsplit("/", 1)[-1]
        if fid in known:
            continue
        tier = tier_of(x)
        rec = {"id": fid, "company": comp, "issuer": x["company"], "subject": x["subject"], "desc": x["desc"], "published": x["published"],
               "url": x["url"], "tier": tier, "firstSeen": stamp, **({"baseline": True} if first else {})}
        if tier in ("A", "B") and not first and pdfs < PDF_MAX:
            sleep(PAUSE)
            pdfs += 1
            try:
                d = get(x["url"], headers=UA, timeout=60)
                if d.status_code == 200 and "pdf" in (d.headers.get("content-type") or "").lower():
                    rec["excerpt"] = pdf_head(d.content)
            except Exception:  # noqa: BLE001
                rec["excerptError"] = "첨부 PDF 읽기 실패"
            tier = rec["tier"] = tier_of(rec)     # 첨부 첫머리로 다시(임원 변경 공시의 MD·CEO 선임은 A)
        known[fid] = rec
        if not first and tier in ("A", "B"):
            events.append({"id": fid, "tier": tier, "kind": "인도 법인 임원 변경" if personnel(x) else "인도 법인 공시", "company": comp, "detectedAt": stamp, "url": x["url"],
                           "subject": x["subject"],
                           "text": (f"{x['company']} NSE 공시({(x['published'] or '')[:16].replace('T', ' ')} KST) · {x['subject'] or '종류 미기재'}"
                                    + desc_part(x['desc'], rec.get("excerpt")) + (f" · 첨부 첫머리 「{head_cut(rec['excerpt'])}」" if rec.get("excerpt") else "")
                                    + " · 거래소 공시 원문(PDF) 확인 — 현대차 자회사(별도 상장사)")})
    for rec in sorted(known.values(), key=lambda x: str(x.get("published")), reverse=True):
        if pdfs >= PDF_MAX or first:
            break
        if rec.get("tier") not in ("A", "B") or rec.get("refetchedAt") or not rec.get("url") \
                or not (isinstance(rec.get("excerpt"), str) and (HEADER_ONLY.match(rec["excerpt"]) or short_restripped(rec))):
            continue
        sleep(PAUSE)
        pdfs += 1
        rec["refetchedAt"] = stamp      # 성공·실패와 상관없이 한 번만
        try:
            d = get(rec["url"], headers=UA, timeout=60)
            if d.status_code == 200 and "pdf" in (d.headers.get("content-type") or "").lower():
                ex = pdf_head(d.content)
                if ex:
                    rec["excerpt"] = ex
        except Exception:  # noqa: BLE001
            pass
        for e in events:
            if e.get("id") == rec["id"] and isinstance(e.get("text"), str):
                e["text"] = EVENT_HEAD.sub(lambda m: f"{m.group(1)}{head_cut(rec['excerpt'])}」", e["text"], count=1)
    keep = (now - dt.timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    filings = sorted((x for x in known.values() if str(x.get("published") or x.get("firstSeen")) >= keep), key=lambda x: str(x.get("published")), reverse=True)
    return {"schema": SCHEMA, "generatedAt": stamp, "status": "complete" if not gap else "partial",
            "baselineAt": prev.get("baselineAt") or stamp, "span": span,
            "checks": [{"source": "NSE 공시 RSS", "status": "ok" if not gap else "partial", "returned": len(rows),
                        "note": span_note(times),
                        **({"error": "직전 실행 뒤 공시 일부가 RSS에서 밀려났을 수 있음"} if gap else {}),
                        **({"reset": reset_note} if reset_note else {})}],
            "filings": filings[:300], "events": sorted((e for e in events if str(e.get("detectedAt")) >= keep), key=lambda e: e["detectedAt"], reverse=True)[:200],
            "rules": ["NSE(인도 국립증권거래소) 공시 RSS에서 현대차 인도법인(Hyundai Motor India Limited) 공시만. 현대차 자회사(별도 상장사)라 기사에는 인도법인으로 구분한다.",
                      "인수·합병·설비·생산능력·로열티·특수관계 거래 낱말 A, 이사회 결과·보도자료·임원 변경 등 B, 녹취록·거래 제한·신문 공고·애널리스트 미팅 안내·매달 판매 보도자료 C. 낱말 분류일 뿐 — 내용은 첨부 PDF 원문.",
                      "첫 실행은 기준선. RSS는 인도 자정(03:30 KST)에 하루치를 새로 시작한다 — 평일 22:10 실행 뒤 인도 저녁 공시는 화~토 03:10 실행이 읽는다. 실행 사이 공시가 밀려나면 못 볼 수 있다(그때는 '일부'로 표시). 조회 실패는 0건이 아니라 미확인."]}


def main():
    import private_store
    now = dt.datetime.now(KST).replace(microsecond=0)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("india-filings", token)
        except private_store.StoreError as e:
            print(f"::warning title=india-filings-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
        if private_store.late_scheduled_duplicate(previous, now, hours=2):
            return
    doc = run(now, previous)
    new = [e for e in doc["events"] if e["detectedAt"] == doc["generatedAt"]]
    c = doc["checks"][0]
    print(f"::notice title=india-filings::상태 {doc['status']} · RSS {c.get('returned', 0)}건 · 인도 법인 공시 보관 {len(doc['filings'])}건 · 이번 새 이벤트 {len(new)}"
          f" · {c.get('note', '')}")
    if not token:
        print("::warning title=india-filings-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        sys.exit("NSE 공시 RSS 조회 실패 — 이전 결과 유지(0 아님)")
    status = private_store.put("india-filings", doc, token)
    print(f"::notice title=india-filings-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
