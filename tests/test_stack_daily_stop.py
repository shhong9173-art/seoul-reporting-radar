"""굴뚝 측정: 평일 교대 공장의 매일 저녁 멈춤(12-12 운영: 현대차 울산 509·519·520·535번이 매일 17:00~다음 날 08:00 멈춤 —
'배출구 멈춤 신호'가 12-08·12-09·12-11·12-12 밤마다 떴다)은 앞선 멈춤 기록이 같은 시각으로 되풀이되면 새 멈춤 신호로 내지 않는다."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kr_stack_watch as w  # noqa: E402
from test_kr_stack_watch import Api, CFG, KST, row  # noqa: E402

CFG_KIA = {"companies": [c for c in CFG["companies"] if c["company"] == "기아"]}
START = dt.datetime(2026, 11, 30, 7, 0, tzinfo=KST)  # 월요일


def hwaseong(t, stuck_from=None):
    """배출구 1·2번은 평일 낮(08~17시)만 돌고, 3~6번은 늘 돈다. stuck_from 뒤로는 3·4번도 멈춘다(진짜 멈춤)."""
    day = t.weekday() < 5 and 8 <= t.hour < 17
    rows = [row("기아㈜화성공장", "경기도", c, t, 20.0 if day else 0.0) for c in ("1", "2")]
    for c in ("3", "4", "5", "6"):
        stuck = stuck_from is not None and t >= stuck_from and c in ("3", "4")
        rows.append(row("기아㈜화성공장", "경기도", c, t, 0.0 if stuck else 20.0))
    return rows


def run_days(n_runs, stuck_from=None):
    doc = None
    for i in range(n_runs):
        t = START + dt.timedelta(hours=3 * i)
        doc = w.run(CFG_KIA, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(hwaseong(t, stuck_from)), sleep=lambda s: None)
    return doc


def stops(doc):
    return [e for e in doc["events"] if e["kind"] in ("배출구 멈춤 신호", "사업장 가동 중단 신호") and "화성" in e["site"]]


class DailyStopTest(unittest.TestCase):
    def test_daily_evening_stop_is_not_a_new_stop_after_it_repeats(self):
        doc = run_days(8 * 5)  # 월 07:00 ~ 금 밤(5일)
        got = stops(doc)
        # 첫 두 저녁은 아직 되풀이인지 모른다 — 그 뒤 같은 시각 멈춤은 신호 없음
        self.assertLessEqual(len(got), 2, [(e["detectedAt"], e["text"][:80]) for e in got])
        st = next(s for s in doc["sites"] if s["name"] == "기아㈜화성공장")
        self.assertTrue(st["stacks"]["1"].get("stopLog"))

    def test_daily_stop_helper(self):
        now = dt.datetime(2026, 12, 12, 0, 20, tzinfo=KST)
        st = {"stoppedSince": "2026-12-11 17:00", "stopLog": [["2026-11-20 17:00", "2026-11-23 08:00"], ["2026-12-10 17:00", "2026-12-11 08:00"]]}
        self.assertTrue(w.daily_stop(st, now))
        # 다른 시각에 시작한 멈춤·사흘 넘은 멈춤은 세지 않는다
        self.assertFalse(w.daily_stop({**st, "stoppedSince": "2026-12-11 11:00"}, now))
        self.assertFalse(w.daily_stop({**st, "stopLog": [["2026-12-01 17:00", "2026-12-05 08:00"], ["2026-12-10 17:00", "2026-12-11 08:00"]]}, now))
        self.assertFalse(w.daily_stop({"stoppedSince": "2026-12-11 17:00"}, now))
        # 자정을 넘는 시각 차(23:30과 00:10)도 한 시간 안
        self.assertTrue(w.daily_stop({"stoppedSince": "2026-12-11 00:10", "stopLog": [["2026-12-09 23:30", "2026-12-10 08:00"], ["2026-12-10 23:40", "2026-12-11 08:00"]]}, now))

    def test_real_stop_of_other_outlets_still_signals(self):
        stuck = START + dt.timedelta(days=3, hours=4)  # 목 11:00부터 3·4번 멈춤
        doc = run_days(8 * 5, stuck_from=stuck)
        got = [e for e in stops(doc) if "3번" in e["text"] or "4번" in e["text"]]
        self.assertTrue(got)


if __name__ == "__main__":
    unittest.main()
