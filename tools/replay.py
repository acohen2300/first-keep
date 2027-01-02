# The player: plays a match again from the inputs its log carries (E3753), headless, on this code, faster than it was played.
#   python3 tools/replay.py LOG.txt [--to MM:SS] [--shot MM:SS[,MM:SS...]] [--out DIR]
# LOG.txt is the file the game shares (Paused > Share whole log). The player opens the game at the log's screen size, sets the
# log's settings, seed and the rivals' memory, holds the page's wall clock, feeds every input at its own step and after its own wait through the game's own reader
# (MENU.redo), and says where the replay and the log part ways: the first input the menu took differently, and the first
# minute whose row (units, each side's age, villagers, soldiers and stores) differs. The check's rule for it is in check.py.
import asyncio, contextlib, hashlib, json, pathlib, sys
import run
from playwright.async_api import async_playwright

CHUNK = 600   # rule steps run in one call to the page (20 s of the match), so a long quiet stretch is not one endless call

@contextlib.asynccontextmanager
async def match(log, root=run.ROOT, looks=True):
    """A page with the log's match begun again and held still: its screen size, test word, settings, rivals' memory, seed and map."""
    head = log.get('head') or {}; w, h = (head.get('size') or [run.PHONE['viewport']['width'], run.PHONE['viewport']['height']])[:2]
    with run.served(root) as url:
        async with async_playwright() as p:
            b = await p.chromium.launch(channel='chrome', args=['--no-sandbox', '--enable-unsafe-swiftshader'])
            pg = await (await b.new_context(**{**run.PHONE, 'viewport': {'width': round(w), 'height': round(h)}})).new_page(); pg.set_default_timeout(240000)
            pg.errors = []
            pg.on('pageerror', lambda e: pg.errors.append(str(e)[:300]))
            pg.on('console', lambda m: pg.errors.append(m.text[:300]) if m.type == 'error' and 'favicon' not in m.text and '404' not in m.text else None)
            await pg.add_init_script(run.WATCH + run.HOLD)
            await pg.goto(f'{url}/index.html' + (head.get('test') or ''))
            await pg.locator('button:has-text("Start")').first.wait_for(timeout=240000)
            if looks: await pg.evaluate('FK.looksAll().then(() => true)')
            # the rivals' memory as it stood at the start (none when Rival was off), then the settings; Start deals the peoples and sets the bell as it did on the phone
            await pg.evaluate("""([set, mem, nerve]) => { const K = D.rival.store; for (const [k, v] of [[K.plays, mem && mem.plays], [K.book, mem && mem.book]]) { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, JSON.stringify(v)); } localStorage.removeItem(K.now);
                const { hz, ...o } = set; Object.assign(MENU.S.opt, { nerve, stew: false /* a log made before E4097 began with the Steward off */ }, o, { hz: new Set(hz || []) }); MENU.render(true); }""", [log['set'], head.get('rival'), 0 if log.get('page') == 'v330' else 2])   # a log made before the Start sheet had the Nerve rule was played at Normal; v330's own logs left the rule out while its sheet opened at Off (E4023: since v331 the log carries it)
            # the page's wall clock is held from here and moved only by each input's own wait (play), so a button pressed twice to confirm, and one left to lapse, meet the same clock they met on the phone
            await pg.clock.install(); await pg.clock.pause_at(await pg.evaluate('Date.now() / 1000 + 1'))
            # Start alone begins the match, as on the phone (it deals the peoples, which a bare reset does not): its seed is drawn from Math.random, held here to the one number that gives the log's seed
            await pg.evaluate('(sd) => { window.__rnd = Math.random; Math.random = () => (sd + 0.5) / 4294967296; }', log['seed'])
            await pg.locator('button:has-text("Start")').first.tap()
            if await pg.evaluate('(() => { Math.random = window.__rnd; return [FK.seed(), FK.mapKind()]; })()') != [log['seed'], log['map']]: pg.errors.append(f'the match did not begin on the log\'s seed and map ({log["seed"]}, {log["map"]})')
            try: yield pg
            finally: await b.close()

async def mark(pg):
    """The match's mark: the saved match less the menu's own log (its taps, timings and this journal), which holds times off the wall clock and so differs between any two plays, and less the lightning's glow and bolts (K.flash, K.bolts), which are drawn by lot off no seed and timed by the wall clock (E3860: found Dec 27 when a copy of the rules that draws nothing parted from its match at the first storm, in that one number)."""
    return hashlib.sha256((await pg.evaluate("(() => { const S = JSON.parse(pack()); delete S.menu.told; delete S.menu.more; delete S.K.flash; delete S.K.bolts; return JSON.stringify(S); })()")).encode()).hexdigest()[:16]

async def to_step(pg, n):
    """Runs the match on to rule step n (steps since the start), in the game's own fixed steps."""
    while await pg.evaluate("([n, most]) => { const hz = D.step.hz, DT = 1 / hz; for (let c = most; c > 0 && Math.round(FK.K.t * hz) < n; c--) sim(DT); return Math.round(FK.K.t * hz) < n; }", [n, CHUNK]): pass

async def play(pg, log, end=None, stops=()):
    """Feeds the log's inputs to the page, each at its step, then runs on to `end` (a step; the log's own end when None).
    stops: [(step, coroutine function of the page)], each called when the match reaches that step. Returns the count of inputs
    pressed and skipped, and where the replay parts from the log: the first input its own journal wrote differently, the first minute row that differs."""
    hz = await pg.evaluate('D.step.hz'); ins = log.get('ins') or []; stops = sorted(stops, key=lambda s: s[0]); done, skipped, kept, threw = 0, 0, [], []
    if end is None: m, s = (log.get('at') or '0:00').split(':'); end = (int(m) * 60 + int(s)) * hz
    async def reach(n):
        while stops and stops[0][0] <= n:
            at, f = stops.pop(0); await to_step(pg, at); await f(pg)
        await to_step(pg, n)
    for row in ins:
        if row[0] > end: break
        await reach(row[0])
        if row[3]: await pg.clock.fast_forward(row[3])   # the wait since the row before, in milliseconds on the wall clock
        try: ok = await pg.evaluate('(row) => { if (MENU.see) MENU.see(row); MENU.render(true); draw(); return MENU.redo(row); }', row)   # the row's camera first, then the picture, then the input: a tap meets what was on the screen when it was given (E3766)
        except Exception as e: threw.append([ins.index(row), str(e).split('\n')[0][:160]]); continue   # a replay that has parted from the log can press what is no longer there: say so and go on
        if ok: done += 1; kept.append(row)
        else: skipped += 1
    await reach(end)
    mine = await pg.evaluate('MENU.log.ins'); rows = await pg.evaluate('MENU.log.rows')
    odd = next(([i, a, b] for i, (a, b) in enumerate(zip(kept, mine)) if a != b), None)
    if odd is None and len(mine) != len(kept): odd = [min(len(mine), len(kept)), None, None]
    theirs = {r['m']: r for r in log.get('rows') or []}; part = next((r['m'] for r in rows if r['m'] in theirs and (r['n'], r['s']) != (theirs[r['m']]['n'], theirs[r['m']]['s'])), None)
    return {'pressed': done, 'skipped': skipped, 'inputs': len(ins), 'input_differs': odd, 'minute_differs': part, 'minutes': len(rows), 'threw': threw[:3], 'errors': pg.errors[:3]}

def steps(clock, hz):
    m, s = clock.split(':'); return (int(m) * 60 + int(s)) * hz

async def main(argv):
    path = argv[0]; opt = dict(zip(argv[1::2], argv[2::2])); out = pathlib.Path(opt.get('--out', '.')); out.mkdir(parents=True, exist_ok=True)
    log = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
    if not log.get('ins'): print('this log carries no inputs: it was shared by a build before v252'); return 1
    async with match(log) as pg:
        hz = await pg.evaluate('D.step.hz'); here = await pg.evaluate('D.version')
        if log.get('version') != here: print(f'note: the log is of version {log.get("version")} ({log.get("page")}); this code is version {here}. Play it on the code it was played on: a worktree of that build, FK_REPO or run.ROOT there.')
        if (log.get('set') or {}).get('daily'): print('note: a Daily match: the day\'s own draw is not in the log, so the settings here may differ from that day\'s')
        async def shot(name):
            async def f(page): await page.evaluate('MENU.render(true); draw()'); await page.screenshot(path=str(out / f'replay-{name.replace(":", "m")}s.png')); print(f'  picture at {name}')
            return f
        stops = [(steps(t, hz), await shot(t)) for t in opt.get('--shot', '').split(',') if t]
        r = await play(pg, log, end=steps(opt['--to'], hz) if '--to' in opt else None, stops=stops)
        print(f'{r["pressed"]} of {r["inputs"]} inputs pressed, {r["skipped"]} skipped; {r["minutes"]} minutes played')
        print('every input was taken as on the phone' if r['input_differs'] is None else f'input {r["input_differs"][0]} was taken differently:\n  log    {r["input_differs"][1]}\n  replay {r["input_differs"][2]}')
        print('every minute\'s row agrees with the log' if r['minute_differs'] is None else f'the rows part at minute {r["minute_differs"]}')
        if r['threw']: print('inputs the page could not take (the replay had parted from the log by then):', r['threw'])
        if r['errors']: print('errors:', r['errors'])
    return 0

if __name__ == '__main__':
    sys.exit(asyncio.run(main(sys.argv[1:])) if len(sys.argv) > 1 else print(__doc__ or 'replay.py LOG.txt [--to MM:SS] [--shot MM:SS,...] [--out DIR]'))
