"""중계 탐침: 직접 연결 실패 때만 중계, robots 막힘이면 멈춤, 배포 전 403은 기다렸다 다시, 두 쪽 중계 호스트 목록이 같다."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import private_store  # noqa: E402
import relay_probe as rp  # noqa: E402


class R:
    def __init__(self, status, text=""):
        self.status_code, self.text = status, text


class ConnectTimeout(Exception):
    pass


HOME = ("<html><a href='/tr/cevresel-etki-degerlendirmesi-ced'>ÇED Duyuruları</a><a href='/tr/haberler'>Haberler</a>"
        "<a href='https://webdosya.csb.gov.tr/v2/kocaeli/x.pdf'>ÇED pdf</a></html>")
LIST_TR = "<ul><li><a href='/a'>HYUNDAI ASSAN ÇED Olumlu Kararı</a> 12.11.2026</li><li><a href='/b'>Başka proje ÇED</a> 10.11.2026</li></ul>"
LIST_CQ = "<ul><li><a href='./202612/t1.html' title='某公司收购案'>某公司收购案</a><span>2026-12-01</span></li></ul>"


class Relay(unittest.TestCase):
    def make(self, robots_tr="User-agent: *\nAllow: /\n", robots_cq="User-agent: *\nDisallow:\n", first_403=0):
        calls = {"direct": [], "relay": [], "sleep": []}
        state = {"403": first_403}

        def get(url, headers=None, timeout=None):
            calls["direct"].append(url)
            raise ConnectTimeout("x")

        def relay(url, token):
            calls["relay"].append(url)
            if state["403"]:
                state["403"] -= 1
                return 403, None, "중계 HTTP 403"
            if url.endswith("csb.gov.tr/robots.txt"):
                return 200, robots_tr, None
            if url.endswith("cq.gov.cn/robots.txt"):
                return 200, robots_cq, None
            if url == rp.KOCAELI + "/":
                return 200, HOME, None
            if "kocaeli" in url:
                return 200, LIST_TR, None
            return 200, LIST_CQ, None
        return calls, get, relay

    def run_probe(self, get, relay, token="T"):
        lines = []
        rep = rp.probe(get=get, relay=relay, token=token, out=lines.append, clock=lambda: 0.0, sleep=lambda s: None)
        return rep, "\n".join(lines)

    def test_connection_failure_goes_through_relay_and_logs_no_names(self):
        calls, get, relay = self.make()
        rep, log = self.run_probe(get, relay)
        self.assertEqual(rep["kocaeli"]["robots"], True)
        self.assertEqual(rep["kocaeli"]["links"], 2)                            # 지방청 메뉴 1 + 파일 서버 PDF 1(파일 서버는 안 연다)
        self.assertTrue(all("webdosya" not in u for u in calls["relay"]))
        self.assertEqual(rep["chongqing"]["list"]["beatLines"], 0)
        self.assertNotIn("HYUNDAI", log)
        self.assertNotIn("某公司", log)
        self.assertEqual(len(calls["direct"]), len(calls["relay"]))            # 매번 직접 먼저, 실패하면 중계

    def test_robots_block_stops_that_host(self):
        calls, get, relay = self.make(robots_tr="User-agent: *\nDisallow: /\n")
        rep, _ = self.run_probe(get, relay)
        self.assertEqual(rep["kocaeli"], {"robots": False})
        self.assertFalse(any(u == rp.KOCAELI + "/" for u in calls["relay"]))

    def test_worker_not_yet_deployed_waits_and_retries(self):
        calls, get, relay = self.make(first_403=2)
        rep, log = self.run_probe(get, relay)
        self.assertEqual(rep["kocaeli"]["robots"], True)
        self.assertIn("중계 HTTP 403", log)

    def test_no_token_means_direct_only(self):
        calls, get, relay = self.make()
        rep, _ = self.run_probe(get, relay, token="")
        self.assertEqual(calls["relay"], [])
        self.assertEqual(rep["kocaeli"], {"robots": None})

    def test_relay_hosts_match_on_both_sides(self):
        root = Path(__file__).resolve().parents[1]
        worker = set(re.findall(r"'([a-z0-9.-]+)'", re.search(r"RELAY_HOSTS = new Set\(\[(.*?)\]\)", (root / "cloudflare" / "screen.mjs").read_text()).group(1)))
        self.assertEqual(worker, private_store.RELAY_HOSTS)
        # 12-10: 12-08 탐침에서 중계로도 닿지 않은 두 곳(코자엘리 522·충칭 504)은 허용 목록에서 뺐다
        self.assertFalse({"kocaeli.csb.gov.tr", "scjgj.cq.gov.cn"} & worker)
        self.assertIn("trb.mofcom.gov.cn", worker)                              # 중국 무역구제 감시가 쓰는 중계는 그대로


if __name__ == "__main__":
    unittest.main()
