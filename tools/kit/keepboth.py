# keepboth.py file...: resolve git conflict blocks by keeping ours then theirs.
# For books (a JSON-like object per line ending in "});"), the two sides each add entries after the same last line:
# ours is kept, a comma is put between, then theirs. For python, ours then theirs with two blank lines between.
import re, sys
for p in sys.argv[1:]:
    s = open(p).read(); n = 0
    def fix(m):
        global n; n += 1
        ours, theirs = m.group(1), m.group(2)
        if p.endswith('.js'):
            o = ours.rstrip('\n'); t = theirs.rstrip('\n')
            if o and not o.rstrip().endswith(',') and t.lstrip().startswith('"'): o = o.rstrip() + ','
            return o + '\n' + t + '\n'
        if p.endswith('.py'):
            return ours.rstrip('\n') + '\n\n\n' + theirs
        return ours.rstrip('\n') + '\n' + theirs
    s = re.sub(r'<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n', fix, s, flags=re.S)
    open(p, 'w').write(s); print(p, n, 'resolved')
