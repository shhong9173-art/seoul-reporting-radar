"""robots.txt를 RFC 9309대로 읽는다(12-17).

왜: GitHub 실행기의 파이썬 3.12 urllib.robotparser는 그룹 안 규칙을 파일 순서로 처음 맞는 것 하나로 정하고('Allow: /' 다음 'Disallow: /x'면
/x도 허용), 경로의 '*'·'$'를 글자 그대로 본다. RFC 9309(구글 등)는 가장 긴(가장 구체적인) 규칙을 쓰고, 같으면 허용, '*'·'$'는 패턴이다.
감시·탐침의 robots 판단은 옛 파서와 이 모듈이 모두 허용할 때만 허용(allowed_both) — 어느 해석으로도 막히면 부르지 않는다.
"""
from __future__ import annotations

import re
import urllib.parse
import urllib.robotparser


AI_AGENTS = ("claudebot", "anthropic-ai", "claude-web", "claude-user", "claude-searchbot")
OUR_AGENTS = ("seoul-reporting-radar", *AI_AGENTS)


def _token(agent: str) -> str:
    return (agent or "").split("/")[0].strip().lower()


def parse(text: str) -> list[dict]:
    """그룹 목록 — [{"agents": [소문자 이름…], "rules": [(허용 여부, 패턴)…], "delay": 초 또는 None}]. 빈 줄은 그룹을 끊지 않는다(RFC 9309)."""
    groups, cur, last = [], None, None
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key, val = key.strip().lower(), val.strip()
        if key == "user-agent":
            if cur is None or last != "user-agent":
                cur = {"agents": [], "rules": [], "delay": None}
                groups.append(cur)
            cur["agents"].append(_token(val) or "*")
            last = "user-agent"
        elif key in ("allow", "disallow") and cur is not None:
            if key == "disallow" and val == "":
                last = key
                continue                      # 빈 Disallow = 아무것도 안 막음
            cur["rules"].append((key == "allow", val))
            last = key
        elif key == "crawl-delay" and cur is not None:
            try:
                cur["delay"] = float(val)
            except ValueError:
                pass
            last = key
        else:
            last = key if cur is not None else last
    return groups


def _rules_for(groups: list[dict], agent: str) -> tuple[list, list[dict]]:
    t = _token(agent)
    hit = [g for g in groups if t != "*" and t in g["agents"]]
    if not hit:
        hit = [g for g in groups if "*" in g["agents"]]
    return [r for g in hit for r in g["rules"]], hit


def _norm(s: str) -> str:
    """퍼센트 인코딩을 같은 꼴로(대문자 16진·예약 아닌 글자는 풀기 전 꼴 유지) — 비교만을 위한 것."""
    return re.sub(r"%[0-9a-fA-F]{2}", lambda m: m.group(0).upper(), urllib.parse.quote(urllib.parse.unquote(s), safe="/?=&;:@!$'()*+,-._~%"))


def _match_len(pattern: str, target: str) -> int:
    """패턴이 대상의 앞부분과 맞으면 패턴 길이(구체성), 아니면 -1. '*'는 아무 글자열, 끝의 '$'는 끝 고정."""
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    rx = "".join(".*" if ch == "*" else re.escape(ch) for ch in _norm(body))
    m = re.match(rx + ("$" if anchored else ""), target, re.S)
    return len(pattern) if m else -1


def decide(text: str, agent: str, path: str) -> tuple[bool, str | None]:
    """(허용 여부, 정한 규칙 'Allow: …'/'Disallow: …' 또는 None). path는 경로+질의('/a/b?x=1')."""
    p = urllib.parse.urlsplit(path)
    target = _norm((p.path or "/") + (f"?{p.query}" if p.query else ""))
    if target == "/robots.txt":
        return True, None
    rules, _ = _rules_for(parse(text), agent)
    best, verdict, rule = -1, True, None
    for allow, pat in rules:
        n = _match_len(pat, target)
        if n < 0:
            continue
        if n > best or (n == best and allow and not verdict):
            best, verdict, rule = n, allow, f"{'Allow' if allow else 'Disallow'}: {pat}"
    return verdict, rule


def old_parser_allows(text: str, agent: str, path: str) -> bool:
    rp = urllib.robotparser.RobotFileParser()
    rp.parse((text or "").splitlines())
    return rp.can_fetch(agent, path)


def allowed_both(text: str, agents, path: str) -> bool:
    """모든 이름(agents)과 '*'에 대해 옛 파서와 RFC 9309가 모두 허용할 때만 True."""
    return all(old_parser_allows(text, a, path) and decide(text, a, path)[0] for a in (*agents, "*"))


def crawl_delay(text: str, agents) -> float:
    """이름들 가운데 가장 긴 Crawl-delay(초). RFC 9309 밖 확장이지만 지킨다."""
    groups = parse(text)
    return max([g["delay"] or 0.0 for a in (*agents, "*") for g in _rules_for(groups, a)[1]] or [0.0])
