"""유럽 공장 환경영향평가(슬로바키아 질리나 지방청 EIA 게시 목록, 12-07 탐침 실제 목록 꼴·PDF 표 꼴): 목록 줄 나누기(날짜 없는 줄·
'dňa' 빠진 줄·쿠키 PDF), 표 칸 먼저(문단에 남은 앞 공고 이름에 속지 않음), 결정문 신청인 문장, 본문 언급 C, 첫 실행 기준선과 14일 예외,
45일 넘은 공고, PDF 실패 재시도, 목록 실패는 0이 아니라 미확인(이전 결과 유지)."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eu_site_permit_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 8, 6, 50, tzinfo=KST)
BASE = "/swift_data/source/miestna_statna_sprava/l_rybarik_cp_za/oszp_za/2026/"


class R:
    def __init__(self, status=200, text="", content=b""):
        self.status_code, self.text, self.content = status, text, content


def link(path, label):
    return f'<p><a href="{path}">{label}</a></p>\n'


# 12-07 탐침: 목록 맨 위 세 줄 + EPP·태양광(옛 공고) + 날짜 꼴이 다른 줄 + 쿠키 안내(다른 폴더 PDF)
PAGE = ("<main><nav>…</nav><div>\n"
        + link(BASE + "2026_15.pdf", "Informácia pre verejnosť: „Modrica, 1.etapa - Nebytová budova, ulica Za plavárňou, Žilina“, zverejnené dňa 3.12.2026 (PDF, 129 kB)")
        + link(BASE + "2026_089285_008.pdf", "Záväzné stanovisko zo zisťovacieho konania navrhovanej činnosti: ,,IBV Diel Brezany“, zverejnené dňa 25.11.2026 (PDF, 439 kB)")
        + link(BASE + "2026_087369_014.pdf", "Záväzné stanovisko zo zisťovacieho konania zmeny navrhovanej činnosti: Integrované zhodnocovacie zariadenie Gbeľany – areál IZZ, zmena dopravy., zverejnené dňa 13.11.2026 (PDF, 444 kB)")
        + link("/swift_data/source/miestna_statna_sprava/okres_zilina/zivotne_prostredie/uradna_tabula/2026/2026_028384_013.pdf",
               "Záväzné stanovisko zo zisťovacieho konania: Zmena navrhovanej činnosti „EPP (Výroba elektronických súčiastok)“, zverejnené dňa 13. 03. 2026 (PDF, 387 kB)")
        + link(BASE + "2026_1.pdf", "Informácia pre verejnosť: „EPP (Výroba elektronických súčiastok)“, zverejnené dňa 3.2.2026 (PDF, 122 kB)")
        + link(BASE + "2026_015813_010.pdf", "Záväzné stanovisko zo zisťovacieho konania „Fotovoltická elektráreň Kia Slovakia s. r. o. (PDF, 368 kB)")
        + link("/swift_data/source/miestna_statna_sprava/ou_zilina/oszp/eia/2025/Info_Jasenove.pdf",
               "Informácia pre verejnosť: Zmeny a Doplnky č. 3 územného plánu obce Jasenové, zverejnené 11. 06. 2025 (PDF, 120 kB)")
        + "</div></main><footer>"
        + link("/swift_data/source/mvsr/skis_mv_sr/data_protection_ochrana_osobnych_udajov/gdpr-cookies.pdf", "Vyhlásenie o cookies (PDF, 398 kB)")
        + "</footer>")

# 12-07 화면에서 본 2026_1.pdf 꼴: a) 문단에는 앞 공고의 'Fotovoltická elektráreň Kia Slovakia'가 남아 있고 표의 신청인은 MOBIS
EPP_TEXT = """Informácia pre verejnosť podľa § 24 ods. 1 zákona č. 24/2006 Z. z. o posudzovaní vplyvov
na životné prostredie a o zmene a doplnení niektorých zákonov v znení neskorších
predpisov (ďalej len „zákon EIA“) k oznámeniu o zmene navrhovanej činnosti.
a) Okresný úrad Žilina, odbor starostlivosti o životné prostredie, Vysokoškolákov
8556/33B, 010 08 Žilina, oznamuje verejnosti, že navrhovaná činnosť „Fotovoltická
elektráreň Kia Slovakia s. r. o.“ podlieha zisťovaciemu konaniu podľa § 18 ods. 2 písm.
d) zákona EIA.
Príslušný orgán
Okresný úrad Žilina,
odbor starostlivosti o životné prostredie,
Vysokoškolákov 8556/33B,
010 08 Žilina
Názov navrhovanej
činnosti
EPP (Výroba elektronických súčiastok)
Miesto realizácie
k.ú. Gbeľany parc. č. 851/40, 848/9, 851/122, 851/123 a v katastrálnom území Nededza parc. č. 564/50
Predmet činnosti
8. Strojársky a elektrotechnický priemysel pol. č. 6 Strojárska alebo elektrotechnická výroba, okrem položky 1. až 5. tejto
kapitoly
13. Infraštruktúra, pol. č. 2 Parkovacie plochy od 100 do 500 parkovacích stojísk pre motorové vozidlá vrátane obe pre
zisťovacie konanie
Navrhovateľ
MOBIS Slovakia s. r. o.,  MOBIS ulica 1, 013 02 Gbeľany
IČO: 35 876 557
b) Okresný úrad Žilina, odbor starostlivosti o životné prostredie podľa § 24 ods. 1 písm. b) zákona EIA oznamuje, že doručením
oznámenia o zmene navrhovanej činnosti dňa 30. 01. 2026 sa začalo zisťovacie konanie o posudzovaní vplyvov zmeny navrhovanej
činnosti na životné prostredie.
Povoľujúci orgán Obec Gbeľany
- Rozhodnutie v zmysle stavebného zákona
c) Informácie o navrhovanej činnosti alebo jej zmene je možné získať u príslušného orgánu.
"""

# 결정문(구속 의견) 꼴: 표 없이 '…činnosti „…“ … sa nebude posudzovať' + 'Navrhovateľ, 이름, 주소, IČO: … (ďalej len „navrhovateľ“), doručil…'
KIA_ZS = """KÓPIA Číslo spisu OU-ZA-OSZP3-2026/015813-010 Žilina 05. 03. 2026
Záväzné stanovisko zo zisťovacieho konania
Výrok
Okresný úrad Žilina, odbor starostlivosti o životné prostredie ako príslušný orgán podľa § 1 ods. 1 písm. c) zákona č. 24/2006 Z. z.
(ďalej len „zákon EIA“) vydáva záväzné stanovisko, že zmena navrhovanej činnosti „Fotovoltická elektráreň Kia Slovakia s. r. o.“
umiestnená v katastrálnom území Teplička nad Váhom
sa nebude posudzovať
podľa zákona EIA.
Odôvodnenie
Navrhovateľ, Kia Slovakia s. r. o., Sv. Jána Nepomuckého 1282/1, 013 01 Teplička nad Váhom, IČO: 35 876 832 (ďalej len „navrhovateľ“),
doručil dňa 12.01.2026 Okresnému úradu Žilina oznámenie o zmene navrhovanej činnosti.
"""

# 이웃 공장으로만 나오는 꼴(신청인은 다른 회사) — 2021 CTPark 결정문 대목
CTP = """Záväzné stanovisko zo zisťovacieho konania
Navrhovateľ, CTP Invest, spol. s r. o., Ruská 83, Praha, IČO: 12 345 678 (ďalej len „navrhovateľ“), doručil dňa 10.11.2026 oznámenie.
Areál je v rámci priemyselnej zóny nadväzujúcej na existujúci areál výrobného závodu Mobis Slovakia na západe od areálu a haly „ZG2“ na juhu.
"""

MODRICA = """Informácia pre verejnosť
Názov navrhovanej činnosti Modrica, 1.etapa - Nebytová budova
Navrhovateľ Modrica s.r.o., Žilina IČO: 11 111 111
"""


def fake(pages, pdfs=None, fail=()):
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append(url)
        if any(f in url for f in fail):
            raise type("ConnectTimeout", (Exception,), {})("x")
        if url == w.SK_LIST:
            return pages if isinstance(pages, R) else R(text=pages)
        return R(content=(pdfs or {}).get(url.rsplit("/", 1)[1], "").encode("utf-8"))
    return get, calls


def pdf_of(content):
    return content.decode("utf-8")


class ListTest(unittest.TestCase):
    def test_items(self):
        items = w.sk_items(PAGE)
        self.assertEqual(len(items), 7)   # 쿠키 안내 PDF는 목록 폴더가 아니라 뺀다
        self.assertEqual(items[0]["posted"], "2026-12-03")
        self.assertEqual(items[0]["title"], "Informácia pre verejnosť: „Modrica, 1.etapa - Nebytová budova, ulica Za plavárňou, Žilina“")
        self.assertEqual(items[3]["posted"], "2026-03-13")                       # 'dňa 13. 03. 2026'(띄어 씀)
        self.assertIsNone(items[5]["posted"])                                    # 게시일 없는 줄은 날짜를 만들지 않는다
        self.assertEqual(items[5]["title"], "Záväzné stanovisko zo zisťovacieho konania „Fotovoltická elektráreň Kia Slovakia s. r. o.")
        self.assertEqual(items[6]["posted"], "2025-06-11")                       # 'zverejnené 11. 06. 2025'('dňa' 빠짐)
        self.assertTrue(all(x["id"].startswith("skza:") and x["url"].startswith("https://www.minv.sk/swift_data/") for x in items))
        self.assertEqual(len({x["id"] for x in items}), 7)
        self.assertEqual(w.sk_items(PAGE)[0]["id"], items[0]["id"])            # 같은 주소 = 같은 id

    def test_kinds(self):
        self.assertEqual(w.kind_of("Informácia pre verejnosť: „EPP (Výroba elektronických súčiastok)“")[0], "info")
        self.assertEqual(w.kind_of("Oznámenie o zmene navrhovanej činnosti: „Integrované zhodnocovacie zariadenie Gbeľany“")[0], "change")
        self.assertEqual(w.kind_of("Záväzné stanovisko zo zisťovacieho konania: Zmena navrhovanej činnosti „EPP“")[0], "binding")
        self.assertEqual(w.kind_of("Informácia pre verejnosť o odvolaní k zmene navrhovanej činnosti „Betonáreň Žilina 2“")[0], "appeal")
        self.assertEqual(w.kind_of("Rozhodnutie zo zisťovacieho konania strategického dokumentu: „Zmeny a Doplnky č. 4 Územného plánu obce Teplička nad Váhom“")[0], "sea")
        self.assertEqual(w.kind_of("Záverečné stanovisko ,,Územný plán Nededza“")[0], "sea")
        # 제목에 종류 낱말이 없으면 본문 첫머리(결정·구속 의견)로
        self.assertEqual(w.kind_of("Technologické vybavenie tunela Višňové - 4x DG", "Číslo spisu … Záväzné stanovisko zo zisťovacieho konania Výrok")[0], "binding")
        self.assertEqual(w.kind_of("Technologické vybavenie tunela Višňové - 4x DG")[0], "other")


class FieldsTest(unittest.TestCase):
    def test_table_beats_leftover_paragraph(self):
        f = w.fields(EPP_TEXT, "Informácia pre verejnosť: „EPP (Výroba elektronických súčiastok)“")
        self.assertEqual(f["name"], "EPP (Výroba elektronických súčiastok)")          # 문단의 'Fotovoltická … Kia'가 아니다
        self.assertEqual(f["proposer"], "MOBIS Slovakia s. r. o., MOBIS ulica 1, 013 02 Gbeľany")
        self.assertEqual(f["started"], "2026-01-30")
        self.assertEqual(f["authority"], "Obec Gbeľany")
        self.assertIn("Gbeľany", f["place"])
        self.assertIn("Parkovacie plochy od 100 do 500", f["subject"])
        rec = w.assess({"id": "skza:a", "url": "u", "title": "Informácia pre verejnosť: „EPP (Výroba elektronických súčiastok)“", "posted": "2026-02-03"}, EPP_TEXT)
        self.assertEqual((rec["company"], rec["matchedBy"], rec["tier"]), ("현대모비스", "신청인", "A"))
        text = w.line(rec)
        self.assertIn("신청인 MOBIS Slovakia", text)
        self.assertIn("elektronických súčiastok=전자부품", text)
        self.assertNotIn("Fotovoltická", text)

    def test_sub_item_letter_does_not_cut_field(self):
        f = w.fields("Názov navrhovanej činnosti Diverzifikácia palivovej základne - LPG Plynové zariadenie – Kia Slovakia s.r.o. "
                     "Miesto realizácie KN-C parc. č. 1532/7 v k.ú. Teplička nad Váhom "
                     "Predmet činnosti 9.13 Nadzemné sklady s kapacitou a) zemného plynu od 50 000 m3 do 100 000 m3 "
                     "Navrhovateľ Kia Motors Slovakia s.r.o., 3. Sv. Jána Nepomuckého 1282/1, 013 01 Teplička nad Váhom "
                     "oznámenia o zmene navrhovanej činnosti navrhovateľom. c) Informácie o navrhovanej činnosti")
        self.assertIn("a) zemného plynu od 50 000 m3 do 100 000 m3", f["subject"])
        self.assertEqual(f["proposer"], "Kia Motors Slovakia s.r.o., 3. Sv. Jána Nepomuckého 1282/1, 013 01 Teplička nad Váhom")

    def test_decision_sentence(self):
        title = "Záväzné stanovisko zo zisťovacieho konania „Fotovoltická elektráreň Kia Slovakia s. r. o."   # 닫는 따옴표 없음(실제 목록)
        f = w.fields(KIA_ZS, title)
        self.assertEqual(f["name"], "Fotovoltická elektráreň Kia Slovakia s. r. o.")   # '(ďalej len „zákon EIA“)'가 아니다
        self.assertTrue(f["proposer"].startswith("Kia Slovakia s. r. o., Sv. Jána"))
        self.assertIn("sa nebude posudzovať", f["result"])
        rec = w.assess({"id": "skza:b", "url": "u", "title": title, "posted": None}, KIA_ZS)
        self.assertEqual((rec["company"], rec["docKind"], rec["tier"]), ("기아", "binding", "B"))
        self.assertIn("fotovoltick", w.line(rec).lower())
        self.assertIn("태양광", w.line(rec))

    def test_neighbour_mention_is_c(self):
        rec = w.assess({"id": "skza:c", "url": "u", "title": "Záväzné stanovisko zo zisťovacieho konania: CTPark Žilina", "posted": "2026-12-05"}, CTP)
        self.assertEqual((rec["company"], rec["matchedBy"], rec["tier"]), ("현대모비스", "본문 언급", "C"))
        self.assertIn("Mobis Slovakia", rec["quote"])
        self.assertIn("본문에만", w.line(rec))

    def test_non_beat_and_affiliates(self):
        self.assertIsNone(w.assess({"id": "skza:d", "url": "u", "title": "Informácia pre verejnosť: „Modrica“", "posted": "2026-12-03"}, MODRICA))
        self.assertIsNone(w.beat_of("Hyundai Transys Slovakia s.r.o."))            # 계열사는 출입처가 아니다
        self.assertIsNone(w.beat_of("POSCO International Slovakia"))               # 포스코인터내셔널은 포스코가 아니다
        self.assertEqual(w.beat_of("POSCO Slovakia s.r.o."), "포스코")
        self.assertIsNone(w.beat_of("Slovakia s.r.o., ulica Kiadová"))             # 낱말 일부('Kia')는 아니다


class RunTest(unittest.TestCase):
    def test_first_run_baseline_then_new(self):
        pdfs = {"2026_15.pdf": MODRICA, "2026_089285_008.pdf": "", "2026_1.pdf": EPP_TEXT}
        get, calls = fake(PAGE, pdfs)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None, pdf=pdf_of)
        c = doc["checks"][0]
        self.assertEqual((doc["status"], c["listed"], c["new"]), ("ok", 7, 7))
        # 첫 실행: 게시일 14일 안(12-03·11-25)만 PDF를 받는다 — 옛 공고는 받지 않는다(맨 뒤 2026_1.pdf는 칸 읽기 시험 한 번)
        self.assertEqual([u.rsplit("/", 1)[1] for u in calls[1:]], ["2026_15.pdf", "2026_089285_008.pdf", "2026_1.pdf"])
        self.assertEqual((c["read"], c["table"], c["proposer"], c["textless"]), (2, 1, 1, 1))   # 출입처 아닌 공고도 칸 읽기는 센다
        pb = doc["probe"]
        self.assertEqual((pb["status"], pb["table"], pb["company"], pb["matchedBy"], pb["pass"]), ("ok", True, "현대모비스", "신청인", True))
        self.assertEqual(pb["name"], "EPP (Výroba elektronických súčiastok)")
        self.assertEqual(doc["events"], [])
        base = {x["title"][:40]: x for x in doc["notices"]}
        # 기준선: 제목에 출입처 이름이 있는 옛 공고(기아 태양광)만 목록에 — 제목에 회사가 없는 EPP는 모른다
        self.assertEqual(len(doc["notices"]), 1)
        x = next(iter(base.values()))
        self.assertEqual((x["company"], x["baseline"], x["matchedBy"]), ("기아", True, "제목"))
        self.assertEqual(x["name"], "Fotovoltická elektráreň Kia Slovakia s. r. o.")   # 닫는 따옴표 없는 제목 — 끝까지
        self.assertEqual(len(doc["seen"]), 7)
        # 다음 실행: 새 공고 한 줄(현대모비스 변경 신고) → PDF 읽고 A 이벤트
        page2 = link(BASE + "2026_16.pdf", "Oznámenie o zmene navrhovanej činnosti: „EPP – rozšírenie výroby“, zverejnené dňa 7.12.2026 (PDF, 120 kB)") + PAGE
        get, calls = fake(page2, {"2026_16.pdf": EPP_TEXT})
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual([u.rsplit("/", 1)[1] for u in calls[1:]], ["2026_16.pdf"])   # 시험은 끝나 다시 안 받는다
        self.assertEqual(doc2["probe"], doc["probe"])
        self.assertEqual(len(doc2["events"]), 1)
        e = doc2["events"][0]
        self.assertEqual((e["tier"], e["company"], e["date"], e["country"]), ("A", "현대모비스", "2026-12-07", "슬로바키아"))
        self.assertIn("변경 신고 접수", e["kind"])
        self.assertIn("허가·착공·투자 확정 아님", e["text"])
        self.assertEqual(doc2["baselineAt"], doc["baselineAt"])
        # 셋째 실행: 같은 목록 → 새 PDF 없음, 이벤트 그대로
        get, calls = fake(page2)
        doc3 = w.run(NOW + dt.timedelta(days=2), doc2, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(doc3["events"]), 1)

    def test_first_run_recent_beat_item_is_new(self):
        page = link(BASE + "2026_17.pdf", "Informácia pre verejnosť: „EPP (Výroba elektronických súčiastok)“, zverejnené dňa 30.11.2026 (PDF, 122 kB)")
        get, _ = fake(page, {"2026_17.pdf": EPP_TEXT, "2026_1.pdf": EPP_TEXT})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual([(e["tier"], e["company"]) for e in doc["events"]], [("A", "현대모비스")])   # AGENTS.md 14일 예외

    def test_baseline_rows_get_title_name(self):
        prev = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": [], "events": [], "probe": {"status": "ok"},
                "notices": [{"id": "skza:k", "title": "Záväzné stanovisko zo zisťovacieho konania „Fotovoltická elektráreň Kia Slovakia s. r. o.",
                             "company": "기아", "baseline": True}]}
        get, _ = fake(link(BASE + "y.pdf", "Informácia pre verejnosť: „Y“, zverejnené dňa 1.1.2026 (PDF, 1 kB)"))
        doc = w.run(NOW, prev, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual(doc["notices"][0]["name"], "Fotovoltická elektráreň Kia Slovakia s. r. o.")

    def test_old_item_seen_late_is_list_only(self):
        prev = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": [], "notices": [], "events": [], "probe": {"status": "ok"}}
        page = link(BASE + "2026_1.pdf", "Informácia pre verejnosť: „EPP (Výroba elektronických súčiastok)“, zverejnené dňa 3.2.2026 (PDF, 122 kB)")
        get, _ = fake(page, {"2026_1.pdf": EPP_TEXT})
        doc = w.run(NOW, prev, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual(doc["events"], [])
        self.assertTrue(doc["notices"][0]["stale"])

    def test_pdf_failure_retries_then_title_only(self):
        prev = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": [], "notices": [], "events": [], "probe": {"status": "ok"}}
        page = link(BASE + "2026_18.pdf", "Záväzné stanovisko zo zisťovacieho konania „Fotovoltická elektráreň Kia Slovakia s. r. o.“, zverejnené dňa 5.12.2026 (PDF, 368 kB)")
        doc = prev
        for i in range(3):
            get, _ = fake(page, fail=("2026_18.pdf",))
            doc = w.run(NOW + dt.timedelta(days=i), doc, get=get, sleep=lambda s: None, pdf=pdf_of)
            if i < 2:
                self.assertEqual(doc["status"], "partial")
                self.assertEqual(doc["events"], [])
                self.assertEqual(list(doc["retry"].values()), [i + 1])
        self.assertEqual(doc["checks"][0]["unread"], 1)
        self.assertEqual([(e["company"], e["tier"]) for e in doc["events"]], [("기아", "B")])   # 세 번째엔 제목만으로
        self.assertIn("ConnectTimeout", doc["notices"][0]["unreadPdf"])

    def test_budget_defers(self):
        prev = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": [], "notices": [], "events": [], "probe": {"status": "ok"}}
        page = "".join(link(BASE + f"n{i}.pdf", f"Informácia pre verejnosť: „X{i}“, zverejnené dňa 5.12.2026 (PDF, 1 kB)") for i in range(6))
        get, calls = fake(page, {f"n{i}.pdf": MODRICA for i in range(6)})
        sleeps = []
        doc = w.run(NOW, prev, get=get, sleep=sleeps.append, pdf=pdf_of)
        self.assertEqual(len(calls), 1 + w.PDF_MAX)
        self.assertEqual(doc["checks"][0]["deferred"], 6 - w.PDF_MAX)
        self.assertEqual(len(doc["seen"]), w.PDF_MAX)          # 못 읽은 줄은 다음 실행에
        self.assertEqual(sleeps, [w.PAUSE] * (w.PDF_MAX - 1))

    def test_probe_retries_then_stops(self):
        prev = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": [], "notices": [], "events": []}
        doc = prev
        for i in range(4):
            get, calls = fake(link(BASE + "x.pdf", "Informácia pre verejnosť: „X“, zverejnené dňa 1.1.2026 (PDF, 1 kB)"), fail=("2026_1.pdf",))
            doc = w.run(NOW + dt.timedelta(days=i), doc, get=get, sleep=lambda s: None, pdf=pdf_of)
            fetched = [u for u in calls if u.endswith("2026_1.pdf")]
            self.assertEqual(len(fetched), 1 if i < w.PROBE_TRIES else 0)       # 세 번 실패하면 그만 받는다
            self.assertEqual(doc["probe"]["tries"], min(i + 1, w.PROBE_TRIES))
            self.assertEqual(doc["probe"]["status"], "ConnectTimeout")
        # 본문 글자가 없으면(스캔) 시험은 끝나되 통과가 아니다
        get, _ = fake(link(BASE + "x.pdf", "Informácia pre verejnosť: „X“, zverejnené dňa 1.1.2026 (PDF, 1 kB)"), {"2026_1.pdf": ""})
        doc = w.run(NOW, {"baselineAt": "2026-11-01T06:50:00+09:00"}, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual((doc["probe"]["status"], doc["probe"]["chars"], doc["probe"]["pass"]), ("ok", 0, False))

    def test_list_failure_keeps_previous(self):
        prev = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": ["skza:1"], "notices": [{"id": "skza:1", "company": "기아"}], "probe": {"status": "ok"},
                "events": [{"id": "skza:1", "detectedAt": "2026-12-01T06:50:00+09:00"}]}
        for page, err in ((R(status=403), "HTTP 403"), ("<html>점검 중</html>", "목록 0줄")):
            get, _ = fake(page)
            doc = w.run(NOW, prev, get=get, sleep=lambda s: None, pdf=pdf_of)
            self.assertEqual(doc["status"], "failed")
            self.assertIn(err, doc["checks"][0]["error"])
            self.assertEqual(doc["notices"], prev["notices"])
            self.assertEqual(doc["events"], prev["events"])
            self.assertEqual(doc["baselineAt"], prev["baselineAt"])
        get, _ = fake(PAGE, fail=(w.SK_LIST,))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual((doc["status"], doc["checks"][0]["error"]), ("failed", "ConnectTimeout"))
        self.assertNotIn("baselineAt", doc)      # 실패한 실행으로 기준선을 잡지 않는다


if __name__ == "__main__":
    unittest.main()
