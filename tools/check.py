# The check: run before every preview. It prints one line per rule and PASS or FAIL at the end.
#   python3 tools/check.py              books, then the game
#   python3 tools/check.py --same-play  also fail if the match plays differently from the kept one (for builds that must not change play)
#   python3 tools/check.py --accept     keep this build's match as the new one to compare against (for builds meant to change play)
#   python3 tools/check.py --deep       also replay three longer matches (other peoples, scenarios, every hazard); slow, for builds that touch much
# Every build first writes tools/build.txt: the commit it starts from on the first line, then each file it may change, one a line. Any other file changed fails.
import math, asyncio, contextlib, json, pathlib, re, sys
import run
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEPT = ROOT / 'tools' / 'kept.json'
CODE = ['index.html', 'menu.js', 'econ.js', 'combat.js', 'ai.js', 'sound.js']
SEED, MINUTES = 7, 5          # the match every build replays
DEEP = [  # (seed, labels tapped on the new-game screen, game minutes)
    (11, [], 20),
    (12, ['Easy', 'Han', '30 min', 'Siege'], 20),
    (13, ['Hard', 'Persian', 'Conquest', 'Silk Road', 'Hardest', 'Famine', 'Weather', 'Drought', 'Outlaws', 'Plague'], 25),
    (7, ['Normal'], 36, 'islands'),  # v186: 36 minutes, was 32: with the sinkhole parked the dice fall otherwise and the first wave lands at minute 34 on this seed (played out to see; at minute 32 on v185). v167: the Islands land; his side idle, his Town Center mended each minute so the match is not over when the first wave lands
]
NO_UNIT = 0
# Ceilings that may only go down (Albert, Nov 23: the rules become gates, so drift fails the check on its own)
TYPED = {'index.html': 4572, 'menu.js': 24, 'econ.js': 9, 'combat.js': 10, 'ai.js': 3, 'sound.js': 16}  # numbers other than 0 and 1 typed in the code (rule 1; most of index.html's are the art)
KINDS = {'science': 'Sourced', 'paper': 'Sourced', 'history': 'Sourced', 'source': 'Sourced', 'web': 'Sourced', 'note': 'Derived', 'design': 'Chosen', 'chosen': 'Chosen', 'art': 'Chosen', 'game': 'Chosen'}   # a source's kind, and what a number it backs is
SPARE_COMMENTS, LOOSE_CITATIONS = 0, 0   # comments the code never uses; sources (not his rulings) no entry names
BUILD = ROOT / 'tools' / 'build.txt'       # the build's own list: the commit it starts from, then every file it may change (rule 11)
PICTURES_MB = 192             # chosen: half of iPhone Safari's 384 MB ceiling for pictures held in memory

_game = run.game
@contextlib.asynccontextmanager
async def _still(*a, **k):
    """Every test's page: the double-press guard (v135, D246 again) counts real milliseconds, and a test presses as fast as the machine runs, so the page starts with it off and keeps the book's value in AGAIN; the guard's own rule turns it back on."""
    async with _game(*a, **k) as pg:
        await pg.evaluate('window.AGAIN = D.touch.again; D.touch.again = 0')
        yield pg
run.game = _still

fails = []
def rule(name, ok, detail=''):
    print(('ok    ' if ok else 'FAIL  ') + name + (': ' + detail if detail else ''))
    if not ok: fails.append(name)

def books():
    out = {}
    for f in sorted((ROOT / 'books').glob('*.js')):
        m = re.search(r'BOOK\("(\w+)",\s*(\{.*\})\);?\s*$', f.read_text(encoding='utf-8'), re.S)
        out[m.group(1)] = json.loads(m.group(2))
    return out

def typed(src):
    """The numbers typed in JavaScript other than 0 and 1, outside strings and comments (the parts of a template string inside ${} are code and count)."""
    out, i, n, stack = [], 0, len(src), []   # stack: '`' inside a template's text, '{' inside code (a ${} or a brace opened within it)
    while i < n:
        c = src[i]
        if stack and stack[-1] == '`':
            if c == '\\': i += 2; continue
            if c == '`': stack.pop(); i += 1; continue
            if src.startswith('${', i): stack.append('{'); i += 2; continue
            i += 1; continue
        if src.startswith('//', i): i = src.find('\n', i); i = n if i < 0 else i; continue
        if src.startswith('/*', i): i = src.find('*/', i + 2); i = n if i < 0 else i + 2; continue
        if c in '\'"':
            i += 1
            while i < n and src[i] != c and src[i] != '\n': i += 2 if src[i] == '\\' else 1
            i += 1; continue
        if c == '`': stack.append('`'); i += 1; continue
        if c == '{' and stack: stack.append('{')
        if c == '}' and stack and stack[-1] == '{': stack.pop()
        m = re.match(r'(\d+\.?\d*(?:e[+-]?\d+)?|\.\d+)', src[i:i + 40]) if (c.isdigit() or (c == '.' and src[i + 1:i + 2].isdigit())) and not (src[i - 1:i].isalnum() or src[i - 1:i] in '_$') else None
        if m:
            if m.group(1) not in ('0', '1', '0.', '1.'): out.append(m.group(1))
            i += len(m.group(1)); continue
        i += 1
    return out

def scripts(f):
    t = (ROOT / f).read_text(encoding='utf-8')
    return '\n'.join(re.findall(r'<script[^>]*>(.*?)</script>', t, re.S)) if f.endswith('.html') else t

def check_rules():
    # rule 1: typed numbers, by file, may only go down
    over = []
    for f in CODE:
        k = len(typed(scripts(f)))
        if k > TYPED[f]: over.append(f'{f} {k} > {TYPED[f]}')
        elif k < TYPED[f]: print(f'note  {f}: {k} typed numbers, under its ceiling of {TYPED[f]}: lower TYPED to {k}')
    rule('rule 1: no new typed numbers in the code (ceilings may only go down)', not over, ', '.join(over) if over else ', '.join(f'{f} {TYPED[f]}' for f in CODE))
    # a comment code ends its line: anything after // E123 on the same line is commented out (Nov 23: a code put mid-line silently cut the rest of hit())
    cut = [f'{f}:{n}' for f in CODE for n, l in enumerate((ROOT / f).read_text(encoding='utf-8').split('\n'), 1) for m in re.finditer(r'// (E\d+)', l) if not re.fullmatch(r'(\s+E\d+)*\s*', l[m.end():])]
    rule('every // E code ends its line, so no code hides behind a comment', not cut, ', '.join(cut[:6]))
    # rule 11: every file changed since the build began is named in the build's list; the rest are proven untouched by diff
    import subprocess
    if not BUILD.exists(): rule('rule 11: the build names the files it may change (tools/build.txt)', False, 'no tools/build.txt'); return
    lines = [l.strip() for l in BUILD.read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith('#')]
    since, named = lines[0], set(lines[1:]) | {'tools/build.txt'}
    git = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True)
    r = git('diff', '--name-only', since)
    if r.returncode: rule('rule 11: the build names the files it may change (tools/build.txt)', False, f'cannot diff from {since}: {r.stderr.strip()[:120]}'); return
    new = git('ls-files', '--others', '--exclude-standard').stdout.split()
    changed = set(r.stdout.split()) | set(new)
    stray = sorted(changed - named)
    rule(f'rule 11: only the files the build names changed since {since}; every other file is untouched by diff', not stray, ', '.join(stray[:8]) if stray else f'{len(changed)} changed, all named')

def lists_read():
    """Where the code takes numbers from a list in a book by position ([a, b, c] = D.x.y), the list holds at least as many as the code takes. The path is followed through the code's own short names (ER = D.events.rows), a name counted only where every line that sets it in its file says the same. Returns the takes that ask for more than the book holds, and how many takes were followed to a book."""
    B = books(); from_book = {}
    for name, b in B.items():
        o = {}
        for e in b.values():
            if 'key' not in e or 'value' not in e: continue
            p, t = e['key'].split('.'), o
            for k in p[:-1]: t = t.setdefault(k, {})
            t[p[-1]] = e['value']
        from_book[name] = o
    PATH = r'[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*|\[\d+\])*'
    take = re.compile(r'(?<![\w$\])])\[([^\[\]{}=()]*)\]\s*=\s*(' + PATH + r')\s*(?=[,;)\n])')
    setto = re.compile(r'(?<![\w$.])([A-Za-z_$][\w$]*)\s*=\s*(fromBook\(\'\w+\'\)(?:\.[A-Za-z_$][\w$]*)*|' + PATH + r')\s*(?=[,;\n])')
    over, followed = [], 0
    for f in CODE:
        s = re.sub(r'//[^\n]*|/\*.*?\*/', '', scripts(f), flags=re.S); names = {}
        for m in setto.finditer(s): names.setdefault(m.group(1), set()).add(m.group(2))
        names.setdefault('D', {"fromBook('measure')"})
        def value(path, depth=0):
            m = re.match(r"fromBook\('(\w+)'\)", path)
            if m: v, rest = from_book.get(m.group(1)), path[m.end():]
            else:
                head = re.match(r'[A-Za-z_$][\w$]*', path).group(0); says = names.get(head, set())
                if len(says) != 1 or depth > 8: return None
                v, rest = value(next(iter(says)), depth + 1), path[len(head):]
            for k in re.findall(r'\.([A-Za-z_$][\w$]*)|\[(\d+)\]', rest):
                if isinstance(v, dict) and k[0] in v: v = v[k[0]]
                elif isinstance(v, list) and k[1] and int(k[1]) < len(v): v = v[int(k[1])]
                else: return None
            return v
        for m in take.finditer(s):
            if '...' in m.group(1): continue
            n, v = len(m.group(1).split(',')), value(m.group(2))
            if not isinstance(v, list): continue
            followed += 1
            if n > len(v): over.append(f"{f}: [{m.group(1).strip()}] = {m.group(2)} takes {n}, the book holds {len(v)}")
    return over, followed

def said_of_game():
    """A research's history line (the Words book, why) may end by saying what it does in the game ("Game: ..."). That note agrees with the research book: it does not say the research does nothing while the book gives it an effect, and every percent it states is one of the book's numbers for that research. Returns the lines that disagree, and how many notes were read."""
    B = books(); T = {e['key']: e for e in B['tech'].values() if 'key' in e}
    why = next(e['value'] for e in B['words'].values() if e.get('key') == 'why')
    odd, read = [], 0
    for k, s in why.items():
        e = T.get(k.split(':')[-1])
        if not e or 'Game:' not in s: continue
        note, fx = s.split('Game:', 1)[1], e['value'].get('fx') or []; read += 1
        nums = [abs(f[x]) for f in fx for x in ('p', 'c', 'a') if isinstance(f.get(x), (int, float)) and not isinstance(f.get(x), bool)]
        if fx and re.search(r'does nothing|no effect|nothing but', note): odd.append(f'{k} says it does nothing; the research book gives it {len(fx)} effect' + ('s' if len(fx) > 1 else ''))
        odd += [f'{k} says {p}%; the research book has {nums}' for p in re.findall(r'(\d+(?:\.\d+)?)\s*%', note) if not any(abs(float(p) / 100 - v) < 1e-9 for v in nums)]
    return odd, read

def names_twice(src):
    """Every list of names in braces ({ a: 1, b, c() {} }) in which a name is written twice: the later one silently replaces the earlier. A small reader of JavaScript: it steps over comments, strings, templates (their ${} parts are code) and patterns between slashes, keeps a stack of the brackets it is inside, and takes a { for a list of names when it follows something that wants a value. Returns the doubles as (line, name), and how many lists and names it read. On v176 it reads the lists and names a full parser (acorn) reads, but for two patterns after a comma in a const, and finds the same three doubles."""
    WORD, SPACE = re.compile(r'[A-Za-z_$][\w$]*'), ' \t\r\n'
    WANTS = {'return', 'typeof', 'case', 'in', 'of', 'new', 'delete', 'void', 'throw', 'yield', 'await', 'else', 'do', 'instanceof'}   # words a value follows
    LIST_AFTER = {'(', '[', ',', '=', '?', ':', '?:', '...', '&&', '||', '??', '+', '!', 'return', 'yield', 'await', 'typeof', 'in', 'of', 'new'}
    out, stack, base, i, n, prev, lists, names = [], [], [0], 0, len(src), '', 0, 0
    # stack: ['{', it is a list, {name: [kinds]}, a name may start here, its line, open ?] | ['(', open ?] | ['[', open ?] | ['${', open ?] | ['`', 0] (a template's text); base: the open ? outside every bracket
    def after(j):
        while j < n and src[j] in SPACE: j += 1
        return j
    def name(top, w, kind):
        nonlocal names
        top[2].setdefault(w, []).append(kind); names += 1
    while i < n:
        c = src[i]
        if stack and stack[-1][0] == '`':                                     # a template's text
            if c == '\\': i += 2
            elif c == '`': stack.pop(); prev = 'str'; i += 1
            elif src.startswith('${', i): stack.append(['${', 0]); prev = '{'; i += 2
            else: i += 1
            continue
        if c in SPACE: i += 1; continue
        if src.startswith('//', i): i = src.find('\n', i); i = n if i < 0 else i; continue
        if src.startswith('/*', i): i = src.find('*/', i + 2); i = n if i < 0 else i + 2; continue
        top = stack[-1] if stack else None
        start = bool(top and top[0] == '{' and top[1] and top[3])              # a name of this list may start here
        if start and c != '*': top[3] = False
        if c in '\'"':
            j = i + 1
            while j < n and src[j] != c and src[j] != '\n': j += 2 if src[j] == '\\' else 1
            if start and src[after(j + 1):after(j + 1) + 1] == ':': name(top, src[i + 1:j], 'init')
            prev = 'str'; i = j + 1; continue
        if c == '`': stack.append(['`', 0]); i += 1; continue
        if c == '/' and (prev == '' or prev in WANTS or (prev not in ('word', 'num', 'str') and prev[-1:] not in ')]}')):   # a pattern between slashes, not a division
            j, cls = i + 1, False
            while j < n and (src[j] != '/' or cls) and src[j] != '\n':
                if src[j] == '\\': j += 1
                elif src[j] == '[': cls = True
                elif src[j] == ']': cls = False
                j += 1
            j += 1
            while j < n and src[j].isalpha(): j += 1
            prev = 'str'; i = j; continue
        m = WORD.match(src, i) if (c.isalpha() or c in '_$') else None
        if m:
            w, j = m.group(0), m.end()
            if start:
                kind, m2 = 'init', WORD.match(src, after(j)) if w in ('get', 'set', 'async') else None
                if m2: kind, w, j = ('init' if w == 'async' else w), m2.group(0), m2.end()
                if src[after(j):after(j) + 1] in (':', ',', '}', '('): name(top, w, kind)
            prev = w if w in WANTS else 'word'; i = j; continue
        if c.isdigit() or (c == '.' and src[i + 1:i + 2].isdigit()):
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] in '._'): j += 1
            if start and src[after(j):after(j) + 1] == ':': name(top, src[i:j], 'init')
            prev = 'num'; i = j; continue
        if c == '{':
            is_list = prev in LIST_AFTER and not (prev == ':' and not (top and top[0] == '{' and top[1]))   # after a colon only inside a list (a name's value); a ternary's colon is '?:'
            lists += is_list; stack.append(['{', is_list, {}, True, src.count('\n', 0, i) + 1, 0]); prev = '{'; i += 1; continue
        if c in '([': stack.append([c, 0]); prev = c; i += 1; continue
        if c in ')]}':
            if stack:
                t = stack.pop()
                if t[0] == '{' and t[1]: out += [(t[4], k) for k, kinds in t[2].items() if len(kinds) > 1 and sorted(kinds) != ['get', 'set']]
            prev = c; i += 1; continue
        if c == ',':
            if top and top[0] == '{' and top[1]: top[3] = True
            prev = ','; i += 1; continue
        for op in ('...', '=>', '&&', '||', '??', '==', '!=', '<=', '>=', '++', '--'):
            if src.startswith(op, i): prev = op; i += len(op); break
        else:
            here = top or base
            if c == '?' and not (src[i + 1:i + 2] == '.' and not src[i + 2:i + 3].isdigit()): here[-1] += 1    # a ternary opens (?. before a name is not one)
            if c == ':' and here[-1] > 0: here[-1] -= 1; prev = '?:'; i += 1; continue                       # and closes
            prev = c; i += 1
    return sorted(set(out)), lists, names

def check_books():
    B = books(); N, Q, E = B['citations'], B['laws'], B['comments']
    # the picture stays sharp and the rate steady (Albert, Nov 25, after Build 41 beside v111): the draw budget may shed shadows and motion, never pixels, and holds one frame rate
    dr = next(e['value'] for e in B['measure'].values() if e.get('key') == 'draw')
    rule('the picture never drops below full resolution, and the game holds one frame rate', all(r == 1 for r in dr['res']) and dr['lv']['fps'] == 0, f"res {dr['res']}, the rate from level {dr['lv']['fps']}: {dr['fps']} a second")
    code = '\n'.join((ROOT / f).read_text(encoding='utf-8') for f in CODE)
    # one home: a code is in one book only
    seen = {}; twice = []
    for name, b in B.items():
        for c in b: twice += [c] if c in seen else []; seen[c] = name
    rule('one home: every code is in one book', not twice, ', '.join(twice[:8]))
    # index → citation: every citation an entry names is in the Citations book
    lost = sorted({f'{c}→{n}' for b in B.values() for c, e in b.items() for n in e.get('cite', []) if n not in N})
    rule('every citation named is in the Citations book', not lost, f'{len(lost)} missing, e.g. ' + ', '.join(lost[:6]) if lost else '')
    # index → law: every law an entry names is in the Laws book
    lost = sorted({f'{c}→{q}' for b in B.values() for c, e in b.items() for q in e.get('law', []) if q not in Q})
    rule('every law named is in the Laws book', not lost, f'{len(lost)} missing, e.g. ' + ', '.join(lost[:6]) if lost else '')
    # code ↔ comments, both ways
    used = {c for n in re.findall(r'//[^\n]*|/\*.*?\*/', code, re.S) for c in re.findall(r'\b(E\d+)\b', n)} | set(re.findall(r'\((E\d+)\)', code))  # every code in a // or /* */ comment, a second code on a line included
    lost = sorted(used - set(E), key=lambda c: int(c[1:]))
    rule('every comment code in the code is in the Comments book', not lost, f'{len(lost)} missing, e.g. ' + ', '.join(lost[:8]) if lost else f'{len(used)} codes')
    spare = sorted(set(E) - used, key=lambda c: int(c[1:]))
    rule(f'comments the code never uses: no more than {SPARE_COMMENTS} (may only go down)', len(spare) <= SPARE_COMMENTS, f'{len(spare)}' + (', e.g. ' + ', '.join(spare[:8]) if spare else ''))
    twice = [f'{f}: {n}' for f in CODE if (ROOT / f).exists() for n, k in Counter(re.findall(r'^function\s+([A-Za-z0-9_$]+)', (ROOT / f).read_text(), re.M)).items() if k > 1]
    rule('no function is declared twice in a file (the later one silently replaces the earlier: in v135 a new reach() in the menu was replaced by the mail\'s own, and only a picture showed it)', not twice, ', '.join(twice))
    over, followed = lists_read()
    rule('the code takes no more numbers from a list than the book holds (v177; Albert, Dec 12, N670; the outside audit\'s finding 2: the sinkhole\'s crack took ten from a list of eight from v100 to v176 and drew nothing): of the places where the code takes a book\'s list apart by position and the path can be followed to the book, none asks for more than the list has, and at least a hundred are followed', not over and followed >= 100, '; '.join(over[:4]) if over else f'{followed} takes followed to their lists')
    odd, read = said_of_game()
    rule('what a research\'s history line says of the game agrees with the research book (v177; Albert, Dec 12, N670; the outside audit\'s finding 8: Remounts\' line said "for now it does nothing" from v168, when the research was given its 10% for riders): no line says its research does nothing while the book gives it an effect, every percent a line states is one of the book\'s numbers for that research, and at least twenty such lines are read', not odd and read >= 20, '; '.join(odd[:4]) if odd else f'{read} lines read')
    twice, lists, names = [], 0, 0
    for f in CODE:
        t, l, k = names_twice(scripts(f)); twice += [f'{f} line {ln} of its script: {name}' for ln, name in t]; lists += l; names += k
    rule('no name is written twice in one list in braces: the later one silently replaces the earlier (v177; Albert, Dec 12, N670; the outside audit\'s findings 4 and 12: an old follow under the new one in the menu\'s verbs, trader twice among the menu\'s tests, bestFind twice in what the economy hands out). The reader is checked against a full parser on v176: the same lists and names but for two patterns, and the same three doubles; it must read at least a thousand lists', not twice and lists >= 1000, '; '.join(twice[:6]) if twice else f'{lists} lists, {names} names')
    # (v177 rules of the code and the books end here)
    cited = {n for b in B.values() for e in b.values() for n in e.get('cite', [])} | {n for e in E.values() for n in re.findall(r'\bN\d+\b', e['text'])}   # an entry's cite, or a comment that names its source in its words
    odd = sorted((c for c, e in N.items() if e.get('kind') not in KINDS), key=lambda c: int(c[1:]))
    rule('every source says its kind: ' + ', '.join(f'{k} ({v})' for k, v in KINDS.items()), not odd, f'{len(odd)} without, e.g. ' + ', '.join(odd[:8]) if odd else f'{len(N)} sources')
    record = {c for c, e in N.items() if e.get('kind') == 'design'}   # Albert's rulings: the record, kept whether or not an entry names them
    loose = sorted(set(N) - cited - record, key=lambda c: int(c[1:]))
    rule(f'sources no entry names (his rulings aside): no more than {LOOSE_CITATIONS} (may only go down)', len(loose) <= LOOSE_CITATIONS, f'{len(loose)}' + (', e.g. ' + ', '.join(loose[:8]) if loose else ''))
    # every entry Sourced (a source outside the game says it), Derived (a law works it out, or it was measured on the game), or Chosen (his call, or a design or another game's); counted, not stored, so it can't drift from the cites
    how = lambda e: 'Sourced' if any(KINDS.get(N.get(n, {}).get('kind')) == 'Sourced' for n in e.get('cite', [])) else 'Derived' if e.get('law') or any(N.get(n, {}).get('kind') == 'note' for n in e.get('cite', [])) else 'Chosen'
    tally = Counter(how(e) for b in B.values() for e in b.values() if 'value' in e)
    why = [c for b in B.values() for c, e in b.items() if 'value' in e and how(e) == 'Chosen' and not any(KINDS.get(N.get(n, {}).get('kind')) == 'Chosen' for n in e.get('cite', [])) and 'tuning' not in e.get('name', '').lower()]
    rule('every entry is Sourced, Derived or Chosen, and a Chosen one says why (his call, a design, another game, or tuning)', not why, f'{len(why)} without, e.g. ' + ', '.join(why[:8]) if why else ', '.join(f'{k} {tally[k]}' for k in ('Sourced', 'Derived', 'Chosen')))
    # units
    unset = sum(1 for e in B['measure'].values() for u in (e['unit'].values() if isinstance(e.get('unit'), dict) else [e.get('unit')]) if u == 'unset')
    rule('units: none unset', unset == 0, f'{unset} unset')
    def leaves(v): return 0 if isinstance(v, bool) else 1 if isinstance(v, (int, float)) else sum(leaves(x) for x in (v.values() if isinstance(v, dict) else v)) if isinstance(v, (dict, list)) else 0
    bare = 0
    for e in B['measure'].values():
        v, u = e['value'], e.get('unit'); n = leaves(v)
        bare += 0 if isinstance(u, str) or (isinstance(v, list) and u) or (isinstance(u, dict) and '*' in u) else n - sum(leaves(x) for k, x in v.items() if k in u) if isinstance(v, dict) and isinstance(u, dict) else n  # '*': every key of the table has the same fields, said once
    rule(f'units: every number in the Measurements book says its unit ({NO_UNIT} allowed without)', bare <= NO_UNIT, f'{bare}')
    # the Units book: one word per unit; 'A per B' is a word over the 'one' of another ('per B' alone is a rate)
    words, ones = {e['word'] for e in B['units'].values()}, {e['one'] for e in B['units'].values() if 'one' in e}
    def known(u):
        if u in words: return True
        head, *tail = ('' if u.startswith('per ') else u.split(' per ')[0]), *(u[4:] if u.startswith('per ') else u.partition(' per ')[2]).split(' per ')
        return (head == '' or head in words) and tail != [''] and all(t in ones for t in tail)
    said = set()
    def walk(u): said.add(u) if isinstance(u, str) else [walk(x) for x in (u.values() if isinstance(u, dict) else u or [])]
    for e in B['measure'].values(): walk(e.get('unit'))
    odd = sorted(u for u in said if not known(u))
    rule('units: every unit said is in the Units book', not odd, ', '.join(odd[:8]) if odd else f'{len(said)} said, {len(words)} words')
    twice = sorted(w for w in words if sum(1 for e in B['units'].values() if e['word'] == w) > 1)
    spare = sorted(w for w in words if not any(u == w or u.startswith(w + ' per ') for u in said) and not any(e['word'] == w and e.get('one') and any(u.endswith('per ' + e['one']) or (' per ' + e['one'] + ' per ') in u for u in said) for e in B['units'].values()))
    rule('units: no word twice, none unused', not twice and not spare, ', '.join(twice + spare))

async def play(after_another=False):
    async with run.game(SEED) as pg:
        if after_another: await pg.evaluate(f"fk.reset(99); for (let n = 0; n < 400; n++) sim(1 / D.step.hz); fk.reset({SEED}); fk.pause(true);")
        food0 = await pg.evaluate('SIDES[0].store.food + SIDES[0].store.wood')
        if not after_another:
            lack = await pg.evaluate("[...Object.keys(D.cost).filter((c) => fk.SH[c] && fk.SH[c].layer === 110 && !(fk.stat(c, 0, 'build') > 0 && fk.stat(c, 0, 'hp') > 0)), ...Object.keys(D.stats).filter((c) => !(D.stats[c].hp > 0))]")
            rule('every building that can be built has a build time and health, every unit has health', not lack, ', '.join(lack[:10]))
        await run.step(pg, MINUTES * 60)
        return await run.fingerprint(pg), await pg.evaluate('SIDES[0].store.food + SIDES[0].store.wood') - food0, await pg.evaluate('units.length'), list(pg.errors)

async def deep():
    out = []
    for seed, setup, minutes, *land in DEEP:
        async with run.game(seed, setup=setup) as pg:
            if not setup or land: await pg.evaluate('ECON.setBell(Infinity)')
            if land:
                await pg.evaluate(f"fk.reset({seed}, '{land[0]}'); fk.pause(true); ECON.setBell(Infinity)")
                for _ in range(minutes): await run.step(pg, 60); await pg.evaluate("(() => { const h = fk.seatOf(0); if (h) h.hp = h.hpMax; })()")
                sea = await pg.evaluate("[1, 2, 3].map((s) => AI.mind[s].crossed || 0)"); out.append(await run.fingerprint(pg)); rule(f'deep match, seed {seed}, {minutes} minutes on {land[0]}: no errors, and a computer has crossed the sea with a wave (v167)', not pg.errors and sum(sea) >= 1, '; '.join(pg.errors[:2]) or f'waves landed by each computer {sea}'); continue   # v161: the plain match's bell rings at minute 15 and ends it, and an ended game packs to nothing, so this match's mark was the same four characters' hash on every build and every map (74234e98afe7498f) and proved only that no error was met. With the bell off it plays its twenty minutes
            await run.step(pg, minutes * 60); out.append(await run.fingerprint(pg)); sea = await pg.evaluate("(() => { const C = fk.blds().filter((b) => b.side > 0 && fk.has(b, 'Shore')); return [C.length, C.filter((b) => ECON.up(b) && ECON.launch(b, 'UB1')).length, units.filter((u) => u.side > 0 && u.code === 'UB1').length, Math.round(units.filter((u) => u.side > 0 && u.code === 'UB1').reduce((n, u) => n + (u.got || 0), 0))]; })()")
            used = await pg.evaluate("[1, 2, 3].map((s) => [AI.mind[s].nPost || 0, AI.mind[s].nMan || 0, SIDES[s].lord ?? '-'])")
            rule(f'deep match, seed {seed}, {minutes} minutes, no errors', not pg.errors, '; '.join(pg.errors[:2]) or f"the computers at the end (v165, for the record, not a rule): Docks {sea[0]}, with a berth {sea[1]}, fishing boats {sea[2]}, food they landed {sea[3]}; (v175, for the record) each computer's [posts of guards made, archers sent into buildings, its lord]: {used}")
    return out

MINE = "things.filter((t) => t.side === 0).length"
async def draw():
    async with run.game(SEED) as pg:
        await run.release(pg); await pg.wait_for_timeout(1000)
        before = await pg.evaluate(MINE); steps = []
        for v in ('mtab', 'pick', 'build'):
            done = await pg.evaluate("(v) => { const all = [...document.querySelectorAll('[data-v]')].filter((b) => b.offsetParent !== null && !b.disabled && b.dataset.v.split('|')[0] === v); const b = v === 'mtab' ? all.find((b) => b.dataset.v.includes('Build')) : all[0]; if (b) b.click(); return !!b; }", v)
            steps.append(done); await pg.wait_for_timeout(400)
        placed = await pg.evaluate(MINE) - before
        await pg.wait_for_timeout(18000)
        return await run.pictures(pg), list(pg.errors), placed, steps

async def orders():
    """Two groups, two orders: the foot to one spot, then the archers to another. Each must end at its own spot, and every soldier never picked must be back where he stood (he may give way while a group passes)."""
    WHERE = "(() => { const at = (f) => { const U = units.filter((u) => u.side === 0 && f(fk.SH[u.code].class)); return [U.reduce((a, u) => a + u.bx, 0) / U.length, U.reduce((a, u) => a + u.by, 0) / U.length]; }; return { foot: at((c) => c === 'Foot'), archers: at((c) => c === 'Archers'), rest: units.filter((u) => u.side === 0 && ['Riders', 'Engines'].includes(fk.SH[u.code].class)).map((u) => [u.bx, u.by, !!u.path]), tile: fk.D.tile }; })()"
    SEND = "([who, x, y]) => { const tap = (v) => [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click(); tap('mwho|' + who + '|'); const spot = fk.tileMid(fk.hitAt(x, y)[0]); fk.tap(x, y); return spot; }"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("[1, 2, 3].forEach((s) => WAR.treaty(0, s, 'peace'))")  # the computers' early waves (dealt per match) would otherwise fight the soldiers never picked
        await run.step(pg, 40)
        for _ in range(12):  # the test army is still walking to its first places (a siege engine takes over a minute): measure from when all stand
            if not any(r[2] for r in (await pg.evaluate(WHERE))['rest']): break
            await run.step(pg, 10)
        await pg.evaluate("document.querySelector('[data-v=\"war||\"]').click()"); was = await pg.evaluate(WHERE)
        far = lambda p, q: math.hypot(p[0] - q[0], p[1] - q[1]) / was['tile']
        off = lambda now: max(far(p, q) for p, q in zip(now['rest'], was['rest']))
        a = await pg.evaluate(SEND, ['Foot', 70, 250]); most = 0
        for _ in range(6): await run.step(pg, 5); most = max(most, off(await pg.evaluate(WHERE)))
        b = await pg.evaluate(SEND, ['Archers', 320, 250])
        for _ in range(8): await run.step(pg, 5); now = await pg.evaluate(WHERE); most = max(most, off(now))
        return far(now['foot'], a), far(now['archers'], b), off(now), far(a, b), most, any(r[2] for r in was['rest'])

async def stands():
    """The picked foot make a wall and keep it; soldiers not picked do not; a new order drops it. (The Wall button is gone until Mode is built: the wall is called straight.)"""
    WALL = "(() => { const n = (c) => units.filter((u) => u.side === 0 && fk.SH[u.code].class === c && u.wall).length; return [n('Foot'), n('Archers')]; })()"
    TAP = "(v) => [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("[1, 2, 3].forEach((s) => WAR.treaty(0, s, 'peace'))")  # the computers' dealt plans attack early; this test is about our wall
        await run.step(pg, 40)
        for v in ('war||', 'mwho|Foot|'): await pg.evaluate(TAP, v)
        await pg.evaluate('WAR.stand(fk.picked(), null)')
        await run.step(pg, 120); held = await pg.evaluate(WALL)
        await pg.evaluate("fk.tap(70, 250)"); await run.step(pg, 5)  # the foot are still picked: nothing ended the pick (a second tap on Foot would put the box out, Nov 26)
        return held, await pg.evaluate(WALL)

CALM = "[1, 2, 3].forEach((s) => { const p = AI.per(s); if (p) p.waveMin = 1e9; })"  # the computers' dealt plans send waves early; checks of our own soldiers' orders run with the rivals' waves held back
async def chase():
    """Archers told to attack the farthest enemy soldier, who is walking away and out of sight: they must keep going to where he was last seen, not stop."""
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 40)
        far = await pg.evaluate("(() => { const A = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Archers'), [a] = A, E = units.filter((u) => u.side !== 0 && fk.SIDES[u.side] && fk.SH[u.code].class).sort((p, q) => Math.hypot(q.bx - a.bx, q.by - a.by) - Math.hypot(p.bx - a.bx, p.by - a.by)), [e] = E; window.WHO = A; window.FROM = [a.bx, a.by]; WAR.order(A, e, e.k); return Math.hypot(e.bx - a.bx, e.by - a.by) / fk.D.tile; })()")
        await run.step(pg, 60)
        idle, gone = await pg.evaluate("[WHO.filter((u) => u.job === 'idle').length, Math.hypot(WHO[0].bx - FROM[0], WHO[0].by - FROM[1]) / fk.D.tile]")
        return far, idle, gone

async def tower(n):
    """The first n foot are ordered at an enemy tower raised 30 tiles from home; three minutes on, what is left of the tower and of them."""
    SET = "(n) => { const h = fk.seatOf(0), k0 = fk.tileAt(h.bx, h.by - 300), N = fk.N; let t = null; for (let d = 0; d < 40 && !t; d++) for (let dx = -d; dx <= d && !t; dx++) for (const dy of [-d, d]) { t = fk.build('BW3', k0 % N + dx, Math.floor(k0 / N) + dy, fk.SIDES[2].col); if (t) break; } t.done = 1; t.hp = t.hpMax = WAR.hpMax(t); window.ITS = t; window.ITSAT = [t.bx, t.by]; window.MEN = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot').slice(0, n); WAR.order(MEN, t, fk.tileAt(t.bx, t.by)); FK.on('tick', () => { for (const u of MEN) if (u.broke) u.zBroke = true; }); }"
    LOOK = "(() => { const A = MEN.filter((u) => units.includes(u)); return { ever: MEN.filter((u) => u.zBroke).length, tower: things.includes(ITS) && ITS.hp > 0 ? Math.round(ITS.hp) : 0, alive: A.length, onIt: A.filter((u) => u.target === ITS).length, near: A.filter((u) => Math.hypot(u.bx - ITSAT[0], u.by - ITSAT[1]) < 15 * fk.D.tile).length, broke: A.filter((u) => u.broke).length }; })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 40); await pg.evaluate(SET, n); await run.step(pg, 180)
        return await pg.evaluate(LOOK)

async def defends():
    """The army stands 60 tiles from home; ten raiders fall on the town centre; the foot are picked and told Defend through the war menu."""
    RAID = "(() => { const h = fk.seatOf(0), code = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Foot').code, k0 = fk.tileAt(h.bx, h.by - 60), N = fk.N; window.RAIDERS = []; for (let d = 0; d < 10 && RAIDERS.length < 10; d++) for (let dx = -d; dx <= d && RAIDERS.length < 10; dx++) { const k = k0 + dx - d * N; if (fk.walkable(k) && !units.some((u) => u.k === k)) { const e = fk.spawn(code, 2, k, fk.rng); if (e) RAIDERS.push(e); } } for (const e of RAIDERS) WAR.fight(e, h, true); })()"
    LOOK = "(() => { const on = (c) => units.filter((u) => u.side === 0 && fk.SH[u.code].class === c && RAIDERS.includes(u.target)).length; return [on('Foot'), on('Archers')]; })()"
    TAP = "(v) => [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 40); await pg.evaluate("(() => { const h = fk.seatOf(0); WAR.order(units.filter((u) => u.side === 0 && fk.SH[u.code].class), null, fk.tileAt(h.bx, h.by - 600)); })()"); await run.step(pg, 80)
        await pg.evaluate(RAID); await run.step(pg, 3)
        for v in ('war||', 'mwho|Foot|', 'mord|defend|'): await pg.evaluate(TAP, v)
        await run.step(pg, 5)
        return await pg.evaluate(LOOK)

async def troops():
    """The troop boxes (Albert, Nov 26): War opens with nobody picked; a type box picks its soldiers, minus trims one, a second type adds its own and keeps the trim, a lit box tapped again puts its soldiers down and the last one out leaves nobody; New picks every soldier never ordered, and soldiers given an order (Hold here) leave New."""
    TAP = "(v) => { [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click(); return fk.picked().length; }"
    WORDS = "[...document.querySelectorAll('#base .mctl .six > .fl')].map((b) => b.textContent.trim().replace(/\\s+/g, ' '))"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 40); got = [await pg.evaluate(TAP, 'war||')]; words = [await pg.evaluate(WORDS)]
        for v in ('mwho|Riders|', 'mtyp|Riders|-1'): got.append(await pg.evaluate(TAP, v))
        words.append(await pg.evaluate(WORDS))
        for v in ('mwho|Foot|', 'mwho|Foot|', 'mwho|Riders|', 'mwho|new|', 'mwho|new|'): got.append(await pg.evaluate(TAP, v))
        new = [await pg.evaluate(TAP, 'mwho|Archers|'), await pg.evaluate(TAP, 'mhold||')]
        new.append((await pg.evaluate(WORDS))[0]); new.append(await pg.evaluate(TAP, 'mwho|new|'))
        new.append(await pg.evaluate("fk.picked().filter((u) => fk.SH[u.code].class === 'Archers').length"))
        return got, words, new

async def site_taps():
    """A tap on one's own site, twice: the site stands, its card is open, no trash pops up by the finger and no word 'undefined' shows anywhere. Since v188 the site is looked for all along the south of the Town Center before the north of it: the first place found used to be five tiles straight behind the Town Center, and his picture of it stands a quarter taller than the drawing (76 against 62), so its tower covers that site on the screen and a tap there is, rightly, the Town Center's (v188's second whole check failed this rule so; RULINGS)."""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 5)
        await pg.evaluate("""(() => { const h = fk.seatOf(0), N = fk.N, k0 = fk.tileAt(h.bx, h.by); for (const way of [1, -1]) for (let r = 8; r < 30; r++) for (let d = -r; d <= r; d++) { const i = k0 % N + d, j = Math.floor(k0 / N) + way * r; if (ECON.canPlace('BR1', i, j)) { window.ZQS = ECON.site(0, 'BR1', i, j); return; } } })()""")
        xy = await pg.evaluate("(() => { fk.cam.x = ZQS.vx; fk.cam.y = ZQS.vy; MENU.render(true); return fk.toScreen(ZQS.vx, ZQS.vy); })()")
        for _ in range(2):
            await pg.evaluate("([x, y]) => { fk.tap(x, y); MENU.render(true); }", xy); await pg.wait_for_timeout(700)
        await run.step(pg, 1)
        return await pg.evaluate("[fk.things().includes(ZQS), MENU.S.subject === ZQS, document.querySelectorAll('.trash').length, /undefined/.test(document.body.innerText)]")

async def picks_end():
    """Every order ends the pick: a move from the War card, and villagers sent to a bush from the map. The switches keep it: Hold, and since Nov 26 Retreat."""
    TAP = "(v) => { [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click(); return fk.picked().length; }"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 40); got = []
        for v in ('war||', 'mwho|Archers|'): got.append(await pg.evaluate(TAP, v))
        await pg.evaluate("fk.tap(70, 250)"); got.append(await pg.evaluate("fk.picked().length"))
        got.append(await pg.evaluate(TAP, 'mwho|Foot|')); got.append(await pg.evaluate(TAP, 'mord|retreat|'))
        await pg.evaluate(TAP, 'war||')
        got.append(await pg.evaluate("""(() => { const V = units.filter((u) => u.side === 0 && fk.has(u, 'Gather')).slice(0, 3), b = fk.things().filter((t) => t.kind === 'bush' && !units.some((u) => fk.dist(u, t) < 4 * fk.D.tile)).sort((a, c) => fk.dist(a, V[0]) - fk.dist(c, V[0]))[0]; /* a bush nobody stands on or near, so the tap lands on the bush (Nov 24: the turned home finds put a villager on the nearest; v149: from the lower camera a villager a tile and a half off is under the finger, so nobody within four) */ fk.select(V); MENU.render(true); fk.cam.x = b.vx; fk.cam.y = b.vy; MENU.render(true); const [x, y] = fk.toScreen(b.vx, b.vy); const n = fk.picked().length; if (fk.paused()) fk.pause(false); fk.tap(x, y); return [n, fk.picked().length, V.filter((u) => u.target === b).length]; })()"""))
        return got

async def rings():
    """An order at a foe leaves no ring on the map; a move keeps its ring."""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 40)
        await pg.evaluate("""(() => { const mine = (c) => units.filter((u) => u.side === 0 && fk.SH[u.code].class === c), foe = units.filter((u) => u.side === 2 && u.hp > 0).sort((a, b) => fk.dist(a, mine('Archers')[0]) - fk.dist(b, mine('Archers')[0]))[0], F = mine('Foot');
          WAR.order(mine('Archers'), foe, fk.tileAt(foe.bx, foe.by)); WAR.order(F, null, fk.tileAt(F[0].bx + 120, F[0].by - 80)); })()""")
        await run.step(pg, 2)
        return await pg.evaluate("[...WAR.ORD].filter((O) => O.n).map((O) => !!O.foe).sort()")

async def told():
    """Villagers carrying stone, sent to a berry bush away from home, keep to it after dropping the stone; a villager working a farm stays at it when raiders come."""
    STICK = """(() => { const h = fk.seatOf(0), d = (t) => fk.dist(t, h) / fk.D.tile, wild = (b) => units.some((u) => u.side !== 0 && u.hp > 0 && fk.has(u, 'Fight') && fk.dist(u, b) < 30 * fk.D.tile);
  const clr = (b) => Math.min(...units.filter((u) => u.side !== 0 && u.hp > 0 && fk.has(u, 'Fight')).map((u) => fk.dist(u, b))), B = fk.things().filter((t) => t.kind === 'bush' && d(t) > 30 && d(t) < 125 && fk.things().filter((q) => q.kind === 'bush' && fk.dist(q, t) < 6 * fk.D.tile).length >= 4) /* a patch with room for the four (Nov 24: an isolated bush sends the fourth to the next patch, as ruled) */.sort((a, b) => clr(b) - clr(a))[0], st = fk.things().filter((t) => t.kind === 'stone').sort((a, b) => d(a) - d(b))[0];
  const V = units.filter((u) => u.side === 0 && fk.has(u, 'Gather')).slice(0, 4); for (const u of V) ECON.gatherAt(u, st); window.ZQB = B; window.ZQV = V; return Math.round(d(B)); })()"""
    POST = """(() => { const h = fk.seatOf(0), N = fk.N, k0 = fk.tileAt(h.bx, h.by); let F = null; for (let r = 7; r < 30 && !F; r++) for (let dd = -r; dd <= r && !F; dd++) for (const [i, j] of [[k0 % N + dd, Math.floor(k0 / N) - r], [k0 % N + dd, Math.floor(k0 / N) + r]]) if (!F && ECON.canPlace('BCL1', i, j)) { F = fk.build('BCL1', i, j, fk.SIDES[0].col); F.done = 1; F.hp = F.hpMax = fk.stat('BCL1', 0, 'hp'); }
  const v = units.filter((u) => u.side === 0 && fk.has(u, 'Gather')).sort((a, b) => fk.dist(a, F) - fk.dist(b, F))[5]; ECON.gatherAt(v, F); window.ZQF = F; window.ZQW = v; return !!F; })()"""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 5); await pg.evaluate(STICK); await run.step(pg, 25)
        await pg.evaluate("WAR.order(ZQV, ZQB, fk.tileAt(ZQB.bx, ZQB.by))"); await run.step(pg, 120)
        kept = await pg.evaluate("[ZQV.filter((u) => u.target && u.target.kind === 'bush' && fk.dist(u.target, ZQB) < 6 * fk.D.tile).length, ZQV.length]")
        await pg.evaluate(POST); await run.step(pg, 30)
        await pg.evaluate("(() => { const e = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Foot'); for (let n = 0; n < 3; n++) fk.spawn(e.code, 2, fk.tileAt(ZQW.bx + 30 + 10 * n, ZQW.by + 20), fk.rng); })()")
        await run.step(pg, 6)
        return kept, await pg.evaluate("[ZQW.target === ZQF, !!(ZQW.scared || ZQW.inside || ZQW.den)]")

async def gaps():
    """Farms, tree farms, pastures, quarries, mints and foundries may stand side by side; a house keeps one tile from another house and two from anything else."""
    GAPS = """(() => { const h = fk.seatOf(0), N = fk.N, k0 = fk.tileAt(h.bx, h.by), ci = k0 % N, cj = Math.floor(k0 / N), col = fk.SIDES[0].col;
  const room = (i, j, w, hgt) => { for (let y = j - 3; y < j + hgt + 3; y++) for (let x = i - 3; x < i + w + 3; x++) if (!fk.free(y * N + x)) return false; return true; };
  let at = null; for (let r = 12; r < 60 && !at; r++) for (let d = -r; d <= r && !at; d++) for (const [i, j] of [[ci + d, cj - r], [ci + d, cj + r], [ci - r, cj + d], [ci + r, cj + d]]) if (!at && room(i, j, 14, 3) && ECON.canPlace('BCL1', i, j)) at = [i, j];
  if (!at) return 'no room'; const [i, j] = at, out = {};
  const A = fk.build('BCL1', i, j, col), n = A.n; A.done = 1;
  out.farmFarm0 = ECON.canPlace('BCL1', i + n, j); out.farmMint0 = ECON.canPlace('BI6', i + n, j); out.farmHouse0 = ECON.canPlace('BR1', i + n, j); out.farmHouse2 = ECON.canPlace('BR1', i + n + 2, j);
  return [n, out]; })()"""
    HOUSES = """(() => { const h = fk.seatOf(0), N = fk.N, k0 = fk.tileAt(h.bx, h.by), ci = k0 % N, cj = Math.floor(k0 / N), col = fk.SIDES[0].col;
  const room = (i, j, w, hgt) => { for (let y = j - 3; y < j + hgt + 3; y++) for (let x = i - 3; x < i + w + 3; x++) if (!fk.free(y * N + x)) return false; return true; };
  let at = null; for (let r = 12; r < 70 && !at; r++) for (let d = -r; d <= r && !at; d++) for (const [i, j] of [[ci + d, cj - r], [ci + d, cj + r], [ci - r, cj + d], [ci + r, cj + d]]) if (!at && room(i, j, 14, 3) && ECON.canPlace('BR1', i, j)) { const ok = ['BR1'].every(() => true); if (ok) at = [i, j]; }
  const [i, j] = at, out = {}; const A = fk.build('BR1', i, j, col), n = A.n; A.done = 1;
  out.house0 = ECON.canPlace('BR1', i + n, j); out.house1 = ECON.canPlace('BR1', i + n + 1, j); out.barracks1 = ECON.canPlace('BM1', i + n + 1, j); out.barracks2 = ECON.canPlace('BM1', i + n + 2, j); return [n, out]; })()"""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 2)
        return (await pg.evaluate(GAPS))[1], (await pg.evaluate(HOUSES))[1]

async def marks():
    """Your farm, quarry, mint, foundry, pasture and tree farm, four of them worked: the board draws their flags, glow and idle marks with no error."""
    SET = """(() => { const h = fk.seatOf(0), N = fk.N, k0 = fk.tileAt(h.bx, h.by), ci = k0 % N, cj = Math.floor(k0 / N), col = fk.SIDES[0].col, made = [];
          const room = (i, j, w, hgt) => { for (let y = j - 2; y < j + hgt + 2; y++) for (let x = i - 2; x < i + w + 2; x++) if (!fk.free(y * N + x)) return false; return true; };
          let at = null; for (let r = 8; r < 60 && !at; r++) for (let d = -r; d <= r && !at; d++) for (const [i, j] of [[ci + d, cj - r], [ci + d, cj + r], [ci - r, cj + d], [ci + r, cj + d]]) if (!at && room(i, j, 12, 6)) at = [i, j];
          const [i, j] = at; const put = (code, x, y) => { const b = fk.build(code, x, y, col); b.done = 1; b.hp = b.hpMax = fk.stat(code, 0, 'hp'); made.push(b); return b; };
          const F = put('BCL1', i, j), Q = put('BCL4', i + 3, j), M = put('BI6', i + 6, j), Fo = put('BI7', i + 9, j), P = put('BCL3', i, j + 3), T = put('BCL2', i + 3, j + 3);
          const V = units.filter((u) => u.side === 0 && fk.has(u, 'Gather')).sort((a, b) => fk.dist(a, F) - fk.dist(b, F)); ECON.gatherAt(V[0], F); ECON.gatherAt(V[1], M); ECON.gatherAt(V[2], P); ECON.gatherAt(V[3], T);
          window.ZQM = made; fk.cam.x = (F.vx + Fo.vx) / 2; fk.cam.y = (F.vy + T.vy) / 2; return made.map((b) => b.code); })()"""
    async with run.game(SEED, test=True) as pg:
        errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await run.step(pg, 2); await pg.evaluate(SET); await run.step(pg, 25)
        for _ in range(3): await pg.evaluate("draw()"); await run.step(pg, 0.5)
        return await pg.evaluate("ZQM.map((b) => !!b.wk)"), errs

async def logs():
    """The copy log says how a band order ended (here: its foe dead, then a new order) and names the cause of a death with no killer."""
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("(() => { for (const s of [1, 2, 3]) AI.per(s).bold = D.ai.turn.never; return 0; })()")  # the computers send no waves here: since v127 their whole army would reach his foot first
        await run.step(pg, 40)
        await pg.evaluate("""(() => { const F = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot'), e = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Foot'); const z = fk.spawn(e.code, 2, fk.tileAt(F[0].bx + 60, F[0].by), fk.rng); WAR.order(F, z, fk.tileAt(z.bx, z.by)); })()""")
        await run.step(pg, 20)
        await pg.evaluate("(() => { const F = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot'); WAR.order(F, null, fk.tileAt(F[0].bx - 60, F[0].by)); const v = units.find((u) => u.side === 0 && fk.has(u, 'Gather')); fk.harm(v, v.hp); WAR.die(v, null, 'removed by you'); })()")
        await run.step(pg, 64)
        L = json.loads(await pg.evaluate("MENU.logText()"))
        end = [r for r in L['orders'] if r[1] == 'ended']
        lost = {k: v for r in L['rows'] for k, v in (r.get('lost') or {}).get(L['sides'][0], {}).items()}  # the log names sides by colour since Nov 24
        return (end[-1][3] if end else None), lost

async def home():
    """A stone miner whose last stone runs out, far from home: he goes idle at the mining camp (not waiting there for ever), and a minute later walks home to the town center."""
    SET = """(() => { const h = fk.seatOf(0), N = fk.N, S = fk.things().filter((t) => t.kind === 'stone').sort((a, b) => fk.dist(a, h) - fk.dist(b, h));
  let st = null, camp = null; for (const t of S) { if (fk.dist(t, h) < 25 * fk.D.tile) continue; const k0 = fk.tileAt(t.bx, t.by); for (let r = 2; r < 8 && !camp; r++) for (let d = -r; d <= r && !camp; d++) for (const [i, j] of [[k0 % N + d, Math.floor(k0 / N) - r], [k0 % N + d, Math.floor(k0 / N) + r]]) if (!camp && ECON.canPlace('BI3', i, j)) { camp = fk.build('BI3', i, j, fk.SIDES[0].col); camp.done = 1; camp.hp = camp.hpMax = fk.stat('BI3', 0, 'hp'); } if (camp) { st = t; break; } }
  for (const t of S) if (t !== st) t.amount = 0; st.amount = 4;
  const u = units.filter((u) => u.side === 0 && fk.has(u, 'Gather'))[0]; Object.assign(u, { bx: st.bx + 15, by: st.by + 15, path: null, load: 0, carry: null }); fk.place(u); ECON.gatherAt(u, st); window.ZQU = u; window.ZQH = h; window.ZQC = camp; return [Math.round(fk.dist(st, h) / fk.D.tile), Math.round(fk.dist(camp, st) / fk.D.tile)]; })()"""
    LOOK = "[ZQU.job, Math.round(fk.dist(ZQU, ZQH) / fk.D.tile)]"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 5); await pg.evaluate(SET); await run.step(pg, 30)
        a = await pg.evaluate(LOOK); await run.step(pg, 100)
        return a, await pg.evaluate(LOOK)

async def patched():
    """Every word floating over the map has its dark patch at the book's strength, and a redrawn card keeps the patches in place (read on the Town Center's card, whose row of words floats); the War card's boxes carry their own shade (Nov 26), so no patch lies under them."""
    TAP = "(v) => { [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click(); }"
    READ = "[...document.querySelectorAll('#patch i')].map((p) => { const r = p.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top), +getComputedStyle(p).opacity]; })"
    UNDER = "(() => { const P = [...document.querySelectorAll('#patch i')].map((p) => p.getBoundingClientRect()), B = [...document.querySelectorAll('#rank .tb, #base .mctl .tb, #base .mctl .duo')].filter((b) => b.offsetWidth).map((b) => b.getBoundingClientRect()); return [B.length, B.filter((b) => P.some((p) => p.left < b.right && p.right > b.left && p.top < b.bottom && p.bottom > b.top)).length]; })()"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 40)
        await pg.evaluate("(() => { MENU.S.subject = fk.seatOf(0); MENU.render(true); })()")
        got = await pg.evaluate(READ); await pg.evaluate('MENU.render(true)'); again = await pg.evaluate(READ)
        words = await pg.evaluate("[...document.querySelectorAll('#base .mctl .row2 button')].filter((b) => b.offsetWidth && !b.classList.contains('gone')).length")
        await pg.evaluate("(() => { MENU.S.subject = null; MENU.render(true); })()"); await pg.evaluate(TAP, 'war||'); await pg.evaluate('MENU.render(true)')
        return got, again == got, words, await pg.evaluate('MENU.SCR.patch.most'), await pg.evaluate(UNDER)

async def pressed():
    """A tapped button is pressed the moment the finger lands and let go after it leaves; a tap that redraws the button (Foot becomes boxed) still shows the press on the new button, and nothing is left pressed."""
    TAP = "(v) => { [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click(); }"
    PRESS = """(() => { const find = () => [...document.querySelectorAll('[data-v]')].find((x) => x.dataset.v === 'mwho|Foot|'), b = find(), o = { bubbles: true, pointerId: 1 };
  b.dispatchEvent(new PointerEvent('pointerdown', o)); const down = b.classList.contains('pr'); window.dispatchEvent(new PointerEvent('pointerup', o)); b.click(); const nb = find();
  return [down, nb !== b, nb.classList.contains('pr')]; })()"""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 40); await pg.evaluate(TAP, 'war||')
        got = await pg.evaluate(PRESS)
        await pg.wait_for_timeout(int(await pg.evaluate('MENU.SCR.press.hold * D.touch.ms')) + 200)
        return got, await pg.evaluate("document.querySelectorAll('.pr').length")

async def farway():
    """On his Timberland map (seed 3382234986), six foot ordered from beside his town centre (D28) at the rival town centre at D4, 380 steps round the forest, all set off on the way; before, the search gave up at 20,000 tiles and they said 'no way'."""
    async with run.game(3382234986) as pg:
        await run.step(pg, 2)
        return await pg.evaluate("""(() => { const N = fk.N, me = fk.seatOf(0), t = fk.seatOf(1), k0 = fk.tileAt(me.bx, me.by), code = Object.keys(fk.SH).find((c) => fk.SH[c].class === 'Foot'), S = [];
          for (let r = 4; r < 30 && S.length < 6; r++) for (let d = -r; d <= r && S.length < 6; d++) { const k = k0 + d + r * N; if (fk.walkable(k) && !units.some((u) => u.k === k)) { const u = fk.spawn(code, 0, k, fk.rng); if (u) S.push(u); } }
          WAR.order(S, t, fk.tileAt(t.bx, t.by)); return [MENU.coord(t.bx, t.by), S.map((u) => (u.path ? u.path.length : 0))]; })()""")
TAME = "(() => { const h = fk.seatOf(0), R = 80 * fk.D.tile; for (const u of units.filter((u) => u.side === -1 && Math.hypot(u.bx - h.bx, u.by - h.by) < R)) { u.hp = 0; u.gone = true; units.splice(units.indexOf(u), 1); } })()"  # v161: the wild within 80 tiles of his Town Center is taken off the map before a test of soldiers against soldiers on that ground. On the river map a pack of three wolves stands 9 tiles from where front_line puts the twenty foes: marching soldiers go for the wild beside them, so all twenty chased the wolves north-east, ours followed strung out and lost 19 for none (on v160's map the nearest wild is 35 tiles off and the same test loses none for 19)

async def front_line():
    """Twenty foe foot march at ten foot and twenty archers of ours, which are sent at them as a boxed group (v135; until then a tap on the man at the back made the group; v149: both bands twelve tiles to the left, where the turned map leaves open ground between them, a wood and a quarry stand in the old line): they take the front, nobody goes for the man at the back or past their front, and a minute on we have lost fewer than they have; then what is left of them is put back beside their own town center, where the order is over."""
    SET = "(() => { const h = fk.seatOf(0), N = fk.N, T = fk.D.tile, code = (cls) => units.find((u) => u.side === 0 && fk.SH[u.code].class === cls).code, block = (c, side, k0, n, into) => { for (let d = 0; d < 12 && into.length < n; d++) for (let dx = -d; dx <= d && into.length < n; dx++) for (const dy of [-d, d]) { const k = k0 + dx + dy * N; const e = into.length < n && fk.walkable(k) && !units.some((u) => u.k === k) && fk.spawn(c, side, k, fk.rng); if (e) into.push(e); } return into; }, P = fk.tileAt(h.bx - 12 * T, h.by - 30 * T); window.OURS = block(code('Foot'), 0, P, 10, []); block(code('Archers'), 0, P + 3 * N, 20, OURS); window.FOES = block(code('Foot'), 2, fk.tileAt(h.bx - 12 * T, h.by - 52 * T), 20, []); WAR.attack(2, P, FOES); })()"
    TAP = "(() => { const c = WAR.centreOf(OURS), F = FOES.filter((u) => units.includes(u)), f = WAR.centreOf(F), d = Math.hypot(f.bx - c.bx, f.by - c.by); window.AX = { c, a: [(f.bx - c.bx) / d, (f.by - c.by) / d] }; window.BACK = F.sort((p, q) => Math.hypot(q.bx - c.bx, q.by - c.by) - Math.hypot(p.bx - c.bx, p.by - c.by))[0]; WAR.order(OURS, WAR.group(F), BACK.k); })()"
    LOOK = "(() => { const on = (u) => ((u.bx - AX.c.bx) * AX.a[0] + (u.by - AX.c.by) * AX.a[1]) / fk.D.tile, M = OURS.filter((u) => units.includes(u)), F = FOES.filter((u) => units.includes(u)), L = F.filter((u) => !WAR.broken(u)), front = Math.min(Infinity, ...L.map(on)), c = WAR.centreOf(M), far = (v) => Math.hypot(v.bx - c.bx, v.by - c.by) / fk.D.tile, near = Math.min(Infinity, ...L.map(far)); return [M.filter((u) => on(u) > front + fk.D.front.deep + 1).length, 20 - M.length, 20 - F.length, M.filter((u) => u.target === BACK).length, M.filter((u) => F.includes(u.target) && u.target !== u.hitBy && far(u.target) > near + fk.D.front.deep + 1).length]; })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("[1, 3].forEach((s) => WAR.treaty(0, s, 'peace'))"); await pg.evaluate(CALM); await run.step(pg, 10); await pg.evaluate(TAME); await pg.evaluate(SET); await run.step(pg, 4); await pg.evaluate(TAP); await run.step(pg, 1)
        first = await pg.evaluate(LOOK); most, deep = 0, first[4]
        was = first[0]
        for _ in range(30): await run.step(pg, 2); got = await pg.evaluate(LOOK); most, deep, was = max(most, min(was, got[0])), max(deep, got[4]), got[0]   # v161: past their front on two looks running (four seconds). On the river map's dice one man of ours stood a tenth of a tile over the line at one look, in the swirl after their front had reached our own, fighting a man beside him; the fault this guards, men running through to the back (v135), lasts
        town = await pg.evaluate("(() => { const s2 = fk.seatOf(2), [bx, by] = fk.tileMid(WAR.besideK(s2)), F = FOES.filter((u) => units.includes(u)); for (const v of F) { Object.assign(v, { bx, by, path: null, job: 'idle', target: null, focus: null }); fk.place(v); } return F.length; })()"); await run.step(pg, 3)
        chase = await pg.evaluate("OURS.filter((u) => units.includes(u) && FOES.includes(u.target)).length")
        return first[3], deep, most, got[1], got[2], town, chase
async def struck_on_march():
    """Twenty of our foot (ten until v161: ten against five archers standing their ground was a coin flip that the map's dice decided; on v159 two of the ten lived, on v160 one, on the river map none, so the rule was testing luck. Twenty win it on every map tried, 15 left on the river map, and the rule is about what they do when struck, not whether ten can beat five) are moved past five enemy archers who shoot at them on the way: they kill the archers and go on to the spot (his N423: if they are attacked they should kill the thing and keep going). (v160: the fight is dice, and the dice follow the map. Played second by second on v159 and on the rounded coast, the ground, the places and the first five seconds are the same; on v159 two archers broke and ran, ours marched on and met them again on the way; on the coast one who broke ran 25 tiles the other way, rallied there and was never met. N423 as read is "fights the one who struck him, then marches on", and men on a Move do not hunt a man who has run, so the rule now counts the archers left within bowshot of ours at the end, which must be none, and still asks that most are dead.)"""
    SET = "(() => { const h = fk.seatOf(0), N = fk.N, T = fk.D.tile, code = (cls) => units.find((u) => u.side === 0 && fk.SH[u.code].class === cls).code, block = (c, side, k0, n, into) => { for (let d = 0; d < 12 && into.length < n; d++) for (let dx = -d; dx <= d && into.length < n; dx++) for (const dy of [-d, d]) { const k = k0 + dx + dy * N; const e = into.length < n && fk.walkable(k) && !units.some((u) => u.k === k) && fk.spawn(c, side, k, fk.rng); if (e) into.push(e); } return into; }; window.OURS = block(code('Foot'), 0, fk.tileAt(h.bx + 24 * T, h.by + 6 * T), 20, []); window.BOWS = block(code('Archers'), 2, fk.tileAt(h.bx + 38 * T, h.by + 12 * T), 5, []); for (const u of BOWS) Object.assign(u, { job: 'hold', goal: u.k }); window.GOAL = fk.tileAt(h.bx + 56 * T, h.by + 6 * T); WAR.order(OURS, null, GOAL); })()"
    LOOK = "(() => { const O = OURS.filter((u) => units.includes(u)), B = BOWS.filter((u) => units.includes(u)), [gx, gy] = fk.tileMid(GOAL); return [O.length, 5 - B.length, O.filter((u) => Math.hypot(u.bx - gx, u.by - gy) < 4 * fk.D.tile).length, B.filter((b) => O.some((u) => Math.hypot(u.bx - b.bx, u.by - b.by) <= WAR.stat(b).rng * fk.D.tile)).length]; })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("[1, 3].forEach((s) => WAR.treaty(0, s, 'peace'))"); await pg.evaluate(CALM); await run.step(pg, 10); await pg.evaluate(TAME); await pg.evaluate(SET); await run.step(pg, 4)
        early = await pg.evaluate("(() => { const O = OURS.filter((u) => units.includes(u)), o = O[0].ord; return [!!(o && o.band), o && o.band ? o.band.G.foes.length : 0, O.filter((u) => u.job === 'fight').length]; })()"); await run.step(pg, 66)
        return (await pg.evaluate(LOOK)) + [early]

async def rush():
    """Fourteen of our foot are sent at fourteen archers coming on to shoot them: once under the arrows they run in (Herodotus 6.112, Marathon), so they get within 3 tiles of the archers, not stand off at their range."""
    SET = "(() => { const h = fk.seatOf(0), N = fk.N, T = fk.D.tile, code = (cls) => units.find((u) => u.side === 0 && fk.SH[u.code].class === cls).code, block = (c, side, k0, n, into) => { for (let d = 0; d < 12 && into.length < n; d++) for (let dx = -d; dx <= d && into.length < n; dx++) for (const dy of [-d, d]) { const k = k0 + dx + dy * N; const e = into.length < n && fk.walkable(k) && !units.some((u) => u.k === k) && fk.spawn(c, side, k, fk.rng); if (e) into.push(e); } return into; }; window.OURS = block(code('Foot'), 0, fk.tileAt(h.bx + 30 * T, h.by + 6 * T), 14, []); window.BOWS = block(code('Archers'), 2, fk.tileAt(h.bx + 42 * T, h.by + 6 * T), 14, []); WAR.attack(2, OURS[0].k, BOWS); WAR.order(OURS, BOWS[0], BOWS[0].k); })()"
    LOOK = "(() => { const O = OURS.filter((u) => units.includes(u)), B = BOWS.filter((u) => units.includes(u)); return Math.min(99, ...O.map((u) => Math.min(...B.map((v) => Math.hypot(v.bx - u.bx, v.by - u.by) / fk.D.tile)))); })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("[1, 3].forEach((s) => WAR.treaty(0, s, 'peace'))"); await pg.evaluate(CALM); await run.step(pg, 10); await pg.evaluate(SET); close = 99
        for _ in range(15): await run.step(pg, 1); close = min(close, await pg.evaluate(LOOK))
        return close

async def elephant():
    """The war elephant (Nov 23): its blow tramples more than the man it strikes; enemy foot fighting near it lose nerve; arrows shake it, less once armoured; gone amok it tramples its own side."""
    SET = """(() => { const h = fk.seatOf(0), N = fk.N, T = fk.D.tile, at = (dx, dy) => fk.tileAt(h.bx + dx * T, h.by + dy * T), block = (c, side, k0, n, into) => { for (let d = 0; d < 12 && into.length < n; d++) for (let dx = -d; dx <= d && into.length < n; dx++) for (const dy of [-d, d]) { const k = k0 + dx + dy * N; const e = into.length < n && fk.walkable(k) && !units.some((u) => u.k === k) && fk.spawn(c, side, k, fk.rng); if (e) into.push(e); } return into; };
      window.EL = block('UM12', 0, at(30, 6), 1, []); window.PACK = block('UM1', 2, at(32, 6), 8, []); for (const u of PACK) Object.assign(u, { job: 'hold', goal: u.k }); WAR.fight(EL[0], PACK[0]);
      window.AMOK = block('UM12', 0, at(30, 30), 1, []); window.OWN = block('UM1', 0, at(30, 30), 5, []).filter((u) => u !== AMOK[0]); Object.assign(AMOK[0], { job: 'rout', routAt: K.t, broke: true, mor: 0 });
      window.SHOT = [...block('UM12', 0, at(-30, 6), 1, []), ...block('UM12', 0, at(-30, 30), 1, [])]; })()"""
    LOOK = "(() => { const hurt = (S) => S.filter((u) => !units.includes(u) || u.hp < u.hpMax).length; return [hurt(PACK), Math.min(...PACK.filter((u) => units.includes(u)).map((u) => u.mor)), hurt(OWN)]; })()"
    SHOOT = "(() => { const B = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Archers') || units.find((u) => u.side === 0 && fk.SH[u.code].class === 'Archers'); const r = SHOT.map((e) => { e.mor = 1; for (let i = 0; i < 10; i++) WAR.hit(B, e); return 1 - e.mor; }); return r; })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("[1, 3].forEach((s) => WAR.treaty(0, s, 'peace'))"); await pg.evaluate(CALM); await run.step(pg, 10); await pg.evaluate(SET); await run.step(pg, 8)
        trampled, fear, own = await pg.evaluate(LOOK)
        bare = await pg.evaluate(SHOOT)
        await pg.evaluate("(() => { const t = BOOKS.tech; const c = Object.keys(t).find((k) => t[k].key === 'elephantarmour'); fk.learn ? fk.learn(0, c) : null; return c; })()")
        armoured = await pg.evaluate(SHOOT)
        return trampled, fear, own, bare, armoured

async def no_way():
    """A wave leaves only on a whole route (none: no wave, and that rival is left alone a while); a wave stood with no way on, short of its mark, turns home at once (Nov 24: red's waves stood on a river bank, 150 tiles short, then went again)."""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 5)
        return await pg.evaluate("""(() => { const N = FK.N, wet = (k) => { const i = k % N, j = (k - i) / N; for (let dj = -6; dj <= 6; dj++) for (let di = -6; di <= 6; di++) { const q = (j + dj) * N + i + di; if (i + di < 0 || j + dj < 0 || i + di >= N || j + dj >= N || FK.walkable(q)) return false; } return true; };
          let sea = -1; for (let k = 0; k < N * N && sea < 0; k += 7) if (wet(k)) sea = k;
          const army = (s) => fk.units().filter((u) => u.side === s && ECON.soldier(u.code)), seat = (s) => fk.blds().find((b) => b.side === s && fk.has(b, 'Seat')), mk = (s, n) => { const h = seat(s); for (let i = 0; i < n; i++) FK.spawn('UM2', s, FK.tileAt(h.bx + 40 + i * 12, h.by + 40), FK.rng); return army(s); };
          const A = mk(2, 6), none = WAR.attack(2, sea, A), noWave = WAR.waves[2] === null;
          const h0 = seat(0), far = FK.tileAt(h0.bx, h0.by), went = WAR.attack(2, far, A), w = WAR.waves[2]; Object.assign(w, { S: A, to: 0, bid: false, d: Infinity, pt: FK.K.t });
          AI.decideWar(2, AI.per(2)); const kept = !!WAR.waves[2]; for (const u of A) Object.assign(u, { job: 'hold', path: null, hurtT: -1e9 });
          AI.decideWar(2, AI.per(2)); return { sea: sea >= 0, none, noWave, went, kept, home: WAR.waves[2] === null, cool: (AI.mind[2].cool || {})[0] > FK.K.t }; })()""")

async def spoils():
    """A fallen side's store goes to the side that felled its last seat (Nov 23: it went to nobody; the line read the building's board row for its killer)."""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 5)
        a = await pg.evaluate("""(() => { const S = SIDES, Y = ['food', 'wood', 'stone', 'gold', 'iron']; Object.assign(S[2].store, { food: 111, wood: 2222, stone: 3333, gold: 4444, iron: 555 });
          const had = Y.map((y) => S[0].store[y]), theirs = Y.map((y) => S[2].store[y]), killer = units.find((u) => u.side === 0);
          for (const b of fk.blds().filter((b) => b.side === 2 && fk.has(b, 'Seat'))) WAR.die(b, killer);
          const kept = Y.map((y) => S[2].store[y] === (D.start[y] || 0)), standing = fk.units().filter((u) => u.side === 2).length, fellAtSeat = ECON.fell(2);
          for (const u of fk.units().filter((u) => u.side === 2 && fk.has(u, 'Gather'))) WAR.die(u, killer); return [Y.map((y, i) => S[0].store[y] - had[i] >= theirs[i]), kept, fellAtSeat, standing, fk.units().filter((u) => u.side === 2).length]; })()""")
        await run.step(pg, 12)  # the beaten check runs on the slow beat, every 10 s
        return a, await pg.evaluate("[ECON.fell(2), fk.units().filter((u) => u.side === 2).length]")

async def full_lines():
    """Two barracks of yours: a Train tap on one whose line is full goes to the other's line, with a note naming where it went; with both full it is refused."""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 1)
        return await pg.evaluate("""(() => { for (const u of fk.units().filter((v) => v.side === 0 && ECON.soldier(v.code))) fk.vanish(u);
  const h = fk.seatOf(0), N = fk.N, k0 = fk.tileAt(h.bx, h.by), [H] = fk.bought('House'), put = (code) => { for (let r = 8; r < 40; r++) for (let d = -r; d <= r; d++) for (const [i, j] of [[k0 % N + d, Math.floor(k0 / N) - r], [k0 % N + d, Math.floor(k0 / N) + r], [k0 % N - r, Math.floor(k0 / N) + d], [k0 % N + r, Math.floor(k0 / N) + d]]) if (ECON.canPlace(code, i, j)) { const t = ECON.site(0, code, i, j); t.done = 1; return t; } return null; };
  const b1 = put('BM1'), b2 = put('BM1'), [c] = fk.trains('BM1', 0).filter((x) => fk.aged(x, 0)), cap = fk.stat('BM1', 0, 'queue'), got = [cap];
  for (let n = 0; n < 9 && ECON.popCap(0) < ECON.popOf(0) + 2 * cap + 1; n++) put(H);
  for (let n = 0; n < cap; n++) ECON.queue(b1, c);
  got.push(b1.q.length, MENU.act('train', c, b1), b1.q.length, b2.q.length, MENU.mail[0] && MENU.mail[0].text);
  for (let n = 1; n < cap; n++) MENU.act('train', c, b1);
  got.push(b2.q.length, MENU.act('train', c, b2), b1.q.length, b2.q.length, MENU.log.no['train: ' + MENU.WD.say.lineFull] || 0, MENU.WD.say.lineOther.replace('{b}', ECON.nameOf('BM1').toLowerCase()));
  return got; })()"""), pg.errors
async def thin_ice():
    """Albert's log (Nov 21, seed 3382234986): soldiers drowned marching, as a crossing mode let them onto ice too thin to bear one of them. On the lake nearest your Town Center, ice at 0.8 of what bears a soldier at the safe load:
    no soldier of any side, with a crossing mode or without, gets a way onto it, none drowns, and the ice stays whole; at 1.2 of it yours (normal) may step on and the computer's (ai of them) may not."""
    FIND = """() => { const me = FK.ME ?? ME, seat = FK.seatOf(me), N = FK.N; let best = -1, land = -1, bd = Infinity;
  for (let k = 0; k < N * N; k++) { if (!(FK.H[k] <= -FK.D.wade / 2 && DEP[k] >= FK.D.edge)) continue; let l = -1; for (const [dx, dy] of FK.D.ways) { const q = k + dy * N + dx; if (FK.H[q] > 0 && FK.walkable(q)) l = q; } if (l < 0) continue;
    const [x, y] = FK.tileMid(k), d = Math.hypot(x - seat.bx, y - seat.by); if (d < bd) [bd, best, land] = [d, k, l]; }
  const foe = Object.keys(FK.SIDES).map(Number).find((s) => s !== me); window.__ice = { me, foe, k: best, land, code: 'UM1', drowned: 0 }; FK.on('drown', () => window.__ice.drowned++); return best >= 0; }"""
    SET = """(f) => { const T = window.__ice; FK.K.snow = 0; const h = Math.sqrt(massOf(T.code) / FK.D.ice.load.safe) * f; FK.K.fds = (onsetOf(T.k) + (h / FK.D.ice.alpha.bare) ** 2) * FK.D.day; }"""
    SEND = """() => { const T = window.__ice, U = []; for (const s of [T.me, T.me, T.foe, T.foe]) { const u = FK.spawn(T.code, s, T.land, FK.rng); if (s === T.me) u.ice = 'normal'; U.push(u); } return U.map((u) => FK.go(u, T.k)); }"""
    BEARS = """() => { const T = window.__ice, [a, b] = [T.me, T.foe].map((s) => FK.spawn(T.code, s, T.land, FK.rng)); a.ice = 'normal'; return [FK.walkable(T.k, a), FK.walkable(T.k, b)]; }"""
    async with run.game(3382234986, test=True) as pg:
        if not await pg.evaluate(FIND): return None
        await pg.evaluate(SET, 0.8); ways = await pg.evaluate(SEND)
        for _ in range(12): await pg.evaluate(SET, 0.8); await run.step(pg, 1)
        got = await pg.evaluate('() => [window.__ice.drowned, HOLES.size]')
        await pg.evaluate(SET, 1.2); bears = await pg.evaluate(BEARS)
        return ways, got, bears, pg.errors[:2]
async def alarmed():
    """The alarm leaves nobody idle in the open: 50 villagers spread over the base, Shelter rung; 30 s on every building with room is full and the rest are beside the town center or still on their way (Albert's raid, Nov 21: 8 in, 30 idle, 15 walking)."""
    SET = """(() => { const h = fk.seatOf(0), T = fk.D.tile, v0 = units.filter((u) => u.side === 0 && fk.has(u, 'Gather'))[0];
  for (let i = 0; i < 44; i++) ECON.spawnBy(h, v0.code);
  units.filter((u) => u.side === 0 && fk.has(u, 'Gather')).forEach((u, i) => { const a = i * 2.4, r = (7 + (i % 12) * 2.2) * T; Object.assign(u, { bx: h.bx + Math.cos(a) * r, by: h.by + Math.sin(a) * r, path: null, load: 0, carry: null, target: null, job: 'idle' }); fk.place(u); }); })()"""
    LOOK = """(() => { const h = fk.seatOf(0), V = units.filter((u) => u.side === 0 && fk.has(u, 'Gather') && !u.gone), c = { n: V.length, inside: 0, walking: 0, open: 0, beside: 0, other: 0 };
  for (const u of V) c[u.inside ? 'inside' : u.path || u.job === 'walk' || u.job === 'shelter' ? 'walking' : fk.isIdle(u) ? (fk.atB(u, h) ? 'beside' : 'open') : 'other']++;
  c.room = fk.blds().filter((b) => b.side === 0 && ECON.up(b) && ECON.hold(b)).reduce((n, b) => n + ECON.hold(b), 0); return c; })()"""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 3); await pg.evaluate(SET); await run.step(pg, 1)
        await pg.evaluate("ECON.alarm('shelter')"); await run.step(pg, 30)
        return await pg.evaluate(LOOK), pg.errors[:2]
ROW = "[...document.querySelectorAll('#base .mt.W .cell')].map((b) => b.textContent.trim() + (b.classList.contains('lit') ? '*' : '') + (b.classList.contains('dim') ? '~' : ''))"
async def missions():
    """The War card's tall row (Albert, Nov 26): Attack, Move, Hold, then the pad To Death, Defend, Stop, Retreat; nothing is lit as it opens; with nobody picked every box is dim but Attack and Move, which may be armed first (Albert, Nov 27, N585). With nobody picked Retreat does nothing; Move sends nobody and lights."""
    TAP = "(v) => { [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click(); return fk.picked().length; }"
    HOMING = "units.filter((u) => u.side === 0 && u.job === 'rout').length"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 40); await pg.evaluate(TAP, 'war||')
        row = await pg.evaluate(ROW)
        await pg.evaluate("fk.select(null)"); n = await pg.evaluate(TAP, 'mord|retreat|'); h = await pg.evaluate(HOMING); m = await pg.evaluate(TAP, 'mord|move|')
        return row, (n, h, m, await pg.evaluate(ROW))

async def retreats():
    """Retreat is a switch (Albert, Nov 26): the foot are sent out from home and put on Hold; Retreat on: all walk home, the box lit, Hold off, the pick kept; six seconds on they are nearer home; tapped again they stop where they stand, unlit, not on Hold and in the state a move that has arrived leaves them in, and twenty seconds on have not moved; on again and left alone they are home, idle, and the light is out."""
    TAP = "(v) => [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click()"
    OUT = "() => { const h = fk.seatOf(0), M = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot'); window.MEN = M; WAR.order(M, null, fk.tileAt(h.bx + 300, h.by)); }"
    LOOK = "(() => { const h = fk.seatOf(0), T = fk.D.tile; window.AT = MEN.map((u) => [u.bx, u.by]); return { picked: fk.picked().length, home: MEN.filter((u) => u.job === 'rout' && u.routAt == null).length, hold: MEN.filter((u) => u.stand).length, lit: !!document.querySelector('[data-v=\"mord|retreat|\"].lit'), jobs: [...new Set(MEN.map((u) => u.job))].sort().join('+'), far: +(MEN.reduce((a, u) => a + fk.dist(u, h), 0) / MEN.length / T).toFixed(1) }; })()"
    MOVED = "+Math.max(...MEN.map((u, i) => Math.hypot(u.bx - AT[i][0], u.by - AT[i][1]) / fk.D.tile)).toFixed(1)"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 40); await pg.evaluate(OUT); await run.step(pg, 60); was = await pg.evaluate("[...new Set(MEN.map((u) => u.job))].sort().join('+')")
        for v in ('war||', 'mwho|Foot|', 'mhold||'): await pg.evaluate(TAP, v)  # Hold keeps the pick (N672)
        a = await pg.evaluate(LOOK); await pg.evaluate(TAP, 'mord|retreat|'); b = await pg.evaluate(LOOK)
        await run.step(pg, 6); c = await pg.evaluate(LOOK); await pg.evaluate(TAP, 'mord|retreat|'); d = await pg.evaluate(LOOK)
        await run.step(pg, 20); moved = await pg.evaluate(MOVED); e = await pg.evaluate(LOOK)
        await pg.evaluate(TAP, 'mord|retreat|'); await run.step(pg, 120); f = await pg.evaluate(LOOK)
        return [a, b, c, d, e, f], moved, was, pg.errors[:2]

CTL = """window.Z = { tap: (v) => { const b = [...document.querySelectorAll('[data-v]')].find((b) => b.offsetParent !== null && b.dataset.v === v); if (b) b.click(); return !!b; }, cls: (c) => units.filter((u) => u.side === 0 && fk.SH[u.code].class === c && u.hp > 0),
  mt: (t) => { fk.cam.x = t.vx; fk.cam.y = t.vy; MENU.render(true); fk.tap(...fk.toScreen(t.vx, t.vy)); MENU.render(true); }, box: (c) => [...document.querySelectorAll('#base .mctl .six > .fl')].map((b) => b.textContent.trim().replace(/\\s+/g, ' ') + (b.querySelector('.has') ? '*' : '')).find((w) => w.startsWith(c)),
  home: () => { Z.tap('mhome||'); fk.select(null); MENU.S.aim = null; MENU.render(true); } }; if (fk.paused()) fk.pause(false); true"""
async def controls():
    """The control rule sheet (Albert, Nov 26, N582), each line driven by real taps on the map: picking by tap adds and drops; with soldiers picked a tap on ground moves and a tap on an enemy attacks, and the pick ends; with nobody picked a tap primes a target and Attack fires at it; ground primes only while War is open; a tap on your own building is never a troop order; a box takes soldiers only, after a quarter-second hold."""
    out = {}
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("[1, 3].forEach((s) => WAR.treaty(0, s, 'peace')); WAR.treaty(0, 2, 'war')"); await pg.evaluate(CALM); await run.step(pg, 60); await pg.evaluate(CTL)
        await pg.evaluate("fk.K.iceMem = { mode: 'normal', year: -1 }; 0")  # v149: on the turned map the rival's test army stands in a wood, and an order through a wood asks how to cross (v140) and keeps the pick until answered; the answer is given for the game here
        out['pick'] = await pg.evaluate("(() => { const F = Z.cls('Foot'), A = Z.cls('Archers'); Z.mt(F[0]); const p = fk.picked()[0], a = [fk.picked().length, MENU.S.war]; Z.mt(A.find((u) => u !== p) || A[0]); a.push(fk.picked().length, Z.box('Foot'), Z.box('Archers')); Z.mt(fk.picked()[0]); a.push(fk.picked().length); return a; })()")
        out['move'] = await pg.evaluate("(() => { Z.home(); Z.tap('war||'); Z.tap('mwho|Foot|'); const F = Z.cls('Foot'); fk.cam.x = F[0].vx; fk.cam.y = F[0].vy; MENU.render(true); const [x, y] = fk.toScreen(F[0].vx, F[0].vy); fk.tap(x + 100, y - 90); MENU.render(true); return [fk.picked().length, F.filter((u) => u.job === 'march').length]; })()")
        await run.step(pg, 1)
        out['attack'] = await pg.evaluate("(() => { Z.home(); const e = units.find((u) => u.side === 2 && fk.SH[u.code].class && u.hp > 0); Z.tap('war||'); Z.tap('mwho|Riders|'); const R = Z.cls('Riders'); Z.mt(e); return [fk.picked().length, R.filter((u) => u.focus && u.focus.side === 2).length, R.length]; })()")
        await run.step(pg, 1)
        out['prime'] = await pg.evaluate("(() => { Z.home(); const e = units.filter((u) => u.side === 2 && fk.SH[u.code].class && u.hp > 0).at(-1); Z.mt(e); const a = [MENU.S.war, !!(MENU.S.aim && MENU.S.aim.t === e), MENU.S.subject == null]; Z.tap('mwho|Archers|'); const A = Z.cls('Archers'), ok = Z.tap('mord|attack|'); return [a, fk.picked().length, !!MENU.S.aim, A.filter((u) => u.focus === e).length, A.length]; })()")
        await run.step(pg, 1)
        out['ground'] = await pg.evaluate("(() => { Z.home(); Z.tap('war||'); fk.tap(150, 300); MENU.render(true); const a = !!MENU.S.aim; fk.tap(150, 300); MENU.render(true); const b = !!MENU.S.aim; Z.tap('mwho|Foot|'); const g = Z.cls('Foot').map((u) => u.goal).join(); Z.tap('mord|move|'); const c = [fk.picked().length, Z.cls('Foot').map((u) => u.goal).join() === g]; Z.home(); fk.tap(150, 300); MENU.render(true); return [a, b, c, !!MENU.S.aim, MENU.S.war]; })()")
        out['own'] = await pg.evaluate("(() => { Z.home(); Z.tap('war||'); Z.tap('mwho|Foot|'); Z.tap('mhold||'); Z.tap('mwho|Foot|'); /* Hold keeps the pick (N672): the foot are let go by their own box */ const F = Z.cls('Foot'), g = F.map((u) => u.goal).join(), t = fk.seatOf(0); Z.mt(t); return [fk.picked().length, MENU.S.subject === t, MENU.S.war, F.map((u) => u.goal).join() === g]; })()")
        xy = await pg.evaluate("(() => { Z.home(); const F = Z.cls('Foot'), v = units.find((u) => u.side === 0 && fk.has(u, 'Gather')); v.bx = F[0].bx + fk.D.tile; v.by = F[0].by; fk.place(v); window.VIL = v; fk.cam.x = F[0].vx; fk.cam.y = F[0].vy; MENU.render(true); return fk.toScreen(F[0].vx, F[0].vy); })()")
        hold = await pg.evaluate('D.touch.hold')
        await pg.mouse.move(xy[0] - 150, xy[1] - 150); await pg.mouse.down(); await pg.wait_for_timeout(hold + 40); await pg.mouse.move(xy[0], xy[1], steps=4); await pg.mouse.move(xy[0] + 150, xy[1] + 110, steps=4); await pg.mouse.up(); await pg.wait_for_timeout(100)
        out['box'] = await pg.evaluate("[fk.picked().length > 0, fk.picked().every((u) => fk.SH[u.code].class), fk.picked().includes(VIL), MENU.S.war]") + [hold]
        out['errors'] = pg.errors[:2]
    return out

async def seeks():
    """Soldiers sent at one enemy unit by a tap on it seek it (Albert, Nov 26: 'tap an enemy soldier, it launches and seeks it'): an enemy foot soldier 14 tiles off walks away the whole time; the cavalry are picked and he is tapped; 36 s on they are on him and he is hurt. (v161: he is given 99,999 health so he outlives the chase; on the river map's dice the game set his health back to a foot soldier's 60 five seconds in, which side or event did it was not traced, and the riders killed him at about 36 s, so the last look found nobody on a dead man and read his hurt as 100,005. They had sought him and killed him. FLEE now gives the borrowed health back at each look and keeps count of what he lost.)"""
    SET = "(() => { const M = Z.cls('Riders'), code = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Foot').code, T = fk.D.tile, c = M.reduce((a, u) => [a[0] + u.bx / M.length, a[1] + u.by / M.length], [0, 0]); let e = null; for (let d = 14; d < 30 && !e; d++) { const k = fk.tileAt(c[0] + d * T, c[1]); if (fk.walkable(k) && !units.some((u) => u.k === k)) e = fk.spawn(code, 2, k, fk.rng); } e.hpMax = e.hp = 99999; window.MEN = M; window.FOE = e; const far = fk.tileAt(e.bx + 45 * T, e.by + 10 * T); window.HURT = 0; window.FLEE = () => { if (FOE.hpMax !== 99999) { HURT += Math.max(0, FOE.hpMax - FOE.hp); FOE.hpMax = FOE.hp = 99999; } if (FOE.job !== 'march' && FOE.job !== 'walk') WAR.order([FOE], null, far); }; FLEE(); Z.tap('war||'); Z.tap('mwho|Riders|'); Z.mt(e); return [fk.picked().length, M.filter((u) => u.focus === e).length]; })()"
    LOOK = "(() => { FLEE(); const T = fk.D.tile, A = MEN.filter((u) => u.hp > 0); return [+Math.min(...A.map((u) => Math.hypot(u.bx - FOE.bx, u.by - FOE.by) / T)).toFixed(1), A.filter((u) => u.target === FOE).length, HURT + 99999 - Math.round(FOE.hp)]; })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("WAR.treaty(0, 2, 'war')"); await pg.evaluate(CALM); await run.step(pg, 40); await pg.evaluate(CTL); a = await pg.evaluate(SET)
        for _ in range(6): await run.step(pg, 6); b = await pg.evaluate(LOOK)
        return a, b, pg.errors[:2]

async def ghost_snap():
    """The building ghost snaps to the smallest gap a pair may keep (Albert, Nov 26, N583): a house, a farm and a mill are stood near the Town Center, and a second of each is held one tile past its true gap and one row off; the house lands at 1 (it used to stop at 2) and the farm at 0; the mill, whose true gap is the old lane, is read for the record. Held in the same row on a spot that fits, it stays under the finger."""
    JS = "(() => { const out = {}, codeOf = (n) => Object.keys(fk.SH).find((c) => fk.SH[c].name === n), h = fk.seatOf(0), tol = D.place.tol.least; for (const name of ['House', 'Farm', 'Mill']) { const c = codeOf(name); let b = null; for (let r = 6; r < 30 && !b; r++) for (const [dx, dy] of [[r, 0], [0, r], [-r, 0], [0, -r], [r, r], [-r, -r]]) { const i = h.i + dx, j = h.j + dy; if (!b && ECON.canPlace(c, i, j, 0, true) && [1, 2, 3, 4, 5, 6, 7, 8].every((d) => ECON.canPlace(c, i + d + 3, j, 0, true))) b = fk.build(c, i, j, fk.SIDES[0].col); } const n = b.n, min = [0, 1, 2, 3, 4].find((g) => ECON.canPlace(c, b.i + n + g, b.j, 0, true)), [x, y] = ECON.spot(0, c, b.i + n + min + 1, b.j + 1, tol), [x2] = ECON.spot(0, c, b.i + n + min + 1, b.j, tol); out[name] = [min, x - b.i - n, y - b.j, x2 - b.i - n]; } return out; })()"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 40); return await pg.evaluate(JS), pg.errors[:2]

async def arming():
    """Attack and Move arm (Albert, Nov 27, N585; the Nov 26 sheet's 'never arm' is withdrawn): tapped with no target the box lights, the next tap on the map is the order and the light goes out. Three doors, one command: the command first, then the troops, then the map; the troops first, then the command, then the map; the target first (the prime test above). Tapped again it goes out; the other one takes the light; a tap on an enemy attacks even with Move lit; picking troops sends nobody; closing War puts it out."""
    out = {}
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("[1, 3].forEach((s) => WAR.treaty(0, s, 'peace')); WAR.treaty(0, 2, 'war')"); await pg.evaluate(CALM); await run.step(pg, 60); await pg.evaluate(CTL)
        await pg.evaluate("Z.lit = (o) => !!document.querySelector(`#base [data-v='mord|${o}|'].lit`); Z.goals = (c) => Z.cls(c).map((u) => u.goal).join(); Z.far = (c) => { const F = Z.cls(c); fk.cam.x = F[0].vx; fk.cam.y = F[0].vy; MENU.render(true); const [x, y] = fk.toScreen(F[0].vx, F[0].vy); fk.tap(x + 100, y - 90); MENU.render(true); return F.filter((u) => u.job === 'march').length === F.length; }; true")
        out['command first'] = await pg.evaluate("(() => { Z.home(); Z.tap('war||'); const g = Z.goals('Foot'); Z.tap('mord|move|'); const a = [Z.lit('move'), fk.picked().length]; Z.tap('mwho|Foot|'); const b = [Z.lit('move'), fk.picked().length > 0, Z.goals('Foot') === g]; const went = Z.far('Foot'); return [a, b, [went, Z.lit('move'), fk.picked().length]]; })()")
        await run.step(pg, 1)
        out['troops first'] = await pg.evaluate("(() => { Z.home(); Z.tap('war||'); Z.tap('mwho|Archers|'); const g = Z.goals('Archers'); Z.tap('mord|move|'); const a = [Z.lit('move'), Z.goals('Archers') === g]; const went = Z.far('Archers'); return [a, [went, Z.lit('move'), fk.picked().length]]; })()")
        await run.step(pg, 1)
        out['cancel'] = await pg.evaluate("(() => { Z.home(); Z.tap('war||'); Z.tap('mord|attack|'); const a = Z.lit('attack'); Z.tap('mord|attack|'); const b = Z.lit('attack'); Z.tap('mord|attack|'); Z.tap('mord|move|'); const c = [Z.lit('attack'), Z.lit('move')]; Z.home(); Z.tap('war||'); return [a, b, c, Z.lit('move')]; })()")
        out['enemy'] = await pg.evaluate("(() => { Z.home(); const e = units.find((u) => u.side === 2 && fk.SH[u.code].class && u.hp > 0); Z.tap('war||'); Z.tap('mwho|Riders|'); Z.tap('mord|move|'); const a = Z.lit('move'), R = Z.cls('Riders'); Z.mt(e); return [a, R.filter((u) => u.focus && u.focus.side === 2).length === R.length, Z.lit('move')]; })()")
        return out, pg.errors[:2]

async def doors():
    """Help opens with its six tabs and closes by its own Close (N585: it opened blank from v114 to v118); a second fault pauses the game and leaves the bar and the pause screen on the glass (it set a tab that does not exist, and the bar went)."""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 5); await pg.evaluate(CTL); await pg.evaluate("Z.vis = (v) => [...document.querySelectorAll('[data-v]')].filter((b) => b.offsetParent !== null && b.dataset.v.startsWith(v)).length; fk.pause(true); MENU.render(true); true")
        hp = await pg.evaluate("(() => { const ok = Z.tap('help||'); MENU.render(true); const p = document.querySelector('#panel'), a = [ok, MENU.S.tab, p.innerText.trim().length > 0, Z.vis('help|tab|'), Z.vis('close|')]; Z.tap('close||'); MENU.render(true); return [a, MENU.S.tab]; })()")
        pg.meant = True
        ft = await pg.evaluate("(() => { fk.pause(false); MENU.render(true); fault(new Error('check one')); fault(new Error('check two')); MENU.render(true); const shown = (q) => getComputedStyle(document.querySelector(q)).display !== 'none'; return [fk.paused(), MENU.S.tab, shown('#base'), Z.vis('resume|') > 0]; })()")
        return hp, ft

async def ghost_next():
    """After a building the next ghost continues the pattern (Albert, Nov 27, N586): from a lone house, the first free side at the smallest gap houses may keep (1; it stepped 2); put one step on by hand, the next takes the same step, and again; where a house blocks the row, the next row starts beside the row's first house and runs the same way."""
    JS = "(() => { const c = Object.keys(fk.SH).find((x) => fk.SH[x].name === 'House'), h = fk.seatOf(0), [, n] = fk.B[c], k = n + ECON.gapOf(c, c), free = (i, j) => ECON.canPlace(c, i, j, 0, true), R5 = [...Array(5).keys()], R3 = R5.slice(2); let o = null; for (let r = 8; r < 40 && !o; r++) for (const [dx, dy] of [[r, 0], [0, r], [-r, 0], [0, -r]]) { const i = h.i + dx, j = h.j + dy; if (!o && R5.every((a) => R3.every((b) => free(i + a * k, j + (b - 2) * k)))) o = [i, j]; } const [i0, j0] = o, g = () => MENU.S.ghost, put = (i, j) => { const G = g(); G.i = i; G.j = j; G.ok = true; G.why = ''; MENU.act('build'); return g() ? [(g().i - i0) / k, (g().j - j0) / k] : null; }; MENU.act('pick', c); const out = [ECON.gapOf(c, c), put(i0, j0), put(i0 + k, j0), put(g().i, g().j)]; fk.build(c, i0 + 4 * k, j0, fk.SIDES[0].col); out.push(put(g().i, g().j), put(g().i, g().j)); return out; })()"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 40); return await pg.evaluate(JS), pg.errors[:2]

async def thumbs():
    """The copied log records what the thumbs did, for the whole match, and copies in marked parts (Albert, Nov 26, N584): a soldier tapped, the ground tapped, a type box, a tap that primes, a box by a real press; then the parts put back together are the whole log, and each part is headed and closed with its number."""
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate("[1, 2, 3].forEach((s) => WAR.treaty(0, s, 'peace'))"); await pg.evaluate(CALM); await run.step(pg, 60); await pg.evaluate(CTL)
        xy = await pg.evaluate("(() => { const F = Z.cls('Foot'); Z.mt(F[0]); const [x, y] = fk.toScreen(F[0].vx, F[0].vy); fk.tap(x + 100, y - 90); MENU.render(true); Z.tap('war||'); if (!MENU.S.war) Z.tap('war||'); fk.tap(150, 300); MENU.render(true); Z.tap('mwho|Archers|'); Z.tap('mord|move|'); const A = Z.cls('Archers'); fk.cam.x = A[0].vx; fk.cam.y = A[0].vy; MENU.render(true); return fk.toScreen(A[0].vx, A[0].vy); })()")
        hold = await pg.evaluate('D.touch.hold'); await run.step(pg, 1)
        await pg.mouse.move(xy[0] - 150, xy[1] - 150); await pg.mouse.down(); await pg.wait_for_timeout(hold + 40); await pg.mouse.move(xy[0], xy[1], steps=4); await pg.mouse.move(xy[0] + 150, xy[1] + 110, steps=4); await pg.mouse.up(); await pg.wait_for_timeout(100)
        await pg.mouse.move(60, 200); await pg.mouse.down(); await pg.wait_for_timeout(hold - 70); await pg.mouse.move(120, 260, steps=4); await pg.mouse.up(); await pg.wait_for_timeout(100)
        return await pg.evaluate("""(() => { const T = MENU.log.taps, full = MENU.logText(), J = JSON.parse(full), size = D.log.part; D.log.part = Math.ceil(full.length / 3); const Q = MENU.logParts(); D.log.part = size;
          return { map: T.filter((r) => r[1] === 'm').map((r) => r.slice(2)), buttons: T.filter((r) => r[1] === 'b').map((r) => r[2] + ':' + r[3]), box: T.filter((r) => r[1] === 'x').length, pan: T.filter((r) => r[1] === 'p').length, head: [J.taps.length === T.length, J.screen.length, typeof J.counts, D.log.orders, D.log.news, D.log.errors],
            parts: [Q.length, Q.map((q) => q.split('\\n').slice(1, -1).join('\\n')).join('') === full, Q.every((q, i) => q.startsWith('FIRST KEEP LOG') && q.includes('part ' + (i + 1) + ' of ' + Q.length + '\\n') && q.endsWith('END part ' + (i + 1) + ' of ' + Q.length))] }; })()"""), pg.errors[:2]

async def falls():
    """Fall back (off the War card since Nov 25, until Advance and Fall back are built; called straight): three enemy foot stand three tiles from the foot; the foot are picked and told Fall back: they walk away from the enemies, re-form, then go back in at the enemies they left."""
    TAP = "(v) => [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click()"
    GAP = "(() => { const F = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot' && u.hp > 0), m = (S) => [S.reduce((a, u) => a + u.bx, 0) / S.length, S.reduce((a, u) => a + u.by, 0) / S.length], [ax, ay] = m(F), L = FOES.filter((u) => u.hp > 0), [bx, by] = L.length ? m(L) : [ax, ay]; return [Math.hypot(ax - bx, ay - by) / fk.D.tile, F.filter((u) => u.fall).length, F.filter((u) => FOES.includes(u.target)).length]; })()"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 40)
        await pg.evaluate("(() => { const F = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot'), e = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Foot'), c = F[0], T = fk.D.tile; window.FOES = []; for (let n = 0; n < 3; n++) { const z = fk.spawn(e.code, 2, fk.tileAt(c.bx + (3 + n) * T, c.by), fk.rng); if (z) FOES.push(z); } })()")
        for v in ('war||', 'mwho|Foot|'): await pg.evaluate(TAP, v)
        await pg.evaluate("WAR.fallBack(fk.picked())")
        seen = []
        for _ in range(6): seen.append(await pg.evaluate(GAP)); await run.step(pg, 2)
        return seen
async def walled():
    """Nine foot are ordered at a rival house inside a closed ring of rival walls with a gate (no way in); what they strike at 20 s, and at 160 s how many wall pieces stand and whether the house was reached."""
    SET = """(() => { const h = fk.seatOf(0), N = fk.N, B = fk.B, col = fk.SIDES[2].col, [WALL] = fk.bought('Line'), [GATE] = fk.bought('Gate'), [HOUSE] = fk.bought('House'), R = 2, n = B[HOUSE][1], gn = B[GATE][1], box = n + R + R, k0 = fk.tileAt(h.bx, h.by - 300), up = (t) => { if (t) { t.done = 1; t.hp = t.hpMax = WAR.hpMax(t); } return t; };
      let at = null; for (let d = 0; d < 40 && !at; d++) for (let dx = -d; dx <= d && !at; dx++) for (const dy of [-d, d]) { const i = k0 % N + dx, j = Math.floor(k0 / N) + dy, h0 = fk.H[j * N + i]; let ok = true; for (let y = j - 1; y < j + box + 1 && ok; y++) for (let x = i - 1; x < i + box + 1 && ok; x++) ok = fk.walkable(y * N + x) && !fk.OCC[y * N + x] && fk.H[y * N + x] === h0; if (ok) { at = [i + R, j + R]; break; } }
      const [i0, j0] = at, house = up(fk.build(HOUSE, i0, j0, col)), W = [up(fk.build(GATE, i0 + Math.floor((n - gn) / 2), j0 + n + R - gn, col))];
      for (let y = j0 - R; y < j0 + n + R; y++) for (let x = i0 - R; x < i0 + n + R; x++) if (y === j0 - R || y === j0 + n + R - 1 || x === i0 - R || x === i0 + n + R - 1) { const w = up(fk.build(WALL, x, y, col)); if (w) W.push(w); }
      const men = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot').slice(0, 9), shut = !fk.findPath(men[0].k, (q) => { const x = q % N, y = (q - x) / N; return x >= i0 - 1 && x <= i0 + n && y >= j0 - 1 && y <= j0 + n; }, fk.tileAt(house.bx, house.by), D.tries.way, men[0]);
      window.WALLED = { house, W, men }; WAR.order(men, house, fk.tileAt(house.bx, house.by)); return shut; })()"""
    LOOK = "(() => { const { house, W, men } = WALLED, A = men.filter((u) => units.includes(u)); return { onWall: A.filter((u) => W.includes(u.target)).length, onHouse: A.filter((u) => u.target === house).length, stand: W.filter((w) => things.includes(w)).length, of: W.length, house: things.includes(house) ? Math.round(house.hp / house.hpMax * 100) : 0 }; })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 40); shut = await pg.evaluate(SET); await run.step(pg, 20); first = await pg.evaluate(LOOK); await run.step(pg, 140)
        return shut, first, await pg.evaluate(LOOK)

async def unqueued():
    """Back on a Town Center queue of a villager then the next age takes the villager out: the age-up starts its whole time and does not finish on the next step (Nov 21 review of econ.js, E931)."""
    SET = """(() => { const h = fk.seatOf(0), v = units.find((u) => u.side === 0 && fk.has(u, 'Gather')).code, a0 = fk.SIDES[0].age; if (!ECON.queue(h, v)) { h.q = [v]; h.qt = ECON.timeOf(0, v); } const up = ECON.ageUp(0); window.ZUQ = { h, a0 }; return [h.q.length, up]; })()"""
    LOOK = "(() => { const { h, a0 } = ZUQ; return [fk.SIDES[0].age - a0, h.q.length, Math.round(h.qt), h.q.length ? Math.round(ECON.timeOf(0, h.q[0])) : null]; })()"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 3); q = await pg.evaluate(SET); await run.step(pg, 1)
        await pg.evaluate("ECON.unqueue(ZUQ.h, 0)"); await run.step(pg, 1)
        return q, await pg.evaluate(LOOK)

async def camp_crew():
    """One soldier alone raises a camp piece 45 tiles or more from every other soldier: its crew does not grow step on step, and in ten seconds the piece rises at one soldier's hands (D279 build x campbuild, to D126's crew power), not slower and slower (Nov 21 review of econ.js, E2560)."""
    SET = """(() => { const h = fk.seatOf(0), N = fk.N, T = fk.D.tile, [code] = fk.bought('House'), A = units.filter((v) => v.side === 0 && WAR.armed(v)); let b = null;
  for (let r = 45; r < 90 && !b; r += 3) for (let a = 0; a < 24 && !b; a++) { const i = Math.round(h.i + r * Math.cos(a * Math.PI / 12)), j = Math.round(h.j + r * Math.sin(a * Math.PI / 12)); const t = i > 0 && j > 0 && ECON.site(0, code, i, j); if (!t) continue; if (A.some((v) => fk.dist(v, t) < 45 * T)) fk.unbuild(t); else b = t; }
  b.camp = { size: 'small' }; const foot = units.find((u) => u.side === 0 && fk.SH[u.code].class === 'Foot').code; let u = null;
  for (let y = b.j - 1; y <= b.j + b.n && !u; y++) for (let x = b.i - 1; x <= b.i + b.n && !u; x++) { const k = y * N + x; if (fk.walkable(k) && !fk.OCC[k] && !units.some((v) => v.k === k)) u = fk.spawn(foot, 0, k, fk.rng); }
  Object.assign(u, { job: 'raise', then: 'raise', site: b, goal: null, target: null, path: null }); window.ZCC = { b, u, d0: b.done }; return [Math.round(Math.min(...A.map((v) => fk.dist(v, b))) / T), fk.atB(u, b)]; })()"""
    LOOK = "(() => { const { b, u, d0 } = ZCC, T1 = fk.stat(b.code, 0, 'build'), hand = fk.D.camp.build * fk.stat('', 0, 'campbuild'); return [Math.round(b.crew || 0), +(b.done - d0).toFixed(4), +((hand ** fk.D.crew) * 10 / T1).toFixed(4), units.filter((v) => v.site === b && v.job === 'raise').length, units.filter((v) => v.target === b).length, u.job]; })()"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 3); s = await pg.evaluate(SET); await run.step(pg, 10)
        return s, await pg.evaluate(LOOK)

async def age_lost():
    """A second Town Center stands; the one raising the age-up is razed: the side can start the age-up again at the other (Nov 21 review of econ.js, E2561)."""
    SET = """(() => { const h = fk.seatOf(0), col = fk.SIDES[0].col; let h2 = null; for (let r = 12; r < 40 && !h2; r++) for (let a = -r; a <= r && !h2; a += 2) h2 = fk.build(h.code, h.i + a, h.j + r, col) || fk.build(h.code, h.i + a, h.j - r, col);
  h2.done = 1; h2.hp = h2.hpMax = WAR.hpMax(h2); const up = ECON.ageUp(0), at = fk.blds().find((t) => t.side === 0 && (t.q || []).some((c) => fk.D.ages.includes(c))); window.ZAL = at; return [up, !!at, fk.SIDES[0].aging > 0]; })()"""
    RAZE = "(() => { WAR.die(ZAL, units.find((u) => u.side > 0 && fk.SIDES[u.side] && WAR.armed(u)) || null, 'razed'); return [fk.SIDES[0].aging, fk.blds().filter((t) => t.side === 0 && fk.has(t, 'Seat')).length, ECON.ageUp(0), fk.SIDES[0].aging > 0]; })()"
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 3); s = await pg.evaluate(SET); await run.step(pg, 1)
        return s, await pg.evaluate(RAZE)

async def no_phantom():
    """A villager sent to a new farm finds no path to it: the farm keeps no worker who is not there, shows as idle, and the next villager sent works it (Nov 21 review of econ.js, E222)."""
    SET = """(() => { const V = units.filter((u) => u.side === 0 && fk.has(u, 'Gather')), v = V[0], w = V[1], N = fk.N, [code] = fk.bought('Field'), k0 = fk.tileAt(v.bx, v.by), i0 = k0 % N, j0 = Math.floor(k0 / N); let f = null;
  for (let r = 8; r < 30 && !f; r++) for (let d = -r; d <= r && !f; d++) f = ECON.site(0, code, i0 + d, j0 + r) || ECON.site(0, code, i0 + d, j0 - r);
  f.done = 1; f.hp = f.hpMax; Object.assign(v, { load: 0, carry: null }); const g = fk.goBy; fk.goBy = () => false; ECON.gatherAt(v, f); fk.goBy = g; window.ZNP = { f, w }; return [v.target === f, ~~f.wk, ECON.idlePost(f)]; })()"""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 3); s = await pg.evaluate(SET); await run.step(pg, 1)
        took = await pg.evaluate("(() => { Object.assign(ZNP.w, { load: 0, carry: null }); ECON.gatherAt(ZNP.w, ZNP.f); return ZNP.w.target === ZNP.f; })()"); await run.step(pg, 2)
        return s, took, await pg.evaluate("[ZNP.w.target === ZNP.f, ~~ZNP.f.wk]")

async def courage(heart):
    """Eight foot stand 30 tiles out with courage set on the War card's Mode; sixteen enemy foot fall on them: how many broke (N565: Focused takes 3x the losses, To death never runs)."""
    SET = "(heart) => { const h = fk.seatOf(0), M = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot').slice(0, 8); window.MEN = M; for (const u of units.filter((u) => u.side === 0 && ECON.soldier(u.code) && !M.includes(u))) WAR.die(u, null, 'test'); /* the eight alone: on open ground the rest of the army at home joined in and the eight won (Nov 25, the new home layout) */ WAR.order(M, null, fk.tileAt(h.bx + 300, h.by)); for (const u of M) u.heart = heart; /* v182: set after the Move, which takes To the death off (E2962) */ }"
    RAID = "(() => { const code = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Foot').code, N = fk.N, c = MEN.reduce((a, u) => [a[0] + u.bx / MEN.length, a[1] + u.by / MEN.length], [0, 0]), k0 = fk.tileAt(c[0] + 60, c[1]); window.RAID = []; for (let d = 0; d < 12 && RAID.length < 16; d++) for (let dx = -d; dx <= d && RAID.length < 16; dx++) for (const dy of [-d, d]) { const k = k0 + dx + dy * N; if (RAID.length < 16 && fk.walkable(k) && !units.some((u) => u.k === k)) RAID.push(fk.spawn(code, 2, k, fk.rng)); } WAR.treaty(0, 2, 'war'); RAID.forEach((e, i) => WAR.fight(e, MEN[i % MEN.length], true)); return RAID.length; })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 40); await pg.evaluate(SET, heart); await run.step(pg, 40); await pg.evaluate(RAID); await run.step(pg, 60)
        return await pg.evaluate("MEN.filter((u) => u.broke).length")

async def hold_fast():
    """All foot moved out, then told Hold from the War card; twenty enemy foot are set beside them: a minute on, how far any held man moved and how many broke (N565: Hold is die in place)."""
    TAP = "(v) => [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click()"
    OUT = "() => { const h = fk.seatOf(0), M = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot'); window.MEN = M; WAR.order(M, null, fk.tileAt(h.bx + 300, h.by)); }"
    RAID = "(() => { window.AT = new Map(MEN.map((u) => [u, [u.bx, u.by]])); const code = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Foot').code, N = fk.N, c = MEN.reduce((a, u) => [a[0] + u.bx / MEN.length, a[1] + u.by / MEN.length], [0, 0]), k0 = fk.tileAt(c[0] + 50, c[1]); window.RAID = []; for (let d = 0; d < 12 && RAID.length < 20; d++) for (let dx = -d; dx <= d && RAID.length < 20; dx++) for (const dy of [-d, d]) { const k = k0 + dx + dy * N; if (RAID.length < 20 && fk.walkable(k) && !units.some((u) => u.k === k)) RAID.push(fk.spawn(code, 2, k, fk.rng)); } WAR.treaty(0, 2, 'war'); return MEN.filter((u) => u.stand).length; })()"
    LOOK = "(() => { const A = MEN.filter((u) => units.includes(u) && u.hp > 0); return [+Math.max(0, ...A.map((u) => Math.hypot(u.bx - AT.get(u)[0], u.by - AT.get(u)[1]) / fk.D.tile)).toFixed(1), MEN.filter((u) => u.broke).length, A.length]; })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 40); await pg.evaluate(OUT); await run.step(pg, 60)
        for v in ('war||', 'mwho|Foot|', 'mhold||'): await pg.evaluate(TAP, v)
        await run.step(pg, 3); n = await pg.evaluate(RAID); await run.step(pg, 60)
        return n, await pg.evaluate(LOOK)

async def hold_pause():
    """Hold and Pause (Albert, Nov 25): held foot are moved and must still hold on arrival, then are sent at a foe far out of reach and Hold must still be on (v180, N674); archers are paused, six enemy foot are set seven tiles off: the archers take no target until one of them is hit."""
    FOES = "(n) => { const A = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Archers'), code = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Foot').code, N = fk.N, c = A.reduce((a, u) => [a[0] + u.bx / A.length, a[1] + u.by / A.length], [0, 0]), k0 = fk.tileAt(c[0] + n * fk.D.tile, c[1]); window.ARC = A; window.FOES = []; for (let d = 0; d < 12 && FOES.length < 6; d++) for (let dx = -d; dx <= d && FOES.length < 6; dx++) for (const dy of [-d, d]) { const k = k0 + dx + dy * N; if (FOES.length < 6 && fk.walkable(k) && !units.some((u) => u.k === k)) FOES.push(fk.spawn(code, 2, k, fk.rng)); } for (const u of A) u.mute = true; WAR.treaty(0, 2, 'war'); FOES.forEach((e, i) => WAR.fight(e, A[i % A.length], true)); }"
    SEEN = "(() => [ARC.filter((u) => u.target).length, ARC.some((u) => u.mute) && ARC.every((u) => u.mute || u.hp <= 0), FOES.filter((e) => e.hp < e.hpMax || e.hp <= 0).length])()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 40)
        a = await pg.evaluate("(() => { const h = fk.seatOf(0), M = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot'); window.MEN = M; for (const u of M) u.stand = true; WAR.order(M, null, fk.tileAt(h.bx + 300, h.by)); return MEN.every((u) => u.stand); })()")
        await run.step(pg, 60)
        b = await pg.evaluate("MEN.every((u) => u.stand && u.job === 'hold')")
        c = await pg.evaluate("(() => { const f = units.find((u) => u.side === 2 && fk.SH[u.code].class); WAR.treaty(0, 2, 'war'); WAR.order(MEN, f, null); const on = MEN.some((u) => u.stand); WAR.homeAll(MEN); WAR.treaty(0, 2, 'peace'); return on; })()")
        await pg.evaluate(FOES, 7); await run.step(pg, 1); early = (await pg.evaluate(SEEN))[:2]
        await run.step(pg, 39); late = await pg.evaluate(SEEN)
        return [a, b, c], [early, [late[0], await pg.evaluate("ARC.some((u) => u.mute)"), late[2]]]

async def modes():
    """The War card's tall row and which boxes are lit after each tap (Attack, To Death, Move, Hold, Stop, the four types picked); Specialty set on the whole army, then a move: where each class stands, [forward, right] in tiles from the spot (N565)."""
    TAP = "(v) => { [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v).click(); return [...document.querySelectorAll('#base .mt .cell')].filter((b) => b.classList.contains('lit')).map((b) => b.textContent.trim()); }"
    GO = "() => { const h = fk.seatOf(0), A = units.filter((u) => u.side === 0 && fk.SH[u.code].class); window.ARMY = A; window.GOAL = fk.tileAt(h.bx, h.by - 300); WAR.order(A, null, GOAL); }"
    LOOK = "(() => { const [gx, gy] = fk.tileMid(GOAL), f = [ARMY[0].fx, ARMY[0].fy], by = {}; for (const u of ARMY) { const dx = (u.bx - gx) / fk.D.tile, dy = (u.by - gy) / fk.D.tile; (by[fk.SH[u.code].class] ||= []).push([dx * f[0] + dy * f[1], -dx * f[1] + dy * f[0]]); } const m = (L, i) => L.reduce((a, p) => a + p[i], 0) / L.length; return Object.fromEntries(Object.entries(by).map(([c, L]) => [c, [+m(L, 0).toFixed(1), +m(L, 1).toFixed(1)]])); })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 40)
        for v in ('war||', 'mwho|Foot|', 'mwho|Archers|', 'mwho|Riders|', 'mwho|Engines|'): await pg.evaluate(TAP, v)
        a = await pg.evaluate(TAP, 'mord|attack|'); b = await pg.evaluate(TAP, 'mmode|heart|death|'); c = b; d = await pg.evaluate(TAP, 'mhold||')  # Hold keeps the pick (N672): the switches are read as they stand
        await pg.evaluate(TAP, 'mfree||')  # only Release takes hold off (v180, N674), and Stop stands in the pad again
        e = await pg.evaluate(TAP, 'mpause||')
        await pg.evaluate(TAP, 'mpause||')
        await pg.evaluate("MENU.act('mmode', 'form', 'specialty')")  # formations have no button until the formation page is placed (Nov 26): the switch is called straight
        await pg.evaluate(GO); await run.step(pg, 90)
        return [a, b, c, d, e], await pg.evaluate(LOOK)

async def big_move():
    """Fifty more soldiers made, then all 74 moved 85 tiles at once: the order must count as arrived within two minutes (N566: his orders at T27 and U25 never did)."""
    GROW = "(n) => { const h = fk.seatOf(0), N = fk.N, codes = [...new Set(units.filter((u) => u.side === 0 && fk.SH[u.code].class).map((u) => u.code))], k0 = fk.tileAt(h.bx + 150, h.by + 150); let m = 0; for (let d = 0; d < 30 && m < n; d++) for (let dx = -d; dx <= d && m < n; dx++) for (const dy of [-d, d]) { const k = k0 + dx + dy * N; if (m < n && fk.walkable(k) && !units.some((u) => u.k === k)) { fk.spawn(codes[m % codes.length], 0, k, fk.rng); m++; } } return m; }"
    GO = "() => { const h = fk.seatOf(0), A = units.filter((u) => u.side === 0 && fk.SH[u.code].class); window.ARMY = A; window.ZO = WAR.order(A, null, fk.tileAt(h.bx + 60, h.by - 60)); return A.length; }"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 20); await pg.evaluate(GROW, 50); await run.step(pg, 5); n = await pg.evaluate(GO); await run.step(pg, 120)
        return n, await pg.evaluate("[!!ZO.arrived, ARMY.filter((u) => u.hp > 0 && u.job === 'march').length]")

async def steward():
    """A Store's Steward tab (N569): its six tiles; set to Idle & new, six idle villagers are sent to work; set to All workers with a wood-heavy mix, workers move to wood."""
    TAP = "(v) => { const b = [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v); if (!b) return null; b.click(); return [...document.querySelectorAll('#base .mt .cell')].map((b) => b.textContent.trim()); }"
    STORE = "(() => { const h = fk.seatOf(0), N = fk.N, k0 = fk.tileAt(h.bx, h.by); let t = null; for (let r = 7; r < 30 && !t; r++) for (let dd = -r; dd <= r && !t; dd++) for (const [i, j] of [[k0 % N + dd, Math.floor(k0 / N) - r], [k0 % N + dd, Math.floor(k0 / N) + r]]) if (!t && ECON.canPlace('BI4', i, j)) { t = fk.build('BI4', i, j, fk.SIDES[0].col); t.done = 1; t.hp = t.hpMax = fk.stat('BI4', 0, 'hp'); } if (fk.paused()) fk.pause(false); MENU.S.tab = null; MENU.S.subject = t; MENU.render(true); return !!t; })()"
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 10); await pg.evaluate(STORE); await pg.evaluate(TAP, 'ctab|Steward|'); t = await pg.evaluate(TAP, 'stew||')
        await pg.evaluate("units.filter((u) => u.side === 0 && fk.has(u, 'Gather')).forEach((u) => { u.job = 'idle'; u.target = null; u.path = null; u.then = null; })"); await run.step(pg, 8)
        idle = await pg.evaluate("ECON.stewNow(0).n.idle"); await pg.evaluate(TAP, 'stew||'); await pg.evaluate("ECON.stewOf(0).mix = { food: 1, wood: 5, gold: 0, stone: 0, iron: 0 }"); await run.step(pg, 20)
        return t, idle, await pg.evaluate("ECON.stewNow(0).n")

async def batch_ab():
    """Nov 24 builds: Wide takes half from an arrow, Line all of it; a computer short of a yield takes a hand from the yield it has most of; the people cell reads people over room; the villager card has Build and its tiles say how many work each job."""
    async with run.game(SEED, test=True) as pg:
        await run.step(pg, 5)
        a = await pg.evaluate("""(() => { const A = fk.units().filter((u) => u.side === 0 && ECON.soldier(u.code)), arch = A.find((u) => WAR.ranged(u)), foot = A.find((u) => !WAR.ranged(u)); foot.form = 'line'; const line = WAR.damage(arch, foot); foot.form = 'wide'; const vk = WAR.shapeOf(foot) === D.forms.wide, wide = WAR.damage(arch, foot); foot.form = 'line';
          const s = 2, V = ECON.villagersOf(s), S = FK.SIDES[s]; for (const v of V) { const f = ECON.bestFind(v, 'iron') || ECON.bestFind(v, 'gold'); if (f) ECON.gatherAt(v, f); v.load = 0; } Object.assign(S.store, { food: 5000, wood: 0, stone: 5000, gold: 400, iron: 9000 }); const was = V.filter((v) => ECON.jobOf(v) === 'iron').length;
          return { line, wide, vk, was }; })()""")
        await run.step(pg, 90)
        b = await pg.evaluate("""(() => { const V = ECON.villagersOf(2), J = {}; for (const v of V) { const j = ECON.jobOf(v) || v.job; J[j] = (J[j] || 0) + 1; } const cell = [...document.querySelectorAll('.strip .cell')].map((c) => c.textContent.trim()).find((t) => /^[0-9]+[/][0-9]+$/.test(t)) || null;
          FK.select(fk.units().find((u) => u.side === 0 && fk.has(u, 'Gather'))); MENU.render(true); const card = [...document.querySelectorAll('#base [data-v]')].map((x) => x.dataset.v), tile = [...document.querySelectorAll('#base .cell')].map((c) => c.textContent.trim()).find((t) => /Food/.test(t)) || '';
          return { jobs: J, cell, build: card.includes('mtab|Build|'), tile }; })()""")
        return a, b

async def fish_and_walls():
    """Nov 24: villagers sent to fish with no Dock lay one and fish; a wall piece may stand on a bank and in wading water, not in deep water."""
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        w = await pg.evaluate("""(() => { const N = FK.N, H = FK.H, h = FK.seatOf(0), i0 = h.i, j0 = h.j; let bank = null, shallow = null, deep = null;
          for (let r = 1; r < 80 && !(bank && shallow && deep); r++) for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) { const i = i0 + dx, j = j0 + dy, k = j * N + i; if (FK.OCC[k] || FK.FOR[k]) continue; if (!bank && H[k] > 0 && H[k] < D.land) bank = [i, j]; if (!shallow && H[k] <= 0 && H[k] > -D.wade / 2) shallow = [i, j]; if (!deep && H[k] < -D.wade) deep = [i, j]; }
          const V = ECON.villagersOf(0).slice(0, 2), W = FK.waters(); let kw = null, bd = Infinity; for (let q = 0; q < W.length; q++) if (W[q] > 0) { const [x, y] = FK.tileMid(q), d = Math.hypot(x - h.bx, y - h.by); if (d < bd) { bd = d; kw = q; } } window.FV = V; window.F0 = FK.SIDES[0].store.food; const sent = ECON.shoreFish(V, kw);
          return [[bank, shallow, deep].map((p) => !!p && ECON.canPlace('BW1', p[0], p[1], 0)), sent]; })()""")
        await run.step(pg, 90)
        f = await pg.evaluate("[FV.filter((u) => u.target && u.target.cast === true && (u.job === 'gather' || u.then === 'gather' || u.job === 'carry' || u.then === 'carry')).length, fk.blds().filter((b) => b.side === 0 && b.code === 'BCT2').length]")
        return w, f

async def dead_research():
    """Nov 25: the research that did nothing: Chimney's warmth, Law code and Magistrates, Local guides and Midwives each move a share the game reads; with Midwives two villagers at the head of a line train together."""
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        a = await pg.evaluate("""(() => { const st = (k, c = '') => FK.stat(c, 0, k), was = [st('warm'), st('push'), st('guides'), st('twin', 'UV')]; for (const c of ['O47', 'O163', 'O164', 'O260', 'O42']) { FK.SIDES[0].techs.add(c); FK.learn(0, c); } FK.SIDES[0].store.food = 9999; for (const u of ECON.villagersOf(0).slice(4)) WAR.die(u, null, 'test'); const tc = fk.seatOf(0); tc.q = []; ECON.queue(tc, 'UV'); ECON.queue(tc, 'UV'); window.ZTC = tc; window.ZN0 = ECON.villagersOf(0).length; return [was, [st('warm'), st('push'), st('guides'), st('twin', 'UV')], tc.qt]; })()""")
        await run.step(pg, a[2] + 2)
        return a, await pg.evaluate("ECON.villagersOf(0).length - ZN0")

async def net_errors():
    """The safety net (Albert, Nov 28, N587). One error thrown twice from the same line is one kind, counted twice: the mail says so with the match going on, and the copied log carries its count and its line. Then two failed saves: no storage, and a part that will not pack; each says why."""
    BOOM = "const boom = () => { const o = undefined; return o.heal; }, WS = fromBook('words').start, mail = () => { MENU.S.tab = 'Mail'; MENU.render(true); const t = document.querySelector('#panel').innerText; MENU.S.tab = null; MENU.render(true); return t; };"
    async with run.game(SEED) as pg:
        pg.meant = True; await run.step(pg, 5)
        a = await pg.evaluate("(() => { " + BOOM + " fk.pause(false); for (const n of [0, 1]) try { boom(); } catch (e) { fault(e); } const F = fk.faults(), L = JSON.parse(MENU.logText()).errors, m = mail(); return [F.length, F[0].n, fk.paused(), m.includes(WS.broke.split('{line}')[1].trim()), L.length, L[0][3], /:\\d+:\\d+/.test(L[0][1]), L[0][2].length > 0]; })()")
    out = []
    for how in ("const db = DB.db; DB.db = null; await save(true); await new Promise((r) => setTimeout(r, 60)); DB.db = db; const why = WS.noStore;", "fk.on('save', () => { const o = null; return o.part; }); await save(true); await new Promise((r) => setTimeout(r, 60)); const why = \"reading 'part'\";"):
        async with run.game(SEED) as pg:
            pg.meant = True; await run.step(pg, 5)
            out.append(await pg.evaluate("(async () => { " + BOOM + " fk.pause(false); " + how + " const m = mail(), [head, tail] = WS.saveFail.split('{why}'); return [m.includes(head) && m.includes(why) && m.includes(tail.trim()), fk.faults().length, fk.faults()[0].line.includes(why)]; })()"))
    return a, out

async def net_step():
    """A tick answer that fails every step (N587): sim never throws, the answer after it runs every step, villagers gather, and on the game's own clock the picture is drawn while the error repeats."""
    async with run.game(SEED) as pg:
        pg.meant = True; await run.step(pg, 5)
        a = await pg.evaluate("(() => { window.ZA = 0; window.ZD = 0; fk.on('tick', () => { const o = null; o.x = 1; }); fk.on('tick', () => { ZA++; }); fk.on('draw', () => { ZD++; }); const f0 = SIDES[0].store.food + SIDES[0].store.wood, DT = 1 / D.step.hz, n = 60 * D.step.hz; let thrown = 0; for (let k = 0; k < n; k++) { try { sim(DT); } catch (e) { thrown++; } } return [thrown, ZA === n, SIDES[0].store.food + SIDES[0].store.wood > f0, fk.faults().length, fk.faults()[0].n === n]; })()")
        await run.release(pg); await pg.wait_for_timeout(1500)
        return a, await pg.evaluate("ZD")

async def net_one():
    """One failing soldier, villager, building queue or healer cannot stop the rest (N587). On the test field: a foot soldier is set on a thing no book knows, so his every blow fails; a villager and a farm's queue are made to fail at every turn; a medic the healing table does not know stands by a wounded man. A minute on: the nine other foot have killed their enemy, the other villagers have carried in, the Town Center's own queue has run, and each of the four failures is kept with its count."""
    JS = """(() => { const T = fk.D.tile, F = units.filter((u) => u.side === 0 && fk.SH[u.code].class === 'Foot' && u.hp > 0), e = units.find((u) => u.side === 2 && fk.SH[u.code].class === 'Foot'), c = F[0], boom = (o, k, w) => Object.defineProperty(o, k, { get() { throw new Error(w); }, set() {}, configurable: true });
      const foe = fk.spawn(e.code, 2, fk.tileAt(c.bx + 3 * T, c.by), fk.rng), bad = F[0], ok = F.slice(1); WAR.order(ok, foe);
      const ghost = { kind: 'unit', code: 'NOPE', side: 2, hp: 9, hpMax: 9, bx: bad.bx + T, by: bad.by, k: bad.k, vx: bad.vx, vy: bad.vy }; Object.assign(bad, { job: 'fight', target: ghost, focus: ghost, path: null, cd: 0 });
      const V = ECON.villagersOf(0), sick = V[0]; Object.assign(sick, { job: 'idle', path: null, target: null }); boom(sick, 'load', 'a villager no rule fits');
      const tc = fk.seatOf(0), other = fk.blds().find((b) => b.done >= 1 && b !== tc), first = fk.blds().indexOf(other) < fk.blds().indexOf(tc); other.q = ['UV']; boom(other, 'qt', 'a queue no rule fits'); tc.q = ['UV']; tc.qt = 1000; const got0 = V.slice(1).reduce((a, u) => a + (u.got || 0), 0);
      fk.spawn('US2', 0, fk.tileAt(c.bx, c.by + 3 * T), fk.rng); ok[0].hp -= 1; delete D.heal.US2;
      const DT = 1 / D.step.hz; let thrown = 0; for (let n = 0; n < 60 * D.step.hz; n++) { try { sim(DT); } catch (x) { thrown++; } }
      return [thrown, !!foe.gone || !(foe.hp > 0), V.slice(1).reduce((a, u) => a + (u.got || 0), 0) > got0, first && tc.qt < 1000, fk.faults().length, fk.faults().every((f) => f.n > 1), fk.faults().map((f) => f.line.split(' · ')[0])]; })()"""
    async with run.game(SEED, test=True) as pg:
        pg.meant = True; await run.step(pg, 40); await pg.evaluate("fk.pause(false)")
        return await pg.evaluate(JS)

async def net_pause():
    """Time in the pause menu is not a slow frame (N587): the game runs on its own clock, is paused a second and a half, then runs again; the slowest frame the log keeps is shorter than the pause."""
    async with run.game(SEED) as pg:
        await run.step(pg, 5); await run.release(pg); await pg.wait_for_timeout(1000)
        await pg.evaluate("fk.pause(true)"); await pg.wait_for_timeout(1500); await pg.evaluate("fk.pause(false)"); await pg.wait_for_timeout(1000)
        return await pg.evaluate("Math.max(0, ...Object.values(MENU.log.slow))"), list(pg.errors)



async def ring_rules():
    """The rings as he ruled them on Nov 28 (N588), read off what one frame strokes on the test field. A deer and a rival elephant are put by his foot, a scout beside them; one of his riders is picked.
    feet: the ring size of his foot, rider, engine, the elephant, the scout and the deer, in the book's px. drawn: is the deer's ring grey and dashed and never whole; the elephant's its side's colour and whole; his foot's and his engine's blue or yellow at the thin width; the picked rider's picture laid once, made of a white band outside a blue ring; nothing drawn in the old green.
    war: rings the menu draws round his picked foot with War open. sent, tapped: the arcs round a rival soldier two of his foot are sent at, and round another tapped and waiting. bld: the arcs round a rival building he is sent at."""
    SPY = """window.ZSPY = () => { const P = CanvasRenderingContext2D.prototype, o = { ellipse: P.ellipse, stroke: P.stroke, drawImage: P.drawImage, beginPath: P.beginPath }, R = { rings: [], imgs: [] }; let last = null;
      P.beginPath = function () { last = null; return o.beginPath.call(this); }; P.ellipse = function (...a) { last = a; return o.ellipse.apply(this, a); };
      P.stroke = function (...a) { if (last) R.rings.push({ col: String(this.strokeStyle).toLowerCase(), w: this.lineWidth, rx: last[2], ry: last[3], from: last[5], to: last[6], dash: this.getLineDash().length }); return o.stroke.apply(this, a); };
      P.drawImage = function (...a) { for (const [k, c] of RINGC) if (c === a[0]) R.imgs.push(k); return o.drawImage.apply(this, a); };
      try { draw(); } finally { Object.assign(P, o); } return R; }"""
    FEET = """(() => { const T = D.tile, me = units.filter((u) => u.side === 0 && u.hp > 0), by = (c) => me.find((u) => fk.SH[u.code].class === c), foot = by('Foot'), rider = by('Riders'), eng = by('Engines'), w0 = units.find((u) => !(u.side >= 0)), N = fk.N;
      const free = (dx, dy) => { const k0 = fk.tileAt(foot.bx + dx * T, foot.by + dy * T); for (let r = 0; r < 5; r++) for (let j = -r; j <= r; j++) for (let i = -r; i <= r; i++) { const k = k0 + i + j * N; if (fk.walkable(k) && !fk.OCC[k]) return k; } return k0; };
      fk.fog(false); const deer = fk.spawn('MW3', w0 ? w0.side : -1, free(4, 4), fk.rng), el = fk.spawn('UM12', 2, free(-4, 4), fk.rng), scout = fk.spawn('US4', 0, free(4, -4), fk.rng); fk.select([rider]); fk.cam.x = foot.vx; fk.cam.y = foot.vy;
      window.ZR = { foot, rider, eng, deer, el, scout }; const px = (u) => Math.round((fk.footR(u) / (fk.cam.z * FIG())) * 100) / 100; return [foot, rider, eng, el, scout, deer].map(px); })()"""
    DRAWN = """(() => { const R = ZSPY(), F = C.foot, G = D.dress, H = G.halo, z = fk.cam.z * FIG(), near = (a, b) => Math.abs(a - b) < 0.01, has = (f) => R.rings.some(f), mine = [F.idle, F.work];
      return [has((r) => r.col === F.wild && r.dash === 2 && near(r.rx, G.ring.person * z)), !has((r) => r.col === F.wild && r.dash !== 2), has((r) => r.col === SIDES[2].col && r.dash === 0 && near(r.w, G.foot) && near(r.rx, G.ring.elephant * z)),
        has((r) => mine.includes(r.col) && near(r.w, G.foot) && near(r.rx, G.ring.person * z)), has((r) => mine.includes(r.col) && near(r.w, G.foot) && near(r.rx, G.ring.engine * z)), R.imgs.join(),
        has((r) => r.col === F.pick && near(r.w, H.line) && near(r.rx, (G.ring.horse + H.out) * z)), has((r) => r.col === F.work && near(r.w, G.pick) && near(r.rx, G.ring.horse * z)), !has((r) => r.col === '#21e05a'), [F.pick, F.work, F.wild, F.sent].join()]; })()"""
    MENU_ = """([how]) => { const RT = fk.SPRITE.reticle, F = units.filter((u) => u.side === 0 && u.hp > 0 && fk.SH[u.code].class === 'Foot'), E = units.filter((u) => u.side === 2 && u.hp > 0 && fk.SH[u.code].class === 'Foot'), near = (a, b) => Math.abs(a - b) < 0.01;
      for (const u of F) u.focus = null; MENU.S.aim = null; MENU.S.war = false; fk.select(F);
      if (how === 'war') MENU.S.war = true; let t = E[0];
      if (how === 'sent') { F[0].focus = F[1].focus = t; } if (how === 'tapped') { MENU.S.aim = { k: fk.tileAt(t.bx, t.by), t }; }
      if (how === 'bld') { t = fk.blds().find((b) => b.side === 2 && b.done >= 1); if (!t) return ['no rival building']; F[0].focus = t; fk.cam.x = t.vx; fk.cam.y = t.vy; }
      const R = ZSPY().rings.filter((r) => near(r.w, RT.line) && [C.foot.sent, C.gold, C.green, C.red].includes(r.col)), rx = how === 'bld' ? t.n * D.tile * D.place.half * fk.cam.z : fk.footR(t, RT.out), flat = how === 'bld' ? RT.flat : D.draw.half;
      MENU.S.war = false; return [R.length, [...new Set(R.map((r) => r.col))].join(), R.length > 0 && R.every((r, i) => { const A = (RT.arcs || [])[i]; return !!A && near(r.rx, rx) && near(r.ry, rx * flat) && near(r.from, A[0]) && near(r.to, A[1]) && r.to - r.from < Math.PI; })]; }"""
    async with run.game(SEED, test=True) as pg:
        await pg.evaluate('fk.pause(false)'); await run.step(pg, 5); await pg.evaluate(SPY)
        feet = await pg.evaluate(FEET); await run.step(pg, 0.1); drawn = await pg.evaluate(DRAWN)
        out = {'feet': feet, 'drawn': drawn}
        for how in ('war', 'sent', 'tapped', 'bld'): out[how] = await pg.evaluate(MENU_, [how])
        out['cols'] = await pg.evaluate("[C.foot.sent, C.gold]"); out['errors'] = pg.errors[:2]
        return out


async def siege_bank():
    """His engines on his own map (Albert, Nov 28, N589; seed 1792591865): two trebuchets, a ballista and a catapult stand at U31, below a bank that rises 27% for five tiles, where an engine walks a tile in 14 s.
    wiped: an order given while they walk, with a jam already counted against each, leaves no jam memory. Then one Move to T29, over the bank: how many tiles each is from the place 170 s on, how many stand there, whether the order counts as arrived, and the slowest pace any of them walked at on the way (m/s), to show the bank was climbed."""
    SET = """(() => { const N = fk.N, col = (L) => { let n = 0; for (const c of L) n = n * 26 + c.charCodeAt(0) - 64; return n - 1; }; window.ZSQ = (s) => { const m = /^([A-Z]+)(\\d+)$/.exec(s); return fk.tileAt(fk.B0 + (col(m[1]) + 0.5) * D.coord, fk.B0 + (+m[2] - 0.5) * D.coord); };
      fk.fog(false); for (const u of units.slice()) if (u.kind === 'unit' && (u.side !== 0 || fk.has(u, 'Fight'))) fk.vanish(u);
      const k0 = ZSQ('U31'), free = []; for (let r = 0; r < 9 && free.length < 4; r++) for (let dy = -r; dy <= r && free.length < 4; dy++) for (let dx = -r; dx <= r && free.length < 4; dx++) { if (Math.max(Math.abs(dx), Math.abs(dy)) !== r || (dx + dy) % 2) continue; const k = k0 + dx + dy * N; if (fk.walkable(k) && !fk.OCC[k]) free.push(k); }
      window.ZS = ['UM16', 'UM16', 'UM15', 'UM5'].map((c, n) => fk.spawn(c, 0, free[n], fk.rng)); return ZS.filter(Boolean).length; })()"""
    WIPE = """(() => { WAR.order(ZS, null, ZSQ('S31')); const DT = 1 / D.step.hz; for (let n = 0; n < 3 * D.step.hz; n++) sim(DT); const walking = ZS.every((u) => u.job === 'march'); for (const u of ZS) Object.assign(u, { jams: 1, best: 1, jam: 5 });
      const O = WAR.order(ZS, null, ZSQ('T29')); window.ZK = O.k; window.ZO = O; window.ZV = Infinity; return [walking, ZS.every((u) => !u.jams && !u.jam && u.best == null)]; })()"""
    WALK = """(() => { const DT = 1 / D.step.hz; for (let n = 0; n < 10 * D.step.hz; n++) { sim(DT); for (const u of ZS) if (u.mps > 0) ZV = Math.min(ZV, u.mps); } })()"""
    END = """(() => { const [gx, gy] = fk.tileMid(ZK), d = ZS.map((u) => Math.round(Math.hypot(u.bx - gx, u.by - gy) / D.tile)).sort((a, b) => a - b); return [d, ZS.filter((u) => u.job === 'hold').length, !!ZO.arrived, Math.round(ZV * 100) / 100]; })()"""
    async with run.game(1792591865) as pg:
        await pg.evaluate('fk.pause(false)'); await run.step(pg, 2); n = await pg.evaluate(SET); await run.step(pg, 1); wiped = await pg.evaluate(WIPE)
        for _ in range(17): await pg.evaluate(WALK)
        return n, wiped, await pg.evaluate(END), pg.errors[:2]

async def rules_bugs():
    """The rules bugs of v125 (Nov 29, on his "Go on 125"), on his own map: the wind, a drop site going up, Alliances off, the villager button with no Town Center, Hold pressed on a march, a held archer beside a deer, a native raid's go-home time, and when a side falls."""
    out = {}
    async with run.game(1792591865, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 20); await pg.evaluate(CTL)
        out['wind'] = await pg.evaluate("""(() => { const u = units.find((u) => u.side === 0 && fk.has(u, 'Gather')), w0 = K.wind; u.ux = 1; const p = []; for (const w of [0, 12, -12]) { K.wind = w; p.push(+fk.pace(u, fk.footing(u, u.k + 1)).toFixed(4)); } K.wind = w0; return p; })()""")
        out['drop'] = await pg.evaluate("""(() => { const u = units.find((u) => u.side === 0 && fk.has(u, 'Gather')), h = fk.seatOf(0), a = fk.dropFor(u, 'wood'); h.done = 0.5; const b = fk.dropFor(u, 'wood'), j = MENU.VERBS.jsel.whyNot('people'); h.done = 1; return [a === h, b !== h, j]; })()""")
        out['allies'] = await pg.evaluate("""(() => { const o = 0, q = 2, S = fk.SIDES[o].store, was = WAR.stance(o, q), keep = { ...S }, k0 = K.allies; WAR.treaty(o, q, 'peace'); for (const y in S) S[y] = 1e5; K.allies = true; const on = ECON.relWhy(o, q, 'ally'); K.allies = false; const off = ECON.relWhy(o, q, 'ally'), went = ECON.setRel(o, q, 'ally'), paid = S.gold !== 1e5; K.allies = k0; Object.assign(S, keep); WAR.treaty(o, q, was); return [on, off, went, paid]; })()""")
        said = []
        for case in ('march', 'still'):
            said.append(await pg.evaluate("""((c) => { Z.tap('war||'); Z.tap('mwho|Foot|'); const F = Z.cls('Foot'); if (c === 'march') { const s = fk.seatOf(0), far = fk.tileAt(s.bx + 14 * D.tile, s.by + 4 * D.tile); for (const u of F) WAR.march(u, far); } Z.tap('mhold||'); const t = MENU.mail.map((m) => m.text).filter((t) => /hold/.test(t)); return [F.every((u) => u.job === 'hold'), t[0] || '']; })""" + f"('{case}')"))
            await pg.evaluate("Z.tap('mwho|Foot|'); Z.tap('mhold||'); Z.tap('war||'); 0"); await run.step(pg, 1)
        out['hold'] = said
        out['deer'] = await pg.evaluate("""(() => { fk.fog(false); const s = fk.seatOf(0), T = D.tile, k = fk.tileAt(s.bx + 10 * T, s.by + 10 * T); window.ZA = []; for (let i = 0; i < 4; i++) ZA.push(fk.spawn('UM2', 0, k, fk.rng)); for (const u of ZA) Object.assign(u, { path: null, goal: u.k, job: 'hold', target: null, focus: null, ord: null, stand: true }); window.ZD = fk.spawn('MW3', -1, fk.tileAt(s.bx + 14 * T, s.by + 10 * T), fk.rng); return ZD.hp; })()""")
        out['raid'] = await pg.evaluate("""(() => { const s = fk.seatOf(0); window.ZR = units.filter((u) => u.side < 0 && u.find && fk.stat(u.code, u.side, 'atk') > 0).slice(0, 3); for (const u of ZR) Object.assign(u, { camp: u.home, home: { bx: s.bx, by: s.by }, aggro: null, horde: true, backT: K.t + D.raids.secs }); return ZR.length; })()""")
        await run.step(pg, 10)
        out['raid'] = [out['raid'], await pg.evaluate("ZR.every((u) => u.backT != null && u.horde)")]
        await run.step(pg, 60)
        out['deer'] = [out['deer'], await pg.evaluate("ZD.hp")]
        out['raid'].append(await pg.evaluate("ZR.every((u) => !u.horde && u.home === u.camp)"))
        P = 2
        out['fall'] = [await pg.evaluate(f"""(() => {{ for (const t of fk.rest().filter((t) => t.side === {P} && t.kind === 'bld' && t.code.startsWith('BTC'))) fk.unbuild(t); for (const u of units.filter((u) => u.side === {P} && fk.has(u, 'Gather'))) fk.vanish(u); fk.spawn('UM1', {P}, fk.seatOf(0).k, fk.rng); return 0; }})()""")]
        await run.step(pg, 10); out['fall'].append(await pg.evaluate(f"ECON.fell({P})"))
        await pg.evaluate(f"""(() => {{ for (const u of units.filter((u) => u.side === {P})) fk.vanish(u); const h = fk.rest().find((t) => t.side === {P} && t.kind === 'bld'); let m = null; for (let d = 3; !m && d < 12; d++) for (const [a, b] of [[d, 0], [-d, 0], [0, d], [0, -d]]) if (!m) m = ECON.site({P}, 'BM1', h.i + a, h.j + b); if (m) m.done = 1; return !!m; }})()""")
        await run.step(pg, 10); out['fall'].append(await pg.evaluate(f"ECON.fell({P})"))
        await pg.evaluate(f"(() => {{ for (const t of fk.rest().filter((t) => t.side === {P} && t.kind === 'bld' && fk.trains(t.code, {P}).length)) fk.unbuild(t); return 0; }})()")
        await run.step(pg, 10); out['fall'] += [await pg.evaluate(f"ECON.fell({P})"), await pg.evaluate(f"fk.rest().filter((t) => t.side === {P} && t.kind === 'bld').length")]
        return out, pg.errors[:2]

async def two_cards():
    """The two cards of v126 (Albert, Nov 28, N591): a Barracks card at the start with its units and its research on one side, a hairline before the research and no Learn tab; a Stable card in the Bronze age, its last tile opening the research; then on the War card, Form's steps, the pad with Hold off and on, Move first for men never moved, two Advances and a Fall back after a Move."""
    out = {}
    async with run.game(1792591865, test=True) as pg:
        await pg.evaluate(CALM); await run.step(pg, 20); await pg.evaluate(CTL)
        J = pg.evaluate
        CARD = """((c, age) => { const S = MENU.S; let b = fk.rest().find((t) => t.side === 0 && t.code === c && t.done >= 1); if (!b) { const h = fk.seatOf(0); for (let d = 6; !b && d < 30; d++) for (const [x, y] of [[d, 0], [-d, 0], [0, d], [0, -d]]) if (!b) b = ECON.site(0, c, h.i + x, h.j + y); } b.done = 1; const a0 = fk.SIDES[0].age; fk.SIDES[0].age = age; Object.assign(S, { subject: b, cof: null, tab: null, war: false, ghost: null }); fk.select(null); MENU.render(true);
          const tabs = [...document.querySelectorAll('.row2 .gw button')].map((x) => x.textContent.trim()), cells = [...document.querySelectorAll('.mt .cell')].map((x) => [(x.dataset.v || '').split('|')[0], x.classList.contains('hl')]); fk.SIDES[0].age = a0; S.subject = null; return { tabs, cells }; })"""
        out['bar'] = await J(CARD + "('BM1', 0)"); out['stable'] = await J(CARD + "('BM3', 3)")
        out['war'] = await J("""(() => { Z.tap('war||'); Z.tap('mwho|Foot|'); const F = Z.cls('Foot'); window.ZF = F; const forms = []; for (let i = 0; i < 4; i++) { Z.tap('mform||'); forms.push(F[0].form); } const pad = () => [...document.querySelectorAll('.mt.W .quad .cell')].map((b) => b.dataset.v.split('|').slice(0, 2).join('|')); MENU.render(true); const off = pad(); Z.tap('mhold||'); Z.tap('mwho|Foot|'); MENU.render(true); const on = pad(); const why = MENU.VERBS.mstep.whyNot(); Z.tap('mhold||'); return { forms, off, on, why }; })()""")
        await J("(() => { Z.tap('mform||'); while (ZF[0].form !== 'line') Z.tap('mform||'); const c = ZF.reduce((a, u) => [a[0] + u.bx / ZF.length, a[1] + u.by / ZF.length], [0, 0]); WAR.order(ZF, null, fk.tileAt(c[0] + 8 * D.tile, c[1] + 6 * D.tile)); return 0; })()")
        await run.step(pg, 40)
        out['steps'] = await J("""(() => { Z.tap('mhold||'); Z.tap('mwho|Foot|'); const f = ZF[0].fwd, G = () => { const g = ZF.map((u) => fk.tileMid(u.goal)); return [g.reduce((a, p) => a + p[0] / g.length, 0), g.reduce((a, p) => a + p[1] / g.length, 0)]; }, along = (a, b) => ((b[0] - a[0]) * f[0] + (b[1] - a[1]) * f[1]) / D.tile, g0 = G(); Z.tap('mstep|advance|'); Z.tap('mstep|advance|'); const g2 = G(); Z.tap('mstep|fall|'); const g3 = G(); return [Math.round(along(g0, g2) * 10) / 10, Math.round(along(g2, g3) * 10) / 10, ZF.every((u) => u.stand), ZF.every((u) => Math.abs(u.fx * f[0] + u.fy * f[1]) > 0.9 || u.fx == null)]; })()""")
        return out, pg.errors[:2]

async def computers_win():
    """v127 (Albert, Nov 28): difficulty is thinking speed only, Easy keeps its safe start; a rival with no Town Center or under half the army counts as losing, and a computer refuses it peace; a wave whose mark falls moves on to the rival's next building."""
    async with run.game(1792591865, test=True) as pg:
        await run.step(pg, 20)
        out = await pg.evaluate("""(() => { const df = D.ai.diff.map((d) => Object.keys(d).sort().join() + ':' + d.react + ':' + d.safe); const a = WAR.armyOf(2).length, b = WAR.armyOf(3).length;
          for (const u of WAR.armyOf(3)) fk.vanish(u); const lose = ECON.losing(2, 3); for (let i = 0; i < 6; i++) fk.spawn('UM1', 2, fk.seatOf(2).k, fk.rng); return { df, a, b, lose, back: ECON.losing(3, 2) }; })()""")
        return out, pg.errors[:2]

async def slow_start():
    """v128 (Nov 29, "Build"): on his map (seed 1792591865, Normal, no bell, his side idle) Red, a wall builder, laid 85 wall pieces by minute 15 while its age waited on stone, and was in its second age with about 20 villagers. v133 (Dec 1, the ramp, N598): the same match, sampled each minute: every computer's villagers and soldiers, and Red's walls and towers while its ramp runs."""
    async with run.game(1792591865, setup=('Normal',)) as pg:
        await pg.evaluate("fk.pause(false); ECON.setBell(Infinity); 0"); rows = []
        for _ in range(15):
            await run.step(pg, 60)
            rows.append(await pg.evaluate("(() => { return { t: ECON.time(), age: fk.SIDES[1].age, aging: Math.round(fk.SIDES[1].aging || 0), stone: Math.round(fk.SIDES[1].store.stone), walls: fk.rest().filter((t) => t.side === 1 && ECON.wallish(t)).length, towers: fk.blds().filter((b) => b.side === 1 && b.code === D.ai.tower).length, v: [1, 2, 3].map((p) => ECON.villagersOf(p).length), s: [1, 2, 3].map((p) => fk.units().filter((u) => u.side === p && ECON.soldier(u.code)).length), ramp: D.ai.ramp }; })()"))
        return rows, pg.errors[:2]

async def ramp_rules():
    """v133 (Dec 1, N598): the ramp's three small rules, tried on their own: when it runs, how many soldiers are owed, and when a computer trains one."""
    async with run.game(7, test=True) as pg:
        await run.step(pg, 2)
        return await pg.evaluate("""(() => { const R = D.ai.ramp, mid = (R.turn - R.from) / R.per, E = 9;
          return { R, owed: [0, R.from, R.from + R.per, R.turn, R.to].map(AI.owed), want: [0, 0, 1, mid, mid + (R.to - R.turn) * R.late],
            runs: [AI.ramping(R.to - 1, 0), AI.ramping(R.to, 0), AI.ramping(R.to - 1, R.until - 1), AI.ramping(R.to - 1, R.until), AI.ramping(0, R.until)],
            levy: { none: AI.levy(true, false, true, 0, R.from, E), owedWhileSaving: AI.levy(true, false, true, 0, R.from + R.per, E), met: AI.levy(true, false, false, 1, R.from + R.per, E), attacked: AI.levy(true, true, true, 99, 0, E), after: AI.levy(false, false, false, 0, E, E), afterSaving: AI.levy(false, false, true, 0, E, E), afterFew: AI.levy(false, false, false, 0, E - 1, E) } }; })()"""), pg.errors[:2]

async def food_rules():
    """v132 (Nov 30, N596, N597): the farms a side may have by age, and grazing: a rider or an elephant standing still outside winter eats a foot soldier's share; walking, or in winter, its own."""
    async with run.game(7, test=True) as pg:
        await run.step(pg, 2)
        return await pg.evaluate("""(() => { const h = fk.seatOf(0), [rider] = fk.kinds('Riders'), [foot] = fk.kinds('Foot'), [farm] = fk.bought('Soil'), el = Object.keys(fk.SH).find((c) => fk.SH[c].upkeep === 'D211.elephant'), mk = (c) => fk.spawn(c, 0, h.k, fk.rng), U = [mk(rider), mk(foot), mk(el)], per = () => U.map((u) => +((ECON.eats(u) * D.day) / D.upkeep).toFixed(3)), t0 = fk.K.t, last = D.seasons.farm.length - 1;
          while (fk.season() === last) fk.K.t += D.season; const still = per(); for (const u of U) u.path = [h.k]; const walk = per(); for (const u of U) u.path = null; while (fk.season() !== last) fk.K.t += D.season; const winter = per(); fk.K.t = t0;
          return { still, walk, winter, shares: [D.shares.mounted, D.shares.foot, D.shares.elephant], caps: Object.values(fk.stat(farm, 0, 'limit')), book: D.caps[farm] }; })()"""), pg.errors[:2]

ARMY134 = """(() => { fk.pause(false); ECON.setBell(Infinity); for (const p of D.players.slice(1)) { AI.per(p).bold = D.ai.turn.never; AI.per(p).waveMin = Infinity; } const h = fk.seatOf(0), T = D.tile, TH = () => (window.YROT ? ((fromBook('angles').turn - 15) * Math.PI) / 180 : 0), TX = (dx, dy) => dx * Math.cos(TH()) - dy * Math.sin(TH()), TY = (dx, dy) => dx * Math.sin(TH()) + dy * Math.cos(TH());
  window.Y = { at: (dx, dy) => fk.tileAt(h.bx + TX(dx, dy) * T, h.by + TY(dx, dy) * T), mk: (c, side, dx, dy, n) => Array.from({ length: n }, (_, i) => fk.spawn(c, side, Y.at(dx + (i % 5) * 0.7, dy + Math.floor(i / 5) * 0.7), fk.rng)), live: (U) => U.filter((u) => !u.gone && u.hp > 0),
    ground: (dx, dy) => { const k = Y.at(dx, dy), [bx, by] = fk.tileMid(k), [vx, vy] = fk.toView(bx, by, fk.H[k]); fk.cam.x = vx; fk.cam.y = vy; MENU.render(true); fk.tap(...fk.toScreen(vx, vy)); MENU.render(true); return [bx, by]; },
    far: (U, g) => +(U.reduce((s, u) => s + Math.hypot(u.bx - g[0], u.by - g[1]), 0) / U.length / T).toFixed(1), come: (F, U) => { const L = Y.live(U); for (const f of Y.live(F)) if (L.length && !(f.target && L.includes(f.target))) { WAR.fight(f, L.reduce((a, b) => (fk.dist(a, f) < fk.dist(b, f) ? a : b)), true); f.path = null; } },
    said: (re) => MENU.mail.map((m) => m.text).find((t) => re.test(t)) || '', tile: (v) => { MENU.render(true); const b = [...document.querySelectorAll('[data-v]')].find((x) => x.offsetParent !== null && x.dataset.v.startsWith(v)); return b ? [b.classList.contains('dim'), b.classList.contains('lit')] : null; },
    put: (code) => { const N = fk.N, k0 = fk.tileAt(h.bx, h.by), i0 = k0 % N, j0 = Math.floor(k0 / N); for (let r = 5; r < 30; r++) for (let d = -r; d <= r; d++) for (const [i, j] of [[i0 + d, j0 - r], [i0 + d, j0 + r], [i0 - r, j0 + d], [i0 + r, j0 + d]]) if (ECON.canPlace(code, i, j)) { const t = ECON.site(0, code, i, j); t.done = 1; return t; } return null; } }; return 1; })()"""

async def army_fixes():
    """v134 (Albert, Dec 2, N599), on the map of his 306-minute match (seed 412062127, Normal, the open ground north of his town), by the War card's own buttons with heavy cavalry (his knights' kind): To the death on a march, off again with nobody picked, and with nobody ever ordered; ten held against ten swordsmen who keep coming for 45 s; six broken (their nerve set to nothing while they fight, so the game itself breaks them) sent at a foe, then To the death, then sent again; a quarry, a farm and a tree farm as they are laid."""
    out = {}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("window.YROT = 1"); await J(ARMY134); await run.step(pg, 2); await J(CTL)
        out['never'] = await J("(() => { window.MY = Y.mk('UM3', 0, 6, -12, 10); Z.tap('war||'); return Y.tile('mmode|heart'); })()")
        await J("(() => { Z.tap('mwho|Riders|'); window.GOAL = Y.ground(6, -30); return 0; })()"); await run.step(pg, 3)
        out['on'] = await J("(() => { const d0 = Y.far(MY, GOAL); Z.tap('mwho|Riders|'); Z.tap('mmode|heart|death|'); return [MY.filter((u) => u.heart === 'death').length, Y.said(/fight to the death/), fk.picked().length, d0]; })()")
        await run.step(pg, 20); out['far'] = await J("Y.far(MY, GOAL)")
        out['off'] = await J("(() => { Z.tap('mwho|Riders|'); const p = fk.picked().length, lit = Y.tile('mmode|heart'); Z.tap('mmode|heart|death|'); return [p, lit, MY.filter((u) => u.heart === 'death').length, Y.said(/To the death is off/)]; })()")
        out['plots'] = await J("(() => { SIDES[0].age = D.caps[fk.bought('Field').find((c) => D.plot.endless.includes(c))].findIndex((n) => n > 0); const q = Y.put(fk.bought('Field').find((c) => D.plot.endless.includes(c))), f = Y.put(fk.bought('Soil')[0]); return [q.max ?? null, q.amount ?? null, ECON.replantWhy(0, q) === ECON.replantWhy(0, fk.seatOf(0)), f.max > 0 && f.amount === f.max]; })()")
        e1 = pg.errors[:2]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("window.YROT = 1"); await J(ARMY134); await run.step(pg, 2); await J(CTL)
        held = await J("(() => { window.MY = Y.mk('UM3', 0, 6, -12, 10); window.FOE = Y.mk(fk.kinds('Foot')[0], 3, 6, -26, 10); Z.tap('war||'); Z.tap('mwho|Riders|'); const p = fk.picked().length; Z.tap('mhold||'); return [p, fk.picked().length, MY.filter((u) => u.stand).length]; })()")
        for _ in range(45): await run.step(pg, 1); await J("Y.come(FOE, MY)")
        out['held'] = held + await J("(() => { const hp = (U) => Math.round(100 * U.reduce((s, u) => s + Math.max(0, u.hp), 0) / U.reduce((s, u) => s + u.hpMax, 0)); return [Y.live(MY).length, hp(FOE)]; })()")
        e2 = pg.errors[:2]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("window.YROT = 1"); await J(ARMY134); await run.step(pg, 2); await J(CTL)
        await J("(() => { window.MY = Y.mk('UM3', 0, 6, -12, 6); window.FOE = Y.mk(fk.kinds('Foot')[0], 3, 6, -19, 12); Z.tap('war||'); Z.tap('mwho|Riders|'); Z.mt(FOE[0]); return 0; })()"); await run.step(pg, 1)
        await J("(() => { for (const u of MY) u.mor = 0; return 0; })()"); await run.step(pg, 1)
        out['broken'] = await J("(() => { const b = Y.live(MY).filter(WAR.broken).length; Z.tap('mwho|Riders|'); const p = fk.picked().length; Z.mt(Y.live(FOE)[0]); return [Y.live(MY).length, b, p, fk.picked().length, Y.live(MY).filter((u) => u.target).length, Y.said(/have broken/)]; })()")
        out['rally'] = await J("(() => { Z.tap('mmode|heart|death|'); const b = Y.live(MY).filter(WAR.broken).length; Z.mt(Y.live(FOE)[0]); return [b, fk.picked().length, Y.live(MY).filter((u) => u.target).length]; })()")
        await run.step(pg, 3); out['stay'] = await J("Y.live(MY).filter(WAR.broken).length")
        return out, e1 + e2 + pg.errors[:2]

async def fx_tiles():
    """v134 (Albert, Dec 1 and Dec 2, N599): the research tile's third line on the Town Center's card and on a Mill's Learn page, before and after a farm is laid; each line's words, whether it is the red no-such-thing-yet line, and whether it is wider than its tile."""
    READ = "(() => [...document.querySelectorAll('#ui .cell')].filter((c) => c.querySelector('.fx')).map((c) => { const f = c.querySelector('.fx'); return [f.textContent, f.classList.contains('no'), f.getBoundingClientRect().width <= c.getBoundingClientRect().width && c.scrollHeight <= c.clientHeight + 1]; }))()"
    async with run.game(7, test=True) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2)
        tc = await J("(() => { MENU.S.subject = fk.seatOf(0); MENU.render(true); return 0; })()") or await J(READ)
        await J("(() => { const [farm] = fk.bought('Soil'), mill = Object.keys(fromBook('screen').fromCard).find((c) => fromBook('screen').fromCard[c].includes(farm)); window.FARM = farm; MENU.S.subject = Y.put(mill); MENU.render(true); const L = [...document.querySelectorAll('#ui [data-v]')].find((x) => x.offsetParent !== null && x.dataset.v.startsWith('ctab|Learn')); if (L) L.click(); MENU.render(true); return 0; })()")
        bare = await J(READ); await J("(() => { Y.put(FARM); MENU.render(true); return 0; })()")
        return {'tc': tc, 'bare': bare, 'farm': await J(READ)}, pg.errors[:2]

V135 = """(() => { window.Q5 = { still: (F) => { for (const f of F) Object.assign(f, { home: { bx: f.bx, by: f.by }, path: null, job: 'hold', goal: f.k }); }, mute: (F) => { for (const f of F) f.mute = true; }, on: (U, F) => F.map((f) => U.filter((u) => u.target === f && u.hp > 0).length), live: (U) => U.filter((u) => u.hp > 0 && !u.gone), far: (a, b) => +(fk.dist(a, b) / D.tile).toFixed(1),
  walk: (f, dx, dy) => { const k = Y.at(dx, dy), [bx, by] = fk.tileMid(k); f.home = { bx, by }; WAR.march(f, k); }, pos: (U) => U.map((u) => [Math.round(u.bx), Math.round(u.by)].join()).join(' '), rel: (U) => { const c = WAR.centreOf(U); return U.map((u) => [(u.bx - c.bx) / D.tile, (u.by - c.by) / D.tile]); },
  look: (dx, dy) => { const k = Y.at(dx, dy), [bx, by] = fk.tileMid(k), [vx, vy] = fk.toView(bx, by, fk.H[k]); fk.cam.x = vx; fk.cam.y = vy; MENU.render(true); }, box: (U) => { const P = U.map((u) => fk.toScreen(u.vx, u.vy)); return [Math.min(...P.map((p) => p[0])), Math.min(...P.map((p) => p[1])), Math.max(...P.map((p) => p[0])), Math.max(...P.map((p) => p[1]))]; },
  card: () => { MENU.render(true); const txt = (q) => [...document.querySelectorAll(q)].filter((b) => b.offsetParent !== null).map((b) => b.textContent.trim().replace(/\\s+/g, ' ') + (b.querySelector('.has') ? '*' : '') + (b.classList.contains('dim') ? '~' : '') + (b.classList.contains('lit') || b.classList.contains('on') ? '!' : '')); return { six: txt('#base .mctl .six > *'), tiles: txt('#base .mt.W .cell'), tabs: txt('.jb.tabs .fl') }; },
  block: (c, side, dx, dy, n) => { const U = [], k0 = Y.at(dx, dy), N = fk.N; for (let r = 0; r < 14 && U.length < n; r++) for (let x = -r; x <= r && U.length < n; x++) for (const y of (r ? [-r, r] : [0])) { const k = k0 + x + y * N; if (U.length < n && fk.walkable(k) && !units.some((u) => u.k === k)) { const u = fk.spawn(c, side, k, fk.rng); if (u) U.push(u); } } return U; },
  drawn: (f) => { const P = CanvasRenderingContext2D.prototype, keep = {}, n = { ellipse: 0, fill: 0, dash: 0, arc: 0 }; for (const [k, m] of [['ellipse', 'ellipse'], ['fill', 'fill'], ['dash', 'setLineDash'], ['arc', 'arc']]) { keep[m] = P[m]; P[m] = function (...a) { if (k !== 'dash' || a[0].length) n[k]++; return keep[m].apply(this, a); }; } try { f(); } finally { for (const m in keep) P[m] = keep[m]; } return n; } };
  [1, 3].forEach((s) => WAR.treaty(0, s, 'peace')); return 1; })()"""
async def drag(pg, b, pad=28):
    """A real box: press, hold past the box hold, drag from one corner of b = [x0, y0, x1, y1] to the other (pad px wider), let go."""
    hold = await pg.evaluate('D.touch.hold'); x0, y0, x1, y1 = b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad
    await pg.mouse.move(x0, y0); await pg.mouse.down(); await pg.wait_for_timeout(hold + 60); await pg.mouse.move(x0 + 10, y0 + 10, steps=2); await pg.mouse.move(x1, y1, steps=4); await pg.mouse.up(); await pg.wait_for_timeout(120)
async def fronts():
    """v135 (Albert, Dec 2, N600), the group itself, on the open ground north of his town on the map of his 306-minute match: a tap against a box; how twelve swordsmen share five; who joins, who is dropped and which part a split follows (everything made passive, so only the walking decides); the types dropped; stand and chase; a group put beside its own Town Center."""
    out = {}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("window.YROT = 1"); await J(ARMY134); await run.step(pg, 2); await J(V135)
        await J("(() => { Q5.MY = Y.mk('UM6', 0, 6, -12, 12); Q5.FA = Y.mk('UM6', 2, 6, -24, 5); Q5.FB = Y.mk('UM6', 2, 18, -24, 5); Q5.still([...Q5.FA, ...Q5.FB]); Q5.mute(Q5.FB); return 1; })()"); await run.step(pg, 1)
        out['tap'] = await J("(() => { const O = WAR.order(Q5.MY.slice(0, 2), Q5.FA[0], Q5.FA[0].k); return [O.band === null, Q5.MY.slice(0, 2).filter((u) => u.target === Q5.FA[0] && u.focus === Q5.FA[0]).length, O.label]; })()")
        out['box'] = await J("(() => { Q5.grp = WAR.group(Q5.FA.slice(0, 3)); const n = Q5.grp.foes.length, other = Q5.grp.foes.some((v) => Q5.FB.includes(v)); Q5.ord = WAR.order(Q5.MY, Q5.grp, Q5.FA[0].k); return [n, other, Q5.ord.label, Q5.ord.band.G === Q5.grp, Q5.grp.how, [...Q5.grp.no].sort().join()]; })()")
        most, others, spread = 0, 0, 0
        for _ in range(24):   # v160: looked at every second, where it was every other. Twelve men at three to a man fill four of the five, so all five have a man on them only in the moments the men change over; on v159 that fell on second 4 and 9, on the rounded coast (other dice) on second 9 alone, which a look every other second missed
            await run.step(pg, 1); on, onb, live, band = await J("[Q5.FA.map((f) => Q5.MY.filter((u) => u.target === f && u.hp > 0 && u.hitBy !== f).length), Q5.on(Q5.MY, Q5.FB), Q5.live(Q5.FA).filter((v) => !WAR.broken(v)).length, !!Q5.ord.band]")
            if band: others = max(others, max(onb))
            if band and live >= 4: most = max(most, max(on)); spread = max(spread, sum(1 for n in on if n))
        out['share'] = [most, spread, others, await J("[!!Q5.ord.band, Q5.live(Q5.FA).filter((v) => !WAR.broken(v)).length]")]
        out['errors'] = pg.errors[:2]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("window.YROT = 1"); await J(ARMY134); await run.step(pg, 2); await J(V135)
        await J("(() => { Q5.MY = Y.mk('UM6', 0, 6, -17, 2); Q5.mute(Q5.MY); for (const u of Q5.MY) u.stand = true; Q5.FA = Y.mk('UM6', 2, 6, -24, 5); Q5.FB = Y.mk('UM6', 2, 20, -24, 5); Q5.still([...Q5.FA, ...Q5.FB]); Q5.mute([...Q5.FA, ...Q5.FB]); return 1; })()"); await run.step(pg, 1)
        out['made'] = await J("(() => { Q5.grp = WAR.group(Q5.FA); return [Q5.grp.foes.length, +Q5.grp.link.toFixed(1), D.front.join, D.front.leave]; })()")
        async def until(test, most=30):
            for i in range(most):
                await run.step(pg, 1)
                if await J("(() => { WAR.tend(Q5.grp); return " + test + "; })()"): return await J("(() => { const S = Q5.grp.foes.filter((v) => v !== Q5.w && Q5.FA.concat(Q5.FB).includes(v)); return [Q5.grp.foes.length, +Math.min(...S.map((v) => Q5.far(v, Q5.w))).toFixed(1)]; })()")
            return None
        await J("Q5.w = Q5.FB[0]; Q5.walk(Q5.w, 7, -25)"); out['join'] = await until("Q5.grp.foes.includes(Q5.w)")
        await J("Q5.w = Q5.FA[4]; Q5.walk(Q5.w, 22, -24)"); out['leave'] = await until("!Q5.grp.foes.includes(Q5.w)")
        await J("Q5.w = Q5.FA[0]; Q5.walk(Q5.FA[0], -8, -24); Q5.walk(Q5.FA[1], -8, -25)"); out['split'] = [await until("!Q5.grp.foes.includes(Q5.FA[0])"), await J("[Q5.grp.foes.includes(Q5.FA[1]), Q5.grp.foes.includes(Q5.FA[2]), Q5.grp.foes.includes(Q5.FA[3]), Q5.grp.foes.includes(Q5.FB[0])]")]
        out['chase'] = await J("(() => { Q5.g2 = WAR.group(Q5.FB.slice(1)); Q5.g2.how = D.front.how[2]; Q5.walk(Q5.FB[4], 34, -24); return Q5.g2.foes.length; })()")
        await run.step(pg, 14); out['chase'] = [out['chase'], await J("(() => { WAR.tend(Q5.g2); return [Q5.g2.foes.includes(Q5.FB[4]), Q5.far(Q5.FB[4], Q5.FB[1]) > Q5.g2.link]; })()")]
        out['types'] = await J("(() => { const A = Y.mk('UM2', 2, 6, -30, 3), s = fk.seatOf(2), b = fk.blds().find((t) => t.side === 2 && t !== s) || s, mixed = WAR.group([...Q5.FB.slice(1, 3), ...A]), withB = WAR.group([Q5.FB[1], b]), onlyB = WAR.group([b]), all = WAR.aimed(mixed).length; mixed.no.add('Foot'); const left = WAR.aimed(mixed).map(WAR.typeOf); for (const a of A) WAR.die(a, null, 'test'); return [all, left.join(), [...withB.no].sort().join(), [...onlyB.no].length, WAR.typeOf(b), WAR.typeOf(Q5.FB[1])]; })()")
        out['errors'] += pg.errors[:2]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("window.YROT = 1"); await J(ARMY134); await run.step(pg, 2); await J(V135)
        await J("(() => { Q5.MY = Y.mk('UM2', 0, 6, -12, 6); Q5.mute(Q5.MY); Q5.FA = Y.mk('UM6', 2, 6, -24, 5); Q5.still(Q5.FA); Q5.mute(Q5.FA); return 1; })()"); await run.step(pg, 1)
        out['stand'] = await J("(() => { Q5.grp = WAR.group(Q5.FA); Q5.grp.how = D.front.how[0]; Q5.p0 = Q5.MY.map((u) => [u.bx, u.by]); Q5.ord = WAR.order(Q5.MY, Q5.grp, Q5.FA[0].k); return [Q5.ord.label, Q5.MY.filter((u) => u.job === 'hold').length]; })()")
        await run.step(pg, 5); out['stand'] += await J("[Math.max(...Q5.MY.map((u, i) => Math.hypot(u.bx - Q5.p0[i][0], u.by - Q5.p0[i][1]) / D.tile)), Q5.MY.filter((u) => u.target).length, !!Q5.ord.band]")
        await J("Q5.FA[0].mute = false; Q5.walk(Q5.FA[0], 6, -15)"); shot = 0
        for _ in range(8): await run.step(pg, 1); shot = max(shot, await J("Q5.MY.filter((u) => u.target === Q5.FA[0]).length"))
        out['stand'] += [shot, await J("Math.max(...Q5.MY.filter((u) => u.hp > 0).map((u) => Math.hypot(u.bx - Q5.p0[Q5.MY.indexOf(u)][0], u.by - Q5.p0[Q5.MY.indexOf(u)][1]) / D.tile))")]
        out['town'] = await J("(() => { const F = Y.mk('UM6', 2, 6, -36, 6); Q5.still(F); Q5.mute(F); Q5.FT = F; Q5.M2 = Y.mk('UM6', 0, 10, -12, 6); Q5.g3 = WAR.group(F); Q5.o3 = WAR.order(Q5.M2, Q5.g3, F[0].k); return [Q5.g3.town, !!Q5.o3.band]; })()")
        await run.step(pg, 3); await J("(() => { const s2 = fk.seatOf(2), [bx, by] = fk.tileMid(WAR.besideK(s2)); for (const v of Q5.FT) { Object.assign(v, { bx, by, path: null, job: 'idle', target: null, focus: null }); fk.place(v); } return 1; })()"); await run.step(pg, 3)
        out['town'] += await J("[Q5.FT.filter((v) => v.hp > 0).length, Q5.o3.band === null, Q5.M2.filter((u) => Q5.FT.includes(u.target)).length]")
        out['errors'] += pg.errors[:2]
    return out
async def them_card():
    """v135 (N600), by real drags and the card's own buttons, six of his swordsmen and five of theirs seven tiles apart (both made passive so nothing is decided by fighting): a box over theirs with nobody picked, then a box over his and Attack; the Them card's tiles; a pick first and then the box; one box over both; a tap on one man; an empty box."""
    out = {}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        await J("(() => { Q5.MY = Y.mk('UM6', 0, 6, -17, 6); Q5.mute(Q5.MY); Q5.FA = Y.mk('UM6', 2, 6, -24, 5); Q5.still(Q5.FA); Q5.mute(Q5.FA); Q5.look(7, -20); return 1; })()"); await run.step(pg, 1)
        arc0 = await J("(() => { draw(); return Q5.drawn(draw).ellipse; })()")
        await drag(pg, await J("Q5.box(Q5.FA)")); out['aim'] = await J("[!!MENU.S.aim && !!MENU.S.aim.G, MENU.S.grp && MENU.S.grp.foes.length, MENU.S.them, MENU.S.war, fk.picked().length, MENU.log.taps.at(-1).slice(1, 2).concat(MENU.log.taps.at(-1).slice(4)), Q5.card(), Q5.drawn(draw).ellipse - " + str(arc0) + "]")
        await drag(pg, await J("Q5.box(Q5.MY)")); out['pick'] = await J("[fk.picked().length, !!MENU.S.aim && !!MENU.S.aim.G, MENU.S.them, Q5.card().six[1], Q5.card().tabs.join()]")
        out['go'] = await J("(() => { Z.tap('mord|attack|'); return [Q5.MY.filter((u) => u.ord && u.ord.band).length, Q5.MY[0].ord && Q5.MY[0].ord.label, fk.picked().length, MENU.S.aim, WAR.groups().length, MENU.log.orders.at(-1).slice(1)]; })()"); await run.step(pg, 2)
        out['card'] = await J("(() => { Z.tap('mside||'); const c = Q5.card(), how = []; for (let i = 0; i < 3; i++) { Z.tap('thow||'); how.push(MENU.S.grp.how); } Z.tap('twho|Foot|'); return [MENU.S.them, c, how, [...MENU.S.grp.no].sort().join(), Q5.card().six[1]]; })()"); await run.step(pg, 2)
        out['wait'] = await J("[Q5.MY.filter((u) => u.ord && u.ord.band).length, Q5.MY.filter((u) => u.target).length, Q5.MY.filter((u) => u.path).length]")
        await J("Z.tap('twho|Foot|')"); await run.step(pg, 2); out['wait'] += await J("[Q5.MY.filter((u) => u.target).length]")
        out['clear'] = await J("(() => { Z.tap('tclear||'); return [MENU.S.grp, MENU.S.them, Q5.MY.filter((u) => u.ord && u.ord.band).length, [...new Set(Q5.MY.map((u) => u.job))].join(), Q5.card().tabs.join()]; })()")
        await J("(() => { Z.home(); Q5.mute(Q5.MY); Q5.look(7, -20); return 1; })()"); await drag(pg, await J("Q5.box(Q5.MY)")); await drag(pg, await J("Q5.box(Q5.FA)"))
        out['first'] = await J("[Q5.MY.filter((u) => u.ord && u.ord.band).length, fk.picked().length, MENU.S.grp && MENU.S.grp.foes.length, MENU.log.taps.slice(-2).map((r) => r[4]).join()]")
        await J("(() => { Z.tap('mside||'); Z.tap('tclear||'); Z.home(); Q5.mute(Q5.MY); Q5.look(7, -20); return 1; })()"); await drag(pg, await J("Q5.box([...Q5.MY, ...Q5.FA])"))
        out['both'] = await J("[fk.picked().length, !!MENU.S.aim && !!MENU.S.aim.G, MENU.S.them, Q5.MY.filter((u) => u.ord && u.ord.band).length, MENU.log.taps.at(-1).slice(4)]")
        out['one'] = await J("(() => { Z.mt(Q5.FA[2]); const T = [...new Set(Q5.MY.map((u) => u.target))]; return [T.length, Q5.FA.includes(T[0]), Q5.MY[0].ord.band, fk.picked().length]; })()")
        await J("(() => { Z.home(); Q5.look(7, -20); return 1; })()"); await drag(pg, [40, 200, 90, 240], 0); out['none'] = await J("MENU.log.taps.at(-1).slice(4)")
        out['errors'] = pg.errors[:2]
    return out
async def forming():
    """v135 (N600; his four pictures): sixty-five archers in a knot told Hold and Wide, how long until the last stops and how they stand; then twelve swordsmen and eighteen archers moved fourteen tiles, held and stepped forward once."""
    out = {}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("window.YROT = 1"); await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        await J("(() => { for (const k of ['command', 'formations']) { SIDES[0].techs.add(fk.TK[k]); fk.learn(0, fk.TK[k]); } Q5.MY = Q5.block('UM2', 0, 6, -17, 65); Z.tap('war||'); Z.tap('mwho|Archers|'); return 1; })()"); await run.step(pg, 2)
        await J("(() => { Z.tap('mhold||'); Z.tap('mwho|Archers|'); for (let i = 0; i < 4 && Q5.MY[0].form !== 'wide'; i++) Z.tap('mform||'); Q5.t0 = fk.K.t; return 1; })()")
        took = None
        for i in range(60):
            await run.step(pg, 1)
            if not await J("Q5.MY.filter((u) => u.job === 'march' || u.path).length"): took = i + 1; break
        out['knot'] = [took] + await J("(() => { const f = [Q5.MY[0].fx, Q5.MY[0].fy], dep = Q5.MY.map((u) => ((u.bx - Q5.MY[0].bx) * f[0] + (u.by - Q5.MY[0].by) * f[1]) / D.tile).sort((p, q) => p - q), rows = dep.filter((d, i) => !i || d - dep[i - 1] > 0.6).length, off = dep.filter((d, i) => i && d - dep[i - 1] > 0.1 && d - dep[i - 1] <= 0.6).length; return [Q5.MY[0].form, rows, off, Q5.MY.filter((u) => Q5.MY.some((v) => v !== u && fk.dist(u, v) < 0.4 * D.tile)).length, Q5.MY.filter((u) => u.stand).length]; })()")
        out['errors'] = pg.errors[:2]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("window.YROT = 1"); await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        async def settle(most=90):
            for i in range(most):
                await run.step(pg, 1)
                if not await J("Q5.MY.filter((u) => u.job === 'march' || u.path).length"): return i + 1
            return None
        await J("(() => { Q5.MY = [...Y.mk('UM6', 0, 4, -14, 12), ...Y.mk('UM2', 0, 8, -14, 18)]; Q5.look(6, -20); Z.tap('war||'); Z.tap('mwho|Foot|'); Z.tap('mwho|Archers|'); return 1; })()"); await run.step(pg, 1)
        await J("Y.ground(6, -28)"); t1 = await settle(); a = await J("Q5.rel(Q5.MY)")
        out['move'] = [t1] + await J("(() => { const u = Q5.MY[0], c = WAR.centreOf(Q5.MY), front = (S) => S.reduce((n, v) => n + (v.bx - c.bx) * u.fx + (v.by - c.by) * u.fy, 0) / S.length / D.tile; return [+(u.fx * u.fwd[0] + u.fy * u.fwd[1]).toFixed(3), +u.fy.toFixed(2), front(Q5.MY.slice(0, 12)) > front(Q5.MY.slice(12)), Q5.MY.filter((v) => Math.hypot(v.bx - c.bx, v.by - c.by) > 8 * D.tile).length]; })()")
        await J("(() => { Z.tap('mwho|Foot|'); Z.tap('mwho|Archers|'); Z.tap('mhold||'); Z.tap('mstep|advance|'); return 1; })()"); t2 = await settle(); b = await J("Q5.rel(Q5.MY)")
        d = [math.hypot(p[0] - q[0], p[1] - q[1]) for p, q in zip(a, b)]
        out['step'] = [t2, sum(1 for x in d if x <= 0.5), round(max(d), 1)]
        out['errors'] += pg.errors[:2]
    return out
async def rivals_way():
    """v135 (N600), a rival's wave on his map against a building inside a closed wall on open ground: no route reaches it, so the wave goes for the wall and breaks in."""
    out = {'errors': []}
    SITE = "(() => { const N = fk.N, k0 = Y.at(6, -22), i0 = k0 % N, j0 = Math.floor(k0 / N); let at = null; for (let r = 0; r < 6 && !at; r++) for (let d = -r; d <= r && !at; d++) for (const [i, j] of [[i0 + d, j0 - r], [i0 + d, j0 + r]]) if (!at && ECON.canPlace('BI2', i, j)) { at = ECON.site(0, 'BI2', i, j); at.done = 1; } Q5.at = at; Q5.go = Q5.block('UM6', 2, 6 + XX, -22 - 36, NN); return 1; })()"
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(V135); await J(SITE.replace('XX', '4').replace('NN', '30'))
        out['wall'] = await J("(() => { const N = fk.N, at = Q5.at, R = 4, lead = Q5.go[0], mk = fk.tileAt(at.bx, at.by); let walls = 0, left = 0; for (let d = -R; d < at.n + R; d++) for (const [i, j] of [[at.i + d, at.j - R], [at.i + d, at.j + at.n - 1 + R], [at.i - R, at.j + d], [at.i + at.n - 1 + R, at.j + d]]) { if (fk.blds().some((t) => t.code === 'BW1' && t.i === i && t.j === j)) continue; const t = fk.walkable(j * N + i) && ECON.site(0, 'BW1', i, j); if (t) { t.done = 1; walls++; } else left++; } const P = AI.per(2); Object.assign(P, { bold: 0.3, waveMin: 5, strike: 'near' }); const way = WAR.wayTo(lead.k, mk, lead), odds = WAR.odds(Q5.go, 0), same = AI.struck(2, 0) === at; AI.decideWar(2, P); const w = WAR.waves[2]; return [walls, left, way, +odds.toFixed(2), same, w && fk.SH[w.at.code].name, Object.keys(AI.mind[2].cool || {}).length]; })()")
        fell = None
        for i in range(12):
            await run.step(pg, 5)
            if not await J("Q5.at.hp > 0 && !Q5.at.gone"): fell = (i + 1) * 5; break
        out['wall'] += [fell]
        out['errors'] += pg.errors[:2]
    return out
async def signs():
    """v135 (N600), what is drawn in place of text: the rings of a soldier on Hold, told To the death and broken (counted as the canvas draws them, against the same six soldiers with none of it); the reach line of eight picked archers and of one; the mail and the log when his Town Center and a camp far from it are struck, and how many arrowheads stand at the map's edge."""
    out = {}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        out['twice'] = await J("(() => { Q5.GU = Y.mk('UM3', 0, 10, -16, 4); Q5.mute(Q5.GU); D.touch.again = AGAIN; Z.tap('war||'); Z.tap('mwho|Riders|'); Z.tap('mmode|heart|death|'); const a = Q5.GU.filter(WAR.toDeath).length; Z.tap('mmode|heart|death|'); return [AGAIN, a, Q5.GU.filter(WAR.toDeath).length]; })()"); await pg.wait_for_timeout(1100)
        out['twice'] += await J("(() => { Z.tap('mmode|heart|death|'); const off = Q5.GU.filter(WAR.toDeath).length; D.touch.again = 0; Z.home(); for (const u of Q5.GU) WAR.die(u, null, 'test'); return [off]; })()")
        out['rings'] = await J("(() => { Q5.MY = Y.mk('UM6', 0, 4, -16, 6); Q5.mute(Q5.MY); Q5.look(5, -16); draw(); draw(); const a = Q5.drawn(draw); Q5.MY[0].stand = Q5.MY[1].stand = true; Q5.MY[2].heart = 'death'; Q5.MY[3].stand = true; Q5.MY[3].heart = 'death'; const b = Q5.drawn(draw); Object.assign(Q5.MY[4], { job: 'rout', routAt: fk.K.t, path: null }); const c = Q5.drawn(draw); for (const u of Q5.MY) Object.assign(u, { stand: false, heart: 'normal', job: 'hold', routAt: null }); return [b.ellipse - a.ellipse, b.fill - a.fill, c.dash - b.dash, c.fill - b.fill]; })()")
        out['reach'] = await J("(() => { Q5.AR = Y.mk('UM2', 0, 6, -17, 8); Q5.mute(Q5.AR); Q5.look(6, -17); Z.tap('war||'); Z.tap('mwho|Archers|'); draw(); const R = MENU.S.reach, r = R ? R.H.map((p) => Math.hypot(p[0] - Q5.AR[0].bx, p[1] - Q5.AR[0].by) / D.tile) : [], rng = WAR.stat(Q5.AR[0]).rng; fk.select([Q5.AR[0]]); MENU.render(true); draw(); const one = MENU.S.reach; Z.home(); return [fk.SPRITE.reach.least, R ? R.H.length : 0, +Math.min(...r).toFixed(1), +Math.max(...r).toFixed(1), rng, one]; })()")
        await J("(() => { const s = fk.seatOf(0), N = fk.N, k0 = Y.at(0, -60), i0 = k0 % N, j0 = Math.floor(k0 / N); let at = null; for (let r = 0; r < 20 && !at; r++) for (let d = -r; d <= r && !at; d++) for (const [i, j] of [[i0 + d, j0 - r], [i0 + d, j0 + r]]) if (!at && ECON.canPlace('BI2', i, j)) { at = ECON.site(0, 'BI2', i, j); Object.assign(at, { done: 1, hp: 1e5, hpMax: 1e5 }); } Q5.camp = at; Q5.m0 = MENU.mail.length; Q5.n0 = MENU.log.news.length; for (const f of Y.mk('UM6', 2, 3, 3, 4)) { WAR.fight(f, s, true); f.path = null; } for (const f of Q5.block('UM6', 2, 2, -63, 3)) { WAR.fight(f, at, true); f.path = null; } Q5.look(0, 20); return 1; })()"); await run.step(pg, 8)
        out['struck'] = await J("(() => { MENU.render(true); draw(); const L = MENU.S.hit.L, N = MENU.log.news.slice(Q5.n0).map((r) => r[1]), M = MENU.mail.slice(0, MENU.mail.length - Q5.m0).map((m) => m.text); return [L.length, MENU.S.hit.ways.join(), N.filter((t) => /is attacked/.test(t)).length > 0, M.filter((t) => /is attacked/.test(t)).length, !!fk.near, !!document.querySelector('.dot.red')]; })()")
        out['struck'] += [await J("(() => { const c = Q5.camp; fk.cam.x = c.vx; fk.cam.y = c.vy; MENU.render(true); MENU.S.hit = null; draw(); return MENU.S.hit.ways.join(); })()")]
        out['errors'] = pg.errors[:2]
    return out
async def log_card():
    """v129 (Albert, Nov 29, N592), in a game that saves: the log's block on the pause card and the end card (the build and time, Share, every part at once); the share sheet, stubbed, gets one text file that is the whole log; parts copy in any order and light; the wider record is in the log; and each tip fires at its cut-off from the book and is silent one short of it."""
    out = {}
    async with run.game(1792591865, setup=('Normal',)) as pg:
        J = pg.evaluate
        await J("fk.pause(false); ECON.setBell(Infinity); 0")
        await run.step(pg, 155)
        await J("(() => { for (let i = 0; i < 4; i++) fk.spawn('UM1', 2, fk.seatOf(2).k, fk.rng); const A = WAR.armyOf(2); WAR.waves[2] = { n0: A.length, k: fk.tileAt(fk.seatOf(3).bx, fk.seatOf(3).by), S: A, to: 3, d: Infinity, pt: K.t }; return 0; })()")
        await run.step(pg, 31); await J("WAR.recall(2, 'broke'); 0"); await run.step(pg, 61)
        await J("fk.pause(true); MENU.S.tab = null; D.log.part0 = D.log.part; D.log.part = Math.ceil(MENU.logText().length / 3); MENU.S.logS = null; MENU.render(true); 0"); await pg.wait_for_timeout(200)
        CARD = "({ lab: (document.querySelector('BOX .logb .lab') || {}).textContent, cells: [...document.querySelectorAll('BOX .logb .cell')].map((b) => b.dataset.v.split('|').slice(0, 2).join('|') + (b.classList.contains('dim') ? ' dim' : '') + (b.classList.contains('on') ? ' lit' : '')), tips: !!document.querySelector('BOX .logb .lab + .mt + .lab') })"
        out['plain'] = await J(CARD.replace('BOX', '.pz'))
        await J("""(() => { window.ZSH = []; navigator.canShare = (d) => !!(d && d.files && d.files.length); navigator.share = (d) => { ZSH.push(d); return d.files[0].text().then((t) => { ZSH.text = t; }); }; window.ZCL = []; Object.defineProperty(navigator, 'clipboard', { value: { writeText: (t) => { ZCL.push(t); return Promise.resolve(); } }, configurable: true }); MENU.render(true); return 0; })()""")
        await J("MENU.act('sharelog'); 0"); await pg.wait_for_timeout(150); await J("MENU.act('copylog', 2); 0"); await pg.wait_for_timeout(100); await J("MENU.act('copylog', 0); 0"); await pg.wait_for_timeout(100)
        out['share'] = await J("(() => { const f = ZSH[0].files[0], L = MENU.S.logS; return { n: ZSH.length, name: f.name, type: f.type, whole: ZSH.text === L.text, parts: L.parts.length, joined: L.parts.map((q) => q.split('\\n').slice(1, -1).join('\\n')).join('') === L.text, copied: [ZCL[0] === L.parts[2], ZCL[1] === L.parts[0]], paused: fk.paused() }; })()")
        out['after'] = await J(CARD.replace('BOX', '.pz'))
        out['log'] = await J("""(() => { const L = JSON.parse(MENU.S.logS.text), R = L.rows, i = D.players.indexOf(2), a = R.at(-1).army[i]; return { head: [L.page, L.limit, L.saves.ok > 0, L.saves.size > 0, L.saves.fails.length, L.learn.length > 0, Array.isArray(L.tips)], row: [R.at(-1).n > 0, R.at(-1).sky.length, typeof R[0].rel], rival: [typeof a.jobs, typeof a.walls], wave: R.map((r) => r.army[i] && r.army[i].wave).find(Boolean), ended: R.map((r) => r.army[i] && r.army[i].ended).find(Boolean), learnSide: L.learn.every((x) => x[1] >= 0 && x[1] < L.sides.length), bld: typeof R[0].bld, wild: MENU.colName ? MENU.colName(-1) : 'wild' }; })()""")
        out['tips'] = await J("""(() => { const G = MENU.log, T = D.tips, keep = [G.rows, { ...G.no }], H = JSON.parse(MENU.logText()), sides = H.sides, cols = H.cols, [me, foe] = sides, W = fromBook('words').seasons.at(-1), col = (y) => cols.indexOf(y), [house] = fk.bought('House'), [FOOD] = ECON.YIELDS;
          const base = (m) => ({ m, s: sides.map(() => cols.map(() => 0)), vil: {}, led: [{ gather: 0 }, { upkeep: 0 }], army: sides.map(() => ({ by: {}, pop: [10, 50] })), lost: {} }), rows = (n, f) => Array.from({ length: n }, (_, i) => { const r = base(i + 1); f(r, i); return r; });
          const one = (id, R, no = {}) => { G.rows = R; for (const k in G.no) delete G.no[k]; Object.assign(G.no, no); return JSON.parse(MENU.logText()).tips.filter(([k]) => k === id).map(([, t]) => t); };
          const pay = (r) => { for (const [y, n] of Object.entries(D.cost[house])) r.s[0][col(y)] = n; }, cap = (under, paid) => (r) => { r.army[0].pop = [100 - under, 100]; if (paid) pay(r); }, idle = (n) => (r) => { r.vil.idle = n; }, food = (n, sky) => (r) => { r.s[0][col(FOOD)] = n; if (sky) r.sky = [W, 1]; else pay(r); }, up = (share) => (r, i) => { r.led[0].gather = 100 * (i + 1); r.led[1].upkeep = 100 * (i + 1) * share; };
          const lost = (what, n) => (r, i) => { if (!i) r.lost = { [me]: { [what + ' to ' + foe]: n }, [foe]: { ['soldiers to ' + me]: Math.ceil(T.losses.n * T.losses.ratio) - 1 } }; };
          const out = { cap: [one('cap', rows(T.cap.mins, cap(T.cap.near, true))), one('cap', rows(T.cap.mins - 1, cap(T.cap.near, true))), one('cap', rows(T.cap.mins, cap(T.cap.near + 1, true))), one('cap', rows(T.cap.mins, cap(T.cap.near, false))), ...[0, 1].map((k) => one('cap', rows(T.cap.mins, (r) => { const c = D.popMax - T.cap.near - k; r.army[0].pop = [c, c]; pay(r); })))],
            idle: [one('idle', rows(T.idle.mins, idle(T.idle.n))), one('idle', rows(T.idle.mins, idle(T.idle.n - 1))), one('idle', rows(T.idle.mins - 1, idle(T.idle.n)))],
            food: [one('food', rows(T.food.mins, food(T.food.low))), one('food', rows(T.food.mins, food(T.food.low + 1))), one('food', rows(T.food.mins, food(T.food.low, true)))],
            upkeep: [one('upkeep', rows(T.upkeep.mins + 1, up(T.upkeep.share))), one('upkeep', rows(T.upkeep.mins + 1, up(T.upkeep.share - 0.01))), one('upkeep', rows(T.upkeep.mins, up(T.upkeep.share)))],
            losses: [one('losses', rows(2, lost('soldiers', T.losses.n))), one('losses', rows(2, lost('soldiers', T.losses.n - 1)))],
            raids: [one('raids', rows(2, lost('villagers', T.raids.n))), one('raids', rows(2, lost('villagers', T.raids.n - 1)))],
            refused: [one('refused', rows(1, () => 0), { 'train: No room': T.refused.n - 1, 'jsel: No room': 1, 'train: That line is full': T.refused.n * 2 }), one('refused', rows(1, () => 0), { 'train: No room': T.refused.n - 1, 'train: That line is full': T.refused.n * 2 })],
            pile: (() => { const P = (n, wood, low) => rows(n + 1, (r, i) => { r.s[0][col('wood')] = wood; for (const y of ECON.YIELDS) if (y !== 'wood') r.s[0][col(y)] = T.pile.low + 1; r.s[0][col(FOOD)] = i ? low : T.pile.low + 1; }); return [one('pile', P(T.pile.mins, T.pile.high, T.pile.low)), one('pile', P(T.pile.mins, T.pile.high - 1, T.pile.low)), one('pile', P(T.pile.mins, T.pile.high, T.pile.low + 1)), one('pile', P(T.pile.mins - 1, T.pile.high, T.pile.low))]; })(),
            raidsBy: one('raids', rows(2, (r, i) => { if (!i) r.lost = { [me]: { ['villagers to ' + foe]: T.raids.n - 3, ['villagers to ' + sides[2]]: 3, 'villagers: sickness': 5 } }; })), eats: (() => { const [rider] = fk.kinds('Riders'), name = fk.SH[rider].name, E = (v) => one('food', rows(T.food.mins, (r) => { food(T.food.low)(r); r.s[0][1] = v; r.army[0].by = { [name]: 1 }; })), m = D.shares.mounted, v = Math.floor(m); return [E(v), E(v + 1), name, Math.round((m / (m + v)) * T.pct)]; })(), farms: (() => { const [farm] = fk.bought('Soil'), R = rows(T.food.mins, (r) => { food(T.food.low)(r); r.vil.food = 2; r.s[0][1] = 9; r.bld = { [farm]: 1 }; }), lim = Object.keys(BOOKS.tech).find((c) => (BOOKS.tech[c].value.fx || []).some((f) => f.s === 'limit' && f.k === farm)), was = one('food', R); SIDES[0].techs.add(lim); fk.learn(0, lim); return [was, D.caps[farm][0], one('food', R), ECON.limitOf(0, farm, 0), BOOKS.tech[lim].name]; })() };
          const all = (() => { G.rows = rows(T.cap.mins + T.idle.mins + T.food.mins, (r) => { cap(T.cap.near, true)(r); idle(T.idle.n)(r); r.s[0][col(FOOD)] = 0; }); MENU.S.logS = null; MENU.render(true); return [JSON.parse(MENU.logText()).tips.length, document.querySelectorAll('.pz .logb p').length]; })();
          [G.rows] = keep; for (const k in G.no) delete G.no[k]; Object.assign(G.no, keep[1]); return { out, all, raidsN: T.raids.n, foe, most: T.most, pct: Math.round(D.severity.floor * T.pct), faults: fk.faults().length }; })()""")
        await J("D.log.part = D.log.part0; MENU.S.logS = null; ECON.setBell(ECON.time() + 1); fk.pause(false); 0"); await run.step(pg, 4); await J("MENU.render(true); 0"); await pg.wait_for_timeout(200)
        out['end'] = await J(CARD.replace('BOX', '#card').replace('BOX', '#card').replace('BOX', '#card'))
        return out, pg.errors[:2]

V137 = """(() => { const T = D.tile; window.T7 = {}; window.Q7 = { live: (U) => U.filter((u) => u.hp > 0 && !u.gone), near: (U, k, r) => { const [x, y] = fk.tileMid(k); return Q7.live(U).filter((u) => Math.hypot(u.bx - x, u.by - y) < r * T).length; },
  row: (c, side, at, dy, n) => { const m = WAR.centreOf(at); return Array.from({ length: n }, (_, i) => fk.spawn(c, side, fk.tileAt(m.bx + (i - (n - 1) / 2) * T, m.by + dy * T), fk.rng)); },
  ring: (c, side, k, n) => { const U = [], N = fk.N; for (let d = 0; d < 12 && U.length < n; d++) for (let dx = -d; dx <= d; dx++) for (const dy of d ? [-d, d] : [0]) { const q = k + dx + dy * N; if (U.length < n && fk.walkable(q) && !units.some((u) => u.k === q)) U.push(fk.spawn(c, side, q, fk.rng)); } return U; },
  kill: (U) => { for (const u of U) if (u.hp > 0) WAR.die(u, null, 'test'); } }; return 1; })()"""
async def start137(pg):
    J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135); await J(V137); return J

async def v137_orders():
    """v137, the orders (Albert, Dec 7: 'Can you fix it all'; the Dec 7 audit), on the map of his 306-minute match. Five games. Ten archers on a Move are struck by four swordsmen and turn; the four are taken off, the archers put on Hold, and six foes stood four tiles off: who shoots. Ten swordsmen on a Move to a far spot are struck by three archers, then sent at one man elsewhere: where they are a minute later. Twenty-five swordsmen a side fighting to the death, then a Move 32 tiles back: one second and eight seconds on, who still has a target and whether the order has made a group of the foe. Ten archers sent at one man 22 tiles off who stays in sight of a watcher, then moved back three tiles; six foes stood four tiles off: who shoots. Twelve swordsmen sent at a rival house (mended each second) and charged by five: how many turn, and who is back on the house afterwards. Each failed against v136 first."""
    out = {}
    # Hold on archers fighting mid-Move: they still shoot
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.MY = Y.mk('UM2', 0, 6, -14, 10); WAR.order(T7.MY, null, Y.at(6, -44)); return 1; })()"); await run.step(pg, 3)
        await J("(() => { T7.HIT = Q7.row('UM6', 2, T7.MY, -3, 4); Q5.still(T7.HIT); return 1; })()")
        for _ in range(80):
            await run.step(pg, 0.25)
            if (await J("Q7.live(T7.MY).filter((u) => u.job === 'fight' && u.was != null).length")) >= 6: break
        a = await J("(() => { const n = Q7.live(T7.MY).filter((u) => u.job === 'fight' && u.was != null).length; Q7.kill(T7.HIT); WAR.hold(Q7.live(T7.MY)); return n; })()")
        await run.step(pg, 1.5)
        await J("(() => { T7.FO = Q7.row('UM6', 2, Q7.live(T7.MY), -4, 6); Q5.still(T7.FO); Q5.mute(T7.FO); return 1; })()"); await run.step(pg, 2)
        out['hold'] = [a] + await J("[Q7.live(T7.MY).length, Q7.live(T7.MY).filter((u) => u.target && T7.FO.includes(u.target)).length, Q7.live(T7.MY).filter((u) => u.stand).length]")
        e = pg.errors[:1]
    # after an attack order, nobody walks to the old Move spot
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.MY = Y.mk('UM6', 0, 6, -14, 10); T7.BOW = Y.mk('UM2', 2, 12, -22, 3); Q5.still(T7.BOW); T7.AA = Y.at(6, -44); T7.YV = Y.mk('UM6', 2, -8, -18, 1); Q5.still(T7.YV); Q5.mute(T7.YV); WAR.order(T7.MY, null, T7.AA); return 1; })()")
        for _ in range(30):
            await run.step(pg, 1)
            if (await J("Q7.live(T7.MY).filter((u) => u.job === 'fight' && u.was != null).length")) >= 3: break   # v182: three archers turn a detachment of four at most (D420 det), not all ten
        a = await J("(() => { const n = Q7.live(T7.MY).filter((u) => u.job === 'fight' && u.was != null).length; Q7.kill(T7.BOW); T7.YK = T7.YV[0].k; WAR.order(Q7.live(T7.MY), T7.YV[0]); return n; })()")
        await run.step(pg, 60)
        out['was'] = [a] + await J("[Q7.live(T7.YV).length, Q7.live(T7.MY).length, Q7.near(T7.MY, T7.AA, 8), Q7.live(T7.MY).filter((u) => u.goal === T7.AA || u.was === T7.AA).length, Q7.near(T7.MY, T7.YK, 8)]")
        e += pg.errors[:1]
    # a Move during a fight means leave
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.MY = Y.mk('UM6', 0, 6, -20, 25); T7.FO = Y.mk('UM6', 2, 6, -25, 25); for (const u of [...T7.MY, ...T7.FO]) u.heart = 'death'; T7.GOAL = Y.at(6, 12); return 1; })()"); await run.step(pg, 6)
        a = await J("(() => { const L = Q7.live(T7.MY), r = [L.length, L.filter((u) => u.target).length]; T7.AT = fk.tileAt(WAR.centreOf(L).bx, WAR.centreOf(L).by); T7.ORD = WAR.order(L, null, T7.GOAL); return r; })()")
        await run.step(pg, 1); b = await J("[!!(T7.ORD && T7.ORD.band), Q7.live(T7.MY).filter((u) => u.target).length]")
        await run.step(pg, 7); b += await J("[Q7.live(T7.MY).length, Q7.near(T7.MY, T7.AT, 6), Q7.live(T7.MY).filter((u) => u.target).length]")
        await run.step(pg, 12); b += await J("[T7.ORD.away ?? null]")
        out['leave'] = a + b
        e += pg.errors[:1]
    # a target, then a Move: new foes in reach are shot (the old target stays in sight of a watcher, 30 tiles from the archers)
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.MY = Y.mk('UM2', 0, 6, -26, 10); T7.YV = Y.mk('UM6', 2, 6, -48, 1); Q5.still(T7.YV); Q5.mute(T7.YV); T7.YV[0].hpMax = T7.YV[0].hp = 1e6; T7.EYE = Y.mk('UM6', 0, 10, -48, 1); Q5.still(T7.EYE); Q5.mute(T7.EYE); return 1; })()"); await run.step(pg, 1)
        await J("WAR.order(T7.MY, T7.YV[0])"); await run.step(pg, 2)
        await J("WAR.order(Q7.live(T7.MY), null, Y.at(6, -23))"); await run.step(pg, 14)
        a = await J("[Q7.live(T7.MY).filter((u) => u.focus === T7.YV[0]).length, Q7.live(T7.MY).filter((u) => u.target).length, fk.inSight(T7.YV[0], 0), Math.round(fk.dist(WAR.centreOf(Q7.live(T7.MY)), T7.YV[0]) / D.tile)]")
        await J("(() => { T7.FO = Q7.row('UM6', 2, Q7.live(T7.MY), -4, 6); Q5.still(T7.FO); Q5.mute(T7.FO); return 1; })()"); await run.step(pg, 3)
        out['focus'] = a + await J("[Q7.live(T7.MY).length, Q7.live(T7.MY).filter((u) => u.target && T7.FO.includes(u.target)).length]")
        e += pg.errors[:1]
    # men on an attack order fight back as a group, and go back to their target (a rival house raised in the open north of his town, mended each second)
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("""(() => { const HC = Object.keys(fk.SH).find((c) => fk.SH[c].name === 'House'), k = Y.at(6, -34), N = fk.N; let b = null; for (let d = 0; d < 12 && !b; d++) for (let a = -d; a <= d && !b; a++) for (const [x, y] of [[k % N + a, Math.floor(k / N) - d], [k % N + a, Math.floor(k / N) + d]]) if (!b && !ECON.placeWhy(0, HC, x, y, true)) b = fk.build(HC, x, y, fk.SIDES[2].col); b.done = 1; b.hp = b.hpMax; T7.B0 = b;
          T7.MY = Q7.ring('UM6', 0, fk.tileAt(b.bx, b.by + 5 * D.tile), 12); T7.FO = Q7.ring('UM6', 2, fk.tileAt(b.bx + 10 * D.tile, b.by + 5 * D.tile), 5); Q5.still(T7.FO); Q5.mute(T7.FO); WAR.treaty(0, 2, 'war'); return 1; })()"""); await run.step(pg, 1)
        await J("WAR.order(Q7.live(T7.MY), T7.B0)")
        for _ in range(8): await run.step(pg, 1); await J("T7.B0.hp = T7.B0.hpMax")
        a = await J("(() => { const r = [Q7.live(T7.MY).filter((u) => u.target === T7.B0).length]; for (const f of T7.FO) { f.mute = false; WAR.fight(f, T7.MY[0], true); f.path = null; } return r; })()")
        most = 0
        for _ in range(60):
            await run.step(pg, 1); await J("T7.B0.hp = T7.B0.hpMax"); most = max(most, await J("Q7.live(T7.MY).filter((u) => u.target && T7.FO.includes(u.target)).length"))
            if not await J("Q7.live(T7.FO).length && Q7.live(T7.MY).length"): break
        for _ in range(8): await run.step(pg, 1); await J("T7.B0.hp = T7.B0.hpMax")
        out['back'] = a + [most] + await J("[Q7.live(T7.FO).length, Q7.live(T7.MY).length, Q7.live(T7.MY).filter((u) => u.target === T7.B0).length, !T7.B0.gone]")
        e += pg.errors[:1]
    return out, e

async def v137_rivals():
    """v137, the rivals (Dec 7 audit and Google's read). Twelve rival swordsmen who have each broken once are sent as a wave at a house of his: is it down in 40 s. Four stand at their own town, two are broken and left to rally for 90 s: how many the rivals' own count calls free. Eight are sent as a party to hold a place 16 tiles off with the fog lifted, so he sees them: how many stopped short, how many reached it. One on Hold, Pause, To the death and the rest is turned by a priest: what he still carries. Each failed against v136 first."""
    out = {}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        # a rival who broke once goes for a building again on his next order
        r = await J("""(() => { const h = fk.seatOf(0), HC = Object.keys(fk.SH).find((c) => fk.SH[c].name === 'House'); let b = null; for (let d = 22; d < 40 && !b; d++) for (let a = -d; a <= d && !b; a++) for (const [x, y] of [[h.i + a, h.j - d], [h.i + a, h.j + d]]) if (!b && !ECON.placeWhy(0, HC, x, y, true)) b = fk.build(HC, x, y, fk.SIDES[0].col); b.done = 1; if (b.hpMax) b.hp = b.hpMax; T7.B0 = b;
          for (const u of units.filter((u) => u.side === 0)) if (fk.dist(u, T7.B0) < 14 * D.tile) WAR.die(u, null, 'test');
          T7.RV = Q7.ring('UM6', 2, fk.tileAt(T7.B0.bx, T7.B0.by - 9 * D.tile), 12); for (const u of T7.RV) u.broke = true; WAR.treaty(0, 2, 'war'); return WAR.attack(2, fk.tileAt(T7.B0.bx, T7.B0.by), T7.RV); })()""")
        await run.step(pg, 40)
        out['broke'] = [r] + await J("[Q7.live(T7.RV).length, Q7.live(T7.RV).filter((u) => u.target && u.target.kind === 'bld').length, T7.B0.gone ? 0 : Math.round(T7.B0.hp), Math.round(T7.B0.hpMax)]")
        e = pg.errors[:1]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        # a rival who broke at home and rallied is free for the next wave
        await J("(() => { const s = fk.seatOf(2), k = fk.tileAt(s.bx + 5 * D.tile, s.by + 5 * D.tile); T7.RV = [0, 1, 2, 3].map((n) => fk.spawn('UM6', 2, k + n, fk.rng)); return 1; })()"); await run.step(pg, 20)
        await J("(() => { for (const u of T7.RV.slice(0, 2)) Object.assign(u, { job: 'rout', routAt: fk.K.t, mor: 0, target: null, focus: null, path: null, broke: true }); return 1; })()"); await run.step(pg, 90)
        out['rally'] = await J("[T7.RV.map((u) => u.job).join(), WAR.armyFree(2, 'rout').filter((u) => T7.RV.includes(u) && !u.goal && !u.drill && !u.esc).length]")
        # a rival's choke party marches to its place though the player can see its own men around it
        out['choke'] = await J("(() => { fk.fog(false); const s = fk.seatOf(2), k0 = fk.tileAt(s.bx - 6 * D.tile, s.by + 6 * D.tile), to = fk.tileAt(s.bx - 6 * D.tile, s.by + 22 * D.tile); T7.CK = Q7.ring('UM6', 2, k0, 8); T7.CKTO = to; WAR.treaty(0, 2, 'war'); const ok = !!WAR.dress(T7.CK, to, 'choke', { t0: fk.K.t, until: fk.K.t + 600, cols: 3, f: [0, 1] }); return [ok, fk.walkable(to)]; })()")
        await run.step(pg, 30)
        out['choke'] += await J("[T7.CK.filter((u) => u.drill && u.drill.held).length, Q7.near(T7.CK, T7.CKTO, 5), Q7.live(T7.CK).length]")
        # a converted soldier brings none of his old orders
        out['convert'] = await J("(() => { const t = fk.spawn('UM6', 2, Y.at(6, -30), fk.rng), pr = fk.spawn('US1', 0, t.k + 1, fk.rng); Q5.still([t]); Object.assign(t, { stand: true, mute: true, sent: true, heart: 'death', holdNext: true, broke: true, wall: true }); pr.job = 'convert'; pr.cv = pr.tid = t; T7.CV = [t, pr]; return 1; })()")
        for _ in range(60):
            await run.step(pg, 2)
            if await J("T7.CV[0].side === 0"): break
        out['convert'] = await J("(() => { const t = T7.CV[0]; return [t.side, ['stand', 'mute', 'sent', 'holdNext', 'broke', 'wall'].filter((k) => t[k]).join(), t.heart ?? null]; })()")
        e += pg.errors[:1]
    return out, e

async def v137_caravans():
    """v137, the rivals' caravans (Google's read of v135, point 8): 30 minutes of a Hard Conquest match on seed 13 with his side idle, sampled every 10 s: of all the rivals' caravans seen, the share standing with no route. 52% on v136, 2% with the look moved to the head of the turn. Thirty minutes since v152: with units walking off building ground the same seed plays out differently and the first rival Market stands at minute 20, not 14, so twenty minutes saw no caravan at all."""
    out = {}; e = []
    async with run.game(13, setup=('Hard', 'Conquest')) as pg:
        J = pg.evaluate; await J("ECON.setBell(Infinity)")
        car = idle = 0
        for _ in range(180):
            await run.step(pg, 10)
            c = await J("(() => { const C = units.filter((u) => u.side > 0 && fk.has(u, 'Trade')); return [C.length, C.filter((c) => !c.route).length]; })()")
            car += c[0]; idle += c[1]
        out['caravans'] = [car, idle, round(100 * idle / car) if car else None]
        e += pg.errors[:1]
    return out, e

async def v137_world():
    """v137, the world (Dec 7 audit). A swordsman's blade wear read with no rain, with a hundredth of the rain that counts, with twice it, and with a hundredth of the snow that counts. The nearest trees to his Town Center gathered to nothing with every tree within four tiles, and a House asked for on the spot. A villager with a full load of stone sent to a quarry: stone banked in a minute. Each failed against v136 first."""
    out = {}
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = await start137(pg)
        out['rain'] = await J("(() => { const k = fk.K, S = Y.mk('UM6', 0, 6, -14, 1)[0], keep = [k.rain, k.snowing, k.temp]; k.temp = 10; k.snowing = 0; k.rain = 0; const dry = WAR.wear(S); k.rain = D.air.wet / 100; const after = WAR.wear(S); k.rain = D.air.wet * 2; const wet = WAR.wear(S); k.rain = 0; k.snowing = D.air.wet / 100; const flake = WAR.wear(S); [k.rain, k.snowing, k.temp] = keep; return [dry, after, wet, flake]; })()")
        out['tree'] = await J("""(() => { const h = fk.seatOf(0), HC = Object.keys(fk.SH).find((c) => fk.SH[c].name === 'House'), N = fk.N, T = things.filter((t) => t.kind === 'tree' && !fk.has(t, 'Regrow')).sort((a, b) => fk.dist(a, h) - fk.dist(b, h)); let got = null;
          for (const t of T.slice(0, 30)) { if (!things.includes(t)) continue; const i = t.k % N, j = Math.floor(t.k / N), before = ECON.placeWhy(0, HC, i, j, true), near = things.filter((x) => x.kind === 'tree' && Math.abs((x.k % N) - i) <= 4 && Math.abs(Math.floor(x.k / N) - j) <= 4); for (const x of near) fk.take(x, x.amount + 1); const why = ECON.placeWhy(0, HC, i, j, true) || ''; got = [!!before, near.length, near.filter((x) => things.includes(x)).length, near.filter((x) => fk.FOR[x.k]).length, why]; if (!why) break; } return got; })()""")
        await J("""(() => { const h = fk.seatOf(0), Q = Object.keys(fk.SH).find((c) => fk.SH[c].name === 'Quarry'); let b = null;
          for (let d = 6; d < 30 && !b; d++) for (let a = -d; a <= d && !b; a++) for (const [x, y] of [[h.i + a, h.j + d], [h.i + a, h.j - d], [h.i + d, h.j + a], [h.i - d, h.j + a]]) if (!b && !ECON.placeWhy(0, Q, x, y, true)) b = fk.build(Q, x, y, fk.SIDES[0].col);
          b.done = 1; if (b.hpMax) b.hp = b.hpMax; T7.QY = b; const vc = units.find((u) => u.side === 0 && fk.has(u, 'Gather')).code; T7.QV = fk.spawn(vc, 0, fk.tileAt(b.bx, b.by + 3 * D.tile), fk.rng); return 1; })()""")
        await run.step(pg, 1)
        await J("(() => { T7.QV.load = D.carry; T7.QV.carry = 'stone'; T7.S0 = SIDES[0].store.stone; ECON.gatherAt(T7.QV, T7.QY); return 1; })()"); await run.step(pg, 60)
        out['quarry'] = await J("[T7.QV.target === T7.QY, +(SIDES[0].store.stone - T7.S0).toFixed(1), T7.QV.load]")
        e = pg.errors[:1]
    return out, e

async def v137_screen():
    """v137, the screen (Albert, Dec 7). A Spearman tile tapped on a training building's card: its edge against the menu's green and red; its cost read with none, half, 98%, all and three times the first ware it needs. Two groups sent two ways: the flags drawn and how far the nearest is from the middle of each group, in px. Six rival swordsmen boxed with nobody picked, then a tap in the middle of them. Each failed against v136 first."""
    out = {}
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = await start137(pg)
        # a picked tile on a card is edged green; the cost fades from red through white to light green
        await J("""(() => { const code = fk.ticked('Spawn').find((c) => !fk.has({ code: c }, 'Seat') && fk.trains(c).some((u) => ECON.soldier(u))); T7.BAR = Y.put(code); const b = T7.BAR; fk.cam.x = b.vx; fk.cam.y = b.vy; MENU.render(true); fk.tap(...fk.toScreen(b.vx, b.vy)); MENU.render(true); T7.tile = () => [...document.querySelectorAll('[data-v]')].find((x) => x.offsetParent !== null && x.dataset.v.startsWith('train|UM1')); T7.tile().click(); MENU.render(true); return 1; })()""")
        out['edge'] = await J("(() => { const t = T7.tile(), probe = document.createElement('i'); document.body.appendChild(probe); const col = (v) => { probe.style.color = v; return getComputedStyle(probe).color; }; const r = [t.classList.contains('sel'), getComputedStyle(t).borderColor, col('var(--rg)'), col('var(--rr)')]; probe.remove(); return r; })()")
        out['cost'] = await J("""(() => { const st = SIDES[0].store, keep = { ...st }, c = ECON.priceOf(0, 'UM1', T7.BAR), [y, n] = Object.entries(c)[0], cols = () => [...T7.tile().querySelectorAll('small[style] span[style]')].map((x) => getComputedStyle(x).color.replace(/[^0-9,]/g, '')), read = (have) => { for (const k in c) st[k] = (c[k] * have) / n; MENU.render(true); const S = cols(); return S.length ? S[0] : null; }; const r = [read(0), read(n * 0.5), read(n * 0.98), read(n), read(n * 3)]; const K = Object.keys(c); for (const k of K) st[k] = c[k] * 9; st[K.at(-1)] = 0; MENU.render(true); const each = cols(), lined = [...T7.tile().querySelectorAll('small span')].filter((x) => getComputedStyle(x).textDecorationLine !== 'none').length; Object.assign(st, keep); return [...r, K.length, each, lined]; })()""")
        # two orders, two flags, each over its own group
        await J("(() => { Z.tap('mhome||'); T7.MY = Y.mk('UM2', 0, 0, -22, 12); T7.MB = Y.mk('UM6', 0, 14, -22, 12); fk.cam.x = T7.MY[0].vx; fk.cam.y = T7.MY[0].vy; fk.cam.z = Math.max(fk.cam.z, 0.7); WAR.order(T7.MY, null, Y.at(0, -34)); WAR.order(T7.MB, null, Y.at(16, -36)); return 1; })()"); await run.step(pg, 4)
        out['flags'] = await J("(() => { fk.fog(false); draw(); const S = WAR.standards, far = (U) => { const L = Q7.live(U), x = L.reduce((a, u) => a + u.vx, 0) / L.length, y = L.reduce((a, u) => a + u.vy, 0) / L.length; return Math.round(Math.min(...S.map((f) => Math.hypot(f.vx - x, f.vy - y)))); }; return [S.length, far(T7.MY), far(T7.MB)]; })()")
        # a tap inside a waiting outline lets it go
        await J("(() => { T7.FO = Y.mk('UM6', 2, 6, -44, 6); Q5.still(T7.FO); Q5.mute(T7.FO); return 1; })()"); await run.step(pg, 1)
        box = await J("(() => { Q5.look(6, -44); return Q5.box(T7.FO); })()")
        hold = await J('D.touch.hold'); x0, y0, x1, y1 = box[0] - 28, box[1] - 28, box[2] + 28, box[3] + 28
        await pg.mouse.move(x0, y0); await pg.mouse.down(); await pg.wait_for_timeout(hold + 60); await pg.mouse.move((x0 + x1) / 2, (y0 + y1) / 2, steps=4); await pg.mouse.move(x1, y1, steps=4); await pg.mouse.up(); await pg.wait_for_timeout(100)
        a = await J("[!!(MENU.S.aim && MENU.S.aim.G), !!MENU.S.grp, MENU.S.war, fk.picked().length]")
        b = await J("(() => { const c = WAR.centreOf(T7.FO), k = fk.tileAt(c.bx, c.by), [vx, vy] = fk.toView(c.bx, c.by, fk.H[k]); fk.tap(...fk.toScreen(vx, vy)); return [!!MENU.S.aim, !!MENU.S.grp, MENU.S.aim ? (MENU.S.aim.t ? 'man' : MENU.S.aim.G ? 'group' : 'ground') : null]; })()")
        out['outline'] = a + b
        return out, pg.errors[:2]

async def v138_villagers():
    """v138, villagers fight (Albert, Dec 7: 'They should defend themselves no matter what. But if they can gang up on an attacker that's just smart common sense', the same for the rivals' villagers), on the map of his 306-minute match, 30 tiles north of his Town Center and out of its reach. Five games: one villager and a rival cataphract sent at him; eight villagers at work on a bush and one cataphract; eight villagers and three cataphracts; twelve villagers and a war elephant; eight of the rivals' villagers and one of his swordsmen. Each of the first, second and last failed against v137: no villager ever struck a soldier."""
    out = {}; e = []
    VIL = "(side, dx, dy, n) => { const k = Y.at(dx, dy), U = Q7.ring('UV', side, k, n); return U; }"
    # one villager, one swordsman: he strikes back
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.V = Q7.ring('UV', 0, Y.at(6, -30), 1); T7.A = Q7.ring('UM3', 2, Y.at(6, -33), 1); WAR.fight(T7.A[0], T7.V[0], true); T7.hp = T7.A[0].hp; return 1; })()")
        await run.step(pg, 6)
        out['one'] = await J("[Q7.live(T7.V).length, +(T7.hp - T7.A[0].hp).toFixed(0), T7.V[0].job, fk.SH[T7.A[0].code].name]")
        e += pg.errors[:1]
    # eight villagers at work, one swordsman: they gang up, win, and go back to work
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("""(() => { const P = fk.tileMid(Y.at(6, -30)), open = (t) => { let n = 0; for (let dy = -7; dy <= 7; dy++) for (let dx = -7; dx <= 7; dx++) { const k = fk.tileAt(t.bx + dx * D.tile, t.by + dy * D.tile); if (k < 0 || !fk.walkable(k)) n++; } return n; }, bush = things.filter((t) => t.kind !== 'bld' && t.amount > 0 && !fk.has(t, 'Regrow') && t.kind !== 'tree' && fk.dist(t, fk.seatOf(0)) > 25 * D.tile && open(t) <= 3).sort((a, b) => fk.dist(a, { bx: P[0], by: P[1] }) - fk.dist(b, { bx: P[0], by: P[1] }))[0]; /* v149: the nearest find to (6, -30) standing alone on open ground, more than 25 tiles from his Town Center; on the turned map the nearest of all is a quarry's row of piles, which the villagers stand round and the rider has to go round */ T7.W = bush; T7.V = Q7.ring('UV', 0, fk.tileAt(bush.bx, bush.by + 2 * D.tile), 8); for (const v of T7.V) ECON.gatherAt(v, bush); return [bush.kind, T7.V.length]; })()""")
        await run.step(pg, 8)
        a = await J("(() => { const r = T7.V.filter((v) => v.job === 'gather' || v.job === 'walk' || v.job === 'carry').length; T7.A = Q7.ring('UM3', 2, fk.tileAt(T7.W.bx, T7.W.by - 6 * D.tile), 1); WAR.fight(T7.A[0], T7.V[0], true); return r; })()")
        most = 0; secs = None; far = None
        for s in range(40):
            await run.step(pg, 1); most = max(most, await J("Q7.live(T7.V).filter((v) => v.job === 'fight' && v.target === T7.A[0]).length"))
            if not await J("Q7.live(T7.A).length"): secs = s + 1; far = await J("Math.round(fk.dist(T7.A[0], fk.seatOf(0)) / D.tile)"); break
        await run.step(pg, 20)
        out['gang'] = [a, most, secs, far] + await J("[Q7.live(T7.A).length, Q7.live(T7.V).length, Q7.live(T7.V).filter((v) => ['gather', 'walk', 'carry'].includes(v.job)).length, Q7.live(T7.V).filter((v) => v.inside || v.den).length, Q7.live(T7.V).map((v) => v.job + (v.fought ? 'F' : '') + (v.scared ? 'S' : '')).join()]")
        e += pg.errors[:1]
    # eight villagers, four swordsmen: too many, nobody joins; the struck strike back
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.V = Q7.ring('UV', 0, Y.at(6, -30), 8); T7.A = Q7.ring('UM3', 2, Y.at(6, -35), 3); T7.A.forEach((a, i) => WAR.fight(a, T7.V[i], true)); return 1; })()")
        most = 0
        for s in range(8):
            await run.step(pg, 1); most = max(most, await J("(() => { const hit = new Set(T7.A.filter((a) => a.hp > 0 && a.target).map((a) => a.target)); return Q7.live(T7.V).filter((v) => v.job === 'fight' && !hit.has(v)).length; })()"))
        out['many'] = [most] + await J("[Q7.live(T7.A).length, Q7.live(T7.V).length]")
        # an elephant: nobody joins
        e += pg.errors[:1]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.V = Q7.ring('UV', 0, Y.at(6, -30), 12); T7.A = Q7.ring('UM12', 2, Y.at(6, -35), 1); WAR.fight(T7.A[0], T7.V[0], true); return 1; })()")
        most = 0
        for s in range(8):
            await run.step(pg, 1); most = max(most, await J("Q7.live(T7.V).filter((v) => v.job === 'fight' && v !== T7.A[0].target).length"))
        out['elephant'] = [most] + await J("[Q7.live(T7.A).length, Q7.live(T7.V).length]")
        e += pg.errors[:1]
    # the rivals' villagers do the same to one of his
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.V = Q7.ring('UV', 2, Y.at(6, -30), 8); T7.A = Q7.ring('UM6', 0, Y.at(6, -33), 1); WAR.treaty(0, 2, 'war'); WAR.order(T7.A, T7.V[0]); return 1; })()")
        most = 0
        for s in range(40):
            await run.step(pg, 1); most = max(most, await J("Q7.live(T7.V).filter((v) => v.job === 'fight' && v.target === T7.A[0]).length"))
            if not await J("Q7.live(T7.A).length"): break
        out['theirs'] = [most] + await J("[Q7.live(T7.A).length, Q7.live(T7.V).length]")
        e += pg.errors[:1]
    return out, e

async def v138_follow():
    """v138, the follow camera (Albert, Dec 7: 'Add follow'). Six swordsmen 20 tiles off with the camera on his Town Center: the round control with nobody to follow, with them picked, after a tap on it; then they are sent 20 tiles farther and the pick ends: where the camera is 14 s on; then a second tap. v137 has no such control."""
    out = {}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.MY = Y.mk('UM6', 0, 6, -20, 6); const s = fk.seatOf(0); fk.cam.x = s.vx; fk.cam.y = s.vy; MENU.render(true); T7.dot = () => [...document.querySelectorAll('[data-v=\"follow||\"]')].find((b) => b.offsetParent !== null); return 1; })()")
        a = await J("[!!T7.dot()]")
        a += await J("(() => { fk.select(T7.MY); MENU.render(true); const d = T7.dot(), r = [!!d, !!d && d.classList.contains('on')]; if (d) d.click(); MENU.render(true); return [...r, !!T7.dot() && T7.dot().classList.contains('on'), (fk.followed() || []).length]; })()")
        await J("(() => { WAR.order(T7.MY, null, Y.at(6, -40)); fk.select(null); MENU.render(true); return 1; })()")
        for _ in range(14): await run.step(pg, 1); await J("followCam(1)")
        b = await J("(() => { const L = Q7.live(T7.MY), x = L.reduce((s, u) => s + u.vx, 0) / L.length, y = L.reduce((s, u) => s + u.vy, 0) / L.length, s = fk.seatOf(0); return [fk.picked().length, Math.round(Math.hypot(fk.cam.x - x, fk.cam.y - y)), Math.round(Math.hypot(s.vx - x, s.vy - y)), !!T7.dot() && T7.dot().classList.contains('on')]; })()")
        c = await J("(() => { T7.dot().click(); MENU.render(true); return [fk.followed() === null, !!T7.dot() && T7.dot().classList.contains('on')]; })()")
        out['follow'] = a + b + c
        return out, pg.errors[:2]

async def v138_rally():
    """v138, rally points (Albert, Dec 7: 'We def need rally points'). A training building laid with room for people: Rally on its card, tapped, then a tap on walkable ground seven tiles off; three spearmen queued by its tile; where they are 25 s after the last is trained; then Rally tapped twice. v137 has no Rally."""
    out = {}
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = await start137(pg)
        out['card'] = await J("""(() => { const code = fk.ticked('Spawn').find((c) => !fk.has({ code: c }, 'Seat') && fk.trains(c).some((u) => ECON.soldier(u))); T7.BAR = Y.put(code); const b = T7.BAR, HC = Object.keys(fk.SH).find((c) => fk.SH[c].name === 'House'); for (let i = 0; i < 8; i++) Y.put(HC); T7.cap = [ECON.popOf(0), ECON.popCap(0)]; fk.cam.x = b.vx; fk.cam.y = b.vy; MENU.render(true); fk.tap(...fk.toScreen(b.vx, b.vy)); MENU.render(true);
          T7.act = () => [...document.querySelectorAll('[data-v]')].find((x) => x.offsetParent !== null && x.dataset.v.startsWith('rally|')); const a = T7.act(); if (!a) return [false]; const w0 = a.textContent.trim(); a.click(); MENU.render(true); const w1 = T7.act().textContent.trim();
          const N = fk.N, k0 = fk.tileAt(b.bx, b.by - 7 * D.tile); let k = null; for (let d = 0; d < 6 && k == null; d++) for (let x = -d; x <= d && k == null; x++) for (const y of [-d, d]) { const q = k0 + x + y * N; if (k == null && fk.walkable(q) && !fk.OCC[q]) k = q; } T7.K = k; const [mx, my] = fk.tileMid(k), [vx, vy] = fk.toView(mx, my, fk.H[k]); fk.tap(...fk.toScreen(vx, vy)); MENU.render(true);
          return [true, w0, w1, b.rally === k, T7.act().textContent.trim(), T7.act().classList.contains('grn'), MENU.S.subject === b]; })()""")
        if out['card'][0]:
            a = await J("(() => { const tile = () => [...document.querySelectorAll('[data-v]')].find((x) => x.offsetParent !== null && x.dataset.v.startsWith('train|UM1')); for (let i = 0; i < 3; i++) { tile().click(); MENU.render(true); } return [(T7.BAR.q || []).length]; })()")
            n = 0
            for _ in range(120):
                await run.step(pg, 2); n = await J("units.filter((u) => u.rb === T7.BAR).length")
                if n >= 3 and not await J("(T7.BAR.q || []).length"): break
            await run.step(pg, 25)
            out['walk'] = a + [n] + await J("(() => { const U = units.filter((u) => u.rb === T7.BAR && u.hp > 0), [x, y] = fk.tileMid(T7.K); return [U.filter((u) => Math.hypot(u.bx - x, u.by - y) < 3 * D.tile).length, U.map((u) => u.job).join(), new Set(U.map((u) => u.co)).size]; })()")
            out['clear'] = await J("(() => { const a = T7.act(); if (!a) return null; a.click(); MENU.render(true); const w = T7.act().textContent.trim(); T7.act().click(); MENU.render(true); return [w, T7.BAR.rally ?? null, T7.act().classList.contains('grn')]; })()")
        return out, pg.errors[:2]

V139 = """(() => { window.T9 = {}; window.Q9 = { put: (side, code, dx, dy) => { const N = fk.N, k0 = Y.at(dx, dy), i0 = k0 % N, j0 = Math.floor(k0 / N); for (let r = 0; r < 12; r++) for (let d = -r; d <= r; d++) for (const [i, j] of [[i0 + d, j0 - r], [i0 + d, j0 + r], [i0 - r, j0 + d], [i0 + r, j0 + d]]) if (ECON.canPlace(code, i, j)) { const t = ECON.site(side, code, i, j); t.done = 1; return t; } return null; },
  one: (c, side, dx, dy) => Q7.ring(c, side, Y.at(dx, dy), 1)[0], calm: (U) => { Q5.still(U); Q5.mute(U); return U; }, acts: () => [...document.querySelectorAll('#base [data-v]')].filter((b) => b.offsetParent !== null).map((b) => b.dataset.v.split('|')[0] + (b.classList.contains('grn') ? '!' : '')) }; return 1; })()"""
async def start139(pg):
    J = await start137(pg); await J(V139); return J

async def v139_priests():
    """v139, priests and medics (Albert, Dec 7: priests to be worked out from the older games; N611), on the map of his 306-minute match, 22 tiles and more north of his Town Center. Five games. One priest and one rival swordsman, held still, six tiles off: how long until the man is his, then a second man during the priest's rest. The same with the switch on his card tapped first, then the priest sent at the man. Two priests and one man. A rival's priest and one swordsman of his. Five swordsmen, a priest and a medic picked together and sent 22 tiles north by a tap on the ground while five other swordsmen, standing beside the two and already marching, go 19 tiles west: where the priest and the medic are 45 s on. Each failed against v138 first, where a priest converts only who he is sent at and nobody picked with soldiers is told anything."""
    out = {}; e = []
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start139(pg)
        await J("(() => { T9.P = Q9.one('US1', 0, 6, -30); T9.F = Q9.calm([Q9.one('UM6', 2, 6, -36)]); return 1; })()")
        secs = None
        for s in range(40):
            await run.step(pg, 1)
            if await J("T9.F[0].side === 0"): secs = s + 1; break
        ring = await J("(() => { Q5.look(6, -32); draw(); const a = Q5.drawn(draw).ellipse, t = T9.P.cvCd; T9.P.cvCd = null; const b = Q5.drawn(draw).ellipse; T9.P.cvCd = t; return a - b; })()")
        await J("(() => { T9.G = Q9.calm([Q9.one('UM6', 2, 9, -34)]); return 1; })()"); await run.step(pg, 20)
        out['auto'] = [secs, ring] + await J("[T9.P.hp > 0, T9.P.cvCd > fk.K.t, T9.G[0].side]")
        e += pg.errors[:1]
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = await start139(pg)
        await J("(() => { T9.P = Q9.one('US1', 0, 6, -30); T9.F = Q9.calm([Q9.one('UM6', 2, 6, -36)]); fk.select([T9.P]); MENU.render(true); return 1; })()")
        a = await J("(() => { const b = () => [...document.querySelectorAll('#base [data-v]')].find((x) => x.offsetParent !== null && x.dataset.v.startsWith('auto|')), hint = [...document.querySelectorAll('#base .nx')].filter((x) => x.offsetParent !== null).map((x) => x.textContent.trim()).join(''), r = [Q9.acts().join(), document.querySelectorAll('#base .mt.W .cell').length, hint, b() ? b().textContent.trim() : null]; if (b()) b().click(); MENU.render(true); return [...r, Q9.acts().join(), T9.P.manual === true]; })()")
        await run.step(pg, 25); b = await J("[T9.F[0].side, T9.P.job]")
        await J("WAR.order([T9.P], T9.F[0])"); secs = None
        for s in range(40):
            await run.step(pg, 1)
            if await J("T9.F[0].side === 0"): secs = s + 1; break
        out['manual'] = a + b + [secs]
        e += pg.errors[:1]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start139(pg)
        await J("(() => { T9.P = [Q9.one('US1', 0, 6, -30), Q9.one('US1', 0, 7, -30)]; T9.F = Q9.calm([Q9.one('UM6', 2, 6, -36)]); return 1; })()")
        most = 0
        for s in range(8): await run.step(pg, 1); most = max(most, await J("T9.P.filter((p) => p.job === 'convert').length"))
        out['two'] = [most]
        e += pg.errors[:1]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start139(pg)
        await J("(() => { T9.P = Q9.one('US1', 2, 6, -30); Q5.still([T9.P]); T9.P.job = 'idle'; T9.F = Q9.calm([Q9.one('UM6', 0, 6, -36)]); return 1; })()")
        secs = None
        for s in range(40):
            await run.step(pg, 1)
            if await J("T9.F[0].side === 2"): secs = s + 1; break
        out['rival'] = [secs, await J("Y.said(/priest/i)")]
        e += pg.errors[:1]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start139(pg)
        await J("(() => { T9.A = Y.mk('UM6', 0, 14, -30, 5); T9.B = Y.mk('UM6', 0, 3, -28, 5); T9.P = Q9.one('US1', 0, 3, -30); T9.M = Q9.one('US2', 0, 5, -30); T9.P.manual = true; WAR.order(T9.B, null, Y.at(-16, -28)); fk.select([...T9.A, T9.P, T9.M]); MENU.render(true); T9.g = Y.ground(14, -52); return 1; })()")
        await run.step(pg, 45)
        out['with'] = await J("[Q5.far(T9.P, WAR.centreOf(T9.A)), Q5.far(T9.M, WAR.centreOf(T9.A)), Q5.far(T9.P, WAR.centreOf(T9.B)), Y.far(T9.A, T9.g)]")
        e += pg.errors[:1]
    return out, e

async def v139_spies():
    """v139, the spy (Albert, Dec 7: 'My spy gets killed. What's the point of a spy then?'; N610). One game: a rival's market with 1,000 gold put in that side's store, his spy four tiles off sent at it: whether he lives, what each side's gold did in the quarter second he acted, how long he is shown and rests; 20 s on, whether he is hidden again and nearer home; sent again at once, where he is 40 s on and whether he has acted; 70 s later, whether he has. In v138 the act kills him and a market is only stalled."""
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start139(pg)
        await J("(() => { T9.B = Q9.put(2, 'BCR1', 6, -40); T9.S = Q9.one('US3', 0, 6, -36); SIDES[2].store.gold = 1000; SIDES[2].store.food = 5000; /* v146: fed, so the computer does not go to its Market for food and spend the gold the spy is counting */ WAR.order([T9.S], T9.B); return 1; })()")
        secs = None
        for s in range(120):
            await J("(() => { T9.g = [SIDES[0].store.gold, SIDES[2].store.gold]; return 1; })()"); await run.step(pg, 0.25)
            if await J("T9.S.sabT != null || !(T9.S.hp > 0) || !!T9.S.gone"): secs = (s + 1) / 4; break
        a = await J("(() => { Q5.look(6, -38); draw(); const n = Q5.drawn(draw).ellipse, t = T9.S.sabT; T9.S.sabT = null; const m = Q5.drawn(draw).ellipse; T9.S.sabT = t; return [T9.S.hp > 0 && !T9.S.gone, Math.round(SIDES[0].store.gold - T9.g[0]), Math.round(T9.g[1] - SIDES[2].store.gold), T9.S.veil === false, Math.round(T9.S.bare - fk.K.t), Math.round(T9.S.sabT - fk.K.t), n - m, Y.said(/spy took/i), Math.floor(T9.g[1] * D.sab.steal)]; })()")
        await run.step(pg, 20); b = await J("[T9.S.hp > 0, T9.S.veil, Q5.far(T9.S, fk.seatOf(0)) < Q5.far(T9.B, fk.seatOf(0))]")
        await J("(() => { T9.s1 = T9.S.sabT; WAR.order([T9.S], T9.B); return 1; })()"); await run.step(pg, 40)
        c = await J("[T9.S.hp > 0, T9.S.job, T9.S.sabT === T9.s1, Q5.far(T9.S, T9.B) < 4]")
        await run.step(pg, 70); d = await J("[T9.S.hp > 0, T9.S.sabT > T9.s1]")
        return [secs, a, b, c, d], pg.errors[:2]

V140 = """(() => { const N = fk.N, s = fk.seatOf(0); window.T0 = {}; window.Q0 = {
  lake: () => { let best = -1, bd = Infinity; for (let k = 0; k < N * N; k++) { if (!(H[k] <= -D.wade / 2 && DEP[k] >= D.edge) || RUN[k]) continue; let ok = true; for (let i = -4; i <= 4 && ok; i++) for (let j = -4; j <= 4 && ok; j++) { const q = k + i + j * N; ok = H[q] <= -D.wade / 2 && DEP[q] >= D.edge; } if (!ok) continue; const [x, y] = fk.tileMid(k), d = Math.hypot(x - s.bx, y - s.by); if (d < bd) [bd, best] = [d, k]; } return best; },
  set: (k, cm) => { K.snow = 0; K.warm = 0; K.temp = -5; K.fds = (onsetOf(k) + (cm / D.ice.alpha.bare) ** 2) * D.day; return +thick(k).toFixed(2); },
  block: (c, side, k, n, gap = 1) => { const U = [], r = Math.ceil(Math.sqrt(n)); for (let j = 0; j < r && U.length < n; j++) for (let i = 0; i < r && U.length < n; i++) U.push(fk.spawn(c, side, k + (i - (r >> 1)) * gap + (j - (r >> 1)) * gap * N, fk.rng)); return U; },
  still: (U) => { for (const u of U) Object.assign(u, { path: null, job: 'hold', goal: u.k, mute: true, home: { bx: u.bx, by: u.by } }); return U; },
  shore: (k, di) => { const [x, y] = fk.tileMid(k); let best = -1, bd = Infinity; for (let q = 4; q < N * N - 4; q++) { if (!(H[q] > 0) || RUN[q - di] || ![q, q + di, q + 2 * di, q + 3 * di].every((t) => H[t] > 0 && fk.walkable(t)) || ![1, 2, 3, 10].every((n) => (n > 1 ? [-N, 0, N] : [0]).every((o) => H[q - n * di + o] < -D.wade && DEP[q - n * di + o] >= D.edge))) continue; const [a, b] = fk.tileMid(q), d = Math.hypot(a - x, b - y); if (d < bd) [bd, best] = [d, q]; } for (const n of [1, 2, 3]) for (const t of things.filter((t) => t.k === best - n * di)) take(t, t.amount); return best; }, /* v149: the dry bank nearest the lake's middle with deep water at its foot, three tiles wide from the second tile out and again ten tiles out, where the tests stand their men; (v160) whatever the map put on the first three tiles of that water is taken up first, by the game's own take: on the rounded coast's map a shoal of fish lies on the first of them, a tile with a shoal on it is not walked, so nobody could step onto that ice whatever its thickness and the gamble was never offered (v159's map has nothing there, and it is the only such bank on the new one; since v164 ice over a shoal is walked, so this taking-up is no longer needed and is left so the tests stand on the same bare ice as before); a walk from the middle to the first land, as before, ends on the turned tiles at a rim that can be waded, which is walked whatever the ice */ drowned: 0 }; fk.on('drown', () => Q0.drowned++); return 1; })()"""
async def start140(pg):
    J = await start139(pg); await J(V140); return J

async def v140_ice():
    """(v149: on the kept seed's map, 7, since the turned tiles leave no lake on the map of his 306-minute match with a 9 by 9 block of deep water along them.) v140, what the ice feels (Albert, Dec 7 23:27: the ice by temperature, weather, thickness, the movement and mass of the army, the depth, and what is moving across it; 23:24: an army may gamble, by the nature of the player or the computer; D470), on the lake nearest his Town Center on the map of his 306-minute match. The numbers the code works with are read back first. Then: 25 swordsmen standing a tile apart on ice that bears three of them on one spot: what cracks, breaks and drowns in four seconds (in v139 a tile bore whoever stood on it and nothing happened). A swordsman on the shore about to step on, in each way of crossing, with nobody on the ice, with three standing a tile from where he steps, and with them eight tiles off; the same for a soldier of each rival. Ice at four fifths of what bears a swordsman safely: who may step on. The card's verdict for 25 swordsmen on 8 cm."""
    out = {}
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = await start140(pg)
        out['fn'] = await J("""(() => { T0.k = Q0.lake(); const k = T0.k, len = bowlLen(10), dep = -H[k] / D.upm, uc = Math.min(Math.sqrt(D.g * dep), D.iceLoad.move.deep * Math.sqrt(D.g * len)), u = (v) => ({ path: [1], mps: v, k }), L3 = bowlLen(3 * 2.54);
          return { len10: +len.toFixed(2), bowl: [0, 1, 2, 3, 4, 5].map((x) => +bowl(x).toFixed(3)), file: +(1 + 2 * (bowl(3 / L3) + bowl(6 / L3) + bowl(9 / L3))).toFixed(2), uc: [+dep.toFixed(2), +uc.toFixed(2), +Math.sqrt(D.g * dep).toFixed(2)], move: [0.5, 0.6, 0.8, 1, 1.25, 1.5, 2].map((r) => +iceMove(u(r * uc), len).toFixed(2)), still: iceMove({ path: null, mps: uc, k }, len), stand: [iceStand({ iceT: K.t - 1 }), iceStand({ iceT: K.t - D.day / 6 })], soft: [soft(), (K.warm = D.day, soft()), (K.warm = 0, soft())] }; })()""")
        out['block'] = await J("(() => { const m = massOf('UM6'); T0.cm = Q0.set(T0.k, Math.sqrt((3 * m) / D.ice.load.safe)); T0.U = Q0.still(Q0.block('UM6', 0, T0.k, 25)); return [T0.cm, T0.U.filter((u) => onIce(u)).length]; })()")
        await run.step(pg, 1); a = await J("[CRACK.size, HOLES.size]"); await run.step(pg, 3)
        out['block'] += a + await J("[CRACK.size, HOLES.size, Q0.drowned]")
        e = pg.errors[:1]
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = await start140(pg)
        out['shore'] = await J("""(() => { const k = Q0.lake(), N = fk.N, land = Q0.shore(k, -1), w = land + 1, m = massOf('UM6'); Q0.set(w, Math.sqrt((3 * m) / D.ice.load.safe)); const r = {}, ask = (side, mode) => { const u = fk.spawn('UM6', side, land, fk.rng); u.path = [w, w + 1, w + 2]; if (mode) { u.ice = mode; u.iceSaid = true; } const a = holdBack(u, w); u.hp = 0; u.gone = true; units.splice(units.indexOf(u), 1); return a; };
          const each = () => ({ normal: ask(0, 'normal'), file: ask(0, 'file'), thin: ask(0, 'thin'), one: ask(0, 'one'), unasked: ask(0, null), rivals: D.players.slice(1).map((p) => ask(p, null)) }); r.empty = each();
          const near = Q0.still([0, 1, 2].map((i) => fk.spawn('UM6', 3, w + 1 + (i - 1) * N, fk.rng))); r.onIce = near.filter((u) => onIce(u)).length; r.near = each(); for (const u of near) { units.splice(units.indexOf(u), 1); }
          const far = Q0.still([0, 1, 2].map((i) => fk.spawn('UM6', 3, w + 9 + (i - 1) * N, fk.rng))); r.farOn = far.filter((u) => onIce(u)).length; r.far = each(); for (const u of far) units.splice(units.indexOf(u), 1);
          r.natures = D.players.slice(1).map((p) => [AI.per(p).name, D.iceLoad.risk[AI.per(p).name]]);
          const thin = Q0.set(w, 0.8 * Math.sqrt(m / D.ice.load.safe)), me = fk.spawn('UM6', 0, land, fk.rng), step = (u) => fk.walkable(w, u); r.thin = [+thin.toFixed(1), iced(w), step(me), (me.dare = 1, step(me)), D.players.slice(1).map((p) => step(fk.spawn('UM6', p, land, fk.rng)))]; Q0.set(w, 0.9 * Math.sqrt(m / D.ice.load.safe)); me.dare = null; r.nine = [step(me), D.players.slice(1).map((p) => step(fk.spawn('UM6', p, land, fk.rng))), +((D.ice.load.safe / (0.9 * 0.9) - D.ice.load.safe) / (D.ice.load.fail - D.ice.load.safe)).toFixed(2)]; me.dare = 1;
          const need = (D.ice.load.safe / (0.8 * 0.8) - D.ice.load.safe) / (D.ice.load.fail - D.ice.load.safe); r.need = +need.toFixed(2); Q0.set(w, 0.5 * Math.sqrt(m / D.ice.load.safe)); r.fail = [iced(w), step(me)]; return r; })()""")
        out['verdict'] = await J("(() => { const k = Q0.lake(); Q0.set(k, 8); const U = Q0.block('UM6', 0, Q0.shore(k, -1) - 3, 25); for (const u of U) u.path = [k]; const V = fk.iceVerdict(U), W = fk.iceVerdict(U.slice(0, 1)); return [V && +V.cm.toFixed(1), V && [V.normal, V.file, V.thin, V.one, V.around].join(), W && [W.normal, W.file, W.thin, W.one].join()]; })()")
        e += pg.errors[:1]
    return out, e

async def v140_gamble():
    """v140, the gamble on the card (Albert, Dec 7 23:24). The ice by the shore of the lake nearest his Town Center is held at four fifths of what bears a swordsman safely. One swordsman of his stands on the land beside it, picked, and the ice tile is tapped: whether the ice card opens as a gamble, with what thickness, and how its tiles are marked. One at a time is tapped: what leave he has. Then, with that leave, he is walked onto the tile for fifteen seconds. Then a tap on land behind him. A second swordsman is tapped at the same ice and Go around answered. In v139 the tap sends him to the shore and asks nothing."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = await start140(pg)
        await J("(() => { const k = Q0.lake(); T0.land = Q0.shore(k, -1); T0.w = T0.land + 1; T0.m = massOf('UM6'); T0.cold = () => Q0.set(T0.w, 0.8 * Math.sqrt(T0.m / D.ice.load.safe)); T0.cold(); T0.u = fk.spawn('UM6', 0, T0.land - 2, fk.rng); T0.v = fk.spawn('UM6', 0, T0.land - 3, fk.rng); T0.tap = (u, k) => { fk.select([u]); MENU.render(true); const [bx, by] = fk.tileMid(k), [vx, vy] = fk.toView(bx, by, Math.max(0, H[k])); fk.cam.x = vx; fk.cam.y = vy; MENU.render(true); fk.fire('tap', k, null, ...fk.toScreen(vx, vy)); MENU.render(true); }; T0.tiles = () => [...document.querySelectorAll('[data-v]')].filter((b) => b.offsetParent !== null && b.dataset.v.startsWith('iceMode')).map((b) => b.dataset.v.split('|')[1] + (b.classList.contains('grn') ? '+' : b.classList.contains('bad') ? '-' : '')).join(); return 1; })()")
        await run.step(pg, 0.2)
        a = await J("(() => { const cm = T0.cold(); T0.tap(T0.u, T0.w); const I = MENU.S.ice, t = [...document.querySelectorAll('.tt')].filter((b) => b.offsetParent !== null).map((b) => b.textContent.trim()).join(); return [cm, fk.walkable(T0.w, T0.u), !!I, I && Math.round(I.dare * 10) / 10, t, T0.tiles(), T0.u.dare ?? null]; })()")
        b = await J("(() => { Z.tap('iceMode|one|'); MENU.render(true); const u = T0.u; return [u.dare, u.ice, u.iceSaid === true, !!MENU.S.ice, fk.walkable(T0.w, u)]; })()")
        on = False
        await J("fk.go(T0.u, T0.w)")
        for _ in range(30):
            await J("T0.cold()"); await run.step(pg, 0.5); on = on or await J("onIce(T0.u)")
        c = [on] + await J("[T0.u.hp > 0 && !T0.u.under, Q0.drowned]")
        d0 = await J("(() => { T0.cold(); T0.tap(T0.u, T0.land - 6); T0.d0 = [T0.u.dare ?? null, T0.u.iceSaid ?? null, CRACK.has(T0.w)]; return T0.d0; })()")
        for _ in range(12): await J("T0.cold()"); await run.step(pg, 0.5)
        d = await J("(() => { T0.cold(); const r = [T0.d0[0], T0.d0[1]], shy = T0.v.shy > fk.K.t; T0.v.shy = null; T0.tap(T0.v, T0.w); const open = !!MENU.S.ice && MENU.S.ice.dare != null; Z.tap('iceMode|around|'); MENU.render(true); return [...r, open, T0.v.dare ?? null, !!MENU.S.ice, shy]; })()")
        return [a, b, c + [d0[2]], d], pg.errors[:2]

async def v141_economy():
    """v141, the economy under the longer clock (Albert, Nov 10 18:20-18:22: 'the day and season doubled to slow the sky, the economy kept per minute'; the same held again when v141 doubled the day and made the season and year four times as long). Everything the books count by the day, the season or the year, read back per minute or in minutes, beside what it was in v140 (a 240 s day, a 360 s season, a 1,440 s year)."""
    async with run.game(412062127, setup=('Normal',)) as pg:
        return await pg.evaluate("""(() => { const m = 60, y = D.year, F = D.flock, R = D.regrow, r = (x) => +x.toPrecision(4);
          return { now: { 'food a person eats a minute': r((D.upkeep / D.day) * m), 'minutes of full strength in a famine': r((D.hunger.days * D.day) / m), 'soil lost a minute worked (‰)': r((1000 * D.soil.loss * m) / y), 'soil won back a minute at rest (‰)': r((1000 * D.soil.rest * m) / D.season), 'store spoiled a minute (‰)': r(-1000 * Math.expm1((Math.log1p(-D.spoil.year) * m) / y)), 'minutes a plague lasts': r((D.health.lasts * D.season) / m), 'dry minutes at the start': r((D.dry * D.day) / m), 'minutes of peace before the hidden age': r((D.peace.years * y) / m), 'minutes of warning of the horde': D.hazards.horde.warn.map((w) => r((w * D.season) / m)).join(' and '), 'minutes a venture is out': r((D.venture.term * y) / m), 'regrowth an hour (fish, bush, dock)': [R.fish.r, R.bush.r, R.bld.r].map((x) => r((x * 3600) / y)).join(', '), 'mutton and wool a culled or shorn sheep an hour': [F.mutton, F.fleece].map((x) => r((x * 3600) / y)).join(', ') },
            was: { 'food a person eats a minute': 3.75, 'minutes of full strength in a famine': 4, 'soil lost a minute worked (‰)': r(200 / 24), 'soil won back a minute at rest (‰)': r(800 / 6), 'store spoiled a minute (‰)': r(-1000 * Math.expm1(Math.log1p(-0.0975) / 24)), 'minutes a plague lasts': 6, 'dry minutes at the start': 6, 'minutes of peace before the hidden age': 24, 'minutes of warning of the horde': '12 and 6', 'minutes a venture is out': 24, 'regrowth an hour (fish, bush, dock)': '1.25, 5, 1.25', 'mutton and wool a culled or shorn sheep an hour': '250, 17.5' } }; })()"""), pg.errors[:2]

async def v141_clock():
    """v141, the clock (Albert, Dec 8 00:27: too much night, too often; seasons slower). The book's day, season and year; then the sun's phase and height read at six moments through one day (the clock is moved there and put back), and the seconds the sun is under the horizon in a day of each season. In v140 a day was 240 s, about 41% of it dark in spring and 63% in winter, and a season 360 s."""
    async with run.game(412062127, setup=('Normal',)) as pg:
        return await pg.evaluate("""(() => { const t0 = K.t, out = { day: D.day, season: D.season, year: D.year, pace: D.nightPace, phase: [], night: [] };
          for (const f of [0, 1 / 3, 2 / 3, 5 / 6]) { K.t = f * D.day; out.phase.push(+dayPhase().toFixed(3)); } K.t = D.day / 3; out.noon = Math.round(sunAlt()); K.t = (5 * D.day) / 6; out.midnight = Math.round(sunAlt());
          for (const at of [0, D.year / 4, D.year / 2, (3 * D.year) / 4]) { let dark = 0; const d0 = Math.floor(at / D.day) * D.day; for (let s = 0; s < D.day; s += 2) { K.t = d0 + s; if (sunAlt() < 0) dark += 2; } out.night.push(Math.round((100 * dark) / D.day)); }
          K.t = t0; return out; })()"""), pg.errors[:2]

V142 = """(() => { const N = fk.N, s = fk.seatOf(0), deep = (k) => H[k] <= -D.wade * D.place.half, land = (k) => H[k] > -D.wade * D.place.half && fk.walkable(k); window.T2 = {}; window.Q2 = {
  ford: () => { let best = null, bd = Infinity; for (let k = N; k < N * N - N; k++) { if (!land(k)) continue; for (const d of [1, N]) { let q = k + d, n = 0; while (n < 12 && deep(q) && !fk.spanAt(q)) { q += d; n++; } const o = d === 1 ? N : 1, open = Array.from({ length: n }, (_, i) => k + d * (i + 1)).every((c) => deep(c + o) && deep(c - o)); if (n >= 3 && n < 12 && land(q) && open) { const [x, y] = fk.tileMid(k), dist = Math.hypot(x - s.bx, y - s.by); if (dist < bd) { bd = dist; best = { a: k, b: q, d, cells: Array.from({ length: n }, (_, i) => k + d * (i + 1)) }; } } } } return best; },
  up: () => { const F = Q2.ford(); T2.F = F; SIDES[0].store.wood = 5000; ECON.spanPlan(F.cells); ECON.lay(0, 'BW5', F.cells); for (const k of F.cells) { const b = fk.spanAt(k); b.done = 1; b.hp = b.hpMax; } fk.walkChanged(); return F; },
  put: (c, n, at) => Array.from({ length: n }, (_, i) => { const u = fk.spawn(c, 0, T2.F.cells[at + (i % 4)], fk.rng); Object.assign(u, { path: null, job: 'hold', goal: u.k, mute: true }); return u; }),
  hurt: () => T2.F.cells.map((k) => fk.spanAt(k)).filter((b) => b && b.hp < b.hpMax).length, upN: () => T2.F.cells.filter((k) => fk.spanned(k)).length, live: (U) => U.filter((u) => u.hp > 0 && !u.under).length }; return 1; })()"""
async def start142(pg):
    J = await start140(pg); await J(V142); return J

async def v142_bridge():
    """v142, the timber bridge (Albert, Dec 7 23:33: 'Build bridge - accurate - historical - scientific - and with all formulas and math'; 23:41: anybody may walk it, and it may be broken under those crossing), at the narrowest water, 3 to 11 tiles across with deep water on both sides of every piece (v149: on the turned grid the nearest crossing ran along a bank, a tile off it), nearest his Town Center on the map of his 306-minute match. Three games. The line's pieces judged as the menu judges them, one of them judged alone, and a piece on land; the line laid and built by his villagers; one of his swordsmen sent across, and a rival's way over. Then a bridge stood finished: what a bay bears by the book, four cataphracts standing on one bay, seven, and twenty-nine. Then one piece killed under a man with another man two pieces on and a third on the bank asking the way across. v141 has no bridge."""
    out = {}; e = []
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = await start142(pg)
        out['lay'] = await J("(() => { const F = Q2.ford(); T2.F = F; if (!F) return null; SIDES[0].store.wood = 5000; const w0 = SIDES[0].store.wood, ij = (k) => [k % fk.N, Math.floor(k / fk.N)]; ECON.spanPlan(F.cells); const fit = F.cells.filter((k) => ECON.canPlace('BW5', ...ij(k))).length; ECON.spanPlan([]); const alone = ECON.canPlace('BW5', ...ij(F.cells[1])), land = ECON.canPlace('BW5', ...ij(F.a)); ECON.spanPlan(F.cells); const r = ECON.lay(0, 'BW5', F.cells); return [F.cells.length, fit, alone, land, r.built, w0 - SIDES[0].store.wood, F.cells.filter((k) => fk.spanned(k)).length, fk.walkable(F.cells[0])]; })()")
        if out['lay']:
            t = None
            for s in range(40):
                await run.step(pg, 5)
                if await J("Q2.upN()") == out['lay'][0]: t = (s + 1) * 5; break
            out['built'] = [t, await J("Q2.upN()")]
            out['walk'] = await J("(() => { const F = T2.F; T2.m = fk.spawn('UM6', 0, F.a, fk.rng); const r = fk.spawn('UM6', 2, F.a, fk.rng), p = fk.go(T2.m, F.b), q = fk.go(r, F.b), n = (u) => (u.path || []).filter((k) => !k.length && fk.spanned(k)).length, a = [p, n(T2.m), q, n(r), fk.walkable(F.cells[0], r)]; units.splice(units.indexOf(r), 1); return a; })()")
            on = False
            for s in range(60):
                await run.step(pg, 0.5); on = on or await J("fk.spanned(T2.m.k)")
                if await J("T2.m.k === T2.F.b"): break
            out['crossed'] = [on] + await J("[T2.m.k === T2.F.b, T2.m.hp > 0]")
        e += pg.errors[:1]
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = await start142(pg)
        out['bay'] = await J("(() => { Q2.up(); const B = D.bridge, L = (B.bay * D.tile) / D.upm, S = (Math.PI * B.d ** 3) / 32, ult = (B.logs * B.mor * S * 8) / L / D.g; return [+L.toFixed(2), Math.round(ult), Math.round(fk.bayKg()), Math.round(fk.bayKg() * B.safe), massOf('UM3'), massOf('UM12')]; })()")
        await J("T2.A = Q2.put('UM3', 4, 1)"); await run.step(pg, 3); a = await J("[Q2.hurt(), Y.said(/creak/i)]")
        await J("T2.B = Q2.put('UM3', 3, 1)"); await run.step(pg, 3); b = await J("[Q2.hurt(), Y.said(/creak/i), Q2.upN()]")
        await J("T2.C = Q2.put('UM3', 22, 1)"); await run.step(pg, 2); c = await J("[T2.F.cells.length - Q2.upN(), Y.said(/fallen/i), 29 - Q2.live([...T2.A, ...T2.B, ...T2.C])]")
        out['load'] = [a, b, c]
        e += pg.errors[:1]
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = await start142(pg)
        out['cut'] = await J("(() => { const F = Q2.up(), k = F.cells[2], u = fk.spawn('UM6', 0, k, fk.rng), v = fk.spawn('UM6', 0, F.cells[4], fk.rng), far = fk.spawn('UM6', 0, F.a, fk.rng), n = () => (far.path || []).filter((q) => !q.length && fk.spanned(q)).length; fk.go(far, F.b); const w0 = n(); WAR.die(fk.spanAt(k), null, 'test'); const p = fk.go(far, F.b); return [w0, u.hp > 0 && !u.under, v.hp > 0 && !v.under, fk.spanned(k), Q2.upN(), F.cells.length, fk.walkable(k, far), n()]; })()")
        e += pg.errors[:1]
    return out, e

V143 = """(() => { window.T3 = { set: (T, wind, snow, snowing) => Object.assign(K, { temp: T, wind, snow, snowing, rain: 0 }), read: (side = 0) => [fk.severity('', side), fk.weatherShare('', side), fk.weatherShare('', side, true)].map((x) => +x.toFixed(3)),
  worst: () => T3.set(Math.min(...D.temps) - D.swing * D.air.mid, D.weather.wind.most * (1 + D.weather.wind.gust), G.snow.full * 2, 1), hard: () => T3.set(-8, -14, 6, 0.8), fair: () => T3.set(15, 0, 0, 0),
  hold: (T) => { T3.keep = [D.temps, D.swing, D.dry]; D.temps = D.temps.map(() => T); D.swing = 0; D.dry = Infinity; K.ahead.length = 0; K.wetHour = false; }, free: () => { [D.temps, D.swing, D.dry] = T3.keep; },
  cell: (q) => document.querySelector(`#panel .cell[data-v="wx|${q}"]`), last: () => [...document.querySelectorAll('#panel .blurb')].at(-1).innerText.replace(/\\n+/g, ' | ') }; return 1; })()"""
async def v143_weather():
    """v143, the weather's bite and the Weather sheet (Albert, Dec 8 00:27 to 00:36). The felt air against the weather service's own example; the severity and the two shares in fair weather, in a hard snowstorm set by hand (-8 °C, a 14 m/s wind, snow lying deep, snow falling at 0.8), with frost alone, and in the worst the climate can make; the same worst with each remedy learned in turn; what the shares multiply (a tree's and a field's rate, a workshop's, a walker's pace); a building going up, timed in fair air and then in a held frost; and the sheet itself, opened from the ribbon."""
    out = {}
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); await J(V143)
        out['felt'] = await J("[fk.feltOf(-17.78, 24.14 / D.weather.perHour), fk.feltOf(12, 10), fk.feltOf(-5, 0.5), fk.worstFelt].map((x) => +x.toFixed(1))")
        out['build'] = await J("""(() => { const h = fk.seatOf(0), code = Object.keys(D.buildTime).filter((c) => fk.B[c] && D.cost[c] && !D.cost[c].stone && !(fk.SH[c].ticks || []).some((t) => ['Line', 'Span', 'Shore', 'Gate'].includes(t)) && fk.B[c][1] <= 3).sort((a, b) => D.buildTime[b] - D.buildTime[a])[0];
          let t = null; for (let r = 4; r < 16 && !t; r++) for (let d = -r; d <= r && !t; d++) if (ECON.canPlace(code, h.i + d, h.j + r)) t = ECON.site(0, code, h.i + d, h.j + r); T3.t = t; T3.V = ECON.villagersOf(0).slice(0, 2); for (const u of T3.V) ECON.buildAt(u, t); return [code, !!t]; })()""")
        for s in range(40):
            await run.step(pg, 1)
            if await J("T3.t.crew >= 2 && T3.t.done > 0"): break
        a0 = await J("T3.t.done"); await run.step(pg, 4); a1 = await J("T3.t.done"); await J("T3.hold(-8)"); await run.step(pg, 0.5); sh = await J("fk.weatherShare('', 0)")
        b0 = await J("T3.t.done"); await run.step(pg, 4); b1 = await J("T3.t.done"); await J("T3.free()"); await run.step(pg, 0.5)
        out['rise'] = [round(a1 - a0, 4), round(b1 - b0, 4), round(sh, 4), await J("T3.t.crew")]
        await J("fk.pause(true)")
        out['fair'] = await J("(T3.fair(), T3.read())"); out['hard'] = await J("(T3.hard(), T3.read())"); out['frost'] = await J("(T3.set(-9.6, 0, 0, 0), T3.read())"); out['worst'] = await J("(T3.worst(), T3.read())")
        out['rates'] = await J("""(() => { const h = fk.seatOf(0), tree = fk.things().find((t) => t.kind === 'tree'), [farm] = fk.bought('Soil'), make = Object.keys(fk.SH).find((c) => (fk.SH[c].ticks || []).includes('Make') && fk.B[c]);
          let f = null, m = null; for (let r = 3; r < 14 && !(f && m); r++) for (let d = -r; d <= r && !(f && m); d++) { if (!f && ECON.canPlace(farm, h.i + d, h.j - r)) { f = ECON.site(0, farm, h.i + d, h.j - r); if (f) f.done = 1; } else if (!m && ECON.canPlace(make, h.i - r, h.j + d)) { m = ECON.site(0, make, h.i - r, h.j + d); if (m) m.done = 1; } }
          const R = (t) => (t ? ECON.rateOf(t, 2) : null), u = fk.units().find((x) => x.side === 2); T3.fair(); const a = [R(tree), R(f), R(m), fk.pace(u)]; T3.hard(); const b = [R(tree), R(f), R(m), fk.pace(u)]; return a.map((x, i) => x && +(b[i] / x).toFixed(3)); })()""")
        # the sheet, in the hard weather: opened from the ribbon, read, and one penalty tapped
        await J("(T3.hard(), K.fds = 6 * D.day, K.gfd = D.groundIce.fdd, MENU.render(true), document.querySelector('.strip .cell[data-v=\"tab|Weather\"]').click(), 1)"); await pg.wait_for_timeout(200); await J("(T3.hard(), MENU.render(true), 1)")
        out['sheet'] = await J("""(() => { const P = document.querySelector('#panel'), rows = [...P.querySelectorAll('.wxr')].map((r) => r.innerText.replace(/\\n+/g, ': ')), cells = [...P.querySelectorAll('.cell[data-v^="wx|"]')];
          return { tab: MENU.S.tab, rows, cells: cells.map((c) => [c.dataset.v.split('|')[1], c.classList.contains('bad'), c.innerText.replace(/\\n+/g, ' ')]), text: T3.last(), ribbon: document.querySelector('.strip .cell[data-v="tab|Weather"] .ln').className }; })()""")
        await J("T3.cell('march').click()"); await pg.wait_for_timeout(150); await J("(T3.hard(), MENU.render(true), 1)"); out['march'] = await J("T3.last()")
        out['cuts'] = await J("""(() => { const out = []; T3.worst(); for (const k of ['chimney', 'warmclothes', 'snowclear']) { fk.learn(0, fk.TK[k]); SIDES[0].techs.add(fk.TK[k]); out.push(T3.read()); } out.push(T3.read(1)); return out; })()""")
        await J("T3.cell('work').click()"); await pg.wait_for_timeout(150); await J("(T3.hard(), MENU.render(true), 1)"); out['held'] = await J("T3.last()")
        await J("(T3.fair(), K.fds = K.gfd = 0, MENU.render(true), 1)"); out['fairSheet'] = await J("""[[...document.querySelectorAll('#panel .cell[data-v^="wx|"]')].filter((c) => c.classList.contains('bad')).length, document.querySelector('.strip .cell[data-v="tab|Weather"] .ln').className.trim()]""")
        return out, pg.errors[:2]

V144 = """(() => { const N = fk.N; window.T4 = { vis: () => [...document.querySelectorAll('[data-v]')].filter((b) => b.offsetParent !== null), tap: (v) => { const b = T4.vis().find((b) => b.dataset.v.startsWith(v)); if (b) b.click(); return !!b; }, text: () => document.querySelector('#panel').innerText.replace(/\\n+/g, ' | '),
  site: (code, dj) => { const h = fk.seatOf(0); for (let r = 4; r < 18; r++) for (let d = -r; d <= r; d++) { const i = h.i + d, j = h.j + dj * r; let wood = 0; for (let y = -3; y < 7; y++) for (let x = -3; x < 7; x++) wood += FOR[(j + y) * N + i + x] ? 1 : 0; if (!wood && ECON.canPlace(code, i, j)) { const t = ECON.site(0, code, i, j); if (t) { t.done = 1; t.hp = t.hpMax; return t; } } } return null; },
  prices: () => D.market.sells.map((y) => +ECON.marketPrice(y, 0).toFixed(4)) }; return 1; })()"""
async def v144_exchange():
    """v144, the exchange (Albert, Dec 7: "Make it exciting - stock market like ... Rowdy. Fun. Engaging. Dynamic. Playful."). One game on the map of his 306-minute match: a Market put up for him on open ground, his store filled. The Market's prices at rest beside the going price the caravans use; the same prices under a failed harvest and in the worst frost; the sheet opened from the Market's card; a lot sold and ten lots sold from it; what the crier says after; a venture sent before and after the age that allows it; the coin debased with and without a Mint."""
    out = {}
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); await J(V143); await J(V144)
        out['rest'] = await J("""(() => { const [mk] = fk.bought('Trade'); T4.m = T4.site(mk, -1); Object.assign(SIDES[0].store, { food: 5000, wood: 5000, stone: 3000, iron: 2000, gold: 1000, cloth: 200, beer: 200 }); return { market: !!T4.m, prices: T4.prices(), going: D.market.sells.map((y) => +ECON.goingPrice(y, 0).toFixed(4)), size: D.mood.size }; })()""")
        await J("fk.pause(true)")
        out['world'] = await J("""(() => { const P = (y) => +ECON.moods(y)[T4.k] ?.toFixed(3) || null, all = (k) => { T4.k = k; return D.market.sells.map(P); }; ECON.setHarvest(0); const failed = all('harvest'); ECON.setHarvest(1); const poor = all('harvest'); ECON.setHarvest(D.harvest.length - 1); const good = all('harvest'); T3.worst(); const frost = all('frost'), capped = +ECON.marketPrice('wood', 0).toFixed(3); T3.fair(); const fair = all('frost'); return { failed, poor, good, frost, fair, capped, going: D.market.sells.map((y) => +ECON.goingPrice(y, 0).toFixed(4)) }; })()""")
        await J("fk.pause(false)")
        for _ in range(4): await run.step(pg, 10)
        out['moved'] = await J("T4.prices()")
        await J("(() => { MENU.S.subject = T4.m; MENU.render(true); return 1; })()"); rows = "T4.vis().filter((b) => /^(exchange|sell|buy|train)\\|/.test(b.dataset.v)).map((b) => b.dataset.v.split('|')[0])"; out['card'] = [await J(rows)]
        for tab in ('Sell', 'Buy'): await J(f"T4.tap('ctab|{tab}')"); await pg.wait_for_timeout(150); out['card'].append(await J(rows))
        await J("T4.tap('exchange')"); await pg.wait_for_timeout(200)
        out['sheet'] = await J("""(() => { const C = [...document.querySelectorAll('#panel .cell[data-v^="xw|"]')]; return { tab: MENU.S.tab, wares: C.map((c) => c.dataset.v.split('|')[1]), marks: C.map((c) => c.innerText.replace(/\\n+/g, ' ')), verbs: [...document.querySelectorAll('#panel [data-v]')].map((b) => b.dataset.v.split('|').slice(0, 2).join(' ')).filter((v) => !v.startsWith('xw') && !/^(mback|book|close|back)/.test(v)), spark: !!document.querySelector('#panel .spark polyline') }; })()""")
        await J("T4.tap('xw|wood')"); await pg.wait_for_timeout(150); out['wood'] = await J("T4.text()")
        out['lot'] = await J("""(() => { const s = SIDES[0].store, w0 = s.wood, g0 = s.gold, pay = ECON.sellPrice(0, 'wood'), p0 = ECON.marketPrice('wood', 0); T4.tap('sell|wood'); return [Math.round(w0 - s.wood), s.gold - g0, pay, ECON.marketPrice('wood', 0) < p0]; })()""")
        out['bulk'] = await J("""(() => { const s = SIDES[0].store, w0 = s.wood, g0 = s.gold, pay = ECON.bulkPay(0, 'wood'); T4.tap('sellK|wood'); return [Math.round(w0 - s.wood), s.gold - g0, pay, +ECON.marketPrice('wood', 0).toFixed(3), D.price.floor]; })()""")
        for _ in range(3): await run.step(pg, 10)
        await J("MENU.render(true)"); out['crier'] = await J("document.querySelector('#panel .blurb').innerText")
        out['venture'] = await J("""(() => { const s = SIDES[0], g0 = s.store.gold, m0 = MENU.mail.length; s.age = D.venture.age - 1; MENU.render(true); const early = T4.tap('venture|100'), n0 = s.ventures.length; s.age = D.venture.age; MENU.render(true); T4.tap('venture|100'); MENU.render(true); return [n0, s.ventures.length, g0 - s.store.gold, Math.round(s.ventures[0].due - ECON.time()), /1 out, the next home in 2[34]:/.test(T4.text()), MENU.mail[0].text]; })()""")
        out['coin'] = await J("""(async () => { const s = SIDES[0], g0 = s.store.gold, sell0 = ECON.sellPrice(0, 'stone'), buy0 = ECON.buyPrice(0, 'stone'); T4.tap('debase'); const none = [!!s.debased, s.store.gold - g0]; const mint = Object.keys(D.makes).find((c) => D.makes[c].gold); T4.mint = mint && T4.site(mint, 1); MENU.render(true); T4.tap('debase'); MENU.render(true); const armed = [!!s.debased, s.store.gold - g0, /Sure\\? Tap again/.test(T4.text())]; await new Promise((ok) => setTimeout(ok, D.touch.dbl + 40)); T4.tap('debase'); MENU.render(true); return { none, armed, mint: !!T4.mint, debased: !!s.debased, gold: s.store.gold - g0, sell: [sell0, ECON.sellPrice(0, 'stone')], buy: [buy0, ECON.buyPrice(0, 'stone')], says: /debased, every price/.test(T4.text()) }; })()""")
        return out, pg.errors[:2]

async def v145_log():
    """v145, what his Dec 8 log showed. Forty rounds of two attack notices told in turn a second apart, then one more after a quiet minute, read back from the log's news; the frame parts the loop keeps and the log's slowParts; and the ribbon's food while more is eaten than comes in, with a full store and with an empty one."""
    async with run.game(412062127, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); out = {}
        out['news'] = await J("""(() => { const say = (t) => fk.fire('say', t, { grp: 'war', quiet: true }), n0 = JSON.parse(MENU.logText()).news.length, t0 = K.t; for (let i = 0; i < 40; i++) { K.t += 1; say('Your archer is attacked at F26.'); say('Your siege tower is attacked at F25.'); } K.t += 60; say('Your archer is attacked at F26.'); const N = JSON.parse(MENU.logText()).news.slice(n0); K.t = t0; return N.map((x) => [x[1], x[2] || 1]); })()""")
        await run.step(pg, 3)
        out['parts'] = await J("""(() => { const P = fk.frameParts(), L = JSON.parse(MENU.logText()); return [Object.keys(P).sort().join(), Object.values(P).every((v) => typeof v === 'number' && v >= 0), 'slowParts' in L, Object.values(L.slowParts).every((v) => Array.isArray(v) && v.length === 3), Object.keys(L.slowParts).join() === Object.keys(L.slowest).join()]; })()""")
        cls = "document.querySelector('.strip .cell[data-v=\"tab|Stores\"] .ln').className.trim()"
        out['start'] = await J(f"(MENU.render(true), {cls})"); await run.step(pg, 70)
        out['fed'] = await J(f"(SIDES[0].rate.food = 10000, SIDES[0].store.food = 5000, MENU.render(true), [{cls}, ECON.netOf(0, 'food') >= 0])")
        out['short'] = await J(f"(SIDES[0].rate.food = 0, MENU.render(true), [{cls}, Math.round(ECON.netOf(0, 'food')), Math.round(SIDES[0].store.food)])")
        out['empty'] = await J(f"(SIDES[0].store.food = 1, MENU.render(true), [{cls}])")
        return out, pg.errors[:2]

async def v146_deal():
    """v146, the computers deal at the Market (Albert, Dec 8 07:07: "Yes - fair is for everyone"). A Normal match with the computers playing. Red is given a Market, 5,000 wood, 3,000 stone, food enough and no gold; green a Market, no food and 3,000 gold; white no Market and the same glut as red. Two minutes on: what each holds, the trades told, and what his exchange says of wood."""
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await run.step(pg, 2)
        out = {'set': await J("""(() => { const N = fk.N, [mk] = fk.bought('Trade'), site = (p) => { const h = fk.seatOf(p); for (let r = 4; r < 18; r++) for (let d = -r; d <= r; d++) for (const s of [1, -1]) { const i = h.i + d, j = h.j + s * r; if (ECON.canPlace(mk, i, j, p)) { const t = ECON.site(p, mk, i, j); if (t) { t.done = 1; t.hp = t.hpMax; return true; } } } return false; };
          window.T6 = { deals: [] }; fk.on('traded', (side, y, how) => T6.deals.push([side, y, how])); const [me, red, green, white] = D.players, ok = [site(me), site(red), site(green)];
          Object.assign(SIDES[red].store, { wood: 5000, stone: 3000, food: 2000, gold: 0 }); Object.assign(SIDES[green].store, { food: 0, gold: 3000 }); Object.assign(SIDES[white].store, { wood: 5000, stone: 3000, food: 2000, gold: 0 }); T6.w0 = ECON.marketPrice('wood', me); return ok; })()""")}
        for _ in range(12): await run.step(pg, 10)
        out['after'] = await J("""(() => { const [me, red, green, white] = D.players, by = (p, how) => T6.deals.filter((d) => d[0] === p && d[2] === how); return { red: [by(red, 'sells').length, by(red, 'buys').length, [...new Set(by(red, 'sells').map((d) => d[1]))].sort()], green: [by(green, 'buys').length, [...new Set(by(green, 'buys').map((d) => d[1]))]], white: T6.deals.filter((d) => d[0] === white).length, mine: T6.deals.filter((d) => d[0] === me).length, wood: [+T6.w0.toFixed(3), +ECON.marketPrice('wood', me).toFixed(3)] }; })()""")
        out['sheet'] = await J("""(() => { MENU.S.tab = 'Exchange'; MENU.S.xw = 'wood'; MENU.render(true); const B = [...document.querySelectorAll('#panel .blurb')].map((b) => b.innerText); return [B[0], B.find((t) => t.startsWith('Wood stands')) || '']; })()""")
        return out, pg.errors[:2]

BOAT_SITE = """(side) => { fk.fog(false); const N = fk.N, n = fk.B.BCT2[1], h = fk.seatOf(side), C = [];
      for (let j = 10; j < N - 10; j += 2) for (let i = 10; i < N - 10; i += 2) { let ok = true; for (let y = j; y < j + n && ok; y++) for (let x = i; x < i + n && ok; x++) { const k = y * N + x; if (!(H[k] > 0) || OCC[k] || RUN[k] || LAKER[k]) ok = false; } if (!ok) continue; let sea = 0; for (let y = j - 3; y < j + n + 3; y++) for (let x = i - 3; x < i + n + 3; x++) { const k = y * N + x; if (afloat(k) && H[k] < -2 * D.upm) sea++; } if (sea < 6) continue; const [bx, by] = fk.toBoard((i + n / 2) * D.tile, (j + n / 2) * D.tile); C.push([Math.hypot(bx - h.bx, by - h.by), i, j]); }
      SIDES[side].store.wood += 2000; let b = null; for (const [, i, j] of C.sort((p, q) => p[0] - q[0])) { b = ECON.plan(side, 'BCT2', i, j); if (b) break; } if (!b) return null; b.done = 1; b.hp = b.hpMax; (window.DKS = window.DKS || {})[side] = b; return [b.i, b.j, b.amount == null ? 0 : Math.round(b.amount)]; }"""
async def v187_sea():
    """v187 (Albert, Dec 15, N677: "make it scrollable or give them a hard limit boundary"; D489; E2973, E2974). On the kept seed's map. The sea: how far past the board's edge the farthest tile lies that floats a boat, how many tiles of deep water beyond that float none, and whether the sea off the middle of each of the four sides is one water. A Dock of his, and a war boat set a hundred past the board's western edge and sent, by the order a tap gives, at a tile four hundred past it: whether that tile floats a boat, and ninety seconds on how far past the edge the boat lies and how far from the tile. The camera at its closest zoom, pushed as far as it goes toward the boat and toward the farthest a boat may lie off each side: how much screen is left beyond a ferry's ring there. The catch (E2980): the tiles of the sea a boat may sail, the tiles beyond the limit, how many of those are deep water; then one fishing boat set to a cast at sea with its effort made a hundredfold: the share of a full catch the game gives, against the share worked out over all the sea and over the sailed water alone."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); o = {}
        o['sea'] = await J("""(() => { const N = fk.N, B0 = FK.B0, B1 = FK.B1, MID = FK.MID, out = (k) => { const [x, y] = fk.tileMid(k); return Math.max(B0 - x, x - B1, B0 - y, y - B1); }; window.OUT = out; const dr = D.boat.draft * D.upm; let far = -Infinity, dry = 0; for (let k = 0; k < N * N; k++) { if (mayFloat(k)) far = Math.max(far, out(k)); else if (H[k] <= -dr && out(k) > 0) dry++; }
          const W = FK.waters(), at = (x, y) => W[fk.tileAt(x, y)], S = [at(B0 - 200, MID), at(B1 + 200, MID), at(MID, B0 - 200), at(MID, B1 + 200)]; return [Math.round(far), dry, S.every((w) => w > 0 && w === S[0]), D.sea.sail, D.sea.show]; })()""")
        o['dock'] = await J(BOAT_SITE, 0)
        o['sent'] = await J("""(() => { SIDES[0].age = Math.max(SIDES[0].age, 1); const u = ECON.spawnBy(DKS[0], 'UB2'), B0 = FK.B0, MID = FK.MID; window.WB = u; const k0 = fk.tileAt(B0 - 100, MID), [x, y] = fk.tileMid(k0); u.bx = x; u.by = y; fk.place(u); Object.assign(u, { job: 'hold', goal: k0, path: null, target: null }); const q = fk.tileAt(B0 - 400, MID); window.FARQ = q; fk.pause(false); WAR.order([u], null, q); return [afloat(u.k, u), Math.round(OUT(u.k)), Math.round(OUT(q)), mayFloat(q), !!u.path]; })()""")
        await J("fk.pause(true)"); await run.step(pg, 90)
        o['lies'] = await J("[Math.round(OUT(WB.k)), !!WB.path, afloat(WB.k, WB), Math.round(Math.hypot(fk.tileMid(FARQ)[0] - WB.bx, fk.tileMid(FARQ)[1] - WB.by) / D.tile)]")
        o['cam'] = await J("""(() => { const u = WB, z = FK.zmax(), [cw, ch] = FK.size(), ring = D.dress.ring.ferry, B0 = FK.B0, B1 = FK.B1, MID = FK.MID, R = D.sea.sail, top = document.querySelector('.topbar')?.getBoundingClientRect().bottom ?? 0; MENU.S.tab = null; fk.select(null); MENU.render(true);
          const push = (bx, by, dx, dy) => { const [vx, vy] = FK.toView(bx, by, 0); fk.cam.z = z; fk.cam.x = vx + dx * 1e5; fk.cam.y = vy + dy * 1e5; FK.keepOn(); const [sx, sy] = fk.toScreen(vx, vy); return [Math.round(sx), Math.round(sy)]; };
          const P = { boat: push(u.bx, u.by, -1, 0), west: push(B0 - R, MID, -1, 0), east: push(B1 + R, MID, 1, 0), north: push(MID, B0 - R, 0, -1), south: push(MID, B1 + R, 0, 1) }, rx = Math.round(ring * z), ry = Math.round(ring * z * FK.TILT);
          return { z: +z.toFixed(2), ring: [rx, ry], room: [P.boat[0] - rx, P.west[0] - rx, cw - P.east[0] - rx, P.north[1] - top - ry, ch - P.south[1] - ry] }; })()""")
        o['catch'] = await J("""(() => { const W = FK.waters(), [sea, far] = FK.farSea(W), dr = D.boat.draft * D.upm; let near = 0, deep = 0; for (let k = 0; k < W.length; k++) { if (W[k] === sea) near++; if (!mayFloat(k) && H[k] <= -dr && OUT(k) > D.sea.sail - D.tile) deep++; }
          const u = ECON.spawnBy(DKS[0], 'UB1'), k = fk.tileAt(FK.B0 - 100, FK.MID), c = ECON.castAt(k); u.target = c; u.job = 'gather'; const CT = D.catch, F = CT.farm, S = CT.shore, n = fk.B[F.plot][1], E0 = (S.twice * S.effort * ((F.bushels * (1 - F.seed)) / F.acre) * F.haAcre) / S.hours / (n * n), net = D.boat.net; D.boat.net = net * 100; ECON.pressNow();
          const got = ECON.press(k, 0), e = D.boat.crew * D.boat.net, floor = S.heavy.line / S.light.line, want = Math.max(floor, 1 - e / (E0 * (near + far))), cut = Math.max(floor, 1 - e / (E0 * near)); D.boat.net = net; ECON.pressNow(); u.target = null; u.job = 'wait'; return [near, far, deep, +got.toFixed(4), +want.toFixed(4), +cut.toFixed(4)]; })()""")
        return o, pg.errors[:2]
V187_TICK = """(() => { const S = T7.stat; for (const u of Q7.live(T7.MY)) { if (!(u.hitBy && fk.K.t - u.hitT < D.scan && u.hitBy.hp > 0)) continue; S.hit++; if (!((u.job === 'fight' && u.target) || u.pass)) S.passive++; } })()"""
async def v187_hold():
    """v187 (Albert, Dec 15, N677: "Held men should kill everything in reach ... held men just getting killed if they were going to a position and the enemy beat them to the spot they just allowed themselves to get killed"; E2972), on the map of his 306-minute match. Twelve swordsmen of his sent thirty tiles to a spot where eight rival archers stand, on hold and then not held: seventy seconds on, how many archers and how many of his are left, and how many times one of his, struck within the last half second, neither had a target nor struck in passing. Then at rest: eight held archers with four rival swordsmen standing seven tiles off who strike nobody, and eight held archers with a rival House raised some eight tiles off: twenty seconds on, what the four and the House have left, and how far any archer has moved."""
    out = {}
    for name, held in (('held', True), ('free', False)):
        async with run.game(412062127, setup=('Normal',)) as pg:
            J = await start137(pg)
            await J("(() => { T7.MY = Y.mk('UM6', 0, 6, -14, 12); %s T7.GO = Y.at(6, -44); T7.F = Q7.ring('UM2', 2, T7.GO, 8); Q5.still(T7.F); T7.stat = { hit: 0, passive: 0 }; WAR.order(T7.MY, null, T7.GO); return 1; })()" % ('WAR.hold(T7.MY);' if held else ''))
            for _ in range(350): await run.step(pg, 0.2); await J(V187_TICK)
            out[name] = await J("[Q7.live(T7.F).length, Q7.live(T7.MY).length, T7.stat.passive, T7.stat.hit, Q7.live(T7.MY).filter((u) => u.stand).length]")
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.MY = Y.mk('UM2', 0, 6, -14, 8); WAR.hold(T7.MY); T7.AT = T7.MY.map((u) => [u.bx, u.by]); T7.F = Y.mk('UM6', 2, 6, -21, 4); Q5.still(T7.F); Q5.mute(T7.F); T7.H0 = T7.F.reduce((a, f) => a + f.hp, 0); return 1; })()"); await run.step(pg, 20)
        out['men'] = await J("[T7.H0, T7.F.reduce((a, f) => a + Math.max(0, f.hp), 0), Q7.live(T7.MY).every((u) => u.stand), +Math.max(...Q7.live(T7.MY).map((u) => Math.hypot(u.bx - T7.AT[T7.MY.indexOf(u)][0], u.by - T7.AT[T7.MY.indexOf(u)][1]) / D.tile)).toFixed(1)]")
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        out['bld'] = await J("(() => { const HC = Object.keys(fk.SH).find((c) => fk.SH[c].name === 'House'), N = fk.N, k0 = Y.at(6, -22), i0 = k0 % N, j0 = Math.floor(k0 / N); let t = null; for (let r = 0; r < 12 && !t; r++) for (let d = -r; d <= r && !t; d++) for (const [i, j] of [[i0 + d, j0 - r], [i0 + d, j0 + r], [i0 - r, j0 + d], [i0 + r, j0 + d]]) if (!t && ECON.canPlace(HC, i, j)) { t = ECON.site(2, HC, i, j); t.done = 1; } T7.B = t; T7.MY = Y.mk('UM2', 0, 6, -14, 8); WAR.hold(T7.MY); T7.AT = T7.MY.map((u) => [u.bx, u.by]); return t ? [Math.round(t.hp), +Math.max(...T7.MY.map((u) => fk.dist(u, t) / D.tile)).toFixed(1), WAR.stat(T7.MY[0]).rng] : null; })()"); await run.step(pg, 20)
        out['bld'] = (out['bld'] or [None]) + await J("[T7.B ? Math.round(T7.B.hp) : null, Q7.live(T7.MY).length, +Math.max(...Q7.live(T7.MY).map((u) => Math.hypot(u.bx - T7.AT[T7.MY.indexOf(u)][0], u.by - T7.AT[T7.MY.indexOf(u)][1]) / D.tile)).toFixed(1)]")
    return out, pg.errors[:2]
async def v190_line():
    """v190 (Albert, Dec 16, N680: "It's missing the black outlines. That's the issue"; "The outline bolder. Whatever is cream color - lighten it. You have to establish more contrast and cleaner outlines"; "Build"; E2989, E2990). On the kept seed's map. A House's picture and a Villager's standing picture, each at the largest size and at a far one: the canvas against the bare picture (the keyline's margin), how much of its rim is ink, how much of it is neither clear nor solid, and the pixels to a unit of every picture in the book against the most the screen shows."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        return await pg.evaluate("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); await wait(300); const o = {}, HC = Object.keys(FK.B).find((c) => FK.B[c][3] === 'house');
  const read = (k, pic, lev, line) => { const d = k.getContext('2d').getImageData(0, 0, k.width, k.height).data, W = k.width, H = k.height, A = (x, y) => (x < 0 || y < 0 || x >= W || y >= H ? 0 : d[(y * W + x) * 4 + 3]); let rim = 0, ink = 0, soft = 0, solid = 0;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const a = A(x, y), i = (y * W + x) * 4; if (a > 235) { solid++; if (A(x - 1, y) < 20 || A(x + 1, y) < 20 || A(x, y - 1) < 20 || A(x, y + 1) < 20 || A(x - 2, y) < 20 || A(x + 2, y) < 20 || A(x, y - 2) < 20 || A(x, y + 2) < 20) { rim++; if (d[i] + d[i + 1] + d[i + 2] < 150) ink++; } } else if (a >= 20) soft++; }
    const w0 = Math.ceil(pic.img.naturalWidth / 2 ** lev), pad = Math.ceil((lev < PX.mips - 1 ? PX.line : 1) * Math.max(1, w0 / line)) + 1; return { size: [k.width, w0, pad, k.pad], q: k.q, rim, ink, soft, solid }; };
  o.house = [read(bldSprite(HC, C.blue, 9, 0, 0, true, 0), PIC.house.looks[0], 0, DEPTH.line.building), read(bldSprite(HC, C.blue, 0.3, 0, 0, true, 0), PIC.house.looks[0], 2, DEPTH.line.building)]; /* v193: a House has two looks; asked for with no look it is the first */
  const V = PIC.vil.poses.stand; o.vil = [read(picOf(V, 9, PIC.vil.q, fk.SIDES[0].col), V, 0, DEPTH.line.figure), read(picOf(V, 0.3, PIC.vil.q, fk.SIDES[0].col), V, 2, DEPTH.line.figure)];
  o.q = [PX.q, PX.fig, D.sharp, dpr, Object.keys(PIC).filter((k) => PIC[k].poses && !PIC[k].find && !PIC[k].tree /* v193: a tree's pixels are to its own unit, checked in v193's test */ && PIC[k].q !== PX.q)]; return o; })()"""), pg.errors[:2]
async def v189_units():
    """v189 (Albert, Dec 16, N679: "Ok build it let's see what happens. The art is nice."; E2985, E2987, E2988). On the kept seed's map. The unit pictures in the Pictures book against the game: every look with pictures belongs to a unit, has four poses that have been read, and is what unitSprite gives for a unit of that look standing, walking, running at a foe and striking; which looks have none; a look with blue paint in the player's colour against a rival's, and a look with none; a Villager at work; a fallen man's picture; and the room for repainted pictures: every pose of every look asked for in all four sides' colours at the largest size, the pixels held then, and a first-made one asked for again."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        return await pg.evaluate("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); await wait(300);
  const o = {}, t = fk.seatOf(0), looks = Object.keys(PIC).filter((k) => PIC[k].poses && !PIC[k].find /* v192: a find's picture is no unit's look */ && !PIC[k].tree && !PIC[k].prop && !PIC[k].of /* v193: nor a tree's, a prop's, or the look of a rank or a job */), codes = Object.keys(U), by = (lk) => codes.find((c) => U[c][1] === lk), all = [...new Set(codes.map((c) => U[c][1]))], names = ['stand', 'walk', 'charge', 'strike'];
  o.looks = looks.length; o.noCode = looks.filter((lk) => !by(lk)); o.unread = looks.filter((lk) => names.some((p) => !PIC[lk].poses[p] || !PIC[lk].poses[p].img.complete || !PIC[lk].poses[p].img.naturalWidth)); o.drawn = all.filter((lk) => !PIC[lk]).sort();
  const was = fk.paused && fk.paused(), bad = []; let n = 0; const tone = (cv) => { const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let b = 0, r = 0, g = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 128) { if (d[i + 2] > d[i] * PX.tint[0] && d[i + 2] > d[i + 1] * PX.tint[0]) b++; else if (d[i] > d[i + 2] * 1.4 && d[i] > d[i + 1] * 1.4) r++; else if (d[i + 1] > d[i] * 1.2 && d[i + 1] > d[i + 2] * 1.2) g++; } return [b, r, g]; };
  o.sided = []; o.plain = []; const mid = (cv) => { const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data, g = []; let n = 0, pur = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 128) { n++; if (d[i + 2] > d[i] * PX.tint[0] && d[i + 2] > d[i + 1] * PX.tint[0]) { g.push(d[i + 1]); if (d[i] > d[i + 1] * 1.3) pur++; } } g.sort((a, b) => a - b); return [n, g.length, g.length ? g[g.length >> 1] : 0, pur]; };
  for (const lk of looks) { const c = by(lk), a = fk.spawn(c, 0, fk.tileAt(t.bx + 90, t.by + 90), fk.rng), b = fk.spawn(c, 2, fk.tileAt(t.bx + 110, t.by + 90), fk.rng); if (!a || !b) { bad.push([lk, 'no unit']); continue; } a.mute = b.mute = true; a.alt = b.alt = false; /* v193: every other Villager born is the woman; these two are the man */ const P = PIC[lk].poses, q = PIC[lk].q || PX.fig;
    const sa = unitSprite(a, 2), st = gait(c).stride; a.mps = 1; a.walked = st * 0.3; const wk = unitSprite(a, 2); a.target = b; const ch = unitSprite(a, 2); a.target = null; a.mps = 0; a.walked = 0; fk.pause(false); HIT.set(a, K.t); const sk = unitSprite(a, 2); HIT.delete(a); fk.pause(was);
    const want = names.map((p) => picOf(P[p], 2, q, !PIC[lk].plain && fk.SIDES[0].col /* v191: a plain look is never repainted */)), got = [sa, wk, ch, sk]; if (got.some((cv, i) => cv !== want[i])) bad.push([lk, got.map((cv, i) => cv === want[i])]); else n++;
    const sb = unitSprite(b, 2), ta = tone(sa), tb = tone(sb); (PIC[lk].plain ? o.plain : o.sided).push([lk, ta, tb, sa === sb, mid(sa)]); /* v191: plain is what the book marks, not what has no blue */ a.gone = b.gone = true; fk.remove ? (fk.remove(a), fk.remove(b)) : null; }
  o.posed = n; o.bad = bad;
  const vc = by('vil'), v = fk.spawn(vc, 0, fk.tileAt(t.bx + 90, t.by + 110), fk.rng); v.mute = true; v.alt = false; v.tool = 0; const VP = PIC.vil.poses, q = PIC.vil.q, seen = new Set(); for (let i = 0; i < 4; i++) { v.t = i * D.beat + D.beat / 2; seen.add(unitSprite(v, 2)); } v.tool = null;
  o.work = [seen.size, seen.has(picOf(VP.stand, 2, q, fk.SIDES[0].col)), seen.has(picOf(VP.strike, 2, q, fk.SIDES[0].col))];
  o.lying = [lying(v, 2) === picOf(VP.stand, 2, q, fk.SIDES[0].col), (() => { const u = fk.spawn(by('robber'), -1, fk.tileAt(t.bx + 130, t.by + 110), fk.rng); return !!u && lying(u, 2) === picOf(PIC.robber.poses.stand, 2, PIC.robber.q, false) && lying(u, 2) === unitSprite(u, 2); })() /* v191: no look is drawn any more; a plain look falls as its own unpainted picture */];
  const first = picOf(PIC[looks[0]].poses.stand, 2, PIC[looks[0]].q || PX.fig, fk.SIDES[1].col); let most = 0, sum = 0; for (const sd of fk.SIDES) for (const lk of looks) for (const p of names) { const cv = picOf(PIC[lk].poses[p], 2, PIC[lk].q || PX.fig, sd.col); sum += cv.width * cv.height; most = Math.max(most, TINTPX); }
  const again = picOf(PIC[looks[0]].poses.stand, 2, PIC[looks[0]].q || PX.fig, fk.SIDES[1].col); let held = 0; for (const M of TINT.keys()) M.forEach((cv) => { held += cv.width * cv.height; });
  o.room = [PX.room, most, TINTPX, held, sum, again !== first, again.width === first.width, TINT.size];
  return o; })()"""), pg.errors[:2]
async def v192_finds():
    """v192 (Albert, Dec 16, N682: "I'd do berries and finds first"; E2992). On the kept seed's map. The find pictures in the Pictures book against the game: each has been read; the berry bush, the three outcrops and a carcass are given their picture as their sprite, with a dark line round it, and a tree is not; each such picture's height against the height of the drawing it replaced; the ruins, cemetery, campfire, treasure, bear den and fallen star each paint their one picture and nothing else, and paint the old drawing when the picture is taken away."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        return await pg.evaluate("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); await wait(200);
  const keys = Object.keys(PIC).filter((k) => PIC[k].find), o = { finds: keys.map((k) => k.slice(PX.find.length)).sort(), unread: keys.filter((k) => !(PIC[k].poses.stand.img.complete && PIC[k].poses.stand.img.naturalWidth)) };
  const nodes = ['bush', 'stone', 'gold', 'iron', 'meat'], without = (k, f) => { const key = PX.find + k, hold = PIC[key]; delete PIC[key]; try { return f(); } finally { PIC[key] = hold; } };
  o.node = nodes.map((k) => { const c = nodeSprite(k, 0, 2), was = without(k, () => nodeSprite(k, 0, 2)); return [k, c === findPic(k, 2), c !== was, +(artHigh(nodeSprite(k, 0, 1 / dpr)) / without(k, () => artHigh(nodeSprite(k, 0, 1 / dpr)))).toFixed(3)]; });
  o.tree = [findPic('tree', 2) === null, !!nodeSprite('tree', 0, 2)];
  const rim = (c) => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, W = c.width, H = c.height, A = (x, y) => (x < 0 || y < 0 || x >= W || y >= H ? 0 : d[(y * W + x) * 4 + 3]); let n = 0, ink = 0; for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (A(x, y) > 235 && (A(x - 2, y) < 20 || A(x + 2, y) < 20 || A(x, y - 2) < 20 || A(x, y + 2) < 20)) { n++; const i = (y * W + x) * 4; if (d[i] + d[i + 1] + d[i + 2] < 150) ink++; } return [n, ink]; };
  o.rim = keys.map((k) => [k.slice(PX.find.length), ...rim(findPic(k.slice(PX.find.length), 4))]);
  const di = ctx.drawImage, calls = []; let other = 0; ctx.drawImage = function (c) { calls.push(c); return di.apply(this, arguments); }; const names = ['fill', 'stroke', 'fillRect'], olds = names.map((n) => ctx[n]); names.forEach((n, i) => { ctx[n] = function () { other++; return olds[i].apply(this, arguments); }; });
  try { o.gift = ['ruins', 'cemetery', 'campfire', 'treasure', 'den', 'star'].map((k) => { calls.length = 0; other = 0; GIFT[k](200, 200, 2, { k: 1, i: 1 }, 2); const one = calls.length === 1 && calls[0] === findPic(k, 2) && other === 0; calls.length = 0; other = 0; without(k, () => GIFT[k](200, 200, 2, { k: 1, i: 1 }, 2)); return [k, one, calls.length === 0 && other > 0]; }); }
  finally { ctx.drawImage = di; names.forEach((n, i) => { ctx[n] = olds[i]; }); }
  return o; })()"""), pg.errors[:2]
async def v193_looks():
    """v193 (Albert, Dec 17, N683: "The ages should advance the buildings.. the tech advances the units from level one to their final level"; "I want one build but with walls too. Also I want to make sure the names are consistent"; E2993 to E3003). On the kept seed's map. The Pictures book: how many of each kind, all read. A building's look by its side's age (every building with two looks, a House as drawn, the Tower through its four); a Farm's by the season, a Tree farm's by its wood, a Pasture's by its flock; four Wall pieces laid as a T and the look each takes; a joined piece's picture against a House's for the outline. Traps, the trade stop, the fishing spot, a Lumber camp's pile and an elite unit's pennant, each drawn with every drawing call counted. Six lines of soldier taught their ranks one at a time: the look and the name at each step, and the picture given. A man and a woman Villager put to each kind of work: the look held. Trees: every kind's pictures read; an Oak and the first evergreen moved through the year and through the snow looks, and felled; each kind's summer picture against the drawn tree's height. Names: the Barracks card's title and its train buttons, a soldier's own card, every Build and train cell measured for a name cut off, and the short names searched for two units shown alike."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        return await pg.evaluate("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); await wait(400); const o = {}, S0 = SIDES[0], col = S0.col, h = fk.seatOf(0), N = fk.N, k0 = fk.tileAt(h.bx, h.by), i0 = k0 % N, j0 = Math.floor(k0 / N);
  const keyOf = (X) => Object.keys(PIC).find((k) => PIC[k] === X), K0 = { find: [], tree: [], prop: [], of: [], unit: [], bld: [] }; for (const [k, P] of Object.entries(PIC)) (P.find ? K0.find : P.tree ? K0.tree : P.prop ? K0.prop : P.of ? K0.of : P.poses ? K0.unit : K0.bld).push(k);
  const all = Object.values(PIC).flatMap(picsOf); o.book = [Object.keys(PIC).length, K0.bld.length, K0.unit.length, K0.of.length, K0.find.length, K0.tree.length, K0.prop.length, all.length, all.filter((x) => x.img.complete && x.img.naturalWidth).length];
  const codes = Object.keys(FK.B), by = (lk) => codes.find((c) => FK.B[c][3] === lk), age0 = S0.age, aged = K0.bld.filter((k) => PIC[k].by === 'age' && PIC[k].looks.length === 2), is = (lk, t, i) => lookOf(Object.assign({ code: by(lk), side: 0 }, t)) === PIC[lk].looks[i];
  S0.age = PX.late - 1; const early = aged.filter((lk) => is(lk, {}, 0)).length, H = { code: by('house'), side: 0, col }, he = bldOf(H, 2) === picOf(PIC.house.looks[0], 2, PX.q); S0.age = PX.late; const late = aged.filter((lk) => is(lk, {}, 1)).length, hl = bldOf(H, 2) === picOf(PIC.house.looks[1], 2, PX.q); o.age = [aged.sort(), early, late, he, hl, D.ages[PX.late]];
  const TW = { code: by('tower'), side: 0 }, tix = () => PIC.tower.looks.indexOf(lookOf(TW)), steps = []; S0.age = PX.late - 1; steps.push(tix()); S0.age = PX.late; steps.push(tix()); fk.learn(0, fk.TK.greattower); steps.push(tix()); fk.learn(0, fk.TK.guntower); steps.push(tix()); o.tower = steps; S0.age = age0;
  o.level = [is('farm', {}, season()), new Set(PIC.farm.looks.map((L) => L.src)).size, is('treefarm', { amount: 5 }, 0), is('treefarm', { amount: 0 }, 1), [0, 5, 12].every((n) => is('pasture', { sheep: n }, n)), PIC.pasture.looks.length];
  const WC = by('wall'), tryAt = (i, j) => { const made = []; for (const [a, b] of [[0, 0], [1, 0], [2, 0], [1, 1]]) { const t = fk.build(WC, i + a, j + b, col); if (!t) { made.forEach((x) => fk.vanish(x)); return null; } t.done = 1; t.side = 0; made.push(t); } return made; };
  let WL = null; for (let r = 6; r < 40 && !WL; r++) for (let d = -r; d <= r && !WL; d++) for (const [i, j] of [[i0 + d, j0 - r], [i0 + d, j0 + r]]) if (!WL) WL = tryAt(i, j); o.wall = WL ? WL.map((t) => PIC.wall.looks.indexOf(lookOf(t))) : null;
  const jc = picOf(PIC.wall.looks[14], 9, PX.q), hc = picOf(PIC.house.looks[0], 9, PX.q); o.join = [jc.width === PIC.wall.looks[14].img.naturalWidth, jc.pad === 0, hc.width > PIC.house.looks[0].img.naturalWidth, hc.pad > 0, ['wall', 'gate', 'palisade'].every((k) => PIC[k].join && PIC[k].looks.length === 16), PIC.gate.looks.every((L) => L.band) && !PIC.wall.looks.some((L) => L.band)];
  const di = ctx.drawImage, calls = []; let other = 0; ctx.drawImage = function (c) { calls.push(c); return di.apply(this, arguments); }; const NM = ['fill', 'stroke'], olds = NM.map((n) => ctx[n]); NM.forEach((n, i) => { ctx[n] = function () { other++; return olds[i].apply(this, arguments); }; });
  try { o.trap = ['pit', 'net', 'stakes', 'caltrops'].map((lk) => { const c = by(lk); calls.length = 0; other = 0; trapArt(200, 200, 2, { code: c, side: 0, done: 1, hits: 0 }); const a = calls.length === 1 && calls[0] === picOf(PIC[lk], 2, PX.q) && other === 0; calls.length = 0; other = 0; trapArt(200, 200, 2, { code: c, side: 2, done: 1, hits: 0 }); const b = calls.length === 1 && other > 0; calls.length = 0; other = 0; trapArt(200, 200, 2, { code: c, side: 0, done: 0, hits: 0 }); return [lk, a, b, calls.length === 0 && other > 0]; });
    const wares = Object.keys(SPRITE.nodes.stop.ware), st = wares.map((w) => { calls.length = 0; GIFT.stop(200, 200, 1, { owner: null, want: w }, 2); return calls.length === 1 && calls[0] === findPic('stop', 2, SPRITE.nodes.stop.ware[w]) ? calls[0] : null; }); calls.length = 0; GIFT.stop(200, 200, 1, { owner: 0, want: wares[0] }, 2); o.stop = [st.every(Boolean), new Set(st).size === wares.length, calls.length === 0, nodeSprite('fish', 0, 2) === findPic('fish', 2) && !!findPic('fish', 2)];
    const LC = by('lumber'), pl = { code: LC, side: 0, n: FK.B[LC][1], done: 1 }, w0 = S0.store.wood; S0.store.wood = 5000; calls.length = 0; pileAt(pl, 200, 200, 2); const full = calls.slice(); S0.store.wood = 0; calls.length = 0; pileAt(pl, 200, 200, 2); const none = calls.length; S0.store.wood = w0; o.pile = [full.length === 1 && full[0] === picOf(PIC.pile_log.poses.stand, 2, PIC.pile_log.q), none, Object.keys(PDR.pile).every((lk) => PDR.pile[lk].every(([, shape]) => PIC[PX.pile + shape]))];
    const LG = Object.keys(U).find((c) => (SPRITE[U[c][1]] || {}).elite && Object.values(BOOKS.tech).some((e) => (e.value.rank || {}).k === c)), ET = Object.keys(BOOKS.tech).find((c) => (BOOKS.tech[c].value.rank || {}).k === LG), eu = fk.spawn(LG, 0, fk.tileAt(h.bx + 90, h.by + 130), fk.rng); eu.mute = true; const pn = picOf(PIC.pennant.poses.stand, 2, PIC.pennant.q); calls.length = 0; drawUnit(eu, 200, 200, 2); const before = calls.includes(pn); fk.learn(0, ET); calls.length = 0; drawUnit(eu, 200, 200, 2); o.pennant = [U[LG][0], before, calls.includes(pn), !!PIC.standard.poses.stand.img.naturalWidth]; }
  finally { ctx.drawImage = di; NM.forEach((n, i) => { ctx[n] = olds[i]; }); }
  const UC = Object.keys(U), rk = (name) => Object.keys(BOOKS.tech).find((c) => (BOOKS.tech[c].value.rank || {}).name === name), mk = (lk, dx, dy) => { const u = fk.spawn(UC.find((c) => U[c][1] === lk), 0, fk.tileAt(h.bx + dx, h.by + dy), fk.rng); u.mute = true; return u; }, kept = {};
  const line = (lk, names) => { const u = mk(lk, 90, 110); kept[lk] = u; const seq = [[keyOf(lookPic(u)), rankName(u.code, 0)]]; for (const n of names) { fk.learn(0, rk(n)); const X = lookPic(u); seq.push([keyOf(X), rankName(u.code, 0), unitSprite(u, 2) === picOf(X.poses.stand, 2, X.q || PX.fig, col)]); } return seq; };
  o.ranks = { spear: line('spear', ['Hoplite', 'Pikeman', 'Halberdier']), sword: line('sword', ['Man-at-arms']), archer: line('archer', ['Longbowman']), arquebus: line('arquebus', ['Musketeer']), chariot: line('chariot', ['Horseman']), cata: line('cata', ['Knight']) };
  const man = mk('vil', 110, 130), wom = mk('vil', 130, 130); man.alt = false; wom.alt = true; const say = (u, set) => { Object.assign(u, { job: 'idle', then: null, target: null, carry: null }, set); return keyOf(lookPic(u)); };
  o.vil = [man, wom].map((u) => [say(u, {}), say(u, { job: 'gather', target: { kind: 'stone' } }), say(u, { job: 'carry', carry: 'gold' }), say(u, {}), say(u, { job: 'gather', target: { kind: 'tree' } }), say(u, { job: 'gather', target: { kind: 'bush' } }), say(u, { job: 'gather', target: h }), say(u, { job: 'build', target: h }), say(u, { job: 'walk', then: 'build' }), say(u, {})]); say(man, {}); say(wom, {});
  o.born = [0, 1, 2, 3].map((i) => +!!mk('vil', 150 + i * 10, 130).alt); o.of = [K0.of.slice().sort(), [...new Set([...Object.values(o.ranks).flat().map((x) => x[0]), ...o.vil.flat()])].filter((k) => PIC[k].of).sort()];
  const TR = SPRITE.trees, vOf = (i) => i * TR.variants, t0 = K.t, look0 = K.look, setF = (v, f) => { K.t += ((f - leafAt(v) + TR.year) % TR.year) * D.season; };
  o.treeBook = [K0.tree.length, TR.kinds.length, TR.kinds.every((kd, i) => { const P = PIC[PX.tree + i]; return P && [...TR.pics.map(([, n]) => n), ...TR.snowPics].every((n) => { const x = poseOf(P, n); return x && x.img.complete && x.img.naturalWidth; }); }), !!PIC[PX.down]];
  o.trees = [0, TR.kinds.findIndex((kd) => kd.ever)].map((i) => { const v = vOf(i), P = PIC[PX.tree + i], got = TR.pics.map(([from, n]) => { setF(v, from + 0.01); K.look = 0; return treePic(v, 2) === picOf(poseOf(P, n), 2, P.q); }), snow = []; setF(v, TR.pics.at(-1)[0] + 0.01); for (let n = 1; n <= TR.snowPics.length; n++) { K.look = n; snow.push(treePic(v, 2) === picOf(poseOf(P, TR.snowPics[n - 1]), 2, P.q)); } setF(v, TR.pics[2][0] + 0.01); K.look = TR.snowPics.length; const summer = treePic(v, 2) === picOf(poseOf(P, TR.pics[2][1]), 2, P.q); K.look = 0; return [got, snow, summer, treePic(v, 2, true) === picOf(PIC[PX.down].poses.stand, 2, PIC[PX.down].q), nodeSprite('tree', v, 2) === treePic(v, 2)]; }); K.t = t0; K.look = look0;
  o.treeSize = TR.kinds.map((kd, i) => { const P = PIC[PX.tree + i], x = poseOf(P, TR.pics[2][1]); return +((x.at[1] / P.q) / artHigh(drawnNode('tree', vOf(i), 1 / dpr))).toFixed(2); }); o.treeQ = [+(PIC[PX.tree + 0].q / artOf('tree')).toFixed(2), PX.q, artOf('tree') === (D.upm * W.tree.height) / artHigh(drawnNode('tree', 0, 1 / dpr))];
  const BK = by('barracks'); let bk = null; for (let r = 8; r < 40 && !bk; r++) for (let d = -r; d <= r && !bk; d++) for (const [i, j] of [[i0 + d, j0 - r], [i0 + d, j0 + r], [i0 - r, j0 + d], [i0 + r, j0 + d]]) if (!bk) bk = fk.build(BK, i, j, col); bk.done = 1; bk.side = 0; bk.hp = bk.hpMax = fk.stat(BK, 0, 'hp');
  const WB = fromBook('words').brief, vis = (q) => [...document.querySelectorAll(q)].filter((e) => e.offsetParent !== null), tapv = (v) => { const b = vis('[data-v]').find((e) => e.dataset.v === v); if (b) b.click(); return !!b; }, title = () => (vis('[data-v="mback|0|"]')[0] || {}).innerText;
  const fits = () => vis('.cell').filter((b) => /^(train|pick)[|]/.test(b.dataset.v || '') && b.querySelector(':scope > span:not([class])')).map((b) => { const sp = b.querySelector(':scope > span:not([class])'), K2 = [...b.children], box = b.getBoundingClientRect(), r = document.createRange(); r.selectNodeContents(sp); return [sp.textContent, Math.min(...K2.map((k) => k.getBoundingClientRect().top)) >= box.top - 0.6 && Math.max(...K2.map((k) => k.getBoundingClientRect().bottom)) <= box.bottom + 0.6, r.getBoundingClientRect().width <= b.clientWidth + 0.6, new Set([...r.getClientRects()].map((q) => Math.round(q.top))).size]; });
  MENU.S.subject = bk; MENU.S.tab = null; MENU.render(true); await wait(50); const cells = fits(); o.card = [title(), FK.B[BK][0], vis('[data-v^="train|"]').map((e) => { const c = e.dataset.v.split('|')[1], n = rankName(c, 0); return [e.querySelector('span').textContent, WB[n] || n, n]; })];
  MENU.S.subject = kept.spear; MENU.render(true); await wait(30); o.unitCard = [title(), rankName(kept.spear.code, 0)]; MENU.S.subject = null; MENU.render(true); tapv('mhome||'); tapv('mtab|Build|'); for (const g of vis('[data-v^="group|"]').map((e) => e.dataset.v)) { tapv(g); MENU.render(true); await wait(30); cells.push(...fits()); }
  o.cells = [cells.length, cells.filter((c) => !c[1] || !c[2]), cells.filter((c) => c[3] > 1).map((c) => c[0]).sort()]; tapv('mback||'); MENU.render(true);
  const shown = {}; for (const c of UC.filter((x) => /^U/.test(x))) for (const n of [fk.SH[c].name, ...(RANKS[c] || []).map((t) => BOOKS.tech[t].value.rank.name)]) { const sname = WB[n] || n; (shown[sname] = shown[sname] || new Set()).add(fk.SH[c].replaces || c); } o.clash = Object.entries(shown).filter(([, S]) => S.size > 1).map(([n, S]) => [n, [...S]]); o.short = Object.keys(fromBook('screen').mold2).includes('short');
  return o; })()"""), pg.errors[:2]
async def v188_pics():
    """v188 (Albert, Dec 16, N678: "Let's get all these photos in the game."; "Can you figure out a novel way to get the knight in there?"; E2981 to E2985). On the kept seed's map. The Pictures book against the game: every building picture has a building, has been read, and is what bldSprite gives, without a new picture entering the store; each picture's base edge against its lot's; what the buildings without a picture and a trade stop are given; a House's picture at a far, a middle and a near zoom; a picture that will not open; the side's band on the Town Center as drawn on screen; 81 points over the Town Center's picture on screen, each tapped: the tap lands on the Town Center where the picture has paint and on the ground where it is clear; and a Cataphract of the player's and of a rival's: the pictures given, how much of each is blue and red, and the pictures for standing, walking, charging and striking."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        return await pg.evaluate("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); await wait(200);
  const looks = Object.keys(PIC).filter((k) => PIC[k].at || PIC[k].looks) /* v193: a building has one picture or a list of looks */, each = (lk) => PIC[lk].looks || [PIC[lk]], codes = Object.keys(FK.B), by = (lk) => codes.find((c) => FK.B[c][3] === lk), spr = (c, s, w, L) => bldSprite(c, C.blue, s, 0, 0, true, 0, w, L);
  const o = { looks: looks.length, pictures: looks.reduce((n, lk) => n + each(lk).length, 0), noCode: looks.filter((lk) => !by(lk)), unread: looks.filter((lk) => each(lk).some((L) => !(L.img.complete && L.img.naturalWidth))) };
  const m0 = FK.made(), got = looks.flatMap((lk) => each(lk).map((L) => spr(by(lk), 1.37, undefined, L))); o.made = FK.made() - m0; o.pictured = new Set(got.filter((c) => c && c.pic)).size; o.first = looks.every((lk) => spr(by(lk), 1.37) === spr(by(lk), 1.37, undefined, each(lk)[0]));
  o.wide = looks.filter((lk) => each(lk).some((L) => { if (!L.band) return false; const c = spr(by(lk), 9, undefined, L), e = FK.B[by(lk)][1] * D.tile * Math.SQRT1_2, [[lx], [fx]] = c.band; return !(fx - lx <= e + 0.5 && fx - lx >= e * 0.4); })); o.banded = looks.filter((lk) => each(lk).every((L) => L.band)).length;
  const drawn = codes.filter((c) => !PIC[FK.B[c][3]] && ART[FK.B[c][3]]); o.drawn = [drawn.length, drawn.filter((c) => spr(c, 1.37).band).length];
  o.stop = !!bldSprite(ticked('Post')[0], null, 1.37, 0, true, false, null, Object.keys(SPRITE.nodes.stop.ware)[0]).band;
  const HC = by('house'), far = spr(HC, 0.3), near = spr(HC, 9), mid = spr(HC, 0.8) /* v190: the book is four pixels to the unit, so the middle size is asked for at a zoom between its two halvings */; const pt = (c) => [c.ax - c.pad / c.q, c.ay - c.pad / c.q]; o.sizes = [far.q, mid.q, near.q, PX.q, far.width, near.width, spr(HC, 9) === near, Math.hypot(pt(far)[0] - pt(near)[0], pt(far)[1] - pt(near)[1]) < 1e-9];
  const P = PIC.house.looks[0], im = P.img; P.img = new Image(); o.lost = !!spr(HC, 1.37).band; P.img = im; o.back = !!spr(HC, 1.37).band;
  const t = fk.seatOf(0), was = fk.paused(); cam.x = t.vx; cam.y = t.vy; cam.z = 2; MENU.render(true); draw(); draw(); const c = bldOf(t, cam.z) /* v193: the look that is drawn, by its side's age */, [[lx, ly], [fx, fy]] = c.band, [sx, sy] = FK.toScreen(t.vx, t.vy), px = (x, y) => [...canvas.getContext('2d').getImageData(Math.round(x * dpr), Math.round(y * dpr), 1, 1).data].slice(0, 3);
  o.band = [px(sx + (lx + fx) / 2 * cam.z, sy + ((ly + fy) / 2 - PX.band[0] / 2) * cam.z), hexRGB(t.col), px(sx + (lx + fx) / 2 * cam.z, sy + ((ly + fy) / 2 - PX.band[0] * 4) * cam.z)];
  const hb = boxOf(c, sx, sy, cam.z), cx2 = c.getContext('2d'), kt = t.j * fk.N + t.i; let pts = 0, okn = 0, ink = 0; for (let i2 = 0.5; i2 < 9; i2++) for (let j2 = 0.5; j2 < 9; j2++) { const X = hb[0] + hb[2] * i2 / 9, Y = hb[1] + hb[3] * j2 / 9; if (X < 0 || Y < 0 || X >= canvas.clientWidth || Y >= canvas.clientHeight) continue; const [k, u] = hitAt(X, Y); if (u) continue; const on = cx2.getImageData(Math.floor((X - hb[0]) / cam.z * c.q), Math.floor((Y - hb[1]) / cam.z * c.q), 1, 1).data[3] > 0; pts++; ink += on; okn += on === (k === kt); } o.tap = [pts, okn, ink];
  const KC = Object.keys(U).find((x) => U[x][1] === 'cata'), KT = Object.keys(BOOKS.tech).find((x) => (BOOKS.tech[x].value.rank || {}).k === KC); fk.learn(0, KT); fk.learn(2, KT); /* v193: his knight is the Cataphract's look once Knighthood is learned */ const k0 = fk.tileAt(t.bx + 90, t.by + 90), a = fk.spawn(KC, 0, k0, fk.rng), b = fk.spawn(KC, 2, fk.tileAt(t.bx + 110, t.by + 90), fk.rng); a.mute = b.mute = true;
  const tone = (cv) => { const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let blue = 0, red = 0, n = 0; for (let i = 0; i < d.length; i += 4) { if (d[i + 3] < 200) continue; n++; if (d[i + 2] > d[i] * 1.25 && d[i + 2] > d[i + 1] * 1.05) blue++; if (d[i] > d[i + 2] * 1.6 && d[i] > d[i + 1] * 1.6) red++; } return [n, blue, red]; };
  const sa = unitSprite(a, 2), sb = unitSprite(b, 2); o.knight = [KC, !!sa.getContext, sa !== sb, tone(sa), tone(sb), fk.SIDES[0].col, fk.SIDES[2].col];
  const st = gait(KC).stride; a.mps = 1; a.walked = st * 0.3; const wk = unitSprite(a, 2); a.target = b; const ch = unitSprite(a, 2); a.target = null; a.mps = 0; a.walked = 0; fk.pause(false); HIT.set(a, K.t); const sk = unitSprite(a, 2); HIT.delete(a); fk.pause(was);
  o.poses = [sa === unitSprite(a, 2), wk !== sa, ch !== sa && ch !== wk, sk !== sa && sk !== wk && sk !== ch, [sa, wk, ch, sk].map((cv) => [cv.width, cv.height])];
  return o; })()"""), pg.errors[:2]
async def v187_sound():
    """v187 (Albert, Dec 15, N677: "If slid up and closed the browser for a call. It didn't come back."; E2975). A touch makes the sound player, which is then made to say it is running whatever happens to it, as a phone's does after a call. A second touch: is it the same player. The page is hidden and shown again: is it still the same. A touch: is the player a new one. One more touch: is that one kept."""
    async with run.game(SEED) as pg:
        await run.step(pg, 1)
        return await pg.evaluate("""(() => { const tap = () => dispatchEvent(new Event('pointerdown')), see = (h) => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => h }); document.dispatchEvent(new Event('visibilitychange')); };
          tap(); const a = SOUND.ctx(); if (!a) return null; Object.defineProperty(a, 'state', { configurable: true, get: () => 'running' }); tap(); const same = SOUND.ctx() === a;
          see(true); see(false); const kept = SOUND.ctx() === a; tap(); const b = SOUND.ctx(), fresh = !!b && b !== a; tap(); const stays = SOUND.ctx() === b; delete document.hidden; return [same, kept, fresh, stays]; })()"""), pg.errors[:2]
async def v187_log():
    """v187 (Albert, Dec 15, N677; E2977 to E2979). On the kept seed's map. The log through a save: five frames drawn, the match packed, a new match begun, the packed one opened again: the frame rows before, between and after, the times in loads, and whether the log names the new columns. A picture made, dropped from the store and asked for again: pictures made and made a second time. Then why villagers left: one sent to wood and one to gold; when both are at work four rival swordsmen who strike nobody are stood ten and a half tiles from the woodcutter on four sides (near enough to make every tree within his search unsafe, too far to frighten him), and the gold he works and all within his search is taken away; a third is given a load with nowhere to carry it, twice. What the log holds at once and in the minute's row."""
    o = {}
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2)
        o['save'] = await J("""(() => { const was = fk.paused(); fk.pause(false); for (let i = 0; i < 5; i++) draw(); fk.pause(was); const L0 = JSON.parse(MENU.logText()), r0 = Object.values(L0.frames || {}), S = JSON.parse(pack()); fk.reset(%d); const mid = Object.keys(JSON.parse(MENU.logText()).frames || {}).length; fk.resume(S); const L1 = JSON.parse(MENU.logText()), r1 = Object.values(L1.frames || {}); fk.reset(%d); fk.pause(true); return { before: [r0.length, r0[0] && r0[0].length, r0[0] && r0[0][0]], between: mid, after: [r1.length, r1[0] && r1[0].length, r1[0] && r1[0][0]], loads: [(L0.loads || []).length, (L1.loads || []).length, typeof (L1.loads || [])[0]], cols: [typeof L1.leftCols, /second time/.test(L1.frameCols || '')] }; })()""" % (SEED, SEED))
        o['again'] = await J("""(() => { const look = Object.keys(LOOKS).find((x) => SPRITE[x]), k0 = new Set(SPR.keys()), a0 = FK.madeAgain(), m0 = FK.made(); figure(look, C.blue, 0, 0, 1.37, 0); const m1 = FK.made(), key = [...SPR.keys()].find((k) => !k0.has(k)), c = SPR.get(key); SPR.delete(key); SPR.px -= c.width * c.height; figure(look, C.blue, 0, 0, 1.37, 0); return [m1 - m0, FK.made() - m1, FK.madeAgain() - a0, FK.storeFull() > 0 && FK.storeFull() < 1]; })()""")
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2)
        o['set'] = await J("(() => { fk.fog(false); WAR.treaty(0, 2, 'war'); const V = ECON.villagersOf(0); window.WU = V[0]; window.GU = V[1]; window.NU = V[2]; return [ECON.toJob(WU, 'wood'), ECON.toJob(GU, 'gold'), ECON.jobOf(WU), ECON.jobOf(GU)]; })()")
        for _ in range(90):
            await run.step(pg, 1)
            if await J("WU.job === 'gather' && GU.job === 'gather'"): break
        o['staged'] = await J("""(() => { const T = D.tile, r = 10.5 * T, R = ECON.searchR(GU) + T; window.FOES = [[r, 0], [-r, 0], [0, r], [0, -r]].map(([dx, dy]) => { const k0 = fk.tileAt(WU.bx + dx, WU.by + dy), f = fk.spawn('UM6', 2, fk.walkable(k0) ? k0 : fk.freeBy(k0, { code: 'UM6', side: 2 }), fk.rng); Object.assign(f, { home: { bx: f.bx, by: f.by }, path: null, job: 'hold', goal: f.k, mute: true }); return f; });
          let took = 0; for (const t of things.slice()) if (t.kind === GU.target.kind && !t.gone && fk.dist(t, GU) <= R) { t.amount = 0; took++; } return [WU.job, GU.job, Math.min(...FOES.map((f) => +(fk.dist(f, WU) / T).toFixed(1))), Math.max(...FOES.map((f) => +(fk.dist(f, WU) / T).toFixed(1))), took, D.flee.flee, D.danger.near]; })()""")
        await run.step(pg, 6)
        o['left'] = await J("[WU.job, !!(WU.inside || WU.den), ECON.jobOf(WU), ECON.jobOf(GU), (MENU.log.left.wood || {}).danger || 0, (MENU.log.left.gold || {}).none || 0]")
        o['nodrop'] = await J("(() => { const u = NU, d = FK.dropFor; ECON.toJob(u, 'food'); u.load = 3; u.carry = 'food'; FK.dropFor = () => null; try { ECON.carry(u); ECON.carry(u); } finally { FK.dropFor = d; } return [u.job, (MENU.log.left.food || {}).nodrop || 0]; })()")
        t = await J("fk.K.t"); await run.step(pg, 60 - (t % 60) + 0.2)
        o['row'] = await J("(() => { const R = MENU.log.rows.at(-1), L = R.left || {}; return [R.m, (L.wood || {}).danger || 0, (L.gold || {}).none || 0, (L.food || {}).nodrop || 0, Object.keys(MENU.log.left).length]; })()")
    return o, pg.errors[:2]
async def v186_small():
    """v186 (Albert, Dec 13, N676; E2969 to E2971; P64). On the kept seed's map. The sinkhole: whether it may come, and what three hundred draws of the next happening give. A ferry by his Dock, picked and lying still: the tiles its light is laid on, and the same far out at sea. Its flag and the kilograms free with nobody aboard, with two swordsmen aboard and with twenty-six; what the canvas is asked to write beside the flag."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); o = {}
        o['sink'] = await J("(() => { let n = 0, any = new Set(); const r = fk.rng; for (let i = 0; i < 300; i++) { const k = pickEv(Math.random); any.add(k); if (k === 'sinkhole') n++; } return [canEv('sinkhole'), n, any.size, D.events.rows.sinkhole.need]; })()")
        o['dock'] = await J(BOAT_SITE, 0)
        o['lit'] = await J("""(() => { SIDES[0].age = Math.max(SIDES[0].age, 1); const b = DKS[0], F = ECON.spawnBy(b, 'UB3'); window.FY = F; Object.assign(F, { job: 'idle', path: null }); fk.pause(false); FK.select([F]); MENU.render(true); const L = MENU.ferryLit(F), R = D.boat.plank * D.tile, ok = L.every((k) => H[k] > 0 && fk.walkable(k) && Math.hypot(fk.tileMid(k)[0] - F.bx, fk.tileMid(k)[1] - F.by) <= R); let wet = 0; const N = fk.N, i0 = F.k % N, j0 = (F.k - i0) / N; for (let j = j0 - D.boat.plank; j <= j0 + D.boat.plank; j++) for (let i = i0 - D.boat.plank; i <= i0 + D.boat.plank; i++) { const k = j * N + i; if (!(H[k] > 0) && Math.hypot(fk.tileMid(k)[0] - F.bx, fk.tileMid(k)[1] - F.by) <= R) wet++; }
          const W = FK.waters(); let q = null; for (let n = 1; n < 6000 && q == null; n++) { const z = F.k + n * 7; if (W[z] === W[F.k] && afloat(z, F) && MENU.ferryLit({ k: z, bx: fk.tileMid(z)[0], by: fk.tileMid(z)[1] }).length === 0) q = z; } return [L.length, ok, wet, q != null]; })()""")
        WROTE = "(() => { fk.cam.x = FY.vx; fk.cam.y = FY.vy; fk.cam.z = 1; MENU.render(true); const P = CanvasRenderingContext2D.prototype, ft = P.fillText, W = []; P.fillText = function (t, ...a) { if (/ kg$/.test(t)) W.push(t); return ft.call(this, t, ...a); }; try { draw(); } finally { P.fillText = ft; } return [MENU.ferryMark(FY), W]; })()"
        o['empty'] = await J(WROTE)
        await J("(() => { const put = (n) => { for (let i = 0; i < n; i++) { const u = fk.spawn('UM6', 0, fk.seatOf(0).k ?? fk.tileAt(fk.seatOf(0).bx, fk.seatOf(0).by), fk.rng); u.inside = FY; u.ferry = FY; } }; window.PUT = put; put(2); })()"); o['some'] = await J(WROTE)
        await J("PUT(24)"); o['full'] = await J(WROTE); o['load'] = await J("[fk.stat('UB3', 0, 'load'), Math.round(ECON.laden(FY)), ECON.aboard(FY).length, fk.massOf('UM6')]")
        return o, pg.errors[:2]
async def v185_words():
    """v185 (Albert, Dec 13, N676: "floating words and they disappear"; "D. Build it."; E2968; P63, J66), on the map of his 306-minute match. Six swordsmen are stood on the marsh tile nearest his town, thirty tiles or so out, and moved twelve tiles: the words said over them each second for eight seconds. Three archers are stood a metre and a half above a rival swordsman four tiles off and sent at him, then stood below him: the words said, and what the canvas is asked to write, in which colour, one second in."""
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg); o = {}
        o['mud'] = await J("""(() => { const h = fk.seatOf(0), N = fk.N, T = D.tile; let best = null; for (let k = 0; k < N * N; k++) { if (!fk.walkable(k) || !(MARSH[k] > 0)) continue; const [x, y] = fk.tileMid(k), d = Math.hypot(x - h.bx, y - h.by); if (!best || d < best[1]) best = [k, d]; } if (!best) return null; const k = best[0]; T7.MY = [0, 1, 2, 3, 4, 5].map(() => fk.spawn('UM6', 0, k, fk.rng)); let far = null; for (const d of [12, -12, 12 * N, -12 * N]) if (!far && fk.walkable(k + d)) far = k + d; WAR.order(T7.MY, null, far); return [Math.round(best[1] / T), T7.MY.every((u) => fk.footing(u).mud > 0), T7.MY.every((u) => u.fam < 1)]; })()""")
        o['seen'] = []
        for _ in range(8):
            await run.step(pg, 1); o['seen'].append(await J("MENU.floats().map((f) => f.w + (f.good ? '+' : '-')).sort().join(',')"))
        o['hill'] = await J("""(() => { const N = fk.N, U = D.upm; let best = null; for (let k = N * 6; k < N * (N - 6) && !best; k++) { if (!fk.walkable(k) || !(H[k] > 0)) continue; for (const d of [4, -4, 4 * N, -4 * N]) { const q = k + d; if (fk.walkable(q) && H[q] > 0 && (H[k] - H[q]) / U >= 1.5 && !fk.inWoods(k) && !fk.inWoods(q)) { best = [k, q]; break; } } } if (!best) return null; for (const u of T7.MY) fk.vanish(u); T7.HL = best; T7.set = (mine, his) => { if (T7.A) { for (const u of T7.A) fk.vanish(u); fk.vanish(T7.F); } T7.A = [0, 1, 2].map(() => fk.spawn('UM2', 0, mine, fk.rng)); T7.F = fk.spawn('UM6', 2, his, fk.rng); Q5.still([T7.F]); Q5.mute([T7.F]); T7.F.hpMax = T7.F.hp = 9999; WAR.order(T7.A, T7.F, T7.F.k); }; T7.set(best[0], best[1]); return +((H[best[0]] - H[best[1]]) / U).toFixed(1); })()""")
        WROTE = "(() => { const u = T7.A[0]; fk.cam.x = u.vx; fk.cam.y = u.vy; fk.cam.z = 1; MENU.render(true); const P = CanvasRenderingContext2D.prototype, ft = P.fillText, W = [], all = Object.values(MENU.WD.floats); P.fillText = function (t, ...a) { if (all.includes(t)) W.push([t, this.fillStyle === MENU.COL.rg.toLowerCase() ? 'green' : this.fillStyle === MENU.COL.rr.toLowerCase() ? 'red' : this.fillStyle]); return ft.call(this, t, ...a); }; try { draw(); } finally { P.fillText = ft; } return [MENU.floats().map((f) => f.w + (f.good ? '+' : '-')).sort().join(','), W]; })()"
        await run.step(pg, 1); o['high'] = await J(WROTE)
        await run.step(pg, 4); await J("T7.set(T7.HL[1], T7.HL[0])"); await run.step(pg, 1); o['low'] = await J(WROTE)
        return o, pg.errors[:2]
async def v184_rivals():
    """v184 (Albert, Dec 13, N676; E2966, E2967; D289 shun, marks, pick, back). On the kept seed's map. (a) A rival four minutes in is left its Town Center, two villagers who are kept waiting, no soldier and 3,000 food, and a villager new from its Town Center is made to find nothing to gather: how many villagers it has three minutes on. (b) His town is given a second lumber camp far from the first. The mark a rival takes; the mark it takes with a note where that one stands; with notes at both; and of the three nearest, whether the one taken climbs least. (c) Ten of the rival's swordsmen are sent as a wave at a mark and eight of them taken away: what the rival remembers a few seconds on."""
    async with run.game(SEED, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("ECON.setBell(Infinity)"); await run.step(pg, 240); o = {}
        await J("""(() => { const V = ECON.villagersOf(2); for (const u of V.slice(2)) fk.vanish(u); for (const u of WAR.armyOf(2)) fk.vanish(u); window.W2 = ECON.villagersOf(2); const bf = ECON.bestFind; window.BF = bf; ECON.bestFind = (u, y) => (u.side === 2 && !units.includes(u) ? null : bf(u, y)); Object.assign(SIDES[2].store, { food: 3000, wood: 110, stone: 300, gold: 110 }); [1, 3].forEach((q) => WAR.treaty(2, q, 'peace')); WAR.treaty(0, 2, 'peace'); })()""")
        for _ in range(36):
            await J("(() => { for (const u of W2) if (u.hp > 0) Object.assign(u, { job: 'wait', wait: 99, path: null, load: 0 }); })()"); await run.step(pg, 5)
        o['grow'] = await J("[ECON.villagersOf(2).length, AI.per(2).early, !!fk.seatOf(2), Math.round(SIDES[2].store.food)]")
        o['mark'] = await J("""(() => { ECON.bestFind = BF; WAR.treaty(0, 2, 'war'); const T = D.tile, W = D.ai.wave, h2 = fk.seatOf(2), far = (a, b) => Math.hypot(a.bx - b.bx, a.by - b.by) / T, own = () => fk.blds().filter((b) => b.side === 0 && b.done >= 1 && !fk.has(b, 'Seat') && (fk.has(b, 'Drop-off') || ECON.yieldOf(b))).sort((a, b) => far(a, h2) - far(b, h2));
          const h = fk.seatOf(0), lay = (lo, hi, ok) => { for (let d = lo; d < hi; d++) for (const [a, b] of [[d, 0], [-d, 0], [0, d], [0, -d], [d, d], [-d, -d], [d, -d], [-d, d]]) { const x = ECON.site(0, 'BI2', h.i + a, h.j + b); if (x && ok(x)) { x.done = 1; x.hp = x.hpMax; return x; } if (x) fk.unbuild(x); } return null; }, n0 = own(), m1 = lay(6, 14, () => true), m2 = m1 && lay(26, 46, (x) => own().every((b) => far(b, x) >= W.shun + 2)); if (!m2) return null;
          const L = own(), tk = (b) => fk.tileAt(b.bx, b.by), cl = (b) => { const d = Math.hypot(b.bx - h2.bx, b.by - h2.by), r = Math.min(1, (W.back * T) / d); return Math.max(0, fk.H[tk(b)] - fk.H[fk.tileAt(b.bx + (h2.bx - b.bx) * r, b.by + (h2.by - b.by) * r)]); }, least = (S) => S.slice(0, W.pick).reduce((a, b) => (cl(b) < cl(a) ? b : a));
          AI.mind[2].fell = {}; const a = AI.struck(2, 0, 'drop'), okA = a === least(L); AI.mind[2].fell = { 0: [tk(a)] }; const clear = L.filter((b) => far(b, a) >= W.shun), b = AI.struck(2, 0, 'drop'), okB = b === least(clear); AI.mind[2].fell = { 0: L.map(tk) }; const c = AI.struck(2, 0, 'drop'); AI.mind[2].fell = {}; window.MK = a;
          return [L.length, clear.length, okA, b !== a && +far(a, b).toFixed(0) >= W.shun, okB, c === a, W.shun, W.pick]; })()""")
        o['note'] = await J("""(() => { if (!window.MK) return null; const k = fk.tileAt(MK.bx, MK.by), N = fk.N; let at = null; for (let r = 8; r < 30 && at == null; r++) for (const d of [r, -r, r * N, -r * N]) if (at == null && fk.walkable(k + d)) at = k + d; window.WV8 = []; for (let i = 0; i < 40 && WV8.length < 10; i++) { const q = fk.freeBy(at, { code: 'UM6', side: 2 }) ?? at, u = fk.spawn('UM6', 2, WV8.length ? q : at, fk.rng); if (u) WV8.push(u); } const n = WAR.attack(2, k, WV8); Object.assign(WAR.waves[2], { S: WV8, to: 0, bid: false, d: Infinity, pt: fk.K.t, at: MK }); for (const u of WV8.slice(2)) fk.vanish(u); return [n, !!WAR.waves[2]]; })()""")
        await run.step(pg, 6)
        o['note'] = (o['note'] or []) + await J("(() => { const F = (AI.mind[2].fell || {})[0] || [], L = WV8.filter((u) => u.hp > 0 && !u.gone), c = L.length ? WAR.centreOf(L) : null, [x, y] = F.length ? fk.tileMid(F[0]) : [0, 0]; return [F.length, c ? Math.round(Math.hypot(x - c.bx, y - c.by) / D.tile) : -1, !WAR.waves[2]]; })()")
        return o, pg.errors[:2]
async def v183_line():
    """v183 (Albert, Dec 13, N676: "a boarder around the group - but a tight one like the enemies have"; "Drop rings yes."; E2965; P38 own). Five swordsmen of his standing on open ground, the game paused and the camera on them. One frame is drawn with nobody picked, with one, with two and with all five, and the pictures stamped and the ovals traced are counted: a pick ring is one stamped picture, the group's line is one stamped picture and an oval a member, and a soldier's own ring is one oval when he is not wearing a pick ring."""
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.MY = Y.mk('UM6', 0, 6, -14, 5); Q5.look(6, -14); fk.pause(true); return 1; })()")
        cnt = "(() => { const P = CanvasRenderingContext2D.prototype, di = P.drawImage, el = P.ellipse; let a = 0, b = 0; P.drawImage = function (...x) { a++; return di.apply(this, x); }; P.ellipse = function (...x) { b++; return el.apply(this, x); }; try { draw(); } finally { P.drawImage = di; P.ellipse = el; } return [a, b]; })()"
        o = []
        for sel in ('null', '[T7.MY[0]]', 'T7.MY.slice(0, 2)', 'T7.MY'):
            await J(f"(() => {{ fk.select({sel}); MENU.render(true); draw(); draw(); }})()"); o.append(await J(cnt))
        return o, pg.errors[:2]
async def v182_move():
    """v182 (Albert, Dec 13, N676; E2959 to E2964; D420 det), on the map of his 306-minute match. Four games. A passing blow: ten archers moved thirty tiles north past three rival swordsmen who stand three tiles off their way and strike nobody: who ever stops to fight, what the swordsmen lose, who arrives. A detachment: twenty swordsmen on a Move struck by four: two seconds after the first six are fighting, who fights, who marches and what the order holds; then the four are stood fourteen tiles off with no quarrel, and three seconds on who still has a target. To the death: six swordsmen set to it and sent at one man; at the order, when he is dead, and set again before a Move. Hold: six men ordered and nobody picked, the Hold box; picked and held; then Defend on two, Fall back on two and Retreat on all."""
    out = {}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.MY = Y.mk('UM2', 0, 6, -14, 10); T7.F = [0, 1, 2].map((i) => fk.spawn('UM6', 2, Y.at(9, -28 - i), fk.rng)); Q5.still(T7.F); Q5.mute(T7.F); T7.H0 = T7.F.reduce((a, f) => a + f.hp, 0); T7.GO = Y.at(6, -44); WAR.order(T7.MY, null, T7.GO); T7.first = null; return 1; })()")
        for _ in range(400):
            await run.step(pg, 0.1)
            if await J("(() => { if (T7.F.reduce((a, f) => a + Math.max(0, f.hp), 0) < T7.H0) T7.first = [Q7.live(T7.MY).filter((u) => u.job === 'fight').length, Q7.live(T7.MY).filter((u) => u.job === 'march' && u.path).length]; return !!T7.first; })()"): break
        await run.step(pg, 60)
        out['pass'] = await J("[T7.first, Q7.live(T7.MY).length, Q7.near(T7.MY, T7.GO, 6)]")
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        await J("(() => { T7.MY = Y.mk('UM6', 0, 6, -14, 20); WAR.order(T7.MY, null, Y.at(6, -44)); return 1; })()"); await run.step(pg, 3)
        await J("(() => { T7.HIT = Q7.row('UM6', 2, T7.MY, -3, 4); return 1; })()")
        await J("(() => { T7.seen = { band: false, most: 0, walk: 99, over: 0 }; return 1; })()")
        for _ in range(48):
            await run.step(pg, 0.25); await J("(() => { for (const f of T7.HIT) if (f.hp > 0) f.hp = f.hpMax; const L = Q7.live(T7.MY), O = L[0].ord, B = O && O.band, f = L.filter((u) => u.job === 'fight').length, S = T7.seen; if (B && B.march) { S.band = true; S.over = Math.max(S.over, B.det.size); } if (f > S.most) { S.most = f; S.walk = L.filter((u) => u.job === 'march').length; } })()")
        out['det'] = await J("[T7.seen.band, T7.seen.most, Math.floor(4 * D.front.det), T7.seen.walk, T7.seen.over, Q7.live(T7.MY).length]")
        await J("(() => { const k = Y.at(20, -30); let i = 0; for (const f of Q7.live(T7.HIT)) { const [x, y] = fk.tileMid(k + (i++)); f.bx = x; f.by = y; fk.place(f); Object.assign(f, { target: null, focus: null }); } Q5.still(Q7.live(T7.HIT)); Q5.mute(Q7.live(T7.HIT)); return 1; })()"); await run.step(pg, 3)
        out['gone'] = await J("(() => { const L = Q7.live(T7.MY), O = L[0].ord; return [!!(O && O.band), L.filter((u) => u.target).length, L.filter((u) => u.job === 'march').length, L.length]; })()")
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        out['death'] = await J("(() => { T7.MY = Y.mk('UM6', 0, 6, -14, 6); T7.F = fk.spawn('UM6', 2, Y.at(6, -24), fk.rng); Q5.still([T7.F]); Q5.mute([T7.F]); fk.select(T7.MY); MENU.render(true); MENU.VERBS.mmode.run('heart', 'death'); const a = T7.MY.filter((u) => u.heart === 'death').length; WAR.order(T7.MY, T7.F, T7.F.k); return [a, T7.MY.filter((u) => u.heart === 'death').length]; })()")
        for _ in range(60):
            await run.step(pg, 1)
            if not await J("T7.F.hp > 0 && !T7.F.gone"): break
        await run.step(pg, 1)
        out['death'] += await J("(() => { const a = Q7.live(T7.MY).filter((u) => u.heart === 'death').length, dead = !(T7.F.hp > 0); fk.select(Q7.live(T7.MY)); MENU.render(true); MENU.S.tapK = null; MENU.VERBS.mmode.run('heart', 'death'); const b = Q7.live(T7.MY).filter((u) => u.heart === 'death').length; WAR.order(Q7.live(T7.MY), null, Y.at(6, -30)); return [dead, a, b, Q7.live(T7.MY).filter((u) => u.heart === 'death').length]; })()")
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = await start137(pg)
        out['hold'] = await J("""(() => { T7.MY = Y.mk('UM6', 0, 6, -14, 6); WAR.order(T7.MY, null, Y.at(6, -18)); for (const u of T7.MY) { u.led = true; u.ledT = fk.K.t; } fk.select(null); if (!MENU.S.war) MENU.VERBS.war.run(); MENU.render(true); const why = MENU.VERBS.mhold.whyNot(); MENU.S.tapK = null; MENU.VERBS.mhold.run(); const none = T7.MY.filter((u) => u.stand || u.holdNext).length; fk.select(T7.MY); MENU.render(true); MENU.S.tapK = null; MENU.VERBS.mhold.run(); return [why !== '', none, T7.MY.filter((u) => u.stand || u.holdNext).length]; })()""")
        await run.step(pg, 12)
        out['keep'] = await J("""(() => { const L = T7.MY, held = L.filter((u) => u.stand).length, h = fk.seatOf(0); WAR.ward(L.slice(0, 2), h); const d = L.slice(0, 2).filter((u) => u.stand && u.esc === h).length; const n = WAR.step(L.slice(2, 4), -1), fb = L.slice(2, 4).filter((u) => u.stand).length; fk.select(L); MENU.render(true); const r = Z.tap('mord|retreat|'); return [held, d, n, fb, r, L.filter((u) => u.stand).length]; })()""")
    return out, pg.errors[:2]
async def v181_boats():
    """v181 (Albert, Dec 13, N675: "Boats need the same control as units"; "Box around boats grab the boats. Same as units."; E2954 to E2958). On the kept seed's map, a Dock of his by the sea, two war boats and a ferry on the water beside it. A real box round the three: who is picked. One war boat picked and a tap on the other: who is picked. The dashed reach line: drawn with two war boats picked, not with one or none. The three sent to one tile of open sea: where each lies sixty seconds on. Three rival swordsmen on the nearest shore, grouped, and the two war boats sent at the group: each boat's order. A swordsman of his picked, a tap on a war boat, then a tap on open water: who was picked, and what the soldier and the boat do."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); o = {}
        o['dock'] = await J(BOAT_SITE, 0)
        o['made'] = await J("""(() => { SIDES[0].age = Math.max(SIDES[0].age, 1); const b = DKS[0]; window.FL = ['UB2', 'UB2', 'UB3'].map((c) => ECON.spawnBy(b, c)); const W = FK.waters(), a = FL[0]; window.K0 = a.k; let n = 0; for (const u of FL) { let q = null; for (let z = a.k + (n++) * 3, i = 0; i < 4000 && q == null; i++, z++) if (afloat(z, u) && W[z] === W[a.k] && !FL.some((v) => v !== u && v.k === z)) q = z; const [x, y] = fk.tileMid(q); u.bx = x; u.by = y; fk.place(u); Object.assign(u, { job: 'hold', goal: q, path: null, target: null }); } return FL.map((u) => afloat(u.k, u)); })()""")
        box = await J("(() => { fk.pause(false); const c = WAR.centreOf(FL); const [vx, vy] = fk.toView(c.bx, c.by, 0); cam.x = vx; cam.y = vy; cam.z = 1; FK.select(null); MENU.render(true); draw(); draw(); const P = FL.map((u) => fk.toScreen(u.vx, u.vy)); return [Math.min(...P.map((p) => p[0])), Math.min(...P.map((p) => p[1])), Math.max(...P.map((p) => p[0])), Math.max(...P.map((p) => p[1]))]; })()")
        await drag(pg, box); o['box'] = await J("[fk.picked().length, fk.picked().every((u) => FL.includes(u)), MENU.S.war, MENU.log.taps.at(-1).slice(1, 3).concat(MENU.log.taps.at(-1).slice(4))]")
        o['tap'] = await J("(() => { FK.select([FL[0]]); MENU.render(true); const t = FL[1]; fk.cam.x = t.vx; fk.cam.y = t.vy; fk.cam.z = 2; MENU.render(true); draw(); fk.tap(...fk.toScreen(t.vx, t.vy)); return [fk.picked().length, fk.picked().includes(FL[0]) && fk.picked().includes(FL[1])]; })()")
        dash = "(() => { const P = CanvasRenderingContext2D.prototype, k = P.setLineDash; let n = 0; P.setLineDash = function (a) { if (a.length) n++; return k.call(this, a); }; try { draw(); } finally { P.setLineDash = k; } return n; })()"
        d2 = await J(dash); await J("(() => { FK.select([FL[0]]); MENU.render(true); })()"); d1 = await J(dash); await J("(() => { FK.select(null); MENU.render(true); })()"); o['dash'] = [d2, d1, await J(dash)]
        o['sent'] = await J("(() => { const W = FK.waters(), a = FL[0]; let q = null; for (let n = 1; n < 4000 && q == null; n++) { const z = a.k + n * 5; if (W[z] === W[a.k] && FL.every((u) => afloat(z, u)) && Math.abs((z % fk.N) - (a.k % fk.N)) > 8) q = z; } window.FARK = q; WAR.order(FL, null, q); return FL.map((u) => !!u.path); })()")
        await J("fk.pause(true)"); await run.step(pg, 60)
        o['lie'] = await J("FL.map((u) => [u.k, Math.round(Math.hypot(fk.tileMid(FARK)[0] - u.bx, fk.tileMid(FARK)[1] - u.by) / D.tile), !!u.path, afloat(u.k, u)])")
        o['group'] = await J("""(() => { WAR.treaty(0, 1, 'war'); const a = FL[0], N = fk.N; let land = null; for (let r = 2; r < 40 && land == null; r++) for (const d of [r, -r, r * N, -r * N]) if (land == null && H[a.k + d] > 0 && fk.walkable(a.k + d)) land = a.k + d; window.FOE = [0, 1, 2].map(() => fk.spawn('UM6', 1, fk.freeBy(land, { code: 'UM6', side: 1 }) ?? land, fk.rng)); for (const f of FOE) Object.assign(f, { job: 'hold', goal: f.k, mute: true }); const G = WAR.group(FOE); WAR.order([FL[0], FL[1]], G); return [G.foes.length, FL.slice(0, 2).map((u) => FOE.includes(u.focus) && u.job === 'fight'), FL[2].focus == null]; })()""")
        o['mixed'] = await J("""(() => { fk.pause(false); const h = fk.seatOf(0), m = fk.spawn('UM6', 0, fk.freeBy(fk.tileAt(h.bx, h.by), { code: 'UM6', side: 0 }), fk.rng); FL[1].focus = FL[1].target = null; FL[1].job = 'hold'; FK.select([m]); MENU.render(true); const t = FL[1]; fk.cam.x = t.vx; fk.cam.y = t.vy; fk.cam.z = 2; MENU.render(true); draw(); fk.tap(...fk.toScreen(t.vx, t.vy)); const both = [fk.picked().length, fk.picked().includes(m) && fk.picked().includes(FL[1]), MENU.S.war]; const [x, y] = fk.tileMid(K0), [vx, vy] = fk.toView(x, y, 0); fk.cam.x = vx; fk.cam.y = vy; MENU.render(true); draw(); fk.tap(...fk.toScreen(vx, vy)); return [both, [m.job, !!m.path], [FL[1].job, !!FL[1].path], fk.picked().length, MENU.log.orders.slice(-2).map((x) => Object.keys(x[2]).join())]; })()""")
        return o, pg.errors[:2]
async def v177_taps():
    """v177 (N670; the outside audit's finding 13), a tap makes no pictures. Each rival is given one of every building on the Build menus, far from his town, and he is made to have seen them all; a frame is drawn over his Town Center at a zoom not used before; then six taps on open ground and one on the Town Center, each through the tap's own hit test, with the count of pictures made (v158's) read before and after. For the record, v176 made 111 pictures at the first of those taps."""
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        out = await pg.evaluate("""(() => { const S = fromBook('screen'), codes = [...Object.values(S.tabs).flat(), ...Object.values(S.fromCard).flat()], n = fk.N, staged = [];
          for (const s of D.players.slice(1)) { const h = fk.seatOf(s), k0 = fk.tileAt(h.bx, h.by), i0 = k0 % n, j0 = Math.floor(k0 / n);
            for (const code of codes) { let b = null; for (let d = 3; d < 60 && !b; d++) for (let a = 0; a < 16 && !b; a++) b = fk.build(code, Math.round(i0 + d * 2 * Math.cos(a * Math.PI / 8)), Math.round(j0 + d * 2 * Math.sin(a * Math.PI / 8)), fk.SIDES[s].col); if (b) { b.done = 1; b.hp = b.hpMax = fk.stat(code, s, 'hp') || 1; staged.push(b); } } }
          for (const t of things) if (t.kind === 'bld') memOf(D.players[0]).add(t);
          const t = fk.seatOf(0), [w, h] = fk.size(); cam.x = t.vx; cam.y = t.vy; cam.z = 1.4; draw(); draw();
          const off = staged.filter((b) => { const [x, y] = toScreen(b.vx, b.vy); return (x < 0 || y < 0 || x > w || y > h) && !fire('hide', b); }).length, m0 = fk.made();
          for (const [a, b] of [[0.1, 0.12], [0.9, 0.12], [0.1, 0.5], [0.9, 0.5], [0.1, 0.72], [0.9, 0.72]]) hitAt(w * a, h * b);
          const [sx, sy] = toScreen(t.vx, t.vy), r = hitAt(sx, sy - 10);
          return { staged: staged.length, off, made: fk.made() - m0, tc: r[0] === t.j * n + t.i && r[1] == null }; })()""")
        return out, pg.errors[:1]

async def v177_twin():
    """v177 (N670; the outside audit's finding 5), Midwives at the population cap. His people are brought to two under the cap, Midwives learned, two villagers put in the Town Center's line (which fills the cap), and one training time and two seconds are played. In v176 one villager was out by then; the research cut out whenever people and lines came within one of the cap."""
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        a = await pg.evaluate("""(() => { const tc = fk.seatOf(0), mid = Object.keys(BOOKS.tech).find((c) => BOOKS.tech[c].key === 'midwives'); FK.SIDES[0].techs.add(mid); FK.learn(0, mid); SIDES[0].store.food = 9999; const cap = ECON.popCap(0);
          for (const u of ECON.villagersOf(0)) if (ECON.popOf(0) > cap - 2) WAR.die(u, null, 'test'); while (ECON.popOf(0) < cap - 2) fk.spawn('UV', 0, fk.tileAt(tc.bx, tc.by + 6 * D.tile), fk.rng);
          tc.q = []; const q = [!!ECON.queue(tc, 'UV'), !!ECON.queue(tc, 'UV')]; window.Z7 = { tc, n0: ECON.villagersOf(0).length }; return { cap, people: ECON.popOf(0), queued: q, secs: tc.qt }; })()""")
        await run.step(pg, a['secs'] + 2)
        a['out'] = await pg.evaluate("ECON.villagersOf(0).length - Z7.n0")
        return a, pg.errors[:2]

async def v177_demand():
    """v177 (N670; the outside audit's finding 14), a demand that would take nothing. Red is made his vassal and holds half a unit of wood, then a unit and a half: whether there is a reason not to demand, whether the demand goes through, and what it does to red's loyalty, to the demands counted against him and to his own wood. In v176 the half unit was demanded: nothing came, loyalty fell and the demand counted."""
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        a = await pg.evaluate("""(() => { ECON.makeVassal(1, 0); const s = SIDES[1], look = () => [ECON.demandWhy(0, 1, 'wood') !== '', Math.round(s.loyal), s.demands.length, Math.round(SIDES[0].store.wood)];
          s.store.wood = 0.5; const a = look(), did = ECON.demand(0, 1, 'wood'), b = look(); s.store.wood = 1.5; const c = look(), did2 = ECON.demand(0, 1, 'wood'), d = look(); return { half: [a[0], did, b[1] - a[1], b[2] - a[2], b[3] - a[3]], oneAndHalf: [c[0], did2, d[1] < c[1], d[2] - c[2], d[3] - c[3]] }; })()""")
        return a, pg.errors[:2]

async def v177_stall():
    """v177 (N670; the outside audit's finding 6), a spy's stall and the second clock. Green is given a Training tent (the one place a spy can stall that trains villagers), Midwives, room for three and three villagers in the tent's line; four seconds are played so the second villager's clock runs beside the first; his spy is sent at the tent. Just after he acts: the line, its two clocks, and green's stores across the act. In v176 the second clock was left as it stood (3.1 s here), so the villager after next began with time it had not earned."""
    out = {}
    async with run.game(SEED) as pg:
        J = pg.evaluate; await run.step(pg, 2)
        out['set'] = await J("""(() => { const k = fk.seatOf(2), n = fk.N, k0 = fk.tileAt(k.bx, k.by), mid = Object.keys(BOOKS.tech).find((c) => BOOKS.tech[c].key === 'midwives'); let b = null;
          for (let d = 4; d < 40 && !b; d++) for (let a = 0; a < 16 && !b; a++) b = fk.build('BTC6', Math.round(k0 % n + d * Math.cos(a * Math.PI / 8)), Math.round(Math.floor(k0 / n) + d * Math.sin(a * Math.PI / 8)), fk.SIDES[2].col);
          b.done = 1; b.hp = b.hpMax = fk.stat('BTC6', 2, 'hp') || 1; FK.SIDES[2].techs.add(mid); FK.learn(2, mid); for (const u of ECON.villagersOf(2).slice(0, 4)) WAR.die(u, null, 'test'); b.q = ['UV', 'UV', 'UV']; b.qt = ECON.timeOf(2, 'UV'); window.Z8 = { b, whole: ECON.timeOf(2, 'UV') }; return [D.sab.how[b.code], FK.stat('UV', 2, 'twin') > 0, ECON.popCap(2) - ECON.popOf(2) >= 0]; })()""")
        await run.step(pg, 4)
        out['before'] = await J("""(() => { const { b } = Z8; Z8.S = fk.spawn('US3', 0, fk.tileAt(b.bx, b.by + 3 * D.tile), fk.rng); WAR.order([Z8.S], b); return [b.q.length, b.qt2 != null && b.qt2 < Z8.whole]; })()""")
        for s in range(160):
            await J("(() => { Z8.store = JSON.stringify(SIDES[2].store); return 1; })()"); await run.step(pg, 0.25)
            if await J("Z8.S.sabT != null || !(Z8.S.hp > 0) || !!Z8.S.gone"): break
        out['after'] = await J("""(() => { const { b } = Z8, now = SIDES[2].store, was = JSON.parse(Z8.store); return [Z8.S.sabT != null, b.stall > fk.K.t, b.q.length, b.qt2 == null, Math.abs(b.qt - Z8.whole) < 1, Object.keys(now).some((y) => now[y] > was[y] + 20)]; })()""")
        return out, pg.errors[:2]

async def v177_crack():
    """v177 (N670; the outside audit's finding 2), the sinkhole's crack. The crack is laid under his Town Center the way a sinkhole lays it, and the ground's memory is read round the place before and after: how dark it is in all. In v176 the code took ten numbers from a list of eight, every bend came out as no number, and the memory was left as it was."""
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        a = await pg.evaluate("""(() => { const b = fk.seatOf(0), L = D.events.rows.sinkhole.crack, q = D.scars.res, R = L[0] + 4, [x, y] = onGround(b.bx, b.by), dark = () => { const d = scarX.getImageData(Math.round((x - R) * q), Math.round((y - R) * q), Math.round(2 * R * q), Math.round(2 * R * q)).data; let s = 0; for (let i = 3; i < d.length; i += 4) s += d[i]; return s; };
          const before = dark(); crack(b); return { numbers: L.length, allNumbers: L.every((v) => typeof v === 'number'), before, after: dark() }; })()""")
        return a, pg.errors[:2]

async def v177_offline():
    """v177 (N670; the outside audit's finding 9, one point of its four), the offline copy keeps only good answers. A small page is served with the game's own sw.js: opened twice, so the worker keeps a good copy; then the server answers every request with an error page and the page is opened again; then the server is stopped and the page is opened with no signal. What the phone shows each time. In v176 the error page was kept over the good copy, and with no signal the phone showed the error page."""
    import http.server, tempfile, threading, shutil
    with tempfile.TemporaryDirectory() as tmp:
        site = pathlib.Path(tmp); shutil.copy(ROOT / 'sw.js', site / 'sw.js')
        (site / 'index.html').write_text("<!DOCTYPE html><meta charset=\"utf-8\"><title>t</title><body><p>GOOD COPY</p><script>navigator.serviceWorker.register('sw.js')</script>", encoding='utf-8')
        mode = {'error': False}
        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **k): super().__init__(*a, directory=str(site), **k)
            def log_message(self, *a): pass
            def do_GET(self):
                if not mode['error']: return super().do_GET()
                body = b'<!DOCTYPE html><title>t</title><body><p>ERROR PAGE</p>'; self.send_response(503); self.send_header('Content-Type', 'text/html'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); url = f'http://127.0.0.1:{srv.server_address[1]}/index.html'; up = True
        try:
            async with run.async_playwright() as p:
                b = await p.chromium.launch(channel='chrome', args=['--no-sandbox']); pg = await (await b.new_context()).new_page(); seen = []
                text = lambda: pg.evaluate("document.querySelector('p') ? document.querySelector('p').textContent : ''")
                await pg.goto(url); await pg.evaluate("navigator.serviceWorker.ready.then(() => new Promise((ok) => (navigator.serviceWorker.controller ? ok(1) : navigator.serviceWorker.addEventListener('controllerchange', () => ok(1)))))")
                await pg.goto(url); await pg.wait_for_timeout(400); seen.append(await text())                       # the worker answers this one and keeps it
                kept = await pg.evaluate("caches.match(location.href).then((r) => (r ? r.status : null))")
                mode['error'] = True; await pg.goto(url); await pg.wait_for_timeout(400); seen.append(await text())   # the server's error page, with a signal
                srv.shutdown(); srv.server_close(); up = False
                try: await pg.goto(url); await pg.wait_for_timeout(300); seen.append(await text())                    # no signal: the kept copy
                except Exception as e: seen.append('nothing: ' + str(e)[:60])
                await b.close(); return {'seen': seen, 'kept': kept}
        finally:
            if up: srv.shutdown(); srv.server_close()

async def v178_boat():
    """v178 (N671; the evening's measuring, item 3), the boat question in path finding. One villager's path to a tile thirty tiles off is searched while the traits book's entry for his kind counts how often it is asked for 'Float'; then the answer `floats` gives is compared with the book's for every kind of unit, asked in turn with nothing and a bare thing between, and for one thing whose kind is changed under it. In v177 the book was asked for every tile the search weighed, some thousands of times a path."""
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        a = await pg.evaluate("""(() => { const u = ECON.villagersOf(0)[0], S = TICKS[u.code], h = S.has; let n = 0; S.has = function (x) { if (x === 'Float') n++; return h.call(this, x); };
          let to = null; for (let d = 30; d > 8 && to == null; d--) for (const [x, y] of [[d, 0], [0, d], [-d, 0], [0, -d]]) { const k = fk.tileAt(u.bx + x * D.tile, u.by + y * D.tile); if (to == null && FK.walkable(k, u)) to = k; } n = 0; const p = FK.searchPath(u.k, (k) => k === to, to, D.tries.far, u), asked = n; delete S.has;
          const kinds = Object.keys(TICKS), wrong = []; for (const c of kinds) { FK.floats(null); FK.floats({}); if (FK.floats({ code: c }) !== TICKS[c].has('Float')) wrong.push(c); } for (const c of kinds) if (FK.floats({ code: c }) !== TICKS[c].has('Float')) wrong.push(c);
          const boat = kinds.find((c) => TICKS[c].has('Float')), o = { code: u.code }, turn = [FK.floats(o)]; o.code = boat; turn.push(FK.floats(o)); o.code = u.code; turn.push(FK.floats(o));
          return { asked, path: p ? p.length : 0, kinds: kinds.length, boats: kinds.filter((c) => TICKS[c].has('Float')).length, wrong, turn, none: [FK.floats(null), FK.floats(undefined), FK.floats({})] }; })()""")
        return a, pg.errors[:2]

async def v178_moon():
    """v178 (N671; the evening's measuring, item 1), the moon against the sun. The clock is set to the moments, found by search over two months, when the moon is nearest (a) first quarter with the sun six hours past noon, (b) last quarter with the sun six hours before noon, (c) first quarter with the sun nine hours past noon, (d) full with the sun at midnight; the moon's height is read at each. A quarter moon stands a quarter turn from the sun: on the meridian at sunset when waxing and at sunrise when waning, 90° less the latitude high (its own tilt is nil at the quarters); at (c) it is 45° of turn past the meridian. At (c), night, the shadow's direction is compared with the sun's shadow three hours past noon, where the moon then stands. In v177 the moon ran the other way: under the ground at (a), (b) and (c), and no moon's shadow at (c)."""
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        a = await pg.evaluate("""(() => { const day = D.day, turn = (x) => ((x % 1) + 1) % 1, off = (x) => Math.abs(turn(x + 0.5) - 0.5), t0 = K.t;
          const find = (ph, hr) => { let best = [9, 0]; for (let i = 0; i < 60 * 480; i++) { K.t = (i / 480) * day; const e = off(moonPhase() - ph) + off(dayPhase() - D.noon - hr); if (e < best[0]) best = [e, K.t]; } return best[1]; };
          const at = (t) => { K.t = t; climate(0); return { moon: +K.moonAlt.toFixed(1), sun: +K.alt.toFixed(1), phase: +moonPhase().toFixed(3), hour: +turn(dayPhase() - D.noon).toFixed(3), lit: +K.moonLit.toFixed(2) }; }, ang = () => { const [x, y, s] = shadowVec(1); return [Math.atan2(y, x), s]; };
          const o = { lat: D.lat, a: at(find(0.25, 0.25)), b: at(find(0.75, -0.25)), d: at(find(0.5, 0.5)) }; const tc = find(0.25, 0.375); o.c = at(tc); const [m, ms] = ang(); let sunT = 0, e0 = 9; for (let i = 0; i < 480; i++) { K.t = tc + (i / 480) * day; const e = off(dayPhase() - D.noon - 0.125); if (e < e0) { e0 = e; sunT = K.t; } } o.sun3 = at(sunT); const [s3] = ang();
          o.shadow = { moonCasts: +ms.toFixed(3), apart: +(off((m - s3) / (2 * Math.PI)) * 360).toFixed(1) }; K.t = t0; climate(0); return o; })()""")
        return a, pg.errors[:2]

HTAP = "(v) => { const b = [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v === v); if (!b) return 'no button ' + v; b.click(); return true; }"
HTAPAT = """async ([vx, vy]) => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(vx, vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy, bubbles: true })); cv.setPointerCapture = cap; await wait(300); return true; }"""
HLOOK = "(() => { const far = (u) => Math.hypot(u.bx - Z4P[Z4.indexOf(u)][0], u.by - Z4P[Z4.indexOf(u)][1]) / D.tile, r = { job: [...new Set(Z4.map((u) => u.job))].sort().join('+'), hold: Z4.filter((u) => u.stand).length, moved: +Math.max(...Z4.map(far)).toFixed(1), picked: fk.picked().filter((u) => Z4.includes(u)).length, there: Z4.filter((u) => u.goal != null && Math.abs(u.k % fk.N - u.goal % fk.N) <= 3 && Math.abs(Math.floor(u.k / fk.N) - Math.floor(u.goal / fk.N)) <= 3).length, said: (document.querySelector('#say, .say, #note, .note') || {}).textContent || '' }; window.Z4P = Z4.map((u) => [u.bx, u.by]); return r; })()"
async def v178_hold():
    """v178 (N672), Hold as one button. Twelve of his archers stand idle by his town, at peace with all. By the War card (War, Archers, then the card's Hold) and then by the bar's Hold (the same pick, the verb the bar's button runs), the same five steps: Hold; Hold again; Hold and a tap on the map some ten tiles off, then forty seconds; a second tap on the map back the other way, two seconds of marching, and Hold; Hold again. After each: their jobs, how many are on hold, the farthest any moved since the last look, how many are still picked, how many are within three tiles of where they were sent. v180 (N674): Hold only sets, so the second tap leaves them held; they are then sent at a foe thirty tiles off and are on hold still; and Release, which stands where Stop does in the pad while any is held, takes hold off."""
    async with run.game(SEED, test=True) as pg:
        J = pg.evaluate; await J("[1, 2, 3].forEach((s) => WAR.treaty(0, s, 'peace'))"); await run.step(pg, 5)
        await J("""(() => { const tc = fk.seatOf(0), c = Object.keys(fk.SH).find((c) => fk.SH[c].class === 'Archers'); for (const u of fk.units().filter((u) => u.side === 0 && fk.SH[u.code].class === 'Archers')) WAR.die(u, null, 'test'); window.Z4 = []; for (let i = 0; i < 12; i++) Z4.push(fk.spawn(c, 0, fk.tileAt(tc.bx + (8 + (i * 5) % 7) * D.tile, tc.by + (8 + (i * 3) % 6) * D.tile), fk.rng)); window.Z4P = Z4.map((u) => [u.bx, u.by]); return 1; })()""")
        await run.step(pg, 3); await J(HLOOK); out = {}
        PICK = "(() => { if (!document.querySelector('[data-v=\"mwho|Archers|\"]')) document.querySelector('[data-v=\"war||\"]').click(); if (!fk.picked().some((u) => Z4.includes(u))) document.querySelector('[data-v=\"mwho|Archers|\"]').click(); const c = Z4.reduce((a, u) => [a[0] + u.vx / Z4.length, a[1] + u.vy / Z4.length], [0, 0]); cam.x = c[0]; cam.y = c[1]; return fk.picked().filter((u) => Z4.includes(u)).length; })()"
        FREE = {'card': "document.querySelector('[data-v^=mfree]').click()", 'bar': "MENU.act('mfree')"}
        PAD = "['mfree', 'mpause'].map((v) => !!document.querySelector('[data-v^=' + v + ']'))"
        for way, HOLD in (('card', "document.querySelector('[data-v^=mhold]').click()"), ('bar', "MENU.act('holdP')")):
            o = out[way] = {}; o['picked'] = await J(PICK); o['pad before'] = await J(PAD)
            await J(HOLD); await run.step(pg, 4); o['1 hold'] = await J(HLOOK); o['pad held'] = await J(PAD)
            await J(HOLD); await run.step(pg, 1); o['2 again'] = await J(HLOOK)
            o['3 pick kept'] = await J("fk.picked().filter((u) => Z4.includes(u)).length"); await J(HTAPAT, await J("[cam.x + 90, cam.y + 20]")); await run.step(pg, 2); o['3 sent'] = await J(HLOOK); await run.step(pg, 40); o['3 arrived'] = await J(HLOOK)
            await J(PICK); await J(HTAPAT, await J("[cam.x - 90, cam.y - 20]")); await run.step(pg, 2); o['4 marching'] = await J(HLOOK); await J(PICK); await J(HOLD); await run.step(pg, 4); o['4 stopped'] = await J(HLOOK)
            o['foe'] = await J("(() => { const c = Object.keys(fk.SH).find((c) => fk.SH[c].class === 'Foot'), e = fk.spawn(c, 2, fk.tileAt(Z4[0].bx + 30 * D.tile, Z4[0].by), fk.rng); window.Z4E = e; e.hp = e.hpMax = 9999; WAR.treaty(0, 2, 'war'); const O = WAR.order(Z4, e); return [!!O, Math.round(Math.hypot(e.bx - Z4[0].bx, e.by - Z4[0].by) / D.tile)]; })()")
            await run.step(pg, 6); o['5 sent at a foe'] = await J(HLOOK); await J("(() => { fk.harm(Z4E, Z4E.hp); WAR.die(Z4E, null, 'test'); WAR.treaty(0, 2, 'peace'); })()"); await run.step(pg, 3)
            await J(PICK); await J(FREE[way]); await run.step(pg, 1); o['6 release'] = await J(HLOOK); o['pad after'] = await J(PAD)
        return out, pg.errors[:2]

async def v179_ferry():
    """v179 (N673), the ferry and the island. On the kept seed's map, a Dock and a ferry by it. (a) The ferry is put out on the water 9 to 11 tiles from the shore, six swordsmen, two villagers and a rider stand on that shore picked, and the ferry is tapped: whether it comes, how far it lay and lies, who is aboard after. (b) What it says of itself with them aboard, as its card and as an enemy would read it, and how full it reckons itself: empty, with them, and with three more riders sent who do not all fit. (c) It is sent at land that lies 10 to 14 tiles from the nearest water it can float on: who is still aboard when it stops, and whether those set down stand on land. (d) Ground no villager and no Town Center of his can walk to: why a house may not be built there, then a villager is stood on it and it is asked again. Drawn twice with the ferry picked, for the light and the rings."""
    TAPAT = """async ([vx, vy]) => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(vx, vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy, bubbles: true })); cv.setPointerCapture = cap; await wait(300); return true; }"""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); o = {}
        o['dock'] = await J(BOAT_SITE, 0)
        o['men'] = await J("""(() => { for (const u of units.slice()) if (u.side === 0 && units.filter((v) => v.side === 0).length > 4) { fk.harm(u, u.hp); WAR.die(u, null, 'test'); } const b = ECON.spawnBy(DKS[0], 'UB3'); window.FB = b; if (!b) return null; const N = fk.N, land = fk.freeBy(b.k, { code: 'UM6', side: 0 }, true), mk = (c) => fk.spawn(c, 0, fk.freeBy(land, { code: c, side: 0 }, true) ?? land, fk.rng), gap = (p, q) => Math.hypot((p % N) - (q % N), Math.floor(p / N) - Math.floor(q / N));
          window.MEN = [...[0, 1, 2, 3, 4, 5].map(() => mk('UM6')), mk('UV'), mk('UV'), mk('UM3')]; window.MORE = [mk('UM3'), mk('UM3'), mk('UM3')]; window.LAND0 = land; window.GAP = gap; window.FILL = [MENU.ferryFill(b)];
          let out = -1; for (let k = 0; k < N * N && out < 0; k++) if (afloat(k, b) && gap(k, land) >= 9 && gap(k, land) <= 11 && fk.findPath(b.k, (q) => q === k, k, undefined, b)) out = k; if (out < 0) return 'no water 9 to 11 tiles out';
          [b.bx, b.by] = fk.tileMid(out); fk.place(b); b.path = null; b.job = 'idle'; fk.pause(false); cam.x = b.vx; cam.y = b.vy; cam.z = 1.2; FK.select(MEN); MENU.render(true); draw(); draw(); return [afloat(b.k, b), +gap(b.k, land).toFixed(1), D.boat.come, D.boat.plank]; })()""")
        await J(TAPAT, await J("[FB.vx, FB.vy]")); o['meet'] = await J("[MEN.filter((u) => u.ferry === FB).length, !!FB.path, FB.job]"); await J("fk.pause(true)"); await run.step(pg, 30)
        o['met'] = await J("[MEN.filter((u) => u.inside === FB).length, +GAP(FB.k, LAND0).toFixed(1)]")
        o['says'] = await J("(() => { FILL.push(MENU.ferryFill(FB)); const mine = MENU.ferrySay(FB, true), theirs = MENU.ferrySay(FB, false); return [mine, theirs, Math.round(ECON.laden(FB)), fk.stat('UB3', 0, 'load')]; })()")
        await J("ECON.boardFerry(MORE, FB)"); await run.step(pg, 15); o['fill'] = await J("(() => { FILL.push(MENU.ferryFill(FB)); return [FILL, MORE.filter((u) => u.inside === FB).length, Math.round(fk.stat('UB3', 0, 'load') - ECON.laden(FB)), Math.min(...ECON.aboard(FB).map((u) => fk.massOf(u.code))), D.boat.near]; })()")
        o['drawn'] = await J("(() => { fk.pause(false); FK.select([FB]); MENU.render(true); cam.x = FB.vx; cam.y = FB.vy; const m = fk.made(); draw(); draw(); fk.pause(true); return [FK.picked().includes(FB) || MENU.S.subject === FB, fk.made() - m >= 0]; })()")
        o['far'] = await J("""(() => { const N = fk.N, b = FB, man = { code: 'UM6', side: 0 }; let best = -1, bd = 1e9; for (let k = 0; k < N * N; k += 2) { if (!(H[k] > 0) || !fk.walkable(k, man)) continue; const w = fk.freeBy(k, b); if (w == null) continue; const d = GAP(k, w), far = GAP(k, b.k); if (d < 10 || d > 14 || far >= bd || !fk.findPath(b.k, (q) => q === w, w, undefined, b)) continue; bd = far; best = k; } if (best < 0) return 'no such land'; window.LAND2 = best; const n0 = ECON.aboard(b).length; WAR.order([b], null, best); return [+GAP(best, fk.freeBy(best, b)).toFixed(1), n0, b.landAt === best]; })()""")
        for _ in range(20):
            await run.step(pg, 6)
            if await J("!FB.path"): break
        await run.step(pg, 2)
        o['down'] = await J("(() => { const A = [...MEN, ...MORE].filter((u) => u.hp > 0 && !u.inside), near = A.filter((u) => GAP(u.k, FB.k) <= D.boat.plank + 2); return [ECON.aboard(FB).length, near.length, near.every((u) => H[u.k] > 0 && fk.walkable(u.k, u)), !!FB.path]; })()")
        o['isle'] = await J("""(() => { const N = fk.N, R = FK.reach(0), man = { code: 'UV', side: 0 }, code = Object.values(fromBook('screen').tabs).flat().find((c) => fk.B[c] && !fk.SH[c].ticks.includes('Shore') && !fk.SH[c].ticks.includes('Line')), why = (k) => ECON.placeWhy(0, code, k % N, Math.floor(k / N)), word = fromBook('words'); let spot = -1, was = null;
          for (let k = 0; k < N * N && spot < 0; k += 3) if (H[k] > 0 && !R.has(k) && fk.walkable(k, man)) { const w = why(k); if (w && w.includes('can walk there')) { spot = k; was = w; } }
          if (spot < 0) return 'no ground out of reach'; const v = fk.spawn('UV', 0, spot, fk.rng); window.ISLE = [spot, code]; return [code, was, R.has(spot), GAP(v.k, spot) <= 2]; })()""")
        await run.step(pg, 1)
        if isinstance(o['isle'], list): o['isle'].append(await J("(() => { const [k, code] = ISLE, N = fk.N; return [FK.reach(0).has(k), ECON.placeWhy(0, code, k % N, Math.floor(k / N))]; })()"))
        return o, pg.errors[:2]

async def v179_isle():
    """v179 (N673: "why can't my villagers build on an enemy island?"), on the Islands land of the kept seed. A spot of walkable land his Town Center's ground does not reach, where a building is refused because no villager can walk there; one of his villagers is stood on it, a second passes, and the same spot is asked again. In v178 the answer stayed the same."""
    async with run.game(SEED, test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2)
        a = await J("""(() => { fk.reset(%d, 'islands'); fk.fog(false); const N = fk.N, R = FK.reach(0), man = { code: 'UV', side: 0 }, codes = Object.values(fromBook('screen').tabs).flat().filter((c) => fk.B[c] && !fk.SH[c].ticks.includes('Shore') && !fk.SH[c].ticks.includes('Line') && !fk.SH[c].ticks.includes('Span'));
          for (let k = 0; k < N * N; k += 3) if (H[k] > 0 && !R.has(k) && fk.walkable(k, man)) for (const code of codes.slice(0, 6)) { const w = ECON.placeWhy(0, code, k %% N, Math.floor(k / N)); if (w && w.includes('can walk there')) { const v = fk.spawn('UV', 0, k, fk.rng); window.ISLE = [k, code, v]; return { kind: fk.mapKind(), code, was: w, reached: R.has(k), on: Math.hypot((v.k %% N) - (k %% N), Math.floor(v.k / N) - Math.floor(k / N)) }; } }
          return { kind: fk.mapKind(), none: true }; })()""" % SEED)
        await run.step(pg, 1)
        if not a.get('none'): a['now'] = await J("(() => { const [k, code, v] = ISLE, N = fk.N; return [FK.reach(0).has(v.k), ECON.placeWhy(0, code, k % N, Math.floor(k / N))]; })()")
        return a, pg.errors[:2]

async def v176_snow():
    """v176 (N668; D488), snow on the trees by a formula. With the game paused the rule is stepped by hand: light snow in calm air at 6 degrees of frost against the closed form of the source's rule, and the looks it passes; a wind of 10 m/s, then of 4; air at 2 degrees; the hold at a step; a spruce's and a bare oak's picture at each look, by their white; ground white and trees dark, and the other way round; a save; then two seconds of play with snow falling."""
    out = {'errors': []}
    async with run.game(SEED, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("(fk.pause(true), 1)")
        out['book'] = await J("(() => { const C = D.canopy, hour = D.day / D.clock[0]; window.Q7 = { hour, set: (T, wind, snowing) => Object.assign(K, { temp: T, wind, snowing }), run: (n) => { for (let i = 0; i < n; i++) fk.canopy(1); return K.canopy; }, white: (v) => { const c = drawnNode('tree', v, 4) /* v193: the game's own drawing of the tree, which stands in until his pictures are read; his pictures' snow is v193's test */, d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 200 && d[i] > 215 && d[i + 1] > 215 && d[i + 2] > 215) n++; return n; } }; return [+fk.canCold.toFixed(2), +fk.canMost(-6).toFixed(2), +fk.canMost(0).toFixed(2), hour, D.weather.snow.most]; })()")
        out['fill'] = await J("(() => { K.canopy = 0; K.look = 0; Q7.set(-6, 0, 0.2); const most = fk.canMost(-6), q = Math.exp((-D.canopy.contact * D.weather.snow.most * 0.2) / (Q7.hour * most)), at = [], steps = []; let worst = 0, look = 0; for (let n = 1; n <= 500; n++) { const I = Q7.run(1), want = most * (1 - q ** n); worst = Math.max(worst, Math.abs(I - want)); if (K.look !== look) { steps.push([n, K.look, +fk.canShare().toFixed(3)]); look = K.look; } if (n === 20 || n === 100 || n === 500) at.push(+fk.canShare().toFixed(3)); } return [worst < 1e-9, at, steps, K.look]; })()")
        out['wind'] = await J("(() => { Q7.set(-6, 10, 0); const a = K.canopy, b = Q7.run(100), want = Math.exp((-10 / D.canopy.cv) * ((D.weather.perHour * D.weather.km) / Q7.hour) * 100); Q7.set(-6, -4, 0); const c = Q7.run(100); return [+(b / a).toFixed(4), +want.toFixed(4), c === b]; })()")
        out['warm'] = await J("(() => { Q7.set(2, 0, 0); const a = K.canopy, b = Q7.run(100), want = Math.exp((-(2 - D.canopy.tm) / D.canopy.ct) * ((D.weather.perHour * D.weather.km) / Q7.hour) * 100); Q7.set(-3, 0, 0); const c = Q7.run(100); return [+(b / a).toFixed(4), +want.toFixed(4), c === b]; })()")
        out['hold'] = await J("(() => { const L = D.canopy.looks, at = (share, look) => { Q7.set(-6, 0, 0); K.canopy = share * fk.canCold; K.look = look; fk.canopy(0); return K.look; }; return [at(L[1] - 0.02, 2), at(L[1] - 0.04, 2), at(L[1] - 0.02, 1), at(L[1] + 0.001, 1)]; })()")
        out['drawn'] = await J("(() => { const V = fromBook('sprites').trees.variants, K0 = K.t; K.t = (3.5 - D.startIn) * D.season; const row = (v) => [0, 1, 2, 3].map((k) => { K.look = k; return Q7.white(v); }), names = [7, 9, 10, 0].map((i) => fromBook('sprites').trees.kinds[i].name.split(' ').at(-1)), w = [7, 9, 10, 0].map((i) => row(i * V)); K.t = K0; return [names, w]; })()")
        out['split'] = await J("(() => { const V = fromBook('sprites').trees.variants, cov = fromBook('ground').snow.covers, K0 = K.t; K.snow = 3; K.canopy = 0; K.look = 0; const a = [K.snow > cov, Q7.white(7 * V) > 0]; K.snow = 0; K.look = 2; const b = [K.snow > cov, Q7.white(7 * V) > 0]; K.t = (2.9 - D.startIn) * D.season; K.look = 0; const leaf = (v) => { const c = drawnNode('tree', v, 4), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 0) n++; return n; }, l0 = leaf(0); K.snow = 3; const l1 = leaf(0); K.look = 2; const l2 = leaf(0); K.snow = 0; const l3 = leaf(0); K.t = K0; return [a, b, [l0 > l1, l3 > l2, l0 - l1 === l3 - l2]]; })()")
        out['save'] = await J("(() => { K.canopy = 6.5; K.look = 2; const S = JSON.parse(pack()); K.canopy = 0; K.look = 0; fk.resume(S); return [K.canopy, K.look]; })()")
        await J("(() => { fk.pause(false); K.canopy = 0; K.look = 0; Q7.set(-6, 0, 0.5); K.wetHour = true; K.I = 0.5; return 1; })()"); await run.step(pg, 2)
        out['play'] = await J("[K.canopy > 0, +K.canopy.toFixed(3), K.snowing > D.air.wet]")
        out['errors'] += pg.errors[:2]
    return out, out['errors']

async def v175_lords():
    """v175 (N664), the computers take and use vassals. The Raiders and the Red Raiders at war, the Red Raiders' army gone, ten of the Raiders' swordsmen by their Town Center: the Red Raiders become the Raiders' vassal and he is told. Ten of the Raiders' by his own Town Center with his army gone: the economy's rule would let them make him yield, and they do not ask. The Raiders, at war and under their aim, levy half of the Red Raiders' six spearmen at home; with the vassal loyal at 60 and their own stores empty they demand twice and stop; at peace with everyone they send the levy home (the stances are set and the lord's own rule is run in the same breath: left to the clock, the league of the others against the leader has them at war again within a beat). Allied to the Rivals with twice their army, the Raiders do not make them a vassal, though the economy's rule would let them. (The Raiders' own diplomacy is switched off for the test, so the stances stay as the test sets them: left on, a computer at peace with everyone and this strong gives notice of a new war within seconds.)"""
    out = {'errors': []}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135); await J("(AI.per(1).diplo = false, 1)")
        out['before'] = await J("(() => { for (const [a, b] of [[1, 2], [1, 0]]) if (!WAR.atWar(a, b)) WAR.treaty(a, b, 'war'); if (WAR.stance(1, 3) !== 'peace') WAR.treaty(1, 3, 'peace'); for (const s of [0, 1, 2, 3]) for (const u of WAR.armyOf(s)) WAR.die(u, null, 'test'); const by = (q, dy) => { const k = fk.seatOf(q), U = Array.from({ length: 10 }, (_, i) => fk.spawn('UM6', 1, fk.tileAt(k.bx + (i - 5) * D.tile, k.by + dy * D.tile), fk.rng)); for (const u of U) u.hp = u.hpMax = 9999; Q5.still(U); return U; }; window.Q6 = { M: by(2, 7), H: by(0, 9), n: () => ECON.levyOf(1, 2).length }; return [ECON.surrenderWhy(1, 2), ECON.surrenderWhy(1, 0), SIDES[2].lord == null, SIDES[0].lord == null]; })()")
        await run.step(pg, 4)
        out['took'] = await J("[SIDES[2].lord, WAR.stance(1, 2), Y.said(/became a vassal of/), SIDES[0].lord == null, ECON.surrenderWhy(1, 0), Math.round(SIDES[2].loyal)]")
        await J("(() => { const k = fk.seatOf(2); Q6.L = Array.from({ length: 6 }, (_, i) => fk.spawn('UM1', 2, fk.tileAt(k.bx + (i - 3) * D.tile, k.by - 5 * D.tile), fk.rng)); return 1; })()"); await run.step(pg, 4)
        out['levy'] = await J("[Q6.n(), Q6.L.filter((u) => u.side === 1 && u.levy === 2).length, Q6.L.filter((u) => u.side === 2).length, AI.aim(1) > WAR.armyOf(1).length]")
        await J("(() => { SIDES[2].loyal = 60; for (const y of ECON.YIELDS) { SIDES[2].store[y] = 500; SIDES[1].store[y] = 0; } Q6.d0 = SIDES[2].demands.length; return 1; })()"); await run.step(pg, 3); mid = await J("[SIDES[2].demands.length - Q6.d0, Math.round(SIDES[2].loyal), AI.mind[1].need]"); await run.step(pg, 9)
        out['demand'] = [mid] + await J("[SIDES[2].demands.length - Q6.d0, Math.round(SIDES[2].loyal), +(D.vassal.tribute.push * D.vassal.calm).toFixed(1), Q6.n()]")
        out['home'] = await J("(() => { for (const q of [0, 3]) if (WAR.stance(1, q) !== 'peace') WAR.treaty(1, q, 'peace'); AI.lordship(1); return [Q6.n(), Q6.L.filter((u) => u.side === 2 && !u.levy).length, WAR.atWar(1, 0) || WAR.atWar(1, 3), SIDES[2].lord]; })()")
        out['overlord'] = await J("(() => { WAR.treaty(1, 3, 'ally'); const why = ECON.overlordWhy(1, 3); AI.lordship(1); AI.lordship(1); return [WAR.stance(1, 3), why, SIDES[3].lord == null, SIDES[1].lord == null, SIDES[2].lord]; })()")
        out['errors'] += pg.errors[:2]
    return out, out['errors']

async def v175_home():
    """v175 (N664), the computers use the Defend ring and the mass garrison. A raid: one of his swordsmen strikes a rival's lumber camp fifty tiles from its Town Center; the rival, with ten swordsmen at home and a guard share of three tenths, posts two on the camp; a save keeps the post; the raider dead and a minute gone, they go home. Eight raiders at once get no post. Manning: with his twelve cataphracts standing in reach of a rival's Town Center, its six archers go into its Watchtower and Town Center and its swordsmen stay out; one swordsman of his sends nobody in; the foe gone a minute, they come out."""
    out = {'errors': []}
    Q = "(() => { window.Q9 = { set: (s) => { const h = fk.seatOf(s), T = D.tile, N = fk.N, d = Math.hypot(fk.MID - h.bx, fk.MID - h.by), ux = (fk.MID - h.bx) / d, uy = (fk.MID - h.by) / d; Object.assign(Q9, { s, h, at: (r, o = 0) => fk.tileAt(h.bx + (ux * r - uy * o) * T, h.by + (uy * r + ux * o) * T), mk: (c, side, r, o, n) => Array.from({ length: n }, (_, i) => fk.spawn(c, side, Q9.at(r + (i % 5) * 0.7, o + Math.floor(i / 5) * 0.7), fk.rng)), put: (code, r) => { const k0 = Q9.at(r), i0 = k0 % N, j0 = (k0 - i0) / N; for (let q = 0; q < 14; q++) for (let b = -q; b <= q; b++) for (let a = -q; a <= q; a++) if (Math.max(Math.abs(a), Math.abs(b)) === q && ECON.canPlace(code, i0 + a, j0 + b, s, true)) { const t = ECON.site(s, code, i0 + a, j0 + b); t.done = 1; return t; } return null; } }); for (const u of WAR.armyOf(s)) WAR.die(u, null, 'test'); if (WAR.stance(0, s) !== 'war') WAR.treaty(0, s, 'war'); return 1; }, on: (t) => units.filter((u) => u.side === Q9.s && u.esc === t && u.hp > 0), far: (U, t) => +Math.max(...U.map((u) => fk.dist(u, t) / D.tile)).toFixed(1), in: () => units.filter((u) => u.side === Q9.s && ECON.soldier(u.code) && u.hp > 0 && (u.inside || u.den)), kill: (F) => { for (const f of F) if (!f.gone) WAR.die(f, null, 'test'); } }; return 1; })()"
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135); await J(Q)
        await J("(() => { Q9.set(1); AI.per(1).guard = 0.3; Q9.MY = Q9.mk('UM6', 1, 6, 0, 10); Q9.C = Q9.put('BI2', 50); return 1; })()"); await run.step(pg, 1); await J("(() => { Q9.C.hp = Q9.C.hpMax = 3000; return 1; })()"); await run.step(pg, 2)
        out['laid'] = await J("[!!Q9.C, Q9.C ? +(fk.dist(Q9.C, Q9.h) / D.tile).toFixed(0) : 0, WAR.armyOf(1).length, Q9.on(Q9.C).length]")
        await J("(() => { const c = Q9.C; Q9.F = [fk.spawn('UM6', 0, fk.tileAt(c.bx + 3 * D.tile, c.by + 3 * D.tile), fk.rng)]; for (const f of Q9.F) WAR.fight(f, c, true); Q9.hp = c.hp; return 1; })()"); await run.step(pg, 12)
        out['posted'] = await J("(() => { const G = Q9.on(Q9.C); Q9.G = G; return [G.length, Q9.C.hp < Q9.hp, AI.mind[1].post === Q9.C, +(WAR.power(G) / WAR.power(Q9.F)).toFixed(2), G.every((u) => Q9.MY.includes(u))]; })()")
        out['save'] = await J("(() => { const S = JSON.parse(pack()); fk.resume(S); const C = fk.blds().find((b) => b.code === 'BI2' && b.side === 1 && units.some((u) => u.esc === b)); Q9.h = fk.seatOf(1); const ok = !!C && AI.mind[1].post === C && AI.mind[1].raid.b === C; if (C) { Q9.C = C; Q9.G = Q9.on(C); Q9.F = units.filter((u) => u.side === 0 && u.code === 'UM6' && fk.dist(u, C) < 12 * D.tile); Q9.MY = WAR.armyOf(1); } return [ok, Q9.G.length, Q9.F.length]; })()")
        met = 0
        for _ in range(75):
            await run.step(pg, 2); met = max(met, await J("Q9.G.filter((u) => u.hp > 0 && u.target && Q9.F.includes(u.target)).length"))
            if not await J("Y.live(Q9.F).length"): break
        out['met'] = [met] + await J("[Y.live(Q9.F).length, Q9.on(Q9.C).length, Q9.far(Y.live(Q9.G), Q9.C)]")
        await J("(Q9.kill(Q9.F), 1)"); last = await J("AI.mind[1].postT"); held = last
        for _ in range(90):
            if not await J("Q9.on(Q9.C).length"): break
            held = await J("K.t"); await run.step(pg, 1)
        out['freed'] = [[round(held - last, 1), round(await J("K.t") - last, 1)]] + await J("[Q9.on(Q9.C).length, AI.mind[1].post == null, Y.live(Q9.G).filter((u) => u.job === 'rout' || fk.dist(u, Q9.h) < 20 * D.tile).length, Y.live(Q9.G).length]")
        await run.step(pg, 60); out['home'] = await J("[Q9.far(Y.live(Q9.G), Q9.h) < 20, Y.live(Q9.G).filter((u) => u.esc).length]")
        await J("(() => { const c = Q9.C; Q9.F = Array.from({ length: 8 }, (_, i) => fk.spawn('UM6', 0, fk.tileAt(c.bx + (3 + i % 4) * D.tile, c.by + (3 + Math.floor(i / 4)) * D.tile), fk.rng)); for (const f of Q9.F) WAR.fight(f, c, true); Q9.hp = c.hp; return 1; })()"); await run.step(pg, 12)
        out['wave'] = await J("[Q9.C.gone || Q9.C.hp < Q9.hp, units.filter((u) => u.side === 1 && u.esc).length, AI.mind[1].post == null]")
        out['errors'] += pg.errors[:2]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135); await J(Q)
        await J("(() => { Q9.set(2); Q9.W = Q9.put('BW3', 9); Q9.A = Q9.mk('UM2', 2, 5, 0, 6); Q9.S = Q9.mk('UM6', 2, 5, 3, 2); Q9.F = Q9.mk('UM6', 0, 30, 0, 1); Q5.still(Q9.F); return 1; })()"); await run.step(pg, 1); await J("(() => { Q9.W.hp = Q9.W.hpMax = 9999; return 1; })()"); await run.step(pg, 7)
        out['few'] = await J("[!!Q9.W, ECON.roomIn(Q9.W), ECON.roomIn(Q9.h), Q9.in().length, AI.mind[2].manT != null]")
        await J("(() => { Q9.kill(Q9.F); Q9.F = Q9.mk('UM3', 0, 30, 0, 12); Q5.still(Q9.F); Q9.w = +(WAR.power(Q9.F) / WAR.power([...Q9.A, ...Q9.S])).toFixed(1); return 1; })()"); peak = [0]
        for _ in range(10):
            await run.step(pg, 2); cur = await J("(() => { const I = Q9.in(); return [I.filter((u) => u.inside).length, I.every((u) => Q9.A.includes(u)), I.filter((u) => u.inside === Q9.W).length, I.filter((u) => u.inside === Q9.h).length, ECON.within(Q9.W), Q9.S.filter((u) => u.inside || u.den).length, Q9.w]; })()")
            if cur[0] > peak[0]: peak = cur
        out['manned'] = peak
        await J("(Q9.kill(Q9.F), 1)"); await run.step(pg, 30); half = await J("Q9.in().length"); await run.step(pg, 40)
        out['out'] = [half] + await J("[Q9.in().length, Y.live(Q9.A).length, Y.live(Q9.A).filter((u) => u.hid).length, AI.mind[2].manT == null]")
        out['errors'] += pg.errors[:2]
    return out, out['errors']

async def v174_vassal():
    """v174 (N663), vassals and tribute return. On the Talk section of his Town Center with a rival picked: the first tile by what the rival is to him; Yield refused and why, then taken with ten of his swordsmen by their Town Center and their army gone; the vassal's four tiles; a demand, forced tribute, a levy and its sending home, and ties cut on the second tap."""
    out = {'errors': []}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        await J("(() => { window.Q4 = { q: 2, tiles: () => { MENU.render(true); return [...document.querySelectorAll('[data-v]')].filter((x) => x.offsetParent !== null && x.dataset.v.startsWith('stance|')).map((x) => x.dataset.v.split('|')[1]); }, text: (k) => { MENU.render(true); const b = [...document.querySelectorAll('[data-v]')].find((x) => x.offsetParent !== null && x.dataset.v === 'stance|' + k + '|2'); return b ? b.textContent.trim().replace(/\\s+/g, ' ') : null; }, open: () => { Z.home(); fk.select(null); Z.mt(fk.seatOf(0)); Z.tap('ctab|Talk|'); MENU.render(true); const ok = Z.tap('who|2'); MENU.render(true); return ok; } }; return 1; })()")
        out['open'] = await J("[Q4.open(), WAR.stance(0, 2), Q4.tiles()]")
        out['peace'] = await J("(() => { const st = WAR.stance(0, 3); MENU.S.who = 3; const t = Q4.tiles(); MENU.S.who = 2; return [st, t]; })()")
        if (await J("WAR.stance(0, 2)")) != 'war': await J("(WAR.treaty(0, 2, 'war'), 1)")
        out['refused'] = await J("[Q4.tiles(), ECON.surrenderWhy(0, 2), Y.tile('stance|yield|2')]")
        await J("(() => { const k = fk.seatOf(2); for (const u of WAR.armyOf(2)) WAR.die(u, null, 'test'); Q4.M = Array.from({ length: 10 }, (_, i) => fk.spawn('UM6', 0, fk.tileAt(k.bx + (i - 5) * D.tile, k.by + 7 * D.tile), fk.rng)); for (const u of Q4.M) { u.hp = u.hpMax = 9999; } return 1; })()"); await run.step(pg, 1)
        out['yield'] = await J("(() => { const why = ECON.surrenderWhy(0, 2); Q4.open(); const ok = Z.tap('stance|yield|2'); return [why, ok, SIDES[2].lord, Y.said(/kneel/), WAR.stance(0, 2)]; })()")
        out['vassal'] = await J("(() => { const t = Q4.tiles(), info = [...document.querySelectorAll('#base .cell, #base .info, #base [class*=info]')].map((x) => x.textContent).find((x) => /loyal \\d+%/.test(x)) || ''; return [t, info.replace(/\\s+/g, ' ').trim().slice(-9), Q4.text('tribute')]; })()")
        out['demand'] = await J("(() => { SIDES[2].store.wood = 500; SIDES[2].store.food = 50; SIDES[2].store.gold = 20; SIDES[2].store.stone = 5; const a = [Q4.text('demand'), Math.round(SIDES[0].store.wood), Math.round(SIDES[2].loyal)]; Z.tap('stance|demand|2'); return [...a, Math.round(SIDES[0].store.wood) - a[1], Math.round(SIDES[2].store.wood), Math.round(SIDES[2].loyal), Y.said(/hand over/)]; })()")
        out['tribute'] = await J("(() => { const why = ECON.tributeWhy(0, 2); Z.tap('stance|tribute|2'); return [why, SIDES[2].forced > K.t, Y.said(/pay double/), ECON.tributeWhy(0, 2) !== '']; })()")
        out['levy'] = await J("(() => { const k = fk.seatOf(2); Q4.L = Array.from({ length: 6 }, (_, i) => fk.spawn('UM1', 2, fk.tileAt(k.bx + (i - 3) * D.tile, k.by - 5 * D.tile), fk.rng)); const a = [Q4.text('levy'), ECON.levyRoom(0, 2)]; Z.tap('stance|levy|2'); const n = Q4.L.filter((u) => u.side === 0 && u.levy === 2).length, b = Q4.text('levy'); Z.tap('stance|levy|2'); return [...a, n, b, Q4.L.filter((u) => u.side === 2).length, Y.said(/march to you/), Y.said(/go home/)]; })()")
        a = await J("(() => { Z.tap('stance|free|2'); return [Q4.text('free'), SIDES[2].lord]; })()"); await pg.wait_for_timeout(700)
        b = await J("(() => { Z.tap('stance|free|2'); return [SIDES[2].lord, WAR.stance(0, 2), Q4.tiles()]; })()")
        out['free'] = [a, b]
        out['errors'] += pg.errors[:2]
    return out, out['errors']
async def v173_sound():
    """v173 (N662), the eight sounds written and never played. The sound chosen for each event, asked of the sound module; that no sound in the book is left unplayed; and the events raised live: a stampede forced, a sinkhole, the circus, an arquebusier and a bombard firing, zeal raised at a Temple, a side made his vassal."""
    out = {'errors': []}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        out['table'] = await J("(() => { window.Q3 = { A: Y.mk('UM9', 0, 4, -14, 1)[0], B: Y.mk('UM14', 0, 7, -14, 1)[0], C: Y.mk('UM2', 0, 10, -14, 1)[0] }; const f = SOUND.soundFor; return [['ev.stampede'], ['trample'], ['ev.sinkhole'], ['ev.circus'], ['wolves'], ['zeal'], ['tribute'], ['loose', Q3.A], ['loose', Q3.B], ['loose', Q3.C], ['hitRanged', Q3.C, Q3.A], ['hitRanged', Q3.C, Q3.B], ['hitRanged', Q3.A, Q3.C], ['shot', fk.seatOf(0)], ['raid']].map((a) => f(...a) || ''); })()")
        out['unplayed'] = await J("(() => { const HB = fk.HB, rec = Object.keys(HB).filter((k) => Array.isArray(HB[k]) && Array.isArray(HB[k][1])), used = new Set([...Object.values(HB.on), ...Object.values(HB.missile).flat(), ...Object.values(fk.SH).flatMap((x) => [x.sound, x.voice]), 'bird', 'cricket', 'wind']); return [rec.length, rec.filter((k) => !used.has(k))]; })()")
        await J("(() => { window.EV7 = []; fk.on('event', (e, t, u) => { if (/^ev\\.|^trample$|^loose$|^hitRanged$|^zeal$|^tribute$/.test(e)) EV7.push([e, (t && t.code) || null, (u && u.code) || null]); }); Q3.n = (e, a, b) => EV7.filter((x) => x[0] === e && (a === undefined || x[1] === a) && (b === undefined || x[2] === b)).length; Q3.force = (k) => { K.ev.cur = null; K.ev.warned = k; K.ev.next = K.t; }; Q3.force('stampede'); return 1; })()"); await run.step(pg, 16)
        out['stampede'] = await J("[Q3.n('ev.stampede'), Q3.n('trample') > 3, K.ev.cur ? K.ev.cur.kind : null]")
        await J("(() => { D.events.rows.sinkhole.need = null; Q3.force('sinkhole'); })()"); await run.step(pg, 4); await J("Q3.force('circus')"); await run.step(pg, 4)   # v186: the sinkhole is parked (D308 need); this page lets it come so its start is still heard
        out['events'] = await J("[Q3.n('ev.sinkhole'), Q3.n('ev.circus'), Q3.n('ev.stampede')]")
        await J("(() => { const c = WAR.centreOf([Q3.A, Q3.B]); Q3.F = Array.from({ length: 6 }, (_, i) => fk.spawn('UM6', 2, fk.tileAt(c.bx + (i - 3) * D.tile, c.by - 7 * D.tile), fk.rng)); Q5.still(Q3.F); WAR.fight(Q3.A, Q3.F[1], true); WAR.fight(Q3.B, Q3.F[4], true); return 1; })()"); await run.step(pg, 14)
        out['guns'] = await J("[Q3.n('loose', 'UM9') > 0, Q3.n('loose', 'UM14') > 0, Q3.n('hitRanged', undefined, 'UM9') + Q3.n('hitRanged', undefined, 'UM14') > 0, Q3.n('loose', 'UM2')]")
        out['zeal'] = await J("(() => { const N = fk.N, h = fk.seatOf(0), k0 = fk.tileAt(h.bx, h.by), i0 = k0 % N, j0 = Math.floor(k0 / N); let T = null; for (let r = 5; r < 30 && !T; r++) for (let d = -r; d <= r && !T; d++) for (const [i, j] of [[i0 + d, j0 - r], [i0 + d, j0 + r], [i0 - r, j0 + d], [i0 + r, j0 + d]]) if (!T && ECON.canPlace('BP3', i, j, 0, true)) { T = ECON.site(0, 'BP3', i, j); T.done = 1; } const L = Y.mk('UM6', 0, 3, -6, 3); fk.spawn('US1', 0, L[0].k, fk.rng); SIDES[0].store.gold = 500; const a = Q3.n('zeal'), ok = ECON.zeal(0, T, L); return [ok, Q3.n('zeal') - a, Y.said(/zeal/i) !== '']; })()")
        out['tribute'] = await J("(() => { const a = Q3.n('tribute'); ECON.makeVassal(2, 0); return [Q3.n('tribute') - a, SIDES[2].lord]; })()")
        out['errors'] += pg.errors[:2]
    return out, out['errors']
async def v172_ice():
    """v172 (N661; D486), the ice worked. The air is held at 5 degrees of frost. On the lake nearest his Town Center, frozen to 8 cm: three villagers picked and the ice tapped; the holes bored and their readings; the lifts poured, never on a wet tile; a day's frost and what the flooded ice is and bears; a save; then the same on ice that does not bear a man, and a thaw."""
    out = {'errors': []}
    SET = """(cm) => { const N = fk.N, k = Q0.lake(), h = Q0.set(k, cm); let z = null; for (let r = 1; r < 40 && z == null; r++) for (let d = -r; d <= r && z == null; d++) for (const q of [k + d - r * N, k + d + r * N, k - r + d * N, k + r + d * N]) if (z == null && !ECON.isSea(q) && fk.walkable(q)) z = q; window.Q9 = { k, z, V: [0, 1, 2].map(() => fk.spawn('UV', 0, z, fk.rng)), tap: (q) => { const [bx, by] = fk.tileMid(q), [vx, vy] = fk.toView(bx, by, 0); fk.cam.x = vx; fk.cam.y = vy; MENU.render(true); fk.tap(...fk.toScreen(vx, vy)); MENU.render(true); }, frost: () => { const a = D.iceWork.lift / D.ice.alpha.bare; K.temp = -5; K.warm = 0; K.fds += a * a * D.day * 2; }, find: () => things.find((x) => x.flood) }; fk.select(Q9.V); MENU.render(true); Q9.tap(k); const t = Q9.find(); return [h, !!t, t ? t.flood.line.length : 0, t ? t.flood.strip.length : 0, Q9.V.filter((u) => u.target === t).length, Y.said(/sound the ice/), fk.picked().length]; }"""
    async with run.game(SEED, setup=('Normal',)) as pg:
        J = await start140(pg); await J(V143); await J("(T3.hold(-5), 1)")
        out['sent'] = await J(SET, 8); await run.step(pg, 14)
        out['bored'] = await J("(() => { const F = Q9.find().flood, R = F.line.map((q) => fk.BORED.get(q)); return [F.bored, R.filter(Boolean).length, R.filter((r) => r && r[1]).length, R.every((r) => r && r[0] >= 7 && r[0] <= 10), fk.WET.size > 0, fk.FLOODED.size, [...fk.WET.keys()].every((q) => F.strip.some(([x]) => x === q))]; })()")
        await run.step(pg, 34)
        out['poured'] = await J("(() => { const F = Q9.find().flood, q = F.strip[3][0]; Q9.q = q; return [fk.WET.size, F.strip.filter(([x]) => fk.iced(x)).length, fk.WET.has(q), +fk.thick(q).toFixed(1), fk.iceBears(q), fk.FLOODED.size, fk.massOf('UM3'), fk.massOf('UV')]; })()")
        await J("Q9.frost()"); await run.step(pg, 2)
        out['frozen'] = await J("(() => { const q = Q9.q, wet0 = fk.WET.has(q), fl = fk.FLOODED.get(q) || 0, h = fk.thick(q); return [fl, wet0, fk.FLOODED.size, D.ice.load.safe * (h - fl) * (h - fl) >= fk.massOf('UM3'), D.ice.load.safe * h * h >= fk.massOf('UM3'), Math.abs(fk.BORED.get(Q9.find().flood.line[0])[0] - Math.round(fk.thick(Q9.find().flood.line[0]))) <= 1]; })()")
        await run.step(pg, 12)
        out['again'] = await J("[fk.WET.size > 0, fk.FLOODED.size, [...fk.WET.keys()].filter((q) => !fk.FLOODED.has(q)).length]")
        out['save'] = await J("(() => { const a = [fk.FLOODED.size, fk.WET.size, fk.BORED.size], S = JSON.parse(pack()); fk.resume(S); return [a, [fk.FLOODED.size, fk.WET.size, fk.BORED.size]]; })()")
        await J("(() => { T3.hold(9); K.fds = 0; return 1; })()"); await run.step(pg, 3)
        out['thaw'] = await J("[fk.FLOODED.size, fk.WET.size, fk.BORED.size, things.filter((x) => x.flood).length, fk.iced(Q9.k)]")
        out['errors'] += pg.errors[:2]
    async with run.game(SEED, setup=('Normal',)) as pg:
        J = await start140(pg); await J(V143); await J("(T3.hold(-0.2), 1)")
        a = await J(SET, 3); await run.step(pg, 12)
        b = await J("(() => { const F = Q9.find().flood; Q9.last = F.line[F.bored - 1]; return [F.bored, fk.BORED.size, fk.iceBears(Q9.last), [...fk.WET.keys()].every((q) => F.strip.find(([x]) => x === q)[1] < F.bored), fk.WET.size > 0]; })()")
        await J("Q9.frost()"); await run.step(pg, 14)
        c = await J("(() => { const F = Q9.find().flood; return [F.bored, fk.iceBears(Q9.last), fk.BORED.get(Q9.last)[0], fk.FLOODED.get(Q9.last) || 0]; })()")
        out['thin'] = [a[:3], b, c]
        out['errors'] += pg.errors[:2]
    return out, out['errors']
async def v171_ring():
    """v171 (N656), the Defend ring: with nothing under attack Defend lights and the next tap on one of his posts the picked soldiers as its guards; a ring and their number are drawn on it; they meet whoever comes at it and go back; any order releases them; they follow a unit; the post gone, they are free; a save keeps them."""
    out = {'errors': []}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        await J("(() => { window.Q8 = { W: Y.put('BW3'), MY: Y.mk('UM6', 0, 5, -8, 8), gap: (u, t) => +(fk.dist(u, t) / D.tile).toFixed(1), on: (t) => units.filter((u) => u.side === 0 && u.esc === t && u.hp > 0).length }; Z.tap('war||'); Z.tap('mwho|Foot|'); return 1; })()"); await run.step(pg, 1)
        out['arm'] = await J("(() => { Z.tap('mord|defend|'); MENU.render(true); return [Y.tile('mord|defend|')[1], fk.picked().length, MENU.S.cmd, Y.said(/guard it/)]; })()")
        out['ground'] = await J("(() => { Y.ground(5, -20); return [MENU.S.cmd, fk.picked().length, Q8.on(Q8.W)]; })()")
        out['post'] = await J("(() => { Z.mt(Q8.W); return [MENU.S.cmd, fk.picked().length, Q8.on(Q8.W), Y.said(/guard the/)]; })()")
        await run.step(pg, 20)
        out['there'] = await J("[Math.max(...Q8.MY.map((u) => Q8.gap(u, Q8.W))), Q8.MY.filter((u) => u.path).length]")
        out['drawn'] = await J("(() => { fk.cam.x = Q8.W.vx; fk.cam.y = Q8.W.vy; MENU.render(true); const seen = [], P = CanvasRenderingContext2D.prototype, f = P.fillText; P.fillText = function (t, x, y) { seen.push([t, x, y]); return f.apply(this, arguments); }; draw(); P.fillText = f; const [sx, sy] = fk.toScreen(Q8.W.vx, Q8.W.vy), n = seen.filter(([t]) => t === '8'); return [n.length, n.length ? Math.round(Math.abs(n[0][1] - sx)) : null, n.length ? n[0][2] > sy : null]; })()")
        await J("(() => { const w = Q8.W; Q8.FO = Array.from({ length: 4 }, (_, i) => fk.spawn('UM6', 2, fk.tileAt(w.bx + (i - 2) * D.tile, w.by - 9 * D.tile), fk.rng)); for (const f of Q8.FO) WAR.fight(f, w, true); Q8.hp = w.hp; return 1; })()"); await run.step(pg, 4)
        met = await J("Q8.MY.filter((u) => u.hp > 0 && u.target && Q8.FO.includes(u.target)).length"); await run.step(pg, 26)
        out['met'] = [met] + await J("[Y.live(Q8.FO).length, Math.round(Q8.hp - Q8.W.hp), Q8.on(Q8.W), Math.max(...Y.live(Q8.MY).map((u) => Q8.gap(u, Q8.W)))]")
        out['save'] = await J("(() => { const S = JSON.parse(pack()); fk.resume(S); const W = fk.blds().find((b) => b.code === 'BW3' && b.side === 0); Q8.W = W; Q8.MY = units.filter((u) => u.esc === W); return Q8.MY.length; })()")
        a = await J("(() => { const L = Y.live(Q8.MY); Z.home(); fk.select(L.slice(0, 3)); MENU.render(true); Y.ground(5, -22); return Q8.on(Q8.W); })()")
        b = await J("(() => { const L = Y.live(Q8.MY).filter((u) => u.esc); Z.home(); fk.select(L.slice(0, 2)); Z.tap('war||'); MENU.render(true); Z.tap('mhold||'); return Q8.on(Q8.W); })()")
        c = await J("(() => { const L = Y.live(Q8.MY).filter((u) => u.esc); Z.home(); fk.select(L.slice(0, 1)); MENU.render(true); Z.mt(fk.seatOf(0)); return [Q8.on(Q8.W), L[0].den === fk.seatOf(0) || L[0].inside === fk.seatOf(0)]; })()")
        out['released'] = [a, b, c]
        await J("(() => { fk.harm(Q8.W, Q8.W.hp + 1); return 1; })()"); await run.step(pg, 2)
        out['gone'] = await J("[!!Q8.W.gone || !(Q8.W.hp > 0), units.filter((u) => u.side === 0 && u.esc).length]")
        out['errors'] += pg.errors[:2]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        await J("(() => { window.Q8 = { A: Y.mk('UM2', 0, 5, -8, 1)[0], MY: Y.mk('UM6', 0, 7, -8, 3), gap: (u, t) => +(fk.dist(u, t) / D.tile).toFixed(1) }; Z.tap('war||'); Z.tap('mwho|Foot|'); Z.tap('mord|defend|'); MENU.render(true); Z.mt(Q8.A); return 1; })()"); await run.step(pg, 3)
        first = await J("[Q8.MY.filter((u) => u.esc === Q8.A).length, Y.said(/guard the/)]")
        await J("(() => { Z.home(); fk.select([Q8.A]); MENU.render(true); Y.ground(5, -26); Q8.from = [Q8.A.bx, Q8.A.by]; return 1; })()"); await run.step(pg, 35)
        out['follow'] = first + await J("[+(Math.hypot(Q8.A.bx - Q8.from[0], Q8.A.by - Q8.from[1]) / D.tile).toFixed(0), Math.max(...Q8.MY.map((u) => Q8.gap(u, Q8.A))), Q8.MY.filter((u) => u.esc === Q8.A).length, +(D.trade.near * D.trade.keepUp).toFixed(1)]")
        out['errors'] += pg.errors[:2]
    return out, out['errors']
async def v170_control():
    """v170 (N656), control. Pick by kind: a type's box steps through all, each kind alone, none; minus and plus keep to the kind; an order goes to the kind picked; no label runs out of its box. Mass garrison: a tap on a building that holds people sends the picked soldiers in, and the men it has no room for go on to the next nearest with room."""
    out = {'errors': []}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        await J("(() => { window.Q7 = { T: Y.mk('UM16', 0, 4, -14, 2), S: Y.mk('UM13', 0, 7, -14, 3), F: Y.mk('UM6', 0, 10, -14, 4), R: [...Y.mk('UM3', 0, 4, -11, 2), ...Y.mk('UM20', 0, 7, -11, 2)] }; Q7.see = () => { MENU.render(true); const P = fk.picked(), b = [...document.querySelectorAll('[data-v]')].find((x) => x.offsetParent !== null && x.dataset.v === 'mwho|Engines|'); return [P.filter((u) => u.code === 'UM13').length, P.filter((u) => u.code === 'UM16').length, P.filter((u) => u.code === 'UM6').length, b.textContent.trim().replace(/\\s+/g, ' ')]; }; Z.tap('war||'); return 1; })()"); await run.step(pg, 1)
        seq = []
        for _ in range(5): await J("Z.tap('mwho|Engines|')"); seq.append(await J("Q7.see()"))
        out['steps'] = seq
        await J("(() => { Z.tap('mwho|Foot|'); return 1; })()"); a = await J("Q7.see()"); await J("Z.tap('mwho|Foot|')"); b = await J("Q7.see()"); out['one kind'] = [a[2], b[2]]
        await J("(() => { fk.select(null); Z.tap('mwho|Engines|'); Z.tap('mwho|Engines|'); Z.tap('mwho|Engines|'); return 1; })()"); t0 = await J("Q7.see()")
        await J("Z.tap('mtyp|UM16|-1')"); t1 = await J("Q7.see()"); await J("Z.tap('mtyp|UM16|1')"); t2 = await J("Q7.see()"); more = await J("Y.tile('mtyp|UM16|1')")
        out['minus plus'] = [t0, t1, t2, more, await J("[...document.querySelectorAll('[data-v]')].filter((x) => x.offsetParent !== null && x.dataset.v.startsWith('mtyp|')).map((x) => x.dataset.v)")]
        await J("(() => { fk.select(null); for (const [c, n] of [['Engines', 2], ['Riders', 3], ['Foot', 1]]) for (let i = 0; i < n; i++) Z.tap('mwho|' + c + '|'); MENU.render(true); return 1; })()")
        out['fits'] = await J("[...document.querySelectorAll('#base .mctl .six > .fl')].filter((b) => b.querySelector('.kf')).map((b) => { const q = b.querySelector('.kf').getBoundingClientRect(), r = b.getBoundingClientRect(); return [b.textContent.trim().replace(/\\s+/g, ' '), q.left >= r.left - 1 && q.right <= r.right + 1 && q.width > 0]; })")
        await J("(() => { fk.select(null); Z.tap('mwho|Engines|'); Z.tap('mwho|Engines|'); Z.tap('mwho|Foot|'); Q7.both = Q7.see(); Z.tap('mord|move|'); Y.ground(7, -24); return 1; })()"); await run.step(pg, 2)
        out['order'] = await J("[Q7.both, Q7.S.filter((u) => u.ord).length, Q7.T.filter((u) => u.ord).length, Q7.F.filter((u) => u.ord).length]")
        out['errors'] += pg.errors[:2]
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J(ARMY134); await run.step(pg, 2); await J(CTL); await J(V135)
        await J("(() => { const h = fk.seatOf(0); for (const u of units) if (u.side === 0 && (u.inside === h || u.den === h)) { u.inside = null; u.den = null; u.hid = false; u.job = 'idle'; } window.Q7 = { h, A: Y.put('BW3'), B: Y.put('BW3'), H: Y.put('BR1'), G: Y.mk('UM6', 0, 3, -6, 16), room: (b) => [fk.stat(b.code, 0, 'hold'), units.filter((u) => u.inside === b || u.den === b).length], inn: (b) => units.filter((u) => u.inside === b).length }; const [n1, n2] = [Q7.A, Q7.B].sort((p, q) => fk.dist(p, h) - fk.dist(q, h)); Q7.n1 = n1; Q7.n2 = n2; h.hp = h.hpMax - 1; return 1; })()")
        out['rooms'] = await J("[Q7.room(Q7.h), Q7.room(Q7.n1), Q7.room(Q7.n2), Q7.room(Q7.H)]")
        out['no room'] = await J("(() => { Z.tap('war||'); Z.tap('mwho|Foot|'); const n = fk.picked().length; Z.mt(Q7.H); return [n, fk.picked().length, MENU.S.subject === Q7.H, Q7.G.filter((u) => u.den || u.inside).length]; })()")
        await J("(() => { Z.home(); Z.tap('war||'); Z.tap('mwho|Foot|'); Q7.picked = fk.picked().length; Z.mt(Q7.h); return 1; })()")
        out['sent'] = await J("[Q7.picked, Q7.room(Q7.h)[1], Q7.room(Q7.n1)[1], Q7.room(Q7.n2)[1], Q7.G.filter((u) => !u.den && !u.inside).length, Y.said(/next nearest/), Y.said(/no room/), fk.picked().length]")
        await run.step(pg, 40)
        out['in'] = await J("[Q7.inn(Q7.h), Q7.inn(Q7.n1), Q7.inn(Q7.n2)]")
        await J("(() => { Q7.G2 = Y.mk('UM6', 0, 3, -6, 6); ECON.garrison(Q7.G2, Q7.h); return 1; })()")
        out['full'] = await J("[Q7.room(Q7.n2)[1], Q7.G2.filter((u) => !u.den && !u.inside).length, Y.said(/no room/)]")
        await J("(() => { Z.home(); Z.tap('war||'); Z.tap('mwho|Foot|'); Q7.all = fk.picked().length; Z.tap('mord|move|'); Y.ground(6, -16); return 1; })()"); await run.step(pg, 8)
        out['out again'] = await J("[Q7.all, units.filter((u) => u.side === 0 && u.code === 'UM6' && u.inside).length]")
        out['errors'] += pg.errors[:2]
    return out, out['errors']
async def v169_fish():
    """v169 (Albert, Dec 10, N651: fish in all water, villagers fishing from any shore, the Dock no fish farm, fishing never running out, "real world math for fishing vs farming"; D484, D218, E2922 to E2925). The arithmetic from the book's sources against the two numbers the game uses. A tap on the sea with four villagers picked: where they go, what they land, how they spread. The water's share: by the curve, on the sea and on a pond, with Nets. A cast left alone. A Dock: no worker, no stock. A villager with no other food to find. The leaping fish."""
    TAPAT = """async ([vx, vy]) => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(vx, vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy, bubbles: true })); cv.setPointerCapture = cap; await wait(300); return true; }"""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); o = {}
        o['math'] = await J("""(() => { const C = D.catch, F = C.farm, B_ = C.boat, S = C.shore, farm = F.bushels * (1 - F.seed) * F.kgBushel * F.kcalKg / C.year, boat = B_.fish * B_.kg * B_.kcalKg / B_.days / farm, shore = S.twice * S.msy / S.effort * S.hours * S.kcalKg / C.year / farm, n = fk.B[F.plot][1]; return { farm: Math.round(farm), boat: +boat.toFixed(4), shore: +shore.toFixed(4), fish: D.rate.fish, want: +(D.farmRate * shore).toFixed(3), net: D.boat.net, wantNet: +(boat / shore).toFixed(2), e0: S.twice * S.effort * (F.bushels * (1 - F.seed) / F.acre) * F.haAcre / S.hours / (n * n), floor: [S.heavy.line / S.light.line, S.heavy.net / S.light.net], laid: things.filter((t) => t.kind === 'fish').length, dock: [fk.SH.BCT2.ticks.includes('Field'), fk.SH.BCT2.yield || null, (fk.SH.BCT2.drop || []).join()] }; })()""")
        w = await J("""(() => { fk.fog(false); const h = FK.seatOf(0), W = FK.waters(), N = fk.N, cnt = new Map(); for (let q = 0; q < W.length; q++) if (W[q] > 0) cnt.set(W[q], (cnt.get(W[q]) || 0) + 1); const by = [...cnt].sort((a, b) => b[1] - a[1]), sea = by[0][0], V = ECON.villagersOf(0).slice(0, 4), who = V[0]; let kw = null, bd = Infinity; for (let q = 0; q < W.length; q++) if (W[q] === sea && !fk.walkable(q, who)) { const [x, y] = FK.tileMid(q), d = Math.hypot(x - h.bx, y - h.by); if (d < bd) { bd = d; kw = q; } }
          const seen = new Set([kw]), Q = [[kw, 0]], land = []; for (let n = 0; n < Q.length && land.length < 4; n++) { const [q, d] = Q[n]; for (const z of [q + 1, q - 1, q + N, q - N]) if (!seen.has(z) && d < 12) { seen.add(z); if (fk.walkable(z, who)) { if (d >= 5 && !(W[z] > 0)) land.push(z); Q.push([z, d + 1]); } else if (d < 2) Q.push([z, d + 1]); } } V.forEach((u, i) => { [u.bx, u.by] = FK.tileMid(land[i] ?? land[0]); u.path = null; u.job = 'idle'; u.target = null; FK.place(u); });
          window.FV = V; window.KW = kw; window.SEA = sea; window.LAND = land; window.AREA = Object.fromEntries(by); const [x, y] = FK.tileMid(kw), [vx, vy] = FK.toView(x, y, H[kw]); fk.pause(false); cam.x = vx; cam.y = vy; cam.z = 2.2; FK.select(V); MENU.render(true); draw(); draw(); return [vx, vy, by[0][1], Math.round(bd / D.tile)]; })()""")
        await J(TAPAT, w[:2]); await J("fk.pause(true)")
        o['tap'] = await J("[FV.filter((u) => u.target && u.target.cast).length, new Set(FV.map((u) => u.target && u.target.k)).size, FV.every((u) => !u.target || Math.hypot(...FK.tileMid(KW).map((v, i) => v - [u.target.bx, u.target.by][i])) <= (D.fish.off + 1) * D.tile), fk.blds().filter((b) => b.side === 0 && fk.has(b, 'Shore')).length, D.forage.hold.fish]")
        await run.step(pg, 40); await J("(() => { window.L0 = FV.map((u) => u.load || 0); })()"); await run.step(pg, 20)
        o['shore'] = await J("(() => { const c = FV[0].target; return { fishing: FV.filter((u) => u.job === 'gather' && u.target && u.target.cast).length, dry: FV.every((u) => fk.walkable(u.k, u)), each: FV.map((u, i) => +(((u.load || 0) - L0[i]) / 20).toFixed(4)), rate: D.rate.fish, hunger: ECON.hungerOf(0), share: +ECON.press(c.k, 0).toFixed(4), want: +ECON.catchShare(4, AREA[SEA] + FK.farSea(FK.waters())[1], 'line').toFixed(4), area: AREA[SEA] + FK.farSea(FK.waters())[1], /* v187: the sea a catch is shared over is the water a boat may sail and the water beyond the limit (E2980): 114,799 tiles on this seed, as in v186 */ card: (() => { fk.pause(false); FK.select([]); MENU.S.subject = c; MENU.render(true); const t = document.querySelector('#ui').innerText; MENU.S.subject = null; MENU.render(true); fk.pause(true); return /% of an untouched catch/.test(t); })() }; })()")
        o['leap'] = await J("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); const t = FV.map((u) => u.target).find((c) => c && c.cast); if (!t) return null; fk.pause(false); cam.x = t.vx; cam.y = t.vy; cam.z = 3; const e = ctx.ellipse; let n = 0; ctx.ellipse = function (...a) { if (Math.abs(a[2] - D.fish.leap.size * cam.z) < 1e-6) n++; return e.apply(this, a); }; const seen = []; for (let i = 0; i < 16; i++) { n = 0; draw(); seen.push(n); await wait(200); } ctx.ellipse = e; fk.pause(true); return [seen.filter(Boolean).length, seen.length, +(t.rich || 0).toFixed(3)]; })()""")
        o['curve'] = await J("(() => { const e0 = D.catch.shore, c = (e, a, g) => +ECON.catchShare(e, a, g).toFixed(4); const C = D.catch, F = C.farm, S = C.shore, n = fk.B[F.plot][1], E0 = S.twice * S.effort * (F.bushels * (1 - F.seed) / F.acre) * F.haAcre / S.hours / (n * n); return { one: c(1, 1000, 'line'), half: c(E0 * 2000 / S.twice, 2000, 'line'), over: c(5000, 10, 'line'), overNet: c(5000, 10, 'net'), boat: +(D.boat.crew * D.boat.net).toFixed(2) }; })()")
        o['nets'] = await J("(() => { const T = BOOKS.tech, c = Object.keys(T).find((k) => T[k].key === 'nets'), W = FK.waters(), pondL = +Object.keys(AREA).filter((l) => AREA[l] >= 12 && AREA[l] < 400)[0], kp = (() => { for (let q = 0; q < W.length; q++) if (W[q] === pondL) return q; })(), t = ECON.castAt(kp), U = ECON.villagersOf(0).slice(0, 6); for (const u of U) Object.assign(u, { target: t, job: 'gather', path: null }); window.PONDT = t; window.PU = U; window.NETS = c; return [AREA[pondL], U.length]; })()")
        o['nets'] += await J("(() => { for (const u of PU) Object.assign(u, { target: PONDT, job: 'gather', path: null }); ECON.pressNow(); return [+ECON.press(PONDT.k, 0).toFixed(4)]; })()")
        await J("(() => { FK.SIDES[0].techs.add(NETS); FK.learn(0, NETS); })()")
        o['nets'] += await J("(() => { for (const u of PU) Object.assign(u, { target: PONDT, job: 'gather', path: null }); ECON.pressNow(); const r = [+ECON.press(PONDT.k, 0).toFixed(4), +ECON.press(PONDT.k, 2).toFixed(4)]; for (const u of PU) Object.assign(u, { target: null, job: 'idle', path: null }); return r; })()")
        await run.step(pg, 3); a = await J("things.includes(PONDT)"); await run.step(pg, 22); o['idle'] = [a, await J("things.includes(PONDT)"), await J("D.fish.idle")]
        o['last'] = await J("""(() => { const u = FV[3], food = things.filter((t) => t.kind !== 'fish' && t.kind !== 'bld' && ECON.yieldOf(t) === 'food'); for (const t of food) fk.take(t, t.amount); const left = things.filter((t) => t.kind !== 'fish' && t.kind !== 'bld' && ECON.yieldOf(t) === 'food' && !t.bare && t.amount > 0).length; [u.bx, u.by] = FK.tileMid(LAND[0]); FK.place(u); u.target = null; u.job = 'idle'; u.patch = null; u.path = null; const t = ECON.bestFind(u, 'food'); return [left, !!t && t.cast === true, t ? Math.round(Math.hypot(t.bx - u.bx, t.by - u.by) / D.tile) : null]; })()""")
        e1 = pg.errors[:2]
    async with run.game(SEED) as pg:
        J = pg.evaluate; await run.step(pg, 2)
        await J("(() => { const h = FK.seatOf(0), V = ECON.villagersOf(0).slice(0, 2), W = FK.waters(); let kw = null, bd = Infinity; for (let q = 0; q < W.length; q++) if (W[q] > 0) { const [x, y] = FK.tileMid(q), d = Math.hypot(x - h.bx, y - h.by); if (d < bd) { bd = d; kw = q; } } window.FV = V; ECON.shoreFish(V, kw); })()")
        await run.step(pg, 420)
        o['landed'] = await J("[FV.reduce((n, u) => n + (u.got || 0), 0) > 0, FV.filter((u) => u.target && u.target.cast).length, things.filter((t) => t.cast).length, Math.round(FV.reduce((n, u) => n + (u.got || 0), 0))]")
        return o, e1 + pg.errors[:2]

async def v168_research():
    """v168 (Albert, Dec 8, N645: a sentence for each research; the researches that did nothing given a use; E2920, E2921, J65). The sentences against the research book. A research bought, a research refused: what the note says. The step's page in Help. Then Sails, Pioneer corps, Plumbing and Remounts learned: what each moves. Then Battalions: a soldier on the march, in line, before and after."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        o = await pg.evaluate("""async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); const T = BOOKS.tech, W = fromBook('words').does, key = (k) => Object.keys(T).find((c) => T[c].key === k), st = (c, s) => FK.stat(c, 0, s), learn = (k) => { FK.SIDES[0].techs.add(key(k)); FK.learn(0, key(k)); };
  const tiles = Object.keys(T).filter((c) => !T[c].value.given), o = { n: [tiles.length, Object.keys(W).length] };
  o.none = tiles.filter((c) => !W[T[c].key]).map((c) => T[c].key); o.stray = Object.keys(W).filter((k) => !key(k)); o.digit = Object.keys(W).filter((k) => /\\d/.test(W[k].replace(/\\{\\d+(:[^}]+)?\\}/g, '')));
  o.open = tiles.filter((c) => /[{}]|undefined|NaN/.test(MENU.doesOf(c))).map((c) => T[c].key); o.said = ['hafting', 'press', 'greattower', 'records', 'algebra', 'rites', 'sewers'].map((k) => MENU.doesOf(key(k)));
  o.nofx = tiles.filter((c) => !(T[c].value.fx || []).length).map((c) => T[c].key);
  for (const y in SIDES[0].store) SIDES[0].store[y] = 9999;
  const c1 = key('tally'), c2 = key('calendar'); o.buy = [MENU.act('research', c1) !== false, MENU.mail[0] && MENU.mail[0].text, T[c1].name + ': ' + MENU.doesOf(c1)];
  o.no = [MENU.act('research', c2), MENU.mail[0] && MENU.mail[0].text, T[c2].name + ': ' + MENU.doesOf(c2), SIDES[0].techs.has(c2) || !!ECON.queuedAt(0, c2)];
  MENU.act('help'); MENU.act('help', 'tab', MENU.WD.helpbook.tabs[3]); MENU.act('help', 'sub', T[c2].value.at); MENU.act('help', 'sel', c2); MENU.render(true); await wait(60); o.help = [document.querySelector('#panel').innerText.includes(MENU.doesOf(c2)), MENU.WD.helpbook.tabs[3]]; MENU.act('back'); MENU.S.tab = null; MENU.render(true);
  const rider = Object.keys(SH).find((c) => SH[c].class === 'Riders' && D.stats[c]), read = () => ({ boats: ['UB1', 'UB2', 'UB3'].map((c) => st(c, 'spd')), fish: st('MW1', 'rate'), build: st('BW5', 'build'), hp: st('BW5', 'hp'), room: st('BR1', 'room'), rider: st(rider, 'spd') });
  const was = read(); for (const k of ['sails', 'pioneers', 'plumbing', 'mongolremounts']) learn(k); o.fx = [was, read(), ['sails', 'pioneers', 'plumbing', 'mongolremounts'].map((k) => T[key(k)].value.fx)];
  const u = units.find((v) => v.side === 0 && WAR.armed(v) && FK.SH[v.code].class), keep = { job: u.job, target: u.target, path: u.path, form: u.form }, col = () => { Object.assign(u, { job: 'march', target: null, path: [u.k], form: 'line' }); const r = WAR.shapeOf(u) === D.forms.column; Object.assign(u, keep); return r; };
  for (const k of ['command', 'formations']) SIDES[0].techs.delete(key(k)); /* the test's army starts with both */ o.col = [col(), SIDES[0].techs.has(key('command')), SIDES[0].techs.has(key('formations'))]; learn('command'); o.col.push(col(), SIDES[0].techs.has(key('formations')), D.forms.column.spd, MENU.doesOf(key('command')));
  return o; }""")
        return o, pg.errors[:2]

async def v167_ferry():
    """v167 (Albert, Dec 8, N642: a transport; N637: an Islands map "once a boat carries people"; E2917 to E2919, D483). On the kept seed's map. The Dock's card: the ferry's train tile. Boarding by the tap: six swordsmen, two villagers and a rider picked, the ferry tapped. The weight aboard against the game's own weights; three more riders sent, who do not all fit. The crossing: sent at dry land 40 to 70 tiles off, who is set down, where, and whether each can walk on from there. The picked ferry's card. A ferry sunk with three aboard. Then a played match: a computer's twelve swordsmen sent by its own sea-wave step at the other side's Town Center. Then the Islands land: the homes, the lands they stand on, against Coast."""
    TAPAT = """async ([vx, vy]) => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(vx, vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy, bubbles: true })); cv.setPointerCapture = cap; await wait(300); return true; }"""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); o = {}
        o['dock'] = await J(BOAT_SITE, 0)
        o['card'] = await J("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)), b = DKS[0]; for (const u of units.slice()) if (u.side === 0 && units.filter((v) => v.side === 0).length > 4) { fk.harm(u, u.hp); WAR.die(u, null, 'test'); } fk.pause(false); cam.x = b.vx; cam.y = b.vy - 60; cam.z = 1.4; FK.select(null); MENU.render(true); await wait(100); draw(); draw(); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(b.vx, b.vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy - 8, bubbles: true })); cv.setPointerCapture = cap; await wait(300);
          const T = [...document.querySelectorAll('[data-v]')].filter((x) => x.offsetParent !== null && x.dataset.v.startsWith('train|')), look = T.map((t) => { const kids = [...t.children].filter((k) => getComputedStyle(k).position !== 'absolute' && k.getBoundingClientRect().height > 0); return [t.dataset.v.split('|')[1], kids.map((k) => k.textContent), t.scrollHeight <= t.clientHeight + 1 && kids.every((k) => k.getBoundingClientRect().right <= t.getBoundingClientRect().right + 1)]; }); MENU.VERBS.mback.run(); fk.pause(true); return look; })()""")
        o['men'] = await J("""(() => { const b = ECON.spawnBy(DKS[0], 'UB3'); window.FB = b; if (!b) return null; const land = fk.freeBy(b.k, { code: 'UM6', side: 0 }, true), mk = (c) => fk.spawn(c, 0, fk.freeBy(land, { code: c, side: 0 }, true) ?? land, fk.rng); window.MEN = [...[0, 1, 2, 3, 4, 5].map(() => mk('UM6')), mk('UV'), mk('UV'), mk('UM3')]; window.MORE = [mk('UM3'), mk('UM3'), mk('UM3')]; fk.pause(false); cam.x = b.vx; cam.y = b.vy; cam.z = 1.2; FK.select(MEN); MENU.render(true); draw(); draw(); return [afloat(b.k, b), fk.stat('UB3', 0, 'load'), MEN.map((u) => fk.massOf(u.code)), Math.round(Math.hypot(...fk.tileMid(land).map((v, i) => v - [b.bx, b.by][i])) / D.tile)]; })()""")
        await J(TAPAT, await J("[FB.vx, FB.vy]")); o['tap'] = await J("[MEN.filter((u) => u.ferry === FB || u.inside === FB).length, FK.picked().length]"); await J("fk.pause(true)"); await run.step(pg, 15)
        o['aboard'] = await J("[MEN.filter((u) => u.inside === FB).length, +ECON.laden(FB).toFixed(1), +MEN.reduce((n, u) => n + fk.massOf(u.code), 0).toFixed(1), MEN.every((u) => u.hid === true), MEN.every((u) => u.k === FB.k)]")
        await J("ECON.boardFerry(MORE, FB)"); await run.step(pg, 12); o['full'] = await J("[MORE.filter((u) => u.inside === FB).length, +ECON.laden(FB).toFixed(1), fk.stat('UB3', 0, 'load'), MORE.filter((u) => !u.inside && u.hp > 0).map((u) => u.job)]")
        o['cross'] = [await J("""(() => { const N = fk.N, b = FB, who = MEN[0]; let best = -1, bd = 1e9; for (let k = 0; k < N * N; k += 3) { if (!(H[k] > 0) || !fk.walkable(k, { code: 'UM6', side: 0 })) continue; const d = Math.hypot((k % N) - (b.k % N), Math.floor(k / N) - Math.floor(b.k / N)); if (d < 40 || d > 70 || d >= bd || fk.freeBy(k, b) == null) continue; bd = d; best = k; } window.LAND = best; const n0 = ECON.aboard(b).length; WAR.order([b], null, best); return [Math.round(bd), n0, b.job, !!b.path, b.landAt === best]; })()""")]
        for _ in range(12):
            await run.step(pg, 6)
            if await J("!FB.path && ECON.aboard(FB).length === 0"): break
        o['cross'].append(await J("(() => { const L = [...MEN, ...MORE].filter((u) => u.hp > 0 && Math.hypot(...fk.tileMid(LAND).map((v, i) => v - [u.bx, u.by][i])) < 12 * D.tile), to = fk.seatOf(0), k = fk.tileAt(to.bx, to.by); return [ECON.aboard(FB).length, L.length, L.every((u) => !u.inside && !u.hid && H[u.k] > 0 && fk.walkable(u.k, u)), L.filter((u) => fk.findPath(u.k, (q) => q === LAND, LAND, undefined, u) || u.k === LAND).length, Math.round(Math.hypot(...fk.tileMid(LAND).map((v, i) => v - [FB.bx, FB.by][i])) / D.tile), afloat(FB.k, FB)]; })()"))
        o['picked'] = await J("(() => { const L = [...MEN, ...MORE].filter((u) => u.hp > 0 && !u.inside).slice(0, 3); ECON.boardFerry(L, FB); window.L3 = L; return L.length; })()"); await run.step(pg, 25)
        o['picked'] = [o['picked'], await J("(() => { fk.pause(false); FK.select([FB]); MENU.render(true); const V = [...document.querySelectorAll('[data-v]')].filter((x) => x.offsetParent !== null), r = [ECON.aboard(FB).length, V.some((x) => x.dataset.v.startsWith('unload|')), V.some((x) => x.dataset.v.startsWith('exitU|')), V.filter((x) => x.dataset.v.startsWith('vjob|')).length, document.body.textContent.includes(MENU.ferrySay(FB, true))]; FK.select(null); MENU.render(true); fk.pause(true); return r; })()")]
        o['sunk'] = await J("(() => { const n = ECON.aboard(FB).length; fk.harm(FB, FB.hp); WAR.die(FB, null, 'test'); return [n, L3.filter((u) => u.hp > 0).length, L3.filter((u) => u.inside).length]; })()"); await run.step(pg, 2); o['sunk'].append(await J("L3.filter((u) => units.includes(u) && u.hp > 0).length")); e1 = pg.errors[:2]
    async with run.game(SEED, setup=('Normal',)) as pg:
        J = pg.evaluate; await run.step(pg, 2); site = await J(BOAT_SITE, 1)
        o['wave'] = [await J("""(() => { const s = 1, d = DKS[s], to = fk.seatOf(0), N = fk.N; SIDES[s].store.wood += 1000; WAR.treaty(0, s, 'war'); const B = [0, 1].map(() => ECON.spawnBy(d, 'UB3')), land = fk.freeBy(B[0].k, { code: 'UM6', side: s }, true), S = Array.from({ length: 12 }, () => fk.spawn('UM6', s, fk.freeBy(land, { code: 'UM6', side: s }, true) ?? land, fk.rng)); window.SW = { S, B, to }; const way = fk.findPath(S[0].k, fk.byB(to), fk.tileAt(to.bx, to.by), undefined, S[0]), ok = AI.seaWave(s, S, to, 0), f = AI.mind[s].ferry; return [ok, f ? f.stage : null, f ? f.B.length : 0, f ? f.S.length : 0, f ? Math.round(Math.hypot((f.land % N) - to.i, Math.floor(f.land / N) - to.j)) : null, D.ai.turn.econ.landR, !!way, Math.round(Math.hypot(S[0].bx - to.bx, S[0].by - to.by) / D.tile)]; })()""")]
        seen = []
        for _ in range(15):
            await run.step(pg, 20); seen.append(await J("(() => { const { S, B, to } = SW, f = AI.mind[1].ferry, w = WAR.waves[1], A = S.filter((u) => u.hp > 0); return [f ? f.stage : w && w.S ? 'wave' : '-', S.filter((u) => u.inside).length, A.length ? Math.round(Math.min(...A.map((u) => Math.hypot(u.bx - to.bx, u.by - to.by) / D.tile))) : -1, Math.round(to.hp), w && w.S ? w.S.length : 0]; })()"))
            if seen[-1][0] == 'wave' and seen[-1][2] <= 12: break
        o['wave'].append(seen); o['wave'].append(site); e2 = pg.errors[:2]
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate
        o['isles'] = await J("""(() => { const N = fk.N, seats = () => blds().filter((t) => t === fk.seatOf(t.side)).map((t) => [t.side, t.i, t.j]).sort().join(';'), o = {}; fk.reset(%d, 'coast'); o.coast = [seats(), things.length]; fk.reset(%d, 'islands'); o.kind = fk.mapKind(); o.seats = seats(); const L = regions(), W = fk.waters(D.stats.UB3.draft), S = blds().filter((t) => t === fk.seatOf(t.side)), lab = S.map((t) => { for (let d = 1; d < 12; d++) for (const q of [(t.j - d) * N + t.i, (t.j + t.n + d) * N + t.i]) if (L[q] > 0) return L[q]; return 0; }); o.lands = lab; o.size = lab.map((l) => { let n = 0; for (let k = 0; k < N * N; k++) if (L[k] === l) n++; return n; });
          let sea = 0; const big = {}; for (let k = 0; k < N * N; k++) if (W[k]) big[W[k]] = (big[W[k]] || 0) + 1; const top = Object.entries(big).sort((a, b) => b[1] - a[1])[0]; o.sea = +top[1]; o.mid = [H[fk.tileAt(D.site / 2, D.site / 2)] < -D.upm, W[fk.tileAt(D.site / 2, D.site / 2)] === +top[0]]; o.shore = S.map((t) => { let best = 1e9; for (let k = 0; k < N * N; k += 2) if (W[k] === +top[0]) { const d = Math.hypot((k %% N) - t.i, Math.floor(k / N) - t.j); if (d < best) best = d; } return Math.round(best); }); o.words = [fromBook('words').say.opts.map, fromBook('screen').opts.map]; fk.reset(%d); return o; })()""" % ((SEED,) * 3))
        return o, e1 + e2 + pg.errors[:2]


async def v166_warboat():
    """v166 (Albert, Dec 8, N642: "a 10 m oared war boat with archers", "like an archer shaped like a boat"; D138 UB2, E2914 to E2916). On the kept seed's map. Draft: a ford's tile for the fishing boat, the war boat and a villager. The Dock's card in the second age: the two train tiles. Not a soldier: its class, and the army's count before and after one is launched. On watch: a war boat four tiles off a shore with three rival archers and two swordsmen, for 24 seconds: who dies, whom the swordsmen go for. Sent to a spot at sea: where it ends. A tap on a rival's fishing boat with the war boat picked: what it does to it. Sent at a rival's Dock: the Dock's health. Then a played match: a computer in its second age with a Dock by the sea, at war with a side that has a boat."""
    TAPAT = """async ([vx, vy]) => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(vx, vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy, bubbles: true })); cv.setPointerCapture = cap; await wait(300); return true; }"""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); o = {}
        o['draft'] = await J("(() => { const N = fk.N, FD = -D.wade / 2 * D.mapgen.ford.deep; let ford = -1; for (let q = 0; q < N * N && ford < 0; q++) if (RUN[q] && Math.abs(H[q] - FD) < 1e-4) ford = q; return [fk.walkable(ford, { code: 'UB1', side: 0 }), fk.walkable(ford, { code: 'UB2', side: 0 }), fk.walkable(ford, { code: 'UV', side: 0 }), D.boat.draft, D.stats.UB2.draft, +(-FD / D.upm).toFixed(3)]; })()")
        o['dock'] = await J(BOAT_SITE, 0)
        o['card'] = await J("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)), b = DKS[0]; for (const u of units.slice()) if (u.side === 0 && units.filter((v) => v.side === 0).length > 4) { fk.harm(u, u.hp); WAR.die(u, null, 'test'); } const tiles = async () => { fk.pause(false); cam.x = b.vx; cam.y = b.vy - 60; cam.z = 1.4; FK.select(null); MENU.render(true); await wait(100); draw(); draw(); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(b.vx, b.vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy - 8, bubbles: true })); cv.setPointerCapture = cap; await wait(300); return [...document.querySelectorAll('[data-v]')].filter((x) => x.offsetParent !== null && x.dataset.v.startsWith('train|')); };
          const age0 = SIDES[0].age; SIDES[0].age = 0; const young = (await tiles()).map((t) => [t.dataset.v.split('|')[1], MENU.VERBS.train.whyNot(t.dataset.v.split('|')[1], b) || '']); MENU.VERBS.mback.run(); SIDES[0].age = Math.max(age0, 1); SIDES[0].store.food += 500; const T = await tiles(), r = fk.statRow('UB2', 0), look = T.map((t) => { const kids = [...t.children].filter((k) => getComputedStyle(k).position !== 'absolute' && k.getBoundingClientRect().height > 0); return [t.dataset.v.split('|')[1], kids.length, t.scrollHeight <= t.clientHeight + 1 && kids.every((k) => k.getBoundingClientRect().right <= t.getBoundingClientRect().right + 1), [...t.querySelectorAll('small.u span')].map((x) => +x.textContent), MENU.VERBS.train.whyNot(t.dataset.v.split('|')[1], b) || '']; }); fk.pause(true); return { young, look, want: [r.hp, r.atk / r.rof, r.rng].map(Math.round) }; })()""")
        o['army'] = await J("(() => { const a0 = ECON.popOf(0, ECON.soldier), u = ECON.spawnBy(DKS[0], 'UB2'); window.WB = u; return [fk.SH.UB2.class || null, a0, ECON.popOf(0, ECON.soldier), !!ECON.soldier('UB2'), !!u && afloat(u.k, u), u ? u.hp : 0]; })()")
        o['shore'] = await J("""(() => { const N = fk.N, u = WB; let k = -1, land = -1; for (let q = 0; q < N * N && k < 0; q += 7) { if (!afloat(q, u) || H[q] > -D.upm || LAKER[q] || RUN[q]) continue; for (const s of [4, -4, 4 * N, -4 * N]) { const l = q + s; if (l > 0 && l < N * N && H[l] > 0 && fk.walkable(l) && !OCC[l]) { k = q; land = l; break; } } }
          u.bx = fk.tileMid(k)[0]; u.by = fk.tileMid(k)[1]; fk.place(u); Object.assign(u, { job: 'hold', goal: k, path: null, target: null }); const at = (c) => fk.spawn(c, 1, fk.freeBy(land, { code: c, side: 1 }) ?? land, fk.rng); window.AR3 = [0, 1, 2].map(() => at('UM2')); window.SW2 = [0, 1].map(() => at('UM6')); window.SWB = 0; return [WAR.atWar(0, 1), k, land]; })()""")
        for _ in range(8):
            await run.step(pg, 3); await J("(() => { for (const f of SW2) if (f.target === WB) SWB++; })()")
        o['watch'] = await J("[AR3.filter((f) => !(f.hp > 0)).length, SW2.filter((f) => !(f.hp > 0)).length, SWB, Math.round(WB.hp), WB.hpMax, WB.job]")
        await J("(() => { for (const f of [...AR3, ...SW2]) if (f.hp > 0) { fk.harm(f, f.hp); WAR.die(f, null, 'test'); } WB.hp = WB.hpMax; const W = FK.waters(); let q = null; for (let n = 1; n < 4000 && q == null; n++) { const z = WB.k + n * 5; if (W[z] === W[WB.k] && afloat(z, WB) && Math.abs((z % fk.N) - (WB.k % fk.N)) > 10) q = z; } const [x, y] = fk.tileMid(q); window.FAR = { bx: x, by: y, k: q }; WAR.order([WB], null, q); })()")
        o['sent'] = [await J("[WB.job, !!WB.path, Math.round(Math.hypot(FAR.bx - WB.bx, FAR.by - WB.by) / D.tile)]")]; await run.step(pg, 40); o['sent'].append(await J("[WB.job, !!WB.path, Math.round(Math.hypot(FAR.bx - WB.bx, FAR.by - WB.by) / D.tile), afloat(WB.k, WB)]"))
        await J("(() => { const N = fk.N; let k = -1; for (const d of [14, -14, 14 * N, -14 * N]) if (k < 0 && afloat(WB.k + d, { code: 'UB1' })) k = WB.k + d; window.RF = fk.spawn('UB1', 1, k, fk.rng); RF.job = 'wait'; RF.wait = 999; fk.pause(false); cam.x = (WB.vx + RF.vx) / 2; cam.y = (WB.vy + RF.vy) / 2; cam.z = 1; FK.select([WB]); MENU.render(true); draw(); draw(); })()")
        await J(TAPAT, await J("[RF.vx, RF.vy]")); o['tap'] = [await J("[WB.focus === RF, WB.target === RF, WB.job, Math.round(RF.hp)]")]; await J("fk.pause(true)"); await run.step(pg, 20); o['tap'].append(await J("[RF.hp > 0, Math.round(RF.hp), WB.job]"))
        o['rdock'] = await J(BOAT_SITE, 2); await J("(() => { const d = DKS[2]; WAR.treaty(0, 2, 'war'); window.D0 = d.hp; WAR.order([WB], d, null); })()"); o['atdock'] = [await J("[WB.focus === DKS[2], WB.job, Math.round(Math.hypot(DKS[2].bx - WB.bx, DKS[2].by - WB.by) / D.tile)]")]
        for _ in range(6):
            await run.step(pg, 30)
            if await J("DKS[2].hp < D0 || !(WB.hp > 0)"): break
        o['atdock'].append(await J("[Math.round(D0), Math.round(DKS[2].hp), WB.hp > 0, WB.job, Math.round(Math.hypot(DKS[2].bx - WB.bx, DKS[2].by - WB.by) / D.tile), afloat(WB.k, WB)]")); e1 = pg.errors[:2]
    async with run.game(SEED, setup=('Normal',)) as pg:
        J = pg.evaluate; await run.step(pg, 2); mine = await J(BOAT_SITE, 0); theirs = await J(BOAT_SITE, 1)
        await J("(() => { SIDES[1].age = Math.max(SIDES[1].age, 1); SIDES[1].store.wood += 800; SIDES[1].store.food += 600; WAR.treaty(0, 1, 'war'); window.MB = ECON.spawnBy(DKS[0], 'UB1'); })()"); seen = []
        for _ in range(8):
            await run.step(pg, 25); seen.append(await J("(() => { const W = units.filter((u) => u.side === 1 && u.code === 'UB2'); return [W.length, fk.blds().filter((b) => b.side === 1 && fk.has(b, 'Shore')).reduce((n, b) => n + (b.q || []).filter((c) => c === 'UB2').length, 0), W.filter((u) => u.focus && (u.focus.side === 0)).length, MB.hp > 0 ? Math.round(MB.hp) : 0, Math.round(DKS[0].hp), Math.round(DKS[0].hpMax)]; })()"))
        o['rival'] = {'mine': mine, 'theirs': theirs, 'seen': seen, 'most': await J("D.ai.turn.econ.warBoats"), 'war': await J("WAR.atWar(1, 0)")}
        return o, e1 + pg.errors[:2]


async def v165_boats():
    """v165 (Albert, Dec 8, N642: fishing boats, "an archer shaped like a boat", water as "blue grass", fish as "flat berries", boats catching larger fish; D481, D218 deep, D456 ford.deep). On the kept seed's map. Fords: every river tile at a ford's depth, whether it is walked, and a villager's road bank to bank at each ford against the straight line. The larger fish: how many lie out at sea, how deep, how much they hold. A berth: at a Dock laid by the open sea, and at a Dock's ground by the smallest lake. The card: the Dock's Train tile for the boat; bought with two taps; where the boat is launched. The round: left alone for 150 seconds, what it fished, landed and stood on. Orders: at a far shoal, at a shoal a Dock has taken, at its Dock, at a spot on dry land. The picked boat's card. Struck. Frost and thaw. A save. Then a played match: a computer with a Dock by the sea."""
    SITE = BOAT_SITE
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); o = {}
        o['fords'] = await J("""(() => { const N = fk.N, who = { code: 'UV', side: 0 }, F = [], FD = -D.wade / 2 * D.mapgen.ford.deep, isF = (k) => k >= 0 && Math.abs(H[k] - FD) < 1e-4; let ford = 0, walk = 0; for (let k = 0; k < N * N; k++) if (RUN[k] && isF(k)) { ford++; if (fk.walkable(k)) walk++; }
          for (const R of RIV) { let on = false; R.pts.forEach(([x, y], i) => { const f = isF(fk.tileAt(x, y)); if (f && !on && i > 0) { const [x0, y0] = R.pts[i - 1], seg = Math.hypot(x - x0, y - y0) || 1, cx = -(y - y0) / seg, cy = (x - x0) / seg; let a = null, b = null; for (let d = 0; d < 400 && a == null; d += 5) { const k = fk.tileAt(x + cx * d, y + cy * d); if (k >= 0 && H[k] > 0 && fk.walkable(k)) a = k; } for (let d = 0; d < 400 && b == null; d += 5) { const k = fk.tileAt(x - cx * d, y - cy * d); if (k >= 0 && H[k] > 0 && fk.walkable(k)) b = k; } if (a != null && b != null) F.push([a, b]); } on = f; }); }
          return { depth: +(-FD / D.upm).toFixed(3), limit: D.wade / 2 / D.upm, ford, walk, roads: F.map(([a, b]) => { const p = fk.findPath(a, (q) => q === b, b, undefined, who); return [Math.round(Math.hypot((a % N) - (b % N), Math.floor(a / N) - Math.floor(b / N))), p ? p.length : -1]; }) }; })()""")
        o['fish'] = await J("(() => ({ all: things.filter((t) => t.kind === 'fish').length }))()")
        o['dock'] = await J(SITE, 0)
        o['berth'] = await J("""(() => { const b = DKS[0], who = { code: 'UB1', side: 0 }, k = fk.berth(b, who), N = fk.N, n = b.n, small = lakes.slice().sort((p, q) => p.a - q.a)[0], kl = fk.tileAt(small.x, small.y), pond = { i: (kl % N) - 1, j: Math.floor(kl / N) - 1, n, bx: small.x, by: small.y }; let water = 0; for (let q = 0; q < N * N; q++) if (LAKER[q] && Math.hypot(...fk.tileMid(q).map((v, i) => v - [small.x, small.y][i])) < 12 * D.tile && afloat(q)) water++;
          return { tile: k, afloat: k != null && afloat(k), near: k != null && fk.byB(b, D.boat.jetty)(k), launch: ECON.launch(b, 'UB1'), pond: fk.berth(pond, who), pondWater: water, room: D.boat.room }; })()""")
        o['card'] = await J("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)), b = DKS[0]; for (const u of units.slice()) if (u.side === 0 && units.filter((v) => v.side === 0).length > 4) { fk.harm(u, u.hp); WAR.die(u, null, 'test'); } fk.pause(false); cam.x = b.vx; cam.y = b.vy - 60; cam.z = 1.4; MENU.render(true); await wait(100); draw(); draw(); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(b.vx, b.vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy - 8, bubbles: true })); cv.setPointerCapture = cap; await wait(300);
          const tile = () => [...document.querySelectorAll('[data-v]')].find((x) => x.offsetParent !== null && x.dataset.v.startsWith('train|UB1')), t = tile(); if (!t) return { tile: false }; const kids = [...t.children].filter((k) => getComputedStyle(k).position !== 'absolute' && k.getBoundingClientRect().height > 0), look = { tile: true, text: kids.map((k) => k.textContent), fits: t.scrollHeight <= t.clientHeight + 1 && kids.every((k) => k.getBoundingClientRect().right <= t.getBoundingClientRect().right + 1), numbers: [...t.querySelectorAll('small.u span')].map((x) => +x.textContent), hp: fk.stat('UB1', 0, 'hp'), cost: fk.stat('UB1', 0, 'cost') };
          const wood = SIDES[0].store.wood; t.click(); await wait(200); look.q = (b.q || []).slice(); look.paid = Math.round(wood - SIDES[0].store.wood); fk.pause(true); return look; })()""")
        await run.step(pg, 32)
        o['launch'] = await J("(() => { const u = units.find((v) => v.code === 'UB1' && v.side === 0); window.BU = u; if (!u) return null; const b = DKS[0]; return { n: units.filter((v) => v.code === 'UB1').length, afloat: afloat(u.k), job: u.job, then: u.then, target: u.target ? [u.target.kind, u.target.cast === true, Math.round(Math.hypot(u.target.bx - b.bx, u.target.by - b.by) / D.tile), afloat(u.target.k)] : null, near: D.fish.out, pop: ECON.popOf(0) }; })()")
        await J("(() => { window.BR = { food0: SIDES[0].store.food - 0, got0: BU.got || 0, t: BU.target, a0: BU.target ? BU.target.amount : 0, dry: 0, n: 0, jobs: new Set() }; })()")
        for _ in range(108):
            await run.step(pg, 5); await J("(() => { BR.n++; if (!afloat(BU.k)) BR.dry++; BR.jobs.add(BU.job + (BU.then && BU.job === 'walk' ? '>' + BU.then : '')); })()")
        o['round'] = await J("(() => ({ landed: Math.round((BU.got || 0) - BR.got0), hold: fk.stat('UB1', 0, 'carry'), load: +BU.load.toFixed(1), shoal: BR.t && things.includes(BR.t) ? Math.round(BR.a0 - BR.t.amount) : -1, dry: BR.dry, looks: BR.n, jobs: [...BR.jobs].sort(), rate: +(ECON.rateOf(BR.t || things.find((t) => t.kind === 'fish'), 0) * D.boat.crew * D.boat.net).toFixed(2), hand: D.rate.fish }))()")
        o['orders'] = await J("""(() => { const u = BU, b = DKS[0], W = FK.waters(), r = {}; let sea = null; for (let n = 1; n < 4000 && sea == null; n++) { const z = u.k + n * 5; if (W[z] === W[u.k] && afloat(z) && Math.abs((z % fk.N) - (u.k % fk.N)) > 10) sea = z; } window.SEAK = sea;
          WAR.order([u], null, sea); const far = u.target; r.far = [!!far && far.cast === true && far.k === sea, u.job, u.then, !!u.path]; r.taken = null; WAR.order([u], b, null); r.dock = [u.job === 'carry' || (u.job === 'walk' && u.then === 'carry'), u.job]; const land = fk.tileAt(fk.seatOf(0).bx, fk.seatOf(0).by) + 40; r.land = [ECON.boatTo(u, null, land), u.job]; r.sea = [ECON.boatTo(u, null, sea), u.job, u.then, !!u.path]; return r; })()""")
        o['picked'] = await J("(() => { fk.pause(false); FK.select([BU]); MENU.render(true); const V = [...document.querySelectorAll('[data-v]')].filter((x) => x.offsetParent !== null).map((x) => x.dataset.v), r = { dismiss: V.some((v) => v.startsWith('exitU|')), jobs: V.filter((v) => v.startsWith('vjob|')).length, garrison: V.some((v) => v.startsWith('vgar|')), build: V.filter((v) => v.startsWith('mtab|Build')).length, name: ([...document.querySelectorAll('[data-v]')].find((x) => x.offsetParent !== null && x.dataset.v === 'mback|0|') || {}).textContent }; FK.select(null); MENU.render(true); fk.pause(true); return r; })()")
        await J("(() => { ECON.boatTo(BU, null, SEAK); window.FT = BU.target; })()"); await run.step(pg, 4)
        await J("(() => { fk.harm(BU, 5, units.find((v) => v.side === 1) || null); })()"); await run.step(pg, 1)
        o['struck'] = await J("[BU.job, BU.then, BU.target === FT, Math.round(BU.hp), BU.hpMax]")
        await run.step(pg, 3); await J("(() => { window.FR = { k: BU.k, job: BU.job }; K.snow = 0; K.warm = 0; K.temp = -5; K.fds = 40 * D.day; })()"); await run.step(pg, 8)
        o['frost'] = await J("[afloat(BU.k), BU.job, !!BU.path, BU.iced === true, +thick(BU.k).toFixed(1), D.boat.ice, ECON.boatTo(BU, FT, null)]")
        await J("(() => { K.temp = 10; K.fds = 0; K.warm = 5 * D.day; })()"); await run.step(pg, 8)
        o['thaw'] = await J("[afloat(BU.k), BU.job, !!BU.path || BU.job === 'gather' || BU.job === 'carry', BU.iced === true]")
        o['save'] = await J("(() => { const u = BU, a = [u.side, u.job, u.then, +u.load.toFixed(1), u.target ? u.target.kind : null, u.k, Math.round(u.hp)], S = JSON.parse(pack()); fk.resume(S); const w = units.find((v) => v.code === 'UB1' && v.k === a[5]); return [a, w ? [w.side, w.job, w.then, +w.load.toFixed(1), w.target ? w.target.kind : null, w.k, Math.round(w.hp)] : null]; })()")
        e1 = pg.errors[:2]
    async with run.game(SEED, setup=('Normal',)) as pg:
        J = pg.evaluate; await run.step(pg, 2); site = await J(SITE, 1); seen = []
        sent = await J("(() => { const s = 2, h = fk.seatOf(s); SIDES[s].store.wood += 400; const r = ECON.seaDock(s, h, D.ai.turn.econ.sea, 'UB1'), d = fk.blds().find((b) => b.side === s && fk.has(b, 'Shore')); return [r, d ? Math.round(Math.hypot(d.bx - h.bx, d.by - h.by) / D.tile) : null, d ? ECON.launch(d, 'UB1') : null, D.ai.turn.econ.sea]; })()")
        for _ in range(6):
            await run.step(pg, 25); seen.append(await J("(() => [1, 2].map((s) => { const B = units.filter((u) => u.side === s && u.code === 'UB1'), d = fk.blds().filter((b) => b.side === s && fk.has(b, 'Shore')); return [B.length, d.reduce((n, b) => n + (b.q || []).filter((c) => c === 'UB1').length, 0), B.filter((u) => u.job === 'gather' || u.got > 0).length, d.filter((b) => ECON.up(b)).length]; }))()"))
        o['rival'] = {'site': site, 'sent': sent, 'seen': [x[0] for x in seen], 'seen2': [x[1] for x in seen], 'most': await J("D.ai.turn.econ.boats")}
        return o, e1 + pg.errors[:2]


async def v164_calls():
    """v164 (Albert, Dec 10 2026 15:29, four calls). The Map pad: where its tiles stand on the Start sheet against Difficulty's and the screen's middle. The train tile: the Town Center's card opened by a tap; each train tile's children, whether it holds a picture, whether its lines fit its box, the three numbers on the villager's against the game's own; then with two villagers in the line; and every trainable unit's line of numbers measured against the tile's inner width. The sun mark: the clock cell at noon, at a low evening sun, in twilight and at night. Ice over a shoal: a lake shoal's tile before and after 12 cm of ice, for a swordsman."""
    async with run.game(SEED, begin=False) as pg:
        J = pg.evaluate
        pad = await J("(() => { const box = (v) => [...document.querySelectorAll('[data-v]')].filter((b) => b.offsetParent !== null && b.dataset.v.startsWith(v)).map((b) => b.getBoundingClientRect()), M = box('mland'), Dd = box('opt|'), T = [...document.querySelectorAll('.tg')].find((b) => b.offsetParent !== null).getBoundingClientRect(); return [M.length, M.every((r) => r.left >= innerWidth / 2), Math.round(M[0].top), Math.round(Math.min(...Dd.map((r) => r.top))), Math.round(T.top), M.every((r) => r.height >= 44), Math.round(Math.max(...M.map((r) => r.bottom)))]; })()")
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2)
        tile = await J("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)), t = fk.seatOf(0); fk.pause(false); cam.x = t.vx; cam.y = t.vy; cam.z = 1.4; MENU.render(true); await wait(100); draw(); draw(); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(t.vx, t.vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy - 10, bubbles: true })); cv.setPointerCapture = cap; await wait(200);
          const tiles = () => [...document.querySelectorAll('[data-v]')].filter((b) => b.offsetParent !== null && b.dataset.v.startsWith('train|')), fits = (b) => b.scrollHeight <= b.clientHeight + 1 && [...b.children].filter((k) => getComputedStyle(k).position !== 'absolute' && k.getBoundingClientRect().height > 0).every((k) => k.getBoundingClientRect().right <= b.getBoundingClientRect().right + 1 && k.getBoundingClientRect().left >= b.getBoundingClientRect().left - 1), look = (b) => [b.dataset.v.split('|')[1], b.querySelectorAll('img').length, [...b.children].filter((k) => getComputedStyle(k).position !== 'absolute' && k.getBoundingClientRect().height > 0).length, fits(b), [...b.querySelectorAll('small.u span')].map((x) => +x.textContent)];
          const T0 = tiles().map(look), r = FK.statRow('UV', 0), want = [r.hp, r.atk / (r.rof || 1), r.rng].map(Math.round); fk.pause(true); t.q = ['UV', 'UV']; MENU.render(true); const b = tiles().find((x) => x.dataset.v.startsWith('train|UV')), busy = [b.querySelector('small.n') ? b.querySelector('small.n').textContent : '', b.querySelectorAll('small.u').length, fits(b)]; t.q = null; MENU.render(true);
          const b0 = tiles()[0], icons = [...b0.querySelectorAll('small.u svg')].map((x) => x.outerHTML), sm = document.createElement('small'); sm.className = 'u'; b0.append(sm); sm.style.display = 'inline-block'; const wide = Object.keys(D.stats).filter((c) => FK.SH[c] && FK.SH[c].name && !c.startsWith('M')).map((c) => { const q = FK.statRow(c, 0); const nums = [[q.hp, q.hp], [q.atk, q.atk / (q.rof || 1)], [q.rng, q.rng]].map(([has, n]) => (has == null ? null : String(Math.round(n)))); sm.className = 'u' + (nums.filter((x) => x != null).join('').length >= fromBook('screen').marks.tight ? ' w' : ''); sm.innerHTML = nums.map((x, i) => (x == null ? '' : `<span>${icons[i]}${x}</span>`)).join(''); return [FK.SH[c].name, +sm.getBoundingClientRect().width.toFixed(1)]; }).sort((x, y) => y[1] - x[1]); sm.remove(); return { T0, want, busy, units: wide.length, widest: wide[0], inner: b0.clientWidth }; })()""")
        sun = await J("""(() => { fk.pause(true); const d0 = Math.floor(K.t / D.day) * D.day, at = (ok) => { for (let i = 0; i < 2000; i++) { K.t = d0 + (i / 2000) * D.day; K.alt = sunAlt(); if (ok()) break; } MENU.render(true); const c = [...document.querySelectorAll('[data-v]')].find((b) => b.dataset.v.startsWith('tab|Weather') && b.offsetParent !== null), m = c.querySelectorAll('svg')[1], o = m.querySelector('circle'), h = [...m.querySelectorAll('path')].map((p) => p.getAttribute('d')); return [FK.clockOfDay(), +K.alt.toFixed(1), c.querySelectorAll('svg').length, o ? [+(+o.getAttribute('cx')).toFixed(1), +(+o.getAttribute('cy')).toFixed(1)] : null, h.length, h[0] === (/d="([^"]+)"/.exec(fromBook('screen').icons.moon) || [])[1], c.scrollWidth <= c.clientWidth]; };
          const noon = at(() => Math.abs(FK.sunPhase() - 2 ** -1) < 2 / 2000), eve = at(() => FK.sunPhase() > 2 ** -1 && K.alt > 0 && K.alt < D.air.gold.alt / 2), dusk = at(() => FK.sunPhase() > 2 ** -1 && K.alt < 0 && K.alt > -D.moon.twilight), night = at(() => FK.sunPhase() > 2 ** -1 && K.alt < -D.moon.twilight); return { noon, eve, dusk, night, base: SCR.sunMark.base, mid: SCR.sunMark.left + SCR.sunMark.wide / 2 }; })()""".replace('SCR.sunMark', "fromBook('screen').sunMark"))
        await start140(pg)
        ice = await J("""(() => { const k0 = Q0.lake(), [mx, my] = fk.tileMid(k0), f = (() => { for (let d = 0; d < 2000; d++) { const c = ECON.castAt(k0 + d); if (c) return c; } return null; })(), bush = things.find((t) => t.kind === 'bush'), u = fk.spawn('UM6', 0, fk.tileAt(fk.seatOf(0).bx, fk.seatOf(0).by), fk.rng), o = { shoals: things.filter((t) => t.kind === 'fish').length, marked: things.filter((t) => t.kind === 'fish' && OCC[t.k] === OPENED).length, farm: OPENED, before: fk.walkable(f.k, u) }; Q0.set(f.k, 12); o.after = [iced(f.k), bears(f.k, u, 'safe'), fk.walkable(f.k, u)]; o.bush = [OCC[bush.k], fk.walkable(bush.k, u)]; return o; })()""")
        return {'pad': pad, 'tile': tile, 'sun': sun, 'ice': ice}, pg.errors[:2]

async def v163_maps():
    """v163 (Albert, Dec 8: maps to choose, Coast, Rivers, Plains, Random; D480, N637). The kept seed laid as each kind: river tiles, rivers, lake tiles, and where the Town Centers stand. Random: the kind drawn for seeds 1 to 24, and the kept seed drawn twice. The save: a game on Rivers is packed, the board laid again as Coast, and the packed game opened. The Start sheet: the three tiles, none lit; Rivers tapped, then tapped again."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate
        out = await J("""(() => { const N = fk.N, look = () => { let run = 0, lake = 0; for (let k = 0; k < N * N; k++) { if (RUN[k]) run++; if (LAKER[k]) lake++; } return [fk.mapKind(), run, RIV.length, lake, blds().filter((t) => t === fk.seatOf(t.side)).map((t) => [t.side, Math.round(t.bx), Math.round(t.by)]).join(';')]; }, o = { kinds: Object.keys(D.maps) };
          fk.reset(%d); o.plain = look(); for (const k of o.kinds) { fk.reset(%d, k); o[k] = look(); }
          const drawn = []; for (let sd = 1; sd <= 24; sd++) { fk.reset(sd, null); drawn.push(fk.mapKind()); } fk.reset(%d, null); const a = fk.mapKind(); fk.reset(%d, null); o.random = [[...new Set(drawn)].sort().join(), a === fk.mapKind()];
          fk.reset(%d, 'rivers'); const was = look(), S = JSON.parse(pack()); fk.reset(%d); const between = fk.mapKind(); fk.resume(S); o.save = [S.map, between, look().slice(0, 4).join() === was.slice(0, 4).join(), fk.mapKind()]; fk.reset(%d); return o; })()""" % ((SEED,) * 7))
    async with run.game(SEED, begin=False) as pg:
        J = pg.evaluate
        tiles = "[...document.querySelectorAll('[data-v]')].filter((b) => b.offsetParent !== null && b.dataset.v.startsWith('mland')).map((b) => [b.textContent.trim(), b.classList.contains('on') || b.getAttribute('aria-pressed') === 'true', Math.round(b.getBoundingClientRect().height), Math.round(b.getBoundingClientRect().bottom) <= innerHeight])"
        out['sheet'] = [await J(tiles)]; await run.tap(pg, 'Rivers'); await J('MENU.render(true)'); out['sheet'] += [await J(tiles), await J('MENU.S.opt.map')]; await run.tap(pg, 'Rivers'); await J('MENU.render(true)'); out['sheet'] += [await J('MENU.S.opt.map')]; await run.tap(pg, 'Coast'); await J('MENU.render(true)'); out['sheet'] += [await J('MENU.S.opt.map')]; await J("[...document.querySelectorAll('[data-v]')].find((b) => b.offsetParent !== null && b.dataset.v.startsWith('mland|0')).click()"); await J('MENU.render(true)'); out['sheet'] += [await J(tiles), await J('MENU.S.opt.map')]   # v187: Random is a tile; its own tile is tapped by its place, since Rules has a Random too
        out['start'] = await J("(() => { const b = [...document.querySelectorAll('button')].find((b) => b.offsetParent !== null && b.textContent.trim().startsWith('Start')); const r = b.getBoundingClientRect(); return [Math.round(r.bottom) <= innerHeight, Math.round(r.height)]; })()")
        return out, pg.errors[:2]

async def v162_strips():
    """v162 (Albert, Dec 8 19:55: frame rate is critical; D363 bands, E2900). A wood on screen, the clock held by the test. A pinch to 1.2 times and a frame inside the settle time: nothing painted. Then the zoom settles: for fifteen frames, how many strips each frame painted, how many times each picture was painted whole, how many strips each got, and whether every picture ends at the new zoom with no job left; the frame is then compared with one painted whole and fresh. Then the land's ten seconds pass: the same counts, and the same comparison."""
    async with run.game(13, setup=('Normal',), test=True) as pg:
        await run.step(pg, 3)
        out = await pg.evaluate("""(() => { fk.pause(true); const tree = things.find((t) => t.kind === 'tree' && things.filter((q) => q.kind === 'tree' && Math.abs(q.bx - t.bx) < 100 && Math.abs(q.by - t.by) < 100).length > 40), v = FK.toView(tree.bx, tree.by, D.land); cam.x = v[0] - 300; cam.y = v[1] - 200; cam.z = 1.3; let T0 = performance.now(); const real = performance.now.bind(performance); performance.now = () => T0; draw(); draw();
  const snap = () => ctx.getImageData(0, 0, canvas.width, canvas.height).data, diff = (a, b) => { let n = 0; for (let p = 0; p < a.length; p += 4) if (Math.abs(a[p] - b[p]) + Math.abs(a[p + 1] - b[p + 1]) + Math.abs(a[p + 2] - b[p + 2]) > 24) n++; return n; }, S = [LANDS, WOODSH, FOGS], whole = () => S.map((x) => x.n || 0), bands = () => S.map((x) => x.bands || 0);
  const out = { fog: FOGON, start: [whole(), bands()], B: D.landCache.bands }; const n0 = whole(), b0 = bands();
  cam.z *= 1.2; draw(); T0 += D.landCache.settle / 2; draw(); out.pinch = [whole().map((n, i) => n - n0[i]), bands().map((n, i) => n - b0[i])];
  T0 += D.landCache.settle + 1; const per = []; for (let i = 0; i < 3 * D.landCache.bands + 3; i++) { const b = bands(); draw(); per.push(bands().reduce((s, n, k) => s + n - b[k], 0)); }
  out.zoom = { per, whole: whole().map((n, i) => n - n0[i]), bands: bands().map((n, i) => n - b0[i]), jobs: S.map((x) => !!x.job), spare: !!SPARE.by, z: S.map((x) => x.z === cam.z) };
  const A = snap(); for (const x of S) x.key = ''; draw(); const Bq = snap(); out.differ = [diff(A, Bq), A.length / 4];
  const n1 = whole(), b1 = bands(); T0 += D.landCache.ms + 1; const per2 = []; for (let i = 0; i < D.landCache.bands + 2; i++) { const b = bands(); draw(); per2.push(bands().reduce((s, n, k) => s + n - b[k], 0)); } out.refresh = { per: per2, whole: whole().map((n, i) => n - n1[i]), bands: bands().map((n, i) => n - b1[i]) };
  const A2 = snap(); for (const x of S) x.key = ''; draw(); out.differ2 = diff(A2, snap());
  performance.now = real; fk.pause(false); return out; })()""")
        return out, pg.errors[:2]

async def v161_rivers():
    """v161 (Albert, Dec 8: "wider rivers"; "Rivers freeze sure by size bigger no smaller yes", from the banks inward; D479, D350 flow). On the kept seed's map: how wide the rivers are; the bed across them (deepest, and how many tiles can be waded at the edges); the current. Then frost: after two freezing degree-days, the mean depth of river tiles that hold ice against those that do not; after a frost without end, every river tile by its current (a fast tile may still be walked where it is a ford, shallow enough to wade), and each river's centre line by the river's width. A lake's tile, to show lakes are untouched."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = await start140(pg)
        out = await J("""(() => { const N = fk.N, R = []; for (let k = 0; k < N * N; k++) if (RUN[k]) R.push(k); const frost = (d) => { K.snow = 0; K.warm = 0; K.temp = -5; K.fds = d * D.day; }, mean = (A) => (A.length ? A.reduce((s, k) => s - H[k], 0) / A.length / D.upm : 0), lk = Q0.lake();
          const o = { rivers: RIV.length, widest: +((2 * Math.max(...RIV.map((r) => r.w))) / D.upm).toFixed(1), tiles: R.length, deepest: +(Math.max(...R.map((k) => -H[k])) / D.upm).toFixed(2), flat: D.riverDeep / D.upm, waded: R.filter((k) => H[k] > -D.wade / 2).length, fastest: +Math.max(...R.map((k) => FLOW[k])).toFixed(2), limit: D.ice.flow, lake: [FLOW[lk], onsetOf(lk) === D.ice.onset.metre * (-H[lk] / D.upm) * (1 + (D.ice.onset.fetch * LAKER[lk]) / D.ice.onset.per)] };
          frost(2); const ic = R.filter((k) => thick(k) > 0), op = R.filter((k) => !(thick(k) > 0)); o.early = [ic.length, +mean(ic).toFixed(2), op.length, +mean(op).toFixed(2)];
          frost(Infinity); const fast = R.filter((k) => FLOW[k] >= D.ice.flow), slow = R.filter((k) => FLOW[k] < D.ice.flow); o.hard = [fast.length, fast.filter((k) => thick(k) > 0 || iced(k) || (fk.walkable(k) && !(H[k] > -D.wade / 2))).length, slow.length, slow.filter((k) => thick(k) > 0).length];
          o.bySize = RIV.map((r) => { const C = r.pts.map(([x, y]) => fk.tileAt(x, y)).filter((k) => RUN[k]); return [+((2 * r.w) / D.upm).toFixed(1), C.length ? +(C.filter((k) => !(thick(k) > 0)).length / C.length).toFixed(2) : -1]; }).filter((q) => q[1] >= 0).sort((a, b) => a[0] - b[0]); frost(0); return o; })()""")
        return out, pg.errors[:2]

async def v160_coast():
    """v160 (Albert, Dec 8 19:55: "water round the edges and not such squared off edges"; D478). The corners: at each of the land's four corners, a point 15% of the rounding in from both sides (land on a square coast, since the edge wanders by less than that) and the point on the diagonal where the quarter circle is centred. The sides: how far the shore wanders along the middle half of each side, against the old 24. The homes: the same seed laid again with the rounding off and the old wander, and every Town Center, and every find that is not a tree within the home ring's first width of each of the four home sites (the two Town Centers of the kept match mirrored into the other two corners), compared place for place and amount for amount."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; out = {}
        out['corner'] = await J("(() => { const R = D.coast.round, a = R * 0.15, C = [[B0, B0, 1, 1], [B1, B0, -1, 1], [B0, B1, 1, -1], [B1, B1, -1, -1]]; return [C.map(([x, y, sx, sy]) => +depthAt(x + sx * a, y + sy * a)[0].toFixed(1)), C.map(([x, y, sx, sy]) => +depthAt(x + sx * R, y + sy * R)[0].toFixed(1)), +(a - D.wander).toFixed(1)]; })()")
        out['sides'] = await J("(() => { const r = []; for (let side = 0; side < 4; side++) { let lo = Infinity, hi = -Infinity; for (let p = D.board / 4; p <= (3 * D.board) / 4; p += D.tile) { const w = coast(side, p)[0]; lo = Math.min(lo, w); hi = Math.max(hi, w); } r.push(+(hi - lo).toFixed(1)); } return [r, 2 * D.wander, 2 * D.coast.free]; })()")
        out['homes'] = await J("(() => { const snap = () => { const S = blds().filter((t) => has(t, 'Seat') || t === fk.seatOf(t.side)).map((t) => [t.side, Math.round(t.bx), Math.round(t.by)]), lo = Math.min(...S.map((q) => q[1])), hi = Math.max(...S.map((q) => q[1])), P = [[lo, lo], [lo, hi], [hi, lo], [hi, hi]], T = things.filter((t) => t.kind !== 'tree' && P.some(([x, y]) => Math.hypot(t.bx - x, t.by - y) <= D.zone[0])).map((t) => [t.kind, Math.round(t.bx), Math.round(t.by), t.amount ?? 0].join()); return [S, T.sort()]; }, keep = { ...D.coast }; fk.reset(%d); const now = snap(); Object.assign(D.coast, { round: 0, free: D.wander }); fk.reset(%d); const old = snap(); Object.assign(D.coast, keep); fk.reset(%d); const trees = things.filter((t) => t.kind === 'tree').length; return [now[0].length, JSON.stringify(now[0]) === JSON.stringify(old[0]), now[1].length, old[1].length, JSON.stringify(now[1]) === JSON.stringify(old[1]), trees]; })()" % (SEED, SEED, SEED))
        return out, pg.errors[:2]

async def v159_shadows():
    """v159 (Albert, Dec 9 21:58: "Note the thin shadows.. I don't think that was intended"). A low sun over the home ground: every ellipse the shadow painter draws for a tree, bush or stone, its length and its width."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        out = await pg.evaluate("""(() => { fk.pause(true); const b = things.find((t) => t.kind === 'bush'); cam.x = b.vx; cam.y = b.vy; cam.z = 1.8; const a0 = K.alt; K.alt = 7; const real = ctx.ellipse, E = []; let n = 0; ctx.ellipse = function (x, y, rx, ry, ...r) { E.push([rx, ry]); return real.call(this, x, y, rx, ry, ...r); }; try { drawShadows(cam.z); } finally { ctx.ellipse = real; K.alt = a0; }
          const W = PDR.nodeW, z = cam.z, wide = E.filter(([, ry]) => ry >= W.stone * z * 0.6); return { ellipses: E.length, wide: wide.length, widest: +Math.max(...E.map((e) => e[1])).toFixed(1), bush: +(W.bush * z).toFixed(1), longer: wide.every(([rx, ry]) => rx >= ry) }; })()""")
        return out, pg.errors[:1]

async def v158_freeze():
    """v158 (Albert, Dec 9 21:55: "When I tapped a book to tech it froze each time"; 21:57: "I don't want those rows on the bottom to move at all"). New pictures: twenty figures and six buildings made at a zoom never used, counting every reading back of pixels while they are made. The card: a tap on the town centre opens its card with its train tiles; what stands under them. The log's frame row."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        out = await pg.evaluate("""(async () => { const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)), G = CanvasRenderingContext2D.prototype, real = G.getImageData; let reads = 0; G.getImageData = function (...a) { reads++; return real.apply(this, a); };
          const m0 = FK.made(); try { for (const k of Object.keys(LOOKS).filter((x) => SPRITE[x]).slice(0, 20)) figure(k, C.blue, 0, 0, 1.37, 0); for (const c of Object.keys(FK.B).slice(0, 6)) bldSprite(c, C.blue, 1, 0, 0, true, 0, 1.21); } finally { G.getImageData = real; } const made = FK.made() - m0;
          const t = fk.seatOf(0); fk.pause(false); cam.x = t.vx; cam.y = t.vy; cam.z = 1.4; MENU.render(true); await wait(100); draw(); draw(); const cv = canvas, cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; const [sx, sy] = FK.toScreen(t.vx, t.vy); for (const ty of ['pointerdown', 'pointerup']) cv.dispatchEvent(new PointerEvent(ty, { pointerId: 4, clientX: sx, clientY: sy - 10, bubbles: true })); cv.setPointerCapture = cap; await wait(150);
          const vis = [...document.querySelectorAll('[data-v]')].filter((b) => b.offsetParent !== null), train = vis.filter((b) => b.dataset.v.startsWith('train|')).length, strips = document.querySelectorAll('.mt.st').length; for (let i = 0; i < 5; i++) draw(); const L = JSON.parse(MENU.logText()), row = Object.values(L.frames || {})[0]; FK.select(null); fk.pause(true); return { reads, made, train, strips, row: row && row.length, madeLog: row && row[4], rep: row && row[5] }; })()""")
        return out, pg.errors[:1]

async def v157_pieces():
    """v157, the grass with no repeat lines and the ground in square pieces (Albert, Dec 9 20:25: "There should not be repeated pattern. Why you randomize them or something"). The grass tiles' shape and marks; the ground painted from only the pieces in view against the ground painted whole."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        out = await pg.evaluate("""(() => { const tiles = BLADES.map((B, n) => { bladeTile(B, 2); const [tw, th] = B.key.split('x').map(Number); return [tw, th, B.marks.length, D.paper.blade.tiles[n][1]]; });
          const h = fk.seatOf(0), v = FK.toView(h.bx + 300, h.by - 300, D.land); cam.x = v[0]; cam.y = v[1]; cam.z = 1.3; const [gx, gy] = FK.toScreen(-ox, -oy), z = cam.z, ids = piecesIn(gx, gy, z), mk = (pick) => { const c = document.createElement('canvas'); c.width = cw; c.height = ch; const x = c.getContext('2d'); x.translate(gx, gy); x.scale(z, z); replay(x, GOPS, pick); return x.getImageData(0, 0, cw, ch).data; }, A2 = mk(ids), B2 = mk(null); let differ = 0, inked = 0; for (let p = 0; p < A2.length; p += 4) { if (B2[p + 3]) inked++; if (Math.abs(A2[p] - B2[p]) + Math.abs(A2[p + 1] - B2[p + 1]) + Math.abs(A2[p + 2] - B2[p + 2]) > 12) differ++; }
          const all = new Set(); for (const o of GOPS) for (const id of o.c.keys()) all.add(id); return { tiles, grow: D.paper.blade.grow, inView: ids.size, pieces: all.size, differ, inked, px: A2.length / 4 }; })()""")
        return out, pg.errors[:1]

async def v156_light():
    """v156, the look half of the water map's second piece (Albert, Dec 9 18:49: elevation maps sent "just in case you can pull out anything useful"; 18:51: "some trunks start on canopy's"; 18:52: "the sky is a different color in the morning and maybe that's why the shadow looks off bc there is no other cue"). The hillshade recorded in the ground's picture; the patch of floor at a tree's foot; the golden light by the sun's height."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2); await pg.wait_for_timeout(400)
        out = await pg.evaluate("""(() => { const lit = GOPS.filter((o) => o.k === 'f' && String(o.st).startsWith('rgba(' + hexRGB(C.paper.hillLit).join(','))).length, dark = GOPS.filter((o) => o.k === 'f' && String(o.st).startsWith('rgba(' + hexRGB(C.paper.hillShade).join(','))).length;
          const F = D.woods.foot, read = (sp) => { const d = sp.getContext('2d').getImageData(0, 0, sp.width, sp.height).data, q = sp.pic ? sp.q : sp.width / (46 + 0), fx = sp.pic ? sp.ax : 17, fy = sp.pic ? sp.ay : 54, px = (x) => { const X = Math.round((fx + x) * q), Y = Math.round(fy * q), p = (Y * sp.width + X) * 4; return X < 0 || X >= sp.width || Y < 0 || Y >= sp.height ? [0, 0, 0, 0] : [d[p], d[p + 1], d[p + 2], d[p + 3]]; }; return [px(F.r * 0.8), px(F.r * 1.6)]; };
          const sp = nodeSprite('tree', 0, 2, 1), [foot, off] = read(sp), drawn = read(drawnNode('tree', 0, 2, 1)), kinds = SPRITE.trees.kinds.map((kd, i) => { const P = PIC[PX.tree + i], c = P && picOf(poseOf(P, SPRITE.trees.pics[2][1]), 2, P.q); return c ? read(c) : null; }), down = PIC[PX.down] && picOf(PIC[PX.down].poses[PX.pose[0]], 2, PIC[PX.down].q), under = down ? [down.ax * down.q, down.ay * down.q].map(Math.round) : null, lies = down ? [...down.getContext('2d').getImageData(Math.min(down.width - 1, under[0] + Math.round(F.r * 0.8 * down.q)), Math.min(down.height - 1, under[1]), 1, 1).data] : null; /* v193: the tree the game draws is his picture; the drawing stands in until it is read */
          const a0 = K.alt, gold = [10, 40, -5].map((a) => { K.alt = a; return +goldOf().toFixed(2); }); K.alt = a0; return { lit, dark, foot, off, gold, alt: D.air.gold.alt, pic: !!sp.pic, drawn, kinds, lies, read: PICN }; })()""")
        return out, pg.errors[:1]

async def v155_flat():
    """v155, the ground drawn flat (Albert, Dec 8 20:19: "depth can just manifest as darker blue and not actual slopes"; 21:07: "Why can't different shades carry different heights?"; 21:14: "I like the edge lines"). What the projection does with a height; whether heights are still there for the rules; the edge lines recorded in the ground's picture; a tap on a man standing on the land."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        out = await pg.evaluate("""(() => { const a = FK.toView(1000, 1000, 0), b = FK.toView(1000, 1000, D.land), hs = new Set(); for (let k = 0; k < H.length; k += 7) hs.add(Math.round(H[k])); const u = units.find((x) => x.side === 0 && H[x.k] >= D.land), [x, y] = FK.toScreen(u.vx, u.vy), hit = hitAt(x, y - 4);
          const edge = GOPS.filter((o) => o.k === 's' && o.st === C.paper.edge), widths = [...new Set(edge.map((o) => o.lw))].sort(); let bank = null; for (let k = 0; k < H.length && bank == null; k++) if (H[k] > D.sandTop && H[k] < D.dirtTop && fk.walkable(k)) bank = k;
          return { lift: A.lift, same: a[1] === b[1], heights: hs.size, land: D.land, tall: H.reduce((m, h) => Math.max(m, h), 0), deep: H.some((h) => h < 0), hitMan: hit[0] === u || hit.includes(u), edges: edge.length, widths, top: D.paper.edge.top, thin: D.paper.edge.w, bankSlow: bank != null }; })()""")
        return out, pg.errors[:1]

async def v154_speed():
    """v154, speed (Albert, Dec 8 20:19: "Finding what's the biggest offender and figure out novel ways to fix it"). The kept pictures: a wood on screen, sixty steps of scrolling; how often each picture slid and was painted whole, and how far the scrolled frame is from one painted fresh. The save: a finger held on the map across a save beat, then lifted. The log: what a minute of frames leaves in it."""
    out = {}; e = []
    async with run.game(13, setup=('Normal',), test=True) as pg:
        await run.step(pg, 3)
        out['slide'] = await pg.evaluate("""(() => { fk.pause(true); const tree = things.find((t) => t.kind === 'tree' && things.filter((q) => q.kind === 'tree' && Math.abs(q.bx - t.bx) < 100 && Math.abs(q.by - t.by) < 100).length > 40), v = FK.toView(tree.bx, tree.by, D.land); cam.x = v[0] - 300; cam.y = v[1] - 200; cam.z = 1.3; draw(); draw();
          const snap = () => ctx.getImageData(0, 0, canvas.width, canvas.height).data, diff = (a, b) => { let n = 0; for (let p = 0; p < a.length; p += 4) if (Math.abs(a[p] - b[p]) + Math.abs(a[p + 1] - b[p + 1]) + Math.abs(a[p + 2] - b[p + 2]) > 24) n++; return n; }, S = [LANDS, WOODSH, FOGS], s0 = S.map((x) => x.slid || 0), n0 = S.map((x) => x.n); let same = 0; const apart = (a, b, w, h) => { let n = 0; for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const p = (y * w + x) * 4; let like = false; for (let j = -1; j <= 1 && !like; j++) for (let i = -1; i <= 1 && !like; i++) { const X = x + i, Y = y + j; if (X < 0 || Y < 0 || X >= w || Y >= h) continue; const q = (Y * w + X) * 4; like = Math.abs(a[p] - b[q]) + Math.abs(a[p + 1] - b[q + 1]) + Math.abs(a[p + 2] - b[q + 2]) <= 24; } if (!like) n++; } return n; }; /* v193: a pixel is apart when no pixel of the other frame within one pixel of it is like it */
          for (let i = 0; i < 60; i++) { const b = S.map((x) => x.slid || 0); cam.x += 7.3; cam.y += 4.1; draw(); if (S.filter((x, k) => (x.slid || 0) !== b[k]).length > 1) same++; } const A = snap(), slid = S.map((x, i) => (x.slid || 0) - s0[i]), full = S.map((x, i) => x.n - n0[i]);
          for (const x of S) x.key = ''; draw(); const B = snap(); cam.x += 400; draw(); const jump = S.map((x, i) => x.n - n0[i]); fk.pause(false); return { slid, full, same, px: A.length / 4, differ: diff(A, B), apart: apart(A, B, canvas.width, canvas.height), jump }; })()""")
        e += pg.errors[:1]
    async with run.game(SEED, setup=('Normal',), test=False) as pg:
        await run.step(pg, 2)
        await pg.evaluate("new Promise((ok) => setTimeout(ok, 600))"); out['save'] = [await pg.evaluate("MENU.log.saves.ok")]; held = []  # the save of the opening beat is stored a moment after it is asked for: let it land before counting
        for _ in range(await pg.evaluate("D.saveBeat[0]") + 5):
            held.append(await pg.evaluate("(() => { const n = ptrs.size; ptrs.set(99, [0, 0, 0, 0]); return n; })()")); await run.step(pg, 1)
        await pg.evaluate("new Promise((ok) => setTimeout(ok, 300))"); out['held'] = sum(held[1:])
        out['save'].append(await pg.evaluate("(() => { const n = MENU.log.saves.ok; ptrs.clear(); return n; })()"))
        await run.step(pg, 2); await pg.evaluate("new Promise((ok) => setTimeout(ok, 300))"); out['save'].append(await pg.evaluate("MENU.log.saves.ok"))
        out['log'] = await pg.evaluate("(() => { const was = FK.paused(); fk.pause(false); for (let i = 0; i < 5; i++) draw(); fk.pause(was); const L = JSON.parse(MENU.logText()), rows = Object.values(L.frames || {}); return { cols: typeof L.frameCols, rows: rows.length, shape: rows[0] && rows[0].length, n: rows[0] && rows[0][0], pixels: L.pixels }; })()")
        e += pg.errors[:1]
    return out, e

async def v153_look():
    """v153, the look (Albert, Dec 8 20:52: trees "flicker in place, disappear sometimes and come back. Mainly when you are walking through it"; of the mock-ups: "B."; 21:14: "For the buildings you'll have to fix the shadows.. they are odd shapes that don't make sense"). Trees: a dense wood on screen, one soldier put far off, then deep in it: how much of the picture changes, and where he is drawn. Depth: the pass run on a test picture of one solid square and one faint disc; a figure's own outline; a House's footing."""
    out = {}; e = []
    async with run.game(13, setup=('Normal',), test=True) as pg:
        await run.step(pg, 3)
        out['trees'] = await pg.evaluate("""(() => { const T = D.tile, tree = things.find((t) => t.kind === 'tree' && things.filter((q) => q.kind === 'tree' && Math.abs(q.bx - t.bx) < 120 && Math.abs(q.by - t.by) < 120).length > 70); fk.pause(true); const v = FK.toView(tree.bx, tree.by, D.land); FK.cam.x = v[0]; FK.cam.y = v[1]; FK.cam.z = 1.39;
          const c = Object.keys(fk.SH).find((x) => ECON.soldier(x)), u = fk.spawn(c, 0, fk.tileAt(tree.bx, tree.by + 60 * T), fk.rng), place = (bx, by) => { u.bx = bx; u.by = by; u.k = fk.tileAt(bx, by); [u.vx, u.vy] = FK.toView(bx, by, D.land); }, W = 520, crop = () => { const o = document.createElement('canvas'); o.width = o.height = W; const q = o.getContext('2d'); q.drawImage(canvas, canvas.width / 2 - W / 2, canvas.height / 2 - 300, W, W, 0, 0, W, W); return q.getImageData(0, 0, W, W).data; }, diff = (a, b) => { let n = 0; for (let p = 0; p < a.length; p += 4) if (Math.abs(a[p] - b[p]) + Math.abs(a[p + 1] - b[p + 1]) + Math.abs(a[p + 2] - b[p + 2]) > 40) n++; return n; };
          place(tree.bx, tree.by + 600); draw(); draw(); const A = crop(), far = [UNDER.has(u), COVER.size]; place(tree.bx - 10, tree.by - 5); draw(); const B = crop(), deep = [UNDER.has(u), COVER.size]; place(tree.bx + 4, tree.by + 2); draw(); const C2 = crop(); return { far, deep, moved: [diff(A, B), diff(B, C2)], trees: things.filter((t) => t.deep).length }; })()""")
        out['depth'] = await pg.evaluate("""(() => { const c = document.createElement('canvas'); c.width = c.height = 200; const q = c.getContext('2d'), g0 = g; q.fillStyle = '#c08040'; q.fillRect(40, 40, 60, 60); q.globalAlpha = 0.3; q.fillStyle = '#403020'; q.beginPath(); q.arc(150, 150, 25, 0, 7); q.fill(); q.globalAlpha = 1; g = q; try { depth(1, 100); } finally { g = g0; } const at = (x, y) => [...q.getImageData(x, y, 1, 1).data];
          const lk = Object.keys(LOOKS).find((k) => SPRITE[k] && U[Object.keys(U).find((x) => U[x][1] === k && ECON.soldier(x))]), f = figure(lk, C.blue, 0, 0, 1, 0), d = f.getContext('2d').getImageData(0, 0, f.width, f.height).data, w = f.width, h = f.height, al = (x, y) => (x < 0 || y < 0 || x >= w || y >= h ? 0 : d[(y * w + x) * 4 + 3]); let edge = 0, dark = 0; for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (al(x, y) > 200 && (al(x - 1, y) < 40 || al(x + 1, y) < 40 || al(x, y - 1) < 40 || al(x, y + 1) < 40)) { edge++; const p = (y * w + x) * 4; if (d[p] < 90 && d[p + 1] < 90 && d[p + 2] < 90) dark++; }
          const [HC] = fk.bought('House'), b = bldSprite(HC, C.blue, 1, 0, 0, true, 0, undefined, PIC.house.looks[1]) /* v193: the late House, of stone and timber; the early one is thatch and daub */, bd = b.getContext('2d').getImageData(0, 0, b.width, b.height).data; let stone = 0, blob = 0, solid = 0; for (let p = 0; p < bd.length; p += 4) { if (bd[p + 3] > 200) { solid++; if (Math.abs(bd[p] - bd[p + 1]) < 14 && Math.abs(bd[p + 1] - bd[p + 2]) < 18 && bd[p] > 80 && bd[p] < 175) stone++; if (bd[p] < 40 && bd[p + 1] < 40 && bd[p + 2] < 50) blob++; } }
          return { ringBySquare: at(38, 70), squareLit: at(45, 45), squareShaded: at(95, 95), byDisc: at(150, 121), disc: at(150, 150), edge, dark, stone, blob, solid }; })()""")
        e += pg.errors[:1]
    return out, e

async def v152_fast():
    """v152, the fast faults (Albert, Dec 8 20:52: "the screen registers my finger on the screen when it's not so when I scroll it zooms"; "If you want to make a save button"; "any unit that is in the middle of construction gets trapped when the building is done"; 19:55: "more theatrical and dynamic"). Fingers: presses and lifts sent to the map as the phone sends them, one lift withheld each time, with the phone's own list of touches. Off a building: a Town Center laid on two idle villagers standing at its middle, one then ordered away. The strike: two swordsmen set to fight, the pose the first is drawn in sampled for six seconds. Save: a game that saves, the Pause sheet's Save tapped."""
    out = {}; e = []
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        await run.step(pg, 2)
        out['fingers'] = await pg.evaluate("""(async () => { const out = {}, cv = canvas, pe = (ty, id, x, y) => cv.dispatchEvent(new PointerEvent(ty, { pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch' })), te = (ty, pts) => { const ev = new Event(ty, { bubbles: true }); Object.defineProperty(ev, 'targetTouches', { value: pts.map(([clientX, clientY]) => ({ clientX, clientY })) }); cv.dispatchEvent(ev); }, wait = () => new Promise((ok) => setTimeout(ok, 20));
          const cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; let taps = 0; const count = () => { taps++; return false; }; HOOK.tap.unshift(count); const X = cw / 2, Y = ch / 3;
          pe('pointerdown', 5, X - 80, Y); const z0 = cam.z, x0 = cam.x; pe('pointerdown', 6, X + 40, Y); te('touchstart', [[X + 40, Y]]); out.left = ptrs.size; pe('pointermove', 6, X + 90, Y); out.zoomed = cam.z !== z0; out.panned = cam.x !== x0; pe('pointerup', 6, X + 90, Y); te('touchend', []); await wait(); out.after = ptrs.size;
          pe('pointerdown', 7, X - 80, Y); pe('pointerdown', 8, X + 40, Y); te('touchstart', [[X + 40, Y]]); pe('pointerup', 8, X + 40, Y); te('touchend', []); await wait(); out.taps = taps; out.after2 = ptrs.size;
          const z1 = cam.z; pe('pointerdown', 1, X - 40, Y); te('touchstart', [[X - 40, Y]]); pe('pointerdown', 2, X + 40, Y); te('touchstart', [[X - 40, Y], [X + 40, Y]]); out.two = ptrs.size; pe('pointermove', 2, X + 120, Y); out.pinch = cam.z !== z1; pe('pointerup', 2, X + 120, Y); te('touchend', [[X - 40, Y]]); await wait(); out.one = ptrs.size; const t1 = taps; pe('pointerup', 1, X - 40, Y); te('touchend', []); await wait(); out.none = ptrs.size; out.noTap = taps === t1;
          pe('pointerdown', 9, X, Y); document.dispatchEvent(new Event('visibilitychange')); out.hid = ptrs.size;
          pe('pointerdown', 10, X - 80, Y); cv.dispatchEvent(new PointerEvent('lostpointercapture', { pointerId: 10 })); pe('pointerdown', 11, X + 40, Y); out.loose = ptrs.size; pe('pointerup', 11, X + 40, Y); te('touchend', []); await wait();
          HOOK.tap.splice(HOOK.tap.indexOf(count), 1); cv.setPointerCapture = cap; FK.select(null); MENU.render(true); return out; })()""")
        out['laid'] = await pg.evaluate("""(() => { const N = fk.N, HC = Object.keys(FK.B).find((c) => FK.B[c][1] >= 6 && !FK.B[c][2] && D.cost[c] && !['Shore', 'Line', 'Gate', 'Span'].some((x) => FK.SH[c].ticks.includes(x))), [v, w] = units.filter((u) => u.side === 0 && FK.has(u, 'Gather')), n = FK.B[HC][1]; let best = null; for (let r = 6; r < 60 && !best; r++) for (let dj = -r; dj <= r && !best; dj++) for (let di = -r; di <= r && !best; di++) { const i = (v.k % N) + di, j = Math.floor(v.k / N) + dj; if (ECON.canPlace(HC, i, j)) best = [i, j]; }
          const [bx, by] = FK.toBoard((best[0] + n / 2) * D.tile, (best[1] + n / 2) * D.tile); for (const u of [v, w]) { u.bx = bx + (u === w ? D.tile : 0); u.by = by; FK.place(u); Object.assign(u, { job: 'idle', target: null, path: null, then: null, spot: null }); }
          const t = ECON.site(0, HC, best[0], best[1]); let far = null; for (let a = n + 6; a < 60 && far == null; a++) for (const [x, y] of [[a, 0], [-a, 0], [0, a], [0, -a]]) { const k = fk.tileAt(t.bx + x * D.tile, t.by + y * D.tile); if (far == null && fk.walkable(k, w)) far = k; }
          window.T52 = { v, w, t, far }; return { n, laid: !!t, under: [OCC[v.k], OCC[w.k]], shut: [fk.walkable(v.k, v), fk.walkable(w.k, w)], went: fk.go(w, far) }; })()""")
        await run.step(pg, 30)
        out['off'] = await pg.evaluate("""(() => { const { v, w, t, far } = T52, on = (u) => u.k % fk.N >= t.i && u.k % fk.N < t.i + t.n && Math.floor(u.k / fk.N) >= t.j && Math.floor(u.k / fk.N) < t.j + t.n; return { on: [on(v), on(w)], open: [fk.walkable(v.k, v), fk.walkable(w.k, w)], near: +(FK.dist(v, t) / D.tile).toFixed(1), reached: w.k === far || FK.dist(w, { bx: fk.tileMid(far)[0], by: fk.tileMid(far)[1] }) < 2 * D.tile }; })()""")
        await pg.evaluate("""(() => { const h = fk.seatOf(0), c = Object.keys(FK.SH).find((x) => ECON.soldier(x) && FK.SH[x].body === 'person' && FK.stat(x, 0, 'rng') <= DRS.body.melee); let k0 = null; for (let r = 30; r < 90 && k0 == null; r++) { const k = fk.tileAt(h.bx + r * D.tile, h.by); if (fk.walkable(k) && fk.walkable(k + 1) && !units.some((u) => Math.hypot(u.bx - fk.tileMid(k)[0], u.by - fk.tileMid(k)[1]) < 8 * D.tile)) k0 = k; }
          const a = fk.spawn(c, 0, k0, fk.rng), b = fk.spawn(c, 1, k0 + 1, fk.rng); for (const u of [a, b]) u.hp = u.hpMax = 100000; WAR.fight(a, b, true); WAR.fight(b, a, true); window.T52s = { a, b }; })()""")
        seen = [0, 0, 0, 0]
        for _ in range(60):
            await run.step(pg, 0.1)
            q = await pg.evaluate("(() => { const u = T52s.a, lk = U[u.code][1], look = (u.alt && SPRITE[lk].alt) || lk, col = SIDES[u.side].col, sp = unitSprite(u, 1), X = lookPic(u) /* v193: the look by rank, job and sex */, pose = (fr) => sp === (X && X.poses ? picOf(X.poses[PX.pose[fr]], 1, X.q || PX.fig, col) /* v189: a look with pictures strikes in its striking picture */ : figure(look, col, rankOf(u.code, u.side), fr, 1, kitOf(u.side, u.code))), ha = K.t - (HIT.get(u) ?? -Infinity), fresh = !moving(u) && ha <= DRS.body.lunge[0]; return [pose(D.strikePose), pose(0), fresh, pose(D.strikePose) === fresh]; })()")
            seen = [a + int(b) for a, b in zip(seen, q)]
        out['strike'] = seen; e += pg.errors[:1]
    async with run.game(SEED, setup=('Normal',), test=False) as pg:
        await run.step(pg, 3)
        out['save'] = await pg.evaluate("""(async () => { const out = {}, btn = (v) => [...document.querySelectorAll('[data-v]')].find((b) => b.offsetParent !== null && b.dataset.v.split('|')[0] === v), wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
          FK.pause(true); MENU.render(true); await wait(50); const b = btn('savenow'); out.word = b ? b.textContent.trim() : null; const ok0 = MENU.log.saves.ok; if (b) b.click(); await wait(500); const b2 = btn('savenow'); out.word2 = b2 ? b2.textContent.trim() : null; out.saves = MENU.log.saves.ok - ok0; out.row = b2 ? [...b2.parentElement.children].map((x) => x.textContent.trim()).filter(Boolean) : []; const R = b2.parentElement.parentElement.getBoundingClientRect(), A = b2.parentElement.getBoundingClientRect(); out.fits = A.right <= R.right + 1 && A.left >= R.left; return out; })()""")
        e += pg.errors[:1]
    return out, e

async def v150_art():
    """v150 (Albert, Dec 8 08:11: "do an artistic and design pass to level up the drawings ... wall and tower drawings feel flat and not substantial ... buildings seem thin"): the frame a building is painted in against a tile's two edges on the screen; a run of five wall pieces with two more turning down from its first, and what each piece knows of its neighbours; then, zoomed far out at his corner, the colour of the screen at a point past the square of tiles and at a point of unseen deep water on it."""
    out = {}; e = []
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        out['frame'] = await pg.evaluate("""(() => { const T = D.tile, V = (sx, sy) => FK.toView(...FK.toBoard(sx, sy), 0), o = V(FK.MID, FK.MID), a = V(FK.MID + T, FK.MID), b = V(FK.MID, FK.MID - T), r = (x) => +x.toFixed(5); return [[r(COS), r(SKEW)], [r((a[0] - o[0]) / T), r((a[1] - o[1]) / T)], [r(COS * ART_T * ART_S), r(SKEW * ART_T * ART_S - ART_T)], [r((b[0] - o[0]) / T), r((b[1] - o[1]) / T)]]; })()""")
        out['join'] = await pg.evaluate("""(() => { const h = FK.seatOf(0), N = FK.N; for (const k in SIDES[0].store) SIDES[0].store[k] = 9999; let at = null; for (let r = 6; r < 40 && !at; r++) for (let d = -r; d <= r && !at; d++) { const i = h.i + d, j = h.j - r; if ([0, 1, 2, 3, 4].every((q) => ECON.canPlace('BW1', i + q, j, 0)) && [1, 2].every((q) => ECON.canPlace('BW1', i, j + q, 0))) at = [i, j]; } if (!at) return null;
          const [i, j] = at, L = (di, dj, n, from = 0) => Array.from({ length: n }, (_, q) => (j + dj * (q + from)) * N + i + di * (q + from)); ECON.lay(0, 'BW1', L(1, 0, 5)); ECON.lay(0, 'BW1', L(0, 1, 2, 1)); const W = (di, dj) => things.find((t) => t.kind === 'bld' && t.i === i + di && t.j === j + dj), lv = (t) => (t ? FK.levelOf(t)[0] : null); return [lv(W(0, 0)), lv(W(2, 0)), lv(W(4, 0)), lv(W(0, 1)), lv(W(0, 2))]; })()""")
        out['sea'] = await pg.evaluate("""(() => { const [w, hh] = FK.size(), c = FK.toView(FK.B0, FK.B1, 0); FK.cam.z = 0.2; FK.cam.x = c[0]; FK.cam.y = c[1]; FK.keepOn(); MENU.S.tab = null; MENU.render(true); draw(); draw(); const X = expOf(0), cv = canvas, px = (x, y) => [...cv.getContext('2d').getImageData(Math.round(x * dpr), Math.round(y * dpr), 1, 1).data].slice(0, 3); let off = null, on = null;
          for (let y = hh * 0.45; y < hh * 0.8 && !(off && on); y += 12) for (let x = 6; x < w - 6 && !(off && on); x += 12) { const [k, u] = FK.hitAt(x, y); if (u) continue; if (k < 0) off = off || [x, y]; else if (!X[cellK(k)] && H[k] < -D.wade) on = on || [x, y]; } if (!off || !on) return [!!off, !!on, null]; const a = px(...off), b = px(...on); return [a, b, Math.max(...a.map((v, n) => Math.abs(v - b[n])))]; })()""")
        e += pg.errors[:1]
    return out, e

async def v149_angle():
    """v149 (Albert, Dec 8 07:54: "something is bugging me about the map angle"; 08:11: "Switch angle"): the grid turned 45 and seen from 30. A tile's four corners as the screen draws them: how wide, how high, and the slope of its two edges. Whether every point of the board lies on a tile, and the site's side against what the turn asks. Then a villager sent to the fish nearest his Town Center with no Dock standing: whether a Dock is laid and how far from the fish, in reaches (D.fish.near); on v148 it was laid 48 tiles off or refused."""
    out = {}; e = []
    async with run.game(SEED) as pg:
        await run.step(pg, 2)
        out['tile'] = await pg.evaluate("""(() => { const T = D.tile, m = FK.MID, V = (sx, sy) => FK.toView(...FK.toBoard(sx, sy), 0), P = [V(m, m), V(m + T, m), V(m + T, m + T), V(m, m + T)], X = P.map((p) => p[0]), Y = P.map((p) => p[1]);
          return [Math.max(...X) - Math.min(...X), Math.max(...Y) - Math.min(...Y), (P[1][1] - P[0][1]) / (P[1][0] - P[0][0]), (P[3][1] - P[0][1]) / (P[3][0] - P[0][0])].map((x) => +x.toFixed(6)); })()""")
        out['cover'] = await pg.evaluate("""(() => { const T = D.tile, r = (fromBook('angles').turn * Math.PI) / 180; let off = 0, n = 0; for (let y = FK.B0; y <= FK.B1; y += T) for (let x = FK.B0; x <= FK.B1; x += T) { n++; if (FK.tileAt(x, y) < 0) off++; }
          return [n, off, D.site, +(D.board * (Math.abs(Math.cos(r)) + Math.abs(Math.sin(r)))).toFixed(1), FK.N]; })()""")
        out['dock'] = await pg.evaluate("""(() => { const h = FK.seatOf(0), [u] = ECON.villagersOf(0), was = new Set(fk.blds()), W = FK.waters(); let kw = null, bd = Infinity; for (let q = 0; q < W.length; q++) if (W[q] > 0) { const [x, y] = FK.tileMid(q), d = Math.hypot(x - h.bx, y - h.by); if (d < bd) { bd = d; kw = q; } } SIDES[0].store.wood = 5000;
          const ok = ECON.shoreFish([u], kw) === 1, b = fk.blds().find((x) => !was.has(x)), c = u.target; return [ok, !!b, c && c.cast ? +(Math.hypot(...FK.tileMid(kw).map((v, i) => v - [c.bx, c.by][i])) / D.tile).toFixed(1) : null, D.fish.off]; })()""")
        e += pg.errors[:1]
    return out, e

async def v147_winter():
    """v147, winter in its place and snow that builds (Albert, Dec 8 07:36). The year's weather replayed alone, with the mean air of each quarter of each season; and, on the map of his 64-minute match, how the snow lies by the ground's relief (the land's walking height is a flat shelf; its hills are its relief): the drift on the highest and lowest tenths of the land, and how much of each, and of all the land, a dusting, a fall and a deep snow cover."""
    async with run.game(2180768437, setup=('Normal',)) as pg:
        J = pg.evaluate; await run.step(pg, 1)
        return await J("""(() => { fk.pause(true); const Y = D.year, S = D.season, dt = 0.5, Q = Array.from({ length: 16 }, () => [0, 0]), t0 = K.t; for (let t = 0; t < Y; t += dt) { climate(dt); const q = Math.floor((((K.t + D.startIn * S) % Y) / S) * 4); Q[q][0] += K.temp; Q[q][1]++; } const air = Q.map(([a, n]) => +(a / n).toFixed(1));
          const N = fk.N, land = []; for (let k = 0; k < N * N; k++) if (H[k] > 0) land.push(k); land.sort((a, b) => RELIEF[a] - RELIEF[b]); const n = Math.floor(land.length / 10), low = land.slice(0, n), high = land.slice(-n), mean = (A, f) => A.reduce((x, k) => x + f(k), 0) / A.length, drift = (A) => { K.snow = 1; return +mean(A, (k) => fk.snowAt ? fk.snowAt(k) : MDRIFT[k]).toFixed(2); }, cover = (A, d) => { K.snow = d; return +mean(A, (k) => +(K.snow * MDRIFT[k] > G.snow.covers)).toFixed(2); };
          return { air, drift: [drift(low), drift(high)], dusting: [cover(low, 0.3), cover(high, 0.3), cover(land, 0.3)], fall: [cover(low, 1), cover(high, 1), cover(land, 1)], deep: cover(land, G.snow.full), steps: D.paper.snow.steps }; })()"""), pg.errors[:2]






async def v136():
    """v136 (Albert, Dec 7: "Ok build - go go go"; the first of three, the fixes that leave play as it was), on the map of his 306-minute match. One game: the Jobs bar's plus; a tap on the map that resumes a paused game; forty swordsmen a side fighting to the death, counting the times the game asks who stands near a man; then, paused and on the game's own clock, the screen lock (a stand-in for the phone's, counting what is let go), the camera sent 238 px off, and the quality level set one step down with its climb shortened to a second. Each was run against v135 first and failed there: nothing learned, the panel still up, 49 looks a man a second, the lock held, the camera not moved, the level back at full."""
    out = {}
    async with run.game(412062127, setup=('Normal',)) as pg:
        J = pg.evaluate; await J("(() => { window.REL = 0; Object.defineProperty(navigator, 'wakeLock', { configurable: true, value: { request: async () => ({ release: async () => { REL++; } }) } }); return 0; })()")
        await J(ARMY134); await run.step(pg, 2); await J(CTL)
        out['jobs'] = await J("(() => { Z.tap('mtab|Jobs|'); MENU.render(true); const b = [...document.querySelectorAll('[data-v]')].find((x) => x.offsetParent !== null && x.dataset.v.startsWith('jpm|') && /:1\\b/.test(x.dataset.v) && !x.dataset.v.includes('people')), y = b ? b.dataset.v.split('|')[1].split(':')[0] : null, was = localStorage.getItem('fk.learned'); if (b) b.click(); return [y, was, Object.keys(JSON.parse(localStorage.getItem('fk.learned') || '{}')).sort().join()]; })()")
        out['panel'] = await J("(() => { const k = Y.at(6, -12), [bx, by] = fk.tileMid(k), [vx, vy] = fk.toView(bx, by, fk.H[k]); fk.cam.x = vx; fk.cam.y = vy; fk.pause(true); Object.assign(MENU.S, { tab: null, war: false, ghost: null }); MENU.render(true); const a = document.getElementById('spd').className; fk.tap(...fk.toScreen(vx, vy)); return [a, fk.paused(), document.getElementById('spd').className]; })()")
        await J("(() => { fk.pause(false); const c = fk.kinds('Foot')[0]; window.YROT = 1; window.MY = Y.mk(c, 0, 6, -12, 40); window.FOE = Y.mk(c, 3, 6, -15, 40); window.YROT = 0; for (const u of [...MY, ...FOE]) u.heart = 'death'; return 0; })()")
        for _ in range(3): await run.step(pg, 1); await J("Y.come(FOE, MY)")
        await J("(() => { const f = fk.unitsNear; window.SCANS = 0; fk.unitsNear = (...a) => { SCANS++; return f(...a); }; window.N0 = Y.live(MY).length + Y.live(FOE).length; return 0; })()")
        await run.step(pg, 4)
        out['scans'] = await J("[N0, Math.round(SCANS / N0 / 4), MY.filter((u) => u.target).length]")
        await run.step(pg, 1); await pg.wait_for_timeout(50); out['lock'] = [await J("!!wakeL")]
        out['cam'] = [await J("(() => { fk.pause(true); MENU.S.tab = null; const k = Y.at(30, -12), [bx, by] = fk.tileMid(k), [vx, vy] = fk.toView(bx, by, fk.H[k]); window.CAMTO = [vx, vy]; const d0 = Math.hypot(cam.x - vx, cam.y - vy); DRAW.lvl = 0; fk.camGo(vx, vy); window.__release(); return Math.round(d0); })()")]
        for _ in range(40):
            await pg.wait_for_timeout(500)
            if await J("cam.tx === undefined"): break
        out['cam'] += await J("[Math.round(Math.hypot(cam.x - CAMTO[0], cam.y - CAMTO[1])), cam.tx === undefined, fk.paused()]")
        out['lock'] += await J("[!!wakeL, REL]")
        await J("(() => { D.draw.climb = 1; DRAW.lvl = 1; DRAW.ema = DRAW.fast = DRAW.slow = null; return 0; })()"); await pg.wait_for_timeout(3500)
        out['lvl'] = await J("[DRAW.lvl, fk.paused()]")
        return out, pg.errors[:2]

async def v194_sea():
    """v194, the sea's wind and waves (Albert, Dec 10: the sea "one system a build", "all the math right"; Dec 19, N684: "Build all"; D491; QCW, QCX, QCY; E3005 to E3012). On the kept seed's map. The numbers: what the wind leaves a rowed boat and the Ferry at set winds and courses, and the waves' height on open water against the manual's formula worked here. The map: how much of the sea lies open to a wind from the left and how much in the lee of land, and the same water with the wind turned. Played, with the breeze held at 9 m/s to the right in dry weather: a war boat on open water rowed into the wind and then before it, its speed each way and the words that float over it. The Weather sheet: its row for the sea, its seven costs three to a row, the sea's cost tapped; and both again in a calm."""
    async with run.game(SEED, setup=('Normal',), test=True) as pg:
        J = pg.evaluate; await run.step(pg, 2); o = {}
        o['n'] = await J("""(() => { const S = D.sailing, set = (v) => { K.seaw = v; K.ua = S.waves.a * Math.abs(v) ** S.waves.b; }, r = (x) => +x.toFixed(3), w = (code, c) => r(FK.seaAt(code, 0, c, 0)[0]), out = {}, e = Math.cos(S.eye * Math.PI / 180);
          set(0); out.calm = [w('UB1', 1), w('UB2', 1), w('UB2', -1), w('UB3', 0)]; set(10); out.row = [w('UB2', 1), w('UB2', 0), w('UB2', -1), w('UB1', 1)]; set(S.fresh / S.top); out.fair = [w('UB3', 0), w('UB3', -1), w('UB3', 1)]; set(S.fresh); out.top = [w('UB3', -1), w('UB3', 0), w('UB3', e - 1e-6), w('UB3', e + 1e-6), w('UB3', 1)]; set(40); out.gale = [w('UB3', -1), w('UB2', 1)];
          set(10); out.ua = r(K.ua); out.open = r(FK.swellOpen()); out.wave = [r(FK.seaAt('UB1', 0, 0, 0.5)[1]), r(FK.seaAt('UB3', 0, 0, 0.5)[1]), r(FK.seaAt('UB1', 0, 0, 9)[1]), r(FK.seaAt('UB1', 0, 0, 0)[1])]; out.book = [S.rig.UB3, S.beat, S.top, S.waves.most, S.waves.per, S.len.UB1, S.len.UB3, S.waves.open];
          const N = fk.N, F1 = FK.fetchOf(1), F0 = FK.fetchOf(0); let sea = 0, lee = 0, open = 0, turned = 0, land = 0, pond = 0; for (let k = 0; k < N * N; k++) { if (H[k] > 0) { land += F1[k] > 0 || F0[k] > 0; continue; } if (LAKER[k]) { pond = Math.max(pond, F1[k], F0[k]); continue; } if (RUN[k] || !SAIL[k]) continue; sea++; if (F1[k] < 500) lee++; if (F1[k] >= S.waves.open) open++; if (F1[k] < 500 && F0[k] >= S.waves.open) turned++; }
          out.map = { sea, lee, open, turned, land, pond: Math.round(pond) }; set(0); return out; })()""")
        o['spot'] = await J("""(() => { fk.fog(false); BREEZE = () => 0.6; const N = fk.N, S = D.sailing, F1 = FK.fetchOf(1), F0 = FK.fetchOf(0), Wt = FK.waters(), b = { code: 'UB2', side: 0 }, far = (k, dx) => { const [x, y] = fk.tileMid(k); return fk.tileAt(x + dx, y); }, clear = (k) => [-1, 1].every((s) => [8, 16, 24, 32].every((n) => { const q = far(k, s * n * D.tile); return q >= 0 && afloat(q, b) && Wt[q] === Wt[k] && F1[q] >= S.waves.open && F0[q] >= S.waves.open; }));
          let k = -1; for (let q = 0; q < N * N && k < 0; q += 5) if (afloat(q, b) && !LAKER[q] && !RUN[q] && F1[q] >= S.waves.open && F0[q] >= S.waves.open && clear(q)) k = q; if (k < 0) return null; const u = fk.spawn('UB2', 0, k, fk.rng); window.SB = u; window.SBfar = far; cam.x = u.vx; cam.y = u.vy; cam.z = 1; return [k, Math.round(F1[k])]; })()""")
        await run.step(pg, 1); o['wind'] = await J("[+K.seaw.toFixed(2), +K.wind.toFixed(2), +FK.swellAt(SB.k).toFixed(3), +FK.swellOpen().toFixed(3)]")
        async def leg(sign):
            await J(f"(() => {{ SB.x0 = SB.bx; WAR.order([SB], null, SBfar(SB.k, {sign} * 30 * D.tile)); }})()"); said = set()
            for _ in range(4):
                await run.step(pg, 1); said |= set(await J("MENU.floats().filter((f) => f.k === (SB.ord || SB)).map((f) => f.w + (f.good ? '+' : '-'))"))
            words = ','.join(sorted(said))
            r = await J("(() => { const [wind, wave] = FK.seaParts(SB); return [+SB.mps.toFixed(3), +wind.toFixed(3), +wave.toFixed(3), +SB.ux.toFixed(2), +(fk.stat('UB2', 0, 'spd') * fk.weatherShare('UB2', 0, true)).toFixed(3), SB.job]; })()"); await run.step(pg, 8); return r + [words, await J("Math.round((SB.bx - SB.x0) / D.tile)")]
        o['up'] = await leg(-1); await run.step(pg, 14); o['down'] = await leg(1)
        await J("fk.pause(true)"); await J("(MENU.render(true), document.querySelector('.strip .cell[data-v=\"tab|Weather\"]').click(), 1)"); await pg.wait_for_timeout(200); await J("(MENU.render(true), 1)")
        SHEET = """(() => { const P = document.querySelector('#panel'), rows = [...P.querySelectorAll('.wxr')].map((r) => r.innerText.replace(/\\n+/g, ': ')), cells = [...P.querySelectorAll('.cell[data-v^="wx|"]')], box = P.getBoundingClientRect();
          return { rows, cells: cells.map((c) => { const q = c.getBoundingClientRect(); return [c.dataset.v.split('|')[1], c.classList.contains('bad'), c.innerText.replace(/\\n+/g, ' '), Math.round(q.top), Math.round(q.left), Math.round(q.width), c.scrollWidth <= c.clientWidth + 1 && q.right <= box.right + 1]; }), text: P.innerText.replace(/\\n+/g, ' ') }; })()"""
        o['sheet'] = await J(SHEET); await J("document.querySelector('#panel .cell[data-v=\"wx|sea\"]').click()"); await pg.wait_for_timeout(150); await J("(MENU.render(true), 1)"); o['tapped'] = await J(SHEET)
        await J("(BREEZE = () => 0, fk.pause(false), 1)"); await run.step(pg, 1); await J("(fk.pause(true), MENU.render(true), 1)"); o['calm'] = await J(SHEET); o['still'] = await J("[+K.seaw.toFixed(2), FK.seaParts(SB).map((x) => +x.toFixed(3))]")
        return o, pg.errors[:2]


async def check_game():
    a, gathered, people, errs = await play()
    rule('the game loads and a match starts', people > 0, f'{people} people and animals on the board')
    rule(f'{MINUTES} minutes of play, no errors', not errs, '; '.join(errs[:2]))
    rule('villagers gather', gathered > 0, f'food and wood up {gathered:.0f}')
    b, *_ = await play(after_another=True)
    rule('the same seed plays the same match, even straight after another game', a == b, a if a == b else f'{a} then {b}')
    pics, errs, placed, steps = await draw()
    rule('a building can be picked and placed from the Build menu', placed == 1, f'{placed} placed, taps landed: {steps}')
    rule('20 seconds on screen, no errors', not errs, '; '.join(errs[:2]))
    rule(f'pictures in memory under {PICTURES_MB} MB', pics['mb'] <= PICTURES_MB, f"{pics['count']} pictures, {pics['mb']} MB")
    fa, ab, moved, apart, most, walking = await orders()
    rule('two groups keep their own orders: each ends at its own spot, and every soldier never picked ends where he stood (the worst one under 1 tile; he may give way while a group passes)', max(fa, ab) < apart / 2 and moved < 1 and not walking, f'foot {fa:.1f} tiles from its spot, archers {ab:.1f} from theirs, the spots {apart:.1f} apart; of those never picked the worst ended {moved:.1f} tiles off, the farthest any gave way {most:.1f}')
    held, after = await stands()
    rule('a wall stands until the next order: the picked foot hold it two minutes on, the archers never picked do not, a move drops it', held[0] > 0 and held[1] == 0 and after[0] == 0, f'{held[0]} foot in the wall after two minutes, {held[1]} archers; {after[0]} after a move')
    far, idle, gone = await chase()
    rule('soldiers told to attack a foe who walks out of sight keep going to where he was last seen', idle == 0 and gone > 20, f'the foe {far:.0f} tiles off; a minute on, {idle} archers idle, the first {gone:.0f} tiles from where he started')
    won, lost = await tower(10), await tower(6)
    rule('a band winning against the building it was sent at stays and brings it down', won['tower'] == 0 and won['alive'] > 0, f"ten foot at a tower: the tower at {won['tower']}, {won['alive']} alive")
    rule('a band that breaks does not walk back into the building one at a time', lost['tower'] > 0 and lost['ever'] > 0 and lost['onIt'] == 0 and lost['near'] == 0, f"six foot at a tower: the tower at {lost['tower']}, {lost['alive']} alive, {lost['ever']} of them broke at some time (counted as it happens since Nov 25: on open ground the broken are shot as they run), {lost['onIt']} back on it, {lost['near']} within 15 tiles")
    foot, bow = await defends()
    rule('Defend sends the picked soldiers at whoever is attacking the town, and nobody else', foot > 0 and bow == 0, f'{foot} foot on the raiders five seconds on, {bow} archers')
    pe = await picks_end()
    rule('every order ends the pick: a War move, villagers sent to a bush; Retreat, a switch since Nov 26, keeps it', pe[:5] == [0, 8, 0, 10, 10] and pe[5][0] == 3 and pe[5][1] == 0 and pe[5][2] > 0, f'picked after each tap (War, Archers, a move, Foot, Retreat), villagers [before, after, went]: {pe}')
    rg = await rings()
    rule('an order at a foe draws no ring where the foe stood; a move keeps its ring', rg == [False, True], f'live orders, marked foe: {rg}')
    tk, tp = await told()
    rule('villagers keep to the find they were sent to, and a worker at a farm stays when raiders come', tk[0] == tk[1] and tp == [True, False], f'on the told bush after two minutes: {tk[0]} of {tk[1]}; farm worker still at the farm, ran: {tp}')
    gf, gh = await gaps()
    rule('fields may touch each other, a house keeps one tile from a house and two from the rest', gf == {'farmFarm0': True, 'farmMint0': True, 'farmHouse0': False, 'farmHouse2': True} and gh == {'house0': False, 'house1': True, 'barracks1': False, 'barracks2': True}, f'may stand there: {gf}, {gh}')
    mk, me = await marks()
    rule('your workplaces show who works them: the board draws the flags, glow and idle marks with no error', mk == [True, False, True, False, True, True] and not me, f'worked (farm, quarry, mint, foundry, pasture, tree farm): {mk}; errors: {me[:2]}')
    le, ll = await logs()
    rule('the copy log says how a band order ended and what killed anyone with no killer', bool(le) and le.get('foe dead') and le.get('new order') and ll.get('villagers: removed by you') == 1, f'last order ended: {le}; your losses: {ll}')
    h0, h1 = await home()
    rule('a villager whose find runs out goes idle, and a minute idle walks home to the town center', h0[0] == 'idle' and h1[0] == 'idle' and h1[1] < h0[1] - 20, f'job and tiles from the town center, just after and 100 s on: {h0}, {h1}')
    st = await site_taps()
    rule('a tap on your own site only picks it: two taps leave it standing with its card open, no trash by the finger, no "undefined"', st == [True, True, 0, False], f'stands, card open, trash pops, undefined shown: {st}')
    pg_, pk, pn, pm, pu = await patched()
    rule('every word floating over the map has its dark patch at the book strength, and a redrawn card keeps them in place; a box that carries its own shade has no patch under it', len(pg_) >= 1 and pn >= 3 and all(abs(o - pm) < 0.01 for _, _, o in pg_) and pk and pu[0] >= 10 and pu[1] == 0, f'{len(pg_)} patches under the Town Center card\'s {pn} words, strengths {sorted({o for _, _, o in pg_})}, same after a redraw: {pk}; War card: {pu[0]} shaded boxes, {pu[1]} with a patch under')
    pr, pl = await pressed()
    rule('a tapped button is pressed when the finger lands and let go after; a tap that redraws it still shows the press; nothing stays pressed', pr == [True, True, True] and pl == 0, f'pressed on landing, redrawn, pressed again: {pr}; still pressed after: {pl}')
    fw = await farway()
    rule('a band ordered at a town centre far round a forest finds the way (his Timberland map, D28 to D4)', fw[0] == 'D4' and len(fw[1]) == 6 and min(fw[1]) > 150,  # 392 steps before the home water moved (Nov 25), 288 since, 226 to 230 on the map as v149's turned tiles lay it, 331 to 335 on v161's rivers: the long way round. v165: 183 to 187, because a ford on the way can now be waded (N639) and the band takes it; the bar was 200 and is 150, still a way the old search gave up on
         f'to {fw[0]}: steps on each soldier\'s way {fw[1]}')
    fb, fd, fp, fm, ff, _, _ = await front_line()
    rule('a boxed group coming on (v135; a tap on its last man made the group until then): nobody goes for the man at the back, every soldier fights a man of its front, never one deeper unless that man is striking him, none of ours more than a reach past the front rank of the men still fighting, and a minute on we have lost fewer than they have', fb == 0 and fd == 0 and fp == 0 and fm < ff, f'on the man at the back: {fb}; most on a man deeper than the front: {fd}; most of ours past their front: {fp}; a minute on, lost {fm} of 20, they lost {ff} of 20')
    sm = await struck_on_march()
    rule('a group moved past archers who shoot it fights them and goes on to its spot: at the end none of the five is left within bowshot of ours, at least three are dead (one who broke and ran is not hunted on a Move), and ours stand at the spot', sm[3] == 0 and sm[1] >= 3 and sm[2] >= 1, f'of ours left, archers down of 5, ours at the spot, archers left within bowshot: {sm[:4]}')
    rule('struck on a move, a detachment turns on the party that struck it and the rest walk on (v182; Albert, Dec 13, N676: "only a few should separate not them all"; v135 turned the whole group, N600): four seconds in the order has the five archers as its group, and of the twenty no fewer than three and no more than seven are fighting, as many as the archers and half again', sm[4][0] and sm[4][1] == 5 and 3 <= sm[4][2] <= 7, f'the order has a group, its size, of ours fighting: {sm[4]}')
    rc = await rush()
    rule('foot sent at archers run in under the arrows and get within 3 tiles of them', rc < 3, f'closest any came: {rc:.1f} tiles')
    et, ef, eo, eb, ea = await elephant()
    rule('the war elephant: its blow tramples more than the one man it strikes, enemy foot near it lose nerve, arrows shake it, and gone amok it tramples its own', et >= 2 and ef < 1 and eo >= 1 and eb[0] > 0, f'enemy foot hurt in 8 s: {et} of 8; their least nerve: {ef:.2f}; own foot hurt by the amok one: {eo}; nerve lost to ten arrows, bare and armoured: {eb[0]:.2f}, {ea[0]:.2f}')
    ab0, ab1 = await batch_ab()
    rule('Wide takes half of an arrow that Line takes whole (Albert\'s Nov 21 Wide, derived from its spacing)', ab0['vk'] and abs(ab0['wide'] - ab0['line'] * 0.5) < 1e-6 and ab0['line'] > 0, f'line {ab0["line"]:.2f}, wide {ab0["wide"]:.2f}')
    rule('a computer with no wood and 9,000 iron takes hands off iron for wood within a minute and a half', ab1['jobs'].get('wood', 0) > 0 and ab1['jobs'].get('iron', 0) < ab0['was'], f'on iron at the start {ab0["was"]}, after: {ab1["jobs"]}')
    rule('the people cell reads people over room before the cap (Albert, Nov 24: caps showing)', ab1['cell'] is not None, f'cell: {ab1["cell"]}')
    rule('the villager card has Build, and its job tile says how many work that job', ab1['build'] and 'working' in ab1['tile'], f'Build: {ab1["build"]}; tile: {ab1["tile"]!r}')
    fw0, fw1 = await fish_and_walls()
    rule('fishing needs no Dock (v169; Albert, Dec 10, N651: "villagers can fish anywhere"; before, Nov 24: sent to fish with no Dock they laid one): two villagers sent at the nearest water fish from its shore, and no Dock is laid', fw0[1] == 2 and fw1[0] == 2 and fw1[1] == 0, f'sent {fw0[1]}; fishing at a cast, Docks laid: {fw1}')
    rule('a wall piece stands on a bank and in wading water, never in deep water, so a wall can run to the water with no gap (Albert, Nov 24)', fw0[0] == [True, True, False], f'bank, wading, deep: {fw0[0]}')
    dr, dn = await dead_research()
    rule('the research that did nothing now moves what the game reads: warmth, push, guides, twin; with Midwives two villagers train in the time of one', dr[0] == [0, 1, 1, 0] and dr[1][0] > 0 and dr[1][1] < 1 and dr[1][2] < 1 and dr[1][3] > 0 and dn == 2, f'before {dr[0]}, after {dr[1]}; villagers out after one training time: {dn}')
    nw = await no_way()
    rule('a wave leaves only on a whole route to its mark, and turns home at once when it stands with no way on', nw['sea'] and nw['none'] == 0 and nw['noWave'] and nw['went'] > 0 and nw['kept'] and nw['home'] and nw['cool'], str(nw))
    sp, sq = await spoils()
    rule('a side\'s last Town Center falls: the felling side takes the whole store, the fallen keep what every side starts with and fight on; with its last villager dead and soldiers left it is not beaten (Albert, Nov 24; the fall rule of Nov 28: no unit of any kind)', all(sp[0]) and all(sp[1]) and not sp[2] and sp[3] > 0 and not sq[0] and sq[1] > 0, f'conqueror got all: {sp[0]}; fallen keep the start: {sp[1]}; beaten at the seat: {sp[2]}; units standing: {sp[3]}; beaten with no villagers, soldiers left: {sq}')
    fl, fe = await full_lines()
    rule('a Train tap on a full line goes to the least busy barracks with room, says so in a note, and is refused only when every line is full', fl[1:5] == [fl[0], True, fl[0], 1] and fl[5] == fl[11] and fl[6:11] == [fl[0], False, fl[0], fl[0], 1] and not fe, f'line size, first filled, tap taken, the two lines, the note, second filled, last tap taken, the two lines, refused: {fl}; errors: {fe[:2]}')
    ti = await thin_ice()
    rule('thin ice: at four fifths of the thickness that bears him safely no soldier of any side gets a way onto the ice (since v140 a computer may by its nature risk a little under safe, a raider to about nine tenths, and his own go only with his leave: the v140 rules), none drowns, the ice stays whole; ice that bears yours lets the computer\'s on as well, one set of rules for every side (Albert, Nov 24)', ti is not None and ti[0] == [False] * 4 and ti[1] == [0, 0] and ti[2] == [True, True] and not ti[3], f'ways {ti and ti[0]}, drowned and holes {ti and ti[1]}, bears (yours, computer) {ti and ti[2]}, errors {ti and ti[3]}')
    ac, ae = await alarmed()
    rule('the alarm leaves nobody idle in the open: every building with room fills, the rest gather beside the town center', ac['n'] >= 40 and ac['open'] == 0 and ac['other'] == 0 and ac['inside'] == min(ac['room'], ac['n']) and not ae, f'{ac}, errors {ae}')
    ws, w0, w1 = await walled()
    rule('a soldier with no way to its foe strikes the enemy wall or gate in the way, and goes back to the foe once a piece falls (D400)', ws and w0['onWall'] > 0 and w1['stand'] < w1['of'] and (w1['onHouse'] > 0 or w1['house'] < 100), f'ring shut: {ws}; at 20 s on a wall {w0["onWall"]}, on the house {w0["onHouse"]}; at 160 s wall pieces standing {w1["stand"]} of {w1["of"]}, on the house {w1["onHouse"]}, house left {w1["house"]}%')
    uq = await unqueued()
    rule('taking the first item out of a queue restarts the clock: Back on a Town Center queue of a villager then an age leaves the age-up its whole time, not a free age', uq[0] == [2, True] and uq[1][:2] == [0, 1] and uq[1][2] >= uq[1][3] - 2, f'queue and age-up taken: {uq[0]}; ages gained, queue left, seconds left, its whole time: {uq[1]}')
    cs, cc = await camp_crew()
    rule('a camp piece raised by soldiers alone rises at their hands, as a villager\'s would: its crew does not grow step on step', cs[1] and cc[0] <= 1 and cc[3:] == [1, 0, 'raise'] and abs(cc[1] - cc[2]) <= cc[2] * 0.02, f'piece {cs[0]} tiles from the other soldiers, one beside it: {cs[1]}; crew, risen in 10 s, one soldier\'s 10 s, soldiers on it, villagers on it, his job: {cc}')
    al, ar = await age_lost()
    rule('a side whose Town Center falls while raising the age, with another standing, can start the age-up again at the other', al == [True, True, True] and ar[0] == 0 and ar[1] >= 1 and ar[2:] == [True, True], f'second Town Center, age-up taken and running: {al}; after the raze: aging, Town Centers left, age-up taken again, running: {ar}')
    ns, nt, nw = await no_phantom()
    rule('a villager with no path to a farm leaves no one counted on it: it shows idle and the next villager sent works it', ns == [False, 0, True] and nt and nw == [True, 1], f'on it, counted, idle after the failed walk: {ns}; the next taken: {nt}; on it and counted two seconds on: {nw}')
    tr, tw, tn = await troops()
    rule('troop boxes (Albert, Nov 26): War opens with nobody picked; a type picks its own, minus trims one and the trim survives adding a type; a lit box tapped again puts its soldiers down, the last one out leaves nobody; New picks every soldier never ordered and a second tap lets them go', tr == [0, 4, 3, 13, 3, 0, 24, 0], f'picked after each tap (War, Cav, minus, Foot, Foot, Cav, New, New): {tr}')
    rule('the troop boxes say how many each would pick, and picked/there on a trimmed type', tw[0] == ['New 24', 'Foot 10', 'Archers 8', 'Cavalry 4', 'Siege 2'] and tw[1][3] == 'Cavalry 3/4', f'as War opens: {tw[0]}; after the trim: {tw[1]}')
    rule('New is the soldiers never given an order: eight archers put on Hold leave it, Hold keeps the pick (Albert, Dec 12, N672, taking back N599), and New then picks the other sixteen', tn == [8, 8, 'New 16', 16, 0], f'archers picked, picked after Hold, the New box, picked by New, archers among them: {tn}')
    W7 = ['Attack', 'Move', 'Hold', 'FormationLine', 'To Death', 'Defend', 'Stop', 'Retreat']  # Form in the gap beside Hold (Albert, Nov 28, N591)
    mr, ma = await missions()
    rule('the War card reads Attack, Move, Hold, Form (showing Line), then the pad To Death, Defend, Stop, Retreat; nothing is lit as it opens, and with nobody picked every box is dim but Attack and Move, which can be armed first (Albert, Nov 26; Nov 27, N585)', mr == W7[:2] + [w + '~' for w in W7[2:]], f'row: {mr}')
    rule('with nobody picked, Retreat does nothing (Albert, Nov 22: it sent the whole army); Move picks nobody, sends nobody and lights (N585)', ma == (0, 0, 0, ['Attack', 'Move*'] + [w + '~' for w in W7[2:]]), f'picked after Retreat, soldiers walking home, picked after Move, the row: {ma}')
    rt, rm, rw, re_ = await retreats()
    ra, rb, rc, rd, re2, rf = rt
    rule('Retreat is a switch (Albert, Nov 26): on, the picked foot walk home, the box lit, Hold off and the pick kept; tapped again they stop where they stand, unlit and not on Hold; on again and left alone they are home and the light is out',
         (ra['hold'], ra['lit']) == (10, False) and (rb['picked'], rb['home'], rb['hold'], rb['lit']) == (10, 10, 0, True) and rc['far'] < rb['far'] - 1 and (rd['picked'], rd['home'], rd['hold'], rd['lit'], rd['jobs']) == (10, 0, 0, False, rw) and rm < 1.5 and re2['home'] == 0
         and (rf['home'], rf['lit'], rf['hold'], rf['jobs']) == (0, False, 0, 'idle') and rf['far'] < rb['far'] - 10 and not re_,
         f'after a move that arrived their state is {rw}; on Hold: {ra}; Retreat on: {rb}; 6 s on: {rc}; tapped again: {rd}; farthest moved in the next 20 s: {rm} tiles; on again, 2 min on: {rf}; errors {re_}')
    gs, ge = await ghost_snap()
    th, te = await thumbs()
    rule('the log records what the thumbs did (N584): a tap on a soldier is an add, a tap on ground with him picked an order, a tap on ground with nobody picked and War open a prime; the buttons tapped, done or refused; a box and a pan that fell short of one', th['map'] == [['n', 'add', 0, 1], ['Ws', 'order', 1, 0], ['Wn', 'prime', 0, 0]] and th['buttons'][-2:] == ['mwho|Archers:1', 'mord|move:1'] and th['box'] == 1 and th['pan'] == 1 and not te, f"map taps {th['map']}; buttons {th['buttons']}; boxes {th['box']}, near-miss pans {th['pan']}; errors {te}")
    rule('the copied log carries the taps, the screen and the tap counts, keeps the whole match (no cap a match can reach), and copies in parts that put back together are the whole log, each headed and closed with its number', th['head'][:3] == [True, 8, 'object'] and th['head'][3] >= 100000 and th['head'][4] >= 100000 and th['head'][5] == 60 and th['parts'] == [3, True, True], f"taps in the copy, screen readings, counts, most orders, news, errors kept: {th['head']}; parts, rejoined whole, marked: {th['parts']}")
    rule('the building ghost, held one tile past the smallest gap a pair may keep and a row off, snaps to that gap: 1 between houses (it stopped at 2), 0 between farms; held in line on a spot that fits it stays under the finger (Albert, Nov 26)', gs['House'] == [1, 1, 1, 2] and gs['Farm'] == [0, 0, 1, 1] and gs['Mill'][0] == 2 and not ge, f'[smallest gap allowed, gap it landed at, rows off, gap when held in line on a spot that fits]: {gs}; errors {ge}')
    gn, gne = await ghost_next()
    rule('after a building the next ghost continues the pattern at the smallest gap the pair may keep (Albert, Nov 27, N586): beside a lone house at 1 tile (it stepped 2), the same step again after one put by hand, and a new row beside the row\'s first house where the row is blocked', gn == [1, [1, 0], [2, 0], [3, 0], [0, 1], [1, 1]] and not gne, f'house gap, then the next spot in steps from the first house after each build: {gn}; {gne}')
    ar, are = await arming()
    rule('Attack and Move arm (Albert, Nov 27, N585): the command first, with nobody picked, lights and picks nobody; the troops picked after it send nobody and it stays lit; the next tap on the map sends them all, the light goes out and the pick ends', ar['command first'] == [[True, 0], [True, True, True], [True, False, 0]] and not are, f"{ar['command first']}; {are}")
    rule('the troops first: Move with no target lights and sends nobody; the next tap on the map sends them all and puts the light out', ar['troops first'] == [[True, True], [True, False, 0]], str(ar['troops first']))
    rule('an armed command tapped again goes out; the other one takes the light; closing War puts it out', ar['cancel'] == [True, False, [False, True], False], str(ar['cancel']))
    rule('with Move lit a tap on an enemy still attacks it, and the light goes out', ar['enemy'] == [True, True, False], str(ar['enemy']))
    hp, ft = await doors()
    rule('Help opens: its six tabs and text on the glass, a Close on its title row, and Close shuts it (N585: it opened blank from v114 to v118)', hp[0][:3] == [True, 'Help', True] and hp[0][3] == 6 and hp[0][4] >= 1 and hp[1] is None, str(hp))
    rule('a second fault pauses the game and leaves the bar and the pause screen on the glass (N585: it set a tab that does not exist and the bar went)', ft == [True, None, True, True], f'paused, tab, bar shown, Resume shown: {ft}')
    ct = await controls()
    rule('picking on the map (N582): a tap on a soldier picks him and opens War, a tap on another adds him and the card shows both (picked/there), a tap on one already picked drops him', ct['pick'] == [1, True, 2, 'Foot 1/10*', 'Archers 1/8*', 1], f"{ct['pick']}")
    rule('with soldiers picked a tap on the map is the order, no button: on ground they march there, on an enemy they are sent at it; the pick ends', ct['move'] == [0, 10] and ct['attack'][0] == 0 and ct['attack'][1] == ct['attack'][2] > 0, f"ground: picked after, marching {ct['move']}; enemy: picked after, sent at him, cavalry {ct['attack']}")
    rule('with nobody picked a tap on an enemy primes it and opens War with no card; soldiers picked, Attack fires at it, the target is dropped and the pick ends', ct['prime'][0] == [True, True, True] and ct['prime'][1:3] == [0, False] and ct['prime'][3] == ct['prime'][4] > 0, f"War open, primed, no card: {ct['prime'][0]}; after Attack: picked, still primed, archers sent at him, archers {ct['prime'][1:]}")
    rule('open ground primes only while War is open, and a second tap on it lets it go; Move with no target sends nobody and keeps the pick (it is armed: the rule below); with War closed a tap on open ground does nothing', ct['ground'] == [True, False, [10, True], False, False], f"primed, after a second tap, [picked, nobody moved] after Move with no target, War closed: primed, War open: {ct['ground']}")
    rule('a tap on your own building is never a troop order: the held foot stay, the pick is let go, War closes and the building\'s card opens', ct['own'] == [0, True, False, True], f"picked, card open, War open, nobody moved: {ct['own']}")
    rule('the box starts after a quarter-second hold and takes soldiers only when it holds any', ct['box'][:4] == [True, True, False, True] and ct['box'][4] == 250 and not ct['errors'], f"picked some, all soldiers, the villager in it, War open, hold ms: {ct['box']}; errors {ct['errors']}")
    sk, sl, se = await seeks()
    rule('soldiers sent at an enemy unit by a tap seek him while he walks away (Albert, Nov 26)', sk == [0, 4] and sl[0] < 3 and sl[1] > 0 and sl[2] > 0 and not se, f'picked after the tap and cavalry sent at him: {sk}; 36 s on, nearest in tiles, on him, his hurt: {sl}; errors {se}')
    cn, cf, cd = await courage('normal'), await courage('focused'), await courage('death')
    rule('courage on the War card: eight foot set upon by sixteen; Normal ones break, Focused hold three times the losses, To death never run', cn > 0 and cf < cn and cd == 0, f'broke after a minute: Normal {cn}, Focused {cf}, To death {cd}')
    hn, hl = await hold_fast()
    rule('Hold is die in place: the held foot neither move from their spot nor break with twenty foes on them', hn > 0 and hl[0] < 1.5 and hl[1] == 0, f'{hn} held; a minute on, the farthest moved {hl[0]} tiles, {hl[1]} broke, {hl[2]} alive')
    mt, ml = await modes()
    rule('the War card lights the whole box of a switch that is on, To Death, Hold and Stop for the picked group (with Hold lit the pad shows Advance and Fall back, so To Death leaves the card, N591); Attack tapped with no target is armed and stays lit until an order goes out (N585)', [mt[0], mt[1], mt[3], mt[4]] == [['Attack'], ['Attack', 'To Death'], ['Attack', 'Hold'], ['Attack', 'To Death', 'Stop']], f'lit after Attack with no target, To Death, Hold, and after Release, Stop: {[mt[0], mt[1], mt[3], mt[4]]}')
    hp = await hold_pause()
    rule('Hold survives a Move, and an Attack out of reach too (v180, N674; before, the attack ended it); paused archers take no target with foes in range, and being hit ends the pause', hp[0] == [True, True, True] and hp[1][0] == [0, True] and hp[1][1][1] is False and hp[1][1][2] > 0, f'held after the order, held on arrival, held after an attack out of reach: {hp[0]}; paused archers with a target and all still paused at 1 s: {hp[1][0]}; at 40 s targets, any paused, foes hurt or dead: {hp[1][1]}')
    rule('Specialty: foot in front, archers behind them, siege at the back, cavalry off the right flank', ml['Archers'][0] < ml['Foot'][0] - 2 and ml['Engines'][0] < ml['Archers'][0] and ml['Riders'][1] > ml['Foot'][1] + 3, f'[forward, right] tiles: {ml}')
    bn, ba = await big_move()
    rule('a big army moved at once arrives: no soldier walks in place short of his spot', ba == [True, 0], f'{bn} soldiers; two minutes on, arrived and still marching: {ba}')
    st, si, sn = await steward()
    rule('the Store\'s Steward (Albert, Nov 23): six tiles, Idle & new sends idle villagers to work, All workers moves workers to match the mix', st is not None and len(st) == 6 and st[0].startswith('Steward') and si == 0 and sn['wood'] > sn['food'], f'tiles {st}; idle after {si}; at work {sn}')
    fb = await falls()
    rule('Fall back: the picked foot walk away from a nearby enemy group, re-form, then go back in at the enemies they left', fb[0][1] > 0 and max(g for g, _, _ in fb) > fb[0][0] + 2 and fb[-1][1] == 0 and fb[-1][2] > 0, f'gap in tiles, falling back, fighting those left, every 2 s: {[(round(g, 1), a, b) for g, a, b in fb]}')
    ne, ns = await net_errors()
    rule('an error is kept once by the line that failed, however often it comes: said in the mail with the match going on, and in the copied log with its count and its line (Albert, Nov 28, N587: the log of his frozen match listed none)', ne == [1, 2, False, True, 1, 2, True, True], f'kinds, count, paused, said in the mail, rows in the log, its count, a line number, its trail: {ne}')
    rule('a failed save says why and is kept as an error: with no storage, and with a part that will not pack (N587: "Storage may be full" was a guess)', ns == [[True, 1, True], [True, 1, True]], f'the reason in the mail, errors kept, the reason in the error; no storage, then a part that will not pack: {ns}')
    st, drawn = await net_step()
    rule('a tick answer that fails every step stops nothing: sim never throws, the answer after it runs every step, villagers gather, and the picture is still drawn (N587: one repeating error held his picture still)', st == [0, True, True, 1, True] and drawn > 0, f'thrown, the next answer ran every step, gathered, kinds of error, counted every step: {st}; drawings in 1.5 s on its own clock: {drawn}')
    no = await net_one()
    rule('one failing soldier, villager, building queue or healer cannot stop the rest: the nine foot beside a soldier whose every blow fails kill their enemy, the other villagers carry in, the Town Center\'s queue still runs, and all four failures are kept (N587)', no[:6] == [0, True, True, True, 4, True], f'thrown, enemy dead, villagers carried in, the queue after the failing one ran, kinds kept, each counted more than once: {no[:6]}; {no[6]}')
    np_, pe = await net_pause()
    rule('time in the pause menu is not a slow frame: after a pause of a second and a half the slowest frame the log keeps is under a second (N587: it logged 1.4 to 1.9 s at every pause)', 0 < np_ < 1000 and not pe, f'{np_} ms; errors {pe[:1]}')
    rr = await ring_rules()
    rule('ring sizes at the feet: 7 on foot, 11 mounted, 15 elephants and engines; the Scout, drawn on foot, and the wild\'s animals keep 7 (Albert, Nov 28, N588: one size before)', rr['feet'] == [7, 11, 15, 15, 7, 7], f"his foot, his rider, his engine, a rival elephant, his scout, a deer: {rr['feet']}")
    rule('the rings one frame draws: the wild\'s grey and dashed and never whole, a rival\'s its side\'s colour and whole, his own blue or yellow and thin on foot and on an engine, a picked rider\'s one picture of a white band outside a blue ring, nothing in the old green (N588)', rr['drawn'] == [True, True, True, True, True, '11', True, True, True, '#ffffff,#2f8cff,#c3c9cc,#ff3b30'], f"wild dashed, wild never whole, rival elephant, his foot, his engine, picked pictures laid (by size), white band, blue ring, no green, the colours picked / his / wild / sent at: {rr['drawn']}")
    rule('War open draws no second ring round his picked soldiers (N588: ten green rings round ten picked foot before)', rr['war'][0] == 0, f"rings the menu drew round ten picked foot with War open: {rr['war'][0]}")
    rule('the ring round a target is broken, four arcs: red round a soldier he is sent at and round a building he is sent at, gold round one tapped and waiting; round a unit it sits outside the unit\'s own ring, round a building it is the building\'s width (N588: one whole ring before)', rr['sent'] == [4, rr['cols'][0], True] and rr['tapped'] == [4, rr['cols'][1], True] and rr['bld'] == [4, rr['cols'][0], True] and not rr['errors'], f"arcs, colour, each arc in its place and size: sent at {rr['sent']}, tapped {rr['tapped']}, a building {rr['bld']}; errors {rr['errors']}")
    sn, sw, sb, se = await siege_bank()
    rule('a new order wipes the jam memory: engines told again while walking, a jam already counted against each, start the new road clean (Albert, Nov 28, N589: his group stood down 6 s after a second order)', sn == 4 and sw == [True, True], f'engines placed, walking when told again, memory clean after: {sn}, {sw}')
    rule('engines climb a bank and arrive: on his map, four engines sent from U31 to T29 over a 27% bank are all there 170 s on, none stood down short, and the bank was climbed at a crawl (N589: all his engines stood down within 4 tiles of every order)', max(sb[0]) <= 4 and sb[1] == 4 and sb[2] and 0 < sb[3] < 0.2 and not se, f'tiles from the place {sb[0]}, standing there {sb[1]}, counted as arrived {sb[2]}, slowest pace {sb[3]} m/s; errors {se}')
    rb, rbe = await rules_bugs()
    rule('wind does not slow a walker (Albert, Nov 25; audit F2): a villager\'s pace in no wind and in 12 m/s each way', len(set(rb['wind'])) == 1, f"paces {rb['wind']}")
    rule('a villager delivers only to a finished drop site, and with no finished Town Center the villager button says so (audit N7, N12)', rb['drop'][0] and rb['drop'][1] and rb['drop'][2] == 'No Town Center', f"finished taken, half built skipped, button: {rb['drop']}")
    rule('with Alliances off no alliance can be asked for and nothing is paid (audit N8)', rb['allies'][0] == '' and rb['allies'][1] and not rb['allies'][2] and not rb['allies'][3], f"on, off, sent, paid: {rb['allies']}")
    rule('Hold pressed on a march says the march is stopped, and standing still says holding (Albert, Nov 28: "Yes"; audit A6)', rb['hold'][0][0] and 'stop the march' in rb['hold'][0][1] and rb['hold'][1][0] and 'holding here' in rb['hold'][1][1], f"{rb['hold']}")
    rule('a held archer leaves the wild alone: four held archers 4 tiles from a deer, 70 s (found Nov 28: they shot it)', rb['deer'][1] == rb['deer'][0], f"deer hp {rb['deer'][0]} then {rb['deer'][1]}")
    rule('native raiders keep their go-home time and go home when it runs out (found Nov 28 in his v120 log: they never did)', rb['raid'][0] > 0 and rb['raid'][1] and rb['raid'][2], f"raiders, time kept, gone home: {rb['raid']}")
    rule('a side falls only with no Town Center, no unit and no finished building that can make one, and its other buildings stay (Albert, Nov 28)', rb['fall'][1:4] == [False, False, True] and rb['fall'][4] > 0, f"soldier left, barracks left, nothing left, buildings standing: {rb['fall'][1:]}")
    rule('the rules-bugs tests met no error', not rbe, '; '.join(rbe))
    tc, tce = await two_cards()
    rule('Train and Learn at once on a building card: the Barracks shows its units, a hairline, then its research, and has no Learn tab (Albert, Nov 28: "Both at once")', 'Learn' not in tc['bar']['tabs'] and any(c[0] == 'research' and c[1] for c in tc['bar']['cells']) and tc['bar']['cells'][0][0] == 'train', f"tabs {tc['bar']['tabs']}, tiles {tc['bar']['cells']}")
    rule('where Train and Learn do not fit in six tiles the last tile opens the research: the Stable in the third age (N591)', tc['stable']['cells'][-1] == ['ctab', True] and 'Learn' in tc['stable']['tabs'], f"tabs {tc['stable']['tabs']}, tiles {tc['stable']['cells']}")
    rule('Form steps Loose, Line, Specialty, Wide; the pad shows To Death and Defend with Hold off, Advance and Fall back with Hold on, and men never moved are told Move first (N591)', len(set(tc['war']['forms'])) == 4 and tc['war']['off'][:2] == ['mmode|heart', 'mord|defend'] and tc['war']['on'][:2] == ['mstep|advance', 'mstep|fall'] and tc['war']['why'] == 'Move first', f"{tc['war']}")
    rule('two Advances take a held group about 10 tiles along its last Move and a Fall back about 5 back, still facing forward and holding (N591: a step is 5 tiles)', 9 <= tc['steps'][0] <= 11 and -6 <= tc['steps'][1] <= -4 and tc['steps'][2] and tc['steps'][3], f"forward {tc['steps'][0]}, back {tc['steps'][1]}, holding {tc['steps'][2]}, facing forward {tc['steps'][3]}")
    rule('the two-cards tests met no error', not tce, '; '.join(tce))
    cw, cwe = await computers_win()
    rule('difficulty is thinking speed only: Easy, Normal and Hard keep only the seconds between turns (2, 1, 0.5) and the safe start, 6 minutes on Easy alone (Albert, Nov 28)', cw['df'] == ['react,safe:2:360', 'react,safe:1:0', 'react,safe:0.5:0'], f"{cw['df']}")
    rule('a side whose army is gone counts as losing to a computer with soldiers, and not the other way round (rule 4: attacked until it falls, refused peace)', cw['lose'] and not cw['back'], f"losing {cw['lose']}, reverse {cw['back']}; armies before {cw['a']}, {cw['b']}")
    rule('the computers-try-to-win test met no error', not cwe, '; '.join(cwe))
    ss, sse = await slow_start()
    R_ = ss[-1]['ramp']; live = [r for r in ss if r['v'][0] < R_['to'] and r['t'] < R_['until']]; at10 = ss[9]
    rule('a wall-building computer\'s walls do not hold back its age: on his map Red is in its third age by minute 15, or in its second with the third bought and its clock running (before v128 it was in its second, with 85 wall pieces, its age waiting on stone); it lays no wall and no tower while its ramp runs (v133, N598: with the ramp it has some 58 villagers there, not 20, and lays its walls after). v165: with fords waded the same match runs another way from its second minute (Red raises its Barracks a minute sooner, has 70 villagers for 57 and 23 soldiers for 19 at minute 15, and has gathered 2% less), and it buys its third age some 20 seconds later than v164 did, which was itself 30 seconds inside the bar; the bar was the age alone', (ss[-1]['age'] >= 3 or (ss[-1]['age'] == 2 and ss[-1]['aging'] > 0)) and live and all(r['walls'] == 0 and r['towers'] == 0 for r in live) and not sse, f"age {ss[-1]['age']} at minute 15, seconds left on its age clock {ss[-1]['aging']}, stone {ss[-1]['stone']}; while the ramp ran (minutes 1 to {len(live)}): walls {[r['walls'] for r in live]}, towers {[r['towers'] for r in live]}; walls at minute 15: {ss[-1]['walls']}; {'; '.join(sse)}")
    rule('the ramp (Albert, Dec 1, N598): on his map every computer has its 50 villagers by minute 10 and soldiers by then (before it they had some 20 villagers at minute 15)', min(at10['v']) >= R_['to'] and min(at10['s']) >= 1, f"villagers by minute {[r['v'] for r in ss]}; soldiers at minute 10 {at10['s']}")
    rr, rre = await ramp_rules(); lv = rr['levy']
    rule('the ramp runs while a computer has fewer than its 50 villagers and the match is under 20 minutes old, and not after either', rr['runs'] == [True, False, True, False, False] and rr['R']['to'] == 50 and rr['R']['until'] == 1200 and not rre, f"{rr['runs']}; {rr['R']}; {'; '.join(rre)}")
    rule('soldiers owed on the ramp: none to villager 15, one for every two villagers to 45, then three for each villager to 50 (Albert, Dec 1: "2:1 ... starting after villager 15", "3:1 after 45")', rr['owed'] == rr['want'] == [0, 0, 1, 15, 30], f"owed at 0, 15, 17, 45, 50 villagers: {rr['owed']}")
    rule('on the ramp a computer trains a soldier when one is owed, even while it saves for an age, and at once when attacked; after the ramp its personality\'s rule stands (not while saving, not under its early count)', lv == {'none': False, 'owedWhileSaving': True, 'met': False, 'attacked': True, 'after': True, 'afterSaving': False, 'afterFew': False}, f"{lv}")
    fr, fre = await food_rules(); m_, f_, e_ = fr['shares']
    rule('farms allowed by age are 6, 12, 16, 18, 20 before research (Albert, Nov 30, N596: "6,12,16,18,20 is what I would do")', fr['caps'] == [6, 12, 16, 18, 20] == fr['book'], f"allowed {fr['caps']}; the book {fr['book']}")
    rule('grazing (N597): a rider and an elephant standing still outside winter eat a foot soldier\'s share; walking, or standing in winter, each eats its own; a foot soldier eats the same throughout', fr['still'] == [f_, f_, f_] and fr['walk'] == [m_, f_, e_] == fr['winter'] and not fre, f"still {fr['still']}, walking {fr['walk']}, in winter {fr['winter']}; shares {fr['shares']}; {'; '.join(fre)}")
    af, afe = await army_fixes()
    rule('To the death sets courage and nothing else (Albert, Dec 2, N599): ten cavalry switched to it three seconds into an 18-tile move still arrive (before v134 the switch stopped them where they stood, 17 tiles short), and it says so and keeps the pick', af['on'][0] == 10 and 'fight to the death' in af['on'][1] and af['on'][2] == 10 and af['on'][3] > 10 and af['far'] < 4 and not afe, f"on for {af['on'][0]}, said '{af['on'][1]}', picked {af['on'][2]}, {af['on'][3]} tiles from the place at the tap and {af['far']} twenty seconds on; errors {afe}")
    rule('To the death with nobody picked sets the soldiers last ordered, lit for them, and a second tap turns it off and says so; with nobody ever ordered the switch is dim (N599)', af['never'] == [True, False] and af['off'][0] == 0 and af['off'][1] == [False, True] and af['off'][2] == 0 and 'is off for 10' in af['off'][3], f"never ordered [dim, lit] {af['never']}; later picked {af['off'][0]}, the tile [dim, lit] {af['off'][1]}, on To the death after the tap {af['off'][2]}, said '{af['off'][3]}'")
    rule('a held soldier strikes what strikes him (N599): ten held cavalry against ten swordsmen who keep coming keep at least six alive after 45 s and bring the swordsmen under 60% of their health (before v134: wiped out twice in three runs, the swordsmen at 90%); Hold keeps the pick (N672, taking back N599)', af['held'][:3] == [10, 10, 10] and af['held'][3] >= 6 and af['held'][4] < 60, f"picked {af['held'][0]}, picked after Hold {af['held'][1]}, on Hold {af['held'][2]}; alive {af['held'][3]}, the swordsmen at {af['held'][4]}%")
    ab = af['broken']
    rule('an attack order leaves broken soldiers running, says how many and keeps the pick when all of them have broken; To the death turns them round at once and the next attack order goes out (N599)', ab[0] > 0 and ab[1] == ab[0] == ab[2] == ab[3] and ab[4] == 0 and f'{ab[0]} have broken' in ab[5] and af['rally'][0] == 0 and af['rally'][1] == 0 and af['rally'][2] > 0 and af['stay'] == 0, f"alive {ab[0]}, broken {ab[1]}, picked {ab[2]}, picked after the order {ab[3]}, with a target {ab[4]}, said '{ab[5]}'; after To the death: broken {af['rally'][0]}, picked after the next order {af['rally'][1]}, with a target {af['rally'][2]}, broken three seconds on {af['stay']}")
    rule('a quarry holds no stock and has nothing to replant, as its own note says; a farm is laid with its full stock (N599)', af['plots'] == [None, None, True, True], f"quarry stock at most, now, says the same as a building with no plot, farm full: {af['plots']}")
    fx, fxe = await fx_tiles()
    rule('a research tile says what it does in a third line that fits the tile: amount first, then what it reaches or the effect\'s word (Albert, Dec 1: "+10% farming or similar")', len(fx['tc']) > 0 and all(ok and not no for _, no, ok in fx['tc']) and any(t.startswith('−') and t.endswith('research') for t, _, _ in fx['tc']) and not fxe, f"the Town Center: {fx['tc']}; errors {fxe}")
    rule('a research that reaches only what he has none of says so in red and names it; with a farm laid the same tiles say what they do (Albert, Dec 2: "I do t know what\'s farm or lot")', sum(no for _, no, _ in fx['bare']) >= 2 and all(t == 'no farm yet' for t, no, _ in fx['bare'] if no) and not any(no for _, no, _ in fx['farm']) and any(t.endswith('% farm') for t, _, _ in fx['farm']) and all(ok for _, _, ok in fx['bare'] + fx['farm']), f"the Mill with no farm: {fx['bare']}; with one: {fx['farm']}")
    ft = await fronts()
    rule('a tap on a foe is that one man: the soldiers sent go for him and the order has no group (Albert, Dec 2, N600: "When you tap a singular person, then it\'s just that person"; until v135 a tap made a group of every foe within ten tiles)', ft['tap'] == [True, 2, 'Swordsman'], f"no group, of the two sent on him, the order's name: {ft['tap']}")
    rule('a box over three of five foes standing together is all five, and not the five standing twelve tiles off (N600: "anything that moves inside that box can become part of that box"); twelve swordsmen sent at it put no more than three on one man while four are left (a man he has just struck, who turns on him, apart: v149), reach all five, touch none of the other five while the group lasts, and the order is over when none of the group is left fighting', ft['box'] == [5, False, 'their group of 5', True, 'engage', 'bld,folk'] and ft['share'][0] <= 3 and ft['share'][1] == 5 and ft['share'][2] == 0 and ft['share'][3] == [False, 0], f"members, any of the others, the order's name, the order holds the group, pursuit, types dropped: {ft['box']}; most on one man, men of it reached, most on the others, [order still on it, of it still fighting]: {ft['share']}")
    rule('the group lives: a soldier who walks in within two tiles of one of its men joins it; one who walks off is dropped once he is past the group\'s link from all of it; when two of five walk off together the three stay; under chase a man who walks off stays in it', ft['join'] is not None and ft['join'][0] == 6 and ft['join'][1] < ft['made'][2] and ft['leave'] is not None and ft['leave'][0] == 5 and ft['leave'][1] > ft['made'][1] and ft['split'][0] is not None and ft['split'][0][0] == 3 and ft['split'][1] == [False, True, True, True] and ft['chase'][1] == [True, True], f"boxed [men, link, join, leave]: {ft['made']}; joined [men then, tiles from the nearest]: {ft['join']}; dropped: {ft['leave']}; split: {ft['split']}; chase [still in it, past its link]: {ft['chase'][1]}")
    rule('types (N600: "you could pick an unpick. You should do the same thing for the enemy"): a group with soldiers in it starts with its people and buildings dropped, one of buildings alone with nothing dropped; a type dropped is not aimed at', ft['types'][0] > 3 and ft['types'][1:] == ['Archers,Archers,Archers', 'bld,folk', 0, 'bld', 'Foot'], f"aimed at with nothing dropped, with Foot dropped, a soldier and a building start with, a building alone starts with, a building's type, a swordsman's: {ft['types']}")
    rule('Stand moves nobody: six archers sent under stand at a group twelve tiles off stay where they are with no target while the order lasts, and all six shoot a man of it who walks into their reach without stepping toward him', ft['stand'][:2] == ['their group of 5', 6] and ft['stand'][2] < 0.1 and ft['stand'][3] == 0 and ft['stand'][4] is True and ft['stand'][5] == 6 and ft['stand'][6] < 1.5, f"order, standing, most any moved in 5 s (tiles), targets, order still on, most shooting the man who walked in, most any moved by the end: {ft['stand']}")
    rule('a group boxed outside its town and then back beside its own Town Center is let go: the order is over and nobody is still on it (the promise of Nov 21; the rule that claimed to check it until v135 checked nothing, all twenty were dead before they were moved)', ft['town'] == [False, True, 6, True, 0] and not ft['errors'], f"boxed in town, order on it, alive when moved, order over 3 s later, of ours still on them: {ft['town']}; errors {ft['errors']}")
    tc = await them_card()
    rule('a box over theirs with nobody picked aims at them and turns the War card to Them (N600): gold outline, Foot 5 lit, Attack dim until soldiers are picked, Clear where Hold is, Pursuit where Formation is, the Them tab lit, and the log\'s box row says aim and 5', tc['aim'][:6] == [True, 5, True, True, 0, ['x', 'aim', 5]] and tc['aim'][6] == {'six': ['Villagers 0', 'Foot 5*', 'Archers 0', 'Cavalry 0', 'Siege 0', 'Buildings 0'], 'tiles': ['Attack~', '', 'Clear', 'PursuitEngage'], 'tabs': ['Home', 'Jobs', 'Build', 'War!', 'Them!', 'Exit']} and tc['aim'][7] >= 5, f"aimed, members, card on Them, War open, picked, log row: {tc['aim'][:6]}; card {tc['aim'][6]}; bubbles the outline laid in a frame, one a member since v138: {tc['aim'][7]}")
    rule('then a box over his own picks them, turns the card to Us and keeps the aim ("if you box a group of their people first, then you have to decide who we\'re sending"); Attack on our card sends them at the group, ends the pick, and the order is logged by the group\'s name', tc['pick'] == [6, True, False, 'Foot 6*', 'Home,Jobs,Build,War!,Them,Exit'] and tc['go'] == [6, 'their group of 5', 0, None, 1, ['at', {'Swordsman': 6}, 'their group of 5']], f"pick: {tc['pick']}; sent: {tc['go']}")
    rule('the Them card on a group soldiers are at: Pursuit steps chase, stand, engage; with its only type dropped the order waits with no target and with the type back they go on; Clear lets the group go, calls them off and turns the card to Us', tc['card'][0] is True and tc['card'][2:] == [['chase', 'stand', 'engage'], 'Foot,bld,folk', 'Foot 5'] and tc['wait'][0] == 6 and tc['wait'][1] == 0 and tc['wait'][3] == 6 and tc['clear'] == [None, False, 0, 'hold', 'Home,Jobs,Build,War!,Them,Exit'], f"card: {tc['card'][2:]}; [orders on it, targets with Foot dropped, walking, targets with Foot back]: {tc['wait']}; clear: {tc['clear']}")
    rule('the box is a tap on many (N600): his soldiers picked and then a box over theirs sends them at once ("that means to go"); one box over both picks his and aims at theirs and nothing moves, the card on the side with more men; a tap on one man with soldiers picked is that man alone; an empty box does nothing and the log says so', tc['first'] == [6, 0, 5, 'pick,go'] and tc['both'] == [6, True, False, 0, ['both', 5]] and tc['one'] == [1, True, None, 0] and tc['none'] == ['none', 0] and not tc['errors'], f"picked then boxed [sent, still picked, group, log]: {tc['first']}; both in one box [picked, aimed, card on Them, sent, log]: {tc['both']}; tap [targets, one of theirs, group, picked]: {tc['one']}; empty: {tc['none']}; errors {tc['errors']}")
    fm = await forming()
    rule('sixty-five archers in a knot told Hold and Wide stand formed within 20 s of game clock (30 s before v135 on the same ground; 2 min 46 s in his four pictures), in six straight ranks, no two on one spot (since v168 their side knows Battalions, which Formations needs and which gives the column they walk in: 22 s without it)', fm['knot'][0] is not None and fm['knot'][0] <= 20 and fm['knot'][1:3] == ['wide', 6] and fm['knot'][3] <= 8 and fm['knot'][4] == 0 and fm['knot'][5] == 65, f"seconds, formation, ranks, men off their rank, men sharing a spot, on Hold: {fm['knot']}")
    rule('a queue is not a jam (v161, N636; Albert, Dec 6: "Armies ignoring orders"): when twelve swordsmen and eighteen archers are moved fourteen tiles as one group, nobody is left standing more than eight tiles from the middle of the thirty once the move has settled (on this map one archer at the back, blocked by his own men still walking, was stood down by the jam rule 12 tiles short)', fm['move'][4] == 0, f"left behind: {fm['move'][4]}")
    rule('a moved group forms up facing the way it was sent with its foot in front, and one Advance moves it on without turning it: it settles within 10 s with at least 24 of 30 within half a tile of their own places, the rest beside places that are blocked (21 s and 5 of 30 before v135: it faced away from his Town Center and the first Advance turned it)', fm['move'][0] is not None and fm['move'][1] > 0.99 and fm['move'][3] is True and fm['step'][0] is not None and fm['step'][0] <= 10 and fm['step'][1] >= 24 and fm['step'][2] <= 3 and not fm['errors'], f"move [seconds, facing along its forward, facing north, foot in front]: {fm['move']}; advance [seconds, in their places of 30, worst tiles]: {fm['step']}; errors {fm['errors']}")
    rw = await rivals_way()
    rule('a wave whose target no route reaches goes for the wall and breaks in (the sitting of his v134 match replayed: a building inside a closed ring of forty wall pieces; the rival\'s odds 0.99, no route, and before v135 it cooled off and tried again for ever)', rw['wall'][0] >= 30 and rw['wall'][1] == 0 and rw['wall'][2] is False and rw['wall'][3] > 0.5 and rw['wall'][4] is True and rw['wall'][5] == 'Wall' and rw['wall'][6] == 0 and rw['wall'][7] is not None and not rw['errors'], f"wall pieces, gaps, a way in, odds, the building is its target, the wave goes at, cooling off, seconds until the building fell: {rw['wall']}; errors {rw['errors']}")
    sg = await signs()
    rule('a second press on To the death within a second is ignored, and one after a second counts (his v134 log: two taps a game-second apart at 49:08 turned it on and off for two riders)', sg['twice'] == [1000, 4, 4, 0], f"the guard (ms), on after one press, after a second at once, after a third a second later: {sg['twice']}")
    rule('rings say what a soldier is doing (N600; drawn, counted on the canvas): three on Hold add three inner rings and two told To the death two filled ones, a broken man a dashed ring and a white flag', sg['rings'] == [5, 2, 1, 1], f"rings added, fills added, dashed rings added, flags added: {sg['rings']}")
    rule('eight picked archers show one line round what they can reach, nowhere nearer than their reach on flat ground and more than a tile farther downhill; one archer shows none (N600: "the archer marks go by group. Doest apply to single soldiers")', sg['reach'][0] == 2 and sg['reach'][1] >= 8 and sg['reach'][2] >= sg['reach'][4] and sg['reach'][3] > sg['reach'][2] + 1 and sg['reach'][5] is None, f"least archers, corners, nearest and farthest (tiles), reach, with one archer: {sg['reach']}")
    rule('"Your X is attacked at Y" goes to the match log and not to the mail (535 of his 537 mail lines); with a struck camp off the screen one arrowhead points up to it, and looking at the camp one points down to his struck Town Center; the red dot still stands', sg['struck'][0] == 2 and sg['struck'][1] == '6' and sg['struck'][2] is True and sg['struck'][3] == 0 and sg['struck'][5] is True and sg['struck'][6] == '2' and not sg['errors'], f"things struck, arrowheads' ways (0 east, 2 south, 6 north), in the log, in the mail, a nearest-foes marker, the red dot, ways from the camp: {sg['struck']}; errors {sg['errors']}")
    lc, lce = await log_card()
    rule('the pause card and the end card carry the log\'s block: the build and the match time, Share, and every part at once (Albert, Nov 29, N592: "it only shows one copy log button")', lc['plain']['cells'] == ['sharelog| dim', 'copylog|0', 'copylog|1', 'copylog|2'] and ' · ' in lc['plain']['lab'] and lc['plain']['tips'] and lc['end']['cells'][0].startswith('sharelog|') and len(lc['end']['cells']) >= 2, f"pause {lc['plain']}; end {lc['end']}")
    rule('Share hands the phone one text file named with the build, its text the whole log; parts copy in any order, read Copied and light, and the game stays paused', lc['share']['n'] == 1 and lc['share']['name'].startswith('First Keep ') and lc['share']['name'].endswith(' min.txt') and lc['share']['type'] == 'text/plain' and lc['share']['whole'] and lc['share']['joined'] and lc['share']['copied'] == [True, True] and lc['share']['paused'] and lc['after']['cells'] == ['sharelog|', 'copylog|0 lit', 'copylog|1', 'copylog|2 lit'], f"{lc['share']}; tiles {lc['after']['cells']}")
    rule('the log records its page, the time limit, saves with their size, research, tips, the units, the sky and who is at war each minute, a computer\'s jobs and walls, and a wave\'s target and its end with why', lc['log']['head'][1] == 'none' and all(lc['log']['head'][2:4]) and lc['log']['head'][4] == 0 and all(lc['log']['head'][5:]) and lc['log']['row'] == [True, 2, 'string'] and lc['log']['rival'] == ['object', 'number'] and (lc['log']['wave'] or [0, 0, 0])[2] == 'white' and isinstance((lc['log']['wave'] or [0, 0, 0])[1], str) and (lc['log']['ended'] or [0, 0, 0])[2] == 'broke' and lc['log']['learnSide'] and lc['log']['bld'] == 'object' and lc['log']['wild'] == 'wild', f"{lc['log']}")
    tp = lc['tips']; fires = {k: [len(x) for x in v] for k, v in tp['out'].items() if k not in ('farms', 'raidsBy', 'eats')}
    rule('each tip fires at its cut-off from the book and is silent one short of it (D466): the cap, idle, food, upkeep, losses, raids, the reason most refused (added up across buttons, a full line left out), the stockpile', fires == {'cap': [1, 0, 0, 0, 0, 1], 'idle': [1, 0, 0], 'food': [1, 0, 1], 'upkeep': [1, 0, 0], 'losses': [1, 0], 'raids': [1, 0], 'refused': [1, 0], 'pile': [1, 0, 0, 0]} and not tp['faults'], f"fired {fires}; faults {tp['faults']}")
    rule('the food tip counts winter minutes and says the least the weather leaves the fields, from the book (v143: it was the fields\' flat winter share); the card shows the first three tips and the log every one', 'winter' not in tp['out']['food'][0][0] and 'winter' in tp['out']['food'][2][0] and f"{tp['pct']}%" in tp['out']['food'][2][0] and tp['all'][0] >= tp['most'] and tp['all'][1] == tp['most'], f"food: {tp['out']['food'][0]} / {tp['out']['food'][2]}; fired and shown: {tp['all']}")
    rule('the retuned tips say what was seen in his first v129 log (N594): the food tip gives the villagers on food and the farms standing of those allowed, and with a research that raises the farm limit it counts the raised limit (N600: it said 20 of his 26); the refused reason is the summed one; there is no age tip (N600: he ages late on purpose)', '2 of your 9 villagers on food' in tp['out']['farms'][0][0] and f"1 of {tp['out']['farms'][1]} farms" in tp['out']['farms'][0][0] and tp['out']['farms'][3] > tp['out']['farms'][1] and f"1 of {tp['out']['farms'][3]} farms" in tp['out']['farms'][2][0] and 'No room' in tp['out']['refused'][0][0] and 'age' not in fires, f"{tp['out']['farms'][0]}; with {tp['out']['farms'][4]}: {tp['out']['farms'][2]}, allowed {tp['out']['farms'][3]}; {tp['out']['refused'][0]}")
    ea = tp['out']['eats']; rb = tp['out']['raidsBy']
    rule('the three tips put right from his 117 and 267-minute logs (N595): the people-cap tip is silent with his cap within reach of the most a side may hold; the raids tip gives all the villagers lost to rivals and the worst rival\'s own count, sickness left out; the food tip names the soldiers that out-eat all his villagers, and is silent on them when they do not', tp['out']['cap'][4] == [] and len(tp['out']['cap'][5]) == 1 and len(rb) == 1 and f"{tp['raidsN']} villagers to rivals, {tp['raidsN'] - 3} of them to {tp['foe']}" in rb[0] and len(ea[0]) == 1 and f"{ea[2]}, 1 of them, eat {ea[3]}% of what your town eats" in ea[0][0] and len(ea[1]) == 1 and 'of them' not in ea[1][0], f"cap at the most: {tp['out']['cap'][4:]}; raids: {rb}; eats: {ea}")
    rule('the log-card tests met no error', not lce, '; '.join(lce))
    v6, v6e = await v136()
    rule('the Jobs bar teaches what it does (v136; Google\'s read of v135): one tap on its plus for a job marks that job learned, where until v136 nothing was marked and the tips for it came back every match', v6['jobs'][0] is not None and v6['jobs'][2] == f"job,job:{v6['jobs'][0]}", f"plus on {v6['jobs'][0]}: learned before {v6['jobs'][1]}, after \"{v6['jobs'][2]}\"")
    rule('a tap on the map that resumes a paused game takes the Paused panel down (v136, Dec 7 audit): the panel is up while paused, and after the tap the game runs and the panel is gone', v6['panel'] == ['pz', False, 'pop'], f"panel {v6['panel'][0]} while paused; after the tap paused {v6['panel'][1]}, panel {v6['panel'][2]}")
    rule('a big fight stays cheap (v136, Dec 7 audit: 71 ms a step at 180 a side): forty swordsmen a side fighting to the death, the game asks who stands near a man under 40 times a man a second (30 with a group\'s strength worked out once a look; 49 when it was worked out again for every enemy weighed, and that count grew with the size of the fight)', v6['scans'][0] >= 60 and v6['scans'][2] >= 20 and v6['scans'][1] < 40, f"{v6['scans'][0]} fighting, {v6['scans'][2]} of his 40 with a target, {v6['scans'][1]} looks a man a second")
    rule('paused, the screen may sleep (v136; Google\'s read of v135): the lock is held while the match runs, and let go once the game has been paused a moment', v6['lock'] == [True, False, 1], f"held while running {v6['lock'][0]}; paused: held {v6['lock'][1]}, let go {v6['lock'][2]} time(s)")
    rule('paused, the camera still glides to where it is sent (v136; Google\'s read of v135): sent over 200 px off while paused, it arrives and stops, the game still paused', v6['cam'][0] > 200 and v6['cam'][1] < 1 and v6['cam'][2:] == [True, True], f"sent {v6['cam'][0]} px off; ended {v6['cam'][1]} px from the spot, arrived {v6['cam'][2]}, still paused {v6['cam'][3]}")
    rule('a pause does not walk the picture back up to full quality (v136; Google\'s read of v135): set one step down and left paused for three times the climb with nothing drawn, it is still one step down', v6['lvl'] == [1, True], f"level {v6['lvl'][0]} after the pause, still paused {v6['lvl'][1]}")
    rule('the v136 tests met no error', not v6e, '; '.join(v6e))
    o7, o7e = await v137_orders(); h, w, lv, fc, bk = o7['hold'], o7['was'], o7['leave'], o7['focus'], o7['back']
    rule('Hold on men fighting in the middle of a Move leaves them able to shoot (v137, Dec 7 audit: 0 of 10 shot, they still read as marching past): ten archers struck on a Move and turned, their strikers gone, put on Hold; six foes stood four tiles off are shot by every archer left but one at most', h[0] >= 6 and h[1] >= 8 and h[2] >= h[1] - 1 and h[3] == h[1], f'{h[0]} were fighting with a place to go back to; held: {h[3]} of {h[1]}; shooting the six: {h[2]}')
    rule('after an attack order nobody walks off to an old Move spot (v137, Dec 7 audit: all ten did): ten swordsmen struck on a Move by three archers, at least three of them turned (the detachment, v182; all of them before), then all sent at one man elsewhere; a minute on he is dead and none of them is at the old spot or bound for it', w[0] >= 3 and w[1] == 0 and w[3] == 0 and w[4] == 0, f'{w[0]} remembered the old spot when sent; the man alive: {w[1]}; of {w[2]} left, at the old spot {w[3]}, bound for it {w[4]}')
    rule('a Move during a fight means leave (Albert, Dec 7; before, the first blow after the order turned all of them back within a quarter second): twenty-five swordsmen a side fighting to the death, his sent 32 tiles back: a second later no group has been made of the foe and nobody has a target, eight seconds later still nobody, and once clear the order is an ordinary march again', lv[1] >= 15 and lv[2] is False and lv[3] == 0 and lv[6] == 0 and lv[4] >= lv[0] - 5 and lv[7] is None, f'{lv[1]} of {lv[0]} fighting when sent; after 1 s a group of the foe: {lv[2]}, with a target {lv[3]}; after 8 s {lv[4]} alive, {lv[6]} with a target, {lv[5]} still within six tiles of the fight; leaving flag after 20 s: {lv[7]}')
    rule('men given a target and then a Move look for new enemies again (v137, Dec 7 audit: they looked at nobody until struck): ten archers sent at a man 22 tiles off who stays in sight, then moved back; none is still aimed at him, and six foes stood four tiles off are shot by every archer left but one at most', fc[0] == 0 and fc[2] and fc[4] >= 6 and fc[5] >= fc[4] - 1, f'still aimed at the old man: {fc[0]} (he is in sight: {fc[2]}, {fc[3]} tiles off); shooting the six: {fc[5]} of {fc[4]}')
    rule('men on an attack order at one building fight back as a group when soldiers strike them, and go back to it (Albert, Dec 7; before, none turned): twelve swordsmen at a rival house, charged by five; at least six turn on them, and when the five are dead or gone every man left but one at most is back on the house', bk[0] >= 10 and bk[1] >= 6 and bk[3] >= 8 and bk[4] >= bk[3] - 1 and bk[5], f'{bk[0]} on the house when charged; most at once on the five: {bk[1]}; after: {bk[2]} of the five left, {bk[3]} of his, {bk[4]} back on the house (standing: {bk[5]})')
    rule('the v137 order tests met no error', not o7e, '; '.join(o7e))
    r7, r7e = await v137_rivals(); cv, cve = await v137_caravans(); cv = cv['caravans']
    rule('a rival soldier who broke once attacks buildings again on his next order (v137, Dec 7 audit: he never did, for the rest of the match): twelve such men sent as a wave at a house of his have it down within 40 s', r7['broke'][0] == 12 and r7['broke'][3] == 0, f"{r7['broke'][0]} set out; the house: {r7['broke'][3]} of {r7['broke'][4]} hp, {r7['broke'][2]} still on a building")
    rule('a rival soldier who broke at home and rallied is free for the next wave (v137, Dec 7 audit: he held his spot for good and was never sent again): of four at their town, two broken and left 90 s, all four are free by the rivals\' own count', r7['rally'][1] == 4, f"jobs {r7['rally'][0]}; free: {r7['rally'][1]} of 4")
    rule('a rival party sent to hold a place gets there though he can see it (v137; Google\'s read of v135: it weighed his foes, which are its own men, and stopped where it stood): of eight, none stops short and at least six are within five tiles of the place 30 s on', r7['choke'][2] == 0 and r7['choke'][3] >= 6, f"stopped short: {r7['choke'][2]}; at the place: {r7['choke'][3]} of {r7['choke'][4]}")
    rule('a soldier turned by a priest brings none of his old orders (v137; Google\'s read of v135): one on Hold, Pause, To the death, sent, waiting to hold, broken and on the wall is turned, and carries none of them on his new side', r7['convert'] == [0, '', None], f"side {r7['convert'][0]}; still carrying: \"{r7['convert'][1]}\", courage {r7['convert'][2]}")
    rule('the rivals\' caravans are given routes (v137; Google\'s read of v135, measured: 52% of their caravan time had no route): over 30 minutes of a Hard match with his side idle (20 until v152), sampled every 10 s, some caravans are seen and under a tenth of them have no route', cv[0] >= 40 and cv[2] is not None and cv[2] < 10, f'{cv[1]} of {cv[0]} sightings with no route ({cv[2]}%)')
    rule('the v137 rival tests met no error', not r7e + cve, '; '.join(r7e + cve))
    w7, w7e = await v137_world(); rn, tr, qy = w7['rain'], w7['tree'], w7['quarry']
    rule('rain and snow that have all but stopped no longer blunt blades (v137, Dec 7 audit: after the first shower every blow was 15% weaker for the rest of the match): wear is none with no rain, none at a hundredth of the rain that counts, some at twice it, none at a hundredth of the snow that counts', rn[0] == 1 and rn[1] == 1 and rn[2] < 1 and rn[3] == 1, f'blow kept with no rain {rn[0]}, a trace of rain {rn[1]}, rain {rn[2]}, a trace of snow {rn[3]}')
    rule('ground cleared of trees can be built on (v137, Dec 7 audit: the tiles stayed forest for ever, "Something is in the way"): the trees round a spot gathered to nothing, none is left, no tile of theirs is forest, and a House may stand there', bool(tr) and tr[0] and tr[2] == 0 and tr[3] == 0 and tr[4] == '', f'{tr[1]} trees gathered, {tr[2]} still there, {tr[3]} tiles still forest; a House there: "{tr[4] or "yes"}"' if tr else 'no tree found')
    rule('a quarry worker who arrives with a full load of stone earns, and hands the load in (v137, Dec 7 audit: 0 stone in 140 s): in a minute the store gains more than his load, and his hands are empty', qy[0] and qy[1] > 8 and qy[2] == 0, f'at the quarry {qy[0]}; stone gained in 60 s: {qy[1]}; still in his hands: {qy[2]}')
    rule('the v137 world tests met no error', not w7e, '; '.join(w7e))
    s7, s7e = await v137_screen(); ed, cs, fl, ol = s7['edge'], s7['cost'], s7['flags'], s7['outline']
    rule('a tile picked on a card is edged green (Albert, Dec 7: "I don\'t like the red rings when research or spawning is happening"; it was the menu\'s red)', ed[0] and ed[1] == ed[2] and ed[1] != ed[3], f'picked: {ed[0]}; its edge {ed[1]}; the menu\'s green {ed[2]}, red {ed[3]}')
    rule('the cost on a tile fades with the store (Albert, Dec 7: "It\'s supposed to fade red to green", as Build 80 did; it stepped red, white, green): with none, half, 98% and all of a ware it reads four different colours, the first the menu\'s red; with all and with three times as much, the same light green', len(set(cs[:4])) == 4 and cs[3] == cs[4] and cs[0] == ed[3].replace('rgb(', '').replace(')', '').replace(' ', ''), 'none, half, 98%, all, three times: ' + ' | '.join(cs[:5]))
    rule('each resource in a price takes its own colour and none is underlined (Albert, Dec 8 07:54: "if I have food that should be green and if there is no wood that should be red.. each cost should be dynamic in its own right. And get rid of the underline"): with plenty of every resource but the last, and none of the last, the last reads the menu\'s red and the others the light green of a price he can pay; nothing in the price is underlined', cs[5] < 2 or (cs[6][-1] == cs[0] and all(x == cs[3] for x in cs[6][:-1]) and cs[7] == 0), f'resources in the price {cs[5]}; colours with none of the last: {cs[6]}; red {cs[0]}, green {cs[3]}; underlined {cs[7]}')
    rule('one flag an order, over its own men (Albert, Dec 7; two armies sent two ways had one flag between them, 75 px from either): two groups sent two ways each have a flag within 5 px of their middle', fl[0] >= 2 and fl[1] <= 5 and fl[2] <= 5, f'{fl[0]} flags; nearest to the archers {fl[1]} px, to the swordsmen {fl[2]} px')
    rule('a tap inside the outline of a waiting group lets it go (Albert, Dec 7: "I would figure it unselects it?"; it aimed at the man under the tap): six rivals boxed with nobody picked are aimed at and wait; a tap in the middle of them leaves nothing aimed at', ol == [True, True, True, 0, False, False, None], f'boxed: aimed {ol[0]}, kept {ol[1]}, War open {ol[2]}, picked {ol[3]}; after the tap: aimed {ol[4]}, kept {ol[5]}, at {ol[6]}')
    rule('the v137 screen tests met no error', not s7e, '; '.join(s7e))
    v8, v8e = await v138_villagers(); o1, gg, mn, el, th = v8['one'], v8['gang'], v8['many'], v8['elephant'], v8['theirs']
    rule('a villager a soldier strikes hand to hand strikes back (Albert, Dec 7: "They should defend themselves no matter what"; before, never): one villager caught by a cataphract has hurt him before he dies', o1[1] >= 3 and o1[2] == 'fight', f'the cataphract lost {o1[1]} health; the villager was last seen in {o1[2]}')
    rule('villagers who would clearly win gang up (Albert, Dec 7: "if they can gang up on an attacker that\'s just smart common sense"; before, eight died to one man untouched): eight at work and one cataphract come for them: at least six are on him at once, he is dead within 25 s and far from the Town Center\'s arrows, at least four villagers live, and 20 s later none is sheltering and none still fighting', gg[0] >= 6 and gg[1] >= 6 and gg[2] is not None and gg[2] <= 25 and gg[3] >= 20 and gg[4] == 0 and gg[5] >= 4 and gg[7] == 0 and 'fight' not in gg[8], f'{gg[0]} at work; most on him at once {gg[1]}; he died after {gg[2]} s, {gg[3]} tiles from the Town Center; {gg[5]} villagers left, {gg[6]} back at work, {gg[7]} sheltering; jobs {gg[8]}')
    rule('villagers do not gang up when they would not clearly win, nor on an elephant: against three cataphracts no villager who is not being struck fights, and none of twelve joins against a war elephant', mn[0] == 0 and el[0] == 0 and mn[1] == 3 and el[1] == 1, f'three cataphracts: {mn[0]} joined, {mn[1]} cataphracts and {mn[2]} of 8 villagers left; elephant: {el[0]} joined, {el[2]} of 12 villagers left')
    rule('the rivals\' villagers do the same (Albert, Dec 7: "Yes same for both"): eight of theirs and one swordsman of his sent at them: at least five turn on him and he is dead', th[0] >= 5 and th[1] == 0, f'most on him at once {th[0]}; he is alive: {th[1]}; {th[2]} of 8 villagers left')
    f8, f8e = await v138_follow(); fw = f8['follow']
    rule('the follow camera (Albert, Dec 7: "Add follow"; wanted since Nov 21, and nothing in the game turned it on): the round control is not there with nobody to follow, is there and unlit with six swordsmen picked, lit after a tap; sent 20 tiles on with the pick ended, the camera is still on the middle of them 14 s later; a second tap lets go', fw[:5] == [False, True, False, True, 6] and fw[5] == 0 and fw[6] <= 20 and fw[7] > 150 and fw[8:] == [True, True, False], f'control with nobody {fw[0]}, with a pick {fw[1]} (lit {fw[2]}), after a tap lit {fw[3]} on {fw[4]} men; after the order: picked {fw[5]}, camera {fw[6]} px from their middle, which is {fw[7]} px from where it was, still lit {fw[8]}; after a second tap: let go {fw[9]}, lit {fw[10]}')
    r8, r8e = await v138_rally(); rc, rw, rx = r8['card'], r8.get('walk'), r8.get('clear')
    rule('rally points (Albert, Dec 7: "We def need rally points"): a training building\'s card has Rally; a tap arms it (it reads Tap ground), a tap on the ground sets the place and the card stays; three spearmen trained there all stand within three tiles of the flag, holding, as one company; Rally tapped twice clears it', rc[0] and rc[1:] == ['Rally', 'Tap ground', True, 'Rally', True, True] and rw[:3] == [3, 3, 3] and set(rw[3].split(',')) == {'hold'} and rw[4] == 1 and rx == ['Tap ground', None, False], f'card {rc}; queued, trained, at the flag, jobs, companies: {rw}; cleared: {rx}')
    rule('the v138 tests met no error', not v8e + f8e + r8e, '; '.join(v8e + f8e + r8e))
    p9, p9e = await v139_priests(); pa, pm, pt, pr, pw = p9['auto'], p9['manual'], p9['two'], p9['rival'], p9['with']
    rule('a priest left to himself converts (v139, N611; before, only who he was sent at): the rival swordsman six tiles off is his within 25 s; the priest then rests, with a ring drawn round him, and leaves a second man who comes near alone', pa[0] is not None and pa[0] <= 25 and pa[1] >= 2 and pa[2:] == [True, True, 2], f'converted after {pa[0]} s; rest ring drawn with {pa[1]} strokes; priest alive {pa[2]}, resting {pa[3]}; the second man still on side {pa[4]}')
    rule('the priest\'s card has one switch, Converts by himself, green while on, and neither Build nor the villagers\' job tiles; tapped off, he leaves the man alone for 25 s and converts him when sent', pm[0] == 'mback,auto!,vgar,exitU' and pm[1] == 0 and pm[2] == '' and pm[3] == 'Converts by himself' and pm[4] == 'mback,auto,vgar,exitU' and pm[5] is True and pm[6] == 2 and pm[8] is not None and pm[8] <= 25, f'card {pm[0]}, {pm[1]} tiles, hint "{pm[2]}", word "{pm[3]}"; after the tap {pm[4]}, off {pm[5]}; 25 s on the man is on side {pm[6]} and the priest {pm[7]}; sent, converted after {pm[8]} s')
    rule('two priests do not go for one man, and the rivals\' priests convert too (the same rules for every side): of two priests one walks out; a rival\'s priest turns his swordsman and the mail says so', pt == [1] and pr[0] is not None and pr[0] <= 25 and bool(pr[1]), f'priests on the one man at once: {pt[0]}; the rival\'s priest took {pr[0]} s; mail: "{pr[1]}"')
    rule('a priest and a medic picked with soldiers go with those soldiers (v139; before they were told nothing and trailed whoever marched nearest): 45 s after five swordsmen picked with them are sent 22 tiles north while five nearer ones march west, both are within five tiles of their own group and far from the other', pw[0] <= 5 and pw[1] <= 5 and pw[2] >= 15 and pw[3] <= 4, f'priest {pw[0]} and medic {pw[1]} tiles from their group, the priest {pw[2]} from the other; the group {pw[3]} from its spot')
    sp, sp9e = await v139_spies()
    rule('a spy lives through what he does (Albert, Dec 7: "My spy gets killed. What\'s the point of a spy then?"; N610): sent at a rival\'s market he takes a fifth of that side\'s gold (1,000 put in its store) for his own side and is alive; he is in plain sight for 15 s and rests 120 s with a ring drawn round him; 20 s on he is hidden again and nearer home', sp[0] is not None and sp[1][0] is True and sp[1][8] >= 150 and sp[1][1] == sp[1][8] and sp[1][2] == sp[1][8] and sp[1][3] is True and 13 <= sp[1][4] <= 15 and 118 <= sp[1][5] <= 120 and sp[1][6] >= 2 and bool(sp[1][7]) and sp[2] == [True, True, True], f'acted after {sp[0]} s; alive {sp[1][0]}, his gold +{sp[1][1]}, theirs -{sp[1][2]}, a fifth of theirs was {sp[1][8]}, shown {sp[1][3]} for {sp[1][4]} s, rest {sp[1][5]} s, ring strokes {sp[1][6]}, mail "{sp[1][7]}"; 20 s on: alive, hidden, nearer home {sp[2]}')
    rule('a spy sent again before his rest is over waits beside the building and acts when it is over', sp[3] == [True, 'sab', True, True] and sp[4] == [True, True], f'40 s on: alive, job, not yet acted, beside it: {sp[3]}; 70 s later: alive, acted again: {sp[4]}')
    rule('the v139 tests met no error', not p9e + sp9e, '; '.join(p9e + sp9e))
    i0, i0e = await v140_ice(); fn, bl, sh, vd = i0['fn'], i0['block'], i0['shore'], i0['verdict']
    rule('the ice\'s numbers (v140, D470): the characteristic length of 10 cm ice is 2.6 m; the bowl is 1, 0.63, 0.258, 0.065, 0 at 0 to 4 lengths and nothing beyond; a file at 3 m intervals on 3 in ice weighs within a tenth of the Corps of Engineers\' 2.25 men (N612); the moving factor is 1 to 0.6 of the critical speed, 1.5 at it, 1 again from 1.5 times it, and 1 for a unit standing; a unit standing a sixth of a day weighs double; a day of thaw leaves 0.7 of the strength', fn['len10'] == 2.64 and fn['bowl'] == [1, 0.63, 0.258, 0.065, 0, 0] and 2.0 <= fn['file'] <= 2.5 and fn['move'] == [1, 1, 1.25, 1.5, 1.25, 1, 1] and fn['still'] == 1 and fn['stand'] == [1, 2] and fn['soft'] == [1, 0.7, 1] and fn['uc'][1] <= fn['uc'][2], f"length {fn['len10']} m; bowl {fn['bowl']}; file {fn['file']}; depth, critical speed, shallow-water speed {fn['uc']}; moving {fn['move']}, standing still {fn['still']}; standing {fn['stand']}; thaw {fn['soft']}")
    rule('the ice feels the army, not the man (Albert, Dec 7 23:27; before, a tile bore whoever stood on it): 25 swordsmen standing a tile apart on ice that bears three of them on one spot crack it within a second, and within four it has broken and men have gone through', bl[1] == 25 and bl[2] > 0 and bl[5] > 0 and bl[6] > 0, f'ice {bl[0]} cm, {bl[1]} on it; after 1 s {bl[2]} tiles cracked, {bl[3]} holes; after 4 s {bl[4]} cracked, {bl[5]} holes, {bl[6]} drowned')
    rule('room at the shore (v140): with three men standing a tile from where he would step on, his swordsman waits in Thin out, in One at a time and when he has given no answer for that order, and does not wait in Normal or Single file, which are his leave to crowd the ice (a file keeps only its own gap); with them eight tiles off, or nobody on the ice, nobody waits; every rival\'s soldier waits and goes the same way, whatever its mode', sh['empty'] == {'normal': False, 'file': False, 'thin': False, 'one': False, 'unasked': False, 'rivals': [False, False, False]} and sh['onIce'] == 3 and sh['near'] == {'normal': False, 'file': False, 'thin': True, 'one': True, 'unasked': True, 'rivals': [True, True, True]} and sh['farOn'] == 3 and sh['far'] == sh['empty'], f"nobody: {sh['empty']}; three near: {sh['near']}; three far: {sh['far']}; natures {sh['natures']}")
    rule('the gamble (Albert, Dec 7 23:24: "the ice based off personality of the player / ai"): on ice at four fifths of what bears a swordsman safely his own does not step on until he has given leave, and then does; a rival steps on only if its nature\'s risk reaches the share that ice asks, so none there, and at nine tenths the raiders (0.2) do and the rival (0.1) does not; nobody steps on ice that would break under him alone', sh['thin'][1] is True and sh['thin'][2] is False and sh['thin'][3] is True and sh['thin'][4] == [r >= sh['need'] for _, r in sh['natures']] and sh['nine'][0] is False and sh['nine'][1] == [r >= sh['nine'][2] for _, r in sh['natures']] and True in sh['nine'][1] and False in sh['nine'][1] and sh['fail'][1] is False, f"ice {sh['thin'][0]} cm counts as ice {sh['thin'][1]}; his: {sh['thin'][2]}, with leave {sh['thin'][3]}; rivals {sh['thin'][4]} for natures {sh['natures']}, the share needed {sh['need']}; at nine tenths: his {sh['nine'][0]}, rivals {sh['nine'][1]}, share needed {sh['nine'][2]}; at half thickness: ice {sh['fail'][0]}, his with leave {sh['fail'][1]}")
    rule('the card\'s verdict by mode (v140): for 25 swordsmen on 8 cm, Normal breaks, single file is risky, Thin out and One at a time are safe and Go around is safe; for one man alone every way is safe', vd[1] == 'unsafe,maybe,safe,safe,safe' and vd[2] == 'safe,safe,safe,safe', f'thinnest {vd[0]} cm; 25 men: {vd[1]}; one man: {vd[2]}')
    g0, g0e = await v140_gamble(); ga, gb, gc, gd = g0
    rule('the gamble is offered, never taken for him (Albert, Dec 7 23:24; Nov 21: his soldiers drowned on ice a mode let them onto): a swordsman tapped onto ice at four fifths of what bears him safely gets the ice card as a gamble with that thickness, every crossing marked risky and Go around safe, and no leave yet; One at a time gives him the leave and closes the card; with it he walks on and is alive fifteen seconds later; his next order takes the leave away; a second man, once the first is off and the wariness a crack leaves on his side is lifted, is offered it too and answered Go around gets none', ga[1] is False and ga[2] is True and abs(ga[3] - ga[0]) < 0.1 and 'gamble' in ga[4] and ga[5] == 'normal,file,thin,one,edge,around+' and ga[6] is None and gb == [1, 'one', True, False, True] and gc[:3] == [True, True, 0] and gd[:5] == [None, None, True, None, False], f'ice {ga[0]} cm, may step on {ga[1]}; card {ga[2]} at {ga[3]} cm, "{ga[4]}", tiles {ga[5]}; after One at a time: leave {gb[0]}, mode {gb[1]}, said {gb[2]}, card open {gb[3]}, may step on {gb[4]}; on the ice {gc[0]}, alive {gc[1]}, drowned {gc[2]}, the tile cracked under him {gc[3]}; after the next order: leave {gd[0]}, said {gd[1]}; the second man (wary of ice after the crack: {gd[5]}): offered {gd[2]}, leave {gd[3]}, card open {gd[4]}')
    rule('the v140 tests met no error', not i0e + g0e, '; '.join(i0e + g0e))
    ec, ece = await v141_economy(); ecd = [k for k in ec['was'] if ec['now'].get(k) != ec['was'][k]]
    rule('the economy is kept per minute under the longer clock (Albert, Nov 10: "the day and season doubled to slow the sky, the economy kept per minute"; v141 doubled the day and made the season and year four times as long): what a person eats, how long a famine is borne, the soil\'s loss and rest, spoilage, a plague\'s length, the dry start, the peace before the hidden age, the horde\'s warning, a venture\'s term, what grows back, and the spring\'s mutton and wool are each what they were in v140, by the minute', not ecd and not ece, '; '.join(f"{k}: {ec['now'][k]}" for k in ec['was']) if not ecd else 'changed: ' + '; '.join(f"{k}: {ec['now'].get(k)} (was {ec['was'][k]})" for k in ecd))
    ck, cke = await v141_clock()
    rule('the clock (Albert, Dec 8 00:27: "too much night and it comes to often. Seasons should be slower"): a day is 480 s, a season three days and a year four seasons; the day\'s first two thirds carry the sun from rising through noon to setting and the last third carries the night (phase 0, a quarter, a half, three quarters at 0, a third, two thirds and five sixths of the day); the sun is up at that noon and down at that midnight; a day is dark for no more than 38% of its seconds in spring, summer and autumn and 55% in winter (41%, 37%, 52% and 63% before)', ck['day'] == 480 and ck['season'] == 3 * ck['day'] and ck['year'] == 4 * ck['season'] and ck['pace'] == 2 and ck['phase'] == [0, 0.25, 0.5, 0.75] and ck['noon'] > 30 and ck['midnight'] < -20 and max(ck['night'][:3]) <= 38 and ck['night'][3] <= 55 and not cke, f"day {ck['day']} s, season {ck['season']} s, year {ck['year']} s, night's pace {ck['pace']}; phases {ck['phase']}; sun at noon {ck['noon']}°, at midnight {ck['midnight']}°; dark share of a day, spring to winter: {ck['night']}%; errors {cke}")
    b2, b2e = await v142_bridge(); bl, bb, bw, bc, by, bd, bx = b2['lay'], b2.get('built'), b2.get('walk'), b2.get('crossed'), b2['bay'], b2['load'], b2['cut']
    rule('a bridge is laid out from a bank over water too deep to wade (Albert, Dec 7 23:33: "Build bridge"): every piece of a line from bank to bank is accepted, the same piece judged alone in mid-water is not, nor is a piece on land; the line is laid for 12 wood a piece and nothing of it can be walked until built; his villagers build it all, outward from the bank, within 200 s', bl is not None and bl[0] >= 3 and bl[1] == bl[0] and bl[2] is False and bl[3] is False and bl[4] == bl[0] and bl[5] == 12 * bl[0] and bl[6] == 0 and bl[7] is False and bb[0] is not None and bb[1] == bl[0], f'{bl and bl[0]} pieces: accepted {bl and bl[1]}, alone {bl and bl[2]}, on land {bl and bl[3]}; laid {bl and bl[4]} for {bl and bl[5]} wood, walkable before building {bl and bl[7]}; built {bb and bb[1]} after {bb and bb[0]} s')
    rule('a finished bridge is ground for every side (Albert, Dec 7 23:41: "without guards - would enemies not be able to use others bridges?"): his swordsman\'s way to the far bank runs over every piece and he walks it; a rival\'s soldier is given the same way', bw is not None and bw[0] is True and bw[1] == bl[0] and bw[2] is True and bw[3] == bl[0] and bw[4] is True and bc == [True, True, True], f'his way: found {bw and bw[0]}, over {bw and bw[1]} pieces; the rival\'s: found {bw and bw[2]}, over {bw and bw[3]}, may step on {bw and bw[4]}; he was on the bridge, reached the far bank, is alive: {bc}')
    rule('what a bay bears is beam bending worked from the book (D471, N616): two oak logs 0.2 m thick over a 5 m bay break under 8 × logs × strength × π d³ / 32 ÷ span, about 14.6 t, and are worked to a fifth of it, 2.9 t; four cataphracts standing on a bay (2.3 t) do nothing to it; seven (4.1 t) make it creak and wear and it still stands; twenty-nine (17 t) bring pieces down at once and those on them are lost', by[0] == 5 and abs(by[1] - by[2]) <= 1 and 14000 < by[2] < 15200 and by[3] == round(by[2] * 0.2) and bd[0] == [0, ''] and bd[1][0] > 0 and bool(bd[1][1]) and bd[1][2] == bl[0] and bd[2][0] > 0 and bool(bd[2][1]) and bd[2][2] > 0, f'bay {by[0]} m; breaking load by hand {by[1]} kg, the game\'s {by[2]} kg, safe {by[3]} kg; a cataphract {by[4]} kg, an elephant {by[5]} kg; four: {bd[0]}; seven: {bd[1]}; twenty-nine: pieces down {bd[2][0]}, "{bd[2][1]}", lost {bd[2][2]}')
    rule('a bridge can be broken under those crossing (Albert, Dec 7 23:41): a piece killed under a man drops him in the water, a man two pieces on keeps his footing, the other pieces stand, the gap cannot be walked, and a man on the bank is no longer sent across it', bx[0] == bx[5] and bx[1] is False and bx[2] is True and bx[3] is False and bx[4] == bx[5] - 1 and bx[6] is False and bx[7] == 0, f'way over the bridge before: {bx[0]} of {bx[5]} pieces; the man on the piece alive {bx[1]}, the man beyond {bx[2]}; the piece stands {bx[3]}, pieces left {bx[4]}; gap walkable {bx[6]}; way over the bridge after: {bx[7]} pieces')
    rule('the v142 tests met no error', not b2e, '; '.join(b2e))
    w3, w3e = await v143_weather(); wf, wr, wb, ws, wc = w3['felt'], w3['rates'], w3['rise'], w3['sheet'], w3['cuts']
    rule('the felt air is the weather services\' wind chill (N618): 0 °F in a 15 mph wind feels like -19 °F (-28.3 °C, to within half a degree); above 10 °C, or in a wind under 4.8 km/h, it is the air itself; the coldest this climate can feel, the lowest season\'s night in the strongest gust, is about -25 °C', abs(wf[0] + 28.3) <= 0.5 and wf[1] == 12 and wf[2] == -5 and -26 <= wf[3] <= -24, f'the service\'s example {wf[0]} °C; 12 °C in a gale {wf[1]}; -5 °C in still air {wf[2]}; the worst {wf[3]} °C')
    rule('the winter\'s severity (Albert, Dec 8 00:27: "scale down to 40% in relation and proportional to the weather"): fair weather costs nothing; frost alone at the coldest night costs outdoor work and the march the same, between 5% and 20%; a hard snowstorm (-8 °C, a 14 m/s wind, deep snow, snow falling) leaves outdoor work about half and the march about two thirds; the worst the climate can make is severity 1 and leaves work exactly his 40%', w3['fair'] == [0, 1, 1] and 0.8 <= w3['frost'][1] <= 0.95 and w3['frost'][1] == w3['frost'][2] and 0.45 <= w3['hard'][1] <= 0.55 and 0.6 <= w3['hard'][2] <= 0.75 and w3['worst'][:2] == [1, 0.4] and w3['worst'][2] > 0.4, f"severity, work, march: fair {w3['fair']}; frost alone {w3['frost']}; hard snowstorm {w3['hard']}; the worst {w3['worst']}")
    rule('every one of those losses has its remedy, and it works (Albert, Dec 8 00:31: "All negatives have a positive solution"): in the worst weather Chimney and fireplace halves the loss of outdoor work (40% becomes 70%), Wool cloaks on top takes the frost\'s part down again and quickens the march, Snow clearing the lying snow\'s, to 82% with all three; a side that learned nothing still works at 40%', wc[0][1] == 0.7 and wc[0][2] == w3['worst'][2] and wc[1][1] > wc[0][1] and wc[1][2] > wc[0][2] and wc[2][1] == 0.82 and wc[2][2] == wc[1][2] and wc[3][:2] == [1, 0.4], f'severity, work, march in the worst weather: with the chimney {wc[0]}, and Wool cloaks {wc[1]}, and Snow clearing {wc[2]}; a rival with none {wc[3]}')
    rule('the share is what gathering, the fields and the march are multiplied by: in the hard snowstorm a tree and a field give the work share of what they give in fair weather, a workshop, indoors, gives all of it, and a walker on the deep snow goes slower than the march share alone (the walking law charges the snow under his feet as well)', wr[0] == w3['hard'][1] == wr[1] and wr[2] == 1 and wr[3] is not None and wr[3] < w3['hard'][2], f"hard weather against fair: a tree {wr[0]}, a field {wr[1]}, a workshop {wr[2]}, a walker's pace {wr[3]} (march share {w3['hard'][2]})")
    rule('a building rises by the same share: two villagers raising a timber building, timed over 4 s in fair air and 4 s in a held frost of -8 °C, add to it in the frost the weather\'s share of what they added before, to within 2%', w3['build'][1] and wb[3] >= 2 and wb[0] > 0 and 0.85 < wb[2] < 0.95 and abs(wb[1] / wb[0] - wb[2]) <= 0.02, f"{w3['build'][0]}: +{wb[0]} in fair air, +{wb[1]} in the frost, {round(wb[1] / wb[0], 3) if wb[0] else None} of it; the weather's share {wb[2]}; builders {wb[3]}")
    rule('the Weather sheet (Albert, Dec 8 00:27: "a time / season / weather / precipitation/ wind vane and weather legend"): the ribbon\'s season and clock cell opens it; in the hard snowstorm it reads the air and how it feels, the snow falling and how hard, the wind\'s way and speed, the snow lying and the ice; the six penalties are there and every one is marked as biting; the cell on the ribbon is red; in fair weather none bites and the cell is plain', ws['tab'] == 'Weather' and len(ws['rows']) == 6 and 'feels' in ws['rows'][0] and 'Snow, heavy' in ws['rows'][1] and '←' in ws['rows'][2] and 'km/h' in ws['rows'][2] and 'Deep' in ws['rows'][3] and 'cm' in ws['rows'][4] and [c[0] for c in ws['cells']] == ['work', 'march', 'exposure', 'mortar', 'footing', 'water'] and all(c[1] for c in ws['cells']) and 'capfull' in ws['ribbon'] and w3['fairSheet'] == [0, 'ln'], f"{ws['tab']}: {' / '.join(ws['rows'])}; penalties {[(c[0], c[2]) for c in ws['cells']]}; ribbon '{ws['ribbon']}'; in fair weather biting {w3['fairSheet'][0]}, ribbon '{w3['fairSheet'][1]}'")
    rule('every penalty shows how to avoid it, overcome it and master it, and what he holds (Albert, Dec 8 00:36: "you should be able to see how to avoid it and perhaps overcome or master it"): the first penalty\'s three answers are shown with a cross against each research he lacks; a tap on Marching shows its own; after he learns the three remedies of outdoor work they are ticked', all(t in ws['text'] for t in ('Avoid', 'Overcome', 'Master')) and ws['text'].count('✗') == 3 and '✓' not in ws['text'] and 'Everything that walks' in w3['march'] and 'Avoid' in w3['march'] and w3['held'].count('✓') == 3 and '✗' not in w3['held'], f"outdoor work: {ws['text']} || Marching: {w3['march']} || with the remedies: {w3['held']}")
    rule('the v143 tests met no error', not w3e, '; '.join(w3e))
    x4, x4e = await v144_exchange(); xr, xw, xs, xv, xc = x4['rest'], x4['world'], x4['sheet'], x4['venture'], x4['coin']
    import math as _m
    rule('the Market haggles (Albert, Dec 7: "stock market like ... Dynamic"): at rest every one of the six wares stands within the day\'s wobble of its normal price and none exactly on it; forty seconds on every one has moved; the going price the caravans are paid by has not moved at all', xr['market'] and len(xr['prices']) == 6 and all(_m.exp(-xr['size']) - 0.001 <= p <= _m.exp(xr['size']) + 0.001 and p != 1 for p in xr['prices']) and all(a != b for a, b in zip(xr['prices'], x4['moved'])) and xr['going'] == [1] * 6 == xw['going'], f"Market prices at rest {xr['prices']}; 40 s on {x4['moved']}; the going price before and after the world's pushes {xr['going']} {xw['going']}")
    rule('a Market price answers to the world (N621): a failed harvest doubles grain and lifts ale by the square root of two, a poor one lifts grain by 43%, a normal one does nothing, and timber, stone, iron and cloth do not answer to it; the worst frost lifts firewood by a half and cloth and grain by three tenths, and fair weather does nothing; a price never passes the cap', xw['failed'] == [2, None, None, None, None, 1.414] and xw['poor'] == [1.429, None, None, None, None, 1.195] and xw['good'] == [None] * 6 and xw['frost'] == [1.3, 1.5, None, None, 1.3, None] and xw['fair'] == [None] * 6 and xw['capped'] <= 2.5, f"food, wood, stone, iron, cloth, beer: failed harvest {xw['failed']}; poor {xw['poor']}; normal {xw['good']}; worst frost {xw['frost']}; fair {xw['fair']}; firewood in the worst frost {xw['capped']}")
    rule('the exchange is opened from the Market (Albert, Dec 7: "the market used to be exciting"): the first tile of the Market\'s card as it opens, and of its Buy row, is Prices, and it opens the sheet; the Sell row keeps its six wares on one page; the board shows the six wares, each with an arrow and its price as a percent; under it the ware picked can be sold by the lot, sold ten lots at once and bought, a venture of each size sent, and the coin debased; the ware\'s last minutes are drawn', x4['card'][0][0] == 'exchange' and x4['card'][1] == ['sell'] * 6 and x4['card'][2] == ['exchange'] + ['buy'] * 4 and xs['tab'] == 'Exchange' and xs['wares'] == ['food', 'wood', 'stone', 'iron', 'cloth', 'beer'] and all(re.search(r'[▲▼•] \d+%$', m) for m in xs['marks']) and xs['verbs'] == ['sell food', 'sellK food', 'buy food', 'venture 100', 'venture 250', 'venture 500', 'debase '] and xs['spark'] and 'Wood stands at' in x4['wood'], f"card as opened, Sell row, Buy row: {x4['card']}; sheet {xs['tab']}: {xs['marks']}; verbs {xs['verbs']}; line drawn {xs['spark']}")
    rule('selling from the sheet is the Market\'s own sale: a lot of wood sold there takes 100 wood, pays the price shown and lowers the price; the bulk sale takes 1,000 and pays what ten lots pay one after another, less than ten times the first; half a minute on the crier calls wood down and says somebody is selling', x4['lot'][0] == 100 and x4['lot'][1] == x4['lot'][2] > 0 and x4['lot'][3] is True and x4['bulk'][0] == 1000 and x4['bulk'][1] == x4['bulk'][2] and 0 < x4['bulk'][1] < 10 * x4['lot'][1] and x4['bulk'][3] >= x4['bulk'][4] and 'Wood' in x4['crier'] and 'down' in x4['crier'] and 'selling' in x4['crier'], f"a lot: -{x4['lot'][0]} wood, +{x4['lot'][1]} gold (shown {x4['lot'][2]}), price fell {x4['lot'][3]}; bulk: -{x4['bulk'][0]} wood, +{x4['bulk'][1]} gold (shown {x4['bulk'][2]}), price now {x4['bulk'][3]}; the crier: \"{x4['crier']}\"")
    rule('ventures and the coin have a way in again (in the engine since Mid with none since the bottom bar was rebuilt): a venture cannot be sent before the Medieval age; in it, Send 100 takes 100 gold and the venture is due in a quarter of the long year, the same 24 minutes as before v141, and the sheet and the mail say so; Debase does nothing without a Mint; with one the first tap only asks (v152: "Sure? Tap again", nothing paid) and the second pays 600 gold once, every sale then pays less and every purchase costs more, and the sheet says the coin is debased', xv[0] == 0 and xv[1] == 1 and xv[2] == 100 and 1430 <= xv[3] <= 1440 and xv[4] is True and '24 minutes' in xv[5] and xc['none'] == [False, 0] and xc['armed'] == [False, 0, True] and xc['mint'] and xc['debased'] and xc['gold'] == 600 and xc['sell'][1] < xc['sell'][0] and xc['buy'][1] > xc['buy'][0] and xc['says'], f"ventures out before the age {xv[0]}, after {xv[1]}, gold spent {xv[2]}, due in {xv[3]} s, sheet says so {xv[4]}, mail \"{xv[5]}\"; debase without a Mint {xc['none']}; with one: debased {xc['debased']}, +{xc['gold']} gold, a lot of stone sells {xc['sell']}, buys {xc['buy']}, sheet says so {xc['says']}")
    rule('the v144 tests met no error', not x4e, '; '.join(x4e))
    l5, l5e = await v145_log()
    rule('the log\'s news folds two things struck in turn (his Dec 8 log: 204 attack lines in 205): forty rounds of an archer and a siege tower struck a second apart make two lines of forty, not eighty lines; the same notice after a quiet minute starts a new line', l5['news'] == [['Your archer is attacked at F26.', 40], ['Your siege tower is attacked at F25.', 40], ['Your archer is attacked at F26.', 1]], f"{l5['news']}")
    rule('the log can say what ate a frame: the loop keeps the last frame\'s rules, drawing and save-packing times, and the log gives the three beside every minute\'s slowest frame', l5['parts'] == ['draw,save,sim', True, True, True, True], f"parts kept, all numbers, in the log, three a minute, a minute for a minute: {l5['parts']}")
    rule('the ribbon warns before the food runs out (Albert, Dec 8: "We don\'t want starvation"): plain in a match\'s first minute, before there is a rate to go by, and while more comes in than is eaten; gold once his people eat more a minute than is brought in, with a full store; red when the store will not last two more minutes', l5['start'] == 'ln' and l5['fed'] == ['ln', True] and l5['short'][0] == 'ln capnear' and l5['short'][1] < 0 and l5['short'][2] > 1000 and l5['empty'] == ['ln capfull'], f"at the start: '{l5['start']}'; more coming in than eaten: {l5['fed']}; nothing coming in, 5,000 in store: {l5['short']}; one unit of food left: {l5['empty']}")
    rule('the v145 tests met no error', not l5e, '; '.join(l5e))
    d6, d6e = await v146_deal(); da = d6['after']
    rule('the computers deal at the Market by his own rules (Albert, Dec 8: "Yes - fair is for everyone"): in two minutes red, with a Market, a glut of wood and stone and no gold, sells lots of them and buys nothing; green, with a Market, no food and gold in hand, buys food and only food; white, with the same glut and no Market, deals not at all; red\'s sales lower the price of wood for everyone; and his exchange names the last to deal in wood', d6['set'] == [True, True, True] and da['red'][0] >= 3 and da['red'][1] == 0 and set(da['red'][2]) <= {'wood', 'stone'} and da['green'][0] >= 1 and da['green'][1] == ['food'] and da['white'] == 0 and da['mine'] == 0 and da['wood'][1] < da['wood'][0] and 'last to deal: sold' in d6['sheet'][1], f"red sold {da['red'][0]} lots ({da['red'][2]}), bought {da['red'][1]}; green bought {da['green'][0]} ({da['green'][1]}); white dealt {da['white']}; wood's price {da['wood'][0]} then {da['wood'][1]}; the crier: \"{d6['sheet'][0]}\"; the line: \"{d6['sheet'][1]}\"")
    rule('the v146 tests met no error', not d6e, '; '.join(d6e))
    w7, w7e = await v147_winter(); wa = w7['air']
    rule('winter is the cold season (Albert, Dec 8 07:36: "Move to mid winter"): over a replayed year the coldest quarter-season is one of winter\'s two middle quarters and the warmest one of summer\'s two middle quarters; winter\'s two middle quarters are below -4 °C on the mean and its first and last within two degrees of freezing; and winter\'s last quarter is colder than spring\'s first (it used to end at spring\'s 10 °C)', wa.index(min(wa)) in (13, 14) and wa.index(max(wa)) in (5, 6) and wa[13] < -4 and wa[14] < -4 and abs(wa[12]) < 2 and abs(wa[15]) < 2 and wa[15] < wa[0], f"mean air by quarter-season, spring to winter: {wa[0:4]} {wa[4:8]} {wa[8:12]} {wa[12:16]}")
    rule('snow builds, and the heights whiten first (Albert, Dec 8 07:36: "it needs to accumulate- not just appear ... the higher elevations should get a coating first"): the highest tenth of the land holds more snow than the lowest tenth; a dusting covers more of the heights than of the low ground and under a third of the land in all, where the first drawn step used to whiten most of it; a fall covers more; deep snow covers all but a little; and the cover is drawn in twenty steps', w7['drift'][1] > w7['drift'][0] * 1.2 and w7['dusting'][1] > w7['dusting'][0] and w7['dusting'][2] < 0.33 and w7['fall'][2] > w7['dusting'][2] + 0.2 and w7['deep'] > 0.95 and w7['steps'] == 20, f"drift on the lowest and highest tenth of the land: {w7['drift']}; covered by a dusting (low, high, all): {w7['dusting']}; by a fall: {w7['fall']}; by deep snow, all: {w7['deep']}; steps {w7['steps']}")
    rule('the v147 tests met no error', not w7e, '; '.join(w7e))
    a9, a9e = await v149_angle(); at, ac, ad = a9['tile'], a9['cover'], a9['dock']
    rule('a tile is drawn a diamond twice as wide as it is high, its two edges rising one in two, one to the left and one to the right (Albert, Dec 8 08:11: "Switch angle"; N625: the view of Age of Empires; on v148 a tile was a lopsided parallelogram, its edges at 10 and 112 degrees)', abs(at[0] - 2 * at[1]) < 1e-3 and abs(at[2] - 0.5) < 1e-3 and abs(at[3] + 0.5) < 1e-3, f'a tile on the screen: {at[0]} wide, {at[1]} high; its edges rise {at[2]} and {at[3]}')
    rule('the tiles reach every corner of the land at the grid\'s turn (v149: at 45 the old site cut 18 tiles off each corner and left his Town Center 25 tiles from the world\'s end): no point of the board is off the tiles, and the site\'s side is at least the board\'s × (cos turn + sin turn)', ac[1] == 0 and ac[2] >= ac[3], f'{ac[1]} of {ac[0]} points of the board off the tiles; the site {ac[2]} against {ac[3]} asked; {ac[4]} tiles a side')
    rule('a villager sent to fish casts by the shore nearest the tap (v169; before, v149: with no Dock standing she laid one beside the fish): she is sent, no Dock is laid, and her cast lies within the book\'s reach of the tap', ad[0] is True and ad[1] is False and ad[2] is not None and ad[2] <= ad[3] + 1, f'sent {ad[0]}, a Dock laid {ad[1]}, her cast {ad[2]} tiles from the tap (looks within {ad[3]})')
    rule('the v149 tests met no error', not a9e, '; '.join(a9e))
    a0, a0e = await v150_art(); af, aj, asea = a0['frame'], a0['join'], a0['sea']
    rule('a building is painted in the grid\'s own frame (v150, E2868): a unit along its front lands on the screen where a tile\'s edge does, and a unit of its depth where the tile\'s other edge does (on v149 its front was 41% too long and ran at a slope of 0.35 against the tiles\' 0.5, so buildings overhung their tiles and wall pieces overlapped)', af[0] == af[1] and af[2] == af[3], f'front {af[0]} against the tile\'s edge {af[1]}; depth {af[2]} against the other edge {af[3]}')
    rule('a wall piece knows its neighbours and is drawn by them (v150, E2869; Albert, Dec 8 08:11: "wall and tower drawings feel flat and not substantial"): of five in a row with two more turning down from the first, the corner has one down-right and one down-left, the middle one has both along the row, the last has the one behind it, and the two down the turn have theirs', aj == ['1100', '1010', '0010', '0101', '0001'], f'corner, middle, end, first down the turn, last down the turn (down-right, down-left, up-left, up-right): {aj}')
    rule('the sea past the square of tiles is as dark as unseen sea on it (v150, E2871; on v149 the square stood out as a dark diamond against blue when zoomed far out)', asea[2] is not None and asea[2] <= 12, f'past the tiles {asea[0]}, unseen deep water on them {asea[1]}; the widest gap in a colour {asea[2]}')
    rule('the v150 tests met no error', not a0e, '; '.join(a0e))
    f2, f2e = await v152_fast(); ff, fl, fo, fs, fv = f2['fingers'], f2['laid'], f2['off'], f2['strike'], f2['save']
    rule('a finger the screen still counts after it has lifted is dropped (v152; Albert, Dec 8 20:52: "the screen registers my finger on the screen when it\'s not so when I scroll it zooms"): with one press whose lift never came, the next finger alone on the map pans and does not zoom, and its tap lands; two real fingers still pinch, and the one that stays down after the other lifts does not tap; the list is empty after the page hides; a finger whose hold on the map was lost is gone at the next press', ff['left'] == 1 and not ff['zoomed'] and ff['panned'] and ff['after'] == 0 and ff['taps'] == 1 and ff['after2'] == 0 and ff['two'] == 2 and ff['pinch'] and ff['one'] == 1 and ff['none'] == 0 and ff['noTap'] and ff['hid'] == 0 and ff['loose'] == 1, f"fingers counted after the stale one is met {ff['left']}; zoomed {ff['zoomed']}, panned {ff['panned']}; left after the lift {ff['after']}; taps landed {ff['taps']}; two fingers {ff['two']}, pinch {ff['pinch']}, then {ff['one']}, then {ff['none']}, no tap {ff['noTap']}; after hiding {ff['hid']}; after a lost hold {ff['loose']}")
    rule('a unit standing on a building\'s ground walks off it (v152; Albert, Dec 8 20:52: "any unit that is in the middle of construction gets trapped when the building is done. They should move out the way when a building foot print is laid"): a six-tile site laid on two idle villagers at its middle closes the ground under both; half a minute on neither is on it, both stand on open ground, the idle one beside the site and the one ordered away where he was sent', fl['n'] >= 6 and fl['laid'] and fl['under'] == [2, 2] and fl['shut'] == [False, False] and fl['went'] is True and fo['on'] == [False, False] and fo['open'] == [True, True] and fo['near'] <= fl['n'] and fo['reached'], f"site {fl['n']} tiles, laid {fl['laid']}; ground under them {fl['under']}, walkable {fl['shut']}; the order was taken {fl['went']}; still on it {fo['on']}; on open ground {fo['open']}; the idle one {fo['near']} tiles from its middle; the other arrived {fo['reached']}")
    rule('a figure shows its strike when its blow lands (v152; Albert, Dec 8 19:55: "more theatrical and dynamic. More aggressive"): in six seconds of a duel the swordsman is drawn in the strike pose some of the time and standing the rest, and in the strike exactly while his own blow is fresh', fs[0] >= 5 and fs[1] >= 20 and fs[0] + fs[1] == 60 and fs[3] == 60, f"of 60 looks: strike {fs[0]}, stand {fs[1]}, blow fresh {fs[2]}, pose and blow agree {fs[3]}")
    rule('the Pause sheet has Save (v152; Albert, Dec 8 20:52: "Yes I use save a lot. If you want to make a save button"): the row reads New, Save, Exit and fits; a tap stores the game once and the word reads Saved', fv['word'] == 'Save' and fv['saves'] == 1 and fv['word2'].startswith('Saved') and fv['row'][0] == 'New' and fv['row'][-1] == 'Exit' and len(fv['row']) == 3 and fv['fits'], f"word {fv['word']}; saves made {fv['saves']}; then {fv['word2']}; row {fv['row']}; fits {fv['fits']}")
    rule('the v152 tests met no error', not f2e, '; '.join(f2e))
    t7, t7e = await v177_taps()
    rule('a tap makes no pictures (v177; Albert, Dec 12, N670; the outside audit\'s finding 13): with each rival owning one of every building on the Build menus, all of them seen by him and none on the screen, six taps on open ground and one on his Town Center make no picture (v176 made one of every such building at the first tap, 148 in a late game, every tap), and the tap on the Town Center still answers the Town Center', t7['staged'] >= 100 and t7['off'] >= 100 and t7['made'] == 0 and t7['tc'] is True, f"rival buildings staged {t7['staged']}, known to him and off the screen {t7['off']}; pictures made by the seven taps {t7['made']}; the Town Center answered {t7['tc']}")
    rule('the v177 tap test met no error', not t7e, '; '.join(t7e))
    tw, twe = await v177_twin()
    rule('Midwives works at the population cap (v177; Albert, Dec 12, N670; the outside audit\'s finding 5; the Nov 27 audit\'s "twin villagers stalling at the cap", recorded then as not reproduced): with his people two under the cap and two villagers in the Town Center\'s line, which fills the cap, both are out after one training time (v176: one; the second clock did not run within one of the cap)', tw['people'] == tw['cap'] and tw['queued'] == [True, True] and tw['out'] == 2, f"cap {tw['cap']}, people and line {tw['people']}, both taken into the line {tw['queued']}; villagers out after one training time: {tw['out']}")
    rule('the v177 Midwives test met no error', not twe, '; '.join(twe))
    dm, dme = await v177_demand()
    rule('a demand that would take nothing is refused (v177; Albert, Dec 12, N670; the outside audit\'s finding 14): of a vassal holding half a unit of wood there is a reason not to demand, the demand does not go through, and his loyalty, the demands counted and the lord\'s wood are as they were (v176: it went through, took nothing, cost 5 of loyalty and counted); with a unit and a half it goes through, takes the one whole unit, costs loyalty and counts', dm['half'] == [True, False, 0, 0, 0] and dm['oneAndHalf'] == [False, True, True, 1, 1], f"[a reason not to, went through, loyalty change, demands counted, wood gained] with half a unit {dm['half']}; with one and a half [.., .., loyalty fell, .., ..] {dm['oneAndHalf']}")
    rule('the v177 demand test met no error', not dme, '; '.join(dme))
    sp, spe = await v177_stall()
    rule('a spy\'s stall takes the first out of a line the way Back does, with nothing paid back, and clears the second clock (v177; Albert, Dec 12, N670; the outside audit\'s finding 6): at a rival\'s Training tent with three villagers in its line and Midwives, the second clock running, his spy acts; the tent is stalled, the line is two, the second clock is cleared, the next villager has its whole time, and nothing came back to the rival\'s stores (v176: the second clock was left running from before)', sp['set'] == ['stall', True, True] and sp['before'] == [3, True] and sp['after'] == [True, True, 2, True, True, False], f"the tent [a spy's act there, Midwives, room]: {sp['set']}; before [line, second clock running]: {sp['before']}; after [he acted, stalled, line, second clock cleared, first clock whole, paid back]: {sp['after']}")
    rule('the v177 stall test met no error', not spe, '; '.join(spe))
    ck, cke = await v177_crack()
    rule('a sinkhole cracks the ground (v177; Albert, Dec 12, N670; the outside audit\'s finding 2): the book\'s list for the crack holds the ten numbers the code takes, and laying the crack under his Town Center darkens the ground\'s memory round it (v176: eight numbers, and the memory unchanged: no crack was ever drawn)', ck['numbers'] == 10 and ck['allNumbers'] is True and ck['after'] > ck['before'] + 1000, f"numbers in the list {ck['numbers']}; the memory's darkness round the place before {ck['before']}, after {ck['after']}")
    rule('the v177 crack test met no error', not cke, '; '.join(cke))
    bo, boe = await v178_boat()
    rule('path finding asks once whether a unit is a boat (v178; Albert, Dec 12, N671; the evening\'s measuring, item 3): while one villager\'s path is searched the traits book is asked for his \'Float\' at most once (v177: once for every tile weighed, 522 times for a path of 23 tiles, and 23% of the rules\' time in a battle of 600); the path is found; and the remembered answer is the book\'s for every kind of unit, for nothing, for a thing of no kind, and for a thing whose kind changes under it', bo['asked'] <= 1 and bo['path'] > 1 and bo['boats'] > 0 and not bo['wrong'] and bo['turn'] == [False, True, False] and bo['none'] == [False, False, False], f"asked {bo['asked']} times for a path of {bo['path']} tiles; kinds {bo['kinds']}, boats among them {bo['boats']}, answered wrongly {bo['wrong']}; land, then the same thing as a boat, then land again {bo['turn']}; nothing, undefined, a bare thing {bo['none']}")
    rule('the v178 boat test met no error', not boe, '; '.join(boe))
    mo, moe = await v178_moon()
    hd, hde = await v178_hold()
    fy, fye = await v179_ferry()
    rule('a ferry comes to meet people sent to board it (v179; Albert, Dec 12 21:31, N673: "If you tap units and tap a boat it goes to the boat and the boat helps a bit within some tiles that make sense"): lying still 9 to 11 tiles off the shore, farther than people board from and within the tiles it will come, it sets off when nine on the shore are sent at it by a tap, and thirty seconds on all nine are aboard and it lies within boarding reach of the shore (v178: it lay where it was and nobody could board)', isinstance(fy['men'], list) and fy['men'][0] and fy['men'][3] < fy['men'][1] <= fy['men'][2] and fy['meet'] == [9, True, 'walk'] and fy['met'][0] == 9 and fy['met'][1] <= fy['men'][3], f"afloat, tiles off the shore, the tiles it comes, the tiles people board from: {fy['men']}; sent at it, under way, its job: {fy['meet']}; thirty seconds on, aboard and tiles off the shore: {fy['met']}")
    rule('a ferry says what it carries by weight (v179, N673: "Do it by weight"; "or atleast the weight of the enemy boat"): its own card gives the weight aboard against what it carries and who is aboard by kind; read as an enemy would, the weight alone; and it reckons itself empty with nobody, as having room with nine aboard, and as nearly full or full once more are sent than fit easily', fy['says'][0].startswith(f"{fy['says'][2]} of {fy['says'][3]} kg") and 'Swordsman' in fy['says'][0] and 'Villager' in fy['says'][0] and fy['says'][1] == f"{fy['says'][2]} of {fy['says'][3]} kg aboard" and fy['fill'][0][:2] == ['none', 'room'] and fy['fill'][0][2] in ('near', 'full') and (fy['fill'][0][2] == 'full') == (fy['fill'][2] < fy['fill'][3]) and fy['fill'][2] < fy['fill'][4] and fy['drawn'] == [True, True], f"its card: '{fy['says'][0]}'; to an enemy: '{fy['says'][1]}'; how full, empty, with nine, with more sent: {fy['fill'][0]}; more aboard {fy['fill'][1]}, room left {fy['fill'][2]} kg, the lightest aboard {fy['fill'][3]} kg, nearly full under {fy['fill'][4]} kg; picked and drawn twice without error {fy['drawn']}")
    rule('a ferry sent at land too far from the water sets its people down on the nearest land (v179, N673: "it\'s difficult to get off"): sent at land 10 to 14 tiles from the nearest water it can float on, farther than people are set down, it stops with nobody aboard and everyone standing on land by it', isinstance(fy['far'], list) and fy['far'][0] > fy['men'][3] and fy['far'][1] >= 9 and fy['far'][2] and fy['down'][0] == 0 and fy['down'][1] >= fy['far'][1] and fy['down'][2] and not fy['down'][3], f"the land's tiles from the water, aboard when sent, sent to set down there: {fy['far']}; when it stopped: aboard {fy['down'][0]}, on land by it {fy['down'][1]}, all on land they can walk {fy['down'][2]}, still under way {fy['down'][3]}")
    rule('the v179 ferry test met no error', not fye, '; '.join(fye))
    il, ile = await v179_isle()
    rule('a villager can build where he can walk (v179; Albert, Dec 12 21:23, N673: "why can\'t my villagers build on an enemy island?"): on the Islands land, a spot his Town Center\'s ground does not reach refuses a building because no villager can walk there; with one of his villagers stood on it, the ground he stands on is reached and the same spot no longer gives that reason (v178: it did, whoever stood there)', not il.get('none') and il['kind'] == 'islands' and 'can walk there' in il['was'] and il['reached'] is False and il['now'][0] is True and 'can walk there' not in (il['now'][1] or ''), f"land {il.get('kind')}; building {il.get('code')}; before: '{il.get('was')}', reached {il.get('reached')}; with a villager {il.get('on')} tiles from it: his ground reached {il.get('now', [None])[0]}, the reason now '{il.get('now', [None, None])[1]}'")
    rule('the v179 island test met no error', not ile, '; '.join(ile))
    hok = lambda o: o['picked'] == 12 and o['pad before'] == [False, True] and (o['1 hold']['hold'], o['1 hold']['moved'], o['1 hold']['picked']) == (12, 0, 12) and o['pad held'] == [True, False] and (o['2 again']['hold'], o['2 again']['picked']) == (12, 12) and o['3 pick kept'] == 12 and (o['3 sent']['job'], o['3 sent']['hold']) == ('march', 12) and (o['3 arrived']['job'], o['3 arrived']['hold'], o['3 arrived']['there']) == ('hold', 12, 12) and o['3 arrived']['moved'] > 5 and o['4 marching']['job'] == 'march' and (o['4 stopped']['job'], o['4 stopped']['hold'], o['4 stopped']['picked']) == ('hold', 12, 12) and o['4 stopped']['moved'] <= 0.5 and o['foe'][0] and (o['5 sent at a foe']['hold'], o['5 sent at a foe']['moved'] > 1) == (12, True) and o['6 release']['hold'] == 0 and o['pad after'] == [False, True]
    for way in ('card', 'bar'):
        o = hd[way]
        rule(f'Hold is a stance that only Release takes off, here by the {way} (v178, N672: one button; v180; Albert, Dec 13, N674: "The hold has to be sticky. Maybe we should make a release button?"; "We can\'t add rows."): twelve idle archers picked, the pad showing Stop; Hold puts all twelve on hold, none moves, the pick is kept, and the pad shows Release where Stop was; Hold again leaves all twelve on hold; a tap on the map sends them marching on hold, and forty seconds on all twelve hold by the place; sent back and two seconds into the march, Hold stops them where they are; sent at a foe thirty tiles off they go to him and are on hold still; Release takes hold off all twelve and the pad shows Stop again (v178: the second Hold took it off; v177: the attack took it off too)', hok(o), '; '.join(f"{k}: {v['job']}, on hold {v['hold']}, moved {v['moved']}, picked {v['picked']}, there {v['there']}" for k, v in o.items() if isinstance(v, dict)) + f"; picked at first {o['picked']}, kept after Hold {o['3 pick kept']}; the pad [Release, Stop] before {o['pad before']}, held {o['pad held']}, after {o['pad after']}; the foe [ordered, tiles off] {o['foe']}")
    rule('the v178 Hold test met no error', not hde, '; '.join(hde))
    near = lambda x, y, by: abs(x - y) <= by
    rule('the moon stands a quarter turn from the sun at its quarters, on the right side (v178; Albert, Dec 12, N671; the evening\'s measuring, item 1): a waxing quarter moon is on the meridian with the sun six hours past noon and a waning one with the sun six hours before it, each 90° less the latitude high, within 3°; nine hours past noon the waxing quarter is still up, near 30°; the full moon at midnight is up (v177: 44° under the ground at both quarters, and 31° under it at nine in the evening)', near(mo['a']['moon'], 90 - mo['lat'], 3) and near(mo['b']['moon'], 90 - mo['lat'], 3) and near(mo['c']['moon'], 30, 4) and mo['d']['moon'] > 0, f"latitude {mo['lat']}; waxing quarter, sun six hours past noon: moon {mo['a']['moon']}° (phase {mo['a']['phase']}); waning quarter, sun six hours before noon: {mo['b']['moon']}° (phase {mo['b']['phase']}); waxing quarter, nine hours past noon: {mo['c']['moon']}°; full moon at midnight: {mo['d']['moon']}°")
    rule('the moon\'s shadow falls from where the moon stands (v178, N671): at nine in the evening under a waxing quarter the moon casts a shadow, and it points as the sun\'s does three hours past noon, within 5° (v177: no moon\'s shadow then, the moon being reckoned under the ground)', mo['shadow']['moonCasts'] > 0 and mo['shadow']['apart'] <= 5 and mo['c']['sun'] < 0, f"the moon\'s shadow\'s strength {mo['shadow']['moonCasts']}; apart from the sun\'s at three {mo['shadow']['apart']}°; the sun then {mo['c']['sun']}°")
    rule('the v178 moon test met no error', not moe, '; '.join(moe))
    of = await v177_offline()
    rule('the offline copy keeps only good answers, and a server\'s error is answered with it (v177; Albert, Dec 12, N670; the outside audit\'s finding 9, one point of its four; v186, Dec 13, N676: "Do best practice"): a page served with the game\'s own sw.js is kept when it is opened with a signal; when the server answers with an error page the phone shows the kept copy (v177 to v185: the error page); with no signal after that it shows the kept copy (v176: the error page had been kept over the good copy, and that is what the phone showed)', of['seen'] == ['GOOD COPY', 'GOOD COPY', 'GOOD COPY'] and of['kept'] == 200, f"shown with a signal, at the server's error, with no signal: {of['seen']}; the kept copy's status {of['kept']}")
    w6, w6e = await v176_snow()
    rule('snow gathers on the trees by the source\'s rule (v176; Albert, Dec 8, N668: trees whiten by a real snow formula; Hedstrom and Pomeroy 1998, N665): a wood can hold about 18 mm of water in hard frost, less in milder air; in light calm snow at 6 degrees of frost the load follows the rule\'s closed form to the last digit for five hundred seconds, each fall filling a share of the room left; and the trees pass through their three looks one at a time, none skipped', 17 <= w6['book'][0] <= 19 and w6['book'][2] < w6['book'][1] < w6['book'][0] and w6['fill'][0] is True and w6['fill'][1][0] < w6['fill'][1][1] < w6['fill'][1][2] < 1 and [x[1] for x in w6['fill'][2]] == [1, 2, 3] and w6['fill'][3] == 3, f"the most a wood holds in hard frost, at 6 of frost, at freezing (mm of water), the game's seconds an hour, the sky's heaviest snow (mm an hour): {w6['book']}; follows the closed form, the load's share after 20, 100 and 500 seconds, the looks' steps [second, look, share]: {w6['fill']}")
    rule('the trees shed it by wind and by warmth, by real seconds (Roesch 2001, N666): a hundred seconds of wind at 10 m/s leaves the share the rule gives, wind under 5 m/s takes nothing; a hundred seconds of air at 2 degrees leaves the share the rule gives, air at 3 degrees of frost takes nothing', w6['wind'][0] == w6['wind'][1] and 0.2 < w6['wind'][0] < 0.5 and w6['wind'][2] is True and w6['warm'][0] == w6['warm'][1] and 0.5 < w6['warm'][0] < 0.8 and w6['warm'][2] is True, f"wind [left, by the rule, 4 m/s takes nothing]: {w6['wind']}; warmth [left, by the rule, 3 of frost takes nothing]: {w6['warm']}")
    rule('a look holds near its step, so the woods are not painted over and over: two hundredths under the second step the trees keep the look they had, whichever it was, and four under they step down', w6['hold'] == [2, 1, 1, 2], str(w6['hold']))
    rule('each look is whiter than the last on a spruce, a pine, a cypress and a bare oak, and with no load none of them carries any snow (v193: in the game\'s own drawing, which stands in for his pictures until they are read; his have a dusting and a full snow, v193\'s test)', all(r[0] == 0 < r[1] < r[2] < r[3] for r in w6['drawn'][1]), f"white pixels at looks 0 to 3 for {w6['drawn'][0]}: {w6['drawn'][1]}")
    rule('the trees and the ground are two things now: with snow lying and nothing on the trees the trees are dark, and with bare ground and loaded trees they are white (before v176 the trees went white and dark with the ground, all at once); the fallen leaves under an oak are hidden by snow on the ground and not by snow on the tree (v193: these three are read from the game\'s own drawing; his pictures carry no fallen leaves); a save keeps the load and the look; and the weather itself runs the rule while snow falls', w6['split'] == [[True, False], [False, True], [True, True, True]] and w6['save'] == [6.5, 2] and w6['play'][0] is True and w6['play'][2] is True, f"[ground snowy, trees snowy] twice, then an oak's picture [more of it drawn on bare ground than on snowy, the same with a loaded tree, and the very same leaves hidden either way]: {w6['split']}; saved [load, look]: {w6['save']}; two seconds of snowfall in play [load grew, load, snow still falling]: {w6['play']}")
    rule('the v176 tests met no error', not w6e, '; '.join(w6e))
    c6, c6e = await v175_lords()
    rule('the computers take vassals, by the rule his Yield tile asks (v175; Albert, Nov 27: vassals need "the computers using it"; Dec 8, N664): the Raiders, at war with the Red Raiders, with ten soldiers by their Town Center and their army gone, make them their vassal at the next thought, and he is told; with ten by his own Town Center and his army gone the same rule would let the Raiders make him yield, and they do not ask him (what he sees and does as a vassal is not designed: his to rule)', c6['before'] == ['', '', True, True] and c6['took'][0] == 1 and c6['took'][1] == 'ally' and c6['took'][2] == 'Red Raiders became a vassal of Raiders.' and c6['took'][3] is True and c6['took'][4] == '' and c6['took'][5] == 20, f"what stops the Raiders asking the Red Raiders and asking him (nothing), neither a vassal yet: {c6['before']}; four seconds on [the Red Raiders\' lord, the stance, the news, he has no lord, what would stop the Raiders asking him, the vassal\'s loyalty]: {c6['took']}")
    rule('a computer lord levies and sends home: at war and under the army it aims for, the Raiders call up half of the Red Raiders\' six spearmen at home; at peace with everyone they send them back', c6['levy'] == [3, 3, 3, True] and c6['home'] == [0, 6, False, 1], f"levied, the vassal\'s men now the lord\'s, left with the vassal, the lord under its aim: {c6['levy']}; at peace [levied, back with the vassal, the lord at war with anyone, the vassal\'s lord]: {c6['home']}")
    rule('a computer lord demands the ware it is short of only while the vassal stays loyal enough that unrest does not grow: with the vassal\'s loyalty at 60 and its own stores empty it demands twice (5, then 10 of loyalty) and no third time', c6['demand'][0][0] >= 1 and c6['demand'][0][2] in ('food', 'wood', 'gold', 'stone', 'iron') and c6['demand'][1] == 2 and 43 <= c6['demand'][2] <= 46 and c6['demand'][3] == 37.5 and c6['demand'][4] == 3, f"three seconds on [demands, loyalty, the ware the lord is short of]: {c6['demand'][0]}; nine more [demands, loyalty, the loyalty under which unrest grows, levy still held]: {c6['demand'][1:]}")
    rule('a computer does not make an ally its vassal: the Rivals, allied to the Raiders, who have more than twice their army, have no lord after the Raiders\' rule has run twice, though the rule his Overlord tile asks would allow it (tried, it cost the computers their first sea crossing on the Islands; his to switch on); the Raiders, a lord, have no lord, and keep the vassal they took in war', c6['overlord'] == ['ally', '', True, True, 1], f"the Raiders to the Rivals, what the economy would say to the offer (nothing), the Rivals have no lord, the Raiders have no lord, the Red Raiders' lord: {c6['overlord']}")
    rule('the v175 vassal tests met no error', not c6e, '; '.join(c6e))
    c5, c5e = await v175_home()
    rule('the computers use the Defend ring (v175; Albert, Dec 8, N664: "the computers use everything"): one of his swordsmen strikes a rival\'s lumber camp fifty tiles from its Town Center, and within twelve seconds the rival has posted guards on the camp: its own soldiers, no more than its guard share of three in ten, and enough to outweigh the raider by the book\'s edge', c5['laid'][0] is True and c5['laid'][1] >= 40 and c5['laid'][2] == 10 and c5['laid'][3] == 0 and 1 <= c5['posted'][0] <= 3 and c5['posted'][1] is True and c5['posted'][2] is True and c5['posted'][3] > 1.25 and c5['posted'][4] is True, f"camp laid, tiles from the Town Center, soldiers, guards before: {c5['laid']}; guards, camp struck, post kept in mind, their weight against his, all its own: {c5['posted']}")
    rule('the guards meet the raider, a save keeps the post, and a minute after the last blow they are freed and go home', c5['save'][0] is True and c5['save'][1] == c5['posted'][0] and c5['save'][2] == 1 and c5['met'][0] >= 1 and c5['met'][1] == 0 and c5['met'][2] == c5['posted'][0] and c5['met'][3] < 8 and 58 <= c5['freed'][0][0] <= c5['freed'][0][1] <= 63 and c5['freed'][1] == 0 and c5['freed'][2] is True and c5['freed'][3] == c5['freed'][4] and c5['home'] == [True, 0], f"save [post and raid kept, guards, raider]: {c5['save']}; most guards on him at once, raiders left, guards still posted, farthest guard from the camp in tiles: {c5['met']}; seconds after the last blow they were last seen posted and first seen freed: {c5['freed'][0]}; then [posted, post forgotten, going or gone home, alive]: {c5['freed'][1:]}; a minute on [all within 20 tiles of home, still posted]: {c5['home']}")
    rule('a wave is not a raid: eight of his swordsmen on the same camp are more than its guard share can outweigh, and no soldier is posted', c5['wave'] == [True, 0, True], str(c5['wave']))
    rule('the computers use the mass garrison (v175): one swordsman of his standing in reach of a rival\'s Town Center sends nobody in; twelve cataphracts there outweigh its six archers and two swordsmen, and the six archers go into its Watchtower, the nearer to the foe and filled first, and its Town Center, each adding to the tower\'s shot, while the swordsmen stay out; a minute after the foe is gone every one is out again', c5['few'][0] is True and c5['few'][1] == 5 and c5['few'][3] == 0 and c5['few'][4] is True and c5['manned'][0] == 6 and c5['manned'][1] is True and c5['manned'][2] == 5 and c5['manned'][3] == 1 and c5['manned'][4] == 5 and c5['manned'][5] == 0 and c5['manned'][6] > 1 and c5['out'][0] == 6 and c5['out'][1:] == [0, 6, 0, True], f"tower laid, its room, the Town Center\'s room, soldiers inside, foe noticed: {c5['few']}; inside, all archers, in the tower, in the Town Center, added to the tower\'s shot, swordsmen inside, his weight against theirs: {c5['manned']}; inside half a minute after, then [inside, archers alive, hidden, forgotten]: {c5['out']}")
    rule('the v175 tests met no error', not c5e, '; '.join(c5e))
    v4, v4e = await v174_vassal()
    rule('vassals return (v174; Albert, Dec 8, N663: "Vassals and tributes must return"): on the Relations tab of his Town Center\'s card a rival at war shows Yield where one at peace shows Gift; Yield is refused, saying what is missing, until he stands his soldiers by their Town Center with their army beaten; then the rival kneels, is his vassal and his ally, and he is told', v4['open'] == [True, 'war', ['yield', 'war', 'terms', 'ally']] and v4['peace'] == ['peace', ['gift', 'war', 'terms', 'ally']] and v4['refused'][1].startswith('Stand at least 8 soldiers') and v4['refused'][2][0] is True and v4['yield'] == ['', True, 0, 'Red Raiders kneel: your vassal now.', 'ally'], f"at war: {v4['open']}; at peace: {v4['peace']}; refused: {v4['refused'][1:]}; with ten swordsmen there and their army gone [why not, tapped, their lord, said, stance]: {v4['yield']}")
    rule('a vassal has its own four tiles, Demand, Tribute, Levy and Cut ties; its name tile reads its loyalty and the Tribute tile its unrest', v4['vassal'] == [['demand', 'tribute', 'levy', 'free'], 'loyal 20%', 'Tributeunrest 20%'], str(v4['vassal']))
    rule('tribute returns: Demand names the ware the vassal holds most of and takes a hundred of it for five of loyalty; Tribute, with his soldiers at their town, doubles what they pay for three minutes and cannot be forced again meanwhile', v4['demand'][0] == 'Demand100 Wood' and v4['demand'][3] == 100 and v4['demand'][4] == 400 and v4['demand'][2] - v4['demand'][5] == 5 and v4['demand'][6].startswith('Red Raiders hand over 100 wood') and v4['tribute'] == ['', True, 'Red Raiders pay double for 3 minutes.', True], f"demand [the tile, his wood before, their loyalty before, wood gained, their wood after, loyalty after, said]: {v4['demand']}; tribute [why not, forced, said, refused again]: {v4['tribute']}")
    rule('Levy calls up half of the vassal\'s soldiers at home, the same tile then sends them home, and Cut ties asks twice and is war', v4['levy'] == ['Levy3', 3, 3, 'Send home', 6, '3 soldiers of Red Raiders march to you.', '3 soldiers go home to Red Raiders.'] and v4['free'][0] == ['Sure? Tap again', 0] and v4['free'][1] == [None, 'war', ['yield', 'war', 'terms', 'ally']] and not v4e, f"levy [the tile, room, marched to him, the tile after, theirs again after, said, said]: {v4['levy']}; cut ties [first tap: the tile, their lord; second tap: their lord, stance, tiles]: {v4['free']}; errors {v4e}")
    s3, s3e = await v173_sound()
    rule('the eight sounds written and never played each have their event (v173; Albert, Nov 23, N662: everything has a sound, and each must make sense): a stampede starting and a sinkhole are the rumble, the herd trampling is hooves, the circus the jingle, wolves at a flock the roar, zeal the rising call, tribute the bell; an arquebusier is heard as he fires and a bombard as it fires, their shot lands with a blow and not an arrow\'s whistle, and an archer is heard only where his arrow lands, as before', s3['table'] == ['rumble', 'hooves', 'rumble', 'jingle', 'roar', 'zeal', 'tribute', 'shot', 'boom', '', 'hit', 'thud', 'arrow', 'arrow', 'alarm'], str(s3['table']))
    rule('no sound in the book is left unplayed: every recipe is on an event, a missile, a find, a unit\'s voice or the air (eight were not before v173)', s3['unplayed'][0] >= 40 and s3['unplayed'][1] == [], f"recipes, unplayed: {s3['unplayed']}")
    rule('the world says when its happenings start and the herd says when it tramples: a stampede forced raises its start once and tramples again and again; a sinkhole (parked since v186 and let come on this page) and the circus each raise theirs once', s3['stampede'] == [1, True, 'stampede'] and s3['events'] == [1, 1, 1], f"stampede [starts, tramples more than three, running]: {s3['stampede']}; starts of sinkhole, circus, stampede: {s3['events']}")
    rule('gunfire, zeal and tribute are raised in play: an arquebusier and a bombard sent at rivals each raise a shot loosed and a ranged blow that names them (an archer\'s loosing is raised too and has no sound, by the first rule); zeal raised at a Temple with a priest by his swordsmen raises one; a side made his vassal raises one', s3['guns'][:3] == [True, True, True] and s3['zeal'][:2] == [True, 1] and s3['tribute'] == [1, 0] and not s3e, f"loosed by the arquebusier, by the bombard, ranged blows naming them, arrows loosed by the archer beside them: {s3['guns']}; zeal [raised, events, said]: {s3['zeal']}; tribute [events, the vassal's lord]: {s3['tribute']}; errors {s3e}")
    i2, i2e = await v172_ice()
    rule('the ice worked (v172; Albert, Dec 8, N661: ice remedies "tactile and visible"; flooding, plank mats and sounding): three villagers picked and a lake frozen to 8 cm tapped: a place to work is made at the shore on their line to the tap, all three go to it, he is told, and the pick ends (before v172 the tap said the water was frozen over)', i2['sent'][0] == 8 and i2['sent'][1] is True and i2['sent'][2] >= 3 and i2['sent'][3] >= i2['sent'][2] * 3 and i2['sent'][4] == 3 and i2['sent'][5].startswith('They sound the ice') and i2['sent'][6] == 0, f"ice cm, a work place, tiles on the line, tiles in the strip, villagers on it, said, picked after: {i2['sent']}")
    rule('sounding: within fourteen seconds every tile of the line has been bored and keeps a reading of the ice there, some of them drawn; then the flooding starts, only on the strip', i2['bored'][0] == i2['sent'][2] and i2['bored'][1] == i2['sent'][2] and 1 <= i2['bored'][2] <= i2['bored'][1] and i2['bored'][3] is True and i2['bored'][4] is True and i2['bored'][5] == 0 and i2['bored'][6] is True, f"holes bored, readings kept, readings drawn, each 7 to 10 cm, a lift is wet, flood ice yet, wet only on the strip: {i2['bored']}")
    rule('flooding: three quarters of a minute on, every iced tile of the strip has one lift on it and no more, and a wet lift is not ice yet (the tile is no thicker and no tile counts as flooded); after frost enough to freeze a lift each is 5 cm of ice on top of the lake\'s own, the ice there bears a cataphract, which the lake\'s own ice under it would not, and the reading at the shore is the new thickness', i2['poured'][0] == i2['poured'][1] and i2['poured'][2] is True and i2['poured'][4] is True and i2['poured'][5] == 0 and i2['frozen'] == [5, False, i2['poured'][0], False, True, True], f"wet tiles, iced tiles of the strip, the watched tile wet, its ice cm, bears a man, flooded tiles, a cataphract's and a villager's kg: {i2['poured']}; after the frost [flood cm, still wet, flooded tiles, the lake's own ice bears a cataphract, with the flood ice it does, the shore reading is the thickness]: {i2['frozen']}")
    rule('once the first lift has frozen a second goes on; a save keeps flood ice, wet lifts and readings, and a thaw takes them all and the work place with the ice', i2['again'][0] is True and i2['again'][2] == 0 and i2['save'][0] == i2['save'][1] and i2['save'][0][0] > 0 and i2['thaw'] == [0, 0, 0, 0, False], f"wet again, flooded tiles, wet tiles with no frozen lift under them: {i2['again']}; before and after loading [flooded, wet, readings]: {i2['save']}; after the thaw [flooded, wet, readings, work places, ice]: {i2['thaw']}")
    rule('thin ice is worked from the bank outward, as far as it bears a man: with 3 cm in the middle of the lake the boring stops at the first hole whose ice does not bear him, the flooding is laid only as far as that, and after the frost that tile carries flood ice, bears him, and the boring goes on to the end of the line', i2['thin'][0][0] == 3 and 1 <= i2['thin'][1][0] < i2['thin'][0][2] and i2['thin'][1][1] == i2['thin'][1][0] and i2['thin'][1][2] is False and i2['thin'][1][3] is True and i2['thin'][1][4] is True and i2['thin'][2][0] == i2['thin'][0][2] and i2['thin'][2][1] is True and i2['thin'][2][3] >= 5 and not i2e, f"sent [cm in the middle, a work place, tiles on the line] {i2['thin'][0]}; twelve seconds on [holes, readings, the last hole's ice bears a man, wet only as far as the holes, wet]: {i2['thin'][1]}; after the frost [holes, that tile bears a man, its reading, its flood ice cm]: {i2['thin'][2]}; errors {i2e}")
    r1, r1e = await v171_ring()
    rule('the Defend ring (v171; Albert, N656: "tap Defend, then the unit or building; the defended one shows it is defended"): with eight swordsmen picked and nothing of his under attack, Defend lights, keeps the pick and says what to tap; a tap on the ground leaves it lit; a tap on his Tower posts all eight as its guards, says so, puts the light out and ends the pick', r1['arm'] == [True, 8, 'defend', 'Tap one of yours to guard it.'] and r1['ground'] == ['defend', 8, 0] and r1['post'] == [None, 0, 8, '8 guard the Tower.'], f"lit, picked, armed, said: {r1['arm']}; after a tap on the ground: {r1['ground']}; after the Tower: {r1['post']}")
    rule('the guards walk to what they guard and stand by it, and it shows them: a ring round it and their number under it', r1['there'][0] <= 3 and r1['there'][1] == 0 and r1['drawn'][0] == 1 and r1['drawn'][1] <= 2 and r1['drawn'][2] is True, f"farthest guard {r1['there'][0]} tiles from the Tower, still walking {r1['there'][1]}; the number 8 drawn [times, px off its middle, under it]: {r1['drawn']}")
    rule('guards meet whoever comes at what they guard and go back to it: four rival swordsmen sent at the Tower are met by at least six of the eight within four seconds, all four are dead half a minute on, and the eight are its guards still, within three tiles of it', r1['met'][0] >= 6 and r1['met'][1] == 0 and r1['met'][3] == 8 and r1['met'][4] <= 3, f"on them at 4 s, rivals left, the Tower's loss, guards, farthest: {r1['met']}")
    rule('a save keeps the guards, and any order releases a guard: of eight, a Move frees three, Hold two more, and one sent into the Town Center goes in and is no guard; when the Tower falls the rest are free', r1['save'] == 8 and r1['released'] == [5, 3, [2, True]] and r1['gone'] == [True, 0], f"guards after loading {r1['save']}; left after a Move, Hold, going inside: {r1['released']}; the Tower down, guards of anything: {r1['gone']}")
    rule('a unit can be guarded and its guards keep up with it: three swordsmen posted on an archer who is then moved eighteen tiles are his guards still and within the escort\'s keeping distance of him when he gets there', r1['follow'][0] == 3 and r1['follow'][1] == '3 guard the Archer.' and r1['follow'][2] >= 12 and r1['follow'][3] <= r1['follow'][5] + 1 and r1['follow'][4] == 3 and not r1e, f"posted, said, tiles he went, farthest guard, guards, the keeping distance: {r1['follow']}; errors {r1e}")
    c7, c7e = await v170_control()
    rule('a type\'s box on the War card steps through its kinds (v170; Albert, Dec 8, N656: "leave the trebs but move the seige towers"): with three siege towers and two trebuchets, taps on Siege pick all five, the towers alone, the trebuchets alone, none, all again, and the box names the kind and counts it; a type of one kind goes all, none, as before', c7['steps'] == [[3, 2, 0, 'Siege 5'], [3, 0, 0, 'Siege tower 3'], [0, 2, 0, 'Trebuchet 2'], [0, 0, 0, 'Siege 5'], [3, 2, 0, 'Siege 5']] and c7['one kind'] == [4, 0], f"picked [towers, trebuchets, swordsmen], the box: {c7['steps']}; four swordsmen, one kind: {c7['one kind']}")
    rule('with one kind picked alone, minus and plus take and add men of that kind only, and plus is dim when he has no more of it', c7['minus plus'] == [[0, 2, 0, 'Trebuchet 2'], [0, 1, 0, 'Trebuchet 1/2'], [0, 2, 0, 'Trebuchet 2'], [True, False], ['mtyp|UM16|-1', 'mtyp|UM16|1']], str(c7['minus plus']))
    rule('an order goes to the kind picked and to nobody else of its type: the towers and the swordsmen are moved, the trebuchets are left', c7['order'] == [[3, 0, 4, 'Siege tower 3'], 3, 0, 4], f"picked, then under the order [towers, trebuchets, swordsmen]: {c7['order']}")
    rule('no label on the War card\'s thin row runs out of its box, a kind\'s long name included (it is drawn narrower to fit; before v170 the row had no fitting)', len(c7['fits']) == 5 and all(f[1] for f in c7['fits']) and any(f[0].startswith('Horse archer') for f in c7['fits']) and any(f[0].startswith('Siege tower') for f in c7['fits']), str(c7['fits']))
    rule('mass garrison (v170; Albert, Dec 8, N656: "all go in up to its room, the rest to the next nearest"): sixteen swordsmen picked and his damaged Town Center tapped, eight go in, five go on to the nearer Tower and three to the next, nobody is left, he is told, the pick ends, and forty seconds on all sixteen are inside', c7['rooms'] == [[8, 0], [5, 0], [5, 0], [0, 0]] and c7['sent'] == [16, 8, 5, 3, 0, '8 went on to the next nearest with room.', '', 0] and c7['in'] == [8, 5, 3], f"room and in it [Town Center, tower, tower, house]: {c7['rooms']}; sent: {c7['sent']}; inside 40 s on: {c7['in']}")
    rule('when no building of his has room the men left over walk to the tapped one and he is told how many; a building that holds nobody opens its card as before; men inside come out on an order', c7['full'] == [5, 4, '4 found no room inside.'] and c7['no room'] == [16, 0, True, 0] and c7['out again'][0] >= 18 and c7['out again'][1] == 0 and not c7e, f"six more: second tower holds {c7['full'][0]}, left outside {c7['full'][1]}, said \"{c7['full'][2]}\"; a house tapped [picked before, after, its card open, sent in]: {c7['no room']}; picked for the Move and still inside after it: {c7['out again']}; errors {c7e}")
    h9, h9e = await v169_fish(); hm, hs, hc, hn = h9['math'], h9['shore'], h9['curve'], h9['nets']
    rule('fishing stands on the sources (v169; Albert, Dec 10, N651: "real world math for fishing vs farming production rates by a single person / vessel"; D484): a farm hand\'s food energy a day, a boat man\'s and a shore fisher\'s share of it come out of the book\'s sources as written up, and the two numbers the game fishes by are those shares, a shore fisher\'s catch a second (D88) and how many shore fishers a boat man is worth (D481 net)', hm['farm'] == 28578 and hm['boat'] == 0.445 and hm['shore'] == 0.1323 and hm['fish'] == hm['want'] and hm['net'] == hm['wantNet'], f"a farm hand {hm['farm']} kcal a day; a boat man {hm['boat']} of him, a shore fisher {hm['shore']}; fish a second {hm['fish']} (worked out {hm['want']}); net {hm['net']} (worked out {hm['wantNet']})")
    rule('the Dock is no fish farm (v169; N651: "Having more then 1 dock doesn\'t make sense especially if it\'s a single worker"): it has no worker\'s place and no fish of its own, and it takes food in; no fish are laid with the land', hm['dock'] == [False, None, 'food'] and hm['laid'] == 0, f"the Dock (a field, yields, takes in) {hm['dock']}; fish laid at the start {hm['laid']}")
    rule('a tap on open water sends villagers to fish from the shore (v169; E2925; N651: "villagers can fish anywhere and the whole water has fish"): four picked and the sea tapped, all four are sent to casts within the book\'s reach of the tap, no more than two to a cast, and no Dock is laid', h9['tap'][0] == 4 and h9['tap'][1] >= 2 and h9['tap'][2] is True and h9['tap'][3] == 0 and h9['tap'][4] == 2, f"sent {h9['tap'][0]} of 4, to {h9['tap'][1]} casts (a cast holds {h9['tap'][4]}), within reach {h9['tap'][2]}, Docks laid {h9['tap'][3]}")
    rule('a shore fisher lands what the book says, standing on land (v169; E2923): a minute after the tap all four are fishing with their feet on ground they can walk, and each gains the book\'s catch a second times the water\'s share (and the town\'s hunger), nothing more', hs['fishing'] == 4 and hs['dry'] is True and all(abs(x - hs['rate'] * hs['share'] * hs['hunger']) < 0.002 for x in hs['each']) and hs['card'] is True, f"fishing {hs['fishing']}, on walkable ground {hs['dry']}; each a second {hs['each']} against {hs['rate']} x the water's {hs['share']}; the cast's card says the water's share {hs['card']}")
    rule('fish carried home count as food and the water is not used up (v169; N651: "fishing shouldn\'t run out"): in an ordinary match two villagers sent to the nearest water have landed fish seven minutes on, are still on their cast, and it is still there', h9['landed'][0] is True and h9['landed'][1] == 2 and h9['landed'][2] >= 1, f"landed {h9['landed'][3]} food; still fishing {h9['landed'][1]} of 2; casts {h9['landed'][2]}")
    rule('the more that fish one water, the less each lands (v169; E2924; Katnik\'s Schaefer fit, N649): the share falls in a straight line with the fishers for each tile of the water, is a half at the effort of the greatest lasting yield, and stops at the share measured on heavily fished flats, by line and by cast net; on the open sea, counted with its water beyond the boats\' limit (v187, E2980), four fishers lose next to nothing', abs(hc['one'] - (1 - 1 / (hm['e0'] * 1000))) < 1e-4 and abs(hc['half'] - 0.5) < 1e-4 and abs(hc['over'] - hm['floor'][0]) < 1e-4 and abs(hc['overNet'] - hm['floor'][1]) < 1e-4 and hs['share'] == hs['want'] and hs['share'] > 0.99, f"one fisher on 1,000 tiles {hc['one']}; at the effort of the greatest lasting yield {hc['half']}; far too many, by line {hc['over']}, by net {hc['overNet']}; four on the sea of {hs['area']} tiles {hs['share']}; a boat counts as {hc['boat']} shore fishers")
    rule('Nets lift a fished-down water (v169; N649: a cast net lands 0.44 kg a man-hour against a line\'s 0.10 on heavily fished flats): six villagers on a pond are at the line\'s floor; once Nets is known they are at the net\'s, and a side without Nets is still at the line\'s', hn[1] == 6 and abs(hn[2] - hm['floor'][0]) < 1e-3 and abs(hn[3] - hm['floor'][1]) < 1e-3 and abs(hn[4] - hm['floor'][0]) < 1e-3, f"a pond of {hn[0]} tiles, {hn[1]} fishing: the share {hn[2]}; with Nets {hn[3]}; for a side without {hn[4]}")
    rule('a cast nobody works goes (v169; E2922; D218 idle)', h9['idle'][0] is True and h9['idle'][1] is False, f"there 3 s after the last hand left {h9['idle'][0]}, there 25 s after {h9['idle'][1]} (stays {h9['idle'][2]} s)")
    rule('fish leap where someone fishes (v169; N651: "Fish can be drawn out of the water that\'s fun"): over sixteen redraws a fifth of a second apart at a cast being worked, a leaping fish is drawn in some and not in all', h9['leap'] is not None and 0 < h9['leap'][0] < h9['leap'][1], f"drawn in {h9['leap'] and h9['leap'][0]} of {h9['leap'] and h9['leap'][1]} redraws; the water's share there {h9['leap'] and h9['leap'][2]}")
    rule('with nothing else to eat, a villager looking for food goes to the shore (v169; E2923): every bush and beast gone, the search for food gives a cast', h9['last'][0] == 0 and h9['last'][1] is True, f"other food finds left {h9['last'][0]}; given a cast {h9['last'][1]}, {h9['last'][2]} tiles off")
    rule('the v169 tests met no error', not h9e, '; '.join(h9e))
    r8, r8e = await v168_research(); rf0, rf1, rfx = r8['fx']
    DEADOK = [k for k in r8['nofx'] if not any(("'" + k + "'") in (ROOT / f).read_text(encoding='utf-8') for f in ('index.html', 'menu.js', 'econ.js', 'combat.js', 'ai.js')) and ('"tech": "' + k + '"') not in (ROOT / 'books' / 'measure.js').read_text(encoding='utf-8')]
    rule('every research has its sentence (v168; Albert, Dec 8, N645: a sentence for each research, "Looks pretty good"; J65): each research a tile can show has one sentence in the words book and each sentence a research; no number is typed in a sentence; every number asked for is there to be written', r8['n'][0] == r8['n'][1] and not r8['none'] and not r8['stray'] and not r8['digit'] and not r8['open'], f"researches {r8['n'][0]}, sentences {r8['n'][1]}; without one {r8['none']}; with no research {r8['stray']}; a number typed {r8['digit']}; a number missing {r8['open']}; e.g. {r8['said']}")
    rule('a sentence takes its numbers from the research book (v168; E2920): a share is said as a percent, an add as it stands, a counted thing with its word, one tile and two tiles', r8['said'][0] == 'Wood comes in 10% faster.' and r8['said'][1] == 'Research takes 32% less time.' and '40% tougher' in r8['said'][2] and 'reach 2 tiles farther' in r8['said'][2] and 'hold 2 more' in r8['said'][2] and r8['said'][3] == 'Every line holds 1 order more.' and r8['said'][4] == 'Engines reach 1 tile farther.' and r8['said'][5] == 'Zeal lasts 15 seconds longer.' and r8['said'][6] == 'Sickness and plague spread 12% slower.', f"{r8['said']}")
    rule('a research bought says what it does (v168; E2920): the note is its name and its sentence', r8['buy'][0] is True and r8['buy'][1] == r8['buy'][2], f"bought {r8['buy'][0]}; the note: {r8['buy'][1]!r}")
    rule('a research tile that refuses says why, then what the research would do (v168; E2920): Calendar without Writing is not bought, and the note is the reason, its name and its sentence', r8['no'][0] is False and r8['no'][3] is False and (r8['no'][1] or '').endswith('. ' + r8['no'][2]) and len(r8['no'][1]) > len(r8['no'][2]) + 6, f"the note: {r8['no'][1]!r}")
    rule('Help says the sentence on a research step\'s page (v168)', r8['help'][0] is True, f"on the {r8['help'][1]} page: {r8['help'][0]}")
    rule('no research does nothing (v168; Albert, Dec 8, N645: the dead ones assigned to new things or to why they exist): every research either moves a number or is asked for by its name in the code or the books', not DEADOK, f"with no effect {r8['nofx']}; of them asked for by nothing {DEADOK}")
    rule('Sails speed the boats (v168; N645: boat speed): after it each of the three boats is faster by the research\'s own share and fish come in as before the change', all(abs(b / a - (1 + rfx[0][1]['p'])) < 1e-9 for a, b in zip(rf0['boats'], rf1['boats'])) and abs(rf1['fish'] / rf0['fish'] - (1 + rfx[0][0]['p'])) < 1e-9 and rfx[0][1]['k'] == 'Float', f"boats {rf0['boats']} to {[round(x, 3) for x in rf1['boats']]}; fish a second {rf0['fish']} to {round(rf1['fish'], 3)}")
    rule('Pioneer corps builds bridges faster and stronger (v168; N645: bridges)', abs(rf1['build'] / rf0['build'] - (1 - rfx[1][0]['c'])) < 1e-9 and abs(rf1['hp'] / rf0['hp'] - (1 + rfx[1][1]['p'])) < 1e-9, f"a bridge's seconds {rf0['build']} to {round(rf1['build'], 2)}; its health {rf0['hp']} to {rf1['hp']}")
    rule('Plumbing gives houses room, as it gave apartments (v168; N645: why it existed) and Remounts speed the riders (v168)', rf1['room'] - rf0['room'] == rfx[2][0]['a'] and abs(rf1['rider'] / rf0['rider'] - (1 + rfx[3][0]['p'])) < 1e-9, f"a house holds {rf0['room']} to {rf1['room']}; a rider's pace {rf0['rider']} to {round(rf1['rider'], 3)}")
    rule('Battalions puts an army on the march in column (v168; E2921): a soldier marching in line is in column only once Battalions is known, Formations unknown', r8['col'][:3] == [False, False, False] and r8['col'][3] is True and r8['col'][4] is False, f"in column before {r8['col'][0]}, after Battalions {r8['col'][3]} (Formations known {r8['col'][4]}); the column walks × {r8['col'][5]}; it says: {r8['col'][6]}")
    rule('the v168 tests met no error', not r8e, '; '.join(r8e))
    f7, f7e = await v167_ferry(); fc, fa, fu, fx, fp, fs, fw, fi = f7['card'], f7['aboard'], f7['full'], f7['cross'], f7['picked'], f7['sunk'], f7['wave'], f7['isles']
    rule('the Dock trains the ferry (v167; Albert, Dec 8: a transport): its card has a third train tile, the ferry\'s, with three lines that fit', [t[0] for t in fc] == ['UB1', 'UB2', 'UB3'] and len(fc[2][1]) == 3 and fc[2][2] is True, f"tiles (unit, lines, fits) {fc}")
    rule('people board a ferry by a tap on it (v167; E2917): six swordsmen, two villagers and a rider picked and the ferry tapped: all nine are sent to it, 15 seconds on all nine are aboard, hidden and where the ferry is, and the weight aboard is their own weights added up', f7['men'] is not None and f7['men'][0] is True and f7['tap'][0] == 9 and fa[0] == 9 and abs(fa[1] - fa[2]) < 1 and fa[3] is True and fa[4] is True, f"the ferry afloat {f7['men'] and f7['men'][0]}, {f7['men'] and f7['men'][3]} tiles from the land they stand on; sent by the tap {f7['tap'][0]}; aboard {fa[0]}, {fa[1]} kg against their {fa[2]} kg; hidden {fa[3]}, with the boat {fa[4]}")
    rule('a ferry carries two tons and no more (v167; N644: Skuldelev 6, cargo about 2 tons): of three more riders sent aboard only those whose weight still fits go, and the others stay ashore', fu[1] <= fu[2] and 0 < fu[0] < 3 and fu[1] + 586 > fu[2], f"riders taken {fu[0]} of 3; aboard {fu[1]} kg of {fu[2]}; the rest {fu[3]}")
    rule('a ferry sent at dry land sets everyone down there (v167): ordered at a shore 40 to 70 tiles off it leaves with all aboard; when it stops nobody is aboard, everyone stands on dry ground he can walk, can walk to the spot named, and the ferry lies afloat within its plank\'s reach of it', fx[0][1] > 0 and fx[0][3] is True and fx[0][4] is True and fx[1][0] == 0 and fx[1][1] == fx[0][1] and fx[1][2] is True and fx[1][3] == fx[1][1] and fx[1][4] <= 8 and fx[1][5] is True, f"at the order (tiles off, aboard, job, on its way, landing kept) {fx[0]}; when it stopped (aboard, ashore near the spot, on dry walkable ground, with a way to the spot, the ferry's tiles from the spot, afloat) {fx[1]}")
    rule('a picked ferry\'s card has Unload and says what is aboard, by weight and by kind (v167; by weight since v179, N673)', fp[0] == 3 and fp[1][0] == 3 and fp[1][1] is True and fp[1][2] is True and fp[1][3] == 0 and fp[1][4] is True, f"sent aboard {fp[0]}; (aboard, Unload, Dismiss, job tiles, the count on the card) {fp[1]}")
    rule('a ferry that sinks drowns all aboard (v167)', fs[0] == 3 and fs[1] == 0 and fs[3] == 0, f"aboard when sunk {fs[0]}; alive after {fs[1]}, still marked inside {fs[2]}; on the board two seconds on {fs[3]}")
    rule('a computer\'s wave crosses by sea (v167; E2918): its own sea-wave step, given two ferries and twelve swordsmen at its Dock, takes them: it picks a landing within the book\'s reach of the other side\'s Town Center, boards them on as many ferries as their weight needs, sails, sets them down, and they are sent as a wave that comes within twelve tiles of that Town Center', fw[0][0] is True and fw[0][1] == 'board' and fw[0][2] == 1 and fw[0][3] == 12 and fw[0][4] <= fw[0][5] and any(x[0] == 'sail' and x[1] == 12 for x in fw[1]) and fw[1][-1][0] == 'wave' and fw[1][-1][2] <= 12 and fw[1][-1][4] >= 10, f"its Dock at {fw[2]}; the step (took it, stage, ferries, men, landing's tiles from the Town Center, the book's reach, a way by land, tiles off) {fw[0]}; every 20 s (stage, aboard, nearest man's tiles from the Town Center, its health, men in the wave) {fw[1]}")
    rule('the Islands land (v167; Albert, Dec 8: Islands "once a boat carries people"; D483): the homes stand on the same tiles as on Coast, each on a land of its own with room on it, the middle of the map is sea a ferry floats on, joined to the sea round the land, and every home has that sea within 60 tiles; Islands is the fifth word and the fifth choice on the Map pad', fi['kind'] == 'islands' and fi['seats'] == fi['coast'][0] and len(fi['lands']) >= 2 and len(set(fi['lands'])) == len(fi['lands']) and 0 not in fi['lands'] and min(fi['size']) > 5000 and fi['mid'] == [True, True] and max(fi['shore']) <= 60 and fi['words'][0][-1] == 'Islands' and fi['words'][1][-1] == 'islands', f"homes {fi['seats']}; their lands {fi['lands']}, of {fi['size']} tiles; the sea {fi['sea']} tiles; the middle is deep and of that sea {fi['mid']}; each home's tiles to it {fi['shore']}")
    rule('the v167 tests met no error', not f7e, '; '.join(f7e))
    q8, q8e = await v187_sea(); qs, qc = q8['sea'], q8['cam']
    rule('boats keep to the sea round the board (v187; Albert, Dec 15, N677: "they can even disappear beyond the edge ... give them a hard limit boundary"; D489 sail; E2973): no tile farther past the board\'s edge than the book says floats a boat and the farthest that does lies within a tile of it; tens of thousands of tiles of deep water beyond float none (all of them did in v186, out to 1,673); the sea off the middle of all four sides is still one water', q8['dock'] is not None and qs[0] <= qs[3] and qs[0] > qs[3] - 10 and qs[1] > 50000 and qs[2] is True, f"the farthest tile that floats a boat lies {qs[0]} past the board\'s edge, the limit {qs[3]}; deep water beyond that floats none: {qs[1]} tiles; one water {qs[2]}; errors {q8e}")
    rule('a boat sent at water beyond the limit goes to the sailed water nearest the tap (v187; E2973 inSea): a war boat a hundred past the board\'s edge, sent at a tile four hundred past it that floats no boat, has a way; ninety seconds on it lies afloat and still within a tile and a half of the limit, short of the tile by the rest', q8['sent'][0] is True and q8['sent'][3] is False and q8['sent'][4] is True and q8['lies'][1] is False and q8['lies'][2] is True and qs[3] - 15 <= q8['lies'][0] <= qs[3] and abs(q8['lies'][3] - (q8['sent'][2] - q8['lies'][0]) / 10) <= 2, f"sent (afloat, past the edge, the tile past the edge, the tile floats a boat, has a way) {q8['sent']}; ninety seconds on (past the edge, still moving, afloat, tiles short of the tile) {q8['lies']}")
    rule('the camera reaches all the sea a boat may sail (v187; Albert, Dec 15, N677: "You also can\'t scroll there. So make it scrollable"; D489 show; E2974): at the closest zoom, pushed as far as it goes, the boat lying at the limit and the farthest a boat may lie off each of the four sides are on the screen with a ferry\'s whole ring, clear of the bar at the top (in v186 that boat was 1,617 px off the screen and its ring 1,809 px short)', all(r >= 0 for r in qc['room']) and qs[4] > qs[3], f"zoom {qc['z']}, a ferry\'s ring {qc['ring']} px; screen left beyond the ring at the boat, west, east, north and south: {qc['room']} px; the camera\'s reach {qs[4]} against the boats\' {qs[3]}")
    rule('the catch at sea is what it was before boats were bounded (v187; E2980; found by playing the long matches on v186 and v187 side by side): the water beyond the boats\' limit, every tile of it deep, is counted with the sea when a catch is shared by the water\'s size; with one boat\'s effort made a hundredfold the game gives the share worked out over all the sea, not the lesser one the sailed water alone would give', q8['catch'][1] == q8['catch'][2] and q8['catch'][1] > 50000 and q8['catch'][3] == q8['catch'][4] and q8['catch'][3] > q8['catch'][5], f"tiles of sea a boat may sail {q8['catch'][0]}, beyond the limit {q8['catch'][1]}, of those deep {q8['catch'][2]}; the share given {q8['catch'][3]}, over all the sea {q8['catch'][4]}, over the sailed water alone {q8['catch'][5]}")
    h8, h8e = await v187_hold(); hh, hf = h8['held'], h8['free']
    rule('a held man of a detachment on the move answers as a man not held does (v187; Albert, Dec 15, N677: "held men just getting killed if they were going to a position and the enemy beat them to the spot they just allowed themselves to get killed"; N676: "if held or not ... it should all be the same rules"; E2972): twelve held swordsmen sent thirty tiles at a spot eight rival archers stand on leave no archer seventy seconds on, lose no more men than twelve not held do, take no blow that the struck man neither answers nor strikes back at in passing, and those left are on hold (in v186: five archers left, seven of his dead and twenty-six blows unanswered; not held, none left and four dead)', hh[0] == 0 and hf[0] == 0 and hh[1] >= hf[1] and hh[2] == 0 and hh[4] == hh[1], f"held: archers left {hh[0]}, his left {hh[1]}, blows unanswered {hh[2]} of {hh[3]} struck, on hold at the end {hh[4]}; not held: archers left {hf[0]}, his left {hf[1]}, unanswered {hf[2]} of {hf[3]}; errors {h8e}")
    rule('held men at rest strike whatever stands within their reach and walk to nobody (v187; Albert, Dec 15, N677: "Held men should kill everything in reach."; as built since v182, now his ruling: an enemy who only stands there is struck too): eight held archers kill four rival swordsmen who stand seven tiles off and strike nobody, and bring down a rival House in reach; every archer is still on hold within a tile of where he stood', h8['men'][0] > 0 and h8['men'][1] == 0 and h8['men'][2] is True and h8['men'][3] < 1 and h8['bld'][0] is not None and h8['bld'][1] <= h8['bld'][2] and h8['bld'][3] <= 0 and h8['bld'][4] == 8 and h8['bld'][5] < 1, f"the four swordsmen (health before, after, his all on hold, the farthest any moved) {h8['men']}; the House (health, the farthest archer in tiles, an archer\'s reach, health after, archers left, the farthest any moved) {h8['bld']}")
    n8, n8e = await v187_sound()
    rule('the first touch after the page comes back makes a new sound player (v187; Albert, Dec 15, N677: "If slid up and closed the browser for a call. It didn\'t come back."; E2975): with a player that says it is running, as a phone\'s can after a call, a touch keeps it; the page hidden and shown again still has it; the next touch makes a new one, and the touch after that keeps the new one (v186 kept the old one). What a phone then plays is not something the check can hear', n8 == [True, True, True, True], f"same after a touch, same after hidden and shown, new after the next touch, kept after another: {n8}; errors {n8e}")
    g8, g8e = await v187_log(); gs = g8['save']
    rule('the log keeps its frame numbers through a save and says when the page was opened again (v187; Albert, Dec 15, N677: his 47-minute log held one minute of frames; E2978; N584: the log covers the whole match): a minute\'s frame row is kept in the save, is not in a new match, and is back when the saved match is opened, with one time in loads where there was none; the log names the new columns', gs['before'][0] == 1 and gs['before'][2] >= 1 and gs['between'] == 0 and gs['after'] == gs['before'] and gs['loads'] == [0, 1, 'string'] and gs['cols'] == ['string', True], f"{gs}; errors {g8e}")
    rule('the log counts pictures made a second time and how full the picture store is (v187; Albert, Dec 15, N677: "this one is in your court"; E2977; v158\'s row was six numbers): a frame row holds eight numbers; a picture made, dropped from the store and asked for again is made twice and counted once as made a second time; the store\'s fill is a share between nothing and all', gs['before'][1] == 8 and g8['again'] == [1, 1, 1, True], f"numbers in a frame row {gs['before'][1]}; (made, made when asked again, counted a second time, fill a share) {g8['again']}")
    rule('the log says why a villager left a job (v187; Albert, Dec 15, N677: "I wonder if the woodcutters left bc of an enemy or if they left because they were done"; E2979): a woodcutter with rival soldiers standing between the villagers\' fright (7 tiles) and the danger map\'s reach (11) on four sides goes idle without running for shelter and is counted under wood, danger; a miner whose gold is gone with no more within his search under gold, none; a man with a load and nowhere to carry it under nodrop, once for two tries; the minute\'s row carries all three and the count starts again', g8['set'][:2] == [True, True] and g8['staged'][:2] == ['gather', 'gather'] and g8['staged'][2] > g8['staged'][5] and g8['left'][0] == 'idle' and g8['left'][1] is False and g8['left'][4] >= 1 and g8['nodrop'] == ['wait', 1] and g8['row'][1] >= 1 and g8['row'][2] == 1 and g8['row'][3] == 1 and g8['row'][4] == 0, f"sent {g8['set']}; staged (jobs, nearest and farthest soldier in tiles, finds emptied, fright, danger) {g8['staged']}; six seconds on (the woodcutter\'s job, sheltering, his job, the miner\'s, wood danger, gold none) {g8['left']}; no drop {g8['nodrop']}; the row (minute, wood danger, gold none, food nodrop, left over) {g8['row']}")
    p8, p8e = await v188_pics(); pk, pp = p8['knight'], p8['poses']
    rule('his buildings are drawn from his pictures (v188; Albert, Dec 16, N678: "Let\'s get all these photos in the game. So do what you need. I want to see it on the next link."; v193, N683: every building but the Bridge): 49 buildings have pictures in the Pictures book, 121 pictures in all with their looks; each belongs to a building, has been read by the page, and is what the game draws for that building when that look is asked for (a building asked for with no look is its first), and asking for all of them puts no new picture in the picture store', p8['looks'] == 49 and p8['pictures'] == 121 and not p8['noCode'] and not p8['unread'] and p8['pictured'] == 121 and p8['first'] and p8['made'] == 0, f"{p8['looks']} buildings, {p8['pictures']} pictures; without a building {p8['noCode']}; not read {p8['unread']}; drawn from a picture {p8['pictured']}; the first look by default {p8['first']}; new in the store {p8['made']}")
    rule('each picture sits on its own lot (v188): the left edge of its base is no longer than the lot\'s edge and no shorter than two fifths of it (v193: of every look that carries the side\'s band; 42 buildings carry it on every look, a Gate\'s being its threshold and the Aqueduct\'s lying along its long right edge; the Wall, Palisade, Abatis and traps carry none)', not p8['wide'] and p8['banded'] == 42, f"off: {p8['wide']}; buildings banded on every look {p8['banded']}")
    rule('what he made no picture for is drawn as before (v188; v193: that is now the Bridge alone, whose deck the ground carries): it is the game\'s own drawing, and so is the Trade post asked for in a ware\'s colour (the stop on the map is his stall from v193, E2998)', p8['drawn'][0] == 1 and p8['drawn'][1] == 0 and not p8['stop'], f"{p8['drawn'][0]} buildings without a picture, {p8['drawn'][1]} of them given one; the Trade post in a ware\'s colour given one: {p8['stop']}")
    rule('a picture is drawn from the smallest copy that is still sharp, and never sharper than the drawing it replaces (v188; D490): a House far off, in the middle and close is drawn from copies of rising size, the close one at the book\'s full size, a copy is made once and kept, and each puts the same point of the picture at the building\'s place (v190: under the keyline\'s margin, E2990)', p8['sizes'][0] < p8['sizes'][1] < p8['sizes'][2] == p8['sizes'][3] and p8['sizes'][4] < p8['sizes'][5] and p8['sizes'][6] and p8['sizes'][7], f"pixels to a world unit far, middle, near, the book: {p8['sizes'][:4]}; widths {p8['sizes'][4:6]}; kept {p8['sizes'][6]}; same point {p8['sizes'][7]}")
    rule('a picture that will not open leaves the game\'s own drawing in its place (v188; E2981)', not p8['lost'] and p8['back'], f"with the House\'s picture unreadable a picture was still given: {p8['lost']}; with it back: {p8['back']}")
    rule('the side\'s colour runs along a picture\'s base (v188; E2984): on the player\'s Town Center as drawn on screen, the middle of the band is nearer the side\'s colour than the wall above it is', sum(abs(a - b) for a, b in zip(p8['band'][0], p8['band'][1])) < 120 and sum(abs(a - b) for a, b in zip(p8['band'][0], p8['band'][1])) < sum(abs(a - b) for a, b in zip(p8['band'][2], p8['band'][1])) / 2, f"band {p8['band'][0]}, the side {p8['band'][1]}, the wall above {p8['band'][2]}")
    rule('the Knight, a Cataphract whose side has learned Knighthood (v193), is his knight, in its side\'s colour (v188; Albert, Dec 16, N678: "Ok let\'s try it and I want to see"; E2985): the player\'s and a rival\'s are drawn from pictures, not the same one; the rival\'s has under a fifth of the blue the player\'s has and over twice its red', pk[1] and pk[2] and pk[4][1] * 5 < pk[3][1] and pk[4][2] > pk[3][2] * 2, f"{pk[0]}: a picture {pk[1]}, its own for each side {pk[2]}; solid, blue, red pixels: the player\'s {pk[3]} ({pk[5]}), the rival\'s {pk[4]} ({pk[6]})")
    rule('four pictures carry the knight (v188; E2985): standing gives the same picture each time; walking, moving at a foe and the moment of a blow each give another', all(pp[:4]), f"same standing {pp[0]}, walking differs {pp[1]}, charging differs {pp[2]}, striking differs {pp[3]}; sizes {pp[4]}")
    rule("a tap is tried against the picture that is drawn (v188, E2986; v188's first whole check failed v138's rally rule, the tap having read the picture at the drawn art's place): of the points over the Town Center's picture on screen with no unit under them, every one lands on the Town Center where the picture has paint and on the ground where it is clear, and at least 30 have paint (23 of 72 agreed before the mend)", p8['tap'][0] >= 60 and p8['tap'][1] == p8['tap'][0] and p8['tap'][2] >= 30, f"points, agreeing, painted: {p8['tap']}")
    rule('the v188 test met no error', not p8e, '; '.join(p8e))
    u9, u9e = await v189_units(); FLAT191 = ['vil', 'spear', 'jav', 'sword', 'archer', 'crossbow', 'arquebus', 'scout', 'harcher', 'priest', 'medic', 'spy', 'envoy', 'malihorse', 'chariot', 'elephant']  # v192: and three of the last six redrawn; v193: the Cataphract's new first look, a rider and horse in scale armour, carries the side's colour on about 6% (told to him), so it leaves this list as the Legionary and Immortal did; its Knight keeps a fifth
    rule('his units are drawn from his pictures (v189; Albert, Dec 16, N679: "Ok build it let\'s see what happens. The art is nice."; v191, N681: the Boar and Bison pictured): 39 looks in the Pictures book are a unit\'s own (the looks of a rank or a job are v193\'s test), each belongs to a unit and has its four poses read by the page, and a unit of each look is given its standing picture standing, its walking picture walking, its running picture moving at a foe and its striking picture while a blow lasts; no look is still drawn', u9['looks'] == 39 and not u9['noCode'] and not u9['unread'] and u9['posed'] == 39 and not u9['bad'] and u9['drawn'] == [], f"{u9['looks']} looks; without a unit {u9['noCode']}; not read {u9['unread']}; all four poses right {u9['posed']}; wrong {u9['bad']}; still drawn {u9['drawn']}")
    rule('a side\'s colour is on every unit that fights for a side (v189; D490 tint; v191, N681: "they all sort of blend into this brown blob"): each of the 30 looks that take a side, the Fishing boat now among them under sail, has the side\'s colour in the player\'s standing picture, and in the red rival\'s picture of the same unit at least nine tenths of that blue is gone and red has come', len(u9['sided']) == 30 and all(x[1][0] > 20 and x[2][0] <= x[1][0] * 0.1 and x[2][1] > x[1][1] + x[1][0] * 0.5 for x in u9['sided']), f"sided {len(u9['sided'])}; that fail {[x[:3] for x in u9['sided'] if not (x[1][0] > 20 and x[2][0] <= x[1][0] * 0.1 and x[2][1] > x[1][1] + x[1][0] * 0.5)]}")
    rule('a look that takes no side keeps its own colours (v191, E2991; Albert, Dec 16, N681; before it the repaint took a robber\'s purple cloak for a side\'s blue and painted it white): the nine looks the book marks plain are the outlaws, robbers, vagabonds, wayfarers and the five wild animals; a unit of each is given the very same picture whichever side holds it; and a fifth or more of the Robber\'s picture is still purple', sorted(x[0] for x in u9['plain']) == ['bandit', 'bear', 'bison', 'boar', 'deer', 'robber', 'vagabond', 'wayfarer', 'wolf'] and all(x[3] for x in u9['plain']) and [x[4][3] >= x[4][0] * 0.2 for x in u9['plain'] if x[0] == 'robber'] == [True], f"plain {[x[0] for x in u9['plain']]}; same picture for both sides {[x[3] for x in u9['plain']]}; the Robber's solid pixels, bluish, their middle green, purple: {[x[4] for x in u9['plain'] if x[0] == 'robber']}")
    rule('the side\'s colour is one large block and not washed out (v191; Albert, Dec 16, N681; the redrawn pictures\' blue is brought to the level the repaint expects, D490 tint): of the redrawn looks that take a side, each foot soldier and rider has the side\'s colour on a tenth or more of its standing picture, the Fishing boat on a fifth or more; and in every sided look the repainted pixels\' middle green is under 215 of 255, so the side\'s blue is not bleached toward white', all(x[4][1] >= x[4][0] * 0.1 for x in u9['sided'] if x[0] in FLAT191) and all(x[4][1] >= x[4][0] * 0.2 for x in u9['sided'] if x[0] == 'fboat') and all(x[4][2] < 215 for x in u9['sided']), f"share of the side's colour {[[x[0], round(x[4][1] / x[4][0], 2)] for x in u9['sided']]}; middle green {[[x[0], x[4][2]] for x in u9['sided']]}")
    rule('a Villager at work swings (v189; D490 work; v188 drew a tool\'s poses as standing): over four beats with a tool in hand he is given two pictures, his standing one and his striking one', u9['work'] == [2, True, True], f"pictures, standing among them, striking among them: {u9['work']}")
    f2, f2e = await v192_finds()
    rule('the finds are drawn from his pictures (v192, E2992; Albert, Dec 16, N682: "I\'d do berries and finds first. It\'s only 11 and should be fairly straight forward"): the Pictures book holds thirteen find pictures (v193: the fishing spot and the trade stop with the first eleven) and the page has read each; the berry bush, the stone, gold and iron outcrops and a carcass are given their picture where the game gave a drawing, the bush and the outcrops each within an eighth of the drawing\'s height, so a find stands on the map as large as it did (a carcass has no measured height and its picture is a third taller than the mark it replaced); a tree is no find (its pictures are its own, v193); and nine tenths or more of every find picture\'s edge is the dark line', f2['finds'] == sorted(['bush', 'stone', 'gold', 'iron', 'meat', 'ruins', 'cemetery', 'campfire', 'treasure', 'den', 'star', 'fish', 'stop']) and not f2['unread'] and all(x[1] and x[2] and (x[0] == 'meat' or 0.875 <= x[3] <= 1.125) for x in f2['node']) and len(f2['node']) == 5 and f2['tree'] == [True, True] and all(x[2] >= x[1] * 0.9 for x in f2['rim']), f"finds {f2['finds']}; not read {f2['unread']}; kind, its picture, not the drawing, height against the drawing's {f2['node']}; tree {f2['tree']}; edge pixels and dark ones {f2['rim']}")
    rule('the six small finds are their pictures and nothing more (v192, E2992): the ruins, cemetery, campfire, treasure, bear den and fallen star each paint their one picture and no other mark; with the picture taken away each paints the drawing the game had', all(x[1] and x[2] for x in f2['gift']) and len(f2['gift']) == 6, str(f2['gift']))
    rule('the v192 test met no error', not f2e, '; '.join(f2e))
    rule('a fallen man keeps his picture (v189, E2988; v191, E2991): the picture a Villager falls as is his standing picture, and a Robber of no side falls as his own unpainted standing picture', u9['lying'] == [True, True], f"{u9['lying']}")
    rule('repainted pictures are kept within their room (v189, E2987; Albert, Dec 16: "Is 4mg too big for a game?"): every pose of every look asked for in all four sides\' colours at the largest size is more than the room holds, the pixels held never pass the room by more than the one picture being made, the count kept is the pixels really held, and the first one made, long dropped, is made again when asked for', u9['room'][4] > u9['room'][0] and u9['room'][1] <= u9['room'][0] + 700000 and u9['room'][2] == u9['room'][3] and u9['room'][5] and u9['room'][6], f"room, most held, held at the end, counted at the end, asked for, first made again, same size: {u9['room']}")
    rule('the v189 test met no error', not u9e, '; '.join(u9e))
    l0, l0e = await v190_line(); lp = l0['house'] + l0['vil']
    rule('every picture has the bold clean line round it (v190; Albert, Dec 16, N680: "It\'s missing the black outlines. That\'s the issue"; "The outline bolder ... cleaner outlines"; E2990): a House\'s picture and a Villager\'s, each at its largest size and at its smallest, are wider than the bare picture by the line\'s margin on both sides, the margin being the line (D490 line times the drawn art\'s at the larger sizes, the drawn art\'s own at the smallest) and a pixel; and of the solid pixels within two of the edge, 97 in 100 or more are ink at the largest size, and half or more at the smallest, where the line is one pixel and the second is the picture', all(x['size'][0] == x['size'][1] + 2 * x['size'][2] and x['size'][2] == x['size'][3] and x['rim'] >= 60 and x['ink'] >= (0.5 if n % 2 else 0.97) * x['rim'] for n, x in enumerate(lp)), f"House large and small, Villager large and small: canvas, bare picture, margin worked out, margin carried {[x['size'] for x in lp]}; ink of rim {[[x['ink'], x['rim']] for x in lp]}")
    rule('no picture is stored sharper than the screen can show (v190; D490 q; v188 and v189 held six pixels and more to a unit where the screen shows four, Claude having taken the canvas for three pixels to the point when E698 makes it two): the buildings\' pixels to a world unit and the figures\' are the sharpest a figure is drawn times the canvas\'s pixels to a point, every unit look\'s own is the same, and the largest copy of a picture is at that and the smallest at a quarter of it', l0['q'][0] == l0['q'][1] == l0['q'][2] * l0['q'][3] and not l0['q'][4] and [x['q'] for x in lp] == [l0['q'][0], l0['q'][0] / 4] * 2, f"buildings, figures, sharpest, canvas pixels to a point, looks that differ: {l0['q']}; a House's and a Villager's copies at {[x['q'] for x in lp]}")
    rule('the v190 test met no error', not l0e, '; '.join(l0e))
    k3, k3e = await v193_looks(); kr, kv = k3['ranks'], k3['vil']
    rule('the Pictures book of v193 is read whole (v193; Albert, Dec 17, N683: "I want one build but with walls too"): it holds 135 entries: 49 buildings, 39 looks that are a unit\'s own and 15 that are a rank\'s or a job\'s, 13 finds, 13 trees (twelve kinds and the felled log) and 6 props (four piles, the standard, the pennant), 448 pictures in all, and the page has read every one', k3['book'] == [135, 49, 39, 15, 13, 13, 6, 448, 448], f"entries, buildings, unit looks, rank and job looks, finds, trees, props, pictures, read: {k3['book']}")
    rule('the ages advance the buildings (v193, E2993; Albert, Dec 17, N683: "The ages should advance the buildings"): the eight buildings with two looks (Town Center, House, Barracks, Mill, Lumber camp, Mining camp, Market, Dock) are each given the early one while their side is before the Medieval age and the late one from it, a House is drawn from the picture of the look it is given, and the Tower is the log tower, the stone tower from Medieval, the Great tower and the Gun tower as its side learns each', k3['age'] == [['barracks', 'dock', 'house', 'keep', 'lumber', 'market', 'mill', 'mining'], 8, 8, True, True, 'Medieval'] and k3['tower'] == [0, 1, 2, 3], f"two-look buildings, early before, late from, a House drawn early, drawn late, the late age: {k3['age']}; the Tower\'s look before, at the age, with Great towers, with Gun towers: {k3['tower']}")
    rule('a Farm, a Tree farm and a Pasture show their state from his pictures (v193, E2993): a Farm is given the picture of the season, of four that differ; a Tree farm with wood its planted plot and one cut out its stumps; a Pasture the picture with as many sheep as its flock, none to twelve', k3['level'] == [True, 4, True, True, True, 13], f"the season\'s Farm, Farm pictures that differ, planted, cut out, the flock\'s Pasture at 0, 5 and 12, Pasture pictures: {k3['level']}")
    rule('walls join from his kit (v193, E2993, E2996; Albert, Dec 17, N683: "one build but with walls too"): four Wall pieces laid as a T are each given the picture for their neighbours (an end with a piece down right 8, the middle with three 14, the other end 2, the stem 1, of sixteen); the Wall, Gate and Palisade each have sixteen; a joined piece\'s picture is the bare picture with no outline or margin added, where a House\'s has both; and every Gate picture carries the threshold for its side\'s colour and no Wall picture carries any', k3['wall'] == [8, 14, 2, 1] and all(k3['join']), f"the T\'s four looks {k3['wall']}; bare width, no margin, a House wider, a House\'s margin, sixteen each, Gate banded and Wall not: {k3['join']}")
    rule('a built trap is his picture, a foe\'s keeps its mark (v193, E2997): the Pit, Net, Stakes and Caltrops of the player\'s own side each paint their one picture and nothing else; a foe\'s paints the picture and the mark over it; one still being dug paints the mark alone', all(x[1] and x[2] and x[3] for x in k3['trap']) and len(k3['trap']) == 4, str(k3['trap']))
    rule('the trade stop is his stall in its ware\'s colour, the fishing spot his fish (v193, E2998): a stop no side holds paints one picture, the stall repainted in the colour of the ware it wants, a different picture for each ware; a held stop paints nothing (the holder\'s Trade post stands there); and a fishing spot is given its picture', k3['stop'] == [True, True, True, True], f"one picture in the ware\'s colour, each ware its own, nothing when held, the fishing spot: {k3['stop']}")
    rule('piles, the pennant and the standard are his pictures (v193, E2999 to E3001): a Lumber camp with a full store paints his pile of logs and with none paints nothing, and every pile shape a building has is pictured; a civilisation\'s own unit carries the pennant only once its side has made it elite; the standard\'s picture is read', k3['pile'] == [True, 0, True] and k3['pennant'][1:] == [False, True, True], f"a full pile is the picture, pictures with an empty store, every shape pictured: {k3['pile']}; the unit, pennant before, after, standard read: {k3['pennant']}")
    rule('the tech advances the units, and the name with the look (v193, E2994; Albert, Dec 17, N683: "the tech advances the units from level one to their final level"; "unit names, as they upgrade"): a Spearman becomes in look and in name the Hoplite, the Pikeman and the Halberdier as his side learns each; the Swordsman the Man-at-arms, the Archer the Longbowman, the Arquebusier the Musketeer, the Chariot the Horseman, the Cataphract the Knight; and at every step the picture drawn is that look\'s standing picture in the side\'s colour', [[x[:2] for x in kr[k]] for k in ('spear', 'sword', 'archer', 'arquebus', 'chariot', 'cata')] == [[['spear', 'Spearman'], ['hoplite', 'Hoplite'], ['pikeman', 'Pikeman'], ['halberdier', 'Halberdier']], [['sword', 'Swordsman'], ['manatarms', 'Man-at-arms']], [['archer', 'Archer'], ['longbow', 'Longbowman']], [['arquebus', 'Arquebusier'], ['musketeer', 'Musketeer']], [['chariot', 'Chariot'], ['horseman', 'Horseman']], [['cata', 'Cataphract'], ['knight', 'Knight']]] and all(x[2] for k in kr for x in kr[k][1:]), f"{kr}")
    rule('a Villager holds the tool of his work, and every other one is the woman (v193, E2994): a man with no work yet has his axe; sent to stone he holds a pick, carrying gold home still the pick, and idle after it still the pick; at a tree the axe, at berries and at a farm the sickle, building and walking to build the mallet, and idle after it the mallet; the woman the same in her own looks; Villagers are born woman and man by turns; and with the soldiers\' ranks every look of a rank or a job in the book is reached', kv == [['vil', 'vil_pick', 'vil_pick', 'vil_pick', 'vil', 'vil_sickle', 'vil_sickle', 'vil_mallet', 'vil_mallet', 'vil_mallet'], ['vilw', 'vilw_pick', 'vilw_pick', 'vilw_pick', 'vilw', 'vilw_sickle', 'vilw_sickle', 'vilw_mallet', 'vilw_mallet', 'vilw_mallet']] and all(a != b for a, b in zip(k3['born'], k3['born'][1:])) and k3['of'][0] == k3['of'][1] and len(k3['of'][0]) == 15, f"the man {kv[0]}; the woman {kv[1]}; four born in a row (1 the woman) {k3['born']}; looks of a rank or job in the book and reached {len(k3['of'][0])}, {len(k3['of'][1])}")
    rule('the trees are his, through the year (v193, E2995): each of the twelve kinds has a picture read for every part of the year and every snow look, and there is a felled log; an Oak is given its bud, spring, summer, late summer, turning, autumn and bare pictures in turn, its snow picture at each snow look once bare, and keeps its summer picture under snow in summer; the first evergreen is given its own in turn and its dusted and snow pictures in any season; a felled tree is the log; and the picture is what the map\'s trees are drawn with', k3['treeBook'] == [13, 12, True, True] and k3['trees'][0] == [[True] * 7, [True] * 3, True, True, True] and k3['trees'][1] == [[True] * 7, [True] * 3, False, True, True], f"tree entries, kinds, all read, a log: {k3['treeBook']}; the Oak (the year, the snow looks, summer kept under snow, felled, drawn with it) {k3['trees'][0]}; the evergreen {k3['trees'][1]}")
    rule('a tree stands as tall as it did and is stored no sharper than a building (v193, E2995; D490): each kind\'s summer picture, foot to top, is between seven tenths and the whole of the drawn tree\'s height with its shade; a tree\'s pixels to a world unit are no more than a building\'s; and a kind\'s size on the map is still measured on the drawing, so it is the same with or without the pictures', all(0.7 <= x <= 1.0 for x in k3['treeSize']) and len(k3['treeSize']) == 12 and k3['treeQ'][0] <= k3['treeQ'][1] and k3['treeQ'][2], f"picture height over drawn height, by kind: {k3['treeSize']}; a tree\'s pixels to a world unit, a building\'s, measured on the drawing: {k3['treeQ']}")
    rule('one name for a thing wherever it is shown (v193, E3002, E3003; Albert, Dec 17, N683: "I want to make sure the names are consistent, on the building, spawn names, unit names, as they upgrade and change in the building cards, how they are named in the war and control cards"): the Barracks\' card is titled with its name; each button that trains a soldier there says the name of the rank its side has reached, the same name his own card is titled with; of every Build and train cell measured no name is cut off above, below or at the sides, the names of two lines among them; no two units a side can hold at once are shown by the same short name; and the Build tiles\' short names for buildings are gone', k3['card'][0] == k3['card'][1] and len(k3['card'][2]) >= 2 and all(a == b == c for a, b, c in k3['card'][2]) and k3['unitCard'][0] == k3['unitCard'][1] == 'Halberdier' and k3['cells'][0] >= 25 and not k3['cells'][1] and 'Lumber camp' in k3['cells'][2] and 'Mining camp' in k3['cells'][2] and k3['clash'] == [] and k3['short'] is False, f"the card\'s title and the building\'s name {k3['card'][:2]}; each train button, the short form of the rank\'s name, the rank\'s name {k3['card'][2]}; a Halberdier\'s card and name {k3['unitCard']}; cells measured {k3['cells'][0]}, cut off {k3['cells'][1]}, of two lines {k3['cells'][2]}; shown alike {k3['clash']}; short building names kept {k3['short']}")
    rule('the v193 test met no error', not k3e, '; '.join(k3e))
    s8, s8e = await v186_small()
    rule('the sinkhole never comes by itself (v186; Albert, Dec 13, N676: "Remove the hazard"; D308 need; E2971): it may not come, and three hundred draws of the next happening, which give at least three other kinds, never give it', s8['sink'][0] is False and s8['sink'][1] == 0 and s8['sink'][2] >= 3 and s8['sink'][3] == 'parked', f"may come, drawn of 300, kinds drawn, needs: {s8['sink']}; errors {s8e}")
    rule('the ferry\'s light lies on the land and not on the water (v186; Albert, Dec 12, N673: "cast a light or beam onto the ground"; Dec 13: "I want it"; E2970; v179 lit one oval, most of it sea): a picked ferry lying by his Dock lights tiles, every one dry land a person can stand on within the plank\'s reach, with water inside that reach left dark; far out at sea it lights none', s8['dock'] is not None and s8['lit'][0] > 0 and s8['lit'][1] is True and s8['lit'][2] > 0 and s8['lit'][3] is True, f"lit tiles, all land in reach, water tiles in reach, none lit far out: {s8['lit']}")
    rule('the ferry flies a flag and says the weight still free (v186; Albert, Dec 13, N676: "3 markers - empty - some - full and a weight marker that shows how much is left open from the capacity"; E2969; P64): with nobody aboard it is empty with all 2,000 kg free; with two swordsmen aboard it is some, less their weight; with twenty-six it is full; each time the canvas is asked to write that many kg beside it', s8['empty'] == [['empty', 2000], ['2000 kg']] and s8['some'][0][0] == 'some' and s8['some'][0][1] == round(2000 - 2 * s8['load'][3]) and s8['some'][1] == [f"{s8['some'][0][1]} kg"] and s8['full'][0][0] == 'full' and s8['full'][1] == [f"{s8['full'][0][1]} kg"], f"empty {s8['empty']}; two aboard {s8['some']}; twenty-six {s8['full']}; (carries, aboard kg, aboard, a swordsman's kg) {s8['load']}")
    f8, f8e = await v185_words()
    rule('a floating word says what the ground does to a group, once (v185; Albert, Dec 13, N676: "visible lines or markers for ... mud ... all good or bad things ... floating words and they disappear"; E2968; P63): six swordsmen walked off a marsh tile thirty tiles from home have Mud and Strange ground over them, both red, for the seconds the word lasts and not again in the eight seconds watched', f8['mud'] is not None and f8['mud'][1] is True and f8['seen'][0] == 'mud-,strange-' and f8['seen'][-1] == '' and sum(1 for i, w in enumerate(f8['seen']) if w and (i == 0 or not f8['seen'][i - 1])) == 1, f"marsh (tiles from home, all in mud, all on strange ground at the order) {f8['mud']}; each second: {f8['seen']}; errors {f8e}")
    rule('High ground is said in green and Low ground in red (v185; Albert: "high ground and low ground"; the reach rule, E983): three archers shooting a man a metre and a half below them get High ground, written on the canvas in the book\'s green; stood below him they get Low ground, written in its red', f8['hill'] is not None and f8['high'] == ['high+', [['High ground', 'green']]] and f8['low'] == ['low-', [['Low ground', 'red']]], f"the drop in metres {f8['hill']}; above {f8['high']}; below {f8['low']}")
    r8, r8e = await v184_rivals()
    rule('a town with almost no villagers trains them whatever it earns (v184; Albert, Dec 13, N676: "13. Agree. Fix it."; E2966; in his 171-minute match White sat on two villagers and thousands of food for ninety minutes): a rival left its Town Center, two villagers kept waiting, no soldier, 3,000 food and nothing a new villager could gather has at least its early count of villagers three minutes on (v183: it stopped at four)', r8['grow'][2] is True and r8['grow'][0] >= r8['grow'][1] >= 3, f"villagers, its early count, Town Center standing, food left: {r8['grow']}; errors {r8e}")
    rule('the rivals vary their mark (v184; Albert, Dec 13, N676: "they try different routes ... If they are getting crushed going up hill that\'s part of it too"; E2967; D289): with two lumber camps of his more than twenty tiles apart, a rival with no note takes of the nearest three the one that climbs least; with a note where that one stands it takes the other, twenty tiles or more away; with notes at both it takes the first again', r8['mark'] is not None and r8['mark'][0] >= 2 and r8['mark'][1] >= 1 and r8['mark'][2:6] == [True, True, True, True], f"marks, clear of the note, least climb, the other and far, least climb of the clear, back to the first, shun, pick: {r8['mark']}")
    rule('a wave that breaks leaves a note of where it stood (v184; E2967): ten swordsmen sent as a wave at his camp and eight of them gone; six seconds on the wave is over and the rival holds one note for him, within twelve tiles of the two left', r8['note'] is not None and r8['note'][0] == 10 and r8['note'][2] == 1 and 0 <= r8['note'][3] <= 12 and r8['note'][4] is True, f"sent, wave made, notes, tiles from the survivors, wave over: {r8['note']}")
    l8, l8e = await v183_line()
    rule('his own picked group wears one line and no pick rings (v183; Albert, Dec 13, N676: "a boarder around the group - but a tight one like the enemies have"; "Drop rings yes."; E2965): one man picked adds one stamped picture, his pick ring, in place of his own ring\'s oval; two picked and five picked each add one stamped picture, the line, and an oval a member for its shape, with every man\'s own ring still drawn', l8[1] == [l8[0][0] + 1, l8[0][1] - 1] and l8[2] == [l8[0][0] + 1, l8[0][1] + 2] and l8[3] == [l8[0][0] + 1, l8[0][1] + 5], f"(pictures stamped, ovals traced) with none, one, two, five picked: {l8}; errors {l8e}")
    m8, m8e = await v182_move()
    rule('a soldier sent somewhere strikes what is within his reach as he walks (v182; Albert, Dec 13, N676: "Held men on a move can fire or kill enemies on their way"; E2961; before, men on a Move struck nobody until struck): ten archers moved past three swordsmen standing three tiles off their way draw first blood while none of the ten is fighting and all ten are walking, and at least eight arrive', m8['pass'][0] == [0, 10] and m8['pass'][2] >= 8, f"at the first blow (fighting, walking) {m8['pass'][0]}; alive {m8['pass'][1]}, at the spot {m8['pass'][2]}; errors {m8e}")
    rule('the detachment is as many as the threat and half again (v182; D420 det; E2959): twenty swordsmen on a Move struck by four, over twelve seconds: the order makes a group of them, never more than six of ours are in the detachment or fighting, at least two fight, and when most are fighting at least twelve are still walking', m8['det'][0] is True and 2 <= m8['det'][1] <= m8['det'][2] == 6 and m8['det'][3] >= 12 and m8['det'][4] <= 6, f"group made, most fighting, the book's count for four, walking then, largest detachment, alive: {m8['det']}")
    rule('the detachment is for threats only (v182; Albert: "Only chase till it\'s not a threat"; E2960): the four stood fourteen tiles off, after nobody and with nobody in reach; three seconds on the order has no group, none of ours has a target, and they are walking', m8['gone'][0] is False and m8['gone'][1] == 0 and m8['gone'][2] >= m8['gone'][3] - 2, f"group, with a target, walking, alive: {m8['gone']}")
    rule('To the death lasts one attack (v182; Albert: "to the death is only an attack command"; E2962): set on six and sent at one man all six have it; when he is dead none has; set again, a Move takes it off all six', m8['death'] == [6, 6, True, 0, 6, 0], f"set, at the order, he is dead, left on, set again, after a Move: {m8['death']}")
    rule('Hold is for the soldiers picked (v182; Albert: "There is no hold function in the game except the drag box. Why add one?"; E2964; before, it held the men last ordered): with six just ordered and nobody picked the box says why not and a press holds nobody; picked, it holds all six', m8['hold'] == [True, 0, 6], f"refused, held with nobody picked, held when picked: {m8['hold']}")
    rule('Defend and the step back leave hold on, Retreat takes it off (v182; Albert: "Fall back - keeps hold ... Defend can have hold or not.. retreat is release."; E2963): of six held, two posted as guards are held guards, two stepped back are still held, and Retreat leaves nobody held', m8['keep'] == [6, 2, 2, 2, True, 0], f"held, held guards, stepped back, still held, Retreat pressed, held after: {m8['keep']}")
    b8, b8e = await v181_boats()
    rule('a box round boats picks the boats (v181; Albert, Dec 13: "Box around boats grab the boats. Same as units."; E2956): a real box round two war boats and a ferry picks all three and nothing else, and the War card stays shut', b8['dock'] is not None and all(b8['made']) and b8['box'][:3] == [3, True, False] and b8['box'][3][:2] == ['x', 3], f"afloat {b8['made']}; picked, all boats, War open, the log's line: {b8['box']}; errors {b8e}")
    rule('a tap on a second boat adds it to the first (v181; E2956): one war boat picked, a tap on another, and both are picked', b8['tap'] == [2, True], f"picked, both: {b8['tap']}")
    rule('picked war boats show their reach as archers do (v181; Albert, Dec 12: "the walking lines, circle and target rules that archers and army units have"; E2958): one more dashed line is drawn with two war boats picked than with one or none', b8['dash'][0] == b8['dash'][1] + 1 and b8['dash'][1] == b8['dash'][2], f"dashed lines drawn with two, one, none picked: {b8['dash']}")
    rule('boats sent together take a tile each (v181; Albert, Dec 13: "you can\'t mass ship them somewhere"; E2954): three boats sent to one tile of sea all set off, and sixty seconds on they lie still on three different tiles of water, none more than two tiles from the tile tapped', all(b8['sent']) and len({l[0] for l in b8['lie']}) == 3 and all(l[1] <= 2 and l[2] is False and l[3] is True for l in b8['lie']), f"set off {b8['sent']}; each (tile, tiles off, still moving, afloat) {b8['lie']}")
    rule('war boats can be sent at a boxed group (v181; E2955): two war boats sent at a group of three swordsmen on the shore each take one of the group as their order, and a ferry is given none', b8['group'][0] == 3 and b8['group'][1] == [True, True] and b8['group'][2] is True, f"group of, each boat on one of it, the ferry left: {b8['group']}")
    rule('soldiers and boats picked together take one order (v181; Albert, Dec 13: "if you select them by box, tap, or on the card they go"; E2956): a swordsman picked and a tap on a war boat picks both with the War card open; a tap on open water then sends the swordsman marching and the boat rowing, logs an order for each, and lets both go', b8['mixed'][0] == [2, True, True] and b8['mixed'][1] == ['march', True] and b8['mixed'][2] == ['march', True] and b8['mixed'][3] == 0 and b8['mixed'][4] == ['Swordsman', 'War boat'], f"picked both: {b8['mixed'][0]}; soldier {b8['mixed'][1]}; boat {b8['mixed'][2]}; picked after {b8['mixed'][3]}; orders {b8['mixed'][4]}")
    w6, w6e = await v166_warboat(); wd, wc, wa, ww, ws, wt, wk, wr = w6['draft'], w6['card'], w6['army'], w6['watch'], w6['sent'], w6['tap'], w6['atdock'], w6['rival']
    rule('each boat has its own draft (v166; E2914): a ford is waded by a villager and floats the fishing boat, which draws less than the ford is deep, and stops the war boat, which draws more', wd[:3] == [True, False, True] and wd[3] < wd[5] < wd[4], f"a ford's tile for the fishing boat, the war boat, a villager: {wd[:3]}; drafts {wd[3]} m and {wd[4]} m, the ford {wd[5]} m")
    rule('the Dock trains the war boat from the second age (v166; Albert, Dec 8: "a 10 m oared war boat with archers"): in the first age its tile says the age it waits for and the fishing boat\'s says nothing; in the second its tile has three lines that fit, with its health, its damage a second and its reach as the game has them', [y[0] for y in wc['young']][:2] == ['UB1', 'UB2'] and wc['young'][0][1] == '' and wc['young'][1][1] != '' and len(wc['look']) >= 2 and wc['look'][1][0] == 'UB2' and wc['look'][1][1] == 3 and wc['look'][1][2] is True and wc['look'][1][3] == wc['want'] and wc['look'][1][4] == '', f"first age (unit, why not) {wc['young']}; second age (unit, lines, fits, numbers, why not) {wc['look']}; the game's own numbers {wc['want']}")
    rule('a war boat is not a soldier of the army (v166; E2915): it has no class, the army\'s count is the same before and after one is launched, and it is launched on water it can float on', wa[0] is None and wa[1] == wa[2] and wa[3] is False and wa[4] is True and wa[5] > 0, f"class {wa[0]}; the army counted {wa[1]} before and {wa[2]} after; a soldier: {wa[3]}; afloat {wa[4]}; health {wa[5]}")
    rule('on watch a war boat shoots what comes within its reach, and men with no bow leave it alone (v166; Albert: "like an archer shaped like a boat"): four tiles off a shore with three rival archers and two swordsmen, in 24 seconds at least two archers are dead, no swordsman ever goes for the boat, and the boat is alive', w6['shore'][0] is True and ww[0] >= 2 and ww[2] == 0 and ww[3] > 0, f"archers dead {ww[0]} of 3, swordsmen dead {ww[1]} of 2; looks at which a swordsman had the boat as his target: {ww[2]}; the boat's health {ww[3]} of {ww[4]}, {ww[5]}")
    rule('a war boat sent to a spot at sea rows there and holds (v166)', ws[0][0] == 'march' and ws[0][1] is True and ws[1][0] == 'hold' and ws[1][1] is False and ws[1][2] <= 2 and ws[1][3] is True, f"at the order (job, on its way, tiles off) {ws[0]}; 40 seconds on (job, on its way, tiles off, afloat) {ws[1]}")
    rule('a tap on a foe with a war boat picked sends it at him (v166; the tap table, SN43): tapped on a rival\'s fishing boat 14 tiles off, the war boat has it as its order; 20 seconds on the fishing boat is sunk', wt[0][0] is True and wt[1][0] is False, f"at the tap (its order, its target, job, the fishing boat's health) {wt[0]}; 20 s on (afloat, health, the war boat's job) {wt[1]}")
    rule('sent at a rival\'s Dock the war boat rows within reach and shoots it (v166)', w6['rdock'] is not None and wk[0][0] is True and wk[1][1] < wk[1][0] and wk[1][5] is True, f"at the order (its order, job, tiles off) {wk[0]}; after (the Dock's health before and now, the boat alive, job, tiles off, afloat) {wk[1]}")
    rule('a computer uses war boats (v166; D291 econ.warBoats): in its second age with a Dock by the open sea, at war with a side that has a boat, it queues war boats, never more than the book\'s number, and within 200 seconds one is sent at that side\'s boat or Dock', wr['theirs'] is not None and wr['war'] is True and max(n + q for n, q, *_ in wr['seen']) >= 1 and max(n + q for n, q, *_ in wr['seen']) <= wr['most'] and max(x[2] for x in wr['seen']) >= 1, f"its Dock at {wr['theirs']}; every 25 s (war boats, in the line, sent at him, his fishing boat's health, his Dock's health of) {wr['seen']}; most {wr['most']}")
    rule('the v166 tests met no error', not w6e, '; '.join(w6e))
    b5, b5e = await v165_boats(); bf, bw, bb, bc, bl, br, bo, bp = b5['fords'], b5['fish'], b5['berth'], b5['card'], b5['launch'], b5['round'], b5['orders'], b5['picked']
    rule('a ford can be waded (v165; N639: fords were cut to exactly the depth where wading stops, so none was ever waded): a ford is shallower than the wading limit, every river tile at a ford\'s depth is walked, and at each ford a villager\'s road from bank to bank is no more than half as long again as the straight line and four tiles', bf['depth'] < bf['limit'] and bf['ford'] > 0 and bf['walk'] == bf['ford'] and len(bf['roads']) > 0 and all(0 < p <= 1.5 * st + 4 for st, p in bf['roads']), f"a ford {bf['depth']} m deep, the limit {bf['limit']} m; ford tiles {bf['ford']}, walked {bf['walk']}; bank to bank (straight, road) {bf['roads']}")
    rule('no fish are laid with the land (v169; Albert, Dec 10, N651: "the whole water has fish", "I was never into certain spots"; before, v165: shoals by lake, river and coast and larger ones out at sea)', bw['all'] == 0, f"fish spots on the map at the start: {bw['all']}")
    rule('a boat is launched where there is open water (v165; D481 jetty, room): a Dock laid by the sea has a berth, a tile afloat within the jetty\'s reach of its ground, and can launch a fishing boat; a Dock\'s ground by the smallest lake, with less water than a berth needs, has none', b5['dock'] is not None and bb['tile'] is not None and bb['afloat'] is True and bb['near'] is True and bb['launch'] is True and bb['pond'] is None and bb['pondWater'] < bb['room'], f"the sea Dock at {b5['dock']}: berth {bb['tile']}, afloat {bb['afloat']}, within the jetty {bb['near']}; the pond: berth {bb['pond']}, {bb['pondWater']} tiles of water a boat floats on against {bb['room']} needed")
    rule('the Dock trains the fishing boat (v165): its card has a Train tile for it with three lines that fit, name, price and its health alone; a tap buys it for its price; half a minute on a boat stands on water, one boat, counted among the people', bc.get('tile') is True and len(bc['text']) == 3 and bc['fits'] is True and bc['numbers'] == [bc['hp']] and bc['q'] == ['UB1'] and bc['paid'] == sum(bc['cost'].values()) and bl is not None and bl['n'] == 1 and bl['afloat'] is True and bl['pop'] == 5, f"tile {bc.get('text')}, fits {bc.get('fits')}, numbers {bc.get('numbers')} (health {bc.get('hp')}); in the line {bc.get('q')}, paid {bc.get('paid')} of {bc.get('cost')}; launched {bl}")
    rule('left alone the boat fishes (v165; v169: in open water, with no spots): new, it sets out by itself and makes a cast on water it can float on; in nine minutes it lands at least two holds at its Dock; what it lands a second while fishing is a shore fisher\'s catch times its crew of two and the book\'s net (D481), less what the water\'s crowding takes; it never leaves the water; it is seen fishing, rowing out and rowing home', bl is not None and bl['target'] is not None and bl['target'][0] == 'fish' and bl['target'][1] is True and bl['target'][3] is True and br['landed'] >= 2 * br['hold'] and br['shoal'] == 0 and br['hand'] * 2 * 3.36 * 0.9 < br['rate'] <= br['hand'] * 2 * 3.36 + 0.001 and br['dry'] == 0 and {'gather', 'walk>carry', 'walk>gather'} <= set(br['jobs']), f"set out for {bl and bl['target']} (kind, a cast, tiles from its Dock, afloat); landed {br['landed']} (a hold is {br['hold']}), in the hold {br['load']}; {br['rate']} a second against a shore fisher's {br['hand']}; off the water at {br['dry']} of {br['looks']} looks; seen doing {br['jobs']}")
    rule('a boat takes orders by the same tap as any unit (v165; v169: a tap on open water makes a cast there): at open water it goes to fish there; at its Dock it goes to land; at a spot on dry land it goes nowhere or to the nearest water; at a spot at sea it rows there', bo['far'][0] is True and bo['far'][3] is True and bo['taken'] in (None, [False, True]) and bo['dock'][0] is True and bo['sea'][0] is True and bo['sea'][3] is True, f"open water (a cast there, job, then, on its way) {bo['far']}; its Dock {bo['dock']}; dry land {bo['land']}; a spot at sea {bo['sea']}")
    rule('a picked boat has its own card (v165): Dismiss, and no job tiles, no Garrison, no Build of its own (the bar\'s one Build stays)', bp['dismiss'] is True and bp['jobs'] == 0 and bp['garrison'] is False and bp['build'] == 1, f"{bp}")
    rule('struck, a boat drops its shoal and makes for its Dock (v165)', b5['struck'][0] == 'walk' and b5['struck'][1] == 'carry' and b5['struck'][2] is False and b5['struck'][3] < b5['struck'][4], f"job, then, still on the shoal, health: {b5['struck']}")
    rule('ice holds a boat fast and the thaw frees it (v165; D481 ice): after a hard frost its tile is not afloat, it waits with no road, is marked frozen in and takes no order; after the thaw it is afloat and at work again', b5['frost'][0] is False and b5['frost'][1] == 'wait' and b5['frost'][2] is False and b5['frost'][3] is True and b5['frost'][4] >= b5['frost'][5] and b5['frost'][6] is False and b5['thaw'][0] is True and b5['thaw'][2] is True and b5['thaw'][3] is False, f"frost (afloat, job, has a road, frozen in, cm of ice, cm that hold a boat, took an order) {b5['frost']}; thaw (afloat, job, at work, frozen in) {b5['thaw']}")
    rule('a save keeps a boat (v165): packed and opened again, the boat is on the same tile with the same side, job, load, shoal and health', b5['save'][1] is not None and b5['save'][0] == b5['save'][1], f"before {b5['save'][0]}; after {b5['save'][1]}")
    rv = b5['rival']
    rule('a computer uses fishing boats (v165; Albert, Dec 8: the computers use what there is; D291 econ.boats): given a Dock by the open sea it queues boats by itself, never more than the book\'s number for a Dock, and within 150 seconds one is fishing', rv['site'] is not None and max(n + q for n, q, _, _ in rv['seen']) >= 1 and max(n + q for n, q, _, _ in rv['seen']) <= rv['most'] and rv['seen'][-1][2] >= 1, f"its Dock at {rv['site']}; every 25 s (boats, in the line, at work, Docks up) {rv['seen']}; most for a Dock {rv['most']}")
    rule('a computer with no Dock on open water lays one by the sea (v165; D291 econ.sea): its own step for it, given the wood, sends a villager who lays a Dock within the book\'s reach of its Town Center, on water a boat can be launched on; the Dock is raised and within 150 seconds a boat of its own is out', rv['sent'][0] is True and rv['sent'][1] is not None and rv['sent'][1] <= rv['sent'][3] and rv['sent'][2] is True and rv['seen2'][-1][3] >= 1 and rv['seen2'][-1][0] >= 1, f"sent {rv['sent'][0]}; the Dock {rv['sent'][1]} tiles from its Town Center (looks within {rv['sent'][3]}), can launch {rv['sent'][2]}; every 25 s (boats, in the line, at work, Docks up) {rv['seen2']}")
    rule('the v165 tests met no error', not b5e, '; '.join(b5e))
    q4, q4e = await v164_calls(); qp, qt, qs, qi = q4['pad'], q4['tile'], q4['sun'], q4['ice']
    rule('the Map pad stands at the top right of the Start sheet (v164; Albert, Dec 10 15:29: "I\'d put them top right where there is a space"): its three tiles are in the right half of the screen, above Difficulty\'s row and level with the Normal and Daily switch\'s block, each a finger tall (v167: four tiles, Islands on a second row, still above Difficulty\'s; v187: five, Random first)', qp[0] == 5 and qp[1] is True and qp[2] < qp[3] and qp[6] <= qp[3] and abs(qp[2] - qp[4]) < 44 and qp[5] is True, f'tiles {qp[0]}, all in the right half {qp[1]}; their top {qp[2]}, Difficulty\'s {qp[3]}, the switch\'s {qp[4]}')
    rule('a train tile has no picture and carries the unit\'s numbers in its bottom row (v164; Albert, Dec 10 15:29: "remove the pics move all up and put it at the bottom"): every train tile on the Town Center\'s card has no picture and three lines that fit its box; the villager\'s numbers are its health, its damage a second and its reach as the game has them; with two in training the count takes the bottom row and the tile still fits; and the line of numbers of every unit a side can train is no wider than the tile', len(qt['T0']) >= 2 and all(t[1] == 0 and t[2] == 3 and t[3] is True and len(t[4]) == 3 for t in qt['T0']) and qt['T0'][0][4] == qt['want'] and qt['busy'][1] == 0 and '2' in qt['busy'][0] and qt['busy'][2] is True and qt['units'] >= 25 and qt['widest'][1] <= qt['inner'], f"tiles (unit, pictures, lines, fits, numbers) {qt['T0']}; the game's own for a villager {qt['want']}; in training: the count, lines of numbers, fits {qt['busy']}; {qt['units']} units, the widest line {qt['widest']} in a tile {qt['inner']} px wide inside")
    rule('a sun mark stands by the clock (v164; Albert, Dec 10 15:29: "Yes you were supposed to do the sun a while ago"): at noon a disc in the middle of the mark and high; in the evening a disc to the right of the middle and lower; in twilight no disc but half a one on the line; at night the moon; and the clock cell is never wider than its box', qs['noon'][3] is not None and abs(qs['noon'][3][0] - qs['mid']) < 1 and qs['eve'][3] is not None and qs['eve'][3][0] > qs['mid'] + 3 and qs['eve'][3][1] > qs['noon'][3][1] + 3 and qs['dusk'][3] is None and qs['dusk'][4] == 2 and not qs['dusk'][5] and qs['night'][5] is True and all(qs[k][2] == 2 and qs[k][6] is True for k in ('noon', 'eve', 'dusk', 'night')), f"(clock, sun's height, icons in the cell, disc at, paths, is the moon, fits) noon {qs['noon']}; evening {qs['eve']}; twilight {qs['dusk']}; night {qs['night']}")
    rule('ice over a place fished is walked like a farm (v164; Albert, Dec 10 15:29: "Walkable like a farm"; v169: fish are no longer laid in spots, so the place is a cast made on a lake): the cast\'s tile carries the mark an open building\'s does; a swordsman cannot step on it in open water and can once 12 cm of ice lies on it; a bush\'s tile still stops him', qi['shoals'] > 0 and qi['marked'] == qi['shoals'] and qi['before'] is False and qi['after'] == [True, True, True] and qi['bush'] == [1, False], f"shoals {qi['shoals']}, marked {qi['marked']}; on the shoal's tile before {qi['before']}, after (iced, bears him, walkable) {qi['after']}; a bush's tile (mark, walkable) {qi['bush']}")
    rule('the v164 tests met no error', not q4e, '; '.join(q4e))
    m3, m3e = await v163_maps(); mk = m3['kinds']
    rule('a match can be laid on three kinds of land (v163; Albert, Dec 8: maps to choose, Coast, Rivers, Plains, Random; D480): with no kind named the land is the first kind, Coast, exactly as it was; Rivers has at least half as much river water again and more rivers; Plains has under a third of the river water and fewer lake tiles; every kind seats the Town Centers in the same places', mk == ['coast', 'rivers', 'plains', 'islands'] and m3['plain'] == m3['coast'] and m3['rivers'][1] >= 1.5 * m3['coast'][1] and m3['rivers'][2] > m3['coast'][2] and m3['plains'][1] * 3 < m3['coast'][1] and m3['plains'][3] < m3['coast'][3] and m3['rivers'][4] == m3['coast'][4] == m3['plains'][4] == m3['islands'][4] and [m3[k][0] for k in mk] == mk, '; '.join(f"{k}: {m3[k][1]} river tiles, {m3[k][2]} rivers, {m3[k][3]} lake tiles" for k in mk))
    rule('Random draws the land by the seed, and the save keeps the kind (v163): over seeds 1 to 24 all three kinds are drawn and one seed draws the same kind twice; a game on Rivers, packed and opened after the board was laid as Coast, is on Rivers again with the same rivers and lakes', m3['random'] == ['coast,islands,plains,rivers', True] and m3['save'] == ['rivers', 'coast', True, 'rivers'], f"kinds drawn, the same twice: {m3['random']}; the save's kind, the board between, the same water after opening, the kind after: {m3['save']}")
    rule('the Map pad on the Start sheet (v163; v187: Random is a tile of its own, Albert, Dec 15, N677: "21. Yes"; E2976): five tiles, Random, Coast, Rivers, Plains, Islands, a finger tall and on the screen, Random alone lit; a tap on Rivers lights it alone and a second tap goes back to Random; with Coast lit a tap on Random lights Random alone; Start is still on the screen', [t[0] for t in m3['sheet'][0]] == ['Random', 'Coast', 'Rivers', 'Plains', 'Islands'] and all(t[2] >= 44 and t[3] for t in m3['sheet'][0]) and [t[1] for t in m3['sheet'][0]] == [True, False, False, False, False] and [t[1] for t in m3['sheet'][1]] == [False, False, True, False, False] and m3['sheet'][2] == 2 and m3['sheet'][3] == 0 and m3['sheet'][4] == 1 and [t[1] for t in m3['sheet'][5]] == [True, False, False, False, False] and m3['sheet'][6] == 0 and m3['start'][0] is True, f"tiles {m3['sheet'][0]}; after a tap on Rivers {m3['sheet'][1]}, the choice {m3['sheet'][2]}; after a second {m3['sheet'][3]}; Coast tapped {m3['sheet'][4]}, then Random {m3['sheet'][5]}, the choice {m3['sheet'][6]}; Start on screen and its height {m3['start']}")
    rule('the v163 tests met no error', not m3e, '; '.join(m3e))
    z2, z2e = await v162_strips(); zz, zr, zb = z2['zoom'], z2['refresh'], z2['B']
    rule('a zoom no longer paints the land, the woods and the fog whole in one frame (v162; Albert, Dec 8 19:55: frame rate is critical; before, about 200 ms in the one frame after a zoom on the test machine): nothing is painted while the pinch moves; once it settles each picture is painted in strips, one strip a frame and never two, none painted whole, all three at the new zoom with no job left; the frame they make is the frame a whole fresh painting makes', z2['pinch'] == [[0, 0, 0], [0, 0, 0]] and zz['whole'] == [0, 0, 0] and zz['bands'] == [zb, zb, zb] and max(zz['per']) == 1 and zz['jobs'] == [False, False, False] and zz['spare'] is False and zz['z'] == [True, True, True] and z2['differ'][0] * 1000 < z2['differ'][1], f"in the pinch: painted whole and strips {z2['pinch']}; settled: strips a frame {zz['per']}, painted whole {zz['whole']}, strips each {zz['bands']} (land, woods, fog); pixels that differ from a fresh painting {z2['differ'][0]} of {z2['differ'][1]}")
    rule('the land\'s ten-second repaint goes in strips too (v162; before, the land was painted whole every ten seconds): after its time has passed the land is painted in strips, one a frame, not whole, the woods and fog are left alone, and the frame is the frame a fresh painting makes', zr['whole'] == [0, 0, 0] and zr['bands'] == [zb, 0, 0] and max(zr['per']) == 1 and z2['differ2'] * 1000 < z2['differ'][1], f"strips a frame {zr['per']}, painted whole {zr['whole']}, strips each {zr['bands']}; pixels that differ {z2['differ2']}")
    rule('the v162 tests met no error', not z2e, '; '.join(z2e))
    r1, r1e = await v161_rivers(); rs = r1['bySize']
    rule('rivers are wider and have a bed (v161; Albert, Dec 8: "wider rivers", for boats; D479): the widest river is at least as far across as the 10 m war boat is long, its middle is deeper than the flat metre every river had, and river tiles at the edges can be waded', r1['widest'] >= 10 and r1['deepest'] > r1['flat'] and r1['waded'] > 0, f"{r1['rivers']} rivers, {r1['tiles']} tiles; the widest {r1['widest']} m across; deepest {r1['deepest']} m (before, {r1['flat']} m everywhere); {r1['waded']} tiles waded")
    rule('moving water holds no ice (v161; D350 flow, N634): in a frost without end no river tile whose current is the limit or more has ice or can be walked, unless it is a ford and waded, and every slower one has ice; a lake has no current and freezes as before', r1['fastest'] >= r1['limit'] and r1['hard'][0] > 0 and r1['hard'][1] == 0 and r1['hard'][2] > 0 and r1['hard'][3] == r1['hard'][2] and r1['lake'] == [0, True], f"fastest current {r1['fastest']} m/s against the limit {r1['limit']}; at or over it {r1['hard'][0]} tiles, with ice or walked {r1['hard'][1]}; under it {r1['hard'][2]}, with ice {r1['hard'][3]}; a lake's current and its onset as before: {r1['lake']}")
    rule('rivers freeze by size and from the banks inward (Albert, Dec 8: "Rivers freeze sure by size bigger no smaller yes"): after two freezing degree-days the river tiles with ice are shallower than those without; in the hardest frost the widest river keeps most of its centre line open and every river under 6 m across is frozen right over', r1['early'][0] > 0 and r1['early'][2] > 0 and r1['early'][1] < r1['early'][3] and len(rs) >= 2 and rs[-1][1] > 0.5 and any(w < 6 for w, _ in rs) and all(sh == 0 for w, sh in rs if w < 6), f"after two degree-days: {r1['early'][0]} tiles with ice, mean depth {r1['early'][1]} m; {r1['early'][2]} without, {r1['early'][3]} m; each river's width in m and the share of its centre line left open: {rs}")
    rule('the v161 tests met no error', not r1e, '; '.join(r1e))
    c0, c0e = await v160_coast(); cc, cs, ch = c0['corner'], c0['sides'], c0['homes']
    rule('the coast is rounded (v160; Albert, Dec 8 19:55: "water round the edges and not such squared off edges"): at each of the four corners a point that a square coast would leave on land is sea, and the middle of the quarter circle is land; between the homes the shore wanders by more than the old edge could', all(d < 0 for d in cc[0]) and cc[2] > 0 and all(d > 0 for d in cc[1]) and all(cs[1] < w <= cs[2] for w in cs[0]), f'depth at the four corner points {cc[0]} (on a square coast at least {cc[2]}), at the circles\' middles {cc[1]}; the shore\'s swing along each side {cs[0]} (the old edge could swing {cs[1]}, the new may {cs[2]})')
    rule('a home and its first stores stand where they stood (v160, D478): the same seed laid with a square coast puts every Town Center, and every find but the trees within the home ring of each of the four home sites, in the same place with the same amount (the trees do differ: the woods are laid from the whole coast)', ch[0] >= 2 and ch[1] is True and ch[2] > 0 and ch[2] == ch[3] and ch[4] is True, f'Town Centers {ch[0]}, in the same places {ch[1]}; finds near them {ch[2]} against {ch[3]}, the same {ch[4]}')
    rule('the v160 tests met no error', not c0e, '; '.join(c0e))
    h9, h9e = await v159_shadows()
    rule('a cast shadow is as wide as the thing that casts it (v159; Albert, Dec 9 21:58: "Note the thin shadows.. I don\'t think that was intended"): under a low sun the shadows of the finds on the home ground are as wide as their bodies, the widest at least a bush across, and none is wider than it is long', h9['wide'] >= 3 and h9['widest'] >= h9['bush'] * 0.8 and h9['longer'], f"{h9['ellipses']} shadows drawn, {h9['wide']} body-wide, the widest {h9['widest']} px half across (a bush {h9['bush']}); long ones longer than wide {h9['longer']}")
    rule('the v159 tests met no error', not h9e, '; '.join(h9e))
    z8, z8e = await v158_freeze()
    rule('a new picture is made without reading its pixels back (v158; Albert, Dec 9 21:55: "When I tapped a book to tech it froze each time"; the keyline of v153 read every new picture back, which a phone\'s graphics canvas does slowly): twenty figures and six buildings made at a new zoom are counted as made and read nothing back', z8['made'] >= 26 and z8['reads'] == 0, f"pictures made {z8['made']}, readings back {z8['reads']}")
    rule('nothing stands under the train tiles, so the bottom rows do not move (v158; Albert, Dec 9 21:57: "I don\'t want those rows on the bottom to move at all. I will find a different place for stats of units"; the strip of v151 is out): a tap on the town centre opens its card with train tiles and no strip', z8['train'] >= 1 and z8['strips'] == 0, f"train tiles {z8['train']}, strips {z8['strips']}")
    rule('the log counts pictures made and whole repaints (v158): a minute\'s frame row holds six numbers, the fifth the pictures made so far (v187: eight, with pictures made a second time and the store\'s fill)', z8['row'] == 8 and z8['madeLog'] >= 26 and z8['rep'] >= 1, f"row of {z8['row']}; pictures made {z8['madeLog']}; whole repaints {z8['rep']}")
    rule('the v158 tests met no error', not z8e, '; '.join(z8e))
    p7, p7e = await v157_pieces()
    rule('the grass has no lines of repeats (v157; Albert, Dec 9 20:25: "There should not be repeated pattern"): each grass tile is as tall on the screen as it is wide (it was a quarter as tall, so one dark blade came round again every few pixels down the screen and made a column), and holds its marks sixteen times over, each placed by the dice', all(abs(t[0] - t[1]) <= 2 and t[2] == t[3] * p7['grow'][0] * p7['grow'][1] for t in p7['tiles']) and len(p7['tiles']) == 3, f"tiles (wide, tall, marks, marks before): {p7['tiles']}")
    rule('the ground is painted from its square pieces (v157): the pieces in view are a small part of all of them, and the ground painted from them alone is the ground painted whole', p7['inView'] < p7['pieces'] and p7['differ'] * 500 < p7['px'] and p7['inked'] > p7['px'] / 2, f"{p7['inView']} pieces in view of {p7['pieces']}; pixels that differ {p7['differ']} of {p7['px']}")
    rule('the v157 tests met no error', not p7e, '; '.join(p7e))
    l6, l6e = await v156_light()
    rule('hillshade: the ground is lit from the upper left by each tile\'s own slope (v156; the elevation maps Albert sent Dec 9 18:49; the cartographer\'s hillshade, sun at 45 degrees in the north-west): the ground\'s picture holds both lit and shaded slopes', l6['lit'] >= 1 and l6['dark'] >= 1, f"groups of lit slopes {l6['lit']}, shaded {l6['dark']}")
    patch = lambda fo: bool(fo) and fo[0][3] > 20 and max(fo[0][:3]) < 90 and fo[1][3] == 0
    rule('a tree stands on a patch of forest floor (v156; Albert, Dec 9 18:51: "it looks like some trunks start on canopy\'s"; 18:54: the trunks stay, "they are detailed and pretty"; v193: the tree the game draws is his picture, and it carries the patch as the drawing does): beside the trunk\'s foot the tree\'s picture is dark and part see-through, and past the patch it is clear; so for the drawing that stands in until a picture is read, and for the summer picture of each of the twelve kinds; the felled tree, a log on the ground, has none', l6['pic'] and patch([l6['foot'], l6['off']]) and patch(l6['drawn']) and len(l6['kinds']) == 12 and all(patch(k) for k in l6['kinds']) and l6['lies'] is not None and l6['lies'][3] == 0, f"the tree drawn is a picture: {l6['pic']}, of {l6['read']} read; beside the foot {l6['foot']}, past the patch {l6['off']}; the drawing {l6['drawn']}; the twelve kinds, beside the foot: {[k and k[0] for k in l6['kinds']]}; beside the felled tree's foot {l6['lies']}")
    rule('golden light when the sun is low (v156; Albert, Dec 9 18:52: "the sky is a different color in the morning and maybe that\'s why the shadow looks off bc there is no other cue"): with the sun 10 degrees up there is golden light, at 40 degrees none, and none below the horizon', l6['gold'][0] > 0.3 and l6['gold'][1] == 0 and l6['gold'][2] == 0, f"golden share at 10, 40 and -5 degrees: {l6['gold']} (gone by {l6['alt']})")
    rule('the v156 tests met no error', not l6e, '; '.join(l6e))
    f5, f5e = await v155_flat()
    rule('the ground is drawn flat and keeps its heights (v155; Albert, Dec 8 20:19: "depth can just manifest as darker blue and not actual slopes"; 21:07: "Why can\'t different shades carry different heights?"): a point at the height of the land and one at the water\'s level under it land on the same screen row; the tiles still hold many different heights, land above and water below; a tap on a man standing on the land picks him', f5['lift'] == 0 and f5['same'] and f5['heights'] > 20 and f5['tall'] >= f5['land'] and f5['deep'] and f5['hitMan'], f"lift {f5['lift']}; same row {f5['same']}; different heights {f5['heights']}, highest {f5['tall']:.0f}, water below {f5['deep']}; tap picks the man {f5['hitMan']}")
    rule('edge lines run along the downhill side of every band of height, heaviest at the land\'s rim (v155; Albert, Dec 8 21:14: "I like the edge lines"): the ground\'s picture holds edge strokes in both weights', f5['edges'] >= 2 and f5['widths'] == [f5['thin'], f5['top']], f"{f5['edges']} groups of edge strokes, weights {f5['widths']}")
    rule('the v155 tests met no error', not f5e, '; '.join(f5e))
    s4, s4e = await v154_speed(); sl, sv, lg = s4['slide'], s4['save'], s4['log']
    rule('a kept picture slides and paints only the strip that came into view (v154; Albert, Dec 8 20:19: "Finding what\'s the biggest offender"; measured: land, woods and fog painted whole in one frame every 192 px of scrolling): over sixty steps of scrolling across a wood, land, woods and fog each slide at least twice and none is painted whole; no two slide in the same frame; the scrolled frame is the frame painted fresh to within one pixel: under 1% of its pixels have no like pixel within one pixel of them in the fresh frame (v193: a slid picture is laid on whole pixels and a fresh one is painted where the camera stands, up to half a pixel off; measured for v193, pixel for pixel: under the soft drawn trees 0.6% of the pixels differed, under the hard dark outlines of his tree pictures 2.8%, all of them along outlines and none in a patch five pixels across; so the count now allows the one pixel); a jump past the margin still paints all three whole', min(sl['slid']) >= 2 and sl['full'] == [0, 0, 0] and sl['same'] == 0 and sl['apart'] < sl['px'] / 100 and min(sl['jump']) >= 1, f"slid {sl['slid']} (land, woods, fog), painted whole {sl['full']}; frames where two slid together {sl['same']}; pixels with no like pixel within one pixel {sl['apart']} of {sl['px']} (pixel for pixel {sl['differ']} differ); painted whole after the jump {sl['jump']}")
    rule('the timed save waits for the finger to lift (v154): with a finger held on the map across a save beat no save is made; two seconds after it lifts, one is', sv[1] == sv[0] and sv[2] == sv[0] + 1, f"saves made: before {sv[0]}, across the beat with a finger down {sv[1]}, after the lift {sv[2]}")
    rule('the log carries each minute\'s frame averages (v154): the shared log names the columns, holds a row of numbers for the minute played (four in v154, six since v158, eight since v187) with at least one frame counted, and the picture\'s pixels to a screen point', lg['cols'] == 'string' and lg['rows'] >= 1 and lg['shape'] == 8 and lg['n'] >= 1 and lg['pixels'] > 0, f"{lg}")
    rule('the v154 tests met no error', not s4e, '; '.join(s4e))
    l3, l3e = await v153_look(); lt, ld = l3['trees'], l3['depth']
    rule('trees stand still (v153; Albert, Dec 8 20:52: "they flicker in place, disappear sometimes and come back. Mainly when you are walking through it"): with a dense wood on screen, a soldier put deep in it is drawn beneath the wood\'s picture, and putting him there, then moving him a few steps, changes under 2,000 pixels of a 520-pixel square each time (his own ring; about 41,000 before, the trees round him changing places)', lt['deep'][0] is True and max(lt['moved']) < 2000 and lt['trees'] > 500, f"drawn beneath the wood {lt['deep'][0]}; pixels changed {lt['moved']}; full-grown trees on the map {lt['trees']}")
    rule('depth: a keyline under what is solid, none under faint ground, light from the upper left (v153; Albert, Dec 8 20:52: "B."; 21:14: "they are odd shapes that don\'t make sense"): on a test picture the pixel beside a solid square is opaque ink, the square is lighter at its upper left than at its lower right, and a faint disc keeps its strength with nothing laid beside it; every outline pixel of a soldier is dark; on a House under a sixth of the solid picture is black, and its grey stone footing is there (since v188 the House is his picture; v190 tones it and lays a keyline round it, so the black is the line and what the contrast deepened, 14% of it, and the stone is measured as a share, 2% or more of the picture mid grey, where the drawn House was asked for 200 pixels: the toned stone is warmer and lighter and 3% of it still reads as grey)', ld['ringBySquare'][3] == 255 and max(ld['ringBySquare'][:3]) < 60 and sum(ld['squareLit'][:3]) > sum(ld['squareShaded'][:3]) + 30 and ld['byDisc'][3] == 0 and 60 <= ld['disc'][3] <= 95 and ld['edge'] > 50 and ld['dark'] >= 0.95 * ld['edge'] and ld['blob'] < ld['solid'] / 6 and ld['stone'] >= 0.02 * ld['solid'], f"beside the square {ld['ringBySquare']}; square lit {ld['squareLit']}, shaded {ld['squareShaded']}; beside the faint disc {ld['byDisc']}, the disc {ld['disc']}; soldier outline {ld['dark']} dark of {ld['edge']}; House: black {ld['blob']} of {ld['solid']} solid, grey stone {ld['stone']}")
    rule('the v153 tests met no error', not l3e, '; '.join(l3e))
    s9, s9e = await v194_sea(); sn, sm = s9['n'], s9['n']['map']; su, sd, sh, st, sc = s9['up'], s9['down'], s9['sheet'], s9['tapped'], s9['calm']
    rule('a rowed boat loses to a headwind and gains from a following one, and loses nothing in a calm (v194; QCX): in still air every boat rows at its own pace and the Ferry at its oars\' share; in a 10 m/s wind a war boat keeps under seven tenths rowed into it, its own pace with it on the beam, and gains before it; the slower fishing boat loses more', sn['calm'][:3] == [1, 1, 1] and abs(sn['calm'][3] - sn['book'][0]) < 0.002 and sn['row'][0] < 0.7 and abs(sn['row'][1] - 1) < 0.002 and 1.05 < sn['row'][2] < 1.5 and sn['row'][3] < sn['row'][0], f"calm (fishing boat, war boat into and before, Ferry) {sn['calm']}; 10 m/s (war boat into, abeam, before; fishing boat into) {sn['row']}")
    rule('the Ferry sails by the wind\'s strength and her course (v194; QCW; N644, N685, N686): at half the strong breeze she makes her average with the wind abeam or behind and what beating makes good straight into it; at the strong breeze twice her average, the same just either side of 60 degrees off the wind, and twice what beating makes good straight into it; a storm gives no more than twice, and a rowed boat is never driven backwards', sn['fair'][:2] == [1, 1] and abs(sn['fair'][2] - max(sn['book'][1], sn['fair'][2])) < 1e-9 and sn['fair'][2] >= sn['book'][1] and sn['top'][:2] == [2, 2] and abs(sn['top'][2] - sn['top'][3]) < 0.002 and abs(sn['top'][2] - 2 * sn['book'][1] / 0.5) < 0.01 and abs(sn['top'][4] - 2 * sn['book'][1]) < 0.002 and sn['gale'][0] == sn['book'][2] and sn['gale'][1] >= 0, f"at half the strong breeze (abeam, behind, into) {sn['fair']}; at the strong breeze (behind, abeam, just outside the eye, just inside, into) {sn['top']}; at 40 m/s (the Ferry before it, a war boat into it) {sn['gale']}")
    want = min(sn['book'][7] ** 0.5 * 5.112e-4 * 0.71 * 10 ** 1.23, 2.482e-2 * (0.71 * 10 ** 1.23) ** 2)
    rule('the waves stand as the manual has them, and take from a short boat most (v194; QCY; N687): a 10 m/s wind is 12.06 m/s as the waves feel it and raises on open water the height worked here from the formula; half a metre takes more from the fishing boat than from the Ferry, by their lengths; no sea takes more than the book\'s most; flat water takes nothing', abs(sn['ua'] - 0.71 * 10 ** 1.23) < 0.002 and abs(sn['open'] - want) < 0.002 and abs(sn['wave'][0] - (1 - sn['book'][4] * 0.5 / sn['book'][5])) < 0.002 and abs(sn['wave'][1] - (1 - sn['book'][4] * 0.5 / sn['book'][6])) < 0.002 and sn['wave'][0] < sn['wave'][1] and abs(sn['wave'][2] - (1 - sn['book'][3])) < 1e-9 and sn['wave'][3] == 1, f"the wind as the waves feel it {sn['ua']}; on open water {sn['open']} m against {want:.3f}; left of a pace by 0.5 m (fishing boat, Ferry) {sn['wave'][:2]}, by 9 m {sn['wave'][2]}, by none {sn['wave'][3]}")
    rule('land gives a lee, and the lee moves with the wind (v194; E3006): of the sea a boat can sail, with the wind from the left over a thousand tiles lie open to the whole sea and over a thousand in the lee of land with under 500 m of water behind them; over a thousand of those in the lee lie open when the wind turns; no land tile has any, and no lake has the open sea\'s', sm['open'] > 1000 and sm['lee'] > 1000 and sm['turned'] > 1000 and sm['land'] == 0 and sm['pond'] < sn['book'][7], f"{sm}")
    ok = s9['spot'] is not None and abs(s9['wind'][0] - 9) < 0.01 and s9['wind'][1] == 0
    rule('a war boat on open water is slower into the wind than before it, by what the wind and the waves leave (v194; E3008): with the breeze held at 9 m/s to the right in dry weather, rowed to the left it heads straight into the wind and makes its pace times the wind\'s part and the waves\'; rowed to the right, the same with the wind\'s part over 1; the first under two thirds of the second', ok and su[3] == -1 and sd[3] == 1 and abs(su[0] - su[4] * su[1] * su[2]) < 0.01 and abs(sd[0] - sd[4] * sd[1] * sd[2]) < 0.01 and sd[1] > 1.05 and su[1] < 0.8 and su[0] < sd[0] * 2 / 3 and su[7] < 0 < sd[7] and abs(su[7]) < abs(sd[7]), f"where {s9['spot']}; the wind at sea, the weather's wind, waves at the boat, waves on open water {s9['wind']}; into it (m/s, the wind's part, the waves', course, its pace, job, words, tiles gone in 12 s) {su}; before it {sd}")
    rule('his boat\'s words float over it (v194; E3011; Albert, Dec 13, N676, the floating words): rowed into the 9 m/s wind on open water it says Headwind and Rough water, in red; rowed before it, Fair wind, in green', ok and 'head-' in su[6] and 'rough-' in su[6] and 'fair+' in sd[6] and 'head-' not in sd[6], f"into it: {su[6]}; before it: {sd[6]}")
    cells = sh['cells']; tops = [c[3] for c in cells]; lefts = [c[4] for c in cells]; seaC = [c for c in cells if c[0] == 'sea']
    rule('the Weather sheet has a row for the sea and its cost, three costs to a row (v194; E3012; N620: every penalty shows how to avoid it, overcome it and master it): the sea\'s row gives the wind with its arrow and the waves; there are seven costs, the first three on one line, the next three on the next, the seventh under the first, every one inside the sheet with its words fitting; the sea\'s is marked as costing and shows a share under 100%; tapped, the sheet says what it is and names the lee of land', any(r.startswith('At sea: → 32 km/h, waves') for r in sh['rows']) and len(cells) == 7 and len(set(tops[:3])) == 1 and len(set(tops[3:6])) == 1 and tops[0] < tops[3] < tops[6] and lefts[6] == lefts[0] == lefts[3] and all(c[6] for c in cells) and len(seaC) == 1 and seaC[0][1] is True and seaC[0][2].startswith('At sea') and seaC[0][2].endswith('%') and 'lee of land' in st['text'] and 'War boat keeps' in st['text'], f"rows {sh['rows']}; costs (key, costing, words, top, left, width, fits) {cells}")
    cc = [c for c in sc['cells'] if c[0] == 'sea']
    rule('in a calm the sea costs nothing (v194): the breeze let drop, the sea\'s row says Calm, its cost is not marked and says at full, a war boat keeps its whole pace, and the other six costs stand where they stood', any(r == 'At sea: Calm' for r in sc['rows']) and len(cc) == 1 and cc[0][1] is False and s9['still'] == [0, [1, 1]] and [c[3:5] for c in sc['cells']] == [c[3:5] for c in cells], f"rows {sc['rows']}; the sea's cost {cc}; the wind at sea and what it leaves the boat {s9['still']}")
    rule('the v194 tests met no error', not s9e, '; '.join(s9e))
    rule('no test met an error it was not looking for (a failing step is guarded now, so an error no longer stops a test by itself)', not run.LEFT, f'{len(run.LEFT)}: ' + ' | '.join(run.LEFT[:3]) if run.LEFT else '')
    kept = json.loads(KEPT.read_text()) if KEPT.exists() else {}
    d = await deep() if '--deep' in sys.argv else None
    if '--accept' in sys.argv or not kept:
        KEPT.write_text(json.dumps({'seed': SEED, 'minutes': MINUTES, 'match': a, 'deep': d or kept.get('deep')}) + '\n'); print(f'note  match {a} kept' + (f', deep {d}' if d else ''))
        return
    same = a == kept['match'] and (d is None or d == kept.get('deep'))
    detail = f"{a} against kept {kept['match']}" + (f"; deep {d} against {kept.get('deep')}" if d else '')
    if '--same-play' in sys.argv: rule('plays exactly as the kept match' + ('es' if d else ''), same, detail)
    else: print('note  ' + ('plays exactly as kept' if same else 'plays differently from kept: ' + detail))

check_rules()
check_books()
asyncio.run(check_game())
print('\nPASS' if not fails else f'\nFAIL: {len(fails)} rule(s)')
sys.exit(1 if fails else 0)
