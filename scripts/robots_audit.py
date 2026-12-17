"""감시 코드가 쓰는 주소의 robots.txt 점검(12-17, 주 1회).

왜: 12-17 점검에서 robots.txt가 막는 원천을 감시가 읽고 있던 것이 여럿 나왔다(EPA ECHO 웹 서비스 'Disallow: *'를 파이썬 3.12
robotparser가 못 읽음, 외신 RSS 5곳의 AI 수집기 이름 막음, 구글 비공식 번역 주소 등). 누리집이 robots.txt를 바꿔도 알 길이 없었다.
- 주소: scripts/*.py·루트 수집기 파이썬의 "https://…" 글자 상수(탐침·시험 제외) — 호스트+경로 앞부분마다 하나.
- 판단: 옛 robotparser와 RFC 9309(robots_rfc)가 이 수집기 이름·AI 수집기 이름·*에 모두 허용해야 허용. robots.txt 4xx(406·429 빼고)는 없음 = 허용.
- 확인해 둔 것(data/robots_ack.json — 인증키 공식 API, 화면에 보이기만 하는 주소, 기자 결정 대기)은 세지 않는다.
- 새로 막힌 주소가 있으면 실패로 끝난다(GitHub 실행 실패 → radar_health). 로그는 호스트·경로 앞부분·막는 규칙만.
- robots.txt를 못 읽은 호스트(5xx·406·429·연결 실패)도 호스트·이유·쓰는 파일을 알림으로 적는다(12-17 — 몇 곳인지만 보여
  어느 감시가 '미확인' 호스트를 부르는지 몰랐다). 실패로 치지는 않는다(GitHub 실행기 IP만 막는 곳이 섞여 있다).
"""
from __future__ import annotations

import glob
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import robots_rfc  # noqa: E402

ACK = ROOT / "data" / "robots_ack.json"
SKIP_HOSTS = {"github.com", "api.github.com", "raw.githubusercontent.com", "www.w3.org", "schema.org"}
URL_RX = re.compile(r'"(https://[A-Za-z0-9.\-]+(?::\d+)?/[^"\s{}]*)"')
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; robots.txt audit)", "Accept": "text/plain, */*;q=0.8"}


def source_files(root=ROOT):
    files = sorted(glob.glob(str(root / "scripts" / "*.py"))) + sorted(glob.glob(str(root / "*.py")))
    return [f for f in files if not f.endswith(("_probe.py", "robots_audit.py")) and "/tests/" not in f]


def collect_urls(files):
    """(호스트, 경로 앞부분) → (주소, 파일 이름). 같은 호스트·같은 경로 앞부분은 하나만."""
    out = {}
    for f in files:
        try:
            text = Path(f).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for m in URL_RX.finditer(text):
            u = m.group(1)
            p = urlsplit(u)
            host = p.netloc.lower()
            if host in SKIP_HOSTS or host.endswith("workers.dev"):
                continue
            path = p.path or "/"
            key = (host, path.rsplit("/", 1)[0] if path.count("/") >= 2 else path)
            out.setdefault(key, (u, Path(f).name))
    return out


def acknowledged(ack, host, path):
    for a in ack:
        if a.get("host") == host and path.startswith(a.get("path") or "/"):
            return a
    return None


def audit(urls, get, ack, sleep=time.sleep, out=print):
    """→ (새로 막힘 목록, 미확인 호스트 수, 확인해 둔 막힘 수)."""
    robots, blocked, unknown, known, why_unknown = {}, [], {}, 0, {}
    for (host, prefix), (url, fname) in sorted(urls.items()):
        p = urlsplit(url)
        if host not in robots:
            try:
                r = get(f"{p.scheme}://{p.netloc}/robots.txt", headers=UA, timeout=20)
                code = r.status_code
                robots[host] = r.text if code == 200 else (True if 400 <= code < 500 and code not in (406, 429) else None)
                why_unknown[host] = f"HTTP {code}"
            except Exception as e:  # noqa: BLE001
                robots[host] = None
                why_unknown[host] = type(e).__name__
            sleep(0.5)
        rule = robots[host]
        if rule is None:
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
        out(f"::notice title=robots-audit-unknown::{host} robots.txt 못 읽음({why_unknown.get(host) or '?'}) — {', '.join(sorted(files))[:200]}")
    return blocked, len(unknown), known


def main():
    import requests
    ack = json.loads(ACK.read_text(encoding="utf-8")).get("ack", []) if ACK.exists() else []
    urls = collect_urls(source_files())
    blocked, unknown, known = audit(urls, requests.get, ack)
    print(f"::notice title=robots-audit::주소 {len(urls)} · 새로 막힘 {len(blocked)} · 확인해 둔 막힘 {known} · robots.txt 못 읽은 호스트 {unknown}")
    if blocked:
        sys.exit(f"robots.txt가 막는 주소 {len(blocked)}곳 — 감시를 멈추거나 공식 대체 원천으로 옮기고, 화면 주소뿐이면 data/robots_ack.json에 적는다")


if __name__ == "__main__":
    main()
