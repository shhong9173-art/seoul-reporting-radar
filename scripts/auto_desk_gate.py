"""Auto Desk(뉴스 수집) push 실행을 할지 — 바뀐 파일이 이 수집이 실제로 쓰는 코드·자료인지로 가른다.

12-01: 레이더 코드 머지마다 이 수집이 돌아(5시간 반에 push 실행 34번, 검색 22개씩) 구글 뉴스가 HTTP 429·503을 냈다
(11:39·14:59·17:10 수집 0건 → 이전 결과 유지). 앞선 문지기(워크플로 셸)는 워커·문서·JS 시험만 바뀐 push를 건너뛰었지만,
이 수집과 상관없는 감시 스크립트(scripts/nbim_votes_watch.py 등)·그 시험·그 자료가 바뀐 push도 수집을 다시 돌렸다.

하는 일: .github/workflows/auto-desk.yml이 부르는 파이썬 파일(python X.py · python scripts/X.py · -p 'test_X.py' ·
heredoc 안 import)에서 시작해 저장소 안 모듈 import를 따라간 닫힘(closure)을 만들고, 그 파일들 글에 이름이 나오는
자료 파일(xxx.json 등)을 모은다. 바뀐 파일이 하나라도 닫힘·자료·뿌리(루트) 파일이면 돈다. 모두 밖이면 건너뛴다.
모르면 돈다(닫힘을 못 만들면·바뀐 목록이 비면).
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "auto-desk.yml"
# 이 수집과 상관없는 것이 확실한 갈래(앞선 셸 문지기와 같음)
NEVER = re.compile(r"^(cloudflare/|docs/|tests/[^/]+\.(mjs|cjs)$|\.github/workflows/|scripts/auto_desk_gate\.py$|tests/test_auto_desk_gate\.py$)")


def entries(workflow_text):
    files = set()
    for m in re.finditer(r"python3?\s+((?:scripts/)?[A-Za-z0-9_]+\.py)", workflow_text):
        files.add(m.group(1))
    for m in re.finditer(r"-p\s+'(test_[A-Za-z0-9_]+\.py)'", workflow_text):
        files.add(f"tests/{m.group(1)}")
    return {f for f in files if (ROOT / f).exists()}


def _resolve(name, here):
    """import 이름 → 저장소 파일(없으면 None). scripts.X, 루트 X, scripts 안에서 sys.path로 부르는 X."""
    parts = name.split(".")
    cands = []
    if parts[0] == "scripts" and len(parts) >= 2:
        cands.append(f"scripts/{parts[1]}.py")
    else:
        cands += [f"{parts[0]}.py", f"scripts/{parts[0]}.py"]
        if here.startswith("scripts/"):
            cands.insert(0, f"scripts/{parts[0]}.py")
    for c in cands:
        if (ROOT / c).exists():
            return c
    return None


def imports_of(rel, text=None):
    text = text if text is not None else (ROOT / rel).read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(text)
    except SyntaxError:
        # 워크플로 heredoc 등 — 줄 단위로 import만 본다
        names = re.findall(r"^\s*(?:from\s+([A-Za-z0-9_.]+)\s+import\s+([A-Za-z0-9_, ]+)|import\s+([A-Za-z0-9_., ]+))", text, re.M)
        out = set()
        for frm, what, imp in names:
            if frm:
                out.add(frm)
                if frm == "scripts":
                    out |= {f"scripts.{w.strip()}" for w in what.split(",") if w.strip()}
            else:
                out |= {w.strip().split(" ")[0] for w in imp.split(",") if w.strip()}
        return out
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            out.add(node.module)
            if node.module == "scripts":
                out |= {f"scripts.{a.name}" for a in node.names}
    return out


def closure(workflow_text):
    todo = list(entries(workflow_text))
    seen = set()
    while todo:
        rel = todo.pop()
        if rel in seen:
            continue
        seen.add(rel)
        for name in imports_of(rel):
            hit = _resolve(name, rel)
            if hit and hit not in seen:
                todo.append(hit)
    for name in imports_of("<workflow>", workflow_text):   # heredoc 안 import
        hit = _resolve(name, "")
        if hit and hit not in seen:
            todo.append(hit)
            # heredoc에서 부른 모듈의 import도 따라간다
            while todo:
                rel = todo.pop()
                if rel in seen:
                    continue
                seen.add(rel)
                for n2 in imports_of(rel):
                    h2 = _resolve(n2, rel)
                    if h2 and h2 not in seen:
                        todo.append(h2)
    return seen


def data_names(files, workflow_text):
    names = set()
    for rel in list(files) + ["<workflow>"]:
        text = workflow_text if rel == "<workflow>" else (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        names |= set(re.findall(r"([A-Za-z0-9_\-]+\.(?:json|txt|csv|yml|yaml|js))", text))
    return names


def decide(changed, workflow_text=None):
    """(돌릴지, 이유). changed: 저장소 기준 경로 목록."""
    changed = [c.strip() for c in changed if c and c.strip()]
    if not changed:
        return True, "바뀐 파일 목록 없음 — 돈다"
    try:
        wf = workflow_text if workflow_text is not None else WORKFLOW.read_text(encoding="utf-8")
        used = closure(wf)
        names = data_names(used, wf)
    except Exception as e:  # noqa: BLE001 — 모르면 돈다
        return True, f"닫힘 계산 실패({type(e).__name__}) — 돈다"
    hits = []
    for c in changed:
        if NEVER.match(c):
            continue
        if "/" not in c or c in used or Path(c).name in names:
            hits.append(c)
    if hits:
        return True, f"수집이 쓰는 파일 {len(hits)}개 바뀜(예: {hits[0]})"
    return False, f"바뀐 {len(changed)}개 모두 수집 밖(수집 코드 {len(used)}개·자료 이름 {len(names)}개 기준)"


def main(argv):
    changed = sys.stdin.read().splitlines() if len(argv) < 2 else argv[1:]
    run, why = decide(changed)
    print(f"::notice title=auto-desk-gate::{'돈다' if run else '건너뜀'} — {why}")
    print("skip=false" if run else "skip=true")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
