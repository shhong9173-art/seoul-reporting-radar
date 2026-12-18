import datetime as dt
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import beat_calendar as bc  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 4, 17, 30, tzinfo=KST)
SPEC = json.loads((ROOT / "data" / "beat_calendar.json").read_text(encoding="utf-8"))


class Resp:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


class FixedEvents(unittest.TestCase):
    def test_spec_rows_have_sources_and_no_conflicting_dates(self):
        for e in SPEC["events"]:
            self.assertTrue(e["source"].startswith("https://"), e["id"])
            self.assertIn(e["kind"], ("기일", "창립"))
            dt.date(e["year"], e["month"], e["day"])
        titles = {e["title"] for e in SPEC["events"]}
        for x in SPEC["excluded"]:      # 출처가 엇갈린 날짜(현대차·기아 창립)는 넣지 않는다
            self.assertNotIn(x["title"], titles)
            self.assertTrue(x["why"])

    def test_anniversaries_and_round_numbers(self):
        ev = {e["id"]: e for e in bc.fixed_events(SPEC, NOW.date())}
        park = ev["mem:park-taejoon:2026"]
        self.assertEqual((park["date"], park["nLabel"], park["round"]), ("2026-12-13", "15주기", True))
        self.assertEqual((ev["mem:koo-jakyung:2026"]["nLabel"], ev["mem:koo-jakyung:2026"]["round"]), ("7주기", False))
        self.assertEqual((ev["fnd:lg:2027"]["date"], ev["fnd:lg:2027"]["nLabel"], ev["fnd:lg:2027"]["round"]), ("2027-03-27", "80주년", True))
        self.assertNotIn("fnd:posco:2026", ev)          # 지난 날짜(4월 1일)는 다음 해로
        self.assertEqual(ev["fnd:posco:2027"]["nLabel"], "59주년")
        self.assertNotIn("mem:choi-changgeol:2025", ev)  # 별세한 해 자체는 주기가 아니다
        self.assertEqual((ev["mem:choi-changgeol:2027"]["date"], ev["mem:choi-changgeol:2027"]["nLabel"]), ("2027-10-06", "2주기"))

    def test_statutory_deadlines_roll_to_next_business_day(self):
        ev = {e["id"]: e for e in bc.fixed_events(SPEC, NOW.date())}
        annual = ev["law:annual:2026-12-31"]
        self.assertEqual((annual["date"], annual["kind"]), ("2027-03-31", "공시 기한"))   # 2026-12-31 + 90일, 수요일
        q1 = ev["law:q1:2027-03-31"]
        self.assertEqual(q1["date"], "2027-05-17")    # 5월 15일이 토요일 → 월요일
        self.assertIn("법정 말일 2027-05-15", q1["detail"])
        hol = bc.fixed_events(SPEC, NOW.date(), holidays=frozenset({"2027-03-31"}))
        self.assertEqual({e["id"]: e for e in hol}["law:annual:2026-12-31"]["date"], "2027-04-01")


class ParseDates(unittest.TestCase):
    filed = dt.date(2026, 12, 3)

    def test_ir_date_and_afternoon_time(self):
        t = "기업설명회(IR) 개최 1. 일시 2026-12-10 오후 4시 2. 장소 여의도 3. 개최목적 2026년 3분기 경영실적 설명 4. 참가대상 기관투자자"
        self.assertEqual(bc.parse_event_date(t, "IR", self.filed)[:2], ("2026-12-10", "16:00"))
        self.assertEqual(bc.purpose_of(t), "2026년 3분기 경영실적 설명")

    def test_earnings_notice_and_meeting(self):
        t = "결산실적공시 예고 1. 공시예정일 2027년 1월 28일 2. 공시예정내용 2026년 연결 실적"
        self.assertEqual(bc.parse_event_date(t, "실적 발표 예정", self.filed)[:2], ("2027-01-28", ""))
        m = "주주총회소집결의 1. 일시 : 2026년 12월 22일(화) 오전 9시 30분 2. 장소 본사 강당"
        self.assertEqual(bc.parse_event_date(m, "주총", self.filed)[:2], ("2026-12-22", "09:30"))

    def test_out_of_range_dates_and_missing_labels(self):
        old = "작성일자 2025-01-01 1. 일시 2025-01-02 오전 10시"      # 접수일 30일 전보다 이르면 버린다
        self.assertIsNone(bc.parse_event_date(old, "IR", self.filed))
        self.assertIsNone(bc.parse_event_date("기업설명회 개최 안내 — 일정 추후 공지", "IR", self.filed))

    def test_correction_date_is_not_the_meeting_date_12_18(self):
        # 12-18 현대모비스 「[기재정정]주주총회소집결의」(20261218800355) 원문 꼴 — '정정일자'를 주총 날짜로 읽었다
        t = ("정정신고(보고) 정정일자 2026-12-18 1. 정정관련 공시서류 주주총회소집결의 2. 정정관련 공시서류제출일 2026-11-26 "
             "3. 정정사유 주주총회 안건 추가 주주총회소집 결의 1. 구분 임시주주총회 2. 일시 2027-01-14 09:00 "
             "3. 장소 서울시 강남구 4. 의결권행사기준일 2026-12-11 5. 이사회결의일(결정일) 2026-11-26")
        self.assertEqual(bc.parse_event_date(t, "주총", dt.date(2026, 12, 18))[:2], ("2027-01-14", "09:00"))
        self.assertTrue(bc.TEMP_MEETING.search(t))
        self.assertIsNone(bc.parse_event_date("정정일자 2026-12-18 기준일자 2026-12-11", "주총", dt.date(2026, 12, 18)))

    def test_kind_of_report_names(self):
        self.assertEqual(bc.kind_of("기업설명회(IR)개최(안내공시)"), "IR")
        self.assertEqual(bc.kind_of("[기재정정]주주총회소집결의"), "주총")
        self.assertEqual(bc.kind_of("결산실적공시예고(안내공시)"), "실적 발표 예정")
        self.assertIsNone(bc.kind_of("주주총회결과"))
        self.assertIsNone(bc.kind_of("단일판매ㆍ공급계약체결"))


class Build(unittest.TestCase):
    def fake(self, fail_code=None):
        rows = {
            "001": [{"rcept_no": "20261203800111", "rcept_dt": "20261203", "report_nm": "기업설명회(IR)개최(안내공시)              "},
                    {"rcept_no": "20261201800222", "rcept_dt": "20261201", "report_nm": "주주총회소집결의"},
                    {"rcept_no": "20261202000333", "rcept_dt": "20261202", "report_nm": "주주총회소집공고"},
                    {"rcept_no": "20261130800444", "rcept_dt": "20261130", "report_nm": "단일판매ㆍ공급계약체결"}],
            "002": [{"rcept_no": "20261128800555", "rcept_dt": "20261128", "report_nm": "기업설명회(IR)개최(안내공시)"}],
        }
        docs = {
            "20261203800111": "<p>1. 일시</p><p>2026-12-10 오후 4시</p><p>3. 개최목적 2026년 3분기 실적 설명</p><p>4. 참가대상 기관투자자</p>",
            "20261201800222": "<td>일시</td><td>2026년 12월 22일 오전 9시</td>",
            "20261202000333": "<td>주주총회 일시</td><td>2026년 12월 22일 오전 9시</td>",
            "20261128800555": "<td>개최 안내</td><td>추후 공지</td>",
        }
        calls = []

        def get(url, params=None, **kw):
            calls.append(params.get("corp_code"))
            if params.get("corp_code") == fail_code:
                raise OSError("down")
            return Resp({"status": "000", "total_page": 1, "list": rows.get(params["corp_code"], [])})

        opened = []

        def documents(get_, key, rcept):
            opened.append(rcept)
            return [docs[rcept]]
        return get, documents, opened

    def test_dart_events_dedupe_and_undated(self):
        get, documents, opened = self.fake()
        doc = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes={"현대자동차": "001", "LG화학": "002"},
                       spec=SPEC, documents=documents)
        dart = [e for e in doc["events"] if e["id"].startswith("dart:")]
        ir = next(e for e in dart if e["kind"] == "IR")
        self.assertEqual((ir["company"], ir["date"], ir["time"], ir["detail"]), ("현대차", "2026-12-10", "16:00", "2026년 3분기 실적 설명"))
        self.assertTrue(ir["source"].endswith("접수 「기업설명회(IR)개최(안내공시)」"))     # DART 보고서명 뒤 빈칸은 줄인다(12-04 화면)
        meetings = [e for e in dart if e["kind"] == "주총"]
        self.assertEqual(len(meetings), 1)                                  # 소집결의·소집공고 같은 회의 → 하나
        self.assertEqual(meetings[0]["id"], "dart:20261202000333")          # 가장 새 공시
        undated = [f for f in doc["filingEvents"] if not f.get("date")]
        self.assertEqual([f["rcept"] for f in undated], ["20261128800555"])  # 날짜 못 읽음 — 원문 확인
        self.assertIn("원문 확인", undated[0]["note"])
        self.assertNotIn("20261130800444", opened)                          # 일정 공시가 아니면 안 연다
        self.assertEqual(doc["status"], "complete")
        self.assertEqual(doc["counts"]["undated"], 1)

    def test_cache_reuse_and_partial_list(self):
        get, documents, opened = self.fake()
        first = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes={"현대자동차": "001", "LG화학": "002"},
                         spec=SPEC, documents=documents)
        get2, documents2, opened2 = self.fake(fail_code="002")
        second = bc.build("k", now=NOW, get=get2, sleep=lambda s: None, codes={"현대자동차": "001", "LG화학": "002"},
                          spec=SPEC, documents=documents2, previous=first)
        self.assertEqual(opened2, [])                      # 앞서 읽은 접수번호(날짜 읽음·못 읽음 확정)는 다시 안 연다
        self.assertEqual(second["status"], "partial")
        self.assertEqual(second["checks"][0]["failed"], ["LG화학(OSError)"])
        self.assertTrue(any(e["id"] == "dart:20261203800111" for e in second["events"]))

    def test_no_key_keeps_previous_and_marks_unset(self):
        get, documents, _ = self.fake()
        first = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes={"현대자동차": "001"}, spec=SPEC, documents=documents)
        doc = bc.build("", now=NOW, spec=SPEC, previous=first, documents=documents)
        self.assertEqual(doc["checks"][0]["status"], "unset")
        self.assertTrue(any(e["id"] == "dart:20261203800111" for e in doc["events"]))
        self.assertEqual(doc["status"], "partial")

    def test_past_filings_stay_in_cache_and_are_not_reread(self):
        # 12-04 첫 실행: 지난 IR이 결과에서 빠져 다음 실행에 또 읽혔다 — 접수번호 캐시에 남기고 화면 일정에서만 뺀다
        get, documents, opened = self.fake()
        later = dt.datetime(2026, 12, 13, 9, 0, tzinfo=KST)
        first = bc.build("k", now=later, get=get, sleep=lambda s: None, codes={"현대자동차": "001"}, spec=SPEC, documents=documents)
        self.assertIn("20261203800111", [f["rcept"] for f in first["filingEvents"]])
        self.assertEqual(first["counts"]["past"], 1)
        get2, documents2, opened2 = self.fake()
        bc.build("k", now=later, get=get2, sleep=lambda s: None, codes={"현대자동차": "001"}, spec=SPEC, documents=documents2, previous=first)
        self.assertEqual(opened2, [])

    def test_budget_pending_is_counted_apart_and_parser_change_rereads(self):
        get, documents, opened = self.fake()
        old_budget = bc.DOC_BUDGET
        bc.DOC_BUDGET = 1
        try:
            doc = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes={"현대자동차": "001", "LG화학": "002"}, spec=SPEC, documents=documents)
        finally:
            bc.DOC_BUDGET = old_budget
        self.assertEqual(len(opened), 1)
        self.assertEqual(doc["counts"]["pending"], 3)
        self.assertEqual(doc["counts"]["undated"], 0)
        full = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes={"현대자동차": "001", "LG화학": "002"}, spec=SPEC, documents=documents)
        stale = {**full, "filingEvents": [{**f, "parser": 1} for f in full["filingEvents"]]}
        get3, documents3, opened3 = self.fake()
        bc.build("k", now=NOW, get=get3, sleep=lambda s: None, codes={"현대자동차": "001", "LG화학": "002"}, spec=SPEC, documents=documents3, previous=stale)
        # 옛 파서로 날짜 못 읽은 것과 앞으로 열릴 주총(12-19: 임시 여부를 새 파서로)만 다시 연다 — 지난 IR 등은 그대로
        self.assertEqual(sorted(opened3), ["20261128800555", "20261201800222", "20261202000333"])

    def test_parser_change_rereads_bare_date_label_and_marks_temporary_meeting_12_18(self):
        rows = {"001": [{"rcept_no": "20261218800355", "rcept_dt": "20261218", "report_nm": "[기재정정]주주총회소집결의"}]}
        doc = "<td>정정일자</td><td>2026-12-18</td><td>1. 구분</td><td>임시주주총회</td><td>2. 일시</td><td>2027-01-14</td><td>09:00</td>"

        def get(url, params=None, **kw):
            return Resp({"status": "000", "total_page": 1, "list": rows.get(params["corp_code"], [])})
        opened = []

        def documents(get_, key, rcept):
            opened.append(rcept)
            return [doc]
        now = dt.datetime(2026, 12, 18, 16, 0, tzinfo=KST)
        stale = {"filingEvents": [{"rcept": "20261218800355", "company": "현대모비스", "kind": "주총", "report": "[기재정정]주주총회소집결의",
                                   "filed": "2026-12-18", "date": "2026-12-18", "time": "", "quote": "일자 2026-12-18 1. 정정관련", "parser": 2,
                                   "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261218800355"}]}
        out = bc.build("k", now=now, get=get, sleep=lambda s: None, codes={"현대모비스": "001"}, spec=SPEC, documents=documents, previous=stale)
        self.assertEqual(opened, ["20261218800355"])
        f = out["filingEvents"][0]
        self.assertEqual((f["date"], f["time"], f.get("temporary")), ("2027-01-14", "09:00", True))
        ev = [e for e in out["events"] if e["id"] == "dart:20261218800355"]
        self.assertEqual([(e["date"], e["time"], e["title"]) for e in ev], [("2027-01-14", "09:00", "임시주주총회")])
        self.assertFalse(any(e["date"] == "2026-12-18" and e["kind"] == "주총" for e in out["events"]))   # 12-18 거짓 일정은 없다

    def test_parser_change_rereads_upcoming_meeting_to_mark_temporary_12_19(self):
        # 12-19 운영: 동국제강 12-29 주총(20261214801055 「주주총회소집결의」)이 파서 2로 읽혀 '주주총회'로 남았다
        rows = {"001": [{"rcept_no": "20261214801055", "rcept_dt": "20261214", "report_nm": "주주총회소집결의"},
                        {"rcept_no": "20261120800001", "rcept_dt": "20261120", "report_nm": "주주총회소집결의"},
                        {"rcept_no": "20261215800002", "rcept_dt": "20261215", "report_nm": "임시주주총회소집결의"}]}
        doc = "<td>1. 주주총회 예정일시</td><td>일시</td><td>2026-12-29</td><td>09:00</td><td>구분</td><td>임시주주총회</td>"

        def get(url, params=None, **kw):
            return Resp({"status": "000", "total_page": 1, "list": rows.get(params["corp_code"], [])})
        opened = []

        def documents(get_, key, rcept):
            opened.append(rcept)
            return [doc]
        now = dt.datetime(2026, 12, 19, 1, 0, tzinfo=KST)
        base = {"company": "동국제강", "kind": "주총", "time": "09:00", "parser": 2}
        stale = {"filingEvents": [
            {**base, "rcept": "20261214801055", "report": "주주총회소집결의", "filed": "2026-12-14", "date": "2026-12-29", "quote": "일시 2026-12-29 09:00",
             "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261214801055"},
            {**base, "rcept": "20261120800001", "report": "주주총회소집결의", "filed": "2026-11-20", "date": "2026-12-05", "quote": "일시 2026-12-05 09:00",
             "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261120800001"},
            {**base, "rcept": "20261215800002", "report": "임시주주총회소집결의", "filed": "2026-12-15", "date": "2026-12-30", "quote": "일시 2026-12-30 09:00",
             "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261215800002"}]}
        out = bc.build("k", now=now, get=get, sleep=lambda s: None, codes={"동국제강": "001"}, spec=SPEC, documents=documents, previous=stale)
        self.assertEqual(opened, ["20261214801055"])     # 지난 주총·보고서명에 이미 '임시'인 공시는 다시 안 연다
        ev = next(e for e in out["events"] if e["id"] == "dart:20261214801055")
        self.assertEqual((ev["date"], ev["title"]), ("2026-12-29", "임시주주총회"))

    def test_past_events_drop_after_two_days(self):
        get, documents, _ = self.fake()
        later = dt.datetime(2026, 12, 13, 9, 0, tzinfo=KST)
        doc = bc.build("k", now=later, get=get, sleep=lambda s: None, codes={"현대자동차": "001"}, spec=SPEC, documents=documents)
        self.assertFalse(any(e["id"] == "dart:20261203800111" for e in doc["events"]))   # 12-10 IR은 12-13에 빠진다
        self.assertTrue(any(e["id"] == "mem:park-taejoon:2026" for e in doc["events"]))


class Establishment(unittest.TestCase):
    # 12-06: DART 기업개황 설립일 → 5·10단위 '법인 설립 n주년'만. 현대모비스 사업보고서(20260309001878) '설립일자 1977년 6월 25일'
    def fake(self, bodies, fail=()):
        asked = []

        def get(url, params=None, **kw):
            if url == bc.COMPANY_API:
                asked.append(params["corp_code"])
                if params["corp_code"] in fail:
                    raise OSError("down")
                return Resp(bodies[params["corp_code"]])
            return Resp({"status": "013"})
        return get, asked

    BODIES = {"00164788": {"status": "000", "corp_name": "현대모비스", "est_dt": "19770625"},
              "00126380": {"status": "000", "corp_name": "롯데케미칼", "est_dt": "19760316"},   # 손으로 넣은 창립(1976)과 같은 해 → 겹쳐 적지 않음
              "00111111": {"status": "000", "corp_name": "어느회사", "est_dt": "19840101"},     # 2027년 43·2028년 44주년 — 5·10단위 아님
              "00222222": {"status": "000", "corp_name": "빈회사", "est_dt": ""}}
    CODES = {"현대모비스": "00164788", "롯데케미칼": "00126380", "어느회사": "00111111", "빈회사": "00222222"}

    def test_round_establishment_only_and_manual_same_year_skipped(self):
        get, asked = self.fake(self.BODIES)
        doc = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes=self.CODES, spec=SPEC, documents=lambda *a: [])
        est = [e for e in doc["events"] if e["id"].startswith("est:")]
        self.assertEqual([(e["id"], e["date"], e["title"], e["nLabel"], e["round"]) for e in est],
                         [("est:00164788:2027", "2027-06-25", "현대모비스 법인 설립", "50주년", True)])
        self.assertIn("창립기념일과 다를 수 있음", est[0]["detail"])
        self.assertEqual(est[0]["source"], bc.EST_SOURCE)
        chk = next(c for c in doc["checks"] if c["source"] == "DART 기업개황(법인 설립일)")
        self.assertEqual((chk["status"], chk["asked"], chk["noDate"]), ("ok", 4, ["빈회사"]))
        self.assertEqual(doc["established"]["00164788"]["estDt"], "1977-06-25")
        self.assertEqual(doc["status"], "complete")
        self.assertIn("est:00164788:2027", {e["id"] for e in doc["events"]})
        self.assertEqual(doc["checks"][0]["source"], "DART 출입처 공시 목록")   # main()이 보는 첫 점검 줄은 그대로

    def test_cache_failure_and_no_key(self):
        get, asked = self.fake(self.BODIES)
        first = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes=self.CODES, spec=SPEC, documents=lambda *a: [])
        get2, asked2 = self.fake(self.BODIES)
        bc.build("k", now=NOW, get=get2, sleep=lambda s: None, codes=self.CODES, spec=SPEC, documents=lambda *a: [], previous=first)
        self.assertEqual(asked2, [])                                         # 석 달 안엔 다시 안 묻는다
        later = NOW + dt.timedelta(days=bc.EST_REFRESH_DAYS + 1)
        get3, asked3 = self.fake(self.BODIES, fail=("00164788",))
        third = bc.build("k", now=later, get=get3, sleep=lambda s: None, codes=self.CODES, spec=SPEC, documents=lambda *a: [], previous=first)
        chk = next(c for c in third["checks"] if c["source"] == "DART 기업개황(법인 설립일)")
        self.assertEqual((chk["status"], chk["failed"]), ("partial", ["현대모비스(OSError)"]))
        self.assertEqual(third["established"]["00164788"]["estDt"], "1977-06-25")   # 실패해도 앞서 받은 설립일은 지킨다
        self.assertEqual(third["status"], "partial")
        nokey = bc.build("", now=NOW, spec=SPEC, previous=first, codes=self.CODES, documents=lambda *a: [])
        self.assertIn("est:00164788:2027", {e["id"] for e in nokey["events"]})
        self.assertEqual(next(c for c in nokey["checks"] if c["source"] == "DART 기업개황(법인 설립일)")["status"], "unset")

    def test_dart_error_status_is_failure_not_missing_date(self):
        get, _ = self.fake({**self.BODIES, "00164788": {"status": "020", "message": "요청 제한 초과"}})
        doc = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes=self.CODES, spec=SPEC, documents=lambda *a: [])
        chk = next(c for c in doc["checks"] if c["source"] == "DART 기업개황(법인 설립일)")
        self.assertEqual(chk["failed"], ["현대모비스(DART 020)"])
        self.assertNotIn("현대모비스", chk["noDate"])
        self.assertNotIn("00164788", doc["established"])

    def test_founding_date_in_periodic_report_text(self):
        mobis = "I. 회사의 개요 … 다. 설립일자 및 존속기간 법인 등기부등본 상 당사의 설립일자는 '1977년 6월 25일' 입니다. 라. 본사의 주소"
        self.assertEqual(bc.founding_in([mobis])[0], "1977-06-25")
        kumho = "1. 회사의 개요 다. 설립 일자 - 당사는 1976년 12월 10일에 설립되었으며,1988년 1월 22일 한국거래소 유가증권시장에 상장"
        self.assertEqual(bc.founding_in([kumho])[0], "1976-12-10")
        # 감사보고서(첨부)가 먼저 와도 본문('회사의 개요')부터, 종속회사 표의 '설립일' 칸은 잡지 않는다
        audit = "종속기업 금호피앤비화학㈜는 2000년 7월 10일 설립되었으며 … 상호 | 설립일 | 주소 | 주요사업 | 금호피앤비화학㈜ 2000.07.10"
        self.assertEqual(bc.founding_in([audit, kumho])[0], "1976-12-10")
        self.assertEqual(bc.founding_in(["상호 | 설립일 | 주소 | 금호피앤비화학㈜ 2000.07.10"]), None)
        self.assertEqual(bc.founding_in(["당사는 1970년 설립되었으며"]), None)      # 날짜(일)까지 없으면 쓰지 않는다

    def verify_fake(self, text):
        asked, opened = [], []

        def get(url, params=None, **kw):
            if url == bc.COMPANY_API:
                asked.append(("company", params["corp_code"]))
                return Resp({"status": "000", "est_dt": "19770701"})
            if params.get("pblntf_ty") == "A":
                asked.append(("periodic", params["corp_code"]))
                return Resp({"status": "000", "list": [{"rcept_no": "20260309001878", "report_nm": "사업보고서 (2025.12)"},
                                                        {"rcept_no": "20250311001111", "report_nm": "사업보고서 (2024.12)"}]})
            return Resp({"status": "013"})

        def documents(get_, key, rcept):
            opened.append(rcept)
            return [text]
        return get, documents, asked, opened

    def test_report_founding_date_wins_and_conflict_is_shown_12_06(self):
        # 12-06 첫 운영 실행: 기업개황 1977-07-01 ↔ 사업보고서 '설립일자 1977년 6월 25일'(현대모비스)
        text = "I. 회사의 개요 다. 설립일자 및 존속기간 법인 등기부등본 상 당사의 설립일자는 '1977년 6월 25일' 입니다."
        get, documents, asked, opened = self.verify_fake(text)
        doc = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes={"현대모비스": "00164788"}, spec=SPEC, documents=documents)
        ev = next(e for e in doc["events"] if e["id"].startswith("est:"))
        self.assertEqual((ev["date"], ev["nLabel"]), ("2027-06-25", "50주년"))
        self.assertIn("사업보고서 (2025.12) '설립일자' 1977-06-25 · DART 기업개황 설립일 1977-07-01 — 두 날짜가 다름", ev["detail"])
        self.assertEqual(ev["url"], "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260309001878")
        self.assertIn("1977년 6월 25일", ev["quote"])
        chk = next(c for c in doc["checks"] if c["source"].startswith("DART 정기보고서 설립일자"))
        self.assertEqual((chk["read"], chk["found"], chk["differs"]), (1, 1, ["현대모비스"]))
        self.assertEqual(opened, ["20260309001878"])                     # 가장 새 정기보고서
        get2, documents2, asked2, opened2 = self.verify_fake(text)
        later = NOW + dt.timedelta(days=bc.EST_REFRESH_DAYS + 1)
        again = bc.build("k", now=later, get=get2, sleep=lambda s: None, codes={"현대모비스": "00164788"}, spec=SPEC, documents=documents2, previous=doc)
        self.assertEqual(opened2, [])                                    # 찾은 설립일자는 다시 안 읽는다(기업개황을 다시 물어도 남김)
        self.assertEqual(again["established"]["00164788"]["report"]["date"], "1977-06-25")

    def test_report_without_founding_date_keeps_company_registry_date(self):
        get, documents, asked, opened = self.verify_fake("I. 회사의 개요 가. 연결대상 종속회사 개황 …")
        doc = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes={"현대모비스": "00164788"}, spec=SPEC, documents=documents)
        ev = next(e for e in doc["events"] if e["id"].startswith("est:"))
        self.assertEqual(ev["date"], "2027-07-01")
        self.assertIn("'설립일자'는 아직 못 맞춰 봄", ev["detail"])
        chk = next(c for c in doc["checks"] if c["source"].startswith("DART 정기보고서 설립일자"))
        self.assertEqual(chk["notFound"], ["현대모비스"])
        get2, documents2, asked2, opened2 = self.verify_fake("")
        bc.build("k", now=NOW + dt.timedelta(days=1), get=get2, sleep=lambda s: None, codes={"현대모비스": "00164788"}, spec=SPEC,
                 documents=documents2, previous=doc)
        self.assertEqual([a for a in asked2 if a[0] == "periodic"], [])   # 30일 안엔 목록도 다시 안 묻는다

    def test_company_that_counts_another_founding_year_gets_no_legal_anniversary_12_06(self):
        # 12-06 첫 운영: 금호석유화학 법인 설립일 1976-12-10 → '50주년'(12-10)이 떴는데 회사는 1970년을 창립으로 쳐 2020년에 '창립 50주년'
        bodies = {"00106368": {"status": "000", "est_dt": "19761210"}, "00164788": {"status": "000", "est_dt": "19770625"}}
        get, _ = self.fake(bodies)
        doc = bc.build("k", now=NOW, get=get, sleep=lambda s: None, codes={"금호석유화학": "00106368", "현대모비스": "00164788"}, spec=SPEC,
                       documents=lambda *a: [])
        self.assertEqual([e["company"] for e in doc["events"] if e["id"].startswith("est:")], ["현대모비스"])
        self.assertTrue(any(x["title"] == "금호석유화학 법인 설립 n주년(자동)" and "1970" in x["why"] for x in doc["excluded"]))
        for x in SPEC["foundedElsewhere"]:
            self.assertTrue(x["source"].startswith("https://") and x["why"], x["company"])

    def test_gscaltex_founding_day(self):
        ev = {e["id"]: e for e in bc.fixed_events(SPEC, NOW.date())}
        g = ev["fnd:gscaltex:2027"]
        self.assertEqual((g["date"], g["nLabel"], g["round"], g["company"]), ("2027-05-19", "60주년", True, "GS칼텍스"))
        sk = ev["fnd:skinnovation:2027"]
        self.assertEqual((sk["date"], sk["nLabel"], sk["round"]), ("2027-10-13", "65주년", True))


if __name__ == "__main__":
    unittest.main()
