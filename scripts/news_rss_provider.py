"""국내·외신 뉴스 검색 주소(빙 뉴스 RSS)와 네이버 뉴스 검색 API를 RSS 꼴로 바꾸는 도구.
12-18부터 국내 뉴스 수집은 네이버 1순위·빙 대체이고 구글 뉴스 RSS는 부르지 않는다(robots.txt가 우리 수집기 이름을 막음).
아래는 그 전 구글 뉴스 차단 때의 기록이다.

12-03~12-11 Auto Desk News Update 실패 9건은 모두 collect 단계에서 구글 뉴스 검색 22개가 한꺼번에
HTTP 503/429로 막힌 것(실행 장비 IP 차단·속도 제한)이었다. 그때마다 국내 뉴스 0건 → 수집 중단 → 같은 실행의
DART·산업·발제 단계까지 건너뛰었다. 구글이 전부 막힌 실행에서만 같은 검색어를 빙 뉴스 RSS로 한 번 다시 묻는다.
일부만 실패한 실행은 지금처럼 구글 결과만 쓴다(부분 실패는 경고로 남는다).
"""
import html
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

THROTTLE_ERRORS = frozenset({"HTTPError_503", "HTTPError_429"})
PROVIDERS = ("google", "bing", "naver")
# 12-18 기자 결정(robots.txt가 막는 원천 정리 ②): 국내 뉴스 수집은 네이버 뉴스 검색 API 1순위, 빙 뉴스 RSS 대체 — 구글 뉴스 RSS는 부르지 않는다.
# 네이버가 실패하거나 최근 기사를 이만큼도 못 주면(네이버가 'A | B' 묶음을 다르게 읽는 경우 포함) 그 검색어만 빙으로 다시 묻는다
NAVER_MIN_ROWS = 3


class NaverNotConfigured(RuntimeError):
    pass


def naver_query(query):
    """구글 문법 검색어 → 네이버 뉴스 검색어: 'A OR B' → 'A | B', '[단독]' → '단독', 괄호·site: 뺌."""
    q = re.sub(r"site:\S+", " ", query or "").replace("[단독]", "단독 ").replace("(", " ").replace(")", " ")
    q = re.sub(r"\s+OR\s+", " | ", q)
    return re.sub(r"\s+", " ", q).strip()


def query_terms(query):
    """검색어의 OR 갈래들(갈래 안 낱말은 모두 있어야 맞음) — 네이버 결과가 검색어에 맞는지 거른다."""
    q = re.sub(r"site:\S+", " ", query or "").replace("[단독]", " ").replace("(", " ").replace(")", " ")
    return [t.strip() for t in re.split(r"\s+OR\s+", q) if t.strip()]


def query_relevant(title, desc, terms):
    """제목·요약(띄어쓰기 무시, 대소문자 무시)에 검색어 갈래 하나가 통째로 있으면 True. 갈래가 없으면 True."""
    if not terms:
        return True
    text = re.sub(r"\s+", "", f"{title} {desc}").lower()
    return any(all(w.lower() in text for w in t.split()) for t in terms)


# 네이버 뉴스 API는 매체 이름을 주지 않는다 — 기사 원문 주소의 도메인으로 매체 이름을 붙인다(모르면 도메인 그대로)
NEWS_DOMAINS = {
    "yna.co.kr": "연합뉴스", "hankyung.com": "한국경제", "mk.co.kr": "매일경제", "sedaily.com": "서울경제", "edaily.co.kr": "이데일리",
    "mt.co.kr": "머니투데이", "etnews.com": "전자신문", "biz.chosun.com": "조선비즈", "news1.kr": "뉴스1", "newsis.com": "뉴시스",
    "tf.co.kr": "더팩트", "autotimes.co.kr": "오토타임즈", "autoview.co.kr": "오토뷰", "carguy.kr": "카가이", "motorgraph.com": "모터그래프",
    "chosun.com": "조선일보", "joongang.co.kr": "중앙일보", "donga.com": "동아일보", "hani.co.kr": "한겨레", "khan.co.kr": "경향신문",
    "hankookilbo.com": "한국일보", "seoul.co.kr": "서울신문", "kmib.co.kr": "국민일보", "munhwa.com": "문화일보", "segye.com": "세계일보",
    "fnnews.com": "파이낸셜뉴스", "asiae.co.kr": "아시아경제", "heraldcorp.com": "헤럴드경제", "inews24.com": "아이뉴스24",
    "ddaily.co.kr": "디지털데일리", "thelec.kr": "디일렉", "newspim.com": "뉴스핌", "ajunews.com": "아주경제", "nocutnews.co.kr": "노컷뉴스",
    "etoday.co.kr": "이투데이", "bizwatch.co.kr": "비즈워치", "businesspost.co.kr": "비즈니스포스트", "g-enews.com": "글로벌이코노믹",
    "dailian.co.kr": "데일리안", "newdaily.co.kr": "뉴데일리", "ebn.co.kr": "EBN", "ekn.kr": "에너지경제", "energy-news.co.kr": "에너지신문",
    "todayenergy.kr": "투데이에너지", "snmnews.com": "철강금속신문", "ytn.co.kr": "YTN", "sbs.co.kr": "SBS", "kbs.co.kr": "KBS",
    "imbc.com": "MBC", "jtbc.co.kr": "JTBC", "mbn.co.kr": "MBN", "wowtv.co.kr": "한국경제TV", "sentv.co.kr": "서울경제TV",
    "dt.co.kr": "디지털타임스", "zdnet.co.kr": "지디넷코리아", "bloter.net": "블로터", "thebell.co.kr": "더벨", "investchosun.com": "인베스트조선",
    "pinpointnews.co.kr": "핀포인트뉴스", "sisajournal-e.com": "시사저널e", "newscj.com": "천지일보", "kukinews.com": "쿠키뉴스",
    "viva100.com": "브릿지경제", "m-i.kr": "매일일보", "kpinews.kr": "KPI뉴스", "dnews.co.kr": "대한경제", "gasnews.com": "가스신문",
    "naver.com": "네이버 뉴스",   # 원문 주소 없이 네이버 기사 주소만 온 것(매체 미상)
}


def outlet_of(url):
    host = (urllib.parse.urlparse(str(url or "")).hostname or "").lower()
    host = re.sub(r"^(?:www|m|n|news|biz|en)\.", "", host) if host.count(".") > 1 and not host.startswith("biz.chosun") else host
    for dom, name in NEWS_DOMAINS.items():
        if host == dom or host.endswith("." + dom):
            return name
    return host


def _plain(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", str(text or "")))).strip()


def naver_rss(query, *, search=None, display=100, sort="date"):
    """네이버 뉴스 검색(최신순) 결과를 RSS 꼴 바이트로 — 수집기의 RSS 해석·거르기·날짜 검사를 그대로 쓰게.
    제목·요약은 태그·HTML 문자를 풀고, 주소는 원문(originallink)을 먼저, 매체는 도메인으로. 키가 없으면 NaverNotConfigured."""
    if search is None:
        cid = os.environ.get("NAVER_CLIENT_ID", "").strip()
        sec = os.environ.get("NAVER_CLIENT_SECRET", "").strip()
        if not cid or not sec:
            raise NaverNotConfigured("naver_not_configured")
        try:
            from scripts import naver_api
        except ImportError:  # scripts/ 안에서 직접 돌 때
            import naver_api
        search = lambda params: naver_api.news_search(cid, sec, params, timeout=15)[1]
    items = search({"query": naver_query(bing_query(query)), "display": display, "sort": sort}) or []
    out = ['<rss version="2.0"><channel>']
    for it in items:
        link = str(it.get("originallink") or it.get("link") or "").strip()
        out.append("<item><title>" + escape(_plain(it.get("title"))) + "</title><link>" + escape(link) + "</link><pubDate>"
                   + escape(str(it.get("pubDate") or "").strip()) + "</pubDate><description>" + escape(_plain(it.get("description")))
                   + "</description><source>" + escape(outlet_of(link)) + "</source></item>")
    out.append("</channel></rss>")
    return "".join(out).encode("utf-8")


def feed_url(provider, query, global_feed=False, recent=True):
    q = urllib.parse.quote(query)
    if provider == "google":
        lang, gl = ("en-US", "US") if global_feed else ("ko", "KR")
        return ("https://news.google.com/rss/search?q=" + q + "&hl=" + lang + "&gl=" + gl
                + "&ceid=" + gl + ":" + ("en" if global_feed else "ko"))
    if provider == "bing":
        # 최신순(빙 화면의 '최신순') — 관련도 순은 날짜가 섞여 72시간 창에서 많이 버려진다(scoop_screen 11-03 탐침)
        lang, cc = ("en-US", "US") if global_feed else ("ko-KR", "KR")
        return ("https://www.bing.com/news/search?q=" + q + "&format=rss&setlang=" + lang + "&cc=" + cc
                + ("&qft=sortbydate%3d%221%22" if recent else ""))
    raise ValueError("unknown_provider")


def item_link(provider, link):
    """빙 RSS 링크는 apiclick.aspx?...&url=원문 꼴 — 원문 주소만 남긴다. 원문이 http(s)가 아니면 받은 그대로."""
    link = str(link or "").strip()
    if provider != "bing":
        return link
    parsed = urllib.parse.urlparse(link)
    if parsed.netloc.endswith("bing.com") and parsed.path.lower().endswith("/apiclick.aspx"):
        target = (urllib.parse.parse_qs(parsed.query).get("url") or [""])[0]
        if target.startswith(("http://", "https://")):
            return target
    return link


def item_source(item, provider):
    """기사 매체 이름: 구글은 <source>, 빙은 이름공간이 붙은 <News:Source>."""
    if provider in ("google", "naver"):
        src = item.find("source")
        return (src.text or "").strip() if src is not None and src.text else ""
    for child in list(item):
        tag = child.tag.rsplit("}", 1)[-1] if isinstance(child.tag, str) else ""
        if tag.lower() == "source" and child.text:
            return child.text.strip()
    return ""


def provider_throttled(checks, expected):
    """검색 expected개를 모두 물었고 하나도 빠짐없이 HTTP 503/429로 막혔을 때만 True(일부 실패·형식 오류·날짜 오류는 아님)."""
    if not isinstance(checks, list) or not expected or len(checks) != expected:
        return False
    return all(isinstance(c, dict) and c.get("status") == "transport_or_xml_error"
               and c.get("errorType") in THROTTLE_ERRORS for c in checks)


def throttle_counts(checks):
    """차단된 구글 검색의 오류 종류별 건수(건수만 — 검색어·주소는 남기지 않는다)."""
    out = {}
    for c in checks:
        k = str(c.get("errorType") or "")
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


# 12-18 기자 결정(robots.txt가 막는 원천 정리 ③): 구글 뉴스 RSS를 부르던 나머지 감시는 빙 뉴스 RSS(robots.txt 허용 — /news/search)로.
# 예전 구글 꼴(제목 '기사 제목 - 매체', <source>매체</source>, 원문 주소 링크)을 읽던 해석 코드를 그대로 쓰도록 빙 응답을 그 꼴로 바꾼다.
GOOGLE_ONLY_OPS = re.compile(r"(?<!\S)(?:when:\d+[hdmy]|after:\S+|before:\S+)(?!\S)", re.I)


_SITE_HEAD = re.compile(r"^(site:\S+)\s+(.+)$")


def bing_query(query):
    """구글 뉴스 검색어 → 빙 뉴스 검색어: 구글 전용 기간 연산자(when:7d·after:·before:)는 뺀다(빙은 낱말로 읽어 0건이 된다).
    OR·site:·따옴표는 빙도 읽는다. 기간은 받은 기사의 날짜로 각 감시가 거른다.
    12-18: 빙은 'site:X a OR b'를 '(site:X a) OR b'로 읽어 매체 지정이 첫 낱말에만 걸린다(탐침: Reuters 질의에 scmp.com 지난 기사) —
    'site:X' 뒤가 괄호로 묶이지 않은 OR 사슬이면 괄호로 싼다."""
    q = re.sub(r"\s+", " ", GOOGLE_ONLY_OPS.sub(" ", str(query or ""))).strip()
    m = _SITE_HEAD.match(q)
    if m and " OR " in m.group(2) and not (m.group(2).startswith("(") and m.group(2).endswith(")")):
        q = f"{m.group(1)} ({m.group(2)})"
    return q


def news_search_url(query, *, global_feed=False, recent=True):
    """예전 구글 뉴스 검색 주소 자리에 쓰는 빙 뉴스 RSS 주소(국내 ko-KR · 외신 en-US). recent=False면 관련도 순(지난 기사 대조용)."""
    return feed_url("bing", bing_query(query), global_feed, recent)


def bing_as_google_rss(raw):
    """빙 뉴스 RSS 응답 → 구글 뉴스 RSS 꼴 바이트. RSS가 아니면 ValueError(각 감시의 '형식 오류'로 남는다)."""
    root = ET.fromstring(raw)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("rss_channel_missing")
    out = ['<rss version="2.0"><channel>']
    for it in root.findall("./channel/item"):
        title = (it.findtext("title") or "").strip()
        src = item_source(it, "bing")
        link = item_link("bing", it.findtext("link"))
        out.append("<item><title>" + escape(f"{title} - {src}" if src else title) + "</title><link>" + escape(link) + "</link><pubDate>"
                   + escape((it.findtext("pubDate") or "").strip()) + "</pubDate><description>" + escape(it.findtext("description") or "")
                   + "</description>" + (f"<source>{escape(src)}</source>" if src else "") + "</item>")
    out.append("</channel></rss>")
    return "".join(out).encode("utf-8")


# 12-18: 구글 뉴스를 끈 뒤 기사 주소는 매체 원문(네이버 originallink·빙 원문)이다. 예전처럼 'https://news.google.com/'으로 시작하는 주소만
# 받던 검사는 빙·네이버 기사를 모두 버렸다(특허·투자 탐색의 보도 확인, [단독] 색인 대조 — 12-18 11:03부터 0건).
# 여기서는 기사 주소로 받아도 되는 꼴만 본다: http(s), 점이 있는 호스트 이름(IP·예약 도메인 아님), 계정 정보 없음, 1200자 이하.
# 예전에 쌓인 구글 뉴스 주소도 그대로 받는다(남은 저장본).
_RESERVED_TLDS = frozenset({"test", "example", "invalid", "localhost", "local", "internal", "lan", "home", "corp"})


def public_article_url(url):
    if not isinstance(url, str) or not url or len(url) > 1200 or any(c.isspace() or ord(c) < 32 for c in url):
        return False
    try:
        u = urllib.parse.urlsplit(url)
        port = u.port
    except ValueError:
        return False
    host = (u.hostname or "").rstrip(".").lower()
    if (u.scheme not in ("https", "http") or not host or "." not in host or u.username or u.password
            or port not in (None, 80, 443) or ":" in host or re.fullmatch(r"[\d.]+", host)):
        return False
    return host.rsplit(".", 1)[-1] not in _RESERVED_TLDS
