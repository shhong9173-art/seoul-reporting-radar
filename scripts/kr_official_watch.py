"""국내 공식 원천 감시: 공장등록(한국산업단지공단 팩토리온)과 관보 입법예고(행정안전부).

- 공장등록(15087611, getFctryPrdctnService_v2): 출입처 회사명으로 등록 공장 목록을 받아, 이름 규칙(data/factory_watch.json)에 맞는
  공장만 남긴다(계열사 제외). 직전 확인 대비 새 공장·고용인원 변화·주생산품·업종·주소 변화와, 등록일이 최근 120일인 공장을 표시.
- 관보 입법예고(15109162, getApiPblancLgsltList): 최근 발행분에서 출입처 업종 낱말이 제목(또는 소관 부처 + 개정이유)에 있는 것만.
- 법제처 행정규칙·법령·해석례(공공데이터 15000115, scripts/law_rules_watch.py): 입법예고가 아니라 확정 발령 — 출입 업종 고시·훈령·예규,
  법령 공포, 법제처 법령해석례의 새 일련번호.
- 환경영향평가(EIASS 평가정보조회): 출입처 이름이 사업명에 든 환경영향평가·소규모환경영향평가 사업의 새 단계(초안·본안·변경협의 등).
  공장 신·증설은 보도자료보다 평가서 접수가 먼저인 경우가 많다. EIASS는 중간 인증서를 보내지 않아 Sectigo 중간 인증서를 받아 붙인다.
- 결과는 기자 전용 저장소(kr-official)로만. 공개 로그는 건수만. 조회 실패는 0건이 아니다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "kr_official/v1"
CONFIG = ROOT / "data" / "factory_watch.json"
FACTORY_API = "https://apis.data.go.kr/B550624/fctryRegistInfo/getFctryPrdctnService_v2"
GAZETTE_API = "https://apis.data.go.kr/1741000/ApiPblancLgsltService/getApiPblancLgsltList"
GAZETTE_SITE = "https://gwanbo.go.kr"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
ROWS = 100
MAX_PAGES = 5
RECENT_DAYS = 120
GAZETTE_DAYS = 7
GAZETTE_KEEP = 60
FACTORY_FIELDS = ("fctryManageNo", "cmpnyNm", "rnAdres", "rprsntvNm", "cvplChrgOrgnztNm", "allEmplyCo", "frstFctryRegistDe",
                  "indutyNm", "mainProductCn", "rprsntvIndutyCode", "irsttNm")
EIASS = "https://www.eiass.go.kr/searchApi/search.do"
EIA_PAUSE = 1.0   # 질의 사이(초) — 0.4초로 연달아 물으면 목록 끝에서 연결 시간 초과(11-03)
EIASS_PAGE = "https://www.eiass.go.kr/biz/base/info/searchListNew.do?menu=biz&biz_gubn="
EIASS_CA = "http://crt.sectigo.com/SectigoRSADomainValidationSecureServerCA.crt"
EIA_KINDS = [  # (분류, urlString, viewName) — 누리집 검색 화면이 보내는 값 그대로(10-29 열람)
    ("환경영향평가", "&alias=1&businessExquery=%3CCHOAN%3Acontains%3AY%3E%20%7C%20(%3CBONAN%3Acontains%3AY%3E%20%3CBIZ_TYPE_CD%3Acontains%3AA%7CB%7CC%3E)"
     "%20%7C%20%3CBYUN%3Acontains%3AY%3E&orgnCd=", "/eiass/user/biz/base/info/searchListEia_searchApi"),
    ("소규모환경영향평가", "&alias=2&perssGubn=M&completeFl=&businessExquery=%3CCHOAN%3Acontains%3AY%3E%20%7C%20(%3CBONAN%3Acontains%3AY%3E%20"
     "%3CBIZ_TYPE_CD%3Acontains%3A0%7CA%7CB%3E)&orgnCd=", "/eiass/user/biz/base/info/searchListPer_searchApi"),
]
# 평일 08:10 실행이 10-28·10-29 연속 워크플로 20분 제한에 걸려 취소됐다(결과 저장 전). 같은 날 새벽 push 실행은 4분.
# 아침에 공장등록 API가 느린 것으로 본다(가설). 시간 상한을 넘으면 남은 회사는 건너뛰고(이전 기록 유지) 저장한다.
# 12-07 운영: 아침 실행이 날마다 시간 상한에 걸렸다(12-07 08:10 실행 1169초 — 공장등록 53개 중 8개, 환경영향평가 뒤쪽이 '실행 시간 상한'으로
# 13:10 재시도에 넘어가 오늘의 레이더 맨 위에 매일 '일부 실패'). 작업 상한을 25→36분으로 늘리고 몫을 넓힌다(호출 수는 같다 — 못 읽은 질의를 낮에 읽던 것을 아침에)
FACTORY_BUDGET = 16 * 60
FACTORY_RETRY_WAIT = 30.0   # 12-17: 일시 오류로 실패한 회사는 끝에 이만큼 쉬고 한 번 더(시간 상한 안)
FACTORY_TRANSIENT = re.compile(r"ConnectionError|ConnectTimeout|ReadTimeout|SSLError|ChunkedEncodingError|RemoteDisconnected|HTTP 5\d\d")
FACTORY_DOWN_AFTER = 3   # 연달아 하나도 안 읽힌 회사가 이만큼이면 나머지 공장등록 질의는 다음 실행으로
EIA_BUDGET = 24 * 60
LAW_BUDGET = 30 * 60  # 법제처 질의는 EIASS 뒤에, 시작부터 30분까지만(작업 시간 상한 36분)
EIA_DAYS = 400       # 접수일이 이보다 오래된 행은 새 단계로 세지 않는다
EIA_KEEP = 180
# 계열사·동명 회사는 출입처가 아니다(AGENTS: 포스코퓨처엠·포스코인터내셔널은 포스코가 아니다).
EIA_REJECT = re.compile(r"포스코(?:퓨처엠|인터내셔널|이앤씨|E&C|DX|플로우|엠텍|스틸리온|모빌리티솔루션|와이드|청암재단)|영풍문고|현대자동차(?:써비스|정비|판매)")
LEGAL = re.compile(r"\(주\)|㈜|주식회사|\(유\)|유한회사|\(합\)|\s+")

# 관보 입법예고: 팀별 낱말. 제목에 있으면 남기고, 개정이유에만 있으면 소관 부처가 출입처 관련일 때만 남긴다.
TEAMS = {
    "자동차": r"자동차|타이어|자율주행|운전자|도로교통|배출가스|연비|리콜|모빌리티|전기차|수소차",
    "철강·비철": r"철강|비철|금속|제련|아연|광업|광물|희토류|고철|탄소국경|배출권",
    "전력·에너지": r"전기사업|전력|송전|변전|전력망|에너지|신재생|재생에너지|원자력|원전|수소|석유|가스|해상풍력|태양광|전기공사|ESS",
    "화학": r"화학물질|화학제품|석유화학|플라스틱|화평법|화관법|폐기물|순환경제",
    "공통": r"통상협정|통상조약|통상교섭|무역|관세|공급망|산업안전|중대재해|하도급|외국인투자|조세특례|산업집적|산업단지|공장|첨단전략산업|소재·부품|소재부품",
}
BEAT_MINISTRIES = re.compile(r"산업통상|기후에너지환경부|환경부|국토교통부|고용노동부|기획재정부|재정경제부|관세청|공정거래위원회|"
                             r"원자력안전위원회|중소벤처기업부|산업부")


def call(url, params, *, get=None, sleep=time.sleep, timeout=40):
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(url, params=params, headers=UA, timeout=timeout)
    except Exception as e:
        sleep(0.4)
        # 12-23 운영: 협력사 회생·파산의 공장등록 업종 조회가 '4건 실패(대상레미콘: ConnectionError · 성우건설: SSLError …)' — 공공데이터포털
        # 관문의 TLS 끊김(SSLError)도 연결 끊김과 같은 일시 장애라 한 번 더 천천히 묻는다
        if timeout < 60 and type(e).__name__ in ("ReadTimeout", "ConnectTimeout", "ConnectionError", "SSLError"):
            sleep(5.0)
            return call(url, params, get=get, sleep=sleep, timeout=60)  # one slower retry
        return None, type(e).__name__
    sleep(0.4)
    if r.status_code != 200:
        return None, f"HTTP {r.status_code}"
    return r.text, None


# ---------- 공장등록 ----------

def parse_factories(text):
    """getFctryPrdctnService_v2 answers XML even with type=json; both are handled."""
    text = text.strip()
    if text.startswith("{"):
        body = json.loads(text)
        resp = body.get("response", body) if isinstance(body, dict) else {}
        header, b = resp.get("header") or {}, resp.get("body") or {}
        items = (b.get("items") or {}).get("item") or [] if isinstance(b, dict) else []
        items = items if isinstance(items, list) else [items]
        # 12-01 아침 28개 질의가 '결과코드 None' — JSON인데 response.header가 없었다. 최상위 resultCode·resultMsg(게이트웨이 오류 형식)를 읽고,
        # 그것도 없으면 응답 모양(최상위 키 이름만)을 적는다 — 값·주소는 적지 않는다
        code = header.get("resultCode") or resp.get("resultCode") or (body.get("resultCode") if isinstance(body, dict) else None)
        if code is None:
            keys = ",".join(sorted(str(k) for k in (body.keys() if isinstance(body, dict) else []))[:4]) or "없음"
            return f"형식 미상(JSON 최상위 키 {keys})", 0, []
        return str(code), int(b.get("totalCount") or 0) if isinstance(b, dict) else 0, [{k: str(x.get(k) or "").strip() for k in FACTORY_FIELDS} for x in items]
    root = ET.fromstring(text)
    code = (root.findtext(".//resultCode") or root.findtext(".//returnReasonCode") or "").strip()
    total = int((root.findtext(".//totalCount") or "0").strip() or 0)
    items = [{k: (it.findtext(k) or "").strip() for k in FACTORY_FIELDS} for it in root.iter("item")]
    return code, total, items


def norm(name):
    return LEGAL.sub("", name or "")


def ymd(s):
    d = re.sub(r"\D", "", s or "")
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) >= 8 else None


def emp(s):
    try:
        return int(re.sub(r"[^\d]", "", s or "") or 0) if re.search(r"\d", s or "") else None
    except ValueError:
        return None


# 등록 내용 변경을 같은 기준으로 비교한다(운영 10-29: LS일렉트릭 청주1공장 주생산품이 순서만 바뀐 것
# '전기부품, 고압접촉기, …, Ev-Relay'→'Ev-Relay, 전력량계, …'이 A로 떴다).
LIST_SPLIT = re.compile(r"\s*[,，、·/]\s*")
MORE_KINDS = re.compile(r"\s*외\s*(\d+)\s*종\s*$")


def list_parts(s):
    """주생산품·업종 글자 → [(원래 글자, 비교 키)] (끝의 '외 N 종'·항목 끝 '등'·띄어쓰기는 비교에서 뺀다)."""
    out = []
    for part in LIST_SPLIT.split(MORE_KINDS.sub("", s or "")):
        part = part.strip()
        key = re.sub(r"\s+", "", re.sub(r"\s*등$", "", part)).lower()
        if key and key != "-":
            out.append((part, key))
    return out


def plain_key(k):
    """비교 키에서 괄호 설명((석유함량 70%미만) 등)을 뺀 품목 이름."""
    return re.sub(r"[(（][^)）]*[)）]", "", k)


def more_kinds(s):
    m = MORE_KINDS.search(s or "")
    return int(m.group(1)) if m else 0


def addr_key(s):
    """뒤의 참고 항목(괄호: 동·건물명, '(주)'가 든 건물명 포함)과 띄어쓰기를 뺀 도로명 주소."""
    return re.sub(r"\s+", "", (s or "").split("(", 1)[0])


def field_change(label, old, new):
    """(문장, 등급) 또는 None. A: 주생산품에 새 품목. B: 품목 빠짐·업종·주소 변화. None: 순서·표기만 다름."""
    if label == "주소":
        if addr_key(old) == addr_key(new):
            return None
        return f"주소 '{old or '-'}'→'{new or '-'}'", "B"
    op, np_ = list_parts(old), list_parts(new)
    o, n = {k for _, k in op}, {k for _, k in np_}
    if o == n:
        if more_kinds(old) == more_kinds(new):
            return None  # 순서·띄어쓰기·'등'만 다름
        # 업종 '외 13 종'→'외 14 종': 적힌 업종은 같고 개수만 바뀜
        return (f"{label} 수 {more_kinds(old) + len(o)}→{more_kinds(new) + len(n)}종"
                "(앞에 적힌 업종은 같음, 늘거나 준 업종 이름은 원문 확인)"), "B"
    # 괄호 설명만 붙거나 바뀐 품목은 새 품목이 아니다(12-12 운영: LG화학 당진 '방향족 탄화수소 석유화학 중간제품'→
    # '… 중간제품(석유함량 70%미만)'이 주생산품 '새 품목'으로 A가 됐다) — 괄호를 뺀 이름이 같으면 따로 적고 B
    ob, nb = {plain_key(k) for k in o}, {plain_key(k) for k in n}
    requal = [p for p, k in np_ if k not in o and plain_key(k) in ob]
    added = [p for p, k in np_ if k not in o and plain_key(k) not in ob]
    removed = [p for p, k in op if k not in n and plain_key(k) not in nb]
    detail = " · ".join(x for x in (f"추가 {', '.join(added)}" if added else "", f"빠짐 {', '.join(removed)}" if removed else "",
                                    f"괄호 설명만 바뀜 {', '.join(requal)}" if requal else "") if x)
    tier = "A" if label == "주생산품" and added else "B"
    return f"{label} '{old or '-'}'→'{new or '-'}'" + (f" ({detail})" if detail else ""), tier


def lower(tier):
    return {"A": "B", "B": "C"}.get(tier, tier)


OLD_REG_NOTE = " — 오래전 등록된 공장이 이번에 처음 잡힘(이름 변경·조회 범위 변화 가능)"


def dedupe_list(s):
    """'액슬 등 구동부품, 액슬 등 구동부품, …, 화포 및 함포' → 같은 항목은 한 번만(원래 순서·글자 유지)."""
    seen, out = set(), []
    for part, key in list_parts(s):
        if key not in seen:
            seen.add(key)
            out.append(part)
    return ", ".join(out) if out else (s or "")


def settle_reappearances(events):
    """'목록에서 빠짐' 뒤에 같은 공장이 다시 잡히면 둘 다 C: 조회 목록에서 잠깐 빠졌던 것(운영 10-28 빠짐 → 10-30
    '새 공장': 현대위아 창원2공장, 등록 1993-08-18). 다시 판정한 것은 표시를 남겨 두 번 고치지 않는다."""
    gone = {}
    for e in sorted(events, key=lambda e: e.get("detectedAt") or ""):
        fid = e.get("factoryId")
        if e.get("kind") == "목록에서 빠짐":
            gone[fid] = e
        elif e.get("kind") in ("새 공장", "목록에 다시 나옴") and fid in gone:
            g = gone.pop(fid)
            if not g.get("settled"):
                g.update(tier="C", settled=True, text=str(g.get("text") or "") + f" — {str(e.get('detectedAt'))[:10]} 다시 나옴(조회 목록에서 잠깐 빠진 것으로 보임)")
            if e.get("kind") == "새 공장" or not e.get("settled"):
                e.update(kind="목록에 다시 나옴", tier="C", settled=True)
    for e in events:  # 다시 나온 공장 문장: '처음 잡힘' 설명은 맞지 않고, 주생산품 반복은 한 번만(여러 번 돌아도 같은 결과)
        if e.get("kind") == "목록에 다시 나옴":
            text = str(e.get("text") or "").replace(OLD_REG_NOTE, "")
            text = re.sub(r"주생산품 (.*?) · 등록", lambda m: f"주생산품 {dedupe_list(m.group(1))} · 등록", text, count=1)
            # 12-12: 주소 칸이 빈 공장은 ' ·  · '로 저장됐다(HMG Energy Park Anseong 11-24 '현대자동차(주) ·  · 주생산품')
            e["text"] = re.sub(r" · \s* · 주생산품", " · 주소 미기재 · 주생산품", text, count=1)
    return events


SEGMENT = re.compile(r"(주생산품|업종|주소) '(.*?)'→'(.*?)'(?= · |$)")


def retier(e):
    """등급 없이 저장된 예전 '등록 내용 변경'·'새 공장'(10-30 이전)을 같은 기준으로 다시 판정한다."""
    if e.get("tier") or e.get("kind") not in ("등록 내용 변경", "새 공장"):
        return e
    text = str(e.get("text") or "")
    if e.get("kind") == "새 공장":
        m = re.search(r"등록 (\d{4}-\d{2}-\d{2})", text)
        try:
            cut = (dt.datetime.fromisoformat(str(e.get("detectedAt"))).date() - dt.timedelta(days=RECENT_DAYS)).isoformat()
        except ValueError:
            return e
        tier = "B" if m and m.group(1) < cut else "A"
        return dict(e, tier=lower(tier) if str(e.get("company") or "").endswith("(관련)") else tier,
                    text=text + (OLD_REG_NOTE if tier == "B" else ""))
    tiers = ["A"] if re.search(r"(^|· )고용 [\d,]+→[\d,]+명", text) else []
    for label, old, new in SEGMENT.findall(text):
        ch = field_change(label, old, new)
        if ch:
            tiers.append(ch[1])
    if not tiers:
        return dict(e, tier="C", text=text + " — 순서·표기만 바뀜(같은 항목, 10-30 다시 판정)")
    tier = "A" if "A" in tiers else "B"
    return dict(e, tier=lower(tier) if str(e.get("company") or "").endswith("(관련)") else tier)


# 12-12 운영: LG화학 당진 '등록 내용 변경'이 공공데이터포털 주생산품 칸의 같은 품목 세 번 반복을 그대로 옮겨
# "주생산품 '합성수지, 무기화학물질, 합성섬유, 합성수지, 무기화학물질, 합성섬유, 합성수지, …'→'…'"로 길게 적혔다.
# 바뀐 사실(추가·빠짐)은 그대로 두고, 앞뒤 목록에서 같은 항목만 한 번씩으로 줄인다(예전 사건도 매번 같은 결과).
CHANGE_LIST = re.compile(r"(주생산품|업종) '([^']*)'→'([^']*)'")


def dedupe_keep_more(s):
    """반복 항목이 있을 때만 한 번씩으로 줄이고 끝의 '외 N 종'은 남긴다. 반복이 없으면 원래 글자 그대로."""
    keys = [k for _, k in list_parts(s)]
    if len(keys) == len(set(keys)):
        return s
    n = more_kinds(s)
    return dedupe_list(s) + (f" 외 {n} 종" if n else "")


def dedupe_change_lists(events):
    for e in events:
        if e.get("kind") == "등록 내용 변경" and isinstance(e.get("text"), str):
            e["text"] = CHANGE_LIST.sub(lambda m: f"{m.group(1)} '{dedupe_keep_more(m.group(2))}'→'{dedupe_keep_more(m.group(3))}'", e["text"])
    return events


# 12-19 운영: 위 괄호 설명 규칙(12-12)이 생기기 전 12-09에 저장된 LG화학 당진 '등록 내용 변경'이 여전히
# "(추가 … 중간제품(석유함량 70%미만) · 빠짐 … 중간제품)" A로 kr_official 맨 위에 남았다. 저장된 A 사건의 주생산품 문장을
# 지금 기준(field_change)으로 다시 적고, 새 품목도 고용 변화도 없으면 B로 내린다(여러 번 돌아도 같은 결과).
PRODUCT_SEG = re.compile(r"주생산품 '([^']*)'→'([^']*)'")
STAFF_A = re.compile(r"(?:^|· )고용 [\d,]+→[\d,]+명(?!\(직전)")


def _seg_end(text, i):
    """주생산품 문장 끝 위치: 뒤에 ' (추가 …)' 설명이 붙어 있으면 짝이 맞는 닫는 괄호까지."""
    if not text.startswith(" (", i):
        return i
    depth = 0
    for j in range(i + 1, len(text)):
        if text[j] in "(（":
            depth += 1
        elif text[j] in ")）":
            depth -= 1
            if depth == 0:
                return j + 1
    return i


def requalify_products(events):
    for e in events:
        if e.get("kind") != "등록 내용 변경" or e.get("tier") != "A" or not isinstance(e.get("text"), str):
            continue
        text = e["text"]
        m = PRODUCT_SEG.search(text)
        if not m:
            continue
        ch = field_change("주생산품", m.group(1), m.group(2))
        if not ch:
            continue
        text = text[:m.start()] + ch[0] + text[_seg_end(text, m.end()):]
        e["text"] = text
        if ch[1] != "A" and not STAFF_A.search(text):
            e["tier"] = "B"
    return events


def rule_sig(c):
    return "|".join([",".join(c["queries"]), c["accept"], c.get("industryAccept") or ""])


def factories(cfg, key, now, previous, *, get=None, sleep=time.sleep, deadline=None):
    prev = {x["id"]: x for x in (previous or {}).get("factories", []) if isinstance(x, dict) and x.get("id")}
    # 앞 값을 저장하기 전(10-31 이전)에 생긴 고용 변경은 저장된 사건 글에서 앞 값을 읽는다('고용 856→690명')
    for e in sorted((previous or {}).get("events") or [], key=lambda e: str(e.get("detectedAt") or "") if isinstance(e, dict) else ""):
        m = re.search(r"(?:^|· )고용 ([\d,]+)→([\d,]+)명", str(e.get("text") or "")) if isinstance(e, dict) else None
        old_f = prev.get(e.get("factoryId")) if m else None
        if old_f is not None and old_f.get("employeesBefore") is None and old_f.get("employees") == int(m.group(2).replace(",", "")):
            prev[e["factoryId"]] = dict(old_f, employeesBefore=int(m.group(1).replace(",", "")), employeesChangedOn=str(e.get("detectedAt") or "")[:10] or None)
    # A company is compared with the previous run only when its name rules are unchanged; otherwise this run is its new baseline.
    sigs = {c["company"]: rule_sig(c) for c in cfg["companies"]}
    prev_sigs = (previous or {}).get("ruleSigs") or {}
    comparable = {co for co, sig in sigs.items() if prev and prev_sigs.get(co) == sig}
    out, checks, events = {}, [], []
    stamp = now.isoformat(timespec="seconds")
    recent_from = (now.date() - dt.timedelta(days=RECENT_DAYS)).isoformat()
    complete_companies = set()
    rule_counts = {}
    companies = list(cfg["companies"])
    if deadline is not None and companies:  # 시간 상한에 걸려도 매일 같은 회사가 빠지지 않게 시작점을 돌린다
        # 11-30: 날짜로만 돌리면 하루 1칸씩 밀려 뒤쪽 절반이 며칠씩 이어서 빠졌다(08:10·13:10 두 실행도 같은 시작점) —
        # 지난 실행이 시간 상한으로 멈춘 회사(factoryResume)부터 시작한다. 없으면 날짜로.
        names = [c["company"] for c in companies]
        resume = (previous or {}).get("factoryResume") or resume_from((previous or {}).get("checks") or [])   # 커서 저장 전 결과는 점검 줄로
        k = names.index(resume) if resume in names else now.toordinal() % len(companies)
        companies = companies[k:] + companies[:k]
    def scan_company(c):
        """한 회사의 질의를 모두 묻는다 → (점검 줄, 공장, 남김, 거름, 모두 정상?). 12-17: 늦게 다시 묻기에도 쓴다."""
        mine, facs_out = [], {}
        accept = re.compile(c["accept"])
        # common names (e.g. 태광산업) are shared by unrelated small firms: an industry rule narrows them
        industry = re.compile(c["industryAccept"]) if c.get("industryAccept") else None
        kept = dropped = 0
        ok = True
        for q in c["queries"]:
            page, total, got = 1, None, 0
            while page <= MAX_PAGES:
                text, err = call(FACTORY_API, {"serviceKey": key, "pageNo": page, "numOfRows": ROWS, "type": "json", "cmpnyNm": q},
                                 get=get, sleep=sleep)
                if err:
                    mine.append({"source": f"공장등록 {q}", "company": c["company"], "status": "failed", "error": err})
                    ok = False
                    break
                try:
                    code, total, items = parse_factories(text)
                except (ET.ParseError, ValueError) as e:
                    mine.append({"source": f"공장등록 {q}", "company": c["company"], "status": "failed", "error": f"형식 오류 {type(e).__name__}"})
                    ok = False
                    break
                if code not in ("00", "0", "NORMAL_SERVICE"):
                    msg = re.search(r"<(?:resultMsg|returnAuthMsg)>([^<]+)|\"resultMsg\"\s*:\s*\"([^\"]{1,60})", text)
                    mine.append({"source": f"공장등록 {q}", "company": c["company"], "status": "failed",
                                   "error": f"결과코드 {code or '?'} {(msg.group(1) or msg.group(2)) if msg else ''}".strip()})
                    ok = False
                    break
                for it in items:
                    got += 1
                    if not it["fctryManageNo"] or not accept.search(norm(it["cmpnyNm"])) or (
                            industry and not industry.search(f"{it['indutyNm']} {it['mainProductCn']}")):
                        dropped += 1
                        continue
                    kept += 1
                    fid = f"fac:{it['fctryManageNo']}"
                    facs_out[fid] = {"id": fid, "company": c["company"], **it, **({"nameCheck": c["nameCheck"]} if c.get("nameCheck") else {}), "registeredOn": ymd(it["frstFctryRegistDe"]),
                                "employees": emp(it["allEmplyCo"]), "firstSeen": prev.get(fid, {}).get("firstSeen") or stamp}
                if got >= total or not items:
                    break
                page += 1
            else:
                mine.append({"source": f"공장등록 {q}", "company": c["company"], "status": "partial", "error": f"{MAX_PAGES}쪽 초과({total}건)"})
                ok = False
            if ok:
                mine.append({"source": f"공장등록 {q}", "company": c["company"], "status": "ok", "returned": got})
        return mine, facs_out, kept, dropped, ok

    down = 0   # 질의가 하나도 안 읽힌 회사가 연달아 몇 곳인지(제공기관 응답 이상)
    for c in companies:
        if deadline is not None and time.monotonic() > deadline:
            for q in c["queries"]:
                checks.append({"source": f"공장등록 {q}", "company": c["company"], "status": "partial", "error": "실행 시간 상한 — 다음 실행에서 조회"})
            rule_counts[c["company"]] = {"kept": 0, "dropped": 0}
            continue
        # 12-01 08:10: 팩토리온이 응답을 못 하는 동안(결과코드 None 28·ReadTimeout) 53개 질의를 차례로 기다리다 공장등록 몫 12분을 다 썼다 —
        # 앞 FACTORY_DOWN_AFTER곳이 연달아 하나도 안 읽히면 나머지는 묻지 않고 다음 실행(낮 재시도)에 넘긴다(환경영향평가·법제처 몫 시간을 지킨다)
        if down >= FACTORY_DOWN_AFTER:
            for q in c["queries"]:
                checks.append({"source": f"공장등록 {q}", "company": c["company"], "status": "partial",
                               "error": f"제공기관 응답 이상(앞 {FACTORY_DOWN_AFTER}곳 연속 실패) — 다음 실행에서 조회"})
            rule_counts[c["company"]] = {"kept": 0, "dropped": 0}
            continue
        mine, got, kept, dropped, ok = scan_company(c)
        checks += mine
        out.update(got)
        if ok:
            complete_companies.add(c["company"])
        down = down + 1 if mine and not any(x["status"] == "ok" for x in mine) and any(x["status"] == "failed" for x in mine) else 0
        rule_counts[c["company"]] = {"kept": kept, "dropped": dropped}
    # 12-17: 일시 오류(연결 끊김·시간 초과·5xx)로 실패한 회사는 다른 회사를 다 물은 뒤 FACTORY_RETRY_WAIT초 쉬고 한 번 더(시간 상한 안).
    # 12-17 낮 재시도 실행이 질의 39/55 — 실패 16개 가운데 연결 끊김(ConnectionError·SSLError)은 곧바로 끝나 시간을 거의 안 쓴다
    again = [c for c in companies if c["company"] not in complete_companies
             and any(x.get("company") == c["company"] and x["status"] == "failed" and FACTORY_TRANSIENT.search(str(x.get("error") or ""))
                     for x in checks)]
    # 제공기관 응답 이상으로 뒤 회사를 건너뛴 실행(FACTORY_DOWN_AFTER)은 다시 묻지 않는다 — 낮 재시도 칸에 맡긴다(12-01 설계)
    if again and down < FACTORY_DOWN_AFTER and (deadline is None or time.monotonic() + FACTORY_RETRY_WAIT < deadline):
        sleep(FACTORY_RETRY_WAIT)
        for c in again:
            if deadline is not None and time.monotonic() > deadline:
                break
            mine, got, kept, dropped, ok = scan_company(c)
            out.update(got)
            checks = [x for x in checks if x.get("company") != c["company"]] + [
                dict(x, retried=True, **({} if x["status"] == "ok" else {"error": f"{x.get('error')}(끝에 {FACTORY_RETRY_WAIT:.0f}초 뒤 다시 물어도 실패)"}))
                for x in mine]
            if ok:
                complete_companies.add(c["company"])
                rule_counts[c["company"]] = {"kept": kept, "dropped": dropped}
    # changes against the previous private state
    for fid, f in out.items():
        old = prev.get(fid)
        tags = []
        if f.get("registeredOn") and f["registeredOn"] >= recent_from:
            tags.append(f"[최근 등록 {f['registeredOn']}]")
        if old is None:
            if f["company"] in comparable:
                tags.append("[새로 잡힌 공장]")
                # 등록일이 최근 120일보다 오래된 공장은 새 공장이 아니라 '처음 잡힌 기존 공장'(이름 변경·조회 범위 변화일 수 있음): B
                fresh_reg = bool(f.get("registeredOn")) and f["registeredOn"] >= recent_from
                tier = "A" if fresh_reg or not f.get("registeredOn") else "B"
                events.append({"id": f"{fid}:new", "kind": "새 공장", "company": f["company"], "factoryId": fid, "name": f["cmpnyNm"],
                               "text": f"{f['cmpnyNm']} · {(f.get('rnAdres') or '').strip() or '주소 미기재'} · 주생산품 {dedupe_list(f['mainProductCn']) or '미기재'} · 등록 {f.get('registeredOn') or '미기재'}"
                                       + ("" if tier == "A" else OLD_REG_NOTE),
                               "registeredOn": f.get("registeredOn"), "tier": lower(tier) if f["company"].endswith("(관련)") else tier,
                               "detectedAt": stamp})
        elif f["company"] in comparable:
            changes = []
            oe, ne = old.get("employees"), f.get("employees")
            # 직전 고용 변경 앞의 값을 들고 다닌다 — 값이 그 앞 값으로 돌아가면 '되돌림'(정정)이다
            # (10-29 기자 판정 킬: KG스틸 당진 고용 856→690명은 정식 변경등록이 아니라 전화 문의 구두 답변이 반영된 값, 정정 요청 예정)
            if old.get("employeesBefore") is not None:
                f["employeesBefore"], f["employeesChangedOn"] = old["employeesBefore"], old.get("employeesChangedOn")
            if oe is not None and ne is not None and oe != ne and abs(ne - oe) >= max(20, round(oe * 0.1)):
                if old.get("employeesBefore") == ne:
                    changes.append((f"고용 {oe:,}→{ne:,}명(직전 변경 {old.get('employeesChangedOn') or '?'} {ne:,}→{oe:,}명을 되돌림 — "
                                    f"지난 값이 정정된 것일 수 있음)", "B"))
                else:
                    changes.append((f"고용 {oe:,}→{ne:,}명", "A"))
                f["employeesBefore"], f["employeesChangedOn"] = oe, stamp[:10]
            for k, label in (("mainProductCn", "주생산품"), ("indutyNm", "업종"), ("rnAdres", "주소")):
                if (old.get(k) or "") != (f.get(k) or "") and old.get(k) is not None:
                    ch = field_change(label, old.get(k), f.get(k))
                    if ch:
                        changes.append(ch)
            if changes:
                tier = "A" if any(t == "A" for _, t in changes) else "B"
                if f["company"].endswith("(관련)"):  # 직접 출입처가 아닌 관련 기업은 한 단계 낮춘다
                    tier = lower(tier)
                text = " · ".join(c for c, _ in changes)
                tags.append("[변경] " + text)
                events.append({"id": f"{fid}:{stamp[:10]}", "kind": "등록 내용 변경", "company": f["company"], "factoryId": fid,
                               "name": f["cmpnyNm"], "text": text, "tier": tier, "detectedAt": stamp})
        f["tags"] = tags
    # factories that disappeared from a company whose queries all completed
    # 회사 전체 공장 수 변화를 함께 적는다 — 11-03 대한전선: 당진 공장 3곳이 한꺼번에 빠지고 남은 등록은 '대한전선(주)' 송악읍 1곳
    # (같은 날 탐침에서 '대한전선' 조회 총 1건 확인). 여러 곳이 한꺼번에 빠지면 통합 등록·정정일 수도 있다.
    # 한 번 빠진 공장은 바로 알리지 않는다 — 다음 날 실행에서도 없을 때만 '목록에서 빠짐'. 11-22 운영 기준선 뒤 빠짐 8건 중 6건이
    # 1~2일 뒤 다시 나왔다(현대위아 창원2 10-28→10-30, 대한전선 당진 3곳 11-03→11-04, 포스코 11-04→11-05, LS전선 인동 11-19→11-20).
    # 처음 빠진 실행은 기록에 빠진 때(missingSince)만 적어 남겨 두고, 같은 날 다시 돈 실행(낮 재시도·배포)도 첫 누락으로 본다.
    before_n = {co: sum(1 for o in prev.values() if o.get("company") == co) for co in complete_companies}
    after_n = {co: sum(1 for f in out.values() if f.get("company") == co) for co in complete_companies}
    confirmed = []
    for fid, old in prev.items():
        if fid not in out and old.get("company") in complete_companies and old.get("company") in comparable:
            first = str(old.get("missingSince") or "")
            if not first or first[:10] >= stamp[:10]:
                out[fid] = dict(old, missingSince=first or stamp)
            else:
                confirmed.append((fid, old))
    gone_n = {}
    for fid, old in confirmed:
        gone_n[old.get("company")] = gone_n.get(old.get("company"), 0) + 1
    confirmed = {fid for fid, _ in confirmed}
    for fid, old in prev.items():
        if fid in confirmed:
            co = old.get("company")
            many = f" · 이 회사 조회 공장 {before_n[co]}→{after_n[co]}곳({gone_n[co]}곳 한꺼번에 빠짐 — 통합 등록·정정일 수도 있음)" if gone_n[co] >= 2 else \
                f" · 이 회사 조회 공장 {before_n[co]}→{after_n[co]}곳"
            # 회사 공장이 하나도 안 잡힌 '정상' 응답은 조회 쪽 이상일 가능성이 크다 — C로 남기고 다음 실행에서 다시 본다
            empty = after_n[co] == 0
            events.append({"id": f"{fid}:gone:{stamp[:10]}", "kind": "목록에서 빠짐", "company": co, "factoryId": fid,
                           "name": old.get("cmpnyNm"), "text": f"{old.get('cmpnyNm')} · {old.get('rnAdres')} — {str(old['missingSince'])[5:10]}부터 두 번 연속 조회 목록에 없음(폐업·이전·이름 변경 가능, 확인 필요)" + many
                           + (" — 이 회사 공장이 하나도 안 잡혀 조회 이상일 수 있음(C, 다음 실행에서 다시 나오는지 확인)" if empty else ""),
                           **({"tier": "C"} if empty else {}), "detectedAt": stamp})
        elif fid not in out and old.get("company") not in complete_companies:
            out[fid] = dict(old, stale=True)  # query failed: keep the last record
    return sorted(out.values(), key=lambda x: (x["company"], x.get("cmpnyNm") or "")), checks, events, sigs, rule_counts


# ---------- 관보 입법예고 ----------

ORG_PREFIX = re.compile(r"^[^()（]*?공고\s*제\s*\d{4}\s*-\s*\d+\s*호\s*[(（]")


def subject_of(title):
    """'산업통상부공고제2026-656호(「…」 입법예고)' → the part in brackets, so the issuing body's own name
    (산업통상부, 원자력안전위원회) does not match beat words like 통상·원자력."""
    t = ORG_PREFIX.sub("", title or "", count=1)
    return t[:-1] if t != title and t.endswith((")", "）")) else t


def teams_of(text):
    return [t for t, rx in TEAMS.items() if re.search(rx, text or "")]


# 12-12: 기관 직제(조직·정원) 규정은 기관 이름 속 낱말로 걸렸다 — 「관세청과 그 소속기관 직제 시행규칙」(관세 → 공통),
# 「기후에너지환경부와 그 소속기관 직제 시행규칙」(에너지 → 전력·에너지). 출입 업종 규칙이 아니라 정부 조직 개편이라 뺀다(제목·개정이유 모두)
ORG_CHART = re.compile(r"직제")


def gazette_teams(title, reason, org):
    subject = subject_of(title)
    if ORG_CHART.search(subject):
        return [], []
    return teams_of(subject), (teams_of(reason) if BEAT_MINISTRIES.search(org or "") else [])


def gazette(key, now, previous, *, get=None, sleep=time.sleep):
    prev = {x["id"]: x for x in (previous or {}).get("gazette", []) if isinstance(x, dict) and x.get("id")}
    had_state = bool(prev) or bool(previous)
    to = now.date()
    fr = to - dt.timedelta(days=GAZETTE_DAYS)
    rows, page, total, err = [], 1, None, None
    while page <= MAX_PAGES:
        text, err = call(GAZETTE_API, {"serviceKey": key, "pageNo": page, "pageSize": ROWS, "type": 1,
                                       "reqFrom": fr.strftime("%Y%m%d"), "reqTo": to.strftime("%Y%m%d")}, get=get, sleep=sleep)
        if err:
            break
        try:
            resp = json.loads(text).get("response", {})
        except ValueError:
            err = "JSON 아님"
            break
        if str(resp.get("resultCode")) not in ("0", "00"):
            err = f"결과코드 {resp.get('resultCode')} {resp.get('resultMsg') or ''}".strip()
            break
        items = (resp.get("items") or {}).get("item") or []
        items = items if isinstance(items, list) else [items]
        rows += items
        total = int(resp.get("totalCount") or 0)
        if len(rows) >= total or not items:
            break
        page += 1
    kept = {}
    for x in rows:
        title = str(x.get("cntntSj") or "")
        org = str(x.get("pblcnInstNm") or "")
        reason = re.sub(r"\s+", " ", str(x.get("rvsnRsnMainCn") or "")).strip()
        in_title, in_reason = gazette_teams(title, reason, org)
        teams = sorted(set(in_title) | set(in_reason))
        if not teams:
            continue
        gid = f"gz:{x.get('cntntSeqNo')}"
        laws = re.findall(r"「([^」]+)」", title)
        kept[gid] = {"id": gid, "date": str(x.get("hopePblictDt") or "").replace(". ", "-").replace(".", "-").strip("-"),
                     "title": title, "org": org, "laws": laws[:3], "basis": x.get("basisLawNm"), "corrected": x.get("crtnYn") == "예",
                     "teams": teams, "matchedIn": "제목" if in_title else "개정이유(소관 부처)", "summary": reason[:500],
                     "url": GAZETTE_SITE + str(x.get("pdfFilePath") or "") if x.get("pdfFilePath") else None,
                     "firstSeen": prev.get(gid, {}).get("firstSeen") or now.isoformat(timespec="seconds"),
                     "isNew": had_state and gid not in prev}
    keep_from = (now.date() - dt.timedelta(days=GAZETTE_KEEP)).isoformat()
    for gid, old in prev.items():
        if gid in kept or str(old.get("date") or "") < keep_from:
            continue
        # re-check kept notices with the current rules (earlier runs matched issuer names such as 산업통상부)
        teams = sorted(set().union(*gazette_teams(old.get("title"), old.get("summary"), old.get("org"))))
        if teams:
            kept[gid] = dict(old, teams=teams, isNew=False)
    check = {"source": "관보 입법예고", "status": "failed" if err else "ok", "returned": len(rows), "kept": len(kept),
             **({"error": err} if err else {})}
    return sorted(kept.values(), key=lambda g: (g["date"], g["id"]), reverse=True), check


def eiass_verify(get):
    """certifi + Sectigo 중간 인증서(서버가 사슬을 보내지 않음). 검증을 끄지 않는다."""
    import certifi
    import ssl
    import tempfile
    r = get(EIASS_CA, headers=UA, timeout=20)
    pem = ssl.DER_cert_to_PEM_cert(r.content) if not r.content.startswith(b"-----") else r.content.decode()
    path = Path(tempfile.gettempdir()) / "eiass_ca_bundle.pem"
    path.write_text(Path(certifi.where()).read_text() + "\n" + pem)
    return str(path)


def eia_rows(html):
    """PC 표(disPc) 행: 사업코드·사업구분·사업명·접수일·완료일·진행현황."""
    m = re.search(r'<table class="tbl01 disPc">(.*?)</table>', html, re.S)
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", m.group(1) if m else "", re.S):
        cell = {}
        for head, body in re.findall(r'data-cell-header="([^":]+?)\s*:\s*"[^>]*>(.*?)</td>', tr, re.S):
            cell[head.strip()] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)).strip()
        t = re.search(r'data-cell-header="사업구분 : "\s*title="([^"]*)"', tr)
        if cell.get("사업코드") and cell.get("사업명"):
            out.append({"code": cell["사업코드"], "category": (t.group(1) if t else cell.get("사업구분", "")), "name": cell["사업명"],
                        "received": cell.get("접수일", "").replace(".", "-"), "completed": cell.get("완료일", "").replace(".", "-"),
                        "stage": cell.get("진행현황", "")})
    return out


def eia_name_rx(c):
    alt = "|".join(re.escape(q) for q in c["queries"])
    return re.compile(rf"(?:^|[\s(（㈜·,\[]){'(?:(?:주식회사|\\(주\\)|㈜)\\s*)?'}(?:{alt})", re.I)


def eia(cfg, now, previous, *, post=None, get=None, sleep=time.sleep, deadline=None):
    """출입처 이름이 사업명에 든 환경영향평가·소규모 평가의 새 단계. 회사마다 첫 검색어 1개 × 분류 2개."""
    if post is None or get is None:
        import requests
        post, get = post or requests.post, get or requests.get
    prev = previous or {}
    seen = set(prev.get("eiaSeen") or [])
    baseline = "eiaSeen" not in prev
    stamp = now.isoformat(timespec="seconds")
    try:
        verify = eiass_verify(get)
    except Exception as e:  # noqa: BLE001
        return [x for x in prev.get("eia") or [] if isinstance(x, dict)], sorted(seen), [{"source": "환경영향평가(EIASS)", "status": "failed",
                                                                                        "error": f"인증서 사슬 {type(e).__name__}"}]
    since = (now - dt.timedelta(days=EIA_DAYS)).strftime("%Y-%m-%d")
    items = {x["id"]: x for x in prev.get("eia") or [] if isinstance(x, dict) and x.get("id")}
    checks, ok, failed = [], 0, []
    ids_now = set()
    # 11-03 14:41 실행: 목록 끝 회사(동성케미칼·DL케미칼·효성중공업)만 EIASS 연결 시간 초과 — 연달아 묻다 막히는 것으로 보인다.
    # 시작점을 날마다 돌려 같은 회사가 매번 빠지지 않게 하고, 질의 사이를 EIA_PAUSE초 띄운다(석유화학·정유 6곳을 더해 질의 78개).
    companies = list(cfg["companies"])
    if companies:
        k = now.toordinal() % len(companies)
        companies = companies[k:] + companies[:k]
    for c in companies:
        if deadline is not None and time.monotonic() > deadline:
            failed.append(f"실행 시간 상한 — {c['company']}부터 다음 실행에서")
            break
        rx, q = eia_name_rx(c), c["queries"][0]
        for kind, ext, view in EIA_KINDS:
            data = {"query": q, "collection": "business", "urlString": ext, "viewName": view, "currentPage": 1, "sort": "DATE/DESC", "listCount": 10}
            rows, err = None, None
            for attempt in range(2):  # 10-29: one company's two queries timed out once, fine on the next run
                try:
                    r = post(EIASS, data=data, headers={**UA, "X-Requested-With": "XMLHttpRequest", "Referer": EIASS_PAGE}, timeout=30, verify=verify)
                    if r.status_code != 200:
                        raise RuntimeError(f"HTTP {r.status_code}")
                    rows = eia_rows(r.text)
                    break
                except Exception as e:  # noqa: BLE001
                    err = e
                    sleep(5.0 if attempt == 0 else 0.5)
            if rows is None:
                name = type(err).__name__
                failed.append(f"{c['company']}·{kind}:{name if name in ('ConnectTimeout', 'ReadTimeout', 'ConnectionError', 'SSLError') else (str(err)[:30] or name)}")
                continue
            ok += 1
            for x in rows:
                if not rx.search(x["name"]) or EIA_REJECT.search(x["name"]):
                    continue
                eid = f"eia:{x['code']}:{x['received']}:{x['stage']}"
                ids_now.add(eid)
                if eid in seen or baseline or eid in items or x["received"] < since:
                    continue
                items[eid] = {"id": eid, "company": c["company"], "kind": kind, **x, "url": EIASS_PAGE, "firstSeen": stamp}
            sleep(EIA_PAUSE)
    total = len(cfg["companies"]) * len(EIA_KINDS)
    checks.append({"source": "환경영향평가(EIASS)", "status": "ok" if ok == total else ("partial" if ok else "failed"),
                   "returned": ok, **({"error": "; ".join(failed[:4])} if failed else {})})
    keep_from = (now - dt.timedelta(days=EIA_KEEP)).isoformat()
    kept = sorted((v for v in items.values() if str(v.get("firstSeen")) >= keep_from), key=lambda v: (v.get("received") or "", v["id"]), reverse=True)
    for v in kept:
        v["isNew"] = v["firstSeen"] == stamp
    return kept[:200], sorted(seen | ids_now), checks


def resume_from(checks):
    """시간 상한·제공기관 응답 이상으로 못 읽은 첫 회사(다음 실행의 시작점). 다 읽었으면 None."""
    return next((c["company"] for c in checks if c.get("company") and str(c.get("error") or "").startswith(("실행 시간 상한", "제공기관 응답 이상"))), None)


def kept_gazette(previous, now):
    """12-18: 낮 재시도(공장등록 못 읽은 질의)는 오늘 아침 정상으로 읽은 관보 입법예고를 다시 묻지 않는다 — 12-18 13:10 재시도에서 관보만
    ConnectionError가 나 아침에 정상이던 관보가 '실패'로 바뀌었다. 오늘(KST) 앞 실행이 정상일 때만 (그 목록, 그 상태 + 사정) 아니면 None."""
    if not isinstance(previous, dict) or str(previous.get("generatedAt") or "")[:10] != now.date().isoformat():
        return None
    prev = next((c for c in previous.get("checks") or [] if isinstance(c, dict) and c.get("source") == "관보 입법예고"), None)
    if not prev or prev.get("status") != "ok":
        return None
    items = [dict(x, isNew=False) for x in previous.get("gazette") or [] if isinstance(x, dict) and x.get("id")]
    return items, {**prev, "note": "낮 재시도 — 오늘 아침 정상으로 읽어 다시 묻지 않음(아침 결과)"}


def run(cfg, key, *, now, previous=None, get=None, sleep=time.sleep, post=None, budget=False, law_key=None, law_get=None, retry=False):
    stamp = now.isoformat(timespec="seconds")
    t0 = time.monotonic()
    facs, checks, fac_events, sigs, rule_counts = factories(cfg, key, now, previous, get=get, sleep=sleep,
                                                            deadline=t0 + FACTORY_BUDGET if budget else None)
    resume = resume_from(checks)
    kept = kept_gazette(previous, now) if retry else None
    gz, gcheck = kept if kept else gazette(key, now, previous, get=get, sleep=sleep)
    checks.append(gcheck)
    if get is None or post is not None:  # 시험에서 get만 넘기면 EIASS는 건드리지 않는다
        eia_items, eia_seen, eia_checks = eia(cfg, now, previous, post=post, get=get, sleep=sleep,
                                              deadline=t0 + EIA_BUDGET if budget else None)
        checks += eia_checks
    else:
        eia_items, eia_seen = list((previous or {}).get("eia") or []), list((previous or {}).get("eiaSeen") or [])
    law_rules = (previous or {}).get("lawRules")
    if law_key:
        import law_rules_watch
        if law_get is None:
            import requests
            law_get = lambda url, **k: requests.get(url, headers=UA, **k)  # noqa: E731
        law_rules, lcheck = law_rules_watch.collect(law_rules, now, law_key, get=law_get, teams_of=teams_of, ministries=BEAT_MINISTRIES,
                                                    sleep=sleep, deadline=t0 + LAW_BUDGET if budget else None)
        if lcheck["status"] == "failed" and (previous or {}).get("lawRules"):
            law_rules = dict(previous["lawRules"], stale=True)  # 전부 실패면 지난 목록 그대로(0건 아님)
        checks.append(lcheck)
    keep_from = (now - dt.timedelta(days=120)).isoformat()
    events = [retier(e) for e in (previous or {}).get("events", []) if isinstance(e, dict) and e.get("detectedAt", "") >= keep_from]
    seen = {e.get("id") for e in events}
    events += [e for e in fac_events if e["id"] not in seen]
    settle_reappearances(events)
    dedupe_change_lists(events)
    requalify_products(events)
    events.sort(key=lambda e: e["detectedAt"], reverse=True)
    failed = [c for c in checks if c["status"] != "ok"]
    return {"schema": SCHEMA, "generatedAt": stamp, "status": "partial" if failed else "complete", "checks": checks,
            "baselineSince": (previous or {}).get("baselineSince") or ((previous or {}).get("generatedAt") if previous else None) or stamp,
            "factories": facs, "ruleSigs": sigs, "ruleCounts": rule_counts, **({"factoryResume": resume} if resume else {}), "gazette": gz, "events": events[:400],
            "eia": eia_items, "eiaSeen": eia_seen, **({"lawRules": law_rules} if law_rules else {}),
            "rules": ["공장등록 정보는 지자체 등록 기준이다. 등록일·고용인원은 신고값이라 실제 가동·채용과 다를 수 있다.",
                      "회사명 검색은 이름 규칙으로 계열사를 거른다. 이름이 비슷한 다른 회사가 섞일 수 있으니 주소·대표자로 확인한다.",
                      "'목록에서 빠짐'은 폐업·이전·이름 변경·등록 정정일 수 있다. 지자체·회사 확인 전 폐쇄로 쓰지 않는다.",
                      "관보 입법예고는 공개 공고다. 보도자료와 같은 날 나오는 경우가 많으니 단독 근거로 쓰지 않는다.",
                      "법제처 행정규칙·법령·해석례는 확정 발령 목록이다. 제목·부처·발령일만 자동이고, 무엇이 바뀌었는지는 원문(신구조문)에서 확인한다. "
                      "현행 목록에 새 일련번호가 생긴 것을 잡으므로 발령일과 법제처 반영일이 며칠 다를 수 있다.",
                      "환경영향평가는 사업명에 출입처 이름이 든 것만이다. 평가서 접수·초안은 계획 단계라 착공·투자 확정이 아니다. 규모·일정은 평가서 원문과 회사로 확인한다.",
                      "조회 실패는 0건이 아니라 미확인."],
            "confirmedScoops": 0}


# 오후 재시도(Cloudflare 13:10 칸): 공장등록(공공데이터포털 B550624)이 11-02 아침 08:10 ReadTimeout·09:54 ConnectTimeout으로 0/43이었다가
# 11시께 다시 2초 안에 응답했다. 아침 실행이 실패·시간 상한으로 못 읽은 게 있으면 낮에 한 번 더 읽고, 다 읽었으면 건너뛴다.
RETRY_FROM_HOUR = 12


def retry_needed(previous, now, *, env=None):
    """낮(12시 이후) 요청에서만 판단: 오늘 결과가 있고 실패·시간 상한으로 못 읽은 질의가 없으면 '(False, 이유)'(건너뜀).
    push·강제(FORCE_RUN)·아침 실행·오늘 결과 없음은 늘 '(True, 이유)'."""
    env = os.environ if env is None else env
    if env.get("GITHUB_EVENT_NAME") == "push" or str(env.get("FORCE_RUN", "")).lower() in ("1", "true", "yes"):
        return True, "push·강제 실행"
    if now.hour < RETRY_FROM_HOUR or not isinstance(previous, dict):
        return True, "아침 실행"
    try:
        last = dt.datetime.fromisoformat(str(previous.get("generatedAt")))
    except (TypeError, ValueError):
        return True, "직전 결과 시각 없음"
    if last.astimezone(KST).date() != now.date():
        return True, "오늘 결과 없음"
    bad = [c for c in previous.get("checks") or [] if isinstance(c, dict) and (
        c.get("status") == "failed" or (c.get("status") == "partial" and "쪽 초과" not in str(c.get("error") or "")))]
    if bad:
        return True, f"오늘 아침 못 읽은 질의 {len(bad)}건({', '.join(sorted({str(c.get('source')).split(' ')[0] for c in bad}))})"
    return False, "오늘 아침 실행이 모두 정상"


def main():
    argparse.ArgumentParser(description="공장등록·관보 입법예고 감시(기자 전용 저장소로)").parse_args()
    now = dt.datetime.now(KST)
    key = (os.environ.get("DATA_GO_KR_KEY") or os.environ.get("CUSTOMS_API_KEY") or "").strip()
    # 법제처 공유서비스(15000115)는 10-31 기자 계정 키(G2B_API_KEY)로 활용신청·호출 확인 — 없으면 공용 키로
    law_key = (os.environ.get("G2B_API_KEY") or key).strip()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not key:
        sys.exit("공공데이터포털 키 미설정 — 실행하지 않음(0건 아님)")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    import private_store
    previous = None
    if token:
        try:
            previous = private_store.get("kr-official", token)
        except private_store.StoreError as e:
            print(f"::warning title=kr-official-state::이전 상태 조회 실패({e}) — 변경 비교는 다음 실행부터")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    need, why = retry_needed(previous, now)
    if not need:
        print(f"::notice title=kr-official-retry::{why} — 낮 재시도 건너뜀(결과 유지)")
        return
    if now.hour >= RETRY_FROM_HOUR:
        print(f"::notice title=kr-official-retry::낮 재시도 — {why}")
    t0 = time.monotonic()
    doc = run(cfg, key, now=now, previous=previous, budget=True, law_key=law_key, retry=now.hour >= RETRY_FROM_HOUR)
    print(f"::notice title=kr-official-time::실행 {round(time.monotonic() - t0)}초 · 시간 상한으로 건너뛴 질의 "
          f"{sum(1 for c in doc['checks'] if '시간 상한' in str(c.get('error')))}건")
    fac_checks = [c for c in doc["checks"] if c["source"].startswith("공장등록 ")]
    ok = sum(1 for c in fac_checks if c["status"] == "ok")
    recent = sum(1 for f in doc["factories"] if any(t.startswith("[최근 등록") for t in f.get("tags", [])))
    new_ev = sum(1 for e in doc["events"] if e["detectedAt"] == doc["generatedAt"])
    rules = " ".join(f"{co}={v['kept']}/{v['kept'] + v['dropped']}" for co, v in doc["ruleCounts"].items())
    errors = sorted({c.get("error") for c in doc["checks"] if c.get("error")})
    g = next(c for c in doc["checks"] if c["source"] == "관보 입법예고")
    rt = [c for c in fac_checks if c.get("retried")]
    rt_ok = sum(1 for c in rt if c["status"] == "ok")
    print(f"::notice title=kr-official::공장등록 질의 {ok}/{len(fac_checks)}"
          + (f"(끝에 다시 물은 질의 {len(rt)} 중 회복 {rt_ok})" if rt else "")
          + f" · 출입처 공장 {len(doc['factories'])}곳(최근 등록 {recent}) · "
          f"이번 변경 이벤트 {new_ev} · 관보 입법예고 {g['status']} {g.get('returned', 0)}건 중 관련 {g.get('kept', 0)}건"
          f"{' · 오류 ' + ', '.join(errors)[:300] if errors else ''}")
    print(f"::notice title=kr-official-rules::회사별 채택/조회 {rules}")
    lc = next((c for c in doc["checks"] if c["source"].startswith("법제처")), None)
    if lc:
        lr = doc.get("lawRules") or {}
        fresh_law = [x for x in lr.get("items", []) if x.get("firstSeen") == doc["generatedAt"]]
        print(f"::notice title=kr-official-law::법제처 {lc['status']} 조회 {lc.get('returned', 0)} · 관련 최근 {lc.get('kept', 0)}건 · "
              f"이번 새 {sum(1 for x in fresh_law if x.get('isNew'))}(B {sum(1 for x in fresh_law if x.get('isNew') and x.get('tier') == 'B')})"
              f"{' · ' + str(lc.get('error'))[:200] if lc.get('error') else ''}")
    if not token:
        print("::warning title=kr-official-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if ok == 0 and g["status"] != "ok":
        sys.exit("모든 질의 실패 — 이전 결과 유지(0건 아님)")
    status = private_store.put("kr-official", doc, token)
    print(f"::notice title=kr-official-push::기자 전용 저장소 전송 HTTP {status}")
    if status == 404:
        print(f"::warning title=kr-official-token::토큰 거부 또는 배포 전 — {private_store.token_shape(private_store.normalize_token(token))}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
