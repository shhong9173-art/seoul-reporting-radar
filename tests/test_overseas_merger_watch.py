"""해외 기업결합 심사 공개 목록(12-08): 중국 지방 시장감독국 간이 사건 공시 — 목록 꼴(베이징 title 속성·산시 div), 출입처 이름(중국어·영문),
첫 실행 기준선과 14일 규칙, 공시표(.docx) 거래 개요, 실패는 0건 아님."""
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


def fake(bj=BJ, sn=SN, fail=()):
    calls = []

    def get(url, headers=None, timeout=None):
        calls.append(url)
        if any(f in url for f in fail):
            raise type("ConnectionError", (Exception,), {})("x")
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
        self.assertEqual([(c["key"], c["status"], c["listed"], c["beat"]) for c in doc["checks"]], [("bj", "ok", 4, 2), ("sn", "ok", 2, 1)])
        ev = {e["id"]: e for e in doc["events"]}
        # 12-04 포스코(14일 안) A, 12-07 한화솔루션 A — 11-10 LG화학(28일 전)은 기준선, 포스코인터내셔널(계열사)은 뺀다
        self.assertEqual(sorted((k, v["company"], v["tier"]) for k, v in ev.items()),
                         [("cnm:bj:20261204_4967499", "포스코", "A"), ("cnm:sn:20261207_3736538", "한화솔루션", "A")])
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

    def test_failures_are_not_zero(self):
        get, _ = fake(fail=("snamr.shaanxi",), bj=R(status=503))
        doc = w.run(NOW, None, get=get, sleep=lambda s: None)
        self.assertEqual([(c["status"], c.get("error")) for c in doc["checks"]], [("failed", "HTTP 503"), ("failed", "ConnectionError")])
        self.assertEqual(doc["status"], "failed")
        get2, _ = fake(bj="<html>바뀐 화면</html>")
        doc2 = w.run(NOW, None, get=get2, sleep=lambda s: None)
        self.assertEqual((doc2["checks"][0]["status"], doc2["checks"][0]["error"], doc2["status"]), ("failed", "목록 0줄 — 화면 꼴 바뀜일 수 있음", "partial"))


if __name__ == "__main__":
    unittest.main()
