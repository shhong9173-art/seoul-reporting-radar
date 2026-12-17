"""KR monthly statistics: ECOS/KOSIS response layouts (live, 2026-10-27), KAIDA brand table parsing (unpublished month = zeros),
record statements with dates, year-on-year moves and streaks, KAIDA rank changes and overtakes, baseline (no events on the first run),
events only for a newly published month, unset keys kept as 미설정, failures kept as failures."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_stats_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 27, 7, 30, tzinfo=KST)
CFG = json.loads((Path(__file__).resolve().parents[1] / "data" / "kr_stats.json").read_text(encoding="utf-8"))


def months(start, end):
    out, p = [], start
    while p <= end:
        out.append(p)
        y, m = int(p[:4]), int(p[5:7]) + 1
        p = f"{y + (m > 12):04d}-{(m - 1) % 12 + 1:02d}"
    return out


def ecos_body(values, item="30712502AA", name="열연강대및강판", unit="2020=100", variants=(None,)):
    rows = []
    for p, v in values:
        for var in variants:
            rows.append({"STAT_CODE": "404Y016", "STAT_NAME": "4.1.1.3. 생산자물가지수(품목별)", "ITEM_CODE1": item, "ITEM_NAME1": name,
                         "ITEM_CODE2": var, "ITEM_NAME2": {"W": "원화기준", "C": "계약통화기준"}.get(var), "ITEM_CODE3": None, "ITEM_NAME3": None,
                         "ITEM_CODE4": None, "ITEM_NAME4": None, "UNIT_NAME": unit, "WGT": "1.1", "TIME": p.replace("-", ""),
                         "DATA_VALUE": str(v if var != "C" else v * 2)})
    return {"StatisticSearch": {"list_total_count": len(rows), "row": rows}}


def kosis_body(values, c1="조강", itm="16363AAA0", itm_nm="생산량", unit="천톤"):
    return [{"C1": "15363AA1AA", "C1_NM": c1, "DT": f"{v:g}", "ITM_ID": itm, "ITM_NM": itm_nm, "ORG_ID": "363", "PRD_DE": p.replace("-", ""),
             "PRD_SE": "M", "TBL_ID": "TX_36301_A000", "TBL_NM": "철강 생산량", "UNIT_NM": unit} for p, v in values]


def kaida_html(rows, total):
    cells = "".join(f'<tr>\r\n<td class="first leftnone"><a href="javascript:detailViewClick(\'{i:03d}\');">{b}</a></td>\r\n<td class="">{u:,}</td>\r\n'
                    f'<td class="">{(u / total * 100 if total else 0):.2f}</td>\r\n<td class="">0</td>\r\n</tr>\r\n' for i, (b, u) in enumerate(rows))
    return json.dumps({"newRegistVO": {"searchStart": "202609"}, "statisticsPopup":
                       f'<table class="statictics_list01 btmnone"><tr><th>Brand</th></tr></table><table>{cells}'
                       f'<tr>\r\n<td class="first leftnone">Total</td>\r\n<td class="">{total:,}</td>\r\n</tr></table>'})



def run(*a, **k):
    # 완성차 판매 엑셀은 test_carsales에서 따로 본다(여기 가짜 HTTP는 통계 원천만 흉내 낸다)
    return w.run(*a, car_sales=False, **{"hs6": False, "smmt": False, **k})   # HS6 월별은 저장소 파일을 읽으니 여기서는 끄고 HS6 시험에서 따로 넣는다(SMMT도 따로)


class Resp:
    def __init__(self, text="", status=200, payload=None):
        self.text, self.status_code, self._p = text, status, payload

    def json(self):
        return json.loads(self.text) if self._p is None else self._p


class Session:
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def request(self, method, url, *, timeout=None, **kw):
        self.calls.append((method, url, kw.get("params") or kw.get("data")))
        out = self.fn(method, url, kw)
        if isinstance(out, Exception):
            raise out
        return out


def http(fn):
    return w.Http(Session(fn), sleep=lambda s: None, gap=0)


def kaida_months(table):
    """table: {period: [(brand, units), …]} → route answering NewRegistListAjax by searchStart."""
    def fn(method, url, kw):
        if url == w.KAIDA_PAGE:
            return Resp("<html></html>")
        p = kw["data"]["searchStart"]
        rows = table.get(f"{p[:4]}-{p[4:]}")
        if rows is None:
            return Resp(kaida_html([("BMW", 0), ("Mercedes-Benz", 0)], 0))  # not yet published: zeros
        return Resp(kaida_html(rows, sum(u for _, u in rows)))
    return fn


class Signals(unittest.TestCase):
    def test_record_since_with_months_and_yoy_and_streak(self):
        ps = months("2023-01", "2026-09")
        vals = [100 + i for i in range(len(ps))]          # steady rise
        vals[ps.index("2024-02")] = 200                    # an old peak above today
        vals[-1] = 190
        pts = [{"p": p, "v": v} for p, v in zip(ps, vals)]
        summary, sig = w.series_signals(pts, CFG["signals"], 10)
        texts = {s["kind"]: s["text"] for s in sig}
        self.assertEqual(texts["최고(기간)"], "2024-02(200) 이후 최고 — 31개월 만")
        self.assertEqual(texts["전년 대비 큰 변동"], "전년 같은 달(2025-09, 132) 대비 +43.9%")
        self.assertTrue(texts["연속 증감"].startswith("전년 같은 달 대비"))
        self.assertIn("개월 연속 증가", texts["연속 증감"])
        self.assertEqual((summary["period"], summary["value"], summary["lastYear"]), ("2026-09", 190, 132))

    def test_yoy_rounded_once_so_summary_and_signal_agree(self):
        # 12-12 운영: 美 수입 한국산 열연강판 46.48 vs 전년 12.52 → 원값 +271.246%. 둘째 자리 저장(271.25)을 화면이 +271.3%로 다시 반올림해
        # 같은 줄 신호 글 +271.2%와 어긋났다
        ps = months("2024-10", "2026-10")
        pts = [{"p": p, "v": 20.0} for p in ps]
        pts[ps.index("2025-10")]["v"] = 12.52
        pts[-1]["v"] = 46.48
        summary, sig = w.series_signals(pts, CFG["signals"], 10)
        self.assertEqual(summary["yoy"], 271.2)
        self.assertEqual({s["kind"]: s["text"] for s in sig}["전년 대비 큰 변동"], "전년 같은 달(2025-10, 12.52) 대비 +271.2%")
        self.assertEqual(summary["mom"], 132.4)   # 46.48 / 20 → +132.4%

    def test_no_record_when_last_higher_value_is_recent(self):
        pts = [{"p": p, "v": 100} for p in months("2024-01", "2026-08")] + [{"p": "2026-09", "v": 99}]
        pts[-2]["v"] = 98  # last month was lower → '최저' only if the low gap is long
        _, sig = w.series_signals(pts, CFG["signals"], 10)
        self.assertEqual([s["kind"] for s in sig], [])

    def test_big_values_are_written_out_12_13(self):
        # 12-13 화면: 하이브리드 승용차 수출(천달러) 전년 같은 달이 '1.22857e+06'으로 찍혔다
        ps = months("2024-01", "2026-10")
        vals = [800000.0] * len(ps)
        vals[ps.index("2024-01")] = 2000000.5             # 오래된 최고
        vals[ps.index("2025-10")] = 1228570.0
        vals[-1] = 1975257.7
        pts = [{"p": p, "v": v} for p, v in zip(ps, vals)]
        _, sig = w.series_signals(pts, CFG["signals"], 10)
        texts = {s["kind"]: s["text"] for s in sig}
        self.assertEqual(texts["전년 대비 큰 변동"], "전년 같은 달(2025-10, 1,228,570) 대비 +60.8%")
        self.assertEqual(texts["최고(기간)"], "2024-01(2,000,000.5) 이후 최고 — 33개월 만")
        self.assertEqual((w.num_text(16796.5), w.num_text(132), w.num_text(0.25)), ("16,796.5", "132", "0.25"))


class Sources(unittest.TestCase):
    def test_ecos_variant_filter_unit_and_name(self):
        vals = [(p, 100 + i) for i, p in enumerate(months("2025-01", "2026-09"))]
        h = http(lambda m, u, kw: Resp(payload=ecos_body(vals, variants=("W", "C", "D"))))
        s = {"stat": "402Y016", "item": "30712502AA", "variant": "W"}
        pts, unit, name = w.ecos_series(s, "k", "2016-01", NOW, h)
        self.assertEqual((len(pts), pts[-1], unit, name), (21, {"p": "2026-09", "v": 120.0}, "2020=100", "열연강대및강판"))

    def test_ecos_no_data_message_is_an_error(self):
        h = http(lambda m, u, kw: Resp(payload={"RESULT": {"CODE": "INFO-200", "MESSAGE": "해당하는 데이터가 없습니다."}}))
        with self.assertRaisesRegex(RuntimeError, "INFO-200"):
            w.ecos_series({"stat": "404Y016", "item": "X"}, "k", "2016-01", NOW, h)

    def test_kosis_rows_and_error(self):
        h = http(lambda m, u, kw: Resp(payload=kosis_body([("2026-07", 5600), ("2026-08", 5721)])))
        pts, unit, name = w.kosis_series({"org": "363", "tbl": "TX_36301_A000", "obj": "15363AA1AA", "itm": "16363AAA0"}, "k", "2016-01", NOW, h)
        self.assertEqual((pts[-1], unit, name), ({"p": "2026-08", "v": 5721.0}, "천톤", "조강 생산량"))
        h2 = http(lambda m, u, kw: Resp(payload={"err": "20", "errMsg": "필수요청변수값이 누락되었습니다."}))
        with self.assertRaisesRegex(RuntimeError, "필수요청변수"):
            w.kosis_series({"org": "363", "tbl": "T", "obj": "1", "itm": "2"}, "k", "2016-01", NOW, h2)

    def test_kaida_table_and_unpublished_month(self):
        t = w.parse_kaida(kaida_html([("BMW", 6066), ("Mercedes-Benz", 6500), ("BYD", 2614)], 34904))
        self.assertEqual(t["total"], 34904)
        self.assertEqual(t["brands"]["BMW"]["units"], 6066)
        self.assertIsNone(w.parse_kaida(kaida_html([("BMW", 0)], 0)))
        self.assertIsNone(w.parse_kaida("not json"))


class KaidaWatch(unittest.TestCase):
    def table(self):
        t = {}
        for i, p in enumerate(months("2022-10", "2026-08")):
            t[p] = [("Mercedes-Benz", 7000), ("BMW", 6500 + (i % 3)), ("Audi", 1500), ("Volkswagen", 1200), ("Honda", 300), ("BYD", 200), ("Volvo", 1300)]
        t["2026-09"] = [("Mercedes-Benz", 6000), ("BMW", 6066), ("Audi", 900), ("Volkswagen", 1100), ("Honda", 24), ("BYD", 2614), ("Volvo", 1250)]
        return t

    def test_rank_change_overtake_and_record_low_with_dates(self):
        cfg = json.loads(json.dumps(CFG))
        months_, check = w.kaida(cfg, NOW, None, http(kaida_months(self.table())))
        self.assertEqual(check["status"], "ok")
        self.assertEqual((check["latest"], check["months"]), ("2026-09", 48))
        self.assertEqual(check["notPublished"], ["2022-09"])  # asked 49 months back; the fixture starts a month later
        brands, sig = w.kaida_signals(months_, cfg, cfg["signals"])
        top = {r["brand"]: r for r in brands}
        self.assertEqual((top["BMW"]["rank"], top["BMW"]["prevRank"]), (1, 2))
        texts = [s["text"] for s in sig]
        self.assertIn("순위 맞바꿈: BMW 2위 → 1위 · Mercedes-Benz 1위 → 2위(2026-08 → 2026-09)", texts)
        self.assertNotIn("Mercedes-Benz 순위 1위 → 2위(2026-08 → 2026-09)", texts)   # 맞바꿈은 한 줄(11-03)
        self.assertIn("순위 역전: BYD 3위 · Audi 6위(2026-09) — 직전 달은 Audi 3위 · BYD 7위", texts)
        self.assertTrue(any(t.startswith("Honda 신규등록 24대 · 2022-10 이후 최저(조회 범위 안)") for t in texts), texts)
        self.assertFalse(any(s["brand"] == "Volvo" for s in sig))  # not a beat brand: only context for beat brands

    def test_many_overtakes_fold_into_one_line_12_01(self):
        # 12-01 운영: Honda 15위 → 25위(11월 4대)에 '순위 역전' 줄이 브랜드마다 하나씩 11개 — 셋 넘으면 한 줄
        t = {}
        small = [("Jeep", 150), ("Lincoln", 140), ("Peugeot", 130), ("Ford", 120)]
        for p_ in months("2022-10", "2026-08"):
            t[p_] = [("Mercedes-Benz", 7000), ("BMW", 6500), ("Audi", 1500), ("Volkswagen", 1200), ("Honda", 300), ("BYD", 200), *small]
        t["2026-09"] = [("Mercedes-Benz", 6000), ("BMW", 6066), ("Audi", 900), ("Volkswagen", 1100), ("Honda", 4), ("BYD", 250), *small]
        cfg = json.loads(json.dumps(CFG))
        months_, _ = w.kaida(cfg, NOW, None, http(kaida_months(t)))
        _, sig = w.kaida_signals(months_, cfg, cfg["signals"])
        honda = [s["text"] for s in sig if s["brand"] == "Honda" and s["kind"] == "순위 역전"]
        self.assertEqual(honda, ["순위 역전: Honda 5위 → 10위(2026-09) — 직전 달 Honda보다 아래였던 5곳(BYD 5위·Jeep 6위·Lincoln 7위 외 2곳)이 앞섬"])

    def test_rank_move_is_not_repeated_when_the_overtake_line_says_it_12_12(self):
        # 12-12 운영: 'Honda 순위 15위 → 25위'와 '순위 역전: Honda 15위 → 25위 — …10곳이 앞섬',
        # 'Volkswagen 순위 8위 → 9위'와 '순위 역전: Porsche 7위 · Volkswagen 9위 — 직전 달은 Volkswagen 8위 · Porsche 9위'가 같은 이동을 두 번 적었다
        t = {}
        small = [("Jeep", 150), ("Lincoln", 140), ("Peugeot", 130), ("Ford", 120)]
        for p_ in months("2022-10", "2026-08"):
            t[p_] = [("Mercedes-Benz", 7000), ("BMW", 6500), ("Audi", 1500), ("Volkswagen", 1200), ("Porsche", 1100), ("Honda", 300), ("BYD", 200), *small]
        t["2026-09"] = [("Mercedes-Benz", 7000), ("BMW", 6500), ("Audi", 1500), ("Volkswagen", 1000), ("Porsche", 1150), ("Honda", 4), ("BYD", 250), *small]
        cfg = json.loads(json.dumps(CFG))
        months_, _ = w.kaida(cfg, NOW, None, http(kaida_months(t)))
        _, sig = w.kaida_signals(months_, cfg, cfg["signals"])
        texts = [s["text"] for s in sig]
        self.assertIn("순위 역전: Porsche 4위 · Volkswagen 5위(2026-09) — 직전 달은 Volkswagen 4위 · Porsche 5위", texts)
        self.assertNotIn("Volkswagen 순위 4위 → 5위(2026-08 → 2026-09)", texts)
        self.assertTrue(any(x.startswith("순위 역전: Honda 6위 → 11위(2026-09)") for x in texts), texts)
        self.assertNotIn("Honda 순위 6위 → 11위(2026-08 → 2026-09)", texts)
        # 역전 줄이 이동을 다 담지 못하면(내려간 칸 수 > 앞선 출입처 밖 브랜드 수) 순위 변화 줄은 남는다
        months2, _ = w.kaida(cfg, NOW, None, http(kaida_months(self.table())))
        _, sig2 = w.kaida_signals(months2, cfg, cfg["signals"])
        self.assertIn("Audi 순위 3위 → 6위(2026-08 → 2026-09)", [s["text"] for s in sig2])

    def test_next_runs_read_only_the_newest_two_months(self):
        cfg = json.loads(json.dumps(CFG))
        m1, _ = w.kaida(cfg, NOW, None, http(kaida_months(self.table())))
        s = Session(kaida_months(self.table()))
        w.kaida(cfg, NOW + dt.timedelta(days=1), {"kaidaMonths": m1}, w.Http(s, sleep=lambda x: None, gap=0))
        asked = [c[2]["searchStart"] for c in s.calls if c[1] == w.KAIDA_API]
        self.assertEqual(asked, ["202609", "202608"])  # no re-asking of old months the source never had


class RunDoc(unittest.TestCase):
    def route(self, ecos_vals, kosis_vals, kaida_table):
        kfn = kaida_months(kaida_table)

        def fn(method, url, kw):
            if url.startswith(w.ECOS_API):
                return Resp(payload=ecos_body(ecos_vals))
            if url.startswith(w.KOSIS_API):
                return Resp(payload=kosis_body(kosis_vals))
            return kfn(method, url, kw)
        return fn

    def small_cfg(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["ecos"], cfg["kosis"], cfg["census"] = cfg["ecos"][:1], cfg["kosis"][:1], cfg["census"][:1]
        return cfg

    def test_first_run_is_baseline_then_events_only_for_a_new_month(self):
        cfg = self.small_cfg()
        ps = months("2016-01", "2026-08")
        ecos_vals = [(p, 100.0) for p in ps]
        kosis_vals = [(p, 5000.0) for p in ps]
        table = {p: [("BMW", 6000), ("Mercedes-Benz", 6500)] for p in months("2022-10", "2026-08")}
        d1 = run(cfg, now=NOW, previous=None, http=http(self.route(ecos_vals, kosis_vals, table)), ecos_key="e", kosis_key="k")
        self.assertEqual(d1["events"], [])
        self.assertEqual(d1["status"], "complete")
        self.assertEqual([c["source"] for c in d1["checks"]], ["ECOS 통계", "KOSIS 통계", "CENSUS 통계", "KAIDA 수입 승용차 신규등록"])
        # same month again: nothing new
        d2 = run(cfg, now=NOW + dt.timedelta(days=1), previous=d1, http=http(self.route(ecos_vals, kosis_vals, table)), ecos_key="e", kosis_key="k")
        self.assertEqual(d2["events"], [])
        # September published: a drop to a record low and a rank swap
        ecos2 = ecos_vals + [("2026-09", 80.0)]
        table2 = {**table, "2026-09": [("BMW", 7000), ("Mercedes-Benz", 6500)]}
        d3 = run(cfg, now=NOW + dt.timedelta(days=2), previous=d2, http=http(self.route(ecos2, kosis_vals, table2)), ecos_key="e", kosis_key="k")
        texts = [e["text"] for e in d3["events"]]
        self.assertTrue(any(t.startswith("생산자물가 열연강대및강판 2026-09 80(2020=100) · 2016-01 이후 최저(조회 범위 안)") for t in texts), texts)
        self.assertTrue(any("전년 같은 달(2025-09, 100) 대비 -20.0%" in t for t in texts), texts)
        self.assertIn("KAIDA 2026-09 · 순위 맞바꿈: BMW 2위 → 1위 · Mercedes-Benz 1위 → 2위(2026-08 → 2026-09)", texts)
        d4 = run(cfg, now=NOW + dt.timedelta(days=3), previous=d3, http=http(self.route(ecos2, kosis_vals, table2)), ecos_key="e", kosis_key="k")
        self.assertEqual(len(d4["events"]), len(d3["events"]))  # no repeats

    def test_unset_keys_and_failures(self):
        cfg = self.small_cfg()
        table = {p: [("BMW", 6000)] for p in months("2022-10", "2026-08")}
        d = run(cfg, now=NOW, previous=None, http=http(self.route([], [], table)), ecos_key="", kosis_key="")
        st = {c["source"]: c["status"] for c in d["checks"]}
        self.assertEqual((st["ECOS 통계"], st["KOSIS 통계"]), ("unset", "unset"))
        self.assertEqual(d["status"], "complete")  # unset is not a failure, and it is not zero either

        def broken(method, url, kw):
            if url.startswith(w.ECOS_API):
                return Resp("", 500)
            if url.startswith(w.KOSIS_API):
                return Resp(payload=kosis_body([("2026-08", 5721)]))
            return kaida_months(table)(method, url, kw)
        prev = {"series": [{"id": cfg["ecos"][0]["id"], "label": "old", "summary": {"period": "2026-07"}}]}
        d2 = run(cfg, now=NOW, previous=prev, http=http(broken), ecos_key="e", kosis_key="k")
        ecos = next(c for c in d2["checks"] if c["source"] == "ECOS 통계")
        self.assertEqual((ecos["status"], ecos["failed"]), ("failed", 1))
        self.assertIn("HTTP 500", ecos["error"])
        self.assertTrue(next(s for s in d2["series"] if s["id"] == cfg["ecos"][0]["id"])["stale"])

    def test_kaida_rule_does_not_call_a_listed_brand_non_member_12_13(self):
        # 12-13: KAIDA 표 1위가 Tesla(12,706대)인데 규칙은 '테슬라 등 비회원 브랜드는 빠질 수 있다'고 적었다
        cfg = self.small_cfg()
        table = {p: [("Tesla", 9000), ("BMW", 6000)] for p in months("2022-10", "2026-08")}
        d = run(cfg, now=NOW, previous=None, http=http(self.route([], [], table)), ecos_key="", kosis_key="")
        self.assertIn("Tesla", [b["brand"] for b in d["kaida"]["brands"]])
        rule = next(r for r in d["rules"] if r.startswith("KAIDA"))
        self.assertNotIn("테슬라", rule)
        self.assertIn("0대가 아니라 집계 밖", rule)


def census_rows(values, cty="5800", hs="8504"):
    head = ["GEN_VAL_MO", "CTY_CODE", "I_COMMODITY", "time", "CTY_CODE", "COMM_LVL", "I_COMMODITY"]
    return [head] + [[str(v), cty, hs, p, cty, "HS4", hs] for p, v in values]


class Census(unittest.TestCase):
    def test_monthly_value_in_million_dollars(self):
        vals = [("2026-07", 173209330), ("2026-08", 169833727)]  # live probe 2026-10-28 (HS 8504, KOREA, SOUTH)
        sess = Session(lambda m, u, kw: Resp(json.dumps(census_rows(vals))))
        pts, unit, name = w.census_series({"hs": "8504"}, "key", "2016-01", NOW, w.Http(sess, sleep=lambda s: None, gap=0))
        self.assertEqual(pts, [{"p": "2026-07", "v": 173.21}, {"p": "2026-08", "v": 169.83}])
        self.assertEqual(unit, "백만달러")
        self.assertIn("KOREA, SOUTH", name)
        params = sess.calls[0][2]
        self.assertEqual((params["CTY_CODE"], params["COMM_LVL"], params["I_COMMODITY"], params["time"]), ("5800", "HS4", "8504", "from 2016-01"))

    def test_empty_and_html_replies_are_errors(self):
        for body, msg in (("", "값 없음"), ("<html>Invalid Key</html>", "JSON 아님")):
            h = http(lambda m, u, kw, b=body: Resp(b))
            with self.assertRaisesRegex(RuntimeError, msg):
                w.census_series({"hs": "8504"}, "k", "2016-01", NOW, h)

    def test_series_added_to_an_existing_feed_starts_as_baseline(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["ecos"], cfg["kosis"], cfg["census"] = [], [], cfg["census"][:1]
        table = {p: [("BMW", 6000)] for p in months("2022-10", "2026-08")}
        ps = months("2016-01", "2026-07")
        vals = [(p, 100_000_000) for p in ps] + [("2026-08", 400_000_000)]  # a jump that would be a record

        def route(values):
            def fn(method, url, kw):
                if url.startswith(w.CENSUS_API):
                    return Resp(json.dumps(census_rows(values)))
                return kaida_months(table)(method, url, kw)
            return fn
        before = run(cfg | {"census": []}, now=NOW, previous=None, http=http(route(vals)))
        added = run(cfg, now=NOW + dt.timedelta(days=1), previous=before, http=http(route(vals)), census_key="c")
        self.assertEqual([e for e in added["events"] if e["series"] == cfg["census"][0]["id"]], [])
        row = next(s for s in added["series"] if s["id"] == cfg["census"][0]["id"])
        self.assertEqual((row["kind"], row["unit"], row["summary"]["value"]), ("trade", "백만달러", 400.0))
        nxt = run(cfg, now=NOW + dt.timedelta(days=30), previous=added, http=http(route(vals + [("2026-09", 500_000_000)])), census_key="c")
        texts = [e["text"] for e in nxt["events"] if e.get("series") == cfg["census"][0]["id"]]
        self.assertTrue(any(t.startswith("미국 수입(한국산) 변압기·전력변환기(HS 8504) 2026-09 500(백만달러) · 2016-01 이후 최고") for t in texts), texts)


class KaidaRankSwap(unittest.TestCase):
    def test_two_beat_brands_swapping_ranks_is_one_line(self):
        # 11-03 운영: BMW 2위→3위·Mercedes-Benz 3위→2위가 B 두 줄 — 맞바꿈은 올라간 쪽 한 줄
        import kr_stats_watch as k
        def month(units):
            return {"brands": {b: {"units": u, "share": 0} for b, u in units.items()}}
        months = {"2026-09": month({"Tesla": 9000, "BMW": 6000, "Mercedes-Benz": 5800, "Volvo": 1000}),
                  "2026-10": month({"Tesla": 9000, "BMW": 5633, "Mercedes-Benz": 5900, "Volvo": 1000})}
        cfg = {"kaida": {"beats": {"BMW": "BMW코리아", "Mercedes-Benz": "메르세데스-벤츠 코리아", "Volvo": "볼보"}}}
        _, out = k.kaida_signals(months, cfg, {})
        ranks = [x for x in out if x["kind"] == "순위 변화"]
        self.assertEqual([(x["brand"], x["text"]) for x in ranks],
                         [("Mercedes-Benz", "순위 맞바꿈: Mercedes-Benz 3위 → 2위 · BMW 2위 → 3위(2026-09 → 2026-10)")])


if __name__ == "__main__":
    unittest.main()


class CarEventTier(unittest.TestCase):
    def test_stored_car_event_takes_the_current_tier(self):
        # 10-30: 공장 합계 60% 넘게 감소 A 신설 — 이미 B로 저장된 같은 달 HMGMA 이벤트는 등급·문장만 지금 규칙으로
        from unittest import mock
        import carsales
        sid = "cs:hmc:plant:미국 조지아(HMGMA) 공장:공장 합계:2026-09:공장 급감"
        sig = {"id": sid, "tier": "A", "text": "현대차 미국 조지아(HMGMA) 공장 · 공장 합계 2026-09 1,121대 — … 공장 합계가 평소의 40% 아래"}
        prev = {"events": [{"id": sid, "kind": "모델별 판매", "signal": "공장 급감", "tier": "B", "text": "옛 문장 (IR 엑셀)",
                            "detectedAt": "2026-10-30T13:15:00+09:00"},
                           {"id": "cs:kia:model:x", "kind": "모델별 판매", "tier": "B", "text": "그대로", "detectedAt": "2026-10-30T13:15:00+09:00"}],
                "carSales": {"latest": {"hmc:plant": "2026-09"}}}
        sess = Session(lambda m, u, kw: Resp("", 503))
        with mock.patch.object(carsales, "collect", return_value=({"signals": [sig], "latest": {"hmc:plant": "2026-09"}}, [],
                                                                    {"source": "완성차 판매(현대차·기아 IR)", "status": "ok"})):
            doc = w.run(CFG, now=NOW, previous=prev, http=w.Http(sess, sleep=lambda s: None, gap=0), car_sales=True)
        by = {e["id"]: e for e in doc["events"]}
        self.assertEqual(by[sid]["tier"], "A")
        self.assertTrue(by[sid]["text"].endswith("평소의 40% 아래 (IR 엑셀)"))
        self.assertEqual((by["cs:kia:model:x"]["tier"], by["cs:kia:model:x"]["text"]), ("B", "그대로"))


class Hs6Monthly(unittest.TestCase):
    """12-01: 저장소 HS6 월별(customs_hs6.py) → '월간 통계' 계열·이벤트(API 호출 없음)."""

    def digest(self, last=173513.542, us_last=81653.153, through="2026-10"):
        def mon(v_last, base):
            out = {}
            y, m = 2024, 1
            while f"{y}-{m:02d}" <= through:
                out[f"{y}{m:02d}"] = {"exportUsd": str(base * 1000), "importUsd": "1000"}
                m += 1
                if m > 12:
                    y, m = y + 1, 1
            out[through.replace("-", "")]["exportUsd"] = str(v_last * 1000)
            return out
        return {"generatedAt": "2026-12-01T03:32:54+09:00", "items": [
            {"hs6": "854460", "label": "1,000V 초과 전기 도체(HS6)", "monthly": mon(last, 100000), "byCountry": {"US": {"monthly": mon(us_last, 30000)}}},
            {"hs6": "850434", "label": "기타 변압기", "monthly": mon(3000, 2000)}]}

    def test_series_baseline_then_record_event_next_month(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["ecos"], cfg["kosis"], cfg["census"] = [], [], []
        h = http(lambda m, u, kw: Resp("", 503))   # KAIDA는 이 시험 밖(실패해도 HS6와 무관)
        d1 = w.run(cfg, now=NOW, previous=None, http=h, car_sales=False, hs6=self.digest())
        ids = sorted(x["id"] for x in d1["series"] if x["id"].startswith("hs6-"))
        self.assertEqual(ids, ["hs6-854460-all-export", "hs6-854460-us-export"])    # 500만달러 미만 계열(850434)은 뺌
        names = {x["id"]: x["officialName"] for x in d1["series"] if x["id"].startswith("hs6-")}
        self.assertEqual(names["hs6-854460-us-export"], "관세청 품목별 수출입실적(HS6·월, 미국향)")   # 12-12: 미국 한정을 '국가 전체'로 적지 않음
        self.assertEqual(names["hs6-854460-all-export"], "관세청 품목별 수출입실적(HS6·월, 국가 전체)")
        self.assertEqual([c["source"] for c in d1["checks"] if "HS6" in c["source"]], ["관세청 HS6 월별(저장소)"])
        self.assertFalse([e for e in d1["events"] if e["series"].startswith("hs6-")])   # 첫 실행은 기준선
        d2 = w.run(cfg, now=NOW + dt.timedelta(days=30), previous=d1, http=h, car_sales=False, hs6=self.digest(190000, 90000, through="2026-11"))
        ev = [e for e in d2["events"] if e["series"] == "hs6-854460-all-export"]
        self.assertTrue(any(e["signal"] == "조회 범위 최고" for e in ev))
        self.assertEqual(ev[0]["company"], "LS전선·대한전선")
        self.assertEqual(ev[0]["keyword"], "전선")   # 보도 대조 품목 낱말(hs6Words)
        self.assertTrue(ev[0]["text"].startswith("HS854460 1,000V 초과 전기 도체(HS6) 수출 2026-11 190,000(천달러)"))
        self.assertTrue(any(e["series"] == "hs6-854460-us-export" for e in d2["events"]))
        # 파일이 없으면 지난 계열을 그대로 두고 미확인
        d3 = w.run(cfg, now=NOW + dt.timedelta(days=31), previous=d2, http=h, car_sales=False, hs6={})
        c = next(c for c in d3["checks"] if "HS6" in c["source"])
        self.assertEqual(c["status"], "failed")
        self.assertTrue(all(x.get("stale") for x in d3["series"] if x["id"].startswith("hs6-")))
