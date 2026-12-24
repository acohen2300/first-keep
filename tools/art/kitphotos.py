# Photographs of walls, palisades and gates in the running game, for looking at a wall kit before and after it is brought in (tools/art/kit.py; Albert, Dec 24 2026, N878:
# "The walls are still not smooth. And the gates are still crooked."; he judges by looking).
#   python3 tools/art/kitphotos.py OUT [--root DIR] [--only WORD]   the photographs of the game in DIR (this checkout if not given), as PNG files in OUT; --only: those whose name holds WORD
#   python3 tools/art/kitphotos.py --pair BEFORE AFTER OUT   each photograph of BEFORE beside the same one of AFTER, as JPEG files in OUT
# In the test world, on open ground by his Town Center, each shape is laid with the game's own means (a dragged line by ECON.wallLine, the pieces by ECON.site, a gate by
# ECON.plan, men on a wall by WAR.postOn) on a spot where every piece can be built at the first try, and photographed at zoom 1 and zoom 2: a straight run along each run of
# the tiles; a square; a window (a square with a cross in it: the four corners, the four T's and the cross); a run straight across the screen and one straight up it; a line
# dragged 8 along and 4 over and one 3 along and 9 over; each of those again with gates in it; the same for the palisade; three Spearmen posted on a wall.
import asyncio, json, pathlib, sys
from PIL import Image, ImageDraw

SEED, ZOOMS = 7, (1, 2)
SCENES = r"""(() => { const N = fk.N, me = 0, col = SIDES[me].col, codes = Object.keys(FK.B), by = (lk) => codes.find((c) => FK.B[c][3] === lk), W = by('wall'), G = by('gate'), P = by('palisade'), h = fk.seatOf(me), used = [], out = {}, said = [];
  const clear = (i, j) => { const k = j * N + i; return i > 3 && j > 3 && i < N - 4 && j < N - 4 && !OCC[k] && !fk.FOR[k] && fk.H[k] > 0 && fk.walkable(k); };
  const spots = function* () { for (let r = 8; r < N; r++) for (let d = -r; d <= r; d += 2) for (const p of [[h.i + d, h.j - r], [h.i + d, h.j + r], [h.i - r, h.j + d], [h.i + r, h.j + d]]) yield p; };
  const mid0 = Math.floor(N / 2), line = (a, b) => ECON.wallLine((a[1] + mid0) * N + a[0] + mid0, (b[1] + mid0) * N + b[0] + mid0).map((k) => [(k % N) - mid0, Math.floor(k / N) - mid0]), row = (n, f) => Array.from({ length: n }, (_, d) => f(d));
  const ring = (n) => [...row(n, (d) => [d, 0]), ...row(n - 1, (d) => [n - 1, d + 1]), ...row(n - 1, (d) => [n - 2 - d, n - 1]), ...row(n - 2, (d) => [0, n - 2 - d])];
  const lay = (name, cells, code, gates, men) => { const is = cells.map((c) => c[0]), js = cells.map((c) => c[1]), box = [Math.min(...is) - 4, Math.max(...is) + 4, Math.min(...js) - 4, Math.max(...js) + 4];
    for (const [i0, j0] of spots()) { const b = [box[0] + i0, box[1] + i0, box[2] + j0, box[3] + j0]; if (used.some((u) => !(b[1] < u[0] || b[0] > u[1] || b[3] < u[2] || b[2] > u[3]))) continue; let ok = true; for (let j = b[2]; j <= b[3] && ok; j++) for (let i = b[0]; i <= b[1] && ok; i++) ok = clear(i, j); if (!ok) continue;
      const made = []; for (const [di, dj] of cells) { const t = ECON.site(me, code, i0 + di, j0 + dj); if (!t) break; t.done = 1; t.hp = t.hpMax; made.push(t); } if (made.length < cells.length) { made.forEach((t) => fk.unbuild(t)); continue; }
      used.push(b); const got = (gates || []).map((n) => { const [di, dj] = cells[n], g = ECON.plan(me, G, i0 + di, j0 + dj); for (const t of fk.things()) if (t.code === G && t.done < 1) { t.done = 1; t.hp = t.hpMax; } return !!g; }); if (got.some((x) => !x)) said.push(name + ': a gate could not be put: ' + got);
      const ts = fk.things().filter((t) => t.kind === 'bld' && t.i >= b[0] && t.i <= b[1] && t.j >= b[2] && t.j <= b[3]); out[name] = { ts, at: [i0, j0] };
      if (men) { const S = row(3, (d) => fk.spawn('UM1', me, (j0 + 3) * N + i0 + 1 + d, fk.rng)); out[name].men = S; out[name].sent = WAR.postOn(S, made[1]); } return; } said.push(name + ': no room'); };
  for (const [kind, code] of [['wall', W], ['palisade', P]]) { const drag = (di, dj) => line([0, 0], [di, dj]), mid = (c) => Math.floor(c.length / 2);
    const runs = [...row(9, (d) => [d, 0]), ...row(9, (d) => [0, 4 + d])], sq = ring(7), win = [...ring(9), ...row(7, (d) => [4, d + 1]), ...row(3, (d) => [d + 1, 4]), ...row(3, (d) => [d + 5, 4])], across = drag(6, -6), up = drag(6, 6), d84 = drag(8, 4), d39 = drag(3, 9);
    lay(kind + '-1-runs', runs, code); lay(kind + '-1-runs-gate', runs, code, [4, 13]);
    lay(kind + '-2-square', sq, code); lay(kind + '-2-square-gate', sq, code, [3, 21]);
    lay(kind + '-3-window', win, code); lay(kind + '-3-window-gate', win, code, [2, 26]);
    lay(kind + '-4-across', across, code); lay(kind + '-4-across-gate', across, code, [mid(across)]);
    lay(kind + '-5-up', up, code); lay(kind + '-5-up-gate', up, code, [mid(up)]);
    lay(kind + '-6-drag-8-4', d84, code); lay(kind + '-6-drag-8-4-gate', d84, code, [1, 8]);
    lay(kind + '-7-drag-3-9', d39, code); lay(kind + '-7-drag-3-9-gate', d39, code, [2, 9]); }
  lay('men-on-wall', row(9, (d) => [d, 0]), W, [6], true); lay('men-on-wall-2', row(9, (d) => [0, d]), W, [6], true);
  window.KITSHOTS = out; fk.fog(false); for (const e of document.body.children) if (e.id !== 'map') e.style.display = 'none'; return { scenes: Object.keys(out), said, men: [out['men-on-wall'] && out['men-on-wall'].sent, out['men-on-wall-2'] && out['men-on-wall-2'].sent] }; })()"""
AIM = r"""([name, z]) => { const S = KITSHOTS[name], ts = S.ts.filter((t) => fk.things().includes(t)), xs = ts.map((t) => t.vx), ys = ts.map((t) => t.vy), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  cam.follow = false; cam.z = z; cam.x = (x0 + x1) / 2; cam.y = (y0 + y1) / 2 - 12; LANDS.key = ''; draw(); draw(); const a = toScreen(x0, y0), b = toScreen(x1, y1), m = 36 * z;
  return { box: [Math.max(0, a[0] - m), Math.max(0, a[1] - m - 40 * z), Math.min(innerWidth, b[0] + m), Math.min(innerHeight, b[1] + m)], looks: ts.map((t) => [t.code, t.i - S.at[0], t.j - S.at[1], PIC[SH[t.code].look].looks.indexOf(lookOf(t))]), men: (S.men || []).map((u) => [u.atop, Math.round(u.gy - u.vy), u.job]) }; }"""

async def shoot(root, out, only=''):
    sys.path.insert(0, str(root / 'tools')); import run
    out.mkdir(parents=True, exist_ok=True); notes = {}
    async with run.game(SEED, root=root, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2); made = await pg.evaluate(SCENES); notes['made'] = made
        for name in sorted((n for n in made['scenes'] if only in n), key=lambda n: n.startswith('men')):
            if name == 'men-on-wall': await run.step(pg, 45)   # the posted men walk to the gate, climb and take their places
            for z in ZOOMS + ((3,) if name.startswith('men') else ()):
                r = await pg.evaluate(AIM, [name, z]); x0, y0, x1, y1 = r['box']; notes[name] = {'looks': r['looks'], 'men': r['men']}
                await pg.screenshot(path=str(out / f'{name}-z{z}.png'), clip={'x': x0, 'y': y0, 'width': max(8, x1 - x0), 'height': max(8, y1 - y0)})
        notes['errors'] = pg.errors[:4]
    (out / 'notes.json').write_text(json.dumps(notes, indent=1)); print(json.dumps({k: notes[k] for k in ('made', 'errors')}))

def pair(before, after, out):
    out.mkdir(parents=True, exist_ok=True)
    for f in sorted(after.glob('*.png')):
        b = before / f.name; ims = [Image.open(p).convert('RGB') if p.exists() else None for p in (b, f)]; hgt = max(i.height for i in ims if i) + 22; wid = [i.width if i else 60 for i in ims]
        sheet = Image.new('RGB', (sum(wid) + 6, hgt), (24, 24, 24)); d = ImageDraw.Draw(sheet); x = 0
        for im, w, label in zip(ims, wid, ('before', 'after')):
            d.text((x + 4, 4), f'{label}: {f.stem}', fill=(255, 255, 255))
            if im: sheet.paste(im, (x, 22))
            x += w + 6
        sheet.save(out / (f.stem + '.jpg'), quality=88)

if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == '--pair': pair(pathlib.Path(a[1]), pathlib.Path(a[2]), pathlib.Path(a[3]))
    else:
        root = pathlib.Path(a[a.index('--root') + 1]).resolve() if '--root' in a else pathlib.Path(__file__).resolve().parent.parent.parent
        asyncio.run(shoot(root, pathlib.Path(a[0]), a[a.index('--only') + 1] if '--only' in a else ''))
