"""출입처 해외 법인 공식 경영진 페이지 인사 감시(12-10): 페이지 꼴별 '이름 — 직함' 추출(이름 다음 직함·여러 직함·직함 먼저·표와 임기·
한 줄 'NAME, Title'·소개 문장·국문), 대표급 판정(대표 대행 A, 부대표·부의장 아님), 직전 상태 비교, 첫 실행 기준선과 14일 규칙,
웹 아카이브 비교는 B, 꼴 바뀜 3회 규칙, robots.txt·실패·다른 주소는 0건 아님, 공개 로그에 이름 없음. 사람 이름은 모두 지어낸 것."""
import datetime as dt
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import leadership_watch as w  # noqa: E402

NOW = dt.datetime(2026, 12, 10, 7, 20, tzinfo=w.KST)
PAD = "<!-- " + "x" * 2100 + " -->"     # page_watch.fetch는 2000자 아래 화면을 차단 화면으로 본다


def page(body, title="Leadership"):
    return (f"<html><head><title>{title}</title><script>var a='<h3>Fake Person</h3>';</script></head><body>"
            f"<nav><ul><li><a href='/'>Home</a></li><li><a href='/about'>About Us</a></li><li>Leadership</li></ul></nav>"
            f"<h1>{title}</h1>{body}<footer><p>Privacy Policy</p><p>© 2026 Example Corp. All rights reserved.</p></footer>{PAD}</body></html>")


# Kraton 경영진 꼴(12-10 열람): 이름 줄 다음 직함 줄, 아래 소개 칸에서 이름·직함이 한 번 더
CARDS = page(
    "".join(f"<div class='card'><img alt='{n}' src='x.jpg'><h3>{n}</h3><p>{t}</p><a href='#'>Read Bio</a></div>" for n, t in [
        ("Alex Morgan", "Chief Executive Officer"), ("Jamie (Junho) Park", "Chief Strategy Officer"),
        ("Pat Rivera", "Polymers President"), ("Sam van Dijk", "Pine Chemicals President"),
        ("Robin Cho", "Chief Financial Officer"), ("Lee Okafor", "Chief Sustainability Officer and General Counsel")])
    + "<section><h2>Biographies</h2><h3>Alex Morgan</h3><p>Chief Executive Officer</p>"
      "<p>Alex Morgan has led the company since 2022, overseeing its global polymers business and its pine chemicals unit.</p></section>")
# 현대차 인도법인 이사회 꼴(12-10 열람): 사진 + h3 한 줄에 'Mr. 이름 직함'(구분 없음) + 약력
HMIL = page("".join(f"<div class='bod'><img src='p.jpg'><h3>{h}</h3><p>{b}</p></div>" for h, b in [
    ("Mr. Arun Mehta Managing Director &amp; Chief Executive Officer", "Arun Mehta is the Managing Director and CEO of our Company."),
    ("Mr. Ravi Kumar MS Whole Time Director and Chief Manufacturing Officer", "He leads manufacturing."),
    ("Mr. Minsoo Han Whole Time Director and Chief Financial Officer", "He leads finance."),
    ("Ms. Priya Nair Independent Director", "She is an independent director."),
    ("Mr. John Martin Wells Independent Director", "He is an independent director.")]), title="Committees")
# Kraton 이사회 꼴: 한 사람에 직함 줄 여러 개
BOARD = page(
    "<div><p>Taeyoung Seo</p><p>Senior Executive Vice President, Example Chemical</p><p>Chairman of the Board</p></div>"
    "<div><p>Jamie (Junho) Park</p><p>Chief Strategy Officer, Example Corporation</p><p>Director</p></div>"
    "<div><p>Alex Morgan</p><p>Chief Executive Officer, Example Corporation</p><p>Chief Executive Officer, Example Rubber</p><p>Director</p></div>")
# Q ENERGY 꼴: 이름 h3, 직함 h4, 악센트·조사 낀 이름, 부대표(Deputy Managing Director)
HEADS = page(
    "".join(f"<article><img src='p.jpg'><h3>{n}</h3><h4>{t}</h4><p>{n.split()[0]} joined the group in 2019 after ten years in project finance.</p>"
            f"<a href='https://www.linkedin.com/in/x'>LinkedIn</a></article><hr>" for n, t in [
                ("Minho Seo", "Chief Executive Officer & Head of France Division"), ("Mauro Di Santo", "Head of Germany Division and EPC"),
                ("Eduardo de la Vega", "Head of Spain & New Business Development Office"),
                ("Chloë Marchand", "Head of Operational Excellence France & Deputy Managing Director France"),
                ("Clémentine Roux", "Head of Legal France & Compliance Officer France & Deputy Managing Director France")]))
# 두산스코다파워 꼴: 이사회 표(이름 | 이사회 직위 | 현 임기 시작 | 현 임기 끝)
TABLE = page(
    "<table><caption>Table by Composition and Functions of the Board of Directors</caption>"
    "<tr><th>Name</th><th>Position in the Board of Directors</th><th>Commencement of Current Term of Office</th>"
    "<th>Date of Expiration of Current Term of Office</th></tr>"
    "<tr><td>Jinho Kang</td><td>Chairman of the Board of Directors</td><td>1 January 2025</td><td>31 December 2027</td></tr>"
    "<tr><td>Minsu Oh</td><td>Vice-Chairman of the Board of Directors</td><td>18 August 2025</td><td>17 August 2028</td></tr>"
    "<tr><td>Ing. Jiří Dvořák</td><td>Member of the Board of Directors</td><td>1 December 2026</td><td>30 November 2029</td></tr></table>")
# Ark Energy 꼴: 그림 대체 글 + h3에 'NAME, Title' 한 줄(대문자 이름)
INLINE = page(
    "<div><img alt='Jordan Lee'><h3>JORDAN LEE, Chairman</h3><p>Jordan is Executive Chairman of the company and its parent company.</p></div>"
    "<div><img alt='Vic_headshot_b&w'><h3>VIC PATEL, Chief Executive Officer</h3><p>Prior to his appointment as Chief Executive Officer, "
    "Vic served as strategic advisor.</p></div>"
    "<div><img alt='processed-8CAC'><h3>TERRI O'NEILL, Head of People, Performance &amp; Culture</h3><p>Terri leads people strategy.</p></div>")
# 직함이 이름보다 먼저 오는 꼴
REVERSE = page("".join(f"<div><p class='role'>{t}</p><h4>{n}</h4></div>" for t, n in [
    ("President & CEO", "Chris Han"), ("Chief Financial Officer", "Dana Whitfield"), ("General Counsel", "Elle Brooks")]))
# Superior Essex 꼴(검색 색인에서 본 꼴): 사람마다 소개 문장만
BIOS = page(
    "<h2>Leadership Team</h2><h3>Example Solutions</h3><ul>"
    "<li>Dana Choi is the President and Chief Executive Officer of Example Solutions, a role he was named to in July 2025, after serving "
    "in the same capacity for Example Wire for three years.</li>"
    "<li>Klaus Berger is the President of Example Solutions Europe, where he leads the continued growth of the business.</li>"
    "<li>Justin Ahn is the General Counsel and Corporate Secretary for Example Wire.</li>"
    "<li>Eric Perry is a results-driven business executive with broad based expertise.</li></ul>")
# CJ슈완스 꼴: 이름·직함 + 소개글에 '2026년 12월 대표 대행 선임'
CJ_STYLE = page(
    "<div><h3>John Doe</h3><p>Acting CEO of Example Foods and President of Asian Cuisine</p>"
    "<p>John Doe was named acting CEO in December 2026. He continues to lead the Asian cuisine business.</p></div>"
    "<div><h3>Kim Lee</h3><p>Chief Financial Officer</p><p>Kim Lee was named one of the top finance leaders in November 2026.</p></div>"
    "<div><h3>Pat Moss</h3><p>Chief Operating Officer</p><p>Pat Moss joined Example Foods in March 2019.</p></div>")
KOREAN = page(
    "<h2>경영진</h2><ul><li>대표이사 사장 홍길동</li><li>부사장 이영희</li></ul>"
    "<dl><dt>김철수</dt><dd>전무</dd></dl><p>이사회</p><p>인사말</p><p>대표전화 02-000-0000</p>")
# 경영진이 없는 페이지(브랜드 제목 + 설명, 메뉴, '이사회' 제목 뒤 'Director' 글자)
NOISE = page(
    "<h3>Essex Brownell</h3><p>Our distribution brand serves customers across North America.</p>"
    "<h3>Lacroix + Kress</h3><p>We make specialty wire in Europe.</p>"
    "<h2>Board of Directors</h2><p>Read More</p><h3>Global Leader In Cables</h3><p>We are the market leader in magnet wire.</p>"
    "<h3>Contact Us</h3><p>Director of Sales inquiries: use the form.</p>",
    title="Our Brands")


class R:
    def __init__(self, status=200, text="", url=None, data=None):
        self.status_code, self.text, self.url, self._data = status, text, url, data

    def json(self):
        return self._data or {}


def fake(routes, calls=None):
    """routes: 주소 앞부분 → R. 경로가 긴 것부터 맞춘다."""
    def get(url, params=None, headers=None, timeout=None, allow_redirects=True):
        if calls is not None:
            calls.append(url)
        if url.startswith("https://archive.org/wayback/available"):
            url = f"{url}?url={params['url']}"
        for key in sorted(routes, key=len, reverse=True):
            if url.startswith(key):
                r = routes[key]
                if r.url is None:
                    r.url = url
                return r
        return R(404, "not found")
    return get


def nosleep(_):
    return None


PAGE = {"id": "ex-leadership", "company": "DL케미칼", "label": "Example(테스트 법인) 경영진", "url": "https://ex.example.com/about/leadership/"}


BR_NAMES = ("<main><h2>Company management</h2>"
            "<div><h3><a href='/m/1'>Minjun Seo</a></h3><p>President and CEO</p></div>"
            "<div><h3><a href='/m/2'>Ha Eun<br>Kang</a></h3><p>Head of Quality group</p></div>"
            "<div><h3><a href='/m/3'>Ji<br/>Hoon Baek</a></h3><p>Head of Procurement group</p></div>"
            "<div><h3><a href='/m/4'>Tomas<br>Hrubec</a></h3><p>Head of People and Business support group</p></div>"
            "<div><h3><a href='/m/5'>Lena Horak<br>Chief Financial Officer</a></h3></div></main>")


class Extract(unittest.TestCase):
    def test_names_split_by_line_breaks_are_joined_parser_5(self):
        # 12-10 기아 슬로바키아 경영진 화면: 이름 제목을 <br>로 나눠 8명 중 1명이 빠지고 2명은 이름 반쪽이었다(가상 이름)
        people = w.entries(BR_NAMES)
        self.assertEqual(people, {"Minjun Seo": "President and CEO", "Ha Eun Kang": "Head of Quality group", "Ji Hoon Baek": "Head of Procurement group",
                                  "Tomas Hrubec": "Head of People and Business support group", "Lena Horak": "Chief Financial Officer"})
        self.assertEqual(w.text_lines("<h3>Daniel Novak<br>Finance</h3>"), ["Daniel Novak", "Finance"])   # 이름+부서는 잇지 않는다

    def test_names_split_into_blocks_inside_a_heading_are_joined_parser_6(self):
        # 판 5 뒤에도 기아 슬로바키아 화면은 7명 — 이름이 제목 안 블록 칸으로 나뉘었다(가상 이름)
        html = ("<main>"
                "<div><h3><a href='/m/1'><div class='n'>Ha Eun</div><div class='s'>Kang</div></a></h3><p>Head of Quality group</p></div>"
                "<div><h3><a href='/m/2'><div class='n'>Tomas</div><div class='s'>Hrubec</div></a></h3><p>Head of People and Business support group</p></div>"
                "<div><h3><a href='/m/3'><span>Minjun Seo</span></a></h3><p>President and CEO</p></div></main>")
        self.assertEqual(w.entries(html), {"Ha Eun Kang": "Head of Quality group", "Tomas Hrubec": "Head of People and Business support group",
                                           "Minjun Seo": "President and CEO"})
        self.assertEqual(w.text_lines("<h3><div>Lena Horak</div><div>Chief Financial Officer</div></h3>"), ["Lena Horak", "Chief Financial Officer"])
        # 글 속 줄 바꿈 문자로 나뉜 이름도(CMS 이름 칸에 줄 바꿈)
        self.assertEqual(w.entries("<h3><a href='/m/4'>Ji\nHoon Baek</a></h3><p>Head of Procurement group</p><h3><a href='/m/5'>Minjun Seo</a></h3><p>President</p>"),
                         {"Ji Hoon Baek": "Head of Procurement group", "Minjun Seo": "President"})

    def test_cards_name_then_title_bio_repeat_and_top(self):
        people, terms, dated, d = w.entries(CARDS, detail=True)
        self.assertEqual(people, {"Alex Morgan": "Chief Executive Officer", "Jamie (Junho) Park": "Chief Strategy Officer",
                                  "Pat Rivera": "Polymers President", "Sam van Dijk": "Pine Chemicals President",
                                  "Robin Cho": "Chief Financial Officer", "Lee Okafor": "Chief Sustainability Officer and General Counsel"})
        self.assertEqual(d["orientation"], "forward")
        self.assertNotIn("Fake Person", people)                     # 스크립트 속 글자는 안 본다
        self.assertEqual([n for n, t in people.items() if w.is_top(t)], ["Alex Morgan"])   # 사업부 President는 대표급 아님

    def test_multiple_title_lines_are_joined(self):
        people = w.entries(BOARD)
        self.assertEqual(people["Taeyoung Seo"], "Senior Executive Vice President, Example Chemical / Chairman of the Board")
        self.assertEqual(people["Alex Morgan"], "Chief Executive Officer, Example Corporation / Chief Executive Officer, Example Rubber / Director")
        self.assertEqual(len(people), 3)
        self.assertTrue(w.is_top(people["Taeyoung Seo"]))           # 이사회 의장
        self.assertFalse(w.is_top(people["Jamie (Junho) Park"]))

    def test_heading_titles_diacritics_particles_and_deputy_not_top(self):
        people = w.entries(HEADS, w.stop_words({"label": "Q ENERGY(한화솔루션) 경영진"}))
        self.assertEqual(len(people), 5)
        self.assertIn("Chloë Marchand", people)
        self.assertIn("Eduardo de la Vega", people)
        self.assertIn("Mauro Di Santo", people)
        self.assertEqual([n for n, t in people.items() if w.is_top(t)], ["Minho Seo"])     # Deputy Managing Director는 아님

    def test_board_table_terms_and_vice_chair(self):
        people, terms, dated, _ = w.entries(TABLE, w.stop_words({"label": "Doosan Škoda Power(두산에너빌리티) 이사회"}), detail=True)
        self.assertEqual(people, {"Jinho Kang": "Chairman of the Board of Directors", "Minsu Oh": "Vice-Chairman of the Board of Directors",
                                  "Ing. Jiří Dvořák": "Member of the Board of Directors"})
        self.assertEqual(terms["Minsu Oh"], "18 August 2025 – 17 August 2028")
        self.assertEqual(dated["Ing. Jiří Dvořák"], {"date": "2026-12-01", "end": "2026-12-01"})
        self.assertTrue(w.is_top(people["Jinho Kang"]))
        self.assertFalse(w.is_top(people["Minsu Oh"]))

    def test_inline_caps_name_comma_title(self):
        people = w.entries(INLINE)
        self.assertEqual(people, {"Jordan Lee": "Chairman", "Vic Patel": "Chief Executive Officer",
                                  "Terri O'Neill": "Head of People, Performance & Culture"})

    def test_honorific_name_and_designation_run_together(self):
        people = w.entries(HMIL, w.stop_words({"label": "현대차 인도법인(HMIL·인도 상장) 이사회"}))
        self.assertEqual(people, {"Arun Mehta": "Managing Director & Chief Executive Officer",
                                  "Ravi Kumar MS": "Whole Time Director and Chief Manufacturing Officer",
                                  "Minsoo Han": "Whole Time Director and Chief Financial Officer",
                                  "Priya Nair": "Independent Director", "John Martin Wells": "Independent Director"})
        self.assertEqual([n for n, t in people.items() if w.is_top(t)], ["Arun Mehta"])
        self.assertFalse(w.is_name("Mr. Vikram Rao Independent"))        # 직함 꾸밈말은 이름 낱말이 아니다
        self.assertEqual(w.display("Ms. PRIYA NAIR"), "Priya Nair")

    def test_title_first_layout(self):
        people, _, _, d = w.entries(REVERSE, detail=True)
        self.assertEqual(d["orientation"], "reverse")
        self.assertEqual(people, {"Chris Han": "President & CEO", "Dana Whitfield": "Chief Financial Officer", "Elle Brooks": "General Counsel"})
        self.assertTrue(w.is_top(people["Chris Han"]))

    def test_bio_sentence_page_and_role_date(self):
        people, _, dated, d = w.entries(BIOS, w.stop_words({"label": "Superior Essex(㈜LS) 경영진"}), detail=True)
        self.assertEqual(d["primary"], "bio")
        self.assertEqual(people, {"Dana Choi": "President and Chief Executive Officer of Example Solutions",
                                  "Klaus Berger": "President of Example Solutions Europe",
                                  "Justin Ahn": "General Counsel and Corporate Secretary for Example Wire"})
        self.assertEqual(dated["Dana Choi"]["date"], "2025-07")

    def test_cj_style_appointment_month_needs_title_in_sentence(self):
        people, _, dated, _ = w.entries(CJ_STYLE, detail=True)
        self.assertEqual(len(people), 3)
        self.assertEqual(dated["John Doe"], {"date": "2026-12", "end": "2026-12-31"})
        self.assertNotIn("Kim Lee", dated)                            # 수상 소식의 'named … November 2026'은 선임일 아님
        self.assertNotIn("Pat Moss", dated)                           # 'joined … March 2019'는 직함 없는 문장
        self.assertTrue(w.is_top(people["John Doe"]))

    def test_korean_titles(self):
        people = w.entries(KOREAN)
        self.assertEqual(people, {"홍길동": "대표이사 사장", "이영희": "부사장", "김철수": "전무"})
        self.assertTrue(w.is_top("대표이사 사장"))
        self.assertFalse(w.is_top("부사장"))
        self.assertFalse(w.is_top("전무"))

    def test_noise_page_yields_nothing(self):
        self.assertEqual(w.entries(NOISE, w.stop_words({"label": "Superior Essex(㈜LS) 경영진"})), {})

    def test_same_title_typo_twin_is_one_person(self):
        # 12-10 Kraton 경영진 페이지 꼴: 위 칸과 소개 칸의 이름 두 글자가 뒤바뀜(같은 직함) — 한 사람으로(가상 이름)
        html = page("<div><h3>Dana Holt</h3><p>Chief Human Resources Officer</p></div><div><h3>Tom Kay</h3><p>Chief Financial Officer</p></div>"
                    "<div><h3>Ian Kim</h3><p>Chief Planning Officer</p></div>"
                    "<section><h3>Dnaa Holt</h3><p>Chief Human Resources Officer</p><p>Dnaa Holt leads human resources.</p></section>")
        self.assertEqual(w.entries(html), {"Dana Holt": "Chief Human Resources Officer", "Tom Kay": "Chief Financial Officer",
                                           "Ian Kim": "Chief Planning Officer"})
        self.assertFalse(w.near_same("Tom Kay", "Ian Kim"))           # 성이 같아도 이름이 세 글자 넘게 다르면 다른 사람
        self.assertFalse(w.near_same("Jo Ra", "Ji Ra"))               # 너무 짧은 이름은 묶지 않는다

    def test_job_titles_are_not_names_and_surname_page_is_allowed(self):
        # 12-10 OCI Energy 팀 화면: 'Field Engineer'(직무)가 이름으로, 다음 사람이 성(메뉴 낱말과 같은 'Page') 때문에 빠져 그 직함이 앞 직무에 붙었다
        html = page("".join(f"<div><h4>{n}</h4><p>{t}</p></div>" for n, t in [
            ("John Fielder", "Field Engineer"), ("Laura Page", "Director, Project Development"), ("Mike Meza", "Lead O&amp;M Operator"),
            ("Sabah Rahim", "President")]) + "<p>Read More</p><p>Investor Relations</p>", title="Our Team")
        self.assertEqual(w.entries(html), {"Laura Page": "Director, Project Development", "Sabah Rahim": "President"})
        self.assertFalse(w.is_name("Field Engineer"))
        self.assertTrue(w.is_name("Laura Page"))
        self.assertFalse(w.is_name("Read More"))
        self.assertFalse(w.is_name("Investor Relations"))

    def test_when_formats(self):
        self.assertEqual(w.when("1 January 2025")[2], "2025-01-01")
        self.assertEqual(w.when("January 5, 2027")[2], "2027-01-05")
        self.assertEqual(w.when("Sept. 2026")[1], dt.date(2026, 9, 30))
        self.assertEqual(w.when("December 2026")[0:2], (dt.date(2026, 12, 1), dt.date(2026, 12, 31)))
        self.assertEqual(w.when("2026.12.01")[2], "2026-12-01")
        self.assertEqual(w.when("01.12.2026")[2], "2026-12-01")
        self.assertEqual(w.when("2026년 12월")[2], "2026-12")
        self.assertIsNone(w.when("31 February 2026"))
        self.assertIsNone(w.when("soon"))


class Events(unittest.TestCase):
    def test_cj_style_change_is_a(self):
        old = {"Jane Roe": "Interim Chief Executive Officer", "John Doe": "President of Asian Cuisine", "Kim Lee": "Chief Financial Officer"}
        new = {"John Doe": "Acting CEO of Example Foods and President of Asian Cuisine", "Kim Lee": "Chief Financial Officer",
               "Max Hale": "Chief Quality Officer"}
        added, removed, changed = w.diff(old, new)
        ev = {e["kind"]: e for e in w.make_events(PAGE, added, removed, changed, NOW.isoformat(), "prev", "2026-12-09")}
        self.assertEqual(ev["removed"]["tier"], "A")                 # 대표(임시) 이름이 빠짐
        self.assertEqual(ev["changed"]["tier"], "A")                 # 대표 대행으로 바뀜
        self.assertEqual(ev["added"]["tier"], "B")                   # 품질 책임자 새로
        self.assertIn("「President of Asian Cuisine」 → 「Acting CEO of Example Foods and President of Asian Cuisine」", ev["changed"]["text"])
        self.assertIn("직전 확인 2026-12-09 대비", ev["removed"]["text"])
        self.assertTrue(ev["changed"]["id"].startswith("ldr:ex-leadership:"))

    def test_wayback_comparison_is_b_even_for_ceo(self):
        e = w.make_events(PAGE, [("New Boss", "Chief Executive Officer")], [], [], NOW.isoformat(), "wayback", "2026-10-26")[0]
        self.assertEqual(e["tier"], "B")
        self.assertTrue(e["top"])
        self.assertIn("그 사이 언제 바뀌었는지는 모름", e["text"])

    def test_spelling_fix_is_not_a_change(self):
        self.assertEqual(w.diff({"Dnaa Holt": "Chief Human Resources Officer"}, {"Dana Holt": "Chief Human Resources Officer"}), ([], [], []))
        self.assertEqual(w.diff({"Jon Smithe": "Chief Financial Officer"}, {"John Smithe": "Chief Executive Officer"}),
                         ([], [], [("John Smithe", "Chief Financial Officer", "Chief Executive Officer")]))
        added, removed, _ = w.diff({"Tom Kay": "Chief Financial Officer"}, {"Ian Kim": "Chief Financial Officer"})
        self.assertEqual((added, removed), ([("Ian Kim", "Chief Financial Officer")], [("Tom Kay", "Chief Financial Officer")]))   # 진짜 교체

    def test_name_normalization_ignores_case_and_accents(self):
        self.assertEqual(w.diff({"CHLOE MARCHAND": "Head of Legal"}, {"Chloë Marchand": "Head of Legal"}), ([], [], []))


def site(html, *, robots=R(404), wb=None, wb_html=None, final=None):
    routes = {"https://ex.example.com/robots.txt": robots, PAGE["url"]: R(200, html, url=final)}
    routes["https://archive.org/wayback/available"] = R(200, data={"archived_snapshots": (
        {"closest": {"available": True, "timestamp": wb.replace("-", "") + "120000", "status": "200"}} if wb else {})})
    if wb:
        routes[f"https://web.archive.org/web/{wb.replace('-', '')}120000id_/"] = R(200, wb_html)
    return routes


def state(people, last="2026-12-09T19:20:00+09:00", **kw):
    return {"pages": [{**PAGE, "status": "ok", "people": people, "lastOk": last, "parser": w.PARSER, **kw}], "events": []}


class Run(unittest.TestCase):
    def test_first_run_is_baseline_except_recent_dates_and_wayback_diff_is_b(self):
        old_html = page("<div><h3>Jane Roe</h3><p>Interim Chief Executive Officer</p></div>"
                        "<div><h3>John Doe</h3><p>President of Asian Cuisine</p></div>"
                        "<div><h3>Kim Lee</h3><p>Chief Financial Officer</p></div><div><h3>Pat Moss</h3><p>Chief Operating Officer</p></div>")
        doc = w.run([PAGE], now=NOW, get=fake(site(CJ_STYLE, wb="2026-10-26", wb_html=old_html)), sleep=nosleep)
        self.assertEqual(doc["status"], "complete")
        kinds = sorted((e["kind"], e["name"], e["tier"]) for e in doc["events"])
        # 날짜(2026-12)가 14일 안 → 'recent' A, 웹 아카이브 대비 빠진 사람은 B, 같은 사람(John Doe)을 겹쳐 올리지 않음
        self.assertEqual(kinds, [("recent", "John Doe", "A"), ("removed", "Jane Roe", "B")])
        p = doc["pages"][0]
        self.assertEqual(p["baseline"], {"source": "웹 아카이브 사본", "date": "2026-10-26", "count": 4})
        self.assertEqual(p["count"], 3)

    def test_first_run_without_archive_raises_only_recent(self):
        doc = w.run([PAGE], now=NOW, get=fake(site(CARDS)), sleep=nosleep)
        self.assertEqual(doc["events"], [])
        self.assertEqual(doc["pages"][0]["baseline"]["source"], "없음(첫 확인)")
        self.assertEqual(doc["pages"][0]["status"], "ok")

    def test_old_archive_copy_is_not_used(self):
        doc = w.run([PAGE], now=NOW, get=fake(site(CARDS, wb="2025-01-10", wb_html=REVERSE)), sleep=nosleep)
        self.assertEqual(doc["events"], [])
        self.assertIn("120일보다 오래된 사본", doc["pages"][0]["baseline"]["note"])

    def test_second_run_against_previous_state(self):
        prev = state({"Alex Morgan": "President", "Jamie (Junho) Park": "Chief Strategy Officer", "Pat Rivera": "Polymers President",
                      "Sam van Dijk": "Pine Chemicals President", "Robin Cho": "Chief Financial Officer",
                      "Lee Okafor": "Chief Sustainability Officer and General Counsel", "Old Name": "Chief Technology Officer"})
        calls = []
        doc = w.run([PAGE], now=NOW, previous=prev, get=fake(site(CARDS), calls), sleep=nosleep)
        ev = sorted((e["kind"], e["name"], e["tier"]) for e in doc["events"])
        self.assertEqual(ev, [("changed", "Alex Morgan", "A"), ("removed", "Old Name", "B")])
        self.assertFalse(any("archive.org" in c for c in calls))      # 직전 상태가 있으면 웹 아카이브를 안 본다
        again = w.run([PAGE], now=NOW + dt.timedelta(hours=12), previous=doc, get=fake(site(CARDS)), sleep=nosleep)
        self.assertEqual(len(again["events"]), 2)                     # 같은 변화를 다시 올리지 않음(이전 이벤트는 보존)

    def test_shrink_is_held_until_three_runs(self):
        prev = state({f"Person Number{c}": "Chief Officer" for c in "ABCDEF"})
        two = page("<div><h3>Person NumberA</h3><p>Chief Officer</p></div><div><h3>Person NumberB</h3><p>Chief Officer</p></div>")
        doc = prev
        for i in range(1, 3):
            doc = w.run([PAGE], now=NOW + dt.timedelta(hours=i), previous=doc, get=fake(site(two)), sleep=nosleep)
            p = doc["pages"][0]
            self.assertEqual((p["status"], p["suspectRuns"], len(p["people"]), doc["events"]), ("partial", i, 6, []))
            self.assertIn("급감", p["note"])
        doc = w.run([PAGE], now=NOW + dt.timedelta(hours=3), previous=doc, get=fake(site(two)), sleep=nosleep)
        self.assertEqual(doc["pages"][0]["status"], "ok")
        self.assertEqual(len([e for e in doc["events"] if e["kind"] == "removed"]), 4)
        self.assertIn("3회 연속 같은 결과", doc["events"][0]["text"])

    def test_robots_disallow_keeps_old_people_and_no_events(self):
        prev = state({"Alex Morgan": "Chief Executive Officer"})
        calls = []
        doc = w.run([PAGE], now=NOW, previous=prev, get=fake(site(CARDS, robots=R(200, "User-agent: *\nDisallow: /about/")), calls),
                    sleep=nosleep)
        p = doc["pages"][0]
        self.assertEqual((p["status"], p["error"], p["people"], doc["events"]), ("failed", "robots.txt가 막음 — 읽지 않음",
                                                                                 {"Alex Morgan": "Chief Executive Officer"}, []))
        self.assertNotIn(PAGE["url"], calls)
        self.assertEqual(doc["status"], "failed")
        self.assertEqual(doc["checks"], [{"source": PAGE["label"], "status": "failed", "error": "robots.txt가 막음 — 읽지 않음"}])   # radar_today 수집 상태 줄

    def test_ai_bot_disallow_is_respected(self):
        rp, _ = w.robots_parser(fake({"https://ex.example.com/robots.txt": R(200, "User-agent: ClaudeBot\nDisallow: /\n\nUser-agent: *\nAllow: /")}),
                                PAGE["url"])
        self.assertFalse(w.robots_allows(rp, PAGE["url"]))
        rp, _ = w.robots_parser(fake({"https://ex.example.com/robots.txt": R(200, "User-agent: *\nDisallow: /private/")}), PAGE["url"])
        self.assertTrue(w.robots_allows(rp, PAGE["url"]))
        self.assertEqual(w.robots_parser(fake({"https://ex.example.com/robots.txt": R(503)}), PAGE["url"]), (None, "robots.txt HTTP 503"))

    def test_fetch_failure_and_redirect_are_not_zero(self):
        prev = state({"Alex Morgan": "Chief Executive Officer"})
        doc = w.run([PAGE], now=NOW, previous=prev, get=fake({PAGE["url"]: R(403, "denied")}), sleep=nosleep)
        self.assertEqual((doc["pages"][0]["status"], doc["pages"][0]["error"], doc["pages"][0]["count"]), ("failed", "HTTP 403", 1))
        doc = w.run([PAGE], now=NOW, previous=prev, get=fake(site(CARDS, final="https://ex.example.com/")), sleep=nosleep)
        self.assertEqual(doc["pages"][0]["status"], "partial")
        self.assertIn("다른 주소로 넘어감", doc["pages"][0]["note"])
        self.assertEqual(doc["events"], [])
        doc = w.run([PAGE], now=NOW, previous=prev, get=fake(site(NOISE)), sleep=nosleep)
        self.assertEqual((doc["pages"][0]["status"], doc["pages"][0]["people"]), ("partial", {"Alex Morgan": "Chief Executive Officer"}))

    def test_parser_change_rebaselines_without_fake_changes(self):
        prev = state({"Noise Line": "Chief Officer", "Alex Morgan": "Chief Executive Officer"}, parser=0)
        calls = []
        doc = w.run([PAGE], now=NOW, previous=prev, get=fake(site(CARDS), calls), sleep=nosleep)
        p = doc["pages"][0]
        self.assertEqual(doc["events"], [])                               # 'Noise Line 빠짐' 같은 가짜 변화 없음
        self.assertEqual((p["status"], p["parser"], p["count"]), ("ok", w.PARSER, 6))
        self.assertIn("기준선 다시", p["rebaseline"])
        self.assertTrue(any("archive.org" in c for c in calls))
        failed = w.run([PAGE], now=NOW, previous=doc, get=fake({PAGE["url"]: R(500, "x")}), sleep=nosleep)
        self.assertEqual(failed["pages"][0]["parser"], w.PARSER)          # 실패해도 판을 잃지 않는다(다음 정상 실행은 직전 비교)

    def test_language_prefix_redirect_is_same_page_and_other_redirect_shows_target(self):
        doc = w.run([PAGE], now=NOW, get=fake(site(CARDS, final="https://ex.example.com/en/about/leadership/")), sleep=nosleep)
        self.assertEqual(doc["pages"][0]["status"], "ok")
        doc = w.run([PAGE], now=NOW, get=fake(site(CARDS, final="https://ex.example.com/leadership")), sleep=nosleep)
        self.assertEqual(doc["pages"][0]["status"], "partial")
        self.assertIn("→ https://ex.example.com/leadership", w.page_line(doc["pages"][0]))
        self.assertFalse(w.same_page("https://a.com/x/", "https://a.com/"))
        self.assertFalse(w.same_page("https://a.com/x/y/", "https://b.com/en/x/y/"))

    def test_staff_page_minor_changes_are_c_but_top_changes_stay_a(self):
        page_ = {**PAGE, "minor": "C"}
        ev = w.make_events(page_, [("New Analyst", "Director, Project Development")], [("Old Boss", "President")], [], NOW.isoformat(), "prev", "2026-12-09")
        self.assertEqual({e["kind"]: e["tier"] for e in ev}, {"added": "C", "removed": "A"})
        wb = w.make_events(page_, [("New Analyst", "Director, Project Development")], [], [], NOW.isoformat(), "wayback", "2026-10-26")
        self.assertEqual(wb[0]["tier"], "C")

    def test_events_carry_press_names(self):
        page_ = {**PAGE, "press": ["크레이튼"]}
        e = w.make_events(page_, [("New Boss", "Chief Executive Officer")], [], [], NOW.isoformat(), "prev", "2026-12-09")[0]
        self.assertEqual(e["press"], ["크레이튼"])

    def test_public_log_lines_carry_no_names_or_titles(self):
        doc = w.run([PAGE], now=NOW, get=fake(site(CJ_STYLE, wb="2026-10-26", wb_html=CARDS)), sleep=nosleep)
        out = w.summary(doc) + " ".join(w.page_line(p) for p in doc["pages"])
        for word in ("John", "Doe", "Kim Lee", "Acting", "Asian", "Officer"):
            self.assertNotIn(word, out)
        self.assertIn("이번에 읽은 이름 3", out)
        self.assertRegex(out, r"지문 [0-9a-f]{8}")

    def test_old_events_expire(self):
        prev = state({"Alex Morgan": "Chief Executive Officer"})
        prev["events"] = [{"id": "ldr:x:1", "detectedAt": "2026-07-01T07:20:00+09:00"}, {"id": "ldr:x:2", "detectedAt": "2026-11-01T07:20:00+09:00"}]
        doc = w.run([PAGE], now=NOW, previous=prev, get=fake(site(page("<div><h3>Alex Morgan</h3><p>Chief Executive Officer</p></div>"))),
                    sleep=nosleep)
        self.assertEqual([e["id"] for e in doc["events"]], ["ldr:x:2"])


# 12-10: 공식 상업 등기(가상 법인·가상 이름) — 12-10 탐침(#1606 push)으로 확인한 응답 꼴
ARES_BODY = {"icoId": "12345678", "zaznamy": [{"primarniZaznam": True, "statutarniOrgany": [
    {"nazevOrganu": "Statutární orgán", "typOrganu": "STATUTARNI_ORGAN", "clenoveOrganu": [
        {"datumZapisu": "2023-01-20", "typAngazma": "STATUTARNI_ORGAN_CLEN", "nazevAngazma": "Člen statutárního orgánu",
         "clenstvi": {"funkce": {"nazev": "jednatel", "vznikFunkce": "2023-01-01"}}, "fyzickaOsoba": {"jmeno": "GILDONG", "prijmeni": "HONG"}},
        {"datumZapisu": "2026-12-03", "typAngazma": "STATUTARNI_ORGAN_CLEN",
         "clenstvi": {"funkce": {"nazev": "jednatel typu A", "vznikFunkce": "2026-12-01"}}, "fyzickaOsoba": {"jmeno": "Minsu", "prijmeni": "PARK"}},
        {"datumZapisu": "2020-01-10", "datumVymazu": "2023-01-20", "typAngazma": "STATUTARNI_ORGAN_CLEN",
         "clenstvi": {"funkce": {"nazev": "jednatel", "vznikFunkce": "2020-01-01", "zanikFunkce": "2022-12-31"}}, "fyzickaOsoba": {"jmeno": "CHEOLSU", "prijmeni": "KIM"}}]},
    {"nazevOrganu": "Prokura", "typOrganu": "PROKURA", "clenoveOrganu": [
        {"datumZapisu": "2021-05-01", "typAngazma": "PROKURA_OSOBA", "nazevAngazma": "Prokura", "fyzickaOsoba": {"jmeno": "Jana", "prijmeni": "NOVÁKOVÁ"}}]}]}]}
RPO_SEARCH = {"results": [{"id": 777, "identifiers": [{"value": "87654321"}]}]}
RPO_ENTITY = {"id": 777, "statutoryBodies": [
    {"stakeholderType": {"value": "Konateľ"}, "validFrom": "2024-01-01", "personName": {"givenNames": ["Kwang", "Su"], "familyNames": ["SONG"]}},
    {"stakeholderType": {"value": "Konateľ"}, "validFrom": "2020-01-01", "validTo": "2023-12-31", "personName": {"givenNames": ["Geon", "Won"], "familyNames": ["SHIN"]}},
    {"stakeholderType": {"value": "Člen dozorného orgánu"}, "validFrom": "2025-03-01", "personName": {"givenNames": ["Eva"], "familyNames": ["Malá"]}}]}
REG_PAGES = [{"id": "plant-cz-register", "company": "현대차", "label": "가상 체코 공장 상업 등기 법정 기관", "registry": "cz-ares", "ico": "12345678",
              "url": "https://or.justice.cz/ias/ui/rejstrik-$firma?ico=12345678", "press": ["현대차 체코"]},
             {"id": "plant-sk-register", "company": "기아", "label": "가상 슬로바키아 공장 법인 등기 법정 기관", "registry": "sk-rpo", "ico": "87654321",
              "url": "https://www.orsr.sk/hladaj_ico.asp?ICO=87654321&SID=0", "press": ["기아 슬로바키아"]}]


def reg_get(ares=ARES_BODY, entity=RPO_ENTITY, calls=None):
    def get(url, headers=None, timeout=None, **kw):
        if calls is not None:
            calls.append(url)
        if url.endswith("/robots.txt"):
            return R(404, "")
        if "ares.gov.cz" in url:
            return R(200, "", data=ares)
        if "/rpo/v1/search" in url:
            return R(200, "", data=RPO_SEARCH)
        if "/rpo/v1/entity/777" in url:
            return R(200, "", data=entity)
        raise AssertionError(url)
    return get


class Registry(unittest.TestCase):
    def test_ares_and_rpo_current_members_titles_and_dates(self):
        people, dated = w.ares_people(ARES_BODY, "2026-12-10")
        self.assertEqual(people, {"Gildong Hong": "jednatel (등기 이사)", "Minsu Park": "jednatel typu A (등기 이사)",
                                  "Jana Nováková": "Prokura (지배인·대리권자)"})        # 지운 사람(KIM)은 빠짐
        self.assertEqual(dated["Minsu Park"], {"date": "2026-12-01", "end": "2026-12-03", "registered": "2026-12-03"})
        people, dated = w.rpo_people(RPO_ENTITY, "2026-12-10")
        self.assertEqual(people, {"Kwang Su Song": "Konateľ (등기 이사)", "Eva Malá": "Člen dozorného orgánu (감사회 위원)"})
        self.assertEqual(dated["Kwang Su Song"]["date"], "2024-01-01")

    def test_first_run_is_a_baseline_except_registered_within_14_days_and_no_wayback(self):
        calls = []
        doc = w.run(REG_PAGES, now=NOW, get=reg_get(calls=calls), sleep=lambda s: None)
        self.assertFalse(any("archive.org" in u for u in calls))                        # 등기는 웹 아카이브와 비교하지 않는다
        self.assertTrue(any(u.endswith("/rpo/v1/search?identifier=87654321") for u in calls))
        pages = {p["id"]: p for p in doc["pages"]}
        self.assertEqual((pages["plant-cz-register"]["status"], pages["plant-cz-register"]["count"]), ("ok", 3))
        self.assertEqual(pages["plant-cz-register"]["baseline"]["source"], "없음(첫 확인 — 상업 등기)")
        [ev] = doc["events"]                                                             # 12-03 등기된 새 jednatel만(14일 안)
        self.assertEqual((ev["kind"], ev["name"], ev["tier"], ev["registry"], ev["terms"]), ("recent", "Minsu Park", "B", "cz-ares", ["법인장"]))
        self.assertIn("가상 체코 공장 상업 등기 법정 기관에 적힌 최근 선임: Minsu Park — 「jednatel typu A (등기 이사)」 · 등기에 적힌 선임일 2026-12-01(등기일 2026-12-03)", ev["text"])
        self.assertNotIn("공식 페이지", ev["text"])

    def test_later_changes_director_b_supervisory_and_prokura_c(self):
        first = w.run(REG_PAGES, now=NOW, get=reg_get(), sleep=lambda s: None)
        ares2 = {"icoId": "12345678", "zaznamy": [{"primarniZaznam": True, "statutarniOrgany": [
            {"nazevOrganu": "Statutární orgán", "clenoveOrganu": [ARES_BODY["zaznamy"][0]["statutarniOrgany"][0]["clenoveOrganu"][1],
                                                                  {"datumZapisu": "2026-12-11", "clenstvi": {"funkce": {"nazev": "jednatel", "vznikFunkce": "2026-12-10"}},
                                                                   "fyzickaOsoba": {"jmeno": "YOUNGHO", "prijmeni": "CHOI"}}]}]}]}
        entity2 = {"id": 777, "statutoryBodies": [RPO_ENTITY["statutoryBodies"][0],
                                                  {"stakeholderType": {"value": "Člen dozorného orgánu"}, "validFrom": "2026-12-09",
                                                   "personName": {"givenNames": ["Petr"], "familyNames": ["Novák"]}}]}
        doc = w.run(REG_PAGES, now=NOW + dt.timedelta(days=1), previous=first, get=reg_get(ares=ares2, entity=entity2), sleep=lambda s: None)
        new = {(e["pageId"], e["kind"], e["name"]): e for e in doc["events"] if e["detectedAt"] == doc["generatedAt"]}
        self.assertEqual(new[("plant-cz-register", "added", "Youngho Choi")]["tier"], "B")
        self.assertEqual(new[("plant-cz-register", "removed", "Gildong Hong")]["tier"], "B")
        self.assertEqual(new[("plant-cz-register", "removed", "Jana Nováková")]["tier"], "C")        # 지배인
        self.assertEqual(new[("plant-sk-register", "added", "Petr Novák")]["tier"], "C")              # 감사회 위원
        self.assertIn("가상 체코 공장 상업 등기 법정 기관에 새 이름: Youngho Choi — 「jednatel (등기 이사)」 · 등기에 적힌 선임일 2026-12-10(등기일 2026-12-11) (직전 확인",
                      new[("plant-cz-register", "added", "Youngho Choi")]["text"])

    def test_public_log_line_for_registers_has_counts_only(self):
        doc = w.run(REG_PAGES, now=NOW, get=reg_get(), sleep=lambda s: None)
        line = w.page_line(next(p for p in doc["pages"] if p["id"] == "plant-cz-register"))
        self.assertIn("plant-cz-register ok · 이번에 읽은 이름 3(대표급 0) · 지문 ", line)
        self.assertIn("등기 cz-ares 구성원 3", line)
        self.assertNotIn("None", line)
        for name in ("Gildong", "Hong", "Minsu", "Park", "Jana"):
            self.assertNotIn(name, line)                                         # 공개 로그에 이름 없음

    def test_register_failures_are_unconfirmed(self):
        def broken(url, headers=None, timeout=None, **kw):
            if url.endswith("/robots.txt"):
                return R(404, "")
            if "/rpo/v1/search" in url:
                return R(200, "", data={"results": []})
            return R(503, "")
        doc = w.run(REG_PAGES, now=NOW, get=broken, sleep=lambda s: None)
        errs = {p["id"]: p.get("error") for p in doc["pages"]}
        self.assertEqual(errs, {"plant-cz-register": "체코 상업 등기(ARES 공공 등기) HTTP 503(끝에 30초 뒤 다시 물어도 실패)",
                                "plant-sk-register": "슬로바키아 법인 등기(RPO) IČO로 찾은 법인 0곳"})        # 법인 0곳은 거절이 아니라 결과 — 다시 안 묻는다
        self.assertEqual(doc["status"], "failed")
        self.assertEqual([p["id"] for p in doc["pages"]].count("plant-cz-register"), 1)        # 다시 물은 법인도 한 줄

    def test_registry_503_is_asked_again_after_other_pages_12_17(self):
        # 12-17 16:32 실행: 슬로바키아 RPO가 법인 3곳 모두 HTTP 503 — 다른 페이지를 다 본 뒤 30초 쉬고 한 번 더
        state, waits, calls = {"down": True}, [], []

        def flaky(url, headers=None, timeout=None, **kw):
            if url.endswith("/robots.txt"):
                return R(404, "")
            calls.append(url)
            if "ares.gov.cz" in url and state["down"]:
                return R(503, "")
            return R(200, "", data=ARES_BODY) if "ares.gov.cz" in url else R(200, "", data={"results": []})

        def sleep(sec):
            waits.append(sec)
            if sec == w.REGISTRY_LATER_WAIT:
                state["down"] = False
        doc = w.run(REG_PAGES, now=NOW, get=flaky, sleep=sleep)
        page = {p["id"]: p for p in doc["pages"]}["plant-cz-register"]
        self.assertEqual((page["status"], page.get("laterRetry")), ("ok", True))
        self.assertEqual(waits.count(w.REGISTRY_LATER_WAIT), 1)
        self.assertEqual(len(doc["pages"]), len(REG_PAGES))
        self.assertTrue(calls[-1].startswith("https://ares.gov.cz"))                          # 끝에 다시
        self.assertFalse(w.REGISTRY_TRANSIENT.search("슬로바키아 법인 등기(RPO) ReadTimeout"))   # 시간 초과는 끝에 다시 안 묻는다
        self.assertFalse(w.REGISTRY_TRANSIENT.search("체코 상업 등기(ARES 공공 등기) HTTP 429"))


class RegistryRateLimit(unittest.TestCase):
    """12-17: 슬로바키아 RPO HTTP 429(그날 머지로 감시가 25분 사이 세 번 돎) — 다시 묻지 않고, 그 등기는 이번 실행에서 더 부르지 않는다."""
    SK = [{**REG_PAGES[1], "id": f"sk-{i}", "ico": str(10 + i), "label": f"가상 슬로바키아 법인 {i}"} for i in range(3)]

    def test_429_is_not_asked_again_and_stops_that_registry_for_the_run(self):
        calls, waits = [], []

        def limited(url, headers=None, timeout=None, **kw):
            if url.endswith("/robots.txt"):
                return R(404, "")
            calls.append(url)
            if "/rpo/v1/" in url:
                return R(429, "")
            return R(200, "", data=ARES_BODY)
        doc = w.run([REG_PAGES[0], *self.SK], now=NOW, get=limited, sleep=waits.append)
        pages = {p["id"]: p for p in doc["pages"]}
        self.assertEqual(sum(1 for u in calls if "/rpo/v1/" in u), 1)                    # 첫 429 뒤로 RPO는 한 번도 더 안 부른다
        self.assertNotIn(w.REGISTRY_RETRY_PAUSE, waits)                                    # 곧바로 다시 묻기 없음
        self.assertNotIn(w.REGISTRY_LATER_WAIT, waits)                                     # 끝에 다시 묻기 없음
        self.assertEqual(pages["plant-cz-register"]["status"], "ok")                       # 다른 등기는 그대로 읽는다
        self.assertEqual([pages[f"sk-{i}"]["status"] for i in range(3)], ["failed", "waiting", "waiting"])   # 실제로 429를 받은 한 곳만 실패
        self.assertIn("HTTP 429 — 이 등기는 3시간 쉼", pages["sk-0"]["error"])
        self.assertIn("호출 제한(HTTP 429) — 가상 슬로바키아 법인 0 조회에서 받아 이번 실행은 더 묻지 않음", pages["sk-1"]["reason"])
        self.assertTrue(all(pages[f"sk-{i}"].get("limited") and pages[f"sk-{i}"].get("limitedAt") == doc["generatedAt"] for i in range(3)))
        self.assertEqual(len(doc["pages"]), 4)
        self.assertNotIn(" · ", pages["sk-0"]["error"])                                    # 연속 실패 3회부터 ' · ' 뒤는 '확인된 사정'으로 보인다
        checks = {c["source"]: c for c in doc["checks"]}
        self.assertEqual((checks["가상 슬로바키아 법인 1"]["status"], checks["가상 슬로바키아 법인 0"]["status"]), ("waiting", "failed"))
        self.assertIn("호출 제한", checks["가상 슬로바키아 법인 1"]["reason"])
        self.assertIn("등기 호출 제한 대기 2", w.summary(doc))
        self.assertIn("(슬로바키아 법인 등기(RPO) 호출 제한(HTTP 429) — 가상 슬로바키아 법인 0 조회에서 받아", w.page_line(pages["sk-1"]))
        # 다음 실행이 3시간 안이면 이 등기는 부르지 않고 '대기'(받은 때부터 3시간 — 대기 실행이 시각을 늦추지 않는다)
        calls.clear()
        nxt = w.run([REG_PAGES[0], *self.SK], now=NOW + dt.timedelta(hours=1), previous=doc, get=limited, sleep=lambda s: None)
        npages = {p["id"]: p for p in nxt["pages"]}
        self.assertFalse([u for u in calls if "/rpo/v1/" in u])
        self.assertEqual([npages[f"sk-{i}"]["status"] for i in range(3)], ["waiting"] * 3)
        self.assertEqual(npages["sk-2"]["limitedAt"], doc["generatedAt"])
        until = (NOW + dt.timedelta(hours=3)).strftime("%m-%d %H:%M")
        self.assertIn(f"호출 제한(HTTP 429) 뒤 3시간 쉼({until}까지) — 다음 실행에 다시", npages["sk-0"]["reason"])
        self.assertNotIn(f"{until} 뒤 다시", npages["sk-0"]["reason"])   # 12-19: 지난 시각을 '뒤 다시'로 약속하지 않는다
        later = w.run([REG_PAGES[0], *self.SK], now=NOW + dt.timedelta(hours=2), previous=nxt, get=limited, sleep=lambda s: None)
        self.assertEqual({p["id"]: p for p in later["pages"]}["sk-0"]["status"], "waiting")
        self.assertFalse([u for u in calls if "/rpo/v1/" in u])
        # 3시간이 지나면 다시 부른다
        back = w.run([REG_PAGES[0], *self.SK], now=NOW + dt.timedelta(hours=3, minutes=1), previous=later, get=reg_get(), sleep=lambda s: None)
        self.assertEqual([{p["id"]: p for p in back["pages"]}[f"sk-{i}"]["status"] for i in range(3)], ["ok"] * 3)

    def test_recent_ok_registry_result_is_reused_within_3_hours_12_17(self):
        # 그날 머지 push 실행이 25분 사이 세 번 돌아 RPO를 거듭 불렀다 — 직전 정상 조회가 3시간 안이면 그대로 두고 부르지 않는다
        calls = []
        first = w.run(REG_PAGES, now=NOW, get=reg_get(calls=calls), sleep=lambda s: None)
        n_first = len([u for u in calls if not u.endswith("/robots.txt")])
        self.assertGreater(n_first, 0)
        calls.clear()
        again = w.run(REG_PAGES, now=NOW + dt.timedelta(minutes=25), previous=first, get=reg_get(calls=calls), sleep=lambda s: None)
        self.assertEqual(calls, [])                                                         # robots.txt도 안 부른다
        pages = {p["id"]: p for p in again["pages"]}
        self.assertTrue(all(pages[x["id"]]["status"] == "ok" and pages[x["id"]].get("reused") for x in REG_PAGES))
        self.assertEqual(pages["plant-sk-register"]["checkedAt"], first["generatedAt"])     # 조회 시각은 그때 것
        self.assertEqual(pages["plant-sk-register"]["people"], {p["id"]: p for p in first["pages"]}["plant-sk-register"]["people"])
        self.assertEqual(again["status"], "complete")
        self.assertIn("등기 직전 결과 그대로 2", w.summary(again))
        self.assertIn("결과 그대로)", w.page_line(pages["plant-cz-register"]))
        # 재사용한 결과도 조회 시각은 첫 조회 — 그로부터 3시간이 지나면 부른다
        third = w.run(REG_PAGES, now=NOW + dt.timedelta(hours=3, minutes=5), previous=again, get=reg_get(calls=calls), sleep=lambda s: None)
        self.assertTrue([u for u in calls if "/rpo/v1/" in u])
        self.assertFalse(any(p.get("reused") for p in third["pages"]))
        # 직전이 실패(429 아님)면 3시간 안이라도 다시 부른다
        calls.clear()
        failed_prev = {**first, "pages": [dict(p, status="failed", error="HTTP 503") for p in first["pages"]]}
        w.run(REG_PAGES, now=NOW + dt.timedelta(minutes=30), previous=failed_prev, get=reg_get(calls=calls), sleep=lambda s: None)
        self.assertTrue([u for u in calls if "/rpo/v1/" in u])

    def test_a_503_queued_for_later_is_not_asked_again_after_a_429(self):
        # 첫 법인 503(끝에 다시 묻기로) → 둘째 법인 429 → 끝에 다시 묻지 않고 첫 실패 줄을 그대로 두되 사정을 붙인다
        calls, waits = [], []

        def mixed(url, headers=None, timeout=None, **kw):
            if url.endswith("/robots.txt"):
                return R(404, "")
            calls.append(url)
            return R(503, "") if "identifier=10" in url else R(429, "")
        doc = w.run(self.SK[:2], now=NOW, get=mixed, sleep=waits.append)
        pages = {p["id"]: p for p in doc["pages"]}
        self.assertEqual(len(doc["pages"]), 2)
        self.assertIn("HTTP 503", pages["sk-0"]["error"])
        self.assertIn("끝에 다시 묻지 않음 — 그 사이 이 등기가 호출 제한(HTTP 429)", pages["sk-0"]["error"])
        self.assertIn("HTTP 429", pages["sk-1"]["error"])
        self.assertEqual(len(calls), 3)                     # 503 법인은 곧바로 한 번 더(일시 오류), 429 법인은 한 번 — 끝에 다시 없음
        self.assertNotIn(w.REGISTRY_LATER_WAIT, waits)


# 12-11: 등기의 옛 기록 정리(끝난 날·선임일이 오래된 변화는 참고 C)·회사 화면 ↔ 등기 짝(가상 법인·가상 이름)
def rpo_entity(*bodies):
    return {"id": 777, "statutoryBodies": [{"stakeholderType": {"value": "Konateľ"}, "personName": {"givenNames": g.split(), "familyNames": [f]},
                                            "validFrom": start, **({"validTo": end} if end else {})} for g, f, start, end in bodies]}


SK_ONLY = [REG_PAGES[1]]


class RegistryStaleRecords(unittest.TestCase):
    def test_ended_dates_from_ares_and_rpo(self):
        self.assertEqual(w.ares_ended(ARES_BODY, "2026-12-10"), {"Cheolsu Kim": "2022-12-31"})     # 직무 끝난 날(지운 날보다 먼저)
        ent = rpo_entity(("Kwang Su", "SONG", "2024-01-01", None), ("Geon Won", "SHIN", "2020-01-01", "2023-12-31"),
                         ("Geon Won", "SHIN", "2024-02-01", "2025-06-30"), ("Kwang Su", "SONG", "2019-01-01", "2020-01-01"))
        self.assertEqual(w.rpo_ended(ent, "2026-12-10"), {"Geon Won Shin": "2025-06-30"})          # 가장 늦은 끝, 지금 있는 사람은 뺀다

    def test_old_end_dates_are_reference_c_recent_end_keeps_b(self):
        first_ent = rpo_entity(("Dalja Kang", "", "2006-08-01", None), ("Boram Seo", "", "2019-06-01", None), ("Mina Yoo", "", "2022-06-01", None))
        first_ent["statutoryBodies"] = [{**b, "personName": {"givenNames": [b["personName"]["givenNames"][0]],
                                                             "familyNames": [b["personName"]["givenNames"][1]]}} for b in first_ent["statutoryBodies"]]
        first = w.run(SK_ONLY, now=NOW, get=reg_get(entity=first_ent), sleep=lambda s: None)
        second_ent = {"id": 777, "statutoryBodies": [
            {**first_ent["statutoryBodies"][0], "validTo": "2014-05-01"},          # 오래전 끝난 기록이 이제 정리됨
            {**first_ent["statutoryBodies"][1], "validTo": "2026-12-09"},          # 최근 끝남
            first_ent["statutoryBodies"][2],
            {"stakeholderType": {"value": "Konateľ"}, "validFrom": "2015-01-01", "personName": {"givenNames": ["Hana"], "familyNames": ["Moon"]}},  # 옛 기록이 새로
            {"stakeholderType": {"value": "Konateľ"}, "validFrom": "2026-12-08", "personName": {"givenNames": ["Jisu"], "familyNames": ["Bae"]}}]}
        doc = w.run(SK_ONLY, now=NOW + dt.timedelta(days=1), previous=first, get=reg_get(entity=second_ent), sleep=lambda s: None)
        new = {(e["kind"], e["name"]): e for e in doc["events"] if e["detectedAt"] == doc["generatedAt"]}
        self.assertEqual(set(new), {("removed", "Dalja Kang"), ("removed", "Boram Seo"), ("added", "Hana Moon"), ("added", "Jisu Bae")})
        old, recent = new[("removed", "Dalja Kang")], new[("removed", "Boram Seo")]
        self.assertEqual((old["tier"], old["ended"]), ("C", "2014-05-01"))
        self.assertIn("빠진 이름: Dalja Kang(직전 직함 「Konateľ (등기 이사)」) · 등기에 적힌 끝난 날 2014-05-01 (직전 확인", old["text"])
        self.assertTrue(old["text"].endswith("— 참고: 등기에 적힌 끝난 날 2014-05-01 — 오래전 끝난 기록이 이제 정리된 것으로 보임"))
        self.assertEqual((recent["tier"], recent["ended"], recent.get("stale")), ("B", "2026-12-09", None))
        self.assertEqual(new[("added", "Hana Moon")]["tier"], "C")
        self.assertIn("옛 기록이 새로 나타난 것으로 보임", new[("added", "Hana Moon")]["text"])
        self.assertEqual((new[("added", "Jisu Bae")]["tier"], new[("added", "Jisu Bae")].get("stale")), ("B", None))

    def test_website_events_ignore_ended(self):
        evs = w.make_events(PAGE, [], [("Jane Roe", "Chief Executive Officer")], [], "2026-12-11T07:20:00+09:00", "prev", "2026-12-10",
                            ended={"Jane Roe": "2010-01-01"})
        self.assertEqual((evs[0]["tier"], evs[0].get("ended"), evs[0].get("stale")), ("A", None, None))   # 회사 화면은 등기 끝난 날을 쓰지 않는다


    def test_same_top_seat_swap_is_one_line_12_19(self):
        # 12-19 운영: Kraton 이사회 의장 교체가 A 두 줄(새 이름·빠진 이름)로 따로 올랐다 — 같은 자리 하나·하나면 새 이름 줄로 묶는다(가상 이름)
        added = [("New Chair", "Executive Vice President, CTO, Parent Co / Chairman of the Board"), ("New Analyst", "Analyst")]
        removed = [("Old Chair", "Executive Vice President, Parent Co / Chairman of the Board")]
        ev = {e["name"]: e for e in w.make_events(PAGE, added, removed, [], NOW.isoformat(), "prev", "2026-12-17")}
        new, gone = ev["New Chair"], ev["Old Chair"]
        self.assertEqual((new["tier"], gone["tier"]), ("A", "C"))
        self.assertEqual((new["replaces"]["name"], gone["replacedBy"]), ("Old Chair", new["id"]))
        self.assertIn("같은 자리(「Chairman of the Board」)에서 같은 때 빠진 이름: Old Chair — 교체로 보임", new["text"])
        self.assertIn("참고: 같은 자리 새 이름 New Chair 줄에 교체로 묶음", gone["text"])
        self.assertNotIn("replaces", ev["New Analyst"])
        # 같은 자리에 새 이름이 둘이면 누가 뒤인지 모른다 — 묶지 않음
        two = w.make_events(PAGE, added + [("Other Chair", "Chairman")], removed, [], NOW.isoformat(), "prev", "2026-12-17")
        self.assertFalse(any(e.get("replaces") or e.get("replacedBy") for e in two))
        self.assertEqual({e["tier"] for e in two if e["name"] != "New Analyst"}, {"A"})
        # 웹 아카이브 비교(바뀐 날 모름)는 묶지 않음
        wb = w.make_events(PAGE, added, removed, [], NOW.isoformat(), "wayback", "2026-10-26")
        self.assertFalse(any(e.get("replaces") for e in wb))


    def test_stored_swap_lines_are_paired_on_the_next_run_12_20(self):
        # 12-20 운영: 12-19 묶음 규칙 전에 저장된 Kraton 의장 교체 두 줄이 대표급 A 두 줄로 남았다 — 다음 실행에서 저장 줄도 묶는다(가상 이름)
        added = [("New Chair", "Executive Vice President, CTO, Parent Co / Chairman of the Board")]
        removed = [("Old Chair", "Executive Vice President, Parent Co / Chairman of the Board")]
        old = w.make_events(PAGE, added, removed, [], "2026-12-18T06:21:00+09:00", "prev", "2026-12-17")
        for e in old:                                   # 옛 코드로 저장된 모양: 묶음 표시 없이 둘 다 A
            e.pop("replaces", None)
            e.pop("replacedBy", None)
            e["tier"] = "A"
            e["text"] = e["text"].split(" — 같은 자리")[0].split(" — 참고: 같은 자리")[0]
        other = w.make_events(PAGE, [("Late Chair", "Chairman")], [], [], "2026-12-19T06:21:00+09:00", "prev", "2026-12-18")
        events = [dict(e) for e in old] + other
        w.pair_stored_swaps(events)
        ev = {e["name"]: e for e in events}
        self.assertEqual((ev["New Chair"]["tier"], ev["Old Chair"]["tier"]), ("A", "C"))
        self.assertEqual(ev["New Chair"]["replaces"]["name"], "Old Chair")
        self.assertNotIn("replaces", ev["Late Chair"])                    # 다른 실행의 줄과는 묶지 않음
        text = ev["New Chair"]["text"]
        w.pair_stored_swaps(events)                                       # 다시 돌아도 그대로
        self.assertEqual(ev["New Chair"]["text"], text)
        self.assertEqual(text.count("교체로 보임"), 1)

class JointStockRegister(unittest.TestCase):
    """12-11: 주식회사(a.s.) 등기 — 기관 없이 적힌 직무 이름(předseda·místopředseda·člen)은 기관을 붙여 푼다(가상 법인·가상 이름)."""
    BODY = {"icoId": "11112222", "zaznamy": [{"primarniZaznam": True,
        "statutarniOrgany": [{"nazevOrganu": "Statutární orgán", "typOrganu": "STATUTARNI_ORGAN", "clenoveOrganu": [
            {"datumZapisu": "2025-01-05", "clenstvi": {"funkce": {"nazev": "předseda", "vznikFunkce": "2025-01-01"}}, "fyzickaOsoba": {"jmeno": "GILDONG", "prijmeni": "HONG"}},
            {"datumZapisu": "2025-08-20", "clenstvi": {"funkce": {"nazev": "člen představenstva", "vznikFunkce": "2025-08-18"}}, "fyzickaOsoba": {"jmeno": "MINSU", "prijmeni": "PARK"}}]},
            {"nazevOrganu": "Prokura", "typOrganu": "PROKURA", "clenoveOrganu": [
                {"datumZapisu": "2024-01-01", "nazevAngazma": "Prokura", "fyzickaOsoba": {"jmeno": "Jana", "prijmeni": "NOVÁ"}}]}],
        "ostatniOrgany": [{"nazevOrganu": "Dozorčí rada", "typOrganu": "DOZORCI_RADA", "clenoveOrganu": [
            {"datumZapisu": "2025-02-01", "clenstvi": {"funkce": {"nazev": "místopředseda", "vznikFunkce": "2025-01-20"}}, "fyzickaOsoba": {"jmeno": "PETR", "prijmeni": "DVOŘÁK"}}]}]}]}

    def test_generic_function_names_get_their_organ(self):
        people, _ = w.ares_people(self.BODY, "2026-12-11")
        self.assertEqual(people, {"Gildong Hong": "předseda představenstva (이사회 의장)", "Minsu Park": "člen představenstva (이사)",
                                  "Jana Nová": "Prokura (지배인·대리권자)", "Petr Dvořák": "místopředseda dozorčí rady (감사회 부의장)"})
        self.assertTrue(w.is_top(people["Gildong Hong"]))
        self.assertFalse(w.is_top(people["Petr Dvořák"]))

    def test_pair_rows_compare_statutory_members_only(self):
        pages = {"s": {"id": "s", "label": "가상 이사회 화면", "pair": "g"}, "g": {"id": "g", "label": "가상 등기", "registry": "cz-ares"}}
        people, _ = w.ares_people(self.BODY, "2026-12-11")
        out = [{"id": "s", "status": "ok", "people": {"Gil Dong Hong": "Chairman of the Board of Directors", "Minsu Park": "Member of the Board of Directors"}},
               {"id": "g", "status": "ok", "people": people}]
        [row] = w.pair_rows(pages, out)
        self.assertEqual((row["registryCount"], row["onSite"], row["registryOnly"], row["siteTopOnly"]), (2, 2, [], []))   # 지배인·감사회는 세지 않음


# 12-11: 폴란드 법원 등기(KRS 공개 API 전체 발췌) — 12-11 탐침(#1613)으로 확인한 꼴, 이름은 API처럼 가린 가상 값
def krs_member(first, sur, funcs, intro, gone=None):
    def rec(v, wprow, wykr):
        return {**v, "nrWpisuWprow": str(wprow), **({"nrWpisuWykr": str(wykr)} if wykr else {})}
    return {"nazwisko": [rec({"nazwisko": {"nazwiskoICzlon": sur}}, intro, gone)], "imiona": [rec({"imiona": {"imie": first}}, intro, gone)],
            "identyfikator": [rec({"pesel": "7*********1", "dataUrodzenia": "1970-01-01"}, intro, gone)],
            "funkcjaWOrganie": [rec({"funkcjaWOrganie": f}, a, b) for f, a, b in funcs]}


def krs_body(wpis, members, as_of="01.12.2026"):
    return {"odpis": {"rodzaj": "Pełny", "naglowekP": {"numerKRS": "0000123456", "stanZDnia": as_of,
                                                         "wpis": [{"numerWpisu": n, "dataWpisu": d} for n, d in wpis]},
                      "dane": {"dzial2": {"reprezentacja": [{"nazwaOrganu": [{"nazwaOrganu": "ZARZĄD", "nrWpisuWprow": "1"}], "sklad": members}]}}}}


KRS_BEFORE = krs_body([(1, "16.06.2011"), (40, "27.12.2023")],
                      [krs_member("G******", "H***", [("CZŁONEK ZARZĄDU", 40, None)], 40),
                       krs_member("C******", "K**", [("PREZES ZARZĄDU", 1, None)], 1)])
KRS_AFTER = krs_body([(1, "16.06.2011"), (40, "27.12.2023"), (75, "05.12.2026")],
                     [krs_member("G******", "H***", [("CZŁONEK ZARZĄDU", 40, 75), ("PREZES ZARZĄDU", 75, None)], 40),
                      krs_member("C******", "K**", [("PREZES ZARZĄDU", 1, 75)], 1, gone=75),
                      krs_member("M****", "P***", [("CZŁONEK ZARZĄDU", 75, None)], 75)])
PL_PAGE = {"id": "plant-pl-register", "company": "HL만도", "label": "가상 폴란드 법인 법원 등기 법정 기관", "registry": "pl-krs", "ico": "0000123456",
           "url": "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/0000123456?rejestr=P&format=json", "press": ["HL만도 폴란드"]}


def krs_get(body, calls=None):
    def get(url, headers=None, timeout=None, **kw):
        if calls is not None:
            calls.append(url)
        if url.endswith("/robots.txt"):
            return R(404, "")
        if url.startswith("https://api-krs.ms.gov.pl/api/krs/OdpisPelny/0000123456"):
            return R(200, "", data=body)
        raise AssertionError(url)
    return get


class PolishKrs(unittest.TestCase):
    def test_masked_members_keyed_by_entry_with_entry_dates(self):
        people, dated, ended, diag = w.krs_people(KRS_AFTER, "2026-12-11")
        self.assertEqual(people, {"G****** H*** (등기 기록 40번)": "PREZES ZARZĄDU (대표이사)", "M**** P*** (등기 기록 75번)": "CZŁONEK ZARZĄDU (이사)"})
        self.assertEqual(dated, {"G****** H*** (등기 기록 40번)": {"date": "2023-12-27", "end": "2023-12-27"},
                                 "M**** P*** (등기 기록 75번)": {"date": "2026-12-05", "end": "2026-12-05"}})
        self.assertEqual(ended, {"C****** K** (등기 기록 1번)": "2026-12-05"})
        self.assertEqual(diag, {"lastEntry": 75, "lastEntryDate": "2026-12-05", "asOf": "2026-12-01"})
        self.assertTrue(w.is_top(people["G****** H*** (등기 기록 40번)"]))
        self.assertFalse(w.is_top("WICEPREZES ZARZĄDU (이사회 부의장)"))

    def test_change_of_president_events(self):
        calls = []
        first = w.run([PL_PAGE], now=NOW - dt.timedelta(days=30), get=krs_get(KRS_BEFORE, calls), sleep=lambda s: None)
        self.assertFalse(first["events"])                                                      # 첫 확인은 기준선(옛 기록)
        self.assertTrue(any("OdpisPelny/0000123456?rejestr=P&format=json" in u for u in calls))
        doc = w.run([PL_PAGE], now=NOW, previous=first, get=krs_get(KRS_AFTER), sleep=lambda s: None)
        new = {(e["kind"], e["name"]): e for e in doc["events"]}
        ch = new[("changed", "G****** H*** (등기 기록 40번)")]
        self.assertEqual((ch["tier"], ch["registry"], ch["masked"]), ("A", "pl-krs", True))
        gone = new[("removed", "C****** K** (등기 기록 1번)")]
        self.assertEqual((gone["tier"], gone["ended"]), ("A", "2026-12-05"))                   # 대표이사 빠짐, 최근 기록
        self.assertIn("가상 폴란드 법인 법원 등기 법정 기관에 새 이름: M**** P*** (등기 기록 75번) — 「CZŁONEK ZARZĄDU (이사)」 · 등기 기록일 2026-12-05",
                      new[("added", "M**** P*** (등기 기록 75번)")]["text"])
        line = w.page_line(doc["pages"][0])
        self.assertIn("등기 pl-krs 구성원 2 · 마지막 등기 기록 75번 2026-12-05 · API 기준일 2026-12-01", line)
        self.assertNotIn("*", line)                                                            # 공개 로그엔 가린 이름도 안 찍는다


# 12-17: 폴란드 법원 등기 일일 변경 목록(Biuletyn) — 그날 기록이 오른 법인 번호(앞 0 없는 숫자 글) 목록. 가상 번호
def bull_get(body, bulletins, calls=None, fail=()):
    def get(url, headers=None, timeout=None, **kw):
        if calls is not None:
            calls.append(url)
        if url.endswith("/robots.txt"):
            return R(404, "")
        if url.startswith("https://api-krs.ms.gov.pl/api/krs/OdpisPelny/0000123456"):
            return R(200, "", data=body)
        if url.startswith("https://api-krs.ms.gov.pl/api/krs/Biuletyn/"):
            day = url.rsplit("/", 1)[1]
            if day in fail:
                return R(503, "")
            return R(200, "", data=bulletins.get(day, ["1", "99", "1234567"]))
        raise AssertionError(url)
    return get


class KrsBulletin(unittest.TestCase):
    def test_entry_signal_before_extract_catches_up_then_resolved(self):
        calls = []
        bulletins = {"2026-12-05": ["777", "123456", "123456"]}
        # NOW = 12-10 07:20 KST = 바르샤바 12-09 23:20 → 어제 12-08까지 7일
        first = w.run([PL_PAGE], now=NOW, get=bull_get(KRS_BEFORE, bulletins, calls), sleep=lambda s: None)
        read = [u.rsplit("/", 1)[1] for u in calls if "/Biuletyn/" in u]
        self.assertEqual(read, [f"2026-12-0{d}" for d in range(2, 9)])
        [e] = [x for x in first["events"] if x["kind"] == "entry"]
        self.assertEqual((e["tier"], e["day"], e["count"], e["press"], e["url"]),
                         ("B", "2026-12-05", 2, [], "https://api-krs.ms.gov.pl/api/krs/Biuletyn/2026-12-05"))
        self.assertIn("일일 변경 목록에 2026-12-05 등기 기록 2건이 올라옴", e["text"])
        self.assertIn("기준일 2026-12-01까지라 이 기록이 아직 안 보임(발췌의 마지막 기록 40번 2023-12-27)", e["text"])
        self.assertEqual(first["krsBulletin"]["through"], "2026-12-08")
        self.assertEqual(first["status"], "complete")
        self.assertIn({"source": w.BULLETIN_SOURCE, "status": "ok", "returned": 7}, first["checks"])
        self.assertIn("폴란드 등기 일일 목록 ok(읽은 날 12-02, 12-03, 12-04, 12-05, 12-06, 12-07, 12-08) 감시 법인 새 기록 1건", w.summary(first))
        self.assertNotIn("123456", w.summary(first))
        # 다음 날: 직전 마지막 날(12-08)을 한 번 더 + 12-09만
        calls2 = []
        bulletins["2026-12-09"] = ["123456"]
        second = w.run([PL_PAGE], now=NOW + dt.timedelta(days=1), previous=first, get=bull_get(KRS_BEFORE, bulletins, calls2), sleep=lambda s: None)
        self.assertEqual([u.rsplit("/", 1)[1] for u in calls2 if "/Biuletyn/" in u], ["2026-12-08", "2026-12-09"])
        self.assertEqual(sorted(x["day"] for x in second["events"] if x["kind"] == "entry"), ["2026-12-05", "2026-12-09"])
        # 발췌가 따라잡음(기준일 12-10, 기록 75번 12-05에 대표 바뀜) — 12-05 신호는 그날 사람 변화, 12-09 신호는 발췌에 그날 기록 없음
        after = dict(KRS_AFTER, odpis=dict(KRS_AFTER["odpis"], naglowekP=dict(KRS_AFTER["odpis"]["naglowekP"], stanZDnia="10.12.2026")))
        third = w.run([PL_PAGE], now=NOW + dt.timedelta(days=1, hours=9), previous=second, get=bull_get(after, bulletins), sleep=lambda s: None)
        by = {x["day"]: x for x in third["events"] if x["kind"] == "entry"}
        self.assertEqual(by["2026-12-05"]["resolved"]["people"], "exact")
        self.assertIn("그날 기록으로 이사회·감사회·지배인 변화가 잡힘", by["2026-12-05"]["text"])
        self.assertEqual(by["2026-12-05"]["tier"], "B")
        self.assertIn("같은 법인에서 직함 바뀜이 잡힘", by["2026-12-09"]["text"])     # 직함 바뀜은 어느 기록인지 모른다
        self.assertTrue(any(x["kind"] == "removed" for x in third["events"]))

    def test_entry_without_people_change_drops_to_reference(self):
        bulletins = {"2026-12-05": ["123456"]}
        first = w.run([PL_PAGE], now=NOW, get=bull_get(KRS_BEFORE, bulletins), sleep=lambda s: None)
        # 발췌 기준일이 지나고 마지막 기록이 그날(12-05)인데 구성원은 그대로 — 재무제표 제출 같은 다른 기록
        same = krs_body([(1, "16.06.2011"), (40, "27.12.2023"), (41, "05.12.2026")],
                        KRS_BEFORE["odpis"]["dane"]["dzial2"]["reprezentacja"][0]["sklad"], as_of="09.12.2026")
        doc = w.run([PL_PAGE], now=NOW + dt.timedelta(hours=9), previous=first, get=bull_get(same, bulletins), sleep=lambda s: None)
        [e] = [x for x in doc["events"] if x["kind"] == "entry"]
        self.assertEqual((e["tier"], e["resolved"]["people"], e["resolved"]["lastEntry"]), ("C", None, 41))
        self.assertIn("이사회·감사회·지배인 변화 없음 — 다른 기록(재무제표 제출·주소·자본 등)", e["text"])
        again = w.run([PL_PAGE], now=NOW + dt.timedelta(hours=18), previous=doc, get=bull_get(same, bulletins), sleep=lambda s: None)
        [e2] = [x for x in again["events"] if x["kind"] == "entry"]
        self.assertEqual(e2["text"].count("발췌 갱신"), 1)                     # 한 번만 붙인다

    def test_failed_day_keeps_position_and_marks_partial(self):
        calls, waits = [], []
        doc = w.run([PL_PAGE], now=NOW, get=bull_get(KRS_BEFORE, {}, calls, fail=("2026-12-06",)), sleep=waits.append)
        c = next(x for x in doc["checks"] if x["source"] == w.BULLETIN_SOURCE)
        self.assertEqual((c["status"], c["returned"], c["error"]), ("partial", 4, "2026-12-06 HTTP 503"))
        self.assertEqual(doc["krsBulletin"]["through"], "2026-12-05")
        self.assertEqual(doc["status"], "partial")
        self.assertIn(w.REGISTRY_RETRY_PAUSE, waits)                            # 일시 오류는 한 번 쉬고 다시
        nxt = []
        w.run([PL_PAGE], now=NOW + dt.timedelta(hours=9), previous=doc, get=bull_get(KRS_BEFORE, {}, nxt), sleep=lambda s: None)
        self.assertEqual([u.rsplit("/", 1)[1] for u in nxt if "/Biuletyn/" in u][0], "2026-12-05")
        self.assertIsNone(w.krs_bulletin([FEED_PAGE], [], [], None, now=NOW, stamp="x", get=None, sleep=None)[0])   # 폴란드 법인 없으면 안 읽음

    def test_robots_block_or_unknown_skips_the_list(self):
        base = bull_get(KRS_BEFORE, {"2026-12-05": ["123456"]})
        for robots, err in ((R(200, "User-agent: *\nDisallow: /api/krs/Biuletyn/\n"), "robots.txt가 막음 — 읽지 않음"), (R(503, ""), "robots.txt HTTP 503")):
            calls = []

            def get(url, headers=None, timeout=None, robots=robots, calls=calls, **kw):
                calls.append(url)
                return robots if url.endswith("/robots.txt") else base(url, headers=headers, timeout=timeout)
            st, new, c = w.krs_bulletin([PL_PAGE], [], [], {"through": "2026-12-04"}, now=NOW, stamp="s", get=get, sleep=lambda s: None)
            self.assertEqual((new, c["status"], c["error"], st["through"]), ([], "failed", err, "2026-12-04"))
            self.assertFalse([u for u in calls if "/Biuletyn/" in u])

    def test_registry_429_skips_the_list_and_is_not_asked_again_12_17(self):
        # 법인 발췌(OdpisPelny)가 429를 주면 같은 등기의 일일 목록도 이번 실행에서 읽지 않는다
        calls, waits = [], []
        base = bull_get(KRS_BEFORE, {"2026-12-05": ["123456"]})

        def get(url, headers=None, timeout=None, **kw):
            calls.append(url)
            return R(429, "") if "/OdpisPelny/" in url else base(url, headers=headers, timeout=timeout)
        doc = w.run([PL_PAGE], now=NOW, previous={"krsBulletin": {"through": "2026-12-04"}}, get=get, sleep=waits.append)
        c = next(x for x in doc["checks"] if x["source"] == w.BULLETIN_SOURCE)
        self.assertEqual(c["status"], "failed")
        self.assertIn("호출 제한(HTTP 429)", c["error"])
        self.assertEqual(doc["krsBulletin"]["through"], "2026-12-04")
        self.assertFalse([u for u in calls if "/Biuletyn/" in u])
        self.assertEqual(sum(1 for u in calls if "/OdpisPelny/" in u), 1)              # 429는 다시 묻지 않는다
        self.assertNotIn(w.REGISTRY_RETRY_PAUSE, waits)
        # 일일 목록 자체가 429면 그날에서 멈추고 다시 묻지 않는다
        calls2 = []

        def get2(url, headers=None, timeout=None, **kw):
            calls2.append(url)
            return R(429, "") if "/Biuletyn/" in url else base(url, headers=headers, timeout=timeout)
        st, new, c2 = w.krs_bulletin([PL_PAGE], [], [], {"through": "2026-12-04"}, now=NOW, stamp="s", get=get2, sleep=lambda s: None)
        self.assertEqual((c2["status"], c2["error"]), ("failed", "2026-12-04 HTTP 429"))
        self.assertEqual(sum(1 for u in calls2 if "/Biuletyn/" in u), 1)


# 12-11: 본사 뉴스룸 공식 RSS — 한국 언급 + 인사 낱말만(가상 보도자료 제목·가상 이름)
FEED_PAGE = {"id": "hq-feed", "company": "BMW코리아", "label": "가상 본사 프레스클럽", "feed": "rss", "url": "https://ex.example.com/pressclub/rss.html",
             "press": ["BMW코리아", "BMW그룹코리아"]}


def rss(*items):
    body = "".join(f"<item><title>{t}</title><link>https://ex.example.com/a/{i}</link><guid isPermaLink='false'>T{i}</guid>"
                   f"<pubDate>{d}</pubDate><description>{desc}</description></item>" for i, (t, d, desc) in enumerate(items))
    return f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'


FEED_ITEMS = [("Group appoints new head of its Korea business", "Wed, 09 Dec 2026 10:00:00 +0100", "Gildong Hong will lead the Korean sales company."),
              ("New showroom opens in Seoul", "Tue, 08 Dec 2026 10:00:00 +0100", "A new showroom."),
              ("Changes in the Board of Management", "Mon, 07 Dec 2026 10:00:00 +0100", "Minsu Park is appointed to the Board."),
              ("Korea unit president named", "Thu, 01 Oct 2026 10:00:00 +0200", "An older release.")]


def feed_get(xml, status=200):
    def get(url, headers=None, timeout=None, **kw):
        if url.endswith("/robots.txt"):
            return R(404, "")
        if url == FEED_PAGE["url"]:
            r = R(status, xml)
            r.content = xml.encode("utf-8")
            return r
        raise AssertionError(url)
    return get


class HqFeeds(unittest.TestCase):
    def test_first_run_raises_recent_korea_personnel_only_then_only_new(self):
        first = w.run([FEED_PAGE], now=NOW, get=feed_get(rss(*FEED_ITEMS)), sleep=nosleep)
        [ev] = first["events"]                                     # 14일 안 + 한국 언급 + 인사 낱말(10-01 보도자료는 기준선)
        self.assertEqual((ev["kind"], ev["tier"], ev["published"], ev["url"]), ("release", "B", "2026-12-09", "https://ex.example.com/a/0"))
        self.assertEqual(ev["text"], "가상 본사 프레스클럽 보도자료(2026-12-09): 「Group appoints new head of its Korea business」 — 한국 언급·인사 낱말(appoints, new head)")
        page = first["pages"][0]
        self.assertEqual((page["status"], page["diag"]["items"], page["diag"]["matched"], page["diag"]["new"]), ("ok", 4, 2, 1))
        more = FEED_ITEMS + [("New CEO named for the Korean importer", "Thu, 10 Dec 2026 09:00:00 +0100", "")]
        second = w.run([FEED_PAGE], now=NOW + dt.timedelta(hours=10), previous=first, get=feed_get(rss(*more)), sleep=nosleep)
        new = [e for e in second["events"] if e["detectedAt"] == second["generatedAt"]]
        self.assertEqual([e["name"] for e in new], ["New CEO named for the Korean importer"])
        self.assertEqual(len(second["events"]), 2)
        line = w.page_line(second["pages"][0])
        self.assertIn("hq-feed ok · 보도자료 5(최근 2026-12-10) · 한국·인사 3 · 새로 올림 1", line)
        for word in ("appoints", "Korea", "Gildong", "CEO"):
            self.assertNotIn(word, line)                             # 공개 로그엔 보도자료 제목·이름 없음

    def test_html_instead_of_rss_is_unconfirmed_and_keeps_seen(self):
        first = w.run([FEED_PAGE], now=NOW, get=feed_get(rss(*FEED_ITEMS)), sleep=nosleep)
        doc = w.run([FEED_PAGE], now=NOW + dt.timedelta(hours=10), previous=first, get=feed_get(page("<p>PressClub</p>")), sleep=nosleep)
        p = doc["pages"][0]
        self.assertEqual((p["status"], p["error"]), ("failed", "RSS 아님(HTML 등) — 미확인"))
        self.assertEqual(len(p["seen"]), 4)
        self.assertEqual(doc["status"], "failed")


# 12-11: 본사 뉴스룸 사이트맵(BMW 새 뉴스룸 꼴 — robots Crawl-delay 5, urlset) — 가상 주소·가상 보도자료
SM_PAGE = {"id": "hq-sitemap", "company": "BMW코리아", "label": "가상 본사 뉴스룸", "feed": "sitemap", "url": "https://news.example.com/global",
           "sitemap": "https://news.example.com/global/sitemap.xml", "prefix": "/global/", "press": ["BMW코리아"]}


def sitemap(*urls):
    body = "".join(f"<url><loc>https://news.example.com{u}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>" for u, d in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>'


ARTICLES = {
    "/global/regional-leadership/": "<html><head><meta property='og:title' content='New heads for two sales regions'></head><body><p>Gildong Hong, "
                                    "currently head of the Korean sales company, is appointed head of the region Asia Pacific as of 1 February.</p></body></html>",
    "/global/award/": "<html><head><title>Car named World Car of the Year</title></head><body><p>The model was named best car. Sales in Korea grew.</p></body></html>",
    "/apac/ko-ko/ceo/": "<html><head><title>신임 대표이사 선임</title></head><body><p>BMW 그룹 코리아는 홍길동 부사장을 신임 대표이사로 선임했다고 밝혔다.</p></body></html>",
}


def sm_get(xml, robots="User-agent: *\nCrawl-delay: 5\nDisallow: /*?q=\n", articles=ARTICLES, calls=None):
    def get(url, headers=None, timeout=None, **kw):
        if calls is not None:
            calls.append(url)
        if url == "https://news.example.com/robots.txt":
            return R(200, robots)
        if url == SM_PAGE["sitemap"]:
            r = R(200, xml)
            r.content = xml.encode("utf-8")
            return r
        path = url.replace("https://news.example.com", "")
        if path in articles:
            return R(200, articles[path])
        return R(404, "")
    return get


class HqSitemap(unittest.TestCase):
    def test_sitemap_urls_keep_prefix_articles_only(self):
        xml = sitemap(("/global/", None), ("/global/a/", "2026-12-09"), ("/global/media-library/x/", "2026-12-09"), ("/apac/b/", "2026-12-09"))
        self.assertEqual(w.sitemap_urls(xml, "/global/"), [("https://news.example.com/global/a/", "2026-12-09")])
        self.assertIsNone(w.sitemap_urls("<sitemapindex xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'/>", "/global/"))
        self.assertIsNone(w.sitemap_urls(page("<p>x</p>"), "/global/"))

    def test_new_recent_articles_with_korea_near_personnel_words_only(self):
        xml = sitemap(("/global/regional-leadership/", "2026-12-09"), ("/global/award/", "2026-12-08"), ("/global/old-news/", "2026-10-01"))
        calls, waits = [], []
        doc = w.run([SM_PAGE], now=NOW, get=sm_get(xml, calls=calls), sleep=waits.append)
        [ev] = doc["events"]
        self.assertEqual((ev["kind"], ev["tier"], ev["published"], ev["url"]), ("release", "B", "2026-12-09", "https://news.example.com/global/regional-leadership/"))
        self.assertIn("가상 본사 뉴스룸 보도자료(2026-12-09): 「New heads for two sales regions」 — 인사 낱말 'appointed' 둘레에 한국 언급:", ev["text"])
        self.assertFalse(any("old-news" in u for u in calls))                   # 14일보다 오래된 주소는 열지 않는다
        self.assertIn(5, waits)                                                  # robots Crawl-delay 5초를 지킨다
        p = doc["pages"][0]
        self.assertEqual((p["status"], p["diag"]["read"], p["diag"]["matched"], p["diag"]["pending"]), ("ok", 2, 1, 0))
        again = w.run([SM_PAGE], now=NOW + dt.timedelta(hours=10), previous=doc, get=sm_get(xml), sleep=nosleep)
        self.assertEqual(len(again["events"]), 1)                                # 본 주소는 다시 안 연다
        line = w.page_line(again["pages"][0])
        self.assertIn("hq-sitemap ok · 보도자료 3(최근 2026-12-09) · 이번에 연 화면 0(남은 0·실패 0) · 한국·인사 0 · 새로 올림 0", line)
        self.assertNotIn("regional", line)

    def test_korean_release_and_budget_leaves_rest_for_next_run(self):
        urls = [(f"/apac/en/n{i}/", "2026-12-09") for i in range(w.ARTICLE_MAX + 1)] + [("/apac/ko-ko/ceo/", "2026-12-10")]
        page_ = {**SM_PAGE, "sitemap": SM_PAGE["sitemap"], "prefix": "/"}
        arts = {**ARTICLES, **{f"/apac/en/n{i}/": "<html><title>Model launch</title><body><p>Launch event.</p></body></html>" for i in range(w.ARTICLE_MAX + 1)}}
        doc = w.run([page_], now=NOW, get=sm_get(sitemap(*urls), articles=arts), sleep=nosleep)
        [ev] = doc["events"]                                                     # 새것(12-10)부터 읽는다 — 한국어 대표 선임
        self.assertIn("「신임 대표이사 선임」", ev["text"])
        self.assertEqual((doc["pages"][0]["diag"]["read"], doc["pages"][0]["diag"]["pending"]), (w.ARTICLE_MAX, 2))
        nxt = w.run([page_], now=NOW + dt.timedelta(hours=10), previous=doc, get=sm_get(sitemap(*urls), articles=arts), sleep=nosleep)
        self.assertEqual(nxt["pages"][0]["diag"]["read"], 2)                      # 남은 2개는 다음 실행에


class HqSitemapFailures(unittest.TestCase):
    def test_unreadable_articles_are_partial_and_retried(self):
        xml = sitemap(("/global/gone/", "2026-12-09"), ("/global/regional-leadership/", "2026-12-09"))
        doc = w.run([SM_PAGE], now=NOW, get=sm_get(xml), sleep=nosleep)
        p = doc["pages"][0]
        self.assertEqual((p["status"], p["note"], p["diag"]["failedReads"]), ("partial", "보도자료 화면 1개 못 읽음 — 다음 실행에 다시(미확인)", 1))
        self.assertNotIn("https://news.example.com/global/gone/", p["seen"])     # 못 읽은 주소는 다음 실행에 다시
        self.assertEqual(len(doc["events"]), 1)

    def test_robots_blocking_sitemap_is_unconfirmed(self):
        doc = w.run([SM_PAGE], now=NOW, get=sm_get(sitemap(), robots="User-agent: *\nDisallow: /global/sitemap.xml\n"), sleep=nosleep)
        self.assertEqual((doc["pages"][0]["status"], doc["pages"][0]["error"]), ("failed", "robots.txt가 사이트맵을 막음 — 읽지 않음"))


    def test_registry_transient_error_retried_once_within_a_run_budget(self):
        # 12-11 10:59 UTC: 슬로바키아 RPO 503·ReadTimeout으로 법인 3곳이 한꺼번에 '일부 실패'(앞뒤 실행은 정상) — 한 번만 잠시 쉬고 다시 묻는다
        ok = reg_get()
        state = {"n": 0}
        pauses = []

        def flaky(url, **kw):
            if "/rpo/v1/search" in url and state["n"] == 0:
                state["n"] += 1
                return R(503, "")
            return ok(url, **kw)
        doc = w.run(REG_PAGES, now=NOW, get=flaky, sleep=pauses.append)
        pages = {p["id"]: p for p in doc["pages"]}
        self.assertEqual(pages["plant-sk-register"]["status"], "ok")
        self.assertIn(w.REGISTRY_RETRY_PAUSE, pauses)
        # 404 같은 영구 오류는 다시 묻지 않는다
        calls = []

        def gone(url, **kw):
            if "/rpo/v1/search" in url:
                calls.append(url)
                return R(404, "")
            return ok(url, **kw)
        doc = w.run(REG_PAGES, now=NOW, get=gone, sleep=lambda s: None)
        self.assertEqual(len(calls), 1)
        self.assertIn("HTTP 404", {p["id"]: p for p in doc["pages"]}["plant-sk-register"]["error"])
        # 등기가 계속 멈춘 날: 실행 전체에서 REGISTRY_RETRIES번까지만 다시 묻는다(작업 시간 10분)
        many = [{**REG_PAGES[1], "id": f"sk-{i}", "ico": str(i)} for i in range(5)]
        calls = []

        def down(url, **kw):
            if "statistics.sk" in url and not url.endswith("/robots.txt"):
                calls.append(url)
                raise TimeoutError("read timed out")
            return ok(url, **kw)
        doc = w.run(many, now=NOW, get=down, sleep=lambda s: None)
        self.assertEqual(len(calls), len(many) + w.REGISTRY_RETRIES)
        self.assertTrue(all(p["status"] == "failed" and "TimeoutError" in p["error"] for p in doc["pages"]))


SITE = {"id": "plant-site", "company": "현대차", "label": "가상 체코 공장 경영진", "url": "https://ex.example.com/about/leadership/", "pair": "plant-cz-register"}
CZ_ONLY = [REG_PAGES[0]]


def site_page(*cards):
    return page("".join(f"<div><h3>{n}</h3><p>{t}</p></div>" for n, t in cards))


def both_get(html, ares):
    reg = reg_get(ares=ares)
    web = fake(site(html))

    def get(url, **kw):
        return reg(url, **kw) if ("ares.gov.cz" in url or "statistics.sk" in url) else web(url, **{k: v for k, v in kw.items() if k != "allow_redirects"})
    return get


def ares_with(*members):
    return {"icoId": "12345678", "zaznamy": [{"primarniZaznam": True, "statutarniOrgany": [{"nazevOrganu": "Statutární orgán", "clenoveOrganu": [
        {"datumZapisu": reg, "clenstvi": {"funkce": {"nazev": "jednatel", "vznikFunkce": start}}, "fyzickaOsoba": {"jmeno": g, "prijmeni": f}}
        for g, f, start, reg in members]}]}]}


class Pairs(unittest.TestCase):
    def test_same_person_across_sources(self):
        self.assertTrue(w.same_person("Gildong Hong", "Gil Dong Hong"))           # 띄어쓰기
        self.assertTrue(w.same_person("Hong Gil-dong", "Gildong Hong"))           # 성·이름 순서, 붙임표
        self.assertTrue(w.same_person("Ing. Jan Novák", "Jan Petr Novak"))        # 학위·악센트·가운데 이름
        self.assertFalse(w.same_person("Kim Min Hoon", "Kim Jae Hoon"))           # 성·끝 낱말만 같은 다른 사람
        self.assertFalse(w.same_person("Jan Novák", "Petr Novák"))

    def test_one_sided_change_is_marked_and_follows_the_other_side(self):
        pages = [SITE] + CZ_ONLY
        html1 = site_page(("Gildong Hong", "President"), ("Jane Roe", "Head of Finance Division"))
        a1 = ares_with(("GIL DONG", "HONG", "2023-01-01", "2023-01-20"))
        first = w.run(pages, now=NOW, get=both_get(html1, a1), sleep=nosleep)
        self.assertEqual(first["pairs"], [{"site": "plant-site", "registry": "plant-cz-register", "company": "현대차", "siteLabel": "가상 체코 공장 경영진",
                                           "registryLabel": "가상 체코 공장 상업 등기 법정 기관", "status": "ok", "registryCount": 1, "onSite": 1,
                                           "registryOnly": [], "siteTopOnly": []}])
        # 둘째: 등기에만 새 등기 이사(회사 화면 그대로) → 한쪽만 바뀜(missing)
        a2 = ares_with(("GIL DONG", "HONG", "2023-01-01", "2023-01-20"), ("MINSU", "PARK", "2026-12-09", "2026-12-10"))
        second = w.run(pages, now=NOW + dt.timedelta(days=1), previous=first, get=both_get(html1, a2), sleep=nosleep)
        [ev] = [e for e in second["events"] if e["detectedAt"] == second["generatedAt"]]
        self.assertEqual((ev["kind"], ev["name"], ev["pair"]["state"], ev["pair"]["first"], ev["pair"]["id"]), ("added", "Minsu Park", "missing", "missing", "plant-site"))
        self.assertEqual(second["pairs"][0]["registryOnly"], ["Minsu Park"])
        self.assertIn("한쪽만 바뀐 변화 1", w.summary(second))
        # 셋째: 회사 화면이 따라옴(대표 교체 — 이름 표기 다름) → 등기 이벤트는 has(처음 missing), 화면 대표급 변화는 짝에도 있음·빠진 사람은 짝엔 아직 남음
        html3 = site_page(("Min Su Park", "President"), ("Jane Roe", "Head of Finance Division"), ("Pat Moss", "Head of Quality Division"))
        third = w.run(pages, now=NOW + dt.timedelta(days=2), previous=second, get=both_get(html3, a2), sleep=nosleep)
        evs = {(e["pageId"], e["kind"], e["name"]): e for e in third["events"]}
        reg_ev = evs[("plant-cz-register", "added", "Minsu Park")]
        self.assertEqual((reg_ev["pair"]["state"], reg_ev["pair"]["first"]), ("has", "missing"))
        self.assertEqual(evs[("plant-site", "added", "Min Su Park")]["pair"]["state"], "has")
        self.assertEqual(evs[("plant-site", "removed", "Gildong Hong")]["pair"]["state"], "still")      # 등기엔 아직 있음
        self.assertNotIn("pair", evs[("plant-site", "added", "Pat Moss")])                              # 대표급 아닌 화면 변화는 짝 비교 안 함(등기엔 법정 기관만)
        self.assertEqual(third["pairs"][0]["siteTopOnly"], [])
        self.assertEqual(third["pairs"][0]["registryOnly"], ["Gil Dong Hong"])      # 등기 표기 그대로

    def test_pair_with_failed_side_is_unknown_not_missing(self):
        pages = [SITE] + CZ_ONLY
        html = site_page(("Gildong Hong", "President"))
        first = w.run(pages, now=NOW, get=both_get(html, ares_with(("GIL DONG", "HONG", "2023-01-01", "2023-01-20"))), sleep=nosleep)
        first["pages"] = [p for p in first["pages"] if p["id"] != "plant-site"]       # 화면 쪽 직전 상태 없음
        html2 = site_page(("Minsu Park", "President"))

        def broken_site(url, **kw):
            if "ex.example.com" in url and not url.endswith("robots.txt"):
                return R(503, "")
            return both_get(html2, ares_with(("MINSU", "PARK", "2026-12-09", "2026-12-10")))(url, **kw)
        doc = w.run(pages, now=NOW + dt.timedelta(days=1), previous=first, get=broken_site, sleep=nosleep)
        reg_events = [e for e in doc["events"] if e["pageId"] == "plant-cz-register"]
        self.assertTrue(reg_events)
        self.assertTrue(all(e["pair"]["state"] == "unknown" for e in reg_events))
        self.assertEqual(doc["pairs"][0]["status"], "미확인(한쪽 명단 없음)")


class HqSitemapOwnAndUndated(unittest.TestCase):
    """12-17: 출입처 자사 해외 법인 뉴스룸(한국 언급 조건 끔) · 날짜 없는 사이트맵(주소 지문 기준선) · 큰 사이트맵 · 실패 때 기억 잇기."""
    OWN = {**SM_PAGE, "id": "own-news", "company": "현대차", "label": "가상 자사 유럽 법인 뉴스룸", "korea": False, "press": ["현대차"]}
    UND = {**SM_PAGE, "id": "und-news", "company": "르노코리아", "label": "가상 날짜 없는 뉴스룸", "undated": True, "prefix": "/global/",
           "press": ["르노코리아"]}
    ARTS = {**ARTICLES,
            "/global/europe-coo/": "<html><head><meta property='og:title' content='Europe arm names new COO'></head><body><p>The company "
                                   "has appointed Gildong Hong as Chief Operating Officer, effective 1 January.</p></body></html>",
            "/global/launch/": "<html><title>New SUV launch</title><body><p>The new SUV arrives in Europe.</p></body></html>"}

    def test_own_subsidiary_newsroom_needs_no_korea_mention(self):
        xml = sitemap(("/global/europe-coo/", "2026-12-09"), ("/global/launch/", "2026-12-09"))
        doc = w.run([self.OWN], now=NOW, get=sm_get(xml, articles=self.ARTS), sleep=nosleep)
        [ev] = doc["events"]
        self.assertIn("「Europe arm names new COO」 — 인사 낱말 'appointed' 대목(출입처 자사 법인 뉴스룸):", ev["text"])
        self.assertEqual((ev["tier"], ev["company"]), ("B", "현대차"))
        # 같은 글이라도 한국 언급 조건이 켜진 본사 뉴스룸이면 올리지 않는다
        other = w.run([{**self.OWN, "korea": True}], now=NOW, get=sm_get(xml, articles=self.ARTS), sleep=nosleep)
        self.assertEqual(other["events"], [])

    def test_undated_sitemap_first_run_is_baseline_then_only_new_addresses(self):
        xml = sitemap(("/global/launch/", None), ("/global/europe-coo/", None))
        calls = []
        doc = w.run([self.UND], now=NOW, get=sm_get(xml, articles=self.ARTS, calls=calls), sleep=nosleep)
        p = doc["pages"][0]
        self.assertEqual((p["status"], p["diag"]["baseline"], p["diag"]["read"], doc["events"]), ("ok", 2, 0, []))
        self.assertFalse(any("/global/launch/" in c or "europe-coo" in c for c in calls))      # 기준선은 글을 열지 않는다
        self.assertEqual(len(p["known"]), 2)
        self.assertIn("날짜 없는 사이트맵 기준선 2개(이번엔 안 엶)", w.page_line(p))
        self.assertNotIn("europe", w.page_line(p))
        # 다음 실행: 새 주소(대표 선임 — 한국어 글)만 연다
        xml2 = sitemap(("/apac/ko-ko/ceo/", None), ("/global/launch/", None), ("/global/europe-coo/", None))
        page2 = {**self.UND, "prefix": "/"}
        calls2 = []
        nxt = w.run([page2], now=NOW + dt.timedelta(hours=10), previous=doc, get=sm_get(xml2, articles=self.ARTS, calls=calls2), sleep=nosleep)
        [ev] = nxt["events"]
        self.assertIn("보도자료(날짜 없음 — 처음 본 주소): 「신임 대표이사 선임」", ev["text"])
        self.assertIsNone(ev["published"])
        self.assertEqual([c for c in calls2 if "news.example.com/" in c and "robots" not in c and "sitemap" not in c],
                         ["https://news.example.com/apac/ko-ko/ceo/"])
        self.assertEqual(len(nxt["pages"][0]["known"]), 3)
        # 그다음 실행: 다시 안 열고, 사이트맵에서 빠진 주소는 잊는다
        xml3 = sitemap(("/apac/ko-ko/ceo/", None), ("/global/launch/", None))
        last = w.run([page2], now=NOW + dt.timedelta(hours=20), previous=nxt, get=sm_get(xml3, articles=self.ARTS), sleep=nosleep)
        self.assertEqual((last["pages"][0]["diag"]["read"], len(last["pages"][0]["known"])), (0, 2))
        self.assertEqual(len(last["events"]), 1)

    def test_undated_unreadable_new_address_is_retried(self):
        xml = sitemap(("/global/launch/", None))
        doc = w.run([self.UND], now=NOW, get=sm_get(xml, articles=self.ARTS), sleep=nosleep)
        xml2 = sitemap(("/global/launch/", None), ("/global/gone/", None))
        nxt = w.run([self.UND], now=NOW + dt.timedelta(hours=10), previous=doc, get=sm_get(xml2, articles=self.ARTS), sleep=nosleep)
        self.assertEqual((nxt["pages"][0]["status"], nxt["pages"][0]["diag"]["failedReads"]), ("partial", 1))
        self.assertNotIn(w.url_key("https://news.example.com/global/gone/"), nxt["pages"][0]["known"])   # 못 읽은 주소는 다음에 다시

    def test_failures_keep_feed_memory(self):
        xml = sitemap(("/global/launch/", None))
        doc = w.run([self.UND], now=NOW, get=sm_get(xml, articles=self.ARTS), sleep=nosleep)
        known = doc["pages"][0]["known"]

        def broken_sitemap(url, headers=None, timeout=None, **kw):
            if url.endswith("robots.txt"):
                return R(200, "User-agent: *\nAllow: /\n")
            return R(500, "")
        nxt = w.run([self.UND], now=NOW + dt.timedelta(hours=10), previous=doc, get=broken_sitemap, sleep=nosleep)
        self.assertEqual((nxt["pages"][0]["status"], nxt["pages"][0]["known"]), ("failed", known))

        def robots_down(url, headers=None, timeout=None, **kw):
            return R(503, "")
        again = w.run([self.UND], now=NOW + dt.timedelta(hours=20), previous=nxt, get=robots_down, sleep=nosleep)
        self.assertEqual((again["pages"][0]["status"], again["pages"][0]["known"]), ("failed", known))
        # 기억이 이어졌으니 다음 정상 실행은 기준선이 아니라 새 주소만 본다
        back = w.run([self.UND], now=NOW + dt.timedelta(hours=30), previous=again, get=sm_get(xml, articles=self.ARTS), sleep=nosleep)
        self.assertNotIn("baseline", back["pages"][0]["diag"])

    def test_big_sitemap_up_to_the_cap(self):
        xml = sitemap(("/global/launch/", "2026-12-09"))
        old = w.SITEMAP_MAX_BYTES
        try:
            w.SITEMAP_MAX_BYTES = len(xml) - 1
            self.assertIsNone(w.sitemap_urls(xml, "/global/"))
            w.SITEMAP_MAX_BYTES = len(xml)
            self.assertEqual(len(w.sitemap_urls(xml, "/global/")), 1)
        finally:
            w.SITEMAP_MAX_BYTES = old
        self.assertGreaterEqual(w.SITEMAP_MAX_BYTES, 18_315_056 + 1)          # 아우디 미디어센터 사이트맵(12-17 탐침 18.3MB)


class FeedRelatedBlock(unittest.TestCase):
    """12-17: 현대차 유럽 뉴스룸 「울산 EV 공장 준공」이 화면 끝 '관련 글'(Explore more) 머리의 'appointed'로 인사 보도자료가 됐다."""
    OWN = {**SM_PAGE, "id": "own-news", "company": "현대차", "label": "가상 자사 유럽 법인 뉴스룸", "korea": False, "press": ["현대차"]}
    PLANT = ("<html><head><meta property='og:title' content='Hyundai Motor Completes Ulsan EV Plant'></head><body><nav>Explore more menu</nav>"
             "<h1>Hyundai Motor Completes Ulsan EV Plant</h1><p>" + "The plant opens with a new line. " * 20 + "</p>"
             "<h2>Explore more</h2><div>06.11.2026 Press release Hyundai Motor Sweden appointed a new President</div></body></html>")
    COO = ("<html><head><meta property='og:title' content='Europe arm names new COO'></head><body><h1>Europe arm names new COO</h1>"
           "<p>The company has appointed Gildong Hong as Chief Operating Officer.</p><h2>Explore more</h2><div>Other news</div></body></html>")

    def test_related_block_is_cut_and_own_newsroom_looks_at_title_and_lead_only(self):
        title, text = w.article_text(self.PLANT)
        self.assertNotIn("appointed", text)
        self.assertIn("The plant opens", text)
        self.assertIsNone(w.korea_personnel(title, text, False))
        self.assertEqual(w.korea_personnel(*w.article_text(self.COO), False)[0], "appointed")
        deep = "<html><head><title>Plant news update for Europe</title></head><body><h1>Plant news update for Europe</h1><p>" + "x " * 600 + \
               "He was appointed earlier.</p></body></html>"
        self.assertIsNone(w.korea_personnel(*w.article_text(deep), False))           # 첫머리 밖의 지나가는 인사 낱말
        self.assertIsNotNone(w.korea_personnel("Plant news", "x " * 600 + "Korea unit head appointed.", True))   # 한국 조건 쪽은 그대로 본문 전체
        # 제목을 본문에서 못 찾고 위쪽 메뉴 글에 'Explore more'가 있어도 본문을 자르지 않는다
        menu = ("<html><head><title>Totally different og title here</title></head><body><div>Home Models Explore more Dealers " + "m " * 150 +
                "</div><p>" + "Body text about Korea. " * 30 + "The Korea unit has appointed a new head.</p><h3>Explore more</h3><p>x</p></body></html>")
        t2, x2 = w.article_text(menu)
        self.assertIn("appointed a new head", x2)

    def test_old_rule_events_are_rechecked_once_and_retracted(self):
        xml = sitemap(("/global/plant/", "2026-12-09"), ("/global/coo/", "2026-12-09"))
        arts = {"/global/plant/": self.PLANT, "/global/coo/": self.COO}
        doc = w.run([self.OWN], now=NOW, get=sm_get(xml, articles=arts), sleep=nosleep)
        self.assertEqual(len(doc["events"]), 1)                                   # 새 규칙: 공장 글은 처음부터 안 올라간다
        self.assertEqual(doc["events"][0]["rule"], w.FEED_RULE)
        # 옛 규칙으로 올라간 공장 글 항목(rule 없음)을 이전 상태에 넣어 본다
        h = hashlib.sha1(b"own-news|https://news.example.com/global/plant/").hexdigest()[:10]
        old_ev = {**doc["events"][0], "id": f"ldr:own-news:{h}", "url": "https://news.example.com/global/plant/", "name": "Ulsan"}
        old_ev.pop("rule")
        kept = {**doc["events"][0]}
        kept.pop("rule")
        prev = {**doc, "events": [old_ev, kept]}
        calls = []
        nxt = w.run([self.OWN], now=NOW + dt.timedelta(hours=10), previous=prev, get=sm_get(xml, articles=arts, calls=calls), sleep=nosleep)
        ids = [e["id"] for e in nxt["events"]]
        self.assertNotIn(old_ev["id"], ids)                                        # 잘못 올린 공장 글은 내린다
        self.assertEqual([e.get("rule") for e in nxt["events"]], [w.FEED_RULE])   # 맞는 인사 글은 남고 새 규칙 표시
        self.assertEqual(nxt["pages"][0]["diag"]["retracted"], 1)
        self.assertIn("바뀐 규칙으로 다시 보고 내림 1", w.page_line(nxt["pages"][0]))
        again = w.run([self.OWN], now=NOW + dt.timedelta(hours=20), previous=nxt, get=sm_get(xml, articles=arts), sleep=nosleep)
        self.assertNotIn("retracted", again["pages"][0]["diag"])                   # 다시 읽기는 한 번뿐

class OwnNewsroomLead(unittest.TestCase):
    """12-17: 현대차 유럽 뉴스룸 첫 인사 항목의 대목이 '제목 . 제목 Skip to main content 17.'뿐이었다 — <head> 글이 본문 앞에 붙고
    대목 창이 제목에서 시작했다. 본문은 <body>에서만, 자사 법인 뉴스룸 대목은 제목 뒤 본문 첫머리(가상 제목·가상 이름)."""
    OWN = FeedRelatedBlock.OWN
    PAGE = ("<html><head><title>Group appoints Gildong Hong as Managing Director of the Europe Technical Center</title>"
            "<meta property='og:title' content='Group appoints Gildong Hong as Managing Director of the Europe Technical Center'></head>"
            "<body><a href='#main'>Skip to main content</a><header><ul><li>Models</li><li>Related news</li></ul></header><main>"
            "<h1>Group appoints Gildong Hong as Managing Director of the Europe Technical Center</h1><p>17.12.2026</p>"
            "<p>Gildong Hong will lead the technical center from January, succeeding Minsu Park. "
            "The center develops vehicles for European customers and works with research teams in other regions.</p>"
            "<h2>Explore more</h2><div>Other news appointed</div></main></body></html>")

    def test_snippet_is_the_lead_after_the_title(self):
        title, text = w.article_text(self.PAGE)
        self.assertEqual(text.count("Group appoints Gildong Hong"), 1)               # <head>의 제목은 본문이 아니다
        word, snip = w.korea_personnel(title, text, False)
        self.assertEqual(word, "appoints")
        self.assertTrue(snip.startswith("17.12.2026 · Gildong Hong will lead the technical center from January"), snip)   # 12-20: 칸 경계는 ·
        self.assertNotIn("Explore more", snip)
        # 한국 조건 쪽은 그대로(인사 낱말 둘레 300자)
        self.assertIsNone(w.korea_personnel(title, text, True))

    def test_list_items_keep_a_boundary_12_20(self):
        # 12-20: HMETC 인사 보도자료(12-17) 대목이 요약 목록 두 줄을 'hub in Europe HMETC will'처럼 한 문장으로 붙여 보였다(가상 이름)
        page = self.PAGE.replace("<p>17.12.2026</p>", "<ul><li>E-Mail</li><li>Facebook</li></ul>"
                                 "<ul><li>Gildong Hong brings 20 years of experience to the hub in Europe</li><li>The center will speed up work</li></ul>")
        word, snip = w.korea_personnel(*w.article_text(page), False)
        self.assertTrue(snip.startswith("Gildong Hong brings 20 years of experience to the hub in Europe · The center will speed up work · "
                                        "Gildong Hong will lead"), snip)
        self.assertEqual(w.block_joins("a\x01 \x01b.\x01c\x01"), "a · b. c")          # 겹친 경계는 하나, 마침표 뒤는 빈칸, 끝 경계는 없앰
        # 글 안의 꾸밈 태그(<a>·<b>)는 경계가 아니다
        t, x = w.article_text("<html><body><h1>Some long enough title</h1><p>He <b>was</b> <a href='#'>named</a> head.</p></body></html>")
        self.assertIn("He was named head.", x)
        self.assertEqual(w.FEED_RULE, 5)                                             # 옛 항목 대목도 다시 읽어 새로 쓴다

    def test_share_buttons_at_the_lead_start_are_dropped(self):
        # 12-17 운영(FEED_RULE 3 다시 읽기): 대목이 'E-Mail Facebook Twitter LinkedIn Dr. …'로 시작했다(가상 이름)
        page = self.PAGE.replace("<p>17.12.2026</p>", "<ul><li>E-Mail</li><li>Facebook</li><li>Twitter</li><li>LinkedIn</li></ul>")
        word, snip = w.korea_personnel(*w.article_text(page), False)
        self.assertTrue(snip.startswith("Gildong Hong will lead"), snip)
        self.assertEqual(w.SHARE_HEAD.sub("", "Share | Print Download PDF Facebook body"), "body")
        self.assertEqual(w.SHARE_HEAD.sub("", "Xavier joins as CEO"), "Xavier joins as CEO")      # 낱말 앞머리만 같은 것은 그대로

    def test_old_rule_event_snippet_is_rewritten_on_recheck(self):
        xml = sitemap(("/global/td/", "2026-12-17"))
        arts = {"/global/td/": self.PAGE}
        doc = w.run([self.OWN], now=NOW, get=sm_get(xml, articles=arts), sleep=nosleep)
        [e] = doc["events"]
        self.assertIn("«17.12.2026 · Gildong Hong will lead", e["text"])
        old = dict(e, rule=2, text=e["text"].split("«")[0] + "«Group appoints Gildong Hong as Managing Director . Group appoints Skip to main content 17.»")
        nxt = w.run([self.OWN], now=NOW + dt.timedelta(hours=10), previous=dict(doc, events=[old]), get=sm_get(xml, articles=arts), sleep=nosleep)
        [e2] = nxt["events"]
        self.assertEqual((e2["rule"], e2["text"]), (w.FEED_RULE, e["text"]))


class BlankPageLater(unittest.TestCase):
    """12-17 16:45: Sun Metals 경영진 화면이 한 번 거의 빈 채('줄 2')로 왔다(앞 6번은 줄 105) — 늘 읽히던 화면이면 끝에 한 번 더 본다."""
    def test_blank_page_is_looked_at_again_at_the_end(self):
        base = fake({PAGE["url"]: R(200, CARDS), "https://ex.example.com/robots.txt": R(404, "")})
        first = w.run([PAGE], now=NOW - dt.timedelta(days=1), get=base, sleep=nosleep)
        self.assertTrue(first["pages"][0].get("people"))
        state, waits = {"n": 0}, []

        def flaky(url, params=None, headers=None, timeout=None, allow_redirects=True):
            if url == PAGE["url"]:
                state["n"] += 1
                return R(200, page("") if state["n"] == 1 else CARDS, url=url)
            return base(url, params=params, headers=headers, timeout=timeout, allow_redirects=allow_redirects)
        doc = w.run([PAGE], now=NOW, previous=first, get=flaky, sleep=waits.append)
        rec = doc["pages"][0]
        self.assertEqual((rec["status"], rec.get("laterRetry"), state["n"], len(doc["pages"])), ("ok", True, 2, 1))
        self.assertIn(w.REGISTRY_LATER_WAIT, waits)
        self.assertIn("끝에 다시 물어 읽음", w.page_line(rec))
        # 끝에도 빈 화면이면 '다시 봐도 같음'을 붙여 일부로 남긴다
        def blank(url, params=None, headers=None, timeout=None, allow_redirects=True):
            return R(200, page(""), url=url) if url == PAGE["url"] else base(url, params=params, headers=headers, timeout=timeout,
                                                                             allow_redirects=allow_redirects)
        doc2 = w.run([PAGE], now=NOW, previous=first, get=blank, sleep=nosleep)
        self.assertIn("끝에 30초 뒤 다시 봐도 같음", doc2["pages"][0]["note"])
        # 12-19: 늘 읽히던 화면이 거의 빈 채로 온 것은 그렇게 적는다('나중에 불러오는 꼴이거나 꼴이 바뀜' 아님)
        note = doc2["pages"][0]["note"]
        self.assertRegex(note, r"^늘 읽히던 화면이 거의 빈 채로 옴\(글 줄 \d+ · 지난번 이름 \d+명\) — 일시 응답·확인 화면일 수 있음, 지난 명단 그대로 · 다음 실행에 다시")
        self.assertNotIn("나중에 불러오는", note)
        self.assertEqual(doc2["pages"][0]["people"], first["pages"][0]["people"])
        self.assertEqual([c["error"] for c in doc2["checks"] if c["status"] == "partial"], [note])
        line = w.page_line(doc2["pages"][0])
        self.assertRegex(line, r"응답 \d+바이트")                                   # 무엇이 왔는지 건수만(글·이름 없음)
        self.assertNotIn("Fake Person", line)
        challenge = page("<p>Checking your browser before accessing the site. Just a moment...</p>")
        self.assertEqual(w.entries(challenge, detail=True)[0], {})
        # 처음 보는(이름을 읽은 적 없는) 페이지는 다시 보지 않는다
        calls = []
        w.run([PAGE], now=NOW, get=fake({PAGE["url"]: R(200, page("")), "https://ex.example.com/robots.txt": R(404, "")}, calls), sleep=nosleep)
        self.assertEqual(calls.count(PAGE["url"]), 1)


class PageList(unittest.TestCase):
    BEATS = {"현대차", "기아", "현대모비스", "현대위아", "HL만도", "한국타이어", "넥센타이어", "금호타이어", "포스코홀딩스", "포스코", "현대제철",
             "KG스틸", "세아제강", "동국제강", "고려아연", "영풍", "HD현대일렉트릭", "LS일렉트릭", "대한전선", "LS전선", "LS MnM", "㈜LS",
             "두산에너빌리티", "한화솔루션", "OCI홀딩스", "DL케미칼", "LG화학", "롯데케미칼", "금호석유화학", "S-OIL", "SK이노베이션",
             # 12-11 본사 인사 발표 감시: 수입차·외국계 완성차 법인(AGENTS.md 기자가 명시한 기업)
             "한국GM", "KG모빌리티", "르노코리아", "메르세데스-벤츠 코리아", "BMW코리아", "폭스바겐코리아", "아우디코리아", "혼다코리아"}

    def test_page_list_is_valid(self):
        cfg = json.loads((ROOT / "data" / "leadership_watch.json").read_text(encoding="utf-8"))
        ids = [p["id"] for p in cfg["pages"]]
        self.assertEqual(len(ids), len(set(ids)))
        for p in cfg["pages"]:
            self.assertTrue(p["url"].startswith("https://"), p["id"])
            self.assertTrue(p.get("press") and all(isinstance(x, str) and x for x in p["press"]), p["id"])   # 보도 대조용 국문 이름
            self.assertIn(p["company"], self.BEATS, p["id"])
            self.assertRegex(p["id"], r"^[a-z0-9-]+$")
            self.assertTrue(p["label"])
        self.assertGreaterEqual(len(ids), 6)


if __name__ == "__main__":
    unittest.main()


class RobotsRetry(unittest.TestCase):
    def test_robots_connection_error_is_asked_once_more_12_17(self):
        # 12-17 18:50: robots.txt ConnectionError 한 번으로 BMW 뉴스룸 두 곳이 그 실행 통째로 미확인이었다
        calls, waits = [], []

        def flaky(url, headers=None, timeout=None, **kw):
            calls.append(url)
            if len(calls) == 1:
                raise type("ConnectionError", (Exception,), {})("x")
            return R(404, "")
        self.assertEqual(w.robots_parser(flaky, "https://ex.example.com/a", sleep=waits.append), ("allow-all", None))
        self.assertEqual((len(calls), waits), (2, [w.ROBOTS_RETRY_WAIT]))

        def down(url, headers=None, timeout=None, **kw):
            raise type("ConnectionError", (Exception,), {})("x")
        self.assertEqual(w.robots_parser(down, "https://ex.example.com/a", sleep=lambda s: None), (None, "robots.txt ConnectionError"))
        n = []

        def bad(url, headers=None, timeout=None, **kw):
            n.append(url)
            raise ValueError("x")
        self.assertEqual(w.robots_parser(bad, "https://ex.example.com/a", sleep=lambda s: None), (None, "robots.txt ValueError"))
        self.assertEqual(len(n), 1)                                       # 연결 문제가 아니면 다시 묻지 않는다
        self.assertEqual(w.robots_parser(lambda *a, **k: R(503, ""), "https://ex.example.com/a", sleep=lambda s: None),
                         (None, "robots.txt HTTP 503"))                   # 5xx는 받은 대로(이번 실행 건너뜀)
        self.assertEqual(w.robots_parser(lambda *a, **k: R(406, ""), "https://ex.example.com/a", sleep=lambda s: None),
                         (None, "robots.txt HTTP 406"))                   # 406은 없음이 아니라 미확인(요청 꼴 탓)
        self.assertEqual(w.robots_parser(lambda *a, **k: R(429, ""), "https://ex.example.com/a", sleep=lambda s: None),
                         (None, "robots.txt HTTP 429"))                   # 429(호출 제한)도 미확인 — 다시 묻지 않는다
        self.assertEqual(w.robots_parser(lambda *a, **k: R(404, ""), "https://ex.example.com/a", sleep=lambda s: None),
                         ("allow-all", None))                             # 그 밖의 4xx는 없음 = 허용
        # 12-17: 3.12 robotparser는 'Allow: /' 다음 'Disallow: /about'이면 /about도 허용 — RFC 9309(가장 긴 규칙)로 막는다
        rp, _ = w.robots_parser(lambda *a, **k: R(200, "User-agent: *\nAllow: /\nDisallow: /about\nCrawl-delay: 4\n"), "https://ex.example.com/a", sleep=lambda s: None)
        self.assertFalse(w.robots_allows(rp, "https://ex.example.com/about/leadership"))
        self.assertTrue(w.robots_allows(rp, "https://ex.example.com/news"))
