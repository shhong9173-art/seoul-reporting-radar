"""출입처 공장이 있는 시·군의 고시·공고(새올 전자민원창구) 감시: 제목에 출입처 이름·공장 사업이 나온 새 고시·공고.

- 공장 증설·신설은 회사 발표보다 지자체 고시·공고가 먼저인 경우가 많다: 건설공사 안전점검 수행기관 지정 공고(발주자·공사명),
  환경영향평가 공람, 산업단지 계획 변경, 공유수면 점용·매립, 도시관리계획 결정. 10-30 탐침: 울주군 '건설공사 안전점검 수행기관 지정
  공고[온산 고려아연(주), Ga 2차 …]'(09-14), '[온산 고려아연(주), 정련로 신규 …]'(09-09), 여수시 'GS칼텍스 우순도 공장증설용지 …
  환경영향평가'(2024-11), 당진시 '현대제철㈜ LNG 자가용전기설비 설치사업 환경영향평가(초안)'(2024-11).
- 시·군마다 새올 고시·공고 목록 최신 60건(30건×2쪽)을 받아 처음 보는 관리번호만 본다. 첫 실행은 기준선.
- 등급: 출입처 이름 + 사업 낱말(증설·신설·설치·건설·공장·환경영향평가·매립·산업단지 등) = A, 출입처 이름만 = B,
  출입처 이름 없이 제철소·제련소·산업단지 계획·발전사업 = C. 담배 소매인 지정 같은 생활 공고는 버린다.
  출입처 이름이 없는 소규모 발전사업 양도·양수 인가·공시송달·용역 입찰도 버린다(이름이 있으면 그대로 A·B).
- 고시·공고 제목을 보고, 새 A·B는 상세 페이지와 첨부(hwpx·hwp·pdf) 사업 개요까지 읽는다. 사업 규모·내용은 첨부 원문과 회사 확인.
- 해외 IP에서 응답이 느린 시·군(포항 33초·평택 57초)은 75초까지 기다린다. 그래도 시간 초과면 '실패' — 0건이 아니라 미확인.
- 결과는 기자 전용 저장소(kr-local)로만. 공개 로그는 건수만.
"""
from __future__ import annotations

import datetime as dt
import html as htmllib
import io
import os
import re
import struct
import sys
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "kr_local/v1"
PATH = "/emwp/gov/mogaha/ntis/web/ofr/action/OfrAction.do"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9"}
LIST = {"method": "selectListOfrNotAncmt", "methodnm": "selectListOfrNotAncmtHomepage", "homepage_pbs_yn": "Y", "subCheck": "Y",
        "ofr_pageSize": "30", "not_ancmt_se_code": "01,02,03,04,05", "initValue": "Y", "countYn": "Y", "list_gubun": "A",
        "jndinm": "OfrNotAncmtEJB", "context": "NTIS", "method_type": ""}
PAGES = 2
TIMEOUT = 75  # 10-30 탐침: 포항 33초·평택 57초 걸려 응답(45초에선 시간 초과)
# 12-12: 00:31 UTC 실행에서 40곳 중 27곳이 ConnectTimeout(러너 쪽 장애)이었고, 접속 대기도 75초라 실패만으로 16분 가까이 걸렸다(작업 한도 20분).
# 느린 곳(포항·평택)은 응답이 늦을 뿐 접속은 빠르다 — 접속은 15초까지만 기다리고, 한꺼번에(4분의 1 넘게) 접속 실패하면
# 1분 쉬고 그 시·군만 한 번 더 읽는다(남은 시간이 넉넉할 때만). 주말에는 다음 실행이 월요일이라 한 번의 장애가 사흘 동안 '일부 실패'로 남았다
CONNECT_TIMEOUT = 15
NET_ERRORS = ("ConnectTimeout", "ConnectionError")
MASS_RETRY_PAUSE = 60.0
MASS_RETRY_BUDGET = 8 * 60  # 첫 수집이 이보다 오래 걸렸으면 다시 읽지 않는다
KEEP_DAYS = 120
KEEP_MAX = 500
SEEN_MAX = 400  # management numbers kept per city

# (시·군, 새올 주소, 이 시·군의 출입처 공장) — 10-30 탐침으로 GitHub 러너에서 목록이 열린 곳 + 느린 곳(시간 초과면 미확인)
CITIES = [
    ("당진시", "https://eminwon.dangjin.go.kr", "현대제철·KG스틸·동국제강"),
    ("아산시", "https://eminwon.asan.go.kr", "현대차"),
    ("여수시", "https://eminwon.yeosu.go.kr", "GS칼텍스·DL케미칼·한화솔루션·LG화학·롯데케미칼·금호석유화학"),
    ("울주군", "http://eminwon.ulju.ulsan.kr", "고려아연·LS MnM·현대차·S-OIL(온산)"),
    # 12-19: 태광산업 울산공장·석유화학1~3공장(공장등록 울산 남구 선암동·여천동·부곡동)이 빠져 태광산업 도로점용 공고에 태광이 안 보였다
    ("울산 남구", "https://eminwon.ulsannamgu.go.kr", "현대모비스·고려아연·롯데케미칼(울산)·금호석유화학(LATEX)·태광(태광산업 울산)"),
    ("군산시", "https://eminwon.gunsan.go.kr", "세아베스틸·OCI"),
    ("익산시", "http://eminwon.iksan.go.kr", "OCI·솔루스첨단소재(본점·함열공장)"),
    ("서산시", "https://eminwon.seosan.go.kr", "현대모비스·한화·LG화학·롯데케미칼·HD현대오일뱅크(대산)"),
    ("화성시", "https://eminwon.hscity.go.kr", "기아"),
    ("금산군", "https://eminwon.geumsan.go.kr", "한국타이어"),
    ("대전 대덕구", "https://eminwon.daedeok.go.kr", "한국타이어"),
    ("창녕군", "https://eminwon.cng.go.kr", "넥센타이어"),
    ("곡성군", "http://eminwon.gokseong.go.kr", "금호타이어"),
    ("동해시", "https://eminwon.dh.go.kr", "LS전선"),
    ("진천군", "https://eminwon.jincheon.go.kr", "한화"),
    ("음성군", "https://eminwon.eumseong.go.kr", ""),
    ("영주시", "https://eminwon.yeongju.go.kr", ""),
    ("포항시", "https://eminwon.pohang.go.kr", "포스코·현대제철·동국제강·세아"),
    ("광양시", "https://eminwon.gwangyang.go.kr", "포스코"),
    ("창원시", "https://eminwon.changwon.go.kr", "현대위아·세아창원특수강"),
    ("평택시", "https://eminwon.pyeongtaek.go.kr", "KG모빌리티"),
    ("천안시", "https://eminwon.cheonan.go.kr", "LS일렉트릭"),
    ("양산시", "https://eminwon.yangsan.go.kr", "넥센타이어·태광(태광산업 웅상)"),
    # 10-30 추가(탐침으로 목록 30줄 확인): 출입처 공장이 있는데 빠져 있던 시·군
    ("울산 북구", "https://eminwon.bukgu.ulsan.kr", "현대차·현대모비스"),
    ("울산 동구", "http://eminwon.donggu.ulsan.kr", "HD현대일렉트릭"),
    ("완주군", "https://eminwon.wanju.go.kr", "현대차(전주공장)"),
    ("봉화군", "https://eminwon.bonghwa.go.kr", "영풍(석포제련소)"),
    ("부산 강서구", "https://eminwon.bsgangseo.go.kr", "르노코리아"),
    ("부산 사하구", "https://eminwon.saha.go.kr", "동국씨엠·동성케미컬"),
    ("원주시", "https://eminwon.wonju.go.kr", "HL만도"),
    ("예산군", "https://eminwon.yesan.go.kr", "현대제철"),
    # 10-30 오후 탐침: 광주 광산구는 목록 형식이 달라(제목 링크에 관리번호) 파서를 넓혀 붙인다. 광주 서구(기아 오토랜드 광주)는 목록을
    # <ul><li> 목록 형식이라 따로 읽고(아래), 부평(한국GM)·구미·순천·경주·시흥·양산은 접속 시간 초과, 청주·인천 동구는 SSL 오류 — 빼 둔다.
    ("광주 광산구", "https://eminwon.gwangsan.go.kr", "금호타이어(광주공장)"),
    ("광주 서구", "https://eminwon.seogu.gwangju.kr", "기아(오토랜드 광주)"),  # 목록이 표가 아니라 <ul><li> 형식(10-30)
    ("광명시", "https://eminwon.gm.go.kr", "기아(오토랜드 광명)"),  # 칸 사이 빈 <td> 형식(10-30), 접속이 들쑥날쑥(시간 초과면 미확인)
    # 11-01 석유화학 출입처: 나주시(LG화학 나주공장). 일요일 저녁 탐침 75는 GitHub에서 접속 시간 초과(같은 날 다른 15곳도 시간 초과) —
    # 직접 조회가 안 되면 기자 컴퓨터 브라우저 수집으로 대신한다(BROWSER_BACKUP).
    ("나주시", "https://eminwon.naju.go.kr", "LG화학(나주)"),
]

# 해외 IP(GitHub 러너)에서는 접속 시간 초과지만 국내 컴퓨터에서는 열리는 시·군(10-30 기자 컴퓨터 브라우저로 확인: 부평 목록 30줄 5초,
# 나머지 0.4초 안 접속). 기자 컴퓨터의 브라우저로 읽는 예약 작업이 sdds `local_notice_submit`으로 칸 글자를 올리면(kr-local-browser),
# 이 감시가 같은 규칙으로 읽는다. 브라우저 수집이 30시간 넘게 없으면 미확인(컴퓨터·앱이 꺼졌을 수 있음).
BROWSER_CITIES = [
    ("인천 부평구", "https://eminwon.icbp.go.kr", "한국GM(부평공장)"),
    ("구미시", "https://eminwon.gumi.go.kr", "LS전선(구미)"),
    ("청주시", "https://www.cheongju.go.kr", "LS일렉트릭·LG화학(청주)"),  # 홈페이지 고시공고 게시판(HOMEPAGE_BOARDS)
    ("순천시", "https://eminwon.suncheon.go.kr", "현대제철(순천)"),
    ("함평군", "https://eminwon.hampyeong.go.kr", "금호타이어(함평 이전 공장)"),
]
BROWSER_BACKUP = {"양산시", "광주 광산구", "나주시", "광양시", "천안시", "평택시", "원주시", "진천군"}  # GitHub에서 들쑥날쑥한 곳: 직접 조회가 실패하면 브라우저 수집으로 대신
# 11-07 광양(포스코)·천안(LS일렉트릭) 추가: 11-05~07 kr-local 열 번 가운데 각각 네 번 시간 초과·일부 실패(GitHub 쪽)
# 12-05 진천군(한화) 추가(기자 승인): 12-04 06:05부터 GitHub에서 5회 연속 ConnectTimeout — 직접 조회 이력 'fffffooo…', healthNote 제안
BROWSER_FRESH_HOURS = 30
BROWSER_FRESH_MONDAY = 78  # 예약 작업은 평일 오전뿐: 월요일 오전 실행은 금요일 수집(약 70시간 전)까지 받아 준다


def browser_limit(now):
    # 예약 작업은 평일 오전뿐이라 토·일과 월요일 오전에는 금요일 수집까지 받아 준다(11-01 일요일 병합 실행: 5곳이 '48시간 전' 실패로 뜸)
    return BROWSER_FRESH_MONDAY if now.weekday() >= 5 or (now.weekday() == 0 and now.hour < 12) else BROWSER_FRESH_HOURS


def browser_rows(browser, city, now):
    """브라우저 수집 문서에서 그 시·군 줄(파싱 뒤)과 수집 시각. 없거나 오래됐으면 (None, 이유)."""
    for c in (browser or {}).get("cities") or []:
        if not isinstance(c, dict) or c.get("city") != city:
            continue
        try:
            at = dt.datetime.fromisoformat(str(c.get("fetchedAt")))
            age = (now - at).total_seconds() / 3600
        except (TypeError, ValueError):
            return None, "브라우저 수집 시각 미상"
        if age > browser_limit(now):
            return None, f"브라우저 수집이 {age:.0f}시간 전 — 컴퓨터·앱이 꺼졌을 수 있음"
        if c.get("error"):
            return None, f"브라우저 수집 실패({str(c['error'])[:40]})"
        rows = []
        for x in c.get("rows") or []:
            r = parse_cells(x.get("mgt"), x.get("cells") or []) if isinstance(x, dict) else None
            if not r:
                continue
            d = browser_detail(x.get("detail"))
            if d:
                r["detail"] = d
                atts = browser_attachments((x.get("detail") or {}).get("attachments"))
                if atts is not None:
                    r["attachments"] = atts
            rows.append(r)
        if not rows:  # 빈 목록으로 기준선을 만들면 다음 수집 때 첫 쪽 전체가 '신규'가 된다
            return None, "브라우저 수집 0줄(형식 변경 가능)"
        via = {"aside": " · Aside"}.get(c.get("via") or browser.get("via"), "")
        return rows, at.astimezone(KST).strftime("%Y-%m-%dT%H:%M") + " KST" + via
    return None, "브라우저 수집 없음(예약 작업 전이거나 컴퓨터·앱이 꺼짐)"


def browser_attachments(atts):
    """기자 컴퓨터가 내려받아 푼 첨부 공고문 글자(11-06 Aside: hwpx만, 앞 4000자) → read_attachments와 같은 모양(사업 개요는 여기서 뽑는다).
    목록이 없으면 None(아직 안 읽음), 빈 목록이면 읽을 첨부가 없었음."""
    if not isinstance(atts, list):
        return None
    out = []
    for a in atts[:ATTACH_MAX]:
        if not isinstance(a, dict) or not norm_space(str(a.get("name") or "")):
            continue
        row = {"name": norm_space(str(a["name"]))[:120]}
        text = norm_space(str(a.get("text") or ""))
        if text:
            row["chars"] = len(text)
            if len(text) < 50:
                row["note"] = "글자 없음(스캔 이미지일 수 있음)"
            else:
                facts = attachment_facts(text)
                if facts:
                    row["facts"] = facts
        else:
            row["error"] = norm_space(str(a.get("error") or "못 읽음"))[:40]
        out.append(row)
    return out


def browser_detail(d):
    """기자 컴퓨터가 읽어 올린 상세(11-06 Aside 수집: 목록 제목에 출입처 이름이 든 줄만) — parse_detail과 같은 모양의 글자 세 칸만 받는다."""
    if not isinstance(d, dict) or not norm_space(str(d.get("title") or "")):
        return None
    files = [norm_space(f)[:120] for f in d.get("files") or [] if isinstance(f, str) and norm_space(f)][:6]
    body = body_text([str(d.get("body") or "")])
    return {"title": norm_space(str(d["title"]))[:300], "body": body[:BODY_CHARS + 1], "files": files}


# (출입처, 제목 규칙)
COMPANIES = [
    ("현대차", r"현대자동차|현대차(?!증권)"), ("기아", r"기아(?:\s*\(주\)|㈜|자동차|\s*오토랜드)"), ("현대모비스", r"현대모비스"),
    ("현대위아", r"현대위아"), ("HL만도", r"HL만도|에이치엘만도"), ("한국GM", r"한국지엠|한국GM"), ("KG모빌리티", r"케이지모빌리티|KG모빌리티"),
    ("르노코리아", r"르노코리아"), ("한국타이어", r"한국타이어"), ("넥센타이어", r"넥센타이어"), ("금호타이어", r"금호타이어"),
    ("포스코", r"포스코(?!퓨처엠|인터내셔널|이앤씨|DX|엠텍|스틸리온|모빌리티솔루션)|POSCO"), ("현대제철", r"현대제철"),
    ("KG스틸", r"KG스틸|케이지스틸"), ("세아", r"세아(?:제강|베스틸|창원특수강|홀딩스|씨엠)"), ("동국제강", r"동국제강"),
    ("동국씨엠", r"동국씨엠"), ("고려아연", r"고려아연"), ("영풍", r"영풍\s*(?:석포|\(주\)|㈜)|석포제련소"),
    ("HD현대일렉트릭", r"HD현대일렉트릭|에이치디현대일렉트릭|현대일렉트릭"), ("LS일렉트릭", r"LS일렉트릭|엘에스일렉트릭"),
    ("대한전선", r"대한전선"), ("LS전선", r"LS전선|엘에스전선"), ("LS MnM", r"LS\s*MnM|엘에스엠앤엠|LS엠앤엠"),
    ("두산에너빌리티", r"두산에너빌리티"), ("GS칼텍스", r"GS칼텍스|지에스칼텍스"), ("한화솔루션", r"한화솔루션"),
    ("OCI", r"OCI(?![A-Za-z])|오씨아이"), ("태광", r"태광산업"), ("동성케미칼", r"동성케미[칼컬]"), ("DL케미칼", r"DL케미칼|디엘케미칼"),
    ("효성중공업(관련)", r"효성중공업"),
    # 11-01 기자 명시: 석유화학·정유
    ("LG화학", r"LG화학|엘지화학"), ("롯데케미칼", r"롯데케미칼"), ("금호석유화학", r"금호석유화학|금호석화"),
    ("S-OIL", r"S-OIL|S-Oil|(?<![가-힣])에쓰-?오일"), ("HD현대오일뱅크", r"현대오일뱅크"), ("SK이노베이션", r"SK이노베이션|에스케이이노베이션"),
    ("솔루스첨단소재", r"솔루스첨단소재"),   # 12-20 기자 명시
]
PROJECT = re.compile(r"증설|신설|신규|설치|건설|건립|공장|라인|환경영향평가|매립|산업단지|착공|확장|이전|안전점검|사업")
GENERIC = re.compile(r"제철소|제련소|공장\s*(?:증설|신설|설립)|공장증설|산업단지\s*계획|일반산업단지|국가산업단지|산업단지.{0,12}(?:지정|변경|승인)|발전사업|전기사업|발전소\s*(?:건설|설치)")
NOISE = re.compile(r"담배\s*소매|소매인\s*지정|일자리\s*박람회|채용|봉사자|도로명주소")
# 출입처 이름이 없을 때만 버리는 일상 행정: 소규모 발전사업(3MW 이하는 시·도·시군 허가 — 큰 것은 전기위원회 감시) 양도·양수 인가,
# 전기사업법 위반 처분 공시송달, 산업단지 도로·용수 공사의 용역 입찰. 10-27~10-30 운영: 참고(C) 12건 중 9건이 이것
# (청주 '다다2호 태양광발전소 등 4건 양도·양수 인가', 예산 '예당2일반산업단지 진입도로 건설공사 폐기물처리용역 입찰' 등).
ROUTINE = re.compile(r"양도\s*[·ㆍ・,]?\s*양수|양수\s*인가|전기사업법\s*위반|공시\s*송달|입찰\s*공고|용역\s*입찰|폐기물\s*처리\s*용역")
RULES = [
    "지자체 고시·공고 목록 제목을 본다. 출입처 이름이 든 새 공고(A·B)는 상세 페이지의 전체 제목·본문 앞부분과 첨부(hwpx·hwp·pdf, 공고마다 3개까지)의 "
    "사업 개요(공사기간·위치·발주자/시공자·규모·공사비·착공일 등 '항목: 값')를 읽는다. 자동 추출이라 원문과 다를 수 있다 — 첨부 원문·회사·지자체 확인.",
    "출입처 이름 + 사업 낱말 = A, 출입처 이름만 = B, 출입처 이름 없이 제철소·제련소·산업단지 계획·발전사업 = C"
    "(이름 없는 소규모 발전사업 양도·양수 인가·공시송달·용역 입찰은 버림).",
    "건설공사 안전점검 수행기관 지정 공고는 공사가 정해졌다는 뜻이지 착공·완공이 아니다.",
    "주유소 공사·해체 공고(상세 본문·첨부 사업명 기준)는 출입처 이름이 있어도 B — 공장·설비 변화가 아니다.",
    "첫 실행은 기준선. 시간 초과·실패한 시·군은 0건이 아니라 미확인.",
]


def norm_space(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def cell_text(h):
    return norm_space(htmllib.unescape(re.sub(r"<[^>]+>", " ", h)))


NOTICE_NO = re.compile(r"(?:고시|공고|공시)\s*제?\s*[\d-]+\s*호")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def parse_rows(page):
    """Rows of one 새올 list page. Two layouts (10-30): onclick on each <td> (당진·여수) or an <a onclick> inside each <td>
    (울주·아산). Cells run 번호, 공고번호, 제목, 담당부서, 등록일(, 게재기간, 조회수)."""
    out = []
    blocks = re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", page or "")
    if "dbody" in (page or ""):
        # 광주 서구 형식(10-30): <div class="dbody"><ul><li class="col01">번호</li><li class="col02 blind">공고번호</li>
        # <li class="title">제목</li><li class="col03">부서</li><li class="col04">등록일</li>… — 표 대신 목록, 칸마다 searchDetail('…')
        body = page[page.find("dbody"):]
        blocks += [re.sub(r"<(/?)li\b", r"<\1td", ul) for ul in re.findall(r"<ul[^>]*>([\s\S]*?)</ul>", body)]
    for tr in blocks:
        m = (re.search(r"searchDetail\(\s*['\"]([0-9A-Za-z_-]+)['\"]\s*\)", tr)
             or re.search(r"not_ancmt_mgt_no=([0-9A-Za-z_-]+)", tr))  # 광주 광산구 형식(10-30): 제목 <a href="…not_ancmt_mgt_no=56345…">
        if not m:
            continue
        # 빈 칸은 뺀다: 광명시 형식(10-30)은 칸 사이마다 빈 <td>가 있다(번호 없이 공고번호·제목·부서·등록일·조회수)
        row = parse_cells(m.group(1), [cell_text(c) for c in re.findall(r"<td[^>]*>([\s\S]*?)</td>", tr)])
        if row:
            out.append(row)
    return out


def parse_cells(mgt, cells):
    """한 줄의 칸 글자들 → {관리번호, 공고번호, 제목, 부서, 등록일}. 브라우저 수집(local_notice_submit)도 칸 글자만 보내 같은 규칙으로 읽는다."""
    cells = [re.sub(r"\s+", " ", str(c or "")).strip() for c in cells]
    cells = [c for c in cells if c]
    i = next((k for k, c in enumerate(cells) if NOTICE_NO.search(c)), None)
    if i is not None and i + 1 < len(cells):
        no, t = cells[i], i + 1
    else:
        # 울산 남구 형식(10-30): 번호, 제목, 담당부서, 등록일, 조회수 — 공고번호 칸이 없다
        no = None
        t = next((k for k, c in enumerate(cells) if c and not re.fullmatch(r"[\d,]+", c) and not DATE.fullmatch(c)), None)
        if t is None:
            return None
    title = cells[t]
    if not title or not re.fullmatch(r"[0-9A-Za-z_-]{1,40}", str(mgt or "")):
        return None
    dept = cells[t + 1] if t + 1 < len(cells) and not DATE.fullmatch(cells[t + 1]) and not re.fullmatch(r"[\d,]+", cells[t + 1]) else None
    date = next((c for c in cells[t + 1:] if DATE.fullmatch(c)), None)
    return {"mgt": str(mgt), "no": no, "title": title[:200], "dept": dept, "date": date}


DETAIL_MAX = 8  # 실행당 상세 페이지(새 A·B만)
DETAIL_TIMEOUT = 45
DETAIL_BACKFILL_DAYS = 3
BODY_CHARS = 400
FILE_EXT = re.compile(r"\.(?:pdf|hwpx?|docx?|xlsx?|zip|jpg|png)$", re.I)
BODY_END = re.compile(r"^(?:첨부\s*파일|목록\s*보기|목록|이전\s*글|다음\s*글)\b")
# 12-12 운영: 울산 남구 상세 '본문 앞부분'이 「담당부서 : 건설과 담당자 : (이름) (052-…) 등록일 : 2026-11-23 공고문.xlsx 고시공고구분 : 공고(일반공고)
# 고시공고번호 : …」로 시작했다 — 게시판 칸과 담당 공무원 이름·전화는 단서가 아니고 400자 본문 자리를 먹는다. 그 칸만 뺀다.
# 고시공고번호는 둔다(번호 칸 없는 목록은 본문의 고시공고번호로 번호를 읽는다). 첨부 파일 이름은 files 칸에 따로 있다.
META_FIELDS = re.compile(
    r"(?:담당\s*부서|고시\s*공고\s*구분|등록\s*일|작성\s*일|조회\s*수)\s*:\s*\S+\s*"
    r"|담당\s*자\s*:\s*[가-힣A-Za-z]{1,10}(?:\s*\(\s*[\d\-\s~]+\))?\s*"
    r"|(?:전화\s*번호|전화|연락처)\s*:\s*[\d\-\s()~]{7,}"
    r"|(?<!\S)[^\s:]+\.(?:pdf|hwpx?|docx?|xlsx?|zip|jpg|png)(?!\S)\s*", re.I)


def body_text(parts):
    """상세 본문 글자: 첨부 파일 이름 덩어리와 게시판 칸(담당부서·담당자·등록일·고시공고구분)을 뺀다."""
    text = norm_space(" ".join(t for t in parts if not FILE_EXT.search(norm_space(t))))
    return norm_space(META_FIELDS.sub(" ", text))


def parse_detail(page, title):
    """새올 상세 페이지 → 전체 제목·본문 앞부분·첨부 파일 이름. 목록 제목은 길면 '...'로 잘린다(10-31 탐침: 울주 68156 목록
    「…[온산 고려아연(주), #2ASU O...」 → 상세 「…[온산 고려아연(주), #2ASU O2 COMPRESSOR ROOM 토건공사]」, 본문 '온산읍 원산리
    892번지 일원 상 공장 용도의 건축공사'). 제목을 못 찾으면 None — 형식을 짐작해 채우지 않는다."""
    html = re.sub(r"<(script|style)\b[\s\S]*?</\1>", " ", page or "", flags=re.I)
    nodes = [norm_space(htmllib.unescape(t)) for t in re.findall(r">([^<]+)<", html)]
    nodes = [t for t in nodes if t]
    prefix = re.sub(r"(?:\.{2,}|…)\s*$", "", norm_space(title)).strip()[:30]
    if len(prefix) < 6:
        return None
    i = next((k for k, t in enumerate(nodes) if prefix in t), None)
    if i is None:
        return None
    full = nodes[i][:300]
    body, files = [], []
    for t in nodes[i + 1:]:
        if BODY_END.match(t):
            break
        body.append(t)
    for t in nodes[i + 1:]:  # 첨부 파일은 링크마다 한 덩어리(이름에 띄어쓰기·괄호가 있다)
        if FILE_EXT.search(t) and t not in files:
            files.append(t[:120])
    text = body_text(body)
    # 새올 첨부 링크: javascript:goDownLoad('보이는 이름','저장 이름','경로') → /emwp/jsp/ofr/FileDown.jsp(11-02 탐침 104: 울주 68156 내려받기 확인)
    links = [{"name": htmllib.unescape(a)[:120], "sys": htmllib.unescape(b), "path": htmllib.unescape(c)}
             for a, b, c in re.findall(r"goDownLoad\(\s*'([^']*)'\s*,\s*'([^']*)'\s*,\s*'([^']*)'\s*\)", page or "")][:6]
    return {"title": full, "body": text[:BODY_CHARS] + ("…" if len(text) > BODY_CHARS else ""), "files": files[:6],
            **({"links": links} if links else {})}


# ---------- 첨부 원문(공고문) ----------
# 11-02 탐침 104: 울주 68156 「…[온산 고려아연(주), #2ASU O2 COMPRESSOR ROOM 토건공사]」 공고문.hwpx 본문에
# '공사기간: 2026. 9. ~ 2027. 2. · 위치: 울주군 온산읍 원산리 892번지 일원 · 발주자/시공자: 고려아연(주) / 서동건설산업(주) ·
# 규모: 철근콘크리트구조 지상1층 · 착공일: 2026. 9. 8.'이 있다(상세 페이지 본문에는 없음). 예정공정표.pdf는 스캔 이미지(글자 2자).
ATTACH_MAX = 3            # 공고당
ATTACH_BACKFILL_DAYS = 14  # 이 기능 전에 상세만 읽은 공고도 이 안이면 첨부까지 한 번
ATTACH_BYTES = 6_000_000
ATTACH_TIMEOUT = 45
FILEDOWN = "/emwp/jsp/ofr/FileDown.jsp"
ATTACH_READ = re.compile(r"\.(?:hwpx|hwp|pdf)$", re.I)
ATTACH_FIRST = re.compile(r"공고문|공고|개요|계획서|고시문|열람")
FACT_LABELS = [
    ("사업명", r"공\s*사\s*명|사\s*업\s*명|건\s*명"), ("공사기간", r"공\s*사\s*기\s*간|사\s*업\s*기\s*간"),
    ("위치", r"위\s*치|대\s*상\s*지|사\s*업\s*위\s*치|소\s*재\s*지"),
    ("발주자/시공자", r"발\s*주\s*자\s*/\s*시\s*공\s*자"), ("발주자", r"발\s*주\s*자|발\s*주\s*처|사\s*업\s*시\s*행\s*자|사\s*업\s*자"),
    ("시공자", r"시\s*공\s*자|시\s*공\s*사"), ("설계자", r"설\s*계\s*자"), ("감리자", r"감\s*리\s*자"),
    ("규모", r"규\s*모|연\s*면\s*적|면\s*적"), ("공사비", r"공\s*사\s*비|총\s*사\s*업\s*비|사\s*업\s*비|공\s*사\s*금\s*액"),
    ("착공일", r"착\s*공\s*일|착\s*공\s*예\s*정\s*일|착\s*공"),
]
# 다음 항목 머리. 날짜 속 '2026. 9.'의 ' 9. '는 머리가 아니다(앞 글자가 '숫자.')
FACT_END = re.compile(r"(?<!\d\.)\s(?:[가-하]\.|\d{1,2}\.|[①-⑳]|※|►|\[붙임|□|○|ㅇ)\s")
DATE_ONLY = re.compile(r"[\d.\s~∼\-–년월일()]+")


def hwpx_text(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    secs = sorted(n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n))
    return norm_space(" ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", z.read(n).decode("utf-8", "ignore"))) for n in secs))


def hwp_text(raw):
    """HWP 5.0(OLE): BodyText/Section* 스트림의 문단 글자(HWPTAG_PARA_TEXT=67). olefile이 없으면 None."""
    try:
        import olefile
    except ImportError:
        return None
    ole = olefile.OleFileIO(io.BytesIO(raw))
    compressed = bool(ole.openstream("FileHeader").read()[36] & 1)
    out = []
    for entry in sorted((e for e in ole.listdir() if len(e) == 2 and e[0] == "BodyText"), key=lambda e: int(re.sub(r"\D", "", e[1]) or 0)):
        data = ole.openstream(entry).read()
        out.append(hwp_section_text(zlib.decompress(data, -15) if compressed else data))
    return norm_space(" ".join(out))


def hwp_section_text(data):
    """HWP 본문 레코드(머리 4바이트: 태그 10비트·크기 12비트, 크기 0xFFF면 다음 4바이트)에서 문단 글자(태그 67)만."""
    out, i = [], 0
    while i + 4 <= len(data):
        head = struct.unpack_from("<I", data, i)[0]
        tag, size = head & 0x3FF, (head >> 20) & 0xFFF
        i += 4
        if size == 0xFFF:
            size = struct.unpack_from("<I", data, i)[0]
            i += 4
        if tag == 67:
            out.append(re.sub(r"[\x00-\x1f\ue000-\uf8ff]", " ", data[i:i + size].decode("utf-16le", "ignore")))
        i += size
    return norm_space(" ".join(out))


def pdf_text(raw):
    from pypdf import PdfReader
    return norm_space(" ".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(raw)).pages[:20]))


def attachment_facts(text):
    """공고문 사업 개요의 '항목: 값' — 값은 다음 항목 머리(가. 1. ※ ► 등) 앞까지, 80자 안."""
    facts = {}
    for label, rx in FACT_LABELS:
        if label in facts:
            continue
        m = re.search(r"(?:^|\s)(?:" + rx + r")\s*[:：]\s*(.+?)(?=" + FACT_END.pattern + r"|$)", text)
        if m:
            val = norm_space(m.group(1))[:80].strip(" ,·")
            if label in ("공사기간", "착공일"):  # 날짜 칸은 날짜까지만('2026. 9. 8. 신청자격 및…' → '2026. 9. 8.')
                d = DATE_ONLY.match(val)
                val = d.group(0).strip(" (") if d and re.search(r"\d{4}", d.group(0)) else val
            if val and not (label == "발주자" and "발주자/시공자" in facts):
                facts[label] = val
    return facts


def read_attachments(x, page_url, get, sleep):
    """새 A·B 공고의 첨부(hwpx·hwp·pdf) 글자에서 사업 개요를 뽑는다. 실패는 그 파일에만 적는다(공고는 그대로)."""
    links = (x.get("detail") or {}).get("links") or []
    pick = sorted((l for l in links if ATTACH_READ.search(l["name"])), key=lambda l: not ATTACH_FIRST.search(l["name"]))[:ATTACH_MAX]
    if not pick:
        return None
    from urllib.parse import urlencode, urlsplit
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(page_url))
    out = []
    for l in pick:
        row = {"name": l["name"]}
        try:
            r = get(f"{origin}{FILEDOWN}?" + urlencode({"user_file_nm": l["name"], "sys_file_nm": l["sys"], "file_path": l["path"]}),
                    headers={**UA, "Referer": page_url}, timeout=ATTACH_TIMEOUT)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            raw = r.content
            if len(raw) > ATTACH_BYTES:
                raise RuntimeError("파일이 큼")
            ext = l["name"].rsplit(".", 1)[-1].lower()
            text = (hwpx_text(raw) if raw[:2] == b"PK" else pdf_text(raw) if raw[:4] == b"%PDF"
                    else hwp_text(raw) if raw[:4] == b"\xd0\xcf\x11\xe0" else None)
            if text is None:
                raise RuntimeError(f"{ext} 형식 미상" if raw[:4] != b"\xd0\xcf\x11\xe0" else "hwp 판독 도구 없음")
            row["chars"] = len(text)
            if len(text) < 50:
                row["note"] = "글자 없음(스캔 이미지일 수 있음)"
            else:
                facts = attachment_facts(text)
                if facts:
                    row["facts"] = facts
        except Exception as e:  # noqa: BLE001
            row["error"] = error_kind(e) if not isinstance(e, RuntimeError) else str(e)[:40]
        out.append(row)
        sleep(1.0)
    return out


def classify(title):
    if NOISE.search(title):
        return None, []
    hits = [c for c, rx in COMPANIES if re.search(rx, title)]
    if hits:
        return ("A" if PROJECT.search(title) else "B"), hits
    if GENERIC.search(title) and not ROUTINE.search(title):
        return "C", []
    return None, []


# 새올 목록이 기자 컴퓨터에서도 시간 초과인 곳은 시·군 홈페이지의 고시공고 게시판(같은 새올 관리번호)을 읽는다.
# 10-30 청주: eminwon.cheongju.go.kr 목록 POST·GET 모두 90초·40초 시간 초과, www.cheongju.go.kr/www/selectEminwonNoticeList.do는
# 1초 안 200(robots.txt가 /www/ 허용).
HOMEPAGE_BOARDS = {
    "https://www.cheongju.go.kr": ("/www/selectEminwonNoticeList.do?key=281&pageUnit=60",
                                   "/www/selectEminwonNoticeView.do?key=281&notAncmtMgtNo={mgt}"),
}


def list_url(base):
    return base + (HOMEPAGE_BOARDS[base][0] if base in HOMEPAGE_BOARDS else PATH)


def detail_url(base, mgt):
    if base in HOMEPAGE_BOARDS:
        return base + HOMEPAGE_BOARDS[base][1].format(mgt=mgt)
    return (f"{base}{PATH}?method=selectOfrNotAncmt&methodnm=selectOfrNotAncmtRegst&not_ancmt_mgt_no={mgt}"
            "&homepage_pbs_yn=Y&subCheck=Y&jndinm=OfrNotAncmtEJB&context=NTIS")


def fetch_page(base, page, post, sleep):
    last = None
    for attempt in range(2):  # 10-30: 포항은 같은 날 33초에 응답하다가 75초도 넘기기도 했다 — 한 번 더
        try:
            r = post(base + PATH, data={**LIST, "pageIndex": str(page)}, headers={**UA, "Referer": base + PATH}, timeout=(CONNECT_TIMEOUT, TIMEOUT))
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            return r.text
        except Exception as e:  # noqa: BLE001
            last = e
            sleep(5.0)
    raise last


GAP_PAGES = 6  # 앞 쪽들에 지난 실행 공고가 없으면(주말 사이 공고가 많은 시·군 — 11-02 천안 60건 넘음) 이 쪽까지 더 읽는다


def fetch_city(city, base, post, sleep, known=None):
    """Rows of the first PAGES pages (more, up to GAP_PAGES, until a notice seen last run shows up), and a note when a later
    page failed (the first page's rows are kept)."""
    rows = []
    known = set(known or ())
    last = GAP_PAGES if known else PAGES
    for page in range(1, last + 1):
        if page > PAGES and any(r["mgt"] in known for r in rows):
            break
        try:
            text = fetch_page(base, page, post, sleep)
        except Exception as e:  # noqa: BLE001
            if page == 1:
                raise
            return rows, f"{page}쪽 {error_kind(e)} — 최신 {len(rows)}건만 봄"
        got = parse_rows(text)
        if not got:
            if page == 1:
                raise RuntimeError("목록 형식 미상")
            break
        rows += got
        sleep(0.5)
    return rows, None


SSL_REASONS = (  # 12-22 동해시 SSLError 4회 — 까닭이 보여야 인증서 사슬 보충(kr_official eiass_verify)인지 기다릴지 정할 수 있다
    ("certificate has expired", "인증서 만료"),
    ("unable to get local issuer", "중간 인증서 빠짐"),
    ("self-signed", "자체 서명 인증서"),
    ("hostname mismatch", "주소와 인증서 이름 다름"),
    ("doesn't match", "주소와 인증서 이름 다름"),
    ("wrong_version_number", "TLS 응답 아님"),
    ("unsafe legacy renegotiation", "옛 TLS 재협상"),
    ("dh key too small", "약한 키 교환"),
    ("handshake failure", "TLS 협상 실패"),
    # 12-22 서산시 SSLError 2회는 까닭 없이 'SSLError'로만 남았다 — 위 표에 없는 글이었다. 서버가 협상 중 끊는 EOF와
    # 옛 TLS 판을 더 알아보고, 그래도 모르면 OpenSSL 꼬리표([SSL: …])를 그대로 붙여 다음 판단 근거로 남긴다.
    ("eof occurred in violation of protocol", "서버가 연결을 끊음"),
    ("unexpected eof", "서버가 연결을 끊음"),
    ("unsupported protocol", "옛 TLS 판"),
    ("protocol version", "옛 TLS 판"),
    ("internal error", "서버 TLS 내부 오류"),
)
SSL_TAG = re.compile(r"\[SSL(?::\s*([A-Z0-9_]+))?\]")


def ssl_reason(e):
    text = str(e).lower()
    known = next((why for mark, why in SSL_REASONS if mark in text), None)
    if known:
        return known
    tag = SSL_TAG.search(str(e))
    return tag.group(1) if tag and tag.group(1) else None


def error_kind(e):
    name = type(e).__name__
    if name == "SSLError":
        why = ssl_reason(e)
        return f"SSLError·{why}" if why else name
    return name if name in ("ConnectTimeout", "ReadTimeout", "ConnectionError", "Timeout") else (str(e)[:40] or name)


def retier(x, full_title):
    """상세 페이지 전체 제목으로 다시 매긴다(목록 제목은 잘려 출입처 이름·사업 낱말이 빠질 수 있다). 바뀌면 목록 등급을 listTier로 남긴다."""
    tier, hits = classify(full_title)
    if tier and (tier, hits) != (x["tier"], x["companies"]):
        x.setdefault("listTier", x["tier"])
        x["tier"], x["companies"] = tier, hits or x["companies"]
        x["company"] = x["companies"][0] if x["companies"] else None


# 12-24 운영: 울주군 「건설(해체)공사 안전점검 수행기관 지정 공고[범서 GS칼텍스주식회사]」가 '안전점검' 낱말로 A(단독 후보)에 떴는데
# 상세 본문·첨부 사업명은 「GS칼텍스주식회사 구영주유소 해체공사」(지상 1~2층 300㎡ 안팎)였다 — 정유사 주유소 공사는 공장·설비 변화가 아니다.
RETAIL_SITE = re.compile(r"주유소")


def retail_site(x):
    """제목·상세 본문·첨부 사업명에 주유소가 있으면 True."""
    d = x.get("detail") if isinstance(x.get("detail"), dict) else {}
    names = [str((a.get("facts") or {}).get("사업명") or "") for a in x.get("attachments") or [] if isinstance(a, dict)]
    return bool(RETAIL_SITE.search(" ".join([str(x.get("title") or ""), str(d.get("title") or ""), str(d.get("body") or ""), *names])))


def demote_retail(x):
    """출입처 이름 + 사업 낱말(A)이라도 주유소 공사면 이름만(B)으로 — 목록 등급은 listTier로 남긴다."""
    if x.get("tier") == "A" and retail_site(x):
        x.setdefault("listTier", "A")
        x["tier"], x["retail"] = "B", True


def read_details(items, get, sleep, budget=DETAIL_MAX):
    """새 A·B 공고의 상세 페이지를 읽어 전체 제목으로 다시 매긴다. 실패는 detailError로 남긴다(제목만 확인한 상태 그대로)."""
    read = failed = 0
    for x in items[:budget]:
        try:
            r = get(x["url"], headers={**UA, "Referer": x["url"].split("?")[0]}, timeout=DETAIL_TIMEOUT)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            d = parse_detail(r.text, x["title"])
            if not d:
                raise RuntimeError("상세 형식 미상")
        except Exception as e:  # noqa: BLE001
            x["detailError"] = error_kind(e)
            failed += 1
            continue
        x["detail"] = d
        read += 1
        x["attachments"] = read_attachments(x, x["url"], get, sleep) or []  # 빈 목록 = 읽을 첨부 없음(다시 시도 안 함)
        d.pop("links", None)
        retier(x, d["title"])
        demote_retail(x)
        sleep(1.0)
    return {"read": read, "failed": failed, "skipped": max(0, len(items) - budget)}


# 직접 조회 이력(11-08): 기자 컴퓨터 대신 수집(BROWSER_BACKUP)은 사람이 실패를 보고 넣어 왔다(11-07 광양·천안 — kr-local 열 번 중 네 번).
# 시·군마다 GitHub 직접 조회 결과를 최근 20번까지 이어 쌓고(f 실패·p 일부·o 정상, 최근 것이 앞), 대신 수집에 없는 시·군이
# 3번 넘게 문제면 radar_today 수집 상태에 후보로 적는다(추가는 기자 결정). 러너 쪽 장애로 4분의 1 넘게 한꺼번에 실패한 실행
# (11-04·11-06 아침: 40곳 중 12~14곳 ConnectTimeout)은 사이트 탓이 아니라 세지 않는다.
HISTORY_RUNS = 20
SUGGEST_FAILS = 3
# 12-23: 동해시는 12-22 SSLError 4번 뒤 열 번 넘게 잇달아 정상인데(ooooooffffoooooooooo) 20번 창에서 실패가 빠질 때까지
# 수집 상태 '확인할 곳'에 대신 수집 후보로 남았다 — 최근 RECOVERED_RUNS번이 모두 정상이면 지금은 문제가 아니라 후보에서 뺀다(이력은 그대로).
RECOVERED_RUNS = 10


def direct_history(previous, results):
    hist = {k: str(v)[:HISTORY_RUNS] for k, v in (previous or {}).items() if isinstance(v, str)}
    codes = {city: "f" if rows is None else "p" if err else "o" for (city, _base, _plants), rows, err in results}
    if not codes:
        return hist
    if sum(1 for v in codes.values() if v == "f") > len(codes) / 4:
        return {k: v for k, v in hist.items() if k in codes}
    return {city: (code + hist.get(city, ""))[:HISTORY_RUNS] for city, code in codes.items()}


def history_notice(history):
    # Actions 요약에서 이력이 쌓이는지 본다(비공개 저장소를 열지 않고) — 시·군 수, 가장 긴 이력, 문제 있던 곳
    if not history:
        return ""
    bad = sorted(c for c, h in history.items() if set(h) - {"o"})
    return (f" · 직접 조회 이력 {len(history)}곳·최장 {max(len(h) for h in history.values())}번"
            + (f"(문제 있던 곳 {', '.join(f'{c} {history[c]}' for c in bad[:8])})" if bad else ""))


def backup_suggestion(history):
    bad = sorted(((city, sum(1 for ch in h if ch != "o"), len(h)) for city, h in history.items() if city not in BROWSER_BACKUP),
                 key=lambda x: (-x[1], x[0]))
    bad = [x for x in bad if x[1] >= SUGGEST_FAILS and history[x[0]][:RECOVERED_RUNS] != "o" * RECOVERED_RUNS]
    if not bad:
        return None
    return ("직접 조회 실패·일부 실패가 잦은 시·군: " + ", ".join(f"{c} {n}/{t}번" for c, n, t in bad[:5])
            + " — 기자 컴퓨터 대신 수집 후보(추가는 기자 결정, 실패한 날 그 시·군 0건은 미확인)")


def run(*, now, previous=None, post=None, sleep=time.sleep, cities=CITIES, browser=None, browser_cities=BROWSER_CITIES, get=None, clock=time.monotonic):
    if post is None:
        import requests
        post = requests.post
    stamp = now.isoformat(timespec="seconds")
    prev = previous if isinstance(previous, dict) else {}
    seen = {k: list(v) for k, v in (prev.get("seen") or {}).items()}
    old = {x["id"]: x for x in prev.get("items") or [] if isinstance(x, dict) and x.get("id")}
    out = dict(old)
    checks = []

    def one(c):
        city, base, plants = c
        try:
            rows, note = fetch_city(city, base, post, sleep, known=seen.get(city))
            return c, rows, note
        except Exception as e:  # noqa: BLE001
            return c, None, error_kind(e)

    start = clock()
    with ThreadPoolExecutor(6) as ex:
        results = list(ex.map(one, cities))
    down = [i for i, (_c, rows, err) in enumerate(results) if rows is None and err in NET_ERRORS]
    second = None
    if results and len(down) > len(results) / 4 and clock() - start < MASS_RETRY_BUDGET:
        sleep(MASS_RETRY_PAUSE)
        with ThreadPoolExecutor(6) as ex:
            again = list(ex.map(one, [results[i][0] for i in down]))
        for i, r in zip(down, again):
            results[i] = r
        second = {"down": len(down), "recovered": sum(1 for r in again if r[1] is not None)}
    sources = {}
    history = direct_history(prev.get("directHistory"), results)
    fallback = {}  # 12-24: 광양시 SSLError가 '미확인'으로만 남고 대신 수집을 왜 못 썼는지(없음·오래됨·실패)가 사라졌다
    for i, ((city, base, plants), rows, err) in enumerate(results):
        if rows is None and city in BROWSER_BACKUP:
            brows, note = browser_rows(browser, city, now)
            if brows is not None:
                results[i] = ((city, base, plants), brows, None)
                sources[city] = f"직접 조회 실패({err}) — 기자 컴퓨터 브라우저 수집 {note}"
            else:
                fallback[city] = note
    for c in browser_cities:
        brows, note = browser_rows(browser, c[0], now)
        results.append((c, brows, None if brows is not None else note))
        if brows is not None:
            sources[c[0]] = f"기자 컴퓨터 브라우저 수집 {note}"
    for (city, base, plants), rows, err in results:
        if rows is None:
            # error는 그대로 둔다(network_outage가 연결 오류 이름과 똑같은지로 센다) — 대신 수집 사정은 따로
            checks.append({"source": city, "status": "failed", "error": err,
                           **({"fallback": fallback[city]} if city in fallback else {})})
            continue
        known = set(seen.get(city) or [])
        baseline = city not in seen  # a city read for the first time is its own baseline
        new = 0
        for r in rows:
            iid = f"local:{city}:{r['mgt']}"
            if r["mgt"] in known:
                # 지난 실행에 목록 제목으로만 잡힌 공고에 이번 수집의 상세가 붙어 오면(기자 컴퓨터 수집) 그때 붙이고 다시 매긴다
                x = out.get(iid)
                if r.get("detail") and x is not None and "detail" not in x:
                    x["detail"], x["detailVia"] = r["detail"], "browser"
                    x.pop("detailError", None)
                    retier(x, r["detail"]["title"])
                if r.get("attachments") is not None and x is not None and "attachments" not in x:
                    x["attachments"] = r["attachments"]
                continue
            known.add(r["mgt"])
            tier, hits = classify(r["title"])
            if not tier and r.get("detail"):  # 목록 제목이 잘려 출입처 이름이 빠진 경우 — 전체 제목으로 한 번 더
                tier, hits = classify(r["detail"]["title"])
            if not tier:
                continue
            if iid in out:
                continue
            out[iid] = {"id": iid, "city": city, "plants": plants, "no": r["no"], "title": r["title"], "dept": r["dept"], "date": r["date"],
                        "companies": hits, "company": hits[0] if hits else None, "tier": tier, "url": detail_url(base, r["mgt"]),
                        "listUrl": list_url(base), "firstSeen": stamp, "baseline": baseline, "isNew": not baseline}
            if r.get("detail"):
                out[iid]["detail"], out[iid]["detailVia"] = r["detail"], "browser"
                retier(out[iid], r["detail"]["title"])
            if r.get("attachments") is not None:
                out[iid]["attachments"] = r["attachments"]
            new += 1
        order = [r["mgt"] for r in rows] + [m for m in seen.get(city) or [] if m not in {r["mgt"] for r in rows}]
        seen[city] = order[:SEEN_MAX]
        oldest_seen_reached = any(r["mgt"] in set(prev.get("seen", {}).get(city) or []) for r in rows) or baseline
        # 11-30: 기자 컴퓨터로 읽는 양산·구미·청주·순천이 '최신 30건(청주 60건) 안에 지난 실행 공고가 없음'으로 함께 '일부'였다 — 공고가
        # 정말 많아서인지(이번 줄이 모두 오늘 게시) 지난 실행 기억과 번호가 안 맞아서인지(이번 줄이 며칠에 걸침) 가릴 수 있게 게시일 범위·기억 수를 남긴다
        gap = None
        if not oldest_seen_reached:
            ds = sorted(str(r.get("date") or "")[:10] for r in rows if re.match(r"\d{4}-\d\d-\d\d", str(r.get("date") or "")))
            gap = {"rows": len(rows), "known": len(prev.get("seen", {}).get(city) or []), **({"from": ds[0], "to": ds[-1]} if ds else {})}
        span = f"(게시 {gap['from'][5:]}~{gap['to'][5:]})" if gap and gap.get("from") else ""
        notes = [n for n in (err, None if oldest_seen_reached else f"최신 {len(rows)}건{span} 안에 지난 실행 공고가 없음 — 그 사이 공고 일부 미확인") if n]
        checks.append({"source": city, "status": "partial" if notes else "ok", "returned": len(rows), "matched": new, **({"gap": gap} if gap else {}),
                       **({"via": sources[city]} if city in sources else {}), **({"error": "; ".join(notes)} if notes else {})})
    # 12-20 화면: 12-19에 울산 남구 공장 목록에 태광을 넣었는데 11-23 태광산업 도로점용 공고 줄은 옛 목록(태광 없음) 그대로였다 —
    # 저장된 줄의 '이 시·군의 출입처 공장'도 지금 표로 다시 붙인다
    plants_now = {c[0]: c[2] for c in [*CITIES, *BROWSER_CITIES, *cities, *browser_cities]}
    for iid, x in out.items():
        if x.get("city") in plants_now:
            x["plants"] = plants_now[x["city"]]
        # 12-22 화면: 12-12에 게시판 칸(담당부서·담당자 이름·전화·등록일)을 본문에서 빼게 했는데 11-23 태광산업 도로점용 공고의
        # 저장된 '본문 앞부분'은 「담당부서 : 건설과 담당자 : (이름) (052-…) …」 그대로였다 — 저장된 본문도 지금 규칙으로 다시 다듬는다
        det = x.get("detail")
        if isinstance(det, dict) and isinstance(det.get("body"), str) and det["body"]:
            cut = det["body"].endswith("…")
            det["body"] = body_text([det["body"][:-1] if cut else det["body"]]) + ("…" if cut else "")
        demote_retail(x)  # 저장된 A·기자 컴퓨터가 상세까지 읽어 온 A도 지금 규칙으로(12-24 울주 GS칼텍스 구영주유소 해체)
        if iid in old and x is old[iid]:
            x["isNew"] = False
            # 저장된 참고(C) 중 지금 규칙으로 버릴 일상 행정은 지우지 않고 표시만(화면에서 뺌)
            if not x.get("company") and classify(x.get("title") or "")[0] is None:
                x["routine"] = True
    # 새 A·B 공고는 상세 페이지까지(기자 컴퓨터 브라우저로 읽은 시·군과 홈페이지 게시판은 GitHub에서 상세가 안 열려 뺀다)
    via_browser = {c[0] for c in browser_cities} | set(sources)
    # 이번에 새로 잡힌 것 + 최근 3일 안에 잡혔는데 아직 상세를 안 읽은 것(이 기능 전 저장분, 한 번만 — 실패도 기록돼 다시 안 읽음)
    since = (now - dt.timedelta(days=DETAIL_BACKFILL_DAYS)).isoformat()
    att_since = (now - dt.timedelta(days=ATTACH_BACKFILL_DAYS)).isoformat()
    fresh = [x for x in out.values() if x["tier"] in ("A", "B") and not x.get("baseline") and x["city"] not in via_browser
             and (x.get("isNew") or (str(x.get("firstSeen")) >= since and "detail" not in x and "detailError" not in x)
                  # 첨부 읽기 전에 상세만 읽은 최근 공고(11-02 이전 저장분)는 한 번 더 열어 첨부까지
                  or (str(x.get("firstSeen")) >= att_since and "detail" in x and "attachments" not in x))
             and not any(x["url"].startswith(b) for b in HOMEPAGE_BOARDS)]
    fresh.sort(key=lambda x: (not x.get("isNew"), x["tier"]))
    details = read_details(fresh, get, sleep) if get and fresh else None
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).isoformat()
    items = sorted((x for x in out.values() if str(x.get("firstSeen")) >= keep_from),
                   key=lambda x: (str(x.get("date") or ""), x["id"]), reverse=True)[:KEEP_MAX]
    failed = [c for c in checks if c["status"] == "failed"]
    status = "failed" if len(failed) == len(checks) else "partial" if any(c["status"] != "ok" for c in checks) else "complete"
    note = backup_suggestion(history)
    outage = network_outage(checks, len(cities))
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": checks, "items": items, "seen": seen,
            "rules": RULES, "cities": len(cities) + len(browser_cities), "directHistory": history,
            **({"healthNote": note} if note else {}), **({"details": details} if details else {}), **({"secondPass": second} if second else {}),
            **({"networkOutage": outage} if outage else {})}


def network_outage(checks, direct):
    """러너 쪽 접속 장애: 직접 읽는 시·군의 4분의 1 넘게 1분 뒤 다시 읽어도 연결 오류로 남았으면 {'down','of'}.
    12-18 06:30 실행: 40곳 중 27곳 ConnectTimeout(1분 뒤 다시도 0곳) — 다음 칸은 16:20이라 열 시간 가까이 '일부 실패'였다.
    저장본에 이 표시가 있으면 Cloudflare가 20분~3시간 뒤 한 번 다시 요청한다(cloudflare/gh_runs.mjs RERUN_ON_OUTAGE)."""
    down = sum(1 for c in checks if c.get("status") == "failed" and c.get("error") in NET_ERRORS)
    return {"down": down, "of": direct} if direct and down * 4 > direct else None


def main():
    import private_store
    now = dt.datetime.now(KST)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("kr-local", token)
        except private_store.StoreError as e:
            print(f"::warning title=kr-local-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    browser = None
    if token:
        try:
            browser = private_store.get("kr-local-browser", token)
        except private_store.StoreError as e:
            print(f"::warning title=kr-local-browser::브라우저 수집 문서 조회 실패({e}) — 그 시·군은 미확인")
    import requests
    doc = run(now=now, previous=previous, browser=browser, get=requests.get)
    new = [x for x in doc["items"] if x.get("isNew")]
    tiers = {t: sum(1 for x in new if x["tier"] == t) for t in "ABC"}
    ok = [c["source"] for c in doc["checks"] if c["status"] == "ok"]
    def why(c):
        if c["status"] == "failed":
            return c.get("error") + (f" — {c['fallback']}" if c.get("fallback") else "")
        g = c.get("gap")  # 건수·게시일·기억 수만(공고 제목은 찍지 않음)
        return (f"일부 — 최신 {g['rows']}건{' ' + g['from'][5:] + '~' + g['to'][5:] if g.get('from') else ''}·지난 기억 {g['known']}건에 겹침 없음"
                if g else "일부")
    bad = [f"{c['source']}({why(c)})" for c in doc["checks"] if c["status"] != "ok"]
    det = doc.get("details") or {}
    print(f"::notice title=kr-local::상태 {doc['status']} · 시·군 {len(ok)}/{len(doc['checks'])} 정상 · 새 고시·공고 {tiers} · 보관 {len(doc['items'])}"
          + (f" · 상세 읽음 {det.get('read', 0)}·실패 {det.get('failed', 0)}" if det else "")
          + (f" · 한꺼번에 접속 실패 {doc['secondPass']['down']}곳 1분 뒤 다시 → {doc['secondPass']['recovered']}곳 정상" if doc.get("secondPass") else "")
          + (f" · 미확인 {', '.join(bad)}" if bad else "")
          + history_notice(doc.get("directHistory")))
    if doc.get("healthNote"):
        print(f"::notice title=kr-local-backup::{doc['healthNote']}")
    if doc.get("networkOutage"):
        o = doc["networkOutage"]
        print(f"::warning title=kr-local-outage::러너 쪽 접속 장애로 보임(직접 읽는 {o['of']}곳 중 {o['down']}곳 연결 오류) — Cloudflare가 20분 뒤 한 번 다시 요청")
    if not token:
        print("::warning title=kr-local-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        sys.exit("지자체 고시·공고 전체 조회 실패 — 이전 결과 유지(0건 아님)")
    status = private_store.put("kr-local", doc, token)
    print(f"::notice title=kr-local-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
