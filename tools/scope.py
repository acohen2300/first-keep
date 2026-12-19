# The page's scripts share one top level (v196, the QC protocol: a name declared in two of them threw when the page opened,
# and checking each script alone could not see it). Joined in their order, node checks the whole; any error stops the commit.
import re, subprocess, sys, pathlib, tempfile, os
root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
s = (root / 'index.html').read_text(encoding='utf-8'); parts = []
for m in re.finditer(r'<script([^>]*)>(.*?)</script>', s, re.S):
    src = re.search(r'src="([^"]+)"', m.group(1))
    if src:
        f = root / src.group(1)
        if f.exists() and f.suffix == '.js': parts.append(f.read_text(encoding='utf-8'))
    else: parts.append(m.group(2))
with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as t: t.write('\n;\n'.join(parts))
r = subprocess.run(['node', '--check', t.name], capture_output=True, text=True); os.unlink(t.name)
if r.returncode:
    print('the page as one: ' + next((l for l in r.stderr.split('\n') if 'Error' in l), r.stderr.strip()[:200]), file=sys.stderr); sys.exit(1)
print('the page as one: ok')
