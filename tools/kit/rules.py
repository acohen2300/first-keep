# rules.py "first line's words" "last line's words": runs only those lines of the whole check's game rules (the tests they call and their rules), printing each rule
import ast, asyncio, json, sys, os, textwrap
REPO = os.environ.get('FK_REPO', '/home/claude/first-keep')
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
src = open(REPO + '/tools/check.py', encoding='utf-8').read(); tree = ast.parse(src)
keep = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and getattr(n.value.func, 'id', getattr(n.value.func, 'attr', '')) in ('check_rules', 'check_books', 'run', 'print', 'exit'))]
ns = {'__name__': 'check', '__file__': REPO + '/tools/check.py'}
exec(compile(ast.Module(body=keep, type_ignores=[]), 'check.py', 'exec'), ns)
L = src.split('\n'); a = next(i for i, l in enumerate(L) if sys.argv[1] in l and l.startswith('    ')); b = next(i for i, l in enumerate(L) if i >= a and sys.argv[2] in l)
body = '\n'.join(L[a:b + 1]); bad = []
def rule(name, ok, detail=''):
    print(('ok    ' if ok else 'FAIL  ') + name[:150] + ('' if ok else '\n      ' + str(detail)[:1800])); bad.append(name) if not ok else None
ns['rule'] = rule
code = 'async def __part():\n' + textwrap.indent(textwrap.dedent(body), '    ') + '\n'
exec(compile(code, 'part', 'exec'), ns); asyncio.run(ns['__part']()); print('FAILED %d' % len(bad) if bad else 'ALL OK')
