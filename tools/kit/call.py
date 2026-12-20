# call.py 'python expr using await' : evaluates it inside check.py's namespace (FK_REPO picks the repo)
import ast, asyncio, sys, os
REPO = os.environ.get('FK_REPO', '/home/claude/first-keep')
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
src = open(REPO + '/tools/check.py', encoding='utf-8').read(); tree = ast.parse(src)
keep = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call))]
ns = {'__name__': 'check', '__file__': REPO + '/tools/check.py'}
exec(compile(ast.Module(body=keep, type_ignores=[]), 'check.py', 'exec'), ns)
exec('async def __c():\n    return ' + sys.argv[1], ns)
print(asyncio.run(ns['__c']()))
