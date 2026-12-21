# ramp.py "JS to set D before the match" [label]: his map (seed 1792591865, Normal, no bell, his side idle), 10 minutes:
# each computer's villagers each minute, and path searches by their budget: calls, failures
import asyncio, json, sys, os, pathlib
REPO = pathlib.Path(os.environ.get('FK_REPO', '/home/claude/first-keep')); sys.path.insert(0, str(REPO / 'tools')); os.chdir(REPO / 'tools')
import run
PRE = sys.argv[1] if len(sys.argv) > 1 else '0'; LABEL = sys.argv[2] if len(sys.argv) > 2 else PRE
WRAP = r"""(() => { const S0 = searchPath; window.SPC = {}; searchPath = function (from, goal, near, most, who) { const r = S0.apply(this, arguments), k = String(most); const c = SPC[k] || (SPC[k] = [0, 0]); c[0]++; if (!r) c[1]++; return r; }; return 1; })()"""
async def main():
    async with run.game(1792591865, root=REPO, setup=('Normal',)) as pg:
        await pg.evaluate(PRE); await pg.evaluate(WRAP)
        await pg.evaluate("fk.pause(false); ECON.setBell(Infinity); 0"); rows = []
        for _ in range(10):
            await run.step(pg, 60)
            rows.append(await pg.evaluate("[1, 2, 3].map((p) => ECON.villagersOf(p).length)"))
        print(LABEL, json.dumps(rows), json.dumps(await pg.evaluate("SPC")), pg.errors[:2])
asyncio.run(main())
