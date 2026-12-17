"""굴뚝 측정: 사업장 가동 중단(A)은 측정기 쪽 상태 글자('기기점검'·'보수중' 등) 배출구를 세지 않는다.
12-12 운영: 세아창원특수강 '평소 움직이던 4개 중 2개' A가 193번('가동중지')과 5번('기기점검', 값 0.12)으로 났다."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kr_stack_watch as w  # noqa: E402
from test_kr_stack_watch import Api, CFG, KST, row  # noqa: E402

CFG_H = {"companies": [c for c in CFG["companies"] if c["company"] == "현대제철"]}
START = dt.datetime(2026, 11, 30, 2, 0, tzinfo=KST)
SITE = "현대제철㈜"


def world(t, stop_from, second):
    """배출구 1~4번이 늘 돈다. stop_from 뒤로 1번은 '가동중지', 2번은 second('기기점검' 또는 '가동중지')로 값이 낮다."""
    rows = []
    for c in ("1", "2", "3", "4"):
        r = row(SITE, "충청남도", c, t, 20.0)
        if t >= stop_from and c == "1":
            r = row(SITE, "충청남도", c, t, None)
            r["sox_mesure_value"] = "가동중지"
        elif t >= stop_from and c == "2":
            r = row(SITE, "충청남도", c, t, 0.1)
            if second == "가동중지":
                r = row(SITE, "충청남도", c, t, None)
            r["nox_mesure_value"] = second
        rows.append(r)
    return rows


def run(second):
    stop_from = START + dt.timedelta(days=4)
    doc = None
    for i in range(8 * 6):
        t = START + dt.timedelta(hours=3 * i)
        doc = w.run(CFG_H, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(world(t, stop_from, second)), sleep=lambda s: None)
    return [e for e in doc["events"] if e["kind"] == "사업장 가동 중단 신호" and e["site"] == SITE]


class DownInstrumentTest(unittest.TestCase):
    def test_instrument_status_outlet_does_not_make_plant_down(self):
        self.assertEqual(run("기기점검"), [])

    def test_two_real_halts_still_plant_down(self):
        self.assertTrue(run("가동중지"))  # 등급은 뒤 규칙(앞선 가동중지 전환 알림 등)이 정한다


if __name__ == "__main__":
    unittest.main()
