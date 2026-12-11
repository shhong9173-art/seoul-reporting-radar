"""국내·외신 뉴스 RSS 검색 주소와 구글 뉴스 차단 때 빙 뉴스로 넘기는 규칙.

12-03~12-11 Auto Desk News Update 실패 9건은 모두 collect 단계에서 구글 뉴스 검색 22개가 한꺼번에
HTTP 503/429로 막힌 것(실행 장비 IP 차단·속도 제한)이었다. 그때마다 국내 뉴스 0건 → 수집 중단 → 같은 실행의
DART·산업·발제 단계까지 건너뛰었다. 구글이 전부 막힌 실행에서만 같은 검색어를 빙 뉴스 RSS로 한 번 다시 묻는다.
일부만 실패한 실행은 지금처럼 구글 결과만 쓴다(부분 실패는 경고로 남는다).
"""
import urllib.parse

THROTTLE_ERRORS = frozenset({"HTTPError_503", "HTTPError_429"})
PROVIDERS = ("google", "bing")


def feed_url(provider, query, global_feed=False):
    q = urllib.parse.quote(query)
    if provider == "google":
        lang, gl = ("en-US", "US") if global_feed else ("ko", "KR")
        return ("https://news.google.com/rss/search?q=" + q + "&hl=" + lang + "&gl=" + gl
                + "&ceid=" + gl + ":" + ("en" if global_feed else "ko"))
    if provider == "bing":
        # 최신순(빙 화면의 '최신순') — 관련도 순은 날짜가 섞여 72시간 창에서 많이 버려진다(scoop_screen 11-03 탐침)
        lang, cc = ("en-US", "US") if global_feed else ("ko-KR", "KR")
        return ("https://www.bing.com/news/search?q=" + q + "&format=rss&setlang=" + lang + "&cc=" + cc
                + "&qft=sortbydate%3d%221%22")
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
    if provider == "google":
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
