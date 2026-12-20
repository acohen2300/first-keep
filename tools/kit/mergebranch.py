# mergebranch.py BRANCH BASE "build description": brings a helper's branch onto the main line in /home/claude/first-keep.
# Books are merged entry by entry (merge3.py), RULINGS/LIST keep both sides, tools/check.py is merged three ways with both
# sides kept where both appended (each such hunk printed), and any other code conflict stops with the file named.
import subprocess, sys, os
REPO = '/home/claude/first-keep'
br, base, what = sys.argv[1], sys.argv[2], sys.argv[3]
def git(*a, ok=False):
    r = subprocess.run(['git', '-C', REPO, *a], capture_output=True, text=True)
    if r.returncode and not ok: sys.exit(f'git {a[0]} failed: {r.stderr.strip()[:300]}')
    return r.stdout.strip()
head = git('rev-parse', '--short', 'HEAD'); tip = git('rev-parse', '--short', br)
commits = git('rev-list', '--reverse', f'{base}..{br}').split()
changed = [f for f in git('diff', '--name-only', base, br).split('\n') if f]
print(f'{br}: {len(commits)} commits, files: {" ".join(changed)}')
stop = []
for c in commits:
    subprocess.run(['git', '-C', REPO, 'cherry-pick', '-n', c], capture_output=True, text=True)
    for f in [x for x in git('diff', '--name-only', '--diff-filter=U').split('\n') if x]:
        if f == 'tools/build.txt': git('checkout', '--theirs', f)
        elif f.startswith('books/'): git('checkout', '--ours', f)
        elif f in ('RULINGS.md', 'LIST.md'): subprocess.run(['python3', '/home/claude/kit/keepboth.py', f], cwd=REPO, capture_output=True)
        elif f == 'tools/check.py': git('checkout', '--ours', f)
        else: git('checkout', '--ours', f); stop.append(f)
        git('add', f)
    git('cherry-pick', '--quit', ok=True)
# books: entry by entry against the branch's own base
for f in changed:
    if f.startswith('books/') and f.endswith('.js'):
        print(subprocess.run(['python3', '/home/claude/kit/merge3.py', f, base, 'HEAD', tip], capture_output=True, text=True).stdout.strip())
# the checker and any conflicting code: three ways
def three(f, both_ok):
    o, b, t = [git('show', f'{r}:{f}', ok=True) for r in ('HEAD', base, tip)]
    for n, s in (('o', o), ('b', b), ('t', t)): open(f'/tmp/mb_{n}', 'w').write(s + '\n')
    r = subprocess.run(['git', 'merge-file', '-p', '/tmp/mb_o', '/tmp/mb_b', '/tmp/mb_t'], capture_output=True, text=True)
    L = r.stdout.split('\n'); out = []; i = 0; n = 0; manual = []
    while i < len(L):
        if L[i].startswith('<<<<<<< '):
            j = L.index('=======', i); k = next(x for x in range(j, len(L)) if L[x].startswith('>>>>>>> '))
            O, T = L[i + 1:j], L[j + 1:k]; n += 1
            print(f'  {f} conflict {n}: ours {len(O)} lines [{(O[0] if O else "")[:70]}] theirs {len(T)} [{(T[0] if T else "")[:70]}]')
            if both_ok: out += O + T
            else: out += ['<<<<<<< ours'] + O + ['======='] + T + ['>>>>>>> theirs']; manual.append(n)
            i = k + 1; continue
        out.append(L[i]); i += 1
    open(f'{REPO}/{f}', 'w').write('\n'.join(out).rstrip('\n') + '\n')
    return manual
if 'tools/check.py' in changed: three('tools/check.py', True)
for f in stop:
    m = three(f, False)
    if m: print(f'STOP: {f} has {len(m)} conflict(s) to merge by hand (markers left in the file)')
git('add', '-A')
files = [x for x in git('diff', '--cached', '--name-only', 'HEAD').split('\n') if x]
open(f'{REPO}/tools/build.txt', 'w').write('\n'.join([f'# Build ({what})', head] + [x for x in files if x != 'tools/build.txt'] + ['tools/build.txt']) + '\n')
git('add', 'tools/build.txt')
st = subprocess.run(['python3', 'tools/static.py'], cwd=REPO, capture_output=True, text=True).stdout
print('static:', [l[:200] for l in st.split('\n') if l.startswith('FAIL')] or 'ok')
print(subprocess.run(['python3', 'tools/scope.py'], cwd=REPO, capture_output=True, text=True).stdout.strip()[:300])
