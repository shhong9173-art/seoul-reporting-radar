"""Official page watch: signal extraction, diff vs previous, Wayback baseline on first sight, failures not 'unchanged'."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import page_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 27, 6, 0, tzinfo=KST)
PAD = "<p>" + "filler text " * 300 + "</p>"
OLD = f"<html><head><title>2026 IONIQ 6 N | Hyundai</title></head><body><h1>2026 IONIQ 6 N</h1><p>Coming 2026. Get updates.</p>{PAD}</body></html>"
NEW = (f"<html><head><title>2027 IONIQ 6 N | Hyundai</title><script>var x='Coming Spring 2020';</script></head><body><h1>2027 IONIQ 6 N</h1>"
       f"<p>Coming Spring 2027, extremely limited availability.</p><p>Starting MSRP $65,000</p>{PAD}</body></html>")
PAGE = {"id": "hyundai-us-ioniq-6-n", "company": "현대차", "label": "현대차 미국 아이오닉6 N", "url": "https://www.hyundaiusa.com/us/en/vehicles/ioniq-6-n", "kind": "model"}


class R:
    def __init__(self, code=200, text="", body=None, url=None):
        self.status_code, self.text, self.body = code, text, body
        if url:
            self.url = url

    def json(self):
        return self.body


class Signals(unittest.TestCase):
    def test_extracts_timing_limited_price_models_and_ignores_scripts(self):
        s = w.signals(w.visible_text(NEW))
        self.assertIn("Coming Spring 2027", s["timing"])
        self.assertNotIn("Coming Spring 2020", " ".join(s["timing"]))
        self.assertIn("extremely limited availability", s["limited"])
        self.assertIn("Starting MSRP $65,000", s["price"])
        self.assertIn("2027 IONIQ 6 N", s["models"])

    def test_diff(self):
        added, removed = w.diff(w.signals(w.visible_text(OLD)), w.signals(w.visible_text(NEW)))
        self.assertIn("Coming Spring 2027", added["timing"])
        self.assertIn("Coming 2026", removed["timing"])
        self.assertIn("Get updates", removed["status"])

    def test_escaped_tags_do_not_leak_and_old_lines_with_tags_are_not_a_change_12_12(self):
        # 12-09 운영: 기아 미국 EV6 문구에 '&lt;p&gt;'가 풀린 '<p>'가 섞여 「available towing capacity Disclaimers <p>2026」으로 보였다
        page = f"<html><body><div data-x='y'>towing &lt;p&gt;Coming 2027&lt;/p&gt; and &lt;br/&gt;Starting MSRP $41,000 for &lt;5 seats</div>{PAD}</body></html>"
        text = w.visible_text(page)
        self.assertNotIn("<p>", text)
        self.assertNotIn("<br/>", text)
        self.assertIn("<5 seats", text)
        sig = w.signals(text)
        self.assertEqual(sig["timing"], ["Coming 2027"])
        # 태그가 섞인 채 저장된 예전 문구와 걷어 낸 새 문구는 같은 줄 — 변경 아님
        self.assertEqual(w.diff({"timing": ["Coming <p>2027"]}, {"timing": ["Coming 2027"]}), ({}, {}))


class Run(unittest.TestCase):
    def test_first_sight_uses_wayback_baseline(self):
        def get(url, params=None, headers=None, timeout=None, allow_redirects=True):
            if "archive.org/wayback/available" in url:
                self.assertEqual(params["timestamp"], "20260912")
                return R(body={"archived_snapshots": {"closest": {"available": True, "status": "200", "timestamp": "20260910083000"}}})
            if url.startswith("https://web.archive.org/web/20260910083000id_/"):
                return R(text=OLD)
            return R(text=NEW)
        doc = w.run([PAGE], now=NOW, get=get, sleep=lambda s: None)
        ev = doc["events"][0]
        self.assertEqual(ev["baselineSource"], "웹 아카이브 사본")
        self.assertEqual(ev["baselineDate"], "2026-09-10")
        self.assertIn("Coming Spring 2027", ev["added"]["timing"])
        self.assertEqual(doc["pages"][0]["baseline"]["date"], "2026-09-10")

    def test_previous_state_is_the_baseline_and_no_change_means_no_event(self):
        prev_sig = w.signals(w.visible_text(NEW))
        prev = {"pages": [{**PAGE, "status": "ok", "signals": prev_sig, "lastOk": "2026-10-26T06:00:00+09:00"}],
                "events": [{"pageId": "x", "detectedAt": "2026-10-20T06:00:00+09:00"}, {"pageId": "old", "detectedAt": "2026-06-01T06:00:00+09:00"}]}
        doc = w.run([PAGE], now=NOW, previous=prev, get=lambda url, **k: R(text=NEW), sleep=lambda s: None)
        self.assertEqual([e["pageId"] for e in doc["events"]], ["x"])  # 90-day retention, nothing new
        changed = w.run([PAGE], now=NOW, previous={"pages": [{**PAGE, "status": "ok", "signals": w.signals(w.visible_text(OLD)),
                                                             "lastOk": "2026-10-26T06:00:00+09:00"}]},
                        get=lambda url, **k: R(text=NEW), sleep=lambda s: None)
        self.assertEqual(changed["events"][0]["baselineSource"], "직전 확인")
        self.assertEqual(changed["events"][0]["baselineDate"], "2026-10-26")

    def test_price_lines_carry_the_nearest_model_name(self):
        # 차종 목록 페이지: 가격만 바뀌면 어느 차인지 모른다(10-31 운영: 현대차 미국 차종 목록 '$26,900 … → $27,600 …')
        def page(e, t):
            return (f"<html><body><h2>2027 ELANTRA</h2><p>$ {e} * Starting MSRP</p><h2>2027 TUCSON Hybrid</h2>"
                    f"<p>${t} * Starting MSRP</p>{PAD}</body></html>")
        listing = {**PAGE, "id": "hyundai-us-vehicles", "label": "현대차 미국 차종 목록", "url": "https://www.hyundaiusa.com/us/en/vehicles"}
        first = w.run([listing], now=NOW, previous={"pages": [{**listing, "status": "ok", "lastOk": "2026-10-26T06:00:00+09:00",
                       "signals": w.signals(w.visible_text(page("26,900", "33,450"))), "priceModels": w.price_models(w.visible_text(page("26,900", "33,450")))}]},
                       get=lambda url, **k: R(text=page("27,600", "33,450")), sleep=lambda s: None)
        ev = first["events"][0]
        self.assertEqual(ev["added"]["price"], ["$ 27,600 * Starting MSRP"])
        self.assertEqual(ev["priceModels"], {"$ 27,600 * starting msrp": "ELANTRA", "$ 26,900 * starting msrp": "ELANTRA"})
        self.assertEqual(w.price_models(w.visible_text(page("1", "33,450")))["$33,450 * starting msrp"], "TUCSON Hybrid")

    def test_site_wide_menu_lines_are_separated_from_page_lines(self):
        nav_old = "<nav>IONIQ 6 N Coming 2026</nav>"
        nav_new = "<nav>IONIQ 6 N Coming 2027</nav>"
        def page(nav, body):
            return f"<html><body>{nav}<p>{body}</p>{PAD}</body></html>"
        pages = [dict(PAGE, id="a", url="https://www.hyundaiusa.com/us/en/vehicles/ioniq-5-n"),
                 dict(PAGE, id="b", url="https://www.hyundaiusa.com/us/en/vehicles/ioniq-9"),
                 dict(PAGE, id="c", url="https://www.hyundaiusa.com/us/en/vehicles/palisade")]
        first = w.run(pages, now=NOW, previous={"pages": [dict(p, status="ok", signals={"timing": ["Coming 2026"]}, lastOk="2026-10-20") for p in pages]},
                      get=lambda url, **k: R(text=page(nav_new, "Starting at $59,900" if "ioniq-5-n" in url else "")), sleep=lambda s: None)
        # transition from records that still had menu lines: the menu change is one site event, not three page events
        site_ev = [e for e in first["events"] if e["scope"] == "site"]
        page_ev = [e for e in first["events"] if e["scope"] == "page"]
        self.assertEqual(len(site_ev), 1)
        self.assertEqual(site_ev[0]["removed"]["timing"], ["Coming 2026"])
        self.assertEqual([e["pageId"] for e in page_ev], ["a"])  # only the real page change (new price line)
        self.assertEqual(list(page_ev[0]["added"]), ["price"])
        self.assertNotIn("timing", page_ev[0].get("removed", {}))
        site = first["sites"]["hyundaiusa.com"]["signals"]
        self.assertIn("Coming 2027", site["timing"])
        a = next(p for p in first["pages"] if p["id"] == "a")
        self.assertTrue(a["specific"])
        self.assertNotIn("Coming 2027", a["signals"]["timing"])
        self.assertIn("Starting at $59,900", a["signals"]["price"])
        second = w.run(pages, now=NOW + dt.timedelta(days=1), previous=first,
                       get=lambda url, **k: R(text=page("<nav>IONIQ 6 N Coming Spring 2028</nav>", "Starting at $59,900" if "ioniq-5-n" in url else "")),
                       sleep=lambda s: None)
        new = [e for e in second["events"] if e["detectedAt"].startswith("2026-10-28")]
        self.assertEqual([e["scope"] for e in new], ["site"])
        self.assertIn("Coming Spring 2028", new[0]["added"]["timing"])

    def test_a_page_line_that_becomes_site_wide_is_not_reported_as_gone_from_the_page_12_22(self):
        def page(body):
            return f"<html><body><p>{body}</p>{PAD}</body></html>"
        pages = [dict(PAGE, id="a", url="https://www.hyundaiusa.com/us/en/vehicles/ioniq-5-n"),
                 dict(PAGE, id="b", url="https://www.hyundaiusa.com/us/en/vehicles/ioniq-9"),
                 dict(PAGE, id="c", url="https://www.hyundaiusa.com/us/en/vehicles/palisade")]
        first = w.run(pages, now=NOW, previous=None, get=lambda url, **k: R(text=page("Sold out" if "ioniq-5-n" in url else "Hello")), sleep=lambda s: None)
        self.assertIn("Sold out", next(p for p in first["pages"] if p["id"] == "a")["signals"]["status"])
        second = w.run(pages, now=NOW + dt.timedelta(days=1), previous=first,
                       get=lambda url, **k: R(text=page("Sold out" if "palisade" not in url else "Hello")), sleep=lambda s: None)
        new = [e for e in second["events"] if e["detectedAt"].startswith("2026-10-28")]
        self.assertEqual([e["scope"] for e in new], ["site"])          # 사이트 공통 '+ Sold out' 하나만
        self.assertIn("Sold out", new[0]["added"]["status"])
        self.assertFalse([e for e in new if e["pageId"] == "a"])       # 아이오닉5 N에서 '− sold out'이 뜨지 않음

    def test_blocked_page_is_failed_and_keeps_old_signals(self):
        prev = {"pages": [{**PAGE, "status": "ok", "signals": {"timing": ["Coming 2026"]}, "lastOk": "2026-10-26T06:00:00+09:00"}]}
        doc = w.run([PAGE], now=NOW, previous=prev, get=lambda url, **k: R(403, text="Access Denied"), sleep=lambda s: None)
        page = doc["pages"][0]
        self.assertEqual(page["status"], "failed")
        self.assertEqual(page["error"], "HTTP 403")
        self.assertEqual(page["signals"], {"timing": ["Coming 2026"]})
        self.assertEqual(doc["events"], [])
        self.assertEqual(doc["status"], "partial")
        short = w.fetch("u", get=lambda url, **k: R(200, text="<html>Access Denied</html>"))
        self.assertEqual(short["status"], "failed")


class Redirects(unittest.TestCase):
    """10-31 확인: kia.com/us/en/ev4 → 301 → 기아 미국 홈페이지. 그동안 'EV4' 이름으로 홈페이지 K4 가격을 비교했다."""
    EV4 = {"id": "kia-us-ev4", "company": "기아", "label": "기아 미국 EV4", "url": "https://www.kia.com/us/en/ev4", "kind": "model"}
    HOME = f"<html><head><title>Kia America</title></head><body><p>2027 K4 STARTING AT $22,390</p>{PAD}</body></html>"

    def home(self, url, **k):
        return R(text=self.HOME, url="https://www.kia.com/us/en")

    def test_same_page_ignores_scheme_www_slash_and_query(self):
        self.assertTrue(w.same_page("https://www.kia.com/us/en/ev9", "https://kia.com/us/en/ev9/?cid=x"))
        self.assertFalse(w.same_page("https://www.kia.com/us/en/ev4", "https://www.kia.com/us/en"))

    def test_first_sight_of_a_redirect_is_recorded_without_events_or_wayback(self):
        calls = []
        doc = w.run([self.EV4], now=NOW, get=lambda url, **k: calls.append(url) or self.home(url), sleep=lambda s: None)
        page = doc["pages"][0]
        self.assertEqual((page["status"], page["finalUrl"], page["signals"]), ("redirected", "https://www.kia.com/us/en", {}))
        self.assertEqual((doc["events"], doc["status"], calls), ([], "complete", [self.EV4["url"]]))  # 넘어감은 실패가 아니다

    def test_redirect_start_is_kept_across_runs(self):
        # 12-24: 넘어간 지 얼마인지 화면에 없었다 — 처음 넘어간 확인 시각을 이어 적는다
        first = w.run([self.EV4], now=NOW, get=self.home, sleep=lambda s: None)
        p1 = first["pages"][0]
        self.assertEqual((p1["redirectedSince"][:10], p1["redirectedSinceKnown"]), (NOW.isoformat()[:10], False))  # 첫 확인 — 그 전부터였을 수 있음
        later = w.run([self.EV4], now=NOW + dt.timedelta(days=5), previous=first, get=self.home, sleep=lambda s: None)
        self.assertEqual((later["pages"][0]["redirectedSince"], later["pages"][0]["redirectedSinceKnown"]), (p1["redirectedSince"], False))
        legacy = {"pages": [{**self.EV4, "status": "redirected", "finalUrl": "https://www.kia.com/us/en", "lastOk": "2026-11-01T06:30:00+09:00"}]}
        p3 = w.run([self.EV4], now=NOW, previous=legacy, get=self.home, sleep=lambda s: None)["pages"][0]
        self.assertEqual(p3["redirectedSinceKnown"], False)                                  # 예전 기록엔 시작 시각이 없다
        ok = {"pages": [{**self.EV4, "status": "ok", "finalUrl": self.EV4["url"], "signals": {"price": ["$1"]}, "lastOk": "2026-11-01T06:30:00+09:00"}]}
        p4 = w.run([self.EV4], now=NOW, previous=ok, get=self.home, sleep=lambda s: None)["pages"][0]
        self.assertEqual(p4["redirectedSinceKnown"], True)                                   # 직전에 제 페이지였으니 이번에 넘어감

    def test_legacy_record_marks_earlier_changes_as_the_target_pages(self):
        prev = {"pages": [{**self.EV4, "status": "ok", "signals": {"price": ["STARTING AT $ 22,390"]}, "lastOk": "2026-10-28T06:31:00+09:00"}],
                "events": [{"pageId": "kia-us-ev4", "scope": "page", "detectedAt": "2026-10-28T06:31:00+09:00", "added": {"price": ["STARTING AT $ 22,390"]}}]}
        doc = w.run([self.EV4], now=NOW, previous=prev, get=self.home, sleep=lambda s: None)
        self.assertEqual(len(doc["events"]), 1)  # 새 '넘어감' 이벤트는 없다(언제 넘어갔는지 모름)
        self.assertIn("이 주소는 https://www.kia.com/us/en(으)로 넘어가 있어 이 문구는 그 페이지 것이다", doc["events"][0]["redirectNote"])

    def test_known_page_moving_away_and_a_redirect_opening_are_events(self):
        prev = {"pages": [{**PAGE, "status": "ok", "finalUrl": PAGE["url"], "signals": w.signals(w.visible_text(NEW)), "lastOk": "2026-10-26T06:00:00+09:00"}]}
        doc = w.run([PAGE], now=NOW, previous=prev, get=lambda url, **k: R(text=self.HOME, url="https://www.hyundaiusa.com/us/en/vehicles"),
                    sleep=lambda s: None)
        ev = doc["events"][0]
        self.assertEqual((ev["kind"], ev["movedTo"]), ("moved", "https://www.hyundaiusa.com/us/en/vehicles"))
        self.assertIn("Coming Spring 2027", " ".join(ev["removed"]["timing"]))
        # 넘어가던 주소가 제 페이지로 열림 → '열림' 이벤트(지금 문구 전체), 웹 아카이브는 부르지 않는다
        calls = []
        opened = w.run([PAGE], now=NOW + dt.timedelta(days=1), previous=doc,
                       get=lambda url, **k: calls.append(url) or R(text=NEW, url=PAGE["url"]), sleep=lambda s: None)
        e = [x for x in opened["events"] if x.get("kind") == "opened"][0]
        self.assertEqual(e["openedFrom"], "https://www.hyundaiusa.com/us/en/vehicles")
        self.assertIn("Coming Spring 2027", " ".join(e["added"]["timing"]))
        self.assertEqual(calls, [PAGE["url"]])
        self.assertEqual(opened["pages"][0]["status"], "ok")


class TimingNotFeature(unittest.TestCase):
    def test_feature_availability_and_disclaimer_lines_are_not_launch_timing_12_12(self):
        # 12-12 운영: 사양·각주 문구가 '출시 시점'으로 잡혔다
        text = ("Available HTRAC AWD \u2060 HTRAC AWD available on all 2026 models. Heated seats available on all trims, standard 2027. "
                "Max available towing capacity Disclaimers 2026 Kia. Engine available as: Hybrid Disclaimers 2027. "
                "Coming Spring 2027. Available in dealerships early 2027. Expected early 2026.")
        timing = w.signals(text)["timing"]
        self.assertEqual(sorted(x.lower() for x in timing),
                         ["available in dealerships early 2027", "coming spring 2027", "expected early 2026"])
        # 예전 규칙으로 저장된 줄이 이번에 안 잡혀도 '빠짐'이 아니다 — 진짜 출시 시점 줄은 그대로 비교
        old = {"timing": ["available on 2027", "available towing capacity Disclaimers <p>2026", "Coming 2026"]}
        added, removed = w.diff(w.clean(old), {"timing": ["Coming Spring 2027"]})
        self.assertEqual(removed, {"timing": ["Coming 2026"]})
        self.assertEqual(added, {"timing": ["Coming Spring 2027"]})


if __name__ == "__main__":
    unittest.main()
