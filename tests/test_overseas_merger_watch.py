"""해외 기업결합 심사 공개 목록(12-08): 중국 지방 시장감독국 간이 사건 공시 — 목록 꼴(베이징 title 속성·산시 div), 출입처 이름(중국어·영문),
첫 실행 기준선과 14일 규칙, 공시표(.docx) 거래 개요, 실패는 0건 아님. 총국 무조건 승인 주간 목록(첫 화면 주간 글 → 4칸 표)."""
import datetime as dt
import io
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import overseas_merger_watch as w  # noqa: E402

NOW = dt.datetime(2026, 12, 8, 19, 30, tzinfo=w.KST)


class R:
    def __init__(self, status=200, text="", content=b""):
        self.status_code, self.text, self.content = status, text, content


# 12-08 탐침에서 본 베이징 줄 꼴(사건 이름은 지어낸 것)
BJ = ('<ul class="list">'
      '<li><a href="./202612/t20261204_4967499.html" title="浦项控股株式会社与某钢铁有限公司新设合营企业案" target="_blank"> 浦项控股株式会社与某钢铁…</a><span> 2026-12-04</span></li>'
      '<li><a href="./202612/t20261203_4967001.html" title="甲公司收购乙公司股权案" target="_blank"> 甲公司收购乙公司股权案</a><span> 2026-12-03</span></li>'
      '<li><a href="./202611/t20261110_4960001.html" title="LG化学株式会社收购某材料公司股权案" target="_blank"> LG化学…</a><span> 2026-11-10</span></li>'
      '<li><a href="./202612/t20261202_4966001.html" title="浦项国际株式会社收购某贸易公司股权案" target="_blank"> 浦项国际…</a><span> 2026-12-02</span></li>'
      '</ul><a>下一页</a>')
# 산시 줄 꼴
SN = ('<ul><li class="list-item"> <a class="clearfix" href="./202612/t20261207_3736538.html"> <div class="text f-otw lf"> Hanwha Solutions Corporation与某新能源公司新设合营企业案 </div>'
      ' <div class="time rt"> 2026-12-07 </div> </a> </li>'
      '<li class="list-item"> <a class="clearfix" href="./202612/t20261205_3736000.html"> <div class="text f-otw lf"> 某集团收购某公司股权案 </div> <div class="time rt"> 2026-12-05 </div> </a> </li></ul>')
CASE = '<div class="article"><p>公示表</p><a href="./P020261204123456.docx">经营者集中简易案件公示表.docx</a></div>'


def docx(text):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:body>" + "".join(f"<w:p><w:r><w:t>{ln}</w:t></w:r></w:p>" for ln in text.split("\n")) + "</w:body></w:document>")
    return b.getvalue()


DOCX = docx("经营者集中简易案件公示表\n案件名称\n浦项控股株式会社与某钢铁有限公司新设合营企业案\n交易概况（限200字内）\n浦项控股株式会社（“浦项控股”）与某钢铁有限公司签署协议，拟在江苏省设立合营企业，双方各持股50%。\n参与集中的经营者简介\n1.浦项控股")


# 12-08 탐침 4차에서 본 총국 반독점 2국 첫 화면 줄 꼴·주간 글 표(4칸) — 사건·회사 이름은 지어낸 것
A1, A2, A3 = "851f2a2743af4ae0b9f48da1a9c33502", "1111aaaa2222bbbb3333cccc4444dddd", "9999eeee8888ffff7777aaaa6666bbbb"


def front(*ids):
    weeks = {A1: "2026年11月23日—11月29日", A2: "2026年10月26日—11月01日", A3: "2026年11月30日—12月06日"}
    return "<ul>" + "".join(f'<li class="contentLeft0102"> <a href="/fldes/ajgs/wtjjz/art/2026/art_{i}.html" title="{weeks[i]} 无条件批准经营者集中案件列表" target="_blank">'
                            f'{weeks[i]} 无条件批准经营者集中案件列表</a> </li>' for i in ids) + "</ul>"


def table(*rows):
    head = '<tr><td height="96" style="border: 0.5pt solid">序号</td><td>案件名称</td><td>参与集中的经营者</td><td>审结时间</td></tr>'
    return "<table>" + head + "".join(f'<tr><td height="96" style="border: 0.5pt solid">{n}</td><td width="233"><p>{c}</p></td><td width="264">{p}</td><td>{d}</td></tr>'
                                      for n, c, p, d in rows) + "</table>"


WEEK = {A1: table(("1", "甲公司收购乙公司股权案", "甲公司，乙公司", "2026年11月23日"),
                  ("2", "某钢铁公司与某公司新设合营企业案", "浦项控股株式会社，某公司", "2026年11月27日"),
                  ("3", "浦项国际株式会社收购某贸易公司股权案", "浦项国际株式会社，某贸易公司", "2026年11月28日")),
        A2: table(("1", "LG化学株式会社收购某材料公司股权案", "LG化学株式会社，某材料公司", "2026年10月28日")),
        A3: table(("1", "现代汽车株式会社与某集团新设合营企业案", "现代汽车株式会社，某集团", "2026年12月03日"))}


def cci_html(n, title, day):
    """12-08 탐침에서 본 CCI 보도자료 상세 화면 꼴(제목·날짜는 지어낸 것)."""
    return (f'<html><body><h3>Media</h3><div class="paddingTop"> <div class="row"> <div class="rightBody"> <div class="row content"> <h3>{title}</h3>'
            f' <p class="row">{title}</p><table><tr><td>Date</td><td>{day[8:]}/{day[5:7]}/{day[:4]}</td></tr><tr><td>Press Release (0.71 KB)</td></tr></table></div></div></div></div>'
            f'<footer>Last updated 07/12/2026</footer></body></html>')


CCI_TITLES = {705: ("CCI approves acquisition of joint control over Saffron Resources Private Limited by POSCO Holdings Inc. and JSW Steel Limited", "2026-11-05"),
              710: ("CCI approves acquisition of certain shareholding in a trading company by POSCO International Corporation", "2026-11-12"),
              722: ("CCI approves acquisition of the business undertaking of a tooling company by Hyundai Motor India Limited", "2026-12-02")}


class JR(R):
    def __init__(self, status=200, body=None):
        super().__init__(status, "")
        self.body = body or {}

    def json(self):
        return self.body


def gpo(no, pub, rows, span="10/01/2026 through 10/31/2026"):
    """govinfo 공식판 FR 고시 꼴(<pre>, 머리에 [FR Doc No: …]) — 2026-23714(10월 목록) 꼴, 회사·거래는 지어낸 것."""
    text = (f"<html><body><pre>\n[Federal Register Volume 91, Number 223 ({pub})]\n[Notices]\n[FR Doc No: {no}]\n\nFEDERAL TRADE COMMISSION\n\n"
            "Granting of Requests for Early Termination of the Waiting Period Under\nthe Premerger Notification Rules\n\n"
            f"                       Early Terminations Granted\n                   {span}\n\n" + rows +
            "\n\nFOR FURTHER INFORMATION CONTACT: Theresa Kingsberry, Program Support Specialist\n</pre></body></html>")
    return R(text=text, content=text.encode("utf-8"))


OCT = ("10/01/2026\n20270052 G Hanwha Defense & Energy Corp.; Hanwha Systems Co., Ltd.; Hanwha Defense & Energy Corp.\n"
       "10/15/2026\n20262400 G Example Holdings LLC; Korea Zinc Company, Ltd.; Example\n         Holdings LLC\n"
       "20262401 G Steel Partners Fund L.P.; Target Steel Inc.;\n           POSCO Holdings Inc.\n")
FR_DOCS = [{"document_number": "2026-23714", "publication_date": "2026-11-20",
            "title": "Granting of Requests for Early Termination of the Waiting Period Under the Premerger Notification Rules",
            "html_url": "https://www.federalregister.gov/documents/2026/11/20/2026-23714/granting-of-requests-for-early-termination",
            "raw_text_url": "https://www.federalregister.gov/documents/full_text/text/2026/11/20/2026-23714.txt"},
           {"document_number": "2026-23000", "publication_date": "2026-11-12", "title": "Agency Information Collection Activities; Early Termination Requests",
            "html_url": "https://www.federalregister.gov/documents/2026/11/12/2026-23000/x", "raw_text_url": "https://www.federalregister.gov/documents/full_text/text/2026/11/12/2026-23000.txt"}]


def fake(bj=BJ, sn=SN, fail=(), samr=None, cci_last=723, cci_titles=None, cci_status=None, fr_docs=None, fr_texts=None, fr_status=200, pi=None):
    calls = []
    samr = front(A1, A2) if samr is None else samr
    titles = CCI_TITLES if cci_titles is None else cci_titles
    docs = FR_DOCS if fr_docs is None else fr_docs
    texts = {"2026-23714": OCT} if fr_texts is None else fr_texts

    def get(url, params=None, headers=None, timeout=None):
        calls.append(url)
        if any(f in url for f in fail):
            raise type("ConnectionError", (Exception,), {})("x")
        if url == "https://www.federalregister.gov/api/v1/documents.json":
            return JR(fr_status, {"results": docs})
        if url == "https://www.federalregister.gov/api/v1/public-inspection-documents/current.json":
            return JR(200, {"results": pi or []})
        if url.startswith("https://public-inspection.federalregister.gov/"):
            no = url.rsplit("/", 1)[1].split(".")[0]
            body = texts.get(no, "")
            return R(text=body, content=body.encode("utf-8"))
        if url.startswith("https://www.govinfo.gov/content/pkg/FR-"):
            no = url.rsplit("/", 1)[1][:-4]
            d = next((x for x in docs if x["document_number"] == no), None)
            return gpo(no, d["publication_date"], texts[no], *([] if no == "2026-23714" else ["11/01/2026 through 11/30/2026"])) if d and no in texts else R(404)
        if "cci.gov.in" in url:
            n = int(url.split("/details/")[1].split("/")[0])
            if cci_status and n in cci_status:
                return R(cci_status[n])
            if n > cci_last or n == 700:                     # 아직 안 나온 번호·빠진 번호는 HTTP 500(탐침)
                return R(500)
            t, d = titles.get(n, (f"CCI approves acquisition of shareholding in Example {n} Private Limited by Example Fund", "2026-10-01"))
            return R(text=cci_html(n, t, d))
        if url == w.SAMR_FRONT:
            return samr if isinstance(samr, R) else R(text=samr)
        if "/wtjjz/art/" in url:
            return R(text=f"<html><head><meta name='Description' content='x'></head><body>{WEEK[url.split('art_')[-1][:-5]]}</body></html>")
        if url == w.SOURCES[0][3]:
            return bj if isinstance(bj, R) else R(text=bj)
        if url == w.SOURCES[1][3]:
            return sn if isinstance(sn, R) else R(text=sn)
        if url.endswith(".docx"):
            return R(content=DOCX)
        if url.endswith(".html"):
            return R(text=CASE)
        return R(404)
    return get, calls


class Parse(unittest.TestCase):
    def test_list_items_both_layouts(self):
        bj = w.list_items(BJ)
        self.assertEqual([(x["tid"], x["posted"]) for x in bj][:2], [("20261204_4967499", "2026-12-04"), ("20261203_4967001", "2026-12-03")])
        self.assertEqual(bj[0]["title"], "浦项控股株式会社与某钢铁有限公司新设合营企业案")   # title 속성(글자는 잘려 있다)
        sn = w.list_items(SN)
        self.assertEqual((sn[0]["title"], sn[0]["posted"]), ("Hanwha Solutions Corporation与某新能源公司新设合营企业案", "2026-12-07"))

    def test_beat_names(self):
        self.assertEqual([w.beat_of(t) for t in ("浦项控股株式会社与某公司新设合营企业案", "浦项国际株式会社收购某公司股权案", "LG化学株式会社收购某公司股权案",
                                                 "某现代电气有限公司收购某公司股权案", "某科腾科技有限公司收购案", "Kraton Corporation收购某公司股权案",
                                                 "韩泰集团收购某公司案", "韩泰轮胎有限公司收购某公司案", "晓星重工业株式会社收购某公司股权案")],
                         ["포스코", None, "LG화학", None, None, "DL케미칼", None, "한국타이어", "효성중공업(관련)"])

    def test_docx_overview(self):
        self.assertTrue(w.overview(w.docx_text(DOCX)).startswith("浦项控股株式会社（“浦项控股”）与某钢铁有限公司签署协议"))


class Run(unittest.TestCase):
    def test_first_run_recent_beats_new_old_baseline_affiliate_out(self):
        get, calls = fake()
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual([(c["key"], c["status"], c["listed"], c["beat"]) for c in doc["checks"]],
                         [("bj", "ok", 4, 2), ("sn", "ok", 2, 1), ("samr", "ok", 2, 2), ("cci", "ok", 33, 2), ("ftc", "ok", 1, 2)])
        ev = {e["id"]: e for e in doc["events"]}
        # 12-04 포스코(14일 안) A, 12-07 한화솔루션 A — 11-10 LG화학(28일 전)은 기준선, 포스코인터내셔널(계열사)은 뺀다
        # 총국 주간 승인: 11-27 포스코(당사자 칸) A, 10-28 LG화학은 기준선, 포스코인터내셔널은 뺀다
        # 인도 CCI: 첫 실행 690번부터 — 12-02 현대차 인도법인 A, 11-05 포스코(14일 넘음)는 기준선, 포스코인터내셔널은 뺀다
        self.assertEqual(sorted((k, v["company"], v["tier"]) for k, v in ev.items()),
                         [("cnm:bj:20261204_4967499", "포스코", "A"), ("cnm:cci:722", "현대차", "A"), (f"cnm:samr:{A1}:2", "포스코", "A"), ("cnm:sn:20261207_3736538", "한화솔루션", "A")])
        self.assertEqual(ev["cnm:cci:722"]["text"], "인도 경쟁위원회(CCI) 보도자료 2026-12-02 · 「CCI approves acquisition of the business undertaking of a tooling company by Hyundai Motor India Limited」"
                                                     " · 인도 경쟁 당국 승인(거래 완료 아님 — 지분·금액·구조는 보도자료 PDF·회사 확인)")
        cc = doc["checks"][3]
        self.assertEqual((cc["last"], cc["lastDate"], cc["read"]), (723, "2026-10-01", 33))
        self.assertEqual([u for u in calls if "cci.gov.in" in u][0], "https://www.cci.gov.in/combination/press-release/details/690/0")
        self.assertEqual(len([u for u in calls if "cci.gov.in" in u]), 723 - 690 + 1 + w.CCI_MISSES)        # 빠진 700번은 건너뛰고 끝에서 없는 번호 4개
        self.assertTrue({x["id"]: x for x in doc["notices"]}["cnm:cci:705"]["baseline"])
        sm = ev[f"cnm:samr:{A1}:2"]
        self.assertEqual((sm["kind"], sm["date"]), ("중국 기업결합 무조건 승인(총국 주간 목록)", "2026-11-27"))
        self.assertIn("무조건 승인 2026-11-27(주간 목록 「2026年11月23日—11月29日 无条件批准经营者集中案件列表」) · 사건 「某钢铁公司与某公司新设合营企业案」 · 참여 기업 「浦项控股株式会社，某公司」", sm["text"])
        n = {x["id"]: x for x in doc["notices"]}
        self.assertTrue(n["cnm:bj:20261110_4960001"]["baseline"])
        self.assertNotIn("cnm:bj:20261202_4966001", n)
        p = n["cnm:bj:20261204_4967499"]
        self.assertEqual((p["commentUntil"], p["url"], p["attachment"]),
                         ("2026-12-14", "https://scjgj.beijing.gov.cn/ztzl/gpjzyqjc/jyzjzajgs/jyzjzjyajgs/202612/t20261204_4967499.html",
                          "https://scjgj.beijing.gov.cn/ztzl/gpjzyqjc/jyzjzajgs/jyzjzjyajgs/202612/P020261204123456.docx"))
        self.assertIn("거래 개요 「浦项控股株式会社（“浦项控股”）与某钢铁有限公司签署协议", ev["cnm:bj:20261204_4967499"]["text"])
        self.assertIn("의견 마감 2026-12-14", ev["cnm:bj:20261204_4967499"]["text"])
        self.assertFalse(any("t20261110" in u for u in calls))      # 기준선 사건은 화면을 열지 않는다
        # 다음 실행: 같은 목록이면 새 이벤트 없음, 새 출입처 사건만
        bj2 = BJ.replace('<ul class="list">', '<ul class="list"><li><a href="./202612/t20261208_4968000.html" title="锦湖石油化学株式会社收购某公司股权案"> x</a><span> 2026-12-08</span></li>')
        get2, _ = fake(bj=bj2)
        doc2 = w.run(NOW + dt.timedelta(hours=6), doc, get=get2, sleep=lambda s: None)
        new = [e["id"] for e in doc2["events"] if e["detectedAt"] == doc2["generatedAt"]]
        self.assertEqual(new, ["cnm:bj:20261208_4968000"])
        self.assertEqual(doc2["checks"][0]["new"], 1)
        self.assertEqual(doc2["checks"][3]["read"], 0)                                   # CCI 새 번호 없음 — 724부터 없는 번호 4개만 묻는다
        n2 = {x["id"]: x for x in doc2["notices"]}
        self.assertEqual((n2[f"cnm:samr:{A1}:2"]["matchedBy"], n2[f"cnm:samr:{A2}:1"].get("baseline")), ("당사자", True))
        # 새 주간 글만 연다 — 이미 읽은 글은 다시 안 연다
        get3, calls3 = fake(samr=front(A3, A1, A2))
        doc3 = w.run(NOW + dt.timedelta(days=1), doc2, get=get3, sleep=lambda s: None)
        new3 = [e["id"] for e in doc3["events"] if e["detectedAt"] == doc3["generatedAt"]]
        self.assertEqual(new3, [f"cnm:samr:{A3}:1"])
        self.assertEqual([u for u in calls3 if "/wtjjz/art/" in u], [f"{w.SAMR}/fldes/ajgs/wtjjz/art/2026/art_{A3}.html"])
        self.assertEqual(doc3["checks"][2]["new"], 1)

    def test_samr_parse_and_failures(self):
        self.assertEqual([x["week"] for x in w.weekly_links(front(A1, A2))], ["2026年11月23日—11月29日 无条件批准经营者集中案件列表", "2026年10月26日—11月01日 无条件批准经营者集中案件列表"])
        rows = w.weekly_rows(WEEK[A1])
        self.assertEqual([(r["seq"], r["decided"]) for r in rows], [("1", "2026-11-23"), ("2", "2026-11-27"), ("3", "2026-11-28")])
        self.assertEqual(w.cn_date("审结 2026.12.3"), "2026-12-03")
        # 첫 화면 실패는 그 칸만 미확인, 글 하나 못 읽으면 일부 — 못 읽은 글은 다음 실행에 다시
        get, _ = fake(samr=R(status=503))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual((doc["checks"][2]["status"], doc["checks"][2]["error"], doc["status"]), ("failed", "HTTP 503", "partial"))
        get2, _ = fake(fail=(A2,))
        doc2 = w.run(NOW, None, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["checks"][2]["status"], doc2["checks"][2]["read"]), ("partial", 1))
        self.assertIn("주간 글 1개 못 읽음(ConnectionError) — 다음 실행에 다시", doc2["checks"][2]["error"])
        self.assertEqual(doc2["seen"]["samr"], [A1])

    def test_failures_are_not_zero(self):
        get, _ = fake(fail=("snamr.shaanxi", "samr.gov.cn", "cci.gov.in"), bj=R(status=503), fr_status=503)
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual([(c["status"], c.get("error")) for c in doc["checks"]],
                         [("failed", "HTTP 503"), ("failed", "ConnectionError"), ("failed", "ConnectionError"), ("failed", "번호 690 ConnectionError — 다음 실행에 같은 번호부터"),
                          ("failed", "HTTP 503")])
        self.assertEqual(doc["status"], "failed")
        get2, _ = fake(bj="<html>바뀐 화면</html>")
        doc2 = w.run(NOW, None, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["checks"][0]["status"], doc2["checks"][0]["error"], doc2["status"]), ("failed", "목록 0줄 — 화면 꼴 바뀜일 수 있음", "partial"))


class Cci(unittest.TestCase):
    def test_page_parse(self):
        self.assertEqual(w.cci_page(cci_html(705, *CCI_TITLES[705])), (CCI_TITLES[705][0], "2026-11-05"))
        self.assertEqual(w.cci_page("<html>Internal Server Error</html>"), ("", ""))
        self.assertEqual([w.beat_of(t) for t in ("CCI approves acquisition by Kia India Private Limited", "Commission approves combination involving Doosan Power Systems India",
                                                 "CCI approves proposed merger of POSCO-India Pune Processing Centre", "CCI approves acquisition by POSCO International Corporation",
                                                 "CCI approves acquisition of joint control over Saffron Resources Private Limited by JSW Steel Limited")],
                         ["기아", "두산에너빌리티", "포스코", None, "포스코"])

    def test_next_run_starts_after_last_and_stops_on_server_trouble(self):
        get, _ = fake()
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        titles = {**CCI_TITLES, 725: ("CCI approves acquisition of shareholding in Kia India Private Limited by Kia Corporation", "2026-12-08")}
        get2, calls2 = fake(cci_last=725, cci_titles=titles)
        doc2 = w.run(NOW + dt.timedelta(hours=7), doc, get=get2, sleep=lambda s: None)
        cci = [u for u in calls2 if "cci.gov.in" in u]
        self.assertEqual(cci[0], "https://www.cci.gov.in/combination/press-release/details/724/0")
        self.assertEqual([e["id"] for e in doc2["events"] if e["detectedAt"] == doc2["generatedAt"]], ["cnm:cci:725"])
        self.assertEqual((doc2["checks"][3]["last"], doc2["checks"][3]["read"]), (725, 2))
        # 429·503은 없는 번호가 아니다 — 그 번호에서 멈추고 다음 실행에 같은 번호부터
        get3, calls3 = fake(cci_last=730, cci_status={727: 503})
        doc3 = w.run(NOW + dt.timedelta(hours=14), doc2, get=get3, sleep=lambda s: None)
        self.assertEqual((doc3["checks"][3]["status"], doc3["checks"][3]["error"], doc3["checks"][3]["last"]),
                         ("partial", "번호 727 HTTP 503 — 다음 실행에 같은 번호부터", 726))
        get4, calls4 = fake(cci_last=730)
        w.run(NOW + dt.timedelta(hours=21), doc3, get=get4, sleep=lambda s: None)
        self.assertEqual([u for u in calls4 if "cci.gov.in" in u][0], "https://www.cci.gov.in/combination/press-release/details/727/0")


class Ftc(unittest.TestCase):
    def test_gpo_table_layout(self):
        # 12-08 첫 실행(#1591)에서 '거래 줄 0' — govinfo 공식판은 표를 글자로 그린다(거래번호 뒤 점선, 당사자는 들여쓴 다음 줄, 날짜 줄 위아래 줄표)
        gpo_text = ("------------------------------------------------------------------------\n"
                    "                       Early Terminations Granted\n"
                    "                   10/01/2026 through 10/31/2026\n"
                    "------------------------------------------------------------------------\n"
                    "                               10/01/2026\n"
                    "------------------------------------------------------------------------\n"
                    "20262000..................  G              Altaris Health Partners VI,\n"
                    "                                            L.P.; ABRY Heritage Partners,\n"
                    "                                            L.P.; Altaris Health Partners\n"
                    "                                            VI, L.P.\n"
                    "20262401..................  G              Steel Partners Fund L.P.; Target\n"
                    "                                            Steel Inc.; POSCO Holdings Inc.\n"
                    "------------------------------------------------------------------------\n"
                    "                               10/05/2026\n"
                    "------------------------------------------------------------------------\n"
                    "20262276..................  G              Susan Y. Kim; Amkor Technology,\n"
                    "                                            Inc.; Susan Y. Kim\n"
                    "------------------------------------------------------------------------\n"
                    "\nFOR FURTHER INFORMATION CONTACT: Theresa Kingsberry\n")
        rows = w.et_rows(gpo_text)
        self.assertEqual([(r["no"], r["granted"]) for r in rows], [("20262000", "2026-10-01"), ("20262401", "2026-10-01"), ("20262276", "2026-10-05")])
        self.assertEqual(rows[0]["parties"], "Altaris Health Partners VI, L.P.; ABRY Heritage Partners, L.P.; Altaris Health Partners VI, L.P.")
        self.assertEqual(w.beat_of(rows[1]["parties"]), "포스코")
        self.assertEqual(rows[2]["parties"], "Susan Y. Kim; Amkor Technology, Inc.; Susan Y. Kim")

    def test_rows_dates_and_wrapped_lines(self):
        rows = w.et_rows(OCT + "\nFOR FURTHER INFORMATION CONTACT: x\n")
        self.assertEqual([(r["no"], r["granted"]) for r in rows], [("20270052", "2026-10-01"), ("20262400", "2026-10-15"), ("20262401", "2026-10-15")])
        self.assertEqual(rows[2]["parties"], "Steel Partners Fund L.P.; Target Steel Inc.; POSCO Holdings Inc.")      # 들여쓴 다음 줄을 잇는다
        self.assertEqual([w.beat_of(r["parties"]) for r in rows], [None, "고려아연", "포스코"])                       # 한화에어로스페이스 계열은 출입처 아님

    def test_first_run_baseline_then_new_notice_by_publication_date(self):
        get, calls = fake()
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        ftc = doc["checks"][4]
        self.assertEqual((ftc["read"], ftc["lastDoc"], ftc["lastPub"], ftc["span"], ftc["rows"]), (1, "2026-23714", "2026-11-20", "2026-10-01~2026-10-31", 3))
        n = {x["id"]: x for x in doc["notices"]}
        self.assertTrue(n["cnm:ftc:20262400"]["baseline"])                              # 게재 11-20 — 14일 넘음
        self.assertEqual((n["cnm:ftc:20262401"]["decided"], n["cnm:ftc:20262401"]["published"], n["cnm:ftc:20262401"]["company"]), ("2026-10-15", "2026-11-20", "포스코"))
        self.assertFalse([e for e in doc["events"] if e["id"].startswith("cnm:ftc:")])
        self.assertIn("https://www.govinfo.gov/content/pkg/FR-2026-11-20/html/2026-23714.htm", calls)              # 본문은 govinfo 공식판부터
        self.assertFalse(any("2026-23000" in u for u in calls))                                                  # 제목이 다른 고시는 안 연다
        # 고시를 하나도 못 읽은 실행 뒤(seen ftc = [])에도 다음 실행은 첫 실행 — 오래된 줄은 기준선
        broken, _ = fake(fr_texts={"2026-23714": "꼴이 바뀐 본문\n"})
        d0 = w.run(NOW, None, get=broken, sleep=lambda s: None)
        self.assertEqual((d0["checks"][4]["status"], d0["seen"]["ftc"]), ("partial", []))
        d1 = w.run(NOW + dt.timedelta(hours=1), d0, get=get, sleep=lambda s: None)
        self.assertTrue({x["id"]: x for x in d1["notices"]}["cnm:ftc:20262400"]["baseline"])
        # 다음 달 고시(게재가 14일 안): 새 항목 — 날짜는 게재일, 조기 종결일은 본문 날짜
        nov = {"document_number": "2026-25500", "publication_date": "2026-12-07", "title": FR_DOCS[0]["title"],
               "html_url": "https://www.federalregister.gov/documents/2026/12/07/2026-25500/granting",
               "raw_text_url": "https://www.federalregister.gov/documents/full_text/text/2026/12/07/2026-25500.txt"}
        get2, _ = fake(fr_docs=[nov] + FR_DOCS, fr_texts={"2026-25500": "11/20/2026\n20270300 G Hyundai Motor Company; Example Robotics Inc.; Hyundai Motor Company\n", "2026-23714": OCT})
        doc2 = w.run(NOW + dt.timedelta(hours=6), doc, get=get2, sleep=lambda s: None)
        new = [e for e in doc2["events"] if e["detectedAt"] == doc2["generatedAt"] and e["id"].startswith("cnm:ftc:")]
        self.assertEqual([(e["id"], e["company"], e["tier"], e["date"]) for e in new], [("cnm:ftc:20270300", "현대차", "A", "2026-12-07")])
        self.assertIn("미 FTC HSR 대기 기간 조기 종결 2026-11-20(연방관보 2026-12-07 월간 고시 2026-25500, 거래번호 20270300)", new[0]["text"])
        self.assertEqual((doc2["checks"][4]["read"], doc2["checks"][4]["lastDoc"], doc2["checks"][4]["span"]), (1, "2026-25500", "2026-11-01~2026-11-30"))
        # 새 고시가 없으면 마지막 고시 정보를 그대로 보인다
        doc3 = w.run(NOW + dt.timedelta(hours=12), doc2, get=get2, sleep=lambda s: None)
        self.assertEqual((doc3["checks"][4]["read"], doc3["checks"][4]["lastDoc"], doc3["checks"][4]["span"]), (0, "2026-25500", "2026-11-01~2026-11-30"))
        # 12-10: 못 읽었던 옛 고시(6월)를 다음 실행에 읽어도 '마지막 고시'는 가장 새 것 그대로(덮지 않는다)
        june = {"document_number": "2026-14664", "publication_date": "2026-07-21", "title": FR_DOCS[0]["title"],
                "html_url": "https://www.federalregister.gov/documents/2026/07/21/2026-14664/granting",
                "raw_text_url": "https://www.federalregister.gov/documents/full_text/text/2026/07/21/2026-14664.txt"}
        get4, _ = fake(fr_docs=[nov] + FR_DOCS + [june], fr_texts={"2026-14664": "06/15/2026\n20261800 G Example Fund L.P.; Example Target Inc.; Example Fund L.P.\n",
                                                                     "2026-25500": "11/20/2026\n20270300 G Hyundai Motor Company; Example Robotics Inc.; Hyundai Motor Company\n",
                                                                     "2026-23714": OCT})
        doc4 = w.run(NOW + dt.timedelta(hours=18), doc3, get=get4, sleep=lambda s: None)
        self.assertEqual((doc4["checks"][4]["read"], doc4["checks"][4]["lastDoc"], doc4["checks"][4]["span"]), (1, "2026-25500", "2026-11-01~2026-11-30"))
        self.assertEqual(doc4["seen"]["ftcLast"]["lastDoc"], "2026-25500")
        # 옛 규칙에 덮인 기록(마지막 고시가 6월로 저장됨)은 목록의 이미 읽은 가장 새 고시로 고친다(기간·줄 수는 모름)
        broken_state = {**doc4, "seen": {**doc4["seen"], "ftcLast": {"lastDoc": "2026-14664", "lastPub": "2026-07-21", "span": "2026-06-01~2026-06-30", "rows": 1}}}
        doc5 = w.run(NOW + dt.timedelta(hours=24), broken_state, get=get4, sleep=lambda s: None)
        c5 = doc5["checks"][4]
        self.assertEqual((c5["read"], c5["lastDoc"], c5["lastPub"], c5.get("span")), (0, "2026-25500", "2026-12-07", None))


class FtcGraphicNotice(unittest.TestCase):
    def test_notice_whose_table_is_an_image_is_noted_not_failed_every_run_12_10(self):
        # 2026-05-14 게재 고시(2026-09704)는 연방관보 공식판에 표가 그림으로만 — 매 실행 '거래 줄 0'으로 원천 일부 실패가 났다
        april = {"document_number": "2026-09704", "publication_date": "2026-05-14", "title": FR_DOCS[0]["title"],
                 "html_url": "https://www.federalregister.gov/documents/2026/05/14/2026-09704/granting",
                 "raw_text_url": "https://www.federalregister.gov/documents/full_text/text/2026/05/14/2026-09704.txt"}
        pic = ("Early Terminations Granted\nApril 1, 2026 Through April 30, 2016\n"
               "[GRAPHIC] [TIFF OMITTED] TN14MY26.014\n[GRAPHIC] [TIFF OMITTED] TN14MY26.015\nFOR FURTHER INFORMATION CONTACT: x\n")
        get, _ = fake(fr_docs=FR_DOCS + [april], fr_texts={"2026-23714": OCT, "2026-09704": pic})
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        ftc = doc["checks"][4]
        self.assertEqual((ftc["status"], ftc.get("error"), ftc["graphic"], ftc["read"]), ("ok", None, ["2026-09704"], 1))
        self.assertEqual(ftc["graphicPub"], {"2026-09704": "2026-05-14"})   # 12-13: 어느 달 고시인지
        self.assertIn("2026-09704", doc["seen"]["ftc"])
        # 다음 실행은 다시 열지 않고 그림 고시로 계속 적는다
        get2, calls2 = fake(fr_docs=FR_DOCS + [april], fr_texts={"2026-23714": OCT, "2026-09704": pic})
        doc2 = w.run(NOW + dt.timedelta(hours=6), doc, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["checks"][4]["status"], doc2["checks"][4]["graphic"]), ("ok", ["2026-09704"]))
        self.assertEqual(doc2["checks"][4]["graphicPub"], {"2026-09704": "2026-05-14"})
        # 게재일을 적기 전 상태에서 이어도 목록에 남은 고시는 채운다
        old = {**doc, "seen": {k: v for k, v in doc["seen"].items() if k != "ftcGraphicPub"}}
        get2b, _ = fake(fr_docs=FR_DOCS + [april], fr_texts={"2026-23714": OCT, "2026-09704": pic})
        self.assertEqual(w.run(NOW + dt.timedelta(hours=7), old, get=get2b, sleep=lambda s: None)["checks"][4]["graphicPub"], {"2026-09704": "2026-05-14"})
        self.assertFalse(any("2026-09704" in u for u in calls2))
        # 글자도 그림도 없는 본문은 그대로 실패(다음 실행에 다시)
        get3, _ = fake(fr_docs=FR_DOCS + [april], fr_texts={"2026-23714": OCT, "2026-09704": "꼴이 바뀐 본문\n"})
        doc3 = w.run(NOW, None, get=get3, sleep=lambda s: None)
        self.assertEqual(doc3["checks"][4]["status"], "partial")
        self.assertNotIn("2026-09704", doc3["seen"]["ftc"])


class FtcPublicInspection(unittest.TestCase):
    def test_public_inspection_notice_is_read_the_night_before(self):
        # 12-08: 글로벌이코노믹이 관보 게재(20:00 KST) 전 17:13 KST에 조기 종결 기사를 썼다 — 전날 22:45 KST 사전 공개본
        get, _ = fake()
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        pi = [{"document_number": "2026-25600", "publication_date": "2026-12-09", "filed_at": "2026-12-08T08:45:00-05:00",
               "toc_doc": "Granting of Requests for Early Termination of the Waiting Period under the Premerger Notification Rules",
               "agencies": [{"slug": "federal-trade-commission", "name": "Federal Trade Commission"}],
               "raw_text_url": "https://public-inspection.federalregister.gov/2026-25600.txt", "html_url": "https://www.federalregister.gov/public-inspection/2026-25600/x"},
              {"document_number": "2026-25601", "publication_date": "2026-12-09", "toc_doc": "Agency Information Collection Activities",
               "agencies": [{"slug": "federal-trade-commission"}], "raw_text_url": "https://public-inspection.federalregister.gov/2026-25601.txt"}]
        texts = {"2026-25600": "Early Terminations Granted\n11/01/2026 through 11/30/2026\n11/24/2026\n20270400 G LG Chem, Ltd.; Example Cathode LLC; LG Chem, Ltd.\n",
                 "2026-23714": OCT}
        get2, calls2 = fake(pi=pi, fr_texts=texts)
        doc2 = w.run(NOW + dt.timedelta(hours=10), doc, get=get2, sleep=lambda s: None)
        new = [e for e in doc2["events"] if e["detectedAt"] == doc2["generatedAt"] and e["id"].startswith("cnm:ftc:")]
        self.assertEqual([(e["id"], e["company"], e["date"]) for e in new], [("cnm:ftc:20270400", "LG화학", "2026-12-09")])
        self.assertIn("(연방관보 2026-12-09 게재 예정 — 사전 공개본 월간 고시 2026-25600, 거래번호 20270400)", new[0]["text"])
        ftc = doc2["checks"][4]
        self.assertEqual((ftc["pi"], ftc["lastDoc"], ftc["lastPi"]), (1, "2026-25600", True))
        self.assertFalse(any("2026-25601" in u for u in calls2))                       # 다른 FTC 고시는 안 연다
        # 다음 날 게재되면 문서 API에 같은 번호 — 다시 읽지 않는다
        pub = {**FR_DOCS[0], "document_number": "2026-25600", "publication_date": "2026-12-09",
               "raw_text_url": "https://www.federalregister.gov/documents/full_text/text/2026/12/09/2026-25600.txt"}
        get3, calls3 = fake(fr_docs=[pub] + FR_DOCS, fr_texts=texts)
        doc3 = w.run(NOW + dt.timedelta(days=1), doc2, get=get3, sleep=lambda s: None)
        self.assertFalse(any("2026-25600" in u for u in calls3 if "api/v1" not in u))
        self.assertEqual(doc3["checks"][4]["read"], 0)


if __name__ == "__main__":
    unittest.main()
