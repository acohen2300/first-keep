# A game pack of Gemini's units brought into the looks' files (Albert, Dec 23 2026, N852: "Bring them all in. Do all the new art. All the photos. Everything."; E3624).
# A pack is a folder with pack.json and one clear-ground PNG sheet a unit, as the trial's was (his Drive folder "Game pack - trial (Hoplite and Knight)", Dec 22, N844):
# rows front, front-right, right, back-right, back; columns stand, walk1 to walk4, attack1 to attack4, and any other named frames; cell_w, cell_h, feet_x, feet_y.
#   python3 tools/art/pack.py PACK [Unit name ...] [--dry]     every unit of the pack, or those named; --dry reports and writes nothing
# For each unit: the sheet is scaled so its front-right standing frame is the height of the picture the game draws today; every frame is resized with its
# clear ground kept clean, its cloth's blue brought to the game's blue, cropped, stored as webp, and anchored at the sheet's feet; walking frames keep the
# standing frame's body line (Dec 20). The front-right row becomes the look's own frames (poses), the other four its faces (D735). Frames the look has
# today and the pack has not (a Villager's work strips) stay as they are.
import sys, re, json, base64, io, pathlib
import numpy as np, cv2
from PIL import Image
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
K, Q = 1.25, 90                      # the game's test of what is cloth (D490 tint); the webp quality every picture in the book has
ROWS = {'front': 'front', 'front-right': 'frontRight', 'right': 'right', 'back-right': 'backRight', 'back': 'back'}
NAMES = {'Villager': 'vil', 'Villager man': 'vil', 'Villager woman': 'vilw', 'Spearman': 'spear', 'Hoplite': 'hoplite', 'Pikeman': 'pikeman', 'Halberdier': 'halberdier', 'Swordsman': 'sword',
         'Man-at-arms': 'manatarms', 'Archer': 'archer', 'Longbowman': 'longbow', 'Javelineer': 'jav', 'Crossbowman': 'crossbow', 'Arquebusier': 'arquebus', 'Musketeer': 'musketeer',
         'Chariot': 'chariot', 'Horseman': 'horseman', 'Cataphract': 'cata', 'Knight': 'knight', 'Horse archer': 'harcher', 'War elephant': 'elephant', 'Pioneer': 'pioneer',
         'Siege tower': 'stower', 'Catapult': 'catapult', 'Bombard': 'bombard', 'Ballista': 'ballista', 'Trebuchet': 'treb', 'Priest': 'priest', 'Medic': 'medic', 'Spy': 'spy',
         'Scout': 'scout', 'Envoy': 'envoy', 'Caravan': 'caravan', 'Camp wagon': 'wagon', 'Bandit': 'bandit', 'Robber': 'robber', 'Vagabond': 'vagabond', 'Wayfarer': 'wayfarer',
         'Legionary': 'legion', 'Immortal': 'immortal', 'Mali horseman': 'malihorse', 'Deer': 'deer', 'Wolf': 'wolf', 'Bear': 'bear', 'Boar': 'boar', 'Bison': 'bison',
         'Fishing boat': 'fboat', 'War boat': 'wboat', 'Carrack': 'carrack', 'Galleon': 'galleon', 'Ferry': 'ferry'}
BODY = (0.2, 0.55)                   # the band of a figure's height its body line is read from

def dump(o): return json.dumps(o, ensure_ascii=False, separators=(',', ':'))
def pic_of(src): return np.array(Image.open(io.BytesIO(base64.b64decode(src.split(',', 1)[1]))).convert('RGBA'))
def webp(arr): b = io.BytesIO(); Image.fromarray(arr, 'RGBA').save(b, 'WEBP', quality=Q, method=6, exact=False); return b.getvalue()
def cloth(rgba):
    R, G, B, A = [rgba[..., i].astype(np.float32) for i in range(4)]
    return (B > R * K) & (B > G * K) & (G <= B * 0.6) & (A > 200)

def cut(cell, f, blue):
    a = cell.astype(np.float32) / 255; a[..., :3] *= a[..., 3:4]
    w, h = max(1, round(cell.shape[1] * f)), max(1, round(cell.shape[0] * f))
    r = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA); al = np.clip(r[..., 3:4], 1e-6, 1); r[..., :3] /= al; r = np.clip(r, 0, 1)
    rgb = r[..., :3] * 255; m = (rgb[..., 2] > rgb[..., 0] * K) & (rgb[..., 2] > rgb[..., 1] * K); rgb[m] *= blue
    return np.dstack([rgb, r[..., 3] * 255]).round().astype(np.uint8), cell.shape[1] * f / w

def body_x(pic):
    a = pic[..., 3] > 40; ys = a.any(axis=1).nonzero()[0]; top, bot = int(ys[0]), int(ys[-1]); h = bot - top
    return float(a[int(top + BODY[0] * h):int(top + BODY[1] * h) + 1].nonzero()[1].mean())

def look(key):
    p = ROOT / 'books' / 'looks' / f'{key}.js'; s = p.read_text(encoding='utf-8'); m = re.search(r'^ "(X\d+)": (\{.*\})$', s, re.M)
    return p, s, m, json.loads(m.group(2))

def unit(pack, name, P, dry):
    key = NAMES.get(name)
    if not key or not (ROOT / 'books' / 'looks' / f'{key}.js').exists(): return f'{name}: no look of that name in the game; left out'
    path, text, m, e = look(key); v = e['value']; im = np.array(Image.open(pack / P['file']).convert('RGBA')); cw, ch = P['cell_w'], P['cell_h']
    cell = lambda r, c: im[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]
    if 'front-right' not in P['rows'] or 'stand' not in P['cols']: return f'{name}: the sheet has no front-right standing frame; left out'
    fr, st = P['rows'].index('front-right'), P['cols'].index('stand'); ref = cell(fr, st); top = (ref[..., 3] > 8).any(axis=1).nonzero()[0][0]; bot = (ref[..., 3] > 40).any(axis=1).nonzero()[0][-1]   # as a stored picture is cropped: its top at the faintest paint, its foot at the feet's line
    today = pic_of(v['poses']['stand']['src']); f = today.shape[0] / (bot - top + 1)
    tb, sb = cloth(today), cloth(ref); blue = float(np.clip(today[..., 2][tb].mean() / ref[..., 2][sb].mean(), 0.6, 1.0)) if tb.sum() > 40 and sb.sum() > 40 else 1.0
    out, notes, n, size = {}, [], 0, 0
    for r, row in enumerate(P['rows']):
        R = out[ROWS[row]] = {}
        for c, col in enumerate(P['cols']):
            src = cell(r, c)
            if not (src[..., 3] > 24).any(): continue
            if any([(src[0, :, 3] > 24).any(), (src[-1, :, 3] > 24).any(), (src[:, 0, 3] > 24).any(), (src[:, -1, 3] > 24).any()]): notes.append(f'{row} {col} touches its cell\'s edge')
            small, sx = cut(src, f, blue); ys, xs = np.where(small[..., 3] > 8); x0, x1, y0 = xs.min(), xs.max() + 1, ys.min()
            y1 = np.where((small[..., 3] > 40).any(axis=1))[0].max() + 1; pic = small[y0:y1, x0:x1].copy(); pic[pic[..., 3] <= 8] = 0; data = webp(pic)
            low = int((pic_of('x,' + base64.b64encode(data).decode())[..., 3] > 40).any(axis=1).nonzero()[0][-1]) + 1
            if low != pic.shape[0]: pic = pic[:low]; data = webp(pic)
            R[col] = {'src': 'data:image/webp;base64,' + base64.b64encode(data).decode(), 'at': [round(float(P['feet_x'] * f / sx - x0), 1), float(pic.shape[0])], 'body': body_x(pic)}; n += 1; size += len(data)
        if 'stand' in R:
            line = R['stand']['body'] - R['stand']['at'][0]
            for col in R:
                if re.fullmatch(r'walk\d', col): R[col]['at'][0] = round(R[col]['body'] - line, 1)
    pose = lambda q: {'src': q['src'], 'at': q['at']}
    v['poses'] = {**v['poses'], **{k: pose(q) for k, q in out.get('frontRight', {}).items()}}
    v['faces'] = {row: {k: pose(q) for k, q in out[row].items()} for row in ('front', 'right', 'backRight', 'back') if out.get(row)}
    groups = {}
    for col in P['cols']:
        g = re.fullmatch(r'([a-z]+)(\d)', col)
        if g and col in v['poses']: groups.setdefault(g.group(1), []).append(col)
    for g, L in groups.items(): v.setdefault('strips', {})[g] = sorted(L)
    bad = [k for k, L in v.get('strips', {}).items() if not set(L) <= set(v['poses'])]
    if bad: return f'{name}: strips without their frames {bad}; left out'
    note = f' On eight sides from his game pack (Albert, Dec 23 2026, N852; tools/art/pack.py): the sheet\'s front-right row is these frames and its other rows the faces, at {f:.3f} of the sheet.'
    if 'tools/art/pack.py' not in e['name']: e['name'] = e['name'].rstrip() + note
    if 'N852' not in e['cite']: e['cite'] = e['cite'] + ['N852']
    if not dry: path.write_text(text[:m.start()] + f' "{m.group(1)}": ' + dump(e) + text[m.end():], encoding='utf-8')
    return f'{name} -> {key}: {n} pictures, {size // 1024} KB, scale {f:.3f}, cloth x {blue:.3f}' + (''.join(f'\n    note: {x}' for x in notes[:6]) + (f'\n    and {len(notes) - 6} more' if len(notes) > 6 else '') if notes else '')

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]; dry = '--dry' in sys.argv; pack = pathlib.Path(args[0]); J = json.loads((pack / 'pack.json').read_text(encoding='utf-8'))
    for name, P in J.items():
        if args[1:] and name not in args[1:]: continue
        print(unit(pack, name, P, dry))
