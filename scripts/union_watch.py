"""노조 성명·보도자료 — 산별노조 공개 게시판에 출입처 이름이 나온 새 글(기자 전용 저장소 union-notices).

- 왜: 경쟁지 [단독] 30일 역추적에서 레이더가 못 잡은 26건 중 노사·안전 기사(포스코 임단협 재개, 현대제철 노동자 사망, 기아 노조원
  정보 유출, 현대모비스 램프사업 분할 가처분, 현대제철 경조휴가 차별)가 많았다. 노조는 성명·보도자료를 자기 게시판에 먼저 올린다.
- 원천(11-03 탐침 146·148): 금속노조(kmwu.kr) '보도자료/성명'(ce_B12) — robots.txt는 /adm/만 막음, 11-03 「[보도자료] 현대위아 특수사업부
  노동…」·「[보도자료] 금호타이어 광주공장 끼임…」. 화섬식품노조(kctfu.org) '보도자료/성명'(bodo)·'주요소식'(news) — robots.txt 없음.
  둘 다 그누보드(목록 → 글: <title>·bo_v_info '작성일 26-11-03 21:34'·bo_v_con 본문).
- 새 글(본 wr_id 아님)만 글을 열어 제목·본문 앞부분에서 출입처 이름을 찾는다(요청 2초 간격, 게시판마다 한 실행 15건 —
  금속노조 누리집은 robots.txt Crawl-delay 180초를 지켜 181초 간격·게시판마다 2건, 11-08).
- 등급: 제목·본문 첫머리에 사망·사고·파업·쟁의·결렬·폐쇄·매각·분할·구조조정·해고·가처분·고발·원청 교섭 같은 낱말이 있으면 A, 아니면 B.
  출입처 이름이 제목에 없고 본문에만 있으면 한 단계 내린다.
- 노조 발표는 한쪽 주장이다 — 회사 입장·사실관계(사고 경위·교섭 일정)는 확인해야 한다. 첫 실행은 기준선. 공개 로그는 건수만.
"""
from __future__ import annotations

import datetime as dt
import html
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "union_notices/v1"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; union public statements)"}
BOARDS = [("금속노조 보도자료/성명", "https://www.kmwu.kr", "ce_B12"),
          ("화섬식품노조 보도자료/성명", "https://kctfu.org", "bodo"),
          ("화섬식품노조 주요소식", "https://kctfu.org", "news"),
          # 지부·지회 소식(11-08 탐침 201): 금속노조 '지역소식'(ce_B13) — 인천·구미·경주지부 소식지, 금속충남통신, GGM지회 단식농성 등.
          # 현대차지부·기아지부 같은 개별 노조 누리집은 GitHub에서 주소가 열리지 않았다(hhu.or.kr 등 연결 실패).
          ("금속노조 지역소식(지부·지회)", "https://www.kmwu.kr", "ce_B13")]
PAUSE = 2.0
PER_BOARD = 15
# robots.txt 'Crawl-delay: 180'(kmwu.kr, 11-08 탐침 200 확인 — 11-03 탐침 때는 /adm/ 막음만 보고 2초 간격으로 읽었다). 같은 누리집 요청 사이
# 181초를 둔다. 그래서 이 누리집은 게시판마다 한 실행에 글 2개까지만 열고(나머지는 다음 실행), 실행은 최대 약 15분이 걸린다.
CRAWL_DELAY = {"https://www.kmwu.kr": 181.0}
SLOW_PER_BOARD = 2
KEEP_DAYS = 60
UNION_BEATS = [
    ("현대차", r"현대자동차|현대차(?!증권)"), ("기아", r"기아(?=차|자동차|지부|지회|노조|사측|노동자|오토랜드)|기아(?![가-힣])"),
    ("현대모비스", r"현대모비스|(?<![가-힣])모비스"), ("현대위아", r"현대위아"), ("HL만도", r"(?:HL|에이치엘)\s?만도|(?<![가-힣])만도(?![가-힣])"),
    ("한국GM", r"한국\s?(?:GM|지엠)"), ("KG모빌리티", r"(?:KG|케이지)\s?모빌리티"), ("르노코리아", r"르노코리아"),
    ("한국타이어", r"한국타이어"), ("넥센타이어", r"넥센타이어"), ("금호타이어", r"금호타이어"),
    ("포스코", r"포스코(?!퓨처엠|인터내셔널|이앤씨|DX|엠텍|플로우|스틸리온|홀딩스|케미칼)"), ("현대제철", r"현대제철"),
    ("KG스틸", r"(?:KG|케이지)\s?스틸"), ("세아제강", r"세아제강"), ("동국제강", r"동국제강"), ("동국씨엠", r"동국씨엠"),
    ("고려아연", r"고려아연"), ("영풍", r"영풍(?=제련소|석포|그룹|\s|$|,|·|은|는|이|가|의|에)|석포제련소"),
    ("HD현대일렉트릭", r"(?:HD|에이치디)?\s?현대일렉트릭"), ("LS일렉트릭", r"(?:LS|엘에스)\s?일렉트릭"), ("대한전선", r"대한전선"),
    ("LS전선", r"(?:LS|엘에스)\s?전선"), ("LS MnM", r"(?:LS|엘에스)\s?(?:MnM|엠앤엠)"), ("두산에너빌리티", r"두산에너빌리티"),
    ("GS칼텍스", r"(?:GS|지에스)\s?칼텍스"), ("한화솔루션", r"한화솔루션|한화큐셀"), ("OCI", r"(?<![가-힣A-Za-z])OCI(?!\s?홀딩스)|오씨아이"),
    ("태광", r"태광산업"), ("동성케미칼", r"동성케미칼"), ("DL케미칼", r"(?:DL|디엘)\s?케미칼"), ("LG화학", r"(?:LG|엘지)\s?화학"),
    ("롯데케미칼", r"롯데케미칼"), ("금호석유화학", r"금호석유화학|금호석화"), ("S-OIL", r"에쓰\s?-?\s?오일|S-?OIL"),
    ("SK이노베이션", r"(?:SK|에스케이)\s?이노베이션"), ("HD현대오일뱅크", r"현대오일뱅크"),
    ("솔루스첨단소재", r"솔루스첨단소재"),   # 12-20 기자 명시
]
BEAT_RX = [(k, re.compile(v, re.I)) for k, v in UNION_BEATS]
A_WORDS = re.compile(r"사망|숨져|숨진|중대재해|끼임|추락|폭발|화재|파업|쟁의|결렬|폐쇄|매각|분할|구조조정|희망퇴직|해고|가처분|고발|고소|"
                     r"원청\s?교섭|교섭\s?거부|불법\s?파견|직장\s?폐쇄|감산|휴업|공장\s?이전|철수")


# 12-23: 12-12 머리 칸 건너뛰기 뒤 실제로 잡힌 금속노조 글 셋(한국지엠지부 12-14·12-15·12-16) 모두 '앞부분'이 여전히 제목·배포 머리·
# 휴대전화로 시작했다 — 보이는 글자로는 시험과 똑같아 제목 대조·전화번호 찾기가 둘 다 빗나간 것으로 보아, 눈에 안 보이는 글자(폭 없는
# 빈칸 U+200B·BOM·줄표 대용 문자)를 의심한다(원문 바이트는 여기서 못 열어 미확인). 본문·제목에서 폭 없는 글자를 지운다.
INVISIBLE = re.compile(r"[\u00ad\u200b-\u200f\u2060-\u2064\ufeff]")


def tidy(s):
    return re.sub(r"\s+", " ", INVISIBLE.sub("", html.unescape(re.sub(r"<[^>]+>", " ", s or "")))).strip()


def beats_in(text):
    hits = []
    for k, rx in BEAT_RX:
        m = rx.search(text or "")
        if m:
            hits.append((m.start(), k))
    return [k for _, k in sorted(hits)]


def list_ids(page, bo):
    out = []
    for wid in re.findall(r'bo_table=' + re.escape(bo) + r'&(?:amp;)?wr_id=(\d+)', page or ""):
        if wid not in out:
            out.append(wid)
    return out


# 그누보드 글 보기에서 본문(bo_v_con) 뒤에 오는 것: 목록·추천 단추, 공유, 댓글, 이전·다음 글, 바닥글
END_MARKS = ('id="bo_v_bot"', 'id="bo_v_share"', 'id="bo_v_act"', 'id="bo_vc"', 'class="bo_v_nb"', 'id="bo_v_nb"', 'id="ft"', "<footer", "게시글 보기 끝")


def parse_post(page):
    title = re.search(r'<h2[^>]*id="bo_v_title"[^>]*>(.*?)</h2>', page, re.S)
    title = tidy(title.group(1)) if title else tidy((re.search(r"<title>(.*?)</title>", page, re.S) or [None, ""])[1]).split(" > ")[0]
    title = re.sub(r"^(?:보도자료|성명|주요소식)\s+", "", title).strip()
    info = page.find("bo_v_info")
    date = None
    m = re.search(r"작성일\s*(\d{2})-(\d{2})-(\d{2})\s+(\d{2}):(\d{2})", tidy(page[info: info + 1500]) if info >= 0 else "")
    if m:
        date = f"20{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}:{m.group(5)}:00+09:00"
    con = page.find("bo_v_con")
    chunk = page[con: con + 60000] if con >= 0 else ""
    # 11-27 운영: 금속노조 지역소식 「[충남원청투본] 18호 …」(본문은 이미지, 글자는 제목 한 줄)의 앞부분이 '목록 중앙선거관리위원회 로그인
    # 개인정보취급방침 PC버전보기 서울시 중구 정동길 5 …'(목록 단추·바닥글)까지 읽었다 — 그누보드 본문 뒤 표지(bo_v_bot·ft 등)에서 끊는다
    ends = [i for i in (chunk.find(m) for m in END_MARKS) if i > 0]
    if ends:
        cut = min(ends)
        tag = chunk.rfind("<", 0, cut)   # 표지가 든 태그('<div id="bo_v_bot"')의 시작에서
        chunk = chunk[:tag if tag > 0 and ">" not in chunk[tag:cut] else cut]
    body = tidy(re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", chunk)) if con >= 0 else ""
    body = re.sub(r'^bo_v_con"?[^>]*>\s*', "", body)
    return {"title": title, "date": date, "body": body}


NEAR = 80   # 이름이 본문 앞부분(600자) 밖에만 있을 때 사건 낱말이 이 거리(앞뒤 글자 수) 안에 있어야 B
HEAD = 600  # 사건 낱말을 찾는 본문 앞부분(tier_of) — 이름이 여기 안에 있으면 글의 주제로 본다

# 12-05 일정 달력: 취재요청·기자회견·결의대회 글의 '■ 일시 : 2026년 11월 17일(화) 13시 이후 …', '■ 장소 : 국회 본관 앞 계단'
# (금속노조 ce_B12 220909 실제 글, 12-05 열람)을 읽어 출입처 일정 달력에 노조 일정으로 넣는다. 노조 발표 일정이라 바뀔 수 있다
MEETING = re.compile(r"취재\s*요청|기자\s*회견|결의\s*대회|집회|출정식|선포식|토론회|간담회|추모제|문화제")
WHEN = re.compile(r"일\s*시\s*[:：]\s*(?:(\d{4})\s*[년.]\s*)?(\d{1,2})\s*[월.]\s*(\d{1,2})\s*일?\s*(?:\(\s*[월화수목금토일]\s*\))?\s*"
                  r"(?:(오전|오후)\s*)?(?:(\d{1,2})\s*(?:시|:)\s*(?:(\d{1,2})\s*분?|(반))?)?")
WHERE = re.compile(r"장\s*소\s*[:：]\s*([^■○□▶◆●※\n]{2,80})")
WHERE_STOP = re.compile(r"\s(?:주\s*최|주\s*관|참\s*석|내\s*용|문\s*의|순\s*서|사\s*회)\s*[:：]|\s-\s")


def event_of(title, body, posted):
    """취재요청·기자회견 등 글이면 {'date','time','place'} — 일시를 못 읽으면 None. 연도가 없으면 게시일 연도(게시 달보다 6달 넘게 앞이면 다음 해)."""
    if not MEETING.search(title or "") and not MEETING.search((body or "")[:200]):
        return None
    m = WHEN.search(body or "")
    if not m:
        return None
    try:
        py = int(str(posted or "")[:4])
    except ValueError:
        py = None
    year = int(m.group(1)) if m.group(1) else py
    if year is None:
        return None
    mon, day = int(m.group(2)), int(m.group(3))
    if not m.group(1) and py and posted and mon < int(str(posted)[5:7] or 0) - 6:
        year += 1
    try:
        d = dt.date(year, mon, day)
    except ValueError:
        return None
    t = ""
    if m.group(5):
        h = int(m.group(5)) + (12 if m.group(4) == "오후" and int(m.group(5)) < 12 else 0)
        mi = 30 if m.group(7) else int(m.group(6) or 0)
        if 0 <= h < 24 and 0 <= mi < 60:
            t = f"{h:02d}:{mi:02d}" + (" 이후" if re.match(r"\s*이후", (body or "")[m.end(): m.end() + 6]) else "")
    pl = WHERE.search(body or "")
    place = ""
    if pl:
        place = WHERE_STOP.split(pl.group(1))[0].strip(" ,·")[:40]
    return {"date": d.isoformat(), "time": t, "place": place}


def near_event(text, companies):
    """출입처 이름(본문 속 어느 자리든) 앞뒤 NEAR자 안에 사건 낱말이 있나."""
    for k, rx in BEAT_RX:
        if k not in companies:
            continue
        for m in rx.finditer(text or ""):
            if A_WORDS.search(text[max(0, m.start() - NEAR): m.end() + NEAR]):
                return True
    return False


def first_pos(text, companies):
    pos = [m.start() for k, rx in BEAT_RX if k in companies for m in [rx.search(text or "")] if m]
    return min(pos) if pos else None


def tier_of(title, body, in_title, companies=None):
    t = "A" if A_WORDS.search(title) or A_WORDS.search(body[:HEAD]) else "B"
    if not in_title:
        t = {"A": "B", "B": "C"}[t]
        # 11-22 운영: 화섬식품노조 「3D프린터 활용 교사의 희귀암 공무상 재해 인정, 같은 사유로 사망한 교사…」가 본문 끝 단체 소개의
        # '포스코 퇴직자 폐암' 한 줄로 포스코 B — 제목의 '사망'은 포스코 일이 아니었다. 이름이 앞부분 밖에만 있으면 이름 가까이에 사건 낱말이 있어야 B.
        if t == "B" and companies:
            p = first_pos(body[:2000], companies)
            if p is not None and p >= HEAD and not near_event(body[:2000], companies):
                t = "C"
    return t


TAG = re.compile(r"^\s*(?:[\[［(【][^\]］)】]{1,12}[\]］)】]\s*)+")
FOLLOW_DAYS = 4


def core_title(title):
    """'[취재요청] 동희오토 민주노조 인정! … 기자회견' → 머리 꼬리표([취재요청]·[보도자료]·[성명])·'발언문'을 뺀 본 제목(빈칸 없이)."""
    t = TAG.sub("", str(title or ""))
    t = re.sub(r"\s*(?:발언문|기자회견문|보도자료|자료)\s*$", "", t)
    return re.sub(r"\s+", "", t)


# 보도자료 머리 연락처 칸: '…배포 | 지부장 … | 전화 … | 담당 … 010-0000-0000 | 텔레그램 t.me/…' — 12-12 운영: 금속노조 글 넷 모두
# '앞부분' 240자 가운데 절반 넘게가 제목 되풀이·배포 머리·대변인 전화번호였다. 머리 칸 낱말이 앞에 있을 때만, 첫 400자 안의
# 마지막 연락처(휴대전화·전자우편·텔레그램 주소) 뒤에서 본문을 시작한다.
CONTACT = re.compile(r"01\d[-\u2010-\u2015\u2212.\s)]?\d{3,4}[-\u2010-\u2015\u2212.\s]?\d{4}|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|t\.me/\S+")
HEAD_WORD = re.compile(r"배포|대변인|담당|전화|전송|지부장|위원장")


def body_lead(body, title=""):
    """본문 앞부분: 제목 되풀이·보도자료 머리 연락처 칸을 건너뛴 본문(머리 칸이 없으면 그대로)."""
    b = INVISIBLE.sub("", str(body or "")).strip()
    t = re.sub(r"\s+", " ", INVISIBLE.sub("", str(title or ""))).strip()
    if t and re.sub(r"\s+", " ", b[:len(t) + 20]).startswith(t):
        cut = len(t)
        while cut < len(b) and re.sub(r"\s+", " ", b[:cut]).strip() != t:
            cut += 1
        b = b[cut:].lstrip(" |·-")
    last = None
    for m in CONTACT.finditer(b[:400]):
        last = m
    if last and HEAD_WORD.search(b[:last.start()]):
        rest = b[last.end():].lstrip(" |·-")
        if len(rest) >= 40:
            return rest
    return b


def fold_followups(events, posts):
    """같은 게시판에 같은 행사 글이 며칠 사이 두 번 오르면(취재요청 → 보도자료·발언문) 뒤 글은 C — 11-15~11-19 금속노조:
    동희오토·현대차그룹사 3대 요구안·현대글로비스광주지회 기자회견이 [취재요청]·[보도자료] 두 줄씩 B로 떴다. 한 번만 고친다."""
    told = []
    for e in sorted(events, key=lambda e: str(e.get("detectedAt") or "")):
        core = core_title(e.get("title"))
        at = str(e.get("detectedAt") or "")
        if len(core) < 12:
            continue
        first = next((t for t in told if t[0] == e.get("board") and (t[1].startswith(core) or core.startswith(t[1]))
                      and at[:10] <= (dt.date.fromisoformat(t[2][:10]) + dt.timedelta(days=FOLLOW_DAYS)).isoformat()), None)
        if first and e.get("tier") in ("A", "B") and not e.get("followOf"):
            e["tier"], e["followOf"] = "C", first[3]
            e["text"] = str(e.get("text") or "") + f" — {first[2][5:10]} 같은 행사 글을 먼저 알림(C)"
            if e.get("id") in posts:
                posts[e["id"]] = {**posts[e["id"]], "tier": "C", "followOf": first[3]}
        elif not first:
            told.append((e.get("board"), core, at, e.get("id")))


def run(now, previous=None, *, get=None, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    prev = previous if isinstance(previous, dict) and previous.get("schema") == SCHEMA else {}
    stamp = now.isoformat(timespec="seconds")
    seen = {k: list(v) for k, v in (prev.get("seen") or {}).items()}
    known = {x["id"]: x for x in prev.get("posts") or [] if isinstance(x, dict) and x.get("id")}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict)]
    checks = []
    used = set()

    def wait(base):
        # 같은 누리집은 robots.txt Crawl-delay만큼, 다른 누리집으로 넘어갈 때는 2초
        if base in used:
            sleep(CRAWL_DELAY.get(base, PAUSE))
        elif used:
            sleep(PAUSE)
        used.add(base)

    for label, base, bo in BOARDS:
        key = f"{base}|{bo}"
        first = key not in seen
        wait(base)
        try:
            r = get(f"{base}/bbs/board.php", params={"bo_table": bo}, headers=UA, timeout=30)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            ids = list_ids(r.text, bo)
            if not ids:
                raise RuntimeError("목록 0줄 — 형식 바뀜일 수 있음")
        except Exception as e:  # noqa: BLE001
            checks.append({"source": label, "status": "failed", "returned": 0, "error": f"{type(e).__name__}: {str(e)[:60]}"})
            continue
        if first:   # 첫 실행: 지금 목록은 기준선(글은 열지 않는다)
            seen[key] = ids[:200]
            checks.append({"source": label, "status": "ok", "returned": len(ids), "note": "첫 실행 기준선"})
            continue
        new = [i for i in ids if i not in seen[key]][:SLOW_PER_BOARD if base in CRAWL_DELAY else PER_BOARD]
        bad = 0
        for wid in new:
            wait(base)
            try:
                d = get(f"{base}/bbs/board.php", params={"bo_table": bo, "wr_id": wid}, headers=UA, timeout=30)
                if d.status_code != 200:
                    raise RuntimeError(f"HTTP {d.status_code}")
                post = parse_post(d.text)
            except Exception:  # noqa: BLE001
                bad += 1
                continue   # 다음 실행에 다시
            seen[key] = ([wid] + seen[key])[:300]
            in_title = beats_in(post["title"])
            comps = list(dict.fromkeys(in_title + beats_in(post["body"][:2000])))
            if not comps:
                continue
            tier = tier_of(post["title"], post["body"], bool(in_title), comps)
            pid = f"un:{bo}:{wid}"
            m = next(rx.search(post["body"]) for k, rx in BEAT_RX if k == comps[0]) if not in_title and comps else None
            lead = body_lead(post["body"], post["title"])
            # 이름이 본문에만 있으면 이름 앞뒤를 보이되, 그 이름이 머리 칸(지부 이름 '한국지엠지부' 등)에만 걸리면 머리 칸 뒤에서 다시 찾는다
            # (12-15 「[취재요청] 부평 자동차 공장 아카이빙…」: 앞부분이 제목·배포 머리·휴대전화로 시작)
            off = len(post["body"]) - len(lead) if lead and post["body"].endswith(lead) else 0
            if m and m.start() < off:
                m = next(rx.search(post["body"], off) for k, rx in BEAT_RX if k == comps[0])
            excerpt = (post["body"][max(off, m.start() - 80): m.end() + 160] if m else lead[:240]).strip()
            rec = {"id": pid, "board": label, "title": post["title"][:200], "date": post["date"], "companies": comps, "company": comps[0],
                   "tier": tier, "inTitle": bool(in_title), "excerpt": excerpt[:260], "url": f"{base}/bbs/board.php?bo_table={bo}&wr_id={wid}",
                   "firstSeen": stamp}
            ev = event_of(post["title"], post["body"], post["date"])
            if ev:
                rec["event"] = ev
            known[pid] = rec
            if tier in ("A", "B"):
                events.append({"id": pid, "tier": tier, "kind": "노조 성명·보도자료", "company": comps[0], "board": label, "title": rec["title"],
                               "detectedAt": stamp, "url": rec["url"],
                               "text": (f"{label} 「{rec['title']}」({(post['date'] or '')[:16].replace('T', ' ') or '게시 시각 미확인'})"
                                        + (f" · 출입처 {'·'.join(comps)}" if len(comps) > 1 else "")
                                        + ("" if in_title else " · 이름은 본문에만") + f" · 앞부분 「{excerpt[:200]}」"
                                        + " · 노조 발표(한쪽 주장) — 회사 입장·사실관계 확인")})
        checks.append({"source": label, "status": "ok" if not bad else "partial", "returned": len(ids), "opened": len(new) - bad,
                       **({"error": f"글 {bad}건 읽기 실패"} if bad else {})})
    fold_followups(events, known)
    keep = (now - dt.timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    ok = [c for c in checks if c["status"] != "failed"]
    status = "failed" if not ok else "complete" if all(c["status"] == "ok" for c in checks) else "partial"
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": checks, "seen": seen,
            "posts": sorted((x for x in known.values() if str(x.get("firstSeen")) >= keep), key=lambda x: str(x.get("date") or x.get("firstSeen")), reverse=True)[:300],
            "events": sorted((e for e in events if str(e.get("detectedAt")) >= keep), key=lambda e: e["detectedAt"], reverse=True)[:200],
            "rules": ["금속노조·화섬식품노조 공개 게시판(보도자료·성명·주요소식, 금속노조 지역소식의 지부·지회 소식지)의 새 글 중 제목·본문 앞부분에 출입처 이름이 나온 것. 노조 발표는 한쪽 주장이다 — 회사 입장·사실관계 확인.",
                      "금속노조 누리집은 robots.txt의 요청 간격(180초)을 지켜 게시판마다 한 실행에 글 2개까지만 연다 — 새 글이 많으면 다음 실행으로 넘어간다(늦게 잡힐 수 있음).",
                      "사망·사고·파업·쟁의·결렬·폐쇄·매각·분할·구조조정·해고·가처분·고발·원청 교섭 낱말이 있으면 A, 아니면 B. 이름이 본문에만 있으면 한 단계 내리고, 그 이름이 본문 앞 600자 밖에만 있으면 이름 앞뒤 80자 안에 사건 낱말이 있어야 B(없으면 C — 이름이 배경으로만 나온 글).",
                      "첫 실행은 기준선(그때 목록의 글은 열지 않음). 조회 실패 게시판은 0건이 아니라 미확인."]}


def main():
    import private_store
    now = dt.datetime.now(KST).replace(microsecond=0)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("union-notices", token)
        except private_store.StoreError as e:
            print(f"::warning title=union-notices-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
        if private_store.late_scheduled_duplicate(previous, now, hours=2):
            return
    doc = run(now, previous)
    new = [e for e in doc["events"] if e["detectedAt"] == doc["generatedAt"]]
    print(f"::notice title=union-notices::상태 {doc['status']} · 보관 {len(doc['posts'])}건 · 이번 새 이벤트 {len(new)} · "
          + " / ".join(f"{c['source']} {c['status']}({c.get('returned', 0)}, 연 글 {c.get('opened', 0)})" for c in doc["checks"]))
    if not token:
        print("::warning title=union-notices-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed":
        sys.exit("노조 게시판 조회 전체 실패 — 이전 결과 유지(0 아님)")
    status = private_store.put("union-notices", doc, token)
    print(f"::notice title=union-notices-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
