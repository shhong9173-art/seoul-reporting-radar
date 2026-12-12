"""industry_collector.company_list must not read 'GS' inside 'KCGS'."""
import ast
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TREE=ast.parse((ROOT/"industry_collector.py").read_text(encoding="utf-8"))
NAMES={"company_list","_company_in"}
SCOPE={"re":re}
for node in TREE.body:
    if isinstance(node,ast.Assign) and any(getattr(t,"id",None)=="COMPANIES" for t in node.targets):
        exec(compile(ast.Module([node],[]),"industry_collector.py","exec"),SCOPE)
    if isinstance(node,ast.FunctionDef) and node.name in NAMES:
        exec(compile(ast.Module([node],[]),"industry_collector.py","exec"),SCOPE)
company_list=SCOPE["company_list"]


def test_kcgs_rating_is_not_gs():
    found=company_list("금호석유화학, KCGS 통합 A등급…ESG 경영 성과")
    assert "GS" not in found
    assert found==["금호석유화학"]


def test_real_ascii_names_still_match():
    assert "GS" in company_list("GS, 동해 AI 데이터센터 추진")
    assert {"GS","GS칼텍스"}<=set(company_list("GS칼텍스 여수공장 정기보수"))
    assert "S-OIL" in company_list("S-OIL 샤힌 프로젝트 공정률")
    assert "LS ELECTRIC" in company_list("LS ELECTRIC, 북미 변압기 수주")
    assert "포스코" in company_list("포스코홀딩스 리튬 공장")
