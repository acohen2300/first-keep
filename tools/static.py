# The check's rules for the code and the books alone, without the game (about 2 s). Used by tools/guard.sh before every commit.
#   python3 tools/static.py      prints each rule, then FAILS: [...] (empty when all pass)
import ast, os, pathlib, sys
REPO = os.environ.get('FK_REPO') or str(pathlib.Path(__file__).resolve().parent.parent)
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
src = open(REPO + '/tools/check.py', encoding='utf-8').read(); tree = ast.parse(src)
keep = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and getattr(n.value.func, 'id', getattr(n.value.func, 'attr', '')) in ('check_rules', 'check_books', 'run', 'print', 'exit'))]
ns = {'__name__': 'check', '__file__': REPO + '/tools/check.py'}
exec(compile(ast.Module(body=keep, type_ignores=[]), 'check.py', 'exec'), ns)
ns['check_rules'](); ns['check_books'](); print('FAILS:', ns['fails'])
