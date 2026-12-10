"""Bearer-token client for the radar Worker's private feeds (never the public repo).

GET returns the collector's own previous document (for diffs); PUT replaces it.
Logs must stay counts-only: this module never prints document contents.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re

WORKER = "https://seoul-reporting-radar.shhong9173.workers.dev"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
FEEDS = {"kr-report-notes", "nbim-votes", "ustr-comments", "scoop-screen", "us-comments", "page-watch", "partner-filings", "trade-remedy", "us-litigation", "kr-official", "kr-signals", "kr-stats", "trademarks", "assembly-bills", "radar-check", "us-recalls", "reverse-check", "us-epa", "us-osha", "kr-fuel", "overseas-awards", "kr-insolvency", "kr-energy", "kr-building", "overseas-registry", "kr-local", "kr-workforce", "kr-stacks", "kr-local-browser", "trade-remedy-browser", "global-beat", "us-state-env", "kr-labor", "india-filings", "dart-counterparty", "union-notices", "council-minutes", "assembly-minutes", "my-articles", "governance", "kr-labor-browser", "kr-exec", "kr-exec-market", "kr-exec-check", "epo-patents", "google-relay-pending", "google-relay", "uk-trade-notices", "eu-trade-defence", "th-trade-remedy", "jp-trade-remedy", "cn-trade-remedy", "us-lobbying", "ieps-permits", "procurement-sanctions", "eu-site-permits", "overseas-mergers", "leadership-watch"}


class StoreError(RuntimeError):
    pass


def token_shape(token):
    """Describe the secret's format without revealing it (length and shape only)."""
    t = token or ""
    # 8 hex chars of SHA-256: enough to tell two values apart, useless for recovering a random 43-char token.
    fp = hashlib.sha256(t.encode()).hexdigest()[:8] if t else "-"
    return (f"길이 {len(t)}, 지문 {fp}, 형식 {'정상' if re.fullmatch(r'[A-Za-z0-9_-]{16,128}', t) else '비정상'}"
            f"{', 주소 포함' if '/' in t or 'http' in t.lower() else ''}{', 공백·줄바꿈 포함' if re.search(r'\s', t) else ''}"
            f"{', 따옴표 포함' if re.search(r'[\"\']', t) else ''}")


def normalize_token(token):
    """Accept either the bare token or the whole connector URL (…/mcp/<token>) pasted into the secret."""
    t = (token or "").strip().strip('"\'')
    m = re.search(r"/mcp/([A-Za-z0-9_-]{16,128})/?$", t)
    return m.group(1) if m else t


def _headers(token):
    return {"Authorization": f"Bearer {normalize_token(token)}", "Content-Type": "application/json", "User-Agent": UA}


# A feed added in the same merge can reach a GitHub run before Cloudflare finishes deploying the Worker
# that knows it (10-30 kr-stacks: first push run PUT 404, re-run 200). The Worker answers 404 both for an
# unknown feed and for a wrong token (on purpose: nothing leaks), so a 404 is told apart by reading one
# long-standing feed with the same token: readable → the token is fine and the Worker is just behind.
REFERENCE_FEED = "page-watch"
DEPLOY_WAITS = (45, 90, 120)  # seconds; ~4 minutes in all, then the run fails as before


def _token_works(token, get):
    try:
        r = get(f"{WORKER}/ingest/{REFERENCE_FEED}", headers=_headers(token), timeout=30)
    except Exception:  # noqa: BLE001 — network trouble is not proof the token works
        return False
    return getattr(r, "status_code", 0) in (200, 204)


def _deps(get, sleep):
    if get is None:
        import requests
        get = requests.get
    if sleep is None:
        import time
        sleep = time.sleep
    return get, sleep


def _wait(name, sleep, attempt):
    print(f"::notice title=store-wait-deploy::{name}: Worker가 아직 이 감시를 모름(배포 지연 추정) — "
          f"{DEPLOY_WAITS[attempt]}초 뒤 다시({attempt + 1}/{len(DEPLOY_WAITS)})")
    sleep(DEPLOY_WAITS[attempt])


def get(name, token, *, get=None, sleep=None):
    """Previous private document, or None when nothing is stored yet. Errors raise (never treated as empty)."""
    if name not in FEEDS:
        raise ValueError(name)
    get, sleep = _deps(get, sleep)
    token_ok = False
    for attempt in range(len(DEPLOY_WAITS) + 1):
        r = get(f"{WORKER}/ingest/{name}", headers=_headers(token), timeout=30)
        if r.status_code == 204:
            return None
        if r.status_code == 200:
            return r.json()
        if r.status_code != 404 or name == REFERENCE_FEED:
            break
        token_ok = token_ok or _token_works(token, get)
        if not token_ok or attempt == len(DEPLOY_WAITS):
            break
        _wait(name, sleep, attempt)
    if r.status_code == 404 and token_ok:
        raise StoreError(f"private store GET HTTP 404 — 토큰은 맞음({REFERENCE_FEED} 읽힘), Worker가 '{name}'을 모름(배포 실패·지연 확인)")
    hint = f" — 토큰 거부 가능성({token_shape(normalize_token(token))}; Cloudflare MCP_ACCESS_TOKEN과 같아야 함)" if r.status_code == 404 else ""
    raise StoreError(f"private store GET HTTP {r.status_code}{hint}")


def put(name, doc, token, *, post=None, get=None, sleep=None):
    """HTTP status of the save (callers fail the run on anything but 200)."""
    if name not in FEEDS:
        raise ValueError(name)
    if post is None:
        import requests
        post = requests.post
    body = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    token_ok = None
    for attempt in range(len(DEPLOY_WAITS) + 1):
        status = getattr(post(f"{WORKER}/ingest/{name}", data=body, headers=_headers(token), timeout=30), "status_code", 0)
        if status != 404 or name == REFERENCE_FEED or attempt == len(DEPLOY_WAITS):
            return status
        if token_ok is None:
            get, sleep = _deps(get, sleep)
            token_ok = _token_works(token, get)
        if not token_ok:
            return status
        _wait(name, sleep, attempt)
    return status


RELAY_HOSTS = {"www.industry.gov.au", "www.dgtr.gov.in", "www.gov.br", "air.gaepd.org",   # 12-06 조지아 대기 허가 발급 목록
               "trb.mofcom.gov.cn",   # 12-07 중국 상무부 무역구제조사국: GitHub에서 robots.txt ConnectionError(첫 화면은 열림) — 직접 연결 실패 때만
               "kocaeli.csb.gov.tr",  # 12-08 튀르키예 코자엘리 환경도시부 지방청(ÇED 공고): GitHub에서 연결 시간 초과(tr_ced_probe) — 직접 연결 실패 때만
               "scjgj.cq.gov.cn"}     # 12-08 충칭 시장감독국(기업결합 간이 사건 공시): GitHub에서 연결 오류(merger_probe 1차) — 직접 연결 실패 때만


def relay(url, token, *, get=None, timeout=40):
    """Fetch an allow-listed official page through the Worker (for hosts that time out from GitHub runners).
    Returns (status, text, error); status is the upstream HTTP status the Worker saw."""
    from urllib.parse import urlparse
    if urlparse(url).hostname not in RELAY_HOSTS:
        raise ValueError(url)
    if get is None:
        import requests
        get = requests.get
    try:
        r = get(f"{WORKER}/ingest/relay", params={"url": url}, headers=_headers(token), timeout=timeout)
    except Exception as e:
        return 0, None, f"중계 {type(e).__name__}"
    if r.status_code != 200:
        return r.status_code, None, f"중계 HTTP {r.status_code}"
    upstream = int((getattr(r, "headers", None) or {}).get("X-Relay-Status", "0") or 0)
    if upstream != 200:
        return upstream, None, f"원 사이트 HTTP {upstream}(중계)"
    return upstream, r.text, None


LATE_HOURS = 6


def late_scheduled_duplicate(previous, now, *, hours=LATE_HOURS, env=None):
    """True when this is a GitHub cron run arriving after the same watch already ran (normally the on-time
    Cloudflare request). GitHub's cron is often hours late; the late copy is skipped. Manual, push and
    Cloudflare-requested runs (workflow_dispatch) never skip, and a missing or old result never skips —
    so GitHub's cron still covers a failed Cloudflare request."""
    env = os.environ if env is None else env
    if env.get("GITHUB_EVENT_NAME") != "schedule" or not isinstance(previous, dict):
        return False
    try:
        last = dt.datetime.fromisoformat(str(previous.get("generatedAt")))
        age = (now - last).total_seconds() / 3600
    except (TypeError, ValueError):
        return False
    if 0 <= age < hours:
        print(f"::notice title=skip-late-schedule::직전 결과가 {age:.1f}시간 전 — 늦게 도착한 GitHub 예약 실행이라 건너뜀(결과 유지)")
        return True
    return False


def midday_retry_done(previous, now, *, from_hour, env=None):
    """True (건너뜀) when this is the midday retry request and today's morning run already stored a good result.
    Once-a-day watches keep yesterday's result when the morning run fails (11-03 06:40: 미국 노동부 OSHA API HTTP 502 네 묶음
    — 다음 실행이 하루 뒤였다). A Cloudflare retry slot after `from_hour` KST reruns only when today has no stored result or the
    stored one is not complete. Push·FORCE_RUN·morning runs never skip."""
    env = os.environ if env is None else env
    if env.get("GITHUB_EVENT_NAME") == "push" or str(env.get("FORCE_RUN", "")).lower() in ("1", "true", "yes"):
        return False
    if now.hour < from_hour or not isinstance(previous, dict):
        return False
    try:
        last = dt.datetime.fromisoformat(str(previous.get("generatedAt")))
    except (TypeError, ValueError):
        return False
    kst = dt.timezone(dt.timedelta(hours=9))
    if last.astimezone(kst).date() != now.astimezone(kst).date():
        print(f"::notice title=midday-retry::오늘 결과 없음(직전 {last.astimezone(kst):%m-%d %H:%M}) — 낮 재시도")
        return False
    bad = [c for c in previous.get("checks") or [] if isinstance(c, dict) and c.get("status") in ("failed", "partial")]
    if bad or previous.get("status") in ("failed", "partial"):
        print(f"::notice title=midday-retry::오늘 결과가 일부만 — 낮 재시도")
        return False
    print("::notice title=midday-retry::오늘 아침 실행이 정상 — 낮 재시도 건너뜀(결과 유지)")
    return True


def recent_duplicate(previous, now, *, hours=LATE_HOURS, env=None):
    """True when the same watch already produced a result within `hours`, for any trigger — for watches that spend a shared
    call quota (KIPRIS 상표): the Cloudflare request and GitHub's cron can both arrive on the same morning. A manual run with
    FORCE_RUN=true still goes ahead."""
    env = os.environ if env is None else env
    if str(env.get("FORCE_RUN", "")).lower() in ("1", "true", "yes") or not isinstance(previous, dict):
        return False
    try:
        age = (now - dt.datetime.fromisoformat(str(previous.get("generatedAt")))).total_seconds() / 3600
    except (TypeError, ValueError):
        return False
    if 0 <= age < hours:
        print(f"::notice title=skip-recent-run::직전 결과가 {age:.1f}시간 전 — 같은 아침 두 번째 실행이라 건너뜀(호출 한도 아낌, 결과 유지)")
        return True
    return False

