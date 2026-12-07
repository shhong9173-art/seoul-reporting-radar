import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import us_echo_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, text=""):
        self.status_code, self.text, self.content = status, text, text.encode()


FAC = {"RegistryID": "110012345678", "FacName": "HANKOOK TIRE MANUFACTURING TENNESSEE", "FacStreet": "2950 INTERNATIONAL BLVD", "FacState": "TN",
       "FacDateLastInspection": "03/04/2026", "FacDateLastFormalAction": "", "FacLastPenaltyAmt": "12000"}


class EchoProbe(unittest.TestCase):
    def test_robots_paths(self):
        self.assertEqual(set(p.robots_allows("User-agent: *\nDisallow: /echo/\n").values()), {False})
        self.assertEqual(set(p.robots_allows("User-agent: *\nDisallow: /cgi-bin/\n").values()), {True})
        self.assertIsNone(p.robots_allows(None))

    def test_probe_logs_keys_and_shapes_only(self):
        lines, calls = [], []

        def get(url, params=None, headers=None, timeout=None, allow_redirects=True):
            calls.append(url)
            if url.endswith("robots.txt"):
                return R(404, "")                                   # robots.txt 없음 = 허용
            if url.endswith("get_facilities"):
                return R(200, json.dumps({"Results": {"Message": "Success", "QueryRows": "1", "QueryID": "77"}}))
            if url.endswith("get_qid"):
                return R(200, json.dumps({"Results": {"Facilities": [FAC]}}))
            return R(200, json.dumps({"Results": {"Inspections": {"Inspection": [{"Date": "03/04/2026"}]}, "Permits": []}}))
        rep = p.probe(get=get, out=lines.append, clock=iter(range(100)).__next__, sleep=lambda s: None)
        self.assertEqual([c.rsplit("/", 1)[-1] for c in calls], ["robots.txt", "robots.txt", "echo_rest_services.get_facilities",
                                                                "echo_rest_services.get_qid", "dfr_rest_services.get_dfr"])
        self.assertTrue(calls[2].startswith("https://echodata.epa.gov/"))
        text = "\n".join(lines)
        for v in ("HANKOOK TIRE", "2950 INTERNATIONAL", "110012345678", "12000"):
            self.assertNotIn(v, text)                                # 값은 로그에 안 남긴다
        self.assertIn("'FacDateLastInspection': '99/99/9999'", text)  # 날짜 칸은 꼴만
        self.assertIn("Inspections", text)
        self.assertEqual(rep["get_dfr"]["status"], "HTTP 200")

    def test_blocked_robots_calls_nothing_else(self):
        calls = []

        def get(url, **k):
            calls.append(url)
            return R(200, "User-agent: *\nDisallow: /echo/\n")
        p.probe(get=get, out=lambda s: None, clock=iter(range(100)).__next__, sleep=lambda s: None)
        self.assertEqual(len(calls), 2)                              # 두 호스트 robots.txt만


if __name__ == "__main__":
    unittest.main()
