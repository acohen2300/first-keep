# The index, written from the books and the code, never by hand (RULES.md, code rule 4: "Real numbers are cited and indexed"; Albert, Dec 24 2026, N868: "make sure ...
# all citation, index and sources are correct and up to date"). The books' own first lines have said "INDEX.md is written from it" and named COMMENTS and MASTER since
# the line they came from (frankenstein-refresh/v100/index.py on the branch n46-back-to-n41, whose page writers these are, brought to this line's books); the fresh start
# of Nov 20 left the pages behind. Four pages in docs/index:
#   INDEX.md             every entry of every book by its code: its name, its value, the codes it cites
#   CITATIONS.md         every source by its code: its kind, whether the source itself was opened, its text
#   INDEX-CITATIONS.md   the cross-check: every law with its sources and what uses it; every source with what uses it
#   MASTER.md            each file of the code, the whys it carries (E) in the order they stand, and the laws and book entries each why names, with their sources
#   python3 tools/index.py          writes the four pages
#   python3 tools/index.py --check  writes nothing; exits 1 if a page is not what the books say
# tools/check.py holds the same test as a rule, so a book cannot change without its index.
import json, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
CODE = ['index.html', 'menu.js', 'econ.js', 'combat.js', 'ai.js', 'sound.js']
OUT = 'docs/index'
WIDE, NAME, SHORT, WHY, SOURCE = 140, 160, 110, 100, 240   # letters shown of a value, a name, a source in the cross-check, a why, and a source on its own page (a page points to the book; the book is the one home and holds the whole)
def books(root):
    B = {}
    for f in sorted((root / 'books').glob('*.js')):
        m = re.search(r'BOOK\("(\w+)", ([\s\S]*)\);\s*$', f.read_text(encoding='utf-8')); B[m.group(1)] = json.loads(m.group(2))
    return B
def cell(v):
    def cut(x): return (x[:24] + '…') if isinstance(x, str) and len(x) > 60 and x.startswith('data:') else x
    def walk(x): return {k: walk(y) for k, y in x.items()} if isinstance(x, dict) else [walk(y) for y in x] if isinstance(x, list) else cut(x)
    return json.dumps(walk(v), ensure_ascii=False).replace('"', '').replace('|', '/').replace('\n', ' ')[:WIDE]
def one(s): return str(s).replace('|', '/').replace('\n', ' ')
def pages(root=ROOT):
    B = books(root); N, Q, E = B['citations'], B['laws'], B['comments']; home = {c: b for b, es in B.items() for c in es}
    ncodes = lambda e: [x for n in (e.get('cite') or []) for x in re.findall(r'N\d+', n)]
    uses = {}
    for b, es in B.items():
        for c, e in es.items():
            if not isinstance(e, dict): continue
            for r in (e.get('law') or []) + ncodes(e): uses.setdefault(r, []).append(c)
    named = lambda e: e.get('name') or e.get('key') or e.get('word') or e.get('chapter') or ''
    valued = lambda e: e.get('value', e.get('text', e.get('ticks', e.get('word', ''))))
    pg = ['# First Keep · 1. the Index', '', 'Written by `tools/index.py` from `books/*.js`, never by hand: every entry of every book by its code, and the codes it cites. The books are the one home and hold the whole of each entry; here a name is cut at ' + str(NAME) + ' letters and a value at ' + str(WIDE) + '.', '']
    for b, es in B.items():
        pg += [f'## {b}', '', '| Code | Name | Value | Cited |', '|---|---|---|---|']
        pg += [f'| {c} | {one(named(e))[:NAME]} | {cell(valued(e))} | {("opened" if e.get("opened") else "to open") if b == "citations" else "; ".join((e.get("law") or []) + ncodes(e))} |' for c, e in es.items() if isinstance(e, dict)] + ['']
    ci = ['# First Keep · 2. the Citations', '', 'Written by `tools/index.py` from `books/citations.js`, never by hand: every source by its code. Opened: the source itself was read; to open: it is from memory, or read only through another page. A source is cut here at ' + str(SOURCE) + ' letters; the Citations book holds the whole.', '', '| Code | Kind | Opened | Used by | Source |', '|---|---|---|---|---|']
    ci += [f'| {n} | {e.get("kind", "")} | {"yes" if e.get("opened") else "to open"} | {", ".join(uses.get(n, [])) or "-"} | {one(e["text"])[:SOURCE]} |' for n, e in N.items()]
    xc = ['# First Keep · 3. Index and Citations (the cross-check)', '', 'Written by `tools/index.py`, never by hand. Every law matched to its sources and to what uses it, and every source to what uses it.', '', '## By law', '']
    xc += [f'- **{q}** ({e.get("chapter", "")}) {one(e["text"])[:SHORT]} → {", ".join(e.get("cite") or []) or "no source"}' + (f' · used by {", ".join(uses[q])}' if q in uses else ' · used by no entry') for q, e in Q.items()]
    xc += ['', '## By citation', ''] + [f'- **{n}** [{e.get("kind", "")}{"" if e.get("opened") else ", to open"}] {one(e["text"])[:SHORT]} → {", ".join([q for q, l in Q.items() if n in (l.get("cite") or [])] + [c for c in uses.get(n, []) if not c.startswith("Q")]) or "named by no entry"}' for n, e in N.items()]
    known = set(home) - set(E); codes_in = lambda t: [x for x in dict.fromkeys(re.findall(r'\b[A-Z]{1,3}\d*[A-Z]?\d*[a-z]?\b', t)) if x in known]
    def cites(c):
        e = B[home[c]][c]; return ', '.join(e.get('cite') or []) if home[c] != 'citations' and isinstance(e, dict) else ''
    ms = ['# First Keep · 5. the Master (index, citations and comments)', '', 'Written by `tools/index.py`, never by hand: each file of the code, the whys it carries (E) in the order they first stand, and the laws (Q) and book entries each why names, with their sources (N). From any line: why, by what math, from what source. A why here is cut at ' + str(WHY) + ' letters; the Comments book holds the whole.', '']
    for f in CODE:
        seen = list(dict.fromkeys(x for x in re.findall(r'\bE\d+\b', (root / f).read_text(encoding='utf-8')) if x in E))
        ms += ['', f'## {f}', ''] + [f'- **{x}** {one(E[x]["text"])[:WHY]}' + ''.join(f' · {c}{" (" + cites(c) + ")" if cites(c) else ""}' for c in codes_in(E[x]['text'])) for x in seen]
    return {f'{OUT}/INDEX.md': '\n'.join(pg) + '\n', f'{OUT}/CITATIONS.md': '\n'.join(ci) + '\n', f'{OUT}/INDEX-CITATIONS.md': '\n'.join(xc) + '\n', f'{OUT}/MASTER.md': '\n'.join(ms) + '\n'}
def stale(root=ROOT):
    return [p for p, t in pages(root).items() if not (root / p).exists() or (root / p).read_text(encoding='utf-8') != t]
if __name__ == '__main__':
    if '--check' in sys.argv:
        bad = stale(); print('the index is what the books say' if not bad else 'not what the books say: ' + ', '.join(bad)); sys.exit(1 if bad else 0)
    (ROOT / OUT).mkdir(parents=True, exist_ok=True)
    for p, t in pages().items(): (ROOT / p).write_text(t, encoding='utf-8'); print(p, t.count('\n'), 'lines')
