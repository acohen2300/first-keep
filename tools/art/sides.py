# sides.py RAWDIR : Albert's buildings seen from their other sides (Google's turnarounds of Jan 1 2027, N1471) cut for the game into books/looks/sides.js.
# A sheet "NAME.jpg" is one building five times in a row on white, not always from the same five sides: which picture is drawn at which rest of the view stands in
# the measures (D782 views, E4078). The white is cleared (cut.matte), the five are found by the clear columns between them, and those D782 names are kept as they
# are drawn, each cropped to itself, under the family's name and the picture's number on the sheet; the size of D782's base picture (the root of its width times its height) is kept as the
# family's measure, by which the game sizes the sheet to a building's own picture. Cloth of the side's blue is left blue: the game dyes it as it does any picture's.
import sys, json, base64, io, pathlib
import numpy as np
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cut
RAW = pathlib.Path(sys.argv[1]); BOOKS = pathlib.Path(__file__).resolve().parents[2] / 'books'; GAP = 14; GAPS = (14, 6, 3, 1);   # the clear columns that part two pictures, tried from the widest down till five stand apart
LOOKS = {'sides': 'X179', 'sideshall': 'X191', 'sideswonder': 'X192'}; CLOSED = {k: 0.00004 for k in ('tower 1', 'tower 2', 'hall roman', 'hall han', 'hall maurya', 'wonder persian', 'wonder maurya', 'wonder mali', 'wonder frankish', 'wonder spartan', 'wonder mongol', 'wonder english', 'well')}   # the sky seen through their platforms, columns and railings, closed patches of white smaller than the matte's own measure
SD = json.loads(next(l for l in (BOOKS / 'measure.js').read_text(encoding='utf-8').split('\n') if l.startswith(' "D782": '))[9:].rstrip(','))['value']
uses = lambda fam: sorted({w.replace(SD['mirror'], '') for w in SD['views'][fam]} - {SD['own']})
def uri(arr):
    b = io.BytesIO(); Image.fromarray(arr, 'RGBA').save(b, 'WEBP', quality=84, method=6); return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()
def five(path):
    im = cut.matte(str(path), CLOSED.get(path.stem, 0.00025)); on = im[..., 3] > 40; cols = np.where(on.any(0))[0]
    for gap in GAPS:
        runs = [[cols[0], cols[0]]]
        for x in cols[1:]:
            if x - runs[-1][1] > gap: runs.append([x, x])
            else: runs[-1][1] = x
        runs = sorted(sorted(runs, key=lambda r: r[0] - r[1])[:5]); wide = [b - a for a, b in runs]
        if len(runs) == 5 and min(wide) > max(wide) / 3: break
    assert len(runs) == 5, (path.name, runs)
    out = []
    for x0, x1 in runs:
        ys = np.where(on[:, x0:x1 + 1].any(1))[0]; out.append(im[ys.min():ys.max() + 1, x0:x1 + 1].round().astype(np.uint8))
    return out
cut_ = {}; ofLook = {fam: SD['files'][look] for look, C in SD['civ'].items() for fam in C.values()}   # the file each sheet lies in
for f in sorted(RAW.glob('*.jpg')):
    fam = f.stem
    if fam not in SD['base']: print('not used:', fam); continue
    V = five(f); b = V[SD['base'][fam] - 1]; poses, corner = cut_.setdefault(ofLook.get(fam, SD['file']), ({}, {})); corner[fam] = round((b.shape[0] * b.shape[1]) ** 0.5, 1)
    for name in uses(fam):
        v = V[int(name) - 1].copy(); v[v[..., 3] <= 8] = 0; poses[f'{fam}|{name}'] = {'src': uri(v), 'at': [round(v.shape[1] / 2, 1), v.shape[0]]}
    print(fam, [v.shape[1::-1] for v in V])
    if len(sys.argv) > 2:
        sheet = Image.new('RGBA', (sum(v.shape[1] for v in V) + 60, max(v.shape[0] for v in V)), (90, 120, 80, 255)); x = 0
        for v in V: sheet.alpha_composite(Image.fromarray(v, 'RGBA'), (x, sheet.size[1] - v.shape[0])); x += v.shape[1] + 15
        sheet.convert('RGB').save(pathlib.Path(sys.argv[2]) / (fam + '.png'))
NAMES = {'sides': "The buildings' other sides (Albert's pictures, made by him with an image model on Jan 1 2027 at Claude's asking, N1471; cut by tools/art/sides.py from the sheets \"Family - NAME - 5-angle turnaround\", v340, and from nine sheets of buildings that stand alone, five in v347, two in v349, two in v350 and three in v359; cut again in v350 by each sheet's own angles, E4078): eight families of building (a tent; a small timber house and a long timber hall, each early and late; a timber workshop with a yard, a stone house and a timber hall, late) and twelve buildings of their own (the Town Center early and late, the Castle, the Throne, the Temple, the four Towers, the Theater, the Water house and the Well), under the family's name and the picture's number on its sheet counted from the left (tent|3): those the measures name for a rest of the view (D782). corner: how big the sheet draws the building as its own picture shows it, the root of its width times its height in pixels, by which a view is sized to that picture (E4069, E4078). at: the middle of its foot. Read by the page when the view through the lens first turns (E3624, E4069); prop, plain: things of the scene in their own colours, no unit's look",
 'sideshall': "The nine peoples' Halls from their other sides (Albert's pictures, made by him with an image model on Jan 1 2027 at Claude's asking, N1487; cut by tools/art/sides.py from the sheets \"Hall - PEOPLE - 5-angle turnaround\", v359, E4160), under the family's name and the picture's number on its sheet counted from the left (hall roman|3): those the measures name for a rest of the view (D782). corner, at, prop, plain: as in the common file, X179. Read by the page when the view through the lens first turns on a Hall",
 'sideswonder': "The Wonders of eight peoples from their other sides (Albert's pictures, made by him with an image model on Jan 1 2027 at Claude's asking, N1487; cut by tools/art/sides.py from the sheets \"Wonder - PEOPLE - 5-angle turnaround\", v359, E4160; Rome's, a full round, is the same from every side), under the family's name and the picture's number on its sheet counted from the left (wonder han|3): those the measures name for a rest of the view (D782). corner, at, prop, plain: as in the common file, X179. Read by the page when the view through the lens first turns on a Wonder"}
for n, (poses, corner) in cut_.items():
    path = BOOKS / 'looks' / f'{n}.js'; code = LOOKS[n]
    if path.exists():   # the families not cut this time stay as they are
        v = json.loads(path.read_text(encoding='utf-8').split(f' "{code}": ', 1)[1].rsplit('\n});', 1)[0])['value']; poses = {**{k: o for k, o in v['poses'].items() if k.split('|')[0] not in corner and k.split('|')[0] in SD['base']}, **poses}; corner = {**{k: c for k, c in v['corner'].items() if k in SD['base']}, **corner}
    path.write_text("// Book · X Pictures, one look: a unit's frames in a file of their own, read by the page when a unit first wears them (E3624; D740). The code is the Pictures book's. Edit here only.\n" + f'BOOK("look_{n}", {{\n "{code}": ' + json.dumps({'key': n, 'value': {'q': 4, 'prop': 1, 'plain': 1, 'corner': corner, 'poses': poses}, 'name': NAMES[n], 'cite': ['N1471', 'N1487'] if n == 'sides' else ['N1487'], 'law': []}, ensure_ascii=False) + '\n});\n', encoding='utf-8')
    print(n, len(poses), sum(len(o['src']) for o in poses.values()))
