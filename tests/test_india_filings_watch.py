"""인도 상장 법인 공시: 11-03 탐침 142~143 실제 NSE 공시 RSS 항목 모양(회사·PDF 주소·'… |SUBJECT: …'·IST 게시 시각)으로
현대차 인도법인만 고르기, 등급(A 설비·인수 / B 이사회 결과 / C 녹취록), 첫 실행 기준선, 새 공시 이벤트와 PDF 첫머리, RSS 밀려남 표시, 조회 실패."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import india_filings_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 3, 22, 10, tzinfo=KST)


def item(company, fname, desc, subject, when):
    return (f"<item><title>{company}</title><link>https://nsearchives.nseindia.com/corporate/{fname}</link>"
            f"<description>{desc} |SUBJECT: {subject}</description><pubDate>{when}</pubDate></item>")


def rss(*items):
    return ('<rss xmlns:atom="http://www.w3.org/2005/Atom" version="2.0"><channel><title>NSE News - Latest Announcements</title>'
            + "".join(items) + "</channel></rss>").encode()


AMANTA = item("Amanta Healthcare Limited", "AMANTA_03112026172706_Outcome_of_Board_Meeting.pdf",
              "Amanta Healthcare Limited has submitted to the Exchange, the financial results for the period ended September 30, 2026.",
              "Outcome of Board Meeting", "03-Nov-2026 17:30:45")
HMIL_TRANSCRIPT = item("Hyundai Motor India Limited", "HMILNSE_03112026164225_Transcript28102026.pdf",
                       "Hyundai Motor India Limited has informed the Exchange about Transcript",
                       "Analysts/Institutional Investor Meet/Con. Call Updates", "03-Nov-2026 16:43:09")
HMIL_BOARD = item("Hyundai Motor India Limited", "HMILNSE_04112026150000_Outcome.pdf",
                  "Hyundai Motor India Limited has informed the Exchange regarding Board meeting held on November 04, 2026.",
                  "Outcome of Board Meeting", "04-Nov-2026 15:00:10")
HMIL_CAPEX = item("Hyundai Motor India Limited", "HMILNSE_04112026160000_Capacity.pdf",
                  "Hyundai Motor India Limited has informed the Exchange regarding capacity expansion at Talegaon plant.",
                  "Updates", "04-Nov-2026 16:00:00")


class R:
    def __init__(self, status=200, content=b"", ctype="application/xml"):
        self.status_code, self.content, self.headers = status, content, {"content-type": ctype}


def fake(feed, fail_first=False, fail=False):
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append(url)
        if fail or (fail_first and len([c for c in calls if c == w.RSS]) == 1 and url == w.RSS):
            raise type("ConnectionError", (Exception,), {})("x")
        if url == w.RSS:
            return R(200, feed)
        return R(200, b"%PDF " + url.encode(), "application/pdf")
    return get, calls


class Parse(unittest.TestCase):
    def test_items_tiers_and_beat_rule(self):
        rows = w.items_of(rss(AMANTA, HMIL_TRANSCRIPT))
        self.assertEqual([(r["company"], r["subject"], r["published"]) for r in rows],
                         [("Amanta Healthcare Limited", "Outcome of Board Meeting", "2026-11-03T21:00:45+09:00"),
                          ("Hyundai Motor India Limited", "Analysts/Institutional Investor Meet/Con. Call Updates", "2026-11-03T20:13:09+09:00")])
        self.assertEqual(rows[1]["desc"], "Hyundai Motor India Limited has informed the Exchange about Transcript")
        self.assertEqual([w.beat_of(r["company"]) for r in rows], [None, "현대차(인도 법인)"])
        self.assertEqual(w.tier_of(rows[1]), "C")
        self.assertEqual(w.tier_of(w.items_of(rss(HMIL_BOARD))[0]), "B")
        self.assertEqual(w.tier_of(w.items_of(rss(HMIL_CAPEX))[0]), "A")


class Letterhead(unittest.TestCase):
    def test_company_letterhead_is_skipped(self):
        # 11-27 운영: 첨부 첫머리 400자가 등록 주소·CIN·전화·누리집뿐이었다(가격 인상 안내)
        head = ("Hyundai Motor India Ltd. Regd. Office: Plot No. H-1, SIPCOT Industrial Park, Irrungattukottai, Sriperumbudur Taluk, Kancheepuram District, "
                "Tamil Nadu-602117, India. CIN (Corporate Identity Number): L29309TN1996PLC035377, T +91(44) 47100000 Corporate Office: Plot No. C11& C11A, "
                "City Centre, Urban Estate Gurgaon II, Sector 29 Gurugram, Haryana – 122001, India T+91(124) 6962000 www.hyundai.com/in/en ")
        self.assertEqual(w.strip_letterhead(head + "Sub: Advance intimation regarding price increase of vehicles w.e.f. December 01, 2026."),
                         "Sub: Advance intimation regarding price increase of vehicles w.e.f. December 01, 2026.")
        self.assertEqual(w.strip_letterhead("Talegaon plant capacity will be increased"), "Talegaon plant capacity will be increased")   # 머리글 없으면 그대로
        # 받는 곳(거래소 주소)도 떼고 제목부터
        to = ("Date: November 24, 2026 To, National Stock Exchange of India Limited Exchange Plaza, C-1, Block G Bandra Kurla Complex Bandra (E), Mumbai – 400 051 "
              "BSE Limited Phiroze Jeejeebhoy Towers Dalal Street, Mumbai – 400 001 Scrip Code: 544274 Symbol: HYUNDAI ")
        self.assertEqual(w.strip_letterhead(head + to + "Sub: Advance intimation regarding price increase. Dear Sir/Madam, …"),
                         "Sub: Advance intimation regarding price increase. Dear Sir/Madam, …")
        self.assertEqual(w.strip_letterhead("Dear Sir, the board approved"), "Dear Sir, the board approved")
        # 12-12 운영: 보도자료를 붙여 보내는 공문은 'Encl: As above'까지 떼고 보도자료 본문부터
        cover = ("Dear Sir/Ma’am Sub: Press Release Please find enclosed herewith a copy of the Press Release being issued by Hyundai Motor Group "
                 "Kindly take the same on record. Thanking you, For Hyundai Motor India Limited Pradeep Chugh Company Secretary & Compliance Officer Encl: As above ")
        self.assertEqual(w.strip_letterhead(cover + "Hyundai Motor Group Breaks Ground on New R&D Center in India"),
                         "Hyundai Motor Group Breaks Ground on New R&D Center in India")
        self.assertEqual(w.strip_letterhead(cover + "short"), cover.strip().removeprefix("Dear Sir/Ma\u2019am ") + " short")   # 뒤가 너무 짧으면 그대로(제목 앞 인사말만 뗀다)
        self.assertEqual(w.strip_letterhead(to.strip() + ","), "")                          # 받는 곳 주소뿐 — 본문 없음
        # 12-19 운영: 현대차그룹 보도자료의 그룹 머리글·면책 문구 뒤부터
        hmg = ("Hyundai Motor Group 12 Heolleung-ro, Seochogu, Seoul, 06797, Korea www.hyundaimotorgroup.com Disclaimer: Hyundai Motor Group believes the "
               "information contained herein to be accurate at the time of release. However, the company m ay upload new or updated information if required "
               "and assumes that it is not liable for the accuracy of the information. ")
        body = "Hyundai Motor Group Breaks Ground on New R&D Center in India to Advance Global Development Capabilities"
        self.assertEqual(w.strip_letterhead(hmg + body), body)
        self.assertEqual(w.strip_letterhead(hmg + "short"), (hmg + "short").strip())          # 뒤가 너무 짧으면 그대로
        self.assertEqual(w.strip_letterhead(hmg[:300]), hmg[:300].strip())                    # 면책 문구가 잘려 끝 문장이 없으면 그대로
        self.assertEqual(w.strip_letterhead(cover + hmg + body), body)                       # 붙여 보내는 공문 뒤에 와도
        # 12-22 운영: 'Sub:' 뒤 규정 30조 문구를 떼고 진짜 제목(땅 배정)부터
        reg = ("Dear Sir/Ma\u2019am Sub: Intimation under Regulation 30 of the SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015 "
               "(\u201cSEBI Listing Regulations\u201d) \u2013 Allotment of Land to Wholly Owned Subsidiary Pursuant to Regulation 30")
        self.assertEqual(w.strip_letterhead(reg), "Sub: Allotment of Land to Wholly Owned Subsidiary Pursuant to Regulation 30")
        plain = "Sub: Intimation under Regulation 30 of the SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015 Dear Sir, we inform"
        self.assertEqual(w.strip_letterhead(plain), plain)                                     # 대시 뒤 제목이 없으면 그대로


class Run(unittest.TestCase):
    def setUp(self):
        self.orig = w.pdf_head
        w.pdf_head = lambda content, n=600: "Talegaon plant capacity will be increased " + content.decode()[-20:]

    def tearDown(self):
        w.pdf_head = self.orig

    def test_baseline_then_new_filings_with_pdf_head(self):
        get, calls = fake(rss(AMANTA, HMIL_TRANSCRIPT))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["status"], doc["events"]), ("complete", []))
        self.assertEqual([(f["tier"], f.get("baseline")) for f in doc["filings"]], [("C", True)])
        self.assertEqual(calls, [w.RSS])   # 기준선은 PDF를 받지 않는다
        get2, calls2 = fake(rss(HMIL_CAPEX, HMIL_BOARD, AMANTA, HMIL_TRANSCRIPT))
        doc2 = w.run(NOW + dt.timedelta(hours=18), doc, get=get2, sleep=lambda s: None)
        ev = {e["id"]: e for e in doc2["events"]}
        self.assertEqual(sorted((e["tier"], e["subject"]) for e in ev.values()), [("A", "Updates"), ("B", "Outcome of Board Meeting")])
        cap = ev["nse:HMILNSE_04112026160000_Capacity.pdf"]
        self.assertEqual(cap["company"], "현대차(인도 법인)")
        self.assertIn("Hyundai Motor India Limited NSE 공시(2026-11-04 19:30 KST) · Updates · 「Hyundai Motor India Limited has informed the Exchange regarding capacity expansion", cap["text"])
        self.assertIn("첨부 첫머리 「Talegaon plant capacity will be increased", cap["text"])
        self.assertIn("현대차 자회사(별도 상장사)", cap["text"])
        self.assertEqual(len([c for c in calls2 if c.endswith(".pdf")]), 2)
        # 다음 실행에 같은 공시는 다시 안 알린다
        get3, calls3 = fake(rss(HMIL_CAPEX, HMIL_BOARD))
        doc3 = w.run(NOW + dt.timedelta(hours=21), doc2, get=get3, sleep=lambda s: None)
        self.assertEqual(len(doc3["events"]), 2)
        self.assertEqual(calls3, [w.RSS])

    def test_md_ceo_change_is_a_and_other_personnel_stays_b_12_10(self):
        kmp = "Change in Directors/ Key Managerial Personnel/ Auditor/ Compliance Officer/ Share Transfer Agent"
        md = item("Hyundai Motor India Limited", "HMILNSE_09122026180000_MD.pdf", "Hyundai Motor India Limited has informed the Exchange about Change in Management",
                  kmp, "09-Dec-2026 18:00:00")
        smp = item("Hyundai Motor India Limited", "HMILNSE_09122026181000_SMP.pdf", "Hyundai Motor India Limited has informed the Exchange about Change in Senior Management",
                   kmp, "09-Dec-2026 18:10:00")
        heads = {"MD.pdf": "Sub: Intimation under Regulation 30 — appointment of Mr. Arun Mehta as Managing Director & CEO with effect from January 1, 2027.",
                 "SMP.pdf": "Sub: Change in Senior Management — Mr. Ravi Rao has been appointed as Head of Sales and will report to the Managing Director."}
        w.pdf_head = lambda content, n=600: next(v for k, v in heads.items() if content.decode().endswith(k))
        get, _ = fake(rss(HMIL_TRANSCRIPT))
        base = w.run(NOW, None, get=get, sleep=lambda s: None)
        get2, _ = fake(rss(md, smp, HMIL_TRANSCRIPT))
        doc = w.run(NOW + dt.timedelta(days=36), base, get=get2, sleep=lambda s: None)
        ev = {e["id"]: e for e in doc["events"]}
        a = ev["nse:HMILNSE_09122026180000_MD.pdf"]
        self.assertEqual((a["tier"], a["kind"]), ("A", "인도 법인 임원 변경"))       # 첨부 첫머리의 MD·CEO 선임
        self.assertIn("Arun Mehta as Managing Director", a["text"])
        b = ev["nse:HMILNSE_09122026181000_SMP.pdf"]
        self.assertEqual((b["tier"], b["kind"]), ("B", "인도 법인 임원 변경"))       # 'report to the Managing Director'는 MD 선임이 아니다
        self.assertEqual({f["id"]: f["tier"] for f in doc["filings"]}["nse:HMILNSE_09122026180000_MD.pdf"], "A")   # 저장분도 같은 등급(다음 실행 재등급에도)
        again = w.run(NOW + dt.timedelta(days=36, hours=3), doc, get=fake(rss(md, smp))[0], sleep=lambda s: None)
        self.assertEqual({e["id"]: e["tier"] for e in again["events"]}["nse:HMILNSE_09122026180000_MD.pdf"], "A")
        # 같은 공시 종류 이름이라도 설명이 명의개서 대리인·감사인뿐이면 참고(C) 그대로(11-21 규칙)
        self.assertEqual(w.tier_of({"subject": kmp, "desc": "Hyundai Motor India Limited has informed the Exchange about Change in Registrar and Share Transfer Agent"}), "C")
        self.assertEqual(w.tier_of({"subject": kmp, "desc": "Hyundai Motor India Limited has informed the Exchange about appointment of Statutory Auditor"}), "C")
        self.assertEqual(w.tier_of({"subject": kmp, "desc": "Hyundai Motor India Limited has informed the Exchange about resignation of Company Secretary"}), "B")

    def test_land_allotment_in_the_attachment_is_a_12_22(self):
        # 12-22 운영: 공시 종류 'General Updates'·설명 'Intimation under Regulation 30'뿐이고 첨부 첫머리에 땅 배정이 있었는데 B였다
        land = {"subject": "General Updates",
                "desc": "Hyundai Motor India Limited has informed the Exchange about Intimation under Regulation 30 of the SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015",
                "excerpt": "Dear Sir/Ma'am Sub: Intimation under Regulation 30 of the SEBI Listing Regulations – Allotment of Land to Wholly Owned Subsidiary Pursuant to Regulation 30"}
        self.assertEqual(w.tier_of(land), "A")
        self.assertEqual(w.tier_of({**land, "excerpt": "Sub: Intimation under Regulation 30 – Credit Rating"}), "B")
        # 신문 공고 사본은 땅 얘기가 있어도 참고(C) 그대로
        self.assertEqual(w.tier_of({**land, "subject": "Copy of Newspaper Publication"}), "C")
        # 첫머리는 규정 문구(짧은 꼴)를 떼고 진짜 제목부터, 줄에서는 내용 없는 설명을 뺀다
        self.assertEqual(w.strip_letterhead(land["excerpt"]), "Sub: Allotment of Land to Wholly Owned Subsidiary Pursuant to Regulation 30")
        self.assertEqual(w.desc_part(land["desc"], land["excerpt"]), "")
        self.assertEqual(w.desc_part(land["desc"], ""), f" · 「{land['desc'][:200]}」")      # 첫머리가 없으면 설명이라도 남긴다
        price = "Hyundai Motor India Limited has informed the Exchange about price increase of vehicles w.e.f. January 01, 2027"
        self.assertEqual(w.desc_part(price, land["excerpt"]), f" · 「{price}」")
        # 12-22 운영(2): ESG 등급 공시는 'Disclosure under'에 홑따옴표 약칭 — 같은 규정 문구로 떼고, 제목 앞 인사말도 뗀다
        esg = ("Dear Sir/Ma\u2019am Sub: Disclosure under Regulation 30 of the SEBI (Listing Obligations and Disclosure Requirements) "
               "Regulations, 2015 (\u2018Listing Regulations\u2019) \u2013 ESG Rating(s) Pursuant to Regulation 30 of Listing Regulations")
        self.assertEqual(w.strip_letterhead(esg), "Sub: ESG Rating(s) Pursuant to Regulation 30 of Listing Regulations")
        self.assertEqual(w.strip_letterhead("Dear Sir/Ma\u2019am Sub: Advance Intimation Regarding Price Increase Effective January 2027 The Company"),
                         "Sub: Advance Intimation Regarding Price Increase Effective January 2027 The Company")
        # 제목(Sub:)이 바로 뒤에 없으면 인사말도 그대로
        self.assertEqual(w.strip_letterhead("Dear Sir, we wish to inform you that the Board approved"),
                         "Dear Sir, we wish to inform you that the Board approved")

    def test_gap_retry_and_failure(self):
        get, _ = fake(rss(HMIL_TRANSCRIPT))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        # 다음 RSS의 가장 오래된 공시가 직전 가장 새 공시보다 늦으면 그 사이를 못 봤을 수 있다
        get2, _ = fake(rss(HMIL_BOARD))
        doc2 = w.run(NOW + dt.timedelta(days=1), doc, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["status"], doc2["checks"][0]["status"]), ("partial", "partial"))
        # 첫 요청 실패는 10초 뒤 한 번 다시
        waits = []
        get3, calls3 = fake(rss(HMIL_TRANSCRIPT), fail_first=True)
        self.assertEqual(w.run(NOW, None, get=get3, sleep=waits.append)["status"], "complete")
        self.assertEqual(waits, [10])
        get4, _ = fake(b"", fail=True)
        bad = w.run(NOW, doc, get=get4, sleep=lambda s: None)
        self.assertEqual((bad["status"], bad["checks"][0]["status"]), ("failed", "failed"))
        self.assertEqual(bad["filings"], doc["filings"])   # 실패해도 보관한 목록은 그대로

    def test_daily_reset_after_late_run_is_not_a_gap(self):
        # 11-04: RSS는 인도 자정(03:30 KST)에 새로 시작한다. 03:10 칸(인도 23:40) 실행 뒤면 20분만 못 본 것 — '일부'가 아니라 메모
        late = item("Hyundai Motor India Limited", "HMILNSE_03112026233500_Press.pdf", "Hyundai Motor India Limited has informed the Exchange about Press Release",
                    "Press Release", "03-Nov-2026 23:35:00")
        first = item("Amanta Healthcare Limited", "AMANTA_04112026000400_X.pdf", "Amanta Healthcare Limited has informed the Exchange", "Updates", "04-Nov-2026 00:04:00")
        get, _ = fake(rss(HMIL_TRANSCRIPT, late))
        at = dt.datetime(2026, 11, 4, 3, 10, tzinfo=KST)
        doc = w.run(at, None, get=get, sleep=lambda s: None)
        get2, _ = fake(rss(first, HMIL_BOARD))
        doc2 = w.run(at + dt.timedelta(hours=10), doc, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["status"], doc2["checks"][0]["status"]), ("complete", "ok"))
        self.assertEqual(doc2["checks"][0]["reset"], "RSS가 인도 자정(03:30 KST)에 새로 시작 — 직전 실행(03:10) 뒤 20분은 못 봄")
        # 12-20 운영: 실행 시각에 초가 붙으면(03:10:50) 분을 내려 '03:10 뒤 19분'으로 적혔다 — 올려서 20분
        doc3 = w.run(at + dt.timedelta(seconds=50), None, get=fake(rss(HMIL_TRANSCRIPT, late))[0], sleep=lambda s: None)
        doc4 = w.run(at + dt.timedelta(hours=10), doc3, get=fake(rss(first, HMIL_BOARD))[0], sleep=lambda s: None)
        self.assertEqual(doc4["checks"][0]["reset"], "RSS가 인도 자정(03:30 KST)에 새로 시작 — 직전 실행(03:10) 뒤 20분은 못 봄")


    def test_gap_only_over_the_indian_weekend_is_a_note_11_23(self):
        # 11-22(일) 18:40: 토 22:10 실행 뒤 일 03:30(인도 자정)에 RSS가 새로 시작 — 못 본 건 인도 토요일 저녁뿐이라 '일부'가 아니라 메모
        sat = item("Amanta Healthcare Limited", "AMANTA_21112026180000_X.pdf", "Amanta Healthcare Limited has informed the Exchange", "Updates", "21-Nov-2026 18:00:00")
        sun = item("Amanta Healthcare Limited", "AMANTA_22112026000800_X.pdf", "Amanta Healthcare Limited has informed the Exchange", "Updates", "22-Nov-2026 00:08:00")
        get, _ = fake(rss(sat))
        doc = w.run(dt.datetime(2026, 11, 21, 22, 10, tzinfo=KST), None, get=get, sleep=lambda s: None)
        get2, _ = fake(rss(sun))
        doc2 = w.run(dt.datetime(2026, 11, 22, 18, 40, tzinfo=KST), doc, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["status"], doc2["checks"][0]["status"]), ("complete", "ok"))
        self.assertIn("인도 토·일 구간만 못 봄", doc2["checks"][0]["reset"])
        # 월요일 첫 실행(일 22:10 뒤)도 같다
        mon = item("Amanta Healthcare Limited", "AMANTA_23112026000500_X.pdf", "Amanta Healthcare Limited has informed the Exchange", "Updates", "23-Nov-2026 00:05:00")
        get3, _ = fake(rss(mon))
        doc3 = w.run(dt.datetime(2026, 11, 23, 13, 10, tzinfo=KST), dict(doc2, generatedAt="2026-11-22T22:10:00+09:00"), get=get3, sleep=lambda s: None)
        self.assertEqual(doc3["status"], "complete")
        # 11-30: 월요일 첫 공시가 인도 07:01이어도(RSS가 그날 자정부터 다 담음) 못 본 건 토·일뿐 — 토 10:25 실행 뒤 월 13:10
        mon7 = item("Amanta Healthcare Limited", "AMANTA_30112026070100_X.pdf", "Amanta Healthcare Limited has informed the Exchange", "Updates", "30-Nov-2026 07:01:00")
        get6, _ = fake(rss(mon7))
        doc6 = w.run(dt.datetime(2026, 11, 30, 13, 10, tzinfo=KST), dict(doc2, generatedAt="2026-11-28T10:25:00+09:00",
                     span={"oldest": "2026-11-28T03:30:00+09:00", "newest": "2026-11-28T10:20:00+09:00"}), get=get6, sleep=lambda s: None)
        self.assertEqual(doc6["status"], "complete")
        # 평일(인도 금요일 저녁)을 못 봤으면 그대로 '일부'
        fri = item("Amanta Healthcare Limited", "AMANTA_20112026180000_X.pdf", "Amanta Healthcare Limited has informed the Exchange", "Updates", "20-Nov-2026 18:00:00")
        get4, _ = fake(rss(fri))
        doc4 = w.run(dt.datetime(2026, 11, 20, 22, 10, tzinfo=KST), None, get=get4, sleep=lambda s: None)
        get5, _ = fake(rss(item("Amanta Healthcare Limited", "AMANTA_21112026000800_X.pdf", "Amanta Healthcare Limited has informed the Exchange", "Updates", "21-Nov-2026 00:08:00")))
        doc5 = w.run(dt.datetime(2026, 11, 21, 13, 10, tzinfo=KST), doc4, get=get5, sleep=lambda s: None)
        self.assertEqual(doc5["status"], "partial")


class RoutineNotices(unittest.TestCase):
    def test_rta_and_investor_service_notices_are_routine_11_21(self):
        # 11-20 실제 공시: 명의개서 대리인(RTA) 주소 변경이 B로 떴다
        t = lambda desc, subject="Updates": w.tier_of({"subject": subject, "desc": desc})  # noqa: E731
        self.assertEqual(t("Hyundai Motor India Limited has informed the Exchange regarding 'Intimation Regarding The Change In the address of the Corporate Office of the RTA"), "C")
        self.assertEqual(t("Compliance Certificate under Regulation 7(3) of SEBI (LODR)"), "C")
        self.assertEqual(t("Statement of Investor Complaints for the quarter"), "C")
        self.assertEqual(t("Hyundai Motor India Limited has informed the Exchange regarding capacity expansion at Talegaon plant."), "A")
        self.assertEqual(t("Outcome of Board Meeting held on November 04, 2026", "Outcome of Board Meeting"), "B")
        # 12-01: 매달 1일 판매 보도자료는 참고(C) — 보도자료라도 판매 실적이 아닌 것은 그대로 B
        sales = ('Hyundai Motor India Limited has informed the Exchange regarding a press release dated December 01, 2026, titled '
                 '"Hyundai Motor India Limited Achieves Total Monthly Sales of 70,550 units in November 20')
        self.assertEqual(t(sales, "Press Release"), "C")
        self.assertEqual(t("Hyundai Motor India Limited has informed the Exchange regarding a press release titled \"HMIL launches new Venue\"",
                           "Press Release"), "B")
        # 규칙 전에 B로 저장된 공시(11-20)는 다음 실행에서 C로 다시 매긴다(이벤트 등급도)
        fid = "nse:HMILNSE_20112026100624_ChangeRTAOFFICE.pdf"
        desc = "Hyundai Motor India Limited has informed the Exchange regarding 'Intimation Regarding The Change In the address of the Corporate Office of the RTA"
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "generatedAt": "2026-11-20T22:10:00+09:00",
                "filings": [{"id": fid, "company": "현대차(인도 법인)", "subject": "Updates", "desc": desc, "tier": "B", "firstSeen": "2026-11-20T16:10:00+09:00"}],
                "events": [{"id": fid, "tier": "B", "kind": "인도 법인 공시", "company": "현대차(인도 법인)", "detectedAt": "2026-11-20T16:10:00+09:00", "text": "x"}]}
        get, _ = fake(rss(AMANTA))
        doc = w.run(NOW + dt.timedelta(days=18), prev, get=get, sleep=lambda s: None)
        self.assertEqual([(f["id"], f["tier"]) for f in doc["filings"] if f["id"] == fid], [(fid, "C")])
        self.assertEqual([e["tier"] for e in doc["events"] if e["id"] == fid], ["C"])


class StoredExcerpt(unittest.TestCase):
    def test_stored_head_is_stripped_again_12_20(self):
        # 12-20 운영: #2218 전에 저장된 12-09 보도자료 첫머리가 그룹 머리글·면책 문구로 남았다 — 다음 실행에서 저장분·이벤트 글도 다시 뗀다
        hmg = ("Hyundai Motor Group 12 Heolleung-ro, Seochogu, Seoul, 06797, Korea www.hyundaimotorgroup.com Disclaimer: Hyundai Motor Group believes the "
               "information contained herein to be accurate at the time of release. However, the company m ay upload new or updated information if required "
               "and assumes that it is not liable for the accuracy of the information. ")
        body = "Hyundai Motor Group Breaks Ground on New R&D Center in India to Advance Global Development Capabilities"
        fid = "nse:HMIL_09122026154015_Press_Release_HMG.pdf"
        desc = ('Hyundai Motor India Limited has informed the Exchange regarding a press release dated December 09, 2026, titled '
                '"Hyundai Motor Group Breaks Ground on New R&D Center in India to Advance Global Development Capabilities".')
        old = (hmg + body)[:600]
        text = (f"Hyundai Motor India Limited NSE 공시(2026-12-09 19:10 KST) · Press Release · 「{desc[:200]}」 · 첨부 첫머리 「{old[:240]}」"
                " · 거래소 공시 원문(PDF) 확인 — 현대차 자회사(별도 상장사)")
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "generatedAt": "2026-12-09T22:10:00+09:00",
                "filings": [{"id": fid, "company": "현대차(인도 법인)", "subject": "Press Release", "desc": desc, "tier": "B",
                             "published": "2026-12-09T19:10:00+09:00", "firstSeen": "2026-12-09T22:10:00+09:00", "excerpt": old}],
                "events": [{"id": fid, "tier": "B", "kind": "인도 법인 공시", "company": "현대차(인도 법인)", "detectedAt": "2026-12-09T22:10:00+09:00", "text": text}]}
        get, calls = fake(rss(AMANTA))
        doc = w.run(dt.datetime(2026, 12, 20, 13, 10, tzinfo=KST), prev, get=get, sleep=lambda s: None)
        rec = [f for f in doc["filings"] if f["id"] == fid][0]
        self.assertEqual(rec["excerpt"], body)
        ev = [e for e in doc["events"] if e["id"] == fid][0]
        self.assertIn(f"첨부 첫머리 「{body}」 · 거래소 공시 원문(PDF) 확인", ev["text"])
        self.assertNotIn("Disclaimer", ev["text"])
        self.assertEqual(calls, [w.RSS])   # PDF를 다시 받지 않는다
        # 다시 돌려도 그대로
        doc2 = w.run(dt.datetime(2026, 12, 20, 16, 10, tzinfo=KST), doc, get=fake(rss(AMANTA))[0], sleep=lambda s: None)
        self.assertEqual([f["excerpt"] for f in doc2["filings"] if f["id"] == fid], [body])
        self.assertEqual([e["text"] for e in doc2["events"] if e["id"] == fid], [ev["text"]])


    def test_head_is_cut_at_a_word_boundary_12_22(self):
        # 12-22 운영: 땅 배정 공시 줄의 첨부 첫머리가 240자에서 그냥 잘려 「… Hyundai Motor India Engineering Private Limi」로 끝났다
        lead = "Sub: Allotment of Land to Wholly Owned Subsidiary Pursuant to Regulation 30 we wish to inform you that "
        head = lead + "x" * (240 - len(lead) - len(" Hyundai Motor India Engineering Private Limi")) + " Hyundai Motor India Engineering Private Limited (HMIE) has been allotted land"
        self.assertTrue(head[:240].endswith("Private Limi"))      # 옛 [:240]은 단어 중간
        cut = w.head_cut(head)
        self.assertTrue(cut.endswith("Engineering Private…"), cut)
        self.assertLessEqual(len(cut), 241)
        self.assertEqual(w.head_cut("짧은 첫머리 그대로"), "짧은 첫머리 그대로")
        self.assertEqual(w.head_cut("y" * 300), "y" * 240 + "…")       # 띄어쓰기가 없으면 240자에서 자르고 '…'
        # 저장된 이벤트 글도 다음 실행에서 고쳐 쓴다
        fid = "nse:HMIL_22122026120000_Land.pdf"
        text = f"Hyundai Motor India Limited NSE 공시 · General Updates · 첨부 첫머리 「{head[:240]}」 · 거래소 공시 원문(PDF) 확인"
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "generatedAt": "2026-12-22T13:10:00+09:00",
                "filings": [{"id": fid, "company": "현대차(인도 법인)", "subject": "General Updates", "desc": "", "tier": "A",
                             "published": "2026-12-22T12:00:00+09:00", "firstSeen": "2026-12-22T13:10:00+09:00", "excerpt": head}],
                "events": [{"id": fid, "tier": "A", "kind": "인도 법인 공시", "company": "현대차(인도 법인)", "detectedAt": "2026-12-22T13:10:00+09:00", "text": text}]}
        doc = w.run(dt.datetime(2026, 12, 22, 16, 10, tzinfo=KST), prev, get=fake(rss(AMANTA))[0], sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["id"] == fid][0]
        self.assertIn("Engineering Private…」 · 거래소", ev["text"])
        self.assertNotIn("Limi」", ev["text"])


class BoardOutcomePreamble(unittest.TestCase):
    PRE = ("Sub: Outcome of Board Meeting – December 23, 2026 Ref: Intimation under SEBI (Listing Obligations and Disclosure Requirements) Regulations, "
           "2015 (“SEBI Listing Regulations”) Pursuant to Regulation 30 read with Schedule III of SEBI Listing Regulations, we hereby inform that that the "
           "Board of Directors of the Company at their meeting held today i.e. on December 23, 2026, has, inter-alia, transacted the following business: ")
    BODY = "1. Approved the appointment of Mr. A as Whole-time Director and Chief Financial Officer with effect from January 1, 2027."

    def test_ref_and_regulation_preamble_are_dropped_12_23(self):
        # 12-23 운영: 이사회 결과 공시(2건) 첫머리 240자가 규정 인용·인사 문구로 끝나 무엇을 정했는지 안 보였다
        out = w.strip_letterhead(self.PRE + self.BODY)
        self.assertEqual(out, "Sub: Outcome of Board Meeting – December 23, 2026 " + self.BODY)
        self.assertEqual(w.strip_letterhead(out), out)          # 거듭 적용해도 그대로
        self.assertIn("Whole-time Director", w.head_cut(out))
        # 뒤에 본문이 없으면(저장분이 규정 문구에서 끝남) 그대로 둔다
        cut = (self.PRE + self.BODY)[:390]
        self.assertTrue(w.strip_letterhead(cut).startswith("Sub: Outcome of Board Meeting – December 23, 2026 Pursuant to Regulation 30"))
        # 제목(Sub:)으로 시작하지 않는 보도자료 본문 속 같은 낱말은 건드리지 않는다
        pr = "Hyundai Motor India said the Board of Directors of the Company has, inter-alia, approved a new plant. " + self.BODY
        self.assertEqual(w.strip_letterhead(pr), pr)

    def test_stored_head_and_event_line_are_redone_12_23(self):
        fid = "nse:HMILNSE_23122026162318_OutcomeHMIL.pdf"
        old = (self.PRE + self.BODY)[:600]
        text = (f"Hyundai Motor India Limited NSE 공시(2026-12-23 19:54 KST) · Outcome of Board Meeting · 「x」 · 첨부 첫머리 「{w.head_cut(old)}」"
                " · 거래소 공시 원문(PDF) 확인 — 현대차 자회사(별도 상장사)")
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "generatedAt": "2026-12-23T22:10:00+09:00",
                "filings": [{"id": fid, "company": "현대차(인도 법인)", "subject": "Outcome of Board Meeting", "desc": "x", "tier": "B",
                             "published": "2026-12-23T19:54:00+09:00", "firstSeen": "2026-12-23T22:10:00+09:00", "excerpt": old}],
                "events": [{"id": fid, "tier": "B", "kind": "인도 법인 공시", "company": "현대차(인도 법인)", "detectedAt": "2026-12-23T22:10:00+09:00", "text": text}]}
        get, calls = fake(rss(AMANTA))
        doc = w.run(dt.datetime(2026, 12, 24, 3, 10, tzinfo=KST), prev, get=get, sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["id"] == fid][0]
        self.assertIn("첨부 첫머리 「Sub: Outcome of Board Meeting – December 23, 2026 1. Approved the appointment", ev["text"])
        self.assertNotIn("Pursuant to Regulation 30", ev["text"])
        self.assertEqual(calls, [w.RSS])


class RefetchHeaderOnly(unittest.TestCase):
    def test_header_only_stored_head_refetches_pdf_once_12_20(self):
        # 12-20 운영: 예전 규칙으로 저장된 첫머리는 면책 문구 끝 문장이 잘려 다시 떼도 그대로 — PDF를 한 번만 다시 받는다
        cut = ("Hyundai Motor Group 12 Heolleung-ro, Seochogu, Seoul, 06797, Korea www.hyundaimotorgroup.com Disclaimer: Hyundai Motor Group believes the "
               "information contained herein to be accurate at the time of release. However, the company m ay upload new or updated information if required "
               "and assumes that it is not liable for the accura")
        fid = "nse:HMIL_09122026154015_Press_Release_HMG.pdf"
        url = "https://nsearchives.nseindia.in/corporate/HMIL_09122026154015_Press_Release_HMG.pdf"
        text = f"Hyundai Motor India Limited NSE 공시 · Press Release · 「x」 · 첨부 첫머리 「{cut[:240]}」 · 거래소 공시 원문(PDF) 확인"
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "generatedAt": "2026-12-20T13:10:00+09:00",
                "filings": [{"id": fid, "company": "현대차(인도 법인)", "subject": "Press Release", "desc": "press release dated December 09, 2026",
                             "tier": "B", "url": url, "published": "2026-12-09T19:10:00+09:00", "firstSeen": "2026-12-09T22:10:00+09:00", "excerpt": cut}],
                "events": [{"id": fid, "tier": "B", "kind": "인도 법인 공시", "company": "현대차(인도 법인)", "detectedAt": "2026-12-09T22:10:00+09:00", "text": text}]}
        orig = w.pdf_head
        w.pdf_head = lambda content, n=600: "Hyundai Motor Group Breaks Ground on New R&D Center in India"
        try:
            get, calls = fake(rss(AMANTA))
            doc = w.run(dt.datetime(2026, 12, 20, 16, 10, tzinfo=KST), prev, get=get, sleep=lambda s: None)
            self.assertEqual(calls, [w.RSS, url])
            rec = [f for f in doc["filings"] if f["id"] == fid][0]
            self.assertEqual(rec["excerpt"], "Hyundai Motor Group Breaks Ground on New R&D Center in India")
            self.assertIn("첨부 첫머리 「Hyundai Motor Group Breaks Ground on New R&D Center in India」 · 거래소", doc["events"][0]["text"])
            # 다시 받아도 첫머리가 그대로면(본문 없음) 다음 실행은 또 받지 않는다
            rec["excerpt"] = cut
            get2, calls2 = fake(rss(AMANTA))
            w.run(dt.datetime(2026, 12, 20, 19, 10, tzinfo=KST), doc, get=get2, sleep=lambda s: None)
            self.assertEqual(calls2, [w.RSS])
        finally:
            w.pdf_head = orig


class RefetchShortRestripped(unittest.TestCase):
    def test_short_restripped_head_refetches_pdf_once_12_24(self):
        # 12-24 운영: 다시 떼어 짧아진 이사회 결과 첫머리(600자에서 잘린 저장분)가 「… - (Resignatio」로 끝났다 — PDF를 한 번만 다시 받는다
        pre = BoardOutcomePreamble.PRE
        body = ("Sr. No. Items Annexure 1. Noting of Resignation of Mr. A as CFO and Whole-time Director of the Company w.e.f. closing of business hours "
                "on December 31, 2026 - (Resignation letter enclosed) 2. Appointment of Mr. B as CFO w.e.f. January 1, 2027")
        old = (pre + body)[:600]
        fid = "nse:HMILNSE_23122026162318_OutcomeHMIL.pdf"
        url = "https://nsearchives.nseindia.in/corporate/HMILNSE_23122026162318_OutcomeHMIL.pdf"
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "generatedAt": "2026-12-23T22:10:00+09:00",
                "filings": [{"id": fid, "company": "현대차(인도 법인)", "subject": "Outcome of Board Meeting", "desc": "x", "tier": "B", "url": url,
                             "published": "2026-12-23T19:54:00+09:00", "firstSeen": "2026-12-23T22:10:00+09:00", "excerpt": old}],
                "events": [{"id": fid, "tier": "B", "kind": "인도 법인 공시", "company": "현대차(인도 법인)", "detectedAt": "2026-12-23T22:10:00+09:00",
                            "text": f"HMIL NSE 공시 · 첨부 첫머리 「{w.head_cut(old)}」 · 거래소 공시 원문(PDF) 확인"}]}
        full = "Sub: Outcome of Board Meeting – December 23, 2026 " + body
        orig = w.pdf_head
        w.pdf_head = lambda content, n=600: full
        try:
            get, calls = fake(rss(AMANTA))
            doc = w.run(dt.datetime(2026, 12, 24, 3, 10, tzinfo=KST), prev, get=get, sleep=lambda s: None)
            self.assertEqual(calls, [w.RSS, url])
            rec = [f for f in doc["filings"] if f["id"] == fid][0]
            self.assertEqual(rec["excerpt"], full)
            ev = [e for e in doc["events"] if e["id"] == fid][0]
            self.assertIn("(Resignation letter enclosed)", ev["text"])
            # 한 번만: 다음 실행은 다시 받지 않는다
            get2, calls2 = fake(rss(AMANTA))
            w.run(dt.datetime(2026, 12, 24, 6, 10, tzinfo=KST), doc, get=get2, sleep=lambda s: None)
            self.assertEqual(calls2, [w.RSS])
        finally:
            w.pdf_head = orig

    def test_long_or_untouched_heads_are_not_refetched(self):
        self.assertFalse(w.short_restripped({"excerpt": "x" * 100}))              # 다시 떼지 않은 짧은 첫머리(원래 짧은 공시)
        self.assertFalse(w.short_restripped({"excerpt": "x" * 500, "restripped": "t"}))
        self.assertTrue(w.short_restripped({"excerpt": "x" * 200, "restripped": "t"}))


class SpanNote(unittest.TestCase):
    def test_one_or_no_item_is_not_a_zero_width_span_12_20(self):
        # 12-20(일) 09:37: RSS에 공시 1건뿐 — 'RSS가 덮는 시간 2026-12-20T04:20 ~ 2026-12-20T04:20'으로 나왔다
        one = item("Amanta Healthcare Limited", "AMANTA_20122026005000_X.pdf", "Amanta Healthcare Limited has informed the Exchange", "Updates", "20-Dec-2026 00:50:00")
        get, _ = fake(rss(one))
        note = w.run(dt.datetime(2026, 12, 20, 9, 37, tzinfo=KST), None, get=get, sleep=lambda s: None)["checks"][0]["note"]
        self.assertEqual(note, "RSS 공시 1건뿐(게시 2026-12-20T04:20)")
        self.assertNotIn("~", note)
        get0, _ = fake(rss())
        self.assertIn("RSS 공시 0건", w.run(dt.datetime(2026, 12, 20, 3, 40, tzinfo=KST), None, get=get0, sleep=lambda s: None)["checks"][0]["note"])
        get2, _ = fake(rss(AMANTA, HMIL_TRANSCRIPT))
        self.assertEqual(w.run(NOW, None, get=get2, sleep=lambda s: None)["checks"][0]["note"], "RSS가 덮는 시간 2026-11-03T20:13 ~ 2026-11-03T21:00")


if __name__ == "__main__":
    unittest.main()
