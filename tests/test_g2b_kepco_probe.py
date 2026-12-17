import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import g2b_kepco_probe as p  # noqa: E402


class R:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status


class Probe(unittest.TestCase):
    def test_counts_kepco_rows_and_prints_no_key(self):
        rows = [{"bidNtceNo": "E0126001", "bidNtceNm": "배전용 변압기 단가", "ntceInsttNm": "한국전력공사", "ntceInsttOfclNm": "담당자"},
                {"bidNtceNo": "R26BK0001", "bidNtceNm": "몰드변압기", "ntceInsttNm": "전북특별자치도 군산시"},
                {"bidNtceNo": "R26BK0002", "bidNtceNm": "정기총회 부상품", "ntceInsttNm": "대한전문건설협회강원특별자치도회"}]
        body = {"response": {"header": {"resultCode": "00", "resultMsg": "NORMAL"}, "body": {"items": rows, "totalCount": 2}}}
        lines = []
        p.probe(lambda u, params=None, timeout=None: R(json.dumps(body)), "SECRET", "t", "https://x", {}, out=lines.append, sleep=lambda s: None)
        self.assertTrue(any("읽은 줄 3 · 한전 계열 1" in x for x in lines))          # 대한전문건설협회의 '한전'은 아님
        self.assertTrue(any("한전 계열 줄 · 한국전력공사 · E0126001 · 배전용 변압기 단가" in x for x in lines))
        self.assertFalse(any("SECRET" in x or "담당자" in x for x in lines))          # 열쇠·담당자 이름 칸은 찍지 않는다

    def test_gateway_refusal_shows_code_only(self):
        xml = "<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>20</returnReasonCode><returnAuthMsg>SERVICE_ACCESS_DENIED_ERROR</returnAuthMsg></cmmMsgHeader></OpenAPI_ServiceResponse>"
        lines = []
        p.probe(lambda u, params=None, timeout=None: R(xml), "K", "t", "https://x", {}, out=lines.append, sleep=lambda s: None)
        self.assertEqual(lines, ["::notice title=g2b-kepco-probe::t HTTP 200 · JSON 아님 · 결과 20 SERVICE_ACCESS_DENIED_ERROR"])


if __name__ == "__main__":
    unittest.main()
