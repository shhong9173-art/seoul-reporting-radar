import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import auto_desk_gate as g  # noqa: E402


class Gate(unittest.TestCase):
    def test_real_workflow_closure(self):
        used = g.closure(g.WORKFLOW.read_text(encoding="utf-8"))
        # 워크플로가 직접 부르는 파일과, 그것들이 import하는 scripts 모듈
        for f in ("collector.py", "global_collector.py", "scripts/rss_concurrent.py", "scripts/private_store.py",
                  "scripts/news_headline_identity.py", "tests/test_news_headline_identity.py"):
            self.assertIn(f, used)
        self.assertNotIn("scripts/nbim_votes_watch.py", used)
        self.assertNotIn("scripts/kr_signals_watch.py", used)

    def test_decide(self):
        # 12-01 머지 꼴: 다른 감시 스크립트·그 시험·그 자료·문서만 → 건너뜀
        run, why = g.decide(["scripts/nbim_votes_watch.py", "tests/test_nbim_votes_watch.py", "data/nbim_votes.json", "docs/claude-connector.md"])
        self.assertFalse(run, why)
        self.assertFalse(g.decide(["tests/test_radar_press_check.py"])[0])
        self.assertFalse(g.decide(["cloudflare/digest.mjs", "tests/test_cloudflare_mcp.mjs"])[0])
        self.assertFalse(g.decide(["scripts/auto_desk_gate.py", "tests/test_auto_desk_gate.py", ".github/workflows/auto-desk.yml"])[0])
        # 수집이 쓰는 코드·시험·루트 파일 → 돈다
        for changed in (["collector.py"], ["scripts/rss_concurrent.py"], ["scripts/private_store.py"], ["tests/test_official_collectors.py"],
                        ["requirements.txt"], ["docs/a.md", "scripts/press_coverage_index.py"]):
            self.assertTrue(g.decide(changed)[0], changed)
        # 모르면 돈다
        self.assertTrue(g.decide([])[0])

    def test_heredoc_imports_and_data_names(self):
        wf = "run: |\n  python foo_missing.py\n  python - <<'PY'\n  from scripts import press_coverage_index\n  PY\n  python -m unittest discover -s tests -p 'test_press_coverage_index.py'\n"
        used = g.closure(wf)
        self.assertIn("scripts/press_coverage_index.py", used)
        names = g.data_names(used, wf + "\n  cat digests/press_coverage_index_latest.json\n")
        self.assertIn("press_coverage_index_latest.json", names)
        self.assertTrue(g.decide(["digests/press_coverage_index_latest.json"], wf + "\n  cat digests/press_coverage_index_latest.json\n")[0])


if __name__ == "__main__":
    unittest.main()
