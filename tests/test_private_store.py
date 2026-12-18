"""Private feed client: 204 means nothing stored, other errors are never read as empty."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import private_store as ps  # noqa: E402


class R:
    def __init__(self, code, body=None):
        self.status_code, self.body = code, body

    def json(self):
        return self.body


class PrivateStore(unittest.TestCase):
    def test_get_put_and_errors(self):
        seen = {}
        def get(url, headers, timeout):
            seen["url"], seen["auth"] = url, headers["Authorization"]
            return R(204)
        self.assertIsNone(ps.get("page-watch", "tok", get=get))
        self.assertTrue(seen["url"].endswith("/ingest/page-watch"))
        self.assertEqual(seen["auth"], "Bearer tok")
        self.assertEqual(ps.get("us-comments", "t", get=lambda u, headers, timeout: R(200, {"a": 1})), {"a": 1})
        with self.assertRaises(ps.StoreError):
            ps.get("us-comments", "t", get=lambda u, headers, timeout: R(404))
        with self.assertRaises(ValueError):
            ps.get("anything", "t", get=get)
        self.assertEqual(ps.put("partner-filings", {"x": "한글"}, "t", post=lambda u, data, headers, timeout: R(200)), 200)

    def test_whole_connector_url_in_the_secret_still_works(self):
        tok = "FAKEtoken_0123456789abcdefghij-XYZ"  # not a real credential
        self.assertEqual(ps.normalize_token(f"https://example.workers.dev/mcp/{tok}"), tok)
        self.assertEqual(ps.normalize_token(f" {tok}\n"), tok)
        self.assertEqual(ps.normalize_token(f'"{tok}"'), tok)
        seen = {}
        ps.get("page-watch", f"https://example.workers.dev/mcp/{tok}/", get=lambda u, headers, timeout: seen.update(h=headers) or R(204))
        self.assertEqual(seen["h"]["Authorization"], f"Bearer {tok}")



class DeployLag(unittest.TestCase):
    """10-30 kr-stacks: the first push run after merge hit the old Worker (404), a re-run a few minutes later saved."""

    def setUp(self):
        import contextlib
        import io
        self.out = io.StringIO()
        self._ctx = contextlib.redirect_stdout(self.out)
        self._ctx.__enter__()
        self.addCleanup(self._ctx.__exit__, None, None, None)

    def test_put_waits_while_the_token_still_reads_an_old_feed(self):
        posts, waits = [], []
        def post(url, data, headers, timeout):
            posts.append(url)
            return R(404 if len(posts) < 3 else 200)
        def get(url, headers, timeout):
            self.assertTrue(url.endswith("/ingest/page-watch"))
            return R(200, {})
        self.assertEqual(ps.put("kr-stacks", {"a": 1}, "t", post=post, get=get, sleep=waits.append), 200)
        self.assertEqual(len(posts), 3)
        self.assertEqual(waits, [45, 90])
        self.assertIn("store-wait-deploy::kr-stacks", self.out.getvalue())

    def test_wrong_token_fails_at_once(self):
        waits = []
        self.assertEqual(ps.put("kr-stacks", {}, "t", post=lambda u, data, headers, timeout: R(404),
                                get=lambda u, headers, timeout: R(404), sleep=waits.append), 404)
        with self.assertRaises(ps.StoreError) as e:
            ps.get("kr-stacks", "t", get=lambda u, headers, timeout: R(404), sleep=waits.append)
        self.assertIn("토큰 거부 가능성", str(e.exception))
        self.assertEqual(waits, [])

    def test_gives_up_after_the_waits_and_says_why(self):
        waits = []
        def get(url, headers, timeout):
            return R(204) if url.endswith("/page-watch") else R(404)
        with self.assertRaises(ps.StoreError) as e:
            ps.get("kr-stacks", "t", get=get, sleep=waits.append)
        self.assertEqual(waits, list(ps.DEPLOY_WAITS))
        self.assertIn("토큰은 맞음", str(e.exception))
        waits.clear()
        self.assertEqual(ps.put("kr-stacks", {}, "t", post=lambda u, data, headers, timeout: R(404), get=get, sleep=waits.append), 404)
        self.assertEqual(waits, list(ps.DEPLOY_WAITS))

    def test_get_recovers_and_other_errors_do_not_wait(self):
        calls, waits = [], []
        def get(url, headers, timeout):
            calls.append(url)
            if url.endswith("/page-watch"):
                return R(204)
            return R(404) if len([c for c in calls if c.endswith("/kr-stacks")]) == 1 else R(200, {"ok": 1})
        self.assertEqual(ps.get("kr-stacks", "t", get=get, sleep=waits.append), {"ok": 1})
        self.assertEqual(waits, [45])
        waits.clear()
        self.assertEqual(ps.put("kr-stacks", {}, "t", post=lambda u, data, headers, timeout: R(500), sleep=waits.append), 500)
        with self.assertRaises(ps.StoreError):
            ps.get("kr-stacks", "t", get=lambda u, headers, timeout: R(503), sleep=waits.append)
        self.assertEqual(waits, [])



class RelayClient(unittest.TestCase):
    def test_only_allow_listed_hosts(self):
        with self.assertRaises(ValueError):
            ps.relay("https://example.com/", "tok-0123456789abcdef", get=lambda *a, **k: None)

    def test_worker_or_upstream_errors_are_errors(self):
        class R:
            def __init__(self, code, upstream="200", text="ok"):
                self.status_code, self.headers, self.text = code, {"X-Relay-Status": upstream}, text
        self.assertEqual(ps.relay("https://www.dgtr.gov.in/en/x", "t" * 20, get=lambda *a, **k: R(404))[2], "중계 HTTP 404")
        self.assertEqual(ps.relay("https://www.dgtr.gov.in/en/x", "t" * 20, get=lambda *a, **k: R(200, "503"))[2], "원 사이트 HTTP 503(중계)")
        self.assertEqual(ps.relay("https://www.dgtr.gov.in/en/x", "t" * 20, get=lambda *a, **k: R(200))[1], "ok")



class LateSchedule(unittest.TestCase):
    def test_only_late_cron_copies_skip(self):
        import datetime as dt
        kst = dt.timezone(dt.timedelta(hours=9))
        now = dt.datetime(2026, 10, 28, 10, 40, tzinfo=kst)
        prev = {"generatedAt": "2026-10-28T07:42:10+09:00"}  # the on-time Cloudflare-requested run
        # The skip notice is captured: printed in a real run's test step it showed up as a false
        # 'skip-late-schedule' annotation on every collector run (10-29 점검에서 헷갈림).
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertTrue(ps.late_scheduled_duplicate(prev, now, env={"GITHUB_EVENT_NAME": "schedule"}))
        self.assertIn("title=skip-late-schedule::직전 결과가 3.0시간 전", buf.getvalue())
        self.assertFalse(ps.late_scheduled_duplicate(prev, now, env={"GITHUB_EVENT_NAME": "workflow_dispatch"}))
        self.assertFalse(ps.late_scheduled_duplicate(prev, now, env={"GITHUB_EVENT_NAME": "push"}))
        old = {"generatedAt": "2026-10-27T07:42:10+09:00"}  # Cloudflare request failed: yesterday's result
        self.assertFalse(ps.late_scheduled_duplicate(old, now, env={"GITHUB_EVENT_NAME": "schedule"}))
        self.assertFalse(ps.late_scheduled_duplicate(None, now, env={"GITHUB_EVENT_NAME": "schedule"}))
        self.assertFalse(ps.late_scheduled_duplicate({"generatedAt": "bad"}, now, env={"GITHUB_EVENT_NAME": "schedule"}))

    def _late(self, prev, now, cron, hours=ps.LATE_HOURS):
        import contextlib
        import io
        import json
        import os
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"schedule": cron}, f)
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                got = ps.late_scheduled_duplicate(prev, now, hours=hours,
                                                  env={"GITHUB_EVENT_NAME": "schedule", "GITHUB_EVENT_PATH": f.name})
            return got, buf.getvalue()
        finally:
            os.unlink(f.name)

    def test_scheduled_slot_reads_the_cron_line(self):
        import datetime as dt
        utc = dt.timezone.utc
        kst = dt.timezone(dt.timedelta(hours=9))
        # 국민연금 '50 6 * * 1-5'(평일 15:50 KST): 12-10(수) 칸 사본이 12-11 08:34 KST에 왔다.
        now = dt.datetime(2026, 12, 11, 8, 34, tzinfo=kst)
        self.assertEqual(ps.scheduled_slot(now, cron="50 6 * * 1-5", env={}), dt.datetime(2026, 12, 10, 6, 50, tzinfo=utc))
        # 'Sun-Thu 23:10 UTC' = 평일 08:10 KST: 월요일 낮엔 일요일(UTC) 칸.
        now = dt.datetime(2026, 12, 14, 14, 0, tzinfo=kst)
        self.assertEqual(ps.scheduled_slot(now, cron="10 23 * * 0-4", env={}), dt.datetime(2026, 12, 13, 23, 10, tzinfo=utc))
        # 여러 시각: 늦게 온 실행은 그 시각 직전 칸으로 본다.
        now = dt.datetime(2026, 12, 14, 14, 0, tzinfo=kst)   # 05:00 UTC
        self.assertEqual(ps.scheduled_slot(now, cron="35 0,3,6,9,12 * * *", env={}), dt.datetime(2026, 12, 14, 3, 35, tzinfo=utc))
        # 날짜 지정(1·11·21일): 이번 달 11일.
        self.assertEqual(ps.scheduled_slot(now, cron="30 2 1,11,21 * *", env={}), dt.datetime(2026, 12, 11, 2, 30, tzinfo=utc))
        # 예약 실행이 아니거나(이벤트 파일 없음) 줄이 깨지면 None — 옛 규칙으로 돌아간다.
        self.assertIsNone(ps.scheduled_slot(now, env={}))
        self.assertIsNone(ps.scheduled_slot(now, cron="bad", env={}))

    def test_copy_arriving_many_hours_late_still_skips(self):
        import datetime as dt
        kst = dt.timezone(dt.timedelta(hours=9))
        now = dt.datetime(2026, 12, 11, 8, 34, tzinfo=kst)   # 12-10 15:50 칸 사본, 16.7시간 늦음
        on_time = {"generatedAt": "2026-12-10T15:52:00+09:00", "status": "complete"}
        got, out = self._late(on_time, now, "50 6 * * 1-5")
        self.assertTrue(got)
        self.assertIn("title=skip-late-schedule::직전 결과가 16.7시간 전 — 예약 칸(12-10 15:50)보다 16.7시간 늦게", out)
        # 정시 요청이 실패해 그 칸 결과가 없으면(직전 결과가 하루 전) 늦은 사본이 대신 돈다.
        got, _ = self._late({"generatedAt": "2026-12-09T15:52:00+09:00"}, now, "50 6 * * 1-5")
        self.assertFalse(got)
        # 저장된 직전 결과가 실패면 건너뛰지 않는다.
        got, _ = self._late({"generatedAt": "2026-12-10T15:52:00+09:00", "status": "failed"}, now, "50 6 * * 1-5")
        self.assertFalse(got)

    def test_on_time_request_slightly_before_the_cron_slot_counts(self):
        import datetime as dt
        kst = dt.timezone(dt.timedelta(hours=9))
        # 실적 비교: Cloudflare 17:40 요청, GitHub 예약 18:40('40 9 * * 1-5') — 사본이 다음 날 06:40에 왔다.
        now = dt.datetime(2026, 12, 11, 6, 40, tzinfo=kst)
        got, _ = self._late({"generatedAt": "2026-12-10T17:41:00+09:00"}, now, "40 9 * * 1-5")
        self.assertTrue(got)

    def test_short_window_watch_does_not_borrow_the_previous_slot(self):
        import datetime as dt
        kst = dt.timezone(dt.timedelta(hours=9))
        # 노조 성명(세 시간마다, hours=2): 12:30 정시 요청이 실패하고 09:31 결과만 있으면 12:35 칸 사본은 돈다.
        now = dt.datetime(2026, 12, 14, 14, 50, tzinfo=kst)
        got, _ = self._late({"generatedAt": "2026-12-14T09:31:00+09:00"}, now, "35 0,3,6,9,12 * * *", hours=2)
        self.assertFalse(got)
        got, _ = self._late({"generatedAt": "2026-12-14T12:31:00+09:00"}, now, "35 0,3,6,9,12 * * *", hours=2)
        self.assertTrue(got)

    def test_quota_watch_skips_a_second_run_the_same_morning_unless_forced(self):
        import contextlib
        import datetime as dt
        import io
        kst = dt.timezone(dt.timedelta(hours=9))
        now = dt.datetime(2026, 11, 2, 7, 40, tzinfo=kst)
        prev = {"generatedAt": "2026-11-02T07:12:00+09:00"}   # 월 07:10 Cloudflare 요청 실행 — 뒤이어 온 GitHub 예약·요청은 건너뜀
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(ps.recent_duplicate(prev, now, env={"GITHUB_EVENT_NAME": "workflow_dispatch"}))
        self.assertFalse(ps.recent_duplicate(prev, now, env={"GITHUB_EVENT_NAME": "workflow_dispatch", "FORCE_RUN": "true"}))
        self.assertFalse(ps.recent_duplicate({"generatedAt": "2026-10-26T07:12:00+09:00"}, now, env={}))   # 지난주 결과
        self.assertFalse(ps.recent_duplicate(None, now, env={}))

    def test_midday_retry_runs_only_when_today_has_no_good_result(self):
        import contextlib
        import datetime as dt
        import io
        kst = dt.timezone(dt.timedelta(hours=9))
        noon = dt.datetime(2026, 11, 3, 12, 40, tzinfo=kst)
        good = {"generatedAt": "2026-11-03T06:41:00+09:00", "checks": [{"status": "ok"}]}
        failed_morning = {"generatedAt": "2026-11-02T09:59:00+09:00", "checks": [{"status": "ok"}]}   # 11-03 06:40 HTTP 502 → 어제 결과 유지
        partial = {"generatedAt": "2026-11-03T06:41:00+09:00", "checks": [{"status": "partial"}]}
        env = {"GITHUB_EVENT_NAME": "workflow_dispatch"}
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(ps.midday_retry_done(good, noon, from_hour=11, env=env))
            self.assertFalse(ps.midday_retry_done(failed_morning, noon, from_hour=11, env=env))
            self.assertFalse(ps.midday_retry_done(partial, noon, from_hour=11, env=env))
            self.assertFalse(ps.midday_retry_done(good, dt.datetime(2026, 11, 3, 6, 40, tzinfo=kst), from_hour=11, env=env))   # 아침 칸
            self.assertFalse(ps.midday_retry_done(good, noon, from_hour=11, env={**env, "FORCE_RUN": "1"}))
            self.assertFalse(ps.midday_retry_done(None, noon, from_hour=11, env=env))


class NetworkOutage(unittest.TestCase):
    def test_runner_side_outage_is_marked_on_save_12_18(self):
        # 12-18 06:30 지자체 고시·공고(40곳 중 27곳 ConnectTimeout)처럼 원천 여럿이 한꺼번에 연결 오류면 저장본에 표시
        net = lambda i: {"source": f"s{i}", "status": "failed", "error": "HTTPSConnectionPool(host='x', port=443): Max retries exceeded"}  # noqa: E731
        ok = lambda i: {"source": f"o{i}", "status": "ok"}  # noqa: E731
        doc = {"checks": [net(i) for i in range(4)] + [ok(i) for i in range(8)]}
        self.assertEqual(ps.network_outage(doc), {"down": 4, "of": 12, "auto": True})
        self.assertIsNone(ps.network_outage({"checks": [net(i) for i in range(3)] + [ok(i) for i in range(9)]}))   # 4분의 1을 넘어야
        self.assertIsNone(ps.network_outage({"checks": [net(i) for i in range(3)]}))                               # 원천 4곳 이상만
        self.assertIsNone(ps.network_outage({"checks": [{"status": "failed", "error": "HTTP 500"}] * 5}))          # 서버 오류는 아님
        self.assertEqual(ps.network_outage({"checks": [{"status": "partial", "error": "원천 서버 연결 끊김(ConnectTimeout:)"}] * 3
                                            + [ok(1)]})["down"], 3)
        self.assertIsNone(ps.network_outage({**doc, "networkOutage": {"down": 1, "of": 2}}))                       # 감시가 적은 것이 먼저
        self.assertIsNone(ps.network_outage({"items": []}))
        sent = {}
        import contextlib
        import io
        log = io.StringIO()
        with contextlib.redirect_stdout(log):   # 12-18: 이 시험의 경고 줄이 다른 워크플로 로그에 'kr-labor 장애' 주석으로 찍혔다 — 가둔다
            ps.put("kr-labor", doc, "t", post=lambda u, data, headers, timeout: sent.update(body=data) or R(200))
        self.assertIn("::warning title=network-outage::kr-labor 원천 12곳 중 4곳 연결 오류", log.getvalue())
        self.assertIn(b'"networkOutage": {"down": 4, "of": 12, "auto": true}', sent["body"])
        self.assertNotIn("networkOutage", doc)                                                                    # 넘긴 문서는 그대로


if __name__ == "__main__":
    unittest.main()
