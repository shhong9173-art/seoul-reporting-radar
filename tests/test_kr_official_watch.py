"""Domestic official watch: factory registry parsing (real XML layout), affiliate filtering, change events, paging,
gazette legislative notice filtering, failures kept as failures."""
import datetime as dt
import json
import re
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_official_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 27, 8, 10, tzinfo=KST)
CFG = {"companies": [
    {"company": "포스코", "queries": ["포스코"], "accept": "^포스코(?:\\S{0,8}(?:제철소|공장|사업장|연구소))?$"},
    {"company": "현대차", "queries": ["현대자동차"], "accept": "^현대자동차(?!써비스|정비|판매|부품)"},
]}


def fac(no, name, addr="경상북도 포항시 남구 동해안로 6261", emp="9000", reg="19730703", product="열연강판", induty="제철업"):
    return {"fctryManageNo": no, "cmpnyNm": name, "rnAdres": addr, "rprsntvNm": "대표", "cvplChrgOrgnztNm": "경상북도 포항시",
            "allEmplyCo": emp, "frstFctryRegistDe": reg, "indutyNm": induty, "mainProductCn": product, "rprsntvIndutyCode": "24111", "irsttNm": ""}


def xml(items, total=None, code="00"):
    # Same element names and order as the live response on 2026-10-26 (XML even with type=json).
    body = "".join("<item>" + "".join(f"<{k}>{v}</{k}>" for k, v in it.items()) + "</item>" for it in items)
    return (f"<response><header><resultCode>{code}</resultCode><resultMsg>NORMAL_SERVICE</resultMsg></header><body><items>{body}</items>"
            f"<numOfRows>100</numOfRows><pageNo>1</pageNo><totalCount>{len(items) if total is None else total}</totalCount></body></response>")


POSCO = [fac("1", "(주)포스코 포항제철소"), fac("2", "주식회사 포스코퓨처엠", product="양극재"), fac("3", "포스코인터내셔널(주)"),
         fac("4", "(주)포스코 광양제철소", addr="전라남도 광양시 폭포사랑길 20-26", emp="7000")]
HYUNDAI = [fac("10", "현대자동차(주)아산공장", addr="충청남도 아산시 인주면 현대로 1077", emp="4000", product="승용차", induty="승용차 제조업"),
           fac("11", "현대자동차써비스(주)", product="정비")]
GAZETTE = {"response": {"pageNo": "1", "resultCode": "0", "pageSize": "100", "totalCount": "3", "items": {"item": [
    {"pdfFilePath": "/ezpdf/customLayout.jsp?contentId=A&tocId=B&isTocOrder=N", "rvsnRsnMainCn": "", "crtnYn": "아니오", "hopePblictDt": "2026.10.26",
     "cmplatSeNm": "공고", "cntntSeqNo": "I1", "pblcnInstNm": "교육부", "basisLawNm": "행정절차법 제42조", "ofcttBookNm": "정호", "themaSe": "01",
     "cntntSj": "교육부공고제2026-402호(「법학전문대학원 설치 운영에 관한 법률 시행령」일부개정령안 입법예고)"},
    {"pdfFilePath": "/ezpdf/customLayout.jsp?contentId=C&tocId=D&isTocOrder=N", "rvsnRsnMainCn": "", "crtnYn": "아니오", "hopePblictDt": "2026.10.24",
     "cmplatSeNm": "공고", "cntntSeqNo": "I2", "pblcnInstNm": "국토교통부", "basisLawNm": "행정절차법 제42조", "ofcttBookNm": "정호", "themaSe": "01",
     "cntntSj": "국토교통부공고제2026-1500호(「자동차관리법 시행규칙」일부개정령안 입법예고)"},
    {"pdfFilePath": "/ezpdf/customLayout.jsp?contentId=E&tocId=F&isTocOrder=N", "rvsnRsnMainCn": "전력망 확충을 위해 송전선로 인허가 절차를 개선함",
     "crtnYn": "아니오", "hopePblictDt": "2026.10.23", "cmplatSeNm": "공고", "cntntSeqNo": "I3", "pblcnInstNm": "기후에너지환경부",
     "basisLawNm": "행정절차법 제42조", "ofcttBookNm": "정호", "themaSe": "01", "cntntSj": "기후에너지환경부공고제2026-77호(「국가기간 전력망 확충 특별법 시행령」 제정령안 입법예고)"},
]}}}


class R:
    def __init__(self, code=200, text=""):
        self.status_code, self.text = code, text


def fake(posco=POSCO, hyundai=HYUNDAI, factory_code=200, gazette_code=200, calls=None):
    def get(url, params=None, headers=None, timeout=None):
        if calls is not None:
            calls.append((url, dict(params)))
        if url == w.FACTORY_API:
            if factory_code != 200:
                return R(factory_code)
            rows = posco if params["cmpnyNm"] == "포스코" else hyundai
            return R(text=xml(rows))
        if url == w.GAZETTE_API:
            return R(gazette_code, json.dumps(GAZETTE, ensure_ascii=False))
        return R(404)
    return get


def run(previous=None, now=NOW, **k):
    return w.run(CFG, "k", now=now, previous=previous, get=fake(**k), sleep=lambda s: None)


class Factory(unittest.TestCase):
    def test_parse_and_affiliate_filter(self):
        code, total, items = w.parse_factories(xml(POSCO))
        self.assertEqual((code, total, len(items)), ("00", 4, 4))
        doc = run()
        names = sorted(f["cmpnyNm"] for f in doc["factories"])
        self.assertEqual(names, ["(주)포스코 광양제철소", "(주)포스코 포항제철소", "현대자동차(주)아산공장"])
        self.assertEqual(doc["ruleCounts"]["포스코"], {"kept": 2, "dropped": 2})
        self.assertFalse(any("이름 규칙" in c["source"] for c in doc["checks"]))  # checks are real queries only
        self.assertEqual(doc["baselineSince"], NOW.isoformat(timespec="seconds"))
        f = next(x for x in doc["factories"] if x["id"] == "fac:10")
        self.assertEqual((f["employees"], f["registeredOn"]), (4000, "1973-07-03"))
        self.assertEqual(doc["events"], [])  # first run is a baseline

    def test_json_answers_without_header_are_named_12_01(self):
        # 12-01 아침 '결과코드 None' 28건: JSON인데 response.header가 없었다 — 최상위 resultCode·resultMsg를 읽고, 없으면 최상위 키 이름만
        self.assertEqual(w.parse_factories('{"resultCode": "22", "resultMsg": "LIMITED NUMBER OF SERVICE REQUESTS EXCEEDS ERROR"}')[0], "22")
        self.assertEqual(w.parse_factories('{"error": {"x": 1}, "status": 500}'), ("형식 미상(JSON 최상위 키 error,status)", 0, []))
        ok = '{"response": {"header": {"resultCode": "00"}, "body": {"totalCount": 1, "items": {"item": {"fctryManageNo": "9", "cmpnyNm": "(주)포스코"}}}}}'
        code, total, items = w.parse_factories(ok)
        self.assertEqual((code, total, items[0]["fctryManageNo"]), ("00", 1, "9"))

    def test_recent_registration_is_tagged_even_on_first_run(self):
        doc = run(hyundai=[fac("12", "현대자동차(주)울산EV공장", reg="20260915", product="전기자동차")])
        f = next(x for x in doc["factories"] if x["id"] == "fac:12")
        self.assertIn("[최근 등록 2026-09-15]", f["tags"])

    def test_new_factory_with_blank_address_12_12(self):
        # 12-12 운영: HMG Energy Park Anseong은 주소 칸이 비어 '현대자동차(주) ·  · 주생산품'으로 저장됐다
        first = run()
        doc = run(previous=first, posco=POSCO + [fac("6", "(주)포스코 새 공장", addr="", reg="20261001")], now=NOW + dt.timedelta(days=1))
        e = next(e for e in doc["events"] if e["kind"] == "새 공장" and e["factoryId"] == "fac:6")
        self.assertTrue(e["text"].startswith("(주)포스코 새 공장 · 주소 미기재 · 주생산품 열연강판"), e["text"])

    def test_changes_new_and_gone(self):
        first = run()
        changed = [fac("1", "(주)포스코 포항제철소", emp="8000", product="열연강판, 전기강판"), fac("5", "(주)포스코 포항 수소환원제철 공장", reg="20251001")]
        doc = run(previous=first, posco=changed, now=NOW + dt.timedelta(days=1))
        kinds = {(e["kind"], e["factoryId"]) for e in doc["events"]}
        self.assertIn(("새 공장", "fac:5"), kinds)
        # 한 번 빠진 공장은 바로 알리지 않고 빠진 때만 적어 남긴다 — 다음 날에도 없으면 '목록에서 빠짐'
        self.assertNotIn(("목록에서 빠짐", "fac:4"), kinds)
        held = next(f for f in doc["factories"] if f["id"] == "fac:4")
        self.assertEqual(held["missingSince"], doc["generatedAt"])
        doc2 = run(previous=doc, posco=changed, now=NOW + dt.timedelta(days=2))
        gone = next(e for e in doc2["events"] if e["kind"] == "목록에서 빠짐")
        self.assertEqual(gone["factoryId"], "fac:4")
        self.assertIn("10-28부터 두 번 연속 조회 목록에 없음", gone["text"])
        self.assertRegex(gone["text"], r"이 회사 조회 공장 3→2곳$")
        self.assertNotIn("tier", gone)
        self.assertNotIn("fac:4", {f["id"] for f in doc2["factories"]})
        # 11-03 대한전선: 여러 곳이 한꺼번에 빠지면 그렇게 적고, 하나도 안 잡히면(정상 응답 0건) 조회 이상일 수 있어 C
        empty = run(previous=first, posco=[], now=NOW + dt.timedelta(days=1))
        self.assertFalse(any(e["kind"] == "목록에서 빠짐" for e in empty["events"]))
        empty = run(previous=empty, posco=[], now=NOW + dt.timedelta(days=2))
        gone = [e for e in empty["events"] if e["kind"] == "목록에서 빠짐" and e["company"] == "포스코"]
        self.assertTrue(gone and all("한꺼번에 빠짐" in e["text"] and e["tier"] == "C" for e in gone))
        ch = next(e for e in doc["events"] if e["kind"] == "등록 내용 변경")
        self.assertIn("고용 9,000→8,000명", ch["text"])
        self.assertIn("주생산품 '열연강판'→'열연강판, 전기강판'", ch["text"])
        self.assertNotIn("fac:10", {e["factoryId"] for e in doc["events"]})

    def test_employee_count_that_returns_is_a_revert_not_a_new_change(self):
        # 10-29 기자 판정(킬): KG스틸 당진 856→690명은 전화 문의 구두 답변이 DB에 반영된 값 — 정정되면 690→856으로 돌아온다
        first = run()
        cut = [fac("1", "(주)포스코 포항제철소", emp="8000")]
        second = run(previous=first, posco=cut, now=NOW + dt.timedelta(days=1))
        ch = next(e for e in second["events"] if e["kind"] == "등록 내용 변경")
        self.assertEqual((ch["text"], ch["tier"]), ("고용 9,000→8,000명", "A"))
        back = run(previous=second, now=NOW + dt.timedelta(days=5))  # 9,000명으로 돌아옴
        rv = next(e for e in back["events"] if e["kind"] == "등록 내용 변경")
        self.assertEqual(rv["tier"], "B")
        self.assertIn("고용 8,000→9,000명(직전 변경 " + (NOW + dt.timedelta(days=1)).date().isoformat() + " 9,000→8,000명을 되돌림", rv["text"])
        # 앞 값을 저장하기 전에 생긴 변경(10-28 KG스틸)은 저장된 사건 글에서 앞 값을 읽는다
        legacy = {**second, "factories": [{k: v for k, v in f.items() if k not in ("employeesBefore", "employeesChangedOn")} for f in second["factories"]]}
        back2 = run(previous=legacy, now=NOW + dt.timedelta(days=5))
        self.assertEqual(next(e for e in back2["events"] if e["kind"] == "등록 내용 변경")["tier"], "B")
        # 값이 그대로인 실행에도 직전 값은 들고 다닌다
        same = run(previous=second, posco=cut, now=NOW + dt.timedelta(days=2))
        f = next(x for x in same["factories"] if x["id"] == "fac:1")
        self.assertEqual(f["employeesBefore"], 9000)

    def test_reordered_or_reformatted_fields_are_not_changes(self):
        # 운영 10-29: LS일렉트릭 청주1공장 주생산품이 순서만 바뀐 것이 A로 떴다
        old = [fac("1", "(주)포스코 포항제철소", product="전기부품, 고압접촉기, 전력량계, 누전차단기, 개폐기 등, 진공접촉기, Ev-Relay",
                   induty="제철업 외 13 종", addr="경상북도 포항시 남구 동해안로 6261(괴동동, 포스코(주)포항제철소)")]
        first = run(posco=old)
        same = [fac("1", "(주)포스코 포항제철소", product="Ev-Relay, 전력량계, 전기부품, 고압접촉기, 진공접촉기, 누전차단기, 개폐기 등",
                    induty="제철업 외 13 종", addr="경상북도 포항시 남구 동해안로 6261 (괴동동)")]
        doc = run(previous=first, posco=same, now=NOW + dt.timedelta(days=1))
        self.assertEqual([e for e in doc["events"] if e["kind"] == "등록 내용 변경"], [])
        more = [fac("1", "(주)포스코 포항제철소", product="Ev-Relay, 전력량계, 전기부품, 고압접촉기, 진공접촉기, 누전차단기, 개폐기 등, ESS용 PCS",
                    induty="제철업 외 14 종")]
        doc = run(previous=first, posco=more, now=NOW + dt.timedelta(days=1))
        ch = next(e for e in doc["events"] if e["kind"] == "등록 내용 변경")
        self.assertEqual(ch["tier"], "A")  # 새 품목
        self.assertIn("(추가 ESS용 PCS)", ch["text"])
        self.assertIn("업종 수 14→15종", ch["text"])
        fewer = [fac("1", "(주)포스코 포항제철소", product="전기부품, 고압접촉기", induty="제철업 외 14 종")]
        doc = run(previous=first, posco=fewer, now=NOW + dt.timedelta(days=1))
        self.assertEqual(next(e for e in doc["events"] if e["kind"] == "등록 내용 변경")["tier"], "B")  # 빠지기만 함·업종 수

    def test_product_qualifier_only_is_not_a_new_product_12_12(self):
        # 12-12 운영: LG화학 당진 주생산품에 '(석유함량 70%미만)'만 붙은 것이 새 품목(A)으로 떴다
        old = [fac("1", "(주)포스코 포항제철소", product="합성수지, 무기화학물질, 지방족/방향족 탄화수소 석유화학 중간제품")]
        first = run(posco=old)
        qual = [fac("1", "(주)포스코 포항제철소", product="합성수지, 무기화학물질, 지방족/방향족 탄화수소 석유화학 중간제품(석유함량 70%미만)")]
        ch = next(e for e in run(previous=first, posco=qual, now=NOW + dt.timedelta(days=1))["events"] if e["kind"] == "등록 내용 변경")
        self.assertEqual(ch["tier"], "B")
        self.assertIn("(괄호 설명만 바뀜 방향족 탄화수소 석유화학 중간제품(석유함량 70%미만))", ch["text"])
        self.assertNotIn("추가 ", ch["text"])
        self.assertNotIn("빠짐 ", ch["text"])
        # 괄호 설명과 함께 새 품목이 붙으면 그대로 A
        both = [fac("1", "(주)포스코 포항제철소", product="합성수지, 무기화학물질, 지방족/방향족 탄화수소 석유화학 중간제품(석유함량 70%미만), 수소")]
        ch = next(e for e in run(previous=first, posco=both, now=NOW + dt.timedelta(days=1))["events"] if e["kind"] == "등록 내용 변경")
        self.assertEqual(ch["tier"], "A")
        self.assertIn("추가 수소", ch["text"])

    def test_stored_qualifier_only_product_change_is_lowered_12_19(self):
        # 12-19 운영: 12-12 규칙 전(12-09)에 저장된 LG화학 당진 A가 '추가 …(석유함량 70%미만) · 빠짐 …' 그대로 남았다
        prev = run()
        stored = {"id": "fac:lg:2026-12-09", "kind": "등록 내용 변경", "company": "LG화학", "factoryId": "fac:lg", "tier": "A",
                  "detectedAt": "2026-12-09T08:10:00+09:00",
                  "text": "주생산품 '합성수지, 무기화학물질, 합성섬유, 지방족, 방향족 탄화수소 석유화학 중간제품'→'합성수지, 무기화학물질, 합성섬유, 지방족, "
                          "방향족 탄화수소 석유화학 중간제품(석유함량 70%미만)' (추가 방향족 탄화수소 석유화학 중간제품(석유함량 70%미만) · "
                          "빠짐 방향족 탄화수소 석유화학 중간제품)"}
        staff = dict(stored, id="fac:lg2:2026-12-09", factoryId="fac:lg2", text="고용 80→86명 · " + stored["text"])
        real = dict(stored, id="fac:lg3:2026-12-09", factoryId="fac:lg3",
                    text="주생산품 '합성수지'→'합성수지, 수소' (추가 수소)")
        prev["events"] = [stored, staff, real]
        doc = run(previous=prev, now=NOW + dt.timedelta(days=1))
        ev = {e["id"]: e for e in doc["events"]}
        lowered = ev["fac:lg:2026-12-09"]
        self.assertEqual(lowered["tier"], "B")
        self.assertTrue(lowered["text"].endswith("(괄호 설명만 바뀜 방향족 탄화수소 석유화학 중간제품(석유함량 70%미만))"), lowered["text"])
        self.assertNotIn("추가 ", lowered["text"])
        self.assertNotIn("빠짐 ", lowered["text"])
        self.assertEqual(ev["fac:lg2:2026-12-09"]["tier"], "A")  # 고용 변화는 그대로 A
        self.assertTrue(ev["fac:lg2:2026-12-09"]["text"].startswith("고용 80→86명 · 주생산품 "))
        self.assertEqual(ev["fac:lg3:2026-12-09"]["tier"], "A")  # 진짜 새 품목
        self.assertEqual(ev["fac:lg3:2026-12-09"]["text"], real["text"])
        again = run(previous=doc, now=NOW + dt.timedelta(days=2))  # 여러 번 돌아도 같은 결과
        self.assertEqual({e["id"]: (e["tier"], e["text"]) for e in again["events"] if e["id"].startswith("fac:lg")},
                         {k: (v["tier"], v["text"]) for k, v in ev.items() if k.startswith("fac:lg")})

    def test_stored_events_without_tier_are_rejudged_and_related_companies_are_lower(self):
        prev = run()
        reorder = {"id": "fac:x:2026-10-29", "kind": "등록 내용 변경", "company": "LS일렉트릭", "factoryId": "fac:x", "detectedAt": "2026-10-29T08:10:00+09:00",
                   "text": "주생산품 '전기부품, 고압접촉기, 개폐기 등, Ev-Relay'→'Ev-Relay, 전기부품, 고압접촉기, 개폐기 등'"}
        kinds = {"id": "fac:y:2026-10-28", "kind": "등록 내용 변경", "company": "효성중공업(관련)", "factoryId": "fac:y", "detectedAt": "2026-10-28T08:10:00+09:00",
                 "text": "업종 '육상 금속 골조 구조재 제조업 외 13 종'→'육상 금속 골조 구조재 제조업 외 14 종'"}
        staff = {"id": "fac:z:2026-10-28", "kind": "등록 내용 변경", "company": "KG스틸", "factoryId": "fac:z", "detectedAt": "2026-10-28T08:10:00+09:00",
                 "text": "고용 856→690명"}
        prev["events"] = [reorder, kinds, staff]
        doc = run(previous=prev, now=NOW + dt.timedelta(days=3))
        by = {e["id"]: e for e in doc["events"]}
        self.assertEqual(by["fac:x:2026-10-29"]["tier"], "C")
        self.assertIn("순서·표기만 바뀜", by["fac:x:2026-10-29"]["text"])
        self.assertEqual(by["fac:y:2026-10-28"]["tier"], "C")  # 업종 수만(B) + 관련 기업 한 단계 아래
        self.assertEqual(by["fac:z:2026-10-28"]["tier"], "A")
        self.assertEqual(w.retier(by["fac:x:2026-10-29"]), by["fac:x:2026-10-29"])  # 두 번 판정하지 않음

    def test_factory_that_comes_back_is_not_a_new_factory(self):
        # 운영 10-28 '목록에서 빠짐' → 10-30 '새 공장': 현대위아(주)창원2공장(등록 1993-08-18) — 예전 규칙(한 번 빠지면 바로 알림)이
        # 저장한 '목록에서 빠짐'에 공장이 다시 나오면 둘 다 C
        first = run()
        gone = dict(first, factories=[f for f in first["factories"] if f["id"] != "fac:4"],
                    events=[{"id": "fac:4:gone:2026-10-28", "kind": "목록에서 빠짐", "company": "포스코", "factoryId": "fac:4",
                             "name": "(주)포스코 광양제철소", "text": "(주)포스코 광양제철소 · 전라남도 광양시 폭포사랑길 20-26 — 이번 조회 목록에 없음(폐업·이전·이름 변경 가능, 확인 필요)",
                             "detectedAt": (NOW + dt.timedelta(days=1)).isoformat(timespec="seconds")}])
        back = run(previous=gone, now=NOW + dt.timedelta(days=3))
        by = {(e["kind"], e["factoryId"]): e for e in back["events"]}
        self.assertNotIn(("새 공장", "fac:4"), by)
        self.assertEqual(by[("목록에 다시 나옴", "fac:4")]["tier"], "C")
        self.assertEqual(by[("목록에서 빠짐", "fac:4")]["tier"], "C")
        self.assertIn("다시 나옴(조회 목록에서 잠깐 빠진 것으로 보임)", by[("목록에서 빠짐", "fac:4")]["text"])
        # 10-30 운영 저장분 모양: 예전 규칙이 붙인 '처음 잡힘' 설명·주생산품 반복이 있는 '새 공장' → 다시 나옴 문장은 깔끔하게
        stored = dict(by[("목록에 다시 나옴", "fac:4")], kind="새 공장", settled=False,
                      text="(주)포스코 광양제철소 · 전라남도 광양시 · 주생산품 액슬 등 구동부품, 액슬 등 구동부품, 화포 및 함포 · 등록 1973-07-03" + w.OLD_REG_NOTE)
        cleaned = w.settle_reappearances([next(e for e in back["events"] if e["kind"] == "목록에서 빠짐" and e["factoryId"] == "fac:4"), stored])
        self.assertEqual(cleaned[1]["text"], "(주)포스코 광양제철소 · 전라남도 광양시 · 주생산품 액슬 등 구동부품, 화포 및 함포 · 등록 1973-07-03")
        # 12-12 운영: 주소 칸이 빈 공장 저장분 'HMG Energy Park Anseong · 현대자동차(주) ·  · 주생산품' → 빈 칸 대신 '주소 미기재'
        blank = dict(stored, settled=False, text="현대자동차(주) ·  · 주생산품 자동차용 배터리셀, 자동차용 배터리셀 · 등록 미기재")
        cleaned = w.settle_reappearances([next(e for e in back["events"] if e["kind"] == "목록에서 빠짐" and e["factoryId"] == "fac:4"), blank])
        self.assertEqual(cleaned[1]["text"], "현대자동차(주) · 주소 미기재 · 주생산품 자동차용 배터리셀 · 등록 미기재")
        again = run(previous=back, now=NOW + dt.timedelta(days=4))  # 다시 판정하지 않음(문장이 두 번 붙지 않음)
        g = next(e for e in again["events"] if e["kind"] == "목록에서 빠짐" and e["factoryId"] == "fac:4")
        self.assertEqual(g["text"].count("다시 나옴"), 1)

    def test_one_day_flap_is_silent(self):
        # 운영 11-19 '목록에서 빠짐' → 11-20 '목록에 다시 나옴': LS전선(주)인동공장(등록 2000-04-18). 'LS전선'·'엘에스전선' 두 질의 모두 정상이었다.
        cfg = {"companies": [{"company": "LS전선", "queries": ["엘에스전선", "LS전선"], "accept": "^(?:엘에스|LS)전선"}]}
        ls = [fac("31", "LS전선(주)", addr="강원특별자치도 동해시 대동로 215, 송정일반산업단지 (송정동)", emp="504", reg="20100113"),
              fac("32", "LS전선(주)인동공장", addr="경상북도 구미시 3공단2로 238 (진평동, 엘에스전선주식회사인동공장)", emp="335", reg="20000418",
                  product="광케이블 등, 자동차전선 등"),
              fac("33", "엘에스전선(주)", addr="경상북도 구미시 수출대로 228, (총 4필지)(공단동, LS전선 구미공장)", emp="701", reg="20000429"),
              fac("34", "엘에스전선(주)", addr="경기도 군포시 공단로140번길 27 (당정동)", emp="0", reg="20200511")]

        def day(rows, when, previous):
            def get(url, params=None, headers=None, timeout=None):
                if url == w.FACTORY_API:
                    return R(text=xml([r for r in rows if r["cmpnyNm"].startswith(params["cmpnyNm"])]))
                return fake()(url, params, headers, timeout)
            return w.run(cfg, "k", now=when, previous=previous, get=get, sleep=lambda s: None)

        d18 = day(ls, dt.datetime(2026, 11, 18, 8, 10, tzinfo=KST), None)
        d19 = day([r for r in ls if r["fctryManageNo"] != "32"], dt.datetime(2026, 11, 19, 8, 10, tzinfo=KST), d18)
        self.assertEqual(d19["events"], [])
        self.assertEqual(next(f for f in d19["factories"] if f["id"] == "fac:32")["missingSince"], "2026-11-19T08:10:00+09:00")
        retry = day([r for r in ls if r["fctryManageNo"] != "32"], dt.datetime(2026, 11, 19, 13, 10, tzinfo=KST), d19)  # 같은 날 낮 재시도
        self.assertEqual(retry["events"], [])
        d20 = day(ls, dt.datetime(2026, 11, 20, 8, 10, tzinfo=KST), retry)
        self.assertEqual(d20["events"], [])  # '새 공장'·'목록에 다시 나옴'도 없음
        self.assertNotIn("missingSince", next(f for f in d20["factories"] if f["id"] == "fac:32"))
        # 다음 날에도 없으면 그때 알린다(첫 누락 날짜를 적는다)
        d20b = day([r for r in ls if r["fctryManageNo"] != "32"], dt.datetime(2026, 11, 20, 8, 10, tzinfo=KST), retry)
        g = next(e for e in d20b["events"] if e["kind"] == "목록에서 빠짐")
        self.assertEqual((g["factoryId"], g["id"]), ("fac:32", "fac:32:gone:2026-11-20"))
        self.assertIn("11-19부터 두 번 연속 조회 목록에 없음", g["text"])
        self.assertIn("이 회사 조회 공장 4→3곳", g["text"])

    def test_old_registration_first_seen_is_b_and_products_are_deduplicated(self):
        first = run()
        more = POSCO + [fac("7", "(주)포스코 광양 제2공장", reg="19930818", product="액슬 등 구동부품, 액슬 등 구동부품, 화포 및 함포"),
                        fac("8", "(주)포스코 광양 수소공장", reg="20260901")]
        doc = run(previous=first, posco=more, now=NOW + dt.timedelta(days=1))
        by = {e["factoryId"]: e for e in doc["events"] if e["kind"] == "새 공장"}
        self.assertEqual((by["fac:7"]["tier"], by["fac:8"]["tier"]), ("B", "A"))
        self.assertIn("주생산품 액슬 등 구동부품, 화포 및 함포 · 등록 1993-08-18 — 오래전 등록된 공장이 이번에 처음 잡힘", by["fac:7"]["text"])
        old = {"id": "fac:9:new", "kind": "새 공장", "company": "현대위아", "factoryId": "fac:9", "detectedAt": "2026-10-28T08:10:00+09:00",
               "text": "현대위아(주)창원3공장 · 경남 · 주생산품 x · 등록 2001-05-01"}
        self.assertEqual(w.retier(old)["tier"], "B")
        self.assertEqual(w.retier(dict(old, text="… · 등록 2026-09-01"))["tier"], "A")

    def test_repeated_items_in_a_change_are_listed_once_12_12(self):
        # 12-12 운영: LG화학 당진 주생산품 칸이 같은 품목을 세 번 반복해 '등록 내용 변경' 문장이 길게 적혔다
        rep = "합성수지, 무기화학물질, 합성섬유, 합성수지, 무기화학물질, 합성섬유, 합성수지, 무기화학물질, 합성섬유"
        old = [fac("1", "(주)포스코 포항제철소", product=rep, induty="제철업, 제철업 외 13 종")]
        first = run(posco=old)
        more = [fac("1", "(주)포스코 포항제철소", product=rep + ", 석유화학 중간제품", induty="제철업, 제철업 외 13 종")]
        doc = run(previous=first, posco=more, now=NOW + dt.timedelta(days=1))
        ch = next(e for e in doc["events"] if e["kind"] == "등록 내용 변경")
        self.assertEqual(ch["tier"], "A")
        self.assertIn("주생산품 '합성수지, 무기화학물질, 합성섬유'→'합성수지, 무기화학물질, 합성섬유, 석유화학 중간제품' (추가 석유화학 중간제품)", ch["text"])
        # 예전에 저장된 사건 글도 다음 실행에서 줄인다 — 업종 끝의 '외 N 종'은 남기고, 반복 없는 목록은 글자 그대로
        stored = dict(ch, id="fac:1:old", text=f"주생산품 '{rep}'→'{rep}, 석유화학 중간제품' (추가 석유화학 중간제품) · 업종 '제철업, 제철업 외 13 종'→'제강업 외 13 종'")
        again = run(previous=dict(doc, events=[stored]), posco=more, now=NOW + dt.timedelta(days=2))
        t = next(e for e in again["events"] if e["id"] == "fac:1:old")["text"]
        self.assertEqual(t, "주생산품 '합성수지, 무기화학물질, 합성섬유'→'합성수지, 무기화학물질, 합성섬유, 석유화학 중간제품' (추가 석유화학 중간제품)"
                            " · 업종 '제철업 외 13 종'→'제강업 외 13 종'")

    def test_failed_query_keeps_records_and_does_not_report_gone(self):
        first = run()
        doc = run(previous=first, factory_code=500, now=NOW + dt.timedelta(days=1))
        self.assertTrue(all(f.get("stale") for f in doc["factories"]))
        self.assertFalse(any(e["kind"] == "목록에서 빠짐" for e in doc["events"]))
        self.assertEqual(doc["status"], "partial")

    def test_provider_down_stops_after_three_companies_12_01(self):
        # 12-01 08:10: 팩토리온 응답 이상(결과코드 None·ReadTimeout) — 앞 세 곳이 연달아 하나도 안 읽히면 나머지는 묻지 않고 다음 실행으로
        cfg = {"companies": [{"company": f"회사{i}", "queries": [f"회사{i}"], "accept": f"^회사{i}"} for i in range(6)]}
        calls = []

        def get(url, params=None, headers=None, timeout=None):
            calls.append(params["cmpnyNm"])
            return R(text='{"error": {"x": 1}}')
        out, checks, events, sigs, counts = w.factories(cfg, "k", NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual(calls, ["회사0", "회사1", "회사2"])
        by = {c["company"]: c for c in checks}
        self.assertEqual(by["회사3"]["error"], "제공기관 응답 이상(앞 3곳 연속 실패) — 다음 실행에서 조회")
        self.assertEqual((by["회사3"]["status"], by["회사0"]["status"]), ("partial", "failed"))
        self.assertEqual(w.resume_from(checks), "회사3")
        # 하나라도 읽히면 세기를 다시 한다
        calls.clear()
        ok = {"회사1"}

        def get2(url, params=None, headers=None, timeout=None):
            calls.append(params["cmpnyNm"])
            return R(text=xml([fac("1", params["cmpnyNm"])])) if params["cmpnyNm"] in ok else R(500)
        w.factories(cfg, "k", NOW, None, get=get2, sleep=lambda s: None)
        self.assertEqual(calls, ["회사0", "회사1", "회사2", "회사3", "회사4"])

    def test_transient_failures_are_asked_again_at_the_end_12_17(self):
        # 12-17 낮 재시도 실행 질의 39/55 — 연결 끊김(ConnectionError·SSLError)으로 실패한 회사는 끝에 30초 쉬고 한 번 더
        cfg = {"companies": [{"company": f"회사{i}", "queries": [f"회사{i}"], "accept": f"^회사{i}"} for i in range(4)]}
        calls, waits, state = [], [], {"n": 0}

        def get(url, params=None, headers=None, timeout=None):
            calls.append(params["cmpnyNm"])
            if params["cmpnyNm"] == "회사1" and state["n"] < 2:      # 처음 두 번(검색 안 다시 묻기 포함) 끊김
                state["n"] += 1
                raise type("ConnectionError", (Exception,), {})("x")
            return R(text=xml([fac(params["cmpnyNm"][-1], params["cmpnyNm"])]))
        out, checks, events, sigs, counts = w.factories(cfg, "k", NOW, None, get=get, sleep=waits.append)
        self.assertEqual(calls, ["회사0", "회사1", "회사1", "회사2", "회사3", "회사1"])     # 다른 회사를 다 물은 뒤
        self.assertIn(w.FACTORY_RETRY_WAIT, waits)
        by = {c["company"]: c for c in checks}
        self.assertEqual((by["회사1"]["status"], by["회사1"].get("retried")), ("ok", True))
        self.assertEqual(len([c for c in checks if c["company"] == "회사1"]), 1)            # 실패 줄은 바뀐다(겹치지 않음)
        self.assertIn("fac:1", {f["id"] for f in out})
        # 끝에서도 실패하면 오류에 붙이고, 거절(결과 코드)은 다시 묻지 않는다
        calls.clear()

        def down(url, params=None, headers=None, timeout=None):
            calls.append(params["cmpnyNm"])
            if params["cmpnyNm"] == "회사2":
                raise type("ReadTimeout", (Exception,), {})("x")
            if params["cmpnyNm"] == "회사3":
                return R(text='<response><header><resultCode>30</resultCode><resultMsg>SERVICE KEY IS NOT REGISTERED</resultMsg></header></response>')
            return R(text=xml([fac(params["cmpnyNm"][-1], params["cmpnyNm"])]))
        out, checks, *_ = w.factories(cfg, "k", NOW, None, get=down, sleep=lambda s: None)
        by = {c["company"]: c for c in checks}
        self.assertEqual(by["회사2"]["error"], "ReadTimeout(끝에 30초 뒤 다시 물어도 실패)")
        self.assertNotIn(" · ", by["회사2"]["error"])                                       # 수집 상태의 '확인된 사정' 칸(' · ' 뒤)으로 안 읽히게
        self.assertEqual(calls.count("회사3"), 1)

    def test_paging(self):
        calls = []
        many = [fac(str(100 + i), f"(주)포스코 제{i}공장") for i in range(100)]
        def get(url, params=None, headers=None, timeout=None):
            calls.append((url, dict(params)))
            if url == w.FACTORY_API and params["cmpnyNm"] == "포스코":
                return R(text=xml(many if params["pageNo"] == 1 else [fac("999", "(주)포스코 끝공장")], total=101))
            return fake()(url, params, headers, timeout)
        doc = w.run(CFG, "k", now=NOW, get=get, sleep=lambda s: None)
        self.assertIn("fac:999", {f["id"] for f in doc["factories"]})
        self.assertEqual([c[1]["pageNo"] for c in calls if c[1].get("cmpnyNm") == "포스코"], [1, 2])


class RealNameRules(unittest.TestCase):
    def test_posco_affiliate_plants_are_not_posco(self):
        # 11-22 운영 show_all: 포스코 12곳 중 7곳이 계열사 공장이었다 — '\\S{0,8}(?:공장…)$'가 계열사 이름 + '공장'까지 받아들였다
        cfg = json.loads(w.CONFIG.read_text(encoding="utf-8"))
        rx = re.compile(next(c["accept"] for c in cfg["companies"] if c["company"] == "포스코"))
        own = ["(주)포스코", "주식회사 포스코", "(주)포스코 포항제철소", "(주)포스코 광양제철소"]
        affiliates = ["(주)포스코에스피 포항공장", "(주)포스코케미칼-포항라임공장", "(주)포스코퓨처엠 청림공장", "(주)포스코퓨처엠 포항양극재공장",
                      "(주)포스코퓨처엠 호동공장", "포스코스틸리온(주)도금공장", "포스코스틸리온(주)컬러공장", "포스코인터내셔널(주)"]
        self.assertTrue(all(rx.search(w.norm(n)) for n in own))
        self.assertEqual([n for n in affiliates if rx.search(w.norm(n))], [])

    def test_dealer_and_service_names_are_not_the_carmaker_or_wia(self):
        # 11-22 운영 show_all: 현대차 목록의 '(주)현대자동차 충청써비스', 현대위아 목록의 총판·판매·다른 회사 이름, 금호타이어 목록의 가게
        cfg = json.loads(w.CONFIG.read_text(encoding="utf-8"))
        rules = {c["company"]: re.compile(c["accept"]) for c in cfg["companies"]}
        keep = {"현대차": ["현대자동차(주)", "현대자동차 철분말공장", "현대자동차(주)시트사업부", "현대자동차(주) 전주공장", "현대자동차(주)광주하이테크센터"],
                "현대위아": ["현대위아(주)", "현대위아(주)창원1공장", "현대위아(주) 창원4공장"],
                "금호타이어": ["금호타이어(주)", "금호타이어(주) 곡성공장"],
                "한국GM": ["한국지엠(주)", "한국지엠(주) 창원공장", "한국지엠주식회사 부평공장"]}
        drop = {"현대차": ["(주)현대자동차 충청써비스", "현대자동차써비스(주)", "현대자동차부품대리점"],
                "현대위아": ["(주)현대위아경수", "현대위아경남총판(주)", "현대위아마창판매", "현대위아케이제이머신(주)", "현대위아테크"],
                "금호타이어": ["금호타이어 대산점", "금호타이어케이티에스(KTS)향남점"],   # 타이어 가게
                # 12-09 운영: '한국지엠동광주서비스(주)'(정비 협력사, 주생산품 응용소프트웨어)가 한국GM 새 공장 A로 올라왔다
                "한국GM": ["한국지엠동광주서비스(주)", "한국지엠 부평써비스(주)", "한국지엠정비(주)"]}
        for co in keep:
            self.assertTrue(all(rules[co].search(w.norm(n)) for n in keep[co]), co)
            self.assertEqual([n for n in drop[co] if rules[co].search(w.norm(n))], [], co)


class CommonNames(unittest.TestCase):
    def test_industry_rule_narrows_common_names(self):
        cfg = {"companies": [{"company": "태광", "queries": ["태광산업"], "accept": "^태광산업", "industryAccept": "화학|섬유",
                              "nameCheck": "주소로 확인"}]}
        rows = [fac("20", "태광산업(주) 울산공장", product="아크릴섬유", induty="합성섬유 제조업"),
                fac("21", "태광산업", product="금형", induty="금속 가공제품 제조업")]
        def get(url, params=None, headers=None, timeout=None):
            if url == w.FACTORY_API:
                return R(text=xml(rows))
            return fake()(url, params, headers, timeout)
        doc = w.run(cfg, "k", now=NOW, get=get, sleep=lambda s: None)
        self.assertEqual([f["id"] for f in doc["factories"]], ["fac:20"])
        self.assertEqual(doc["factories"][0]["nameCheck"], "주소로 확인")

    def test_changed_name_rule_is_a_new_baseline_not_gone_events(self):
        first = run()
        cfg2 = {"companies": [dict(CFG["companies"][0], industryAccept="화학"), CFG["companies"][1]]}  # 포스코 rule narrowed
        doc = w.run(cfg2, "k", now=NOW + dt.timedelta(days=1), previous=first, get=fake(), sleep=lambda s: None)
        self.assertFalse(any(e["company"] == "포스코" for e in doc["events"]))
        self.assertFalse(any(f["company"] == "포스코" for f in doc["factories"]))  # dropped by the new rule, not kept as stale
        self.assertNotEqual(doc["ruleSigs"]["포스코"], first["ruleSigs"]["포스코"])
        self.assertEqual(doc["ruleSigs"]["현대차"], first["ruleSigs"]["현대차"])

    def test_timeout_is_retried_once_with_longer_wait(self):
        seen = []
        class ReadTimeout(Exception):
            pass
        def get(url, params=None, headers=None, timeout=None):
            if url == w.GAZETTE_API:
                seen.append(timeout)
                if len(seen) == 1:
                    raise ReadTimeout()
            return fake()(url, params, headers, timeout)
        doc = w.run(CFG, "k", now=NOW, get=get, sleep=lambda s: None)
        self.assertEqual(seen, [40, 60])
        self.assertEqual(next(c for c in doc["checks"] if c["source"] == "관보 입법예고")["status"], "ok")


class SslErrorRetried(unittest.TestCase):
    def test_ssl_error_is_retried_once_like_a_dropped_connection_12_23(self):
        seen = []
        class SSLError(Exception):
            pass
        class Resp:
            status_code = 200
            text = "ok"
        def get(url, params=None, headers=None, timeout=None):
            seen.append(timeout)
            if len(seen) == 1:
                raise SSLError("EOF occurred in violation of protocol")
            return Resp()
        self.assertEqual(w.call("https://x", {}, get=get, sleep=lambda s: None), ("ok", None))
        self.assertEqual(seen, [40, 60])
        # 다시 물어도 실패면 오류 이름을 그대로 돌려준다
        seen.clear()
        def bad(url, params=None, headers=None, timeout=None):
            seen.append(timeout)
            raise SSLError("x")
        self.assertEqual(w.call("https://x", {}, get=bad, sleep=lambda s: None), (None, "SSLError"))
        self.assertEqual(seen, [40, 60])


class MiddayRetryKeepsGazette(unittest.TestCase):
    """12-18: 낮 재시도는 오늘 아침 정상으로 읽은 관보를 다시 묻지 않는다(재시도의 연결 실패가 아침 정상을 '실패'로 바꾸지 않게)."""
    def test_retry_reuses_morning_gazette_but_refetches_when_morning_failed(self):
        morning = run()
        g0 = next(c for c in morning["checks"] if c["source"] == "관보 입법예고")
        self.assertEqual(g0["status"], "ok")
        calls = []
        noon = NOW.replace(hour=13, minute=10)
        doc = w.run(CFG, "k", now=noon, previous=morning, get=fake(gazette_code=503, calls=calls), sleep=lambda s: None, retry=True)
        self.assertFalse([u for u, _ in calls if u == w.GAZETTE_API])                      # 관보는 안 묻는다
        g = next(c for c in doc["checks"] if c["source"] == "관보 입법예고")
        self.assertEqual((g["status"], g["kept"]), ("ok", g0["kept"]))
        self.assertIn("아침 정상으로 읽어 다시 묻지 않음", g["note"])
        self.assertEqual([x["id"] for x in doc["gazette"]], [x["id"] for x in morning["gazette"]])
        self.assertFalse(any(x["isNew"] for x in doc["gazette"]))
        # 아침 관보가 실패였으면 낮에 다시 묻는다
        bad = run(gazette_code=503)
        self.assertEqual(next(c for c in bad["checks"] if c["source"] == "관보 입법예고")["status"], "failed")
        calls.clear()
        again = w.run(CFG, "k", now=noon, previous=bad, get=fake(calls=calls), sleep=lambda s: None, retry=True)
        self.assertTrue([u for u, _ in calls if u == w.GAZETTE_API])
        self.assertEqual(next(c for c in again["checks"] if c["source"] == "관보 입법예고")["status"], "ok")
        # 어제 결과면(날짜가 다르면) 재시도라도 다시 묻는다
        calls.clear()
        w.run(CFG, "k", now=noon + dt.timedelta(days=1), previous=morning, get=fake(calls=calls), sleep=lambda s: None, retry=True)
        self.assertTrue([u for u, _ in calls if u == w.GAZETTE_API])


class PetrochemFactoryRules(unittest.TestCase):
    def test_petrochem_and_refining_names_from_the_real_registry(self):
        # 11-03 탐침 123(공장등록 실제 응답): 석유화학·정유 6곳(11-01 출입처)을 공장 감시에 넣기 전 이름 규칙 확인
        import json as _json
        from pathlib import Path as _P
        cfg = {c["company"]: c for c in _json.loads((_P(w.__file__).resolve().parent.parent / "data" / "factory_watch.json").read_text(encoding="utf-8"))["companies"]}
        cases = [("LG화학", "(주)엘지화학 VCM공장", True), ("LG화학", "주식회사 엘지화학", True), ("LG화학", "(주)LG화학 파주공장", True),
                 ("롯데케미칼", "롯데케미칼(주) 울산1공장", True), ("금호석유화학", "금호석유화학(주) 여수고무 제1공장", True),
                 ("S-OIL", "에쓰-오일(주) 2공장", True), ("S-OIL", "에쓰오일(주)", True),
                 ("S-OIL", "에쓰-오일토탈에너지스윤활유(주)", False), ("S-OIL", "임대사업자 에쓰-오일(주)", False),
                 ("SK이노베이션", "에스케이이노베이션(주)", True), ("SK이노베이션", "SK이노베이션(주)", True), ("SK이노베이션", "엘에스케이이노베이션", False),
                 ("HD현대오일뱅크", "에이치디현대오일뱅크(주) MTBE공장", True)]
        for co, name, want in cases:
            self.assertEqual(bool(re.compile(cfg[co]["accept"]).search(w.norm(name))), want, (co, name))
        ind = re.compile(cfg["HD현대오일뱅크"]["industryAccept"])
        self.assertFalse(ind.search("비주거용 건물 임대업"))   # 옛 이름 '현대오일뱅크(주)' 인천 임대 등록
        self.assertTrue(ind.search("원유 정제처리업"))


class GazetteSubject(unittest.TestCase):
    def test_issuing_body_name_does_not_match_beat_words(self):
        # Both matched on 2026-10-27 only through the issuer's name (산업통상부 → 통상, 원자력안전위원회 → 원자력).
        self.assertEqual(w.teams_of(w.subject_of("산업통상부공고제2026-656호(「산업통상부와 그 소속기관 직제 시행규칙」 일부개정령안 입법예고)")), [])
        self.assertEqual(w.teams_of(w.subject_of("원자력안전위원회공고제2026-096호(생활주변방사선 안전관리법 시행규칙 일부개정령안 입법예고)")), [])
        self.assertEqual(w.subject_of("국토교통부공고제2026-1500호(「자동차관리법 시행규칙」일부개정령안 입법예고)"), "「자동차관리법 시행규칙」일부개정령안 입법예고")
        self.assertEqual(w.teams_of(w.subject_of("국토교통부공고제2026-1500호(「자동차관리법 시행규칙」일부개정령안 입법예고)")), ["자동차"])
        self.assertEqual(w.teams_of(w.subject_of("기후에너지환경부공고제2026-77호(「국가기간 전력망 확충 특별법 시행령」 제정령안 입법예고)")), ["전력·에너지"])
        self.assertEqual(w.subject_of("제목에 공고번호가 없는 경우"), "제목에 공고번호가 없는 경우")

    def test_org_chart_rules_are_not_beat_rules_12_12(self):
        # 12-12 kr_official 관보: 기관 직제 규정이 기관 이름 속 '관세'·'에너지'로 공통·전력·에너지 입법예고에 올라왔다
        for title, org in [("관세청공고제2026-172호(「관세청과 그 소속기관 직제 시행규칙」 일부개정령안 입법예고)", "관세청"),
                           ("기후에너지환경부공고제2026-1088호(기후에너지환경부와 그 소속기관 직제 시행규칙 일부개정령안 입법예고)", "기후에너지환경부"),
                           ("행정안전부공고제2026-1565호(관세청과 그 소속기관 직제 일부개정령안 입법예고)", "행정안전부")]:
            self.assertEqual(w.gazette_teams(title, "무역·관세 행정 수요 증가에 따라 에너지 정책 기구 보강", org), ([], []), title)
        # 직제가 아닌 출입 업종 규칙은 그대로
        self.assertEqual(w.gazette_teams("기후에너지환경부공고제2026-1067호(｢전기사업법 시행규칙｣ 일부개정령안 입법예고)", "", "기후에너지환경부")[0], ["전력·에너지"])
        self.assertEqual(w.gazette_teams("재정경제부공고제2026-283호(「관세법 제68조에 따른 특별긴급관세 부과에 관한 규칙」 일부개정령안 입법예고)", "", "재정경제부")[0], ["공통"])

    def test_previously_kept_false_matches_are_dropped(self):
        first = run()
        first["gazette"].append({"id": "gz:old-fp", "date": NOW.date().isoformat(), "org": "산업통상부", "teams": ["공통"], "summary": "",
                                 "title": "산업통상부공고제2026-656호(「산업통상부와 그 소속기관 직제 시행규칙」 일부개정령안 입법예고)"})
        doc = run(previous=first)
        self.assertNotIn("gz:old-fp", {g["id"] for g in doc["gazette"]})
        self.assertEqual(sorted(g["id"] for g in doc["gazette"]), ["gz:I2", "gz:I3"])


class Gazette(unittest.TestCase):
    def test_keeps_beat_notices_only(self):
        doc = run()
        g = {x["id"]: x for x in doc["gazette"]}
        self.assertEqual(sorted(g), ["gz:I2", "gz:I3"])
        self.assertEqual(g["gz:I2"]["teams"], ["자동차"])
        self.assertEqual(g["gz:I2"]["laws"], ["자동차관리법 시행규칙"])
        self.assertEqual(g["gz:I2"]["date"], "2026-10-24")
        self.assertEqual(g["gz:I2"]["url"], "https://gwanbo.go.kr/ezpdf/customLayout.jsp?contentId=C&tocId=D&isTocOrder=N")
        self.assertEqual(g["gz:I3"]["teams"], ["전력·에너지"])
        self.assertFalse(any(x["isNew"] for x in doc["gazette"]))

    def test_failure_is_failed_and_keeps_previous(self):
        first = run()
        doc = run(previous=first, gazette_code=500)
        c = next(c for c in doc["checks"] if c["source"] == "관보 입법예고")
        self.assertEqual((c["status"], c["error"]), ("failed", "HTTP 500"))
        self.assertEqual(len(doc["gazette"]), 2)


EIA_HTML = """<h4 class="conH1 allPage">환경영향평가</h4>
<table class="tbl01 disPc"><caption>게시판 리스트</caption><thead><tr><th scope="col">사업코드</th></tr></thead>
<tbody>
<tr>
<td data-cell-header="사업코드 : ">ND2026O009</td>
<td data-cell-header="사업구분 : " title="폐기물처리시설">폐기물처리시</td>
<td data-cell-header="사업명 : " class="title" title="고려아연(주) 온산제련소 제2 폐기물처리시설 증설">
<a href="javascript:view('eia', 'ND2026O009', '45901');">고려아연(주) 온산제련소 제2 폐기물처리시설 증설</a></td>
<td data-cell-header="접수일 : ">2026.10.27</td>
<td data-cell-header="완료일 : "></td>
<td data-cell-header="진행현황 : "><span class="btn_item btn_white round">초안(진행)</span></td>
</tr>
<tr>
<td data-cell-header="사업코드 : ">ND2021O002</td>
<td data-cell-header="사업구분 : " title="폐기물처리시설">폐기물처리시</td>
<td data-cell-header="사업명 : " class="title" title="고려아연(주) 온산제련소 폐기물처리시설 설치">
<a href="javascript:view('eia', 'ND2021O002', '1');">고려아연(주) 온산제련소 폐기물처리시설 설치</a></td>
<td data-cell-header="접수일 : ">2021.09.15</td>
<td data-cell-header="완료일 : ">2022.01.06</td>
<td data-cell-header="진행현황 : "><span class="btn_item btn_white round">본협의(완료)</span></td>
</tr>
<tr>
<td data-cell-header="사업코드 : ">ME2026X001</td>
<td data-cell-header="사업구분 : " title="산업단지">산업단지</td>
<td data-cell-header="사업명 : " class="title" title="포스코퓨처엠 광양 양극재 공장 증설">
<a href="#">포스코퓨처엠 광양 양극재 공장 증설</a></td>
<td data-cell-header="접수일 : ">2026.10.27</td>
<td data-cell-header="완료일 : "></td>
<td data-cell-header="진행현황 : "><span>초안(진행)</span></td>
</tr>
</tbody></table><table class="tbl01 table_tm disTm"><tbody></tbody></table>"""


class Eia(unittest.TestCase):
    def setUp(self):
        self.cfg = {"companies": [{"company": "고려아연", "queries": ["고려아연"]}, {"company": "포스코", "queries": ["포스코"]}]}
        self.now = w.dt.datetime(2026, 10, 29, 8, 10, tzinfo=w.KST)

    def fake(self, html=EIA_HTML, status=200):
        class R:
            def __init__(self, text="", content=b"-----BEGIN CERTIFICATE-----\nX\n-----END CERTIFICATE-----\n"):
                self.status_code, self.text, self.content = status, text, content
        posts = []
        return (lambda url, **kw: (posts.append(kw["data"]["query"]), R(html))[1]), (lambda url, **kw: R()), posts

    def test_rows_and_new_stage_after_baseline(self):
        rows = w.eia_rows(EIA_HTML)
        self.assertEqual(rows[0], {"code": "ND2026O009", "category": "폐기물처리시설", "name": "고려아연(주) 온산제련소 제2 폐기물처리시설 증설",
                                   "received": "2026-10-27", "completed": "", "stage": "초안(진행)"})
        post, get, posts = self.fake()
        first, seen, checks = w.eia(self.cfg, self.now, None, post=post, get=get, sleep=lambda s: None)
        self.assertEqual((first, checks[0]["status"], checks[0]["returned"]), ([], "ok", 4))
        self.assertEqual(posts, ["고려아연", "고려아연", "포스코", "포스코"])
        self.assertIn("eia:ND2026O009:2026-10-27:초안(진행)", seen)
        self.assertFalse(any("ME2026X001" in x for x in seen))  # 포스코퓨처엠은 포스코가 아님
        newer = EIA_HTML.replace("초안(진행)</span></td>\n</tr>\n<tr>\n<td data-cell-header=\"사업코드 : \">ND2021O002", "본안(진행)</span></td>\n</tr>\n<tr>\n<td data-cell-header=\"사업코드 : \">ND2021O002", 1)
        post2, get2, _ = self.fake(newer)
        items, _, _ = w.eia(self.cfg, self.now, {"eiaSeen": seen, "eia": []}, post=post2, get=get2, sleep=lambda s: None)
        self.assertEqual([(x["company"], x["stage"], x["kind"], x["isNew"]) for x in items], [("고려아연", "본안(진행)", "환경영향평가", True)])

    def test_start_rotates_by_day_so_the_same_tail_does_not_always_time_out(self):
        # 11-03 14:41: 목록 끝 회사만 연결 시간 초과 — 날마다 시작점을 돌린다
        post, get, posts = self.fake()
        w.eia(self.cfg, self.now + w.dt.timedelta(days=1), None, post=post, get=get, sleep=lambda s: None)
        self.assertEqual(posts, ["포스코", "포스코", "고려아연", "고려아연"])

    def test_one_timeout_is_retried(self):
        post, get, posts = self.fake()
        fails = {"n": 0}

        def flaky(url, **kw):
            if kw["data"]["query"] == "포스코" and not fails["n"]:
                fails["n"] += 1
                raise type("ConnectTimeout", (Exception,), {})("HTTPSConnectionPool(host='www.eiass.go.kr') url /x")
            return post(url, **kw)
        _, _, checks = w.eia(self.cfg, self.now, None, post=flaky, get=get, sleep=lambda s: None)
        self.assertEqual((checks[0]["status"], checks[0]["returned"]), ("ok", 4))

    def test_site_failure_is_not_zero(self):
        post, get, _ = self.fake(status=503)
        items, _, checks = w.eia(self.cfg, self.now, {"eiaSeen": [], "eia": [{"id": "eia:x", "firstSeen": "2026-10-28T08:10:00+09:00"}]},
                                 post=post, get=get, sleep=lambda s: None)
        self.assertEqual(checks[0]["status"], "failed")
        self.assertEqual([x["id"] for x in items], ["eia:x"])


class Deadline(unittest.TestCase):
    def test_time_limit_skips_remaining_companies_and_keeps_their_records(self):
        cfg = {"companies": [{"company": "고려아연", "queries": ["고려아연"], "accept": "^고려아연"},
                             {"company": "영풍", "queries": ["영풍"], "accept": "^영풍"}]}
        now = w.dt.datetime(2026, 10, 29, 8, 10, tzinfo=w.KST)
        prev = {"factories": [{"id": "fac:9", "company": "영풍", "cmpnyNm": "영풍 석포제련소"}], "ruleSigs": {}}
        calls = []

        def get(url, params=None, **kw):
            calls.append(params["cmpnyNm"])
            raise AssertionError("시간 상한을 넘었으면 부르지 않는다")
        facs, checks, events, sigs, counts = w.factories(cfg, "k", now, prev, get=get, sleep=lambda s: None, deadline=w.time.monotonic() - 1)
        self.assertEqual(calls, [])
        self.assertEqual({c["status"] for c in checks}, {"partial"})
        self.assertTrue(all("시간 상한" in c["error"] for c in checks))
        self.assertEqual([f["id"] for f in facs], ["fac:9"])  # 조회 못 한 회사의 이전 기록 유지
        self.assertTrue(facs[0]["stale"])
        self.assertEqual(events, [])  # '목록에서 빠짐'으로 오판하지 않음


class ResumeCursor(unittest.TestCase):
    """11-30: 공장등록 56개 질의 중 28개가 시간 상한 — 날짜 회전은 하루 1칸이라 뒤쪽 절반이 며칠씩 빠졌다."""
    CFG = {"companies": [{"company": n, "queries": [n], "accept": f"^{n}"} for n in ("가", "나", "다", "라")]}

    def test_starts_where_the_last_run_stopped(self):
        now = w.dt.datetime(2026, 11, 30, 8, 10, tzinfo=w.KST)
        calls = []
        ticks = iter([0, 0, 999, 999])
        with mock.patch.object(w.time, "monotonic", lambda: next(ticks)):
            _, checks, *_ = w.factories(self.CFG, "k", now, {"factoryResume": "다", "ruleSigs": {}}, get=self.ok_get(calls), sleep=lambda s: None, deadline=100)
        self.assertEqual(calls, ["다", "라"])                    # 다·라부터 읽고 가·나는 시간 상한
        self.assertEqual(w.resume_from(checks), "가")

    def test_old_result_without_cursor_resumes_from_its_deferred_checks(self):
        now = w.dt.datetime(2026, 11, 30, 10, 0, tzinfo=w.KST)
        calls = []
        prev = {"ruleSigs": {}, "checks": [{"source": "공장등록 가", "company": "가", "status": "ok"},
                                           {"source": "공장등록 라", "company": "라", "status": "partial", "error": "실행 시간 상한 — 다음 실행에서 조회"}]}
        w.factories(self.CFG, "k", now, prev, get=self.ok_get(calls), sleep=lambda s: None, deadline=w.time.monotonic() + 600)
        self.assertEqual(calls, ["라", "가", "나", "다"])

    def test_unknown_or_missing_cursor_falls_back_to_date_rotation(self):
        now = w.dt.datetime(2026, 11, 30, 8, 10, tzinfo=w.KST)
        calls = []
        _, checks, *_ = w.factories(self.CFG, "k", now, {"factoryResume": "없는회사", "ruleSigs": {}}, get=self.ok_get(calls), sleep=lambda s: None,
                                     deadline=w.time.monotonic() + 600)
        k = now.toordinal() % 4
        self.assertEqual(calls, ["가", "나", "다", "라"][k:] + ["가", "나", "다", "라"][:k])
        self.assertIsNone(w.resume_from(checks))

    @staticmethod
    def ok_get(calls):
        def get(url, params=None, **kw):
            calls.append(params["cmpnyNm"])
            return type("R", (), {"status_code": 200, "text": '{"response":{"header":{"resultCode":"00"},"body":{"totalCount":0,"items":[]}}}',
                                  "content": b"", "headers": {}})()
        return get


class AfternoonRetry(unittest.TestCase):
    """13:10 재시도 칸: 아침에 못 읽은 질의가 있을 때만 다시 읽는다(11-02 공장등록 0/43 시간 초과)."""
    NOON = dt.datetime(2026, 11, 2, 13, 12, tzinfo=KST)
    ENV = {"GITHUB_EVENT_NAME": "workflow_dispatch"}

    def prev(self, *checks, at="2026-11-02T08:28:41+09:00"):
        return {"generatedAt": at, "checks": list(checks)}

    def test_morning_failures_are_read_again_at_noon(self):
        need, why = w.retry_needed(self.prev({"source": "공장등록 현대자동차", "status": "failed", "error": "ReadTimeout"},
                                             {"source": "관보 입법예고", "status": "ok"}), self.NOON, env=self.ENV)
        self.assertTrue(need)
        self.assertIn("공장등록", why)
        need, _ = w.retry_needed(self.prev({"source": "공장등록 DL케미칼", "status": "partial", "error": "실행 시간 상한 — 다음 실행에서 조회"}),
                                 self.NOON, env=self.ENV)
        self.assertTrue(need)

    def test_clean_morning_is_not_read_twice(self):
        need, why = w.retry_needed(self.prev({"source": "공장등록 현대자동차", "status": "ok"},
                                             {"source": "공장등록 태광", "status": "partial", "error": "5쪽 초과(612건)"},  # 매번 같은 쪽 한도는 재시도 사유 아님
                                             {"source": "관보 입법예고", "status": "ok"}), self.NOON, env=self.ENV)
        self.assertFalse(need)
        self.assertIn("정상", why)

    def test_morning_slot_push_force_and_no_result_today_always_run(self):
        clean = self.prev({"source": "관보 입법예고", "status": "ok"})
        self.assertTrue(w.retry_needed(clean, dt.datetime(2026, 11, 2, 8, 10, tzinfo=KST), env=self.ENV)[0])  # 아침 칸
        self.assertTrue(w.retry_needed(clean, self.NOON, env={"GITHUB_EVENT_NAME": "push"})[0])
        self.assertTrue(w.retry_needed(clean, self.NOON, env={**self.ENV, "FORCE_RUN": "1"})[0])
        self.assertTrue(w.retry_needed(self.prev({"source": "관보 입법예고", "status": "ok"}, at="2026-10-30T08:20:00+09:00"),
                                       self.NOON, env=self.ENV)[0])                       # 오늘 결과 없음(주말 뒤 월요일 등)
        self.assertTrue(w.retry_needed(None, self.NOON, env=self.ENV)[0])
        self.assertTrue(w.retry_needed(self.prev(at="2026-11-01T23:28:41+00:00"), self.NOON, env=self.ENV)[0] is False)  # UTC 표기 = 오늘 08:28


if __name__ == "__main__":
    unittest.main()
