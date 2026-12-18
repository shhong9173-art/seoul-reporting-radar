"""자동차리콜센터 무상점검·수리 게시판 감시: 목록·상세 파서(11-13·11-14 탐침에서 본 꼴), 출입처 가르기, 기준선, 새 글, 등급, 실패 때 직전 상태."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import kr_free_repair as f  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 14, 6, 10, tzinfo=KST)


class Resp:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status


def list_page(posts, n, total):
    rows = "".join(
        f"""<li><a href="#none" onclick="$main.event.detailView('{no}','O');">\n<strong>{title}</strong></a>
        <ol><li>국토교통부</li><li>{date}</li><li>조회수 : 286</li></ol></li>""" for no, title, date in posts[(n - 1) * 5:n * 5])
    return f"<html><body><p>전체 {total:,}건 (페이지 {n}/836)</p><ul class=\"board-hrznt-list\">{rows}</ul></body></html>"


def detail_page(maker, model, units, reason, produced="2021-04-23 ~ 2024-08-12"):
    return f"""<table><tbody>
    <tr><th scope="row">제작(수입)사</th><td>{maker}</td><th scope="row">차명</th><td>{model}</td></tr>
    <tr><th scope="row">생산기간</th><td>{produced}</td><th scope="row">무상수리기간</th><td>2026-11-12 ~</td></tr>
    <tr><th scope="row">대수</th><td>{units}</td><th scope="row">기타문의</th><td>080-200-2000</td></tr>
    <tr><th scope="row">무상점검내용</th><td colspan="3">{reason}</td></tr>
    <tr><th scope="row">조치사항</th><td colspan="3">소프트웨어 업데이트</td></tr></tbody></table>
    <a href="#none" onclick="fileDownload('12','1')">무상수리 안내문.pdf</a>"""


class Site:
    """가짜 게시판. posts는 최신순 (글 번호, 제목, 날짜), 쪽마다 5건."""

    def __init__(self, posts, details=None, robots=Resp("<html><body>404</body></html>", 404), fail_list=None, fail_detail=(), throttle_after=None):
        self.posts, self.details, self.robots = posts, details or {}, robots
        self.fail_list, self.fail_detail, self.throttle_after = fail_list, set(fail_detail), throttle_after
        self.pages, self.opened = [], []

    def get(self, url, headers=None, timeout=None):
        if url == f.ROBOTS:
            if isinstance(self.robots, Exception):
                raise self.robots
            return self.robots
        return self._list(1)

    def post(self, url, data=None, headers=None, timeout=None):
        if url == f.LIST:
            return self._list(int(data["currentPageNo"]))
        self.opened.append(data["gratischeckId"])
        if self.throttle_after is not None and len(self.opened) > self.throttle_after:
            return Resp("", 429)
        if data["gratischeckId"] in self.fail_detail:
            return Resp("", 500)
        return Resp(self.details.get(data["gratischeckId"], detail_page("기아(주)", "차", "120 대", "경고등 점등")))

    def _list(self, n):
        self.pages.append(n)
        if self.fail_list:
            return Resp("", self.fail_list)
        return Resp(list_page(self.posts, n, 4177))


def posts(first, count, date="2026-11-01"):
    return [(str(first - i), f"[포르쉐] 카이엔 - 부품 {i} 관련 무상수리", date) for i in range(count)]


OLD = posts(4870, 20)
K8 = ("4874", "[기아] K8 HEV - HPCU 관련 무상수리", "2026-11-13")
TASMAN = ("4875", "[기아] 타스만 - BDC 관련 무상수리", "2026-11-12")
OLD_HYUNDAI = ("4871", "[현대] 아반떼 - 계기판 관련 무상수리", "2026-11-05")
DETAILS = {"4874": detail_page("기아(주)", "K8(GL3) HEV", "77,043 대", "HPCU 소프트웨어 설계 오류로 경고등이 점등될 가능성"),
           "4875": detail_page("기아(주)", "타스만(TK1)", "1,204 대", "BDC 소프트웨어 오류로 실내등이 꺼지지 않을 가능성"),
           "4871": detail_page("현대자동차(주)", "아반떼(CN7)", "3,300 대", "계기판 표시 오류")}


def nosleep(_):
    return None


class Parsers(unittest.TestCase):
    def test_list_and_detail_shapes(self):
        rows, total = f.parse_list(list_page([K8, TASMAN], 1, 4177))
        self.assertEqual(total, 4177)
        self.assertEqual(rows[0], {"id": "4874", "ctype": "O", "title": "[기아] K8 HEV - HPCU 관련 무상수리", "source": "국토교통부", "date": "2026-11-13"})
        d = f.parse_detail(DETAILS["4874"])
        self.assertEqual((d["maker"], d["model"], d["units"], d["produced"]), ("기아(주)", "K8(GL3) HEV", 77043, "2021-04-23 ~ 2024-08-12"))
        self.assertIn("HPCU 소프트웨어 설계 오류", d["reason"])
        self.assertEqual(d["action"], "소프트웨어 업데이트")
        self.assertEqual(d["attach"], ["무상수리 안내문.pdf"])
        self.assertEqual(f.parse_list("<html>점검 중</html>"), ([], None))

    def test_swapped_reason_and_action_cells_are_read_back(self):
        # 11-22 운영 4884 쏠라티(공지 원문 그대로): 내용 칸에 조치, 조치 칸에 원인 문장
        page = detail_page("현대자동차(주)", "쏠라티", "341", "ECU 데이터 리프로그래밍 및 DPF 수동 재생", produced="2022-01-19 ~ 2026-03-10").replace(
            "소프트웨어 업데이트", "저속 운행 시, DPF 내 잔여물 과다 퇴적으로 DRT 버스 저속 운행 조건 시 DPF 빈번 재생 및 엔진 오일 소모량이 증가할 가능성이 확인됨에 따른 무상수리")
        d = f.parse_detail(page)
        self.assertTrue(d["swapped"])
        self.assertIn("가능성이 확인됨에 따른", d["reason"])
        self.assertEqual(d["action"], "ECU 데이터 리프로그래밍 및 DPF 수동 재생")
        normal = f.parse_detail(detail_page("기아 주식회사", "K8", "77,043", "HPCU 소프트웨어 설계 오류로 … 발생 가능성이 확인됨에 따른 무상수리"))
        self.assertNotIn("swapped", normal)

    def test_beat_brands_only(self):
        for title, want in (("[기아] K8 HEV - HPCU 관련 무상수리", "기아"), ("[현대] 팰리세이드 - ABS 관련 무상수리", "현대차"),
                            ("[제네시스] GV80 - 후방카메라 관련 무상수리", "현대차"), ("[비엠더블유] 520i - 냉각수 관련 무상수리", "BMW코리아"),
                            ("[한국지엠] 트랙스 - 변속기 관련 무상수리", "한국GM"), ("[케이지모빌리티] 토레스 - 무상수리", "KG모빌리티"),
                            ("[벤츠] E클래스 - 무상수리", "메르세데스-벤츠 코리아"), ("[아우디] A6 - 무상수리", "아우디코리아")):
            self.assertEqual(f.brand_of(title), want, title)
        # 출입처가 아닌 브랜드·이름에 '현대'가 든 다른 회사
        for title in ("[포르쉐] 카이엔 - 무상수리", "[볼보] XC60 - 무상수리", "[테슬라] 모델 Y - 무상수리", "[현대건설기계] 지게차 - 무상수리", "[BYD] 아토3 - 무상수리"):
            self.assertIsNone(f.brand_of(title), title)
        # 제목 머리말이 모호하면 상세의 제작사 칸으로
        self.assertEqual(f.brand_of("[국산] 쏘렌토 - 무상수리", "기아(주)"), "기아")

    def test_tiers(self):
        self.assertEqual(f.classify({"company": "기아", "units": 77043, "title": "", "reason": ""})[0], "A")
        self.assertEqual(f.classify({"company": "현대차", "units": 900, "title": "[현대] 넥쏘 - 무상수리", "reason": "주행 중 시동 꺼짐 가능성"})[0], "A")
        self.assertEqual(f.classify({"company": "기아", "units": 1204, "title": "[기아] 타스만 - BDC 관련 무상수리", "reason": "실내등이 꺼지지 않을 가능성"})[0], "B")
        self.assertEqual(f.classify({"company": None, "units": 500000, "title": "[포르쉐] 화재", "reason": "화재"})[0], "C")

    def test_safety_words_with_particles_12_19(self):
        # 12-19 운영: 4922 BMW 520d '뒤차 축으로의 동력 전달이 중단되어 차량의 구동력이 상실될 수 있음'이 안전 낱말 없이 B
        bmw = f.classify({"company": "BMW코리아", "units": 1, "title": "[비엠더블유] BMW 520d - 추진축 관련 무상수리",
                          "reason": "마찰 부식 및 마모가 진행될 수 있으며, 이런 경우 차량의 구동력이 상실될 수 있음"})
        self.assertEqual(bmw[0], "A")
        self.assertIn("동력상실", bmw[1])
        stall = f.classify({"company": "현대차", "units": 300, "title": "[현대] 쏘나타 - 무상수리", "reason": "정차 시 시동이 꺼질 가능성"})
        self.assertEqual(stall, ("A", "안전 관련 낱말(시동꺼)"))
        fuel = f.classify({"company": "기아", "units": 300, "title": "[기아] K5 - 무상수리", "reason": "연료가 누출될 가능성"})
        self.assertEqual(fuel, ("A", "안전 관련 낱말(연료누출)"))
        # 낱말 사이 조사가 아닌 것은 그대로 안 잡는다
        self.assertEqual(f.classify({"company": "기아", "units": 300, "title": "[기아] 니로 - 무상수리", "reason": "출력 저하 경고등 점등 가능성"})[0], "B")


class Collect(unittest.TestCase):
    def test_board_brand_slip_and_pedal_action_12_01(self):
        # 12-01 운영 4902: 머리말·제작사 칸은 기아인데 차명 ODYSSEY·PILOT, 첨부 '혼다_…' — 혼다로 고치고 어긋남을 남긴다.
        # '브레이크 페달을 떼어도 재시동이 되지 않을 수 있음'은 제동 결함 낱말이 아니다(대상 258대 → B)
        x = {"company": "기아", "detail": "ok", "title": "[기아] ODYSSEY 등 2차종 - 스타터 모터 관련 무상수리", "maker": "기아 주식회사", "model": "ODYSSEY, PILOT",
             "units": 258, "attach": ["혼다_스타터 모터 무상수리 고객통지문.pdf"],
             "reason": "스타터 모터 출력이 저하되어 아이들 스탑(공회전 제한) 상태에서 브레이크 페달을 떼어도 차량 재시동이 되지 않을 수 있음이 확인됨에 따른 무상수리"}
        f.fix_brand(x)
        self.assertEqual((x["company"], x["brandConflict"]), ("혼다코리아", {"board": "기아", "found": "혼다코리아", "by": "첨부·차명"}))
        self.assertEqual(f.classify(x), ("B", "출입처 브랜드 무상수리 공지"))
        f.fix_brand(x)                                               # 다음 실행에도 같은 결과
        self.assertEqual(x["company"], "혼다코리아")
        ok = {"company": "기아", "detail": "ok", "title": "[기아] K8 - 계기판", "model": "K8", "attach": ["기아_안내문.pdf"], "units": 300, "reason": "브레이크 경고등 오작동"}
        f.fix_brand(ok)
        self.assertNotIn("brandConflict", ok)
        self.assertEqual(f.classify(ok)[0], "A")                     # 제동 결함 낱말은 그대로

    def test_audi_notice_with_group_importer_maker_is_audi_12_19(self):
        # 12-19 운영 4917: 머리말 '[아우디]', 제작사 칸 '폭스바겐그룹코리아 주식회사'(아우디 수입사), 첨부 '아우디_…' — 폭스바겐으로 갈려
        # 헛 ⚠(첨부와 어긋남)가 붙었다. 머리말이 먼저다
        self.assertEqual(f.brand_of("[아우디] A7 55 TFSI e qu. Premium - 고전압배터리 컨트롤유닛 소프트웨어 관련 무상수리", "폭스바겐그룹코리아 주식회사"), "아우디코리아")
        self.assertEqual(f.brand_of("[폭스바겐] ID.4 - 무상수리", "폭스바겐그룹코리아 주식회사"), "폭스바겐코리아")
        self.assertEqual(f.brand_of("[무상수리] 안내", "폭스바겐그룹코리아 주식회사"), "폭스바겐코리아")   # 머리말로 못 가르면 제작사 칸
        self.assertIsNone(f.brand_of("[포르쉐] 타이칸 - 무상수리", "포르쉐코리아"))
        # 예전 규칙으로 저장된 글(company 아우디코리아, brandConflict board 폭스바겐코리아)도 다음 실행에 어긋남 표시가 빠진다
        x = {"company": "아우디코리아", "detail": "ok", "title": "[아우디] A7 55 TFSI e qu. Premium - 고전압배터리 컨트롤유닛 소프트웨어 관련 무상수리",
             "maker": "폭스바겐그룹코리아 주식회사", "model": "A7 55 TFSI e qu. Premium", "units": 14,
             "attach": ["아우디_고전압배터리 컨트롤유닛 소프트웨어 무상수리 고객통지문.pdf"],
             "brandConflict": {"board": "폭스바겐코리아", "found": "아우디코리아", "by": "첨부"}}
        f.fix_brand(x)
        self.assertNotIn("brandConflict", x)
        self.assertEqual(x["company"], "아우디코리아")

    def test_first_run_is_baseline_except_last_two_days(self):
        site = Site([K8, TASMAN, OLD_HYUNDAI] + OLD, DETAILS)
        sec, check = f.collect(None, NOW, site, sleep=nosleep)
        self.assertEqual(check["status"], "ok")
        self.assertEqual((check["pages"], check["returned"], check["total"]), (4, 20, 4177))
        self.assertEqual((check["newPosts"], check["newBeat"]), (2, 2))
        by = {x["no"]: x for x in sec["items"]}
        self.assertTrue(by["4874"]["isNew"] and not by["4874"]["baseline"])
        self.assertEqual((by["4874"]["tier"], by["4874"]["units"], by["4874"]["company"]), ("A", 77043, "기아"))
        self.assertEqual(by["4875"]["tier"], "B")
        # 열흘 전 현대차 글: 기준선(새 항목 아님)이지만 상세는 읽어 둔다
        self.assertTrue(by["4871"]["baseline"] and not by["4871"]["isNew"])
        self.assertEqual((by["4871"]["units"], by["4871"]["company"]), (3300, "현대차"))
        # 출입처 아닌 글은 상세를 열지 않는다
        self.assertEqual(sorted(site.opened), ["4871", "4874", "4875"])
        self.assertEqual(by["4870"]["tier"], "C")
        # 글마다 주소가 겹치지 않는다(처리 장부가 주소로 가리기 때문)
        self.assertEqual(by["4874"]["url"], "https://www.car.go.kr/ri/grts/list.do#4874")
        self.assertEqual(len({x["url"] for x in sec["items"]}), len(sec["items"]))

    def test_next_run_reads_only_until_seen_and_announces_new_posts(self):
        base = [TASMAN, OLD_HYUNDAI] + OLD
        first, _ = f.collect(None, NOW, Site(base, DETAILS), sleep=nosleep)
        site = Site([K8] + base, DETAILS)
        sec, check = f.collect(first, NOW + dt.timedelta(hours=5), site, sleep=nosleep)
        self.assertEqual(site.pages, [1, 2])          # 2쪽이 본 글뿐이라 거기서 멈춤
        self.assertEqual((check["newPosts"], check["newBeat"], check["detailsRead"]), (1, 1, 1))
        by = {x["no"]: x for x in sec["items"]}
        self.assertTrue(by["4874"]["isNew"])
        self.assertFalse(by["4875"]["isNew"])         # 지난 실행의 새 글은 이제 새 글 아님
        self.assertFalse(by["4875"]["baseline"])      # 그래도 기준선 글로 바뀌지는 않는다
        again, check2 = f.collect(sec, NOW + dt.timedelta(hours=8), Site([K8] + base, DETAILS), sleep=nosleep)
        self.assertEqual((check2["newPosts"], check2["pages"]), (0, 1))
        self.assertEqual(len(again["items"]), len(sec["items"]))

    def test_stored_posts_with_swapped_cells_are_fixed_once(self):
        # 11-22: 4884가 고치기 전에 이미 저장됐다 — 상세는 새 글만 읽으니 저장분을 다음 실행이 바로잡는다
        first, _ = f.collect(None, NOW, Site([TASMAN, OLD_HYUNDAI] + OLD, DETAILS), sleep=nosleep)
        x = next(i for i in first["items"] if i["no"] == "4875")
        x.update(detail="ok", reason="ECU 데이터 리프로그래밍", action="주행 중 시동 꺼짐 가능성이 확인됨에 따른 무상수리")
        sec, _ = f.collect(first, NOW + dt.timedelta(hours=5), Site([TASMAN, OLD_HYUNDAI] + OLD, DETAILS), sleep=nosleep)
        y = next(i for i in sec["items"] if i["no"] == "4875")
        self.assertTrue(y["swapped"])
        self.assertEqual((y["reason"][:5], y["action"]), ("주행 중 ", "ECU 데이터 리프로그래밍"))
        self.assertIn("주행중시동", y["why"])     # 원인 칸이 바로잡혀 안전 낱말로 다시 등급을 매김
        third, _ = f.collect(sec, NOW + dt.timedelta(hours=8), Site([TASMAN, OLD_HYUNDAI] + OLD, DETAILS), sleep=nosleep)
        self.assertEqual(next(i for i in third["items"] if i["no"] == "4875")["action"], "ECU 데이터 리프로그래밍")   # 두 번 바꾸지 않음

    def test_same_notice_posted_again_is_not_announced_twice_12_12(self):
        # 12-12 운영: 4886·4888 싼타페 웨더 스트립(제목·대수·생산기간 같음)이 둘 다 B로 떴다 — 나중 글은 재게시로 C
        title = "[현대] 싼타페 등 2차종 - 도어 사이드 웨더 스트립 관련 무상수리"
        first_post, again_post = ("4886", title, "2026-11-20"), ("4888", title.replace("등 2차종", "등  2차종"), "2026-11-23")
        other = ("4887", "[현대] 싼타페 - 테일게이트 관련 무상수리", "2026-11-23")
        wd = detail_page("현대자동차(주)", "싼타페 (MX5)", "2,370 대", "도어 웨더스트립과 차체간 점착 소음 발생 가능성", produced="2026-01-21 ~ 2026-09-04")
        details = {"4886": wd, "4888": wd.replace("발생 가능성", "발생할 수 있는 가능성"),
                   "4887": detail_page("현대자동차(주)", "싼타페 (MX5)", "2,370 대", "테일게이트 소음", produced="2026-01-21 ~ 2026-09-04")}
        now = dt.datetime(2026, 11, 20, 16, 30, tzinfo=KST)
        sec, _ = f.collect(None, now, Site([first_post] + OLD, details), sleep=nosleep)
        sec, _ = f.collect(sec, now + dt.timedelta(days=3), Site([again_post, other, first_post] + OLD, details), sleep=nosleep)
        by = {x["no"]: x for x in sec["items"]}
        self.assertEqual(by["4886"]["tier"], "B")
        self.assertNotIn("repostOf", by["4886"])
        self.assertEqual((by["4888"]["tier"], by["4888"]["repostOf"]), ("C", "4886"))
        self.assertIn("재게시", by["4888"]["why"])
        self.assertIn("4886", by["4888"]["why"])
        self.assertEqual(by["4887"]["tier"], "B")       # 제목이 다른 같은 차종 공지는 따로 센다
        self.assertNotIn("repostOf", by["4887"])
        # 다음 실행에도 같다(두 번 붙이지 않음)
        again, _ = f.collect(sec, now + dt.timedelta(days=3, hours=3), Site([again_post, other, first_post] + OLD, details), sleep=nosleep)
        self.assertEqual({x["no"]: x.get("repostOf") for x in again["items"] if x["no"] in ("4886", "4887", "4888")},
                         {"4886": None, "4887": None, "4888": "4886"})

    def test_failures_keep_previous_and_are_not_zero(self):
        first, _ = f.collect(None, NOW, Site([TASMAN] + OLD, DETAILS), sleep=nosleep)
        sec, check = f.collect(first, NOW + dt.timedelta(hours=5), Site([K8, TASMAN] + OLD, fail_list=500), sleep=nosleep)
        self.assertEqual(check["status"], "failed")
        self.assertIn("목록 1쪽 HTTP 500", check["error"])
        self.assertTrue(sec["stale"])
        self.assertEqual(len(sec["items"]), len(first["items"]))
        none, check0 = f.collect(None, NOW, Site([], fail_list=503), sleep=nosleep)
        self.assertIsNone(none)
        self.assertEqual(check0["status"], "failed")
        # 정상 응답인데 글이 한 줄도 없으면 형식 변경 의심 — 0건으로 넘기지 않는다
        _, empty = f.collect(first, NOW + dt.timedelta(hours=5), Site([]), sleep=nosleep)
        self.assertEqual(empty["status"], "failed")
        self.assertIn("형식 변경 의심", empty["error"])

    def test_detail_failure_is_retried_and_budget_overflow_waits(self):
        base = [TASMAN] + OLD
        first, _ = f.collect(None, NOW, Site(base, DETAILS), sleep=nosleep)
        sec, check = f.collect(first, NOW + dt.timedelta(hours=5), Site([K8] + base, DETAILS, fail_detail=["4874"]), sleep=nosleep)
        k8 = next(x for x in sec["items"] if x["no"] == "4874")
        self.assertEqual((k8["detail"], k8["tier"], k8["company"]), ("failed", "B", "기아"))   # 대수를 못 읽었으면 A로 올리지 않는다
        sec2, _ = f.collect(sec, NOW + dt.timedelta(hours=8), Site([K8] + base, DETAILS), sleep=nosleep)
        k8 = next(x for x in sec2["items"] if x["no"] == "4874")
        self.assertEqual((k8["detail"], k8["tier"], k8["units"]), ("ok", "A", 77043))
        # 한 번에 출입처 새 글이 한도보다 많으면 나머지는 다음 실행으로
        many = [(str(5000 - i), f"[기아] 차종 {i} - 무상수리", "2026-11-14") for i in range(15)]
        sec3, check3 = f.collect(first, NOW + dt.timedelta(hours=5), Site(many + base), sleep=nosleep)
        self.assertEqual((check3["detailsRead"], check3["pending"], check3["status"]), (f.DETAIL_BUDGET, 9, "partial"))
        self.assertNotIn("error", check3)        # 읽기 한도는 실패가 아니다 — 원천 상태 화면이 '다음 실행에서 읽음'으로 적는다
        sec4, check4 = f.collect(sec3, NOW + dt.timedelta(hours=8), Site(many + base), sleep=nosleep)
        self.assertEqual((check4["detailsRead"], check4["pending"], check4["newPosts"]), (6, 3, 0))
        sec5, check5 = f.collect(sec4, NOW + dt.timedelta(hours=11), Site(many + base), sleep=nosleep)
        self.assertEqual((check5["detailsRead"], check5["pending"], check5["status"]), (3, 0, "ok"))

    def test_rate_limit_stops_the_run_and_the_next_run_continues(self):
        # 11-14 첫 운영: 0.4초 간격으로 읽다 상세 7번째에 HTTP 429, 그 뒤 403. 이제는 3초 간격, 429·403이 오면 거기서 멈춘다
        base = [TASMAN] + OLD
        first, _ = f.collect(None, NOW, Site(base, DETAILS), sleep=nosleep)
        many = [(str(5000 - i), f"[기아] 차종 {i} - 무상수리", "2026-11-14") for i in range(5)]
        site = Site(many + base, throttle_after=2)
        waits = []
        sec, check = f.collect(first, NOW + dt.timedelta(hours=5), site, sleep=waits.append)
        self.assertEqual(len(site.opened), 3)                    # 429를 받은 뒤로는 더 열지 않는다
        self.assertEqual((check["status"], check["detailsRead"], check["pending"]), ("partial", 2, 3))
        self.assertEqual(check["note"], "상세 읽기 멈춤(HTTP 429) — 다음 실행에서 이어 읽음")
        self.assertNotIn("error", check)
        self.assertTrue(all(w >= 3 for w in waits) and len(waits) >= 4)
        got = {x["no"]: x for x in sec["items"]}
        self.assertEqual([got[str(5000 - i)]["detail"] for i in range(5)], ["ok", "ok", "pending", "pending", "pending"])
        self.assertNotIn("detailTries", got["4998"])             # 실패 횟수로 세지 않는다
        sec2, check2 = f.collect(sec, NOW + dt.timedelta(hours=8), Site(many + base), sleep=nosleep)
        self.assertEqual((check2["status"], check2["detailsRead"], check2["pending"]), ("ok", 3, 0))
        # 첫 운영 때 429·403을 '실패'로 적어 둔 글도 대기로 돌려 다시 읽는다
        old = {**sec2, "items": [dict(x, detail="failed", detailError="HTTP 403", detailTries=1) if x["no"] == "5000" else x for x in sec2["items"]]}
        sec3, check3 = f.collect(old, NOW + dt.timedelta(hours=11), Site(many + base), sleep=nosleep)
        self.assertEqual((next(x for x in sec3["items"] if x["no"] == "5000")["detail"], check3["detailsRead"]), ("ok", 1))

    def test_robots_rules(self):
        base = [TASMAN] + OLD
        blocked = Site(base, robots=Resp("User-agent: *\nDisallow: /ri/\n"))
        sec, check = f.collect(None, NOW, blocked, sleep=nosleep)
        self.assertIsNone(sec)
        self.assertEqual((check["status"], blocked.pages), ("failed", []))      # 막혀 있으면 목록을 부르지 않는다
        self.assertIn("robots.txt가 이 게시판 경로를 막음", check["error"])
        slow = Site(base, robots=Resp("User-agent: *\nCrawl-delay: 86400\n"))
        self.assertEqual(f.collect(None, NOW, slow, sleep=nosleep)[1]["status"], "failed")
        down = Site(base, robots=ConnectionError("x"))
        self.assertIn("robots.txt 확인 실패", f.collect(None, NOW, down, sleep=nosleep)[1]["error"])
        # 12-17: robots.txt 접속 실패는 10초 뒤 한 번만 더(18:54 ConnectTimeout) — 두 번째에 열리면 읽는다
        class Flaky:
            def __init__(self):
                self.n = 0

            def get(self, url, headers=None, timeout=None):
                self.n += 1
                if self.n == 1:
                    raise ConnectionError("x")
                return Resp("User-agent: *\nDisallow: /adm/\n")
        waits = []
        fl = Flaky()
        self.assertEqual(f.robots_allows(fl, sleep=waits.append), (True, "robots.txt 허용"))
        self.assertEqual((fl.n, waits), (2, [f.ROBOTS_RETRY_WAIT]))
        self.assertIn("10초 뒤 다시 물어도", f.collect(None, NOW, down, sleep=nosleep)[1]["error"])
        ai = Site(base, robots=Resp("User-agent: ClaudeBot\nDisallow: /\n"))               # 12-17: AI 수집기 이름을 막으면 읽지 않는다
        check = f.collect(None, NOW, ai, sleep=nosleep)[1]
        self.assertEqual((check["status"], ai.pages), ("failed", []))
        self.assertIn("AI 수집기 이름 또는 RFC 9309 규칙", check["error"])
        for code in (406, 429):                                # 12-17: 요청 꼴 탓·호출 제한은 '없음'이 아니라 판단 보류
            held = Site(base, robots=Resp("", code))
            check = f.collect(None, NOW, held, sleep=nosleep)[1]
            self.assertEqual((check["status"], held.pages), ("failed", []))
            self.assertIn(f"robots.txt 확인 실패(HTTP {code})", check["error"])
        ok = Site(base, DETAILS, robots=Resp("User-agent: *\nDisallow: /adm/\n"))
        self.assertEqual(f.collect(None, NOW, ok, sleep=nosleep)[1]["robots"], "robots.txt 허용")
        self.assertEqual(f.collect(None, NOW, Site(base, DETAILS), sleep=nosleep)[1]["robots"], "robots.txt 없음")


if __name__ == "__main__":
    unittest.main()
