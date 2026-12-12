"""followup_filter: 같은 금액을 다르게 적은 것만으로 '새 숫자'가 되지 않는다(12-13)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(tmp_path, newest_title, older_title):
    items = [
        {"id": "a1", "clusterId": "C", "clusterCount": 3, "published": "2026-12-12T09:00:00+09:00",
         "title": newest_title, "summary": "", "followUp": True, "followScore": 70},
    ] + [
        {"id": f"o{i}", "clusterId": "C", "clusterCount": 3, "published": f"2026-12-11T0{i}:00:00+09:00",
         "title": older_title, "summary": "", "followUp": False}
        for i in (1, 2)
    ]
    (tmp_path / "data.js").write_text("window.ITEMS = " + json.dumps(items, ensure_ascii=False) + ";\n", encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "followup_filter.py")], cwd=tmp_path, check=True, capture_output=True)
    out = json.loads((tmp_path / "data.json").read_text(encoding="utf-8"))
    return next(x for x in out if x["id"] == "a1")["followUp"]


def test_same_amount_written_differently_is_not_a_new_fact(tmp_path):
    # 고치기 전: '8.5조 원'과 '8.5조원', '2천852억'과 '2,852억원'을 다른 숫자로 봐 후속 후보로 남겼다
    assert run(tmp_path, "현대차그룹 8.5조 원 투자", "현대차그룹 8.5조원 투자") is False
    assert run(tmp_path, "현대차그룹 2천852억 투자", "현대차그룹 2,852억원 투자") is False


def test_really_different_amount_still_counts(tmp_path):
    assert run(tmp_path, "현대차그룹 9.5조 원 투자", "현대차그룹 8.5조원 투자") is True
    assert run(tmp_path, "현대차그룹 3천억 투자", "현대차그룹 2,852억원 투자") is True
