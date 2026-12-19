"""중국 무역구제 공고 감시 — 탐침(12-07 기자 컴퓨터 브라우저)의 실제 무역구제조사국 첫 화면·공고 쪽 HTML 모양으로."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cn_trade_remedy_watch as w  # noqa: E402

NOW = dt.datetime(2026, 12, 7, 12, 20, tzinfo=w.KST)
PPS_T = "商务部公告2026年第62号  公布对原产于日本、美国、韩国和马来西亚的进口聚苯硫醚所适用反倾销措施的期终复审裁定"
ENB_T = "关于发放乙叉降冰片烯反倾销案调查问卷的通知"
NBR_OLD_T = "商务部公告2026年第50号 公布对原产于韩国的进口丁腈橡胶发起反倾销立案调查"
BEEF_T = "关于2026年度牛肉保障措施执行提示信息（十一）"
NBR_NEW_T = "商务部公告2026年第70号 公布对原产于韩国和日本的进口丁腈橡胶反倾销调查初步裁定"
ART = "/myjjdc/art/2026/"


def li(slug, title, date, short=None):
    return (f'<li>\n\t\t\t<a href="{ART}art_{slug}.html" title="{title}" target="_blank">{short or title}</a>\n'
            f'\t\t\t<span>\n\t\t\t\t{date}\n\t\t\t</span>\n\t\t</li>')


def home(*items):
    return ('<html><body><section class="col-lg-6 col-md-6 bjgBox f-mt30"><header class="title"><h3>'
            '<a class="unit-title" href="/myjjdc/index.html" title="贸易救济调查" target="_blank">贸易救济调查</a></h3></header>'
            '<section class="con"><ul class="bjgList_01">' + "".join(items) + '</ul></section></section>'
            '<section><ul class="bjgList_01"><li><a href="/mybldc/art/2026/art_a9e8355f3cf148eca2a0e32c0e3af70a.html" title="商务部公告2026年第41号 延长对美国贸易壁垒调查期限决定">x</a>'
            '<span>2026-09-27</span></li></ul></section></body></html>')


def detail(title, no, day, body):
    y, m, d = day.split("-")
    return ('<html><head><title>' + title + '</title></head><body><section class="main"><div id="artitle" class="art-title">' + title + '</div>'
            '<div class="art-con art-con-bottonmLine"><div class="art-con-gonggao">\n【发布单位】贸易救济局<br>\n'
            f'【发布文号】{no}<br>\n【发文日期】{int(y)}年{int(m)}月{int(d)}日\n</br></br></div></div>'
            '<div id="zoom" class="art-con"><!--文章正文-->' + body + '</div>'
            '<section>信息刊物 《国别贸易投资环境信息》</section><footer>主办单位：中华人民共和国商务部</footer></section></body></html>')


def p(text):
    return f'<p style="text-indent: 32pt;"><span style="font-family: 仿宋_GB2312;">{text}</span></p>'


PPS = detail(PPS_T, "商务部公告2026年第62号", "2026-11-30",
             p("2020年11月30日，商务部发布2020年第53号公告，决定自2020年12月1日起对原产于日本、美国、韩国和马来西亚的进口聚苯硫醚征收反倾销税，"
               "税率为23.3%—220.9%，其中，日本公司25.2%—69.1%，美国公司214.1%—220.9%，韩国公司26.4%—46.8%，马来西亚公司23.3%—40.5%，措施实施期限为5年。")
             + p("国务院关税税则委员会根据商务部的建议作出决定，自2026年12月1日起，对原产于日本、美国、韩国和马来西亚的进口聚苯硫醚继续征收反倾销税，实施期限为5年。")
             + p("日本公司") + p("1.东丽株式会社 26.9%") + p("（Toray Industries, Inc.）")
             + p("韩国公司") + p("1.东丽尖端素材株式会社 26.4%") + p("（Toray Advanced Materials Korea Inc.）")
             + p("2.HDC聚合物株式会社 32.7%") + p("（HDC POLYALL Co.,Ltd.）") + p("3.其他韩国公司 46.8%")
             + p("马来西亚公司") + p("1.大赛璐工程塑料马来西亚有限公司 23.3%") + p("三、征收反倾销税的方法") + p("商务部 2026年11月30日"))
ENB = detail(ENB_T, "", "2026-12-02", p("商务部对原产于欧盟、日本的进口乙叉降冰片烯反倾销调查发放调查问卷。"))
BEEF = detail(BEEF_T, "", "2026-12-01", p("2026年度牛肉保障措施执行提示。"))
NBR_OLD = detail(NBR_OLD_T, "商务部公告2026年第50号", "2026-11-06", p("商务部决定自2026年11月6日起对原产于韩国的进口丁腈橡胶进行反倾销立案调查。"))
NBR_NEW = detail(NBR_NEW_T, "商务部公告2026年第70号", "2026-12-08",
                 p("商务部初步裁定，原产于韩国和日本的进口丁腈橡胶存在倾销。自2026年12月9日起采取保证金形式的临时反倾销措施。")
                 + p("韩国公司") + p("1.锦湖石油化学株式会社 12.5%") + p("（Kumho Petrochemical Co., Ltd.）")
                 + p("2.LG化学株式会社 15.1%") + p("（LG Chem, Ltd.）") + p("3.其他韩国公司 40.2%") + p("日本公司") + p("1.瑞翁株式会社 20.1%"))


class R:
    def __init__(self, status, text=""):
        self.status_code, self.text, self.encoding = status, text, None


def fake(pages, robots=R(404, "404 Not Found"), log=None):
    def get(url, headers=None, timeout=None):
        if log is not None:
            log.append(url)
        if url == w.ROBOTS:
            if isinstance(robots, Exception):
                raise robots
            return robots
        if url in pages:
            v = pages[url]
            if isinstance(v, Exception):
                raise v
            return R(200, v)
        return R(404, "")
    return get


def site(*items, details=None):
    return {w.HOME: home(*items), **{w.SITE + ART + f"art_{k}.html": v for k, v in (details or {}).items()}}


class Parse(unittest.TestCase):
    def test_home_list_takes_the_full_title_attribute_and_date(self):
        rows = w.parse_home(home(li("64eeb9fe1fb948c0a3c4e326421eea08", PPS_T, "2026-11-30", short=PPS_T[:40] + "..."),
                                 li("96aab5d7f0d848739b550182dca3d94a", ENB_T, "2026-12-02")))
        self.assertEqual([(r["title"], r["date"]) for r in rows], [(PPS_T.replace("  ", " "), "2026-11-30"), (ENB_T, "2026-12-02")])   # 빈칸 둘은 하나로
        self.assertTrue(rows[0]["url"].startswith("https://trb.mofcom.gov.cn/myjjdc/art/2026/art_64eeb9fe"))
        self.assertEqual(len(rows), 2)   # 다른 칸(其他对外贸易调查 /mybldc/)은 안 본다

    def test_pps_sunset_ruling_detail(self):
        d = w.parse_detail(PPS)
        self.assertEqual((d["docNo"], d["issued"], d["koreaBody"]), ("商务部公告2026年第62号", "2026-11-30", True))
        # 서술 문장의 '韩国公司26.4%—46.8%'(범위)는 머리말이 아니다 — '韩国公司 1.' 뒤 표만
        self.assertEqual(d["rates"], [{"name": "东丽尖端素材株式会社", "en": "Toray Advanced Materials Korea Inc.", "rate": "26.4%"},
                                      {"name": "HDC聚合物株式会社", "en": "HDC POLYALL Co.,Ltd.", "rate": "32.7%"},
                                      {"name": "其他韩国公司", "en": "", "rate": "46.8%"}])
        self.assertEqual(d["companies"], [])   # 도레이첨단소재·HDC폴리올은 출입처 아님
        # 12-12: 끝줄 '其他韩国公司'는 회사 이름이 아니라 그 밖의 한국 업체 일괄 세율 — 우리말로
        e = {"duty": "반덤핑", "kind": "일몰 재심 판정", "title": "t", "productKo": "PPS", "productCn": "聚苯硫醚", "date": "2026-11-30", "korea": True, "detail": d}
        self.assertIn("HDC POLYALL Co.,Ltd. 32.7% · 그 밖의 한국 업체 46.8%", w.event_text(e))
        self.assertNotIn("其他韩国公司", w.event_text(e))

    def test_kinds_products_and_duties(self):
        self.assertEqual([w.kind_of(t) for t in (PPS_T, ENB_T, NBR_OLD_T, NBR_NEW_T, BEEF_T)],
                         ["일몰 재심 판정", "질문서 배포", "조사 개시", "예비 판정", "집행 안내"])
        self.assertEqual(w.kind_of("商务部公告2025年第77号 关于对原产于日本、美国、韩国和马来西亚的进口聚苯硫醚所适用的反倾销措施进行期终复审调查的公告"),
                         "일몰 재심 개시")
        self.assertEqual(w.product_of(PPS_T)[:2], ("聚苯硫醚", "폴리페닐렌설파이드(PPS)"))
        self.assertFalse(w.product_of(PPS_T)[3])   # 출입처가 만드는 품목이 아님
        self.assertEqual(w.product_of(NBR_OLD_T)[1:], ("니트릴고무(NBR)", ["NBR", "니트릴고무"], True))
        self.assertEqual(w.duty_of("对原产于韩国的进口不锈钢发起反补贴立案调查"), "반보조금(상계관세)")

    def test_beat_names_in_chinese_and_english(self):
        d = w.parse_detail(NBR_NEW)
        self.assertEqual(d["companies"], ["LG화학", "금호석유화학"])
        self.assertEqual([r["rate"] for r in d["rates"]], ["12.5%", "15.1%", "40.2%"])   # 일본 칸은 빼고
        self.assertEqual(w.beat_names("浦项未来M株式会社"), [])   # 포스코퓨처엠은 포스코가 아니다

    def test_robots(self):
        self.assertTrue(w.robots_ok("User-agent: Baiduspider\nDisallow: /template\n"))
        self.assertFalse(w.robots_ok("User-agent: Baiduspider\nDisallow:/css\n\nUser-Agent: *\nDisallow:/\n"))   # www.mofcom.gov.cn 꼴
        self.assertFalse(w.robots_ok("User-agent: ClaudeBot\nDisallow: /myjjdc/\n"))
        self.assertTrue(w.robots_ok("User-agent: *\nDisallow: /cms_files/\n"))
        self.assertFalse(w.robots_ok("User-agent: *\nDisallow: *\n"))                      # 12-17: RFC 9309 패턴 — 전부 막음
        self.assertFalse(w.robots_ok("User-agent: *\nDisallow: /*jjdc\n"))


class Run(unittest.TestCase):
    def test_first_run_is_a_baseline_except_korean_notices_from_the_last_14_days(self):
        pages = site(li("64eeb9fe1fb948c0a3c4e326421eea08", PPS_T, "2026-11-30"), li("96aab5d7f0d848739b550182dca3d94a", ENB_T, "2026-12-02"),
                     li("3f2f1aa2be664d78b8dee4fe43de8627", BEEF_T, "2026-12-01"), li("0000000000000000000000000000aaaa", NBR_OLD_T, "2026-11-06"),
                     details={"64eeb9fe1fb948c0a3c4e326421eea08": PPS, "96aab5d7f0d848739b550182dca3d94a": ENB,
                              "3f2f1aa2be664d78b8dee4fe43de8627": BEEF, "0000000000000000000000000000aaaa": NBR_OLD})
        doc = w.run(NOW, None, get=fake(pages), sleep=lambda s: None)
        self.assertEqual((doc["status"], doc["fresh"]), ("ok", 1))
        self.assertEqual([e["title"] for e in doc["entries"]], [PPS_T.replace("  ", " "), NBR_OLD_T])   # 한국 없는 ENB·소고기는 안 남김
        ev = doc["events"][0]
        self.assertEqual((ev["id"], ev["tier"], ev["kind"]), ("cntr:64eeb9fe1fb948c0a3c4", "B", "중국 무역구제(일몰 재심 판정)"))
        self.assertIn("한국 업체 세율 Toray Advanced Materials Korea Inc. 26.4% · HDC POLYALL Co.,Ltd. 32.7% · 그 밖의 한국 업체 46.8%", ev["text"])
        self.assertIn("품목 폴리페닐렌설파이드(PPS)(聚苯硫醚)", ev["text"])
        self.assertTrue(next(e for e in doc["entries"] if e["title"] == NBR_OLD_T)["baseline"])   # 11-06 — 14일 밖, 기준선
        self.assertEqual(len(doc["seen"]), 4)

    def test_budget_carry_over_keeps_the_baseline_date_rule(self):
        items = [li(f"{i:032x}", NBR_OLD_T.replace("第50号", f"第{50 + i}号"), "2026-11-06") for i in range(5)]
        pages = site(*items, details={f"{i:032x}": NBR_OLD.replace("第50号", f"第{50 + i}号") for i in range(5)})
        first = w.run(NOW, None, get=fake(pages), sleep=lambda s: None)
        self.assertEqual((len(first["seen"]), first["checks"][0]["detailPending"], first["fresh"]), (4, 1, 0))
        second = w.run(NOW + dt.timedelta(hours=5), first, get=fake(pages), sleep=lambda s: None)
        self.assertEqual((len(second["seen"]), second["fresh"]), (5, 0))   # 첫 목록의 옛 공고 — 다음 실행에 읽어도 새 항목 아님

    def test_new_preliminary_ruling_naming_beats_is_A(self):
        base = site(li("64eeb9fe1fb948c0a3c4e326421eea08", PPS_T, "2026-11-30"), details={"64eeb9fe1fb948c0a3c4e326421eea08": PPS})
        first = w.run(NOW, None, get=fake(base), sleep=lambda s: None)
        later = site(li("1111111111111111111111111111bbbb", NBR_NEW_T, "2026-12-08"), li("64eeb9fe1fb948c0a3c4e326421eea08", PPS_T, "2026-11-30"),
                     details={"1111111111111111111111111111bbbb": NBR_NEW, "64eeb9fe1fb948c0a3c4e326421eea08": PPS})
        log = []
        doc = w.run(NOW + dt.timedelta(days=1), first, get=fake(later, log=log), sleep=lambda s: None)
        self.assertEqual(doc["fresh"], 1)
        ev = next(e for e in doc["events"] if "丁腈橡胶" in e["text"])
        self.assertEqual((ev["tier"], ev["companies"], ev["product"], ev["productWords"]), ("A", ["LG화학", "금호석유화학"], "니트릴고무(NBR)", ["NBR", "니트릴고무"]))
        self.assertIn("본문에 출입처 LG화학·금호석유화학", ev["text"])
        self.assertEqual(sum(1 for u in log if "64eeb9fe" in u), 0)   # 이미 본 공고는 다시 안 읽는다

    def test_robots_block_or_failure_reads_nothing_and_keeps_the_last_result(self):
        pages = site(li("64eeb9fe1fb948c0a3c4e326421eea08", PPS_T, "2026-11-30"), details={"64eeb9fe1fb948c0a3c4e326421eea08": PPS})
        first = w.run(NOW, None, get=fake(pages), sleep=lambda s: None)
        log = []
        blocked = w.run(NOW + dt.timedelta(hours=5), first, get=fake(pages, robots=R(200, "User-agent: *\nDisallow: /\n"), log=log), sleep=lambda s: None)
        self.assertEqual((blocked["status"], blocked["checks"][0]["error"], log), ("failed", "robots.txt가 막음 — 읽지 않음", [w.ROBOTS]))
        self.assertEqual(blocked["entries"], first["entries"])
        down = w.run(NOW + dt.timedelta(hours=5), first, get=fake(pages, robots=ConnectionError("x")), sleep=lambda s: None)
        self.assertEqual((down["status"], down["checks"][0]["error"], down["stale"]), ("failed", "robots.txt ConnectionError", True))
        # 12-17: robots.txt 504(20:20 실행)는 10초 뒤 한 번만 더 — 두 번째에 열리면 읽는다. 429는 다시 묻지 않는다
        seq = [R(504, ""), R(404, "")]
        waits = []
        self.assertEqual(w.robots_check(lambda u, timeout=None: seq.pop(0), sleep=waits.append), (True, None))
        self.assertEqual(waits, [w.ROBOTS_RETRY_WAIT])
        seq2, waits2 = [R(429, ""), R(404, "")], []
        self.assertEqual(w.robots_check(lambda u, timeout=None: seq2.pop(0), sleep=waits2.append), (None, "robots.txt HTTP 429"))
        self.assertEqual(waits2, [])
        for code in (406, 429):                                # 12-17: 요청 꼴 탓·호출 제한은 '없음 = 허용'이 아니라 미확인
            log = []
            held = w.run(NOW + dt.timedelta(hours=5), first, get=fake(pages, robots=R(code, ""), log=log), sleep=lambda s: None)
            self.assertEqual((held["status"], held["checks"][0]["error"], log), ("failed", f"robots.txt HTTP {code}", [w.ROBOTS]))

    def test_home_5xx_is_asked_once_more_12_19(self):
        # 12-18 21:20 실행: 첫 화면 HTTP 504 한 번으로 실패 → 주말 내내 실패로 남았다. 5xx는 10초 뒤 한 번만 더
        pages = site(li("64eeb9fe1fb948c0a3c4e326421eea08", PPS_T, "2026-11-30"), details={"64eeb9fe1fb948c0a3c4e326421eea08": PPS})

        def flaky(codes):
            left = list(codes)

            def get(url, headers=None, timeout=None):
                if url == w.HOME and left:
                    return R(left.pop(0), "")
                return fake(pages)(url, headers, timeout)
            return get
        waits = []
        doc = w.run(NOW, None, get=flaky([504]), sleep=waits.append)
        self.assertEqual((doc["status"], doc["fresh"]), ("ok", 1))
        self.assertEqual(waits.count(w.ROBOTS_RETRY_WAIT), 1)
        down = w.run(NOW, None, get=flaky([504, 503]), sleep=lambda s: None)
        self.assertEqual((down["status"], down["checks"][0]["error"]), ("failed", "HTTP 503"))
        waits = []
        held = w.run(NOW, None, get=flaky([403]), sleep=waits.append)   # 4xx는 다시 묻지 않는다
        self.assertEqual((held["status"], held["checks"][0]["error"], waits.count(w.ROBOTS_RETRY_WAIT)), ("failed", "HTTP 403", 0))

    def test_connection_error_goes_through_the_worker_relay_12_07(self):
        # 12-07 첫 실행(GitHub): robots.txt ConnectionError — 첫 화면은 직접 열린다. 연결 실패만 중계, HTTP 응답(403 등)은 그대로
        pages = site(li("64eeb9fe1fb948c0a3c4e326421eea08", PPS_T, "2026-11-30"), details={"64eeb9fe1fb948c0a3c4e326421eea08": PPS})
        calls = []

        def relay(url, token):
            calls.append((url, token))
            return (404, None, "원 사이트 HTTP 404(중계)") if url == w.ROBOTS else (200, pages[url], None)
        doc = w.run(NOW, None, get=fake(pages, robots=ConnectionError("reset")), sleep=lambda s: None, relay_token="t" * 20, relay=relay)
        self.assertEqual((doc["status"], doc["fresh"], doc["checks"][0]["relayed"], calls), ("ok", 1, 1, [(w.ROBOTS, "t" * 20)]))
        # 중계도 안 되면 robots.txt 확인 못 함 — 읽지 않는다
        down = w.run(NOW, None, get=fake(pages, robots=ConnectionError("reset")), sleep=lambda s: None, relay_token="t" * 20,
                     relay=lambda url, token: (0, None, "중계 ReadTimeout"))
        self.assertEqual((down["status"], down["checks"][0]["error"]), ("failed", "robots.txt ConnectionError·중계 ReadTimeout"))
        # 중계 열쇠가 없으면 예전처럼 실패만
        self.assertEqual(w.run(NOW, None, get=fake(pages, robots=ConnectionError("reset")), sleep=lambda s: None)["checks"][0]["error"], "robots.txt ConnectionError")
        # 403은 중계하지 않는다(우회 안 함) — robots.txt 4xx는 '없음'으로 허용이지만 첫 화면 403은 실패
        blocked = dict(pages)
        blocked[w.HOME] = None
        def get403(url, headers=None, timeout=None):
            if url == w.HOME:
                return R(403, "Forbidden")
            return fake(pages)(url, headers, timeout)
        r403 = w.run(NOW, None, get=get403, sleep=lambda s: None, relay_token="t" * 20, relay=lambda u, t: self.fail("relay"))
        self.assertEqual((r403["status"], r403["checks"][0]["error"]), ("failed", "HTTP 403"))

    def test_unread_notice_is_tried_again(self):
        pages = site(li("64eeb9fe1fb948c0a3c4e326421eea08", PPS_T, "2026-11-30"), details={"64eeb9fe1fb948c0a3c4e326421eea08": TimeoutError("t")})
        doc = w.run(NOW, None, get=fake(pages), sleep=lambda s: None)
        self.assertEqual((doc["status"], doc["checks"][0]["status"], doc["seen"], doc["checks"][0]["detailPending"]), ("partial", "partial", [], 1))
        pages[w.SITE + ART + "art_64eeb9fe1fb948c0a3c4e326421eea08.html"] = PPS
        again = w.run(NOW + dt.timedelta(hours=5), doc, get=fake(pages), sleep=lambda s: None)
        self.assertEqual(again["fresh"], 1)   # 첫 목록이어도 발문일 14일 안


if __name__ == "__main__":
    unittest.main()
