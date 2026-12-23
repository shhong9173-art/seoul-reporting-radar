"""Radar press check: hint → candidate, item-date window, verdict history, failures not zero."""
import datetime as dt
import hashlib
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import radar_press_check as rpc  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 10, 28, 8, 50, tzinfo=KST)
SUIT = {"소송": ["소송", "제소", "판결", "항소", "불복"], "국제무역법원": ["국제무역법원", "무역법원", "CIT"]}

# Shape of /ingest/radar-items (digest.mjs radarItems).
ITEMS = [
    {"tier": "A", "watch": "미국 소송·ITC", "id": "cl:74869986", "date": "2026-09-29", "company": "포스코",
     "fact": "국제무역법원(무역구제 소송) · 원고: CIT 「POSCO v. United States」 접수", "url": "https://cl/1",
     "check": {"who": "포스코", "terms": ["국제무역법원", "소송"], "alts": SUIT}},
    {"tier": "A", "watch": "공장등록·관보", "id": "fac:448:2026-10-27", "date": "2026-10-27T11:09:00+09:00", "company": "KG스틸",
     "fact": "등록 내용 변경: 고용 856→690명",
     "check": {"who": "KG스틸", "terms": ["인력", "감축"], "alts": {"인력": ["인력", "인원", "직원"], "감축": ["감축", "감소", "희망퇴직"]}}},
    {"tier": "B", "watch": "국회 법안", "id": "bills:발의|대외무역법|2026-10-27", "date": "2026-10-27", "company": "통상·산업",
     "fact": "법안 발의: 대외무역법 일부개정법률안 — 최수진 대표발의",
     "check": {"who": "대외무역법", "terms": ["개정안", "최수진"], "alts": {"개정안": ["개정안", "발의", "법안"]}}},
    {"tier": "B", "watch": "공장등록·관보", "id": "fac:9", "date": "2026-10-27", "company": "효성중공업(관련)",
     "fact": "새 공장", "check": {"who": "효성중공업(관련)·일진전기", "terms": ["창원", "공장", "신설"], "alts": {}}},
    {"tier": "A", "watch": "공장등록·관보", "id": "fac:10", "date": "2026-10-27", "company": "현대위아", "fact": "업종 문구 변경"},  # no hint
]


class R:
    def __init__(self, code=200, body=None, content=b""):
        self.status_code, self.body, self.content = code, body or {}, content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self.body


def article(title, day):
    d = dt.date.fromisoformat(day)
    # 12-01: abs(hash(title)) % 1000은 실행마다 바뀌는 해시라 제목 셋 중 둘이 같은 주소로 겹치면(약 0.3%) 근거 하나가 합쳐져 사라졌다
    return {"title": title, "description": "", "originallink": f"https://n/{hashlib.sha1(title.encode()).hexdigest()[:12]}",
            "pubDate": d.strftime("%a, %d %b %Y 09:00:00 +0900")}


def channels(naver_by_word, queries=None):
    def get(url, params=None, headers=None, timeout=None):
        if "naverapihub" in url or "openapi.naver.com" in url:
            q = params["query"]
            if queries is not None:
                queries.append(q)
            return R(200, {"items": [a for w, arts in naver_by_word.items() if w in q for a in arts]})
        return R(200, content=b"<rss><channel></channel></rss>")
    return get


OLD_POSCO = [article("포스코, 美 국제무역법원에 상계관세 소송", "2026-09-20")]  # before the item's window (09-26)
KG = [article("KG스틸, 당진공장 인력 감축 착수", "2026-10-27")]


def go(get, previous=None, now=NOW, naver=True):
    env = {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"} if naver else {"NAVER_CLIENT_ID": "", "NAVER_CLIENT_SECRET": ""}
    with patch.dict(os.environ, env):
        return rpc.run(ITEMS, now=now, previous=previous, get=get, sleep=lambda s: None)


class Candidates(unittest.TestCase):
    def test_hints_become_candidates_a_first_with_item_window(self):
        rows = rpc.candidates(ITEMS, now=NOW)
        self.assertEqual([r["id"] for r in rows], ["fac:448:2026-10-27", "cl:74869986", "bills:발의|대외무역법|2026-10-27", "fac:9"])
        by = {r["id"]: r for r in rows}
        self.assertEqual(by["cl:74869986"]["since"], "2026-09-26")
        self.assertEqual(by["fac:448:2026-10-27"]["since"], "2026-10-24")
        self.assertEqual(by["fac:9"]["company"], "효성중공업")  # '(관련)' and the second company dropped
        self.assertEqual(by["fac:9"]["alts"], {})
        self.assertEqual(by["cl:74869986"]["numbers"], [])  # no number matching for radar items

    def test_hint_since_overrides_the_item_date(self):
        # 바레인 월간 보고서 줄: 처음 본 날(11-02)이 아니라 낙찰 결정 달(08-01)부터 대조 — 10-20 [단독]이 '앞선 기사'로 빠지지 않게
        item = {"tier": "B", "watch": "해외 발주처 낙찰", "id": "bh:Aug 2026 Awarding Report.pdf:0", "date": "2026-11-02T11:17:00+09:00",
                "company": "일진전기", "fact": "해외 낙찰(월간 보고서)", "check": {"who": "일진전기", "terms": ["바레인", "수주"], "places": ["바레인"], "since": "2026-08-01"}}
        row = rpc.candidates([item], now=NOW)[0]
        self.assertEqual(row["since"], "2026-07-29")
        item["check"].pop("since")
        self.assertEqual(rpc.candidates([item], now=NOW)[0]["since"], "2026-10-30")

    def test_hint_after_is_the_exact_start(self):
        # 노동위 조정 결과 확인(11-04): 회의일(after)부터만 센다 — 회의 전 분쟁 기사는 결과 보도가 아니다
        item = {"tier": "B", "watch": "노동위 회의(조정·심판)", "id": "labor:04:2026조정59:2026-11-04:result", "date": "2026-11-05T00:00:00+00:00",
                "company": "LG화학", "fact": "조정 결과 확인", "check": {"who": "LG화학", "terms": ["조정 결과"], "after": "2026-11-04"}}
        self.assertEqual(rpc.candidates([item], now=NOW)[0]["since"], "2026-11-04")

    def test_non_dict_hint_is_skipped_not_fatal(self):
        # 11-05~11-08: 무역위 항목의 check 자리에 안내 글자가 들어와 대조 전체가 AttributeError로 7회 연속 멈췄다
        bad = {"tier": "B", "watch": "무역구제", "id": "ktc:meeting:00000312", "date": "2026-11-05T09:00:00+09:00",
               "company": "석도강판", "fact": "무역위원회 회의 안내", "check": "품목의 국내 생산자를 확인"}
        rows = rpc.candidates([bad] + ITEMS, now=NOW)
        self.assertNotIn("ktc:meeting:00000312", [r["id"] for r in rows])
        self.assertEqual(len(rows), len(rpc.candidates(ITEMS, now=NOW)))

    def test_india_filing_with_only_its_place_is_not_screened_12_23(self):
        # 12-23: 사건을 못 고른 인도 법인 공시('Updates' 정정 설명)는 '인도'(지명)뿐 — 「현대차 인도법인 ○○」 기사가 다 맞거나 '미보도 후보'가 늘 거짓
        x = {"tier": "B", "watch": "인도 법인 공시", "id": "nse:HMILNSE_misc.pdf", "date": "2026-12-22T21:09:00+09:00", "company": "현대차(인도 법인)",
             "fact": "Hyundai Motor India Limited NSE 공시 · Updates", "check": {"who": "현대차", "terms": ["인도"], "places": ["인도"], "must": ["인도"]}}
        self.assertNotIn(x["id"], [r["id"] for r in rpc.candidates([x], now=NOW)])
        self.assertIn(x["id"], [r["id"] for r in rpc.candidates([dict(x, check=dict(x["check"], terms=["인도", "인사"]))], now=NOW)])

    def test_limit(self):
        many = [dict(ITEMS[1], id=f"x{i}") for i in range(60)]
        self.assertEqual(len(rpc.candidates(many, now=NOW)), rpc.MAX_ITEMS)


class Run(unittest.TestCase):
    def test_verdicts_respect_the_item_date(self):
        queries = []
        doc = go(channels({"포스코": OLD_POSCO, "KG스틸": KG}, queries))
        by = {r["id"]: r for r in doc["items"]}
        self.assertEqual(by["cl:74869986"]["verdict"], "미보도 후보")  # the only article predates the filing window
        self.assertEqual(by["fac:448:2026-10-27"]["verdict"], "관련 보도 있음")
        self.assertEqual(by["fac:448:2026-10-27"]["evidence"][0]["date"], "2026-10-27")
        self.assertEqual(by["bills:발의|대외무역법|2026-10-27"]["verdict"], "미보도 후보")
        self.assertIn("대외무역법 개정안 최수진", queries)
        self.assertIn("포스코 국제무역법원 소송", queries)
        self.assertEqual((doc["received"], doc["screened"]), (5, 4))
        self.assertEqual(doc["counts"]["미보도 후보"], 3)
        self.assertEqual(by["cl:74869986"]["firstVerdict"], "미보도 후보")
        self.assertEqual(doc["schema"], "radar_check/v1")

    def test_trade_remedy_story_named_after_another_respondent_counts_12_08(self):
        # 12-08 유정용 강관 예비: 개별 조사 대상 일진제강·세아제강. 뉴스필드 「…일진제강…미국선 '1.22% 덤핑' 예비판정」은 '세아제강 관세'
        # 질의로 안 잡혔고 제목엔 '반덤핑'이 아니라 '덤핑'이었다 — 같은 고시의 다른 한국 업체(aka)와 '덤핑'(alts)으로 잡는다
        item = {"tier": "A", "watch": "무역구제", "id": "fr:2026-24848", "date": "2026-12-08", "company": "세아제강·현대제철",
                "fact": "미국 관보 예비 판정: Certain Oil Country Tubular Goods … 세아제강 9.80%→0.00%, 현대제철 19.49%→1.22%",
                "check": {"who": "세아제강", "terms": ["관세", "반덤핑"], "alts": {"반덤핑": ["반덤핑", "덤핑"]}, "must": ["유정용", "강관"],
                          "either": ["유정용", "강관"], "aka": ["일진제강", "현대스틸파이프"]}}
        news = [article("중국산 강관 덤핑 막아달라 제소한 일진제강…미국선 '1.22% 덤핑' 예비판정", "2026-12-08")]
        queries = []
        env = {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}
        with patch.dict(os.environ, env):
            doc = rpc.run([item], now=dt.datetime(2026, 12, 8, 8, 50, tzinfo=KST), previous=None,
                          get=channels({"일진제강": news}, queries), sleep=lambda s: None)
        row = doc["items"][0]
        self.assertIn("일진제강 관세", queries)
        self.assertEqual(row["verdict"], "관련 보도 있음")
        self.assertIn("일진제강", row["evidence"][0]["title"])

    def test_history_shows_when_a_story_appeared(self):
        first = go(channels({"포스코": OLD_POSCO}))
        later = NOW + dt.timedelta(hours=10)
        news = [article("포스코, 美 국제무역법원 상계관세 소송서 패소", "2026-10-28")]
        doc = go(channels({"포스코": news}), previous=first, now=later)
        r = next(x for x in doc["items"] if x["id"] == "cl:74869986")
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertEqual((r["firstVerdict"], r["firstCheckedAt"]), ("미보도 후보", NOW.isoformat(timespec="seconds")))
        self.assertEqual(r["checkedAt"], later.isoformat(timespec="seconds"))

    def test_items_no_longer_listed_are_kept_for_a_while(self):
        first = go(channels({}))
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run(ITEMS[:1], now=NOW + dt.timedelta(days=1), previous=first, get=channels({}), sleep=lambda s: None)
        self.assertIn("fac:448:2026-10-27", {r["id"] for r in doc["items"]})
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            old = rpc.run([], now=NOW + dt.timedelta(days=20), previous=doc, get=channels({}), sleep=lambda s: None)
        self.assertEqual(old["items"], [])

    def test_older_items_are_rechecked_once_when_their_queries_change(self):
        # 11-09: 72시간이 지난 강관 관보는 질의가 바뀌어도('현대제철 관세 보조금' → 품목 '강관' 질의) 옛 결과 그대로였다
        pipe = {"tier": "B", "watch": "무역구제", "id": "fr:2026-22630", "date": "2026-10-23", "company": "현대제철",
                "fact": "미국 관보 최종 판정: Circular Welded Non-Alloy Steel Pipe", "check": {"who": "현대제철", "terms": ["관세", "판정"], "must": ["강관"],
                                                                                         "alts": {"관세": ["관세", "반덤핑"], "판정": ["판정", "확정"]}}}
        same = dict(pipe, id="fr:same", check={"who": "현대제철", "terms": ["관세", "판정"]})
        never = dict(pipe, id="fr:never")
        prev = {"items": [{"id": "fr:2026-22630", "verdict": "관련 보도 있음", "queries": ["현대제철 관세", "현대제철 관세 보조금"],
                           "checkedAt": "2026-10-25T00:29:00+09:00", "firstVerdict": "미보도 후보", "firstCheckedAt": "2026-10-24T08:50:00+09:00"},
                          {"id": "fr:same", "verdict": "미보도 후보", "queries": ["현대제철 관세", "현대제철 관세 판정"], "checkedAt": "2026-10-25T00:29:00+09:00",
                           "judge": rpc.ss.JUDGE_VERSION}]}
        seen = []
        news = [article("美, 현대제철 강관 반덤핑 4.20% 확정", "2026-10-24")]
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run(ITEMS[:1], now=NOW, previous=prev, older=[ITEMS[0], pipe, same, never], get=channels({"강관": news}, seen), sleep=lambda s: None)
        rows = {r["id"]: r for r in doc["items"]}
        stamp = NOW.isoformat(timespec="seconds")
        self.assertEqual(doc["rechecked"], 1)
        self.assertEqual((rows["fr:2026-22630"]["checkedAt"], rows["fr:2026-22630"]["recheck"]), (stamp, True))
        self.assertEqual(rows["fr:2026-22630"]["queries"], ["현대제철 관세", "현대제철 관세 판정", "현대제철 강관 관세"])
        self.assertEqual(rows["fr:2026-22630"]["prevQueries"], ["현대제철 관세", "현대제철 관세 보조금"])
        self.assertEqual((rows["fr:2026-22630"]["verdict"], rows["fr:2026-22630"]["firstVerdict"]), ("관련 보도 있음", "미보도 후보"))
        self.assertIn("현대제철 강관 관세", seen)
        self.assertEqual(rows["fr:same"]["checkedAt"], "2026-10-25T00:29:00+09:00")   # 규칙 같음 — 옛 결과 그대로
        self.assertNotIn("fr:never", rows)                                             # 대조한 적 없는 오래된 항목은 새로 안 봄
        self.assertNotIn("recheck", rows["cl:74869986"])                               # 72시간 항목은 평소대로
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            again = rpc.run(ITEMS[:1], now=NOW + dt.timedelta(hours=10), previous=doc, older=[pipe], get=channels({}), sleep=lambda s: None)
        self.assertEqual(again["rechecked"], 0)                                        # 한 번 다시 본 뒤에는 질의가 같아 안 봄

    def test_evidence_titles_get_number_match_with_the_item(self):
        # 11-09: '관련 보도 있음' 근거 기사 제목의 숫자가 항목 숫자와 같은지 — 같은 사건인지 가르는 근거(판정은 안 바꿈)
        pipe = {"tier": "B", "watch": "무역구제", "id": "fr:2026-22630", "date": "2026-10-27", "company": "현대제철",
                "fact": "미국 관보 최종 판정: Circular Welded Pipe · 반덤핑 세율(관보 표): 현대제철 4.20%(직전 최종 0.00%·예비 4.19%)",
                "check": {"who": "현대제철", "terms": ["관세", "판정"], "must": ["강관"], "alts": {"관세": ["관세", "반덤핑"], "판정": ["판정", "확정"]}}}
        news = [article("[미르의 글로벌 레이더] 현대제철 강관 반덤핑 예비 4.19% 판정 뒤 최종", "2026-10-27"),
                article("[단독] 美, 현대제철 강관 반덤핑 4.20% 확정…휴스틸은 0%", "2026-10-27"),
                article("현대제철 강관 반덤핑 관세 확정 소식", "2026-10-27")]
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run([pipe], now=NOW, get=channels({"강관": news}), sleep=lambda s: None)
        row = doc["items"][0]
        self.assertEqual(row["verdict"], "관련 보도 있음")
        ev = row["evidence"]
        self.assertEqual(ev[0]["title"], "[단독] 美, 현대제철 강관 반덤핑 4.20% 확정…휴스틸은 0%")   # 숫자까지 같은 기사 먼저
        self.assertEqual(ev[0]["numbers"], {"article": ["4.20%"], "found": ["4.20%"]})
        prelim = next(e for e in ev if "4.19%" in e["title"])
        self.assertEqual(prelim["numbers"], {"article": ["4.19%"], "found": []})               # 예비 숫자는 항목의 '직전·예비' 괄호라 안 셈
        self.assertNotIn("numbers", next(e for e in ev if e["title"] == "현대제철 강관 반덤핑 관세 확정 소식"))   # 제목에 숫자 없음

    def test_same_product_two_korean_names_are_both_searched(self):
        # 11-19: 영국 'AD0071 Hot-rolled steel plate' 최종 권고를 '포스코 영국 반덤핑'으로만 찾아 EU 베트남 냉연 기사가 '관련 보도 있음'으로 붙었고,
        # 실제 보도는 「영국 정부, 한국산 열연강판 반덤핑 관세 확정…현대제철 7.04%·포스코 12.19%」(기자 기록 이름은 '후판')
        tra = {"tier": "A", "watch": "무역구제", "id": "trafile:AD0071:1272", "date": "2026-11-19T07:40:00+09:00", "company": "포스코·현대제철",
               "fact": "영국 TRA 공개기록 · AD0071 Hot-rolled steel plate: Trade Remedies Authority 제출 「AD0071 Final Recommendation」",
               "check": {"who": "포스코", "terms": ["영국", "반덤핑"], "must": ["열연", "후판"], "either": ["열연", "후판"], "alts": {}}}
        self.assertEqual(rpc.candidates([tra], now=NOW)[0]["either"], ["열연", "후판"])
        seen, web = [], []
        news = {"열연": [article("영국 정부, 한국산 열연강판 반덤핑 관세 확정…현대제철 7.04%·포스코 12.19%", "2026-11-19")],
                "영국": [article("EU, 베트남산 냉연강판에 16% 반덤핑 관세 부과…포스코도 포함", "2026-11-17")]}
        base = channels(news, seen)

        def get(url, params=None, headers=None, timeout=None):
            if "bing.com" in url or "news.google.com" in url:
                web.append(url)
            return base(url, params=params, headers=headers, timeout=timeout)
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run([tra], now=dt.datetime(2026, 11, 19, 8, 50, tzinfo=NOW.tzinfo), get=get, sleep=lambda s: None)
        row = doc["items"][0]
        self.assertEqual(row["queries"], ["포스코 영국", "포스코 영국 반덤핑", "포스코 열연 영국", "포스코 후판 영국"])
        self.assertTrue(any("%ED%9B%84%ED%8C%90" in u for u in web) and any("%EC%97%B4%EC%97%B0" in u for u in web))   # 빙·구글도 두 이름 다
        self.assertEqual(row["verdict"], "관련 보도 있음")
        self.assertEqual(row["evidence"][0]["title"], "영국 정부, 한국산 열연강판 반덤핑 관세 확정…현대제철 7.04%·포스코 12.19%")
        vn = next(e for e in row["evidence"] if "베트남산 냉연" in e["title"])
        self.assertIn("열연·후판 없음 — 다른 사업장·다른 건 기사일 수 있음", vn["why"])                    # 품목이 다른 기사는 약한 근거로만

    def test_never_checked_A_items_past_72_hours_are_checked_once(self):
        # 11-22: 11-20 제네시스 미국 홈 '2028 G80'(A, 즉시 알림 보냄)은 대조 낱말이 11-21에 생겨 72시간 안에 못 보고 '아직 대조 전'으로 남았다
        page = {"tier": "A", "watch": "해외 공식 페이지", "id": "genesis-us-home:2026-11-20T03:30:48+09:00", "date": "2026-11-20T03:30:48+09:00",
                "company": "현대차(제네시스)", "fact": "제네시스 미국 홈 문구 변화: + 2028 G80 / 2028 GV80", "check": {"who": "제네시스", "terms": ["G80", "GV80"]}}
        b_never = dict(page, id="b:never", tier="B")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run([], now=NOW, previous={"items": []}, older=[page, b_never], get=channels({}), sleep=lambda s: None)
        rows = {r["id"]: r for r in doc["items"]}
        self.assertEqual((doc["late"], doc["rechecked"]), (1, 0))
        self.assertTrue(rows[page["id"]]["late"])
        self.assertNotIn("b:never", rows)                                              # B는 그대로 새로 안 본다
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            again = rpc.run([], now=NOW + dt.timedelta(hours=4), previous=doc, older=[page], get=channels({}), sleep=lambda s: None)
        self.assertEqual(again["late"], 0)                                              # 한 번 본 뒤에는 질의가 같아 안 봄

    def test_never_checked_items_go_first_when_over_the_cap(self):
        # 11-22: 항목 53·상한 40 — 날짜 순으로만 자르면 늦게 잡힌 옛 날짜 항목이 실행마다 밀린다
        def item(i, date, tier="B"):
            return {"tier": tier, "watch": "공장 부지 건축허가", "id": f"bld:{i}", "date": date, "company": "현대차", "fact": "x",
                    "check": {"who": "현대차", "terms": ["공장", "증설"]}}
        fresh = [item(i, "2026-11-21") for i in range(rpc.MAX_ITEMS + 5)]
        old = [item(100 + i, "2026-10-15") for i in range(3)]
        prev = {"items": [{"id": f"bld:{i}", "queries": ["현대차 공장", "현대차 공장 증설"], "checkedAt": "2026-11-21T18:50:00+09:00"} for i in range(rpc.MAX_ITEMS + 5)]}
        seen = []
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run(fresh + old, now=NOW, previous=prev, get=channels({}, seen), sleep=lambda s: None)
        checked = {r["id"] for r in doc["items"] if r.get("checkedAt") == NOW.isoformat(timespec="seconds")}
        self.assertTrue({"bld:100", "bld:101", "bld:102"} <= checked)
        self.assertEqual(doc["screened"], rpc.MAX_ITEMS)

    def test_already_checked_items_rotate_oldest_check_first_over_the_cap(self):
        # 11-22: 항목 44·상한 40 — 이미 본 항목끼리 날짜 순으로만 두면 옛 날짜 항목(허가 10-13 LG화학 익산)이 09:55 대조 뒤 계속 밀렸다
        def item(i, date):
            return {"tier": "B", "watch": "공장 부지 건축허가", "id": f"bld:{i}", "date": date, "company": "현대차", "fact": "x",
                    "check": {"who": "현대차", "terms": ["공장", "증설"]}}
        q = ["현대차 공장", "현대차 공장 증설"]
        fresh = [item(i, "2026-11-21") for i in range(rpc.MAX_ITEMS)]
        old = [item(100, "2026-10-13")]
        prev = {"items": [{"id": f"bld:{i}", "queries": q, "checkedAt": "2026-11-22T15:33:00+09:00"} for i in range(rpc.MAX_ITEMS)]
                + [{"id": "bld:100", "queries": q, "checkedAt": "2026-11-22T09:55:00+09:00"}]}
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run(fresh + old, now=NOW, previous=prev, get=channels({}), sleep=lambda s: None)
        stamp = NOW.isoformat(timespec="seconds")
        rows = {r["id"]: r for r in doc["items"]}
        self.assertEqual(rows["bld:100"]["checkedAt"], stamp)                          # 가장 오래전에 본 것이 먼저
        self.assertEqual(doc["screened"], rpc.MAX_ITEMS)
        self.assertEqual(sum(1 for r in doc["items"] if r.get("checkedAt") != stamp), 1)   # 대신 방금(15:33) 본 하나가 이번에 빠진다

    def test_a_new_must_word_is_a_rule_change(self):
        # 11-22: #1048이 건축허가 판정에 시 이름을 필수로 넣었다 — 질의('LS일렉트릭 청주')는 그대로라 옛 판정(베트남 박닌 공장 기사로
        # '관련 보도 있음')이 다시 대조되지 않았다. 필수 낱말이 바뀌어도 규칙이 바뀐 것이다.
        bld = {"tier": "B", "watch": "공장 부지 건축허가", "id": "bld:1000000000000001051216", "date": "2026-10-22", "company": "LS일렉트릭",
               "fact": "건축허가: 엘에스일렉트릭(주)청주1공장 부지", "check": {"who": "LS일렉트릭", "terms": ["청주", "공장", "증설"], "places": ["청주"], "must": ["청주"]}}
        old_row = {"id": bld["id"], "verdict": "관련 보도 있음", "queries": ["LS일렉트릭 청주", "LS일렉트릭 청주 공장"], "checkedAt": "2026-11-22T08:45:00+09:00"}
        r = rpc.candidates([bld], now=NOW)[0]
        self.assertEqual(rpc.ss.queries(r), old_row["queries"])                        # 질의는 같다
        self.assertFalse(rpc.same_rule(old_row, r))                                    # 예전 기록엔 must가 없다
        self.assertTrue(rpc.same_rule({**old_row, "must": ["청주"]}, r))
        # 72시간 지난 항목: 한 번 다시 본다
        self.assertEqual([x["id"] for x in rpc.rechecks([bld], set(), {"items": [old_row]}, now=NOW)], [bld["id"]])
        # 72시간 안 항목: 상한을 넘는 날 규칙이 같은 이미 본 항목보다 먼저
        def item(i):
            return {"tier": "B", "watch": "공장 부지 건축허가", "id": f"bld:{i}", "date": "2026-11-21", "company": "현대차", "fact": "x",
                    "check": {"who": "현대차", "terms": ["공장", "증설"]}}
        fresh = [item(i) for i in range(rpc.MAX_ITEMS)]
        prev = {"items": [old_row] + [{"id": f"bld:{i}", "queries": ["현대차 공장", "현대차 공장 증설"], "checkedAt": "2026-11-22T08:45:00+09:00"} for i in range(rpc.MAX_ITEMS)]}
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run(fresh + [bld], now=NOW, previous=prev, get=channels({}), sleep=lambda s: None)
        rows = {x["id"]: x for x in doc["items"]}
        self.assertEqual(rows[bld["id"]]["checkedAt"], NOW.isoformat(timespec="seconds"))
        self.assertEqual(rows[bld["id"]]["must"], ["청주"])                              # 다음 실행이 견줄 수 있게 적어 둔다
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            self.assertEqual(rpc.rechecks([bld], set(), doc, now=NOW), [])             # 한 번 본 뒤에는 같은 규칙
        # 대조 시작일이 바뀌어도 규칙이 바뀐 것(늦게 본 사용승인은 사용승인일부터)
        moved = dict(bld, check={**bld["check"], "since": "2026-10-06"})
        self.assertFalse(rpc.same_rule(rows[bld["id"]], rpc.candidates([moved], now=NOW)[0]))
        self.assertTrue(rpc.same_rule({**rows[bld["id"]], "since": None}, rpc.candidates([moved], now=NOW)[0]))   # 예전 기록에 since가 없으면 견주지 않음
        # 같은 뜻 낱말 묶음(alts)이 바뀌어도 규칙이 바뀐 것 — 예전 기록에 alts가 없으면 견주지 않음
        tm = {"tier": "B", "watch": "상표 출원", "id": "uspto:50213518", "date": "2026-11-11", "company": "현대자동차", "fact": "x",
              "check": {"who": "현대차", "terms": ["상표", "ESSENTIAL BY HYUNDAI"], "alts": {"상표": ["상표", "출원", "명칭"]}}}
        r_tm = rpc.candidates([tm], now=NOW)[0]
        old_tm = {"id": tm["id"], "queries": rpc.ss.queries(r_tm), "since": r_tm["since"], "alts": {"상표": ["상표", "출원", "브랜드", "명칭"]}}
        self.assertFalse(rpc.same_rule(old_tm, r_tm))
        self.assertTrue(rpc.same_rule({k: v for k, v in old_tm.items() if k != "alts"}, r_tm))
        self.assertEqual(rows[bld["id"]]["alts"], r["alts"] if r.get("alts") else {})

    def test_moved_rule_item_past_the_cap_is_still_rechecked_12_19(self):
        # 12-19 21:00: 항목 64·대조 41 — 72시간 안 B 항목(LS일렉트릭 Utah 외신)의 검색 시작일이 바뀌었는데 처음 보는 항목과 같은 칸이라
        # 날짜 순으로 상한에 밀려 02:59 판정이 그대로 남았다. 남는 '다시 대조' 몫으로 본다
        def item(i, date):
            return {"tier": "B", "watch": "외신", "id": f"gl:{i}", "date": date, "company": "현대차", "fact": "x",
                    "check": {"who": "현대차", "terms": ["공장", "증설"]}}
        fresh = [item(i, "2026-10-27") for i in range(rpc.MAX_ITEMS + 3)]   # 처음 보는 항목이 상한보다 많다
        moved = item(900, "2026-10-26")
        r = rpc.candidates([moved], now=NOW)[0]
        prev = {"items": [{"id": "gl:900", "queries": rpc.ss.queries(r), "since": "2026-10-01", "verdict": "관련 보도 있음",
                           "checkedAt": "2026-10-27T02:59:00+09:00"}]}
        stamp = NOW.isoformat(timespec="seconds")
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run(fresh + [moved], now=NOW, previous=prev, get=channels({}), sleep=lambda s: None)
        rows = {x["id"]: x for x in doc["items"]}
        self.assertEqual(rows["gl:900"]["checkedAt"], stamp)
        self.assertEqual(rows["gl:900"]["since"], r["since"])
        self.assertEqual(doc["movedPastCap"], 1)
        self.assertEqual(doc["screened"], rpc.MAX_ITEMS + 1)
        self.assertNotIn("recheck", rows["gl:900"])                    # 72시간 지난 '다시 대조' 표시와 다르다(화면 문구가 다름)
        # 규칙이 같으면 상한 밖에서 따로 보지 않는다
        same = {"items": [{**prev["items"][0], "since": r["since"]}]}
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc2 = rpc.run(fresh + [moved], now=NOW, previous=same, get=channels({}), sleep=lambda s: None)
        self.assertEqual(doc2["movedPastCap"], 0)
        self.assertEqual({x["id"]: x for x in doc2["items"]}["gl:900"]["checkedAt"], "2026-10-27T02:59:00+09:00")
        # 72시간 지난 항목의 다시 대조가 몫을 다 쓰면 상한 밖은 기다린다
        olds = [{"tier": "B", "watch": "무역구제", "id": f"fr:{i}", "date": "2026-10-20", "company": "현대제철", "fact": "x",
                 "check": {"who": "현대제철", "terms": ["관세", "판정"]}} for i in range(rpc.RECHECK_MAX)]
        full = {"items": prev["items"] + [{"id": f"fr:{i}", "queries": ["옛 질의"]} for i in range(rpc.RECHECK_MAX)]}
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc3 = rpc.run(fresh + [moved], now=NOW, previous=full, older=olds, get=channels({}), sleep=lambda s: None)
        self.assertEqual((doc3["rechecked"], doc3["movedPastCap"]), (rpc.RECHECK_MAX, 0))

    def test_judge_version_rechecks_older_unreported_once_11_30(self):
        # 11-30: 묶음 기사 규칙(scoop_screen.roundup_title)을 넣었지만 일본 수산화칼륨 항목(11-27, 미보도 후보)은 72시간을 지나 다시 안 봤다
        koh = {"tier": "B", "watch": "일본 무역구제 공고", "id": "jptr:ka20261127-3", "date": "2026-10-23", "company": "수산화칼륨", "fact": "일본 수산화칼륨 일몰 연장",
               "check": {"who": "수산화칼륨", "terms": ["일본", "반덤핑"]}}
        r = rpc.candidates([koh], now=NOW)[0]
        base = {"id": koh["id"], "queries": rpc.ss.queries(r), "since": r["since"]}
        self.assertEqual(len(rpc.rechecks([koh], set(), {"items": [dict(base, verdict="미보도 후보")]}, now=NOW)), 1)          # 판 표시 없음 → 한 번
        self.assertEqual(rpc.rechecks([koh], set(), {"items": [dict(base, verdict="미보도 후보", judge=rpc.ss.JUDGE_VERSION)]}, now=NOW), [])
        self.assertEqual(rpc.rechecks([koh], set(), {"items": [dict(base, verdict="관련 보도 있음")]}, now=NOW), [])        # 보도 있음은 그대로
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run([], now=NOW, previous={"items": [dict(base, verdict="미보도 후보", checkedAt="2026-10-25T00:29:00+09:00")]}, older=[koh],
                          get=channels({}), sleep=lambda s: None)
        self.assertEqual(doc["items"][0]["judge"], rpc.ss.JUDGE_VERSION)
        self.assertEqual(rpc.rechecks([koh], set(), doc, now=NOW), [])                                                   # 다시 본 뒤에는 그만

    def test_recheck_limit(self):
        olds = [{"tier": "B", "watch": "무역구제", "id": f"fr:{i}", "date": "2026-10-20", "company": "현대제철", "fact": "x",
                 "check": {"who": "현대제철", "terms": ["관세", "판정"]}} for i in range(12)]
        prev = {"items": [{"id": f"fr:{i}", "queries": ["옛 질의"]} for i in range(12)]}
        self.assertEqual(len(rpc.rechecks(olds, set(), prev, now=NOW)), rpc.RECHECK_MAX)

    def test_missing_naver_is_unconfirmed_not_unreported(self):
        doc = go(channels({}), naver=False)
        self.assertTrue(all(r["verdict"] == "미확인" for r in doc["items"]))
        self.assertEqual(doc["counts"]["미보도 후보"], 0)


def art(title, day, text=""):
    return dict(article(title, day), description=text)


class HeadlineRule(unittest.TestCase):
    """Production 10-28: body-only mentions pushed unreported items down as '관련 보도 있음'."""

    def one(self, item, arts):
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            return rpc.run([item], now=NOW, get=channels({"": arts}), sleep=lambda s: None)["items"][0]

    def test_company_only_in_someone_elses_story_is_weak(self):
        item = {"tier": "A", "watch": "미국 소송·ITC", "id": "cl:75015895", "date": "2026-10-23", "company": "현대제철",
                "check": {"who": "현대제철", "terms": ["국제무역법원", "소송"], "alts": SUIT}}
        r = self.one(item, [art("[단독] 포스코, 미국 상계관세 소송서 패소", "2026-10-28",
                                "포스코가 미국 국제무역법원 소송에서 졌다. 현대제철도 같은 법원에 소송을 냈다.")])
        self.assertEqual(r["verdict"], "미보도 후보")
        self.assertTrue(r["evidence"][0]["why"].startswith("본문에만"))

    def test_labor_result_story_uses_short_name_and_bargaining_words_12_06(self):
        # 12-06 운영: 중노위 2차 조정(12-03) 다음 날 「[단독] SK이노, 연말 격려금 200% 쏜다…정유사 중 첫 임금교섭 타결」 — "SK이노베이션 조정 결과"로는 미보도 후보
        alts = {"노사 교섭": ["노조", "노사", "임금교섭", "임단협", "단체교섭", "임금협상", "임협"],
                "조정 결과": ["조정 중지", "조정중지", "조정 성립", "쟁의권", "파업", "타결", "잠정합의"]}
        item = {"tier": "B", "watch": "노동위 회의(조정·심판)", "id": "labor:00:2026조정138:2026-12-03:result", "date": "2026-10-28T09:00:00+09:00",
                "company": "SK이노베이션", "check": {"who": "SK이노베이션", "terms": ["노사 교섭", "조정 결과"], "alts": alts, "after": "2026-10-27"}}
        story = art("[단독] SK이노, 연말 격려금 200% 쏜다…정유사 중 첫 임금교섭 타결", "2026-10-28",
                    "SK이노베이션 노사가 2026년 임금교섭을 마무리했다.")
        r = self.one(item, [story])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertEqual(r["queries"][0], "SK이노베이션 노사 교섭")
        # 줄임 이름만 있고 본문에 정식 이름이 없으면(다른 'SK이노…'일 수 있음) 제목 근거로 치지 않는다
        r2 = self.one(item, [art("SK이노, 임금교섭 타결", "2026-10-28", "정유사 노사가 교섭을 마무리했다.")])
        self.assertEqual(r2["verdict"], "미보도 후보")

    def test_generic_words_do_not_mark_a_price_change_covered(self):
        item = {"tier": "A", "watch": "해외 공식 페이지", "id": "p1", "date": "2026-10-28T06:31:10+09:00", "company": "현대차",
                "check": {"who": "현대차", "terms": ["가격", "미국"], "alts": {"가격": ["가격", "판매가", "MSRP"], "미국": ["미국", "美"]}}}
        r = self.one(item, [art('"아우디도 美 공장 짓는다"…현대차·도요타 이어 현지화 속도', "2026-10-26")])
        self.assertEqual(r["verdict"], "미보도 후보")
        r = self.one(item, [art("현대차, 美 판매가 동결…투싼 2만7600달러", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")

    def test_headline_with_company_and_event_word_is_covered(self):
        item = {"tier": "A", "watch": "미국 소송·ITC", "id": "op:1", "date": "2026-10-27", "company": "포스코",
                "check": {"who": "포스코", "terms": ["국제무역법원", "판결", "상계관세"],
                          "alts": {**SUIT, "판결": ["판결", "패소", "승소"], "상계관세": ["상계관세"]}}}
        r = self.one(item, [art("[단독] 포스코, 미국 상계관세 소송서 패소", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertTrue(r["evidence"][0]["why"].startswith("제목에 회사·낱말"))

    def test_place_and_company_alone_do_not_mark_a_local_notice_covered(self):
        # 운영 10-31: 울주군 '건설공사 안전점검 수행기관 지정[온산 고려아연(주), #2ASU…]' ↔ 고려아연 사회공헌 기사
        new = {"신설": ["신설", "준공", "가동", "건설", "착공", "신축", "증설", "새 공장"], "공장": ["공장", "사업장", "생산기지"]}
        item = {"tier": "A", "watch": "지자체 고시·공고", "id": "local:울주군:68156", "date": "2026-10-27", "company": "고려아연",
                "check": {"who": "고려아연", "terms": ["울주", "신설", "공장"], "alts": new, "places": ["울주"]}}
        csr = art("고려아연 온산제련소 지원 울주군 취약계층 집수리 사업 '호응'", "2026-10-27")
        r = self.one(item, [csr])
        self.assertEqual(r["verdict"], "미보도 후보")
        r = self.one(item, [csr, art("고려아연, 울주 온산제련소에 산소공장 증설 착수", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertIn("신설", r["evidence"][0]["why"])
        # 지명 표시가 없던 예전 낱말이면(지명이 사건 낱말로 쳐짐) 같은 기사로 '관련 보도 있음'이 됐다
        old = dict(item, check={k: v for k, v in item["check"].items() if k != "places"})
        self.assertEqual(self.one(old, [csr])["verdict"], "관련 보도 있음")

    def test_earlier_story_is_context_not_coverage(self):
        # 10-31 운영: 울주 '#2ASU O2 COMPRESSOR ROOM 토건공사' 안전점검 공고(10-30) — 창(10-27~)에는 기사가 없지만
        # 산소공장 증설 자체는 10-20 전자신문이 보도. 판정은 미보도 후보 그대로, 앞선 기사는 맥락으로만.
        o2 = {"산소공장": ["산소공장", "산소 공장", "산소플랜트", "ASU", "공기분리"], "공장": ["공장", "사업장", "생산기지"]}
        item = {"tier": "A", "watch": "지자체 고시·공고", "id": "local:울주군:68156", "date": "2026-10-27", "company": "고려아연",
                "check": {"who": "고려아연", "terms": ["울주", "산소공장", "공장"], "alts": o2, "places": ["울주"]}}
        old = art("고려아연, 산소공장 증설 발주 87% 완료…내년 상업운전 시동", "2026-10-20")
        csr = art("고려아연 온산제련소, 울산공업축제 응원 메시지로 5000만원 기부", "2026-10-15")
        ancient = art("고려아연, 산소공장 신설 검토", "2026-01-05")  # 120일보다 앞섬
        r = self.one(item, [old, csr, ancient])
        self.assertEqual(r["verdict"], "미보도 후보")
        before = [e for e in r["evidence"] if e.get("before")]
        self.assertEqual([e["date"] for e in before], ["2026-10-20"])
        self.assertIn("판정에 안 셈", before[0]["why"])
        # 창 안에 기사가 있으면 판정대로(관련 보도 있음), 앞선 기사는 붙이지 않는다
        r = self.one(item, [old, art("고려아연, 온산 산소공장 토건공사 착수", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertFalse(any(e.get("before") for e in r["evidence"]))

    def test_stack_item_needs_the_site_city(self):
        # 운영 10-31 09:18: 포스코 광양제철소 배출구 멈춤(B)이 '포스코 포항제철소 … 설비 장애 감소' 기사로 '관련 보도 있음'
        item = {"tier": "B", "watch": "굴뚝 측정(공장 가동 신호)", "id": "stk:stop:포스코:광양", "date": "2026-10-27T09:17:00+09:00", "company": "포스코",
                "check": {"who": "포스코", "terms": ["광양", "가동 중단", "정비"], "alts": {}, "places": ["광양"], "must": ["광양"]}}
        pohang = art("포스코 포항제철소, 현장 혁신으로 설비 장애 감소·안전 강화", "2026-10-27", "설비 가동 중단을 줄이고 정비 체계를 바꿨다.")
        r = self.one(item, [pohang])
        self.assertEqual(r["verdict"], "미보도 후보")
        self.assertIn("있으나 광양 없음", r["evidence"][0]["why"])
        r = self.one(item, [pohang, art("포스코 광양제철소 3고로 정비 들어가", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertEqual(rpc.candidates([item], now=NOW)[0]["must"], ["광양"])

    def test_workforce_increase_is_not_matched_by_common_words(self):
        # 운영 10-31 09:18: 기아 가입자 증가(채용 낱말에 고용·인력이 들어 있었음)가 공장 재편 기사로 '관련 보도 있음'
        hire = ["채용", "증원", "충원", "신입", "공채", "인력 확대", "인원 확대", "인력 증가", "인원 증가"]
        item = {"tier": "B", "watch": "사업장 인력(국민연금)", "id": "wf:delta:기아", "date": "2026-10-27", "company": "기아",
                "check": {"who": "기아", "terms": ["채용"], "alts": {"채용": hire}}}
        r = self.one(item, [art("'효율·고용' 절충…현대차·기아 공장 재편안 나왔다", "2026-10-27")])
        self.assertEqual(r["verdict"], "미보도 후보")
        r = self.one(item, [art("기아, 하반기 생산직 신입 500명 채용", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")

    def test_construction_site_needs_a_building_word_in_the_headline_12_23(self):
        # 운영 12-23: 국민연금 공사 현장(남양연구소 인증시험동 신축)이 「현대차 새만금 투자 본격화… AI 데이터센터 10조 투자」로
        # '관련 보도 있음' — 사건 낱말이 '공사'·'착공' 둘이라 본문에 둘 다 있으면 제목 낱말 없이 맞았다. 이제 한 묶음(digest.mjs workforceHint)
        build = ["착공", "신축", "증축", "개축", "기공식", "공사 착수", "공사에 들어", "공사 현장", "건설 현장", "공사 시작"]
        item = {"tier": "B", "watch": "사업장 인력(국민연금)", "id": "wf:proj:현대차:x", "date": "2026-10-27", "company": "현대차",
                "check": {"who": "현대차", "terms": ["착공"], "alts": {"착공": build}}}
        r = self.one(item, [art("현대차 새만금 투자 본격화… AI 데이터센터 10조 투자", "2026-10-27",
                                "데이터센터는 내년 착공해 1단계 공사를 마친다.")])
        self.assertEqual(r["verdict"], "미보도 후보")
        r = self.one(item, [art("현대차, 남양연구소 인증시험동 신축 착수", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        # 12-23 22:00: 제목에 회사·착공이 있어도 다른 현장(새만금) — 현장 지명(화성·남양)이 필수 낱말
        site = dict(item, check=dict(item["check"], must=["화성", "남양"]))
        r = self.one(site, [art("현대차 새만금 10조 투자 본격화… AI데이터센터 내년 3월 착공", "2026-10-27")])
        self.assertEqual(r["verdict"], "미보도 후보")
        r = self.one(site, [art("현대차, 남양연구소 인증시험동 신축 착수", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")

    def test_bill_story_must_name_the_sponsor(self):
        # 운영 10-31: 박덕흠 전기사업법 개정안이 박성훈 개정안 기사로 '관련 보도 있음'
        item = {"tier": "B", "watch": "국회 법안", "id": "bills:발의|전기사업법|2026-10-27", "date": "2026-10-27", "company": "전력·에너지",
                "check": {"who": "전기사업법", "terms": ["개정안", "박덕흠"], "alts": {"개정안": ["개정안", "발의", "법안"]}, "must": ["박덕흠"]}}
        other = art("히트펌프 전용 전기요금 도입 길 열리나…박성훈 의원, 전기사업법 개정안 발의", "2026-10-27", "박성훈 의원이 전기사업법 일부개정법률안을 대표발의했다.")
        r = self.one(item, [other])
        self.assertEqual(r["verdict"], "미보도 후보")
        self.assertIn("박덕흠 없음", r["evidence"][0]["why"])
        mine = art("박덕흠 의원, 전기사업법 개정안 대표발의", "2026-10-28", "박덕흠 의원이 전기사업법 일부개정법률안을 대표발의했다.")
        self.assertEqual(self.one(item, [other, mine])["verdict"], "관련 보도 있음")

    def test_insa_is_not_inside_12_23(self):
        # 12-23 22:37 운영: 현대차 인도법인 임원 변경 공시('인도'·'인사')가 「[글로벌 자동차 인사이드] 중국차 연 5000만대 전망…」으로 '관련 보도 있음'
        item = {"tier": "B", "watch": "인도 법인 공시", "id": "nse:kmp.zip", "date": "2026-10-27", "company": "현대차(인도 법인)",
                "check": {"who": "현대차", "terms": ["인도", "인사"], "alts": {"인사": ["인사", "선임", "사임", "교체", "임명"]},
                          "places": ["인도"], "must": ["인도"]}}
        column = art("[글로벌 자동차 인사이드] 중국차 연 5000만대 전망…현대차·기아 해외 공략", "2026-10-27", "현대차는 인도 시장에서 판매를 늘렸다.")
        self.assertEqual(self.one(item, [column])["verdict"], "미보도 후보")
        hit = art("현대차 인도법인, 최고재무책임자 교체", "2026-10-28", "현대차 인도법인이 임원 인사를 공시했다.")
        self.assertEqual(self.one(item, [column, hit])["verdict"], "관련 보도 있음")
        self.assertEqual(rpc.ss.event_text("자동차 인사이드 · 인사이트 · 임원 인사"), "자동차 · · · · 임원 인사")

    def test_kepco_tender_story_is_matched_by_hanjeon_and_the_product(self):
        item = {"tier": "B", "watch": "공정위·한전·원자재", "id": "kepco:COM01:G012606058", "date": "2026-10-27", "company": "한국전력공사",
                "check": {"who": "한전", "terms": ["765kV", "변압기", "발주"], "alts": {"발주": ["발주", "입찰", "낙찰", "구매"]}, "places": ["765kV"]}}
        self.assertEqual(self.one(item, [art("한전, 원전 공급망 점검…경주 SMR 포럼", "2026-10-27")])["verdict"], "미보도 후보")
        self.assertEqual(self.one(item, [art("한국전력, 765㎸ 신안성 변압기 발주…효성·HD현대 경쟁", "2026-10-28")])["verdict"], "관련 보도 있음")

    def test_items_with_only_common_words_are_not_checked_12_06(self):
        # 12-06 운영: 외신 「현대차, 울산 전기차 공장 준공」의 대조 낱말이 '공장' 하나 — 제목 판정에 쓸 낱말이 없어 국내 기사 수백 건에도 '미보도 후보'
        only = {"tier": "B", "watch": "출입처 외신", "id": "gl:only", "date": "2026-10-27", "company": "현대차",
                "check": {"who": "현대차", "terms": ["공장"], "alts": {"공장": ["공장", "사업장", "생산기지"]}}}
        place = {"tier": "B", "watch": "출입처 외신", "id": "gl:cz", "date": "2026-10-27", "company": "현대차",
                 "check": {"who": "현대차", "terms": ["공장", "체코"], "places": ["체코"], "must": ["체코"], "alts": {}}}
        opened = {"tier": "B", "watch": "출입처 외신", "id": "gl:open", "date": "2026-10-27", "company": "현대차",
                  "check": {"who": "현대차", "terms": ["공장", "신설"], "alts": {"신설": ["신설", "준공", "가동"], "공장": ["공장"]}}}
        self.assertEqual([c["id"] for c in rpc.candidates([only, place, opened], now=NOW)], ["gl:open"])
        self.assertEqual(rpc.event_words(place["check"]), [])
        stale = {"schema": rpc.SCHEMA, "items": [{"id": "gl:only", "verdict": "미보도 후보", "checkedAt": NOW.isoformat(), "queries": ["현대차 공장"],
                                                  "channels": {}, "evidence": []}]}
        with patch.dict(os.environ, {"NAVER_CLIENT_ID": "i", "NAVER_CLIENT_SECRET": "k"}):
            doc = rpc.run([only, opened], now=NOW, previous=stale, get=channels({"현대차 공장": [article("현대차, 30년 만에 국내 신공장 '울산EV공장' 준공", "2026-10-27")]}),
                          sleep=lambda s: None)
        by = {r["id"]: r for r in doc["items"]}
        self.assertNotIn("gl:only", by)                          # 예전 거짓 '미보도 후보'도 버린다
        self.assertEqual(by["gl:open"]["verdict"], "관련 보도 있음")  # 준공 → '신설'로 제목 판정
        self.assertEqual(doc["noEventWord"], 1)
        bill = {"tier": "B", "watch": "국회 법안", "id": "bills:x", "date": "2026-10-27", "company": "통상·산업",
                "check": {"who": "대외무역법", "terms": ["미국"], "alts": {}}}
        self.assertEqual([c["id"] for c in rpc.candidates([bill], now=NOW)], ["bills:x"])   # 법안은 본문의 법 이름으로 맞춘다(느슨한 감시)

    def test_places_join_the_generic_words_per_item(self):
        rows = rpc.candidates([{"tier": "B", "watch": "해외 발주처 낙찰", "id": "bhopen:1:LS전선", "date": "2026-10-30", "company": "LS전선",
                                "check": {"who": "LS전선", "terms": ["바레인", "입찰"], "alts": {}, "places": ["바레인", "공장"]}}], now=NOW)
        self.assertEqual(rows[0]["generic"], ["미국", "공장", "계약", "바레인"])
        self.assertEqual(rpc.candidates(ITEMS[:1], now=NOW)[0]["generic"], rpc.GENERIC)

    def test_bills_match_the_law_name_in_the_text(self):
        item = ITEMS[2] | {"check": {"who": "노동조합 및 노동관계조정법", "terms": ["개정안", "이종배"], "alts": {"개정안": ["개정안", "발의"]}}}
        r = self.one(item, [art("노동조합 불법행위 규율 신설…국힘 이종배 의원, 관련법 개정안 발의", "2026-10-27",
                                "이종배 의원이 노동조합 및 노동관계조정법 일부개정법률안을 대표발의했다.")])
        self.assertEqual(r["verdict"], "관련 보도 있음")

    def test_bills_are_searched_and_matched_by_the_short_name(self):
        # 10-31 운영: '산업기술의 유출방지 및 보호에 관한 법률 개정안 백혜련'으로 찾아 미보도 후보 — 기사는 '산업기술보호법'
        formal = "산업기술의 유출방지 및 보호에 관한 법률"
        item = ITEMS[2] | {"id": "bills:발의|산업기술|2026-10-27", "date": "2026-10-27",
                           "check": {"who": "산업기술보호법", "terms": ["개정안", "백혜련"], "alts": {"개정안": ["개정안", "발의", "법안"]},
                                     "must": ["백혜련"], "names": ["산업기술보호법", formal]}}
        self.assertEqual(rpc.candidates([item], now=NOW)[0]["names"], ["산업기술보호법", formal])
        r = self.one(item, [art("기술유출 처벌 강화…백혜련, 산업기술보호법 개정안 대표발의", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertEqual(r["queries"], ["산업기술보호법 개정안", f"{formal} 개정안", "산업기술보호법 개정안 백혜련"])
        # 다른 법 기사(이름이 없음)는 근거가 아니다
        r = self.one(item, [art("백혜련, 국가첨단전략산업법 개정안 대표발의", "2026-10-28")])
        self.assertEqual(r["verdict"], "미보도 후보")
    def test_jp_product_any_name_in_the_headline_11_27(self):
        # 11-27 일본 재무성 확정 관세 「용융아연도금강판」: 기사 제목은 '아연도금강판'·'도금강판', 나라는 '韓'으로 쓴다
        item = {"tier": "A", "watch": "일본 무역구제 공고", "id": "jptr:ka20261127-1", "date": "2026-10-27", "company": "한국산",
                "check": {"who": "용융아연도금강판", "terms": ["일본", "반덤핑"], "alts": {"한국": ["한국", "韓"]}, "must": ["한국"],
                          "names": ["용융아연도금강판", "도금강판", "아연도금"]}}
        r = self.one(item, [art("日, 韓 아연도금강판에 반덤핑 관세 5년 부과 확정", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertEqual(r["queries"][:2], ["용융아연도금강판 일본", "아연도금 일본"])
        r = self.one(item, [art("日, 中 아연도금강판에 반덤핑 관세 부과", "2026-10-28")])      # 한국 없음 — 약한 근거
        self.assertEqual(r["verdict"], "미보도 후보")
        r = self.one(item, [art("日, 韓 열연강판 반덤핑 조사", "2026-10-28")])                # 품목 이름 없음
        self.assertEqual(r["verdict"], "미보도 후보")

    def test_cit_plaintiff_written_by_its_korean_name_12_07(self):
        # 12-07: 「Hyundai Steel Pipe Co., Ltd. v. United States」(출입처 현대제철) — 기사는 원고를 '현대스틸파이프'로 쓴다
        pipe = {"강관": ["강관", "파이프", "유정관", "송유관"]}
        item = {"tier": "A", "watch": "미국 소송·ITC", "id": "cl:75320567", "date": "2026-10-27", "company": "현대제철",
                "check": {"who": "현대제철", "terms": ["국제무역법원", "소송"], "alts": {**SUIT, **pipe}, "must": ["강관"],
                          "aka": ["현대스틸파이프"]}}
        self.assertEqual(rpc.candidates([item], now=NOW)[0]["aka"], ["현대스틸파이프"])
        r = self.one(item, [art("현대스틸파이프, 美 강관 반덤핑 판정 불복…국제무역법원 제소", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertIn("현대스틸파이프 국제무역법원", r["queries"])
        self.assertEqual(r["queries"][-1], "현대제철 강관 국제무역법원")    # 빙·구글이 쓰는 마지막 질의는 필수 낱말 질의 그대로
        # 다른 이름(aka)이 없던 예전 힌트면 같은 기사가 근거가 못 됐다
        old = dict(item, check={k: v for k, v in item["check"].items() if k != "aka"})
        self.assertEqual(self.one(old, [art("현대스틸파이프, 美 강관 반덤핑 판정 불복…국제무역법원 제소", "2026-10-28")])["verdict"], "미보도 후보")

    def test_partner_filing_matched_by_project_and_press_name_12_19(self):
        # 12-19 운영: 앤슨 「Second Tranche Payment from POSCO」(12-14) ↔ 12-16 「[단독] 포스코, 美 유타 리튬 실증에 2차분 300만 호주달러 지급」
        # — 기사 제목엔 공시 회사(앤슨)도 '포스코홀딩스'도 없다. digest가 사업 이름(유타 리튬)과 기사 표기(포스코)를 붙인다
        item = {"tier": "A", "watch": "해외 파트너 공시", "id": "asx:ASN:p", "date": "2026-10-27", "company": "포스코홀딩스",
                "check": {"who": "포스코홀딩스", "terms": ["앤슨", "계약"], "must": ["앤슨"], "aka": ["포스코"],
                          "alts": {"앤슨": ["앤슨", "유타 리튬", "유타주 리튬"]}}}
        story = art("[단독] 포스코, 美 유타 리튬 실증에 2차분 300만 호주달러 지급", "2026-10-28")
        r = self.one(item, [story])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        self.assertIn("포스코 앤슨", r["queries"])
        old = dict(item, check={k: v for k, v in item["check"].items() if k not in ("aka", "alts")})
        self.assertEqual(self.one(old, [story])["verdict"], "미보도 후보")

    def test_definitive_duty_rule_is_not_the_provisional_extension_story_12_07(self):
        # 12-07 관보 「중국산 아연 및 아연합금 표면처리 냉간압연 제품에 대한 덤핑방지관세 부과에 관한 규칙」 제정안(확정 관세) 입법예고 ↔
        # 12-04 「재경부, 중국산 아연도금강판 잠정덤핑관세 부과 3개월 연장」(잠정 관세 연장 — 다른 단계)
        names = ["아연도금냉연", "아연도금 냉연", "아연 표면처리", "아연도금강판"]
        item = {"tier": "B", "watch": "공장등록·관보", "id": "gz:I1", "date": "2026-10-27", "company": "공통·철강·비철",
                "check": {"who": "아연도금냉연", "terms": ["반덤핑", "관세"], "alts": {"반덤핑": ["반덤핑", "덤핑"]}, "names": names,
                          "unlike": {"잠정": ["확정", "5년", "최종", "본관세"]}}}
        cand = rpc.candidates([item], now=NOW)[0]
        self.assertEqual(cand["unlike"], {"잠정": ["확정", "5년", "최종", "본관세"]})
        r = self.one(item, [art("재경부, 중국산 아연도금강판 잠정덤핑관세 부과 3개월 연장", "2026-10-28")])
        self.assertEqual(r["verdict"], "미보도 후보")
        self.assertIn("'잠정' — 같은 품목의 다른 단계", r["evidence"][0]["why"])
        r = self.one(item, [art("중국산 아연도금강판에 5년간 반덤핑 관세…잠정 관세 대체", "2026-10-28")])   # 예외 낱말(5년)이 같이 있으면 같은 건일 수 있음
        self.assertEqual(r["verdict"], "관련 보도 있음")
        old = dict(item, check={k: v for k, v in item["check"].items() if k != "unlike"})
        self.assertEqual(self.one(old, [art("재경부, 중국산 아연도금강판 잠정덤핑관세 부과 3개월 연장", "2026-10-28")])["verdict"], "관련 보도 있음")
        # 다른 단계 낱말은 판정 규칙 — 예전 기록(낱말 없음)과 다르면 다시 대조
        self.assertFalse(rpc.same_rule({"queries": rpc.ss.queries(cand), "must": [], "alts": cand["alts"]}, cand))
        self.assertTrue(rpc.same_rule({"queries": rpc.ss.queries(cand), "must": [], "alts": cand["alts"], "unlike": cand["unlike"]}, cand))

    def test_us_cvd_notice_is_not_the_domestic_dumping_story_12_12(self):
        # 12-12 운영: 미국 열연 상계관세 2024년분 예비(포스코 1.10%·현대제철 0.66%) ↔ 국내 무역위 열연 반덤핑 기사
        item = {"tier": "B", "watch": "무역구제", "id": "fr:2026-25275", "date": "2026-10-27", "company": "포스코",
                "check": {"who": "포스코", "terms": ["관세", "판정"], "alts": {"관세": ["관세", "반덤핑", "상계관세"]},
                          "must": ["열연", "열연강판"], "either": ["열연", "열연강판"],
                          "unlike": {"덤핑": ["美", "미국", "상무부", "상계", "보조금"]}}}
        r = self.one(item, [art("파는 포스코 사는 동국씨엠....열연강판 반덤핑 셈법 갈렸다", "2026-10-28")])
        self.assertEqual(r["verdict"], "미보도 후보")
        self.assertIn("'덤핑' — 같은 품목의 다른 단계", r["evidence"][0]["why"])
        r = self.one(item, [art("美, 포스코 열연 상계관세 1.10%로 낮춰…예비판정", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        old = dict(item, check={k: v for k, v in item["check"].items() if k != "unlike"})   # 예전 힌트(낱말 없음)는 같은 기사로 '관련 보도 있음'
        self.assertEqual(self.one(old, [art("파는 포스코 사는 동국씨엠....열연강판 반덤핑 셈법 갈렸다", "2026-10-28")])["verdict"], "관련 보도 있음")

    def test_us_notice_is_not_covered_by_another_countrys_case_12_19(self):
        # 12-16 운영: 미국 송유관 반덤핑 연례재심 최종(23:00 수집)이 「캐나다, 휴스틸·현대스틸파이프 '반덤핑 칼날'…」로 '관련 보도 있음'이 돼
        # 23:43 즉시 알림에서 빠졌고, 경쟁지가 23:34 [단독]을 냈다 — 다른 나라 이름만 있는 제목은 약한 근거로 둔다(미국 표시가 같이 있으면 그대로)
        us = ["美", "미국", "상무부", "ITC", "국제무역위"]
        item = {"tier": "A", "watch": "무역구제", "id": "fr:2026-25716", "date": "2026-10-27", "company": "현대제철",
                "check": {"who": "현대제철", "terms": ["관세", "보조금"], "alts": {"관세": ["관세", "반덤핑", "상계관세"]},
                          "aka": ["현대스틸파이프"], "unlike": {"캐나다": us, "加": us, "중국": us}}}
        r = self.one(item, [art("캐나다, 휴스틸·현대스틸파이프 '반덤핑 칼날'…14일 새 지표 적용", "2026-10-27")])
        self.assertEqual(r["verdict"], "미보도 후보")
        self.assertIn("'캐나다' — 같은 품목의 다른 단계", r["evidence"][0]["why"])
        r = self.one(item, [art("[단독] 美, 한국산 송유관 반덤핑 관세 0%→2.35%…현대스틸파이프·휴스틸", "2026-10-27")])
        self.assertEqual(r["verdict"], "관련 보도 있음")
        r = self.one(item, [art("美 상무부, 中·韓 송유관 반덤핑 관세…현대스틸파이프 2.35%", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")   # 중국이 같이 나와도 미국 표시가 있으면 같은 건일 수 있다

    def test_partner_filing_story_must_name_the_partner(self):
        # 10-31 운영: '한화솔루션 퍼스트솔라 특허'가 「한화솔루션, ESS·태양전지 특허 폭증」으로 '관련 보도 있음'
        item = {"tier": "B", "watch": "해외 파트너 공시", "id": "edgar:fslr", "date": "2026-10-27", "company": "한화솔루션",
                "check": {"who": "한화솔루션", "terms": ["퍼스트솔라", "특허"], "alts": {"특허": ["특허", "특허심판원", "PTAB", "무효"]},
                          "must": ["퍼스트솔라"]}}
        r = self.one(item, [art("한화솔루션, ESS·태양전지 특허 폭증…'통합 에너지 솔루션' 속도 낸다", "2026-10-27")])
        self.assertEqual(r["verdict"], "미보도 후보")
        self.assertIn("있으나 퍼스트솔라 없음", r["evidence"][0]["why"])
        r = self.one(item, [art("퍼스트솔라, 한화큐셀 등 TOPCon 특허침해 ITC 제소", "2026-10-28")])
        self.assertEqual(r["verdict"], "관련 보도 있음")

class Fetch(unittest.TestCase):
    def test_items_endpoint_uses_bearer_and_fails_loudly(self):
        seen = {}

        def ok(url, params=None, headers=None, timeout=None):
            seen.update(url=url, params=params, auth=headers["Authorization"])
            return R(200, {"generatedAt": "x", "hours": 72, "items": ITEMS})
        self.assertEqual(len(rpc.fetch_items("t" * 20, get=ok)), 5)
        self.assertEqual((seen["url"], seen["params"], seen["auth"]),
                         ("https://seoul-reporting-radar.shhong9173.workers.dev/ingest/radar-items", {"hours": 72}, "Bearer " + "t" * 20))
        with self.assertRaises(RuntimeError):
            rpc.fetch_items("t" * 20, get=lambda *a, **k: R(404))
        with self.assertRaises(RuntimeError):
            rpc.fetch_items("t" * 20, get=lambda *a, **k: R(200, {"items": None}))


if __name__ == "__main__":
    unittest.main()
