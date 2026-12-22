"""배포 뒤 운영 점검(scripts/worker_smoke.py) — 네트워크 없이 꼴만 본다."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import worker_smoke as ws  # noqa: E402

TOKEN = "t" * 32
TOOLS = [{"name": n} for n in ws.MUST_HAVE] + [{"name": f"x{i}"} for i in range(40)]
SECRET = "비공개 저장소 내용: [보류] 한화 ITC 337-1494 재검토"


class Resp:
    def __init__(self, status=200, body=None, text=""):
        self.status_code, self._body, self.text = status, body, text

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def ok_text(n=300):
    return Resp(200, {"result": {"content": [{"type": "text", "text": SECRET + "가" * n}]}})


E1102 = Resp(503, None, '{"title":"Error 1102: Worker exceeded resource limits","status":503,"error_code":1102}')


def poster(plan):
    """plan: 도구 이름 → 응답 목록(부를 때마다 하나씩, 마지막 것은 되풀이)."""
    calls = []

    def post(url, json=None, headers=None, timeout=None):
        assert url.endswith("/mcp/" + TOKEN)
        if json["method"] == "tools/list":
            return Resp(200, {"result": {"tools": plan.get("tools/list", TOOLS)}})
        name = json["params"]["name"]
        calls.append(name)
        seq = plan.get(name, [ok_text()])
        return seq[min(calls.count(name) - 1, len(seq) - 1)]

    post.calls = calls
    return post


class WorkerSmoke(unittest.TestCase):
    def run_it(self, plan, env=None):
        lines = []
        code = ws.run(poster(plan), lambda *a, **k: Resp(404, {}), {"MCP_ACCESS_TOKEN": TOKEN, **(env or {})}, sleep=lambda s: None, out=lines.append)
        return code, lines

    def test_all_ok_prints_counts_only(self):
        code, lines = self.run_it({})
        self.assertEqual(code, 0)
        blob = "\n".join(lines)
        self.assertIn(f"호출 {len(ws.CALLS)}번 중 실패 0", blob)
        self.assertNotIn("한화", blob)          # 도구가 돌려준 글은 찍지 않는다
        self.assertNotIn(TOKEN, blob)           # 주소·토큰도 찍지 않는다
        self.assertRegex(blob, r"scoop_desk 정상 [\d.]+초 \d+자")

    def test_1102_fails_and_names_the_error(self):
        # 11-13 운영: scoop_desk 기본 호출이 세 번 연속 HTTP 503(1102)
        code, lines = self.run_it({"scoop_desk": [E1102]})
        self.assertEqual(code, 1)
        blob = "\n".join(lines)
        self.assertIn("::error title=worker-smoke-fail::scoop_desk() HTTP 503 · Cloudflare 오류 1102", blob)
        self.assertIn("실패 3", blob)            # CALLS에 scoop_desk가 세 번 있다

    def test_one_retry_then_ok_is_warning_not_failure(self):
        code, lines = self.run_it({"us_litigation": [E1102, ok_text()]})
        self.assertEqual(code, 0)
        self.assertIn("::warning title=worker-smoke-retry::us_litigation", "\n".join(lines))

    def test_tool_error_text_and_missing_tool_fail(self):
        bad = Resp(200, {"result": {"content": [{"type": "text", "text": "도구 실행 실패: boom — 이 도구의 결과는 미확인으로 적는다." + "가" * 50}], "isError": True}})
        code, lines = self.run_it({"kr_official": [bad], "tools/list": [t for t in TOOLS if t["name"] != "scoop_desk"]})
        self.assertEqual(code, 1)
        blob = "\n".join(lines)
        self.assertIn("빠진 도구 scoop_desk", blob)
        self.assertIn("kr_official", blob)
        self.assertIn("도구가 오류를 돌려줌", blob)

    def test_no_token_is_unverified_not_ok(self):
        lines = []
        self.assertEqual(ws.run(poster({}), None, {}, sleep=lambda s: None, out=lines.append), 1)
        self.assertIn("미확인", lines[0])

    def test_waits_for_workers_build_on_push(self):
        states = iter([{"check_runs": []}, {"check_runs": [{"name": "Workers Builds: seoul-reporting-radar", "status": "in_progress"}]},
                       {"check_runs": [{"name": "Workers Builds: seoul-reporting-radar", "status": "completed", "conclusion": "success"}]}])
        got = ws.wait_deploy(lambda *a, **k: Resp(200, next(states)), "abc", "", sleep=lambda s: None)
        self.assertEqual(got, "success")
        self.assertEqual(ws.wait_deploy(lambda *a, **k: Resp(200, {"check_runs": []}), "abc", "", sleep=lambda s: None, tries=3), "none")
        failed = {"check_runs": [{"name": "Workers Builds: x", "status": "completed", "conclusion": "failure"}]}
        self.assertEqual(ws.wait_deploy(lambda *a, **k: Resp(200, failed), "abc", "", sleep=lambda s: None), "failure")



FAKE = "f" * 43


def fake_worker(*, public=None, call_code=-32602, login=401, open_=401, me=401, big=413, other=404, boom=False):
    """운영 Worker 흉내(12-23 보안 점검): 경로마다 상태 번호만."""
    calls = []

    def path_of(url):
        assert url.startswith(ws.ps.WORKER)
        return url[len(ws.ps.WORKER):]

    def post(url, json=None, data=None, headers=None, timeout=None):
        if boom:
            raise ConnectionError(f"HTTPSConnectionPool: Max retries exceeded with url: {url}")
        path = path_of(url)
        calls.append(path)
        if path == "/mcp" and data is not None:
            return Resp(big, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600}})
        if path == "/mcp" and json["method"] == "tools/list":
            return Resp(200, {"jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": n} for n in (public or sorted(ws.PUBLIC_TOOLS))]}})
        if path == "/mcp" and json["method"] == "tools/call":
            if call_code:
                return Resp(200, {"jsonrpc": "2.0", "id": 2, "error": {"code": call_code, "message": "Unknown tool: scoop_desk"}})
            return Resp(200, {"jsonrpc": "2.0", "id": 2, "result": {"content": [{"type": "text", "text": SECRET}]}})
        return Resp(other, None)

    def get(url, headers=None, timeout=None):
        if boom:
            raise ConnectionError(f"HTTPSConnectionPool: Max retries exceeded with url: {url}")
        path = path_of(url)
        calls.append(path)
        return Resp({"/auth/check": login, "/b/open": open_, "/b/me": me}.get(path, other), None)

    return post, get, calls


class Exposure(unittest.TestCase):
    def go(self, **kw):
        post, get, calls = fake_worker(**kw)
        lines = []
        return ws.exposure(post, get, lines.append, fake=FAKE), "\n".join(lines), calls

    def test_all_closed_counts_only(self):
        code, blob, calls = self.go()
        self.assertEqual(code, 0)
        self.assertIn("공개 경로 점검 — 닫힘 14곳 · 열림·미확인 0곳 · 로그인 설정됨", blob)
        self.assertNotIn(FAKE, blob)              # 틀린 열쇠·주소는 찍지 않는다
        self.assertNotIn(ws.ps.WORKER, blob)
        self.assertNotIn("::error", blob)
        self.assertIn(f"/mcp/{FAKE}", calls)      # 커넥터·화면·조각은 틀린 열쇠로 실제로 두드려 본다
        self.assertIn(f"/r/{FAKE}", calls)

    def test_private_tool_listed_or_run_publicly_fails(self):
        code, blob, _ = self.go(public=sorted(ws.PUBLIC_TOOLS) + ["scoop_desk"], call_code=0)
        self.assertEqual(code, 1)
        self.assertIn("::error title=worker-smoke-exposure::공개 연결에 기자 전용 도구가 보임: scoop_desk", blob)
        self.assertIn("공개 연결의 기자 전용 도구 호출이 거절되지 않음(200)", blob)
        self.assertNotIn("한화", blob)            # 도구가 돌려준 글은 찍지 않는다

    def test_wrong_key_paths_must_be_404(self):
        code, blob, _ = self.go(other=200)
        self.assertEqual(code, 1)
        self.assertIn("기자 전용 화면 틀린 토큰: 200(404여야)", blob)
        self.assertIn("기자 컴퓨터 올리기 틀린 열쇠: 200(404여야)", blob)

    def test_open_fragment_after_login_is_set_fails(self):
        code, blob, _ = self.go(open_=200)
        self.assertEqual(code, 1)
        self.assertIn("열쇠 없는 조각(/b/open): 200(로그인 설정 뒤에는 401이어야)", blob)

    def test_login_not_configured_is_warning_by_reporter_decision(self):
        code, blob, _ = self.go(login=503, open_=200, me=503)
        self.assertEqual(code, 0)
        self.assertIn("::warning title=worker-smoke-exposure::로그인 비밀값 없음 — 열쇠 없는 조각(/b/open) 200", blob)
        self.assertIn("닫힘 12곳", blob)

    def test_big_public_body_must_be_413(self):
        code, blob, _ = self.go(big=200)
        self.assertEqual(code, 1)
        self.assertIn("공개 연결 큰 본문(300KB): 200(413이어야)", blob)

    def test_network_failure_is_unverified_and_hides_address(self):
        code, blob, _ = self.go(boom=True)
        self.assertEqual(code, 1)
        self.assertIn("공개 연결 도구 목록을 못 읽음(요청 실패(ConnectionError)) — 미확인", blob)
        self.assertNotIn("HTTPSConnectionPool", blob)
        self.assertNotIn(FAKE, blob)

    def test_public_list_matches_worker_source(self):
        src = open(os.path.join(os.path.dirname(__file__), "..", "cloudflare", "mcp.mjs"), encoding="utf-8").read()
        import re
        public = set(re.findall(r"name: '([a-z_]+)', access: 'public'", src))
        self.assertEqual(public, set(ws.PUBLIC_TOOLS))
        self.assertGreater(ws.BIG_BODY, 256_000)


if __name__ == "__main__":
    unittest.main()
