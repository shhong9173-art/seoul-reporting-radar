"""교차 확인 무료 모델 점검(2027-01-03): 운영 워커의 cross_check를 가상 기사 한 편으로 실제로 불러 본다.

기자가 "무료로 할 수 있는 방법"을 고른 뒤 붙인 Workers AI 공개 모델(gpt-oss-120b·Gemma 4)이 이 계정에서
실제로 답하는지, 응답 꼴(JSON)을 읽는지, 걸린 시간과 뉴런 어림이 얼마인지 본다. 기사 원고는 보내지 않는다 —
아래 SAMPLE은 일부러 틀린 곳(증감률·요일·앞뒤 모순)을 넣은 가상 기사다.

기록 규칙(worker_smoke.py와 같음): 도구가 돌려준 후보 글은 찍지 않는다. 결과의 머리 줄(모델·상태·후보 수·시간·토큰·뉴런)과
사용량 줄만 남긴다. 주소(토큰 포함)는 찍지 않는다. 호출은 probe=true로 보내 적중률·미판정 목록에서 빠진다.
"""
from __future__ import annotations

import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import private_store as ps  # noqa: E402
from worker_smoke import rpc  # noqa: E402

SAMPLE = (
    "[가상 기사 — 배포 뒤 점검용] 가상 기업 한빛모터스는 지난해 국내 판매가 12만대로 전년(10만대)보다 30% 늘었다고 3일 밝혔다. "
    "회사는 2027년 1월 1일 목요일 신차 '한빛 S'를 출시했다. 같은 자료에서 회사는 지난해 국내 판매가 전년보다 줄었다고 설명했다."
)
HEAD = re.compile(r"^\[(?:gpt-oss|Gemma|ChatGPT|제미나이) · ")
# 후보 줄 'OS1 (숫자·높음) "…"' — 번호와 괄호 안 종류·확신만 읽는다(인용·설명 글은 찍지 않는다)
ITEM = re.compile(r"^(OS|GM|O|G)\d+ \(([^)·]+)·([^)]+)\)")
PREFIX = {"OS": "gpt-oss", "GM": "Gemma", "O": "ChatGPT", "G": "제미나이"}
# SAMPLE에 심어 둔 틀린 곳의 종류: 증감률(12만대/10만대는 20%)·요일(2027-01-01은 금요일)·앞뒤 모순(늘었다/줄었다)
PLANTED = ("숫자", "날짜", "모순")


def _text(res):
    content = (res or {}).get("content") or [{}]
    return str((content[0] or {}).get("text") or "")


def probe(post, env, out=print, clock=time.time):
    token = ps.normalize_token(env.get("MCP_ACCESS_TOKEN", ""))
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", token or ""):
        out("::error title=cross-check-probe::MCP_ACCESS_TOKEN 없음·형식 다름 — 점검 못 함(미확인)")
        return 1
    t0 = clock()
    res, err = rpc(post, token, "tools/call", {"name": "cross_check", "arguments": {
        "mode": "review", "provider": "free", "text": SAMPLE, "probe": True}}, 1)
    secs = round(clock() - t0, 1)
    if res is None:
        out(f"::error title=cross-check-probe::cross_check 호출 실패 {err} · {secs}초(미확인)")
        return 1
    lines = _text(res).splitlines()
    heads = [line for line in lines if HEAD.match(line)]
    usage = [line for line in lines if line.startswith("오늘 호출")]
    for line in heads + usage:
        out(f"::notice title=cross-check-probe::{line[:300]}")
    out(f"::notice title=cross-check-probe::전체 {secs}초 · 도구 오류 표시 {bool(res.get('isError'))}")
    kinds = {}
    for line in lines:
        m = ITEM.match(line)
        if m:
            kinds.setdefault(PREFIX[m.group(1)], []).append(f"{m.group(2)}·{m.group(3)}")
    for who, got in kinds.items():
        hit = sum(1 for k in PLANTED if any(g.startswith(k + "·") for g in got))
        out(f"::notice title=cross-check-kinds::{who} 후보 종류 {', '.join(got)} — 심어 둔 틀린 곳 종류(숫자·날짜·모순) {hit}/3(종류만 견줌, 내용 확인 아님)")
    status, _ = rpc(post, token, "tools/call", {"name": "cross_check", "arguments": {"mode": "status"}}, 2)
    for line in _text(status).splitlines():
        if line.startswith(("무료 모델", "무료 한도", "오늘 호출")):
            out(f"::notice title=cross-check-status::{line[:300]}")
    if not any(" 정상 — " in line for line in heads):
        out("::error title=cross-check-probe::무료 모델이 하나도 정상 응답하지 않음(미확인) — 위 머리 줄의 까닭을 본다")
        return 1
    return 0


if __name__ == "__main__":
    import requests

    sys.exit(probe(requests.post, os.environ))
