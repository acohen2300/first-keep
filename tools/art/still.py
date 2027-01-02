# still.py RAWDIR : the hidden still of the moonshine (v359, E4156), drawn by Google on Albert's order of Jan 1 2027 (N1546), cut for the game into books/looks/still.js.
# Two sheets, day.jpg and night.jpg, each the same hut five times in a row on white, from five sides: the white is cleared (cut.matte), the five are found by the clear
# columns between them, each is cropped to itself and kept under its number on the sheet, the night's with n before it. Which one stands at which rest of the view: D794 views.
import sys, json, base64, io, pathlib
import numpy as np
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cut
RAW = pathlib.Path(sys.argv[1]); BOOKS = pathlib.Path(__file__).resolve().parents[2] / 'books'; GAP = 14
def uri(arr):
    b = io.BytesIO(); Image.fromarray(arr, 'RGBA').save(b, 'WEBP', quality=84, method=6); return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()
poses = {}
for sheet, mark in (('day', ''), ('night', 'n')):
    im = cut.matte(str(RAW / f'{sheet}.jpg'), 0.00002); on = im[..., 3] > 40; cols = np.where(on.any(0))[0]; runs = [[cols[0], cols[0]]]
    for x in cols[1:]:
        if x - runs[-1][1] > GAP: runs.append([x, x])
        else: runs[-1][1] = x
    runs = sorted(sorted(runs, key=lambda r: r[0] - r[1])[:5]); assert len(runs) == 5, (sheet, runs)
    for n, (x0, x1) in enumerate(runs):
        ys = np.where(on[:, x0:x1 + 1].any(1))[0]; v = im[ys.min():ys.max() + 1, x0:x1 + 1].round().astype(np.uint8); v[v[..., 3] <= 8] = 0
        poses[f'{mark}{n + 1}'] = {'src': uri(v), 'at': [round(v.shape[1] / 2, 1), round(v.shape[0] * 0.94, 1)]}
name = "The hidden still's pictures (Albert's, made by him with an image model on Jan 1 2027 at Claude's asking, N1546; cut by tools/art/still.py from the sheets \"Still in the woods - 5-angle turnaround\" and \"Still in the woods - at night - 5-angle turnaround\", v359): a hut roofed with turf and heather over a copper pot still, from five sides, and the same five with its fire lit and its smoke rising (n1 to n5); q pixels to a world unit, each with where it stands (at)"
(BOOKS / 'looks' / 'still.js').write_text("// Book · X Pictures, one look: a unit's frames in a file of their own, read by the page when a unit first wears them (E3624; D740). The code is the Pictures book's. Edit here only.\n" + 'BOOK("look_still", {\n "X190": ' + json.dumps({'key': 'still', 'value': {'q': 5.6, 'prop': 1, 'plain': 1, 'poses': poses}, 'name': name, 'cite': ['N1546'], 'law': []}, ensure_ascii=False) + '\n});\n', encoding='utf-8')
print('still', len(poses), sum(len(o['src']) for o in poses.values()) // 1024, 'KB')
