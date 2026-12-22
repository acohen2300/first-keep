# The game rules of check.py, run test by test (Albert, Dec 22 2026 12:58, N835: "1. Yes. 2. Yes." to remembering what passed,
# running two halves at once, and a fast gate to publish with the whole check nightly).
# A block is one test and the rules that read it: the statements of check_game from one awaited test to the next.
#   remembered  a block that passed is kept under a key made of every file of the game, the block's own text, the text of everything
#               in check.py it calls or names, and the keys of the blocks whose answers it reads. Change any of those and it runs
#               again. A block that failed, or left an error behind, is never kept: it runs again next time.
#   two halves  the blocks that must run are taken by two workers, each the next one free; a block that fails beside another is
#               run again alone before it counts.
#   --fast      the fast gate: only the tests named in tools/gate.txt, the tests whose text has never yet passed, those named by
#               --touch=a,b, and one deep match are run; the rest is left to the nightly whole check, and the check says so.
#   --one       remembered, but one at a time.          --serial (in check.py)  the old way, straight through, nothing remembered.
# The store is kept beside the repository (../.fk-check, or FK_CHECK_CACHE), never in it.
import ast, asyncio, hashlib, json, os, pathlib, subprocess, sys, time

MEMORY = 1    # raise by one whenever this file changes what a block does or keeps: everything remembered is then forgotten
WORKERS = 2
LONG = 180    # seconds: a test that took this long last time is started first
FLAGS = ('--deep', '--fast')
OUTSIDE = {'.git', 'docs', 'node_modules', '__pycache__'}
NOT_GAME = {'tools/check.py', 'tools/blocks.py', 'tools/build.txt', 'tools/kept.json', 'tools/gate.txt', 'tools/publish.py'}
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
COMPS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
STORE = None


def store(root):
    return pathlib.Path(os.environ.get('FK_CHECK_CACHE') or root.parent / '.fk-check')


def game_hash(root):
    """Every file of the game and of the tools that play it, by content: the books, the code, the pictures, the runner."""
    h = hashlib.sha256()
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in OUTSIDE)
        for n in sorted(names):
            p = pathlib.Path(d) / n; rel = p.relative_to(root).as_posix()
            if rel in NOT_GAME or n.endswith(('.md', '.pyc')): continue
            h.update(rel.encode()); h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def _args(a):
    return {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs + ([a.vararg] if a.vararg else []) + ([a.kwarg] if a.kwarg else [])}


def _scan(node, bound, loads, stores, top):
    """The names a statement reads from outside itself and the names it may leave behind; a lambda's, a comprehension's and an inner function's own names are neither."""
    if isinstance(node, ast.Lambda):
        for d in node.args.defaults + [x for x in node.args.kw_defaults if x]: _scan(d, bound, loads, stores, top)
        _scan(node.body, bound | _args(node.args), loads, stores, False)
    elif isinstance(node, COMPS):
        inner = set(bound)
        for g in node.generators:
            _scan(g.iter, inner, loads, stores, False); inner |= {x.id for x in ast.walk(g.target) if isinstance(x, ast.Name)}
            for c in g.ifs: _scan(c, inner, loads, stores, False)
        for part in ([node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]): _scan(part, inner, loads, stores, False)
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if top: stores.add(node.name)
        inner = bound | _args(node.args) | {x.id for s in node.body for x in ast.walk(s) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
        for x in node.body: _scan(x, inner, loads, stores, False)
    elif isinstance(node, ast.Name):
        if isinstance(node.ctx, ast.Load):
            if node.id not in bound: loads.add(node.id)
        elif top: stores.add(node.id)
    elif isinstance(node, ast.alias):
        if top: stores.add((node.asname or node.name).split('.')[0])
    else:
        for c in ast.iter_child_nodes(node): _scan(c, bound, loads, stores, top)


def _reads(stmts):
    """(names read before this run of statements has surely stored them, names it may store, every name it reads).
    Only a plain statement at the block's own level surely stores; what an if or a loop stores is not counted on."""
    first, sure, stores, loads = set(), set(), set(), set()
    for s in stmts:
        L, S = set(), set(); _scan(s, set(), L, S, True); head = set()
        if isinstance(s, (ast.For, ast.AsyncFor)): head = {x.id for x in ast.walk(s.target) if isinstance(x, ast.Name)}
        if isinstance(s, (ast.With, ast.AsyncWith)): head = {x.id for i in s.items if i.optional_vars for x in ast.walk(i.optional_vars) if isinstance(x, ast.Name)}
        first |= L - sure - head; loads |= L; stores |= S
        if isinstance(s, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Import, ast.ImportFrom) + DEFS): sure |= S
        elif isinstance(s, (ast.With, ast.AsyncWith)): sure |= head
    return first, stores, loads


def _awaits(node):
    return any(isinstance(x, ast.Await) for x in ast.walk(node))


def _live(node):
    """A statement that must run every time, in the main run: it reads the errors every test left, the flags, or the kept match."""
    return any((isinstance(x, ast.Attribute) and x.attr == 'LEFT') or (isinstance(x, ast.Name) and x.id in ('sys', 'KEPT') and not _awaits(node)) for x in ast.walk(node))


def _called(node):
    for x in ast.walk(node):
        if isinstance(x, ast.Await) and isinstance(x.value, ast.Call) and isinstance(x.value.func, ast.Name): return x.value.func.id
    return None


def _sha(*parts):
    return hashlib.sha256('\x1f'.join(parts).encode()).hexdigest()


class Plan:
    def __init__(self, src, root, argv):
        tree = ast.parse(src); lines = src.splitlines(keepends=True)
        text = lambda n: ''.join(lines[min([n.lineno] + [d.lineno for d in getattr(n, 'decorator_list', [])]) - 1:n.end_lineno])
        defs, said, loose = {}, {}, []
        for n in tree.body:
            if isinstance(n, DEFS): defs[n.name] = n
            elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                for name in {x.id for x in ast.walk(n) if isinstance(x, ast.Name)}: said.setdefault(name, []).append(n)
            elif not isinstance(n, (ast.Import, ast.ImportFrom)): loose.append(text(n))
        known = (set(defs) | set(said)) - {'check_game', 'rule', 'fails'}; memo = {}
        def info(name):
            if name not in memo:
                nodes = ([defs[name]] if name in defs else []) + said.get(name, [])
                memo[name] = ('\n'.join(text(n) for n in nodes), {x.id for n in nodes for x in ast.walk(n) if isinstance(x, ast.Name)} & known)
            return memo[name]
        def closure(names):
            out, todo = set(), [n for n in names if n in known]
            while todo:
                n = todo.pop()
                if n not in out: out.add(n); todo += [m for m in info(n)[1] if m not in out]
            return out
        try: import playwright; pw = getattr(playwright, '__version__', '')
        except Exception: pw = ''
        self.game = game_hash(root)
        body = defs['check_game'].body; starts = [i for i, s in enumerate(body) if _awaits(s) or _live(s)]
        self.prelude = body[:starts[0]]; self.blocks = []; owner = {name: -1 for name in _reads(self.prelude)[1]}
        base = _sha(str(MEMORY), self.game, text(defs['rule']), *loose, *[text(s) for s in self.prelude], sys.version, pw); flags = ','.join(f for f in FLAGS if f in argv)
        for n, i in enumerate(starts):
            stmts = body[i:starts[n + 1] if n + 1 < len(starts) else len(body)]; first, stores, loads = _reads(stmts)
            live = not _awaits(stmts[0])
            b = {'i': n, 'body': stmts, 'name': _called(stmts[0]) or 'live', 'live': live, 'stores': stores, 'loads': loads, 'line': stmts[0].lineno,
                 'needs': {name: owner[name] for name in first if name in owner}}
            if any(j >= 0 and self.blocks[j]['live'] for j in b['needs'].values()): b['live'] = True   # it reads what is never remembered
            if not b['live']:
                near = closure(loads); reads_flags = 'sys' in loads or any('sys.argv' in info(k)[0] for k in near)
                b['test'] = _sha(''.join(text(s) for s in stmts), *[info(k)[0] for k in sorted(near)])
                b['key'] = _sha(base, flags if reads_flags else '', b['test'], *[f"{name}={self.blocks[j]['key']}" for name, j in sorted(b['needs'].items())])
            for name in stores: owner[name] = n
            self.blocks.append(b)


def _file(key):
    return STORE / 'blocks' / key[:2] / (key + '.json')


def _get(key):
    try: return json.loads(_file(key).read_text())
    except Exception: return None


def _put(key, entry):
    p = _file(key); p.parent.mkdir(parents=True, exist_ok=True); t = p.with_suffix(f'.{os.getpid()}.tmp')
    t.write_text(json.dumps(entry)); t.replace(p)


def _drop(key):
    _file(key).unlink(missing_ok=True)


def good(e):
    return bool(e) and all(ok for _, ok, _ in e['rules']) and not e['left']


def _keeps(v):
    try: return json.loads(json.dumps(v)) == v   # a tuple, a set or a number for a key does not come back as it went in: not kept
    except Exception: return False


def prepare(G, argv):
    if '--fast' in argv: G['DEEP'] = G['DEEP'][:1]   # the fast gate plays one deep match, the first


class Runner:
    def __init__(self, G, plan, claims=None):
        self.G, self.plan, self.claims, self.V = G, plan, claims, {}

    async def run(self, stmts, label):
        loads = sorted(n for n in _reads(stmts)[2] if n in self.V)
        fn = ast.parse('async def __blk(__V):\n' + ''.join(f'    {n} = __V[{n!r}]\n' for n in loads) + '    pass\n')
        fn.body[0].body = fn.body[0].body[:-1] + list(stmts) + ast.parse('return locals()').body
        ast.fix_missing_locations(fn); ns = {}
        exec(compile(fn, f'check.py ({label})', 'exec'), self.G, ns)
        out = await ns['__blk'](self.V)   # None: the statements ended the check themselves (a return)
        return out if out is None else {k: v for k, v in out.items() if k != '__V'}

    def claim(self, b, take=False):
        if not self.claims: return True
        p = pathlib.Path(self.claims) / b['key']
        try:
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | (0 if take else os.O_EXCL)); os.write(fd, str(os.getpid()).encode()); os.close(fd); return True
        except FileExistsError: return False

    def held(self, b):
        """Is another worker, still alive, running this block now?"""
        try: pid = int((pathlib.Path(self.claims) / b['key']).read_text() or 0)
        except Exception: return False
        if pid == os.getpid(): return False
        try: os.kill(pid, 0); return True
        except Exception: return False

    async def have(self, b):
        """What is kept of a block; run here if nobody else is running it."""
        while True:
            e = _get(b['key'])
            if e: return e
            if self.claim(b) or not self.held(b): self.claim(b, take=True); return await self.block(b)
            await asyncio.sleep(2)

    async def ensure(self, b):
        """Every answer of an earlier block that this one reads is at hand: remembered, or that block is run again here."""
        for name, j in sorted(b['needs'].items()):
            if name in self.V or j < 0: continue
            d = self.plan.blocks[j]
            if d['live']: continue
            e = await self.have(d)
            if name in e['vars']: self.V.update(e['vars'])
            elif name not in self.V: await self.block(d)

    async def block(self, b):
        """Runs one test and its rules; keeps and returns what came of it."""
        await self.ensure(b)
        rn, G = self.G['run'], self.G; rules, notes, left0, real, t0 = [], [], len(rn.LEFT), G['rule'], time.time()
        G['rule'] = lambda name, ok, detail='': rules.append([name, bool(ok), str(detail)])
        G['print'] = lambda *a, **k: notes.append(' '.join(str(x) for x in a))
        try: out = await self.run(b['body'], b['name']) or {}
        except Exception as x: out = {}; rules.append([f"the test {b['name']} (line {b['line']}) ran to its end", False, f'{type(x).__name__}: {str(x)[:600]}'])
        finally: G['rule'] = real; del G['print']
        self.V.update(out)
        e = {'name': b['name'], 'rules': rules, 'notes': notes, 'vars': {k: v for k, v in out.items() if k in b['stores'] and _keeps(v)}, 'left': [str(x) for x in rn.LEFT[left0:]],
             'secs': round(time.time() - t0, 1), 'par': bool(self.claims), 'game': self.plan.game, 'at': time.strftime('%Y-%m-%d %H:%M:%S')}
        del rn.LEFT[left0:]; _put(b['key'], e)
        return e


def worker(G, src, root, argv, spec):
    global STORE
    STORE = store(root); prepare(G, argv); plan = Plan(src, root, argv); spec = json.loads(pathlib.Path(spec).read_text()); r = Runner(G, plan, claims=spec['claims'])
    async def go():
        if plan.prelude: r.V.update(await r.run(plan.prelude, 'prelude') or {})
        for i in spec['blocks']:
            b = plan.blocks[i]
            if _get(b['key']) or not r.claim(b): continue
            e = await r.block(b); print(f"{time.strftime('%H:%M:%S')} {b['name']} {e['secs']}s {'ok' if good(e) else 'FAIL'}", flush=True)
    asyncio.run(go())


def main(G, src, root, argv):
    global STORE
    STORE = store(root); prepare(G, argv); plan = Plan(src, root, argv); fast = '--fast' in argv; rule, rn = G['rule'], G['run']; t0 = time.time()
    try: seen = set(json.loads((STORE / 'seen.json').read_text()))
    except Exception: seen = set()
    tests = [b for b in plan.blocks if not b['live']]
    for b in tests:
        if not good(_get(b['key'])): _drop(b['key'])   # what failed is never taken on trust
    want = set(b['i'] for b in tests)
    if fast:
        gate = set((root / 'tools' / 'gate.txt').read_text().split()) if (root / 'tools' / 'gate.txt').exists() else set()
        touch = set(sum([a.split('=', 1)[1].split(',') for a in argv if a.startswith('--touch=')], []))
        wrong = touch - {b['name'] for b in tests}
        if wrong: rule('every test named by --touch is a test of the check', False, ', '.join(sorted(wrong)))
        want = {b['i'] for b in tests if b['name'] in gate | touch or b['test'] not in seen or b['name'] == 'deep' or _get(b['key'])}
        todo = list(want)
        while todo:   # what a wanted test reads from another is wanted too
            for j in plan.blocks[todo.pop()]['needs'].values():
                if j >= 0 and not plan.blocks[j]['live'] and j not in want: want.add(j); todo.append(j)
    miss = [b['i'] for b in tests if b['i'] in want and not _get(b['key'])]; procs = []
    if len(miss) > 1 and '--one' not in argv:
        claims = STORE / 'claims' / f'{int(time.time())}-{os.getpid()}'; claims.mkdir(parents=True, exist_ok=True); (STORE / 'logs').mkdir(parents=True, exist_ok=True)
        try: took = json.loads((STORE / 'times.json').read_text())
        except Exception: took = {}
        first = sorted((i for i in miss if took.get(plan.blocks[i]['name'], 0) >= LONG), key=lambda i: -took[plan.blocks[i]['name']])   # the long ones first, so neither half ends alone on one
        (claims / 'spec.json').write_text(json.dumps({'blocks': first + [i for i in miss if i not in first], 'claims': str(claims)}))
        for n in range(WORKERS):
            procs.append(subprocess.Popen([sys.executable, 'check.py', f"--worker={claims / 'spec.json'}"] + [a for a in argv if a in FLAGS], cwd=root / 'tools', stdout=open(STORE / 'logs' / f'half{n}.log', 'a'), stderr=subprocess.STDOUT))
        print(f"note  {len(miss)} of {len(tests)} tests to run, in two halves at once; {len(want) - len(miss)} remembered" + (f"; {len(tests) - len(want)} left to the nightly whole check" if fast else ''), flush=True)
    r = Runner(G, plan); ran, kept_n, alone, passed = 0, 0, [], set(seen)
    async def idle():
        while any(p.poll() is None for p in procs): await asyncio.sleep(1)
    async def go():
        nonlocal ran, kept_n
        if plan.prelude: r.V.update(await r.run(plan.prelude, 'prelude') or {})
        for b in plan.blocks:
            if b['live']:
                await r.ensure(b)
                if _awaits(b['body'][0]): await idle()
                if fast: r.V['d'] = None   # one deep match is not the kept three: the kept ones stand
                out = await r.run(b['body'], 'live')
                if out is None: break
                r.V.update(out); continue
            if b['i'] not in want: continue
            e = _get(b['key']); fresh = b['i'] in miss
            while e is None and any(p.poll() is None for p in procs): await asyncio.sleep(1); e = _get(b['key'])
            e = e or _get(b['key'])
            if not good(e):
                await idle(); was = e; e = await r.block(b); fresh = True
                if was and good(e): alone.append(b['name'])
            else: r.V.update(e['vars'])
            ran += fresh; kept_n += not fresh
            for n in e['notes']: print(n)
            for name, ok, detail in e['rules']: rule(name, ok, detail)
            rn.LEFT.extend(e['left']); sys.stdout.flush()
            if good(e): passed.add(b['test'])
            else: _drop(b['key'])
    asyncio.run(go())
    for p in procs:
        if p.wait(): print(f'note  a half stopped early (code {p.returncode}); its tests were run here instead: see {STORE / "logs"}')
    STORE.mkdir(parents=True, exist_ok=True); (STORE / 'seen.json').write_text(json.dumps(sorted(passed)))
    try: took = json.loads((STORE / 'times.json').read_text())
    except Exception: took = {}
    for b in tests:
        e = _get(b['key'])
        if e: took[b['name']] = max(e['secs'], took.get(b['name'], 0) if b['name'] == 'play' else 0)
    (STORE / 'times.json').write_text(json.dumps(took))
    if alone: print('note  failed beside another test and passed alone: ' + ', '.join(alone))
    print(f"note  the game rules: {ran} tests run, {kept_n} remembered" + (f", {len(tests) - len(want)} not run (fast gate: the nightly whole check runs them)" if fast else '') + f"; {round(time.time() - t0)} s")


def run(G, file, root, argv):
    """All of check.py's work, from its one last call: a half's share if this is a half, else the code and book rules and then the game rules."""
    src = pathlib.Path(file).read_text(encoding='utf-8'); spec = next((x.split('=', 1)[1] for x in argv if x.startswith('--worker=')), None)
    if spec: worker(G, src, root, argv, spec); sys.exit(0)
    G['check_rules'](); G['check_books']()
    if '--serial' in argv: asyncio.run(G['check_game']())
    else: main(G, src, root, argv)
