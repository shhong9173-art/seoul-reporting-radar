"""Official Slovak attachment hash, exact entity, exact IFRS report and safe PDF notes."""
import hashlib,json,sys,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import slovak_ifrs_primary_pages as m

NOW=datetime(2026,10,16,6,0,tzinfo=timezone(timedelta(hours=9)))
PDF=b"%PDF-1.4\n"+(b"evidence only"*110)
SHA=hashlib.sha256(PDF).hexdigest()

def source():
    return {"status":"official_slovak_registry_identity_and_filing_metadata",
        "generatedAt":"2026-10-16T05:30:00+09:00",
        "ico":"35876832","companyIdentityVerified":True,
        "officialEntityId":244945,
        "statements":[{
          "financialYear":y,"statementId":statement,
          "reportIds":[report],"sameIcoAndLegalNameConfirmed":True,
          "profitOrDividendAmountsParsed":False,
          "officialIfrsReportDetailUrl":"https://www.registeruz.sk/cruz-public/domain/financialreport/show/"+str(report)
        } for y,(statement,report) in m.IFRS.items()]}
def mock_source(url,limit):
    if url.startswith(m.API):
        report=int(url.removeprefix(m.API))
        year=next(y for y,(_,x) in m.IFRS.items() if x==report)
        statement,_=m.IFRS[year]
        return json.dumps({
            "id":report,"idUctovnejZavierky":statement,
            "pristupnostDat":"Verejné prílohy",
            "prilohy":[{"id":report+10000,"digest":SHA,
                        "mimeType":"application/pdf",
                        "velkostPrilohy":len(PDF),"pocetStran":4}]
        }).encode()
    if url.startswith(m.ATTACHMENTS):
        return PDF
    raise AssertionError("nonallowlisted external download URL")

def mock_pages(pdf):
    assert pdf==PDF
    return ["Notes on distributions", "The Board proposed a dividend for the year 2024.",
            "Retained earnings are presented with comparative periods."]

class PrimaryPDF(unittest.TestCase):
    def test_official_pdf_verified_by_exact_checksum_and_only_page_context(self):
        result=m.analyze(source(),now=NOW,fetch=mock_source,pdf_text=mock_pages)
        self.assertEqual(result["verifiedPdfCount"],2)
        self.assertEqual(result["reportCount"],2)
        self.assertGreater(result["verifiedPageExcerpts"],1)
        for row in result["reports"]:
            self.assertTrue(row["pdfReadAndOfficialHashVerified"])
            self.assertEqual(row["sha256"],SHA)
            self.assertTrue(row["attachmentUrl"].startswith(m.ATTACHMENTS))
            self.assertEqual(row["status"],"official_pdf_text_passages_for_manual_review")
            self.assertFalse(row["dividendCashRemittanceVerified"])
            for passage in row["pageClues"]:
                self.assertGreaterEqual(passage["page"],1)
                self.assertFalse(passage["containsFinancialAmountValidated"])
                self.assertFalse(passage["cashPaidOrRetainedProfitValidated"])
        self.assertFalse(result["dividendPaymentToParentVerified"])
        self.assertFalse(result["financialFiguresInterpreted"])
        self.assertFalse(result["exclusiveConfirmed"])

    def test_dropped_connection_keeps_the_previously_hash_verified_report(self):
        # 11-01 06:23 운영: 2025 보고서 첨부 조회가 RemoteDisconnected로 끊겨 2023·2024 행만 남았다(하류 시험이 매일 실패)
        good=m.analyze(source(),now=NOW,fetch=mock_source,pdf_text=mock_pages)
        first_report=good["reports"][0]["reportId"]
        def flaky(url,limit):
            if url.startswith(m.ATTACHMENTS) and str(first_report+10000) in url:
                raise ConnectionResetError("RemoteDisconnected")
            return mock_source(url,limit)
        d=m.analyze(source(),now=NOW+timedelta(days=1),fetch=flaky,pdf_text=mock_pages,previous=good)
        self.assertEqual((d["sourceQueriesFailed"],d["verifiedPdfCount"],d.get("carriedOverReports")),(1,2,1))
        kept=d["reports"][0]
        self.assertEqual((kept["status"],kept["sha256"],kept["carriedOverFrom"],kept["lastAttemptErrorType"]),
                         ("official_pdf_text_passages_for_manual_review",SHA,good["generatedAt"],"ConnectionResetError"))
        self.assertEqual(d["verifiedPageExcerpts"],good["verifiedPageExcerpts"])
        # 직전에 없던 보고서·해시가 안 맞는 경우는 이어 쓰지 않는다
        self.assertEqual(m.analyze(source(),now=NOW,fetch=flaky,pdf_text=mock_pages)["reports"][0]["status"],"official_metadata_or_attachment_error")
        def wrong(url,limit):
            if url.startswith(m.ATTACHMENTS):return b"%PDF-1.4\n"+b"not correct"*120
            return mock_source(url,limit)
        self.assertEqual(m.analyze(source(),now=NOW,fetch=wrong,pdf_text=mock_pages,previous=good)["verifiedPdfCount"],0)

    def test_checksum_mismatch_suppresses_all_excerpts(self):
        def wrong(url,limit):
            if url.startswith(m.ATTACHMENTS):return b"%PDF-1.4\n"+b"not correct"*120
            return mock_source(url,limit)
        result=m.analyze(source(),now=NOW,fetch=wrong,pdf_text=mock_pages)
        self.assertEqual(result["verifiedPdfCount"],0)
        self.assertEqual(result["verifiedPageExcerpts"],0)
        self.assertEqual(result["sourceQueriesFailed"],2)
        self.assertTrue(all(x["status"]=="official_metadata_or_attachment_error"
                            for x in result["reports"]))
        self.assertFalse(result["dividendPaymentToParentVerified"])

    def test_wrong_ifrs_parent_id_never_download_pdf(self):
        called=[]
        def fake(url,n):
            called.append(url)
            if url.startswith(m.API):
                return json.dumps({"id":int(url.removeprefix(m.API)),
                         "idUctovnejZavierky":9999,"pristupnostDat":"Verejné",
                         "prilohy":[]}).encode()
            raise AssertionError("unverified pdf accessed")
        d=m.analyze(source(),now=NOW,fetch=fake,pdf_text=mock_pages)
        self.assertEqual(d["verifiedPdfCount"],0)
        self.assertEqual(len(called),2)

    def test_missing_or_nonpublic_attachment_is_unverified_not_no_profit(self):
        def empty(url,limit):
            if url.startswith(m.API):
                return json.dumps({"id":int(url.removeprefix(m.API)),
                   "idUctovnejZavierky":m.IFRS[2024][0]
                     if url.endswith(str(m.IFRS[2024][1])) else m.IFRS[2025][0],
                   "pristupnostDat":"Verejné prílohy","prilohy":[
                     {"id":456789,"mimeType":"application/pdf",
                      "velkostPrilohy":1220}]}).encode()
            raise AssertionError("attachment has no government hash; cannot fetch")
        d=m.analyze(source(),now=NOW,fetch=empty)
        self.assertTrue(all(x["status"]=="official_pdf_attachment_missing_or_hash_unavailable"
                            for x in d["reports"]))
        self.assertFalse(d["dividendPaymentToParentVerified"])

    def test_wrong_slovak_sales_company_and_mismatched_report_do_not_enter(self):
        for field,value in (("ico","35942894"),("officialEntityId",12345),
                            ("companyIdentityVerified",False)):
            obj=source();obj[field]=value
            with self.assertRaises(ValueError):
                m.analyze(obj,now=NOW,fetch=mock_source,pdf_text=mock_pages)
        obj=source()
        obj["statements"][0]["reportIds"]=[12345]
        d=m.analyze(obj,now=NOW,fetch=mock_source,pdf_text=mock_pages)
        self.assertEqual(d["reportCount"],1)

    def test_scanned_pdf_no_searchable_text_is_not_no_dividends(self):
        d=m.analyze(source(),now=NOW,fetch=mock_source,pdf_text=lambda pdf:[""," \n"])
        self.assertEqual(d["verifiedPdfCount"],2)
        self.assertEqual(d["verifiedPageExcerpts"],0)
        self.assertEqual(d["reports"][0]["status"],
                         "verified_pdf_no_indexed_words_not_proof_of_no_dividend")

    def test_registry_failure_skips_step_keeps_previous_and_does_not_stop_pipeline_12_28(self):
        # 12-24·12-25 운영: RUZ 등기 조회 오류 → 이 단계가 예외로 멈춰 뒤 단계(NHTSA 원문·국내 리콜 화면·발행)까지 건너뜀
        import contextlib,io,tempfile
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"src.json";out=Path(d)/"out.json"
            src.write_text(json.dumps({"status":"official_slovak_registry_identity_and_filing_metadata","ico":"35876832",
                "companyIdentityVerified":False,"officialEntityId":None,
                "companyIdentityStatus":"official_source_error_or_exact_identity_unverified",
                "sourceErrors":["URLError"],"statements":[]}),encoding="utf-8")
            out.write_text('{"previous": true}\n',encoding="utf-8")
            buf=io.StringIO()
            argv=sys.argv
            sys.argv=["slovak_ifrs_primary_pages.py","--source",str(src),"--out",str(out)]
            try:
                with contextlib.redirect_stdout(buf):
                    m.main()   # 예외 없이 끝나야 뒤 단계가 돈다
            finally:
                sys.argv=argv
            self.assertEqual(out.read_text(encoding="utf-8"),'{"previous": true}\n')   # 직전 결과 그대로
            self.assertIn("::warning title=slovak-ifrs::슬로바키아 등기(RUZ) 원천 확인 실패(official_source_error_or_exact_identity_unverified · URLError)",buf.getvalue())
        # analyze()는 예전처럼 확인 안 된 발행 회사를 거절한다(원문을 받지 않음)
        obj=source();obj["companyIdentityVerified"]=False
        with self.assertRaises(ValueError):
            m.analyze(obj,now=NOW,fetch=mock_source,pdf_text=mock_pages)

    def test_download_url_not_user_constructible(self):
        for url in ("https://evil.example/attachment/1000",
                    "https://registeruz.sk/cruz-public/api/uctovny-vykaz?id=../../etc/passwd",
                    m.ATTACHMENTS+"../../private"):
            with self.assertRaises(ValueError):
                m.get_data(url,1000)

if __name__=="__main__":unittest.main()
