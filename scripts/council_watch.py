"""지방의회 회의록 — 공장 지역 지방의회 본회의·상임위 회의록에 출입처 이름이 나온 대목(기자 전용 저장소 council-minutes).

- 왜: 경쟁지 [단독] 30일 역추적에서 못 잡은 「기아 '신차 2000대' 불법 야적 논란」(10-20, 공장시설로 허가받고 야적장으로)처럼 인허가·민원·
  환경·세금 문제는 시·군·도의회 질의에 먼저 나온다.
- 원천: 국회도서관 지방의정포털(CLIK) 회의록 Open API — `https://clik.nanet.go.kr/openapi/minutes.do`(목록: searchKeyword·sort=MTG_DE/DESC,
  상세: docid → MTR_SJ 안건·MINTS_HTML 본문). 17개 광역·175개 기초의회. 하루 1,000번·한 번 100건 한도. robots.txt `Allow: /`(11-03 탐침 144~145).
- 인증키는 포털 회원 로그인 뒤 발급(clik.nanet.go.kr/potal/guide/openApi.do) — 기자가 발급해 GitHub 비밀값 CLIK_API_KEY로 넣는다.
  키가 없으면 '미설정'(0건 아님)으로 저장한다.
- 실제 응답(11-03 탐침 150, 키 넣은 첫 호출): 맨 바깥이 목록 `[{SERVICE, RESULT_CODE, RESULT_MESSAGE, TOTAL_COUNT, LIST_COUNT, LIST: [{ROW: {…}}]}]`.
  상세도 `[{…, DOCID, MTR_SJ, MINTS_HTML(본문 HTML, 수십만 자), ORGINL_FILE_URL(빈 값일 수 있음), MTGNM}]` — 칸이 맨 바깥 사전에 바로 든다.
  없는 회의록 번호도 RESULT_CODE SUCCESS에 칸만 비어 온다 — 본문이 비면 실패로 세고 다음 실행에 다시(3번까지).
- 출입처 이름으로 최신 회의록 60건씩 찾고(회의일 내림차순), 새 회의록만 상세를 열어 이름 앞뒤 150자를 2곳까지 남긴다(한 실행 60건,
  검색어마다 돌아가며 — 한 검색어가 상한을 다 쓰지 않게). 포털 검색은 낱말을 쪼개 찾는다('대한전선' 3만 건, 따옴표도 같음 — 탐침 152)
  — 그래서 본문에서 회사 이름 정규식으로 다시 확인하고, 연 회의록은 출입처 전부의 이름을 본다(같은 회의록에 다른 출입처도).
- 등급: 회사 이름 앞뒤 60자 안에 인허가·불법·위반·오염·민원·특혜·감면·보조금·증설·공장 이전·폐쇄·매각·사고·사망·야적·체납 낱말이 있으면 A,
  없으면 C(화면에서 접음). 탐침 151: 150자 창에서는 '정부의 이전 동향'(다른 기관 이전)이 한국GM을 A로 올렸다.
- 첫 실행은 기준선. 회의록은 회의 뒤 몇 주 늦게 올라온다 — 회의일과 공개일이 다르다. 의원 질의는 주장이다(집행부 답변·회사 확인).
"""
from __future__ import annotations

import datetime as dt
import html
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "council_minutes/v1"
API = "https://clik.nanet.go.kr/openapi/minutes.do"
# 회의록 화면(11-03 탐침 154: 당진시의회 행정문화위원회 회의록 번호로 열어 의회·회의 이름 확인). API 원본 파일 주소는 빈 값이라 이걸 원문 링크로.
VIEW = "https://clik.nanet.go.kr/potal/search/searchView.do?collection=minutes&DOCID={}"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; local council minutes)"}
PAUSE = 1.0
# 검색어마다 회의일 순 최신 60건(API 한 번 100건 한도). 포털은 등록일 정렬이 없어서 몇 주~몇 달 늦게 공개된 회의는 최신 목록 뒤쪽에 들어온다
# — 30건이면 '현대자동차'(3만8천 건)처럼 많이 걸리는 검색어에서 빠질 수 있었다(11-04 넓힘). 넓힐 때 새로 보이는 뒤쪽은 기준선으로만 기억한다.
LIST_COUNT = 60
DETAIL_BUDGET = 60
NEAR = 60
OLD_DAYS = 120   # 회의일이 이보다 오래면 늦게 공개된 옛 회의 — A 대신 C
KEEP_DAYS = 180
# (검색어, 출입처, 대목에서 그 회사를 가리키는지 볼 정규식)
TERMS = [
    ("현대자동차", "현대차", r"현대자동차|현대차(?!증권)"), ("기아자동차", "기아", r"기아(?:자동차|차|\s?오토랜드|\s?화성|\s?광명|\s?광주)"),
    ("기아 오토랜드", "기아", r"기아\s?오토랜드"), ("현대모비스", "현대모비스", r"현대모비스"), ("현대위아", "현대위아", r"현대위아"),
    ("HL만도", "HL만도", r"(?:HL|에이치엘)\s?만\s?도|(?<![가-힣])만도(?!시|읍|동|리)"), ("한국지엠", "한국GM", r"한국\s?(?:지엠|GM)"), ("KG모빌리티", "KG모빌리티", r"(?:KG|케이지)\s?모빌리티"),
    ("르노코리아", "르노코리아", r"르노코리아"), ("한국타이어", "한국타이어", r"한국타이어"), ("넥센타이어", "넥센타이어", r"넥센타이어"),
    ("금호타이어", "금호타이어", r"금호타이어"), ("포스코", "포스코", r"포스코(?!\s?(?:퓨처엠|인터내셔널|이앤씨|DX|케미칼|리튬솔루션|플로우|엠텍|스틸리온|모빌리티솔루션|와이드|휴먼스|씨앤지|실리콘솔루션|HY클린메탈|필바라|아르헨티나|그룹\s?회장))"), ("현대제철", "현대제철", r"현대제철"),
    ("KG스틸", "KG스틸", r"(?:KG|케이지)\s?스틸"), ("세아제강", "세아제강", r"세아제강"), ("동국제강", "동국제강", r"동국제강"),
    ("동국씨엠", "동국씨엠", r"동국씨엠"), ("고려아연", "고려아연", r"고려아연"), ("석포제련소", "영풍", r"석포제련소|영풍(?!문고|빌딩|제지|정밀|전자|산업|동|리|마을|초)"),
    ("현대일렉트릭", "HD현대일렉트릭", r"현대일렉트릭"), ("LS일렉트릭", "LS일렉트릭", r"(?:LS|엘에스)\s?일렉트릭"), ("대한전선", "대한전선", r"대한전선"),
    ("LS전선", "LS전선", r"(?:LS|엘에스)\s?전선"), ("두산에너빌리티", "두산에너빌리티", r"두산에너빌리티"), ("GS칼텍스", "GS칼텍스", r"(?:GS|지에스)\s?칼텍스"),
    ("한화솔루션", "한화솔루션", r"한화솔루션|한화큐셀"), ("OCI", "OCI", r"(?<![A-Za-z])OCI(?!\s?홀딩스)|오씨아이"), ("태광산업", "태광", r"태광산업"),
    ("LG화학", "LG화학", r"(?:LG|엘지)\s?화학"), ("롯데케미칼", "롯데케미칼", r"롯데케미칼"), ("금호석유화학", "금호석유화학", r"금호석유화학|금호석화"),
    ("에쓰오일", "S-OIL", r"에쓰\s?-?\s?오일|S-?OIL"), ("SK이노베이션", "SK이노베이션", r"(?:SK|에스케이)\s?이노베이션"), ("현대오일뱅크", "HD현대오일뱅크", r"현대오일뱅크"),
]
# 탐침 153: '우수유출 저감 사업'(빗물)과 '무인민원발급기'·'민원지적과'(부서 이름)가 A로 올랐다 — 그 둘은 뺀다.
# 12-06 운영: 울산시의회 문화복지환경위(11-23) '온산매립장 … S-OIL 샤힌프로젝트에 참여하는 현대건설에 자재야적장입니다'(매립장 임대 수입)가
# '야적'으로 A → 레이더 B '불법'으로 떴다. 장소 이름 '야적장'은 빼고 '야적되고·불법 야적·야적 논란'만 본다(불법 야적장은 '불법'으로 잡힌다).
# 11-21 운영: 포항시의회 본회의(10-30) 안건 보고 '한국지방세연구원 출연안 … 경북-포스코 혁신성장 벤처펀드 출연안'이 기관 이름 속 '지방세'로 A — 뺀다.
A_WORDS = re.compile(r"인허가|허가|불법|위반|행정처분|오염|(?<!우수)유출|악취|민원(?!\s?발급|지적|봉사|콜센터|안내|창구|과|센터|실|여권)|특혜|감면|보조금"
                     r"|증설|신설|폐쇄|철수|매각|사고|사망|야적(?!장)|지방세(?!\s?연구원)|체납"
                     r"|(?:공장|본사|사업장|본부|라인|설비|생산)\s?이전|이전\s?(?:계획|추진|검토|부지|협의)|이전하(?:겠|기로|려|는|면)")
PATTERNS = [(term, comp, re.compile(pat)) for term, comp, pat in TERMS]
# 12-12 운영: 울주군의회 행정복지위(11-26) '오늘 아침에 S-OIL 쪽에도 멧돼지가 나타났다는 그런 민원도'(멧돼지 출몰 민원)가
# '민원'으로 A — 회사 일이 아니다. 대목의 사건 낱말이 '민원'뿐이고 야생동물 이야기면 사건으로 보지 않는다(오염·사고 등은 그대로).
WILDLIFE = re.compile(r"멧돼지|고라니|유해\s?야생|야생\s?(?:동물|조수)")


# 12-19 운영: 부산 수영구의회 행정사무감사(11-27) '르노코리아 남부산에 부가세 한 건 1만 2,000원이 남아 있고 … 체납이'(구 세외수입
# 미납 1만2천원)가 '체납'으로 A — 기사가 될 체납이 아니다. 대목의 사건 낱말이 '체납'뿐이고 적힌 금액이 모두 100만원 미만이면 사건으로 보지 않는다.
AMOUNT = re.compile(r"(?:(\d[\d,]*)\s?억\s?)?(?:(\d[\d,]*)\s?만\s?)?(?:(\d[\d,]*)\s?(천)?\s?)?원")
TINY_ARREARS = 1_000_000


def amounts_won(text):
    """'1만 2,000원'·'80만 원'·'315억 원' 같은 금액을 원 단위로 — 숫자가 붙은 것만."""
    out = []
    for m in AMOUNT.finditer(text or ""):
        eok, man, rest, cheon = m.groups()
        if not (eok or man or rest):
            continue
        n = lambda v: int(v.replace(",", "")) if v and v.replace(",", "") else 0
        out.append(n(eok) * 100_000_000 + n(man) * 10_000 + n(rest) * (1000 if cheon else 1))
    return out


def near_event(window):
    found = [m.group() for m in A_WORDS.finditer(window or "")]
    if not found:
        return False
    if all(w == "체납" for w in found):
        won = amounts_won(window)
        if won and max(won) < TINY_ARREARS:
            return False
    return not (WILDLIFE.search(window) and all(w.startswith("민원") for w in found))


def tidy(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))).strip()


# 12-13 운영: 충남도의회 도시안전건설소방위(11-12) '서산 쪽에 현대오일뱅크나 … ○위원장 이철수 알겠습니다'가 위원장 이름 속
# '철수'로 A. 회의록 발언자 표시(○·↘ 뒤 직함 + 이름, '이철수 위원장'·'김철수의원')의 이름은 사건 낱말로 보지 않는다.
SPEAKER = re.compile(r"([○◯↘]\s*[가-힣]*?(?:위원장|위원|의원|의장|국장|과장|본부장|원장|직무대리|군수|구청장|도지사|지사|청장|실장|부장|시장)\s*)([가-힣]{2,4})(?=\s|$)"
                     r"|([가-힣]{2,4})(?=\s?(?:부?위원장|위원|의원|의장)(?!(?!님)[가-힣]))")


def unspeaker(text):
    """발언자 이름을 같은 길이의 □로 가린다(직함은 남긴다 — 자리가 그대로라 찾은 위치를 원문에 그대로 쓸 수 있다)."""
    return SPEAKER.sub(lambda m: (m.group(1) or "") + "□" * len(m.group(2) or m.group(3)), text or "")


class _EventWords:
    """A_WORDS를 쓰는 모든 곳(hits·rejudge)이 발언자 이름을 가린 뒤 찾게 한다."""

    def __init__(self, rx):
        self.rx = rx

    def search(self, text, *a):
        return self.rx.search(unspeaker(text), *a)

    def finditer(self, text, *a):
        return self.rx.finditer(unspeaker(text), *a)

    def findall(self, text, *a):
        return self.rx.findall(unspeaker(text), *a)


A_WORDS = _EventWords(A_WORDS)


# 출입처 공장이 있는 지역 의회만 A(11-04 운영 첫 본문: 밀양시의회 결산 회의에서 의원이 "포스코 같은 경우 대기업에서는 한 곳에
# 안전사고가 나면 전체가 다 스톱됩니다"라고 비유한 대목이 '사고'로 A — 밀양에는 포스코 공장이 없다). 지역은 공장등록 감시(kr-official)가
# 모은 출입처 공장 도로명 주소에서 만든다. 그 회사 공장 주소를 모르면(목록에 없음·조회 실패) 이 규칙을 쓰지 않는다.
def _stem(tok):
    return re.sub(r"(특별자치도|특별자치시|통합특별시|광역시|특별시|도|시|군|구)$", "", tok or "")


# 도로명 주소가 빈 공장 등록(11-22: 포스코 '주식회사 포스코' 고용 6,222명 등 3곳)은 민원 담당 기관('경상북도 포항시' 꼴)으로 지역을 잡는다 —
# 그 꼴이 아니면 쓰지 않는다.
AGENCY = re.compile(r"^\S+(?:도|광역시|특별시|특별자치시|통합특별시)\s+\S+(?:시|군|구)$")
# 경제자유구역청·산단관리공단이 담당 기관인 공장(11-22 show_all: '울산경제자유구역청'·'인천광역시 경제자유구역청'·'서대구산업단지관리공단')은
# 기관 이름 속 광역시 이름으로 잡는다(광주는 전남광주통합특별시로 바뀌어 뺀다). 광양만권 경제자유구역청은 광양.
METRO = re.compile(r"(서울|부산|대구|인천|대전|울산|세종)")


def agency_region(f):
    """도로명 주소가 빈 공장의 담당 기관 이름으로 지역을 잡을 수 있나(건수 세기용)."""
    a = str(f.get("cvplChrgOrgnztNm") or "").strip()
    return bool(AGENCY.match(a) or METRO.search(a) or a.startswith("광양만권"))


def regions_from_factories(factories):
    """{회사: {("p", 시·도), ("c", 시·군)}} — 공장 도로명 주소 앞 두 낱말(주소가 비면 민원 담당 기관 이름)."""
    out = {}
    for f in factories or []:
        road = str(f.get("rnAdres") or "").strip()
        agency = str(f.get("cvplChrgOrgnztNm") or "").strip()
        parts = (road or (agency if AGENCY.match(agency) else "")).split()
        if not parts and agency and f.get("company"):
            m = METRO.search(agency)
            if m:
                out.setdefault(f["company"], set()).update({("p", m.group(1)), ("c", m.group(1))})
            elif agency.startswith("광양만권"):
                out.setdefault(f["company"], set()).add(("c", "광양"))
            continue
        if not parts or not f.get("company"):
            continue
        r = out.setdefault(f["company"], set())
        r.add(("p", _stem(parts[0])))
        if len(parts) > 1 and re.search(r"(시|군)$", parts[1]):
            r.add(("c", _stem(parts[1])))          # 전남광주통합특별시 광양시 → 광양, 울산광역시 울주군 → 울주
        elif re.search(r"(광역시|특별시)$", parts[0]):
            r.add(("c", _stem(parts[0])))          # 울산광역시 북구 → 울산
    return out


def council_region(name):
    """'경상남도 밀양시의회' → ("c", 밀양), '경상북도의회' → ("p", 경상북), '울산광역시 북구의회' → ("c", 울산)."""
    toks = str(name or "").split()
    if not toks:
        return None
    base = re.sub(r"의회$", "", toks[-1])
    if re.search(r"(광역시|특별시|특별자치시|도)$", base):
        return ("p", _stem(base))
    if base.endswith("구") and len(toks) > 1:
        return ("c", _stem(toks[0]))
    if re.search(r"(시|군)$", base):
        return ("c", _stem(base))
    return None


def in_region(regions, company, council):
    """True/False, 또는 모르면 None(규칙 안 씀)."""
    if not regions or company not in regions:
        return None
    reg = council_region(council)
    if not reg:
        return None
    return reg in regions[company]


def unwrap(body):
    """응답 맨 바깥 목록 `[ {SERVICE, RESULT_CODE, …} ]`에서 첫 사전(사전이면 그대로)."""
    if isinstance(body, list):
        body = next((x for x in body if isinstance(x, dict)), {})
    return body if isinstance(body, dict) else {}


def rows_of(body):
    """목록 응답 → [{DOCID, RASMBLY_NM, MTGNM, MTG_DE, …}] (LIST 안 ROW로 감싼 모양과 바로 든 모양 둘 다)."""
    lst = unwrap(body).get("LIST") or []
    if isinstance(lst, dict):
        lst = [lst]
    out = []
    for x in lst:
        r = x.get("ROW") if isinstance(x, dict) and "ROW" in x else x
        if isinstance(r, list):
            out += [y for y in r if isinstance(y, dict)]
        elif isinstance(r, dict):
            out.append(r)
    return out


def hits(text, rx, n=2, width=150):
    """회사 이름 대목(앞뒤 150자) 2곳, 사건 낱말이 이름 앞뒤 60자 안에 있는지. 사건 낱말 있는 대목을 먼저 보여 준다."""
    near_a, plain = [], []
    for k, m in enumerate(rx.finditer(text or "")):
        if k >= 60:
            break
        a, b = max(0, m.start() - width), m.end() + width
        # 12-19 운영: 당진시의회(12-08) 현대제철 대목이 「전반의 경기 악화로 … 비교하겠습니」로 말 중간에서 시작·끝났는데
        # 잘린 표시가 없어 발언 전체처럼 읽혔다 — 원문 중간에서 자른 쪽에 …
        s = ("…" if a > 0 else "") + text[a:b].strip() + ("…" if b < len(text) else "")
        (near_a if near_event(text[max(0, m.start() - NEAR): m.end() + NEAR]) else plain).append(s)
    out = []
    for s in near_a + plain:
        if not any(s[:40] in o for o in out):
            out.append(s)
        if len(out) >= n:
            break
    return out, bool(near_a)


def rejudge(known, events):
    """저장된 A를 지금 사건 낱말 규칙으로 다시 본다 — 저장된 대목(이름 앞뒤 150자) 어디에도 이름 앞뒤 60자 안 사건 낱말이 없으면 C.
    규칙을 고친 뒤에도 예전 규칙으로 저장된 A가 남았다(11-22: 포항시의회 본회의 10-30 '한국지방세연구원 출연안 … 경북-포스코
    혁신성장 벤처펀드 출연안' — #972 뒤에도 A, radar_today 겹친 신호에 B로)."""
    rx = {c: r for _t, c, r in PATTERNS}
    lowered = set()
    for rid, x in list(known.items()):
        if x.get("tier") != "A" or x.get("company") not in rx or not x.get("snippets"):
            continue
        if not any(hits(sn, rx[x["company"]])[1] for sn in x["snippets"]):
            known[rid] = {**x, "tier": "C", "rejudged": True}
            lowered.add(rid)
    for e in events:
        if e.get("id") in lowered and e.get("tier") == "A":
            e["tier"], e["rejudged"] = "C", True
    return lowered


def interleave(fresh):
    """검색어마다 하나씩 돌아가며(한 검색어의 새 회의록이 상한을 다 쓰지 않게)."""
    groups = {}
    for f in fresh:
        groups.setdefault(f[1], []).append(f)
    out, k = [], 0
    while len(out) < len(fresh):
        for g in groups.values():
            if k < len(g):
                out.append(g[k])
        k += 1
    return out


def run(now, previous=None, *, key=None, get=None, sleep=time.sleep, regions=None):
    if get is None:
        import requests
        get = requests.get
    key = key if key is not None else os.environ.get("CLIK_API_KEY", "").strip()
    prev = previous if isinstance(previous, dict) and previous.get("schema") == SCHEMA else {}
    stamp = now.isoformat(timespec="seconds")
    if not key:
        return {**prev, "schema": SCHEMA, "generatedAt": stamp, "status": "not_configured",
                "checks": [{"source": "국회도서관 지방의회 회의록(CLIK)", "status": "unset",
                            "error": "CLIK_API_KEY 미설정 — clik.nanet.go.kr 로그인 뒤 인증키 신청, GitHub 비밀값으로"}],
                "items": prev.get("items") or [], "events": prev.get("events") or []}
    seen = dict(prev.get("seen") or {})
    known = {x["id"]: x for x in prev.get("items") or [] if isinstance(x, dict) and x.get("id")}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict)]
    first = not prev.get("baselineAt")
    tries = {k: v for k, v in (prev.get("tries") or {}).items() if isinstance(v, int)}
    depth = int(prev.get("listCount") or 30) if not first else LIST_COUNT   # 이전 실행이 본 목록 길이(11-04 전은 30)
    errors, fresh, fatal = [], [], False
    list_failed = 0   # 목록(검색어) 조회 실패 수 — 실행 전체 '실패'는 이것으로만 가른다
    listed = 0   # 낱말마다 받은 목록 줄 수 합(이미 본 회의록 포함) — 새 회의록 0건이 '목록은 왔는데 새 것 없음'인지 가른다
    for i, (term, comp, pat) in enumerate(TERMS):
        if i:
            sleep(PAUSE)
        try:
            r = get(API, params={"key": key, "type": "json", "displayType": "list", "startCount": 0, "listCount": LIST_COUNT,
                                 "searchType": "ALL", "searchKeyword": term, "sort": "MTG_DE/DESC"}, headers=UA, timeout=30)
            body = unwrap(r.json())
        except Exception as e:  # noqa: BLE001
            errors.append(f"{term}:{type(e).__name__}")
            list_failed += 1
            continue
        code = str(body.get("RESULT_CODE") or "")
        if code and code != "SUCCESS":
            errors.append(f"{term}:{code} {str(body.get('RESULT_MESSAGE') or '')[:30]}")
            list_failed += 1
            if code in ("ERROR01", "ERROR09", "ERROR10"):   # 키 오류·하루 한도 — 더 묻지 않는다
                fatal = True
                break
            continue
        got = rows_of(body)
        listed += len(got)
        for k, row in enumerate(got):
            did = str(row.get("DOCID") or "")
            if not did or did in seen or any(f[0] == did for f in fresh):
                continue
            if k >= depth:   # 목록을 넓혀 처음 보이는 뒤쪽 — 새로 공개된 것이 아니라 전에 안 보던 범위라 기준선으로만
                seen[did] = str(row.get("MTG_DE") or "")
                continue
            fresh.append((did, term, comp, pat, row))
    if first:   # 기준선: 지금 목록의 회의록 번호만 기억
        for did, _t, _c, _p, row in fresh:
            seen[did] = str(row.get("MTG_DE") or "")
    opened = 0
    pending = 0 if first else max(0, len(fresh) - DETAIL_BUDGET)   # 한 실행 상한을 넘은 것은 다음 실행에(본 것으로 치지 않음)
    for did, term, comp, pat, row in ([] if first else interleave(fresh)[:DETAIL_BUDGET]):
        sleep(PAUSE)
        opened += 1
        try:
            d = unwrap(get(API, params={"key": key, "type": "json", "displayType": "detail", "docid": did}, headers=UA, timeout=40).json())
            rr = rows_of(d)
            det = rr[0] if rr else d
            text = tidy(det.get("MINTS_HTML"))
            if not text:
                raise ValueError(str(d.get("RESULT_CODE") or "본문 없음"))
        except Exception as e:  # noqa: BLE001
            tries[did] = tries.get(did, 0) + 1
            errors.append(f"상세 {did}:{type(e).__name__}{'(3번째, 넘김)' if tries[did] >= 3 else ''}")
            if tries[did] >= 3:   # 같은 회의록이 세 번 비면 넘긴다(본 것으로 기록, 오류 칸에 남김)
                seen[did] = str(row.get("MTG_DE") or "")
                tries.pop(did, None)
            continue   # 다음 실행에 다시
        tries.pop(did, None)
        seen[did] = str(row.get("MTG_DE") or "")
        found = {}
        for _t, c, rx in sorted(PATTERNS, key=lambda x: x[1] != comp):   # 검색한 출입처 먼저, 그다음 같은 회의록의 다른 출입처
            if c not in found:
                sn, near = hits(text, rx)
                if sn:
                    found[c] = (sn, near)
        old = str(row.get("MTG_DE") or "") < (now - dt.timedelta(days=OLD_DAYS)).strftime("%Y%m%d")
        rxs = {c_: r_ for _t, c_, r_ in PATTERNS}
        here = []   # 이 회의록에서 새로 만든 A 사건(같은 대목에 출입처 둘이 나오면 한 줄로 — 12-19)
        for c, (snips, near) in found.items():
            # 같은 회의가 회의록 번호 둘로 올라온 일(탐침 153: 양산시의회 12-08·순천시의회 12-02) — 같은 의회·회의일·회사·대목이면 한 번만
            same = (tidy(row.get("RASMBLY_NM")), str(row.get("MTG_DE") or ""), c, re.sub(r"[\s…]", "", snips[0])[:60])
            if any((x.get("council"), str(x.get("date") or ""), x.get("company"), re.sub(r"[\s…]", "", (x.get("snippets") or [""])[0])[:60]) == same
                   for x in known.values()):
                continue
            local = in_region(regions, c, tidy(row.get("RASMBLY_NM")))
            tier = "A" if near and not old and local is not False else "C"
            rid = f"clik:{did}" if c == comp else f"clik:{did}:{c}"
            rec = {"id": rid, "company": c, "term": term, "council": tidy(row.get("RASMBLY_NM")), "meeting": tidy(row.get("MTGNM")), "date": row.get("MTG_DE"),
                   "session": row.get("RASMBLY_SESN"), "agenda": tidy(det.get("MTR_SJ"))[:200], "snippets": [x if len(x) <= 320 else x[:319] + "…" for x in snips], "tier": tier,
                   "docid": did, "url": tidy(det.get("ORGINL_FILE_URL")) or VIEW.format(did), "firstSeen": stamp, **({"old": True} if old and near else {}),
                   **({"outside": True} if near and local is False else {})}
            known[rid] = rec
            # 12-19 운영: 순천시의회 예결특위(11-26) 한 문장 「세아제강이라든지, 현대IFC, 현대제철 … 전기세 감면」이 현대제철·세아제강
            # B 두 줄로 따로 떴다. 앞서 만든 사건의 대목에 이 출입처 이름이 있고 이 대목에도 앞 출입처 이름이 있으면 같은 대목 — 앞 줄에 붙인다
            twin = next((e for e, sn, lc in here if lc == local and rxs[c].search(sn) and rxs[e["company"]].search(snips[0])), None) if tier == "A" else None
            if twin is not None:
                before = twin.get("also") or []
                twin["also"] = [*before, c]
                marker = f" · 회의록 번호 {did}("
                head, tail = twin["text"].split(marker, 1)
                head = head[: -len(f" · 같은 대목에 {'·'.join(before)}도")] if before else head
                twin["text"] = f"{head} · 같은 대목에 {'·'.join(twin['also'])}도{marker}{tail}"
                known[rid] = {**rec, "sameAs": twin["id"]}
                continue
            if tier == "A":
                events.append({"id": rid, "tier": "A", "kind": "지방의회 회의록", "company": c, "council": rec["council"], "detectedAt": stamp,
                               "url": rec["url"] or None,
                               "text": (f"{rec['council']} {rec['meeting'] or ''}({rec['date']}) 회의록 · {c} 대목 「{snips[0] if len(snips[0]) <= 240 else snips[0][:239] + '…'}」"
                                        + (f" · 안건 {rec['agenda'][:80]}" if rec["agenda"] else "") + f" · 회의록 번호 {did}(국회도서관 지방의정포털)"
                                        + " · 의원 질의는 주장 — 집행부 답변·회사 확인")})
                here.append((events[-1], snips[0], local))
    rejudge(known, events)
    for e in events:
        if e.get("tier") == "A" and in_region(regions, e.get("company"), e.get("council")) is False:
            e["tier"], e["outside"] = "C", True
            if e.get("id") in known:
                known[e["id"]] = {**known[e["id"]], "tier": "C", "outside": True}
    keep = (now - dt.timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    # 12-13: 전에는 상세 실패까지 세어 검색어 수(35) 이상이면 '실패'로 보고 저장하지 않았다 — 한 실행 상세 상한(60)이 더 커서
    # 목록은 모두 왔는데 상세만 35번 넘게 실패하면 실행 전체가 실패가 되고, 세 번 넘김 횟수(tries)도 저장되지 않아 같은 회의록에서 계속 실패했다.
    status = "failed" if fatal or list_failed >= len(TERMS) else "partial" if errors else "complete"
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "baselineAt": prev.get("baselineAt") or stamp, "listCount": LIST_COUNT,
            "checks": [{"source": "국회도서관 지방의회 회의록(CLIK)", "status": "failed" if status == "failed" else "partial" if errors else "ok",
                        "returned": len(fresh), "opened": opened, **({"pending": pending} if pending else {}),
                        **({"error": "; ".join(errors[:4])} if errors else {}),
                        **({"note": "첫 실행 기준선(새 회의록 번호만 기억)"} if first else {}),
                        # 목록은 왔는데 새 회의록 번호가 없으면 0이 정상(주말·회기 없는 주) — 사유를 적어 조용한 0건 '형식 변경 의심'에서 빼게 한다.
                        # 목록 자체가 0줄이면 사유를 안 붙인다(형식 변경일 수 있음)
                        **({"note": f"새 회의록 없음(목록 {listed}줄 모두 앞서 본 번호)"} if not first and not fresh and listed and not errors else {}),
                        "listed": listed}],
            "seen": dict(sorted(seen.items(), key=lambda kv: kv[1], reverse=True)[:3000]),
            **({"tries": tries} if tries else {}),
            "items": sorted((x for x in known.values() if str(x.get("firstSeen")) >= keep), key=lambda x: str(x.get("date")), reverse=True)[:300],
            "events": sorted((e for e in events if str(e.get("detectedAt")) >= keep), key=lambda e: e["detectedAt"], reverse=True)[:200],
            "rules": ["국회도서관 지방의정포털 회의록에서 출입처 이름으로 찾은 새 회의록의 대목(이름 앞뒤 150자). 의원 질의·발언은 주장이다 — 집행부 답변·회사 확인.",
                      "회사 이름 앞뒤 60자 안에 인허가·불법·위반·오염·민원·특혜·감면·보조금·증설·공장 이전·폐쇄·매각·사고·사망·야적·체납 낱말이 있으면 A, 없으면 참고(C).",
                      f"회의일이 {OLD_DAYS}일보다 오래된 회의록(늦게 공개)은 사건 낱말이 있어도 C — 지금 이야기인지 따로 확인.",
                      "그 출입처 공장이 없는 지역 의회(공장등록 주소 기준)의 대목은 사건 낱말이 있어도 C — 비유·일반론일 때가 많다.",
                      "포털 검색은 낱말을 쪼개 찾는다 — 본문의 회사 이름으로 다시 확인. 검색어마다 회의일 순 최신 60건만 봐서, 늦게 공개된 오래 전 회의는 빠질 수 있다(미확인).",
                      "회의록은 회의 뒤 몇 주 늦게 올라온다 — 회의일과 공개일이 다르다. 첫 실행은 기준선, 조회 실패·한도 초과는 미확인."]}


def failure_kinds(error):
    """오류 칸('검색어:예외이름' 또는 '검색어:결과코드 메시지')을 종류별 건수로 — 로그엔 건수만(12-11 15:15 UTC 실행이 '조회 실패'로만 끝나 원인을 알 수 없었다)."""
    kinds = {}
    for part in str(error or "").split("; "):
        k = part.split(":", 1)[1] if ":" in part else part
        k = k.split(" ", 1)[0].split("(", 1)[0].strip() or "알 수 없음"
        kinds[k] = kinds.get(k, 0) + 1
    return ", ".join(f"{k} {n}건" for k, n in sorted(kinds.items(), key=lambda x: -x[1]))


def main():
    import private_store
    now = dt.datetime.now(KST).replace(microsecond=0)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("council-minutes", token)
        except private_store.StoreError as e:
            print(f"::warning title=council-minutes-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
        if private_store.late_scheduled_duplicate(previous, now):
            return
    regions = None
    if token:
        try:   # 출입처 공장 주소(공장등록 감시) — 못 읽으면 지역 규칙 없이(전과 같이) 돈다
            facs = (private_store.get("kr-official", token) or {}).get("factories") or []
            regions = regions_from_factories(facs)
            blank = [f for f in facs if not str(f.get("rnAdres") or "").strip()]
            print(f"::notice title=council-minutes-regions::공장 {len(facs)}곳 · 도로명 주소 빈 공장 {len(blank)}곳 중 담당 기관으로 지역 잡음 "
                  f"{sum(1 for f in blank if agency_region(f))}곳")   # 건수만
        except Exception as e:  # noqa: BLE001
            print(f"::warning title=council-minutes-regions::공장 주소 조회 실패({type(e).__name__}) — 지역 규칙 없이")
    doc = run(now, previous, regions=regions)
    doc["checks"][0]["regions"] = len(regions or {})
    c = doc["checks"][0]
    new = [e for e in doc.get("events") or [] if e["detectedAt"] == doc["generatedAt"]]
    print(f"::notice title=council-minutes::상태 {doc['status']} · 새 회의록 {c.get('returned', 0)} · 상세 {c.get('opened', 0)} · 이번 새 이벤트 {len(new)}"
          + (f" · {c['error'][:80]}" if c.get("error") and doc["status"] == "not_configured" else ""))
    if not token:
        print("::warning title=council-minutes-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        print(f"::warning title=council-minutes-failed::실패 종류(앞 4개 검색어) — {failure_kinds(c.get('error'))}")
        sys.exit("지방의회 회의록 조회 실패 — 이전 결과 유지(0 아님)")
    status = private_store.put("council-minutes", doc, token)
    print(f"::notice title=council-minutes-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
