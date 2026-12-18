"""영국 SMMT 월간 신차 등록(브랜드별): 화면 표 꼴(12-18 탐침 — '<달> By Brand' 60줄 안팎 표·YEAR-TO-DATE 표·연료별 표 TOTAL),
robots 확인, 달별 이어 쌓기, 첫 실행 14일 규칙, 출입처 브랜드 한 줄(현대·기아 증감률 15% 이상이면 B)."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_stats_watch as w  # noqa: E402
import smmt_registrations as s  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 18, 7, 30, tzinfo=KST)
CFG = json.loads((Path(__file__).resolve().parents[1] / "data" / "kr_stats.json").read_text(encoding="utf-8"))


def table(rows):
    return "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def page(month="November", brands=None, ytd=None, total=("159,681", "151,154", "5.6%"), years=("2026", "2025")):
    fuel = [["", month, "", "", "", ""], ["", years[0], years[1], "% change", "Mkt share ’26", "Mkt share ’25"],
            ["BEV", "54,711", "39,965", "36.9%", "34.3%", "26.4%"], ["TOTAL", *total, "", ""]]
    brands = brands or [("Genesis", "41", "0.0", "97", "0.1", "-57.7"), ("Hyundai", "4,753", "3.0", "6,562", "4.3", "-27.6"),
                        ("Kia", "7,793", "4.9", "7,932", "5.2", "-1.8"), ("Ford", "12,000", "7.5", "11,000", "7.3", "9.1")]
    filler = [(f"Brand{i}", f"{100 + i}", "0.1", f"{90 + i}", "0.1", "1.0") for i in range(30)]
    ytd = ytd or [("Hyundai", "73,398", "3.6", "87,570", "4.7", "-16.2"), ("Kia", "110,861", "5.4", "109,042", "5.8", "1.7")]
    top = [["", f"BEV top ten – {month}", ""], ["1", "TESLA MODEL 3", "3,503"], ["4", "KIA EV3", "1,334"]]
    top_ytd = [["", "Year-to-date", ""], ["1", "FORD puma", "46,295"], ["3", "KIA  sportage", "41,406"]]
    return ("<html><h6>November By Brand</h6>" + table(fuel) + table([["", month, "% Change"], *brands, *filler])
            + table([["", "YEAR-TO-DATE", "% Change"], *ytd, *filler]) + table(top) + table(top_ytd) + "</html>")


class Resp:
    def __init__(self, text="", status=200):
        self.text, self.status_code = text, status


class Session:
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def request(self, method, url, *, timeout=None, **kw):
        self.calls.append(url)
        return self.fn(url)


def http(fn):
    return w.Http(Session(fn), sleep=lambda x: None, gap=0)


def site(robots="User-agent: *\nDisallow: /wp-admin/\n", body=None, status=200):
    def fn(url):
        if url == s.ROBOTS:
            return Resp(robots) if isinstance(robots, str) else Resp("", robots)
        return Resp(body if body is not None else page(), status)
    return fn


class Parse(unittest.TestCase):
    def test_brand_table_ytd_and_market_total(self):
        got = s.parse(page(), NOW)
        self.assertEqual(got["period"], "2026-11")
        self.assertEqual(got["brands"]["Hyundai"], {"units": 4753, "share": 3.0, "prior": 6562, "priorShare": 4.3, "change": -27.6, "rank": 3})
        self.assertEqual(got["brands"]["Ford"]["rank"], 1)
        self.assertEqual(got["ytd"]["Kia"]["change"], 1.7)
        self.assertEqual(got["total"], {"units": 159681, "prior": 151154, "change": 5.6})
        self.assertNotIn("TESLA MODEL 3", got["brands"])                      # 모델 10위 표는 브랜드가 아니다
        self.assertEqual(got["models"], [{"list": "bev", "rank": 4, "name": "KIA EV3", "units": 1334},
                                         {"list": "ytd", "rank": 3, "name": "KIA sportage", "units": 41406}])   # 출입처 브랜드 모델만

    def test_month_without_year_takes_the_latest_past_month(self):
        self.assertEqual(s.parse(page(month="December", years=("", "")), dt.datetime(2027, 1, 6, 7, 30, tzinfo=KST))["period"], "2026-12")
        self.assertIsNone(s.parse("<html><table><tr><td>x</td></tr></table></html>", NOW))   # 표 꼴이 바뀌면 None(0건 아님)

    def test_first_run_fourteen_day_rule(self):
        self.assertTrue(s.fresh_first_run("2026-11", NOW))                          # 12-04 발표 → 12-18 = 14일
        self.assertFalse(s.fresh_first_run("2026-11", NOW + dt.timedelta(days=1)))
        self.assertFalse(s.fresh_first_run("2026-10", NOW))


class Collect(unittest.TestCase):
    def test_robots_block_or_unknown_means_no_page_call(self):
        sess = Session(site(robots="User-agent: ClaudeBot\nDisallow: /\n"))
        months, check = s.collect(CFG["smmt"], NOW, None, w.Http(sess, sleep=lambda x: None, gap=0))
        self.assertEqual((check["status"], months), ("blocked", {}))
        self.assertEqual(sess.calls, [s.ROBOTS])
        sess = Session(site(robots=503))
        months, check = s.collect(CFG["smmt"], NOW, {"smmtMonths": {"2026-10": {"brands": {}}}}, w.Http(sess, sleep=lambda x: None, gap=0))
        self.assertEqual((check["status"], list(months)), ("failed", ["2026-10"]))   # 지난 달 기록은 그대로, 0건 아님
        self.assertNotIn(s.PAGE, sess.calls)
        months, check = s.collect(CFG["smmt"], NOW, None, http(site(robots=404)))   # robots.txt 없음 = 허용
        self.assertEqual((check["status"], check["latest"]), ("ok", "2026-11"))

    def test_event_line_and_tier(self):
        months, _ = s.collect(CFG["smmt"], NOW, None, http(site()))
        e = s.event(months, "2026-11", CFG["smmt"], NOW)
        self.assertEqual((e["id"], e["kind"], e["tier"], e["company"], e["keyword"]), ("smmt:2026-11", "해외 신차 등록", "B", "현대차·기아", "영국"))
        self.assertEqual(e["text"], "영국 SMMT 2026-11 신차 등록: 현대 4,753대(전년 같은 달 6,562대 대비 -27.6%, 점유율 3.0%←4.3%, 3위) · "
                                    "기아 7,793대(전년 같은 달 7,932대 대비 -1.8%, 점유율 4.9%←5.2%, 2위) · "
                                    "제네시스 41대(전년 같은 달 97대 대비 -57.7%, 점유율 0.0%←0.1%, 34위) · 시장 전체 159,681대(+5.6%) · "
                                    "1~11월 현대 73,398대(-16.2%)·기아 110,861대(+1.7%) · "
                                    "10위 안 모델: 전기차 11월 KIA EV3 4위(1,334대) · 1~11월 KIA sportage 3위(41,406대)")
        # 현대·기아 모두 15% 안이면 C(제네시스는 대수가 작아 등급에 안 씀)
        calm = [("Genesis", "41", "0.0", "97", "0.1", "-57.7"), ("Hyundai", "6,000", "3.8", "6,100", "4.0", "-1.6"), ("Kia", "7,793", "4.9", "7,932", "5.2", "-1.8")]
        months, _ = s.collect(CFG["smmt"], NOW, None, http(site(body=page(brands=calm))))
        self.assertEqual(s.event(months, "2026-11", CFG["smmt"], NOW)["tier"], "C")


class KrStats(unittest.TestCase):
    def run_stats(self, now, previous, fn):
        return w.run(CFG, now=now, previous=previous, http=http(fn), car_sales=False, hs6=False, smmt=True)

    def route(self, smmt_fn):
        def fn(url):
            if url.startswith("https://www.smmt.co.uk/"):
                return smmt_fn(url)
            if url == w.KAIDA_PAGE:
                return Resp("<html></html>")
            return Resp("{}")
        return fn

    def test_first_run_within_fourteen_days_then_no_repeat_then_next_month(self):
        d1 = self.run_stats(NOW, None, self.route(site()))
        self.assertEqual([e["id"] for e in d1["events"] if e["kind"] == "해외 신차 등록"], ["smmt:2026-11"])
        self.assertIn("2026-11", d1["smmtMonths"])
        chk = next(c for c in d1["checks"] if c["source"] == s.SOURCE)
        self.assertEqual((chk["status"], chk["latest"]), ("ok", "2026-11"))
        d2 = self.run_stats(NOW + dt.timedelta(days=1), d1, self.route(site()))
        self.assertEqual(sum(e["kind"] == "해외 신차 등록" for e in d2["events"]), 1)          # 같은 달은 다시 안 올린다
        jan = dt.datetime(2027, 1, 7, 7, 30, tzinfo=KST)
        d3 = self.run_stats(jan, d2, self.route(site(body=page(month="December", years=("2026", "2025")))))
        self.assertEqual(sorted(d3["smmtMonths"]), ["2026-11", "2026-12"])
        self.assertIn("smmt:2026-12", [e["id"] for e in d3["events"]])

    def test_first_run_after_fourteen_days_is_baseline(self):
        d = self.run_stats(NOW + dt.timedelta(days=3), None, self.route(site()))
        self.assertFalse([e for e in d["events"] if e["kind"] == "해외 신차 등록"])
        self.assertIn("2026-11", d["smmtMonths"])


if __name__ == "__main__":
    unittest.main()
