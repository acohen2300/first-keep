# A game pack of Gemini's units brought into the looks' files (Albert, Dec 23 2026, N852: "Bring them all in. Do all the new art. All the photos. Everything."; E3624).
# A pack is a folder with pack.json and one clear-ground PNG sheet a unit, as the trial's was (his Drive folder "Game pack - trial (Hoplite and Knight)", Dec 22, N844):
# rows front, front-right, right, back-right, back; columns stand, walk1 to walk4, attack1 to attack4, and any other named frames; cell_w, cell_h, feet_x, feet_y.
#   python3 tools/art/pack.py PACK [Unit name ...] [--dry]     every unit of the pack, or those named; --dry reports and writes nothing
# For each unit: the sheet is scaled so its front-right standing frame is the height of the picture the game draws today; every frame is resized with its
# clear ground kept clean, its cloth's blue brought to the game's blue, cropped, stored as webp, and anchored at the sheet's feet; walking frames keep the
# standing frame's body line (Dec 20). The front-right row becomes the look's own frames (poses), the other four its faces (D735). Frames the look has
# today and the pack has not (a Villager's work strips) stay as they are.
# A pack whose units say "scale": 1 (the art chat's pack of all fifty units, Dec 23, N856) is already at the game's size, its front-right row the frames the game draws
# today with the game's anchor on feet_x, feet_y in every cell. For such a unit nothing is resized. A front-right frame that is the game's own (same size, same anchor,
# the same drawing to within the sheet's 256 colours) is left as the game has it, at full colour; one the pack redrew is taken. The other four rows become the faces,
# their cloth brought to the front-right row's blue (the game colours cloth by its blue, D490 tint, so a side whose cloth is lighter would wear a lighter colour), and
# the frames named well1 to well4 are the Villager's tending strip. Walking and carrying frames keep the standing frame's body line in every row, boats excepted.
import sys, re, json, base64, io, pathlib
import numpy as np, cv2
from PIL import Image
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
K, Q = 1.25, 90                      # the game's test of what is cloth (D490 tint); the webp quality every picture in the book has
ROWS = {'front': 'front', 'front-right': 'frontRight', 'right': 'right', 'back-right': 'backRight', 'back': 'back'}
NAMES = {'Ox': 'ox', 'Villager': 'vil', 'Villager man': 'vil', 'Villager woman': 'vilw', 'Spearman': 'spear', 'Hoplite': 'hoplite', 'Pikeman': 'pikeman', 'Halberdier': 'halberdier', 'Swordsman': 'sword',
         'Man-at-arms': 'manatarms', 'Archer': 'archer', 'Longbowman': 'longbow', 'Javelineer': 'jav', 'Crossbowman': 'crossbow', 'Arquebusier': 'arquebus', 'Musketeer': 'musketeer',
         'Chariot': 'chariot', 'Horseman': 'horseman', 'Cataphract': 'cata', 'Knight': 'knight', 'Horse archer': 'harcher', 'War elephant': 'elephant', 'Pioneer': 'pioneer',
         'Siege tower': 'stower', 'Catapult': 'catapult', 'Bombard': 'bombard', 'Ballista': 'ballista', 'Trebuchet': 'treb', 'Priest': 'priest', 'Medic': 'medic', 'Spy': 'spy',
         'Scout': 'scout', 'Envoy': 'envoy', 'Caravan': 'caravan', 'Camp wagon': 'wagon', 'Trebuchet cart': 'cart', 'Bandit': 'bandit', 'Robber': 'robber', 'Vagabond': 'vagabond', 'Wayfarer': 'wayfarer',
         'Legionary': 'legion', 'Immortal': 'immortal', 'Mali horseman': 'malihorse', 'Deer': 'deer', 'Wolf': 'wolf', 'Bear': 'bear', 'Boar': 'boar', 'Bison': 'bison',
         'Fishing boat': 'fboat', 'War boat': 'wboat', 'Carrack': 'carrack', 'Galleon': 'galleon', 'Ferry': 'ferry'}
BODY = (0.2, 0.55)                   # the band of a figure's height its body line is read from
OFF = 0.25                           # a strip whose first frame stands this far off the unit's other sides, against its standing frame, was drawn at the wrong size
SPECK = 12                           # a detached piece smaller than this is a speck, dropped and not put back
SAME, TONE, CLOTH, LEVEL = 12.0, (0.7, 1.0), 0.05, 75   # a sized pack: two frames are one drawing under this rms of colour; the change of a row's cloth that is believed (the game's own darkening of Gemini's blue is 0.72; a row never needs lightening) and outside which the row is left as it came; the share of a row's solid pixels that must be cloth for its level to be read; the percentile of blue read as its level (the lit cloth)

def tinted(a): R, G, B, A = [a[..., i].astype(np.float32) for i in range(4)]; return (B > R * K) & (B > G * K) & (A > 200)   # the game's own test of cloth (index.html sideOf)
def same(a, at_a, b, at_b):
    """Whether picture b, anchored at at_b, is picture a at at_a: sizes and anchors within a pixel, and the colours where both are solid within SAME, at the best of the nine one-pixel shifts."""
    if abs(a.shape[0] - b.shape[0]) > 1 or abs(a.shape[1] - b.shape[1]) > 1 or abs(at_a[0] - at_b[0]) > 1 or abs(at_a[1] - at_b[1]) > 1: return False
    H, W = max(a.shape[0], b.shape[0]) + 2, max(a.shape[1], b.shape[1]) + 2; A = np.zeros((H, W, 4), np.float32); A[1:1 + a.shape[0], 1:1 + a.shape[1]] = a; best = 1e9
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            Bc = np.zeros((H, W, 4), np.float32); Bc[dy:dy + b.shape[0], dx:dx + b.shape[1]] = b; m = (A[..., 3] > 200) & (Bc[..., 3] > 200)
            if m.sum() > 0.8 * (a[..., 3] > 200).sum(): best = min(best, float(np.sqrt(((A[..., :3] - Bc[..., :3])[m] ** 2).mean())))
    return best < SAME
def mend_columns(cs, pad):
    """A strip the pack cut by equal columns because its figures touched (its note says so): a piece of one figure was left in its neighbour's cell. Each cell is widened by pad on both
    sides; a piece detached from the cell's figure that lies on the cell's left cut is put back on the right of the figure before, one on the right cut on the left of the figure after,
    edge to edge at the same height (the cells share one ground line); a detached speck, anywhere, is dropped. Returns the widened cells and what was done."""
    cs = [np.pad(a, ((0, 0), (pad, pad), (0, 0))) for a in cs]; info, did = [], []
    for a in cs:
        m = (a[..., 3] > 40).astype(np.uint8); k, lab, st, _ = cv2.connectedComponentsWithStats(m, 8); xs = np.where(m.any(axis=0))[0]; info.append((lab, st, 1 + int(st[1:, 4].argmax()), int(xs.min()), int(xs.max())))
    out = [a.copy() for a in cs]; ring = np.ones((3, 3), np.uint8)
    for i, a in enumerate(cs):
        lab, st, main, x0, x1 = info[i]; others = cv2.dilate((lab == main).astype(np.uint8), ring) > 0
        for j in range(1, len(st)):
            if j == main: continue
            px = (cv2.dilate((lab == j).astype(np.uint8), ring) > 0) & ~others & (a[..., 3] > 0); l, r = int(st[j, 0]), int(st[j, 0] + st[j, 2] - 1); to = i + 1 if r >= x1 - 1 else i - 1 if l <= x0 + 1 else None
            out[i][px] = 0
            if to is None or not 0 <= to < len(cs) or st[j, 4] < SPECK: did.append(f'{i + 1}: a speck of {int(st[j, 4])} px dropped'); continue
            dx = info[to][3] - (r + 1) if to > i else info[to][4] + 1 - l; ys, xs = np.where(px); keep = (xs + dx >= 0) & (xs + dx < a.shape[1]); T = out[to]
            src = a[ys[keep], xs[keep]]; free = T[ys[keep], xs[keep] + dx, 3] < src[:, 3]; T[ys[keep][free], xs[keep][free] + dx] = src[free]; did.append(f'{i + 1}: {int(st[j, 4])} px put back on {to + 1}')
    return out, did
def floating():
    """The looks of units that float (tools/check.py walk_lines): their hull is their body, so their moving frames keep the anchors they came with."""
    book = lambda n: json.loads(re.search(r'BOOK\("%s",\s*(\{.*\})\);?\s*$' % n, (ROOT / 'books' / f'{n}.js').read_text(encoding='utf-8'), re.S).group(1))
    fl = {e['look'] for e in book('shells').values() if 'Float' in e.get('ticks', []) and e.get('look')}
    for k in list(fl):
        f = ROOT / 'books' / 'looks' / f'{k}.js'
        if f.exists(): v = look(k)[3]['value']; fl |= set(v.get('ranks') or []) | ({v['alt']} if v.get('alt') else set())
    return fl

def dump(o): return json.dumps(o, ensure_ascii=False, separators=(',', ':'))
def pic_of(src): return np.array(Image.open(io.BytesIO(base64.b64decode(src.split(',', 1)[1]))).convert('RGBA'))
def webp(arr): b = io.BytesIO(); Image.fromarray(arr, 'RGBA').save(b, 'WEBP', quality=Q, method=4, exact=False); return b.getvalue()   # method 4: a hundredth of method 6's time for a picture 1% heavier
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

def sized_unit(pack, name, P, dry, key):
    path, text, m, e = look(key); v = e['value']; im = np.array(Image.open(pack / P['file']).convert('RGBA')); cw, ch, fx, fy = P['cell_w'], P['cell_h'], P['feet_x'], P['feet_y']
    cell = lambda r, c: im[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw]; pose_name = lambda col: re.sub(r'^well(\d)$', r'tend\1', col)   # the Villager's frames at the Well are his tending strip (E3628)
    if 'front-right' not in P['rows'] or 'stand' not in P['cols']: return f'{name}: the sheet has no front-right standing frame; left out'
    was = {k: q for k, q in v['poses'].items() if isinstance(q, dict)}; out, notes, n, size, kept, took, left, floats = {}, list(P.get('notes') or []), 0, 0, [], [], [], key in floating()
    cells, mended, PAD = {}, {}, cw // 2
    for nt in notes:   # a strip the pack says it cut by columns is put back together first
        g = re.match(r'(front-right|front|right|back-right|back) ([a-z]+): figures touch or split .*cut by columns', nt)
        if not g: continue
        cols = [c for c, col in enumerate(P['cols']) if re.fullmatch(g.group(2) + r'\d', col)]; r = P['rows'].index(g.group(1)); fixed, did = mend_columns([cell(r, c) for c in cols], PAD)
        for c, a in zip(cols, fixed): mended[(r, c)] = a
        notes.append(f'{g.group(1)} {g.group(2)} put back together: ' + ('; '.join(did) or 'nothing to move'))
    for r, row in enumerate(P['rows']):
        for c, col in enumerate(P['cols']):
            src, off = (mended[(r, c)], PAD) if (r, c) in mended else (cell(r, c), 0)
            if not (src[..., 3] > 24).any(): continue
            ys, xs = np.where(src[..., 3] > 8); x0, x1, y0 = xs.min(), xs.max() + 1, ys.min(); y1 = np.where((src[..., 3] > 40).any(axis=1))[0].max() + 1
            pic = src[y0:y1, x0:x1].copy(); pic[pic[..., 3] <= 8] = 0; cells[(ROWS[row], pose_name(col))] = (pic, [float(fx + off - x0), float(fy - y0)])
    # the front-right row: a frame that is the game's own stays the game's; a strip the pack redrew is taken only where it sits nearer its other sides than the game's does
    tall = lambda a: int(np.ptp((a[..., 3] > 40).any(axis=1).nonzero()[0])) + 1; mine = {k: pic_of(q['src']) for k, q in was.items()}; take = set(); redrawn = {}
    for (row, k), (pic, at) in cells.items():
        if row != 'frontRight': continue
        if k in was and same(mine[k], was[k]['at'], pic, at): kept.append(k)
        else: redrawn.setdefault(re.sub(r'\d$', '', k), []).append(k)
    for g, ks in redrawn.items():
        if any(k not in was for k in ks) or 'stand' not in mine: take |= set(ks); continue
        rows = [r for r in ('front', 'right', 'backRight', 'back') if (r, 'stand') in cells and all((r, k) in cells for k in ks)]; mean = lambda L: sum(L) / len(L)
        ref = mean([mean([tall(cells[(r, k)][0]) / tall(cells[(r, 'stand')][0]) for k in ks]) for r in rows]) if rows else None
        game, pack = mean([tall(mine[k]) / tall(mine['stand']) for k in ks]), mean([tall(cells[('frontRight', k)][0]) / tall(cells[('frontRight', 'stand')][0]) for k in ks])
        if ref is None or abs(pack - ref) < abs(game - ref): take |= set(ks)
        else: left.append(f'{g} (the game\'s stands {game:.2f} of its standing frame, the pack\'s {pack:.2f}, the other sides {ref:.2f})')
    # a strip drawn at the wrong size on one side: its first frame stands far taller or shorter against that side's standing frame than on the middle of the unit's sides; it is resized to the middle
    fro = lambda k: mine[k] if k in was and k not in take else cells[('frontRight', k)][0]; strips = {}
    for (row, k) in cells:
        g = re.fullmatch(r'([a-z]+)(\d)', k)
        if g and g.group(1) not in ('walk', 'carry'): strips.setdefault(g.group(1), set()).add(k)
    for g, ks in sorted(strips.items()):
        first = sorted(ks)[0]; h = {row: tall(cells[(row, first)][0] if row != 'frontRight' else fro(first)) / tall(cells[(row, 'stand')][0] if row != 'frontRight' else fro('stand')) for row in ROWS.values() if (row, first) in cells and (row, 'stand') in cells}
        if len(h) < 3: continue
        mid = sorted(h.values())[len(h) // 2]
        for row, x in h.items():
            if row == 'frontRight' or abs(x / mid - 1) <= OFF: continue
            f = mid / x
            for k in sorted(ks):
                if (row, k) not in cells: continue
                pic, at = cells[(row, k)]; small, _ = cut(pic, f, 1.0); cells[(row, k)] = (small, [round(at[0] * small.shape[1] / pic.shape[1], 1), round(at[1] * small.shape[0] / pic.shape[0], 1)])
            notes.append(f'{row} {g}: stood {x:.2f} of its standing frame where the unit\'s sides stand {mid:.2f}; resized by {f:.2f}')
    # the cloth's level on each side, read from the frames as they will be drawn: the front-right row from the game's own frames where they are kept (the sheet's 256 colours move pale cloth across the game's test of what is cloth)
    def level(pics):
        blue, solid = [], 0
        for a in pics: t = tinted(a); blue.append(a[..., 2][t]); solid += int((a[..., 3] > 200).sum())
        blue = np.concatenate(blue) if blue else np.zeros(0); return float(np.percentile(blue, LEVEL)) if len(blue) and len(blue) >= CLOTH * solid else None
    lvl = {row: level([fro(k) if row == 'frontRight' else pic for (r2, k), (pic, at) in cells.items() if r2 == row]) for row in ROWS.values()}; base = lvl.get('frontRight')
    tone = {row: base / lvl[row] if base and lvl.get(row) and row != 'frontRight' and TONE[0] <= base / lvl[row] <= TONE[1] else 1.0 for row in ROWS.values()}
    for (row, k), (pic, at) in cells.items():
        R = out.setdefault(row, {}); fr = row == 'frontRight'
        if fr and k in was and k not in take: R[k] = {'src': was[k]['src'], 'at': list(was[k]['at']), 'body': body_x(mine[k]), 'kept': True}; continue
        if tone[row] != 1.0: rgb = pic[..., :3].astype(np.float32); t = (rgb[..., 2] > rgb[..., 0] * K) & (rgb[..., 2] > rgb[..., 1] * K); rgb[t] *= tone[row]; pic[..., :3] = np.clip(rgb.round(), 0, 255).astype(np.uint8)   # every pixel the game would colour, whatever its alpha
        data = webp(pic); R[k] = {'src': 'data:image/webp;base64,' + base64.b64encode(data).decode(), 'at': at, 'body': body_x(pic)}; n += 1; size += len(data)
        if fr: took.append(k)
    for row, R in out.items():
        if 'stand' in R and not floats:   # the walk keeps one body line (Dec 20), in every row (Dec 22)
            line = R['stand']['body'] - R['stand']['at'][0]
            for k in R:
                if re.fullmatch(r'(walk|carry)\d', k) and not R[k].get('kept'): R[k]['at'][0] = round(R[k]['body'] - line, 1)
    pose = lambda q: {'src': q['src'], 'at': q['at']}
    v['poses'] = {**v['poses'], **{k: pose(q) for k, q in out['frontRight'].items() if not q.get('kept')}}
    v['faces'] = {row: {k: pose(q) for k, q in out[row].items()} for row in ('front', 'right', 'backRight', 'back') if out.get(row)}
    for col in map(pose_name, P['cols']):
        g = re.fullmatch(r'([a-z]+)(\d)', col)
        if g and col in v['poses']: L = v.setdefault('strips', {}).setdefault(g.group(1), []); L.append(col) if col not in L else None; L.sort()
    bad = [k for k, L in v.get('strips', {}).items() if not set(L) <= set(v['poses'])] + [f'{row} {k}' for row, R in v['faces'].items() for k in v['poses'] if isinstance(v['poses'][k], dict) and k not in R]
    if bad: return f'{name}: frames missing {bad[:8]}; left out'
    nm = re.sub(r' On eight sides from his game pack \(Albert, Dec 2\d 2026, N852; tools/art/pack\.py\):[^.]*\.( at [0-9.]+ of the sheet\.)?', '', e['name']).replace('; the other sides wait for the eight-sided pack', '')
    if 'faces: ' not in nm: nm = nm.rstrip() + '; faces: the same frames for the front, the right, the back-right and the back, the three left sides being the right ones mirrored (E3608, D735)'
    e['name'] = nm.rstrip() + ' The four other sides are from the art chat\'s pack of all the units (Albert, Dec 23 2026, N852, N856; tools/art/pack.py): already at the game\'s size, their cloth brought to the front-right row\'s blue' + (f'; of the front-right row the pack redrew {", ".join(took)}, the rest are the game\'s own.' if took else '; the front-right row is the game\'s own.')
    e['cite'] = e['cite'] + [c for c in ('N852', 'N856') if c not in e['cite']]
    if not dry: path.write_text(text[:m.start()] + f' "{m.group(1)}": ' + dump(e) + text[m.end():], encoding='utf-8')
    tn = ' '.join(f'{r} x{t:.2f}' for r, t in tone.items() if t != 1.0) or 'cloth as it came'
    return f'{name} -> {key}: {n} pictures, {size // 1024} KB; front-right kept {len(kept)}, taken {took or 0}' + (f', left as the game has it: {"; ".join(left)}' if left else '') + f'; {tn}' + (' (floats)' if floats else '') + ''.join(f'\n    note: {x}' for x in notes)

def unit(pack, name, P, dry):
    key = NAMES.get(name)
    if not key or not (ROOT / 'books' / 'looks' / f'{key}.js').exists(): return f'{name}: no look of that name in the game; left out'
    if P.get('scale') == 1: return sized_unit(pack, name, P, dry, P.get('key') or key)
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
