# The working kit (Claude's helper scripts, saved Dec 19 so the next session has them)

Paths in them assume the repo at /home/claude/first-keep and this folder at /home/claude/kit: copy this folder to /home/claude/kit, or set FK_REPO where a script reads it.

- rules.py "first line's words" "last line's words" — runs only those lines of tools/check.py's game rules (the tests they call and their rules). FK_REPO picks the repo copy.
- boot.py — opens the page once and prints any error (a quick smoke test).
- merge3.py FILE BASE OURS THEIRS — a three-way merge of one book, entry by entry ("Xnnn": {...} lines).
- mergebranch.py BRANCH BASE "description" — brings a helper's branch onto the main line (books by merge3, RULINGS/LIST keep both, the checker three ways, code conflicts stop), writes tools/build.txt and runs static.py and scope.py.
- keepboth.py FILE — resolves git conflict blocks by keeping ours then theirs (for appended lists only).
- scan.py, ev.py, shot.py, lab.py, runtest.py, snapcheck.sh — older probes: scan a file's statements, evaluate in a game page, take a screenshot, run a game in the lab, run one test, check the publishing copy.
- yield.sh — lowers every browser not under tools/publish.py to nice 19 every 5 s (Chromium renderers ignore the parent's nice).
- fish.py REPO — runs v165_boats and prints the fishing round (shoal -1 = the cast shoal was lost); fishlog.py REPO logs every boatTo and WAR.order on the boat (for the load-dependent fishing failure).
- call.py 'expression' — evaluates one Python expression inside the checker (for example "await courage('normal')"), to run one test and print what it returns.
- pin.py — sets each walking and carrying frame's anchor so the body stands where the standing frame's body stands (Dec 20, his head pop); boats stay on their hull. Rewrites books/art.js in place; the checker's rule 'the walk keeps one body line' uses the same measure.
