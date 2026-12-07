"""멕시코 환경부(SEMARNAT) 환경영향평가 주간 관보(Gaceta Ecológica) — GitHub 실행에서 닿는지·꼴 첫 확인(12-08 탐침).

왜: 멕시코에서 제철(industria siderúrgica)·석유화학·전력 사업의 환경영향평가(MIA)는 연방 소관이라, 새 신청(PROYECTOS INGRESADOS
AL PEIA)과 결정(RESOLUTIVOS)이 SEMARNAT 주간 관보에 신청인(PROMOVENTE)·사업 이름과 함께 실린다. 포스코 멕시코(알타미라 도금강판)·
현대제철 멕시코 같은 출입처 멕시코 공장의 증설 신청이 여기 먼저 나올 수 있다(유럽 공장 환경영향평가 감시와 같은 취지).

- 호스트마다 robots.txt를 한 번 읽어 쓸 경로(/gobmx/transparencia/, /Gacetas/)를 막는지 본다. 막으면 그 호스트는 더 부르지 않는다.
- 허용되면 관보 목록 화면 한 번, 그 화면의 올해 관보 PDF 가운데 가장 큰 번호 하나만 받는다. 다시 부르지 않는다. 로그인·양식 제출 없음.
- 공개 로그에는 HTTP 상태·걸린 시간·크기·올해 관보 링크 수·가장 큰 번호·PDF 쪽수·글자 수·'PROMOVENTE' 표 머리 수·출입처 영문 이름이
  나온 줄 수(건수만)만 남긴다. 신청인·사업 이름은 찍지 않는다.
"""
from __future__ import annotations

import io
import re
import sys
import time
import urllib.robotparser

LIST_HOST = "https://www.semarnat.gob.mx"
LIST_PATH = "/gobmx/transparencia/gaceta.html"
PDF_HOST = "https://sinat.semarnat.gob.mx:8443"
UA_NAME = "seoul-reporting-radar"
UA = {"User-Agent": f"{UA_NAME} (newsroom research; SEMARNAT Gaceta reachability probe)"}
TIMEOUT = 60
PAUSE = 3.0
GUESS = 4
UP = 8
GUESS_AHEAD = 6
BEAT = re.compile(r"\bPOSCO\b|\bHYUNDAI\b|\bKIA\b|\bHANKOOK\b|\bLG CHEM\b|\bLS CABLE\b|\bSEAH\b|\bHYOSUNG\b|\bMOBIS\b|\bMANDO\b", re.I)
PDF_LINK = re.compile(r"""href=["']([^"']*/Gacetas/archivos(\d{4})/gaceta_(\d+)-(\d{2})\.pdf)["']""", re.I)


def robots_ok(text, path):
    if not isinstance(text, str):
        return None
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(text.splitlines())
    return rp.can_fetch(UA_NAME, path)


def robots(get, host, path, out, clock):
    t0 = clock()
    try:
        r = get(host + "/robots.txt", headers=UA, timeout=TIMEOUT)
        ok = robots_ok(r.text, path) if r.status_code == 200 else (True if 400 <= r.status_code < 500 else None)
        out(f"::notice title=semarnat-probe::{host} robots HTTP {r.status_code}({round(clock() - t0, 1)}초) · {path} 허용 {ok}")
        return ok
    except Exception as e:  # noqa: BLE001
        out(f"::notice title=semarnat-probe::{host} robots {type(e).__name__}({round(clock() - t0, 1)}초)")
        return None


CLAVE = re.compile(r"\b\d{2}[A-Z]{2}\d{4}[A-Z]{1,2}\d{3,5}\b")


def pdf_stats(content):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(content))
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    # 12-08 3차: 2026 관보는 'PROYECTOS INGRESADOS'가 0번 — 꼴을 보려고 표 머리 줄(PROMOVENTE가 든 줄)과 번호 붙은 절 제목 줄만(앞 160자)
    heads = [ln.strip()[:160] for ln in lines if re.search(r"PROMOVENTE", ln, re.I)][:4]
    sections = [ln.strip()[:160] for ln in lines if re.match(r"\s*\d\)\s+[A-ZÁÉÍÓÚÑ]", ln)][:8]
    return {"pages": len(reader.pages), "chars": len(text), "promovente": len(re.findall(r"PROMOVENTE", text, re.I)),
            "claves": len(CLAVE.findall(text)), "heads": heads, "sections": sections,
            "ingresados": len(re.findall(r"PROYECTOS INGRESADOS", text, re.I)), "resolutivos": len(re.findall(r"RESOLUTIVOS", text, re.I)),
            "beatLines": sum(1 for ln in lines if BEAT.search(ln)), "siderurg": len(re.findall(r"sider[úu]rgic", text, re.I))}


def probe(get=None, out=print, clock=time.monotonic, sleep=time.sleep, year=None, week=None):
    if get is None:
        import requests
        get = requests.get
    year = year or time.gmtime().tm_year
    rep, links = {}, []
    # 12-08 1차(#1564 수동 실행): www.semarnat.gob.mx robots.txt가 목록 화면(/gobmx/transparencia/gaceta.html)을 막음 — 목록은 읽지 않고,
    # 관보 PDF 호스트(sinat.semarnat.gob.mx:8443)는 그 호스트 robots.txt를 따로 본다(호스트마다 따름)
    if robots(get, LIST_HOST, LIST_PATH, out, clock) is True:
        sleep(PAUSE)
        t0 = clock()
        try:
            r = get(LIST_HOST + LIST_PATH, headers=UA, timeout=TIMEOUT)
            links = [(m.group(1), int(m.group(3))) for m in PDF_LINK.finditer(r.text or "") if int(m.group(2)) == year]
            out(f"::notice title=semarnat-probe::목록 HTTP {r.status_code}({round(clock() - t0, 1)}초, {len(r.content or b'')}바이트) · 관보 PDF 링크 전체 "
                f"{len(PDF_LINK.findall(r.text or ''))} · {year}년 {len(links)} · 가장 큰 번호 {max((n for _, n in links), default=None)}")
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=semarnat-probe::목록 {type(e).__name__}")
    rep["links"] = len(links)
    if robots(get, PDF_HOST, "/Gacetas/", out, clock) is not True:
        return rep
    found = None
    if links:
        href = max(links, key=lambda x: x[1])[0]
        url = href if href.startswith("http") else PDF_HOST + href if href.startswith("/Gacetas") else href
    else:
        # 목록 화면에 링크가 없으면(화면이 나중에 불러옴) 올해 번호를 이번 주부터 거꾸로 최대 GUESS번 — 처음 200인 것
        url = None
        week = week or int(time.strftime("%V", time.gmtime()))
        for n in range(week + GUESS_AHEAD, max(week - GUESS, 0), -1):   # 번호는 ISO 주보다 몇 앞설 수 있다(2025: 6월 말 주가 29호)
            sleep(PAUSE)
            cand = f"{PDF_HOST}/Gacetas/archivos{year}/gaceta_{n:04d}-{year % 100:02d}.pdf"
            try:
                rr = get(cand, headers=UA, timeout=TIMEOUT)
            except Exception as e:  # noqa: BLE001
                out(f"::notice title=semarnat-probe::번호 {n} {type(e).__name__}")
                break
            out(f"::notice title=semarnat-probe::번호 {n} HTTP {rr.status_code}")
            if rr.status_code == 200:
                url, found = cand, rr          # 받은 PDF를 그대로 쓴다(두 번 받지 않음)
                break
        if not url:
            return rep
    t1 = clock()
    if found is not None:
        r2 = found
    else:
        sleep(PAUSE)
        try:
            r2 = get(url, headers=UA, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            out(f"::notice title=semarnat-probe::관보 PDF {type(e).__name__}")
            return rep
    info = f"관보 PDF HTTP {r2.status_code}({round(clock() - t1, 1)}초, {len(r2.content or b'')}바이트, 종류 {str((getattr(r2, 'headers', None) or {}).get('Content-Type', ''))[:40]})"
    try:
        st = pdf_stats(r2.content) if r2.status_code == 200 else {}
    except Exception as e:  # noqa: BLE001
        st = {"error": type(e).__name__}
    out(f"::notice title=semarnat-probe::{info} · { {k: v for k, v in st.items() if k not in ('heads', 'sections')} }")
    for h in st.get("heads") or []:
        out(f"::notice title=semarnat-probe::표 머리 줄 「{h}」")
    for h in st.get("sections") or []:
        out(f"::notice title=semarnat-probe::절 제목 줄 「{h}」")
    rep["pdf"] = st
    # 가장 큰 번호 찾기: 찾은 번호 위로 이어서 최대 UP번(404 나오면 멈춤) — 있는 번호만 찍는다
    m = re.search(r"gaceta_(\d+)-(\d{2})\.pdf$", url or "")
    if m:
        n0, yy, last = int(m.group(1)), m.group(2), int(m.group(1))
        for n in range(n0 + 1, n0 + 1 + UP):
            sleep(PAUSE)
            try:
                rr = get(f"{PDF_HOST}/Gacetas/archivos{year}/gaceta_{n:04d}-{yy}.pdf", headers=UA, timeout=TIMEOUT, stream=True)
                code = rr.status_code
                if hasattr(rr, "close"):
                    rr.close()
            except Exception as e:  # noqa: BLE001
                out(f"::notice title=semarnat-probe::위 번호 {n} {type(e).__name__}")
                break
            if code != 200:
                break
            last = n
        out(f"::notice title=semarnat-probe::올해 관보 번호 — 찾은 {n0}에서 위로 있는 가장 큰 번호 {last}(최대 {UP}번 확인)")
        rep["last"] = last
    return rep


if __name__ == "__main__":
    probe()
    sys.exit(0)
