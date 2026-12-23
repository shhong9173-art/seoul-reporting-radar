"""유럽 공장 환경영향평가(슬로바키아 질리나 지방청 EIA 게시 목록, 12-07 탐침 실제 목록 꼴·PDF 표 꼴): 목록 줄 나누기(날짜 없는 줄·
'dňa' 빠진 줄·쿠키 PDF), 표 칸 먼저(문단에 남은 앞 공고 이름에 속지 않음), 결정문 신청인 문장, 본문 언급 C, 첫 실행 기준선과 14일 예외,
45일 넘은 공고, PDF 실패 재시도, 목록 실패는 0이 아니라 미확인(이전 결과 유지)."""
import datetime as dt
import re
import sys
import unittest
from unittest import mock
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


# 12-07 체코 IS EIA 목록·상세 꼴(브라우저로 본 실제 HTML 그대로 줄인 것)
def cz_row(code, name, authority, last, state, cat="II/34"):
    return (f'<tr>\n\t<td style="font-weight: bold;">{code}</td>\n\t<td colspan="6" style="width: 100%; white-space: normal;">\n'
            f'<div style="display: flex; flex-direction: column; gap: 0.2em;">\n<a href="/eiasea/detail/EIA_{code}?lang=en" target="_blank" >{name}</a>\n</div>\n</td>\n'
            f'<td style="text-align: right;">\n</td>\n</tr>\n<tr>\n<td></td>\n<td><i>Competent authority:</i></td>\n<td>{authority}</td>\n'
            f'<td><div style="width: 20px;"></div></td>\n<td style="text-align: right;"><i>Categorization:</i></td>\n<td style="font-weight: bold;">\n\t{cat}\n</td>\n'
            f'<td style="width: 100%; text-align: right;"><i>Last change:</i></td>\n<td style="text-align: right;">{last}</td>\n</tr>\n<tr>\n<td></td>\n'
            f'<td style="text-align: right;"><i>State of the project:</i></td>\n<td style="font-weight: bold;">{state}</td>\n</tr>\n'
            f'<tr>\n<td colspan="8"><hr class="list-div" style="" /></td>\n</tr>\n')


def cz_page(*rows):
    return "<table>Records found: 23041 Page 1/2305\n" + "".join(rows) + "</table>"


def cz_detail(code, name, developer, cin, places, authority, state, docs=()):
    loc = "".join(f"<tr><td>Moravskoslezský kraj</td><td>Frýdek-Místek</td><td>{x}</td><td>{x}</td></tr>" for x in places)
    rows = "".join(f'<tr>\n<td class="label">{label}:</td>\n<td class="value"><a class="entity_field" href="/eiasea/download/RUlB{i}/{f}" target="_blank">{f}</a>'
                   f" ({size}) - {when}</td>\n</tr>\n" for i, (label, f, size, when) in enumerate(docs))
    return (f'<table><tr>\n<td class="label">Code of the project:</td>\n<td class="value">{code}</td>\n</tr>\n'
            f'<tr>\n<td class="label">Name of the project:</td>\n<td class="value" style="font-weight: bold;">{name}</td>\n</tr>\n'
            f'<tr>\n<td class="label">State of the project:</td>\n<td class="value" style="font-weight: bold;">{state}</td>\n</tr>\n'
            f'<tr>\n<td class="label">Categorization:</td>\n<td class="value">II/34</td>\n</tr>\n'
            f'<tr>\n<td class="label">Location:</td>\n<td class="value">\n<table class="umisteni"><tr><th>Kraj</th><th>Okres</th><th>Obec</th><th>Katastr</th></tr>{loc}</table>\n</td>\n</tr>\n'
            f'<tr>\n<td class="label">Competent authority:</td>\n<td class="value">{authority}</td>\n</tr>\n'
            f'<tr>\n<td class="label">Developer:</td>\n<td class="value">{developer}</td>\n</tr>\n'
            f'<tr>\n<td class="label">CIN of the developer:</td>\n<td class="value"><a href="http://wwwinfo.mfcr.cz/cgi-bin/ares/darv_bas.cgi?ico={cin}&xml=2" '
            f'target="_blank" title="Výpis dat z registrů ARES">{cin}</a></td>\n</tr>\n'
            f'<tr>\n<td colspan="2" style="font-weight: bold; text-align: center; background-color: #B2D83F;">NOTIFICATION</td>\n</tr>\n{rows}</table>')


CZ_OTHER = cz_page(cz_row("MSK2492", "Výroba chemických přípravků Frenštát pod Radhoštěm", "Krajský úřad Moravskoslezského kraje", "03.12.2026 12:24", "Notification"))
CZ_OTHER_DETAIL = cz_detail("MSK2492", "Výroba chemických přípravků Frenštát pod Radhoštěm", "RESTART Natural Plus s.r.o., Vlčnov 105, 742 31 Starý Jičín",
                            "25820168", ["Frenštát pod Radhoštěm"], "Krajský úřad Moravskoslezského kraje", "Notification",
                            [("Notification text", "MSK2492_oznameni.zip", "4514 kB", "03.12.2026 12:24:27")])


# 12-07 헝가리 정부 기관 문서고(kormanyhivatalok.hu/dokumentumtar?combine=Hankook) 결과 카드 꼴(실제 HTML을 줄인 것)
def hu_card(mid, title, posted, summary, category, pdf="/system/files/dokumentum/fejer/2026-11/fe_ktf_12115_2_2026_honlap_taj_alairt.pdf",
            label="Tájékoztatás", size="1.12 MB", source="Fejér Megyei Kormányhivatal, Főosztályok"):
    y, m, d = posted.split("-")
    return (f'<div class="card">\n<div class="class-header" id="heading0">\n<h5 class="mb-0">\n<button class="btn btn-link" data-toggle="collapse" '
            f'data-target="#c{mid}" aria-expanded="false" aria-controls="collapseOne">\n{title} - <b>Közzététel ideje:</b> {y}.{m}.{d}.\n<i class="bi"></i>\n</button>\n</h5>\n</div>\n'
            f'<div id="c{mid}" class="collapse"><div class="card-body">\n<div class="views-field views-field-created"><span class="field-content"><b>Közzététel ideje:</b> {y}.{m}.{d}.</span></div>'
            f'<div class="views-field views-field-field-tajekoztato"><span class="views-label views-label-field-tajekoztato">Tájékoztató</span><span class="field-content"><p>{summary}</p></span></div>'
            f'<div class="views-field views-field-field-dokumentum"><span class="field-content">\n<table><tbody>\n<tr class="odd">\n<td>\n'
            f'<span class="file file--mime-application-pdf file--application-pdf"> <a href="{pdf}" type="application/pdf" title="x.pdf">{label}</a></span>\n</td>\n'
            f'<td>{size}</td>\n</tr>\n</tbody></table>\n</span></div>'
            f'<div class="views-field views-field-nothing-1"><span class="views-label views-label-nothing-1">Dokumentum metaadatai: </span><details class="field-content">'
            f'<p><br><b>Dokumentum forrása: </b>{source} </p>\n<p><b>Kategória, típus: </b>{category} </p>\n'
            f'<p><b>Rendszeren belüli azonosító: </b>{mid} </p>\n<p><b>Rendszeren belüli link: </b><a target="_blank" href="/medianezet/{mid}">/medianezet/{mid}</a> </p>'
            f'</details></div>\n</div>\n</div>\n</div>')


def hu_page(*cards, more=False):
    return ('<main><p>1 – 10 / 31 megjelenítése</p>' + "".join(cards)
            + ('<nav class="pager"><h4 id="pagination-heading" class="sr-only">Oldalszámozás</h4><a href="?combine=Hankook&amp;kozzeteve=All&amp;page=1">2</a></nav>'
               if more else '<nav class="pager"><h4 id="pagination-heading" class="sr-only">Oldalszámozás</h4></nav>') + "</main>")


HU_FIRE_OLD = hu_card("133987", "30407/7063-3/2025. sz. Hirdetmény || Hankook Tire Magyarország Kft., Rácalmás, Hankook tér 1. szám alatti ingatlanán létesítendő "
                      "31-es számú épület védelmére tervezett beépített tűzoltó berendezés létesítési engedélyezési eljárása", "2025-09-30",
                      "Hirdetmény tűzvédelmi engedélyezési eljárásról", "Hirdetmény - tűzvédelmi", pdf="/system/files/dokumentum/fejer/2025-09/30407_7063_2_2025.alt-hirdetmeny.pdf",
                      label="Hirdetmény", size="350 KB")


# 다른 테스트의 기본 헝가리 결과: 출입처 법인·공장 주소가 없는 카드 하나(정상 조회, 기록 없음)
HU_NOISE = hu_card("150000", "Hirdetmény || Hankook-ház Kft. irodaépület", "2026-12-03", "Hirdetmény", "Hirdetmény - építésügyi")


# 12-08 멕시코 관보: 다른 테스트의 기본은 출입처 줄 없는 한 호(이번 주 번호 — 첫 추정에 걸림)
MX_EMPTY = "AÑO XXIV Publicación No. DGIRA/0050/26\nCiudad de México, a 02 de diciembre de 2026\nAVISO A PROMOVENTES\n"


def fake(pages, pdfs=None, fail=(), cz=None, czd=None, hu=None, mx=None, hu_volta=None):
    calls = []
    cz = {1: CZ_OTHER} if cz is None else cz
    czd = {"MSK2492": CZ_OTHER_DETAIL} if czd is None else czd
    hu = {0: hu_page(HU_NOISE)} if hu is None else hu
    mx = {NOW.isocalendar()[1]: MX_EMPTY} if mx is None else mx

    def get(url, headers=None, timeout=None):
        calls.append(url)
        if any(f in url for f in fail):
            raise type("ConnectTimeout", (Exception,), {})("x")
        if url.startswith(w.MX_HOST):
            n = int(url.rsplit("gaceta_", 1)[1].split("-", 1)[0])
            got = mx.get(n)
            return R(status=404) if got is None else got if isinstance(got, R) else R(content=got.encode("utf-8"))
        if url == w.SK_LIST:
            return pages if isinstance(pages, R) else R(text=pages)
        if url.startswith(w.CZ_SITE + "/eiasea/view/"):
            got = cz.get(int(url.split("?p=", 1)[1].split("&", 1)[0]), "")
            return got if isinstance(got, R) else R(text=got)
        if url.startswith(w.HU_SITE + "/dokumentumtar"):
            q = url.split("combine=", 1)[1].split("&", 1)[0]
            got = (hu if q == "Hankook" else (hu_volta or {})).get(int(url.rsplit("page=", 1)[1]), "")
            return got if isinstance(got, R) else R(text=got)
        if url.startswith(w.CZ_SITE + "/eiasea/detail/"):
            got = czd.get(url.split("EIA_", 1)[1].split("?", 1)[0])
            if isinstance(got, BaseException):
                raise got
            return R(status=404) if got is None else got if isinstance(got, R) else R(text=got)
        return R(content=(pdfs or {}).get(url.rsplit("/", 1)[1], "").encode("utf-8"))
    return get, calls


def sk_calls(calls):
    return [u for u in calls if "minv.sk" in u]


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
        self.assertEqual([u.rsplit("/", 1)[1] for u in sk_calls(calls)[1:]], ["2026_15.pdf", "2026_089285_008.pdf", "2026_1.pdf"])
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
        self.assertEqual([u.rsplit("/", 1)[1] for u in sk_calls(calls)[1:]], ["2026_16.pdf"])   # 시험은 끝나 다시 안 받는다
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
        self.assertEqual(len(sk_calls(calls)), 1)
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
        self.assertEqual(len(sk_calls(calls)), 1 + w.PDF_MAX)
        self.assertEqual(doc["checks"][0]["deferred"], 6 - w.PDF_MAX)
        self.assertEqual(len(doc["seen"]), w.PDF_MAX)          # 못 읽은 줄은 다음 실행에
        self.assertEqual(sleeps[:w.PDF_MAX - 1], [w.PAUSE] * (w.PDF_MAX - 1))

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
            self.assertEqual((doc["status"], doc["checks"][0]["status"], doc["checks"][1]["status"]), ("partial", "failed", "ok"))   # 체코는 따로
            self.assertIn(err, doc["checks"][0]["error"])
            self.assertEqual(doc["notices"], prev["notices"])
            self.assertEqual(doc["events"], prev["events"])
            self.assertEqual(doc["baselineAt"], prev["baselineAt"])
        get, _ = fake(PAGE, fail=(w.SK_LIST, w.CZ_SITE, w.HU_SITE, w.MX_HOST))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual((doc["status"], doc["checks"][0]["error"], doc["checks"][1]["error"]), ("failed", "ConnectTimeout", "ConnectTimeout"))
        self.assertNotIn("baselineAt", doc)      # 실패한 실행으로 기준선을 잡지 않는다
        self.assertNotIn("czBaselineAt", doc)
        self.assertNotIn("huBaselineAt", doc)



HMMC = "Hyundai Motor Manufacturing Czech s.r.o., Průmyslová zóna Nošovice 7, 739 51 Nošovice"


class CzechTest(unittest.TestCase):
    PREV = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": [], "notices": [], "events": [], "probe": {"status": "ok"}}

    def page(self):
        return cz_page(cz_row("MSK2510", "Rozšíření svařovny – výrobní závod Nošovice", "Krajský úřad Moravskoslezského kraje", "07.12.2026 09:12", "Notification"),
                       cz_row("JHC1261", "BYTOVÉ DOMY - 4D U Vávrovských rybníků", "Krajský úřad Jihočeského kraje", "04.12.2026 14:05", "Screening and scoping procedure"),
                       cz_row("ULK1410", "Sklad pneumatik Žatec", "Krajský úřad Ústeckého kraje", "04.12.2026 10:05", "Is not subject to further environmental impact assessment"))

    def details(self):
        return {"MSK2510": cz_detail("MSK2510", "Rozšíření svařovny – výrobní závod Nošovice", HMMC, "27773035", ["Nošovice", "Nižní Lhoty"],
                                     "Krajský úřad Moravskoslezského kraje", "Notification",
                                     [("Notification text", "MSK2510_oznameni.zip", "9120 kB", "07.12.2026 09:12:40"),
                                      ("Notification information", "MSK2510_infOznam.pdf", "120 kB", "07.12.2026 09:12:41")]),
                "JHC1261": cz_detail("JHC1261", "BYTOVÉ DOMY - 4D U Vávrovských rybníků", "Město Tábor, Žižkovo nám. 2, Tábor", "00253014", ["Tábor"],
                                     "Krajský úřad Jihočeského kraje", "Screening and scoping procedure"),
                "ULK1410": cz_detail("ULK1410", "Sklad pneumatik Žatec", "NEXEN TIRE EUROPE s.r.o., Průmyslová 2032, 438 01 Žatec", "24171549", ["Žatec"],
                                     "Krajský úřad Ústeckého kraje", "Is not subject to further environmental impact assessment",
                                     [("Conclusions", "ULK1410_zjistovaci.pdf", "300 kB", "04.12.2026 10:05:02")])}

    def test_rows_and_detail(self):
        rows = w.czech_rows(self.page())
        self.assertEqual([(x["code"], x["lastChange"], x["state"]) for x in rows],
                         [("MSK2510", "2026-12-07T09:12", "Notification"), ("JHC1261", "2026-12-04T14:05", "Screening and scoping procedure"),
                          ("ULK1410", "2026-12-04T10:05", "Is not subject to further environmental impact assessment")])
        self.assertEqual(rows[0]["authority"], "Krajský úřad Moravskoslezského kraje")
        self.assertEqual(rows[1]["name"], "BYTOVÉ DOMY - 4D U Vávrovských rybníků")
        d = w.czech_detail(self.details()["MSK2510"])
        self.assertEqual((d["developer"], d["cin"], d["places"], d["state"]), (HMMC, "27773035", ["Nošovice", "Nižní Lhoty"], "Notification"))
        self.assertEqual([(x["label"], x["file"], x["at"]) for x in d["docs"]],
                         [("Notification text", "MSK2510_oznameni.zip", "2026-12-07T09:12"), ("Notification information", "MSK2510_infOznam.pdf", "2026-12-07T09:12")])

    def test_run_beats_and_kinds(self):
        get, calls = fake(PAGE, cz={1: self.page()}, czd=self.details())
        doc = w.run(NOW, self.PREV, get=get, sleep=lambda s: None, pdf=pdf_of)
        z = doc["checks"][1]
        self.assertEqual((z["status"], z["pages"], z["listed"], z["new"], z["read"], z["beat"]), ("ok", 1, 3, 3, 3, 2))
        ev = {e["company"]: e for e in doc["events"] if e["id"].startswith("czeia:")}
        self.assertEqual(set(ev), {"현대차", "넥센타이어"})
        h = ev["현대차"]
        self.assertEqual((h["tier"], h["country"], h["date"], h["notice"], h["id"]), ("A", "체코", "2026-12-07", "czeia:MSK2510", "czeia:MSK2510:2026-12-07T09:12"))
        self.assertIn("사업 신고서(Oznámení) 공개", h["kind"])
        self.assertIn("신청인(Developer) Hyundai Motor Manufacturing Czech", h["text"])
        self.assertIn("장소 Nošovice, Nižní Lhoty", h["text"])
        self.assertIn("새 문서 Notification text MSK2510_oznameni.zip(2026-12-07 09:12)", h["text"])
        self.assertIn("허가·착공·투자 확정 아님", h["text"])
        self.assertEqual((ev["넥센타이어"]["tier"], ev["넥센타이어"]["kind"]), ("B", "체코 공장 환경영향평가 전면 평가 안 함(선별 결론)"))
        n = {x["id"]: x for x in doc["notices"]}
        self.assertEqual((n["czeia:MSK2510"]["cin"], n["czeia:MSK2510"]["matchedBy"]), ("27773035", "신청인"))
        self.assertNotIn("czeia:JHC1261", n)
        # 다음 실행: 같은 목록 → 1쪽이 모두 본 변경이라 상세를 안 읽고 2쪽도 안 연다
        get, calls = fake(PAGE, cz={1: self.page()}, czd=self.details())
        doc2 = w.run(NOW + dt.timedelta(hours=24), doc, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual([u for u in calls if "cenia" in u], [w.CZ_LIST.format(p=1)])
        self.assertEqual(len([e for e in doc2["events"] if e["id"].startswith("czeia:")]), 2)
        # 같은 사업의 새 단계(선별 결론) → 새 이벤트(B), 기록은 하나
        later = cz_page(cz_row("MSK2510", "Rozšíření svařovny – výrobní závod Nošovice", "Krajský úřad Moravskoslezského kraje", "21.12.2026 11:00", "Is not subject to further environmental impact assessment"))
        det = {"MSK2510": cz_detail("MSK2510", "Rozšíření svařovny – výrobní závod Nošovice", HMMC, "27773035", ["Nošovice"], "Krajský úřad Moravskoslezského kraje",
                                    "Is not subject to further environmental impact assessment", [("Conclusions", "MSK2510_zjistovaci.pdf", "500 kB", "21.12.2026 11:00:10")])}
        get, _ = fake(PAGE, cz={1: later}, czd=det)
        doc3 = w.run(NOW + dt.timedelta(days=14), doc2, get=get, sleep=lambda s: None, pdf=pdf_of)
        hm = sorted(e["id"] for e in doc3["events"] if e.get("notice") == "czeia:MSK2510")
        self.assertEqual(hm, ["czeia:MSK2510:2026-12-07T09:12", "czeia:MSK2510:2026-12-21T11:00"])
        self.assertEqual(len([x for x in doc3["notices"] if x["id"] == "czeia:MSK2510"]), 1)
        self.assertEqual(next(x for x in doc3["notices"] if x["id"] == "czeia:MSK2510")["firstSeen"], doc["generatedAt"])

    def test_deferred_changes_are_read_next_run_even_when_page_one_is_all_seen_12_07(self):
        # 12-07 push: 1쪽이 모두 본 변경이라 1쪽에서 멈춰 앞 실행이 넘긴 20건(2~4쪽)을 다시 못 봤다 — 넘긴 변경은 따로 적어 그 줄을 찾을 때까지 읽는다
        row = lambda code, last: cz_row(code, f"Projekt {code}", "Krajský úřad Jihočeského kraje", last, "Notification")  # noqa: E731
        pages = {1: cz_page(row("JHC1", "07.12.2026 09:00"), row("JHC2", "07.12.2026 08:00")),
                 2: cz_page(row("JHC3", "06.12.2026 09:00"), row("JHC4", "06.12.2026 08:00"))}
        det = {c: cz_detail(c, f"Projekt {c}", "Obec X, Náměstí 1", "00000001", ["X"], "Krajský úřad Jihočeského kraje", "Notification") for c in ("JHC1", "JHC2", "JHC3", "JHC4")}
        with mock.patch.object(w, "CZ_DETAIL_MAX", 2):
            get, calls = fake(PAGE, cz=pages, czd=det)
            first = w.run(NOW, self.PREV, get=get, sleep=lambda s: None, pdf=pdf_of)
            z = first["checks"][1]
            self.assertEqual((z["listed"], z["read"], z["deferred"], z["pending"]), (4, 2, 2, 2))
            self.assertEqual(sorted(first["czPending"]), ["JHC3", "JHC4"])
            get, calls = fake(PAGE, cz=pages, czd=det)
            second = w.run(NOW + dt.timedelta(hours=24), first, get=get, sleep=lambda s: None, pdf=pdf_of)
        cz_calls = [u for u in calls if "cenia" in u]
        self.assertIn(w.CZ_LIST.format(p=2), cz_calls)                      # 1쪽이 모두 본 변경이어도 넘긴 변경을 찾아 2쪽까지
        self.assertEqual(sorted(u.split("EIA_")[1].split("?")[0] for u in cz_calls if "/detail/" in u), ["JHC3", "JHC4"])
        self.assertEqual((second["checks"][1]["read"], second["czPending"]), (2, {}))
        # 넘긴 목록이 없던 옛 저장본: 한 번은 끝 쪽까지 읽어 잃은 변경을 되찾는다
        old = {k: v for k, v in first.items() if k != "czPending"}
        old["czSeen"] = {"JHC1": "2026-12-07T09:00", "JHC2": "2026-12-07T08:00"}
        get, calls = fake(PAGE, cz=pages, czd=det)
        third = w.run(NOW + dt.timedelta(hours=24), old, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertTrue(third["checks"][1].get("catchUp"))
        self.assertEqual(sorted(u.split("EIA_")[1].split("?")[0] for u in calls if "/detail/" in u), ["JHC3", "JHC4"])

    def test_two_failed_details_in_a_row_stop_this_run_and_keep_the_rest_12_07(self):
        # 12-07 되찾기 실행: 10건 읽은 뒤 10건이 잇달아 실패 — 두 번 잇달아 실패하면 그 실행은 더 묻지 않는다
        row = lambda code, last: cz_row(code, f"Projekt {code}", "Krajský úřad Jihočeského kraje", last, "Notification")  # noqa: E731
        page = cz_page(*[row(f"JHC{i}", f"07.12.2026 0{i}:00") for i in range(1, 6)])
        det = {"JHC1": cz_detail("JHC1", "Projekt JHC1", "Obec X", "00000001", ["X"], "Krajský úřad Jihočeského kraje", "Notification"),
               "JHC2": R(status=503), "JHC3": R(status=503), "JHC4": cz_detail("JHC4", "Projekt JHC4", "Obec X", "00000001", ["X"], "K", "Notification")}
        get, calls = fake(PAGE, cz={1: page}, czd=det)
        doc = w.run(NOW, self.PREV, get=get, sleep=lambda s: None, pdf=pdf_of)
        z = doc["checks"][1]
        asked = sorted(u.split("EIA_")[1].split("?")[0] for u in calls if "/detail/" in u)
        self.assertEqual(len(asked), 3)                                     # 1건 읽고 2건 잇달아 실패 → 나머지 2건은 안 묻는다
        self.assertEqual((z["read"], z["errors"], z["deferred"], z["pending"], z["errorSample"], z["stoppedAfterFails"]), (1, 2, 2, 4, "HTTP 503", True))

    def test_detail_failure_cause_is_readable_and_next_detail_waits_12_23(self):
        # 12-22·12-23 실행: 까닭이 'HTTPSConnectionPool(host=…): Max r'에서 잘렸다 — 안의 원인 이름을 적고, 실패 뒤 다음 상세는 더 쉬고 묻는다
        import requests
        import urllib3
        boom = requests.exceptions.ConnectionError(urllib3.exceptions.MaxRetryError(
            None, "https://portal.cenia.cz/x", reason=urllib3.exceptions.ReadTimeoutError(None, "https://portal.cenia.cz/x", "Read timed out.")))
        row = lambda code, last: cz_row(code, f"Projekt {code}", "Krajský úřad Jihočeského kraje", last, "Notification")  # noqa: E731
        page = cz_page(*[row(f"JHC{i}", f"07.12.2026 0{i}:00") for i in range(1, 4)])
        det = {"JHC1": boom, "JHC2": cz_detail("JHC2", "Projekt JHC2", "Obec X", "00000001", ["X"], "K", "Notification"),
               "JHC3": cz_detail("JHC3", "Projekt JHC3", "Obec X", "00000001", ["X"], "K", "Notification")}
        get, _ = fake(PAGE, cz={1: page}, czd=det)
        waits = []
        doc = w.run(NOW, self.PREV, get=get, sleep=waits.append, pdf=pdf_of)
        z = doc["checks"][1]
        self.assertEqual((z["read"], z["errors"], z["errorSample"]), (2, 1, "ConnectionError(ReadTimeoutError)"))
        self.assertIn(w.CZ_FAIL_WAIT, waits)                                # 실패 바로 뒤 상세는 더 쉬고 묻는다
        self.assertEqual(waits.count(w.CZ_FAIL_WAIT), 1)                    # 성공하면 다시 보통 간격
        self.assertEqual(w.cz_why(RuntimeError("HTTP 503")), "HTTP 503")

    def test_paging_detail_failure_stale_and_affiliates(self):
        p1 = cz_page(*[cz_row(f"STC{i}", f"Projekt {i}", "Krajský úřad Středočeského kraje", "06.12.2026 10:00", "Notification") for i in range(10)])
        p2 = cz_page(cz_row("MSK2400", "Logistické centrum Nošovice", "Krajský úřad Moravskoslezského kraje", "05.11.2026 08:00", "Notification"),
                     cz_row("MSK2401", "Hala Mošnov", "Krajský úřad Moravskoslezského kraje", "05.12.2026 08:00", "Notification"))
        det = {f"STC{i}": cz_detail(f"STC{i}", f"Projekt {i}", "Obec X", "1", ["X"], "Krajský úřad Středočeského kraje", "Notification") for i in range(10)}
        det["MSK2400"] = cz_detail("MSK2400", "Logistické centrum Nošovice", "Hyundai Glovis Czech Republic s.r.o., Nošovice", "2", ["Nošovice"],
                                   "Krajský úřad Moravskoslezského kraje", "Notification")   # 계열사 — 출입처 아님
        det["MSK2401"] = R(status=500)
        get, calls = fake(PAGE, cz={1: p1, 2: p2}, czd=det)
        doc = w.run(NOW, self.PREV, get=get, sleep=lambda s: None, pdf=pdf_of)
        z = doc["checks"][1]
        self.assertEqual((z["pages"], z["listed"], z["new"], z["read"], z["errors"], z["beat"], z["status"]), (2, 12, 12, 11, 1, 0, "partial"))
        self.assertIn("MSK2401", [u.split("EIA_")[1].split("?")[0] for u in calls if "/detail/" in u][:2])   # 출입처 마을·지역 줄을 먼저 읽는다
        self.assertNotIn("MSK2401", doc["czSeen"])        # 못 읽은 상세는 다음 실행에 다시
        self.assertEqual(doc["czSeen"]["MSK2400"], "2026-11-05T08:00")
        # 14일 넘게 지난 변경이 처음 보인 출입처 사업 → 목록에만
        old = cz_page(cz_row("MSK2399", "Lakovna Nošovice", "Krajský úřad Moravskoslezského kraje", "05.11.2026 08:00", "Notification"))
        get, _ = fake(PAGE, cz={1: old}, czd={"MSK2399": cz_detail("MSK2399", "Lakovna Nošovice", HMMC, "27773035", ["Nošovice"], "Krajský úřad Moravskoslezského kraje", "Notification")})
        doc = w.run(NOW, self.PREV, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual([e for e in doc["events"] if e["id"].startswith("czeia:")], [])
        self.assertTrue(next(x for x in doc["notices"] if x["id"] == "czeia:MSK2399")["stale"])

    def test_czech_language_page_and_other_date_formats(self):
        # 12-07 첫 실행: GitHub 실행기 목록 10줄에서 변경 시각을 하나도 못 읽었다 — 체코어 화면(칸 이름·단계·링크 ?lang=cs)·다른 시각 꼴도 받는다
        self.assertEqual([w.cz_when(x) for x in ("04.12.2026 14:05", "4.12.2026 9:05", "2026-12-04 14:05", "12/4/26 2:05 PM", "12/4/2026, 2:05:33 AM", "Dec 4, 2026",
                                                  "Mon Dec 07 09:13:13 CET 2026", "Fri Jul 03 14:00:01 CEST 2026")],
                         ["2026-12-04T14:05", "2026-12-04T09:05", "2026-12-04T14:05", "2026-12-04T14:05", "2026-12-04T02:05", None,
                          "2026-12-07T09:13", "2026-07-03T14:00"])   # 12-07 둘째 실행 진단: 실행기 꼴은 Java 기본 날짜 글자
        cs = (cz_row("MSK2510", "Rozšíření svařovny – výrobní závod Nošovice", "Krajský úřad Moravskoslezského kraje", "07.12.2026 09:12", "Oznámení")
              .replace("Competent authority:", "Příslušný úřad:").replace("Categorization:", "Zařazení:").replace("Last change:", "Změněno:")
              .replace("State of the project:", "Stav:").replace("?lang=en", "?lang=cs"))
        odd = cz_row("JHC1261", "BYTOVÉ DOMY", "Krajský úřad Jihočeského kraje", "Dec 4, 2026 2:05 PM", "Screening and scoping procedure")
        rows = w.czech_rows(cz_page(cs, odd))
        self.assertEqual([(x["code"], x["authority"], x["state"], x["lastChange"]) for x in rows],
                         [("MSK2510", "Krajský úřad Moravskoslezského kraje", "Oznámení", "2026-12-07T09:12"), ("JHC1261", "Krajský úřad Jihočeského kraje",
                                                                                                         "Screening and scoping procedure", None)])
        det_cs = (cz_detail("MSK2510", "Rozšíření svařovny – výrobní závod Nošovice", HMMC, "27773035", ["Nošovice"], "Krajský úřad Moravskoslezského kraje", "Oznámení",
                            [("Text oznámení záměru", "MSK2510_oznameni.zip", "9120 kB", "07.12.2026 09:12:40")])
                  .replace("Name of the project:", "Název záměru:").replace("State of the project:", "Stav:").replace("Categorization:", "Zařazení:")
                  .replace("Location:", "Umístění:").replace("Competent authority:", "Příslušný úřad:").replace("Developer:", "Oznamovatel:")
                  .replace("CIN of the developer:", "IČO oznamovatele:"))
        det_odd = cz_detail("JHC1261", "BYTOVÉ DOMY", "Město Tábor", "1", ["Tábor"], "Krajský úřad Jihočeského kraje", "Screening and scoping procedure")
        det_odd = det_odd.replace("</table>", '<tr>\n<td class="label">Date and time of last modifications:</td>\n<td class="value">04.12.2026 14:05</td>\n</tr>\n</table>', 1)
        get, _ = fake(PAGE, cz={1: cz_page(cs, odd)}, czd={"MSK2510": det_cs, "JHC1261": det_odd})
        doc = w.run(NOW, self.PREV, get=get, sleep=lambda s: None, pdf=pdf_of)
        z = doc["checks"][1]
        self.assertEqual((z["listed"], z["dated"], z["new"], z["read"], z["beat"]), (2, 1, 2, 2, 1))
        self.assertNotIn("dateSample", z)                     # 하나라도 읽으면 진단 글자는 안 남긴다
        [e] = [e for e in doc["events"] if e["id"].startswith("czeia:")]
        self.assertEqual((e["company"], e["tier"], e["kind"]), ("현대차", "A", "체코 공장 환경영향평가 사업 신고서(Oznámení) 공개"))
        n = next(x for x in doc["notices"] if x["id"] == "czeia:MSK2510")
        self.assertEqual((n["developer"], n["places"], n["docs"][0]["at"]), (HMMC, ["Nošovice"], "2026-12-07T09:12"))
        self.assertEqual(doc["czSeen"]["JHC1261"], "raw:Dec 4, 2026 2:05 PM")   # 시각을 못 읽은 줄은 원문 글자로 변경을 가린다
        # 모든 줄의 시각을 못 읽으면 진단 글자(날짜 꼴)를 남긴다 — 상세의 마지막 수정 시각으로 이벤트 날짜를 채운다
        odd2 = cz_row("MSK2511", "Lakovna Nošovice", "Krajský úřad Moravskoslezského kraje", "Dec 6, 2026 1:00 PM", "Notification")
        det2 = cz_detail("MSK2511", "Lakovna Nošovice", HMMC, "27773035", ["Nošovice"], "Krajský úřad Moravskoslezského kraje", "Notification").replace(
            "</table>", '<tr>\n<td class="label">Date and time of last modifications:</td>\n<td class="value">06.12.2026 13:00</td>\n</tr>\n</table>', 1)
        get, _ = fake(PAGE, cz={1: cz_page(odd2)}, czd={"MSK2511": det2})
        doc = w.run(NOW, self.PREV, get=get, sleep=lambda s: None, pdf=pdf_of)
        z = doc["checks"][1]
        self.assertEqual((z["dated"], z["dateSample"]), (0, "Dec 6, 2026 1:00 PM"))
        [e] = [e for e in doc["events"] if e["id"].startswith("czeia:")]
        self.assertEqual((e["id"], e["date"]), ("czeia:MSK2511:2026-12-06T13:00", "2026-12-06"))

    def test_raw_keys_from_the_first_run_are_migrated(self):
        # 12-07 둘째 실행은 시각을 원문 글자로 적었다 — 시각 꼴을 읽게 된 뒤 같은 변경을 다시 읽지 않는다
        prev = {**self.PREV, "czBaselineAt": "2026-12-07T17:13:00+09:00", "czSeen": {"MSK2492": "raw:Thu Dec 03 12:24:00 CET 2026"}}
        page = cz_page(cz_row("MSK2492", "Výroba chemických přípravků Frenštát pod Radhoštěm", "Krajský úřad Moravskoslezského kraje", "Thu Dec 03 12:24:00 CET 2026", "Notification"))
        get, calls = fake(PAGE, cz={1: page})
        doc = w.run(NOW, prev, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual((doc["checks"][1]["new"], doc["checks"][1]["dated"]), (0, 1))
        self.assertEqual([u for u in calls if "/detail/" in u], [])
        self.assertEqual(doc["czSeen"]["MSK2492"], "2026-12-03T12:24")

    def test_budget(self):
        p1 = cz_page(*[cz_row(f"STC{i}", f"Projekt {i}", "Krajský úřad Středočeského kraje", "06.12.2026 10:00", "Notification") for i in range(10)])
        p2 = cz_page(*[cz_row(f"PLK{i}", f"Projekt {i}", "Krajský úřad Plzeňského kraje", "06.12.2026 09:00", "Notification") for i in range(10)])
        p3 = cz_page(*[cz_row(f"HKK{i}", f"Projekt {i}", "Krajský úřad Královéhradeckého kraje", "05.12.2026 09:00", "Notification") for i in range(10)])
        det = {c: cz_detail(c, "P", "Obec X", "1", ["X"], "K", "Notification") for c in [f"{a}{i}" for a in ("STC", "PLK", "HKK") for i in range(10)]}
        get, calls = fake(PAGE, cz={1: p1, 2: p2, 3: p3}, czd=det)
        doc = w.run(NOW, self.PREV, get=get, sleep=lambda s: None, pdf=pdf_of)
        z = doc["checks"][1]
        self.assertEqual((z["pages"], z["listed"], z["read"], z["deferred"]), (3, 30, w.CZ_DETAIL_MAX, 30 - w.CZ_DETAIL_MAX))
        self.assertTrue(all(u.split("EIA_")[1].startswith("PLK") for u in [u for u in calls if "/detail/" in u][:10]))   # 플젠(두산스코다파워) 지역 먼저
        self.assertEqual(len(doc["czSeen"]), w.CZ_DETAIL_MAX)



class HungaryTest(unittest.TestCase):
    PREV = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": [], "notices": [], "events": [], "probe": {"status": "ok"}}
    AIR = hu_card("207590", "FE/KTF/12115/2026.sz.Hankook Tire Magyarország Kft. által kérelmezett Rácalmás Hankook tér 1.sz.053/9 hrsz.telephely helyhez kötött "
                  "légszennyező pontforrások működtetési engedélyezési eljárása", "2026-11-30",
                  "FE/KTF/12115/2026.sz.Hankook Tire Magyarország Gyártó Kft.által benyújtott kérelem alapján Rácalmás Hankook tér 1. sz. 053/9 hrsz telephelyén lévő "
                  "nem egységes környezethasználati engedély köteles helyhez kötött légszennyező pontforrások működtetési engedélyezés tárgyában eljárás indult.",
                  "Hirdetmény - környezetvédelmi, Hirdetmény - környezetvédelmi, természetvédelmi, hulladékgazdálkodási")
    TBR = hu_card("190001", "FE/TIV/00119-3/2026. sz. Hirdetmény || 2459 Rácalmás, Hankook tér 1., hrsz.: 053/9 alatti ingatlanán a 4. ütem keretében építendő 30. számú "
                  "TBR épület tervezett beépített tűzoltó berendezéssel – gázzal oltó rendszerrel - kapcsolatos engedélyezési eljárás", "2026-12-02",
                  "Hirdetmény", "Hirdetmény - tűzvédelmi", label="Hirdetmény", size="364.27 KB")
    BROCHURE = hu_card("205000", "Lakossági tájékoztató kiadvány Rácalmás 2026", "2026-12-01", "Lakossági tájékoztató kiadvány", "Tájékoztató")
    OTHER = hu_card("150000", "Hirdetmény || Hankook-ház Kft. irodaépület", "2026-12-03", "Hirdetmény", "Hirdetmény - építésügyi")

    def test_stored_notice_is_rekinded_when_rules_change_12_07(self):
        # 12-07: 11-26 현장 점검 보고가 #1507 전 규칙의 '환경 공고'로 저장돼 남았다 — 다음 실행이 새 규칙으로 다시 매긴다(사건 글자도)
        title = ("FE/KTF/11783-4/2026. iktsz., Hankook Tire Magyarország Kft., Rácalmás, Hankook tér 1. 053/9 hrsz-ú ing-on FE/KTF/11202-14/2025. iktsz. "
                 "egységes környezethasználati engedély alá tartozó tevékenység 2026.11.25-i helyszíni ellenőrzéséről készült jelentés.")
        page = hu_page(hu_card("209464", title, "2026-11-26", "Helyszíni ellenőrzésről készült jelentés.", "Hirdetmény - környezetvédelmi, Jelentések"))
        get, _ = fake(PAGE, hu={0: page})
        prev = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": [], "probe": {"status": "ok"}, "huBaselineAt": "2026-12-07T07:00:00+09:00",
                "notices": [{"id": "huk:209464", "media": "209464", "title": title, "posted": "2026-11-26", "country": "헝가리", "company": "한국타이어",
                             "kindKo": "환경 공고", "tier": "B", "firstSeen": "2026-12-07T07:00:00+09:00"}],
                "events": [{"id": "huk:209464", "kind": "헝가리 공장 환경 공고", "tier": "B", "company": "한국타이어", "country": "헝가리", "date": "2026-11-26",
                            "detectedAt": "2026-12-07T07:00:00+09:00", "url": "https://kormanyhivatalok.hu/medianezet/209464", "text": "옛 글자"}]}
        doc = w.run(NOW, prev, get=get, sleep=lambda s: None, pdf=pdf_of)
        n = {x["id"]: x for x in doc["notices"]}["huk:209464"]
        self.assertEqual((n["kindKo"], n["tier"]), ("환경 현장 점검 보고(당국 점검)", "B"))
        ev = {e["id"]: e for e in doc["events"]}["huk:209464"]
        self.assertEqual(ev["kind"], "헝가리 공장 환경 현장 점검 보고(당국 점검)")
        self.assertNotEqual(ev["text"], "옛 글자")
        self.assertEqual(ev["detectedAt"], "2026-12-07T07:00:00+09:00")          # 처음 본 때는 그대로
        self.assertEqual(doc["checks"][2]["rekinded"], 1)

    def test_category_repeat_folded_12_12(self):
        # 12-07 운영: 분류 칸이 'Hirdetmény - környezetvédelmi, Hirdetmény - környezetvédelmi, természetvédelmi, …'로 앞말을 되풀이했다
        self.assertEqual(w.hu_category("Hirdetmény - környezetvédelmi, Hirdetmény - környezetvédelmi, természetvédelmi, hulladékgazdálkodási"),
                         "Hirdetmény - környezetvédelmi, természetvédelmi, hulladékgazdálkodási")
        self.assertEqual(w.hu_category("Hirdetmény - környezetvédelmi, Jelentések"), "Hirdetmény - környezetvédelmi, Jelentések")
        self.assertEqual(w.hu_category("Hirdetmény - tűzvédelmi, Hirdetmény - tűzvédelmi"), "Hirdetmény - tűzvédelmi")
        self.assertEqual(w.hu_category(None), "")
        line = w.hu_line(w.hu_cards(hu_page(self.AIR))[0])
        self.assertIn("분류 Hirdetmény - környezetvédelmi, természetvédelmi, hulladékgazdálkodási", line)
        self.assertEqual(line.count("Hirdetmény - környezetvédelmi"), 1)
        # 저장된 옛 공고의 분류 칸도 다음 실행에서 접힌다(레이더 화면은 저장 칸을 그대로 보인다)
        raw = "Hirdetmény - környezetvédelmi, Hirdetmény - környezetvédelmi, természetvédelmi, hulladékgazdálkodási"
        get, _ = fake(PAGE, hu={0: hu_page(self.AIR)})
        prev = {"baselineAt": "2026-11-01T06:50:00+09:00", "seen": [], "probe": {"status": "ok"}, "huBaselineAt": "2026-12-07T07:00:00+09:00",
                "notices": [{"id": "huk:207590", "media": "207590", "title": "x", "posted": "2026-11-30", "country": "헝가리", "company": "한국타이어",
                             "kindKo": "환경 허가 절차 시작(대기 배출·통합 환경 허가 등)", "tier": "A", "category": raw,
                             "firstSeen": "2026-12-07T07:00:00+09:00"}], "events": []}
        doc = w.run(NOW, prev, get=get, sleep=lambda s: None, pdf=pdf_of)
        n = {x["id"]: x for x in doc["notices"]}["huk:207590"]
        self.assertEqual(n["category"], "Hirdetmény - környezetvédelmi, természetvédelmi, hulladékgazdálkodási")

    def test_button_with_extra_class_12_17(self):
        # 12-15부터 결과 단추 class가 'btn btn-link collapsed' — 이 꼴도 읽는다
        card = hu_card("300001", "FE/KTF/1/2026. Hankook Tire Magyarország Kft. levegőtisztaság-védelmi engedélyezési eljárása", "2026-12-10",
                       "Tájékoztatás eljárás indulásáról", "Hirdetmény")
        page = hu_page(card.replace('class="btn btn-link"', 'class="btn btn-link collapsed"'))
        [c] = w.hu_cards(page)
        self.assertEqual((c["id"], c["posted"]), ("huk:300001", "2026-12-10"))
        self.assertIn("Hankook Tire", c["title"])
        self.assertEqual(len(c["docs"]), 1)

    def test_cards_and_kinds(self):
        cards = w.hu_cards(hu_page(self.AIR, HU_FIRE_OLD))
        self.assertEqual([c["id"] for c in cards], ["huk:207590", "huk:133987"])
        a = cards[0]
        self.assertTrue(a["title"].startswith("FE/KTF/12115/2026.sz.Hankook Tire") and a["title"].endswith("működtetési engedélyezési eljárása"))
        self.assertEqual((a["posted"], a["source"]), ("2026-11-30", "Fejér Megyei Kormányhivatal, Főosztályok"))
        self.assertIn("eljárás indult", a["summary"])
        self.assertEqual(a["docs"], [{"label": "Tájékoztatás", "url": "https://kormanyhivatalok.hu/system/files/dokumentum/fejer/2026-11/fe_ktf_12115_2_2026_honlap_taj_alairt.pdf", "size": "1.12 MB"}])
        self.assertEqual(w.hu_kind(a), ("환경 허가 절차 시작(대기 배출·통합 환경 허가 등)", "A"))
        self.assertEqual(w.hu_kind(w.hu_cards(hu_page(self.TBR))[0]), ("증설 단계 건물 소방 설비 허가", "B"))
        self.assertEqual(w.hu_kind(cards[1]), ("소방 설비 허가", "C"))
        self.assertEqual(w.hu_kind(w.hu_cards(hu_page(self.BROCHURE))[0]), ("기타 공고·안내", "C"))
        self.assertEqual(w.hu_kind({"title": "FE/KTF/11202-14/2025 határozat egységes környezethasználati engedély", "summary": ""}), ("환경 허가 결정", "B"))
        # 12-07 첫 실행: 현장 점검 보고서
        self.assertEqual(w.hu_kind({"title": "FE/KTF/11783-4/2026. iktsz., Hankook Tire Magyarország Kft., Rácalmás, Hankook tér 1. 053/9 hrsz-ú ing-on FE/KTF/11202-14/2025. "
                                             "iktsz. egységes környezethasználati engedély alá tartozó tevékenység 2026.11.25-i helyszíni ellenőrzéséről készült jelentés.",
                                    "summary": None, "category": "Hirdetmény - környezetvédelmi, Jelentések"}), ("환경 현장 점검 보고(당국 점검)", "B"))

    def test_nature_permit_is_not_emission_start_12_13(self):
        # 12-13: 2024-07-02 공장 안 제비 둥지 제거 허가가 '환경 허가 절차 시작(대기 배출…)' A로 떴다
        nest = {"title": "FE/KTF/10466-2/2024. iktsz., a Hankook Tire Magyarország Gyártó és Kereskedelmi Kft. kérelmére a Rácalmás, Hankook tér 1. szám alatti gyárban lévő "
                         "fecskefészkek eltávolításának engedélyezése tárgyában tájékoztatás.", "summary": None,
                "category": "Hirdetmény - környezetvédelmi, Hirdetmény - környezetvédelmi, természetvédelmi, hulladékgazdálkodási"}
        self.assertEqual(w.hu_kind(nest), ("자연 보호 허가(둥지 제거·벌목 등 — 공장 증설·배출과 별개)", "C"))
        # 분류 칸에만 'természetvédelmi'가 있는 대기 배출 공고는 그대로
        air = {"title": "FE/KTF/7638/2026. ügysz., a Hankook Tire Magyarország Gyártó Kft. kérelmére a Rácalmás, Hankook tér 1., 053/9 hrsz-ú tph-en tervezett helyhez kötött "
                        "légszennyező pontforrások levegőtisztaság-védelmi létesítési engedélye / tájékoztatás.", "summary": None, "category": nest["category"]}
        self.assertEqual(w.hu_kind(air), ("환경 허가 절차 시작(대기 배출·통합 환경 허가 등)", "A"))

    def test_volta_tatabanya_notice_is_solus_12_20(self):
        # 12-20 기자 명시 출입처 솔루스첨단소재 — 헝가리 타타반야 전지박 공장 법인(Volta Energy Solutions Hungary Kft.) 공고를 'Volta Energy'로 찾는다.
        # 원천은 이미 기준선이 있어 게시 14일 안 공고만 새 항목, 옛 공고는 목록에만. 검색 낱말만 비슷한 문서(법인 이름 없음)는 뺀다.
        ves = hu_card("301001", "KE/KTF/04512-3/2026. iktsz., a Volta Energy Solutions Hungary Kft. kérelmére a Tatabánya, Ipari Park 0123/45 hrsz-ú "
                                "telephelyen tervezett helyhez kötött légszennyező pontforrások létesítési engedélyezési eljárása", "2026-12-01",
                      "A Volta Energy Solutions Hungary Kft. kérelmére eljárás indult.", "Hirdetmény - környezetvédelmi")
        old = hu_card("301002", "KE/KTF/01111-2/2025. iktsz., Volta Energy Solutions Hungary Kft. Tatabánya telephely egységes környezethasználati engedély "
                                "módosítása tárgyában határozat", "2025-06-10", None, "Hirdetmény - környezetvédelmi")
        other = hu_card("301003", "Hirdetmény || Volta Energy Kereskedelmi Bt. irodaépület", "2026-12-02", "Hirdetmény", "Hirdetmény - építésügyi")
        prev = dict(self.PREV, huBaselineAt="2026-12-05T06:50:00+09:00")
        get, calls = fake(PAGE, hu={0: hu_page(HU_NOISE)}, hu_volta={0: hu_page(ves, old, other)})
        doc = w.run(NOW, prev, get=get, sleep=lambda s: None, pdf=pdf_of)
        h = doc["checks"][2]
        self.assertEqual((h["status"], h["listed"], h["new"], h["beat"]), ("ok", 4, 2, 2))
        ev = {e["id"]: e for e in doc["events"] if e["id"].startswith("huk:")}
        self.assertEqual(sorted(ev), ["huk:301001"])                           # 옛 공고(2025-06)는 목록에만
        self.assertEqual((ev["huk:301001"]["company"], ev["huk:301001"]["tier"]), ("솔루스첨단소재", "A"))
        notices = {n["id"]: n for n in doc["notices"] if str(n.get("id", "")).startswith("huk:")}
        self.assertTrue(notices["huk:301002"].get("stale"))
        self.assertNotIn("huk:301003", notices)                                 # 법인 이름 없는 'Volta Energy' 문서는 뺀다
        # 같은 공고가 두 검색에 다 나오면 한 번만(앞 검색의 회사로)
        get, _ = fake(PAGE, hu={0: hu_page(self.AIR)}, hu_volta={0: hu_page(self.AIR, ves)})
        h2 = w.run(NOW, prev, get=get, sleep=lambda s: None, pdf=pdf_of)["checks"][2]
        self.assertEqual(h2["listed"], 2)

    def test_run_baseline_new_and_paging(self):
        get, calls = fake(PAGE, hu={0: hu_page(self.AIR, HU_FIRE_OLD, more=True), 1: hu_page(self.TBR, self.BROCHURE, self.OTHER)})
        doc = w.run(NOW, self.PREV, get=get, sleep=lambda s: None, pdf=pdf_of)
        h = doc["checks"][2]
        self.assertEqual((h["status"], h["pages"], h["listed"], h["new"], h["beat"]), ("ok", 2, 5, 3, 3))   # 'Hankook-ház'·주민 안내 책자는 출입처 법인·공장 주소가 없어 뺀다
        self.assertEqual(len([u for u in calls if "dokumentumtar" in u and "Hankook" in u]), 2)   # 다음 쪽 링크가 없으면 멈춤
        self.assertEqual(len([u for u in calls if "dokumentumtar" in u and "Volta" in u]), 1)     # 12-20 솔루스첨단소재 검색 — 결과 없는 첫 쪽에서 멈춤
        ev = {e["id"]: e for e in doc["events"] if e["id"].startswith("huk:")}
        self.assertEqual(sorted(ev), ["huk:190001", "huk:207590"])          # 첫 실행이라도 게시 14일 안은 새 항목, 2025-09 소방은 기준선
        a = ev["huk:207590"]
        self.assertEqual((a["tier"], a["company"], a["country"], a["date"]), ("A", "한국타이어", "헝가리", "2026-11-30"))
        self.assertIn("헝가리 Fejér Megyei Kormányhivatal, Főosztályok 환경 허가 절차 시작", a["text"])
        self.assertIn("légszennyező pontforrás", a["text"])
        self.assertIn("대기 배출 시설(점오염원)", a["text"])
        self.assertIn("가동·투자 확정 아님", a["text"])
        self.assertTrue(a["url"].endswith("fe_ktf_12115_2_2026_honlap_taj_alairt.pdf"))
        self.assertEqual(ev["huk:190001"]["tier"], "B")
        self.assertIn("4. ütem=단계(증설 공정)", ev["huk:190001"]["text"])
        n = {x["id"]: x for x in doc["notices"]}
        self.assertTrue(n["huk:133987"]["baseline"])
        self.assertNotIn("huk:150000", n)
        # 다음 실행: 같은 결과 → 새 이벤트 없음, 새 카드 하나 → 이벤트
        newer = hu_card("208000", "FE/KTF/12500-2/2026. Hankook Tire Magyarország Kft. egységes környezethasználati engedély módosítása — eljárás indult",
                        "2026-12-07", "Hankook Tire Magyarország Kft. kérelmére eljárás indult", "Hirdetmény - környezetvédelmi")
        get, _ = fake(PAGE, hu={0: hu_page(newer, self.AIR, HU_FIRE_OLD, more=True), 1: hu_page(self.TBR, self.BROCHURE, self.OTHER)})
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual(sorted(e["id"] for e in doc2["events"] if e["id"].startswith("huk:")), ["huk:190001", "huk:207590", "huk:208000"])
        self.assertEqual(doc2["huBaselineAt"], doc["huBaselineAt"])
        # 기준선 뒤 처음 보인 옛 공고(게시 14일 넘음) — 목록에만
        old = hu_card("120000", "Hankook Tire Magyarország Kft. vízjogi létesítési engedély", "2026-06-01", "Hankook Tire", "Hirdetmény - vízügyi")
        get, _ = fake(PAGE, hu={0: hu_page(old)})
        doc3 = w.run(NOW + dt.timedelta(days=2), doc2, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertTrue(next(x for x in doc3["notices"] if x["id"] == "huk:120000")["stale"])
        self.assertNotIn("huk:120000", [e["id"] for e in doc3["events"]])

    def test_expansion_screening_is_a_12_13(self):
        # 2024-07-25 문서고 67065: 공장 4단계 증설 사전 검토가 '환경 공고' B였다
        x = {"title": "FE/KTF/10990/2024. Hankook Tire Magyarország Kft. rácalmási gumiabroncsgyár bővítése IV. ütem előzetes vizsgálati eljárás",
             "summary": "FE/KTF/10990/2024. Hankook Tire Magyarország Kft. rácalmási gumiabroncsgyár bővítése IV. ütem előzetes vizsgálati eljárás a dokumentáció",
             "category": "Hirdetmény - környezetvédelmi, Tájékoztatók"}
        self.assertEqual(w.hu_kind(x), ("공장 증설 환경영향 사전 검토(선별) — 증설 계획 공개", "A"))
        # 노동자 숙소 증설 선별은 B
        y = {"title": "FE/KTF/10814-4/2024. iktsz., a Hankook Tire Magyarország Kft. Dunaújváros, Neumann János u. 3. szám alatti, 3324/21 hrsz.-ú munkásszállója III. ütemű bővítésének előzetes vizsgálata tárgyában indult közigazgatási hatósági eljárásban tájékoztatás.",
             "summary": None, "category": "Hirdetmény - környezetvédelmi"}
        self.assertEqual(w.hu_kind(y), ("노동자 숙소 증설 환경영향 사전 검토(선별)", "B"))
        # 증설 낱말 없는 사전 검토는 그대로
        z = {"title": "Hankook Tire Magyarország Kft. előzetes vizsgálat dokumentáció", "summary": "", "category": "Hirdetmény - környezetvédelmi"}
        self.assertEqual(w.hu_kind(z), ("환경 공고", "B"))

    def test_failure_keeps_previous(self):
        prev = {**self.PREV, "huBaselineAt": "2026-12-01T07:00:00+09:00", "notices": [{"id": "huk:1", "company": "한국타이어", "country": "헝가리"}],
                "events": [{"id": "huk:1", "detectedAt": "2026-12-01T07:00:00+09:00"}]}
        get, _ = fake(PAGE, hu={0: R(status=403)})
        doc = w.run(NOW, prev, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual((doc["status"], doc["checks"][2]["status"], doc["checks"][2]["error"]), ("partial", "failed", "HTTP 403"))
        self.assertIn({"id": "huk:1", "company": "한국타이어", "country": "헝가리"}, doc["notices"])
        self.assertIn("huk:1", [e["id"] for e in doc["events"]])


MX59 = """AÑO XXIV Publicación No. DGIRA/0059/26 SEMARNAT/DGIRA
Ciudad de México, a 03 de diciembre de 2026
1) PROYECTOS INGRESADOS AL PEIA EN LA DGIRA, DEL 26 DE NOVIEMBRE AL 02 DE DICIEMBRE DE 2026 (INCLUYE EXTEMPORÁNEOS).
1 AGUASCALIENTES AGUASCALIENTES 01AG2026UD014 GOBIERNO DEL ESTADO DE
AGUASCALIENTES
MANIFESTACION DE IMPACTO AMBIENTAL MIA.-REGIONAL 23-NOV-26
2 TAMAULIPAS ALTAMIRA 28TM2026I0031 POSCO MEXICO S.A. DE C.V.
AMPLIACION DE LINEA DE GALVANIZADO MIA.-PARTICULAR 30-NOV-26
ELEMENTOS QUE INTEGRAN EL PROYECTO: NUEVA LINEA CGL
2) RESOLUTIVOS EMITIDOS
3 NUEVO LEON PESQUERIA 19NL2026I0007 PROVEEDORA DEL NORTE S.A. DE C.V. NAVE INDUSTRIAL PARA SUMINISTRO A KIA MEXICO MIA.-PARTICULAR AUTORIZADO
"""
MX57 = """Ciudad de México, a 19 de noviembre de 2026
1) PROYECTOS INGRESADOS AL PEIA EN LA DGIRA
1 NUEVO LEON PESQUERIA 19NL2026I0001 KIA MEXICO S.A. DE C.V. AMPLIACION DE PLANTA MIA.-PARTICULAR 10-NOV-26
"""
MX60 = """Ciudad de México, a 10 de diciembre de 2026
2) RESOLUTIVOS EMITIDOS
1 COAHUILA RAMOS ARIZPE 05CO2026I0099 HYUNDAI MOBIS MEXICO S. DE R.L. DE C.V. PLANTA DE MODULOS MIA.-PARTICULAR AUTORIZADO
"""


class Mexico(unittest.TestCase):
    """12-08 멕시코 환경부 환경영향평가 주간 관보 — 신청인 칸 출입처 멕시코 법인: 신청 접수 A·결정 B, 사업 설명 언급 C."""
    def test_rows_promovente_and_sections(self):
        rows = {r[0]: r for r in w.mx_rows(MX59)}
        self.assertEqual(rows["28TM2026I0031"][2], "POSCO MEXICO S.A. DE C.V.")
        self.assertEqual(rows["01AG2026UD014"][2], "GOBIERNO DEL ESTADO DE")             # 다음 줄 POSCO가 앞 줄 신청인에 섞이지 않는다
        self.assertEqual(rows["19NL2026I0007"][2], "PROVEEDORA DEL NORTE S.A. DE C.V.")  # KIA는 사업 설명에만
        self.assertTrue(rows["19NL2026I0007"][1].startswith("RESOLUTIVOS"))
        self.assertEqual((w.mx_beat(rows["28TM2026I0031"][2]), w.mx_beat(rows["19NL2026I0007"][2]), w.mx_beat(rows["19NL2026I0007"][3])), ("포스코", None, "기아"))
        self.assertEqual(w.mx_date(MX59), "2026-12-03")
        self.assertEqual(w.mx_beat("POSCO INTERNATIONAL MEXICO S.A. DE C.V."), None)       # 계열사
        # 12-08: DKSM은 동국씨엠 분기보고서의 '기타특수관계자'(동국제강·동국씨엠 법인 아님), 효성은 중공업만, 금호는 석유화학/타이어 구분
        self.assertEqual([w.mx_beat(s) for s in ("DONGKUK STEEL MEXICO S.A. DE C.V.", "HYOSUNG TNC MEXICO S.A. DE C.V.", "KUMHO PETROCHEMICAL MEXICO", "KUMHO TIRE MEXICO")],
                         [None, None, "금호석유화학", "금호타이어"])

    def test_first_run_finds_last_number_reads_recent_then_continues(self):
        get, calls = fake(PAGE, mx={57: MX57, 58: MX_EMPTY, 59: MX59})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None, pdf=pdf_of)
        m = next(c for c in doc["checks"] if c["source"] == w.MX_LABEL)
        self.assertEqual((m["status"], m["last"], m["read"], doc["mx"]["last"]), ("ok", 59, 3, 59))
        # 호마다 게재일·사업 열쇠 줄 수(알림 호 58은 0줄이 정상) — 출입처 줄 0일 때도 줄을 읽었는지 보인다
        self.assertEqual([(i["n"], i["date"], i["rows"]) for i in m["issues"]], [(57, "2026-11-19", 1), (58, "2026-12-02", 0), (59, "2026-12-03", 3)])
        self.assertEqual(m["rows"], 4)
        mxn = {x["id"]: x for x in doc["notices"] if x["id"].startswith("mx:")}
        self.assertEqual({k: (v["tier"], v.get("baseline", False)) for k, v in mxn.items()},
                         {"mx:28TM2026I0031:26-59": ("A", False), "mx:19NL2026I0007:26-59": ("C", False), "mx:19NL2026I0001:26-57": ("A", True)})
        ev = [e for e in doc["events"] if e["id"].startswith("mx:")]
        self.assertEqual([(e["id"], e["tier"], e["company"], e["kind"]) for e in ev if e["tier"] != "C"],
                         [("mx:28TM2026I0031:26-59", "A", "포스코", "멕시코 공장 연방 환경영향평가 신청 접수")])   # 11-19 호(14일 밖)는 기준선
        self.assertIn("신청인 줄 「POSCO MEXICO S.A. DE C.V.」", ev[0]["text"])
        # 다음 실행: 60호(결정) 읽고 61호 404에서 멈춘다 — 59호는 다시 받지 않는다
        get2, calls2 = fake(PAGE, mx={57: MX57, 58: MX_EMPTY, 59: MX59, 60: MX60})
        doc2 = w.run(NOW + dt.timedelta(days=7), doc, get=get2, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual([u.rsplit("_", 1)[1] for u in calls2 if "Gacetas" in u], ["0060-26.pdf", "0061-26.pdf"])
        new = [e for e in doc2["events"] if e["id"].startswith("mx:") and e["detectedAt"] == doc2["generatedAt"]]
        self.assertEqual([(e["id"], e["tier"], e["company"]) for e in new], [("mx:05CO2026I0099:26-60", "B", "현대모비스")])
        self.assertEqual(doc2["mx"]["last"], 60)

    def test_no_header_date_uses_section_span_end_12_19(self):
        # 12-19 운영: 관보 62/26호 머리 날짜를 못 읽어 기아 결정 줄이 '날짜 미기재'로만 — 절 제목의 기간 끝을 따로 적는다(게재일 아님)
        today = dt.date(2026, 12, 19)
        self.assertEqual(w.mx_span_end("RESOLUTIVOS EMITIDOS EN LAS OFICINAS DE REPRESENTACIÓN DE LA SEMARNAT, DEL 10 AL 16 DE DICIEMBRE DE", 2026, today), "2026-12-16")
        self.assertEqual(w.mx_span_end("PROYECTOS INGRESADOS AL PEIA EN LA DGIRA, DEL 26 DE NOVIEMBRE AL 02 DE DICIEMBRE DE 2026 (INCLUYE", 2026, today), "2026-12-02")
        self.assertEqual(w.mx_span_end("RESOLUTIVOS EMITIDOS, DEL 25 AL 31 DE DICIEMBRE DE", 2027, dt.date(2027, 1, 8)), "2026-12-31")   # 해가 잘린 연말 기간
        self.assertIsNone(w.mx_span_end("RESOLUTIVOS EMITIDOS", 2026, today))
        get, _ = fake(PAGE, mx={57: MX57, 58: MX_EMPTY, 59: MX59})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None, pdf=pdf_of)
        mx62 = ("AÑO XXIV Publicación No. DGIRA/0060/26 SEMARNAT/DGIRA\n"
                "2) RESOLUTIVOS EMITIDOS EN LAS OFICINAS DE REPRESENTACIÓN DE LA SEMARNAT, DEL 10 AL 16 DE DICIEMBRE DE\n"
                "25 NUEVO LEÓN PESQUERÍA 19NL2024ED049 KIA MÉXICO, S. A. DE C. V. KIA SOLAR PANEL MIA PARTICULAR 25/OCT/24 02/DIC/26 25 AÑOS -\n")
        get2, _ = fake(PAGE, mx={57: MX57, 58: MX_EMPTY, 59: MX59, 60: mx62})
        doc2 = w.run(NOW + dt.timedelta(days=10), doc, get=get2, sleep=lambda s: None, pdf=pdf_of)   # 12-18 실행
        e = next(e for e in doc2["events"] if e["id"] == "mx:19NL2024ED049:26-60")
        self.assertEqual((e["tier"], e["company"], e["date"]), ("B", "기아", None))
        self.assertIn("관보 60/26호(게재일 미기재 — 절에 적힌 기간 끝 2026-12-16)", e["text"])
        self.assertEqual(next(x for x in doc2["notices"] if x["id"] == e["id"])["spanEnd"], "2026-12-16")

    def test_stored_row_without_date_gets_span_end_backfilled_12_19(self):
        # 12-19 운영: #2165 전에 저장된 기아 62/26호 줄은 다시 읽지 않는 호라 '게재일 미기재'만 남았다
        get, _ = fake(PAGE, mx={57: MX57, 58: MX_EMPTY, 59: MX59})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None, pdf=pdf_of)
        mx62 = ("AÑO XXIV Publicación No. DGIRA/0060/26 SEMARNAT/DGIRA\n"
                "2) RESOLUTIVOS EMITIDOS EN LAS OFICINAS DE REPRESENTACIÓN DE LA SEMARNAT, DEL 10 AL 16 DE DICIEMBRE DE\n"
                "25 NUEVO LEÓN PESQUERÍA 19NL2024ED049 KIA MÉXICO, S. A. DE C. V. KIA SOLAR PANEL MIA PARTICULAR 25/OCT/24 02/DIC/26 25 AÑOS -\n")
        get2, _ = fake(PAGE, mx={57: MX57, 58: MX_EMPTY, 59: MX59, 60: mx62})
        doc2 = w.run(NOW + dt.timedelta(days=10), doc, get=get2, sleep=lambda s: None, pdf=pdf_of)
        rid = "mx:19NL2024ED049:26-60"
        old = next(x for x in doc2["notices"] if x["id"] == rid)          # 예전 저장 모양으로 되돌림
        old.pop("spanEnd")
        ev = next(e for e in doc2["events"] if e["id"] == rid)
        ev["text"] = ev["text"].replace("호(게재일 미기재 — 절에 적힌 기간 끝 2026-12-16)", "호(날짜 미기재)")
        for _ in range(2):                                                # 다음 실행들(새 호 없음) — 여러 번 돌아도 같은 결과
            doc2 = w.run(NOW + dt.timedelta(days=11), doc2, get=get2, sleep=lambda s: None, pdf=pdf_of)
            self.assertEqual(next(x for x in doc2["notices"] if x["id"] == rid)["spanEnd"], "2026-12-16")
            text = next(e for e in doc2["events"] if e["id"] == rid)["text"]
            self.assertIn("관보 60/26호(게재일 미기재 — 절에 적힌 기간 끝 2026-12-16)", text)
            self.assertNotIn("날짜 미기재)", text)

    def test_new_year_reads_last_december_issue_then_starts_at_one(self):
        """해가 바뀐 첫 실행: 지난해 남은 호(61)를 먼저 읽고, 404가 나면 올해 1호부터."""
        calls = []
        pages = {(2026, 61): MX60.replace("10 de diciembre de 2026", "31 de diciembre de 2026"), (2027, 1): MX57.replace("19 de noviembre de 2026", "07 de enero de 2027")}
        def get(url, **kw):
            calls.append(url)
            if url.startswith(w.MX_HOST):
                m = re.search(r"archivos(\d{4})/gaceta_(\d{4})-", url)
                body = pages.get((int(m.group(1)), int(m.group(2))))
                return R(content=body.encode()) if body else R(status=404)
            return fake(PAGE)[0](url, **kw)
        prev = {"mx": {"year": 2026, "last": 60}, "notices": [], "events": []}
        doc = w.run(dt.datetime(2027, 1, 8, 7, 0, tzinfo=NOW.tzinfo), prev, get=get, sleep=lambda s: None, pdf=pdf_of)
        self.assertEqual([u.rsplit("/", 2)[1:] for u in calls if "Gacetas" in u],
                         [["archivos2026", "gaceta_0061-26.pdf"], ["archivos2026", "gaceta_0062-26.pdf"], ["archivos2027", "gaceta_0001-27.pdf"]])
        self.assertEqual(doc["mx"], {"year": 2027, "last": 1})
        self.assertEqual(sorted(x["id"] for x in doc["notices"] if x["id"].startswith("mx:")), ["mx:05CO2026I0099:26-61", "mx:19NL2026I0001:27-1"])

    def test_failures_are_not_zero(self):
        get, _ = fake(PAGE, mx={})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None, pdf=pdf_of)
        m = next(c for c in doc["checks"] if c["source"] == w.MX_LABEL)
        self.assertEqual((m["status"], m["error"], doc.get("mx", {}).get("last")), ("failed", "올해 관보 번호를 못 찾음", None))
        get2, _ = fake(PAGE, mx={50: R(status=503)})
        prev = {"mx": {"year": 2026, "last": 49}, "notices": [], "events": []}
        doc2 = w.run(NOW, prev, get=get2, sleep=lambda s: None, pdf=pdf_of)
        m2 = next(c for c in doc2["checks"] if c["source"] == w.MX_LABEL)
        self.assertEqual((m2["status"], m2["error"], doc2["mx"]["last"]), ("failed", "HTTP 503", 49))


if __name__ == "__main__":
    unittest.main()
