"""해외 기업결합 심사 공개 목록(12-08 새 감시): 중국 시장감독관리총국이 위임한 지방 시장감독국의 간이 사건 공시(经营者集中简易案件公示).

왜: EU 기업결합(M.12449 POSCO/JSW — 11-12 승인)은 이미 본다(eu_trade_defence_watch). 중국은 경쟁 당국이 심사하기 전에 간이 사건을
10일 공시한다 — 사건 이름(「A公司收购B公司股权案」·「A与B新设合营企业案」)과 공시표(交易概况·당사자 소개)에 한국 회사가 나온다
(검색으로 본 예: 2026-03 베이징 「合肥芯东进…收购株式会社东进世美肯部分业务案」 — 동진쎄미켐 중국 사업 매각). 거래가 한국에 알려지기 전에
나올 수 있다.

원천(12-08 탐침 #1572 — GitHub 실행에서 열림, robots.txt 없음(404)):
- 베이징 시장감독국 목록(15줄·다음 쪽): <li><a href="./YYYYMM/tYYYYMMDD_N.html" title="사건 이름">…</a><span> YYYY-MM-DD</span></li>
- 산시(陕西) 시장감독국 목록(20줄): <li class="list-item"><a href="./YYYYMM/t….html"><div class="text …">사건 이름</div><div class="time …">날짜</div></a></li>
충칭(연결 실패 — 중계 탐침 중)은 아직 안 읽는다.

12-08 탐침 4차(#1584 push): 총국 반독점 2국 첫 화면(www.samr.gov.cn/fldes/, robots.txt 404)에 '무조건 승인 경영자 집중 사건 목록' 주간 글
(/fldes/ajgs/wtjjz/art/YYYY/art_….html, 제목 'YYYY年MM月DD日—MM月DD日 无条件批准经营者集中案件列表') 8개가 걸린다. 글은 서버가 그린 표 —
줄마다 序号·案件名称·参与集中的经营者·审结时间(4칸, 첨부 없음). 총국 심사 사건이 승인된 그 주에 당사자 이름과 함께 나온다(간이 사건
공시 목록 칸은 화면이 나중에 불러와 안 읽는다). → 첫 화면의 주간 글 중 아직 안 읽은 것을 열어 사건 이름·당사자에서 출입처를 찾는다.

12-08 탐침(#1585 push): 인도 경쟁위원회(CCI)는 승인한 결합을 그날 'CCI approves …' 보도자료로 알린다(제목에 당사자). 목록 화면은 줄을
나중에 불러와(숨은 주소 안 씀) 서버가 그리는 상세 화면을 번호 순으로 읽는다 — /combination/press-release/details/{번호}/0(robots 허용,
제목 <h3>, 날짜 DD/MM/YYYY, 없는 번호는 HTTP 500). 번호는 보도자료 전체가 한 줄로 날짜 순(682=08-18·700=09-29·715=10-30·723=12-02).
POSCO·JSW 인도 합작(EU 11-12 승인, 경쟁지 12-01 단독)의 인도 승인이 여기 나온다.

12-08 미국 HSR 조기 종결: FTC가 달마다 연방관보에 'Granting of Requests for Early Termination of the Waiting Period under the Premerger
Notification Rules'를 낸다(다음 달 20일 무렵 — 2026-23714: 10/01~10/31 목록, 11-20 게재). 날짜 줄 'MM/DD/YYYY' 아래 '20262304 G 인수자; …'
줄(긴 줄은 들여쓴 다음 줄로 이어짐). 연방관보 문서 API(공식 문서화)로 최근 고시를 찾고, 본문은 govinfo 공식판부터 읽는다
(trade_remedy_watch.get_text — 관보 확인 화면 처리 같음). 2026-10 목록에 한화에어로스페이스 계열 거래가 있었다(출입처 아님 — 한화솔루션만 출입처).
12-08 사전 공개본: 첫 실행에서 9월분(2026-21630, 10-22 게재)의 'Korea Zinc Co., Ltd.; SOLARCYCLE, Inc.'(09-21 조기 종결)를 기준선으로 잡았는데,
글로벌이코노믹이 10-22 17:13 KST(관보 게재 06:00 ET = 20:00 KST 전)에 「고려아연, 美 태양광 재활용 거래 진전…FTC 대기기간 조기 종료」를 썼다
— 전날 08:45 ET(22:45 KST)에 나오는 사전 공개본(public inspection)으로 쓴 것. 사전 공개본 목록(current.json)의 FTC 고시도 함께 읽는다
(평일 23:10 KST 실행 칸 — Cloudflare 예약, 같은 문서 번호라 게재되면 같은 줄로 이어진다).

- 목록 첫 쪽만 읽는다(공시는 하루 몇 건). 사건 이름에 출입처 이름(중국어·영문)이 있으면 그 사건 화면 → 공시표(.docx면 交易概况 대목)까지.
  한 실행에 사건 화면 MAX_DETAIL건.
- 첫 실행은 기준선, 단 공시일이 14일 안이면 새 항목(AGENTS.md). 의견 마감 = 공시일 + 10일(공시 기간).
- 공개 로그는 건수만(사건 이름·회사 이름은 찍지 않는다). 결과는 기자 전용 저장소(overseas-mergers)로만.
"""
from __future__ import annotations

import datetime as dt
import html as htmllib
import io
import re
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "overseas_mergers/v1"
UA = {"User-Agent": "Mozilla/5.0 seoul-reporting-radar (newsroom research; merger review notices)"}
TIMEOUT = 40
PAUSE = 3.0
FRESH_DAYS = 14
COMMENT_DAYS = 10
MAX_DETAIL = 6
KEEP_NOTICES = 400
KEEP_EVENTS_DAYS = 400
SEEN_MAX = 3000

# 총국 무조건 승인 주간 목록(12-08 탐침 4차) — 첫 화면 한 번 + 안 읽은 주간 글(실행당 MAX_WEEKLY개)
SAMR = "https://www.samr.gov.cn"
SAMR_FRONT = SAMR + "/fldes/"
SAMR_AUTH = "중국 시장감독관리총국(무조건 승인 주간 목록)"
MAX_WEEKLY = 8
WEEKLY_A = re.compile(r"""<a\b[^>]*href=["'](/fldes/ajgs/wtjjz/art/(\d{4})/art_([0-9a-f]{12,40})\.html)["'][^>]*>([\s\S]{0,300}?)</a>""", re.I)
CN_DATE = re.compile(r"(20\d{2})\s*[年.\-/]\s*(\d{1,2})\s*[月.\-/]\s*(\d{1,2})")
# 인도 경쟁위원회(CCI) 승인 보도자료(12-08 탐침 #1585) — 상세 화면을 번호 순으로(마지막으로 읽은 번호 다음부터)
CCI = "https://www.cci.gov.in"
CCI_DETAIL = CCI + "/combination/press-release/details/{n}/0"
CCI_AUTH = "인도 경쟁위원회(CCI, 기업결합 승인 보도자료)"
CCI_START = 690          # 첫 실행은 여기부터(2026-09 초 — 9~12월 출입처 승인을 기준선으로 보이게)
CCI_MISSES = 4           # 없는 번호(HTTP 500·날짜 없음)가 연달아 이만큼이면 멈춘다 — 빠진 번호를 건너뛰고 다음 실행에 같은 번호부터
CCI_BUDGET = 8           # 평소 실행당 상세 화면 수(보도자료는 하루 0~2건)
CCI_FIRST_BUDGET = 45    # 첫 실행(690~지금)
CCI_TITLE = re.compile(r"""class=["']row content["'][^>]*>\s*<h3[^>]*>([\s\S]{5,800}?)</h3>""", re.I)
CCI_H3 = re.compile(r"<h3[^>]*>([\s\S]{5,800}?)</h3>", re.I)
DMY = re.compile(r"\b(\d{2})/(\d{2})/(20\d{2})\b")
# 미국 FTC HSR 조기 종결 월간 고시(연방관보) — 최근 고시 중 안 읽은 것(실행당 FTC_DOCS개)
FTC_AUTH = "미국 연방거래위원회(FTC, HSR 조기 종결 월간 고시)"
FTC_DOCS = 3
FTC_TITLE = re.compile(r"Early\s+Termination\s+of\s+the\s+Waiting\s+Period", re.I)
# 12-08 첫 실행(#1591): govinfo 공식판은 표를 글자로 그린다 — '20262000..................  G              Altaris Health Partners VI,'처럼
# 거래번호 뒤 점선, 당사자는 들여쓴 다음 줄들로 이어지고, 날짜 줄은 가운데 정렬·위아래 줄표(-----). 점선을 몰라 고시 3개가 '거래 줄 0'이었다
ET_LINE = re.compile(r"^\s*(\d{8})[.\s]*?\s+G\s+(\S.*?)\s*$")
MDY_LINE = re.compile(r"^\s*(\d{2})/(\d{2})/(20\d{2})\s*$")
ET_RANGE = re.compile(r"(\d{2})/(\d{2})/(20\d{2})\s+through\s+(\d{2})/(\d{2})/(20\d{2})", re.I)
# 12-10: 2026-05-14 게재 고시(2026-09704, 2026년 4월 조기 종결분)는 연방관보 공식판에 표가 그림으로만 실렸다(XML의 GPH — 글자판에는
# '[GRAPHIC] [TIFF OMITTED]'). 거래 줄을 읽을 수 없어 매 실행 '거래 줄 0'으로 원천 일부 실패(12-08 13:41부터 6회 연속)가 났다 —
# 그림 고시는 읽은 것으로 넘기고 '표가 그림이라 못 읽은 고시'로 따로 적는다(그 달 조기 종결은 미확인 — 원문 PDF로만).
GRAPHIC = re.compile(r"\[GRAPHIC\]|TIFF\s+OMITTED|<GPH\b", re.I)
ET_STOP = re.compile(r"^\s*(?:FOR FURTHER|By direction|\[FR Doc|BILLING CODE|Billing Code|SUPPLEMENTARY|Federal Trade Commission\s*$|\[\[Page)", re.I)
SOURCES = (
    # (열쇠, 나라, 기관, 목록 주소)
    ("bj", "중국", "베이징 시장감독국(총국 위임 간이 사건)", "https://scjgj.beijing.gov.cn/ztzl/gpjzyqjc/jyzjzajgs/jyzjzjyajgs/"),
    ("sn", "중국", "산시(陕西) 시장감독국(총국 위임 간이 사건)", "https://snamr.shaanxi.gov.cn/sy/ztzl/cjscgpjz/jyzjz/ajgs/jyzjzjyajgs/"),
)

# 출입처 이름(중국어 표기·영문). 계열사(포스코인터내셔널·포스코퓨처엠·한화 다른 계열 등)는 뺀다. '现代'·'韩华'처럼 혼자 쓰이는 낱말은 쓰지 않는다.
BEATS = [
    ("현대차", r"现代汽车|北京现代|Hyundai\s+Motor"),
    ("기아", r"起亚|\bKia\s+(?:Corporation|Motors|India)\b"),
    ("현대모비스", r"摩比斯|\bMobis\b"),
    ("현대위아", r"现代威亚|Hyundai\s+WIA"),
    ("HL만도", r"HL万都|万都(?:汽车|株式会社|移动|（|\()|\bMando\b"),
    ("한국타이어", r"韩泰轮胎|Hankook\s+Tire"),   # '韩泰'만은 지주사(한국앤컴퍼니) 쪽일 수 있어 뺀다
    ("넥센타이어", r"耐克森轮胎|Nexen\s+Tire"),
    ("금호타이어", r"锦湖轮胎|Kumho\s+Tire"),
    ("금호석유화학", r"锦湖石油化学|锦湖石化|Kumho\s+Petrochemical"),
    # 12-08: POSCO·JSW 인도 합작의 대상 회사 'Saffron Resources'(EU M.12449 — 두 회사가 Saffron Resources·POSCO Maharashtra를 공동 지배)는
    # CCI 보도자료 제목에 POSCO 없이 나올 수 있다(CCI 첫 실행 690~723번에 POSCO 제목 0건 — 승인 전이거나 이름이 다르게 적힘)
    ("포스코", r"浦项(?!国际|未来|化学|建设|DX|E&C)|\bPOSCO\b(?!\s*(?:International|Future|E&C|DX))|Saffron\s+Resources"),
    ("현대제철", r"现代制铁|现代钢铁|Hyundai\s+Steel"),
    ("세아제강", r"世亚制钢|SeAH\s+Steel"),
    ("동국씨엠", r"东国CM|Dongkuk\s+CM"),
    ("동국제강", r"东国制钢|Dongkuk\s+Steel"),
    ("고려아연", r"高丽亚铅|Korea\s+Zinc"),
    ("LS전선", r"LS电缆|LS电线|LS\s+Cable"),
    ("LS일렉트릭", r"LS电气|LS产电|LS\s+Electric"),
    ("HD현대일렉트릭", r"HD现代电气|HD\s+Hyundai\s+Electric"),   # '现代电气'만은 중국 회사 이름에 흔하다
    ("두산에너빌리티", r"斗山能源|斗山重工|Doosan\s+(?:Enerbility|Heavy|Power\s+Systems)"),
    ("대한전선", r"大韩电线|Taihan"),
    ("한화솔루션", r"韩华思路信|韩华解决方案|韩华新能源|韩华Q\s?CELLS|Hanwha\s+(?:Solutions|Q\s?CELLS)"),
    ("OCI", r"OCI株式会社|OCI\s+(?:Holdings|Company)"),
    ("LG화학", r"LG化学|乐金化学|LG\s+Chem\b"),
    ("롯데케미칼", r"乐天化学|Lotte\s+Chemical"),
    ("SK이노베이션", r"SK创新|SK\s+Innovation"),
    ("GS칼텍스", r"GS加德士|GS\s+Caltex"),
    ("S-OIL", r"S-OIL|S-Oil"),
    ("HD현대오일뱅크", r"现代炼油|Hyundai\s+Oilbank"),
    ("DL케미칼", r"DL化学|DL\s+Chemical|科腾聚合物|科腾化学|\bKraton\b"),   # 미국 자회사 크레이튼(科腾) — '科腾'만은 흔하다
    ("태광", r"太光产业|Taekwang"),
    ("KG스틸", r"KG钢铁|KG东部|KG\s+Steel"),
    ("KG모빌리티", r"KG移动|双龙汽车|KG\s+Mobility"),
    ("효성중공업(관련)", r"晓星重工|Hyosung\s+Heavy"),
    ("솔루스첨단소재", r"Solus\s+Advanced\s+Materials|Volta\s+Energy\s+Solutions"),   # 12-20 기자 명시(전지박 자회사 포함)
]
BEAT_RX = [(name, re.compile(rx, re.I)) for name, rx in BEATS]
RELATED = {"효성중공업(관련)"}
ITEM = re.compile(r"<li\b[\s\S]*?</li>", re.I)
HREF = re.compile(r"""href=["'](\./(\d{6})/t(\d{8})_(\d+)\.html?)["']""", re.I)
TITLE_ATTR = re.compile(r"""\btitle=["']([^"']+)["']""", re.I)
DATE = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
ATTACH = re.compile(r"""href=["']([^"']+\.(?:docx|doc|pdf|wps))["']""", re.I)
RULES = [
    "중국 간이 사건 공시는 경쟁 당국이 심사하기 전 10일 공고다 — 승인·거래 완료가 아니다(공시 뒤 심사·승인).",
    "사건 이름·공시표는 신고한 회사가 쓴 글이다. 지분율·금액·거래 구조는 공시표 원문과 회사로 확인한다.",
    "출입처 이름은 사건 이름(중국어·영문)에서 찾는다. 계열사(포스코인터내셔널·포스코퓨처엠 등)는 출입처가 아니다.",
    "목록 첫 쪽만 읽는다 — 조회 실패·못 읽은 쪽은 0건이 아니라 미확인.",
    "총국 무조건 승인 주간 목록은 심사가 끝난 사건이다(승인 = 거래 완료 아님). 같은 사건의 지방 간이 공시가 앞서 나왔을 수 있다.",
    "인도 CCI 보도자료는 승인 발표다(제목에 당사자). 거래 구조·지분은 보도자료 PDF와 회사로 확인한다. 상세 화면을 번호 순으로 읽어 빠진 번호는 건너뛴다.",
    "미국 FTC 조기 종결은 HSR 신고 대기 기간을 일찍 끝낸 것이다(승인·거래 완료 아님, 조기 종결을 청하지 않은 거래는 안 나온다). 고시는 다음 달 20일 무렵 게재.",
]


def beat_of(text):
    for name, rx in BEAT_RX:
        if rx.search(text or ""):
            return name
    return None


def plain(s):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def list_items(page):
    """목록 HTML → [{tid, href, title, posted}]. 줄마다 사건 화면 주소(./YYYYMM/tYYYYMMDD_N.html)·이름(title 속성 또는 글자)·날짜."""
    out, seen = [], set()
    for block in ITEM.findall(page or ""):
        m = HREF.search(block)
        if not m:
            continue
        tid = f"{m.group(3)}_{m.group(4)}"
        if tid in seen:
            continue
        seen.add(tid)
        t = TITLE_ATTR.search(block)
        title = htmllib.unescape(t.group(1)).strip() if t else ""
        text = plain(block)
        d = DATE.search(text)
        if not title:
            title = DATE.sub("", text).strip()
        posted = f"{d.group(1)}-{d.group(2)}-{d.group(3)}" if d else f"{m.group(3)[:4]}-{m.group(3)[4:6]}-{m.group(3)[6:]}"
        out.append({"tid": tid, "href": m.group(1), "title": title[:300], "posted": posted})
    return out


def cn_date(text):
    """'2026年11月23日'·'2026-11-23'·'2026.11.23' → '2026-11-23'(없으면 '')."""
    m = CN_DATE.search(text or "")
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ""


def weekly_links(page):
    """총국 반독점 2국 첫 화면 → 무조건 승인 주간 글 [{id, path, week}] (화면 순서 — 최신 먼저)."""
    out, seen = [], set()
    for m in WEEKLY_A.finditer(page or ""):
        if m.group(3) in seen:
            continue
        seen.add(m.group(3))
        t = TITLE_ATTR.search(m.group(0))
        week = htmllib.unescape(t.group(1)).strip() if t else plain(m.group(4))
        out.append({"id": m.group(3), "path": m.group(1), "week": week[:120]})
    return out


def weekly_rows(page):
    """주간 글의 표 → [{seq, case, parties, decided}] — 序号·案件名称·参与集中的经营者·审结时间(머리 줄은 뺀다)."""
    out = []
    for tr in re.findall(r"<tr\b[\s\S]*?</tr>", page or "", re.I):
        cells = [plain(c) for c in re.findall(r"<t[dh]\b[^>]*>([\s\S]*?)</t[dh]>", tr, re.I)]
        if len(cells) < 4 or "案件名称" in "".join(cells) or not cells[1]:
            continue
        out.append({"seq": re.sub(r"\D", "", cells[0])[:4] or str(len(out) + 1), "case": cells[1][:300], "parties": cells[2][:400],
                    "decided": cn_date(cells[3]) or cn_date(" ".join(cells[3:]))})
    return out


def samr_weekly(get, sleep, seen_all, known, events, have, fresh_from, stamp):
    """총국 무조건 승인 주간 목록 — 첫 화면의 주간 글 중 안 읽은 것을 열어 출입처 사건을 찾는다. 못 연 글은 다음 실행에 다시."""
    check = {"source": SAMR_AUTH, "key": "samr", "status": "ok", "listed": 0, "new": 0, "beat": 0, "read": 0}
    try:
        r = get(SAMR_FRONT, headers=UA, timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        arts = weekly_links(r.text)
        if not arts:
            raise RuntimeError("주간 목록 글 0개 — 화면 꼴 바뀜일 수 있음")
    except Exception as e:  # noqa: BLE001
        check.update(status="failed", error=str(e) if isinstance(e, RuntimeError) else type(e).__name__)
        return check
    first = not seen_all.get("samr")          # 주간 글을 하나도 못 읽은 실행 뒤에도 첫 실행으로 센다
    seen = set(seen_all.get("samr") or [])
    check["listed"] = len(arts)
    errors = []
    for a in [x for x in arts if x["id"] not in seen][:MAX_WEEKLY]:
        sleep(PAUSE)
        url = SAMR + a["path"]
        try:
            rr = get(url, headers=UA, timeout=TIMEOUT)
            if rr.status_code != 200:
                raise RuntimeError(f"HTTP {rr.status_code}")
            rows = weekly_rows(rr.text)
            if not rows:
                raise RuntimeError("표 0줄")
        except Exception as e:  # noqa: BLE001
            errors.append(str(e) if isinstance(e, RuntimeError) else type(e).__name__)
            continue
        seen.add(a["id"])
        check["new"] += 1
        check["read"] += 1
        for row in rows:
            company = beat_of(row["case"]) or beat_of(row["parties"])
            if not company:
                continue
            check["beat"] += 1
            nid = f"cnm:samr:{a['id']}:{row['seq']}"
            if nid in known:
                known[nid]["lastSeen"] = stamp
                continue
            day = row["decided"]
            rec = {"id": nid, "kind": "approval", "label": "시장감독관리총국 무조건 승인", "country": "중국", "authority": SAMR_AUTH, "company": company, "title": row["case"],
                   "parties": row["parties"], "decided": day, "posted": day, "week": a["week"], "url": url, "list": SAMR_FRONT,
                   "matchedBy": "사건 이름" if beat_of(row["case"]) else "당사자", "tier": "C" if company in RELATED else "A",
                   "firstSeen": stamp, "lastSeen": stamp}
            recent = bool(day) and day >= fresh_from
            if first and not recent:
                rec["baseline"] = True
            elif not recent:
                rec["stale"] = True
            known[nid] = rec
            if rec.get("baseline") or rec.get("stale") or nid in have:
                continue
            events.append({"id": nid, "kind": "중국 기업결합 무조건 승인(총국 주간 목록)", "tier": rec["tier"], "company": company, "country": "중국",
                           "date": day, "detectedAt": stamp, "url": url,
                           "text": f"중국 시장감독관리총국 무조건 승인 {day or '날짜 미기재'}(주간 목록 「{a['week']}」) · 사건 「{row['case']}」"
                                   f" · 참여 기업 「{row['parties'][:200]}」"
                                   " · 중국 경쟁 당국 승인(심사 끝 — 거래 완료 아님, 지분·금액·구조는 회사 확인)"})
            have.add(nid)
    if errors:
        check.update(status="partial", error=f"주간 글 {len(errors)}개 못 읽음({errors[0]}) — 다음 실행에 다시")
    seen_all["samr"] = sorted(seen)[-SEEN_MAX:]
    return check


def cci_page(page):
    """CCI 보도자료 상세 화면 → (제목, 날짜 YYYY-MM-DD). 제목은 본문 칸의 <h3>, 날짜는 제목 뒤 첫 DD/MM/YYYY."""
    m = CCI_TITLE.search(page or "") or next((x for x in CCI_H3.finditer(page or "") if re.search(r"approv|Commission|CCI", plain(x.group(1)), re.I)), None)
    if not m:
        return "", ""
    d = DMY.search(plain((page or "")[m.end():m.end() + 6000]))
    return plain(m.group(1))[:400], (f"{d.group(3)}-{d.group(2)}-{d.group(1)}" if d else "")


def cci_releases(get, sleep, seen_all, known, events, have, fresh_from, stamp):
    """CCI 보도자료 상세 화면을 마지막으로 읽은 번호 다음부터 차례로. 없는 번호(HTTP 500)가 CCI_MISSES번 이어지면 멈춘다."""
    check = {"source": CCI_AUTH, "key": "cci", "status": "ok", "listed": 0, "new": 0, "beat": 0, "read": 0}
    got = {int(x) for x in seen_all.get("cci") or [] if str(x).isdigit()}
    first = not got
    n = max(got) + 1 if got else CCI_START
    budget, misses = (CCI_FIRST_BUDGET if first else CCI_BUDGET), 0
    last = dict(seen_all.get("cciLast") or {})
    while budget > 0 and misses < CCI_MISSES:
        budget -= 1
        sleep(PAUSE)
        try:
            r = get(CCI_DETAIL.format(n=n), headers=UA, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            check.update(status="partial" if check["read"] else "failed", error=f"번호 {n} {type(e).__name__} — 다음 실행에 같은 번호부터")
            break
        if r.status_code not in (200, 404, 500):
            check.update(status="partial" if check["read"] else "failed", error=f"번호 {n} HTTP {r.status_code} — 다음 실행에 같은 번호부터")
            break
        title, day = cci_page(r.text) if r.status_code == 200 else ("", "")
        if not (title and day):
            misses += 1
            n += 1
            continue
        misses = 0
        got.add(n)
        last = {"n": n, "date": day}
        check["read"] += 1
        check["new"] += 1
        company = beat_of(title)
        if company:
            check["beat"] += 1
            nid = f"cnm:cci:{n}"
            url = CCI_DETAIL.format(n=n)
            if nid in known:
                known[nid]["lastSeen"] = stamp
            else:
                rec = {"id": nid, "kind": "approval", "label": "경쟁위원회(CCI) 승인 보도자료", "country": "인도", "authority": CCI_AUTH,
                       "company": company, "title": title, "decided": day, "posted": day, "url": url, "list": CCI + "/combination/press-release",
                       "matchedBy": "보도자료 제목", "tier": "C" if company in RELATED else "A", "firstSeen": stamp, "lastSeen": stamp}
                recent = day >= fresh_from
                if first and not recent:
                    rec["baseline"] = True
                elif not recent:
                    rec["stale"] = True
                known[nid] = rec
                if not (rec.get("baseline") or rec.get("stale") or nid in have):
                    events.append({"id": nid, "kind": "인도 기업결합 승인(CCI 보도자료)", "tier": rec["tier"], "company": company, "country": "인도",
                                   "date": day, "detectedAt": stamp, "url": url,
                                   "text": f"인도 경쟁위원회(CCI) 보도자료 {day} · 「{title}」"
                                           " · 인도 경쟁 당국 승인(거래 완료 아님 — 지분·금액·구조는 보도자료 PDF·회사 확인)"})
                    have.add(nid)
        n += 1
    check["listed"] = check["read"]
    if last:
        check["last"], check["lastDate"] = last.get("n"), last.get("date")
        seen_all["cciLast"] = last
    seen_all["cci"] = sorted(got)[-SEEN_MAX:]
    return check


def et_rows(text):
    """FTC 조기 종결 고시 본문(줄바꿈 유지) → [{no, parties, granted}]. 날짜 줄이 그 아래 거래 줄의 날짜, 들여쓴 다음 줄은 앞 거래에 잇는다."""
    out, day, cont = [], "", False
    for ln in (text or "").splitlines():
        if not ln.strip():
            cont = False
            continue
        m = MDY_LINE.match(ln)
        if m:
            day, cont = f"{m.group(3)}-{m.group(1)}-{m.group(2)}", False
            continue
        m = ET_LINE.match(ln)
        if m:
            out.append({"no": m.group(1), "parties": re.sub(r"\s+", " ", m.group(2)), "granted": day})
            cont = True
            continue
        if cont and out and ln[:1].isspace() and not ET_STOP.match(ln):
            out[-1]["parties"] = f"{out[-1]['parties']} {ln.strip()}"[:600]
        else:
            cont = False
    return out


def ftc_early_terminations(get, sleep, seen_all, known, events, have, fresh_from, stamp):
    """미국 FTC HSR 조기 종결 월간 고시(연방관보 문서 API) — 안 읽은 고시를 govinfo 공식판부터 읽어 거래 당사자에서 출입처를 찾는다.
    새 항목 여부는 고시 게재일 기준(조기 종결일은 한 달 넘게 앞일 수 있다 — 게재가 공개 시점)."""
    import trade_remedy_watch as trw
    check = {"source": FTC_AUTH, "key": "ftc", "status": "ok", "listed": 0, "new": 0, "beat": 0, "read": 0}
    params = [("conditions[agencies][]", "federal-trade-commission"), ("conditions[term]", '"Early Termination"'), ("conditions[type][]", "NOTICE"),
              ("order", "newest"), ("per_page", "6")] + [("fields[]", f) for f in ("title", "publication_date", "html_url", "document_number", "raw_text_url")]
    try:
        r = get(trw.FR_API, params=params, headers={"User-Agent": trw.UA, "Accept": "application/json"}, timeout=TIMEOUT)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        docs = [d for d in (r.json().get("results") or []) if FTC_TITLE.search(d.get("title") or "") and d.get("document_number")]
        if not docs:
            raise RuntimeError("고시 0건 — 검색 조건·꼴 바뀜일 수 있음")
    except Exception as e:  # noqa: BLE001
        check.update(status="failed", error=str(e) if isinstance(e, RuntimeError) else type(e).__name__)
        return check
    # 사전 공개본(게재 전날 08:45 ET): 문서 API에 아직 없는 FTC 조기 종결 고시 — 같은 꼴로 앞에 붙인다. 실패해도 문서 API 쪽은 그대로
    try:
        rp = get(trw.PI_API, headers={"User-Agent": trw.UA, "Accept": "application/json"}, timeout=TIMEOUT)
        pis = (rp.json().get("results") or []) if rp.status_code == 200 else []
        if rp.status_code != 200:
            check["piError"] = f"HTTP {rp.status_code}"
    except Exception as e:  # noqa: BLE001
        pis, check["piError"] = [], type(e).__name__
    known_nos = {d["document_number"] for d in docs}
    pi_docs = [{"document_number": x["document_number"], "publication_date": x.get("publication_date"), "title": x.get("toc_doc") or x.get("title") or "",
                "html_url": x.get("html_url") or "", "raw_text_url": x.get("raw_text_url"), "pi": True}
               for x in pis if isinstance(x, dict) and x.get("document_number") and x["document_number"] not in known_nos and x.get("raw_text_url")
               and "federal-trade-commission" in {a.get("slug") for a in x.get("agencies") or [] if isinstance(a, dict)}
               and re.search(r"Early\s+Termination", f"{x.get('toc_doc') or ''} {x.get('title') or ''}", re.I)]
    docs = pi_docs + docs
    check["pi"] = len(pi_docs)
    first = not seen_all.get("ftc")           # 고시를 하나도 못 읽은 실행(12-08 첫 실행 — 거래 줄 0) 뒤에도 첫 실행으로 센다
    seen = set(seen_all.get("ftc") or [])
    graphic = set(seen_all.get("ftcGraphic") or [])
    # 12-13: 그림 고시의 게재일 — 화면의 '그 달'이 어느 달인지 몰랐다(2026-09704는 2026-05-14 게재). 목록에 남아 있으면 앞 실행 고시도 채운다
    graphic_pub = {k: v for k, v in dict(seen_all.get("ftcGraphicPub") or {}).items() if k in graphic}
    for d in docs:
        if d["document_number"] in graphic and d.get("publication_date"):
            graphic_pub[d["document_number"]] = str(d["publication_date"])
    check["listed"] = len(docs)
    errors = []
    for d in [x for x in docs if x["document_number"] not in seen][:FTC_DOCS]:
        sleep(PAUSE)
        body, err = trw.get_text(d.get("raw_text_url") or d.get("html_url"), get=get, headers={"User-Agent": trw.UA, "Accept": "text/plain,text/html"})
        text = trw.text_lines(body) if body else ""
        rows = et_rows(text)
        if not rows and body and GRAPHIC.search(body):
            seen.add(d["document_number"])          # 표가 그림 — 다시 받아도 글자가 없다(미확인으로 따로 적음)
            graphic.add(d["document_number"])
            if d.get("publication_date"):
                graphic_pub[d["document_number"]] = str(d["publication_date"])
            continue
        if not rows:
            errors.append(err or "거래 줄 0")
            continue
        seen.add(d["document_number"])
        check["new"] += 1
        check["read"] += 1
        pub = str(d.get("publication_date") or "")
        rg = ET_RANGE.search(text)
        span = f"{rg.group(3)}-{rg.group(1)}-{rg.group(2)}~{rg.group(6)}-{rg.group(4)}-{rg.group(5)}" if rg else ""
        if pub >= str(check.get("lastPub") or ""):
            check.update(lastDoc=d["document_number"], lastPub=pub, span=span, rows=len(rows), lastPi=bool(d.get("pi")))
        for row in rows:
            company = beat_of(row["parties"])
            if not company:
                continue
            check["beat"] += 1
            nid = f"cnm:ftc:{row['no']}"
            if nid in known:
                known[nid]["lastSeen"] = stamp
                continue
            rec = {"id": nid, "kind": "approval", "label": "미 FTC HSR 조기 종결", "country": "미국", "authority": FTC_AUTH, "company": company,
                   "title": row["parties"][:300], "parties": row["parties"], "decided": row["granted"], "posted": pub, "published": pub,
                   "notice": d["document_number"], "span": span, "url": d.get("html_url") or "", "list": "https://www.federalregister.gov/",
                   **({"pi": True} if d.get("pi") else {}),
                   "matchedBy": "거래 당사자", "tier": "C" if company in RELATED else "A", "firstSeen": stamp, "lastSeen": stamp}
            recent = bool(pub) and pub >= fresh_from
            if first and not recent:
                rec["baseline"] = True
            elif not recent:
                rec["stale"] = True
            known[nid] = rec
            if rec.get("baseline") or rec.get("stale") or nid in have:
                continue
            events.append({"id": nid, "kind": "미국 HSR 조기 종결(FTC 월간 고시)", "tier": rec["tier"], "company": company, "country": "미국",
                           "date": pub, "detectedAt": stamp, "url": rec["url"],
                           "text": f"미 FTC HSR 대기 기간 조기 종결 {row['granted'] or '날짜 미기재'}(연방관보 {pub}{' 게재 예정 — 사전 공개본' if d.get('pi') else ''} 월간 고시 {d['document_number']}, 거래번호 {row['no']})"
                                   f" · 당사자 「{row['parties'][:240]}」"
                                   " · 미국 경쟁 당국 신고 대기 끝(거래 완료 아님 — 인수 대상·금액은 회사 확인)"})
            have.add(nid)
    if errors:
        check.update(status="partial", error=f"고시 {len(errors)}개 못 읽음({errors[0]}) — 다음 실행에 다시")
    # '마지막 고시'는 실행을 넘어 가장 새 것(12-10 화면: 못 읽었던 6월 고시를 다시 읽은 실행이 11월 고시 기록을 덮어 '마지막 고시 2026-14664'로 보였다).
    # 이미 읽은 고시가 목록에 더 새것으로 있으면(옛 규칙에 덮인 기록) 그 고시 번호·게재일로 고친다(기간·줄 수는 모름 — 비움)
    prev_last = dict(seen_all.get("ftcLast") or {})
    newest_seen = max((d for d in docs if d["document_number"] in seen and d.get("publication_date")),
                      key=lambda d: (str(d["publication_date"]), d["document_number"]), default=None)
    if newest_seen and str(newest_seen["publication_date"]) > str(prev_last.get("lastPub") or ""):
        prev_last = {"lastDoc": newest_seen["document_number"], "lastPub": str(newest_seen["publication_date"]), "lastPi": bool(newest_seen.get("pi"))}
    if check.get("lastDoc") and str(check.get("lastPub") or "") >= str(prev_last.get("lastPub") or ""):
        seen_all["ftcLast"] = {k: check[k] for k in ("lastDoc", "lastPub", "span", "rows", "lastPi") if k in check}
    elif prev_last:
        for k in ("lastDoc", "lastPub", "span", "rows", "lastPi"):
            check.pop(k, None)
        check.update(prev_last)
        seen_all["ftcLast"] = prev_last
    seen_all["ftc"] = sorted(seen)[-SEEN_MAX:]
    seen_all["ftcGraphic"] = sorted(graphic)[-SEEN_MAX:]
    seen_all["ftcGraphicPub"] = {k: v for k, v in graphic_pub.items() if k in set(seen_all["ftcGraphic"])}
    if graphic:
        check["graphic"] = sorted(graphic)[-6:]
        pubs = {k: graphic_pub[k] for k in check["graphic"] if k in graphic_pub}
        if pubs:
            check["graphicPub"] = pubs
    return check


def docx_text(content):
    """공시표 .docx → 글(문단마다 줄바꿈). 표준 라이브러리(zipfile)만."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    return htmllib.unescape(re.sub(r"<[^>]+>", "", xml))


def overview(text):
    """공시표 글 → 交易概况(거래 개요) 대목(400자)."""
    m = re.search(r"交易概况[^\n]*\n?([\s\S]{0,700}?)(?:参与集中的经营者简介|简易案件理由|$)", text or "")
    return re.sub(r"\s+", " ", m.group(1)).strip()[:400] if m else ""


def detail(get, sleep, url):
    """사건 화면 → (첨부 주소, 交易概况, 오류)."""
    sleep(PAUSE)
    try:
        r = get(url, headers=UA, timeout=TIMEOUT)
    except Exception as e:  # noqa: BLE001
        return None, "", type(e).__name__
    if r.status_code != 200:
        return None, "", f"HTTP {r.status_code}"
    a = ATTACH.search(r.text or "")
    if not a:
        return None, "", None
    att = urljoin(url, a.group(1))
    if not att.lower().endswith(".docx"):
        return att, "", None
    sleep(PAUSE)
    try:
        rr = get(att, headers=UA, timeout=TIMEOUT)
        if rr.status_code != 200:
            return att, "", f"공시표 HTTP {rr.status_code}"
        return att, overview(docx_text(rr.content)), None
    except Exception as e:  # noqa: BLE001
        return att, "", f"공시표 {type(e).__name__}"


def run(now, previous=None, *, get=None, sleep=time.sleep):
    if get is None:
        import requests
        get = requests.get
    prev = previous or {}
    stamp = now.isoformat(timespec="seconds")
    fresh_from = (now.date() - dt.timedelta(days=FRESH_DAYS)).isoformat()
    seen_all = dict(prev.get("seen") or {})
    known = {x["id"]: x for x in prev.get("notices") or [] if isinstance(x, dict) and x.get("id")}
    events = [e for e in prev.get("events") or [] if isinstance(e, dict)]
    have = {e.get("id") for e in events}
    checks, budget = [], MAX_DETAIL
    for i, (key, country, authority, url) in enumerate(SOURCES):
        if i:
            sleep(PAUSE)
        check = {"source": authority, "key": key, "status": "ok", "listed": 0, "new": 0, "beat": 0, "read": 0}
        try:
            r = get(url, headers=UA, timeout=TIMEOUT)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            items = list_items(r.text)
            if not items:
                raise RuntimeError("목록 0줄 — 화면 꼴 바뀜일 수 있음")
        except Exception as e:  # noqa: BLE001
            check.update(status="failed", error=str(e) if isinstance(e, RuntimeError) else type(e).__name__)
            checks.append(check)
            continue
        first = key not in seen_all
        seen = set(seen_all.get(key) or [])
        check["listed"] = len(items)
        for x in items:
            nid = f"cnm:{key}:{x['tid']}"
            if x["tid"] not in seen:
                check["new"] += 1
            seen.add(x["tid"])
            company = beat_of(x["title"])
            if not company:
                continue
            check["beat"] += 1
            if nid in known:
                known[nid]["lastSeen"] = stamp
                continue
            deadline = (dt.date.fromisoformat(x["posted"]) + dt.timedelta(days=COMMENT_DAYS)).isoformat()
            rec = {"id": nid, "country": country, "authority": authority, "company": company, "title": x["title"], "posted": x["posted"],
                   "commentUntil": deadline, "url": urljoin(url, x["href"]), "list": url, "matchedBy": "사건 이름",
                   "tier": "C" if company in RELATED else "A", "firstSeen": stamp, "lastSeen": stamp}
            recent = x["posted"] >= fresh_from
            if first and not recent:
                rec["baseline"] = True
            elif not recent:
                rec["stale"] = True
            if budget > 0 and not rec.get("baseline"):
                budget -= 1
                att, summ, err = detail(get, sleep, rec["url"])
                check["read"] += 1
                if att:
                    rec["attachment"] = att
                if summ:
                    rec["overview"] = summ
                if err:
                    rec["detailError"] = err
            known[nid] = rec
            if rec.get("baseline") or rec.get("stale") or nid in have:
                continue
            events.append({"id": nid, "kind": "중국 기업결합 간이 사건 공시(심사 전)", "tier": rec["tier"], "company": company, "country": country,
                           "date": x["posted"], "detectedAt": stamp, "url": rec["url"],
                           "text": f"{authority} 공시 {x['posted']}(의견 마감 {deadline}) · 사건 「{x['title']}」"
                                   + (f" · 거래 개요 「{rec['overview'][:240]}」" if rec.get("overview") else "")
                                   + " · 중국 경쟁 당국 간이 사건 공시(심사 전 공고 — 승인·거래 완료 아님, 지분·금액·구조는 공시표·회사 확인)"})
            have.add(nid)
        seen_all[key] = sorted(seen)[-SEEN_MAX:]
        checks.append(check)
    sleep(PAUSE)
    checks.append(samr_weekly(get, sleep, seen_all, known, events, have, fresh_from, stamp))
    checks.append(cci_releases(get, sleep, seen_all, known, events, have, fresh_from, stamp))
    checks.append(ftc_early_terminations(get, sleep, seen_all, known, events, have, fresh_from, stamp))
    status = "failed" if all(c["status"] == "failed" for c in checks) else "partial" if any(c["status"] != "ok" for c in checks) else "ok"
    keep_from = (now - dt.timedelta(days=KEEP_EVENTS_DAYS)).isoformat()
    notices = sorted(known.values(), key=lambda x: (x.get("posted") or "", x.get("firstSeen") or ""), reverse=True)[:KEEP_NOTICES]
    events = sorted((e for e in events if str(e.get("detectedAt")) >= keep_from), key=lambda e: e["detectedAt"], reverse=True)[:200]
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": checks, "seen": seen_all, "notices": notices, "events": events,
            "sources": [{"key": k, "country": c, "authority": a, "url": u} for k, c, a, u in SOURCES]
                       + [{"key": "samr", "country": "중국", "authority": SAMR_AUTH, "url": SAMR_FRONT}, {"key": "cci", "country": "인도", "authority": CCI_AUTH, "url": CCI + "/combination/press-release"},
                          {"key": "ftc", "country": "미국", "authority": FTC_AUTH, "url": "https://www.federalregister.gov/"}],
            "rules": RULES}


def main():
    import os
    import private_store
    now = dt.datetime.now(KST)
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token:
        try:
            previous = private_store.get("overseas-mergers", token)
        except private_store.StoreError as e:
            print(f"::warning title=overseas-mergers-state::이전 상태 조회 실패({e}) — 이번 실행은 기준선")
    doc = run(now, previous)
    new = [e for e in doc["events"] if e.get("detectedAt") == doc["generatedAt"]]
    parts = [f"{c['source'].replace('(총국 위임 간이 사건)', '').replace('(무조건 승인 주간 목록)', ' 주간 승인').replace('(CCI, 기업결합 승인 보도자료)', '(CCI)').replace('(FTC, HSR 조기 종결 월간 고시)', '(FTC 조기 종결)')} {c['status']} 목록 {c['listed']}줄 · 새 줄 {c['new']} · 출입처 {c['beat']} · 읽음 {c['read']}"
             + (f" · {c['error']}" if c.get("error") else "") for c in doc["checks"]]
    print(f"::notice title=overseas-mergers::상태 {doc['status']} · 이번 새 이벤트 {len(new)} · " + " / ".join(parts))
    if not token:
        print("::warning title=overseas-mergers-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if doc["status"] == "failed" and not previous:
        sys.exit("해외 기업결합 목록 조회 실패 — 저장하지 않음(0건 아님)")
    status = private_store.put("overseas-mergers", doc, token)
    print(f"::notice title=overseas-mergers-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
