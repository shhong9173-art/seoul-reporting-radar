"""국립전파연구원 적합성평가 탐침(12-18): robots → 메뉴 → 목록 꼴 건수만(이름 가림), 파일데이터 상세 → 파일 앞(열 이름)·끝(날짜)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import rra_probe as p  # noqa: E402


class R:
    def __init__(self, status=200, text="", content=b"", headers=None):
        self.status_code, self.text, self.content, self.headers = status, text, content, headers or {}
        self.read = 0

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self.content), chunk_size):
            self.read += chunk_size
            yield self.content[i:i + chunk_size]


HOME = ('<a href="/ko/license/A_c_search.do">적합성평가 현황</a><a href="/ko/notice/list.do">공지사항</a>'
        '<a href="https://example.com/x">인증현황</a><a href="license/B_list.do"><span>인증</span> 현황</a>'
        '<a href="/ko/license/A_b_newlist.do">적합성평가 신규</a>')
LIST = ('<form method="get" action="/ko/license/A_c_search.do"><input name="searchCon"><input name="searchTxt"><input name="pageIndex"></form>'
        '<table><tr><th>상호</th><th>기자재명칭</th><th>인증일자</th></tr>'
        '<tr><td>현대자동차(주)</td><td>로봇 제어기</td><td>2026-12-10</td></tr>'
        '<tr><td>다른회사</td><td>무선 모듈</td><td>2026-12-09</td></tr></table><a href="?pageIndex=2">2</a>')
DETAIL = ('<div>수정일 2026-12-07</div><a href="javascript:fn_fileDataDown(\'FILE_000000003123456\', \'1\')">'
          '과학기술정보통신부 국립전파연구원_적합성평가 현황_20261201.csv</a> 파일 크기 812.5 MB')
CSV_HEAD = "인증번호,상호,기자재명칭,모델명,인증일자\nR-C-HMC-X1,현대자동차(주),로봇 제어기,RION-1,2026-12-01\n".encode("cp949")
CSV_TAIL = "R-C-ABC-Y2,어떤회사,무선기기,M2,2026-11-28\nR-C-ABC-Y3,어떤회사,무선기기,M3,2026-12-01\n".encode("cp949")


class RraProbe(unittest.TestCase):
    def run_probe(self, routes):
        lines, got = [], []

        def get(url, headers=None, timeout=None, **kw):
            got.append((url, (headers or {}).get("Range")))
            for key, resp in routes:
                if key(url, headers or {}):
                    return resp
            return R(404)
        rep = p.probe(get=get, out=lines.append, clock=iter(range(1000)).__next__, sleep=lambda s: None)
        return rep, "\n".join(lines), got

    def test_menu_list_and_file_counts_only(self):
        routes = [
            (lambda u, h: u.endswith("robots.txt"), R(404)),
            (lambda u, h: u == p.RRA + "/ko/index.do", R(200, HOME)),
            (lambda u, h: "A_c_search.do" in u or "B_list.do" in u or "A_b_newlist.do" in u, R(200, LIST)),
            (lambda u, h: u == p.DGK + p.DATASET, R(200, DETAIL)),
            (lambda u, h: "fileDownload.do" in u and h.get("Range") == "bytes=0-4095",
             R(206, content=CSV_HEAD, headers={"Content-Range": "bytes 0-4095/851968000", "Content-Type": "text/csv"})),
            (lambda u, h: "fileDownload.do" in u, R(206, content=CSV_TAIL, headers={"Content-Range": "bytes 1-2/851968000"})),
        ]
        rep, log, got = self.run_probe(routes)
        self.assertEqual([u.rsplit("/", 1)[1] for u in rep["rra"]["links"]], ["A_c_search.do", "B_list.do", "A_b_newlist.do"])
        # 정해 둔 목록·검색 쪽(TARGETS)이 메뉴에 있으면 그것만 차례로(안내 쪽 B_list는 안 읽음)
        self.assertEqual([x["path"] for x in rep["rra"]["pages"]], ["/ko/license/A_b_newlist.do", "/ko/license/A_c_search.do"])
        pg = rep["rra"]["pages"][0]
        self.assertEqual((pg["rows"], pg["beatRows"], pg["dated"], pg["pageParams"]), (2, 1, 2, ["pageIndex"]))
        self.assertEqual((pg["heads"], pg["dateRange"]), (["상호", "기자재명칭", "인증일자"], ["2026-12-09", "2026-12-10"]))
        self.assertEqual(pg["forms"][0], {"method": "get", "action": "/ko/license/A_c_search.do", "inputs": ["pageIndex", "searchCon", "searchTxt"]})
        d = rep["data"]
        self.assertEqual((d["fileIds"], d["detailSn"], d["modified"], d["size"], d["total"]), (["FILE_000000003123456"], [], "2026-12-07", "812.5 MB", 851968000))
        self.assertEqual(d["columns"], ["인증번호", "상호", "기자재명칭", "모델명", "인증일자"])
        self.assertEqual(d["tailDates"], ["2026-11-28", "2026-12-01"])
        self.assertIn(("https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId=FILE_000000003123456&fileDetailSn=1&insertDataPrcus=N", "bytes=851951616-851967999"), got)
        # 공개 로그에 회사 이름·기기 이름·모델명이 없다(건수·열 이름·날짜만)
        for word in ("현대자동차", "로봇 제어기", "RION", "어떤회사", "다른회사"):
            self.assertNotIn(word, log)
        self.assertIn("2026-12-10", p.plain(LIST))

    def test_robots_block_stops_each_branch(self):
        routes = [(lambda u, h: u.endswith("robots.txt"), R(200, "User-agent: *\nDisallow: /\n"))]
        rep, log, got = self.run_probe(routes)
        self.assertEqual([u for u, _ in got], ["https://www.rra.go.kr/robots.txt", "https://www.data.go.kr/robots.txt"])
        self.assertEqual(rep["rra"]["robots"], {"/": False, "/ko/": False})
        self.assertEqual(rep["data"]["robots"][p.DATASET], False)

    def test_crawl_delay_stops_like_a_block_12_18(self):
        # 12-18 첫 실제 수집: rra.go.kr robots.txt는 요청 간격 86400초 — 탐침도 쪽을 읽지 않는다
        routes = [(lambda u, h: u.endswith("robots.txt"), R(200, "User-agent: *\nCrawl-delay: 86400\nAllow: /\n"))]
        rep, log, got = self.run_probe(routes)
        self.assertEqual([u for u, _ in got], ["https://www.rra.go.kr/robots.txt", "https://www.data.go.kr/robots.txt"])
        self.assertEqual(rep["rra"]["robots"], {"/": False, "/ko/": False})
        self.assertIn("요청 간격 86400초 — 더 부르지 않음", log)

    def test_header_without_column_words_is_masked(self):
        routes = [
            (lambda u, h: u.endswith("robots.txt"), R(404)),
            (lambda u, h: u == p.RRA + "/ko/index.do", R(200, "")),
            (lambda u, h: u == p.DGK + p.DATASET, R(200, DETAIL)),
            (lambda u, h: "fileDownload.do" in u, R(200, content="R-C-HMC-X1,현대자동차(주)\n".encode("cp949"))),
        ]
        rep, log, got = self.run_probe(routes)
        self.assertEqual(rep["data"]["columns"], [])
        self.assertNotIn("현대자동차", log)
        self.assertEqual(sum(1 for u, _ in got if "fileDownload.do" in u), 1)   # 206이 아니면(전체 파일) 끝을 더 묻지 않는다

    def test_range_ignored_reads_only_first_chunk(self):
        big = R(200, content=b"x" * 50000)                                      # 서버가 Range를 무시하고 전체를 줘도 앞 4KB만
        routes = [
            (lambda u, h: u.endswith("robots.txt"), R(404)),
            (lambda u, h: u == p.RRA + "/ko/index.do", R(200, "")),
            (lambda u, h: u == p.DGK + p.DATASET, R(200, DETAIL)),
            (lambda u, h: "fileDownload.do" in u, big),
        ]
        self.run_probe(routes)
        self.assertLessEqual(big.read, 4096)


if __name__ == "__main__":
    unittest.main()
