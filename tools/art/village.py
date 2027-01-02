# village.py RAWDIR [SHOW] : the houses, tents and things of the four peoples' villages (v360, E4161), drawn by Google on Albert's order of Jan 1 2027 (N1538, N1551), cut for the game into
# books/looks/villagePEOPLE.js. One picture a file on white: the white is cleared (cut.matte), the picture cropped to itself and sized so that its footprint, read by eye (village.json), is as wide
# as the tiles the measures give it (D795), at the buildings' own pixels to a unit; at is the middle of that footprint.
import sys, json, base64, io, math, pathlib
import numpy as np
from PIL import Image
HERE = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import cut
RAW = pathlib.Path(sys.argv[1]); BOOKS = HERE.parents[1] / 'books'; Q = 4; TILE = 10; TILT = 0.5; SKY = 0.00004
V = json.loads(next(l for l in (BOOKS / 'measure.js').read_text(encoding='utf-8').split('\n') if l.startswith(' "D795": '))[9:].rstrip(','))['value']; PLAN = json.loads((HERE / 'village.json').read_text(encoding='utf-8'))['pieces']
CODE = {'cherusci': 'X193', 'pecheneg': 'X194', 'bedouin': 'X195', 'corsair': 'X196'}; TITLE = {'cherusci': "the Cherusci's", 'pecheneg': "the Pechenegs'", 'bedouin': "the Bedouin's", 'corsair': "the Barbary corsairs'"}
for who, pieces in PLAN.items():
    poses = {}; show = []
    for name, (file, left, right, front, *rnd) in pieces.items():
        a, b = V['sets'][who][name]['n']; wide = (a * TILE if rnd else (a + b) * TILE / math.sqrt(2)) * Q; k = wide / (right - left)
        im = cut.matte(str(RAW / f'{file}.jpg'), SKY); ys, xs = np.where(im[..., 3] > 24); x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        p = im[y0:y1, x0:x1].copy(); p[..., :3] *= p[..., 3:] / 255; w, h = round((x1 - x0) * k), round((y1 - y0) * k)
        s = np.dstack([np.asarray(Image.fromarray(p[..., c]).resize((w, h), Image.LANCZOS)) for c in range(4)]); al = np.clip(s[..., 3:], 0, 255); s[..., :3] = np.where(al > 1, s[..., :3] * 255 / np.maximum(al, 1), 0); s[..., 3:] = np.where(al <= 8, 0, al); v = np.clip(s, 0, 255).round().astype(np.uint8)
        buf = io.BytesIO(); Image.fromarray(v, 'RGBA').save(buf, 'WEBP', quality=84, method=6)
        poses[name] = {'src': 'data:image/webp;base64,' + base64.b64encode(buf.getvalue()).decode(), 'at': [round(((left + right) / 2 - x0) * k, 1), round((front - (right - left) * TILT / 2 - y0) * k, 1)]}; show.append((name, v, poses[name]['at']))
    path = BOOKS / 'looks' / f'{V["file"]}{who}.js'
    path.write_text("// Book · X Pictures, one look: a unit's frames in a file of their own, read by the page when a unit first wears them (E3624; D740). The code is the Pictures book's. Edit here only.\n" + f'BOOK("look_{V["file"]}{who}", {{\n "{CODE[who]}": ' + json.dumps({'key': V['file'] + who, 'value': {'q': Q, 'prop': 1, 'plain': 1, 'poses': poses}, 'name': f"The Natives' village, {TITLE[who]} (Albert's pictures, made by him with an image model on Jan 1 2027 at Claude's asking, N1551; cut by tools/art/village.py, v360, E4161), a piece a picture under its name in the measures (D795 sets), in its people's own colours, as wide as its tiles. at: the middle of its ground. Read by the page when a piece is first in view", 'cite': ['N1551'], 'law': []}, ensure_ascii=False) + '\n});\n', encoding='utf-8')
    print(who, {n: v.shape[1::-1] for n, v, _ in show}, path.stat().st_size // 1024, 'KB')
    if len(sys.argv) > 2:
        W = Image.new('RGBA', (sum(v.shape[1] for _, v, _ in show) + 20 * len(show), max(v.shape[0] for _, v, _ in show) + 60), (96, 128, 84, 255)); from PIL import ImageDraw; d = ImageDraw.Draw(W); x = 10
        for name, v, at in show:
            a, b = V['sets'][who][name]['n']; y = W.size[1] - 40 - v.shape[0]; c = (x + at[0], y + at[1]); u = TILE * Q / math.sqrt(2); R = [(c[0] + ((a - b) / 2) * u * 0 + dx * u, c[1] + dy * u * TILT) for dx, dy in (((b - a) / 2, (a + b) / 2), ((a + b) / 2, (b - a) / 2), ((a - b) / 2, -(a + b) / 2), (-(a + b) / 2, (a - b) / 2))]
            d.polygon(R, outline=(255, 220, 80), width=2); W.alpha_composite(Image.fromarray(v, 'RGBA'), (x, y)); d.line(R + [R[0]], fill=(255, 220, 80), width=1); x += v.shape[1] + 20
        W.convert('RGB').save(pathlib.Path(sys.argv[2]) / f'{who}.png')
