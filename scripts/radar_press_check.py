"""오늘의 레이더 A·B 항목 자동 보도 대조.

- Worker /ingest/radar-items(Bearer)에서 대조 낱말이 붙은 A·B 항목을 받는다(낱말은 digest.mjs가 항목 종류별로 만든다).
- scoop_screen의 채널(네이버 뉴스 API·빙·구글)과 판정을 그대로 쓰되, 항목 날짜 3일 전 이후 기사만 센다.
- 결과는 기자 전용 저장소(radar-check)로만. 공개 로그는 건수만. 채널 실패는 0건이 아니라 미확인.
- 처음 판정과 시각을 남겨, '미보도 후보'였다가 기사가 나온 항목을 알 수 있게 한다.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import scoop_screen as ss  # noqa: E402

SCHEMA = "radar_check/v1"
HOURS = 72
MAX_ITEMS = 40
# 11-09: 72시간이 지난 항목은 다시 대조하지 않아, 대조 규칙(질의)이 바뀐 뒤에도 옛 결과가 남았다(11-05 강관 관보가 품목 없는
# '현대제철 관세' 결과 그대로). 7일(Worker 최대) 안 항목 중 지난 대조 때 질의와 지금 질의가 다른 것만 실행마다 몇 건씩 한 번 더 본다.
RECHECK_HOURS = 168
RECHECK_MAX = 8
LEAD_DAYS = 3
KEEP_DAYS = 14
# Words that cannot mark a story on their own (a headline needs another event word with the company).
GENERIC = ["미국", "공장", "계약"]
# Each hint may also name its own place words (시·군·나라, digest.mjs hint(..., places)): they narrow the search but a headline
# with the company and its city alone is often another story (10-31 고려아연 울주 공고 ↔ 울주군 집수리 지원 기사).
# Bills are named by law, and headlines say '관련법 개정안' — the law name is matched in the text instead.
LOOSE_WATCHES = {"국회 법안"}


def event_words(hint):
    """제목 판정에 쓸 사건 낱말 — 흔한 말(GENERIC)과 지명(places)을 뺀 것. 12-06 운영: 외신 「현대차, 울산 전기차 공장 준공」의 대조 낱말이
    '공장' 하나뿐이라 제목 판정에 쓸 낱말이 없어(어떤 기사도 못 맞춤) 국내 기사가 수백 건인데 '미보도 후보'로 떴다. 이런 항목은 대조하지 않는다
    (대조 안 함 — news_check로 직접). '미보도 후보'는 찾아봤는데 없다는 뜻이어야 한다."""
    places = {str(p) for p in hint.get("places") or []}
    return [str(t) for t in hint.get("terms") or [] if str(t).strip() and str(t) not in GENERIC and str(t) not in places]


def subject(who):
    name = re.sub(r"\(.*?\)", "", str(who or "").split("·")[0]).strip()
    return ss.canon(name)


def item_day(x):
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(x.get("date") or ""))
    if m:
        return dt.date.fromisoformat(m.group(1))
    m = re.match(r"(\d{4})(\d{2})(\d{2})$", str(x.get("date") or ""))
    return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def candidates(items, *, now, limit=MAX_ITEMS):
    """Radar items → scoop_screen candidates (A first, newest first). Items without a subject or words are skipped."""
    rows = []
    for x in items:
        hint = x.get("check") or {}
        if not isinstance(hint, dict):  # 힌트가 아닌 값(11-05 무역위 안내 글자) 하나로 전체 대조가 멈추지 않게 그 항목만 건너뜀
            continue
        who, terms = subject(hint.get("who")), [str(t) for t in hint.get("terms") or [] if str(t).strip()]
        # 항목이 대조 시작일을 따로 주면(바레인 월간 보고서: 낙찰 결정 달) 그날부터
        day = item_day({"date": hint.get("since")}) or item_day(x) or now.date()
        if not who or not terms:
            continue
        if not event_words(hint) and x.get("watch") not in LOOSE_WATCHES:
            continue       # 흔한 말·지명뿐 — 제목 판정을 할 수 없다(대조 안 함)
        rows.append({"id": str(x["id"]), "tier": x.get("tier"), "watch": x.get("watch"), "company": who, "terms": terms,
                     # 필수 낱말의 다른 표기도(11-27: 일본 공고 '한국' ↔ 기사 제목 '韓')
                     "alts": {k: list(v) for k, v in (hint.get("alts") or {}).items() if k in terms or k in (hint.get("must") or [])},
                     "numbers": [], "unit": "", "period": "", "strength": 1 if x.get("tier") == "A" else 0,
                     "strict": x.get("watch") not in LOOSE_WATCHES,
                     "generic": GENERIC + [str(p) for p in hint.get("places") or [] if str(p).strip() and str(p) not in GENERIC],
                     "must": [str(m) for m in hint.get("must") or [] if str(m).strip()],
                     "either": [str(m) for m in hint.get("either") or [] if str(m).strip()],
                     "names": [str(n) for n in hint.get("names") or [] if str(n).strip()],
                     "aka": [str(n) for n in hint.get("aka") or [] if str(n).strip()],
                     **({"unlike": hint["unlike"]} if isinstance(hint.get("unlike"), (dict, list)) and hint.get("unlike") else {}),
                     "title": x.get("fact") or "", "date": str(x.get("date") or ""),
                     # check.after: 그날부터만 센다(노동위 조정 결과 확인 — 회의 전 분쟁 기사는 결과 보도가 아니다)
                     "since": (item_day({"date": hint.get("after")}) or (day - dt.timedelta(days=LEAD_DAYS))).isoformat()})
    a = sorted([r for r in rows if r["tier"] == "A"], key=lambda r: r["date"], reverse=True)
    b = sorted([r for r in rows if r["tier"] != "A"], key=lambda r: r["date"], reverse=True)
    return (a + b)[:limit]


def same_rule(old, r):
    """지난 대조와 지금 대조 규칙이 같은가 — 질의와 필수 낱말(must). 11-22: 건축허가 판정에 시 이름을 필수로 넣었는데(#1048) 질의는 그대로라
    ('LS일렉트릭 청주') 옛 판정(베트남 공장 기사로 '관련 보도 있음')이 다시 대조되지 않고 남았다. 예전 기록엔 must가 없다 — 지금 must가 있으면 한 번 다시 본다."""
    # 대조 시작일(since)도 규칙이다(11-22: 늦게 본 사용승인(준공)은 사용승인일부터 찾게 바꿈) — 예전 기록에 since가 없으면 견주지 않는다
    same_since = not old.get("since") or old.get("since") == r.get("since")
    # 같은 뜻 낱말 묶음(alts)도 판정 규칙이다(11-22: 상표 묶음에서 '브랜드'를 뺌) — 예전 기록에 없으면 견주지 않는다
    same_alts = "alts" not in old or (old.get("alts") or {}) == (r.get("alts") or {})
    # 다른 단계 낱말(unlike, 12-07)도 판정 규칙이다 — 예전 기록엔 없다(지금도 없으면 같음)
    same_unlike = ss.unlike_of(old) == ss.unlike_of(r)
    return list(old.get("queries") or []) == ss.queries(r) and list(old.get("must") or []) == list(r.get("must") or []) and same_since and same_alts and same_unlike


def rechecks(older, recent_ids, previous, *, now, limit=RECHECK_MAX):
    """대조 범위(72시간)를 지난 항목 중 이미 대조한 적 있고, 그때 질의와 지금 질의가 다른 것(대조 규칙이 바뀜) — A 먼저, 최근 먼저.
    11-22: 한 번도 대조하지 못한 A 항목도 한 번 본다(late) — 대조 낱말이 나중에 생겼거나(11-21 해외 공식 페이지 연식·차명) 연휴로
    실행이 비어 72시간 범위를 지난 A가 '아직 대조 전'으로 남았다(11-20 제네시스 미국 홈 '2028 G80'·즉시 알림 보냄). B는 그대로 새로 안 본다."""
    prev = {str(r.get("id")): r for r in (previous or {}).get("items", []) if isinstance(r, dict)}
    out = []
    for r in candidates([x for x in older or [] if str(x.get("id")) not in recent_ids], now=now, limit=len(older or [])):
        old = prev.get(r["id"])
        if old is None:
            if r["tier"] == "A":
                out.append({**r, "late": True})
            continue   # 대조한 적 없는 오래된 B는 새로 보지 않는다
        # 판정 규칙(scoop_screen.JUDGE_VERSION)이 바뀌었고 지난 판정이 '미보도 후보'면 새 규칙으로 한 번 다시 본다(11-30) — 낱말이 같아도
        # 판정이 달라질 수 있는 건 미보도 후보뿐이다(새 규칙은 더 많이 '관련 보도'로 잇는다). 예전 기록엔 판 표시가 없다 → 한 번 다시
        judge_moved = old.get("verdict") == "미보도 후보" and old.get("judge") != ss.JUDGE_VERSION
        if same_rule(old, r) and not judge_moved:
            continue   # 규칙이 같으면 결과도 같다
        out.append({**r, "recheck": True})
    return out[:limit]


def run(items, *, now, previous=None, get=None, sleep=time.sleep, older=None):
    # 11-22: 상한(40건)을 넘는 날엔 같은 등급 안에서 한 번도 대조하지 않은 항목을 먼저 — 날짜 순으로만 자르면 늦게 잡힌 옛 날짜 항목
    # (허가 한 달 뒤 자료에 올라온 건축허가 10건·게재 닷새 뒤 잡힌 외신)이 실행마다 뒤로 밀려 '대조 안 함'으로 남았다(11-22 08:15 항목 53·대조 40)
    # 규칙(질의·필수 낱말)이 바뀐 항목도 한 번도 대조 안 한 항목과 같이 먼저(11-22 건축허가 시 이름 필수 — 옛 판정이 상한에 밀려 남음)
    before = {str(r.get("id")): r for r in (previous or {}).get("items", []) if isinstance(r, dict)}
    allc = candidates(items, now=now, limit=len(items or []))
    done = lambda r: r["id"] in before and same_rule(before[r["id"]], r)
    # 이미 본 항목끼리는 가장 오래전에 본 것부터(11-22: 항목 44·상한 40 — 날짜 순으로만 두면 늦게 잡힌 옛 날짜 항목(허가 10-13 LG화학 익산)이
    # 09:55 대조 뒤 15:33·16:12 실행에서 계속 끝에 밀려 다시 안 봤다). 처음 보는 항목은 그대로 먼저, 그 안은 기존 순서
    seen_at = lambda r: str(before[r["id"]].get("checkedAt") or "") if done(r) else ""
    ranked = sorted(allc, key=lambda r: (r["tier"] != "A", done(r), seen_at(r)))   # 안정 정렬 — 같은 칸 안은 기존 순서(최근 먼저)
    cands = ranked[:MAX_ITEMS]
    re_old = rechecks(older, {str(x.get("id")) for x in items}, previous, now=now)
    # 12-19: 72시간 안 항목 중 대조 규칙이 바뀐 것(지난 판정이 화면에 남아 있음)도 상한에 밀리면 다시 안 봤다 — 처음 보는 항목과 같은 칸이라
    # 날짜 순으로 잘렸다(21:00 실행: 항목 64·대조 41, 12-18 LS일렉트릭 Utah 외신은 since 12-08 → 12-11로 바뀐 뒤에도 02:59 판정 그대로).
    # 72시간 지난 항목의 '다시 대조' 몫(RECHECK_MAX)에서 남는 만큼 이어 본다 — 옛 항목 몫이 먼저
    spill = [r for r in ranked[MAX_ITEMS:] if r["id"] in before and not same_rule(before[r["id"]], r)][:max(0, RECHECK_MAX - len(re_old))]
    cands += spill + re_old
    rows = ss.screen(cands, now=now, get=get, sleep=sleep)
    stamp = now.isoformat(timespec="seconds")
    prev = {str(r.get("id")): r for r in (previous or {}).get("items", []) if isinstance(r, dict)}
    out = []
    for r in rows:
        old = prev.get(r["id"]) or {}
        out.append({"id": r["id"], "tier": r["tier"], "watch": r["watch"], "who": r["company"], "terms": r["terms"],
                    "since": r["since"], "queries": r["queries"], "must": list(r.get("must") or []), "alts": r.get("alts") or {}, "verdict": r["verdict"], "evidence": r["evidence"],
                    **({"unlike": ss.unlike_of(r)} if r.get("unlike") else {}),
                    "channels": r["channels"], "checkedAt": stamp, "judge": ss.JUDGE_VERSION,
                    "firstVerdict": old.get("firstVerdict") or r["verdict"], "firstCheckedAt": old.get("firstCheckedAt") or stamp,
                    **({"recheck": True, "prevQueries": old.get("queries")} if r.get("recheck") else {}),
                    **({"late": True} if r.get("late") else {})})
    have = {r["id"] for r in out}
    # 지금 받은 항목 중 사건 낱말이 없어 대조하지 않는 것은 예전 판정(규칙이 바뀌기 전 '미보도 후보')도 버린다 — 남기면 화면에 그대로 뜬다
    blind = {str(x.get("id")) for x in list(items or []) + list(older or [])
             if isinstance(x.get("check"), dict) and not event_words(x["check"]) and x.get("watch") not in LOOSE_WATCHES}
    keep_from = (now - dt.timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    out += [r for i, r in prev.items() if i not in have and i not in blind and str(r.get("checkedAt") or "") >= keep_from]
    counts = {v: sum(1 for r in out if r.get("checkedAt") == stamp and r["verdict"] == v)
              for v in ("미보도 후보", "관련 보도 있음", "같은 수치 선행", "미확인")}
    return {"schema": SCHEMA, "generatedAt": stamp, "hours": HOURS, "leadDays": LEAD_DAYS, "received": len(items), "noEventWord": len(blind & {str(x.get("id")) for x in items or []}),
            "screened": len(rows), "rechecked": sum(1 for r in rows if r.get("recheck")), "movedPastCap": len(spill), "late": sum(1 for r in rows if r.get("late")), "counts": counts, "items": out,
            "rules": ["오늘의 레이더 A·B 항목 중 대조 낱말이 있는 것만(회사·법안 이름 + 사건 낱말). 낱말은 검색어일 뿐 사실이 아니다.",
                      "관련 보도 있음은 기사 제목에 회사와 사건 낱말이 함께 있을 때(법안은 본문의 법 이름). 본문에만 있으면 약한 근거로만 붙이고 판정은 바꾸지 않는다.",
                      "대조 낱말이 흔한 말(공장·미국·계약)과 지명뿐인 항목은 대조하지 않는다(대조 안 함 — 제목 판정을 할 수 없어 '미보도 후보'가 늘 거짓이 된다).",
                      "시·군·나라 이름은 검색을 좁히는 낱말일 뿐, 회사+지명만 겹친 제목은 같은 사건으로 치지 않는다(사건 낱말이 있어야 함).",
                      "사업장이 여럿인 회사의 굴뚝 측정 항목은 그 사업장 지명(광양·포항 등)이 기사에 있어야 관련 보도로 친다(없으면 약한 근거).",
                      "해외 파트너 공시 항목은 그 공시 회사 이름(퍼스트솔라 등)이 기사에 있어야 관련 보도로 친다(없으면 약한 근거).",
                      f"항목 날짜 {LEAD_DAYS}일 전 이후 기사만 센다. 미보도 후보는 검색 범위 안에서 못 찾았다는 뜻이고 단독 판정이 아니다.",
                      "미보도 후보에 붙는 '앞선 기사'는 항목 날짜 전 기사(제목에 회사·사건 낱말)라 판정에 안 센다 — 같은 사업의 앞선 보도일 수 있어 맥락으로만 본다.",
                      "관련 보도 있음은 회사명+낱말이 겹친 기사. 같은 사건인지는 열어 봐야 한다. 채널 실패·미설정은 미확인(0건 아님).",
                      f"대조 범위({HOURS}시간)를 지난 항목은 다시 보지 않는다 — 단 {RECHECK_HOURS // 24}일 안 항목 중 대조 규칙(질의)이 바뀐 것은 실행마다 {RECHECK_MAX}건까지 한 번 더 본다(72시간 안 항목이 상한에 밀렸는데 규칙이 바뀐 것도 남는 몫으로)."]}


def fetch_items(token, *, hours=HOURS, get=None):
    if get is None:
        import requests
        get = requests.get
    r = get(f"{ss.WORKER}/ingest/radar-items", params={"hours": hours}, headers={"Authorization": f"Bearer {token}",
            "User-Agent": "seoul-reporting-radar press-check"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}")
    body = r.json()
    if not isinstance(body.get("items"), list):
        raise RuntimeError("형식 오류")
    return body["items"]


def main():
    import private_store
    now = ss.now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    if not token:
        sys.exit("MCP_ACCESS_TOKEN 미설정 — 레이더 항목을 받을 수 없음(미확인)")
    previous = None
    try:
        previous = private_store.get("radar-check", token)
    except private_store.StoreError as e:
        print(f"::warning title=radar-check-state::이전 결과 조회 실패({e}) — 처음 판정은 이번 실행 기준")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    try:
        items = fetch_items(token)
    except Exception as e:  # network/HTTP/format: nothing was checked — keep the previous result
        print(f"::error title=radar-check-items::레이더 항목 조회 실패({type(e).__name__}: {str(e)[:60]}) — 이전 결과 유지")
        sys.exit(1)
    older = []
    try:
        older = fetch_items(token, hours=RECHECK_HOURS)
    except Exception as e:  # 다시 대조만 건너뛴다 — 72시간 항목 대조는 그대로
        print(f"::warning title=radar-check-recheck::7일 항목 조회 실패({type(e).__name__}) — 규칙 바뀐 항목 다시 대조는 다음 실행에")
    doc = run(items, now=now, previous=previous, older=older)
    ch = {k: sum(1 for r in doc["items"] if r.get("checkedAt") == doc["generatedAt"] and r["channels"].get(k, {}).get("status") == "ok")
          for k in ("naver", "bing", "google")}
    if ss.google_note():
        print(f"::warning title=radar-check-google::{ss.google_note()}")
    if ss.bing_note():
        print(f"::warning title=radar-check-bing::{ss.bing_note()}")
    # Public log: counts only — never companies, titles or queries.
    print(f"::notice title=radar-check::항목 {doc['received']}(사건 낱말 없어 대조 안 함 {doc['noEventWord']}) · 대조 {doc['screened']}(규칙 바뀌어 다시 {doc['rechecked']}+상한 밖 {doc['movedPastCap']} · 늦게 처음 {doc['late']}) · "
          + " · ".join(f"{k} {v}" for k, v in doc["counts"].items())
          + f" · 채널 정상 naver {ch['naver']} bing {ch['bing']} " + ("google 끔(robots.txt)" if ss.GOOGLE_OFF else f"google {ch['google']}"))
    if doc["screened"] and not any(ch.values()):
        print("::warning title=radar-check-channels::모든 채널 실패 — 판정은 모두 미확인")
    status = private_store.put("radar-check", doc, token)
    print(f"::notice title=radar-check-push::기자 전용 저장소 전송 HTTP {status}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
