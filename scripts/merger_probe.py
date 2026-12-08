"""해외 기업결합 심사 공개 목록 — GitHub 실행에서 닿는지·꼴 첫 확인(12-08 탐침).

왜: EU 기업결합(M.12449 POSCO/JSW, 11-12 승인)은 이미 본다. 그 밖의 경쟁 당국도 심사 중·승인 사건을 당사자 이름과 함께 공개한다.
- 중국 시장감독관리총국(SAMR) 간이 사건 공시(经营者集中简易案件公示): 심사 전 10일 공시 — 당사자·거래 개요. 일부 사건은 베이징 등
  지방 시장감독국이 위임받아 공시한다(검색으로 본 예: 베이징 시장감독국 공시표에 삼성전기 IC 기판 사건, 2026-03 '株式会社东进世美肯'(동진쎄미켐)
  중국 사업 매각 — 한국 회사가 공시표에 나온다. 충칭·산시 시장감독국 공시표도 같은 꼴).
- 미국 연방거래위원회(FTC) 조기 종결(early termination) 공고: 인수자·피인수 법인 이름.
- 인도 경쟁위원회(CCI) 결합 신고 요약·승인 명령(POSCO·JSW 인도 합작 — EU 11-12 승인, 인도는 아직 못 봄).
레이더에는 EU 말고는 없다.

- 호스트마다 robots.txt를 한 번 읽어 쓸 경로를 막는지 본다. 막으면 그 호스트는 더 부르지 않는다.
- 허용되면 목록 화면을 한 번씩만 GET. 중국 총국은 첫 화면 메뉴에서 '简易案件'·'经营者集中' 링크를 찾아 최대 2개만 연다.
- 공개 로그: HTTP 상태·크기·링크 수·날짜 꼴 수·출입처 이름이 든 줄 수(건수만), 첫 목록 줄의 HTML 꼴(글자는 x로 가리고 숫자·태그만).
  회사·사건 이름은 찍지 않는다(무엇을 지켜보는지 공개 로그로 드러내지 않는다).
"""
from __future__ import annotations

import re
import sys
import time
import urllib.robotparser
from urllib.parse import urljoin, urlparse

UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; merger review list reachability probe)"}
TIMEOUT = 40
PAUSE = 3.0
SAMR = "https://www.samr.gov.cn"
# 12-08 1차(#1572): 베이징(15줄·날짜 15·다음 쪽)·산시(20줄) 목록은 열림 — 줄 꼴 확인. 충칭은 연결 실패(80초), 총국 첫 화면에서는
# 간이 사건 목록 링크를 못 찾음(행정처벌 결정 1개만), FTC 조기 종결 화면 주소는 404(조기 종결은 연방 관보 월간 고시로도 나온다).
# 2차: 총국 반독점 2국 화면(/fldes/)과 경영자 집중 업무 시스템(jyzjz.samr.gov.cn)에서 '公示·简易' 링크, 인도 CCI 제31조 승인 목록 꼴.
SAMR_PAGES = ("https://www.samr.gov.cn/fldes/", "https://jyzjz.samr.gov.cn/")
CCI_ORDERS = "https://www.cci.gov.in/combination/orders-section31"
# 12-08 2차(#1577): 총국 반독점 2국 화면 첫 날짜 줄이 /fldes/ajgs/wtjjz/art/…(제목 꼴 '2026年11月23日—11月29日 ……案件列表' — 주간
# 무조건 승인 사건 목록으로 보임). 업무 시스템 첫 화면은 3천 자(로그인·앱 화면), 인도 CCI 승인 목록은 날짜 줄 0(화면이 나중에 불러옴 — 보류).
# 3차: 반독점 2국 화면의 '/fldes/ajgs/<칸>/' 칸 이름을 모두 찍고, 칸 목록 화면 두 개와 주간 목록 글 하나의 표 꼴(줄·칸 수, 글자 가림).
AJGS = re.compile(r"""href=["'](/fldes/ajgs/([a-z0-9]+)/)[^"']*["']""", re.I)
# 12-08 3차(#1579): 칸은 jyaj(简易案件)·wtjjz(무조건 승인)·sdwtajgs 셋 — 칸 목록 화면은 4천6백 자(목록을 나중에 불러옴, 글 링크 0).
# 4차: 반독점 2국 첫 화면에 칸마다 실린 글 링크(/fldes/ajgs/<칸>/art/YYYY/art_….html) 수와, 칸마다 첫 글의 표·첨부 꼴(글자 가림)
ART = re.compile(r"""href=["'](/fldes/ajgs/([a-z0-9]+)/art/\d{4}/art_[0-9a-f]+\.html)["'][^>]*?(?:title=["']([^"']*)["'])?""", re.I)
PAGES = ()
SAMR_LINK = re.compile(r"""<a\b[^>]*href=["']([^"'#]+)["'][^>]*>([^<]{0,60}(?:简易案件|经营者集中|公示)[^<]{0,60})</a>""", re.I)
# 인도 경쟁위원회(CCI): 결합 신고 요약(Form I summary — 승인 전 공개)·제31조 승인 명령 목록. 첫 화면 메뉴에서 'combination' 링크를 찾는다
# (POSCO·JSW 인도 합작은 EU가 11-12 승인 — 인도 승인·신고 요약은 아직 못 봄)
CCI = "https://www.cci.gov.in"
CCI_LINK = re.compile(r"""<a\b[^>]*href=["']([^"'#]*combination[^"'#]*)["']""", re.I)
BEAT = re.compile(r"POSCO|浦项|Hyundai|现代|Kia|起亚|LG\s?Chem|LG化学|Lotte|乐天|Hanwha|韩华|SK\s?Innovation|SK创新|Kumho|锦湖|Hankook|韩泰|"
                  r"Nexen|耐克森|SeAH|世亚|Dongkuk|东国|Korea\s?Zinc|高丽亚铅|LS\s?Cable|LS电缆|LS\s?Electric|LS电气|Doosan|斗山|S-Oil|GS\s?Caltex|"
                  r"Mobis|摩比斯|Mando|万都|OCI\b", re.I)
DATE = re.compile(r"\b20\d{2}[-./年]\s?\d{1,2}[-./月]\s?\d{1,2}|\b\d{1,2}/\d{1,2}/20\d{2}|\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+20\d{2}")


def robots_ok(text, path):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA_NAME, path)


def masked(html):
    """태그·숫자는 두고 글자는 x로 가린 HTML 꼴(파싱 설계용 — 이름을 찍지 않는다). 12-08 2차: title·alt 속성 값도 가린다
    (1차 베이징 줄 꼴에서 title 속성의 사건 이름이 그대로 찍혔다 — 출입처 사건은 아니었음)."""
    html = re.sub(r"""(\b(?:title|alt|aria-label)\s*=\s*["'])([^"']*)(["'])""", lambda m: m.group(1) + re.sub(r"[^\W\d_]", "x", m.group(2)) + m.group(3), html, flags=re.I)
    return re.sub(r">([^<]*)<", lambda m: ">" + re.sub(r"[^\W\d_]", "x", m.group(1)) + "<", html)


def shape(html):
    items = re.findall(r"<li\b[\s\S]*?</li>|<tr\b[\s\S]*?</tr>", html, re.I)
    with_date = [x for x in items if DATE.search(re.sub(r"<[^>]+>", " ", x))]
    first = re.sub(r"\s+", " ", with_date[0])[:300] if with_date else ""
    return {"bytes": len(html), "links": len(re.findall(r"<a\b", html, re.I)), "items": len(items), "dated": len(with_date),
            "docLinks": len(re.findall(r"""href=["'][^"']+\.(?:docx?|pdf|wps)["']""", html, re.I)),
            "beatLines": sum(1 for x in items if BEAT.search(re.sub(r"<[^>]+>", " ", x))), "nextPage": bool(re.search(r"下一页|next\b|›|page=\d", html, re.I))}, masked(first)


def robots(get, host, path, out, clock, seen):
    if host in seen:
        return seen[host]
    t0 = clock()
    try:
        r = get(host + "/robots.txt", headers=UA, timeout=TIMEOUT)
        ok = robots_ok(r.text, path) if r.status_code == 200 else (True if 400 <= r.status_code < 500 else None)
        out(f"::notice title=merger-probe::{host} robots HTTP {r.status_code}({round(clock() - t0, 1)}초) · {path} 허용 {ok}")
    except Exception as e:  # noqa: BLE001
        ok = None
        out(f"::notice title=merger-probe::{host} robots {type(e).__name__}({round(clock() - t0, 1)}초)")
    seen[host] = ok
    return ok


def fetch(get, label, url, out, clock, rep):
    t1 = clock()
    try:
        r = get(url, headers=UA, timeout=TIMEOUT)
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=merger-probe::{label} {type(e).__name__}({round(clock() - t1, 1)}초)")
        rep[label] = {"error": type(e).__name__}
        return None
    st, first = shape(r.text or "") if r.status_code == 200 else ({}, "")
    out(f"::notice title=merger-probe::{label} HTTP {r.status_code}({round(clock() - t1, 1)}초) · {st}")
    if first:
        out(f"::notice title=merger-probe::{label} 첫 날짜 줄 꼴(글자 가림) 「{first}」")
    rep[label] = {"status": r.status_code, **st}
    return r


def probe(get=None, out=print, clock=time.monotonic, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    rep, seen = {}, {}
    # 4차: 첫 화면의 칸별 글 링크 → 칸마다 첫 글의 표·첨부 꼴
    if robots(get, SAMR, "/fldes/", out, clock, seen) is True:
        sleep(PAUSE)
        r = fetch(get, "중국 총국 반독점 2국 화면", SAMR_PAGES[0], out, clock, rep)
        page = (r.text if r is not None and r.status_code == 200 else "") or ""
        arts = {}
        for m in ART.finditer(page):
            arts.setdefault(m.group(2), [])
            if m.group(1) not in arts[m.group(2)]:
                arts[m.group(2)].append(m.group(1))
        out(f"::notice title=merger-probe::첫 화면의 칸별 글 링크 수 { {k: len(v) for k, v in arts.items()} }")
        for col, links in arts.items():
            sleep(PAUSE)
            t3 = clock()
            try:
                ra = get(SAMR + links[0], headers=UA, timeout=TIMEOUT)
            except Exception as e:  # noqa: BLE001
                out(f"::notice title=merger-probe::칸 {col} 첫 글 {type(e).__name__}")
                continue
            body = ra.text or ""
            trs = re.findall(r"<tr\b[\s\S]*?</tr>", body, re.I)
            tds = [len(re.findall(r"<t[dh]\b", x, re.I)) for x in trs[:4]]
            atts = re.findall(r"""href=["']([^"']+\.(?:docx?|pdf|xlsx?|wps))["']""", body, re.I)
            dates = re.findall(r"20\d{2}-\d{2}-\d{2}|20\d{2}年\d{1,2}月\d{1,2}日", re.sub(r"<[^>]+>", " ", body))
            out(f"::notice title=merger-probe::칸 {col} 첫 글 HTTP {ra.status_code}({round(clock() - t3, 1)}초, {len(body)}자) · 표 줄 {len(trs)} · 앞 줄 칸 수 {tds}"
                f" · 첨부 {len(atts)}개(확장자 {sorted({a.rsplit('.', 1)[1].lower() for a in atts})}) · 날짜 꼴 {len(dates)}개 · 출입처 이름 든 표 줄 {sum(1 for x in trs if BEAT.search(re.sub(r'<[^>]+>', ' ', x)))}")
            if len(trs) > 1:
                out(f"::notice title=merger-probe::칸 {col} 첫 글 표 둘째 줄 꼴(글자 가림) 「{masked(re.sub(r'\s+', ' ', trs[1]))[:300]}」")
            body_txt = re.sub(r"\s+", " ", re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", body, flags=re.I))
            i = body_txt.find("案件名称")
            if i >= 0:
                out(f"::notice title=merger-probe::칸 {col} 첫 글 '案件名称' 앞뒤 꼴(글자 가림) 「{masked('>' + body_txt[max(0, i - 60):i + 160] + '<')[1:-1]}」")
    # 2차까지: 반독점 2국 화면·업무 시스템 첫 화면에서 '公示·简易·经营者集中' 링크(화면마다 최대 2개) — 3차에서는 건너뜀
    for k, page in enumerate(SAMR_PAGES[:0]):
        host = f"{urlparse(page).scheme}://{urlparse(page).netloc}"
        if robots(get, host, urlparse(page).path or "/", out, clock, seen) is not True:
            continue
        sleep(PAUSE)
        label = "중국 총국 반독점 2국 화면" if k == 0 else "중국 총국 경영자 집중 업무 시스템 첫 화면"
        r = fetch(get, label, page, out, clock, rep)
        links = []
        for href, text in SAMR_LINK.findall((r.text if r is not None and r.status_code == 200 else "") or ""):
            u = urljoin(page, href)
            if urlparse(u).netloc.endswith("samr.gov.cn") and u not in links:
                links.append(u)
        out(f"::notice title=merger-probe::{label}의 '公示·简易·经营者集中' 링크 {len(links)}개 · 경로 {[urlparse(u).path for u in links[:8]]}")
        for i, u in enumerate(links[:2]):
            sleep(PAUSE)
            fetch(get, f"{label} 링크 {i + 1}({urlparse(u).path[:60]})", u, out, clock, rep)
    for label, url, path in PAGES:
        host = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        sleep(PAUSE)
        if robots(get, host, path, out, clock, seen) is not True:
            continue
        sleep(PAUSE)
        fetch(get, label, url, out, clock, rep)
    return rep


if __name__ == "__main__":
    probe()
    sys.exit(0)
