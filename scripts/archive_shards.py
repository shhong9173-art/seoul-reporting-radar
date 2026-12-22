"""단독·발제 아카이브(archive.json) 월별 분할 — 12-22.

90일 아카이브가 한 파일에 쌓여 12-22 11:06 KST 26.8MiB로 발행 상한 32MiB의 83%였다
(12월에만 하루 약 380건씩 늘어 2주 안팎이면 넘고, 넘으면 'news' 발행 전체가 멈춘다).
기보도 색인(press_coverage_index, 11-24)과 같은 방식으로 나눈다:

- archive.json: 이번 달(KST, published 기준) 항목만 — 예전처럼 JSON 목록.
  날짜를 못 읽는 항목·다음 달 날짜도 여기 둔다(버리지 않음).
- archive/YYYY-MM.json: 지난 달들(90일 안) — 달마다 JSON 목록 한 파일.
- archive_shards.json: 목록(달·파일·건수·sha256). 이 목록이 유일한 기준이다 —
  목록에 없는 파일은 읽지 않고, 파일이 없거나 sha256·건수가 다르면 ValueError
  (일부만 읽은 아카이브를 전체처럼 쓰거나 덮어써 기록을 잃지 않게).

보존 기간(90일)·담는 기준은 archive_builder.py 그대로이고, 항목 내용은 바꾸지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
ARCHIVE = "archive.json"
MANIFEST = "archive_shards.json"
SHARD_DIR = "archive"
SHARD_FILE = re.compile(r"archive/(\d{4}-(?:0[1-9]|1[0-2]))\.json")
STATUS = "archive_month_shards"
MAX_SHARDS = 6  # 90일이면 지난 달 파일은 많아야 4개


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def item_month(item) -> str | None:
    """published의 KST 달(YYYY-MM). 못 읽으면 None."""
    raw = item.get("published") if isinstance(item, dict) else None
    if not isinstance(raw, str) or not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt.astimezone(KST).strftime("%Y-%m")


def load_full_archive(root) -> list:
    """archive.json(이번 달)에 archive_shards.json 목록의 달 파일을 붙인 전체 아카이브.

    목록이 없으면(분할 전 예전 형식) archive.json 그대로. archive.json이 없으면 []."""
    root = Path(root)
    hot_path = root / ARCHIVE
    hot = json.loads(hot_path.read_text(encoding="utf-8")) if hot_path.exists() else []
    if not isinstance(hot, list):
        raise ValueError("archive_hot_invalid")
    man_path = root / MANIFEST
    if not man_path.exists():
        return list(hot)
    try:
        manifest = json.loads(man_path.read_text(encoding="utf-8"))
    except (UnicodeError, ValueError):
        raise ValueError("archive_shard_manifest_invalid") from None
    shards = manifest.get("coldShards") if isinstance(manifest, dict) else None
    if (not isinstance(manifest, dict) or manifest.get("status") != STATUS
            or not isinstance(shards, list) or len(shards) > MAX_SHARDS
            or manifest.get("hotItemCount") != len(hot)):
        raise ValueError("archive_shard_manifest_invalid")
    rows = list(hot)
    seen = set()
    for entry in shards:
        if not isinstance(entry, dict):
            raise ValueError("archive_shard_manifest_invalid")
        name, month, count, digest = (entry.get("file"), entry.get("month"),
                                      entry.get("itemCount"), entry.get("sha256"))
        match = SHARD_FILE.fullmatch(name) if isinstance(name, str) else None
        if (match is None or match.group(1) != month or month in seen
                or type(count) is not int or count < 0
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("archive_shard_manifest_invalid")
        seen.add(month)
        try:
            raw = (root / name).read_bytes()
        except OSError:
            raise ValueError("archive_shard_missing") from None
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("archive_shard_hash_mismatch")
        try:
            doc = json.loads(raw.decode("utf-8"))
        except (UnicodeError, ValueError):
            raise ValueError("archive_shard_invalid_json") from None
        if not isinstance(doc, list) or len(doc) != count:
            raise ValueError("archive_shard_invalid")
        rows.extend(doc)
    if manifest.get("totalItemCount") != len(rows):
        raise ValueError("archive_shard_total_mismatch")
    return rows


def write_split(root, items, now: datetime) -> dict:
    """items(이미 90일로 거르고 정렬한 전체)를 이번 달 archive.json + 지난 달 파일로 나눠 쓴다. 목록을 돌려준다."""
    root = Path(root)
    hot_month = now.astimezone(KST).strftime("%Y-%m")
    hot, cold = [], {}
    for x in items:
        month = item_month(x)
        if month is None or month >= hot_month:
            hot.append(x)
        else:
            cold.setdefault(month, []).append(x)
    if len(cold) > MAX_SHARDS:
        raise ValueError("archive_too_many_month_shards")
    entries = []
    (root / SHARD_DIR).mkdir(parents=True, exist_ok=True)
    for month in sorted(cold, reverse=True):
        raw = _dumps(cold[month]).encode("utf-8")
        name = f"{SHARD_DIR}/{month}.json"
        (root / name).write_bytes(raw)
        entries.append({"month": month, "file": name, "itemCount": len(cold[month]),
                        "sha256": hashlib.sha256(raw).hexdigest()})
    (root / ARCHIVE).write_text(_dumps(hot), encoding="utf-8")
    manifest = {"status": STATUS, "hotMonth": hot_month, "hotItemCount": len(hot),
                "totalItemCount": len(items), "coldShards": entries,
                "generatedAt": now.astimezone(KST).isoformat(timespec="seconds")}
    (root / MANIFEST).write_text(_dumps(manifest), encoding="utf-8")
    return manifest


def shard_names(root) -> list:
    """archive_shards.json이 가리키는 달 파일 이름(저장소 기준). 내용 검사는 load_full_archive가 한다."""
    path = Path(root) / MANIFEST
    if not path.exists():
        return []
    manifest = json.loads(path.read_text(encoding="utf-8"))
    shards = manifest.get("coldShards") if isinstance(manifest, dict) else None
    return [x["file"] for x in shards or []
            if isinstance(x, dict) and isinstance(x.get("file"), str) and SHARD_FILE.fullmatch(x["file"])]
