import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import robots_rfc as r  # noqa: E402
import urllib.robotparser  # noqa: E402

OLD_STDLIB = not hasattr(urllib.robotparser.RobotFileParser, "_find_entry")   # GitHub 실행기 3.12 = 옛 파서, 3.13.18 뒤 = RFC 9309
AGENTS = ("seoul-reporting-radar", "claudebot", "anthropic-ai")


class Rfc9309(unittest.TestCase):
    def test_longest_match_wins_over_file_order(self):
        text = "User-agent: *\nAllow: /\nDisallow: /search\n"
        self.assertEqual(r.decide(text, "x", "/search?q=1"), (False, "Disallow: /search"))
        self.assertEqual(r.decide(text, "x", "/news"), (True, "Allow: /"))
        text2 = "User-agent: *\nDisallow: /\nAllow: /rss/\n"
        self.assertEqual(r.decide(text2, "x", "/rss/search"), (True, "Allow: /rss/"))
        # 옛 파서(3.12)는 처음 맞는 'Disallow: /'로 막는다 — 둘 다 허용해야 허용이라 3.12에선 막힘
        self.assertEqual(r.old_parser_allows(text2, "x", "/rss/search"), not OLD_STDLIB)
        self.assertEqual(r.allowed_both(text2, AGENTS, "/rss/search"), not OLD_STDLIB)
        self.assertFalse(r.allowed_both(text, AGENTS, "/search"))                          # 3.12 옛 파서는 'Allow: /'로 허용 — RFC가 막는다
        self.assertEqual(r.old_parser_allows(text, "x", "/search"), OLD_STDLIB)

    def test_tie_prefers_allow_and_wildcards_and_anchor(self):
        self.assertEqual(r.decide("User-agent: *\nDisallow: /a\nAllow: /a\n", "x", "/a")[0], True)
        text = "User-agent: *\nDisallow: /*?sort=\nDisallow: /*.pdf$\n"
        self.assertFalse(r.decide(text, "x", "/list?sort=new")[0])
        self.assertTrue(r.decide(text, "x", "/list?page=2")[0])
        self.assertFalse(r.decide(text, "x", "/doc/a.pdf")[0])
        self.assertTrue(r.decide(text, "x", "/doc/a.pdf?x=1")[0])
        self.assertEqual(r.old_parser_allows(text, "x", "/list?sort=new"), OLD_STDLIB)    # 옛 파서는 '*'를 글자로 본다
        self.assertFalse(r.allowed_both(text, AGENTS, "/list?sort=new"))                   # 어느 파이썬에서든 막힘

    def test_groups_merge_and_named_group_beats_star(self):
        text = ("User-agent: ClaudeBot\nDisallow: /a\n\nUser-agent: *\nDisallow: /\n\n"
                "User-agent: claudebot\nUser-agent: GPTBot\nDisallow: /b\n")
        self.assertTrue(r.decide(text, "claudebot", "/c")[0])                               # 이름 그룹이 있으면 * 그룹은 안 봄
        self.assertFalse(r.decide(text, "claudebot", "/b")[0])                              # 같은 이름 그룹 둘을 합친다
        self.assertFalse(r.decide(text, "anthropic-ai", "/c")[0])                           # 이름 그룹 없으면 *
        self.assertEqual(r.decide("User-agent: *\nDisallow:\n", "x", "/a"), (True, None))   # 빈 Disallow
        self.assertTrue(r.decide("User-agent: *\nDisallow: /\n", "x", "/robots.txt")[0])

    def test_blank_lines_do_not_split_and_comments_are_ignored(self):
        text = "User-agent: a\n\nUser-agent: b # x\n\nDisallow: /p\n"
        self.assertFalse(r.decide(text, "a", "/p")[0])
        self.assertFalse(r.decide(text, "b", "/p")[0])
        self.assertEqual(r.crawl_delay("User-agent: *\nCrawl-delay: 180\n", AGENTS), 180.0)
        self.assertEqual(r.crawl_delay("User-agent: claudebot\nCrawl-delay: 5\n\nUser-agent: *\nCrawl-delay: 1\n", AGENTS), 5.0)

    def test_percent_encoding_compares_alike(self):
        self.assertFalse(r.decide("User-agent: *\nDisallow: /%7Euser\n", "x", "/~user/a")[0])
        self.assertFalse(r.decide("User-agent: *\nDisallow: /a%2fb\n", "x", "/a%2Fb")[0])


if __name__ == "__main__":
    unittest.main()
