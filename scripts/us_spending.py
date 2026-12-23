"""미국 연방 지출(USAspending.gov) — 출입처 미국 법인이 받는 연방 계약·보조금·대출의 새 거래와 감액·취소(12-08).

왜: 출입처 미국 법인(한화큐셀·LG화학·고려아연 크루서블 메탈스·현대차·기아·현대제철 루이지애나·HD현대일렉트릭 등)의 연방 보조금·대출은
회사 발표 뒤에도 집행·감액·취소가 거래 기록으로만 남는다. 감액(음수 의무액)은 회수·축소의 첫 신호일 수 있다.

- 원천: 재무부가 문서로 안내하는 공개 API(api.usaspending.gov/docs, 키 없음) — POST /api/v2/search/spending_by_transaction/.
  12-08 탐침(#1560·#1561): robots.txt 없음(404 — 허용), HTTP 200, 거래 줄 칸 'Action Date'(YYYY-MM-DD)·'Transaction Amount'(숫자)·
  'Mod'·'Award ID'·'Recipient Name'·'Awarding Agency'·'Awarding Sub Agency'·'Transaction Description'·'generated_internal_id'.
- 받는 곳 이름 낱말마다 계약·보조금·대출 묶음(형식 코드가 같은 묶음끼리만 한 번에 물을 수 있다)으로 최근 WINDOW_DAYS일 거래를 묻는다.
  받는 곳 이름은 출입처 이름 규칙(us_osha_watch.RULES — beat_of)으로 다시 거른다.
- 등급: 보조금·대출 — 감액(음수) A, 새 지급(변경 번호 0)·증액 B. 계약 — 1천만 달러 이상 B, 100만 달러 넘는 감액 B, 나머지 C.
- 첫 실행은 기준선(거래일 14일 안은 올림 — AGENTS.md). 거래일이 STALE_DAYS일 넘은 거래가 처음 보이면(늦은 보고) 알리지 않는다.
"""
from __future__ import annotations

import datetime as dt
import json
import re

HOST = "https://api.usaspending.gov"
TX = HOST + "/api/v2/search/spending_by_transaction/"
AWARD_PAGE = "https://www.usaspending.gov/award/{gid}"
UA = {"User-Agent": "seoul-reporting-radar (newsroom research; USAspending public API)", "Content-Type": "application/json"}
TERMS = ["HYUNDAI", "KIA", "MOBIS", "MANDO", "HANKOOK", "NEXEN", "KUMHO", "POSCO", "SEAH", "DONGKUK", "KOREA ZINC", "CRUCIBLE METALS",
         "LS CABLE", "LS ELECTRIC", "GREENLINK", "SUPERIOR ESSEX", "TAIHAN", "DOOSAN", "HANWHA", "QCELLS", "MISSION SOLAR", "OCI ENERGY",
         "HYOSUNG", "LG CHEM", "LOTTE CHEM", "KRATON"]   # 12-08 DL케미칼 미국 자회사 크레이튼
GROUPS = (("계약", ["A", "B", "C", "D"]), ("보조금", ["02", "03", "04", "05"]), ("대출", ["07", "08"]))
FIELDS = ["Award ID", "Mod", "Recipient Name", "Action Date", "Transaction Amount", "Transaction Description", "Awarding Agency",
          "Awarding Sub Agency", "Award Type", "generated_internal_id"]
WINDOW_DAYS = 45
STALE_DAYS = 60
PAGE = 100
MAX_PAGES = 3
PAUSE = 2.0
TIMEOUT = 60
RETRY_WAIT = 10.0
RETRY_BUDGET = 3
RETRY_ERRORS = ("ConnectionError", "ReadTimeout", "ConnectTimeout", "Timeout", "SSLError", "ChunkedEncodingError")
BIG_CONTRACT = 10_000_000
BIG_CUT = -1_000_000


class Throttled(RuntimeError):
    pass


def body(codes, term, today, page=1):
    return {"filters": {"award_type_codes": codes, "recipient_search_text": [term],
                        "time_period": [{"start_date": (today - dt.timedelta(days=WINDOW_DAYS)).isoformat(), "end_date": today.isoformat()}]},
            "fields": FIELDS, "page": page, "limit": PAGE, "sort": "Action Date", "order": "desc"}


def amount(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def search(post, sleep, term, codes, today, retries=None):
    """낱말 하나·묶음 하나 → 거래 줄(최대 MAX_PAGES쪽). 실패는 예외, 429는 한 번 쉬고 다시 — 또 429면 Throttled."""
    rows = []
    for page in range(1, MAX_PAGES + 1):
        if page > 1:
            sleep(PAUSE)
        data = json.dumps(body(codes, term, today, page))
        try:
            r = post(TX, data=data, headers=UA, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            # 12-23 운영: 'POSCO 계약' 묶음 하나가 연결 끊김으로 그 실행 미확인 — 연결·시간 초과는 한 번만 쉬었다 다시 묻는다
            # 원천이 통째로 내려간 날 실행이 묶음마다 두 배로 길어지지 않게, 다시 묻기는 한 실행에 RETRY_BUDGET번까지만
            if type(e).__name__ not in RETRY_ERRORS or (retries is not None and retries[0] <= 0):
                raise
            if retries is not None:
                retries[0] -= 1
            sleep(RETRY_WAIT)
            r = post(TX, data=data, headers=UA, timeout=TIMEOUT)
        if r.status_code == 429:
            sleep(60)
            r = post(TX, data=data, headers=UA, timeout=TIMEOUT)
            if r.status_code == 429:
                raise Throttled("HTTP 429")
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        try:
            doc = json.loads(r.text)
        except ValueError as e:
            raise RuntimeError("JSON 아님") from e
        res = doc.get("results") if isinstance(doc, dict) else None
        if not isinstance(res, list):
            raise RuntimeError("results 없음")
        rows += [x for x in res if isinstance(x, dict)]
        if not (doc.get("page_metadata") or {}).get("hasNext"):
            break
    return rows


def transactions(post, sleep, beat_of, today, terms=None, start=0):
    """출입처 이름 규칙에 맞는 거래 줄 → (사실 줄, 원천 상태). start: 묶음 목록을 돌리는 시작 자리(호출 제한으로 멈춘 자리부터)."""
    check = {"source": "미국 연방 지출(USAspending) 계약·보조금·대출", "status": "ok", "returned": 0}
    out, errors, dropped = {}, [], 0
    retries = [RETRY_BUDGET]
    tl = terms or TERMS
    plan = [(t, g, c) for t in tl for g, c in GROUPS]
    plan = plan[start % len(plan):] + plan[:start % len(plan)]
    for i, (term, group, codes) in enumerate(plan):
        if i:
            sleep(PAUSE)
        try:
            got = search(post, sleep, term, codes, today, retries)
        except Throttled:
            errors.append(f"호출 제한(HTTP 429) — {term} {group}부터 {len(plan) - i}묶음은 다음 실행")
            check["next"] = (start + i) % len(plan)
            break
        except Exception as e:  # noqa: BLE001
            errors.append(f"{term} {group} {str(e)[:40] or type(e).__name__}")
            continue
        for x in got:
            company = beat_of(str(x.get("Recipient Name") or ""))
            if not company:
                dropped += 1
                continue
            row = fact(x, group, company)
            if row:
                out.setdefault(row["id"], row)
    check["returned"] = len(out)
    check["dropped"] = dropped
    if errors:
        check.update(status="failed" if len(errors) >= len(plan) else "partial", error="; ".join(errors[:3]))
    return list(out.values()), check


def fact(x, group, company):
    gid = str(x.get("generated_internal_id") or "").strip()
    day = str(x.get("Action Date") or "")[:10]
    amt = amount(x.get("Transaction Amount"))
    if not gid or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or amt is None:
        return None
    mod = str(x.get("Mod") or "").strip()
    first = mod in ("", "0", "00", "000")
    if group in ("보조금", "대출"):
        tier = "A" if amt < 0 else "B"
        kind = "감액(음수 의무액)" if amt < 0 else "새 지급" if first else "증액·변경"
    else:
        tier = "B" if amt >= BIG_CONTRACT or amt <= BIG_CUT else "C"
        kind = "감액" if amt < 0 else "새 계약" if first else "변경"
    agency = " / ".join(v for v in (str(x.get("Awarding Agency") or "").strip(), str(x.get("Awarding Sub Agency") or "").strip()) if v)
    desc = re.sub(r"\s+", " ", str(x.get("Transaction Description") or "")).strip()[:300]
    return {"id": f"usasp:{gid}:{mod or '0'}:{day}:{int(round(amt))}", "source": "usasp", "state": "미국", "company": company,
            "facility": str(x.get("Recipient Name") or "")[:160], "noticeType": f"연방 {group} {kind} {amt:+,.0f}달러(거래일 {day})",
            "posted": day, "tier": tier, "group": group, "amount": amt, "awardId": str(x.get("Award ID") or "")[:60], "mod": mod,
            "reason": f"{agency or '기관 미기재'} · 지급 번호 {x.get('Award ID') or '?'}" + (f" · 변경 {mod}" if mod else "") + (f" · 거래 설명 「{desc}」" if desc else ""),
            "url": AWARD_PAGE.format(gid=gid)}


def stale(x, now):
    return bool(x.get("posted") and x["posted"] < (now.date() - dt.timedelta(days=STALE_DAYS)).isoformat())
