# Gemini's raw sheets brought into a look (Albert, Dec 24 2026, N896: his pictures of that day in his Drive folder "First Keep - Gemini turnarounds"; E3608, E3624).
# tools/art/pack.py brings in a pack the art chat has already cut into cells. This takes the pictures as Gemini drew them: white-ground JPEGs, a turnaround of
# five standing figures (front, front-right, right, back-right, back, left to right) and, for one side and one motion, a strip of four figures.
#   python3 tools/art/strips.py DIR [look ...] [--dry]     DIR holds the sheets under the names the Drive gives them; every look of the plan, or those named;
#                                                          --dry reports and writes nothing
# The plan is tools/art/strips.json: for each look, which figure of which sheet is which frame of which row (front, frontRight, right, backRight, back), and
#   into   the file written, when it is not books/looks/<look>.js (a look kept ready outside the game)
#   new    the entry of a look the game has not yet: its code, name, cite, law and value (q, plain, of ...); its poses, faces and strips are made here
#   size   "today": a standing frame that replaces one is as tall as the one the game has; a number: the game's pixels to one pixel of the standing figures' sheet
#   feet   for a row, where the standing figure's feet's middle is on its sheet [x, y], when it is not the middle of the foot of the picture (a cart stands on
#          its wheels and its drawbar reaches below them); where the feet's line is above the picture's foot the row's other frames are laid on the
#          standing frame by their shape, top to bottom, in place of standing on their lowest painted row
#   blue   the look whose blue a new look's cloth is brought to
#   also   pictures kept beside the look that are no frame of it, by group: their sheet and which figure is which (the two oxen drawn for the Pasture's pen)
#   rigid  a thing that rolls and does not bend (a tower, a cart): each rolling frame is scaled by itself to cover what the standing frame covers
#   by     a turnaround sheet that only gives the scale: each row's standing frame, taken from another sheet, is sized to cover what the turnaround's figure of that
#          row covers at size, so that the five sides are one size though each strip was drawn at its own (the boats of Dec 24, v313)
#   float  a hull: every frame of a row is laid on its standing frame by its picture (the hull and the mast do not move, the oars do), its flames left out of the
#          measure of its size (a strip drawn loosing burning arrows covers more than the hull)
#   strips which frames make which strip, when they are not simply the frames of that name in order
#   heads  the sheets were drawn at one size by the same hand (v327): each at size, but for the sheets named here, which drew their figures this many times as large,
#          measured by laying the standing figure's head on theirs. A cloak that flies out covers more and is no measure of a man's size
#   parts  (at the plan's top, by sheet) where two figures of a sheet touch, how they are parted (v358): piece, a blade or the like that one man holds across the next:
#          of, whose it is (the how manyeth figure), poly, the corners round it, on, the line or two lines between which it lies on the other man: there it is lifted off and the
#          other man's paint under it is filled in from about it; cut, a line along which two that only touch are parted; core, points in
#          white patches closed in by flame, the hot middle of a gun's flash and no ground seen through it, which are put back
#   asdrawn the sheets keep their own paints: a figure whose commonest paint is one thing before and another behind (bronze, then leather) has no one main paint
# What is done to a figure, in order. The white ground is cleared (tools/art/cut.py matte), also where it is closed in by the figure: between spokes, between
# reins and neck, between a tail and a leg. The sheet is parted into its figures by connected pieces, so two figures whose columns overlap are still two.
# Each sheet has its own scale: the sheet of a row's standing frame by size; any other sheet so that its figures cover what the standing frame covers (the
# mean of a walking strip, the first frame of any other strip), since a body keeps its area whatever its legs do. Its main paint (a coat, timber) is brought to the look's own, hue,
# saturation and lightness, and the rest of its paints with it (tools/art/level.py's turn): to the frames the row keeps, or else to the front-right row. Its cloth is brought to the look's blue as pack.py does it (D490 tint).
# It is cropped and stored as webp at the book's quality; what the encoder took off its paints and its blue is put on again, so that it reads back at the look's own.
# It is set on its feet: a standing frame at the middle of its foot, every other frame so that its body
# stands where the standing frame's body stands (Dec 20; tools/check.py walk_lines) with its lowest painted row on the feet's line.
import sys, re, json, base64, io, pathlib
import numpy as np, cv2
from PIL import Image
HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import cut, pack, level
CLOSED = 0.000004    # a closed patch of white over this share of the sheet is ground seen through the figure (4 px of a 1344 x 756 sheet; looked at on all twenty sheets of Dec 24: between spokes, between reins and a neck, a tail beside a leg, never paint: nothing on these figures is pure white)
FIGURE = 0.004       # a connected piece over this share of the sheet is a figure
NEAR = 12            # a detached piece this near a figure's box, in the sheet's pixels, is part of it; a smaller one than pack.py's speck is dropped
FEET = 0.35          # the band at a standing figure's foot, its legs, whose painted middle is its feet's middle (seen from a corner an animal's far hooves stand a fifth of its height higher on the picture than its near ones, so the lowest rows alone are its near legs)
BLUE = (0.6, 1.0)    # how far a raw sheet's cloth may be brought down to the look's blue (tools/art/pack.py's own bounds for a pack that is not yet at the game's size)
LAY = 10             # how far, in the game's pixels, a frame is tried up and down when it is laid on its standing frame by shape
MAIN = 15            # degrees of hue either side of a look's commonest hue that count as its main paint
FOUR = ['front', 'right', 'backRight', 'back']
TURN = ['front', 'frontRight', 'right', 'backRight', 'back']   # a turnaround sheet's figures, left to right
FLAME = (225, 60)    # red at least this, and at least this much more red than blue: flame, never timber, in the boats' sheets of Dec 24 (the lightest deck is 205 red)
REACH = 60           # how far, in the game's pixels, a boat's frame is tried on its standing frame

PARTS = json.loads((HERE / 'strips.json').read_text(encoding='utf-8')).get('parts', {})
def parted(im, name):
    """A sheet whose figures touch, parted as the plan says (parts): the picture with what one man holds across the next lifted off, and the pieces lifted, each with whose it is."""
    P = PARTS.get(name) or {}; out = []
    for x, y in P.get('core', []):
        k, lab, st, cen = cv2.connectedComponentsWithStats((im[..., 3] <= 40).astype(np.uint8), 4); i = 1 + int(np.argmin(np.hypot(cen[1:, 0] - x, cen[1:, 1] - y))); wide = cv2.dilate((lab == i).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        im = im.copy(); al = im[..., 3][wide][:, None] / 255; im[wide, :3] = im[wide, :3] * al + 255 * (1 - al); im[wide, 3] = 255
    for w in P.get('piece', []):
        M = np.zeros(im.shape[:2], np.uint8); cv2.fillPoly(M, [np.array(w['poly'], np.int32)], 1); M = (M > 0) & (im[..., 3] > 8); L = im.copy(); L[~M] = 0; out.append((w['of'], L))
        ys, xs = np.mgrid[0:im.shape[0], 0:im.shape[1]]; at = lambda l: l[0][0] + (ys - l[0][1]) * (l[1][0] - l[0][0]) / (l[1][1] - l[0][1]); on = M & (xs >= at(w['on'][0])) & ((xs <= at(w['on'][1])) if len(w['on']) > 1 else True)
        rgb = cv2.inpaint(im[..., :3].clip(0, 255).astype(np.uint8), (cv2.dilate(on.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0).astype(np.uint8), 5, cv2.INPAINT_TELEA); im = im.copy(); im[..., :3][on] = rgb[on]; im[..., 3][on] = 255; im[M & ~on] = 0
    for a, b in P.get('cut', []):
        C = np.zeros(im.shape[:2], np.uint8); cv2.line(C, tuple(a), tuple(b), 1, 3); im = im.copy(); im[C > 0] = 0
    return im, out
def figures(path):
    """The sheet's figures, left to right: [(RGBA picture cropped to the figure, uint8, (x0, y0) of the crop on the sheet)], and what was dropped."""
    im, lifted = parted(cut.matte(str(path), CLOSED), pathlib.Path(path).name); m = (im[..., 3] > 40).astype(np.uint8); k, lab, st, cen = cv2.connectedComponentsWithStats(m, 8); H, W = m.shape
    big = sorted((i for i in range(1, k) if st[i, 4] > FIGURE * H * W), key=lambda i: st[i, 0]); owner, said = {i: i for i in big}, []
    for i in range(1, k):
        if i in owner: continue
        cx, cy = cen[i]; d = [max(st[b, 0] - cx, cx - (st[b, 0] + st[b, 2]), 0) + max(st[b, 1] - cy, cy - (st[b, 1] + st[b, 3]), 0) for b in big]; j = int(np.argmin(d))
        if st[i, 4] >= pack.SPECK and d[j] <= NEAR: owner[i] = big[j]
        elif st[i, 4] >= pack.SPECK: said.append(f'a stray piece of {int(st[i, 4])} px at {int(cx)},{int(cy)} dropped')
    out, ring = [], np.ones((3, 3), np.uint8)
    for n, b in enumerate(big):
        mine = np.isin(lab, [i for i, o in owner.items() if o == b]); soft = (cv2.dilate(mine.astype(np.uint8), ring) > 0) & ~((lab > 0) & ~mine)   # the figure with its soft rim, less any other piece
        whole = im
        for of, L in lifted:   # what he holds across the next man is his again
            if of == n + 1: whole = whole.copy(); k = L[..., 3] > 8; whole[k] = L[k]; soft = soft | k
        ys, xs = np.where(soft & (whole[..., 3] > 8)); x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        a = whole[y0:y1, x0:x1].copy(); a[~soft[y0:y1, x0:x1]] = 0; out.append((a.clip(0, 255).astype(np.uint8), (int(x0), int(y0))))
    return out, said

def main_paint(frames):
    """A look's main paint (a horse's coat, a tower's timber) over these pictures: of the coloured pixels that are not cloth (tools/art/level.py's test of both), those within
    MAIN of the commonest hue; their middle hue, saturation and lightness, or None where there is too little. The mean over every paint, level.py's measure for a boat, moves
    with how much mane, boot and skin a frame happens to show: brought to it, the Scout's horse trotted a paler coat than it stood in."""
    hs, ss, vs = [], [], []
    for a in frames:
        m = (a[..., 3] > 200) & ~level.cloth(a); h, s, v = level.hsv(a[..., :3][m] / 255.0); k = (s > level.COLOUR) & (v > level.DARK); hs.append(h[k]); ss.append(s[k]); vs.append(v[k])
    if not hs or sum(len(x) for x in hs) <= 200: return None
    h, s, v = np.concatenate(hs), np.concatenate(ss), np.concatenate(vs); n = np.bincount((h * 72).astype(int) % 72, minlength=72).astype(float); mode = (int(np.argmax(n + np.roll(n, 1) + np.roll(n, -1))) + 0.5) / 72
    d = (h - mode + 0.5) % 1 - 0.5; k = np.abs(d) < MAIN / 360
    return float((mode + np.median(d[k])) % 1), float(np.median(s[k])), float(np.median(v[k]))
solid = lambda a: int((a[..., 3] > 128).sum())
def hull(a):
    """A boat's own cover: its solid pixels less its flames."""
    r, b = a[..., 0].astype(int), a[..., 2].astype(int); return int(((a[..., 3] > 128) & ~((r >= FLAME[0]) & (r - b >= FLAME[1]))).sum())
def alone(a):
    """A boat's figure less what the boat before it on the sheet let fly: a piece detached from the hull that begins before the hull's own first column (every boat drawn looks to the right)."""
    k, lab, st, _ = cv2.connectedComponentsWithStats((a[..., 3] > 40).astype(np.uint8), 8)
    if k < 3: return a
    m = 1 + int(st[1:, 4].argmax()); out = a.copy(); ring = np.ones((3, 3), np.uint8); keep = cv2.dilate((lab == m).astype(np.uint8), ring) > 0
    for i in range(1, k):
        if i != m and st[i, 0] < st[m, 0]: out[(cv2.dilate((lab == i).astype(np.uint8), ring) > 0) & ~keep] = 0
    return out
def onto(st, at, a):
    """Where a boat's frame stands when its picture lies best on its standing frame's: the shift at which the most of their drawing agrees (their dark lines, by correlation)."""
    ink = lambda p: ((p[..., 3] > 128) * (255 - p[..., :3].astype(np.float32).mean(2))) / 255
    S, F = ink(st), ink(a); H, W = max(S.shape[0], F.shape[0]) + 2 * REACH, max(S.shape[1], F.shape[1]) + 2 * REACH; big = np.zeros((H + REACH, W + REACH), np.float32); oy, ox = REACH, REACH
    big[oy:oy + S.shape[0], ox:ox + S.shape[1]] = S; r = cv2.matchTemplate(big, F.astype(np.float32), cv2.TM_CCORR); _, _, _, (x, y) = cv2.minMaxLoc(r); return [round(ox + at[0] - x, 1), round(oy + at[1] - y, 1)]
tall = lambda a: int(np.ptp((a[..., 3] > 40).any(axis=1).nonzero()[0])) + 1
def blue_of(pics):
    """The blue of the lit cloth over these pictures (pack.py's measure: the 75th percentile of blue over the pixels the game would colour), or None where under a twentieth is cloth."""
    b, n = [], 0
    for a in pics: t = pack.tinted(a); b.append(a[..., 2][t]); n += int((a[..., 3] > 200).sum())
    b = np.concatenate(b) if b else np.zeros(0); return float(np.percentile(b, pack.LEVEL)) if len(b) and len(b) >= pack.CLOTH * n else None
def crop(a):
    """The picture as the book stores it: cut at its faintest paint above and beside, at its feet's line below. Gives the picture and what was cut off its left and top."""
    ys, xs = np.where(a[..., 3] > 8); x0, y0 = int(xs.min()), int(ys.min()); a = a[y0:, x0:xs.max() + 1]; low = int(np.where((a[..., 3] > 40).any(1))[0].max()) + 1; a = a[:low].copy(); a[a[..., 3] <= 8] = 0
    return a, x0, y0
def stored(a):
    """The picture as webp, and as it reads back (the encoder can soften the last row, so it is cut again at the feet's line it reads back with)."""
    data = pack.webp(a); back = np.array(Image.open(io.BytesIO(data)).convert('RGBA')); low = int((back[..., 3] > 40).any(1).nonzero()[0][-1]) + 1
    if low != a.shape[0]: a = a[:low]; data = pack.webp(a); back = np.array(Image.open(io.BytesIO(data)).convert('RGBA'))
    return 'data:image/webp;base64,' + base64.b64encode(data).decode(), back, len(data)
def settle(pics, ref, base):
    """The pictures stored, their main paint at ref and their cloth's blue at base as they read back. The encoder takes a twentieth off a paint's saturation and a little off
    its lightness (measured on the Scout's coat), so what is brought to the look's paints before storing reads back short of them: the pictures are stored, read, and the
    shortfall put on again, until what reads back is within a hundredth (and a degree of hue) or three times over. Gives {name: (src, the picture as it reads back, bytes,
    cut off its left, cut off its top)} and what was done."""
    turn, sat, light, tone, how = 0.0, 1.0, 1.0, 1.0, []
    for go in range(4):
        done = {}
        for k, a in pics.items():
            if (turn, sat, light) != (0.0, 1.0, 1.0): a = level.level(a.astype(np.float32), turn, sat, light).round().clip(0, 255).astype(np.uint8)
            if tone != 1.0: a = a.copy(); rgb = a[..., :3].astype(np.float32); t = (rgb[..., 2] > rgb[..., 0] * pack.K) & (rgb[..., 2] > rgb[..., 1] * pack.K); rgb[t] *= tone; a[..., :3] = np.clip(rgb.round(), 0, 255).astype(np.uint8)   # every pixel the game would colour, whatever its alpha (pack.py)
            c, x0, y0 = crop(a); src, back, nb = stored(c); done[k] = (src, back, nb, x0, y0)
        mine = main_paint([d[1].astype(np.float32) for k, d in done.items() if k == 'stand' or k.startswith('walk')]) if ref else None; lvl = blue_of([d[1] for d in done.values()]) if base else None
        dh, ks, kv = ((ref[0] - mine[0] + 0.5) % 1 - 0.5, ref[1] / mine[1], ref[2] / mine[2]) if ref and mine else (0.0, 1.0, 1.0); kt = base / lvl if base and lvl else 1.0
        want = float(np.clip(tone * kt, *BLUE))
        if go == 3 or (abs(dh) * 360 < 1 and abs(ks - 1) < 0.01 and abs(kv - 1) < 0.01 and abs(want / tone - 1) < 0.01): break
        turn, sat, light, tone = turn + dh, sat * ks, light * kv, want
    if ref and mine: how.append(f'paints hue {turn * 360:+.1f} degrees, saturation x {sat:.2f}, lightness x {light:.2f} (as stored within {abs(dh) * 360:.1f} degrees, {abs(ks - 1):.1%} and {abs(kv - 1):.1%} of the look\'s)')
    if base and lvl: how.append(f'cloth x {tone:.2f} (as stored its blue {lvl:.0f}, the look\'s {base:.0f})' + ('' if BLUE[0] < tone * kt <= BLUE[1] * 1.01 else f'; x {tone * kt:.2f} asked for, outside what is believed'))
    elif base and not lvl: how.append('under a twentieth of it is cloth; its blue is left as it came')
    return done, how
def feet_x(a):
    m = a[..., 3] > 40; return round(float(m[int(m.shape[0] * (1 - FEET)):].nonzero()[1].mean()) * 2) / 2
def lay(st, at, a, x):
    """Where down a frame its standing frame's feet's line falls, the frame's body already standing at x: the place that lays the most of its shape on the standing frame's."""
    S, F = st[..., 3] > 128, a[..., 3] > 128; pad = max(S.shape[0], F.shape[0], S.shape[1], F.shape[1]) + LAY + 2; C = np.zeros((2 * pad, 2 * pad), bool); sx, sy = pad - int(round(at[0])), pad - int(round(at[1])); C[sy:sy + S.shape[0], sx:sx + S.shape[1]] = S; best = (-1, at[1])
    for y in range(int(round(at[1])) - LAY, int(round(at[1])) + LAY + 1):
        T = np.zeros_like(C); fx, fy = pad - int(round(x)), pad - y; T[fy:fy + F.shape[0], fx:fx + F.shape[1]] = F; s = (C & T).sum() / (C | T).sum()
        if s > best[0]: best = (s, float(y))
    return best[1]

def bring(DIR, key, P, dry, cache):
    path = ROOT / (P.get('into') or f'books/looks/{key}.js'); fresh = not path.exists()
    if fresh:
        if 'new' not in P: return f'{key}: no look of that name in the game and no new entry in the plan; left out'
        code, e, text, m = P['new']['code'], {'key': key, 'value': dict(P['new']['value']), 'name': P['new']['name'], 'cite': list(P['new']['cite']), 'law': list(P['new'].get('law', []))}, None, None
    else:
        text = path.read_text(encoding='utf-8'); m = re.search(r'^ "(X\d+)": (\{.*\})$', text, re.M); code, e = m.group(1), json.loads(m.group(2))
    v = e['value']; was = {'frontRight': dict(v.get('poses') or {}), **{r: dict(F) for r, F in (v.get('faces') or {}).items()}}; q_of = lambda o: pack.pic_of(o['src'])
    def fig(name, n):
        if name not in cache: cache[name] = figures(DIR / name)
        F, said = cache[name]
        if not 1 <= n <= len(F): raise SystemExit(f'{key}: {name} has {len(F)} figures, figure {n} asked for')
        return (alone(F[n - 1][0]), F[n - 1][1]) if P.get('float') else F[n - 1]
    cov = hull if P.get('float') else solid; said, out, n_pics, size = [], {}, 0, 0; own = [level.pic(o['src']) for k, o in was['frontRight'].items() if isinstance(o, dict) and (k == 'stand' or k.startswith('walk'))]; ref_paint = main_paint(own) if own and 'frontRight' not in P['rows'] else None
    for row in ['frontRight'] + FOUR:
        R = P['rows'].get(row)
        if not R: continue
        # which figure is which frame
        frames = []   # (name, sheet, figure number, strip)
        for strip, spec in R.items():
            name = spec[0]; ns = spec[1] if len(spec) > 1 else None
            if strip == 'stand': frames.append(('stand', name, ns or 1, strip)); continue
            if ns is None: ns = list(range(1, len((cache.get(name) or cache.setdefault(name, figures(DIR / name)))[0]) + 1))
            frames += [(f'{strip}{i + 1}', name, n, strip) for i, n in enumerate(ns)]
        new_stand = next((f for f in frames if f[0] == 'stand'), None); kept = {k: o for k, o in was.get(row, {}).items() if isinstance(o, dict) and k not in {f[0] for f in frames}}
        if not new_stand and 'stand' not in kept: return f'{key} {row}: no standing frame, drawn or kept; left out'
        # each sheet's scale
        scale = {}
        if new_stand:
            a, _ = fig(new_stand[1], new_stand[2])
            if P.get('heads') is not None: scale[new_stand[1]] = float(P['size']) / P['heads'].get(new_stand[1], 1)
            elif P.get('size') == 'today':
                if not isinstance(was.get(row, {}).get('stand'), dict): return f'{key} {row}: size is today and the game has no standing frame on that row; left out'
                scale[new_stand[1]] = tall(q_of(was[row]['stand'])) / tall(a)
            elif P.get('by'): t, _ = fig(P['by'], TURN.index(row) + 1); scale[new_stand[1]] = float(P['size']) * (cov(t) / cov(a)) ** 0.5
            elif isinstance(P.get('size'), (int, float)): scale[new_stand[1]] = float(P['size'])
            else: return f'{key}: the plan gives no size for a new standing frame; left out'
            cover = cov(a) * scale[new_stand[1]] ** 2
        else: cover = cov(q_of(kept['stand']))
        for strip in dict.fromkeys(f[3] for f in frames if f[3] != 'stand'):
            for name in dict.fromkeys(f[1] for f in frames if f[3] == strip):
                if name in scale: continue
                if P.get('heads') is not None: scale[name] = float(P['size']) / P['heads'].get(name, 1); continue
                A = [cov(fig(f[1], f[2])[0]) for f in frames if f[3] == strip and f[1] == name]; scale[name] = (cover / (sum(A) / len(A) if strip in ('walk', 'carry') else A[0])) ** 0.5
        # the figures at the game's size
        pics = {}
        for fname, name, n, strip in frames:
            a, off = fig(name, n); f = (cover / solid(a)) ** 0.5 if P.get('rigid') and strip in ('walk', 'carry') else scale[name]   # a rigid thing rolling: each frame covers what the standing frame covers
            small, sx = pack.cut(a, f, 1.0); pics[fname] = [small, off, f, name]
        # its main paint brought to the look's own (to the frames this row keeps, or else to the front-right row's) and its cloth to the look's blue, as stored
        ref = None if P.get('asdrawn') else main_paint([level.pic(o['src']) for k, o in kept.items() if k == 'stand' or k.startswith('walk')]) if any(k == 'stand' or k.startswith('walk') for k in kept) else ref_paint; base = None
        if not v.get('plain'):
            base = blue_of([q_of(o) for o in kept.values()]) or out.get('__blue')
            if base is None and row != 'frontRight' and any(isinstance(o, dict) for o in was.get('frontRight', {}).values()): base = blue_of([q_of(o) for o in was['frontRight'].values() if isinstance(o, dict)])
            if base is None and P.get('blue'): base = blue_of([q_of(o) for o in pack.look(P['blue'])[3]['value']['poses'].values() if isinstance(o, dict)])
            if row == 'frontRight' and 'stand' in pics: out['__blue'] = base
        done, how = settle({k: p[0] for k, p in pics.items()}, ref, base); said += [f'{row}: {x}' for x in how]; n_pics += len(done); size += sum(d[2] for d in done.values())
        if row == 'frontRight' and ref_paint is None: ref_paint = main_paint([d[1].astype(np.float32) for k, d in done.items() if k == 'stand' or k.startswith('walk')] or [level.pic(o['src']) for k, o in kept.items() if k == 'stand' or k.startswith('walk')])
        # set on its feet
        O = out.setdefault(row, {}); st = None
        if new_stand:
            src, back, nb, x0, y0 = done['stand']; off, f = pics['stand'][1], pics['stand'][2]; feet = (P.get('feet') or {}).get(row)
            at = [round((feet[0] - off[0]) * f - x0, 1), round((feet[1] - off[1]) * f - y0, 1)] if feet else [feet_x(back), float(back.shape[0])]
            O['stand'] = {'src': src, 'at': at}; st = (back, at)
        else: st = (q_of(kept['stand']), list(kept['stand']['at']))
        line = pack.body_x(st[0]) - st[1][0]; laid = st[1][1] < st[0].shape[0] - 1.5   # the feet's line is above the picture's foot: something reaches below the feet
        for fname in pics:
            if fname == 'stand': continue
            src, back, nb, x0, y0 = done[fname]; x = round(pack.body_x(back) - line, 1)
            O[fname] = {'src': src, 'at': onto(st[0], st[1], back) if P.get('float') else [x, lay(st[0], st[1], back, x) if laid else float(back.shape[0])]}
        said.append(f'{row}: ' + ', '.join(f'{name} x {s:.3f}' for name, s in scale.items()) + (f' (rolling, each frame by itself: {min(p[2] for k, p in pics.items() if k.startswith("walk")):.3f} to {max(p[2] for k, p in pics.items() if k.startswith("walk")):.3f})' if P.get('rigid') and any(k.startswith('walk') for k in pics) else '') + f'; standing {st[0].shape[1]}x{st[0].shape[0]} at {st[1]}' + (', kept' if not new_stand else '') + '; ' + ', '.join(f'{k} {pack.pic_of(o["src"]).shape[1]}x{pack.pic_of(o["src"]).shape[0]} at {o["at"]}' for k, o in O.items() if k != 'stand'))
    out.pop('__blue', None)
    for group, G in (P.get('also') or {}).items():   # pictures kept beside the look that are no frame of it (an ox for the Pasture's pen): sized to cover what the front-right standing frame covers, their paints brought to the front-right row's
        stand = pack.pic_of((out.get('frontRight') or was['frontRight'])['stand']['src']); f = (solid(stand) / solid(fig(G['sheet'], next(iter(G['frames'].values())))[0])) ** 0.5; O = v.setdefault(group, {})
        done, how = settle({k: pack.cut(fig(G['sheet'], n)[0], f, 1.0)[0] for k, n in G['frames'].items()}, ref_paint, None); said += [f'{group}: {x}' for x in how]
        for k, (src, back, nb, x0, y0) in done.items(): O[k] = {'src': src, 'at': [feet_x(back), float(back.shape[0])]}; n_pics += 1; size += nb
        said.append(f'{group}: {G["sheet"]} x {f:.3f}; ' + ', '.join(f'{k} {pack.pic_of(o["src"]).shape[1]}x{pack.pic_of(o["src"]).shape[0]} at {o["at"]}' for k, o in O.items()))
    for name in dict.fromkeys([s[0] for R in P['rows'].values() for s in R.values()] + [G['sheet'] for G in (P.get('also') or {}).values()]): said += [f'{name}: {x}' for x in cache[name][1]]
    # into the look
    v['poses'] = {**(v.get('poses') or {}), **out.get('frontRight', {})}; F = v.get('faces') or {}
    v['faces'] = {r: {**(F.get(r) or {}), **out.get(r, {})} for r in FOUR if F.get(r) or out.get(r)}
    St = v.setdefault('strips', {})
    for k in v['poses']:
        g = re.fullmatch(r'([a-z]+)(\d)', k)
        if g and k not in St.setdefault(g.group(1), []): St[g.group(1)] = sorted(St[g.group(1)] + [k])
    if P.get('strips'): v['strips'] = {**{k: f for k, f in St.items() if k in ('walk',)}, **P['strips']}
    own = [k for k, o in v['poses'].items() if isinstance(o, dict)]; bad = [f'{r} {k}' for r in FOUR for k in own if k not in (v['faces'].get(r) or {})] + [f'{r} {k}' for r in FOUR for k in (v['faces'].get(r) or {}) if k not in own]
    if bad: return f'{key}: frames one row has and another has not: {bad[:8]}; left out'
    note = P.get('note')
    if note and note not in e['name']: e['name'] = e['name'].rstrip() + ' ' + note
    e['cite'] = e['cite'] + [c for c in P.get('cite', []) if c not in e['cite']]
    if not dry:
        line = f' "{code}": ' + pack.dump(e)
        if fresh: path.parent.mkdir(parents=True, exist_ok=True); path.write_text(f'// Book · X Pictures, one look: a unit\'s frames in a file of their own, read by the page when a unit first wears them (E3624; D740). The code is the Pictures book\'s. Edit here only.\nBOOK("look_{key}", {{\n{line}\n}});\n', encoding='utf-8')
        else: path.write_text(text[:m.start()] + line + text[m.end():], encoding='utf-8')
    return f'{key} -> {path.relative_to(ROOT)}: {n_pics} pictures, {size // 1024} KB' + (' (a new look)' if fresh else '') + ''.join(f'\n    {x}' for x in said)

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]; dry = '--dry' in sys.argv; DIR = pathlib.Path(args[0]); plan = json.loads((HERE / 'strips.json').read_text(encoding='utf-8')); cache = {}
    for key, P in plan['looks'].items():
        if args[1:] and key not in args[1:]: continue
        print(bring(DIR, key, P, dry, cache))
