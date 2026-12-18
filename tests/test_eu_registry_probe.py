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


SM_INDEX = (b'<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            b'<sitemap><loc>https://news.example/sitemap-pages.xml</loc><lastmod>2026-12-16</lastmod></sitemap>'
            b'<sitemap><loc>https://news.example/sitemap-press-releases.xml</loc><lastmod>2026-11-02</lastmod></sitemap>'
            b'<sitemap><loc>https://news.example/sitemap-old.xml</loc></sitemap></sitemapindex>')
SM_URLS = (b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           b'<url><loc>https://news.example/en/news/gildong-hong-named-head-of-korea-unit</loc><lastmod>2026-12-15T10:00:00+01:00</lastmod></url>'
           b'<url><loc>https://news.example/en/news/q3</loc><lastmod>2026-10-01</lastmod></url>'
           b'<url><loc>https://news.example/de/presse/z</loc></url></urlset>')


def sitemap_get(got, robots):
    def get(url, headers=None, timeout=None):
        got.append(url)
        if url.endswith("robots.txt"):
            return R(200, text=robots) if robots is not None else R(404)
        if url.endswith("/sitemap.xml") or url.endswith("/sitemap_index.xml"):
            return R(200, text=SM_INDEX.decode(), content=SM_INDEX)
        if "sitemap-" in url:
            import gzip as gz
            body = gz.compress(SM_URLS) if url.endswith(".gz") else SM_URLS
            return R(200, text="", content=body)
        return R(404)
    return get


class SitemapProbe(unittest.TestCase):
    def test_robots_sitemaps_and_crawl_delay_for_us_or_star(self):
        maps, delay = p.robots_sitemaps("User-agent: *\nCrawl-delay: 5\nSitemap: https://a.example/s.xml\n"
                                        "Sitemap: https://a.example/s.xml\nUser-agent: badbot\nCrawl-delay: 60\n")
        self.assertEqual((maps, delay), (["https://a.example/s.xml"], 5.0))
        self.assertEqual(p.robots_sitemaps(""), ([], None))

    def test_summary_counts_recent_and_hides_slugs(self):
        s = p.sitemap_summary(SM_URLS, "2026-12-17")
        self.assertEqual((s["kind"], s["count"], s["dated"], s["recent"], s["newest"]), ("urlset", 3, 2, 1, "2026-12-15"))
        self.assertEqual(dict(s["prefixes"]), {"/*/*/": 3})            # 3번 넘게 되풀이된 마디가 없다
        long_slug = (b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'
                     b'https://news.example/gildong-hong-named-head-of-korea-unit/</loc></url></urlset>')
        self.assertEqual(dict(p.sitemap_summary(long_slug, "2026-12-17")["prefixes"]), {"/*/": 1})
        # 12-17 1회차: 짧은 'first-last' 꼴 마디(이름)가 찍혔다 — 한 번뿐인 마디는 길이와 상관없이 가린다
        people = b"".join(b"<url><loc>https://news.example/" + x + b"/</loc></url>" for x in (b"gil-hong", b"ann-lee", b"tom-kim"))
        press = b"".join(b"<url><loc>https://news.example/press-releases/a%d</loc></url>" % i for i in range(4))
        xml = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + people + press + b"</urlset>"
        self.assertEqual(dict(p.sitemap_summary(xml, "2026-12-17")["prefixes"]), {"/*/": 3, "/press-releases/*/": 4})
        self.assertEqual(p.sitemap_summary(b"<html><body>x</body></html>", "2026-12-17"), {"kind": None, "root": "html"})
        self.assertEqual(p.sitemap_summary(b"not xml <", "2026-12-17"), {"kind": None})

    def test_index_children_newsy_first_then_newest(self):
        s = p.sitemap_summary(SM_INDEX, "2026-12-17")
        self.assertEqual(s["kind"], "index")
        self.assertEqual(p.pick_children(s["children"]), ["https://news.example/sitemap-press-releases.xml",
                                                          "https://news.example/sitemap-pages.xml", "https://news.example/sitemap-old.xml"])

    def test_probe_reads_robots_sitemaps_and_children_without_titles(self):
        lines, got = [], []
        robots = "User-agent: *\nCrawl-delay: 4\nAllow: /\nSitemap: https://news.example/sitemap.xml\n"
        old = p.HQ_SITES
        p.HQ_SITES = [("시험 뉴스룸", "https://news.example/")]
        try:
            waits = []
            p.probe_sitemaps(get=sitemap_get(got, robots), out=lines.append, clock=iter(range(10000)).__next__, sleep=waits.append, today="2026-12-17")
        finally:
            p.HQ_SITES = old
        joined = "\n".join(lines)
        self.assertIn("robots 사이트맵 1개 · Crawl-delay 4.0", joined)
        self.assertIn("index 3개", joined)
        self.assertIn("urlset 3개", joined)
        self.assertTrue(all(w >= 4.0 for w in waits))                # Crawl-delay를 따른다
        self.assertNotIn("gildong", joined.lower())                  # 글 주소 꼬리(이름·제목)는 안 찍는다
        self.assertEqual(sum(1 for u in got if "sitemap-" in u), 3)  # 아이 3개까지

    def test_probe_without_sitemap_lines_tries_standard_place_and_robots_block_stops(self):
        lines, got = [], []
        old = p.HQ_SITES
        p.HQ_SITES = [("시험 뉴스룸", "https://news.example/")]
        try:
            p.probe_sitemaps(get=sitemap_get(got, None), out=lines.append, clock=iter(range(10000)).__next__, sleep=lambda s: None, today="2026-12-17")
            self.assertIn("https://news.example/sitemap.xml", got)
            got.clear()
            p.probe_sitemaps(get=sitemap_get(got, "User-agent: *\nDisallow: /\nSitemap: https://news.example/sitemap.xml"),
                             out=lines.append, clock=iter(range(10000)).__next__, sleep=lambda s: None, today="2026-12-17")
            self.assertTrue(all(u.endswith("robots.txt") for u in got))
        finally:
            p.HQ_SITES = old

    def test_robots_checks_ai_agent_groups_like_the_watch(self):
        rules = "User-agent: *\nAllow: /\n\nUser-agent: ClaudeBot\nDisallow: /\n"
        self.assertFalse(p.robots_ok(rules, "/sitemap_posts.xml"))           # 12-17 르노그룹 미디어 꼴(가상 규칙)
        self.assertTrue(p.robots_ok("User-agent: *\nAllow: /\n", "/sitemap_posts.xml"))

    def test_url_check_reports_status_or_exception_without_query_or_keys(self):
        lines, got = [], []

        class Boom(Exception):
            pass

        def get(url, headers=None, timeout=None):
            got.append(url)
            if url.endswith("robots.txt"):
                return R(404)
            if "down.example" in url:
                raise Boom("Max retries exceeded with url: /data.zip?token=abc (Caused by SSLError)")
            return R(200, text="x" * 10, content=b"x" * 10, url=url, headers={"Content-Type": "application/zip", "Server": "AkamaiGHost"})
        p.url_check(["https://ok.example/feg/data.zip", "https://down.example/data.zip", "https://ok.example/api?serviceKey=SECRET",
                     "http://plain.example/x"], get=get, out=lines.append, clock=iter(range(1000)).__next__, sleep=lambda s: None)
        joined = "\n".join(lines)
        self.assertIn("주소 확인 ok.example/feg/data.zip HTTP 200", joined)
        self.assertIn("형 application/zip · 서버 AkamaiGHost", joined)
        self.assertIn("예외 Boom: Max retries exceeded with url: /data.zip?… (Caused by SSLError)", joined)
        self.assertNotIn("abc", joined)
        self.assertNotIn("SECRET", joined + " ".join(got))                     # 키 같은 질의가 있는 주소는 부르지도 않는다
        self.assertEqual(joined.count("건너뜀"), 2)

    def test_slug_paths_are_masked_in_public_logs_12_17(self):
        # 12-17: 보도자료 주소 꼬리(낱말-낱말-… 꼴)에 사람 이름이 들어 있어 공개 로그에 찍혔다(가상 이름)
        lines = []

        def get(url, headers=None, timeout=None):
            if url.endswith("robots.txt"):
                return R(404)
            return R(200, text="<html><h1>x</h1></html>", content=b"x", url=url, headers={"Content-Type": "text/html"})
        p.url_check(["https://news.example/eu/articles/press-releases/gildong-hong-managing-director.html",
                     "https://api.example/api/krs/Biuletyn/2026-12-16"], get=get, out=lines.append, clock=iter(range(1000)).__next__,
                    sleep=lambda s: None)
        joined = "\n".join(lines)
        self.assertNotIn("gildong", joined.lower())
        self.assertIn("news.example/eu/articles/*/*.html#", joined)
        self.assertIn("api.example/api/krs/Biuletyn/2026-12-16 HTTP 200", joined)          # 날짜·숫자 조각은 그대로
        self.assertEqual(p.shown_path("/a/b-c-d"), p.shown_path("/a/b-c-d"))
        self.assertNotEqual(p.shown_path("/a/b-c-d"), p.shown_path("/a/e-f-g"))              # 다른 주소는 지문으로 가른다

    def test_link_shapes_show_templates_not_names_12_17(self):
        page = ('<a href="%5CNotices%5C2026%5CHM_PN_09-22-2026.shtm">x</a><a href="\\Notices\\2026\\HM_PN_08-25-2026.shtm">y</a>'
                '<a href="https://mrc.example/Commission_Minutes/VMRC_FINAL_minutes_09-22-2026.pdf">z</a>'
                '<a href="/eu/articles/press-releases/gildong-hong-managing-director.html">n</a><a href="mailto:a@b.c">m</a>'
                '<a href="/calendar.shtm?year=2027#top">c</a>')
        shapes = p.link_shapes(page)
        self.assertIn("/Notices/9999/HM_PN_99-99-9999.shtm:2", shapes)
        self.assertIn("/Commission_Minutes/VMRC_FINAL_minutes_99-99-9999.pdf:1", shapes)
        self.assertIn("/eu/articles/*/*.html:1", shapes)
        self.assertIn("/calendar.shtm:1", shapes)
        self.assertNotIn("gildong", shapes.lower())
        self.assertNotIn("mailto", shapes)

    def test_robots_why_names_the_group_and_rule_12_17(self):
        text = "User-agent: ClaudeBot\nUser-agent: anthropic-ai\nDisallow: /\n\nUser-agent: *\nDisallow: /wp-admin/\nAllow: /\n"
        why = p.robots_why(text, "/feed/")
        self.assertEqual(len(why), 1)
        names, groups, rule = why[0]
        self.assertEqual((sorted(names), groups, rule), (["anthropic-ai", "claudebot"], ("ClaudeBot", "anthropic-ai"), "Disallow: /"))
        self.assertEqual(p.robots_why(text, "/feed/") and p.robots_ok(text, "/feed/"), False)
        both = p.robots_why("User-agent: *\nDisallow: /rss/search\n", "/rss/search?q=x")
        self.assertEqual(both, [([*p.AGENTS, "*"], ("*",), "Disallow: /rss/search")])          # 모든 수집기를 막음
        self.assertEqual(p.robots_why("User-agent: *\nDisallow: /x\n", "/feed/"), [])           # 막히지 않으면 빈 목록
        lines = []
        rb = p.Robots(lambda url, headers=None, timeout=None: R(200, text=text), lines.append)
        self.assertFalse(rb.allowed("https://pub.example/feed/"))
        self.assertTrue(any("막는 규칙 — claudebot·anthropic-ai ← [User-agent: ClaudeBot, anthropic-ai] Disallow: /" in x for x in lines))

    def test_zip_header_mode_prints_member_columns_and_counts_only_12_17(self):
        import io
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("CASE_DEFENDANTS.csv", 'ACTIVITY_ID,CASE_NUMBER,DEFENDANT_NAME\n1,X-1,"VIRTUAL CORP"\n2,X-2,"OTHER LLC"\n')
            z.writestr("readme.pdf", b"%PDF")
        data = buf.getvalue()

        class Z:
            status_code, headers = 200, {"Last-Modified": "Mon, 14 Dec 2026 10:00:00 GMT", "ETag": "x"}

            def iter_content(self, n):
                yield data
        lines = []

        def get(url, headers=None, timeout=None, stream=False):
            return R(404) if url.endswith("/robots.txt") else Z()
        p.url_check(["mode:zip-header", "https://data.example/files/case_downloads.zip"], get=get, out=lines.append, sleep=lambda s: None)
        blob = "\n".join(lines)
        self.assertIn("ZIP 안 CASE_DEFENDANTS.csv 0MB · 줄 2 · 칸 3: ACTIVITY_ID,CASE_NUMBER,DEFENDANT_NAME", blob)
        self.assertIn("Last-Modified Mon, 14 Dec 2026 10:00:00 GMT", blob)
        self.assertNotIn("VIRTUAL CORP", blob)                                            # 값은 안 찍는다
        self.assertIn("ZIP 안 readme.pdf", blob)

    def test_tables_mode_prints_table_heads_marker_rows_and_links_12_18(self):
        # 12-18: 영국 SMMT·독일 KBA 월간 신차 등록 화면의 브랜드 표 꼴과 자료 주소를 새 감시 전에 본다(공개 브랜드 수치)
        page = ("<html><table><caption> Top ten   marques </caption><tr><th>Marque</th><th>Nov-26</th><th>% change</th></tr>"
                "<tr><td>Ford</td><td>10,000</td><td>-2.0%</td></tr><tr><td>Kia</td><td>7,123</td><td>+5.1%</td></tr></table>"
                "<table><tr><th>Fuel</th><th>Nov-26</th></tr><tr><td>BEV</td><td>54,711</td></tr></table>"
                '<a href="/wp-content/uploads/2026/12/Nov-26-by-brand.xlsx?ver=2">Brand <b>xlsx</b></a>'
                '<a href="/news/">News</a></html>')
        lines = []

        def get(url, headers=None, timeout=None):
            return R(404) if url.endswith("/robots.txt") else R(200, text=page, headers={"Content-Type": "text/html"})
        p.url_check(["mode:tables", "marker:Kia", "marker:.xlsx", "https://stats.example/vehicle-data/car-registrations/"],
                    get=get, out=lines.append, sleep=lambda s: None)
        blob = "\n".join(lines)
        self.assertIn("표 1/2 · 줄 3 · 제목 Top ten marques · 머리 Marque | Nov-26 | % change · 줄[Kia | 7,123 | +5.1%]", blob)
        self.assertIn("표 2/2 · 줄 2 · 머리 Fuel | Nov-26", blob)
        self.assertIn("표지 고리 /wp-content/uploads/2026/12/Nov-26-by-brand.xlsx (Brand xlsx)", blob)
        self.assertNotIn("ver=2", blob)
        # mode:tables가 없으면 표 줄을 안 찍는다(지금과 같음)
        lines.clear()
        p.url_check(["marker:Kia", "https://stats.example/vehicle-data/car-registrations/"], get=get, out=lines.append, sleep=lambda s: None)
        self.assertFalse(any("표 1/2" in x for x in lines))

    def test_rss_dates_mode_counts_date_windows_without_titles_12_18(self):
        import datetime as _dt
        now = _dt.datetime(2026, 12, 18, 3, 0, tzinfo=_dt.timezone.utc)
        rss = ('<rss xmlns:News="https://www.bing.com/news/search?q=x&amp;format=rss"><channel>'
               "<item><title>Secret headline one</title><pubDate>Thu, 18 Dec 2026 01:00:00 GMT</pubDate><News:Source>Reuters</News:Source></item>"
               "<item><title>Secret headline two</title><pubDate>Mon, 15 Dec 2026 01:00:00 GMT</pubDate><News:Source>Reuters</News:Source></item>"
               "<item><title>Secret headline three</title><pubDate>Mon, 01 Dec 2026 01:00:00 GMT</pubDate><News:Source>Bloomberg</News:Source></item>"
               "<item><title>No date</title></item></channel></rss>").encode()
        line = p.rss_dates(rss, now)
        self.assertIn("건수 4 · 날짜 있음 3 · 24시간 안 1 · 96시간 안 2 · 7일 안 2", line)
        self.assertIn("가장 새 12-18 10:00 · 가장 옛 12-01 10:00", line)
        self.assertIn("앞 5건 [12-18 10:00, 12-15 10:00, 12-01 10:00, ?]", line)
        self.assertIn("매체 2곳 Reuters:2, Bloomberg:1", line)
        self.assertNotIn("Secret", line)
        self.assertEqual(p.rss_dates(b"not xml"), "XML 아님")
        lines, seen_headers = [], []

        def get(url, headers=None, timeout=None):
            if url.endswith("/robots.txt"):
                return R(404)
            seen_headers.append(headers)
            return R(200, content=rss, headers={"Content-Type": "application/rss+xml; charset=utf-8"})
        p.url_check(["mode:rss-dates", "ua:global", "https://news.example/news/search?q=site%3Areuters.com+Hyundai&format=rss",
                     "https://news.example/news/search?q=Hyundai&format=rss"], get=get, out=lines.append, sleep=lambda s: None)
        blob = "\n".join(lines)
        self.assertIn("#1 news.example/news/search RSS 날짜 — 건수 4", blob)
        self.assertIn("#2 news.example/news/search RSS 날짜", blob)
        self.assertNotIn("reuters.com", blob)                                     # 질의는 로그에 안 남긴다
        self.assertNotIn("Secret", blob)
        self.assertEqual(seen_headers[0], p.GLOBAL_COLLECTOR_HEADERS)

    def test_robots_only_mode_does_not_call_the_urls_12_17(self):
        calls, lines = [], []

        def get(url, headers=None, timeout=None):
            calls.append(url)
            return R(200, text="User-agent: *\nDisallow: /x\n") if url.endswith("/robots.txt") else R(200, text="body")
        p.url_check(["mode:robots", "https://a.example/ok", "https://a.example/x", "https://b.example/y"], get=get, out=lines.append, sleep=lambda s: None)
        self.assertEqual(calls, ["https://a.example/robots.txt", "https://b.example/robots.txt"])
        self.assertTrue(any("a.example/ok 허용 True" in x for x in lines))
        self.assertTrue(any("a.example/x 허용 False" in x for x in lines))

    def test_old_parser_and_rfc9309_must_both_allow_12_17(self):
        # 3.12 robotparser는 'Allow: /' 다음 'Disallow: /search'면 /search를 허용 — RFC 9309(가장 긴 규칙)는 막는다
        lines = []
        rb = p.Robots(lambda url, headers=None, timeout=None: R(200, text="User-agent: *\nAllow: /\nDisallow: /search\n"), lines.append)
        self.assertFalse(rb.allowed("https://ex.example/search?q=1"))
        self.assertTrue(any("RFC 9309 막는 규칙" in x and "Disallow: /search" in x for x in lines))
        self.assertTrue(rb.allowed("https://ex.example/news"))

    def test_robots_is_asked_as_text_and_406_is_not_allow_12_17(self):
        # 12-17: ORSR이 탐침 머리(Accept에 text/plain 없음)에 robots.txt를 406으로 줘서 '없음 = 허용'으로 보고 막힌 발췌를 읽었다
        seen, lines = [], []

        def get(url, headers=None, timeout=None):
            seen.append(headers.get("Accept"))
            if url.endswith("/robots.txt"):
                return R(200, text="User-agent: *\nDisallow: /vypis.asp\n") if "text/plain" in headers.get("Accept", "") else R(406)
            return R(200, text="x")
        rb = p.Robots(get, lines.append)
        self.assertFalse(rb.allowed("https://reg.example/vypis.asp?ID=1&SID=2&P=0"))
        self.assertTrue(rb.allowed("https://reg.example/hladaj_ico.asp?ICO=1"))
        self.assertIn("text/plain", seen[0])
        rb2 = p.Robots(lambda url, headers=None, timeout=None: R(406), lines.append)
        self.assertFalse(rb2.allowed("https://other.example/x"))                       # 406은 미확인 — 부르지 않는다
        rb3 = p.Robots(lambda url, headers=None, timeout=None: R(429), lines.append)
        self.assertFalse(rb3.allowed("https://other.example/x"))                       # 429(호출 제한)도 미확인
        rb4 = p.Robots(lambda url, headers=None, timeout=None: R(404), lines.append)
        self.assertTrue(rb4.allowed("https://other.example/x"))                        # 404는 없음 = 허용

    def test_html_shape_counts_structure_without_text(self):
        html = ('<html><body><div class="view-content row"><h5 class="doc-title">FE/KTF/1/2026 Hankook Tire Gildong Hong</h5>'
                '<table class="table"><tr><td><a href="/files/a.pdf">PDF</a></td></tr></table>'
                '<h5 class="doc-title">FE/KTF/2/2026</h5><a href="?combine=x&page=0">1</a><a href="?combine=x&page=1">2</a></div></body></html>')
        shape = p.html_shape(html)
        self.assertIn("'h5': 2", shape)
        self.assertIn("PDF 고리 1", shape)
        self.assertIn("쪽 번호 [0, 1]", shape)
        self.assertIn("doc-title:2", shape)
        self.assertNotIn("Hankook", shape)
        self.assertNotIn("Gildong", shape)
        det = ('<details class="card"><summary class="card-header"><h5 class="mb-0">FE/KTF/1 Hankook Gildong</h5></summary>'
               '<div class="card-body"><span class="date">2026.12.01.</span><a href="/x.pdf">x</a></div></details>')
        sk = p.skeleton(det)
        self.assertEqual(sk, '<details.card><summary.card-header><h5.mb-0></h5></summary><div.card-body><span.date></span><a></a></div></details>')
        self.assertNotIn("Hankook", p.html_shape(det))

    def test_gzip_sitemap_is_read(self):
        import gzip as gz
        r = R(200, text="", content=gz.compress(SM_URLS))
        self.assertEqual(p.sitemap_summary(p.sitemap_bytes(r, "https://news.example/sitemap-a.xml.gz"), "2026-12-17")["count"], 3)


if __name__ == "__main__":
    unittest.main()
