# morale.py: the kept seed, paused economy; pairs of groups set 9 tiles apart on open ground, left to fight; for each side: men at start, when the first broke and the share lost by then,
# how many broke within 5 s of the first (the bulk), and who was left at the end (90 s).
import asyncio, json, os, sys, pathlib
REPO = pathlib.Path(os.environ.get('FK_REPO', '/home/claude/first-keep')); sys.path.insert(0, str(REPO / 'tools')); os.chdir(REPO / 'tools')
import run
CASES = [('1 Spearman v 1 Spearman', [['UM1', 1]], [['UM1', 1]]), ('30 Archers v 30 Spearmen', [['UM2', 30]], [['UM1', 30]]), ('30 Archers v 20 Swordsmen', [['UM2', 30]], [['UM6', 20]]), ('30 Archers v 30 Archers', [['UM2', 30]], [['UM2', 30]]),
         ('20 Archers + 10 Spearmen v 30 Spearmen', [['UM2', 20], ['UM1', 10]], [['UM1', 30]]), ('30 Spearmen v 30 Spearmen', [['UM1', 30]], [['UM1', 30]]), ('30 Swordsmen v 30 Spearmen', [['UM6', 30]], [['UM1', 30]]),
         ('30 Archers v 12 Cataphracts', [['UM2', 30]], [['UM3', 12]]), ('15 Archers v 30 Spearmen', [['UM2', 15]], [['UM1', 30]])]
SET = r"""([A, B, FARM]) => { if (!window.MFOG) fk.fog(false); const N = fk.N, T = D.tile, h = fk.seatOf(0); for (const u of units.slice()) if (u.side !== 0 || fk.SH[u.code] && ECON.soldier(u.code)) { fk.vanish(u); } 
  const clear = (i, j) => { for (let y = j - 8; y <= j + 8; y++) for (let x = i - 12; x <= i + 12; x++) if (!fk.walkable(y * N + x) || fk.inWoods(y * N + x)) return false; return true; }; let ci = -1, cj = -1; for (let d = 12; ci < 0 && d < 90; d += 2) for (const [x, y] of [[d, 0], [0, d], [-d, 0], [0, -d], [d, d], [-d, d], [d, -d], [-d, -d]]) if (ci < 0 && clear(h.i + x, h.j + y) && (!FARM || D.players.every((p) => { const q = fk.seatOf(p); return !q || Math.hypot(q.i - h.i - x, q.j - h.j - y) >= FARM; }))) { ci = h.i + x; cj = h.j + y; }
  if (FARM) { ci = -1; cj = -1; let bd = Infinity; for (let j = 14; j < N - 14; j += 4) for (let i = 16; i < N - 16; i += 4) { if (!clear(i, j)) continue; const ds = D.players.map((p) => { const q = fk.seatOf(p); return q ? Math.hypot(q.i - i, q.j - j) : Infinity; }); if (Math.min(...ds) < FARM) continue; const sp = Math.max(...ds.filter(isFinite)) - Math.min(...ds); if (sp < bd) { bd = sp; ci = i; cj = j; } } }
  const put = (L, side, di) => { const out = []; let n = 0; for (const [c, k] of L) for (let i = 0; i < k; i++, n++) { const q = fk.freeBy((cj + (n % 10) - 5) * N + ci + di + Math.sign(di) * Math.floor(n / 10), { code: c, side }, true); out.push(fk.spawn(c, side, q, fk.rng)); } return out; };
  if (window.MSWAP) { window.MB = put(B, 1, -5); window.MA = put(A, 0, 4); } else { window.MA = put(A, 0, -5); window.MB = put(B, 1, 4); } if (window.MORD) { TASKS.length = 0; const mid = (L) => fk.tileAt(L.reduce((o, u) => o + u.bx, 0) / L.length, L.reduce((o, u) => o + u.by, 0) / L.length), ka = mid(MA), kb = mid(MB); window.MSENT = [WAR.attack(0, kb, MA), WAR.attack(1, ka, MB)]; } window.MST = ['UM1', 'UM2'].map((c) => [0, 1].map((sd) => ['hp', 'atk', 'range', 'spd', 'rate', 'sight'].map((k) => fk.stat(c, sd, k)))); window.M0 = K.t; window.MLOG = []; return [ci - h.i, cj - h.j, MA.length, MB.length, MST]; }"""
LOOK = r"""(() => { const st = (L) => { const al = L.filter((u) => !u.gone && u.hp > 0); return [al.length, al.filter((u) => u.job === 'rout' || WAR.broken(u)).length]; }; return [Math.round((K.t - M0) * 10) / 10, ...st(MA), ...st(MB)]; })()"""
async def main():
    only = sys.argv[1:] 
    for name, A, B in CASES:
        if only and not any(o in name for o in only): continue
        async with run.game(7, root=REPO, test=True) as pg:
            await run.step(pg, 2); await pg.evaluate(f"window.MSWAP = {os.environ.get('MOR_SWAP', '0')}; window.MFOG = {os.environ.get('MOR_FOG', '0')}; window.MORD = {os.environ.get('MOR_ORDER', '0')}"); pos = await pg.evaluate(SET, [A, B, int(os.environ.get('MOR_FAR', '0'))]); rows = []
            jobs = []; hps = []
            for n in range(180):
                await run.step(pg, 0.5); rows.append(await pg.evaluate(LOOK))
                if os.environ.get('MOR_HP') and n in (1, 3, 5, 7, 11, 15, 19): hps.append(await pg.evaluate("(() => { const h = (L) => { const al = L.filter((u) => !u.gone && u.hp > 0); return [al.length, Math.round(al.reduce((o, u) => o + u.hp, 0)), Math.round(100 * al.reduce((o, u) => o + (u.fam ?? -1), 0) / (al.length || 1)) / 100, Math.round(100 * al.reduce((o, u) => o + (u.nerve ?? u.heart ?? -1), 0) / (al.length || 1)) / 100]; }; return [Math.round((K.t - M0) * 10) / 10, h(MA), h(MB), fk.SIDES[0].techs.size, fk.SIDES[1].techs.size, MENU.S.opt && MENU.S.opt.diff]; })()"))
                if os.environ.get('MOR_JOBS') and n in (0, 1, 3, 5, 9, 19): jobs.append(await pg.evaluate("(() => { const h = (L) => { const o = {}; for (const u of L) if (!u.gone && u.hp > 0) { const k = u.job + (u.target ? '>' + (u.target.code || u.target.kind) : ''); o[k] = (o[k] || 0) + 1; } return o; }; return [Math.round((K.t - M0) * 10) / 10, h(MA), h(MB)]; })()"))
            if os.environ.get('MOR_HP'): print('   hp', json.dumps(hps)[:1800])
            if jobs: print('   jobs', json.dumps(jobs)[:1500])
            def side(ia, n0):
                fb = next((r for r in rows if r[ia + 1] > 0), None)
                if not fb: return {'start': n0, 'first break': None, 'left': rows[-1][ia]}
                t = fb[0]; within = max(r[ia + 1] for r in rows if t <= r[0] <= t + 5)
                return {'start': n0, 'first break s': t, 'lost by then': round(1 - fb[ia] / n0, 2), 'broke within 5 s': within, 'of alive then': fb[ia], 'left': rows[-1][ia]}
            print(name, 'site', pos[:2], pos[4] if os.environ.get('MOR_ST') else '', '| his:', side(1, pos[2]), '| theirs:', side(3, pos[3]), pg.errors[:1], flush=True)
asyncio.run(main())
