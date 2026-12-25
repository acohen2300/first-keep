# The Wall's, the Gate's and the Palisade's pictures built from his kit sheets (Albert, Dec 24 2026, N891: his wall kit, palisade kit and three-tile gatehouse, drawn by
# Gemini; N878: "The walls are still not smooth. And the gates are still crooked."; N892: the gatehouse about twice the wall's height).
#   python3 tools/art/kit.py [--dry] [--sheet OUT.png] [--mock OUT.png] [SHEETS]
# SHEETS is the folder of the five sheets (docs/art/kit if not given): wall-kit.jpg, palisade-kit.jpg, gatehouse-3-tile.jpg, wall-kit-extra-pieces.jpg,
# palisade-kit-extra-pieces.jpg (his Drive's "Wall kit.jpg" and so on, named without spaces), each on a white ground. It writes the thirty-two looks of X97 (wall), X98 (gate) and X99 (palisade) into books/art.js with their names; --dry writes nothing; --sheet saves the looks side by side, numbered, their anchors marked; --mock saves walls put together from the looks as the game puts them together.
#
# The game's geometry is read from the books, not typed here: a tile (D12), the grid's turn and the camera's rise (A1, A2), a building picture's pixels to the unit (D490 q),
# the heights (D312) and the share of them a wall is drawn at (D709). A tile's run along either run of the tiles is RUN pixels across the screen and DROP down it; a step of
# a run laid straight across the screen is RUN wide, and a step of one laid straight up it DROP tall.
# How a section is cut: the white ground is made clear (tools/art/cut.py matte); the piece's foot line gives its slant, which is sheared to the game's (the sheet is drawn a
# little steeper); its battlements (or stakes) give its rhythm, and it is sized so a whole number of them is one tile's run; one tile is taken between two battlements'
# middles and its far edge is faded into the art one tile before, so a piece's two edges are the same drawing and neighbours meet without a seam; the wall is then raised
# to the book's height by repeating its own courses above its foot, column by column, so the courses keep their slant.
import base64, io, json, math, pathlib, re, sys
import numpy as np, cv2
from PIL import Image, ImageDraw
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cut

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
Q_WEBP = 90                # the webp quality every picture in the book has (tools/art/pack.py)
LAP = 0.1                  # chosen: how far a piece's picture runs on past its tile on each side, as a share of the run, so neighbours overlap and no gap shows between them at any zoom
FADE = 0.16                # chosen: the share of the run over which a piece's far edge is faded into the art one tile before
TWICE = 2                  # the gatehouse stands this many times the wall's drawn height (his ruling, N892: "The twice as tall thing.")
DOORS = 1 / 3              # chosen: the share of the gatehouse's raising given to its doors (their planks' rows repeated), the rest to the stone above the arch: at a third the arch clears a man standing

def book(name):
    return json.loads(re.search(r'BOOK\("\w+",\s*(\{.*\})\);?\s*$', (ROOT / 'books' / f'{name}.js').read_text(encoding='utf-8'), re.S).group(1))
def keyed(b, key): return next(e['value'] for e in b.values() if e.get('key') == key)
_M, _A = book('measure'), book('angles')
TILE, PX, TURN, RISE, DRAWN, HIGH = keyed(_M, 'tile'), keyed(_M, 'pics'), math.radians(keyed(_A, 'turn')), math.radians(keyed(_A, 'rise')), keyed(_M, 'drawnAt'), keyed(_M, 'lookout')['h']
Q = PX['q']
RUN, DROP = TILE * math.cos(TURN) * Q, TILE * math.sin(TURN) * math.sin(RISE) * Q   # one tile along the tiles, on the screen: across and down, in picture pixels
SLANT = DROP / RUN                                                                # so a wall along the tiles rises one in two
WALL_H = HIGH['wall'] * DRAWN * Q                                                 # the wall's drawn height in picture pixels (E3552)

# ── pictures: float arrays, height x width x 4, colour already multiplied by its alpha (so scaling and fading never bleed the clear ground in)
def premul(a): b = a.astype(np.float32).copy(); b[..., :3] *= b[..., 3:4] / 255; return b
def plain(a):
    al = np.clip(a[..., 3:4], 1e-3, 255); o = a.copy(); o[..., :3] = np.clip(a[..., :3] * 255 / al, 0, 255); o[..., 3] = np.clip(a[..., 3], 0, 255); o = o.round().astype(np.uint8); o[o[..., 3] <= 8] = 0; return o
def solid(a, t=128): return a[..., 3] > t
def sized(a, f): return cv2.resize(a, (max(1, round(a.shape[1] * f)), max(1, round(a.shape[0] * f))), interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
def window(a, x0, y0, w, h, slant=0.0):
    """The w x h window of picture a whose top left is at (x0, y0), to a fraction of a pixel; slant shears it on the way: each column of the window is set `slant` lower than the one before it."""
    return cv2.warpAffine(a, np.float32([[1, 0, -x0], [slant, 1, -y0 - slant * x0]]), (int(w), int(h)), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
def over(base, top, x=0, y=0, mask=None):
    """Picture `top` laid over `base` with its top left at (x, y) (whole pixels); mask, if given, is the share of `top` that is laid, 0 to 1."""
    h, w = top.shape[:2]; x0, y0, x1, y1 = max(0, x), max(0, y), min(base.shape[1], x + w), min(base.shape[0], y + h)
    if x1 <= x0 or y1 <= y0: return base
    t = top[y0 - y:y1 - y, x0 - x:x1 - x]
    if mask is not None: t = t * mask[y0 - y:y1 - y, x0 - x:x1 - x, None]
    b = base[y0:y1, x0:x1]; b[:] = t + b * (1 - t[..., 3:4] / 255); return base
def clear(w, h): return np.zeros((int(h), int(w), 4), np.float32)
def trimmed(a, at):
    """The picture cut to its paint, and its anchor moved with it."""
    ys, xs = np.where(a[..., 3] > 8); return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1], (at[0] - xs.min(), at[1] - ys.min())
def webp(a):
    b = io.BytesIO(); Image.fromarray(plain(a), 'RGBA').save(b, 'WEBP', quality=Q_WEBP, method=6, exact=False); return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()

# ── the sheets
GAP = 12 / (1344 * 756)   # a closed patch of white this share of a sheet or more is ground seen through the piece (the gaps between a palisade's stakes: a dozen pixels of his sheets)
def pieces(path):
    """A sheet's pieces, row by row and left to right, each cut out with a little room round it, on a clear ground."""
    im = cut.matte(str(path), GAP); a = (im[..., 3] > 40).astype(np.uint8); n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(a, np.ones((9, 9), np.uint8)), 8)
    boxes = [st[i] for i in range(1, n) if st[i][4] > 1500]; rows = sorted({round((b[1] + b[3] / 2) / (im.shape[0] / 4)) for b in boxes})
    boxes.sort(key=lambda b: (rows.index(round((b[1] + b[3] / 2) / (im.shape[0] / 4))), b[0])); out = []
    for x, y, w, h, _ in boxes:
        c = np.zeros((h + 8, w + 8, 4), np.float32); y0, x0 = max(0, y - 4), max(0, x - 4); part = im[y0:y + h + 4, x0:x + w + 4]; c[y0 - y + 4:y0 - y + 4 + part.shape[0], x0 - x + 4:x0 - x + 4 + part.shape[1]] = part; out.append(premul(c))
    return out

# ── measuring a piece
def edges(a):
    """For each column, its highest and lowest painted row (-1 where the column is clear)."""
    m = solid(a); has = m.any(0); top = np.where(has, m.argmax(0), -1); low = np.where(has, a.shape[0] - 1 - m[::-1].argmax(0), -1); return top, low
def line(xs, ys, tol=2.5):
    """A straight line through points, those far off it left out: (slope, the value at 0)."""
    p = np.polyfit(xs, ys, 1)
    for _ in range(3):
        keep = np.abs(ys - np.polyval(p, xs)) < tol
        if keep.sum() < 8: break
        p = np.polyfit(xs[keep], ys[keep], 1)
    return float(p[0]), float(p[1])
def runs(flags):
    """The runs of true in a row of flags: (first, one past the last)."""
    out, s = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and s is None: s = i
        if not f and s is not None: out.append((s, i)); s = None
    return out
def rhythm(v):
    """The length of the strongest beat in a row of numbers (a row of battlements' tops against the ground), between 8 and a quarter of the row."""
    v = v - cv2.blur(v.reshape(1, -1).astype(np.float32), (max(3, len(v) // 4) | 1, 1)).ravel(); n = len(v) * 8; f = np.abs(np.fft.rfft(v * np.hanning(len(v)), n)); k0, k1 = n // (len(v) // 4), n // 8; k = k0 + int(f[k0:k1].argmax())
    return n / k
def closed(flags, gap):
    """A row of flags with its short gaps (up to `gap`) filled."""
    f = np.array(flags, bool); out = f.copy()
    for a, b in runs(~f):
        if 0 < a and b < len(f) and b - a <= gap: out[a:b] = True
    return out
def dark_rows(a, x0, x1):
    """How dark each row is across columns x0 to x1 (the drawn lines of a flat-on face show as dark rows)."""
    part = a[:, x0:x1]; al = part[..., 3]; lum = part[..., :3].sum(2) / np.clip(al, 1, 255) * 255 / 3; w = al / 255
    return np.where(w.sum(1) > (x1 - x0) * 0.3, ((255 - lum) * w).sum(1) / np.clip(w.sum(1), 1e-3, None), 0)
def peaks(v, least):
    """The rows that are darker than both neighbours and than `least`, a peak of two equal rows given as their middle."""
    out = []
    for i in range(1, len(v) - 1):
        if v[i] >= least and v[i] >= v[i - 1] and v[i] > v[i + 1] and v[i] >= v[i - 2 if i > 1 else 0]: out.append(i - 0.5 if abs(v[i] - v[i - 1]) < 0.15 * v[i] and v[i - 1] >= least else float(i))
    return out

def raised(a, d, p, keep):
    """The picture made d rows taller from its foot. In each column the p rows that end `keep` rows above its lowest paint (two courses of plain stone, cut on their joints) are
    repeated to fill d rows, stretched so they fit a whole number of times; what is above them stays where it is and what is below moves down. A column too short to hold
    them is paint that hangs clear of the ground, and only stays up."""
    if d <= 0: return a
    h, w = a.shape[:2]; out = np.zeros((h + d, w, 4), np.float32); top, low = edges(a); n = max(1, round(d / p)); src = (np.arange(d) + 0.5) * (n * p / d) - 0.5; i0 = np.floor(src).astype(int); f = (src - i0)[:, None]
    for x in range(w):
        b1 = low[x] + 1 - keep; b0 = b1 - p
        if low[x] < 0 or b0 <= top[x]: out[:h, x] = a[:, x]; continue
        band = a[b0:b1, x]; out[:b1, x] = a[:b1, x]; out[b1:b1 + d, x] = band[i0 % p] * (1 - f) + band[(i0 + 1) % p] * f; out[b1 + d:, x] = a[b1:, x]
    return out

# ── a section of wall (or a row of stakes): measured, laid level, sized
class Section:
    """A piece that runs level across the sheet or slants down to the right on it. `flat` is it at the game's size with its slant taken out (as if seen face on), and what
    was measured on it, in flat pixels. rows: foot (its foot row), top (the top of its front face: the front edge of the front battlements' tops), back (their back edge),
    walk0 (the far edge of the walk), walk (the middle of the walk that shows), face (the top of the coursed face), keep and period (the lowest course, and the two courses
    above it that are repeated to raise it). marks: the middles of its front battlements, or of its stakes, across. deep: how far its far side lies to the right of its near
    side (its thickness as the screen shows it; nothing for a piece seen face on). ends: where its foot begins and ends across."""
    def __init__(self, src, per_tile, stakes=False, course=None):
        top, low = edges(src); w = src.shape[1]; xs = np.arange(int(w * 0.2), int(w * 0.75)); self.slant, c = line(xs, low[xs].astype(float), 6.0 if stakes else 2.5); self.stakes = stakes
        flat = window(src, 0, -math.ceil(abs(self.slant) * w) if self.slant > 0 else 0, w, src.shape[0] + math.ceil(abs(self.slant) * w), -self.slant); ys = np.where(solid(flat, 8).any(1))[0]; flat = flat[ys.min():ys.max() + 1]
        top, low = edges(flat); foot = float(np.median(low[xs])); on = np.where(np.abs(low - foot) < 3)[0]; right = int(np.where(top >= 0)[0].max()); deep = right - int(on.max())
        if stakes:   # the stakes' points: the valleys between them part the stakes
            t = top[on.min():on.max() + 1].astype(float); lim = (t.min() + np.percentile(t, 90)) / 2; marks = [on.min() + (a + b - 1) / 2 for a, b in runs(t < lim) if b - a > 3]; rows = dict(foot=foot, top=float(np.percentile(t, 10)))
        else:
            # the rhythm, from the outline alone: the far battlements stand clear against the ground
            beat = rhythm(top[top >= 0].astype(float))
            # the front battlements: the lowest band of rows that repeats at that rhythm (the coursed face below it does not)
            x0, x1 = int(on.min()) + 6, int(on.max()) - 6; x = np.arange(x0, x1); wave = np.exp(2j * np.pi * x / beat); lum = flat[..., :3].sum(2) / np.clip(flat[..., 3], 1, 255) * 255 / 3; full = solid(flat)[:, x0:x1].mean(1) > 0.9
            amp = np.array([abs((((255 - lum[r, x0:x1]) - (255 - lum[r, x0:x1]).mean()) * wave).mean()) if full[r] else 0.0 for r in range(flat.shape[0])]); strong = amp > 0.25 * amp.max(); r = int(foot)
            while not strong[r]: r -= 1
            t1 = r
            while r > 2 and (strong[r] or strong[r - 1] or strong[r - 2]): r -= 1
            t0 = r + 1; d = dark_rows(flat, x0, x1); pk = peaks(d, d[d > 0].mean() + 0.6 * d[d > 0].std()); below = [q for q in pk if q > t1 + 2 and q <= foot + 1]; above = [q for q in pk if q < t0 - 2]
            if abs(self.slant) < 0.05: front = float(t0); back, walk0 = above[-1], above[-2]; b0, b1, sign = t0 - 1, t0 + 2, -1      # seen face on: a battlement's top edge is a dark line, the gap beside it shows the walk
            else:                                                                                                                   # slanted: the band begins at the back edge of the battlements' tops; their faces are paler than the gaps' shaded sides
                inside = [q for q in pk if t0 + 2 < q < t0 + 0.6 * (t1 - t0)]; front = inside[0] if inside else float(t0); back, walk0 = float(t0), above[-1]; b0, b1, sign = int(front) + 1, int(front + 0.4 * (below[0] - front)) + 1, 1
            part = sign * flat[b0:b1, :, :3].sum((0, 2)) / np.clip(flat[b0:b1, :, 3].sum(0), 1, None); lim = (np.percentile(part[on], 15) + np.percentile(part[on], 85)) / 2
            marks = [(a + b - 1) / 2 for a, b in runs(closed((part > lim) & (low >= foot - 3), int(0.15 * beat))) if b - a > 0.25 * beat]
            rows = dict(foot=below[-1], top=front, back=back, walk0=walk0, walk=(back + walk0) / 2, keep=below[-1] - below[-2], period=below[-2] - below[-4] if len(below) > 3 else 2 * (below[-2] - below[-3]), face=below[0], floor=float(t1))
        self.pitch = float(np.median(np.diff(marks))); self.size = RUN / (per_tile * self.pitch); self.tall = course / rows['period'] if course else self.size
        self.flat = cv2.resize(flat, (round(flat.shape[1] * self.size), round(flat.shape[0] * self.tall)), interpolation=cv2.INTER_AREA); fx, fy = self.flat.shape[1] / flat.shape[1], self.flat.shape[0] / flat.shape[0]
        self.marks = [m * fx + (fx - 1) / 2 for m in marks]; self.deep = 0 if stakes else deep * fx; self.stout = RUN / per_tile / 2; self.rows = {k: v * fy + (fy - 1) / 2 * (k not in ('keep', 'period')) for k, v in rows.items()}; self.ends = (on.min() * fx, (on.max() + 1) * fx); self.right = (right + 1) * fx
    def cut(self, x0, wide, fade_to=None, slant=SLANT):
        """The window `wide` across whose left edge is x0 on the flat picture, slanted as the game's tiles run (or level); faded at its right into the art `fade_to` pixels to the left."""
        h = self.flat.shape[0] + math.ceil(slant * wide) + 2; a = window(self.flat, x0, 0, wide, h, slant)
        if fade_to:
            b = window(self.flat, x0 - fade_to, 0, wide, h, slant); x = np.arange(wide) + 0.5; t = np.clip((x - (wide - LAP * RUN * 2 - FADE * RUN)) / (FADE * RUN), 0, 1); t = (t * t * (3 - 2 * t))[None, :, None]; a = a * (1 - t) + b * t
        return a
    def best(self, wide, slant=SLANT):
        """Of the battlements that have a whole tile of the art on each side, the one whose tile's two edges are most alike."""
        ax = wide // 2; err = {}
        for m in (self.gaps() if self.stakes else self.marks):
            if m - RUN - ax < self.ends[0] or m + ax > self.ends[1]: continue
            a, b = self.cut(m - ax, wide, None, slant), self.cut(m - ax - RUN, wide, None, slant); err[m] = float(np.abs(a[:, -6:] - b[:, -6:]).mean())
        return min(err, key=err.get)
    def tile(self, slant=SLANT, m=None):
        """One tile's run with a front battlement in its middle, lapped on both sides: (picture, anchor). The anchor is on the ground under the wall's middle line: half its
        thickness up the screen from its front foot."""
        wide = WIDE; ax = wide // 2; m = self.best(wide, slant) if m is None else m; pic = self.cut(m - ax, wide, RUN, slant)
        return pic, (ax, self.rows['foot'] + slant * ax - self.thick() / 2)
    def gaps(self): return [(a + b) / 2 for a, b in zip(self.marks, self.marks[1:])]   # between stakes: where a row of stakes is cut, so every stake is whole
    def fit(self, other):
        """This piece's height from foot to top made the other's (two drawings of one wall, a pixel or two apart), by sizing it down the screen; its foot line then lies where the other's does."""
        f = (other.rows['foot'] - other.rows['top']) / (self.rows['foot'] - self.rows['top']); h = round(self.flat.shape[0] * f); f = h / self.flat.shape[0]
        self.flat = cv2.resize(self.flat, (self.flat.shape[1], h), interpolation=cv2.INTER_AREA); self.rows = {k: v * f for k, v in self.rows.items()}; self.deep = other.deep if self.deep > 2 else self.deep; return self
    def thick(self): return self.stout if self.stakes else self.deep if abs(self.slant) > 0.05 else self.rows['top']   # how far down the screen the piece's ground lies under its middle line: a wall's thickness; for stakes, one stake's   # the wall's thickness down the screen under its middle: for a slanted piece as much as its thickness across
    def up(self, r, slant=SLANT): return r - self.rows['foot'] + self.thick() / 2   # a flat row as a height above (negative) or below the anchor, at the anchor's column

WIDE = 2 * math.ceil(RUN / 2 + LAP * RUN)   # a tile's picture: its run and the lap on both sides, an even number of pixels so its middle is between two of them

def flip(pic, at): return pic[:, ::-1].copy(), (pic.shape[1] - at[0], at[1])
def battlements(src):
    """How many battlements go to one tile's run: the fewest (so the largest) at which the wall is no thicker than its tile. At one to the tile his wall would be drawn about as
    tall as the book has it, but more than a tile and a half thick."""
    one = Section(src, 1); return next(n for n in range(1, 9) if one.deep / n / (math.cos(TURN) * Q) <= TILE)
def stakes(src):
    """How many stakes go to one tile's run: the whole number at which the palisade stands nearest the book's height for it (D312)."""
    one = Section(src, 1, True); tall = one.rows['foot'] - one.rows['top']; return min(range(1, 9), key=lambda n: abs(tall / n - HIGH['palisade'] * Q))

# ── putting pieces together: a board with the anchor at its middle, wide enough for a tile and its neighbours' ends
CW, CH = 192, 224; AX, AY = CW // 2, 160
XS, YS = np.meshgrid(np.arange(CW) + 0.5 - AX, np.arange(CH) + 0.5 - AY)   # each pixel's place from the anchor: across, and down
def laid(pic, at, dx=0.0, dy=0.0):
    """A board with the picture laid so its anchor is (dx, dy) from the board's, to a fraction of a pixel."""
    x, y = AX + dx - at[0], AY + dy - at[1]; fx, fy = math.floor(x), math.floor(y)
    return over(clear(CW, CH), window(pic, -(x - fx), -(y - fy), pic.shape[1] + 1, pic.shape[0] + 1), fx, fy)
def run_of(pic, at, k0, k1, dx=RUN, dy=DROP):
    """The tile's picture repeated, tile after tile, from k0 to k1 tiles along: the wall running on through its neighbours."""
    c = clear(CW, CH)
    for k in range(k0, k1 + 1): over(c, laid(pic, at, k * dx, k * dy))
    return c
def ramp(v): return np.clip(v + 0.5, 0, 1)   # a soft edge one pixel wide: 0 where v is negative, 1 where it is positive
def part(layer, m): return layer * m[..., None]
def stack(*layers):
    out = clear(CW, CH)
    for L in layers: over(out, L)
    return out
def mirror(layer): return layer[:, ::-1].copy()
def lifted(layer, n): out = np.zeros_like(layer); out[n:] = layer[:-n]; return out   # the board's paint moved n rows down
def look(board, row=None, **more):
    pic, at = trimmed(board, (AX, AY)); return dict(pic=pic, at=at, row=None if row is None else row + at[1], **more)
def fade(a, b, x0, x1):
    """Board a to the left of x0, board b to the right of x1, one faded into the other between."""
    t = np.clip((XS - x0) / (x1 - x0), 0, 1); t = (t * t * (3 - 2 * t))[..., None]; return a * (1 - t) + b * t

def wall_along(A, cap, post):
    """The sixteen looks of a wall for its four neighbours (index.html nbrs: 8 for the piece down right, 4 down left, 2 up left, 1 up right), not yet raised.
    The section through the tile is I (running down right) and its mirror J (running down left). A corner whose two arms lie either side of the upright line through the
    tile's middle is the two halves joined on that line (3, 12). Elsewhere the farther arm is drawn first and the nearer over it, each cut where the other's face begins,
    the nearer arm's walk giving way above the level line through the middle of the walk so the farther arm's walk and parapet show (6, 9, the T's, the cross)."""
    pic, at = A.tile(); I = run_of(pic, at, -2, 2); J = mirror(I); tile = part(I, (np.abs(XS) < WIDE / 2).astype(np.float32)); up = lambda r: r - A.rows['foot'] + A.thick() / 2
    lineI = lambda r: ramp(YS - (up(r) + SLANT * XS)); lineJ = lambda r: ramp(YS - (up(r) - SLANT * XS)); sep, w0, walk = A.rows['back'] - 0.5, A.rows['walk0'], up(A.rows['walk']); B = int(sep - w0 - 1); deep = A.thick()
    L, R = (XS < 0).astype(np.float32), (XS >= 0).astype(np.float32); inside = (np.abs(XS) < WIDE / 2).astype(np.float32)
    def walk_only(layer, below):   # the layer above its front battlements only (its far parapet and its walk), the walk carried on down where the battlements were
        out = part(layer, 1 - below(sep))
        for n in (1, 2, 3): out += part(lifted(layer, n * B), below(sep + (n - 1) * B) * (1 - below(sep + n * B)))
        return out
    WI, WJ = walk_only(I, lineI), walk_only(J, lineJ); nearI, nearJ = part(I, lineI(w0)), part(J, lineJ(w0))   # an arm with no far parapet: its walk, its front battlements and its face
    out = [None] * 16; out[10] = look(tile, walk); out[5] = look(mirror(tile), walk)
    out[3] = look(part(part(I, L) + part(J, R), inside), walk); out[12] = look(part(part(J, L) + part(I, R), inside), walk)
    far = part(WJ, ramp(XS + deep)); near = part(I, ramp(XS + deep) * np.maximum(lineI(sep), ramp(YS - walk)))
    out[9] = look(part(stack(far, near), (XS < WIDE / 2).astype(np.float32)), walk); out[6] = look(mirror(part(stack(far, near), (XS < WIDE / 2).astype(np.float32))), walk)
    t13 = part(stack(part(J, L) + part(WJ, R), part(nearI, R)), inside); out[13] = look(t13, walk); out[14] = look(mirror(t13), walk)
    t7 = part(stack(part(WI, L), part(J, np.maximum(R, lineJ(w0)))), inside); out[7] = look(t7, walk); out[11] = look(mirror(t7), walk)
    out[15] = look(part(stack(part(WI, L) + part(WJ, R), part(nearI, R) + part(nearJ, L)), inside), walk)
    # the far end of a run: the section's own beginning on the sheet, faded into the tile so its near edge is the tile's
    ax = WIDE // 2; more = int(A.marks[1] - A.ends[0] - ax) + 4; e = A.cut(A.marks[1] - ax - more, WIDE + more); end = fade(laid(e, (ax + more, at[1])), tile, 2, 9); out[8] = look(end, walk); out[4] = look(mirror(end), walk)
    # the near end: his capped end, its last battlement on the tile's far edge so the wall before it runs in step
    m = cap.marks[-2] + RUN / 2; wide = int(cap.ends[1] + cap.deep - (m - ax)) + 3; e = cap.cut(m - ax, wide); end = fade(tile, laid(e, (ax, cap.rows['foot'] + SLANT * ax - deep / 2)), -11, -5); out[2] = look(end, walk); out[1] = look(mirror(end), walk)
    out[0] = post if post else out[2]
    return out

def wall_across(S, cap):
    """The eight looks of a run laid straight across the screen (16 to 23), not yet raised: the wall seen face on, a step's tile one step's width of it. The run's middle line
    lies half a step below an upper tile's middle and half a step above a lower one's. Its right end is his capped end, its left end that end mirrored."""
    pic, at = S.tile(0.0); ax = WIDE // 2; inside = (np.abs(XS) < ax).astype(np.float32); tile = part(run_of(pic, at, -1, 1, RUN, 0), inside); walk = S.rows['walk'] - S.rows['foot'] + S.thick() / 2
    m = cap.marks[-2] + RUN / 2; wide = int(cap.ends[1] + cap.deep - (m - ax)) + 3; e = cap.cut(m - ax, wide, None, 0.0); right = fade(tile, laid(e, (ax, cap.rows['foot'] - S.thick() / 2)), -11, -5); left = mirror(right); out = []
    for low in (0, 1):
        dy = -DROP / 2 if low else DROP / 2; down = lambda b: laid(*trimmed(b, (AX, AY)), 0, dy)
        out += [look(down(b), walk + dy) for b in (tile, left, right, tile)]
    return out

class Upright:
    """A piece drawn running straight up the sheet: the wall's top seen from above, battlements down both sides, and its near end's face at the bottom. `strip` is it at the
    game's size (`like`: the size its section along the tiles was given, which it is kept near); marks are the middles of its side battlements (or its stakes' points), down the strip; wide its width."""
    def __init__(self, src, like, wide=None, band=(0.05, 0.16)):
        ys, xs = np.where(solid(src, 8)); src = src[ys.min():ys.max() + 1, xs.min():xs.max() + 1]; h, w = src.shape[:2]; lum = src[..., :3].sum(2) / np.clip(src[..., 3], 1, 255) * 255 / 3
        side = lum[:, int(w * band[0]):int(w * band[1])].mean(1); body = solid(src).sum(1); beat = rhythm(side[:int(h * 0.6)]); lim = (np.percentile(side[:int(h * 0.6)], 20) + np.percentile(side[:int(h * 0.6)], 80)) / 2
        marks = [(a + b - 1) / 2 for a, b in runs(closed(side > lim, int(0.15 * beat))) if 0.25 * beat < b - a < 0.9 * beat]; marks = [m for n, m in enumerate(marks) if n == 0 or m - marks[n - 1] < 1.5 * beat]
        self.pitch = float(np.median(np.diff(marks))); sy = DROP / (max(1, round(DROP / (self.pitch * like))) * self.pitch); sx = sy if wide is None else wide / w   # a whole number of them to a step, the number that keeps the piece nearest the section's size
        self.strip = cv2.resize(src, (round(w * sx), round(h * sy)), interpolation=cv2.INTER_AREA); fy = self.strip.shape[0] / h
        self.marks = [m * fy + (fy - 1) / 2 for m in marks]; self.wide = self.strip.shape[1]
    def slab(self, m, tall, fade_to=None):
        """The rows `tall` high about row m; faded at the bottom into the art `fade_to` rows up, so a slab's two edges are the same drawing."""
        a = window(self.strip, 0, m - tall / 2, self.wide, tall)
        if fade_to:
            b = window(self.strip, 0, m - tall / 2 - fade_to, self.wide, tall); y = np.arange(tall) + 0.5; t = np.clip((y - (tall - LAP * RUN * 2 - FADE * RUN)) / (FADE * RUN), 0, 1); t = (t * t * (3 - 2 * t))[:, None, None]; a = a * (1 - t) + b * t
        return a
    def best(self, tall):
        err = {}
        for m in self.marks[1:-1]:
            a, b = self.slab(m, tall), self.slab(m - DROP, tall); err[m] = float(np.abs(a[-5:] - b[-5:]).mean())
        return min(err, key=err.get)

def run_up(U, near, far, f0, high=None, face=None):
    """The eight looks of a run laid straight up the screen (24 to 31): the piece's top seen from above (a wall's walk and battlements, a palisade's points), a step's tile
    one step's height of it, drawn `high` pixels above the tile's middle on the ground (a wall's walk height; if not given, where the near end's own drawing has it); the
    run's middle line lies half a step right of a left-hand tile's middle and half a step left of a right-hand one's. The near end is his capped end with its face (face:
    that picture raised as the wall is); the far end is the far piece down to row f0's slab. Each end is faded into the middle slab where it meets the next piece."""
    tall = WIDE; m = U.best(tall); mid = U.slab(m, tall, DROP); w = U.wide; cx = w / 2
    n = near.marks[-1]; pad = int(max(0, near.wide - w) / 2 + 1); e = window(near.strip, -pad + (near.wide - w) / 2, n - tall / 2, w + 2 * pad, math.ceil(near.strip.shape[0] - (n - tall / 2)) + 1)   # the near end: from the last battlement's slab down to the foot
    top = np.zeros_like(e); top[:tall, pad:pad + w] = mid; t = np.clip((np.arange(e.shape[0]) + 0.5 - LAP * RUN * 2) / (FADE * RUN), 0, 1)[:, None, None]; e = top * (1 - t) + e * t; e = face(e) if face else e
    if high is None: high = np.where(solid(e).any(1))[0].max() + 1 - DROP / 2 - tall / 2
    f0 = min(q for q in far.marks if q >= max(f0, tall / 2)); g = window(far.strip, (far.wide - w) / 2, f0 + tall / 2 - math.ceil(f0 + tall / 2), w, math.ceil(f0 + tall / 2)); low = np.zeros_like(g); low[-tall:] = mid; t = np.clip((np.arange(g.shape[0]) + 0.5 - (g.shape[0] - LAP * RUN * 2 - FADE * RUN)) / (FADE * RUN), 0, 1)[:, None, None]; g = g * (1 - t) + low * t
    out = []
    for side in (1, -1):   # a left-hand tile's run lies to its right, a right-hand tile's to its left
        at = (cx - side * RUN / 2, tall / 2 + high); mid_l = dict(pic=mid, at=at, row=tall / 2)
        out += [mid_l, dict(pic=g, at=(at[0], g.shape[0] - tall / 2 + high), row=g.shape[0] - tall / 2), dict(pic=e, at=(pad + at[0], at[1]), row=tall / 2), mid_l]
    return out

def fence_along(A, cap, post):
    """The sixteen looks of a row of stakes for its four neighbours. A row has no thickness to speak of, so each arm is half the tile's picture, cut on the upright line
    through its middle; the two farther arms (up left, up right) are drawn first and the two nearer over them."""
    g = A.best(WIDE); pic, at = A.tile(m=g); I = run_of(pic, at, -2, 2); J = mirror(I); inside = (np.abs(XS) < WIDE / 2).astype(np.float32); L, R = (XS < 0).astype(np.float32) * inside, (XS >= 0).astype(np.float32) * inside; tile = part(I, inside)
    out = [look(stack(*[part(a, m) for a, m, on in ((I, L, n & 2), (J, R, n & 1), (I, R, n & 8), (J, L, n & 4)) if on])) if n else post for n in range(16)]; ax = WIDE // 2
    first = min(q for q in A.gaps() if q - ax > A.ends[0] - 4 and q - A.ends[0] > RUN * 0.4); more = int(first - A.ends[0] - ax) + 4; more = max(more, 0); e = A.cut(first - ax - more, WIDE + more); end = fade(laid(e, (ax + more, at[1])), tile, 2, 9); out[8] = look(end); out[4] = look(mirror(end))
    m = cap.gaps()[-2]; wide = int(cap.right - (m - ax)) + 3; e = cap.cut(m - ax, wide); end = fade(tile, laid(e, (ax, cap.rows['foot'] + SLANT * ax - A.thick() / 2)), -11, -5); out[2] = look(end); out[1] = look(mirror(end))
    return out
def fence_across(S, cap):
    """The eight looks of a row of stakes laid straight across the screen (16 to 23): the stakes seen face on; its right end his end post, its left end that mirrored."""
    g = S.best(WIDE, 0.0); pic, at = S.tile(0.0, g); ax = WIDE // 2; inside = (np.abs(XS) < ax).astype(np.float32); tile = part(run_of(pic, at, -1, 1, RUN, 0), inside)
    m = cap.gaps()[-2]; wide = int(cap.right - (m - ax)) + 3; e = cap.cut(m - ax, wide, None, 0.0); right = fade(tile, laid(e, (ax, cap.rows['foot'] - S.thick() / 2)), -11, -5); left = mirror(right); out = []
    for low in (0, 1):
        dy = -DROP / 2 if low else DROP / 2; down = lambda b: laid(*trimmed(b, (AX, AY)), 0, dy)
        out += [look(down(b)) for b in (tile, left, right, tile)]
    return out

def lone(src, A):
    """His lone post, seen face on, for a piece that stands alone: sized so its battlements keep the section's rhythm, anchored under its middle."""
    ys, xs = np.where(solid(src, 8)); src = src[ys.min():ys.max() + 1, xs.min():xs.max() + 1]; top, low = edges(src); t = top.astype(float); lim = (t.min() + np.percentile(t, 90)) / 2
    beat = float(np.median(np.diff([(a + b - 1) / 2 for a, b in runs(t < lim) if b - a > 4]))); pic = sized(src, A.size * A.pitch / beat); face = A.rows['foot'] - A.rows['top']; deep = pic.shape[0] - face
    return dict(pic=pic, at=(pic.shape[1] / 2, pic.shape[0] - deep / 2), row=deep / 2)

def finished(o, d, p, keep, band=True):
    """A look raised to the book's height and given what the game reads beside its picture: at (the anchor), row (the walk), rise (rows of plain stone the game may repeat
    should the book's height be changed: two courses clear of every column's foot)."""
    pic = raised(o['pic'], d, p, keep); top, low = edges(pic); y1 = int(low[low >= 0].min()) + 1 - keep; out = dict(pic=pic, at=(round(float(o['at'][0]), 1), round(float(o['at'][1] + d), 1)))
    if band: out['rise'] = [y1 - p, y1]
    if o.get('row') is not None: out['row'] = int(round(o['row']))
    return out

TOPS = set(range(24, 32))   # the looks of a run laid straight up the screen: seen from above, and at its near end an end's face wider than a tile's run: none carries the band
STRAIGHT, MOST, SHORT = 1.5, 0.7, 0.4   # chosen: a foot is one straight line where, a pixel and a half aside, seven tenths of its columns lie on it; a band shorter than two fifths of the tile's run is not drawn (the checker's own least for a building's band)
def footband(L):
    """The band a look carries along its foot (D490 pics band: the side's colour along a picture's base, as the Gate and every building has it), for a look whose foot is
    one straight line: a run, an end, a run across the screen. A turn, a T and a crossing have a foot of two lines and carry none: the runs beside them do."""
    m = solid(L['pic']); cols = np.where(m.any(0))[0]
    if len(cols) < 4: return None
    low = np.array([np.where(m[:, x])[0].max() + 1 for x in cols], float); keep = np.ones(len(cols), bool)
    for _ in range(3):
        if keep.sum() < 2: return None
        a, b = np.polyfit(cols[keep], low[keep], 1); keep = np.abs(a * cols + b - low) <= STRAIGHT
    if keep.sum() < MOST * len(cols): return None
    x0, x1 = max(float(cols[keep].min()), L['at'][0] - RUN / 2), min(float(cols[keep].max() + 1), L['at'][0] + RUN / 2)   # its own tile's run, not the lap: neighbours' bands meet and none is longer than its lot's edge
    if x1 - x0 < SHORT * RUN: return None
    return [[round(x0, 1), round(float(a * x0 + b), 1)], [round(x1, 1), round(float(a * x1 + b), 1)]]
def banded(looks, top):
    """The looks with their bands: every look but a top view of a run laid straight up the screen, which shows no foot (top: the looks that are such a view)."""
    for n, L in enumerate(looks):
        b = None if n in top else footband(L)
        if b: L['band'] = b
    return looks

def wall(sheets):
    """The Wall's thirty-two looks from his wall kit and its extra pieces."""
    P, E = pieces(sheets / 'wall-kit.jpg'), pieces(sheets / 'wall-kit-extra-pieces.jpg'); MERLONS = battlements(P[0]); A = Section(P[0], MERLONS); r = A.rows; d, p, keep = round(WALL_H - (r['foot'] - r['top'])), round(r['period']), round(r['keep'])
    cap = Section(P[3], MERLONS).fit(A); looks = [finished(o, d, p, keep) for o in wall_along(A, cap, lone(E[1], A))]
    S = Section(P[1], MERLONS, course=r['period']); rs = S.rows; cap = Section(P[4], MERLONS, course=r['period']).fit(S)
    looks += [finished(o, round(WALL_H - (rs['foot'] - rs['top'])), round(rs['period']), round(rs['keep'])) for o in wall_across(S, cap)]
    U = Upright(P[2], A.size); near, far = Upright(P[5], A.size), Upright(E[2], A.size, U.wide); high = looks[10]['at'][1] - looks[10]['row']   # the walk's height above the ground, as the section's own picture has it
    def face(e):   # the near end's face raised as the wall is: from the row its top's front edge is on
        m = solid(e); width = m.sum(1); edge = int(np.argmax(width > 0.9 * width.max())); foot = int(np.where(m.any(1))[0].max()) + 1; return raised(e, round(WALL_H - (foot - edge)), p, keep + round(r['keep']))
    looks += [dict(pic=o['pic'], at=(round(float(o['at'][0]), 1), round(float(o['at'][1]), 1)), row=int(round(o['row']))) for o in run_up(U, near, far, far.marks[1], high, face)]   # the far piece's first mark is its cap
    return banded(looks, TOPS), dict(shown=(r['foot'] - r['top'] + d) / Q, size=A.size, slant=A.slant, raised=d, per=MERLONS, thick=A.deep / (math.cos(TURN) * Q))

# ── the game's own choice of look, for putting walls together here as the page does (index.html nbrs, stairOf, lookRun)
def look_of(cells, c):
    at = lambda q: int(q in cells); i, j = c; r, f, l, b = at((i + 1, j)), at((i, j + 1)), at((i - 1, j)), at((i, j - 1)); R, L, U, W = at((i + 1, j - 1)), at((i - 1, j + 1)), at((i - 1, j - 1)), at((i + 1, j + 1))
    no = lambda *q: not any(at(x) for x in q); lo = lambda q: no((q[0] + 1, q[1]), (q[0], q[1] + 1)); hi = lambda q: no((q[0] - 1, q[1]), (q[0], q[1] - 1)); ri = lambda q: no((q[0] + 1, q[1]), (q[0], q[1] - 1)); le = lambda q: no((q[0], q[1] + 1), (q[0] - 1, q[1]))
    top, low, lef, rig = (r or f) and not (l or b), (l or b) and not (r or f), (r or b) and not (f or l), (f or l) and not (r or b)
    across = ((not r or lo((i + 1, j))) and (not f or lo((i, j + 1))) and ((r and f) or (r and R) or (f and L))) if top else ((not l or hi((i - 1, j))) and (not b or hi((i, j - 1))) and ((l and b) or (b and R) or (l and L))) if low else False
    up = ((not r or ri((i + 1, j))) and (not b or ri((i, j - 1))) and ((r and b) or (r and W) or (b and U))) if lef else ((not f or le((i, j + 1))) and (not l or le((i - 1, j))) and ((f and l) or (f and W) or (l and U))) if rig else False
    if bool(across) == bool(up): return 8 * r + 4 * f + 2 * l + b
    return 16 + (4 * low + 2 * (f if top else l) + (r if top else b) if across else 8 + 4 * rig + 2 * (b if lef else l) + (r if lef else f))
def mock(looks, shapes, zoom=2, ground=(88, 132, 72)):
    """Walls put together from the looks as the game draws them: each shape is a set of tiles; a piece is drawn at its tile's middle, the farther first."""
    sheets = []
    for cells in shapes:
        cells = set(cells); pts = {c: ((c[0] - c[1]) * RUN, (c[0] + c[1]) * DROP) for c in cells}; xs = [p[0] for p in pts.values()]; ys = [p[1] for p in pts.values()]; x0, y0 = min(xs) - 90, min(ys) - 200
        im = np.zeros((int(max(ys) - y0 + 80), int(max(xs) - x0 + 90), 4), np.float32); im[...] = (*ground, 255)
        for c in sorted(cells, key=lambda c: (pts[c][1], pts[c][0])):
            L = looks[look_of(cells, c)]; x, y = pts[c][0] - x0 - L['at'][0], pts[c][1] - y0 - L['at'][1]; pic = L['pic']
            over(im, window(pic, -(x - math.floor(x)), -(y - math.floor(y)), pic.shape[1] + 1, pic.shape[0] + 1), math.floor(x), math.floor(y))
        sheets.append(sized(im, zoom))
    h = max(s.shape[0] for s in sheets); out = np.zeros((h, sum(s.shape[1] + 8 for s in sheets), 4), np.float32); out[...] = (30, 30, 30, 255); x = 0
    for s in sheets: out[:s.shape[0], x:x + s.shape[1]] = s; x += s.shape[1] + 8
    return Image.fromarray(plain(out), 'RGBA').convert('RGB')
def line_of(a, b):
    """The game's dragged line from tile a to tile b (econ.js wallLine, E3669): one straight leg along the longer run, then one stepped leg."""
    (ai, aj), (bi, bj) = a, b; si, sj = (bi > ai) - (bi < ai), (bj > aj) - (bj < aj); wi, wj = abs(bi - ai), abs(bj - aj); out = [a]; i, j = a
    for _ in range(abs(wi - wj)):
        if wi > wj: i += si
        else: j += sj
        out.append((i, j))
    for _ in range(min(wi, wj)): i += si; out.append((i, j)); j += sj; out.append((i, j))
    return out
def ring(n): return [(d, 0) for d in range(n)] + [(n - 1, d) for d in range(1, n)] + [(d, n - 1) for d in range(n - 1)] + [(0, d) for d in range(1, n - 1)]
SHAPES = [[(d, 0) for d in range(5)] + [(0, 3 + d) for d in range(5)], ring(5), ring(7) + [(3, d) for d in range(1, 6)] + [(d, 3) for d in range(1, 6)], line_of((0, 5), (5, 0)), line_of((0, 0), (5, 5)), line_of((0, 0), (8, 4)), line_of((0, 0), (3, 9))]

def sheet_of(looks, k=3):
    """The looks side by side, numbered, the anchor a red dot and the walk row a blue line."""
    w = max(L['pic'].shape[1] for L in looks) * k + 14; h = max(L['pic'].shape[0] for L in looks) * k + 24; out = Image.new('RGB', (w * 8, h * math.ceil(len(looks) / 8)), (58, 92, 58)); d = ImageDraw.Draw(out)
    for n, L in enumerate(looks):
        x, y = (n % 8) * w + 4, (n // 8) * h + 18; im = Image.fromarray(plain(L['pic']), 'RGBA'); im = im.resize((im.width * k, im.height * k), Image.NEAREST); out.paste(im, (x, y), im); d.text((x, y - 14), str(n), fill='white')
        ax, ay = L['at']; d.ellipse([x + ax * k - 3, y + ay * k - 3, x + ax * k + 3, y + ay * k + 3], fill=(255, 40, 40))
        if L.get('row') is not None: d.line([x, y + L['row'] * k, x + im.width, y + L['row'] * k], fill=(60, 120, 255))
    return out

def palisade(sheets):
    """The Palisade's thirty-two looks from his palisade kit and its extra pieces: drawn as tall as the sheet has them at this size (the book gives a palisade no drawn height)."""
    P, E = pieces(sheets / 'palisade-kit.jpg'), pieces(sheets / 'palisade-kit-extra-pieces.jpg'); STAKES = stakes(P[0]); A = Section(P[0], STAKES, True); cap = Section(P[3], STAKES, True).fit(A)
    ys, xs = np.where(solid(E[1], 8)); post = E[1][ys.min():ys.max() + 1, xs.min():xs.max() + 1]; post = sized(post, (A.rows['foot'] - A.rows['top']) / post.shape[0]); plain_ = lambda o: dict(pic=o['pic'], at=(round(float(o['at'][0]), 1), round(float(o['at'][1]), 1)))   # his lone post: a bundle of stakes, as tall as the row's plain_ = lambda o: dict(pic=o['pic'], at=(round(float(o['at'][0]), 1), round(float(o['at'][1]), 1)))
    looks = [plain_(o) for o in fence_along(A, cap, dict(pic=post, at=(post.shape[1] / 2, post.shape[0] - A.thick() / 2)))]
    S = Section(P[1], STAKES, True); looks += [plain_(o) for o in fence_across(S, Section(P[4], STAKES, True).fit(S))]
    U = Upright(P[2], A.size, None, (0.4, 0.6)); near = Upright(P[5], A.size, None, (0.4, 0.6)); looks += [plain_(o) for o in run_up(U, near, U, U.marks[0])]
    return banded(looks, TOPS), dict(size=A.size, slant=A.slant, tall=(A.rows['foot'] - A.rows['top']) / Q, per=STAKES)

# ── the gatehouse
def leveled(src, lo=0.3, hi=0.9):
    """A slanted piece with its slant taken out: (the picture with its front foot level, its slant)."""
    top, low = edges(src); w = src.shape[1]; xs = np.arange(int(w * lo), int(w * hi)); slant, _ = line(xs, low[xs].astype(float)); slant = slant if abs(slant) > SLANT / 2 else 0.0; pad = math.ceil(abs(slant) * w)   # a piece seen face on has no slant: a stepped foot is not one
    flat = window(src, 0, -pad if slant > 0 else 0, w, src.shape[0] + pad, -slant); ys = np.where(solid(flat, 8).any(1))[0]; return flat[ys.min():ys.max() + 1], slant
def cloth(a):
    """Where a picture is the side's colour, by the game's own test (D490 tint: its blue more than tint[0] times its red and its green)."""
    k = PX['tint'][0]; al = np.clip(a[..., 3], 1, 255); r, g, b = (a[..., i] / al * 255 for i in range(3)); return (b > r * k) & (b > g * k) & (a[..., 3] > 200)
def grown(a, y, d, groups):
    """The picture made d rows taller at row y: the rows above y are repeated (stretched to fit a whole number of times) and what is below moves down. groups: for each set of
    columns (a mask), how many rows are repeated there and how many columns to the left they are taken from (so a banner's columns take the stone beside it)."""
    fill = np.zeros((d, a.shape[1], 4), np.float32)
    for mask, p, shift in groups:
        n = max(1, round(d / p)); src = (np.arange(d) + 0.5) * (n * p / d) - 0.5; i0 = np.floor(src).astype(int); f = (src - i0)[:, None, None]; band = np.roll(a[y - p:y], shift, axis=1)[:, mask]; fill[:, mask] = band[i0 % p] * (1 - f) + band[(i0 + 1) % p] * f
    return np.concatenate([a[:y], fill, a[y:]], axis=0)

class Gatehouse:
    """His gatehouse drawn along the tiles (on the sheet it runs up to the right) or straight across the screen (seen face on), made the game's three tiles long and about
    twice the wall's height (N892). Three tiles at the wall's size of stone hold less than half of it: what is kept is its middle bay (the doors, the arch, the banner, the
    parapet over them) between the corner stones of its two towers, and, along the tiles, its near end's face; the towers' fronts between are taken out as whole slabs of
    the run. It is then raised: its doors by repeating rows of their planks, the stone over the arch by repeating two courses (the banner's columns take the stone beside
    it), the end's face the same way in its own slant."""
    def __init__(self, src, wall_course):
        flat, self.slant = leveled(src); self.end = abs(self.slant) > 0.05; top, low = edges(flat); w = flat.shape[1]; foot = float(np.median(low[int(w * 0.85):int(w * 0.95)])); on = np.where(np.abs(low - foot) < 4)[0]; xc, xe = int(on.min()), int(on.max()) + 1
        inner = runs(closed((low[xc:xe] < foot - 3) & (low[xc:xe] > 0), 8))   # the bay stands back from the towers: its foot is higher on the sheet
        b0, b1 = max(inner, key=lambda r: r[1] - r[0]); b0, b1 = b0 + xc, b1 + xc; door = np.where(low[b0:b1] <= low[b0:b1].min() + 2)[0]; d0, d1 = b0 + int(door.min()), b0 + int(door.max()) + 1
        q = round((b0 - xc) / 6); ys, xs = np.where(cloth(flat)); bx0, bx1, by1 = int(xs.min()), int(xs.max()) + 1, int(ys.max()) + 1
        dk = dark_rows(flat, xe - (xe - b1) * 3 // 4, xe - (xe - b1) // 4); pk = [r for r in peaks(dk, dk[dk > 0].mean() + 0.6 * dk[dk > 0].std()) if r > by1]; course = float(np.median(np.diff(pk)))
        # the doors' planks: below the arch, the longest run of rows with no ironwork across the doors
        y2 = by1 + 2; lum = flat[..., :3].sum(2) / np.clip(flat[..., 3], 1, 255) * 255 / 3; r0 = int(y2 + 0.4 * (low[d0] - y2)); dd = (255 - lum[r0:int(low[d0]) - 2, d0 + 6:d1 - 6]).mean(1); pr = max(runs(dd < np.median(dd) + 4), key=lambda r: r[1] - r[0]); y1, p1 = r0 + pr[1] - 1, pr[1] - pr[0] - 2
        # the front's top: the front battlements of the bay, by their rhythm, as a wall section's are found
        beat = rhythm(top[b0:b1].astype(float)); x = np.arange(b0 + 4, b1 - 4); wave = np.exp(2j * np.pi * x / beat); amp = np.array([abs((((255 - lum[r, b0 + 4:b1 - 4]) - (255 - lum[r, b0 + 4:b1 - 4]).mean()) * wave).mean()) if solid(flat)[r, b0 + 4:b1 - 4].mean() > 0.9 else 0.0 for r in range(by1)]); strong = amp > 0.25 * amp.max(); r = by1 - int(course)
        while not strong[r]: r -= 1
        t1 = r
        while r > 2 and (strong[r] or strong[r - 1] or strong[r - 2]): r -= 1
        t0 = r + 1; dk = dark_rows(flat, b0 + 4, b1 - 4); pk = peaks(dk, dk[dk > 0].mean() + 0.6 * dk[dk > 0].std()); inside = [v for v in pk if t0 + 2 < v < t0 + 0.6 * (t1 - t0)]; above = [v for v in pk if v < t0 - 2]
        front = (inside[0] if inside else float(t0)) if self.end else float(t0); walk = (t0 + above[-1]) / 2 if self.end else (above[-1] + above[-2]) / 2
        # three tiles' run: the near end and its corner stones, the bay, the far corner stones
        x0 = 0 if self.end else xc - 2; keep = [(x0, xc + q), (b0 - 2, b1 + 2), (xe - q, w if self.end else xe + 2)]; cut = np.concatenate([flat[:, a:b] for a, b in keep], axis=1); moved = lambda v: v - x0 - (b0 - 2 - xc - q if v >= b0 - 2 else 0); run = 2 * q + b1 - b0 + 4
        self.size = 3 * RUN / run; g = cv2.resize(cut, (round(cut.shape[1] * self.size), round(cut.shape[0] * self.size)), interpolation=cv2.INTER_AREA); fx, fy = g.shape[1] / cut.shape[1], g.shape[0] / cut.shape[0]; X = lambda v: int(round(moved(v) * fx)); Y = lambda v: int(round(v * fy))
        self.stone = course * fy / wall_course; face = (foot - front) * fy; d = round(TWICE * WALL_H - face); da = round(d * DOORS); db = d - da; p2 = max(2, round(2 * course * fy)); cols = np.arange(g.shape[1]); xg = X(xc) if self.end else 0
        right = g[:, xg:]; c = cols[xg:]; isdoor = (c >= X(d0) + 1) & (c < X(d1) - 1); right = grown(right, Y(y1), da, [(isdoor, max(2, round(p1 * fy)), 0), (~isdoor, p2, 0)]); isflag = (c >= X(bx0) - 3) & (c < X(bx1) + 3); right = grown(right, Y(y2), db, [(isflag, p2, X(bx1) - X(bx0) + 8), (~isflag, p2, 0)])
        if self.end:   # the end's face: laid level in its own slant (from the corner), raised at the same rows, and slanted back
            e0 = int(np.where(low[:xc] > 0)[0].min()); me, _ = line(np.arange(e0 + 6, xc - 4), low[e0 + 6:xc - 4].astype(float)); left = g[:, :xg][:, ::-1]; pad = math.ceil(me * xg) + 1; lev = window(left, 0, 0, xg, g.shape[0] + pad, me); every = np.ones(xg, bool)
            lev = grown(grown(lev, Y(y1), da, [(every, p2, 0)]), Y(y2), db, [(every, p2, 0)]); right = np.concatenate([window(lev, 0, 0, xg, g.shape[0] + d, -me)[:, ::-1], right], axis=1); self.deep = (xc - e0) * fx
        else: self.deep = front * fy   # seen face on, its thickness down the screen: from its far battlements' tops to its front's top
        self.flat = right; self.corner = X(xc); self.foot = foot * fy + d; self.shown = (face + d) / Q; self.walk = walk * fy; self.raised = (da, db); self.keep = round((foot - pk[-2]) * fy) if pk else 0; self.course = p2
        blue = cloth(self.flat); k = PX['tint'][1] / np.percentile(self.flat[..., 2][blue] / self.flat[..., 3][blue] * 255, 75); self.flat[blue, :3] *= min(1.0, k)   # the banner's blue brought to the game's (D490 tint), so the side's colour is laid at its own strength
    def thirds(self):
        """The gatehouse cut in three at the tiles' edges: [(picture, anchor, walk row)], from the left of the picture. Along the tiles it is slanted as they run: the tile
        down left (with the end's face), the middle one, the one up right. Each anchor is its own tile's middle on the ground, under the gatehouse's middle line
        (straight across the screen that line is given: the three steps' middles lie half a step above and below it by turns, and the caller sets each)."""
        w = self.flat.shape[1]; slant = SLANT if self.end else 0.0; pad = math.ceil(slant * w); pic = window(self.flat, 0, -pad, w, self.flat.shape[0] + pad, -slant); mid = self.corner + 1.5 * RUN; lap = LAP * RUN; y = lambda x: pad - slant * x; out = []
        for k, (a, b) in zip((-1, 0, 1), ((0, math.ceil(mid - RUN / 2 + lap)), (math.floor(mid - RUN / 2 - lap), math.ceil(mid + RUN / 2 + lap)), (math.floor(mid + RUN / 2 - lap), w))):
            ax = mid + k * RUN; ay = self.foot + y(ax) - self.deep / 2; part_, at = trimmed(pic[:, a:b].copy(), (ax - a, ay)); out.append((part_, at, self.walk + y(ax) - ay + at[1]))
        return out

def gate(sheets, W):
    """The Gate's thirty-two looks from his three-tile gatehouse. A gate piece reads its fellow gate pieces (E3721), so the looks a row of three is given are the three
    thirds of one gatehouse: along the tiles down right 8, 10, 2 and down left 4, 5, 1; straight across the screen 17, 23, 18 or 21, 19, 22; straight up it 25, 31, 26 or
    29, 27, 30. Every other look holds the middle third of its run: the doors, for a gate piece that stands with no fellow."""
    P = pieces(sheets / 'gatehouse-3-tile.jpg'); course = (W[10]['rise'][1] - W[10]['rise'][0]) / 2; G = Gatehouse(P[0], course); left, mid, right = [dict(pic=p, at=a, row=r) for p, a, r in G.thirds()]
    turned = lambda o: dict(pic=o['pic'][:, ::-1].copy(), at=(o['pic'].shape[1] - o['at'][0], o['at'][1]), row=o['row']); looks = [None] * 32
    looks[4], looks[5], looks[1] = right, mid, left; looks[8], looks[10], looks[2] = turned(right), turned(mid), turned(left)
    for n in (0, 3, 6, 9, 11, 12, 14, 15): looks[n] = looks[10]
    for n in (7, 13): looks[n] = looks[5]
    A = Gatehouse(P[1], course); a3 = A.thirds()
    for low in (0, 1):
        dy = -DROP / 2 if low else DROP / 2; step = [dict(pic=p, at=(a[0], a[1] - dy), row=r) for p, a, r in a3]; looks[16 + 4 * low:20 + 4 * low] = [step[1], step[0], step[2], step[1]]
    # straight up the screen: its end, seen end on. The top is his end-on gatehouse's, a step's height of it to each battlement; the face below is raised as the wall's is
    src = P[2]; ys, xs = np.where(solid(src, 8)); src = src[ys.min():ys.max() + 1, xs.min():xs.max() + 1]; lum = src[..., :3].sum(2) / np.clip(src[..., 3], 1, 255) * 255 / 3; h = src.shape[0]; light = lum[:, src.shape[1] // 4:-src.shape[1] // 4].mean(1)
    lim = (np.median(light[h // 6:h // 2]) + np.median(light[h * 2 // 3:h - 20])) / 2; edge = next(r for r in range(h // 3, h) if light[r:r + 12].mean() < lim)   # the face begins where the pale walk and parapet top end
    wide = round(src.shape[1] * G.size); T = Upright.__new__(Upright); T.strip = cv2.resize(src[:edge], (wide, round(edge * G.size)), interpolation=cv2.INTER_AREA); T.wide = wide; T.marks = [WIDE / 2, T.strip.shape[0] / 2, T.strip.shape[0] - WIDE / 2]   # three slabs of its top: the far end, the middle, the near end
    face = cv2.resize(src[edge:], (wide, round((h - edge) * G.size)), interpolation=cv2.INTER_AREA); face = raised(face, round(TWICE * WALL_H - face.shape[0]), G.course, G.keep + G.course // 2)
    class Near: strip = np.concatenate([T.strip, face], axis=0); marks = T.marks; wide = T.wide
    looks[24:32] = run_up(T, Near, T, T.marks[0], mid['at'][1] - mid['row'])
    out = []
    for o in looks:
        e = dict(pic=o['pic'], at=(round(float(o['at'][0]), 1), round(float(o['at'][1]), 1)), row=int(round(o['row'])))
        out.append(e)
    return banded(out, TOPS), dict(size=G.size, stone=G.stone, shown=G.shown, raised=G.raised, slant=G.slant, deep=G.deep / (math.cos(TURN) * Q))

LEVELS = "one for each way its four neighbours can be wall, gate or palisade (its level, PB18: the game's 0 or 1 for the tile down right, down left, up left, up right, read as a number from 0 to 15), then sixteen for a stepped run laid straight across or up the screen (16 and on: 16, 8 for up, 4 for the lower or right-hand steps, 2 if a piece lies before it, 1 if one lies after)"
NAME = {'wall': "the Wall's thirty-two pictures (v234, his wall kit of Dec 24, N891, put together by tools/art/kit.py: his one wall section cut to whole battlements of one tile's run, sheared to the game's slant, its far edge faded into the art a tile before so neighbours meet without a seam, raised to the book's height by repeating its own courses, and mirrored for the second direction; a wall's end is his end piece; where a wall turns or meets another the two sections are joined, the battlements running round the turn, with no tower, since his own corner, T and crossing drawings are each at their own size and would not meet the section at the tile's edge; where it stands alone, his lone post; his wall drawn straight across and straight up the screen for a stepped run), " + LEVELS + "; at, row and rise as before; from: the height the wall is drawn at, so the game's own raising adds nothing; band: the side's colour along the foot of a look whose foot is one straight line (D490 pics band, as the Gate and every building carries it), since this kit has no tower to fly a flag from: a run, a run's meeting with another on its far side and a run across the screen carry it, cut to their own tile's run; an end, a turn toward or away from the eye, a crossing and a run laid up the screen do not, the runs beside them do",
        'gate': "the Gate's thirty-two pictures (v235, his three-tile gatehouse of Dec 24, N891, put together by tools/art/kit.py: sheared to the game's slant, made three tiles long, raised to about twice the wall's height by his ruling, N892, a third of the raising given to its doors and the rest to the stone over the arch, and cut in three at the tiles' edges; drawn along either run of the tiles, straight across the screen and straight up it), indexed as the Wall's are, " + LEVELS + "; own: a gate piece that has a fellow gate piece beside it is given its look by its fellows alone (E3721), so a row of three is the three thirds of one gatehouse: its two ends and its doors; along the tiles down right 8, 10, 2 and down left 4, 5, 1; across the screen 17, 23, 18 or 21, 19, 22; up it 25, 31, 26 or 29, 27, 30; every other look is the middle third of its run, the doors, for a piece with no fellow; band: the threshold in its side's colour; from: the height it is drawn at, so the game's own raising adds nothing",
        'palisade': "the Palisade's thirty-two pictures (v234, his palisade kit of Dec 24, N891, put together by tools/art/kit.py as the Wall's are: his row of stakes cut to whole stakes of one tile's run, sheared to the game's slant and mirrored for the second direction, his end piece, his lone post, his stakes drawn straight across and straight up the screen for a stepped run; drawn as tall as the sheet has them at that size; band as the Wall's), " + LEVELS}

def entry_line(code, e): return f' "{code}": ' + json.dumps(e, ensure_ascii=False, separators=(',', ':'))
def written(code, key, looks, more, name, cite):
    """The entry's line in books/art.js with its looks, its other values and its name put in."""
    f = ROOT / 'books' / 'art.js'; text = f.read_text(encoding='utf-8'); m = re.search(r'^ "%s": (\{.*?\})(,?)$' % code, text, re.M); e = json.loads(m.group(1)); assert e['key'] == key
    seen = {}; out = []
    for L in looks:
        o = {'src': seen.setdefault(id(L['pic']), webp(L['pic'])), 'at': [float(L['at'][0]), float(L['at'][1])]}
        for k in ('band', 'rise', 'row'):
            if L.get(k) is not None: o[k] = L[k]
        out.append(o)
    e['value'] = {'join': 1, 'looks': out, **more}; e['name'] = name; e['cite'] = cite
    f.write_text(text[:m.start()] + entry_line(code, e) + m.group(2) + text[m.end():], encoding='utf-8')

def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]; flag = lambda n: next((sys.argv[i + 1] for i, x in enumerate(sys.argv) if x == n), None); dry = '--dry' in sys.argv
    sheets = pathlib.Path(next((x for x in a if x not in (flag('--sheet'), flag('--mock'))), ROOT / 'docs' / 'art' / 'kit')); W, said = wall(sheets)
    print(f"wall: {said['per']} battlements a tile ({said['thick']:.1f} units thick); the sheet's slant {said['slant']:.3f} sheared to {SLANT:.3f}; sized {said['size']:.3f}; raised {said['raised']} px to {said['shown']:.2f} units (the book's {HIGH['wall'] * DRAWN:.2f})")
    Gt, saidG = gate(sheets, W); print(f"gate: the sheet's slant {saidG['slant']:.3f} sheared to {SLANT:.3f}; sized {saidG['size']:.3f}, its courses {saidG['stone']:.2f} of the wall's; raised {saidG['raised'][0]} px at its doors and {saidG['raised'][1]} px over the arch to {saidG['shown']:.2f} units ({TWICE} x the wall's {HIGH['wall'] * DRAWN:.2f}); {saidG['deep']:.1f} units thick")
    F, saidF = palisade(sheets); print(f"palisade: {saidF['per']} stakes a tile; the sheet's slant {saidF['slant']:.3f} sheared to {SLANT:.3f}; sized {saidF['size']:.3f}; {saidF['tall']:.2f} units tall (the book's {HIGH['palisade']})")
    if flag('--sheet'): sheet_of(W).save(flag('--sheet')); sheet_of(F).save(flag('--sheet').replace('.png', '-palisade.png')); sheet_of(Gt, 2).save(flag('--sheet').replace('.png', '-gate.png'))
    if flag('--mock'): mock(W, SHAPES).save(flag('--mock')); mock(F, SHAPES).save(flag('--mock').replace('.png', '-palisade.png'))
    if dry: return
    written('X97', 'wall', W, {'from': round(said['shown'], 2)}, NAME['wall'], ['N891', 'N699', 'N683'])
    written('X99', 'palisade', F, {}, NAME['palisade'], ['N891', 'N699', 'N683'])
    written('X98', 'gate', Gt, {'from': round(saidG['shown'], 2), 'own': 1}, NAME['gate'], ['N891', 'N892', 'N699', 'N683', 'N881'])
if __name__ == '__main__': main()
