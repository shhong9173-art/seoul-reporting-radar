"""공식 제재 기록 — 금융감독원 제재내용공개(기관·임원 조치)와 개인정보보호위원회 '결과의 공표'(개인정보보호법 제66조).

문제 임원 점검(kr_exec_check.py)이 임원 경력 칸의 회사(대표·사장 등 최고 경영 자리)와 이어 본다(11-05 기자 승인 — 선배 매의눈 롯데카드 사례:
'해킹 사고 당시 대표가 지금 다른 회사 이사'). 기사가 아니라 공식 처분 기록이라 오탐이 적다. 다만 공개안에는 개인 이름이 없다(임원 ○명) —
그 사람이 제재를 받았는지는 확인 대상이고, 여기서는 '그 사람이 그 회사 최고 경영 자리에 있던 기간에 그 회사가 받은 공식 제재'까지만 잇는다.

탐침 178~181(11-05)
- 금감원: https://www.fss.or.kr/fss/job/openInfo/list.do?menuNo=200476&sdate=YYYY-MM-DD&edate=…&pageIndex=N — 한 쪽 10줄
  (번호 | 제재대상기관 | 제재조치요구일 YYYYMMDD | 내용보기(view.do?…examMgmtNo=…&emOpenSeq=…) | 관련부서 | 조회수). 2020-01-01 이후 2,320건(232쪽).
  상세의 '제재내용 공개안' PDF(/fss.hpdownload?path=/dtm/opn/&file=….pdf): '1. 금융기관명 : … 2. 제재조치일 : … 3. 제재조치내용 기 관 … 임 원 … 직 원 등 … 4. 제재대상사실'.
- 개인정보위: 결과의 공표 게시판(BS258) — 제목은 모두 '개인정보보호법 제66조에 따른 결과의 공표', 회사 이름은 첨부에만.
"""
from __future__ import annotations

import datetime as dt
import io
import html
import re
from urllib.parse import urljoin

FSS_LIST = "https://www.fss.or.kr/fss/job/openInfo/list.do?menuNo=200476"
FSS_SINCE = "2016-01-01"
UA = {"User-Agent": "Mozilla/5.0 (compatible; ReporterRadar/1.0; public sanction records)", "Accept-Language": "ko-KR,ko;q=0.9"}
LATIN = {"A": "에이", "B": "비", "C": "씨", "D": "디", "E": "이", "F": "에프", "G": "지", "H": "에이치", "I": "아이", "J": "제이", "K": "케이",
         "L": "엘", "M": "엠", "N": "엔", "O": "오", "P": "피", "Q": "큐", "R": "알", "S": "에스", "T": "티", "U": "유", "V": "브이",
         "W": "더블유", "X": "엑스", "Y": "와이", "Z": "지"}


def pdf_text(raw, pages=4):
    from pypdf import PdfReader
    pdf = PdfReader(io.BytesIO(raw))
    return "\n".join((pg.extract_text() or "") for pg in pdf.pages[:pages])


def text(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(h or ""))).replace("&amp;", "&").strip()


def org_keys(name):
    """회사 이름 비교 키들: 주식회사·㈜·보험대리점 등 떼고, 앞 영문 약자는 한글 읽기도(KB증권 ↔ 케이비증권)."""
    k = re.sub(r"\s+|㈜|\(주\)|주식회사|\(유\)|유한회사|보험대리점|\(구\s*[^)]*\)", "", str(name or "")).upper()
    k = re.sub(r"[·.,\-]", "", k)
    keys = {k}
    m = re.match(r"([A-Z]{1,5})(.+)", k)
    if m:
        keys.add("".join(LATIN[c] for c in m.group(1)) + m.group(2))
    return {x for x in keys if len(x) >= 2}


# ---------- 금감원 ----------

def fss_rows(html, base=FSS_LIST):
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        href = re.search(r'href="([^"]*openInfo/view\.do[^"]+)"', tr)
        if len(tds) < 3 or not href:
            continue
        d = re.sub(r"\D", "", text(tds[2]))
        if len(d) != 8:
            continue
        url = urljoin(base, href.group(1).replace("&amp;", "&"))
        key = re.search(r"examMgmtNo=(\d+).*?emOpenSeq=(\d+)", url)
        if not key:
            continue
        # 저장은 짧게(4천 줄): 기관·날짜·키만, 주소는 키로 다시 만든다
        out.append({"id": f"fss:{key.group(1)}-{key.group(2)}", "org": text(tds[1])[:40], "date": f"{d[:4]}-{d[4:6]}-{d[6:]}"})
    return out


def fss_url(rec_id):
    m = re.match(r"fss:(\d+)-(\d+)$", rec_id or "")
    return f"https://www.fss.or.kr/fss/job/openInfo/view.do?menuNo=200476&examMgmtNo={m.group(1)}&emOpenSeq={m.group(2)}" if m else None


def fss_records(state):
    return [{"agency": "금감원", **r, "url": fss_url(r["id"])} for r in (state or {}).get("rows", {}).values()]


def refresh_fss(state, *, get, now, backfill_pages=60, new_pages=5, pause=None):
    # 11-05 실제: 한 실행 200쪽(쪽당 약 0.6MB)을 받은 다음 실행에서 금감원 연결 시간 초과 — 실행당 60쪽·쪽 사이 0.5초로 줄인다(남은 채우기 약 2~3일)
    """앞쪽(새 공개) 몇 쪽 + 뒤쪽 채우기 몇 쪽. state: {"rows": {id: row}, "nextPage": n, "done": bool, "since": …}.
    반환: (state, {"status", "pages", "new", "error"?})"""
    state = dict(state or {})
    rows = dict(state.get("rows") or {})
    since = state.get("since") or FSS_SINCE
    edate = now.date().isoformat()
    fresh, pages, err = 0, 0, None

    def page(n):
        if pause:
            pause(0.5)                                  # 공개 누리집 — 쪽 사이 잠깐 쉰다
        r = get(f"{FSS_LIST}&sdate={since}&edate={edate}&pageIndex={n}", headers=UA, timeout=30)
        if getattr(r, "status_code", 200) != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        return fss_rows(r.text)

    try:
        for n in range(1, new_pages + 1):             # 새로 공개된 것: 이미 아는 줄이 나오면 멈춘다
            got = page(n)
            pages += 1
            new = [x for x in got if x["id"] not in rows]
            for x in new:
                rows[x["id"]] = x
            fresh += len(new)
            if len(new) < len(got) or not got:
                break
        if not state.get("done"):                       # 처음엔 2016년부터 뒤쪽을 실행마다 몇 쪽씩
            n = int(state.get("nextPage") or 1)
            for _ in range(backfill_pages):
                got = page(n)
                pages += 1
                if not got:
                    state["done"] = True
                    break
                for x in got:
                    rows.setdefault(x["id"], x)
                n += 1
            state["nextPage"] = n
    except Exception as e:                              # 실패는 0건이 아니라 미확인 — 앞 상태 유지
        err = f"{type(e).__name__}: {str(e)[:60]}"
    state.update(rows=rows, since=since, checkedAt=now.isoformat(timespec="seconds"))
    return state, {"source": "금감원 제재내용공개", "status": "partial" if err else "ok", "pages": pages, "new": fresh,
                   "rows": len(rows), "backfillDone": bool(state.get("done")), **({"error": err} if err else {})}


def fss_summary(pdf_text):
    """'제재내용 공개안' 앞부분: 기관·임원·직원 조치와 제재대상사실 첫 줄. 사람 이름은 공개안에 없다(임원 ○명·甲).
    탐침 185: 예전 공개안은 띄어쓰기 없이 붙는다('3.제재조치내용제재대상제재내용기관과태료1,800만원직원자율처리필요사항1건4.제재대상사실',
    '…임원퇴직자위법․부당사항(문책경고상당)1명직원…'). '직권재심 공개안'은 '◦회사:기관경고 ◦임직원甲甲등11명:정직3월~주의' 꼴."""
    t = re.sub(r"[ \t]+", " ", pdf_text or "")
    flat = re.sub(r"\s*\n\s*", " / ", t)
    i = flat.find("제재조치내용")
    j = re.search(r"4\s*\.\s*제\s*재\s*대\s*상\s*사\s*실", flat[i:]) if i >= 0 else None
    sec = flat[i + len("제재조치내용"): i + j.start()] if i >= 0 and j else (flat[i + len("제재조치내용"):][:600] if i >= 0 else "")
    sec = re.sub(r"^[\s/]*(?:제\s*재\s*대\s*상\s*/?\s*제\s*재\s*내\s*용|대\s*상\s*/?\s*내\s*용)", "", sec)
    L = {"기관": r"기\s*관", "임원": r"임\s*원", "직원": r"직\s*원"}

    def part(label, nxt):
        m = re.search(r"(?<!임)" + L[label] + r"(?!경고|주의)\s*(.*?)\s*(?:/\s*)?(?:(?<!임)" + "|(?<!임)".join(L[x] for x in nxt) + r"|$)", sec)
        if not m:
            return None
        v = re.sub(r"\s*/\s*", " ", m.group(1)).strip(" /")
        return v[:160] or None
    inst = part("기관", ["임원", "직원"])
    exe = part("임원", ["직원"])
    if not sec:                                   # 직권재심 공개안
        a = re.search(r"회\s*사\s*[:：]\s*([^◦□/]{2,60})", flat)
        b = re.search(r"임\s*직\s*원[^:：]{0,20}[:：]\s*([^◦□/]{2,60})", flat)
        inst, exe = (a.group(1).strip() if a else None), (b.group(1).strip() if b else None)
    if exe:
        exe = re.split(r"\d\s*\.\s*제\s*재", exe)[0].strip() or None
    # 위반 기간: 제재대상사실의 'YYYY.M.D.∼YYYY.M.D. 기간중' 범위들 — 재임 전 일이면 그 사람 재임 중 제재가 아니다(재임 직후 제재 오탐 방지)
    k = flat.find("제재대상사실")
    # 탐침 187: '2018.6.13.～6.28.'(전각 물결, 끝 해 생략)·'(2017.11월~2018.10월)' 꼴도 있다
    rng = re.findall(r"((?:19|20)\d{2})\s*\.\s*(\d{1,2})\s*(?:\.|월)(?:\s*\d{1,2}\s*\.)?\s*[∼~\-–～〜]\s*"
                     r"(?:((?:19|20)\d{2})\s*\.\s*(\d{1,2})|(\d{1,2})\s*\.\s*\d{1,2}\s*\.)", flat[k:k + 6000] if k >= 0 else "")
    spans = [(f"{a_}-{int(b_):02d}", f"{c_ or a_}-{int(d_ or e_):02d}") for a_, b_, c_, d_, e_ in rng if 1 <= int(d_ or e_) <= 12 and 1 <= int(b_) <= 12]
    viol = (min(x for x, _ in spans), max(y for _, y in spans)) if spans else None
    fact = re.search(r"4\s*\.\s*제\s*재\s*대\s*상\s*사\s*실\s*/?\s*(.{0,200})", flat)
    # 최고 경영자 언급(11-05 기자 승인 — 근거 보강): 제재대상사실 안에서만 찾고 앞뒤 짧은 원문을 남긴다.
    # 공개안엔 사람 이름이 없다(甲·○명) — 그 사람이라는 근거가 아니라 '최고 경영자 행위가 사실에 적혔다'는 근거.
    facts = re.sub(r"\s*/\s*", " ", flat[k + len("제재대상사실"):k + 8000]).strip() if k >= 0 else ""
    cm = CEO_WORDS.search(facts)
    ceo_text = None
    if cm:
        a_, b_ = max(0, cm.start() - 45), min(len(facts), cm.end() + 70)
        ceo_text = ("…" if a_ else "") + facts[a_:b_].strip() + ("…" if b_ < len(facts) else "")
    return {"inst": inst, "exec": exe, "execSanctioned": exec_sanctioned(exe),
            "ceoMentioned": bool(cm), "fact": re.sub(r"\s*/\s*", " ", fact.group(1)).strip()[:160] if fact else None,
            **({"ceoText": ceo_text, "ceoWord": re.sub(r"\s+", "", cm.group(0))} if cm else {}),
            **({"violation": f"{viol[0]}~{viol[1]}"} if viol else {})}


def exec_sanctioned(exe):
    """임원 칸에 조치가 적혔나. 탐침 191: 2025년 공개안 여럿이 임원 칸 「-」 — 조치 없음이다(예전엔 있음으로 셌다)."""
    t = (exe or "").strip()
    return bool(t) and not re.fullmatch(r"[-–―ㅡ\s.]*|(?:해당\s*사항|해당)?\s*없\s*음.*|무", t) and not re.match(r"해당\s*사항\s*없", t)


# 제재대상사실 속 최고 경영자 낱말. '부사장'·'대표이사 직무대행' 앞뒤도 대표 자리라 남기되 '대표이사의 지시를 받은 직원' 같은 줄도 걸린다 — 근거 줄로만 쓴다.
CEO_WORDS = re.compile(r"(?:前|전|現|현|당시)?\s*(?:대\s*표\s*이\s*사|대표\s*집행\s*임원|최\s*고\s*경\s*영\s*자|\bCEO\b|은\s*행\s*장)")


DETAIL_VERSION = 5       # 5: 제재대상사실 속 최고 경영자 언급 앞뒤 원문(ceoText). 4: 위반 기간 '～'·끝 해 생략·'YYYY.MM월'(탐침 187). 2: 띄어쓰기 없는 예전 공개안·직권재심·위반 기간(탐침 185), 3: 「…기관경고임원…」처럼 앞 글자에 붙은 칸 — 앞 판 요약은 다시 연다


def fss_detail(row, *, get, read_pdf=None):
    """상세 페이지 → 공개안 PDF → 요약. 실패는 {"status": …}."""
    try:
        r = get(row.get("url") or fss_url(row["id"]), headers=UA, timeout=30)
        hrefs = re.findall(r'href="([^"]*hpdownload[^"]*\.pdf[^"]*)"', r.text)
        if not hrefs:
            return {"status": "no_pdf"}
        p = get(urljoin("https://www.fss.or.kr/", hrefs[0].replace("&amp;", "&")), headers=UA, timeout=40)
        if getattr(p, "status_code", 200) != 200 or not p.content[:4] == b"%PDF":
            return {"status": "pdf_failed"}
        return {"status": "ok", "v": DETAIL_VERSION, **fss_summary((read_pdf or pdf_text)(p.content, 3))}
    except Exception as e:
        return {"status": "failed", "error": type(e).__name__}


# ---------- 개인정보위 ----------

PIPC_LIST = "https://www.pipc.go.kr/np/cop/bbs/selectBoardList.do?bbsId=BS258&mCode=C010040000"
PIPC_VIEW = "https://www.pipc.go.kr/np/cop/bbs/selectBoardArticle.do?bbsId=BS258&mCode=C010040000&nttId="
PIPC_FILE = "https://www.pipc.go.kr/np/cmm/fms/FileDown.do?atchFileId={}&fileSn={}"
PIPC_PUB_VERSION = 1               # 결과의 공표 읽는 법 판: 바뀌면 그림·꼴 다른 글을 다시 연다
IMAGE_MAGIC = (b"\x89PNG", b"GIF8")
# 탐침 184: 위반조항을 '법 제29조'로 줄여 쓴 공표도 있다('1한국연구재단법 제29조…'), 처분일 끝 점이 없는 것도('2026.1.28과징금')
LAW = r"(?:(?:舊\s*)?(?:개인정보\s*)?보호법|법(?=\s*제\s*\d))"
DATE = r"(20\d{2})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})(?!\d)\s*\.?"


# ---------- 개인정보위 위원회 결정문(agenda.do) ----------
# 11-06 탐침 193~196: '결과의 공표' 게시판(BS258)엔 공표 명령 받은 건만 늦게 올라온다(GS리테일 128억 — 8-26 의결, 11-06까지 미게시).
# 위원회 결정문 게시판은 전체회의·소위원회 의결서를 다 올린다. 제목엔 회사 이름이 없고('개인정보보호 법규 위반행위에 대한 시정조치에 관한 건
# (2025조이0004)'), 첨부 PDF 첫 쪽에 안건번호·피심인·의결연월일·주문(과징금·과태료)이 있다. 첨부는 FileDown.do에 fileExtsn=pdf·cnvCnt=1.
PIPC_AGENDA = "https://www.pipc.go.kr/np/default/agenda.do"
PIPC_AGENDA_VIEW = PIPC_AGENDA + "?op=view&mCode=E030010000&idxId="
PIPC_FILE_DL = "https://www.pipc.go.kr/np/cmm/fms/FileDown.do"
PIPC_DECISION_TITLE = re.compile(r"시정조치|과징금|과태료|처분")
PIPC_SINCE = "2020-08-05"          # 개인정보위 중앙행정기관 출범
PIPC_DECISION_VERSION = 2          # 2: 긴 줄표 안건번호(소위원회). 판이 바뀌면 못 읽은 결정문을 다시 줄에 넣는다


def pipc_agenda_rows(html_text):
    """결정문 목록 → [{no, kind, title, date, idx}]"""
    out = []
    for tr in re.findall(r"<tr\b.*?</tr>", html_text or "", re.S | re.I):
        tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)
        idx = re.search(r"idxId=([\d-]+)", tr)
        if len(tds) >= 4 and idx:
            c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in tds[:4]]
            d = re.search(r"(\d{4})-(\d{2})-(\d{2})", c[3])
            out.append({"no": c[0], "kind": c[1], "title": c[2], "date": d.group(0) if d else "", "idx": idx.group(1)})
    return out


def pipc_decision(text):
    """결정문 PDF 글자 → [{case, org, date, fine, penalty}] (안건번호마다 한 줄). 피심인이 개인·가린 이름이면 그대로 둔다(회사 대조에서 안 걸림)."""
    t = re.sub(r"\s+", " ", text or "")
    # 11-06 탐침 197: 소위원회 결정문은 '제2026–220 –441호'(긴 줄표·띄어쓰기) — 운영 첫 실행 25건 중 17건을 못 읽은 까닭
    heads = list(re.finditer(r"안\s*건\s*번\s*호\s*(제?\s*\d{4}\s*[-–—‐]\s*\d{2,4}\s*[-–—‐]\s*\d{2,4}\s*호)", t))
    out, seen = [], set()
    for i, h in enumerate(heads):
        seg = t[h.start():heads[i + 1].start() if i + 1 < len(heads) else len(t)]
        case = re.sub(r"[–—‐]", "-", re.sub(r"\s+", "", h.group(1)))
        if case in seen:
            continue
        m = re.search(r"피\s*심\s*인\s*(.{2,60}?)\s*\(\s*(?:사업자|법인)", seg) or re.search(r"피\s*심\s*인\s*(.{2,40}?)\s*대\s*표\s*자", seg)
        d = re.search(r"의\s*결\s*연\s*월\s*일\s*(\d{4})\s*\.\s*(\d{1,2})\s*\.\s*(\d{1,2})", seg)
        if not m or not d:
            continue
        seen.add(case)
        org = re.sub(r"^(?:㈜|\(주\)|주식회사|유한회사)\s*|\s*(?:㈜|\(주\)|주식회사|유한회사|\(유\))$", "", m.group(1).strip()).strip()
        main = seg[:seg.find("이 유")] if "이 유" in seg else seg[:4000]
        fine = re.search(r"과\s*징\s*금\s*:\s*([\d,]+)\s*원", main)
        pen = re.search(r"과\s*태\s*료\s*:\s*([\d,]+)\s*원", main)
        out.append({"case": case, "org": org[:60], "date": f"{d.group(1)}-{int(d.group(2)):02d}-{int(d.group(3)):02d}",
                    **({"fine": won_text(fine.group(1))} if fine else {}), **({"penalty": won_text(pen.group(1))} if pen else {})})
    return out


PIPC_TRANSIENT = ("ConnectionError", "ConnectTimeout", "ReadTimeout", "Timeout", "ChunkedEncodingError", "RemoteDisconnected")


def refresh_pipc_decisions(state, *, get, now, pause=None, front_pages=3, backfill_pages=15, max_read=25, read_pdf=None):
    """결정문 목록에서 처분 제목(공공기관 건 제외)을 모아 첨부 PDF를 읽는다. 앞 몇 쪽 + 뒤 채우기(2020-08 출범까지) + 실행당 읽기 한도.
    state: {"queue": {idx: {date, title}}, "read": {idx: [records]}, "empty": {idx: v}, "nextPage", "done"}"""
    state = dict(state or {})
    queue, read, empty = dict(state.get("queue") or {}), dict(state.get("read") or {}), dict(state.get("empty") or {})
    for idx, v in list(empty.items()):                 # 읽는 법이 바뀌면 못 읽었던 결정문을 다시 줄에(판·날짜·제목을 같이 남겨 둠)
        meta = v if isinstance(v, dict) else {"v": v}
        if meta.get("v") != PIPC_DECISION_VERSION:
            queue[idx] = {"date": meta.get("date", ""), "title": meta.get("title", "")}
            empty.pop(idx)
    err, pages, got_n, outcome = None, 0, 0, {}
    fetch, again = get, [2]

    def get(url, **kw):
        """12-12: 22시 실행이 연결 끊김 한 번으로 남은 결정문을 다 못 읽고 '일부 실패'가 됐다 — 연결 단계 오류만 10초 쉬고 한 번 더
        (실행당 2번까지, 서버가 아예 내려가면 그대로 실패로 적는다)"""
        try:
            return fetch(url, **kw)
        except Exception as e:  # noqa: BLE001
            if again[0] <= 0 or type(e).__name__ not in PIPC_TRANSIENT:
                raise
            again[0] -= 1
            outcome["retried"] = outcome.get("retried", 0) + 1
            if pause:
                pause(10)
            return fetch(url, **kw)

    def take(rows):
        new = 0
        for x in rows:
            if PIPC_DECISION_TITLE.search(x["title"]) and not re.search(r"공공기관", x["title"]) and x["date"] >= PIPC_SINCE and x["idx"] not in read \
                    and x["idx"] not in empty and x["idx"] not in queue:
                queue[x["idx"]] = {"date": x["date"], "title": x["title"][:90]}
                new += 1
        return new

    def lst(n):
        if pause:
            pause(0.4)
        r = get(PIPC_AGENDA, params={"mCode": "E030010000", "page": n}, headers=UA, timeout=30)
        if getattr(r, "status_code", 200) != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        return pipc_agenda_rows(r.text)

    try:
        for n in range(1, front_pages + 1):
            rows = lst(n)
            pages += 1
            if not take(rows) and n > 1:
                break
        if not state.get("done"):
            n = int(state.get("nextPage") or front_pages + 1)
            for _ in range(backfill_pages):
                rows = lst(n)
                pages += 1
                take(rows)
                if not rows or min(x["date"] for x in rows if x["date"]) < PIPC_SINCE:
                    state["done"] = True
                    break
                n += 1
            state["nextPage"] = n
        for idx in sorted(queue, key=lambda k: queue[k]["date"], reverse=True)[:max_read]:
            if pause:
                pause(0.5)
            v = get(PIPC_AGENDA_VIEW + idx, headers=UA, timeout=30)
            files = list(dict.fromkeys(re.findall(r"fn_egov_downFileCnv\(\s*'([^']+)'\s*,\s*'(\d+)'\s*,\s*'pdf'", v.text)))
            # 11-21 탐침: 2020~2023년 결정문 화면은 변환(Cnv) 링크 없이 원본 첨부 링크만 있다(javascript:fn_egov_downFile('…','…','…'))
            # — 그동안 '첨부 없음'으로 줄에 21건이 쌓여 날마다 다시 열었다. 원본(PDF·HWP·HWPX)을 내려받아 읽는다.
            # 변환 PDF가 안내 쪽(HTML)으로 오면 같은 첨부의 원본으로 한 번 더.
            raw_links = list(dict.fromkeys(re.findall(r"fn_egov_downFile\(\s*'([^']+)'\s*,\s*'(\d+)'", v.text)))
            recs, ok = [], False

            def texts():
                tried = set()
                for fid, sn in files[:4]:
                    f = get(PIPC_FILE_DL, params={"atchFileId": fid, "fileSn": sn, "fileExtsn": "pdf", "cnvCnt": "1"},
                            headers={**UA, "Referer": PIPC_AGENDA_VIEW + idx}, timeout=60)
                    raw = getattr(f, "content", b"") or b""
                    if getattr(f, "status_code", 200) == 200 and raw[:4] == b"%PDF":
                        tried.add((fid, sn))
                        yield (read_pdf or pdf_text)(raw, 40)
                        continue
                    k = f"unread:{getattr(f, 'status_code', '?')}:{raw[:4]!r}"
                    outcome[k] = outcome.get(k, 0) + 1
                    if (fid, sn) not in raw_links:
                        raw_links.append((fid, sn))
                for fid, sn in [x for x in raw_links if x not in tried][:4]:
                    f = get(PIPC_FILE.format(fid, sn), headers={**UA, "Referer": PIPC_AGENDA_VIEW + idx}, timeout=60)
                    raw = getattr(f, "content", b"") or b""
                    body = attachment_text(raw, lambda b, n: (read_pdf or pdf_text)(b, 40)) if getattr(f, "status_code", 200) == 200 else None
                    if body is None:
                        k = f"unread_original:{getattr(f, 'status_code', '?')}:{raw[:4]!r}"
                        outcome[k] = outcome.get(k, 0) + 1
                        continue
                    outcome["original"] = outcome.get("original", 0) + 1
                    yield body

            for body in texts():
                ok = True
                for x in pipc_decision(body):
                    recs.append({"agency": "개인정보위", "id": f"pipcd:{x['case']}", "org": x["org"], "date": x["date"],
                                 "what": f"결정문 {x['case']}", "inst": ", ".join(f"{k} {x[k2]}" for k, k2 in (("과징금", "fine"), ("과태료", "penalty")) if x.get(k2)),
                                 "major": bool(x.get("fine")), "url": PIPC_AGENDA_VIEW + idx})
            if not files and not raw_links:
                outcome["no_file"] = outcome.get("no_file", 0) + 1
                # 의결 30일이 지나도 첨부가 없는 결정문(삭제·미첨부)은 줄에서 뺀다 — 날마다 다시 열지 않는다(판이 바뀌면 다시)
                if queue[idx].get("date", "9999") < (now - dt.timedelta(days=30)).strftime("%Y-%m-%d"):
                    empty[idx] = {"v": PIPC_DECISION_VERSION, "noFile": True, **queue[idx]}
                    queue.pop(idx, None)
                    continue
            if recs:
                read[idx] = recs
                queue.pop(idx, None)
                got_n += 1
                outcome["ok"] = outcome.get("ok", 0) + 1
            elif ok:                                   # 읽었는데 피심인·의결일 꼴이 아님 — 같은 판에선 다시 안 읽음
                empty[idx] = {"v": PIPC_DECISION_VERSION, **queue[idx]}
                queue.pop(idx, None)
                outcome["parsed_empty"] = outcome.get("parsed_empty", 0) + 1
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:60]}"
    state.update(queue=queue, read=read, empty=empty, checkedAt=now.isoformat(timespec="seconds"))
    return state, {"source": "개인정보위 위원회 결정문", "status": "partial" if err or queue else "ok", "pages": pages, "read": got_n,
                   "decisions": len(read), "records": sum(len(v) for v in read.values()), "queued": len(queue), "backfillDone": bool(state.get("done")),
                   **({"outcomes": outcome} if outcome else {}), **({"error": err} if err else {})}


def pipc_decision_records(state):
    return [r for recs in ((state or {}).get("read") or {}).values() for r in recs]


def pipc_all_records(pipc_state, decisions_state):
    """결과의 공표 + 결정문. 같은 회사·같은 날은 결정문(금액·안건번호) 쪽만."""
    dec = pipc_decision_records(decisions_state)
    k = lambda r: (re.sub(r"\s+|㈜|\(주\)|주식회사", "", r.get("org") or ""), r.get("date"))
    have = {k(r) for r in dec}
    return dec + [r for r in pipc_records(pipc_state) if k(r) not in have]


def pipc_records(state):
    return [r for recs in ((state or {}).get("posts") or {}).values() for r in recs]


def pipc_rows(pdf_text):
    """'개인정보보호법 위반 행정처분 결과 공표' 표: 순번 | 위반행위를 한 자 | 위반조항 | 위반내용 | 처분일자 | 처분내용 (탐침 181·182).
    운영 pypdf(5.x)는 칸 사이 띄어쓰기 없이 이어 붙인다('처분내용1㈜한성크린텍舊 보호법*제29조안전조치의무 2026. 9. 18.과징금 7,088만원과태료 360만원2㈜…') —
    순번을 1, 2, 3 차례로 찾아 줄을 나눈다(앞 줄 금액 '360만원' 뒤에 붙은 '2'를 순번으로)."""
    t = re.sub(r"\s+", " ", pdf_text or "")
    t = t[t.find("처분내용") + 4:] if "처분내용" in t else t
    t = re.split(r"\*\s*舊\s*보호법\s*:|20\d{2}년\s*\d{1,2}월\s*\d{1,2}일\s*개\s*인\s*정\s*보", t)[0]
    starts, pos, n = [], 0, 1
    while n < 200:
        # 순번 뒤가 금액·조항 낱말이면 순번이 아니다(탐침 184: '과징금 4억 7,800만원'의 4, '제1항위탁업무'의 1)
        m = re.compile(r"(?<![\d제])" + str(n) + r"(?![\d.,])(?!\s*(?:억|만|천|원|개|명|일|월|년|조|항|호|%))\s*((?:㈜|\(주\))?\s*[^\d\s*][^*]{0,40}?)\s*" + LAW).search(t, pos)
        if not m:
            break
        starts.append(m)
        pos, n = m.end(), n + 1
    out = []
    for i, m in enumerate(starts):
        seg = t[m.end():starts[i + 1].start() if i + 1 < len(starts) else len(t)]
        d = re.search(DATE, seg)
        if not d:
            continue
        what = re.sub(r"제\d+조(?:의\d+)?(?:\s*제\d+항)?|[*,]", " ", seg[:d.start()])
        what = re.sub(r"\s+", " ", what).strip()[:80]
        acts = re.findall(r"과징금\s*[\d,억만\s]+?원|과태료(?:\s*부과)?\s*[\d,억만\s]+?원|시정조치\s*(?:명령|권고)|공표\s*명령|개선\s*권고|징계\s*권고", seg[d.end():])
        org = re.sub(r"^(?:㈜|\(주\))\s*|\s*(?:㈜|\(주\))$", "", m.group(1).strip())
        org = re.sub(r"\s+", " ", re.sub(r"[\u4e00-\u9fff]", "", org)).strip()          # HWP 제어 글자가 한자처럼 섞인 것('경북대학교 병원 汤捯')
        out.append({"agency": "개인정보위", "no": str(i + 1), "org": org[:60], "date": f"{d.group(1)}-{int(d.group(2)):02d}-{int(d.group(3)):02d}",
                    "what": what, "inst": ", ".join(dict.fromkeys(re.sub(r"\s+", " ", a).strip() for a in acts))[:120],
                    "major": any(a.startswith("과징금") for a in acts)})
    return out


def attachment_text(raw, read_pdf=None):
    """결과의 공표 첨부: PDF(대부분)·HWP(OLE)·HWPX(zip). 그림(PNG)은 None(탐침 182: PDF 24·HWP 2·HWPX 1·PNG 2)."""
    if raw[:4] == b"%PDF":
        return (read_pdf or pdf_text)(raw, 6)
    try:
        import kr_local_notice_watch as kl
        if raw[:4] == b"\xd0\xcf\x11\xe0":
            return kl.hwp_text(raw)
        if raw[:4] == b"PK\x03\x04":
            return kl.hwpx_text(raw)
    except Exception:
        return None
    return None


def refresh_pipc(state, *, get, now, max_posts=40, read_pdf=None, pause=None):
    """결과의 공표 게시판의 새 글만 첨부 PDF를 읽는다. state: {"posts": {nttId: [records]}}.
    첨부를 못 읽은 글은 저장하지 않아 다음 실행에 다시 본다(11-05 첫 실행: 세션 없이 내려받아 29건 모두 PDF가 아니었다 — 빈 목록으로 저장돼
    다시 안 읽힐 뻔). 첨부 내려받기는 글을 연 세션 쿠키가 필요하다(탐침 181은 Session으로 성공)."""
    state = dict(state or {})
    posts = {k: v for k, v in (state.get("posts") or {}).items() if v}       # 빈 글(예전 실패)은 다시 읽는다
    # 11-21: 첨부가 그림(PNG)뿐인 글 3건·표 꼴이 다른 글 1건을 날마다 다시 내려받아 상태가 늘 '일부 실패'였다.
    # 같은 판에선 다시 안 연다(그림은 글자 인식 전엔 못 읽음 — 원문 열람). 읽는 법이 바뀌면(PIPC_PUB_VERSION) 다시.
    skip = {k: v for k, v in (state.get("skip") or {}).items() if isinstance(v, dict) and v.get("v") == PIPC_PUB_VERSION}
    err, read, outcome = None, 0, {}
    try:
        ids = []
        for n in range(1, 6):
            r = get(f"{PIPC_LIST}&pageIndex={n}", headers=UA, timeout=30)
            got = re.findall(r"selectBoardArticle\.do[^\"']*?nttId=(\d+)", r.text)
            got = [x for x in dict.fromkeys(got) if x not in ids]
            if not got:
                break
            ids += got
            if all(x in posts for x in got):
                break
        for ntt in [x for x in ids if x not in posts and x not in skip][:max_posts]:
            v = get(PIPC_VIEW + ntt, headers=UA, timeout=30)
            files = re.findall(r"fn_egov_downFile\w*\(\s*'([^']+)'\s*,\s*'([^']+)'", v.text)
            recs, got_pdf, images, other = [], False, 0, 0
            if not files:
                outcome["no_file"] = outcome.get("no_file", 0) + 1
            for fid, sn in files[:3]:
                f = get(PIPC_FILE.format(fid, sn), headers={**UA, "Referer": PIPC_VIEW + ntt}, timeout=40)
                ok200 = getattr(f, "status_code", 200) == 200
                body = attachment_text(f.content, read_pdf) if ok200 else None
                if body is None:
                    if ok200 and (f.content[:4] in IMAGE_MAGIC or f.content[:3] == b"\xff\xd8\xff"):
                        images += 1
                        continue
                    other += 1
                    k = f"unread:{getattr(f, 'status_code', '?')}:{f.content[:4]!r}"
                    outcome[k] = outcome.get(k, 0) + 1
                    continue
                got_pdf = True
                for x in pipc_rows(body):
                    recs.append({**x, "id": f"pipc:{ntt}:{x['no']}", "url": PIPC_VIEW + ntt})
            if recs:
                posts[ntt] = recs
                read += 1
                outcome["ok"] = outcome.get("ok", 0) + 1
            elif got_pdf:
                outcome["parsed_empty"] = outcome.get("parsed_empty", 0) + 1
                skip[ntt] = {"why": "unparsed", "v": PIPC_PUB_VERSION, "at": now.isoformat(timespec="seconds")}
            elif images and not other:
                outcome["image"] = outcome.get("image", 0) + 1
                skip[ntt] = {"why": "image", "v": PIPC_PUB_VERSION, "at": now.isoformat(timespec="seconds")}
            if pause:
                pause(0.2)
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:60]}"
    state.update(posts=posts, skip=skip, checkedAt=now.isoformat(timespec="seconds"))
    rows = sum(len(v) for v in posts.values())
    unread = sum(v for k, v in outcome.items() if k not in ("ok", "image", "parsed_empty"))
    n_img = sum(1 for v in skip.values() if v.get("why") == "image")
    n_unp = sum(1 for v in skip.values() if v.get("why") == "unparsed")
    note = " · ".join(x for x in (f"그림 첨부 글 {n_img}건(글자 못 읽음 — 원문 열람)" if n_img else "",
                                  f"표 꼴이 달라 못 뽑은 글 {n_unp}건(원문 열람)" if n_unp else "") if x)
    return state, {"source": "개인정보위 결과의 공표", "status": "partial" if err or unread else "ok", "posts": len(posts), "read": read, "rows": rows,
                   "outcomes": outcome, **({"note": note, "images": n_img, "unparsed": n_unp} if note else {}), **({"error": err} if err else {})}


# ---------- 공정위 ----------

# 12-18 기자 결정: 공정위 의결서(case.ftc.go.kr)는 robots.txt가 모든 수집기를 막아 부르지 않는다 — 문제 임원 점검은 이미 받은 의결서 목록(2016년부터)만
# 대조에 쓰고, 새 의결서·사건 상세는 더 받지 않는다(kr_exec_check가 이 표시를 본다)
FTC_CASE_OFF = True
FTC_LIST = "https://case.ftc.go.kr/ocp/co/ltfr.do"
FTC_SINCE = "2016-01-01"


def ftc_respondents(title):
    """사건명 앞 '…의 '까지를 피심인으로: '현대자동차(주) 및 기아(주)의 부당한 …' → ['현대자동차', '기아'].
    '4개 시중은행의 …'처럼 이름 없는 묶음은 [] (탐침 183 — 이런 건은 사건명으로 회사를 알 수 없다)."""
    m = re.match(r"\s*(.+?)의\s", title or "")
    head = m.group(1).split("관련")[-1] if m else ""        # '…발주 … 입찰 관련 ○○의 부당한 공동행위'는 '관련' 뒤가 피심인
    if not head or re.search(r"\d+\s*개|사업자들|업체들|사들$|\s등$|발주", head):
        return []
    out = []
    for x in re.split(r"\s+및\s+|\s*,\s*|\s*[·ㆍ]\s*", head):
        x = clean_respondent(re.sub(r"\((?:주|유|합|사|재)\)|㈜|주식회사|유한회사|\s+", "", x).strip())
        if 2 <= len(x) <= 30 and not re.search(r"(?:등|들)$", x):
            out.append(x)
    return out


def clean_respondent(x):
    """피심인 이름 꼬리·머리 떼기(탐침 190): '지에스리테일(슈퍼부문)'·'홈플러스[슈퍼부문]' → 회사, '상호출자제한기업집단지에스소속지에스리테일' → 회사.
    저장된 옛 줄도 읽을 때 같은 규칙(ftc_records)."""
    x = re.sub(r"^(?:상호출자제한|공시대상)?기업집단.{1,20}?소속", "", x or "")
    x = re.sub(r"[(\[][^)\]]{0,12}부문[)\]]$", "", x)
    return x.strip()


FTC_AUDIT_PAGES = 80        # 한 해 창 최대 쪽(탐침 188: 2015년 67쪽이 가장 많다)
FTC_AUDIT_DAYS = 30         # 올해 창은 한 달마다 다시(지난 해 창은 한 번)
FTC_AUDIT_YEARS = 3         # 실행마다 볼 해 수(11-06: 하루 한 번 실행)
FTC_AUDIT_BUDGET = 220      # 실행마다 창 점검 쪽 한도(해당 0.5초 쉼 — 약 2분)


def _ftc_put(rows, x, prefer=False):
    """같은 사건번호의 '의결'·'결정(고발)' 두 줄(탐침 189 — 5~7%)은 한 건으로, 의결 줄(조치·의결일)을 남긴다. 새로 넣었으면 True.
    prefer: 창 점검에선 의결 줄로 덮는다(11-05 전에 저장한 줄은 의결·결정 표시가 없다)."""
    old = rows.get(x["id"])
    if old is None:
        rows[x["id"]] = x
        return True
    if (old.get("k") == "결정" or prefer) and not x.get("k"):
        rows[x["id"]] = x
    return False


def refresh_ftc(state, *, get, now, backfill_pages=100, new_pages=3, pause=None, parse=None, audit=True):
    """공정위 의결서 목록(case.ftc.go.kr ltfr.do, 2016년부터 4,960줄·496쪽 — 탐침 183). 앞 몇 쪽 + 뒤 채우기 + 해마다 창 점검.
    저장은 짧게: 사건번호·피심인(사건명에서)·의결일·조치."""
    if parse is None:
        import kr_signals_watch as ks
        parse = ks.parse_ftc_list
    state = dict(state or {})
    rows = dict(state.get("rows") or {})
    since = state.get("since") or FTC_SINCE
    today = now.date().isoformat()
    fresh, pages, err, audited = 0, 0, None, None

    def page(n, start=None, end=None):
        if pause:
            pause(0.5)
        r = get(FTC_LIST, params={"startRceptDt": start or since, "endRceptDt": end or today, "pageIndex": n}, headers=UA, timeout=40)
        if getattr(r, "status_code", 200) != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        got, last = parse(r.text)
        return [{"id": f"ftc:{x['csno']}", "o": ftc_respondents(x["name"]), "d": x.get("decidedOn") or "", "a": (x.get("action") or "")[:20],
                 **({"k": "결정"} if str(x.get("blno") or "").startswith("결정") else {})}
                for x in got if x.get("csno")], last

    try:
        for n in range(1, new_pages + 1):
            got, _ = page(n)
            pages += 1
            new = sum(_ftc_put(rows, x) for x in got)
            fresh += new
            if new < len(got) or not got:
                break
        if not state.get("done"):
            n = int(state.get("nextPage") or 1)
            for _ in range(backfill_pages):
                got, last = page(n)
                pages += 1
                for x in got:
                    _ftc_put(rows, x)
                if not got or (last and n >= last):
                    state["done"] = True
                    break
                n += 1
            state["nextPage"] = n
        elif audit:
            # 해마다 창(의결일 기준 1년)을 끝까지 다시 훑어 빠진 줄을 채운다(11-05 탐침 188·189: 전체 목록 4,960줄인데 저장 4,537건 —
            # 같은 사건 두 줄을 빼도 모자라 보였다). 지난 해 창은 한 번, 올해 창은 한 달마다.
            # 11-06: 하루 한 번 실행이라 한 해씩이면 11일 — 실행마다 세 해(쪽 한도 FTC_AUDIT_BUDGET)로 앞당긴다.
            aud = dict(state.get("audit") or {})
            years = [str(y) for y in range(int(since[:4]), now.year + 1)]
            stale = (now - dt.timedelta(days=FTC_AUDIT_DAYS)).isoformat(timespec="seconds")
            todo = [y for y in years if y not in aud] or [y for y in years[-1:] if aud[y].get("at", "") < stale]
            budget = FTC_AUDIT_BUDGET
            audited = []
            for y in todo[:FTC_AUDIT_YEARS]:
                if budget < FTC_AUDIT_PAGES:
                    break
                ids, n_rows, added, n, complete = set(), 0, 0, 1, False
                while n <= FTC_AUDIT_PAGES:
                    got, last = page(n, f"{y}-01-01", min(f"{y}-12-31", today))
                    pages += 1
                    budget -= 1
                    n_rows += len(got)
                    for x in got:
                        ids.add(x["id"])
                        added += _ftc_put(rows, x, prefer=True)
                    if not got or (last and n >= last) or (not last and len(got) < 10):
                        complete = True
                        break
                    n += 1
                fresh += added
                audited.append({"year": y, "rows": n_rows, "cases": len(ids), "added": added, "complete": complete})
                if complete:
                    aud[y] = {"rows": n_rows, "cases": len(ids), "added": added, "at": now.isoformat(timespec="seconds")}
                state["audit"] = aud                  # 해마다 저장 — 다음 해에서 끊겨도 앞 해는 남는다
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:60]}"
    state.update(rows=rows, since=since, checkedAt=now.isoformat(timespec="seconds"))
    aud = state.get("audit") or {}
    return state, {"source": "공정위 의결서 목록", "status": "partial" if err else "ok", "pages": pages, "new": fresh, "rows": len(rows),
                   "backfillDone": bool(state.get("done")),
                   **({"audit": audited} if audited else {}),
                   **({"auditedYears": len(aud), "auditAdded": sum(v.get("added", 0) for v in aud.values())} if aud else {}),
                   **({"error": err} if err else {})}


FTC_DETAIL_VERSION = 3       # 3: 빈 목록은 못 찾음이 아니라 실패, 못 찾음은 14일 뒤 다시(11-05 운영: 탐침에선 열리는 GS리테일 2건이 안 붙었다). 2: 피심인 이름을 영문 약자·한글 읽기 둘 다로 찾는다('LG전자'로는 5쪽 안에 없고 '엘지전자'로는 4쪽 — 탐침 187)


def won_text(digits, unit="원"):
    """'1,582,000,000원' → '15억8200만원'(백만원·천원 단위도)."""
    n = int(re.sub(r"\D", "", digits or "0") or 0) * {"원": 1, "천원": 1000, "백만원": 1_000_000}.get(unit, 1)
    if n < 10_000:
        return f"{n:,}원"
    eok, man = divmod(n // 10_000, 10_000)
    return (f"{eok}억" if eok else "") + (f"{man}만" if man else "") + "원"


def ftc_case_detail(record, *, get, now, pages=5, pause=None, ks=None):
    """사건번호로 공정위 의결서 원문(개방문서)을 찾아 사건명·주문 발췌·과징금·피심인 칸 대표이사(가린 이름) — 탐침 187.
    목록을 피심인 이름(searchKrwd)으로 찾고 쪽을 넘겨 같은 사건번호를 찾는다. 의결서 대표이사 칸은 '허○○'처럼 성만 남는다."""
    if ks is None:
        import kr_signals_watch as ks
    csno = record["id"].split(":")[1]
    hit, listed = None, 0
    names = [record["org"]] + sorted(k for k in org_keys(record["org"]) if k != re.sub(r"\s+", "", record["org"]).upper())
    try:
        for name in names[:2]:
            for page in range(1, pages + 1):
                if pause:
                    pause(0.5)
                r = get(FTC_LIST, params={"startRceptDt": FTC_SINCE, "endRceptDt": now.date().isoformat(), "pageIndex": page,
                                          "searchKrwd": name}, headers=UA, timeout=40)
                rows, last = ks.parse_ftc_list(r.text)
                listed += len(rows)
                hit = next((x for x in rows if x.get("csno") == csno), None)
                if hit or not rows or (last and page >= last):
                    break
            if hit:
                break
        if not hit:   # 목록이 아예 비면(오류 쪽·막힘) 못 찾은 게 아니라 실패 — 저장하지 않고 다음 실행에 다시
            return {"status": "not_found", "v": FTC_DETAIL_VERSION} if listed else {"status": "failed", "error": "empty_list"}
        out = {"status": "ok", "v": FTC_DETAIL_VERSION, "title": (hit.get("name") or "")[:120]}
        if hit.get("doc"):
            d = get(ks.FTC_TEXT, params={"docId": hit["doc"]["docId"], "docCnvrMnNo": hit["doc"]["docCnvrMnNo"]}, headers=UA, timeout=60)
            resp, order = ks.sections(ks.doc_text(d.text))
            amt = re.search(r"과징금\S{0,6}\s*[:：]?\s*([\d,]{4,})\s*(백만원|천원|원)", order) or re.search(r"([\d,]{4,})\s*(백만원|천원|원)", order)
            ceos = re.findall(r"대표이사\s+((?:[가-힣]○{1,3}|○{2,4})(?:\s*,\s*(?:[가-힣]○{1,3}|○{2,4}))*)", resp)
            out.update(order=order[:240], amount=won_text(amt.group(1), amt.group(2)) if amt else None,
                       ceos=[x.strip() for c in ceos for x in c.split(",")][:6])
        else:
            out["note"] = "개방문서 없음(PDF만)"
        return out
    except Exception as e:
        return {"status": "failed", "error": type(e).__name__}


def ftc_records(state):
    out = []
    for r in ((state or {}).get("rows") or {}).values():
        if not re.match(r"\d{4}-\d{2}-\d{2}", r.get("d") or ""):
            continue
        for i, org in enumerate(r.get("o") or []):
            out.append({"agency": "공정위", "id": f"{r['id']}:{i}", "org": clean_respondent(org), "date": r["d"], "inst": r.get("a"),
                        "url": f"{FTC_LIST}?caseNo={r['id'][4:]}"})
    return out


# ---------- 경력 칸과 잇기 ----------

TOP_ROLE = re.compile(r"대표\s*이사|대표(?!\s*단)|(?<!부)사장|부회장|회장|은행장|행장|\bCEO\b|최고경영자")
YEAR = r"(?:(?:19|20)\d{2}|['’]\d{2})"


def _year(s):
    s = s.strip("'’")
    return int(s) if len(s) == 4 else 2000 + int(s) if int(s) < 50 else 1900 + int(s)


def _years(seg, now):
    ys = re.findall(r"(?<![\d])(" + YEAR + r")(?:\s*[.년]\s*\d{1,2})?", seg)
    return [y for y in (_year(x) for x in ys) if 1950 <= y <= now.year + 1]


ONLY_PERIOD = re.compile(r"[\s()\[\]\d.,~∼\-–'’년월현재現]+")


def top_roles(career, segments, *, now):
    """경력 칸에서 '회사 + 최고 경영 직함' → [{org, role, start, end, current, seg}]. 기간을 못 읽으면 start/end None.
    한 마디에 여러 자리가 붙어 있으면('…부문장 에스엘 독립이사KB자산운용 대표이사 사장 SK증권 대표이사 사장') 자리마다 따로 보고,
    기간·현직 표시는 그 자리 몫의 글자(앞 자리 끝 ~ 다음 자리 앞)에서만 읽는다 — 11-05 실제: 마디 첫머리 '現)'를 뒤 자리들에도 붙여
    'SK증권 대표이사 ?~2026'으로 읽었다. 기간이 뒤 괄호로 따로 끊긴 마디('(2024~현재)')는 마지막 자리에 붙인다."""
    out = []
    segs = segments(career)
    for i, seg in enumerate(segs):
        tail = segs[i + 1] if i + 1 < len(segs) and ONLY_PERIOD.fullmatch(segs[i + 1]) else ""
        roles = list(TOP_ROLE.finditer(seg))
        prev = 0
        for j, role in enumerate(roles):
            raw_pre = seg[prev:role.start()]
            nxt = roles[j + 1].start() if j + 1 < len(roles) else len(seg)
            own = raw_pre + seg[role.start():nxt] + (" " + tail if j + 1 == len(roles) and tail else "")
            prev = role.end()
            pre = re.sub(r"^(?:[\s\-·ㆍ•()\[\]~∼\d.,년월'’]|現|前|現\)|前\)|현\s*\)|전\s*\)|\(현\)|\(전\)|현재)+", "", raw_pre)
            toks = re.findall(r"(?:㈜|\(주\))?[가-힣A-Za-z0-9&][가-힣A-Za-z0-9&\.\-]*(?:㈜|\(주\))?", pre)
            toks = [t for t in toks if not re.fullmatch(r"전|현|前|現|겸|및|등|상임|비상임|비상근|상근|부문|그룹|이사|대표이사|대표|사장|부사장", t)]
            if not toks:
                continue
            org = re.sub(r"^(?:㈜|\(주\))|(?:㈜|\(주\))$", "", toks[-1])
            if len(org) < 2 or re.search(r"대학|학회|협회|재단|위원회|연구원|정부|부처|청$|법원|검찰|공단|공사$|법무법인|회계법인", org) \
                    or re.search(r"법무법인|회계법인|세무법인|학회|협회|대학교?\s*\S*$", pre[-30:]):
                continue
            years = _years(own, now)
            # 현직: 이 자리 몫에 現·현재·열린 기간이 있거나, 마디 첫 자리이고 마디 머리에 現
            cur = bool(re.search(r"現|현\s*\)|\(현\)|현재|~\s*$|~\s*\)", own)) or (j == 0 and bool(re.match(r"\s*[\(\[]?\s*(?:現|현\s*\))", seg)))
            past = bool(re.search(r"前|전\s*\)|\(전\)", raw_pre)) or (j == 0 and bool(re.match(r"\s*[\(\[]?\s*(?:前|전\s*\))", seg)))
            cur = cur and not past
            start = min(years) if years else None
            end = now.year if cur else (max(years) if len(years) >= 2 else (start if start and not re.search(r"~|∼|-", own) else None))
            out.append({"org": org, "role": seg[role.start():role.end()], "start": start, "end": end, "current": cur, "seg": own.strip()[:100]})
    return out


def match(roles, records, *, lag_years=2):
    """경력 최고 경영 자리 × 공식 제재. 기간이 있으면 제재일이 [시작, 끝+lag] 안일 때만 'overlap', 기간을 못 읽으면 'timing_unknown'."""
    idx = {}
    for r in records:
        for k in org_keys(r["org"]):
            idx.setdefault(k, []).append(r)
    out = []
    for role in roles:
        seen = set()
        for k in org_keys(role["org"]):
            for r in idx.get(k, []):
                if r["id"] in seen:
                    continue
                seen.add(r["id"])
                y = int(r["date"][:4])
                if role["start"] and role["end"]:
                    if not (role["start"] <= y <= role["end"] + lag_years):
                        continue
                    timing = "overlap"
                elif role["start"] and not role["end"]:
                    if y < role["start"]:
                        continue
                    timing = "timing_unknown"
                else:
                    timing = "timing_unknown"
                out.append({"role": role, "record": r, "timing": timing})
    return out
