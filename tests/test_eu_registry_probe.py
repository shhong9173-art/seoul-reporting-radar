"""유럽 법인 등기·본사 뉴스룸 RSS 탐침(12-10·12-11): robots → 꼴·건수만, 사람 이름·기사 제목은 찍지 않는다(가상 응답·가상 이름)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import eu_registry_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, body=None, text=None, content=None, url=None, headers=None):
        self.status_code, self.body = status, body
        self.text = text if text is not None else ("" if body is None else str(body))
        self.content = content
        self.url = url
        self.headers = headers or {}

    def json(self):
        if self.body is None:
            raise ValueError("no json")
        return self.body


ARES = {"icoId": "12345678", "zaznamy": [{"primarniZaznam": True, "statutarniOrgany": [
    {"nazevOrganu": "Představenstvo", "datumZapisu": "2006-07-07", "clenoveOrganu": [
        {"datumZapisu": "2024-12-05", "fyzickaOsoba": {"jmeno": "GILDONG", "prijmeni": "HONG", "datumNarozeni": "1970-01-01",
                                                       "adresa": {"nazevObce": "Seoul"}},
         "clenstvi": {"funkce": {"nazev": "předseda představenstva", "vznikFunkce": "2024-12-01"}}}]}]}]}
RPO_SEARCH = {"results": [{"id": 777}]}
RPO_ENTITY = {"id": 777, "statutoryBodies": [
    {"personName": {"formatedName": "Younghee Lee"}, "stakeholderType": {"value": "Konateľ"}, "validFrom": "2006-06-06"},
    {"personName": {"formatedName": "Minsu Park"}, "stakeholderType": {"value": "Konateľ"}, "validFrom": "2022-04-21"},
    {"personName": {"formatedName": "Jiwoo Choi"}, "stakeholderType": {"value": "Konateľ"}, "validFrom": "2010-01-01", "validTo": "2015-03-01"}]}
ORSR_LIST = '<a href="vypis.asp?ID=4242&amp;SID=2&amp;P=0">Aktuálny</a> <a href="vypis.asp?ID=4242&amp;SID=2&amp;P=1">Úplný</a>'
ORSR_EXTRACT = ("<span class=\"tl\">Obchodné meno:&nbsp;</span><span class='ra'>Firma s. r. o.</span>"
                "<span class=\"tl\">Štatutárny orgán:&nbsp;</span><span class='ra'>konatelia</span>"
                "<span class='ra'>Younghee</span> <span class='ra'>Lee</span><br>Vznik funkcie: 06.06.2006<br><span class='ra'>(od: 10.07.2006)</span>"
                "<span class='ra'>Minsu</span> <span class='ra'>Park</span><br>Vznik funkcie: 21.04.2022<br>"
                "<span class=\"tl\">Konanie menom spoločnosti:&nbsp;</span>").encode("cp1250")
KRS_NOW = {"odpis": {"rodzaj": "Aktualny", "naglowekA": {"numerKRS": "0000123456", "numerOstatniegoWpisu": 52, "dataOstatniegoWpisu": "12.06.2023"},
                     "dane": {"dzial1": {"danePodmiotu": {"nazwa": "PRZYKŁAD SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ"}},
                              "dzial2": {"reprezentacja": {"nazwaOrganu": "ZARZĄD", "sklad": [
                                  {"nazwisko": {"nazwiskoICzlon": "H***"}, "imiona": {"imie": "G******"}, "identyfikator": {"pesel": "7*********1"},
                                   "funkcjaWOrganie": "PREZES ZARZĄDU"},
                                  {"nazwisko": {"nazwiskoICzlon": "KIM"}, "imiona": {"imie": "CHEOLSU"}, "funkcjaWOrganie": "CZŁONEK ZARZĄDU"}]}}}}}
KRS_FULL = {"odpis": {"rodzaj": "Pelny", "naglowekP": {"wpis": [{"numerWpisu": 1, "dataWpisu": "16.06.2011"},
                                                                {"numerWpisu": 52, "dataWpisu": "12.06.2023"}]},
                      "dane": {"dzial2": {"reprezentacja": [{"sklad": [{"nazwisko": [{"nazwiskoICzlon": "H***", "nrWpisuWprow": "40"}],
                                                                         "funkcjaWOrganie": [{"funkcjaWOrganie": "PREZES ZARZĄDU", "nrWpisuWprow": "40"}]}]}]}}}}
HU_PAGE = "<html><title>Céginformációs Szolgálat</title><body>Cégjegyzékszám: 07-09-000000 ügyvezető Younghee Lee HANKOOK</body></html>"
RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>t</title>
<item><title>Minsu Park appointed CEO of the Korea business</title><pubDate>Wed, 10 Dec 2026 10:00:00 +0100</pubDate></item>
<item><title>New model launch in Seoul</title><pubDate>Tue, 09 Dec 2026 10:00:00 +0100</pubDate></item>
<item><title>Quarterly results</title><pubDate>Mon, 01 Dec 2026 10:00:00 +0100</pubDate></item>
</channel></rss>"""


def fake_get(got, robots=None):
    def get(url, headers=None, timeout=None):
        got.append(url)
        if url.endswith("robots.txt"):
            return R(200, text=robots) if robots else R(404)
        if "ares.gov.cz" in url:
            return R(200, ARES)
        if "statistics.sk/rpo/v1/search" in url:
            return R(200, RPO_SEARCH)
        if "statistics.sk/rpo/v1/entity" in url:
            return R(200, RPO_ENTITY)
        if "hladaj_ico" in url:
            return R(200, text=ORSR_LIST, content=ORSR_LIST.encode("cp1250"))
        if "vypis.asp" in url:
            return R(200, text=ORSR_EXTRACT.decode("latin-1"), content=ORSR_EXTRACT)
        if "OdpisAktualny" in url:
            return R(200, KRS_NOW)
        if "OdpisPelny" in url:
            return R(200, KRS_FULL)
        if "e-cegjegyzek" in url:
            return R(200, text=HU_PAGE, content=HU_PAGE.encode("utf-8"), url=url, headers={"Content-Type": "text/html; charset=UTF-8"})
        if "/rss" in url or "/feed" in url or "newsrss" in url:
            return R(200, text=RSS, content=RSS.encode("utf-8"), headers={"Content-Type": "application/rss+xml"})
        return R(404)
    return get


class EuRegistryProbe(unittest.TestCase):
    def run_probe(self, robots=None):
        lines, got = [], []
        p.probe(get=fake_get(got, robots), out=lines.append, clock=iter(range(10000)).__next__, sleep=lambda s: None, today="2026-12-11")
        return "\n".join(lines), got

    def test_counts_shapes_and_roles_without_person_names(self):
        joined, got = self.run_probe()
        self.assertIn("zaznamy[].statutarniOrgany[].clenoveOrganu:list[1]", joined)
        self.assertIn("funkce.nazev=předseda představenstva", joined)
        # 슬로바키아: RPO 지금 유효 2(끝난 1 뺌) ↔ ORSR 현재 발췌 2, 선임일 묶음 같음
        self.assertIn("기관 기록 3(끝남 1)", joined)
        self.assertIn("지금 유효한 등기 이사 2 — 선임 연도 {'2006': 1, '2022': 1}", joined)
        self.assertIn("현대제철 슬로바키아 현재 발췌 고리 1개", joined)
        self.assertIn("현재 등기 이사 2 — 선임 연도 {'2006': 1, '2022': 1} · RPO 지금 유효 2 · 선임일 묶음 같음", joined)
        self.assertTrue(any("vypis.asp?ID=4242&SID=2&P=0" in u for u in got))
        # 폴란드: 머리·회사명·가림 꼴 건수(가린 1 · 안 가린 1)·직책 값·등기 기록 수
        self.assertIn("numerOstatniegoWpisu=52 · dataOstatniegoWpisu=12.06.2023", joined)
        self.assertIn("사람 칸 2(가림 꼴 1) · 기관별 {'reprezentacja': 2}", joined)
        self.assertIn("funkcjaWOrganie=PREZES ZARZĄDU", joined)
        self.assertIn("등기 기록(wpis) 2건 · 마지막 ['1:16.06.2011', '52:12.06.2023']", joined)
        self.assertIn("'dataOstatniegoWpisu': 1", joined)
        self.assertIn("전체 HL만도 폴란드(HL Mando Corporation Poland) 사람 칸 1(가림 꼴 1)", joined)   # 전체 발췌의 기록별 목록 꼴도 가림 판단
        # 헝가리: 표지 건수만
        self.assertIn("'Cégjegyzékszám': 1", joined)
        self.assertIn("'captcha': 0", joined)
        # 본사 RSS: 항목·날짜·한국 언급·인사 낱말 건수
        self.assertIn("항목 3 · 날짜 2026-12-01~2026-12-10 · 한국 언급 2 · 인사 낱말 1 · 둘 다 1", joined)
        for secret in ("GILDONG", "HONG", "CHEOLSU", "KIM", "Younghee", "Lee", "Minsu", "Park", "Seoul", "1970-01-01", "7*********1",
                       "appointed CEO", "Quarterly"):
            self.assertNotIn(secret, joined)                                  # 사람 이름·생일·주소·기사 제목은 찍지 않는다

    def test_robots_block_stops_the_host(self):
        joined, got = self.run_probe(robots="User-agent: *\nDisallow: /")
        self.assertTrue(all(u.endswith("robots.txt") for u in got))
        self.assertIn("허용 False", joined)

    def test_orsr_section_missing_is_unknown_not_zero(self):
        self.assertIsNone(p.orsr_members("<html>없음</html>"))
        self.assertEqual(p.orsr_members(ORSR_EXTRACT.decode("cp1250")), ["2006-06-06", "2022-04-21"])

    def test_feed_items_reads_rss_and_atom(self):
        atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Named head of Korea</title>'
                '<updated>2026-12-10T09:00:00Z</updated></entry></feed>')
        self.assertEqual(p.feed_items(atom), [("2026-12-10", "Named head of Korea ")])
        self.assertIsNone(p.feed_items("<html><body>not xml"))
        self.assertEqual(len(p.feed_items(RSS)), 3)


if __name__ == "__main__":
    unittest.main()
