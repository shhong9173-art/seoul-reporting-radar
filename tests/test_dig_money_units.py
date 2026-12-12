"""파볼 것(investigation_radar.py): 기사에 실린 금액은 표기가 달라도 '공시 미보도 숫자'로 내지 않는다(12-13)."""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(tmp_path, article_title, numbers=("9,017억원", "2,725억원")):
    now = datetime.now(timezone.utc)
    news = [
        {"title": article_title, "summary": "", "companies": ["한화솔루션"], "category": "화학·소재",
         "published": (now - timedelta(days=1)).isoformat(), "sourceName": "가매체"},
        {"title": "한화솔루션, 여수 공장 증설 투자 검토", "summary": "", "companies": ["한화솔루션"], "category": "화학·소재",
         "published": (now - timedelta(days=2)).isoformat(), "sourceName": "나매체"},
    ]
    numeric = {"items": [{"corpName": "한화솔루션", "reportName": "영업양수결정",
                          "numbers": list(numbers)}]}
    (tmp_path / "data.json").write_text(json.dumps(news, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "dart_numeric.json").write_text(json.dumps(numeric, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "investigation_radar.py")], cwd=tmp_path, check=True, capture_output=True)
    out = json.loads((tmp_path / "dig_today.json").read_text(encoding="utf-8"))["items"]
    return [x for x in out if x["kind"] == "공시 미보도 숫자"]


def test_amounts_already_in_articles_in_other_notation_are_not_fresh(tmp_path):
    # 고치기 전: '9017억'·'2천725억'·'0.9017조'는 '9,017억원'·'2,725억원'과 다른 글자라 둘 다 '미보도'
    assert run(tmp_path, "한화솔루션, 여천NCC 영업 9017억에 양수…2천725억 계약") == []
    assert run(tmp_path, "한화솔루션 0.9017조 원 양수 계약, 2,725억 원 추가") == []


def test_really_unreported_amounts_still_surface(tmp_path):
    hits = run(tmp_path, "한화솔루션, 여천NCC 영업 양수 계약 8천억 규모")
    assert len(hits) == 1
    assert hits[0]["numbers"] == ["9,017억원", "2,725억원"]


def test_million_won_table_amount_matches_eok_in_article(tmp_path):
    # 공시 표의 '15,000백만원'은 기사 '150억'과 같은 돈
    assert run(tmp_path, "한화솔루션, 여수 공장 150억 투입…2,725억 계약", numbers=("15,000백만원", "2,725억원")) == []
