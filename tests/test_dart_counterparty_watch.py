"""타사 공시 속 출입처: 11-03 탐침 144~146 실제 원문 글자(국도화학 영업양수 결정 — ㈜LG화학 대산 BPA, 에스트래픽 영업양수결정 —
거래상대방 엘에스일렉트릭)로 판정·금액·맥락, 공급계약 계약상대 칸('기아 주식회사'), 같은 그룹 계열사 C, 출입처 자신의 공시 제외,
첫 실행 기준선, 본 접수번호 다시 안 읽기, 원문 실패는 다음 실행에 다시, 목록 실패는 미확인."""
import datetime as dt
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dart_counterparty_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 27, 13, 50, tzinfo=KST)
STYLE = "<style>.xforms * { font-family: 돋움체;} .xforms td { padding-left:0px; }</style>"
KUKDO = (f"<html><head>{STYLE}</head><body>국도화학/영업양수 결정(종속회사의 주요경영사항)/(2026.10.26)영업양수 결정(종속회사의 주요경영사항) "
         "종속회사인 ㈜국도인터내셔널 의 주요경영사항 신고 <table><tr><td>1. 양수영업</td><td>㈜LG화학 대산 BPA 생산 및 판매 사업일체</td></tr>"
         "<tr><td>2. 양수영업 주요내용</td><td>㈜LG화학 대산 공장을 통해 영위하는 BPA사업 및 그 운영에 필요한 자산 등</td></tr>"
         "<tr><td>3. 양수가액(원)</td><td>78,437,000,000</td></tr><tr><td>4. 양수목적</td><td>BPA 수급 안정성 확보 및 시장 변동성 대응 역량 강화</td></tr></table></body></html>")
STRAFFIC = ("<html><body>영업양수 결정 <table><tr><td>거래상대방</td><td>회사명(성명)</td><td>엘에스일렉트릭 주식회사</td></tr>"
            "<tr><td>자본금(원)</td><td>150,000,000,000</td></tr><tr><td>주요사업</td><td>전기회로 개폐, 보호장치 제조업</td></tr></table>"
            "8. 양수대금지급 1. 총 양수대금: 74,536,000,000원 2. 지급형태 : 현금</body></html>")
SUPPLY = ("<html><body>단일판매ㆍ공급계약체결 <table><tr><td>계약상대</td><td>기아 주식회사</td></tr><tr><td>계약금액(원)</td><td>62,000,000,000</td></tr>"
          "<tr><td>체결계약명</td><td>전기차 배터리팩 하우징 공급</td></tr></table></body></html>")
GLOVIS = ("<html><body>단일판매ㆍ공급계약체결 <table><tr><td>계약상대</td><td>현대자동차 주식회사</td></tr><tr><td>계약금액(원)</td><td>900,000,000,000</td></tr>"
          "</table></body></html>")
NOPE = "<html><body>단일판매ㆍ공급계약체결 <table><tr><td>계약상대</td><td>삼성전자 주식회사</td></tr></table> 주요 고객: 현대자동차</body></html>"


def z(markup):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as f:
        f.writestr("doc.xml", markup)
    return b.getvalue()


ROWS = [
    {"corp_name": "국도화학", "report_nm": "영업양수결정(종속회사의주요경영사항)", "rcept_no": "20261026800562", "rcept_dt": "20261026"},
    {"corp_name": "에스트래픽", "report_nm": "[기재정정]주요사항보고서(영업양수결정)", "rcept_no": "20261029000111", "rcept_dt": "20261029"},
    {"corp_name": "디와이오토", "report_nm": "단일판매ㆍ공급계약체결", "rcept_no": "20261027900001", "rcept_dt": "20261027"},
    {"corp_name": "현대글로비스", "report_nm": "단일판매ㆍ공급계약체결", "rcept_no": "20261027900002", "rcept_dt": "20261027"},
    {"corp_name": "아무개전자", "report_nm": "단일판매ㆍ공급계약체결", "rcept_no": "20261027900003", "rcept_dt": "20261027"},
    {"corp_name": "현대모비스", "report_nm": "단일판매ㆍ공급계약체결", "rcept_no": "20261027900004", "rcept_dt": "20261027"},   # 출입처 자신 — 뺀다
    {"corp_name": "어떤회사", "report_nm": "전환사채발행후만기전사채취득", "rcept_no": "20261027900005", "rcept_dt": "20261027"},  # 종류 제외
    {"corp_name": "어떤회사", "report_nm": "기업설명회(IR)개최(안내공시)", "rcept_no": "20261027900006", "rcept_dt": "20261027"},
]
DOCS = {"20261026800562": KUKDO, "20261029000111": STRAFFIC, "20261027900001": SUPPLY, "20261027900002": GLOVIS, "20261027900003": NOPE}


class R:
    def __init__(self, body=None, content=b"", status=200):
        self.body, self.content, self.status_code = body, content, status

    def json(self):
        return self.body


def fake(rows, docs=DOCS, fail_docs=(), fail_list=False):
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        calls.append((url, dict(params or {})))
        if url == w.LIST_API:
            if fail_list:
                raise type("ConnectTimeout", (Exception,), {})("x")
            return R({"status": "000", "total_page": 1, "list": rows} if params["pblntf_ty"] == "I" else {"status": "013"})
        rc = params["rcept_no"]
        if rc in fail_docs:
            raise type("ReadTimeout", (Exception,), {})("x")
        return R(content=z(docs[rc]))
    return get, calls


class Judge(unittest.TestCase):
    def test_real_texts(self):
        found, role, ctx, amount = w.judge(ROWS[0], [KUKDO])
        self.assertEqual((found, role, amount), (["LG화학"], "자산·영업·지분 거래 상대", 78437000000))
        self.assertIn("㈜LG화학 대산 BPA 생산 및 판매 사업일체", ctx)
        self.assertNotIn("xforms", ctx)
        found, role, ctx, amount = w.judge(ROWS[1], [STRAFFIC])
        self.assertEqual((found, role, amount), (["LS일렉트릭"], "자산·영업·지분 거래 상대", 74536000000))
        found, role, ctx, amount = w.judge(ROWS[2], [SUPPLY])
        self.assertEqual((found, role, amount), (["기아"], "공급계약 상대", 62000000000))
        self.assertIn("계약상대 기아 주식회사 · 계약명 전기차 배터리팩 하우징 공급", ctx)
        self.assertIsNone(w.judge(ROWS[4], [NOPE]))   # 계약상대는 다른 회사, 출입처는 회사 소개에만
        self.assertEqual(w.eok(78437000000), "약 784억원")
        self.assertEqual(w.eok(1250000000000), "약 1조2500억원")

    def test_named_counterparty_cell_comes_first_12_12(self):
        """12-12 운영: 여천NCC 영업양수(20261211000375)의 거래상대방은 DL케미칼(주)인데, 본문 '향후 회사구조개편' 문장에 나오는
        한화솔루션이 출입처 이름 표 순서로 먼저 잡혀 '한화솔루션이 거래 상대'로 떴다. 칸이 다른 회사면 거래 상대라고 하지 않는다."""
        row = {"corp_name": "여천NCC", "report_nm": "주요사항보고서(영업양수결정)", "rcept_no": "20261211000375", "rcept_dt": "20261211"}
        yncc = ("<html><body>영업양수 결정 <table><tr><td>1. 양수영업</td><td>디엘케미칼㈜의 폴리에틸렌(Polyethylene) 사업부</td></tr>"
                "<tr><td>3. 양수가액(원)</td><td>901,700,000,000</td></tr><tr><td>7. 거래상대방</td><td>회사명(성명)</td><td>DL케미칼(주)</td></tr>"
                "<tr><td>자본금(원)</td><td>50,284,295,000</td></tr></table> 18. 향후 회사구조개편에 관한 계획 향후 DL케미칼㈜, 한화솔루션㈜의 사업부문 "
                "현물출자 및 롯데케미칼㈜의 여수 사업부문 분할·합병 등을 통해 3개사가 공동으로 운영</body></html>")
        found, role, ctx, amount = w.judge(row, [yncc])
        self.assertEqual((found, role, amount), (["DL케미칼", "한화솔루션", "롯데케미칼"], "자산·영업·지분 거래 상대", 901700000000))
        self.assertIn("디엘케미칼㈜의 폴리에틸렌", ctx)
        other = yncc.replace("<td>DL케미칼(주)</td>", "<td>여천엔씨씨(주)</td>")
        found, role, _, _ = w.judge(dict(row, corp_name="DL"), [other])
        self.assertEqual(role, "거래 공시 본문에 이름(거래상대방은 다른 회사)")
        self.assertEqual(w.tier_of(role, 901700000000, False), "B")

    def test_excerpt_skips_cover_contact_lines_12_23(self):
        """12-23 kr_signals: 여천NCC 영업양수 발췌가 표지 연락처 '화) (02) 6370 - 5300 (홈페이지) http://… 작 성 책 임 자 …'로
        시작했다. 출입처 이름 앞 120자에 표지 연락처가 걸리면 그 뒤부터 보인다(이름 앞 본문은 그대로)."""
        row = {"corp_name": "여천NCC", "report_nm": "주요사항보고서(영업양수결정)", "rcept_no": "20261211000375", "rcept_dt": "20261211"}
        cover = ("<html><body>(전 화) (02) 6370 - 5300 (홈페이지) http://www.yncc.co.kr 작 성 책 임 자 : (직 책) 재경팀장 "
                 "(성 명) 이재령 (전 화) (02) 6370-5360 영업양수 결정 <table><tr><td>1. 양수영업</td><td>디엘케미칼㈜의 폴리에틸렌 사업부</td></tr>"
                 "<tr><td>3. 양수가액(원)</td><td>901,700,000,000</td></tr><tr><td>7. 거래상대방</td><td>회사명(성명)</td><td>DL케미칼(주)</td></tr>"
                 "</table></body></html>")
        found, _, ctx, _ = w.judge(row, [cover])
        self.assertEqual(found[0], "DL케미칼")
        self.assertTrue(ctx.lstrip().startswith("영업양수 결정 1. 양수영업 디엘케미칼"), ctx)
        for junk in ("6370", "홈페이지", "작 성", "재경팀장", "이재령"):
            self.assertNotIn(junk, ctx)
        plain_body = cover.replace("(전 화) (02) 6370 - 5300 (홈페이지) http://www.yncc.co.kr 작 성 책 임 자 : (직 책) 재경팀장 "
                                   "(성 명) 이재령 (전 화) (02) 6370-5360 ", "회사는 이사회에서 다음과 같이 결의함 ")
        _, _, ctx2, _ = w.judge(row, [plain_body])
        self.assertIn("회사는 이사회에서 다음과 같이 결의함 영업양수 결정", ctx2)

    def test_stored_cover_excerpt_is_tidied_12_24(self):
        """12-24 kr_signals: #2438 전에 저장된 여천NCC 영업양수 두 건의 발췌가 여전히 ' 화) (02) 6370 - 5300 (홈페이지) …'로 시작했다.
        저장된 발췌와 알림 글의 '원문 「…」'을 표지 뒤부터로 고치고, 표지로 시작하지 않는 발췌는 그대로 둔다."""
        old = (" 화) (02) 6370 - 5300 (홈페이지) http://www.yncc.co.kr 작 성 책 임 자 : (직 책) 재경팀장 (성 명) 이재령 (전 화) (02) 6370-5360 "
               "영업양수 결정 1. 양수영업 디엘케미칼㈜의 폴리에틸렌(Polyethylene) 사업부 2. 양수영업 주요내용 디엘케미칼㈜의 폴리에틸렌 사업부문")
        keep = "회사는 이사회에서 다음과 같이 결의함 영업양수 결정 1. 양수영업 디엘케미칼㈜의 폴리에틸렌 사업부 (전 화) (02) 6370-5360 담당"
        known = {"dcp:1": {"id": "dcp:1", "context": old}, "dcp:2": {"id": "dcp:2", "context": keep}}
        events = [{"id": "dcp:1", "text": f"여천NCC 공시 · 원문 「{old[:200]}」 · 상대 회사 공시"}]
        self.assertEqual(w.tidy_covers(known, events), 1)
        self.assertTrue(known["dcp:1"]["context"].startswith("영업양수 결정 1. 양수영업 디엘케미칼"), known["dcp:1"]["context"])
        self.assertIn("원문 「영업양수 결정 1. 양수영업", events[0]["text"])
        self.assertNotIn("6370", events[0]["text"])
        self.assertEqual(known["dcp:2"]["context"], keep)
        self.assertEqual(w.tidy_covers(known, events), 0)

    def test_stored_deal_is_rejudged_once_12_19(self):
        """12-19 04:30 kr_signals: 12-12 규칙 전에 저장된 여천NCC 영업양수(20261211000375)가 여전히 '→ 한화솔루션'으로 남아 있었다.
        접수 30일 안 '자산·영업·지분 거래 상대' 항목은 원문을 한 번 다시 읽어 출입처·역할을 다시 정하고(알림 글에도), 다음 실행엔 다시 안 연다."""
        yncc = ("<html><body>영업양수 결정 <table><tr><td>1. 양수영업</td><td>디엘케미칼㈜의 폴리에틸렌(Polyethylene) 사업부</td></tr>"
                "<tr><td>3. 양수가액(원)</td><td>901,700,000,000</td></tr><tr><td>7. 거래상대방</td><td>회사명(성명)</td><td>DL케미칼(주)</td></tr>"
                "<tr><td>자본금(원)</td><td>50,284,295,000</td></tr></table> 18. 향후 회사구조개편에 관한 계획 향후 DL케미칼㈜, 한화솔루션㈜의 사업부문 "
                "현물출자 및 롯데케미칼㈜의 여수 사업부문 분할·합병 등을 통해 3개사가 공동으로 운영</body></html>")
        dl = yncc.replace("<td>DL케미칼(주)</td>", "<td>여천엔씨씨(주)</td>")
        rec = {"id": "dcp:20261211000375", "company": "한화솔루션", "others": ["DL케미칼", "롯데케미칼"], "filer": "여천NCC",
               "report": "주요사항보고서(영업양수결정)", "rceptNo": "20261211000375", "date": "20261211", "role": "자산·영업·지분 거래 상대",
               "tier": "A", "context": "향후 DL케미칼㈜, 한화솔루션㈜의", "amount": 901700000000, "firstSeen": "2026-12-11T10:55:00+09:00"}
        rec2 = dict(rec, id="dcp:20261210800991", rceptNo="20261210800991", filer="DL", report="영업양도결정(종속회사의주요경영사항)", date="20261210",
                    firstSeen="2026-12-10T19:55:00+09:00")
        fresh = dict(rec, id="dcp:20261218000001", rceptNo="20261218000001", date="20261218", firstSeen="2026-12-18T10:55:00+09:00")
        old = dict(rec, id="dcp:20261101000001", rceptNo="20261101000001", date="20261101", firstSeen="2026-11-01T10:55:00+09:00")
        ev = {"id": rec["id"], "tier": "A", "kind": "타사 공시 · 자산·영업·지분 거래 상대", "company": "한화솔루션", "detectedAt": rec["firstSeen"],
              "text": "여천NCC 공시 「주요사항보고서(영업양수결정)」(20261211) — 한화솔루션이 자산·영업·지분 거래 상대 · 금액 901,700,000,000원(약 9,017억원) · 원문 「…」"}
        ev2 = dict(ev, id=rec2["id"], text="DL 공시 「영업양도결정(종속회사의주요경영사항)」(20261210) — 한화솔루션이 자산·영업·지분 거래 상대 · 원문 「…」")
        items = [rec, rec2, fresh, old]
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "items": items, "events": [ev, ev2],
                "seen": {x["rceptNo"]: x["date"] for x in items}}
        now = dt.datetime(2026, 12, 19, 10, 55, tzinfo=KST)
        get, calls = fake([], docs={rec["rceptNo"]: yncc, rec2["rceptNo"]: dl, fresh["rceptNo"]: yncc, old["rceptNo"]: yncc})
        doc = w.run(now, prev, key="k", get=get, sleep=lambda s: None)
        got = {x["id"]: x for x in doc["items"]}
        a = got[rec["id"]]
        self.assertEqual((a["company"], a["others"], a["role"], a["tier"]), ("DL케미칼", ["한화솔루션", "롯데케미칼"], "자산·영업·지분 거래 상대", "A"))
        self.assertEqual(a["reparty"]["company"], "한화솔루션")
        self.assertIn("디엘케미칼㈜의 폴리에틸렌", a["context"])
        b = got[rec2["id"]]
        self.assertEqual((b["role"], b["tier"]), ("거래 공시 본문에 이름(거래상대방은 다른 회사)", "B"))
        evs = {e["id"]: e for e in doc["events"]}
        self.assertIn("— DL케미칼이 자산·영업·지분 거래 상대 · 금액", evs[rec["id"]]["text"])
        self.assertEqual((evs[rec["id"]]["company"], evs[rec["id"]]["tier"]), ("DL케미칼", "A"))
        self.assertIn("— 한화솔루션이 거래 공시 본문에 이름(거래상대방은 다른 회사) · 원문", evs[rec2["id"]]["text"])
        self.assertEqual((evs[rec2["id"]]["tier"], evs[rec2["id"]]["kind"]), ("B", "타사 공시 · 거래 공시 본문에 이름(거래상대방은 다른 회사)"))
        # 사흘 안 항목은 출입처·역할만 고치고 등급은 그대로, 30일 넘은 항목은 열지 않는다
        self.assertEqual((got[fresh["id"]]["company"], got[fresh["id"]]["tier"]), ("DL케미칼", "A"))
        opened = {p["rcept_no"] for u, p in calls if u == w.DOC_API}
        self.assertNotIn(old["rceptNo"], opened)
        self.assertEqual(doc["counts"]["reparty"], 3)
        # 한 번만 — 다음 실행은 다시 열지 않는다
        get2, calls2 = fake([], docs={})
        w.run(now + dt.timedelta(hours=3), doc, key="k", get=get2, sleep=lambda s: None)
        self.assertFalse([p for u, p in calls2 if u == w.DOC_API])

    def test_business_suspension_is_not_a_deal_12_19(self):
        """12-19 kr_signals: 한국내화 「주요사항보고서(영업정지)」(20261217000378)가 '→ 현대제철 · 자산·영업·지분 거래 상대'로 떴다.
        영업정지 공시는 양수도가 아니다 — 역할을 '영업정지 공시에 이름'으로 적고 등급은 A 그대로. 저장된 항목도 원문 없이 이름만 고친다."""
        row = {"corp_name": "한국내화", "report_nm": "주요사항보고서(영업정지)", "rcept_no": "20261217000378", "rcept_dt": "20261217"}
        body = ("<html><body>3. 영업정지 내용 조업정비부문 고로 조업 축로 용역거래 종료 4. 영업정지사유 - 현대제철이 고로 조업 축로 용역거래를 "
                "2026년 12월 31일을 기점으로 더 이상 연장하지 않고 종료하기로 결정함</body></html>")
        found, role, ctx, amount = w.judge(row, [body])
        self.assertEqual((found, role), (["현대제철"], w.SUSPEND_ROLE))
        self.assertIn("고로 조업 축로 용역거래", ctx)
        self.assertEqual(w.tier_of(role, None, False), "A")
        # 양수도 제목이면 그대로 거래 상대
        self.assertEqual(w.judge(dict(row, report_nm="주요사항보고서(영업양도결정)"), [body])[1], "자산·영업·지분 거래 상대")
        rec = {"id": "dcp:20261217000378", "company": "현대제철", "others": [], "filer": "한국내화", "report": "주요사항보고서(영업정지)",
               "rceptNo": "20261217000378", "date": "20261217", "role": "자산·영업·지분 거래 상대", "tier": "A", "partyRead": True,
               "firstSeen": "2026-12-17T19:55:00+09:00"}
        deal = dict(rec, id="dcp:20261217000999", rceptNo="20261217000999", report="주요사항보고서(영업양수결정)")
        ev = {"id": rec["id"], "tier": "A", "kind": "타사 공시 · 자산·영업·지분 거래 상대", "company": "현대제철", "detectedAt": rec["firstSeen"],
              "text": "한국내화 공시 「주요사항보고서(영업정지)」(20261217) — 현대제철이 자산·영업·지분 거래 상대 · 원문 「…」"}
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "items": [rec, deal], "events": [ev],
                "seen": {rec["rceptNo"]: rec["date"], deal["rceptNo"]: deal["date"]}}
        get, calls = fake([], docs={})
        doc = w.run(dt.datetime(2026, 12, 21, 10, 55, tzinfo=KST), prev, key="k", get=get, sleep=lambda s: None)
        got = {x["id"]: x for x in doc["items"]}
        self.assertEqual((got[rec["id"]]["role"], got[rec["id"]]["tier"]), (w.SUSPEND_ROLE, "A"))
        self.assertEqual(got[deal["id"]]["role"], "자산·영업·지분 거래 상대")
        e = doc["events"][0]
        self.assertEqual(e["kind"], f"타사 공시 · {w.SUSPEND_ROLE}")
        self.assertIn(f"— 현대제철이 {w.SUSPEND_ROLE} · 원문", e["text"])
        self.assertFalse([p for u, p in calls if u == w.DOC_API and p.get("rcept_no") == rec["rceptNo"]])

    def test_stake_filing_reads_the_issuer_cell_12_19(self):
        """12-19 kr_signals: DL 타법인주식및출자증권취득결정(20261210800995, 발행회사 여천NCC(주))이 '→ 한화솔루션 · 자산·영업·지분 거래 상대'로
        떴다 — 한화솔루션은 기타 칸에 공동 출자자로만 나온다. 발행회사 칸이 다른 회사면 본문에 이름(B), 출입처면 그 회사가 맨 앞(A),
        출입처가 판 쪽(양도인·'~로부터')으로 적혔으면 거래 상대 그대로. 이미 다시 읽힌(12-12 규칙) 저장 항목도 한 번 더 읽는다."""
        row = {"corp_name": "DL", "report_nm": "타법인주식및출자증권취득결정(자회사의 주요경영사항)", "rcept_no": "20261210800995", "rcept_dt": "20261210"}
        body = ("<html><body>타법인 주식 및 출자증권 취득결정 자회사인 DL케미칼(주) 의 주요경영사항신고 <table><tr><td>1. 발행회사</td><td>회사명</td>"
                "<td>여천NCC(주)</td></tr><tr><td>국적</td><td>대한민국</td><td>대표자</td><td>지병섭, 김명헌</td></tr>"
                "<tr><td>2. 취득내역</td><td>취득금액(원)</td><td>1,174,200,000,000</td></tr></table> 13. 기타 투자판단과 관련한 중요사항 - "
                "한화솔루션(주)도 현금 및 이전대상 사업을 여천NCC(주)에 출자하며, 이후 롯데케미칼(주) 여수공장 사업부문 물적분할 신설회사를 흡수합병</body></html>")
        found, role, _, amount = w.judge(row, [body])
        self.assertEqual(role, w.ISSUER_ROLE)
        self.assertEqual((amount, w.tier_of(role, amount, False)), (1174200000000, "B"))
        # 발행회사가 출입처면 그 회사 지분 거래 — 맨 앞, A
        beat = body.replace("<td>여천NCC(주)</td>", "<td>롯데케미칼(주)</td>")
        found, role, _, _ = w.judge(row, [beat])
        self.assertEqual((found[0], role), ("롯데케미칼", "자산·영업·지분 거래 상대"))
        # 출입처가 판 쪽이면 거래 상대 그대로
        sold = body.replace("한화솔루션(주)도 현금 및 이전대상 사업을", "취득방법: 한화솔루션(주)로부터 구주 매입,")
        self.assertEqual(w.judge(row, [sold])[1], "자산·영업·지분 거래 상대")
        jv = body.replace("한화솔루션(주)도 현금 및 이전대상 사업을", "한화솔루션(주)과의 합작법인으로")
        self.assertEqual(w.judge(row, [jv])[1], "자산·영업·지분 거래 상대")
        rec = {"id": "dcp:20261210800995", "company": "한화솔루션", "others": ["DL케미칼", "롯데케미칼"], "filer": "DL", "report": row["report_nm"],
               "rceptNo": row["rcept_no"], "date": "20261210", "role": "자산·영업·지분 거래 상대", "tier": "A", "partyRead": True,
               "amount": 1174200000000, "firstSeen": "2026-12-10T19:55:00+09:00"}
        ev = {"id": rec["id"], "tier": "A", "kind": "타사 공시 · 자산·영업·지분 거래 상대", "company": "한화솔루션", "detectedAt": rec["firstSeen"],
              "text": "DL 공시 「타법인주식및출자증권취득결정(자회사의 주요경영사항)」(20261210) — 한화솔루션이 자산·영업·지분 거래 상대 · 원문 「…」"}
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "items": [rec], "events": [ev], "seen": {rec["rceptNo"]: rec["date"]}}
        now = dt.datetime(2026, 12, 21, 10, 55, tzinfo=KST)
        get, calls = fake([], docs={rec["rceptNo"]: body})
        doc = w.run(now, prev, key="k", get=get, sleep=lambda s: None)
        a = doc["items"][0]
        self.assertEqual((a["role"], a["tier"], a["issuerRead"]), (w.ISSUER_ROLE, "B", True))
        self.assertIn(f"— 한화솔루션이 {w.ISSUER_ROLE} · 원문", doc["events"][0]["text"])
        get2, calls2 = fake([], docs={})
        w.run(now + dt.timedelta(hours=3), doc, key="k", get=get2, sleep=lambda s: None)
        self.assertFalse([p for u, p in calls2 if u == w.DOC_API])

    def test_name_rules(self):
        self.assertEqual(w.beats_in("주식회사 포스코퓨처엠"), [])
        self.assertEqual(w.beats_in("㈜포스코 광양제철소"), ["포스코"])
        self.assertEqual(w.beats_in("현대자동차써비스"), [])
        self.assertEqual(w.beats_in("기아대책"), [])
        self.assertEqual(w.beats_in("기아", loose=True), ["기아"])
        # DART 회사명(11-03 탐침 147) — 출입처 자신의 공시로 알아본다
        self.assertEqual(w.beats_in("S-Oil"), ["S-OIL"])
        self.assertEqual(w.beats_in("POSCO홀딩스"), ["포스코홀딩스"])
        self.assertEqual(w.beats_in("LS ELECTRIC"), ["LS일렉트릭"])
        self.assertEqual(w.beats_in("POSCO International"), [])
        self.assertFalse(w.KIND.search("영업(잠정)실적(공정공시)") and not w.SKIP_KIND.search("영업(잠정)실적(공정공시)"))


def sgc(before, after, mys_before="108,152,530,696", mys_after="189,474,534,587"):
    """SGC E&C 20261130901061 [기재정정]단일판매ㆍ공급계약(12-01 source_document·탐침으로 본 구조): 정정 표 항목 칸이 <br>로 쌓인 4줄,
    전·후 칸 각 3줄, 기타 칸에 말레이시아 법인 계약분. 그 뒤 본문 표(계약상대방 OCI TOKUYAMA …)."""
    fix = ("<table><tr><td>정정일자</td><td>2026-11-30</td></tr><tr><td>3. 정정사유</td><td>계약금액 변경</td></tr>"
           "<tr><td>4. 정정사항</td></tr><tr><td>정정항목</td><td>정정전</td><td>정정후</td></tr>"
           f"<tr><td><span>2. 계약내역<br/>확정 계약금액<br/>계약금액 총액(원)<br/>매출액 대비(%)</span></td><td><span>{before}<br/>{before}<br/>8.4%</span></td>"
           f"<td><span>{after}<br/>{after}<br/>10.6%</span></td></tr>"
           f"<tr><td>9. 기타 투자판단에 참고할 사항</td><td>2.본 건은 …<br/>- 본사 계약분 : {before}원<br/>- 말레이시아 법인 계약분 : {mys_before}원</td>"
           f"<td>2.본 건은 …<br/>- 본사 계약분 : {after}원<br/>- 말레이시아 법인 계약분 : {mys_after}원</td></tr></table>")
    body = ("<table><tr><td>1. 판매ㆍ공급계약 내용</td><td>OTSM OT1 (반도체 Grade 폴리실리콘 생산공장 건설)</td></tr>"
            f"<tr><td>2. 계약내역</td><td>확정 계약금액</td><td>{after}</td></tr><tr><td>계약금액 총액(원)</td><td>{after}</td></tr>"
            "<tr><td>3. 계약상대방</td><td>OCI TOKUYAMA SEMICONDUCTOR MATERIALS Sdn. Bhd.</td></tr>"
            "<tr><td>- 주요사업</td><td>반도체용 폴리실리콘 생산</td></tr></table>")
    return f"<html><body>단일판매ㆍ공급계약체결(자율공시) 정정신고(보고) {fix}{body}</body></html>"


class Correction(unittest.TestCase):
    def test_correction_rows_and_tier_12_01(self):
        row = {"corp_name": "SGC E&C", "report_nm": "[기재정정]단일판매ㆍ공급계약체결(자율공시)", "rcept_no": "20261130901061", "rcept_dt": "20261130"}
        small = dict(row, rcept_no="20261130901062")
        docs = {"20261130901061": sgc("101,433,466,057", "128,764,176,527"),
                "20261130901062": sgc("101,433,466,057", "103,000,000,000", "108,152,530,696", "108,152,530,696")}
        get, _ = fake([], docs=docs)
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None)
        get2, _ = fake([row, small], docs=docs)
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, key="k", get=get2, sleep=lambda s: None)
        ev = {e["id"]: e for e in doc2["events"]}
        big = ev["dcp:20261130901061"]
        # 12-20: 계약상대 OCI TOKUYAMA는 OCI홀딩스·도쿠야마 합작사 — OCI(주)가 아니라 OCI홀딩스
        self.assertEqual((big["company"], big["tier"]), ("OCI홀딩스", "A"))   # 큰 변경(+26.9%)이라 A 그대로
        self.assertIn("금액 128,764,176,527원(약 1,287억원) · 정정: 계약금액 총액 1,014억→1,288억(+26.9%) · 매출액 대비 8.4%→10.6% · "
                      "말레이시아 법인 계약분 108,152,530,696원→189,474,534,587원 · 큰 변경: 계약금액 총액 +27%", big["text"])
        low = ev["dcp:20261130901062"]
        self.assertEqual(low["tier"], "B")   # 1,030억(≥500억 A)이지만 정정 +1.5%뿐 — B로
        self.assertIn("큰 변경 없음(금액 ±10%·기간 90일 미만)", low["text"])
        items = {x["id"]: x for x in doc2["items"]}
        self.assertTrue(items["dcp:20261130901061"]["correction"].startswith("정정: 계약금액 총액 1,014억→1,288억"))

    def test_oci_holdings_subsidiaries_are_not_oci_12_20(self):
        # 12-20 kr_signals: SGC E&C 20261130901061 계약상대 OCI TOKUYAMA(OCI홀딩스 말레이시아 합작사)가 '→ OCI'로 떴다
        self.assertEqual(w.beats_in("OCI TOKUYAMA SEMICONDUCTOR MATERIALS Sdn. Bhd."), ["OCI홀딩스"])
        self.assertEqual(w.beats_in("OCI TerraSus Sdn. Bhd."), ["OCI홀딩스"])
        self.assertEqual(w.beats_in("오씨아이홀딩스 주식회사"), ["OCI홀딩스"])
        self.assertEqual(w.beats_in("OCI Holdings Co., Ltd."), ["OCI홀딩스"])
        # OCI(주) 자신은 그대로
        self.assertEqual(w.beats_in("오씨아이 주식회사"), ["OCI"])
        self.assertEqual(w.beats_in("OCI(주)"), ["OCI"])

    def test_stored_correction_is_reread_once_12_01(self):
        # #1308 전에 저장된 정정 공시(12-01 08:45 SGC E&C → OCI, 정정 줄 없음): 한 번 다시 읽어 항목·알림 글에 정정 줄, 등급은 그대로
        rec = {"id": "dcp:20261130901061", "company": "OCI", "filer": "SGC E&C", "report": "[기재정정]단일판매ㆍ공급계약체결(자율공시)", "rceptNo": "20261130901061",
               "date": "20261130", "role": "공급계약 상대", "tier": "A", "context": "계약상대 OCI TOKUYAMA", "amount": 128764176527, "firstSeen": "2026-12-01T08:45:00+09:00"}
        ev = {"id": rec["id"], "tier": "A", "detectedAt": "2026-12-01T08:45:00+09:00",
              "text": "SGC E&C 공시 「[기재정정]단일판매ㆍ공급계약체결(자율공시)」(20261130) — OCI이(가) 공급계약 상대 · 금액 128,764,176,527원(약 1,287억원) · 원문 「계약상대 OCI TOKUYAMA」 · 상대 회사 공시"}
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "items": [rec], "events": [ev], "seen": {rec["rceptNo"]: "20261130"}}
        now = dt.datetime(2026, 12, 1, 12, 20, tzinfo=KST)
        get, calls = fake([], docs={"20261130901061": sgc("101,433,466,057", "128,764,176,527")})
        doc = w.run(now, prev, key="k", get=get, sleep=lambda s: None)
        item = {x["id"]: x for x in doc["items"]}["dcp:20261130901061"]
        self.assertTrue(item["correction"].startswith("정정: 계약금액 총액 1,014억→1,288억(+26.9%)"))
        self.assertEqual(item["tier"], "A")
        text = {e["id"]: e for e in doc["events"]}["dcp:20261130901061"]["text"]
        self.assertIn("금액 128,764,176,527원(약 1,287억원) · 정정: 계약금액 총액 1,014억→1,288억(+26.9%)", text)
        self.assertIn("큰 변경: 계약금액 총액 +27% · 원문 「계약상대 OCI TOKUYAMA」", text)
        # 한 번만 — 다음 실행은 다시 열지 않는다
        get2, calls2 = fake([], docs={})
        w.run(now + dt.timedelta(hours=3), doc, key="k", get=get2, sleep=lambda s: None)
        self.assertFalse([p for u, p in calls2 if u == w.DOC_API])

    def test_old_correction_is_reread_and_retiered_12_01(self):
        # 12-01: 사흘 넘은 정정(레이더 창은 지났고 kr_signals 거래상대 목록에만 남은 것)도 30일 안이면 정정 줄을 붙이고,
        # 큰 변경이 없으면 새 항목과 같은 규칙으로 한 단계 내린다(이벤트 등급도). 사흘 안 항목은 등급 그대로(위 시험)
        rec = {"id": "dcp:20261124901061", "company": "OCI", "filer": "SGC E&C", "report": "[기재정정]단일판매ㆍ공급계약체결(자율공시)", "rceptNo": "20261124901061",
               "date": "20261124", "role": "공급계약 상대", "tier": "A", "context": "계약상대 OCI TOKUYAMA", "amount": 103000000000, "firstSeen": "2026-11-24T18:45:00+09:00"}
        ev = {"id": rec["id"], "tier": "A", "detectedAt": "2026-11-24T18:45:00+09:00", "text": "SGC E&C 공시 … · 원문 「계약상대 OCI TOKUYAMA」"}
        prev = {"schema": w.SCHEMA, "baselineAt": "2026-11-01T00:00:00+09:00", "items": [rec], "events": [ev], "seen": {rec["rceptNo"]: "20261124"}}
        now = dt.datetime(2026, 12, 1, 13, 50, tzinfo=KST)
        get, _ = fake([], docs={"20261124901061": sgc("101,433,466,057", "103,000,000,000", "108,152,530,696", "108,152,530,696")})
        doc = w.run(now, prev, key="k", get=get, sleep=lambda s: None)
        item = {x["id"]: x for x in doc["items"]}[rec["id"]]
        self.assertEqual((item["tier"], item["retiered"]), ("B", "A"))
        self.assertIn("큰 변경 없음", item["correction"])
        self.assertEqual({e["id"]: e for e in doc["events"]}[rec["id"]]["tier"], "B")
        # 30일보다 오래된 정정은 다시 열지 않는다
        old = dict(rec, id="dcp:20261020901061", rceptNo="20261020901061", date="20261020")
        get2, calls2 = fake([], docs={"20261020901061": sgc("1", "2")})
        w.run(now, dict(prev, items=[old], events=[], seen={old["rceptNo"]: "20261020"}), key="k", get=get2, sleep=lambda s: None)
        self.assertFalse([p for u, p in calls2 if u == w.DOC_API])

    def test_correction_without_table_keeps_tier(self):
        note, fix = w.correction_of({"report_nm": "[기재정정]주요사항보고서(영업양수결정)"}, [STRAFFIC])
        self.assertEqual((note, fix), ("정정 — 바뀐 항목 표 못 읽음(원문 확인)", None))
        self.assertEqual(w.correction_of({"report_nm": "단일판매ㆍ공급계약체결"}, [SUPPLY]), (None, None))


class Run(unittest.TestCase):
    def test_baseline_then_events_and_seen(self):
        get, calls = fake(ROWS[:1])
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None)
        self.assertEqual((doc["status"], doc["events"]), ("complete", []))
        self.assertEqual([(x["company"], x["tier"], x.get("baseline")) for x in doc["items"]], [("LG화학", "A", True)])
        get2, calls2 = fake(ROWS)
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, key="k", get=get2, sleep=lambda s: None)
        opened = [p["rcept_no"] for u, p in calls2 if u == w.DOC_API]
        self.assertNotIn("20261026800562", opened)            # 본 접수번호는 다시 안 읽음
        self.assertNotIn("20261027900004", opened)            # 출입처 자신의 공시
        self.assertNotIn("20261027900005", opened)            # 종류 제외
        ev = {e["id"]: e for e in doc2["events"]}
        self.assertEqual(sorted((e["company"], e["tier"]) for e in ev.values()), [("LS일렉트릭", "A"), ("기아", "A")])
        st = ev["dcp:20261029000111"]
        self.assertEqual(st["kind"], "타사 공시 · 자산·영업·지분 거래 상대")
        self.assertEqual([w.subject_josa(x) for x in ("두산에너빌리티", "LG화학", "LS일렉트릭", "S-OIL")], ["두산에너빌리티가", "LG화학이", "LS일렉트릭이", "S-OIL이(가)"])   # 11-23
        self.assertIn("에스트래픽 공시 「[기재정정]주요사항보고서(영업양수결정)」(20261029) — LS일렉트릭이 자산·영업·지분 거래 상대 · 금액 74,536,000,000원(약 745억원)", st["text"])
        self.assertIn("상대 회사 공시(출입처 공시 아님)", st["text"])
        self.assertEqual(st["url"], "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261029000111")
        glovis = [x for x in doc2["items"] if x["filer"] == "현대글로비스"][0]
        self.assertEqual((glovis["tier"], glovis["sameGroup"]), ("C", True))   # 같은 그룹 — 참고, 이벤트 없음
        self.assertNotIn("dcp:20261027900002", ev)
        self.assertNotIn("note", doc2["checks"][1])
        # 11-23: 새 후보가 없는 실행의 원문 0줄은 사유를 적는다(조용한 0건 '형식 변경 의심'에서 빠지게)
        get3, _ = fake(ROWS)
        doc3 = w.run(NOW + dt.timedelta(hours=6), doc2, key="k", get=get3, sleep=lambda s: None)
        self.assertEqual((doc3["checks"][1]["returned"], doc3["checks"][1]["note"]), (0, "새로 열어 볼 후보 공시 없음(공시검색 8건 중 거래·계약 종류의 새 공시 0건)"))
        self.assertNotIn("note", doc3["checks"][0])

    def test_rest_window_runs_are_not_counted_by_quiet_zero_watch(self):
        # 11-23: 토요일 03:52 늦은 예약 실행·월요일 02:54 push 실행(목록 1줄)이 '형식 변경 의심'으로 견줘졌다
        sat = dt.datetime(2026, 11, 21, 3, 52, tzinfo=KST)
        mon_early = dt.datetime(2026, 11, 23, 2, 54, tzinfo=KST)
        mon_work = dt.datetime(2026, 11, 23, 10, 50, tzinfo=KST)
        tue_early = dt.datetime(2026, 11, 24, 2, 54, tzinfo=KST)
        self.assertEqual([w.rest_window(t, frozenset()) for t in (sat, mon_early, mon_work, tue_early)], [True, True, False, False])
        self.assertTrue(w.rest_window(dt.datetime(2026, 12, 26, 3, 0, tzinfo=KST), frozenset({"2026-12-25"})))   # 공휴일 다음 날 새벽
        get, _ = fake(ROWS[:1])
        doc = w.run(mon_early, None, key="k", get=get, sleep=lambda s: None, holidays=frozenset())
        self.assertEqual([c.get("restDay") for c in doc["checks"]], [True, True])
        doc2 = w.run(mon_work, doc, key="k", get=get, sleep=lambda s: None, holidays=frozenset())
        self.assertEqual([c.get("restDay") for c in doc2["checks"]], [None, None])

    def test_failures(self):
        get, _ = fake(ROWS[:1])
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None)
        get2, _ = fake(ROWS[:3], fail_docs=("20261029000111",))
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, key="k", get=get2, sleep=lambda s: None)
        self.assertNotIn("20261029000111", doc2["seen"])      # 원문 실패는 다음 실행에 다시
        self.assertEqual(doc2["status"], "partial")
        get3, _ = fake(ROWS, fail_list=True)
        self.assertEqual(w.run(NOW, doc, key="k", get=get3, sleep=lambda s: None)["status"], "failed")
        self.assertEqual(w.run(NOW, None, key="", get=get3, sleep=lambda s: None)["checks"][0]["status"], "not_configured")

    def test_document_failure_reasons_are_counted(self):
        # 11-27 운영: 후보 29건 중 23건 '원문 읽기 실패' — 응답 코드를 건수로 적는다(키·본문은 안 적음)
        rows = ROWS[:5]
        answers = {"20261029000111": R(content=rb'{"status":"014","message":"\ud30c\uc77c\uc774 \uc874\uc7ac\ud558\uc9c0 \uc54a\uc2b5\ub2c8\ub2e4."}'),
                   "20261027900001": R(content="<result><status>014</status><message>파일이 존재하지 않습니다.</message></result>".encode()),
                   "20261027900002": R(content=b"", status=503),
                   "20261027900003": R(content="<result><status>020</status></result>".encode())}
        def get(url, params=None, headers=None, timeout=None):
            if url == w.LIST_API:
                return R({"status": "000", "total_page": 1, "list": rows} if params["pblntf_ty"] == "I" else {"status": "013"})
            return answers.get(params["rcept_no"]) or R(content=z(DOCS[params["rcept_no"]]))
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None)
        check = doc["checks"][1]
        # 11-30: 'DART 014 파일 없음'(세 번 전)은 실패가 아니라 대기(pending·pendingWhy) — 다른 실패만 '원문 읽기 실패'
        self.assertEqual((check["status"], check["error"]), ("partial", "원문 읽기 실패 2건(DART 020 요청 제한 초과 1 · HTTP 503 1)"))
        self.assertEqual((check["pending"], check["notReady"]), (2, 2))
        self.assertIn("아직 파일을 안 줌", check["pendingWhy"])
        self.assertEqual(sorted(doc["seen"]), ["20261026800562"])       # 실패한 공시는 다음 실행에 다시
        self.assertEqual(w.doc_error_reason(200, b"<html>oops</html>"), "ZIP 아닌 응답")
        self.assertEqual(w.doc_error_reason(200, b""), "빈 응답")
        self.assertEqual(w.doc_error_reason(200, b'{"status":"999"}'), "DART 999")

    def test_documents_the_api_never_serves_stop_after_tries_and_are_kept_as_titles(self):
        # 11-27 운영: 후보 24건 중 16건이 실행마다 'DART 014 파일 없음' — 같은 접수번호를 계속 다시 불렀다
        rows = ROWS[:3]
        no_doc = R(content="<result><status>014</status><message>파일이 존재하지 않습니다.</message></result>".encode())
        flaky = {"n": 0}
        def get(url, params=None, headers=None, timeout=None):
            if url == w.LIST_API:
                return R({"status": "000", "total_page": 1, "list": rows} if params["pblntf_ty"] == "I" else {"status": "013"})
            rc = params["rcept_no"]
            if rc == "20261029000111":
                return no_doc
            if rc == "20261027900001":
                flaky["n"] += 1
                return R(content=b"", status=503) if flaky["n"] <= 3 else R(content=z(DOCS[rc]))
            return R(content=z(DOCS[rc]))
        doc = None
        for i in range(w.NO_DOC_TRIES):
            doc = w.run(NOW + dt.timedelta(hours=12 * i), doc, key="k", get=get, sleep=lambda s: None)   # 11-30: 첫 '파일 없음'에서 하루(NO_DOC_SPAN_H)
            if i < w.NO_DOC_TRIES - 1:
                self.assertEqual((doc["docFails"]["20261029000111"]["n"], doc["checks"][1]["status"]), (i + 1, "partial"))
                self.assertNotIn("20261029000111", doc["seen"])
        self.assertIn("20261029000111", doc["seen"])          # 세 번째 '파일 없음'에서 그만 부른다
        self.assertNotIn("20261029000111", doc["docFails"])
        self.assertEqual([(u["rceptNo"], u["filer"], u["reason"], u["tries"]) for u in doc["unreadable"]], [("20261029000111", "에스트래픽", "DART 014 파일 없음", 3)])
        self.assertEqual(doc["checks"][1]["unreadable"], 1)
        self.assertIn("더 부르지 않음", doc["checks"][1]["note"])
        # 다른 실패(HTTP 503)는 횟수에 안 들고 계속 다시 본다 — 세 번째 실행까지 실패, 네 번째에 읽힘
        self.assertNotIn("20261027900001", doc["seen"])
        doc = w.run(NOW + dt.timedelta(hours=36), doc, key="k", get=get, sleep=lambda s: None)
        self.assertIn("20261027900001", doc["seen"])
        self.assertEqual((doc["docFails"], doc["checks"][1]["status"]), ({}, "ok"))
        self.assertEqual(len(doc["unreadable"]), 1)                # 남긴 제목은 보관 기간 동안 그대로

    def test_quick_push_runs_do_not_use_up_no_doc_tries_11_30(self):
        # 11-30 11:02~11:15: push 실행 네 번이 25분 안에 돌아 새 공시 4건이 '세 번 파일 없음'으로 제목만 남았다
        rows = ROWS[:2]
        no_doc = R(content="<result><status>014</status></result>".encode())
        ready = {"v": False}
        def get(url, params=None, headers=None, timeout=None):
            if url == w.LIST_API:
                return R({"status": "000", "total_page": 1, "list": rows} if params["pblntf_ty"] == "I" else {"status": "013"})
            if params["rcept_no"] == rows[0]["rcept_no"] and not ready["v"]:
                return no_doc
            return R(content=z(DOCS[params["rcept_no"]]))
        doc = None
        for i in range(4):                                   # 5분 간격 네 번
            doc = w.run(NOW + dt.timedelta(minutes=5 * i), doc, key="k", get=get, sleep=lambda s: None)
        self.assertEqual((doc["docFails"][rows[0]["rcept_no"]]["n"], doc.get("unreadable")), (4, []))
        self.assertNotIn(rows[0]["rcept_no"], doc["seen"])
        mid = w.run(NOW + dt.timedelta(hours=6), doc, key="k", get=get, sleep=lambda s: None)   # 6시간(11-30 전 기준)으로는 아직 대기
        self.assertEqual((mid.get("unreadable"), mid["docFails"][rows[0]["rcept_no"]]["n"]), ([], 5))
        later = w.run(NOW + dt.timedelta(hours=24), mid, key="k", get=get, sleep=lambda s: None)   # 첫 '파일 없음'에서 하루
        self.assertEqual([u["rceptNo"] for u in later["unreadable"]], [rows[0]["rcept_no"]])
        # 11-30 6시간 규칙으로 일찍 그만 부른 기록(firstAt에서 6시간 뒤 at)은 한 번 되살린다
        early = {**mid, "unreadable": [{"rceptNo": rows[0]["rcept_no"], "report": rows[0]["report_nm"], "date": rows[0]["rcept_dt"], "tries": 3,
                                        "firstAt": NOW.isoformat(timespec="seconds"), "at": (NOW + dt.timedelta(hours=6)).isoformat(timespec="seconds")}],
                 "docFails": {}, "seen": {k: v for k, v in mid["seen"].items() if k != rows[0]["rcept_no"]}}
        again = w.run(NOW + dt.timedelta(hours=9), early, key="k", get=get, sleep=lambda s: None)
        self.assertEqual(again.get("unreadable"), [])
        self.assertIn(rows[0]["rcept_no"], again["docFails"])
        # 시간 조건 전 기록(firstAt 없음)으로 하루 안에 그만 부른 공시는 한 번 되살려 다시 본다 — 첨부정정·창에서 빠진 것은 그대로
        old = {**later, "unreadable": [{k: v for k, v in later["unreadable"][0].items() if k != "firstAt"},
                                       {"rceptNo": "x1", "report": "[첨부정정]주요사항보고서", "date": rows[0]["rcept_dt"], "tries": 3, "at": later["generatedAt"]}]}
        ready["v"] = True
        back = w.run(NOW + dt.timedelta(hours=7), old, key="k", get=get, sleep=lambda s: None)
        self.assertIn(rows[0]["rcept_no"], back["seen"])
        self.assertEqual([u["rceptNo"] for u in back["unreadable"]], ["x1"])
        # 11-30: '파일 없음' 뒤 읽힌 공시의 걸린 시간을 센다(기준 시간을 맞추는 근거)
        doc2 = None
        ready["v"] = False
        doc2 = w.run(NOW, None, key="k", get=get, sleep=lambda s: None)
        doc2 = w.run(NOW + dt.timedelta(hours=1), {**doc2, "baselineAt": doc2["generatedAt"]}, key="k", get=get, sleep=lambda s: None)
        self.assertNotIn("lateRead", doc2["counts"])
        ready["v"] = True
        doc3 = w.run(NOW + dt.timedelta(hours=4), doc2, key="k", get=get, sleep=lambda s: None)
        self.assertEqual((doc3["counts"]["lateRead"], doc3["counts"]["lateReadMaxH"]), (1, 4.0))
        self.assertGreaterEqual(back["counts"]["opened"], 1)

    def test_window_reaches_back_to_the_last_weekday_11_30(self):
        # 11-30(월) 10:50: 창이 일·월이라 목록 18줄(금요일 476줄) — '형식 변경 의심(급감)', 금요일 19:50 뒤 공시도 창 밖이었다
        mon = dt.datetime(2026, 11, 30, 10, 50, tzinfo=KST)
        self.assertEqual(w.window_start(mon, frozenset()), dt.date(2026, 11, 27))                       # 금요일부터
        self.assertEqual(w.window_start(mon + dt.timedelta(days=1), frozenset()), dt.date(2026, 11, 30))   # 화요일은 어제부터
        self.assertEqual(w.window_start(mon + dt.timedelta(days=1), frozenset({"2026-11-30"})), dt.date(2026, 11, 27))   # 월요일 공휴일
        get, calls = fake(ROWS[:1])
        w.run(mon, None, key="k", get=get, sleep=lambda s: None, holidays=frozenset())
        self.assertEqual({c[1]["bgn_de"] for c in calls if c[0] == w.LIST_API}, {"20261127"})
        # 원문 대기(파일 없음, 세 번 전)만 남은 실행도 전체 상태는 partial
        no_doc = R(content="<result><status>014</status></result>".encode())
        g2 = lambda url, params=None, headers=None, timeout=None: (get(url, params) if url == w.LIST_API else no_doc)
        self.assertEqual(w.run(NOW, None, key="k", get=g2, sleep=lambda s: None)["status"], "partial")

    def test_attachment_only_corrections_stop_at_first_no_doc_11_30(self):
        # 11-30 운영: 세 번 '파일 없음'으로 그만 부른 공시 5건이 모두 [첨부정정] — 그동안 실행마다 '공시 원문 일부 실패'가 이어졌다
        rows = [dict(ROWS[0], report_nm="[첨부정정]주요사항보고서(유형자산양도결정)"), ROWS[1]]
        no_doc = R(content="<result><status>014</status></result>".encode())
        def get(url, params=None, headers=None, timeout=None):
            if url == w.LIST_API:
                return R({"status": "000", "total_page": 1, "list": rows} if params["pblntf_ty"] == "I" else {"status": "013"})
            return no_doc if params["rcept_no"] == rows[0]["rcept_no"] else R(content=z(DOCS[params["rcept_no"]]))
        doc = w.run(NOW, None, key="k", get=get, sleep=lambda s: None)
        self.assertEqual((doc["checks"][1]["status"], doc["checks"][1]["unreadable"], doc["docFails"]), ("ok", 1, {}))
        self.assertEqual([(u["rceptNo"], u["tries"], u.get("attachOnly")) for u in doc["unreadable"]], [(rows[0]["rcept_no"], 1, True)])
        self.assertIn(rows[0]["rcept_no"], doc["seen"])
        self.assertIn("[첨부정정]", doc["checks"][1]["note"])
        # 11-30: 다른 공시의 '파일 없음'만 남은 실행은 실패가 아니라 대기 — 오류 없이 pending(수집 상태 '원문 대기', 연속 실패에 안 셈)
        rows2 = [dict(ROWS[0], report_nm="단일판매ㆍ공급계약체결"), ROWS[1]]
        get2 = lambda url, params=None, headers=None, timeout=None: (R({"status": "000", "total_page": 1, "list": rows2} if params["pblntf_ty"] == "I" else {"status": "013"})
                                                                    if url == w.LIST_API else no_doc if params["rcept_no"] == rows2[0]["rcept_no"] else R(content=z(DOCS[params["rcept_no"]])))
        c = w.run(NOW, None, key="k", get=get2, sleep=lambda s: None)["checks"][1]
        self.assertEqual((c["status"], c.get("error"), c["pending"], c["notReady"]), ("partial", None, 1, 1))
        # 다른 실패(HTTP 503)는 첨부정정이어도 횟수에 안 들고 다시 본다
        flaky = lambda url, params=None, headers=None, timeout=None: (get(url, params) if url == w.LIST_API else R(content=b"", status=503))
        doc2 = w.run(NOW, None, key="k", get=flaky, sleep=lambda s: None)
        self.assertEqual((doc2["checks"][1]["status"], doc2.get("unreadable")), ("partial", []))
        self.assertIsNone(w.ATTACH_ONLY.search("단일판매ㆍ공급계약체결(첨부정정 안내)"))
        self.assertTrue(w.ATTACH_ONLY.search("[첨부추가]단일판매ㆍ공급계약체결"))
        self.assertIsNone(w.ATTACH_ONLY.search("[기재정정]단일판매ㆍ공급계약체결"))

    def test_no_doc_filings_that_leave_the_list_window_are_kept_as_titles(self):
        # 금요일 오후 공시: 두 번 '파일 없음' 뒤 월요일 공시검색 창(어제·오늘)에 없어 세 번을 못 채운다
        no_doc = R(content="<result><status>014</status></result>".encode())
        def mk(rows, fail_list=False):
            def get(url, params=None, headers=None, timeout=None):
                if url == w.LIST_API:
                    if fail_list:
                        raise type("ConnectTimeout", (Exception,), {})("x")
                    return R({"status": "000", "total_page": 1, "list": rows} if params["pblntf_ty"] == "I" else {"status": "013"})
                return no_doc if params["rcept_no"] == "20261029000111" else R(content=z(DOCS[params["rcept_no"]]))
            return get
        doc = w.run(NOW, None, key="k", get=mk(ROWS[:2]), sleep=lambda s: None)
        doc = w.run(NOW + dt.timedelta(hours=3), doc, key="k", get=mk(ROWS[:2]), sleep=lambda s: None)
        self.assertEqual(doc["docFails"]["20261029000111"]["n"], 2)
        later = w.run(NOW + dt.timedelta(days=3), doc, key="k", get=mk(ROWS[:2], fail_list=True), sleep=lambda s: None)
        self.assertIn("20261029000111", later["docFails"])           # 목록 실패로 안 보인 것은 빠졌다고 치지 않는다
        doc = w.run(NOW + dt.timedelta(days=3), doc, key="k", get=mk(ROWS[:1]), sleep=lambda s: None)
        self.assertEqual([(u["rceptNo"], u["filer"], u["tries"], u["left"]) for u in doc["unreadable"]], [("20261029000111", "에스트래픽", 2, True)])
        self.assertEqual((doc["docFails"], doc["checks"][1]["unreadable"]), ({}, 1))


if __name__ == "__main__":
    unittest.main()
