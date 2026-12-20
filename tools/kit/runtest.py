# runtest.py NAME [NAME...]: runs single tests of the check and prints what they return, without the whole check
import ast, asyncio, json, sys, os
REPO = os.environ.get('FK_REPO', '/home/claude/first-keep')
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
src = open(REPO + '/tools/check.py', encoding='utf-8').read(); tree = ast.parse(src)
keep = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and getattr(n.value.func, 'id', getattr(n.value.func, 'attr', '')) in ('check_rules', 'check_books', 'run', 'print', 'exit'))]
ns = {'__name__': 'check', '__file__': REPO + '/tools/check.py'}
exec(compile(ast.Module(body=keep, type_ignores=[]), 'check.py', 'exec'), ns)
async def main():
    for name in sys.argv[1:]:
        r = await ns[name]()
        print('==', name); open('/tmp/runtest-' + name + '.json', 'w').write(json.dumps(r, default=str)); print(json.dumps(r, default=str)[:int(os.environ.get('RT_MAX', '6000'))])
asyncio.run(main())
