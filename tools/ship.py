# The page a phone gets: the scripts and fonts stitched into one index.html, so a phone can never run a new page beside an old book.
# Books lose what only people read (cite, law, unit, subject, and name where the name is a description). The source stays split and whole.
# The pictures are not in the page (Albert, Dec 23 2026, N852; E3624): the Pictures book and each unit's look are written beside the build's folder, in OUT/../looks,
# each under a name made from what it holds (NAME.HASH.js), and the page names those files. The same pictures are then one file for every build: the site keeps them once
# (a published site may be no larger than 1 GB, N853) and so does the phone (sw.js). A name never changes what it gives, so a page still cannot run beside an old book.
#   python3 tools/ship.py OUT    write the page, sw.js and the manifest into the folder OUT, and the pictures into OUT/../looks
import hashlib, json, pathlib, re, shutil, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOWN = {'tech', 'shells'}   # books whose "name" the game shows on screen

def book(text):
    m = re.search(r'BOOK\("(\w+)",\s*(\{.*\})\);?\s*$', text, re.S)
    name, entries = m.group(1), json.loads(m.group(2))
    for e in entries.values():
        for k in ('cite', 'law', 'unit', 'subject') + (() if name in SHOWN else ('name',)): e.pop(k, None)
    return f'BOOK("{name}",{json.dumps(entries, ensure_ascii=False, separators=(",", ":"))});'

def stamp():
    import subprocess
    return subprocess.run(['git', 'log', '-1', '--format=%h %cd: %s', '--date=format:%b %d %H:%M'], cwd=ROOT, capture_output=True, text=True).stdout.strip()

SHARED = 'looks'   # the folder beside the builds' folders that holds the pictures every build shares

def shared(out, name, text):
    """Writes a file every build shares into OUT/../looks under a name made from what it holds, unless it is there already; gives its address as the page names it."""
    d = pathlib.Path(out).parent / SHARED; d.mkdir(parents=True, exist_ok=True)
    f = d / f'{name}.{hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]}.js'
    if not f.exists(): f.write_text(text, encoding='utf-8')
    return f'../{SHARED}/{f.name}'

def page(out):
    p = (ROOT / 'index.html').read_text(encoding='utf-8'); art = []
    def js(m):
        src = (ROOT / m.group(1)).read_text(encoding='utf-8')
        if m.group(1) == 'books/art.js': art.append(shared(out, 'art', book(src))); return f'<script src="{art[0]}"></script>'
        if m.group(1).startswith('books/'): src = book(src)
        return '<script>' + src.replace('</script', '<\\/script') + '</script>'
    p = re.sub(r'<script src="([\w/.-]+\.js)"></script>', js, p)
    p = p.replace('<link rel="stylesheet" href="fonts.css">', '<style>' + (ROOT / 'fonts.css').read_text(encoding='utf-8') + '</style>')
    assert len(art) == 1 and p.count('<script src=') == 1 and 'href="fonts.css"' not in p
    looks = {f.stem: shared(out, f.stem, book(f.read_text(encoding='utf-8'))) for f in sorted((ROOT / 'books' / 'looks').glob('*.js'))}
    return p.replace('<script>', f'<script>window.BUILD = {json.dumps(stamp())}; window.ART = {json.dumps(art[0])}; window.LOOKS = {json.dumps(looks, separators=(",", ":"))};</script><script>', 1)

def ship(out):
    out = pathlib.Path(out); out.mkdir(parents=True, exist_ok=True)
    (out / 'index.html').write_text(page(out), encoding='utf-8')
    for f in ('sw.js', 'manifest.webmanifest'): shutil.copy(ROOT / f, out / f)
    return (out / 'index.html').stat().st_size

def door(to):
    # fresh/ itself: a page that sends the phone on to the newest build's own folder (Albert, Nov 22 21:03); it keeps no game of its own
    return f'<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="refresh" content="0; url={to}"><title>First Keep</title><script>location.replace({json.dumps(to)} + location.hash)</script><a href="{to}">First Keep</a>'

if __name__ == '__main__': print(f'{ship(sys.argv[1]):,} bytes')
