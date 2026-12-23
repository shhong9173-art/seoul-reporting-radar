"""문제 임원 점검 — 출입처 임원 한 사람씩 법정 결격·한도와 과거 논란 기사를 본다(11-05 기자: "임원에 대한 단독 — 문제 있는 임원").

선배 매의눈의 롯데카드 사례는 '그 사람의 과거 논란(해킹 사고 책임)'과 '지금 보고서의 이사 등재'를 이어 붙인 기사다. 같은 일을 출입처 임원에 한다.

대상: 출입처 39곳 최근 정기보고서의 등기임원(임원 현황 API — 경력·재직기간·최대주주 관계)과, 임원 명단 감시(kr-exec)가 원문에서 읽은
미등기 사장급(회장·부회장·사장·대표·C레벨).

점검(표시는 판정이 아니라 확인할 단서 — 기자가 판단)
1. 독립(사외)이사 법정 결격 가능 — 상법 시행령 제34조 제5항(2026-07 개정)
   - 7호: 같은 회사에서 사외·독립이사로 6년 초과(계열사 합산 9년) → '재직기간' 칸이 기간(n년 n개월·n개월)이거나 6년 넘은 시작일일 때만
   - 3호: 해당 회사 외 2곳 이상 다른 회사 이사·집행임원·감사 재임 → 경력 칸에 이사·감사로 적힌 회사의 최근 정기보고서 임원 현황을 직접 열어
     (명단 순환·출입처 명단에서 이미 본 회사는 그대로) 같은 이름·출생년월이 2곳 이상이면 A. 확인 1곳 + 경력 칸 현직인데 명단을 못 여는 회사로 2곳이면 B.
     같은 회사는 한 번만 센다(11-05 실제: 경력 칸 '現 포스코홀딩스'와 명단 순환의 포스코홀딩스를 두 곳으로 세 B 4명 중 3명이 오탐).
     (11-05 실제: 기간 표기 '(\'17 ~ \'19)'를 잘못 끊어 끝난 대표이사를 현직으로 셌다 — 끝난 기간 마디는 뺀다)
   - 1호: 계열회사 상무 종사자이거나 최근 3년 안 종사 → 경력 칸에 같은 그룹 이름 + 직원·임원 직함 + 최근 3년 연도(또는 현재)
2. 과거 논란 기사 — 네이버 뉴스에서 '이름 + 회사'(사외이사는 '이름 + 경력의 주된 기관'도) 제목에 비위·사고·제재 낱말이 있는 기사.
   기사 제목에 그 사람 이름이 있는 것만. 제목 낱말은 원문 검토 대상 선정에만 사용한다. 본문에서 인물·소속·사건 문맥을 연결한 경우에도 B 확인 단서만 부여한다.
   원문 실패·불명확·무죄 등 처분 문맥은 알림에서 제외하고 미확인으로 보존한다. 동일 인물·비위 사실·단독 판정이 아니다.

원칙
- 공개 공시·공개 기사만. 혐의·비위를 단정하지 않는다(기사 제목을 그대로 옮기고 확인할 것으로 둔다).
- 법정 결격은 '가능'까지만. 재직기간 계산 기준·겸직 회사 수는 회사 공시·회사 확인으로.
- 조회 실패는 0건이 아니라 미확인.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import earnings_compare as ec  # noqa: E402
import governance_watch as gw  # noqa: E402
import kr_exec_watch as kx  # noqa: E402
import executive_article_evidence as ae  # noqa: E402
import official_sanctions as osn  # noqa: E402
from urllib.parse import urlsplit  # noqa: E402

SCHEMA = "kr_exec_check/v1"
KST = ec.KST
NEWS_BUDGET = 250        # 네이버 뉴스 검색 한 실행 한도
RECHECK_DAYS = 14        # 같은 사람 기사 점검 간격
KEEP_DAYS = 180
PAUSE = 0.3
RETRY_PAUSE = 2.0        # 12-19: 네이버 응답 실패는 잠깐 쉬고 한 번 더(다른 감시와 같은 키를 동시에 써 생기는 일시 실패)
REFRESH = False          # --refresh-news: 14일 간격과 상관없이 다시 찾기(기준을 바꾼 뒤)
OUTSIDE = re.compile(r"사외이사|독립이사")
TOP = re.compile(r"(?<!부)사장|회장|대표|\bC[EFOTS]O\b")
STRONG = re.compile(r"횡령|배임|(?<!중)기소(?!식)|구속|압수\s*수색|고발|해킹|유출|갑질|성희롱|성추행|성비위|성범죄|음주\s*운전|뇌물|비리|담합|분식|"
                    r"중대\s*재해|사망\s*사고|징계|경질|실형|집행유예|유죄|송치|입건|불법")
WEAK = re.compile(r"소송|피소|논란|사퇴|책임\s*지고|책임론|제재|과징금|벌금|(?<!송무·)수사(?!대응|·송무)|검찰\s*조사|의혹|파문|구설|고소")
# 11-05 첫 실행 잡음: 본인 칼럼(「[시론/오윤]…」·「[박재환 교수의 …]」), 공직 시절 발언(「김현웅 법무부장관 "불법 집회…"」),
# 인터뷰(「박현주 시옷 대표 "…해킹 취약"」) — 그 사람의 문제가 아니다
COLUMN = re.compile(r"칼럼|시론|기고|오피니언|논단|사설|인터뷰|대담|특강|교수의|에세이|기자수첩")
SPEAKER = r"\s*[^\s\"“'‘「]{0,12}\s*(장관|차관|지검장|검사장|검찰총장|청장|총장|변호사|교수|위원장|후보자|원장|대표|회장|사장|의원|이사장)\s*[\"“'‘「]"
NONCOMPANY = re.compile(r"학회|협회|재단|위원회|연구원|연구소|대학|학교|병원|조합|포럼|센터|연합회|진흥원|공단|공사|정부|부처|청$|법원|"
                        r"검찰|국회|자문|평가|심사|운영|후원|봉사|교회|사단|사회|클럽|로터리|라이온스|NGO|Foundation|Society|Association|University",
                        re.I)
CURRENT = re.compile(r"^\s*[\(\[]?\s*(現|현\)|현\s*\)|현재|現\))|~\s*(현재|現)|\(\s*현\s*\)|현재\)?\s*$|~\s*$")
# '감사위원회 지원센터 자문교수'(11-05 실제: 세아제강 사외이사)는 감사가 아니다 — 직함으로 쓰인 감사·감사위원만
ROLE_DIRECTOR = re.compile(r"사외이사|독립이사|기타\s*비상무\s*이사|비상임\s*이사|(?:사내|상근|상임|비상근|전무|상무|대표)\s*이사|감사위원(?!회)|감사(?!원|팀|실|부|위원회|인|법인|기관|센터|지원)|이사(?!회|장|대우)")
EMPLOYEE = re.compile(r"부장|팀장|실장|상무|전무|부사장|사장|본부장|센터장|연구원|직원|임원|대표|그룹장|담당|매니저|과장|차장")


# ---------- tenure ----------

def tenure_months(period, as_of):
    """'6년 3개월'·'75개월'·'2019.03~'·'2013년4월1일 ~'·'21.4'(→2021.4) → 개월 수. 모르면 None."""
    t = re.sub(r"\s+", "", str(period or ""))
    if not t or t in ("-", "–"):
        return None
    m = re.fullmatch(r"(\d{1,2})년(?:(\d{1,2})개?월)?", t)
    if m:
        return int(m.group(1)) * 12 + int(m.group(2) or 0)
    m = re.fullmatch(r"(\d{1,3})개?월", t)
    if m:
        return int(m.group(1))
    m = re.match(r"(\d{4})[.년-](\d{1,2})", t) or re.fullmatch(r"(\d{2})\.(\d{1,2})", t)
    if m:
        y = int(m.group(1))
        y = y + 2000 if y < 100 else y
        mo = int(m.group(2))
        if 1990 <= y <= as_of.year and 1 <= mo <= 12:
            return (as_of.year - y) * 12 + as_of.month - mo
    return None


# ---------- career rules ----------

def segs(career):
    import kr_exec_market as km
    return km.segments(career)


def current_directorships(career, own_aliases):
    """경력 '현(現)' 마디 중 다른 회사의 이사·감사 직함 → [마디]"""
    out = []
    for s in segs(career):
        if not CURRENT.search(s) and not re.search(r"現|현\)|현재|\(현\)", s):
            continue
        role = ROLE_DIRECTOR.search(s)
        if not role:
            continue
        org = s[:role.start()]
        org = re.sub(r"^[\s\-·ㆍ•\(\)\[\]現현재~\d.년월']+|[\s,\-·]+$", "", org)
        if not org or NONCOMPANY.search(org) or any(kx.mentions(s, a) for a in own_aliases):
            continue
        if re.search(r"법무법인|회계법인|세무법인|로펌|LLC|LLP", org) and not re.search(r"사외이사|감사|이사", s[role.start():role.end()]):
            continue
        out.append(s[:100])
    return list(dict.fromkeys(out))


def affiliate_recent(career, own_aliases, as_of):
    """같은 그룹 이름 + 직원·임원 직함 + 최근 3년 연도(또는 현재) 마디"""
    out = []
    for s in segs(career):
        if not any(kx.mentions(s, a) for a in own_aliases):
            continue
        if OUTSIDE.search(s) or not EMPLOYEE.search(s):
            continue
        years = [int(y) for y in re.findall(r"(?<!\d)(20\d{2}|19\d{2})(?!\d)", s)] + \
                [2000 + int(y) for y in re.findall(r"['’](\d{2})(?!\d)", s)]
        recent = (max(years) >= as_of.year - 3) if years else False
        if recent or re.search(r"現|현\)|현재|\(현\)", s):
            out.append(s[:100])
    return out


def main_org(career, company_aliases):
    """사외이사 경력의 주된 기관(첫 마디의 직함 앞 이름) — 기사 검색용"""
    for s in segs(career):
        m = re.search(r"([가-힣A-Za-z&·]{2,20}?)(?:㈜|\(주\))?\s*(?:대표|사장|부사장|전무|상무|부회장|회장|원장|청장|차관|장관|위원장|검사장|"
                      r"부장검사|판사|국장|실장|본부장|교수|변호사|회계사)", s)
        if m:
            org = m.group(1)
            if not any(a in org for a in company_aliases) and len(org) >= 2 and not re.fullmatch(r"전|현|前|現", org):
                return org
    return None


GOV_POST = r"\s*[^\s,…]{0,8}?(장관|차관|청장|지검장|검사장|검찰총장|총장|위원장|권한대행|의원|차장|국장)"
QUOTE = re.compile(r"[\"“”「」]([^\"“”「」]{2,80})[\"“”「」]|[\"“「]([^\"“”「」]{2,80})(\.\.\.|…)?$")   # 홑따옴표는 강조라 발언으로 보지 않는다


def official_noise(title, name):
    """공직 시절 발언·공무 기사(11-05 실제: 「김현웅 법무부장관, … "불법파업 책임 추궁할…"」, 「유영숙 환경부장관, 칠곡 고엽제 의혹 … 방문」).
    이름 뒤에 공직 직함이 붙고, 비위 낱말이 따옴표 안(그 사람 이름이 없는 인용)에만 있거나 약한 낱말뿐이면 그 사람 문제가 아니다."""
    if not re.search(re.escape(name) + GOV_POST, title):
        return False
    quoted = [q for g in QUOTE.findall(title) for q in g[:2] if q]
    outside = title
    for q in quoted:
        if name in q:
            return False          # 남이 그 사람을 두고 한 말(의혹 제기)은 남긴다
        outside = outside.replace(q, " ")
    return not STRONG.search(outside)


def keep_title(title, name, skip=()):
    """저장된 기사도 지금 규칙으로 다시 거른다(제목만으로 볼 수 있는 것)"""
    if name not in title or COLUMN.search(title) or re.search(r"\[[^\]]*" + re.escape(name) + r"[^\]]*\]", title) \
            or re.search(re.escape(name) + SPEAKER, title) or any(x and x in title for x in skip) or official_noise(title, name):
        return False
    return bool(STRONG.search(title) or WEAK.search(title))


def news_hits(items, name, anchors, *, skip_in_title=()):
    """기사 중 이름과 기준어(회사·기관)가 있고 제목에 비위·사고·제재 낱말이 있는 것.
    skip_in_title: 제목에 이 낱말(지금 회사 이름)이 있으면 뺀다 — 사내 임원의 자기 회사 사고·담합 기사는 회사 기사(이미 보도)라서(11-05 실제 실행:
    표시 100명 중 사장·회장의 자기 회사 사망사고·담합 기사가 많았다)."""
    out = []
    for a in items:
        title, text = a.get("title", ""), a.get("text", "")
        both = f"{title} {text}"
        if name not in both or not any(x in both for x in anchors if x):
            continue
        if any(x and x in title for x in skip_in_title):
            continue
        if name not in title:      # 11-05 실제: 본문에만 이름이 있는 기사는 거의 다른 사람·다른 일(LS 사외이사 ↔ '명노현 LS 부회장 … 논란')
            continue
        if COLUMN.search(title) or re.search(r"\[[^\]]*" + re.escape(name) + r"[^\]]*\]", title) or re.search(re.escape(name) + SPEAKER, title) \
                or official_noise(title, name):
            continue
        strong, weak = STRONG.search(title), WEAK.search(title)
        if not strong and not weak:
            continue
        out.append({"title": title[:120], "date": a.get("date"), "url": a.get("url"), "word": (strong or weak).group(0),
                    "strong": bool(strong) and name in title, **({"naverUrl": a["naverUrl"]} if a.get("naverUrl") else {})})
    out.sort(key=lambda x: (not x["strong"], str(x.get("date") or "")), reverse=False)
    return out[:3]


REUSABLE_BODY = ("context_linked", "context_mentioned", "context_unconfirmed", "outcome_requires_review")
# 못 읽은 본문의 까닭(11-30): 수집 상태가 '기사 본문 원문 대기 1건(실행당 읽기 한도, 다음 실행에서 읽음)'으로만 떠, 본문 파서가 없는 언론사처럼
# 다음 실행에도 못 읽을 것까지 한도 탓으로 읽혔다 — 까닭을 pendingWhy로 남긴다(한도뿐이면 기존 문구)
BODY_WHY = {"budget_exhausted": "실행당 읽기 한도", "unsupported_source": "본문 파서 없는 언론사", "unsupported_content": "읽을 수 없는 형식",
            "body_missing": "본문 없음", "http_error": "HTTP 오류", "fetch_failed": "접속 실패", "too_large": "너무 큰 문서", "redirect_limit": "주소 되돌림 반복"}


def body_url(hit):
    """본문 확인에 쓸 주소: 네이버 제휴 기사면 네이버 주소(본문 구조 하나), 아니면 원문 주소"""
    return hit.get("naverUrl") or hit.get("url")


# ---------- run ----------

def person_id(company, p):
    return f"{company}|{kx.person_key(p)}"


def complete_identity(p):
    birth = kx.birth_key(p.get("birth"))
    return bool(kx.name_key(p.get("name")) and re.fullmatch(r"(?:19|20)\d{2}(?:0[1-9]|1[0-2])", birth))


def reconcile_events(events, people, checks, stamp):
    """Keep history, but never keep withdrawn or unverified flags as live alerts."""
    checked = {c["source"] for c in checks if c.get("status") == "ok"}
    for e in events.values():
        candidates = [p for p in people if (p["id"] == e.get("personId") if e.get("personId") else
                      p["company"] == e.get("company") and p["name"] == (e.get("person") or {}).get("name")
                      and p.get("birth") == (e.get("person") or {}).get("birth"))]
        e["reviewedAt"] = stamp
        e["reviewStatus"] = "unconfirmed"
        e["reviewReason"] = "현재 명단·동일 인물 확인 부족"
        if len(candidates) == 1:
            p = candidates[0]
            if e.get("kind") == "과거 논란 기사" and (p.get("newsStatus") not in ("ok", "cached") or p.get("bodyStatus") == "unconfirmed"):
                e["reviewReason"] = "기사 검색·본문 연결 미확인 — 과거 기록만 보존"
                continue
            active = any(f.get("kind") == e.get("kind") and f.get("text") == old.get("text")
                         for f in p["flags"] for old in e.get("flags", []))
            e["reviewStatus"] = "active" if active else "inactive"
            e["reviewReason"] = "현재 근거 재확인" if active else "현재 규칙·근거에서 표시 제외(무혐의 판단 아님)"
        elif not candidates and e.get("company") in checked:
            e["reviewStatus"] = "inactive"
            e["reviewReason"] = "현재 점검 명단에서 확인 안 됨(퇴임 확정 아님)"


SANCTION_DETAIL_BUDGET = 20   # 금감원 공개안 PDF는 경력과 기간이 겹친 것만, 한 실행 20건
FTC_DETAIL_BUDGET = 10        # 공정위 의결서 원문은 기간이 겹친 과징금·고발 건만, 한 실행 10건(건마다 목록 최대 5쪽 + 원문 1)


TENURE_BUDGET = 80            # 재임 확인: 제재받은 회사의 사업보고서 임원 현황 조회(한 실행)
TENURE_FROM = 2015


def table_index(table):
    """DART 고유번호 표를 공식 제재 쪽 이름 키(주식회사 떼기·영문 약자 한글 읽기)로."""
    idx = {}
    for name, rows in (table or {}).items():
        for k in osn.org_keys(name):
            idx.setdefault(k, []).extend(rows)
    return idx


def resolve_any(names, idx):
    names = list(names) + [RENAMED_KEY[org_key(n)] for n in names if org_key(n) in RENAMED_KEY]    # 옛 이름(이름만 바뀐 회사)은 지금 이름으로도
    for n in names:
        for k in sorted(osn.org_keys(n)):
            rows = idx.get(k) or []
            listed = {r[0] for r in rows if len(r) > 1 and r[1]}
            codes = listed or {r[0] for r in rows}
            if len(codes) == 1:
                return next(iter(codes))
    return None


def confirm_tenure(rec, roles, found, birth, *, key, get, sleep, idx_fn, now, old_tenure, calls, budget):
    """경력 칸에 기간이 없는 최고 경영 자리 → 제재받은 그 회사의 사업보고서(연말 기준) 임원 현황에서 같은 이름·출생년월이 있는 해를 찾아
    자리 기간으로 쓴다(11-05 기자 승인 — '우리은행 은행장'처럼 연도 없는 경력에 제재 26건이 붙어 겹침을 못 가리던 것).
    명단에 없으면 그 자리는 '명단 미확인'(미등기였거나 다른 시기 — 버리지 않고 C로 둔다). 실패·한도는 다음 실행에 다시."""
    tenure = {k: dict(v) for k, v in (old_tenure or {}).items()}
    for role in roles:
        if role.get("start") and role.get("end"):
            continue
        ms = [m for m in found if m["role"] is role]
        if not ms:
            continue
        k = min(osn.org_keys(role["org"]) or {role["org"]})
        t = tenure.get(k) or {"years": [], "checked": []}
        code = t.get("code") or resolve_any([m["record"]["org"] for m in ms] + [role["org"]], idx_fn())
        if not code:
            t["status"] = "unresolved"
            tenure[k] = t
            continue
        years = {int(m["record"]["date"][:4]) for m in ms}
        cand = sorted({y - d for y in years for d in (0, 1, 2)} & set(range(TENURE_FROM, now.year)), reverse=True)
        # 재직기간 시작일(since)을 남기기 전 판에서 찾은 해는 한 번 다시 연다
        redo = set(t["years"]) if t["years"] and not t.get("sinceChecked") else set()
        for y in [y for y in cand if y not in t["checked"] or y in redo]:
            if calls[0] >= budget:
                t["status"] = "budget"
                break
            calls[0] += 1
            try:
                st, api, _ = kx.api_roster(key, code, y, "11011", get=get, sleep=sleep)
            except (ec.TransientError, RuntimeError):
                t["status"] = "failed"
                break
            t["checked"].append(y)
            if st == "ok":
                t.setdefault("reports", []).append(y)
                m_, _row = roster_match(api, {"name": rec["name"], "birth": birth})
                if m_ == "confirmed":
                    t["years"].append(y)
                    # 재직기간 칸('2020.03.24~')의 시작 달 — 연도만으로는 취임 전 제재(같은 해 3월 이전)를 못 가린다
                    ym = re.search(r"((?:19|20)\d{2})\s*[.\-년]\s*(\d{1,2})(?:\s*[.\-월]\s*(\d{1,2}))?", str((_row or {}).get("period") or ""))
                    if ym:
                        since = f"{ym.group(1)}-{int(ym.group(2)):02d}" + (f"-{int(ym.group(3)):02d}" if ym.group(3) else "")
                        t["since"] = min(t.get("since") or since, since)
        t["code"] = code
        t["years"], t["checked"] = sorted(set(t["years"])), sorted(set(t["checked"]))
        if t.get("status") not in ("budget", "failed"):
            t["sinceChecked"] = True
        if t.get("status") not in ("budget", "failed"):
            t["status"] = "found" if t["years"] else ("absent" if t.get("reports") else "no_report")
        tenure[k] = t
        if t["years"]:
            role.update(start=min(t["years"]), end=max(t["years"]), source="명단", **({"since": t["since"]} if t.get("since") else {}))
        elif t["status"] == "absent":
            role["rosterAbsent"] = sorted(set(t.get("reports") or []))
    return tenure


def one_role_per_record(found):
    """같은 제재가 같은 회사의 두 경력 자리(예: GS리테일 사장 2013~2015·대표이사 2016~2024)에 같이 붙으면 한 자리만 —
    제재일이 재임 기간 안인 자리 > 기간 뒤 유예(lag)로 걸린 자리 > 시점 미확인 자리. 12-13 실제: 2017 공정위 제재가 '사장(2013~2015)'로 B에 올랐다."""
    def rank(m):
        role, y = m["role"], int(m["record"]["date"][:4])
        if m["timing"] != "overlap":
            return 0
        return 2 if role.get("start") and role.get("end") and role["start"] <= y <= role["end"] else 1
    best = {}
    for m in found:
        rid = m["record"]["id"]
        if rid not in best or rank(m) > rank(best[rid]):
            best[rid] = m
    return list(best.values())


def link_sanctions(people, state, *, web_get, budget, key=None, get=None, sleep=time.sleep, table=None, now=None, old_people=None):
    """경력 칸 최고 경영 자리(회사·기간) × 공식 제재(금감원·개인정보위). 기간이 겹치고 무거운 처분(금감원 임원 조치·개인정보위 과징금)이면 B,
    그 밖(회사만 제재·시점 미확인)은 C — 목록에만. 공개 기록엔 개인 이름이 없다: 그 사람이 제재 대상이었는지는 확인 대상."""
    fss = state.get("fss") or {}
    records = osn.fss_records(fss) + osn.pipc_all_records(state.get("pipc"), state.get("pipcd")) + osn.ftc_records(state.get("ftc"))
    details = dict(fss.get("details") or {})
    used, matched, calls, idx = 0, 0, [0], [None]
    old_people = old_people or {}
    ftc = state.get("ftc") or {}
    fdetails, fused, fout = dict(ftc.get("details") or {}), [0], {}
    recheck = (now - dt.timedelta(days=14)).isoformat(timespec="seconds") if now else ""   # 못 찾은 의결서는 14일 뒤 다시

    def idx_fn():
        if idx[0] is None:
            idx[0] = table_index(table)
        return idx[0]

    for rec in people:
        roles = rec.pop("_roles", None) or []
        birth = rec.pop("_birth", None)
        if not roles or not records:
            continue
        found = osn.match(roles, records)
        if not found:
            continue
        if key and get is not None and now is not None:
            rec["tenure"] = confirm_tenure(rec, roles, found, birth, key=key, get=get, sleep=sleep, idx_fn=idx_fn, now=now,
                                           old_tenure=(old_people.get(rec["id"]) or {}).get("tenure"), calls=calls, budget=TENURE_BUDGET)
            found = osn.match(roles, records)               # 명단으로 찾은 기간으로 다시 — 기간 밖 제재는 빠진다
            if not found:
                continue
        matched += 1
        out = []
        for m in one_role_per_record(found):
            r, role = m["record"], m["role"]
            item = {"agency": r["agency"], "org": r["org"], "date": r["date"], "url": r.get("url"), "timing": m["timing"],
                    "career": {**{k: role[k] for k in ("org", "role", "start", "end")},
                               **({"source": role["source"]} if role.get("source") else {}),
                               **({"since": role["since"]} if role.get("since") else {}),
                               **({"rosterAbsent": role["rosterAbsent"]} if role.get("rosterAbsent") else {})}}
            if r["agency"] == "개인정보위":
                item.update(what=r.get("what"), inst=r.get("inst"))
                strong = m["timing"] == "overlap" and bool(r.get("major"))
            elif r["agency"] == "공정위":
                item.update(inst=r.get("inst"))
                strong = m["timing"] == "overlap" and bool(re.search(r"과징금|고발", r.get("inst") or ""))
                if strong:                                   # 무거운 처분은 의결서 원문에서 사건명·과징금·피심인 대표이사 칸(가린 이름)
                    ck = r["id"].rsplit(":", 1)[0]
                    fdet = fdetails.get(ck)
                    stale = bool(fdet and fdet.get("status") == "not_found" and str(fdet.get("at", "")) < str(recheck))
                    if (fdet is None or fdet.get("v") != osn.FTC_DETAIL_VERSION or stale) and web_get is not None and fused[0] < FTC_DETAIL_BUDGET \
                            and not osn.FTC_CASE_OFF:   # 12-18: 의결서 원문(case.ftc.go.kr)은 더 열지 않는다 — 앞서 읽어 둔 것만
                        fdet = osn.ftc_case_detail(r, get=web_get, now=now or dt.datetime.now(KST), pause=sleep)
                        fused[0] += 1
                        o_ = f"{fdet.get('status')}{':' + fdet['error'] if fdet.get('error') else ''}"
                        fout[o_] = fout.get(o_, 0) + 1       # 실패 원인(11-05: 탐침에선 열리는 GS리테일 2건이 운영에선 안 붙었다)
                        if fdet.get("status") in ("ok", "not_found"):
                            fdetails[ck] = {**fdet, **({"at": now.isoformat(timespec="seconds")} if now and fdet.get("status") == "not_found" else {})}
                    if fdet and fdet.get("status") == "ok":
                        item.update(title=fdet.get("title"), amount=fdet.get("amount"), order=(fdet.get("order") or "")[:160] or None)
                        same = [c for c in fdet.get("ceos") or [] if c[:1] == rec["name"][:1] and len(c) == len(rec["name"])]
                        if same:
                            item["ceoSurname"] = same[0]
            else:
                det = details.get(r["id"])
                if det and det.get("v") != osn.DETAIL_VERSION:
                    det = None                               # 앞 판 요약(예전 공개안을 못 나눔)은 다시 연다
                if det is None and m["timing"] == "overlap" and web_get is not None and used < budget:
                    det = osn.fss_detail(r, get=web_get)
                    used += 1
                    if det.get("status") == "ok":
                        details[r["id"]] = det
                if det and det.get("status") == "ok":
                    item.update(inst=det.get("inst"), exec=det.get("exec"), fact=det.get("fact"),
                                **({"violation": det["violation"]} if det.get("violation") else {}),
                                **({"ceoText": det["ceoText"][:160]} if det.get("ceoText") else {}))
                elif det:
                    item["detail"] = det.get("status")
                # 위반 기간이 재임 기간 밖(예: 전임 때 일을 재임 중에 제재)이면 무거운 처분이어도 B가 아니다
                v = det.get("violation") if det else None
                inside = not v or not (role.get("start") and role.get("end")) or (int(v[:4]) <= role["end"] and int(v[-7:-3]) >= role["start"])
                if v and not inside:
                    item["violationOutside"] = True
                strong = m["timing"] == "overlap" and bool(det and osn.exec_sanctioned(det.get("exec"))) and inside   # 저장된 요약도 지금 규칙으로
            # 취임 전 제재: 재직기간 칸의 시작 달보다 제재일이 앞서면(같은 해라도) 그 사람 재임 중 제재가 아니다
            if role.get("since") and r["date"] < role["since"]:           # 같은 달인데 날을 모르면(YYYY-MM) 앞이라고 하지 않는다
                item["beforeTenure"] = True
                strong = False
            item["strong"] = strong
            out.append(item)
        # 시점 미확인은 회사·기관별 한 줄로(건수·첫·끝 날짜) — 11-05 실제: 기간 없는 '우리은행 은행장' 경력에 2026년 제재 3줄이 붙었다
        known = [x for x in out if x["timing"] == "overlap"]
        groups = {}
        for x in out:
            if x["timing"] != "overlap":
                g = groups.setdefault((x["agency"], x["org"]), {**x, "count": 0, "first": x["date"], "last": x["date"]})
                g["count"] += 1
                g["first"], g["last"] = min(g["first"], x["date"]), max(g["last"], x["date"])
        for g in groups.values():
            g["date"] = g["last"]
            g.pop("inst", None), g.pop("exec", None), g.pop("what", None), g.pop("fact", None), g.pop("ceoText", None)
            g["url"] = osn.FSS_LIST if g["agency"] == "금감원" else g.get("url")
        known.sort(key=lambda x: x["date"], reverse=True)
        known.sort(key=lambda x: not x["strong"])
        rec["sanctions"] = known[:4] + sorted(groups.values(), key=lambda g: g["last"], reverse=True)[:2]
        # 12-13: 머리 줄도 목록과 같은 순서(최근 제재 먼저) — 목록 4줄 밖 옛 제재가 머리에 오르던 것(GS 허연수 2017 공정위)
        strong = sorted((x for x in out if x["strong"]), key=lambda x: x["date"], reverse=True)
        if strong:
            # 12-19: 맞대기는 제재일이 재임 끝+2년 안이면 '겹침'이다(제재는 위반 뒤 늦게 나온다). 끝난 해보다 뒤 제재를 '재임 중 제재'로
            # 적으면 틀릴 수 있다 — 12-19 화면: GS 허연수(GS리테일 대표 2016~2024)에 개인정보위 2026-08-26 제재가 '재임 중 소속 회사 제재'로 떴다
            def after(x):
                end = x["career"].get("end")
                return bool(end) and int(x["date"][:4]) > end

            def line(x):
                c = x["career"]
                period = f"{c['start'] or '?'}~{c['end'] or '?'}"
                act = x.get("exec") and f"임원 {x['exec']}" or x.get("inst") or ""
                where = (f"사업보고서 임원 명단 {period}" + (f", 재직 {c['since']}~" if c.get("since") else "")) if c.get("source") == "명단" else f"경력 칸 {period}"
                viol = (f"(위반 기간 {x['violation']})" if x.get("violation") else "") \
                    + (f"(재임 끝({c['end']}) 뒤 — 위반이 재임 중이었는지 원문 확인)" if after(x) and not x.get("violation") else "")
                case = (f" {x['amount']}" if x.get("amount") else "") + (f" 「{x['title']}」" if x.get("title") else "") \
                    + (f"(의결서 피심인 대표이사 칸 '{x['ceoSurname']}' — 성·글자 수 같음)" if x.get("ceoSurname") else "")
                return f"{c['org']} {c['role']}({where}) — {x['agency']} {x['date']} 제재{viol}: {x.get('what') + ' — ' if x.get('what') else ''}{act}{case}"
            # 12-24 화면: 머리가 '재임 중 소속 회사 제재'인데 첫 줄이 재임 끝난 뒤 제재(GS 허연수: 개인정보위 2026-08-26 → 공정위 2023-01-19)였다.
            # 섞이면 재임 중 제재를 먼저 적어 머리와 첫 줄이 맞게 한다(둘 안에서는 최근 먼저 그대로).
            head = sorted(strong[:2], key=after)
            rec["flags"].append({"kind": AFTER_KIND if all(after(x) for x in head) else "공식 제재: 재임 중 소속 회사 제재", "tier": "B",
                                 "text": " / ".join(line(x) for x in head)
                                         + " — 공개 기록엔 개인 이름이 없음. 그 사람이 제재·책임 대상이었는지와 재임 시점은 원문·회사 확인"})
    if fss:
        fss["details"] = details
    if ftc:
        ftc["details"] = fdetails
    limited = calls[0] >= TENURE_BUDGET
    return {"source": "공식 제재 대조", "status": ("partial" if limited else "ok") if records else "no_data", "matched": matched, "detailsFetched": used,
            "records": len(records), "tenureCalls": calls[0], "ftcDetails": fused[0], **({"ftcDetailOutcomes": fout} if fout else {}), **({"error": "재임 확인 조회 한도 — 남은 회사는 다음 실행"} if limited else {})}


AFTER_KIND = "공식 제재: 재임 끝난 뒤 소속 회사 제재"   # 12-19: 제재일이 경력 칸 끝난 해보다 뒤(재임 끝+2년 안)뿐일 때
CAND_DAYS = 120               # 주총 소집공고 이사 후보를 점검하는 기간(수시 임원 공시 감시가 남긴 후보 항목)


def candidate_people(market_doc, now, people, beat_keys, midx):
    """출입처 주총 소집공고 이사 후보 → 점검 줄(11-05 기자 승인: 선임 '전'에 같은 점검 — 단독 가치가 큰 쪽).
    사외·독립이사 후보는 3호(다른 회사 이사·감사 2곳 이상)와 재선임 7호(같은 회사 6년 초과), 모든 후보는 공식 제재 대조."""
    cut = (now - dt.timedelta(days=CAND_DAYS)).date().isoformat()
    short_to_name = {kx.SHORT.get(n, n): n for n, _, _ in kx.BEATS}
    out, seen = [], set()
    for e in (market_doc or {}).get("events") or []:
        p = e.get("person") or {}
        filed = str(e.get("filed") or e.get("detectedAt") or "")[:10]   # 되짚기로 읽은 지난 공고는 접수일 기준
        if e.get("kind") != "이사 후보" or not p.get("name") or filed < cut:
            continue
        short = e.get("company") or ""
        name = short_to_name.get(short, short)
        bk = kx.birth_key(p.get("birth"))
        cid = f"후보|{short}|{kx.name_key(p['name'])}|{bk}"
        if cid in seen:
            continue
        seen.add(cid)
        group = kx.GROUP.get(name)
        own = [a for a in kx.RIVALS.get(group, []) if len(a) >= 2] or [short]
        kind = str(p.get("kind") or "")
        career = str(p.get("career") or "") + " " + str(p.get("job") or "")
        rec = {"id": cid, "company": short, "dartName": name, "name": p["name"], "birth": bk[:4], "ofcps": "이사 후보", "reg": kind[:20] or "후보",
               "career": career[:300], "report": f"주총 소집공고 {filed}{' (지난 공고 — 주총이 이미 끝났을 수 있음)' if e.get('baseline') else ''}",
               "url": e.get("url"), "flags": [], "candidate": True, **({"past": True} if e.get("baseline") else {}),
               "_birth": p.get("birth"),
               "_roles": [x for x in osn.top_roles(career, segs, now=now)
                          if not any(kx.mentions(x["org"], a) or osn.org_keys(a) & osn.org_keys(x["org"]) for a in own + [short, name])]}
        outside = bool(re.search(r"사외|독립|^\s*(?:예|해당|○|O)\s*$", kind))
        if outside:
            person = {"name": p["name"], "birth": p.get("birth")}
            others = sorted(kx.SHORT.get(o, o) for o, ks in beat_keys.items() if complete_identity(person) and o != name and kx.person_key(person) in ks)
            h = hashlib.sha256(kx.person_key(person).encode()).hexdigest()[:8]
            listed = sorted({n_ for n_, _ in midx.get(h, [])} - {short, name} - set(others)) if complete_identity(person) else []
            rec["_conc"] = {"filed": others + listed, "orgs": director_orgs(career, own), "birth": p.get("birth")}
            # 재선임: 지금 명단의 같은 사람(이름·출생연도) 재직기간 → 6년(72개월) 넘김 여부
            cur = next((x for x in people if x["company"] == short and kx.name_key(x["name"]) == kx.name_key(p["name"]) and x["birth"] == bk[:4]), None)
            months = tenure_months(cur.get("period"), now.date()) if cur else None
            if months and months >= 72:
                rec["flags"].append({"kind": "법정 한도: 재선임되면 6년 초과", "tier": "A",
                                     "text": f"지금 명단 재직기간 「{cur.get('period')}」 → {months // 12}년 {months % 12}개월 — 상법 시행령 제34조⑤7호(같은 회사 6년 초과 결격). 선임일·연임 경위는 회사 확인"})
            elif months and months + 24 > 72:
                rec["flags"].append({"kind": "법정 한도: 재선임 임기 중 6년 넘길 수 있음", "tier": "B",
                                     "text": f"지금 명단 재직기간 「{cur.get('period')}」 → {months // 12}년 {months % 12}개월 — 새 임기(보통 2~3년) 안에 6년을 넘길 수 있음. 임기·선임일 회사 확인"})
        out.append(rec)
    return out


def label_candidate_flags(cands):
    """후보 표시는 '선임되면'으로 바꿔 쓴다 — 아직 이사가 아니다."""
    for c in cands:
        for f in c["flags"]:
            if not f["kind"].startswith("이사 후보"):
                f["kind"] = "이사 후보: " + f["kind"].replace("법정 한도: 다른 회사 이사·감사 2곳 이상 가능", "선임되면 다른 회사 이사·감사 2곳 이상(3호)") \
                    .replace("공식 제재: 재임 중 소속 회사 제재", "과거 경영 회사 공식 제재").replace(AFTER_KIND, "과거 경영 회사 공식 제재")
                f["text"] = f"주총 소집공고 후보 — {f['text']}"


def market_index(market_doc):
    """kr-exec-market 명단 순환의 등기임원 키 해시 → [(회사, 기간)]"""
    idx = {}
    for code, c in ((market_doc or {}).get("companies") or {}).items():
        for h in c.get("dk") or []:
            idx.setdefault(h, []).append((c.get("n") or code, c.get("p")))
    return idx


# ---------- 겸직 명단 직접 대조(시행령 제34조⑤3호) ----------
# 11-05 실제: '겸직 확인' B 4명 중 3명은 경력 칸 현직 회사와 명단 순환에서 찾은 회사가 같은 곳(포스코홀딩스·노브랜드·셀트리온)인데 두 곳으로 셌다.
# 경력 칸 낱말만으로는 현직 여부도 모른다(OCI홀딩스 사외이사 경력 칸: '現)… 부문장 에스엘(주) 독립이사KB자산운용 …'처럼 줄이 붙어 있음).
# 그래서 경력 칸에 이사·감사로 적힌 회사의 최근 정기보고서 임원 현황을 직접 열어 같은 이름·출생년월(YYYYMM)인지 본다.
DIRECTOR_BUDGET = 240         # 한 실행 임원 현황 조회 한도(회사 단위로 실행 안 캐시)
DIRECTOR_RECHECK_DAYS = 14    # 같은 사람·회사 대조 재사용 기간(지금 철 보고서까지 본 것)
DIRECTOR_STALE_DAYS = 3       # 앞 철 보고서로 본 것·보고서 없음은 3일마다 다시(새 분기보고서가 들어오면 바로 반영 — 11-05 기자 승인)
PAST_SEG = re.compile(r"前|^\s*[\(\[]?\s*전\s*[\)\]]|\(\s*전\s*\)|역임")
OPEN_SEG = re.compile(r"現|현\s*\)|\(\s*현\s*\)|현재|兼|~\s*$|~\s*[\)\]]")
CLOSED_RANGE = re.compile(r"(?:(?:19|20)\d{2}|['’]\d{2})[^~∼\-–]{0,6}[~∼\-–]\s*(?:(?:19|20)\d{2}|['’]\d{2})")
ORG_TOKEN = re.compile(r"(?:㈜|\(주\)|주식회사\s*)?[가-힣A-Za-z0-9&][가-힣A-Za-z0-9&\.\-]*(?:\s*(?:㈜|\(주\)))?")
NOT_ORG = re.compile(r"^(?:부문장|본부장|대표|사장|부사장|전무|상무|교수|변호사|회계사|고문|자문역|위원|센터장|실장|팀장|및|겸|등|비상근|상근|비상임|상임)$")


def org_key(s):
    return re.sub(r"\s+|㈜|\(주\)|주식회사|\(유\)|유한회사|\(사\)", "", str(s or "")).upper()


def director_orgs(career, own_aliases):
    """경력 칸에서 '회사 이름 + 이사·감사' 자리 → [{"org", "current", "seg"}]. 끝난 기간(前·'17~'19)은 뺀다.
    current: 마디 첫 자리이고 '현(現)' 표시가 있는 것(경력 칸만으로 B를 낼 수 있는 것). 나머지는 명단에서 확인될 때만 센다."""
    out, seen = [], set()
    for s in segs(career):
        opened = bool(OPEN_SEG.search(s))
        if not opened and (PAST_SEG.search(s) or CLOSED_RANGE.search(s)):
            continue
        for i, m in enumerate(ROLE_DIRECTOR.finditer(s)):
            pre = re.sub(r"주식회사\s*$", "", s[:m.start()]).rstrip(" ,·ㆍ(")
            toks = [t.strip() for t in ORG_TOKEN.findall(pre) if t.strip()]
            while toks and NOT_ORG.match(org_key(toks[-1]) or ""):
                toks.pop()
            if not toks:
                continue
            org = re.sub(r"^(?:㈜|\(주\)|주식회사)\s*|\s*(?:㈜|\(주\))$", "", toks[-1]).strip(" .-")
            org = re.sub(r"^(?:現|現\)|兼\)?|현\)|前|전\))", "", org)
            # 줄바꿈이 사라져 붙은 앞 직함('…비상근 부회장KB자산운용 대표이사')을 떼어 낸다
            org = re.sub(r"^(?:(?:부회장|회장|부사장|사장|전무|상무|부문장|본부장|대표|고문|자문역|위원|교수|변호사|회계사)(?=[A-Za-z가-힣]{2}))+", "", org)
            org = re.sub(r"^(?:이사|감사)(?=[가-힣A-Za-z]{2})", "", org)          # 붙은 앞 직함('이사한국바스프')
            k = org_key(org)
            # 부서·직함 낱말은 회사가 아니다(11-05 실제: '철강생산본부장'·'공동대표'·'PB사업팀'·'회장'이 회사 칸에 잡혔다)
            if re.search(r"(?:팀|실|본부|부문|센터|사업부|본부장|실장|팀장|센터장|대표|회장|사장|부장|위원|교수|변호사)$", org) or org in ("한국", "개방"):
                continue
            if len(k) < 2 or k in seen or NONCOMPANY.search(org) or re.search(r"법무법인|회계법인|세무법인|로펌|LLC|LLP|대학|협회|학회", org):
                continue
            if any(kx.mentions(org, a) or org_key(a) == k for a in own_aliases):
                continue
            seen.add(k)
            out.append({"org": org, "current": i == 0 and opened and not PAST_SEG.search(s[:m.start()]), "seg": s[:100]})
    return out


def org_index(table):
    idx = {}
    for name, rows in (table or {}).items():
        idx.setdefault(org_key(name), []).extend(rows)
    return idx


# 12-20 화면: OCI 사외이사 김진일 경력 「포스코켐텍 대표이사」가 'DART 고유번호 못 찾음(확인 불가)'로 — 포스코켐텍은 이름만 바뀐 지금의
# 포스코퓨처엠(같은 법인)이다. DART 고유번호 표는 지금 이름만 가지므로, 이름만 바뀐(합병·분할이 아닌) 출입 업종 회사의 옛 이름을 지금 이름으로 한 번 더 찾는다.
# 분할·지주 전환으로 법인이 갈린 이름(포스코→포스코홀딩스, 한국타이어→한국앤컴퍼니, OCI→OCI홀딩스 등)은 넣지 않는다 — 다른 법인 명단을 볼 수 있어서
RENAMED = {"포스코켐텍": "포스코퓨처엠", "포스코케미칼": "포스코퓨처엠", "포스코ICT": "포스코DX", "쌍용자동차": "KG모빌리티", "두산중공업": "두산에너빌리티",
           "LS산전": "LS일렉트릭", "한화케미칼": "한화솔루션", "LG상사": "LX인터내셔널", "기아자동차": "기아"}
RENAMED_KEY = {org_key(k): v for k, v in RENAMED.items()}


def renamed_to(org, idx):
    """표에 옛 이름이 없고 이름만 바뀐 회사면 지금 이름, 아니면 None."""
    k = org_key(org)
    return RENAMED_KEY.get(k) if k in RENAMED_KEY and not idx.get(k) else None


def resolve_org(org, idx):
    """DART 고유번호 표 이름이 정확히 같은 회사(상장사 하나면 그것, 아니면 한 곳뿐일 때만). 옛 이름은 지금 이름으로 한 번 더."""
    rows = idx.get(org_key(org)) or idx.get(org_key(renamed_to(org, idx) or "")) or []
    listed = {r[0] for r in rows if len(r) > 1 and r[1]}
    codes = listed or {r[0] for r in rows}
    return next(iter(codes)) if len(codes) == 1 else None


def roster_match(api, p):
    """다른 회사 명단에서 같은 사람 찾기 — (상태, 줄). 같은 이름·같은 출생년월(YYYYMM)일 때만 'confirmed'."""
    nk, bk = kx.name_key(p.get("name")), kx.birth_key(p.get("birth"))
    same = [x for x in api if kx.name_key(x.get("name")) == nk and x.get("reg") != "미등기"]
    if not same:
        return "absent", None
    full = [x for x in same if kx.birth_key(x.get("birth")) == bk]
    if full:
        return ("confirmed" if complete_identity(p) and complete_identity(full[0]) else "identity_incomplete"), full[0]
    if all(kx.birth_key(x.get("birth"))[:4] and kx.birth_key(x.get("birth"))[:4] != bk[:4] for x in same):
        return "namesake", same[0]
    return "birth_mismatch", same[0]


DIRECTOR_LABEL = {"confirmed": "명단 확인", "absent": "최근 명단에 없음", "namesake": "같은 이름 다른 출생연도(동명이인)", "identity_incomplete": "출생년월 불완전 — 확인 필요",
                  "birth_mismatch": "같은 이름·같은 해 다른 달 — 확인 필요",
                  "unresolved": "DART 고유번호 못 찾음(비상장·이름 다름 — 확인 불가)", "no_report": "최근 정기보고서 없음(확인 불가)",
                  "failed": "조회 실패(미확인)", "budget": "한 실행 조회 한도(다음 실행)", "filed": "명단 순환·출입처 명단에서 확인"}


def verify_directorships(people, key, *, now, table, old_people, get, sleep, budget):
    """사외·독립이사의 '다른 회사 이사·감사' 자리를 그 회사 최근 정기보고서 임원 현황으로 확인하고 3호 표시를 정한다.
    A: 같은 이름·출생년월이 다른 회사 2곳 이상 등기임원 명단에 있음. B: 확인 1곳 + 경력 칸 현직인데 확인 불가 회사로 2곳.
    명단에 없거나(퇴임 가능) 동명이인이면 세지 않는다. 각 회사 보고서 기준일이 달라 동시 재임 확정은 아니다."""
    stamp = now.isoformat(timespec="seconds")
    fresh_cut = (now - dt.timedelta(days=DIRECTOR_RECHECK_DAYS)).isoformat()
    stale_cut = (now - dt.timedelta(days=DIRECTOR_STALE_DAYS)).isoformat()
    idx, rosters, calls, limited = None, {}, [0], [False]
    year, report = ec.target_period(now)
    dy, base_report = kx.BASE[report]
    target = f"{year}{report}"

    def roster(code):
        if code in rosters:
            return rosters[code]
        res = None
        for y, r in ((year, report), (year + dy, base_report)):
            if calls[0] >= budget:
                limited[0] = True
                return ("budget", [], None, None, None)
            calls[0] += 1
            try:
                st, api, rcept = kx.api_roster(key, code, y, r, get=get, sleep=sleep)
            except (ec.TransientError, RuntimeError):
                res = ("failed", [], None, None, None)
                break
            if st == "ok":
                res = ("ok", api, rcept, kx.period_label(y, r), f"{y}{r}")
                break
        rosters[code] = res or ("no_report", [], None, None, None)
        return rosters[code]

    for rec in people:
        conc = rec.pop("_conc", None)
        if not conc:
            continue
        filed = conc["filed"]
        orgs = [o for o in conc["orgs"] if org_key(o["org"]) not in {org_key(f) for f in filed}]
        if len({org_key(o["org"]) for o in conc["orgs"]} | {org_key(f) for f in filed}) < 2:
            continue                                   # 많아야 1곳 — 3호(2곳 이상)가 될 수 없다
        prior = {d.get("orgKey"): d for d in (old_people.get(rec["id"]) or {}).get("directorChecks") or []}
        checks_ = [{"org": f, "orgKey": org_key(f), "status": "filed", "current": True} for f in filed]
        for o in orgs:
            k = org_key(o["org"])
            old = prior.get(k)
            current_season = old and (old.get("period") == target or old.get("status") == "unresolved")
            cut = fresh_cut if current_season else stale_cut
            # 옛 이름으로 '못 찾음'이 저장된 회사는 지금 이름으로 찾을 수 있으면 재사용 기간을 기다리지 않고 다시 본다(12-20)
            renamed_retry = False
            if old and old.get("status") == "unresolved" and k in RENAMED_KEY:
                if idx is None:
                    idx = org_index(table)
                renamed_retry = bool(renamed_to(o["org"], idx) and resolve_org(o["org"], idx))
            if old and not renamed_retry and old.get("status") in ("confirmed", "absent", "namesake", "identity_incomplete", "birth_mismatch", "unresolved", "no_report") \
                    and str(old.get("checkedAt", "")) >= cut:
                checks_.append({**old, "current": o["current"]})
                continue
            d = {"org": o["org"], "orgKey": k, "current": o["current"], "checkedAt": stamp}
            if idx is None:
                idx = org_index(table)
            code = resolve_org(o["org"], idx)
            if code and renamed_to(o["org"], idx):
                d["renamed"] = renamed_to(o["org"], idx)
            if not code:
                d["status"] = "unresolved"
            else:
                st, api, rcept, label, period = roster(code)
                d.update(code=code)
                if st != "ok":
                    d["status"] = st
                else:
                    m, row = roster_match(api, {"name": rec["name"], "birth": conc["birth"]})
                    d.update(status=m, report=label, period=period, url=f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}" if rcept else None)
                    if row:
                        d.update(ofcps=kx.norm_ofcps(row.get("ofcps")), reg=row.get("reg"), birth=kx.birth_key(row.get("birth")))
            checks_.append(d)
        rec["directorChecks"] = checks_
        confirmed = [d for d in checks_ if d["status"] in ("confirmed", "filed")]
        unverified = [d for d in checks_ if d["status"] in ("unresolved", "no_report", "failed", "budget") and d.get("current")]
        detail = " / ".join(f"{d['org']}{'(지금 ' + d['renamed'] + ')' if d.get('renamed') else ''}: {DIRECTOR_LABEL.get(d['status'], d['status'])}"
                            + (f"({d.get('reg') or d.get('ofcps') or ''}·{d['report']})" if d["status"] == "confirmed" and d.get("report") else "")
                            for d in checks_[:6])
        if len(confirmed) >= 2:
            rec["flags"].append({"kind": "법정 한도: 다른 회사 이사·감사 2곳 이상 가능", "tier": "A",
                                 "text": f"같은 이름·출생년월이 다른 회사 등기임원 명단에 {len(confirmed)}곳: {detail}"
                                         " — 상법 시행령 제34조⑤3호(해당 회사 외 2곳 이상 다른 회사 이사·감사 재임 결격). 각 명단은 그 회사 보고서 기준일 현재라 동시 재임·선임일은 각 회사 공시로 확인"})
        elif len(confirmed) + len(unverified) >= 2 and unverified:
            rec["flags"].append({"kind": "겸직 확인: 경력 칸 현직 이사·감사", "tier": "B",
                                 "text": f"다른 회사 명단 대조: {detail} — 명단으로 2곳 확인은 안 됨(확인 불가 회사 있음). 상법 시행령 제34조⑤3호 기준 확인"})
    return {"source": "겸직 명단 대조", "status": "partial" if limited[0] or any(v[0] == "failed" for v in rosters.values()) else "ok",
            "returned": calls[0], "companies": len(rosters), **({"error": "한 실행 조회 한도 — 남은 회사는 다음 실행"} if limited[0] else {})}


def run(key, *, now=None, previous=None, exec_doc=None, market_doc=None, get=None, news=None, sleep=time.sleep, registry=None, table=None,
        news_budget=None, article_fetch=ae.fetch_article, article_budget=30, web_get=None):
    if get is None:
        import requests
        get = requests.get
    if news is None:
        import scoop_screen
        news = scoop_screen.naver
    now = now or dt.datetime.now(KST)
    stamp = now.isoformat(timespec="seconds")
    prev = previous if isinstance(previous, dict) and previous.get("schema") == SCHEMA else {}
    old_people = {p["id"]: p for p in prev.get("people") or [] if isinstance(p, dict) and p.get("id")}
    old_events = {e["id"]: e for e in prev.get("events") or [] if isinstance(e, dict) and e.get("id")}
    year, report = ec.target_period(now)
    dy, base_report = kx.BASE[report]
    names = [n for n, _, _ in kx.BEATS]
    codes, missing = gw.resolve_codes(names, registry, table)
    codes.pop("_spellings", None)
    rosters = (exec_doc or {}).get("rosters") or {}
    midx = market_index(market_doc)
    covered = sum(1 for c in ((market_doc or {}).get("companies") or {}).values() if c.get("p"))
    beat_keys = {n: {kx.person_key(p) for p in kx.unpack(v.get("people") or []) if p.get("reg") != "미등기"} for n, v in rosters.items()}
    checks, people = [], []
    budget = [news_budget if news_budget is not None else NEWS_BUDGET]
    news_fail = queried = 0
    fail_why = {}
    reviewer = ae.Reviewer(article_fetch, article_budget, priority=[body_url(h) for p in old_people.values() for h in p.get("news", []) if (h.get("bodyReview") or {}).get("status") == "budget_exhausted"])
    article_counts, article_hosts = {}, {}
    for name in names:
        code = codes.get(name)
        short = kx.SHORT.get(name, name)
        if not code:
            checks.append({"source": short, "status": "failed", "error": "DART 고유번호 못 찾음"})
            continue
        try:
            st, api, rcept = kx.api_roster(key, code, year, report, get=get, sleep=sleep)
            y, r = year, report
            if st != "ok":
                st, api, rcept = kx.api_roster(key, code, year + dy, base_report, get=get, sleep=sleep)
                y, r = year + dy, base_report
            if st != "ok":
                checks.append({"source": short, "status": "no_data", "note": "최근 보고서 없음"})
                continue
        except (ec.TransientError, RuntimeError) as e:
            checks.append({"source": short, "status": "failed", "error": str(e)[:80]})
            continue
        as_of = dt.date(y, int(kx.AS_OF[r][:2]), int(kx.AS_OF[r][3:]))
        group = kx.GROUP.get(name)
        own = [a for a in kx.RIVALS.get(group, []) if len(a) >= 2] or [short]
        # 미등기 사장급(임원 명단 감시가 원문에서 읽은 것) — 기사 점검만
        tops = [p for p in kx.unpack((rosters.get(name) or {}).get("people") or [])
                if p.get("reg") == "미등기" and TOP.search(kx.norm_ofcps(p.get("ofcps")))]
        url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}"
        for p in [x for x in api if x["reg"] != "미등기"] + tops:
            pid = person_id(name, p)
            rec = {"id": pid, "company": short, "dartName": name, "name": p["name"], "birth": kx.birth_key(p["birth"])[:4],
                   "ofcps": kx.norm_ofcps(p["ofcps"]), "reg": p["reg"], "period": p.get("period", ""), "career": (p.get("career") or "")[:300],
                   "report": kx.period_label(y, r), "url": url, "flags": []}
            outside = bool(OUTSIDE.search(p["reg"] + p["ofcps"]))
            if outside:
                months = tenure_months(p.get("period"), as_of)
                if months and months > 72:
                    rec["flags"].append({"kind": "법정 한도: 재직 6년 초과 가능", "tier": "A",
                                         "text": f"재직기간 칸 「{p.get('period')}」 → {months // 12}년 {months % 12}개월({kx.period_label(y, r)} 기준) — 상법 시행령 제34조⑤7호(같은 회사 6년 초과 결격). 연임 경위·계산 기준은 회사 확인"})
                others = sorted(kx.SHORT.get(o, o) for o, ks in beat_keys.items() if complete_identity(p) and o != name and kx.person_key(p) in ks)
                h = hashlib.sha256(kx.person_key(p).encode()).hexdigest()[:8]
                listed = sorted({n_ for n_, _ in midx.get(h, [])} - {short, name} - set(others)) if complete_identity(p) else []
                # 공시 명단(출입처 명단·상장사 명단 순환)으로 이미 확인된 다른 회사 + 경력 칸 이사·감사 회사 → 아래 verify_directorships가 그 회사 명단을 직접 열어 3호를 정한다
                rec["_conc"] = {"filed": others + listed, "orgs": director_orgs(p.get("career"), own), "birth": p.get("birth")}
                aff = affiliate_recent(p.get("career"), own, as_of)
                if aff:
                    rec["flags"].append({"kind": "독립성: 같은 그룹 최근 근무 가능", "tier": "B",
                                         "text": f"경력 「{' / '.join(aff[:2])}」 — 상법 시행령 제34조⑤1호(계열회사 상무 종사자·최근 3년 내 종사자 결격). 근무 기간·직무는 확인"})
            # 과거 논란 기사
            old = old_people.get(pid) or {}
            _internal = not (outside or re.search(r"기타\s*비상무", p["reg"] + p["ofcps"]))
            _latin = re.match(r"[A-Za-z]{2,}", short)
            rec["internal_skip"] = ([short, short[:3]] + own + ([_latin.group(0)] if _latin else [])) if _internal else ()
            due = REFRESH or old.get("newsStatus") not in ("ok", "cached") or not old.get("newsAt") or old["newsAt"] < (now - dt.timedelta(days=RECHECK_DAYS)).isoformat()
            if due and budget[0] > 0:
                anchors_ = [short, name]      # 이름은 기준어가 아니다(동명이인 — 11-05: KG모빌리티 사외이사 ↔ 다른 박순애 기사)
                internal = not (outside or re.search(r"기타\s*비상무", p["reg"] + p["ofcps"]))
                latin = re.match(r"[A-Za-z]{2,}", short)
                # 제목이 잘린 회사 이름('송명준 HD현대...', '…치닫는 HL...')도 자기 회사 기사로 본다
                skip = ([short, short[:3]] + own + ([latin.group(0)] if latin else [])) if internal else ()
                queries = [(f"{p['name']} {short}", anchors_, skip)]
                org = main_org(p.get("career"), own) if not internal else None
                if org:
                    queries.append((f"{p['name']} {org}", [org], ()))
                hits, failed, completed, broke = [], False, 0, False
                queried += 1
                for q, anchors, skip_t in queries:
                    if budget[0] <= 0:
                        failed = True   # 12-19: 한도에서 끊긴 사람은 실패가 아니라 대기(다음 실행 다시) — news_fail에 세지 않는다
                        break
                    budget[0] -= 1
                    for attempt in (0, 1):
                        try:
                            res = news(q)
                        except Exception as e:
                            res = {"status": "failed", "error": type(e).__name__, "items": []}
                        sleep(PAUSE)
                        if res.get("status") == "ok" or attempt or res.get("status") == "not_configured" or budget[0] <= 0:
                            break
                        budget[0] -= 1
                        sleep(RETRY_PAUSE)
                    if res.get("status") != "ok":
                        failed = broke = True
                        why = str(res.get("error") or res.get("status") or "실패")[:40]
                        fail_why[why] = fail_why.get(why, 0) + 1
                        continue
                    completed += 1
                    hits += news_hits(res.get("items") or [], p["name"], anchors, skip_in_title=skip_t)
                rec["newsStatus"] = "partial" if failed and completed else "failed" if failed else "ok"
                rec["newsAttemptedAt"] = stamp
                rec["newsQueriesCompleted"] = completed
                rec["newsQueriesExpected"] = len(queries)
                if failed:
                    news_fail += 1 if broke else 0
                    rec["news"], rec["newsAt"] = hits or old.get("news") or [], old.get("newsAt")
                else:
                    seen = set()
                    rec["news"] = [h for h in hits if not (h["url"] in seen or seen.add(h["url"]))][:3]
                    rec["newsAt"] = stamp
            else:
                rec["news"], rec["newsAt"] = old.get("news") or [], old.get("newsAt")
                rec["newsStatus"] = "budget_exhausted" if due else "cached"
            rec["news"] = [h for h in rec.get("news") or [] if keep_title(h.get("title", ""), p["name"], rec.get("internal_skip") or ())]
            rec.pop("internal_skip", None)
            anchors = [short, name]
            former = main_org(p.get("career"), own) if not _internal else None
            if former:
                anchors.append(former)
            reviewed = []
            for hit in rec["news"]:
                h = dict(hit)  # Do not mutate the prior stored document.
                prior = next((v.get("bodyReview") for v in old.get("news", []) if v.get("url") == h.get("url")), None) or {}
                valid = prior.get("version") == ae.VERSION and prior.get("contextKey") == ae.context_key(p["name"], anchors) and prior.get("checkedAt", "") >= (now - dt.timedelta(days=1)).isoformat()
                # 본문을 읽고 내린 판정만 하루 재사용 — 못 읽은 것(목록 밖·실패·한도)은 다음 실행에 다시 읽는다
                if valid and prior.get("status") in REUSABLE_BODY and not REFRESH:
                    h["bodyReview"] = prior
                else:
                    h["bodyReview"] = reviewer.review(body_url(h), p["name"], anchors,
                                                       re.compile(STRONG.pattern + "|" + WEAK.pattern), stamp)
                state = h["bodyReview"]["status"]
                article_counts[state] = article_counts.get(state, 0) + 1
                if state in ("body_missing", "unsupported_content", "unsupported_source", "http_error", "fetch_failed", "too_large"):
                    host = (urlsplit(str(body_url(h) or "")).hostname or "?").removeprefix("www.")
                    article_hosts[f"{state}:{host}"] = article_hosts.get(f"{state}:{host}", 0) + 1    # 파서를 더할 언론사(이름·제목 없이 호스트만)
                reviewed.append(h)
            rec["news"] = reviewed
            linked = [h for h in reviewed if h["bodyReview"]["status"] == "context_linked"]
            mentioned = [h for h in reviewed if h["bodyReview"]["status"] == "context_mentioned"]
            # 본문 언급(C): 표시·알림 없이 목록에만(근거 문장과 함께) — 11-05 기자 승인
            rec["bodyStatus"] = "linked" if linked else "mentioned" if mentioned else "unconfirmed" if reviewed else "no_candidates"
            if linked and rec["newsStatus"] in ("ok", "cached"):
                rec["flags"].append({"kind": "과거 논란 기사", "tier": "B", "evidenceVersion": ae.VERSION,
                                     "text": " / ".join(f"「{h['title']}」({h.get('date') or '날짜 미상'}, '{h['word']}')" for h in linked[:2])
                                             + " — 본문 인물·소속·사건 문맥 연결, 동일 인물·사실관계와 후속 처분은 기자 확인(기보도·단독 아님)"})
            # 공식 제재 대조용: 경력 칸의 다른 회사 최고 경영 자리(같은 그룹 빼고)
            rec["_birth"] = p.get("birth")                 # 재임 확인(다른 회사 사업보고서 명단)용 출생년월 — 저장 안 함
            rec["_roles"] = [x for x in osn.top_roles(p.get("career"), segs, now=now)
                             if not any(kx.mentions(x["org"], a) or osn.org_keys(a) & osn.org_keys(x["org"]) for a in own + [short, name])]
            people.append(rec)
        checks.append({"source": short, "status": "ok", "returned": len([x for x in api if x["reg"] != "미등기"]), "tops": len(tops), "report": kx.period_label(y, r)})
    cands = candidate_people(market_doc, now, people, beat_keys, midx)
    old_all = {**old_people, **{c["id"]: c for c in prev.get("candidates") or [] if isinstance(c, dict) and c.get("id")}}
    conc = verify_directorships(people + cands, key, now=now, table=table, old_people=old_all, get=get, sleep=sleep, budget=DIRECTOR_BUDGET)
    # 공식 제재 기록(금감원·개인정보위): web_get이 없으면(시험) 앞 상태만 쓴다
    sanctions = dict(prev.get("sanctions") or {})
    if web_get is not None:
        sanctions["fss"], c1 = osn.refresh_fss(sanctions.get("fss"), get=web_get, now=now, pause=sleep)
        sanctions["pipc"], c2 = osn.refresh_pipc(sanctions.get("pipc"), get=web_get, now=now, pause=sleep)
        if osn.FTC_CASE_OFF:   # 12-18: case.ftc.go.kr 끔(robots.txt) — 받은 목록만 대조에 쓴다
            c3 = {"source": "공정위 의결서 목록", "status": "off", "note": "끔(12-18 기자 결정 — robots.txt가 막는 원천, 이미 받은 목록만 대조)",
                  "rows": len((sanctions.get("ftc") or {}).get("rows") or [])}
        else:
            sanctions["ftc"], c3 = osn.refresh_ftc(sanctions.get("ftc"), get=web_get, now=now, pause=sleep)
        sanctions["pipcd"], c4 = osn.refresh_pipc_decisions(sanctions.get("pipcd"), get=web_get, now=now, pause=sleep)
        checks += [c1, c2, c3, c4]
    checks.append(link_sanctions(people + cands, sanctions, web_get=web_get, budget=SANCTION_DETAIL_BUDGET, key=key, get=get, sleep=sleep,
                                 table=table, now=now, old_people=old_all))
    label_candidate_flags(cands)
    checks.append({"source": "주총 이사 후보", "status": "ok" if market_doc else "no_data", "returned": len(cands)})
    if not table and conc["returned"] == 0 and any(d.get("status") == "unresolved" for p in people for d in p.get("directorChecks") or []):
        conc.update(status="partial", error="DART 고유번호 표 없음 — 다른 회사 명단 미확인")
    checks.append({**conc, "coveredMarket": covered})
    if news_fail:
        why = " · ".join(f"{k} {v}" for k, v in sorted(fail_why.items(), key=lambda kv: (-kv[1], kv[0]))[:3])
        checks.append({"source": "네이버 뉴스", "status": "partial",
                       "error": f"검색 실패 {news_fail}명(한 번 더 시도 뒤{' — ' + why if why else ''} · 다음 실행 다시)"})
    if budget[0] <= 0:
        # 12-19: 한도는 설계된 대기다 — error를 달면 화면이 '일부 실패(네이버 뉴스 — 이번 실행 처음 실패)'로 셌다(digest.mjs waiting은 error 없는 partial+pending)
        left = sum(1 for p in people if p.get("newsStatus") not in ("ok", "cached"))
        checks.append({"source": "네이버 뉴스", "status": "partial" if left else "ok", "pending": left, "pendingWhat": "검색", "pendingUnit": "명",
                       "pendingWhy": "한 실행 검색 한도, 남은 사람은 다음 실행에서 이어 검색"})
    if article_counts:
        # 본문을 읽고 내린 판정(연결·언급·미연결·처분 문맥)은 실패가 아니다 — 못 읽은 것만 '미확인'
        unresolved = sum(v for k, v in article_counts.items() if k not in REUSABLE_BODY)
        unread = {k: v for k, v in article_counts.items() if k not in REUSABLE_BODY and v}
        why = (" · ".join(f"{BODY_WHY.get(k, k)} {v}" for k, v in sorted(unread.items(), key=lambda kv: (-kv[1], kv[0])))
               + " — 제목만 대조, 다음 실행에서 다시") if set(unread) - {"budget_exhausted"} else None
        checks.append({"source": "기사 본문", "status": "partial" if unresolved else "ok",
                       "returned": article_counts.get("context_linked", 0), "outcomes": article_counts,
                       "pending": unresolved, **({"pendingWhy": why} if why else {}), "note": "본문 문맥 연결은 동일 인물·비위 사실 확정이 아님",
                       **({"hosts": dict(sorted(article_hosts.items(), key=lambda kv: -kv[1])[:20])} if article_hosts else {})})
    events = {k: dict(v) for k, v in old_events.items()}
    fresh = 0
    first = not prev      # 첫 실행은 지금 표시 전부가 '새로' 생긴다 — 오늘의 레이더엔 올리지 않고(기준선) kr_signals 목록으로 본다
    # 같은 사람·같은 종류 표시는 한 항목으로 고쳐 쓴다(11-05 실제: 공정위 원문 요약이 붙어 표시 글이 바뀌자 예전 항목은 '과거 기록',
    # 새 항목은 [신규]로 다시 올라왔다). 등급이 A로 오를 때만 새로 알린다.
    by_kind = {}
    for k_, e_ in events.items():
        by_kind.setdefault((e_.get("personId"), e_.get("kind")), k_)
    for p in people + cands:
        for f in p["flags"]:
            eid = "execc:" + hashlib.sha256(f"{p['id']}|{f['kind']}|{f['text'][:60]}".encode()).hexdigest()[:16]
            if eid not in events and (p["id"], f["kind"]) in by_kind:
                eid = by_kind[(p["id"], f["kind"])]
            if eid in events:
                e_ = events[eid]
                up = f["tier"] == "A" and e_.get("tier") != "A"
                e_.update(tier=f["tier"], flags=[f], kind=f["kind"],
                          text=(f"{p['company']} {p['name']} — {f['text']}" if f["kind"] == "과거 논란 기사" else
                                f"{p['company']} {p['ofcps']}({p['reg']}) {p['name']}{' ' + p['birth'] + '년생' if p['birth'] else ''} — {f['kind']}: {f['text']}"))
                if up:
                    e_["detectedAt"] = stamp
                    e_.pop("baseline", None)
                    fresh += 1
                continue
            fresh += 0 if p.get("past") else 1
            events[eid] = {"id": eid, "personId": p["id"], "tier": f["tier"], "kind": f["kind"], "company": p["company"], "detectedAt": stamp, "url": p["url"],
                           **({"baseline": True} if first or p.get("past") else {}),   # 지난 소집공고 후보는 기준선(목록에만)
                           "person": {"name": p["name"], "birth": p["birth"], "ofcps": p["ofcps"], "reg": p["reg"]}, "flags": [f],
                           "text": f"{p['company']} {p['ofcps']}({p['reg']}) {p['name']}{' ' + p['birth'] + '년생' if p['birth'] else ''} — {f['kind']}: {f['text']}"}
    reconcile_events(events, people + cands, checks, stamp)
    keep = (now - dt.timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    ev = sorted((e for e in events.values() if str(e.get("detectedAt", "")) >= keep),
                key=lambda e: (e.get("detectedAt", ""), {"A": 0, "B": 1}.get(e.get("tier"), 2)), reverse=True)
    ok = sum(1 for c in checks if c["status"] in ("ok", "no_data"))
    status = "complete" if ok == len(checks) else "failed" if not any(c["status"] in ("ok", "no_data") for c in checks) else "partial"
    flagged = [p for p in people if p["flags"]]
    return {
        "schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": checks, "people": people, "events": ev, "sanctions": sanctions,
        "candidates": cands,
        "counts": {"people": len(people), "outside": sum(1 for p in people if OUTSIDE.search(p["reg"] + p["ofcps"])), "flagged": len(flagged),
                   "A": sum(1 for p in flagged if any(f["tier"] == "A" for f in p["flags"])), "newEvents": fresh,
                   "activeEvents": sum(e.get("reviewStatus") == "active" for e in ev),
                   "inactiveEvents": sum(e.get("reviewStatus") == "inactive" for e in ev),
                   "unconfirmedEvents": sum(e.get("reviewStatus") == "unconfirmed" for e in ev),
                   "newsChecked": queried, "articleReview": article_counts,
                   "candidates": len(cands), "candidatesFlagged": sum(1 for c in cands if c["flags"])},
        "unresolvedCompanies": missing,
        "rules": [
            "출입처 최근 정기보고서 등기임원(임원 현황)과 미등기 사장급을 한 사람씩 본다. 표시는 확인할 단서지 판정이 아니다.",
            "독립(사외)이사 법정 결격 가능 — 상법 시행령 제34조⑤: 7호 같은 회사 6년 초과(재직기간 칸이 기간이거나 6년 넘은 시작일일 때만), 3호 해당 회사 외 2곳 이상 다른 회사 이사·감사(경력 칸에 이사·감사로 적힌 회사의 최근 정기보고서 임원 현황을 직접 열어 같은 이름·출생년월이 2곳 이상이면 A — 각 명단은 그 회사 보고서 기준일 현재라 동시 재임 확정 아님. 확인 1곳 + 경력 칸 현직인데 명단을 못 여는 회사(비상장 등)로 2곳이면 B '겸직 확인'. 같은 회사는 한 번만 센다. 명단에 없거나 동명이인이면 세지 않는다), 1호 계열회사 최근 3년 내 상무 종사(경력 칸 같은 그룹 + 직함 + 연도).",
            "과거 논란 기사: 네이버 뉴스 '이름 + 회사'(사외·기타비상무이사는 '이름 + 경력의 주된 기관'도)에서 제목에 비위·사고·제재 낱말이 있는 기사. 사내 임원(사내이사·미등기 사장급)은 제목에 지금 회사 이름이 있는 기사(회사 사고·담합 등 — 이미 보도된 회사 기사)를 뺀다. 첫 실행 표시는 기준선(오늘의 레이더엔 안 올림). 기사 제목에 그 사람 이름이 있는 것만. 제목 낱말은 본문 확인 대상 선정에만 사용. 본문 인물·소속·사건 연결을 읽었어도 B 확인 단서이며 동일 인물·혐의·비위 확정이 아니다. 본문 실패·불명확·무죄 등 후속 처분 문맥은 미확인으로 보존하고 알림에서 제외한다.",
            "혐의·비위를 단정하지 않는다. 기사 제목은 그대로 옮기고, 결격 여부·사실관계는 회사·당사자 확인. 조회 실패는 0건이 아니라 미확인.",
            "주총 이사 후보(출입처 소집공고, 최근 120일): 선임 전에 같은 점검 — 사외·독립이사 후보는 3호(선임되면 다른 회사 이사·감사 2곳 이상)·재선임 7호(지금 재직기간 6년 넘음 A, 새 임기 안에 넘길 수 있음 B), 모든 후보는 공식 제재(과거 경영 회사). 후보는 아직 이사가 아니다.",
        ],
    }


def annotate(doc):
    """격리 검증(공개 로그): 건수만 — 11-22까지는 표시된 사람의 회사·직위·가린 이름·제재 내용 문장을 찍어 누구인지 알 수 있었다."""
    # 12-19: 한도 대기(error 없는 partial+pending)를 '실패'에 섞어 찍어 push 실행(--news-budget 40)이 늘 '네이버 뉴스(partial)' 실패로 읽혔다
    wait = [c for c in doc["checks"] if c["status"] == "partial" and c.get("pending") and not c.get("error")]
    bad = [c for c in doc["checks"] if c["status"] not in ("ok", "no_data") and c not in wait]
    print(f"::notice title=kr-exec-check-summary::{json.dumps(doc['counts'], ensure_ascii=False)} · 실패 "
          + ", ".join(f"{c['source']}({c.get('error', c['status'])})" for c in bad)
          + ("" if not wait else " · 대기 " + ", ".join(f"{c['source']} {c['pending']}{c.get('pendingUnit', '')}" for c in wait)))
    by = {}
    for p in doc["people"]:
        for f in p["flags"]:
            k = f"{f['tier']} {f['kind']}"
            by[k] = by.get(k, 0) + 1
    print(f"::notice title=kr-exec-check-flags::표시 {sum(by.values())}건" + (" — " + ", ".join(f"{k} {n}" for k, n in sorted(by.items())) if by else ""))


def requests_get():
    """공식 제재 원천용 — 세션(쿠키) 유지: 개인정보위 첨부는 글을 연 세션이라야 내려받힌다(탐침 181)."""
    import requests
    return requests.Session().get


def main():
    global NEWS_BUDGET
    ap = argparse.ArgumentParser(description="문제 임원 점검")
    ap.add_argument("--annotate-only", action="store_true")
    ap.add_argument("--news-budget", type=int)
    ap.add_argument("--article-budget", type=int, default=30)
    ap.add_argument("--refresh-news", action="store_true")
    a = ap.parse_args()
    global REFRESH
    REFRESH = a.refresh_news
    NEWS_BUDGET = a.news_budget if a.news_budget is not None else NEWS_BUDGET
    key = os.environ.get("DART_API_KEY", "").strip()
    if not key:
        sys.exit("DART_API_KEY 없음 — 이전 결과 유지")
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    import private_store
    previous = exec_doc = market_doc = None
    if token:
        for feed in ("kr-exec-check", "kr-exec", "kr-exec-market"):
            try:
                got = private_store.get(feed, token)
            except private_store.StoreError as e:
                print(f"::warning title=kr-exec-check-state::{feed} 조회 실패({e})")
                got = None
            if feed == "kr-exec-check":
                previous = got
            elif feed == "kr-exec":
                exec_doc = got
            else:
                market_doc = got
    registry = json.loads((ROOT / "dart_corp_codes.json").read_text(encoding="utf-8"))
    try:
        import dart_watch
        table = dart_watch.load_corp_codes(key)
    except SystemExit:
        table = None
    doc = run(key, previous=None if a.annotate_only else previous, exec_doc=exec_doc, market_doc=market_doc, registry=registry, table=table,
              news_budget=NEWS_BUDGET, article_budget=a.article_budget, web_get=requests_get())
    if a.annotate_only:
        annotate(doc)
        return
    c = doc["counts"]
    print(f"::notice title=kr-exec-check::점검 {c['people']}명(사외·독립 {c['outside']}) · 표시 {c['flagged']}명(A {c['A']}) · 새 항목 {c['newEvents']} · 기사 점검 {c['newsChecked']}명")
    print(f"::notice title=kr-exec-check-review::현재 근거 {c['activeEvents']} · 과거 기록 {c['inactiveEvents']} · 재확인 필요 {c['unconfirmedEvents']}")
    print(f"::notice title=kr-exec-check-articles::{json.dumps(c['articleReview'], ensure_ascii=False)}")
    for k in doc["checks"]:
        if k.get("source") == "기사 본문" and k.get("hosts"):
            print(f"::notice title=kr-exec-check-article-hosts::{json.dumps(k['hosts'], ensure_ascii=False)}")
        if k.get("source") in ("금감원 제재내용공개", "개인정보위 결과의 공표", "개인정보위 위원회 결정문", "공정위 의결서 목록", "공식 제재 대조"):
            print(f"::notice title=kr-exec-check-sanctions::{k['source']} · {k.get('status')} · " + json.dumps({x: k[x] for x in ("pages", "new", "rows", "backfillDone", "audit", "auditedYears", "auditAdded", "posts", "read", "decisions", "queued", "outcomes", "matched", "detailsFetched", "records", "tenureCalls", "ftcDetails", "ftcDetailOutcomes", "error") if x in k}, ensure_ascii=False))
        if k.get("source") == "겸직 명단 대조":
            print(f"::notice title=kr-exec-check-boards::조회 {k.get('returned')}회 · 회사 {k.get('companies')}곳 · {k.get('status')}{' · ' + k['error'] if k.get('error') else ''}")
    if not token:
        print("::warning title=kr-exec-check-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        sys.exit("임원 현황 조회 전체 실패 — 이전 결과 유지(0건 아님)")
    size = len(json.dumps(doc, ensure_ascii=False).encode())
    print(f"::notice title=kr-exec-check-size::저장 문서 {size // 1024}KB(한도 2MB)")
    if size > 1_900_000:                       # 저장 한도 근처면 공식 제재 목록 원본(대조 결과는 사람 칸에 이미 있음)은 앞 상태 대신 줄인다
        for k_ in ("ftc", "fss"):
            st_ = (doc.get("sanctions") or {}).get(k_) or {}
            if st_.get("rows"):
                keep_ = sorted(st_["rows"].values(), key=lambda r: r.get("date") or r.get("d") or "", reverse=True)[:1500]
                st_["rows"] = {r["id"]: r for r in keep_}
                st_["trimmed"] = True               # 채우기를 다시 돌리지 않는다(되풀이 방지) — 별도 저장소로 옮길 때까지 최근 것만
        print("::warning title=kr-exec-check-size::한도 근처라 제재 목록을 최근 1,500줄씩으로 줄임")
    status = private_store.put('kr-exec-check', doc, token)
    print(f"::notice title=kr-exec-check-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit("기자 전용 저장소 갱신 실패 — 운영 반영 미완료")


if __name__ == "__main__":
    main()
