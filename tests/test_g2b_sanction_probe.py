import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import g2b_sanction_probe as p  # noqa: E402


class R:
    def __init__(self, status, text):
        self.status_code, self.text = status, text

    def json(self):
        return json.loads(self.text)


CODES = {"현대제철": {"corp_code": "00145880"}, "포스코": {"corp_code": "00155319"}, "번호없음": {"corp_code": ""}}
BIZ = {"00145880": "124-81-00998", "00155319": "506-81-00025"}
ROW = {"bizno": "1248100998", "corpNm": "현대제철(주)", "rsttBgnDt": "2026-11-01", "rsttEndDt": "2027-04-30", "rsttInsttNm": "국가철도공단"}


def fake(approved=("G2B_API_KEY",), keys=None):
    calls = []

    def get(url, params=None, timeout=None):
        calls.append((url, dict(params)))
        if url == p.DART:
            b = BIZ.get(params["corp_code"])
            return R(200, json.dumps({"status": "000", "bizr_no": b} if b else {"status": "013"}))
        name = next(n for n, k in (keys or {}).items() if k == params["serviceKey"])
        if name not in approved:
            return R(200, "<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
        items = [ROW] if params["bizno"] == "1248100998" else []
        return R(200, json.dumps({"response": {"header": {"resultCode": "00", "resultMsg": "정상"}, "body": {"items": items, "totalCount": len(items)}}}, ensure_ascii=False))
    return get, calls


class Probe(unittest.TestCase):
    def test_reports_which_key_name_works_and_field_names_only(self):
        env = {"DART_API_KEY": "d", "G2B_API_KEY": "g", "DATA_GO_KR_KEY": "x%2By", "CUSTOMS_API_KEY": "g"}   # 같은 값은 한 번만
        keys = {"G2B_API_KEY": "g", "DATA_GO_KR_KEY": "x+y"}
        get, calls = fake(keys=keys)
        res = p.probe(env, get=get, sleep=lambda s: None, codes=CODES)
        self.assertEqual((res["companies"], res["biznoFound"]), (3, 2))
        g2b, shared = res["keys"]
        self.assertEqual((g2b["name"], g2b["calls"], g2b["companiesWithRows"], g2b["rows"]), ("G2B_API_KEY", 2, 1, 1))
        self.assertEqual(g2b["fields"], sorted(ROW))
        self.assertEqual((shared["name"], shared["firstStatus"], shared["calls"]), ("DATA_GO_KR_KEY", "code 30", 1))   # 승인 전 열쇠는 한 번만
        self.assertEqual([c[1]["bizno"] for c in calls if c[0] == p.API][:2], ["1248100998", "5068100025"])
        self.assertTrue(all(c[1]["inqryDiv"] == 1 and c[1]["type"] == "json" for c in calls if c[0] == p.API))
        text = "\n".join(p.summary_lines(res))
        self.assertIn("- G2B_API_KEY: 호출 2 (ok ×2) · 제재 줄이 있는 회사 1곳 · 줄 1 · 칸 bizno, corpNm, rsttBgnDt, rsttEndDt, rsttInsttNm", text)
        self.assertIn("- DATA_GO_KR_KEY: 호출 1 (code 30 ×1)", text)
        for value in ("현대제철", "1248100998", "124-81", "국가철도공단", "2027-04-30"):   # 값은 로그에 안 남긴다
            self.assertNotIn(value, text)

    def test_unset_keys_say_so(self):
        res = p.probe({"G2B_API_KEY": "g"}, get=lambda *a, **k: None, sleep=lambda s: None, codes=CODES)
        self.assertEqual(p.summary_lines(res), ["부정당제재 확인: 열쇠 없음 — DART 없음 · 공공데이터포털 열쇠 이름 ['G2B_API_KEY']"])

    def test_items_shapes(self):
        self.assertEqual(p.items_of({"items": {"item": ROW}}), [ROW])
        self.assertEqual(p.items_of({"items": {"item": [ROW, ROW]}}), [ROW, ROW])
        self.assertEqual(p.items_of({"items": ""}), [])


if __name__ == "__main__":
    unittest.main()
