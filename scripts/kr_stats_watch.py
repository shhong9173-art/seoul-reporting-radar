"""국내 월간 통계 감시: 한국은행 ECOS 품목별 물가지수, KOSIS(철강협회 철강 생산·광공업동향 품목), KAIDA 수입 승용차 브랜드별 신규등록,
현대차·기아 IR 모델별·해외 공장별 월간 판매 엑셀(carsales.py), 영국 SMMT 월간 신차 등록 브랜드별(smmt_registrations.py, 12-18).

- 같은 계열(같은 품목·같은 지수 기준·같은 단위) 안에서만 비교한다. 지수 기준(2020=100, 2022.12=100)이 다른 품목끼리 비교하지 않는다.
- 새 달 수치가 처음 보이면 그 달 기준으로 신호를 만든다: '그 달(값) 이후 최고/최저 — N개월 만'(12개월 이상), 전년 같은 달 대비 큰 변동,
  전년 대비 N개월 연속 증가·감소, KAIDA 출입처 브랜드 순위 변화. '역대'는 판정하지 않는다(조회 범위만).
- 결과는 기자 전용 저장소(kr-stats)로만. 공개 로그는 건수만. 조회 실패·미설정은 0건이 아니다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KST = dt.timezone(dt.timedelta(hours=9))
SCHEMA = "kr_stats/v1"
CONFIG = ROOT / "data" / "kr_stats.json"
HS6_DIGEST = ROOT / "digests" / "customs_hs6_latest.json"   # customs_hs6.py(평일 09:10)가 저장소에 남기는 HS6 월별 — 여기서는 API를 다시 부르지 않는다
HS6_MIN_KUSD = 5000   # 마지막 달 500만달러 미만 계열은 신호를 만들지 않는다(작은 품목의 '최고'는 잡음)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
ECOS_API = "https://ecos.bok.or.kr/api/StatisticSearch"
KOSIS_API = "https://kosis.kr/openapi/Param/statisticsParameterData.do"
CENSUS_API = "https://api.census.gov/data/timeseries/intltrade/imports/hs"
KOREA = "5800"  # Census country code: KOREA, SOUTH (probe 2026-10-28)
KAIDA_PAGE = "https://www.kaida.co.kr/ko/statistics/NewRegistList.do"
KAIDA_API = "https://www.kaida.co.kr/ko/statistics/NewRegistListAjax.do"
KEEP_POINTS = 60
EVENT_KEEP_DAYS = 400


def now_kst():
    return dt.datetime.now(KST)


class Http:
    def __init__(self, session=None, sleep=time.sleep, gap=0.5):
        if session is None:
            import requests
            session = requests.Session()
        self.s, self.sleep, self.gap = session, sleep, gap

    def call(self, method, url, *, timeout=40, ok=(200,), **kw):
        kw.setdefault("headers", UA)
        for attempt in (1, 2):
            try:
                r = self.s.request(method, url, timeout=timeout if attempt == 1 else 70, **kw)
            except Exception as e:  # noqa: BLE001 — 미확인
                self.sleep(self.gap)
                if attempt == 1 and type(e).__name__ in ("ReadTimeout", "ConnectTimeout", "ConnectionError"):
                    self.sleep(5.0)
                    continue
                return None, type(e).__name__
            self.sleep(self.gap)
            if r.status_code not in ok:
                return None, f"HTTP {r.status_code}"
            return r, None
        return None, "error"


def ym(s):
    s = re.sub(r"[^\d]", "", str(s or ""))
    return f"{s[:4]}-{s[4:6]}" if len(s) >= 6 else None


def prev_ym(p, n=1):
    y, m = int(p[:4]), int(p[5:7]) - n
    while m <= 0:
        y, m = y - 1, m + 12
    return f"{y:04d}-{m:02d}"


def months_between(a, b):
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


# ---------- sources ----------

def ecos_series(s, key, since, now, http):
    start, end = since.replace("-", ""), now.strftime("%Y%m")
    r, err = http.call("GET", f"{ECOS_API}/{key}/json/kr/1/2000/{s['stat']}/M/{start}/{end}/{s['item']}")
    if err:
        raise RuntimeError(err)
    body = r.json()
    if "StatisticSearch" not in body:
        res = body.get("RESULT") or {}
        raise RuntimeError(f"{res.get('CODE', '응답 형식')} {res.get('MESSAGE', '')}".strip()[:120])
    rows = body["StatisticSearch"].get("row") or []
    if s.get("variant"):
        rows = [x for x in rows if x.get("ITEM_CODE2") == s["variant"]]
    pts = [{"p": ym(x.get("TIME")), "v": num(x.get("DATA_VALUE"))} for x in rows]
    unit = (rows[-1].get("UNIT_NAME") if rows else "") or ""
    name = (rows[-1].get("ITEM_NAME1") if rows else "") or ""
    return [p for p in pts if p["p"] and p["v"] is not None], unit, name


def kosis_series(s, key, since, now, http):
    r, err = http.call("GET", KOSIS_API, params={"method": "getList", "apiKey": key, "itmId": s["itm"], "objL1": s["obj"], "format": "json",
                                                 "jsonVD": "Y", "prdSe": "M", "startPrdDe": since.replace("-", ""), "endPrdDe": now.strftime("%Y%m"),
                                                 "orgId": s["org"], "tblId": s["tbl"]}, timeout=60)
    if err:
        raise RuntimeError(err)
    body = r.json()
    if isinstance(body, dict):
        raise RuntimeError(f"{body.get('err', '')} {body.get('errMsg', '응답 형식')}".strip()[:120])
    rows = [x for x in body if str(x.get("ITM_ID")) == s["itm"]]
    pts = [{"p": ym(x.get("PRD_DE")), "v": num(x.get("DT"))} for x in rows]
    unit = (rows[-1].get("UNIT_NM") if rows else "") or ""
    name = (f"{rows[-1].get('C1_NM')} {rows[-1].get('ITM_NM')}" if rows else "") or ""
    return [p for p in pts if p["p"] and p["v"] is not None], unit, name


def parse_kaida(text):
    """Brand rows of the 'brand monthly summary' table: name, this month, share, … ; Total row. None if the month is not published."""
    try:
        html = json.loads(text).get("statisticsPopup") or ""
    except ValueError:
        return None
    brands = {}
    for name, cells in re.findall(r"detailViewClick\('\d+'\);\">([^<]+)</a></td>(.*?)</tr>", html, re.S):
        vals = re.findall(r"<td[^>]*>([^<]*)</td>", cells)
        if vals:
            brands[name.strip()] = {"units": num(vals[0]) or 0, "share": num(vals[1]) if len(vals) > 1 else None}
    total = re.search(r">\s*Total\s*</td>\s*<td[^>]*>([^<]*)</td>", html)
    tot = num(total.group(1)) if total else sum(b["units"] for b in brands.values())
    if not brands or not tot:
        return None
    return {"total": tot, "brands": brands}


def kaida(cfg, now, previous, http):
    kc = cfg["kaida"]
    months = dict((previous or {}).get("kaidaMonths") or {})
    latest_try = prev_ym(f"{now.year:04d}-{now.month:02d}")
    want = [prev_ym(latest_try, i) for i in range(kc.get("months", 49))]
    if not months:
        todo = want  # first run: back-fill
    else:
        # the newest month (re-read until published), the month before (KAIDA revises), and any gap after the last stored month
        todo = list(dict.fromkeys([latest_try, prev_ym(latest_try), *[p for p in want if p > max(months)]]))
    http.call("GET", KAIDA_PAGE)
    hdr = {**UA, "X-Requested-With": "XMLHttpRequest", "Referer": KAIDA_PAGE}
    got, err, missing = 0, None, []
    for p in todo:
        r, e = http.call("POST", KAIDA_API, headers=hdr, data={"searchStart": p.replace("-", ""), "searchEnd": "", "programId": "117",
                                                              "layId": "NewBrandSummary", "regionId": "", "buytypeId": ""})
        if e:
            err = e
            if p == latest_try:
                continue
            break
        t = parse_kaida(r.text)
        if t is None:
            missing.append(p)
            continue
        months[p] = t
        got += 1
    keep = sorted(months)[-kc.get("months", 49):]
    months = {p: months[p] for p in keep}
    status = "failed" if err and not got and not months else ("partial" if err else "ok")
    check = {"source": "KAIDA 수입 승용차 신규등록", "status": status, "read": got, "months": len(months),
             "latest": max(months) if months else None, **({"error": err} if err else {}),
             **({"notPublished": missing[:3]} if missing else {})}
    return months, check


# ---------- signals ----------

def census_series(s, key, since, now, http):
    """US general imports from Korea, monthly value (GEN_VAL_MO, USD) → million USD. One call per HS code."""
    r, err = http.call("GET", CENSUS_API, params={"get": "GEN_VAL_MO,CTY_CODE,I_COMMODITY", "time": f"from {since}",
                                                  "CTY_CODE": KOREA, "COMM_LVL": s.get("level", "HS4"), "I_COMMODITY": s["hs"], "key": key}, timeout=60)
    if err:
        raise RuntimeError(err)
    text = (r.text or "").strip()
    if not text:
        raise RuntimeError("값 없음")
    try:
        rows = r.json()
    except ValueError:
        raise RuntimeError("JSON 아님(키 확인 필요)")
    if not isinstance(rows, list) or len(rows) < 2 or "time" not in rows[0] or "GEN_VAL_MO" not in rows[0]:
        raise RuntimeError("응답 형식")
    head = rows[0]
    it, iv, ic = head.index("time"), head.index("GEN_VAL_MO"), head.index("CTY_CODE")
    pts = []
    for x in rows[1:]:
        v = num(x[iv])
        if x[ic] == KOREA and v is not None:
            pts.append({"p": ym(x[it]), "v": round(v / 1e6, 2)})
    return [p for p in pts if p["p"]], "백만달러", f"US Census 수입 {s.get('level', 'HS4')} {s['hs']} · KOREA, SOUTH · GEN_VAL_MO"


def num_text(v):
    """값 그대로(천 단위 쉼표, 소수는 있는 만큼). ':,g'는 유효숫자 6자리라 12-13 화면에 하이브리드 승용차 수출 전년 같은 달이
    '1.22857e+06'(천달러)으로 찍히고 끝자리도 깎였다."""
    return f"{v:,.4f}".rstrip("0").rstrip(".") if isinstance(v, float) else f"{v:,}"


def series_signals(pts, rules, yoy_pct):
    """pts oldest→newest. Statements about the newest month only, each with the dates and values it rests on."""
    if len(pts) < 2:
        return {}, []
    cur = pts[-1]
    by = {p["p"]: p["v"] for p in pts}
    prev = pts[-2]
    ly = by.get(prev_ym(cur["p"], 12))
    # 12-12 운영: 둘째 자리로 반올림해 저장하고(271.25) 화면이 다시 첫째 자리로 반올림하자(+271.3%) 같은 줄의 신호 글(+271.2%, 원값 271.246)과
    # 0.1이 어긋났다(美 수입 한국산 열연강판). 처음부터 원값을 첫째 자리로 한 번만 반올림해 저장하고, 신호 글도 그 값을 쓴다.
    mom = round((cur["v"] - prev["v"]) / prev["v"] * 100, 1) if prev["v"] else None
    yoy = round((cur["v"] - ly) / ly * 100, 1) if ly else None
    out = []
    gap = rules.get("recordGapMonths", 12)
    for high in (True, False):
        word = "최고" if high else "최저"
        prior = next((p for p in reversed(pts[:-1]) if (p["v"] >= cur["v"] if high else p["v"] <= cur["v"])), None)
        if prior is None and months_between(pts[0]["p"], cur["p"]) >= gap:
            out.append({"kind": f"조회 범위 {word}", "text": f"{pts[0]['p']} 이후 {word}(조회 범위 안)"})
        elif prior is not None and months_between(prior["p"], cur["p"]) >= gap:
            n = months_between(prior["p"], cur["p"])
            same = prior["v"] == cur["v"]
            out.append({"kind": f"{word}(기간)", "text": f"{prior['p']}({num_text(prior['v'])}) 이후 {word} — {n}개월 만" + (" (그 달과 같은 값)" if same else "")})
    if yoy is not None and abs(yoy) >= yoy_pct:
        out.append({"kind": "전년 대비 큰 변동", "text": f"전년 같은 달({prev_ym(cur['p'], 12)}, {num_text(ly)}) 대비 {yoy:+.1f}%"})
    streak, sign = 0, None
    for p in reversed(pts):
        base = by.get(prev_ym(p["p"], 12))
        if not base:
            break
        s = 1 if p["v"] > base else -1 if p["v"] < base else 0
        if s == 0 or (sign is not None and s != sign):
            break
        sign, streak = s, streak + 1
    if streak >= rules.get("streakMonths", 6):
        out.append({"kind": "연속 증감", "text": f"전년 같은 달 대비 {streak}개월 연속 {'증가' if sign > 0 else '감소'}"})
    hi = max(pts, key=lambda p: p["v"])
    lo = min(pts, key=lambda p: p["v"])
    return {"period": cur["p"], "value": cur["v"], "prev": prev["v"], "mom": mom, "lastYear": ly, "yoy": yoy,
            "high": hi, "low": lo, "span": [pts[0]["p"], cur["p"]]}, out


def kaida_signals(months, cfg, rules):
    """Rank and record statements for beat brands in the newest month."""
    if not months:
        return [], []
    beats = cfg["kaida"]["beats"]
    order = sorted(months)
    cur_p = order[-1]
    cur = months[cur_p]
    rank = {b: i + 1 for i, (b, _) in enumerate(sorted(cur["brands"].items(), key=lambda kv: -kv[1]["units"]))}
    prev = months.get(prev_ym(cur_p))
    prank = {b: i + 1 for i, (b, _) in enumerate(sorted(prev["brands"].items(), key=lambda kv: -kv[1]["units"]))} if prev else {}
    rows, out = [], []
    for brand in [*beats, *cfg["kaida"].get("watch", [])]:
        if brand not in cur["brands"]:
            continue
        pts = [{"p": p, "v": months[p]["brands"].get(brand, {}).get("units")} for p in order]
        pts = [x for x in pts if x["v"] is not None]
        summary, sig = series_signals(pts, rules, 30) if len(pts) >= 2 else ({}, [])
        r = {"brand": brand, "beat": beats.get(brand), "units": cur["brands"][brand]["units"], "share": cur["brands"][brand]["share"],
             "rank": rank.get(brand), "prevRank": prank.get(brand), **{k: summary.get(k) for k in ("mom", "yoy", "lastYear", "high", "low", "span")}}
        rows.append(r)
        if brand not in beats:
            continue
        # a non-beat brand passing a beat brand this month
        overt = sorted(((other, orank) for other, orank in rank.items()
                        if other not in beats and other in prank and brand in prank and orank < rank[brand] and prank[other] > prank[brand]),
                       key=lambda t: t[1])
        # 12-12 운영: 'Honda 순위 15위 → 25위'와 '순위 역전: Honda 15위 → 25위 — …10곳이 앞섬', 'Volkswagen 순위 8위 → 9위'와
        # '순위 역전: Porsche 7위 · Volkswagen 9위 — 직전 달은 Volkswagen 8위 · Porsche 9위'가 같은 순위 이동을 두 번 적었다 —
        # 역전 줄이 순위 이동을 다 담으면(여럿을 한 줄로 묶었거나, 내려간 칸 수만큼 앞선 곳이 다 적혔으면) 순위 변화 줄은 뺀다
        drop = (r["rank"] or 0) - (r["prevRank"] or 0)
        moved_in_overtake = bool(overt) and (len(overt) > 2 or drop == len(overt))
        move_top = False
        if r["prevRank"] and r["rank"] != r["prevRank"]:
            # 출입처 두 브랜드가 순위를 맞바꾸면 한 줄(올라간 쪽 이름으로) — 11-03: BMW 2→3위·벤츠 3→2위가 B 두 줄
            mate = next((b for b in beats if b != brand and b in rank and b in prank
                         and rank[b] == r["prevRank"] and prank[b] == r["rank"]), None)
            if mate and r["rank"] > r["prevRank"]:
                pass  # 내려간 쪽은 올라간 쪽 줄에 함께 적는다
            else:
                text = f"{brand} 순위 {r['prevRank']}위 → {r['rank']}위({prev_ym(cur_p)} → {cur_p})"
                if mate:
                    text = f"순위 맞바꿈: {brand} {r['prevRank']}위 → {r['rank']}위 · {mate} {prank[mate]}위 → {rank[mate]}위({prev_ym(cur_p)} → {cur_p})"
                if moved_in_overtake and not mate:
                    move_top = min(r["rank"], r["prevRank"]) <= 3  # 역전 줄이 그 무게를 넘겨받는다
                else:
                    out.append({"brand": brand, "kind": "순위 변화", "text": text, "top": min(r["rank"], r["prevRank"]) <= 3})
        for s in sig:
            if s["kind"] in ("조회 범위 최고", "조회 범위 최저", "최고(기간)", "최저(기간)", "전년 대비 큰 변동"):
                out.append({"brand": brand, "kind": s["kind"], "text": f"{brand} 신규등록 {r['units']:,.0f}대 · {s['text']}", "top": s["kind"] != "전년 대비 큰 변동"})
        if len(overt) > 2:
            # 12-01: Honda 15위 → 25위(11월 4대)에 '순위 역전' 줄이 11개(Jeep·Lincoln·…·Ford 하나씩) — 셋 넘으면 한 줄로
            names = "·".join(f"{o} {r_}위" for o, r_ in overt[:3]) + (f" 외 {len(overt) - 3}곳" if len(overt) > 3 else "")
            out.append({"brand": brand, "kind": "순위 역전",
                        "text": f"순위 역전: {brand} {prank[brand]}위 → {rank[brand]}위({cur_p}) — 직전 달 {brand}보다 아래였던 {len(overt)}곳({names})이 앞섬",
                        "top": rank[brand] <= 5 or move_top})
        else:
            for other, orank in overt:
                out.append({"brand": brand, "kind": "순위 역전", "text": f"순위 역전: {other} {orank}위 · {brand} {rank[brand]}위({cur_p}) — 직전 달은 {brand} {prank[brand]}위 · {other} {prank[other]}위",
                            "top": rank[brand] <= 5 or move_top})
    return sorted(rows, key=lambda r: r["rank"] or 99), out


# ---------- run ----------

def hs6_series(cfg, digest):
    """관세청 HS6 월별(저장소 digests/customs_hs6_latest.json) → [(계열 설정, 점들, 단위, 이름)].
    12-01: 기자가 쓴 '고압 전선(HS 854460) 10월 수출 월간 최대·미국향 116%↑'(11-26 패키지) 꼴을 오늘의 레이더 '월간 통계'로 — 수출(전체·미국향),
    수입(철강재·HDPE 전체·중국산). 값은 천달러."""
    beats_by = cfg.get("hs6Beats") or {}
    words_by = cfg.get("hs6Words") or {}
    out = []
    for x in (digest or {}).get("items") or []:
        if not isinstance(x, dict) or not x.get("hs6"):
            continue
        code = str(x["hs6"])
        beats = next((v for k, v in sorted(beats_by.items(), key=lambda kv: -len(kv[0])) if code.startswith(k)), [])
        word = next((v for k, v in sorted(words_by.items(), key=lambda kv: -len(kv[0])) if code.startswith(k)), None)
        bc = x.get("byCountry") or {}
        variants = [("export", "all", x.get("monthly"), "수출")]
        if x.get("watchImport"):
            variants.append(("import", "all", x.get("monthly"), "수입"))
        if (bc.get("US") or {}).get("monthly"):
            variants.append(("export", "us", bc["US"]["monthly"], "미국향 수출"))
        if (bc.get("CN") or {}).get("monthly"):
            variants.append(("import", "cn", bc["CN"]["monthly"], "중국산 수입"))
        for flow, cc, mon, word_ in variants:
            pts = []
            for m, v in sorted((mon or {}).items()):
                val = num((v or {}).get(f"{flow}Usd"))
                if val is not None and ym(m):
                    pts.append({"p": ym(m), "v": round(val / 1000, 1)})
            if len(pts) < 13 or pts[-1]["v"] < HS6_MIN_KUSD:
                continue
            out.append(({"id": f"hs6-{code}-{cc}-{flow}", "label": f"HS{code} {x.get('label')} {word_}", "beats": beats, "kind": "customs", "yoyPct": 30,
                         **({"keyword": word} if word else {})},
                        pts, "천달러", f"관세청 품목별 수출입실적(HS6·월, {SCOPE.get(cc, '국가 전체')})"))
    return out


# 12-12: 미국향·중국산 줄의 출처에도 '국가 전체'(모든 상대국 합계)가 붙어 미국·중국 한정인지 헷갈렸다.
SCOPE = {"all": "국가 전체", "us": "미국향", "cn": "중국산"}


def load_hs6(path=None):
    try:
        return json.loads(Path(path or HS6_DIGEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def run(cfg, *, now, previous=None, http=None, ecos_key="", kosis_key="", census_key="", car_sales=True, hs6=None, smmt=True):
    http = http or Http()
    stamp = now.isoformat(timespec="seconds")
    rules = cfg.get("signals", {})
    since = cfg.get("since", "2016-01")
    prev_series = {s["id"]: s for s in (previous or {}).get("series", []) if isinstance(s, dict) and s.get("id")}
    keep_from = (now - dt.timedelta(days=EVENT_KEEP_DAYS)).isoformat()
    events = [e for e in (previous or {}).get("events", []) if isinstance(e, dict) and e.get("detectedAt", "") >= keep_from]
    have = {e.get("id") for e in events}
    baseline = previous is None
    series, checks = [], []
    def take(src, s, pts, unit, name):
        pts.sort(key=lambda p: p["p"])
        summary, sig = series_signals(pts, rules, s.get("yoyPct", 10))
        old = prev_series.get(s["id"])
        fresh = not old or (old.get("summary") or {}).get("period") != summary.get("period")
        row = {"id": s["id"], "source": src, "label": s["label"], "officialName": name, "unit": unit, "kind": s.get("kind") or ("trade" if src == "CENSUS" else None),
               "beats": s.get("beats", []), "summary": summary, "signals": sig, "points": pts[-KEEP_POINTS:],
               "updatedAt": stamp if fresh else (old or {}).get("updatedAt", stamp)}
        series.append(row)
        if fresh and not baseline and old is not None:
            for x in sig:
                eid = f"st:{s['id']}:{summary['period']}:{x['kind']}"
                if eid not in have:
                    events.append({"id": eid, "kind": "월간 통계", "signal": x["kind"], "series": s["id"], "period": summary["period"],
                                   "company": "·".join(s.get("beats", [])), "detectedAt": stamp, **({"keyword": s["keyword"]} if s.get("keyword") else {}),
                                   "text": f"{s['label']} {summary['period']} {num_text(summary['value'])}({unit}) · {x['text']}"})
                    have.add(eid)

    for src, items, key, fetch in (("ECOS", cfg.get("ecos", []), ecos_key, ecos_series), ("KOSIS", cfg.get("kosis", []), kosis_key, kosis_series),
                                   ("CENSUS", cfg.get("census", []), census_key, census_series)):
        if not key:
            checks.append({"source": f"{src} 통계", "status": "unset", "error": f"{src}_API_KEY 미설정"})
            series += [{**prev_series[s["id"]], "stale": True} for s in items if s["id"] in prev_series]
            continue
        ok = fails = 0
        errs = []
        for s in items:
            try:
                pts, unit, name = fetch(s, key, since, now, http)
                if not pts:
                    raise RuntimeError("값 없음")
            except Exception as e:  # noqa: BLE001
                fails += 1
                errs.append(f"{s['label']}: {str(e)[:60]}")
                if s["id"] in prev_series:
                    series.append({**prev_series[s["id"]], "stale": True})
                continue
            ok += 1
            take(src, s, pts, unit, name)
        checks.append({"source": f"{src} 통계", "status": "ok" if not fails else ("failed" if not ok else "partial"), "ok": ok, "failed": fails,
                       **({"error": "; ".join(errs[:3])} if errs else {})})
    # 관세청 HS6 월별(12-01) — 저장소 파일을 읽을 뿐 API 호출 없음. 파일이 없거나 깨지면 지난 계열을 그대로 두고 미확인
    digest = load_hs6() if hs6 is None else hs6
    hs = hs6_series(cfg, digest) if digest else []
    if hs6 is False:
        pass   # 시험에서 끔
    elif not hs:
        checks.append({"source": "관세청 HS6 월별(저장소)", "status": "failed", "ok": 0, "failed": 1, "error": "저장소 HS6 파일 없음·형식 오류"})
        series += [{**v, "stale": True} for k, v in prev_series.items() if k.startswith("hs6-")]
    else:
        for s, pts, unit, name in hs:
            take("HS6", s, pts, unit, name)
        checks.append({"source": "관세청 HS6 월별(저장소)", "status": "ok", "ok": len(hs), "failed": 0, "asOf": digest.get("generatedAt")})
    months, kcheck = kaida(cfg, now, previous, http)
    checks.append(kcheck)
    brands, ksig = kaida_signals(months, cfg, rules)
    latest = max(months) if months else None
    prev_latest = max((previous or {}).get("kaidaMonths") or {"": 0}) if previous else None
    if latest and not baseline and latest != prev_latest:
        for x in ksig:
            eid = f"kaida:{latest}:{x['brand']}:{x['kind']}"
            if eid not in have:
                events.append({"id": eid, "kind": "수입차 등록", "signal": x["kind"], "top": x.get("top", False), "period": latest,
                               "company": cfg["kaida"]["beats"].get(x["brand"], x["brand"]), "detectedAt": stamp, "text": f"KAIDA {latest} · {x['text']}"})
                have.add(eid)
    # 12-18: 영국 SMMT 월간 신차 등록(브랜드별) — 현대·기아 유럽 큰 시장의 첫 공식 수치(SMMT는 다음 달 4~6일). 화면은 최신 달만이라 달별로 이어 쌓는다
    smmt_months = (previous or {}).get("smmtMonths") or {}
    if smmt and cfg.get("smmt"):
        import smmt_registrations
        before = max(smmt_months) if smmt_months else None
        smmt_months, scheck = smmt_registrations.collect(cfg["smmt"], now, previous, http)
        checks.append(scheck)
        sm_latest = max(smmt_months) if smmt_months else None
        sm_baseline = not isinstance(previous, dict) or "smmtMonths" not in previous
        if sm_latest and sm_latest != before and (not sm_baseline or smmt_registrations.fresh_first_run(sm_latest, now)):
            ev = smmt_registrations.event(smmt_months, sm_latest, cfg["smmt"], now)
            if ev and ev["id"] not in have:
                events.append(ev)
                have.add(ev["id"])
    cars, car_events = (previous or {}).get("carSales") or {}, []
    if car_sales:
        import carsales
        try:
            cars, car_events, ccheck = carsales.collect(cars, now, http, baseline=baseline)
        except Exception as e:  # noqa: BLE001 — 판매 엑셀 실패가 다른 통계를 막지 않게(직전 블록 유지, 미확인)
            ccheck = {"source": "완성차 판매(현대차·기아 IR)", "status": "failed", "ok": 0, "failed": 1, "error": f"{type(e).__name__}: {str(e)[:80]}"}
        checks.append(ccheck)
    for e in car_events:
        if e["id"] not in have:
            events.append(e)
            have.add(e["id"])
    # 등급 규칙이 바뀐 뒤에도 같은 달 신호는 다시 이벤트로 만들지 않는다 — 저장된 이벤트의 등급·문장만 지금 규칙으로 맞춘다
    # (10-30: 공장 합계 60% 넘게 감소 A 신설, 현대차 HMGMA 2026-09 이벤트는 B로 저장돼 있었다).
    now_sig = {x["id"]: x for x in (cars or {}).get("signals") or [] if isinstance(x, dict) and x.get("id")}
    for e in events:
        x = now_sig.get(e.get("id"))
        if e.get("kind") == "모델별 판매" and x and x.get("tier") != e.get("tier"):
            e.update(tier=x["tier"], text=f"{x['text']} (IR 엑셀)", retiered=stamp)
    events.sort(key=lambda e: e["detectedAt"], reverse=True)
    failed = [c for c in checks if c["status"] not in ("ok", "unset")]
    return {"schema": SCHEMA, "generatedAt": stamp, "status": "partial" if failed else "complete", "checks": checks,
            "baselineSince": (previous or {}).get("baselineSince") or stamp, "series": series, "kaidaMonths": months,
            "kaida": {"period": latest, "total": months[latest]["total"] if latest else None, "brands": brands, "signals": ksig},
            "carSales": cars, "smmtMonths": smmt_months,
            "events": events[:600],
            "rules": ["같은 품목·같은 지수 기준·같은 단위 안에서만 비교한다. 지수는 수준이 아니라 기준 시점 대비 변화다.",
                      "'그 달 이후 최고·최저'는 조회 범위(설정 시작월 이후) 안의 사실이다. '역대'는 원 통계표 전체 이력으로 따로 확인한다.",
                      "수출입물가는 원화 기준(환율 효과 포함)이다. 계약통화 기준은 한국은행 원표에서 확인한다.",
                      "KAIDA는 수입 승용차 신규등록(협회 회원사 기준)이다. 목록에 없는 브랜드는 0대가 아니라 집계 밖일 수 있다.",  # 12-13: 테슬라는 표 1위로 나오는데 '테슬라 등 비회원'이라 적던 것
                      "미국 수입(Census)은 한국산 일반수입액(GEN_VAL_MO, 달러 명목)이다. 물량·단가·관세 영향은 따로 확인하고, 월별 변동이 크니 누적·전년 대비로 본다.",
                      "영국 SMMT는 신차 '등록' 대수다(판매·출고와 다름). 증감률·점유율은 SMMT가 적은 값 그대로다.",
                      "통계 발표 날 보도자료가 함께 나오는 경우가 많다. 같은 수치 기사는 news_check로 먼저 본다.",
                      "조회 실패·미설정은 0건이 아니라 미확인."],
            "confirmedScoops": 0}


def main():
    argparse.ArgumentParser(description="국내 월간 통계(ECOS·KOSIS·KAIDA) 감시(기자 전용 저장소로)").parse_args()
    now = now_kst()
    token = os.environ.get("MCP_ACCESS_TOKEN", "").strip()
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    import private_store
    previous = None
    if token:
        try:
            previous = private_store.get("kr-stats", token)
        except private_store.StoreError as e:
            print(f"::warning title=kr-stats-state::이전 상태 조회 실패({e}) — 새 달 판단은 다음 실행부터")
    if private_store.late_scheduled_duplicate(previous, now):
        return
    doc = run(cfg, now=now, previous=previous, ecos_key=os.environ.get("ECOS_API_KEY", "").strip(),
              kosis_key=os.environ.get("KOSIS_API_KEY", "").strip(), census_key=os.environ.get("CENSUS_API_KEY", "").strip())
    new_ev = sum(1 for e in doc["events"] if e["detectedAt"] == doc["generatedAt"])
    parts = [f"{c['source']} {c['status']}" + (f" {c.get('ok', 0)}/{c.get('ok', 0) + c.get('failed', 0)}" if "ok" in c else "") +
             (f" 최신 {c.get('latest')}" if c.get("latest") else "") for c in doc["checks"]]
    print(f"::notice title=kr-stats::{' · '.join(parts)} · 계열 {len(doc['series'])} · 새 이벤트 {new_ev}")
    errors = sorted({c.get("error") for c in doc["checks"] if c.get("error")})
    if errors:
        print(f"::notice title=kr-stats-errors::{' | '.join(errors)[:500]}")
    if not token:
        print("::warning title=kr-stats-push::MCP_ACCESS_TOKEN 미설정 — 결과를 저장하지 않음")
        return
    if not doc["series"] and not doc["kaidaMonths"] and not (doc.get("carSales") or {}).get("series"):
        sys.exit("모든 질의 실패 — 이전 결과 유지(0건 아님)")
    status = private_store.put("kr-stats", doc, token)
    print(f"::notice title=kr-stats-push::기자 전용 저장소 전송 HTTP {status}")
    if status == 404:
        print(f"::warning title=kr-stats-token::토큰 거부 또는 배포 전 — {private_store.token_shape(private_store.normalize_token(token))}")
    if status != 200:
        sys.exit(1)


if __name__ == "__main__":
    main()
