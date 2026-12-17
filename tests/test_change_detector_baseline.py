"""change_detector: 수집이 출렁여 빠졌다 돌아온 기사를 '변화'로 세지 않는다(2026-12-12 운영 18:56 11건·19:35 8건)."""
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(tmp_path, snapshots, items):
    shutil.copy(ROOT / "change_detector.py", tmp_path / "change_detector.py")
    (tmp_path / "changes.json").write_text(json.dumps({"changes": [], "snapshots": snapshots}, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "data.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, "change_detector.py"], cwd=tmp_path, check=True, capture_output=True)
    return json.loads((tmp_path / "changes.json").read_text(encoding="utf-8"))["changes"]


def item(title, minutes=30):
    at = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
    return {"title": title, "category": "철강", "companies": ["가나철강"], "published": at}


def snap(minutes_ago, metrics):
    at = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat()
    return {"at": at, "metrics": metrics, "itemCount": 500}


def test_articles_back_after_a_collection_dip_are_not_a_change(tmp_path):
    full = {"가나철강|철강|투자": {"count": 4, "numbers": ["100억원"]},
            "가나철강|철강|": {"count": 1, "numbers": ["7%"]}}
    snapshots = [snap(60, full), snap(40, full), snap(20, {})]  # 직전 회차만 수집이 빠졌다
    items = [item(f"가나철강 투자 {i} 100억원") for i in range(4)] + [item("가나철강 7% 늘어")]
    # 같은 기업·분류의 다른 신호 묶음에 있던 숫자도 새 숫자가 아니다
    items.append(item("가나철강, 공장 증산…7% 늘어"))
    assert run(tmp_path, snapshots, items) == []


def test_real_increase_and_new_number_still_reported(tmp_path):
    full = {"가나철강|철강|투자": {"count": 4, "numbers": ["100억원"]}}
    snapshots = [snap(60, full), snap(40, full), snap(20, full)]
    items = [item(f"가나철강 투자 {i} 100억원") for i in range(6)] + [item("가나철강 투자 300억원")]
    rows = run(tmp_path, snapshots, items)
    assert [(r["company"], r["signals"], r["delta"], r["newNumbers"]) for r in rows] == [("가나철강", ["투자"], 3, ["300억원"])]
