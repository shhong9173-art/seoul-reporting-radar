"""중국 무역구제(상무부 무역구제조사국 trb.mofcom.gov.cn — 반덤핑·반보조금·보장조치 공고) — 한국산 사건의 새 공고.

근거(12-07 기자 "새 원천은 언제든지 환영"): 중국은 한국산 석유화학 제품을 잇달아 반덤핑으로 묶는다 — 11-30 상무부 공고 2026년 제62호
(일본·미국·한국·말레이시아산 폴리페닐렌설파이드(PPS) 반덤핑 일몰 재심 판정: 12-01부터 5년 더, 한국 업체 26.4~46.8%)는 레이더에 없었다.
무역협회 수입규제DB는 2차 정리라 늦다(10-29 뒤 갱신 없음). 출입처(LG화학·롯데케미칼·금호석유화학·한화솔루션·포스코 등) 품목이 걸리면 기사다.

탐침(12-07, 기자 컴퓨터 브라우저): 무역구제조사국 첫 화면(정적 HTML)의 '贸易救济调查' 칸에 최근 공고 6건 —
`<a href="/myjjdc/art/2026/art_<hex>.html" title="전체 제목">…</a><span>2026-11-30</span>`. 공고 쪽은 `<div id="artitle">제목</div>`,
`【发布文号】商务部公告2026年第62号`·`【发文日期】2026年11月30日`, 본문 `<div id="zoom">`(업체별 세율: '韩国公司 1.东丽尖端素材株式会社 26.4%
（Toray Advanced Materials Korea Inc.）…'). 목록 쪽(/myjjdc/index.html)은 숨은 API로 그려서 쓰지 않는다 — 첫 화면만 본다(공고는 주 몇 건이라 6건이면 된다).
robots.txt: trb.mofcom.gov.cn은 없음(HTTPS 404 — RFC 9309상 전부 허용). www.mofcom.gov.cn은 'User-agent: * Disallow: /'라 그 호스트는 열지 않는다
(11-30 탐침 때 둘을 함께 보고 '보류'했던 것 — 12-07 호스트별로 다시 확인). 실행마다 robots.txt를 다시 보고, 막히면 읽지 않는다.

하는 일: 첫 화면 '贸易救济调查' 칸의 공고마다(처음 보는 것만, 한 실행 DETAIL_BUDGET건) 공고 쪽을 읽어 제목·문호·발문일·본문의 한국 여부,
한국 업체 세율 줄, 본문에 나온 출입처 이름(중국어·영문)을 적는다. 등급: A = 제목에 한국 + 출입 업종 품목 + 굵은 단계(개시·예비·최종·일몰 재심
개시·판정·종료), 또는 본문에 출입처 이름 + 굵은 단계. B = 제목에 한국(그 밖), 또는 본문에 출입처 이름. C = 본문에만 한국(질문서 배포 등).
한국이 전혀 없는 공고는 남기지 않는다(seen만). 첫 실행은 기준선이지만 발문일이 14일 안인 한국 공고는 새 항목(AGENTS.md).
결과는 기자 전용 저장소(cn-trade-remedy)로만 — 공개 로그에는 건수만.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import robots_rfc  # noqa: E402

SCHEMA = "cn_trade_remedy/v1"
KST = dt.timezone(dt.timedelta(hours=9))
SITE = "https://trb.mofcom.gov.cn"
HOME = SITE + "/"
ROBOTS = SITE + "/robots.txt"
UA = {"User-Agent": "Mozilla/5.0 seoul-reporting-radar (reporter research)"}
AGENTS = ("seoul-reporting-radar", "claudebot", "anthropic-ai", "claude-web", "claude-user", "claude-searchbot")
DETAIL_BUDGET = 4
PAUSE = 2.0
RECENT_DAYS = 14          # 첫 실행 기준선 예외(AGENTS.md)
EVENT_DAYS = 120
KEEP_ENTRIES = 80
KOREA = re.compile(r"韩国|大韩民国|韓國|Korea", re.I)
LIST_A = re.compile(r"""(?is)<a[^>]+href=["'](/myjjdc/art/\d{4}/art_[0-9a-f]+\.html)["'][^>]*?title=["']([^"']+)["'][^>]*>.*?</a>\s*<span>\s*(\d{4}-\d{2}-\d{2})\s*</span>""")
# 중국어 품목 → (한국어, 보도 대조 낱말, 출입 업종 품목 여부 — 출입처가 만드는 품목). 위에서부터 첫 일치.
CN_PRODUCT = [
    (r"不锈钢", "스테인리스강", ["스테인리스"], True),
    (r"镀锌|涂层板|彩涂", "도금·컬러강판", ["도금강판", "컬러강판"], True),
    (r"热轧", "열연강판", ["열연"], True),
    (r"冷轧", "냉연강판", ["냉연"], True),
    (r"取向电工钢|电工钢|硅钢", "전기강판", ["전기강판"], True),
    (r"钢管|管材", "강관", ["강관"], True),
    (r"钢|铁", "철강재", ["철강"], True),
    (r"多晶硅", "폴리실리콘", ["폴리실리콘"], True),
    (r"聚氯乙烯", "PVC", ["PVC", "폴리염화비닐"], True),
    (r"丙烯腈[-—–]?丁二烯[-—–]?苯乙烯|ABS", "ABS 수지", ["ABS"], True),
    (r"聚碳酸酯", "폴리카보네이트(PC)", ["폴리카보네이트"], True),
    (r"双酚A", "비스페놀A", ["비스페놀", "BPA"], True),
    (r"苯酚", "페놀", ["페놀"], True),
    (r"丙酮", "아세톤", ["아세톤"], True),
    (r"甲基丙烯酸甲酯", "MMA", ["MMA", "메타크릴산메틸"], True),
    (r"丁腈橡胶", "니트릴고무(NBR)", ["NBR", "니트릴고무"], True),
    (r"丁苯橡胶", "SBR(합성고무)", ["SBR", "합성고무"], True),
    (r"顺丁橡胶|聚丁二烯", "부타디엔고무(BR)", ["부타디엔고무", "합성고무"], True),
    (r"三元乙丙|乙丙橡胶", "EPDM", ["EPDM"], True),
    (r"卤化丁基橡胶|丁基橡胶", "부틸고무", ["부틸고무"], False),
    (r"乙二醇", "에틸렌글리콜(EG)", ["에틸렌글리콜", "MEG"], True),
    (r"苯乙烯", "스티렌모노머(SM)", ["스티렌"], True),
    (r"对苯二甲酸", "PTA", ["PTA", "테레프탈산"], True),
    (r"聚乙烯", "폴리에틸렌(PE)", ["폴리에틸렌"], True),
    (r"聚丙烯", "폴리프로필렌(PP)", ["폴리프로필렌"], True),
    (r"环氧氯丙烷", "에피클로로히드린(ECH)", ["에피클로로히드린"], True),
    (r"聚甲醛", "폴리옥시메틸렌(POM)", ["POM", "폴리옥시메틸렌"], False),
    (r"聚苯硫醚", "폴리페닐렌설파이드(PPS)", ["PPS", "폴리페닐렌설파이드"], False),
    (r"乙叉降冰片烯", "에틸리덴노보넨(ENB)", ["ENB"], False),
    (r"对位芳纶|芳纶", "아라미드", ["아라미드"], False),
    (r"光纤|光缆", "광섬유", ["광섬유"], False),
    (r"轮胎", "타이어", ["타이어"], True),
    (r"电线|电缆", "전선", ["전선"], True),
    (r"变压器", "변압기", ["변압기"], True),
    (r"锌", "아연", ["아연"], True),
    (r"铜", "구리", ["구리", "동"], True),
]
# 중국어 공고에 나올 수 있는 출입처 이름(중국어). 영문 이름은 미국 감시의 목록(trade_remedy_watch.BEAT_NAMES)을 같이 쓴다.
CN_NAMES = [("LG화학", r"LG化学|LG化學"), ("롯데케미칼", r"乐天化学|樂天化學"), ("금호석유화학", r"锦湖石油化学|錦湖石油化學"),
            ("한화솔루션", r"韩华思路信|韩华化学|韓華"), ("포스코", r"浦项(?:制铁|钢铁)?(?:株式会社)?(?!.{0,4}(?:未来|国际))"),
            ("현대제철", r"现代制铁|現代製鐵"), ("동국제강", r"东国制钢"), ("세아제강", r"世亚制钢"), ("고려아연", r"高丽亚铅|高麗亞鉛"),
            ("S-OIL", r"S-OIL|双龙炼油"), ("SK이노베이션", r"SK创新"), ("HD현대오일뱅크", r"现代(?:Oilbank|炼油|石油银行)"),
            ("GS칼텍스", r"GS加德士"), ("한국타이어", r"韩泰轮胎"), ("금호타이어", r"锦湖轮胎"), ("넥센타이어", r"耐克森轮胎")]
STRONG = ("조사 개시", "예비 판정", "최종 판정", "일몰 재심 개시", "일몰 재심 판정", "조사 종료")


def now_kst():
    return dt.datetime.now(KST)


def plain(raw):
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", " ", t))).strip()


def latin_spaced(text):
    """영문 이름 앞뒤에 빈칸 — 한자도 \\w라 '株式会社（LG Chem, Ltd.）'에서 \\bLG가 안 맞을 수 있다."""
    return re.sub(r"([A-Za-z][A-Za-z0-9&.,'\- ]*[A-Za-z0-9.])", r" \1 ", text or "")


def robots_ok(text):
    """robots.txt 글 → 우리(seoul-reporting-radar·AI 봇) 또는 모든 로봇(*)에 '/'·'/myjjdc'가 막혔는지. True면 읽어도 된다."""
    groups, cur, rules = [], [], False
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        k, v = (x.strip() for x in line.split(":", 1))
        k = k.lower()
        if k == "user-agent":
            if rules:
                cur, rules = [], False
            if not cur:
                groups.append((cur, []))
            cur.append(v.lower())
        elif k in ("disallow", "allow") and groups:
            rules = True
            groups[-1][1].append((k, v))
    mine = [g for g in groups if any(a in AGENTS for a in g[0])] or [g for g in groups if "*" in g[0]]
    for _, rs in mine:
        for k, v in rs:
            if k == "disallow" and v and ("/myjjdc/".startswith(v) or v == "/"):
                return False
    # 12-17: RFC 9309(가장 긴 규칙·'*'·'$' 패턴)와 3.12 robotparser로도 첫 화면·공고 경로가 허용돼야 읽는다
    return all(robots_rfc.allowed_both(text or "", AGENTS, u) for u in ("/", "/myjjdc/"))


def product_of(title):
    m = re.search(r"进口(.{2,40}?)(?:所适用|发起|反倾销|反补贴|保障措施|产业损害|的期终|的期中|作出|案)", title or "")
    cn = m.group(1).strip("的 ") if m else ""
    for rx, ko, words, beat in CN_PRODUCT:
        if re.search(rx, cn or title or ""):
            return cn, ko, words, beat
    return cn, None, [], False


def kind_of(title):
    """공고 제목(중국어) → 한국어 단계. 순서가 중요하다: 일몰 재심 판정 제목에도 '反倾销措施'가, 개시 제목에도 '立案调查'가 들어간다."""
    t = title or ""
    if re.search(r"调查问卷|问卷", t):
        return "질문서 배포"
    if re.search(r"执行提示", t):
        return "집행 안내"
    if re.search(r"期终复审.{0,6}(?:立案|调查)|发起.{0,30}期终复审", t) and not re.search(r"裁定", t):
        return "일몰 재심 개시"
    if re.search(r"期终复审裁定|期终复审.{0,6}裁定", t):
        return "일몰 재심 판정"
    if re.search(r"期中复审|新出口商复审|倾销及倾销幅度期间复审", t):
        return "중간·신규 수출자 재심"
    if re.search(r"延长.{0,20}(?:调查期限|期限)", t):
        return "조사 기간 연장"
    if re.search(r"初裁|初步裁定", t):
        return "예비 판정"
    if re.search(r"终裁|最终裁定", t):
        return "최종 판정"
    if re.search(r"终止.{0,20}调查|调查.{0,6}终止", t):
        return "조사 종료"
    if re.search(r"价格承诺", t):
        return "가격 약속"
    if re.search(r"听证会", t):
        return "공청회"
    if re.search(r"立案调查|发起.{0,12}调查", t):
        return "조사 개시"
    return "공고"


def duty_of(title):
    t = title or ""
    return "반보조금(상계관세)" if "反补贴" in t else "보장조치(세이프가드)" if "保障措施" in t else "반덤핑"


def parse_home(raw):
    """첫 화면 HTML → [{url, title, date}] ('贸易救济调查' 칸의 /myjjdc/art/ 링크 — 제목은 title 속성의 전체 제목)."""
    out, seen = [], set()
    for href, title, date in LIST_A.findall(raw or ""):
        url = SITE + href
        if url in seen:
            continue
        seen.add(url)
        out.append({"url": url, "title": html.unescape(re.sub(r"\s+", " ", title)).strip()[:300], "date": date})
    return out


def korean_rates(text):
    """본문 '韩国公司 1.东丽尖端素材株式会社 26.4% （Toray Advanced Materials Korea Inc.） … 3.其他韩国公司 46.8%' → [{name, en, rate}].
    서술 문장의 '韩国公司26.4%—46.8%'(범위)는 머리말로 치지 않는다 — 머리말 뒤에 '1.'이 와야 한다."""
    m = re.search(r"韩国公司\s*1\s*[.．、]", text or "")
    if not m:
        return []
    seg = text[m.start() + 4:]
    end = re.search(r"(?:日本|美国|欧盟|马来西亚|印度|台湾地区|泰国|新加坡|印度尼西亚|越南|英国|俄罗斯|巴西|沙特阿拉伯|其他国家)(?:\s*\S{0,6})?公司\s*1\s*[.．、]|[一二三四五六七八九十]、", seg)
    seg = seg[:end.start()] if end else seg[:1500]
    out = []
    for n, name, rate, en in re.findall(r"(\d{1,2})\s*[.．、]\s*([^\d%％（(]{2,60}?)\s*(\d{1,3}(?:\.\d+)?)\s*[%％]\s*(?:[（(]\s*([^）)]{2,120}?)\s*[）)])?", seg):
        out.append({"name": name.strip(), "en": (en or "").strip(), "rate": f"{rate}%"})
        if len(out) >= 12:
            break
    return out


def beat_names(text):
    names = [ko for ko, rx in CN_NAMES if re.search(rx, text or "")]
    try:
        from trade_remedy_watch import BEAT_NAMES
    except Exception:  # noqa: BLE001
        BEAT_NAMES = []
    spaced = latin_spaced(text)
    names += [ko for ko, rx in BEAT_NAMES if ko not in names and re.search(rx, spaced, re.I)]
    return names


def parse_detail(raw):
    """공고 쪽 → 제목·문호·발문일·본문 한국 여부·한국 업체 세율·출입처 이름·사실 문장."""
    title = plain((re.search(r"(?is)<div[^>]+id=[\"']artitle[\"'][^>]*>(.*?)</div>", raw or "") or [None, ""])[1])
    head = plain((re.search(r"(?is)<div[^>]+class=[\"']art-con-gonggao[\"'][^>]*>(.*?)</div>", raw or "") or [None, ""])[1])
    zm = re.search(r"(?is)<div[^>]+id=[\"']zoom[\"'][^>]*>(.*)", raw or "")
    body = plain(zm.group(1)) if zm else ""
    body = re.split(r"信息刊物|主办单位：", body)[0]
    doc_no = (re.search(r"【发布文号】\s*([^【]{2,40}?)\s*(?:【|$)", head) or [None, ""])[1].strip()
    d = re.search(r"【发文日期】\s*(\d{4})年(\d{1,2})月(\d{1,2})日", head) or re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日\s*$", body[-60:])
    issued = ""
    if d:
        try:
            issued = dt.date(int(d.group(1)), int(d.group(2)), int(d.group(3))).isoformat()
        except ValueError:
            issued = ""
    sents = [s.strip() + "。" for s in re.split(r"。", body) if len(s.strip()) >= 12]
    keys = re.compile(r"韩国|[%％]|自\d{4}年\d{1,2}月\d{1,2}日起|裁定|立案|实施期限|调查期")
    facts = []
    for s in sents:
        if keys.search(s) and s not in facts:
            facts.append(s[:240])
        if len(facts) >= 4:
            break
    rates = korean_rates(body)
    return {"title": title, "docNo": doc_no, "issued": issued, "koreaBody": bool(KOREA.search(body)), "rates": rates,
            "companies": beat_names(body), "facts": facts, "read": True}


def tier_of(e):
    det = e.get("detail") or {}
    strong = e["kind"] in STRONG
    if (e["korea"] and e.get("beat") and strong) or (det.get("companies") and strong):
        return "A"
    if e["korea"] or det.get("companies"):
        return "B"
    return "C"


OTHER_KOREAN = re.compile(r"^其他(?:韩国)?(?:公司|企业)$")


def rate_label(r):
    """12-12: 본문 표 끝줄 '其他韩国公司'(그 밖의 한국 업체 일괄 세율)은 회사 이름이 아니다 — 우리말로 적는다."""
    if r.get("en"):
        return r["en"]
    return "그 밖의 한국 업체" if OTHER_KOREAN.match(r.get("name") or "") else r.get("name") or ""


def event_text(e):
    det = e.get("detail") or {}
    bits = [f"중국 상무부 무역구제 공고({e['duty']}) — {e['kind']}: 「{e['title'][:200]}」",
            f"품목 {e['productKo']}({e['productCn']})" if e.get("productKo") else f"품목 {e.get('productCn') or '제목 참조'}(출입 업종 밖·미분류)",
            f"발문 {det.get('issued') or e['date']}"]
    if det.get("docNo"):
        bits.append(det["docNo"])
    if not e["korea"]:
        bits.append("제목엔 한국 없음 — 본문에 한국")
    if det.get("rates"):
        bits.append("한국 업체 세율 " + " · ".join(f"{rate_label(r)} {r['rate']}" for r in det["rates"][:6]))
    if det.get("companies"):
        bits.append(f"본문에 출입처 {'·'.join(det['companies'])}")
    return " · ".join(bits) + " (중국 상무부 무역구제조사국 공고 — 세율·대상 업체·시행일은 원문 확인)"


def event_id(e):
    return f"cntr:{e['url'].rsplit('/', 1)[-1].rsplit('.', 1)[0][4:24]}"


def event_of(e, stamp):
    det = e.get("detail") or {}
    return {"id": event_id(e), "kind": f"중국 무역구제({e['kind']})", "tier": e["tier"], "duty": e["duty"],
            "product": e.get("productKo") or e.get("productCn") or "", "productWords": e.get("productWords") or [], "korea": e["korea"],
            "company": "·".join(det.get("companies") or []), "companies": det.get("companies") or [], "date": det.get("issued") or e["date"],
            "url": e["url"], "text": event_text(e), "detectedAt": stamp}


class _Relayed:
    def __init__(self, status, text):
        self.status_code, self.text, self.encoding = status, text or "", "utf-8"


def fetcher(get, relay_token=None, relay=None, used=None):
    """직접 GET, 연결 자체가 안 되면(ConnectionError·시간 초과) Worker 중계(정해진 호스트만, private_store.relay)로 한 번 더.
    12-07 첫 실행: GitHub 실행기에서 robots.txt가 ConnectionError(11-30 탐침 때도 같음) — 첫 화면은 열렸다. 403·챌린지는 중계하지 않는다(HTTP 응답은 그대로)."""
    def fetch(url, timeout=60):
        try:
            return get(url, headers=UA, timeout=timeout)
        except Exception as ex:  # noqa: BLE001
            if not relay_token or type(ex).__name__ not in ("ConnectionError", "ConnectTimeout", "ReadTimeout", "Timeout", "SSLError", "ChunkedEncodingError"):
                raise
            if relay is None:
                import private_store
                rel = private_store.relay
            else:
                rel = relay
            status, text, err = rel(url, relay_token)
            if used is not None:
                used.append(url)
            if not status:
                raise RuntimeError(f"{type(ex).__name__}·{err}") from ex
            return _Relayed(status, text)
    return fetch


ROBOTS_RETRY_WAIT = 10.0     # 12-17: robots.txt 504(20:20 실행)·연결 실패는 잠깐 쉬고 한 번만 더 — 429·406은 다시 묻지 않는다


def robots_check(fetch, sleep=time.sleep):
    """(허용 여부, 오류). 4xx는 robots.txt 없음 = 허용(RFC 9309), 5xx·406·429·연결 실패는 이번 실행 건너뜀(5xx·연결 실패는 한 번만 더 묻고)."""
    for attempt in (1, 2):
        try:
            r = fetch(ROBOTS, timeout=30)
        except Exception as ex:  # noqa: BLE001
            if attempt == 2:
                return None, f"robots.txt {str(ex)[:40] if isinstance(ex, RuntimeError) else type(ex).__name__}"
            sleep(ROBOTS_RETRY_WAIT)
            continue
        if 500 <= r.status_code < 600 and attempt == 1:
            sleep(ROBOTS_RETRY_WAIT)
            continue
        break
    if 400 <= r.status_code < 500 and r.status_code not in (406, 429):      # 12-17: 406(요청 꼴 탓)·429(호출 제한)는 미확인
        return True, None
    if r.status_code != 200:
        return None, f"robots.txt HTTP {r.status_code}"
    return robots_ok(r.text), None


def run(now, previous=None, *, get=None, sleep=time.sleep, relay_token=None, relay=None):
    if get is None:
        import requests
        get = requests.get
    relayed = []
    fetch = fetcher(get, relay_token, relay, relayed)
    stamp = now.isoformat(timespec="seconds")
    prev = previous or {}
    first = "seen" not in prev
    entries = {x["url"]: x for x in prev.get("entries") or [] if isinstance(x, dict) and x.get("url")}
    seen = set(prev.get("seen") or [])
    keep_from = (now - dt.timedelta(days=EVENT_DAYS)).isoformat()
    events = [e for e in prev.get("events") or [] if isinstance(e, dict) and str(e.get("detectedAt", "")) >= keep_from]
    check = {"source": "중국 상무부 무역구제조사국 공고", "url": HOME, "status": "ok", "returned": 0}
    allowed, err = robots_check(fetch, sleep=sleep)
    if allowed is not True:
        check.update(status="failed", error=err or "robots.txt가 막음 — 읽지 않음", **({"relayed": len(relayed)} if relayed else {}))
        base = {**prev} if prev else {"entries": [], "events": [], "seen": []}
        return {**base, "schema": SCHEMA, "generatedAt": stamp, "status": "failed", "checks": [check], "stale": bool(prev), "fresh": 0}
    sleep(PAUSE)
    try:
        for attempt in (1, 2):    # 12-19: 12-18 21:20 실행이 첫 화면 HTTP 504 한 번으로 실패 → 주말 내내 실패로 남음. 5xx·연결 실패는 한 번만 더
            try:
                r = fetch(HOME)
            except Exception:  # noqa: BLE001
                if attempt == 2:
                    raise
                sleep(ROBOTS_RETRY_WAIT)
                continue
            if 500 <= r.status_code < 600 and attempt == 1:
                sleep(ROBOTS_RETRY_WAIT)
                continue
            break
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        r.encoding = "utf-8"
        listed = parse_home(r.text)
        if not listed:
            raise RuntimeError("공고 목록 0줄(형식 변경 의심)")
    except Exception as ex:  # noqa: BLE001
        check.update(status="failed", error=str(ex)[:60] or type(ex).__name__)
        base = {**prev} if prev else {"entries": [], "events": [], "seen": []}
        return {**base, "schema": SCHEMA, "generatedAt": stamp, "status": "failed", "checks": [check], "stale": bool(prev), "fresh": 0}
    check["returned"] = len(listed)
    recent_from = (now.date() - dt.timedelta(days=RECENT_DAYS)).isoformat()
    # 첫 실행 목록(기준선)에 있던 공고는 언제 읽든(실행당 예산으로 다음 실행에 읽어도) 발문일 14일 안일 때만 새 항목(AGENTS.md, 12-01 NBIM 교훈)
    baseline_list = set(prev.get("baselineList") or []) | ({x["url"] for x in listed} if first else set())
    todo = [x for x in listed if x["url"] not in seen and x["url"] not in entries]
    budget, errors, fresh = DETAIL_BUDGET, [], 0
    by_id = {ev["id"]: i for i, ev in enumerate(events)}
    for x in todo:
        if budget <= 0:
            break
        budget -= 1
        sleep(PAUSE)
        try:
            d = fetch(x["url"])
            if d.status_code != 200:
                raise RuntimeError(f"HTTP {d.status_code}")
            d.encoding = "utf-8"
            det = parse_detail(d.text)
        except Exception as ex:  # noqa: BLE001
            errors.append(f"{x['url'].rsplit('/', 1)[-1][:20]} {str(ex)[:30] or type(ex).__name__}")
            continue   # 못 읽은 공고는 seen에 넣지 않는다 — 다음 실행에 다시
        seen.add(x["url"])
        title = det.get("title") or x["title"]
        korea = bool(KOREA.search(title))
        if not (korea or det.get("koreaBody") or det.get("companies")):
            continue   # 한국이 없는 공고(유럽·일본만, 소고기 세이프가드 안내 등)는 남기지 않는다
        cn, ko, words, beat = product_of(title)
        e = {**x, "title": title, "korea": korea, "kind": kind_of(title), "duty": duty_of(title), "productCn": cn, "productKo": ko,
             "productWords": words, "beat": beat, "detail": det, "firstSeen": stamp}
        e["tier"] = tier_of(e)
        day = det.get("issued") or x["date"]
        e["baseline"] = x["url"] in baseline_list and day < recent_from
        entries[x["url"]] = e
        if not e["baseline"]:
            ev = event_of(e, stamp)
            if ev["id"] not in by_id:
                events.append(ev)
                by_id[ev["id"]] = len(events) - 1
                fresh += 1
    pending = len([x for x in todo if x["url"] not in seen])
    if errors:
        check["detailErrors"] = errors[:3]
        check["status"] = "partial"   # 12-07 첫 실행: 공고 하나를 못 읽었는데 점검 줄은 ok로 남아 화면에 '원천 ok'
    check["detailPending"] = pending
    if relayed:
        check["relayed"] = len(relayed)   # 직접 연결이 안 돼 중계로 읽은 요청 수(robots.txt 포함)
    status = "ok" if not errors else "partial"
    kept = sorted(entries.values(), key=lambda v: (v.get("detail") or {}).get("issued") or v.get("date") or "", reverse=True)[:KEEP_ENTRIES]
    return {"schema": SCHEMA, "generatedAt": stamp, "status": status, "checks": [check], "baselineAt": prev.get("baselineAt") or stamp,
            "entries": kept, "events": events[-80:], "seen": sorted(seen)[-400:], "baselineList": sorted(baseline_list)[-40:], "fresh": fresh,
            "rules": ["중국 상무부 무역구제조사국(trb.mofcom.gov.cn) 첫 화면 '贸易救济调查' 칸의 최근 공고 — 공식 원문(중국어).",
                      "한국이 제목·본문에 든 공고만 남긴다. 한국 업체 세율은 공고 본문 표를 자동으로 읽은 것 — 원문 확인.",
                      "첫 실행은 기준선(발문일 14일 안 한국 공고는 새 항목). robots.txt는 실행마다 본다(trb는 없음 — www.mofcom.gov.cn은 전부 막아 열지 않음).",
                      "중국 업체 이름(중국어)은 자동 번역하지 않는다 — 괄호의 영문 이름을 함께 적는다."]}


def main():
    ap = argparse.ArgumentParser(description="중국 무역구제 공고(기자 전용 저장소로)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    import private_store
    now = now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    previous = None
    if token and not a.dry_run:
        try:
            previous = private_store.get("cn-trade-remedy", token)
        except private_store.StoreError as e:
            print(f"::warning title=cn-trade-remedy-state::이전 상태 조회 실패({e}) — 이번에는 저장하지 않는다(기준선을 다시 잡지 않으려고)")
            return 0
    doc = run(now, previous, relay_token=token or None)
    c = doc["checks"][0]
    # 공개 로그에는 건수만(품목·업체·세율은 찍지 않는다)
    print(f"::notice title=cn-trade-remedy::상태 {doc['status']} · 첫 화면 공고 {c.get('returned', 0)}줄"
          f"{' · 오류 ' + c['error'] if c.get('error') else ''} · 저장 {len(doc.get('entries') or [])} · 이번 새 공고 {doc.get('fresh', 0)}"
          f" · 못 읽음 {c.get('detailPending', 0)}{' · 중계 ' + str(c['relayed']) + '건' if c.get('relayed') else ''}")
    if a.dry_run or not token:
        if not token and not a.dry_run:
            print("::warning title=cn-trade-remedy-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return 0
    if doc["status"] == "failed" and previous:
        print("::warning title=cn-trade-remedy::조회 실패 — 이전 결과 유지(0건 아님)")
    if doc["status"] == "failed" and not previous:
        print("::warning title=cn-trade-remedy::첫 실행 조회 실패 — 저장하지 않음(기준선을 실패로 잡지 않으려고)")
        return 0
    status = private_store.put("cn-trade-remedy", doc, token)
    print(f"::notice title=cn-trade-remedy-push::기자 전용 저장소 전송 HTTP {status}")
    return 0 if status == 200 else 1


if __name__ == "__main__":
    sys.exit(main())
