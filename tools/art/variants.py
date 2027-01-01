# variants.py RAWDIR : Albert's buildings in snow and lit at night (Google's part 4 of Dec 30 2026, N1405) cut for the game into books/looks/winter.js and night.js.
# Each sheet "Buildings in the game N - snow|lit" is the sheet "Buildings in the game N" (made from the game's own pictures; their places in tools/art/sheets.json)
# painted over at half its size, every building in its place. A building's cell is cut, brought to the size of the game's own picture of it, and given that picture's
# outline, so the two lie on one another to the pixel; where the game's picture is cloth of the side's blue, its own pixels are kept, so the side's colour still takes.
import sys, json, base64, io, pathlib, re
import numpy as np
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cut
RAW = pathlib.Path(sys.argv[1]); HERE = pathlib.Path(__file__).resolve().parent; BOOKS = HERE.parents[1] / 'books'; POS = json.load(open(HERE / 'sheets.json')); FULL = 2048
ART = {}
for l in (BOOKS / 'art.js').read_text(encoding='utf-8').split('\n'):
    m = re.match(r' "(X\d+)": (.*?),?$', l)
    if m: e = json.loads(m.group(2)); ART[e['key']] = e['value']
def day(look, n):
    v = ART[look]; o = v['looks'][n] if 'looks' in v else v
    return np.array(Image.open(io.BytesIO(base64.b64decode(o['src'].split(',')[1]))).convert('RGBA')).astype(np.float32)
def uri(arr):
    b = io.BytesIO(); Image.fromarray(arr, 'RGBA').save(b, 'WEBP', quality=84, method=6); return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()
def make(kind, code, key, what):
    looks = {}
    for k in sorted(POS):
        sheet = Image.open(RAW / f'Buildings in the game {k} - {kind}.jpg').convert('RGB'); f = sheet.size[0] / FULL
        for _, look, n, x, y, w, h in POS[k]:
            if any(q in ART[look] for q in ('from', 'join', 'span')): continue   # a piece that is raised or joined as it is laid (the Wall tower) keeps its own picture
            d = day(look, n); H, W = d.shape[:2]
            cell = np.array(sheet.crop((round(x * f), round(y * f), round((x + w) * f), round((y + h) * f))).resize((W, H), Image.LANCZOS)).astype(np.float32)
            R, G, B = d[..., 0], d[..., 1], d[..., 2]; cloth = (B > R * cut.K) & (B > G * cut.K) & (d[..., 3] > 8)
            cell[cloth] = d[..., :3][cloth]
            out = np.dstack([cell, d[..., 3]]).round().astype(np.uint8); out[out[..., 3] <= 8] = 0
            looks[f'{look}|{n}'] = {'src': uri(out)}
    name = f"{what} (Albert's pictures, made by him with an image model on Dec 30 2026, N1405; cut by tools/art/variants.py from the sheets \"Buildings in the game 1 to 6 - {kind}\"; v337): one picture for each of the game's own building pictures on those sheets but the Wall tower's, which is raised with its wall, under that picture's name in the Pictures book and which of its looks it is (keep|0, keep|1), the same size and outline as that picture, so it is drawn in its place or over it; the side's cloth is the game's own. Read by the page when it is first wanted (E3624, E4064); prop, plain: things of the scene in their own colours, no unit's look"
    (BOOKS / 'looks' / f'{key}.js').write_text("// Book · X Pictures, one look: a unit's frames in a file of their own, read by the page when a unit first wears them (E3624; D740). The code is the Pictures book's. Edit here only.\n" + f'BOOK("look_{key}", {{\n "{code}": ' + json.dumps({'key': key, 'value': {'q': 4, 'prop': 1, 'plain': 1, 'poses': looks}, 'name': name, 'cite': ['N1405'], 'law': []}, ensure_ascii=False) + '\n});\n', encoding='utf-8')
    print(key, len(looks), sum(len(o['src']) for o in looks.values()))
make('snow', 'X177', 'winter', "The buildings under snow")
make('lit', 'X178', 'night', "The buildings lit at night")
