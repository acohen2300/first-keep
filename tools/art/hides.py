# A look's pale hides painted in its side's blue (Albert, Dec 24 2026, N896: the Siege tower redrawn so that its blue shows on all four walls; his ruling N852,
# answer 12: "Fix it to what it should be. Gemini isn't perfect."). Gemini redrew the tower's front and its back that day, the hides of every wall in blue. The
# game's own front-right row still showed the front wall in white hides, so the wall went from blue to white as the tower turned an eighth.
#   python3 tools/art/hides.py [--dry] look row x,y x,y x,y ...     the named row of the look in books/looks (frontRight is its own frames), and the wall: its corners
#                                                                    in the picture's pixels from the frame's anchor (x to the right, y down, so above the feet is
#                                                                    negative); --dry measures and writes nothing
#   the Siege tower's front wall:   python3 tools/art/hides.py stower frontRight 4,-116 35,-118 37,-44 10,-29 6,-33 4,-44
# Only inside the wall, because a wheel's rim and an iron plate catch the light as pale as a hide does (tried without: the rims went blue).
# For each frame of the row: paint that is pale and without colour, or pale and cool (the hides, lit and in shade: the game's cloth test never takes them) is repainted in blue, shade
# for shade: the brightest hide as bright as the row's lit cloth (the 75th percentile of blue over its cloth, tools/art/pack.py's measure), a hide in shade as much
# darker. The rim where a hide meets a beam's dark line (colourless, darker) follows it. Timber, metal, outline and the cloth already there are left as they are.
import base64, io, json, pathlib, re, sys
import numpy as np, cv2
from PIL import Image
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pack
PALE, GREY, RIM = 170, 0.15, (110, 0.25)   # a hide is paint brighter than PALE with under GREY of saturation (looked at on the tower: its iron plates are under 170, its timber over 0.3 of saturation); its rim is paint beside it brighter than RIM[0] with under RIM[1] of saturation
GLARE = 1.2   # cloth in the wall bluer than GLARE times the row's lit cloth is a speck of a hide's highlight, and is brought to the lit cloth
COOL, WARM = 0.3, 1.15   # a hide in shade is drawn a pale blue-grey: pale paint with under COOL of saturation whose red is under WARM times its blue (a timber's highlight is as pale and warmer)
def hides(a):
    rgb = a[..., :3].astype(np.float32); mx, mn = rgb.max(-1), rgb.min(-1); sat = (mx - mn) / np.maximum(mx, 1); solid = a[..., 3] > 40
    seed = solid & (mx > PALE) & ((sat < GREY) | ((sat < COOL) & (rgb[..., 0] < rgb[..., 2] * WARM))); rim = (cv2.dilate(seed.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & solid & ~seed & (mx > RIM[0]) & (sat < RIM[1])
    return seed | rim, mx
def main():
    dry = '--dry' in sys.argv; key, row, *wall = [x for x in sys.argv[1:] if not re.fullmatch(r'--[a-z]+', x)]; wall = np.array([[float(n) for n in c.split(',')] for c in wall])
    def inside(a, at): m = np.zeros(a.shape[:2], np.uint8); cv2.fillPoly(m, [np.round(wall + np.array(at)).astype(np.int32)], 1); return m > 0
    path, text, m, e = pack.look(key); v = e['value']; F = v['poses'] if row == 'frontRight' else v['faces'][row]; pics = {k: pack.pic_of(o['src']) for k, o in F.items() if isinstance(o, dict)}
    cloth = np.concatenate([a[pack.tinted(a)][:, :3] for a in pics.values()]).astype(np.float32); lit = np.percentile(cloth[:, 2], pack.LEVEL); near = cloth[np.abs(cloth[:, 2] - lit) < 6]; blue = near.mean(0) * (lit / near[:, 2].mean())   # the colour of the row's lit cloth
    top = np.percentile(np.concatenate([hides(a)[1][hides(a)[0] & inside(a, F[k]['at'])] for k, a in pics.items()]), pack.LEVEL); n = 0
    for k, a in pics.items():
        h, mx = hides(a); h &= inside(a, F[k]['at']); solid = int((a[..., 3] > 200).sum()); was = int(pack.tinted(a).sum())
        a[..., :3][h] = np.clip(blue[None, :] * (mx[h] / top)[:, None], 0, 255).round().astype(np.uint8); n += int(h.sum())
        glare = inside(a, F[k]['at']) & pack.tinted(a) & (a[..., 2] > lit * GLARE); a[..., :3][glare] = blue.round().astype(np.uint8)   # a speck the cloth test already takes, far paler than the lit cloth: a hide's highlight
        print(f'  {row} {k}: {int(h.sum())} px of hide repainted; cloth {was / solid * 100:.1f}% -> {int(pack.tinted(a).sum()) / solid * 100:.1f}%')
        if not dry: F[k]['src'] = 'data:image/webp;base64,' + base64.b64encode(pack.webp(a)).decode()
    note = f' The {"front-right" if row == "frontRight" else row} row\'s white hides, its front wall, are repainted in the side\'s blue, as the tower redrawn on Dec 24 wears them on every wall (N896; N852, answer 12; tools/art/hides.py).'
    if not dry:
        if note not in e['name']: e['name'] = e['name'].rstrip() + note
        if 'N896' not in e['cite']: e['cite'] = e['cite'] + ['N896']
        path.write_text(text[:m.start()] + f' "{m.group(1)}": ' + pack.dump(e) + text[m.end():], encoding='utf-8')
    print(f'{key} {row}: {n} px over {len(pics)} frames; the row\'s lit cloth {blue.round(0).tolist()}, its brightest hide {top:.0f}')
if __name__ == '__main__': main()
