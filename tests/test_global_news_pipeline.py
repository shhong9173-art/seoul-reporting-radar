"""Offline checks for global RSS source-first duplicate and translator reuse."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from global_news_pipeline import AI_TRANSLATION_VERSION,SUMMARY_VERSION,shortlist,summarize_selected,translate_selected


def item(title,url,score=70,published="2026-10-16T09:00:00+09:00",summary="Original context"):
    return {"title":title,"url":url,"globalScore":score,"published":published,"summary":summary}


class FirstSeenMemory(unittest.TestCase):
    def test_item_pushed_out_of_top60_keeps_its_first_seen_12_06(self):
        from datetime import datetime, timedelta
        now = datetime(2026, 12, 6, 5, 51, tzinfo=gc.KST)
        oci = {"url": "https://www.pv-magazine.com/2026/12/02/oci", "title": "OCI Holdings signs long-term polysilicon supply deal"}
        # 12-02 21:00 처음 봄 → 다음 실행에 60건 밖(지난 global.json에 없음) → 12-06에 다시 들어옴
        mem = gc.remember_first_seen([dict(oci)], [], {}, "2026-12-02T21:00:00+09:00", now - timedelta(days=3))
        rows = [dict(oci, url="https://news.google.com/rss/articles/x")]           # 다시 들어올 때 구글 뉴스 주소여도 제목으로
        mem2 = gc.remember_first_seen(rows, [], mem, "2026-12-06T05:51:28+09:00", now)
        self.assertEqual(rows[0]["firstSeen"], "2026-12-02T21:00:00+09:00")
        self.assertEqual(len(mem2), 3)                                               # 주소 둘 + 제목 하나(해시 열쇠)
        self.assertTrue(all(len(k) == 18 for k in mem2))
        # 지난 60건에 있던 시각이 기억표보다 이르면 그것을 쓴다, 처음 보는 것은 지금
        new = [{"url": "https://e/1", "title": "New"}]
        gc.remember_first_seen(new, [{"url": "https://e/1", "firstSeen": "2026-12-05T00:00:00+09:00"}], {}, "2026-12-06T05:51:28+09:00", now)
        self.assertEqual(new[0]["firstSeen"], "2026-12-05T00:00:00+09:00")
        fresh = [{"url": "https://e/2", "title": "Fresh"}]
        gc.remember_first_seen(fresh, [], mem2, "2026-12-06T05:51:28+09:00", now)
        self.assertEqual(fresh[0]["firstSeen"], "2026-12-06T05:51:28+09:00")
        # 14일 지난 기억은 지운다
        self.assertEqual(gc.remember_first_seen([], [], {"u:0123456789abcdef": "2026-11-01T00:00:00+09:00"}, "x", now), {})

class FeedErrorSummary(unittest.TestCase):
    def test_backoff_feeds_are_not_counted_as_search_errors_12_06(self):
        checks = [{"category": "Automotive News", "status": "transport_or_xml_error", "errorType": "BackoffAfterRefusal"},
                  {"category": "Tire Business", "status": "transport_or_xml_error", "errorType": "BackoffAfterRefusal"},
                  {"category": "pv magazine", "status": "transport_or_xml_error", "errorType": "HTTPError"},
                  {"category": "출입처·철강비철", "status": "transport_or_xml_error", "errorType": "URLError"},
                  {"category": "Reuters", "status": "checked_recent_rows"}]
        self.assertEqual(gc.feed_error_summary(checks),
                         f"빙 뉴스 검색 오류 1/{len(gc.QUERIES)} · 매체 RSS 오류 1/{len(gc.PUBLISHER_FEEDS)} · 거절로 쉬는 매체 RSS 2")


class GlobalNewsPipelineTests(unittest.TestCase):
    def test_headline_deduplication_before_translation_and_score_cap(self):
        raw=[
          item(" EV   tariff news ","https://news.example/a",score=90,published="2026-10-16T06:00:00+09:00"),
          item("ev tariff news","https://news.example/a",score=90,published="2026-10-16T08:00:00+09:00"),
          item("Hyundai US plant","https://news.example/b",score=70),
          item("Battery deal","https://news.example/c",score=85)
        ]
        ordered=shortlist(raw,limit=2)
        self.assertEqual([x["title"] for x in ordered],["ev tariff news","Battery deal"])
        self.assertEqual(len(ordered),2)

    def test_reuse_requires_full_article_text_url_identity(self):
        old=item("Korean EV signal","https://news.example/a")
        old.update({"koTitle":"한국 전기차 신호","koSummary":"기존 요약",
                    "translationStatus":"translated","summaryTranslationStatus":"translated"})
        fresh=item("Korean EV signal","https://news.example/a")
        called=[]
        def translator(t):
            called.append(t)
            return ("번역한 "+t,"translated")
        reuse=translate_selected([fresh],translator,previous=[old],workers=2)
        self.assertEqual(reuse[0]["koTitle"],"한국 전기차 신호")
        self.assertTrue(reuse[0]["translationCacheUsed"])
        self.assertEqual(called,[])
        changed=item("Korean EV signal","https://news.example/a",summary="Changed context")
        result=translate_selected([changed],translator,previous=[old],workers=2)
        self.assertFalse(result[0]["translationCacheUsed"])
        self.assertEqual(len(called),2)

    def test_translate_only_shortlisted_rows_and_no_fake_translation(self):
        rows=[item("Title "+str(i),"https://news.example/"+str(i),score=i) for i in range(14)]
        selected=shortlist(rows,limit=3)
        called=[]
        def translator(t):
            called.append(t)
            return ("한국어 제목","translated")
        translated=translate_selected(selected,translator,previous=[],workers=2)
        self.assertEqual(len(translated),3)
        self.assertEqual(len(called),6)
        self.assertEqual([x["title"] for x in translated],[x["title"] for x in selected])

    def test_failed_title_kept_untranslated_and_summary_failure_explicit(self):
        # 12-18: 번역기가 모두 실패한 기사는 버리지 않고 영어 원제로 남긴다(다음 실행에서 다시 번역)
        rows=[item("Untranslatable","https://news.example/0"),
              item("Valid title","https://news.example/1"),
              item("Boom","https://news.example/2")]
        def translator(t):
            if t=="Untranslatable":return ("Untranslatable","translation_failed")
            if t=="Original context":return ("Original context","translation_failed")
            if t=="Boom":raise RuntimeError("translator down")
            return ("유효한 제목","translated")
        result=translate_selected(rows,translator,workers=1)
        self.assertEqual([x["title"] for x in result],["Untranslatable","Valid title","Boom"])
        for failed in (result[0],result[2]):
            self.assertEqual((failed["koTitle"],failed["koSummary"],failed["translationStatus"],failed["translationCacheUsed"]),
                             ("","","translation_failed",False))
        self.assertEqual(result[1]["koSummary"],"")
        self.assertEqual(result[1]["summaryTranslationStatus"],"translation_failed")
        self.assertEqual(result[1]["translationStatus"],"translated")
        # 번역 안 된 지난 줄은 다시 쓰지 않는다 — 다음 실행에서 다시 번역
        again=translate_selected([rows[0]],lambda t:("다시 번역됨","translated"),previous=[result[0]],workers=1)
        self.assertEqual((again[0]["koTitle"],again[0]["translationCacheUsed"]),("다시 번역됨",False))

    def test_bad_budget_rejected(self):
        with self.assertRaises(ValueError):shortlist([],limit=100)
        with self.assertRaises(ValueError):
            translate_selected([],lambda s:(s,"already_ko"),workers=15)


sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import global_collector as gc  # noqa: E402


class BeatFirstOrder(unittest.TestCase):
    """12-18: 번역·요약 차례는 출입처 외신 먼저(한도가 중간에 바닥나도 레이더로 가는 기사가 먼저), 결과 순서는 그대로"""
    def test_translate_and_summarize_beat_rows_first_keep_order(self):
        rows=[{"title":f"General {i}","url":f"https://example.org/g{i}","summary":"","published":"2026-12-18T00:00:00+09:00"} for i in range(3)]
        rows.append({"title":"Hyundai Steel wins order","url":"https://example.org/b","summary":"","published":"2026-12-18T00:00:00+09:00","beatCompanies":["현대제철"]})
        seen=[]
        def translator(text):
            seen.append(text)
            return ("번역 "+text,"translated_ai")
        out=translate_selected(rows,translator,workers=1)
        self.assertEqual(seen[0],"Hyundai Steel wins order")                       # 출입처 기사부터 번역
        self.assertEqual([x["title"] for x in out],[x["title"] for x in rows])     # 결과 순서는 그대로
        asked=[]
        def summarizer(title,text):
            asked.append(title)
            return "요약 문장입니다. 두 번째 문장입니다."
        with_text=[{**x,"articleText":"Body text for "+x["title"]} for x in out]
        summed=summarize_selected(with_text,summarizer,workers=1)
        self.assertEqual(asked[0],"Hyundai Steel wins order")
        self.assertEqual([x["title"] for x in summed],[x["title"] for x in rows])
        self.assertTrue(all("articleText" not in x for x in summed))


class BeatShortlist(unittest.TestCase):
    def test_beat_items_are_kept_beyond_the_score_cut(self):
        from scripts.global_news_pipeline import shortlist_with_beats
        def row(i, score, beat=False):
            return {"title": f"story {i}", "url": f"https://x/{i}", "published": f"2026-11-01T0{i % 10}:00:00+09:00",
                    "globalScore": score, "globalBeat": beat, "beatCompanies": ["LG화학"] if beat else []}
        raw = [row(i, 90) for i in range(5)] + [row(10 + i, 55, beat=True) for i in range(3)]
        got = shortlist_with_beats(raw, limit=5, beat_limit=2)
        self.assertEqual(len(got), 7)
        self.assertEqual(sum(1 for x in got if x["globalBeat"]), 2)
        self.assertEqual(len(shortlist_with_beats(raw, limit=8, beat_limit=2)), 8)   # 이미 든 출입처 외신은 겹치지 않는다


class GlobalCollectorBeatTests(unittest.TestCase):
    """11-01 기자 요청: 출입처(철강·전력기기·에너지·화학·타이어) 외신, 국내 매체 영문판 제외, 제목뿐인 설명은 요약으로 번역하지 않음."""

    def test_refusing_publisher_feed_backs_off_and_counts_as_unchecked(self):
        # 11-01 오후부터 Crain RSS 3곳이 HTTPError — 15~20분마다 같은 거절을 받았다. 1·2·4…24시간 쉬었다가 다시 묻는다.
        from datetime import datetime, timedelta
        now = datetime(2026, 11, 3, 10, 0, tzinfo=gc.KST)
        calls = []

        def parse(name, url):
            calls.append(name)
            if name == "Tire Business":
                gc.GLOBAL_FEED_CHECKS.append({"category": name, "globalFeed": True, "status": "transport_or_xml_error", "recentRows": 0,
                                              "errorType": "HTTPError", "durationMs": 5})
                return []
            return [{"title": "ok", "source": name}]
        feeds = [("Tire Business", "https://www.tirebusiness.com/arc/outboundfeeds/rss/"), ("Electrek", "https://electrek.co/feed/")]
        gc.GLOBAL_FEED_CHECKS.clear()
        rows, b = gc.fetch_publishers(feeds, {}, now, parse=parse)
        self.assertEqual((len(rows), b["Tire Business"]["failures"], b["Tire Business"]["until"]), (1, 1, "2026-11-03T11:00:00+09:00"))
        gc.GLOBAL_FEED_CHECKS.clear()
        rows, b2 = gc.fetch_publishers(feeds, b, now + timedelta(minutes=20), parse=parse)       # 쉬는 중: 묻지 않음
        self.assertEqual(calls.count("Tire Business"), 1)
        skip = next(c for c in gc.GLOBAL_FEED_CHECKS if c["category"] == "Tire Business")
        self.assertEqual((skip["status"], skip["errorType"]), ("transport_or_xml_error", "BackoffAfterRefusal"))
        self.assertEqual(b2["Tire Business"], b["Tire Business"])
        gc.GLOBAL_FEED_CHECKS.clear()
        _, b3 = gc.fetch_publishers(feeds, b2, now + timedelta(hours=1, minutes=5), parse=parse)  # 다시 묻고 또 거절 → 2시간
        self.assertEqual((b3["Tire Business"]["failures"], b3["Tire Business"]["since"]), (2, "2026-11-03T10:00:00+09:00"))
        self.assertEqual(b3["Tire Business"]["until"], "2026-11-03T13:05:00+09:00")
        _, b4 = gc.fetch_publishers(feeds, {"Electrek": {"failures": 9, "until": "2026-11-03T09:00:00+09:00"}}, now, parse=parse)
        self.assertNotIn("Electrek", b4)                                                           # 다시 열리면 지움
        gc.GLOBAL_FEED_CHECKS.clear()

    def test_publisher_robots_blocking_ai_agents_is_not_read_12_17(self):
        # 12-17 탐침: electrek 등 다섯 곳이 robots.txt로 AI 수집기 이름(ClaudeBot 등)을 막는데 15~20분마다 읽어 왔다
        from datetime import datetime, timedelta
        now = datetime(2026, 12, 17, 21, 0, tzinfo=gc.KST)
        robots_calls, calls = [], []
        texts = {"https://electrek.co/robots.txt": (200, "User-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /\n\nUser-agent: *\nDisallow: /wp-admin/\n"),
                 "https://insideevs.com/robots.txt": (200, "User-agent: *\nDisallow: /search\n"),
                 "https://www.offshorewind.biz/robots.txt": (429, ""),
                 "https://www.autonews.com/robots.txt": (403, "")}

        def fetch(url):
            robots_calls.append(url)
            return texts[url]

        def parse(name, url):
            calls.append(name)
            return [{"title": "ok", "source": name}]
        feeds = [("Electrek", "https://electrek.co/feed/"), ("InsideEVs", "https://insideevs.com/rss/articles/all/"),
                 ("offshoreWIND.biz", "https://www.offshorewind.biz/feed/"), ("Automotive News", "https://www.autonews.com/arc/outboundfeeds/rss/")]
        gc.GLOBAL_FEED_CHECKS.clear()
        rb = gc.PublisherRobots({}, now, fetch=fetch)
        rows, b = gc.fetch_publishers(feeds, {"offshoreWIND.biz": {"failures": 26, "until": "2026-12-17T20:00:00+09:00"}}, now, parse=parse, robots=rb)
        self.assertEqual(calls, ["InsideEVs", "Automotive News"])                     # 막힘·robots 미확인은 피드를 부르지 않는다(403 robots = 없음)
        self.assertEqual(rb.blocked(), ["Electrek"])
        self.assertIn("claudebot ← Disallow: /", rb.memo["Electrek"]["rule"])
        self.assertIsNone(rb.memo["offshoreWIND.biz"]["allowed"])
        unk = next(c for c in gc.GLOBAL_FEED_CHECKS if c["category"] == "offshoreWIND.biz")
        self.assertEqual((unk["status"], unk["errorType"]), ("transport_or_xml_error", "RobotsUnknown"))
        self.assertFalse(any(c["category"] == "Electrek" for c in gc.GLOBAL_FEED_CHECKS))    # 막힘은 실패로 세지 않는다
        self.assertEqual(b["offshoreWIND.biz"]["failures"], 26)                         # 쉬는 표는 그대로(피드를 안 불렀다)
        self.assertEqual(b["offshoreWIND.biz"]["robotsUnknown"], 429)                    # robots.txt를 못 읽어 안 읽는 중
        # 하루 안에는 robots.txt를 다시 읽지 않는다(미확인은 6시간)
        robots_calls.clear()
        rb2 = gc.PublisherRobots(rb.memo, now + timedelta(hours=5), fetch=fetch)
        gc.GLOBAL_FEED_CHECKS.clear()
        gc.fetch_publishers(feeds, {}, now + timedelta(hours=5), parse=parse, robots=rb2)
        self.assertEqual(robots_calls, [])
        rb3 = gc.PublisherRobots(rb.memo, now + timedelta(hours=7), fetch=fetch)
        gc.GLOBAL_FEED_CHECKS.clear()
        gc.fetch_publishers(feeds, {}, now + timedelta(hours=7), parse=parse, robots=rb3)
        self.assertEqual(robots_calls, ["https://www.offshorewind.biz/robots.txt"])
        robots_calls.clear()
        rb4 = gc.PublisherRobots(rb.memo, now + timedelta(hours=25), fetch=fetch)
        gc.GLOBAL_FEED_CHECKS.clear()
        gc.fetch_publishers(feeds, {}, now + timedelta(hours=25), parse=parse, robots=rb4)
        self.assertEqual(len(robots_calls), 4)
        # 주소가 바뀐 매체는 기억을 쓰지 않는다
        robots_calls.clear()
        rb5 = gc.PublisherRobots({"Electrek": {**rb.memo["Electrek"], "url": "https://electrek.co/old/"}}, now, fetch=fetch)
        self.assertFalse(rb5("Electrek", "https://electrek.co/feed/"))
        self.assertEqual(robots_calls, ["https://electrek.co/robots.txt"])
        gc.GLOBAL_FEED_CHECKS.clear()

    def test_word_boundaries_not_substrings(self):
        self.assertEqual(gc.hits(gc.INDUSTRY_RE, "every business needs less seven"), 0)       # ev·ess 부분 문자열 아님
        self.assertEqual(gc.hits(gc.KOREA_RE, "social media associated"), 0)                 # oci 아님
        self.assertGreaterEqual(gc.hits(gc.INDUSTRY_RE, "korea zinc smelter expands ev battery"), 3)
        self.assertGreaterEqual(gc.hits(gc.KOREA_RE, "hyosung heavy industries wins transformer order"), 1)

    def test_domestic_english_outlets_are_excluded(self):
        for name in ("The Korea Herald", "Yonhap News Agency", "KED Global", "BusinessKorea", "Korea JoongAng Daily", "The Elec"):
            self.assertTrue(gc.DOMESTIC_EN.search(name), name)
        for name in ("Reuters", "Bloomberg", "Nikkei Asia", "Financial Times", "Utility Dive"):
            self.assertFalse(gc.DOMESTIC_EN.search(name), name)

    def test_beat_search_keeps_only_foreign_outlets(self):
        for name in ("Reuters", "Bloomberg.com", "Nikkei Asia", "Financial Times", "Fastmarkets", "MINING.COM", "Utility Dive", "pv magazine"):
            self.assertTrue(gc.FOREIGN_OK.search(name), name)
        for name in ("BigGo Finance", "TradingView", "Yahoo Finance", "WBRZ", "UA.NEWS", "헤럴드경제"):
            self.assertFalse(gc.FOREIGN_OK.search(name), name)
        # 11-02 탐침 109: 업계 전문지·통신은 받고, 주가 모음·보도자료 배포는 그대로 뺀다
        for name in ("Manufacturing Dive", "Data Center Dynamics", "Tire Review Magazine", "Modern Tire Dealer", "GMK Center", "upi", "EC&M"):
            self.assertTrue(gc.FOREIGN_OK.search(name), name)
        for name in ("Business Wire", "PR Newswire", "GlobeNewswire", "www.marketscreener.com", "Investing.com", "Stock Titan", "Groupie"):
            self.assertFalse(gc.FOREIGN_OK.search(name), name)

    def test_us_plant_search_alone_takes_us_local_outlets_12_06(self):
        """12-06: 출입처 미국 공장 검색은 현지 매체(WBRZ·Louisiana Illuminator 등)도 받고, 일반 출입처 이름 검색은 여전히 외신만."""
        import datetime as _dt
        now=_dt.datetime.now(gc.KST).strftime("%a, %d %b %Y %H:%M:%S +0900")
        def it(title,src):
            return (f"<item><title>{title} - {src}</title><link>https://news.google.com/rss/articles/{abs(hash(title))}</link><pubDate>{now}</pubDate>"
                    f"<description>{title}</description><source url=\"https://x.example\">{src}</source></item>")
        xml=("<rss><channel>"+it("Hyundai-POSCO gets air permit for $5.8 billion Ascension Parish steel mill","WBRZ")
             +it("Judge stops meeting to approve $400M for Hyundai steel mill dock","Louisiana Illuminator")
             +it("Hyundai Metaplant hiring event draws crowd","Yahoo")+"</channel></rss>").encode()
        orig=gc.get
        try:
            gc.get=lambda url,timeout=15: xml
            plant=gc.parse("출입처·미국 공장(루이지애나·조지아)",'"Hyundai-POSCO"')
            steel=gc.parse("출입처·철강비철",'"Hyundai Steel"')
        finally:
            gc.get=orig
        self.assertEqual([(r["sourceName"],r["beatCompanies"]) for r in plant],
                         [("WBRZ",["포스코","현대제철"]),("Louisiana Illuminator",["현대제철"])])   # 주가·포털 모음(Yahoo)은 여기서도 뺀다
        self.assertTrue(all(r["globalBeat"] for r in plant))
        self.assertEqual(steel,[])
        self.assertIn('"Hyundai Metaplant"', dict(gc.QUERIES)["출입처·미국 공장(루이지애나·조지아)"])
        self.assertFalse(gc.FOREIGN_OK.search("WBRZ"))

    def test_us_plant_charity_drives_are_not_plant_news_12_12(self):
        """12-12: WSFA 장난감 기부 행사가 '현대차 앨라배마 공장' B로 떴다 — 물품 모으기 행사는 공장 소식이 아니다."""
        for t in ("Hyundai Motor Manufacturing Alabama holds 22nd annual Toys for Tots drive",
                  "Kia Georgia employees host coat drive for local shelter", "Hyundai Metaplant food drives collect 10,000 meals"):
            self.assertTrue(gc.US_COMMUNITY.search(t), t)
        for t in ("Hyundai Motor Manufacturing Alabama adds third shift at Montgomery plant",
                  "Hyundai Metaplant drives up battery output", "Kia Georgia plant to build new EV model"):
            self.assertFalse(gc.US_COMMUNITY.search(t), t)

    def test_hyundai_posco_joint_venture_is_hyundai_steel_not_hyundai_motor_12_06(self):
        self.assertEqual(gc.beat_companies("Port approves $400M dock financing for Hyundai-POSCO mill"),["포스코","현대제철"])
        self.assertEqual(gc.beat_companies("Hyundai Posco Louisiana Steel signs power deal"),["포스코","현대제철"])
        self.assertEqual(gc.beat_companies("Crucible Metals breaks ground in Clarksville"),["고려아연"])
        self.assertEqual(gc.beat_companies("Hyundai Metaplant adds third shift"),["현대차"])
        self.assertEqual(gc.beat_companies("HMGMA named best for vets employer"),["현대차"])
        # 12-06: HD현대일렉트릭 미국 법인·전기차 제목·트레일러 회사
        self.assertEqual(gc.beat_companies("Hyundai Power Transformers expands Alabama plant"),["HD현대일렉트릭"])
        self.assertEqual(gc.beat_companies("HD Hyundai Electric unit Hyundai Power Transformers USA adds line"),["HD현대일렉트릭"])
        self.assertEqual(gc.beat_companies("Hyundai electric SUV sales jump in November"),["현대차"])
        self.assertEqual(gc.beat_companies("Hyundai Electric & Energy Systems wins order"),[])
        self.assertEqual(gc.beat_companies("Hyundai Translead opens trailer plant"),[])
        # 12-06 #1450 회귀: 동국 규칙이 주석에 묻혀 빠졌던 것
        self.assertEqual(gc.beat_companies("Dongkuk Steel to idle Incheon rebar line"),["동국제강"])
        self.assertEqual(gc.beat_companies("Dongkuk CM color steel exports rise"),["동국씨엠"])
        names=[ko for _,ko in gc.BEAT_EN]
        for ko in ("포스코","현대제철","동국씨엠","동국제강","세아제강","고려아연","LS전선","대한전선","한화솔루션","LG화학","롯데케미칼","한국타이어","현대모비스","현대차","기아"):
            self.assertIn(ko,names)

    def test_us_plant_searches_are_short_and_need_beat_names_12_06(self):
        plant=[q for n,q in gc.QUERIES if n.startswith("출입처·미국 공장")]
        self.assertEqual(len(plant),3)
        self.assertTrue(all(q.count(" OR ")<=3 for q in plant))   # 넷 넘게 묶으면 구글이 관련도 순 옛 기사만 준다(12-06)
        import datetime as _dt
        now=_dt.datetime.now(gc.KST).strftime("%a, %d %b %Y %H:%M:%S +0900")
        xml=("<rss><channel>"
             f"<item><title>Christmas spirit fills Yamacraw Square - WSAV-TV</title><link>https://news.google.com/rss/articles/c</link><pubDate>{now}</pubDate>"
             "<description>Holiday celebration downtown</description><source url=\"https://www.wsav.com\">WSAV-TV</source></item>"
             f"<item><title>Crucible Metals tackles questions on environment - Clarksville Now</title><link>https://news.google.com/rss/articles/d</link><pubDate>{now}</pubDate>"
             "<description>Crucible Metals session</description><source url=\"https://clarksvillenow.com\">Clarksville Now</source></item>"
             "</channel></rss>").encode()
        orig=gc.get
        try:
            gc.get=lambda url,timeout=15: xml
            rows=gc.parse("출입처·미국 공장(테네시·버지니아)",plant[2])
        finally:
            gc.get=orig
        self.assertEqual([(r["sourceName"],r["beatCompanies"]) for r in rows],[("Clarksville Now",["고려아연"])])
        # 12-07: 버지니아 체서피크 현지 매체(WHRO·Virginia Business)도 받는다 — 제목은 형식 예시
        xml_va=("<rss><channel>"
                f"<item><title>LS GreenLink tower work continues in Chesapeake - WHRO Public Media</title><link>https://news.google.com/rss/articles/h</link><pubDate>{now}</pubDate>"
                "<description>LS GreenLink Chesapeake</description><source url=\"https://www.whro.org\">WHRO Public Media</source></item>"
                f"<item><title>LS GreenLink adds jobs at Chesapeake plant - Virginia Business</title><link>https://news.google.com/rss/articles/i</link><pubDate>{now}</pubDate>"
                "<description>LS GreenLink jobs</description><source url=\"https://virginiabusiness.com\">Virginia Business</source></item>"
                "</channel></rss>").encode()
        try:
            gc.get=lambda url,timeout=15: xml_va
            rows_va=gc.parse("출입처·미국 공장(테네시·버지니아)",plant[2])
        finally:
            gc.get=orig
        self.assertEqual([(r["sourceName"],r["beatCompanies"]) for r in rows_va],[("WHRO Public Media",["LS전선"]),("Virginia Business",["LS전선"])])
        # 12-07: 지역 행사·기부 기사는 뺀다(공장 소식 아님) — 'investment' 낱말로 B에 오를 수 있었다
        xml2=("<rss><channel>"
              f"<item><title>HMGMA honors Veterans Day with $10,000 investment in Heroes MAKE America Program - Bryan County News</title><link>https://news.google.com/rss/articles/e</link><pubDate>{now}</pubDate>"
              "<description>HMGMA veterans</description><source url=\"https://www.bryancountynews.com\">Bryan County News</source></item>"
              f"<item><title>Hyundai Metaplant donates $150K to United Way chapters - WTOC</title><link>https://news.google.com/rss/articles/f</link><pubDate>{now}</pubDate>"
              "<description>Hyundai Metaplant donation</description><source url=\"https://www.wtoc.com\">WTOC</source></item>"
              f"<item><title>Hyundai Metaplant honored for employee-led initiative supporting veterans - Statesboro Herald</title><link>https://news.google.com/rss/articles/v</link><pubDate>{now}</pubDate>"
              "<description>Hyundai Metaplant veterans</description><source url=\"https://www.statesboroherald.com\">Statesboro Herald</source></item>"
              f"<item><title>Hyundai Metaplant to add third shift, 800 jobs - Savannah Morning News</title><link>https://news.google.com/rss/articles/g</link><pubDate>{now}</pubDate>"
              "<description>Hyundai Metaplant expansion</description><source url=\"https://www.savannahnow.com\">Savannah Morning News</source></item>"
              "</channel></rss>").encode()
        try:
            gc.get=lambda url,timeout=15: xml2
            rows2=gc.parse("출입처·미국 공장(루이지애나·조지아)",plant[0])
        finally:
            gc.get=orig
        self.assertEqual([r["sourceName"] for r in rows2],["Savannah Morning News"])

    def test_title_only_google_news_description(self):
        t = "Korea Zinc starts US smelter study - Reuters"
        self.assertTrue(gc.title_only("Korea Zinc starts US smelter study Reuters", t))
        self.assertTrue(gc.title_only("", t))
        self.assertFalse(gc.title_only("The company said on Monday it would spend $7.4 billion on a smelter in Tennessee, its first outside Korea.", t))

    def test_one_fixed_request_name_no_retry_with_another(self):
        import inspect
        src=inspect.getsource(gc)
        self.assertNotIn("FEED_UA",src)
        self.assertEqual(list(inspect.signature(gc.get).parameters),["url","timeout"])   # 요청 이름을 바꿀 수 있는 인자 없음

    def test_petchem_beat_headlines_are_scored(self):
        # 11-01: 출입처·석유화학정유 검색 결과가 업종 낱말 없음으로 모두 빠졌다('refining'·'naphtha cracker' 미등록)
        for t in ("LG Chem to shut naphtha cracker in Yeosu amid oversupply", "S-Oil completes Shaheen petrochemical complex",
                  "SK Innovation posts third-quarter loss on refining margins", "Hyundai Oilbank cuts crude runs",
                  "Kumho Petrochemical raises synthetic rubber prices"):
            self.assertIsNotNone(gc.score_text(t.lower()), t)
        self.assertIsNone(gc.score_text("crude prices fall".lower()))   # 한국·출입처 없이 업종 낱말 하나면 그대로 뺀다

    def test_beat_trade_press_feeds_require_korean_mention(self):
        names={n for n,_ in gc.PUBLISHER_FEEDS}
        for n in ("GMK Center","World Nuclear News","offshoreWIND.biz","PV Tech","Tire Business","Transformers Magazine"):
            self.assertIn(n,names); self.assertIn(n,gc.STRICT_KOREA)
        self.assertNotIn("Automotive News Europe",gc.STRICT_KOREA)   # 자동차 매체는 자동차 기준 그대로
        # 12-18: 출입처 미국 공장 지역 비영리 매체도 한국·출입처 이름이 나온 글만(지역 정치·일반 기사로 넘치지 않게)
        for n in ("Louisiana Illuminator","The Lens NOLA","The Current GA"):
            self.assertIn(n,names); self.assertIn(n,gc.STRICT_KOREA); self.assertIn(n,gc.LOCAL_BEAT)

    def test_local_plant_press_keeps_beat_mentions_without_industry_words_12_18(self):
        # 업종 낱말 없는 공장 지역 기사(폐수 벌금)도 출입처 이름이 나오면 싣고, 출입처가 없는 지역 기사는 뺀다
        from email.utils import format_datetime
        now = format_datetime(gc.datetime.now(gc.KST))
        xml = ("<rss><channel>"
               f"<item><title>Hyundai Metaplant fined $30,000 for wastewater disposal</title><link>https://thecurrentga.org/a</link><pubDate>{now}</pubDate>"
               "<description>Regulators issued a penalty.</description></item>"
               f"<item><title>County commission approves new park</title><link>https://thecurrentga.org/b</link><pubDate>{now}</pubDate>"
               "<description>Parks.</description></item></channel></rss>")
        orig = gc.get
        try:
            gc.get = lambda url, timeout=15: xml
            rows = gc.parse_publisher("The Current GA", "https://thecurrentga.org/feed/")
            strict = gc.parse_publisher("Utility Dive", "https://x/feed/")
        finally:
            gc.get = orig
        self.assertEqual([r["url"] for r in rows], ["https://thecurrentga.org/a"])
        self.assertEqual(rows[0]["beatCompanies"], ["현대차"])
        self.assertEqual(strict, [])        # 같은 글이 전문지(업종 낱말 기준)였다면 빠진다
        self.assertGreaterEqual(gc.hits(gc.INDUSTRY_RE,"ls cable wins hvdc subsea cable order for offshore wind"),3)

    def test_beat_companies_direct_list_only(self):
        f=gc.beat_companies
        self.assertEqual(f("Doosan to manufacture upper reactor vessel for NuScale SMR"),["두산에너빌리티"])
        self.assertEqual(f("Doosan Bobcat posts record sales"),[])
        self.assertEqual(f("POSCO Future M signs cathode deal"),[])                       # 포스코퓨처엠은 포스코 아님
        self.assertEqual(f("POSCO Holdings and Hyundai Steel weigh US mill"),["포스코홀딩스","현대제철"])
        self.assertEqual(f("HD Hyundai Heavy wins LNG carrier order"),[])                 # HD현대중공업 아님
        self.assertEqual(f("Hyundai Engineering agrees to cooperate with US SMR developers"),[])
        self.assertEqual(f("Hyundai to invest US$450m in Alabama plant; Kia recalls EV9"),["현대차","기아"])
        self.assertEqual(f("HD Hyundai Electric wins transformer order"),["HD현대일렉트릭"])
        self.assertEqual(f("LS Cable and Taihan bid for HVDC link; Q Cells expands Georgia"),["LS전선","대한전선","한화솔루션"])
        self.assertEqual(f("Social impact of associated costs"),[])                        # oci 부분 일치 아님

    def test_affiliate_lead_from_article_start(self):
        # 11-03 운영: Just Auto 「Posco to supply new battery materials to LGES」 — 본문 주체는 포스코퓨처엠
        body = ("POSCO Group's battery materials unit Posco Future M has signed a preliminary agreement to supply LG Energy Solution "
                "with 720,000 tonnes of battery materials over seven years.")
        self.assertEqual(gc.beat_companies("Posco to supply new battery materials to LGES"), ["포스코"])
        self.assertEqual(gc.affiliate_lead(["포스코"], body), ["포스코퓨처엠"])
        self.assertEqual(gc.affiliate_lead(["포스코"], "POSCO restarts No.2 blast furnace at Gwangyang after relining."), [])
        self.assertEqual(gc.affiliate_lead(["포스코"], "x" * 500 + " Posco Future M"), [])   # 첫머리(400자) 밖은 보지 않는다
        self.assertEqual(gc.affiliate_lead(["LG화학", "현대차"], "LG Energy Solution and Hyundai Motor Group JV ..."), ["LG에너지솔루션"])
        self.assertEqual(gc.affiliate_lead(["포스코"], ""), [])
        # 본문 없이 번역 캐시로만 올라온 항목: 한국어 요약 첫머리로 본다(11-03 운영 실제 요약)
        ko = "포스코그룹의 화학소재 전문기업 포스코퓨처엠이 LG에너지솔루션과 7년간 72만t의 배터리 소재를 공급하는 예비 계약을 체결했다."
        self.assertEqual(gc.affiliate_lead(["포스코"], "", ko), ["포스코퓨처엠"])
        self.assertEqual(gc.affiliate_lead(["현대차"], "", "현대차는 인도 푸네 공장에서 ... " + "가" * 200 + " 현대글로비스"), [])   # 150자 밖
        # 12-01 운영: 포스코홀딩스·화유 합작 재활용 법인(영어 본문·한국어 요약 둘 다)
        self.assertEqual(gc.affiliate_lead(["포스코"], "Altilium and Marubeni line up POSCO HY Clean Metal deal for UK recycled black mass"), ["포스코HY클린메탈"])
        # 12-01 운영: 본문·요약 없이 제목만 들어온 Automotive World — 제목의 계열사 이름도 본다(영어·한국어 제목 둘 다)
        self.assertEqual(gc.affiliate_lead(["포스코"], "", "", "Altilium and Marubeni line up POSCO HY Clean Metal deal"), ["포스코HY클린메탈"])
        self.assertEqual(gc.affiliate_lead(["포스코"], "", "", "", "알틸리움과 마루베니, 포스코 HY클린메탈 투자 논의"), ["포스코HY클린메탈"])
        self.assertEqual(gc.affiliate_lead(["포스코"], "", "", "Posco completes $550 million US shale gas acquisition", "포스코, 미국 셰일가스 인수 완료"), [])
        self.assertEqual(gc.affiliate_lead(["포스코"], "", "영국 배터리 재활용업체 알틸리움이 일본의 마루베니와 한국의 포스코(POSCO) HY클린메탈과 의향서를 체결했다."),
                         ["포스코HY클린메탈"])
        # 12-23 운영: 제목만 들어온 Automotive News — 퀘벡 양극재 공장은 GM·포스코퓨처엠 합작(포스코 B·"포스코 공장 퀘벡" 대조였다)
        self.assertEqual(gc.affiliate_lead(["포스코"], "", "", "Battery materials production at Posco, GM plant in Quebec delayed again",
                                           "포스코, GM의 퀘벡 배터리 소재 공장 가동 또 연기"), ["포스코퓨처엠"])
        self.assertEqual(gc.affiliate_lead(["포스코"], "Ultium CAM pushes back start of Becancour cathode plant"), ["포스코퓨처엠"])
        self.assertEqual(gc.affiliate_lead(["포스코"], "", "", "", "얼티엄캠 캐나다 공장 가동 연기"), ["포스코퓨처엠"])
        # 배터리 문맥이 없거나 GM과 나란히 나오지 않으면 그대로(철강 공급·제철소 기사)
        self.assertEqual(gc.affiliate_lead(["포스코"], "", "", "Posco, GM sign automotive steel supply deal"), [])
        self.assertEqual(gc.affiliate_lead(["포스코"], "", "", "Posco battery-grade lithium plant; GM supplier steel prices rise"), [])

    def test_check_terms_from_korean_title(self):
        self.assertEqual(gc.check_terms("두산, 뉴스케일 소형모듈원전 상부 원자로 용기 제작",["두산에너빌리티"]),["원자로"])
        self.assertEqual(gc.check_terms("현대차, 4억5천만달러 앨라배마 공장 투자해 신형 투싼 생산",["현대차"]),["공장","투자"])
        self.assertEqual(gc.check_terms("넥센타이어, 에코바디스 골드 3년 연속",["넥센타이어"]),[])          # 회사 이름에 든 '타이어'는 안 씀
        self.assertEqual(gc.check_terms("현대차, 영국서 신형 아이오닉 6 가격 공개",["현대차"]),[])
        # 12-18: 인사 외신은 '인사'로 대조(직함 없는 교체·연구직 '선임연구원'은 아님)
        self.assertEqual(gc.check_terms("현대차, 글로벌 판매 부문장에 홍길동 승진 임명…북미 CEO에 김철수",["현대차"]),["인사"])
        self.assertEqual(gc.check_terms("기아 유럽 법인장 교체",["기아"]),["인사"])
        self.assertEqual(gc.check_terms("LG화학, 신임 CEO 체제 출범",["LG화학"]),["인사"])
        self.assertEqual(gc.check_terms("금호타이어, 겨울철 타이어 교체 수요 늘어",["금호타이어"]),[])
        # 12-18: 번역이 안 된 외신(한국어 제목 없음)은 영어 제목에서 같은 낱말을 찾는다 — 한국어 제목이 있으면 영어는 안 본다
        self.assertEqual(gc.check_terms("",["고려아연"],"Korea Zinc to build US smelter in Tennessee"),["제련소"])
        self.assertEqual(gc.check_terms("",["LS전선"],"LS Cable wins $200 million subsea cable order"),["해저케이블","수주"])
        self.assertEqual(gc.check_terms("",["한국타이어"],"Hankook Tire recalls 50,000 tires in US"),["리콜"])     # 회사 이름에 든 '타이어'는 안 씀
        self.assertEqual(gc.check_terms("",["포스코"],"POSCO names new CEO amid weak demand"),["인사"])
        self.assertEqual(gc.check_terms("",["기아"],"Kia shares rise on strong outlook"),[])
        self.assertEqual(gc.check_terms("현대차, 신형 아이오닉 6 가격 공개",["현대차"],"Hyundai recalls Ioniq 6"),[])     # 한국어 제목이 있으면 그것만
        self.assertTrue(set(gc.EN_EVENTS) <= {term for term, _ in gc.KO_EVENTS})
        self.assertEqual(gc.check_terms("현대차 선임연구원, 전고체 배터리 발표",["현대차"]),["전고체"])
        # 12-06: 회사 가격 조정은 사건 낱말 — 시장 가격 하락·가격 공개는 아님, 가격 기사에 붙은 보조금·세액공제는 배경이라 뺀다
        self.assertEqual(gc.check_terms("현대차, 미국서 차값 올렸다…보조금 끊기자",["현대차"]),["가격 인상"])
        self.assertEqual(gc.check_terms("포스코, 열연 가격 톤당 3만원 인상",["포스코"]),["가격 인상","철강"])
        self.assertEqual(gc.check_terms("기아, 미국서 EV9 판매가 1000달러 내려",["기아"]),["가격 인하"])
        # 12-06: 차값 '하락'은 가격 인하(세액공제 낱말이 있어도 보조금이 아니라) — 철강 시세 하락은 아님
        self.assertEqual(gc.check_terms("세액공제 종료 이후 전기차 가격 최대 하락 TOP 10…현대차 아이오닉 5, 7350달러 절약 1위 차지",["현대차"]),["가격 인하"])
        self.assertNotIn("가격 인하", gc.check_terms("철강 가격 하락에 포스코 실적 부진",["포스코"]))
        self.assertEqual(gc.check_terms("현대차 전기차 값 1000달러 떨어져",["현대차"]),["가격 인하"])
        self.assertEqual(gc.check_terms("중국산 철강 가격 하락에 포스코 실적 부진",["포스코"]),["철강"])
        # 11-23: 전고체가 잡히면 '배터리'는 빼고 전고체만 — "현대차 배터리"로 찾으면 다른 배터리 기사가 붙는다
        self.assertEqual(gc.check_terms("\"포기할 수 없다\" 현대차 R&D 수장, 전고체 배터리 베팅에 대해 언급하다",["현대차"]),["전고체"])
        self.assertEqual(gc.check_terms("현대차, 美 공장 배터리 조달 다변화",["현대차"]),["공장","배터리"])
        # 11-11: 법원 사건은 '감산'보다 법원 낱말·제품 낱말로(국내 기사는 '법원 … 가처분 기각')
        self.assertEqual(gc.check_terms("서울 법원, LG화학의 론베이 단위 양극재 생산 중단 신청 기각한 것으로 알려져",["LG화학"]),["법원","양극재"])
        self.assertEqual(gc.check_terms("LG화학, 中 업체 상대 특허 가처분 신청",["LG화학"]),["가처분"])
        self.assertEqual(gc.check_terms("포스코, 광양 고로 가동 중단",["포스코"]),["감산"])          # 법원 사건이 아니면 그대로
        # 12-06 운영: 공장 준공·개설·오픈 외신은 '공장'(대조기의 흔한 말)만으로는 제목 판정이 안 돼 늘 '미보도 후보'였다 — '신설'을 붙인다
        self.assertEqual(gc.check_terms("현대차, 울산 전기차 공장 준공",["현대차"]),["공장","신설"])
        self.assertEqual(gc.check_terms("현대차, 20억달러 전기차 공장 한국에 오픈",["현대차"]),["공장","신설"])
        self.assertEqual(gc.check_terms("현대차, 판매 부진 속 한국에 신규 전기차 공장 개설",["현대차"]),["공장","신설"])
        self.assertEqual(gc.check_terms("현대차, 오픈AI와 공장 자동화 협력",["현대차"]),["공장"])          # 오픈AI는 개장이 아니다
        self.assertEqual(gc.check_terms("현대차, 판매 부진 속 한국에 새 전기차 공장 열어",["현대차"]),["공장","신설"])
        self.assertEqual(gc.check_terms("기아, 광주 공장 열고 EV5 생산",["기아"]),["공장","신설"])
        self.assertEqual(gc.check_terms("현대차, 공장 노조와 새해 임금 협상 열어",["현대차"]),["공장","파업"])   # '공장 … 열어'가 붙어 있지 않으면 아니다
        self.assertEqual(gc.check_terms("현대차 울산 전기차 공장, 수출 수요에 대한 위험한 베팅?",["현대차"]),["공장"])
        self.assertEqual(gc.check_terms("금호타이어, 함평공장 100억원 보조금 신청",["금호타이어"]),["보조금","공장"])   # 11-23

    def test_push_beat_sends_only_beat_items(self):
        import os, types, sys as _sys
        sent=[]
        fake=types.SimpleNamespace(put=lambda name,doc,token,post=None,get=None: sent.append((name,doc,token,post)) or 200)
        os.environ["MCP_ACCESS_TOKEN"]="t"*20
        _sys.modules["scripts.private_store"]=fake
        import scripts
        orig=getattr(scripts,"private_store",None)
        scripts.private_store=fake
        try:
            rows=[{**item("Doosan wins SMR vessel order","https://w/a"),"beatCompanies":["두산에너빌리티"],"checkTerms":["원자로"],"koTitle":"두산, SMR 용기 수주","firstSeen":"2026-11-01T09:00:00+09:00","numbersNotInSource":["6천억 원"]},
                  {**item("CATL opens plant","https://w/b"),"beatCompanies":[]},
                  {**item("Toyota bZ Closes In on Hyundai Ioniq 5","https://w/c"),"beatCompanies":["현대차"],"sourceName":"EV.com"}]
            rows[0]["krw"]=[{"amount":"30억달러","cur":"달러","krw":"약 4조3869억원"}]
            gc.push_beat(rows,"2026-11-01T09:00:00+09:00",fx={"rates":{"달러":{"rate":1462.3,"date":"2026-11-10"},"엔":{"rate":905.1,"date":"2026-11-10"}},"fetched":"2026-11-11"})
        finally:
            os.environ.pop("MCP_ACCESS_TOKEN",None)
            if orig is not None: scripts.private_store=orig
            _sys.modules.pop("scripts.private_store",None)
        self.assertEqual(len(sent),1)
        name,doc,_,post=sent[0]
        self.assertTrue(callable(post))   # requests 없이 표준 라이브러리로 보낸다
        self.assertEqual((name,doc["schema"],[x["url"] for x in doc["items"]]),("global-beat","global_beat/v1",["https://w/a"]))
        self.assertTrue(doc["items"][0]["id"].startswith("gl:"))
        self.assertEqual((doc["items"][0]["checkTerms"],doc["items"][0]["numbersNotInSource"]),(["원자로"],["6천억 원"]))
        self.assertEqual(doc["items"][0]["titleCompanies"],[])   # 행에 없으면 빈 목록(본 수집은 영어 제목으로 채운다)
        self.assertEqual(doc["items"][0]["krw"],[{"amount":"30억달러","cur":"달러","krw":"약 4조3869억원"}])
        self.assertEqual(doc["fx"]["rates"]["엔"],{"rate":905.1,"date":"2026-11-10","label":"원/100엔","per":100})
        self.assertEqual(doc["fx"]["rates"]["달러"]["label"],"원/달러")

    def test_title_companies_from_english_title_only(self):
        # 11-10 운영: 혼다 오하이오 공장 기사 — 본문에 Hyundai가 나와도 제목 출입처는 없다
        self.assertEqual(gc.beat_companies("Honda confirms $3 billion assembly plant in Ohio that will add 2,000 jobs"),[])
        self.assertEqual(gc.beat_companies("Honda confirms plant. The site joins Hyundai and Toyota in the state."),["현대차"])
        self.assertEqual(gc.beat_companies("Hyundai to invest US$450m in Alabama plant"),["현대차"])

    def test_summary_numbers_checked_against_text_ai_received(self):
        from number_check import unmatched_numbers,ko_numbers
        self.assertEqual(ko_numbers("영업이익은 2조6천8백억 원, 판매 92만 710대, 투자 4억 5천만 달러, 3만3,240파운드"),
                         [("2조6천8백억 원",2.68e12),("92만 710대",920710.0),("4억 5천만 달러",4.5e8),("3만3,240파운드",33240.0)])
        src=("Hyundai Motor's Q3 net profit falls 24.2% to KRW1.93trn; wholesales 920,710 units. It will invest US$450m in Alabama. "
             "Prices start at £33,240. Three in a row. The camper has two double beds and a 200W panel. Announced on Oct. 30.")
        ok="3분기 순이익 1조9천3백억 원(24.2% 감소), 판매 92만 710대, 4억 5천만 달러 투자, 3만3,240파운드부터, 3년 연속, 2개 침대, 200W, 10월 30일"
        self.assertEqual(unmatched_numbers(ok,src),[])
        self.assertEqual(unmatched_numbers("앨라배마에 약 6천억 원을 투자하고 1,200명을 고용한다",src),["6천억 원","1,200명"])   # 환산·없는 숫자
        self.assertEqual(unmatched_numbers("2026년 계획",src),["2026년"])
        self.assertEqual(unmatched_numbers("2026년 계획",src,allow=[2026]),[])   # 기사 발행 연도('올해')는 허용
        self.assertEqual(unmatched_numbers("앨라배마에 4억5천만달러",src.replace("US$450m","US$449.6m")),[])   # 반올림은 같은 수
        # 11-01 운영 첫 실행: 'more than doubled in a year' → '1년 만에'는 맞음, '€449-million' → '449억원'(잘못 환산)·'near-ubiquitous' → '100%'는 표시
        self.assertEqual(unmatched_numbers("1년 만에 두 배",'Toyota EV sales more than doubled in a year'),[])
        self.assertEqual(unmatched_numbers("4억 4900만 유로 공장, 약 449억원",'Vingroup to build a €449-million EV plant'),["449억원"])
        self.assertEqual(unmatched_numbers("보급률 거의 100% 수준",'electric buses near-ubiquitous'),["100%"])

    def test_old_rule_summaries_are_summarized_again(self):
        # 11-21: 통화 금액 단위 바꾸기(#929) 전 요약 'KRW 10 billion' → '1조원'이 v1으로 남아 다시 안 만들어졌다
        row={**item("Kumho Tire seeks KRW 10 billion subsidy for Hampyeong plant","https://e/k",summary=""),
             "articleText":"Kumho Tire plans to claim a KRW 10 billion cash subsidy."}
        old=[{**row,"koSummary":"1조원 보조금","summaryTranslationStatus":"summarized_ai","summaryVersion":SUMMARY_VERSION-1}]
        old[0].pop("articleText")
        out=summarize_selected([dict(row)],lambda t,x:"100억원 보조금",previous=old,workers=1)
        self.assertEqual((out[0]["koSummary"],out[0]["summaryVersion"]),("100억원 보조금",SUMMARY_VERSION))
        self.assertGreaterEqual(SUMMARY_VERSION,2)
        # 제목 번역 캐시가 옛 요약을 행에 옮겨 온 경우(운영 경로: translate_selected → summarize_selected)도 다시 만든다
        cached={**row,"koSummary":"1조원 보조금","summaryTranslationStatus":"summarized_ai"}
        out=summarize_selected([cached],lambda t,x:"100억원 보조금",previous=old,workers=1)
        self.assertEqual((out[0]["koSummary"],out[0]["summaryVersion"]),("100억원 보조금",SUMMARY_VERSION))
        # 본문 발췌가 없으면 옛 요약을 그대로 둔다(숫자 대조 표시는 남음)
        bare={k:v for k,v in cached.items() if k!="articleText"}
        self.assertEqual(summarize_selected([bare],lambda t,x:"새 요약",previous=old,workers=1)[0]["koSummary"],"1조원 보조금")
        same=[{**old[0],"summaryVersion":SUMMARY_VERSION}]
        self.assertEqual(summarize_selected([dict(row)],lambda t,x:"새 요약",previous=same,workers=1)[0]["koSummary"],"1조원 보조금")   # 같은 판은 다시 씀

    def test_summarize_step_records_numbers_not_in_source(self):
        rows=[{**item("Hyundai to invest US$450m in Alabama","https://e/a",summary="",published="2026-10-30T09:00:00+09:00"),
               "koTitle":"현대차, 앨라배마에 4억5000만달러 투자","articleText":"Hyundai will invest US$450m in its Alabama plant."},
              {**item("Hyundai to invest US$450m in Alabama","https://e/b",summary="",published="2026-10-30T09:00:00+09:00"),
               "koTitle":"현대차, 앨라배마 투자","articleText":"Hyundai will invest US$450m in its Alabama plant."}]
        out=summarize_selected([rows[0]],lambda t,x:"",previous=[],workers=1)
        self.assertEqual(out[0]["numbersNotInSource"],[])   # 제목 번역 숫자도 본다(4억5000만달러 = US$450m)
        out=summarize_selected([rows[1]],lambda t,x:"현대차가 4억5000만달러, 약 6천억 원을 투자한다. 2026년 생산.",previous=[],workers=1)
        self.assertEqual(out[0]["numbersNotInSource"],["6천억 원"])   # 발행 연도 2026은 허용, 환산 숫자는 표시
        again=summarize_selected([rows[1]],lambda t,x:"다른 요약",previous=out,workers=1)   # 지난 요약을 다시 써도 숫자는 다시 본다
        self.assertEqual((again[0]["koSummary"],again[0]["numbersNotInSource"]),(out[0]["koSummary"],["6천억 원"]))

    def test_sales_ads_and_podcasts_are_not_news(self):
        for t in ["2027 Kia EV3 for $36,105, available now on EV.com!","2027 Hyundai Ioniq 5",
                  "ANC Podcast: Oct. 30, 2026 | The week’s top stories and Hyundai’s Steve Flamand on sales, cars, EVs",
                  "Bluetti 288Wh Elite 30 Mini power station exclusive pre-order deals, Aventon Abound SR + L",
                  "Green Deals: EcoFlow power stations"]:
            self.assertTrue(gc.not_news(t),t)
        for t in ["Hyundai signs exclusive supply deal with Rivian","Hyundai puts Russian plant up for sale",
                  "Mazda adds solar power deals at Miyoshi and new KD Center","2027 Kia EV9 Gets Some Standard Features That Used To Be Optional",
                  "Tesla drops car referral rewards, now pays owners in FSD for referrals","Korea Zinc cuts zinc price 20% off benchmark"]:
            self.assertFalse(gc.not_news(t),t)   # 계약·매각·가격 기사는 그대로
        # 11-10 운영: 제목엔 광고 표시가 없고 주소가 스폰서 구역
        sp="https://www.autonews.com/sponsored/publishing-partners/an-hyundais-boldest-suv-all-new-tucson-more-american-than-ever/"
        self.assertTrue(gc.not_news("Hyundai’s Boldest SUV, the All-New Tucson, is More American Than Ever",sp))
        self.assertTrue(gc.not_news("Charging made simple","https://www.electrive.com/partner-content/charging-made-simple/"))
        self.assertTrue(gc.not_news("The future of steel","https://www.forbes.com/sites/brandvoice/2026/11/01/x/"))
        for url in ["https://www.autonews.com/retail/canada-best-practices/anc-kia-hyundai-dealerships/",
                    "https://www.autonews.com/honda/an-honda-to-build-3-billion-ohio-plant-1109/",
                    "https://example.com/news/sponsorship-deal-hyundai-fifa/",                  # 후원 계약 기사는 광고가 아니다
                    "https://news.google.com/rss/articles/CBMi?oc=5"]:
            self.assertFalse(gc.not_news("Hyundai renews sponsorship deal",url),url)

    def test_fx_rates_from_ecos_cached_per_day(self):
        import json as _json
        from datetime import datetime, timedelta, timezone
        kst=timezone(timedelta(hours=9))
        now=datetime(2026,11,11,10,0,tzinfo=kst)
        calls=[]
        vals={"0000001":"1,343.30","0000003":"1550.2","0000002":"905.1","0000012":"1760.4","0000053":"188.2"}
        def fetch(url,timeout):
            calls.append(url)
            item=url.rsplit("/",1)[1]
            return _json.dumps({"StatisticSearch":{"row":[{"TIME":"20261110","DATA_VALUE":"1"},{"TIME":"20261111","DATA_VALUE":vals[item]}]}}).encode()
        fx=gc.fx_rates("k",now,None,fetch)
        self.assertEqual(fx["rates"]["달러"],{"rate":1343.3,"date":"2026-11-11"})
        self.assertEqual(fx["rates"]["엔"]["rate"],905.1)          # 100엔당 값 그대로 저장(환산 때 100으로 나눔)
        self.assertEqual(fx["fetched"],"2026-11-11")
        self.assertEqual(len(calls),5)
        self.assertIn("/731Y001/D/20261028/20261111/0000003",calls[1])
        self.assertIs(gc.fx_rates("k",now,fx,fetch),fx)              # 같은 날은 다시 묻지 않는다
        self.assertEqual(len(calls),5)
        later=now+timedelta(days=1)
        self.assertEqual(gc.fx_rates("",later,fx,fetch)["rates"],fx["rates"])   # 키 없으면 직전 값(기준일 그대로)
        def half(url,timeout):
            if url.endswith("0000003"): raise OSError("x")
            return fetch(url,timeout)
        part=gc.fx_rates("k",later,fx,half)
        self.assertEqual(part["rates"]["유로"],fx["rates"]["유로"])  # 실패한 통화만 직전 값
        def boom(url,timeout): raise OSError("x")
        self.assertIsNone(gc.fx_rates("k",later,None,boom))
        # 예전 캐시(원/달러 하나)도 읽되 다른 통화가 없으니 다시 묻는다
        old={"rate":1462.3,"date":"2026-11-10","fetched":"2026-11-11"}
        self.assertEqual(gc.fx_rates("",now,old,fetch)["rates"],{"달러":{"rate":1462.3,"date":"2026-11-10"}})

    def test_krw_notes_from_korean_foreign_amounts(self):
        self.assertEqual(gc.krw_text(3e9*1462.3),"약 4조3869억원")
        self.assertEqual(gc.krw_text(4.5e8*1462.3),"약 6580억원")
        self.assertEqual(gc.krw_text(1500*1462.3),"약 219만원")
        self.assertEqual(gc.krw_text(684e9*1462.3),"약 1000조2132억원")
        self.assertEqual(gc.krw_text(1e12-1),"약 1조원")                      # 9999.99억 → 1조로 올림
        self.assertEqual(gc.foreign_amounts("폭스바겐 20억유로 · 도요타 1조엔 · 2.0 엔진 · 3나노 파운드리 · 유로존 · 100억위안 · 5억파운드 · 30억달러를"),
                         [("20억유로",2e9,"유로"),("1조엔",1e12,"엔"),("100억위안",1e10,"위안"),("5억파운드",5e8,"파운드"),("30억달러",3e9,"달러")])
        fx={"rates":{"달러":{"rate":1462.3,"date":"2026-11-10"},"유로":{"rate":1550.0},"엔":{"rate":905.0}}}
        x={"koTitle":"혼다, 30억달러 규모 오하이오 공장","koSummary":"현대차는 4억5천만 달러를 투자한다. 폭스바겐은 20억유로, 도요타는 1조엔. 영국 5억파운드"}
        self.assertEqual(gc.krw_notes(x,fx),[{"amount":"30억달러","cur":"달러","krw":"약 4조3869억원"},
                                              {"amount":"4억5천만 달러","cur":"달러","krw":"약 6580억원"},
                                              {"amount":"20억유로","cur":"유로","krw":"약 3조1000억원"}])
        self.assertEqual(gc.krw_notes({"koTitle":"도요타 1조엔"},fx),[{"amount":"1조엔","cur":"엔","krw":"약 9조500억원"}])   # 100엔당 905원
        self.assertEqual(gc.krw_notes({"koTitle":"영국 5억파운드"},fx),[])          # 환율 없는 통화는 뺀다
        self.assertEqual(gc.krw_notes(x,None),[])
        self.assertEqual(gc.krw_notes({"koTitle":"기아, 광주에 3조원 투자"},fx),[])   # 원화 금액은 건드리지 않는다
        self.assertEqual(gc.krw_notes({"koTitle":"30억달러"},{"rate":1462.3,"date":"2026-11-10"}),[{"amount":"30억달러","cur":"달러","krw":"약 4조3869억원"}])   # 예전 꼴

    def test_beat_queries_cover_non_auto_beats(self):
        q = " ".join(x[1] for x in gc.QUERIES)
        for name in ("Hyundai Steel", "Korea Zinc", "LS Electric", "HD Hyundai Electric", "LS Cable", "Hanwha Qcells", "GS Caltex", "Hankook Tire"):
            self.assertIn(name, q)

    def test_worker_ai_translation_first_then_fallbacks(self):
        import os
        calls = []
        orig_post, orig_get = gc.worker_translate, gc.get
        try:
            gc.worker_translate = lambda t: (calls.append(("ai", t)) or "고려아연, 미국 제련소 검토 착수")
            self.assertEqual(gc.translate("Korea Zinc starts US smelter study"), ("고려아연, 미국 제련소 검토 착수", "translated_ai"))
            gc.worker_translate = lambda t: ""   # 워커 실패 → 보조(MyMemory). 12-17: 구글 비공식 주소(robots.txt가 막음)는 부르지 않는다
            asked = []
            def fake_get(url, timeout=15):
                asked.append(url)
                if "googleapis" in url:
                    raise AssertionError("구글 비공식 번역 주소를 불렀다")
                return '{"responseData":{"translatedText":"보조 번역"}}'.encode()
            gc.get = fake_get
            orig_sleep, gc.time.sleep = gc.time.sleep, (lambda s: None)
            try:
                self.assertEqual(gc.translate("Korea Zinc starts US smelter study"), ("보조 번역", "translated_fallback"))
                self.assertFalse([u for u in asked if "googleapis" in u])
            finally:
                gc.time.sleep = orig_sleep
        finally:
            gc.worker_translate, gc.get = orig_post, orig_get
        self.assertEqual(calls, [("ai", "Korea Zinc starts US smelter study")])
        sent = []
        orig_post = gc.worker_translate
        try:
            gc.worker_translate = lambda t: (sent.append(t) or "번역")
            gc.translate("Three in a row – Nexen Tire receives EcoVadis Gold medal")
        finally:
            gc.worker_translate = orig_post
        # 번역기에는 제목을 자르지 않고 보낸다(11-01 운영: ' – 뒤 글'을 떼서 '3연패'만 번역됐다). 매체 이름은 수집 때 뗀다.
        self.assertEqual(sent, ["Three in a row – Nexen Tire receives EcoVadis Gold medal"])
        os.environ.pop("MCP_ACCESS_TOKEN", None)
        self.assertEqual(gc.worker_translate("x"), "")   # 토큰 없으면 워커를 부르지 않는다

    def test_ai_translation_is_reused_from_cache(self):
        old=item("Korean EV signal","https://news.example/a",summary="")
        old.update({"koTitle":"한국 전기차 신호","koSummary":"","translationStatus":"translated_ai","translationVersion":AI_TRANSLATION_VERSION})
        out=translate_selected([item("Korean EV signal","https://news.example/a",summary="")],lambda t:("다시","translated_ai"),previous=[old],workers=1)
        self.assertEqual((out[0]["koTitle"],out[0]["translationCacheUsed"]),("한국 전기차 신호",True))
        old.pop("translationVersion")   # 예전 규칙(v1) AI 번역은 다시 번역
        out=translate_selected([item("Korean EV signal","https://news.example/a",summary="")],lambda t:("다시","translated_ai"),previous=[old],workers=1)
        self.assertEqual((out[0]["koTitle"],out[0]["translationCacheUsed"],out[0]["translationVersion"]),("다시",False,AI_TRANSLATION_VERSION))

    def test_source_suffix_removed_only_when_it_is_the_outlet_name(self):
        s=gc.strip_source_suffix
        self.assertEqual(s("Hyundai to invest US$450m in Alabama plant for new Tucson - Automotive World","Automotive World"),
                         "Hyundai to invest US$450m in Alabama plant for new Tucson")
        self.assertEqual(s("Three in a row – Nexen Tire receives EcoVadis Gold medal - Tyrepress","Tyrepress"),
                         "Three in a row – Nexen Tire receives EcoVadis Gold medal")
        self.assertEqual(s("Three in a row – Nexen Tire receives EcoVadis Gold medal","Tyrepress"),
                         "Three in a row – Nexen Tire receives EcoVadis Gold medal")   # 매체 RSS 제목은 그대로
        self.assertEqual(s("Korea Zinc – the smelter bet | Reuters","Reuters"),"Korea Zinc – the smelter bet")
        self.assertEqual(s("‘Cannot Give Up’: Hyundai’s R&D Boss On The Solid-State Battery Bet - InsideEVs","InsideEVs"),
                         "‘Cannot Give Up’: Hyundai’s R&D Boss On The Solid-State Battery Bet")
        self.assertEqual(s("Doosan wins order - Korea's big week","Reuters"),"Doosan wins order - Korea's big week")   # 매체 이름이 아니면 안 뗀다
        self.assertEqual(s("Doosan wins order - Reuters",""),"Doosan wins order - Reuters")

    def test_bing_rows_keep_clean_title_and_match_publisher_rss(self):
        # 12-18: 외신 검색은 빙 뉴스 RSS(구글 뉴스 RSS 끔 — robots.txt). 빙 링크는 apiclick.aspx?url=원문, 매체는 News:Source
        import datetime as _dt
        now=_dt.datetime.now(gc.KST).strftime("%a, %d %b %Y %H:%M:%S +0900")
        link="http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;url=https%3a%2f%2fwww.tyrepress.com%2f2026%2f10%2fthree-in-a-row%2f&amp;c=1"
        xml=('<rss xmlns:News="https://www.bing.com/news/search?q=x&amp;format=rss"><channel>'
             f"<item><title>Three in a row – Nexen Tire receives EcoVadis Gold medal</title><link>{link}</link>"
             f"<pubDate>{now}</pubDate><description>Nexen Tire tyre sustainability rating</description><News:Source>Tyrepress</News:Source></item>"
             "</channel></rss>").encode()
        asked=[]
        orig=gc.get
        try:
            gc.get=lambda url,timeout=15: asked.append(url) or xml
            g=gc.parse("타이어","Nexen Tire")
        finally:
            gc.get=orig
        self.assertTrue(asked[0].startswith("https://www.bing.com/news/search?q=Nexen") and "setlang=en-US" in asked[0])
        self.assertEqual([r["title"] for r in g],["Three in a row – Nexen Tire receives EcoVadis Gold medal"])
        self.assertEqual([r["url"] for r in g],["https://www.tyrepress.com/2026/10/three-in-a-row/"])
        p=[{**item("Three in a row – Nexen Tire receives EcoVadis Gold medal","https://www.tyrepress.com/2026/10/three-in-a-row/",summary=""),
            "articleText":"Nexen Tire has been awarded …","summarySource":"Tyrepress RSS"}]
        out=gc.attach_publisher_text(g,p)
        self.assertEqual([x["url"] for x in out],["https://www.tyrepress.com/2026/10/three-in-a-row/"])   # 같은 기사를 두 번 올리지 않는다

    def test_publisher_rss_text_attaches_to_google_rows_and_direct_url(self):
        g=[item("Hyundai to invest US$450m in Alabama plant for new Tucson","https://news.google.com/rss/articles/x",summary="")]
        p=[{**item("Hyundai to invest US$450m in Alabama plant for new Tucson","https://www.automotiveworld.com/news/hyundai-tucson/",summary=""),
            "articleText":"Hyundai Motor Manufacturing Alabama will invest US$450m ...","summarySource":"Automotive World RSS"},
           {**item("CATL opens Hungary plant","https://cnevpost.com/catl-hungary/",summary=""),"articleText":"CATL said ...","summarySource":"CnEVPost RSS"}]
        out=gc.attach_publisher_text(g,p)
        self.assertEqual(len(out),2)
        self.assertEqual((out[0]["url"],out[0]["summarySource"]),("https://www.automotiveworld.com/news/hyundai-tucson/","Automotive World RSS"))
        self.assertIn("invest US$450m",out[0]["articleText"])
        self.assertEqual(out[1]["url"],"https://cnevpost.com/catl-hungary/")   # 구글 뉴스에 없던 매체 기사도 후보로

    def test_summaries_only_from_article_text_cached_and_english_text_dropped(self):
        rows=[{**item("A","https://e/a",summary=""),"articleText":"Body A text."},{**item("B","https://e/b",summary=""),"articleText":""}]
        calls=[]
        def summarizer(title,text):
            calls.append((title,text))
            return "현대차가 앨라배마 공장에 4억5000만달러를 투자한다."
        out=summarize_selected(rows,summarizer,previous=[],workers=1)
        self.assertEqual(calls,[("A","Body A text.")])                          # 본문 없는 항목은 요약하지 않는다
        self.assertEqual((out[0]["summaryTranslationStatus"],out[0]["summaryVersion"]),("summarized_ai",SUMMARY_VERSION))
        self.assertNotIn("articleText",out[0]); self.assertNotIn("articleText",out[1])   # 영어 본문은 저장하지 않는다
        self.assertFalse(out[1].get("koSummary"))
        again=summarize_selected([{**item("A","https://e/a",summary=""),"articleText":"Body A text."}],summarizer,previous=out,workers=1)
        self.assertEqual((len(calls),again[0]["koSummary"]),(1,"현대차가 앨라배마 공장에 4억5000만달러를 투자한다."))   # 같은 주소·제목이면 다시 쓴다
        failed=summarize_selected([{**item("C","https://e/c",summary=""),"articleText":"x"}],lambda t,x:"",previous=[],workers=1)
        self.assertNotIn("summaryTranslationStatus",failed[0])

    def test_publisher_feed_parsing_scoring_and_strict_korea(self):
        import datetime as _dt
        now=_dt.datetime.now(gc.KST).strftime("%a, %d %b %Y %H:%M:%S +0900")
        xml=("<rss><channel>"
             f"<item><title>Hyundai Mobis wins battery system order from European OEM</title><link>https://example.com/a</link><pubDate>{now}</pubDate>"
             "<description>Hyundai Mobis said it won an order for battery systems worth $1 billion.</description></item>"
             f"<item><title>Utility rate case in Ohio</title><link>https://example.com/b</link><pubDate>{now}</pubDate><description>grid transformer price</description></item>"
             "<item><title>No date battery plant</title><link>https://example.com/c</link><description>battery plant</description></item>"
             "</channel></rss>").encode()
        orig=gc.get
        try:
            gc.get=lambda url,timeout=15: xml
            rows=gc.parse_publisher("Electrek","https://electrek.co/feed/")
            strict=gc.parse_publisher("Utility Dive","https://www.utilitydive.com/feeds/news/")
        finally:
            gc.get=orig
        self.assertEqual([r["url"] for r in rows],["https://example.com/a","https://example.com/b"])   # 날짜 없는 항목은 뺀다
        self.assertIn("battery systems",rows[0]["articleText"])
        self.assertEqual([r["url"] for r in strict],["https://example.com/a"])   # 전력 전문지는 한국 회사 이름이 있을 때만

    def test_fallback_translation_is_not_reused_and_empty_summary_not_translated(self):
        old=item("Korean EV signal","https://news.example/a",summary="")
        old.update({"koTitle":"보조 번역","koSummary":"","translationStatus":"translated_fallback"})
        called=[]
        def translator(t):
            called.append(t)
            return ("한국 전기차 신호","translated")
        out=translate_selected([item("Korean EV signal","https://news.example/a",summary="")],translator,previous=[old],workers=1)
        self.assertEqual((out[0]["koTitle"],out[0]["translationStatus"],out[0]["koSummary"],out[0]["summaryTranslationStatus"]),
                         ("한국 전기차 신호","translated","","no_summary"))
        self.assertEqual(called,["Korean EV signal"])




class BeatRotation(unittest.TestCase):
    """12-18: 빙은 검색 하나에 최신 12건 남짓 — 출입처 회사를 하나씩(관련도 순) 차례로 묻는다."""
    def test_rotation_covers_every_company_six_per_slot(self):
        import datetime as _dt
        names = gc.BEAT_COMPANIES_EN
        self.assertIn("POSCO", names)
        self.assertIn("Kumho Tire", names)
        self.assertNotIn("Korean refiner", names)                                   # 일반 낱말은 회사가 아니다
        self.assertFalse(any("Clarksville" in n for n in names))                     # 미국 공장 검색은 따로
        base = _dt.datetime(2026, 12, 18, 11, 0, tzinfo=gc.KST)
        seen, slots = [], -(-len(names) // gc.BEAT_ROTATION_PER_RUN)
        for i in range(slots):
            rot = [r for r in gc.beat_rotation(base + _dt.timedelta(minutes=15 * i)) if not r[0].startswith("출입처·외신 ")]
            self.assertLessEqual(len(rot), gc.BEAT_ROTATION_PER_RUN)
            self.assertTrue(all(label.startswith("출입처·회사 ") and q.startswith('"') for label, q in rot))
            seen += [q.strip('"') for _, q in rot]
        self.assertEqual(sorted(seen), sorted(names))                                # 한 바퀴에 모두 한 번씩

    def test_company_queries_use_relevance_order_and_keep_beat_filters(self):
        import datetime as _dt
        asked = []
        now = _dt.datetime.now(gc.KST).strftime("%a, %d %b %Y %H:%M:%S +0900")
        xml = ('<rss xmlns:News="https://www.bing.com/news/search?q=x&amp;format=rss"><channel>'
               f"<item><title>POSCO weighs new mill</title><link>https://press.example/p1</link><pubDate>{now}</pubDate>"
               "<description>POSCO steel</description><News:Source>Reuters</News:Source></item>"
               f"<item><title>POSCO shares</title><link>https://agg.example/p2</link><pubDate>{now}</pubDate>"
               "<description>POSCO</description><News:Source>Stock Aggregator</News:Source></item></channel></rss>").encode()
        orig = gc.get
        try:
            gc.get = lambda url, timeout=15: asked.append(url) or xml
            rows = gc.parse("출입처·회사 POSCO", '"POSCO"')
            gc.parse("출입처·철강비철", '"POSCO" OR "Hyundai Steel"')
        finally:
            gc.get = orig
        self.assertNotIn("sortbydate", asked[0])                                     # 회사 하나 검색: 관련도 순
        self.assertIn("sortbydate", asked[1])                                        # 묶음 검색: 최신순 그대로
        self.assertEqual([r["title"] for r in rows], ["POSCO weighs new mill"])     # 출입처 검색의 외신 매체 거르기는 같다


class BeatOutletQueries(unittest.TestCase):
    """12-18: 큰 외신 매체 지정 + 출입처 이름 묶음을 실행마다 둘씩 차례로(매체 셋 × 묶음 둘)."""
    def test_outlet_groups_cover_beat_names_and_rotate_two_per_slot(self):
        import datetime as _dt
        qs = gc.beat_outlet_queries()
        self.assertEqual(len(qs), 6)
        self.assertTrue(all(label.startswith("출입처·외신 ") and len(label) <= 40 for label, _ in qs))
        for _, q in qs:
            self.assertRegex(q, r'^site:[a-z.]+ \(".+"\)$')                                   # 매체 지정 + 괄호 묶음(빙)
            self.assertNotIn("Korean ", q)                                                      # 일반 낱말은 회사가 아니다
        names = set()
        for _, q in qs:
            names |= set(gc.re.findall(r'"([^"]+)"', q))
        self.assertEqual(names, set(gc.BEAT_COMPANIES_EN))                                      # 출입처 이름 검색과 같은 이름들
        base = _dt.datetime(2026, 12, 18, 11, 0, tzinfo=gc.KST)
        seen = []
        for i in range(3):
            rot = gc.beat_rotation(base + _dt.timedelta(minutes=15 * i))
            self.assertEqual(len(rot), gc.BEAT_ROTATION_PER_RUN + gc.BEAT_OUTLET_PER_RUN)
            seen += [label for label, _ in rot if label.startswith("출입처·외신 ")]
        self.assertEqual(sorted(seen), sorted(label for label, _ in qs))                         # 세 칸에 한 바퀴

    def test_outlet_rows_pass_beat_filters(self):
        import datetime as _dt
        now = _dt.datetime.now(gc.KST).strftime("%a, %d %b %Y %H:%M:%S +0900")
        old = (_dt.datetime.now(gc.KST) - _dt.timedelta(days=9)).strftime("%a, %d %b %Y %H:%M:%S +0900")
        xml = ('<rss xmlns:News="https://www.bing.com/news/search?q=x&amp;format=rss"><channel>'
               f"<item><title>Korea Zinc weighs US smelter expansion</title><link>https://www.reuters.com/markets/a</link><pubDate>{now}</pubDate>"
               "<description>Korea Zinc said</description><News:Source>Reuters</News:Source></item>"
               f"<item><title>POSCO earnings</title><link>https://www.reuters.com/markets/b</link><pubDate>{old}</pubDate>"
               "<description>POSCO</description><News:Source>Reuters</News:Source></item></channel></rss>").encode()
        asked = []
        orig = gc.get
        try:
            gc.get = lambda url, timeout=15: asked.append(url) or xml
            label, q = gc.beat_outlet_queries()[0]
            rows = gc.parse(label, q)
        finally:
            gc.get = orig
        self.assertIn("sortbydate", asked[0])                                                   # 최신순
        self.assertEqual([r["title"] for r in rows], ["Korea Zinc weighs US smelter expansion"])   # 7일 넘은 기사는 버림
        self.assertTrue(rows[0].get("globalBeat") or rows[0].get("beatCompanies"))


class GlobalBingBreaker(unittest.TestCase):
    """12-18: 외신 검색은 빙 하나 — 429·503이 세 번 잇따르면 이번 실행은 더 부르지 않고 남은 검색을 실패로 남긴다."""
    def setUp(self):
        gc.reset_bing()
        self._get, self._checks = gc.get, list(gc.GLOBAL_FEED_CHECKS)
        gc.GLOBAL_FEED_CHECKS.clear()

    def tearDown(self):
        gc.get = self._get
        gc.GLOBAL_FEED_CHECKS[:] = self._checks
        gc.reset_bing()

    def test_publisher_feed_error_keeps_http_status_12_23(self):
        # 12-23: 매체 RSS 실패가 'HTTPError'로만 남아 거절(403)인지 서버 오류인지 몰랐다 — 쉬는 표에도 상태 번호가 남는다
        import urllib.error
        from datetime import datetime

        def get(url, timeout=15):
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        orig = gc.get
        try:
            gc.get = get
            gc.GLOBAL_FEED_CHECKS.clear()
            rows, out = gc.fetch_publishers([("InsideEVs", "https://insideevs.com/rss/articles/all/")], {}, datetime(2026, 12, 23, 1, 31, tzinfo=gc.KST))
        finally:
            gc.get = orig
        self.assertEqual(rows, [])
        self.assertEqual(out["InsideEVs"]["errorType"], "HTTPError_403")
        self.assertEqual(gc.GLOBAL_FEED_CHECKS[-1]["errorType"], "HTTPError_403")

    def test_stops_after_three_consecutive_blocks(self):
        import urllib.error
        calls, answers = [], [503, 200, 429, 503, 429]

        def get(url, timeout=15):
            calls.append(url)
            code = answers.pop(0) if answers else 200
            if code != 200:
                raise urllib.error.HTTPError(url, code, "blocked", {}, None)
            return b"<rss><channel></channel></rss>"
        gc.get = get
        for _ in range(6):
            self.assertEqual(gc.parse("Automotive", '"Hyundai Motor"'), [])
        self.assertEqual(len(calls), 5)                                             # 여섯째는 부르지 않는다
        kinds = [c.get("errorType") for c in gc.GLOBAL_FEED_CHECKS]
        self.assertEqual([k for k in kinds if k and k.startswith("HTTPError")],
                         ["HTTPError_503", "HTTPError_429", "HTTPError_503", "HTTPError_429"])
        self.assertEqual(kinds[-1], "BingRateLimitSkip")
        self.assertEqual(gc.GLOBAL_FEED_CHECKS[-1]["status"], "transport_or_xml_error")   # 0건이 아니라 실패
        self.assertIn("1개를 더 부르지 않음", gc.bing_note())
        self.assertNotIn("Hyundai", gc.bing_note())                                  # 검색어는 로그에 안 남긴다

    def test_success_resets_the_count(self):
        import urllib.error
        answers = [429, 429, 200, 429, 429]

        def get(url, timeout=15):
            code = answers.pop(0) if answers else 200
            if code != 200:
                raise urllib.error.HTTPError(url, code, "blocked", {}, None)
            return b"<rss><channel></channel></rss>"
        gc.get = get
        for _ in range(5):
            gc.parse("Automotive", '"Kia"')
        self.assertIsNone(gc.bing_note())                                            # 성공 한 번 뒤 둘만 잇따름


class SiteQueriesGrouped(unittest.TestCase):
    """12-18: 빙은 'site:X a OR b'를 '(site:X a) OR b'로 읽는다 — 매체 지정 검색은 낱말 묶음을 괄호로 싼다(탐침: Reuters 12/12)."""
    def test_every_site_query_groups_its_or_terms(self):
        for label, q in gc.QUERIES:
            if q.startswith("site:"):
                rest = q.split(" ", 1)[1]
                self.assertTrue(rest.startswith("(") and rest.endswith(")"), label)

    def test_bing_query_wraps_ungrouped_site_or_chain(self):
        from scripts.news_rss_provider import bing_query
        self.assertEqual(bing_query("site:reuters.com automotive OR EV OR Hyundai when:2d"),
                         "site:reuters.com (automotive OR EV OR Hyundai)")
        self.assertEqual(bing_query("site:reuters.com (automotive OR EV)"), "site:reuters.com (automotive OR EV)")
        self.assertEqual(bing_query("site:motie.go.kr (고시 OR 시행) (자동차 OR 철강)"), "site:motie.go.kr (고시 OR 시행) (자동차 OR 철강)")
        self.assertEqual(bing_query("site:reuters.com Hyundai"), "site:reuters.com Hyundai")
        self.assertEqual(bing_query('"POSCO" OR "Hyundai Steel"'), '"POSCO" OR "Hyundai Steel"')


def gc_pipeline_version():
    from scripts.global_news_pipeline import AI_TRANSLATION_VERSION
    return AI_TRANSLATION_VERSION


class WorkerTranslateFailures(unittest.TestCase):
    """12-18: 워커 번역이 실패한 이유(HTTP 상태·예외 이름·워커가 돌려준 이유)를 건수로 센다 — 키·기사 글은 남기지 않는다."""
    def setUp(self):
        import os
        self._env = os.environ.get("MCP_ACCESS_TOKEN")
        os.environ["MCP_ACCESS_TOKEN"] = "test-token-0123456789abcdef"
        self._urlopen = gc.urllib.request.urlopen
        gc.reset_worker_state()

    def tearDown(self):
        import os
        gc.urllib.request.urlopen = self._urlopen
        if self._env is None:
            os.environ.pop("MCP_ACCESS_TOKEN", None)
        else:
            os.environ["MCP_ACCESS_TOKEN"] = self._env
        gc.reset_worker_state()
        gc.FALLBACK_PREV.clear()

    def test_reasons_are_counted(self):
        import io
        import json as _json
        import urllib.error
        answers = [
            urllib.error.HTTPError("https://w.example/ingest/translate", 503, "x", {}, None),
            TimeoutError(),
            {"results": [{"ko": "", "status": "failed", "reason": "gemma-3-12b-it: 5018: model busy"}]},
            {"results": [{"ko": "현대차, 공장 증설", "status": "translated_ai"}]},
            {"results": [{"ko": "", "status": "failed", "reason": "gemma-3-12b-it: 응답 꼴 usage"}]},
        ]

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=None):
            a = answers.pop(0)
            if isinstance(a, BaseException):
                raise a
            return Resp(_json.dumps(a).encode())
        gc.urllib.request.urlopen = fake
        self.assertEqual(gc.worker_translate("Hyundai plant"), "")
        self.assertEqual(gc.worker_translate("Hyundai plant"), "")
        self.assertEqual(gc.worker_translate("Hyundai plant"), "")
        self.assertEqual(gc.worker_translate("Hyundai plant"), "현대차, 공장 증설")
        self.assertEqual(gc.worker_summarize("Title", "Body text"), "")
        self.assertEqual(dict(gc.WORKER_FAILS), {
            "HTTP 503": 1, "TimeoutError": 1,
            "gemma-3-12b-it: 5018: model busy": 1,
            "요약 gemma-3-12b-it: 응답 꼴 usage": 1})
        self.assertFalse(any("test-token" in k or "Hyundai plant" in k for k in gc.WORKER_FAILS))
        self.assertFalse(gc._WORKER_STATE["quotaOut"])

    def test_pretranslate_titles_in_batches_and_skip_reused(self):
        # 12-18: 새로 옮길 제목만 묶어 워커에(16개씩 한 요청, batch:true) — 지난 번역을 다시 쓸 줄은 보내지 않는다
        import io
        import json as _json
        bodies = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=None):
            body = _json.loads(req.data.decode())
            bodies.append(body)
            res = [{"ko": f"번역 {t[-2:]}", "status": "translated_ai", "batch": True} if "fail" not in t else
                   {"ko": "", "status": "failed", "reason": "gemma-3-12b-it: 묶음 번호 꼴 어긋남"} for t in body["texts"]]
            return Resp(_json.dumps({"results": res}).encode())
        gc.urllib.request.urlopen = fake
        rows = [{"title": f"Hyundai headline {i:02d}", "url": f"https://e/{i}", "summary": ""} for i in range(20)]
        rows.append({"title": "Kia fail case", "url": "https://e/fail", "summary": ""})
        reused = {"title": "Old one", "url": "https://e/old", "summary": "", "koTitle": "옛 번역", "koSummary": "",
                  "translationStatus": "translated_ai", "translationVersion": gc_pipeline_version()}
        rows.append(dict(reused, koTitle=None, translationStatus=None))
        out = gc.pretranslate_titles(rows, [reused])
        self.assertEqual([len(b["texts"]) for b in bodies], [16, 5])                    # 21개 → 16 + 5, 'Old one'은 안 보냄
        self.assertTrue(all(b["batch"] is True for b in bodies))
        self.assertNotIn("Old one", [t for b in bodies for t in b["texts"]])
        self.assertEqual(out["Hyundai headline 07"], "번역 07")
        self.assertNotIn("Kia fail case", out)                                            # 못 받은 제목은 하나씩(translate)
        gc.PRE_TITLES.update(out)
        self.assertEqual(gc.translate("Hyundai headline 07"), ("번역 07", "translated_ai"))
        self.assertIn("gemma-3-12b-it: 묶음 번호 꼴 어긋남", gc.WORKER_FAILS)
        gc.PRE_TITLES.clear()
        # 출입처 외신이 먼저 간다(한도가 중간에 바닥나도 출입처 제목부터 AI 번역)
        bodies.clear()
        rows2 = [{"title": f"General {i}", "url": f"https://g/{i}", "summary": ""} for i in range(3)]
        rows2.append({"title": "POSCO beat item", "url": "https://g/beat", "summary": "", "beatCompanies": ["포스코"]})
        gc.pretranslate_titles(rows2, [])
        self.assertEqual(bodies[0]["texts"][0], "POSCO beat item")
        # 12-18 저녁: 설명(요약 칸 앞 900자)도 같은 묶음으로 — 제목을 다 보낸 뒤(출입처 먼저). 지난 번역을 다시 쓸 줄·빈 설명·한국어 설명은 안 보냄
        bodies.clear()
        long_desc = "Hyundai Motor Group is promoting Randy Parker to lead global sales. " * 20     # 900자에서 자른 그대로가 열쇠
        rows3 = [{"title": "Gen title", "url": "https://d/1", "summary": "General desc text"},
                 {"title": "Beat title", "url": "https://d/2", "summary": long_desc, "beatCompanies": ["현대차"]},
                 {"title": "No desc", "url": "https://d/3", "summary": ""},
                 {"title": "Korean desc", "url": "https://d/4", "summary": "현대차가 공장을 짓는다"},
                 dict(reused, koTitle=None, translationStatus=None, summary="")]
        out3 = gc.pretranslate_titles(rows3, [reused])
        sent = [t for b in bodies for t in b["texts"]]
        key = gc.clean(long_desc[:900])[:1000]
        self.assertEqual(sent, ["Beat title", "Gen title", "No desc", "Korean desc", key, "General desc text"])
        gc.PRE_TITLES.update(out3)
        self.assertEqual(gc.translate(long_desc[:900]), (out3[key], "translated_ai"))   # translate_selected가 보내는 설명 그대로 맞는다
        gc.PRE_TITLES.clear()

    def test_translation_summary_counts_only(self):
        gc._worker_fail("llama-4-scout-17b-16e-instruct: 4006: you have used up your daily free allocation")
        out = gc.translation_summary([{"translationStatus": "translated_ai", "title": "A secret headline"},
                                      {"translationStatus": "translation_failed"}, {"translationStatus": "translated_fallback"}])
        self.assertEqual(out["statuses"], {"translated_ai": 1, "translation_failed": 1, "translated_fallback": 1})
        self.assertEqual((out["workerFailures"], out["quotaOut"]), (1, True))
        self.assertIn("4006", out["topReason"])
        self.assertNotIn("secret", str(out))

    def test_quota_out_stops_worker_and_reuses_last_fallback(self):
        # 12-18: 한도 소진(4006)을 받으면 이번 실행은 워커를 더 안 부르고, 지난 보조 번역이 있으면 MyMemory도 다시 안 부른다
        import io
        import json as _json
        asked = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout=None):
            asked.append(req.full_url)
            return Resp(_json.dumps({"results": [{"ko": "", "status": "failed",
                                                  "reason": "llama-4-scout-17b-16e-instruct: 4006: you have used up your daily free allocation of 10,000 neurons"}]}).encode())
        gc.urllib.request.urlopen = fake
        mm = []
        orig_get = gc.get
        try:
            gc.get = lambda url, timeout=15: mm.append(url) or b'{"responseData":{"translatedText":"\ubcf4\uc870 \ubc88\uc5ed"}}'
            gc.FALLBACK_PREV.update(gc.remember_fallbacks([
                {"title": "Kia breaks ground in Mexico", "koTitle": "기아, 멕시코 착공", "translationStatus": "translated_fallback",
                 "summary": "Kia started work.", "koSummary": "기아가 공사를 시작했다.", "summaryTranslationStatus": "translated_fallback"},
                {"title": "Old AI one", "koTitle": "AI 번역", "translationStatus": "translated_ai"}]))
            self.assertEqual(gc.translate("Kia breaks ground in Mexico"), ("기아, 멕시코 착공", "translated_fallback"))
            self.assertTrue(gc._WORKER_STATE["quotaOut"])
            self.assertEqual(gc.translate("Kia started work."), ("기아가 공사를 시작했다.", "translated_fallback"))
            self.assertEqual(gc.translate("Brand new headline"), ("보조 번역", "translated_fallback"))   # 처음 보는 글은 MyMemory
            self.assertEqual(len(asked), 1)                                                            # 워커는 처음 한 번만
            self.assertEqual(len(mm), 1)                                                               # MyMemory는 처음 보는 글만
            self.assertEqual(gc._WORKER_STATE["skipped"], 2)
            self.assertNotIn("Old AI one", gc.FALLBACK_PREV)                                           # AI 번역은 여기 안 넣는다(캐시가 따로 다시 씀)
            long = "Word " * 300                                                                       # 설명은 앞 900자만 번역에 보낸다
            gc.FALLBACK_PREV.update(gc.remember_fallbacks([{"title": "T", "koTitle": "제목", "translationStatus": "translated_ai",
                                                             "summary": long, "koSummary": "긴 설명 번역", "summaryTranslationStatus": "translated_fallback"}]))
            self.assertEqual(gc.translate(long[:900]), ("긴 설명 번역", "translated_fallback"))
        finally:
            gc.get = orig_get


class CutNumberInDescription(unittest.TestCase):
    """12-18: 매체 RSS 설명이 숫자 중간에서 잘리면('more than 287,0 ...') 번역이 '287곳'이 됐다 — 잘린 숫자 조각은 뗀다"""
    def test_drop_cut_number(self):
        self.assertEqual(gc.drop_cut_number("bringing the total number of integrated DC fast-charging stations to more than 287,0 ..."),
                         "bringing the total number of integrated DC fast-charging stations to more than …")
        self.assertEqual(gc.drop_cut_number("Sales rose 12% to 65,432 units …"), "Sales rose 12% to 65,432 units …")   # 숫자 뒤 낱말이 있으면 그대로
        self.assertEqual(gc.drop_cut_number("Sales rose 12% to 65,4…"), "Sales rose 12% to …")                       # 잘린 자리 바로 앞 숫자는 온전한지 알 수 없다
        self.assertEqual(gc.drop_cut_number("Hyundai Motor Group is promoting Randy Parker ..."), "Hyundai Motor Group is promoting Randy Parker ...")
        self.assertEqual(gc.drop_cut_number("Kia sold 65,432 units in November."), "Kia sold 65,432 units in November.")
        self.assertEqual(gc.drop_cut_number(""), "")


class MyMemoryEmailInBody(unittest.TestCase):
    """12-18: MyMemory 연락용 이메일은 요청 본문(POST)으로만 — 주소(URL)에 넣지 않는다. 본문을 안 받으면 익명 GET으로."""
    EMAIL = "reporter-test@example.com"

    def setUp(self):
        import os
        self._env = os.environ.get("MYMEMORY_EMAIL")
        self._urlopen, self._get = gc.urllib.request.urlopen, gc.get
        gc.MYMEMORY_STATS.clear()
        gc._MYMEMORY.update(post=None, limited=False)
        self.posts, self.gets = [], []

    def tearDown(self):
        import os
        gc.urllib.request.urlopen, gc.get = self._urlopen, self._get
        if self._env is None:
            os.environ.pop("MYMEMORY_EMAIL", None)
        else:
            os.environ["MYMEMORY_EMAIL"] = self._env
        gc.MYMEMORY_STATS.clear()
        gc._MYMEMORY.update(post=None, limited=False)

    def wire(self, post_answers, get_answer=None):
        import io
        import json as _json
        import urllib.error

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            self.posts.append((req.full_url, req.data.decode(), req.get_method()))
            a = post_answers.pop(0)
            if isinstance(a, int):
                raise urllib.error.HTTPError(req.full_url, a, "x", {}, None)
            return Resp(_json.dumps(a).encode())
        gc.urllib.request.urlopen = fake_urlopen
        gc.get = lambda url, timeout=15: self.gets.append(url) or _json.dumps(get_answer or {"responseData": {"translatedText": "익명 번역"}}).encode()

    def test_email_goes_in_body_never_in_url(self):
        import os
        os.environ["MYMEMORY_EMAIL"] = self.EMAIL
        self.wire([{"responseData": {"translatedText": "현대차, 공장 증설"}, "responseStatus": 200}])
        self.assertEqual(gc.mymemory("Hyundai expands plant"), "현대차, 공장 증설")
        url, body, method = self.posts[0]
        self.assertEqual((url, method), (gc.MYMEMORY_URL, "POST"))
        self.assertNotIn("@", url)                                                 # 이메일은 주소에 없다
        self.assertIn("de=reporter-test%40example.com", body)
        self.assertEqual(self.gets, [])
        self.assertEqual(gc.MYMEMORY_STATS["이메일(본문) 성공"], 1)

    def test_body_not_read_falls_back_to_anonymous_get_without_email(self):
        import os
        os.environ["MYMEMORY_EMAIL"] = self.EMAIL
        no_query = {"responseData": {"translatedText": "NO QUERY SPECIFIED. EXAMPLE REQUEST: GET?Q=HELLO&LANGPAIR=EN|IT"}, "responseStatus": 403}
        self.wire([no_query, no_query, no_query])
        for _ in range(4):
            self.assertEqual(gc.mymemory("Kia unveils EV"), "익명 번역")
        self.assertEqual(len(self.posts), 3)                                        # 세 번 내리 번역 없으면 본문 방식 멈춤
        self.assertEqual(gc._MYMEMORY["post"], False)
        self.assertEqual(len(self.gets), 4)
        self.assertTrue(all("@" not in g and "de=" not in g for g in self.gets))     # 익명 GET에는 이메일이 없다

    def test_http_405_stops_body_at_once_and_quota_warning_counts(self):
        import os
        os.environ["MYMEMORY_EMAIL"] = self.EMAIL
        self.wire([405], get_answer={"responseData": {"translatedText": "MYMEMORY WARNING: YOU USED ALL AVAILABLE FREE TRANSLATIONS FOR TODAY"}, "quotaFinished": True})
        self.assertEqual(gc.mymemory("POSCO news"), "")
        self.assertEqual(gc.mymemory("POSCO news two"), "")
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(gc.MYMEMORY_STATS["한도 경고"], 2)

    def test_429_stops_mymemory_for_the_run_no_anonymous_retry(self):
        # 12-18 운영: 본문 POST가 429를 받으면 익명 GET으로 같은 글을 다시 불렀다(이메일(본문) HTTP 429 6 · 익명 GET HTTPError 6)
        import os
        os.environ["MYMEMORY_EMAIL"] = self.EMAIL
        self.wire([429])
        self.assertEqual(gc.mymemory("Hyundai news"), "")
        self.assertEqual(gc.mymemory("Kia news"), "")
        self.assertEqual((len(self.posts), self.gets), (1, []))                     # 429 뒤엔 익명 GET도 다음 글도 안 부른다
        self.assertEqual(gc.MYMEMORY_STATS["429 뒤 안 부름"], 1)
        # 이메일 없이 익명 GET이 429면 그 뒤로 안 부른다
        import urllib.error
        gc._MYMEMORY.update(post=None, limited=False)
        os.environ.pop("MYMEMORY_EMAIL", None)
        calls = []

        def busy(url, timeout=15):
            calls.append(url)
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        gc.get = busy
        self.assertEqual(gc.mymemory("POSCO one"), "")
        self.assertEqual(gc.mymemory("POSCO two"), "")
        self.assertEqual(len(calls), 1)

    def test_without_email_only_anonymous_get(self):
        import os
        os.environ.pop("MYMEMORY_EMAIL", None)
        self.wire([])
        self.assertEqual(gc.mymemory("LG Chem plant"), "익명 번역")
        self.assertEqual(self.posts, [])


if __name__ == "__main__":
    unittest.main()
