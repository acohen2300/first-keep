import ast, asyncio, sys, os
REPO = sys.argv[1]
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
src = open(REPO + '/tools/check.py', encoding='utf-8').read(); tree = ast.parse(src)
keep = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call))]
ns = {'__name__': 'check', '__file__': REPO + '/tools/check.py'}
exec(compile(ast.Module(body=keep, type_ignores=[]), 'check.py', 'exec'), ns)
async def main():
    b5, e = await ns['v165_boats']()
    print('round', b5['round']); print('launch', b5['launch']); print('errors', e)
asyncio.run(main())
