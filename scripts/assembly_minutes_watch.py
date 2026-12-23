"""국회 회의록 — 출입 업종 상임위(산자중기위·기후에너지환경노동위·국토위·재경위·정무위, 소위 포함) 회의록과 국정감사 회의록에
출입처 이름이 나온 대목(기자 전용 저장소 assembly-minutes).

- 왜: 11-18 기자 '자료 더 긁어올 곳'. 지방의회 회의록(council_watch.py)은 있었지만 국회 회의록은 없었다. 상임위·소위 회의록에는
  장관·차관·증인의 답변이 그대로 남고, 기사로 다 나오지 않는다(11-09 산자중기위 회의록: 현대자동차그룹 새만금 9조원 투자와 로봇 실증 질의).
- 원천: 열린국회정보 Open API(키 ASSEMBLY_API_KEY — 국회 법안 감시와 같은 키).
  · 위원회 회의록 `ncwgseseafwbuheph`(DAE_NUM=22·CONF_DATE=날짜, 안건(SUB_NAME)마다 한 줄 — CONFER_NUM으로 묶음)
  · 국정감사 회의록 `VCONFAPIGCONFLIST`(ERACO=제22대, 최신이 앞)
  · 회의록 PDF `record.assembly.go.kr/assembly/viewer/minutes/download/pdf.do?id=…`(robots.txt 없음 — 11-18 탐침: 404)
  11-18 탐침: 회의일 뒤 며칠 안에 올라온다(11-13 회의가 11-18에 보임). 화면(xml.do)은 그림이라 글자가 없고, PDF는 pdfminer로 띄어쓰기까지 뽑힌다
  (pypdf는 띄어쓰기가 사라졌다). 발언자는 '◯' 표시 뒤(◯산업통상부장관 김정관).
- 날마다 최근 21일 회의일을 하루씩 묻고(21번), 국정감사 회의록 최신 100줄을 한 번 묻는다. 지켜보는 위원회의 새 회의록만 PDF를 받아
  출입처 이름(지방의회 회의록과 같은 이름 규칙 + '현대차·기아')의 앞뒤 150자를 발언자·쪽과 함께 3곳까지 남긴다(한 실행 30개).
- 등급: 회사 이름 앞뒤 60자 안에 불법·과징금·고발·수사·담합·오염·사고·사망·산재·폐쇄·철수·매각·감산·가동 중단·구조조정·하청·리콜·결함·증설·이전 등이
  있고 회의일이 14일 안이면 A, 아니면 C(화면에서 접음 — show_all=true). 국정감사처럼 늦게 읽은 옛 회의는 사건 낱말이 있어도 C.
- 국정감사 서면질의·답변서(11-18 기자 '2번 시작해'): 국정감사 회의록마다 부록 `VCONFATTAPPENDIXLIST`(필수 CONF_ID)에 '[서면질의·답변서]' PDF가
  하나 붙는다 — 의원이 서면으로 묻고 피감기관이 서면으로 답한 것(회의장 발언에 없는 자료). 11-18 탐침: 2025년 국정감사 것은 다 올라와 있고
  2026년(10월) 것은 아직 없음. 2025 산자중기위 10-29(중기부) 부록 154MB·963쪽·받기 406초, pdftotext 1.8초·44만 자(쪽 일부는 그림·흐린 글자 인식).
  지켜보는 위원회 국정감사(최근 200일)마다 부록이 올라왔는지 날마다 묻고, 새 부록은 한 실행 2개까지 받아 출입처 이름 대목을 서면질의 의원·기관과 함께
  남긴다. 서면 답변은 회의 뒤 처음 공개되는 문서라 회의일이 지나도 사건 낱말이 있으면 A.
- 의원 질의는 주장이다 — 정부 답변·회사 확인. 회의록 공개일과 회의일이 다르다. 조회 실패는 미확인(0건 아님).
"""
from __future__ import annotations

import datetime as dt
import io
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import council_watch as cw  # noqa: E402  (출입처 이름 규칙 TERMS)

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "assembly_minutes/v1"
API = "https://open.assembly.go.kr/portal/openapi/"
COMMITTEE = "ncwgseseafwbuheph"     # 위원회 회의록
AUDIT = "VCONFAPIGCONFLIST"         # 국정감사 회의록
PDF = "https://record.assembly.go.kr/assembly/viewer/minutes/download/pdf.do?id={}"
UA = {"User-Agent": "Mozilla/5.0 seoul-reporting-radar (reporter research; National Assembly minutes)"}
DAE, ERACO = "22", "제22대"
# 출입 업종 상임위(소위원회는 이름이 '위원회 이름 + 소위 이름'으로 온다 — 앞이 같으면 같이 본다)
WATCH = ("산업통상자원중소벤처기업위원회", "기후에너지환경노동위원회", "국토교통위원회", "재정경제기획위원회", "정무위원회")
LOOKBACK_DAYS = 21
AUDIT_DAYS = 75
DETAIL_BUDGET = 30
RECENT_DAYS = 14
KEEP_DAYS = 180
SNIPS = 3
WIDTH = 150
NEAR = 60
PAUSE = 0.5
NO_DATA = "INFO-200"
RULES_V = 2   # 2(11-18): 줄바꿈을 붙여 이름 찾기 — 바뀌면 받은 회의록을 다시 읽는다
APPENDIX = "VCONFATTAPPENDIXLIST"   # 회의록별 부록(필수 CONF_ID) — 국정감사 회의록마다 '[서면질의·답변서]' PDF
APX_DAYS = 200
# 국정감사 결과보고서·시정 및 처리요구 처리결과보고서(11-18 기자 '추천대로'): 위원회마다(결과) · 기관마다(처리결과) PDF 한 개(likms.assembly.go.kr).
# 11-18 탐침: 결과 358건·처리결과 960건(2000년~), 2025년도 결과보고서는 2026년 3월 채택분이 올라와 있고 처리결과보고서는 기관마다 차례로 올라온다
# (산자중기위 2025년도 처리결과는 아직 목록에 없음). 정무위 2025 결과보고서 1.2MB·217쪽. 처리결과 PDF 주소가 파일 대신 HTML(387바이트)을 주는 것도 있다.
REPORT_LISTS = (("AUDITREPORTRESULT", "국정감사 결과보고서"), ("AUDITREPORTVISIBILITY", "국정감사 처리결과보고서"))
REP_BUDGET = 4
REP_WAIT_DAYS = 30
APX_BUDGET = 2
APX_MAX = 400 * 1024 * 1024
APX_TIMEOUT = 900
# 서면질의서 머리: '2025.10.29 중소벤처기업부 국감 서면질의서 (박형수 의원)', 목차 '◯강승규 위원'(흐린 글자 인식으로 띄어쓰기가 섞인다)
# '◯최저임금위원회'(피감기관 목차)를 '최저임금 의원'으로 읽은 일(11-18 탐침 — 2025 기후노동위 10-27 부록) — 위원 뒤에 회·장이 오면 사람 아님
APX_WHO = re.compile(r"서\s*면\s*질\s*의\s*서?\s*\(\s*([가-힣]{2,4})\s*의\s*원\s*\)|◯\s*([가-힣]{2,4})\s*위\s*원(?!\s*[회장])")
APX_ORG = re.compile(r"\d{4}\s*\.\s*\d{1,2}\s*\.\s*\d{1,2}\.?\s+([가-힣A-Za-z·]{2,30}?)\s*국\s*감\s*서\s*면\s*질\s*의\s*서")
NOT_POSTED = "등록되지 않았습니다"   # 회의록 PDF 주소가 파일 대신 돌려주는 알림(원본 파일 아직 안 올라옴)
# 12-08부터 GitHub에서 record.assembly.go.kr 회의록 PDF 받기가 ConnectTimeout(사이트에 아예 닿지 않음) — 세 번 만에 '넘김'으로
# 처리돼 그 회의록을 영영 안 읽었다(12-11 확인: 57869·57820·57357). 닿지 않는 건 회의록 탓이 아니므로 세 번 넘김에 세지 않고,
# 한 실행에서 한 번 닿지 않으면 나머지도 받지 않고(실행마다 120초씩 기다림) 다음 실행으로 미룬다.
PDF_TIMEOUT = (20, 120)   # (연결, 읽기) 초
UNREACH_V = 1   # 1(12-11): 닿지 않아 넘긴 위원회 회의록을 한 번 다시 대기열에 넣는다


def unreachable(e):
    """사이트에 닿지 못한 오류(연결 거부·연결 시간 초과·이름 풀이 실패)인가 — 읽기 시간 초과·HTTP 오류·PDF 아님은 아니다."""
    names = {c.__name__ for c in type(e).__mro__}
    if "ReadTimeout" in names:
        return False
    return bool(names & {"ConnectTimeout", "ConnectionError"})
# 출입처 이름: 지방의회 회의록과 같은 규칙 + 국회에서 흔한 '현대차·기아'
# HL만도: 지방의회 규칙의 '만도' 홀로 쓰기는 국회 회의록에서 조사 '~만도'(11-18 첫 실행 'AIDC만도 18.4GW')를 잡았다 —
# 'HL만도·에이치엘만도'와, 앞이 글자·숫자가 아니고 뒤에 공장·노조 같은 낱말이 붙은 '만도'만.
MANDO = r"(?:HL|에이치엘)\s?만\s?도|(?<![가-힣A-Za-z0-9])만도(?=\s?(?:평택|익산|원주|공장|노조|지회|하청|사측|노동자|협력사|모빌리티))"
TERMS = [(c, re.compile(MANDO if c == "HL만도" else p)) for _t, c, p in cw.TERMS]
TERMS.append(("기아", re.compile(r"(?:현대차|현대자동차)\s?[·,및와과]\s?기아(?![가-힣])")))
A_WORDS = re.compile(r"불법|위반|행정처분|과징금|과태료|고발|수사|압수수색|담합|특혜|오염|(?<!우수)유출|누출|악취|사고|사망|산재|산업재해|중대재해|화재|폭발"
                     r"|폐쇄|철수|매각|감산|가동\s?중단|생산\s?중단|구조조정|희망퇴직|불법\s?파견|하청|체불|리콜|결함|증설|신설"
                     r"|(?:공장|본사|사업장|라인|설비|생산)\s?이전|특별\s?(?:감독|감사|점검)")
SPEAKER = re.compile(r"◯\s*(\S+(?:[ \t]+\S+)?)")


def tidy(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def meeting_label(committee, kind):
    """'조세소위원회'+'위원회 회의록' → '조세소위원회 회의록'(위원회를 되풀이하지 않음). 국정감사 회의록은 그대로."""
    c, k = tidy(committee), tidy(kind)
    if c.endswith("위원회") and k.startswith("위원회 "):
        k = k[len("위원회 "):]
    return f"{c} {k}".strip()


def watched(name):
    return any(str(name or "").startswith(w) for w in WATCH)


def pdf_id(url):
    m = re.search(r"[?&]id=(\d+)", str(url or ""))
    return m.group(1) if m else None


def call(get, key, code, **params):
    """(줄들, 전체 건수, 오류). '해당하는 데이터가 없습니다'(INFO-200)는 오류가 아니라 0줄."""
    try:
        r = get(API + code, params={"KEY": key, "Type": "json", "pIndex": params.pop("pIndex", 1), "pSize": params.pop("pSize", 100), **params},
                headers=UA, timeout=40)
        j = r.json()
    except Exception as e:  # noqa: BLE001 — 주소에 키가 있어 주소는 찍지 않는다
        return [], 0, type(e).__name__
    blk = j.get(code) if isinstance(j, dict) else None
    if not blk:
        res = (j or {}).get("RESULT") or {}
        return ([], 0, None) if res.get("CODE") == NO_DATA else ([], 0, f"{res.get('CODE') or '?'} {str(res.get('MESSAGE') or '')[:30]}")
    head = blk[0].get("head", []) if blk else []
    total = next((h.get("list_total_count") for h in head if isinstance(h, dict) and "list_total_count" in h), 0)
    rows = blk[1].get("row", []) if len(blk) > 1 else []
    return [x for x in rows if isinstance(x, dict)], int(total or 0), None


# 12-13: 목록 조회가 원천 서버 연결 끊김(ConnectionError·시간 초과)이면 그날 목록을 통째로 놓치고 감시가 '일부 실패'가 됐다 —
# LIST_RETRY_WAIT초 쉬고 한 번 더 묻는다. 서버가 아예 죽은 날 오래 붙잡지 않게 실행당 LIST_RETRIES번까지.
LIST_RETRY_WAIT = 10
LIST_RETRIES = 2
TRANSIENT = ("ConnectionError", "ConnectTimeout", "ReadTimeout", "Timeout", "ChunkedEncodingError", "RemoteDisconnected")
# 12-23: 열린국회정보에 아예 닿지 않는 실행(12-20~12-23 일곱 번)은 21일치 목록을 하나씩 40초씩 기다려 18분을 쓰고 실패했다.
# 목록 조회가 LIST_OUTAGE_STOP번 잇달아 '닿지 않음'(연결 시간 초과·연결 실패)이면 남은 날짜와 국정감사 목록은 묻지 않고 건너뛴다.
# 결과는 전과 같이 '실패·이전 결과 유지'이고, 건너뛴 날짜는 까닭에 따로 센다.
LIST_OUTAGE_STOP = 3
UNREACH_ERRS = ("ConnectTimeout", "ConnectionError")


def meetings(get, key, now, sleep=time.sleep):
    """지켜보는 위원회의 회의록 [{pid, kind, committee, meeting, date, agenda, url}], 오류 목록."""
    out, errors = {}, []
    retries = [LIST_RETRIES]
    down = [0]   # 잇달아 '닿지 않음'으로 끝난 목록 조회 수
    skip = f"건너뜀(앞 {LIST_OUTAGE_STOP}번 연결 안 됨)"

    def ask(*a, **kw):
        if down[0] >= LIST_OUTAGE_STOP:
            return [], 0, skip
        rows, total, err = call(get, key, *a, **kw)
        if err in TRANSIENT and retries[0] > 0:
            retries[0] -= 1
            sleep(LIST_RETRY_WAIT)
            rows, total, err = call(get, key, *a, **kw)
        down[0] = down[0] + 1 if err in UNREACH_ERRS else 0
        return rows, total, err

    for back in range(LOOKBACK_DAYS):
        day = (now.date() - dt.timedelta(days=back)).isoformat()
        page = 1
        while True:
            rows, total, err = ask(COMMITTEE, DAE_NUM=DAE, CONF_DATE=day, pIndex=page)
            if err != skip:
                sleep(PAUSE)
            if err:
                errors.append(f"{day[5:]}:{err}")
                break
            for x in rows:
                pid = pdf_id(x.get("PDF_LINK_URL"))
                if not pid or not watched(x.get("COMM_NAME")):
                    continue
                m = out.setdefault(pid, {"pid": pid, "kind": "위원회 회의록", "committee": tidy(x.get("COMM_NAME")), "meeting": tidy(x.get("TITLE")),
                                         "date": str(x.get("CONF_DATE") or day).replace("-", ""), "agenda": [], "url": PDF.format(pid)})
                sub = tidy(x.get("SUB_NAME"))
                if sub and sub not in m["agenda"] and len(m["agenda"]) < 6:
                    m["agenda"].append(sub)
            if page * 100 >= total or not rows:
                break
            page += 1
    rows, _total, err = ask(AUDIT, ERACO=ERACO)
    if err:
        errors.append(f"국정감사:{err}")
    since = (now.date() - dt.timedelta(days=AUDIT_DAYS)).isoformat()
    apx_since = (now.date() - dt.timedelta(days=APX_DAYS)).isoformat()
    audits = {}
    for x in rows:
        cid = tidy(x.get("CONF_ID"))
        if cid and watched(x.get("CMIT_NM")) and str(x.get("CONF_DT") or "") >= apx_since:
            audits.setdefault(cid, {"cid": cid, "committee": tidy(x.get("CMIT_NM")), "date": str(x.get("CONF_DT") or "").replace("-", "")[:8],
                                    "meeting": tidy(f"{x.get('ERACO') or ''} {x.get('SESS') or ''} 국정감사")})
    for x in rows:
        pid = pdf_id(x.get("DOWN_URL"))
        if not pid or not watched(x.get("CMIT_NM")) or str(x.get("CONF_DT") or "") < since:
            continue
        out.setdefault(pid, {"pid": pid, "kind": "국정감사 회의록", "committee": tidy(x.get("CMIT_NM")),
                             "meeting": tidy(f"{x.get('ERACO') or ''} {x.get('SESS') or ''} 국정감사"), "date": str(x.get("CONF_DT") or "").replace("-", ""),
                             "agenda": [], "url": PDF.format(pid)})
    return (sorted(out.values(), key=lambda m: (m["kind"] != "위원회 회의록", -int(m["date"] or 0))), errors,   # 위원회 회의록 최신부터, 그다음 국정감사
            sorted(audits.values(), key=lambda a: a["date"], reverse=True))


def pdf_text(raw):
    """PDF → 글자(쪽 사이 \\f). pdfminer — pypdf는 이 회의록의 띄어쓰기를 잃는다(11-18 탐침)."""
    from pdfminer.high_level import extract_text
    return extract_text(io.BytesIO(raw))


def apx_download(url, get=None):
    """부록 PDF를 임시 파일로 받는다(크다 — 2025 산자중기위 154MB). 파일 경로. 파일이 아직 없다는 알림이면 ValueError('아직')."""
    if get is None:
        import requests
        get = requests.get
    r = get(url, headers=UA, timeout=APX_TIMEOUT, stream=True)
    n = 0
    f = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    try:
        with f:
            for ch in r.iter_content(1 << 20):
                n += len(ch)
                if n > APX_MAX:
                    raise ValueError("파일이 큼")
                f.write(ch)
    except Exception:
        os.unlink(f.name)
        raise
    with open(f.name, "rb") as g:
        head = g.read(600)
    if not head.startswith(b"%PDF"):
        os.unlink(f.name)
        raise ValueError("아직" if NOT_POSTED in head.decode("utf-8", "ignore") else f"PDF 아님 HTTP {getattr(r, 'status_code', '?')}")
    return f.name


def apx_text(path):
    """부록 PDF → 글자(쪽 사이 \\f). pdftotext — 1천 쪽 가까운 문서라 pdfminer는 느리다(11-18 탐침: pdftotext 963쪽 1.8초)."""
    try:
        return subprocess.run(["pdftotext", "-enc", "UTF-8", path, "-"], capture_output=True, timeout=600, check=True).stdout.decode("utf-8", "replace")
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def apx_who(text, pos):
    """서면질의 대목의 의원·기관 — 앞쪽 3만 자 안의 마지막 머리글."""
    win = text[max(0, pos - 30000): pos]
    who = [m.group(1) or m.group(2) for m in APX_WHO.finditer(win)]
    org = [m.group(1) for m in APX_ORG.finditer(win)]
    label = f"{who[-1]} 의원 서면질의" if who else "서면질의(의원 미상)"
    return (f"{label}({org[-1]})" if org else label), -1, -1


def speaker_at(text, pos):
    k = text.rfind("◯", 0, pos)
    if k < 0:
        return None, -1, -1
    m = SPEAKER.match(text, k)
    return (tidy(m.group(1))[:24], k, m.end()) if m else (None, k, k + 1)


def name_spans(text, rx, cap=80):
    """회사 이름 자리 [(시작, 끝)] — 회의록 PDF는 줄 끝에서 낱말 가운데를 끊는다('포스코이\n앤씨', '현대제\n철', 11-18 첫 실행).
    그래서 줄바꿈을 붙인 글자에서도 찾고, 찾은 자리마다 줄바꿈을 붙인 글자에서 다시 맞춰 본다 —
    '포스코이\n앤씨'(계열사 포스코이앤씨)는 빠지고 '현대제\n철'은 잡힌다."""
    keep = [i for i, ch in enumerate(text) if ch != "\n"]
    flat = "".join(text[i] for i in keep)
    fidx, n = [], 0
    for ch in text:
        fidx.append(n)
        n += ch != "\n"
    starts = {m.start() for m in rx.finditer(text)} | {keep[m.start()] for m in rx.finditer(flat)}
    out, last = [], -1
    for st in sorted(starts):
        if st < last:
            continue
        f0 = fidx[st]
        mm = rx.match(flat[f0: f0 + 60])
        if not mm or not mm.end():
            continue
        last = keep[f0 + mm.end() - 1] + 1
        out.append((st, last))
        if len(out) >= cap:
            break
    return out


def hits(text, rx, n=SNIPS, who_at=None):
    """회사 이름 대목 n곳 [(대목, 사건 낱말 여부)] — 사건 낱말 있는 대목 먼저. 대목은 '쪽 · 발언자 · 글'."""
    near_a, plain = [], []
    for a, b in name_spans(text, rx):
        who, at, label_end = (who_at or speaker_at)(text, a)
        start = max(0, a - WIDTH)
        if at >= start:   # 앞 발언자의 말은 자르고 이 발언자 말부터
            start = label_end
        body = tidy(text[start: b + WIDTH])
        page = text.count("\f", 0, a) + 1
        s = f"{page}쪽 · {who or '발언자 미상'} · {body}"
        (near_a if A_WORDS.search(re.sub(r"\n", "", text[max(0, a - NEAR): b + NEAR])) else plain).append((s, body))
    out, keys = [], []
    for s, body in near_a + plain:
        key = re.sub(r"\s", "", body)[:50]
        if any(key in o or o in key for o in keys):
            continue
        keys.append(key)
        out.append(s)
        if len(out) >= n:
            break
    return out, bool(near_a)


def per_company(text, who_at=None):
    """{회사: (대목들, 사건 낱말 여부)} — 같은 회사 규칙이 둘이면(기아) 앞 규칙에 대목이 없을 때 뒤 규칙."""
    per = {}
    for comp, rx in TERMS:
        if comp in per:
            sn, near = hits(text, rx, who_at=who_at)
            if sn and not per[comp][0]:
                per[comp] = (sn, near)
            continue
        per[comp] = hits(text, rx, who_at=who_at)
    return {c: v for c, v in per.items() if v[0]}


def run(now, previous=None, *, key=None, get=None, sleep=time.sleep, extract=pdf_text, apx_fetch=None, apx_extract=apx_text):
    if get is None:
        import requests
        get = requests.get
    key = key if key is not None else os.environ.get("ASSEMBLY_API_KEY", "").strip()
    prev = previous if isinstance(previous, dict) and previous.get("schema") == SCHEMA else {}
    stamp = now.isoformat(timespec="seconds")
    if not key:
        return {**prev, "schema": SCHEMA, "generatedAt": stamp, "status": "not_configured",
                "checks": [{"source": "열린국회정보 회의록", "status": "unset", "error": "ASSEMBLY_API_KEY 미설정"}],
                "items": prev.get("items") or [], "events": prev.get("events") or []}
    seen = dict(prev.get("seen") or {})
    rebuild = prev.get("rulesV") != RULES_V
    if rebuild:   # 이름 찾기 규칙이 바뀌면 받은 회의록을 한 번 다시 읽는다(한 실행 30개씩)
        seen = {}
        prev = {**prev, "items": [], "events": [], "apxSeen": {}, "apxDone": []}
    tries = {k: v for k, v in (prev.get("tries") or {}).items() if isinstance(v, int)}
    known = {x["id"]: x for x in prev.get("items") or [] if isinstance(x, dict) and x.get("id")}
    # 이름 규칙을 고치면 앞서 남긴 대목도 지금 규칙으로 다시 본다(대목에 회사 이름이 안 맞으면 뺀다 — 11-18 HL만도)
    rx_of = {}
    for c, rx in TERMS:
        rx_of.setdefault(c, []).append(rx)
    known = {k: v for k, v in known.items() if any(rx.search(str(sn)) for rx in rx_of.get(v.get("company"), []) for sn in v.get("snippets") or [])}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict) and (e.get("id") in known or not str(e.get("id", "")).startswith(("nam:", "nap:", "nar:")))]
    found, errors, audits = meetings(get, key, now, sleep)
    if prev.get("unreachV") != UNREACH_V:
        # 12-08~12-11 닿지 않아 '넘김'으로 처리된 회의록을 되살린다: 지금 목록(위원회 회의록 21일·국정감사 75일)에 있고
        # 대목(items)이 하나도 없는 회의록만 — 이미 읽어 대목이 남은 회의록은 다시 읽지 않는다(알림 중복 없음).
        # 대목 없이 읽혔던 회의록은 한 번 더 읽지만 대목이 없으니 남는 것도 없다.
        has_items = {str(x.get("pid")) for x in known.values() if x.get("pid")}
        for m in found:
            if m["pid"] in seen and m["pid"] not in has_items:
                seen.pop(m["pid"], None)
    fresh = [m for m in found if m["pid"] not in seen]
    opened, read_ok = 0, 0
    recent = (now.date() - dt.timedelta(days=RECENT_DAYS)).strftime("%Y%m%d")
    waiting, left = 0, 0
    down, down_why, held = False, "", 0
    for m in fresh:
        if down:   # 이번 실행에 사이트에 닿지 않음 — 받지 않고 다음 실행으로(세 번 넘김에 세지 않음)
            held += 1
            continue
        if opened >= DETAIL_BUDGET:
            left += 1
            continue
        counted = False
        try:
            r = get(m["url"], headers=UA, timeout=PDF_TIMEOUT)
            raw = getattr(r, "content", b"") or b""
            if not raw.startswith(b"%PDF") and NOT_POSTED in raw[:600].decode("utf-8", "ignore"):
                # 11-18 첫 실행: 국정감사 회의록 12개가 '내려받을 원본 회의록 파일이 등록되지 않았습니다' 알림(HTML 135바이트) —
                # 목록에는 있지만 파일이 아직 안 올라온 것. 실패로 세지 않고(세 번 넘김 없음) 다음 실행에 다시 본다.
                waiting += 1
                tries.pop(m["pid"], None)
                sleep(PAUSE)
                continue
            opened, counted = opened + 1, True
            if not raw.startswith(b"%PDF"):
                raise ValueError(f"PDF 아님 HTTP {getattr(r, 'status_code', '?')}")
            text = extract(raw)
            if len(text or "") < 500:
                raise ValueError("글자 없음")
        except Exception as e:  # noqa: BLE001
            if not counted and unreachable(e):
                down, down_why = True, type(e).__name__
                held += 1
                continue
            opened += 0 if counted else 1   # 받기 자체가 실패한 것도 한 개로 센다
            tries[m["pid"]] = tries.get(m["pid"], 0) + 1
            why = f"({str(e)[:24]})" if isinstance(e, ValueError) else ""
            errors.append(f"회의록 {m['pid']}:{type(e).__name__}{why}{'(3번째, 넘김)' if tries[m['pid']] >= 3 else ''}")
            if tries[m["pid"]] >= 3:
                seen[m["pid"]] = m["date"]
                tries.pop(m["pid"], None)
            sleep(PAUSE)
            continue
        sleep(PAUSE)
        read_ok += 1
        tries.pop(m["pid"], None)
        seen[m["pid"]] = m["date"]
        old = m["date"] < recent
        for comp, (snips, near) in per_company(text).items():
            tier = "A" if near and not old else "C"
            rid = f"nam:{m['pid']}:{comp}"
            rec = {"id": rid, "company": comp, "kind": m["kind"], "committee": m["committee"], "meeting": m["meeting"], "date": m["date"],
                   "agenda": " / ".join(m["agenda"])[:200], "snippets": [s[:420] for s in snips], "tier": tier, "pid": m["pid"], "url": m["url"],
                   "firstSeen": stamp, **({"old": True} if old and near else {})}
            known[rid] = rec
            if tier == "A":
                d = m["date"]
                events.append({"id": rid, "tier": "A", "kind": "국회 회의록", "company": comp, "committee": m["committee"], "detectedAt": stamp, "url": m["url"],
                               "text": (f"{meeting_label(m['committee'], m['kind'])}({d[:4]}-{d[4:6]}-{d[6:]}) · {comp} 대목 「{snips[0][:260]}」"
                                        + (f" · 안건 {rec['agenda'][:80]}" if rec["agenda"] else "")
                                        + " · 열린국회정보 회의록 PDF · 의원 질의는 주장 — 정부 답변·회사 확인")})
    pending = left
    if down:
        errors.insert(0, f"회의록 사이트 접속 안 됨({down_why}) — {held}건 다음 실행에 다시(넘기지 않음)")
    # 국정감사 서면질의·답변서(회의록 부록): 국정감사 회의마다 부록이 올라왔는지 묻고, 새 부록 PDF는 한 실행 APX_BUDGET개까지
    apx_seen = dict(prev.get("apxSeen") or {})
    apx_tries = {k: v for k, v in (prev.get("apxTries") or {}).items() if isinstance(v, int)}
    apx_done = set(prev.get("apxDone") or [])
    apx = {"meetings": len(audits), "asked": 0, "posted": 0, "new": 0, "read": 0, "pending": 0}
    queue = []
    for a in audits:
        if a["cid"] in apx_done:
            apx["posted"] += 1
            continue
        rows, _t, err = call(get, key, APPENDIX, CONF_ID=a["cid"])
        apx["asked"] += 1
        sleep(PAUSE)
        if err:
            errors.append(f"부록 {a['cid']}:{err}")
            continue
        files = [(re.search(r"fileId=(\d+)", str(x.get("DOWN_URL") or "")), x) for x in rows]
        files = [(m.group(1), x) for m, x in files if m]
        if not files:
            continue
        apx["posted"] += 1
        new = [(fid, x) for fid, x in files if fid not in apx_seen]
        if not new:
            apx_done.add(a["cid"])
        queue += [(a, fid, x) for fid, x in new]
    apx["new"] = len(queue)
    fetch = apx_fetch or (lambda u: apx_download(u, get))
    for a, fid, x in queue:
        if apx["read"] + sum(1 for e in errors if e.startswith("부록 받기")) >= APX_BUDGET:
            apx["pending"] += 1
            continue
        try:
            text = apx_extract(fetch(x["DOWN_URL"]))
            if len(text or "") < 2000:
                raise ValueError("글자 없음")
        except Exception as e:  # noqa: BLE001
            if str(e) == "아직":
                continue
            apx_tries[fid] = apx_tries.get(fid, 0) + 1
            errors.append(f"부록 받기 {fid}:{type(e).__name__}({str(e)[:24]}){'(3번째, 넘김)' if apx_tries[fid] >= 3 else ''}")
            if apx_tries[fid] >= 3:
                apx_seen[fid] = a["date"]
                apx_tries.pop(fid, None)
            continue
        apx["read"] += 1
        apx_seen[fid] = a["date"]
        apx_tries.pop(fid, None)
        title = tidy(x.get("FILE_CN")) or "[서면질의·답변서]"
        d = a["date"]
        found_c = per_company(text, apx_who)
        # 부록이 올라온 날 레이더 B에 한 줄(11-18 기자 '추천대로' — 올해 국정감사 부록은 언제 올라올지 모른다. 대목이 C뿐이어도 올라온 것 자체를 보이게)
        comps = list(found_c)
        heavy = [c for c, (_sn, near) in found_c.items() if near]
        events.append({"id": f"napdoc:{fid}", "tier": "B", "kind": "국정감사 서면질의·답변서 올라옴", "company": comps[0] if comps else "", "committee": a["committee"],
                       "detectedAt": stamp, "url": x["DOWN_URL"],
                       "text": (f"{a['committee']} 국정감사({d[:4]}-{d[4:6]}-{d[6:]}) 서면질의·답변서가 올라옴 — {text.count(chr(12)) + 1}쪽 · 출입처 대목 {len(comps)}곳"
                                + (f"({'·'.join(comps[:8])}{' 외' if len(comps) > 8 else ''})" if comps else "")
                                + (f" · 사건 낱말 가까이 {'·'.join(heavy[:5])}" if heavy else "")
                                + " · 대목은 kr_official(section=assembly, show_all=true, company=회사) · 서면질의는 의원 주장, 답변은 기관 설명")})
        for comp, (snips, near) in found_c.items():
            tier = "A" if near else "C"
            rid = f"nap:{fid}:{comp}"
            known[rid] = {"id": rid, "company": comp, "kind": "국정감사 서면질의·답변서", "committee": a["committee"], "meeting": f"{a['meeting']} 부록 {title}",
                          "date": d, "agenda": "", "snippets": [sn[:420] for sn in snips], "tier": tier, "apx": fid, "url": x["DOWN_URL"], "firstSeen": stamp}
            if tier == "A":
                events.append({"id": rid, "tier": "A", "kind": "국정감사 서면질의·답변서", "company": comp, "committee": a["committee"], "detectedAt": stamp, "url": x["DOWN_URL"],
                               "text": (f"{a['committee']} 국정감사({d[:4]}-{d[4:6]}-{d[6:]}) 서면질의·답변서 · {comp} 대목 「{snips[0][:260]}」"
                                        " · 열린국회정보 회의록 부록 PDF(회의 뒤 처음 공개) · 서면질의는 의원 주장, 답변은 기관 설명 — 원문·회사 확인")})
    for a in audits:   # 부록 파일을 다 읽은(또는 세 번 실패로 넘긴) 회의는 다음부터 부록 API를 묻지 않는다
        fids = [fid for b, fid, _x in queue if b is a]
        if fids and all(fid in apx_seen for fid in fids):
            apx_done.add(a["cid"])
    # 국정감사 결과보고서·처리결과보고서: 첫 실행은 지금 목록을 기준선으로(받지 않음), 그 뒤 지켜보는 위원회의 새 보고서만 받는다
    rep_seen = dict(prev.get("repSeen") or {})
    rep_wait = dict(prev.get("repWait") or {})
    rep_base = bool(prev.get("repBase"))
    rep = {"listed": 0, "baseline": 0, "new": 0, "read": 0, "waiting": 0, "pending": 0}
    rep_queue, rep_ok = [], True
    for code, label in REPORT_LISTS:
        page, got = 1, []
        while True:
            rows, total, err = call(get, key, code, pIndex=page)
            sleep(PAUSE)
            if err:
                errors.append(f"보고서 {label}:{err}")
                got, rep_ok = None, False
                break
            got += rows
            if page * 100 >= total or not rows or page >= 20:
                break
            page += 1
        for x in got or []:
            m = re.search(r"/(\d{6,})\.PDF$", str(x.get("PDF_DWLD_URL") or ""), re.I)
            if not m or not watched(x.get("CMIT_NM")):
                continue
            did = m.group(1)
            rep["listed"] += 1
            if did in rep_seen:
                continue
            if not rep_base:
                rep_seen[did] = str(x.get("RPT_YR") or "")
                rep["baseline"] += 1
                continue
            rep_queue.append((did, label, x))
    if rep_ok:
        rep_base = True
    rep["new"] = len(rep_queue)
    tried = 0
    for did, label, x in rep_queue:
        if tried >= REP_BUDGET:
            rep["pending"] += 1
            continue
        tried += 1
        ttl = tidy(x.get("RPT_TTL"))
        org = (re.search(r"\(([^()]+)\)\s*$", ttl) or [None, ""])[1]
        short = f"{'처리결과보고서' if '처리결과' in label else '결과보고서'}{f'({org})' if org else ''}"
        try:
            text = apx_extract(fetch(x["PDF_DWLD_URL"]))
            if len(text or "") < 1000:
                raise ValueError("글자 없음")
        except ValueError as e:
            if str(e) == "아직" or str(e).startswith("PDF 아님"):   # 목록에는 있는데 파일 대신 HTML — 날마다 다시, 30일 지나면 넘김
                first = rep_wait.setdefault(did, stamp[:10])
                if (now.date() - dt.date.fromisoformat(first)).days >= REP_WAIT_DAYS:
                    rep_seen[did] = str(x.get("RPT_YR") or "")
                    rep_wait.pop(did, None)
                    errors.append(f"보고서 받기 {did}:파일이 {REP_WAIT_DAYS}일 넘게 안 열림(넘김)")
                else:
                    rep["waiting"] += 1
                continue
            errors.append(f"보고서 받기 {did}:ValueError({str(e)[:24]})")
            continue
        except Exception as e:  # noqa: BLE001 — 다음 실행
            errors.append(f"보고서 받기 {did}:{type(e).__name__}")
            continue
        rep["read"] += 1
        rep_seen[did] = str(x.get("RPT_YR") or "")
        rep_wait.pop(did, None)
        found_r = per_company(text, lambda _t, _p, _s=short: (_s, -1, -1))
        comps = list(found_r)
        today = stamp[:10].replace("-", "")
        events.append({"id": f"nardoc:{did}", "tier": "B", "kind": f"{label} 올라옴", "company": comps[0] if comps else "", "committee": tidy(x.get("CMIT_NM")),
                       "detectedAt": stamp, "url": x["PDF_DWLD_URL"],
                       "text": (f"{tidy(x.get('CMIT_NM'))} {ttl} 올라옴 — {text.count(chr(12)) + 1}쪽 · 출입처 대목 {len(comps)}곳"
                                + (f"({'·'.join(comps[:8])}{' 외' if len(comps) > 8 else ''})" if comps else "")
                                + " · 대목은 kr_official(section=assembly, show_all=true, company=회사) · 국회가 채택한 보고서(결과)·기관이 낸 조치 결과(처리결과) — 원문·회사 확인")})
        for comp, (snips, near) in found_r.items():
            rid = f"nar:{did}:{comp}"
            tier = "A" if near else "C"
            known[rid] = {"id": rid, "company": comp, "kind": label, "committee": tidy(x.get("CMIT_NM")), "meeting": ttl, "date": today, "agenda": "",
                          "snippets": [sn[:420] for sn in snips], "tier": tier, "rep": did, "url": x["PDF_DWLD_URL"], "firstSeen": stamp}
            if tier == "A":
                events.append({"id": rid, "tier": "A", "kind": label, "company": comp, "committee": tidy(x.get("CMIT_NM")), "detectedAt": stamp, "url": x["PDF_DWLD_URL"],
                               "text": (f"{tidy(x.get('CMIT_NM'))} {ttl} · {comp} 대목 「{snips[0][:260]}」"
                                        " · 국회 의안정보시스템 PDF · 결과보고서는 위원회 지적·요구, 처리결과보고서는 기관 설명 — 원문·회사 확인")})
    keep = (now - dt.timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    api_errors = [e for e in errors if not e.startswith(("회의록 ", "부록 ", "보고서 "))]
    api_failed = len(api_errors)
    # 12-22: 12-22 09:50 KST까지 3번 연속 '상태 failed · 지켜보는 회의록 0'으로만 끝나 목록 조회가 왜 실패했는지
    # (연결 시간 초과인지, 열린국회정보가 돌려준 오류 코드인지) 로그 어디에도 없었다 — 까닭별 횟수를 남긴다(주소·키는 안 적음).
    api_reasons = {}
    for e in api_errors:
        why = e.split(":", 1)[1] if ":" in e else e
        api_reasons[why] = api_reasons.get(why, 0) + 1
    status = "failed" if api_failed >= LOOKBACK_DAYS else "partial" if errors else "complete"
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "rulesV": RULES_V, "unreachV": UNREACH_V,
            "checks": [{"source": "열린국회정보 회의록(위원회·국정감사)", "status": "failed" if status == "failed" else "partial" if errors else "ok",
                        "meetings": len(found), "returned": len(fresh), "opened": opened, "read": read_ok, **({"pending": pending} if pending else {}),
                        **({"notPosted": waiting} if waiting else {}),
                        **({"unreachable": held} if down else {}),
                        "appendix": apx,
                        "reports": rep,
                        "committees": list(WATCH), **({"apiErrors": api_reasons} if api_reasons else {}), **({"error": "; ".join(errors[:4]) + (f" 외 {len(errors) - 4}" if len(errors) > 4 else "")} if errors else {})}],
            # 12-19: 원천이 하나라 private_store의 연결 오류 비율 표시(4곳 이상)가 붙지 않아, PDF 사이트에 닿지 않은 실행(12-19 09:50 7건)도
            # 다음 날 칸까지 기다렸다. 스스로 접속 장애를 적어 Cloudflare가 20분~3시간 뒤 한 번 다시 요청하게 한다(gh_runs.mjs RERUN_ON_OUTAGE)
            **({"networkOutage": {"down": 1, "of": 1, "what": "회의록 PDF 사이트", "held": held}} if down and held else {}),
            "seen": dict(sorted(seen.items(), key=lambda kv: kv[1], reverse=True)[:3000]),
            **({"tries": tries} if tries else {}),
            "apxSeen": apx_seen, **({"apxTries": apx_tries} if apx_tries else {}), "apxDone": sorted(apx_done)[-500:],
            "repSeen": rep_seen, "repBase": rep_base, **({"repWait": rep_wait} if rep_wait else {}),
            "items": sorted((x for x in known.values() if str(x.get("firstSeen")) >= keep), key=lambda x: (str(x.get("date")), x.get("tier") == "A"), reverse=True)[:500],
            "events": sorted((e for e in events if str(e.get("detectedAt")) >= keep), key=lambda e: e["detectedAt"], reverse=True)[:200],
            "rules": ["열린국회정보 위원회 회의록(최근 21일 회의일)·국정감사 회의록 중 출입 업종 상임위(산자중기위·기후에너지환경노동위·국토위·재경위·정무위, 소위 포함)의 새 회의록 PDF에서 출입처 이름 대목(앞뒤 150자, 발언자·쪽).",
                      f"회사 이름 앞뒤 60자 안에 불법·과징금·고발·수사·담합·오염·사고·사망·산재·폐쇄·철수·매각·감산·가동 중단·구조조정·하청·리콜·결함·증설·이전 낱말이 있고 회의일이 {RECENT_DAYS}일 안이면 A, 아니면 C.",
                      "의원 질의는 주장 — 정부 답변·회사 확인. 회의록은 회의 며칠 뒤 공개(회의일과 공개일이 다르다). PDF 글자 뽑기에서 줄바꿈 자리 띄어쓰기가 틀릴 수 있다(대목에 '현대제 철'처럼 보임) — 회사 이름은 줄바꿈을 붙여 찾는다(포스코이앤씨 같은 계열사 거르기 포함).",
                      f"국정감사 서면질의·답변서(회의록 부록): 지켜보는 위원회 국정감사(최근 {APX_DAYS}일)마다 부록이 올라왔는지 묻고, 새 부록 PDF는 한 실행 {APX_BUDGET}개까지 받아 출입처 이름 대목을 서면질의 의원·기관과 함께 남긴다. 회의 뒤 처음 공개되는 문서라 사건 낱말이 있으면 A. 쪽 일부는 그림·흐린 글자 인식이라 이름을 놓칠 수 있다.",
                      f"국정감사 결과보고서·처리결과보고서: 첫 실행 목록은 기준선(받지 않음), 그 뒤 지켜보는 위원회의 새 보고서 PDF를 한 실행 {REP_BUDGET}개까지 받아 출입처 이름 대목. 파일 대신 HTML이면 날마다 다시({REP_WAIT_DAYS}일 지나면 넘김).",
                      "조회 실패·PDF 받기 실패는 미확인(0건 아님). 회의록 사이트에 아예 닿지 않으면(연결 시간 초과·연결 실패) 세 번 넘김에 세지 않고 그 실행의 나머지 회의록도 다음 실행으로 미룬다. 원본 파일이 아직 안 올라온 회의록은 날마다 다시 본다(위원회 회의록은 회의일 21일, 국정감사는 75일 안). 한 실행 30개 — 넘으면 다음 실행."]}


def main():
    import private_store
    now = dt.datetime.now(KST).replace(microsecond=0)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("assembly-minutes", token)
        except private_store.StoreError as e:
            print(f"::warning title=assembly-minutes-state::이전 상태 조회 실패({e}) — 처음부터")
        if private_store.late_scheduled_duplicate(previous, now):
            return
    doc = run(now, previous)
    c = doc["checks"][0]
    new = [e for e in doc.get("events") or [] if e["detectedAt"] == doc["generatedAt"]]
    print(f"::notice title=assembly-minutes::상태 {doc['status']} · 지켜보는 회의록 {c.get('meetings', 0)} · 새 {c.get('returned', 0)} · 읽음 {c.get('read', 0)}/{c.get('opened', 0)}"
          f" · 남음 {c.get('pending', 0)} · 이번 A {len(new)}")
    if c.get("unreachable"):
        print(f"::warning title=assembly-minutes-unreachable::회의록 PDF 사이트에 닿지 않음 — {c['unreachable']}건 다음 실행에 다시(넘기지 않음)")
    ax = c.get("appendix") or {}
    rp = c.get("reports") or {}
    print(f"::notice title=assembly-minutes-reports::국정감사 결과·처리결과보고서 — 지켜보는 위원회 목록 {rp.get('listed', 0)} · 기준선 {rp.get('baseline', 0)} · 새 {rp.get('new', 0)}"
          f" · 읽음 {rp.get('read', 0)} · 파일 아직 {rp.get('waiting', 0)} · 다음 실행으로 {rp.get('pending', 0)}")
    print(f"::notice title=assembly-minutes-appendix::국정감사 서면질의·답변서 — 국정감사 회의 {ax.get('meetings', 0)} · 부록 올라옴 {ax.get('posted', 0)}"
          f" · 새 부록 {ax.get('new', 0)} · 읽음 {ax.get('read', 0)} · 다음 실행으로 {ax.get('pending', 0)}")
    if not token:
        print("::warning title=assembly-minutes-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if c.get("apiErrors"):
        reasons = " · ".join(f"{k} {v}번" for k, v in sorted(c["apiErrors"].items(), key=lambda kv: -kv[1])[:4])
        print(f"::warning title=assembly-minutes-api::열린국회정보 목록 조회 실패 까닭 — {reasons}")
    if doc["status"] == "failed":
        sys.exit("국회 회의록 조회 실패 — 이전 결과 유지(0 아님)")
    status = private_store.put("assembly-minutes", doc, token)
    print(f"::notice title=assembly-minutes-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
