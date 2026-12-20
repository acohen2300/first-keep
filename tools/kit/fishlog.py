import ast, asyncio, sys, os, json
REPO = sys.argv[1]
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
src = open(REPO + '/tools/check.py', encoding='utf-8').read(); tree = ast.parse(src)
keep = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call))]
ns = {'__name__': 'check', '__file__': REPO + '/tools/check.py'}
exec(compile(ast.Module(body=keep, type_ignores=[]), 'check.py', 'exec'), ns)
fn = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'v165_boats'][0]
code = ast.get_source_segment(src, fn)
code = code.split("        o['orders']")[0] + "        return o, []\n"
LOOPLINE = """BR.jobs.add(BU.job + (BU.then && BU.job === 'walk' ? '>' + BU.then : '')); })()")"""
assert LOOPLINE in code
code = code.replace(LOOPLINE, LOOPLINE + """; s = await J(PROBE); print(s) if s != globals().get('_p') else None; globals()['_p'] = s""")
HOOK = """await J("(() => { window.BR ="""
assert HOOK in code
code = code.replace(HOOK, """await J(HOOKJS); """ + HOOK)
ns['PROBE'] = """(() => { const near = units.filter((v) => v.side !== 0 && Math.hypot(v.bx - BU.bx, v.by - BU.by) < 30 * D.tile).map((v) => [v.code, v.side, v.job, v.then, v.target === BU, v.focus === BU, Math.round(Math.hypot(v.bx - BU.bx, v.by - BU.by) / D.tile)]); return JSON.stringify([Math.round(K.t), BU.job, BU.then, BU.target === BR.t, things.includes(BR.t), Math.round(BU.hp), BU.hitT != null ? Math.round(BU.hitT) : null, !!BU.lee, +(BU.bilge || 0).toFixed(2), +(BU.ship || 0).toFixed(3), +BU.load.toFixed(1), BU.ord ? 'ORD' : '', BU.target ? [BU.target.kind, BU.target.k] : null, near, LOG.splice(0)]); })()"""
ns['HOOKJS'] = """(() => { window.LOG = []; FK.on('event', (e, t, a) => { if (t === BU && e !== 'drop.food') LOG.push([Math.round(K.t), e, a && a.code, a && a.side]); }); const bt = ECON.boatTo; ECON.boatTo = function (...A) { if (A[0] === BU) LOG.push(['boatTo', new Error().stack.split('\\n').slice(1, 6).join(' | ')]); return bt.apply(this, A); }; const wo = WAR.order; WAR.order = function (...A) { if (A[0] && A[0].includes && A[0].includes(BU)) LOG.push(['order', A[0].length, new Error().stack.split('\\n').slice(1, 6).join(' | ')]); return wo.apply(this, A); }; })()"""
exec(code, ns)
async def main():
    o, e = await ns['v165_boats']()
    print('round', o['round']); print('launch', o['launch'])
asyncio.run(main())
