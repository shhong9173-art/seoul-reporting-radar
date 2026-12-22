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


# 12-18: 연결 오류 낱말(예외 이름·requests/urllib 문구) — 감시마다 원천 상태(checks[].error)에 적는 꼴이 달라 글자로 본다
NET_ERROR = re.compile(r"ConnectTimeout|ConnectionError|URLError|RemoteDisconnected|ConnectionReset|Connection reset|"
                       r"Max retries exceeded|NameResolution|timed out|연결 끊김|접속 불가|접속 시간 초과")


def network_outage(doc):
    """원천(checks) 4곳 이상 중 3곳 이상·4분의 1 넘게 연결 오류(실패·일부)면 {'down','of','auto'} — 러너 쪽 접속 장애로 본다.
    감시가 스스로 적은 networkOutage가 있으면 그대로. Cloudflare는 이 표시가 있는 저장본 가운데 정해 둔 워크플로만
    20분~3시간 뒤 한 번 다시 요청한다(cloudflare/gh_runs.mjs RERUN_ON_OUTAGE). 12-18 아침 지자체 고시·공고·단독 심사 뒤 넓힘."""
    if not isinstance(doc, dict) or doc.get("networkOutage") or not isinstance(doc.get("checks"), list):
        return None
    checks = [c for c in doc["checks"] if isinstance(c, dict)]
    down = [c for c in checks if c.get("status") in ("failed", "partial") and NET_ERROR.search(str(c.get("error") or ""))]
    if len(checks) >= 4 and len(down) >= 3 and len(down) * 4 > len(checks):
        return {"down": len(down), "of": len(checks), "auto": True}
    return None


def put(name, doc, token, *, post=None, get=None, sleep=None):
    """HTTP status of the save (callers fail the run on anything but 200)."""
    if name not in FEEDS:
        raise ValueError(name)
    if post is None:
        import requests
        post = requests.post
    outage = network_outage(doc)
    if outage:
        doc = {**doc, "networkOutage": outage}
        print(f"::warning title=network-outage::{name} 원천 {outage['of']}곳 중 {outage['down']}곳 연결 오류 — 러너 쪽 접속 장애로 보고 저장본에 표시")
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
               "traderemedies.miti.gov.my"}   # 12-22 말레이시아 MITI 무역구제 목록: 12-21 07:41부터 GitHub에서 5회 연속 ConnectTimeout — 직접 두 번 실패 때만
# 12-10 뺌: 튀르키예 코자엘리 환경도시부 지방청(kocaeli.csb.gov.tr)·충칭 시장감독국(scjgj.cq.gov.cn) — 12-08 relay_probe(#1578 push)에서
# 중계도 닿지 않았다(코자엘리 원 사이트 HTTP 522, 충칭 중계 HTTP 504). 쓰는 감시가 없어 중계 허용 목록에서 뺀다(기자 컴퓨터 수집 후보로 남김).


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


def _cron_field(text, lo, hi):
    out = set()
    for part in text.split(","):
        step = 1
        if "/" in part:
            part, st = part.split("/")
            step = int(st)
        if part == "*":
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-"))
        else:
            a = b = int(part)
            if step > 1:
                b = hi
        out.update(range(a, b + 1, step))
    return out


def scheduled_slot(now, *, cron=None, env=None):
    """The time (UTC) of the GitHub cron slot this scheduled run belongs to: the latest time at or before `now`
    that matches the cron line that fired (GitHub puts it in the event payload as `schedule`). None when it is
    not a scheduled run or the line can't be read — callers then fall back to the age rule.
    12-13 점검: 이 저장소 GitHub 예약은 11-22~12-14에 중앙값 8시간, 최대 24시간 늦게 왔다. '직전 결과가 6시간 안'만
    보던 건너뛰기는 6시간 넘게 늦은 사본을 못 걸러 감시 40여 개가 같은 칸을 두 번 돌았다(국민연금 12-11 실패도 그 사본)."""
    env = os.environ if env is None else env
    if cron is None:
        try:
            with open(env.get("GITHUB_EVENT_PATH") or "", encoding="utf-8") as f:
                cron = json.load(f).get("schedule")
        except (OSError, ValueError, AttributeError):
            return None
    try:
        minute, hour, dom, month, dow = str(cron).split()
        minutes = sorted(_cron_field(minute, 0, 59), reverse=True)
        hours = sorted(_cron_field(hour, 0, 23), reverse=True)
        months = _cron_field(month, 1, 12)
        doms = None if dom == "*" else _cron_field(dom, 1, 31)
        dows = None if dow == "*" else {d % 7 for d in _cron_field(dow, 0, 7)}
    except (ValueError, TypeError):
        return None
    now = now.astimezone(dt.timezone.utc)
    for back in range(0, 8):
        day = (now - dt.timedelta(days=back)).date()
        if day.month not in months:
            continue
        cron_dow = (day.weekday() + 1) % 7   # cron: 0=Sunday
        if doms is None and dows is None:
            ok = True
        elif doms is None:
            ok = cron_dow in dows
        elif dows is None:
            ok = day.day in doms
        else:   # cron: both restricted → either matches
            ok = day.day in doms or cron_dow in dows
        if not ok:
            continue
        for h in hours:
            for m in minutes:
                t = dt.datetime(day.year, day.month, day.day, h, m, tzinfo=dt.timezone.utc)
                if t <= now:
                    return t
    return None


def late_scheduled_duplicate(previous, now, *, hours=LATE_HOURS, env=None):
    """True when this is a GitHub cron run arriving after the same watch already ran (normally the on-time
    Cloudflare request). GitHub's cron is often hours late; the late copy is skipped. Manual, push and
    Cloudflare-requested runs (workflow_dispatch) never skip, and a missing, failed or old result never skips —
    so GitHub's cron still covers a failed Cloudflare request.

    'Already ran' is measured from the cron slot, not from now: a stored result from `hours` before the slot
    or later belongs to this slot (12-13: copies arriving 8~24 hours late passed the old 'within 6 hours of now'
    rule and ran again). Without a readable slot the old rule — a result within `hours` of now — still applies."""
    env = os.environ if env is None else env
    if env.get("GITHUB_EVENT_NAME") != "schedule" or not isinstance(previous, dict):
        return False
    if previous.get("status") == "failed":
        return False
    try:
        last = dt.datetime.fromisoformat(str(previous.get("generatedAt")))
        age = (now - last).total_seconds() / 3600
    except (TypeError, ValueError):
        return False
    if age < 0:
        return False
    slot = scheduled_slot(now, env=env)
    if slot is not None:
        lead = (slot - last).total_seconds() / 3600
        if lead < hours:
            kst = dt.timezone(dt.timedelta(hours=9))
            late = (now - slot).total_seconds() / 3600
            print(f"::notice title=skip-late-schedule::직전 결과가 {age:.1f}시간 전 — 예약 칸({slot.astimezone(kst):%m-%d %H:%M})보다 "
                  f"{late:.1f}시간 늦게 도착한 GitHub 예약 실행이라 건너뜀(그 칸 결과 유지)")
            return True
        return False
    if age < hours:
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



if __name__ == "__main__":
    # 워크플로 게이트용: `python3 scripts/private_store.py slot-since 3` → 이번 예약 칸 3시간 전 시각(UTC, ISO). 예약 실행이 아니거나 못 읽으면 빈 줄.
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "slot-since":
        _slot = scheduled_slot(dt.datetime.now(dt.timezone.utc))
        print("" if _slot is None else f"{_slot - dt.timedelta(hours=float(sys.argv[2])):%Y-%m-%dT%H:%M:%SZ}")
