# slowsearch.py START SPAN [build] [army] [walls]: his v199 seed; every path search over LIMIT ms: who, from, goal's near tile, the budget, found or not, tiles opened, ms; and the unit's job
import asyncio, json, os, sys, pathlib
REPO = pathlib.Path(os.environ.get('FK_REPO', '/home/claude/first-keep')); sys.path.insert(0, str(REPO / 'tools'))
import run
exec(open('/home/claude/prof/prof5.py').read().split('ONE = ')[0].split('import run\n', 1)[1])
WRAP = r"""((lim) => { const S0 = searchPath, N = fk.N; window.SLOW = []; window.SALL = [0, 0, 0]; searchPath = function (from, goal, near, most, who) { const t0 = performance.now(), r = S0.apply(this, arguments), d = performance.now() - t0; SALL[0]++; SALL[1] += d; if (!r) SALL[2]++; if (d > lim) SLOW.push({ t: Math.round(K.t), ms: Math.round(d), ok: r ? r.length : null, opened: PF.tried, most, from: [from % N, Math.floor(from / N)], near: near != null ? [near % N, Math.floor(near / N)] : null, gap: near != null ? Math.round(Math.hypot((from % N) - (near % N), Math.floor(from / N) - Math.floor(near / N))) : null, who: who ? [who.code, who.side, who.job, who.then, who.target ? (who.target.code || who.target.kind) : null, who.kind] : null, st: new Error().stack.split('\n').slice(2, 6).map((x) => x.trim().slice(3, 60)) }); return r; }; return 1; })"""
async def main():
    start, span = float(sys.argv[1]), float(sys.argv[2]); opts = set(sys.argv[3:])
    async with run.game(SEED, root=REPO, begin=False) as pg:
        await pg.evaluate("(o) => Object.assign(MENU.S.opt, o)", SET)
        await pg.locator('button:has-text("Start")').first.tap()
        await pg.evaluate(f"fk.reset({SEED}, '{MAP}'); fk.pause(true);")
        await run.step(pg, start * 60)
        if 'army' in opts: await pg.evaluate(ARMY)
        if 'build' in opts: await pg.evaluate(BUILD)
        await pg.evaluate(WRAP, float(os.environ.get('SS_LIMIT', '15')))
        for s in range(int(span * 6)):
            if 'army' in opts: await pg.evaluate(MARCH, 19 if s % 2 else 130)
            if 'walls' in opts: await pg.evaluate(WALL)
            await run.step(pg, 10)
        print('all searches [n, ms, failed]:', await pg.evaluate("SALL.map(Math.round)"), 'season', await pg.evaluate("[K.fds, K.temp, K.snow].map((x) => Math.round(x * 100) / 100)"))
        for r in await pg.evaluate("SLOW"): print(json.dumps(r))
asyncio.run(main())
