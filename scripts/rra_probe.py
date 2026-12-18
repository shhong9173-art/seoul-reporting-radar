"""국립전파연구원(RRA) 적합성평가(전파인증) — GitHub 실행에서 닿는지·꼴 첫 확인(12-18 탐침).

왜: 12-16 경쟁지 단독 「현대차, 로봇 두뇌 모델 'RION' 첫 전파인증…대량생산 기반 확보」는 적합성평가(KC 전파인증) 공개 기록이 출처다.
레이더에는 이 원천이 없다(역추적 '같은 회사 항목만'). 전파를 쓰는 새 기기(로봇·차량 통신 모듈·스마트키·충전기·레이더 센서)는 출시 전에
적합성평가를 받고, 인증 기록(상호·기기명·모델명·인증일·인증번호)이 공개된다.

두 갈래를 본다(GET만, 로그인·양식 전송 없음, robots.txt가 막으면 그 갈래는 더 부르지 않음):
- 국립전파연구원 누리집: 첫 화면에서 '적합성평가·인증현황' 메뉴 링크를 찾아 최대 3쪽 — 상태·크기·양식(방법·입력 칸 이름)·표 줄 수·
  출입처 이름(현대·기아·모비스·만도) 든 줄 수(건수만)·쪽 넘김 변수 이름, 첫 줄 꼴(글자 x로 가림).
- 공공데이터포털 파일데이터 15179424(「국립전파연구원_적합성평가 현황」, 12-04 등록·수시 자동 갱신): 상세 쪽의 파일 이름·내려받기
  식별자·수정일, 파일 앞 4KB(열 이름 줄 — 열 낱말이 있을 때만)와 끝 16KB(날짜만 — 가장 늦은 인증일로 갱신 주기를 본다)를 Range로.
공개 로그: 상태·크기·건수·경로·열 이름·날짜만. 저장 안 함.
"""
from __future__ import annotations

import re
import sys
import time
import urllib.robotparser
from urllib.parse import urljoin, urlparse

RRA = "https://www.rra.go.kr"
DGK = "https://www.data.go.kr"
DATASET = "/data/15179424/fileData.do"
UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; radio certification list reachability probe)"}
TIMEOUT = 40
PAUSE = 3.0
ANCHOR = re.compile(r"""<a\b[^>]*href=["']([^"'#]+)["'][^>]*>([\s\S]{0,300}?)</a>""", re.I)
# 12-18 첫 탐침: 첫 화면 메뉴 38개 중 앞 3개(안내·양식 쪽)만 읽었다. 둘째 탐침은 목록·검색 쪽을 직접 본다
TARGETS = ("/ko/license/A_b_newlist.do", "/ko/license/A_c_search.do", "/ko/license/A_d_list.do", "/ko/license/S_c_search.do",
           "/ko/license/disposal_list.do")
WORDS = re.compile(r"적합성\s*평가|인증\s*현황|적합\s*인증|적합\s*등록|인증\s*검색|자기\s*적합\s*확인")
BEAT = re.compile(r"현대|기아|모비스|만도|HYUNDAI|KIA\b|MOBIS|MANDO", re.I)
FORM = re.compile(r"<form\b([^>]*)>([\s\S]*?)</form>", re.I)
INPUT = re.compile(r"<(?:input|select|textarea)\b[^>]*\bname=[\"']([^\"']+)[\"']", re.I)
DATE = re.compile(r"\b(20\d{2})[-./]?(0[1-9]|1[0-2])[-./]?(0[1-9]|[12]\d|3[01])\b")
COLUMN_WORDS = re.compile(r"모델|인증|업체|상호|번호|품목|기자재|제조|일자")


def robots_ok(text, path):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA_NAME, path)


def masked(html):
    return re.sub(r">([^<]*)<", lambda m: ">" + re.sub(r"[^\W\d_]", "x", m.group(1)) + "<", html)


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def shape(html):
    rows = re.findall(r"<tr\b[\s\S]*?</tr>", html, re.I)
    body = [x for x in rows if re.search(r"<td\b", x, re.I)]
    forms = []
    for attrs, inner in FORM.findall(html):
        method = (re.search(r"method=[\"']?(\w+)", attrs, re.I) or [None, "get"])[1].lower()
        action = (re.search(r"action=[\"']([^\"']*)", attrs, re.I) or [None, ""])[1]
        if "CommonSatisfactionSvl" in action:   # 쪽마다 붙는 만족도 조사 양식
            continue
        forms.append({"method": method, "action": urlparse(action).path[:80], "inputs": sorted(set(INPUT.findall(inner)))[:24]})
    pages = sorted(set(re.findall(r"[?&]((?:page|pageIndex|cpage|currentPage|pageNo|curPage)[A-Za-z_]*)=\d+", html)))
    js = sorted(set(re.findall(r"(?:href=[\"']javascript:|onclick=[\"'])\s*([A-Za-z_][\w.]*)\(", html)))[:12]
    heads = [plain(h)[:20] for h in re.findall(r"<th\b[^>]*>([\s\S]*?)</th>", html, re.I)][:16]   # 표 머리(화면 낱말)
    dates = sorted({"-".join(d) for x in body for d in DATE.findall(plain(x))})
    first = re.sub(r"\s+", " ", body[0])[:400] if body else ""
    return {"bytes": len(html), "rows": len(body), "beatRows": sum(1 for x in body if BEAT.search(plain(x))),
            "dated": sum(1 for x in body if DATE.search(plain(x))), "dateRange": [dates[0], dates[-1]] if dates else [],
            "heads": heads, "forms": forms[:4], "pageParams": pages, "jsCalls": js}, masked(first)


def _get(get, url, out, tag, **kw):
    try:
        return get(url, headers={**UA, **kw.pop("headers", {})}, timeout=TIMEOUT, **kw)
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=rra-probe::{tag} {type(e).__name__}")
        return None


def first_bytes(r, n):
    """흘려 받기(stream)로 앞 n바이트만 읽고 닫는다 — 서버가 Range를 무시하고 파일 전체(수백 MB)를 줘도 더 받지 않는다."""
    try:
        if hasattr(r, "iter_content"):
            buf = b""
            for chunk in r.iter_content(chunk_size=4096):
                buf += chunk or b""
                if len(buf) >= n:
                    break
            return buf[:n]
        return (getattr(r, "content", b"") or b"")[:n]
    finally:
        close = getattr(r, "close", None)
        if close:
            close()


MAX_DELAY = 5.0   # 12-18: rra.go.kr robots.txt의 Crawl-delay 86400초를 탐침이 보지 않고 쪽을 여러 개 읽었다 — 요청 간격이 이보다 길면 더 부르지 않는다


def crawl_delay(text):
    rp = urllib.robotparser.RobotFileParser()
    rp.parse((text or "").splitlines())
    d = rp.crawl_delay(UA_NAME)
    return float(d) if d is not None else None


def robots(get, host, paths, out, clock):
    t0 = clock()
    r = _get(get, host + "/robots.txt", out, f"{urlparse(host).netloc} robots")
    if r is None:
        return None
    delay = crawl_delay(r.text) if r.status_code == 200 and isinstance(r.text, str) else None
    if r.status_code == 200:
        oks = {p: robots_ok(r.text, p) for p in paths}
    else:
        oks = {p: (True if 400 <= r.status_code < 500 else None) for p in paths}
    if delay is not None and delay > MAX_DELAY:
        oks = {p: False for p in paths}
    out(f"::notice title=rra-probe::{urlparse(host).netloc} robots HTTP {r.status_code}({round(clock() - t0, 1)}초) · 허용 {oks}"
        f"{f' · 요청 간격 {delay:g}초 — 더 부르지 않음' if delay is not None and delay > MAX_DELAY else ''}")
    return oks


def probe_rra(get, out, clock, sleep):
    rep = {}
    oks = robots(get, RRA, ["/", "/ko/"], out, clock)
    rep["robots"] = oks
    if not oks or not all(v is True for v in oks.values()):
        return rep
    links = []
    for home in ("/ko/index.do", "/"):   # 한국어 첫 화면이 없거나 메뉴 링크가 안 보이면 뿌리 주소 한 번
        sleep(PAUSE)
        t1 = clock()
        r = _get(get, RRA + home, out, f"첫 화면 {home}")
        if r is None:
            continue
        html = r.text or ""
        for href, text in ANCHOR.findall(html):
            u = urljoin(RRA + "/ko/", href)
            if urlparse(u).netloc.endswith("rra.go.kr") and (WORDS.search(plain(text)) or "license" in urlparse(u).path.lower()) and u not in links:
                links.append(u)
        out(f"::notice title=rra-probe::첫 화면 {home} HTTP {r.status_code}({round(clock() - t1, 1)}초, {len(html)}자) · 적합성평가 메뉴 링크 {len(links)}개 · "
            f"경로 {[urlparse(u).path + ('?' + urlparse(u).query if urlparse(u).query else '') for u in links[:10]]}")
        if links:
            break
    rep["links"] = links
    rep["pages"] = []
    known = {urlparse(u).path for u in links}
    targets = [RRA + t for t in TARGETS if t in known] or links[:3]
    for u in targets:
        sleep(PAUSE)
        t2 = clock()
        rr = _get(get, u, out, urlparse(u).path)
        if rr is None:
            continue
        st, first = shape(rr.text or "") if rr.status_code == 200 else ({}, "")
        rep["pages"].append({"path": urlparse(u).path, "status": rr.status_code, **st})
        out(f"::notice title=rra-probe::{urlparse(u).path} HTTP {rr.status_code}({round(clock() - t2, 1)}초) · {st}")
        if first:
            out(f"::notice title=rra-probe::{urlparse(u).path} 첫 줄 꼴(글자 가림) 「{first}」")
    return rep


DOWNLOAD = re.compile(r"\b(FILE_\d{6,})\b")   # 상세 쪽에 보이는 첨부 식별자(atchFileId 꼴) — 없으면 내려받기 함수 꼴만 적고 멈춘다
DETAIL_SN = re.compile(r"fileDetailSn[\"'=:,\s]+[\"']?(\d{1,3})", re.I)
FILE_NAME = re.compile(r"([^<>\"'/\\]{2,120}\.(?:csv|xlsx?|zip))", re.I)
FN_CALL = re.compile(r"(fn_\w*[Dd]own\w*)\(([^)]{0,200})\)")
ODCLOUD = re.compile(r"api\.odcloud\.kr/api/(\d+)/v1/(uddi:[0-9a-f-]{10,})", re.I)


def probe_data_go_kr(get, out, clock, sleep):
    rep = {}
    oks = robots(get, DGK, [DATASET, "/cmm/cmm/fileDownload.do"], out, clock)
    rep["robots"] = oks
    if not oks or oks.get(DATASET) is not True:
        return rep
    sleep(PAUSE)
    t1 = clock()
    r = _get(get, DGK + DATASET, out, "파일데이터 상세")
    if r is None:
        return rep
    html = r.text or ""
    ids = sorted(set(DOWNLOAD.findall(html)))
    sns = sorted(set(DETAIL_SN.findall(html)))
    names = sorted({n.strip() for n in FILE_NAME.findall(html) if "국립전파연구원" in n or "적합성" in n})[:5]
    calls = sorted({f"{f}({a.strip()[:120]})" for f, a in FN_CALL.findall(html)})[:5]
    if not calls:   # 12-18 첫 탐침: fn_*down* 꼴이 없었다 — 쪽에서 부르는 함수 이름(다운로드 단추 꼴)만 적는다
        calls = sorted({f for f in re.findall(r"(?:href=[\"']javascript:|onclick=[\"'])\s*([A-Za-z_][\w.]*)\(", html)
                        if re.search(r"down|file|excel|csv", f, re.I)})[:8]
    od = sorted(set(ODCLOUD.findall(html)))[:3]
    mod = re.search(r"수정일[\s\S]{0,80}?(20\d{2}-\d{2}-\d{2})", plain(html))
    size = re.search(r"(?:파일\s*크기|용량)[\s\S]{0,40}?([\d.,]+\s*(?:KB|MB|GB|Byte|bytes))", plain(html), re.I)
    rep.update({"status": r.status_code, "fileIds": ids, "detailSn": sns, "names": names, "calls": calls, "odcloud": od,
                "modified": mod and mod.group(1), "size": size and size.group(1)})
    out(f"::notice title=rra-probe::파일데이터 상세 HTTP {r.status_code}({round(clock() - t1, 1)}초, {len(html)}자) · 파일 식별자 {ids[:3]} · 상세 번호 {sns[:3]}"
        f" · 파일 이름 {names} · 수정일 {rep['modified']} · 크기 {rep['size']} · 내려받기 함수 {calls} · odcloud {od}")
    if not ids or oks.get("/cmm/cmm/fileDownload.do") is not True:
        return rep
    url = f"{DGK}/cmm/cmm/fileDownload.do?atchFileId={ids[0]}&fileDetailSn={(sns or ['1'])[0]}&insertDataPrcus=N"
    sleep(PAUSE)
    t2 = clock()
    h = _get(get, url, out, "파일 앞 4KB", headers={"Range": "bytes=0-4095"}, stream=True)
    if h is None:
        return rep
    total = None
    cr = (h.headers or {}).get("Content-Range") or ""
    m = re.search(r"/(\d+)$", cr)
    if m:
        total = int(m.group(1))
    head = _decode(first_bytes(h, 4096))
    line = head.splitlines()[0] if head else ""
    cols = [c.strip().strip('"') for c in line.split(",")] if COLUMN_WORDS.search(line) else []
    rep.update({"download": h.status_code, "total": total, "columns": cols, "type": (h.headers or {}).get("Content-Type")})
    out(f"::notice title=rra-probe::파일 앞 HTTP {h.status_code}({round(clock() - t2, 1)}초) · 형식 {rep['type']} · 전체 {total}바이트 · "
        f"열 {cols if cols else '(열 낱말 없음 — 꼴만: ' + masked('>' + line[:120] + '<') + ')'}")
    if not total or h.status_code != 206:
        return rep
    sleep(PAUSE)
    t3 = clock()
    tail = _get(get, url, out, "파일 끝 16KB", headers={"Range": f"bytes={max(0, total - 16384)}-{total - 1}"}, stream=True)
    if tail is None:
        return rep
    if tail.status_code != 206:
        out(f"::notice title=rra-probe::파일 끝 HTTP {tail.status_code} — 범위 요청을 안 받아 더 읽지 않음")
        first_bytes(tail, 0)
        return rep
    txt = _decode(first_bytes(tail, 16384))
    dates = sorted({"-".join(d) for d in DATE.findall(txt)})
    rep.update({"tailDates": dates[-3:], "tailLines": txt.count("\n")})
    out(f"::notice title=rra-probe::파일 끝 HTTP {tail.status_code}({round(clock() - t3, 1)}초) · 줄 {txt.count(chr(10))} · 날짜 가장 늦은 셋 {dates[-3:]}"
        f" · 가장 이른 {dates[:1]}")
    return rep


def _decode(b):
    for enc in ("utf-8-sig", "cp949"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", "replace")


def probe(get=None, out=print, clock=time.monotonic, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    return {"rra": probe_rra(get, out, clock, sleep), "data": probe_data_go_kr(get, out, clock, sleep)}


if __name__ == "__main__":
    probe()
    sys.exit(0)
