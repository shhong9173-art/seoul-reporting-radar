"""공장 부지 건축인허가 감시: 도로명→법정동코드·지번(도로명주소 API), 같은 번지 허가, 신축·증축 등급, 사용승인, 키 거부는 미설정(0건 아님)."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_building_watch as b  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 2, 7, 45, tzinfo=KST)
FACS = [{"id": "fac:1", "company": "KG스틸", "cmpnyNm": "케이지스틸 주식회사", "rnAdres": "충청남도 당진시 송악읍 북부산업로 1228"},
        {"id": "fac:2", "company": "현대차", "cmpnyNm": "현대자동차(주) 아산공장", "rnAdres": "충청남도 아산시 인주면 현대로 1077 (금성리)"}]
REGION_DB = {"여수시 화치동": [{"region_cd": "4613012000", "locatadd_nm": "전라남도 여수시 화치동"}]}
JUSO_DB = {"광산구 벽계길 17": ("광주광역시 광산구 하남동 1", "2920012300", "0", "1", "0"),
           "충청남도 당진시 송악읍 북부산업로 1228": ("충청남도 당진시 송악읍 고대리 1-1", "4427025031", "0", "1", "1"),
           "충청남도 아산시 인주면 현대로 1077": ("충청남도 아산시 인주면 금성리 196", "4420034022", "0", "196", "0")}


# 11-02 탐침 110(울주 온산읍 원산리 920): 기본개요 주용도가 빈 허가의 동별개요 — 컨테이너·강파이프 '가설건축물'
DONG_DB = {"0001": [{"mgmPmsrgstPk": "P3", "mainPurpsCdNm": "가설건축물", "strctCdNm": "컨테이너조", "totArea": "270"},
                    {"mgmPmsrgstPk": "P3", "mainPurpsCdNm": "가설건축물", "strctCdNm": "강파이프구조", "totArea": "281"},
                    {"mgmPmsrgstPk": "P4", "mainPurpsCdNm": "기타공장", "strctCdNm": "경량철골구조", "totArea": "1950"}]}


class Resp:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status


def permit(pk, kind="증축", purpose="공장", area="12500.5", day="20261020", use=""):
    return {"mgmPmsrgstPk": pk, "platPlc": "충청남도 당진시 송악읍 고대리 1-1번지", "archGbCdNm": kind, "mainPurpsCdNm": purpose,
            "totArea": area, "archArea": "8000", "archPmsDay": day, "stcnsSchedDay": "20261201", "realStcnsDay": "", "useAprDay": use, "bldNm": "제강공장"}


def fake(permits_by_bun, refuse=(), down=False):
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        calls.append((url, params))
        if url == b.JUSO:
            if down:
                raise type("ConnectTimeout", (Exception,), {})("HTTPSConnectionPool(host='x'): url: /a?confmKey=SECRET")
            if params["confmKey"] == "bad":
                return Resp(json.dumps({"results": {"common": {"errorCode": "E0001", "errorMessage": "승인되지 않은 KEY 입니다."}, "juso": None}}, ensure_ascii=False))
            hit = JUSO_DB.get(params["keyword"])
            road = ("광주광역시 " + params["keyword"]) if params["keyword"] == "광산구 벽계길 17" else params["keyword"]
            rows = [] if not hit else [{"roadAddrPart1": road, "jibunAddr": hit[0], "admCd": hit[1], "mtYn": hit[2], "lnbrMnnm": hit[3], "lnbrSlno": hit[4]}]
            return Resp(json.dumps({"results": {"common": {"errorCode": "0", "totalCount": str(len(rows))}, "juso": rows}}, ensure_ascii=False))
        key = params["serviceKey"]
        if url == b.REGION:
            rows = REGION_DB.get(params["locatadd_nm"], [])
            return Resp(json.dumps({"StanReginCd": [{"head": [{"totalCount": len(rows)}]}, {"row": rows}]}, ensure_ascii=False))
        if url == b.DONG:
            rows = DONG_DB.get(params["bun"], [])
            return Resp(json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": rows}, "totalCount": len(rows)}}}, ensure_ascii=False))
        if url == b.ARCH:
            if "arch" in refuse or key == "bad":
                return Resp('{"response":{"header":{"resultCode":"30"}}}', 403)
            allrows = permits_by_bun.get(params["bun"], [])
            n, pg = int(params.get("numOfRows", 100)), int(params.get("pageNo", 1))
            rows = allrows[(pg - 1) * n: pg * n]
            return Resp(json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": rows}, "totalCount": len(allrows)}}}, ensure_ascii=False))
        raise AssertionError(url)
    get.calls = calls
    return get


def go(keys, facs, juso="jk", **kw):
    kw.setdefault("sleep", lambda s: None)
    return b.run(keys, facs, juso_key=juso, **kw)


class Building(unittest.TestCase):
    def test_address_helpers(self):
        self.assertEqual(b.road_query("충청남도 아산시 인주면 현대로 1077 (금성리)"), "충청남도 아산시 인주면 현대로 1077")
        many = json.dumps({"results": {"common": {"errorCode": "0"}, "juso": [
            {"roadAddrPart1": "울산광역시 북구 염포로 700", "admCd": "3120010300", "mtYn": "1", "lnbrMnnm": "12", "lnbrSlno": "0"},
            {"roadAddrPart1": "울산광역시 북구 염포로 700-1", "admCd": "3120010300", "mtYn": "0", "lnbrMnnm": "99", "lnbrSlno": "0"}]}})
        self.assertEqual(b.juso_pick(many, "울산광역시 북구 염포로 700")["mtYn"], "1")  # exact road match wins
        with self.assertRaises(RuntimeError):
            b.juso_pick(many, "울산광역시 북구 염포로")  # two different lots, none exact
        with self.assertRaises(b.Refused):
            b.juso_pick(json.dumps({"results": {"common": {"errorCode": "E0014", "errorMessage": "개발승인키 기간이 만료되었습니다."}}}), "x")
        self.assertEqual(b.resolve_keys({"KR_FUEL_API_KEY": "a%2B", "CUSTOMS_API_KEY": "a+", "G2B_API_KEY": "c"}), [("KR_FUEL_API_KEY", "a+"), ("G2B_API_KEY", "c")])

    def test_baseline_then_new_permit_and_use_approval(self):
        get = fake({"0001": [permit("P1")], "0196": [permit("P9", kind="신축", area="200", day="20260101")]})
        first = go([("K", "good")], FACS, now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual(first["status"], "complete")
        self.assertEqual(first["parcelsResolved"], 2)
        self.assertEqual(first["parcels"]["fac:1"]["bun"], "0001")
        self.assertTrue(all(x["baseline"] and not x["isNew"] for x in first["permits"]))
        p1 = next(x for x in first["permits"] if x["id"] == "bld:P1")
        self.assertEqual((p1["tier"], p1["company"], p1["totArea"], p1["permitted"]), ("B", "KG스틸", 12500.5, "2026-10-20"))
        self.assertEqual(next(x for x in first["permits"] if x["id"] == "bld:P9")["tier"], "C")  # 300㎡ 미만

        get2 = fake({"0001": [permit("P1", use="20261030"), permit("P2", kind="대수선", area="900", day="20261028")]})
        second = go([("K", "good")], FACS, now=NOW + dt.timedelta(days=7), previous=first, get=get2, sleep=lambda s: None)
        new = {x["id"]: x for x in second["permits"] if x["isNew"]}
        self.assertEqual(set(new), {"bld:P1", "bld:P2"})
        self.assertEqual((new["bld:P1"]["kind"], new["bld:P1"]["tier"]), ("사용승인(준공)", "B"))
        self.assertEqual((new["bld:P2"]["kind"], new["bld:P2"]["tier"]), ("새 허가", "B"))
        self.assertFalse(any(u == b.JUSO for u, _ in get2.calls))  # 번지는 저장분 재사용
        # 다음 실행에도 준공 허가는 '사용승인(준공)' 그대로(11-22 운영: 다음 실행이 '새 허가'로 되돌려 오늘 날짜 '건축허가'로 떴다)
        third = go([("K", "good")], FACS, now=NOW + dt.timedelta(days=8), previous=second, get=get2, sleep=lambda s: None)
        p1 = next(x for x in third["permits"] if x["id"] == "bld:P1")
        self.assertEqual((p1["kind"], p1["tier"], p1["changedAt"], p1["isNew"]), ("사용승인(준공)", "B", new["bld:P1"]["changedAt"], False))
        # 이미 '새 허가'로 되돌아간 저장분도 고친다
        broken = json.loads(json.dumps(second))
        next(x for x in broken["permits"] if x["id"] == "bld:P1")["kind"] = "새 허가"
        fixed = go([("K", "good")], FACS, now=NOW + dt.timedelta(days=8), previous=broken, get=get2, sleep=lambda s: None)
        self.assertEqual(next(x for x in fixed["permits"] if x["id"] == "bld:P1")["kind"], "사용승인(준공)")

    def test_old_permit_first_seen_months_later_is_c(self):
        # 11-22 운영: 월간 갱신으로 처음 잡힌 옛 허가(허가 2025-12-01·준공 2026-03-31)가 B — 처음 본 날 이미 석 달 넘게 지난 일은 C
        self.assertTrue(b.stale_at_first_seen({"permitted": "2025-12-01", "started": "2025-12-08", "useApproved": "2026-03-31", "firstSeen": "2026-11-22T02:27:00+09:00"}))
        self.assertFalse(b.stale_at_first_seen({"permitted": "2026-10-14", "firstSeen": "2026-11-22T02:27:00+09:00"}))      # 39일 — 그대로
        self.assertFalse(b.stale_at_first_seen({"permitted": "2026-04-01", "startPlanned": "2026-12-01", "firstSeen": "2026-11-22T02:27:00+09:00"}))  # 착공 예정이 앞
        self.assertFalse(b.stale_at_first_seen({"firstSeen": "2026-11-22"}))
        old = dict(permit("P7"), archPmsDay="20260720", stcnsSchedDay="20260722", realStcnsDay="20260725", useAprDay="20260801")
        first = go([("K", "good")], FACS[:1], now=NOW, previous=None, get=fake({"0001": [permit("P1")]}), sleep=lambda s: None)
        second = go([("K", "good")], FACS[:1], now=NOW + dt.timedelta(days=7), previous=first, get=fake({"0001": [permit("P1"), old]}), sleep=lambda s: None)
        p7 = next(x for x in second["permits"] if x["id"] == "bld:P7")
        self.assertEqual((p7["tier"], p7.get("staleAtFirstSeen"), p7["isNew"]), ("C", True, True))
        recent = dict(permit("P8"), archPmsDay="20260801", useAprDay="20260815")
        third = go([("K", "good")], FACS[:1], now=NOW + dt.timedelta(days=7), previous=first, get=fake({"0001": [permit("P1"), recent]}), sleep=lambda s: None)
        p8 = next(x for x in third["permits"] if x["id"] == "bld:P8")
        self.assertEqual((p8["tier"], p8.get("staleAtFirstSeen")), ("B", None))   # 처음 본 날(NOW+7일) 기준 준공 08-15는 석 달 안

    def test_building_named_for_another_company_is_c_and_so_is_its_use_approval(self):
        # 11-22 운영: LG화학 청주공장 본번의 다른 필지 '(주)LG생활건강 청주공장' 증축(연면적 154,848㎡) 사용승인이 B로 떴다
        other = dict(permit("P5"), bldNm="(주)이웃화학 청주공장")
        own = dict(permit("P6"), bldNm="케이지스틸(주) 제강공장")
        first = go([("K", "good")], FACS[:1], now=NOW, previous=None, get=fake({"0001": [other, own]}), sleep=lambda s: None)
        by = {x["id"]: x for x in first["permits"]}
        self.assertEqual((by["bld:P5"]["tier"], by["bld:P5"]["otherName"]), ("C", "이웃화학"))
        self.assertEqual(by["bld:P6"]["tier"], "B")
        self.assertNotIn("otherName", by["bld:P6"])
        second = go([("K", "good")], FACS[:1], now=NOW + dt.timedelta(days=7), previous=first, sleep=lambda s: None,
                    get=fake({"0001": [dict(other, useAprDay="20261029"), dict(own, useAprDay="20261029")]}))
        by = {x["id"]: x for x in second["permits"]}
        self.assertEqual((by["bld:P5"]["kind"], by["bld:P5"]["tier"]), ("사용승인(준공)", "C"))
        self.assertEqual((by["bld:P6"]["kind"], by["bld:P6"]["tier"]), ("사용승인(준공)", "B"))
        names = {"LG화학": ["LG화학", "엘지화학", "LG화학"], "포스코": ["포스코"]}
        self.assertEqual(b.other_company("(주)LG생활건강 청주공장", "LG화학", names), "LG생활건강")
        self.assertIsNone(b.other_company("(주)엘지화학청주공장", "LG화학", names))
        self.assertIsNone(b.other_company("㈜포스코 광양제철소 제2냉연공장 증축", "포스코", names))
        self.assertIsNone(b.other_company("제강공장", "LG화학", names))      # 법인 표기 없으면 판단 안 함
        self.assertIsNone(b.other_company("(주)아무개", "모르는회사", names))   # 설정에 없는 회사는 판단 안 함

    def test_small_permit_with_no_purpose_anywhere_is_c(self):
        # 11-22 운영(월간 갱신분): '(주)포스코 부지 · 용도 미기재 · 연면적 342㎡'·'(주)엘지화학 용성1-1단지 · 용도 미기재 · 324㎡'가 B
        base = {"archGbCdNm": "신축", "mainPurpsCdNm": None, "sameLot": True}
        self.assertEqual(b.tier_of(dict(base, totArea=342.0)), "C")
        self.assertEqual(b.tier_of(dict(base, totArea=342.0, dongs=[])), "C")
        self.assertEqual(b.tier_of(dict(base, totArea=342.0, dongs=[{"purpose": "공장"}])), "B")      # 동별 용도가 공장이면 다시 B
        self.assertEqual(b.tier_of(dict(base, totArea=7866.0)), "A")                                  # 1,000㎡ 넘는 신축은 그대로
        self.assertEqual(b.tier_of(dict(base, totArea=500.0, mainPurpsCdNm="공장")), "B")

    def test_permit_without_main_purpose_gets_dong_purposes_and_temporary_is_c(self):
        get = fake({"0001": [permit("P1")]})
        first = go([("K", "good")], FACS[:1], now=NOW, previous=None, get=get)
        get2 = fake({"0001": [permit("P1"), permit("P3", kind="신축", purpose="", area="551", day="20261029"),
                              permit("P4", kind="신축", purpose="", area="1950", day="20261030")]})
        second = go([("K", "good")], FACS[:1], now=NOW + dt.timedelta(days=7), previous=first, get=get2)
        by = {x["id"]: x for x in second["permits"]}
        self.assertEqual([d["purpose"] for d in by["bld:P3"]["dongs"]], ["가설건축물", "가설건축물"])
        self.assertEqual(by["bld:P3"]["tier"], "C")                 # 가설건축물만 — 공장 신·증설 아님
        self.assertEqual((by["bld:P4"]["tier"], by["bld:P4"]["purposeFrom"]), ("A", "동별개요"))
        self.assertIsNone(by["bld:P1"].get("dongs"))                 # 주용도가 있는 허가는 묻지 않음
        self.assertEqual(sum(1 for u, _ in get2.calls if u == b.DONG), 1)
        # 다음 실행은 저장된 동별 용도를 그대로 쓰고 다시 묻지 않는다
        get3 = fake({"0001": [permit("P1"), permit("P3", kind="신축", purpose="", area="551", day="20261029")]})
        third = go([("K", "good")], FACS[:1], now=NOW + dt.timedelta(days=14), previous=second, get=get3)
        self.assertEqual(next(x for x in third["permits"] if x["id"] == "bld:P3")["tier"], "C")
        self.assertEqual(sum(1 for u, _ in get3.calls if u == b.DONG), 0)
        self.assertEqual(b.dong_label(by["bld:P3"]["dongs"]), "가설건축물 2동")

    def test_other_lot_on_same_bun_is_one_tier_lower_and_errors_are_counted(self):
        own = permit("P1")  # 고대리 1-1번지 = KG스틸 parcel 1-1
        other = dict(permit("P3"), platPlc="충청남도 당진시 송악읍 고대리 1-7번지")
        doc = go([("K", "good")], FACS, now=NOW, previous=None, get=fake({"0001": [own, other]}), sleep=lambda s: None)
        got = {x["id"]: (x["sameLot"], x["tier"]) for x in doc["permits"]}
        self.assertEqual(got["bld:P1"], (True, "B"))   # 증축: the area is the whole building
        self.assertEqual(got["bld:P3"], (False, "C"))
        self.assertEqual(b.tier_of({"archGbCdNm": "신축", "totArea": 5000.0, "sameLot": True}), "A")
        self.assertEqual(b.tier_of({"archGbCdNm": "증축", "totArea": 66680.0, "sameLot": True}), "B")
        self.assertEqual(b.lot_of({"bun": "0001", "ji": "0007"}), (1, 7))

        calls = {"n": 0}
        base = fake({"0001": [own]})

        def flaky(url, params=None, headers=None, timeout=None):
            if url == b.ARCH and params["bun"] == "0196":
                calls["n"] += 1
                return Resp("<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>22</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
            return base(url, params=params, headers=headers, timeout=timeout)
        doc2 = go([("K", "good")], FACS, now=NOW, previous=None, get=flaky, sleep=lambda s: None)
        self.assertEqual(calls["n"], 3)  # retried twice
        self.assertIn("1개 번지 조회 실패(응답 코드 22 1)", doc2["checks"][1]["error"])
        self.assertEqual([(x["company"], x["error"]) for x in doc2["archFailed"]], [("현대차", "응답 코드 22")])

    def test_weekday_retry_reads_only_monday_failed_lots(self):
        # 11-03: 월요일 실행에서 4개 번지가 조회 실패(빈 응답 3·HTTP 503 1)한 채 다음 월요일까지 미확인으로 남았다
        own = permit("P1")
        base = fake({"0001": [own], "0196": [permit("P9", kind="신축", area="2000", day="20261101")]})

        def flaky(url, params=None, headers=None, timeout=None):
            if url == b.ARCH and params["bun"] == "0196":
                return Resp("<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>22</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
            return base(url, params=params, headers=headers, timeout=timeout)
        monday = go([("K", "good")], FACS, now=NOW, previous=None, get=flaky)
        self.assertEqual(len(monday["archFailed"]), 1)
        tue = NOW + dt.timedelta(days=1)
        only = b.retry_lots(monday, tue, env={"GITHUB_EVENT_NAME": "workflow_dispatch"})
        self.assertEqual(only, {monday["archFailed"][0]["parcel"]})
        get = fake({"0001": [own], "0196": [permit("P9", kind="신축", area="2000", day="20261101")]})
        doc = go([("K", "good")], FACS, now=tue, previous=monday, get=get, only=only)
        asked = [p["bun"] for u, p in get.calls if u == b.ARCH]
        self.assertEqual(set(asked), {"0196"})                       # 실패 번지만
        self.assertFalse(any(u == b.JUSO for u, _ in get.calls))       # 주소 변환은 다시 안 함
        self.assertEqual((doc["status"], doc["archFailed"]), ("complete", []))
        arch = next(c for c in doc["checks"] if c["source"] == "건축인허가")
        self.assertEqual((arch["status"], arch["retried"]), ("ok", 1))
        self.assertIn("bld:P1", {x["id"] for x in doc["permits"]})    # 월요일 결과는 그대로
        self.assertTrue(next(x for x in doc["permits"] if x["id"] == "bld:P9")["baseline"])  # 처음 본 번지는 기준선
        # 실패 없으면 건너뜀, 월요일·강제는 전체
        self.assertEqual(b.retry_lots(doc, tue + dt.timedelta(days=1), env={}), set())
        self.assertIsNone(b.retry_lots(monday, NOW + dt.timedelta(days=7), env={}))
        self.assertIsNone(b.retry_lots(monday, tue, env={"FORCE_RUN": "1"}))

    def test_big_parcel_is_paged_and_empty_body_is_retried(self):
        many = [permit(f"Q{i}", day="20261001") for i in range(140)]
        base = fake({"0001": many})
        seen = {"empty": 0}

        def get(url, params=None, headers=None, timeout=None):
            if url == b.ARCH and params["bun"] == "0001" and params["pageNo"] == 1 and not seen["empty"]:
                seen["empty"] += 1
                return Resp("")  # HTTP 200, no body
            return base(url, params=params, headers=headers, timeout=timeout)
        doc = go([("K", "good")], FACS, now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual(sum(1 for x in doc["permits"] if x["id"].startswith("bld:Q")), 140)
        self.assertEqual(doc["checks"][1]["status"], "ok")
        self.assertEqual(b.error_kind(RuntimeError("빈 응답")), "빈 응답")

    def test_rows_trimmed_at_keep_max_do_not_come_back_as_new(self):
        keep = b.KEEP_MAX
        b.KEEP_MAX = 2
        try:
            first = go([("K", "good")], FACS, now=NOW, previous=None,
                       get=fake({"0001": [permit("A1", day="20261001"), permit("A2", day="20261005"), permit("A0", day="20260901")]}), sleep=lambda s: None)
            self.assertEqual({x["id"] for x in first["permits"]}, {"bld:A1", "bld:A2"})  # A0 trimmed
            second = go([("K", "good")], FACS, now=NOW + dt.timedelta(days=7), previous=first,
                        get=fake({"0001": [permit("A1", day="20261001"), permit("A2", day="20261005"), permit("A0", day="20260901"),
                                           permit("A3", day="20261030")]}), sleep=lambda s: None)
            self.assertEqual([x["id"] for x in second["permits"] if x["isNew"]], ["bld:A3"])
        finally:
            b.KEEP_MAX = keep

    def test_repair_of_the_first_paged_run(self):
        first = go([("K", "good")], FACS, now=NOW, previous=None, get=fake({"0001": [permit("P1")]}), sleep=lambda s: None)
        stamp = (NOW + dt.timedelta(hours=1)).isoformat(timespec="seconds")
        bad = dict(first, generatedAt=stamp, pagedMarked=None,
                   permits=first["permits"] + [dict(first["permits"][0], id="bld:P8", firstSeen=stamp, baseline=False, isNew=True)])
        again = go([("K", "good")], FACS, now=NOW + dt.timedelta(hours=2), previous=bad,
                   get=fake({"0001": [permit("P1"), permit("P8")]}), sleep=lambda s: None)
        p8 = next(x for x in again["permits"] if x["id"] == "bld:P8")
        self.assertEqual((p8["baseline"], p8["isNew"]), (True, False))
        self.assertTrue(again["pagedMarked"])

    def test_second_repair_marks_cleanly_paged_lots(self):
        first = go([("K", "good")], FACS, now=NOW, previous=None, get=fake({"0001": [permit("P1")], "0196": [permit("H1")]}), sleep=lambda s: None)
        stamp = (NOW + dt.timedelta(hours=1)).isoformat(timespec="seconds")
        kg = first["parcels"]["fac:1"]
        prev = dict(first, generatedAt=stamp, archPagedMarked=None,
                    parcels={k: {kk: vv for kk, vv in v.items() if kk != "archPaged"} for k, v in first["parcels"].items()},
                    archFailed=[{"company": "KG스틸", "plant": "케이지스틸 주식회사", "parcel": kg["jibun"], "error": "빈 응답"}],
                    permits=first["permits"] + [dict(first["permits"][0], id="bld:P7", firstSeen=stamp, baseline=False, isNew=True)])
        nxt = go([("K", "good")], FACS, now=NOW + dt.timedelta(days=4), previous=prev,
                 get=fake({"0001": [permit("P1"), permit("P7"), permit("P5", day="20261101")], "0196": [permit("H1"), permit("H2", day="20261101")]}),
                 sleep=lambda s: None)
        got = {x["id"]: x["isNew"] for x in nxt["permits"]}
        self.assertFalse(got["bld:P7"])  # stored as new by the bad run: repaired
        self.assertFalse(got["bld:P5"])  # KG스틸 lot failed in that run: first clean paging is its baseline
        self.assertTrue(got["bld:H2"])   # 현대차 lot was paged cleanly: really new

    def test_lot_addresses_merged_province_and_dropped_plants(self):
        facs = FACS + [{"id": "fac:5", "company": "DL케미칼", "cmpnyNm": "디엘케미칼(주) 여수 HDPE공장", "rnAdres": "전남광주통합특별시 여수시 화치동 48-26번지"},
                       {"id": "fac:6", "company": "현대모비스", "cmpnyNm": "현대모비스(주)", "rnAdres": "전남광주통합특별시 광산구 벽계길 17"},
                       {"id": "fac:7", "company": "넥센타이어", "cmpnyNm": "넥센타이어", "rnAdres": "서울특별시 강서구 가양동 0번지"}]
        get = fake({"0048": [permit("D1")], "0001": [permit("P1")]})
        doc = go([("K", "good")], facs, now=NOW, previous=None, get=get, sleep=lambda s: None)
        p5, p6, p7 = (doc["parcels"][k] for k in ("fac:5", "fac:6", "fac:7"))
        self.assertEqual((p5["sigunguCd"], p5["bjdongCd"], p5["bun"], p5["ji"], p5["from"]), ("46130", "12000", "0048", "0026", "지번 주소"))
        self.assertEqual((p6["sigunguCd"], p6["bun"]), ("29200", "0001"))  # found without the merged province name
        self.assertEqual(p7["error"], "주소에 번지 없음(0번지)")
        self.assertFalse(any(u == b.JUSO and "화치동" in p["keyword"] for u, p in get.calls))  # lot address: no juso call
        # a plant dropped from the list: its permits stay stored but are marked
        later = go([("K", "good")], FACS[1:], now=NOW + dt.timedelta(days=7), previous=doc, get=fake({}), sleep=lambda s: None)
        self.assertTrue(next(x for x in later["permits"] if x["id"] == "bld:P1")["orphan"])

    def test_unresolved_plants_are_listed(self):
        facs = FACS + [{"id": "fac:9", "company": "세아", "cmpnyNm": "세아베스틸", "rnAdres": "전라북도 군산시 없는로 1"}]
        doc = go([("K", "good")], facs, now=NOW, previous=None, get=fake({}), sleep=lambda s: None)
        self.assertEqual(doc["unresolved"], [{"company": "세아", "plant": "세아베스틸", "road": "전라북도 군산시 없는로 1", "error": "지번 못 찾음"}])

    def test_first_real_run_after_unset_is_baseline(self):
        unset = go([("K", "good")], FACS, juso=None, now=NOW, previous=None, get=fake({}), sleep=lambda s: None)
        self.assertEqual(unset["status"], "unset")
        doc = go([("K", "good")], FACS, now=NOW, previous=unset, get=fake({"0001": [permit("P1")]}), sleep=lambda s: None)
        self.assertTrue(all(x["baseline"] and not x["isNew"] for x in doc["permits"]))

    def test_time_budget_saves_progress(self):
        facs = FACS + [dict(FACS[0], id="fac:3")]
        get = fake({"0001": [permit("P1")]})
        doc = go([("K", "good")], facs, now=NOW, previous=None, get=get, sleep=lambda s: None)
        t = iter([0, 0, 0, b.ADDR_BUDGET_S + 1] + [b.ADDR_BUDGET_S + 1] * 20)
        cut = go([("K", "good")], facs, now=NOW, previous=None, get=fake({"0001": [permit("P1")]}), sleep=lambda s: None, clock=lambda: next(t))
        self.assertEqual(cut["status"], "partial")
        self.assertIn("남은 1곳", cut["checks"][0]["error"])
        self.assertEqual(cut["parcelsResolved"], 2)
        later = fake({"0001": [permit("P1")]})
        done = go([("K", "good")], facs, now=NOW + dt.timedelta(days=7), previous=cut, get=later, sleep=lambda s: None)
        self.assertEqual(done["parcelsResolved"], 3)
        self.assertEqual(sum(1 for u, _ in later.calls if u == b.JUSO), 1)  # only the one left over

    def test_parcel_seen_first_after_the_baseline_is_its_own_baseline(self):
        # run 1 resolves only 현대차's parcel (time limit); run 2 adds KG스틸's: its existing permits are not 'new'
        t = iter([0, 0] + [b.ADDR_BUDGET_S + 1] * 30)
        facs = [FACS[1], FACS[0]]
        first = go([("K", "good")], facs, now=NOW, previous=None, get=fake({"0196": [permit("P9")]}), sleep=lambda s: None, clock=lambda: next(t))
        self.assertEqual(first["parcelsResolved"], 1)
        second = go([("K", "good")], facs, now=NOW + dt.timedelta(days=7), previous=first,
                       get=fake({"0196": [permit("P9"), permit("P10", day="20261105")], "0001": [permit("P1")]}), sleep=lambda s: None)
        got = {x["id"]: (x["baseline"], x["isNew"]) for x in second["permits"]}
        self.assertEqual(got["bld:P1"], (True, False))   # first look at KG스틸's parcel
        self.assertEqual(got["bld:P10"], (False, True))  # really new at a parcel already watched
        # TTL re-resolution of the same parcel keeps its first-look stamp
        aged = dict(second, parcels={k: dict(v, checkedAt="2026-01-01T00:00:00+09:00") for k, v in second["parcels"].items()})
        third = go([("K", "good")], facs, now=NOW + dt.timedelta(days=14), previous=aged,
                      get=fake({"0196": [permit("P9"), permit("P10", day="20261105")], "0001": [permit("P1"), permit("P2", day="20261110")]}), sleep=lambda s: None)
        self.assertEqual(next(x for x in third["permits"] if x["id"] == "bld:P2")["isNew"], True)

    def test_state_before_first_look_stamps(self):
        first = go([("K", "good")], FACS, now=NOW, previous=None, get=fake({"0001": [permit("P1")]}), sleep=lambda s: None)
        old = dict(first, archFirstMarked=None, parcels={k: {kk: vv for kk, vv in v.items() if kk != "archFirst"} for k, v in first["parcels"].items()})
        second = go([("K", "good")], FACS, now=NOW + dt.timedelta(days=4), previous=old,
                       get=fake({"0001": [permit("P1"), permit("P2", day="20261101")]}), sleep=lambda s: None)
        self.assertTrue(next(x for x in second["permits"] if x["id"] == "bld:P2")["isNew"])
        t2 = iter([0] * 4 + [b.TOTAL_BUDGET_S + 1] * 20)
        arch_cut = go([("K", "good")], FACS, now=NOW, previous=None, get=fake({}), sleep=lambda s: None, clock=lambda: next(t2))
        self.assertEqual((arch_cut["checks"][1]["pending"], arch_cut["checks"][1]["pendingWhat"]), (1, "번지"))   # 12-17: 시간 한도만이면 실패 아닌 대기
        self.assertNotIn("error", arch_cut["checks"][1])
        self.assertEqual(arch_cut["status"], "partial")

    def test_time_limit_rotates_to_least_recently_queried_parcels_12_07(self):
        # 12-07: 시간 한도에 걸리면 늘 같은 뒤쪽 번지가 남았다 — 오래 묻지 않은 번지부터
        def one_query_clock(get):
            return lambda: b.TOTAL_BUDGET_S + 1 if any(u == b.ARCH for u, _ in get.calls) else 0
        g1 = fake({"0001": [permit("P1")], "0196": [permit("P9")]})
        first = go([("K", "good")], FACS, now=NOW, previous=None, get=g1, clock=one_query_clock(g1))
        self.assertEqual([p["bun"] for u, p in g1.calls if u == b.ARCH], ["0196"])          # 이 규칙 첫 실행은 목록 거꾸로(늘 남던 뒤쪽 — 현대차 아산)
        self.assertEqual(first["checks"][1]["pending"], 1)
        g2 = fake({"0001": [permit("P1")], "0196": [permit("P9")]})
        second = go([("K", "good")], FACS, now=NOW + dt.timedelta(days=1), previous=first, get=g2, clock=one_query_clock(g2))
        self.assertEqual([p["bun"] for u, p in g2.calls if u == b.ARCH], ["0001"])          # 다음 실행은 남았던 번지(KG스틸 당진)부터
        g3 = fake({"0001": [permit("P1")], "0196": [permit("P9")]})
        go([("K", "good")], FACS, now=NOW + dt.timedelta(days=2), previous=second, get=g3, clock=one_query_clock(g3))
        self.assertEqual([p["bun"] for u, p in g3.calls if u == b.ARCH], ["0196"])          # 그다음은 다시 가장 오래된 번지

    def test_weekday_retry_also_reads_lots_left_by_the_time_limit_12_17(self):
        # 12-14 월요일 '시간 한도 — 남은 134개 번지 미조회'가 화~목 재시도에서 '조회 실패 번지 없음 — 건너뜀'으로 한 주 내내 남았다
        def one_query_clock(get):
            return lambda: b.TOTAL_BUDGET_S + 1 if any(u == b.ARCH for u, _ in get.calls) else 0
        g1 = fake({"0001": [permit("P1")], "0196": [permit("P9")]})
        monday = go([("K", "good")], FACS, now=NOW, previous=None, get=g1, clock=one_query_clock(g1))
        self.assertEqual((monday["archFailed"], len(monday["archLeft"])), ([], 1))
        left = monday["archLeft"][0]["parcel"]
        tue = NOW + dt.timedelta(days=1)
        only = b.retry_lots(monday, tue, env={"GITHUB_EVENT_NAME": "workflow_dispatch"})
        self.assertEqual(only, {left})
        g2 = fake({"0001": [permit("P1")], "0196": [permit("P9")]})
        doc = go([("K", "good")], FACS, now=tue, previous=monday, get=g2, only=only)
        self.assertEqual([p["bun"] for u, p in g2.calls if u == b.ARCH], ["0001"])        # 남았던 번지만
        arch = next(c for c in doc["checks"] if c["source"] == "건축인허가")
        self.assertEqual((doc["status"], arch["status"], arch["retried"], doc["archLeft"]), ("complete", "ok", 1, []))
        self.assertEqual(b.retry_lots(doc, tue + dt.timedelta(days=1), env={}), set())     # 다 읽었으면 다음 평일은 건너뜀

    def test_monday_afternoon_continues_the_morning_run_12_17(self):
        # 12-17: 공장 305곳 번지를 월요일 아침 한 번(25분)에 다 묻지 못한다 — 월요일 13:30 칸은 그날 아침 실행을 이어 묻는다(NOW는 월요일 07:45)
        morning = {"baselineSince": "2026-10-26T07:50:00+09:00", "generatedAt": NOW.isoformat(),
                   "archFailed": [], "archLeft": [{"company": "현대차", "plant": "가상 공장", "parcel": "가상시 가상동 1"}]}
        afternoon = NOW.replace(hour=13, minute=30)
        self.assertEqual(b.retry_lots(morning, afternoon, env={}), {"가상시 가상동 1"})
        self.assertEqual(b.retry_lots(dict(morning, archLeft=[]), afternoon, env={}), set())          # 다 읽었으면 건너뜀
        last_week = dict(morning, generatedAt=(NOW - dt.timedelta(days=4)).isoformat())
        self.assertIsNone(b.retry_lots(last_week, afternoon, env={}))                               # 아침 실행이 없었으면 전체
        self.assertIsNone(b.retry_lots(last_week, NOW, env={}))                                      # 월요일 아침은 전체
        dawn = dict(morning, generatedAt=NOW.replace(hour=3).isoformat())
        self.assertIsNone(b.retry_lots(dawn, NOW, env={}))                                           # 새벽 push 실행이 있었어도 아침 칸은 전체

    def test_push_runs_only_continue_never_a_full_run_12_17(self):
        # 12-17: 머지 push 실행 세 번이 모두 전체 실행이라 이어 묻기로 줄인 남은 번지(205)를 매번 처음부터 되돌렸다
        prev = {"baselineSince": "2026-10-26T07:50:00+09:00", "generatedAt": (NOW + dt.timedelta(days=3)).isoformat(),
                "archFailed": [{"parcel": "가상시 가상동 2"}], "archLeft": [{"company": "현대차", "plant": "가상 공장", "parcel": "가상시 가상동 1"}]}
        push = {"GITHUB_EVENT_NAME": "push"}
        thu = NOW + dt.timedelta(days=3, hours=9)                                                    # 목요일 16:45
        self.assertEqual(b.retry_lots(prev, thu, env=push), {"가상시 가상동 1", "가상시 가상동 2"})
        self.assertEqual(b.retry_lots(dict(prev, archFailed=[], archLeft=[]), thu, env=push), set())   # 남은 게 없으면 건너뜀
        self.assertEqual(b.retry_lots(prev, NOW, env=push), {"가상시 가상동 1", "가상시 가상동 2"})     # 월요일 아침 push도 전체가 아니다
        self.assertIsNone(b.retry_lots(prev, NOW, env={"GITHUB_EVENT_NAME": "schedule"}))           # 월요일 예약은 전체
        self.assertIsNone(b.retry_lots(prev, thu, env={**push, "FORCE_RUN": "1"}))                    # 강제는 전체
        self.assertIsNone(b.retry_lots({"generatedAt": thu.isoformat()}, thu, env=push))             # 기준선이 없으면 전체

    def test_stale_factories_are_still_watched_12_17(self):
        # 12-17: 공장등록 질의가 실패한 회사의 공장(kr-official stale=True — 지난 기록 유지)을 빼서 311→194곳, 허가 593건이 숨김이 됐다
        official = {"factories": [dict(FACS[0], stale=True), FACS[1], {"id": "fac:x"}, {"rnAdres": "주소만"}]}
        self.assertEqual([f["id"] for f in b.usable_factories(official)], [FACS[0]["id"], FACS[1]["id"]])
        self.assertEqual(b.usable_factories(None), [])
        first = go([("K", "good")], FACS, now=NOW, previous=None, get=fake({"0001": [permit("P1")]}), sleep=lambda s: None)
        again = go([("K", "good")], b.usable_factories({"factories": [dict(f, stale=True) for f in FACS]}), now=NOW + dt.timedelta(days=1),
                   previous=first, get=fake({"0001": [permit("P1")]}), sleep=lambda s: None)
        self.assertFalse([x for x in again["permits"] if x.get("orphan")])          # 다시 못 확인한 공장의 허가는 숨기지 않는다

    def test_time_limit_with_failures_is_still_a_failure(self):
        def one_query_clock(get):
            return lambda: b.TOTAL_BUDGET_S + 1 if sum(1 for u, _ in get.calls if u == b.ARCH) >= 3 else 0
        g = fake({"0001": [permit("P1")]})

        def flaky(url, params=None, headers=None, timeout=None):
            if url == b.ARCH and params["bun"] == "0196":
                g.calls.append((url, params))
                return Resp("<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>22</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
            return g(url, params=params, headers=headers, timeout=timeout)
        flaky.calls = g.calls
        doc = go([("K", "good")], FACS, now=NOW, previous=None, get=flaky, sleep=lambda s: None, clock=one_query_clock(g))
        arch = doc["checks"][1]
        self.assertIn("번지 조회 실패", arch["error"])
        self.assertNotIn("pending", arch)

    def test_refused_key_is_unset_and_next_key_is_tried(self):
        get = fake({"0001": [permit("P1")]})
        doc = go([("CUSTOMS_API_KEY", "bad"), ("G2B_API_KEY", "good")], FACS, now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual(doc["status"], "complete")
        no_juso = go([("K", "good")], FACS, juso=None, now=NOW, previous=None, get=fake({}), sleep=lambda s: None)
        self.assertEqual(no_juso["status"], "unset")
        self.assertIn("JUSO_CONFM_KEY 없음", no_juso["checks"][0]["error"])
        bad_juso = go([("K", "good")], FACS, juso="bad", now=NOW, previous=None, get=fake({}), sleep=lambda s: None)
        self.assertEqual(bad_juso["status"], "unset")
        self.assertIn("E0001", bad_juso["checks"][0]["error"])
        arch_refused = go([("K", "good")], FACS, now=NOW, previous=None, get=fake({}, refuse=("arch",)), sleep=lambda s: None)
        self.assertEqual([c["status"] for c in arch_refused["checks"]], ["ok", "unset"])
        self.assertIn("15136267 건축인허가", arch_refused["checks"][1]["error"])
        self.assertEqual(b.run([], FACS, now=NOW)["status"], "unset")

    def test_one_address_error_is_partial_12_19(self):
        inner = fake({})
        def get(url, params=None, **kw):
            if url == b.JUSO and params["keyword"].startswith("충청남도 아산시"):
                raise type("ReadTimeout", (Exception,), {})("HTTPSConnectionPool(host='x'): url: /a?confmKey=SECRET")
            return inner(url, params, **kw)
        doc = go([("K", "good")], FACS, now=NOW, previous=None, get=get, sleep=lambda s: None)
        addr = doc["checks"][0]
        self.assertEqual([addr["status"], addr["returned"], addr["failed"]], ["partial", 1, 1])
        self.assertIn("오류 1곳", addr["error"])
        self.assertEqual(doc["status"], "partial")
        self.assertNotIn("SECRET", json.dumps(doc))

    def test_unreachable_address_service_stops_early_and_keeps_no_url(self):
        facs = [dict(FACS[0], id=f"fac:{i}") for i in range(10)]
        get = fake({}, down=True)
        doc = go([("K", "good")], facs, now=NOW, previous=None, get=get, sleep=lambda s: None)
        self.assertEqual(sum(1 for u, _ in get.calls if u == b.JUSO), b.CONNECT_STREAK)
        self.assertEqual(doc["checks"][0]["status"], "failed")
        self.assertIn("남은 7곳", doc["checks"][0]["error"])
        self.assertEqual(doc["status"], "failed")
        self.assertNotIn("SECRET", json.dumps(doc))


if __name__ == "__main__":
    unittest.main()
