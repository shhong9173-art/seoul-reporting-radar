"""Build the small views that the Claude connector tools read (tools/*.json).

This is the data layer behind the 매의눈-style tools (단서·통계·단독 흐름·
상태·큰 그림). It only restates what the radar's published JSON already says:

* it never upgrades a lead (공개 원자료 추적 → 취재 단서 → 단독 후보 stays as
  the source labelled it, and nothing here can make a 단독 후보);
* a news-index search with no hit is "색인 0건 — 미보도 증거 아님", never
  "미보도";
* collection date is kept apart from the official publication date;
* source failures stay visible in health.json instead of becoming 0건.

Private reporter state (packages, kill/keep feedback) is NOT written here: this
repository and GitHub Pages are public. That state lives behind the connector's
access token.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import scoop_scout  # noqa: E402  (exact-name company boundaries)

KST = timezone(timedelta(hours=9))
SCHEMA = 1
TEAM_ORDER = ["자동차", "철강·비철", "전력·에너지", "화학·소재", "해외", "조달", "특허", "그 외"]

# Reporter-confirmed direct beats (2026-10-26, 41 companies; 2026-11-01 석유화학 3·정유 3 추가 → 47) grouped the way
# the reporter lists them. Only these names can put a clue on a beat team.
BEAT_TEAMS = {
    "자동차": ("현대차", "기아", "현대모비스", "현대위아", "HL만도", "한국GM", "KG모빌리티",
             "르노코리아", "메르세데스벤츠코리아", "BMW코리아", "폭스바겐코리아", "아우디코리아",
             "혼다코리아", "한국타이어", "넥센타이어", "금호타이어"),
    "철강·비철": ("포스코홀딩스", "포스코", "현대제철", "KG스틸", "세아홀딩스", "세아제강",
              "동국제강", "동국씨엠", "고려아연", "영풍"),
    "전력·에너지": ("HD현대일렉트릭", "LS일렉트릭", "대한전선", "LS전선", "LS MnM", "LS지주",
               "두산에너빌리티", "GS", "GS칼텍스", "S-OIL", "SK이노베이션", "HD현대오일뱅크"),
    "화학·소재": ("한화솔루션", "OCI", "OCI홀딩스", "태광", "동성케미칼", "DL케미칼", "LG화학", "롯데케미칼", "금호석유화학",
               "솔루스첨단소재"),
}
BEAT_TO_TEAM = {name: team for team, names in BEAT_TEAMS.items() for name in names}
# Exact legal/registry spellings seen in DART company fields (whole-field match only).
REGISTRY_NAMES = {
    "현대자동차": "현대차", "기아자동차": "기아", "한국타이어앤테크놀로지": "한국타이어",
    "엘에스일렉트릭": "LS일렉트릭", "LS ELECTRIC": "LS일렉트릭", "엘에스전선": "LS전선",
    "엘에스엠앤엠": "LS MnM", "LS M&M": "LS MnM", "케이지스틸": "KG스틸", "케이지모빌리티": "KG모빌리티",
    "한국지엠": "한국GM", "오씨아이": "OCI", "에이치디현대일렉트릭": "HD현대일렉트릭",
    "디엘케미칼": "DL케미칼", "LS": "LS지주", "엘에스": "LS지주", "에이치엘만도": "HL만도",
    "만도": "HL만도", "메르세데스-벤츠 코리아": "메르세데스벤츠코리아",
    "엘지화학": "LG화학", "S-Oil": "S-OIL", "에쓰오일": "S-OIL", "에쓰-오일": "S-OIL", "에스케이이노베이션": "SK이노베이션",
    "에이치디현대오일뱅크": "HD현대오일뱅크", "현대오일뱅크": "HD현대오일뱅크",
    # DART 회사명(11-23 radar_clues: POSCO홀딩스 풍문해명(자회사의 주요경영사항)이 '그 외' 팀·'대조 안 함'으로 떴다 — 출입처 포스코홀딩스)
    "POSCO홀딩스": "포스코홀딩스",
}

STOP = set("""
공시 결정 공고 보고서 주식회사 관련 대한 위한 따른 통해 및 등 의 에 를 을 이 가 는 은 와 과 로 으로 에서
기업 회사 업계 국내 해외 올해 지난해 전년 최근 계획 추진 사업 단일판매 공급계약체결 공급계약 기재정정
첨부정정 자율공시 정기 주요공시 주요사항보고서 보고 안내 알림 공지 게시 입찰 공고일 접수기간 처분신청
국내 미국 동일 대조 필요 확인 미확인 여부 공식 숫자 단위 동일기간 장치 방법 시스템 이를 갖춘 포함하는
이용한 차량 제어 공정공시 잠정 연결재무제표기준영업 단독 기자 뉴스
the and for with from of to in on
""".split())
TOKEN = re.compile(r"[가-힣A-Za-z0-9][가-힣A-Za-z0-9&.\-]+")


def now_kst():
    return datetime.now(KST)


def load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def stamp(data):
    if isinstance(data, dict):
        value = data.get("generatedAt") or data.get("generated_at")
        return value if isinstance(value, str) else None
    return None


def parse_dt(value):
    """Return an aware datetime for ISO strings or YYYYMMDD, else None."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        if re.fullmatch(r"\d{8}", text):
            return datetime(int(text[:4]), int(text[4:6]), int(text[6:]), tzinfo=KST)
        if re.fullmatch(r"\d{2}/\d{2}/\d{4}", text):  # NHTSA dd/mm/yyyy
            d, m, y = text.split("/")
            return datetime(int(y), int(m), int(d), tzinfo=KST)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=KST)
    except ValueError:
        return None


def day(value):
    parsed = parse_dt(value)
    return parsed.astimezone(KST).strftime("%Y-%m-%d") if parsed else None


def receipt_day(receipt):
    """DART 접수번호(14자리) 앞 8자리 = 접수일. 날짜가 아니면 None."""
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})\d{6}", str(receipt or ""))
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=KST).isoformat()
    except ValueError:
        return None


def https_url(value):
    if isinstance(value, str) and re.match(r"https://[^\s/]+\.[^\s]+", value):
        return value
    return None


def beat_name(raw):
    name = str(raw or "").strip()
    if not name:
        return None
    name = REGISTRY_NAMES.get(name, name)
    name = scoop_scout.DIRECT_BEAT_CANONICAL.get(name, name)
    return name if name in BEAT_TO_TEAM else None


def beats_in(text, *explicit):
    found = []
    for raw in explicit:
        for value in (raw if isinstance(raw, (list, tuple)) else [raw]):
            name = beat_name(value)
            if name and name not in found:
                found.append(name)
    for hit in scoop_scout.strict_company_hits(text or ""):
        name = beat_name(hit)
        if name and name not in found:
            found.append(name)
    return found


def team_for(companies, kind=None):
    if kind in ("해외", "조달", "특허"):
        return kind
    for name in companies:
        team = BEAT_TO_TEAM.get(name)
        if team:
            return team
    return "그 외"


def clue_id(*parts):
    raw = "|".join(str(p or "") for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def clue(*, kind, source, title, url, published, companies, tier, signal="", note="",
         receipt=None, key=None, team=None):
    title = re.sub(r"\s+", " ", str(title or "")).strip()[:240]
    return {
        "id": clue_id(source, receipt or key or url or title),
        "team": team or team_for(companies, kind),
        "published": day(published),
        "source": source,
        "kind": kind,
        "title": title,
        "url": https_url(url),
        "receiptNo": receipt,
        "companies": companies,
        "signal": signal,
        "tier": tier,
        "routine": bool(ROUTINE_RE.search(title)),
        "note": str(note or "")[:300],
    }


# Procedural filings: kept for completeness but sorted last and hidden by default.
ROUTINE_RE = re.compile(r"기업설명회|IR\)?개최|주주명부폐쇄|주주총회소집|매매거래정지|결산실적공시예고|"
                        r"증권발행실적보고서|투자설명서|일괄신고추가서류|기업지배구조보고서|"
                        # 12-24 radar_today A: LS전선 「소액공모실적보고서」(K-OTC 매출 약 1억원 결과 보고) — 증권발행실적보고서와 같은 결과 보고 형식
                        r"소액공모실적보고서|"
                        r"주식등의대량보유상황보고서\(약식\)|자기주식취득결과보고서|"
                        # 공정거래법 대규모기업집단 정기 공시(계열사 간 거래·금융거래·자율준수 안내). 10-29~30 운영: 단서 78건 중
                        # 11건(현대차 5·GS칼텍스 3·한화솔루션 2·효성중공업 1)이 이것이라 자동차 칸 맨 앞을 채웠다.
                        # 출자·자금대여·담보제공은 새 법인·지원일 수 있어 그대로 둔다.
                        # 12-12 운영: 「특수관계인으로부터기타유가증권매수」(현대차·기아)는 '기타'가 끼어 안 걸려 자동차 칸 맨 앞을 채웠다
                        r"특수관계인(?:으로부터|에대한|과의|에게)(?:채권|부동산|내부거래|수익증권|(?:기타)?유가증권|상품)|"
                        r"약관에의한금융거래|공정거래자율준수프로그램|"
                        r"동일인등출자계열회사와의")

TIER_PUBLIC = "공개 원자료 추적"
TIER_LEAD = "취재 단서·단독 미확정"
TIER_CANDIDATE = "단독 후보"


# ---------------------------------------------------------------- adapters
def from_pre_scoop(data):
    out = []
    for x in (data or {}).get("items", []) or []:
        if not isinstance(x, dict):
            continue
        text = " ".join(str(x.get(k) or "") for k in ("title", "summary"))
        companies = beats_in(text, x.get("companies") or [])
        group = str(x.get("sourceGroup") or "")
        kind = "조달" if "조달" in group else None
        url = x.get("url")
        note = x.get("dateSource") or ""
        if not https_url(url):
            note = (note + " · 원문 링크 없음(목록 화면에서 확인)").strip(" ·")
        out.append(clue(kind=kind, source=x.get("officialLabel") or x.get("sourceName") or "공식 원자료",
                        title=x.get("title"), url=url, published=x.get("published"),
                        companies=companies, tier=TIER_PUBLIC,
                        signal=x.get("signalType") or x.get("category") or group, note=note))
    return out


def from_triage(data):
    out = []
    for bucket in ("freshOfficialReview", "backgroundReference"):
        for x in (data or {}).get(bucket, []) or []:
            if not isinstance(x, dict):
                continue
            receipt = x.get("officialReceiptNo")
            companies = beats_in(x.get("headline"), x.get("company"))
            title = x.get("headline")
            # 12-24 radar_clues: 「LS · 정기·주요공시 · [기재정정]타법인주식및출자증권취득결정(…)」 — 출입처 공시 접수 줄의 제목은
            # 「회사 · 공시 분류 · 보고서명」(official_beat_triage_merge)이라 다른 DART 줄(「회사 · 보고서명」)과 달리 분류 꼬리표가 끼었다
            if x.get("evidenceClass") == "beat_wide_official_receipt" and isinstance(title, str):
                parts = title.split(" · ", 2)
                if len(parts) == 3:
                    title = f"{parts[0]} · {parts[2]}"
            out.append(clue(kind=None, source=str(x.get("source") or "공식").replace("_FILING", ""),
                            title=title, url=x.get("sourceUrl"),
                            published=x.get("officialDate"), companies=companies,
                            tier=TIER_PUBLIC, signal=x.get("evidenceClass") or bucket,
                            note=x.get("officialFact"), receipt=receipt))
    return out


def correction_note(x):
    """정정 공시의 발행인 정정표 첫 줄. 12-22 radar_clues: 지주 LS의 「[기재정정]단일판매ㆍ공급계약체결(자회사의 주요경영사항)」은
    공시 감시 원장(dart_beat_monitor)에 정정표(계약기간 종료일 2027-02-28 → 2027-09-30)가 있었는데 메모가 '정정공시'뿐이었다 —
    같은 정정을 낸 엘에스일렉트릭 줄에는 정정표가 붙어 두 줄이 다른 정정처럼 읽혔다."""
    changes = (x.get("issuerCorrectionTable") or {}).get("changes") or []
    if not changes:
        return ""
    first = changes[0]
    # 12-24 radar_clues: 두산에너빌리티 20261223800550 메모가 '계약기간 종료일 2026-12-23 → -'로 남았다 — 오늘의 레이더·단독 화면은
    # #2501에서 '미정('-')'으로 적는데 단서 메모만 '-'였다. 같은 규칙(dart_filing_facts.shown_after)을 쓴다.
    from dart_filing_facts import shown_after  # noqa: E402  (lazy: only correction rows need it)

    label, before, after = first.get("fieldLabel"), first.get("before"), first.get("after")
    after = shown_after(str(label or ""), before, after) if isinstance(after, str) or after is None else after
    # 12-24: 정정 표 아래 회사가 적은 설명(dart_lineage.issuer_table_evidence의 issuerNote)도 붙인다 — 오늘의 레이더·단독 화면과 같은 문구
    note = (x.get("issuerCorrectionTable") or {}).get("issuerNote")
    tail = f" · 회사가 적은 정정 설명 「{note}」" if isinstance(note, str) and note.strip() else ""
    return f"정정표: {label} {before} → {after} (발행인 기재, 원공시 독립 대조 전){tail}"


def from_dart_beat(data):
    out = []
    for x in (data or {}).get("records", []) or []:
        if not isinstance(x, dict) or not x.get("receiptNo"):
            continue
        report = re.sub(r"\s+", " ", str(x.get("report") or "")).strip()
        companies = beats_in(report, x.get("company"))
        out.append(clue(kind=None, source="DART", title=f"{x.get('company')} · {report}",
                        url=x.get("sourceUrl"), published=x.get("published"), companies=companies,
                        tier=TIER_PUBLIC, signal=x.get("category") or "", receipt=x.get("receiptNo"),
                        note=" · ".join(p for p in ("정정공시" if x.get("isCorrection") else "", correction_note(x)) if p)))
    return out


def from_morning(data):
    out = []
    for x in (data or {}).get("items", []) or []:
        if not isinstance(x, dict) or not x.get("receiptNo"):
            continue
        report = re.sub(r"\s+", " ", str(x.get("report") or "")).strip()
        companies = beats_in(report, x.get("company"))
        out.append(clue(kind=None, source="DART", title=f"{x.get('company')} · {report}",
                        url=x.get("url"), published=x.get("published"), companies=companies,
                        tier=TIER_PUBLIC, signal=x.get("tag") or "", receipt=x.get("receiptNo")))
    return out


def from_industry_hunt(data):
    out = []
    for x in (data or {}).get("leads", []) or []:
        if not isinstance(x, dict):
            continue
        source = str(x.get("source") or "")
        kind = "해외" if source in ("NHTSA", "OVERSEAS") else None
        companies = beats_in(" ".join(str(x.get(k) or "") for k in ("headline", "fact")))
        receipt = None
        match = re.search(r"rcpNo=(\d{14})", str(x.get("url") or ""))
        if match:
            receipt = match.group(1)
        # 12-12 운영 radar_clues(최근 3일): 일진전기 사업보고서 수치 단서(DART_METRIC, 접수 2026-11-11)가 '게시일 미표기'로
        # 처음 본 시각 기준 창에 들어와 '최근 3일' 단서처럼 떴다. DART 접수번호 앞 8자리가 접수일이라 그 날짜를 게시일로 쓴다.
        title = f"{x.get('headline')} — {x.get('fact')}"
        # 12-24: 사업보고서 수치 단서는 어느 표(생산능력·생산실적·매출)·어느 부문 칸인지 뒤에 붙인다(숫자 뒤라 보도 대조 낱말은 그대로, id는 접수번호)
        if source == "DART_METRIC" and x.get("table"):
            entity = re.sub(r"\s+", " ", str(x.get("entity") or "")).strip()
            title += f" · {x['table']} 표" + (f"({entity[:40]})" if entity else "")
        out.append(clue(kind=kind, source=source or "공식", title=title,
                        url=x.get("url"), published=receipt_day(receipt), companies=companies, tier=TIER_LEAD,
                        signal="industry_official_hunt", note=x.get("verification"),
                        receipt=receipt, key=f"{source}|{x.get('headline')}|{x.get('fact')}"))
    return out


def from_nhtsa(data):
    out = []
    for x in (data or {}).get("records", []) or []:
        if not isinstance(x, dict) or not x.get("id"):
            continue
        make = str(x.get("make") or "")
        companies = beats_in(make, "기아" if make.lower() == "kia" else "현대차" if make.lower() in ("hyundai", "genesis") else None)
        out.append(clue(kind="해외", source="NHTSA", title=f"미국 {x.get('kind')} {x.get('id')} · {make} {x.get('model')} {x.get('year')}",
                        url=x.get("officialApi"), published=x.get("reportDate"), companies=companies,
                        tier=TIER_PUBLIC, signal=str(x.get("kind") or ""), key=x.get("id"),
                        note="미국 공개 자료(국내 동일 결함 증거 아님)"))
    return out


def from_industry_hunt_ids(data):
    """같은 제목·같은 수요기관의 서로 다른 나라장터 공고는 단서 id가 같았다 — 겹친 줄만 원문 주소로 갈라 준다.

    12-12 운영 radar_clues: 화천군 「접경지역 복합공동체 마을 조성사업 한전선로 세대 인입공사」 두 공고(R26BK01890275·R26BK01897221)가
    한 id(35308ae7267b8ddc)로 떴다 — 킬·보류 기록(candidate_feedback)이 두 공고에 함께 걸린다. 겹치지 않는 줄의 id는 그대로 둔다.
    """
    rows = from_industry_hunt(data)
    count = {}
    for r in rows:
        count[r["id"]] = count.get(r["id"], 0) + 1
    for r in rows:
        if count[r["id"]] > 1 and r.get("url"):
            r["id"] = clue_id(r["id"], r["url"])
    return rows


def from_crossborder(data):
    out = []
    for x in (data or {}).get("items", []) or []:
        if not isinstance(x, dict):
            continue
        group = str(x.get("companyGroup") or "")
        companies = beats_in(group + " " + str(x.get("headline") or ""))
        url = None
        for ev in x.get("sourceEvidence") or []:
            if isinstance(ev, dict) and https_url(ev.get("url")):
                url = ev["url"]
                break
        title = str(x.get("headline") or "")
        models = []
        for m in (x.get("officialFact") or {}).get("usModelYears") or []:
            name = re.sub(r"\s+", " ", str((m or {}).get("model") or "")).strip().upper() if isinstance(m, dict) else ""
            if name and name not in models:
                models.append(name)
        if models:
            # 미국 리콜 단서 제목에 차종을 붙인다 — 캠페인 번호만으로는 보도 대조가 '{회사} 미국 리콜'이 된다(10-31 운영:
            # 26V692000 아반떼·투싼 하이브리드 스트럿 ↔ 투싼 에어백 남아공 기사)
            title = re.sub(r"^(미국 리콜 \S+)", lambda mm: f"{mm.group(1)} · {'·'.join(models[:3])}{' 외' if len(models) > 3 else ''}", title, count=1)
        out.append(clue(kind="해외", source="해외 원자료", title=title, url=url,
                        published=x.get("officialPublicationDate"), companies=companies,
                        tier=TIER_LEAD, signal=x.get("type") or "", key=x.get("id"),
                        note=x.get("reporterPriority") or ""))
    return out


def from_patents(data):
    out = []
    for x in (data or {}).get("shortlist", []) or []:
        if not isinstance(x, dict) or not x.get("publicationNumber"):
            continue
        companies = beats_in(x.get("title"), x.get("coveredCompanies") or [])
        number = str(x["publicationNumber"])
        out.append(clue(kind="특허", source="KIPRIS 공개특허", title=f"{x.get('title')} ({', '.join(x.get('coveredCompanies') or [])})",
                        url=f"https://doi.org/10.8080/{number}" if re.fullmatch(r"\d{13}", number) else None,
                        published=x.get("publicationDate"), companies=companies, tier=TIER_LEAD,
                        signal=x.get("topic") or "", key=number,
                        note="특허 공개만으로 사업화·단독 판단 금지"))
    return out


# 12-18: 국내 공개특허 화제성 고르기. 경쟁지 '특허' [단독](9~12월 14건)은 KIPRIS 공개 3~5일 뒤에 나왔다.
#   - 현대차·기아 이동형 충전기: 11-27 공개 → 11-30 기사.
#   - 차량 간 화재 확산 방지: 12-04 공개 → 12-08 기사.
#   - 로봇 타스크 제어: 12-11 공개 → 12-16 기사.
# 레이더 특허 감시(patent_hunt)는 그 공개를 하루 안에 갖고 있었다. 그러나 단서(clues)에는 최근 공개 5건(patent_reporting_triage
# shortlist — 주제와 상관없이 날짜 순)만 올라 단독 심사·레이더에 닿지 않았다.
# 점수: 기술 낱말 무게 + 같은 날 같은 기술 4건 이상(무더기 공개) +2 + 감시 창(약 5주)에서 이 회사가 다른 날 낸 적 없는 기술 +2
#   − 이 회사가 다른 날 4번 넘게 낸 무게 2 이하 기술(현대차 연료전지·자율주행처럼 늘 나오는 것) −2.
# 4점 넘는 것만 공개일마다 3건까지 단서로 올린다. 단독 심사가 네이버·빙으로 보도 대조하고, 미보도면 레이더 B로 간다.
# 특허 공개만으로는 단독이 아니다(사업화·적용·생산 확인).
PATENT_BUZZ_TOPICS = (
    ("로봇", 4, re.compile(r"로봇|휴머노이드|외골격|매니퓰레이터")),
    ("화재·안전", 4, re.compile(r"화재|열폭주|발화|소화\s*(?:시스템|장치|약제|설비|기|용)")),
    ("차세대 태양전지", 4, re.compile(r"페로브스카이트|탠덤")),
    ("새 충전 방식", 3, re.compile(r"이동형\s*충전|충전\s*로봇|자동\s*충전|무선\s*충전|양방향\s*충전|V2G|배터리\s*(?:교체|교환|스왑)")),
    ("원전·초고압", 3, re.compile(r"원자로|원자력|원전|SMR|소형\s*모듈|핵융합|HVDC|초전도")),
    # 12-18: 경쟁지 [단독] 「전기차 가상 엔진음, 재미 넘어 안전으로…현대모비스, AI로 소리 바꾼다」(12-17) ← 12-16 KIPRIS '인공지능을 이용한
    # 가상 엔진음 생성 장치'(역추적 모의 31.9시간 앞). 'AI'(무게 2)로만 읽혀 화제성에 못 들었다 — 소비자가 듣는 소리 기술(5주 2건)
    ("소리·사운드", 3, re.compile(r"엔진\s*음|가상\s*(?:엔진\s*)?음|사운드|음향\s*(?:생성|합성|효과|제어|출력)|주행\s*음")),
    ("AI", 2, re.compile(r"인공\s*지능|(?<![A-Za-z])AI(?![A-Za-z])|딥\s*러닝|머신\s*러닝|신경망|언어\s*모델|생성형|강화\s*학습")),
    ("전력반도체", 2, re.compile(r"SiC|탄화\s*규소|질화\s*갈륨|GaN|전력\s*반도체")),
    ("항공 모빌리티", 2, re.compile(r"UAM|도심\s*항공|비행체|드론|eVTOL|수직\s*이착륙")),
    ("SDV·HMI", 2, re.compile(r"소프트웨어\s*정의|SDV|음성\s*(?:인식|명령)|제스처|시선\s*(?:추적|인식)|홀로그램|증강\s*현실|가상\s*현실|디지털\s*트윈")),
    ("탄소·자원", 2, re.compile(r"탄소\s*포집|CCUS|이산화탄소\s*(?:포집|전환)|수소\s*환원|직접\s*환원|폐\s*배터리|희토류")),
    ("자율주행", 1, re.compile(r"자율\s*주행|무인\s*(?:주행|차량|배송)|원격\s*주행|자율\s*주차")),
    ("차세대 전지", 1, re.compile(r"전고체|리튬\s*메탈|리튬\s*금속|나트륨\s*이온|소듐\s*이온|리튬\s*황|건식\s*전극")),
    ("수소", 1, re.compile(r"수소(?!화)|연료\s*전지|암모니아")),
)
PATENT_BUZZ_DAYS = 7
PATENT_BUZZ_MIN = 4
PATENT_BUZZ_PER_DAY = 3


def patent_buzz(data, now):
    """KIPRIS 공개(patent_hunt) → 화제성 있는 최근 공개 [{…, topic, score, reasons, sameDay}] (공개일 최신부터)."""
    apps = {}
    for x in (data or {}).get("items", []) or []:
        if not isinstance(x, dict) or not x.get("applicationNumber") or not x.get("title"):
            continue
        a = apps.setdefault(x["applicationNumber"], {**x, "companies": []})
        if x.get("company") and x["company"] not in a["companies"]:
            a["companies"].append(x["company"])
    rows = []
    for a in apps.values():
        hits = [(name, w) for name, w, rx in PATENT_BUZZ_TOPICS if rx.search(str(a["title"]))]
        if hits and a["companies"]:
            topic, weight = max(hits, key=lambda t: t[1])
            rows.append({**a, "topic": topic, "weight": weight, "day": re.sub(r"\D", "", str(a.get("publicationDate") or ""))[:8]})
    dates, same = {}, {}
    for r in rows:
        for c in r["companies"]:
            dates.setdefault((c, r["topic"]), set()).add(r["day"])
        k = (tuple(sorted(r["companies"])), r["day"], r["topic"])
        same[k] = same.get(k, 0) + 1
    since = (now - timedelta(days=PATENT_BUZZ_DAYS)).strftime("%Y%m%d")
    picked = {}
    for r in rows:
        if r["day"] < since:
            continue
        n = same[(tuple(sorted(r["companies"])), r["day"], r["topic"])]
        others = [len(dates[(c, r["topic"])] - {r["day"]}) for c in r["companies"]]
        score, reasons = r["weight"], [f"기술 낱말 '{r['topic']}'"]
        if n >= 4:
            score += 2
            reasons.append(f"같은 날 같은 기술 {n}건")
        if all(o == 0 for o in others):
            score += 2
            reasons.append("특허 감시 창(약 5주)에서 이 회사가 처음 낸 기술")
        if r["weight"] <= 2 and all(o >= 4 for o in others):
            score -= 2
        if score < PATENT_BUZZ_MIN:
            continue
        key = (tuple(sorted(r["companies"])), r["day"], r["topic"])
        if key not in picked or score > picked[key]["score"]:
            picked[key] = {**r, "score": score, "reasons": reasons, "sameDay": n}
    out = []
    for day in sorted({p["day"] for p in picked.values()}, reverse=True):
        best = sorted((p for p in picked.values() if p["day"] == day), key=lambda p: (-p["score"], str(p.get("publicationNumber"))))
        out += best[:PATENT_BUZZ_PER_DAY]
    return out


def from_patent_buzz(data, now=None):
    """창의 기준은 특허 감시 자료가 만들어진 때(generatedAt) — 없으면 지금."""
    if now is None:
        try:
            now = datetime.fromisoformat(str((data or {}).get("generatedAt")))
        except ValueError:
            now = datetime.now(KST)
    out = []
    for x in patent_buzz(data, now):
        number = str(x.get("publicationNumber") or "")
        row = clue(kind="특허", source="KIPRIS 공개특허", title=f"{x['title']} ({', '.join(x['companies'])})",
                   url=f"https://doi.org/10.8080/{number}" if re.fullmatch(r"\d{13}", number) else None,
                   published=x.get("publicationDate"), companies=beats_in(x["title"], x["companies"]), tier=TIER_LEAD,
                   signal=x["topic"], key=number or x.get("applicationNumber"),
                   note=f"화제성: {' · '.join(x['reasons'])} — 특허 공개만으로 사업화·단독 판단 금지(적용·생산 확인)")
        row["buzz"] = {"score": x["score"], "topic": x["topic"], "sameDay": x["sameDay"]}
        out.append(row)
    return out


def from_g2b(data):
    out = []
    for x in (data or {}).get("notices", []) or []:
        if not isinstance(x, dict) or not x.get("noticeId"):
            continue
        companies = beats_in(x.get("title"))
        out.append(clue(kind="조달", source="나라장터", title=f"{x.get('title')} ({x.get('demandAgency') or x.get('issuingAgency') or ''})",
                        url=x.get("sourceUrl"), published=x.get("issueDate"), companies=companies,
                        tier=TIER_PUBLIC, signal=",".join(x.get("technologyTopics") or []),
                        key=f"{x.get('noticeId')}-{x.get('revision')}",
                        note="입찰 공고(낙찰·계약 아님)"))
    return out


def from_scoop(data):
    out = []
    data = data or {}
    for bucket, tier in (("items", TIER_CANDIDATE), ("leadSignals", TIER_LEAD), ("publicSignals", TIER_PUBLIC)):
        for x in data.get(bucket, []) or []:
            if not isinstance(x, dict):
                continue
            companies = beats_in(x.get("title"), x.get("companies") or [])
            # 단독 후보(items)는 주소·게시일을 originalSourceUrl·sources[]에만 둔다 — 그대로 읽으면 '게시일 미표기'·주소 없음
            # (10-31 운영: 현대차·현대모비스 자기주식처분결정 단서가 날짜·DART 주소 없이 떴다).
            first = next((s for s in x.get("sources") or [] if isinstance(s, dict)), {})
            url = x.get("url") or x.get("originalSourceUrl") or first.get("url")
            published = x.get("published") or first.get("published")
            receipt = None
            match = re.search(r"rcpNo=(\d{14})", str(x.get("url") or ""))  # 단서 id가 바뀌지 않게 접수번호는 예전처럼 url에서만
            if match:
                receipt = match.group(1)
            shown = re.search(r"rcpNo=(\d{14})", str(url or ""))
            title = x.get("title")
            details = [re.sub(r"\s+", " ", str(d)).strip() for d in x.get("details") or [] if str(d).strip()]
            if details and x.get("kind") == "공개 리콜 공지":
                # 묶음 제목('기아, 10월 30일 리콜 공지 1건')만으로는 차종·부품을 모른다 — 첫 공지 줄을 붙인다
                # (10-31 운영: 쏘렌토 저압연료라인 리콜이 '기아 리콜'로 찾아져 ICCU 리콜 기사가 근거로 붙었다)
                title = f"{title} — {details[0]}" + (f" 외 {len(details) - 1}건" if len(details) > 1 else "")
            # 12-07 운영 radar_clues: 레이더 단독 판정(scoop.json)이 DART 공시 「엘에스일렉트릭, 엘에스파워솔루션㈜ 지분 취득…592억원」을
            # items(단독 후보)에 넣어 '단독 후보'로 떴다(같은 줄 메모는 '공개 공시 · 단독 아님'). 일반 공시는 그 자체로 단독이 아니다(AGENTS) —
            # 공시가 원천인 후보는 취재 단서로 내리고 밝힌다(올리지는 않는다)
            filing = bucket == "items" and ("dart.fss.or.kr" in str(url or "") or str(x.get("originalSource") or "").upper() == "DART")
            note = x.get("verification") or x.get("coverageStatus") or ""
            if filing:
                note = "레이더 단독 판정은 후보로 올렸지만 공개 공시 자체는 단독이 아님 — 취재 단서로 내림" + (f" · {note}" if note else "")
            out.append(clue(kind=None, source=x.get("sourceName") or "레이더", title=title,
                            url=url, published=published, companies=companies,
                            tier=TIER_LEAD if filing else tier, signal=x.get("signalGroup") or x.get("kind") or bucket,
                            note=note, receipt=receipt,
                            key=x.get("id")))
            if shown and not out[-1]["receiptNo"]:
                out[-1]["receiptNo"] = shown.group(1)
    for x in data.get("heldDartResearch", []) or []:
        if not isinstance(x, dict):
            continue
        companies = beats_in(x.get("reportName"), x.get("company"))
        out.append(clue(kind=None, source="DART", title=f"{x.get('company')} · {x.get('reportName')}",
                        url=x.get("sourceUrl"), published=x.get("published"), companies=companies,
                        tier=TIER_PUBLIC, signal="held_dart_research",
                        note=f"보류: {x.get('officialFact') or x.get('holdReason')}", receipt=x.get("receiptNo")))
    return out


def from_contracts(data):
    out = []
    for x in (data or {}).get("items", []) or []:
        if not isinstance(x, dict) or not x.get("receiptNo"):
            continue
        report = re.sub(r"\s+", " ", str(x.get("report") or "")).strip()
        companies = beats_in(report, x.get("company"))
        out.append(clue(kind=None, source="DART", title=f"{x.get('company')} · {report}", url=x.get("sourceUrl"),
                        published=x.get("published"), companies=companies, tier=TIER_PUBLIC,
                        signal=x.get("category") or "", receipt=x.get("receiptNo"), note=correction_note(x)))
    return out


def from_federal_register(data):
    out = []
    for x in (data or {}).get("items", []) or []:
        if not isinstance(x, dict) or not x.get("title"):
            continue
        companies = beats_in("", x.get("companiesMentioned") or [])
        # 12-20 radar_clues: 「Certain Steel Nails From … Vietnam」(2026-25714)은 본문을 읽고 출입처 이름이 없었는데
        # 메모가 '출입처(한국 수출자) 해당 여부 원문 확인'뿐이라 아직 안 본 고시처럼 읽혔다 — 본문을 본 결과를 적는다
        checked = x.get("status") == "body_checked"
        note = "본문에 기업명 확인" if companies else ("본문 대조: 출입처 이름 없음" if checked else "")
        out.append(clue(kind="해외", source="미 연방관보", title=x.get("title"), url=x.get("sourceUrl"),
                        published=x.get("published"), companies=companies, tier=TIER_PUBLIC,
                        signal=x.get("status") or "", key=x.get("sourceId"), note=note))
    return out


def from_overseas(data):
    out = []
    for x in (data or {}).get("documents", []) or []:
        if not isinstance(x, dict) or not x.get("title"):
            continue
        companies = beats_in("", x.get("companiesMentioned") or [])
        out.append(clue(kind="해외", source=x.get("source") or "해외 공고", title=x.get("title"),
                        url=x.get("sourceUrl"), published=x.get("published"), companies=companies,
                        tier=TIER_LEAD if companies else TIER_PUBLIC, signal=x.get("sourceType") or "",
                        key=x.get("sourceId"), note=x.get("notProven") or ""))
    return out


def from_governance(data):
    out = []
    for x in (data or {}).get("items", []) or []:
        if not isinstance(x, dict) or not (x.get("receiptNo") or x.get("groupKey")):
            continue
        companies = beats_in("", x.get("company"))
        change = x.get("ratioChange")
        # 첫 보고(10% 선을 넘어 처음 낸 임원·주요주주 보고)는 증감이 보유 전체라 '+10.00%p'가 아니다(governance_watch.insider_item firstReport)
        delta = f" {change:+.2f}%p" if isinstance(change, (int, float)) and not x.get("firstReport") else ""
        if delta and change == 0:  # 12-12: 계약 변경 보고가 '+0.00%p'로 — 비율은 그대로
            delta = " 비율 그대로"
        who = x.get("reporter") or ""
        role = f"({x['role']})" if x.get("role") else ""
        row = clue(kind=None, source="DART 지분공시", title=f"{x.get('company')} · {x.get('kind')} · {who}{role}{delta}",
                   url=x.get("url"), published=x.get("date"), companies=companies, tier=TIER_PUBLIC,
                   signal="governance", receipt=x.get("receiptNo"), key=x.get("groupKey"),
                   note=" ".join(x.get("tags") or []) + (f" 사유: {x['reason']}" if x.get("reason") else ""))
        row["routine"] = row["routine"] or bool(x.get("routine"))
        out.append(row)
    return out


def from_earnings(data):
    """Only filed companies whose same-period ratios moved past the flag lines become clues."""
    out = []
    period = ((data or {}).get("period") or {}).get("label") or ""
    for x in (data or {}).get("companies", []) or []:
        if not isinstance(x, dict) or x.get("status") != "filed" or not x.get("tags") or not x.get("url"):
            continue
        q = x.get("quarter") or x.get("annual") or {}
        r = q.get("ratios") or {}
        parts = [f"{label} {r[k]:.1f}%" for k, label in (("costRatio", "원가율"), ("sgaRatio", "판관비율"),
                                                       ("opMargin", "영업이익률")) if isinstance(r.get(k), (int, float))]
        row = clue(kind=None, source="DART 정기보고서", title=f"{x.get('company')} · {period} · " + " · ".join(parts),
                   url=x.get("url"), published=x.get("filedOn"), companies=beats_in("", x.get("company")),
                   tier=TIER_PUBLIC, signal="earnings", receipt=(x.get("receipts") or [None])[0],
                   note=" ".join(x.get("tags") or []) + f" ({x.get('basis', '')}, 전년 동기 대비)")
        out.append(row)
    return out


ADAPTERS = (
    ("scoop.json", from_scoop),
    ("pre_scoop.json", from_pre_scoop),
    ("digests/official_event_triage_latest.json", from_triage),
    ("digests/dart_beat_monitor_latest.json", from_dart_beat),
    ("digests/latest.json", from_morning),
    ("digests/recent_contracts_latest.json", from_contracts),
    ("digests/industry_official_hunt_latest.json", from_industry_hunt_ids),
    ("digests/nhtsa_official_latest.json", from_nhtsa),
    ("digests/crossborder_source_gap_latest.json", from_crossborder),
    # 12-18: 화제성 특허가 먼저 — 같은 공개번호가 최근 5건(shortlist)에도 있으면 이 줄(buzz 표시)에 합쳐진다
    ("digests/patent_hunt_latest.json", from_patent_buzz),
    ("digests/patent_reporting_triage_latest.json", from_patents),
    ("digests/g2b_tender_latest.json", from_g2b),
    ("digests/federal_register_evidence_latest.json", from_federal_register),
    ("digests/overseas_official_latest.json", from_overseas),
    ("digests/governance_latest.json", from_governance),
    ("digests/earnings_compare_latest.json", from_earnings),
)
TIER_RANK = {TIER_CANDIDATE: 3, TIER_LEAD: 2, TIER_PUBLIC: 1}


def merge_clues(rows):
    """One line per receipt/URL/title; keep the strongest source label and notes."""
    merged = {}
    for row in rows:
        key = row["receiptNo"] or row["url"] or row["title"]
        if not key:
            continue
        old = merged.get(key)
        if old is None:
            merged[key] = dict(row)
            if row.get("signal") == "governance":
                merged[key]["_govRoutine"] = bool(row.get("routine"))
            continue
        if row.get("signal") == "governance":
            old["_govRoutine"] = bool(row.get("routine"))
        if TIER_RANK[row["tier"]] > TIER_RANK[old["tier"]]:
            old["tier"] = row["tier"]
        for field in ("published", "url"):
            if not old.get(field) and row.get(field):
                old[field] = row[field]
        for name in row["companies"]:
            if name not in old["companies"]:
                old["companies"].append(name)
        # 지분공시 줄이 같은 접수번호의 DART 공시 줄에 합쳐지면 제목(보고서 이름)만 남아 보고자가 사라졌다
        # (11-22 radar_clues: '현대제철 · 임원ㆍ주요주주특정증권등소유상황보고서 — [10% 이상 주주로 첫 보고 · 보유 10.00%]', 누가 냈는지 없음)
        if row.get("signal") == "governance" and old.get("signal") != "governance":
            who = row["title"].split(" · ", 2)[-1].strip() if row["title"].count(" · ") >= 2 else ""
            if who and f"보고자 {who}" not in old["note"]:
                old["note"] = (f"보고자 {who} · " + old["note"]).strip(" ·")[:300]
        # 12-24 radar_clues: 엘에스일렉트릭 20261223800475 메모에 '정정표: 계약금액(원) … → …'가 두 번 붙었다(DART 원장 줄과 계약 원장 줄이
        # 같은 정정표를 적고, 계약 원장 줄에만 회사 설명이 더 있음) — 메모를 ' · ' 조각으로 보고 이미 있는 조각은 다시 붙이지 않는다
        have = old["note"].split(" · ") if old["note"] else []
        extra = [p for p in (row["note"].split(" · ") if row["note"] else []) if p and p not in have]
        if extra:
            old["note"] = (old["note"] + " · " + " · ".join(extra)).strip(" ·")[:300]
        if old["team"] == "그 외" and row["team"] != "그 외":
            old["team"] = row["team"]
    # 12-24 radar_clues: 엘에스일렉트릭 20261223800475 단서 제목이 '… — 변경 항목 대조 필요'로 남았는데 같은 줄 메모에 이미
    # '정정표: 계약금액(원) … → …'가 붙어 있었다(단독 화면 줄의 제목 꼬리가 DART 원장 줄의 정정표와 합쳐짐). 오늘의 레이더·단독 화면처럼
    # 정정표를 읽은 줄은 꼬리를 뗀다(id는 접수번호로 매겨 그대로).
    # 12-24 radar_clues: 포스코홀딩스 임원 3명의 소유상황보고서(12-22, 비율 그대로·0%)가 철강 칸 맨 앞 세 줄을 채웠다. 지분공시 감시는
    # 꼬리표 없는 소액 임원 보고를 일상(routine)으로 숨기는데, 같은 접수번호의 DART 원장 줄에 합쳐지면서 그 판단이 사라졌다.
    # 지분공시 쪽이 일상으로 본 보고는 합친 줄도 일상으로 둔다(다른 원천이 단서 이상으로 올린 줄은 그대로 보인다).
    for row in merged.values():
        if row.pop("_govRoutine", False) and row["tier"] == TIER_PUBLIC:
            row["routine"] = True
        if "정정표:" in row["note"]:
            row["title"] = re.sub(r"\s*—\s*변경 항목 대조 필요$", "", row["title"])
    return list(merged.values())


# ---------------------------------------------------------- press coverage
def tokens(text, drop=()):
    out = set()
    for tok in TOKEN.findall(str(text or "")):
        low = tok.lower()
        if low in STOP or len(low) < 2 or low in drop:
            continue
        out.add(low)
    return out


# Filing/event families: a headline about the same company and the same kind of
# event within a week of the official date is a candidate prior report.
# 12-24 radar_clues: 엘에스일렉트릭 정정 공급계약 단서에 같은 날 핀포인트뉴스 「중국, 희토류 통제 해외 장비까지 확대하나…글로벌 공급망
# 비상」·「미중 기술전쟁에 반도체 공급망 휘청…」이 유사 제목으로 붙었다 — '공급망'(supply chain)은 공급계약 기사가 아니다
EVENT_FAMILIES = (
    (re.compile(r"공급계약|단일판매|수주"), re.compile(r"공급계약|수주|계약|공급(?!망)")),
    (re.compile(r"신규시설투자|시설투자|공장등록|증설"), re.compile(r"투자|증설|공장|설비|신설")),
    (re.compile(r"타법인주식|출자|지분"), re.compile(r"지분|인수|취득|출자|매입")),
    (re.compile(r"영업양도|영업양수|자산양도|분할|합병"), re.compile(r"양도|양수|매각|이관|분할|합병|넘긴")),
    (re.compile(r"유상증자|무상증자"), re.compile(r"증자")),
    (re.compile(r"자기주식|주식소각"), re.compile(r"자사주|자기주식|소각")),
    (re.compile(r"리콜|recall", re.I), re.compile(r"리콜|결함|시정조치")),
    (re.compile(r"영업\(잠정\)실적|영업실적"), re.compile(r"실적|영업이익|매출|판매")),
    (re.compile(r"기업가치제고"), re.compile(r"밸류업|기업가치")),
    (re.compile(r"소송|가처분|판결"), re.compile(r"소송|가처분|판결|패소|승소")),
)


# 12-20: 무역구제 고시는 영문 제목이라 낱말이 국문 기사와 안 겹친다 — 12-17 미 관보 「Welded Line Pipe From the Republic of Korea:
# Final Results of Antidumping Duty…」가 하루 앞선 [단독] '美, 한국산 송유관 반덤핑 관세'(12-16 23:34)를 두고도 '색인 0건'.
# 고시일 전후 7일·같은 출입처·제목에 무역구제 낱말과 같은 품목 낱말이 함께 있을 때만 유사 제목으로 잡는다. 품목을 모르는 고시는 안 묶는다
# (품목 없이 묶으면 '전기요금 상계관세 소송'·'열연 상계관세' 기사가 송유관·유정용강관 고시마다 붙었다)
# 12-20 뒤: 내식강(corrosion-resistant)은 국문 기사에 '내식성 철강'으로도 쓴다 — 12-18 관보 2026-25746 CORE 우회수출 예비 판정이
# 12-19 글로벌이코노믹 '태국산 내식성 철강 우회수출 예비판정'(포스코)을 두고 '색인 0건'이었다
TRADE_TRIGGER = re.compile(r"anti-?dumping|countervailing|safeguard|circumvention", re.I)
TRADE_HEADLINE = r"반덤핑|덤핑|상계관세|세이프가드|우회수출|무역구제"
TRADE_PRODUCTS = (
    (r"oil country tubular", r"유정용|OCTG"),
    (r"line pipe|welded (?:carbon )?(?:steel )?pipe|pipe and tube|standard pipe", r"강관|송유관|라인파이프"),
    (r"hot-rolled", r"열연"), (r"cold-rolled", r"냉연"), (r"corrosion-resistant", r"도금|내식|부식"),
    (r"cut-to-length plate", r"후판"), (r"grain-oriented|electrical steel", r"전기강판|방향성"),
    (r"power transformers?", r"변압기"), (r"rebar|reinforcing bar", r"철근"), (r"stainless", r"스테인리스"),
    (r"rubber", r"고무"), (r"polyethylene terephthalate|\bPET resin", r"PET|페트"),
)


def trade_family(text):
    if not TRADE_TRIGGER.search(text or ""):
        return None
    for en, ko in TRADE_PRODUCTS:
        if re.search(en, text, re.I):
            return re.compile(rf"^(?=.*(?:{TRADE_HEADLINE}))(?=.*(?:{ko}))", re.I)
    return None


def event_family(text):
    trade = trade_family(text)
    if trade:
        return trade
    for trigger, headline in EVENT_FAMILIES:
        if trigger.search(text or ""):
            return headline
    return None


class CoverageIndex:
    """Headline-only news index (Google News RSS). Similar ≠ same story."""

    def __init__(self, coverage, exclusive):
        self.rows = []
        self.ok = False
        self.generatedAt = stamp(coverage)
        for data in (coverage, exclusive):
            if not isinstance(data, dict):
                continue
            self.ok = True
            for x in data.get("items", []) or []:
                if not isinstance(x, dict) or not x.get("title"):
                    continue
                companies = [beat_name(c) for c in x.get("companies") or []]
                self.rows.append({
                    "title": str(x["title"])[:200], "source": x.get("sourceName"),
                    "published": day(x.get("published")), "url": x.get("url"),
                    "companies": {c for c in companies if c},
                    "tokens": tokens(x["title"]),
                })

    def check(self, item):
        if not self.ok:
            return {"status": "index_unavailable", "label": "대조 불가(뉴스 색인 없음)", "matches": []}
        companies = set(item["companies"])
        if not companies:
            return {"status": "not_compared", "label": "대조 안 함(출입처 기업 미식별)", "matches": []}
        drop = {c.lower() for c in companies} | {a.lower() for c in companies for a in scoop_scout.ALIASES.get(c, ())}
        mine = tokens(item["title"], drop)  # notes are boilerplate; titles only
        family = event_family(item["title"])
        official = parse_dt(item.get("published"))
        scored = []
        for row in self.rows:
            if not (companies & row["companies"]):
                continue
            overlap = len(mine & (row["tokens"] - drop))
            near = False
            if family and official and row["published"]:
                gap = (parse_dt(row["published"]) - official).days
                near = -1 <= gap <= 7 and bool(family.search(row["title"]))
            if overlap >= 2 or near:
                scored.append((overlap + (2 if near else 0), row["published"] or "", row))
        scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
        matches = [{"title": r["title"], "source": r["source"], "published": r["published"], "url": r["url"]}
                   for _, _, r in scored[:3]]
        if matches:
            return {"status": "similar_headlines",
                    "label": f"색인 유사 제목 {len(scored)}건(같은 기업·유사 낱말 또는 공시일 전후 7일 같은 유형) — 같은 사건인지 원문 확인 필요",
                    "matches": matches}
        return {"status": "none_in_index", "label": "색인 0건 — 미보도 증거 아님(제목 색인·365일)", "matches": []}


# -------------------------------------------------------------------- views
def load_press_history(root: Path):
    """1년 기보도 색인 전체(11-24부터 latest + 달 파일). 달 파일이 어긋나면 None — 색인 없음(0건 아님)과 같게."""
    try:
        from scripts.press_coverage_index import load_full_index
    except ModuleNotFoundError:
        from press_coverage_index import load_full_index
    try:
        return load_full_index(root / "digests/press_coverage_index_latest.json")
    except (OSError, ValueError):
        return None


def build_clues(root: Path, now: datetime, previous=None, horizon_days=45):
    rows, sources = [], []
    for rel, adapter in ADAPTERS:
        data = load(root / rel)
        got = adapter(data) if data is not None else []
        sources.append({"file": rel, "generatedAt": stamp(data), "rows": len(got),
                        "status": "missing" if data is None else "read"})
        rows.extend(got)
    rows = merge_clues(rows)
    cutoff = (now - timedelta(days=horizon_days)).strftime("%Y-%m-%d")
    rows = [r for r in rows if not r["published"] or r["published"] >= cutoff]
    index = CoverageIndex(load_press_history(root),
                          load(root / "digests/historical_exclusive_press_index_latest.json"))
    # 12-23: 같은 문서가 다른 원천 줄로 합쳐지면(앞선 원천이 바뀌면) id가 바뀐다 — 11-23 미 관보 냉연 상계관세(2026-23802)가
    # 해외 공식 원천 id(12-14부터 봄)에서 미 관보 원천 id로 바뀌며 firstSeen이 12-23 09:35가 되어 radar_clues '최근 14시간 새로 잡힌 것'에
    # 한 달 전 고시가 올라왔다. id로 못 찾으면 합치는 열쇠(접수번호·주소·제목)로 처음 본 시각을 이어 받는다.
    seen_before, seen_key = {}, {}
    for old in (previous or {}).get("items", []) or []:
        if isinstance(old, dict) and old.get("id") and old.get("firstSeen"):
            seen_before[old["id"]] = old["firstSeen"]
            key = old.get("receiptNo") or old.get("url") or old.get("title")
            if key and (key not in seen_key or old["firstSeen"] < seen_key[key]):
                seen_key[key] = old["firstSeen"]
    stamp_now = now.isoformat(timespec="seconds")
    for row in rows:
        row["coverage"] = index.check(row)
        row["firstSeen"] = seen_before.get(row["id"]) or seen_key.get(row["receiptNo"] or row["url"] or row["title"]) or stamp_now
    # newest first inside each team/tier; procedural filings last
    rows.sort(key=lambda r: r["published"] or "0000", reverse=True)
    rows.sort(key=lambda r: (TEAM_ORDER.index(r["team"]), r["routine"], -TIER_RANK[r["tier"]]))
    return {
        "schema": SCHEMA, "generatedAt": stamp_now, "horizonDays": horizon_days,
        "coverageIndexGeneratedAt": index.generatedAt,
        "rules": [
            "출처가 붙인 단계(공개 원자료 추적/취재 단서·단독 미확정/단독 후보)를 올리지 않는다.",
            "published는 공식 게시일, firstSeen은 이 뷰가 처음 본 시각이다. 섞지 않는다.",
            "색인 0건은 미보도 증거가 아니다. 유사 제목은 같은 사건이라는 증거가 아니다.",
        ],
        "sources": sources, "count": len(rows), "items": rows,
    }


TOPIC_LABEL = {"productionCapacity": "생산능력", "productionActual": "생산실적", "segmentSales": "부문 매출",
               "utilization": "가동률", "orderBacklog": "수주잔고"}
BEAT_HS2 = {"27", "28", "29", "38", "39", "40", "72", "73", "74", "75", "76", "79", "84", "85", "87"}


def pct(value):
    try:
        return round(float(value), 1)
    except (TypeError, ValueError):
        return None


def stat_tags(change, extra=()):
    tags = list(extra)
    if change is None:
        return tags
    if abs(change) >= 30:
        tags.append("[급변]")
    if change >= 100:
        tags.append(f"[{change / 100 + 1:.1f}배]")
    return tags


def stat(*, kind, label, team, period, current, prior, unit, change, source, urls, generated,
         company=None, caveat="", tags=(), key=None):
    strength = min(100, abs(change or 0)) + (20 if company else 0) + 10 * len([t for t in tags if t])
    return {
        "id": clue_id(kind, key or label, period), "kind": kind, "team": team, "company": company,
        "label": label, "period": period, "current": current, "prior": prior, "unit": unit,
        "changePercent": change, "tags": stat_tags(change, tags), "strength": round(strength, 1),
        "source": source, "sourceUrls": [u for u in urls if https_url(u)], "sourceGeneratedAt": generated,
        "caveat": caveat,
    }


def from_tenday(data):
    out = []
    data = data or {}
    observed = [o for o in data.get("observed", []) or [] if isinstance(o, dict)]
    for x in data.get("focus", []) or []:
        if not isinstance(x, dict):
            continue
        change = pct(x.get("yoyPercent"))
        same = []
        for o in observed:
            if o.get("cutoff") != x.get("cutoff") or o.get("series") != x.get("series"):
                continue
            for it in o.get("items") or []:
                if isinstance(it, dict) and it.get("name") == x.get("item"):
                    try:
                        same.append((o.get("month"), float(it.get("amountKUsd"))))
                    except (TypeError, ValueError):
                        pass
        extra = []
        try:
            current = float(x.get("amountKUsd"))
            if len(same) >= 6 and current >= max(v for _, v in same):
                first = min(m for m, _ in same)
                extra.append(f"[관측 구간 최대: {first[:4]}.{first[4:]}~]")
        except (TypeError, ValueError):
            pass
        item = str(x.get("item") or "")
        team = ("철강·비철" if "철강" in item else "자동차" if ("승용차" in item or "자동차" in item) else
                "전력·에너지" if any(k in item for k in ("가스", "석유", "원유", "석탄", "전기", "전력")) else
                "화학·소재" if any(k in item for k in ("화학", "플라스틱", "합성수지")) else "그 외")
        # 12-12 운영: 수입 잠정치(imp_item — 원유·가스·석탄·수입 승용차)까지 '수출'로 적혀 '원유 수출 33억 달러'처럼 읽혔다.
        # 수입 줄은 '수입'으로, 같은 품목 이름(석유제품·승용차)이 수출과 겹치지 않게 id 열쇠도 나눈다(수출 줄 id는 그대로).
        imported = x.get("series") == "imp_item"
        flow = "수입" if imported else "수출"
        out.append(stat(kind="customs_tenday", label=f"{item} {flow} {x.get('month', '')[:4]}.{x.get('month', '')[4:]} {x.get('periodLabel')}일 (관세청 10일 잠정치)",
                        team=team, period=f"{x.get('month')}-{x.get('cutoff')}", current=x.get("amountKUsd"),
                        prior=x.get("priorYearAmountKUsd"), unit="천달러", change=change,
                        source="관세청 수출입 10일 잠정치", urls=[x.get("sourceUrl")], generated=stamp(data),
                        caveat="잠정치·품목군 합계(개별 기업 실적 아님)", tags=extra, key=f"수입 {item}" if imported else item))
    return out


def from_customs_five(data):
    out = []
    for svc in (data or {}).get("services", []) or []:
        # 12-20: HS 코드는 '시도별 품목별'(regional)뿐이다. 성질별 국가별 코드 27701(기타의 철강재)이 앞 두 자리가
        # 우연히 출입 HS2(27)와 같아 「중국 - 기타의 철강재(HS27701)」·「지역·HS2 품목군」으로 잘못 나갔다 —
        # 성질별·신성질별·종류별 코드는 HS로 읽지 않는다.
        if not isinstance(svc, dict) or svc.get("id") != "regional":
            continue
        for row in svc.get("rows", []) or []:
            if not isinstance(row, dict):
                continue
            code = str(row.get("code") or "")
            change = pct(row.get("changePercent"))
            if code[:2] not in BEAT_HS2 or change is None or abs(change) < 30:
                continue
            try:
                if float(row.get("current") or 0) < 10000:  # < 1천만 달러: too small for a stat line
                    continue
            except (TypeError, ValueError):
                continue
            name = str(row.get("name") or "")
            team = ("철강·비철" if code[:2] in {"72", "73", "74", "75", "76", "79"} or
                    any(k in name for k in ("철강", "비철", "구리", "아연", "알루미늄", "니켈")) else
                    "자동차" if code[:2] in {"87", "40"} else
                    "전력·에너지" if code[:2] in {"85", "84", "27"} else "화학·소재")
            # 12-12 radar_stats: '충남 전기기기(HS85) 수출 202610' — 다른 통계 줄(2026.11)과 달의 꼴을 맞추고,
            # 비교 기준(수집기 compare: 전년 같은 달·같은 분류)을 주의에 적는다(id 열쇠는 그대로)
            month = str(row.get("month") or "")
            shown = f"{month[:4]}.{month[4:]}" if re.fullmatch(r"\d{6}", month) else month
            label = f"{row.get('market') or ''} {row.get('name')}(HS{code}) {row.get('flow')} {shown}"
            out.append(stat(kind="customs_regional", label=label.strip(), team=team, period=row.get("month"),
                            current=row.get("current"), prior=row.get("previous"), unit=svc.get("unit") or "",
                            change=change, source=f"관세청 {svc.get('name')}", urls=[row.get("sourceUrl")],
                            generated=stamp(data), caveat="지역·HS2 품목군(기업 귀속 미확인). 전년 같은 달 대비",
                            key=f"{svc.get('id')}|{row.get('market')}|{code}|{row.get('flow')}"))
    return out


def from_hs_trends(data):
    out = []
    for x in (data or {}).get("items", []) or []:
        if not isinstance(x, dict):
            continue
        totals = ((x.get("comparison") or {}).get("totals") or {})
        change = pct(totals.get("exportValueYoYPercent"))
        months = (x.get("comparison") or {}).get("comparableMonths") or []
        year = (x.get("comparison") or {}).get("year")
        label = f"HS{x.get('hs4')} {x.get('label')} 수출 {year}년 {months[0] if months else ''}~{months[-1] if months else ''}월 누적"
        hs = str(x.get("hs4") or "")
        team = "철강·비철" if hs.startswith("72") else "자동차" if hs.startswith("87") else "전력·에너지"
        unit_change = pct(totals.get("unitValueYoYPercent") or totals.get("exportUnitValueYoYPercent"))
        extra = [f"[단가 {unit_change:+.1f}%]"] if unit_change is not None and abs(unit_change) >= 10 else []
        out.append(stat(kind="hs_trend", label=label, team=team, period=f"{year}", current=totals.get("currentExportUsd"),
                        prior=totals.get("previousExportUsd"), unit="달러", change=change, source="관세청 HS 품목별",
                        urls=[x.get("sourceUrl")], generated=stamp(data), caveat=x.get("scopeWarning") or "",
                        tags=extra, key=hs))
    return out


def from_hs6_monthly(data):
    """HS6 월별 수출(철강재 등은 수입도) — 마지막 달이 가진 기간 안 최대이거나 전년 같은 달보다 30% 넘게 변하면 한 줄(12-01).
    기자가 쓴 '고압 전선(HS 854460) 10월 수출 1억7351만달러 월간 최대'(11-26 패키지) 꼴을 수집기가 먼저 짚는다. 500만달러 미만 달은 뺀다."""
    out = []
    series = []
    for x in (data or {}).get("items", []) or []:
        if not isinstance(x, dict):
            continue
        series.append((x, x.get("monthly"), "", [("export", "수출")] + ([("import", "수입")] if x.get("watchImport") else [])))
        us = ((x.get("byCountry") or {}).get("US") or {}).get("monthly")
        if us:
            series.append((x, us, "미국향 ", [("export", "수출")]))   # 12-01: 기자 기사 '… 미국향 116%↑' 꼴
        cn = ((x.get("byCountry") or {}).get("CN") or {}).get("monthly")
        if cn:
            series.append((x, cn, "중국산 ", [("import", "수입")]))   # 12-01: 중국산 철강재·HDPE 수입(반덤핑 맥락)
    for x, mon, where, flows in series:
        if not isinstance(mon, dict) or len(mon) < 13:
            continue
        months = sorted(mon)
        last = months[-1]
        for flow, name in flows:
            try:
                vals = {m: float((mon[m] or {}).get(f"{flow}Usd") or 0) for m in months}
            except (TypeError, ValueError):
                continue
            cur = vals[last]
            if cur < 5_000_000:
                continue
            prior = vals.get(f"{int(last[:4]) - 1}{last[4:]}")
            change = pct((cur / prior - 1) * 100) if prior else None
            before = [vals[m] for m in months[:-1]]
            tags = [f"[관측 구간 최대: {months[0][:4]}.{months[0][4:]}~]"] if len(before) >= 12 and cur > max(before) else []
            if not tags and (change is None or abs(change) < 30):
                continue
            # 12-12 radar_stats: '미국향 수출' 줄 출처·주의에도 '국가 전체'(모든 상대국 합계라는 뜻)가 붙어 미국 한정인지 헷갈렸다.
            scope = f"한국 전체의 {where.strip()}" if where else "국가 전체"
            out.append(stat(kind="customs_hs6_month", label=f"HS{x.get('hs6')} {x.get('label')} {where}{name} {last[:4]}.{last[4:]}",
                            team=x.get("team") or "그 외", period=last, current=f"{cur:.0f}", prior=f"{prior:.0f}" if prior else None,
                            unit="달러", change=change, source=f"관세청 품목별 수출입실적(HS6·월, {scope})", urls=[x.get("sourceUrl")],
                            generated=stamp(data), caveat=f"{scope} HS6 품목군(기업 귀속 미확인). 전년 같은 달 대비", tags=tags,
                            key=f"{x.get('hs6')}|{where.strip() or 'ALL'}|{flow}"))
    return out


# 공시 표 줄 이름 다듬기(화면만 — 비교 열쇠는 그대로). 11-23 radar_stats: 'HL만도 부문 매출 (자산항목:비품 / 인도 / …)' — 수집기가 표 앞
# 대괄호 글을 회사(보고 주체)로 읽는데, 앞 구역 유형자산 표의 '[자산항목 : 비품]'·'[산출근거]'·'[주요시설현황]' 같은 표 제목이 매출 표까지 이어졌다.
# '운 송'·'하 역'처럼 정렬용 공백이 낀 두 글자 낱말은 붙인다.
CAPTION_ENTITY = re.compile(r"^(?:자산항목|\(참고\)|\d+\.)|산출근거|현황$|주요제품$")
SPACED_WORD = re.compile(r"(?<![가-힣])([가-힣]) ([가-힣])(?![가-힣])")


def tidy_label(text):
    return SPACED_WORD.sub(r"\1\2", str(text or "")).strip()


def from_metric_changes(data, kind, source, items_key):
    out = []
    for x in (data or {}).get(items_key, []) or []:
        if not isinstance(x, dict):
            continue
        company = beat_name(x.get("company"))
        change = pct(x.get("percentChange") if "percentChange" in x else x.get("changePercent"))
        if change is None or abs(change) < 10:
            continue
        # 열쇠(항목 id·판정 기록이 붙는 곳)는 예전 그대로 원래 이름으로 — 화면 이름만 다듬는다
        raw = " / ".join(str(v) for v in (x.get("rowIdentity") or []))
        row = " / ".join(tidy_label(v) for v in (x.get("rowIdentity") or []))
        entity = str(x.get("reportingEntity") or "")
        if entity:
            raw = entity + " / " + raw
        if entity and not CAPTION_ENTITY.search(entity):
            row = entity + " / " + row
        topic = TOPIC_LABEL.get(x.get("topic"), x.get("topic"))
        period = (f"{x.get('fromYear')}→{x.get('toYear')}" + (f" {x.get('period')}월 누적" if x.get("period") else ""))
        out.append(stat(kind=kind, label=f"{company or x.get('company')} {topic} ({row})", team=team_for([company] if company else []),
                        period=period, current=x.get("currentValue") or x.get("to"), prior=x.get("priorValue") or x.get("from"),
                        unit=x.get("unit") or "", change=change, source=source, urls=x.get("sourceUrls") or [],
                        generated=stamp(data), company=company,
                        caveat="공시 원문 표 숫자 변동만 확인(물량·사업 영향·기보도 미확인)",
                        key=f"{x.get('company')}|{x.get('topic')}|{raw}"))
    return out


def from_peer(data):
    out = []
    for x in (data or {}).get("findings", []) or []:
        if not isinstance(x, dict):
            continue
        company = beat_name(x.get("company"))
        urls = [s.get("url") for s in x.get("sources") or [] if isinstance(s, dict)]
        out.append(stat(kind="peer_gap", label=f"{company or x.get('company')} {x.get('metric')} ({x.get('group')})",
                        team=team_for([company] if company else []), period=f"{x.get('year')} {x.get('period')}",
                        current=x.get("latestYoYPercent"), prior=x.get("comparisonMedianPercent"), unit="%",
                        change=pct(x.get("gapPp")), source="OpenDART 재무 비교", urls=urls, generated=stamp(data),
                        company=company, caveat="비교기업 중앙값과의 격차(%p). 원인 미확인",
                        key=f"{x.get('company')}|{x.get('metric')}|{x.get('year')}"))
    return out


def rank_stats(rows):
    """세기순 — 세기는 변화율을 100에서 자르므로(2배 넘으면 모두 같은 몫), 같은 세기 안에서는 변화 폭이 큰 줄을 먼저.
    12-12 운영: radar_stats에서 [8.3배] 배전·제어반 수출이 [2.1배]·[2.3배] 뒤, [4.1배] H형강이 [2.5배] 줄들 뒤에 섰다(수집 순서대로)."""
    return sorted(rows, key=lambda r: (r["strength"], abs(r.get("changePercent") or 0)), reverse=True)


def build_stats(root: Path, now: datetime):
    rows = []
    rows += from_tenday(load(root / "digests/customs_tenday_latest.json"))
    rows += from_customs_five(load(root / "digests/customs_five_latest.json"))
    rows += from_hs_trends(load(root / "digests/hs_trends_latest.json"))
    rows += from_hs6_monthly(load(root / "digests/customs_hs6_latest.json"))
    rows += from_metric_changes(load(root / "digests/recent_metric_changes_latest.json"),
                                "dart_business_recent", "DART 분기·반기 사업의 내용", "items")
    rows += from_metric_changes(load(root / "digests/business_metrics_latest.json"),
                                "dart_business_annual", "DART 사업보고서 사업의 내용", "findings")
    rows += from_peer(load(root / "digests/peer_financial_latest.json"))
    seen, unique = set(), []
    for row in rank_stats(rows):
        if row["id"] in seen:
            continue
        seen.add(row["id"])
        unique.append(row)
    return {"schema": SCHEMA, "generatedAt": now.isoformat(timespec="seconds"),
            "rules": ["관세청 HS 기준 숫자와 기업 공시 숫자를 한 문장에 섞지 않는다.",
                      "[관측 구간 최대]는 이 레이더가 가진 기간 안에서의 최대이지 '역대'가 아니다.",
                      "통계 줄은 기사 재료이지 단독 판정이 아니다. 같은 통계를 다른 매체가 이미 썼는지 news_check로 본다."],
            "count": len(unique), "items": unique}


def strip_publisher(title):
    """구글 뉴스 제목 끝 매체 꼬리 떼기 — 역추적과 같은 규칙(exclusive_reverse_trace.strip_publisher)."""
    from scripts.exclusive_reverse_trace import strip_publisher as strip
    return strip(title)


def outlet_name(name):
    """구글 뉴스 RSS가 매체 이름 칸에 주소를 넣은 것('https://www.the-today.com/')은 도메인('the-today.com')으로 — 같은 매체가
    이름 두 가지로 갈려 보이지 않게(12-12 dandok_monitor: 'https://www.the-today.com/'와 'the-today.com'이 섞여 나옴)."""
    s = str(name or "").strip()
    m = re.fullmatch(r"(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})/?", s, re.I)
    return m.group(1).lower() if m else (s or None)


def fold_same_outlet(rows):
    """같은 날 같은 매체의 같은 기사 두 줄을 한 줄로(긴 제목을 남김). 11-22 dandok_monitor: 이투데이 '[단독] 법원, 현대모비스 램프사업'(잘린 제목,
    '...' 표시 없음 — 역추적 묶음은 16자 미만 제목을 그대로 둔다)과 온전한 제목이 두 줄, 전기신문 SK온 기사가 '입찰 도전'·'입찰 참여'로 제목만 바꿔 두 줄."""
    from difflib import SequenceMatcher
    from scripts.exclusive_reverse_trace import story_key
    out = []
    for r in rows:
        k = story_key(r.get("title"))
        hit = None
        for o in out:
            if o["published"] != r["published"] or o.get("source") != r.get("source") or not o.get("source"):
                continue
            ko = story_key(o.get("title"))
            short, long_ = sorted((k, ko), key=len)
            if (len(short) >= 6 and long_.startswith(short)) or SequenceMatcher(None, k, ko).ratio() >= 0.9:
                hit = o
                break
        if hit is None:
            out.append(r)
        elif len(k) > len(story_key(hit.get("title"))):
            hit.update({"title": r["title"], "url": r.get("url") or hit.get("url")})
    return out


def build_dandok(root: Path, now: datetime, keep_days=120):
    from scripts.exclusive_reverse_trace import aware, best_title, fold_same_story
    rows, seen = [], set()
    data = load(root / "digests/historical_exclusive_press_index_latest.json") or {}
    cutoff = (now - timedelta(days=keep_days)).strftime("%Y-%m-%d")
    raw = [dict(x, id=x.get("id") or f"row{i}") for i, x in enumerate(data.get("items", []) or [])
           if isinstance(x, dict) and x.get("title") and (day(x.get("published")) or "") >= cutoff]
    # 같은 기사(네이버 잘린 제목·같은 매체 다른 주소·재게시)는 한 줄 — 역추적과 같은 규칙(11-03)
    foldable = [x for x in raw if aware(x.get("published")) is not None]
    folded = fold_same_story(foldable)
    others = {}
    for dup, lead in folded.items():
        others.setdefault(lead, []).append(next(x for x in foldable if x["id"] == dup))
    for x in raw:
        if x["id"] in folded:
            continue
        published = day(x.get("published"))
        title = strip_publisher(best_title(x, others.get(x["id"])))
        key = (title, x.get("sourceName"))
        if key in seen:
            continue
        seen.add(key)
        # '제네시스'·'현대차'가 둘 다 현대차로 바뀌면 '(현대차·현대차)'로 두 번 붙었다(11-22) — 한 번만
        companies = list(dict.fromkeys(c for c in (beat_name(c) for c in x.get("companies") or []) if c))
        rows.append({"published": published, "source": outlet_name(x.get("sourceName")), "title": title[:200],
                     "url": x.get("url"), "companies": companies, "team": team_for(companies)})
    rows.sort(key=lambda r: r["published"], reverse=True)
    rows = fold_same_outlet(rows)
    return {"schema": SCHEMA, "generatedAt": now.isoformat(timespec="seconds"),
            "sourceGeneratedAt": stamp(data), "status": data.get("status"),
            "note": "[단독] 기사 제목 색인(구글 뉴스 RSS는 12-18까지 쌓인 것, 그 뒤는 네이버 뉴스 API 최근분). 전문·원 게시시각 미검증. 목록에 없다고 단독이 아닌 건 아니다.",
            "count": len(rows), "items": rows}


def age_hours(value, now):
    parsed = parse_dt(value)
    return round((now - parsed).total_seconds() / 3600, 1) if parsed else None


PATENT_MAX_AGE = 54   # 평일 시간 — 아래 특허 파이프라인·KIPRIS 특허 줄이 같이 쓴다

HEALTH_FILES = (
    # 12-12(토) 15:38: 금요일 밤 GitHub 예약 판(03:02)이 12.6시간으로 '⚠ 레이더 단독 판정'이 떴다. 정시 요청(dispatch.mjs)은 평일
    # 06:40·08:00·15:00·18:00뿐이고 주말엔 늦게 오는 GitHub 예약('7,37 * * * *', 12-06 토는 8~9시간 간격)만 남는다 — 주말 시간은 빼고 센다.
    # 13시간: 평일 밤 18:00 칸 → 다음 날 06:40 칸이 12시간 40분이라 12시간이면 GitHub 예약이 밤에 안 돈 날 아침마다 거짓 ⚠.
    ("레이더 단독 판정(scoop.json)", "scoop.json", 13, "weekday-slots"),
    ("공식 원자료 직접 수집(pre_scoop.json)", "pre_scoop.json", 13, "weekday-slots"),
    ("자동차 뉴스 수집", "digests/auto_news_feed_health_latest.json", 12),
    ("DART 출입처 공시", "digests/dart_beat_run_health_latest.json", 30),
    ("공식 사건 분류", "digests/official_event_triage_latest.json", 30),
    ("기보도 뉴스 색인", "digests/press_coverage_index_latest.json", 30),
    ("[단독] 기사 색인", "digests/historical_exclusive_press_index_latest.json", 30),
    # 평일(월~금 08:10)만 도는 원천: 금요일 판이 일요일 아침에 48시간을 넘겨 매주 거짓 ⚠가 떴다(11-22).
    ("계약 공시 원장", "digests/recent_contracts_latest.json", 48, "weekdays"),
    ("관세청 10일 잠정치", "digests/customs_tenday_latest.json", 24 * 12),
    # 12-20: 특허 공개 수집(kipris-patent-hunt)은 평일 06:30(정시 요청 08:30)만 돌고, 몫이 모자란 달엔 화·목을 쉰다(stretch_skip).
    # 주말을 빼지 않은 72시간 문턱은 금요일 08:34 판이 월요일 08:34에 72시간을 넘어 월요일 판이 들어오기 전 거짓 ⚠가 될 수 있었고,
    # 수요일 판을 놓쳐도 목요일 아침에야 알렸다. 주말을 빼고 54시간(월→수 쉬는 날 48시간 + 늦게 오는 실행 6시간).
    ("특허 파이프라인", "digests/patent_run_health_latest.json", PATENT_MAX_AGE, "weekdays"),
    # 12-19(토): 지분공시(정시 평일 07:40)·공시 시즌 비교표(평일 17:40·21:40)도 평일만 돈다 — 주말 시간을 빼지 않아 토요일 오후
    # '지분공시 32.3시간 전'만 보였고, 문턱을 96시간으로 넉넉히 잡아 월요일 판을 놓쳐도 목요일에야 ⚠가 떴다. 계약 공시 원장처럼 센다.
    ("지분공시(대량보유·임원 소유)", "digests/governance_latest.json", 48, "weekdays"),
    ("공시 시즌 비교표(원가율·판관비율·직원 수)", "digests/earnings_compare_latest.json", 48, "weekdays"),
)


def weekend_hours(value, now):
    """value~now 사이에서 한국 시각 토·일에 걸친 시간. 평일만 도는 원천의 경과 시간에서 뺀다."""
    start = parse_dt(value)
    if not start or start >= now:
        return 0.0
    start, end = start.astimezone(KST), now.astimezone(KST)
    total, day0 = 0.0, start.replace(hour=0, minute=0, second=0, microsecond=0)
    while day0 < end:
        day1 = day0 + timedelta(days=1)
        if day0.weekday() >= 5:
            total += (min(end, day1) - max(start, day0)).total_seconds() / 3600
        day0 = day1
    return round(max(total, 0.0), 1)


# 12-12 radar_health: 원천 상태 줄에 'source_requests_completed'·'dart_official_source_execution_health' 같은 내부 상태 낱말이 그대로 나왔고,
# 자동차 뉴스 수집의 'incomplete_queries_or_provider_errors'(일부 질의 실패)와 DART 출입처 공시의 실제 결과(executionResult —
# status는 늘 같은 낱말)는 ⚠로 세지 않았다. 결과 낱말을 한국어로 풀고 실패·누락은 문제로 센다.
HEALTH_RESULT_FIELD = {"digests/dart_beat_run_health_latest.json": "executionResult"}
HEALTH_STATUS_KO = {
    "source_requests_completed": "정상(질의 모두 응답)",
    "incomplete_queries_or_provider_errors": "일부 질의 실패·누락",
    "checked_but_insufficient_recent_news": "받았지만 최근 기사 적음",
    "official_list_published": "정상(공시 목록 발행)",
    "official_list_published_registry_refresh_incomplete": "공시 목록 발행 · 회사 코드 갱신은 못 함",
    "official_list_published_event_queue_unsynchronized": "공시 목록 발행 · 공식 사건 분류에 아직 안 들어감",
    "failed_or_skipped_last_execution_old_data_preserved": "마지막 실행 실패·건너뜀 — 예전 자료 그대로",
    "official_date_triage": "정상",
    "observed_domestic_press_index_not_complete_coverage": "정상(전수 색인 아님)",
    "historical_industry_exclusive_rss_partial_index": "정상(RSS 일부 색인)",
    "official_provisional_10day_context_not_exclusive": "정상(잠정치)",
}
HEALTH_STATUS_BAD = {"incomplete_queries_or_provider_errors", "failed_or_skipped_last_execution_old_data_preserved"}


def read_health_status(root: Path, row):
    """원천 상태 줄의 결과 낱말을 한국어로, 실패·누락 결과는 문제로(원래 낱말은 statusCode에 남긴다)."""
    field = HEALTH_RESULT_FIELD.get(row.get("file"))
    raw = str((load(root / row["file"]) or {}).get(field) or row["status"]) if field else row["status"]
    if raw in HEALTH_STATUS_KO:
        row["statusCode"], row["status"] = raw, HEALTH_STATUS_KO[raw]
    if raw in HEALTH_STATUS_BAD:
        row["problem"] = True
    return row


SIZE_WARN = 0.8


def publish_size_rows(root: Path):
    """발행 상한의 80%를 넘은 결과 파일(11-24): 1년 기보도 색인이 12MiB 상한을 넘어 Auto Desk 발행이 04:50부터
    19회 연속 실패했는데, 그 전까지 어디에도 '곧 찬다'는 표시가 없었다. 넘으면 그 모드의 발행 전체가 멈춘다."""
    try:
        from scripts.publish_newsroom_outputs import OUTPUTS, output_size_limit
    except ModuleNotFoundError:
        from publish_newsroom_outputs import OUTPUTS, output_size_limit
    rows = []
    shards = sorted(str(x.relative_to(root)) for x in [*(root / "digests/press_coverage_index").glob("*.json"),
                                                       *(root / "archive").glob("*.json")])
    for mode, names in [*OUTPUTS.items(), ("news", shards)]:
        for rel in names:
            path = root / rel
            if not path.is_file():
                continue
            size, cap = path.stat().st_size, output_size_limit(rel)
            if size < cap * SIZE_WARN:
                continue
            rows.append({"source": f"발행 파일 크기 {rel}", "file": rel, "status": "발행 상한 가까움",
                         "generatedAt": None, "ageHours": None, "expectedMaxAgeHours": None, "problem": True,
                         "note": f"{size / 1048576:.1f}MiB / 상한 {cap // 1048576}MiB({size * 100 // cap}%) — 넘으면 '{mode}' 발행 전체가 멈춘다"
                                 "(11-24 Auto Desk 19회 연속 실패). 보존 기간·파일 분할 조정 필요"})
    return rows


PUBLISHER_REFUSAL_MIN = 3
CHRONIC_DAYS = 7


def error_label(kind):
    """외신 수집이 적은 오류 이름을 사람 말로: 'HTTPError_403' → 'HTTP 403'(12-23부터 상태 번호를 붙여 적음), 옛 'HTTPError'는 그대로."""
    m = re.fullmatch(r"HTTPError_(\d{3})", str(kind or ""))
    return f"HTTP {m.group(1)}" if m else (str(kind) if kind else "오류")


def publisher_refusal_rows(root: Path, now: datetime):
    """해외 매체 RSS가 계속 거절할 때(12-13): offshoreWIND.biz·Offshore Energy가 11-25부터 21회 연속 HTTPError였는데
    외신 수집은 매체를 쉬게 하고(publisherFeedBackoff) 넘어가서 이 도구는 '문제 0곳'이었다. 해상풍력 외신 0건은 미확인이다.
    한두 번 실패(시간 초과 등)는 다음 실행에 다시 읽으므로 PUBLISHER_REFUSAL_MIN회부터 싣는다."""
    rel = "digests/global_news_feed_health_latest.json"
    doc = load(root / rel) or {}
    backoff = doc.get("publisherFeedBackoff") if isinstance(doc, dict) else None
    rows = []
    for name, b in sorted((backoff or {}).items()):
        if not isinstance(b, dict):
            continue
        try:
            n = int(b.get("failures") or 0)
        except (TypeError, ValueError):
            continue
        if n < PUBLISHER_REFUSAL_MIN:
            continue
        since, until = str(b.get("since") or ""), str(b.get("until") or "")
        # 12-17: robots.txt를 못 읽어(429 등) 피드를 부르지 않는 중이면 그렇게 적는다(지난 '다음 재시도' 시각을 그대로 보이지 않게)
        robots = b.get("robotsUnknown")
        # 12-18: robots.txt를 못 읽는 상태가 CHRONIC_DAYS일 넘게 이어지면(offshoreWIND.biz·Offshore Energy — 11-25부터 GitHub 실행기에
        # robots.txt까지 HTTP 429) 새 고장이 아니라 알려진 한계다 — 안내 줄로 남기고 문제 수에는 넣지 않는다(매일 맨 위 ⚠ 두 줄이 같은 내용)
        try:
            days = (now - datetime.fromisoformat(since)).total_seconds() / 86400 if since else 0
        except ValueError:
            days = 0
        chronic = bool(robots) and days >= CHRONIC_DAYS
        rows.append({"source": f"해외 매체 RSS {name}", "file": rel, "status": "robots_unknown" if robots else "refused_backoff",
                     "generatedAt": None, "ageHours": None, "expectedMaxAgeHours": None, "problem": not chronic,
                     **({"chronic": True} if chronic else {}),
                     "note": f"{n}회 연속 실패({error_label(b.get('errorType'))})" + (f", {since[:16].replace('T', ' ')}부터" if since else "")
                             + (f" · robots.txt를 못 읽어({'HTTP ' + str(robots) if isinstance(robots, int) else robots if isinstance(robots, str) else '응답 없음'}) 피드를 부르지 않음 — 6시간마다 robots.txt 다시 확인"
                                if robots else (f" · 다음 재시도 {until[:16].replace('T', ' ')}" if until else ""))
                             + " — 이 매체의 새 기사 0건은 미확인"
                             + (f" · {int(days)}일째 같은 상태 — 알려진 한계로 보고 문제 수에는 안 셈" if chronic else "")})
    return rows


def kipris_groups_note(ledger, now):
    """12-18: 묶음별 장부(특허 700·상표 180). 특허 공개 수집(patent_hunt)은 이달 남은 몫이 모자라면 요일을 걸러 쉬고 다음 실행이 직전
    결과 날짜부터 이어 읽는다(12-17 08:30 '오늘(화·목)은 쉼') — 그래서 하루 속도로 '한도 닿는 날'을 내다보지 않는다(12-18 #2006에서 뺌)."""
    used, lim = ledger.get("groupUsed") or {}, ledger.get("groupLimits") or {}
    parts = [f"{ko} {used.get(g)}/{lim.get(g)}" for g, ko in (("patent", "특허"), ("trademark", "상표")) if used.get(g) is not None and lim.get(g)]
    return (" · 묶음별 " + " · ".join(parts)) if parts else ""


def publisher_robots_rows(root: Path, now: datetime):
    """12-17: robots.txt가 이 수집기·AI 수집기 이름을 막아 외신 수집이 읽지 않는 매체 RSS — 고장이 아니라 지킴(문제 아님, 안내 줄).
    이 매체의 새 기사 0건은 미확인이다."""
    rel = "digests/global_news_feed_health_latest.json"
    doc = load(root / rel) or {}
    memo = doc.get("publisherRobots") if isinstance(doc, dict) else None
    blocked = sorted(n for n, m in (memo or {}).items() if isinstance(m, dict) and m.get("allowed") is False)
    if not blocked:
        return []
    return [{"source": f"해외 매체 RSS {', '.join(blocked)}", "file": rel, "status": "robots_blocked",
             "generatedAt": None, "ageHours": None, "expectedMaxAgeHours": None, "problem": False,
             "note": f"{len(blocked)}곳은 robots.txt가 AI 수집기 이름 등을 막아 읽지 않음(하루 한 번 robots.txt 다시 확인) — 이 매체들의 새 기사 0건은 미확인"}]


def translation_rows(root: Path, now: datetime):
    """12-18: 외신 번역 상태 — Workers AI 무료 일일 한도가 바닥나면(4006) 외신이 보조 번역·영어 원제로 실린다. 그때만 한 줄(건수만)."""
    rel = "digests/global_news_feed_health_latest.json"
    doc = load(root / rel) or {}
    tr = doc.get("translation") if isinstance(doc, dict) else None
    if not isinstance(tr, dict) or not isinstance(tr.get("statuses"), dict):
        return []
    st = tr["statuses"]
    num = lambda k: int(st.get(k) or 0) if str(st.get(k) or 0).isdigit() else 0
    ai = sum(int(v) for k, v in st.items() if str(k).startswith("translated_ai") and str(v).isdigit())
    fallback, failed = num("translated_fallback"), num("translation_failed")
    quota = tr.get("quotaOut") is True
    if not (quota or fallback or failed):
        return []
    # 12-18: 문서상 00:00 UTC(09:00 KST)에 다시 차지만, 12-18엔 09:00 뒤에도 4006이 이어지다 13:25께 풀렸다 — 시각을 단정하지 않는다
    why = ("Workers AI 무료 일일 한도 소진(4006) — 한도가 다시 차면 다음 수집부터 AI 번역으로 돌아감" if quota
           else f"워커 번역 실패({str(tr.get('topReason') or '이유 없음')[:80]})")
    return [{"source": "외신 번역", "file": rel, "status": "quota_out" if quota else "degraded_translation",
             "generatedAt": doc.get("generatedAt"), "ageHours": age_hours(doc.get("generatedAt"), now), "expectedMaxAgeHours": None,
             "problem": bool(quota or failed),
             "note": f"{why} · 외신 {ai + fallback + failed}건 중 AI 번역 {ai} · 보조 번역(MyMemory) {fallback} · 번역 안 됨(영어 원제로 실음) {failed}"
                     " — 번역 품질·요약이 평소보다 낮을 수 있음, 원문 확인"}]


NET_FAIL = re.compile(r"timed out|Timeout|Connection(?:Reset|Error| reset| aborted)|RemoteDisconnected|Max retries exceeded|NameResolution", re.I)


def together_note(names, name):
    """같은 실행에서 접속 오류로만 실패한 직접 원천이 3곳 이상이면 그 원천 줄에 붙이는 말."""
    if not names or len(names) < 3 or name not in names:
        return ""
    return f" · 같은 실행에서 직접 원천 {len(names)}곳이 함께 접속 실패 — 러너 쪽 접속 장애일 수 있음(원천 고장으로 단정 못 함 · 다음 실행에 다시)"


def direct_fail_reason(diag):
    """직접 원천 진단(pre_scoop.json directSourceDiagnostics)의 이번 실행 실패 이유를 한 줄로. 진단이 없으면 빈 문자열."""
    if not isinstance(diag, dict):
        return ""
    errs = [str(e) for e in diag.get("errors") or []]
    pages = f"목록 {diag.get('pagesFetched', 0)}/{diag.get('pagesAttempted', 0)}쪽 읽음" if diag.get("pagesAttempted") else ""
    if not errs:
        return f" · 이번 실행 {pages}" if pages else ""
    timeouts = sum(1 for e in errs if re.search(r"timed out|Timeout", e, re.I))
    resets = sum(1 for e in errs if re.search(r"Connection(?:Reset|Error| reset| aborted)|RemoteDisconnected", e, re.I))
    why = ("응답 시간 초과" if timeouts == len(errs) else "연결 끊김" if resets == len(errs)
           else re.sub(r"\s+", " ", errs[0])[:80])
    return f" · 이번 실행 {pages + ' — ' if pages else ''}오류 {len(errs)}건({why})"


def build_health(root: Path, now: datetime):
    rows = []
    for label, rel, max_age, *flags in HEALTH_FILES:
        data = load(root / rel)
        generated = stamp(data)
        age = age_hours(generated, now)
        off = weekend_hours(generated, now) if {"weekdays", "weekday-slots"} & set(flags) and age is not None else 0.0
        status = str((data or {}).get("status") or ("missing" if data is None else "ok"))
        problem = data is None or age is None or age - off > max_age or status in ("degraded", "source_error", "not_connected")
        row = {"source": label, "file": rel, "status": status, "generatedAt": generated,
               "ageHours": age, "expectedMaxAgeHours": max_age, "problem": bool(problem)}
        if off:
            lead = "평일(월~금)만 갱신" if "weekdays" in flags else "정시 실행은 평일만(주말엔 늦게 오는 GitHub 예약뿐)"
            row["note"] = f"{lead} — 주말 {off}시간 빼면 {round(age - off, 1)}시간"
        rows.append(row)
    rows.extend(publish_size_rows(root))
    for row in rows:
        read_health_status(root, row)
    # 12-19: 나라장터 입찰공고는 평일 09:35에만 돈다(g2b-tender-official). 예전엔 상태 낱말만 봐서 판이 며칠 멈춰도 ⚠가 안 떴다 —
    # 다른 평일 원천처럼 주말 시간을 빼고 30시간이 넘으면 문제로 센다.
    g2b = load(root / "digests/g2b_source_status_latest.json") or {}
    g2b_age = age_hours(g2b.get("generatedAt"), now)
    g2b_off = weekend_hours(g2b.get("generatedAt"), now) if g2b_age is not None else 0.0
    g2b_note = "; ".join(x for x in (g2b.get("note"), f"평일(월~금)만 갱신 — 주말 {g2b_off}시간 빼면 {round(g2b_age - g2b_off, 1)}시간" if g2b_off else None) if x)
    rows.append({"source": "나라장터 입찰공고", "file": "digests/g2b_source_status_latest.json",
                 "status": g2b.get("status", "missing"), "generatedAt": g2b.get("generatedAt"),
                 "ageHours": g2b_age, "expectedMaxAgeHours": 30,
                 "problem": g2b.get("status") != "checked" or g2b_age is None or g2b_age - g2b_off > 30, "note": g2b_note or None})
    # KIPRIS: 11-01부터 특허·상표가 공용 장부(kipris_account_ledger_latest.json)를 쓴다. 예전 예산 파일은 갱신이 멈춰
    # '다음 1회 확인 None'이 떴다(11-02). 장부가 있으면 장부로, 없을 때만 예전 파일로.
    ledger = load(root / "digests/kipris_account_ledger_latest.json") or {}
    kipris = {} if ledger else (load(root / "digests/kipris_source_request_budget_latest.json") or {})
    if ledger:
        last = ledger.get("lastSuccessAt") or {}
        waits = {k: v for k, v in (ledger.get("effectiveNextProbeAt") or {}).items() if v}
        group_ko = {"patent": "특허", "trademark": "상표"}
        wait_txt = ", ".join(f"{group_ko.get(k, k)} {str(v)[:16]}부터" for k, v in sorted(waits.items()))
        # 12-20: 특허 성공 시각도 평일만 갱신된다(특허 파이프라인과 같은 실행) — 주말 시간을 빼고 센다
        p_age = age_hours(last.get("patent"), now)
        p_off = weekend_hours(last.get("patent"), now) if p_age is not None else 0.0
        rows.append({"source": "KIPRIS 특허·상표", "file": "digests/kipris_account_ledger_latest.json",
                     "status": "waiting" if waits else "ok", "generatedAt": last.get("patent"),
                     "ageHours": p_age, "expectedMaxAgeHours": PATENT_MAX_AGE,
                     "problem": not last.get("patent") or (p_age or 0) - p_off > PATENT_MAX_AGE,
                     "note": (f"{'평일(월~금)만 갱신 — 주말 ' + str(p_off) + '시간 빼면 ' + str(round(p_age - p_off, 1)) + '시간 · ' if p_off else ''}"
                              f"이번 달({ledger.get('month')}) 장부 {ledger.get('counted')}/{ledger.get('monthlyLimit')}회(이 저장소가 센 수 — 계정 실제 사용량 아님)"
                              f"{kipris_groups_note(ledger, now)}"
                              f" · 마지막 성공 특허 {str(last.get('patent') or '없음')[:16]} · 상표 {str(last.get('trademark') or '없음')[:16]}"
                              f" · {('제공기관 대기 ' + wait_txt) if waits else '대기 없음'}")})
    if kipris:
        rows.append({"source": "KIPRIS 특허", "file": "digests/kipris_source_request_budget_latest.json",
                     "status": f"provider_code_{kipris.get('lastProviderResultCode')}" if kipris.get("lastProviderResultCode") else "ok",
                     "generatedAt": kipris.get("lastProviderResponseAt"), "ageHours": age_hours(kipris.get("lastProviderResponseAt"), now),
                     "expectedMaxAgeHours": 72, "problem": bool(kipris.get("lastProviderResultCode")),
                     "note": f"다음 1회 확인 {kipris.get('nextProviderProbeAt') or '대기 없음'}. 계정 사용량 미검증"})
    pre = load(root / "pre_scoop.json") or {}
    diags = pre.get("directSourceDiagnostics") or {}
    # 12-23: 12-22 20:27 실행에서 자동차리콜센터·통합환경허가·노동위 판정 요지가 함께 응답 시간 초과로 실패해 '문제 3곳'이 됐다
    # (같은 시각 지자체 고시·공고도 35곳 중 27곳 ConnectTimeout). 한 실행에서 3곳 넘게 접속 오류로만 실패하면 그 줄들에 함께 실패했다고 적는다
    together = {}
    for name, obs in ((pre.get("sourceObservations") or {}).get("sources") or {}).items():
        errs = [str(e) for e in (diags.get(name[7:]) or {}).get("errors") or []] if isinstance(obs, dict) and name.startswith("direct:") else []
        if errs and obs.get("failStreak", 0) and obs.get("lastFail") and all(NET_FAIL.search(e) for e in errs):
            together.setdefault(str(obs["lastFail"]), []).append(name)
    for name, obs in sorted(((pre.get("sourceObservations") or {}).get("sources") or {}).items()):
        if not isinstance(obs, dict) or not name.startswith("direct:"):
            continue
        if obs.get("failStreak", 0) or obs.get("status") not in ("checked_list_not_exhaustive", "index_responded", "ok", "off"):
            # 12-22: 'failed · 2.5시간 전'의 시간은 마지막 정상 수집(lastOk)부터 잰 것인데 실패 시각처럼 읽혔고, 왜 실패했는지가 없었다
            # (대법원 보도자료 15:05 실패 = 목록 두 쪽 모두 응답 시간 초과, 12회 중 3회 · 다음 실행에 회복). 마지막 정상 시각과 이번 실패 이유를 적는다
            last_ok = str(obs.get("lastOk") or "")
            rows.append({"source": f"직접 원천 {name[7:]}", "file": "pre_scoop.json", "status": obs.get("status"),
                         "generatedAt": obs.get("lastOk"), "ageHours": age_hours(obs.get("lastOk"), now),
                         "expectedMaxAgeHours": 12, "problem": True,
                         "note": f"시간은 마지막 정상 수집({last_ok[5:16].replace('T', ' ') or '기록 없음'})부터 · "
                                 f"연속 실패·부분 {obs.get('failStreak')}회, 마지막 실패 {str(obs.get('lastFail') or '')[5:16].replace('T', ' ')}"
                                 f"{direct_fail_reason(diags.get(name[7:]))}"
                                 f"{together_note(together.get(str(obs.get('lastFail') or '')), name)}"})
    rows.extend(publisher_refusal_rows(root, now))
    rows.extend(publisher_robots_rows(root, now))
    rows.extend(translation_rows(root, now))
    return {"schema": SCHEMA, "generatedAt": now.isoformat(timespec="seconds"),
            "rule": "수집 실패·미연결·부분 수집은 0건이 아니다. 이 목록의 문제 원천에서 나온 '없음'은 미확인으로 적는다.",
            "problemCount": sum(1 for r in rows if r["problem"]), "items": rows}


def build_big_picture(clues, stats, dandok, health, now: datetime):
    recent = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    by_team = {}
    for row in clues["items"]:
        if (row["published"] or "") >= recent:
            by_team.setdefault(row["team"], {"count": 0, "lead": 0, "indexZero": 0, "routine": 0})
            entry = by_team[row["team"]]
            entry["count"] += 1
            entry["lead"] += row["tier"] != TIER_PUBLIC
            entry["indexZero"] += row["coverage"]["status"] == "none_in_index"
            entry["routine"] += row["routine"]
    week = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    flow = {}
    for row in dandok["items"]:
        if row["published"] >= week:
            for name in row["companies"] or ["(출입처 외)"]:
                flow[name] = flow.get(name, 0) + 1
    return {
        "schema": SCHEMA, "generatedAt": now.isoformat(timespec="seconds"),
        "cluesLast7DaysByTeam": [{"team": t, **by_team[t]} for t in TEAM_ORDER if t in by_team],
        "topStats": [{k: s[k] for k in ("label", "changePercent", "tags", "period", "caveat", "company")}
                     for s in stats["items"][:8]],
        "dandokLast7DaysByCompany": sorted(({"company": k, "count": v} for k, v in flow.items()),
                                           key=lambda r: r["count"], reverse=True)[:12],
        "latestDandok": dandok["items"][:5],
        "healthProblems": [{k: h.get(k) for k in ("source", "status", "ageHours", "note")}
                           for h in health["items"] if h["problem"]],
        "howToRead": [
            "통계 신호(topStats)는 '정기 통계 한 줄 + 출입처 3~4곳 사례'형 기획의 출발점이다.",
            "단독 흐름은 남이 이미 쓴 걸 새것처럼 내지 않기 위해 본다.",
            "healthProblems의 원천에서 나온 '0건'은 미확인이다.",
        ],
    }


def write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(path)


def build_all(root: Path, out: Path, now=None):
    now = now or now_kst()
    clues = build_clues(root, now, previous=load(out / "clues.json"))
    stats = build_stats(root, now)
    dandok = build_dandok(root, now)
    health = build_health(root, now)
    big = build_big_picture(clues, stats, dandok, health, now)
    for name, data in (("clues", clues), ("stats", stats), ("dandok", dandok), ("health", health), ("big_picture", big)):
        write(out / f"{name}.json", data)
    return {"clues": clues["count"], "stats": stats["count"], "dandok": dandok["count"],
            "healthProblems": health["problemCount"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--out", default=str(ROOT / "tools"))
    args = ap.parse_args()
    summary = build_all(Path(args.root), Path(args.out))
    print("tool views:", json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
