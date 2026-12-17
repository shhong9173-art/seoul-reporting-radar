"""전략 변화 레이더(strategic_shift_radar.py): 낱말 신호만으로 '수주 늘자'라고 단정하지 않는다(12-13)."""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_keyword_signals_do_not_claim_orders_rose(tmp_path):
    now = datetime.now(timezone.utc)
    titles = ["현대차, 협력사 납품대금 조기 지급 계약", "현대차, 미래차 전환 8.5조원 투자", "현대차 울산공장 가동 점검",
              "현대차, 원가 부담에 가격 조정", "현대차 자율주행 상용화 시험"]
    data = [{"title": t, "companies": ["현대차"], "category": "완성차", "sourceName": f"매체{i}",
             "published": (now - timedelta(days=i + 1)).isoformat()} for i, t in enumerate(titles)]
    (tmp_path / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    dart = {"items": [{"corpName": "현대차", "reportName": "타법인주식및출자증권취득결정", "published": (now - timedelta(days=2)).isoformat()}]}
    (tmp_path / "dart.json").write_text(json.dumps(dart, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "strategic_shift_radar.py")], cwd=tmp_path, check=True, capture_output=True)
    out = json.loads((tmp_path / "strategic_shifts.json").read_text(encoding="utf-8"))["items"]
    row = next(x for x in out if x["company"] == "현대차")
    assert {"수주", "투자"} <= set(row["signals"])
    # 고치기 전: '현대차, 수주 늘자 투자 확대…생산능력 따라가나' — 수주가 늘었다는 기사는 없다
    assert "수주 늘자" not in row["headline"] and "수주 증가와" not in row["angle"]
    assert row["headline"] == "현대차, 수주·투자 소식 잇따라…생산능력 따라가나"
