# packtime.py START: his v199 seed at START minutes (army given): the save's packing, part by part, in ms (median of 5)
import asyncio, json, os, sys, pathlib, re
REPO = pathlib.Path(os.environ.get('FK_REPO', '/home/claude/first-keep')); sys.path.insert(0, str(REPO / 'tools'))
import run
exec(open('/home/claude/prof/prof5.py').read().split('ONE = ')[0].split('import run\n', 1)[1])
src = (REPO / 'index.html').read_text(encoding='utf-8'); i = src.index('function pack() {'); j = src.index('function unpack(S)'); body = src[i:j]
body = body.replace('function pack() {', 'function packT() { const M = [performance.now()], mark = () => M.push(performance.now());', 1)
body = body.replace("  S.things = things.map(", "  mark(); S.things = things.map(", 1)
body = body.replace("  for (const [name, a] of Object.entries(ARR()))", "  mark(); for (const [name, a] of Object.entries(ARR()))", 1)
body = body.replace("  if (fire('save', S)) return null;", "  mark(); if (fire('save', S)) return null; mark();", 1)
body = body.replace("  for (const v of Object.values(S)) walk(v);", "  mark(); for (const v of Object.values(S)) walk(v);", 1)
body = body.replace("  return JSON.stringify(S, function", "  mark(); const OUT = JSON.stringify(S, function", 1)
k = body.rindex('}); }'); body = body[:k] + "}); mark(); return { ms: M.slice(1).map((t, n) => Math.round((t - M[n]) * 10) / 10), size: OUT.length, arr: Object.fromEntries(Object.entries(S.arr).map(([n, d]) => [n, d.length])), exp: S.fog.exp.map(([s, a]) => a.length) }; }"
async def main():
    start = float(sys.argv[1])
    async with run.game(SEED, root=REPO, begin=False) as pg:
        await pg.evaluate("(o) => Object.assign(MENU.S.opt, o)", SET)
        await pg.locator('button:has-text("Start")').first.tap()
        await pg.evaluate(f"fk.reset({SEED}, '{MAP}'); fk.pause(true);")
        await run.step(pg, start * 60); await pg.evaluate(ARMY)
        await pg.evaluate("(src) => { window.packT = (0, eval)('(' + src + ')'); return 1; }", body) 
        rs = [await pg.evaluate("packT()") for _ in range(5)]
        print('parts: [open, things, arrays, save hooks, walk-prep, walk, stringify]'); 
        for r in rs: print(r['ms'], r['size'])
        print('arr', rs[0]['arr'], 'exp', rs[0]['exp'], 'things', await pg.evaluate("[things.length, units.length]"))
asyncio.run(main())
