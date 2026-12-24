# Cut Gemini's raw pictures (white ground) for the game: the ground made clear, each figure cropped, sized, its blue cloth brought to the game's blue and its water kept from the side's tint, then stored as webp.
import sys, json, base64, io
import numpy as np, cv2
from PIL import Image
K, REF = 1.25, 150   # the game's test of what is cloth (D490 tint)
def matte(path, closed=0.00025):
    """RGBA with the white ground clear: white that touches the border, and any closed patch of white of some size (over the share closed of the sheet), is ground; the edge is unmixed from white."""
    rgb = cv2.cvtColor(cv2.imread(path, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB); h, w = rgb.shape[:2]
    white = (rgb.min(2) > 238).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(white, connectivity=4)
    ground = np.zeros((h, w), bool)
    for i in range(1, n):
        x, y, ww, hh, area = st[i]
        if x == 0 or y == 0 or x + ww == w or y + hh == h or area > closed * h * w: ground |= lab == i
    # alpha: clear on the ground; beside it, from how far the pixel is from white
    near = cv2.dilate(ground.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ~ground
    f = rgb.astype(np.float32); dark = 255 - f.min(2)             # 0 on white
    a = np.ones((h, w), np.float32); a[ground] = 0
    soft = np.clip(dark / 90.0, 0, 1); a[near] = np.maximum(soft[near], 0.0)
    out = f.copy(); m = near & (a > 0.02) & (a < 1)
    out[m] = np.clip((f[m] - (1 - a[m, None]) * 255) / a[m, None], 0, 255)
    return np.dstack([out, a * 255]).astype(np.float32)
def figures(im, gap=12):
    """The picture split into its figures, left to right: runs of columns that hold paint, parted by clear gaps."""
    cols = (im[..., 3] > 40).any(0); xs = np.where(cols)[0]; runs = []; s = xs[0]; p = xs[0]
    for x in xs[1:]:
        if x - p > gap: runs.append((s, p + 1)); s = x
        p = x
    runs.append((s, p + 1)); out = []
    for x0, x1 in runs:
        if x1 - x0 < 20: continue
        rows = np.where((im[:, x0:x1, 3] > 40).any(1))[0]; out.append(im[rows[0]:rows[-1] + 1, x0:x1])
    return out
def small(cell, f, blue, wet=0.6):
    """The picture at f of its size, its cloth's blue times blue; wet: a pale blue (green over this share of its blue) is water and is kept out of the cloth test; None where a sheet has no water (a building's pale cloth is cloth)."""
    a = cell.copy() / 255; a[..., :3] *= a[..., 3:4]
    w, h = max(1, round(cell.shape[1] * f)), max(1, round(cell.shape[0] * f))
    r = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA); al = np.clip(r[..., 3:4], 1e-6, 1); r[..., :3] /= al; r = np.clip(r, 0, 1)
    rgb = r[..., :3] * 255; R, G, B = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cloth = (B > R * K) & (B > G * K)
    water = cloth & (G > B * wet) if wet else np.zeros_like(cloth)   # pale blue: water, not cloth
    G[water] = np.maximum(G[water], B[water] / (K - 0.06)); R[water] = np.maximum(R[water], 0)   # out of the cloth test, so no side's tint reaches it
    if blue: rgb[cloth & ~water] *= blue
    out = np.dstack([rgb, r[..., 3] * 255]).round().astype(np.uint8); out[out[..., 3] <= 8] = 0
    return out
def webp(arr, q=90):
    b = io.BytesIO(); Image.fromarray(arr, 'RGBA').save(b, 'WEBP', quality=q, method=6, exact=False); return b.getvalue()
def stored(pic):
    """The picture as webp, cut at its lowest painted row as stored (the encoder can soften the last row)."""
    ys, xs = np.where(pic[..., 3] > 8); pic = pic[ys.min():, xs.min():xs.max() + 1]
    low = np.where((pic[..., 3] > 40).any(1))[0].max() + 1; pic = pic[:low]; data = webp(pic)
    back = np.array(Image.open(io.BytesIO(data)).convert('RGBA'))[..., 3] > 40; low2 = int(back.any(1).nonzero()[0][-1]) + 1
    if low2 != pic.shape[0]: pic = pic[:low2]; data = webp(pic)
    return pic, data, int(xs.min())
