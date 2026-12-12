"""파볼 것 거르기(investigation_quality_gate.py): '할 일' 줄의 낱말로 제목 주장을 받치지 않는다(12-13)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def gate(tmp_path, item):
    (tmp_path / "dig_today.json").write_text(json.dumps({"items": [item]}, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "investigation_quality_gate.py")], cwd=tmp_path, check=True, capture_output=True)
    return json.loads((tmp_path / "dig_today.json").read_text(encoding="utf-8"))["items"]


def item(headline, news):
    return {"kind": "공시 미보도 숫자", "company": "한화솔루션", "headline": headline, "score": 99,
            "numbers": ["2,725억원", "9,017억원"], "sources": ["DART", "가매체", "나매체"],
            "lines": ["DART 타법인주식및출자증권취득결정에서 2,725억원, 9,017억원 확인", *news,
                      "공시 숫자를 기존 투자·생산·수주 계획과 대조해 실제 변화인지 확인",
                      "재편 전후 공장·인력·자산 변화를 비교해 실제 사업 전환 여부 확인"]}


def test_todo_line_words_do_not_support_order_growth_claim(tmp_path):
    # 12-12 운영 그대로: 기사는 영업양도·지분 매각뿐인데 '수주 늘자 … 투자'로 나갔다
    news = ["가매체: 한화솔루션, 美 종속회사 1568억원 규모 영업양도 결정…태양광 사업구조 재편 - 가매체",
            "나매체: 한화솔루션, 한화임팩트 지분 7500억원 매각 추진 - 나매체"]
    for head in ("한화솔루션, 공시에 새 2,725억원…사업전략 얼마나 달라졌나", "한화솔루션, 수주 늘자 투자 확대…생산능력 확충이 관건"):
        out = gate(tmp_path, item(head, news))
        assert [x["headline"] for x in out] == ["한화솔루션, 사업재편 본격화…줄이는 사업·키우는 사업은"], head


def test_order_growth_claim_kept_when_articles_say_so(tmp_path):
    news = ["가매체: 한화솔루션, 美 전력사 태양광 모듈 공급계약 수주 잇따라 - 가매체",
            "나매체: 한화솔루션, 美 조지아 공장 증설에 추가 투자 - 나매체"]
    out = gate(tmp_path, item("한화솔루션, 수주 늘자 투자 확대…생산능력 확충이 관건", news))
    assert [x["headline"] for x in out] == ["한화솔루션, 수주 늘자 투자 확대…생산능력 확충이 관건"]
