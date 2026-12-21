# packsize.py START: his v199 seed at START minutes (army given): the save's text, by its top keys and, inside K and things, by key, in characters
import asyncio, json, os, sys, pathlib, collections
REPO = pathlib.Path(os.environ.get('FK_REPO', '/home/claude/first-keep')); sys.path.insert(0, str(REPO / 'tools'))
import run
exec(open('/home/claude/prof/prof5.py').read().split('ONE = ')[0].split('import run\n', 1)[1])
async def main():
    start = float(sys.argv[1])
    async with run.game(SEED, root=REPO, begin=False) as pg:
        await pg.evaluate("(o) => Object.assign(MENU.S.opt, o)", SET)
        await pg.locator('button:has-text("Start")').first.tap()
        await pg.evaluate(f"fk.reset({SEED}, '{MAP}'); fk.pause(true);")
        await run.step(pg, start * 60); await pg.evaluate(ARMY)
        S = json.loads(await pg.evaluate("pack()"))
        sz = lambda v: len(json.dumps(v, separators=(',', ':')))
        print('top', sorted(((k, sz(v)) for k, v in S.items()), key=lambda x: -x[1])[:12])
        for name in ('K', 'fog', 'known'):
            v = S.get(name)
            if isinstance(v, dict): print(name, sorted(((k, sz(x)) for k, x in v.items()), key=lambda x: -x[1])[:10])
        for name in ('things', 'units'):
            c = collections.Counter(); n = collections.Counter()
            for t in S[name]:
                if isinstance(t, dict):
                    for k, x in t.items(): c[k] += sz(x) + len(k) + 3; n[k] += 1
                else: c['(bare)'] += sz(t) + 1; n['(bare)'] += 1
            print(name, len(S[name]), [(k, v, n[k]) for k, v in c.most_common(14)])
asyncio.run(main())
