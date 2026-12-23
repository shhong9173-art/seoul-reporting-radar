import datetime as dt
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import g2b_sanction_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
DIRECT = {"현대제철", "현대차", "아우디코리아", "폭스바겐코리아", "BMW코리아", "한국철강협회"}
CODES = {"현대제철": {"corp_code": "00000001"}, "현대자동차": {"corp_code": "00000002"}, "효성중공업": {"corp_code": "00000003"}}
BIZ = {"00000012": "666-81-66666", "00000001": "111-81-11111", "00000002": "222-81-22222", "00000003": "333-81-33333", "00000010": "444-81-44444", "00000011": "555-81-55555"}
ENV = {"DART_API_KEY": "d", "G2B_API_KEY": "g", "DATA_GO_KR_KEY": "x"}


def registry_zip(dl=False):
    rows = [("00000010", "폭스바겐그룹코리아"), ("00000020", "비엠더블유코리아"), ("00000021", "비엠더블유코리아"), ("00000011", "세아씨엠")]
    rows += [("00000012", "DL케미칼")] if dl else []
    rows += [(f"9{i:07d}", f"다른회사{i}") for i in range(1000)]
    xml = "<result>" + "".join(f"<list><corp_code>{c}</corp_code><corp_name>{n}</corp_name><stock_code> </stock_code></list>" for c, n in rows) + "</result>"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("CORPCODE.xml", xml)
    return buf.getvalue()


class R:
    def __init__(self, status, text):
        self.status_code, self.text = status, text

    def json(self):
        return json.loads(self.text)


class Api:
    def __init__(self, approved=("g",)):
        self.rows, self.approved, self.timeouts, self.calls = {}, set(approved), {}, []
        self.error, self.busy = "ReadTimeout", {}

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params)))
        if url == w.bizno_of.__globals__["DART"]:
            b = BIZ.get(params["corp_code"])
            return R(200, json.dumps({"status": "000", "bizr_no": b} if b else {"status": "013"}))
        if params["serviceKey"] not in self.approved:
            return R(200, "<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
        if self.timeouts.get(params["bizno"], 0) > 0:
            self.timeouts[params["bizno"]] -= 1
            raise type(self.error, (Exception,), {})()
        if self.busy.get(params["bizno"], 0) > 0:
            self.busy[params["bizno"]] -= 1
            return R(503, "<html>Service Unavailable</html>")
        items = self.rows.get(params["bizno"], [])
        return R(200, json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"items": items, "totalCount": len(items)}}}, ensure_ascii=False))


ROW = {"bizno": "1118111111", "corpNm": "현대제철(주)", "rsttInsttNm": "국가철도공단", "rsttBgnDt": "2026-11-01", "rsttEndDt": "2027-04-30"}


def at(day, hour=11):
    return dt.datetime(2026, 12, day, hour, 20, tzinfo=KST)


def run(api, now, prev=None, env=ENV, **kw):
    return w.run(now, prev, env, get=api.get, sleep=lambda s: None, direct=DIRECT, codes=CODES, fetch_registry=lambda key: registry_zip(), **kw)


def comp_status(doc, bizno):
    return next(c["status"] for c in doc["companies"] if (c.get("bizno") or "").replace("-", "") == bizno)


def comp(doc, name):
    return next(c for c in doc["companies"] if c["name"] == name)


class Targets(unittest.TestCase):
    def test_beats_without_associations_plus_related(self):
        t = w.beat_targets(DIRECT)
        self.assertNotIn(("한국철강협회", False), t)
        self.assertEqual([n for n, r in t if r], ["효성중공업", "일진전기", "세아씨엠"])

    def test_real_beat_list_maps_to_a_corp_code_or_a_legal_name(self):
        codes = w.load_codes()
        for name, _ in w.beat_targets():
            self.assertTrue(w.CODE_KEY.get(name, name) in codes or name in w.LEGAL, name)


class Registry(unittest.TestCase):
    def test_unique_name_or_single_listed_company_among_same_names(self):
        rows = [("00000030", "동성케미칼", ""), ("00000031", "동성케미칼", "102260"), ("00000032", "DL케미칼", ""),
                ("00000033", "쌍둥이", ""), ("00000034", "쌍둥이", "")] + [(f"9{i:07d}", f"다른회사{i}", "") for i in range(1000)]
        xml = "<result>" + "".join(f"<list><corp_code>{c}</corp_code><corp_name>{n}</corp_name><stock_code>{k}</stock_code></list>" for c, n, k in rows) + "</result>"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("CORPCODE.xml", xml)
        found, why = w.registry_codes("d", ["동성케미칼", "디엘케미칼", "DL케미칼", "쌍둥이"], fetch=lambda k: buf.getvalue())
        self.assertEqual(found, {"동성케미칼": "00000031", "디엘케미칼": None, "DL케미칼": "00000032", "쌍둥이": None})
        self.assertEqual(why, {"동성케미칼": "같은 이름 2곳 중 상장 법인", "디엘케미칼": "이름 없음", "쌍둥이": "같은 이름 2곳(상장 0곳)"})

    def test_dart_spelling_of_dongsung_comes_first(self):
        self.assertEqual(w.LEGAL["동성케미칼"][0], "동성케미컬")     # DART 법인 이름(11-29 두 번째 실행: '동성케미칼 이름 없음')
        self.assertIn("DL케미칼", w.LEGAL["DL케미칼"])

    def test_too_small_registry_is_an_error(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("CORPCODE.xml", "<result><list><corp_code>00000001</corp_code><corp_name>x</corp_name></list></result>")
        with self.assertRaises(ValueError):
            w.registry_codes("d", ["x"], fetch=lambda k: buf.getvalue())

    def test_second_candidate_name_is_used_and_new_candidates_refresh(self):
        api = Api()
        prev = run(api, at(1))
        prev["registry"] = {"at": at(1).date().isoformat(), "found": {"비엠더블유코리아": None, "세아씨엠": "00000011", "폭스바겐그룹코리아": "00000010"}}
        d = w.run(at(2), prev, ENV, get=api.get, sleep=lambda s: None, direct=DIRECT | {"DL케미칼"}, codes=CODES, fetch_registry=lambda key: registry_zip(dl=True))
        self.assertEqual(d["registry"]["found"]["DL케미칼"], "00000012")         # 새 후보 이름이 생겨 30일 전이라도 다시 읽음
        dl = comp(d, "DL케미칼")
        self.assertEqual((dl["corpCode"], dl["legal"]), ("00000012", "DL케미칼"))


class Watch(unittest.TestCase):
    def test_first_check_is_baseline_then_new_changed_and_gone(self):
        api = Api()
        api.rows["1118111111"] = [ROW]
        d1 = run(api, at(1))
        self.assertEqual(d1["status"], "ok")
        self.assertEqual(d1["events"], [])                              # 첫 조회는 기준선
        hs = comp(d1, "현대제철")
        self.assertTrue(hs["rows"][0]["baseline"])
        self.assertEqual(d1["checks"][0]["keyName"], "G2B_API_KEY")
        self.assertEqual(d1["fields"], sorted(ROW))
        # 아우디·폭스바겐은 같은 법인(폭스바겐그룹코리아) — 한 번만, BMW는 DART 이름이 둘이라 못 정함
        vw = comp(d1, "아우디코리아·폭스바겐코리아(폭스바겐그룹코리아)")
        self.assertEqual((vw["bizno"], vw["status"]), ("4448144444", "ok"))
        self.assertEqual(comp(d1, "BMW코리아")["status"], "DART 법인 못 찾음(비엠더블유코리아 같은 이름 2곳(상장 0곳))")
        self.assertEqual(comp(d1, "일진전기")["status"], "corp_code 없음")
        self.assertEqual(d1["registry"]["found"], {"비엠더블유코리아": None, "세아씨엠": "00000011", "폭스바겐그룹코리아": "00000010"})
        self.assertEqual(sum(1 for u, p in api.calls if p.get("bizno") == "4448144444"), 1)

        # 다음 날: 현대차에 새 제재 줄(A), 효성중공업(관련)에도(C). 사업자번호는 다시 받지 않는다.
        api.calls.clear()
        new = {"bizno": "2228122222", "corpNm": "현대자동차(주)", "rsttInsttNm": "조달청", "rsttBgnDt": "2026-12-01", "rsttEndDt": "2027-05-31"}
        api.rows["2228122222"] = [new]
        api.rows["3338133333"] = [{**new, "bizno": "3338133333", "corpNm": "효성중공업"}]
        d2 = run(api, at(2), d1)
        self.assertEqual(d2["counts"]["bizCalls"], 0)
        self.assertFalse([u for u, p in api.calls if "corp_code" in p])
        ev = {e["company"]: e for e in d2["events"]}
        self.assertEqual((ev["현대차"]["tier"], ev["현대차"]["kind"], ev["현대차"]["agency"], ev["현대차"]["end"]), ("A", "나라장터 부정당제재", "조달청", "2027-05-31"))
        self.assertIn("rsttInsttNm=조달청", ev["현대차"]["text"])
        self.assertNotIn("2228122222", ev["현대차"]["text"])           # 사업자번호 값은 줄에 안 쓴다
        self.assertEqual(ev["효성중공업"]["tier"], "C")
        self.assertIn("(관련 기업)", ev["효성중공업"]["text"])

        # 종료일만 바뀜 → 바뀜(B), 새 제재 아님
        api.rows["2228122222"] = [{**new, "rsttEndDt": "2027-02-28"}]
        d3 = run(api, at(3), d2)
        chg = [e for e in d3["events"] if e["kind"] == "부정당제재 내용 바뀜"]
        self.assertEqual(len(chg), 1)
        self.assertEqual(chg[0]["tier"], "B")
        self.assertIn("rsttEndDt 2027-05-31→2027-02-28", chg[0]["text"])
        self.assertEqual(comp(d3, "현대차")["rows"][0]["firstSeen"], at(2).isoformat())
        self.assertEqual(d3["counts"]["new"], 0)

        # 한 번 안 보이면 보류, 두 번째에 사라짐 — 종료일 전이라 B
        api.rows["2228122222"] = []
        d4 = run(api, at(4), d3)
        self.assertEqual((d4["counts"]["held"], d4["counts"]["gone"], d4["counts"]["rows"]), (1, 0, 2))   # 현대제철·효성중공업 줄은 그대로
        self.assertFalse([e for e in d4["events"] if e["kind"] == "부정당제재 줄 사라짐"])
        d5 = run(api, at(7), d4)
        gone = [e for e in d5["events"] if e["kind"] == "부정당제재 줄 사라짐"]
        self.assertEqual([(e["company"], e["tier"]) for e in gone], [("현대차", "B")])
        self.assertIn("종료일 2027-02-28 전에 목록에서 빠짐 — 효력정지 가처분", gone[0]["text"])
        self.assertEqual(comp(d5, "현대차")["rows"], [])
        self.assertEqual(comp(d5, "현대차")["gone"][0]["end"], "2027-02-28")

    def test_expired_sanction_leaving_is_c(self):
        api = Api()
        old = {**ROW, "rsttEndDt": "2026-12-02"}
        api.rows["1118111111"] = [old]
        d = run(api, at(1))
        api.rows["1118111111"] = []
        d = run(api, at(3), d)
        d = run(api, at(4), d)
        gone = [e for e in d["events"] if e["kind"] == "부정당제재 줄 사라짐"]
        self.assertEqual(gone[0]["tier"], "C")
        self.assertIn("종료일 2026-12-02이 지나 목록에서 빠짐(기간 끝남)", gone[0]["text"])

    def test_unapproved_key_falls_back_and_timeouts_retry_once(self):
        api = Api(approved=("x",))
        api.timeouts["1118111111"] = 1          # 한 번 시간 초과 → 다시 불러 정상
        api.timeouts["2228122222"] = 4          # 네 번(바로 다시 묻기·모두 끝난 뒤 30초·60초 차례까지) → 이 회사만 미확인
        d = run(api, at(1))
        self.assertEqual(d["checks"][0]["keyName"], "DATA_GO_KR_KEY")
        self.assertEqual(comp(d, "현대제철")["status"], "ok")
        self.assertEqual(comp(d, "현대차")["status"], "ReadTimeout")
        self.assertEqual(d["status"], "partial")
        self.assertEqual(d["counts"]["errors"], {"ReadTimeout": 1})
        self.assertEqual((d["counts"]["secondPass"], d["counts"].get("recovered", 0)), (2, 0))
        # 미확인 회사는 다음 정상 조회가 기준선
        api.rows["2228122222"] = [ROW]
        d2 = run(api, at(2), d)
        self.assertEqual([e for e in d2["events"] if e["company"] == "현대차"], [])

    def test_second_pass_waits_only_when_something_failed_12_17(self):
        # 12-12~12-17: 같은 8곳이 매 실행 ConnectionError(호출 6번에 한 번꼴) — 모두 끝난 뒤 30초 쉬고 한 번 더
        api = Api()
        waits = []
        w.run(at(1), None, ENV, get=api.get, sleep=waits.append, direct=DIRECT, codes=CODES, fetch_registry=lambda key: registry_zip())
        self.assertNotIn(w.SECOND_WAIT, waits)
        self.assertTrue(all(x == w.PAUSE for x in waits))
        api.error = "ConnectionError"
        api.timeouts["2228122222"] = 2
        waits = []
        d = w.run(at(2), None, ENV, get=api.get, sleep=waits.append, direct=DIRECT, codes=CODES, fetch_registry=lambda key: registry_zip())
        self.assertEqual(waits.count(w.SECOND_WAIT), 1)
        self.assertNotIn(60.0, waits)                                         # 30초 차례에서 회복했으면 60초 차례는 없다
        self.assertEqual((comp(d, "현대차")["status"], d["counts"]["recovered"], d["status"]), ("ok", 1, "ok"))

    def test_time_budget_stops_calls_and_rounds_12_17(self):
        # 12-17 오후: 응답 없는 시간 초과가 이어져 작업 상한 15분에 걸려 취소(저장 없음) — 실행 시간 상한을 둔다
        api = Api()
        timeouts = []
        orig = api.get

        def get(url, params=None, timeout=None):
            if params and "serviceKey" in params:
                timeouts.append(timeout)
            return orig(url, params, timeout)
        t = [0.0]

        def clock():
            t[0] += 300.0       # 부를 때마다 300초 흐른 셈 — 둘째 회사부터 9분 상한을 넘긴다
            return t[0]
        d = w.run(at(1), None, ENV, get=get, sleep=lambda s: None, direct=DIRECT, codes=CODES, fetch_registry=lambda key: registry_zip(), clock=clock)
        self.assertEqual(set(timeouts), {w.CALL_TIMEOUT})                    # 한 번에 12초까지만
        over = [c for c in d["companies"] if c.get("status") == "시간 상한 — 다음 실행"]
        self.assertTrue(over)
        self.assertEqual(d["counts"]["overBudget"], len(over))
        self.assertEqual(d["status"], "partial")
        self.assertIn("시간 상한으로 못 부른 곳", w.log_line(d))
        # 다시 묻기 차례는 상한을 넘기면 시작하지 않는다
        api2 = Api()
        api2.error = "ConnectionError"
        api2.timeouts["2228122222"] = 2
        waits = []
        old_budget = w.ROUND_BUDGET
        w.ROUND_BUDGET = 0                  # 회사 조회는 다 했는데 다시 묻기를 시작하면 상한을 넘는 경우
        try:
            d2 = w.run(at(2), None, ENV, get=api2.get, sleep=waits.append, direct=DIRECT, codes=CODES, fetch_registry=lambda key: registry_zip(),
                       clock=lambda: 0.0)
        finally:
            w.ROUND_BUDGET = old_budget
        self.assertNotIn(w.SECOND_WAIT, waits)
        self.assertEqual(comp(d2, "현대차")["status"], "ConnectionError")

    def test_log_shows_first_pass_time_and_slow_calls_12_23(self):
        # 12-23 14:42: 첫 차례가 6분 넘게 걸려 다시 묻기를 못 했다 — 어디서 시간이 드는지 로그에 남긴다
        api = Api()
        t = [0.0]
        orig = api.get

        def get(url, params=None, timeout=None):
            if params and "serviceKey" in params:
                t[0] += 12.0 if params["bizno"] == "2228122222" else 2.0
            return orig(url, params, timeout)
        d = w.run(at(1), None, ENV, get=get, sleep=lambda s: None, direct=DIRECT, codes=CODES, fetch_registry=lambda key: registry_zip(),
                  clock=lambda: t[0])
        c = d["counts"]
        self.assertEqual((c["callMaxSecs"], c["slowCalls"]), (12.0, 1))
        self.assertEqual(c["firstPassSecs"], round(t[0]))
        self.assertIn(f"첫 차례 {c['firstPassSecs']}초(회사당 최장 12.0초 · 10초 넘은 곳 1)", w.log_line(d))

    def test_outage_stops_calls_before_any_success_12_23(self):
        # 12-23 11:20: 조달청 API에 닿지 않아 첫 19곳 ConnectTimeout 뒤 31곳 시간 상한 — 9분을 다 쓰고 실패했다
        old = w.OUTAGE_STOP
        w.OUTAGE_STOP = 2
        try:
            api = Api()
            api.error = "ConnectTimeout"
            for b in BIZ.values():
                api.timeouts[b.replace("-", "")] = 99
            waits = []
            d = w.run(at(1), None, ENV, get=api.get, sleep=waits.append, direct=DIRECT, codes=CODES, fetch_registry=lambda key: registry_zip())
            asked = [p for u, p in api.calls if "bizno" in p]
            self.assertEqual(len(asked), 4)                                   # 2곳 × (처음 + 3초 뒤 한 번 더)
            self.assertNotIn(w.SECOND_WAIT, waits)                            # 다시 묻기 차례도 없다
            skipped = [c for c in d["companies"] if c.get("status") == w.OUTAGE_STATUS]
            self.assertTrue(skipped)
            self.assertEqual(d["counts"]["outageSkipped"], len(skipped))
            self.assertEqual(d["status"], "failed")
            self.assertIn("조달청 접속 불가로 멈춤(정상 없이 앞 2곳 연속 연결 오류)", w.log_line(d))
            # 정상 조회가 한 곳이라도 있으면 뒤에 연결 오류가 이어져도 멈추지 않는다
            api2 = Api()
            api2.error = "ConnectTimeout"
            bs = sorted(b.replace("-", "") for b in BIZ.values())
            d2 = run(api2, at(2))
            first = [p["bizno"] for u, p in api2.calls if "bizno" in p][0]
            api3 = Api()
            api3.error = "ConnectTimeout"
            for b in bs:
                if b != first:
                    api3.timeouts[b] = 99
            d3 = run(api3, at(3))
            self.assertEqual(comp_status(d3, first), "ok")
            self.assertNotIn("outageAfter", d3["counts"])
            self.assertFalse([c for c in d3["companies"] if c.get("status") == w.OUTAGE_STATUS])
            self.assertTrue(d2["status"] in ("ok", "partial"))
        finally:
            w.OUTAGE_STOP = old

    def test_last_runs_failures_go_first_and_keep_a_streak_12_22(self):
        # 12-18~12-22: 같은 2곳이 매 실행 다시 묻기까지 ConnectionError — 이름순 같은 차례라 회사 문제인지 차례 문제인지 못 가렸다
        api = Api()
        api.error = "ConnectionError"
        api.timeouts["2228122222"] = 4
        d = run(api, at(1))
        self.assertEqual(comp(d, "현대차")["status"], "ConnectionError")
        self.assertEqual(comp(d, "현대차")["failStreak"], 1)
        self.assertNotIn("priorFailed", d["counts"])
        # 다음 실행: 지난번 실패한 곳을 맨 앞에 묻는다
        api.timeouts["2228122222"] = 4
        api.calls = []
        d2 = run(api, at(2), d)
        asked = [p["bizno"] for u, p in api.calls if "bizno" in p]
        self.assertEqual(asked[0], "2228122222")
        self.assertEqual(comp(d2, "현대차")["failStreak"], 2)
        self.assertEqual((d2["counts"]["priorFailed"], d2["counts"]["priorRecovered"]), (1, 0))
        self.assertIn("지난 실행 실패 1곳 먼저 물음(회복 0)", w.log_line(d2))
        # 12-23: 원천 줄에 한 회사가 연달아 실패한 가장 긴 횟수를 남긴다(수집 상태가 원천 전체 연속 실패와 구분하게)
        self.assertEqual((d["checks"][0]["companyStreak"], d2["checks"][0]["companyStreak"]), (1, 2))
        # 회복하면 연속 횟수는 없어진다
        d3 = run(api, at(3), d2)
        self.assertEqual(comp(d3, "현대차")["status"], "ok")
        self.assertNotIn("failStreak", comp(d3, "현대차"))
        self.assertNotIn("companyStreak", d3["checks"][0])
        self.assertEqual((d3["counts"]["priorFailed"], d3["counts"]["priorRecovered"]), (1, 1))

    def test_ssl_error_and_server_busy_also_retry_once(self):
        api = Api()
        api.error = "SSLError"
        api.timeouts["1118111111"] = 1          # 12-11 20:00 UTC 실행: SSLError ×3 — 한 번 더 물어 정상
        api.busy["2228122222"] = 1              # HTTP 503 한 번 → 다시 물어 정상
        d = run(api, at(1))
        self.assertEqual((comp(d, "현대제철")["status"], comp(d, "현대차")["status"]), ("ok", "ok"))
        self.assertEqual(d["status"], "ok")
        api.timeouts["1118111111"] = 2          # 두 번 연속 실패 → 모두 끝난 뒤 둘째 차례에서 정상(12-17)
        d2 = run(api, at(2), d)
        self.assertEqual((d2["status"], d2["counts"]["errors"], d2["counts"]["recovered"]), ("ok", {}, 1))
        api.timeouts["1118111111"] = 3          # 세 번 연속 → 60초 차례에서 정상
        d2b = run(api, at(2), d)
        self.assertEqual((d2b["status"], d2b["counts"]["recovered"], d2b["counts"]["secondPass"]), ("ok", 1, 2))
        api.timeouts["1118111111"] = 4          # 네 번 연속이면 그 회사만 미확인
        d3 = run(api, at(3), d2)
        self.assertEqual(d3["counts"]["errors"], {"SSLError": 1})
        self.assertEqual(d3["status"], "partial")

    def test_no_approved_key_is_failed_and_no_key_is_unset(self):
        d = run(Api(approved=()), at(1))
        self.assertEqual(d["status"], "failed")
        self.assertEqual(comp(d, "현대제철")["status"], "열쇠 승인 안 됨")
        self.assertEqual(d["checks"][0]["keyStatus"], {"G2B_API_KEY": "code 30", "DATA_GO_KR_KEY": "code 30"})
        self.assertEqual(run(Api(), at(1), env={"DART_API_KEY": "d"})["status"], "unset")

    def test_registry_failure_keeps_last_codes(self):
        api = Api()
        d1 = run(api, at(1))

        def boom(key):
            raise OSError("down")
        d2 = w.run(at(2) + dt.timedelta(days=40), d1, ENV, get=api.get, sleep=lambda s: None, direct=DIRECT, codes=CODES, fetch_registry=boom)
        self.assertEqual(d2["registry"]["found"]["폭스바겐그룹코리아"], "00000010")
        self.assertEqual(d2["checks"][1]["status"], "failed")

    def test_log_line_has_counts_and_field_names_only(self):
        api = Api()
        api.rows["1118111111"] = [ROW]
        d = run(api, at(1))
        line = w.log_line(d, first=True)
        self.assertIn("지금 제재 줄 1줄(1곳)", line)
        self.assertIn("칸 bizno, corpNm, rsttBgnDt, rsttEndDt, rsttInsttNm", line)
        for value in ("현대제철", "1118111111", "국가철도공단", "2027-04-30", "폭스바겐"):
            self.assertNotIn(value, line)

    def test_end_date_shapes(self):
        self.assertEqual(w.end_date({"rsttEndDt": "20270430"}), "2027-04-30")
        self.assertEqual(w.end_date({"제재기간": "2026.11.01 ~ 2027.04.30"}), "2027-04-30")
        self.assertIsNone(w.end_date({"rsttBgnDt": "2026-11-01"}))


if __name__ == "__main__":
    unittest.main()
