# playthrough.py [seed]: his side played through by taps (P30 item 146, a probe, not a rule). Full stores. One of every building on the Build menus by his town, one of every unit
# a building of his trains; each is picked alone and every button its card shows is tapped (by a click on the button, the menu's own handler), a second of play after each tap.
# Twice: at the age the match begins in, and at the last age (reached by the Age button). Then every research is tapped until none is left, with play between.
# Printed: errors the page threw (with the tap before each), cards whose text holds undefined, NaN or [object, units and researches that never came, taps refused and why (top counts).
import asyncio, json, os, sys, pathlib, collections
REPO = pathlib.Path(os.environ.get('FK_REPO', '/home/claude/first-keep')); sys.path.insert(0, str(REPO / 'tools')); os.chdir(REPO / 'tools')
import run
SEED = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 7
FREEZE = bool(os.environ.get('PT_FREEZE')); FROZEN = []
SETUP = r"""(() => { const S = fromBook('screen'), n = fk.N, h = fk.seatOf(0), i0 = h.i, j0 = h.j; fk.fog(false);
  window.PT = { bad: [], taps: 0, last: '', skip: ['newgame', 'bookreset', 'sharelog', 'copylog', 'speed', 'pause', 'resume', 'savenow', 'start', 'new', 'mdaily', 'mscen', 'mland', 'mrule', 'opt', 'scrap', 'scrapAll', 'close'] };
  PT.rich = () => { for (const y in SIDES[0].store) SIDES[0].store[y] = 99999; };
  PT.codes = [...new Set([...Object.values(S.tabs).flat(), ...Object.values(S.fromCard).flat()])];
  PT.raise = () => { const got = [], none = []; for (const code of PT.codes) { if (fk.blds().some((t) => t.side === 0 && t.code === code)) continue; let b = null; for (let d = 3; d < 40 && !b; d++) for (let a = 0; a < 16 && !b; a++) b = fk.build(code, Math.round(i0 + d * 2 * Math.cos(a * Math.PI / 8)), Math.round(j0 + d * 2 * Math.sin(a * Math.PI / 8)), fk.SIDES[0].col); if (b) { b.done = 1; b.hp = b.hpMax = fk.stat(code, 0, 'hp') || 1; got.push(code); } else none.push(code); } return [got.length, none]; };
  PT.men = () => { const got = [], none = []; const all = new Set(); for (const t of fk.blds()) if (t.side === 0) for (const c of fk.trains(t.code, 0) || []) all.add(c); for (const c of all) { if (units.some((u) => u.side === 0 && u.code === c)) continue; let u = null; try { const q = fk.freeBy((j0 + 6) * n + i0 + 6, { code: c, side: 0 }, true); u = q != null && q >= 0 ? fk.spawn(c, 0, q, fk.rng) : null; } catch (e) { none.push(c + ': ' + String(e).slice(0, 80)); continue; } (u ? got : none).push(c); } return [got.length, none, [...all]]; };
  PT.subjects = () => { const B = new Map(), U = new Map(); for (const t of fk.blds()) if (t.side === 0 && !B.has(t.code)) B.set(t.code, t); for (const u of units) if (u.side === 0 && !u.gone && u.hp > 0 && !U.has(u.code)) U.set(u.code, u); return [...B.values(), ...U.values()]; };
  PT.home = () => { for (let n = 0; n < 8; n++) { const e = [...document.querySelectorAll('[data-v^="close|"], [data-v^="back|"], [data-v^="mback|"], [data-v^="mhome|"]')].find((x) => x.offsetWidth); if (!e) break; e.click(); } };
  PT.pick = (t) => { PT.home(); fk.select(t ? [t] : []); MENU.S.tab = null; MENU.render(true); };
  PT.houses = (k) => { let m = 0; for (let d = 14; d < 60 && m < k; d++) for (let a = 0; a < 24 && m < k; a++) { const b = fk.build('BR1', Math.round(i0 + d * 2 * Math.cos(a * Math.PI / 12)), Math.round(j0 + d * 2 * Math.sin(a * Math.PI / 12)), fk.SIDES[0].col); if (b) { b.done = 1; b.hp = b.hpMax = fk.stat('BR1', 0, 'hp') || 1; m++; } } return m; };
  PT.canary = () => { let b = fk.blds().find((t) => t.side === 0 && t.done >= 1 && (t.q || []).length && !fk.SH[t.q[0]]); if (!b) { PT.rich(); const T = BOOKS.tech, S = SIDES[0]; for (const c of Object.keys(T)) { if (T[c].value.given || S.techs.has(c) || T[c].value.people || /^elite_/.test(T[c].key) || T[c].value.at === 'BP9') continue; const at = fk.blds().find((t) => t.side === 0 && t.code === T[c].value.at && t.done >= 1); if (!at) continue; const sel = fk.picked(); fk.select([at]); const ok = !MENU.VERBS.research.whyNot(c) && MENU.act('research', c) !== false && (at.q || []).length; fk.select(sel); if (ok) { b = at; break; } } } PT.can = b ? [b, b.q[0], b.qt] : null; return b ? [b.code, String(b.q[0]), b.qt] : null; };
  PT.froze = () => { const c = PT.can; if (!c) return null; const [b, q, qt] = c; return b.q && b.q[0] === q && b.qt === qt ? [b.code, String(q), qt, b.done, b.stall || null, !!b.board, b.gone || null] : null; };
  PT.lines = () => fk.blds().filter((t) => t.side === 0 && (t.q || []).length).map((t) => [t.code, t.q.length, t.q[0]]);
  PT.vs = () => [...new Set([...document.querySelectorAll('[data-v]')].filter((e) => e.offsetWidth && !PT.skip.includes(e.dataset.v.split('|')[0])).map((e) => e.dataset.v))];
  PT.text = (ctx, v) => { const txt = document.body.innerText || '', m = txt.match(/.{0,50}(undefined|NaN|\[object|Infinity).{0,50}/); if (m) PT.bad.push([ctx, v, 'text', m[0].replace(/\s+/g, ' ')]); };
  PT.tap = (ctx, v) => { const e = document.querySelector(`[data-v="${CSS.escape(v)}"]`); if (!e || !e.offsetWidth) return false; PT.last = ctx + ' / ' + v; try { e.click(); PT.taps++; } catch (x) { PT.bad.push([ctx, v, 'threw', String(x).slice(0, 200)]); } PT.text(ctx, v); return true; };
  return [PT.codes.length, i0, j0]; })()"""
async def tap_all(pg, label, errs):
    """Each subject picked alone; each button its card shows tapped, the subject picked again before each tap; then nothing picked and the bar's own buttons."""
    subs = await pg.evaluate("PT.subjects().map((t) => t.code)"); done = 0
    for n, code in enumerate(subs + [None]):
        ctx = f'{label} {code or "nothing picked"}'
        pick = f"PT.pick(PT.subjects()[{n}])" if code else "PT.pick(null)"
        await pg.evaluate("PT.rich()"); await pg.evaluate(pick); vs = await pg.evaluate("PT.vs()")
        await pg.evaluate(f"PT.text({json.dumps(ctx)}, 'card')")
        for v in vs:
            before = len(pg.errors)
            try:
                await pg.evaluate(pick); ok = await pg.evaluate(f"PT.tap({json.dumps(ctx)}, {json.dumps(v)})")
                if ok: done += 1; await run.step(pg, 0.5)
                if FREEZE and not FROZEN:
                    await pg.evaluate("PT.canary()"); await run.step(pg, 0.5); fz = await pg.evaluate("PT.froze()")
                    if fz: FROZEN.append([ctx, v, fz]); print('   FROZEN after', ctx, '|', v, '|', fz, 'paused', await pg.evaluate("[fk.paused(), Object.keys(MENU.S).filter((k) => MENU.S[k] && typeof MENU.S[k] !== 'function').join(' ')]"), 'buttons now', (await pg.evaluate("PT.vs()"))[:30], 'faults', json.dumps(await pg.evaluate("fk.faults().map((f) => [f.n, f.line])"))[:600], flush=True)
                # a second layer: whatever the tap opened (a sheet, a list), its buttons are tapped once each too
                if ok:
                    for w in [x for x in await pg.evaluate("PT.vs()") if x not in vs][:40]:
                        b2 = len(pg.errors)
                        if await pg.evaluate(f"PT.tap({json.dumps(ctx + ' / ' + v)}, {json.dumps(w)})"): done += 1; await run.step(pg, 0.2)
                        for e in pg.errors[b2:]: errs.append([ctx + ' / ' + v, w, e[:260]])
                        await pg.evaluate(pick); await pg.evaluate(f"PT.tap({json.dumps(ctx)}, {json.dumps(v)})")
            except Exception as e: errs.append([ctx, v, 'probe: ' + str(e)[:200]])
            for e in pg.errors[before:]: errs.append([ctx, v, e[:260]])
            del pg.errors[before:]
            await pg.evaluate("MENU.act('back'); MENU.S.tab = null;") if False else None
    return len(subs), done
async def tech():
    """A fresh match: every building, forty houses, full stores; each round the Age button and every research that can be begun are tapped, and one of each unit a building trains; play between."""
    errs = []
    async with run.game(SEED, root=REPO, setup=('Normal',), test=True) as pg:
        pg.meant = True; await run.step(pg, 2); await pg.evaluate(SETUP); print('raised', await pg.evaluate("[PT.raise(), PT.houses(40)]"), flush=True)
        r = None
        for rnd in range(int(os.environ.get('PT_ROUNDS', '120'))):
            r = await pg.evaluate("""(() => { PT.rich(); PT.pick(null); const T = BOOKS.tech, S = SIDES[0]; let aged = false; if (ECON.ageCost(0) && !S.aging) aged = MENU.act('ageUp') !== false;
              const todo = Object.keys(T).filter((c) => !T[c].value.given && !S.techs.has(c)); let ok = 0, queued = 0; const why = {}; for (const c of todo) { if (ECON.queuedAt(0, c)) { queued++; continue; } const at = fk.blds().find((t) => t.side === 0 && t.code === T[c].value.at); if (!at) { why[T[c].key] = 'no ' + T[c].value.at; continue; } fk.select([at]); const w = MENU.VERBS.research.whyNot(c); if (w) { why[T[c].key] = String(w).replace(/<[^>]+>/g, '').slice(0, 60); continue; } if (MENU.act('research', c) !== false) ok++; else why[T[c].key] = 'refused'; }
              let tr = 0; const had = new Set(units.filter((u) => u.side === 0).map((u) => u.code)), noU = {}; for (const b of fk.blds()) if (b.side === 0 && b.done >= 1) for (const c of (fk.trains(b.code, 0) || []).filter((x) => fk.aged(x, 0))) { if (had.has(c) || (b.q || []).includes(c)) continue; fk.select([b]); const w = MENU.VERBS.train.whyNot(c, b); if (w) { noU[c] = String(w).replace(/<[^>]+>/g, '').slice(0, 50); continue; } if (MENU.act('train', c, b) !== false) { tr++; had.add(c); } }
              return { left: todo.length, queued, begun: ok, aged, age: S.age, aging: Math.round(S.aging || 0), t: Math.round(K.t), why, trained: tr, noU, people: units.filter((u) => u.side === 0).length }; })()""")
            if rnd % 8 == 0 or not r['left']: print('  round', rnd, {k: r[k] for k in ('left', 'queued', 'begun', 'aged', 'age', 'aging', 't', 'trained', 'people')}, flush=True)
            for e in pg.errors: errs.append(['tech round ' + str(rnd), '', e[:260]])
            pg.errors.clear()
            if not r['left'] and not await pg.evaluate("!!ECON.ageCost(0)"): break
            await run.step(pg, 90)
        print('faults', json.dumps(await pg.evaluate("fk.faults().map((f) => [f.n, f.line])"))[:1500], flush=True)
        if os.environ.get('PT_ODD'):
            print('odd:', json.dumps(await pg.evaluate("""(() => { PT.rich(); const T = BOOKS.tech, S = SIDES[0], out = []; for (const c of Object.keys(T).filter((c) => !T[c].value.given && !S.techs.has(c))) { const at = fk.blds().find((t) => t.side === 0 && t.code === T[c].value.at); if (!at) continue; fk.select([at]); if (MENU.VERBS.research.whyNot(c)) continue; const q0 = (at.q || []).length, r1 = MENU.act('research', c), q1 = (at.q || []).length, m1 = MENU.mail[0] && MENU.mail[0].text, r2 = MENU.act('research', c), q2 = (at.q || []).length; out.push([T[c].key, T[c].value.at, T[c].value.age, T[c].value.need || null, [q0, q1, q2], [r1, r2], String(m1 || '').slice(0, 70), !!ECON.queuedAt(0, c), fk.stat(at.code, 0, 'queue')]); } return out; })()"""))[:5000], flush=True)
            print('faults after', json.dumps(await pg.evaluate("fk.faults().map((f) => [f.n, f.line])"))[:1500], flush=True)
        print('left at the end:', r['left'], 'why:', json.dumps(r['why'])[:2500]); print('units not trained, why:', json.dumps(r['noU'])[:800])
        m = await pg.evaluate("(() => { const all = new Set(); for (const t of fk.blds()) if (t.side === 0) for (const c of fk.trains(t.code, 0) || []) all.add(c); const had = new Set(units.filter((u) => u.side === 0).map((u) => u.code)); return [...all].filter((c) => !had.has(c)); })()"); print('units never seen on his side:', m)
        await pg.evaluate("PT.pick(null)"); print('then every card again, subjects, taps:', await tap_all(pg, 'all learned', errs), 'bad', json.dumps(await pg.evaluate("PT.bad"))[:3000], flush=True)
    seen = collections.OrderedDict()
    for c, v, e in errs: seen.setdefault(e[:120], [0, c, v])[0] += 1
    print('errors:', len(errs), 'kinds:', len(seen))
    for e, (n, c, v) in seen.items(): print('  ', n, '|', c, '|', v, '|', e)
async def main():
    if 'tech' in sys.argv: return await tech()
    errs = []
    async with run.game(SEED, root=REPO, setup=('Normal',), test=True) as pg:
        pg.meant = True; await run.step(pg, 2)
        print('set', await pg.evaluate(SETUP), flush=True)
        for label in ('first age', 'last age'):
            if label == 'last age':
                print('houses raised', await pg.evaluate("PT.houses(40)"), 'lines before the wait', json.dumps(await pg.evaluate("PT.lines()"))[:600], flush=True)
                for _ in range(40):
                    await pg.evaluate("PT.rich()"); await run.step(pg, 30)
                    if not await pg.evaluate("PT.lines().length"): break
                print('lines after the wait', json.dumps(await pg.evaluate("PT.lines()"))[:600], 'people', await pg.evaluate("units.filter((u) => u.side === 0).length"), flush=True)
                for _ in range(12):
                    await pg.evaluate("PT.rich(); PT.pick(null); if (ECON.ageCost(0) && !SIDES[0].aging) MENU.act('ageUp');"); await run.step(pg, 30)
                    for _ in range(20):
                        if not await pg.evaluate("SIDES[0].aging > 0"): break
                        await run.step(pg, 20)
                    if not await pg.evaluate("!!ECON.ageCost(0)"): break
                print('age now', await pg.evaluate("[SIDES[0].age, !!ECON.ageCost(0), K.t | 0, String(MENU.VERBS.ageUp.whyNot() || '').replace(/<[^>]+>/g, '')]"), flush=True)
            print(label, 'buildings [raised, could not]:', await pg.evaluate("PT.raise()"), flush=True)
            await run.step(pg, 1); m = await pg.evaluate("PT.men()"); print(label, 'units [spawned, could not]:', m[:2], 'trainable', len(m[2]), flush=True)
            await run.step(pg, 1); print(label, 'subjects, taps:', await tap_all(pg, label, errs), flush=True)
            print(label, 'faults', json.dumps(await pg.evaluate("fk.faults().map((f) => [f.n, f.line])"))[:1200], flush=True)
            if FREEZE: return
        # every research, by its tile: tapped until none is left to tap, play between
        left = []
        for rnd in range(60):
            r = await pg.evaluate("""(() => { PT.rich(); const T = BOOKS.tech, S = SIDES[0], todo = Object.keys(T).filter((c) => !T[c].value.given && !S.techs.has(c)); let ok = 0; const why = {}; for (const c of todo) { if (ECON.queuedAt(0, c)) continue; const at = fk.blds().find((t) => t.side === 0 && t.code === T[c].value.at); if (!at) { why[T[c].key] = 'no ' + T[c].value.at; continue; } fk.select([at]); const w = MENU.VERBS.research.whyNot(c); if (w) { why[T[c].key] = String(w).replace(/<[^>]+>/g, '').slice(0, 60); continue; } if (MENU.act('research', c) !== false) ok++; } return [todo.length, ok, why]; })()""")
            left = r
            if rnd % 5 == 0: print('  research round', rnd, 'left', r[0], 'begun', r[1], 'lines', json.dumps(await pg.evaluate("PT.lines()"))[:300], flush=True)
            if not r[0]: break
            await run.step(pg, 90)
            for e in pg.errors: errs.append(['research round ' + str(rnd), '', e[:260]])
            pg.errors.clear()
        print('researches left after the rounds:', left[0], json.dumps(left[2])[:1500], flush=True)
        m = await pg.evaluate("PT.men()"); print('units at the end [spawned now, could not]:', m[:2], flush=True)
        await run.step(pg, 1); print('all learned, subjects, taps:', await tap_all(pg, 'all learned', errs), flush=True)
        print('taps', await pg.evaluate("PT.taps"), 'bad', json.dumps(await pg.evaluate("PT.bad"))[:6000], flush=True)
        no = await pg.evaluate("MENU.log.no"); print('refused (top):', sorted(no.items(), key=lambda x: -x[1])[:25], flush=True)
    seen = collections.OrderedDict()
    for c, v, e in errs: seen.setdefault(e[:120], [0, c, v])[0] += 1
    print('errors:', len(errs), 'kinds:', len(seen))
    for e, (n, c, v) in seen.items(): print('  ', n, '|', c, '|', v, '|', e)
asyncio.run(main())
