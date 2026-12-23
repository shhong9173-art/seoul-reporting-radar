"""국내 표시연비 신고 감시: 기준선, 새 모델명·주행거리 변화·사양 추가, 활용신청 전 미설정, 일괄 갱신, 쪽 넘김."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_fuel_watch as k  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 29, 6, 10, tzinfo=KST)


def row(comp, model, year="2026", fuel="휘발유", eff="12.5", rng="", reg="20261020", **kw):
    r = {f: "" for f in k.FIELDS}
    r.update({"COMP_NM": comp, "MODEL_NM": model, "YEAR": year, "FUEL_NM": fuel, "DISPLAY_EFF": eff,
              "RANGE_PER_CHARGE": rng, "DATA_REG_DT": reg, **kw})
    return r


class Resp:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status


def api(rows, per=None):
    """Fake CAREFF_LIST: pages of `per` rows (default all) in the swagger JSON shape (no 'response' wrapper)."""
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        calls.append(params)
        n = per or len(rows) or 1
        p = int(params["pageNo"])
        chunk = rows[(p - 1) * n: p * n]
        return Resp(json.dumps({"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE"},
                                "body": {"items": {"item": chunk}, "pageNo": p, "totalCount": len(rows), "numOfRows": n}}, ensure_ascii=False))
    get.calls = calls
    return get


BASE = [row("현대자동차(주)", "아반떼 1.6 가솔린", eff="15.0"),
        row("기아(주)", "EV3 롱레인지", fuel="전기", eff="5.5", rng="501"),
        row("폭스바겐그룹코리아(주)", "A6 45 TFSI quattro"),
        row("폭스바겐그룹코리아(주)", "ID.4 Pro", fuel="전기", rng="430"),
        row("(주)테슬라코리아", "Model Y")]


class Watch(unittest.TestCase):
    def test_company_mapping(self):
        self.assertEqual(k.company_of(BASE[0]), "현대차")
        self.assertEqual(k.company_of(BASE[1]), "기아")
        self.assertEqual(k.company_of(BASE[2]), "아우디코리아")
        self.assertEqual(k.company_of(BASE[3]), "폭스바겐코리아")
        self.assertIsNone(k.company_of(BASE[4]))  # 출입처 아님
        self.assertEqual(k.company_of(row("현대자동차(주)", "제네시스 GV80 3.5T")), "현대차")
        self.assertEqual(k.company_of(row("케이지모빌리티(주)", "토레스 EVX")), "KG모빌리티")
        self.assertEqual(k.company_of(row("한국지엠(주)", "트랙스 크로스오버")), "한국GM")

    def test_first_run_is_baseline_then_new_rows_are_classified(self):
        first = k.run("key", now=NOW, previous=None, get=api(BASE), sleep=lambda s: None)
        self.assertEqual(first["status"], "complete")
        self.assertEqual(first["vehicles"], [])
        self.assertEqual(first["checks"][0]["beatRows"], 4)
        self.assertEqual(first["checks"][0]["latestRegistered"], "2026-10-20")   # 12-12: 출입처 아닌 행까지 목록 전체에서
        later = BASE + [row("현대자동차(주)", "아반떼 N 2.0 터보", year="2027", eff="10.6", reg="20261028"),
                        row("기아(주)", "EV3 롱레인지", year="2027", fuel="전기", eff="5.6", rng="525", reg="20261028"),
                        row("현대자동차(주)", "아반떼 1.6 가솔린", year="2027", eff="15.0", reg="20261028")]
        second = k.run("key", now=NOW + dt.timedelta(days=1), previous=first, get=api(later), sleep=lambda s: None)
        kinds = {(v["model"], v["year"]): v["kind"] for v in second["vehicles"]}
        self.assertEqual(kinds[("아반떼 N 2.0 터보", "2027")], "새 모델명")
        self.assertEqual(kinds[("EV3 롱레인지", "2027")], "주행거리 변화")
        self.assertEqual(kinds[("아반떼 1.6 가솔린", "2027")], "사양·연식 추가")
        ev = [v for v in second["vehicles"] if v["model"] == "EV3 롱레인지"][0]
        self.assertEqual(ev["compare"], {"previousRanges": [501]})
        self.assertEqual(ev["registered"], "2026-10-28")
        self.assertTrue(all(v["isNew"] for v in second["vehicles"]))
        third = k.run("key", now=NOW + dt.timedelta(days=2), previous=second, get=api(later), sleep=lambda s: None)
        self.assertFalse(any(v["isNew"] for v in third["vehicles"]))

    def test_key_not_registered_is_unset_not_zero(self):
        xml = ("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE ERROR</errMsg><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR"
               "</returnAuthMsg><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
        doc = k.run("key", now=NOW, previous=None, get=lambda *a, **kw: Resp(xml), sleep=lambda s: None)
        self.assertEqual(doc["status"], "unset")
        self.assertIn("활용신청 필요", doc["checks"][0]["error"])
        self.assertEqual(k.run("", now=NOW)["checks"][0]["status"], "unset")

    def test_failure_keeps_previous(self):
        first = k.run("key", now=NOW, previous=None, get=api(BASE), sleep=lambda s: None)
        first["vehicles"] = [{"id": "kf:x", "firstSeen": "2026-10-29T06:10:00+09:00", "registered": "2026-10-28", "model": "m", "company": "현대차"}]

        def boom(*a, **kw):
            raise ConnectionError("x")
        doc = k.run("key", now=NOW, previous=first, get=boom, sleep=lambda s: None)
        self.assertEqual(doc["status"], "failed")
        self.assertEqual(doc["vehicles"][0]["id"], "kf:x")
        self.assertEqual(doc["seenKeys"], first["seenKeys"])

    def test_paging_and_bulk_reload(self):
        many = [row("현대자동차(주)", f"모델 {i}") for i in range(2500)]
        get = api(many, per=1000)
        first = k.run("key", now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual(len(get.calls), 3)
        self.assertEqual(first["checks"][0]["rows"], 2500)
        reloaded = [row("현대자동차(주)", f"모델 {i}", eff="9.9") for i in range(300)] + many
        second = k.run("key", now=NOW + dt.timedelta(days=1), previous=first, get=api(reloaded, per=1000), sleep=lambda s: None)
        self.assertTrue(second["bulk"])
        self.assertTrue(all(v["bulk"] for v in second["vehicles"]))

    def test_source_giving_fewer_rows_per_page_still_reads_whole_list_12_22(self):
        # 12-22: 1000행을 달라고 해도 한 쪽에 100행만 오면 4363행이 44쪽 — 예전 40쪽 상한에서 멈췄다
        many = [row("현대자동차(주)", f"모델 {i}") for i in range(4363)]
        get = api(many, per=100)
        doc = k.run("key", now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["status"], doc["checks"][0]["rows"], len(get.calls)), ("complete", 4363, 44))

    def test_page_count_past_hard_limit_still_fails_closed(self):
        many = [row("현대자동차(주)", f"모델 {i}") for i in range(k.HARD_MAX_PAGES * 10 + 5)]
        doc = k.run("key", now=NOW, previous=None, get=api(many, per=10), sleep=lambda s: None)
        self.assertEqual(doc["status"], "failed")
        self.assertIn(f"쪽 상한 {k.HARD_MAX_PAGES} 초과", doc["checks"][0]["error"])

    def test_truncated_list_fails_closed(self):
        def short(url, params=None, headers=None, timeout=None):
            return Resp(json.dumps({"header": {"resultCode": "00"}, "body": {"items": {"item": []}, "totalCount": 50}}))
        doc = k.run("key", now=NOW, previous=None, get=short, sleep=lambda s: None)
        self.assertEqual(doc["status"], "failed")


    def test_second_account_key_is_tried_when_first_is_refused(self):
        xml = "<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"
        ok = api(BASE)

        def get(url, params=None, headers=None, timeout=None):
            return Resp(xml) if params["serviceKey"] == "a" else ok(url, params=params, headers=headers, timeout=timeout)
        self.assertEqual(k.resolve_keys({"KR_FUEL_API_KEY": "z", "CUSTOMS_API_KEY": "a"})[0], ("z", "KR_FUEL_API_KEY"))
        keys = k.resolve_keys({"CUSTOMS_API_KEY": "a", "G2B_API_KEY": "b%2B"})
        self.assertEqual(keys, [("a", "CUSTOMS_API_KEY"), ("b+", "G2B_API_KEY")])
        doc, name, refused = k.run_any(keys, now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["status"], name, refused), ("complete", "G2B_API_KEY", ["CUSTOMS_API_KEY"]))
        doc2, name2, refused2 = k.run_any([("a", "CUSTOMS_API_KEY")], now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual((doc2["status"], name2, refused2), ("unset", None, ["CUSTOMS_API_KEY"]))


    def test_json_403_refusal_keeps_the_gateway_code(self):
        body = json.dumps({"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"errMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR",
                                                                        "returnAuthMsg": "등록되지 않은 서비스키", "returnReasonCode": "30"}}}, ensure_ascii=False)
        doc = k.run("key", now=NOW, previous=None, get=lambda *a, **kw: Resp(body, 403), sleep=lambda s: None)
        self.assertEqual(doc["status"], "unset")
        self.assertIn("HTTP 403 30 SERVICE_KEY_IS_NOT_REGISTERED_ERROR", doc["checks"][0]["error"])
        html = k.run("key", now=NOW, previous=None, get=lambda *a, **kw: Resp("<html>blocked</html>", 403), sleep=lambda s: None)
        self.assertIn("본문 형식 미상(20자)", html["checks"][0]["error"])


class RetryRounds(unittest.TestCase):
    # 12-17 11:30·14:30 실행: 목록 조회 ConnectionError(apis.data.go.kr 불안정) — 30초·60초 쉬고 멈춘 쪽부터 다시
    def test_connection_error_mid_list_resumes_from_that_page(self):
        many = [row("현대자동차(주)", f"모델 {i}") for i in range(2500)]
        ok = api(many, per=1000)
        state = {"bad": 2}

        def flaky(url, params=None, headers=None, timeout=None):
            if int(params["pageNo"]) == 2 and state["bad"]:
                state["bad"] -= 1
                ok.calls.append(params)
                raise ConnectionError("x")
            return ok(url, params=params, headers=headers, timeout=timeout)
        waits = []
        doc = k.run("key", now=NOW, previous=None, get=flaky, sleep=waits.append)
        self.assertEqual((doc["status"], doc["checks"][0]["rows"]), ("complete", 2500))
        self.assertEqual([int(p["pageNo"]) for p in ok.calls], [1, 2, 2, 2, 3])       # 1쪽은 다시 받지 않는다
        self.assertEqual(waits.count(30.0), 1)
        self.assertEqual(doc["checks"][0]["recovered"], "ConnectionError 뒤 1번째 다시 묻기에서 이어 받음")

    def test_still_failing_after_rounds_or_not_transient(self):
        calls = []

        def boom(url, params=None, headers=None, timeout=None):
            calls.append(params)
            raise ConnectionError("x")
        waits = []
        doc = k.run("key", now=NOW, previous=None, get=boom, sleep=waits.append)
        c = doc["checks"][0]
        self.assertEqual((doc["status"], c["retried"], c["page"]), ("failed", 2, 1))
        self.assertEqual(c["error"], "ConnectionError(30초, 60초 뒤 2번 다시 물어도 실패)")
        self.assertEqual((len(calls), [x for x in waits if x >= 30]), (6, [30.0, 60.0]))
        # 목록이 중간에 끝남·호출 제한(22)은 다시 묻지 않는다 — 호출 제한은 다른 계정 열쇠로도 넘어가지 않는다(우회 금지)
        n = []

        def short(url, params=None, headers=None, timeout=None):
            n.append(1)
            return Resp(json.dumps({"header": {"resultCode": "00"}, "body": {"items": {"item": []}, "totalCount": 50}}))
        self.assertEqual((k.run("key", now=NOW, get=short, sleep=lambda s: None)["status"], len(n)), ("failed", 1))
        limit = ("<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR</returnAuthMsg>"
                 "<returnReasonCode>22</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
        used = []

        def limited(url, params=None, headers=None, timeout=None):
            used.append(params["serviceKey"])
            return Resp(limit)
        doc, name, refused = k.run_any([("a", "KR_FUEL_API_KEY"), ("b", "DATA_GO_KR_KEY")], now=NOW, previous=None, get=limited, sleep=lambda s: None)
        self.assertEqual((doc["status"], refused, used), ("failed", [], ["a"]))
        self.assertIn("호출 제한(코드 22)", doc["checks"][0]["error"])

    def test_gateway_timeout_code_is_retried_not_unset(self):
        xml = ("<OpenAPI_ServiceResponse><cmmMsgHeader><errMsg>SERVICE ERROR</errMsg><returnAuthMsg>SERVICETIMEOUT_ERROR</returnAuthMsg>"
               "<returnReasonCode>05</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
        replies = [Resp(xml)]
        ok = api(BASE)

        def get(url, params=None, headers=None, timeout=None):
            return replies.pop(0) if replies else ok(url, params=params, headers=headers, timeout=timeout)
        doc = k.run("key", now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual(doc["status"], "complete")
        self.assertIn("게이트웨이 응답 시간 초과(코드 05)", doc["checks"][0]["recovered"])
        self.assertTrue(k.transient("ReadTimeout") and k.transient("HTTP 503") and k.transient("ChunkedEncodingError"))
        self.assertFalse(k.transient("HTTP 404") or k.transient("결과코드 99 x") or k.transient("목록이 중간에 끝남(0/50행)"))


class Board:
    """가짜 무상점검·수리 게시판(목록 한 쪽, 상세 없음). down=True면 목록이 HTTP 500."""

    def __init__(self, titles, down=False):
        self.titles, self.down, self.calls = titles, down, 0

    def get(self, url, headers=None, timeout=None):
        if url.endswith("robots.txt"):
            return Resp("<html>404</html>", 404)
        return self.post(url, data={"currentPageNo": "1"})

    def post(self, url, data=None, headers=None, timeout=None):
        self.calls += 1
        if self.down:
            return Resp("", 500)
        if "detail.do" in url:
            return Resp("<table><tr><th>제작(수입)사</th><td>기아(주)</td><th>대수</th><td>77,043 대</td></tr></table>")
        rows = "".join(f"<li><a onclick=\"$main.event.detailView('{no}','O');\"><strong>{t}</strong></a><ol><li>국토교통부</li><li>{d}</li></ol></li>"
                       for no, t, d in self.titles) if data["currentPageNo"] == "1" else ""
        return Resp(f"<p>전체 4,177건</p><ul>{rows}</ul>")


class RadioBoard(Board):
    """무상점검 게시판 + 국립전파연구원 새 인증 목록(12-18) — rra.go.kr 주소는 전파인증 목록·상세로."""

    def __init__(self, titles, rra_rows, down=False):
        super().__init__(titles, down=down)
        self.rra_rows = rra_rows

    def get(self, url, headers=None, timeout=None):
        if "rra.go.kr" in url:
            if url.endswith("robots.txt"):
                return Resp("User-agent: *\nAllow: /\n", 200)
            if "A_b_newlist.do" in url and "cpage" not in url:
                rows = "".join(f'<tr><td>{d}</td><td>적합인증</td><td><a href="/ko/license/A_b_popup.do?app_no={a}">{dev}</a></td><td>{m}</td><td>{f}</td><td>한국</td></tr>'
                               for d, a, dev, m, f in self.rra_rows)
                return Resp(f"<table>{rows}</table>")
            if "A_b_popup.do" in url:
                return Resp("<table><tr><th>상호</th><td>현대자동차(주)</td></tr><tr><th>모델명</th><td>RION-RC1</td></tr></table>")
            return Resp("<table></table>")
        return super().get(url, headers=headers, timeout=timeout)


class Build(unittest.TestCase):
    """연비 목록과 무상점검·수리 게시판은 한 저장소에 싣되 따로 읽는다(11-14)."""
    KEYS = [("key", "KR_FUEL_API_KEY")]
    OLD_POST = ("4870", "[포르쉐] 카이엔 - 무상수리", "2026-10-01")
    K8 = ("4874", "[기아] K8 HEV - HPCU 관련 무상수리", "2026-10-29")

    def test_daytime_run_skips_the_fuel_api_and_still_reads_the_board(self):
        get = api(BASE)
        morning, info = k.build(None, NOW, self.KEYS, get=get, session=Board([self.OLD_POST]), sleep=lambda s: None)
        self.assertEqual((morning["status"], morning["fuelAt"], len(get.calls)), ("complete", NOW.isoformat(timespec="seconds"), 1))
        self.assertEqual([c["status"] for c in morning["checks"]], ["ok", "ok"])
        self.assertTrue(k.fuel_is_fresh(morning, NOW + dt.timedelta(hours=5)))
        self.assertFalse(k.fuel_is_fresh(morning, NOW + dt.timedelta(hours=24)))       # 다음 날 아침에는 다시 받는다
        self.assertFalse(k.fuel_is_fresh({**morning, "fuelAt": None}, NOW))             # 예전 저장본(fuelAt 없음)

        def boom(*a, **kw):
            raise AssertionError("낮 실행은 연비 API를 부르지 않는다")
        noon, info = k.build(morning, NOW + dt.timedelta(hours=5, minutes=30), self.KEYS, get=boom, session=Board([self.K8, self.OLD_POST]), sleep=lambda s: None)
        self.assertEqual((noon["status"], noon["fuelAt"], info["keyName"]), ("complete", morning["fuelAt"], "건너뜀(연비 목록은 오늘 받음)"))
        self.assertEqual(noon["seenKeys"], morning["seenKeys"])
        new = [x for x in noon["freeRepair"]["items"] if x["isNew"]]
        self.assertEqual([(x["no"], x["company"], x["tier"], x["units"]) for x in new], [("4874", "기아", "A", 77043)])
        self.assertEqual(noon["checks"][1]["newBeat"], 1)

    def test_details_waiting_for_the_next_run_do_not_make_the_run_partial(self):
        many = [(str(5000 - i), f"[기아] 차종 {i} - 무상수리", "2026-10-29") for i in range(8)]
        doc, _ = k.build(None, NOW, self.KEYS, get=api(BASE), session=Board(many), sleep=lambda s: None)
        self.assertEqual((doc["checks"][1]["status"], doc["checks"][1]["pending"], doc["status"]), ("partial", 2, "complete"))

    def test_one_side_failing_keeps_the_other(self):
        morning, _ = k.build(None, NOW, self.KEYS, get=api(BASE), session=Board([self.OLD_POST]), sleep=lambda s: None)
        morning["vehicles"] = [{"id": "kf:x", "firstSeen": "2026-10-29T06:10:00+09:00", "registered": "2026-10-28", "model": "m", "company": "현대차", "kind": "새 모델명"}]

        def boom(*a, **kw):
            raise ConnectionError("x")
        nxt = NOW + dt.timedelta(days=1)
        # 연비 API만 실패: 연비 결과는 그대로, 게시판 새 글은 저장, 상태는 일부
        doc, info = k.build(morning, nxt, self.KEYS, get=boom, session=Board([self.K8, self.OLD_POST]), sleep=lambda s: None)
        self.assertEqual((doc["status"], info["fuelFailed"]), ("partial", True))
        self.assertEqual(doc["vehicles"][0]["id"], "kf:x")
        self.assertEqual([c["status"] for c in doc["checks"]], ["failed", "ok"])
        self.assertEqual(doc["fuelAt"], morning["fuelAt"])
        self.assertTrue(any(x["no"] == "4874" for x in doc["freeRepair"]["items"]))
        # 게시판만 실패: 연비는 새로 받고, 게시판은 직전 구역 그대로(미확인 표시), 상태는 일부
        doc2, info2 = k.build(morning, nxt, self.KEYS, get=api(BASE), session=Board([], down=True), sleep=lambda s: None)
        self.assertEqual((doc2["status"], info2["fuelFailed"]), ("partial", False))
        self.assertEqual([c["status"] for c in doc2["checks"]], ["ok", "failed"])
        self.assertTrue(doc2["freeRepair"]["stale"])
        self.assertEqual(len(doc2["freeRepair"]["items"]), 1)
        # 12-23: 연비 목록만 실패한 실행의 로그는 앞 실행의 [신규] 표시를 이번 새 신고처럼 세지 않는다
        doc["vehicles"][0]["isNew"] = True
        line = k.fuel_log_line(doc, info)
        self.assertIn("연비 목록 못 읽음 — 저장본의 연비 쪽은 앞 실행 결과 그대로", line)
        self.assertNotIn("새 신고", line.split("(새 신고 표시도")[0])
        self.assertNotIn("None행", line)
        doc2["vehicles"] = [{"kind": "새 모델명", "isNew": True}, {"kind": "새 모델명", "isNew": True}, {"kind": "주행거리 변화", "isNew": True}]
        self.assertIn("새 신고 새 모델명 2·주행거리 변화 1", k.fuel_log_line(doc2, info2))
        doc2["vehicles"] = []
        self.assertIn("새 신고 0", k.fuel_log_line(doc2, info2))

    def test_radio_certs_section_and_carry_over_12_18(self):
        rows = [("2026-10-28", "A1", "특정소출력 무선기기", "RION 로봇 제어기", "현대자동차(주)"), ("2026-10-28", "X1", "무선랜", "AE-1", "(주)현대오토에버")]
        doc, info = k.build(None, NOW, self.KEYS, get=api(BASE), session=RadioBoard([self.OLD_POST], rows), sleep=lambda s: None, radio=True)
        self.assertEqual([c["source"] for c in doc["checks"]][2], "국립전파연구원 적합성평가(전파인증) 새 목록·처분 목록")
        self.assertEqual([(x["id"], x["company"], x["tier"]) for x in doc["radioCerts"]["items"]], [("rra:A1", "현대차", "A")])
        self.assertEqual((doc["status"], info["radio"]["newBeat"]), ("complete", 1))
        # radio를 끈 실행(낮 실행 등)은 직전 구역을 그대로 둔다 — 연비 목록을 새로 받아도
        doc2, _ = k.build(doc, NOW + dt.timedelta(days=1), self.KEYS, get=api(BASE), session=Board([self.OLD_POST]), sleep=lambda s: None)
        self.assertEqual(doc2["radioCerts"]["items"][0]["id"], "rra:A1")
        self.assertEqual(len(doc2["checks"]), 2)

    def test_free_repair_notice_is_checked_against_us_recalls_and_retiered(self):
        # 11-22: 국내 무상수리 공지 ↔ 미국 NHTSA 리콜(free_repair_us.py) — 미국 리콜이 두 달 넘게 앞서면 A
        class PalisadeBoard(Board):
            def post(self, url, data=None, headers=None, timeout=None):
                if "detail.do" in url:
                    self.calls += 1
                    return Resp("<table><tr><th>제작(수입)사</th><td>현대자동차(주)</td><th>차명</th><td>팰리세이드(LX2)</td></tr>"
                                "<tr><th>생산기간</th><td>2021-03-01 ~ 2022-05-31</td><th>대수</th><td>900 대</td></tr>"
                                "<tr><th>무상점검내용</th><td>ABS 모듈 내부 회로 단락 가능성이 확인됨에 따른 무상수리</td></tr></table>")
                return super().post(url, data, headers, timeout)

        class Json:
            status_code = 200

            def __init__(self, rows):
                self.rows = rows

            def json(self):
                return {"results": self.rows}
        urls = []

        def nhtsa(url, headers=None, timeout=None):
            urls.append(url)
            return Json([{"NHTSACampaignNumber": "25V900000", "ReportReceivedDate": "05/12/2025", "Component": "SERVICE BRAKES:ANTILOCK",
                          "Summary": "The ABS module may short circuit.", "ModelYear": "2021", "Model": "PALISADE"}])
        post = ("4890", "[현대] 팰리세이드 - ABS 모듈 관련 무상수리", "2026-10-29")
        tsb = {"campaign": "WTY900", "doc": "26-BR-001H", "kindName": "보증 연장", "mfrDate": "2026-07-01", "models": [{"model": "PALISADE", "years": ["2022"]}],
               "components": ["SERVICE BRAKES"], "summary": "Warranty extension for the ABS module.", "url": "https://static.nhtsa.gov/odi/tsbs/2026/MC-9.pdf"}
        # 12-12: 미국 결함조사(us-recalls 저장소 investigations)도 같은 차종·연식·부품 낱말로 붙는다
        inv = {"action": "PE26050", "type": "예비조사(PE)", "kind": "조사 개시", "opened": "2026-08-01", "models": "HYUNDAI PALISADE 2021~2022",
               "component": "SERVICE BRAKES, HYDRAULIC:ANTILOCK", "subject": "ABS module fire", "summary": "", "url": "https://www.nhtsa.gov/recalls?nhtsaId=PE26050"}
        doc, _ = k.build(None, NOW, self.KEYS, get=api(BASE), session=PalisadeBoard([post]), sleep=lambda s: None, us_get=nhtsa, tsbs=[tsb], invs=[inv])
        x = next(i for i in doc["freeRepair"]["items"] if i["no"] == "4890")
        self.assertEqual(len(urls), 3)       # 2021·2022·2023년형
        self.assertEqual((x["tier"], x["us"]["matches"][0]["campaign"]), ("A", "25V900000"))
        self.assertIn("국내 공지보다 328일 앞", x["why"])
        self.assertEqual(doc["checks"][1]["us"]["linked"], 1)
        self.assertEqual((doc["checks"][1]["us"]["tsbLinked"], x["usTsb"][0]["key"]), (1, "WTY900"))
        self.assertEqual((doc["checks"][1]["us"]["invLinked"], x["usInv"][0]["key"], x["usInv"][0]["models"]), (1, "PE26050", ["PALISADE 2021~2022"]))


if __name__ == "__main__":
    unittest.main()
