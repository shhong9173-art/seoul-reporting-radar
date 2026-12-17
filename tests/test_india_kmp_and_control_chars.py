"""12-13: 인도 법인 공시 임원 변경 규칙의 'kmp' 앞뒤 \\b가 백스페이스 문자로 들어가 있던 것 + 소스 파일에 숨은 제어 문자 막기."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import india_filings_watch as w  # noqa: E402

CONTROL = re.compile(rb"[\x00-\x08\x0b\x0e-\x1f]")


class KmpOnly(unittest.TestCase):
    def test_kmp_only_description_is_personnel(self):
        x = {"subject": "Updates", "desc": "Hyundai Motor India Limited has informed the Exchange regarding KMP"}
        self.assertTrue(w.personnel(x))
        self.assertEqual(w.tier_of(x), "B")

    def test_kmp_inside_word_is_not(self):
        self.assertIsNone(w.PERSONNEL.search("ref no. kmpx-22"))


class NoHiddenControlChars(unittest.TestCase):
    def test_source_files_have_no_control_characters(self):
        files = [*ROOT.glob("*.py"), *ROOT.glob("scripts/*.py"), *ROOT.glob("cloudflare/*.mjs"), *ROOT.glob("*.mjs")]
        bad = []
        for p in files:
            raw = p.read_bytes()
            m = CONTROL.search(raw)
            if m:
                bad.append("%s:%d" % (p.relative_to(ROOT), raw[:m.start()].count(b"\n") + 1))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
