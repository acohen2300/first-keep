import asyncio, sys, pathlib
sys.path.insert(0, '/home/claude/first-keep/tools')
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)[:600]))
        pg.on('console', lambda m: errs.append('console ' + m.type + ': ' + m.text[:400]) if m.type in ('error',) else None)
        await pg.goto('file:///home/claude/first-keep/index.html'); await pg.wait_for_timeout(6000)
        print('\n'.join(e for e in errs if 'google' not in e)[:3000])
        await b.close()
asyncio.run(main())
