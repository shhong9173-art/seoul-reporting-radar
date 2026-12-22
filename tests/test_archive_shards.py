"""12-22 아카이브 월별 분할: archive.json 26.8MiB(발행 상한 32MiB의 83%)."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts.archive_shards import load_full_archive, write_split, shard_names, item_month
from scripts.publish_newsroom_outputs import archive_shard_outputs, output_size_limit

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 22, 11, 0, tzinfo=KST)


def item(i, published):
    return {"id": f"a{i}", "title": f"t{i}", "url": f"https://example.com/{i}", "published": published}


ITEMS = [item(1, "2026-12-21T09:00:00+09:00"), item(2, "2026-12-01T00:30:00+09:00"),
         item(3, "2026-11-30T15:30:00Z"),  # KST 12-01 00:30 — 이번 달
         item(4, "2026-11-15T10:00:00+09:00"), item(5, "2026-10-02T10:00:00+09:00"),
         item(6, "2026-09-25T10:00:00+09:00"), item(7, "")]


class ArchiveShardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_month_is_kst(self):
        self.assertEqual(item_month(ITEMS[2]), "2026-12")
        self.assertIsNone(item_month(ITEMS[6]))

    def test_split_keeps_every_item_and_this_month_in_archive_json(self):
        manifest = write_split(self.root, ITEMS, NOW)
        hot = json.loads((self.root / "archive.json").read_text(encoding="utf-8"))
        self.assertEqual([x["id"] for x in hot], ["a1", "a2", "a3", "a7"])  # 날짜 없는 항목도 버리지 않음
        self.assertEqual([x["month"] for x in manifest["coldShards"]], ["2026-11", "2026-10", "2026-09"])
        self.assertEqual(shard_names(self.root), ["archive/2026-11.json", "archive/2026-10.json", "archive/2026-09.json"])
        full = load_full_archive(self.root)
        self.assertEqual(sorted(x["id"] for x in full), sorted(x["id"] for x in ITEMS))
        self.assertEqual(manifest["totalItemCount"], len(ITEMS))

    def test_legacy_single_file_is_read_whole(self):
        (self.root / "archive.json").write_text(json.dumps(ITEMS), encoding="utf-8")
        self.assertEqual(len(load_full_archive(self.root)), len(ITEMS))
        self.assertEqual(archive_shard_outputs(self.root), [])
        self.assertEqual(load_full_archive(Path(self.tmp.name) / "nothing"), [])

    def test_tampered_or_missing_month_file_stops(self):
        write_split(self.root, ITEMS, NOW)
        shard = self.root / "archive/2026-10.json"
        shard.write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "hash_mismatch"):
            load_full_archive(self.root)
        with self.assertRaisesRegex(ValueError, "invalid_archive_month_shards"):
            archive_shard_outputs(self.root)
        shard.unlink()
        with self.assertRaisesRegex(ValueError, "archive_shard_missing"):
            load_full_archive(self.root)

    def test_rebuild_from_split_is_stable(self):
        write_split(self.root, ITEMS, NOW)
        first = (self.root / "archive_shards.json").read_text(encoding="utf-8")
        write_split(self.root, load_full_archive(self.root), NOW)
        self.assertEqual(json.loads(first)["coldShards"],
                         json.loads((self.root / "archive_shards.json").read_text(encoding="utf-8"))["coldShards"])

    def test_publisher_lists_month_files_with_archive_allowance(self):
        write_split(self.root, ITEMS, NOW)
        self.assertEqual(archive_shard_outputs(self.root),
                         ["archive/2026-11.json", "archive/2026-10.json", "archive/2026-09.json"])
        self.assertEqual(output_size_limit("archive/2026-11.json"), 32 * 1024 * 1024)
        self.assertEqual(output_size_limit("archive_shards.json"), 12 * 1024 * 1024)

    def test_size_warning_sees_month_files(self):
        from scripts.radar_tool_views import publish_size_rows
        (self.root / "archive").mkdir()
        (self.root / "archive/2026-11.json").write_text("x" * (27 * 1024 * 1024), encoding="utf-8")
        rows = {r["source"]: r for r in publish_size_rows(self.root)}
        self.assertIn("발행 파일 크기 archive/2026-11.json", rows)


if __name__ == "__main__":
    unittest.main()
