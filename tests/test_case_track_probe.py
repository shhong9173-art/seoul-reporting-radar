"""주요 소송 사건 추적 탐침(12-18): robots·요청 간격 지키기, 대법원 JSON 꼴, CourtListener 검색→사건 기록 API→RSS, 로그에 이름 없음."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import case_track_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, text="", body=None):
        self.status_code, self.text, self._body = status, text, body

    def json(self):
        return self._body


SCOTUS_JSON = {"CaseNumber": "26-661", "PetitionerTitle": "Jane Roe, Petitioner", "ProceedingsandOrder": [
    {"Date": "Nov 23 2026", "Text": "Petition for a writ of certiorari filed."},
    {"Date": "Dec 10 2026", "Text": "DISTRIBUTED for Conference of 1/9/2027."}]}


class CaseTrackProbe(unittest.TestCase):
    def run_probe(self, routes, token="t"):
        lines, got = [], []

        def get(url, params=None, headers=None, timeout=None):
            got.append(url)
            for key, resp in routes:
                if key(url, params or {}):
                    return resp
            return R(404)
        rep = p.probe(get=get, out=lines.append, sleep=lambda s: None, token=token)
        return rep, "\n".join(lines), got

    def test_happy_path_logs_counts_and_dates_only(self):
        routes = [
            (lambda u, q: u.endswith("robots.txt"), R(200, "User-agent: *\nAllow: /\n")),
            (lambda u, q: u.endswith("/26-661.json"), R(200, body=SCOTUS_JSON)),
            (lambda u, q: u.endswith("/search/"), R(200, body={"results": [{"docket_id": 6531, "court_id": "cacd", "caseName": "In re: Kia Hyundai Vehicle Theft Litigation"}]})),
            (lambda u, q: u.endswith("/docket-entries/"), R(403, body={"detail": "You do not have permission"})),
            (lambda u, q: u.endswith("/docket/6531/feed/"), R(200, "<rss><item><pubDate>Thu, 17 Dec 2026 10:00:00 -0800</pubDate></item></rss>")),
        ]
        rep, log, got = self.run_probe(routes)
        self.assertEqual(rep["scotus"], {"status": 200, "rows": 2, "conference": ["Conference of 1/9/2027"]})
        self.assertEqual((rep["cl"]["docket"], rep["cl"]["entriesApi"], rep["cl"]["feed"]), (6531, 403, 200))
        self.assertNotIn("Jane Roe", log)                       # 당사자 이름 없음
        self.assertNotIn("certiorari", log)                      # 기록 글은 가림
        self.assertIn("회의 배정 ['Conference of 1/9/2027']", log)

    def test_crawl_delay_stops_scotus_and_feed(self):
        routes = [(lambda u, q: u.endswith("robots.txt"), R(200, "User-agent: *\nCrawl-delay: 30\nAllow: /\n")),
                  (lambda u, q: u.endswith("/search/"), R(200, body={"results": []}))]
        rep, log, got = self.run_probe(routes)
        self.assertFalse(any(u.endswith(".json") or u.endswith("/feed/") for u in got))
        self.assertIn("요청 간격 30 — 더 부르지 않음", log)

    def test_scotus_search_lists_docket_numbers_only(self):
        page = ('<a href="https://www.supremecourt.gov/search.aspx?filename=/docket/docketfiles/html/public/26-697.html">26-697</a>'
                '<td>Hyundai Motor America, Inc., Petitioner v. Jane Roe</td><a href="/search.aspx?filename=/docket/docketfiles/html/public/26A342.html">26A342</a>')
        lines, got = [], []

        def get(url, params=None, headers=None, timeout=None):
            got.append(url)
            return R(404) if url.endswith("robots.txt") else R(200, page)
        rep = p.probe(get=get, out=lines.append, sleep=lambda s: None, search_only=True)
        self.assertEqual(rep["search"]["Hyundai Motor"], ["26-697", "26A342"])
        self.assertNotIn("Jane Roe", "\n".join(lines))
        self.assertEqual(len([u for u in got if "search.aspx" in u]), 3)

    def test_no_token_skips_api(self):
        routes = [(lambda u, q: u.endswith("robots.txt"), R(404))]
        rep, log, got = self.run_probe(routes, token="")
        self.assertFalse(any("/api/" in u for u in got))
        self.assertIn("토큰 없음", log)


if __name__ == "__main__":
    unittest.main()
