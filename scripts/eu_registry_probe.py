"""출입처 유럽 법인 공식 등기·본사 뉴스룸 RSS 탐침 — GitHub 실행에서 닿는지·응답 꼴 첫 확인(저장 안 함).

12-10 1차: 체코 ARES(재무부 공공 등기 VR)·슬로바키아 RPO(통계청 법인 등기) — 꼴 확인 뒤 leadership_watch.py 등기 감시로 들어감.
12-11 2차(기자 승인 '전부 업데이트'):
- 체코 ARES: 두산스코다파워(두산에너빌리티 체코 자회사, 프라하 상장 a.s. — 이사회·감사회) 꼴.
- 슬로바키아: 현대제철 슬로바키아 RPO 등기 이사(konateľ) 7명이 지금도 유효한지 — 법원 상업 등기(ORSR) 현재 발췌의 등기 이사 수·선임 연도와 맞춰 본다.
- 폴란드 KRS(법무부 공개 API, 키 없음): HL만도 폴란드·LS EV 폴란드(LS전선) 현재 발췌·전체 발췌 꼴. 이 API는 사람 이름을 가린다(첫 글자만)고 알려져 있다 — 가림 여부를 센다.
- 헝가리(법무부 무료 회사 정보 e-cegjegyzek): 한국타이어 헝가리 법인(07-09-012055) 저장 발췌 화면이 GET으로 열리는지(보안 문자·세션 요구 여부).
- 본사 뉴스룸 RSS(BMW 그룹 프레스클럽·GM 미디어·르노그룹 미디어): 열리는지, 항목 수·최근 날짜·'한국' 언급·인사 낱말 건수.

- 호스트마다 robots.txt를 한 번 읽고 주소마다 허용을 본다. 막히면 그 주소는 부르지 않는다. GET만(양식 제출·로그인·보안 문자 없음).
- 공개 로그: HTTP 상태·크기·걸린 시간·JSON 꼴(열쇠 이름·형)·기관/직책 이름·건수·날짜 분포만 — 사람 이름·주소·생일·기사 제목은 찍지 않는다.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import re
import sys
import time
import urllib.robotparser
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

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


def robots_ok(text, path):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA_NAME, path) and rp.can_fetch("*", path)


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
    """호스트마다 robots.txt 한 번, 주소(경로+질의)마다 허용 판단. 4xx = 없음 = 허용(RFC 9309), 5xx·연결 실패 = 미확인(부르지 않음)."""

    def __init__(self, get, out):
        self.get, self.out, self.hosts = get, out, {}

    def allowed(self, url):
        u = urlparse(url)
        host = f"{u.scheme}://{u.netloc}"
        if host not in self.hosts:
            try:
                r = self.get(host + "/robots.txt", headers=UA, timeout=30)
                code = r.status_code
                self.hosts[host] = r.text if code == 200 else (True if 400 <= code < 500 else None)
                self.out(f"::notice title=eu-registry-probe::{u.netloc} robots HTTP {code}")
            except Exception as e:  # noqa: BLE001
                self.hosts[host] = None
                self.out(f"::notice title=eu-registry-probe::{u.netloc} robots {type(e).__name__}")
        rule = self.hosts[host]
        target = (u.path or "/") + (f"?{u.query}" if u.query else "")
        ok = rule if rule in (True, None) else robots_ok(rule, target)
        self.out(f"::notice title=eu-registry-probe::{u.netloc}{(u.path or '/')[:40]} 허용 {ok}")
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
    sys.exit(probe())
