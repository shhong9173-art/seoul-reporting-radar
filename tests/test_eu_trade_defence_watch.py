"""EU 관보 무역구제 감시 — 탐침 19·20(11-19)의 실제 제목·CELEX·본문 모양으로."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eu_trade_defence_watch as w  # noqa: E402

KST = w.KST
NOW = dt.datetime(2026, 11, 19, 17, 50, tzinfo=KST)
T2547 = ("Commission Implementing Regulation (EU) 2026/2547 of 13 November 2026 imposing a definitive anti-dumping duty on imports of certain cold-rolled "
         "flat steel products originating in India, Japan, Taiwan, Türkiye and Vietnam")
T2345 = ("Commission Implementing Regulation (EU) 2026/2345 of 23 October 2026 making imports of certain Polyvinyl chloride (PVC) originating in the "
         "People’s Republic of China, Republic of Korea, Mexico and Taiwan subject to registration")
T2391 = ("Commission Implementing Regulation (EU) 2026/2391 of 29 October 2026 making imports of certain cellulose ethers originating in the People’s "
         "Republic of China and the Republic of Korea subject to registration")
T2311 = ("Commission Implementing Regulation (EU) 2026/2311 of 19 October 2026 imposing a definitive anti-dumping duty on imports of certain heavyweight "
         "thermal paper originating in the Republic of Korea following an expiry review")
TFIB = "Notice of initiation of an expiry review of the anti-dumping measures applicable to imports of optical fibre cables originating in the People’s Republic of China"
TCOURT = "Judgment of the Court (Fifth Chamber) of 12 November 2026.#A.A. v Wojewoda Śląski."
# 탐침 20에서 읽은 2026/2547 본문 대목(전문의 POSCO 문장, 결정부 제1조 표 줄)은 실제 글, 나머지는 줄임
BODY2547 = ("<p>(11) POSCO VIETNAM Co., Ltd, Ho Chi Minh City (‘POSVIET’) and Tatmetal Çelik Sanayi ve Ticaret A. Ş., Istanbul (‘Tatmetal’) alleged that the "
            "evidence of PMS included in the complaint with respect to Vietnam was insufficient. (12) Article 1(4) of the basic Regulation applies.</p>"
            "<p>HAS ADOPTED THIS REGULATION:</p><p>Article 1</p><p>1. A definitive anti-dumping duty is imposed on imports of certain cold-rolled flat steel products.</p>"
            "<table><tr><td>All other imports originating in Taiwan</td><td>27,0</td><td>8999</td></tr>"
            "<tr><td>Türkiye</td><td>Tatmetal Çelik Sanayi ve Ticaret A. Ş.</td><td>3,0</td><td>88GJ</td></tr>"
            "<tr><td>Vietnam</td><td>POSCO VIETNAM CO., LTD</td><td>16,0</td><td>88GO</td></tr>"
            "<tr><td>Other cooperating companies listed in the Annex</td><td>16,0</td><td>See Annex</td></tr></table>"
            "<p>Article 2</p><p>This Regulation shall enter into force on the day following that of its publication.</p>")
BODY2345 = ("<p>HAS ADOPTED THIS REGULATION:</p><p>Article 1</p><p>1. The customs authorities are hereby directed, under Article 14(5) of Regulation (EU) 2016/1036, "
            "to take the appropriate steps to register imports into the Union of certain polyvinyl chloride originating in the Republic of Korea.</p><p>Article 2</p>")


# 탐침 11-21 실제 사전 신고 본문(publications.europa.eu/resource/celex/52026M12609, 태그 뗀 글 — 2·4항 일부 줄임)
BODY12609 = ("Prior notification of a concentration (Case M.12609 – CERTARES / FS INTERNATIONAL / TRENITALIA FRANCE) Candidate case for simplified procedure (Text with EEA relevance) (C/2026/6131) 1. On 10 November 2026, the Commission received notification of a proposed concentration pursuant to Article 4 of Council Regulation (EC) No 139/2004 ( 1 ) . This notification concerns the following undertakings: — Certares Management LLC (‘Certares Management’, US), — FS International S.p.A. (‘FS International’, Italy), controlled by Ferrovie dello Stato Italiane S.p.A. (‘Ferrovie’), the holding company of the Italian state-owned railway group (‘Ferrovie Group’), — Trenitalia France S.A.S. (‘Trenitalia France’, France), currently wholly controlled by Ferrovie through FS International. Certares Management and FS International will acquire within the meaning of Article 3(1)(b) and 3(4) of the Merger Regulation joint control of Trenitalia France. The concentration is accomplished by way of purchase of shares. 2. The business activities of the undertakings concerned are the following: — Certares Management is an investment firm focused on the travel, tourism, and hospitality ecosystem, with global activities, — Ferrovie Group, through its subsidiaries, is active in the management of railway and road infrastructure. 3. The business activities of the undertaking Trenitalia France are the following: the provision of high-speed rail passenger transport services in France and on cross-border routes. 4. On preliminary examination, the Commission finds that the notified transaction could fall within the scope. 5. The Commission invites interested third parties to submit their possible observations on the proposed concentration to the Commission. Observations must reach the Commission not later than 10 days following the date of this publication.")
# 포스코 건(M.12449)은 공개 로그에 본문을 찍지 않아 꼴만 같은 시험용 글(당사자·사업 문장은 지어낸 것 — 수집기 시험 전용)
BODY12449 = ("Prior notification of a concentration (Case M.12449 – POSCO / JSW / SAFFRON / PMH) Candidate case for simplified procedure 1. On 19 October 2026, "
             "the Commission received notification of a proposed concentration pursuant to Article 4 of Council Regulation (EC) No 139/2004. This notification concerns "
             "the following undertakings: — POSCO Holdings Inc. (‘POSCO’, Republic of Korea), — JSW Steel Limited (‘JSW’, India), — Saffron JV Co (‘Saffron’, India). "
             "POSCO and JSW will acquire within the meaning of Article 3(1)(b) and 3(4) of the Merger Regulation joint control of Saffron. The concentration is "
             "accomplished by way of purchase of shares in a newly created company constituting a joint venture. 2. The business activities of the undertakings "
             "concerned are the following: — POSCO: steel production, — JSW: steel production in India. 3. The business activities of the undertaking Saffron are the "
             "following: steel production in India. 4. On preliminary examination, the Commission finds that the notified transaction could fall within the scope. "
             "Observations must reach the Commission not later than 10 days following the date of this publication.")


class R:
    def __init__(self, status=200, data=None, text=""):
        self.status_code, self._d, self.text = status, data, text

    def json(self):
        return self._d


def rows(*items):
    return {"results": {"bindings": [{"celex": {"value": c}, "date": {"value": d}, "title": {"value": t}} for c, d, t in items]}}


BASE = [("32026R2345", "2026-10-23", T2345), ("32026R2391", "2026-10-29", T2391), ("62025CJ0254", "2026-11-12", TCOURT),
        ("52026XC06025", "2026-11-17", TFIB), ("02023R0265-20261021", "2026-10-21", "Commission Implementing Regulation (EU) 2023/265 (consolidated)")]


def fake(listed, bodies=None, fail=(), mergers=(), cbam=(), dg=None):
    calls = []
    bodies = {"32026R2547": BODY2547, "32026R2345": BODY2345, **(bodies or {})}

    def get(url, params=None, headers=None, timeout=None):
        merger = bool(params) and '"concentration"' in params.get("query", "")
        cb = bool(params) and "CBAM" in params.get("query", "")
        calls.append(url if not params else "SPARQL-M" if merger else "SPARQL-C" if cb else "SPARQL")
        if url == w.SPARQL and merger:
            return R(503) if "merger" in fail else R(200, rows(*mergers))
        if url == w.SPARQL and cb:
            return R(503) if "cbam" in fail else R(200, rows(*cbam))
        if url == w.SPARQL:
            return R(503) if "sparql" in fail else R(200, rows(*listed))
        if url == w.DG_NEWS:
            return R(503) if "dgnews" in fail else R(200, text=DG_QUIET if dg is None else dg)
        celex = url.rsplit("/", 1)[-1]
        if celex in fail:
            return R(500)
        return R(200, text=bodies.get(celex, "<p>HAS ADOPTED THIS REGULATION: Article 1 nothing Article 2</p>"))
    return get, calls


class Eu(unittest.TestCase):
    def test_first_run_baseline_then_posco_vietnam_regulation_is_event(self):
        get, calls = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual(doc["events"], [])
        ids = {r["id"]: r for r in doc["records"]}
        self.assertEqual(list(ids), ["euoj:32026R2345"])                     # 한국 PVC 수입 등록만(셀룰로스 에테르는 업종 밖)
        self.assertEqual((ids["euoj:32026R2345"]["kind"], ids["euoj:32026R2345"]["tier"], ids["euoj:32026R2345"]["baseline"]), ("수입 등록", "B", True))
        self.assertNotIn(w.CELLAR + "62025CJ0254", calls)                    # 법원 판결·통합본은 목록에서 뺀다
        self.assertNotIn(w.CELLAR + "32026R2391", calls)                     # 업종 밖 품목은 본문을 안 받는다
        self.assertNotIn(w.CELLAR + "52026XC06025", calls)                   # 중국산 재심 개시(제목에 한국 없음)
        # 다음 실행: 제목에 한국이 없는 냉연 확정 규정 — 본문에 포스코 베트남이 수출자
        get2, calls2 = fake(BASE + [("32026R2547", "2026-11-13", T2547)])
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertEqual(calls2, ["SPARQL", w.CELLAR + "32026R2547", "SPARQL-M", "SPARQL-C", w.DG_NEWS])   # 본 문서는 다시 안 받는다(끝은 기업결합·CBAM 목록·집행위 소식)
        self.assertEqual(len(doc2["events"]), 1)
        e = doc2["events"][0]
        self.assertEqual((e["id"], e["tier"], e["kind"], e["companies"], e["number"], e["date"], e["korea"]),
                         ("euoj:32026R2547", "A", "EU 관보 무역구제(확정 관세)", ["포스코"], "2026/2547", "2026-11-13", False))
        self.assertEqual(e["product"], "cold-rolled flat steel products")
        self.assertIn("EU 관보 무역구제 — 확정 관세: 2026/2547 「Commission Implementing Regulation (EU) 2026/2547", e["text"])
        self.assertIn("· 본문에 출입처 포스코 · 제1조 세율 POSCO VIETNAM CO., LTD 16.0%(88GO) · 본문 대목 「(11) POSCO VIETNAM Co., Ltd, Ho Chi Minh City", e["text"])
        self.assertIn("출입처 해외 법인이 수출자로 나온 것은 그 나라산 조치", e["text"])
        self.assertEqual(e["url"], "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32026R2547")
        get3, calls3 = fake(BASE + [("32026R2547", "2026-11-13", T2547)])
        self.assertEqual(len(w.run(NOW + dt.timedelta(hours=6), doc2, get=get3, sleep=lambda s: None)["events"]), 1)
        self.assertEqual(calls3, ["SPARQL", "SPARQL-M", "SPARQL-C", w.DG_NEWS])

    def test_beat_product_regulation_without_beat_names_is_dropped(self):
        get, _ = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        t = T2547.replace("2026/2547", "2026/2600").replace("cold-rolled flat steel", "certain hot-rolled flat steel")
        get2, calls2 = fake(BASE + [("32026R2600", "2026-11-18", t)], bodies={"32026R2600": "<p>HAS ADOPTED THIS REGULATION: Article 1 Tata Steel 10,0 C123 Article 2</p>"})
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertIn(w.CELLAR + "32026R2600", calls2)
        self.assertEqual(doc2["events"], [])                                 # 제목에 한국 없고 본문에 출입처 이름 없음
        self.assertEqual(doc2["skipped"], 1 + 0)

    def test_korea_title_beat_product_definitive_is_a_even_without_names(self):
        get, _ = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        t = "Commission Implementing Regulation (EU) 2026/2700 of 18 November 2026 imposing a provisional anti-dumping duty on imports of certain polyvinyl chloride originating in the Republic of Korea"
        get2, _ = fake(BASE + [("32026R2700", "2026-11-18", t)])
        e = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)["events"][0]
        self.assertEqual((e["tier"], e["kind"], e["korea"], e["companies"]), ("A", "EU 관보 무역구제(잠정 관세)", True, []))
        self.assertIn("본문에 출입처 이름 없음(한국산 품목)", e["text"])

    def test_body_budget_and_failures_carry_over(self):
        get, _ = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        get2, _ = fake(BASE + [("32026R2547", "2026-11-13", T2547)], fail=("32026R2547",))
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["status"], doc2["events"]), ("partial", []))
        self.assertNotIn("32026R2547", doc2["seen"])                          # 못 읽은 본문은 다음 실행에 다시
        get3, _ = fake(BASE + [("32026R2547", "2026-11-13", T2547)])
        self.assertEqual([e["id"] for e in w.run(NOW + dt.timedelta(hours=6), doc2, get=get3, sleep=lambda s: None)["events"]], ["euoj:32026R2547"])

    def test_list_failure_keeps_previous(self):
        get, _ = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        get2, _ = fake(BASE, fail=("sparql",))
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["status"], len(doc2["records"]), doc2["stale"]), ("failed", 1, True))
        self.assertEqual(w.run(NOW, None, get=get2, sleep=lambda s: None)["records"], [])

    def test_kinds_from_real_titles(self):
        k = lambda t: w.kind_of(t)[0]
        self.assertEqual(k(T2311), "확정 관세 연장(종료재심 결과)")
        self.assertEqual(k("Commission Implementing Regulation (EU) 2026/2393 of 29 October 2026 imposing a definitive anti-dumping duty and definitively collecting the provisional duty imposed on imports of PET Spunbond"), "확정 관세")
        self.assertEqual(k("Commission Implementing Regulation (EU) 2026/2538 of 17 November 2026 correcting Implementing Regulation (EU) 2025/1919 imposing a definitive anti-dumping duty"), "변경·정정")
        self.assertEqual(k("Commission Implementing Regulation (EU) 2026/2310 of 19 October 2026 repealing definitive countervailing duties on imports of solar glass originating in the People’s Republic of China following an expiry review"), "조사 종료·조치 폐지")
        self.assertEqual(k(TFIB), "재심·우회 조사 개시")
        self.assertEqual(k("Notice of initiation of an anti-dumping proceeding concerning imports of polyamide-6 originating in the People’s Republic of China"), "조사 개시")
        self.assertEqual(k("Commission Implementing Regulation (EU) 2026/2512 of 10 November 2026 imposing provisional anti-dumping duties on imports of certain acrylic esters"), "잠정 관세")
        self.assertEqual(k("Notice of the impending expiry of certain anti-dumping measures"), "만료 예정 공고")
        self.assertEqual(w.number_of(T2547, "32026R2547"), "2026/2547")
        # 12-07: 첫 동사가 imposing이면 뒤에 'and amending …'이 붙어도 그 규정의 종류(타이어 확정 상계관세 2026/2650)
        self.assertEqual(k(TTYRE), "확정 관세")
        self.assertEqual(k("Commission Implementing Regulation (EU) 2026/330 of 9 February 2026 amending Implementing Regulation (EU) 2024/2754 imposing a definitive "
                           "countervailing duty on imports of new battery electric vehicles designed for the transport of persons originating in the People’s Republic of China"), "변경·정정")
        self.assertEqual(k("Commission Implementing Regulation (EU) 2027/9 of 5 January 2027 imposing a provisional countervailing duty on imports of X originating in China "
                           "and amending Implementing Regulation (EU) 2026/1 imposing a definitive anti-dumping duty"), "잠정 관세")

    def test_rule_change_reads_a_skipped_tyre_regulation_once_12_07(self):
        # 12-07 운영: 2026/2650(중국산 승용차 타이어 확정 상계관세)이 '변경·정정'으로 본문 없이 '본 것'이 됐다 — 규칙 판이 바뀌면 한 번 더 본다
        old = ("32026R2400", "2026-11-01", T2547.replace("2026/2547", "2026/2400").replace("cold-rolled flat steel", "certain hot-rolled flat steel"))
        listed = BASE + [("32026R2650", "2026-12-04", TTYRE), old]
        prev = {"seen": [c for c, _, _ in listed], "records": [], "events": [], "baselineAt": "2026-11-01T07:00:00+09:00"}
        bodies = {"32026R2650": "<p>HAS ADOPTED THIS REGULATION:</p><p>Article 1</p><table><tr><td>Other cooperating companies listed in the Annex</td><td>23,94</td>"
                                "<td>89TC</td></tr></table><p>ANNEX Hankook Tire China Co., Ltd; Jiangsu Hankook Tire Co., Ltd</p>",
                  "32026R2400": "<p>Article 1 POSCO VIETNAM Co., Ltd 12,0 C999 Article 2</p>"}
        get, calls = fake(listed, bodies=bodies)
        now = dt.datetime(2026, 12, 7, 7, 0, tzinfo=KST)
        doc = w.run(now, prev, get=get, sleep=lambda s: None)
        self.assertIn(w.CELLAR + "32026R2650", calls)
        [e] = doc["events"]                                                   # 14일 넘은 2026/2400은 기준선(기록만)
        self.assertEqual((e["id"], e["tier"], e["kind"], e["companies"]), ("euoj:32026R2650", "A", "EU 관보 무역구제(확정 관세)", ["한국타이어"]))
        self.assertTrue({r["id"]: r for r in doc["records"]}["euoj:32026R2400"]["baseline"])
        self.assertEqual(doc["kindRules"], w.KIND_RULES)
        self.assertEqual(doc["checks"][0]["newest"], "2026-12-04")          # 목록이 어디까지 왔나(출판청 목록은 관보보다 늦다)
        self.assertEqual(doc["seen"].count("32026R2650"), 1)
        get2, calls2 = fake(listed, bodies=bodies)
        w.run(now + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertNotIn(w.CELLAR + "32026R2650", calls2)                    # 같은 판에서는 다시 안 받는다


# 12-07: 중국산 승용차·경트럭 타이어 확정 상계관세(EU 관보 2026/2650 — 제목 꼴은 같은 사건 반덤핑 규정 2026/1540과 같은 품목 문구)
TTYRE = ("Commission Implementing Regulation (EU) 2026/2650 of 4 December 2026 imposing a definitive countervailing duty on imports of new pneumatic tyres, of rubber, "
         "of a kind used on motor cars, buses or lorries with a load index not exceeding 121 originating in the People’s Republic of China and amending Implementing "
         "Regulation (EU) 2026/1540 imposing a definitive anti-dumping duty on imports of new pneumatic tyres, of rubber, of a kind used on motor cars, buses or lorries "
         "with a load index not exceeding 121 originating in the People’s Republic of China")

# 탐침 22(11-19, 470일 목록)의 실제 제목
TPTA_I = "Notice of initiation of an anti-dumping proceeding concerning imports of terephthalic acid, originating in the Republic of Korea and Mexico"
TPTA_P = ("Commission Implementing Regulation (EU) 2026/801 of 9 April 2026 imposing provisional anti-dumping duties on imports of terephthalic acid originating "
          "in the Republic of Korea and the United Mexican States")
TPTA_D = ("Commission Implementing Regulation (EU) 2026/1904 of 7 August 2026 imposing a definitive anti-dumping duty and definitively collecting the provisional "
          "duty imposed on imports of terephthalic acid originating in the Republic of Korea and the United Mexican States")
TTP_I = ("Notice of initiation of an expiry review of the anti-dumping measures applicable to imports of certain heavyweight thermal paper originating in the "
         "Republic of Korea")
TPVC_I = ("Notice of initiation of an anti-dumping proceeding concerning imports of certain Polyvinyl chloride (PVC) originating in the People’s Republic of "
          "China, Republic of Korea, Mexico and Taiwan")
TCE_I = "Notice of initiation of an anti-dumping proceeding concerning imports of certain cellulose ethers originating in the People’s Republic of China and the Republic of Korea"
THYB_I = "Notice of initiation of a safeguard investigation concerning imports of certain new hybrid vehicles for the transport of persons"
TSI_A = "Notice amending the notice of initiation of an interim review of the anti-dumping measures applicable to imports of silicon originating in the People’s Republic of China"
HIST = [("52025XC04539", "2025-08-13", TPTA_I), ("32026R0801", "2026-04-09", TPTA_P), ("32026R1904", "2026-08-07", TPTA_D),
        ("52025XC05537", "2025-10-17", TTP_I), ("32026R2311", "2026-10-19", T2311), ("52026XC04912", "2026-09-23", TPVC_I),
        ("52026XC04924", "2026-09-24", TCE_I), ("52026XC05780", "2026-10-30", THYB_I), ("52026XC06003", "2026-11-16", TSI_A)]
BODY_PVC = ("<p>8. SCHEDULE OF THE INVESTIGATION</p><p>The investigation will be concluded, pursuant to Article 6(9) of the basic Regulation within 13 months, "
            "but not later than 14 months of the date of the publication of this Notice. In accordance with Article 7(1) of the basic Regulation, provisional "
            "duties may be imposed normally not later than 7 months, but in any event not later than 8 months from the publication of this Notice. "
            "Interested parties are invited to submit comments.</p>")
BODY_HYB = ("<p>8. SCHEDULE OF THE INVESTIGATION</p><p>If the Commission determines that measures are necessary, the Commission shall take the necessary decisions "
            "in accordance with Chapter V of Regulations (EU) 2015/478 and (EU) 2015/755 respectively, no later than nine months from the date of initiation, unless "
            "exceptional circumstances exist, in which case that time limit may be extended by a maximum period of two months. If critical circumstances so require, "
            "the Commission may impose provisional measures. The duration of such measures shall not exceed 200 days.</p>")


class Proceedings(unittest.TestCase):
    def test_calendar_from_initiations_with_stages_and_deadlines(self):
        get, calls = fake(BASE + HIST, bodies={"52026XC04912": BODY_PVC, "52026XC05780": BODY_HYB})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual(calls.count("SPARQL"), 2)                           # 21일 목록 + 하루 한 번 긴 목록
        p = {x["celex"]: x for x in doc["proceedings"]}
        self.assertNotIn("52025XC04539", p)                                  # 테레프탈산: 08-07 확정(60일 넘음) — 끝난 사건
        self.assertNotIn("52026XC06003", p)                                  # 개시 공고 변경 공고는 사건이 아니다
        self.assertNotIn("52026XC06025", p)                                  # 중국산(제목에 한국 없음) 재심
        tp = p["52025XC05537"]
        self.assertEqual((tp["type"], tp["stage"], tp["deadlines"], tp["steps"][-1]["number"], tp["steps"][-1]["kind"]),
                         ("er", "done", [], "2026/2311", "확정 관세 연장(종료재심 결과)"))
        pvc = p["52026XC04912"]
        self.assertEqual((pvc["type"], pvc["typeKo"], pvc["stage"], pvc["korea"], pvc["beat"], pvc["product"]),
                         ("ad", "반덤핑 조사", "open", True, True, "Polyvinyl chloride (PVC)"))
        self.assertEqual([x["kind"] for x in pvc["steps"]], ["수입 등록"])
        self.assertEqual([(x["key"], x["date"]) for x in pvc["deadlines"]],
                         [("pre", "2027-03-26"), ("prov", "2027-04-23"), ("provMax", "2027-05-23"), ("final", "2027-11-23")])
        self.assertEqual(len(pvc["schedule"]), 2)
        self.assertTrue(pvc["schedule"][1].startswith("In accordance with Article 7(1) of the basic Regulation, provisional duties may be imposed normally not later than 7 months"))
        ce = p["52026XC04924"]
        self.assertEqual((ce["korea"], ce["beat"], ce["stage"], [x["kind"] for x in ce["steps"]]), (True, False, "open", ["수입 등록"]))
        hy = p["52026XC05780"]
        self.assertEqual((hy["type"], hy["korea"], hy["beat"], hy["product"]), ("sg", False, True, "new hybrid vehicles for the transport of persons"))
        self.assertEqual([(x["key"], x["date"]) for x in hy["deadlines"]], [("final", "2027-07-30"), ("finalMax", "2027-09-30")])
        self.assertIsNone(hy["schedule"])                                    # 일정 문장 읽기는 한 실행 2건 — 세 번째는 다음 실행
        self.assertEqual(ce["schedule"], [])                                 # 읽었지만 일정 문장 없음(다시 안 읽음)
        # 다음 실행(3시간 뒤): 긴 목록은 다시 안 받고, 남은 일정 문장을 읽고, 새 21일 목록의 잠정 관세 규정을 바로 반영한다
        tprov = ("Commission Implementing Regulation (EU) 2027/50 of 18 November 2026 imposing a provisional anti-dumping duty on imports of certain polyvinyl "
                 "chloride (PVC) originating in the People’s Republic of China, Republic of Korea, Mexico and Taiwan")
        get2, calls2 = fake(BASE + [("32027R0050", "2026-11-18", tprov)], bodies={"52026XC05780": BODY_HYB})
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertEqual(calls2.count("SPARQL"), 1)
        p2 = {x["celex"]: x for x in doc2["proceedings"]}
        self.assertEqual((p2["52026XC04912"]["stage"], [x["key"] for x in p2["52026XC04912"]["deadlines"]]), ("provisional", ["final"]))
        self.assertEqual(p2["52026XC04912"]["schedule"], pvc["schedule"])    # 읽어 둔 문장은 그대로
        self.assertTrue(any("no later than nine months from the date of initiation" in t for t in p2["52026XC05780"]["schedule"]))
        self.assertTrue(any("200 days" in t for t in p2["52026XC05780"]["schedule"]))

    def test_beat_product_words_inside_common_words_do_not_count_12_12(self):
        # 12-12 운영: 감열지 종료재심 개시 공고가 'applicable'의 cable로 출입 업종 품목이 됐다
        get, _ = fake(BASE + HIST, bodies={"52026XC04912": BODY_PVC, "52026XC05780": BODY_HYB})
        p = {x["celex"]: x for x in w.run(NOW, None, get=get, sleep=lambda s: None)["proceedings"]}
        self.assertFalse(p["52025XC05537"]["beat"])
        for t in ("measures applicable to imports of heavyweight thermal paper", "the entire product scope", "environmental review",
                  "misleading declarations", "in the absence of cooperation", "using the template"):
            self.assertIsNone(w.BEAT_PRODUCT.search(t), t)
        self.assertIsNone(w.THIRD_PRODUCT.search("the entire product scope"))
        for t in ("power cables", "new pneumatic tyres", "tires for cars", "iron or non-alloy steel", "lead-acid batteries", "ABS resin",
                  "PET film", "heavy plate", "welded tubes", "wire rod"):
            self.assertIsNotNone(w.BEAT_PRODUCT.search(t), t)

    def test_third_country_new_investigations_of_beat_overseas_products_12_08(self):
        ti = "Notice of initiation of an anti-subsidy proceeding concerning imports of new pneumatic tyres, of rubber, of a kind used for motor cars originating in the People’s Republic of China"
        tv = "Notice of initiation of an anti-dumping proceeding concerning imports of certain cold-rolled flat steel products originating in India, Japan, Taiwan, Türkiye and Vietnam"
        tp = ("Commission Implementing Regulation (EU) 2026/1300 of 1 July 2026 imposing a provisional countervailing duty on imports of new pneumatic tyres, of rubber, "
              "of a kind used for motor cars originating in the People’s Republic of China")
        tx = ("Commission Implementing Regulation (EU) 2026/1400 of 2 July 2026 imposing a provisional anti-dumping duty on imports of new pneumatic tyres, of rubber, "
              "of a kind used for motor cars originating in Thailand")
        rows = [{"celex": "52025XC06100", "date": "2025-11-20", "title": ti}, {"celex": "52026XC01000", "date": "2026-02-10", "title": tv},
                {"celex": "32026R1300", "date": "2026-07-01", "title": tp}, {"celex": "32026R1400", "date": "2026-07-02", "title": tx},
                {"celex": "52026XC06025", "date": "2026-11-17", "title": TFIB}]
        p = {x["celex"]: x for x in w.proceedings(rows, [], NOW)}
        self.assertEqual(sorted(p), ["52025XC06100", "52026XC01000"])                 # 다른 나라산 종료재심(광케이블)은 안 넣는다
        ty = p["52025XC06100"]
        self.assertEqual((ty["type"], ty["korea"], ty.get("third"), ty["origins"], ty["stage"]), ("as", False, True, ["중국"], "provisional"))
        self.assertEqual([x["number"] for x in ty["steps"]], ["2026/1300"])            # 태국산 같은 품목 규정은 붙이지 않는다
        self.assertEqual([(x["key"], x["date"]) for x in ty["deadlines"]], [("final", "2026-12-20")])
        self.assertEqual(p["52026XC01000"]["origins"], ["대만", "베트남", "인도", "일본", "튀르키예"])
        # 12-08 둘째: 하공정 강철 제품(선반·철망·강선)은 출입처 해외 공장 품목이 아니다
        noise = [{"celex": "52026XC03097", "date": "2026-06-10", "title": "Notice of initiation of an anti-dumping proceeding concerning imports of bolted and boltless steel shelves originating in the People’s Republic of China"},
                 {"celex": "52026XC02971", "date": "2026-06-03", "title": "Notice of initiation of an anti-dumping proceeding concerning imports of welded steel mesh originating in the People’s Republic of China and Türkiye"},
                 {"celex": "52025XC06555", "date": "2025-12-11", "title": "Notice of initiation of an anti-dumping proceeding concerning imports of wires of silico-manganese steel originating in the People’s Republic of China"}]
        self.assertEqual(w.proceedings(noise, [], NOW), [])

    def test_third_country_initiations_stay_in_the_long_list_and_old_list_is_refetched_12_08(self):
        ti = "Notice of initiation of an anti-subsidy proceeding concerning imports of new pneumatic tyres, of rubber, of a kind used for motor cars originating in the People’s Republic of China"
        get, calls = fake(BASE + [("52026XC03000", "2026-06-01", ti)])
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        p = {x["celex"]: x for x in doc["proceedings"]}
        self.assertEqual((p["52026XC03000"].get("third"), p["52026XC03000"]["origins"], doc["historyV"]), (True, ["중국"], w.HISTORY_V))
        self.assertIn("52026XC03000", {d["celex"] for d in doc["history"]})            # 예전엔 긴 목록에서 한국·세이프가드만 남겨 다른 나라산은 버렸다
        get2, calls2 = fake(BASE)
        w.run(NOW + dt.timedelta(hours=3), {**doc, "historyV": 1}, get=get2, sleep=lambda s: None)
        self.assertEqual(calls2.count("SPARQL"), 2)                                    # 판이 바뀐 긴 목록은 20시간을 안 기다리고 다시 받는다
        get3, calls3 = fake(BASE)
        w.run(NOW + dt.timedelta(hours=3), doc, get=get3, sleep=lambda s: None)
        self.assertEqual(calls3.count("SPARQL"), 1)

    def test_safeguard_review_end_from_initiation_sentence_11_30(self):
        # 11-30: ferro-alloying elements 세이프가드 재심(11-13 개시)의 '다음 시한'이 비었다 — 공고 문장의 '6 months'로 계산
        title = "Notice of initiation concerning the review of the safeguard measures applicable to imports of certain ferro-alloying elements"
        rows = [{"celex": "52026XC05959", "date": "2026-11-13", "title": title}]
        sched = ["The Commission will normally conclude the review investigation within 6 months of the date of publication of this Notice in the Official Journal of the European Union . 7."]
        first = w.proceedings(rows, [], NOW)
        self.assertEqual((first[0]["type"], first[0]["deadlines"]), ("sgr", []))                 # 문장을 읽기 전엔 비움
        again = w.proceedings(rows, [{**first[0], "schedule": sched}], NOW)
        self.assertEqual([(x["key"], x["date"]) for x in again[0]["deadlines"]], [("final", "2027-05-13")])
        self.assertEqual(again[0]["deadlines"][0]["label"], "보통 종료(6개월 — 개시 공고 문장)")   # 화면은 '세이프가드 재심 보통 종료…'(재심 겹말 없이)
        self.assertEqual(w.review_deadline("sgr", "2026-11-13", ["… shall conclude the review within six months …"])[0]["date"], "2027-05-13")
        self.assertEqual(w.review_deadline("sg", "2026-11-13", sched), [])

    def test_list_5xx_is_retried_once(self):
        state, waits = {"n": 0}, []

        def flaky(code):
            def get(url, params=None, headers=None, timeout=None):
                if url == w.SPARQL:
                    state["n"] += 1
                    return R(code) if state["n"] == 1 else R(200, rows(*BASE))
                return R(200, text=DG_QUIET if url == w.DG_NEWS else BODY2345)
            return get
        doc = w.run(NOW, None, get=flaky(504), sleep=waits.append)
        self.assertEqual(doc["status"], "ok")
        self.assertIn(w.RETRY_WAIT, waits)
        state["n"], waits[:] = 0, []
        doc = w.run(NOW, None, get=flaky(400), sleep=waits.append)          # 4xx는 다시 묻지 않는다
        self.assertEqual(doc["status"], "failed")
        self.assertNotIn(w.RETRY_WAIT, waits)
        get, calls = fake(BASE, fail=("sparql",))                            # 두 번 다 503이면 실패(0건 아님)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["status"], calls.count("SPARQL")), ("failed", 2))

    def test_merger_notices_with_beat_parties(self):
        # 탐침 11-21 실제 제목: 포스코·JSW 사전 신고(10-30)·승인 결정(11-12), POSCO FLOW(계열사)·'KIA'(인프라 펀드)는 출입처 아님
        notify = ("52026M12449", "2026-10-30", "Prior notification of a concentration (Case M.12449 – POSCO / JSW / SAFFRON / PMH) – Candidate case for simplified procedure")
        clear = ("32026M12449", "2026-11-12", "Commission Decision of 12/11/2026 declaring a concentration to be compatible with the common market (Case No COMP/M.12449 - POSCO / JSW / SAFFRON / PMH) according to Council Regulation (EC) No 139/2004 (Only the English text is authentic)")
        flow = ("52026M12537", "2026-09-25", "Prior notification of a concentration (Case M.12537 – POSCO FLOW / LX PANTOS / JV) – Candidate case for simplified procedure")
        kia = ("52026M12477", "2026-11-08", "Prior notification of a concentration (Case M.12477 – TMUS / KIA / I3 BROADBAND) – Candidate case for simplified procedure")
        court = ("62026TJ0001", "2026-11-10", "Judgment of the General Court in Case T-1/26 concerning a concentration")
        self.assertEqual(w.merger_parts(clear[2]), ("M.12449", "POSCO / JSW / SAFFRON / PMH"))
        self.assertEqual(w.merger_names("POSCO / JSW / SAFFRON / PMH"), ["포스코"])
        self.assertEqual(w.merger_names("POSCO FLOW / LX PANTOS / JV"), [])
        self.assertEqual(w.merger_names("TMUS / KIA / I3 BROADBAND"), [])
        self.assertEqual(w.merger_names("KIA CORPORATION / XYZ / JV"), ["기아"])
        self.assertEqual([w.merger_kind(t[2])[0] for t in (notify, clear)], ["사전 신고", "승인(이의 없음)"])
        get, calls = fake(BASE, mergers=[flow, kia])
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)                 # 첫 실행: 기업결합도 기준선
        self.assertEqual((doc["mergers"], [e for e in doc["events"] if e.get("merger")]), ([], []))
        self.assertIn("SPARQL-M", calls)
        get2, _ = fake(BASE, mergers=[flow, kia, notify], bodies={"52026M12449": BODY12449})
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        ev = [e for e in doc2["events"] if e.get("merger")]
        self.assertEqual(len(ev), 1)
        self.assertEqual((ev[0]["id"], ev[0]["tier"], ev[0]["companies"], ev[0]["kind"]), ("eumerger:M.12449:notified", "A", ["포스코"], "EU 기업결합(사전 신고)"))
        self.assertIn("EU 기업결합 — 사전 신고: M.12449 「POSCO / JSW / SAFFRON / PMH」(2026-10-30) · 출입처 포스코 · 간이 절차 대상", ev[0]["text"])
        # 사전 신고 본문(11-21 추가): 신고 접수일·의견 마감·당사자(나라)·거래 문장
        self.assertIn("· 신고 접수 2026-10-19 · 제3자 의견 마감 2026-11-09 · 당사자: POSCO Holdings Inc. (Republic of Korea) / JSW Steel Limited (India)", ev[0]["text"])
        self.assertIn("거래(원문): 「POSCO and JSW will acquire within the meaning of Article 3(1)(b) and 3(4) of the Merger Regulation joint control of Saffron.", ev[0]["text"])
        self.assertTrue(doc2["mergers"][0]["facts"]["korea"])
        self.assertEqual(ev[0]["url"], "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:52026M12449")
        get3, _ = fake(BASE, mergers=[flow, kia, notify, clear, court])
        doc3 = w.run(NOW + dt.timedelta(hours=6), doc2, get=get3, sleep=lambda s: None)
        ev3 = [e for e in doc3["events"] if e.get("merger")]
        self.assertEqual([e["id"] for e in ev3], ["eumerger:M.12449:notified", "eumerger:M.12449:cleared"])
        self.assertIn("· 사전 신고 2026-10-30", ev3[1]["text"])
        self.assertEqual(doc3["mergers"][0]["latest"], "cleared")
        doc4 = w.run(NOW + dt.timedelta(hours=9), doc3, get=get3, sleep=lambda s: None)   # 같은 공고는 다시 이벤트가 되지 않는다
        self.assertEqual(len([e for e in doc4["events"] if e.get("merger")]), 2)

    def test_merger_body_facts_from_real_notice(self):
        f = w.merger_facts(BODY12609, "2026-11-19")
        self.assertEqual((f["notifiedOn"], f["deadline"], f["korea"]), ("2026-11-10", "2026-11-29", False))
        self.assertEqual(f["undertakings"], ["Certares Management LLC (US)", "FS International S.p.A. (Italy)", "Trenitalia France S.A.S. (France)"])
        self.assertTrue(f["transaction"].startswith("Certares Management and FS International will acquire within the meaning of Article 3(1)(b)"))
        self.assertTrue(f["transaction"].endswith("The concentration is accomplished by way of purchase of shares."))
        self.assertTrue(f["activities"].startswith("— Certares Management is an investment firm"))
        self.assertIn("본문에 한국(Korea) 없음", w.merger_fact_text(f))
        # 11-21 운영 M.12449 꼴: 마지막 당사자 줄이 대문자 이름으로 끝난다('controlled by POSCO.') — 거래 문장은 그 뒤부터
        g = w.merger_facts("This notification concerns the following undertakings: — POSCO Holdings, Inc. (‘POSCO’, Republic of Korea), "
                           "— POSCO Maharashtra Steel Private Limited (‘PMH’, India), controlled by POSCO. POSCO and JSW will acquire within the meaning "
                           "of Article 3(1)(b) and 3(4) of the Merger Regulation joint control of Saffron, including PMH (to be acquired by Saffron). "
                           "The concentration is accomplished by way of purchase of shares. 2. The business activities of the undertakings concerned are the following: — x", "2026-10-30")
        self.assertTrue(g["transaction"].startswith("POSCO and JSW will acquire within the meaning of Article 3(1)(b)"))
        self.assertTrue(g["transaction"].endswith("The concentration is accomplished by way of purchase of shares."))
        self.assertTrue(w.merger_facts("— Foo S.p.A. (‘Foo’, Italy), owned by Bar Holding. Baz S.p.A. will acquire sole control of Foo. 2. The business activities", "")["transaction"]
                        .startswith("Baz S.p.A. will acquire"))                              # 약칭 점(S.p.A.)은 문장 끝이 아니다

    def test_merger_same_name_without_korea_is_c_and_body_failure_retries(self):
        get, _ = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        kia = ("52026M12701", "2026-11-18", "Prior notification of a concentration (Case M.12701 – KIA CORPORATION / XYZ / JV) – Candidate case for simplified procedure")
        notify = ("52026M12449", "2026-10-30", "Prior notification of a concentration (Case M.12449 – POSCO / JSW / SAFFRON / PMH) – Candidate case for simplified procedure")
        get2, calls = fake(BASE, mergers=[kia, notify], bodies={"52026M12701": BODY12609}, fail=("52026M12449",))
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        ev = {e["id"]: e for e in doc2["events"] if e.get("merger")}
        self.assertEqual(ev["eumerger:M.12701:notified"]["tier"], "C")                         # 본문에 한국 없음 — 이름만 같은 회사일 수 있음
        self.assertEqual(ev["eumerger:M.12449:notified"]["tier"], "A")                         # 본문 실패: 제목 줄만, 등급은 그대로
        posco = next(m for m in doc2["mergers"] if m["case"] == "M.12449")
        self.assertEqual((posco.get("facts"), posco["factsError"]["tries"]), (None, 1))
        get3, calls3 = fake(BASE, mergers=[kia, notify], bodies={"52026M12449": BODY12449})
        doc3 = w.run(NOW + dt.timedelta(hours=6), doc2, get=get3, sleep=lambda s: None)       # 다음 실행에 남은 예산으로 다시 읽는다
        posco = next(m for m in doc3["mergers"] if m["case"] == "M.12449")
        self.assertEqual((posco["facts"]["notifiedOn"], "factsError" in posco), ("2026-10-19", False))
        self.assertEqual(sum(1 for u in calls3 if u.endswith("52026M12701")), 0)              # 읽은 본문은 다시 안 받는다
        # 예전 판 규칙으로 읽은 본문(v 없음)은 한 번 다시 읽는다
        old = dict(doc3, mergers=[{**m, "facts": {k: v for k, v in m["facts"].items() if k != "v"}} if m.get("facts") else m for m in doc3["mergers"]])
        get4, calls4 = fake(BASE, mergers=[kia, notify], bodies={"52026M12449": BODY12449, "52026M12701": BODY12609})
        doc4 = w.run(NOW + dt.timedelta(hours=9), old, get=get4, sleep=lambda s: None)
        self.assertEqual(sum(1 for u in calls4 if "52026M" in u), 2)
        self.assertTrue(all(m["facts"]["v"] == w.FACTS_VERSION for m in doc4["mergers"]))

    def test_merger_list_failure_is_partial(self):
        get, _ = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        get2, calls = fake(BASE, fail=("merger",))
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertEqual(doc2["status"], "partial")
        self.assertIn("기업결합 목록 HTTP 503", doc2["checks"][0]["error"])
        self.assertEqual(calls.count("SPARQL-M"), 2)                         # 5xx는 한 번 다시

    def test_history_failure_keeps_previous_calendar(self):
        get, _ = fake(BASE + HIST)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        n = len(doc["proceedings"])
        calls = {"n": 0}

        def get2(url, params=None, headers=None, timeout=None):
            if url == w.SPARQL:
                calls["n"] += 1
                return R(200, rows(*BASE)) if calls["n"] == 1 else R(503)
            return R(200, text=DG_QUIET if url == w.DG_NEWS else "<p>nothing</p>")
        doc2 = w.run(NOW + dt.timedelta(hours=25), doc, get=get2, sleep=lambda s: None)
        self.assertEqual(len(doc2["proceedings"]), n)
        self.assertEqual(doc2["historyAt"], doc["historyAt"])
        self.assertEqual(doc2["status"], "partial")
        self.assertIn("판정 일정 목록 HTTP 503 — 직전 목록", doc2["checks"][0]["error"])

    def test_safeguard_initiation_on_beat_product_is_a_event(self):
        get, _ = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        get2, calls2 = fake(BASE + [("52026XC05780", "2026-11-18", THYB_I)], bodies={"52026XC05780": BODY_HYB})
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertIn(w.CELLAR + "52026XC05780", calls2)
        e = doc2["events"][0]
        self.assertEqual((e["tier"], e["kind"], e["korea"], e["safeguard"]), ("A", "EU 관보 무역구제(세이프가드 조사 개시)", False, True))
        self.assertIn("세이프가드 — 원산지 구분 없이 모든 수입(한국산 포함) 대상", e["text"])
        self.assertEqual(w.kind_of("Notice of initiation concerning the review of the safeguard measures applicable to imports of certain ferro-alloying elements")[0], "세이프가드 재심 개시")
        self.assertEqual(w.kind_of("Commission Implementing Regulation (EU) 2027/1 imposing provisional safeguard measures on imports of certain new hybrid vehicles")[0], "세이프가드 잠정 조치")
        # 업종 밖 품목 세이프가드는 본문을 받지 않는다
        get3, calls3 = fake(BASE + [("52026XC09999", "2026-11-18", "Notice of initiation of a safeguard investigation concerning imports of certain frozen fish fillets")])
        w.run(NOW + dt.timedelta(hours=3), doc, get=get3, sleep=lambda s: None)
        self.assertNotIn(w.CELLAR + "52026XC09999", calls3)

    def test_expiry_notice_names_korea_row(self):
        # 11-22 운영: 52026XC06045 만료 예정 공고가 '본문에 출입처 이름 없음(한국산 품목)'으로만 떠 품목을 원문에서 찾아야 했다
        body = ("<p>Notice of the impending expiry</p><table><tr><td><p>Product</p></td><td><p>Country(ies) of origin or exportation</p></td>"
                "<td><p>Measures</p></td><td><p>Reference</p></td><td><p>Date of expiry</p></td></tr>"
                "<tr><td><p>Biodiesel</p></td><td><p>United States of America</p></td><td><p>Anti-dumping duty</p></td><td><p>Regulation (EU) 2021/1</p></td><td><p>1.2.2027</p></td></tr>"
                "<tr><td><p>Silicon</p></td><td><p>The People&#39;s Republic of China</p><p>Republic of Korea</p><p>Taiwan</p></td><td><p>Anti-dumping duty</p></td>"
                "<td><p>Commission Implementing Regulation (EU) 2022/1394 of 11 August 2022 imposing a definitive anti-dumping duty on imports of silicon originating in the "
                "People&#39;s Republic of China, as extended to imports of silicon consigned from the Republic of Korea and Taiwan (OJ L 211, 12.8.2022, p. 86)</p></td>"
                "<td><p>13.8.2027 <span>(4)</span></p></td></tr></table>")
        rows = w.expiry_rows(body)
        self.assertEqual(rows, [{"product": "Silicon", "countries": "The People's Republic of China; Republic of Korea; Taiwan", "measure": "Anti-dumping duty",
                                 "expiry": "2027-08-13", "consigned": True}])
        T = "Notice of the impending expiry of certain anti-dumping measures"
        get, _ = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        get2, calls2 = fake(BASE + [("52026XC06045", "2026-11-19", T)], bodies={"52026XC06045": body})
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        e = doc2["events"][0]
        self.assertEqual((e["id"], e["tier"]), ("euoj:52026XC06045", "C"))          # 한국 줄이 우회 확대뿐 — 한국산 원산지 조치 아님
        self.assertIn("한국 줄이 모두 우회 확대 적용이라 참고(C)", e["text"])
        self.assertIn("표에서 한국이 든 줄: Silicon(원산지 The People's Republic of China; Republic of Korea; Taiwan · Anti-dumping duty) 만료 2027-08-13", e["text"])
        self.assertIn("'consigned from … Korea'(다른 나라산 조치를 한국 경유 수출에 확대 적용)", e["text"])
        self.assertNotIn("본문에 출입처 이름 없음", e["text"])
        # 표를 읽기 전에 저장된 공고(운영 11-19 저장분)는 한 번 다시 읽어 줄을 채운다 — 이벤트 글도 고침(탐지 시각은 그대로)
        old = json.loads(json.dumps(doc2))
        for r in old["records"]:
            r.pop("expiryRows", None)
        old["events"][0]["text"] = old["events"][0]["text"].split(" · 표에서")[0] + " · 본문에 출입처 이름 없음(한국산 품목)"
        old["events"][0]["tier"] = "B"
        for r in old["records"]:
            r["tier"] = "B"
        get3, calls3 = fake(BASE + [("52026XC06045", "2026-11-19", T)], bodies={"52026XC06045": body})
        doc3 = w.run(NOW + dt.timedelta(hours=6), old, get=get3, sleep=lambda s: None)
        self.assertEqual(calls3.count(w.CELLAR + "52026XC06045"), 1)
        self.assertIn("표에서 한국이 든 줄: Silicon", doc3["events"][0]["text"])
        self.assertEqual(doc3["events"][0]["tier"], "C")                         # 저장분(B)도 다시 읽으며 등급을 고친다
        self.assertEqual(doc3["events"][0]["detectedAt"], doc2["events"][0]["detectedAt"])
        doc4 = w.run(NOW + dt.timedelta(hours=9), doc3, get=get3, sleep=lambda s: None)
        self.assertEqual(calls3.count(w.CELLAR + "52026XC06045"), 1)            # 채운 뒤엔 다시 안 받는다
        self.assertEqual(doc4["events"][0]["text"], doc3["events"][0]["text"])
        # 표를 이미 읽은 저장분(운영 11-22 #1082 뒤: B·한국 줄 있음)은 본문을 다시 받지 않고 C로 고친다
        stale = json.loads(json.dumps(doc4))
        stale["events"][0]["tier"] = "B"
        stale["events"][0]["text"] = stale["events"][0]["text"].replace(" · 한국 줄이 모두 우회 확대 적용이라 참고(C) — 한국산 원산지 조치 아님", "")
        for r in stale["records"]:
            r["tier"] = "B"
        doc5 = w.run(NOW + dt.timedelta(hours=12), stale, get=get3, sleep=lambda s: None)
        self.assertEqual(calls3.count(w.CELLAR + "52026XC06045"), 1)
        self.assertEqual(doc5["events"][0]["tier"], "C")
        self.assertIn("한국 줄이 모두 우회 확대 적용이라 참고(C)", doc5["events"][0]["text"])

    def test_expiry_notice_with_korea_as_origin_stays_b(self):
        body = ("<table><tr><td><p>Product</p></td><td><p>Country</p></td><td><p>Measures</p></td><td><p>Reference</p></td><td><p>Date of expiry</p></td></tr>"
                "<tr><td><p>Stainless steel cold-rolled flat products</p></td><td><p>Republic of Korea</p><p>Taiwan</p></td><td><p>Anti-dumping duty</p></td>"
                "<td><p>Commission Implementing Regulation (EU) 2021/2012 imposing a definitive anti-dumping duty on imports of stainless steel cold-rolled flat products "
                "originating in India and Indonesia (OJ L 410, 18.11.2021, p. 153)</p></td><td><p>18.11.2027</p></td></tr></table>")
        T = "Notice of the impending expiry of certain anti-dumping measures"
        get, _ = fake(BASE)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        get2, _ = fake(BASE + [("52026XC07000", "2026-11-20", T)], bodies={"52026XC07000": body})
        e = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)["events"][0]
        self.assertEqual(e["tier"], "B")
        self.assertIn("Stainless steel cold-rolled flat products(원산지 Republic of Korea; Taiwan · Anti-dumping duty) 만료 2027-11-18", e["text"])
        self.assertNotIn("우회 확대", e["text"])

    def test_add_months_clamps_month_end(self):
        self.assertEqual(w.add_months(dt.date(2026, 8, 31), 6), dt.date(2027, 2, 28))
        self.assertEqual(w.add_months(dt.date(2026, 10, 30), 9), dt.date(2027, 7, 30))
        self.assertEqual(w.add_months(dt.date(2026, 12, 15), 1), dt.date(2027, 1, 15))

    def test_schedule_quote_is_trimmed(self):
        # 운영 11-19: 절 제목 뒤 공백이 따옴표 안에 남았다(" If the Commission …")
        self.assertEqual(w.schedule_quote("8. SCHEDULE OF THE INVESTIGATION  If the Commission determines that measures are necessary, no later than nine months from the date of initiation. Other."),
                         ["If the Commission determines that measures are necessary, no later than nine months from the date of initiation."])

    def test_schedule_quote_drops_next_section_number_12_12(self):
        # 운영 12-12: 하이브리드 승용차 세이프가드 '… shall not exceed 200 days. 9.', 합금철 재심 '… European Union . 7.'
        got = w.schedule_quote("SCHEDULE OF THE INVESTIGATION If measures are necessary, no later than nine months from the date of initiation. "
                               "The duration of such measures shall not exceed 200 days. 9. Processing of personal data")
        self.assertEqual(got, ["If measures are necessary, no later than nine months from the date of initiation.",
                               "The duration of such measures shall not exceed 200 days."])
        got = w.schedule_quote("SCHEDULE OF THE REVIEW The Commission will normally conclude the review investigation within 6 months of the date of "
                               "publication of this Notice in the Official Journal of the European Union . 7. Submission of information")
        self.assertEqual(got, ["The Commission will normally conclude the review investigation within 6 months of the date of publication of this Notice "
                               "in the Official Journal of the European Union ."])


if __name__ == "__main__":
    unittest.main()


# 12-07 빠른 목록(출판청 Cellar 적재 알림 — op.europa.eu 'Cellar RSS and ATOM feeds' 문서의 RSS 꼴: notifReq:moreEntries·notifEntry:identifier
# celex:…·notifEntry:date). 서지(branch notice)는 EXPRESSION_TITLE·WORK_DATE_DOCUMENT 꼴로 지은 시험용 — 운영 실행 알림 줄로 실제 꼴을 확인한다.
BODY_TYRE = ("<p>HAS ADOPTED THIS REGULATION:</p><p>Article 1</p><table><tr><td>Other cooperating companies listed in the Annex</td><td>23,94</td>"
             "<td>89TC</td></tr></table><p>ANNEX Hankook Tire China Co., Ltd; Jiangsu Hankook Tire Co., Ltd</p>")
FAST_NOW = dt.datetime(2026, 12, 7, 17, 50, tzinfo=KST)


def notif(items, more=False):
    body = "".join(f"<item><guid isPermaLink=\"false\">{i}</guid><notifEntry:cellarId>cellar:x{i}</notifEntry:cellarId><notifEntry:type>create</notifEntry:type>"
                   f"<notifEntry:class>http://publications.europa.eu/ontology/cdm#work</notifEntry:class>"
                   + "".join(f"<notifEntry:identifier>{x}</notifEntry:identifier>" for x in ids)
                   + f"<notifEntry:date>{when}</notifEntry:date></item>" for i, (ids, when) in enumerate(items))
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:notifReq="http://publications.europa.eu/rss/notificationRequest" '
            'xmlns:notifEntry="http://publications.europa.eu/rss/notificationEntry"><channel><title>Ingestion Notification Messages Response</title>'
            f"<notifReq:moreEntries>{'true' if more else 'false'}</notifReq:moreEntries>{body}</channel></rss>")


def branch(title, day):
    return (f'<NOTICE type="branch"><WORK><WORK_DATE_DOCUMENT><VALUE>{day}</VALUE></WORK_DATE_DOCUMENT></WORK>'
            f'<EXPRESSION><EXPRESSION_TITLE><VALUE>{title.replace("’", "&#8217;")}</VALUE></EXPRESSION_TITLE></EXPRESSION></NOTICE>')


NOTIF_ITEMS = [(["celex:32026R2650", "oj:JOL_2026_2650"], "2026-12-05T08:12:01+01:00"),
               (["celex:32026R2655"], "2026-12-05T08:12:05+01:00"),                      # 무역구제 아님(원산지 명칭 등록)
               (["celex:62025CJ0301"], "2026-12-05T10:00:00+01:00"),                    # 법원 판결 — 고르지 않음
               (["celex:32026R2547R(01)"], "2026-12-05T11:00:00+01:00")]                # 정오표 — 고르지 않음
TITLES = {"32026R2650": (TTYRE, "2026-12-04"),
          "32026R2655": ("Commission Implementing Regulation (EU) 2026/2655 of 4 December 2026 entering a name in the register of protected designations of origin", "2026-12-04")}


def fake_fast(listed, items=NOTIF_ITEMS, notif_status=200, missing=(), no_branch=(), pages=None):
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        if url == w.SPARQL:
            merger = '"concentration"' in params.get("query", "")
            cb = "CBAM" in params.get("query", "")
            calls.append("SPARQL-M" if merger else "SPARQL-C" if cb else "SPARQL")
            return R(200, rows(*(() if merger or cb else listed)))
        if url == w.NOTIF:
            calls.append(("NOTIF", params.get("startDate"), params.get("page", "1")))
            if pages:
                return R(200, text=pages[int(params.get("page", "1")) - 1])
            return R(notif_status, text=notif(items))
        celex = url.rsplit("/", 1)[-1]
        if "notice=branch" in (headers or {}).get("Accept", ""):
            calls.append(("TITLE", celex))
            if celex in no_branch:
                return R(404)
            t, d = TITLES.get(celex, (f"Commission Implementing Regulation (EU) 2026/{celex[-4:]} of 1 December 2026 on something", "2026-12-01"))
            return R(200, text=branch(t, d))
        calls.append(celex)
        if url == w.DG_NEWS:
            return R(200, text=DG_QUIET)
        if celex in missing:
            return R(404)
        return R(200, text={"32026R2650": BODY_TYRE}.get(celex, "<p>HAS ADOPTED THIS REGULATION: Article 1 nothing Article 2</p>"))
    return get, calls


def fast_prev(**kw):
    return {"seen": [c for c, _, _ in BASE], "records": [], "events": [], "baselineAt": "2026-11-01T07:00:00+09:00", "kindRules": w.KIND_RULES, **kw}


TCBAM = ("Commission Implementing Regulation (EU) 2026/2498 of 20 November 2026 laying down rules for the application of Regulation (EU) 2023/956 "
         "of the European Parliament and of the Council as regards the carbon price effectively paid in a third country")


def dg_item(kind, date, slug, title, summary):
    return (f'<article class="ecl-content-item"><div class="ecl-content-block"><ul class="ecl-content-block__primary-meta-container">'
            f'<li class="ecl-content-block__primary-meta-item">{kind}</li><li class="ecl-content-block__primary-meta-item"><time>{date}</time></li></ul>'
            f'<div class="ecl-content-block__title"><a href="/news/{slug}_en" class="ecl-link">{title}</a></div>'
            f'<div class="ecl-content-block__description"><p>{summary}</p></div></div></article>')


DG_HTML = ('<nav><a href="/news_en">News</a><a href="/news/subscribe_en">Subscribe to our newsletter</a></nav><h1>News</h1><p>Showing results 1 to 10</p>'
           + dg_item("News article", "4 December 2026", "commission-imposes-duties-unfairly-subsidised-imports-lightweight-thermal-paper-2026-12-04",
                     "Commission imposes duties on unfairly subsidised imports of lightweight thermal paper",
                     "Today the Commission imposed countervailing duties on imports into the EU of lightweight thermal paper from the People’s Republic of China.")
           + dg_item("Press release", "4 December 2026", "eu-and-mercosur-hold-meetings-2026-12-04", "EU and Mercosur hold meetings to boost sustainability and trade cooperation",
                     "Representatives from the EU and Mercosur regions met this week.")
           + dg_item("Press release", "24 November 2026", "commission-imposes-provisional-import-quotas-hybrid-passenger-vehicles-2026-11-24",
                     "Commission imposes provisional import quotas on hybrid passenger vehicles",
                     "The European Commission today published provisional safeguard measures setting import quotas for certain hybrid vehicles.")
           + dg_item("News article", "16 November 2026", "commission-imposes-anti-dumping-duties-certain-cold-rolled-flat-steel-products-2026-11-16",
                     "Commission imposes anti-dumping duties on certain cold-rolled flat steel products",
                     "Today the European Commission imposed anti-dumping duties on imports into the EU of certain cold-rolled flat steel products from India, Japan, Taiwan, Türkiye and Vietnam."))


DG_QUIET = dg_item("Press release", "4 December 2026", "eu-and-mercosur-hold-meetings-2026-12-04", "EU and Mercosur hold meetings to boost sustainability and trade cooperation",
                   "Representatives from the EU and Mercosur regions met this week.")
DG_NOW = dt.datetime(2026, 12, 8, 7, 0, tzinfo=KST)
GOES = dg_item("News article", "8 December 2026", "commission-imposes-definitive-safeguard-grain-oriented-electrical-steel-2026-12-08",
               "Commission imposes definitive safeguard measures on imports of grain-oriented electrical steel",
               "The Commission today imposed definitive safeguard measures in the form of tariff-rate quotas on imports of grain-oriented electrical steel.")
CUPS = dg_item("News article", "7 December 2026", "commission-imposes-anti-dumping-duties-tableware-2026-12-07",
               "Commission imposes anti-dumping duties on imports of ceramic tableware from China", "Today the Commission imposed anti-dumping duties on ceramic tableware.")
SHELF = dg_item("News article", "7 December 2026", "commission-imposes-anti-dumping-duties-steel-shelving-2026-12-07",
                "Commission imposes anti-dumping duties on imports of steel shelving units from China", "Today the Commission imposed anti-dumping duties on boltless steel shelving units from China.")


class DgNews(unittest.TestCase):
    """12-08: 출판청 적재가 멈춘 동안 무역총국 소식이 확정·잠정 관세·세이프가드를 먼저 알린다."""
    def test_items_first_run_fresh_rule_then_beat_news_is_b_12_08(self):
        items = w.dg_items(DG_HTML)
        self.assertEqual([(x["date"], x["type"], x["title"][:40]) for x in items],
                         [("2026-12-04", "News article", "Commission imposes duties on unfairly su"), ("2026-12-04", "Press release", "EU and Mercosur hold meetings to boost s"),
                          ("2026-11-24", "Press release", "Commission imposes provisional import qu"), ("2026-11-16", "News article", "Commission imposes anti-dumping duties o")])
        self.assertTrue(items[0]["summary"].startswith("Today the Commission imposed countervailing duties"))
        self.assertEqual([w.dg_product(x["title"]) for x in items],
                         ["lightweight thermal paper", "", "hybrid passenger vehicles", "cold-rolled flat steel products"])
        # 첫 실행: 자기 날짜가 지난 14일 안(11-24 이후)이면 새 항목(AGENTS.md), 그 전(11-16 냉연)은 기준선
        news, ev, err = w.dg_news_run(lambda url, **k: R(200, text=DG_HTML), DG_NOW, None, "S1")
        self.assertEqual(err, None)
        self.assertEqual(sorted((x["date"], x["baseline"]) for x in news), [("2026-11-16", True), ("2026-11-24", False), ("2026-12-04", False)])
        self.assertEqual([(e["date"], e["tier"], e.get("safeguard")) for e in ev], [("2026-12-04", "C", None), ("2026-11-24", "B", True)])
        self.assertIn("세이프가드 — 원산지 구분 없이 모든 수입(한국산 포함)", ev[1]["text"])
        # 다음 실행: 출입 업종 품목 세이프가드는 B, 업종 밖 품목·출입처 해외 공장 품목 아닌 다른 나라산(강철 선반)은 C
        news2, ev2, _ = w.dg_news_run(lambda url, **k: R(200, text=GOES + CUPS + SHELF + DG_HTML), DG_NOW, {"dgNews": news}, "S2")
        self.assertEqual([(e["tier"], e["product"]) for e in ev2],
                         [("B", "grain-oriented electrical steel"), ("C", "ceramic tableware"), ("C", "steel shelving units")])
        self.assertIn("「Commission imposes definitive safeguard measures on imports of grain-oriented electrical steel」", ev2[0]["text"])
        self.assertIn("다른 나라산(중국) — 한국산 조치 아님", ev2[2]["text"])
        # 화면 꼴이 바뀌어 링크·날짜를 못 읽으면 0건이 아니라 오류(저장된 소식은 지킨다)
        kept, ev3, err3 = w.dg_news_run(lambda url, **k: R(200, text="<html><p>maintenance</p></html>"), DG_NOW, {"dgNews": news2}, "S3")
        self.assertEqual((len(kept), ev3, err3), (len(news2), [], "집행위 소식 목록 꼴 아님(링크·날짜를 못 읽음)"))

    def test_same_measure_already_in_oj_list_is_c_and_third_country_tail_12_08(self):
        prev = {"dgNews": []}
        docs = [{"celex": "32026R2790", "date": "2026-12-07",
                 "title": "Commission Implementing Regulation (EU) 2026/2790 imposing a definitive safeguard measure on imports of grain-oriented flat-rolled products of silicon-electrical steel"}]
        _, ev, _ = w.dg_news_run(lambda url, **k: R(200, text=GOES), DG_NOW, prev, "S1", docs)
        self.assertEqual(ev[0]["tier"], "C")
        self.assertIn("관보 문서 2026/2790로 출판청 목록에 이미 들어옴", ev[0]["text"])
        far = [{**docs[0], "date": "2026-10-01"}]                                      # 날짜가 멀면 다른 조치
        self.assertEqual(w.dg_news_run(lambda url, **k: R(200, text=GOES), DG_NOW, prev, "S1", far)[1][0]["tier"], "B")
        hot = [{**docs[0], "title": "Commission Implementing Regulation (EU) 2026/2791 imposing anti-dumping duty on imports of hot-rolled flat steel originating in Egypt"}]
        self.assertEqual(w.dg_news_run(lambda url, **k: R(200, text=GOES), DG_NOW, prev, "S1", hot)[1][0]["tier"], "B")   # 'steel'·'flat'만 겹치면 같은 조치 아님
        cold = dg_item("News article", "8 December 2026", "commission-imposes-anti-dumping-duties-certain-cold-rolled-flat-steel-products-2026-12-08",
                       "Commission imposes anti-dumping duties on certain cold-rolled flat steel products",
                       "Today the European Commission imposed anti-dumping duties on imports into the EU of certain cold-rolled flat steel products from India, Japan, Taiwan, Türkiye and Vietnam.")
        e = w.dg_news_run(lambda url, **k: R(200, text=cold), DG_NOW, prev, "S1")[1][0]
        self.assertEqual((e["tier"], e["product"]), ("B", "cold-rolled flat steel products"))       # 출입처 해외 공장 품목(포스코 베트남 냉연)
        self.assertIn("다른 나라산(베트남·인도·튀르키예·일본·대만) — 한국산 조치 아님, 출입처 해외 공장이 수출자인지는 관보 본문", e["text"])

    def test_news_failure_marks_watch_partial_and_keeps_list_12_08(self):
        get, _ = fake(BASE, dg=DG_HTML)
        doc = w.run(DG_NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["status"], len(doc["dgNews"]), "dgNewsError" in doc), ("ok", 3, False))
        get2, _ = fake(BASE, fail=("dgnews",))
        doc2 = w.run(DG_NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["status"], doc2["checks"][0]["error"], doc2["dgNewsError"], len(doc2["dgNews"])),
                         ("partial", "집행위 소식 HTTP 503", "집행위 소식 HTTP 503", 3))           # 0건이 아니라 실패 — 저장된 소식은 그대로


class SparqlRetry(unittest.TestCase):
    def test_connection_error_is_retried_once_12_08(self):
        n, waits = {"k": 0}, []

        def get(url, params=None, headers=None, timeout=None):
            n["k"] += 1
            if n["k"] == 1:
                raise ConnectionError("HTTPSConnectionPool(host='publications.europa.eu', port=443): Max retries exceeded")
            return R(200, rows(("32026R2498", "2026-11-05", TCBAM)))
        self.assertEqual(len(w.sparql_rows(get, "q", waits.append)), 1)
        self.assertEqual((n["k"], waits), (2, [w.RETRY_WAIT]))

        def down(url, params=None, headers=None, timeout=None):
            raise ConnectionError("HTTPSConnectionPool(host='publications.europa.eu')")
        with self.assertRaises(RuntimeError) as cm:
            w.sparql_rows(down, "q", lambda s: None)
        self.assertEqual(str(cm.exception), "ConnectionError")                       # 오류 문구는 종류 이름만(주소 꼬리 없이)


class Cbam(unittest.TestCase):
    """12-07: 기자가 11-25 'EU CBAM 이행규정 2026/2498 K-ETS 공제 인정'을 다뤘는데 레이더에 CBAM 감시가 없었다."""
    def test_cbam_acts_first_run_baseline_then_b_events_12_07(self):
        get, calls = fake(BASE, cbam=[("32026R2498", "2026-11-20", TCBAM)])
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual([(r["celex"], r["kind"], r["topics"], r["baseline"]) for r in doc["cbam"]],
                         [("32026R2498", "시행규정", ["제3국에서 낸 탄소 가격 공제"], True)])
        self.assertFalse([e for e in doc["events"] if e.get("cbam")])                 # 첫 실행은 기준선
        later = [("32026R2498", "2026-11-20", TCBAM),
                 ("32026R2700", "2026-12-03", "Commission Delegated Regulation (EU) 2026/2700 amending Regulation (EU) 2023/956 as regards default values and verification"),
                 ("32026R2701R(01)", "2026-12-03", "Corrigendum to Commission Implementing Regulation (EU) 2026/2498 (carbon border adjustment)"),
                 ("62026CJ0100", "2026-12-03", "Judgment of the Court — CBAM")]
        get2, calls2 = fake(BASE, cbam=later)
        doc2 = w.run(NOW + dt.timedelta(hours=6), doc, get=get2, sleep=lambda s: None)
        ev = {e["id"]: e for e in doc2["events"] if e.get("cbam")}
        self.assertEqual(sorted(ev), ["eucbam:32026R2700", "eucbam:32026R2701R(01)"])   # 법원 판결은 뺀다
        e = ev["eucbam:32026R2700"]
        self.assertEqual((e["tier"], e["kind"], e["number"]), ("B", "EU 관보 CBAM(위임규정)", "2026/2700"))
        self.assertIn("제목 낱말 풀이: 기본값(내재 배출량) · 검증·검증기관", e["text"])
        self.assertEqual(ev["eucbam:32026R2701R(01)"]["tier"], "C")                   # 정정
        # CBAM 목록 실패는 감시 일부 실패(저장된 CBAM 기록은 지킨다)
        get3, _ = fake(BASE, fail=("cbam",))
        doc3 = w.run(NOW + dt.timedelta(hours=12), doc2, get=get3, sleep=lambda s: None)
        self.assertEqual(doc3["status"], "partial")
        self.assertIn("CBAM 목록 HTTP 503", doc3["checks"][0]["error"])
        self.assertEqual({r["celex"] for r in doc3["cbam"]}, {r["celex"] for r in doc2["cbam"]})


class CbamWindow(unittest.TestCase):
    """12-07: CBAM 날짜는 채택일 — 2026/2498(11-05 채택·11-16 게재)이 첫 실행(30일 창) 밖이라 목록 0건. 창을 60일로 넓히되 옛 창 밖 문서는 기준선."""
    def test_widened_window_baselines_docs_outside_old_window_12_07(self):
        get, _ = fake(BASE, cbam=[])
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["cbam"], doc["cbamDays"]), ([], w.CBAM_DAYS))
        del doc["cbamDays"]                                                            # 12-07 첫 실행 저장본(30일 창)
        tdv = "Commission Implementing Regulation (EU) 2026/2300 amending Implementing Regulation (EU) 2025/2621 under Regulation (EU) 2023/956 as regards default values"
        rows = [("32026R2300", "2026-10-05", tdv), ("32026R2600", "2026-11-15", TCBAM)]
        get2, _ = fake(BASE, cbam=rows)
        doc2 = w.run(NOW + dt.timedelta(hours=6), doc, get=get2, sleep=lambda s: None)
        self.assertEqual({r["celex"]: r["baseline"] for r in doc2["cbam"]}, {"32026R2300": True, "32026R2600": False})
        self.assertEqual([e["id"] for e in doc2["events"] if e.get("cbam")], ["eucbam:32026R2600"])   # 옛 30일 창 밖(10-05)은 기준선
        self.assertIn("문서 날짜 2026-11-15 — 채택일, 관보 게재일 아님", [e for e in doc2["events"] if e.get("cbam")][0]["text"])
        self.assertEqual(doc2["cbamDays"], 60)
        # 다음 실행부터는 60일 창 안의 새 문서는 날짜가 오래돼도 새 알림
        get3, _ = fake(BASE, cbam=rows + [("32026R2310", "2026-10-06", tdv.replace("2300", "2310"))])
        doc3 = w.run(NOW + dt.timedelta(hours=12), doc2, get=get3, sleep=lambda s: None)
        self.assertEqual([e["id"] for e in doc3["events"] if e.get("cbam")], ["eucbam:32026R2600", "eucbam:32026R2310"])


class FastList(unittest.TestCase):
    def test_cellar_notification_adds_tyre_regulation_missing_from_sparql_12_07(self):
        get, calls = fake_fast(BASE)
        doc = w.run(FAST_NOW, fast_prev(), get=get, sleep=lambda s: None, fast=True)
        self.assertEqual(calls[1], ("NOTIF", "2026-12-01T08:50:00", "1"))     # 커서가 없으면 엿새 전부터(UTC)
        self.assertEqual([c for c in calls if isinstance(c, tuple) and c[0] == "TITLE"], [("TITLE", "32026R2650"), ("TITLE", "32026R2655")])
        self.assertIn("32026R2650", calls)                                    # 본문은 지금처럼 Cellar
        [e] = doc["events"]
        self.assertEqual((e["id"], e["tier"], e["kind"], e["companies"], e["date"]), ("euoj:32026R2650", "A", "EU 관보 무역구제(확정 관세)", ["한국타이어"], "2026-12-04"))
        f = doc["checks"][0]["fast"]
        self.assertEqual((f["status"], f["pages"], f["items"], f["celex"], f["titles"], f["td"], f["added"], f["noTitle"]), ("ok", 1, 4, 2, 2, 1, 1, 0))
        self.assertEqual((doc["status"], doc["fastCursor"], doc["fastPending"], doc["fastDocs"], doc["fastV"]), ("ok", "2026-12-07T02:50:00", [], [], w.FAST_V))
        self.assertEqual(doc["fastChecked"], ["32026R2650", "32026R2655"])
        # 다음 실행: 같은 알림이 겹쳐 와도 제목을 다시 안 읽고, 출판청 목록이 따라잡아도 다시 받지 않는다
        get2, calls2 = fake_fast(BASE + [("32026R2650", "2026-12-04", TTYRE)])
        doc2 = w.run(FAST_NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None, fast=True)
        self.assertEqual(calls2[1], ("NOTIF", "2026-12-07T02:50:00", "1"))
        self.assertFalse([c for c in calls2 if isinstance(c, tuple) and c[0] == "TITLE"])
        self.assertNotIn("32026R2650", calls2)
        self.assertEqual([x["id"] for x in doc2["events"]], ["euoj:32026R2650"])

    def test_notification_failure_is_not_a_watch_failure(self):
        for kw, err in (({"notif_status": 503}, "알림 HTTP 503"), ({"items": None}, "알림 꼴 아님")):
            if kw.get("items", 1) is None:
                get, calls = fake_fast(BASE, pages=["<html>maintenance</html>"])
            else:
                get, calls = fake_fast(BASE, **kw)
            doc = w.run(FAST_NOW, fast_prev(fastCursor="2026-12-07T00:00:00", fastV=w.FAST_V), get=get, sleep=lambda s: None, fast=True)
            f = doc["checks"][0]["fast"]
            self.assertEqual((f["status"], doc["status"]), ("failed", "ok"))   # 원래 목록(SPARQL)은 정상
            self.assertIn(err, f["error"])
            self.assertEqual(doc["fastCursor"], "2026-12-07T00:00:00")        # 실패하면 커서를 옮기지 않는다

    def test_title_or_body_not_ready_waits_for_the_next_run(self):
        get, calls = fake_fast(BASE, no_branch=("32026R2650",))
        doc = w.run(FAST_NOW, fast_prev(), get=get, sleep=lambda s: None, fast=True)
        self.assertEqual((doc["events"], doc["fastPending"], doc["checks"][0]["fast"]["noTitle"]), ([], ["32026R2650"], 1))
        get2, calls2 = fake_fast(BASE, items=[])                              # 다음 실행: 알림에는 더 없지만 미뤄 둔 CELEX를 먼저 읽는다
        doc2 = w.run(FAST_NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None, fast=True)
        self.assertEqual([x["id"] for x in doc2["events"]], ["euoj:32026R2650"])
        # 본문이 아직 없으면(404) 오류로 세지 않고 다음 실행에 다시 더한다
        get3, calls3 = fake_fast(BASE, missing=("32026R2650",))
        doc3 = w.run(FAST_NOW, fast_prev(), get=get3, sleep=lambda s: None, fast=True)
        self.assertEqual((doc3["status"], doc3["events"], doc3["checks"][0]["fast"]["bodyLater"]), ("ok", [], 1))
        self.assertEqual([d["celex"] for d in doc3["fastDocs"]], ["32026R2650"])
        get4, calls4 = fake_fast(BASE, items=[])
        doc4 = w.run(FAST_NOW + dt.timedelta(hours=3), doc3, get=get4, sleep=lambda s: None, fast=True)
        self.assertIn("32026R2650", calls4)
        self.assertEqual([x["id"] for x in doc4["events"]], ["euoj:32026R2650"])
        self.assertEqual(doc4["fastDocs"], [])

    def test_page_limit_moves_cursor_to_the_last_notification(self):
        page = notif([([f"celex:32026R{2600 + i}"], f"2026-12-06T{10 + i:02d}:00:00+01:00") for i in range(3)], more=True)
        get, calls = fake_fast(BASE, pages=[page] * w.NOTIF_PAGES)
        doc = w.run(FAST_NOW, fast_prev(fastCursor="2026-12-07T05:00:00", fastV=w.FAST_V), get=get, sleep=lambda s: None, fast=True)   # 커서가 몇 시간 뒤(평소)
        f = doc["checks"][0]["fast"]
        self.assertEqual((f["pages"], f["truncated"]), (w.NOTIF_PAGES, True))
        self.assertEqual(doc["fastCursor"], "2026-12-06T10:00:00")            # 가장 늦은 알림(11:00 UTC) 한 시간 앞

    def test_title_budget_defers_the_rest(self):
        items = [([f"celex:32026R{2600 + i}"], "2026-12-06T10:00:00+01:00") for i in range(w.TITLE_BUDGET + 3)]
        get, calls = fake_fast(BASE, items=items)
        doc = w.run(FAST_NOW, fast_prev(fastCursor="2026-12-07T05:00:00", fastV=w.FAST_V), get=get, sleep=lambda s: None, fast=True)
        self.assertEqual(len([c for c in calls if isinstance(c, tuple) and c[0] == "TITLE"]), w.TITLE_BUDGET)
        self.assertEqual(len(doc["fastPending"]), 3)
        self.assertEqual(doc["checks"][0]["fast"]["titleLater"], 3)

    def test_parsers(self):
        self.assertEqual(w.notif_items(notif(NOTIF_ITEMS[:1])), [("32026R2650", "2026-12-05T08:12:01+01:00")])
        self.assertTrue(w.notif_more(notif([], more=True)))
        self.assertFalse(w.notif_more(notif([])))
        self.assertEqual(w.title_date(TTYRE), "2026-12-04")
        self.assertTrue(all(w.FAST_CELEX.match(c) for c in ("32026R2650", "32026D0087", "52026XC07001")))
        self.assertFalse(any(w.FAST_CELEX.match(c) for c in ("62025CJ0301", "32026R2547R(01)", "02023R0265-20261021")))

    def test_notification_parse_is_wide_and_diagnostics_count_only(self):
        xml = ('<rss><channel><notifReq:moreEntries>false</notifReq:moreEntries>'
               '<item><ns2:identifier type="production">celex:32026R2650</ns2:identifier><ns2:date>2026-12-05T08:12:01+01:00</ns2:date></item>'
               '<item><notifEntry:identifier>cellar:abc</notifEntry:identifier><notifEntry:date>2026-12-05T07:00:00+01:00</notifEntry:date></item>'
               '<item><notifEntry:identifier>celex:62025CJ0301</notifEntry:identifier><notifEntry:date>2026-12-05T09:30:00+01:00</notifEntry:date></item>'
               '</channel></rss>')
        found = w.notif_items(xml)
        self.assertEqual(found, [("32026R2650", "2026-12-05T08:12:01+01:00"), (None, "2026-12-05T07:00:00+01:00"), ("62025CJ0301", "2026-12-05T09:30:00+01:00")])
        st = w.notif_stats(found)
        self.assertEqual(st, {"withCelex": 2, "sectors": {"3": 1, "6": 1}, "maxR": 2650, "maxD": None, "first": "12-05T07:12", "last": "12-05T08:30",
                              "earliest": "12-05T06:00", "latest": "12-05T08:30"})

    def test_title_with_its_own_number_wins_and_max_act_is_kept_12_07(self):
        # 서지에 다른 법령 제목이 먼저 오면(예: 근거 규정) 무역구제 규정을 놓친다 — 자기 번호가 든 제목을 고른다
        notice = ('<NOTICE type="branch"><WORK><WORK_DATE_DOCUMENT><VALUE>2026-12-04</VALUE></WORK_DATE_DOCUMENT>'
                  '<X><EXPRESSION_TITLE><VALUE>Regulation (EU) 2016/1037 on protection against subsidised imports</VALUE></EXPRESSION_TITLE></X></WORK>'
                  f'<EXPRESSION><EXPRESSION_TITLE><VALUE>{TTYRE}</VALUE></EXPRESSION_TITLE></EXPRESSION></NOTICE>')
        title, day = w.cellar_title(lambda *a, **k: R(200, text=notice), "32026R2650")
        self.assertEqual((title[:58], day), ("Commission Implementing Regulation (EU) 2026/2650 of 4 Dec", "2026-12-04"))
        one = '<NOTICE><EXPRESSION><EXPRESSION_TITLE><VALUE>Notice of initiation of an anti-dumping proceeding</VALUE></EXPRESSION_TITLE></EXPRESSION></NOTICE>'
        self.assertEqual(w.cellar_title(lambda *a, **k: R(200, text=one), "52026XC07001")[0], "Notice of initiation of an anti-dumping proceeding")
        # 적재 알림의 올해 가장 큰 법령 번호와 알림 시각을 실행마다 이어 둔다(그보다 큰 번호가 안 들어오면 그 뒤 관보는 아직 출판청에 없다)
        get, calls = fake_fast(BASE)
        doc = w.run(FAST_NOW, fast_prev(fastCursor="2026-12-07T05:00:00", fastV=w.FAST_V), get=get, sleep=lambda s: None, fast=True)
        m = doc["fastMax"]
        self.assertEqual((m["celex"], m["num"], m["at"]), ("32026R2655", 2655, "2026-12-05T07:12:05Z"))
        self.assertEqual(doc["checks"][0]["fast"]["maxAct"], m)
        prev = {**doc, "fastMax": {"celex": "32026D2705", "num": 2705, "at": "2026-12-04T01:31:00Z", "seenAt": "2026-12-07T21:19:00+09:00"}}
        get2, calls2 = fake_fast(BASE)
        doc2 = w.run(FAST_NOW + dt.timedelta(hours=3), prev, get=get2, sleep=lambda s: None, fast=True)
        self.assertEqual(doc2["fastMax"]["num"], 2705)                          # 더 작은 번호로는 안 바꾼다
        self.assertEqual(w.merge_max({"celex": "32025R3999", "num": 3999}, {"celex": "32026R0001", "num": 1, "at": None}, "s")["num"], 1)   # 해가 바뀌면 새 해

    def test_catch_up_reads_more_pages_when_the_cursor_is_a_day_behind_12_07(self):
        # 되돌린 뒤 실행마다 4쪽씩만 따라가 사흘 넘게 뒤처졌다 — 커서가 하루 넘게 뒤면 10쪽·제목 30건까지
        page = notif([([f"celex:32026R{2600 + i}"], f"2026-12-06T{10 + i:02d}:00:00+01:00") for i in range(3)], more=True)
        get, calls = fake_fast(BASE, pages=[page] * 12)
        doc = w.run(FAST_NOW, fast_prev(fastCursor="2026-12-04T01:04:51", fastV=w.FAST_V), get=get, sleep=lambda s: None, fast=True)
        f = doc["checks"][0]["fast"]
        self.assertEqual((f["pages"], f["truncated"], f.get("catchup")), (w.NOTIF_CATCHUP_PAGES, True, True))
        get2, calls2 = fake_fast(BASE, pages=[page] * 12)                  # 몇 시간 뒤면 평소처럼 4쪽
        doc2 = w.run(FAST_NOW, fast_prev(fastCursor="2026-12-07T05:00:00", fastV=w.FAST_V), get=get2, sleep=lambda s: None, fast=True)
        f2 = doc2["checks"][0]["fast"]
        self.assertEqual((f2["pages"], f2.get("catchup")), (w.NOTIF_PAGES, None))
        # 따라잡기 때는 제목도 30건까지
        items = [([f"celex:32026R{2600 + i}"], "2026-12-06T10:00:00+01:00") for i in range(w.TITLE_BUDGET_CATCHUP + 2)]
        get3, calls3 = fake_fast(BASE, items=items)
        doc3 = w.run(FAST_NOW, fast_prev(fastCursor="2026-12-04T01:04:51", fastV=w.FAST_V), get=get3, sleep=lambda s: None, fast=True)
        self.assertEqual(len([c for c in calls3 if isinstance(c, tuple) and c[0] == "TITLE"]), w.TITLE_BUDGET_CATCHUP)
        self.assertEqual(len(doc3["fastPending"]), 2)

    def test_identifier_diagnostics_are_counts_and_shapes_only_12_07(self):
        xml = notif([(["celex:32026R2650", "oj:JOL_2026_2650"], "2026-12-05T08:12:01+01:00"),
                     (["oj:JOL_2026_2651"], "2026-12-05T08:13:00+01:00"),
                     ([], "2026-12-05T08:14:00+01:00")])
        per = w.notif_ids(xml)
        self.assertEqual([sorted({p for p, _ in ids}) for ids in per], [["celex", "cellar", "oj"], ["cellar", "oj"], ["cellar"]])
        st = w.id_stats(per)
        self.assertEqual(st, {"prefixes": {"cellar": 3, "celex": 1, "oj": 2}, "noCelex": {"cellar": 2, "oj": 1}, "shapes": {"oj:JOL_9999_9999": 2}})
        self.assertNotIn("2650", repr(st))                                     # 값(번호)은 남기지 않는다
        self.assertTrue(w.self_titled("32026R2650", TTYRE))
        self.assertTrue(w.self_titled("32026D0087", "Council Decision (EU) 2026/87 of 2 December 2026 on something"))
        self.assertFalse(w.self_titled("32026R2650", "Regulation (EU) 2016/1036 on protection against dumped imports"))
        self.assertFalse(w.self_titled("52026XC07001", "Notice of initiation"))
        get, calls = fake_fast(BASE)
        doc = w.run(FAST_NOW, fast_prev(), get=get, sleep=lambda s: None, fast=True)
        f = doc["checks"][0]["fast"]
        self.assertEqual((f["selfTitle"], f["titles"]), (2, 2))
        self.assertEqual(f["diag"]["ids"]["prefixes"], {"cellar": 4, "celex": 4, "oj": 1})

    def test_update_probe_counts_this_years_acts_missing_from_create_12_07(self):
        def get(url, params=None, headers=None, timeout=None):
            self.assertEqual((params["type"], params["wemiClasses"]), ("UPDATE", "work"))
            return R(200, text=notif([(["celex:32026R2700", "oj:JOL_2026_2700"], "2026-12-04T09:00:00+01:00"),
                                      (["celex:32026R2650"], "2026-12-04T09:01:00+01:00"),
                                      (["celex:32019R1234"], "2026-12-04T09:02:00+01:00"),     # 옛 법령 고침 — 세지 않음
                                      (["celex:32026D2710"], "2026-12-04T09:03:00+01:00")], more=True))
        now_utc = FAST_NOW.astimezone(dt.timezone.utc)
        u = w.update_probe(get, "2026-12-04T01:04:51", now_utc, {"32026R2650"}, set(), {"32026D2710"})
        self.assertEqual(u, {"items": 4, "more": True, "rd": 3, "notInCreate": 2, "unseen": 1, "maxNum": 2710, "range": "12-04T08:00~12-04T08:03"})
        self.assertEqual(w.update_probe(lambda *a, **k: R(400, text="bad"), "2026-12-04T01:04:51", now_utc, set(), set(), set()), {"error": "HTTP 400"})

        def boom(*a, **k):
            raise TimeoutError("slow")
        self.assertEqual(w.update_probe(boom, "2026-12-04T01:04:51", now_utc, set(), set(), set()), {"error": "TimeoutError"})

    def test_new_version_rewinds_the_cursor_once_and_rereads_recent_titles_12_07(self):
        # 첫 운영은 알림 꼴을 좁게 읽고 커서만 지나갔다 — 판이 바뀌면 한 번 처음(엿새 전)부터. 판 3(제목 고르는 법 바뀜)부터는
        # 제목을 읽은 CELEX 가운데 마지막 RECHECK_ON_V건도 한 번 다시 읽는다(그보다 앞은 그대로 둔다)
        older = [f"32026R{1000 + i}" for i in range(5)]
        prev = fast_prev(fastCursor="2026-12-07T11:49:00", fastV=2, fastChecked=older + ["32026R2655"] + [f"32026D{3000 + i}" for i in range(w.RECHECK_ON_V - 1)])
        get, calls = fake_fast(BASE)
        doc = w.run(FAST_NOW, prev, get=get, sleep=lambda s: None, fast=True)
        self.assertEqual(calls[1], ("NOTIF", "2026-12-01T08:50:00", "1"))
        self.assertEqual([c for c in calls if isinstance(c, tuple) and c[0] == "TITLE"], [("TITLE", "32026R2650"), ("TITLE", "32026R2655")])
        self.assertEqual(doc["fastChecked"][:5], older)                         # 앞의 것은 남는다
        self.assertEqual(doc["fastChecked"][-2:], ["32026R2650", "32026R2655"])
        self.assertTrue(doc["checks"][0]["fast"]["rewound"])
        self.assertEqual([e["id"] for e in doc["events"]], ["euoj:32026R2650"])
        get2, calls2 = fake_fast(BASE + [("32026R2650", "2026-12-04", TTYRE)])
        doc2 = w.run(FAST_NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None, fast=True)
        self.assertEqual(calls2[1], ("NOTIF", doc["fastCursor"], "1"))         # 다음 실행은 되돌리지 않는다
        self.assertNotIn("rewound", doc2["checks"][0]["fast"])
