# sides.py RAWDIR : Albert's buildings seen from their other sides (Google's turnarounds of Jan 1 2027, N1471) cut for the game into books/looks/sides.js.
# A sheet "NAME.jpg" is one building five times in a row on white: front, front corner, side, back corner, back. The white is cleared (cut.matte), the five are
# found by the clear columns between them, and the last three are kept as they are drawn, each cropped to itself; the second's width is kept as the family's
# measure, by which the game sizes the three to a building's own picture. Cloth of the side's blue is left blue: the game dyes it as it does any picture's.
import sys, json, base64, io, pathlib
import numpy as np
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cut
RAW = pathlib.Path(sys.argv[1]); BOOKS = pathlib.Path(__file__).resolve().parents[2] / 'books'; GAP = 14; VIEWS = ['side', 'corner', 'back']
def uri(arr):
    b = io.BytesIO(); Image.fromarray(arr, 'RGBA').save(b, 'WEBP', quality=84, method=6); return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()
def five(path):
    im = cut.matte(str(path)); on = im[..., 3] > 40; cols = np.where(on.any(0))[0]; runs = [[cols[0], cols[0]]]
    for x in cols[1:]:
        if x - runs[-1][1] > GAP: runs.append([x, x])
        else: runs[-1][1] = x
    runs = sorted(sorted(runs, key=lambda r: r[0] - r[1])[:5]); assert len(runs) == 5, (path.name, runs)
    out = []
    for x0, x1 in runs:
        ys = np.where(on[:, x0:x1 + 1].any(1))[0]; out.append(im[ys.min():ys.max() + 1, x0:x1 + 1].round().astype(np.uint8))
    return out
poses, corner = {}, {}
for f in sorted(RAW.glob('*.jpg')):
    V = five(f); fam = f.stem; corner[fam] = int(V[1].shape[1])
    for name, v in zip(VIEWS, V[2:]):
        v = v.copy(); v[v[..., 3] <= 8] = 0; poses[f'{fam}|{name}'] = {'src': uri(v), 'at': [round(v.shape[1] / 2, 1), v.shape[0]]}
    print(fam, [v.shape[1::-1] for v in V])
    if len(sys.argv) > 2:
        sheet = Image.new('RGBA', (sum(v.shape[1] for v in V) + 60, max(v.shape[0] for v in V)), (90, 120, 80, 255)); x = 0
        for v in V: sheet.alpha_composite(Image.fromarray(v, 'RGBA'), (x, sheet.size[1] - v.shape[0])); x += v.shape[1] + 15
        sheet.convert('RGB').save(pathlib.Path(sys.argv[2]) / (fam + '.png'))
name = "The buildings' other sides (Albert's pictures, made by him with an image model on Jan 1 2027 at Claude's asking, N1471; cut by tools/art/sides.py from the eleven sheets \"Family - NAME - 5-angle turnaround\", v340, and from eight sheets of buildings that stand alone, five in v347 and three in v349): eleven families of building (a tent; a small timber house, a timber hall, a timber workshop with a yard, a stone house and a long timber hall, each early and late) and five buildings of their own (the Town Center early and late, the Castle, the Throne, the Temple, the second and third Tower, the Wall tower), each seen from its side, its back corner and its back, under the family's name and the view (tent|side). corner: how many pixels wide the family's front corner is drawn on its sheet, the measure by which a view is sized to a building's own picture (E4069). at: the middle of its foot. Read by the page when the view through the lens first turns (E3624, E4069); prop, plain: things of the scene in their own colours, no unit's look"
(BOOKS / 'looks' / 'sides.js').write_text("// Book · X Pictures, one look: a unit's frames in a file of their own, read by the page when a unit first wears them (E3624; D740). The code is the Pictures book's. Edit here only.\n" + 'BOOK("look_sides", {\n "X179": ' + json.dumps({'key': 'sides', 'value': {'q': 4, 'prop': 1, 'plain': 1, 'corner': corner, 'poses': poses}, 'name': name, 'cite': ['N1471', 'N1487'], 'law': []}, ensure_ascii=False) + '\n});\n', encoding='utf-8')
print('sides', len(poses), sum(len(o['src']) for o in poses.values()))
