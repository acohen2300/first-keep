# fire.py RAWDIR : Albert's fire, smoke and ruin pictures (Google's part 2 of Dec 30 2026, N1405) cut for the game and written into books/art.js.
# A fire or smoke sheet is eight steps in two rows of four on black: each step is cut from its cell, black made clear (a flame by its brightest channel, smoke by its grey),
# all eight cropped alike so they stay in step, sized to q pixels a world unit, and laid in one row. A ruin stands on white: the ground is cleared as for any building (cut.matte).
import sys, json, base64, io, pathlib
import numpy as np
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cut
RAW = pathlib.Path(sys.argv[1]); BOOK = pathlib.Path(__file__).resolve().parents[2] / 'books' / 'art.js'; Q = 4
WHO = "(Albert's picture, made by him with an image model on Dec 30 2026, N1405; cut by tools/art/fire.py; v336)"
def cells(path):
    im = np.asarray(Image.open(path).convert('RGB')).astype(np.float32); h, w = im.shape[:2]
    return [im[r * h // 2:(r + 1) * h // 2, c * w // 4:(c + 1) * w // 4] for r in range(2) for c in range(4)]
def clear(c, smoke):
    a = (c.mean(2) if smoke else c.max(2)) / 255.0; a = np.clip((a - 0.06) / 0.94, 0, 1)
    rgb = np.full_like(c, 236.0) if smoke else np.clip(c / np.maximum(a[..., None], 0.02), 0, 255)
    return np.dstack([rgb, a * 255])
def strip(path, wide, smoke=False, foot='bottom'):
    F = [clear(c, smoke) for c in cells(path)]; on = np.maximum.reduce([f[..., 3] for f in F]) > 20
    ys, xs = np.where(on); y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    k = wide * Q / (x1 - x0); fw, fh = max(1, round((x1 - x0) * k)), max(1, round((y1 - y0) * k))
    out = Image.new('RGBA', (fw * len(F), fh))
    for i, f in enumerate(F): out.paste(Image.fromarray(f[y0:y1, x0:x1].astype(np.uint8), 'RGBA').resize((fw, fh), Image.LANCZOS), (i * fw, 0))
    return out, {'n': len(F), 'fw': fw, 'fh': fh, 'q': Q, 'at': [round(fw / 2, 1), fh if foot == 'bottom' else round(fh / 2, 1)]}
def ruin(path, wide):
    im = cut.matte(str(path)); ys, xs = np.where(im[..., 3] > 40); im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    k = wide * Q / im.shape[1]; w, h = round(im.shape[1] * k), round(im.shape[0] * k)
    return Image.fromarray(im.astype(np.uint8), 'RGBA').resize((w, h), Image.LANCZOS), {'q': Q, 'at': [round(w / 2, 1), round(h * 0.62, 1)]}
def uri(im):
    b = io.BytesIO(); im.save(b, 'WEBP', quality=82, method=6); return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()
MAKE = [
 ('X167', 'flame_big', 'Fire - big flame.jpg', 22, dict(), "a big flame, eight steps that run back into the first: what burns on a building, a tree or a boat alight"),
 ('X168', 'flame_wind', 'Fire - flame leaning in a strong wind.jpg', 24, dict(), "a flame leaning in a strong wind, eight steps: the big flame's place when the wind is up, turned to the side the wind blows to"),
 ('X169', 'flame_small', 'Fire - small flame.jpg', 9, dict(), "a small flame, eight steps: the side tongues of a wide fire and a weak one's only flame"),
 ('X170', 'embers', 'Fire - embers rising.jpg', 12, dict(), "embers rising, eight steps: over a full fire after dark"),
 ('X171', 'smoke_thick', 'Smoke - thick, white on black.jpg', 20, dict(smoke=True), "thick smoke, eight steps from a first billow to its thinning away: over a fire in still air"),
 ('X172', 'smoke_side', 'Smoke - blown sideways, white on black.jpg', 26, dict(smoke=True, foot='mid'), "smoke blown sideways, eight steps: over a fire in a wind, turned to the side the wind blows to"),
 ('X173', 'smoke_thin', 'Smoke - thin, white on black.jpg', 7, dict(smoke=True), "a thin thread of smoke, eight shapes: over a chimney"),
]
RUINS = [('X174', 'ruin_small', 'Ruin - small house.jpg', 30, "the ruin of a small house: what is left where a building up to three tiles across fell"),
         ('X175', 'ruin_big', 'Ruin - big hall.jpg', 58, "the ruin of a big hall: what is left where a building four tiles across or more fell"),
         ('X176', 'ruin_tower', 'Ruin - stone tower.jpg', 24, "the ruin of a stone tower: what is left where a tower fell")]
L = BOOK.read_text(encoding='utf-8').split('\n'); end = max(i for i, l in enumerate(L) if l.startswith('});'))
L = [l for l in L if not any(l.startswith(f' "{c}": ') for c, *_ in MAKE + RUINS)]; end = max(i for i, l in enumerate(L) if l.startswith('});'))
new = []
for code, key, f, wide, kw, what in MAKE:
    im, v = strip(RAW / f, wide, **kw); v = {'q': v['q'], 'prop': 1, 'plain': 1, 'n': v['n'], 'fw': v['fw'], 'fh': v['fh'], 'poses': {'stand': {'src': uri(im), 'at': v['at']}}}
    new.append(f' "{code}": ' + json.dumps({'key': key, 'value': v, 'name': f"{what} {WHO}. One row of n steps, each fw pixels wide and fh high at q pixels to a world unit, {wide} units across; at: the middle of its foot; prop, plain: a thing of the scene in its own colours, no unit's look" + (" (the middle of the picture for the smoke blown sideways)" if kw.get('foot') else "") + ". The black it was drawn on is made clear: " + ("by its grey, and the smoke kept one pale grey" if kw.get('smoke') else "by its brightest colour"), 'cite': ['N1405'], 'law': []}, ensure_ascii=False))
    print(key, im.size)
for code, key, f, wide, what in RUINS:
    im, v = ruin(RAW / f, wide); v = {'q': v['q'], 'prop': 1, 'plain': 1, 'poses': {'stand': {'src': uri(im), 'at': v['at']}}}
    new.append(f' "{code}": ' + json.dumps({'key': key, 'value': v, 'name': f"{what} {WHO}: a heap of rubble the size of the building that stood there, {wide} units across at q pixels to a unit; at: where the middle of the fallen building's ground lies in it; plain: its own colours whatever the side", 'cite': ['N1405'], 'law': []}, ensure_ascii=False))
    print(key, im.size)
L[end - 1] = L[end - 1].rstrip(',') + ','
L[end:end] = [x + ',' for x in new[:-1]] + [new[-1]]
BOOK.write_text('\n'.join(L), encoding='utf-8')
