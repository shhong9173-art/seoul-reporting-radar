"""생산중단 공시 제목: 중단 분야·사유·매출 비중을 싣고 '사업재편'으로 묻지 않는다(12-13 동국제강 20261211800947)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scoop_scout as scout  # noqa: E402

BLOB = ("동국제강/생산중단/(2026.12.11)생산중단 생산중단 1. 생산중단분야 포항제강소 CS공장 2. 생산중단내역 "
        "생산중단 분야의 매출액(원) 305,422,789,612 최근매출액(원) 3,203,431,341,223 매출액대비(%) 9.53 "
        "대규모법인여부 해당 3. 생산중단내용 포항제강소 CS공장 생산중단 4. 생산중단사유 CS공장 수처리시설 화재로 인한 생산중단 "
        "5. 향후대책 현재 화재사고 경위 및 피해 상황을 확인 중이며 6. 생산중단영향 생산량 감소 7. 생산중단일자 2026-12-11")


def test_halt_title_reads_area_reason_and_share():
    title = scout.dart_title("동국제강", "생산중단", BLOB, [])
    assert title == "동국제강, 포항제강소 CS공장 생산중단…CS공장 수처리시설 화재(매출 대비 9.53%)"
    piped = BLOB.replace(" 2. 생산중단내역", " | 2. 생산중단내역").replace("분야 포항", "분야 | 포항").replace("사유 CS", "사유 | CS").replace(" 5. 향후", " | 5. 향후")
    assert scout.dart_title("동국제강", "생산중단", piped, []) == title
    head = scout.scoop_headline({"title": title}, "사업재편", "동국제강", BLOB, [])
    assert head.endswith("…재개 시점·영향은") and "사업재편" not in head


def test_halt_without_form_fields_and_real_restructuring_unchanged():
    assert scout.dart_title("동국제강", "생산중단", "본문 없음", []) == "동국제강, 생산중단 관련 새 결정"
    assert scout.scoop_headline({"title": "가나화학, 기초소재 사업 매각"}, "사업재편", "가나화학", "", []) == "가나화학, 기초소재 사업 매각…실제 사업재편 내용은"


def test_halt_filing_reads_full_document():
    src = (Path(__file__).resolve().parents[1] / "scoop_scout.py").read_text(encoding="utf-8")
    assert "force_document=contract_report or halt_report" in src
