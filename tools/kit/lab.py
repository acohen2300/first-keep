# lab.py: the check's staging strings without running the check, plus small helpers for experiments.
import ast, asyncio, json, pathlib, sys
import os
REPO = pathlib.Path(os.environ.get('FK_REPO', '/home/claude/first-keep'))
sys.path.insert(0, str(REPO / 'tools'))
import run
src = (REPO / 'tools' / 'check.py').read_text(encoding='utf-8')
C = {}
for node in ast.parse(src).body:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
        C[node.targets[0].id] = node.value.value
async def start137(pg):
    J = pg.evaluate; await J(C['ARMY134']); await run.step(pg, 2); await J(C['CTL']); await J(C['V135']); await J(C['V137']); return J
