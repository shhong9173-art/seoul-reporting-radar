"""굴뚝 측정(가동 신호): 10-30 실제 응답 칸 모양의 가짜 API로 출입처 사업장 이름 규칙(계열사·동명 회사 제외), 첫 실행 기준선,
관측이 쌓이기 전 판단 안 함, 사업장 대부분 멈춤 A·일부 멈춤 B·작은 배출구 하나는 이벤트 없음, 측정 시각 멈춤, 새 배출구는 지켜본 기간대로(14일 A·7일 B·그 전 C), 빠진 배출구 B,
재가동 B, 조회 실패는 미확인."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_stack_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
T0 = dt.datetime(2026, 10, 30, 12, 0, tzinfo=KST)
CFG = json.loads(w.CONFIG.read_text(encoding="utf-8"))
CFG_SMALL = {"companies": [c for c in CFG["companies"] if c["company"] in ("현대제철", "포스코", "영풍")]}


def row(site, area, code, when, val):
    # rltmMesureResult item 칸(10-30 실제 응답과 같은 이름)
    return {"area_nm": area, "fact_manage_nm": site, "stack_code": code, "mesure_dt": when.strftime("%Y-%m-%d %H:%M"),
            "tsp_mesure_value": None if val is None else f"{val * 0.2:.2f}", "sox_mesure_value": None if val is None else f"{val:.2f}",
            "nox_mesure_value": None if val is None else f"{val * 0.5:.2f}", "hcl_mesure_value": None, "hf_mesure_value": None,
            "nh3_mesure_value": None, "co_mesure_value": None, "sox_exhst_perm_stdr_value": "140"}


class Api:
    def __init__(self, world, down=(), key_error=False, unfiltered=None):
        self.world, self.down, self.key_error, self.calls = world, set(down), key_error, []
        self.unfiltered = unfiltered   # 이름 없이 조회했을 때 돌려줄 줄(없으면 world 전체)

    def __call__(self, url, params=None, timeout=None):
        term = params.get("factManageNm")
        self.calls.append(term)
        if self.key_error:
            return R(403, '{"OpenAPI_ServiceResponse":{"cmmMsgHeader":{"returnReasonCode":"30"}}}')
        if term in self.down:
            raise type("ReadTimeout", (Exception,), {})("x")
        rows = (self.world if self.unfiltered is None else self.unfiltered) if term is None else [x for x in self.world if term in x["fact_manage_nm"]]
        items = rows[:params.get("numOfRows", 1000)]
        return R(200, json.dumps({"response": {"header": {"resultCode": "0", "resultMsg": "NORMAL_CODE"},
                                               "body": {"items": items, "totalCount": len(rows)}}}, ensure_ascii=False))


class R:
    def __init__(self, status, text):
        self.status_code, self.text = status, text


def world(t, pohang2=(20.0, 15.0), dangjin=(30.0, 8.0, 0.1), new_stack=False, extra=()):
    rows = [row("현대제철㈜포항2공장", "경상북도", str(i + 1), t, v) for i, v in enumerate(pohang2)]
    rows += [row("현대제철㈜", "충청남도", str(i + 1), t, v) for i, v in enumerate(dangjin)]
    rows += [row("㈜포스코 광양제철소", "전라남도", "1", t, 50.0), row("㈜포스코퓨처엠 광양화학사업부", "전라남도", "1", t, 9.0),
             row("㈜영풍석포제련소", "경상북도", "3", t, 12.0), row("영풍제지㈜", "경기도", "1", t, 4.0),
             row("아세아제지㈜ 세종공장", "세종특별자치시", "1", t, 4.0)]
    if new_stack:
        rows.append(row("현대제철㈜", "충청남도", "99", t, 6.0))
    return rows + list(extra)


def series(n, start=T0, **kw):
    """n번 실행(3시간 간격)한 결과 문서. kw는 실행 번호 → world() 인자 함수."""
    doc = None
    for i in range(n):
        t = start + dt.timedelta(hours=3 * i)
        args = kw.get("at", lambda i: {})(i)
        doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(world(t, **args)), sleep=lambda s: None)
    return doc


def aged(doc, days):
    """감시를 days일 전부터 돌린 것처럼(사업장 firstSeen·기준선을 앞당김)."""
    back = dt.timedelta(days=days)
    for site in doc["sites"]:
        site["firstSeen"] = (dt.datetime.fromisoformat(site["firstSeen"]) - back).isoformat(timespec="seconds")
    doc["baselineSince"] = (dt.datetime.fromisoformat(doc["baselineSince"]) - back).isoformat(timespec="seconds")
    return doc


class StackTest(unittest.TestCase):
    # 이 묶음은 감지 규칙(등급을 매기는 논리)을 본다 — 11-08 기자 판정 상한(cap_tiers)은 TierCapTest에서 따로 본다
    def setUp(self):
        self._cap = w.cap_tiers
        w.cap_tiers = lambda events: None

    def tearDown(self):
        w.cap_tiers = self._cap

    def test_number_josa_follows_last_digit_sound_12_19(self):
        # 12-19 화면: '측정값 85.09이 배출허용기준 14을 넘음' — 끝자리 소리(구·사)에 받침이 없다
        self.assertEqual(w.num_josa(85.09, "이가"), "85.09가")
        self.assertEqual(w.num_josa(14, "을를"), "14를")
        self.assertEqual(w.num_josa(160, "이가"), "160이")      # 십·백·천은 받침
        self.assertEqual(w.num_josa(267.79, "이가"), "267.79가")
        self.assertEqual(w.num_josa(91, "을를"), "91을")
        self.assertEqual(w.num_josa(63.8, "을를"), "63.8을")
        self.assertEqual(w.EXCEED_TEXT.findall("측정값 85.09가 배출허용기준 14를 넘음 / 측정값 160이 배출허용기준 140을 넘음"),
                         [("85.09", "14"), ("160", "140")])

    def test_names_and_baseline(self):
        doc = w.run(CFG_SMALL, now=T0, key="k", get=Api(world(T0)), sleep=lambda s: None)
        self.assertEqual(sorted(s["name"] for s in doc["sites"]), ["㈜영풍석포제련소", "㈜포스코 광양제철소", "현대제철㈜", "현대제철㈜포항2공장"])
        self.assertEqual(doc["events"], [])
        self.assertEqual(doc["status"], "complete")
        self.assertEqual(w.peak(row("x", "y", "1", T0, 10.0)), 10.0)

    def test_no_judgement_before_enough_observations(self):
        doc = series(5, at=lambda i: {"pohang2": (0.0, 0.0)} if i >= 2 else {})
        self.assertEqual([e for e in doc["events"] if "멈춤" in e["kind"] or "중단" in e["kind"]], [])

    def test_site_down_is_A_and_restart_is_B(self):
        # 6번 정상 뒤 포항2공장 두 배출구가 3번 연속 0 근처 → 사업장 가동 중단 신호 A(한 번만)
        doc = series(11, at=lambda i: {"pohang2": (0.1, 0.0)} if i >= 6 else {})
        down = [e for e in doc["events"] if e["kind"] == "사업장 가동 중단 신호"]
        self.assertEqual([(e["tier"], e["site"]) for e in down], [("A", "현대제철㈜포항2공장")])
        self.assertIn("평소 움직이던 배출구 2개 중 2개가 3번 연속 평소의 10% 아래", down[0]["text"])
        # 다시 움직이면 재가동 신호 B
        doc2 = w.run(CFG_SMALL, now=T0 + dt.timedelta(hours=34), previous=doc, key="k",
                     get=Api(world(T0 + dt.timedelta(hours=34))), sleep=lambda s: None)
        up = [e for e in doc2["events"] if e["kind"] == "사업장 재가동 신호"]
        self.assertEqual([(e["tier"], e["site"]) for e in up], [("B", "현대제철㈜포항2공장")])
        self.assertTrue(up[0]["text"].endswith("돌아옴 — 1번(평소 20.0→지금 20), 2번(평소 15.0→지금 15) · 지금 멈춤이 이어지는 배출구 없음"))

    def test_restart_names_the_stacks_that_came_back_and_the_ones_still_stopped(self):
        # 11-18 12:20·11-20 20:54·11-21 11:30 운영: KG스틸 당진 '멈췄던 배출구 2개 중 2개 측정값이 평소 수준으로 돌아옴'이 어느 배출구인지
        # 없이 났고, 가장 큰 8번(11-15 20:00부터)은 그동안 계속 멈춰 있었다
        doc = series(10, at=lambda i: {"dangjin": (30.0, 8.0, 6.0, 5.0) if i < 6 else (0.0, 0.0, 0.0, 5.0) if i < 9 else (0.0, 8.0, 6.0, 5.0)})
        up = [e for e in doc["events"] if e["kind"] == "사업장 재가동 신호" and e["site"] == "현대제철㈜"]
        self.assertEqual([e["text"] for e in up], ["현대제철㈜(충청남도): 멈췄던 배출구 3개 중 2개 측정값이 평소 수준으로 돌아옴 — 2번(평소 8.0→지금 8), 3번(평소 6.0→지금 6)"
                                                   " · 아직 멈춤 1개: 1번(10-31 06:00부터) — 사업장 전체 재가동은 아님"])
        # 아직 멈춘 배출구가 이번 목록에 없거나 값이 비었으면 그렇게 적는다
        stacks = next(x for x in doc["sites"] if x["name"] == "현대제철㈜")["stacks"]
        self.assertIn("1번(10-31 06:00부터, 이번 목록에 없음)",
                      w.restart_detail(["2"], stacks, {"2": ("running", 8.0)}, {"2", "3", "4"}))
        self.assertIn("1번(10-31 06:00부터, 이번 값 없음)",
                      w.restart_detail(["2"], stacks, {"1": ("unknown", 30.0), "2": ("running", 8.0)}, {"1", "2", "3", "4"}))

    def test_restart_below_half_of_usual_is_not_called_usual_level_12_20(self):
        # 12-20 12:20 운영: 세아제강 창원 '멈췄던 배출구 2개 중 1개 측정값이 평소 수준으로 돌아옴 — 1번(평소 41.0→지금 5.27)'
        # — 평소의 13%였다(10%만 넘으면 재가동으로 센다). 반이 안 되면 '평소의 10% 위'로, 몇 %인지 적는다
        doc = series(10, at=lambda i: {"dangjin": (30.0, 8.0, 6.0, 5.0) if i < 6 else (0.0, 0.0, 0.0, 5.0) if i < 9 else (0.0, 1.2, 6.0, 5.0)})
        up = [e for e in doc["events"] if e["kind"] == "사업장 재가동 신호" and e["site"] == "현대제철㈜"]
        self.assertEqual([e["text"] for e in up], ["현대제철㈜(충청남도): 멈췄던 배출구 3개 중 2개 측정값이 평소의 10% 위로 돌아옴 — 2번(평소 8.0→지금 1.2, 평소의 15%), 3번(평소 6.0→지금 6)"
                                                   " · 아직 멈춤 1개: 1번(10-31 06:00부터) — 사업장 전체 재가동은 아님"])
        # 짧은 멈춤 바로잡음 꼬리말도 같은 말로 옮긴다
        events = [{"id": "stk:down:x:(주)세아제강창원공장:2026-12-20", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-12-20T08:50:00+09:00",
                   "text": "㈜세아제강 창원공장: 평소 움직이던 배출구 2개 중 2개가 3번 연속 평소의 10% 아래 — 2번(평소 60.5→최근 0.02, 측정 2026-12-20 07:30, 멈춤 12-19 17:00부터), "
                           "1번(평소 41.0→최근 3.61, 측정 2026-12-20 07:30, 멈춤 12-20 02:30부터) · 정비·점검일 수 있음(회사 확인)"},
                  {"id": "stk:up:x:(주)세아제강창원공장:2026-12-20", "kind": "사업장 재가동 신호", "tier": "B", "detectedAt": "2026-12-20T12:20:00+09:00",
                   "text": "㈜세아제강 창원공장: 멈췄던 배출구 2개 중 2개 측정값이 평소의 10% 위로 돌아옴 — 1번(평소 41.0→지금 5.27, 평소의 13%), 2번(평소 60.5→지금 50) · 지금 멈춤이 이어지는 배출구 없음"}]
        w.retier_short_downs(events)
        self.assertEqual(events[0]["tier"], "C")
        self.assertIn("재가동 신호(멈췄던 배출구 2개 중 2개 평소의 10% 위)", events[0]["text"])

    def test_same_stop_seen_again_after_unreadable_runs_is_not_a_new_down_or_restart(self):
        # 11-16~11-21 운영: OCI 군산공장 17번(11-15부터)·3번(11-12부터)이 매일 오전 측정 쪽 상태 글자로 값이 없어 판단 안 함 →
        # '멈췄던 배출구 2개 중 2개 측정값이 평소 수준으로 돌아옴'(재가동) → 오후 다시 0 → '사업장 가동 중단 신호' B가 엿새 연속
        doc = None
        for i in range(24):
            t = T0 + dt.timedelta(hours=3 * i)
            rows = world(t, pohang2=(20.0, 15.0) if i < 6 or i >= 22 else (0.0, 0.0))
            if i in (12, 13, 18):  # 값 대신 '측정자료확인중'(측정 쪽 상태, 판단 안 함)
                for x in rows:
                    if x["fact_manage_nm"] == "현대제철㈜포항2공장":
                        x.update(tsp_mesure_value=None, sox_mesure_value=None, nox_mesure_value="측정자료확인중")
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
            site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜포항2공장")
            if i == 12:
                self.assertEqual(sorted(site["stopped"]), ["1", "2"])  # 값이 없어도 멈춤이 이어지는 동안은 멈춘 배출구로 둔다
        ev = [(e["kind"], e["detectedAt"][5:10]) for e in doc["events"] if e["site"] == "현대제철㈜포항2공장"]
        self.assertEqual(sorted(k for k, _ in ev if k == "사업장 가동 중단 신호"), ["사업장 가동 중단 신호"])  # 처음 한 번만
        self.assertEqual([k for k, _ in ev if k == "사업장 재가동 신호"], ["사업장 재가동 신호"])  # 실제로 값이 돌아온 마지막에만
        up = next(e for e in doc["events"] if e["kind"] == "사업장 재가동 신호")
        self.assertIn("멈췄던 배출구 2개 중 2개 측정값이 평소 수준으로 돌아옴", up["text"])
        self.assertGreaterEqual(up["detectedAt"], (T0 + dt.timedelta(hours=3 * 22)).isoformat(timespec="seconds"))

    def test_stored_repeats_of_the_same_site_stop_are_lowered_once(self):
        # 11-16~11-21 운영 저장분(문장 그대로): 11-17은 2번(11-16 14:00부터)이 새로 붙어 B로 두고, 11-18~21은 모두 앞서 알린 멈춤이라 C
        base = ("오씨아이 주식회사 군산공장: 평소 움직이던 배출구 2개 중 2개가 3번 연속 평소의 10% 아래 — 17번(평소 46.3→최근 0.0, 측정 2026-11-{d} 17:00, "
                "멈춤 11-15 11:00부터, 상태 '가동중지'(처음 본 측정 11-{d} 17:00)), 3번(평소 34.4→최근 0.0, 측정 2026-11-{d} 17:00, 멈춤 11-12 14:00부터, "
                "상태 '가동중지'(처음 본 측정 11-{d} 14:00)) · 설비 정지·정비·측정기 점검일 수 있음(회사 확인)")
        t17 = ("오씨아이 주식회사 군산공장: 평소 움직이던 배출구 2개 중 2개가 3번 연속 평소의 10% 아래 — 3번(평소 34.4→최근 0.0, 측정 2026-11-17 14:00, "
               "멈춤 11-12 14:00부터, 상태 '가동중지'(처음 본 측정 11-17 14:00)), 2번(평소 5.7→최근 0.0, 측정 2026-11-17 14:00, 멈춤 11-16 14:00부터, "
               "상태 '가동중지'(처음 본 측정 11-17 14:00), 최근 30일 앞선 멈춤 1번(11-15 11:00~11-16 11:00 24시간)) · 설비 정지·정비·측정기 점검일 수 있음(회사 확인)")
        texts = {"16": base.format(d="16"), "17": t17, "18": base.format(d="18"), "21": base.format(d="21")}
        ev = [{"id": f"stk:down:OCI:오씨아이주식회사군산공장:2026-11-{d}", "kind": "사업장 가동 중단 신호", "tier": "B",
               "detectedAt": f"2026-11-{d}T18:20:00+09:00", "text": t} for d, t in texts.items()]
        # 멈춤 시작 없이 적힌 배출구(방금 멈춤)가 섞이면 비교할 수 없어 그대로
        ev.append({"id": "stk:down:OCI:오씨아이주식회사군산공장:2026-11-22", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-11-22T18:20:00+09:00",
                   "text": base.format(d="22").replace(" ·", ", 20번(평소 9.0→최근 0.0, 측정 2026-11-22 17:00) ·", 1)})
        w.retier_repeat_downs(ev)
        w.retier_repeat_downs(ev)
        self.assertEqual([e["tier"] for e in ev], ["B", "B", "C", "C", "B"])
        self.assertEqual(ev[3]["text"].count("같은 멈춤을 먼저 알림"), 1)
        self.assertIn("— 11-16에 같은 멈춤을 먼저 알림(배출구 번호·멈춤 시작 같음) — 반복이라 C로 바로잡음", ev[2]["text"])
        # 일부만 반복이면 B 그대로 두고 무엇이 새것인지 적는다(11-22 KG스틸 당진 꼴)
        self.assertTrue(ev[1]["text"].endswith(" — 앞서 알린 멈춤 다시 적힘: 3번(11-16에 먼저 알림) · 새로 멈춘 배출구 2번"))
        self.assertTrue(ev[4]["text"].endswith(" — 앞서 알린 멈춤 다시 적힘: 17번·3번(11-16에 먼저 알림) · 새로 멈춘 배출구 20번"))
        # 배출구마다 먼저 알린 날이 다르면 따로(11-22 KG스틸 당진: 8번 11-18·6번 11-21)
        kg = ("케이지스틸(주) 당진공장: 평소 움직이던 배출구 5개 중 3개가 3번 연속 평소의 10% 아래 — 8번(평소 60.5→최근 0.0, 측정 2026-11-{d} 23:00, 멈춤 11-15 20:00부터, "
              "상태 '가동중지'){six}{thirteen} · 설비 정지")
        six = ", 6번(평소 29.8→최근 0.0, 측정 2026-11-21 23:00, 멈춤 11-19 23:00부터, 상태 '가동중지')"
        thirteen = ", 13번(평소 24.0→최근 0.0, 측정 2026-11-21 23:00, 멈춤 11-21 14:00부터, 상태 '가동중지')"
        kev = [{"id": "stk:down:KG스틸:케이지스틸(주)당진공장:2026-11-18", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-11-18T15:20:00+09:00", "text": kg.format(d="18", six="", thirteen="")},
               {"id": "stk:down:KG스틸:케이지스틸(주)당진공장:2026-11-21", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-11-21T00:20:00+09:00", "text": kg.format(d="20", six=six, thirteen="")},
               {"id": "stk:down:KG스틸:케이지스틸(주)당진공장:2026-11-22", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-11-22T00:20:00+09:00", "text": kg.format(d="21", six=six, thirteen=thirteen)}]
        w.retier_repeat_downs(kev)
        self.assertTrue(kev[2]["text"].endswith(" — 앞서 알린 멈춤 다시 적힘: 8번(11-18)·6번(11-21)에 먼저 알림 · 새로 멈춘 배출구 13번"), kev[2]["text"])
        # 예전 꼴로 저장된 표시는 고쳐 적는다(한 번만)
        old_tail = " — 앞서 알린 멈춤 다시 적힘: 8번·6번(11-18에 먼저 알림) · 새로 멈춘 배출구 13번"
        kev2 = [dict(x) for x in kev[:2]] + [dict(kev[2], text=kg.format(d="21", six=six, thirteen=thirteen) + old_tail)]
        w.retier_repeat_downs(kev2)
        w.retier_repeat_downs(kev2)
        self.assertTrue(kev2[2]["text"].endswith("8번(11-18)·6번(11-21)에 먼저 알림 · 새로 멈춘 배출구 13번"))
        self.assertEqual(kev2[2]["text"].count("앞서 알린 멈춤 다시 적힘"), 1)
        self.assertEqual(ev[4]["text"].count("앞서 알린 멈춤 다시 적힘"), 1)

    def test_a_site_stop_that_restarts_within_a_day_is_lowered(self):
        # 11-22 운영(문장 그대로): 세아창원특수강 00:20 B → 03:20 재가동 신호. 5번은 '기기점검'(측정기 쪽)이라 길이를 세지 않는다
        sea = ("㈜세아창원특수강: 평소 움직이던 배출구 6개 중 3개가 3번 연속 평소의 10% 아래 — 194번(평소 60.9→최근 0.0, 측정 2026-11-21 23:00, 멈춤 11-21 17:00부터, "
               "상태 '가동중지'(처음 본 측정 11-21 23:00), 최근 30일 앞선 멈춤 5번(11-15 02:00~14:00 12시간 · 11-15 23:00~11-16 23:00 24시간 · 11-20 19:30~11-21 08:00 12시간 등)), "
               "191번(평소 28.7→최근 0.0, 측정 2026-11-21 23:00, 멈춤 11-20 10:00부터, 상태 '가동중지'(처음 본 측정 11-21 23:00), 최근 30일 앞선 멈춤 3번(11-01 08:00~11-05 08:00 96시간 · "
               "11-08 23:00~11-14 17:00 138시간 · 11-19 23:00~11-20 08:00 9시간)), 5번(평소 1.4→최근 0.17, 측정 2026-11-21 23:00, 멈춤 11-17 23:00부터, 상태 '기기점검'(처음 본 측정 "
               "11-21 23:00), 최근 30일 앞선 멈춤 2번(11-07 05:00~11-09 08:00 51시간 · 11-14 11:00~11-15 11:00 24시간)) · 설비 정지·정비·측정기 점검일 수 있음(회사 확인)")
        sid = "세아:(주)세아창원특수강"
        down = {"id": f"stk:down:{sid}:2026-11-22", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-11-22T00:20:00+09:00", "text": sea}
        up = {"id": f"stk:up:{sid}:2026-11-22", "kind": "사업장 재가동 신호", "tier": "C", "detectedAt": "2026-11-22T03:20:00+09:00",
              "text": "㈜세아창원특수강: 멈췄던 배출구 3개 중 2개 측정값이 평소 수준으로 돌아옴"}
        ev = [up, down]
        w.retier_short_downs(ev)
        w.retier_short_downs(ev)
        self.assertEqual(down["tier"], "C")
        self.assertTrue(down["text"].endswith(" — 11-22 03:20 재가동 신호(멈췄던 배출구 3개 중 2개 평소 수준) — 알린 뒤 3시간 · 멈춘 배출구 모두 사흘 안쪽(가장 긴 41시간) 짧은 멈춤이라 C로 바로잡음"))
        self.assertEqual(down["text"].count("짧은 멈춤"), 1)
        # 사흘 넘게 멈췄던 배출구가 있으면(KG스틸 당진 8번 11-15부터 꼴) 긴 멈춤이 끝난 것 — B 그대로
        kg = ("케이지스틸(주) 당진공장: 평소 움직이던 배출구 5개 중 3개가 3번 연속 평소의 10% 아래 — 8번(평소 60.5→최근 0.0, 측정 2026-11-21 23:00, 멈춤 11-15 20:00부터, "
              "상태 '가동중지'(처음 본 측정 11-21 23:00)), 13번(평소 24.0→최근 0.0, 측정 2026-11-21 23:00, 멈춤 11-21 14:00부터, 상태 '가동중지'(처음 본 측정 11-21 23:00)) · 설비 정지")
        k_down = {"id": "stk:down:KG스틸:케이지스틸(주)당진공장:2026-11-22", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-11-22T00:20:00+09:00", "text": kg}
        k_up = {"id": "stk:up:KG스틸:케이지스틸(주)당진공장:2026-11-22", "kind": "사업장 재가동 신호", "tier": "C", "detectedAt": "2026-11-22T09:20:00+09:00",
                "text": "케이지스틸(주) 당진공장: 멈췄던 배출구 3개 중 2개 측정값이 평소 수준으로 돌아옴"}
        # 하루 넘게 지나서 난 재가동, 다른 사업장의 재가동도 그대로
        late_down = dict(down, tier="B", id=f"stk:down:{sid}:2026-11-19", detectedAt="2026-11-19T00:20:00+09:00", text=sea.replace("11-21 17:00부터", "11-18 17:00부터"))
        late_up = dict(up, id=f"stk:up:{sid}:2026-11-20", detectedAt="2026-11-20T03:20:00+09:00")
        other = {"id": "stk:down:세아:(주)세아베스틸:2026-11-22", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-11-22T00:20:00+09:00",
                 "text": sea.replace("㈜세아창원특수강", "㈜세아베스틸")}
        ev2 = [k_down, k_up, late_down, late_up, other, dict(up)]
        w.retier_short_downs(ev2)
        self.assertEqual([k_down["tier"], late_down["tier"], other["tier"]], ["B", "B", "B"])
        # 재가동 신호가 돌아온 배출구를 적었으면(11-23부터) 중단 신호의 멈춘 배출구(측정기 쪽 상태 5번 빼고)가 모두 돌아왔을 때만 짧은 멈춤
        for came, tier in (("194번(평소 60.9→지금 55), 191번(평소 28.7→지금 30) · 지금 멈춤이 이어지는 배출구 없음", "C"),
                           ("77번(평소 12.0→지금 11), 78번(평소 9.0→지금 9) · 아직 멈춤 1개: 194번(11-21 17:00부터) — 사업장 전체 재가동은 아님", "B")):
            d = dict(down, tier="B", text=sea)
            u = dict(up, text=f"㈜세아창원특수강: 멈췄던 배출구 3개 중 2개 측정값이 평소 수준으로 돌아옴 — {came}")
            w.retier_short_downs([d, u])
            self.assertEqual(d["tier"], tier, came)

    def test_one_big_stack_is_B_small_or_near_zero_stack_is_nothing(self):
        # 당진: 큰 배출구(30) 하나가 멈춤 → B(큰 배출구), 0.1인 배출구는 원래 거의 0이라 판단 안 함
        doc = series(10, at=lambda i: {"dangjin": (0.0, 8.0, 0.0)} if i >= 6 else {})
        ev = [e for e in doc["events"] if e["site"] == "현대제철㈜"]
        self.assertEqual([(e["kind"], e["tier"]) for e in ev], [("배출구 멈춤 신호", "B")])
        self.assertIn("1번(평소 30.0", ev[0]["text"])

    def test_two_small_stacks_of_a_big_steelworks_are_not_B(self):
        # 10-31 09:17 운영: 포스코 광양 평소 움직이던 137개 중 2개(평소 41.0·18.2) 멈춤이 B — 일상 정비 수준
        big = tuple([60.0, 55.0, 50.0] + [20.0] * 57)  # 60개, 상위 3개는 50 이상

        def at(i):
            return {"pohang2": big if i < 6 else (big[:10] + (0.0, 0.0) + big[12:])}  # 11·12번(평소 20) 두 개 멈춤
        doc = series(10, at=at)
        ev = [e for e in doc["events"] if e["site"] == "현대제철㈜포항2공장"]
        self.assertEqual(ev, [])  # 60개 중 2개(5%=3개 미만), 상위 3 아님, 평소 값 합 40/1305(10% 미만) → 이벤트 없음
        site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜포항2공장")
        self.assertEqual(site["stopped"], ["11", "12"])  # 화면 목록에는 보인다

        # 예전 규칙으로 저장된 B(2개 멈춤)는 다음 실행에 C로
        doc["events"] = [{"id": "stk:stop:현대제철:현대제철(주)포항2공장:2026-10-31", "kind": "배출구 멈춤 신호", "tier": "B", "company": "현대제철",
                          "site": "현대제철㈜포항2공장", "detectedAt": "2026-10-31T09:17:00+09:00",
                          "text": "현대제철㈜포항2공장: 배출구 2개가 … — 11번(평소 20.0→최근 0.0, 측정 x), 12번(평소 20.0→최근 0.0, 측정 x) · 정비·점검일 수 있음(회사 확인)"}] + doc["events"]
        t = T0 + dt.timedelta(hours=30)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t, pohang2=big[:10] + (0.0, 0.0) + big[12:])), sleep=lambda s: None)
        old = next(e for e in doc["events"] if e["id"] == "stk:stop:현대제철:현대제철(주)포항2공장:2026-10-31")
        self.assertEqual(old["tier"], "C")
        self.assertIn("평소 움직이던 60개 중 2개라 일상 정비 수준일 수 있어 C로 바로잡음", old["text"])

        def at3(i):
            return {"pohang2": big if i < 6 else ((0.0,) + big[1:])}  # 가장 큰 배출구 하나 → B
        ev = [e for e in series(10, at=at3)["events"] if e["site"] == "현대제철㈜포항2공장"]
        self.assertEqual([(e["kind"], e["tier"]) for e in ev], [("배출구 멈춤 신호", "B")])

    def test_a_repeat_stop_names_the_earlier_stop_of_the_same_stack(self):
        # 당진 큰 배출구(30)가 10-31 06:00~15:00 멈췄다 돌아온 뒤 11-01에 다시 멈춤 → 두 번째 알림에 앞선 멈춤(시작~끝, 시간)
        def at(i):
            return {"dangjin": (0.0, 8.0, 0.1)} if 6 <= i <= 8 or i >= 15 else {}
        doc = series(18, at=at)
        st = next(x for x in doc["sites"] if x["name"] == "현대제철㈜")["stacks"]["1"]
        self.assertEqual(st["stopLog"], [["2026-10-31 06:00", "2026-10-31 15:00"]])
        ev = sorted((e for e in doc["events"] if e["kind"] == "배출구 멈춤 신호" and e["site"] == "현대제철㈜"), key=lambda e: e["detectedAt"])
        self.assertEqual(len(ev), 2)
        self.assertNotIn("앞선 멈춤", ev[0]["text"])
        self.assertIn("1번(평소 30.0→최근 0.0, 측정 2026-11-01 15:00, 멈춤 11-01 09:00부터, 최근 30일 앞선 멈춤 1번(10-31 06:00~15:00 9시간))", ev[1]["text"])
        # 기록은 STOP_LOG_KEEP번까지, 같은 멈춤을 두 번 적지 않는다
        st2 = {"stoppedSince": "2026-11-01 09:00", "stopLog": [["2026-10-0%d 00:00" % d, "2026-10-0%d 03:00" % d] for d in range(1, 9)]}
        now = dt.datetime(2026, 11, 2, 12, 0, tzinfo=KST)
        self.assertTrue(w.log_stop_end(st2, "2026-11-01 18:00", now))
        self.assertEqual(len(st2["stopLog"]), w.STOP_LOG_KEEP)
        self.assertEqual(st2["stopLog"][-1], ["2026-11-01 09:00", "2026-11-01 18:00"])
        w.log_stop_end(st2, "2026-11-01 21:00", now)
        self.assertEqual(st2["stopLog"][-1], ["2026-11-01 09:00", "2026-11-01 18:00"])
        self.assertFalse(w.log_stop_end({}, "2026-11-01 18:00", now))
        # 30일 안(10-04~10-08 다섯 번 + 11-01)만, 최근 3번만 적고 '등'
        self.assertEqual(w.stop_history(st2, now), ", 최근 30일 앞선 멈춤 6번(10-07 00:00~03:00 3시간 · 10-08 00:00~03:00 3시간 · 11-01 09:00~18:00 9시간 등)")
        self.assertEqual(w.stop_history({"stopLog": [["2026-09-01 00:00", "2026-09-02 00:00"]]}, now), "")  # 30일 넘은 것은 안 적음

    def test_stop_B_judged_by_the_site_size_rule_is_not_lowered_later(self):
        # 11-03 13:47 운영: 11:45에 '평소 움직이던 5개 중 1개'(큰 배출구)로 B였던 현대제철 포항1공장 7번이, 다른 배출구가 목록에서 빠져
        # 평소 움직이던 수가 1개로 줄자 '1개 중 1개라 일상 정비 수준'으로 C가 됐다 — 규칙 뒤 이벤트는 다시 보지 않고, 그렇게 내린 것은 되돌린다.
        big = (24.2, 8.0, 0.1)
        doc = series(10, at=lambda i: {"dangjin": big if i < 6 else (0.0, 8.0, 0.1)})
        ev = next(e for e in doc["events"] if e["kind"] == "배출구 멈춤 신호" and e["site"] == "현대제철㈜")
        self.assertEqual(ev["tier"], "B")
        t = T0 + dt.timedelta(hours=31)
        only = [x for x in world(t, dangjin=(0.0, 8.0, 0.1)) if not (x["fact_manage_nm"] == "현대제철㈜" and x["stack_code"] == "1")]  # 멈춘 배출구가 목록에서 빠짐
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(only), sleep=lambda s: None)
        self.assertEqual(next(e for e in doc["events"] if e["id"] == ev["id"])["tier"], "B")
        # 그렇게 내려 저장된 것은 되돌린다(설명도 지움)
        stored = dict(ev, tier="C", text=ev["text"] + " — 평소 움직이던 1개 중 1개라 일상 정비 수준일 수 있어 C로 바로잡음(사업장 크기 기준: 5%·상위 3·평소 값 10%)")
        self.assertEqual(w.restore_size_retier([stored]), 1)
        self.assertEqual((stored["tier"], stored["text"]), ("B", ev["text"]))
        old = {"kind": "배출구 멈춤 신호", "tier": "C", "detectedAt": "2026-10-31T09:17:00+09:00",
               "text": "x — 평소 움직이던 137개 중 2개라 일상 정비 수준일 수 있어 C로 바로잡음(사업장 크기 기준: 5%·상위 3·평소 값 10%)"}
        self.assertEqual(w.restore_size_retier([old]), 0)   # 규칙 전 이벤트는 그대로 C

    def test_site_note_from_config_is_kept_and_added_to_stop_alerts(self):
        # 11-03: SK이노베이션 전남 사업장 배출구 4개 '가동중지' — 공장등록에 같은 회사 광양 '화력 발전업'이 있어 급전 지시 정지일 수 있다는 메모
        sk = next(c for c in CFG["companies"] if c["company"] == "SK이노베이션")
        self.assertTrue(sk.get("siteNotes"))
        cfg = {"companies": [sk]}
        doc = None
        for i in range(10):
            t = T0 + dt.timedelta(hours=3 * i)
            rows = [row("에스케이이노베이션 주식회사", "전라남도", str(c), t, 0.0 if i >= 6 else 20.0) for c in (1, 2, 3, 4)]
            doc = w.run(cfg, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        site = next(x for x in doc["sites"] if x["area"] == "전라남도")
        self.assertIn("화력 발전업", site["note"])
        down = [e for e in doc["events"] if e["kind"] == "사업장 가동 중단 신호"]
        self.assertTrue(down)
        self.assertTrue(all("급전 지시" in e["text"] for e in down))
        # 시도가 다르면 메모를 붙이지 않는다
        self.assertIsNone(w.site_note(sk, "에스케이이노베이션 주식회사", "울산광역시"))
        self.assertIsNone(w.site_note(sk, "에스케이이노베이션 주식회사 울산공장", "전라남도"))

    def test_long_stop_of_small_stacks_is_B_once_and_clears_on_restart(self):
        # 11-02: 경향 [단독] '포스코 광양 2고로 전면 개수'(10-30) — 광양 129·135번이 10-31부터 멈췄지만 137개 중 2개라 C로만 남았다.
        # 일상 정비보다 긴 멈춤(사흘 넘게)은 사업장 크기와 상관없이 B 한 번.
        big = tuple([60.0, 55.0, 50.0] + [20.0] * 57)
        off = big[:10] + (0.0, 0.0) + big[12:]

        def at(i):
            return {"pohang2": big if i < 6 else off}
        longs = lambda d: [e for e in d["events"] if e["kind"] == "배출구 오래 멈춤"]
        doc = series(30, at=at)  # 멈춘 첫 관측(6번째 실행, T0+18h)부터 마지막 실행까지 71시간 남짓
        self.assertEqual(longs(doc), [])
        site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜포항2공장")
        self.assertEqual(site["stacks"]["11"]["stoppedSince"], (T0 + dt.timedelta(hours=18)).strftime("%Y-%m-%d %H:%M"))
        doc = series(42, at=at)  # 72시간을 넘긴 뒤 계속 멈춰 있어도(관측 4일치가 밀려나도) 한 번만
        ev = longs(doc)
        self.assertEqual([(e["tier"], e["site"]) for e in ev], [("B", "현대제철㈜포항2공장")])
        self.assertIn("배출구 2개가 사흘 넘게 평소의 10% 아래", ev[0]["text"])
        self.assertIn("11번(평소 20.0→최근 0.0, 10-31 06:00부터 72시간)", ev[0]["text"])
        self.assertEqual(dt.datetime.fromisoformat(ev[0]["detectedAt"]), T0 + dt.timedelta(hours=90, minutes=20))
        # 다시 움직이면 멈춤 시작이 지워지고, 다시 멈추면 새로 센다
        t = T0 + dt.timedelta(hours=3 * 42)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t, pohang2=big)), sleep=lambda s: None)
        site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜포항2공장")
        self.assertNotIn("stoppedSince", site["stacks"]["11"])
        self.assertNotIn("longStopFor", site["stacks"]["11"])

    def test_a_long_site_stop_stays_stopped_and_is_not_a_false_restart(self):
        # 관측은 4일치만 쌓인다 — 멈춤이 이틀쯤 이어지면 낮은 값이 평소 값(중앙값)을 끌어내려 '판단 안 함'이 되고,
        # 멈춤 목록이 줄어 '재가동 신호'가 거짓으로 떴다. 멈추기 전 평소 값을 붙들어 둔다.
        doc = series(40, at=lambda i: {"pohang2": (0.1, 0.0)} if i >= 6 else {})
        site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜포항2공장")
        self.assertEqual(site["stopped"], ["1", "2"])
        self.assertEqual(site["stacks"]["1"]["usual"], 20.0)
        kinds = [e["kind"] for e in doc["events"] if e["site"] == "현대제철㈜포항2공장"]
        self.assertEqual(sorted(kinds), ["배출구 오래 멈춤", "사업장 가동 중단 신호"])

    def test_startup_values_after_a_long_stop_do_not_become_the_usual_value_12_19(self):
        # 12-19 00:21 운영: OCI 군산공장 3번이 771시간 멈춘 뒤(값 없음) 다시 켜며 475~825를 보내자 평소 값이 475.8로 잡혀,
        # 멈추기 전 평소(34.4)의 28%인 9.72를 멈춤으로 보고 '사업장 가동 중단 신호'를 냈다.
        def at(i):
            if i < 6:
                return {}
            if i < 31:
                return {"pohang2": (0.0, 15.0)}     # 75시간 0 — 오래 멈춤
            if i < 50:
                return {"pohang2": (None, 15.0)}    # 그 뒤 값 없음(측정 자료 없음)
            if i < 58:
                return {"pohang2": (400.0, 15.0)}   # 다시 켠 직후 높은 값
            return {"pohang2": (5.0, 15.0)}         # 멈추기 전 평소(20)의 25% — 멈춤 아님
        doc = series(61, at=at)
        site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜포항2공장")
        self.assertEqual(site["stacks"]["1"]["restartBase"][0], 20.0)
        self.assertNotIn("1", site["stopped"])
        late = T0 + dt.timedelta(hours=3 * 50)
        self.assertEqual([e["kind"] for e in doc["events"] if e["site"] == "현대제철㈜포항2공장"
                          and dt.datetime.fromisoformat(e["detectedAt"]) > late and ("멈춤" in e["kind"] or "중단" in e["kind"])], [])
        # 정말 멈추면(0) 여전히 멈춤
        t = T0 + dt.timedelta(hours=3 * 61)
        for k in range(3):
            tk = t + dt.timedelta(hours=3 * k)
            doc = w.run(CFG_SMALL, now=tk + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(world(tk, pohang2=(0.0, 15.0))),
                        sleep=lambda s: None)
        site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜포항2공장")
        self.assertIn("1", site["stopped"])
        self.assertEqual(site["stacks"]["1"]["usual"], 20.0)

    def test_new_stop_does_not_start_before_the_last_logged_stop_ended_12_19(self):
        # 12-19 운영: 여수 용성1단지 52번 '멈춤 11-23 05:00부터'인데 앞선 멈춤 기록은 11-23 23:00~11-26 02:00 — 새 멈춤 시작이
        # 앞선 멈춤의 끝보다 앞일 수 없다
        t = T0
        st = {"obs": [[(t + dt.timedelta(hours=3 * i)).strftime("%Y-%m-%d %H:%M"), 0.0] for i in range(32)]}
        st["lastDt"] = st["obs"][-1][0]
        self.assertEqual(w.stopped_since(st, 41.0), t)   # 기록이 없으면 예전처럼 창 맨 앞까지
        end = t + dt.timedelta(hours=3 * 20)
        st["stopLog"] = [[(t + dt.timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"), end.strftime("%Y-%m-%d %H:%M")]]
        self.assertEqual(w.stopped_since(st, 41.0), end + dt.timedelta(hours=3))
        # 앞선 멈춤이 관측 창보다 먼저 끝났으면 영향 없음
        st["stopLog"] = [[(t - dt.timedelta(days=9)).strftime("%Y-%m-%d %H:%M"), (t - dt.timedelta(days=8)).strftime("%Y-%m-%d %H:%M")]]
        self.assertEqual(w.stopped_since(st, 41.0), t)

    def test_a_stored_stop_start_before_the_last_logged_stop_end_is_moved_12_22(self):
        # 12-22 운영: #2156 전에 저장된 52번 '멈춤 11-23 05:00부터'가 앞선 멈춤 11-23 23:00~11-26 02:00과 함께 남았다
        st = {"stoppedSince": "2026-11-23 05:00", "longStopFor": "2026-11-23 05:00", "stopLog": [["2026-11-23 23:00", "2026-11-26 02:00"]]}
        self.assertTrue(w.clamp_stop_start(st))
        self.assertEqual((st["stoppedSince"], st["longStopFor"]), ("2026-11-26 02:00", "2026-11-26 02:00"))   # 오래 멈춤 B는 다시 안 냄
        self.assertFalse(w.clamp_stop_start(st))
        ok = {"stoppedSince": "2026-11-27 08:00", "stopLog": [["2026-11-23 23:00", "2026-11-26 02:00"]]}
        self.assertFalse(w.clamp_stop_start(ok))   # 끝 뒤에 시작한 멈춤은 그대로
        self.assertFalse(w.clamp_stop_start({"stoppedSince": "2026-11-23 05:00"}))   # 기록 없으면 그대로
        # 다시 움직일 때 남는 기록도 차례가 맞다
        w.log_stop_end(st, "2026-12-23 08:00", T0 + dt.timedelta(days=60))
        self.assertEqual(st["stopLog"][-1], ["2026-11-26 02:00", "2026-12-23 08:00"])

    def test_a_stack_stopped_before_the_usual_value_was_kept_is_recovered(self):
        # 11-02 11:07 운영: 포스코 광양 129·135번(10-31부터 0)이 멈춤 목록에서 빠졌다 — 평소 값을 붙들기 전에 멈춘 배출구
        t = T0
        st = {"obs": [[(t + dt.timedelta(hours=3 * i)).strftime("%Y-%m-%d %H:%M"), 41.0 if i < 12 else 0.0] for i in range(32)]}
        st["lastDt"] = st["obs"][-1][0]
        self.assertEqual(w.baseline(st["obs"]), 0.0)  # 예전 판단: 원래 거의 0 → 판단 안 함
        self.assertEqual(w.stack_state(st, t + dt.timedelta(hours=94)), ("stopped", 41.0))
        self.assertEqual(w.stopped_since(st, 41.0), t + dt.timedelta(hours=36))
        # 간헐 가동 배출구(대부분 0, 가끔 값)는 여전히 판단 안 함
        st2 = {"obs": [[o[0], 5.0 if i % 8 == 0 else 0.0] for i, o in enumerate(st["obs"])], "lastDt": st["lastDt"]}
        self.assertEqual(w.stack_state(st2, t + dt.timedelta(hours=94))[0], "unknown")

    def test_long_stop_of_a_weekday_plant_counts_working_hours(self):
        since = dt.datetime(2026, 10, 30, 9, 0, tzinfo=KST)  # 금 09:00
        mon = dt.datetime(2026, 11, 2, 16, 0, tzinfo=KST)
        self.assertLess(w.working_hours_between(since, mon, w.working), w.LONG_STOP_HOURS)  # 금 15시간 + 월 9시간
        self.assertGreaterEqual((mon - since).total_seconds() / 3600, w.LONG_STOP_HOURS)  # 달력으로는 79시간

    def test_stale_measurement_counts_as_stopped(self):
        doc = series(8)
        # 영풍 석포 배출구의 측정 시각이 13시간째 그대로 → 멈춤(사업장 전체 1개라 A는 아님: 배출구 2개 이상일 때만)
        t = T0 + dt.timedelta(hours=3 * 8 + 13)
        frozen = [x for x in world(t) if x["fact_manage_nm"] != "㈜영풍석포제련소"] + [row("㈜영풍석포제련소", "경상북도", "3", T0 + dt.timedelta(hours=21), 12.0)]
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(frozen), sleep=lambda s: None)
        site = next(s for s in doc["sites"] if s["name"] == "㈜영풍석포제련소")
        self.assertEqual(site["stopped"], ["3"])
        ev = [e for e in doc["events"] if e["site"] == "㈜영풍석포제련소"]
        self.assertEqual([(e["kind"], e["tier"]) for e in ev], [("배출구 멈춤 신호", "B")])  # 사업장에서 가장 큰 배출구

    def test_new_stack_and_missing_stack(self):
        doc = aged(series(7), 15)  # 사업장을 14일 넘게(7번 넘게) 지켜본 뒤라야 새 번호를 새 설비 신호(A)로 본다
        t = T0 + dt.timedelta(hours=21)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t, new_stack=True)), sleep=lambda s: None)
        new = [e for e in doc["events"] if e["kind"] == "새 배출구"]
        self.assertEqual([(e["tier"], e["site"]) for e in new], [("A", "현대제철㈜")])
        self.assertIn("새 배출구 99번", new[0]["text"])
        self.assertIn("이 사업장을 16일·7번 지켜보는 동안 없던 번호) — 새 설비 가동 또는 오래 쉬던 설비 재가동 가능성", new[0]["text"])
        for k in range(2):  # 포항2공장 2번 배출구가 두 번 연속 빠짐 → B 한 번
            t = T0 + dt.timedelta(hours=24 + 3 * k)
            rows = [x for x in world(t, new_stack=True) if not (x["fact_manage_nm"] == "현대제철㈜포항2공장" and x["stack_code"] == "2")]
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        gone = [e for e in doc["events"] if e["kind"] == "배출구 목록에서 빠짐"]
        self.assertEqual(len(gone), 1)
        self.assertIn("포항2공장 배출구 2번", gone[0]["text"])

    def test_new_number_tier_follows_how_long_the_site_was_watched(self):
        # 10-31 운영: 영풍 석포 5·6번이 감시 하루(7번째 실행) 만에 A '새 설비 가동 가능성'으로 떴다 — 쉬던 설비가 다시 측정된 것일 수 있다
        def one(days):
            doc = aged(series(7), days)
            t = T0 + dt.timedelta(hours=21)
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t, new_stack=True)), sleep=lambda s: None)
            return [(e["kind"], e["tier"], e["text"]) for e in doc["events"] if e["detectedAt"] == doc["generatedAt"]]
        got = one(0)
        self.assertEqual([(k, t) for k, t, _ in got], [("배출구 목록 보강", "C")])
        self.assertIn("이 사업장을 0.9일·7번만 봐서 간헐 가동·측정 자료 지연일 수 있어 새 설비로 보지 않음", got[0][2])
        got = one(8)
        self.assertEqual([(k, t) for k, t, _ in got], [("새 배출구", "B")])
        self.assertIn("간헐 가동 설비가 다시 측정된 것일 수 있음(새 설비 여부 미확인)", got[0][2])

    def test_stored_early_new_stack_A_is_lowered(self):
        doc = series(7)
        at = (T0 + dt.timedelta(hours=18, minutes=20)).isoformat(timespec="seconds")
        doc["events"] = [{"id": "stk:newstack:영풍:㈜영풍석포제련소:5", "kind": "새 배출구", "tier": "A", "company": "영풍", "site": "㈜영풍석포제련소",
                          "detectedAt": at, "text": "㈜영풍석포제련소 굴뚝 자동측정에 새 배출구 5번이 생김"}] + doc["events"]
        t = T0 + dt.timedelta(hours=21)
        out = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t)), sleep=lambda s: None)
        e = next(e for e in out["events"] if e["id"] == "stk:newstack:영풍:㈜영풍석포제련소:5")
        self.assertEqual(e["tier"], "C")
        self.assertIn("이 사업장을 0.8일만 지켜본 때라 간헐 가동·측정 자료 지연일 수 있어 C로 바로잡음", e["text"])
        again = w.run(CFG_SMALL, now=t + dt.timedelta(hours=3), previous=out, key="k", get=Api(world(t)), sleep=lambda s: None)
        e2 = next(x for x in again["events"] if x["id"] == "stk:newstack:영풍:㈜영풍석포제련소:5")
        self.assertEqual(e2["text"].count("바로잡음"), 1)  # 한 번만 붙인다
        site = {"id": "stk:newsite:한화솔루션:x", "kind": "새 사업장(굴뚝 측정)", "tier": "A", "company": "한화솔루션", "site": "x", "detectedAt": at, "text": "x"}
        w.retier_new([site], {}, T0.isoformat())
        self.assertEqual(site["tier"], "C")

    def test_weekday_plant_weekend_is_not_a_stop(self):
        # 10-31(토) 09:09 운영: 현대차 울산 배출구 7개·기아 화성 2개 '멈춤', 기아 광주2공장 '목록에서 빠짐'이 B로 뜸 — 주말 휴무
        cfg = {"companies": [c for c in CFG["companies"] if c["company"] == "기아"]}
        self.assertEqual(cfg["companies"][0].get("schedule"), "weekday")
        start = dt.datetime(2026, 10, 29, 7, 0, tzinfo=KST)  # 목요일

        def kia(t, monday_off=False, gwangju=True):
            on = w.working(t) and not (monday_off and t.date() >= dt.date(2026, 11, 2))
            rows = [row("기아㈜화성공장", "경기도", str(c), t, 20.0 if on else 0.0) for c in (1, 2, 3)]
            if gwangju and (w.working(t) or t.weekday() < 5):
                rows.append(row("기아㈜ 광주2공장", "광주광역시", "1", t, 15.0 if on else 0.0))
            return rows

        def week(monday_off=False):
            doc, events = None, []
            for i in range(0, 36):  # 목 07:00 ~ 월 16:00(3시간 간격)
                t = start + dt.timedelta(hours=3 * i)
                doc = w.run(cfg, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(kia(t, monday_off)), sleep=lambda s: None)
            return doc
        doc = week()
        bad = [(e["kind"], e["tier"], e["detectedAt"]) for e in doc["events"] if e["kind"] in w.OFFHOUR_KINDS]
        self.assertEqual(bad, [])  # 주말·밤에 멈추고 평일 아침에 돌아오면 신호 없음(광주2공장이 주말에 목록에서 빠져도)
        doc = week(monday_off=True)
        down = [e for e in doc["events"] if e["kind"] in ("사업장 가동 중단 신호", "배출구 멈춤 신호") and "화성" in e["site"]]
        self.assertEqual([(e["kind"], e["tier"]) for e in down], [("사업장 가동 중단 신호", "A")])
        at = dt.datetime.fromisoformat(down[0]["detectedAt"])
        self.assertEqual((at.date().isoformat(), at.hour >= 7), ("2026-11-02", True))  # 월요일 일하는 시간 관측 3번 뒤

    def test_offhour_stored_stops_of_weekday_plants_are_lowered(self):
        sat = "2026-10-31T09:09:00+09:00"
        ev = [{"id": "stk:stop:현대차:x:2026-10-31", "kind": "배출구 멈춤 신호", "tier": "B", "company": "현대차", "site": "현대자동차㈜ 울산공장", "detectedAt": sat, "text": "멈춤"},
              {"id": "stk:sitegone:기아:y", "kind": "사업장 목록에서 빠짐(굴뚝 측정)", "tier": "B", "company": "기아", "site": "기아㈜ 광주2공장", "detectedAt": sat, "text": "빠짐"},
              {"id": "stk:stop:포스코:z:2026-10-31", "kind": "배출구 멈춤 신호", "tier": "B", "company": "포스코", "site": "포항", "detectedAt": sat, "text": "멈춤"},
              {"id": "stk:stop:기아:w:2026-11-02", "kind": "배출구 멈춤 신호", "tier": "B", "company": "기아", "site": "화성", "detectedAt": "2026-11-02T10:20:00+09:00", "text": "멈춤"}]
        w.retier_offhours(ev, {"현대차", "기아"})
        self.assertEqual([e["tier"] for e in ev], ["C", "C", "B", "B"])  # 연속 가동(포스코)·평일 낮은 그대로
        self.assertIn("주말·휴일·밤에 잡힌 것이라 휴무일 수 있어 C로 바로잡음", ev[0]["text"])
        self.assertFalse(w.working(dt.datetime(2026, 12, 25, 10, 0, tzinfo=KST)))  # 공휴일 목록
        self.assertFalse(w.working(dt.datetime(2026, 11, 2, 6, 30, tzinfo=KST)))   # 월요일 새벽
        self.assertTrue(w.working(dt.datetime(2026, 11, 2, 7, 30, tzinfo=KST)))

    def test_new_numbers_early_or_in_bulk_are_list_fill_C_not_new_plant(self):
        # 10-30 13:36 운영: 첫 실행 기준선 때 고려아연 온산 배출구가 7개만 보였다가 다음 실행에 24개가 더 보여 모두 A로 뜸
        doc = series(2)
        t = T0 + dt.timedelta(hours=6)
        extra = [row("현대제철㈜", "충청남도", str(100 + i), t, 5.0) for i in range(5)]
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t, extra=extra)), sleep=lambda s: None)
        got = [(e["kind"], e["tier"]) for e in doc["events"] if e["detectedAt"] == doc["generatedAt"]]
        self.assertEqual(got, [("배출구 목록 보강", "C")])
        self.assertIn("배출구 5개가 새로 보임(100, 101, 102, 103, 104) — 한꺼번에 여러 개라", doc["events"][0]["text"])
        # 성숙한 사업장이라도 한 번에 3개 이상이면 목록 보강
        doc = series(8)
        t = T0 + dt.timedelta(hours=24)
        extra = [row("현대제철㈜", "충청남도", str(200 + i), t, 5.0) for i in range(3)]
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t, extra=extra)), sleep=lambda s: None)
        self.assertEqual([(e["kind"], e["tier"]) for e in doc["events"] if e["detectedAt"] == doc["generatedAt"]], [("배출구 목록 보강", "C")])

    def test_site_gone_needs_maturity_and_reappearance_settles_it(self):
        # 10-30 14:36 운영: 첫날 엘에스엠앤엠(주)이 2번 빠져 B — 이른 감시의 일시적 누락일 수 있다
        def drop_yp(t):
            return [x for x in world(t) if x["fact_manage_nm"] != "㈜영풍석포제련소"]
        doc = series(2)
        for k in range(2):
            t = T0 + dt.timedelta(hours=6 + 3 * k)
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(drop_yp(t)), sleep=lambda s: None)
        gone = [e for e in doc["events"] if e["kind"].startswith("사업장 목록에서 빠짐")]
        self.assertEqual([e["tier"] for e in gone], ["C"])
        self.assertIn("일시적 누락일 수 있음", gone[0]["text"])
        # 예전 규칙으로 저장된 B도 다음 실행에 C로
        gone[0]["tier"] = "B"
        t = T0 + dt.timedelta(hours=12)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(drop_yp(t)), sleep=lambda s: None)
        self.assertEqual([e["tier"] for e in doc["events"] if e["kind"].startswith("사업장 목록에서 빠짐")], ["C"])
        # 평일 일하는 시간에 2번 연속 빠지면 B, 다시 나타나면 C
        mon = dt.datetime(2026, 11, 2, 7, 0, tzinfo=KST)
        doc = series(8, start=mon)
        for k in range(2):
            t = mon + dt.timedelta(hours=24 + 3 * k)   # 화 07:00·10:00
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(drop_yp(t)), sleep=lambda s: None)
        self.assertEqual([e["tier"] for e in doc["events"] if e["kind"].startswith("사업장 목록에서 빠짐")], ["B"])
        t = mon + dt.timedelta(hours=30)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t)), sleep=lambda s: None)
        back = [e for e in doc["events"] if e["kind"].startswith("사업장 목록에서 빠짐")]
        self.assertEqual([e["tier"] for e in back], ["C"])
        self.assertIn("이후 다시 나타남", back[0]["text"])

    def test_stack_or_site_gone_for_three_days_is_B_once_and_reappearance_settles_it(self):
        # 멈춘 배출구는 '가동중지'로 목록에 남는다 — 사흘 넘게 목록에 없으면 측정 대상에서 빠진 것일 수 있어 B 한 번
        doc = series(8)
        t = T0 + dt.timedelta(hours=21)
        for k in range(1, 8):   # 12시간 간격 7번(84시간): 당진 1번 배출구·영풍석포제련소가 목록에 없음
            t = T0 + dt.timedelta(hours=21 + 12 * k)
            rows = [x for x in world(t) if not (x["fact_manage_nm"] == "현대제철㈜" and x["stack_code"] == "1") and "영풍석포" not in x["fact_manage_nm"]]
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        lg = [e for e in doc["events"] if e["kind"] == "배출구 오래 빠짐"]
        self.assertEqual([(e["tier"], e["site"]) for e in lg], [("B", "현대제철㈜")])
        self.assertIn("현대제철㈜ 배출구 1번이 사흘 넘게 굴뚝 자동측정 목록에 없음 — 마지막 측정 2026-10-31 09:00(평소 30.0), 그 뒤", lg[0]["text"])
        sg = [e for e in doc["events"] if e["kind"] == "사업장 오래 빠짐(굴뚝 측정)"]
        self.assertEqual([(e["tier"], e["site"]) for e in sg], [("B", "㈜영풍석포제련소")])
        # 다시 나타나면 C로 내리고 '다시 나타남'
        t += dt.timedelta(hours=12)
        doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(world(t)), sleep=lambda s: None)
        lg = next(e for e in doc["events"] if e["kind"] == "배출구 오래 빠짐")
        sg = next(e for e in doc["events"] if e["kind"] == "사업장 오래 빠짐(굴뚝 측정)")
        self.assertEqual((lg["tier"], sg["tier"]), ("C", "C"))
        self.assertIn("이후 다시 나타남", lg["text"])
        self.assertIn("이후 다시 나타남", sg["text"])

    def test_many_long_gone_stacks_of_one_site_in_one_run_keep_one_B(self):
        es = [{"id": f"stk:longgone:s:{c}:2026-11-01", "kind": "배출구 오래 빠짐", "tier": "B", "company": "롯데케미칼", "site": "x", "detectedAt": "t", "text": "x"}
              for c in ("129", "3", "4")]
        w.collapse_long_gone(es)
        self.assertEqual(sorted(e["tier"] for e in es), ["B", "C", "C"])
        self.assertIn("배출구 3개가 함께 사흘 넘게 빠짐", next(e for e in es if e["tier"] == "C")["text"])

    def test_list_disappearance_in_rest_time_is_C_until_weekday_confirms(self):
        # 11-01(일) 운영: 09:13 동국제강 포항·KG스틸 당진·세아제강 창원 '사업장 목록에서 빠짐', 04:22 현대제철 포항1공장 배출구 3개 '빠짐'이 B
        # (연속 가동 회사라도) — 이 API는 값이 없는 사업장·배출구를 싣지 않는다. 쉬는 시간에 빠지면 C, 평일 일하는 시간에도 2번 빠지면 B
        def drop_yp(t):
            return [x for x in world(t) if x["fact_manage_nm"] != "㈜영풍석포제련소"]
        doc = series(8)   # 금 12:00 ~ 토 09:00
        for k in range(2):
            t = T0 + dt.timedelta(hours=24 + 3 * k)   # 토 12:00·15:00
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(drop_yp(t)), sleep=lambda s: None)
        gone = [e for e in doc["events"] if e["kind"].startswith("사업장 목록에서 빠짐")]
        self.assertEqual([e["tier"] for e in gone], ["C"])
        self.assertIn("주말·공휴일·밤(0~7시)에 빠진 것이라", gone[0]["text"])
        self.assertIn("그 시간 측정 값이 안 들어와(쉬는 공장이거나 자료 전송이 늦음)", gone[0]["text"])   # 11-23: 연속 가동 사업장에도 맞는 문구
        self.assertNotIn("쉬는 동안", gone[0]["text"])
        for h in (8, 11):   # 월 08:00·11:00 — 평일 일하는 시간에도 빠짐
            t = dt.datetime(2026, 11, 2, h, 0, tzinfo=KST)
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(drop_yp(t)), sleep=lambda s: None)
        gone = [e for e in doc["events"] if e["kind"].startswith("사업장 목록에서 빠짐")]
        self.assertEqual(sorted((e["tier"], e["id"].endswith(":work:2026-11-02")) for e in gone), [("B", True), ("C", False)])
        self.assertIn("쉬는 시간부터 4번 연속 굴뚝 자동측정 목록에서 빠졌고 평일 일하는 시간에도 2번 연속 없음", next(e for e in gone if e["tier"] == "B")["text"])
        t = dt.datetime(2026, 11, 2, 14, 0, tzinfo=KST)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t)), sleep=lambda s: None)
        back = [e for e in doc["events"] if e["kind"].startswith("사업장 목록에서 빠짐")]
        self.assertEqual([e["tier"] for e in back], ["C", "C"])   # 다시 나타나면 둘 다 C
        # 이미 C였던 주말 이벤트에도 '다시 나타남'이 붙는다(11-02: 주말에 빠졌던 세 곳이 다시 측정됐는지 화면에서 안 보였다)
        self.assertTrue(all("이후 다시 나타남" in e["text"] for e in back))
        self.assertEqual(sum(e["text"].count("다시 나타남") for e in back), 2)
        # 같은 사업장이 며칠 뒤 평일에 다시 빠지면 새 이벤트(예전 주말 이벤트 id에 묻히지 않게 날짜를 붙인다)
        for h in (8, 11):
            t = dt.datetime(2026, 11, 4, h, 0, tzinfo=KST)
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(drop_yp(t)), sleep=lambda s: None)
        again = [e for e in doc["events"] if e["kind"].startswith("사업장 목록에서 빠짐") and e["id"].endswith(":2026-11-04")]
        self.assertEqual([e["tier"] for e in again], ["B"])
        self.assertNotIn("주말", again[0]["text"])
        # 배출구: 일요일 새벽에 빠지면 C
        doc = series(8)
        for k in range(2):
            t = dt.datetime(2026, 11, 1, 1, 0, tzinfo=KST) + dt.timedelta(hours=3 * k)   # 일 01:00·04:00
            rows = [x for x in world(t) if not (x["fact_manage_nm"] == "현대제철㈜포항2공장" and x["stack_code"] == "2")]
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        self.assertEqual([e["tier"] for e in doc["events"] if e["kind"] == "배출구 목록에서 빠짐"], ["C"])

    def test_status_text_in_value_fields(self):
        # 11-03 탐침 113: 측정값 칸에 숫자 대신 상태 글자(출입처 932줄 중 176줄) — 포스코 광양 135번 nox '측정자료확인중(가동중지)'·sox '0.00'
        r = row("㈜포스코 광양제철소", "전라남도", "135", T0, 18.0)
        r.update(tsp_mesure_value=None, sox_mesure_value="0.00", nox_mesure_value="측정자료확인중(가동중지)")
        self.assertEqual((w.status_of(r), w.reading(r)), ("가동중지", 0.0))
        r.update(sox_mesure_value=None, nox_mesure_value="보수중")
        self.assertEqual((w.status_of(r), w.reading(r)), ("보수중", None))   # 측정기 보수 상태(11-03 바로잡음) — 시설 멈춤 아님
        for text, label in (("미수신", "미수신"), ("기기점검", "기기점검"), ("측정자료확인중", "측정자료확인중")):
            r.update(nox_mesure_value=text)
            self.assertEqual((w.status_of(r), w.reading(r)), (label, None))  # 측정 쪽 사정은 판단 안 함
        self.assertIsNone(w.status_of(row("x", "y", "1", T0, 10.0)))

        # 큰 배출구가 '가동중지'로 바뀌면(숫자 없음) 멈춤으로 보고, 설명에 상태 글자를 붙인다
        doc = None
        for i in range(10):
            t = T0 + dt.timedelta(hours=3 * i)
            rows = world(t)
            if i >= 6:
                for x in rows:
                    if x["fact_manage_nm"] == "현대제철㈜" and x["stack_code"] == "1":
                        x.update(tsp_mesure_value=None, sox_mesure_value=None, nox_mesure_value="측정자료확인중(가동중지)")
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜")
        self.assertEqual(site["stopped"], ["1"])
        self.assertEqual(site["stacks"]["1"]["status"], ["가동중지", (T0 + dt.timedelta(hours=18)).strftime("%Y-%m-%d %H:%M")])
        ev = [e for e in doc["events"] if e["site"] == "현대제철㈜"]
        # 큰 배출구가 '가동중지'로 바뀐 순간 B로 알리고(사업장 크기 기준), 9시간 뒤 같은 배출구 멈춤 신호는 먼저 알렸으니 C
        self.assertEqual(sorted((e["kind"], e["tier"]) for e in ev), [("배출구 가동중지 전환", "B"), ("배출구 멈춤 신호", "C")])
        stop = next(e for e in ev if e["kind"] == "배출구 멈춤 신호")
        self.assertIn("상태 '가동중지'(처음 본 측정 10-31 06:00)", stop["text"])
        self.assertIn("'가동중지 전환'(B)으로 먼저 알려 C", stop["text"])

    def test_low_value_with_instrument_status_is_not_a_stop_signal_12_24(self):
        # 12-24 00:20 운영: 동국제강(인천) 9번이 '기기점검'(측정기 쪽 상태)인데 값 0.29라 '배출구 멈춤 신호'가 났다
        # ('5개 중 멈춤 3개'에도 셈). 사업장 가동 중단(12-12)·지금 멈춤 화면(12-13)처럼 멈춤 신호도 측정기 쪽 상태는 세지 않는다
        doc = None
        for i in range(10):
            t = T0 + dt.timedelta(hours=3 * i)
            rows = world(t)
            if i >= 6:
                for x in rows:
                    if x["fact_manage_nm"] == "현대제철㈜" and x["stack_code"] == "1":
                        x.update(tsp_mesure_value=None, sox_mesure_value="0.29", nox_mesure_value="기기점검")
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜")
        self.assertEqual(site["stacks"]["1"]["status"][0], "기기점검")
        self.assertEqual([e["kind"] for e in doc["events"] if e["site"] == "현대제철㈜" and "멈춤" in e["kind"]], [])
        # 같은 값이 숫자만으로 오면(상태 글자 없음) 멈춤 신호 그대로
        doc = series(10, at=lambda i: {"dangjin": (0.1, 8.0, 0.1)} if i >= 6 else {})
        self.assertEqual([e["kind"] for e in doc["events"] if e["site"] == "현대제철㈜"], ["배출구 멈춤 신호"])

    def test_switch_to_maintenance_status_is_flagged_for_three_or_a_big_stack(self):
        # 11-03 탐침 117: 포스코 광양 배출구 34개 '보수중' — 숫자로 돌던 배출구가 상태 글자로 바뀌는 순간을 사업장 단위로 알린다
        big = tuple([60.0, 55.0, 50.0] + [20.0] * 17)

        def go(n, switch=(), text="측정자료확인중(가동중지)"):
            doc = None
            for i in range(n):
                t = T0 + dt.timedelta(hours=3 * i)
                rows = world(t, pohang2=big)
                if i >= n - 1:
                    for x in rows:
                        if x["fact_manage_nm"] == "현대제철㈜포항2공장" and x["stack_code"] in switch:
                            x.update(tsp_mesure_value=None, sox_mesure_value=None, nox_mesure_value=text)
                doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
            return [e for e in doc["events"] if e["kind"] == "배출구 가동중지 전환"], doc
        ev, doc = go(9, switch=("10", "11", "12"))
        # 11-03 확인: '가동중지'는 2시간 뒤에도 17개 중 16개 그대로 — 멈춤 B와 같은 사업장 크기 기준(20개 중 3개 ≥ 5%·최소 2개)이면 B
        self.assertEqual([e["tier"] for e in ev], ["B"])
        self.assertIn("17개가 13:00에도 모두 그대로", ev[0]["text"])
        self.assertIn("배출구 3개가 이번 측정에서 상태 글자 '가동중지'로 바뀜", ev[0]["text"])
        self.assertIn("10번(직전 값 20→'가동중지')", ev[0]["text"])
        self.assertIn("지금 가동중지 3개(측정기 보수중 0개)", ev[0]["text"])
        self.assertEqual(go(9, switch=("10", "11", "12"), text="보수중")[0], [])   # 측정기 보수 상태는 전환 아님
        # 배출구가 많은 사업장(100개)의 3개는 사업장 크기 기준(5% = 5개)에 못 미쳐 C(설명 붙임)
        many = tuple([60.0, 55.0, 50.0] + [20.0] * 97)
        doc = None
        for i in range(9):
            t = T0 + dt.timedelta(hours=3 * i)
            rows = world(t, pohang2=many)
            if i == 8:
                for x in rows:
                    if x["fact_manage_nm"] == "현대제철㈜포항2공장" and x["stack_code"] in ("10", "11", "12"):
                        x.update(tsp_mesure_value=None, sox_mesure_value=None, nox_mesure_value="측정자료확인중(가동중지)")
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        small = [e for e in doc["events"] if e["kind"] == "배출구 가동중지 전환"]
        self.assertEqual([e["tier"] for e in small], ["C"])
        self.assertIn("사업장 크기 기준", small[0]["text"])
        self.assertEqual(go(9, switch=("10",))[0], [])                      # 작은 배출구 하나는 이벤트 없음
        self.assertEqual(len(go(9, switch=("1",), text="측정자료확인중(가동중지)")[0]), 1)   # 큰 배출구(평소 값 상위 3)는 하나도
        self.assertEqual(go(9, switch=("10", "11", "12"), text="미수신")[0], [])  # 측정 쪽 사정은 아님

        def mixed(n=9):   # 가스 칸만 '보수중', 먼지 값은 평소처럼 — 측정기 보수
            doc = None
            for i in range(n):
                t = T0 + dt.timedelta(hours=3 * i)
                rows = world(t, pohang2=big)
                if i == n - 1:
                    for x in rows:
                        if x["fact_manage_nm"] == "현대제철㈜포항2공장" and x["stack_code"] in ("10", "11", "12"):
                            x.update(sox_mesure_value="보수중", nox_mesure_value="보수중", tsp_mesure_value="19.0")
                doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
            return [e for e in doc["events"] if e["kind"] == "배출구 가동중지 전환"]
        self.assertEqual(mixed(), [])
        # 평일 교대 공장(기아 화성)은 전환을 세지 않는다(교대 끝난 저녁의 가동중지는 일상, 보수중은 측정기 상태)
        cfg = {"companies": [c for c in CFG["companies"] if c["company"] == "기아"]}
        start = dt.datetime(2026, 11, 2, 7, 0, tzinfo=KST)  # 월요일

        def kia(text):
            doc = None
            for i in range(9):
                t = start + dt.timedelta(hours=3 * i) if i < 5 else dt.datetime(2026, 11, 3, 7, 0, tzinfo=KST) + dt.timedelta(hours=3 * (i - 5))
                rows = [row("기아㈜화성공장", "경기도", str(c), t, 20.0) for c in (1, 2, 3, 4)]
                if i == 8:
                    for x in rows[:3]:
                        x.update(tsp_mesure_value=None, sox_mesure_value=None, nox_mesure_value=text)
                doc = w.run(cfg, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
            return [e for e in doc["events"] if e["kind"] == "배출구 가동중지 전환"]
        self.assertEqual(kia("측정자료확인중(가동중지)"), [])
        self.assertEqual(kia("보수중"), [])

    def test_status_read_late_backfills_the_unreadable_gap(self):
        # 11-03 전에는 상태 글자를 못 읽어 값 없는 관측(None)으로 쌓였다 — 처음 '가동중지'를 읽을 때 그 앞 빈칸을 0으로 바꿔
        # 멈춤 시작·평소 값이 실제로 숫자가 끊긴 때를 가리키게 한다
        doc = None
        for i in range(11):
            t = T0 + dt.timedelta(hours=3 * i)
            rows = world(t)
            for x in rows:
                if x["fact_manage_nm"] == "현대제철㈜" and x["stack_code"] == "1" and i >= 7:
                    x.update(tsp_mesure_value=None, sox_mesure_value=None, nox_mesure_value=None if i < 10 else "측정자료확인중(가동중지)")
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        st = next(x for x in doc["sites"] if x["name"] == "현대제철㈜")["stacks"]["1"]
        self.assertEqual([v for _, v in st["obs"][-4:]], [0.0, 0.0, 0.0, 0.0])
        self.assertTrue(st["statusBackfilled"])
        self.assertEqual(st["stoppedSince"], (T0 + dt.timedelta(hours=21)).strftime("%Y-%m-%d %H:%M"))   # 숫자가 끊긴 첫 관측
        ev = [e for e in doc["events"] if e["site"] == "현대제철㈜" and e["kind"] == "배출구 멈춤 신호"]
        self.assertEqual(len(ev), 1)
        self.assertIn("처음 본 측정", ev[0]["text"])
        # 알림에 실제 멈춤 시작(숫자가 끊긴 첫 관측)을 함께 적는다 — 상태 글자를 처음 본 때(오늘)보다 이르다(11-03 현대제철 순천 81~83번)
        self.assertIn(f"멈춤 {(T0 + dt.timedelta(hours=21)):%m-%d %H:%M}부터, 상태 '가동중지'(처음 본 측정", ev[0]["text"])

    def test_stored_alert_gets_the_real_stop_start_once(self):
        # 11-03 11:45 저장된 순천 A(멈춤 시작 없이 '처음 본 측정 11-03 10:30')에 실제 시작(10-31)을 한 번 덧붙인다. 6시간 안쪽은 안 붙임
        text = ("현대제철㈜순천공장: 평소 움직이던 배출구 6개 중 3개가 3번 연속 평소의 10% 아래 — 83번(평소 31.4→최근 0.0, 측정 2026-11-03 10:30, "
                "상태 '가동중지'(처음 본 측정 11-03 10:30)), 81번(평소 23.3→최근 0.0, 측정 2026-11-03 10:30, 상태 '가동중지'(처음 본 측정 11-03 10:30)), "
                "5번(평소 9.0→최근 0.0, 측정 2026-11-03 10:30) · 설비 정지·정비·측정기 점검일 수 있음(회사 확인)")
        ev = {"id": "stk:down:현대제철:현대제철(주)순천공장:2026-11-03", "kind": "사업장 가동 중단 신호", "tier": "A", "detectedAt": "2026-11-03T11:45:10+09:00", "text": text}
        sites = {"현대제철:현대제철(주)순천공장": {"stacks": {"83": {"stoppedSince": "2026-10-31 20:30", "status": ["가동중지", "2026-11-03 10:30"]},
                                                          "81": {"stoppedSince": "2026-10-31 13:30", "status": ["가동중지", "2026-11-03 10:30"]},
                                                          "5": {"stoppedSince": "2026-11-03 02:30"}}}}   # 5번: 9시간 앞 — 3번 연속 낮아야 알리니 보통
        now = dt.datetime(2026, 11, 3, 14, 0, tzinfo=KST)
        w.annotate_late_starts([ev], sites, now)
        self.assertTrue(ev["text"].endswith(" — 멈춤 시작(끝에서부터 연달아 낮은 첫 측정): 83번 10-31 20:30, 81번 10-31 13:30"
                                            " — 상태 글자를 11-03부터 읽어 이때 처음 멈춤으로 잡혔지만 그 전부터 멈춰 있었음"))
        once = ev["text"]
        w.annotate_late_starts([ev], sites, now)
        self.assertEqual(ev["text"], once)
        # 상태 글자 없이 값만 오래 낮았던 배출구는 상태 글자 이야기를 쓰지 않는다
        plain = dict(ev, text=text)
        w.annotate_late_starts([plain], {"현대제철:현대제철(주)순천공장": {"stacks": {"83": {"stoppedSince": "2026-11-02 20:30"}}}}, now)
        self.assertTrue(plain["text"].endswith("83번 11-02 20:30 — 알림보다 최대 15시간 앞서 멈춰 있었음"))
        old = dict(ev, text=text, detectedAt="2026-10-31T11:45:10+09:00")   # 이틀 넘은 알림은 그대로
        w.annotate_late_starts([old], sites, now)
        self.assertEqual(old["text"], text)

    def test_maintenance_ending_is_flagged_for_three_stacks(self):
        # '보수중'이던 배출구 3개가 다시 평소 같은 값 → 보수 끝·재가동일 수 있다(포스코 광양 34개 '보수중' — 끝나는 날을 알려 줌)
        big = tuple([60.0, 55.0, 50.0] + [20.0] * 17)
        doc = None
        for i in range(12):
            t = T0 + dt.timedelta(hours=3 * i)
            rows = world(t, pohang2=big)
            if 8 <= i <= 10:
                for x in rows:
                    if x["fact_manage_nm"] == "현대제철㈜포항2공장" and x["stack_code"] in ("10", "11", "12"):
                        x.update(tsp_mesure_value=None, sox_mesure_value=None, nox_mesure_value="측정자료확인중(가동중지)")
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        ev = [e for e in doc["events"] if e["kind"] == "배출구 가동중지 해제"]
        self.assertEqual([e["tier"] for e in ev], ["B"])   # 20개 중 3개 — 사업장 크기 기준
        self.assertIn("'가동중지'였던 배출구 3개가 다시 측정값을 보냄", ev[0]["text"])
        self.assertIn("10번('가동중지', 처음 본 측정 10-31 12:00 → 지금 20)", ev[0]["text"])
        site = next(x for x in doc["sites"] if x["name"] == "현대제철㈜포항2공장")
        self.assertNotIn("status", site["stacks"]["10"])

    def test_stored_status_transition_B_is_lowered_once(self):
        ev = [{"id": "stk:halt:x", "kind": "배출구 보수·가동중지 전환", "tier": "B", "text": "t"},
              {"id": "stk:stop:x", "kind": "배출구 멈춤 신호", "tier": "B", "text": "s"}]
        w.retier_status_transitions(ev); w.retier_status_transitions(ev)
        self.assertEqual([e["tier"] for e in ev], ["C", "B"])
        self.assertEqual(ev[0]["text"].count("검증 전"), 1)

    def test_stored_stops_that_counted_instrument_maintenance_are_corrected(self):
        # 11-03 11:45 실행: '보수중'(측정기 보수)도 멈춤으로 세어 낸 B — 보수중만 든 것은 C, 섞인 것은 설명만
        only = {"id": "stk:stop:a", "kind": "배출구 멈춤 신호", "tier": "B",
                "text": "X: 배출구 2개가 … — 227번(평소 30.0→최근 0.0, 측정 m, 상태 '보수중'(처음 본 측정 11-03 10:30)), 226번(평소 20.0→최근 0.0, 측정 m, 상태 '보수중'(처음 본 측정 11-03 10:30)) · 정비"}
        mixed = {"id": "stk:stop:b", "kind": "배출구 멈춤 신호", "tier": "B",
                 "text": "Y: — 82번(평소 72.2→최근 0.0, 측정 m, 상태 '보수중'(처음 본 측정 11-03 10:30)), 81번(평소 58.4→최근 0.0, 측정 m, 상태 '가동중지'(처음 본 측정 11-03 10:30)) · 정비"}
        ev = [only, mixed]
        w.retier_maintenance_stops(ev); w.retier_maintenance_stops(ev)
        self.assertEqual([e["tier"] for e in ev], ["C", "B"])
        self.assertTrue(all(e["text"].count("측정기 보수 상태로 바로잡음") == 1 for e in ev))

    def test_many_stacks_leaving_the_list_at_once_is_C(self):
        # 11-03 09:20 운영: 고려아연 온산 배출구 15개가 '목록에서 빠짐' B 15줄 — 같은 날 오전 탐침에서 값과 함께 모두 다시 보였다
        five = (20.0, 15.0, 12.0, 10.0, 9.0)
        doc = series(8, at=lambda i: {"pohang2": five})
        for h in (9, 12):   # 월 평일 일하는 시간 2번
            t = dt.datetime(2026, 11, 2, h, 0, tzinfo=KST)
            rows = [x for x in world(t, pohang2=five) if not (x["fact_manage_nm"] == "현대제철㈜포항2공장" and x["stack_code"] in ("2", "3", "4"))]
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
        gone = [e for e in doc["events"] if e["kind"] == "배출구 목록에서 빠짐"]
        # 11-21 운영(포스코 광양 102개가 C 102줄): 한 줄로 접는다 — 원래 id·번호를 지닌다
        self.assertEqual(len(gone), 1)
        self.assertEqual((gone[0]["tier"], gone[0]["codes"], len(gone[0]["ids"])), ("C", ["2", "3", "4"], 3))
        self.assertTrue(gone[0]["id"].startswith("stk:goneburst:현대제철:"))
        self.assertIn("배출구 3개가 같은 실행에 한꺼번에 굴뚝 자동측정 목록에서 빠짐(2, 3, 4) — 같은 실행에 이 사업장 배출구 3개가 한꺼번에 빠져 측정 자료 지연일 수 있어 C 한 줄로 접음", gone[0]["text"])
        # 저장된 줄을 B로 바꿔도 다음 실행에 C로, 다시 나타난 번호를 센다(한 번만)
        gone[0]["tier"] = "B"
        t = dt.datetime(2026, 11, 2, 15, 0, tzinfo=KST)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t, pohang2=five)), sleep=lambda s: None)
        gone = [e for e in doc["events"] if e["kind"] == "배출구 목록에서 빠짐"]
        self.assertEqual([e["tier"] for e in gone], ["C"])
        self.assertEqual(gone[0]["backCodes"], ["2", "3", "4"])
        self.assertEqual(gone[0]["text"].count("다시 나타남"), 1)
        self.assertRegex(gone[0]["text"], r" — 이후 3개 다시 나타남\(마지막 측정 [^)]*\)$")

    def test_stored_per_stack_gone_bursts_are_folded_once(self):
        # 11-21 20:25 저장분 꼴: 같은 사업장·같은 실행 '목록에서 빠짐' C 여러 줄 → 다음 실행이 한 줄로 접고, 같은 날 다시 만들지 않는다
        at = "2026-11-21T20:25:00+09:00"
        ev = [{"id": f"stk:gone:포스코:(주)포스코광양제철소:{c}:2026-11-21", "kind": "배출구 목록에서 빠짐", "tier": "C", "company": "포스코",
               "site": "㈜포스코 광양제철소", "detectedAt": at, "text": "빠짐" + (" — 이후 다시 나타남(측정 m)" if c == "101" else "")} for c in ("100", "101", "102", "99")]
        other = {"id": "stk:down:포스코:x:2026-11-21", "kind": "사업장 가동 중단 신호", "tier": "B", "company": "포스코", "site": "s", "detectedAt": at, "text": "멈춤"}
        out = w.fold_gone_bursts([other] + ev)
        self.assertEqual([e["id"] for e in out], [other["id"], "stk:goneburst:포스코:(주)포스코광양제철소:" + at])
        self.assertEqual((out[1]["codes"], out[1]["backCodes"]), (["99", "100", "101", "102"], ["101"]))
        self.assertIn(" — 이후 1개 다시 나타남", out[1]["text"])
        self.assertEqual(w.fold_gone_bursts(out), out)    # 두 번 접지 않음
        # 둘뿐이면(BURST 미만) 그대로
        self.assertEqual(len(w.fold_gone_bursts(ev[:2])), 2)
        # 안내 예시에 다른 회사 이름을 두지 않는다(회사 거르기에 걸림) — 저장분 문구도 바꾼다
        self.assertNotIn("고려아연", out[1]["text"])
        old = {**out[1], "text": out[1]["text"] + " (11-03 09:20 고려아연 온산 15개가 같은 날 오전 값과 함께 다시 나옴)"}
        self.assertNotIn("고려아연", w.fold_gone_bursts([old])[0]["text"])

    def test_stack_misses_do_not_carry_over_a_whole_site_absence(self):
        five = (20.0, 15.0, 12.0, 10.0, 9.0)
        doc = series(8, at=lambda i: {"pohang2": five})

        def rows(t, drop_site=False):
            out = [x for x in world(t, pohang2=five) if not (x["fact_manage_nm"] == "현대제철㈜포항2공장" and x["stack_code"] == "2")]
            return [x for x in out if x["fact_manage_nm"] != "현대제철㈜포항2공장"] if drop_site else out
        plan = [(dt.datetime(2026, 11, 2, 18, 0, tzinfo=KST), False), (dt.datetime(2026, 11, 2, 21, 0, tzinfo=KST), True),
                (dt.datetime(2026, 11, 3, 0, 0, tzinfo=KST), True), (dt.datetime(2026, 11, 3, 9, 0, tzinfo=KST), False)]
        for t, drop in plan:
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(rows(t, drop)), sleep=lambda s: None)
        self.assertEqual([e for e in doc["events"] if e["kind"] == "배출구 목록에서 빠짐"], [])   # 돌아온 첫 실행은 1번째
        t = dt.datetime(2026, 11, 3, 12, 0, tzinfo=KST)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(rows(t)), sleep=lambda s: None)
        self.assertEqual([e["tier"] for e in doc["events"] if e["kind"] == "배출구 목록에서 빠짐"], ["B"])

    def test_stored_rest_time_disappearances_are_lowered_for_every_company(self):
        sun = "2026-11-01T09:13:00+09:00"
        ev = [{"id": "stk:sitegone:동국제강:x", "kind": "사업장 목록에서 빠짐(굴뚝 측정)", "tier": "B", "company": "동국제강", "detectedAt": sun, "text": "빠짐"},
              {"id": "stk:gone:현대제철:y:10:2026-11-01", "kind": "배출구 목록에서 빠짐", "tier": "B", "company": "현대제철", "detectedAt": "2026-11-01T04:22:00+09:00", "text": "빠짐"},
              {"id": "stk:sitegone:세아:z", "kind": "사업장 목록에서 빠짐(굴뚝 측정)", "tier": "B", "company": "세아", "detectedAt": "2026-11-02T10:13:00+09:00", "text": "빠짐"},
              {"id": "stk:sitegone:세아:z:work:2026-11-02", "kind": "사업장 목록에서 빠짐(굴뚝 측정)", "tier": "B", "company": "세아", "detectedAt": "2026-11-02T10:13:00+09:00", "text": "빠짐"},
              {"id": "stk:stop:포스코:w:2026-11-01", "kind": "배출구 멈춤 신호", "tier": "B", "company": "포스코", "detectedAt": sun, "text": "멈춤"}]
        w.retier_rest_gone(ev)
        self.assertEqual([e["tier"] for e in ev], ["C", "C", "B", "B", "B"])   # 평일 낮 빠짐·멈춤 신호는 그대로

    def test_stored_burst_of_new_stack_A_is_collapsed(self):
        at = "2026-10-30T13:36:00+09:00"
        burst = [{"id": f"stk:newstack:고려아연:x:{c}", "kind": "새 배출구", "tier": "A", "company": "고려아연", "site": "고려아연㈜온산제련소",
                  "detectedAt": at, "text": f"고려아연㈜온산제련소 굴뚝 자동측정에 새 배출구 {c}번이 생김"} for c in ("1", "16", "2", "20")]
        lone = {"id": "stk:newstack:현대제철:y:9", "kind": "새 배출구", "tier": "A", "company": "현대제철", "site": "현대제철㈜", "detectedAt": at,
                "text": "현대제철㈜ 굴뚝 자동측정에 새 배출구 9번이 생김"}
        out = w.collapse_bursts(burst + [lone])
        self.assertEqual(sorted((e["kind"], e["tier"]) for e in out), [("배출구 목록 보강", "C"), ("새 배출구", "A")])
        c = next(e for e in out if e["tier"] == "C")
        self.assertIn("배출구 4개가 한꺼번에 새로 보임(1, 16, 2, 20)", c["text"])
        self.assertIn("처음엔 A로 띄웠다가 바로잡음", c["text"])
        prev = series(2)
        prev["events"] = burst + prev["events"]
        t = T0 + dt.timedelta(hours=6)
        doc = w.run(CFG_SMALL, now=t, previous=prev, key="k", get=Api(world(t)), sleep=lambda s: None)
        self.assertFalse(any(e["kind"] == "새 배출구" for e in doc["events"]))

    def test_emission_standard_exceedance_B_then_sustained_A_and_new_episode(self):
        # 같은 줄의 sox_exhst_perm_stdr_value(140)를 넘는 측정값: 처음 B, 다음 실행도 넘으면 A, 내려왔다 다시 넘으면 새 B
        self.assertEqual(w.exceedances(row("x", "y", "1", T0, 150.0)), [("sox", 150.0, 140.0)])
        self.assertEqual(w.exceedances({"sox_mesure_value": "9", "sox_exhst_perm_stdr_value": None, "nox_mesure_value": "-", "nox_exhst_perm_stdr_value": "0"}), [])
        doc = series(2)
        seq = [150.0, 160.0, 155.0, 30.0, 151.0]
        kinds = []
        for i, v in enumerate(seq):
            t = T0 + dt.timedelta(hours=6 + 3 * i)
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(world(t, dangjin=(v, 8.0, 0.1))), sleep=lambda s: None)
            kinds.append([(e["kind"], e["tier"]) for e in doc["events"] if "배출허용기준" in e["kind"] and e["detectedAt"] == doc["generatedAt"]])
        self.assertEqual(kinds, [[("배출허용기준 초과(측정값)", "B")], [("배출허용기준 초과 지속", "A")], [], [], [("배출허용기준 초과(측정값)", "B")]])
        a = next(e for e in doc["events"] if e["kind"] == "배출허용기준 초과 지속")
        self.assertIn("현대제철㈜ 배출구 1번 황산화물 측정값 160이 배출허용기준 140을 넘음(기준의 1.1배, 측정 2026-10-30 21:00)", a["text"])
        self.assertIn("2026-10-30 18:00 측정부터 이 감시의 실행 2번 연속 초과(처음 150)", a["text"])
        self.assertIn("초과 판정·행정처분은 한국환경공단·관할 지자체 확인", a["text"])
        site = next(s for s in doc["sites"] if s["name"] == "현대제철㈜")
        self.assertEqual([x["value"] for x in site["exceedLog"]], [150.0, 160.0, 155.0, 151.0])

    def test_exceedance_right_after_a_stop_is_one_step_lower_first_time(self):
        # 11-03 13:47 운영: 금호석유화학 여수제1에너지 4번이 10:30 '가동중지' → 12:30 먼지 47.99/20·질소산화물 88.24/59.5 —
        # 가동 개시 직후 값일 수 있어 처음은 C, 다음 실행에도 넘으면 그대로 지속 A
        doc = None
        kinds = []
        for i in range(10):
            t = T0 + dt.timedelta(hours=3 * i)
            rows = world(t, dangjin=((30.0 if i < 6 else 150.0), 8.0, 0.1))
            for x in rows:
                if x["fact_manage_nm"] == "현대제철㈜" and x["stack_code"] == "1" and i in (6, 7):
                    x.update(tsp_mesure_value=None, sox_mesure_value="측정자료확인중(가동중지)", nox_mesure_value=None)
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(rows), sleep=lambda s: None)
            kinds.append([(e["kind"], e["tier"]) for e in doc["events"] if "배출허용기준" in e["kind"] and e["detectedAt"] == doc["generatedAt"]])
        self.assertEqual(kinds[8:], [[("배출허용기준 초과(측정값)", "C")], [("배출허용기준 초과 지속", "A")]])
        first = next(e for e in doc["events"] if e["kind"] == "배출허용기준 초과(측정값)")
        self.assertIn("가동 개시 직후 값일 수 있음(처음 넘은 값은 한 단계 낮춤)", first["text"])
        self.assertIn("가동 개시 직후 값일 수 있음", next(e for e in doc["events"] if e["kind"] == "배출허용기준 초과 지속")["text"])

    def test_stored_exceedance_right_after_a_stop_is_lowered(self):
        sites = {"금호석유화학:x": {"stacks": {"4": {"obs": [["2026-11-03 07:30", 30.0], ["2026-11-03 10:30", 0.0], ["2026-11-03 12:30", 88.24]]}}}}
        ev = {"id": "stk:exceed:금호석유화학:x:4:tsp:2026-11-03 12:30", "kind": "배출허용기준 초과(측정값)", "tier": "B",
              "detectedAt": "2026-11-03T13:47:00+09:00", "text": "x 배출구 4번 먼지 측정값 47.99이 배출허용기준 20을 넘음"}
        keep = dict(ev, id="stk:exceed:금호석유화학:x:4:tsp:2026-11-03 10:30")   # 바로 앞 관측이 평소 값(30)이면 그대로
        now = dt.datetime(2026, 11, 3, 15, 30, tzinfo=KST)
        w.retier_restart_exceed([ev, keep], sites, now)
        self.assertEqual((ev["tier"], keep["tier"]), ("C", "B"))
        self.assertIn("가동 개시 직후 값일 수 있음(처음 넘은 값이라 C로 바로잡음)", ev["text"])

    def test_marginal_exceedance_is_one_step_lower(self):
        # 10-31 운영: 고려아연 온산제련소 77번 황산화물 141.58/140(1.01배) 한 번이 B로 떴다 → C, 두 번 연속이면 B
        doc = series(2)
        kinds = []
        for i, v in enumerate([141.58, 142.0, 30.0, 147.0]):
            t = T0 + dt.timedelta(hours=6 + 3 * i)
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(world(t, dangjin=(v, 8.0, 0.1))), sleep=lambda s: None)
            kinds.append([(e["kind"], e["tier"]) for e in doc["events"] if "배출허용기준" in e["kind"] and e["detectedAt"] == doc["generatedAt"]])
        self.assertEqual(kinds, [[("배출허용기준 초과(측정값)", "C")], [("배출허용기준 초과 지속", "B")], [], [("배출허용기준 초과(측정값)", "B")]])
        c = next(e for e in doc["events"] if e["tier"] == "C" and "배출허용기준" in e["kind"])
        self.assertIn("기준의 1.01배", c["text"])  # 12-12: 1.1배 아래는 둘째 자리까지('1.0배'는 안 넘은 것처럼 읽힘)
        self.assertEqual((w.ratio_text(50.55, 50), w.ratio_text(160, 140), w.ratio_text(91.44, 10)), ("1.01", "1.1", "9.1"))
        self.assertIn("기준을 5% 안쪽으로 넘은 값이라 한 단계 낮춤", c["text"])

    def test_stored_marginal_exceedance_is_corrected(self):
        ev = [{"id": "stk:exceed:a", "kind": "배출허용기준 초과(측정값)", "tier": "B", "company": "고려아연",
               "text": "고려아연㈜온산제련소 배출구 77번 황산화물 측정값 141.58이 배출허용기준 140을 넘음(기준의 1.0배, 측정 2026-10-31 13:30) · 실시간"},
              {"id": "stk:exceed:b", "kind": "배출허용기준 초과(측정값)", "tier": "B", "company": "현대제철",
               "text": "현대제철㈜ 배출구 1번 황산화물 측정값 150이 배출허용기준 140을 넘음(기준의 1.1배, 측정 2026-10-30 18:00)"},
              {"id": "stk:exceed2:c", "kind": "배출허용기준 초과 지속", "tier": "A", "company": "현대제철",
               "text": "현대제철㈜ 배출구 1번 황산화물 측정값 142이 배출허용기준 140을 넘음(기준의 1.0배) — 18:00 측정부터 이 감시의 실행 2번 연속 초과(처음 150)"}]
        w.retier_marginal(ev)
        self.assertEqual([e["tier"] for e in ev], ["C", "B", "A"])  # 지속은 처음 값(150, 1.07배)까지 본다
        self.assertIn("C로 바로잡음", ev[0]["text"])
        w.retier_marginal(ev)
        self.assertEqual(ev[0]["text"].count("바로잡음"), 1)

    def test_failures_are_unconfirmed(self):
        doc = w.run(CFG_SMALL, now=T0, key="k", get=Api(world(T0), key_error=True), sleep=lambda s: None)
        self.assertEqual(doc["status"], "failed")
        self.assertIn("코드 30", doc["checks"][0]["error"])
        first = series(2)
        doc = w.run(CFG_SMALL, now=T0 + dt.timedelta(hours=6), previous=first, key="k", get=Api(world(T0 + dt.timedelta(hours=6)), down={"영풍"}),
                    sleep=lambda s: None)
        self.assertEqual(doc["status"], "partial")
        self.assertEqual(next(s for s in doc["sites"] if s["name"] == "㈜영풍석포제련소").get("missingRuns", 0), 0)  # 검색 실패는 빠짐이 아님


class GatewayRetry(unittest.TestCase):
    def test_gateway_timeout_retried_once(self):
        timeout = R(200, '{"OpenAPI_ServiceResponse":{"cmmMsgHeader":{"returnReasonCode":"05"}}}')
        ok = R(200, json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"items": []}}}))
        replies = [timeout, ok]
        w.fetch("고려아연", "k", get=lambda *a, **k: replies.pop(0), sleep=lambda s: None)
        self.assertEqual(replies, [])
        with self.assertRaisesRegex(w.ApiError, "코드 30"):
            w.fetch("고려아연", "k", get=lambda *a, **k: R(403, '{"OpenAPI_ServiceResponse":{"cmmMsgHeader":{"returnReasonCode":"30"}}}'), sleep=lambda s: None)




class NewBeatBaseline(unittest.TestCase):
    def test_company_added_later_starts_with_a_baseline(self):
        # 11-01: 석유화학·정유 6곳을 감시 중간에 넣었다 — 그 회사 첫 실행에 사업장·배출구가 모두 '새것'으로 뜨면 안 된다
        doc = series(8)
        cfg = {"companies": CFG_SMALL["companies"] + [{"company": "LG화학", "terms": ["엘지화학"], "own": "^[㈜(주)\\s]*엘지화학"}]}
        t = T0 + dt.timedelta(hours=27)
        lg = [row("㈜엘지화학 여수공장(화치)", "전라남도", str(c), t, 30.0) for c in (1, 2, 3)]
        doc = w.run(cfg, now=t, previous=doc, key="k", get=Api(world(t, extra=lg)), sleep=lambda s: None)
        self.assertFalse([e for e in doc["events"] if e["company"] == "LG화학"])   # 첫 실행 기준선
        self.assertTrue(any(s["company"] == "LG화학" for s in doc["sites"]))
        t2 = t + dt.timedelta(hours=3)
        lg2 = lg + [row("㈜엘지화학 대산공장", "충청남도", "1", t2, 20.0)]
        doc = w.run(cfg, now=t2, previous=doc, key="k", get=Api(world(t2, extra=lg2)), sleep=lambda s: None)
        new = [e for e in doc["events"] if e["company"] == "LG화학"]
        self.assertEqual([e["kind"] for e in new], ["새 사업장(굴뚝 측정)"])   # 다음 실행부터는 평소대로
        self.assertNotIn("화치", new[0]["text"])
        # 예전 회사는 그대로(기준선 아님): 같은 실행에서 영풍 배출구가 빠지면 평소 규칙대로 센다
        self.assertTrue(any(s["company"] == "영풍" for s in doc["sites"]))


class RunBudget(unittest.TestCase):
    def test_slow_api_stops_new_searches_and_keeps_what_was_read(self):
        # 11-01 07:32: API가 멈춰 10분 작업 한도에 걸리면 아무것도 저장되지 않는다 — 시간 한도 뒤 검색어는 '일부'로 남긴다
        ticks = iter(range(0, 10_000, 200))   # 검색 한 번마다 200초가 흐르는 느린 API(검색어 3개 중 1개만)
        t = T0
        doc = w.run(CFG_SMALL, now=t, previous=None, key="k", get=Api(world(t)), sleep=lambda s: None, clock=lambda: next(ticks))
        chk = doc["checks"][0]
        self.assertEqual(doc["status"], "partial")
        self.assertIn("실행 시간 한도", chk["error"])
        done, total = map(int, chk["terms"].split("/"))
        self.assertTrue(0 < done < total)
        self.assertTrue(doc["sites"])



class EndRetry(unittest.TestCase):
    # 12-17 운영: 실행마다 다른 검색어 2~3개가 ConnectionError(09:12 엘에스엠앤엠·기아·롯데케미칼, 12:20 고려아연·금호타이어) —
    # 검색을 먼저 다 하고 일시 오류로 실패한 검색어만 끝에 RETRY_WAIT초 쉬고 한 번 더
    def setUp(self):
        self.t = T0 + dt.timedelta(hours=6)
        self.first = series(2)

    def test_failed_term_is_asked_again_at_the_end_and_counts(self):
        api, waits = Api(world(self.t), down={"영풍"}), []

        def sleep(s):
            waits.append(s)
            if s == w.RETRY_WAIT:
                api.down.clear()            # 잠시 뒤 다시 열림
        doc = w.run(CFG_SMALL, now=self.t + dt.timedelta(minutes=20), previous=self.first, key="k", get=api, sleep=sleep)
        chk = doc["checks"][0]
        self.assertEqual((doc["status"], chk["status"], chk["retried"], chk["recovered"], chk["terms"]), ("complete", "ok", 1, 1, "3/3"))
        self.assertNotIn("error", chk)
        self.assertEqual(api.calls.count("영풍"), 3)                      # 처음 두 번(검색 안 다시 묻기) + 끝에 한 번
        self.assertEqual(api.calls[-1], "영풍")                            # 끝에 — 다른 회사 검색을 다 한 뒤
        self.assertEqual(waits.count(w.RETRY_WAIT), 1)
        yp = next(s for s in doc["sites"] if s["name"] == "㈜영풍석포제련소")
        self.assertEqual(yp["lastSeen"], doc["generatedAt"])               # 다시 물어 읽은 회사도 그대로 처리

    def test_still_failing_or_not_transient_or_out_of_time(self):
        doc = w.run(CFG_SMALL, now=self.t, previous=self.first, key="k", get=Api(world(self.t), down={"영풍"}), sleep=lambda s: None)
        chk = doc["checks"][0]
        self.assertEqual((doc["status"], chk["retried"], chk["recovered"]), ("partial", 1, 0))
        self.assertIn("영풍(ReadTimeout, 30초 뒤 다시 물어도 ReadTimeout)", chk["error"])
        self.assertEqual(next(s for s in doc["sites"] if s["name"] == "㈜영풍석포제련소").get("missingRuns", 0), 0)
        # 호출 제한(HTTP 429)·열쇠 오류는 다시 묻지 않는다
        base = Api(world(self.t))
        calls = []

        def limited(url, params=None, timeout=None):
            calls.append(params.get("factManageNm"))
            return R(429, "") if params.get("factManageNm") == "영풍" else base(url, params=params, timeout=timeout)
        doc = w.run(CFG_SMALL, now=self.t, previous=self.first, key="k", get=limited, sleep=lambda s: None)
        self.assertEqual((calls.count("영풍"), doc["checks"][0].get("retried")), (2, None))
        self.assertIn("영풍(HTTP 429)", doc["checks"][0]["error"])
        self.assertFalse(w.transient("코드 30") or w.transient("결과 코드 22") or w.transient("실행 시간 한도 — 다음 실행에"))
        self.assertTrue(w.transient("코드 05") and w.transient("HTTP 502") and w.transient("ConnectionError") and w.transient("비JSON 응답"))
        # 실행 시간 한도에 가까우면 끝 다시 묻기를 하지 않는다(검색 한 번에 110초)
        clock = {"t": 0}
        api = Api(world(self.t), down={"영풍"})

        def slow(url, params=None, timeout=None):
            clock["t"] += 110
            return api(url, params=params, timeout=timeout)
        doc = w.run(CFG_SMALL, now=self.t, previous=self.first, key="k", get=slow, sleep=lambda s: None, clock=lambda: clock["t"])
        self.assertEqual((api.calls.count("영풍"), doc["checks"][0].get("retried")), (2, None))


class UnreachableStopTest(unittest.TestCase):
    """12-19: 전체 실패 실행 7번이 모두 첫 검색부터 30개 다 ConnectTimeout으로 6분(실행 시간 한도)을 다 썼다 — 앞 4개가 연결 실패면 멈춘다."""

    def test_four_connect_failures_with_no_success_stop_the_run(self):
        calls = []
        Timeout = type("ConnectTimeout", (Exception,), {})

        def down(url, params=None, timeout=None):
            calls.append(params.get("factManageNm"))
            raise Timeout("x")
        total = sum(len(c["terms"]) for c in CFG["companies"])
        doc = w.run(CFG, now=T0, previous=None, key="k", get=down, sleep=lambda s: None)
        self.assertEqual(doc["status"], "failed")
        self.assertEqual(len(calls), w.UNREACHABLE_STOP * 2)          # 검색어 4개 × (1번 + 3초 뒤 1번), 끝 다시 묻기 없음
        err = doc["checks"][0]["error"]
        self.assertTrue(err.startswith(f"이 실행에서 원천에 연결 안 됨 — 처음 검색 4개 모두 연결 실패, 남은 {total - 4}개는 묻지 않고 멈춤"), err)
        self.assertNotIn("이번 실행 멈춤", err)

    def test_a_success_first_keeps_asking_every_term(self):
        calls = []
        Timeout = type("ConnectTimeout", (Exception,), {})
        api = Api(world(T0))
        first = CFG["companies"][0]["terms"][0]

        def flaky(url, params=None, timeout=None):
            calls.append(params.get("factManageNm"))
            if params.get("factManageNm") != first:
                raise Timeout("x")
            return api(url, params=params, timeout=timeout)
        total = sum(len(c["terms"]) for c in CFG["companies"])
        doc = w.run(CFG, now=T0, previous=None, key="k", get=flaky, sleep=lambda s: None, clock=lambda: 0)
        self.assertEqual(len(set(calls)), total)                       # 하나라도 됐으면 실행기 탓이 아니다 — 다 묻는다
        self.assertNotIn("연결 안 됨", doc["checks"][0].get("error", ""))


class TierCapTest(unittest.TestCase):
    """11-08 기자 판정: 굴뚝 항목 16건 모두 킬('실시간 초과 값만으로는 애매'·정기보수·'뒷받침할 증거가 없음') — 실시간 신호만으로 A 없음,
    배출구 하나하나의 신호는 C, 남는 B는 사업장 가동 중단·새 배출구·새 사업장·사업장 오래 빠짐·하루 넘게 1.5배 넘는 초과."""

    def run_exceed(self, values):
        doc, out = series(2), []
        for i, v in enumerate(values):
            t = T0 + dt.timedelta(hours=6 + 3 * i)
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(world(t, dangjin=(v, 8.0, 0.1))), sleep=lambda s: None)
            out.append([(e["kind"], e["tier"]) for e in doc["events"] if "배출허용기준" in e["kind"] and e["detectedAt"] == doc["generatedAt"]])
        return doc, out

    def test_exceedance_is_C_and_a_day_long_strong_one_is_B(self):
        doc, out = self.run_exceed([150.0, 160.0] + [230.0] * 6)          # 기준 140: 처음·지속은 C, 8번째(약 하루)에 1.6배 → B
        self.assertEqual(out[0], [("배출허용기준 초과(측정값)", "C")])
        self.assertEqual(out[1], [("배출허용기준 초과 지속", "C")])
        self.assertEqual(out[2:7], [[]] * 5)
        self.assertEqual(out[7], [("배출허용기준 장기 초과", "B")])
        long = next(e for e in doc["events"] if e["kind"] == "배출허용기준 장기 초과")
        self.assertIn("실행 8번(측정 21시간) 연속 초과(처음 150)", long["text"])   # 12-19: '약 하루' 대신 첫 초과 측정부터 실제 시간
        self.assertEqual(w.span_text("2026-12-19 01:30", "2026-12-19 20:00"), "측정 18.5시간")
        self.assertEqual(w.span_text("", "2026-12-19 20:00"), "약 하루")
        self.assertIn("초과 판정·행정처분은 한국환경공단·관할 지자체 확인", long["text"])
        self.assertEqual(next(e for e in doc["events"] if e["kind"] == "배출허용기준 초과 지속")["tierWas"], "A")
        _, weak = self.run_exceed([150.0] * 8)                              # 1.07배로 하루 → C
        self.assertEqual(weak[7], [("배출허용기준 장기 초과", "C")])

    def test_long_exceedance_line_tells_what_came_after_12_20(self):
        # 12-20 운영: 포스코 포항 14·15번 장기 초과 B는 12-19 23:00 측정 글 그대로라 12-20 11:00에도 넘는지(76.87) 그 줄만으론 몰랐다
        doc, _ = self.run_exceed([150.0, 160.0] + [230.0] * 6)
        long = lambda d: next(e for e in d["events"] if e["kind"] == "배출허용기준 장기 초과")
        self.assertNotIn(" — 이후 ", long(doc)["text"])                       # 알린 그 실행엔 꼬리말 없음
        for i, v in enumerate([240.0, 250.0], start=8):
            t = T0 + dt.timedelta(hours=6 + 3 * i)
            doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(world(t, dangjin=(v, 8.0, 0.1))), sleep=lambda s: None)
        text = long(doc)["text"]
        self.assertEqual(text.count(" — 이후 "), 1, text)
        self.assertRegex(text, r" — 이후 계속 초과\(마지막 측정 \d\d-\d\d \d\d:\d\d 250 · 실행 10번·측정 27시간\) · 실시간 자동측정 값")
        t = T0 + dt.timedelta(hours=6 + 3 * 10)
        doc = w.run(CFG_SMALL, now=t + dt.timedelta(minutes=20), previous=doc, key="k", get=Api(world(t, dangjin=(100.0, 8.0, 0.1))), sleep=lambda s: None)
        text = long(doc)["text"]
        self.assertEqual(text.count(" — 이후 "), 1, text)
        self.assertRegex(text, r" — 이후 기준 안\(마지막 초과 측정 \d\d-\d\d \d\d:\d\d 250\) · 실시간")
        self.assertIn("실행 8번(측정 21시간) 연속 초과(처음 150)", text)       # 알린 글은 그대로

    def test_long_exceedance_after_restart_does_not_say_startup_value(self):
        # 11-22 운영: LG화학 52번 — 재가동 직후 처음 넘은 뒤 하루 내내 넘었는데 장기 초과 B에도 '가동 개시 직후 값일 수 있음'이 붙었다
        stored = {"id": "stk:exceedlong:x", "kind": "배출허용기준 장기 초과", "tier": "B",
                  "text": "52번 일산화탄소 … 실행 8번(약 하루) 연속 초과(처음 626.38)" + w.RESTART_NOTE + " · 실시간 자동측정 값(확정 전)."}
        two = {"id": "stk:exceed2:x", "kind": "배출허용기준 초과 지속", "tier": "C", "text": "…" + w.RESTART_NOTE}
        w.fix_long_restart_notes([stored, two])
        self.assertNotIn("가동 개시 직후 값일 수 있음", stored["text"])
        self.assertIn("처음 넘은 값은 '가동중지'·멈춤이던 배출구가 다시 값을 보낸 직후였다(그 뒤로 계속 넘음) · 실시간", stored["text"])
        # 12-20: 꼬리말에 '약 하루'를 다시 적지 않는다 — 기간은 앞의 '실행 8번(측정 N시간)'이 실제 시간으로 적는다(#2244)
        self.assertNotIn("약 하루", w.LONG_RESTART_NOTE)
        self.assertIn("가동 개시 직후 값일 수 있음", two["text"])          # 처음·지속(2번) 줄은 그대로

    def test_stored_long_exceedance_gets_the_measured_span_12_20(self):
        # 12-20 운영: #2244 전에 저장된 포스코 포항 15번 줄은 '실행 8번(약 하루)', 바로 위 14번 줄은 '실행 8번(측정 19시간)'
        stored = {"id": "stk:exceedlong:p:15", "kind": "배출허용기준 장기 초과", "tier": "B",
                  "text": "㈜포스코 포항제철소 배출구 15번 황산화물 측정값 188.56이 배출허용기준 42를 넘음(기준의 4.5배, 측정 2026-12-19 20:00)"
                          " — 2026-12-19 01:30 측정부터 이 감시의 실행 8번(약 하루) 연속 초과(처음 47.11)"
                          + w.OLD_LONG_RESTART_NOTE + " · 실시간 자동측정 값(확정 전)."}
        odd = {"id": "stk:exceedlong:q", "kind": "배출허용기준 장기 초과", "tier": "B",
               "text": "배출구 3번 … — 측정 시각 없이 이 감시의 실행 8번(약 하루) 연속 초과"}
        w.fix_long_restart_notes([stored, odd])
        self.assertIn("실행 8번(측정 18.5시간) 연속 초과(처음 47.11)", stored["text"])
        self.assertNotIn("약 하루", stored["text"])
        self.assertIn("(그 뒤로 계속 넘음) · 실시간", stored["text"])
        self.assertIn("실행 8번(약 하루)", odd["text"])                      # 시각을 못 읽으면 그대로
        again = dict(stored)
        w.fix_long_restart_notes([again])
        self.assertEqual(again["text"], stored["text"])                    # 두 번 돌려도 같다

    def test_stored_exceed_lines_get_the_current_josa_12_20(self):
        # 12-20 화면: #2187 전에 저장된 줄 '85.09이 배출허용기준 14을'·'134.54이 배출허용기준 42을'
        ev = [{"id": "a", "kind": "배출허용기준 초과(측정값)", "text": "광양 배출구 83번 먼지 측정값 85.09이 배출허용기준 14을 넘음(기준의 6.1배)"},
              {"id": "b", "kind": "배출허용기준 초과 지속", "text": "포항 배출구 14번 황산화물 측정값 134.54이 배출허용기준 42을 넘음(기준의 3.2배)"},
              {"id": "c", "kind": "배출허용기준 장기 초과", "text": "측정값 108.37이 배출허용기준 42를 넘음"},
              {"id": "d", "kind": "배출구 오래 멈춤", "text": "측정값 85.09이 배출허용기준 14을 넘음"}]
        w.fix_stored_josa(ev)
        self.assertIn("측정값 85.09가 배출허용기준 14를 넘음", ev[0]["text"])
        self.assertIn("측정값 134.54가 배출허용기준 42를 넘음", ev[1]["text"])
        self.assertEqual(ev[2]["text"], "측정값 108.37이 배출허용기준 42를 넘음")    # 이미 맞는 줄은 그대로
        self.assertIn("85.09이", ev[3]["text"])                                   # 초과 줄이 아니면 손대지 않음
        self.assertEqual(w.num_josa("10", "을를"), "10을")

    def test_stored_events_are_capped_and_keep_the_old_tier(self):
        ev = [{"id": "a", "kind": "배출허용기준 초과 지속", "tier": "A"}, {"id": "b", "kind": "배출구 오래 멈춤", "tier": "B"},
              {"id": "c", "kind": "사업장 가동 중단 신호", "tier": "A"}, {"id": "d", "kind": "새 배출구", "tier": "A"},
              {"id": "e", "kind": "새 사업장(굴뚝 측정)", "tier": "A"}, {"id": "f", "kind": "배출구 목록에서 빠짐", "tier": "C"},
              {"id": "g", "kind": "사업장 오래 빠짐(굴뚝 측정)", "tier": "B"}]
        w.cap_tiers(ev)
        self.assertEqual([(e["tier"], e.get("tierWas")) for e in ev],
                         [("C", "A"), ("C", "B"), ("B", "A"), ("B", "A"), ("B", "A"), ("C", None), ("B", None)])
        w.cap_tiers(ev)  # 두 번 해도 처음 등급을 지킨다
        self.assertEqual(ev[0]["tierWas"], "A")

    def test_no_A_from_realtime_signals_in_a_run(self):
        doc, _ = self.run_exceed([150.0, 160.0, 155.0])
        self.assertFalse([e for e in doc["events"] if e["tier"] == "A"])


if __name__ == "__main__":
    unittest.main()


class SiteJosa(unittest.TestCase):
    def test_subject_particle_follows_the_last_letter(self):
        # 11-29 운영: '고려아연㈜온산제련소이 굴뚝 자동측정 목록에서 2번 연속 빠짐'
        self.assertEqual([w.site_josa(n) for n in ("고려아연㈜온산제련소", "㈜포스코 광양제철소", "기아㈜화성공장", "현대제철㈜", "동국제강(주)", "LS MnM")],
                         ["고려아연㈜온산제련소가", "㈜포스코 광양제철소가", "기아㈜화성공장이", "현대제철㈜가", "동국제강(주)가", "LS MnM이(가)"])


class SourceOutage(unittest.TestCase):
    """11-29 운영: 11-27 21:20 실행부터 검색 30/30이 정상 응답인데 0줄 — 사업장 64곳이 한꺼번에 '목록에서 빠짐' C로 쌓였고
    평일 일하는 시간·사흘이 지나면 B로 쏟아질 참이었다."""

    def test_all_sites_vanishing_at_once_is_a_source_outage_not_closures(self):
        mon = dt.datetime(2026, 11, 2, 7, 0, tzinfo=KST)
        doc = series(8, start=mon)
        last = doc["generatedAt"]
        # 끊기기 전 규칙이 남긴 빠짐(밤 C) — 끊긴 뒤 생긴 것
        sid = next(s["id"] for s in doc["sites"] if s["name"] == "㈜포스코 광양제철소")
        doc["events"].append({"id": f"stk:sitegone:{sid}:2026-11-03", "kind": "사업장 목록에서 빠짐(굴뚝 측정)", "tier": "C", "company": "포스코",
                              "site": "㈜포스코 광양제철소", "detectedAt": (mon + dt.timedelta(hours=26)).isoformat(timespec="seconds"), "text": "빠짐"})
        for k in range(12):   # 화 09:00부터 3시간마다 36시간(평일 일하는 시간 포함) — 모든 검색이 0줄
            t = mon + dt.timedelta(hours=26 + 3 * k)
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api([]), sleep=lambda s: None)
        gone = [e for e in doc["events"] if e["id"].startswith(("stk:sitegone:", "stk:longsitegone:"))]
        self.assertEqual([(e["tier"], w.OUTAGE_MARK in e["text"]) for e in gone], [("C", True)])   # 새 빠짐 없음, 남은 것엔 끊김 표시
        self.assertEqual((doc["status"], doc["checks"][0]["status"]), ("partial", "failed"))   # 저장은 한다(failed는 main이 안 올린다)
        self.assertIn("원천 자료 끊김 의심", doc["checks"][0]["error"])
        self.assertIn("이름 없이 조회해도 0줄(전체 0) — 원천 전체가 비어 있음(제공기관 장애·점검 의심)", doc["checks"][0]["error"])
        self.assertTrue(all(s.get("missingRuns", 0) == 0 for s in doc["sites"]))
        self.assertTrue(all(s["lastSeen"] <= last for s in doc["sites"]))
        # 다시 들어오면 평소대로 — 빠짐이 한꺼번에 B로 뜨지 않는다
        t = mon + dt.timedelta(hours=26 + 36)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t)), sleep=lambda s: None)
        self.assertEqual(doc["status"], "complete")
        self.assertEqual([e for e in doc["events"] if e["id"].startswith(("stk:sitegone:", "stk:longsitegone:")) and e["tier"] != "C"], [])

    def test_outage_probe_tells_a_renamed_search_field_from_an_empty_source(self):
        # 11-29: 이름 검색은 0줄인데 이름 없이는 줄이 오면 검색 칸이 바뀐 것 — 끊김 의심 줄에 한 번만 확인 조회한 결과를 적는다(줄 수만)
        mon = dt.datetime(2026, 11, 2, 7, 0, tzinfo=KST)
        doc = series(8, start=mon)
        t = mon + dt.timedelta(hours=26)
        api = Api([], unfiltered=world(t))
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=api, sleep=lambda s: None)
        err = doc["checks"][0]["error"]
        self.assertIn(f"이름 없이 조회하면 줄이 온다(전체 {len(world(t))}줄) — 사업장 이름 검색 칸(factManageNm)이 바뀐 것으로 의심", err)
        self.assertNotIn("포스코", err)   # 사업장 이름은 안 남긴다
        self.assertEqual(api.calls.count(None), 1)   # 확인 조회는 한 번
        self.assertEqual(w.probe_total("k", get=lambda *a, **k: (_ for _ in ()).throw(type("ConnectTimeout", (Exception,), {})("x"))), "이름 없이 확인 조회 실패(ConnectTimeout)")

    def test_outage_probe_without_injected_get_uses_requests(self):
        # #1216 첫 운영 실행(11-29 18:24): main은 get 없이 run을 부른다 — 확인 조회가 requests를 못 찾아 NameError로 멈췄다
        import types
        seen = []
        fake = types.SimpleNamespace(get=lambda url, params=None, timeout=None: seen.append(params) or R(200, json.dumps({"response": {"body": {"items": [], "totalCount": 0}}})))
        old = sys.modules.get("requests")
        sys.modules["requests"] = fake
        try:
            self.assertIn("이름 없이 조회해도 0줄(전체 0)", w.probe_total("k"))
        finally:
            if old is None:
                sys.modules.pop("requests", None)
            else:
                sys.modules["requests"] = old
        self.assertEqual(seen[0]["numOfRows"], 1)

    def test_one_site_missing_is_still_counted(self):
        # 사업장 하나만 빠진 것은 끊김이 아니다(4곳 중 3곳 보임)
        mon = dt.datetime(2026, 11, 2, 7, 0, tzinfo=KST)
        doc = series(8, start=mon)
        for k in range(2):
            t = mon + dt.timedelta(hours=24 + 3 * k)
            doc = w.run(CFG_SMALL, now=t, previous=doc, key="k",
                        get=Api([x for x in world(t) if x["fact_manage_nm"] != "㈜영풍석포제련소"]), sleep=lambda s: None)
        self.assertEqual(doc["status"], "complete")
        gone = [e for e in doc["events"] if e["kind"].startswith("사업장 목록에서 빠짐")]
        self.assertEqual([(e["site"], w.OUTAGE_MARK in e["text"]) for e in gone], [("㈜영풍석포제련소", False)])   # 빠짐은 그대로 센다(등급 상한은 TierCapTest)
        self.assertTrue(gone[0]["text"].startswith("㈜영풍석포제련소가 굴뚝 자동측정 목록에서"), gone[0]["text"])


class SettleStoredGone(unittest.TestCase):
    def test_gone_events_of_sites_and_stacks_already_back_are_marked(self):
        # 11-02 운영: 일요일에 C로 뜬 동국제강 포항 '빠짐'이 월요일에 다시 측정됐는데도 표시가 없었다(이미 C면 손대지 않던 규칙)
        doc = series(8)
        sid = next(s["id"] for s in doc["sites"] if s["name"] == "㈜영풍석포제련소")
        code = next(iter(next(s for s in doc["sites"] if s["id"] == sid)["stacks"]))
        doc["events"] = [{"id": f"stk:sitegone:{sid}", "kind": "사업장 목록에서 빠짐(굴뚝 측정)", "tier": "C", "company": "영풍", "site": "x",
                          "detectedAt": "2026-11-01T09:13:00+09:00", "text": "빠짐"},
                         {"id": f"stk:gone:{sid}:{code}:2026-11-01", "kind": "배출구 목록에서 빠짐", "tier": "C", "company": "영풍", "site": "x",
                          "detectedAt": "2026-11-01T04:22:00+09:00", "text": "빠짐"}]
        t = T0 + dt.timedelta(hours=24)
        doc = w.run(CFG_SMALL, now=t, previous=doc, key="k", get=Api(world(t)), sleep=lambda s: None)
        texts = {e["id"]: e["text"] for e in doc["events"] if e["id"].startswith(("stk:sitegone:", "stk:gone:"))}
        self.assertTrue(all("이후 다시 나타남" in v for v in texts.values()), texts)
        doc = w.run(CFG_SMALL, now=t + dt.timedelta(hours=3), previous=doc, key="k", get=Api(world(t + dt.timedelta(hours=3))), sleep=lambda s: None)
        self.assertTrue(all(e["text"].count("다시 나타남") == 1 for e in doc["events"] if e["id"].startswith(("stk:sitegone:", "stk:gone:"))))


class RunGap(unittest.TestCase):
    """실행이 몰리면(Cloudflare 요청 뒤 늦게 온 GitHub 예약·push) 몇 분 만에 '2번 연속 빠짐'이 된다 — 100분 안 실행은 건너뛴다."""

    def test_runs_closer_than_the_gap_are_skipped(self):
        now = dt.datetime(2026, 11, 2, 10, 13, tzinfo=KST)
        self.assertEqual(w.too_soon({"generatedAt": "2026-11-02T09:20:31+09:00"}, now), 52)
        self.assertIsNone(w.too_soon({"generatedAt": "2026-11-02T07:11:00+09:00"}, now))   # 3시간 전: 실행
        self.assertIsNone(w.too_soon({"generatedAt": "2026-11-01T22:11:41+00:00"}, now))   # UTC 표기(07:11 KST)
        self.assertIsNone(w.too_soon(None, now))                                           # 첫 실행
        self.assertIsNone(w.too_soon({"generatedAt": "bad"}, now))
        self.assertIsNone(w.too_soon({"generatedAt": "2026-11-02T11:00:00+09:00"}, now))   # 미래 시각(시계 차이)은 막지 않음

    def test_a_push_run_does_not_push_the_next_scheduled_slot_away(self):
        # 11-03: 13:47 push 실행 → 15:20 정기 실행이 100분 문턱에 걸릴 뻔 — 직전이 push면 정기·수동 실행은 45분이면 돈다
        self.assertEqual(w.gap_for({"trigger": "push"}, "workflow_dispatch"), w.PUSH_GAP_MINUTES)
        self.assertEqual(w.gap_for({"trigger": "push"}, "schedule"), w.PUSH_GAP_MINUTES)
        self.assertEqual(w.gap_for({"trigger": "push"}, "push"), w.MIN_GAP_MINUTES)        # push 둘은 그대로 100분
        self.assertEqual(w.gap_for({"trigger": "workflow_dispatch"}, "workflow_dispatch"), w.MIN_GAP_MINUTES)
        self.assertEqual(w.gap_for({}, "schedule"), w.MIN_GAP_MINUTES)
        prev = {"generatedAt": "2026-11-03T13:47:00+09:00", "trigger": "push"}
        now = dt.datetime(2026, 11, 3, 15, 20, tzinfo=KST)
        self.assertIsNone(w.too_soon(prev, now, w.gap_for(prev, "workflow_dispatch")))   # 93분 — 돈다
        self.assertEqual(w.too_soon(prev, now, w.gap_for(prev, "push")), 93)

    def test_gap_is_shorter_than_the_three_hour_slot(self):
        self.assertLess(w.MIN_GAP_MINUTES, 180)
        self.assertGreater(w.MIN_GAP_MINUTES, 60)


class LaterResumeNote(unittest.TestCase):
    """12-19 운영: 동국제강 12-18 17:00 B '배출구 5개 중 3개(7·11·9번) 멈춤' 뒤 21:20 11번 '가동중지 해제'(C)만 나고
    B 줄은 셋 다 멈춘 것으로 남았다 — B 줄 끝에 뒤에 돌아온 배출구를 적는다."""

    def test_down_line_names_stacks_that_came_back_12_19(self):
        sid = "동국제강:동국제강(주)"
        down = {"id": f"stk:down:{sid}:2026-12-18", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-12-18T17:00:00+09:00",
                "text": "동국제강㈜: 평소 움직이던 배출구 5개 중 3개가 3번 연속 평소의 10% 아래 — 7번(평소 30.1→최근 0.0, 측정 2026-12-18 15:30, 멈춤 12-18 08:30부터), "
                        "11번(평소 21.8→최근 0.0, 측정 2026-12-18 15:30, 멈춤 12-14 17:00부터), 9번(평소 18.1→최근 1.6, 측정 2026-12-18 15:30, 멈춤 12-14 08:00부터)"
                        " · 설비 정지·정비·측정기 점검일 수 있음(회사 확인)"}
        before = {"id": f"stk:resume:{sid}:2026-12-18:11", "kind": "배출구 가동중지 해제", "tier": "C", "detectedAt": "2026-12-18T09:47:00+09:00",
                  "text": "동국제강㈜: '가동중지'였던 배출구 1개가 다시 측정값을 보냄 — 11번('가동중지', 처음 본 측정 12-14 17:00 → 지금 3.1)"}
        after = {"id": f"stk:resume:{sid}:2026-12-18:11", "kind": "배출구 가동중지 해제", "tier": "C", "detectedAt": "2026-12-18T21:20:00+09:00",
                 "text": "동국제강㈜: '가동중지'였던 배출구 1개가 다시 측정값을 보냄 — 11번('가동중지', 처음 본 측정 12-14 17:00 → 지금 35.58)"}
        other = {"id": "stk:resume:동국제강:동국제강(주)인천공장:2026-12-18:7", "kind": "배출구 가동중지 해제", "tier": "C",
                 "detectedAt": "2026-12-18T22:00:00+09:00", "text": "x: '가동중지'였던 배출구 1개가 다시 측정값을 보냄 — 7번('가동중지', 처음 본 측정 12-14 17:00 → 지금 5)"}
        ev = [down, before, after, other]
        w.note_later_resumes(ev)
        self.assertEqual(down["tier"], "B")
        self.assertTrue(down["text"].endswith(" — 이후 다시 값: 11번(12-18 21:20) · 아직 멈춤 2개(이 감시가 본 범위)"), down["text"])
        w.note_later_resumes(ev)   # 다시 돌려도 꼬리말 하나
        self.assertEqual(down["text"].count("이후 다시 값"), 1)
        up = {"id": f"stk:up:{sid}:2026-12-19", "kind": "사업장 재가동 신호", "tier": "C", "detectedAt": "2026-12-19T03:20:00+09:00",
              "text": "동국제강㈜: 멈췄던 배출구 3개 중 2개 측정값이 평소 수준으로 돌아옴 — 7번(평소 30.1→지금 28), 9번(평소 18.1→지금 17) · 지금 멈춤이 이어지는 배출구 없음"}
        ev.append(up)
        w.note_later_resumes(ev)
        self.assertTrue(down["text"].endswith(" — 이후 다시 값: 7번(12-19 03:20) · 11번(12-18 21:20) · 9번(12-19 03:20) · 멈춘 배출구 모두 다시 값"), down["text"])
        # 다른 꼬리말이 뒤에 붙어도 이 대목은 하나만(반복·짧은 멈춤 처리와 함께 돌려도)
        down["text"] += " — 12-19 03:20 재가동 신호(평소 수준) — 짧은 멈춤이라 C로 바로잡음"
        w.retier_repeat_downs(ev)
        w.note_later_resumes(ev)
        self.assertEqual(down["text"].count("이후 다시 값"), 1)
        self.assertTrue(down["text"].endswith("멈춘 배출구 모두 다시 값"), down["text"])
        self.assertIn("짧은 멈춤이라 C로 바로잡음", down["text"])

    def test_new_part_back_soon_is_c_12_24(self):
        # 12-24 운영: 두산에너빌리티 12-23 15:20 B — 30번·25번은 12-22에 먼저 알린 멈춤, 새로 멈춘 31번(12-23 08:00부터)은 17:00에 다시 값
        sid = "두산에너빌리티:두산에너빌리티(주)"
        first = {"id": f"stk:down:{sid}:2026-12-22", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-12-22T18:20:00+09:00",
                 "text": "두산에너빌리티(주): 평소 움직이던 배출구 6개 중 2개가 3번 연속 평소의 10% 아래 — 30번(평소 124.8→최근 0.0, 측정 2026-12-22 17:00, "
                         "멈춤 12-07 08:00부터), 25번(평소 60.7→최근 0.0, 측정 2026-12-22 17:00, 멈춤 12-21 20:00부터)"}
        body = ("두산에너빌리티(주): 평소 움직이던 배출구 6개 중 3개가 3번 연속 평소의 10% 아래 — 30번(평소 124.8→최근 0.0, 측정 2026-12-23 14:00, "
                "멈춤 12-07 08:00부터), 31번(평소 98.1→최근 0.0, 측정 2026-12-23 14:00, 멈춤 12-23 08:00부터), 25번(평소 60.7→최근 0.0, "
                "측정 2026-12-23 14:00, 멈춤 12-21 20:00부터) · 설비 정지·정비·측정기 점검일 수 있음(회사 확인)")
        second = {"id": f"stk:down:{sid}:2026-12-23", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-12-23T15:20:00+09:00", "text": body}
        sites = {sid: {"stacks": {"31": {"stopLog": [["2026-12-23 08:00", "2026-12-23 17:00"]]}}}}
        ev = [first, second]
        for _ in range(3):   # 감시 실행마다 같은 순서로 다시 돈다 — 꼬리말은 하나씩
            w.retier_repeat_downs(ev)
            w.note_later_resumes(ev, sites)
            w.retier_new_part_back(ev)
        self.assertEqual((first["tier"], second["tier"]), ("B", "C"))
        t = second["text"]
        for part in ("앞서 알린 멈춤 다시 적힘", "새로 멈춘 배출구 31번", "이후 다시 값: 31번(12-23 17:00)", w.NEW_PART_BACK_NOTE):
            self.assertEqual(t.count(part), 1, t)
        self.assertIn(f"{w.NEW_PART_BACK_NOTE}(가장 긴 9시간)", t)
        # 새로 멈춘 배출구가 아직 멈춰 있거나, 하루 넘게 지나서야 돌아왔거나, 사흘 넘게 멈췄던 것이면 B 그대로
        for stop_log in ([], [["2026-12-23 08:00", "2026-12-24 17:00"]]):
            second.update(tier="B", text=body)
            sites[sid]["stacks"]["31"]["stopLog"] = stop_log
            w.retier_repeat_downs(ev)
            w.note_later_resumes(ev, sites)
            w.retier_new_part_back(ev)
            self.assertEqual(second["tier"], "B", second["text"])
        long_body = body.replace("멈춤 12-23 08:00부터", "멈춤 12-19 08:00부터")
        second.update(tier="B", text=long_body)
        sites[sid]["stacks"]["31"]["stopLog"] = [["2026-12-19 08:00", "2026-12-23 17:00"]]
        w.retier_repeat_downs(ev)
        w.note_later_resumes(ev, sites)
        w.retier_new_part_back(ev)
        self.assertEqual(second["tier"], "B", second["text"])

    def test_stack_back_by_number_without_event_is_read_from_stop_log_12_19(self):
        # 12-19 21:31 운영: 동국제강 인천 9번(평소 18.1→1.6, 12-14 08:00부터)은 '가동중지' 신고가 아니라 해제 이벤트 없이 숫자로 돌아왔는데
        # B 줄은 '아직 멈춤 2개'로 남았다 — 멈춤 기록(stopLog)에 그 멈춤이 끝났으면 돌아온 것으로 적는다
        sid = "동국제강:동국제강(주)"
        text = ("동국제강㈜: 평소 움직이던 배출구 5개 중 3개가 3번 연속 평소의 10% 아래 — 7번(평소 30.1→최근 0.0, 측정 2026-12-18 15:30, 멈춤 12-18 08:30부터), "
                "11번(평소 21.8→최근 0.0, 측정 2026-12-18 15:30, 멈춤 12-14 17:00부터), 9번(평소 18.1→최근 1.6, 측정 2026-12-18 15:30, 멈춤 12-14 08:00부터)")
        down = {"id": f"stk:down:{sid}:2026-12-18", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-12-18T17:00:00+09:00", "text": text}
        after = {"id": f"stk:resume:{sid}:2026-12-18:11", "kind": "배출구 가동중지 해제", "tier": "C", "detectedAt": "2026-12-18T21:20:00+09:00",
                 "text": "동국제강㈜: '가동중지'였던 배출구 1개가 다시 측정값을 보냄 — 11번('가동중지', 처음 본 측정 12-14 17:00 → 지금 35.58)"}
        sites = {sid: {"id": sid, "stacks": {
            "9": {"stopLog": [["2026-12-08 08:00", "2026-12-11 17:00"], ["2026-12-14 08:00", "2026-12-19 05:00"]]},   # 이번 멈춤이 끝남
            "7": {"stoppedSince": "2026-12-18 08:30", "stopLog": [["2026-12-10 11:00", "2026-12-13 02:00"]]}}}}            # 앞선 멈춤만 — 아직 멈춤
        w.note_later_resumes([down, after], sites)
        self.assertTrue(down["text"].endswith(" — 이후 다시 값: 11번(12-18 21:20) · 9번(12-19 05:00) · 아직 멈춤 1개(이 감시가 본 범위)"), down["text"])
        # 줄보다 먼저 끝난 멈춤 기록(같은 시작이라도)은 세지 않는다
        down["text"] = text
        sites[sid]["stacks"]["9"]["stopLog"][-1] = ["2026-12-14 08:00", "2026-12-18 11:00"]
        w.note_later_resumes([down, after], sites)
        self.assertTrue(down["text"].endswith(" — 이후 다시 값: 11번(12-18 21:20) · 아직 멈춤 2개(이 감시가 본 범위)"), down["text"])


    def test_back_time_prefers_measurement_over_event_time_12_19(self):
        # 12-19 radar_today: OCI 군산 '이후 다시 값: 3번(12-19 12:52)' — 12:52는 재가동 이벤트를 본 감시 실행 시각이지 측정 시각이 아니다
        sid = "OCI:오씨아이주식회사군산공장"
        text = "오씨아이 주식회사 군산공장: 평소 움직이던 배출구 3개 중 2개가 3번 연속 평소의 10% 아래 — 3번(평소 475.8→최근 9.72, 측정 2026-12-18 23:00, 멈춤 12-15 11:00부터)"
        down = {"id": f"stk:down:{sid}:2026-12-19", "kind": "사업장 가동 중단 신호", "tier": "B", "detectedAt": "2026-12-19T00:21:00+09:00", "text": text}
        up = {"id": f"stk:up:{sid}:2026-12-19", "kind": "사업장 재가동 신호", "tier": "B", "detectedAt": "2026-12-19T12:52:00+09:00",
              "text": "오씨아이 주식회사 군산공장: 멈췄던 배출구가 돌아옴 — 3번(평소 475.8)"}
        sites = {sid: {"stacks": {"3": {"stopLog": [["2026-12-15 11:00", "2026-12-19 11:00"]]}}}}
        w.note_later_resumes([down, up], sites)
        self.assertTrue(down["text"].endswith(" — 이후 다시 값: 3번(12-19 11:00) · 멈춘 배출구 모두 다시 값"), down["text"])
        down["text"] = text   # 멈춤 기록이 없으면 이벤트 시각 그대로
        w.note_later_resumes([down, up], {})
        self.assertTrue(down["text"].endswith(" — 이후 다시 값: 3번(12-19 12:52) · 멈춘 배출구 모두 다시 값"), down["text"])

class SiteAreaInLine(unittest.TestCase):
    """12-19 radar_today: 동국제강 '동국제강㈜: 평소 움직이던 배출구 5개 중 3개…' B 줄이 인천 사업장인데 이름에 자리가 없어
    포항공장 화재 기사(12-11)가 앞선 보도로 붙었다 — 자리 낱말 없는 이름 뒤에 지역 칸을 붙인다."""

    def test_area_after_bare_company_name_12_19(self):
        t = "동국제강㈜: 평소 움직이던 배출구 5개 중 3개가 3번 연속 평소의 10% 아래"
        self.assertEqual(w.with_area(t, "동국제강㈜", "인천광역시"), "동국제강㈜(인천광역시): 평소 움직이던 배출구 5개 중 3개가 3번 연속 평소의 10% 아래")
        # 이름에 공장·제철소가 있거나 지역이 이미 있으면 그대로, 지역 칸이 비었거나 줄이 이름으로 시작하지 않아도 그대로
        for site, text in (("동국제강㈜ 포항공장", "동국제강㈜ 포항공장: x"), ("㈜포스코 광양제철소", "㈜포스코 광양제철소: x"),
                           ("고려아연㈜온산제련소", "고려아연㈜온산제련소: x")):
            self.assertEqual(w.with_area(text, site, "경상북도"), text)
        self.assertEqual(w.with_area("인천광역시 x㈜: y", "인천광역시 x㈜", "인천광역시"), "인천광역시 x㈜: y")
        self.assertEqual(w.with_area("동국제강㈜: y", "동국제강㈜", None), "동국제강㈜: y")
        self.assertEqual(w.with_area("동국제강㈜(인천광역시) 굴뚝 자동측정 목록에 새로 나타남", "동국제강㈜", "인천광역시"),
                         "동국제강㈜(인천광역시) 굴뚝 자동측정 목록에 새로 나타남")
