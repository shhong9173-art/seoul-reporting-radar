import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import epo_ops_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 14, 6, 40, tzinfo=KST)
GREEN = "idle (images=green:200, inpadoc=green:60, other=green:1000, retrieval=green:200, search=green:30)"
BLACK = "overloaded (images=green:50, inpadoc=green:30, other=green:1000, retrieval=green:50, search=black:0)"


def ex(cc, no, kind, date, applicants, title="Battery module", lang="en", family="123"):
    return {"@country": cc, "@doc-number": no, "@kind": kind, "@family-id": family, "bibliographic-data": {
        "publication-reference": {"document-id": [
            {"@document-id-type": "docdb", "country": {"$": cc}, "doc-number": {"$": no}, "kind": {"$": kind}, "date": {"$": date}},
            {"@document-id-type": "epodoc", "doc-number": {"$": f"{cc}{no}"}, "date": {"$": date}}]},
        "invention-title": [{"@lang": "de", "$": "Batteriemodul"}, {"@lang": lang, "$": title}],
        "parties": {"applicants": {"applicant": [
            {"@data-format": "epodoc", "applicant-name": {"name": {"$": f"{n.upper()} [KR]"}}} for n in applicants] + [
            {"@data-format": "original", "applicant-name": {"name": {"$": n}}} for n in applicants]}},
        "classifications-ipcr": {"classification-ipcr": [{"text": {"$": "H01M  50/204       A I"}}, {"text": {"$": "B60L  53/80 A I"}}]},
        "application-reference": {"document-id": {"@document-id-type": "epodoc", "doc-number": {"$": "EP24123456"}, "date": {"$": "20240305"}}},
        "priority-claims": {"priority-claim": {"document-id": {"@document-id-type": "epodoc", "doc-number": {"$": "KR20230045678"}, "date": {"$": "20230410"}}}},
    }}


def body(docs, total=None):
    return {"ops:world-patent-data": {"ops:biblio-search": {
        "@total-result-count": str(len(docs) if total is None else total),
        "ops:search-result": {"exchange-documents": [{"exchange-document": d} for d in docs] if len(docs) != 1 else {"exchange-document": docs[0]}}}}}


class Resp:
    def __init__(self, status, payload=None, text="", headers=None):
        self.status_code, self._p, self.text, self.headers = status, payload, text, headers or {"X-Throttling-Control": GREEN}

    def json(self):
        return self._p


NOT_FOUND = Resp(404, text='<fault xmlns="http://ops.epo.org"><code>SERVER.EntityNotFound</code><message>No results found</message></fault>')
ROBOT = Resp(403, text='<fault><code>CLIENT.RobotDetected</code><message>Recent behaviour implies you are a robot.</message></fault>',
             headers={"X-Throttling-Control": BLACK})


class Fake:
    def __init__(self, answers, token_status=200):
        self.answers, self.calls, self.posts, self.sleeps, self.token_status = answers, [], 0, [], token_status

    def post(self, url, **kw):
        self.posts += 1
        assert kw["auth"] == ("k", "s")
        return Resp(self.token_status, {"access_token": "tok", "expires_in": "1199"} if self.token_status == 200 else None)

    def get(self, url, params=None, headers=None, timeout=None):
        assert headers["Authorization"] == "Bearer tok"
        self.calls.append((params["q"], headers["X-OPS-Range"]))
        for name, resp in self.answers:
            if f'pa="{name}"' in params["q"]:
                if not callable(resp):
                    return resp
                try:
                    return resp(headers["X-OPS-Range"], params["q"])
                except TypeError:
                    return resp(headers["X-OPS-Range"])
        return NOT_FOUND

    def sleep(self, s):
        self.sleeps.append(s)


CFG = {"companies": [
    {"company": "현대자동차", "query": "Hyundai Motor", "accept": "HYUNDAI MOTOR|현대자동차"},
    {"company": "포스코", "query": "POSCO", "accept": "^POSCO(?: HOLDINGS)?(?:[ ,]*(?:INC|CO|CORP|CORPORATION|COMPANY|LTD)\\.?)*\\s*$|^(?:주식회사\\s*)?포스코(?:홀딩스)?(?:\\s*주식회사)?$",
     "exclude": "FUTURE\\s*M|INTERNATIONAL|퓨처엠"},
    {"company": "LG화학", "query": "LG Chem", "accept": "LG CHEM|엘지화학"},
]}


def go(fake, previous=None, now=NOW, only=None, key="k"):
    return w.run(CFG, previous, now, key=key, secret="s", post=fake.post, get=fake.get, sleep=fake.sleep, only=only)


class ThrottleTests(unittest.TestCase):
    def test_parse_header(self):
        self.assertEqual(w.throttle(BLACK), ("overloaded", "black", 0))
        self.assertEqual(w.throttle(GREEN), ("idle", "green", 30))
        self.assertEqual(w.throttle(None), (None, None, None))

    def test_push_never_calls_epo_12_19(self):
        prev = {"status": "partial", "generatedAt": "2026-12-19T14:40:00+09:00"}
        self.assertEqual(w.event_plan({"현대자동차", "포스코"}, prev, event="push"), set())      # 재시도 계획이 있어도 병합 실행은 잇기만
        self.assertEqual(w.event_plan(None, prev, event="push"), set())                         # 정기 전체 조회 차례여도
        self.assertEqual(w.event_plan({"포스코"}, prev, event="workflow_dispatch"), {"포스코"})  # 예약 칸(Cloudflare 요청)은 그대로
        self.assertIsNone(w.event_plan(None, None, event="push"))                               # 이전 결과가 없으면(첫 실행) 그대로
        self.assertEqual(w.event_plan({"포스코"}, prev, force=True, event="push"), {"포스코"})

    def test_skip_reason_names_why_epo_was_not_called_12_19(self):
        # 12-19 15:22 병합 실행: 직전 결과가 partial(대기 24)인데 기록은 '직전 결과(3일 안)가 정상'이었다
        partial = {"status": "partial"}
        self.assertEqual(w.skip_reason(partial, NOW, "push"), "병합(push) 실행")
        self.assertEqual(w.skip_reason(partial, dt.datetime(2026, 12, 18, 10, 50, tzinfo=KST), "schedule"), "평일 실행(국내 공개 다시 잇기만)")
        self.assertEqual(w.skip_reason({"status": "complete"}, NOW, "schedule"), "직전 결과(3일 안)가 완료")   # NOW는 토요일
        self.assertEqual(w.skip_reason(partial, NOW, "workflow_dispatch"), "다시 부를 회사 없음")

    def test_gap(self):
        self.assertIsNone(w.gap("overloaded", "black", 0))
        self.assertIsNone(w.gap("busy", "red", 5))
        self.assertGreaterEqual(w.gap("idle", "green", 30), 3.0)
        self.assertGreaterEqual(w.gap("overloaded", "green", 30), 10.0)
        self.assertGreaterEqual(w.gap("busy", "yellow", 10), 12.0)
        # 12-19: busy 5초 간격에서 RobotDetected가 두 번 — 바쁨 12초·과부하 15초·여유 6초 아래로는 묻지 않는다
        self.assertEqual(w.gap("busy", "green", 30), 12.0)
        self.assertEqual(w.gap("overloaded", "green", 30), 15.0)
        self.assertEqual(w.gap("idle", "green", 30), 6.0)
        self.assertEqual(w.gap("busy", "green", 4), 30.0)          # 분당 4번이면 그 두 배 간격


class ParseTests(unittest.TestCase):
    def test_single_and_list(self):
        total, rows = w.parse(body([ex("EP", "4567890", "A1", "20261104", ["Hyundai Motor Company", "Kia Corporation"])]))
        self.assertEqual(total, 1)
        r = rows[0]
        self.assertEqual(r["id"], "EP4567890A1")
        self.assertEqual(r["date"], "2026-11-04")
        self.assertEqual(r["title"], "Battery module")
        self.assertEqual(r["titleLang"], "en")
        self.assertIn("Hyundai Motor Company", r["applicants"])
        self.assertIn("HYUNDAI MOTOR COMPANY", r["applicants"])  # [KR] 꼬리 제거
        self.assertEqual(r["ipc"], ["H01M 50/204", "B60L 53/80"])
        self.assertEqual(r["priority"], {"number": "KR20230045678", "date": "2023-04-10", "country": "KR"})
        self.assertEqual(r["priorities"], [r["priority"]])
        self.assertEqual(r["applicationDate"], "2024-03-05")
        self.assertTrue(r["url"].endswith("pn%3DEP4567890A1"))
        total, rows = w.parse(body([ex("WO", "2026123456", "A1", "20261105", ["LG CHEM, LTD."]),
                                    ex("EP", "4567891", "A1", "20261104", ["LG Chem Ltd"])]))
        self.assertEqual([r["id"] for r in rows], ["WO2026123456A1", "EP4567891A1"])

    def test_title_fallback_when_no_english(self):
        _, rows = w.parse(body([ex("WO", "2026000001", "A1", "20261105", ["엘지화학"], title="전지", lang="ko")]))
        self.assertEqual(rows[0]["title"], "Batteriemodul")


class RunTests(unittest.TestCase):
    def test_first_run_is_baseline_then_new(self):
        # 기준선은 공개일이 14일 넘게 지난 것(12-18: AGENTS.md 12-01 — 지난 14일 안 공개는 첫 실행에도 새 공개)
        hy = [ex("EP", "4567890", "A1", "20261020", ["Hyundai Motor Company"])]
        fake = Fake([("Hyundai Motor", Resp(200, body(hy)))])
        doc = go(fake)
        self.assertEqual(doc["status"], "complete")
        self.assertEqual(doc["fresh"], [])
        self.assertFalse(doc["filings"][0]["isNew"])
        self.assertIn('pd within "20260717 20261114"', fake.calls[0][0])   # 첫 실행 120일
        self.assertIn("(pn=EP or pn=WO)", fake.calls[0][0])
        self.assertEqual(doc["baselinedCompanies"], ["현대자동차", "포스코", "LG화학"])
        hy2 = hy + [ex("WO", "2026200000", "A1", "20261119", ["현대자동차주식회사", "기아 주식회사"])]
        fake2 = Fake([("Hyundai Motor", Resp(200, body(hy2)))])
        doc2 = go(fake2, previous=doc, now=NOW + dt.timedelta(days=7))
        self.assertEqual(doc2["fresh"], ["WO2026200000A1"])
        self.assertIn('pd within "20261017 20261121"', fake2.calls[0][0])  # 이후 35일
        new = next(f for f in doc2["filings"] if f["id"] == "WO2026200000A1")
        self.assertTrue(new["isNew"])
        self.assertEqual(new["companies"], ["현대자동차"])
        old = next(f for f in doc2["filings"] if f["id"] == "EP4567890A1")
        self.assertFalse(old["isNew"])

    def test_first_run_recent_publication_is_new_12_18(self):
        # AGENTS.md(12-01): 새 감시의 첫 실행은 기준선이지만 자기 날짜가 지난 14일 안인 항목은 새 항목 — 첫 미국 조회(12-19)에서 12-05 뒤 공개가
        # 기준선에 묻히지 않게(12-15 경쟁지 「한화솔루션 … 美 특허 2건 공개」 같은 공개)
        hy = [ex("EP", "4567890", "A1", "20261020", ["Hyundai Motor Company"]), ex("EP", "4567891", "A1", "20261110", ["Hyundai Motor Company"])]
        doc = go(Fake([("Hyundai Motor", Resp(200, body(hy)))]))
        self.assertEqual(doc["fresh"], ["EP4567891A1"])                         # 11-10(4일 전)은 새 공개, 10-20(25일 전)은 기준선
        self.assertEqual({f["id"]: f["isNew"] for f in doc["filings"]}, {"EP4567890A1": False, "EP4567891A1": True})

    def test_posco_affiliate_excluded_and_others_noted(self):
        po = [ex("EP", "1000001", "A1", "20261104", ["POSCO FUTURE M CO., LTD."]),
              ex("WO", "2026000002", "A1", "20261105", ["POSCO Co., Ltd", "Research Institute of Industrial Science & Technology"])]
        doc = go(Fake([("POSCO", Resp(200, body(po)))]))
        c = next(c for c in doc["checks"] if c["company"] == "포스코")
        self.assertEqual((c["total"], c["matched"]), (2, 1))
        self.assertIn("POSCO FUTURE M CO., LTD.", c["otherApplicants"])
        self.assertEqual([f["id"] for f in doc["filings"]], ["WO2026000002A1"])

    def test_zero_results_is_ok_not_failure(self):
        doc = go(Fake([]))
        self.assertEqual(doc["status"], "complete")
        self.assertTrue(all(c["status"] == "ok" and c["total"] == 0 for c in doc["checks"]))

    def test_black_signal_stops_remaining(self):
        black = Resp(200, body([ex("EP", "4567890", "A1", "20261104", ["Hyundai Motor Company"])]), headers={"X-Throttling-Control": BLACK})
        fake = Fake([("Hyundai Motor", black)])
        doc = go(fake)
        self.assertEqual(len(fake.calls), 1)                  # 멈춘 뒤 더 묻지 않음
        self.assertEqual([c["status"] for c in doc["checks"]], ["ok", "waiting", "waiting"])
        self.assertIn("black", doc["checks"][1]["reason"])
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(doc["throttle"]["search"], "black")
        self.assertEqual(fake.sleeps, [])
        self.assertEqual(doc["baselinedCompanies"], ["현대자동차"])

    def test_robot_403_stops_and_is_waiting(self):
        fake = Fake([("Hyundai Motor", ROBOT)])
        doc = go(fake)
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(doc["status"], "waiting")
        self.assertTrue(all(c["status"] == "waiting" for c in doc["checks"]))
        self.assertIn("CLIENT.RobotDetected", doc["checks"][0]["reason"])

    def test_robot_streak_pauses_same_weekend_retries_12_20(self):
        # 12-19 06:40·14:40·12-20 06:40 세 번 연속 RobotDetected(간격 12초에서도 회사 둘 만에) — 연속 두 번 거절되면 그 주말 남은 재시도는 쉼
        first = go(Fake([("Hyundai Motor", ROBOT)]))                                  # 토 06:40 정기 칸
        self.assertEqual(first["robot"]["streak"], 1)
        self.assertEqual(first["robot"]["code"], "CLIENT.RobotDetected")
        sat_pm, sun_am = NOW + dt.timedelta(hours=8), NOW + dt.timedelta(days=1)
        only = w.plan(first, sat_pm)
        self.assertEqual(only, {"현대자동차", "포스코", "LG화학"})                       # 한 번 거절은 같은 주말 재시도 칸에서 다시
        self.assertIn("같은 주말 재시도 칸에 대기 회사만 다시", w.robot_note(first))
        second = go(Fake([("Hyundai Motor", ROBOT)]), previous=first, now=sat_pm, only=only)
        self.assertEqual(second["robot"]["streak"], 2)
        self.assertEqual(second["robot"]["since"], first["robot"]["since"])            # 연속 거절을 센 첫 실행
        self.assertEqual(w.plan(second, sun_am), set())                                 # 일 06:40 재시도는 쉼
        why = w.skip_reason(second, sun_am, "workflow_dispatch")
        self.assertIn("EPO 거절(CLIENT.RobotDetected) 연속 2번(11-14 06:40 실행부터)", why)
        self.assertIn("같은 주말 남은 재시도는 쉼", why)
        self.assertIn("다음 정기 칸(토 06:40)에 한 번", w.robot_note(second))
        self.assertIsNone(w.plan(second, NOW + dt.timedelta(days=7)))                   # 다음 주 토요일 정기 칸은 전체 한 번
        kept = go(Fake([], token_status=401), previous=second, now=NOW + dt.timedelta(days=7))
        self.assertEqual(kept["robot"]["streak"], 2)                                    # 토큰 실패로 못 물었으면 연속 수 그대로
        third = go(Fake([("Hyundai Motor", ROBOT)]), previous=second, now=NOW + dt.timedelta(days=7))
        self.assertEqual(third["robot"]["streak"], 3)
        self.assertEqual(w.plan(third, NOW + dt.timedelta(days=7, hours=8)), set())     # 거절이 이어지면 주 1회만
        ok = go(Fake([]), previous=third, now=NOW + dt.timedelta(days=14))
        self.assertEqual(ok["status"], "complete")
        self.assertNotIn("robot", ok)                                                   # 성공 응답이 오면 0으로
        self.assertEqual(w.robot_streak(ok), 0)
        self.assertEqual(w.robot_note(ok), "")

    def test_black_counts_as_refusal_but_red_does_not_12_20(self):
        black = Resp(200, body([]), headers={"X-Throttling-Control": BLACK})
        self.assertEqual(go(Fake([("Hyundai Motor", black)]))["robot"]["code"], "검색 black")
        red = Resp(200, body([]), headers={"X-Throttling-Control": BLACK.replace("search=black:0", "search=red:5")})
        doc = go(Fake([("Hyundai Motor", red)]))
        self.assertEqual(doc["status"], "partial")                                      # red도 멈추지만(서버 부하) 거절로 세지 않음
        self.assertNotIn("robot", doc)

    def test_robot_streak_reads_results_written_before_the_field_12_20(self):
        # 'robot' 기록 전 결과(12-20 06:40 RobotDetected): 멈춘 까닭이 403이면 1로 — 다음 주 정기 칸이 또 거절되면 그 주말 재시도는 쉼
        legacy = {"schema": w.SCHEMA, "generatedAt": "2026-11-15T06:40:31+09:00", "status": "partial",
                  "throttle": {"state": "busy", "search": "black", "stopped": "EPO CLIENT.RobotDetected — 공정 이용 규칙상 이번 실행 멈춤"},
                  "checks": [{"company": "현대자동차", "status": "ok"}, {"company": "포스코", "status": "waiting"}]}
        self.assertEqual(w.robot_streak(legacy), 1)
        self.assertEqual(w.robot_streak({"status": "partial", "throttle": {"stopped": "실행 시간 예산(25분)을 넘겨 남은 회사는 대기 — EPO 거절 아님"}}), 0)
        doc = go(Fake([("Hyundai Motor", ROBOT)]), previous=legacy, now=NOW + dt.timedelta(days=7))
        self.assertEqual(doc["robot"]["streak"], 2)
        self.assertEqual(doc["robot"]["since"], "2026-11-15T06:40:31+09:00")
        self.assertIn("연속 2번(11-15 06:40 실행부터)", w.robot_note(doc))
        self.assertEqual(w.plan(doc, NOW + dt.timedelta(days=7, hours=8)), set())

    def test_time_budget_leaves_rest_waiting_12_18(self):
        # 12-18: EPO가 바빠 검색 간격이 길어져도 작업 제한에 걸려 결과를 통째로 잃지 않게 — 예산을 넘기면 남은 회사는 묻지 않고 대기
        fake = Fake([])
        ticks = iter([0, 10])                                   # 시작 0초 · 첫 회사 앞 10초 · 그 뒤는 2000초
        doc = w.run(CFG, None, NOW, key="k", secret="s", post=fake.post, get=fake.get, sleep=fake.sleep,
                    clock=lambda: next(ticks, 2000), budget=1500)
        self.assertEqual(len(fake.calls), 1)                    # 예산 안의 첫 회사만 물음
        self.assertEqual([c["status"] for c in doc["checks"]], ["ok", "waiting", "waiting"])
        self.assertIn("실행 시간 예산(25분)", doc["checks"][1]["reason"])
        self.assertIn("EPO 거절 아님", doc["throttle"]["stopped"])
        self.assertTrue(all(c["status"] == "waiting" for c in doc["usChecks"]))
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(doc["elapsedSec"], 2000)
        self.assertEqual(w.plan(doc, NOW + dt.timedelta(hours=8)), {"현대자동차", "포스코", "LG화학"})   # 토 14:40 재시도 칸에서 이어 읽음
        quick = go(Fake([]))                                    # 기본 시계: 예산 안이면 모두 정상
        self.assertEqual(quick["status"], "complete")
        self.assertLess(quick["elapsedSec"], 60)

    def test_retry_asks_only_unsettled_and_keeps_baseline_rule(self):
        black = Resp(200, body([ex("EP", "4567890", "A1", "20261020", ["Hyundai Motor Company"])]), headers={"X-Throttling-Control": BLACK})
        first = go(Fake([("Hyundai Motor", black)]))
        # 12-18: 미국 공개는 멈춘 뒤라 세 회사 모두 대기 — 현대자동차도 다시 묻는다(EP·WO는 이미 기준선이라 새 공개로 안 셈)
        self.assertEqual([c["status"] for c in first["usChecks"]], ["waiting", "waiting", "waiting"])
        only = w.plan(first, NOW + dt.timedelta(hours=8))
        self.assertEqual(only, {"현대자동차", "포스코", "LG화학"})
        lg = [ex("WO", "2026111111", "A1", "20261021", ["LG CHEM, LTD."])]
        fake = Fake([("LG Chem", lambda rng, q: Resp(200, body(lg)) if "pn=EP" in q else NOT_FOUND)])
        doc = go(fake, previous=first, now=NOW + dt.timedelta(hours=8), only=only)
        self.assertEqual(len(fake.calls), 6)                  # EP·WO 3 + 미국 3
        self.assertEqual(doc["status"], "complete")
        self.assertEqual(doc["fresh"], [])                    # LG화학은 이번이 기준선
        self.assertIn('pd within "20260717', next(q for q, _ in fake.calls if "LG Chem" in q and "pn=EP" in q))
        self.assertEqual(doc["retry"]["companies"], ["현대자동차", "포스코", "LG화학"])
        self.assertEqual(len(doc["filings"]), 2)
        self.assertEqual(w.plan(doc, NOW + dt.timedelta(days=1)), set())

    def test_plan(self):
        self.assertIsNone(w.plan(None, NOW))
        wed = NOW + dt.timedelta(days=4)   # 11-18(수) — 직전이 나흘 전이어도 평일엔 EPO를 부르지 않는다
        self.assertEqual(w.plan({"schema": w.SCHEMA, "generatedAt": NOW.isoformat(), "status": "complete"}, wed), set())
        self.assertEqual(w.plan({"schema": w.SCHEMA, "generatedAt": NOW.isoformat(), "status": "partial", "checks": []}, wed), set())
        self.assertIsNone(w.plan({"schema": w.SCHEMA, "generatedAt": NOW.isoformat(), "status": "complete"}, wed, force=True))
        self.assertIsNone(w.plan({"schema": w.SCHEMA, "generatedAt": (NOW - dt.timedelta(days=7)).isoformat(), "status": "partial"}, NOW))
        self.assertIsNone(w.plan({"schema": w.SCHEMA, "generatedAt": NOW.isoformat(), "status": "complete"}, NOW, force=True))

    def test_pagination(self):
        page1 = [ex("EP", str(4000000 + i), "A1", "20261104", ["Hyundai Motor Company"]) for i in range(100)]
        page2 = [ex("WO", str(2026000000 + i), "A1", "20261105", ["Hyundai Motor Company"]) for i in range(12)]
        fake = Fake([("Hyundai Motor", lambda rng: Resp(200, body(page1 if rng == "1-100" else page2, total=112)))])
        doc = go(fake)
        self.assertEqual([r for q, r in fake.calls if "Hyundai" in q and "pn=EP" in q], ["1-100", "101-200"])
        self.assertEqual(next(c for c in doc["checks"] if c["company"] == "현대자동차")["matched"], 112)

    def test_truncated_baseline_catches_up_once(self):
        page = [ex("EP", str(5000000 + i), "A1", "20261104", ["POSCO Co., Ltd"]) for i in range(100)]
        first = go(Fake([("POSCO", lambda rng: Resp(200, body(page, total=331)))]))
        po = next(c for c in first["checks"] if c["company"] == "포스코")
        self.assertTrue(po["truncated"] and po["baseline"])
        later = NOW + dt.timedelta(days=7)
        unread = ex("WO", "2026999001", "A1", "20261103", ["POSCO Co., Ltd"])      # 기준선 때 잘려 못 읽은 공개(기준선 창 안)
        newer = ex("WO", "2026999002", "A1", "20261119", ["POSCO Co., Ltd"])       # 기준선 창 뒤 공개 — 진짜 새 공개
        doc = go(Fake([("POSCO", Resp(200, body(page[:3] + [unread, newer])))]), previous=first, now=later)
        self.assertEqual(doc["fresh"], ["WO2026999002A1"])
        po2 = next(c for c in doc["checks"] if c["company"] == "포스코")
        self.assertEqual(po2["catchup"], {"to": "2026-11-14", "asBaseline": 4})
        doc3 = go(Fake([("POSCO", Resp(200, body([ex("WO", "2026999003", "A1", "20261110", ["POSCO Co., Ltd"])])))]), previous=doc, now=later + dt.timedelta(days=7))
        self.assertEqual(doc3["fresh"], ["WO2026999003A1"])                         # 한 번만 — 다음부터는 평소대로
        self.assertNotIn("catchup", next(c for c in doc3["checks"] if c["company"] == "포스코"))

    def test_missing_key_fails_without_requests(self):
        fake = Fake([])
        doc = go(fake, key="")
        self.assertEqual(doc["status"], "failed")
        self.assertEqual(fake.posts, 0)
        self.assertEqual(fake.calls, [])
        self.assertIn("EPO_OPS_KEY", doc["checks"][0]["error"])

    def test_token_error_has_no_secret(self):
        doc = go(Fake([], token_status=401))
        self.assertEqual(doc["checks"][0]["error"], "토큰 HTTP 401")

    def test_old_filings_pruned(self):
        prev = {"schema": w.SCHEMA, "generatedAt": (NOW - dt.timedelta(days=7)).isoformat(), "status": "complete",
                "baselinedCompanies": ["현대자동차", "포스코", "LG화학"], "seen": ["EP1A1"],
                "filings": [{"id": "EP1A1", "date": "2026-01-01", "companies": ["현대자동차"], "isNew": False}]}
        doc = go(Fake([]), previous=prev)
        self.assertEqual(doc["filings"], [])
        self.assertIn("EP1A1", doc["seen"])


class KrLinkTests(unittest.TestCase):
    def test_kr_application_forms(self):
        self.assertEqual(w.kr_application({"number": "KR20250055682"}), "1020250055682")
        self.assertEqual(w.kr_application({"number": "20250055682", "country": "KR"}), "1020250055682")
        self.assertEqual(w.kr_application({"number": "10-2025-0055682", "country": "KR"}), "1020250055682")
        self.assertEqual(w.kr_application({"number": "KR20200012345"}), "1020200012345")
        self.assertEqual(w.kr_application({"number": "KR20250001234U"}), "2020250001234")
        # 12-26: 디자인 출원(DOCDB KR…F) — 현대차·기아 미국 디자인 특허 USD1161036S의 우선권 KR20250007762F
        self.assertEqual(w.kr_application({"number": "KR20250007762F", "country": "KR"}), "3020250007762")
        self.assertEqual(w.kr_application({"number": "30-2025-0007762", "country": "KR"}), "3020250007762")
        self.assertEqual(w.prio_kind({"number": "KR20250007762F"}), "KR")
        self.assertIsNone(w.kr_application({"number": "US202563123456", "country": "US"}))
        self.assertIsNone(w.kr_application({"number": "KR2025005568"}))   # 자릿수 틀림
        self.assertIsNone(w.kr_application(None))

    def test_priorities_all_claims_and_formats(self):
        bd = {"priority-claims": {"priority-claim": [
            {"document-id": [{"@document-id-type": "docdb", "country": {"$": "KR"}, "doc-number": {"$": "20250055682"}, "date": {"$": "20250428"}},
                             {"@document-id-type": "epodoc", "doc-number": {"$": "KR20250055682"}, "date": {"$": "20250428"}}]},
            {"document-id": {"@document-id-type": "docdb", "country": {"$": "US"}, "doc-number": {"$": "202563123456"}, "date": {"$": "20250301"}}},
            {"document-id": {"@document-id-type": "original", "doc-number": {"$": "1020250077777"}}}]}}
        pr = w.priorities(bd)
        self.assertEqual(pr[0], {"number": "KR20250055682", "date": "2025-04-28", "country": "KR"})
        self.assertEqual(pr[1], {"number": "US202563123456", "date": "2025-03-01", "country": "US"})
        self.assertEqual(pr[2]["number"], "1020250077777")

    def kipris_file(self, items):
        import json, tempfile
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump({"items": items}, f, ensure_ascii=False)
        f.close()
        return f.name

    def test_index_and_link(self):
        path = self.kipris_file([
            {"company": "기아", "applicationNumber": "1020250055682", "publicationNumber": "1020260159700", "publicationDate": "20261105",
             "title": "연료전지 스택의 셀 전압 제어 장치", "ipc": "H01M 8/04858|B60L 58/40", "registerStatus": "공개"},
            {"company": "한국타이어앤테크놀로지", "applicationNumber": "1020250011111", "publicationDate": "20261020", "title": "타이어", "ipc": "B60C 11/03"}])
        idx = w.kipris_index([path, "/nonexistent.json"])
        self.assertEqual(idx["1020250055682"]["ipc"], ["H01M", "B60L"])
        self.assertEqual(idx["1020250011111"]["company"], "한국타이어")
        fs = [{"id": "EP1A1", "priorities": [{"number": "KR20250055682", "country": "KR"}]},
              {"id": "WO2A1", "priority": {"number": "KR20249999999"}},                       # 예전 저장 꼴(priority 하나)
              {"id": "EP3A1", "priorities": [{"number": "US202563123456", "country": "US"}]},
              {"id": "EP4A1", "kr": {"stale": 1}},
              {"id": "WO5A1", "priority": {"number": "WO2025KR012345"}},                     # 한국 특허청 PCT
              {"id": "WO6A1", "priority": {"number": "WO2025IB054321"}},                     # 국제사무국 PCT
              {"id": "EP7A1", "priorities": [{"number": "EP25123456", "country": "EP"}, {"number": "WO2025IB000001"}]}]
        t = w.link_kr(fs, idx)
        self.assertEqual(t, {"linked": 1, "krOutside": 1, "krPct": 1, "pct": 2, "abroad": 1, "none": 1})
        self.assertEqual(fs[4]["krPct"], "WO2025KR012345")
        self.assertEqual(fs[5]["pctPriority"], ["WO2025IB054321"])
        self.assertEqual(fs[6]["pctPriority"], ["WO2025IB000001"])     # PCT가 있으면 외국 출원보다 PCT 갈래
        self.assertEqual(fs[0]["kr"]["title"], "연료전지 스택의 셀 전압 제어 장치")
        self.assertEqual(fs[0]["kr"]["publicationDate"], "2026-11-05")
        self.assertNotIn("ipc", fs[0]["kr"])
        self.assertEqual(fs[1]["krPriority"], "1020249999999")
        self.assertEqual(fs[2]["priorityAbroad"], ["US"])
        self.assertNotIn("kr", fs[3])                       # 지난 연결은 지우고 다시

    def test_kr_design_priority_is_domestic_not_abroad_12_26(self):
        # 12-26 운영: 한국 디자인 출원 우선권 15건이 '외국 출원 우선권(KR) — 해외에서 먼저 냈을 수 있음'으로 적혔다
        fs = [{"id": "USD1161036S", "priorities": [{"number": "KR20250007762F", "date": "2025-03-04", "country": "KR"}]}]
        t = w.link_kr(fs, {})
        self.assertEqual(t["krOutside"], 1)
        self.assertEqual(t["abroad"], 0)
        self.assertEqual(fs[0]["krPriority"], "3020250007762")
        self.assertNotIn("priorityAbroad", fs[0])

    def test_new_field_waits_for_history_then_flags(self):
        idx = {"1020250055682": {"applicationNumber": "1020250055682", "company": "포스코", "ipc": ["C25B"], "title": "수전해"}}
        base = {"id": "EP0A1", "companies": ["포스코"], "ipc": ["C21D 8/02"], "date": "2026-09-01"}
        fresh = {"id": "WO9A1", "companies": ["포스코"], "ipc": ["C25B 1/04", "C21D 9/46"], "date": "2026-11-12",
                 "priorities": [{"number": "KR20250055682", "country": "KR"}]}
        doc = {"filings": [dict(base), dict(fresh)]}
        w.annotate(doc, None, idx, NOW, fresh=["WO9A1"])
        self.assertEqual(doc["ipcHistorySince"], "2026-07-17")
        self.assertEqual(doc["newFieldFrom"], "2027-01-13")
        self.assertNotIn("newField", doc["filings"][1])        # 이력 180일 전 — 판정 안 함
        self.assertEqual(doc["ipcHistory"]["포스코"], ["C21D", "C25B"])
        later = NOW + dt.timedelta(days=70)
        doc2 = {"filings": [dict(base), dict(fresh, id="EP8A1", ipc=["C25B 1/04", "H01M 8/18"])]}
        prev = {"ipcHistorySince": "2026-07-01", "ipcHistory": {"포스코": ["C21D"]}}
        w.annotate(doc2, prev, idx, later, fresh=["EP8A1"])
        # 국내 짝(C25B)은 판정 뒤에 더해 '처음'을 가리지 않는다
        self.assertEqual(doc2["filings"][1]["newField"], {"포스코": ["C25B", "H01M"]})
        self.assertEqual(doc2["krLinks"]["newField"], 1)
        self.assertEqual(doc2["filings"][1]["kr"]["title"], "수전해")

    def test_run_links_with_kipris_index(self):
        idx = {"1020230045678": {"applicationNumber": "1020230045678", "company": "현대자동차", "ipc": ["H01M"], "title": "배터리 모듈",
                                  "publicationNumber": "1020240000001", "publicationDate": "2024-10-01"}}
        hy = [ex("EP", "4567890", "A1", "20261104", ["Hyundai Motor Company"])]
        doc = w.run(CFG, None, NOW, key="k", secret="s", post=Fake([]).post, get=Fake([("Hyundai Motor", Resp(200, body(hy)))]).get,
                    sleep=lambda s: None, kipris=idx)
        f = doc["filings"][0]
        self.assertEqual(f["kr"]["title"], "배터리 모듈")
        self.assertEqual(doc["krLinks"]["linked"], 1)
        self.assertIn("현대자동차", doc["ipcHistory"])

    def test_shapes_hide_numbers(self):
        shapes = w.prio_shapes([{"priorities": [{"number": "KR20250055682", "country": "KR"}, {"number": "US63/123,456", "country": "US"}]}])
        self.assertEqual(dict(shapes), {"KR:KR99999999999": 1, "US:US99999999": 1})
        self.assertEqual(w.prio_kind({"number": "WO2025KR012345"}), "WO-KR")
        self.assertEqual(w.prio_kind({"number": "WO2025IB054321"}), "WO")
        self.assertEqual(w.prio_kind({"number": "EP25123456"}), "EP")

    def test_fit_trims_oldest_existing_first(self):
        doc = {"filings": [{"id": f"EP{i}A1", "date": f"2026-0{1 + i % 9}-01", "title": "x" * 300, "isNew": i == 0} for i in range(40)]}
        w.fit(doc, limit=6000)
        self.assertLess(len(__import__("json").dumps(doc, ensure_ascii=False).encode()), 6000)
        self.assertTrue(any(f["id"] == "EP0A1" for f in doc["filings"]))      # 새 공개는 남김
        self.assertGreater(doc["trimmed"], 0)


class ApplicantRules(unittest.TestCase):
    """11-14 운영: 출원인 'POSCO MOBILITY SOLUTION CORP'인 유럽 공개가 포스코로 붙었다 — 계열사는 출입처가 아니다(AGENTS.md)."""

    def test_posco_rule_takes_the_company_itself_only(self):
        import json
        cfg = json.loads((Path(__file__).resolve().parents[1] / "data" / "epo_ops_watch.json").read_text(encoding="utf-8"))
        rule = next(c for c in cfg["companies"] if c["company"] == "포스코")
        for names in (["POSCO Co., Ltd"], ["POSCO CO LTD"], ["POSCO HOLDINGS INC."], ["POSCO"], ["주식회사 포스코"], ["POSCO Co., Ltd", "Research Institute of Industrial Science & Technology"]):
            self.assertTrue(w.accepted(names, rule), names)
        for names in (["POSCO MOBILITY SOLUTION CORP", "Posco Mobility Solution Corporation"], ["POSCO FUTURE M CO., LTD."], ["POSCO SILICON SOLUTION CO LTD"],
                      ["POSCO INTERNATIONAL CORP"], ["주식회사 포스코모빌리티솔루션"]):
            self.assertFalse(w.accepted(names, rule), names)

    def test_solus_or_query_and_rule_12_20(self):
        # 12-20 기자 명시 출입처 솔루스첨단소재 — 모회사와 전지박 자회사(Volta Energy Solutions) 이름을 OR로 한 번에 묻는다
        import json
        cfg = json.loads((Path(__file__).resolve().parents[1] / "data" / "epo_ops_watch.json").read_text(encoding="utf-8"))
        rule = next(c for c in cfg["companies"] if c["company"] == "솔루스첨단소재")
        start, end = dt.date(2026, 11, 14), dt.date(2026, 12, 19)
        self.assertEqual(w.query(rule, start, end),
                         '(pa="Solus Advanced Materials" or pa="Volta Energy Solutions") and pd within "20261114 20261219" and (pn=EP or pn=WO)')
        self.assertTrue(w.query_us(rule, start, end).endswith(" and pn=US"))
        self.assertEqual(w.query({"query": "POSCO"}, start, end), 'pa="POSCO" and pd within "20261114 20261219" and (pn=EP or pn=WO)')   # 하나는 그대로
        for names in (["SOLUS ADVANCED MATERIALS CO LTD"], ["VOLTA ENERGY SOLUTIONS S A R L"], ["솔루스첨단소재 주식회사"]):
            self.assertTrue(w.accepted(names, rule), names)
        for names in (["SOLUS INDUSTRIAL INNOVATIONS LLC"], ["VOLTA INC"], ["CIRCUIT FOIL LUXEMBOURG"]):
            self.assertFalse(w.accepted(names, rule), names)

    def test_stored_publications_are_rechecked_against_current_rules(self):
        cfg = {"companies": [{"company": "포스코", "query": "POSCO", "accept": r"^POSCO(?: HOLDINGS)?(?:[ ,]*(?:INC|CO|CORP|LTD)\.?)*\s*$"},
                             {"company": "현대자동차", "query": "Hyundai Motor", "accept": "HYUNDAI MOTOR"}]}
        stored = [{"id": "EP1", "companies": ["포스코"], "applicants": ["POSCO MOBILITY SOLUTION CORP", "Posco Mobility Solution Corporation"]},
                  {"id": "EP2", "companies": ["포스코", "현대자동차"], "applicants": ["POSCO MOBILITY SOLUTION CORP", "HYUNDAI MOTOR CO LTD"]},
                  {"id": "EP3", "companies": ["포스코"], "applicants": ["POSCO Co., Ltd"]},
                  {"id": "EP4", "companies": ["포스코"]},                                        # 출원인 이름이 저장 안 된 예전 줄은 건드리지 않는다
                  {"id": "EP5", "companies": ["없어진회사"], "applicants": ["X"]}]                # 규칙이 없는 회사 표시도 그대로
        out, fixed, dropped = w.recheck(stored, cfg)
        self.assertEqual(([f["id"] for f in out], fixed, dropped), (["EP2", "EP3", "EP4", "EP5"], 1, 1))
        self.assertEqual(next(f for f in out if f["id"] == "EP2")["companies"], ["현대자동차"])
        self.assertEqual(stored[1]["companies"], ["포스코", "현대자동차"])                       # 넘겨받은 목록은 고치지 않는다


    def test_outside_coapplicants_12_13(self):
        cfg = {"companies": [{"company": "현대자동차", "query": "Hyundai Motor", "accept": "HYUNDAI MOTOR"},
                             {"company": "기아", "query": "Kia", "accept": r"^KIA (?:CORP|CORPORATION)$"}]}
        stored = [{"id": "EP4851104A1", "companies": ["현대자동차", "기아"],
                   "applicants": ["HYUNDAI MOTOR CO LTD", "KIA CORP", "GRZ TECH SA", "Hyundai Motor Company", "Kia Corporation", "GRZ Technologies SA"]},
                  {"id": "EP4850947A1", "companies": ["현대자동차"], "applicants": ["HYUNDAI MOTOR CO LTD", "Hyundai Motor Company"], "outsideApplicants": ["옛 값"]},
                  {"id": "EP9", "companies": ["현대자동차"], "applicants": ["HYUNDAI MOTOR CO LTD", "SEOUL NAT UNIV R&DB FOUND"]}]
        out, fixed, dropped = w.recheck(stored, cfg)
        o = {f["id"]: f for f in out}
        self.assertEqual(o["EP4851104A1"]["outsideApplicants"], ["GRZ Technologies SA"])      # 원래 표기만, 한 번
        self.assertNotIn("outsideApplicants", o["EP4850947A1"])                                # 외부 없으면 옛 값도 지움
        self.assertEqual(o["EP9"]["outsideApplicants"], ["SEOUL NAT UNIV R&DB FOUND"])        # 대문자 약칭뿐이면 그것
        self.assertEqual((fixed, dropped), (0, 0))
        self.assertNotIn("outsideApplicants", stored[0])



class UsPublicationTests(unittest.TestCase):
    """12-18: 미국 공개(US) — 경쟁지 '美 특허 공개' 단독을 놓쳤다. 회사마다 따로 묻고, 첫 조회는 기준선, 35일만 둔다"""
    def us_only(self, docs_us, docs_ep=()):
        return lambda rng, q: Resp(200, body(list(docs_us))) if "pn=US" in q else (Resp(200, body(list(docs_ep))) if docs_ep else NOT_FOUND)

    def test_us_first_is_baseline_then_new(self):
        us1 = [ex("US", "2026123456", "A1", "20261027", ["Hyundai Motor Company", "Kia Corporation"], title="Robot control method")]   # 18일 전 — 기준선
        fake = Fake([("Hyundai Motor", self.us_only(us1))])
        doc = go(fake)
        uq = [q for q, _ in fake.calls if "pn=US" in q]
        self.assertEqual(len(uq), 3)                                            # 회사마다 따로
        self.assertIn('pd within "20261024 20261114"', uq[0])                  # 21일
        self.assertNotIn("pn=EP", uq[0])
        self.assertEqual(doc["fresh"], [])
        self.assertEqual(doc["baselinedUs"], ["현대자동차", "포스코", "LG화학"])
        hy = next(c for c in doc["usChecks"] if c["company"] == "현대자동차")
        self.assertEqual((hy["status"], hy["matched"], hy["baseline"]), ("ok", 1, True))
        us2 = us1 + [ex("US", "2026130000", "A1", "20261112", ["HYUNDAI MOTOR COMPANY"], title="Method for controlling a humanoid hand")]
        doc2 = go(Fake([("Hyundai Motor", self.us_only(us2))]), previous=doc, now=NOW + dt.timedelta(days=7))
        self.assertEqual(doc2["fresh"], ["US2026130000A1"])
        new = next(f for f in doc2["filings"] if f["id"] == "US2026130000A1")
        self.assertTrue(new["isNew"])
        self.assertEqual(new["country"], "US")
        self.assertLessEqual(len(new.get("priorities") or []), 1)                # 저장 크기 — 첫 우선권만
        self.assertFalse(next(f for f in doc2["filings"] if f["id"] == "US2026123456A1")["isNew"])
        self.assertFalse(next(c for c in doc2["usChecks"] if c["company"] == "현대자동차")["baseline"])

    def test_us_kept_shorter_than_ep(self):
        old_us = ex("US", "2026000001", "A1", "20261001", ["Hyundai Motor Company"])
        old_ep = ex("EP", "4000001", "A1", "20261001", ["Hyundai Motor Company"])
        doc = go(Fake([("Hyundai Motor", self.us_only([old_us], [old_ep]))]))
        ids = {f["id"] for f in doc["filings"]}
        self.assertIn("EP4000001A1", ids)                                        # EP·WO는 200일
        self.assertNotIn("US2026000001A1", ids)                                  # 미국은 35일(공개 10-01은 44일 전)

    def test_us_waits_when_epo_stops_and_failures_count(self):
        black = Resp(200, body([ex("EP", "4567890", "A1", "20261104", ["Hyundai Motor Company"])]), headers={"X-Throttling-Control": BLACK})
        fake = Fake([("Hyundai Motor", black)])
        doc = go(fake)
        self.assertEqual(len(fake.calls), 1)                                    # 멈춘 뒤 미국도 안 묻는다
        self.assertTrue(all(c["status"] == "waiting" for c in doc["usChecks"]))
        self.assertEqual(doc["status"], "partial")
        err = Resp(500, text="<fault><code>SERVER.Unavailable</code></fault>")
        doc2 = go(Fake([("Hyundai Motor", lambda rng, q: err if "pn=US" in q else NOT_FOUND)]))
        hy = next(c for c in doc2["usChecks"] if c["company"] == "현대자동차")
        self.assertEqual((hy["status"], hy["error"]), ("failed", "HTTP 500 SERVER.Unavailable"))
        self.assertEqual(doc2["status"], "partial")                             # EP·WO는 모두 정상이어도 미국 실패는 미확인
        self.assertEqual(w.plan(doc2, NOW + dt.timedelta(hours=8)), {"현대자동차"})

    def test_us_truncated_baseline_catches_up_once(self):
        # 미국 기준선이 400건을 넘어 잘리면, 다음 주 그 창(11-14까지) 안의 못 읽은 공개는 새 공개가 아니라 기준선
        page = [ex("US", str(2026100000 + i), "A1", "20261028", ["Hyundai Motor Company"]) for i in range(100)]   # 17일 전 — 기준선
        doc = go(Fake([("Hyundai Motor", lambda rng, q: Resp(200, body(page, total=450)) if "pn=US" in q else NOT_FOUND)]))
        hy = next(c for c in doc["usChecks"] if c["company"] == "현대자동차")
        self.assertEqual((hy["baseline"], hy.get("truncated")), (True, True))
        missed = ex("US", "2026999999", "A1", "20261029", ["Hyundai Motor Company"])        # 기준선 때 못 읽은 공개(창 안, 다음 주엔 14일 넘음)
        fresh = ex("US", "2026888888", "A1", "20261119", ["Hyundai Motor Company"])         # 정말 새 공개(창 뒤)
        doc2 = go(Fake([("Hyundai Motor", lambda rng, q: Resp(200, body([missed, fresh])) if "pn=US" in q else NOT_FOUND)]),
                  previous=doc, now=NOW + dt.timedelta(days=7))
        self.assertEqual(doc2["fresh"], ["US2026888888A1"])
        hy2 = next(c for c in doc2["usChecks"] if c["company"] == "현대자동차")
        self.assertEqual(hy2["catchup"], {"to": "2026-11-14", "asBaseline": 1})
        # 한 번만 — 그다음 주에는 catchup이 없다
        doc3 = go(Fake([]), previous=doc2, now=NOW + dt.timedelta(days=14))
        self.assertNotIn("catchup", next(c for c in doc3["usChecks"] if c["company"] == "현대자동차"))

    def test_us_opt_out(self):
        cfg = {"companies": [dict(CFG["companies"][0], us=False)]}
        fake = Fake([])
        doc = w.run(cfg, None, NOW, key="k", secret="s", post=fake.post, get=fake.get, sleep=fake.sleep)
        self.assertFalse([q for q, _ in fake.calls if "pn=US" in q])
        self.assertEqual(doc["usChecks"], [])
        self.assertEqual(doc["status"], "complete")


class BuzzTests(unittest.TestCase):
    """12-18: 화제성 기술(로봇·화재·페로브스카이트·새 충전·원전) 표시 — 레이더 B로 올리고 회사+한글 낱말+특허로 대조"""
    def test_buzz_of(self):
        self.assertEqual(w.buzz_of("METHOD FOR CONTROLLING A ROBOT HAND")["topic"], "로봇")
        self.assertEqual(w.buzz_of("SYSTEMS AND METHODS FOR BATTERY FIRE SUPPRESSION")["word"], "화재")
        self.assertIsNone(w.buzz_of("FIRE-RESISTANT POLYCARBONATE RESIN COMPOSITION"))      # 방염 소재는 일상 공개
        self.assertIsNone(w.buzz_of("FIREWALL CONFIGURATION"))
        self.assertEqual(w.buzz_of("COATING AGENT FOR LARGE-AREA PEROVSKITE THIN FILM")["weight"], 4)
        self.assertEqual(w.buzz_of("INSULATION SYSTEM OF REACTOR COOLANT PUMP MOTOR")["topic"], "원전·초고압")
        self.assertEqual(w.buzz_of("배터리 소화 시스템")["topic"], "화재·안전")
        self.assertIsNone(w.buzz_of("SULFIDE-BASED SOLID ELECTROLYTE"))                     # 무게 1 — 표시 안 함
        self.assertIsNone(w.buzz_of("NEURAL NETWORK BASED IMAGE CODING"))                    # 무게 2 — 표시 안 함
        self.assertEqual(w.buzz_of("APPARATUS FOR GENERATING VIRTUAL ENGINE SOUND USING ARTIFICIAL INTELLIGENCE")["topic"], "소리·사운드")   # 12-18

    def test_annotate_marks_and_clears(self):
        doc = {"filings": [{"id": "US1A1", "title": "ROBOT GRIPPER", "companies": ["현대자동차"]},
                           {"id": "EP2A1", "title": "BATTERY MODULE", "companies": ["LG화학"], "buzz": {"topic": "옛 규칙"}},
                           {"id": "WO3A1", "title": "SEAT FRAME", "companies": ["현대자동차"],
                            "priorities": [{"number": "KR20240012345", "date": "2024-01-01", "country": "KR"}]}]}
        idx = {"1020240012345": {"applicationNumber": "1020240012345", "publicationNumber": "1020250000001", "title": "차량 화재 감지 장치", "company": "현대자동차"}}
        w.annotate(doc, {}, idx, NOW)
        self.assertEqual(doc["filings"][0]["buzz"]["topic"], "로봇")
        self.assertNotIn("buzz", doc["filings"][1])                                          # 규칙이 바뀌면 지운다
        self.assertEqual(doc["filings"][2]["buzz"]["topic"], "화재·안전")                     # 영문 제목에 없으면 이어진 국내 공개 제목으로


if __name__ == "__main__":
    unittest.main()
