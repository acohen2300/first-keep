# pin.py — sets each walking and carrying frame's anchor so the body stands where the standing frame's body stands (Dec 20; his "head pop").
#   python3 tools/kit/pin.py        rewrites books/art.js in place (only the "at" of walk and carry frames; boats are left on their hull) and prints each strip's swing before and after
# Lines are written back in the book's own form (compact JSON, ASCII), so only the anchors change.
# The measure is the checker's own (body_x, walk_lines in tools/check.py), so the rule "the walk keeps one body line" passes on what this writes.
import ast, json, os, pathlib, re, sys
REPO = os.environ.get('FK_REPO') or str(pathlib.Path(__file__).resolve().parent.parent.parent)
src = open(REPO + '/tools/check.py', encoding='utf-8').read(); tree = ast.parse(src)
keep = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call))]   # as tools/static.py loads it: everything but the calls that run the check
sys.path.insert(0, REPO + '/tools'); os.chdir(REPO + '/tools')
ns = {'__name__': 'pin', '__file__': REPO + '/tools/check.py'}
exec(compile(ast.Module(body=keep, type_ignores=[]), 'check.py', 'exec'), ns)
B = ns['books'](); before, floats = ns['walk_lines'](B)
p = pathlib.Path(REPO) / 'books' / 'art.js'; lines = p.read_text(encoding='utf-8').split('\n'); n = 0
for i, line in enumerate(lines):
    m = re.match(r'(\s*)("X\d+"): (\{.*\})(,?)\s*$', line)
    if not m: continue
    e = json.loads(m.group(3)); k, X = e.get('key'), e.get('value')
    if k not in before: continue
    st = X['poses']['stand']; ref = ns['body_x'](st['src']) - st['at'][0]
    for f in X['strips']['walk'] + X['strips'].get('carry', []):
        P = X['poses'][f]
        if not isinstance(P, dict): continue
        P['at'][0] = round((ns['body_x'](P['src']) - ref) * 2) / 2; n += 1
    lines[i] = m.group(1) + m.group(2) + ': ' + json.dumps(e, separators=(',', ':')) + m.group(4)
p.write_text('\n'.join(lines), encoding='utf-8')
after, _ = ns['walk_lines'](ns['books']())
sw = lambda d: max([0] + list(d.values())) - min([0] + list(d.values()))
for k in before: print(f'{k:12s} {sw(before[k]):5.1f} -> {sw(after[k]):4.1f}')
print(f'{n} frames pinned in {len(before)} strips; left on their hull: {sorted(floats)}')
