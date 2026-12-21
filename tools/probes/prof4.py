# His v199 seed (905012138, rivers, Rival on), from START minutes: with 'build', sixteen of his villagers lay a wall line of sixty pieces as he did from minute 20; which global functions make the slow steps.
import asyncio, json, os, sys, time, pathlib
REPO = pathlib.Path(os.environ.get('FK_REPO', '/home/claude/first-keep'))
sys.path.insert(0, str(REPO / 'tools'))
import run
SEED = 905012138
SET = {"diff": 0, "len": 0, "scen": 0, "map": 0, "tension": 0, "daily": 0, "fog": 1, "civ": 0, "rival": True}
NAMES = ['searchPath', 'reach', 'regions', 'waters', 'apart', 'opened', 'findPath']
INSTR = r"""((names) => { const P = window.PROF = { acc: {}, steps: [] };
  for (const n of names) { const f = window[n] || eval(n); if (typeof f !== 'function') continue; const w = function (...a) { const t0 = performance.now(); try { return f.apply(this, a); } finally { const e = P.acc[n] || (P.acc[n] = [0, 0, 0]); const dt = performance.now() - t0; e[0]++; e[1] += dt; if (dt > e[2]) e[2] = dt; } }; eval(n + ' = w'); }
  const S0 = FK.safe; FK.safe = function (f, ...a) { const t0 = performance.now(); try { return S0(f, ...a); } finally { const k = 'safe:' + (f.name || 'anon'), e = P.acc[k] || (P.acc[k] = [0, 0, 0]); const dt = performance.now() - t0; e[0]++; e[1] += dt; if (dt > e[2]) e[2] = dt; } };
  HOOK.tick.forEach((f, i) => { const k = 'tick' + i; HOOK.tick[i] = function (...a) { const t0 = performance.now(); try { return f(...a); } finally { const e = P.acc[k] || (P.acc[k] = [0, 0, 0]); const dt = performance.now() - t0; e[0]++; e[1] += dt; if (dt > e[2]) e[2] = dt; } }; });
  return Object.keys(P.acc).length; })"""
STEP = r"""(secs) => { const DT = 1 / D.step.hz, P = PROF; let worst = 0; for (let n = Math.round(secs / DT); n > 0; n--) { const before = Object.fromEntries(Object.entries(P.acc).map(([k, e]) => [k, e[1]])); const t0 = performance.now(); sim(DT); const dt = performance.now() - t0; if (dt > worst) worst = dt;
  if (dt > 30) { const parts = Object.entries(P.acc).map(([k, e]) => [k, Math.round(e[1] - (before[k] || 0))]).filter(([, v]) => v >= 3).sort((a, b) => b[1] - a[1]); P.steps.push([Math.round(fk.K.t * 10) / 10, Math.round(dt), parts, WALKV]); } } return Math.round(worst); }"""
BUILD = r"""(() => { const S = fk.SIDES[0]; for (const y of Object.keys(S.store)) S.store[y] = 99999; const h = fk.seatOf(0), N = fk.N; const V = ECON.villagersOf(0).filter((v) => !v.inside).slice(0, 16); const cells = []; for (let d = -30; d < 30; d++) { const i = h.i + d, j = h.j + 14; if (i > 1 && i < N - 2) cells.push(j * N + i); } const r = ECON.lay(0, 'BW1', cells); const sites = fk.blds().filter((b) => b.side === 0 && b.code === 'BW1' && b.done < 1); V.forEach((u, n) => { const L = sites.slice(n % 4 * 15).concat(sites.slice(0, n % 4 * 15)); if (L.length) { ECON.buildAt(u, L[0]); u.sites = L.slice(1); } }); return [V.length, r && r.built, sites.length]; })()"""
ARMY = r"""(() => { const h = fk.seatOf(0), S = fk.SIDES[0]; for (const y of Object.keys(S.store)) S.store[y] = 99999; const codes = ['UM2', 'UM2', 'UM1', 'UM6', 'UM10']; const A = []; for (let i = 0; i < 130; i++) { const u = fk.spawn(codes[i % codes.length], 0, fk.tileAt(h.bx + ((i % 13) - 6) * D.tile, h.by + (Math.floor(i / 13) + 4) * D.tile), fk.rng); if (u) A.push(u); } window.ARMY = A; return A.length; })()"""
MARCH = r"""((n) => { const h = fk.seatOf(0), A = (window.ARMY || []).filter((u) => !u.gone && u.hp > 0).slice(0, n); if (!A.length) return 0; const a = fk.rng() * Math.PI * 2, r = 25 + fk.rng() * 30, k = fk.tileAt(h.bx + Math.cos(a) * r * D.tile, h.by + Math.sin(a) * r * D.tile); WAR.order(A, null, k); return A.length; })"""
async def main():
    start, span = float(sys.argv[1]), float(sys.argv[2]); opts = set(sys.argv[3:])
    async with run.game(SEED, root=REPO, begin=False) as pg:
        await pg.evaluate("(o) => Object.assign(MENU.S.opt, o)", SET)
        await pg.locator('button:has-text("Start")').first.tap()
        await pg.evaluate(f"fk.reset({SEED}, 'rivers'); fk.pause(true);")
        await run.step(pg, start * 60)
        print('wrapped', await pg.evaluate(INSTR, NAMES), 'N', await pg.evaluate('fk.N'), flush=True)
        if 'army' in opts: print('army', await pg.evaluate(ARMY), flush=True)
        if 'build' in opts: print('build', await pg.evaluate(BUILD), flush=True)
        for s in range(int(span * 6)):
            if 'army' in opts: await pg.evaluate(MARCH, 19 if s % 2 else 130)
            if 'walls' in opts:
                await pg.evaluate("(() => { const W = fk.blds().filter((b) => /^BW/.test(b.code) && b.side !== 0 && b.done >= 1); if (W.length) { const w = W[Math.floor(fk.rng() * W.length)]; WAR.die(w, null, 'test'); } })()")
            worst = await pg.evaluate(STEP, 10)
        acc = await pg.evaluate("PROF.acc"); steps = await pg.evaluate("PROF.steps")
        tag = '_'.join(sorted(opts)) or 'plain'
        pathlib.Path(f'/home/claude/prof/p4_{tag}.json').write_text(json.dumps({'acc': acc, 'steps': steps}))
        print('slow steps', len(steps), 'errors', pg.errors[:3])
        for k, e in sorted(acc.items(), key=lambda x: -x[1][1])[:16]: print(' ', k, e[0], round(e[1]), round(e[2]))
        for s in sorted(steps, key=lambda s: -s[1])[:14]: print('  step', s)
asyncio.run(main())
