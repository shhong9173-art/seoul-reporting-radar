"""교차 확인 무료 모델 점검(scripts/cross_check_probe.py) 시험 — 가짜 응답, 실제 워커는 부르지 않는다."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import cross_check_probe as cp  # noqa: E402

TOKEN = "test-token-0123456789abcdef"
REVIEW = "\n".join([
    "교차 확인 — 기사 검토(review) · 확인 번호 cc-20270103-0310-ab12 · 2027-01-03 03:10 KST",
    "",
    "[gpt-oss · gpt-oss-120b · 무료·검색 없음] 정상 — 후보 3건 · 21초 · 입력 900/출력 1,800 토큰 · 무료 · 약 151뉴런",
    'OS1 (숫자·높음) "비밀후보글-찍으면안됨"',
    "   → 12만대는 10만대보다 20% 많다",
    'OS2 (날짜·중간) "비밀후보글2"',
    'OS3 (단정·낮음) "비밀후보글3"',
    "",
    "[Gemma · gemma-4-26b-a4b-it · 무료·검색 없음] 이 계정에서 못 쓰는 모델(gemma-4-26b-a4b-it) — 이 AI의 검토는 미확인",
    "",
    "오늘 호출 2/30회 · 이번 비용 0원 · 무료 모델 약 151뉴런",
])
STATUS = "\n".join([
    "교차 확인 상태 — 2027-01-03 03:10 KST (이 화면은 밖으로 아무것도 보내지 않는다)",
    "무료 모델(Workers AI): 쓸 수 있음 — gpt-oss gpt-oss-120b · Gemma gemma-4-26b-a4b-it(막히면 llama-4-scout-17b-16e-instruct) · 웹 검색 없음",
    "무료 한도(오늘 09:00 KST부터): cross_check 약 151/3,000뉴런 · 레이더 전체 약 1,112/10,000뉴런(번역 몫 3,000 남김)",
    "오늘 호출: 2/30회(한국 날짜 기준, 모델 호출 1번=1)",
    "- gpt-oss: 비밀통계-찍으면안됨",
])


class FakeResponse:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status
        self.text = ""

    def json(self):
        return self._body


def fake_post(replies, seen):
    def post(url, json=None, headers=None, timeout=None):  # noqa: A002 — requests.post와 같은 이름
        seen.append({"url": url, "json": json})
        body = replies.pop(0)
        return body if isinstance(body, FakeResponse) else FakeResponse({"jsonrpc": "2.0", "id": json["id"], "result": body})
    return post


def result(text, is_error=False):
    return {"content": [{"type": "text", "text": text}], **({"isError": True} if is_error else {})}


class ProbeTest(unittest.TestCase):
    def run_probe(self, replies, env=None):
        seen, out = [], []
        code = cp.probe(fake_post(list(replies), seen), {"MCP_ACCESS_TOKEN": TOKEN} if env is None else env, out=out.append, clock=iter([0.0, 21.5]).__next__)
        return code, seen, "\n".join(out)

    def test_sends_sample_as_probe_and_prints_only_head_lines(self):
        code, seen, log = self.run_probe([result(REVIEW), result(STATUS)])
        self.assertEqual(code, 0)
        args = seen[0]["json"]["params"]["arguments"]
        self.assertEqual(args["mode"], "review")
        self.assertEqual(args["provider"], "free")
        self.assertIs(args["probe"], True)
        self.assertIn("가상 기사", args["text"])
        self.assertIn("정상 — 후보 3건 · 21초", log)
        self.assertIn("이 계정에서 못 쓰는 모델(gemma-4-26b-a4b-it)", log)
        self.assertIn("오늘 호출 2/30회 · 이번 비용 0원", log)
        self.assertIn("cross_check 약 151/3,000뉴런", log)
        self.assertIn("전체 21.5초", log)
        self.assertIn("gpt-oss 후보 종류 숫자·높음, 날짜·중간, 단정·낮음 — 심어 둔 틀린 곳 종류(숫자·날짜·모순) 2/3(종류만 견줌, 내용 확인 아님)", log)
        self.assertNotIn("Gemma 후보 종류", log)
        self.assertNotIn("비밀후보글", log)
        self.assertNotIn("비밀통계", log)
        self.assertNotIn(TOKEN, log)

    def test_fails_when_no_free_model_answers(self):
        bad = REVIEW.replace("정상 — 후보 3건", "Workers AI 무료 한도 소진(4006)")
        code, _, log = self.run_probe([result(bad, True), result(STATUS)])
        self.assertEqual(code, 1)
        self.assertIn("하나도 정상 응답하지 않음", log)

    def test_token_missing_or_call_failure_is_unverified(self):
        code, seen, log = self.run_probe([], env={})
        self.assertEqual(code, 1)
        self.assertEqual(seen, [])
        self.assertIn("MCP_ACCESS_TOKEN 없음", log)
        code, _, log = self.run_probe([FakeResponse({}, status=503)])
        self.assertEqual(code, 1)
        self.assertIn("호출 실패 HTTP 503", log)


if __name__ == "__main__":
    unittest.main()
