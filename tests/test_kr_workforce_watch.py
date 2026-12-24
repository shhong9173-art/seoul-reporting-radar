"""출입처 사업장 인력 감시(국민연금): 10-30 실제 응답 칸 모양의 가짜 API로 자사 사업장 이름 규칙, 공사 현장 등급(투자 낱말·보수 제외·
아파트 제외·'경기아트' 같은 부분 일치 제외), 첫 실행 기준선, 지난 12개월 채우기, 지난달 대비 증감 등급, 새 달의 새 현장·탈퇴·빠짐,
실패·일부 실패는 미확인."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_workforce_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 30, 9, 0, tzinfo=KST)
CFG = {"sentinel": "현대제철(주)", "companies": [
    c for c in json.loads((Path(__file__).resolve().parents[1] / "data" / "workforce_watch.json").read_text(encoding="utf-8"))["companies"]
    if c["company"] in ("현대제철", "기아")]}


def rec(seq, ym, name, dg="47", sg="111", stcd="1", addr=""):
    # getBassInfoSearchV2 item 칸(10-30 실제 응답과 같은 이름)
    return {"bzowrRgstNo": "121811****", "dataCrtYm": ym, "ldongAddrMgplDgCd": dg, "ldongAddrMgplSgguCd": sg, "ldongAddrMgplSgguEmdCd": "101",
            "seq": seq, "wkplJnngStcd": stcd, "wkplNm": name, "wkplRoadNmDtlAddr": addr, "wkplStylDvcd": "1"}


class FakeApi:
    """검색은 이름 포함·seq 내림차순·쪽 나눔, 상세·기간별 현황은 seq로. down: 실패할 검색어, key_error: 표지부터 코드 30."""

    def __init__(self, records, details, periods=None, down=(), key_error=False, clock=None, tick=0.0):
        self.records, self.details, self.periods = records, details, periods or {}
        self.down, self.key_error, self.calls, self.log = set(down), key_error, 0, []
        self.clock, self.tick = clock, tick

    def call(self, op, params, *, rows=100, page=1):
        self.calls += 1
        if self.clock:
            self.clock.t += self.tick  # 실제 API는 한 번에 1~10초
        self.log.append((op, params.get("wkplNm") or params.get("seq"), page))
        if self.key_error:
            raise w.ApiError("코드 30")
        if op == "getBassInfoSearchV2":
            if params["wkplNm"] in self.down:
                raise w.ApiError("HTTP 502")
            hit = sorted([r for r in self.records if params["wkplNm"] in r["wkplNm"]], key=lambda r: -r["seq"])
            return len(hit), hit[(page - 1) * rows:page * rows]
        if op == "getDetailInfoSearchV2":
            d = self.details.get(params["seq"])
            return (1, [d]) if d else (0, [])
        if op == "getPdAcctoSttusInfoSearchV2":
            acq, loss = self.periods.get(params["seq"], (0, 0))
            return 1, [{"nwAcqzrCnt": acq, "lssJnngpCnt": loss}]
        raise AssertionError(op)


def det(members, adpt="20000316", industry="제철업", scsn="00010101"):
    return {"jnngpCnt": members, "adptDt": adpt, "vldtVlKrnNm": industry, "scsnDt": scsn, "crrmmNtcAmt": "1"}


def world(oct_data=False):
    """8·9월(필요하면 10월) 자료. seq는 달이 바뀌면 커진다(실제 응답처럼 최신 달이 먼저)."""
    r, d, p = [], {}, {}
    months = ["202608", "202609"] + (["202610"] if oct_data else [])
    pohang = {"202608": 1252, "202609": 1150, "202610": 1140}
    hwaseong = {"202608": 11586, "202609": 11560, "202610": 11300}
    dangjin = {"202608": 5000, "202609": 5001, "202610": 5003}
    for i, ym in enumerate(months):
        base = 1000 * (i + 1)
        r += [rec(base + 1, ym, "현대제철(주)포항1공장"), rec(base + 2, ym, "현대제철주식회사당진공장", "44", "270", addr="충청남도 당진시 송악읍 북부산업로"),
              rec(base + 3, ym, "현대제철당진어린이집", "44", "270"), rec(base + 4, ym, "기아(주)AutoLand화성", "41", "591"),
              rec(base + 5, ym, "경기아트센터/일용/전기공사", "41", "111"), rec(base + 6, ym, "(주)휴먼하우징/일용/현대제철 사택 아파트 보수", "44", "270")]
        d[base + 1], d[base + 2], d[base + 4] = det(pohang[ym]), det(dangjin[ym]), det(hwaseong[ym], "19911220", "자동차 제조업")
        p[base + 1] = (4, 106) if ym == "202609" else (6, 10)
    # 9월부터 있던 공사 현장(기준선)
    r += [rec(1101, "202609", "거명이앤씨(주)/일용/(기계공사)당진 현대제철 1고로 원료 집진설비 개선 PJT", "44", "270"),
          rec(1102, "202609", "경운기술산업(주)/일용/현대제철 당진제철소 LNG 자가발전 사업/비계 공사", "44", "270")]
    if oct_data:
        r += [rec(3101, "202610", "(주)대한건설/일용/현대제철 당진 전기로 신설공사 기계설치", "44", "270"),
              rec(3102, "202610", "영일전설(주)/일용/2026 당진 현대제철 전기공사", "44", "270"),
              rec(3103, "202610", "삼우기전/상용/기아 오토랜드 화성 PBV 2공장 신축공사 전기", "41", "591"),
              rec(3104, "202610", "청소나라/용역/현대제철 당진 사무동 청소", "44", "270"),
              rec(3105, "202610", "현대제철 순천공장", "12", "150"),
              rec(3106, "202610", "거명이앤씨(주)/일용/(기계공사)당진 현대제철 1고로 원료 집진설비 개선 PJT", "44", "270"),
              rec(3107, "202610", "대선이엔씨(주)/일용/현대제철 당진제철소 LNG 자가발전 사업/전기 공사", "44", "270")]
        d[3101], d[3102], d[3103] = det(41, "20261005", "기계장비 설치"), det(12, "20260912", "전기공사업"), det(77, "20261002", "전기공사업")
        d[3105] = det(310, "20260901", "냉간 압연")
        # 당진공장이 10월에 '현대제철주식회사 당진제철소'로 이름이 바뀐 것처럼 10월 줄을 빼 본다
        r = [x for x in r if not (x["dataCrtYm"] == "202610" and x["wkplNm"] == "현대제철주식회사당진공장")]
    return r, d, p


class Clock:
    def __init__(self, step=0.0):
        self.t, self.step = 0.0, step

    def __call__(self):
        self.t += self.step
        return self.t


class WorkforceTest(unittest.TestCase):
    def test_name_rules_and_project_tiers(self):
        own = {c["company"]: __import__("re").compile(c["own"]) for c in json.loads(w.CONFIG.read_text(encoding="utf-8"))["companies"]}
        self.assertTrue(own["현대제철"].search("현대제철(주)포항1공장") and own["현대제철"].search("현대제철 순천공장"))
        self.assertTrue(own["현대제철"].search("현대제철주식회사본사"))
        self.assertFalse(own["현대제철"].search("현대제철당진어린이집") or own["현대제철"].search("현대제철새마을금고"))
        self.assertTrue(own["기아"].search("기아(주) AutoLand광주") and own["기아"].search("기아 주식회사"))
        self.assertFalse(own["기아"].search("기아타이거즈(주)"))
        self.assertTrue(own["포스코"].search("주식회사포스코"))
        self.assertFalse(own["포스코"].search("(주)포스코퓨처엠") or own["포스코"].search("주식회사 포스코지와이알테크"))
        self.assertTrue(own["현대차"].search("현대자동차(주)"))
        self.assertFalse(own["현대차"].search("현대자동차(주)노동조합") or own["현대차"].search("방축점현대자동차(주)"))
        import re
        car, steel = re.compile("(?<![가-힣])현대(?:자동차|차)(?!운전|학원|공업|해체|운수)"), re.compile("현대제철")
        # 10-30 실제 이름: 한 공사에 시공사·공종별 현장이 여럿 — 공사 이름으로 묶는다
        for n in ("(주)디투엔지니어링/일용/현대자동차 0-프로젝트 건설공사 중 일반전기공사(HOOK-UP조립)", "주식회사 디와이시/일용/현대자동차 0-프로젝트 건설공사",
                  "두양건축(주)/상용/현대자동차 0-프로젝트 건설공사 중 인테리어공사(2공구)", "（주）동영산업/일용/현대자동차 0-프로젝트 건설공사 / 철재창호"):
            self.assertEqual(w.project_key(n, car), "현대자동차 0-프로젝트", n)
        kia = re.compile("(?<![가-힣])기아(?!대책|타이거즈|오토큐|현대특장)")
        for n in ("A/일용/AutoLand 화성 기아 LW 프로젝트 부대토목공사 (차체공장)", "B/상용/AutoLand 화성 기아 LW 프로젝트중일반전기공사(프레스선진화)"):
            self.assertEqual(w.project_key(n, kia), "AutoLand 화성 기아 LW 프로젝트", n)
        self.assertEqual(w.project_key("C/일용/현대제철 당진 LNG 자가발전사업, 수처리 기계설치공사", steel), "현대제철 당진 LNG 자가발전사업")
        posco = re.compile(next(c["word"] for c in json.loads(w.CONFIG.read_text(encoding="utf-8"))["companies"] if c["company"] == "포스코"))
        self.assertTrue(posco.search("D/일용/포스코(광양)#1 전기로 신설_400톤 이상 크레인") and posco.search("E/일용/포스코광양제철소 3고로"))
        self.assertFalse(posco.search("광양 포스코중타이에어솔루션 희귀가스공장 건설공사") or posco.search("포스코이앤씨/일용/아파트")
                         or posco.search("포스코서리풀 업무복합시설"))
        self.assertEqual(w.project_key("더원종합건설 주식회사-(일용)현대자동차 인증중고차 군산센터 신축공사", car), "현대자동차 인증중고차 군산센터 신축공사")
        self.assertEqual(w.project_key("디씨티준오 주식회사/일용/23년 현대제철 1,2연주기 ASTC확대적용, 전기설치공사", steel), "현대제철 1,2연주기 ASTC확대적용, 전기설치공사")
        self.assertEqual(w.project_key("거명이앤씨(주)/일용/(기계공사)당진 현대제철 1고로 원료 집진설비 개선 PJT", steel), "당진 현대제철 1고로 원료 집진설비 개선 PJT")
        self.assertEqual(w.project_tier("현대자동차 0-프로젝트"), "A")
        self.assertEqual(w.project_tier("현대제철:순천냉연공장 계근대 사무실 신축공사"), "B")
        self.assertEqual(w.project_tier("포스코(광양)전기로 철도건널목 Smart CCTV 시스템 구축"), "B")
        self.assertEqual(w.project_tier("대한전선(주) 당진해저케이블 2공장 신축공사"), "A")
        self.assertEqual(w.project_tier("현대제철 당진 전기로 신설공사 기계설치"), "A")
        self.assertEqual(w.project_tier("현대자동차 인증중고차 군산센터 신축공사"), "B")  # 서비스·판매 시설 신축은 공장 투자가 아님
        self.assertEqual(w.project_tier("현대자동차 남양연구소 기숙사 신축"), "B")
        self.assertEqual(w.project_tier("당진 현대제철 1고로 원료 집진설비 개선 PJT"), "C")  # 개선(보수 낱말)
        self.assertEqual(w.project_tier("당진 현대제철 전기공사"), "B")
        self.assertEqual(w.project_tier("현대제철 당진 사무동 청소"), "C")
        self.assertEqual(w.month_before("202601"), "202512")

    def test_dash_ilyong_contractor_prefix_is_split_and_old_records_reused_12_12(self):
        import re
        steel = re.compile("현대제철")
        # 12-12 운영: 괄호 없는 '-일용 ' — 시공사 이름이 공사 이름에 남아 '적용일 미확인' A로 따로 떴다
        self.assertEqual(w.project_key("미주설비(주)-일용 현대제철 당진제철소 LNG자가발전 사업 / HVAC공사", steel), "현대제철 당진제철소 LNG자가발전 사업")
        self.assertEqual(w.project_key("한빛설비(주)-상용 현대제철 당진 수소환원 실증 설비 사업 전기공사", steel), "현대제철 당진 수소환원 실증 설비 사업")
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        region = next(x for x in first["projects"] if "자가발전" in x["title"])["region"]
        old_title = "미주설비(주)-일용 현대제철 당진 수소환원 실증 설비 사업"
        first["projects"].append({"id": f"현대제철:{w.norm(old_title).lower()}:{region[:2]}", "company": "현대제철", "title": old_title,
                                  "names": [old_title + " / HVAC공사"], "sites": 1, "region": region, "month": "202609", "tier": "A",
                                  "firstSeen": "2026-10-01T09:00:00+09:00", "baseline": False})
        r2, d2, p2 = world(oct_data=True)
        r2.append(rec(3108, "202610", "한빛설비(주)-일용 현대제철 당진 수소환원 실증 설비 사업 / 전기공사", "44", "270"))
        doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=first, api=FakeApi(r2, d2, p2), clock=Clock())
        self.assertNotIn("수소환원", json.dumps(doc["events"], ensure_ascii=False))   # 이미 알린 공사를 새 공사로 다시 알리지 않는다
        old = next(x for x in doc["projects"] if x["title"] == old_title)
        self.assertEqual(old["sites"], 2)

    def test_baseline_backfill_then_delta(self):
        r, d, p = world()
        api = FakeApi(r, d, p)
        first = w.run(CFG, now=NOW, api=api, clock=Clock())
        self.assertEqual((first["status"], first["month"], first["scanStatus"]), ("complete", "202609", "complete"))
        self.assertEqual(first["events"], [])  # 기준선
        names = sorted(s["name"] for s in first["sites"])
        self.assertEqual(names, ["기아(주)AutoLand화성", "현대제철(주)포항1공장", "현대제철주식회사당진공장"])
        pohang = next(s for s in first["sites"] if "포항" in s["name"])
        self.assertEqual(pohang["history"], {"202609": {"members": 1150, "acq": 4, "loss": 106}, "202608": {"members": 1252, "acq": 6, "loss": 10}})
        self.assertEqual(pohang["backfilledMonth"], "202609")
        # 공사 현장: 9월 기준선, 아파트 보수·'경기아트센터'는 빠지고 보수·개선(C)은 보관 안 함
        self.assertEqual([(x["company"], x["title"], x["tier"], x["baseline"]) for x in first["projects"]],
                         [("현대제철", "현대제철 당진제철소 LNG 자가발전 사업", "A", True)])
        self.assertEqual(len(first["projectSeen"]), 2)
        # 같은 달 다음 실행: 검색을 다시 하지 않고 지난달 대비 변화만 낸다(포항 -102명 -8.1% → A, 화성 -26명 → 없음)
        api2 = FakeApi(r, d, p)
        second = w.run(CFG, now=NOW + dt.timedelta(hours=7), previous=first, api=api2, clock=Clock())
        self.assertEqual([x for x in api2.log if x[0] == "getBassInfoSearchV2"], [("getBassInfoSearchV2", "현대제철(주)", 1)])
        self.assertEqual([(e["tier"], e["kind"], e["company"]) for e in second["events"]], [("A", "인력 감소", "현대제철")])
        self.assertIn("현대제철(주)포항1공장(경북 시군구코드 111) 국민연금 가입자 1,252→1,150명(-102명, -8.1%) · 그달 신규 취득 4·상실 106 — 2026-09 자료",
                      second["events"][0]["text"])
        third = w.run(CFG, now=NOW + dt.timedelta(days=1), previous=second, api=FakeApi(r, d, p), clock=Clock())
        self.assertEqual(len(third["events"]), 1)  # 같은 변화는 한 번만

    def test_old_delta_text_is_rewritten_with_current_rules_12_24(self):
        # 12-24 운영: LS전선 안양 -22명 줄은 #2465(취득−상실 어긋남 메모) 전에 만들어져 옛 문구가 남았다 — 같은 달 줄은 문구만 다시 쓴다
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        second = w.run(CFG, now=NOW + dt.timedelta(hours=7), previous=first, api=FakeApi(r, d, p), clock=Clock())
        ev = second["events"][0]
        want, stamp = ev["text"], ev["detectedAt"]
        ev["text"] = "현대제철(주)포항1공장 옛 문구"
        third = w.run(CFG, now=NOW + dt.timedelta(days=1), previous=second, api=FakeApi(r, d, p), clock=Clock())
        self.assertEqual([(e["text"], e["detectedAt"], e["tier"]) for e in third["events"]], [(want, stamp, "A")])
        # 등급이 달라질 수치면(다시 알릴 일이라) 건드리지 않는다
        ev = third["events"][0]
        ev["text"], ev["tier"] = "옛 문구", "B"
        fourth = w.run(CFG, now=NOW + dt.timedelta(days=2), previous=third, api=FakeApi(r, d, p), clock=Clock())
        self.assertEqual(fourth["events"][0]["text"], "옛 문구")

    def test_new_month_events(self):
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        r2, d2, p2 = world(oct_data=True)
        doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=first, api=FakeApi(r2, d2, p2), clock=Clock())
        self.assertEqual(doc["month"], "202610")
        got = sorted((e["tier"], e["kind"], e["company"]) for e in doc["events"])
        self.assertEqual(got, sorted([("A", "새 공사 현장", "현대제철"), ("A", "새 공사 현장", "기아"), ("B", "새 공사 현장 묶음", "현대제철"),
                                      ("A", "새 자사 사업장", "현대제철"), ("B", "자사 사업장 목록에서 빠짐", "현대제철"),
                                      ("B", "인력 변동", "기아")]))  # 포항 1,150→1,140(-10)은 기준 미달
        ev = {e["kind"] + e["company"]: e["text"] for e in doc["events"]}
        self.assertIn("「현대제철 당진 전기로 신설공사 기계설치」 · 충남 시군구코드 270 · 첫 현장 적용 2026-10-05 · 가입자 41명 · 현장 이름 예 「(주)대한건설/일용/",
                      ev["새 공사 현장현대제철"])
        self.assertIn("기아 오토랜드 화성 PBV 2공장 신축공사", ev["새 공사 현장기아"])
        self.assertIn("현대제철 이름이 든 새 공사 1건(2026-10 자료): 「당진 현대제철 전기공사」(첫 현장 적용 2026-09-12, 가입자 12명)",
                      ev["새 공사 현장 묶음현대제철"])
        self.assertIn("현대제철 순천공장", ev["새 자사 사업장현대제철"])
        self.assertIn("2026-09에 있던 사업장이 2026-10 검색 결과에 없음", ev["자사 사업장 목록에서 빠짐현대제철"])
        self.assertIn("11,560→11,300명(-260명, -2.2%)", ev["인력 변동기아"])
        self.assertNotIn("청소", json.dumps(doc["events"], ensure_ascii=False))
        # 이미 아는 공사(9월 기준선 'LNG 자가발전 사업')에 시공사 현장이 하나 더 생기면 이벤트 없이 현장 수만 는다
        self.assertNotIn("자가발전", json.dumps(doc["events"], ensure_ascii=False))
        lng = next(x for x in doc["projects"] if "자가발전" in x["title"])
        self.assertEqual((lng["sites"], lng["baseline"]), (2, True))

    def test_detail_cap_reads_every_company_a_site_before_b_12_20(self):
        # 12-20 운영: 상세 읽기 상한을 회사 순서대로 써 앞 회사 B 묶음이 상한을 다 쓰고 뒤 회사 A가 '적용일 미확인 · 가입자 ?명'
        from unittest import mock
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        r2, d2, p2 = world(oct_data=True)
        # 두 회사 모두 A 1건·B 1건 — 회사 순서와 상관없이 앞 회사 B가 뒤 회사 A의 상한을 먹던 꼴
        r2.append(rec(3110, "202610", "삼우기전/일용/기아 오토랜드 화성 전기공사", "41", "591"))
        d2[3110] = det(5, "20261001", "전기공사업")
        with mock.patch.object(w, "PROJECT_DETAIL_MAX", 2):
            doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=first, api=FakeApi(r2, d2, p2), clock=Clock())
        ev = {e["kind"] + e["company"]: e["text"] for e in doc["events"]}
        self.assertIn("첫 현장 적용 2026-10-05 · 가입자 41명", ev["새 공사 현장현대제철"])
        self.assertIn("첫 현장 적용 2026-10-02 · 가입자 77명", ev["새 공사 현장기아"])
        # 상한을 A가 다 쓰면 B 묶음은 못 읽는다
        # 12-24: 못 읽은 현장은 '가입자 ?명' 대신 말로 적는다
        both = ev["새 공사 현장 묶음현대제철"] + ev["새 공사 현장 묶음기아"]
        self.assertIn("상세 못 읽음, 적용일·가입자 수 미확인", both)
        self.assertNotIn("?명", both)

    def test_old_site_in_new_project_bundle_is_marked_and_sorted_last_12_12(self):
        # 12-12 운영: '새 공사 현장 묶음'에 첫 현장 적용 2024-09-27·가입자 0명 현장이 새 공사처럼 섞였다(처음 잡혔을 뿐)
        self.assertTrue(w.old_site({"adptDt": "20240927", "month": "202610"}))
        self.assertFalse(w.old_site({"adptDt": "20251015", "month": "202610"}))   # 12개월 — 아직 새 현장으로 본다
        self.assertFalse(w.old_site({"adptDt": None, "month": "202610"}))
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        r2, d2, p2 = world(oct_data=True)
        r2.append(rec(3109, "202610", "한결전기(주)/일용/현대제철 당진 냉연 전기공사", "44", "270"))
        d2[3109] = det(0, "20240927", "전기공사업")
        doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=first, api=FakeApi(r2, d2, p2), clock=Clock())
        text = next(e["text"] for e in doc["events"] if e["kind"] == "새 공사 현장 묶음")
        self.assertIn("새 공사 2건(2026-10 자료, 그중 1건은 첫 현장 적용이 1년 넘은 현장): 「당진 현대제철 전기공사」", text)
        self.assertIn("(첫 현장 적용 2024-09-27·1년 넘은 현장, 이번에 처음 잡힘, 가입자 0명)", text)
        self.assertLess(text.index("당진 현대제철 전기공사"), text.index("냉연"))

    def test_old_investment_site_is_b_not_a_12_23(self):
        # 12-23 운영: 「현대자동차 남양연구소 C지구 인증내구2동 신축공사」(첫 현장 적용 2023-11-09, 가입자 0명)가 새 공사 현장 A로 떴다
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        r2, d2, p2 = world(oct_data=True)
        r2.append(rec(3111, "202610", "조영일렉컴(주)/일용/현대제철 당진 냉연 3공장 신축공사", "44", "270"))
        d2[3111] = det(0, "20231109", "전기공사업")
        doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=first, api=FakeApi(r2, d2, p2), clock=Clock())
        got = {e["text"].split("」")[0]: e["tier"] for e in doc["events"] if e["kind"] == "새 공사 현장"}
        self.assertEqual(got["「현대제철 당진 냉연 3공장 신축공사"], "B")
        self.assertEqual(got["「현대제철 당진 전기로 신설공사 기계설치"], "A")   # 2026-10 적용 — 그대로 A
        old = next(e["text"] for e in doc["events"] if "냉연 3공장" in e["text"])
        self.assertIn("첫 현장 적용 2023-11-09·1년 넘은 현장, 이번에 처음 잡힘", old)

    def test_failures_are_unconfirmed(self):
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        bad = w.run(CFG, now=NOW + dt.timedelta(days=1), previous=first, api=FakeApi(r, d, p, key_error=True), clock=Clock())
        self.assertEqual(bad["status"], "failed")
        self.assertIn("표지 조회 코드 30", bad["checks"][0]["error"])
        self.assertEqual(len(bad["sites"]), 3)  # 지난 결과 그대로
        # 새 달인데 '기아' 검색이 실패: 일부 실패, 기아 사업장은 빠짐으로 보지 않는다
        r2, d2, p2 = world(oct_data=True)
        doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=first, api=FakeApi(r2, d2, p2, down={"기아"}), clock=Clock())
        self.assertEqual((doc["status"], doc["scanStatus"]), ("partial", "partial"))
        self.assertIn("기아(HTTP 502)", doc["checks"][0]["error"])
        self.assertFalse(any(e["company"] == "기아" and e["kind"] in ("자사 사업장 목록에서 빠짐", "새 공사 현장") for e in doc["events"]))
        # 화성 사업장 10월 수치는 사업장 이름 검색(채우기)으로 따로 읽혀 비교된다
        self.assertTrue(any(e["company"] == "기아" and e["kind"] == "인력 변동" for e in doc["events"]))
        # 다음 실행은 같은 달이어도 다시 전체를 읽는다
        again = w.run(CFG, now=NOW + dt.timedelta(days=21), previous=doc, api=FakeApi(r2, d2, p2), clock=Clock())
        self.assertEqual(again["scanStatus"], "complete")
        self.assertTrue(any(e["company"] == "기아" and e["kind"] == "새 공사 현장" for e in again["events"]))

    def test_company_wide_disappearance_is_held_once_then_reported(self):
        # 11-29: 한 회사 자사 사업장이 새 달 검색에 한꺼번에 안 보이면(원천이 그 회사 줄을 덜 냈을 수 있음) 처음 한 번은 빠짐을 미룬다
        cfg = {**CFG, "sentinel": "기아(주)"}
        r, d, p = world()
        first = w.run(cfg, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        r2, d2, p2 = world(oct_data=True)
        hole = [x for x in r2 if not (x["dataCrtYm"] == "202610" and x["wkplNm"].startswith("현대제철"))]
        doc = w.run(cfg, now=NOW + dt.timedelta(days=20), previous=first, api=FakeApi(hole, d2, p2), clock=Clock())
        self.assertEqual(doc["month"], "202610")
        self.assertFalse(any(e["kind"] == "자사 사업장 목록에서 빠짐" for e in doc["events"]))
        self.assertEqual((doc["status"], doc["scanStatus"], doc["goneHeld"]), ("partial", "partial", {"현대제철": "202610"}))
        self.assertIn("현대제철 자사 사업장 2곳이 2026-10 검색에 없음(보인 곳 0) — 원천 반영 전일 수 있어 빠짐 판단 미룸", doc["checks"][0]["error"])
        self.assertTrue(any(e["company"] == "기아" and e["kind"] == "인력 변동" for e in doc["events"]))
        # 다음 실행(같은 달 다시 전체 읽기)에서도 없으면 그때 알린다 — 비교 달은 그 앞 달(9월)
        again = w.run(cfg, now=NOW + dt.timedelta(days=21), previous=doc, api=FakeApi(hole, d2, p2), clock=Clock())
        gone = [e for e in again["events"] if e["kind"] == "자사 사업장 목록에서 빠짐"]
        self.assertEqual(len(gone), 2)
        self.assertTrue(all("2026-09에 있던 사업장이 2026-10 검색 결과에 없음" in e["text"] and "한 번 미뤘다가 다시 읽어도 없음" in e["text"] for e in gone))
        self.assertEqual(again["scanStatus"], "complete")
        self.assertNotIn("goneHeld", again)
        # 다시 읽었을 때 사업장이 돌아오면 미룬 표시를 지우고, 실제로 빠진 한 곳(당진 이름 바뀜)만 평소대로 알린다
        back = w.run(cfg, now=NOW + dt.timedelta(days=21), previous=doc, api=FakeApi(r2, d2, p2), clock=Clock())
        gone = [e for e in back["events"] if e["kind"] == "자사 사업장 목록에서 빠짐"]
        self.assertEqual([("당진공장" in e["text"], "미뤘다가" in e["text"]) for e in gone], [(True, False)])
        self.assertNotIn("goneHeld", back)

    def test_own_field_site_is_not_new_plant(self):
        # 12-13 실제: '대한전선(주)/일용/24년 현대제철 당진 LNG 자가발전사업, 초고압케이블'(가입자 4명)이 '새 자사 사업장' A로 나오던 것
        cfg = {"sentinel": "현대제철(주)", "companies": [
            c for c in json.loads(w.CONFIG.read_text(encoding="utf-8"))["companies"] if c["company"] in ("현대제철", "대한전선")]}
        r, d, p = world()
        r += [rec(1201, ym, "대한전선(주)", "44", "270") for ym in ("202608", "202609")]
        d[1201] = det(500, "19550221", "절연선 제조업")
        first = w.run(cfg, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        r2, d2, p2 = world(oct_data=True)
        r2 += [rec(1201, ym, "대한전선(주)", "44", "270") for ym in ("202608", "202609", "202610")]
        r2.append(rec(3201, "202610", "대한전선(주)/일용/24년 현대제철 당진 LNG 자가발전사업, 초고압케이블", "44", "270"))
        d2[1201], d2[3201] = det(500, "19550221", "절연선 제조업"), det(4, "20260901", "기타 절연선 및 케이블 제조업")
        doc = w.run(cfg, now=NOW + dt.timedelta(days=20), previous=first, api=FakeApi(r2, d2, p2), clock=Clock())
        got = {(e["tier"], e["kind"], e["company"]): e["text"] for e in doc["events"] if e["company"] in ("대한전선", "현대제철") and "자사" in e["kind"]}
        self.assertIn(("A", "새 자사 사업장", "현대제철"), got)  # 순천공장은 그대로 A
        self.assertNotIn(("A", "새 자사 사업장", "대한전선"), got)
        field = got[("B", "새 자사 공사 현장", "대한전선")]
        self.assertIn("가입자 4명", field)
        self.assertIn("새 공장·사무소가 아니라 출입처가 낸 공사·납품 현장으로 보임", field)

    def test_time_budget_leaves_history_for_later(self):
        r, d, p = world()
        clock = Clock()
        doc = w.run(CFG, now=NOW, api=FakeApi(r, d, p, clock=clock, tick=30.0), clock=clock, budget=400)
        pending = next(c for c in doc["checks"] if "채우기" in c["source"])["pending"]
        self.assertGreater(pending, 0)
        self.assertEqual(doc["scanStatus"], "complete")


    def test_backfill_skips_a_failing_site_instead_of_stopping_12_23(self):
        # 12-23 19:25·19:38 운영: 채우기 첫 사업장 이름 검색이 ConnectionError로 끊기자 채우기 전체가 멈췄다(API 5회)
        r, d, p = world()
        for name in ("현대제철(주)포항1공장", "기아(주)AutoLand화성", "현대제철주식회사당진공장"):
            doc = w.run(CFG, now=NOW, api=FakeApi(r, d, p, down={name}), clock=Clock())
            done = {s["name"]: s.get("backfilledMonth") for s in doc["sites"]}
            self.assertEqual(sorted(n for n, m in done.items() if m == "202609"), sorted(set(done) - {name}))
            bf = next(c for c in doc["checks"] if c["source"] == "국민연금 사업장(지난 12개월 채우기)")
            self.assertEqual(bf["status"], "partial")
            self.assertIn(f"지난 달 채우기 1곳 이름 검색 실패({name}: HTTP 502)", bf["error"])

    def test_site_whose_name_search_keeps_failing_goes_last_12_23(self):
        # 12-23 20:09 운영: 주식회사 영풍 이름 검색이 실행마다 시간 초과로 맨 앞에서 시간을 먼저 썼다
        import copy
        r, d, p = world()
        bad = "현대제철주식회사당진공장"
        doc = w.run(CFG, now=NOW, api=FakeApi(r, d, p, down={bad}), clock=Clock())
        doc = w.run(CFG, now=NOW + dt.timedelta(hours=1), previous=copy.deepcopy(doc), api=FakeApi(r, d, p, down={bad}), clock=Clock())
        self.assertEqual(next(s for s in doc["sites"] if s["name"] == bad)["backfillFails"], 2)
        r2, d2, p2 = world(oct_data=True)
        api = FakeApi(r2, d2, p2)
        doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=copy.deepcopy(doc), api=api, clock=Clock())
        names = {s["name"] for s in doc["sites"]}
        order = [n for op, n, _ in api.log if op == "getBassInfoSearchV2" and n in names]
        self.assertEqual(order[-1], bad)
        self.assertGreater(len(order), 1)
        self.assertNotIn("backfillFails", next(s for s in doc["sites"] if s["name"] == bad))   # 성공하면 지움

    def test_backfill_stops_after_three_failures_in_a_row_12_23(self):
        r, d, p = world()
        api = FakeApi(r, d, p, down={"현대제철(주)포항1공장", "기아(주)AutoLand화성", "현대제철주식회사당진공장"})
        doc = w.run(CFG, now=NOW, api=api, clock=Clock())
        bf = next(c for c in doc["checks"] if c["source"] == "국민연금 사업장(지난 12개월 채우기)")
        self.assertIn("지난 달 채우기 3곳 이름 검색 실패(", bf["error"])
        self.assertIn("연달아 3곳 실패로 멈춤", bf["error"])

    def test_new_sites_and_projects_read_before_known_site_details_12_23(self):
        # 12-23 운영: 202611 자료 실행(21분)이 이미 아는 자사 사업장 상세에 시간을 다 써 새 공사 상세를 못 읽었다
        # (포스코 새 공사 23건 대부분 '적용일 미확인 · 가입자 ?명'). 새 현장 상세는 그 실행에서만 읽을 수 있다.
        import copy

        def extra(r, d, months):
            for i, ym in enumerate(months):
                for k in range(6):
                    seq = 5000 + 100 * i + k
                    r.append(rec(seq, ym, f"현대제철(주){k + 2}공장"))
                    d[seq] = det(100 + k)
        r, d, p = world()
        extra(r, d, ["202608", "202609"])
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        r2, d2, p2 = world(oct_data=True)
        extra(r2, d2, ["202608", "202609", "202610"])
        clock = Clock()
        doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=copy.deepcopy(first), api=FakeApi(r2, d2, p2, clock=clock, tick=30.0),
                    clock=clock, budget=500)
        ev = {e["kind"] + e["company"]: e["text"] for e in doc["events"]}
        self.assertIn("첫 현장 적용 2026-10-05 · 가입자 41명", ev["새 공사 현장현대제철"])
        self.assertIn("첫 현장 적용 2026-10-02 · 가입자 77명", ev["새 공사 현장기아"])
        self.assertIn("첫 현장 적용 2026-09-12, 가입자 12명", ev["새 공사 현장 묶음현대제철"])
        self.assertIn("현대제철 순천공장", ev["새 자사 사업장현대제철"])
        # 이미 아는 사업장 상세는 시간 한도로 남기고(다음 실행·채우기가 이어 받음) 그 사실을 적는다
        # 12-23: 상세 칸을 따로 둔다 — 시간 한도는 실패가 아니라 남은 수(pending)로, 출입처 검색 칸은 정상
        dc = next(c for c in doc["checks"] if c["source"] == "국민연금 사업장(자사 사업장 상세)")
        self.assertEqual(dc["note"], "시간 한도 — 자사 사업장 상세 일부는 다음 실행에서")
        self.assertTrue(dc["pending"] > 0 and "error" not in dc)
        self.assertEqual((doc["checks"][0]["source"], doc["checks"][0]["status"]), ("국민연금 사업장(출입처 검색)", "ok"))

    def test_site_detail_failure_is_its_own_check_not_search_failure_12_23(self):
        # 12-23 19:07 운영: 검색은 다 읽었고 자사 사업장 상세 1곳만 실패했는데 '국민연금 사업장(출입처 검색)'이
        # partial로 적혀 수집 상태에 '4회 연속 실패, 15:50부터'로 떴다
        class DetailFail(FakeApi):
            def call(self, op, params, *, rows=100, page=1):
                if op == "getPdAcctoSttusInfoSearchV2":
                    raise w.ApiError("ConnectionError")
                return super().call(op, params, rows=rows, page=page)
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        r2, d2, p2 = world(oct_data=True)
        doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=first, api=DetailFail(r2, d2, p2), clock=Clock())
        search = doc["checks"][0]
        self.assertEqual((search["source"], search["status"]), ("국민연금 사업장(출입처 검색)", "ok"))
        self.assertNotIn("error", search)
        dc = next(c for c in doc["checks"] if c["source"] == "국민연금 사업장(자사 사업장 상세)")
        self.assertEqual(dc["status"], "partial")
        self.assertRegex(dc["error"], r"^자사 사업장 상세 \d+곳 실패$")
        self.assertEqual(doc["status"], "partial")

    def test_failed_search_page_is_recorded_12_23(self):
        # 12-23: 같은 검색어가 두 실행 연속 ConnectionError — 둘째 쪽부터 끊기면 몇 쪽째인지 남긴다
        class DeepFail(FakeApi):
            def call(self, op, params, *, rows=100, page=1):
                if op == "getBassInfoSearchV2" and params["wkplNm"] == "기아" and page >= 2:
                    raise w.ApiError("ConnectionError")
                return super().call(op, params, rows=rows, page=page)
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        r2, d2, p2 = world(oct_data=True)
        # 기아 10월 줄을 한 쪽(100줄)이 넘게
        r2 += [rec(4000 + i, "202610", f"기아(주) 지점{i}", "41", "591") for i in range(120)]
        doc = w.run(CFG, now=NOW + dt.timedelta(days=20), previous=first, api=DeepFail(r2, d2, p2), clock=Clock())
        self.assertIn("기아(2쪽째 ConnectionError, 앞 1쪽은 읽음)", doc["checks"][0]["error"])


class DeltaTier(unittest.TestCase):
    def test_small_rise_is_reference_small_drop_stays_b(self):
        # 10-31 운영: 한화솔루션 울산1 521→536(+15)이 B '미보도 후보'로 떴다 — 늘어난 변동은 참고(C), 줄어든 변동은 B
        site = {"name": "한화솔루션(주) 울산1", "region": "31140",
                "history": {"202608": {"members": 521}, "202609": {"members": 536, "acq": 17, "loss": 4}}}
        self.assertEqual(w.delta_event(site, "202609")[:2], ("C", "인력 변동"))
        site["history"]["202609"]["members"] = 506
        self.assertEqual(w.delta_event(site, "202609")[:2], ("B", "인력 변동"))
        site["history"]["202609"]["members"] = 600  # +79 ≥ max(30, 3%) → 인력 증가 B
        self.assertEqual(w.delta_event(site, "202609")[:2], ("B", "인력 증가"))

    def test_flow_that_does_not_explain_the_change_is_noted_12_23(self):
        # 12-23 운영: 한화솔루션 본사 698→681명(-17명)인데 그달 취득 9·상실 8 — 감원으로 읽히지 않게 어긋남을 붙인다
        site = {"name": "한화솔루션 주식회사", "region": "11140",
                "history": {"202610": {"members": 698}, "202611": {"members": 681, "acq": 9, "loss": 8}}}
        tier, kind, text = w.delta_event(site, "202611")
        self.assertEqual((tier, kind), ("B", "인력 변동"))
        self.assertIn("그달 신규 취득 9·상실 8(취득−상실 +1명 — 가입자 수 차이와 18명 어긋남", text)
        # 포스코 16,921→17,671명(+750), 취득 860·상실 179(+681)처럼 대체로 맞으면 붙이지 않는다
        site = {"name": "주식회사포스코", "region": "47111",
                "history": {"202610": {"members": 16921}, "202611": {"members": 17671, "acq": 860, "loss": 179}}}
        self.assertNotIn("어긋남", w.delta_event(site, "202611")[2])


class GatewayRetry(unittest.TestCase):
    def test_gateway_timeout_is_retried_once_but_key_errors_are_not(self):
        # 10-30 운영: '지난 달 채우기 코드 05'(SERVICE_TIMEOUT)로 그 실행 검색이 일부 실패
        class Resp:
            def __init__(self, text, status=200):
                self.text, self.status_code = text, status
        timeout = '{"OpenAPI_ServiceResponse":{"cmmMsgHeader":{"returnAuthMsg":"SERVICE_TIMEOUT_ERROR","returnReasonCode":"05"}}}'
        ok = '{"response":{"header":{"resultCode":"00"},"body":{"totalCount":1,"items":{"item":[{"seq":"1"}]}}}}'
        replies, waits = [Resp(timeout), Resp(ok)], []
        api = w.Api("k", get=lambda *a, **k: replies.pop(0), sleep=waits.append)
        self.assertEqual(api.call("getBassInfoSearchV2", {}), (1, [{"seq": "1"}]))
        self.assertEqual((api.calls, waits[0]), (2, 3.0))
        api = w.Api("k", get=lambda *a, **k: Resp(timeout), sleep=lambda s: None)
        with self.assertRaisesRegex(w.ApiError, "코드 05"):
            api.call("getBassInfoSearchV2", {})
        self.assertEqual(api.calls, 2)
        denied = '{"OpenAPI_ServiceResponse":{"cmmMsgHeader":{"returnReasonCode":"30"}}}'
        api = w.Api("k", get=lambda *a, **k: Resp(denied), sleep=lambda s: None)
        with self.assertRaisesRegex(w.ApiError, "코드 30"):
            api.call("getBassInfoSearchV2", {})
        self.assertEqual(api.calls, 1)  # 키 오류는 다시 부르지 않음

    def test_network_error_gets_one_longer_retry_12_23(self):
        # 12-23 운영: 실행마다 다른 검색어가 ConnectionError — 네트워크 예외는 3초 뒤, 그래도 끊기면 15초 뒤 한 번 더
        class Resp:
            def __init__(self, text, status=200):
                self.text, self.status_code = text, status
        ok = '{"response":{"header":{"resultCode":"00"},"body":{"totalCount":1,"items":{"item":[{"seq":"1"}]}}}}'

        def flaky(n):
            left = [n]

            def get(*a, **k):
                if left[0]:
                    left[0] -= 1
                    raise ConnectionError("reset")
                return Resp(ok)
            return get
        waits = []
        api = w.Api("k", get=flaky(2), sleep=waits.append)
        self.assertEqual(api.call("getBassInfoSearchV2", {}), (1, [{"seq": "1"}]))
        self.assertEqual((api.calls, waits[:2]), (3, [3.0, 15.0]))
        api = w.Api("k", get=flaky(3), sleep=lambda s: None)
        with self.assertRaisesRegex(w.ApiError, "ConnectionError"):
            api.call("getBassInfoSearchV2", {})
        self.assertEqual(api.calls, 3)
        # 시간 초과는 한 번에 60초라 두 번까지만

        class ConnectTimeout(Exception):
            pass

        def slow(*a, **k):
            raise ConnectTimeout()
        api = w.Api("k", get=slow, sleep=lambda s: None)
        with self.assertRaisesRegex(w.ApiError, "ConnectTimeout"):
            api.call("getBassInfoSearchV2", {})
        self.assertEqual(api.calls, 2)
        # HTTP 오류는 지금처럼 두 번까지만
        api = w.Api("k", get=lambda *a, **k: Resp("", 502), sleep=lambda s: None)
        with self.assertRaisesRegex(w.ApiError, "HTTP 502"):
            api.call("getBassInfoSearchV2", {})
        self.assertEqual(api.calls, 2)




class NewBeatBaselineTest(unittest.TestCase):
    def test_company_added_in_the_same_month_is_read_once_as_baseline(self):
        # 11-01: 석유화학·정유 6곳을 같은 달(9월 자료) 중간에 넣었다 — 새 달을 기다리지 않고 그 회사만 읽어 기준선으로(이벤트 없음)
        r, d, p = world()
        first = w.run(CFG, now=NOW, api=FakeApi(r, d, p), clock=Clock())
        self.assertEqual(first["companies"], ["기아", "현대제철"])
        lg = {"company": "LG화학", "terms": ["엘지화학"], "own": "^\\(주\\)엘지화학", "word": "엘지화학|LG화학"}
        cfg = {"sentinel": CFG["sentinel"], "companies": CFG["companies"] + [lg]}
        r2 = r + [rec(5001, "202609", "(주)엘지화학", "11", "560"),
                  rec(5002, "202609", "주식회사진흥플랜트-(상용)(주)엘지화학 여수공장 신설공사", "46", "130"),
                  rec(5003, "202608", "(주)엘지화학", "11", "560")]
        d2 = {**d, 5001: det(12000, "19470101", "화학"), 5003: det(11900, "19470101", "화학"), 5002: det(40, "20260901", "기계설치")}
        api = FakeApi(r2, d2, p)
        doc = w.run(cfg, now=NOW + dt.timedelta(hours=7), previous=first, api=api, clock=Clock())
        searched = {x[1] for x in api.log if x[0] == "getBassInfoSearchV2"}
        self.assertIn("엘지화학", searched)
        self.assertNotIn("기아", searched)   # 같은 달이라 예전 회사는 다시 검색하지 않는다
        self.assertFalse([e for e in doc["events"] if e["company"] == "LG화학"])   # 기준선: 새 사업장·새 공사 이벤트 없음
        self.assertTrue(any(s["company"] == "LG화학" for s in doc["sites"]))
        self.assertTrue(all(pr.get("baseline") for pr in doc["projects"] if pr["company"] == "LG화학"))
        self.assertEqual(doc["companies"], ["LG화학", "기아", "현대제철"])
        again = w.run(cfg, now=NOW + dt.timedelta(hours=14), previous=doc, api=FakeApi(r2, d2, p), clock=Clock())
        self.assertIn("새 달 없음", again["checks"][0].get("note", ""))   # 다음 실행은 평소대로(다시 읽지 않음)



class MainRunTest(unittest.TestCase):
    """12-11 08:34 실패(GitHub 예약이 12-10 15:50 칸보다 16.7시간 늦게 와서 돌았고, 표지 조회 ConnectTimeout으로 실패 종료) 회귀."""

    def _main(self, previous, event, cover_error=None):
        import contextlib
        import io
        import os
        from unittest import mock
        import private_store

        class CoverApi:
            calls = 0

            def __init__(self, *_a, **_k):
                pass

            def call(self, op, params, **_k):
                CoverApi.calls += 1
                if cover_error:
                    raise w.ApiError(cover_error)
                return 1, [{"dataCrtYm": "202610"}]

        out = io.StringIO()
        # GITHUB_EVENT_PATH 비움: 예약 실행 중의 테스트 단계에서 실제 예약 칸이 끼어들지 않게(시각 기준 옛 규칙으로 검사).
        env = {"DATA_GO_KR_KEY": "k", "MCP_ACCESS_TOKEN": "t", "GITHUB_EVENT_NAME": event, "GITHUB_EVENT_PATH": ""}
        with mock.patch.dict(os.environ, env), mock.patch.object(sys, "argv", ["kr_workforce_watch.py"]), \
                mock.patch.object(private_store, "get", return_value=previous), \
                mock.patch.object(private_store, "put", return_value=200) as put, \
                mock.patch.object(w, "Api", CoverApi), contextlib.redirect_stdout(out):
            w.main()
        return out.getvalue(), CoverApi.calls, put

    @staticmethod
    def _prev(hours_ago, status="complete"):
        now = dt.datetime.now(KST)
        return {"generatedAt": (now - dt.timedelta(hours=hours_ago)).isoformat(timespec="seconds"), "status": status,
                "month": "202610", "scanStatus": "complete", "sites": [], "projects": [], "events": [], "companies": []}

    def test_late_schedule_after_todays_on_time_run_is_skipped(self):
        out, calls, put = self._main(self._prev(16.7), "schedule")
        self.assertIn("skip-late-schedule", out)
        self.assertEqual(calls, 0)
        put.assert_not_called()

    def test_schedule_still_runs_when_the_on_time_request_was_missed(self):
        out, calls, _ = self._main(self._prev(24.5), "schedule")
        self.assertNotIn("skip-late-schedule", out)
        self.assertGreater(calls, 0)

    def test_one_cover_timeout_after_a_recent_good_result_is_a_warning(self):
        out, _, put = self._main(self._prev(17), "workflow_dispatch", cover_error="ConnectTimeout")
        self.assertIn("title=kr-workforce-failed::", out)
        put.assert_not_called()  # 이전 결과를 덮어쓰지 않는다

    def test_cover_failure_without_a_recent_good_result_still_fails(self):
        for prev in (self._prev(50), self._prev(3, status="failed"), None):
            with self.assertRaises(SystemExit):
                self._main(prev, "workflow_dispatch", cover_error="ConnectTimeout")

    def test_recent_good_result_window(self):
        now = dt.datetime(2026, 12, 11, 8, 34, tzinfo=KST)
        self.assertAlmostEqual(w.recent_good_result({"generatedAt": "2026-12-10T15:50:30+09:00", "status": "complete"}, now), 16.73, places=1)
        self.assertIsNone(w.recent_good_result({"generatedAt": "2026-12-08T15:50:30+09:00", "status": "complete"}, now))
        self.assertIsNone(w.recent_good_result({"generatedAt": "2026-12-10T15:50:30+09:00", "status": "failed"}, now))
        self.assertIsNone(w.recent_good_result({"generatedAt": "bad"}, now))
        self.assertIsNone(w.recent_good_result(None, now))

if __name__ == "__main__":
    unittest.main()
