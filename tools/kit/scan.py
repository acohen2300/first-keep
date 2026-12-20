# scan.py "first line's words" "last line's words": as rules.py, but each statement of the span runs on its own at the
# check's top level (top-level await), so a test that breaks is printed as CRASH and the scan goes on; names it sets are
# kept for the statements after it. FK_REPO picks the checkout.
import ast, asyncio, sys, os, textwrap, inspect
REPO = os.environ.get('FK_REPO', '/home/claude/first-keep')
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
src = open(REPO + '/tools/check.py', encoding='utf-8').read(); tree = ast.parse(src)
keep = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and getattr(n.value.func, 'id', getattr(n.value.func, 'attr', '')) in ('check_rules', 'check_books', 'run', 'print', 'exit'))]
ns = {'__name__': 'check', '__file__': REPO + '/tools/check.py'}
exec(compile(ast.Module(body=keep, type_ignores=[]), 'check.py', 'exec'), ns)
L = src.split('\n'); a = next(i for i, l in enumerate(L) if sys.argv[1] in l and l.startswith('    ')); b = next(i for i, l in enumerate(L) if i >= a and sys.argv[2] in l)
ind = len(L[a]) - len(L[a].lstrip()); body = '\n'.join(l[ind:] if l[:ind].strip() == '' else l for l in L[a:b + 1]); bad = []; crash = []   # a continuation line inside brackets may sit at any indent
def rule(name, ok, detail=''):
    print(('ok    ' if ok else 'FAIL  ') + name[:150] + ('' if ok else '\n      ' + str(detail)[:1500]), flush=True); bad.append(name) if not ok else None
ns['rule'] = rule
async def main():
    for st in ast.parse(body).body:
        seg = ast.get_source_segment(body, st)
        try:
            r = eval(compile(seg, 'part', 'exec', flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT), ns)
            if inspect.iscoroutine(r): await r
        except Exception as e:
            crash.append(seg[:60]); print('CRASH ' + seg[:90].replace('\n', ' ') + '\n      ' + (str(e).split('\n')[0])[:300], flush=True)
    print('FAILED %d, CRASHED %d' % (len(bad), len(crash)), flush=True)
asyncio.run(main())
