"""체코 ARES·슬로바키아 RPO 등기 API 탐침(12-10): robots → JSON 꼴만, 사람 이름은 찍지 않는다(가상 응답)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import eu_registry_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, body=None, text=None):
        self.status_code, self.body = status, body
        self.text = text if text is not None else ("" if body is None else str(body))

    def json(self):
        if self.body is None:
            raise ValueError("no json")
        return self.body


ARES = {"icoId": "12345678", "zaznamy": [{"primarniZaznam": True, "statutarniOrgany": [
    {"nazevOrganu": "Jednatel", "datumZapisu": "2006-07-07", "clenoveOrganu": [
        {"datumZapisu": "2024-12-05", "fyzickaOsoba": {"jmeno": "GILDONG", "prijmeni": "HONG", "datumNarozeni": "1970-01-01",
                                                       "adresa": {"nazevObce": "Seoul"}},
         "clenstvi": {"funkce": {"nazev": "jednatel", "vznikFunkce": "2024-12-01"}}},
        {"datumZapisu": "2020-01-10", "datumVymazu": "2024-12-05", "fyzickaOsoba": {"jmeno": "CHEOLSU", "prijmeni": "KIM"},
         "clenstvi": {"funkce": {"nazev": "jednatel"}}}]}]}]}
RPO = {"results": [{"id": 777, "statutoryBodies": [{"personName": {"formatedName": "Younghee Lee"}, "stakeholderType": {"value": "Konateľ"},
                                                    "validFrom": "2023-01-01"}]}]}


class EuRegistryProbe(unittest.TestCase):
    def test_shapes_and_roles_without_person_names(self):
        lines, got = [], []

        def get(url, headers=None, timeout=None):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(404)
            if "ares.gov.cz" in url:
                return R(200, ARES)
            if "/search" in url:
                return R(200, RPO)
            return R(200, {"id": 777, "statutoryBodies": RPO["results"][0]["statutoryBodies"]})
        p.probe(get=get, out=lines.append, clock=iter(range(1000)).__next__, sleep=lambda s: None)
        joined = "\n".join(lines)
        self.assertIn("zaznamy[].statutarniOrgany[].clenoveOrganu:list[2]", joined)
        self.assertIn("zaznamy[].statutarniOrgany[].clenoveOrganu[].datumVymazu:str", joined)
        self.assertIn("nazevOrganu=Jednatel", joined)
        self.assertIn("funkce.nazev=jednatel", joined)
        self.assertIn("stakeholderType.value=Konateľ", joined)
        self.assertIn("'vznikFunkce': 1", joined)
        self.assertIn("슬로바키아 RPO 찾기 기아 슬로바키아 결과 1곳", joined)
        for name in ("GILDONG", "HONG", "CHEOLSU", "KIM", "Younghee", "Lee", "Seoul", "1970-01-01"):
            self.assertNotIn(name, joined)                                   # 사람 이름·생일·주소는 찍지 않는다
        self.assertTrue(any(u.startswith("https://api.statistics.sk/rpo/v1/entity/777") for u in got))

    def test_robots_block_stops_the_host(self):
        lines, got = [], []

        def get(url, headers=None, timeout=None):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(200, text="User-agent: *\nDisallow: /")
            raise AssertionError("막힌 호스트를 불렀다")
        p.probe(get=get, out=lines.append, clock=iter(range(1000)).__next__, sleep=lambda s: None)
        self.assertTrue(all(u.endswith("robots.txt") for u in got))
        self.assertIn("허용 False", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
