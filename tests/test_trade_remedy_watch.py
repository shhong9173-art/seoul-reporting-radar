"""Trade remedy watch: TARIC quota parsing (real 2026-10 page layout), Korea-only vs shared quotas, first run vs later runs,
Federal Register title/body filtering, foreign listing diffs, failures kept as failures."""
import datetime as dt
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import trade_remedy_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 27, 7, 0, tzinfo=KST)

# 사전 공개본(11-15): 기존 테스트의 가짜 get은 이 주소를 모른다 — 빈 목록으로 두고, 사전 공개본 테스트만 진짜 함수를 쓴다
REAL_PI = w.pi_documents
w.pi_documents = lambda get, have, **_: ([], None)


def detail_html(order, start, end, origins, initial, balance, exhausted="", awaiting="0", codes=("7210 70 80 00", "7212 40 80 00"), critical="Yes"):
    # Same field order and labels as quota_tariff_details.jsp on 2026-10-26.
    origin = "<br>".join(origins)
    rows = [("Order number", order), ("Validity period", f"{start} -  {end}"), ("Origin", origin),
            ("Initial amount", f"{initial}  Kilogram"), ("Amount", f"{initial}  Kilogram"), ("Balance", f"{balance}  Kilogram"),
            ("Transferred Amount", ""), ("Closed for drawing requests", "No"), ("Exhaustion date", exhausted), ("Critical", critical),
            ("Last import date", exhausted), ("Last allocation date", "19-10-2026"),
            ("Total awaiting allocation ( indicative )", awaiting), ("Blocking period", ""), ("Suspension period", ""),
            ("Allocated percentage at the last allocation", "0"), ("Associated TARIC code", "<br>".join(codes))]
    body = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in rows)
    return (f"<html><body><div>Tariff quota details | Last TARIC update: 23-10-2026</div><table>{body}</table>"
            f"<div>Top Taxation and Custom Union Contact us</div></body></html>")


def list_html(rows):
    head = "<tr><th>Order number</th><th>Origins</th><th>Start date</th><th>End date</th><th>Balance</th></tr>"
    body = "".join(f"<tr><td>{o}</td><td>{origin}</td><td>{s}</td><td>{e}</td><td>{b}<br>Kilogram</td><td><a href='#'>[More info]</a></td></tr>"
                   for o, origin, s, e, b in rows)
    return f"<html><body><table>{head}{body}</table></body></html>"


KR_ONLY = ["European Union", "Korea, Republic of (South Korea)"]
SHARED = ["European Union", "India", "Korea, Republic of (South Korea)", "Türkiye", "United Kingdom"]
DETAILS = {
    ("099843", "2026-10-01"): detail_html("099843", "01-10-2026", "31-12-2026", KR_ONLY, "41828130", "0", "10-10-2026"),
    ("099843", "2026-07-01"): detail_html("099843", "01-07-2026", "30-09-2026", KR_ONLY, "41828130", "0", "25-07-2026"),
    ("099854", "2026-10-01"): detail_html("099854", "01-10-2026", "31-12-2026", KR_ONLY, "136000000", "34153885", codes=("7208 51 20 00",), critical="No"),
    ("099854", "2026-07-01"): detail_html("099854", "01-07-2026", "30-09-2026", KR_ONLY, "136000000", "0", "02-09-2026"),
    ("099507", "2026-10-01"): detail_html("099507", "01-10-2026", "31-12-2026", SHARED, "12575710", "0", "16-10-2026", awaiting="289370", critical="No"),
    ("099507", "2026-07-01"): detail_html("099507", "01-07-2026", "30-09-2026", SHARED, "12575710", "0", "20-07-2026", critical="No"),
}
LIST = list_html([("098827", "Korea, Republic of (South Korea)", "01-04-2026", "30-06-2026", "0"),
                  ("099507", "Multiple origins", "01-10-2026", "31-12-2026", "0"),
                  ("099507", "Multiple origins", "01-07-2026", "30-09-2026", "0"),
                  ("099843", "Multiple origins", "01-10-2026", "31-12-2026", "0"),
                  ("099854", "Multiple origins", "01-10-2026", "31-12-2026", "34153885")])
FR_JSON = {"count": 4, "results": [
    {"title": "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Preliminary Results and Rescission, in Part, of Antidumping Duty Administrative Review; 2024-2025",
     "publication_date": "2026-10-08", "html_url": "https://www.federalregister.gov/d/2026-20698", "document_number": "2026-20698",
     "agencies": [{"name": "International Trade Administration"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-20698.txt"},
    {"title": "Heavy-Walled Rectangular Welded Carbon Steel Pipes and Tubes From Mexico: Initiation and Expedited Preliminary Results of Changed Circumstances Review",
     "publication_date": "2026-10-26", "html_url": "https://www.federalregister.gov/d/2026-21790", "document_number": "2026-21790",
     "agencies": [{"name": "International Trade Administration"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-21790.txt"},
    {"title": "Initiation of Antidumping and Countervailing Duty Administrative Reviews", "publication_date": "2026-10-01",
     "html_url": "https://www.federalregister.gov/d/2026-20160", "document_number": "2026-20160",
     "agencies": [{"name": "International Trade Administration"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-20160.txt"},
    {"title": "Initiation of Five-Year (Sunset) Reviews", "publication_date": "2026-10-01",
     "html_url": "https://www.federalregister.gov/d/2026-20161", "document_number": "2026-20161",
     "agencies": [{"name": "International Trade Administration"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-20161.txt"},
]}
BODIES = {
    "2026-20698": "<pre>Producer or exporter    Weighted-average\nHyundai Steel Company ........ 1.12\nDongkuk CM Co., Ltd. ........ 0.84\nPOSCO International Corporation ... 2.10\n</pre>",
    "2026-20160": "<pre>Republic of Korea: Certain Hot-Rolled Steel Flat Products, A-580-883\nPOSCO\nHyundai Steel Company\n</pre>",
    "2026-20161": "<pre>Brass Rod From Japan, A-588-..\nno beat company here\n</pre>",
}
AU_OLD = "<html><body><table><tr><td><a href='/adn/2026-090'>ADN 2026/090 Steel rod from Korea - initiation</a></td></tr></table></body></html>"
AU_NEW = ("<html><body><table><tr><td><a href='/adn/2026/101'>ADN 2026/101 Zinc coated steel from China, Korea and Taiwan - initiation</a></td></tr>"
          "<tr><td><a href='/adn/2026-090'>ADN 2026/090 Steel rod from Korea - initiation</a></td></tr></table></body></html>")
PAGES = [{"id": "au-adn", "country": "호주", "label": "호주 반덤핑위원회 공지(ADN)", "url": "https://www.industry.gov.au/anti-dumping-commission/anti-dumping-notices-adns"}]


class R:
    def __init__(self, code=200, text="", body=None):
        self.status_code, self.text, self.body = code, text, body

    def json(self):
        return self.body


def fake(au=AU_NEW, taric_down=False, fr_down=False, calls=None, list_empty=False, detail_bad=()):
    def get(url, params=None, headers=None, timeout=None):
        if calls is not None:
            calls.append((url, dict(params) if isinstance(params, dict) else params))
        if "quota_list.jsp" in url:
            if taric_down:
                return R(503)
            return R(text=LIST if params["Origin"] == "KR" and params["Offset"] == 0 and not list_empty else list_html([]))
        if "quota_tariff_details.jsp" in url:
            if taric_down:
                return R(503)
            if params["Code"] in detail_bad:
                return R(text="<html>maintenance</html>")
            key = (params["Code"], params["StartDate"])
            return R(text=DETAILS[key]) if key in DETAILS else R(text="<html>No data</html>")
        if url == w.FR_API:
            return R(500) if fr_down else R(body=FR_JSON)
        if "full_text" in url:
            doc = url.rsplit("/", 1)[1].replace(".txt", "")
            return R(text=BODIES.get(doc, "<pre>nothing</pre>"))
        if "industry.gov.au" in url:
            return R(text=au)
        return R(404)
    return get


def run(previous=None, now=NOW, **k):
    cfg = {"pages": PAGES, "taricSeeds": ["099843", "099854", "099507"]}
    return w.run(cfg, now=now, previous=previous, get=fake(**k), sleep=lambda s: None)


class Taric(unittest.TestCase):
    def test_parses_real_detail_layout(self):
        d = w.parse_quota_detail(DETAILS[("099507", "2026-10-01")])
        self.assertEqual(d["initialT"], 12575.7)
        self.assertEqual(d["balanceT"], 0.0)
        self.assertEqual(d["usedPct"], 100.0)
        self.assertEqual(d["exhaustedOn"], "2026-10-16")
        self.assertEqual(d["awaitingT"], 289.4)
        self.assertEqual(d["scope"], "공동(한국 포함)")
        self.assertEqual(d["product"], "컬러강판(유기코팅)")
        self.assertEqual((d["periodStart"], d["periodEnd"]), ("2026-10-01", "2026-12-31"))
        kr = w.parse_quota_detail(DETAILS[("099843", "2026-10-01")])
        self.assertEqual(kr["scope"], "한국 전용")
        self.assertTrue(kr["critical"])
        plate = w.parse_quota_detail(DETAILS[("099854", "2026-10-01")])
        self.assertEqual(plate["product"], "후판")
        self.assertIsNone(plate["exhaustedOn"])
        self.assertEqual(plate["usedPct"], 74.9)
        self.assertIsNone(w.parse_quota_detail("<html>No data</html>"))

    def test_discovers_current_quarter_orders_only(self):
        orders, errors, pages = w.taric_orders(2026, dt.date(2026, 10, 1), get=fake(), sleep=lambda s: None)
        self.assertEqual(orders, ["099507", "099843", "099854"])  # 098827 (old safeguard, Q2) left out
        self.assertEqual(errors, [])
        self.assertEqual(pages, 1)

    def test_first_run_has_no_new_exhaustion_events_but_shows_quarter_comparison(self):
        doc = run()
        q = {x["order"]: x for x in doc["quotas"]}
        self.assertEqual(doc["quarter"], "2026-10-01")
        self.assertIn("[소진 2026-10-10 · 분기 10일째]", q["099843"]["tags"])
        self.assertEqual(q["099843"]["lastQuarter"]["daysToExhaust"], 24)
        self.assertIn("[직전 분기보다 15일 빨리 소진]", q["099843"]["tags"])
        self.assertIn("[배정 대기 289.4t]", q["099507"]["tags"])
        self.assertEqual(q["099854"]["tags"], [])
        self.assertFalse(any(e["pageId"] == "taric" for e in doc["events"]))  # first sight is not "newly exhausted"
        self.assertEqual(doc["quotaHistory"]["099854"]["2026-07-01"]["exhaustedOn"], "2026-09-02")

    def test_later_run_flags_newly_exhausted_and_reuses_last_quarter(self):
        first = run()
        first["quotas"] = [dict(x, exhaustedOn=None, usedPct=50.0) if x["order"] == "099843" else x for x in first["quotas"]]
        calls = []
        cfg = {"pages": PAGES, "taricSeeds": ["099843", "099854", "099507"]}
        doc = w.run(cfg, now=NOW + dt.timedelta(days=1), previous=first, get=fake(calls=calls), sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["pageId"] == "taric"]
        self.assertEqual([e["id"] for e in ev], ["taric:099843:2026-10-01"])
        self.assertIn("한국 전용", ev[0]["label"])
        q = {x["order"]: x for x in doc["quotas"]}
        self.assertIn("[직전 확인 대비 +50.0%p]", q["099843"]["tags"])
        last_q_calls = [c for c in calls if "quota_tariff_details" in c[0] and c[1]["StartDate"] == "2026-07-01"]
        self.assertEqual(last_q_calls, [])  # last quarter is final and cached

    def test_partial_taric_does_not_drop_known_orders_or_refire_exhaustion(self):
        # 운영 11-21(토) 09:30: 목록이 비고 099843 상세가 형식 불일치 — 저장분이 30개에서 3개로 줄었다. 다음 정상 실행에서 이미 소진된
        # 쿼터가 '새로 소진'으로 다시 알림되면 안 되고, 목록이 비어도 이번 분기에 알던 쿼터는 다시 조회해야 한다
        cfg = {"pages": PAGES, "taricSeeds": []}
        first = w.run(cfg, now=NOW, previous=None, get=fake(), sleep=lambda s: None)
        bad = w.run(cfg, now=NOW + dt.timedelta(days=1), previous=first, get=fake(list_empty=True, detail_bad=("099843",)), sleep=lambda s: None)
        q = {x["order"]: x for x in bad["quotas"]}
        self.assertEqual(sorted(q), ["099507", "099843", "099854"])            # 목록이 비어도 알던 쿼터를 조회
        self.assertEqual((q["099843"]["status"], q["099843"]["error"]), ("failed", "형식 불일치(받은 화면: maintenance); 쿼터 칸 이름(Initial amount·Balance) 없음 — 글 11자, 큰 제목 없음, 안내 낱말 둘레: maintenance"))
        again = w.run(cfg, now=NOW + dt.timedelta(days=2), previous=bad, get=fake(), sleep=lambda s: None)
        self.assertEqual([e["id"] for e in again["events"] if e["pageId"] == "taric"], [])   # 10-10 소진은 첫 실행 때 이미 알던 것

    def test_all_details_unreadable_keeps_last_quarter_values_12_19(self):
        # 12-19(토) 09:30: 목록은 열리고 상세가 모두 형식 불일치 — 직전 값이 '조회 실패' 줄로 덮였다
        cfg = {"pages": PAGES, "taricSeeds": []}
        first = w.run(cfg, now=NOW, previous=None, get=fake(), sleep=lambda s: None)
        bad = w.run(cfg, now=NOW + dt.timedelta(days=1), previous=first, get=fake(detail_bad=("099507", "099843", "099854")), sleep=lambda s: None)
        self.assertEqual(bad["checks"][0]["status"], "failed")
        q = {x["order"]: x for x in bad["quotas"]}
        self.assertEqual(sorted(q), sorted(x["order"] for x in first["quotas"] if x["status"] == "ok"))
        self.assertTrue(all(x.get("stale") and x["status"] == "ok" and x.get("usedPct") is not None for x in q.values()))
        self.assertEqual([e for e in bad["events"] if e["pageId"] == "taric" and e not in first["events"]], [])

    def test_failed_lines_already_saved_are_rebuilt_from_history_12_19(self):
        # 12-19 14:52 운영: 직전 저장분이 이미 '조회 실패' 30줄(값 지키기 전 09:31 실행이 덮음)이라 직전 값을 남길 게 없었다 — 쿼터 이력에서 되살린다
        cfg = {"pages": PAGES, "taricSeeds": []}
        first = w.run(cfg, now=NOW, previous=None, get=fake(), sleep=lambda s: None)
        ok = {x["order"]: x for x in first["quotas"] if x["status"] == "ok"}
        wiped = dict(first, quotas=[{"order": o, "status": "failed", "error": "형식 불일치", "periodStart": x["periodStart"]} for o, x in ok.items()])
        bad = w.run(cfg, now=NOW + dt.timedelta(days=1), previous=wiped, get=fake(detail_bad=tuple(ok)), sleep=lambda s: None)
        q = {x["order"]: x for x in bad["quotas"]}
        self.assertEqual(sorted(q), sorted(ok))
        for o, x in q.items():
            self.assertTrue(x.get("stale") and x["status"] == "ok", x)
            self.assertEqual((x["usedPct"], x["balanceT"], x["scope"], x.get("product")), (ok[o]["usedPct"], ok[o]["balanceT"], ok[o]["scope"], ok[o].get("product")))
        self.assertEqual([e for e in bad["events"] if e["pageId"] == "taric" and e not in first["events"]], [])
        # 범위·품목이 없는 옛 이력(12-19 전 저장분)도 값은 되살리되 범위는 비워 둔다(화면은 '범위 미확인')
        old = dict(wiped, quotaHistory={o: {k: {f: v for f, v in r.items() if f not in ("scope", "product")} for k, r in h.items()} for o, h in first["quotaHistory"].items()})
        bad2 = w.run(cfg, now=NOW + dt.timedelta(days=1), previous=old, get=fake(detail_bad=tuple(ok)), sleep=lambda s: None)
        self.assertTrue(all(x.get("stale") and x.get("usedPct") is not None and not x.get("scope") for x in bad2["quotas"]))

    def test_format_mismatch_names_title_and_body_start_12_19(self):
        # 12-19 11:59: 받은 화면 제목이 정상과 같은 'TARIC / QUOTA'라 무엇이 왔는지 몰랐다
        raw = "<html><head><title>TARIC / QUOTA</title></head><body><nav>Home Menu</nav><p>The service is temporarily unavailable.</p></body></html>"
        get = lambda url, params=None, headers=None, timeout=None: R(text=raw) if "quota_tariff_details" in url else R(text=list_html([]))
        quotas, terr, info, hist = w.taric(NOW, ["099500"], None, get=get, sleep=lambda s: None)
        self.assertEqual(quotas[0]["error"], "형식 불일치(받은 화면: TARIC / QUOTA — The service is temporarily unavailable.)"
                                             "; 쿼터 칸 이름(Initial amount·Balance) 없음 — 글 39자, 큰 제목 없음, 안내 낱말 둘레: The service is temporarily unavailable")

    def test_no_quota_fields_names_headings_and_notice_words_12_19(self):
        # 12-19 14:3x push 실행: '쿼터 칸 이름 없음'까지 보였다 — 점검·오류 안내인지, 빈 틀만 왔는지 가리게 큰 제목과 안내 낱말 둘레를 붙인다
        raw = ("<html><head><title>TARIC / QUOTA</title></head><body><header>Title of the site Accessibility tools</header>"
               "<h1>Quota</h1><p>No data found for the selected criteria. Please change the search.</p></body></html>")
        get = lambda url, params=None, headers=None, timeout=None: R(text=raw) if "quota_tariff_details" in url else R(text=list_html([]))
        quotas, terr, info, hist = w.taric(NOW, ["099500"], None, get=get, sleep=lambda s: None)
        err = quotas[0]["error"]
        self.assertIn("; 쿼터 칸 이름(Initial amount·Balance) 없음 — 글 ", err)
        self.assertIn("큰 제목: Quota", err)
        self.assertIn("안내 낱말 둘레: Quota No data found for the selected criteria", err)
        blank = "<html><head><title>TARIC / QUOTA</title></head><body><div>Menu Contact</div></body></html>"
        get = lambda url, params=None, headers=None, timeout=None: R(text=blank) if "quota_tariff_details" in url else R(text=list_html([]))
        err = w.taric(NOW, ["099500"], None, get=get, sleep=lambda s: None)[0][0]["error"]
        self.assertTrue(err.endswith("없음 — 글 12자, 큰 제목 없음, 안내 낱말(quota·error·not found 등) 없음"), err)

    def test_format_mismatch_shows_text_around_quota_fields_12_19(self):
        # 12-19 12:27: 받은 화면 첫머리가 새 누리집 틀 메뉴 글뿐이었다 — 쿼터 칸 이름 둘레를 붙여 칸 이름·숫자 꼴 중 무엇이 바뀌었는지 보이게
        raw = ("<html><head><title>TARIC / QUOTA</title></head><body>\ufeff<div>Title of the site Accessibility tools Go to content</div>"
               "<table><tr><td>Initial amount:</td><td>15126425.659 Kilogram</td></tr><tr><td>Balance:</td><td>1000.000</td></tr></table></body></html>")
        get = lambda url, params=None, headers=None, timeout=None: R(text=raw) if "quota_tariff_details" in url else R(text=list_html([]))
        quotas, terr, info, hist = w.taric(NOW, ["099500"], None, get=get, sleep=lambda s: None)
        err = quotas[0]["error"]
        self.assertTrue(err.startswith("형식 불일치(받은 화면: TARIC / QUOTA — "), err)
        self.assertIn("; 쿼터 칸 둘레: ", err)
        self.assertIn("Initial amount: 15126425.659 Kilogram Balance: 1000.000", err)
        self.assertNotIn("\ufeff", err)

    def test_all_details_failed_check_names_first_error_12_19(self):
        # 12-19 운영: 원천 줄이 'EU TARIC failed(0, 상세 조회 실패)'로만 보였다 — 30개 모두 같은 형식 불일치인지 보이게 첫 오류를 붙인다
        cfg = {"pages": PAGES, "taricSeeds": []}
        first = w.run(cfg, now=NOW, previous=None, get=fake(), sleep=lambda s: None)
        bad = w.run(cfg, now=NOW + dt.timedelta(days=1), previous=first, get=fake(detail_bad=("099507", "099843", "099854")), sleep=lambda s: None)
        c = bad["checks"][0]
        self.assertEqual(c["status"], "failed")
        self.assertRegex(c["error"], r"^상세 3개 모두 못 읽음 — 형식 불일치")
        self.assertNotIn(" · ", c["error"])
        self.assertEqual(w.detail_failed([{"order": "1", "error": "a"}, {"order": "2", "error": "b"}]), "상세 2개 모두 못 읽음(오류 2가지, 첫 오류) — a")
        self.assertEqual(w.detail_failed([]), "상세 조회 실패")

    def test_all_details_under_maintenance_is_a_confirmed_cause_12_19(self):
        # 12-19 14:5x push 실행: 받은 화면 안내가 'The web site is currently under maintenance' — 원천 누리집 점검
        live = ("형식 불일치(받은 화면: TARIC / QUOTA — Title of the site Accessibility tools); 쿼터 칸 이름(Initial amount·Balance) 없음"
                " — 글 280자, 큰 제목 없음, 안내 낱말 둘레: ean Commission Taxation and Customs Union Databases TARIC / QUOTA Additional tools"
                " The web site is currently under maintenance")
        err = w.detail_failed([{"order": o, "error": live} for o in ("099500", "099502")])
        self.assertEqual(err, "상세 2개 모두 못 읽음 · 원천 누리집 점검 중(받은 화면 안내 'The web site is currently under maintenance')")
        # 화면(digest.mjs causeOf)은 ' · ' 뒤를 ' — ' 앞까지 확인된 사정으로 읽는다 — 사정 안에 ' — '가 없어야 잘리지 않는다
        self.assertNotIn(" — ", err.split(" · ", 1)[1])
        # 하나라도 점검 안내가 아니면 확인된 사정으로 적지 않는다
        mixed = w.detail_failed([{"order": "099500", "error": live}, {"order": "099502", "error": "ConnectTimeout"}])
        self.assertNotIn(" · ", mixed)
        self.assertTrue(mixed.startswith("상세 2개 모두 못 읽음(오류 2가지, 첫 오류) — "), mixed)

    def test_taric_down_keeps_last_quotas_marked_stale(self):
        first = run()
        doc = run(previous=first, taric_down=True)
        c = doc["checks"][0]
        self.assertEqual(c["status"], "failed")
        self.assertTrue(all(q.get("stale") for q in doc["quotas"]))
        self.assertEqual(doc["status"], "partial")


class FederalRegister(unittest.TestCase):
    def test_title_or_named_omnibus_only_and_company_lines(self):
        doc = run()
        fr = {x["id"]: x for x in doc["federalRegister"]}
        self.assertNotIn("fr:2026-21790", fr)  # Mexico case, Korea only in body
        self.assertNotIn("fr:2026-20161", fr)  # omnibus without a beat company
        crs = fr["fr:2026-20698"]
        self.assertEqual(crs["stage"], "예비 판정")
        names = {n["company"]: n for n in crs["named"]}
        self.assertEqual(set(names), {"현대제철", "동국씨엠"})  # POSCO International is not 포스코
        self.assertIn("Hyundai Steel Company ........ 1.12", names["현대제철"]["lines"])
        self.assertEqual({n["company"] for n in fr["fr:2026-20160"]["named"]}, {"포스코", "현대제철"})
        self.assertFalse(any(x["isNew"] for x in doc["federalRegister"]))  # first run

    def test_failure_keeps_previous_list(self):
        first = run()
        doc = run(previous=first, fr_down=True)
        c = next(c for c in doc["checks"] if c["source"] == "미국 관보")
        self.assertEqual(c["status"], "failed")
        self.assertEqual(len(doc["federalRegister"]), len(first["federalRegister"]))


# Appendix of FR 2026-20778 (10-09, hot-rolled CVD final results) as published — line breaks as in the FR text.
HR_APPENDIX = """<pre>Appendix
List of Topics Discussed in the Issues and Decision Memorandum
I. Summary
II. Background
III. Scope of the Order
IV. Subsidies Valuation Information
V. Analysis of Programs
VI. Discussion of the Issues
Comment 1: Whether the Provision of Electricity Is Subsidized by
the Government of Korea (GOK)
Comment 2: Whether the Provision of Korea Emissions Trading
System (K-ETS) Permits is Countervailable
Comment 3: Whether Commerce Incorrectly Attributed Electricity
for More than Adequate Remuneration (MTAR) Benefits Received by
POSCO International Corporation (POSCO International) to POSCO
Comment 6: Whether to Modify POSCO's KEXIM OICP Loan Benchmark
Comment 8: Whether the Constructing and Operation of Workplace
Nursery Program is Countervailable
VII. Recommendation
[FR Doc. 2026-20778 Filed 10-8-26; 8:45 am]
BILLING CODE 3510-DS-P
</pre>"""


class MemoTopics(unittest.TestCase):
    def test_appendix_topics_named_and_unusual(self):
        topics = w.memo_topics(w.text_lines(HR_APPENDIX))
        self.assertEqual(topics[0], "Comment 1: Whether the Provision of Electricity Is Subsidized by the Government of Korea (GOK)")
        self.assertIn("Comment 8: Whether the Constructing and Operation of Workplace Nursery Program is Countervailable", topics)
        self.assertFalse(any(t.startswith(("I.", "VII.")) for t in topics))  # boilerplate headings dropped
        named, unusual = w.topic_flags(topics)
        self.assertEqual([t[:10] for t in named], ["Comment 3:", "Comment 6:"])
        self.assertEqual(unusual, ["Comment 8: Whether the Constructing and Operation of Workplace Nursery Program is Countervailable"])
        self.assertIsNone(w.memo_topics("no appendix here"))

    def test_ad_calculation_topics_are_routine_but_kau_and_pms_are_not(self):
        # 11-08: 11-05 강관 최종 'Comment 1: … U.S. Sales from Hyundai Steel/HSP's Margin Calculation'이 '흔치 않은 항목' A가 됐다
        topics = ["Comment 1: Whether Commerce Inadvertently Excluded U.S. Sales from Hyundai Steel/HSP's Margin Calculation",
                  "Comment 2: Whether to Apply the Cohen's d Test (Differential Pricing)",
                  "Comment 3: Whether Commerce Should Adjust SeAH's Cost of Production for Hot-Rolled Coil",
                  "Comment 3b: Whether Commerce Used the Incorrect U.S. and Production Quantity Variables",
                  "Comment 4: Whether a Particular Market Situation Exists in Korea",
                  "Comment 5: Whether the Provision of KAUs Confers a Countervailable Benefit"]
        _, unusual = w.topic_flags(topics)
        self.assertEqual(unusual, topics[4:])

    def test_results_notice_body_carries_topics_once(self):
        fr = {"results": [{"title": "Certain Hot-Rolled Steel Flat Products From the Republic of Korea: Final Results of Countervailing Duty Administrative Review; 2024",
                           "publication_date": "2026-10-09", "html_url": "https://www.federalregister.gov/d/2026-20778", "document_number": "2026-20778",
                           "agencies": [{"name": "International Trade Administration"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-20778.txt"}]}
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(url)
            if url == w.FR_API:
                return R(body=fr)
            return R(text=HR_APPENDIX) if "full_text" in url else R(404)
        rows, err, read = w.federal_register(NOW, None, get=get, sleep=lambda s: None)
        row = rows[0]
        self.assertEqual((err, read), (None, 1))
        self.assertEqual(len(row["memoUnusual"]), 1)
        self.assertIn("포스코", [n["company"] for n in row["named"]])
        self.assertEqual([t[:10] for t in row["memoNamed"]], ["Comment 3:", "Comment 6:"])
        again, _, read2 = w.federal_register(NOW, {"federalRegister": rows}, get=get, sleep=lambda s: None)
        self.assertEqual((read2, again[0]["memoUnusual"]), (0, row["memoUnusual"]))  # cached, body not read again


class Relay(unittest.TestCase):
    def test_relay_pages_go_through_the_worker(self):
        seen = []
        def get(url, params=None, headers=None, timeout=None):
            if url.endswith("/ingest/relay"):
                seen.append((params["url"], headers["Authorization"]))
                r = R(text=AU_NEW)
                r.headers = {"X-Relay-Status": "200"}
                return r
            if "industry.gov.au" in url:
                raise AssertionError("direct fetch of a relay page")
            return fake()(url, params=params, headers=headers, timeout=timeout)
        cfg = {"pages": [dict(PAGES[0], via="relay")], "taricSeeds": []}
        doc = w.run(cfg, now=NOW, get=get, sleep=lambda s: None, relay_token="tok-0123456789abcdef")
        self.assertEqual(seen, [(PAGES[0]["url"], "Bearer tok-0123456789abcdef")])
        self.assertEqual(doc["pages"][0]["status"], "ok")
        self.assertTrue(doc["pages"][0]["lines"])
        nort = w.run(cfg, now=NOW, get=get, sleep=lambda s: None)
        self.assertEqual((nort["pages"][0]["status"], nort["pages"][0]["error"]), ("failed", "중계 토큰 없음"))

    def test_upstream_error_seen_by_the_relay_is_a_failure(self):
        def get(url, params=None, headers=None, timeout=None):
            if url.endswith("/ingest/relay"):
                r = R(text="Access Denied")
                r.headers = {"X-Relay-Status": "403"}
                return r
            return fake()(url, params=params, headers=headers, timeout=timeout)
        cfg = {"pages": [dict(PAGES[0], via="relay")], "taricSeeds": []}
        doc = w.run(cfg, now=NOW, get=get, sleep=lambda s: None, relay_token="tok-0123456789abcdef")
        self.assertEqual(doc["pages"][0]["error"], "원 사이트 HTTP 403(중계)")


    def test_direct_page_falls_back_to_the_relay_only_after_two_connect_failures(self):
        # 12-19: 인도 DGTR 목록이 GitHub에서 두 번 연속 ConnectTimeout — 중계 허용 호스트는 직접 두 번 다 안 될 때만 중계로
        class ConnectTimeout(Exception):
            pass
        direct, relayed = [], []
        def get_with(relay_status, host_url):
            def get(url, params=None, headers=None, timeout=None):
                if url.endswith("/ingest/relay"):
                    relayed.append(params["url"])
                    r = R(text=AU_NEW)
                    r.headers = {"X-Relay-Status": relay_status}
                    return r
                if url == host_url:
                    direct.append(url)
                    raise ConnectTimeout()
                return fake()(url, params=params, headers=headers, timeout=timeout)
            return get
        cfg = {"pages": [dict(PAGES[0])], "taricSeeds": []}
        doc = w.run(cfg, now=NOW, get=get_with("200", PAGES[0]["url"]), sleep=lambda s: None, relay_token="tok-0123456789abcdef")
        page = doc["pages"][0]
        self.assertEqual((len(direct), relayed), (2, [PAGES[0]["url"]]))
        self.assertEqual((page["status"], page["via"]), ("ok", "중계(직접 연결 실패)"))
        self.assertTrue(page["lines"])
        bad = w.run(cfg, now=NOW, get=get_with("503", PAGES[0]["url"]), sleep=lambda s: None, relay_token="tok-0123456789abcdef")
        self.assertEqual((bad["pages"][0]["status"], bad["pages"][0]["error"]), ("failed", "ConnectTimeout · 원 사이트 HTTP 503(중계)"))
        relayed.clear()
        nort = w.run(cfg, now=NOW, get=get_with("200", PAGES[0]["url"]), sleep=lambda s: None)
        self.assertEqual((nort["pages"][0]["error"], relayed), ("ConnectTimeout", []))
        other = dict(PAGES[0], url="https://www.cbsa-asfc.gc.ca/sima-lmsi/i-e/menu-eng.html")   # 중계 허용 목록 밖 호스트는 중계하지 않는다
        miss = w.run({"pages": [other], "taricSeeds": []}, now=NOW, get=get_with("200", other["url"]), sleep=lambda s: None, relay_token="tok-0123456789abcdef")
        self.assertEqual((miss["pages"][0]["error"], relayed), ("ConnectTimeout", []))

class Section337(unittest.TestCase):
    def test_ad_cvd_reviews_are_not_337(self):
        for title in ["Certain Hot-Rolled Steel Flat Products From the Republic of Korea: Final Results of Countervailing Duty Administrative Review; 2023",
                      "Certain Steel Nails From the Republic of Korea: Preliminary Results and Rescission, in Part of Antidumping Duty Administrative Review; 2024-2025",
                      "Certain Oil Country Tubular Goods From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024"]:
            self.assertFalse(w.is_337(title), title)
        for title in ["Certain Automotive Headlamps and Components Thereof; Notice of Institution of Investigation",
                      "Certain Wireless Earbuds; Notice of Receipt of Complaint; Solicitation of Comments Relating to the Public Interest"]:
            self.assertTrue(w.is_337(title), title)
        doc = run()
        self.assertFalse(next(x for x in doc["federalRegister"] if x["id"] == "fr:2026-20698")["section337"])

    def test_baseline_date_is_kept_across_runs(self):
        first = run()
        later = run(previous=first, now=NOW + dt.timedelta(days=2))
        self.assertEqual(later["baselineSince"], first["generatedAt"])


class ForeignPages(unittest.TestCase):
    def test_new_korea_line_is_an_event_with_absolute_link(self):
        first = run(au=AU_OLD)
        self.assertEqual([e for e in first["events"] if e["pageId"] == "au-adn"], [])
        doc = run(previous=first, au=AU_NEW, now=NOW + dt.timedelta(days=1))
        ev = [e for e in doc["events"] if e["pageId"] == "au-adn"]
        self.assertEqual(len(ev), 1)
        self.assertIn("Zinc coated steel from China, Korea", ev[0]["text"])
        self.assertEqual(ev[0]["url"], "https://www.industry.gov.au/adn/2026/101")
        again = run(previous=doc, au=AU_NEW, now=NOW + dt.timedelta(days=2))
        self.assertEqual(len([e for e in again["events"] if e["pageId"] == "au-adn"]), 1)

    def test_blocked_page_is_failed_and_keeps_lines(self):
        first = run(au=AU_OLD)
        cfg = {"pages": PAGES, "taricSeeds": []}
        def get(url, **k):
            return R(403) if "industry.gov.au" in url else fake()(url, **k)
        doc = w.run(cfg, now=NOW, previous=first, get=get, sleep=lambda s: None)
        page = doc["pages"][0]
        self.assertEqual((page["status"], page["error"]), ("failed", "HTTP 403"))
        self.assertTrue(page["lines"])
        self.assertEqual(doc["status"], "partial")


class TR:
    def __init__(self, content, status=200):
        self.status_code, self.content, self.text = status, content, content.decode("utf-8", "replace")


class TurkeyGazette(unittest.TestCase):
    """11-21 탐침 실제 꼴: 관보 목록 제목엔 나라가 없고(Tebliğ No만) 본문에 'Kore Cumhuriyeti menşeli'."""
    PAGE = {"id": "tr-rg", "country": "튀르키예", "label": "튀르키예 관보 무역구제 고시", "url": "https://www.resmigazete.gov.tr/", "via": "tr-gazette"}
    INDEX = ('<html><a href="20261111-1.htm">Kamu İhale Tebliği</a>'
             '<a href="20261111-3.htm">–– İthalatta Haksız Rekabetin Önlenmesine İlişkin Tebliğ (Tebliğ No: 2025/4)</a>'
             '<a href="20261111-4.htm">–– İthalatta Haksız Rekabetin Önlenmesine İlişkin Tebliğ (Tebliğ No: 2026/32)</a></html>')
    KOR = "<p>Kore Cumhuriyeti menşeli 7210.49 gümrük tarife pozisyonu altında sınıflandırılan sıcak daldırma galvanizli yassı çelik ürünlerinin ithalatında</p>"
    OTHER = "<p>Çin Halk Cumhuriyeti, Endonezya Cumhuriyeti, Hindistan Cumhuriyeti menşeli polyester ipliği</p>"

    def site(self, index_days=("20261111",), calls=None):
        def get(url, headers=None, timeout=None, params=None):
            if calls is not None:
                calls.append(url)
            for d in index_days:
                if url.endswith(f"/{d}.htm"):
                    return TR(self.INDEX.encode("utf-8"))
            if url.endswith("-3.htm"):
                return TR(self.KOR.encode("windows-1254"))
            if url.endswith("-4.htm"):
                return TR(self.OTHER.encode("utf-8"))
            return TR(b"nf", 404)
        return get

    def test_korea_tebligs_only_baseline_then_new(self):
        now = dt.datetime(2026, 11, 12, 9, 0, tzinfo=KST)
        calls = []
        pages, ev = w.foreign_pages([self.PAGE], None, now, get=self.site(calls=calls), sleep=lambda s: None)
        p = pages[0]
        self.assertEqual((p["status"], ev), ("ok", []))                                   # 첫 실행은 기준선
        (line, url), = p["lines"].items()
        self.assertTrue(line.startswith("2026-11-11 튀르키예 관보 「İthalatta Haksız Rekabetin Önlenmesine İlişkin Tebliğ (Tebliğ No: 2025/4)」 — …Kore Cumhuriyeti menşeli"))
        self.assertIn("galvanizli yassı çelik", line)                                     # windows-1254 본문도 읽는다
        self.assertEqual(url, "https://www.resmigazete.gov.tr/eskiler/2026/11/20261111-3.htm")
        self.assertIn("관보 목록 1일 · 새로 연 무역구제 고시 2건", p["note"])
        self.assertFalse(any("-1.htm" in u for u in calls))                                 # 무역구제 아닌 고시는 안 연다
        # 다음 날: 이미 연 고시는 다시 안 열고, 새 Kore 고시만 새 줄
        idx2 = self.INDEX.replace("20261111-3", "20261112-3").replace("2025/4", "2026/40")
        calls2 = []

        def get2(url, headers=None, timeout=None, params=None):
            calls2.append(url)
            if url.endswith("/20261112.htm"):
                return TR(idx2.encode())
            return self.site()(url)
        pages2, ev2 = w.foreign_pages([self.PAGE], {"pages": pages}, now + dt.timedelta(days=1), get=get2, sleep=lambda s: None)
        self.assertEqual(len(ev2), 1)
        self.assertTrue(ev2[0]["text"].startswith("2026-11-12 튀르키예 관보 「İthalatta Haksız Rekabetin"))
        self.assertIn("(Tebliğ No: 2026/40)", ev2[0]["text"])
        self.assertEqual(ev2[0]["url"], "https://www.resmigazete.gov.tr/eskiler/2026/11/20261112-3.htm")
        self.assertEqual(sum(1 for u in calls2 if u.endswith("20261111-4.htm")), 0)

    def test_unreadable_gazette_is_failed_not_zero(self):
        now = dt.datetime(2026, 11, 12, 9, 0, tzinfo=KST)
        pages, ev = w.foreign_pages([self.PAGE], None, now, get=self.site(index_days=()), sleep=lambda s: None)
        self.assertEqual((pages[0]["status"], ev), ("failed", []))


class PetrochemNames(unittest.TestCase):
    """11-01 석유화학·정유 출입처: 자회사·비슷한 낱말은 걸지 않는다."""

    def names(self, text):
        import re
        return [n for n, rx in w.BEAT_NAMES if re.search(rx, text, re.I)]

    def test_new_beats_and_lookalikes(self):
        self.assertEqual(self.names("Korea Kumho Petrochemical Co., Ltd."), ["금호석유화학"])
        self.assertEqual(self.names("Kumho Tire Co., Inc."), ["금호타이어"])
        self.assertEqual(self.names("S-Oil Corporation"), ["S-OIL"])
        self.assertEqual(self.names("remediation of contaminated soil"), [])
        self.assertEqual(self.names("LG Chem, Ltd."), ["LG화학"])
        self.assertEqual(self.names("LG Energy Solution, Ltd."), [])
        self.assertEqual(self.names("Lotte Chemical Titan Holding"), [])
        self.assertEqual(self.names("HD Hyundai Oilbank Co., Ltd."), ["HD현대오일뱅크"])
        self.assertEqual(self.names("SK Innovation Co., Ltd."), ["SK이노베이션"])
        self.assertEqual(self.names("SK Geo Centric Co., Ltd."), [])
        self.assertTrue(w.BEAT_PRODUCTS.search("Emulsion Styrene-Butadiene Rubber From the Republic of Korea"))


class BrowserFreshness(unittest.TestCase):
    def test_weekend_accepts_friday_collection(self):
        # 11-01(일) 병합 실행: 금요일 오전 수집이 48시간 전이라 '호주 TRN 실패'로 떴다 — 예약 작업은 평일 오전뿐
        doc = {"pages": [{"id": "au-trn", "fetchedAt": "2026-10-30T08:45:00+09:00", "rows": []}]}
        page = {"id": "au-trn"}
        sunday = dt.datetime(2026, 11, 1, 16, 40, tzinfo=dt.timezone(dt.timedelta(hours=9)))
        tuesday = dt.datetime(2026, 11, 3, 7, 40, tzinfo=dt.timezone(dt.timedelta(hours=9)))
        self.assertNotIn("시간 전", str(w.browser_lines(doc, page, sunday)[1]))
        self.assertIn("시간 전", str(w.browser_lines(doc, page, tuesday)[1]))



class GapRows(unittest.TestCase):
    def test_rate_row_without_dot_leader(self):
        # 11-05 강관 반덤핑 최종(2026-22630): 둘째 줄은 점선 없이 빈칸만 — 경쟁지 [단독] '현대제철 강관 4.20% 확정' 그 숫자
        t = ("------------------------------------------------------------------------\n"
             "                  Producer/exporter                      dumping margin\n"
             "                                                            (percent)\n"
             "------------------------------------------------------------------------\n"
             "Husteel Co., Ltd.....................................               0.00\n"
             "Hyundai Steel Company; Hyundai Steel Pipe Co.,                      4.20\n"
             " Ltd. \\2\\.................................................\n"
             "------------------------------------------------------------------------\n"
             "     The review covers sales and there are                           12.50 percent issues.\n"
             "A sentence in the body with spaces                                   3.50\n")
        self.assertEqual(w.rate_rows(t), [("Husteel Co., Ltd", 0.0), ("Hyundai Steel Company; Hyundai Steel Pipe Co.,", 4.2)])
        table = w.rate_table(t, "Circular Welded Non-Alloy Steel Pipe From the Republic of Korea: Final Results of Antidumping Duty Administrative Review")
        self.assertEqual(table["rates"]["현대제철"]["rate"], 4.2)
        self.assertEqual(table["v"], w.RATE_RULES)


class Notices(unittest.TestCase):
    def test_notices_go_to_a_file_when_asked(self):
        # GitHub은 한 단계에서 알림을 10개까지만 보여 준다 — 파일에 모아 워크플로의 다음 단계들이 나눠 찍는다
        import contextlib
        import io
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "n.txt")
            old = os.environ.get("TRADE_NOTICE_FILE")
            os.environ["TRADE_NOTICE_FILE"] = path
            try:
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    w.emit("::notice title=a::첫 줄")
                    w.emit("::warning title=b::둘째\n줄")
                self.assertEqual(buf.getvalue(), "")
                self.assertEqual(Path(path).read_text(encoding="utf-8"), "::notice title=a::첫 줄\n::warning title=b::둘째 줄\n")
                os.environ.pop("TRADE_NOTICE_FILE")
                with contextlib.redirect_stdout(buf):
                    w.emit("::notice title=c::바로")
                self.assertEqual(buf.getvalue(), "::notice title=c::바로\n")
            finally:
                if old is None:
                    os.environ.pop("TRADE_NOTICE_FILE", None)
                else:
                    os.environ["TRADE_NOTICE_FILE"] = old


if __name__ == "__main__":
    unittest.main()


class KoreaLines(unittest.TestCase):
    def test_baseline_from_an_older_line_reader_is_not_diffed(self):
        prev = {"pages": [dict(PAGES[0], status="ok", lines={})]}  # first run, before block lines (no parser mark)
        doc = run(previous=prev, au=AU_NEW)
        self.assertEqual([e for e in doc["events"] if e["pageId"] == "au-adn"], [])
        self.assertEqual(doc["pages"][0]["parser"], w.LINE_PARSER)

    def test_headings_and_country_lines_with_case_context(self):
        raw = ("<html><nav><a href='/x'>Korea trade office</a></nav><main><h2>2025</h2>"
               "<h3>Steel Strapping: Dumping and subsidy</h3><p>China, South Korea, Türkiye and Vietnam</p><p>Concluded on 2025-12-01</p>"
               "<h3>Oil Country Tubular Goods 5: Dumping</h3><p>China, South Korea, Türkiye and Vietnam</p>"
               "<ul><li><a href='/sima/ctl2026.html'>Cold-rolled coil from the Republic of Korea: Notice of initiation</a></li></ul></main></html>")
        lines = w.korea_lines(raw)
        self.assertIn("Steel Strapping: Dumping and subsidy — China, South Korea, Türkiye and Vietnam", lines)
        self.assertIn("Oil Country Tubular Goods 5: Dumping — China, South Korea, Türkiye and Vietnam", lines)
        self.assertEqual(lines["Cold-rolled coil from the Republic of Korea: Notice of initiation"], "/sima/ctl2026.html")
        self.assertFalse(any("trade office" in k for k in lines))  # navigation removed
        self.assertEqual(len(lines), 3)

    def test_browser_page_rows_from_the_reporters_computer(self):
        # 10-30 기자 컴퓨터에서 읽은 호주 TRN 실제 줄 모양(칸 글자 + 같은 사이트 링크)
        page = {"id": "au-trn", "country": "호주", "label": "호주 무역구제위원회 공지(TRN)", "via": "browser",
                "url": "https://www.industry.gov.au/australian-trade-remedies-commission/trade-remedies-notices-trns"}
        row = lambda no, case, prod, kind, ctry, day, pdf: {  # noqa: E731
            "cells": [f"2026/{no} [PDF 42.34 KB]", case, prod, kind, ctry, day],
            "links": [f"/sites/default/files/atrc/public-record/2026-10/{pdf}.pdf", f"/australian-trade-remedies-commission/current-cases-and-electronic-public-record-epr/{case}"]}
        rows = [row("143", "710", "Hollow structural sections", "Extension of time for SEF and Final Report", "China, Korea, Malaysia, Taiwan", "07/10/2026", "710-9"),
                row("141", "706", "Zinc coated (galvanised) steel", "Extension of time for SEF and Final Report", "Korea, Vietnam", "02/10/2026", "706-22")]
        cfg = {"pages": [page], "taricSeeds": []}
        fetched = []
        def get(url, **k):
            fetched.append(url)
            return fake()(url, **k)
        b1 = {"pages": [{"id": "au-trn", "fetchedAt": (NOW - dt.timedelta(hours=15)).isoformat(), "rows": rows[1:]}]}
        first = w.run(cfg, now=NOW, get=get, sleep=lambda s: None, browser=b1)
        self.assertFalse(any("industry.gov.au" in u for u in fetched))  # 직접 접속하지 않음
        p = first["pages"][0]
        self.assertEqual((p["status"], p["parser"], len(p["lines"])), ("ok", w.BROWSER_PARSER, 1))
        self.assertEqual(first["events"], [])  # 첫 수집은 기준선
        b2 = {"pages": [{"id": "au-trn", "fetchedAt": (NOW + dt.timedelta(hours=9)).isoformat(), "rows": rows}]}
        doc = w.run(cfg, now=NOW + dt.timedelta(days=1), previous=first, get=get, sleep=lambda s: None, browser=b2)
        ev = [e for e in doc["events"] if e["pageId"] == "au-trn"]
        self.assertEqual(len(ev), 1)
        self.assertIn("710 Hollow structural sections Extension of time for SEF and Final Report China, Korea", ev[0]["text"])
        self.assertEqual(ev[0]["url"], "https://www.industry.gov.au/sites/default/files/atrc/public-record/2026-10/710-9.pdf")
        # 오래된 수집·수집 없음은 미확인(지난 줄은 유지)
        stale = w.run(cfg, now=NOW + dt.timedelta(days=3), previous=doc, get=get, sleep=lambda s: None, browser=b2)
        self.assertEqual(stale["pages"][0]["status"], "failed")
        # 호주 사건 공개기록(au-epr)이 수집에 없으면 미확인으로 표시하고 구역은 만들지 않는다
        chk = next(c for c in first["checks"] if c["source"] == "호주 ATRC 사건 공개기록(EPR)")
        self.assertEqual(chk["status"], "failed")
        self.assertNotIn("auEpr", first)
        # 수집에 있으면 구역을 만들고(첫 수집은 기준선), 다음 수집의 새 문서 줄을 이벤트로 낸다
        epr = "/australian-trade-remedies-commission/current-cases-and-electronic-public-record-epr"
        erows = [{"cells": ["list", "28", "1"]},
                 {"cells": ["case", "706", "Zinc coated (galvanised) steel", "706", "Investigation", "Korea, Vietnam", "SEF", "02/10/2026", "-"], "links": [f"{epr}/706"]},
                 {"cells": ["title", "706", "706 - Zinc coated (galvanised) steel from Korea, Vietnam", "22"]},
                 {"cells": ["doc", "706", "22", "Notice - TRN", "TRN 2026/141 - Extension of Time to Publish SEF and Final Report [pdf 270 KB]", "02/10/2026"]}]
        b3 = {"pages": [b1["pages"][0], {"id": "au-epr", "fetchedAt": (NOW - dt.timedelta(hours=15)).isoformat(), "rows": erows}]}
        base = w.run(cfg, now=NOW, get=get, sleep=lambda s: None, browser=b3)
        self.assertEqual(base["auEpr"]["cases"]["706"]["n"], 22)
        self.assertFalse([e for e in base["events"] if e["pageId"] == "au-epr"])
        more = erows + [{"cells": ["doc", "706", "23", "File Note", "Meeting with POSCO [pdf 1 KB]", NOW.strftime("%d/%m/%Y")], "links": ["/sites/default/files/x.pdf"]}]
        b4 = {"pages": [b2["pages"][0], {"id": "au-epr", "fetchedAt": (NOW + dt.timedelta(hours=9)).isoformat(), "rows": more}]}
        nxt = w.run(cfg, now=NOW + dt.timedelta(days=1), previous=base, get=get, sleep=lambda s: None, browser=b4)
        ev = [e for e in nxt["events"] if e["pageId"] == "au-epr"]
        self.assertEqual([(e["id"], e["tier"], e["companies"]) for e in ev], [("au-epr:706:doc:23", "A", ["포스코"])])
        self.assertFalse(any("industry.gov.au" in u for u in fetched))
        # 브라우저 문서를 못 읽은 실행(browser=None)은 직전 구역을 그대로 둔다
        kept = w.run(cfg, now=NOW + dt.timedelta(days=1, hours=1), previous=nxt, get=get, sleep=lambda s: None)
        self.assertEqual(kept["auEpr"], nxt["auEpr"])
        self.assertIn("시간 전", stale["pages"][0]["error"])
        self.assertTrue(stale["pages"][0]["lines"])
        none = w.run(cfg, now=NOW, get=get, sleep=lambda s: None, browser=None)
        self.assertIn("브라우저 수집 없음", none["pages"][0]["error"])

    def test_renumbered_table_rows_are_not_new_lines(self):
        # 인도 DGTR 10-28·10-31 실제: 한국 줄 6개 그대로인데 위에 새 사건이 끼어 일련번호만 밀림("3 - …"→"4 - …")
        page = {"id": "in-dgtr", "country": "인도", "label": "인도 DGTR 반덤핑 조사", "url": "https://www.dgtr.gov.in/en/anti-dumping-investigation-in-india"}
        ipa = "Ongoing Investigation Anti-dumping investigation concerning imports of Isopropyl Alcohol from the European Union, South Korea, Taiwan, and the United States of America"
        def page_html(*rows):
            return "<html><table>" + "".join(f"<tr><td>{n} - <a href='/en/case/{n}'>{t}</a></td></tr>" for n, t in rows) + "</table></html>"
        bodies = iter([page_html((3, ipa)), page_html((4, ipa)), page_html((4, ipa), (5, "Ongoing Investigation Anti-dumping investigation concerning imports of Acetone from the Republic of Korea"))])
        cfg = {"pages": [page], "taricSeeds": []}
        def get(url, **k):
            return R(200, next(bodies)) if "dgtr" in url else fake()(url, **k)
        first = w.run(cfg, now=NOW, get=get, sleep=lambda s: None)
        self.assertEqual(list(first["pages"][0]["lines"]), [ipa])  # 번호를 뗀 열쇠
        second = w.run(cfg, now=NOW + dt.timedelta(days=1), previous=first, get=get, sleep=lambda s: None)
        self.assertEqual([e for e in second["events"] if e["pageId"] == "in-dgtr"], [])
        third = w.run(cfg, now=NOW + dt.timedelta(days=2), previous=second, get=get, sleep=lambda s: None)
        ev = [e for e in third["events"] if e["pageId"] == "in-dgtr"]
        self.assertEqual(len(ev), 1)
        self.assertIn("Acetone", ev[0]["text"])
        self.assertFalse(ev[0]["text"][0].isdigit())
        # 번호 붙은 열쇠로 저장된 지난 실행과도 새 줄로 안 본다(배포 직후 첫 실행)
        old = {"pages": [dict(page, status="ok", parser=w.LINE_PARSER, lines={f"3 - {ipa}": "/en/case/3"})], "events": []}
        bodies2 = iter([page_html((4, ipa))])
        def get2(url, **k):
            return R(200, next(bodies2)) if "dgtr" in url else fake()(url, **k)
        doc = w.run(cfg, now=NOW, previous=old, get=get2, sleep=lambda s: None)
        self.assertEqual([e for e in doc["events"] if e["pageId"] == "in-dgtr"], [])

    def test_renumbered_repeats_already_stored_are_marked_not_deleted(self):
        page = {"id": "in-dgtr", "country": "인도", "label": "인도 DGTR 반덤핑 조사", "url": "https://www.dgtr.gov.in/x"}
        ipa = "Ongoing Investigation Anti-dumping investigation concerning imports of Isopropyl Alcohol from the European Union, South Korea"
        ev = lambda n, day: {"id": f"in-dgtr:{n} - {ipa}"[:89], "pageId": "in-dgtr", "country": "인도", "label": page["label"],  # noqa: E731
                             "text": f"{n} - {ipa}", "url": "https://www.dgtr.gov.in/x", "detectedAt": (NOW - dt.timedelta(days=day)).isoformat()}
        prev = {"pages": [dict(page, status="ok", parser=w.LINE_PARSER, lines={f"4 - {ipa}": None})], "events": [ev(3, 3), ev(4, 1)]}
        cfg = {"pages": [page], "taricSeeds": []}
        def get(url, **k):
            return R(200, f"<table><tr><td>4 - {ipa}</td></tr></table>") if "dgtr" in url else fake()(url, **k)
        doc = w.run(cfg, now=NOW, previous=prev, get=get, sleep=lambda s: None)
        got = sorted((e for e in doc["events"] if e["pageId"] == "in-dgtr"), key=lambda e: e["detectedAt"])
        self.assertEqual(len(got), 2)  # 지우지 않는다
        self.assertEqual((got[0].get("renumbered"), got[0].get("repeats")), (None, 1))
        self.assertTrue(got[1]["renumbered"])

    def test_serial_free_keeps_case_numbers_and_years(self):
        self.assertEqual(w.serial_free("12 - Ongoing Investigation X"), "Ongoing Investigation X")
        self.assertEqual(w.serial_free("3. Hot-rolled steel from Korea"), "Hot-rolled steel from Korea")
        self.assertEqual(w.serial_free("2026/143 [PDF 42.34 KB] 710 Hollow"), "2026/143 [PDF 42.34 KB] 710 Hollow")
        self.assertEqual(w.serial_free("2026 - Korea review"), "2026 - Korea review")
        self.assertEqual(w.serial_free("AD0012 Korea"), "AD0012 Korea")

    def test_disabled_page_is_not_fetched_or_counted_as_failure(self):
        cfg = {"pages": [dict(PAGES[0], disabled="주소 확인 전")], "taricSeeds": ["099843"]}
        seen = []
        def get(url, **k):
            seen.append(url)
            return fake()(url, **k)
        doc = w.run(cfg, now=NOW, get=get, sleep=lambda s: None)
        self.assertFalse(any("industry.gov.au" in u for u in seen))
        self.assertEqual(doc["pages"][0]["status"], "disabled")
        self.assertFalse(any(c["source"] == PAGES[0]["label"] for c in doc["checks"]))
        self.assertEqual(doc["status"], "complete")

    def test_timeout_is_retried_once(self):
        n = []
        class ReadTimeout(Exception):
            pass
        def get2(url, **k):
            if "industry.gov.au" in url:
                n.append(k.get("timeout"))
                if len(n) == 1:
                    raise ReadTimeout()
            return fake()(url, **k)
        doc = w.run({"pages": PAGES, "taricSeeds": []}, now=NOW, get=get2, sleep=lambda s: None)
        self.assertEqual(n, [60, 60])
        self.assertEqual(doc["pages"][0]["status"], "ok")


class LongRows(unittest.TestCase):
    PAGE = {"id": "my-miti", "country": "말레이시아", "label": "말레이시아 MITI 무역구제 사건 목록", "url": "https://traderemedies.miti.gov.my/public/investigation"}

    @staticmethod
    def page(*rows):
        return "<table>" + "".join(f"<tr><td>{p}</td><td>{c}</td><td>{d}</td><td><a href='/case/{i}'>View</a></td></tr>"
                                   for i, (p, c, d) in enumerate(rows)) + "</table>"

    LONG = ("Flat-Rolled Products of Iron or Non-Alloy Steel, of A Width of 600mm or More, Clad, Plated or Coated with Tin " * 4,
            "People's Republic of China; Republic of India; Japan; Republic of Korea", "11 May 2025 - 10 May 2030")
    SHORT = ("Cold Rolled Stainless Steel in Coils", "People's Republic of China; Republic of Korean; Chinese Taipei", "27 Jul 2023 - 26 Jul 2028")

    def test_long_row_is_kept_cut_and_marked(self):
        capped = set()
        lines = w.korea_lines(self.page(self.LONG, self.SHORT), capped=capped)
        self.assertEqual(len(lines), 2)  # 11-30 전에는 긴 줄(400자 넘음)이 통째로 빠졌다
        long_key = [k for k in lines if k.startswith("Flat-Rolled")][0]
        self.assertLessEqual(len(long_key), w.ROW_CAP)
        self.assertTrue(long_key.endswith("…"))
        self.assertEqual(capped, {long_key})
        self.assertEqual(lines[long_key], "/case/0")

    def test_old_baseline_without_long_rows_gives_no_false_new_line(self):
        now = dt.datetime(2026, 11, 30, 15, tzinfo=dt.timezone.utc)
        get = lambda raw: (lambda url, **k: type("R", (), {"status_code": 200, "text": raw, "content": raw.encode(), "headers": {}, "url": url})())  # noqa: E731
        short_only = {k: v for k, v in w.korea_lines(self.page(self.SHORT)).items()}
        prev = {"pages": [dict(self.PAGE, status="ok", lines=short_only, parser=w.LINE_PARSER)]}  # 긴 줄을 버리던 때의 기준선
        pages, ev = w.foreign_pages([self.PAGE], prev, now, get=get(self.page(self.LONG, self.SHORT)), sleep=lambda s: None)
        self.assertEqual(ev, [])
        self.assertEqual(pages[0]["rowCap"], w.ROW_CAP)
        self.assertEqual(len(pages[0]["lines"]), 2)
        # 다음 실행에서 진짜 새 긴 줄은 잡는다
        new_long = ("Hot Rolled Steel Plates " * 20, "Republic of Korea; Japan", "1 Dec 2026 - 30 Nov 2031")
        pages2, ev2 = w.foreign_pages([self.PAGE], {"pages": pages}, now + dt.timedelta(days=1),
                                      get=get(self.page(self.LONG, self.SHORT, new_long)), sleep=lambda s: None)
        self.assertEqual([e["text"][:24] for e in ev2], ["Hot Rolled Steel Plates "])
        self.assertTrue(ev2[0]["url"].endswith("/case/2"))


class TaiwanTables(unittest.TestCase):
    # 11-30 탐침(대만 관무서 近年調查案件) 모양 그대로: 품목명 <p> 다음 사건 표, 국가 칸은 rowspan으로 맨 윗줄에만
    RAW = ('<div><p>特定聚醯胺薄膜</p></div><table><tr><th>涉案國家</th><th>公告日期</th><th>摘要</th></tr>'
           '<tr><td rowspan="2"><p>中國大陸</p></td><td>115.11.24</td><td>延長傾銷最後認定期間至116.1.11</td></tr>'
           '<tr><td>115.6.1</td><td>傾銷初步調查認定</td></tr></table>'
           '<p>應訴申請表 odt檔案</p><p>冷軋扁軋非方向性電磁鋼品</p><table><tr><th>涉案國家</th><th>公告日期</th><th>摘要</th></tr>'
           '<tr><td rowspan="3"><p>韓國</p> <p>中國大陸</p></td><td>{top}</td><td>{what}</td></tr>'
           '<tr><td>115.9.15</td><td>傾銷最後調查認定</td></tr>'
           '<tr><td>115.1.19</td><td>傾銷問卷</td><td><a href="/x/q">韓國出口商問卷(中文版)</a></td></tr></table>')
    PAGE = {"id": "tw-ad-cases", "country": "대만", "label": "대만 관무서 반덤핑 조사 사건(近年調查案件)", "tableTitle": True,
            "url": "https://web.customs.gov.tw/singlehtml/717?cntId=cus1_79267_717", "pattern": "韓國|南韓|大韓民國|korea"}

    def test_rows_carry_the_case_title(self):
        import re
        raw = w.titled_tables(self.RAW.format(top="115.9.15", what="不接受涉案出口商所提具結"))
        lines = w.korea_lines(raw, re.compile(self.PAGE["pattern"], re.I))
        self.assertIn("冷軋扁軋非方向性電磁鋼品 — 韓國 中國大陸 115.9.15 不接受涉案出口商所提具結", lines)
        self.assertFalse(any("聚醯胺" in k for k in lines))  # 한국 없는 사건
        self.assertEqual(w.korea_lines(self.RAW.format(top="115.9.15", what="x"), re.compile("韓國")).get("冷軋扁軋非方向性電磁鋼品 — 韓國 中國大陸 115.9.15 x"), None)

    def test_a_new_step_on_a_korea_case_is_a_new_line(self):
        now = dt.datetime(2026, 11, 30, 15, tzinfo=dt.timezone.utc)
        mk = lambda raw: (lambda url, **k: type("R", (), {"status_code": 200, "text": raw, "content": raw.encode(), "headers": {}, "url": url})())  # noqa: E731
        first = self.RAW.format(top="115.9.15", what="不接受涉案出口商所提具結")
        pages, ev = w.foreign_pages([self.PAGE], None, now, get=mk(first), sleep=lambda s: None)
        self.assertEqual(ev, [])  # 첫 실행은 기준선
        nxt = first.replace('<tr><td rowspan="3"><p>韓國</p> <p>中國大陸</p></td><td>{}</td>'.format("115.9.15"),
                            '<tr><td rowspan="4"><p>韓國</p> <p>中國大陸</p></td><td>115.12.1</td><td>經濟部產業損害調查認定</td></tr><tr><td>115.9.15</td>')
        self.assertNotEqual(nxt, first)
        pages2, ev2 = w.foreign_pages([self.PAGE], {"pages": pages}, now + dt.timedelta(days=1), get=mk(nxt), sleep=lambda s: None)
        self.assertEqual([e["text"] for e in ev2], ["冷軋扁軋非方向性電磁鋼品 — 韓國 中國大陸 115.12.1 經濟部產業損害調查認定"])

    def test_robots_blocked_attachment_link_is_not_the_event_link(self):
        now = dt.datetime(2026, 11, 30, 15, tzinfo=dt.timezone.utc)
        mk = lambda raw: (lambda url, **k: type("R", (), {"status_code": 200, "text": raw, "content": raw.encode(), "headers": {}, "url": url})())  # noqa: E731
        page = dict(self.PAGE, skipHref=r"^https?://web\.customs\.gov\.tw/download/")
        first = self.RAW.format(top="115.9.15", what="x")
        pages, _ = w.foreign_pages([page], None, now, get=mk(first), sleep=lambda s: None)
        nxt = self.RAW.format(top="115.12.1", what='<a href="/download/abc">台財關字第1151099999號公告</a>')
        _, ev = w.foreign_pages([page], {"pages": pages}, now + dt.timedelta(days=1), get=mk(nxt), sleep=lambda s: None)
        self.assertEqual([e["url"] for e in ev if "115.12.1" in e["text"]], [page["url"]])


class FederalRegister232(unittest.TestCase):
    PAGE = {"id": "us-232", "country": "미국", "label": "미국 관보 232조", "via": "fr-232", "url": "https://www.federalregister.gov/documents/search"}

    @staticmethod
    def get(docs, pi=()):
        def g(url, params=None, **k):
            if url == w.PI_API:
                return type("R", (), {"status_code": 200, "json": lambda self=None: {"count": len(pi), "results": list(pi)}})()
            assert ("conditions[term]", '"Section 232"') in params
            return type("R", (), {"status_code": 200, "json": lambda self=None: {"count": len(docs), "results": docs}})()
        return g

    DOCS = [  # 11-30 탐침에서 본 모양
        {"title": "Adjusting Imports of Robotics, Industrial Machinery, and Their Parts and Components Into the United States", "type": "Presidential Document",
         "publication_date": "2026-11-02", "agency_names": ["Executive Office of the President"], "html_url": "https://www.federalregister.gov/d/2026-1"},
        {"title": "Measures To Restrict Stockpiling of Polysilicon and Polysilicon Derivatives Under Proclamation 11052", "type": "Rule",
         "publication_date": "2026-09-24", "agency_names": ["Commerce Department", "Industry and Security Bureau"], "html_url": "https://www.federalregister.gov/d/2026-2"},
        {"title": "Foreign-Trade Zone (FTZ) 62, Notification of Proposed Production Activity; Penn Aluminum International, LLC", "type": "Notice",
         "publication_date": "2026-11-13", "agency_names": ["Commerce Department", "Foreign-Trade Zones Board"], "html_url": "https://www.federalregister.gov/d/2026-3"},
        {"title": "Agency Information Collection Activities; Submission to the Office of Management and Budget (OMB)", "type": "Notice",
         "publication_date": "2026-11-06", "agency_names": ["Commerce Department", "Industry and Security Bureau"], "html_url": "https://www.federalregister.gov/d/2026-4"},
        {"title": "Low-Value Shipments", "type": "Proposed Rule", "publication_date": "2026-10-08",
         "agency_names": ["Homeland Security Department", "U.S. Customs and Border Protection"], "html_url": "https://www.federalregister.gov/d/2026-5"},
    ]

    def test_presidential_and_bis_documents_only_and_first_run_baseline(self):
        now = dt.datetime(2026, 11, 30, 15, tzinfo=dt.timezone.utc)
        pages, ev = w.foreign_pages([self.PAGE], None, now, get=self.get(self.DOCS), sleep=lambda s: None)
        self.assertEqual(ev, [])
        self.assertEqual(sorted(pages[0]["lines"]), [
            "2026-09-24 미국 관보 규칙 — Measures To Restrict Stockpiling of Polysilicon and Polysilicon Derivatives Under Proclamation 11052 (상무부 BIS)",
            "2026-11-02 미국 관보 대통령 포고문·명령 — Adjusting Imports of Robotics, Industrial Machinery, and Their Parts and Components Into the United States (대통령)"])
        new = {"title": "Adjusting Imports of Electrical Transformers and Their Parts Into the United States", "type": "Presidential Document",
               "publication_date": "2026-12-03", "agency_names": ["Executive Office of the President"], "html_url": "https://www.federalregister.gov/d/2026-9"}
        _, ev2 = w.foreign_pages([self.PAGE], {"pages": pages}, now + dt.timedelta(days=3), get=self.get([new] + self.DOCS), sleep=lambda s: None)
        self.assertEqual([e["url"] for e in ev2], ["https://www.federalregister.gov/d/2026-9"])
        self.assertTrue(ev2[0]["text"].startswith("2026-12-03 미국 관보 대통령 포고문·명령 — Adjusting Imports of Electrical Transformers"))


    def test_public_inspection_232_documents_come_early_and_alert_once_12_06(self):
        # 12-06: 폴리실리콘 232조 HTSUS 정정 고시(2026-24712)는 12-02 17:10(미 동부) 사전 공개본에 올랐는데 문서 API 목록에는 12-06에야 떴다
        now = dt.datetime(2026, 12, 2, 23, 0, tzinfo=dt.timezone.utc)
        pages, _ = w.foreign_pages([self.PAGE], None, now, get=self.get(self.DOCS), sleep=lambda s: None)   # 기준선
        poly = {"document_number": "2026-24712", "type": "Notice", "publication_date": "2026-12-07", "filed_at": "2026-12-02T17:10:00.000-05:00",
                "title": "Harmonized Tariff Schedule of the United States: Clarifications for Duties Imposed by Presidential Proclamation 11052",
                "html_url": "https://www.federalregister.gov/public-inspection/2026-24712/clarifications",
                "agencies": [{"name": "Industry and Security Bureau", "slug": "industry-and-security-bureau"}]}
        entity = {**poly, "document_number": "2026-24713", "title": "Additions to the Entity List"}                  # 수출 통제 — 232조 아님
        hrs = {**poly, "document_number": "2026-24664", "title": "Antidumping or Countervailing Duty Investigations, Orders, or Reviews: Hot-Rolled Steel",
               "agencies": [{"slug": "international-trade-administration"}]}                                         # 반덤핑 — 다른 감시
        pages2, ev = w.foreign_pages([self.PAGE], {"pages": pages}, now + dt.timedelta(hours=1), get=self.get(self.DOCS, [poly, entity, hrs]), sleep=lambda s: None)
        self.assertEqual([e["text"] for e in ev], ["2026-12-07 미국 관보 고시 — Harmonized Tariff Schedule of the United States: Clarifications for Duties "
                                                   "Imposed by Presidential Proclamation 11052 (상무부 BIS · 사전 공개본 12-02 17:10 미 동부 제출)"])
        self.assertEqual(pages2[0]["status"], "ok")
        # 게재: 문서 API에 다른 제목으로 뜨면 사전 공개본 줄 이름을 이어 받는다 — 알림은 다시 안 나고 주소만 게재본으로
        pub = {"title": "Notice of Clarifications to the Harmonized Tariff Schedule of the United States for Duties Imposed by Presidential Proclamation 11052",
               "type": "Notice", "publication_date": "2026-12-07", "agency_names": ["Commerce Department", "Industry and Security Bureau"],
               "html_url": "https://www.federalregister.gov/documents/2026/12/07/2026-24712/notice-of-clarifications", "document_number": "2026-24712"}
        pages3, ev3 = w.foreign_pages([self.PAGE], {"pages": pages2}, now + dt.timedelta(days=4), get=self.get([pub] + self.DOCS, [poly]), sleep=lambda s: None)
        self.assertEqual(ev3, [])
        self.assertIn("https://www.federalregister.gov/documents/2026/12/07/2026-24712/notice-of-clarifications", pages3[0]["lines"].values())
        self.assertEqual(sum("2026-24712" in str(u) for u in pages3[0]["lines"].values()), 1)
        # 사전 공개본만 못 읽으면 '일부'(문서 API 줄은 그대로)
        def bad(url, params=None, **k):
            if url == w.PI_API:
                return type("R", (), {"status_code": 503})()
            return self.get(self.DOCS)(url, params)
        pages4, _ = w.foreign_pages([self.PAGE], {"pages": pages3}, now + dt.timedelta(days=5), get=bad, sleep=lambda s: None)
        self.assertEqual((pages4[0]["status"], pages4[0]["error"]), ("partial", "사전 공개본 HTTP 503"))


class CanadaGazette(unittest.TestCase):
    PAGE = {"id": "ca-gazette", "country": "캐나다", "label": "캐나다 관보 2부", "via": "ca-gazette", "url": "https://gazette.gc.ca/rp-pr/p2/index-eng.html"}

    @staticmethod
    def site(issues):
        # 11-30 확인한 모양: 연도 목록 = 호 링크, 호 목차 = 명령 제목 링크(sor-dors###-eng.html)
        year = "<ul>" + "".join(f'<li><a href="https://gazette.gc.ca/rp-pr/p2/2026/{d}/html/index-eng.html">Part II, volume 160</a></li>' for d in issues) + "</ul>"
        def get(url, **k):
            if url.endswith("/p2/2026/index-eng.html"):
                body = year
            else:
                d = url.split("/p2/2026/")[1][:10]
                body = "<nav><a href='/x'>Steel industry news</a></nav><main><ul>" + "".join(
                    f'<li><a href="sor-dors{n}-eng.html">{t}</a> — SOR/2026-{n}</li>' for n, t in issues[d]) + "</ul></main>"
            return type("R", (), {"status_code": 200, "text": body, "content": body.encode(), "headers": {}, "url": url})()
        return get

    def test_steel_orders_in_the_latest_issues(self):
        now = dt.datetime(2026, 11, 30, 15, tzinfo=dt.timezone.utc)
        issues = {"2026-11-18": [(235, "United States Surtax Remission Order (2025) — Order Amending the Customs Tariff"), (234, "Regulations Amending the Special Economic Measures (Iran) Regulations")],
                  "2026-11-04": [(220, "Order Amending the Steel Derivative Goods Surtax Order")],
                  "2026-07-01": [(119, "Order Amending the Order Imposing a Surtax on the Importation of Certain Steel Goods")]}
        pages, ev = w.foreign_pages([self.PAGE], None, now, get=self.site(issues), sleep=lambda s: None)
        self.assertEqual(ev, [])                                  # 첫 실행은 기준선
        self.assertEqual(list(pages[0]["lines"]), ["2026-11-04 캐나다 관보 2부 — Order Amending the Steel Derivative Goods Surtax Order — SOR/2026-220"])  # 최근 두 호만, 미국 보복관세·제재는 뺌
        self.assertEqual(pages[0]["lines"][list(pages[0]["lines"])[0]], "https://gazette.gc.ca/rp-pr/p2/2026/2026-11-04/html/sor-dors220-eng.html")
        issues["2026-12-02"] = [(240, "Order Amending the Order Imposing a Surtax on the Importation of Certain Steel Goods (Korea quota)")]
        pages2, ev2 = w.foreign_pages([self.PAGE], {"pages": pages}, now + dt.timedelta(days=3), get=self.site(issues), sleep=lambda s: None)
        self.assertEqual([e["url"] for e in ev2], ["https://gazette.gc.ca/rp-pr/p2/2026/2026-12-02/html/sor-dors240-eng.html"])
        self.assertTrue(ev2[0]["text"].startswith("2026-12-02 캐나다 관보 2부 — Order Amending the Order Imposing a Surtax"))


class RelayPages(unittest.TestCase):
    def test_every_relay_page_host_is_allowed_on_both_sides(self):
        import json
        import re
        from urllib.parse import urlparse
        import private_store
        root = Path(__file__).resolve().parents[1]
        pages = json.loads((root / "data" / "trade_remedy_pages.json").read_text())["pages"]
        worker = set(re.findall(r"'([a-z0-9.-]+)'", re.search(r"RELAY_HOSTS = new Set\(\[(.*?)\]\)", (root / "cloudflare" / "screen.mjs").read_text()).group(1)))
        relay = [urlparse(p["url"]).hostname for p in pages if p.get("via") == "relay"]
        self.assertIn("www.gov.br", relay)  # 11-30 브라질 경제부 목록
        for host in relay:
            self.assertIn(host, private_store.RELAY_HOSTS)
            self.assertIn(host, worker)

    def test_malaysia_miti_can_fall_back_to_the_relay_12_22(self):
        # 12-22: MITI 목록이 12-21 07:41부터 GitHub에서 5회 연속 ConnectTimeout — 직접 두 번 실패 때 중계로 한 번 더(양쪽 허용 목록 모두)
        import json
        import re
        from urllib.parse import urlparse
        import private_store
        root = Path(__file__).resolve().parents[1]
        page = next(p for p in json.loads((root / "data" / "trade_remedy_pages.json").read_text())["pages"] if p["id"] == "my-miti")
        worker = set(re.findall(r"'([a-z0-9.-]+)'", re.search(r"RELAY_HOSTS = new Set\(\[(.*?)\]\)", (root / "cloudflare" / "screen.mjs").read_text()).group(1)))
        host = urlparse(page["url"]).hostname
        self.assertNotEqual(page.get("via"), "relay")   # 평소엔 직접 — 중계는 연결 실패 때만
        self.assertIn(host, private_store.RELAY_HOSTS)
        self.assertIn(host, worker)


class MexicoGazette(unittest.TestCase):
    def test_index_lines_korea_and_tariff_schedule_only(self):
        import json
        import re
        page = next(p for p in json.loads((Path(__file__).resolve().parents[1] / "data" / "trade_remedy_pages.json").read_text())["pages"] if p["id"] == "mx-dof")
        # 11-30 탐침: SIDOF 첫 화면 = 그날 목차, 같은 제목이 링크 두 개로
        raw = ('<div><h3>SECRETARIA DE ECONOMIA</h3><ul>'
               '<li><a href="/notas/5805623">Resolución final del procedimiento administrativo de revisión de las cuotas compensatorias impuestas a las importaciones de aceros planos recubiertos originarias de la República Socialista de Vietnam</a></li>'
               '<li><a href="/notas/5805815">Resolución final del procedimiento administrativo de revisión de las cuotas compensatorias impuestas a las importaciones de aceros planos recubiertos originarias de la República Socialista de Vietnam</a></li>'
               '<li><a href="/notas/5806001">Resolución preliminar del procedimiento administrativo de investigación antidumping sobre las importaciones de placa de acero originarias de la República de Corea</a></li>'
               '<li><a href="/notas/5806002">Decreto por el que se modifica la Tarifa de la Ley de los Impuestos Generales de Importación y de Exportación</a></li>'
               # 12-06: 종교 단체 등록 공고(단독 데스크 B로 떴다)
               '<li><a href="/notas/5806327">Aviso por el que se da a conocer el extracto de la solicitud de registro constitutivo como asociación religiosa que presentó el C. Yong Jin Park y firmantes de la agrupación denominada Iglesia Presbiteriana Coreana de Monterrey.</a></li>'
               '</ul></div>')
        lines = w.keyed(w.korea_lines(raw, re.compile(page["pattern"], re.I)))
        self.assertEqual(sorted(lines.values()), ["/notas/5806001", "/notas/5806002"])


class PagePattern(unittest.TestCase):
    def test_vietnamese_word_for_korea(self):
        import re
        raw = ('<ul><li><a href="/tin/1">Khởi xướng điều tra chống bán phá giá thép mạ từ Trung Quốc và Hàn Quốc</a></li>'
               '<li><a href="/tin/2">Hội thảo về phòng vệ thương mại</a></li></ul>')
        lines = w.korea_lines(raw, re.compile("hàn quốc|korea", re.I))
        self.assertEqual(list(lines), ["Khởi xướng điều tra chống bán phá giá thép mạ từ Trung Quốc và Hàn Quốc"])
        self.assertEqual(w.korea_lines(raw), {})  # 기본 'korea'로는 안 잡힌다
        uk = '<table><tr><td><a href="/public/case/AD0099/">Case Hot-rolled steel plate from South Korea</a></td><td>Initiated</td></tr></table>'
        self.assertTrue(any("Hot-rolled steel plate from South Korea" in k for k in w.korea_lines(uk)))


# 관보 원문(raw text) 표 — 2026-10-08 도금강판 상계관세·반덤핑 예비, 2026-05-14 반덤핑 최종, 2026-08-14 변압기 반덤핑 최종(줄 그대로)
CORE_CVD_PRELIM = """Preliminary Results of Review
------------------------------------------------------------------------
Subsidy rate
Company (percent ad
valorem)
------------------------------------------------------------------------
Hyundai Steel Company \\12\\.............................. 0.58
KG Dongbu Steel Co., Ltd.\\13\\........................... 4.82
Companies Not Selected for Individual Review \\14\\....... 2.22
------------------------------------------------------------------------
Disclosure
Appendix II
Non-Selected Companies Under Review
1. POSCO
2. POSCO International
3. POSCO Coated & Color Steel Co., Ltd.
4. POSCO Steeleon Co., Ltd.
5. SeAH Coated Metal
6. SeAH Steel Corporation
7. TCC Steel Corp.
[FR Doc. 2026-20699 Filed 10-7-26; 8:45 am]
"""
CORE_AD_PRELIM = """Preliminary Results
We preliminarily determine the following weighted-average dumping
margins for the period July 1, 2024, through June 30, 2025:
------------------------------------------------------------------------
Weighted-
average
Exporter/producer dumping
margin
(percent)
------------------------------------------------------------------------
KG Dongbu Steel Co., Ltd.................................... 23.40
Dongkuk Coated Metal Co., Ltd./Aju Steel Co., Ltd........... 19.43
Companies Not Selected for Individual Review \\12\\........... 20.58
------------------------------------------------------------------------
Disclosure
For companies not selected for individual examination, we assign the rate above.
Appendix I
List of Topics Discussed in the Preliminary Decision Memorandum
I. Summary
Appendix II
Review-Specific Rate Applicable to Companies Not Selected for
Individual Review
1. Hyundai Steel Company
2. POSCO
3. POSCO International Corporation
4. SeAH Coated Metal
5. SeAH Steel Corporation
Appendix III
Companies With No Reviewable Entries
1. Dongbu Incheon Steel Co., Ltd.
2. Dongkuk Steel Mill Co., Ltd.
3. POSCO Coated & Color Steel Co., Ltd.
4. TCC Steel Corp.
[FR Doc. 2026-20698 Filed 10-7-26; 8:45 am]
BILLING CODE 3510-DS-P
"""
LINE_PIPE = """Commerce is amending its Amended Final Determination and its antidumping duty Order with
respect to SeAH Steel Corporation (SeAH) and all other producers and exporters. The revised
estimated weighted-average dumping margins are as follows:
------------------------------------------------------------------------
Weighted-
average
Exporter or producer dumping
margin
(percent)
------------------------------------------------------------------------
SeAH........................................................ 4.55
All Others.................................................. 5.39
------------------------------------------------------------------------
"""
CORE_AD_FINAL = """Final Results of Review
------------------------------------------------------------------------
Weighted-
average
Exporter/producer \\6\\ dumping
margin
(percent)
------------------------------------------------------------------------
Dongbu Incheon Steel Co., Ltd............................... 0.00
Dongkuk Coated Metal Co., Ltd............................... 0.00
Dongkuk Steel Mill Co., Ltd................................. 0.00
Hyundai Steel Company....................................... 0.00
KG Steel Corporation; KG Dongbu Steel Co., Ltd.............. 0.00
POSCO....................................................... 0.00
POSCO International Corporation............................. 0.00
POSCO STEELEON Co., Ltd..................................... 0.00
SeAH Coated Metal Corporation............................... 0.00
SeAH Steel Corporation...................................... 0.00
------------------------------------------------------------------------
[[Page 27253]]
Disclosure
"""
LPT = """------------------------------------------------------------------------
Weighted-
average
Producer/exporter dumping
margin
(percent)
------------------------------------------------------------------------
HD Hyundai Electric Co., Ltd............................... 0.00
Iljin Electric Co., Ltd.................................... 0.00
LS Electric Co., Ltd....................................... 4.32
Hyosung Heavy Industries Corporation....................... 4.32
------------------------------------------------------------------------
"""
CORE_AD_TITLE = "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Preliminary Results and Rescission, in Part, of Antidumping Duty Administrative Review; 2024-2025"


# 12-07 운영: 유정용 강관 2024-2025 연례 재심 예비 사전 공개본(2026-24848) — 표가 세로로 풀려 '세율 표 못 읽음'이었다(세아제강 0.00%)
PI_OCTG = """BILLING CODE: 3510-DS-P
DEPARTMENT OF COMMERCE
International Trade Administration
[A-580-870]
Certain Oil Country Tubular Goods from the Republic of Korea: Preliminary Results and
Rescission, in Part, of Antidumping Duty Administrative Review; 2024-2025
On July 27, 2026, Commerce selected ILJIN Steel Corporation (ILJIN) and SeAH Steel Corporation (SeAH) as the mandatory respondents in this review.
Preliminary Results of Review
As a result of this review, we preliminarily determine the following estimated weightedaverage dumping margins exists for the period September 1, 2024, through August 31, 2025:
Producer/Exporter
ILJIN Steel Corporation
SeAH Steel Corporation
Review-Specific Rate for Non-Examined Companies*

Weighted-Average Dumping
Margin (percent)
1.22
0.00
1.22

* The exporters or producers not selected for individual review are listed in Appendix II.
Disclosure
The cash deposit rate for all other manufacturers or exporters will continue to be 5.24 percent, the all-others rate established in the LTFV investigation.
Appendix II
Review-Specific Rate Applicable to Companies Not Selected for Individual Review
1. AJU Besteel Co., Ltd.
2. Husteel Co., Ltd.
3. Hyundai Steel Pipe Co., Ltd.21
4. NEXTEEL Co. Ltd.
21 Commerce has previously found Hyundai Steel Pipe Co., Ltd. is the successor-in-interest to Hyundai Steel Company.
Appendix III
Companies for which the Administrative Review is Rescinded
1. Dong-A Steel Co., Ltd.
2. POSCO International Corporation
[FR Doc. 2026-24848 Filed: 12/7/2026 8:45 am; Publication Date: 12/8/2026]
"""


class PiFirst(unittest.TestCase):
    def test_public_inspection_rows_get_the_prior_budget_first_12_08(self):
        docs = {"A-580-878": [
                    {"title": CORE_AD_TITLE, "publication_date": "2026-10-08", "document_number": "2026-20698", "raw_text_url": "https://x/full_text/2026-20698.txt"},
                    {"title": "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Final Results and Rescission, in Part, of Antidumping Duty Administrative Review; 2023-2024",
                     "publication_date": "2026-05-14", "document_number": "2026-09691", "html_url": "https://g", "raw_text_url": "https://x/full_text/2026-09691.txt"}],
                "A-580-870": [
                    {"title": "Certain Oil Country Tubular Goods From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024",
                     "publication_date": "2026-09-24", "document_number": "2026-19529", "html_url": "https://h", "raw_text_url": "https://x/full_text/2026-19529.txt"}]}
        bodies = {"2026-20698": CORE_AD_PRELIM, "2026-09691": CORE_AD_FINAL, "2026-19529": OCTG_FINAL_2324, "pi-24848": PI_OCTG}

        def get(url, params=None, headers=None, timeout=None):
            if url == w.FR_API:
                p = dict(params or [])
                if "conditions[docket_id]" in p:
                    return R(body={"results": docs.get(p["conditions[docket_id]"], [])})
                return R(body={"results": [{"title": CORE_AD_TITLE, "publication_date": "2026-10-08", "html_url": "https://b", "document_number": "2026-20698",
                                            "agencies": [{"name": "International Trade Administration"}], "raw_text_url": "https://x/full_text/2026-20698.txt",
                                            "docket_ids": ["A-580-878"]}]})
            key = url.rsplit("/", 1)[1].replace(".txt", "")
            return R(text=bodies[key]) if key in bodies else R(404)
        pi = [{"title": "Certain Oil Country Tubular Goods from the Republic of Korea", "publication_date": "2026-12-08", "html_url": "https://pi",
               "document_number": "2026-24848", "agencies": [{"name": "International Trade Administration"}], "raw_text_url": "https://x/pi/pi-24848.txt",
               "docket_ids": [], "pi": True, "filed_at": "2026-12-07T08:45:00.000-05:00"}]
        saved, real_budget = w.pi_documents, w.PRIOR_BUDGET
        try:
            w.pi_documents = lambda get, have, **_: (pi, None)
            w.PRIOR_BUDGET = 1
            rows, err, _ = w.federal_register(NOW, None, get=get, sleep=lambda s: None)
        finally:
            w.pi_documents, w.PRIOR_BUDGET = saved, real_budget
        octg = next(x for x in rows if x["id"] == "fr:2026-24848")
        core = next(x for x in rows if x["id"] == "fr:2026-20698")
        self.assertEqual((octg["dockets"], octg["prior"]["final"]["rates"].get("세아제강")), (["A-580-870"], 9.8))   # 한도 1을 사전 공개본이 먼저 썼다
        self.assertNotIn("prior", core)
        self.assertEqual([c["company"] for c in octg["rateChange"]], ["세아제강", "현대제철"])


class GovinfoAfterBlock(unittest.TestCase):
    def test_published_bodies_keep_coming_from_govinfo_after_federal_register_block_12_08(self):
        a = "https://www.federalregister.gov/documents/full_text/text/2026/10/07/2026-10001.txt"
        b = "https://www.federalregister.gov/documents/full_text/text/2026/10/08/2026-20698.txt"
        blocked = "Federal Register :: Request Access\nYour request has been flagged as potentially automated."
        calls = []

        class Page:
            def __init__(self, text, url):
                self.status_code, self.text, self.url = 200, text, url

        def get(url, params=None, headers=None, timeout=None):
            calls.append(url)
            if url == w.FR_API:
                p = dict(params or [])
                if "conditions[docket_id]" in p:
                    return R(body={"results": []})
                return R(body={"results": [
                    {"title": CORE_AD_TITLE.replace("Corrosion-Resistant", "Cold-Rolled"), "publication_date": "2026-10-07", "document_number": "2026-10001",
                     "html_url": "https://a", "raw_text_url": a, "agencies": [{"name": "International Trade Administration"}]},
                    {"title": CORE_AD_TITLE, "publication_date": "2026-10-08", "document_number": "2026-20698", "html_url": "https://b", "raw_text_url": b,
                     "agencies": [{"name": "International Trade Administration"}], "docket_ids": ["A-580-878"]}]})
            if url == w.govinfo_of(b):
                return R(text="[FR Doc No: 2026-20698]\n" + CORE_AD_PRELIM)
            if url == w.govinfo_of(a):
                return R(404)                                                        # govinfo에 아직 없음 → 연방관보 → 확인 화면
            if "federalregister.gov" in url:
                return Page(blocked, "https://unblock.federalregister.gov/")
            return R(404)
        try:
            rows, err, _ = w.federal_register(NOW, None, get=get, sleep=lambda s: None)
        finally:
            blocked_after, w.FR_STATE["blocked"] = w.FR_STATE["blocked"], False
        self.assertTrue(blocked_after)
        row = next(x for x in rows if x["id"] == "fr:2026-20698")
        self.assertEqual(row["rateTable"]["rates"]["KG스틸"]["rate"], 23.4)            # 확인 화면 뒤에도 govinfo 본문은 읽었다
        self.assertIn("GPO govinfo 공식판으로 읽음", err)
        self.assertEqual([u for u in calls if "federalregister.gov/documents" in u], [a])   # 연방관보 본문 주소는 한 번만(그 뒤엔 안 부름)


class TextDecoding(unittest.TestCase):
    def setUp(self):
        w.FR_STATE["blocked"] = False

    def test_plain_text_without_charset_is_read_as_utf8_12_08(self):
        class Raw:
            status_code, encoding, url = 200, "ISO-8859-1", "https://www.federalregister.gov/public-inspection/raw_text/202/624/861.txt"
            content = "Welded Line Pipe from the Republic of Korea and the Republic of Türkiye".encode("utf-8")
            text = content.decode("latin-1")
        self.assertEqual(w.get_text(Raw.url, get=lambda *a, **k: Raw())[0], "Welded Line Pipe from the Republic of Korea and the Republic of Türkiye")
        self.assertEqual(w.unmojibake("Republic of TÃ¼rkiye: Continuation"), "Republic of Türkiye: Continuation")   # 저장된 제목
        self.assertEqual(w.unmojibake("Certain Steel Nails"), "Certain Steel Nails")


class GovinfoBodies(unittest.TestCase):
    """12-08: 게재된 관보 문서 본문은 GPO govinfo 공식판에서 먼저 — 연방관보 API 밖 주소에 확인 화면이 떴다."""
    FR = "https://www.federalregister.gov/documents/full_text/text/2026/09/24/2026-19529.txt"
    GI = "https://www.govinfo.gov/content/pkg/FR-2026-09-24/html/2026-19529.htm"

    def setUp(self):
        w.FR_STATE["blocked"] = False   # 한 실행 안의 상태 — 시험끼리 섞이지 않게

    def test_published_body_comes_from_govinfo_then_federal_register_12_08(self):
        self.assertEqual(w.govinfo_of(self.FR), self.GI)
        self.assertIsNone(w.govinfo_of("https://www.federalregister.gov/public-inspection/raw_text/202/624/848.txt"))   # 사전 공개본은 관보에만
        calls = []

        def ok(url, params=None, headers=None, timeout=None):
            calls.append(url)
            return R(text="<html><body><pre>[FR Doc No: 2026-19529] Final Results</pre></body></html>") if url == self.GI else R(500)
        self.assertEqual(w.get_text(self.FR, get=ok)[0][:30], "<html><body><pre>[FR Doc No: 2")
        self.assertEqual(calls, [self.GI])                                              # 연방관보는 안 부른다
        calls.clear()

        def missing(url, params=None, headers=None, timeout=None):
            calls.append(url)
            return R(404) if url == self.GI else R(text="[FR Doc 2026-19529] body")
        self.assertEqual(w.get_text(self.FR, get=missing), ("[FR Doc 2026-19529] body", None))
        self.assertEqual(calls, [self.GI, self.FR])                                     # govinfo에 아직 없으면 연방관보 한 번
        calls.clear()

        def odd(url, params=None, headers=None, timeout=None):
            calls.append(url)
            return R(text="<html>Page not found</html>") if url == self.GI else R(text="[FR Doc 2026-19529] body")
        self.assertEqual(w.get_text(self.FR, get=odd)[0], "[FR Doc 2026-19529] body")  # govinfo 응답에 관보 문서 표지가 없으면 쓰지 않는다


class DeMinimisRow(unittest.TestCase):
    def test_rate_with_de_minimis_note_is_read_12_19(self):
        # 12-19 화면: 유정용 강관 상계관세 예비(2026-25375)가 '세율 표 못 읽음' — 세율 뒤 '(de minimis).'가 붙은 줄
        body = ("Preliminary Results of Review\n"
                "------------------------------------------------------------------------\n"
                "                                          Subsidy rate (percent ad\n"
                "                Company                           valorem)\n"
                "------------------------------------------------------------------------\n"
                "SeAH Steel Corporation *.................. 0.25 (de minimis).\n"
                "------------------------------------------------------------------------\n"
                "* Commerce finds the following company to be cross-owned with SeAH Steel Corporation: Pusan Coil Center.\n")
        self.assertEqual(w.rate_rows(body), [("SeAH Steel Corporation", 0.25)])
        t = w.rate_table(body, "Oil Country Tubular Goods From the Republic of Korea: Preliminary Results and Rescission, in Part, of Countervailing Duty Administrative Review; 2024")
        self.assertEqual({c: v["rate"] for c, v in t["rates"].items()}, {"세아제강": 0.25})
        self.assertIsNone(w.RATE_ROW.match("Hyundai Steel Company....... 0.66 Determination"))   # 숫자 뒤 다른 낱말은 여전히 표 줄 아님


class PiColumnRates(unittest.TestCase):
    def test_vertical_table_in_public_inspection_text_12_07(self):
        self.assertEqual(w.rate_rows(PI_OCTG), [])                                    # 점선 줄 없음 — 예전에는 여기서 끝
        self.assertEqual(w.column_rows(PI_OCTG), [("ILJIN Steel Corporation", 1.22), ("SeAH Steel Corporation", 0.0),
                                                  ("Review-Specific Rate for Non-Examined Companies", 1.22)])
        t = w.rate_table(PI_OCTG, "Certain Oil Country Tubular Goods from the Republic of Korea: Preliminary Results … Antidumping Duty Administrative Review")
        self.assertEqual((t["rows"], t["othersRate"], t["v"]), (3, 1.22, w.RATE_RULES))
        self.assertEqual({c: (v["rate"], v["via"]) for c, v in t["rates"].items()}, {"세아제강": (0.0, "표"), "현대제철": (1.22, "비선정")})
        # 12-19: 비선정 부록에는 현대스틸파이프(현대제철 승계 법인)만 있다 — '현대제철 자회사 현대스틸파이프'로 적는다(각주 줄의 'Hyundai Steel Company'는 업체 줄이 아님)
        self.assertEqual(t["rates"]["현대제철"].get("affiliate"), "현대스틸파이프")
        self.assertEqual(w.nonselected_items(PI_OCTG), ["1. AJU Besteel Co., Ltd.", "2. Husteel Co., Ltd.", "3. Hyundai Steel Pipe Co., Ltd.21", "4. NEXTEEL Co. Ltd."])
        # 본사 줄도 부록에 있으면(2023-2024 최종) 본사 그대로
        fin = w.rate_table(OCTG_FINAL_2324, "Certain Oil Country Tubular Goods From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024")
        self.assertNotIn("affiliate", fin["rates"]["현대제철"])
        # 12-08: 같은 고시의 출입처 아닌 한국 업체 — 보도 대조 이름(뉴스필드 「…일진제강…'1.22% 덤핑' 예비판정」)
        self.assertEqual(t["peers"][0], "일진제강")
        self.assertEqual(w.peers("NEXTEEL Co., Ltd. and Husteel Co., Ltd.; SeAH Steel Corporation; POSCO International Corporation"),
                         ["넥스틸", "휴스틸", "포스코인터내셔널"])
        self.assertEqual(w.peers("SeAH Steel Corporation and Hyundai Steel Company"), [])          # 출입처만 있으면 없음
        # 직전 최종(9.80%)과 견주면 크게 바뀐 세율로 잡힌다
        row = {"id": "fr:2026-24848", "title": "Certain Oil Country Tubular Goods from the Republic of Korea: Preliminary Results and Rescission, in Part, of Antidumping Duty Administrative Review; 2024-2025",
               "rateTable": t, "prior": {"final": {"rates": {"세아제강": 9.8}, "othersRate": 19.87}}}
        self.assertEqual(w.rate_change(row), [("세아제강", 0.0, 9.8), ("현대제철", 1.22, 19.87)])

    def test_other_vertical_shapes_and_no_guessing(self):
        alt = "Exporter/Producer\nWeighted-Average Dumping Margin (percent)\nHyundai Steel Company; Hyundai Steel Pipe Co., Ltd.\n4.20\nSeAH Steel Corporation\n0.00\nDisclosure\n"
        self.assertEqual(w.column_rows(alt), [("Hyundai Steel Company; Hyundai Steel Pipe Co., Ltd", 4.2), ("SeAH Steel Corporation", 0.0)])
        cvd = "Company\nSubsidy Rate\n(percent ad valorem)\nPOSCO\nHyundai Steel Company and\nHyundai Steel Pipe Co., Ltd.\n1.23\n0.55\nDisclosure\n"
        self.assertEqual(w.column_rows(cvd), [("POSCO", 1.23), ("Hyundai Steel Company and Hyundai Steel Pipe Co., Ltd", 0.55)])
        # 이름 수와 숫자 수가 안 맞으면 짝짓지 않는다(어림하지 않음) · 본문 문장은 표가 아니다
        self.assertEqual(w.column_rows("Producer/Exporter\nPOSCO\nHyundai Steel Company\nWeighted-Average Dumping\nMargin (percent)\n1.23\n"), [])
        self.assertEqual(w.column_rows("Company\nThe company argued that the rate should be 5.00 percent.\nCommerce disagrees.\n"), [])

    def test_federal_register_challenge_page_is_a_failure_not_a_body_12_07(self):
        class Page:
            def __init__(self, text, url):
                self.status_code, self.text, self.url = 200, text, url
        blocked = "Federal Register :: Request Access\nYour request has been flagged as potentially automated."
        self.assertEqual(w.get_text("https://www.federalregister.gov/documents/full_text/text/2026/09/24/2026-19529.txt",
                                    get=lambda *a, **k: Page(blocked, "https://unblock.federalregister.gov/")), (None, w.FR_BLOCK_ERR))
        self.assertEqual(w.get_text("https://www.federalregister.gov/public-inspection/raw_text/202/624/848.txt",
                                    get=lambda *a, **k: Page(blocked, "https://www.federalregister.gov/x")), (None, w.FR_BLOCK_ERR))
        self.assertEqual(w.get_text("https://example.gov/a.txt", get=lambda *a, **k: Page("Preliminary Results", "https://example.gov/a.txt")),
                         ("Preliminary Results", None))
        # 관보 목록 실행: 확인 화면이면 429처럼 이번 실행 본문 읽기를 멈추고 저장된 세율을 지킨다(감시는 '일부')
        stored = {"id": "fr:2026-20698", "rateTable": {"kind": "반덤핑", "rates": {"KG스틸": {"rate": 23.4, "via": "표"}}, "othersRate": 20.58, "rows": 3},
                  "prior": {"final": {"rates": {"KG스틸": 0.0}, "othersRate": None, "date": "2026-05-14"}}, "named": [], "memoTopics": []}
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(url)
            if url == w.FR_API:
                return R(body={"results": [{"title": CORE_AD_TITLE, "publication_date": "2026-10-08", "document_number": "2026-20698", "html_url": "https://x",
                                            "raw_text_url": "https://www.federalregister.gov/documents/full_text/2026-20698.txt", "docket_ids": ["A-580-878"]},
                                           {"title": CORE_AD_TITLE.replace("Corrosion-Resistant", "Cold-Rolled"), "publication_date": "2026-10-07",
                                            "document_number": "2026-1", "html_url": "https://y", "raw_text_url": "https://www.federalregister.gov/documents/full_text/2026-1.txt"}]})
            return Page(blocked, "https://unblock.federalregister.gov/")
        rows, err, _ = w.federal_register(NOW, {"federalRegister": [stored]}, get=get, sleep=lambda s: None)
        row = next(x for x in rows if x["id"] == "fr:2026-20698")
        self.assertEqual(row["rateTable"]["rates"]["KG스틸"]["rate"], 23.4)
        self.assertIn(w.FR_BLOCK_ERR, err)
        self.assertEqual(sum(1 for u in calls if "full_text" in u), 1)
        doc = w.run({"pages": [], "taricSeeds": []}, now=NOW, previous={"federalRegister": [stored]}, get=get, sleep=lambda s: None)
        fr_check = next(c for c in doc["checks"] if c["source"] == "미국 관보")
        self.assertEqual(fr_check["status"], "partial")
        w.FR_STATE["blocked"] = False   # 한 실행 안의 상태 — 뒤 시험에 남기지 않는다


OCTG_FINAL_2324 = """[A-580-870]
Certain Oil Country Tubular Goods From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024
------------------------------------------------------------------------
Exporter/producer dumping margin (percent)
------------------------------------------------------------------------
NEXTEEL Co., Ltd............................................ 29.94
SeAH Steel Corporation...................................... 9.80
Review-Specific Rate for Non-Examined Companies \\8\\......... 19.87
------------------------------------------------------------------------
Appendix II
Non-Examined Companies Receiving a Review-Specific Rate
1. AJU Besteel Co., Ltd.
2. Hyundai Steel Company
3. Hyundai Steel Pipe Co., Ltd.
[FR Doc. 2026-19529 Filed 9-23-26; 8:45 am]
"""
OCTG_FIX = ("SUMMARY: … Correction In the Federal Register of September 24, 2026, in FR Doc 2026-19529, on page 60584, in the first column, correct the "
            "weighted-average dumping margin (percent) value for: (1) NEXTEEL Co., Ltd. to 29.18 percent; and (2) the non-examined companies to 19.49 percent. "
            "Notification to Interested Parties")


class PriorCorrection(unittest.TestCase):
    """12-07: 직전 최종(09-24)의 비선정 19.87%는 11-16 정정으로 19.49% — 직전 비교에 정정을 입힌다."""
    def fake(self, fix_title):
        def get(url, params=None, headers=None, timeout=None):
            if url == w.FR_API:
                return R(body={"results": [
                    {"title": fix_title, "publication_date": "2026-11-16", "document_number": "2026-23258", "html_url": "https://f", "raw_text_url": "https://x/fix.txt"},
                    {"title": "Certain Oil Country Tubular Goods From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024",
                     "publication_date": "2026-09-24", "document_number": "2026-19529", "html_url": "https://g", "raw_text_url": "https://x/final.txt"}]})
            return R(text=OCTG_FIX if url.endswith("fix.txt") else OCTG_FINAL_2324)
        return get

    def test_later_correction_is_applied_to_prior_final_12_07(self):
        row = {"id": "fr:2026-24848", "date": "2026-12-08"}
        title = "Certain Oil Country Tubular Goods From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024; Correction"
        prior, used, err = w.prior_rates(row, ["A-580-870"], get=self.fake(title), sleep=lambda s: None, budget=6)
        f = prior["final"]
        self.assertEqual((f["id"], f["rates"], f["othersRate"], f.get("corrected"), used, err),
                         ("fr:2026-19529", {"세아제강": 9.8, "현대제철": 19.49}, 19.49, "2026-11-16", 2, None))
        # 다른 재심 기간의 정정은 입히지 않는다
        prior2, _, _ = w.prior_rates(row, ["A-580-870"], get=self.fake(title.replace("2023-2024", "2022-2023")), sleep=lambda s: None, budget=6)
        self.assertEqual((prior2["final"]["othersRate"], prior2["final"]["rates"]["현대제철"], "corrected" in prior2["final"]), (19.87, 19.87, False))

    def test_budget_stop_is_not_recorded_as_not_found_12_08(self):
        row = {"id": "fr:2026-24848", "date": "2026-12-08"}
        title = "Certain Oil Country Tubular Goods From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024; Correction"
        self.assertEqual(w.prior_rates(row, ["A-580-870"], get=self.fake(title), sleep=lambda s: None, budget=1), (None, 1, w.PRIOR_LATER))
        none, used, err = w.prior_rates(row, ["A-580-999"], get=lambda *a, **k: R(body={"results": []}), sleep=lambda s: None, budget=6)
        self.assertEqual((none, used, err), ({"docket": "A-580-999", "none": True, "complete": True}, 0, None))

    def test_appendix_with_leading_spaces_ends_the_topic_list_12_08(self):
        pi = ("Appendix I\nList of Topics Discussed in the Preliminary Decision Memorandum\nI.\nII.\nIII.\n\nSummary\nParticular Market Situation\nRecommendation\n\n"
              "      Appendix II\nReview-Specific Rate Applicable to Companies Not Selected for Individual Review\n1. AJU Besteel Co., Ltd.\n2. Husteel Co., Ltd.\n")
        self.assertEqual(w.memo_topics(pi), ["II. Particular Market Situation"])
        stored = ["Summary Background Recommendation Appendix II Review-Specific Rate Applicable to Companies Not Selected for Individual Review",
                  "1. AJU Besteel Co., Ltd.", "2. Husteel Co., Ltd."]
        self.assertEqual(w.topic_flags(stored), ([], []))                                # 12-08 화면: '"1. AJU Besteel Co., Ltd." 외 5'
        # 쪽 넘김 문자가 붙은 부록 머리('\fAppendix II') — 목차 끝으로 본다
        self.assertEqual(w.memo_topics(pi.replace("      Appendix II", "\fAppendix II")), ["II. Particular Market Situation"])
        # 이미 저장된 목차(부록 머리가 걸러진 뒤 업체 목록만 남은 것): 업체 목록 줄은 목차 항목이 아니다
        left = ["IV. Rates for Non-Examined Companies", "1. AJU Besteel Co., Ltd.", "2. Husteel Co., Ltd.",
                "3. Hyundai Steel Pipe Co., Ltd.21 21 Commerce has previously found Hyundai Steel Pipe Co., Ltd. is the successor-in-interest", "6. NEXTEEL Co. Ltd.",
                "1. Dong-A Steel Co., Ltd.", "7. POSCO International Corporation"]
        self.assertEqual(w.topic_flags(left), ([], []))
        self.assertEqual(w.topic_flags(["1. Hyundai Steel's Electricity Purchases at Less Than Adequate Remuneration"])[0],
                         ["1. Hyundai Steel's Electricity Purchases at Less Than Adequate Remuneration"])   # 출입처 이름이 든 진짜 쟁점은 그대로
        self.assertEqual(w.topic_flags(["4. Provision of Electricity to POSCO Corporation"])[0], ["4. Provision of Electricity to POSCO Corporation"])
        self.assertTrue(w.company_item("3. K Steel Corporation on Behalf of MS"))

    def test_public_inspection_topic_list_is_paired_12_07(self):
        pi = ("Appendix I\nList of Topics Discussed in the Preliminary Decision Memorandum\nI.\nII.\nIII.\n\nSummary\nParticular Market Situation\nRecommendation\n"
              "Appendix II\n1. AJU Besteel Co., Ltd.\n")
        self.assertEqual(w.memo_topics(pi), ["II. Particular Market Situation"])
        self.assertEqual(w.topic_flags(["I.", "II.", "VIII. Summary Background"])[1], [])     # 저장된 깨진 목차: 번호만 있는 항목은 '흔치 않은 항목' 아님
        # 수가 안 맞으면 번호 줄만 버린다
        self.assertEqual(w.memo_topics("List of Topics Discussed in the Preliminary Decision Memorandum\nI.\nII.\nSummary\n"), ["Summary"])


class DutyRates(unittest.TestCase):
    def test_rate_rows_from_real_tables(self):
        t = w.rate_table(CORE_CVD_PRELIM, "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Preliminary Results and Recission, In Part, of Countervailing Duty Administrative Review; 2024")
        self.assertEqual(t["kind"], "상계관세")
        self.assertEqual({k: (v["rate"], v["via"]) for k, v in t["rates"].items()},
                         {"현대제철": (0.58, "표"), "KG스틸": (4.82, "표"), "포스코": (2.22, "비선정"), "세아제강": (2.22, "비선정")})
        self.assertEqual(t["othersRate"], 2.22)
        t = w.rate_table(CORE_AD_PRELIM, CORE_AD_TITLE)
        self.assertEqual((t["kind"], t["rates"]["KG스틸"]["rate"], t["rates"]["동국씨엠"]["rate"], t["othersRate"]), ("반덤핑", 23.40, 19.43, 20.58))
        self.assertEqual((t["rates"]["현대제철"]["via"], t["rates"]["포스코"]["rate"], t["rates"]["세아제강"]["rate"]), ("비선정", 20.58, 20.58))
        self.assertNotIn("동국제강", t["rates"])   # 부록 III(재심 취소·대상 거래 없음)는 세율을 받지 않는다
        lp = w.rate_table(LINE_PIPE, "Welded Line Pipe From the Republic of Korea: Notice of Court Decision Not in Harmony With the Less-Than-Fair-Value Amended Final Determination")
        self.assertEqual((lp["rates"]["세아제강"]["rate"], lp["othersRate"]), (4.55, 5.39))   # 본문이 정한 줄임말 'SeAH'
        self.assertEqual(w.aliases("HD Hyundai Electric Co., Ltd. (Hyundai) and Iljin Electric Co., Ltd. (Iljin)"), {"Hyundai": "HD현대일렉트릭", "Iljin": "일진전기(관련)"})
        self.assertEqual(w.aliases("Commerce selected Hyundai Steel and Dongbu Incheon Steel Co., Ltd. (Dongbu Incheon)"), {})   # 괄호 앞이 다른 회사
        f = w.rate_table(CORE_AD_FINAL, "… Final Results and Rescission, in Part, of Antidumping Duty Administrative Review; 2023-2024")
        self.assertEqual(sorted(f["rates"]), sorted(["동국씨엠", "동국제강", "현대제철", "KG스틸", "포스코", "세아제강"]))
        self.assertEqual(f["rates"]["포스코"]["name"], "POSCO")   # POSCO International 줄이 아니라 POSCO 줄
        self.assertEqual(f["rows"], 10)
        lpt = w.rate_table(LPT, "Large Power Transformers From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024")
        self.assertEqual({k: v["rate"] for k, v in lpt["rates"].items()},
                         {"HD현대일렉트릭": 0.0, "LS일렉트릭": 4.32, "효성중공업(관련)": 4.32, "일진전기(관련)": 0.0})
        self.assertIsNone(w.rate_table("no table here\nCommerce ... determines", CORE_AD_TITLE))
        # 두 줄로 나뉜 이름
        rows = w.rate_rows("----------------------------------------\nHyundai Steel Company and Hyundai\nSteel Pipe Co., Ltd. ............ 1.23\n"
                           "[[Page 27253]]\nSeAH Steel Corporation........ 9.80\n----------------------------------------\nDisclosure\nCommerce intends\n")
        self.assertEqual(rows, [("Hyundai Steel Company and Hyundai Steel Pipe Co., Ltd", 1.23), ("SeAH Steel Corporation", 9.8)])

    def test_subsidiary_only_row_is_marked_12_18(self):
        # 12-18 운영: 美 용접 라인파이프 반덤핑 연례재심 최종(12-17 관보 2026-25716) 표의 줄은 'Hyundai Steel Pipe Co., Ltd. 2.35'(현대스틸파이프)인데
        # 레이더가 '현대제철 2.35%'로 적었다 — 출입처 묶음은 현대제철 그대로, 줄에 자회사 이름을 붙인다
        table = ("------------------------------------------------------------------------\n"
                 "Weighted-average\nProducer or exporter dumping margin\n(percent)\n"
                 "------------------------------------------------------------------------\n"
                 "Hyundai Steel Pipe Co., Ltd.................... 2.35\n"
                 "SeAH Steel Corporation......................... 0.00\n"
                 "AJU Besteel Co., Ltd........................... 2.35\n"
                 "Husteel Co., Ltd............................... 2.35\n"
                 "NEXTEEL Co., Ltd............................... 2.35\n"
                 "------------------------------------------------------------------------\nDisclosure\nWe intend\n")
        t = w.rate_table(table, "Welded Line Pipe From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024")
        self.assertEqual({k: (v["rate"], v.get("affiliate")) for k, v in t["rates"].items()}, {"현대제철": (2.35, "현대스틸파이프"), "세아제강": (0.0, None)})
        self.assertEqual(t["v"], w.RATE_RULES)
        # 본사와 자회사가 한 줄(묶음 세율)이면 본사 줄이다
        self.assertEqual(w.affiliate_of("현대제철", "Hyundai Steel Company; Hyundai Steel Pipe Co.,"), {})
        self.assertEqual(w.affiliate_of("현대제철", "Hyundai Steel Company and Hyundai Steel Pipe Co., Ltd"), {})
        self.assertEqual(w.affiliate_of("현대제철", "Hyundai Steel Company"), {})
        self.assertEqual(w.affiliate_of("세아제강", "Hyundai Steel Pipe Co., Ltd."), {})
        # 크게 바뀐 세율에도 자회사 이름이 따라간다
        row = {"title": "Welded Line Pipe From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024",
               "rateTable": t, "prior": {"final": {"rates": {"현대제철": 9.0}, "othersRate": None}}}
        self.assertEqual(w.rate_change(row), [("현대제철", 2.35, 9.0)])

    def fr_get(self, docket_docs, bodies, calls):
        def get(url, params=None, headers=None, timeout=None):
            calls.append((url, dict(params or [])))
            if url == w.FR_API:
                p = dict(params or [])
                if "conditions[docket_id]" in p:
                    return R(body={"results": docket_docs.get(p["conditions[docket_id]"], [])})
                return R(body={"results": [{"title": CORE_AD_TITLE, "publication_date": "2026-10-08", "html_url": "https://www.federalregister.gov/d/2026-20698",
                                            "document_number": "2026-20698", "agencies": [{"name": "International Trade Administration"}],
                                            "raw_text_url": "https://www.federalregister.gov/full_text/2026-20698.txt", "docket_ids": ["A-580-878"]}]})
            if "full_text" in url:
                return R(text=bodies.get(url.rsplit("/", 1)[1].replace(".txt", ""), "<pre>nothing</pre>"))
            return R(404)
        return get

    def test_prelim_compared_with_last_final_of_the_same_docket(self):
        docs = {"A-580-878": [
            {"title": CORE_AD_TITLE, "publication_date": "2026-10-08", "document_number": "2026-20698", "raw_text_url": "https://x/full_text/2026-20698.txt"},
            {"title": "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Final Results and Rescission, in Part, of Antidumping Duty Administrative Review; 2023-2024",
             "publication_date": "2026-05-14", "document_number": "2026-09691", "html_url": "https://www.federalregister.gov/d/2026-09691", "raw_text_url": "https://x/full_text/2026-09691.txt"},
            {"title": "Certain Corrosion-Resistant Steel Products from the Republic of Korea: Initiation of Circumvention Inquiry on the Antidumping and Countervailing Duty Orders",
             "publication_date": "2026-04-02", "document_number": "2026-06449", "raw_text_url": "https://x/full_text/2026-06449.txt"},
            {"title": "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Preliminary Results of Antidumping Duty Administrative Review; 2023-2024",
             "publication_date": "2026-01-08", "document_number": "2026-00191", "raw_text_url": "https://x/full_text/2026-00191.txt"}]}
        bodies = {"2026-20698": CORE_AD_PRELIM, "2026-09691": CORE_AD_FINAL}
        calls = []
        rows, err, read = w.federal_register(NOW, None, get=self.fr_get(docs, bodies, calls), sleep=lambda s: None)
        row = rows[0]
        self.assertEqual((err, row["dockets"]), (None, ["A-580-878"]))
        self.assertEqual(row["prior"]["final"]["id"], "fr:2026-09691")
        self.assertNotIn("prelim", row["prior"])   # 최종을 먼저 찾으면 그 앞 예비는 읽지 않는다
        self.assertEqual(sorted((c["company"], c["rate"], c["before"]) for c in row["rateChange"]),
                         [("KG스틸", 23.4, 0.0), ("동국씨엠", 19.43, 0.0), ("세아제강", 20.58, 0.0), ("포스코", 20.58, 0.0), ("현대제철", 20.58, 0.0)])
        self.assertFalse(any("2026-06449" in u or "2026-00191" in u for u, _ in calls))   # 우회 조사·더 오래된 예비는 읽지 않음
        n = len(calls)
        again, _, read2 = w.federal_register(NOW, {"federalRegister": rows}, get=self.fr_get(docs, bodies, calls), sleep=lambda s: None)
        self.assertEqual((read2, len(calls) - n), (0, 1))   # 목록 조회 한 번뿐 — 본문·직전 판정은 저장본
        self.assertEqual(again[0]["rateChange"], row["rateChange"])
        again[0]["rateTable"].pop("v")   # 예전 규칙으로 저장된 세율은 다시 읽는다(직전 판정도)
        third, _, read3 = w.federal_register(NOW, {"federalRegister": again}, get=self.fr_get(docs, bodies, calls), sleep=lambda s: None)
        self.assertEqual((read3, third[0]["rateTable"]["v"], third[0]["prior"]["final"]["id"]), (1, w.RATE_RULES, "fr:2026-09691"))

    def test_old_not_found_is_retried_once_and_stale_rereads_are_capped_12_08(self):
        docs = {"A-580-878": [
            {"title": CORE_AD_TITLE, "publication_date": "2026-10-08", "document_number": "2026-20698", "raw_text_url": "https://x/full_text/2026-20698.txt"},
            {"title": "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Final Results and Rescission, in Part, of Antidumping Duty Administrative Review; 2023-2024",
             "publication_date": "2026-05-14", "document_number": "2026-09691", "html_url": "https://www.federalregister.gov/d/2026-09691", "raw_text_url": "https://x/full_text/2026-09691.txt"}]}
        bodies = {"2026-20698": CORE_AD_PRELIM, "2026-09691": CORE_AD_FINAL}
        calls = []
        rows, _, _ = w.federal_register(NOW, None, get=self.fr_get(docs, bodies, calls), sleep=lambda s: None)
        old = {**rows[0], "prior": {"docket": "A-580-878", "none": True}}                # 읽기 한도로 '못 찾음'이 된 예전 줄
        again, _, _ = w.federal_register(NOW, {"federalRegister": [old]}, get=self.fr_get(docs, bodies, calls), sleep=lambda s: None)
        self.assertEqual(again[0]["prior"]["final"]["id"], "fr:2026-09691")
        done = {**rows[0], "prior": {"docket": "A-580-878", "none": True, "complete": True}}
        n = len(calls)
        kept, _, _ = w.federal_register(NOW, {"federalRegister": [done]}, get=self.fr_get(docs, bodies, calls), sleep=lambda s: None)
        self.assertEqual((kept[0]["prior"], len(calls) - n), (done["prior"], 1))       # 끝까지 보고 못 찾은 것은 다시 안 본다(목록 한 번뿐)
        # 세율 규칙을 올린 뒤 저장 고시 다시 읽기는 실행당 STALE_BUDGET건까지
        stale = {**rows[0], "rateTable": {**rows[0]["rateTable"], "v": 0}}
        real = w.STALE_BUDGET
        try:
            w.STALE_BUDGET = 0
            n = len(calls)
            same, _, read = w.federal_register(NOW, {"federalRegister": [stale]}, get=self.fr_get(docs, bodies, calls), sleep=lambda s: None)
            self.assertEqual((read, same[0]["rateTable"]["v"], len(calls) - n), (0, 0, 1))
        finally:
            w.STALE_BUDGET = real

    def test_correction_notice_takes_names_and_rates_from_the_corrected_final(self):
        # 실제 문서(11-15 확인): 유정용 강관 2023-2024 최종(91 FR 60583, 9-24) → 정정(91 FR 73528, 게재 11-16, 사전 공개 11-13 08:45)
        title = "Certain Oil Country Tubular Goods From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024"
        final = ("<pre>Final Results of Review\nFor these final results, Commerce determines that the following\nweighted-average dumping margins exist\n"
                 "------------------------------------------------------------------------\n                                                               Weighted-\n"
                 "                                                                average\n                      Exporter/producer                         dumping\n"
                 "                                                                 margin\n                                                               (percent)\n"
                 "------------------------------------------------------------------------\nNEXTEEL Co., Ltd............................................        29.94\n"
                 "SeAH Steel Corporation......................................         9.80\nReview-Specific Rate for Non-Examined Companies \\8\\.........        19.87\n"
                 "------------------------------------------------------------------------\nDisclosure\nCommerce intends to disclose\n"
                 "Appendix II\nNon-Examined Companies Receiving a Review-Specific Rate\n1. AJU Besteel Co., Ltd.\n4. Husteel Co., Ltd.\n5. Hyundai Steel Company\n"
                 "6. Hyundai Steel Pipe Co., Ltd.\n14. POSCO International Corporation\n[FR Doc. 2026-19529 Filed 9-23-26; 8:45 am]\n</pre>")
        fix = ("<pre>[A-580-870]\nCertain Oil Country Tubular Goods From the Republic of Korea:\nFinal Results of Antidumping Duty Administrative Review; 2023-2024;\nCorrection\n"
               "ACTION: Notice; correction.\nCorrection\n    In the Federal Register of September 24, 2026, in FR Doc 2026-\n19529, on page 60584, in the first column, correct the weighted-average\n"
               "dumping margin (percent) value for: (1) NEXTEEL Co., Ltd. to 29.18\npercent; and (2) the non-examined companies to 19.49 percent.\nNotification to Interested Parties\n"
               "    This notice is issued and published in accordance with sections\n751(a)(1)\nDated: November 9, 2026.\n[FR Doc. 2026-23258 Filed 11-13-26; 8:45 am]\n</pre>")
        self.assertEqual(w.correction_rates(w.text_lines(fix))[0], [("NEXTEEL Co., Ltd.", 29.18), ("non-examined companies", 19.49)])
        self.assertEqual(w.correction_rates(["Commerce is correcting a typo in the case number."]), ([], ""))
        docs = {"A-580-870": [
            {"title": title + "; Correction", "publication_date": "2026-11-16", "document_number": "2026-23258", "raw_text_url": "https://x/full_text/2026-23258.txt"},
            {"title": title, "publication_date": "2026-09-24", "document_number": "2026-19529", "html_url": "https://www.federalregister.gov/d/2026-19529", "raw_text_url": "https://x/full_text/2026-19529.txt"}]}
        bodies = {"2026-23258": fix, "2026-19529": final}
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(url)
            if url == w.FR_API:
                p = dict(params or [])
                if "conditions[docket_id]" in p:
                    return R(body={"results": docs.get(p["conditions[docket_id]"], [])})
                return R(body={"results": [{"title": title + "; Correction", "publication_date": "2026-11-16", "html_url": "https://www.federalregister.gov/d/2026-23258",
                                            "document_number": "2026-23258", "agencies": [{"name": "International Trade Administration"}],
                                            "raw_text_url": "https://www.federalregister.gov/full_text/2026-23258.txt", "docket_ids": ["A-580-870"]}]})
            return R(text=bodies.get(url.rsplit("/", 1)[1].replace(".txt", ""), "<pre>nothing</pre>"))

        # 정정 규칙 전에 읽어 저장해 둔 줄(이름 0, 세율 표 못 읽음)도 한 번 다시 읽는다
        stored = {"id": "fr:2026-23258", "named": [], "memoTopics": [], "rateTable": {"kind": "반덤핑", "rates": {}, "othersRate": None, "rows": 0, "v": w.RATE_RULES}}
        rows, err, read = w.federal_register(NOW, {"federalRegister": [stored]}, get=get, sleep=lambda s: None)
        row = rows[0]
        self.assertEqual((err, read), (None, 1))
        self.assertEqual(row["prior"]["final"]["id"], "fr:2026-19529")
        self.assertEqual({c: (v["rate"], v["via"]) for c, v in row["rateTable"]["rates"].items()}, {"세아제강": (9.8, "직전"), "현대제철": (19.49, "비선정")})
        self.assertEqual((row["rateTable"]["othersRate"], row["rateTable"]["correction"]), (19.49, True))
        self.assertEqual([n["company"] for n in row["named"]], ["현대제철"])   # 바뀐 출입처만 — 세아제강(9.80% 그대로)은 아니다
        self.assertEqual(row["namedVia"], "정정 대상 판정(2026-09-24)의 세율 표")
        self.assertIn("NEXTEEL Co., Ltd. to 29.18 percent", row["correction"]["quote"])
        self.assertNotIn("rateChange", row)   # 0.38%p — '크게 바뀜'은 아니다
        n = len(calls)
        again, _, read2 = w.federal_register(NOW, {"federalRegister": rows}, get=get, sleep=lambda s: None)
        self.assertEqual((read2, len(calls) - n, again[0]["rateTable"]["rates"]["현대제철"]["rate"]), (0, 1, 19.49))   # 다시 읽지 않는다

    def test_public_inspection_list_from_before_todays_regular_filing_is_fetched_again_12_06(self):
        # 12-03(목) 23:00 KST(미 동부 09:00) 실행이 사전 공개본 0건 — 08:45 정규 제출분(열연 예비 2026-24664)은 이튿날 아침에야 잡혔다
        now = dt.datetime(2026, 12, 3, 23, 0, tzinfo=KST)
        self.assertEqual(w.pi_regular_due(now).isoformat(), "2026-12-03T08:45:00-05:00")
        self.assertIsNone(w.pi_regular_due(dt.datetime(2026, 12, 3, 22, 30, tzinfo=KST)))     # 08:30 ET — 아직 제출 전
        self.assertIsNone(w.pi_regular_due(dt.datetime(2026, 12, 6, 9, 30, tzinfo=KST)))      # 토요일 ET
        old = {"document_number": "2026-24500", "toc_doc": "Paper File Folders from India", "filed_at": "2026-12-02T16:15:00.000-05:00",
               "raw_text_url": "https://x/old.txt", "agencies": [{"slug": "international-trade-administration"}]}
        hr = {"document_number": "2026-24664", "toc_doc": "Certain Hot-Rolled Steel Flat Products from the Republic of Korea",
              "filed_at": "2026-12-03T08:45:00.000-05:00", "publication_date": "2026-12-04", "raw_text_url": "https://x/hr.txt",
              "agencies": [{"slug": "international-trade-administration"}]}
        answers, slept = [[old], [old], [old, hr]], []
        get = lambda url, headers=None, timeout=None: R(body={"results": answers.pop(0) if len(answers) > 1 else answers[0]})  # noqa: E731
        rows, err = REAL_PI(get, set(), now=now, sleep=slept.append)
        self.assertEqual(([x["document_number"] for x in rows], err, slept), (["2026-24664"], None, [180, 180]))
        # 공휴일처럼 끝까지 지난 호면 세 번만 더 묻고 그대로(오류 아님)
        slept2 = []
        rows2, err2 = REAL_PI(lambda url, headers=None, timeout=None: R(body={"results": [old]}), set(), now=now, sleep=slept2.append)
        self.assertEqual((rows2, err2, len(slept2)), ([], None, 3))
        # 시각을 모르면(now 없음) 예전처럼 한 번만
        self.assertEqual(REAL_PI(lambda url, headers=None, timeout=None: R(body={"results": [old]}), set())[1], None)

    def test_itc_public_inspection_title_stops_before_body_and_curly_quotes_are_read_12_12(self):
        # 12-12 운영: 「Forged Steel Fittings from India and South Korea; Determinations」 사전 공개본 — AGENCY 줄이 없어 본문 첫 문단까지
        # 제목이 됐고, 둥근 따옴표라 판정을 못 읽어 radar_today에 '한국산 상계관세 명령 철폐'(A)로 나갔다(실제는 한국산 반덤핑 유지)
        pi = ("[Investigation Nos. 701-TA-631 and 731-TA-1463-1464 (Review)]\nForged Steel Fittings from India and South Korea; Determinations\n"
              "On the basis of the record1 developed in the subject five-year reviews, the United States International Trade Commission (\u201cCommission\u201d) determines, "
              "pursuant to the Tariff Act of 1930 (\u201cthe Act\u201d), that revocation of the countervailing duty order on forged steel fittings from India and the "
              "antidumping duty orders on forged steel fittings from India and South Korea would be likely to lead to continuation or recurrence of material injury "
              "to an industry in the United States within a reasonably foreseeable time.\nBackground\nThe Commission instituted these reviews\n")
        self.assertEqual(w.pi_head(w.text_lines(pi))[0], "Forged Steel Fittings from India and South Korea; Determinations")
        o = w.itc_outcome(w.text_lines(pi))
        self.assertEqual((o["phase"], o["korea"]), ("일몰 재심", "긍정"))
        self.assertTrue(o["quote"].startswith("Commission (\u201cCommission\u201d) determines"))
        self.assertEqual(w.itc_outcome(pi.replace("\u201c", '"').replace("\u201d", '"'))["korea"], "긍정")
        # 이미 저장된 긴 제목도 같은 자리에서 자른다
        self.assertEqual(w.pi_title_trim("Forged Steel Fittings from India and South Korea; Determinations On the basis of the record1 developed"),
                         "Forged Steel Fittings from India and South Korea; Determinations")
        self.assertEqual(w.pi_title_trim("Welded Line Pipe: Continuation of Antidumping Duty Orders"), "Welded Line Pipe: Continuation of Antidumping Duty Orders")

    def test_public_inspection_documents_come_early_and_are_reread_when_published(self):
        # 탐침 245·246(11-15): current.json의 toc_doc은 줄인 제목이다 — 진짜 제목·사건 번호는 본문 머리에서 읽는다
        pi_text = ("BILLING CODE: 3510-DS-P\nDEPARTMENT OF COMMERCE\nInternational Trade Administration\n[A-580-867]\n"
                   "Large Power Transformers From the Republic of Korea: Final Results of\nAntidumping Duty Administrative Review; 2024-2025\n"
                   "AGENCY: Enforcement and Compliance, International Trade Administration, Department of\nCommerce.\nSUMMARY: Commerce determines that HD Hyundai Electric Co., Ltd. made sales\n"
                   "------------------------------------------------------------------------\nHD Hyundai Electric Co., Ltd................................        0.00\n"
                   "LS Electric Co., Ltd........................................        4.32\n------------------------------------------------------------------------\nDisclosure\nCommerce intends\n"
                   "[FR Doc. 2026-23999 Filed: 11/16/2026 8:45 am; Publication Date: 11/17/2026]\n")
        self.assertEqual(w.pi_head(w.text_lines(pi_text)), ("Large Power Transformers From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2024-2025", ["A-580-867"]))
        self.assertEqual(w.pi_head(["no header here", "AGENCY: x"]), (None, []))
        pi_doc = {"document_number": "2026-23999", "toc_doc": "Large Power Transformers from the Republic of Korea", "title": "Antidumping or Countervailing Duty Investigations, Orders, or Reviews: Large Power Transformers from the Republic of Korea",
                  "publication_date": "2026-11-17", "filed_at": "2026-11-16T08:45:00.000-05:00", "html_url": "https://www.federalregister.gov/public-inspection/2026-23999/x",
                  "raw_text_url": "https://www.federalregister.gov/public-inspection/raw_text/202/623/999.txt", "docket_numbers": [],
                  "agencies": [{"name": "International Trade Administration", "slug": "international-trade-administration"}]}
        other = {**pi_doc, "document_number": "2026-24000", "toc_doc": "Paper File Folders from India"}
        state = {"published": False, "calls": []}

        def get(url, params=None, headers=None, timeout=None):
            state["calls"].append(url)
            if url == w.PI_API:
                return R(body={"results": [] if state["published"] else [pi_doc, other]})
            if url == w.FR_API:
                p = dict(params or [])
                if "conditions[docket_id]" in p:
                    return R(body={"results": []})
                return R(body={"results": [{"title": "Large Power Transformers From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2024-2025",
                                            "publication_date": "2026-11-17", "html_url": "https://www.federalregister.gov/d/2026-23999", "document_number": "2026-23999",
                                            "agencies": [{"name": "International Trade Administration"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-23999.txt",
                                            "docket_ids": ["A-580-867"]}] if state["published"] else []})
            return R(text="<pre>" + pi_text + "</pre>")

        w.pi_documents = REAL_PI
        try:
            rows, err, read = w.federal_register(NOW, None, get=get, sleep=lambda s: None)
            row = rows[0]
            self.assertEqual((err, len(rows), read), (None, 1, 1))   # 인도 건은 한국이 아니라 빠지고, 본문은 한 번만 받는다
            self.assertEqual((row["id"], row["pi"], row["filedAt"], row["date"], row["stage"], row["dockets"]),
                             ("fr:2026-23999", True, "2026-11-16T08:45:00.000-05:00", "2026-11-17", "최종 판정", ["A-580-867"]))
            self.assertEqual(row["title"], "Large Power Transformers From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2024-2025")
            self.assertEqual({c: v["rate"] for c, v in row["rateTable"]["rates"].items()}, {"HD현대일렉트릭": 0.0, "LS일렉트릭": 4.32})
            self.assertEqual(sum(1 for u in state["calls"] if "raw_text" in u), 1)
            n = len(state["calls"])
            again, _, read2 = w.federal_register(NOW, {"federalRegister": rows}, get=get, sleep=lambda s: None)
            self.assertEqual((read2, [u for u in state["calls"][n:] if "raw_text" in u], again[0]["title"]), (0, [], row["title"]))   # 저장본을 쓴다
            state["published"] = True   # 게재됨: 같은 번호가 문서 API에 뜬다 — 게재본 글자로 다시 읽고 사전 공개본 표시는 뗀다
            third, _, read3 = w.federal_register(NOW, {"federalRegister": again}, get=get, sleep=lambda s: None)
            self.assertEqual((len(third), read3, "pi" in third[0], third[0]["url"]), (1, 1, False, "https://www.federalregister.gov/d/2026-23999"))
            # 사전 공개본 목록만 못 읽으면 목록 오류가 아니라 따로 적힌다(run()이 '일부'로 적는다)
            w.pi_documents = lambda g, have, **_: ([], "사전 공개본 HTTP 503")
            _, err4, _ = w.federal_register(NOW, {"federalRegister": third}, get=get, sleep=lambda s: None)
            self.assertEqual((err4, w.federal_register.pi_error), (None, "사전 공개본 HTTP 503"))
        finally:
            w.pi_documents = lambda get, have, **_: ([], None)

    def test_rate_limited_reads_keep_stored_rates_and_stop_for_the_run(self):
        # 11-01 14:00 운영: 규칙을 올린 직후 실행에서 관보 본문이 HTTP 429 — 13:55에 읽은 세율이 모두 빠졌다
        stored = {"id": "fr:2026-20698", "rateTable": {"kind": "반덤핑", "rates": {"KG스틸": {"rate": 23.4, "via": "표"}}, "othersRate": 20.58, "rows": 3},
                  "prior": {"final": {"rates": {"KG스틸": 0.0}, "othersRate": None, "date": "2026-05-14"}}, "named": [], "memoTopics": []}
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(url)
            if url == w.FR_API:
                return R(body={"results": [{"title": CORE_AD_TITLE, "publication_date": "2026-10-08", "document_number": "2026-20698", "html_url": "https://x",
                                            "raw_text_url": "https://x/full_text/2026-20698.txt", "docket_ids": ["A-580-878"]},
                                           {"title": CORE_AD_TITLE.replace("Corrosion-Resistant", "Cold-Rolled"), "publication_date": "2026-10-07",
                                            "document_number": "2026-1", "html_url": "https://y", "raw_text_url": "https://x/full_text/2026-1.txt"}]})
            return R(429)
        rows, err, read = w.federal_register(NOW, {"federalRegister": [stored]}, get=get, sleep=lambda s: None)
        row = next(x for x in rows if x["id"] == "fr:2026-20698")
        self.assertEqual((row["rateTable"]["rates"]["KG스틸"]["rate"], row["prior"]["final"]["date"]), (23.4, "2026-05-14"))   # 예전 값 그대로
        self.assertEqual(row["rateChange"], [{"company": "KG스틸", "rate": 23.4, "before": 0.0}])
        self.assertIn("HTTP 429", err)
        self.assertEqual(sum(1 for u in calls if "full_text" in u), 1)   # 429 뒤로는 본문을 더 부르지 않는다
        doc = w.run({"pages": [], "taricSeeds": []}, now=NOW, previous={"federalRegister": [stored]}, get=get, sleep=lambda s: None)
        fr_check = next(c for c in doc["checks"] if c["source"] == "미국 관보")
        self.assertEqual((fr_check["status"], len(doc["federalRegister"])), ("partial", 2))   # 목록은 이번 것, 본문만 일부 미확인

    def test_same_rates_as_last_final_is_no_change_and_sunset_is_not_compared(self):
        row = {"id": "fr:2026-22343", "date": "2026-11-02", "title": "Large Power Transformers From the Republic of Korea: Preliminary Results of Antidumping Duty Administrative Review; 2024-2025",
               "rateTable": w.rate_table(LPT, "… Antidumping …"),
               "prior": {"final": {"rates": {"HD현대일렉트릭": 0.0, "일진전기(관련)": 0.0, "LS일렉트릭": 4.32, "효성중공업(관련)": 4.32}, "othersRate": None}}}
        self.assertEqual(w.rate_change(row), [])
        row["prior"]["final"]["rates"]["LS일렉트릭"] = 0.0
        self.assertEqual(w.rate_change(row), [("LS일렉트릭", 4.32, 0.0)])   # 12-19: 0→4.32는 관세가 새로 붙음(미소마진↔2% 이상)
        row["prior"]["final"]["rates"]["LS일렉트릭"] = 1.5
        self.assertEqual(w.rate_change(row), [])   # 1.5→4.32는 원래부터 관세가 있었고 5%p 안
        row["prior"]["final"]["rates"]["LS일렉트릭"] = 0.0
        row["rateTable"]["rates"]["LS일렉트릭"]["rate"] = 1.9
        self.assertEqual(w.rate_change(row), [])   # 0→1.9는 2% 아래
        row["rateTable"]["rates"]["LS일렉트릭"]["rate"] = 6.1
        self.assertEqual(w.rate_change(row), [("LS일렉트릭", 6.1, 0.0)])
        # 12-19 용접 송유관 최종: 세아제강 4.55%→0.00%는 관세가 사라짐 — 다른 매체 [단독]이 0.6시간 뒤
        line = {"title": "Welded Line Pipe From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2023-2024",
                "rateTable": {"rates": {"세아제강": {"rate": 0.0, "via": "표"}}}, "prior": {"final": {"rates": {"세아제강": 4.55}, "othersRate": None}}}
        self.assertEqual(w.rate_change(line), [("세아제강", 0.0, 4.55)])
        line["rateTable"]["rates"]["세아제강"]["rate"] = 0.66
        self.assertEqual(w.rate_change(line), [])   # 0.66%는 미소마진이 아님
        row["title"] = "Passenger Vehicle and Light Truck Tires From the Republic of Korea: Final Results of the Expedited First Sunset Reviews of the Antidumping Duty Orders"
        self.assertEqual(w.rate_change(row), [])
        inv = {"title": "Certain Steel Wire From the Republic of Korea: Affirmative Preliminary Determination of Sales at Less-Than-Fair-Value",
               "rateTable": {"rates": {"고려아연": {"rate": 31.0, "via": "표"}, "포스코": {"rate": 2.0, "via": "표"}}}, "prior": {"none": True}}
        self.assertEqual(w.rate_change(inv), [("고려아연", 31.0, None)])   # 새 조사: 처음 매긴 5% 이상


OCTG_ITC = """INTERNATIONAL TRADE COMMISSION
[Investigation 701-TA-499-500 and 731-TA-1215-1216, 1221-1223 (Second
Review)]
Oil Country Tubular Goods From India, South Korea, Turkey,
Ukraine, and Vietnam; Determinations
On the basis of the record \\1\\ developed in the subject five-year
reviews, the United States International Trade Commission
(``Commission'') determines, pursuant to the Tariff Act of 1930 (``the
Act''), that revocation of the countervailing duty orders on oil
country tubular goods from India and Turkey and the antidumping duty
orders on oil country tubular goods from India, South Korea, Turkey,
Ukraine, and Vietnam would be likely to lead to continuation or
recurrence of material injury to an industry in the United States
within a reasonably foreseeable time.\\2\\
---------------------------------------------------------------------------
\\2\\ Commissioner Jason E. Kearns voted in the negative with
respect to the antidumping duty order on oil country tubular goods
from Ukraine.
---------------------------------------------------------------------------
Background
"""
LHC_ITC = """INTERNATIONAL TRADE COMMISSION
[Investigation Nos. 701-TA-802-804 and 731-TA-1799-1803 (Preliminary)]
Linear Hydraulic Cylinders From Canada, China, India, Mexico, and
South Korea, Determinations
On the basis of the record \\1\\ developed in the subject
investigations, the United States International Trade Commission
(``Commission'') determines, pursuant to the Tariff Act of 1930 (``the
Act''), that there is a reasonable indication that an industry in the
United States is materially injured by reason of imports of linear
hydraulic cylinders from Canada, China, India, Mexico, and South Korea,
provided for in subheadings 8412.21.00 and 8412.90.90 of the Harmonized
Tariff Schedule of the United States.\\2\\ \\3\\
---------------------------------------------------------------------------
Commencement of Final Phase Investigations
"""


class ItcDeterminations(unittest.TestCase):
    def test_korea_outcome_from_the_determination_paragraph(self):
        o = w.itc_outcome(OCTG_ITC)
        self.assertEqual((o["phase"], o["korea"], o["dissent"]), ("일몰 재심", "긍정", []))   # 우크라이나 반대표는 한국 아님
        self.assertIn("would be likely to lead to continuation", o["quote"])
        o = w.itc_outcome(LHC_ITC)
        self.assertEqual((o["phase"], o["korea"]), ("예비", "긍정"))
        neg = OCTG_ITC.replace("would be likely to lead", "would not be likely to lead")
        self.assertEqual(w.itc_outcome(neg)["korea"], "부정")
        final_neg = LHC_ITC.replace("(Preliminary)", "(Final)").replace(
            "that there is a reasonable indication that an industry in the\nUnited States is materially injured",
            "that an industry in the United States is not materially injured or threatened with material injury")
        self.assertEqual(w.itc_outcome(final_neg)[ "phase"], "최종")
        self.assertEqual(w.itc_outcome(final_neg)["korea"], "부정")
        mixed = OCTG_ITC.replace("Ukraine, and Vietnam would be likely to lead to continuation or\nrecurrence of material injury to an industry in the United States\nwithin a reasonably foreseeable time.",
                                 "Turkey would be likely to lead to continuation or recurrence of material injury; and that revocation of the order on South Korea would not be likely to lead to continuation.")
        self.assertEqual(w.itc_outcome(mixed)["korea"], "섞임")   # 같은 고시에 한국 긍정·부정 둘 다
        self.assertIsNone(w.itc_outcome("no determination here"))
        self.assertTrue(w.BEAT_PRODUCTS.search("Oil Country Tubular Goods"))

    def test_itc_body_read_once_and_cached(self):
        fr = {"results": [{"title": "Oil Country Tubular Goods From India, South Korea, Turkey, Ukraine, and Vietnam; Determinations",
                           "publication_date": "2026-09-29", "html_url": "https://www.federalregister.gov/d/2026-19879", "document_number": "2026-19879",
                           "agencies": [{"name": "International Trade Commission"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-19879.txt"}]}
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(url)
            return R(body=fr) if url == w.FR_API else R(text=OCTG_ITC)
        rows, err, read = w.federal_register(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual((rows[0]["itcOutcome"]["korea"], rows[0]["beatProduct"], read), ("긍정", True, 1))   # 본문은 한 번만
        again, _, read2 = w.federal_register(NOW, {"federalRegister": rows}, get=get, sleep=lambda s: None)
        self.assertEqual((read2, again[0]["itcOutcome"]["phase"]), (0, "일몰 재심"))


# 탐침 25(11-20)의 실제 관보 문장
PTMEG_PRELIM = ("Commerce published the notice of initiation of this investigation on May 5, 2026.\\1\\ On August 28, 2026, Commerce postponed the preliminary "
                "determination of this investigation, and the revised deadline is now November 4, 2026.\\2\\ Postponement of Final Determination and Extension of "
                "Provisional Measures Section 735(a)(2) of the Act provides that a final determination may be postponed until not later than 135 days after the date of "
                "publication of the preliminary determination if, in the event of an affirmative preliminary determination, a request for such postponement is made. "
                "Accordingly, Commerce will make its final determination no later than 135 days after the date of publication of this preliminary determination. "
                "Commerce intends to issue assessment instructions to CBP no earlier than 35 days after the date of publication of the final results.")
CORE_CVD_SCHED = ("Final Results Unless otherwise extended, we intend to issue the final results of this administrative review, which will include the results of "
                   "our analysis of the issues raised in the case briefs, within 120 days of publication of these preliminary results in the Federal Register, pursuant "
                   "to section 751(a)(3)(A) of the Act and 19 CFR 351.213(h). Notification to Interested Parties We are issuing these preliminary results.")
LPT_AD_PRELIM = ("On July 9, 2026, we extended the preliminary results of this review to no later than October 30, 2026.\\5\\ Disclosure Commerce intends to "
                 "disclose its calculations and analysis performed to interested parties for these preliminary results within five days of any public announcement. "
                 "Case briefs or other written comments may be submitted no later than seven days after the date on which the last verification report is issued.")
ITC_FINAL_SCHED = ("Staff report.--The prehearing staff report in the final phase of these investigations will be placed in the nonpublic record on January 6, 2026, "
                   "and a public version will be issued thereafter. Hearing.-- The Commission will hold a hearing in connection with the final phase of these "
                   "investigations beginning at 9:30 a.m. on January 20, 2027. Requests to appear at the hearing should be filed in writing with the Secretary to the "
                   "Commission on or before January 14, 2026. The deadline for filing posthearing briefs is 5:15 p.m. on January 27, 2027.")


class UsSchedule(unittest.TestCase):
    def test_relative_to_publication_and_past_dates_dropped(self):
        got = w.schedule_items(PTMEG_PRELIM, "2026-11-10", "Polytetramethylene Ether Glycol From the Republic of Korea: Preliminary Affirmative Determination "
                               "of Sales at Less Than Fair Value, Postponement of Final Determination", "International Trade Administration")
        self.assertEqual([(x["kind"], x["date"], x["how"]) for x in got], [("final", "2027-03-25", "관보 게재일+135일")])
        self.assertTrue(got[0]["quote"].startswith("Accordingly, Commerce will make its final determination no later than 135 days"))

    def test_admin_review_prelim(self):
        cvd = w.schedule_items(CORE_CVD_SCHED, "2026-10-08", "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Preliminary Results and "
                               "Recission, In Part, of Countervailing Duty Administrative Review; 2024", "International Trade Administration")
        self.assertEqual([(x["kind"], x["date"], x["how"]) for x in cvd], [("final", "2027-02-05", "관보 게재일+120일")])
        # 반덤핑 행정재심 예비 결과는 최종 시한 문장이 없다 — 법정 시한(19 U.S.C. 1675(a)(3)(A))
        ad = w.schedule_items(LPT_AD_PRELIM, "2026-11-02", "Large Power Transformers From the Republic of Korea: Preliminary Results of Antidumping Duty "
                              "Administrative Review; 2024-2025", "International Trade Administration")
        self.assertEqual([(x["kind"], x["date"], x.get("statutory")) for x in ad], [("final", "2027-03-02", True)])
        self.assertIn("연장 최대 180일", ad[0]["how"])

    def test_footnote_separators_do_not_glue_sentences(self):
        # 운영 11-20: 실제 본문은 각주 구분선·각주 번호 뒤에 '120 days' 문장이 붙어 있어 v1이 놓치고 법정 시한으로 적었다
        raw = ("pursuant to the Order.\\5\\ --------------------------------------------------------------------------- \\5\\ See Memorandum, ``Preliminary "
               "Decision Memorandum,'' dated concurrently with this notice. ---------------------------------------------------------------------------\n" + CORE_CVD_SCHED)
        got = w.schedule_items(raw, "2026-10-08", "Certain Corrosion-Resistant Steel Products From the Republic of Korea: Preliminary Results and Recission, In Part, "
                               "of Countervailing Duty Administrative Review; 2024", "International Trade Administration")
        self.assertEqual([(x["kind"], x["date"], x["how"], x.get("statutory")) for x in got], [("final", "2027-02-05", "관보 게재일+120일", None)])
        self.assertTrue(got[0]["quote"].startswith("Final Results Unless otherwise extended, we intend to issue the final results"))

    def test_itc_hearing_and_typo_dates(self):
        got = w.schedule_items(ITC_FINAL_SCHED, "2026-11-20", "Polytetramethylene Ether Glycol (PTMEG) from China, South Korea, Taiwan, and Vietnam; Scheduling of "
                               "the Final Phase of Antidumping Duty Investigations", "International Trade Commission")
        self.assertEqual([(x["kind"], x["date"]) for x in got], [("hearing", "2027-01-20")])   # 직원 보고서·출석 요청·서면(잡음)과 관보 오타 2026은 뺀다

    def test_case_merge_supersede_and_done(self):
        base = {"koreaInTitle": True, "url": "u", "named": [{"company": "LS일렉트릭"}], "beatProduct": True}
        t_pre = "Large Power Transformers From the Republic of Korea: Preliminary Results of Antidumping Duty Administrative Review; 2024-2025"
        rows = [dict(base, id="fr:1", date="2026-11-02", title=t_pre, dockets=["A-580-867"],
                     schedule={"v": 1, "items": [{"kind": "final", "date": "2027-03-02", "how": "법정", "quote": "q"}]})]
        a = w.us_ahead(rows, None, dt.date(2026, 11, 20))
        self.assertEqual([(x["case"], x["kind"], x["date"], x["named"], x["beat"]) for x in a], [("A-580-867:2024-2025", "final", "2027-03-02", ["LS일렉트릭"], True)])
        # 관보 45일 창에서 빠져도 남는다
        self.assertEqual(len(w.us_ahead([], a, dt.date(2026, 12, 30))), 1)
        # 연장 고시(늦게 게재)가 날짜를 바꾼다
        ext = dict(base, id="fr:2", date="2027-01-20", title="Large Power Transformers From the Republic of Korea: Extension of Time Limit for the Final Results "
                   "of Antidumping Duty Administrative Review; 2024-2025", dockets=["A-580-867"],
                   schedule={"v": 1, "items": [{"kind": "final", "date": "2027-04-30", "how": "관보 명시", "quote": "q2"}]})
        a2 = w.us_ahead([ext], a, dt.date(2027, 1, 21))
        self.assertEqual([(x["date"], x["pub"]) for x in a2], [("2027-04-30", "2027-01-20")])
        # 최종 결과가 게재되면 뺀다. 다른 해(2023-2024) 최종 결과는 이 일정을 지우지 않는다
        other = dict(base, id="fr:3", date="2027-01-25", title=t_pre.replace("Preliminary", "Final").replace("2024-2025", "2023-2024"), dockets=["A-580-867"])
        self.assertEqual(len(w.us_ahead([other], a2, dt.date(2027, 1, 26))), 1)
        fin = dict(base, id="fr:4", date="2027-04-20", title=t_pre.replace("Preliminary", "Final"), dockets=["A-580-867"])
        self.assertEqual(w.us_ahead([fin], a2, dt.date(2027, 4, 21)), [])
        # 지난 날짜(3일 넘게)는 뺀다
        self.assertEqual(w.us_ahead([], a2, dt.date(2027, 5, 4)), [])

    def test_statutory_deadline_passed_without_final_becomes_extension_guess(self):
        it = [{"case": "A-580-867:2024-2025", "kind": "final", "date": "2027-03-02", "how": "법정 시한(게재일+120일, 연장 최대 180일)", "statutory": True,
               "pub": "2026-11-02", "quote": "q", "title": "t", "url": "u", "named": [], "beat": True}]
        self.assertEqual(w.us_ahead([], it, dt.date(2027, 3, 10))[0]["date"], "2027-03-02")      # 게재 지연 10일 안 — 그대로
        g = w.us_ahead([], it, dt.date(2027, 3, 13))
        self.assertEqual((g[0]["date"], g[0]["first"], g[0]["extended"]), ("2027-05-01", "2027-03-02", True))
        self.assertIn("연장 추정(법정 최대 180일)", g[0]["how"])
        self.assertEqual(w.us_ahead([], g, dt.date(2027, 4, 1))[0]["date"], "2027-05-01")       # 다시 돌려도 한 번만 늦춘다
        self.assertEqual(w.us_ahead([], g, dt.date(2027, 5, 12)), [])                             # 180일+10일 지나면 뺀다
        # 120일 안에 최종 결과가 게재되면 연장 추정 없이 빠진다
        fin = {"koreaInTitle": True, "id": "fr:9", "date": "2027-03-09", "dockets": ["A-580-867"], "url": "u",
               "title": "Large Power Transformers From the Republic of Korea: Final Results of Antidumping Duty Administrative Review; 2024-2025"}
        self.assertEqual(w.us_ahead([fin], it, dt.date(2027, 3, 13)), [])

    def test_federal_register_reads_schedule_once(self):
        fr = {"results": [{"title": "Polytetramethylene Ether Glycol From the Republic of Korea: Preliminary Affirmative Determination of Sales at Less Than Fair "
                                    "Value, Postponement of Final Determination, and Extension of Provisional Measures",
                           "publication_date": "2026-11-10", "document_number": "2026-22941", "html_url": "https://www.federalregister.gov/d/2026-22941",
                           "type": "Notice", "agencies": [{"name": "International Trade Administration"}], "docket_ids": ["A-580-917"],
                           "raw_text_url": "https://www.federalregister.gov/full_text/2026-22941.txt"}]}
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(url)
            if url == w.FR_API:
                return R(body=fr)
            if url == w.PI_API:
                return R(body={"results": []})
            return R(text=PTMEG_PRELIM)
        rows, err, read = w.federal_register(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual(rows[0]["schedule"], {"v": w.SCHED_RULES, "items": [w.schedule_items(PTMEG_PRELIM, "2026-11-10", rows[0]["title"], "International Trade Administration")[0]]})
        self.assertEqual(read, 1)
        _, _, read2 = w.federal_register(NOW, {"federalRegister": rows}, get=get, sleep=lambda s: None)
        self.assertEqual(read2, 0)
        # 일정 규칙 전에 읽어 둔 줄(schedule 없음)은 한 번 다시 읽는다
        old = [{k: v for k, v in rows[0].items() if k != "schedule"}]
        again, _, read3 = w.federal_register(NOW, {"federalRegister": old}, get=get, sleep=lambda s: None)
        self.assertEqual((read3, again[0]["schedule"]["items"][0]["date"]), (1, "2027-03-25"))


class ThirdCountry(unittest.TestCase):
    """12-07: 관보 질의가 'Korea' 하나라 다른 나라산 사건에 출입처 해외 법인이 나온 고시를 못 봤다(EU는 본문 이름으로 잡음)."""
    MAIN = {"results": [{"title": "Certain Hot-Rolled Steel Flat Products From the Republic of Korea: Notice of Court Decision", "publication_date": "2026-10-21",
                         "html_url": "https://www.federalregister.gov/d/2026-30001", "document_number": "2026-30001",
                         "agencies": [{"name": "International Trade Administration"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-30001.txt"}]}

    @staticmethod
    def doc(no, title, date):
        return {"title": title, "publication_date": date, "html_url": f"https://www.federalregister.gov/d/{no}", "document_number": no,
                "agencies": [{"name": "International Trade Administration"}], "raw_text_url": f"https://www.federalregister.gov/full_text/{no}.txt"}

    def setUp(self):
        self.third = {"results": [
            self.doc("2026-31001", "Crystalline Silicon Photovoltaic Cells, Whether or Not Assembled Into Modules, From Malaysia: Preliminary Results of "
                     "Antidumping Duty Administrative Review; 2025-2026", "2026-10-20"),
            self.doc("2026-31002", "Passenger Vehicle and Light Truck Tires From the Socialist Republic of Vietnam: Rescission of Antidumping Duty "
                     "Administrative Review", "2026-10-22"),
            self.doc("2026-29001", "Certain Corrosion-Resistant Steel Products From Mexico: Final Results of Antidumping Duty Administrative Review",
                     "2026-09-20"),
            self.MAIN["results"][0]]}                                         # 첫 질의에도 있는 문서 — 한 번만
        self.bodies = {
            "2026-30001": "<pre>POSCO\n</pre>",
            "2026-31001": "<pre>Preliminary Results of Review\nWe preliminarily determine that the following weighted-average dumping margins exist:\n"
                          "Exporter/producer Weighted-average dumping margin (percent)\nHanwha Q CELLS Malaysia Sdn. Bhd 12.34\n</pre>",
            "2026-31002": "<pre>Commerce is rescinding this review with respect to Sailun Group Co., Ltd.\n</pre>",
            "2026-29001": "<pre>Final Results\nPOSCO Mexico S.A. de C.V 3.21\n</pre>"}
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        if url == w.FR_API:
            term = dict(params or []).get("conditions[term]")
            self.calls.append(("LIST", "third" if term == w.THIRD_TERM else term))
            return R(body=self.third if term == w.THIRD_TERM else self.MAIN)
        if "full_text" in url:
            no = url.rsplit("/", 1)[1].replace(".txt", "")
            self.calls.append(("BODY", no))
            return R(text=self.bodies[no])
        return R(404)

    def test_beat_overseas_unit_in_another_countrys_case_is_kept_once(self):
        stored = {"id": "fr:2026-20000", "date": "2026-10-01", "title": "x From the Republic of Korea", "named": [], "koreaInTitle": True, "omnibus": False}
        rows, err, read = w.federal_register(NOW, {"federalRegister": [stored]}, get=self.get, sleep=lambda s: None, third_query=True)
        info = w.federal_register.third
        byid = {r["id"]: r for r in rows}
        self.assertEqual(self.calls.count(("LIST", "third")), 1)
        self.assertEqual([c[1] for c in self.calls if c[0] == "BODY"].count("2026-30001"), 1)   # 두 질의에 다 나온 문서는 한 번만 읽음
        sol = byid["fr:2026-31001"]
        self.assertEqual((sol["thirdCountry"], sol["omnibus"], sol["koreaInTitle"], [n["company"] for n in sol["named"]]), (True, False, False, ["한화솔루션"]))
        self.assertNotIn("baseline", sol)                                    # 게재 7일 — 새 항목
        self.assertNotIn("fr:2026-31002", byid)                              # 출입처 이름 없음 — 버리고 번호만 기억
        self.assertTrue(byid["fr:2026-29001"]["baseline"])                   # 게재 37일 전 문서를 질의를 넓혀 처음 읽음 — 기준선
        self.assertEqual((info["returned"], info["candidates"], info["kept"], info["noName"]), (4, 3, 2, 1))
        self.assertEqual(info["checked"], ["2026-31002"])
        # 다음 실행: 남긴 문서·이름 없던 문서 모두 본문을 다시 안 읽는다
        self.calls.clear()
        again, _, read2 = w.federal_register(NOW, {"federalRegister": rows, "frThirdChecked": info["checked"]}, get=self.get, sleep=lambda s: None,
                                             third_query=True)
        self.assertEqual([c for c in self.calls if c[0] == "BODY"], [])
        self.assertEqual({r["id"] for r in again} & {"fr:2026-31001", "fr:2026-29001"}, {"fr:2026-31001", "fr:2026-29001"})
        self.assertTrue({r["id"]: r for r in again}["fr:2026-29001"]["baseline"])

    def test_beat_name_only_in_a_cited_court_case_is_not_a_beat_company_12_24(self):
        # 12-24 운영: 독일산 단조 블록 판결 고시(2026-26339)가 판례 인용 속 'Hyundai Steel'로 '본문에 현대제철' B가 됐다
        self.third["results"].append(self.doc("2026-26339", "Forged Steel Fluid End Blocks From Germany: Notice of Court Decision Not in Harmony "
                                              "with the Final Determination of Antidumping Investigation", "2026-10-21"))
        self.bodies["2026-26339"] = ("<pre>Commerce's reliance on the decision of the U.S. Court of Appeals for the Federal Circuit (Federal Circuit) in Hyundai Steel and\n"
                                     "Hyundai Steel Co., Ltd. v. United States, 19 F.4th 1346, 1352 (Fed. Cir. 2021) (Hyundai Steel)).\n"
                                     "In Hyundai Steel, the court held that Commerce may consider the particular market situation.\n"
                                     "BGH Edelstahl Siegen GmbH 4.79\n</pre>")
        rows, _, _ = w.federal_register(NOW, {"federalRegister": [{"id": "fr:x", "title": "x"}]}, get=self.get, sleep=lambda s: None, third_query=True)
        self.assertNotIn("fr:2026-26339", {r["id"] for r in rows})
        checked = w.federal_register.third["checked"]
        self.assertIn("2026-26339", checked)
        # 같은 이름이 세율 줄에도 나오면 출입처 이름으로 센다(인용 줄만일 때만 뺀다)
        self.assertEqual([n["company"] for n in w.named_companies(self.bodies["2026-26339"] + "\nHyundai Steel Co., Ltd. 3.10\n", third=True)], ["현대제철"])
        # 제목에 한국이 든 고시는 그대로(그 회사 자기 사건의 판결일 수 있다)
        self.assertEqual([n["company"] for n in w.named_companies(self.bodies["2026-26339"])], ["현대제철"])
        # 이 규칙 전에 이름을 저장해 둔 다른 나라산 줄은 한 번 다시 읽어 걸러낸다
        old = {"id": "fr:2026-26339", "date": "2026-10-21", "title": self.third["results"][-1]["title"], "thirdCountry": True,
               "koreaInTitle": False, "omnibus": False, "named": [{"company": "현대제철", "lines": ["x"], "mentions": 3}]}
        self.calls.clear()
        again, _, _ = w.federal_register(NOW, {"federalRegister": rows + [old], "frThirdChecked": checked}, get=self.get, sleep=lambda s: None, third_query=True)
        self.assertIn(("BODY", "2026-26339"), self.calls)
        self.assertNotIn("fr:2026-26339", {r["id"] for r in again})
        self.assertEqual([c for c in self.calls if c[0] == "BODY" and c[1] != "2026-26339"], [])   # 새 규칙으로 읽은 줄은 다시 안 읽는다

    def test_third_country_deadlines_go_to_the_calendar_with_their_own_case_number(self):
        rows, _, _ = w.federal_register(NOW, {"federalRegister": [{"id": "fr:x", "title": "x"}]}, get=self.get, sleep=lambda s: None, third_query=True)
        sol = {r["id"]: r for r in rows}["fr:2026-31001"]
        self.assertEqual([(i["kind"], i["date"], i.get("statutory")) for i in sol["schedule"]["items"]], [("final", "2027-02-17", True)])
        ahead = w.us_ahead(rows, None, NOW.date())
        [it] = [i for i in ahead if i.get("doc") == "fr:2026-31001"]
        self.assertEqual((it["kind"], it["third"], it["named"]), ("final", True, ["한화솔루션"]))
        # 다른 나라산 사건도 사건 번호로 묶는다(품목 이름만 보면 나라가 다른 같은 품목 사건이 섞인다)
        self.assertEqual(w.case_key({"title": "Crystalline Silicon Photovoltaic Cells From Malaysia: Preliminary Results; 2025-2026", "dockets": ["A-557-827"]}),
                         "A-557-827:2025-2026")
        self.assertEqual(w.case_key({"title": "Certain Pipe From the Republic of Korea: Final Results; 2024-2025", "dockets": ["A-580-809"]}), "A-580-809:2024-2025")

    def test_public_inspection_third_country_is_read_before_publication_12_07(self):
        # 사전 공개본(게재 전)에 다른 나라산 사건 — 줄인 제목에 Korea가 없는 상무부 문서는 본문에 출입처 이름이 있을 때만 남긴다
        pi = {"results": [
            {"document_number": "2026-32001", "toc_doc": "Passenger Vehicle and Light Truck Tires From Vietnam: Preliminary Results of Antidumping Duty Administrative Review",
             "agencies": [{"slug": "international-trade-administration", "name": "International Trade Administration"}], "publication_date": "2026-10-28",
             "html_url": "https://www.federalregister.gov/public-inspection/2026-32001/x", "raw_text_url": "https://www.federalregister.gov/full_text/2026-32001.txt",
             "filed_at": "2026-10-27T08:45:00-04:00", "docket_numbers": ["A-552-833"]},
            {"document_number": "2026-32002", "toc_doc": "Certain Aluminum Foil From China: Final Results",
             "agencies": [{"slug": "international-trade-administration"}], "publication_date": "2026-10-28",
             "raw_text_url": "https://www.federalregister.gov/full_text/2026-32002.txt", "filed_at": "2026-10-27T08:45:00-04:00"},
            {"document_number": "2026-32003", "toc_doc": "Initiation of Antidumping and Countervailing Duty Administrative Reviews",
             "agencies": [{"slug": "international-trade-administration"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-32003.txt",
             "filed_at": "2026-10-27T08:45:00-04:00"},
            {"document_number": "2026-32004", "toc_doc": "Certain Vehicles; Institution of Investigation",
             "agencies": [{"slug": "international-trade-commission"}], "raw_text_url": "https://www.federalregister.gov/full_text/2026-32004.txt",
             "filed_at": "2026-10-27T08:45:00-04:00"}]}
        self.bodies["2026-32001"] = ("<pre>[A-552-833]\nPassenger Vehicle and Light Truck Tires From the Socialist Republic of Vietnam: Preliminary Results of "
                                     "Antidumping Duty Administrative Review; 2025-2026\nAGENCY: Enforcement and Compliance\nKumho Tire (Vietnam) Co., Ltd. 5.67\n</pre>")
        self.bodies["2026-32002"] = "<pre>[A-570-053]\nCertain Aluminum Foil From the People's Republic of China: Final Results\nAGENCY: x\nJiangsu Co 10.0\n</pre>"

        def get(url, params=None, headers=None, timeout=None):
            if url == w.PI_API:
                self.calls.append(("PI",))
                return R(body=pi)
            return self.get(url, params, headers, timeout)
        w.pi_documents = REAL_PI                                              # 이 파일은 사전 공개본을 기본으로 끈다
        try:
            self._pi_third(get)
        finally:
            w.pi_documents = lambda get, have, **_: ([], None)

    def _pi_third(self, get):
        rows, _, _ = w.federal_register(NOW, {"federalRegister": [{"id": "fr:x", "title": "x"}]}, get=get, sleep=lambda s: None, third_query=True)
        info = w.federal_register.third
        byid = {r["id"]: r for r in rows}
        tyre = byid["fr:2026-32001"]
        self.assertEqual((tyre["thirdCountry"], tyre["pi"], tyre["title"][:44], [n["company"] for n in tyre["named"]]),
                         (True, True, "Passenger Vehicle and Light Truck Tires From", ["금호타이어"]))
        self.assertNotIn("fr:2026-32002", byid)                               # 출입처 이름 없음
        bodies = [c[1] for c in self.calls if c[0] == "BODY"]
        self.assertNotIn("2026-32003", bodies)                               # 연례 재심 개시 묶음 고시·ITC 337 문서는 후보가 아니다
        self.assertNotIn("2026-32004", bodies)
        self.assertEqual(bodies.count("2026-32001"), 1)                       # 본문은 한 번만
        self.assertEqual(info["pi"], 2)
        self.assertIn("2026-32002", info["checked"])
        # 다음 실행: 이름 없던 사전 공개본은 다시 안 읽고, 남긴 것은 저장된 제목·이름을 쓴다
        self.calls.clear()
        again, _, _ = w.federal_register(NOW, {"federalRegister": rows, "frThirdChecked": info["checked"]}, get=get, sleep=lambda s: None, third_query=True)
        self.assertEqual([c for c in self.calls if c[0] == "BODY"], [])
        self.assertIn("fr:2026-32001", {r["id"] for r in again})
        # 끈 호출(시험·직접 호출)은 사전 공개본 다른 나라산 후보를 모으지 않는다
        self.calls.clear()
        w.federal_register(NOW, None, get=get, sleep=lambda s: None)
        self.assertNotIn("2026-32001", [c[1] for c in self.calls if c[0] == "BODY"])

    def test_third_query_failure_is_not_a_list_failure_and_off_by_default(self):
        def bad(url, params=None, headers=None, timeout=None):
            if url == w.FR_API and dict(params or []).get("conditions[term]") == w.THIRD_TERM:
                return R(503)
            return self.get(url, params, headers, timeout)
        rows, err, _ = w.federal_register(NOW, None, get=bad, sleep=lambda s: None, third_query=True)
        self.assertIsNone(err)
        self.assertEqual(w.federal_register.third["error"], "출입처 이름 질의 HTTP 503")
        self.assertEqual([r["id"] for r in rows], ["fr:2026-30001"])
        self.calls.clear()
        w.federal_register(NOW, None, get=self.get, sleep=lambda s: None)
        self.assertNotIn(("LIST", "third"), self.calls)                      # 기본은 끔(시험·직접 호출)


class Stages(unittest.TestCase):
    def test_itc_determinations_and_scheduling_are_not_termination_or_final_12_07(self):
        # 'Determinations' 안의 'termination' — ITC 일몰 재심 '유지' 판정이 '철회·종료'로 떴다. ITC 일정 공고는 '최종 판정'으로 떴다.
        self.assertEqual(w.stage_of("Welded Line Pipe From South Korea and Turkey; Determinations"), "ITC 판정")
        self.assertEqual(w.stage_of("Large Power Transformers From Korea; Determination"), "ITC 판정")
        self.assertEqual(w.stage_of("Polytetramethylene Ether Glycol (PTMEG) From China, South Korea, Taiwan, and Vietnam; Scheduling of the Final Phase of "
                                    "Antidumping Duty Investigations"), "일정 공고")
        self.assertEqual(w.stage_of("Certain Pipe From Korea: Revocation of Antidumping Duty Order"), "철회·종료")
        self.assertEqual(w.stage_of("Certain Hot-Rolled Steel Flat Products From the Republic of Korea: Preliminary Results and Rescission, in Part"), "예비 판정")
        self.assertEqual(w.stage_of("Polytetramethylene Ether Glycol From the Republic of Korea: Preliminary Affirmative Determination of Sales at Less Than Fair Value"),
                         "예비 판정")


class PriorWait(unittest.TestCase):
    """12-19: 베트남산 타이어 상계관세 최종(금호타이어 3.55%)이 나흘째 '직전 판정 아직 안 읽음'인데 로그에는 이유가 없었다."""
    T = "Passenger Vehicle and Light Truck Tires From the Socialist Republic of Vietnam: Final Results of the Countervailing Duty Administrative Review; 2024"

    def doc(self, no, title, date, dockets):
        return {"title": title, "publication_date": date, "html_url": f"https://www.federalregister.gov/d/{no}", "document_number": no,
                "agencies": [{"name": "International Trade Administration"}], "raw_text_url": f"https://www.federalregister.gov/full_text/{no}.txt",
                "docket_ids": dockets}

    def run_fr(self, dockets, budget):
        cur = self.doc("2026-40001", self.T, "2026-10-25", dockets)
        old = self.doc("2025-11111", self.T.replace("2024", "2023"), "2025-10-20", dockets)
        bodies = {"2026-40001": "<pre>Final Results\nKumho Tire (Vietnam) Co., Ltd........................... 3.55\n</pre>",
                  "2025-11111": "<pre>Final Results\nKumho Tire (Vietnam) Co., Ltd........................... 1.20\n</pre>"}

        def get(url, params=None, headers=None, timeout=None):
            p = dict(params or [])
            if url == w.FR_API:
                if "conditions[docket_id]" in p:
                    return R(body={"results": [cur, old]})
                return R(body={"results": [cur] if p.get("conditions[term]") == w.THIRD_TERM else []})
            if url == w.PI_API:
                return R(body={"results": []})
            if "full_text" in url:
                return R(text=bodies[url.rsplit("/", 1)[1].replace(".txt", "")])
            return R(404)
        with mock.patch.object(w, "PRIOR_BUDGET", budget):
            rows, _, _ = w.federal_register(NOW, {"federalRegister": [{"id": "fr:x", "title": "x"}]}, get=get, sleep=lambda s: None, third_query=True)
        return rows[0]

    def test_reason_is_kept_when_prior_is_not_looked_up(self):
        row = self.run_fr(["C-552-829"], 0)
        self.assertEqual((row.get("prior"), row["priorWait"]), (None, "실행당 한도"))
        self.assertEqual(self.run_fr([], 6)["priorWait"], "사건 번호 없음")
        got = self.run_fr(["C-552-829"], 6)
        self.assertEqual((got["prior"]["final"]["rates"], got.get("priorWait")), ({"금호타이어": 1.2}, None))
        note = w.prior_wait_note([row, {"id": "fr:2026-1", "priorWait": "실행당 한도"}, {"id": "fr:2026-2"}])
        self.assertEqual(note, " · 직전 판정 대기 실행당 한도 2(2026-40001, 2026-1)")
        self.assertEqual(w.prior_wait_note([{"id": "fr:2026-2"}]), "")


class ReuploadedNotice(unittest.TestCase):
    def test_attachment_size_change_alone_is_not_a_new_line_12_22(self):
        old = {"2026/053 [PDF 169.98 KB] Hollow structural sections Expiry of measures Korea 04/05/2026": "/a.pdf"}
        now = {"2026/053 [PDF 171.02 KB] Hollow structural sections Expiry of measures Korea 04/05/2026": "/a_1.pdf",
               "2026/158 [PDF 1.22 MB] 698 Aluminium zinc coated steel (≥600mm) Findings of Continuation 698 Korea, Vietnam 21/12/2026": "/b.pdf"}
        self.assertEqual(w.new_lines(now, old), [list(now)[1]])
        # 공지 번호·글자가 다르면 그대로 새 줄
        self.assertEqual(w.new_lines({"2026/054 [PDF 169.98 KB] Hollow structural sections Korea 04/05/2026": None}, old),
                         ["2026/054 [PDF 169.98 KB] Hollow structural sections Korea 04/05/2026"])
        self.assertEqual(w.same_line("12 - Steel [pdf 288 KB] Appendix A [pdf 224 KB]"), "Steel Appendix A")
