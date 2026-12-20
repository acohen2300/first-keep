# merge3.py FILE BASE_REV OURS_REV THEIRS_REV [REPO]: a three-way merge of one book, entry by entry ("Xnnn": {...} lines), writing FILE from OURS' text with THEIRS' own changes and new entries put in
import json, re, subprocess, sys
f, b, o, t = sys.argv[1:5]; repo = sys.argv[5] if len(sys.argv) > 5 else '/home/claude/first-keep'
show = lambda rev: subprocess.run(['git', '-C', repo, 'show', f'{rev}:{f}'], capture_output=True, text=True).stdout.split('\n')
E = re.compile(r'^\s*"([A-Z]+\d+)":\s*(\{.*\})\s*,?\s*$')
def ents(L):
    d, at = {}, {}
    for i, l in enumerate(L):
        m = E.match(l)
        if m:
            try: d[m.group(1)] = json.loads(m.group(2)); at[m.group(1)] = i
            except Exception: pass
    return d, at
LB, LO, LT = show(b), show(o), show(t); B, _ = ents(LB); O, oi = ents(LO); T, ti = ents(LT)
bad = []
def merge(bv, ov, tv, path):
    if ov == tv: return ov
    if ov == bv: return tv
    if tv == bv: return ov
    if isinstance(ov, dict) and isinstance(tv, dict):
        bv = bv if isinstance(bv, dict) else {}; out = {}
        for k in list(ov) + [k for k in tv if k not in ov]:
            if k in ov and k in tv: out[k] = merge(bv.get(k), ov[k], tv[k], path + '.' + k)
            elif k in ov:
                if not (k in bv and ov[k] == bv[k]): out[k] = ov[k]
            elif not (k in bv and tv[k] == bv[k]): out[k] = tv[k]
        return out
    bad.append(path); return ov
L = list(LO); comma = lambda s: s.rstrip().endswith(',')
for k in O:
    if k in T and O[k] != T[k]:
        m = merge(B.get(k), O[k], T[k], k)
        if m != O[k]:
            line = LT[ti[k]].rstrip().rstrip(',') if m == T[k] else ' ' + json.dumps(m, ensure_ascii=False).join([f'"{k}": ', ''])
            L[oi[k]] = line + (',' if comma(LO[oi[k]]) else '')
new = [k for k in sorted(T, key=lambda x: ti[x]) if k not in O and k not in B]
for k in new:
    order = sorted(ti, key=lambda x: ti[x]); prev = [x for x in order[:order.index(k)] if x in O or x in new and x != k]
    cur = {E.match(l).group(1): i for i, l in enumerate(L) if E.match(l)}
    p = max([cur[x] for x in prev if x in cur], default=None)
    line = LT[ti[k]].rstrip().rstrip(',')
    if p is None: p = max(cur.values())
    if not comma(L[p]): L[p] = L[p].rstrip() + ','; L.insert(p + 1, line)
    else: L.insert(p + 1, line + ',')
gone = [k for k in O if k not in T and k in B and O[k] == B[k]]
for k in gone:
    cur = {E.match(l).group(1): i for i, l in enumerate(L) if E.match(l)}; i = cur[k]
    if not comma(L[i]) and i > 0: L[i - 1] = L[i - 1].rstrip().rstrip(',')
    del L[i]
open(f'{repo}/{f}', 'w', encoding='utf-8').write('\n'.join(L))
print(f, 'merged; theirs changed', sum(1 for k in O if k in T and O[k] != T[k]), 'new', len(new), 'removed', len(gone), 'conflicts', bad)
