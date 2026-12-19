#!/bin/sh
# First Keep commit guard (Dec 19 2026, his order on switching to Opus: "QC your work and implement built in safety nets").
# Refuses a commit when: tools/check.py does not parse; a game script or book has a syntax error;
# the page's scripts joined in their order fail node's check (a name declared twice across them, v196);
# the check's code-and-book rules fail (numbers in the books, comment codes, units, rule 11's build list, duplicates).
# Installed as .git/hooks/pre-commit in the local clone (shared by its worktrees). Never bypassed with --no-verify.
ROOT="$(git rev-parse --show-toplevel)" || exit 1
cd "$ROOT" || exit 1
fail() { echo "GUARD: $1" >&2; exit 1; }
python3 -c "import ast; ast.parse(open('tools/check.py', encoding='utf-8').read())" 2>/dev/null || fail "tools/check.py does not parse"
for f in menu.js econ.js combat.js ai.js sound.js books/*.js; do
  [ -f "$f" ] || continue
  node --check "$f" 2>/dev/null || fail "$f has a syntax error"
done
python3 - "$ROOT" <<'EOF' || fail "an inline script of index.html has a syntax error"
import re, subprocess, sys, tempfile, os
s = open(os.path.join(sys.argv[1], 'index.html'), encoding='utf-8').read()
for i, b in enumerate(m.group(1) for m in re.finditer(r'<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>', s, re.S)):
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as t: t.write(b)
    r = subprocess.run(['node', '--check', t.name], capture_output=True, text=True); os.unlink(t.name)
    if r.returncode: print(r.stderr[:400], file=sys.stderr); sys.exit(1)
EOF
python3 "$ROOT/tools/scope.py" "$ROOT" >/dev/null || fail "the page's scripts declare a name twice, or another error shows only when they are joined (tools/scope.py)"
OUT="$(python3 "$ROOT/tools/static.py" 2>&1 | tail -1)"
case "$OUT" in
  "FAILS: []") ;;
  *) fail "the static rules fail: $OUT" ;;
esac
exit 0
