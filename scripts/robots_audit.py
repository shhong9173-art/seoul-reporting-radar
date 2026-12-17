"""감시 코드가 쓰는 주소의 robots.txt 점검(12-17, 주 1회).

왜: 12-17 점검에서 robots.txt가 막는 원천을 감시가 읽고 있던 것이 여럿 나왔다(EPA ECHO 웹 서비스 'Disallow: *'를 파이썬 3.12
robotparser가 못 읽음, 외신 RSS 5곳의 AI 수집기 이름 막음, 구글 비공식 번역 주소 등). 누리집이 robots.txt를 바꿔도 알 길이 없었다.
- 주소: scripts/*.py·루트 수집기 파이썬의 "https://…" 글자 상수(탐침·시험 제외) — 호스트+경로 앞부분마다 하나.
- 판단: 옛 robotparser와 RFC 9309(robots_rfc)가 이 수집기 이름·AI 수집기 이름·*에 모두 허용해야 허용. robots.txt 4xx(406·429 빼고)는 없음 = 허용.
- 확인해 둔 것(data/robots_ack.json — 인증키 공식 API, 화면에 보이기만 하는 주소, 기자 결정 대기)은 세지 않는다.
- 새로 막힌 주소가 있으면 실패로 끝난다(GitHub 실행 실패 → radar_health). 로그는 호스트·경로 앞부분·막는 규칙만.
- robots.txt를 못 읽은 호스트(5xx·406·429·연결 실패)도 호스트·이유·쓰는 파일을 알림으로 적는다(12-17 — 몇 곳인지만 보여
  어느 감시가 '미확인' 호스트를 부르는지 몰랐다). 실패로 치지는 않는다(GitHub 실행기 IP만 막는 곳이 섞여 있다).
- 12-17 밤 수동 실행에서 국내 공공 누리집 20여 곳이 한꺼번에 연결 시간 초과(앞 실행은 13곳) — 연결이 안 된 호스트는 다 돈 뒤
  한 번만 다시 묻고, '서버가 답했지만 robots.txt를 안 줌(5xx·429·202 등)'과 '연결 안 됨'을 나눠 적는다. 확인해 둔 주소
  (data/robots_ack.json — 화면 링크·인증키 공식 API)뿐인 호스트는 못 읽어도 적지 않는다.
- 서버가 중간 인증서를 안 보내는 곳(EIASS)은 감시와 같은 사슬을 붙여 다시 읽는다(검증은 끄지 않음 — 12-17 탐침에서 SSLError).
- 12-18: 설정 파일(data/*.json)에서 주소를 읽는 감시도 본다 — 해외 무역구제 페이지(14곳)·해외 공식 페이지·해외 법인 경영진 인사·
  시·도 보도자료·해외 파트너·원문 목록 감시. 파이썬 글자 상수만 보던 점검이 이 주소들을 못 봤다(런타임에 robots.txt를 보는 감시는
  인사·미국 주 환경청·외신 RSS뿐).
"""
from __future__ import annotations

import glob
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import robots_rfc  # noqa: E402

ACK = ROOT / "data" / "robots_ack.json"
SKIP_HOSTS = {"github.com", "api.github.com", "raw.githubusercontent.com", "www.w3.org", "schema.org"}
URL_RX = re.compile(r'"(https://[A-Za-z0-9.\-]+(?::\d+)?/[^"\s{}]*)"')
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; robots.txt audit)", "Accept": "text/plain, */*;q=0.8"}


def _eiass_chain(get):
    import kr_official_watch
    return kr_official_watch.eiass_verify(get)


# 서버가 중간 인증서를 보내지 않아 SSLError가 나는 호스트 → 감시가 붙이는 것과 같은 인증서 묶음을 만드는 함수(get을 받음)
CHAIN_FIX = {"www.eiass.go.kr": _eiass_chain}


# 감시가 읽는 주소를 담은 설정 파일(화면에 보이는 출처 주소만 든 파일은 넣지 않는다 — beat_calendar 등)
CONFIG_FILES = ("trade_remedy_pages.json", "official_page_watch.json", "leadership_watch.json", "kr_signals.json",
                "overseas_partners.json", "primary_site_listing_watches.json", "primary_research_targets.json")


def dynamic_urls():
    """코드가 호스트와 경로를 따로 들고 이어 붙이는 감시(글자 상수로는 안 잡힘) — (주소, 파일 이름) 목록.
    12-18: 시·군 고시·공고(새올, 40곳)는 'https://eminwon.○○.go.kr' + 목록 경로를 이어 POST한다 — 점검 밖이었다."""
    out = []
    try:
        import kr_local_notice_watch as k
        for _city, base, _beat in k.CITIES:
            out.append((k.list_url(base), "kr_local_notice_watch.py"))
    except Exception:  # noqa: BLE001 — 감시 모듈을 못 읽으면 그 부분만 빠진다(나머지 점검은 그대로)
        pass
    return out


def source_files(root=ROOT):
    files = sorted(glob.glob(str(root / "scripts" / "*.py"))) + sorted(glob.glob(str(root / "*.py")))
    files = [f for f in files if not f.endswith(("_probe.py", "robots_audit.py")) and "/tests/" not in f]
    return files + [str(root / "data" / n) for n in CONFIG_FILES if (root / "data" / n).exists()]


def collect_urls(files, extra=()):
    """(호스트, 경로 앞부분) → (주소, 파일 이름). 같은 호스트·같은 경로 앞부분은 하나만. extra는 (주소, 파일 이름) — http 주소도 받는다."""
    out = {}

    def add(u, name):
        p = urlsplit(u)
        host = p.netloc.lower()
        if not host or host in SKIP_HOSTS or host.endswith("workers.dev"):
            return
        path = p.path or "/"
        key = (host, path.rsplit("/", 1)[0] if path.count("/") >= 2 else path)
        out.setdefault(key, (u, name))
    for f in files:
        try:
            text = Path(f).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for m in URL_RX.finditer(text):
            add(m.group(1), Path(f).name)
    for u, name in extra:
        add(u, name)
    return out


def acknowledged(ack, host, path):
    for a in ack:
        if a.get("host") == host and path.startswith(a.get("path") or "/"):
            return a
    return None


# 12-18: 설정 파일 주소까지 239곳을 한 줄로 차례로 묻다 15분 실행 한도에 걸렸다(응답을 아주 느리게 흘리는 곳은 읽기 시간 초과가
# 조각마다라 오래 붙잡힌다). 호스트마다 한 번씩(호스트 하나에 동시 요청은 없음) 6곳 나란히 묻고, 본문은 25초·512KB까지만 읽는다.
WORKERS = 6
BODY_DEADLINE_S = 25
BODY_MAX = 512 * 1024


def body_text(r, deadline_s=BODY_DEADLINE_S, cap=BODY_MAX):
    """robots.txt 본문 — 받는 데 deadline_s초·cap바이트까지만(시험용 가짜 응답은 .text 그대로)."""
    if not hasattr(r, "iter_content"):
        return getattr(r, "text", "") or ""
    start, buf = time.monotonic(), b""
    try:
        for chunk in r.iter_content(8192):
            buf += chunk or b""
            if len(buf) >= cap or time.monotonic() - start > deadline_s:
                break
    finally:
        try:
            r.close()
        except Exception:  # noqa: BLE001
            pass
    return buf.decode(getattr(r, "encoding", None) or "utf-8", errors="replace")


def audit(urls, get, ack, sleep=time.sleep, out=print, stats=None, workers=WORKERS):
    """→ (새로 막힘 목록, 미확인 호스트 수, 확인해 둔 주소 수). stats(사전)를 주면 'unreachable'(연결 안 된 호스트 수)을 채운다."""
    robots, blocked, unknown, known, why_unknown, unreachable, scheme = {}, [], {}, 0, {}, set(), {}
    lock = threading.Lock()

    def fetch(host, scheme, verify=None):
        try:
            r = get(f"{scheme}://{host}/robots.txt", headers=UA, timeout=15, stream=True, **({"verify": verify} if verify else {}))
            code = r.status_code
            text = body_text(r) if code == 200 else None
            if code != 200 and hasattr(r, "close"):
                r.close()
            with lock:
                robots[host] = text if code == 200 else (True if 400 <= code < 500 and code not in (406, 429) else None)
                why_unknown[host] = f"HTTP {code}"
                unreachable.discard(host)
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ == "SSLError" and host in CHAIN_FIX and not verify:
                try:
                    bundle = CHAIN_FIX[host](get)
                except Exception as e2:  # noqa: BLE001
                    with lock:
                        robots[host], why_unknown[host] = None, f"SSLError, 중간 인증서 {type(e2).__name__}"
                        unreachable.add(host)
                    return
                return fetch(host, scheme, verify=bundle)
            with lock:
                robots[host] = None
                why_unknown[host] = type(e).__name__ + (" — 중간 인증서를 붙여도" if verify else "")
                unreachable.add(host)
        sleep(0.5)

    for (host, _prefix), (url, _fname) in sorted(urls.items()):
        scheme.setdefault(host, urlsplit(url).scheme)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(lambda h: fetch(h, scheme[h]), sorted(scheme)))
    if unreachable:  # 연결이 안 된 호스트는 한 번만 다시(실행기 네트워크가 잠깐 막힌 것일 수 있다)
        sleep(5)
        again = sorted(unreachable)
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            list(pool.map(lambda h: fetch(h, scheme[h]), again))
        for host in again:
            if host in unreachable:
                why_unknown[host] += " — 두 번"
    for (host, prefix), (url, fname) in sorted(urls.items()):
        p = urlsplit(url)
        rule = robots[host]
        if rule is None:
            if acknowledged(ack, host, p.path or "/"):
                known += 1
                continue
            unknown.setdefault(host, set()).add(fname)
            continue
        if rule is True:
            continue
        path = (p.path or "/") + (f"?{p.query}" if p.query else "")
        if robots_rfc.allowed_both(rule, robots_rfc.OUR_AGENTS, path):
            continue
        if acknowledged(ack, host, p.path or "/"):
            known += 1
            continue
        why = sorted({f"{a} ← {robots_rfc.decide(rule, a, path)[1]}" for a in (*robots_rfc.OUR_AGENTS, "*") if not robots_rfc.decide(rule, a, path)[0]})
        blocked.append((host, prefix, fname, why[:3]))
    for host, prefix, fname, why in blocked:
        out(f"::warning title=robots-audit::{host}{prefix[:60]} ({fname}) robots.txt가 막음 — {' / '.join(why)[:300]}")
    for host, files in sorted(unknown.items()):
        if host in unreachable:
            out(f"::notice title=robots-audit-unreachable::{host} 연결 안 됨({why_unknown.get(host) or '?'}) — {', '.join(sorted(files))[:200]}")
        else:
            out(f"::notice title=robots-audit-unknown::{host} 서버가 답했지만 robots.txt를 안 줌({why_unknown.get(host) or '?'}) — {', '.join(sorted(files))[:200]}")
    if stats is not None:
        stats["unreachable"] = sum(1 for h in unknown if h in unreachable)
    return blocked, len(unknown), known


def main():
    import requests
    ack = json.loads(ACK.read_text(encoding="utf-8")).get("ack", []) if ACK.exists() else []
    urls = collect_urls(source_files(), dynamic_urls())
    stats = {}
    blocked, unknown, known = audit(urls, requests.get, ack, stats=stats)
    off = stats.get("unreachable", 0)
    print(f"::notice title=robots-audit::주소 {len(urls)} · 새로 막힘 {len(blocked)} · 확인해 둔 주소 {known} · robots.txt 못 읽은 호스트 {unknown}"
          f"(서버 응답 {unknown - off} · 연결 안 됨 {off})")
    if blocked:
        sys.exit(f"robots.txt가 막는 주소 {len(blocked)}곳 — 감시를 멈추거나 공식 대체 원천으로 옮기고, 화면 주소뿐이면 data/robots_ack.json에 적는다")


if __name__ == "__main__":
    main()
