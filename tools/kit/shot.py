# shot.py out.png [--test] [--seed N] file.js ... : as ev.py, then saves a picture of the phone's screen
import asyncio, json, sys, os
REPO = os.environ.get('FK_REPO', '/home/claude/first-keep')
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
import run, pathlib
a = sys.argv[1:]; out = a.pop(0); test = '--test' in a; seed = 7; files = []
i = 0
while i < len(a):
    if a[i] == '--test': pass
    elif a[i] == '--seed': seed = int(a[i + 1]); i += 1
    else: files.append(a[i])
    i += 1
async def main():
    async with run.game(seed, root=pathlib.Path(REPO), setup=('Normal',), test=test) as pg:
        await run.step(pg, 2); n = 0
        for f in files:
            src = open(f).read(); parts = src.split('\n//step ')
            for j, part in enumerate(parts):
                if j:
                    n_, _, part = part.partition('\n'); await run.step(pg, float(n_))
                if part.strip().startswith('//shot'):
                    await pg.wait_for_timeout(250); await pg.screenshot(path=out.replace('.png', f'-{n}.png')); n += 1; part = part.partition('\n')[2]
                if part.strip():
                    try: r = await pg.evaluate(part)
                    except Exception as e: r = 'ERR ' + str(e)[:1500]
                    print(json.dumps(r, default=str)[:3000])
        await pg.wait_for_timeout(300); await pg.screenshot(path=out)
        print('errors', [e for e in pg.errors if 'accounts.google' not in e][:5])
asyncio.run(main())
