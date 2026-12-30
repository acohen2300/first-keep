# Albert's building pictures of Dec 24 2026 brought into the Pictures book (N900: his Drive folder "First Keep - Gemini turnarounds"; the sheets as he made them are kept in
# docs/art/blds under names without spaces, each listed below with its name in his Drive). Run again whenever a sheet is redrawn: it writes the same entries anew.
#   python3 tools/art/blds.py [--dry] [--show DIR] [name ...]     every sheet, or those named (wonder, hall, waterhouse, noria, seastakes, anchor, app); --dry measures and writes
#   nothing; --show DIR also saves, for each picture, the picture as stored on grass with its lot's tiles, its anchor and its band drawn over it, to be looked at
# A building's sheet is one picture on white, seen as every building is (from the front corner). For each:
#   the white ground is made clear (tools/art/cut.py matte; here a closed patch of white down to PATCH of the sheet is ground too: the gaps of a railing);
#   its foot is found by rule (foot, below), and the picture is sized so the foot's longer side is its lot's side, the lot read from the Shells book (N901: the rule the
#   Wonder and Hall of v231 follow, measured); at is the foot's middle, band the straight left edge of the foot (none for a round foot, as the Well has none);
#   its cloth's blue is brought to the game's blue (the lit cloth, the 75th percentile of blue among the pixels the game takes for cloth, to D490's level), it is cropped,
#   and stored as webp at the book's quality.
# The Wonder's and the Hall's entries keep the picture they had as their first look, which stands for any people without one, and gain a look for each people (civ, E3760).
# The Sea stakes' sheet holds three views (a run along the tiles, straight across the screen, straight up it), laid by seastakes below; the anchor is a prop (anchor below).
import base64, io, json, math, pathlib, re, sys
import numpy as np, cv2
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cut
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
ART = ROOT / 'docs' / 'art' / 'blds'
PATCH = 12 / (1024 * 1024)   # a closed patch of white this share of the sheet or larger is ground seen through the picture (measured on these sheets: the gaps of the Stupa's rails and the Colosseum's ropes run from 12 px up and reach pure white; the Silver Tree's highlights are under 12 px and do not)
SOLID, FAINT = 128, 8        # a pixel is paint above this alpha; below the second it is nothing (as cut.py)
LEVEL = 75                   # the percentile of blue read as the lit cloth (as pack.py)
STRAIGHT, STEP = (0.4, 0.7), 0.005   # the slopes a sheet may draw a tile's edge at, and the step they are tried by (the game draws it 1 down for 2 across, 0.5; true isometric is 0.577; Gemini's sheets run 0.47 to 0.60)
LOOSE = 0.008                # the outline lies on a line within this share of the foot's width of it (measured on the fourteen sheets: at 0.003 a stair's face outvotes the scalloped foot of the Mali Hall's wall, at 0.012 the lines turn to catch the corners)
SHARE, OFF = 0.2, 0.03       # a round foot: under this share of its width on each front line, and its ends further than this share of its width from where the lines begin (the Stupa: 0.12 and 0.05; the eight-sided deck 0.28; the scalloped wall 0.21 and 0)
PALE, SPECK, FOOT = (0.18, 110), 30, 0.03   # the Sea stakes' drawn water: paint whose colour is under this share of its brightness and brighter than this; a loose piece under this many pixels is dropped; the feet are the paint within this share of the view of its lowest row (or its left edge)
BOAT = 1 / 3                 # the anchor stands this share of a Fishing boat's standing picture
SAFE, RIM = 0.8, 16          # a maskable icon's safe zone: a circle this share of the side across (W3C Web Application Manifest); the app icon's frame is read this many pixels in from its outline
BAND = 0.4                   # a band shorter than this share of the lot's edge is not laid (the check's own floor, v188: two fifths)
SHEETS = [   # (the look it is for, the people it is for, the file in docs/art/blds, its name in his Drive, its Drive id)
    ('wonder', 'roman', 'wonder-colosseum.jpg', 'Wonder - Colosseum.jpg', '117cfU-dtzfE8GHs-SFBSBEEtUhxdv1F6'),
    ('wonder', 'han', 'wonder-weiyang-palace.jpg', 'Wonder - Weiyang Palace.jpg', '1Dyr3UsqiJZqGWv_iQsS9NXo4vdIokbYC'),
    ('wonder', 'persian', 'wonder-apadana.jpg', 'Wonder - Apadana of Persepolis.jpg', '11lgsBpdqtoDMmi1ay3Kwy9jFicGCgdrm'),
    ('wonder', 'mongol', 'wonder-karakorum.jpg', 'Wonder - Karakorum and the Silver Tree.jpg', '17TwtLf2BmI2ajp_VMYPpO1IsKtix7TeZ'),
    ('wonder', 'maurya', 'wonder-great-stupa.jpg', 'Wonder - Great Stupa at Sanchi.jpg', '1H2dF6gNd-JAaqLzzbT8_WOPyXDRkEM84'),
    ('wonder', 'mali', 'wonder-djinguereber.jpg', 'Wonder - Djinguereber Mosque.jpg', '10bVleiqo2O4mdSh_eKA-EDRBNaIunKFU'),
    ('wonder', 'frankish', 'wonder-aachen.jpg', 'Wonder - Palatine Chapel at Aachen.jpg', '1k5Tqhb-BB5x5VUEh9NUUcu8Aw0cI1ulX'),
    ('wonder', 'english', 'wonder-westminster.jpg', 'Wonder - Westminster Abbey.jpg', '1VzAWcMp0aQ6kQ6EIRgo3g6kRBG8jXs4o'),   # its one clock face, not of its time, painted over with the round window drawn beside it (v327)
    ('wonder', 'spartan', 'wonder-amyclae.jpg', 'Wonder - Throne of Apollo at Amyclae.jpg', '15DrIVQTt4QUBTRtXKGtjVa2orVCOY55X'),
    ('hall', 'roman', 'hall-rome.jpg', 'Hall - Rome.jpg', '1zX2Aq_-RvTwUcCFFJqxaubNZ2spETcW5'),
    ('hall', 'han', 'hall-han.jpg', 'Hall - Han.jpg', '1J7UJy7NYXYhHQviIs6hBYOQGdEfIouZ-'),
    ('hall', 'persian', 'hall-persia.jpg', 'Hall - Persia.jpg', '1DXuUzN-7iaEOTgwc9Xh1ieqKklRz45cl'),
    ('hall', 'mongol', 'hall-mongol.jpg', 'Hall - Mongol.jpg', '1_myr9S57FPnY0lOu5-jHFP3xniFhlOKy'),
    ('hall', 'maurya', 'hall-maurya.jpg', 'Hall - Maurya.jpg', '1Z0G-BUw8sVszQxJENjzpiGKeSG9SMQKH'),
    ('hall', 'mali', 'hall-mali.jpg', 'Hall - Mali.jpg', '1B_Pl64fbDDvkFOMFquZs5kDF7KzpaP92'),
    ('hall', 'frankish', 'hall-franks.jpg', 'Hall - Franks.jpg', '1fp9oaZ0nC0wAtR521PZDvojYCtQhZp3z'),
    ('hall', 'english', 'hall-england.jpg', 'Hall - England.jpg', '1v4FRKm1I9bdGWpQMcyL0cJifW296urgL'),
    ('hall', 'spartan', 'hall-sparta.jpg', 'Hall - Sparta.jpg', '14ScckciWo3XxUWyHgmyEiPLlAw9aDTTR'),
    ('waterhouse', None, 'water-house.jpg', 'Water house.jpg', '1O9BoT1WxFvBP3VPLCjAeU87FzyAti9Id'),
    ('noria', None, 'noria.jpg', 'Noria.jpg', '1WG61UbDFdGUSyF4G7BDC13gMkKifDbnK'),
]
RINGS = {'wonder-aachen.jpg'}   # feet read as a ring's though a square front stands before them: the chapel is sixteen-sided behind its two stair towers, so neither of a square's two front edges is there to be found (Dec 30 2026)
STAKES = ('seastakes', 'sea-stakes.jpg', 'Sea stakes.jpg', '1zINLPWgusijOQCDg2jpTQ6wInFepDGJo')
ANCHOR = ('anchor', 'anchor.jpg', 'Anchor.jpg', '1Zqy23hldIwrH7Vdh2RQV9GlA4u_Prq7I')
TITLE = {'waterhouse': ('Water house', 'a stone house under a shingled roof, its spout pouring into a stone basin at its front'), 'noria': ('Noria', 'a wooden wheel of buckets in a timber frame, standing in a square stone basin; no water on the wheel, as it was asked for, since the game takes blue for the side\'s colour')}
NEW = {'waterhouse': 'X150', 'noria': 'X151', 'seastakes': 'X152', 'anchor': 'X153'}   # the codes of the entries this tool adds (X141 to X149 are left to the builds going on beside this one)

def book(n): return json.loads(re.search(r'BOOK\("%s",\s*(\{.*\})\);?\s*$' % n, (ROOT / 'books' / f'{n}.js').read_text(encoding='utf-8'), re.S).group(1))
def keyed(n): return {e['key']: e['value'] for e in book(n).values() if 'key' in e}
D, A, SP = keyed('measure'), keyed('angles'), keyed('sprites'); PX = D['pics']; K, REF = PX['tint']; Q = 90   # Q: the webp quality every picture in the book has
HALF = (PX['q'] * D['tile'] * math.cos(math.radians(A['turn'])), PX['q'] * D['tile'] * math.sin(math.radians(A['turn'])) * math.sin(math.radians(A['rise'])))   # half a tile's diamond in picture pixels, across and down
def tiles(look):
    """A look's lot, in tiles a side: the size its shell names (the Shells book, the Measurements book)."""
    sh = next(e for e in book('shells').values() if e.get('look') == look); return next(e['value'] for c, e in book('measure').items() if c == sh['size'])
def dump(o): return json.dumps(o, ensure_ascii=False, separators=(',', ':'))
def data(arr): return 'data:image/webp;base64,' + base64.b64encode(cut.webp(arr, Q)).decode()
def pic(src): return np.array(Image.open(io.BytesIO(base64.b64decode(src.split(',', 1)[1]))).convert('RGBA'))
def cloth(a): R, G, B = [a[..., i].astype(np.float32) for i in range(3)]; return (B > R * K) & (B > G * K) & (a[..., 3] > 200)   # the game's own test of cloth (index.html sideOf, D490 tint)

def foot(alpha, round=False):
    """A picture's foot, by rule, from its lowest paint in each column (the front outline of what stands on the ground).
    Its two front edges: of the slopes in STRAIGHT, the one at which the most of the outline lies on two lines (within LOOSE of its width), one falling to the right and one
    rising; each line is then laid again through the columns that lie on it, and s, the slope the sheet draws a tile's edge at, is the mean of the two. They are the lines
    the body stands on: a stair standing out of a side, or a wall whose feet are scalloped, does not move them.
    A foot with less than SHARE of its width on each line, and whose ends lie off them (further than OFF of its width), or one named in RINGS (round), is a ring. Its middle M is half way between
    its ends, and its edges are those of the square of tiles that just holds a ring that wide.
    Any other foot (a square, an oblong, an eight-sided deck): M is where the line from the middle of the left edge's stretch, drawn at the right edge's slope, meets the
    line from the middle of the right edge's stretch drawn at the left's; a and b are the lengths of the body's left and right front edges, in pixels across: from M down
    to the right edge's line and to the left's, over the slope. band: the longest unbroken stretch of the left edge the foot keeps to, or of the right edge where a
    stair breaks the left; none where neither is BAND of the lot's edge long, and none for a ring."""
    m = alpha > SOLID; xs = np.where(m.any(0))[0]; x0, x1 = int(xs[0]), int(xs[-1]); W = x1 - x0 + 1; H = m.shape[0]
    sub = m[:, x0:x1 + 1]; has = sub.any(0); low = (H - 1 - np.argmax(sub[::-1], axis=0)).astype(np.float64); x = np.arange(x0, x1 + 1, dtype=np.float64)
    low[~has] = np.interp(x[~has], x[has], low[has]); t = max(1.5, LOOSE * W)
    def line(p):
        """The line the most of the outline lies on: how many columns, and which."""
        ps = np.sort(p); n = np.searchsorted(ps, ps + 2 * t, side='right') - np.arange(len(ps)); i = int(n.argmax()); on = np.abs(p - np.median(ps[i:i + n[i]])) <= t; return int(on.sum()), on
    (_, onL), (_, onR), _ = max(((line(low - k * x), line(low + k * x), k) for k in np.arange(STRAIGHT[0], STRAIGHT[1] + 1e-9, STEP)), key=lambda v: v[0][0] + v[1][0])
    s = float((np.polyfit(x[onL], low[onL], 1)[0] - np.polyfit(x[onR], low[onR], 1)[0]) / 2); cl, cr = float(np.median((low - s * x)[onL])), float(np.median((low + s * x)[onR]))
    onL, onR = np.abs(low - s * x - cl) <= t, np.abs(low + s * x - cr) <= t; xf = (cr - cl) / (2 * s)
    l0, l1, r0, r1 = float(x[onL].min()), min(float(x[onL].max()), xf), max(float(x[onR].min()), xf), float(x[onR].max())
    ring = round or bool(max(onL.sum(), onR.sum()) < SHARE * W and l0 - x0 > OFF * W and x1 - r1 > OFF * W)
    i = int(l0) - x0; j = int(r1) - x0   # each edge runs on outward, past its last column on the line, as far as the outline keeps near it (a corner of rounded stones)
    while i > 0 and abs(low[i - 1] - s * x[i - 1] - cl) <= OFF * W: i -= 1
    while j < W - 1 and abs(low[j + 1] + s * x[j + 1] - cr) <= OFF * W: j += 1
    l0, r1 = float(x[i]), float(x[j])
    if ring:
        M = ((x0 + x1) / 2, (low[0] + low[-1]) / 2); a = b = (x1 - x0) / 2 * math.sqrt(2); band = None
    else:
        mL = ((l0 + l1) / 2, s * (l0 + l1) / 2 + cl); mR = ((r0 + r1) / 2, -s * (r0 + r1) / 2 + cr)
        mx = (mL[1] - mR[1] + s * (mL[0] + mR[0])) / (2 * s); M = (mx, mL[1] - s * (mx - mL[0])); a, b = (cr - (M[1] + s * M[0])) / s, (cl - (M[1] - s * M[0])) / s
        def clear(sign, c, xa, xb):
            """The longest stretch of a front edge the foot keeps to without a break: nothing standing out below the line (a stair), no gap above it wider than a scallop."""
            dev = low - (sign * s * x + c); ok = (dev <= t) & (dev >= -OFF * W) & (x >= xa) & (x <= xb); best, run = (0, 0), None
            for i, v in enumerate(np.append(ok, False)):
                if v and run is None: run = i
                if not v and run is not None: best = max(best, (i - run, run)); run = None
            return float(x[best[1]]), float(x[best[1] + best[0] - 1]) if best[0] else float(x[best[1]])
        band = None
        for sign, c, xa, xb in ((1, cl, l0, l1), (-1, cr, r0, r1)):   # the left edge; the right where a stair stands out of the left (as the Aqueduct's band lies along its right edge)
            u, v = clear(sign, c, xa, xb)
            if v - u >= BAND * max(a, b): band = ((u, sign * s * u + c), (v, sign * s * v + c)); break
    return dict(s=s, M=M, a=a, b=b, band=band, round=ring, on=(float(onL.sum() / W), float(onR.sum() / W)), x=(x0, x1), top=int(np.where(m.any(1))[0][0]))

def level(small):
    """The share a picture's cloth is darkened by to wear the game's blue: its lit cloth (LEVEL) brought down to D490's level; a picture with next to no cloth is left."""
    c = cloth(small); return 1.0 if c.sum() < 40 else float(min(1.0, REF / np.percentile(small[..., 2][c], LEVEL)))

def cropped(im, pts):
    """The picture cut to its paint, bottom row as stored (cut.py stored), and the points moved with it."""
    ys, xs = np.where(im[..., 3] > FAINT); x0, y0 = int(xs.min()), int(ys.min()); im = im[y0:, x0:int(xs.max()) + 1].copy(); im[im[..., 3] <= FAINT] = 0
    im, _, _ = cut.stored(im); return im, [None if p is None else [round(p[0] - x0, 1), round(p[1] - y0, 1)] for p in pts]

def building(look, civ, file):
    """One building sheet as a look: {src, at, band}, with what was measured."""
    n = tiles(look); sheet = cut.matte(str(ART / file), PATCH); ft = foot(sheet[..., 3], file in RINGS); f = n * HALF[0] / max(ft['a'], ft['b'])
    plain = cut.small(sheet, f, 0, None); blue = level(plain); small = cut.small(sheet, f, blue, None) if blue < 1 else plain
    band = ft['band'] and [[p[0] * f, p[1] * f] for p in ft['band']]
    im, (at, b0, b1) = cropped(small, [[ft['M'][0] * f, ft['M'][1] * f]] + (band or [None, None]))
    o = {'src': data(im), 'at': at}
    if band: o['band'] = [b0, b1]
    c = cloth(im); tall = at[1] / (PX['q'] * math.cos(math.radians(A['rise'])))
    said = dict(file=file, look=look, civ=civ, lot=n, scale=round(f, 4), size=[im.shape[1], im.shape[0]], slope=round(ft['s'], 3), round=ft['round'], on=[round(v, 2) for v in ft['on']], sides=[round(ft['a'] * f / HALF[0], 2), round(ft['b'] * f / HALF[0], 2)],
                blue=round(blue, 3), cloth=round(100 * c.sum() / max(1, (im[..., 3] > 200).sum()), 1), tall=round(tall, 1), book=D['lookout']['h'].get(look), kb=len(o['src']) * 3 // 4 // 1024)
    return o, said, im

def shown(im, o, n, path):
    """The picture as stored, on grass, with its lot's tiles, its anchor and its band: to be looked at."""
    pad = 24; w, h = im.shape[1] + 2 * pad, im.shape[0] + 2 * pad + int(n * HALF[1]); bg = np.zeros((h, w, 3), np.uint8); bg[...] = (96, 142, 74)
    ax, ay = o['at'][0] + pad, o['at'][1] + pad; P = lambda i, j: (int(round(ax + (i - j) * HALF[0])), int(round(ay + (i + j) * HALF[1])))
    for k in range(n + 1):
        for a, b in ((P(k - n / 2, -n / 2), P(k - n / 2, n / 2)), (P(-n / 2, k - n / 2), P(n / 2, k - n / 2))): cv2.line(bg, a, b, (60, 100, 50) if 0 < k < n else (240, 220, 60), 1, cv2.LINE_AA)
    al = im[..., 3:4].astype(np.float32) / 255; y0, x0 = pad, pad; bg[y0:y0 + im.shape[0], x0:x0 + im.shape[1]] = (im[..., :3] * al + bg[y0:y0 + im.shape[0], x0:x0 + im.shape[1]] * (1 - al)).astype(np.uint8)
    for a, b in ((P(-n / 2, -n / 2), P(n / 2, -n / 2)), (P(n / 2, -n / 2), P(n / 2, n / 2)), (P(n / 2, n / 2), P(-n / 2, n / 2)), (P(-n / 2, n / 2), P(-n / 2, -n / 2))): cv2.line(bg, a, b, (240, 220, 60), 1, cv2.LINE_AA)
    if o.get('band'): cv2.line(bg, tuple(int(round(v + pad)) for v in o['band'][0]), tuple(int(round(v + pad)) for v in o['band'][1]), (255, 0, 255), 2, cv2.LINE_AA)
    cv2.drawMarker(bg, (int(round(ax)), int(round(ay))), (255, 0, 0), cv2.MARKER_CROSS, 9, 1)
    Image.fromarray(bg).save(path)

def pitch(v):
    """The step of a row of like things along a profile: the lag at which the profile, its drift taken out, best matches itself (between an eighth and a third of its length)."""
    n = len(v); t = np.arange(n); v = v - np.polyval(np.polyfit(t, v, 1), t); v = v - v.mean()
    return max(range(n // 8, n // 3), key=lambda k: float((v[:-k] * v[k:]).sum()) / (n - k))
def hull(pts):
    """The lower hull of points (the largest y), left to right."""
    h = []
    for q in sorted(pts):
        while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0]) >= 0: h.pop()
        h.append(q)
    return h
def seastakes(show=None):
    """The Sea stakes' sheet: three views of five stakes lashed to a rail, left to right a run along the tiles (down to the right), one straight across the screen, one straight
    up it. The ripples drawn round the feet are cleared (PALE: paint with next to no colour that is not dark; the game draws its own water, and at low water the stakes stand on
    sand). Each view is sized so its stakes fall in step from piece to piece: along the tiles the book's own number to a tile (the Sprites book, seastakes n), and for the
    other two the whole number of stakes to a piece's step on the screen that is nearest at that scale (two across, one up: tried a half over as well, the run up the screen
    then closed into one mass); a piece draws all five, so neighbours' stakes fall on each other and a run reads as one fence. The run along the tiles is sheared so the line its feet stand on falls 1 for 2, as a tile's edge does. at: the middle of the line the feet stand
    on, moved for a stepped run by half a step so the pieces of the upper and the lower tiles (or the left and the right) stand on one line, as the Bridge's do.
    The thirty-two looks are ordered as a span's (E3063): sixteen by the four neighbours, then eight for a run across (upper tiles, lower tiles), eight for a run up (left, right)."""
    sheet = cut.matte(str(ART / STAKES[1]), PATCH); rgb = sheet[..., :3]; mx = rgb.max(2); sheet[((mx - rgb.min(2)) < PALE[0] * mx) & (mx > PALE[1]), 3] = 0
    n, lab, st, _ = cv2.connectedComponentsWithStats((sheet[..., 3] > SOLID).astype(np.uint8), 8); sheet[~np.isin(lab, [i for i in range(1, n) if st[i, 4] >= SPECK]), 3] = 0
    figs = cut.figures(sheet); assert len(figs) == 3, f'{len(figs)} views on the sheet, not three'
    def feet(m):   # the line the feet stand on: the longest edge of the lower hull of the lowest paint in each column
        xs = np.where(m.any(0))[0]; h = hull([(int(x), int(np.where(m[:, x])[0][-1])) for x in xs]); return max(zip(h, h[1:]), key=lambda e: e[1][0] - e[0][0])
    step = SP['seastakes']['n']; out = []
    # along the tiles
    A = figs[0]; m = A[..., 3] > SOLID; (x0, y0), (x1, y1) = feet(m); k = (y1 - y0) / (x1 - x0) - HALF[1] / HALF[0]; h, w = m.shape; pad = int(abs(k) * w) + 1
    A = cv2.warpAffine(np.pad(A, ((pad, pad), (0, 0), (0, 0))), np.float32([[1, 0, 0], [-k, 1, k * w / 2]]), (w, h + 2 * pad), flags=cv2.INTER_LINEAR); m = A[..., 3] > SOLID
    top = np.array([np.where(m[:, x])[0][0] for x in np.where(m.any(0))[0]], float); fa = HALF[0] / step / pitch(top); (x0, y0), (x1, y1) = feet(m)
    out.append(('along', A, fa, ((x0 + x1) / 2, (y0 + y1) / 2)))
    # straight across: its feet on the bottom row
    B = figs[1]; m = B[..., 3] > SOLID; top = np.array([np.where(m[:, x])[0][0] for x in np.where(m.any(0))[0]], float); px = pitch(top); fb = HALF[0] / (max(1, round(HALF[0] / (px * fa))) * px)
    ys, xs = np.where(m); low = xs[ys >= ys.max() - FOOT * m.shape[0]]; out.append(('across', B, fb, ((low.min() + low.max()) / 2, float(ys.max()))))
    # straight up: its feet at its left
    C = figs[2]; m = C[..., 3] > SOLID; right = np.array([np.where(m[y])[0][-1] for y in np.where(m.any(1))[0]], float); py = pitch(right); fc = HALF[1] / (max(1, round(HALF[1] / (py * fa))) * py)
    ys, xs = np.where(m); low = ys[xs <= xs.min() + FOOT * m.shape[1]]; out.append(('up', C, fc, (float(xs.min()), (low.min() + low.max()) / 2)))
    pics = {}
    for name, im, f, at in out:
        small = cut.small(im, f, 0, None); small, (p,) = cropped(small, [[at[0] * f, at[1] * f]]); pics[name] = (small, p)
        print(dump(dict(file=STAKES[1], view=name, scale=round(f, 4), size=[small.shape[1], small.shape[0]], at=p)))
        if show: Image.fromarray(small).save(show / f'sea-stakes-{name}.png')
    al, at = pics['along']; pics['alongJ'] = (al[:, ::-1].copy(), [round(al.shape[1] - at[0], 1), at[1]])   # the run down to the left is its mirror
    src = {k: data(v[0]) for k, v in pics.items()}; dx, dy = round(HALF[0] / 2, 1), round(HALF[1] / 2, 1)
    def look(name, mx=0, my=0): a = pics[name][1]; return {'src': src[name], 'at': [round(a[0] - mx, 1), round(a[1] - my, 1)]}
    kinds = {'i': look('along'), 'j': look('alongJ'), 'upper': look('across', 0, dy), 'lower': look('across', 0, -dy), 'left': look('up', dx, 0), 'right': look('up', -dx, 0)}
    def near(r, f, l, b):   # a piece by its four neighbours (down right, down left, up left, up right): the run it lies in, or the bend it makes
        if (r and l) or ((r or l) and not (f or b)) or not (r or f or l or b): return 'i'
        if (f and b) or not (r or l): return 'j'
        return 'upper' if r and f else 'lower' if l and b else 'left' if r and b else 'right'
    looks = [dict(kinds[near(n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1)]) for n in range(16)] + [dict(kinds[k]) for k in ('upper', 'lower', 'left', 'right') for _ in range(4)]
    return NEW['seastakes'], {'key': 'seastakes', 'value': {'span': 1, 'looks': looks}, 'name': 'the Sea stakes\' thirty-two pictures (Albert\'s, drawn by his image model Dec 24 2026, N900: five stakes lashed to a rail, seen for a run along the tiles, straight across the screen and straight up it; his sheet in docs/art/blds, tools/art/blds.py), one for each way a piece\'s four neighbours are pieces of a span (its span, as the Bridge\'s, 0 to 15): the run along the tiles down to the right, its mirror for the run down to the left, and at a bend the view across or up; then sixteen for a stepped run straight across or up the screen, ordered as the Bridge\'s (E3060): across for the upper tiles and the lower, up for the left tiles and the right, each anchored half a step off so the pieces stand on one line; each view sized so its stakes fall in step from piece to piece (three to a tile along the tiles, the Sprites book\'s seastakes n), the ripples round the feet cleared; at: where the tile\'s middle is in it; span: the pieces overlap and get no outline of the game\'s; drawn for a planted piece (E3761); a piece still being planted keeps the game\'s own posts', 'cite': ['N900', 'N847'], 'law': []}

def anchor(show=None):
    """The anchor: a prop, kept plain (never repainted: its iron is near black, which the cloth test would take). Sized against a Fishing boat: a third of the height of her
    standing picture (the looks' file fboat), which is over the least a small thing is drawn to be read at (D680 least, of a man's height). at: the middle of its foot."""
    look = json.loads(re.search(r'^ "X\d+": (\{.*\})$', (ROOT / 'books' / 'looks' / 'fboat.js').read_text(encoding='utf-8'), re.M).group(1))['value']; boat = pic(look['poses']['stand']['src']).shape[0]
    sheet = cut.matte(str(ART / ANCHOR[1]), PATCH); ys = np.where((sheet[..., 3] > SOLID).any(1))[0]; f = boat * BOAT / (ys[-1] - ys[0] + 1)
    small = cut.small(sheet, f, 0, None); m = small[..., 3] > SOLID; yb = int(np.where(m.any(1))[0][-1]); xs = np.where(m[max(0, yb - 1):yb + 1].any(0))[0]
    im, (at,) = cropped(small, [[(xs[0] + xs[-1] + 1) / 2, yb + 1]]); man = pic(json.loads(re.search(r'^ "X\d+": (\{.*\})$', (ROOT / 'books' / 'looks' / 'vil.js').read_text(encoding='utf-8'), re.M).group(1))['value']['poses']['stand']['src']).shape[0]
    print(dump(dict(file=ANCHOR[1], scale=round(f, 4), size=[im.shape[1], im.shape[0]], at=at, boat=boat, least=round(D['shotLook']['least'] * man, 1))))
    if show: Image.fromarray(im).save(show / 'anchor.png')
    return NEW['anchor'], {'key': 'anchor', 'value': {'q': PX['q'], 'prop': 1, 'plain': 1, 'poses': {'stand': {'src': data(im), 'at': at}}}, 'name': f'the anchor\'s picture (Albert\'s, drawn by his image model Dec 24 2026, N900; his ruling that boats, fishing boats too, are to have anchors, N869: "Both - for fishing too."), an iron anchor with its wooden stock and a coil of rope, seen flat on; at q pixels to a world unit, {round(im.shape[0] / PX["q"], 1)} units high: a third of a Fishing boat\'s standing picture, over the least a small thing is drawn to be read at (D680 least); at: the middle of its foot; plain: its own colours whatever the side. Nothing draws it yet: the rule for a boat at anchor is not built', 'cite': ['N900', 'N869'], 'law': []}

def app():
    """The app's icon in the sizes a web app's manifest and an iPhone's home screen ask for, kept beside his original in docs/art/app. Nothing in the page or the manifest names
    them yet. From app-icon.jpg (his rounded square in a gold frame, on white): the white ground made clear and the picture cut to its frame.
    icon-192.png, icon-512.png: the icon, its corners clear (a manifest's purpose "any").
    icon-maskable-512.png: the whole icon inside the circle a mask is sure to keep (four fifths of the side across, the W3C manifest's safe zone), on a ground of the icon's own
    blue to the edges (purpose "maskable").
    apple-touch-icon-180.png: no clear pixels (an iPhone paints them black and rounds the corners itself): the corners filled with the frame's own gold."""
    out = ROOT / 'docs' / 'art' / 'app'; im = cut.matte(str(out / 'app-icon.jpg'), PATCH); ys, xs = np.where(im[..., 3] > SOLID); x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    side = max(x1 - x0, y1 - y0); sq = np.zeros((side, side, 4), np.float32); ox, oy = (side - (x1 - x0)) // 2, (side - (y1 - y0)) // 2; sq[oy:oy + y1 - y0, ox:ox + x1 - x0] = im[y0:y1, x0:x1]
    icon = Image.fromarray(np.clip(sq, 0, 255).astype(np.uint8), 'RGBA'); rgb = sq[..., :3]; solid = sq[..., 3] > 250
    blue = tuple(int(v) for v in np.median(rgb[solid & (rgb[..., 2] > rgb[..., 0] * K) & (rgb[..., 2] > rgb[..., 1] * K)], axis=0))   # the field: the middle colour of what the game would call cloth
    ring = solid & ~cv2.erode(solid.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=RIM).astype(bool); edge = cv2.erode(solid.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=RIM // 4).astype(bool)
    gold = tuple(int(v) for v in np.median(rgb[ring & edge], axis=0))   # the frame: the middle colour of the band just inside the outline
    made = {}
    for n in (192, 512): made[f'icon-{n}.png'] = icon.resize((n, n), Image.LANCZOS)
    r = np.sqrt(((np.argwhere(solid) - (side - 1) / 2) ** 2).sum(1)).max(); k = SAFE * 512 / 2 / r; n = int(side * k); ground = Image.new('RGBA', (512, 512), blue + (255,)); ground.alpha_composite(icon.resize((n, n), Image.LANCZOS), ((512 - n) // 2, (512 - n) // 2)); made['icon-maskable-512.png'] = ground.convert('RGB')
    touch = Image.new('RGBA', (side, side), gold + (255,)); touch.alpha_composite(icon); made['apple-touch-icon-180.png'] = touch.convert('RGB').resize((180, 180), Image.LANCZOS)
    for name, img in made.items(): img.save(out / name)
    print(dump(dict(file='app-icon.jpg', frame=[int(x0), int(y0), int(x1), int(y1)], blue=blue, gold=gold, made={k: list(v.size) for k, v in made.items()})))

def entries(): return {m.group(1): (i, json.loads(m.group(2))) for i, l in enumerate((ROOT / 'books' / 'art.js').read_text(encoding='utf-8').split('\n')) if (m := re.match(r'^ "(X\d+)": (\{.*?\}),?$', l))}
def write(new):
    """The entries {code: entry} put into the Pictures book: one a line, written compact; one the book has is replaced where it stands, a new one goes after the last."""
    p = ROOT / 'books' / 'art.js'; L = p.read_text(encoding='utf-8').split('\n'); at = {c: i for c, (i, _) in entries().items()}; end = max(at.values())
    for c, e in new.items():
        line = f' "{c}": ' + dump(e)
        if c in at: L[at[c]] = line + (',' if at[c] != end else '')
        else: L[end] = L[end].rstrip(',') + ','; end += 1; L.insert(end, line); at[c] = end
    p.write_text('\n'.join(L), encoding='utf-8')
def cited(e, *codes): e['cite'] = e.get('cite', []) + [c for c in codes if c not in e.get('cite', [])]; return e

PEOPLE = '; civ (Dec 24 2026, N900; E3760): '
def peoples(look, made, book):
    """A building's entry with a picture for each people: each goes under the look it stands in for (the entry's one picture, or the last of its looks: the late one), by the people's key."""
    code, e = next((c, e) for c, (_, e) in book.items() if e['key'] == look); v = e['value']; base = v['looks'][-1] if 'looks' in v else v
    base['civ'] = {civ: o for civ, o in made}; words = keyed('words')['civs']; what = 'wonder' if look == 'wonder' else 'hall'
    e['name'] = e['name'].split(PEOPLE)[0] + PEOPLE + 'the picture each people\'s own is drawn from in place of this one, by the people\'s key (the Words book, civs): ' + ', '.join(f"{words[civ][what]} ({civ})" for civ, _ in made) + \
        '; each with its own at and band (a round foot has no band); from his sheets of that day (docs/art/blds), cut, sized to the lot and anchored by rule (tools/art/blds.py, N901); this picture stands for a people that has none'
    return code, cited(e, 'N900', 'N901')
def single(look, o, title, what):
    """A building that had no picture: its entry, new."""
    return NEW[look], {'key': look, 'value': o, 'name': f'the {title}\'s picture (Albert\'s, drawn by his image model Dec 24 2026, N900: {what}; his sheet in docs/art/blds, cut, sized to its lot and anchored by rule, tools/art/blds.py, N901), its pixels: where its lot\'s middle is in it (at), the left edge of its base (band: the left corner, the front corner); drawn in place of the game\'s own drawing, which stands in until the picture is read (E2983); a site shows its frame and then this picture let in from the ground up, as every pictured building\'s does (E1074)', 'cite': ['N900', 'N901'], 'law': []}

def main():
    dry = '--dry' in sys.argv; args = [x for x in sys.argv[1:] if not x.startswith('--')]; show = None
    if '--show' in sys.argv: show = pathlib.Path(sys.argv[sys.argv.index('--show') + 1]); args = [x for x in args if x != str(show)]; show.mkdir(parents=True, exist_ok=True)
    want = lambda k: not args or k in args; book = entries(); new, made = {}, {}
    for look, civ, file, drive, _ in SHEETS:
        if not want(look): continue
        o, said, im = building(look, civ, file); print(dump(said)); made.setdefault(look, []).append((civ, o))
        if show: shown(im, o, said['lot'], show / (file.rsplit('.', 1)[0] + '.png'))
    for look, got in made.items():
        if got[0][0]: c, e = peoples(look, got, book)
        else: c, e = single(look, got[0][1], *TITLE[look])
        new[c] = e
    if want('seastakes'): c, e = seastakes(show); new[c] = e
    if want('anchor'): c, e = anchor(show); new[c] = e
    if want('app') and not dry: app()
    if new and not dry: write(new); print('written: ' + ', '.join(f"{c} {e['key']}" for c, e in new.items()))
if __name__ == '__main__': main()
