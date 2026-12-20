# ev.py [--test] [--seed N] [--setup a,b] [--step S] file.js ... : boots a match and evaluates each file's expression in turn (a line "//step N" alone steps the clock)
import asyncio, json, sys, os
REPO = os.environ.get('FK_REPO', '/home/claude/first-keep')
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
import run, pathlib
a = sys.argv[1:]; test = '--test' in a; seed = 7; setup = ('Normal',); files = []
i = 0
while i < len(a):
    if a[i] == '--test': pass
    elif a[i] == '--seed': seed = int(a[i + 1]); i += 1
    elif a[i] == '--setup': setup = tuple(x for x in a[i + 1].split(',') if x); i += 1
    else: files.append(a[i])
    i += 1
async def main():
    async with run.game(seed, root=pathlib.Path(REPO), setup=setup, test=test) as pg:
        await run.step(pg, 2)
        for f in files:
            src = open(f).read()
            for j, part in enumerate(src.split('\n//step ')):
                if j:
                    n, _, part = part.partition('\n'); await run.step(pg, float(n))
                if part.strip():
                    try: r = await pg.evaluate(part)
                    except Exception as e: r = 'ERR ' + str(e)[:1500]
                    print(json.dumps(r, default=str)[:6000])
        print('errors', [e for e in pg.errors if 'accounts.google' not in e][:5])
asyncio.run(main())
