"""출입처 유럽 법인 공식 등기·본사 뉴스룸 RSS 탐침 — GitHub 실행에서 닿는지·응답 꼴 첫 확인(저장 안 함).

12-10 1차: 체코 ARES(재무부 공공 등기 VR)·슬로바키아 RPO(통계청 법인 등기) — 꼴 확인 뒤 leadership_watch.py 등기 감시로 들어감.
12-11 2차(기자 승인 '전부 업데이트'):
- 체코 ARES: 두산스코다파워(두산에너빌리티 체코 자회사, 프라하 상장 a.s. — 이사회·감사회) 꼴.
- 슬로바키아: 현대제철 슬로바키아 RPO 등기 이사(konateľ) 7명이 지금도 유효한지 — 법원 상업 등기(ORSR) 현재 발췌의 등기 이사 수·선임 연도와 맞춰 본다.
- 폴란드 KRS(법무부 공개 API, 키 없음): HL만도 폴란드·LS EV 폴란드(LS전선) 현재 발췌·전체 발췌 꼴. 이 API는 사람 이름을 가린다(첫 글자만)고 알려져 있다 — 가림 여부를 센다.
- 헝가리(법무부 무료 회사 정보 e-cegjegyzek): 한국타이어 헝가리 법인(07-09-012055) 저장 발췌 화면이 GET으로 열리는지(보안 문자·세션 요구 여부).
- 본사 뉴스룸 RSS(BMW 그룹 프레스클럽·GM 미디어·르노그룹 미디어): 열리는지, 항목 수·최근 날짜·'한국' 언급·인사 낱말 건수.

12-17 3차(--sitemaps-only): 본사 뉴스룸 사이트맵 — 르노그룹·GM·메르세데스-벤츠 그룹·폭스바겐 그룹·아우디·혼다·현대차/기아 미국 뉴스룸이
  robots.txt에 사이트맵을 밝히는지, 사이트맵 꼴(색인/주소 목록)·주소 수·최근 14일 수·주소 앞부분 분포·가장 새 날짜. RSS가 막히거나 HTML이던
  곳(GM 옛 미디어·르노그룹)을 BMW처럼 사이트맵으로 읽을 수 있는지 보는 것. 글 본문은 열지 않는다.

- 호스트마다 robots.txt를 한 번 읽고 주소마다 허용을 본다. 막히면 그 주소는 부르지 않는다. GET만(양식 제출·로그인·보안 문자 없음).
- 공개 로그: HTTP 상태·크기·걸린 시간·JSON 꼴(열쇠 이름·형)·기관/직책 이름·건수·날짜 분포만 — 사람 이름·주소·생일·기사 제목은 찍지 않는다.
"""
from __future__ import annotations

import collections
import datetime as dt
import email.utils
import gzip
import hashlib
import os
import html as html_lib
import re
import sys
import time
import urllib.parse
import urllib.robotparser
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import robots_rfc

UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; official company register / newsroom feed reachability probe)",
      "Accept": "application/json, application/rss+xml, application/xml, text/html;q=0.8"}
TIMEOUT = 90
PAUSE = 3.0
ARES = "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty-vr/{ico}"
RPO_SEARCH = "https://api.statistics.sk/rpo/v1/search?identifier={ico}"
RPO_ENTITY = "https://api.statistics.sk/rpo/v1/entity/{id}?showHistoricalData=true&showOrganizationUnits=false"
ORSR_SEARCH = "https://www.orsr.sk/hladaj_ico.asp?ICO={ico}&SID=0"
ORSR_BASE = "https://www.orsr.sk/"
KRS_CURRENT = "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/{krs}?rejestr=P&format=json"
KRS_FULL = "https://api-krs.ms.gov.pl/api/krs/OdpisPelny/{krs}?rejestr=P&format=json"
HU_EXTRACT = "https://www.e-cegjegyzek.hu/?cegadatlap/{cg}/TaroltCegkivonat"
# (표시 이름, 번호) — 번호는 공개 자료로 확인(12-11): 체코 IČO는 회사 연례 보고서, 폴란드 KRS는 법원 공고(MSiG)·LEI 등록, 헝가리 회사 등록번호는 회사 정보 사이트 여럿이 같은 값
CZ = [("두산스코다파워(Doosan Škoda Power)", "49193864")]
SK = [("현대제철 슬로바키아", "31343414")]
PL = [("HL만도 폴란드(HL Mando Corporation Poland)", "0000388973", True), ("LS EV 폴란드(LS전선)", "0000702704", False),
      # 12-17: 현대차·기아 폴란드 판매법인 — KRS 번호는 회사 공식 사이트(개인정보 처리방침·법적 고지)에 적힌 번호
      ("현대차 폴란드 판매법인(Hyundai Motor Poland)", "0000067315", False), ("기아 폴란드 판매법인(Kia Polska)", "0000018778", False)]
HU = [("한국타이어 헝가리(Hankook Tire Magyarország)", "0709012055")]
FEEDS = [("BMW 그룹 프레스클럽 글로벌", "https://www.press.bmwgroup.com/global/rss"),
         ("BMW 그룹 프레스클럽 아시아", "https://www.press.bmwgroup.com/asia/rss"),
         ("BMW 그룹 프레스클럽 코리아", "https://www.press.bmwgroup.com/korea/rss"),
         ("GM 미디어(옛 뉴스룸)", "https://media.gm.com/content/media/us/en/gm/home/jcr:content/righttabsocialmedia/rss.newsrss.html"),
         ("르노그룹 미디어", "https://media.renaultgroup.com/feed/"),
         ("르노그룹 미디어(영문)", "https://en.media.renaultgroup.com/feed/")]
# 값을 찍어도 되는 칸(기관·직책 이름 — 사람 이름 칸이 아님): 이 열쇠의 문자열 값, 또는 ROLE_PARENTS 아래 ROLE_CHILD 열쇠의 값
SHOW_VALUES = {"nazevOrganu", "typOrganu", "nazevAngazma", "typAngazma", "funkcjaWOrganie", "nazwaOrganu"}
ROLE_PARENTS = {"funkce", "stakeholderType", "type", "organ", "typAngazma"}
ROLE_CHILD = {"nazev", "value", "code", "codelistCode", "kod"}
PERSONAL = {"fyzickaOsoba", "adresa", "sidlo", "personName", "address", "physicalAddress", "deliveryAddress", "jmeno", "prijmeni",
            "nazwisko", "imiona", "identyfikator", "adres", "siedzibaIAdres", "pesel", "obywatelstwo"}
KOREA = re.compile(r"\bkorea|\bkorean|\bseoul\b|corée|coréen|südkorea|코리아|한국", re.I)
PEOPLE = re.compile(r"appoint|\bnamed\b|\bnames\b|nominat|succeed|successor|takes over|personnel|management change|leadership change|"
                    r"executive change|new (?:ceo|president|head|managing director|chief)|ernannt|personalie|neue[rn]? (?:chef|leiter|vorstand)|"
                    r"übernimmt|nommé|nomination|인사|선임|임명|부임|대표이사|사장", re.I)
MASK = re.compile(r"^[^\W\d_]\*+$")


# 감시(leadership_watch.AGENTS)와 같은 이름들 — 12-17: 르노그룹 미디어는 탐침에선 '허용'이었는데 감시는 AI 수집기 이름 묶음에서 막혔다
AGENTS = (UA_NAME, "claudebot", "anthropic-ai", "claude-web", "claude-user", "claude-searchbot")


def robots_ok(text, path):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return all(rp.can_fetch(a, path) for a in AGENTS) and rp.can_fetch("*", path)


def robots_why(text, path):
    """막힌 까닭 — [(막힌 이름들, 그 이름에 걸린 그룹의 User-agent들, 막는 규칙)]. 12-17: 외신 RSS 탐침이 '허용 False'만 내서
    모든 수집기를 막는지(*), AI 수집기 이름만 막는지 가를 수 없었다. 판단은 can_fetch와 같은 그룹·같은 규칙을 찾는다 —
    파이썬 3.13 뒤 robotparser(RFC 9309: 그룹 합치기·가장 긴 규칙)와 그 전(파일 순서로 처음 맞는 규칙) 모두."""
    if not isinstance(text, str):
        return []
    rpmod = urllib.robotparser
    rp = rpmod.RobotFileParser()
    rp.parse(text.splitlines())
    if hasattr(rpmod, "normalize_uri"):
        target = rpmod.normalize_uri(urllib.parse.urlunsplit(("", "", *urllib.parse.urlsplit(path)[2:]))) or "/"
    else:
        parsed = urllib.parse.urlparse(urllib.parse.unquote(path))
        target = urllib.parse.quote(urllib.parse.urlunparse(("", "", parsed.path, parsed.params, parsed.query, parsed.fragment))) or "/"
    new_api = hasattr(rp, "_find_entry")
    found = {}
    for agent in (*AGENTS, "*"):
        if rp.can_fetch(agent, path):
            continue
        entry = rp._find_entry(agent) if new_api else (next((e for e in rp.entries if e.applies_to(agent)), None) or rp.default_entry)
        if entry is None:
            rule, groups = "전체 막음(robots.txt 응답 401·403 등)", ()
        else:
            deciding, best = None, -1
            for line in entry.rulelines:
                m = line.applies_to(target)
                if not m:
                    continue
                if not new_api:                    # 옛 robotparser: 파일 순서로 처음 맞는 규칙
                    deciding = line
                    break
                if int(m) > best or (int(m) == best and line.allowance):
                    deciding, best = line, int(m)
            rule = str(deciding) if deciding is not None else "?"
            groups = tuple(entry.useragents)
        found.setdefault((groups, rule), []).append(agent)
    return [(names, groups, rule) for (groups, rule), names in found.items()]


def tree(obj, path="", depth=0, out=None, limit=7):
    """JSON 꼴: 경로 → 형(목록은 본 것 가운데 가장 긴 길이). 목록 원소들의 열쇠를 합쳐 본다. 값은 담지 않는다."""
    out = {} if out is None else out
    if depth > limit:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if isinstance(v, list):
                prev = out.get(p, "")
                n = max(len(v), int(prev[5:-1]) if prev.startswith("list[") else 0)
                out[p] = f"list[{n}]"
                for x in v[:30]:
                    tree(x, p + "[]", depth + 1, out, limit)
            else:
                out.setdefault(p, type(v).__name__)
                tree(v, p, depth + 1, out, limit)
    elif isinstance(obj, list):
        out[path or "[]"] = f"list[{len(obj)}]"
        for x in obj[:30]:
            tree(x, (path or "") + "[]", depth + 1, out, limit)
    return out


def role_values(obj, parent="", acc=None):
    """기관·직책 이름 값만(사람 이름·주소 칸 아래는 보지 않는다)."""
    acc = set() if acc is None else acc
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in PERSONAL:
                continue
            if isinstance(v, str):
                if (k in SHOW_VALUES or (parent in ROLE_PARENTS and k in ROLE_CHILD)) and len(v) <= 60:
                    acc.add(f"{parent + '.' if parent else ''}{k}={v}")
            elif isinstance(v, dict) and k in ROLE_PARENTS:
                role_values(v, k, acc)
            else:
                role_values(v, k, acc)
    elif isinstance(obj, list):
        for x in obj:
            role_values(x, parent, acc)
    return acc


DATE_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}")
DATE_PL = re.compile(r"^\d{2}\.\d{2}\.\d{4}")


def dates(obj, acc=None, key=""):
    """날짜 꼴 값(YYYY-MM-DD·DD.MM.YYYY)이 든 열쇠별 개수(값은 찍지 않는다)."""
    acc = {} if acc is None else acc
    if isinstance(obj, dict):
        for k, v in obj.items():
            dates(v, acc, k)
    elif isinstance(obj, list):
        for x in obj:
            dates(x, acc, key)
    elif isinstance(obj, str) and (DATE_ISO.match(obj) or DATE_PL.match(obj)):
        acc[key] = acc.get(key, 0) + 1
    return acc


class Robots:
    """호스트마다 robots.txt 한 번, 주소(경로+질의)마다 허용 판단. 4xx = 없음 = 허용(RFC 9309), 5xx·406·429·연결 실패 = 미확인(부르지 않음)."""

    def __init__(self, get, out):
        self.get, self.out, self.hosts = get, out, {}

    def allowed(self, url):
        u = urlparse(url)
        host = f"{u.scheme}://{u.netloc}"
        if host not in self.hosts:
            try:
                # 12-17: 탐침 머리의 Accept(json·rss·xml·html)에 text/plain이 없어 ORSR이 robots.txt를 HTTP 406으로 줬고, 4xx를 '없음 = 허용'으로
                # 봐서 막힌 현재 발췌(vypis.asp)를 12-11·12-17에 읽었다(감시 머리로는 200·Disallow 7줄). robots.txt는 글 꼴로 받고,
                # 406(우리 요청 꼴 탓)·429(호출 제한)는 없음이 아니라 미확인으로 본다
                r = self.get(host + "/robots.txt", headers={**UA, "Accept": "text/plain, */*;q=0.8"}, timeout=30)
                code = r.status_code
                self.hosts[host] = r.text if code == 200 else (True if 400 <= code < 500 and code not in (406, 429) else None)
                self.out(f"::notice title=eu-registry-probe::{u.netloc} robots HTTP {code}")
            except Exception as e:  # noqa: BLE001
                self.hosts[host] = None
                self.out(f"::notice title=eu-registry-probe::{u.netloc} robots {type(e).__name__}")
        rule = self.hosts[host]
        target = (u.path or "/") + (f"?{u.query}" if u.query else "")
        # 12-17: 파이썬 3.12 robotparser(처음 맞는 규칙·'*' 글자 그대로)와 RFC 9309(가장 긴 규칙·패턴)가 모두 허용해야 허용
        old = rule if rule in (True, None) else robots_ok(rule, target)
        rfc = rule if rule in (True, None) else robots_rfc.allowed_both(rule, AGENTS, target)
        ok = old if old is not True else rfc
        self.out(f"::notice title=eu-registry-probe::{u.netloc}{shown_path(u.path, 40)} 허용 {ok}"
                 + (f"(판단 갈림 — 옛 파서 {old} · RFC 9309 {rfc})" if old != rfc else ""))
        if ok is False and isinstance(rule, str):
            why = " / ".join(f"{'·'.join(names)} ← [User-agent: {', '.join(groups) or '?'}] {r}" for names, groups, r in robots_why(rule, target))
            self.out(f"::notice title=eu-registry-probe::{u.netloc}{shown_path(u.path, 40)} 막는 규칙 — {why[:900]}")
            seen = {}
            for a in (*AGENTS, "*"):
                allow, r = robots_rfc.decide(rule, a, target)
                if not allow:
                    seen.setdefault(r, []).append(a)
            if seen:
                self.out(f"::notice title=eu-registry-probe::{u.netloc}{shown_path(u.path, 40)} RFC 9309 막는 규칙 — "
                         + " / ".join(f"{'·'.join(v)} ← {k}" for k, v in seen.items())[:900])
        return ok is True


def show(label, r, body, out, clock_used, limit=7):
    out(f"::notice title=eu-registry-probe::{label} HTTP {r.status_code}({clock_used}초, {len(r.text or '')}자)")
    if not isinstance(body, (dict, list)):
        return
    t = tree(body, limit=limit)
    items = [f"{k}:{v}" for k, v in t.items()]
    for i in range(0, min(len(items), 400), 40):
        out(f"::notice title=eu-registry-probe::{label} 꼴 {i // 40 + 1} — " + " · ".join(items[i:i + 40])[:1800])
    vals = sorted(role_values(body))
    if vals:
        out(f"::notice title=eu-registry-probe::{label} 기관·직책 값 — " + " · ".join(vals)[:1500])
    out(f"::notice title=eu-registry-probe::{label} 날짜 칸 — {dates(body)}")


def fetch(get, label, url, out, clock, as_json=True, limit=7):
    t0 = clock()
    try:
        r = get(url, headers=UA, timeout=TIMEOUT)
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=eu-registry-probe::{label} {type(e).__name__}({round(clock() - t0, 1)}초)")
        return None, None
    body = None
    if as_json:
        try:
            body = r.json()
        except ValueError:
            body = None
        show(label, r, body, out, round(clock() - t0, 1), limit)
    else:
        out(f"::notice title=eu-registry-probe::{label} HTTP {r.status_code}({round(clock() - t0, 1)}초, {len(r.text or '')}자)")
    return r, body


def html_text(r):
    """ORSR 등 cp1250 화면: 바이트가 있으면 cp1250으로 읽는다(머리글이 글자 꼴을 안 밝힐 때 대비)."""
    raw = getattr(r, "content", None)
    if isinstance(raw, (bytes, bytearray)):
        for enc in ("utf-8", "cp1250"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("cp1250", errors="replace")
    return r.text or ""


def years(ds):
    acc = {}
    for d in ds:
        acc[d[:4]] = acc.get(d[:4], 0) + 1
    return dict(sorted(acc.items()))


def rpo_current(body, today):
    """RPO 법인 기록 → (전체 기관 기록 수, 지금 유효한 등기 이사 선임일 목록, 끝난 기록 수, 형별 건수)."""
    sbs = [x for x in (body or {}).get("statutoryBodies") or [] if isinstance(x, dict)] if isinstance(body, dict) else []
    cur, ended, kinds = [], 0, {}
    for sb in sbs:
        kind = str((sb.get("stakeholderType") or {}).get("value") or "?")
        kinds[kind] = kinds.get(kind, 0) + 1
        to = str(sb.get("validTo") or "")[:10]
        if to and to <= today:
            ended += 1
            continue
        if kind.lower().startswith("konate"):
            cur.append(str(sb.get("validFrom") or "")[:10])
    return len(sbs), cur, ended, kinds


ORSR_LINK = re.compile(r"vypis\.asp\?ID=(\d+)&(?:amp;)?SID=(\d+)&(?:amp;)?P=0", re.I)
ORSR_SECTION = re.compile(r"tatut\w*\s+org\w*(.*?)(?:<span\s+class=[\"']?tl|$)", re.I | re.S)
ORSR_START = re.compile(r"Vznik\s+funkcie:?\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", re.I)


def orsr_members(html):
    """ORSR 현재 발췌 → 법정 기관 구역의 '선임일(Vznik funkcie)' 목록(사람마다 하나). 구역이 없으면 None."""
    m = ORSR_SECTION.search(html or "")
    if not m:
        return None
    return [f"{y}-{int(mo):02d}-{int(d):02d}" for d, mo, y in ORSR_START.findall(m.group(1))]


def strings(x, key=""):
    """이름 칸 아래 글 값(등기 기록 번호 nrWpisu… 칸은 뺀다) — 현재 발췌는 dict, 전체 발췌는 기록별 목록."""
    if isinstance(x, str):
        return [x] if x.strip() and not key.startswith("nrWpisu") else []
    if isinstance(x, dict):
        return [s for k, v in x.items() for s in strings(v, k)]
    if isinstance(x, list):
        return [s for v in x for s in strings(v, key)]
    return []


ORGAN_KEYS = {"reprezentacja", "organNadzoru", "prokurenci", "wspolnicySpzoo", "wspolnicy", "zarzad", "komisjaRewizyjna",
              "organyPodmiotu", "dzial1", "dzial2", "dzial3", "dzial4", "dzial5", "dzial6"}


def krs_people(body):
    """KRS 발췌에서 사람 칸(nazwisko·imiona가 있는 dict) — (전체, 가림 꼴, 기관별 건수)."""
    total = masked = 0
    organs = {}

    def walk(x, organ):
        nonlocal total, masked
        if isinstance(x, dict):
            if "nazwisko" in x or "imiona" in x:
                total += 1
                names = []
                for k in ("nazwisko", "imiona"):
                    names.extend(t for s in strings(x.get(k)) for t in s.split())
                if names and all(MASK.match(t) for t in names):
                    masked += 1
                organs[organ] = organs.get(organ, 0) + 1
            for k, v in x.items():
                if k not in PERSONAL:
                    walk(v, k if k in ORGAN_KEYS else organ)
        elif isinstance(x, list):
            for y in x:
                walk(y, organ)
    walk(body, "")
    return total, masked, organs


def find_lists(obj, key, acc=None):
    acc = [] if acc is None else acc
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key and isinstance(v, list):
                acc.append(v)
            find_lists(v, key, acc)
    elif isinstance(obj, list):
        for x in obj:
            find_lists(x, key, acc)
    return acc


def feed_items(text):
    """RSS(item)·Atom(entry) → [(날짜 또는 None, 제목+요약 글)]. 깨진 XML이면 None."""
    if not text or len(text) > 5_000_000:
        return None
    try:
        root = ET.fromstring(text.encode("utf-8") if isinstance(text, str) else text)
    except ET.ParseError:
        return None
    out = []
    atom = "{http://www.w3.org/2005/Atom}"
    for it in list(root.iter("item")) + list(root.iter(f"{atom}entry")):
        def tx(*names):
            for n in names:
                el = it.find(n)
                if el is not None and (el.text or "").strip():
                    return el.text.strip()
            return ""
        raw_date = tx("pubDate", f"{atom}updated", f"{atom}published", "{http://purl.org/dc/elements/1.1/}date")
        day = None
        if raw_date:
            try:
                day = email.utils.parsedate_to_datetime(raw_date).date().isoformat()
            except (TypeError, ValueError, IndexError):
                day = raw_date[:10] if DATE_ISO.match(raw_date) else None
        out.append((day, f"{tx('title', f'{atom}title')} {tx('description', f'{atom}summary')}"))
    return out


# 12-17 3차: 본사 뉴스룸 사이트맵 후보(출입처 수입차·완성차 본사·미국 법인 뉴스룸) — 표시 이름, 호스트 첫 화면 주소
HQ_SITES = [("르노그룹 미디어(영문)", "https://en.media.renaultgroup.com/"),
            ("르노그룹 미디어", "https://media.renaultgroup.com/"),
            ("르노그룹", "https://www.renaultgroup.com/"),
            ("GM 뉴스룸", "https://news.gm.com/"),
            ("GM 미디어(옛)", "https://media.gm.com/"),
            ("메르세데스-벤츠 그룹", "https://group.mercedes-benz.com/"),
            ("폭스바겐 그룹", "https://www.volkswagen-group.com/"),
            ("아우디 미디어센터", "https://www.audi-mediacenter.com/"),
            ("혼다 글로벌", "https://global.honda/"),
            ("현대차 미국 뉴스", "https://www.hyundainews.com/"),
            ("기아 미국 미디어", "https://www.kiamedia.com/"),
            ("메르세데스-벤츠 미디어", "https://media.mercedes-benz.com/"),
            ("현대차 유럽 뉴스", "https://www.hyundai.news/"),
            ("기아 유럽 프레스", "https://press.kia.com/"),
            ("혼다 미국 뉴스", "https://hondanews.com/")]
SITEMAP_MAX_BYTES = 30_000_000
SITEMAPS_PER_SITE = 3
CHILDREN_PER_INDEX = 3
NEWSY = re.compile(r"news|press|release|media|article|post|stories|story|pressemitteilung|communique|actualit", re.I)
SM_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def robots_sitemaps(text):
    """robots.txt 글 → (Sitemap 주소들, 우리 이름 또는 * 묶음의 Crawl-delay 초 또는 None)."""
    maps, delay, agents, mine = [], None, [], False
    for raw in str(text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        k, v = (x.strip() for x in line.split(":", 1))
        k = k.lower()
        if k == "sitemap" and v:
            maps.append(v)
        elif k == "user-agent":
            agents.append(v.lower())
            mine = v == "*" or UA_NAME.lower() in v.lower()
        elif k == "crawl-delay" and mine:
            try:
                delay = max(delay or 0.0, float(v))
            except ValueError:
                pass
    return list(dict.fromkeys(maps)), delay


def sitemap_bytes(r, url):
    """응답 → XML 바이트. .gz는 풀고, 너무 크면 None."""
    raw = getattr(r, "content", None)
    if not isinstance(raw, (bytes, bytearray)):
        raw = (r.text or "").encode("utf-8")
    if raw[:2] == b"\x1f\x8b" or urlparse(url).path.endswith(".gz"):
        try:
            raw = gzip.decompress(raw)
        except (OSError, EOFError):
            return None
    return raw if len(raw) <= SITEMAP_MAX_BYTES else None


def sitemap_summary(raw, today, window=14):
    """사이트맵 XML → 꼴 요약(사람·글 제목 없음): kind(index|urlset|None), count, recent(최근 window일 lastmod 수),
    newest, dated(lastmod 있는 수), prefixes(주소 앞 두 마디 상위 8), children(색인이면 (주소, lastmod) 목록)."""
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, TypeError, ValueError):
        return {"kind": None}
    tag = root.tag.split("}", 1)[-1]
    if tag not in ("sitemapindex", "urlset"):
        return {"kind": None, "root": tag[:30]}
    child = "sitemap" if tag == "sitemapindex" else "url"
    cut = (dt.date.fromisoformat(today) - dt.timedelta(days=window)).isoformat()
    rows = []
    for el in root:
        if el.tag.split("}", 1)[-1] != child:
            continue
        loc = (el.findtext(f"{SM_NS}loc") or el.findtext("loc") or "").strip()
        mod = (el.findtext(f"{SM_NS}lastmod") or el.findtext("lastmod") or "").strip()[:10]
        rows.append((loc, mod if DATE_ISO.match(mod) else ""))
    dated = sorted(m for _, m in rows if m)
    # 글 주소 꼬리(슬러그)는 제목·사람 이름을 품을 수 있어 '*'로 가린다(12-17 1회차에 'first-last' 꼴 이름 마디가 찍혔다).
    # 구조 마디(en·press-releases·2026)는 여러 주소에 되풀이되고 슬러그는 한 번뿐이다 — 같은 자리에 3번 넘게 나온 마디만 남긴다
    paths = [[x for x in urlparse(loc).path.split("/") if x][:2] for loc, _ in rows]
    seen = collections.Counter((i, x) for segs in paths for i, x in enumerate(segs))
    pref = collections.Counter()
    for segs in paths:
        segs = [x if seen[(i, x)] >= 3 else "*" for i, x in enumerate(segs)]
        pref["/" + "/".join(segs) + ("/" if segs else "")] += 1
    out = {"kind": "index" if tag == "sitemapindex" else "urlset", "count": len(rows), "dated": len(dated),
           "recent": sum(1 for m in dated if m >= cut), "newest": dated[-1] if dated else None,
           "prefixes": pref.most_common(14)}
    if tag == "sitemapindex":
        out["children"] = rows
    return out


def pick_children(children, n=CHILDREN_PER_INDEX):
    """색인 사이트맵의 아이 중 뉴스·보도자료 같은 이름을 먼저, 그다음 새로 바뀐 것부터 n개."""
    def key(row):
        loc, mod = row
        # 호스트 이름(news.gm.com)이 아니라 경로로 본다
        return (not NEWSY.search(urlparse(loc).path), not mod, -int(mod.replace("-", "")) if mod else 0)
    return [loc for loc, _ in sorted(children, key=key) if loc][:n]


def show_sitemap(label, url, summ, out):
    path = urlparse(url).path or "/"
    if summ.get("kind") is None:
        out(f"::notice title=eu-registry-probe::{label} 사이트맵 {path[:70]} 꼴 아님({summ.get('root', 'XML 아님')})")
        return
    pre = " · ".join(f"{k}({v})" for k, v in summ["prefixes"])
    # 색인 아이 주소는 질의(?page=2)까지 — 같은 경로가 여럿인 곳(르노그룹 sitemap.xml?…)을 가른다
    out(f"::notice title=eu-registry-probe::{label} 사이트맵 {path[:70]} · {summ['kind']} {summ['count']}개 · 날짜 있는 것 {summ['dated']} · "
        f"최근 14일 {summ['recent']} · 가장 새 {summ['newest'] or '-'} · 앞부분 {pre[:600]}")
    if summ["kind"] == "index":
        def short(loc):
            u = urlparse(loc)
            return ((u.path or "/") + (f"?{u.query}" if u.query else ""))[:70]
        kids = " · ".join(f"{short(loc)}({mod or '-'})" for loc, mod in summ["children"][:25])
        out(f"::notice title=eu-registry-probe::{label} 색인 아이 {len(summ['children'])}개 — {kids[:1500]}")


def probe_sitemaps(get=None, out=print, clock=time.monotonic, sleep=time.sleep, today=None):
    """3차: 본사 뉴스룸 robots.txt의 사이트맵 — 주소 수·날짜·앞부분 분포만(글 본문·제목은 열지 않음)."""
    if get is None:
        import requests
        get = requests.get
    today = today or dt.date.today().isoformat()
    rb = Robots(get, out)
    for label, home in HQ_SITES:
        u = urlparse(home)
        host = f"{u.scheme}://{u.netloc}"
        rb.allowed(home)                     # robots.txt를 한 번 읽어 둔다(첫 화면 허용 여부도 로그)
        text = rb.hosts.get(host)
        maps, delay = robots_sitemaps(text if isinstance(text, str) else "")
        pause = max(PAUSE, delay or 0.0)
        out(f"::notice title=eu-registry-probe::{label} robots 사이트맵 {len(maps)}개 · Crawl-delay {delay if delay is not None else '-'} — "
            + " · ".join(m[:110] for m in maps[:8]))
        if not maps:
            maps = [host + "/sitemap.xml"]   # 밝힌 게 없으면 표준 자리 한 번
        for sm in maps[:SITEMAPS_PER_SITE]:
            if not rb.allowed(sm):
                continue
            sleep(pause)
            r, _ = fetch(get, f"{label} 사이트맵", sm, out, clock, as_json=False)
            if r is None or r.status_code != 200:
                continue
            raw = sitemap_bytes(r, sm)
            summ = sitemap_summary(raw, today) if raw is not None else {"kind": None, "root": "너무 큼·압축 깨짐"}
            show_sitemap(label, sm, summ, out)
            for kid in pick_children(summ.get("children") or []):
                if not rb.allowed(kid):
                    continue
                sleep(pause)
                r2, _ = fetch(get, f"{label} 사이트맵 아이", kid, out, clock, as_json=False)
                if r2 is None or r2.status_code != 200:
                    continue
                raw2 = sitemap_bytes(r2, kid)
                show_sitemap(label, kid, sitemap_summary(raw2, today) if raw2 is not None else {"kind": None, "root": "너무 큼·압축 깨짐"}, out)
    return 0


def shown_path(path, limit=60):
    """공개 로그에 찍는 경로 — 12-17: 보도자료 주소 꼬리(낱말-낱말-… 꼴)에 사람 이름이 들어 있었다(공개 로그에 이름 금지).
    낱말 둘 이상을 '-'·'_'로 이은 조각(날짜·숫자 조각 빼고)은 '*'로 가리고, 같은 주소인지 가를 수 있게 경로 지문(8자)을 붙인다."""
    path = path or "/"
    segs = []
    for seg in path.split("/"):
        stem, dot, ext = seg.rpartition(".") if re.fullmatch(r".+\.(?:html?|php|aspx?|jsp|pdf|json|xml)", seg, re.I) else (seg, "", "")
        words = [w for w in re.split(r"[-_]+", stem) if w]
        slug = len(words) >= 2 and sum(1 for w in words if re.fullmatch(r"[^\W\d_]{2,}", w)) >= 2
        segs.append(("*" + (dot + ext if dot else "")) if slug else seg)
    masked = "/".join(segs)
    tag = f"#{hashlib.sha1(path.encode()).hexdigest()[:8]}" if masked != path else ""
    return masked[:limit] + tag


def link_shapes(page, top=20):
    """화면 고리(href)의 꼴 — 12-17 버지니아 VMRC 일정 화면이 '공고·안건 링크 0개'가 되어 어떤 꼴로 바뀌었는지 보려고.
    역슬래시·%5C는 '/'로, 질의·호스트는 빼고, 숫자는 9로, 소문자 낱말-낱말 꼴 조각(보도자료 꼬리 — 사람 이름이 들 수 있다)은 '*'로."""
    import html as htmllib
    shapes = collections.Counter()
    for href in re.findall(r'href=["\']([^"\'#]+)', page or "", re.I):
        h = htmllib.unescape(href).replace("%5C", "/").replace("%5c", "/").replace("\\", "/").strip()
        if not h or re.match(r"(?i)(mailto|javascript|tel):", h):
            continue
        h = re.sub(r"(?i)^https?://[^/]+", "", h).split("?")[0]
        segs = ["*" + (("." + x.rsplit(".", 1)[1]) if "." in x else "") if len(re.findall(r"(?:^|-)[a-z]{3,}(?=-|$)", x.rsplit(".", 1)[0])) >= 2 else x
                for x in h.split("/")]
        shapes[re.sub(r"\d", "9", re.sub(r"/{2,}", "/", "/".join(segs)))[:90]] += 1
    return " · ".join(f"{k}:{v}" for k, v in shapes.most_common(top))


ZIP_MAX_BYTES = 800 * 1024 * 1024


def zip_header(get, url, out, *, max_bytes=ZIP_MAX_BYTES):
    """12-17 'mode:zip-header': 공개 ZIP 자료(EPA ECHO 내려받기 등)를 받아 안의 CSV마다 이름·크기·머리 칸 이름·줄 수만 찍는다
    (값은 안 찍는다 — 칸 이름은 자료 설명서의 이름). 크기 상한을 넘으면 멈춘다."""
    import tempfile
    import zipfile
    host = urlparse(url).netloc
    try:
        r = get(url, headers=UA, timeout=TIMEOUT, stream=True)
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=eu-registry-probe::ZIP {host}{shown_path(urlparse(url).path)} 예외 {type(e).__name__}")
        return
    h = getattr(r, "headers", None) or {}
    if r.status_code != 200:
        out(f"::notice title=eu-registry-probe::ZIP {host}{shown_path(urlparse(url).path)} HTTP {r.status_code}")
        return
    with tempfile.TemporaryFile() as fh:
        n = 0
        for chunk in r.iter_content(1 << 20):
            n += len(chunk)
            if n > max_bytes:
                out(f"::notice title=eu-registry-probe::ZIP {host}{shown_path(urlparse(url).path)} {max_bytes >> 20}MB 넘어 멈춤")
                return
            fh.write(chunk)
        out(f"::notice title=eu-registry-probe::ZIP {host}{shown_path(urlparse(url).path)} {n >> 20}MB · Last-Modified {h.get('Last-Modified', '?')} · "
            f"ETag {'있음' if h.get('ETag') else '없음'} · Accept-Ranges {h.get('Accept-Ranges', '?')}")
        fh.seek(0)
        try:
            zf = zipfile.ZipFile(fh)
        except zipfile.BadZipFile:
            out(f"::notice title=eu-registry-probe::ZIP {host} ZIP 아님")
            return
        for info in zf.infolist():
            if not info.filename.lower().endswith((".csv", ".txt")):
                out(f"::notice title=eu-registry-probe::ZIP 안 {info.filename[:80]} {info.file_size >> 20}MB")
                continue
            with zf.open(info) as f:
                head = f.readline().decode("utf-8", "replace").strip()
                rows = sum(1 for _ in f)
            cols = [c.strip().strip('"') for c in head.split(",")]
            out(f"::notice title=eu-registry-probe::ZIP 안 {info.filename[:80]} {info.file_size >> 20}MB · 줄 {rows} · 칸 {len(cols)}: " + ",".join(cols)[:1500])


def url_check(urls, get=None, out=print, clock=time.monotonic, sleep=time.sleep):
    """12-17: 실패가 이어지는 원천을 GitHub 실행에서 진단 — 키 없는 공개 주소만, 주소마다 robots 확인 뒤 GET 한 번.
    찍는 것: 상태·걸린 시간·크기·형·서버·최종 호스트/경로(질의 뺌)·넘겨받은 횟수·예외 종류와 짧은 글(질의 뺌). 본문은 안 찍는다."""
    if get is None:
        import requests
        get = requests.get
    rb = Robots(get, out)
    strip = re.compile(r"\?[^\s'\"]*")
    # 'marker:낱말' 항목은 주소가 아니라 화면마다 셀 표지(라벨 글자 수만 센다 — 12-17 헝가리 문서고 라벨 확인)
    markers = [u.strip()[7:] for u in urls if u.strip().startswith("marker:") and u.strip()[7:]]
    # 12-17: 'ua:browser' — 감시(page_watch)가 쓰는 브라우저 꼴 머리로도 받아 본다(Sun Metals 경영진 화면이 감시에선 '줄 2', 탐침에선 정상 —
    # 서버가 머리에 따라 다른 화면을 주는지 가르려고). 기본은 탐침 이름을 밝힌 머리
    headers = UA
    if any(u.strip() == "ua:browser" for u in urls):
        import page_watch
        headers = page_watch.HEADERS
        out("::notice title=eu-registry-probe::주소 확인 머리: 감시(page_watch)와 같은 브라우저 꼴")
    # 12-17: 'mode:robots' — robots.txt만 보고 주소 자체는 부르지 않는다(감시 원천 여러 곳의 robots 판단만 한꺼번에 점검)
    robots_only = any(u.strip() == "mode:robots" for u in urls)
    zip_mode = any(u.strip() == "mode:zip-header" for u in urls)
    # 12-18: 'mode:tables' — 공개 통계 화면(독일 KBA·영국 SMMT 월간 신차 등록)의 표 머리·표지 낱말이 든 줄과 표지 낱말이 든 고리 주소를 찍는다
    # (브랜드별 공개 수치라 사람 이름이 없다. 새 감시를 만들기 전에 표 꼴·자료 주소를 본다)
    tables_mode = any(u.strip() == "mode:tables" for u in urls)
    # 12-18: 'mode:rss-dates' — 뉴스 검색 RSS가 최근 기사를 주는지(빙 외신 검색 site: 질의가 96시간 밖 기사만 줌, 11:28 Auto Desk).
    # 찍는 것: 몇 번째 주소인지(질의는 로그에서 뺀다)·건수·날짜 창별 건수·가장 새/옛 날짜·앞 5건 날짜·매체 이름별 건수. 기사 제목은 안 찍는다.
    # 'ua:global'이면 외신 수집(global_collector)과 같은 머리로 받는다(빙이 머리에 따라 다른 결과를 주는지 가르려고)
    rss_mode = any(u.strip() == "mode:rss-dates" for u in urls)
    if any(u.strip() == "ua:global" for u in urls):
        headers = GLOBAL_COLLECTOR_HEADERS
        out("::notice title=eu-registry-probe::주소 확인 머리: 외신 수집(global_collector)과 같은 머리")
    urls = [u for u in urls if not u.strip().startswith(("marker:", "ua:", "mode:"))]
    for index, url in enumerate(urls, 1):
        url = url.strip()
        if not url.startswith("https://") or re.search(r"(?i)(key|token|secret|auth|password|oc)=", url):
            out(f"::notice title=eu-registry-probe::주소 확인 건너뜀(https 아님 또는 키 같은 질의) {urlparse(url).netloc[:60]}")
            continue
        if not rb.allowed(url) or robots_only:
            continue
        if zip_mode:
            sleep(PAUSE)
            zip_header(get, url, out)
            continue
        sleep(PAUSE)
        t0 = clock()
        try:
            r = get(url, headers=headers, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=eu-registry-probe::주소 확인 {urlparse(url).netloc}{shown_path(urlparse(url).path)} 예외 {type(e).__name__}: "
                f"{strip.sub('?…', str(e))[:220]} ({round(clock() - t0, 1)}초)")
            continue
        h = getattr(r, "headers", None) or {}
        fin = urlparse(str(getattr(r, "url", url) or url))
        hops = len(getattr(r, "history", None) or [])
        size = len(getattr(r, "content", None) or b"") or len(getattr(r, "text", "") or "")
        out(f"::notice title=eu-registry-probe::주소 확인 {urlparse(url).netloc}{shown_path(urlparse(url).path)} HTTP {r.status_code} · "
            f"{round(clock() - t0, 1)}초 · {size}바이트 · 형 {str(h.get('Content-Type', '?'))[:40]} · 서버 {str(h.get('Server', '?'))[:30]} · "
            f"최종 {fin.netloc}{shown_path(fin.path)} · 넘겨받음 {hops}번")
        ctype = str(h.get("Content-Type", "")).lower()
        if "html" in ctype:
            out(f"::notice title=eu-registry-probe::주소 확인 {urlparse(url).netloc}{shown_path(urlparse(url).path)} 화면 꼴 — {html_shape(r.text or '')}")
            out(f"::notice title=eu-registry-probe::주소 확인 {urlparse(url).netloc}{shown_path(urlparse(url).path)} 고리 꼴 — {link_shapes(r.text or '')[:1800]}")
        # 12-17: JSON·XML·글 응답도 표지 수를 센다(폴란드 KRS 일별 변경 목록에 감시 법인 번호가 있는지 등)
        if tables_mode and "html" in ctype:
            for line in table_lines(r.text or "", markers):
                out(f"::notice title=eu-registry-probe::주소 확인 {urlparse(url).netloc}{shown_path(urlparse(url).path)} {line}")
        if rss_mode and any(k in ctype for k in ("xml", "rss")):
            out(f"::notice title=eu-registry-probe::주소 확인 #{index} {urlparse(url).netloc}{shown_path(urlparse(url).path)} RSS 날짜 — "
                + rss_dates(getattr(r, "content", None) or (r.text or "").encode("utf-8")))
        if markers and any(k in ctype for k in ("html", "json", "xml", "text")):
            out(f"::notice title=eu-registry-probe::주소 확인 {urlparse(url).netloc}{shown_path(urlparse(url).path)} 표지 수 — "
                + " · ".join(f"{m[:40]}:{(r.text or '').count(m)}" for m in markers[:12]))
        if "json" in ctype:
            try:
                body = r.json()
            except ValueError:
                body = None
            if isinstance(body, (dict, list)):
                t = tree(body, limit=4)
                out(f"::notice title=eu-registry-probe::주소 확인 {urlparse(url).netloc}{shown_path(urlparse(url).path)} JSON 꼴 — "
                    + " · ".join(f"{k}:{v}" for k, v in list(t.items())[:30])[:1500])
    return 0


# 외신 수집(global_collector.get)이 쓰는 머리 — 같은 값이어야 탐침 결과가 운영과 같다
GLOBAL_COLLECTOR_HEADERS = {"User-Agent": "Mozilla/5.0 AutoIndustryGlobalRadar/1.1",
                            "Accept": "application/rss+xml,application/xml,text/xml,*/*"}


def rss_dates(raw, now=None):
    """RSS 응답의 날짜 꼴 한 줄: 건수 · 날짜 창별(24시간·96시간·7일 안) · 가장 새/옛 날짜(KST) · 앞 5건 날짜 · 매체별 건수. 제목은 안 찍는다."""
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return "XML 아님"
    items = root.findall("./channel/item")
    kst = dt.timezone(dt.timedelta(hours=9))
    stamps, outlets = [], collections.Counter()
    for it in items:
        try:
            stamps.append(email.utils.parsedate_to_datetime((it.findtext("pubDate") or "").strip()))
        except (TypeError, ValueError, IndexError):
            stamps.append(None)
        for child in list(it):
            tag = child.tag.rsplit("}", 1)[-1] if isinstance(child.tag, str) else ""
            if tag.lower() == "source" and (child.text or "").strip():
                outlets[(child.text or "").strip()[:30]] += 1
                break
    dated = [t for t in stamps if t is not None and t.tzinfo is not None]
    within = lambda h: sum(1 for t in dated if now - t <= dt.timedelta(hours=h))
    day = lambda t: t.astimezone(kst).strftime("%m-%d %H:%M") if t is not None and t.tzinfo is not None else "?"
    head = ", ".join(day(t) for t in stamps[:5])
    return (f"건수 {len(items)} · 날짜 있음 {len(dated)} · 24시간 안 {within(24)} · 96시간 안 {within(96)} · 7일 안 {within(168)} · "
            f"가장 새 {day(max(dated)) if dated else '-'} · 가장 옛 {day(min(dated)) if dated else '-'} · 앞 5건 [{head}] · "
            f"매체 {len(outlets)}곳 " + ", ".join(f"{k}:{v}" for k, v in outlets.most_common(5)))


def _cells(row_html):
    cells = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row_html, re.I | re.S)
    return [re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", c))).strip()[:40] for c in cells]


def table_lines(html, markers, *, max_tables=12, max_rows=6, max_links=25):
    """표마다: 몇 번째 표·줄 수·머리 칸(첫 줄)·표지 낱말이 든 줄(칸 글자, 칸마다 40자까지). 그리고 표지 낱말이 든 고리 주소(질의 뺌).
    공개 통계 표(브랜드별 등록 대수) 꼴을 보려는 것 — 사람 이름이 든 화면에는 쓰지 않는다."""
    out = []
    tables = re.findall(r"<table\b.*?</table>", html, re.I | re.S)
    for i, t in enumerate(tables[:max_tables], 1):
        rows = re.findall(r"<tr\b.*?</tr>", t, re.I | re.S)
        head = _cells(rows[0]) if rows else []
        cap = re.search(r"<caption\b[^>]*>(.*?)</caption>", t, re.I | re.S)
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", cap.group(1))).strip()[:60] if cap else ""
        hits = [r for r in rows[1:] if any(m and m in re.sub(r"<[^>]+>", " ", r) for m in markers)][:max_rows]
        out.append(f"표 {i}/{len(tables)} · 줄 {len(rows)}"
                   + (f" · 제목 {title}" if title else "")
                   + f" · 머리 {' | '.join(head)[:240]}"
                   + "".join(f" · 줄[{' | '.join(_cells(r))[:240]}]" for r in hits))
    links = []
    for href, text in re.findall(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
        label = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()
        if any(m and (m in href or m in label) for m in markers):
            clean = re.sub(r"\?.*$", "", href)
            if clean not in [x[0] for x in links]:
                links.append((clean, label[:60]))
    if links:
        out.append("표지 고리 " + " · ".join(f"{h[:140]} ({t})" for h, t in links[:max_links]))
    return out


def html_shape(html):
    """화면 모양만(글·이름 없이): 제목 태그 수, 많이 쓰인 class 이름 14개, 단추·표·PDF 고리 수, 쪽 넘김 고리 수.
    12-17: 헝가리 정부 문서고 결과 목록이 '단추(btn-link) 펼침'에서 다른 꼴로 바뀌어 수집기가 '결과 0건(화면 모양 바뀜?)'이었다."""
    tags = collections.Counter(t.lower() for t in re.findall(r"<(h[1-6]|button|table|tr|article|details|summary|li)\b", html, re.I))
    classes = collections.Counter(c for grp in re.findall(r'class=["\']([^"\']{1,200})["\']', html) for c in grp.split()
                                  if re.fullmatch(r"[A-Za-z][\w-]{1,40}", c))
    pdf = len(re.findall(r'href=["\'][^"\']+\.pdf', html, re.I))
    pages = sorted({int(x) for x in re.findall(r"[?&]page=(\d{1,3})", html)})
    top = " ".join(f"{k}:{v}" for k, v in classes.most_common(14))
    return (f"태그 {dict(sorted(tags.items()))} · PDF 고리 {pdf} · 쪽 번호 {pages[:12]} · class 상위 {top}"
            f" · 첫 결과 뼈대 {skeleton(html)} · 첫 h5 둘레 뼈대 {skeleton_around(html)}")[:4000]


def skeleton_around(html, marker="<h5", before=500, after=2200, limit=90):
    """첫 marker 앞 before자·뒤 after자 안의 태그·class 차례(글자 없음) — 결과 목록 한 줄의 꼴을 본다."""
    i = html.lower().find(marker)
    if i < 0:
        return "-"
    out = []
    for t in re.finditer(r"<(/?)([a-zA-Z][\w-]*)\b([^>]*)>", html[max(0, i - before): i + after]):
        cls = re.search(r'class=["\']([^"\']{1,120})["\']', t.group(3))
        out.append(f"<{t.group(1)}{t.group(2).lower()}{'.' + '.'.join(cls.group(1).split()[:3]) if cls and not t.group(1) else ''}>")
        if len(out) >= limit:
            break
    return "".join(out)


def skeleton(html, limit=60):
    """첫 <details>(없으면 첫 h5·h4·h3가 든 덩어리) 안의 태그·class만 차례로 — 글자·주소·속성 값(class 말고)은 뺀다."""
    m = re.search(r"<details\b.*?</details>", html, re.I | re.S) or re.search(r"<(?:div|li|article)\b[^>]*>(?:(?!</?(?:div|li|article)\b).)*?<h[3-5]\b.*?</h[3-5]>",
                                                                          html, re.I | re.S)
    if not m:
        return "-"
    out = []
    for t in re.finditer(r"<(/?)([a-zA-Z][\w-]*)\b([^>]*)>", m.group(0)):
        cls = re.search(r'class=["\']([^"\']{1,120})["\']', t.group(3))
        out.append(f"<{t.group(1)}{t.group(2).lower()}{'.' + '.'.join(cls.group(1).split()[:3]) if cls and not t.group(1) else ''}>")
        if len(out) >= limit:
            break
    return "".join(out)


def probe(get=None, out=print, clock=time.monotonic, sleep=time.sleep, today=None):
    if get is None:
        import requests
        get = requests.get
    today = today or dt.date.today().isoformat()
    rb = Robots(get, out)
    for label, ico in CZ:
        url = ARES.format(ico=ico)
        if rb.allowed(url):
            sleep(PAUSE)
            fetch(get, f"체코 ARES 공공 등기 {label}", url, out, clock)
    for label, ico in SK:      # RPO 지금 유효한 등기 이사 ↔ ORSR 현재 발췌 등기 이사(수·선임 연도)
        rpo_n = rpo_cur = None
        url = RPO_SEARCH.format(ico=ico)
        if rb.allowed(url):
            sleep(PAUSE)
            try:
                r = get(url, headers=UA, timeout=TIMEOUT)
                ids = [x.get("id") for x in (r.json() or {}).get("results") or [] if isinstance(x, dict) and x.get("id") is not None]
            except Exception as e:  # noqa: BLE001
                ids = []
                out(f"::notice title=eu-registry-probe::슬로바키아 RPO 찾기 {label} {type(e).__name__}")
            if len(ids) == 1:
                sleep(PAUSE)
                try:
                    body = get(RPO_ENTITY.format(id=ids[0]), headers=UA, timeout=TIMEOUT).json()
                    rpo_n, rpo_cur, ended, kinds = rpo_current(body, today)
                    out(f"::notice title=eu-registry-probe::슬로바키아 RPO {label} 기관 기록 {rpo_n}(끝남 {ended}) · 형별 {kinds} · "
                        f"지금 유효한 등기 이사 {len(rpo_cur)} — 선임 연도 {years(rpo_cur)}")
                except Exception as e:  # noqa: BLE001
                    out(f"::notice title=eu-registry-probe::슬로바키아 RPO 법인 {label} {type(e).__name__}")
            else:
                out(f"::notice title=eu-registry-probe::슬로바키아 RPO 찾기 {label} 결과 {len(ids)}곳")
        surl = ORSR_SEARCH.format(ico=ico)
        if not rb.allowed(surl):
            continue
        sleep(PAUSE)
        r, _ = fetch(get, f"슬로바키아 ORSR 찾기 {label}", surl, out, clock, as_json=False)
        links = sorted(set(ORSR_LINK.findall(html_text(r)))) if r is not None else []
        out(f"::notice title=eu-registry-probe::슬로바키아 ORSR 찾기 {label} 현재 발췌 고리 {len(links)}개")
        if len(links) != 1:
            continue
        vurl = f"{ORSR_BASE}vypis.asp?ID={links[0][0]}&SID={links[0][1]}&P=0"
        if not rb.allowed(vurl):
            continue
        sleep(PAUSE)
        r, _ = fetch(get, f"슬로바키아 ORSR 현재 발췌 {label}", vurl, out, clock, as_json=False)
        starts = orsr_members(html_text(r)) if r is not None else None
        if starts is None:
            out(f"::notice title=eu-registry-probe::슬로바키아 ORSR {label} 법정 기관 구역 못 찾음(화면 꼴 확인 필요)")
            continue
        same = "같음" if rpo_cur is not None and sorted(starts) == sorted(rpo_cur) else "다름" if rpo_cur is not None else "RPO 미확인"
        out(f"::notice title=eu-registry-probe::슬로바키아 ORSR {label} 현재 등기 이사 {len(starts)} — 선임 연도 {years(starts)} · "
            f"RPO 지금 유효 {len(rpo_cur) if rpo_cur is not None else '?'} · 선임일 묶음 {same}")
    for label, krs, full in PL:
        url = KRS_CURRENT.format(krs=krs)
        if not rb.allowed(url):
            continue
        sleep(PAUSE)
        r, body = fetch(get, f"폴란드 KRS 현재 발췌 {label}", url, out, clock, limit=9)
        if isinstance(body, dict):
            head = (body.get("odpis") or {}).get("naglowekA") or {}
            out(f"::notice title=eu-registry-probe::폴란드 KRS {label} 머리 — " + " · ".join(
                f"{k}={v}" for k, v in head.items() if isinstance(v, (str, int)) and len(str(v)) <= 60))
            name = (((body.get("odpis") or {}).get("dane") or {}).get("dzial1") or {}).get("danePodmiotu", {}).get("nazwa")
            total, masked, organs = krs_people(body)
            out(f"::notice title=eu-registry-probe::폴란드 KRS {label} 회사명 {str(name)[:80]} · 사람 칸 {total}(가림 꼴 {masked}) · 기관별 {organs}")
        if full:
            furl = KRS_FULL.format(krs=krs)
            if rb.allowed(furl):
                sleep(PAUSE)
                r, body = fetch(get, f"폴란드 KRS 전체 발췌 {label}", furl, out, clock, limit=9)
                for lst in find_lists(body, "wpis")[:2]:
                    tail = [f"{x.get('numerWpisu')}:{x.get('dataWpisu')}" for x in lst[-3:] if isinstance(x, dict)]
                    out(f"::notice title=eu-registry-probe::폴란드 KRS {label} 등기 기록(wpis) {len(lst)}건 · 마지막 {tail}")
                if body is not None:
                    total, masked, organs = krs_people(body)
                    out(f"::notice title=eu-registry-probe::폴란드 KRS 전체 {label} 사람 칸 {total}(가림 꼴 {masked}) · 기관별 {organs}")
    for label, cg in HU:
        url = HU_EXTRACT.format(cg=cg)
        if not rb.allowed(url):
            continue
        sleep(PAUSE)
        r, _ = fetch(get, f"헝가리 회사 정보 저장 발췌 {label}", url, out, clock, as_json=False)
        if r is None:
            continue
        t = html_text(r)
        low = t.lower()
        title = re.search(r"<title[^>]*>(.*?)</title>", t, re.I | re.S)
        title = re.sub(r"\s+", " ", title.group(1)).strip()[:80] if title else "-"
        ctype = str((getattr(r, "headers", None) or {}).get("Content-Type", "?"))[:40]
        marks = {k: low.count(k.lower()) for k in ("Cégjegyzékszám", "ügyvezető", "vezető tisztségviselő", "Hankook", "captcha",
                                                    "biztonsági kód", "recaptcha", "login", "bejelentkez")}
        out(f"::notice title=eu-registry-probe::헝가리 {label} 최종 주소 {str(getattr(r, 'url', url))[:120]} · "
            f"형 {ctype} · 제목 {title} · 표지 {marks}")
    for label, url in FEEDS:
        if not rb.allowed(url):
            continue
        sleep(PAUSE)
        r, _ = fetch(get, f"본사 뉴스룸 RSS {label}", url, out, clock, as_json=False)
        if r is None or r.status_code != 200:
            continue
        items = feed_items(getattr(r, "content", None) or r.text)
        if items is None:
            out(f"::notice title=eu-registry-probe::{label} RSS 아님·깨짐(형 {str((getattr(r, 'headers', None) or {}).get('Content-Type', '?'))[:40]})")
            continue
        days = sorted(d for d, _ in items if d)
        kor = [t for _, t in items if KOREA.search(t)]
        ppl = [t for _, t in items if PEOPLE.search(t)]
        both = [t for t in kor if PEOPLE.search(t)]
        out(f"::notice title=eu-registry-probe::{label} 항목 {len(items)} · 날짜 {days[0] if days else '-'}~{days[-1] if days else '-'} · "
            f"한국 언급 {len(kor)} · 인사 낱말 {len(ppl)} · 둘 다 {len(both)} · 지문 {hashlib.sha1('|'.join(both).encode()).hexdigest()[:8] if both else '-'}")
    return 0


if __name__ == "__main__":
    if "--sitemaps-only" in sys.argv[1:]:
        sys.exit(probe_sitemaps())
    if "--url-check" in sys.argv[1:]:
        sys.exit(url_check([u for u in os.environ.get("CHECK_URLS", "").split(",") if u.strip()]))
    sys.exit(probe())
