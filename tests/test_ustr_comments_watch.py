import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import ustr_comments_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 15, 23, 20, tzinfo=KST)
REBAR = ("II. Korean Trade Barriers The Korean government provides substantial subsidies to its steel producers, including rebar producers. "
         "U.S. imports of Korean rebar rose from 906 metric tons in 2023 to roughly 18,000 metric tons in 2025. In the first eight months of 2026, Korean rebar exports "
         "reached approximately 560,100 metric tons. Major rebar producers, including Hyundai Steel, operate as part of sprawling industrial conglomerates. "
         "More significant steps, including slashing Korean shipment volumes through the further use of Section 232 or Section 301, are necessary.")
FORD = ("III. East Asia South Korea U.S. automakers exporting into South Korea face a myriad of changing barriers that make it almost impossible to export to South Korea. "
        "The 2025 U.S.–Korea trade deal includes commitments for Korea to remove the 50,000-vehicle annual cap on U.S.-origin vehicles. "
        "However, implementation has been impossible due to the remaining barriers listed below, and the market is inaccessible to Ford exports. " + "p" * 1100
        + " South Korea exports 1.4 million vehicles to the U.S. annually, while the U.S. exports 44,000 to South Korea.")
WINE = "Korea maintains a 15 percent tariff on imported wine and a liquor tax that burdens U.S. distillers. " + "z" * 600
NK = "Sanctions on North Korea remain in place. " + "q" * 900


class R:
    def __init__(self, body=None, status=200, content=b""):
        self._body, self.status_code, self.content = body, status, content

    def json(self):
        return self._body


class Ustr(unittest.TestCase):
    def test_passages_need_korea_next_to_a_beat_sector_or_company(self):
        r = w.analyze(REBAR)
        self.assertEqual((r["hits"][0]["sectors"], r["hits"][0]["companies"]), (["철강·비철"], ["현대제철"]))
        self.assertIn("560,100 metric tons", r["hits"][0]["excerpt"])
        self.assertEqual([h["sectors"] for h in w.analyze(FORD)["hits"]], [["자동차"], ["자동차"]])   # 떨어진 두 대목
        self.assertEqual((w.analyze(WINE)["korea"], w.analyze(WINE)["hits"]), (1, []))      # 한국은 나오지만 출입 업종이 아니다
        self.assertEqual(w.analyze(NK)["korea"], 0)                                          # North Korea는 세지 않는다
        self.assertEqual(w.companies_in("Korean steel producer POSCO received loans. POSCO International and LG Energy Solution are separate."), ["포스코"])   # 계열사는 출입처가 아니다
        self.assertEqual(w.companies_in("Hanwha Qcells and Hyundai Motor Group filed comments"), ["현대차", "한화솔루션"])

    def test_food_refining_and_pesticide_residues_are_not_chemicals_or_refining(self):
        # 12-12 운영: Corn Refiners Association(옥수수 습식 정제)·USA Rice(농약 잔류)가 '화학·정유' 대목으로 잡혔다
        corn = ("CRA is the national trade association representing the U.S. corn refining (wet milling) industry. Korea revised its GM labeling rules "
                "and proposals compress the compliance deadline for refined sugars and oils. Because testing cannot determine compliance in highly refined ingredients.")
        rice = "Korea shifted its testing for chemical residues to a positive list, and one widely used fumigant has no import tolerance."
        self.assertEqual([h["sectors"] for h in w.analyze(corn)["hits"]], [])
        self.assertEqual([h["sectors"] for h in w.analyze(rice)["hits"]], [])
        self.assertEqual(w.analyze("Corn Refiners Association comments on Korea.")["hits"], [])
        # 석유 정제·화학은 그대로 잡는다
        for text in ("Korean refiners exported record volumes of diesel.", "Korea's refineries run at high rates.",
                     "Korea exports refined petroleum products to the U.S.", "Korea subsidizes chemical producers.", "Korean petrochemical makers"):
            self.assertEqual([h["sectors"] for h in w.analyze(text)["hits"]], [["화학·정유"]], text)

    def collect(self, texts, previous=None, now=NOW, read_budget=50, fail=(), blocked=(), picky=(), burst=None):
        """texts: {commentId: (게시일, 제출자, 본문)}"""
        calls = []
        orig = w.pdf_text
        w.pdf_text = lambda data: (data.decode("utf-8")[5:], 3)

        def get(url, params=None, headers=None, timeout=None):
            calls.append(url)
            if url.endswith("/comments"):
                return R({"data": [{"id": cid, "attributes": {"postedDate": f"{posted}T04:00:00Z", "title": f"Comment from {who}"}} for cid, (posted, who, _) in texts.items()], "meta": {"hasNextPage": False}})
            if "/comments/" in url:
                cid = url.rsplit("/", 1)[1]
                if cid in fail:
                    return R(status=500)
                return R({"data": {"attributes": {"comment": "See attached file(s)"}}, "included": [{"attributes": {"fileFormats": [{"format": "pdf", "fileUrl": f"https://downloads.regulations.gov/{cid}/attachment_1.pdf"}]}}]})
            if "downloads.regulations.gov" in url:
                cid = url.split("/")[3]
                if cid in blocked or (cid in picky and headers["User-Agent"] == w.DOWNLOAD_UAS[0]):
                    return R(status=403, content=b"<!DOCTYPE html>")
                return R(content=b"%PDF-" + texts[cid][2].encode("utf-8"))
            if "/dockets/" in url:
                return R({"data": {"attributes": {"title": "Request for Comments on Significant Foreign Trade Barriers for the 2027 National Trade Estimate Report"}}})
            if "federalregister.gov" in url:
                return R({"results": [{"title": "Request for Public Comments Relating to the Operation of the USMCA", "publication_date": "2026-10-05", "document_number": "2026-20341",
                                       "docket_ids": ["Docket Nos. USTR-2026-0595"], "comments_close_on": None, "html_url": "https://www.federalregister.gov/d/2026-20341", "abstract": "automotive rules of origin"}]})
            raise AssertionError(url)

        try:
            return w.collect("k", now=now, previous=previous, get=get, sleep=lambda s: None, budget=w.uc.Budget(999), read_budget=read_budget, **({'burst': burst} if burst is not None else {})), calls
        finally:
            w.pdf_text = orig

    def test_reads_each_comment_once_and_marks_old_ones_as_baseline(self):
        texts = {"USTR-2026-0498-0147": ("2026-10-30", "Rebar Trade Action Coalition", REBAR), "USTR-2026-0498-0079": ("2026-10-30", "Distilled Spirits Council", WINE),
                 "USTR-2026-0661-0012": ("2026-11-14", "Ford Motor Company", FORD)}
        doc, calls = self.collect(texts)
        ids = {x["commentId"]: x for x in doc["items"]}
        self.assertEqual(sorted(ids), ["USTR-2026-0498-0147", "USTR-2026-0661-0012"])           # 업종 대목 없는 주류 단체는 항목이 아니다
        rebar = ids["USTR-2026-0498-0147"]
        self.assertEqual((rebar["id"], rebar["tier"], rebar["submitter"], rebar["companies"], rebar["sectors"], rebar["baseline"], rebar["docketId"]),
                         ("ustr:USTR-2026-0498-0147", "B", "Rebar Trade Action Coalition", ["현대제철"], ["철강·비철"], True, "USTR-2026-0498"))   # 감시 시작 16일 전 게시 — 기준선
        self.assertEqual((ids["USTR-2026-0661-0012"]["baseline"], ids["USTR-2026-0661-0012"]["companies"]), (False, []))
        self.assertEqual(rebar["docketTitle"][:40], "Request for Comments on Significant Fore")
        self.assertEqual((doc["summary"]["readNow"], doc["summary"]["korea"], doc["summary"]["items"], doc["summary"]["fresh"], doc["status"]), (3, 3, 2, 1, "ok"))
        self.assertEqual((doc["notices"][0]["number"], doc["notices"][0]["sectors"]), ("2026-20341", ["자동차"]))
        again, calls = self.collect(texts, previous=doc, now=NOW + dt.timedelta(hours=8))
        self.assertEqual([c for c in calls if "/comments/" in c or "downloads" in c], [])       # 한 번 읽은 의견서는 다시 받지 않는다
        self.assertEqual((len(again["items"]), again["summary"]["fresh"], again["startedAt"]), (2, 0, doc["startedAt"]))
        # 다음 날 새로 게시된 의견서만 읽고, 기준선이 아니다
        texts["USTR-2026-0595-0003"] = ("2026-11-16", "American Iron and Steel Institute", REBAR.replace("rebar", "steel"))
        nxt, calls = self.collect(texts, previous=again, now=NOW + dt.timedelta(days=1))
        self.assertEqual(len([c for c in calls if "/comments/" in c]), 1)
        self.assertEqual([(x["commentId"], x["baseline"]) for x in nxt["items"]][0], ("USTR-2026-0595-0003", False))

    def test_pdf_ligatures_are_plain_letters(self):
        # 12-12 운영: 'veriﬁable'·'reﬁners'처럼 PDF 합자가 남아 업종 낱말(refiner)에 안 걸렸다
        r = w.analyze("Korean petroleum re\ufb01ners receive veri\ufb01able support and a ta\ufb00 of " + "x" * 50)
        self.assertEqual(r["hits"][0]["sectors"], ["화학·정유"])
        self.assertIn("refiners receive verifiable", r["hits"][0]["excerpt"])
        self.assertNotRegex(r["hits"][0]["excerpt"], "[\ufb00-\ufb06]")

    def test_a_passing_mention_of_korea_is_not_an_item(self):
        passing = ("Many other countries, including Argentina, Brazil, Canada, China, Japan, Korea, Mexico, Turkey, the United Kingdom, and Vietnam have either implemented or are "
                   "considering a carbon tax or border policy that affects steel. " + "k" * 900)
        texts = {"USTR-2026-0661-0051": ("2026-11-14", "Steel Manufacturers Association", passing), "USTR-2026-0661-0102": ("2026-11-14", "Ford Motor Company", FORD + " " + "g" * 1200 + " Korean vehicle-emissions requirements add cost for U.S. cars."),
                 "USTR-2026-0661-0147": ("2026-11-14", "Rebar Trade Action Coalition", "Hyundai Steel is a Korean rebar producer. " + "h" * 600)}
        doc, _ = self.collect(texts)
        self.assertEqual(sorted(x["commentId"] for x in doc["items"]), ["USTR-2026-0661-0102", "USTR-2026-0661-0147"])   # 두 곳 이상이거나 출입처 이름이 있을 때만
        self.assertEqual((doc["summary"]["korea"], doc["seen"]["USTR-2026-0661-0051"]["hits"]), (3, 1))                   # 읽은 기록에는 남는다

    def test_a_refused_download_is_a_failure_not_a_scan_and_is_retried(self):
        texts = {"USTR-2026-0498-0147": ("2026-11-14", "Rebar Trade Action Coalition", REBAR), "USTR-2026-0498-0102": ("2026-11-14", "Ford Motor Company", FORD)}
        # 첫 번째 UA를 막는 서버(11-15 실제): 다른 꼴의 UA로 한 번 더 받아 읽는다
        doc, calls = self.collect(texts, picky={"USTR-2026-0498-0147"})
        self.assertEqual((doc["summary"]["items"], doc["summary"]["scan"], doc["summary"]["failed"]), (2, 0, 0))
        self.assertEqual(len([c for c in calls if "downloads" in c and "0147" in c]), 2)
        # 둘 다 막히면 스캔본이 아니라 실패 — 다음 실행에서 다시 받는다
        doc, _ = self.collect(texts, blocked={"USTR-2026-0498-0147"})
        self.assertEqual((doc["summary"]["items"], doc["summary"]["scan"], doc["summary"]["failed"], doc["status"]), (1, 0, 1, "partial"))
        self.assertEqual(doc["seen"]["USTR-2026-0498-0147"]["error"], "첨부 HTTP 403")
        again, calls = self.collect(texts, previous=doc, now=NOW + dt.timedelta(hours=8))
        self.assertEqual((again["summary"]["items"], again["summary"]["failed"]), (2, 0))
        # 읽기 방식이 바뀌기 전 저장본(v 없음)은 버리고 다시 읽되 감시 시작일은 지킨다
        old = {k: v for k, v in doc.items() if k != "v"}
        redo, calls = self.collect(texts, previous=old, now=NOW + dt.timedelta(days=2))
        self.assertEqual((len([c for c in calls if "/comments/" in c]), redo["startedAt"], redo["v"]), (2, doc["startedAt"], w.VERSION))
        # 다시 읽어도 처음 본 때는 그대로 — radar_today에 '새 항목'으로 다시 오르지 않는다(12-12 판 3)
        firsts = {x["id"]: x["firstSeen"] for x in redo["items"]}
        self.assertEqual(firsts["ustr:USTR-2026-0498-0102"], next(x["firstSeen"] for x in doc["items"]))   # 앞서 본 것은 그때
        self.assertEqual(firsts["ustr:USTR-2026-0498-0147"], (NOW + dt.timedelta(days=2)).isoformat(timespec="seconds"))   # 이번에 처음 잡힌 것은 지금

    def test_budget_and_failures_are_waiting_not_zero(self):
        texts = {f"USTR-2026-0498-{i:04d}": ("2026-10-30", f"Group {i}", REBAR) for i in range(5)}
        doc, _ = self.collect(texts, read_budget=2, fail={"USTR-2026-0498-0000"})
        self.assertEqual((doc["summary"]["readNow"], doc["summary"]["waiting"], doc["summary"]["failed"], doc["status"]), (2, 3, 1, "partial"))
        self.assertIn({"source": "본문 읽기 한도", "status": "waiting", "error": "3건 다음 실행에서 읽음"}, doc["checks"])
        # 다음 실행: 첫 읽기가 여러 실행에 걸쳐도 기준선 기준(감시 시작일)은 같다
        nxt, _ = self.collect(texts, previous=doc, now=NOW + dt.timedelta(days=5), read_budget=10)
        self.assertEqual((nxt["summary"]["waiting"], len(nxt["items"]), all(x["baseline"] for x in nxt["items"])), (0, 5, True))

    def test_burst_reads_a_mass_posting_and_counts_dropped_comments(self):
        # 11-17 기자 결정: USMCA 같은 대량 게시는 그 실행만 한도를 올려 읽고, 목록에서 빠진 의견서는 '철회 추정'으로 센다
        texts = {f"USTR-2026-0595-{i:04d}": ("2026-11-16", f"Group {i}", REBAR) for i in range(6)}
        orig = w.READ_BUDGET
        try:
            w.READ_BUDGET = 2
            doc, _ = self.collect(texts, read_budget=2)
        finally:
            w.READ_BUDGET = orig
        doc2, _ = self.collect(texts, read_budget=2, burst=4)
        self.assertEqual((doc2["summary"]["readNow"], doc2["summary"]["waiting"], doc2["summary"]["burst"]), (2, 4, 0))   # 기본 한도가 아니면 그대로
        self.assertEqual((doc["summary"]["readNow"], doc["summary"]["waiting"], doc["summary"]["burst"]), (6, 0, 6))       # 밀린 6건 > 기본 2건 → 6건까지
        gone = dict(texts)
        gone.pop("USTR-2026-0595-0003")
        nxt, _ = self.collect(gone, previous=doc, now=NOW + dt.timedelta(hours=8))
        self.assertEqual(nxt["summary"]["dropped"], 1)
        self.assertIn("gone", nxt["seen"]["USTR-2026-0595-0003"])
        back, _ = self.collect(texts, previous=nxt, now=NOW + dt.timedelta(hours=16))
        self.assertEqual(back["summary"]["dropped"], 0)                                                                  # 다시 보이면 지운다


if __name__ == "__main__":
    unittest.main()
