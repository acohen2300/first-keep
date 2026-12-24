# A look's four other sides brought to its front-right row's paints (Albert, Dec 24 2026, N868: "Some units change colors"; his ruling N852, answer 12: "Fix it to what it
# should be. Gemini isn't perfect."). Found measuring every look: the five boats' timber came from the art chat's pack a quarter more saturated, about five degrees redder
# and a little darker on the four other sides than on the game's own front-right row, so a boat turned from tan to orange as it turned. tools/art/pack.py levels cloth only.
#   python3 tools/art/level.py [--dry] look ...     each named look in books/looks; --dry measures and writes nothing
# For each side: over the standing and moving frames, the coloured pixels that are not cloth (the game's own test of cloth, D490 tint) give a mean hue, saturation and
# lightness; every such pixel of every frame of that side is turned by the difference in hue and scaled to the front-right row's saturation and lightness. Cloth, greys
# and the dark outline are left as they are. Pictures are stored as the book stores them (webp, the book's quality).
import base64, io, json, pathlib, re, sys
import numpy as np
from PIL import Image
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
K, Q = 1.25, 90            # the game's test of what is cloth (D490 tint); the webp quality every picture in the book has
COLOUR, DARK = 0.25, 0.25  # a pixel counts as paint above this saturation and this lightness (greys, creams and the outline are not measured)
TOUCH = 0.12               # and is changed above this saturation and lightness, so shading that runs toward grey follows its paint
def pic(src): return np.array(Image.open(io.BytesIO(base64.b64decode(src.split(',', 1)[1]))).convert('RGBA')).astype(np.float32)
def webp(arr): b = io.BytesIO(); Image.fromarray(arr.astype(np.uint8), 'RGBA').save(b, 'WEBP', quality=Q, method=4, exact=False); return 'data:image/webp;base64,' + base64.b64encode(b.getvalue()).decode()
def hsv(rgb):
    mx, mn = rgb.max(-1), rgb.min(-1); d = np.maximum(mx - mn, 1e-6); r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) / 6.0
    return h, np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0), mx
def rgb(h, s, v):
    i = np.floor(h * 6).astype(int) % 6; f = h * 6 - np.floor(h * 6); p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    return np.stack([np.choose(i, [v, q, p, p, t, v]), np.choose(i, [t, v, v, q, p, p]), np.choose(i, [p, p, t, v, v, q])], -1)
def cloth(a): return (a[..., 2] > a[..., 0] * K) & (a[..., 2] > a[..., 1] * K)
def paint(frames):
    hs, ss, vs = [], [], []
    for a in frames:
        m = (a[..., 3] > 200) & ~cloth(a); h, s, v = hsv(a[..., :3][m] / 255.0); k = (s > COLOUR) & (v > DARK); hs.append(h[k]); ss.append(s[k]); vs.append(v[k])
    h, s, v = np.concatenate(hs), np.concatenate(ss), np.concatenate(vs)
    return (float(np.angle(np.mean(np.exp(2j * np.pi * h))) / (2 * np.pi) % 1), float(s.mean()), float(v.mean())) if len(h) > 200 else None
def level(a, dh, ks, kv):
    h, s, v = hsv(a[..., :3] / 255.0); m = (a[..., 3] > 0) & ~cloth(a) & (s > TOUCH) & (v > TOUCH)
    o = rgb((h + dh) % 1, np.clip(s * ks, 0, 1), np.clip(v * kv, 0, 1)) * 255.0; out = a.copy(); out[..., :3][m] = o[m]
    back = cloth(out) & m; out[..., :3][back] = a[..., :3][back]   # a pixel the change would turn into cloth stays as it was
    return out
def main():
    dry = '--dry' in sys.argv; names = [x for x in sys.argv[1:] if not x.startswith('--')]
    for key in names:
        f = ROOT / 'books' / 'looks' / f'{key}.js'; text = f.read_text(encoding='utf-8'); m = re.search(r'^ "(X\d+)": (\{.*\})$', text, re.M); e = json.loads(m.group(2)); v = e['value']   # the file's one entry on its one line, as tools/art/pack.py reads and writes it
        moving = [x for x in v['poses'] if x == 'stand' or x.startswith('walk')]; ref = paint([pic(v['poses'][x]['src']) for x in moving]); said = []
        for side, F in (v.get('faces') or {}).items():
            now = paint([pic(F[x]['src']) for x in moving if x in F])
            if not ref or not now: said.append(f'{side}: too little paint to measure'); continue
            dh = (ref[0] - now[0] + 0.5) % 1 - 0.5; ks, kv = ref[1] / now[1], ref[2] / now[2]
            said.append(f'{side}: hue {dh * 360:+.1f} degrees, saturation x {ks:.2f}, lightness x {kv:.2f}')
            if not dry:
                for x, q in F.items():
                    if isinstance(q, dict) and 'src' in q: q['src'] = webp(level(pic(q['src']), dh, ks, kv))
        if not dry:
            note = ' The four other sides\' paints are brought to the front-right row\'s (Dec 24 2026, N868; tools/art/level.py).'
            if note not in e.get('name', ''): e['name'] = e.get('name', '').rstrip() + note
            f.write_text(text[:m.start()] + f' "{m.group(1)}": ' + json.dumps(e, ensure_ascii=False, separators=(',', ':')) + text[m.end():], encoding='utf-8')
        print(f'{key}: ' + '; '.join(said))
if __name__ == '__main__': main()
