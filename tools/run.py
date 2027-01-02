import os
# The runner: opens the game in a phone-sized browser, starts a match from a fixed seed, and steps it by hand.
# Everything that plays the game (check.py, the function map, the picture count) goes through here.
import inspect
import asyncio, contextlib, functools, hashlib, http.server, json, pathlib, threading
from playwright.async_api import async_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PHONE = dict(viewport={'width': 390, 'height': 844}, device_scale_factor=3, has_touch=True, is_mobile=True, service_workers='block')

# Counts every picture the game keeps in memory (each canvas it makes), before the game's own code runs.
WATCH = """
window.__cv = [];
const mk = document.createElement.bind(document);
document.createElement = function (t, ...a) { const e = mk(t, ...a); if (String(t).toLowerCase() === 'canvas') window.__cv.push(e); return e; };
if (window.OffscreenCanvas) { const O = window.OffscreenCanvas; window.OffscreenCanvas = function (w, h) { const c = new O(w, h); window.__cv.push(c); return c; }; window.OffscreenCanvas.prototype = O.prototype; }
"""
# Holds the game's clock still until release(): no step runs unless step() asks for it, so the same seed gives the same match.
HOLD = """
window.__hold = true; window.__q = null;
const raf = window.requestAnimationFrame.bind(window);
window.requestAnimationFrame = (f) => (window.__hold ? ((window.__q = f), 0) : raf(f));
window.__release = () => { window.__hold = false; if (window.__q) raf(window.__q); };
"""
PICTURES = "(() => { const a = window.__cv.filter((c) => c.width * c.height > 0); return { count: a.length, mb: Math.round(a.reduce((s, c) => s + c.width * c.height * 4, 0) / 1e6) }; })()"
STATE = "JSON.stringify(pack())"
LEFT = []   # errors a test met and was not looking for (pg.meant = True says it was): since Nov 28 a failing step is guarded and no longer stops a test by itself, so the check counts them here

@contextlib.contextmanager
def served(root=ROOT):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    h = functools.partial(Quiet, directory=str(root))
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try: yield f'http://127.0.0.1:{s.server_address[1]}'
    finally: s.shutdown()

@contextlib.asynccontextmanager
async def game(seed=1, root=ROOT, setup=(), test=False, cover=False, begin=True, looks=True, rival=False, shore=False, nerve=None, day=None, stew=False):
    """A page with a match begun from `seed` and held still: nothing moves until step() is called.
    setup: labels to tap on the new-game screen first. begin=False stops on that screen. test: the game's own test mode (full stores); a word instead of True opens the page with that word (?trial, the art trial). cover: record which functions run.
    rival: False (the tests' matches) sets the Start sheet's Rival rule off before any label is tapped, as it stood before the sheet opened with it on (E3639, Dec 23); True leaves the sheet as the game opens it.
    looks: every unit's look is read before the match begins (E3624: the page reads a look only when a unit wears it; the tests written before that expect every picture there); False leaves the page to ask for them itself.
    nerve: None gives the tests' matches (rival False) nerve at Normal, as it stood before the sheet had the rule (E4010, Dec 30), and leaves the sheet as the game opens it, Off, where rival is True; 0, 1 or 2 sets Off, Low or Normal.
    day: a day of December 2026 the page believes it is opened on (the world behind the Start sheet is laid from the day's date, E165); None leaves the machine's own clock.
    stew: False (the tests' matches) leaves the Steward off, as it stood before a match began with its idle setting on (E4097, Jan 2); True leaves it as the game opens it.
    shore: False (the tests' matches) lays the land with the straight sides it had before v320 (E3951, E3952), the ground every older test was set down on; True lays it as the game does, for the tests of the coast, the sea and what stands by it."""
    with served(root) as url:
        async with async_playwright() as p:
            b = await p.chromium.launch(channel='chrome', args=['--no-sandbox', '--enable-unsafe-swiftshader'])
            pg = await (await b.new_context(**PHONE)).new_page(); pg.set_default_timeout(240000)  # a busy machine (helpers building alongside) can take minutes to start the page
            pg.errors = []
            pg.on('pageerror', lambda e: pg.errors.append(str(e)[:300]))
            pg.on('console', lambda m: pg.errors.append(m.text[:300]) if m.type == 'error' and 'favicon' not in m.text and '404' not in m.text else None)
            await pg.add_init_script(WATCH + HOLD)
            if day: await pg.add_init_script('(() => { const R = Date, T = new R(2026, 11, %d, 12, 0, 0).getTime(); window.Date = class extends R { constructor(...a) { if (a.length) super(...a); else super(T); } static now() { return T; } }; })();' % int(day))
            if cover:
                pg.cdp = await pg.context.new_cdp_session(pg)
                await pg.cdp.send('Profiler.enable'); await pg.cdp.send('Profiler.startPreciseCoverage', {'callCount': True, 'detailed': False})
            await pg.goto(f'{url}/index.html' + (f'?{test}' if isinstance(test, str) else '?test' if test else ''))
            await pg.locator('button:has-text("Start")').first.wait_for(timeout=240000)
            if looks: await pg.evaluate('FK.looksAll().then(() => true)')
            if not rival: await pg.evaluate('MENU.S.opt.rival = false; MENU.render(true); 0')
            if not stew: await pg.evaluate('MENU.S.opt.stew = false; 0')
            if nerve is not None or not rival: await pg.evaluate('(n) => { MENU.S.opt.nerve = n; MENU.render(true); }', 2 if nerve is None else nerve)
            for label in setup:
                try: await tap(pg, label)
                except RuntimeError as e: pg.errors.append(str(e))
            if not (shore or os.environ.get('FK_SHORE') == 'new'): await pg.evaluate('D.coast.bay = D.coast.head = D.coast.mouth.k = D.coast.rough.bend = D.coast.rough.crag = 0; 0')
            if begin:
                await pg.locator('button:has-text("Start")').first.tap()
                await pg.evaluate(f'fk.reset({int(seed)}); fk.pause(true);')
            try: yield pg
            finally:
                if pg.errors and not getattr(pg, 'meant', False): LEFT.append(next((f.function for f in inspect.stack(0) if f.function not in ('game', '__aexit__', '__aenter__', '_agen_wrap', '_still')), '?') + ': ' + pg.errors[0][:160])   # Dec 25: the test's name stands before its error (the whole check on v247's code met one it could not place)
                await b.close()

async def tap(pg, label):
    """Taps the visible button whose text is `label`, or starts with it before a number or sign (Hardest+3)."""
    ok = await pg.evaluate("(l) => { const b = [...document.querySelectorAll('button')].find((b) => b.offsetParent !== null && (b.textContent.trim() === l || (b.textContent.trim().startsWith(l) && !/[a-z]/.test(b.textContent.trim()[l.length])))); if (b) b.click(); return !!b; }", label)
    if not ok: raise RuntimeError(f'no button "{label}"')

async def covered(pg):
    """Every named function seen so far: {(file, start, end, name): times run}."""
    out = {}
    for s in (await pg.cdp.send('Profiler.takePreciseCoverage'))['result']:
        if '127.0.0.1' not in s['url']: continue
        f = s['url'].split('/')[-1].split('?')[0]
        for fn in s['functions']:
            r = fn['ranges'][0]
            if fn['functionName']: out[(f, r['startOffset'], r['endOffset'], fn['functionName'])] = r['count']
    return out

async def step(pg, seconds):
    """Runs the match `seconds` of game time, in the game's own fixed steps."""
    await pg.evaluate("(s) => { const DT = 1 / D.step.hz; for (let n = Math.round(s / DT); n > 0; n--) sim(DT); }", seconds)

async def release(pg):
    """Lets the game run and draw on its own clock, as it does on a phone."""
    await pg.evaluate('fk.pause(false); window.__release()')

async def fingerprint(pg):
    return hashlib.sha256((await pg.evaluate(STATE)).encode()).hexdigest()[:16]

async def pictures(pg):
    return await pg.evaluate(PICTURES)
