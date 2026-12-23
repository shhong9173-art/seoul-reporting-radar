"""노조 성명·보도자료: 11-03 탐침 148 실제 그누보드 모양(금속노조 ce_B12 목록 줄·글의 <title>·bo_v_info 작성일·bo_v_con, 화섬식품노조
갤러리 목록)으로 글 번호·제목·시각·본문, 출입처 이름 규칙(포스코퓨처엠 제외·기아 지부), A/B·본문에만 있으면 한 단계 내림, 첫 실행 기준선,
본 글 다시 안 읽음, 글 읽기 실패는 다음 실행에 다시, 게시판 실패는 미확인."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import union_watch as w  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 3, 21, 30, tzinfo=KST)


def kmwu_list(ids, bo="ce_B12"):
    rows = "".join(f'<tr class=""> <td class="td_subject"> <a href="https://kmwu.kr/bbs/board.php?bo_table={bo}&amp;wr_id={i}"> 제목 {i} </a> </td> <td class="td_date">2026-11-03</td> </tr>' for i in ids)
    return ('<table> <tbody> <tr class="bo_notice"> <td class="td_subject"> <a href="https://kmwu.kr/bbs/board.php?bo_table=ce_B12&amp;wr_id=219977"> 금속노조 관련 보도 참조사항 </a> </td>'
            '<td class="td_date">2025-06-05</td> </tr>' + rows + "</tbody></table>")


def kctfu_list(bo, ids):
    return '<ul id="team_ul">' + "".join(f'<li class="gall_li "> <a href="https://kctfu.org/bbs/board.php?bo_table={bo}&amp;wr_id={i}" class="gall_img"></a>'
                                          f'<div class="gall_txt"><a href="https://kctfu.org/bbs/board.php?bo_table={bo}&amp;wr_id={i}" class="gall_li_tit"> 글 {i} </a></div></li>' for i in ids) + "</ul>"


def kmwu_post(title, body, when="26-11-03 14:12"):
    return (f"<html><head><title>{title} &gt; 보도자료/성명 | 전국금속노동조합</title></head><body><section id=\"bo_v_info\"> 페이지 정보 작성자 대변인 "
            f"작성일 {when} 조회 12회 </section><section id=\"bo_v_atc\"><div id=\"bo_v_con\"><p>{body}</p></div></section></body></html>")


def kctfu_post(title, body, when="26-11-03 21:34"):
    return (f"<html><body><h2 id=\"bo_v_title\"><span class=\"bo_v_cate\">보도자료</span> {title} </h2><div id=\"bo_v_info\" class=\"flex\"> 작성자 교선국장 "
            f"작성일 {when} 0 조회수 1 </div><div id=\"bo_v_con\">{body}</div></body></html>")


POSTS = {
    ("ce_B12", "220888"): kmwu_post("[보도자료] 현대위아 특수사업부 노동자들, 일방적 분할 매각 중단 촉구", "금속노조 현대위아지회는 3일 특수사업부 분할 매각 계획 철회를 요구했다."),
    ("ce_B12", "220887"): kmwu_post("[보도자료] 금호타이어 광주공장 끼임 사고 노동자 중상", "금호타이어 광주공장에서 2일 밤 노동자가 설비에 끼이는 사고가 났다."),
    ("ce_B12", "220886"): kmwu_post("[성명] 노동절 집회 안내", "전국 각 지부가 참여한다. 포스코퓨처엠 지회도 함께한다."),
    ("ce_B12", "220885"): kmwu_post("[성명] 원청 교섭 거부 규탄", "현대제철 비정규직지회는 원청 현대제철이 교섭을 거부하고 있다고 밝혔다."),
    ("bodo", "469"): kctfu_post("LG화학지회, 성과급 기준 공개 요구", "화섬식품노조 LG화학지회는 회사에 성과급 산정 기준 공개를 요구했다."),
}


class R:
    def __init__(self, status=200, text=""):
        self.status_code, self.text = status, text


def fake(lists, posts=POSTS, fail=()):
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        bo, wid = params.get("bo_table"), params.get("wr_id")
        calls.append((bo, wid))
        if bo in fail or (bo, wid) in fail:
            raise type("ConnectTimeout", (Exception,), {})("x")
        if wid:
            return R(200, posts[(bo, wid)])
        return R(200, lists[bo])
    return get, calls


class Parse(unittest.TestCase):
    def test_list_and_post(self):
        self.assertEqual(w.list_ids(kmwu_list(["220888", "220887"]), "ce_B12"), ["219977", "220888", "220887"])
        self.assertEqual(w.list_ids(kctfu_list("bodo", ["469", "468"]), "bodo"), ["469", "468"])
        p = w.parse_post(POSTS[("ce_B12", "220888")])
        self.assertEqual((p["title"], p["date"]), ("[보도자료] 현대위아 특수사업부 노동자들, 일방적 분할 매각 중단 촉구", "2026-11-03T14:12:00+09:00"))
        self.assertTrue(p["body"].startswith("금속노조 현대위아지회는 3일"))
        q = w.parse_post(POSTS[("bodo", "469")])
        self.assertEqual((q["title"], q["date"]), ("LG화학지회, 성과급 기준 공개 요구", "2026-11-03T21:34:00+09:00"))

    def test_body_stops_before_list_button_and_footer(self):
        # 11-27 운영(kmwu.kr ce_B13 217660 실제 모양): 이미지 소식지 글의 앞부분이 목록 단추·바닥글(중앙선거관리위원회·로그인·주소)까지 읽혔다
        page = ('<html><head><title>[충남원청투본] 18호 &lt;현대제철 원청교섭 개시, 본격적 투쟁은 지금부터&gt; &gt; 지역소식 | 전국금속노동조합</title></head><body>'
                '<section id="bo_v_info"> 작성일 26-11-27 18:31 </section><section id="bo_v_atc"><div id="bo_v_img"><a class="view_image"><img src="x.jpg" alt=""></a></div> '
                '<div id="bo_v_con"><p>[충남원청투본] 18호 &lt;현대제철 원청교섭 개시, 본격적 투쟁은 지금부터&gt;&nbsp;</p></div> </section> '
                '<div id="bo_v_bot"> <ul class="bo_v_com"> <li><a href="./board.php?bo_table=ce_B13&amp;page=" class="btn_b01">목록</a></li> </ul> </div> </article> '
                '<script> function board_move(href) {} </script> <div id="ft"> <div class="ft_link"><a href="http://vote.kmwu.kr/">중앙선거관리위원회</a></div> '
                '<ul><li><a href="/bbs/login.php">로그인</a></li></ul> 서울시 중구 정동길 5(정동 22-2) 경향신문사 별관 6층 TEL. 02-2670-9555</div></body></html>')
        p = w.parse_post(page)
        self.assertEqual(p["body"], "[충남원청투본] 18호 <현대제철 원청교섭 개시, 본격적 투쟁은 지금부터>")
        self.assertEqual(p["date"], "2026-11-27T18:31:00+09:00")
        # 표지가 없는 글(화섬식품노조 모양)은 그대로
        self.assertTrue(w.parse_post(POSTS[("bodo", "469")])["body"])

    def test_body_lead_skips_title_and_press_contact_header(self):
        # 12-12 운영: 금속노조 글 넷 모두 '앞부분'이 제목 되풀이·배포 머리·대변인 휴대전화로 채워졌다
        title = "[취재요청] 포스코 사내하청업체 기획폐업 규탄 기자회견"
        body = (f"{title} 전국금속노동조합 포항지부 2026년 12월 9일 배포 | 지부장 홍길동 | 전화 054)000-0000 | 담당 김철수 부장 010-0000-0000 "
                "포스코 사내하청업체가 불법파견 소송 중인 노동자들을 겨냥해 기획폐업을 했다고 지부는 주장했다.")
        self.assertTrue(w.body_lead(body, title).startswith("포스코 사내하청업체가 불법파견 소송 중인"))
        body2 = ("금속노조 대변인 010-0000-0000 press@example.org | 텔레그램 t.me/example [기자회견문] 한국지엠과 산업은행의 협약 만료를 앞두고 "
                 "글로벌 GM의 한국사업장 운영행태가 또다시 위태로운 국면으로 치닫고 있다.")
        self.assertTrue(w.body_lead(body2, "[보도자료] 규탄 기자회견").startswith("[기자회견문] 한국지엠과"))
        plain = "금호타이어 광주공장에서 2일 밤 노동자가 설비에 끼이는 사고가 났다. 문의 010-0000-0000"
        self.assertEqual(w.body_lead(plain, "[보도자료] 금호타이어 사고"), plain)   # 머리 칸 낱말이 없으면 그대로
        get, _ = fake({"ce_B12": kmwu_list(["220890"]), "bodo": kctfu_list("bodo", [])}, posts={**POSTS, ("ce_B12", "220890"): kmwu_post(title, body)})
        prev = w.run(NOW, get=fake({"ce_B12": kmwu_list([]), "bodo": kctfu_list("bodo", [])})[0], sleep=lambda s: None)
        doc = w.run(NOW + dt.timedelta(hours=3), prev, get=get, sleep=lambda s: None)
        post = next(p for p in doc["posts"] if p["id"].endswith(":220890"))
        self.assertTrue(post["excerpt"].startswith("포스코 사내하청업체가"))
        self.assertNotIn("010-", post["excerpt"])

    def test_body_lead_survives_invisible_chars_and_header_only_name_12_23(self):
        # 12-23: 12-14~12-16 한국지엠지부 글 셋의 '앞부분'이 여전히 제목·배포 머리·휴대전화로 시작 — 폭 없는 빈칸·다른 줄표가 섞이면
        # 제목 대조와 전화번호 찾기가 둘 다 빗나간다
        z = "\u200b"
        title = "[취재요청] 부평 자동차 공장 아카이빙 상영"
        body = (f"[취재요청]{z} 부평 자동차 공장 아카이빙 상영 전국금속노동조합 한국지엠지부 2026년 12월 15일 배포 | 지부장 안규백 | "
                f"취재 문의 : 엄상진 대외정책실장 010\u20113560{z}-3431 | https://www.example.kr 공장이 멈춘 뒤에도 무엇이 생산되는가? "
                "부평 공장의 기록을 다룬 영화를 함께 본다.")
        get, _ = fake({"ce_B12": kmwu_list(["220961"]), "bodo": kctfu_list("bodo", [])}, posts={**POSTS, ("ce_B12", "220961"): kmwu_post(title, body)})
        prev = w.run(NOW, get=fake({"ce_B12": kmwu_list([]), "bodo": kctfu_list("bodo", [])})[0], sleep=lambda s: None)
        doc = w.run(NOW + dt.timedelta(hours=3), prev, get=get, sleep=lambda s: None)
        post = next(p for p in doc["posts"] if p["id"].endswith(":220961"))
        self.assertFalse(post["inTitle"])                       # 이름(한국지엠)은 머리 칸 지부 이름에만
        self.assertNotIn("배포", post["excerpt"])
        self.assertNotIn("3431", post["excerpt"])
        self.assertIn("공장이 멈춘 뒤에도", post["excerpt"])

    def test_names_and_tiers(self):
        self.assertEqual(w.beats_in("포스코퓨처엠 지회"), [])
        self.assertEqual(w.beats_in("포스코 노사, 임단협 본교섭 재개"), ["포스코"])
        self.assertEqual(w.beats_in("기아지부 조합원 정보 유출"), ["기아"])
        self.assertEqual(w.beats_in("기아대책 후원"), [])
        self.assertEqual(w.beats_in("영풍 석포제련소 노동자"), ["영풍"])
        self.assertEqual(w.tier_of("현대위아 분할 매각 중단 촉구", "", True), "A")
        self.assertEqual(w.tier_of("성과급 기준 공개 요구", "", True), "B")
        self.assertEqual(w.tier_of("원청 교섭 거부 규탄", "", False), "B")   # 이름이 본문에만 — A→B
        # 11-22 운영: 본문 끝 단체 소개의 '포스코 퇴직자 폐암' 한 줄 — 이름이 앞 600자 밖에만 있고 앞뒤 80자에 사건 낱말이 없으면 C
        story = "3D프린터를 수업에 쓰던 교사의 희귀암이 공무상 재해로 인정됐다. 같은 사유로 숨진 교사의 유족도 인정을 요구했다. " * 10
        tail = ("위해 대법원 판단까지 받을 생각이라고 전해졌다. 한편, 직업성·환경성암환자찾기119(직업성암119)는 2021년부터 '암도 산재다!'를 외치며 "
                "포스코 퇴직자와 학교 급식실 노동자 폐암, 그리고 3D프린터 육종암 집단 산재신청을 진행했다. 화섬식품노조는 민주노총 소속으로 석유화학, 섬유, 식품업을 비롯해")
        self.assertGreater(len(story), 600)
        self.assertEqual(w.tier_of("교사 희귀암 공무상 재해 인정, 같은 사유로 사망한 교사도 인정 요구", story + tail, False, ["포스코"]), "C")
        self.assertEqual(w.tier_of("교사 희귀암 공무상 재해 인정, 같은 사유로 사망한 교사도 인정 요구", tail, False, ["포스코"]), "B")   # 앞부분에 있으면 그대로
        near = story + "원청 기아, 현대글로비스는 납품단가 인상하라. 자동차부품 물류 하청노동자 파업하면 기아 멈춘다."
        self.assertEqual(w.tier_of("[취재요청] 현대글로비스광주지회 전면파업 경고 기자회견", near, False, ["기아"]), "B")   # 뒤쪽이어도 이름 가까이 '파업'
        self.assertEqual(w.tier_of("원청 교섭 거부 규탄", "현대제철 비정규직지회는 원청 현대제철이 교섭을 거부하고 있다고 밝혔다.", False, ["현대제철"]), "B")


class Run(unittest.TestCase):
    def test_baseline_then_new_posts(self):
        lists = {"ce_B12": kmwu_list(["220884"]), "bodo": kctfu_list("bodo", ["468"]), "news": kctfu_list("news", ["972"]),
                 "ce_B13": kmwu_list(["217654"], "ce_B13")}
        get, calls = fake(lists)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual(doc["status"], "complete")
        self.assertFalse([c for c in calls if c[1]])   # 기준선은 글을 열지 않는다
        self.assertEqual([c.get("note") for c in doc["checks"]], ["첫 실행 기준선"] * 4)
        lists2 = dict(lists, ce_B12=kmwu_list(["220888", "220887", "220886", "220885", "220884"]), bodo=kctfu_list("bodo", ["469", "468"]))
        get2, calls2 = fake(lists2)
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        self.assertNotIn(("ce_B12", "220884"), calls2)   # 본 글은 다시 안 읽음
        # 금속노조 누리집은 robots.txt Crawl-delay 때문에 게시판마다 한 실행에 2개까지 — 나머지는 다음 실행
        self.assertEqual([c for c in calls2 if c[0] == "ce_B12" and c[1]], [("ce_B12", "220888"), ("ce_B12", "220887")])
        doc3 = w.run(NOW + dt.timedelta(hours=6), doc2, get=get2, sleep=lambda s: None)
        ev = {e["id"]: e for e in doc3["events"]}
        self.assertEqual(sorted((e["company"], e["tier"]) for e in ev.values()),
                         [("LG화학", "B"), ("금호타이어", "A"), ("현대위아", "A"), ("현대제철", "B")])
        wia = ev["un:ce_B12:220888"]
        self.assertIn("금속노조 보도자료/성명 「[보도자료] 현대위아 특수사업부 노동자들, 일방적 분할 매각 중단 촉구」(2026-11-03 14:12)", wia["text"])
        self.assertIn("노조 발표(한쪽 주장) — 회사 입장·사실관계 확인", wia["text"])
        self.assertEqual(wia["url"], "https://www.kmwu.kr/bbs/board.php?bo_table=ce_B12&wr_id=220888")
        self.assertIn("이름은 본문에만", ev["un:ce_B12:220885"]["text"])
        self.assertNotIn("un:ce_B12:220886", ev)   # 포스코퓨처엠만 — 출입처 아님
        self.assertEqual(len([p for p in doc3["posts"]]), 4)

    def test_crawl_delay_between_kmwu_requests(self):
        # 11-08: kmwu.kr robots.txt Crawl-delay 180 — 금속노조 누리집 요청 앞에는(처음 빼고) 181초, 화섬식품노조는 2초
        lists = {"ce_B12": kmwu_list(["220884"]), "bodo": kctfu_list("bodo", ["468"]), "news": kctfu_list("news", ["972"]),
                 "ce_B13": kmwu_list(["217654"], "ce_B13")}
        doc = w.run(NOW, None, get=fake(lists)[0], sleep=lambda s: None)
        posts = {**POSTS, ("ce_B13", "217655"): kmwu_post("구미지부 소식지 44호", "LS전선 구미공장 지회가 파업 찬반투표를 한다.")}
        lists2 = dict(lists, ce_B12=kmwu_list(["220888", "220884"]), ce_B13=kmwu_list(["217655", "217654"], "ce_B13"))
        naps = []
        get2, calls2 = fake(lists2, posts=posts)
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=naps.append)
        self.assertEqual(calls2, [("ce_B12", None), ("ce_B12", "220888"), ("bodo", None), ("news", None), ("ce_B13", None), ("ce_B13", "217655")])
        self.assertEqual(naps, [181.0, 2.0, 2.0, 181.0, 181.0])   # 금속노조로 돌아올 때도 181초(마지막 요청부터 따지지 않고 넉넉히)
        ev = {e["id"]: e for e in doc2["events"]}
        self.assertEqual(ev["un:ce_B13:217655"]["company"], "LS전선")
        self.assertIn("금속노조 지역소식(지부·지회)", ev["un:ce_B13:217655"]["text"])

    def test_failures(self):
        lists = {"ce_B12": kmwu_list(["220884"]), "bodo": kctfu_list("bodo", ["468"]), "news": kctfu_list("news", ["972"]),
                 "ce_B13": kmwu_list(["217654"], "ce_B13")}
        doc = w.run(NOW, None, get=fake(lists)[0], sleep=lambda s: None)
        lists2 = dict(lists, ce_B12=kmwu_list(["220888", "220884"]))
        doc2 = w.run(NOW, doc, get=fake(lists2, fail=(("ce_B12", "220888"), "news"))[0], sleep=lambda s: None)
        by = {c["source"]: c for c in doc2["checks"]}
        self.assertEqual((by["금속노조 보도자료/성명"]["status"], by["화섬식품노조 주요소식"]["status"], doc2["status"]), ("partial", "failed", "partial"))
        self.assertNotIn("220888", doc2["seen"]["https://www.kmwu.kr|ce_B12"])   # 다음 실행에 다시
        allfail = w.run(NOW, doc, get=fake(lists, fail=("ce_B12", "bodo", "news", "ce_B13"))[0], sleep=lambda s: None)
        self.assertEqual(allfail["status"], "failed")


if __name__ == "__main__":
    unittest.main()


class Events(unittest.TestCase):
    # 12-05: 금속노조 ce_B12 220909 실제 글(12-05 열람)의 '■ 일시 : 2026년 11월 17일(화) 13시 이후 (…)', '■ 장소 : 국회 본관 앞 계단'
    REAL = ("■ 제목 : 현대차그룹사 그룹사 3대 핵심 요구안 공표 및 65세 정년연장 입법 촉구 기자회견 ■ 일시 : 2026년 11월 17일(화) 13시 이후 "
            "(금속노조 기자회견 종료 후) ■ 장소 : 국회 본관 앞 계단 ■ 주최 : 현대차그룹사 노조")

    def test_event_of(self):
        self.assertEqual(w.event_of("[취재요청] 현대차그룹사 그룹사 3대 핵심 요구안 공표 및 65세 정년연장 입법 촉구 기자회견", self.REAL, "2026-11-16T10:00:00+09:00"),
                         {"date": "2026-11-17", "time": "13:00 이후", "place": "국회 본관 앞 계단"})
        # 연도 없음·오후·반·해 넘김·장소 뒤 '- 주최'
        self.assertEqual(w.event_of("[취재요청] 결의대회", "일시: 1월 8일(목) 오후 2시 반 장소: 울산공장 본관 앞 - 주최 지부", "2026-12-28T10:00"),
                         {"date": "2027-01-08", "time": "14:30", "place": "울산공장 본관 앞"})
        self.assertIsNone(w.event_of("[성명] 파업 지지", "일시 : 2026년 11월 17일", "2026-11-16"))      # 행사 글이 아니면 안 읽음
        self.assertIsNone(w.event_of("[취재요청] 기자회견", "장소만 있음 ■ 장소 : 국회", "2026-11-16"))   # 일시 없으면 None
        self.assertEqual(w.event_of("[취재요청] 기자회견", "■ 일시 : 11월 31일", "2026-11-16"), None)    # 없는 날짜

    def test_run_stores_event(self):
        lists = {"ce_B12": kmwu_list(["220884"]), "bodo": kctfu_list("bodo", ["468"]), "news": kctfu_list("news", ["972"]),
                 "ce_B13": kmwu_list(["217654"], "ce_B13")}
        get, _ = fake(lists)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        posts = {**POSTS, ("ce_B12", "220909"): kmwu_post("[취재요청] 현대자동차 65세 정년연장 촉구 기자회견", self.REAL, "26-11-03 10:00")}
        get2, _ = fake(dict(lists, ce_B12=kmwu_list(["220909", "220884"])), posts)
        doc2 = w.run(NOW + dt.timedelta(hours=3), doc, get=get2, sleep=lambda s: None)
        post = next(x for x in doc2["posts"] if x["id"] == "un:ce_B12:220909")
        self.assertEqual(post["event"], {"date": "2026-11-17", "time": "13:00 이후", "place": "국회 본관 앞 계단"})


class FollowUps(unittest.TestCase):
    def test_press_release_after_a_press_call_for_the_same_event_is_c(self):
        # 11-15~11-19 운영(금속노조 보도자료/성명, 제목 그대로): 같은 기자회견이 [취재요청]·[보도자료] 두 줄씩 B
        board = "금속노조 보도자료/성명"
        rows = [("un:ce_B12:220908", "2026-11-15T19:31:00+09:00", "[취재요청] 동희오토 민주노조 인정! 노동조건 향상! 기아차 원청 결단 촉구 기자회견", "B"),
                ("un:ce_B12:220909", "2026-11-16T09:36:00+09:00", "[취재요청] 현대차그룹사 그룹사 3대 핵심 요구안 공표 및 65세 정년연장 입법 촉구 기자회견", "B"),
                ("un:ce_B12:220912", "2026-11-16T14:33:00+09:00", "[보도자료] 동희오토 민주노조 인정! 노동조건 향상! 기아차 원청 결단 촉구 기자회견", "B"),
                ("un:ce_B12:220918", "2026-11-17T15:51:00+09:00", "[보도자료] 현대차그룹사 그룹사 3대 핵심 요구안 공표 및 65세 정년연장 입법 촉구 기자회견 발언문", "B"),
                ("un:ce_B12:220919", "2026-11-17T16:28:00+09:00", "[성명]원청교섭 거부 현대차, 정부는 언제까지 방치할 건가", "A"),
                ("un:ce_B12:220930", "2026-11-25T10:00:00+09:00", "[보도자료] 동희오토 민주노조 인정! 노동조건 향상! 기아차 원청 결단 촉구 기자회견", "B")]  # 열흘 뒤 — 다른 행사로 본다
        events = [{"id": i, "detectedAt": at, "title": t, "tier": tier, "board": board, "text": t} for i, at, t, tier in rows]
        posts = {i: {"id": i, "tier": tier} for i, _, _, tier in rows}
        w.fold_followups(events, posts)
        w.fold_followups(events, posts)
        by = {e["id"]: e for e in events}
        self.assertEqual([by[i]["tier"] for i, *_ in rows], ["B", "B", "C", "C", "A", "B"])
        self.assertEqual(by["un:ce_B12:220912"]["followOf"], "un:ce_B12:220908")
        self.assertEqual(by["un:ce_B12:220918"]["text"].count("같은 행사 글을 먼저 알림"), 1)
        self.assertIn("— 11-16 같은 행사 글을 먼저 알림(C)", by["un:ce_B12:220918"]["text"])
        self.assertEqual(posts["un:ce_B12:220912"]["tier"], "C")
        # 다른 게시판의 같은 제목은 따로 본다
        other = [{"id": "x1", "detectedAt": "2026-11-15T10:00:00+09:00", "title": rows[0][2], "tier": "B", "board": board, "text": ""},
                 {"id": "x2", "detectedAt": "2026-11-15T11:00:00+09:00", "title": rows[0][2], "tier": "B", "board": "금속노조 지역소식(지부·지회)", "text": ""}]
        w.fold_followups(other, {})
        self.assertEqual([e["tier"] for e in other], ["B", "B"])

