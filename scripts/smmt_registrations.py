"""영국 SMMT 월간 신차 등록(브랜드별) — 현대·기아·제네시스 등 출입처 브랜드 줄(kr_stats_watch가 부른다).

- 원천: SMMT 차량 등록 화면(아래 PAGE, 공개 화면). 실행마다 robots.txt를 확인하고(옛 robotparser·RFC 9309 모두 허용일 때만),
  막거나 못 읽으면 부르지 않고 미확인으로 남긴다.
- 화면 표(12-18 탐침): '<달> By Brand' 표(브랜드 | 올해 대수 | 점유율 | 작년 대수 | 점유율 | 증감률, 약 60줄)와 'YEAR-TO-DATE' 표,
  연료별 표(머리 둘째 줄 '2026 | 2025 | % change …', 끝 줄 TOTAL = 시장 전체).
- SMMT는 다음 달 4~6일(영국 오전)에 낸다(Key press dates: 2026-11 → 12-04 금). kr-stats 평일 07:30 실행이 그다음 날 읽는다.
- 증감률·점유율은 SMMT가 적은 값 그대로(다시 계산하지 않음). 등록 대수는 판매·출고와 다르다.
"""
from __future__ import annotations

import datetime as dt
import html as html_lib
import re

import robots_rfc

PAGE = "https://www.smmt.co.uk/vehicle-data/car-registrations/"
ROBOTS = "https://www.smmt.co.uk/robots.txt"
SOURCE = "영국 SMMT 신차 등록(브랜드별)"
MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august", "september",
                                      "october", "november", "december"), 1)}
MIN_BRAND_ROWS = 20          # 브랜드 표는 60줄 안팎 — 연료·구매자·모델 10위 표(6~11줄)와 가른다
KEEP_MONTHS = 36


def _cells(row):
    cells = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row, re.I | re.S)
    return [re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in cells]


def _num(s):
    s = str(s or "").replace(",", "").replace("%", "").strip()
    if not re.fullmatch(r"-?\d+(?:\.\d+)?", s):
        return None
    v = float(s)
    return int(v) if v.is_integer() and "." not in s else v


def _tables(page):
    out = []
    for t in re.findall(r"<table\b.*?</table>", page or "", re.I | re.S):
        rows = [_cells(r) for r in re.findall(r"<tr\b.*?</tr>", t, re.I | re.S)]
        if rows:
            out.append(rows)
    return out


def _month_of(rows):
    head = " ".join(" ".join(r) for r in rows[:2]).lower()
    return next((n for name, n in MONTHS.items() if re.search(rf"\b{name}\b", head)), None)


def _year_of(rows):
    for r in rows[:3]:
        for c in r:
            m = re.fullmatch(r"(20\d\d)", c.strip())
            if m:
                return int(m.group(1))
    return None


def _brand_rows(rows):
    """브랜드 | 대수 | 점유율 | 작년 대수 | 작년 점유율 | 증감률 줄만(숫자 칸이 맞는 줄)."""
    out = {}
    for r in rows:
        if len(r) < 6 or not r[0] or _num(r[1]) is None:
            continue
        name = r[0].strip()
        if re.fullmatch(r"(?i)total|others?", name):
            continue
        out[name] = {"units": _num(r[1]), "share": _num(r[2]), "prior": _num(r[3]), "priorShare": _num(r[4]), "change": _num(r[5])}
    return out


def _rank(brands):
    order = sorted(brands, key=lambda b: -(brands[b]["units"] or 0))
    return {b: i for i, b in enumerate(order, 1)}


def parse(page, now):
    """화면 → {'period','brands','ytd','total','brandCount'} 또는 None(표 꼴이 바뀜·달을 못 읽음)."""
    tables = _tables(page)
    month_tab = ytd_tab = None
    for rows in tables:
        if len(rows) < MIN_BRAND_ROWS:
            continue
        head = " ".join(rows[0]).lower()
        if "year-to-date" in head or "year to date" in head or "ytd" in head:
            ytd_tab = ytd_tab or rows
        elif _month_of(rows):
            month_tab = month_tab or rows
    if not month_tab:
        return None
    month = _month_of(month_tab)
    # 시장 전체: 같은 달 머리의 작은 표(연료별) 끝 줄 TOTAL — 올해 | 작년 | 증감률
    total, year = None, _year_of(month_tab)
    for rows in tables:
        if len(rows) >= MIN_BRAND_ROWS or _month_of(rows) != month:
            continue
        year = year or _year_of(rows)
        tot = next((r for r in rows if r and re.fullmatch(r"(?i)total", r[0].strip()) and len(r) >= 4 and _num(r[1]) is not None), None)
        if tot and total is None:
            total = {"units": _num(tot[1]), "prior": _num(tot[2]), "change": _num(tot[3])}
    if not year:   # 해가 안 적혔으면 지금보다 앞선 가장 가까운 그 달
        year = now.year if month < now.month or (month == now.month and now.day > 20) else now.year - 1
    brands = _brand_rows(month_tab)
    if not brands:
        return None
    rank = _rank(brands)
    for b in brands:
        brands[b]["rank"] = rank[b]
    ytd = _brand_rows(ytd_tab) if ytd_tab else {}
    return {"period": f"{year:04d}-{month:02d}", "brands": brands, "ytd": ytd, "total": total, "brandCount": len(brands),
            "models": _top_models(tables)}


MODEL_BRANDS = ("kia", "hyundai", "genesis", "kgm", "ssangyong")


def _top_models(tables):
    """10위 표(달·연초부터·전기차)에서 출입처 브랜드 모델 줄 — [순위, '브랜드 모델', 대수]. 이름은 SMMT 표기 그대로."""
    out = []
    for rows in tables:
        if len(rows) >= MIN_BRAND_ROWS or not rows:
            continue
        head = " ".join(rows[0]).lower()
        kind = "bev" if "bev" in head else "ytd" if ("year-to-date" in head or "year to date" in head) else "month" if _month_of(rows) else None
        if not kind:
            continue
        for r in rows[1:]:
            if len(r) < 3 or not re.fullmatch(r"\d{1,2}", r[0].strip()) or _num(r[2]) is None:
                continue
            name = re.sub(r"\s+", " ", r[1]).strip()
            if name.lower().split(" ")[0] in MODEL_BRANDS:
                out.append({"list": kind, "rank": int(r[0]), "name": name, "units": _num(r[2])})
    return out


def robots_ok(http):
    """True 허용 · False 막음 · None 못 읽음(그때는 부르지 않는다). 4xx(406·429 빼고)는 robots 없음 = 허용."""
    r, err = http.call("GET", ROBOTS, ok=tuple(range(200, 600)), headers={"User-Agent": "seoul-reporting-radar/1.0 (+reporter research)",
                                                                       "Accept": "text/plain, */*;q=0.8"})
    if err or r is None:
        return None
    if 400 <= r.status_code < 500 and r.status_code not in (406, 429):
        return True
    if r.status_code != 200:
        return None
    return robots_rfc.allowed_both(r.text, robots_rfc.OUR_AGENTS, PAGE)


def collect(cfg, now, previous, http):
    """(달별 기록, 원천 상태). 지난 달 기록은 이어 쌓는다(화면은 최신 달만 보여 준다)."""
    months = dict((previous or {}).get("smmtMonths") or {})
    check = {"source": SOURCE, "status": "ok", "read": 0, "months": len(months), "latest": max(months) if months else None}
    allowed = robots_ok(http)
    if allowed is not True:
        return months, {**check, "status": "failed" if allowed is None else "blocked",
                        "error": "robots.txt 못 읽음 — 부르지 않음" if allowed is None else "robots.txt가 막음 — 읽지 않음"}
    r, err = http.call("GET", PAGE)
    if err:
        return months, {**check, "status": "failed", "error": err}
    got = parse(r.text, now)
    if not got:
        return months, {**check, "status": "failed", "error": "브랜드 표를 못 찾음(화면 꼴 바뀜?)"}
    p = got.pop("period")
    old = months.get(p) or {}
    months[p] = {**got, "url": PAGE, "seenAt": old.get("seenAt") or now.isoformat(timespec="seconds")}
    keep = sorted(months)[-KEEP_MONTHS:]
    months = {k: months[k] for k in keep}
    return months, {**check, "read": 1, "months": len(months), "latest": max(months), "brands": got["brandCount"]}


def _pct(v):
    return "?" if v is None else f"{v:+.1f}%".replace("+0.0%", "0.0%")


def _units(v):
    return "?" if v is None else f"{v:,}"


def _find(table, brand, aliases=()):
    """표의 브랜드 이름은 'Kia'·'KIA'처럼 대소문자가 섞인다 — 소문자로 맞추고 별칭(KGM ↔ SsangYong)도 본다."""
    names = {brand.lower(), *(a.lower() for a in aliases)}
    return next((v for k, v in (table or {}).items() if k.strip().lower() in names), None)


def event(months, period, cfg, now):
    """그 달 출입처 브랜드 한 줄(현대·기아·제네시스…) — 주요 브랜드 증감률이 bigChangePct 이상이면 B, 아니면 C."""
    m = months.get(period) or {}
    rows, big, companies, ytd = [], False, [], []
    for brand, spec in (cfg.get("brands") or {}).items():
        b = _find(m.get("brands"), brand, spec.get("aliases", ()))
        if not b:
            continue
        share = ""
        if b.get("share") is not None:
            share = f", 점유율 {b['share']}%" + (f"←{b['priorShare']}%" if b.get("priorShare") is not None else "")
        rows.append(f"{spec['label']} {_units(b['units'])}대(전년 같은 달 {_units(b['prior'])}대 대비 {_pct(b['change'])}{share}, {b.get('rank')}위)")
        companies.append(spec["company"])
        major = brand in cfg.get("majorBrands", [])
        if major and b.get("change") is not None and abs(b["change"]) >= cfg.get("bigChangePct", 15):
            big = True
        y = _find(m.get("ytd"), brand, spec.get("aliases", ()))
        if major and y:
            ytd.append(f"{spec['label']} {_units(y['units'])}대({_pct(y['change'])})")
    if not rows:
        return None
    tot = m.get("total") or {}
    market = f" · 시장 전체 {_units(tot.get('units'))}대({_pct(tot.get('change'))})" if tot.get("units") else ""
    ytd_txt = f" · 1~{int(period[5:])}월 {'·'.join(ytd)}" if ytd else ""
    label = {"month": f"{int(period[5:])}월", "ytd": f"1~{int(period[5:])}월", "bev": f"전기차 {int(period[5:])}월"}
    top = [f"{label.get(x['list'], x['list'])} {x['name']} {x['rank']}위({_units(x['units'])}대)" for x in (m.get("models") or [])]
    top_txt = f" · 10위 안 모델: {' · '.join(top)}" if top else ""
    return {"id": f"smmt:{period}", "kind": "해외 신차 등록", "signal": "영국 월간", "tier": "B" if big else "C", "period": period,
            "company": "·".join(dict.fromkeys(companies)), "keyword": "영국", "url": PAGE, "detectedAt": now.isoformat(timespec="seconds"),
            "text": f"영국 SMMT {period} 신차 등록: {' · '.join(rows)}{market}{ytd_txt}{top_txt}"}


def fresh_first_run(period, now, days=14):
    """감시 첫 실행(기준선)이라도 그 달 발표(다음 달 4일께)가 14일 안이면 새 항목으로 올린다(AGENTS: 첫 실행 14일 규칙)."""
    y, mth = int(period[:4]), int(period[5:7])
    pub = dt.date(y + (mth == 12), mth % 12 + 1, 4)
    return 0 <= (now.date() - pub).days <= days
