# prof5.py START SPAN [build] [army] [walls]: his v199 seed (905012138, rivers, Rival). Pass 1: time every step from START minutes for SPAN minutes, keep those over LIMIT ms.
# Pass 2: the same match again (the game is the same step for step), a CPU profile taken of each of the slowest TOP steps alone: where that step's time went, by function.
import asyncio, json, os, sys, time, pathlib, collections
REPO = pathlib.Path(os.environ.get('FK_REPO', '/home/claude/first-keep')); sys.path.insert(0, str(REPO / 'tools'))
import run
SEED = int(os.environ.get('P5_SEED', '905012138')); MAP = os.environ.get('P5_MAP', 'rivers')
SET = {"diff": 0, "len": 0, "scen": 0, "map": 0, "tension": 0, "daily": 0, "fog": 1, "civ": 0, "rival": True}
LIMIT = float(os.environ.get('P5_LIMIT', '30')); TOP = int(os.environ.get('P5_TOP', '6'))
src = open('/home/claude/prof/prof4.py').read()
def grab(name): 
    i = src.index(name + ' = r"""'); j = src.index('"""', i + len(name) + 7); return src[i + len(name) + 7:j]
BUILD, ARMY, MARCH = grab('BUILD'), grab('ARMY'), grab('MARCH')
WALL = "(() => { const W = fk.blds().filter((b) => /^BW/.test(b.code) && b.side !== 0 && b.done >= 1); if (W.length) { const w = W[Math.floor(fk.rng() * W.length)]; WAR.die(w, null, 'test'); } })()"
ONE = "(() => { const t0 = performance.now(); sim(1 / D.step.hz); return performance.now() - t0; })()"
MANY = "(n) => { const DT = 1 / D.step.hz, out = []; for (let i = 0; i < n; i++) { const t0 = performance.now(); sim(DT); const d = performance.now() - t0; out.push(Math.round(d * 10) / 10); } return out; }"
async def play(opts, start, span, slow=None):
    found = []; profs = []
    async with run.game(SEED, root=REPO, begin=False) as pg:
        await pg.evaluate("(o) => Object.assign(MENU.S.opt, o)", SET)
        await pg.locator('button:has-text("Start")').first.tap()
        await pg.evaluate(f"fk.reset({SEED}, '{MAP}'); fk.pause(true);")
        await run.step(pg, start * 60)
        if 'army' in opts: await pg.evaluate(ARMY)
        if 'build' in opts: await pg.evaluate(BUILD)
        cdp = None
        if slow is not None:
            cdp = await pg.context.new_cdp_session(pg); await cdp.send('Profiler.enable'); await cdp.send('Profiler.setSamplingInterval', {'interval': 100})
        n = 0
        for s in range(int(span * 6)):
            if 'army' in opts: await pg.evaluate(MARCH, 19 if s % 2 else 130)
            if 'walls' in opts: await pg.evaluate(WALL)
            if slow is None:
                ts = await pg.evaluate(MANY, 300)
                for i, d in enumerate(ts):
                    if d > LIMIT: found.append([n + i, d])
                n += 300
            else:
                here = sorted(x for x in slow if n <= x < n + 300); at = n
                for x in here:
                    if x > at: await pg.evaluate(MANY, x - at)
                    await cdp.send('Profiler.start'); d = await pg.evaluate(ONE); prof = (await cdp.send('Profiler.stop'))['profile']; profs.append([x, round(d, 1), prof]); at = x + 1
                if at < n + 300: await pg.evaluate(MANY, n + 300 - at)
                n += 300
        return found, profs, pg.errors[:2]
def tops(prof, k=14):
    nodes = {n['id']: n for n in prof['nodes']}; self_us = collections.Counter()
    for sid, d in zip(prof['samples'], prof['timeDeltas']): self_us[sid] += d
    parent = {}
    for n in prof['nodes']:
        for c in n.get('children', []): parent[c] = n['id']
    incl = collections.Counter(); selfc = collections.Counter()
    for nid, us in self_us.items():
        seen = set(); q = nid; first = True
        while q is not None:
            cf = nodes[q]['callFrame']; key = (cf['url'].split('/')[-1].split('?')[0][:12], cf['functionName'] or '(anon)', cf['lineNumber'] + 1, cf['columnNumber'] + 1)
            if first: selfc[key] += us; first = False
            if key not in seen: incl[key] += us; seen.add(key)
            q = parent.get(q)
    skip = ('(root)', '(program)', 'evaluate', '(anon)')
    return [[*k_, round(v / 1000, 1)] for k_, v in incl.most_common(60) if k_[1] not in ('(root)',)][:k], [[*k_, round(v / 1000, 1)] for k_, v in selfc.most_common(8)]
async def main():
    start, span = float(sys.argv[1]), float(sys.argv[2]); opts = set(sys.argv[3:])
    found, _, e = await play(opts, start, span)
    found.sort(key=lambda x: -x[1]); print('pass 1: steps over', LIMIT, 'ms:', len(found), 'worst', found[:12], e, flush=True)
    slow = [x[0] for x in found[:TOP]]
    if not slow: return
    _, profs, e = await play(opts, start, span, slow)
    for x, d, prof in profs:
        inc, sf = tops(prof); print(f'== step {x}: {d} ms (pass 1: {dict((a, b) for a, b in found).get(x)})'); 
        for r in inc: print('   incl', r)
        for r in sf: print('   self', r)
asyncio.run(main())
