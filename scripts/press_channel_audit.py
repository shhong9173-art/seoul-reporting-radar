"""보도 대조 채널 점검(12-17) — 기자 전용 저장소의 자동 보도 대조(radar-check) 결과에서 채널마다 '혼자만 찾은 관련 보도'를 센다.

왜: 구글 뉴스(news.google.com) robots.txt가 모든 수집기(*)와 AI 수집기 이름을 'Disallow: /'로 막는다(12-17 탐침). 구글을 빼면 보도 대조가
얼마나 약해지는지(구글만 찾은 관련 보도가 몇 건인지) 수로 보고 결정하려고. 공개 로그에는 건수만 — 회사·제목·주소·질의는 찍지 않는다.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

CHANNELS = ("naver", "bing", "google")
# 저장된 근거(evidence)에는 rank가 빠져 있다(scoop_screen.judge가 지운다) — 약한 근거(rank 0)는 why 글로 가른다
WEAK = ("본문에만", "없음 — 다른", "다른 단계 기사일 수 있음", "다른 건 기사일 수 있음")


def strong_evidence(e):
    if not isinstance(e, dict) or e.get("before"):
        return False
    if "rank" in e:
        return int(e.get("rank") or 0) >= 1
    why = str(e.get("why") or "")
    return bool(why) and not any(w in why for w in WEAK)


def audit(doc):
    """(건수 표). 관련 보도(제목 일치 rank≥1) 근거를 찾은 채널 묶음별 항목 수와, 한 채널을 뺐을 때 관련 보도가 사라지는 항목 수."""
    items = [r for r in (doc or {}).get("items") or [] if isinstance(r, dict)]
    out = {"items": len(items), "verdicts": {}, "channelOk": {k: 0 for k in CHANNELS}, "coveredBy": {}, "onlyBy": {k: 0 for k in CHANNELS},
           "allThreeOk": 0, "allThreeOkOnlyBy": {k: 0 for k in CHANNELS}}
    for r in items:
        v = str(r.get("verdict") or "?")
        out["verdicts"][v] = out["verdicts"].get(v, 0) + 1
        ch = r.get("channels") or {}
        ok = {k for k in CHANNELS if (ch.get(k) or {}).get("status") == "ok"}
        for k in ok:
            out["channelOk"][k] += 1
        strong = {str(e.get("channel")) for e in r.get("evidence") or [] if strong_evidence(e)} if v == "관련 보도 있음" else set()
        strong &= set(CHANNELS)
        if strong:
            key = "+".join(k for k in CHANNELS if k in strong)
            out["coveredBy"][key] = out["coveredBy"].get(key, 0) + 1
            if len(strong) == 1:
                only = next(iter(strong))
                out["onlyBy"][only] += 1
                if ok == set(CHANNELS):
                    out["allThreeOkOnlyBy"][only] += 1
        if ok == set(CHANNELS):
            out["allThreeOk"] += 1
    return out


def line(a):
    cov = " · ".join(f"{k} {v}" for k, v in sorted(a["coveredBy"].items(), key=lambda x: -x[1])) or "없음"
    return (f"항목 {a['items']} · 판정 {', '.join(f'{k} {v}' for k, v in a['verdicts'].items())} · 채널 정상 "
            + " ".join(f"{k} {a['channelOk'][k]}" for k in CHANNELS)
            + f" · 관련 보도 근거 채널 묶음: {cov} · 한 채널만 찾음: " + " ".join(f"{k} {a['onlyBy'][k]}" for k in CHANNELS)
            + f" · 세 채널 모두 정상인 항목 {a['allThreeOk']} 가운데 한 채널만 찾음: " + " ".join(f"{k} {a['allThreeOkOnlyBy'][k]}" for k in CHANNELS))


def main():
    import private_store
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not token:
        sys.exit("MCP_ACCESS_TOKEN 미설정")
    for feed in ("radar-check",):
        try:
            doc = private_store.get(feed, token)
        except private_store.StoreError as e:
            print(f"::warning title=press-channel-audit::{feed} 조회 실패({e})")
            continue
        print(f"::notice title=press-channel-audit::{feed} {line(audit(doc))}")


if __name__ == "__main__":
    main()
