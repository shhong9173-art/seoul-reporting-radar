"""국내 무상수리 공지 ↔ 미국 NHTSA 리콜 대조(free_repair_us.py, 11-22): 차종·연식·부품 낱말, 날짜 꼴, 한도, 실패, 등급."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import free_repair_us as u  # noqa: E402
import kr_free_repair as f  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 22, 6, 10, tzinfo=KST)


class Resp:
    def __init__(self, data, status=200):
        self.status_code, self._data = status, data
        self.text = json.dumps(data)

    def json(self):
        return self._data


def item(no, title, model, produced, reason, date="2026-11-20", company="현대차"):
    return {"id": f"grts:{no}", "no": no, "title": title, "model": model, "produced": produced, "reason": reason, "date": date,
            "company": company, "detail": "ok"}


# 11-04 기사 꼴: 팰리세이드 ABS — 미국 리콜이 먼저(값은 시험용)
PALISADE = item("4800", "[현대] 팰리세이드 - ABS 모듈 관련 무상수리", "팰리세이드(LX2)", "2019-03-01 ~ 2022-05-31",
                "ABS 모듈 내부 회로 단락으로 화재 발생 가능성이 확인됨에 따른 무상수리", date="2026-11-04")
ROW = {"NHTSACampaignNumber": "25V900000", "ReportReceivedDate": "05/12/2025", "Component": "SERVICE BRAKES, HYDRAULIC:ANTILOCK/TRACTION CONTROL/ELECTRONIC LIMITED SLIP:CONTROL UNIT/MODULE",
       "Summary": "Hyundai Motor America (Hyundai) is recalling certain 2020-2022 Palisade vehicles. The Anti-lock Brake System (ABS) module may short circuit, which can result in an engine compartment fire.",
       "ModelYear": "2020", "Make": "HYUNDAI", "Model": "PALISADE"}
OTHER = {"NHTSACampaignNumber": "24V100000", "ReportReceivedDate": "10/02/2024", "Component": "AIR BAGS", "Summary": "The passenger air bag may not deploy.",
         "ModelYear": "2020", "Make": "HYUNDAI", "Model": "PALISADE"}


class Api:
    def __init__(self, by=None, fail=(), unknown=()):
        self.by, self.fail, self.unknown, self.calls = by or {}, set(fail), set(unknown), []

    def __call__(self, url, headers=None, timeout=None):
        self.calls.append(url)
        assert url.startswith(u.API) and "Mozilla/5.0 seoul-reporting-radar" in headers["User-Agent"]
        key = next((k for k in self.by if k in url), None)
        if any(k in url for k in self.fail):
            return Resp({}, 503)
        if any(k in url for k in self.unknown):
            return Resp({"Message": "Invalid"}, 400)
        return Resp({"Count": 1, "results": self.by.get(key, [])})


class Parts(unittest.TestCase):
    def test_models_years_parts_and_dates(self):
        self.assertEqual(u.us_models({"model": "싼타페 (MX5), 싼타페 하이브리드 (MX5 HEV)", "title": "[현대] 싼타페 등 2차종 - 도어"}), ("HYUNDAI", ["SANTA FE", "SANTA FE HYBRID"]))
        self.assertEqual(u.us_models({"model": "쏘나타 (DT23)"}), ("HYUNDAI", ["SONATA"]))
        self.assertEqual(u.us_models({"model": "G90(RS4)"}), ("GENESIS", ["G90"]))
        self.assertEqual(u.us_models({"model": "코나 일렉트릭(SX2 EV)"}), ("HYUNDAI", ["KONA ELECTRIC", "KONA"]))
        # 11-22 수입·한국GM 차종: 혼다 미국 생산 차종·한국GM 수출 차종·폭스바겐·아우디 일부
        self.assertEqual(u.us_models({"model": "ACCORD Hybrid (어코드 하이브리드)", "title": "[혼다] 어코드 - 에어백 관련 무상수리"}), ("HONDA", ["ACCORD", "ACCORD HYBRID"]))
        self.assertEqual(u.us_models({"model": "CR-V"}), ("HONDA", ["CR-V"]))
        self.assertEqual(u.us_models({"model": "트레일블레이저"}), ("CHEVROLET", ["TRAILBLAZER"]))
        self.assertEqual(u.us_models({"model": "Q4 40 e-tron, Q4 Sportback 40 e-tron"}), ("AUDI", ["Q4 E-TRON"]))
        self.assertEqual(u.us_models({"model": "ID.4 Pro"}), ("VOLKSWAGEN", ["ID.4"]))
        self.assertIsNone(u.us_models({"model": "SCR-VALVE"}))           # CR-V 낱말 경계
        # 다른 브랜드 공지의 낱말로 엉뚱한 차종을 조회하지 않는다(현대차 공지의 '아틀라스' 배터리 → 폭스바겐 ATLAS 아님)
        self.assertIsNone(u.us_models({"model": "그랜저", "title": "[현대] 그랜저 - 아틀라스 배터리 관련 무상수리", "company": "현대차"}))
        self.assertEqual(u.us_models({"model": "ATLAS", "company": "폭스바겐코리아"}), ("VOLKSWAGEN", ["ATLAS"]))
        for domestic in ("K8(GL3) HEV", "타스만(TK)", "스타리아 (US4 PE)", "레이 (TAM)", "쏠라티", "BMW 740 xDrive", "E 300 4MATIC", "KOLEOS (콜레오스)"):   # 미국 판매 이름 없음·차명 다름
            self.assertIsNone(u.us_models({"model": domestic}), domestic)
        self.assertEqual(u.model_years("2026-01-21 ~ 2026-09-04"), [2026, 2027])
        self.assertEqual(u.model_years("2019-03-01 ~ 2022-05-31"), [2019, 2021, 2022])
        # 12-13: 카니발 2023-11-07~2026-05-28을 2023·2025·2027로 조회하던 것 — 11월 시작은 다음 해 연식부터, 5월 끝은 +1 없음
        self.assertEqual(u.model_years("2023-11-07 ~ 2026-05-28"), [2024, 2025, 2026])
        self.assertEqual(u.model_years("2026-08-13 ~ 2026-09-04"), [2026, 2027])
        self.assertEqual(u.model_years("2026-11-02 ~ 2026-12-20"), [2027])
        self.assertEqual(u.model_years("2024-02-01 ~ 2025-01-31"), [2024, 2025, 2026])
        self.assertEqual(u.model_years(""), [])
        self.assertEqual([p[0] for p in u.domestic_parts(PALISADE)], ["ABS"])
        # 제목의 부품 이름 + 원인 문장(조치 칸은 안 본다)
        radar = item("4885", "[현대] 쏘나타 - 후측방 레이더 관련 무상수리", "쏘나타 (DT23)", "2026-05-22 ~ 2026-07-29", "후측방레이더 내부 수분유입 가능성")
        radar["action"] = "와이어링 점검"
        self.assertEqual([p[0] for p in u.domestic_parts(radar)], ["레이더"])
        self.assertEqual(u.recall_date("05/12/2025"), "2025-12-05")    # 일/월/연
        self.assertEqual(u.recall_date("2025-12-05T00:00:00"), "2025-12-05")
        self.assertIsNone(u.recall_date("31/31/2025"))
        self.assertEqual(u.recall_url("25V900000"), "https://www.nhtsa.gov/recalls?nhtsaId=25V900")

    def test_only_recalls_with_a_strong_part_word_match(self):
        m = u.match_rows([ROW, OTHER, {**ROW, "ModelYear": "2021"}], u.domestic_parts(PALISADE), "2026-11-04")
        self.assertEqual([(x["campaign"], x["received"], x["years"], x["parts"], x["leadDays"]) for x in m], [("25V900000", "2025-12-05", ["2020", "2021"], ["ABS"], 334)])
        door_only = item("4886", "[현대] 싼타페 등 2차종 - 도어 사이드 관련 무상수리", "싼타페", "2026-01-21 ~ 2026-09-04", "도어 오픈 시 소음")
        self.assertEqual(u.match_rows([{**OTHER, "Component": "LATCHES/LOCKS/LINKAGES:DOORS", "Summary": "The rear door may open."}], u.domestic_parts(door_only)), [])   # 약한 낱말(도어)만


class Link(unittest.TestCase):
    def test_link_fills_us_and_classify_raises_to_a_when_us_recall_came_two_months_earlier(self):
        x = dict(PALISADE)
        api = Api({"model=PALISADE": [ROW, OTHER]})
        check = u.link([x], api, NOW, sleep=lambda s: None)
        self.assertEqual((check["calls"], check["checked"], check["linked"]), (3, 1, 1))
        self.assertEqual(x["us"]["status"], "ok")
        self.assertEqual(x["us"]["matches"][0]["campaign"], "25V900000")
        x["units"] = 900
        x["reason"] = "ABS 모듈 내부 회로 단락 가능성이 확인됨에 따른 무상수리"     # 안전 낱말 없음
        self.assertEqual(f.classify(x), ("A", "미국 같은 차종·부품 낱말 리콜 25V900000이 국내 공지보다 334일 앞(같은 결함인지 미확인)"))
        x["units"] = 92000
        self.assertEqual(f.classify(x)[1], "대상 92,000대(1만 대 이상) · 미국 같은 차종·부품 낱말 리콜 25V900000이 국내 공지보다 334일 앞(같은 결함인지 미확인)")
        # 넓은 낱말(브레이크)만 맞은 대조는 화면에만 — A로 올리지 않는다
        broad = {**x, "units": 900, "us": {"matches": [{**x["us"]["matches"][0], "parts": ["브레이크"]}]}}
        self.assertEqual(f.classify(broad)[0], "B")
        # 다음 실행은 다시 조회하지 않는다
        self.assertEqual(u.link([x], api, NOW, sleep=lambda s: None)["calls"], 0)

    def test_no_match_keeps_checked_campaign_ids_and_old_no_match_rechecked_once_12_24(self):
        # 12-24 운영: K5 4916이 '조회한 리콜 7건 · 맞는 리콜 없음' — 보도된 미국 퍼지 밸브 리콜이 7건 안에 있었는지 알 수 없었다
        x = dict(PALISADE, date="2026-11-20")
        x["us"] = {"status": "ok", "company": "현대차", "parts": ["ABS"], "pv": u.PARTS_VERSION, "models": ["PALISADE"],
                   "years": u.years_for(x), "campaigns": 1, "matches": []}
        api = Api({"model=PALISADE": [OTHER]})
        self.assertGreater(u.link([x], api, NOW, sleep=lambda s: None)["calls"], 0)       # ids 없는 옛 저장분은 한 번 다시 본다
        self.assertEqual((x["us"]["ids"], x["us"]["matches"]), (["24V100000"], []))
        self.assertEqual(u.link([x], api, NOW, sleep=lambda s: None)["calls"], 0)          # 한 번만
        old = dict(PALISADE, date="2026-06-01")
        old["us"] = {**x["us"]}
        old["us"].pop("ids")
        self.assertEqual(u.link([old], api, NOW, sleep=lambda s: None)["calls"], 0)        # 90일 넘은 공지는 다시 안 본다

    def test_symptom_word_12v_is_broad_and_title_part_wins_12_01(self):
        # 12-01 운영: 4895 아이오닉6 무선충전 유닛(WPC) 무상수리 ↔ 2024-11 ICCU 리콜(12V 배터리)이 '743일 앞'으로 A가 됐다
        wpc = item("4895", "[현대] 아이오닉6 등 4차종 - 무선충전 유닛(WPC) 관련 무상수리", "아이오닉6(CE PE)", "2025-06-11 ~ 2026-09-07",
                   "무선충전 유닛(WPC) 소프트웨어 로직 설정 미흡으로 인해 12V 배터리 방전 가능성이 확인됨에 따른 무상수리", date="2026-12-01")
        self.assertEqual([p for p, _, _ in u.domestic_parts(wpc)], ["무선충전"])          # 제목의 부품 이름만 — 증상 낱말(12V)은 안 씀
        nophone = item("4896", "[현대] 아이오닉6 - 관련 무상수리", "아이오닉6", "2025-02-20 ~ 2026-06-30", "12V 배터리 방전 가능성이 확인됨에 따른 무상수리")
        self.assertEqual([p for p, _, _ in u.domestic_parts(nophone)], ["12V 배터리"])     # 제목에 부품이 없으면 원인 문장 그대로
        old = {**wpc, "units": 8065, "us": {"matches": [{"campaign": "24V868000", "leadDays": 743, "parts": ["12V 배터리"]}]}}
        self.assertEqual(f.classify(old)[0], "B")                                            # 넓은 낱말만 맞은 대조는 A로 올리지 않는다

    def test_us_recall_filed_before_domestic_build_is_not_a_lead_12_19(self):
        # 12-19 화면: 4907 투싼 ESC 무상수리(생산 2026-08-25~11-19)에 미국 26V316000(05-19 접수)이 '198일 앞'으로 붙었다
        x = item("4907", "[현대] 투싼 - 연료 펌프 관련 무상수리", "투싼 (NX5)", "2026-08-25 ~ 2026-11-19", "연료 펌프 불량 가능성", date="2026-12-03")
        before = {**x, "units": 2042, "us": {"matches": [{"campaign": "26V316000", "received": "2026-05-19", "leadDays": 198, "parts": ["연료 펌프"]}]}}
        self.assertEqual(u.lead_note(before), "")
        after = {**x, "units": 2042, "us": {"matches": [{"campaign": "26V900000", "received": "2026-09-01", "leadDays": 93, "parts": ["연료 펌프"]}]}}
        self.assertIn("26V900000", u.lead_note(after))                                    # 생산 시작 뒤 접수는 그대로 A 근거
        self.assertEqual(u.build_start({"produced": "2026.8.5 ~ 2026.11.19"}), "2026-08-05")

    def test_starter_part_and_pedal_action_and_relink_on_part_change_12_01(self):
        x = item("4902", "[기아] ODYSSEY 등 2차종 - 스타터 모터 관련 무상수리", "ODYSSEY, PILOT", "2017-06-24 ~ 2026-02-19",
                 "스타터 모터 출력이 저하되어 아이들 스탑 상태에서 브레이크 페달을 떼어도 차량 재시동이 되지 않을 수 있음", date="2026-12-01", company="혼다코리아")
        self.assertEqual([p for p, _, _ in u.domestic_parts(x)], ["스타터"])
        y = item("4999", "[현대] 쏘나타 - 관련 무상수리", "쏘나타", "2024-01-01 ~ 2025-01-01", "브레이크 페달을 밟아도 경고등이 켜질 수 있음")
        self.assertEqual(u.domestic_parts(y), [])                                              # 운전 동작 대목만 — 부품 낱말 없음
        # 앞 판(pv 2)에서 '브레이크'로 맞춘 공지는 지금 낱말(스타터)이 달라 한 번 다시 본다
        x["us"] = {"status": "ok", "company": "혼다코리아", "parts": ["브레이크"], "pv": 2, "matches": [{"campaign": "23V458000", "parts": ["브레이크"]}]}
        api = Api({"model=PILOT": []})
        self.assertGreater(u.link([x], api, NOW, sleep=lambda s: None)["calls"], 0)
        self.assertEqual((x["us"]["parts"], x["us"]["matches"]), (["스타터"], []))
        self.assertEqual(u.link([x], api, NOW, sleep=lambda s: None)["calls"], 0)

    def test_intake_vacuum_pump_and_hvac_part_words_12_12(self):
        # 12-12 운영: 4913 쏘렌토 인테이크 호스·4904 투싼 하이브리드 공조 제어기가 '부품 낱말 없음'으로 미국 리콜 대조를 건너뛰었다
        sorento = item("4913", "[기아] 쏘렌토 - 엔진 인테이크 호스 관련 무상수리", "쏘렌토 (MQ4 PE)", "2026-08-13 ~ 2026-09-04",
                       "엔진 인테이크 호스 니플부(연결 부위) 성형 불량으로 인해 전자식 진공 펌프(EVP) 작동 부하가 증가할 수 있음", date="2026-12-09", company="기아")
        self.assertEqual([p for p, _, _ in u.domestic_parts(sorento)], ["흡기"])          # 제목의 부품 이름 — 원인 문장의 진공 펌프는 안 씀
        tucson = item("4904", "[현대] 투싼 하이브리드 - 공조 제어기(ATCU) 관련 무상수리", "투싼 하이브리드(NX5 HEV)", "2026-10-01 ~ 2026-11-20",
                      "애프터블로우 동작 후 다음 IGN ON 시 외기온 값 상승 오류가 발생될 수 있음", date="2026-12-02")
        self.assertEqual([p for p, _, _ in u.domestic_parts(tucson)], ["공조"])
        evp = item("5000", "[기아] 쏘렌토 - 관련 무상수리", "쏘렌토", "2026-01-01 ~ 2026-06-01", "전자식 진공 펌프(EVP) 작동 불량 가능성")
        self.assertEqual([p for p, _, _ in u.domestic_parts(evp)], ["진공 펌프"])
        intake = {"NHTSACampaignNumber": "26V400000", "Component": "ENGINE AND ENGINE COOLING", "ReportReceivedDate": "01/10/2026",
                  "Summary": "The air intake hose may crack, which can reduce brake vacuum assist.", "Model": "SORENTO", "ModelYear": "2026"}
        hvac = {"NHTSACampaignNumber": "26V500000", "Component": "EQUIPMENT", "ReportReceivedDate": "01/11/2026",
                "Summary": "The HVAC control module software may display an incorrect outside temperature.", "Model": "TUCSON HYBRID", "ModelYear": "2027"}
        self.assertEqual([m["campaign"] for m in u.match_rows([intake, hvac], u.domestic_parts(sorento))], ["26V400000"])
        self.assertEqual([m["campaign"] for m in u.match_rows([intake, hvac], u.domestic_parts(tucson))], ["26V500000"])

    def test_power_distribution_and_heated_wheel_are_not_steering_12_19(self):
        # 12-19 kr_fuel: 4915 카니발 '전원 분배 제어장치(PDC)' 공지가 원인 문장의 '스티어링 휠 열선'으로 부품 낱말 '조향'이 됐다
        carnival = item("4915", "[기아] 카니발 등 2차종 - 전원 분배 제어장치(PDC) 관련 무상수리", "카니발(KA4 PE), 카니발(KA4 PE) HEV",
                        "2026-03-26 ~ 2026-12-04", "전원 분배 제어장치 정보 입력 오류로 인해 간헐적으로 스티어링 휠 열선 작동 중 꺼질 수 있는 가능성",
                        date="2026-12-15", company="기아")
        self.assertEqual([p for p, _, _ in u.domestic_parts(carnival)], ["전원 분배"])
        wheel = item("5001", "[기아] 카니발 - 관련 무상수리", "카니발", "2026-01-01 ~ 2026-06-01", "간헐적으로 스티어링 휠 열선이 작동하지 않을 수 있음")
        self.assertEqual([p for p, _, _ in u.domestic_parts(wheel)], ["핸들 열선"])
        steer = item("5002", "[현대] 아이오닉 5 - 조향 장치 관련 무상수리", "아이오닉 5", "2026-01-01 ~ 2026-06-01", "스티어링 기어 소음")
        self.assertEqual([p for p, _, _ in u.domestic_parts(steer)], ["조향"])
        eps = {"NHTSACampaignNumber": "26V100000", "Component": "STEERING", "ReportReceivedDate": "01/10/2026",
               "Summary": "The electric power steering may lose assist.", "Model": "CARNIVAL", "ModelYear": "2026"}
        heat = {"NHTSACampaignNumber": "26V200000", "Component": "ELECTRICAL SYSTEM", "ReportReceivedDate": "01/11/2026",
                "Summary": "The heated steering wheel may not turn off.", "Model": "CARNIVAL", "ModelYear": "2026"}
        self.assertEqual([m["campaign"] for m in u.match_rows([eps, heat], u.domestic_parts(wheel))], ["26V200000"])
        self.assertEqual([m["campaign"] for m in u.match_rows([eps, heat], u.domestic_parts(steer))], ["26V100000"])
        self.assertGreaterEqual(u.PARTS_VERSION, 5)   # 낱말이 바뀐 공지(4915)는 한 번 다시 본다

    def test_controller_title_adds_cause_part_12_24(self):
        # 12-24 kr_fuel: 4916 K5 1.6T '엔진 제어장치(ECU)' 공지 — 원인 '퍼지라인 체크밸브'를 안 보고 ECU로만 맞춰 '같은 부품 리콜 없음'이 됐다
        # (캐나다 교통부 리콜 2025-638 K5 2021~2024 1.6T: purge control system check valve · fuel tank · ECU 업데이트)
        k5 = item("4916", "[기아] K5 1.6T - 엔진 제어장치(ECU) 관련 무상수리", "K5(DL3) 1.6T", "2019-07-09 ~ 2022-06-22",
                  "퍼지라인 체크밸브 내부 손상으로 인한 작동불량으로 연료탱크로의 터보 압력 역류가 발생할 수 있으며 이런 경우 간헐적으로 연료탱크 미세변형이 발생할 가능성",
                  date="2026-12-15", company="기아")
        self.assertEqual([p for p, _, _ in u.domestic_parts(k5)], ["ECU", "퍼지 밸브", "체크 밸브"])   # 원인 대목 뒤의 터보·연료탱크(증상)는 안 씀
        purge = {"NHTSACampaignNumber": "25V794000", "Component": "FUEL SYSTEM, GASOLINE", "ReportReceivedDate": "20/11/2025",
                 "Summary": "The check valve for the purge control system may wear, causing the fuel tank to expand.", "Model": "K5", "ModelYear": "2021"}
        turbo = {"NHTSACampaignNumber": "25V100000", "Component": "ENGINE", "ReportReceivedDate": "01/02/2025",
                 "Summary": "Vehicles with a turbocharged engine may have a cracked oil line.", "Model": "K5", "ModelYear": "2021"}
        self.assertEqual([m["campaign"] for m in u.match_rows([purge, turbo], u.domestic_parts(k5))], ["25V794000"])
        # 12-24 운영(#2550 조회 번호): 실제 NHTSA 요약은 purge 없이 check valve·fuel tank로 적어 7건 안의 25V794000이 안 맞았다
        real = {**purge, "Summary": "Kia America, Inc. (Kia) is recalling certain 2021-2024 K5 vehicles. A damaged check valve can allow air to enter the fuel tank, "
                                    "causing it to expand and contact hot exhaust components, melting the tank."}
        got = u.match_rows([real, turbo], u.domestic_parts(k5))
        self.assertEqual([(m["campaign"], m["parts"]) for m in got], [("25V794000", ["체크 밸브"])])
        self.assertGreaterEqual(u.PARTS_VERSION, 7)   # 낱말이 바뀐 4916은 한 번 다시 본다
        # 제목이 제어기가 아니면 그대로 제목 부품만(12-01 무선충전·12-19 전원 분배 규칙)
        wpc = item("5003", "[현대] 싼타페 - 무선충전 유닛(WPC) 관련 무상수리", "싼타페", "2026-01-01 ~ 2026-06-01", "퍼지 밸브 문제로 인해 12V 배터리 방전")
        self.assertEqual([p for p, _, _ in u.domestic_parts(wpc)], ["무선충전"])
        # 원인 대목이 없으면 제어기만
        ecu = item("5004", "[현대] 아반떼 N - 엔진제어장치(ECU) 관련 무상수리", "아반떼 N", "2021-01-06 ~ 2026-10-30", "가변배기 밸브 제어 조건 설정 문제로 배기소음 기준 초과 가능성")
        self.assertEqual([p for p, _, _ in u.domestic_parts(ecu)], ["ECU", "가변 배기"])     # 12-24: '문제로'로 끝나는 원인 대목도
        bare = item("5005", "[현대] 아반떼 - 엔진제어장치(ECU) 관련 무상수리", "아반떼", "2021-01-06 ~ 2026-10-30", "시동 지연 가능성")
        self.assertEqual([p for p, _, _ in u.domestic_parts(bare)], ["ECU"])                # 원인 대목이 없으면 제어기만
        exhaust = {"NHTSACampaignNumber": "26V500000", "Component": "EXHAUST SYSTEM", "ReportReceivedDate": "01/02/2026",
                   "Summary": "The variable exhaust valve actuator may fail, increasing exhaust noise.", "Model": "ELANTRA", "ModelYear": "2024"}
        self.assertEqual([m["parts"] for m in u.match_rows([exhaust], u.domestic_parts(ecu))], [["가변 배기"]])
        self.assertGreaterEqual(u.PARTS_VERSION, 6)   # 낱말이 바뀐 공지(4916)는 한 번 다시 본다

    def test_rebranded_notice_is_linked_again_once_12_01(self):
        # 4902: 게시판 머리말 '[기아]'로 기아 차종만 찾아 'no-model' — fix_brand가 혼다로 고친 뒤 혼다 차종(ODYSSEY·PILOT)으로 한 번 다시
        x = item("4902", "[기아] ODYSSEY 등 2차종 - 스타터 모터 관련 무상수리", "ODYSSEY, PILOT", "2017-06-24 ~ 2026-02-19",
                 "스타터 모터 출력이 저하되어 재시동이 되지 않을 수 있음", date="2026-12-01", company="기아")
        api = Api({"model=ODYSSEY": []})
        u.link([x], api, NOW, sleep=lambda s: None)
        self.assertEqual((x["us"]["status"], x["us"]["company"]), ("no-model", "기아"))
        x.update(company="혼다코리아", brandConflict={"board": "기아", "found": "혼다코리아", "by": "첨부·차명"})
        check = u.link([x], api, NOW, sleep=lambda s: None)
        self.assertGreater(check["calls"], 0)
        self.assertEqual((x["us"]["make"], x["us"]["company"]), ("HONDA", "혼다코리아"))
        self.assertEqual(u.link([x], api, NOW, sleep=lambda s: None)["calls"], 0)      # 한 번만

    def test_headline_model_and_its_own_production_dates_12_12(self):
        # 4902 꼴: 차명 칸 'ODYSSEY, PILOT' — 표 순서(PILOT 먼저)가 아니라 먼저 적힌 ODYSSEY를, 차종별 생산일자로 조회
        reason = ("스타터 모터 출력이 저하되어 재시동이 되지 않을 수 있음 <대상차량별 생산일자> "
                  "ODYSSEY: 2017.06.24~2026.02.19 PILOT: 2018.09.18~2022.08.12")
        x = item("4902", "[기아] ODYSSEY 등 2차종 - 스타터 모터 관련 무상수리", "ODYSSEY, PILOT", "2017-06-24 ~ 2026-02-19",
                 reason, date="2026-12-01", company="혼다코리아")
        self.assertEqual(u.us_models(x), ("HONDA", ["ODYSSEY"]))
        self.assertEqual(u.produced_for(x), "2017.06.24~2026.02.19")
        pilot = {**x, "model": "PILOT, ODYSSEY", "title": "[혼다] PILOT 등 2차종 - 스타터 모터 관련 무상수리"}
        self.assertEqual(u.us_models(pilot), ("HONDA", ["PILOT"]))
        # PILOT 줄 2018-09~2022-08 — 통합 맞춤: 다른 PR(12-13 '생산 달을 보고 연식 고르기')이 연식 규칙을 바꿈.
        # 생산 해 2018~2022 다섯 개가 3개를 넘어 그 안에서 처음·가운데·끝
        self.assertEqual(u.model_years(u.produced_for(pilot)), [2018, 2020, 2022])
        # 차종별 줄이 없으면 공지 전체 생산기간
        self.assertEqual(u.produced_for({**x, "reason": "스타터 모터"}), "2017-06-24 ~ 2026-02-19")
        # 이미 PILOT으로 조회해 저장한 공지는 한 번 다시 본다
        x["us"] = {"status": "ok", "company": "혼다코리아", "make": "HONDA", "models": ["PILOT"], "years": [2017, 2022, 2027],
                   "parts": ["스타터"], "pv": u.PARTS_VERSION, "matches": []}
        api = Api({"model=ODYSSEY": []})
        self.assertGreater(u.link([x], api, NOW, sleep=lambda s: None)["calls"], 0)
        self.assertEqual(x["us"]["models"], ["ODYSSEY"])
        self.assertEqual(u.link([x], api, NOW, sleep=lambda s: None)["calls"], 0)      # 한 번만

    def test_no_model_budget_and_failures(self):
        k8 = item("4874", "[기아] K8 HEV - HPCU 관련 무상수리", "K8(GL3) HEV", "2021-04-23 ~ 2024-08-12", "HPCU 소프트웨어 설계 오류", company="기아")
        other = {**item("4870", "[포르쉐] 카이엔 - 무상수리", "Cayenne", "2024-01-01 ~ 2024-12-31", "x"), "company": None}
        api = Api()
        u.link([k8, other], api, NOW, sleep=lambda s: None)
        self.assertEqual((k8["us"]["status"], "us" in other, api.calls), ("no-model", False, []))   # 국내 전용 차종은 조회 안 함·다른 브랜드는 안 봄
        # 차종 목록 판이 바뀌기 전(판 없음)에 '조회 안 함'으로 적은 공지는 다시 본다 — 11-22 혼다 추가
        accord = {**item("4870", "[혼다] 어코드 - 에어백 관련 무상수리", "ACCORD (어코드)", "2025-03-01 ~ 2025-06-30", "에어백 인플레이터", company="혼다코리아"),
                  "us": {"status": "no-model"}}
        api2 = Api()
        u.link([accord, k8], api2, NOW, sleep=lambda s: None)
        self.assertEqual((accord["us"]["status"], accord["us"]["models"], len(api2.calls)), ("ok", ["ACCORD"], 2))   # 2025·2026년형(끝 해 +1)
        self.assertEqual(u.link([accord, k8], Api(), NOW, sleep=lambda s: None)["calls"], 0)       # 같은 판이면 다시 안 봄
        # 한도: 한 공지(3연식 × 2차종 = 6번)씩, 한도 12면 두 건, 셋째는 다음 실행
        many = [item(str(4900 + i), "[현대] 싼타페 하이브리드 - EGR 관련 무상수리", "싼타페, 싼타페 하이브리드", "2020-01-01 ~ 2023-12-31", "EGR 쿨러 결빙", date=f"2026-11-{10 + i}") for i in range(3)]
        sleeps = []
        check = u.link(many, Api(), NOW, sleep=sleeps.append)
        self.assertEqual((check["calls"], check["checked"], check["waiting"]), (12, 2, 1))
        self.assertEqual(len(sleeps), 11)
        self.assertNotIn("us", many[0])      # 날짜가 가장 이른 글이 남음(새 글부터)
        self.assertEqual(many[2]["us"]["matches"], [])
        # 전부 실패: failed·tries — TRIES번까지 다음 실행이 다시
        y = item("4801", "[현대] 쏘나타 - 레이더 관련 무상수리", "쏘나타", "2026-05-22 ~ 2026-07-29", "레이더 수분")
        for n in range(1, u.TRIES + 1):
            u.link([y], Api(fail=["SONATA"]), NOW, sleep=lambda s: None)
            self.assertEqual((y["us"]["status"], y["us"]["tries"]), ("failed", n))
        self.assertEqual(u.link([y], Api(fail=["SONATA"]), NOW, sleep=lambda s: None)["calls"], 0)
        self.assertEqual(f.classify({**y, "company": "현대차"})[0], "B")   # 실패는 등급에 안 씀


class NewPartWords(unittest.TestCase):
    """11-27: GV60 '운전자 주행·주차 보조 제어기'(4891·4890)·니로 '리어 스프링'(4894)이 부품 낱말 없음으로 대조를 건너뛰었다."""
    ASSIST = item("4891", "[제네시스] GV60 - 운전자 주행 보조 제어기 관련 무상수리", "GV60 (JW PE)", "2025-02-20 ~ 2026-04-03",
                  "운전자 주행 보조 제어기 소프트웨어 오류로 간헐적 원격 시동 시 경고등 점등 가능성이 확인됨에 따른 무상수리", date="2026-11-25")
    PARK = item("4890", "[제네시스] GV60 - 운전자 주차 보조 제어기 관련 무상수리", "GV60 (JW PE)", "2025-02-20 ~ 2026-02-26",
                "운전자 주차 보조 제어기 소프트웨어 오류로 인해 간헐적 주차거리 경고 시스템 점검문구 출력 가능성이 확인됨에 따른 무상수리", date="2026-11-25")
    SPRING = item("4894", "[기아] 니로 - 리어 스프링 관련 무상수리", "니로 (SG2 PE)", "2026-01-16 ~ 2026-07-06",
                  "리어 스프링 형상 불량으로 인해 주행 중 요철 통과 시 차량 뒤쪽 하부 간헐적 이음 발생 가능성이 확인됨에 따른 무상수리", date="2026-11-26", company="기아")

    def test_new_part_words_and_us_side(self):
        self.assertEqual([p[0] for p in u.domestic_parts(self.ASSIST)], ["주행 보조"])
        self.assertEqual([p[0] for p in u.domestic_parts(self.PARK)], ["주차 보조"])
        self.assertEqual([p[0] for p in u.domestic_parts(self.SPRING)], ["스프링"])
        self.assertEqual([p[0] for p in u.domestic_parts(item("1", "[현대] 아반떼 - ADAS제어기 관련 무상수리", "아반떼", "", "x"))], ["주행 보조"])
        self.assertEqual(u.domestic_parts(item("2", "[현대] 아반떼 - 보조 배터리 관련 무상수리", "아반떼", "", "주행 중 경고등"))[0][0], "12V 배터리")   # '주행 … 보조'가 떨어져 있으면 아님
        fca = {**ROW, "NHTSACampaignNumber": "25V500000", "Component": "FORWARD COLLISION AVOIDANCE:AUTOMATIC EMERGENCY BRAKING", "Summary": "The forward collision-avoidance assist may activate unexpectedly."}
        park = {**ROW, "NHTSACampaignNumber": "25V600000", "Component": "ELECTRICAL SYSTEM", "Summary": "The Parking Distance Warning system may fail to warn."}
        brake = {**ROW, "NHTSACampaignNumber": "25V700000", "Component": "PARKING BRAKE", "Summary": "The parking brake may not hold."}
        spring = {**ROW, "NHTSACampaignNumber": "25V800000", "Component": "SUSPENSION:REAR:SPRINGS", "Summary": "The rear coil spring may fracture."}
        belt = {**ROW, "NHTSACampaignNumber": "25V810000", "Component": "SEAT BELTS", "Summary": "The retractor spring may break."}
        self.assertEqual([m["campaign"] for m in u.match_rows([fca, park, brake], u.domestic_parts(self.ASSIST))], ["25V500000"])
        self.assertEqual([m["campaign"] for m in u.match_rows([fca, park, brake], u.domestic_parts(self.PARK))], ["25V600000"])   # 주차 브레이크는 아님
        self.assertEqual([m["campaign"] for m in u.match_rows([spring, belt], u.domestic_parts(self.SPRING))], ["25V800000"])     # 안전벨트 되감기 스프링은 아님
        # '주행 보조'만 맞은 대조는 넓다 — 화면엔 보이되 A로 올리지 않는다
        x = {**self.ASSIST, "units": 425, "us": {"matches": [{"campaign": "25V500000", "leadDays": 200, "parts": ["주행 보조"]}]}}
        self.assertEqual(f.classify(x)[0], "B")
        x["us"]["matches"][0]["parts"] = ["주차 보조"]
        self.assertEqual(f.classify(x)[0], "A")

    def test_notices_skipped_for_no_part_word_are_linked_again_once(self):
        old = {"at": "2026-11-25T16:30:00+09:00", "status": "ok", "make": "GENESIS", "models": ["GV60"], "years": [2025, 2026, 2027], "parts": [], "campaigns": 5, "matches": []}
        a = {**self.PARK, "us": dict(old)}
        still = {**item("4880", "[제네시스] GV60 - 소프트웨어 관련 무상수리", "GV60 (JW PE)", "2025-02-20 ~ 2026-02-26", "경고 문구 출력"), "us": dict(old)}
        park = {**ROW, "NHTSACampaignNumber": "25V600000", "ReportReceivedDate": "01/03/2026", "Component": "ELECTRICAL SYSTEM", "Summary": "The Parking Distance Warning may fail."}
        api = Api({"model=GV60": [park]})
        check = u.link([a, still], api, NOW, sleep=lambda s: None)
        self.assertEqual((check["calls"], check["checked"], check["linked"]), (3, 1, 1))     # 새 판에서도 낱말이 없는 공지는 다시 안 본다
        self.assertEqual((a["us"]["parts"], a["us"]["pv"], [m["campaign"] for m in a["us"]["matches"]]), (["주차 보조"], u.PARTS_VERSION, ["25V600000"]))
        self.assertEqual(still["us"], old)
        self.assertEqual(u.link([a, still], api, NOW, sleep=lambda s: None)["calls"], 0)     # 한 번만


class UnknownYear(unittest.TestCase):
    def test_http_400_is_an_unknown_model_year_not_a_failure(self):
        # 11-22 첫 운영: SANTA FE·SANTA FE HYBRID·SONATA 2027년형이 HTTP 400 — 아직 NHTSA에 없는 연식
        x = item("4886", "[현대] 싼타페 등 2차종 - 도어 사이드 웨더 스트립 관련 무상수리", "싼타페 (MX5), 싼타페 하이브리드 (MX5 HEV)",
                 "2026-01-21 ~ 2026-09-04", "도어 웨더스트립과 차체간 점착 소음 발생 가능성")
        check = u.link([x], Api(unknown=["modelYear=2027"]), NOW, sleep=lambda s: None)
        self.assertEqual((check["calls"], check["failed"]), (4, 0))
        self.assertEqual((x["us"]["status"], x["us"]["unknown"], "error" in x["us"]), ("ok", ["SANTA FE 2027", "SANTA FE HYBRID 2027"], False))
        # 첫 운영 저장분(400을 실패로 적은 것)은 한 번 고쳐 두고 다시 조회하지 않는다
        old = {**x, "us": {"status": "partial", "error": "SANTA FE 2027 HTTP 400; SANTA FE HYBRID 2027 HTTP 400", "tries": 1, "matches": []}}
        api = Api()
        u.link([old], api, NOW, sleep=lambda s: None)
        self.assertEqual((old["us"]["status"], old["us"]["unknown"], "tries" in old["us"], api.calls), ("ok", ["SANTA FE 2027", "SANTA FE HYBRID 2027"], False, []))
        # 다른 오류가 섞이면 그대로 둔다
        mixed = {**x, "us": {"status": "partial", "error": "SANTA FE 2026 HTTP 503; SANTA FE 2027 HTTP 400", "tries": 1}}
        u.link([mixed], Api(), NOW, sleep=lambda s: None)
        self.assertEqual(mixed["us"]["status"], "partial")


    def test_old_us_name_by_model_year_12_19(self):
        # 12-19: 기아 K5 1.6T(4916, 생산 2019-07~2022-06)를 'K5 2019'로 조회해 400 — 미국은 2020년형까지 옵티마
        # (12-20: 실제 4916은 차대 코드 DL3라 미국 2021년형부터 — test_domestic_platform_code_sets_first_us_year_12_20. 여기는 코드 없는 공지)
        x = item("4916", "[기아] K5 1.6T - 엔진 제어장치(ECU) 관련 무상수리", "K5 1.6T", "2019-07-09 ~ 2022-06-22",
                 "퍼지라인 체크밸브 내부 손상으로 인한 작동불량", company="기아")
        api = Api(unknown=["model=K5&modelYear=2019"])
        u.link([x], api, NOW, sleep=lambda s: None)
        self.assertEqual([c.split("?")[1] for c in api.calls], ["make=KIA&model=OPTIMA&modelYear=2019", "make=KIA&model=K5&modelYear=2021", "make=KIA&model=K5&modelYear=2022"])
        self.assertEqual((x["us"]["models"], x["us"]["asked"], "unknown" in x["us"]), (["K5"], ["K5 2019→OPTIMA"], False))
        self.assertEqual((u.us_name("KIA", "K5", 2021), u.us_name("KIA", "K4", 2024), u.us_name("HYUNDAI", "K5", 2019)), ("K5", "FORTE", "K5"))
        # 예전 저장분('K5 2019'를 모른다고 적은 것)은 한 번 다시 보고, 다시 본 뒤엔 다시 안 본다
        old = {**x, "us": {"at": "2026-12-15T06:10:00+09:00", "status": "ok", "make": "KIA", "models": ["K5"], "years": [2019, 2021, 2022],
                           "parts": ["ECU"], "pv": u.PARTS_VERSION, "campaigns": 6, "matches": [], "unknown": ["K5 2019"]}}
        api2 = Api()
        u.link([old], api2, NOW, sleep=lambda s: None)
        self.assertEqual((len(api2.calls), old["us"].get("unknown"), old["us"]["asked"]), (3, None, ["K5 2019→OPTIMA"]))
        api3 = Api()
        u.link([old], api3, NOW, sleep=lambda s: None)
        self.assertEqual(api3.calls, [])
        # 지금 이름이 없는 앞날 연식(K5 2027 등)만 모르는 건 다시 안 본다
        future = {**x, "us": {**old["us"], "unknown": ["K5 2027"]}}
        api4 = Api()
        u.link([future], api4, NOW, sleep=lambda s: None)
        self.assertEqual(api4.calls, [])


    def test_domestic_platform_code_sets_first_us_year_12_20(self):
        # 12-20: 4916 'K5(DL3) 1.6T'(생산 2019-07~2022-06)를 'K5 2019→OPTIMA'로 조회했다 — 미국 DL3는 2021년형 K5부터(옵티마는 앞 세대)
        x = item("4916", "[기아] K5 1.6T - 엔진 제어장치(ECU) 관련 무상수리", "K5(DL3) 1.6T", "2019-07-09 ~ 2022-06-22",
                 "퍼지라인 체크밸브 내부 손상으로 인한 작동불량", company="기아")
        self.assertEqual(u.years_for(x), [2021, 2022, 2023])
        api = Api()
        u.link([x], api, NOW, sleep=lambda s: None)
        self.assertEqual([c.split("?")[1] for c in api.calls], ["make=KIA&model=K5&modelYear=2021", "make=KIA&model=K5&modelYear=2022", "make=KIA&model=K5&modelYear=2023"])
        self.assertEqual((x["us"]["years"], "asked" in x["us"], x["us"]["gen"]), ([2021, 2022, 2023], False, "DL3 2021"))
        # 예전 저장분(OPTIMA 2019로 조회한 것)은 한 번 다시 보고, 다시 본 뒤엔 다시 안 본다
        old = {**x, "us": {"at": "2026-12-19T06:10:00+09:00", "status": "ok", "make": "KIA", "models": ["K5"], "years": [2019, 2021, 2022],
                           "parts": ["ECU"], "pv": u.PARTS_VERSION, "campaigns": 7, "matches": [], "asked": ["K5 2019→OPTIMA"]}}
        api2 = Api()
        u.link([old], api2, NOW, sleep=lambda s: None)
        self.assertEqual((len(api2.calls), old["us"]["years"], "asked" in old["us"]), (3, [2021, 2022, 2023], False))
        api3 = Api()
        u.link([old], api3, NOW, sleep=lambda s: None)
        self.assertEqual(api3.calls, [])
        # 코드 없는 공지·다른 회사 같은 글자는 그대로
        self.assertEqual(u.years_for({**x, "model": "K5 1.6T"}), [2019, 2021, 2022])
        self.assertIsNone(u.gen_floor({"model": "XDL3", "title": ""}, "KIA"))
        self.assertIsNone(u.gen_floor(x, "HYUNDAI"))


class Tsbs(unittest.TestCase):
    def test_service_campaigns_with_same_model_year_and_part_are_kept(self):
        # us-recalls 저장소의 제조사 통신 꼴(nhtsa_tsbs.py): models [{model, years}], components, summary, mfrDate
        x = item("4885", "[현대] 쏘나타 - 후측방 레이더 관련 무상수리", "쏘나타 (DT23)", "2026-05-22 ~ 2026-07-29", "후측방레이더 내부 수분유입 가능성")
        camp = {"id": "LB01", "campaign": "LB01", "doc": "26-01-070H TSB", "kindName": "보증 프로그램·캠페인", "mfrDate": "2026-08-10", "added": "2026-08-20",
                "models": [{"model": "SONATA", "years": ["2026"]}, {"model": "ELANTRA", "years": ["2026"]}], "components": ["BACK OVER PREVENTION"],
                "summary": "Certain 2026MY Sonata vehicles may exhibit a blind spot radar warning due to water intrusion into the rear corner radar.", "url": "https://static.nhtsa.gov/odi/tsbs/2026/MC-1.pdf"}
        other_year = {**camp, "campaign": "LB02", "models": [{"model": "SONATA", "years": ["2020"]}]}
        other_part = {**camp, "campaign": "LB03", "summary": "Fuel filler door may be difficult to open."}
        other_model = {**camp, "campaign": "LB04", "models": [{"model": "TUCSON", "years": ["2026"]}]}
        self.assertEqual(u.link_tsbs([x], [camp, other_year, other_part, other_model]), 1)
        self.assertEqual([(m["key"], m["models"], m["years"], m["parts"], m["leadDays"], m["date"]) for m in x["usTsb"]], [("LB01", ["SONATA"], ["2026"], ["레이더"], 102, "2026-08-10")])
        # 통신이 보관 기간(120일)을 넘겨 저장소에서 빠져도 맞은 기록은 남는다
        self.assertEqual(u.link_tsbs([x], []), 1)
        self.assertEqual(x["usTsb"][0]["key"], "LB01")
        # 미국 판매 이름 없는 차종·다른 브랜드는 안 본다
        k8 = item("4874", "[기아] K8 HEV - HPCU 관련 무상수리", "K8(GL3) HEV", "2021-04-23 ~ 2024-08-12", "HPCU 소프트웨어 설계 오류", company="기아")
        self.assertEqual(u.link_tsbs([k8, {**x, "company": None, "usTsb": None}], [camp]), 0)
        self.assertNotIn("usTsb", k8)
        self.assertEqual(f.classify({**x, "units": 886})[0], "B")     # 제조사 통신은 등급을 올리지 않는다(11-09 기자: 美 캠페인 유형 약함)

    def test_old_us_name_tsb_and_investigation_are_matched_12_19(self):
        # 12-19: K5 1.6T(4916, 생산 2019-07~)는 미국에선 2020년형까지 OPTIMA — 리콜 조회만 옛 이름으로 하고 통신·결함조사 대조는 'K5'만 봤다
        x = item("4916", "[기아] K5 1.6T - 엔진 제어장치(ECU) 관련 무상수리", "K5 1.6T", "2019-07-09 ~ 2022-06-22",
                 "퍼지라인 체크밸브 내부 손상으로 인한 작동불량", company="기아")
        tsb = {"id": "SC99", "campaign": "SC99", "doc": "SC99 TSB", "kindName": "보증 프로그램·캠페인", "mfrDate": "2026-06-01",
               "models": [{"model": "OPTIMA", "years": ["2020"]}], "components": ["ENGINE"], "summary": "ECU software update for 2020MY Optima 1.6T.", "url": ""}
        too_old = {**tsb, "id": "SC98", "campaign": "SC98", "models": [{"model": "OPTIMA", "years": ["2016"]}]}
        self.assertEqual(u.link_tsbs([x], [tsb, too_old]), 1)
        self.assertEqual([(m["key"], m["models"], m["years"]) for m in x["usTsb"]], [("SC99", ["OPTIMA"], ["2020"])])
        inv = {"id": "odi:PE26099", "action": "PE26099", "type": "예비평가(PE)", "kind": "조사 개시", "opened": "2026-11-01", "closed": None,
               "models": "KIA OPTIMA 2016~2020", "component": "ENGINE AND ENGINE COOLING", "subject": "ECU fault", "summary": "Engine control unit (ECU) failure.", "url": ""}
        old_inv = {**inv, "action": "PE26098", "models": "KIA OPTIMA 2011~2015"}
        self.assertEqual(u.link_investigations([x], [inv, old_inv]), 1)
        self.assertEqual([(m["key"], m["models"]) for m in x["usInv"]], [("PE26099", ["OPTIMA 2016~2020"])])
        self.assertEqual(u.old_names("KIA", ["K5", "K4"]), {"OPTIMA": 2020, "FORTE": 2024})
        # 12-20: 실제 4916은 'K5(DL3)' — 미국 DL3는 2021년형 K5부터라 OPTIMA(앞 세대 JF) 통신·결함조사는 맞추지 않는다(화면: OPTIMA 2019·2020 SC367과 맞음)
        dl3 = {**x, "model": "K5(DL3) 1.6T"}
        k5_tsb = {**tsb, "id": "SC97", "campaign": "SC97", "models": [{"model": "K5", "years": ["2021"]}], "summary": "ECU software update for 2021MY K5 1.6T."}
        self.assertEqual(u.link_tsbs([dl3], [tsb, k5_tsb]), 1)
        self.assertEqual([m["key"] for m in dl3["usTsb"]], ["SC97"])
        k5_inv = {**inv, "action": "PE26097", "models": "KIA K5 2021~2022"}
        self.assertEqual(u.link_investigations([dl3], [inv, k5_inv]), 1)
        self.assertEqual([m["key"] for m in dl3["usInv"]], ["PE26097"])

    def test_service_campaign_on_unsampled_middle_year_is_matched(self):
        # 12-13: 생산 2019~2022 공지는 리콜 조회용 연식(처음·가운데·끝)만으로 통신을 걸러 2020년형 통신을 놓칠 수 있었다
        x = dict(PALISADE)
        tsb = {"id": "PB20", "campaign": "PB20", "doc": "20-01-001H TSB", "kindName": "보증 프로그램·캠페인", "mfrDate": "2026-06-01",
               "models": [{"model": "PALISADE", "years": ["2020"]}], "components": ["SERVICE BRAKES"],
               "summary": "Certain 2020MY Palisade vehicles: ABS module internal short circuit inspection.", "url": ""}
        self.assertEqual(u.link_tsbs([x], [tsb]), 1)
        self.assertEqual([(m["key"], m["years"]) for m in x["usTsb"]], [("PB20", ["2020"])])
        far = {**tsb, "campaign": "PB17", "id": "PB17", "models": [{"model": "PALISADE", "years": ["2017"]}]}
        y = dict(PALISADE)
        self.assertEqual(u.link_tsbs([y], [far]), 0)                 # 생산 구간 밖 연식은 여전히 안 맞춘다

    def test_adas_parking_module_is_parking_assist_and_window_matches_are_rechecked(self):
        # 11-27 운영: GV60 통신 L10G(ADAS PRK 소프트웨어)가 주차 보조(4890)에도, 주행 보조(4891)에도 맞았다 — 4891은 틀린 대조
        l10g = {"id": "L10G", "campaign": "L10G", "doc": "26-01-076G DCS", "kindName": "보증 프로그램·캠페인", "mfrDate": "2026-09-25",
                "models": [{"model": "GV60", "years": ["2026"]}], "components": ["BACK OVER PREVENTION", "ELECTRICAL SYSTEM", "WARNINGS"],
                "summary": "Certain GV60 (JW1 EV) vehicles may display a warning message and store DTC C137496 due to an internal software logic error affecting "
                           "the front inner left ultrasonic sensor. This condition may result in the sensor being recognized as inoperative. Technical Service "
                           "Bulletin (TSB) 26-01-076G the procedure to update the Advanced Driver Assistance System Parking (ADAS PRK) control module software."}
        park, assist = dict(NewPartWords.PARK), dict(NewPartWords.ASSIST)
        assist["usTsb"] = [{"key": "L10G", "campaign": "L10G", "parts": ["주행 보조"], "date": "2026-09-25"},     # 고치기 전 규칙이 남긴 것
                           {"key": "OLD1", "campaign": "OLD1", "parts": ["주행 보조"], "date": "2026-05-01"}]     # 창에서 빠진 통신
        self.assertEqual(u.link_tsbs([park, assist], [l10g]), 2)
        self.assertEqual([(m["key"], m["parts"], m["leadDays"]) for m in park["usTsb"]], [("L10G", ["주차 보조"], 61)])
        self.assertEqual([m["key"] for m in assist["usTsb"]], ["OLD1"])          # 창에 있는 L10G는 다시 맞춰 빠지고, 창 밖 기록은 남는다
        assist["usTsb"] = [{"key": "L10G", "parts": ["주행 보조"]}]
        self.assertEqual(u.link_tsbs([assist], [l10g]), 0)
        self.assertNotIn("usTsb", assist)
        self.assertEqual(u.link_tsbs([assist], []), 0)                             # 저장소가 비면(조회 실패 등) 아무것도 빼지 않는다
        # 주행 보조 낱말은 주차 모듈 말고는 그대로
        hay = "update the Advanced Driver Assistance System (ADAS) control module software"
        self.assertTrue(any(en.search(hay) for label, en, strong in u.domestic_parts(NewPartWords.ASSIST)))



class Investigations(unittest.TestCase):
    # 12-12 운영: 4902 혼다 ODYSSEY·PILOT 스타터 모터 무상수리(12-01)와 NHTSA 공학분석 EA26007(11-13 개시, 오토 스타트·스톱 재시동 안 됨)이
    # us_recalls에만 따로 있었다 — 무상수리 줄에 결함조사도 붙인다(조사는 결함 확정이 아니라 등급은 그대로)
    HONDA = item("4902", "[기아] ODYSSEY 등 2차종 - 스타터 모터 관련 무상수리", "ODYSSEY, PILOT", "2017-06-24 ~ 2026-02-19",
                 "스타터 내부 환기가 원활하지 않아 전기 저항이 증가하고 스타터 모터 출력이 저하되어 아이들 스탑(공회전 제한) 상태에서 "
                 "브레이크 페달을 떼어도 차량 재시동이 되지 않을 수 있음이 확인됨에 따른 무상수리", date="2026-12-01", company="혼다코리아")
    EA = {"id": "odi:EA26007", "action": "EA26007", "type": "공학분석(EA, 격상 단계)", "kind": "조사 개시", "opened": "2026-11-13", "closed": None,
          "models": "HONDA ACCORD 2025, HONDA ODYSSEY 2024~2026, HONDA PASSPORT 2022~2026, HONDA PILOT 2024~2026, HYUNDAI ELANTRA 2016",
          "component": "ELECTRICAL SYSTEM:STARTER ASSEMBLY", "subject": "No Restart After Auto Start/Stop Engages",
          "summary": "The Office of Defects Investigation (ODI) has received 701 complaints regarding the Auto Start/Stop feature.",
          "url": "https://www.nhtsa.gov/recalls?nhtsaId=EA26007"}

    def test_same_model_year_and_part_investigation_is_linked(self):
        x = dict(self.HONDA)
        other_part = {**self.EA, "action": "PE26001", "component": "SEAT BELTS", "subject": "Seat belt warning", "summary": "Rear seat belt warning."}
        other_year = {**self.EA, "action": "PE26002", "models": "HONDA PILOT 2010~2012"}
        other_make = {**self.EA, "action": "PE26003", "models": "HYUNDAI ELANTRA 2016"}
        self.assertEqual(u.link_investigations([x], [other_part, self.EA, other_year, other_make]), 1)
        self.assertEqual([(m["key"], m["models"], m["parts"], m["leadDays"], m["kind"]) for m in x["usInv"]],
                         [("EA26007", ["ODYSSEY 2024~2026", "PILOT 2024~2026"], ["스타터"], 18, "조사 개시")])
        # 저장소가 비면(조회 실패) 기록은 그대로, 창에 있던 조사가 낱말로 안 맞게 되면 뺀다
        self.assertEqual(u.link_investigations([x], []), 1)
        self.assertEqual(u.link_investigations([x], [other_part]), 1)          # EA26007이 창에서 빠짐 — 맞은 기록은 남는다
        self.assertEqual(x["usInv"][0]["key"], "EA26007")
        self.assertEqual(u.link_investigations([x], [{**self.EA, "component": "SEAT BELTS", "subject": "Seat belt", "summary": ""}]), 0)
        self.assertNotIn("usInv", x)
        # 출입처 아닌 공지·미국 차명 없는 공지는 안 본다, 등급은 그대로
        k8 = item("4874", "[기아] K8 HEV - 스타터 관련 무상수리", "K8(GL3) HEV", "2021-04-23 ~ 2024-08-12", "스타터 모터 출력 저하", company="기아")
        self.assertEqual(u.link_investigations([k8, {**self.HONDA, "company": None}], [self.EA]), 0)
        y = dict(self.HONDA)
        u.link_investigations([y], [self.EA])
        self.assertEqual(f.classify({**y, "units": 258})[0], f.classify({**self.HONDA, "units": 258})[0])

    def test_model_line_parsing(self):
        self.assertEqual(u._inv_models("BMW 228I 2014~2016, KIA EV6 2025 외 5"), [("BMW 228I", 2014, 2016), ("KIA EV6", 2025, 2025)])
        self.assertEqual(u._inv_models(""), [])


if __name__ == "__main__":
    unittest.main()
