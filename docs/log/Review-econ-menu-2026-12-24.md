# Review: econ.js and menu.js (logic, grammar, cohesion, performance)

Read-only review of /home/claude/fk-snow, Dec 24. Nothing was run: every cost below is counted from the code, not measured.

## Summary

- 41 findings by their first kind: PERF 17, BUG 15, GRAMMAR 3, WORDS 2, COPY 2, DEAD 1, FAIR 1. Section A is the performance that could explain today; B the logic errors; C lesser performance; D the rest.
- econ.js was read in full, in order (775 lines). menu.js was read in full from line 42 to the end; lines 20 to 41 are the style sheet and were only skimmed.
- Top five by harm to the player:
  1. M1: a villager's search that finds nothing is the most expensive search there is, and a computer runs it up to about 30 times per stuck villager per turn. Fits the rules average going from 10 to 15 ms up to 23, 39 and 40 ms in minutes 72 to 74, when the computers' idle and waiting villagers went from 2 to 4 up to 13 and 14.
  2. M2: every unmanned bridge piece gets its own builder (the bridge's crew of 4 is not kept), and each call weighs every busy villager against every thing on the map, trees included. His log shows 9 to 34 of red's villagers and up to 75 of white's on "build" while the bridges were laid.
  3. M3: the log cannot tell rules from save from screen. The save (2.27 MB) is packed inside the rules step, the screen's markup is built inside it four times a second, and the save column of slowParts is zeroed before it is read, so it is always 0.
  4. M10 and M11: research never checks the line's length (its own comment says it does), so it can fill a building's line; then Train says "That line is full" and Age Up does nothing and says nothing.
  5. M12: one villager who cannot walk to a find bars that find for his whole side for 60 seconds, one find a tick.
- M4 is the best lead for the 0.2 to 0.6 s hitches that are in neither rules nor drawing: taps are not timed at all, and in his log those minutes are the ones with box picks and orders.
- What I could not settle by reading: which of M1, M2 and the save in M3 made the 0.5 to 0.75 s single frames. M3's fix (two lines) would make the next log say.

How to read an entry: kind; file, function, a snippet to search for; what it does; what it should do; how it shows; smallest fix; confidence (high: traced and sure of the code path; medium; low).

---

## A. Performance, most likely tied to today's freezes

### M1. PERF. A search that fails weighs every find one by one
- econ.js `bestFind`, `forage`, `woodFor`. Snippet: `if (ub <= top) break; const R = forage(u, t, b); if (R > top) [best, top] = [t, R];`
- Does: candidates are sorted by an upper bound, then each is weighed exactly until none can beat the best. A find whose walk home has no path weighs 0, so `top` stays 0 and the loop never stops: every candidate is weighed exactly. The exact weighing calls `FK.spotFor` first (`const s = !low && t.kind !== 'bld' && FK.spotFor(u, t)`), and that asks, for each of about 10 standing spots, whether any of the 700 units stands near it (`vacant` in index.html: `units.some`). About 7,000 distance sums per candidate.
- How many candidates: with no `from` point (toJob, the Steward, a computer's `move`, All clear, the rally) every find of that yield on the whole map is a candidate (`!from ||`). For wood, `woodFor` doubles its circle until it holds one tree (`R += R; out = woodBy(u.bx, u.by, R)`), six passes at most, each a pass over every thing, and then every tree in that last circle is a candidate. On Islands, a side whose own island is cut out gets the next island's trees, hundreds to thousands, none reachable.
- Then `FK.dropFor` runs for each call that does not pass a drop (M5), and for food a shore scan (`shoreFor`).
- Who repeats it: ai.js line 152, a computer's idle villager: `order.find((r) => ECON.bestFind(v, r)) || Y.slice().sort((a, b) => by(b) - by(a)).find(by)`. When nothing is found the sort calls `by` (a bestFind) twice a comparison: about 30 failed searches per stuck villager per turn (every 2 s on his level), one villager per slice, 4 slices a step.
- Should: E221 says finds are "walked (wayLen) best first until none can beat the best". When none can be reached the rule has no end. A find in another walking region can be dropped before any weighing (one array read of `FK.regions()`), and one that weighs 0 for want of a path should get the no-path mark the search already honours (`barOf`, D137).
- Shows as: the rules average a frame was 10 to 15 ms in minutes 67 to 71, then 23, 39 and 40 ms in minutes 72 to 74. The computers' idle plus waiting villagers (rows' `jobs`) were 2 to 4 at each minute's end up to 71:00, then 13 at 72:00 and 14 at 73:00. Red's wood store stayed under 200 from minute 56 on, with 5 to 17 of its villagers on wood.
- Smallest fix: in `bestFind`, before `barOf`, skip a find whose region is not the villager's; in the exact loop, when `forage` returns 0 because the way is Infinity, set `t.noPath` so it is barred for D137. In ai.js, do not sort when `order.find` already failed for every yield.
- Confidence: high on the code path and that it is costly; medium that it is today's main cause.

### M2. PERF, BUG. One builder for every unmanned bridge piece
- econ.js `autoBuilder`, `byNow`, `sites`, `wallish`; ai.js `thinking`. Snippets: `if (wallish(t) && wallsBusy(side)) return;` and ai.js `if (!up(b) && !ECON.wallish(b) && !vs.some((u) => u.target === b)) ECON.autoBuilder(side, b);`
- Does: every 3 s (D.ai.turn.site) a computer calls `autoBuilder` for each unfinished building that is not wall or gate and that no villager has as target. A Bridge (BW5) has the tick Span, not Line, so `wallish` is false and each of 44 pieces counts. The crew cap (`wallsBusy`, D203 crew 2) is only for wallish; `sites()` (every 2 s, every side, his too) has the same test. With no idle villager, `autoBuilder` calls `byNow(busy)`, which calls `forageNow` for every busy villager, each a `FK.dropFor` over all things (M5) plus a `forage`.
- Should: E3046: "a crew of its nearest villagers who are not already building is given the pieces in order, and a new crew is found only when nobody is at work on the bridge, so it does not pull its gatherers back and forth." D.ai.bridge.crew is 4. E3545 already records this cost: "a computer's turn took 113 ms on his v199 map" for one such sort.
- Shows as: rows' `jobs.build` for the computers: red 9 to 34 from minute 56 to 73; white 75 at minute 60, 44 at 61, 67 at 66. Their economies stand on the bridge. Each reachable unmanned piece costs one `byNow` in the same slice.
- The same test has a second effect: `boardable` leaves out walls, fields and traps but not spans, so Board up (`prep`) sends villagers to board up finished bridge pieces.
- Smallest fix: one test for "a line laid piece by piece" (Line, Gate or Span) used by `autoBuilder`, `sites` and `wallsBusy`; in ai.js leave bridge pieces to `crew`.
- Confidence: high that the cap is not kept and on the log's numbers; medium on how many milliseconds.

### M3. PERF, BUG. The log's "rules" number holds the save and the screen, and its save column is always 0
- menu.js, the `FK.on('draw', ...)` that keeps `LOG.parts`. Snippet: `P.save = 0; LOG.last = FK.paused() ? 0 : now;`
- Does: a slow frame's parts are written one frame later (E2894), which is right for rules and drawing. But `P.save` is set to 0 at the end of every draw, so by the next frame the slow frame's own packing time is gone: the third number is the next frame's packing, in practice 0. Every slowParts row in his log ends in 0.
- Also: index.html calls `save()` from a tick handler, so packing is inside the rules time. menu.js calls `render()` from a tick handler every 0.25 s (`acc += real; if (acc >= D.beatUi) { acc = 0; render(); }`), so building the screen's HTML and its forced layouts are inside the rules time too. The computers' slices (`work`) are inside it as well.
- Should: E2858: "slowParts: [rules, drawing, packing]". E2858 measured 25 ms for a 650 kB save on the test machine. The save is now 2,268,420 characters, once a minute, on a phone.
- Shows as: his 0.5 to 0.75 s "rules" frames could be packing, and the log cannot say.
- Smallest fix: keep the save time of the frame it happened in (copy `P.save` into the pending record when `LOG.pend` is set, or reset it in the loop, not in the draw handler); time `render()` and the computers' slices as their own parts.
- Confidence: high.

### M4. PERF. Taps are not timed, and every tap rebuilds the screen at once
- menu.js `click`, `FK.on('tap')`, `FK.on('drop')`, `heard`, `boxPick`, `act`. Snippet: `if (S.told && !S.ice) endPick(); render(true); return true;`
- Does: a tap runs its whole order inside the touch handler: `WAR.order` or `tapDo` for every picked unit (path searches), then `render(true)`, which rebuilds every part and forces layout several times (`ringMount` four times, `chevs` twice, `fit`, `patches`, `getBoundingClientRect`). `fit` reads a width and writes a style cell by cell. None of this is inside the timed rules or drawing.
- Shows as: the slowest frames of minutes 56 to 59, 61, 62, 65 and 66 were 150 to 275 ms with rules 12 to 18 ms and drawing 4 to 46 ms (minute 60's slowest was a rules frame, 170 ms). Those minutes hold 2 to 7 box picks each and, all but minute 66, 3 to 7 orders. Minute 63, with no box pick and no order but 25 Train taps, still had a 153 ms frame with 134 ms unaccounted, so the tap's own work (the storage write of M29 and `render(true)`) is a suspect as well as the orders. Suggestive, not proof.
- Smallest fix: time the handlers into a fourth part of the log first. Then, if it is the cause: `render(true)` once at the next frame instead of inside the handler.
- Confidence: medium.

### M5. PERF. The nearest drop-off is looked for among every tree
- index.html `closest` and `dropFor` (called from econ.js `forageNow`, `bestFind`'s default, `carry`, the carry step of the tick). Snippet: `dropFor = (u, y) => closest(u, (t) => t.side === u.side && takes(t, y))`
- Does: `closest` walks `things`, which holds every tree (each forest tile is a thing, `put('tree', k, ...)`), to find a building. econ.js calls it for every villager in `byNow`, in ai.js `needOf` (`on.map(ECON.forageNow)`, every villager of the side each turn), at every drop-off and every full load.
- Should: only buildings can be drops: walk `blds()`.
- Shows as: a share of M1 and M2, and a steady cost every turn.
- Smallest fix: `closest` over `blds()` when the test needs a building.
- Confidence: high on the code; the tree count was not measured.

### M6. PERF. A farm's rate counts every thing on the map, per farmer, per step
- econ.js `scaleOf`, called by `rateOf`. Snippet: `things().filter((q) => q !== t && q.side === side && q.code === t.code && up(q)).length`
- Does: once a side has learned the research that sets `scale`, every call of `rateOf` for a farm, tree farm, quarry, mint or foundry (D277 kinds) filters all non-wood things. `rateOf` is called for every working villager every step (30 a second), and for every candidate in a search.
- Shows as: his 30 food, 14 wood and 12 stone villagers were all at such buildings; with the computers' farmers that is thousands of whole-list passes a second. A steady part of the rules time, not a spike.
- Smallest fix: count each side's buildings by code once a step (or when `blds()` changes) and read the count.
- Confidence: high on the code; medium on its weight (depends on who learned it).

### M7. PERF. Board up: every villager asks every building to count every unit
- econ.js `prep`, `boardIn`, `nextBoard`, `boarders`. Snippet: `FK.blds().filter((b) => boardable(b, u.side) && boarders(b) < D.builders.crew)`
- Does: `boarders(b)` filters all units. `nextBoard` calls it for each boardable building, for each villager, in the one step the bell is rung, and again each time a villager finishes a building. About villagers × buildings × units: roughly 85 × 130 × 700 for him.
- Smallest fix: count boarders by building once (one pass over units), as E3543 did for sites.
- Confidence: high on the code. The computers ring it too (`ECON.prep(side)` in ai.js `boardUp`).

### M8. PERF. The alarm: a full pass over the units per villager, at the bell and then six times a second
- econ.js `alarm`, `shelter`, `fright`. Snippets: `const left = V.filter((u) => !shelter(u));` and `if (u.emg === true && !u.den && !u.path && isIdle(u)) { if (!shelter(u) && !FK.atB(u, h)) seat(u); return; }`
- Does: `shelter(u)` builds a map of who is inside what from all units, lists all foes from all units, and starts a walk. At the bell it runs once per villager in one step. After it, `fright` runs every 0.17 s (D254 look) and calls `shelter` again for every alarmed villager left standing with no room, until All clear.
- Should: E1503 asks for the second look; it does not need the whole pass each time.
- Shows as: red, green and white rang bells at 63:47, 67:52 and 72:00.
- Smallest fix: build the occupancy map and the foe list once per sweep and pass them in.
- Confidence: high on the code; low that it is today's main cause (the average did not step up after the 63:47 bell).

### M9. PERF. A new fishing cast makes the whole walking map be labelled again
- econ.js `castAt`, `iceWork`, `press`. Snippets: `FK.put('fish', k, FK.rng); FK.inDepth(); t = all().find((q) => q.kind === 'fish' && q.k === k && !q.cast);` and `for (let q = 0; q < W.length; q++) if (eff.has(W[q]))`
- Does: `FK.put` raises the walk version (WALKV) for any thing, a cast included. The next path search labels the land regions again, each boat draught's waters again, and forgets every remembered "no way" (the memo's key holds WALKV). `all().find` walks every thing to find the cast it just made. `press` walks every tile of the map (206,000) once a second while anyone fishes.
- Smallest fix: a cast does not change where anything can walk: do not raise WALKV for it (index.html `put`), and have `put` return the thing. Keep each water's area with the waters' labels.
- Confidence: medium (the cost of the labelling was not measured; the trigger is certain).

---

## B. Logic errors

### M10. BUG. Age up does nothing and says nothing when the Town Center's line is full
- menu.js `VERBS.ageUp`. Snippet: `return !c ? TELL.lastAge : SIDES[ME].aging ? TELL.rising : !ECON.canPay(ME, c) ? needs(c) : '';`
- Does: `ECON.ageUp` also refuses with no seat or no room in the seat's line (`!h || !room(h)`). The menu's `whyNot` knows neither, so the tile is not dimmed, `act` plays the tap sound, marks the lesson "age" as learned (`learnAct`), and `run`'s false is dropped.
- Shows as: with six villagers queued (his "That line is full" 64 times), Age up is a dead button.
- Smallest fix: `whyNot` asks the same two questions and answers with the line-full words.
- Confidence: high.

### M11. BUG. Research is never refused for a full line, though its comment says it is
- econ.js `researchWhy`, `research`. Snippet: `: queuedAt(side, c) ? 'busy' : !b ? 'at' : canPay(side, priceOf(side, c)) ? '' : 'cost'; }`
- Does: `research` orders at `labOf` with no `room(b)` test, so a building's line can hold more than its number (6, the screen book's `mold.slots`, read as the `queue` stat). `queue` (train) and `ageUp` do test it.
- Should: E293: "a step is refused when known, before its age, before its needs, already queued, with no finished building of its row, the shortest queue there full, or not paid for". The word is in the book and unused: `research.cell.full` = "Line full".
- Shows as: research fills the Town Center's line; Train then says "That line is full" (M13) and Age up goes dead (M10). The same for the computers.
- Smallest fix: add `!room(b) ? 'full'` before the cost test.
- Confidence: high.

### M12. BUG. One villager with no path bars a find for his whole side
- econ.js `gatherAt`, `barOf`. Snippets: `(t.noPath = t.noPath || {})[u.side] = bell;` and `bell - ((t.noPath || {})[u.side] ?? -Infinity) < D.noPath ? NOWAY`
- Does: the mark is per side. A villager cut off (on an island, behind his own wall, on a bridge that fell) fails his walk, marks the find, and on the next step looks again and marks the next one: one find a step (`if (!t || !alive(t) || spent(t)) { lose(u); continue; }`), each barred to every villager of the side for 60 s (D137).
- Shows as: woodcutters or miners elsewhere leaving with "noway" for no reason they can see. E3229 notes "villagers quitting ... 17 to 30 at a time in his matches".
- Smallest fix: key the mark by the walker's region (`FK.regions()[u.k]`) instead of the side.
- Confidence: high on the code; medium on how often it bites.

### M13. BUG, WORDS. Train's refusals: the wrong one first, one that names the wrong remedy, one with no remedy
- menu.js `VERBS.train.whyNot`. Snippet: `: !t ? (ECON.launch(b, c) ? TELL.lineFull : TELL.noBerth) /* E2911 */ : !ECON.canPay(ME, p) ? needs(p) : ECON.popOf(ME) >= ECON.popCap(ME) ? TELL.noRoom`
- Does: (a) line-full is asked before no-room, so at the people cap with a full line he is told "That line is full"; waiting does not help, a house does. (b) "No room: build a House" is said when houses stand out of reach of water and give no room (`popCap` counts only wet buildings, E3572); a new dry house changes nothing. (c) "That line is full" says no remedy.
- Should: the house rule: every negative has a remedy, visible in the same place.
- Shows as: 64 and 12 refusals in his match.
- Smallest fix: ask no-room first; when a building of his with room stands dry, say the water words; give line-full its remedy in the book (wait, or another building of the kind).
- Confidence: high on (a) and (c); medium on (b) (not seen in his log).

### M14. BUG. The reason a villager left is "full" when it was not
- econ.js `bestFind`. Snippet: `WHY = cs.length ? FULL : BARS.find((w) => bars.has(w)) || NONE;`
- Does: if any find passed the bars, the reason is set to full whatever happened next. But the exact weighing also returns 0 when the drop cannot be reached from the find, when the find yields nothing now, or when no spot is free because other units stand there.
- Also menu.js `VERBS.job.run`: `note(n > 0 ? TELL.noReach.replace('{y}', y)` says "No {y} within reach" for every failure of `assign`, including "no villager to send" and "all full".
- Should: E2979: "The reason is the search's own".
- Shows as: the log's `left` row (his "gold: full" 5, 1, 2, 3, 2, 7) cannot be trusted to mean full.
- Smallest fix: have the exact loop note why each find weighed 0 and report the first by the order of BARS; `assign` returns the reason and the menu says it.
- Confidence: medium.

### M15. BUG. A queued unit or research is paid back at today's price, not what was paid
- econ.js `unqueue`. Snippet: `if (back) payBack(b.side, priceOf(b.side, code, b), FK.SH[code] || code.plan ? 'units' : 'research');`
- Does: `priceOf` reads the price now. Four research change `cost`, one changes `tentcost`. Queue, learn a cost cut, take out: less comes back than went out.
- Should: E931 "paid back in full"; E269 "what was paid comes back the way it went out". A muster already keeps `paid`.
- Smallest fix: keep the price with the order, as the muster does.
- Confidence: high on the logic; small money.

### M16. BUG. A builder whose walk fails is left idle with his old work forgotten
- econ.js `buildAt`. Snippet: `if (!FK.goBy(u, boomEnd(t) /* E3611 */)) u.job = 'idle';`
- Does: on failure only `job` changes. `target` stays the site, `then` stays 'build', `raise` and `was` stay set. Nothing calls `back(u)`, which is what `was` is for. ai.js then reads the site as manned (`vs.some((u) => u.target === b)`).
- Shows as: a villager pulled off a find for a site nobody can reach stands idle instead of going back. Part of M2's churn.
- Smallest fix: on failure call `back(u)`.
- Confidence: medium.

### M17. BUG. State the save does not hold
- econ.js: `prepHit`, `prepSaid`, `wellSet` are not in `X.econ`. After a reload, `unboard` reads `prepHit[side]` as false and takes the "early" penalty and words though the town was struck; `tendWells` treats the reload as the start and tends his Wells for him once more (E3604: "he sends his own").
- menu.js `uk`: `if (!u.uk) u.uk = 'U' + ++UKN;` the id is written on the unit and saved, and `UKN` starts at 0 on each page load, so a new unit can get an id a loaded unit already has; two such units in one render share one entry of `ARGS`.
- Smallest fix: add the three to the save; keep `uk` in a WeakMap.
- Confidence: high on the gaps; low harm.

### M18. BUG. The unit list is changed while the tick walks it
- econ.js, the main tick. Snippet: `for (const u of units()) try { u.tool = null; /* E3521 */` with `douse` inside it: `t.smoke = true; ... WAR.die(u); return;`
- Does: a villager killed by smoke is taken out of the array being walked, so the next unit misses that step. The other loops that can kill copy the list first (`units().slice()`).
- Smallest fix: walk a copy, as `starve` and `health` do.
- Confidence: medium (depends on `WAR.die` removing at once); low harm.

### M19. BUG. A unit that cannot come out of its building searches for a spot every step
- econ.js tick. Snippet: `const u = FK.SH[code] ? spawnBy(t, code) : null; if (FK.SH[code] && !u) continue;`
- Does: with no free spot, `spawnBy` is tried again every step: every lattice spot round the building, each asking all units. `qt` runs on below zero. Nothing is said to the player.
- Smallest fix: try once a second and say why the unit waits.
- Confidence: medium; rare.

### M20. BUG. A mail line that keeps repeating grows without end
- menu.js `file`. Snippet: `if (same) Object.assign(same, { t: FK.K.t, text }).times.push(FK.K.t);`
- Does: each repeat moves the line's time forward, so the 30 s merge window never closes while repeats continue, and `times` gets an entry per repeat. `mail` is in every save.
- Smallest fix: keep a count and the first and last time.
- Confidence: high; low harm.

### M21. BUG. News that differs only in a number is not folded
- menu.js `news`. Snippet: `const key = text.replace(/[A-Z]+\d+/g, '#')`
- Does: the log's fold masks only map squares (Q14). "Mirror are laying a bridge toward you, 28 pieces" then 27, 26 ... are nine lines in 40 seconds. The mail's own key (`hush`) masks all digits, so the two folds disagree.
- Should: D335: "a line of news folds into any of the last fold lines that says the same".
- Smallest fix: one key for both (`hush`).
- Confidence: high.

---

## C. Performance, lesser

### M22. PERF. Each render counts the score six times and reads things nobody uses
- menu.js `read`, `RIB.rank`. Snippets: `score: ECON.score(ME), theirs: ECON.score(D.players[1])` and `D.players.map((p) => [p, ECON.score(p).total])`
- Does: `score` walks all units and all things. `read()` runs it twice and `RIB.rank` four times, every render (four a second and every tap). Of `read()`'s fields, `score`, `theirs`, `jobs`, `rally`, `army`, `wave`, `sel`, `subject`, `time`, `age` are read nowhere in menu.js.
- Smallest fix: drop the unused fields; rank once a second.
- Confidence: high.

### M23. PERF. A wall or bridge being drawn asks the placing rule for every piece, every frame
- menu.js, the ghost's `FK.on('draw')`, `drawSeal`. Snippet: `ctx.fillStyle = fits(g, k) ? COL.rg : COL.rr;`
- Does: `fits` is `ECON.canPlace`, which runs `capWhy` (a pass over buildings), and for walls the neighbour and reach tests, per cell per frame. `wallSet` already knows which cells are bad.
- Smallest fix: keep each cell's answer in `wallSet` and read it when drawing.
- Confidence: high on the code; only while a line is on the finger.

### M24. PERF. Each ferry's flag counts all units five times a frame
- menu.js, the ferry `FK.on('draw')`, `ferryFill`, `ferryMark`. Snippet: `const f = ferryFill(b), [x, y] = FK.toScreen(...FK.vAt(b));`
- Does: `ferryFill` calls `ECON.aboard` and `ECON.laden` (each a filter of all units), `ferryMark` calls `ferryFill` again and `laden` again. econ.js `ferryStep` adds one more per ferry per step.
- Smallest fix: one pass over units a step that keeps who is aboard what (see M28).
- Confidence: high; small.

### M25. PERF. A news line with a place searches a path across the map to time its messenger
- menu.js `reach`. Snippet: `const L = FK.wayLen(FK.tileAt(at.bx, at.by), h);`
- Does: every line said about a place out of sight builds two lists (his buildings, his units) and may search a path from that place to his Town Center. Once a bridge joins the islands that search is real. The computers said the bridge line up to 89 times in a row.
- Smallest fix: the straight distance times a factor, or remember the way per square.
- Confidence: medium.

### M26. PERF. The save grows with things nobody reads
- econ.js `hist`: `H.push({ a: bell, b: bell, y, n })` and `u.got`. E1057 says they are "a unit's record for its card"; no card reads them now (no other file touches `.hist` or `.got`), and both are saved on every unit. A villager's list gains an entry each time his work changes kind; M2's churn feeds it.
- menu.js `FK.on('save')`: `log: LOG.rows, told: [LOG.orders, LOG.no, LOG.news, LOG.lost, ...(LOG.taps.length ? [LOG.taps] : [])]`: the whole log is packed again in every save. `LOG.taps` (`did`) and `LOG.learn` have no cap. His log was 190 kB at 74 minutes.
- Smallest fix: delete `hist` and `got`; save the log only on leaving the page.
- Confidence: high that they are unread; the share of the 2.27 MB was not measured.

### M27. PERF. Soldiers raising a camp sort its pieces by a count that walks all units
- econ.js `campRaise`. Snippet: `taken = (b) => units().filter((v) => v.site === b && v.job === 'raise').length, by = (b) => dist(u, b) / D.tile + CA.crowd * taken(b)`
- Does: for each idle soldier, each look (0.5 s), `by` is called for each piece and again at every comparison of the sort. Only when a camp has pieces to raise or mend. Also `things().filter(...)` every step whether or not there is a camp.
- Smallest fix: count `taken` once per look.
- Confidence: high on the code; low on its bearing today.

### M28. PERF, COPY. Six helpers that each walk all units to count who is at one thing
- econ.js `aboard`, `inN`, `within`, `boarders`, `fishers`, `taken` (and menu.js `hands`).
- Does: each is a filter of all units, called inside loops (M7, M24, M27, `garrison`, `shoreCast`'s `crowded`).
- Smallest fix: one index made once a step, beside `WK` in the tick (which already does this for workers and crews).
- Confidence: high.

### M29. PERF. Every button tap writes to the phone's storage
- menu.js `tapCount`. Snippet: `try { localStorage.setItem(D.log.taps, JSON.stringify(TAPS)); } catch (e) {}`
- Does: a blocking write per tap, in the touch handler (he taps Train hundreds of times).
- Smallest fix: write on leaving the page.
- Confidence: high; small.

---

## D. Fairness, words, cohesion, copies, dead code, grammar

### M30. FAIR. The builder a new site takes is chosen by a different rule for him
- econ.js `autoBuilder`. Snippet: `hand = side === ME && !free.length`
- Does: with nobody idle, his site takes the nearest busy villager; a computer's takes the one whose work yields least (`byNow`, E3545).
- Should: "whatever one can do all can do".
- Confidence: high on the code; whether it was meant I did not find in the comments.

### M31. BUG. The channel's Build button is a tile; every other Build is on the control row
- menu.js `MOLD.chan`. Snippet: `vcell('chanC', 1), vcell('chanGo', null, null, 'grn')] : []; return { title: W.title, ctl: row2(W.title, hint(say), [vcell('chanX', null, null, 'red')])`
- Does: Build is the last tile after the routes and the crew's minus and plus, and Cancel is the control row's button. For any other ghost Build is the green button on the control row (book: `acts.build`).
- Shows as: his "a channel's build button in the wrong place".
- Smallest fix: put `chanGo` beside `chanX` on the control row.
- Confidence: high.

### M32. WORDS. Negatives with no remedy, or no words at all
- "That line is full", "Army at the ceiling: {n}", "A boat cannot get there.", "Something is in the way", "Can't do that.", "No villagers": a refusal and no remedy.
- A villager left idle because every find has its hands (ruled, E1299) is counted in the log only (`FK.on('left')`); nothing on the screen says why he stands there or what to do.
- A bush's food: his food gatherers eat from the find they work (econ.js `upkeep`: `FK.take(u.target, Math.min(u.target.amount, e))`, E349), so a worked bush reads less than its neighbour. The card says only "{n} left".
- Refusals go to Mail only (`note` files a letter, E954); the tile itself says nothing.
- Confidence: high on the code; what to say is his call.

### M33. WORDS. Screen and log words typed in code
- menu.js `VERBS.scrap.run`: `${t.done < 1 ? 'cancelled' : 'taken down'}: ${costText(ECON.refund(t))} back`. `VERBS.ageUp.label`: `r.next + ' age'`. econ.js `lockWhy`: `${D.ages[D.bldAge[c]]} age`.
- Why a unit died, shown in the log: 'drowned', 'burned', 'sickness', 'rebelled', 'rebels went home', 'stood down', 'removed by you'. 'stood down' is written in econ.js and compared in menu.js (`u.why === 'stood down'`).
- A building's code typed: econ.js `ladderAt` 'BW7'. The yields typed: `YIELDS = ['food', 'wood', 'gold', 'stone', 'iron']`, and 'food', 'wool', 'gold', 'stone', 'wood' by name through both files.
- Confidence: high.

### M34. GRAMMAR. Numbers typed in code (rule 1)
- econ.js: `u.tool = 2` (twice), `beat % 2`, `(t.n + 2) * D.tile`, `Math.PI * 2`, `2 * d` in `forage`.
- menu.js: `Math.hypot(x - px, y - py) * 2 < SCR.mold.slot`, `Math.round((100 * (S.mix[y] || 0)) / sum)` (the book has `SAY.percent`), `L.length / 2`, the icon's `24`, `22`, `2`, `s % 60`, `/ 60`.
- Confidence: high; low harm.

### M35. COPY. The same code in several homes
- The filler for `{word}` in a sentence, written seven times: econ.js `tell`, `fill`, inside `finish`; menu.js `said`, `skFill`, `lsay`, `wxFill`.
- Making a cast: the same eight statements in econ.js `castAt` and `iceWork` (from `FK.put('fish', ...)` to the half-way placing).
- The test for a find of a yield: `yieldOf(t) === y && alive(t) && (t.kind !== 'bld' || (SIDES[t.side] && !(t.amount <= 0)))` in `findsOf` and `woodBy`.
- A building's limit at an age (`cp[age] ?? cp.at(-1)`) in `limitOf`, `lockWhy`, `capWhy`; the Seat line twice.
- The four neighbours of a tile: `NB`, `nb4`, and written out in `ladderAt`, `shoreCast`, `iceWork`, `seaCast`. A tile's column and row: `at(k)` and, about twenty times, `(q - (q % N)) / N`.
- `nearSame` and `spreadTo`: the same filter with one more test.
- Taking a unit off the board by hand in `standDown` (`us.splice(us.indexOf(u), 1); u.gone = true;`) where `FK.vanish` exists.
- menu.js: "tap twice to be sure" written out seven times with its own timer (`free`, `alight`, `debase`, `scrap`, `scrapAll`, `exitU`, `rise`), and twice more without one (`newgame`, `bookreset`).
- Confidence: high.

### M36. DEAD. Code and data with no user
- econ.js: `boxCut`, `cutIn`, `unbox`, `inBox`, `middle`, and every `u.patch` and `u.pj` branch in `bestFind`, `ownField`, `look`, `idle` (nothing calls `ECON.boxCut`, so `u.patch` is never set); `sendOut`; `hist` and `u.got` (M26); `fishNear = (b) => up(b)`; `musterN` (a second name for `sumCost`); exports no other file calls: `velOf`, `snap`, `eta`, `heat`, `sickRisk`.
- menu.js: the 'people' branches of `VERBS.jpm` and of `learnAct` (the Jobs row draws no plus or minus for people); `card = ''` in `render` (always empty, yet compared, put and classed each render); `void k` and `k` in `chanR`'s label; `read()`'s unused fields (M22); the word `research.cell.full` (M11).
- Confidence: high for the game's own files; tests elsewhere were not searched beyond tools and docs.

### M37. GRAMMAR. One word, several meanings; one test, several spellings
- "full": `fullFinds` and the green glow mean "has its number before they crowd" (D195 hold: a bush 2); `full(u, t)` and the log's "full" mean "no room at all" (cap or the ring's spots); `ECON.isFull` means that or no free spot. A bush can glow full and still take four more.
- "finished": econ.js `up(t)`; menu.js `up(t)` (finished and his), `t.done >= 1`, `!(t.done < 1)`, and `t.done >= true` in `mine`.
- "line": menu.js `line(c)` (a code laid as a line), `lines(t)` (research rows); econ.js `lines(side, ok)` (the least busy building), `lineOf`, `lineFor`, `lineAt`.
- "name of": econ.js `nameOf`, `nameOf1`, `nameOf2`; menu.js `nameOf`, `colName`, `lordName`. "hands": menu.js `hands(t)` (villagers at a find), econ.js `hands(u)` (a soldier's building rate).
- One number, three names in one file: `P.half`, `hf`, `D.place.half`; `T0` and `D.tile`; `UM` and `D.upm`.
- Confidence: high.

### M38. GRAMMAR. Short names shadowed inside functions
- menu.js: the screen's state `S` is hidden by `const S = ECON.stewOf(ME)` (in `stew`, `stewMix`) and `const S = escorts(c)`; `P` (D.place) by `P = FK.picked()...` in `heard`, `barSaid`, `command`; `K` (the card's state) beside `FK.K`; `N` again in the ferry's draw.
- econ.js: `T` (the research book) by `const T = why === 'gather' ? FK.throneOf() : null` in `earn`; `B` and `AW` again inside `garrison`; `ST` and `ST_`; `MW` and `MW2`.
- Harm: a line moved a few characters reads the wrong thing with no error.
- Confidence: high.

### M39. BUG (low). Interest is booked as gathering
- econ.js. Snippet: `earn(side, 'gold', interest(side), 'gather')`
- Does: interest, shop goods, wool and mutton go into the ledger under 'gather', so they pay the Throne's tithe (`earn`: `why === 'gather' ? FK.throneOf()`) and read as gathered in the Stores sheet.
- Confidence: medium that it is not meant.

### M40. COPY. The crowding number read two ways
- econ.js. Snippets: `holdOf = (t) => FO.hold[t.kind] ?? FO.hold.other` and, in `forage` and `spreadTo`, `FO.hold[t.kind] ?? FO.hold.other` written out again.
- Confidence: high; small.

### M41. BUG (low). Sacked stores are topped up from nothing
- econ.js `sack`. Snippet: `for (const y in D.start) s.store[y] = Math.max(s.store[y] || 0, D.start[y]);`
- Does: this is ruled (E2732, "leave them what everyone gets at the start"), but it is not booked: no `earn`, no ledger line, so the Stores sheet's in and out no longer add up for that side.
- Confidence: medium; low harm.

---

## Things I looked for and did not find

- A division by zero that can happen: `musterCost` divides by `readyAt` but `musterWhy` refuses first; `forage` with a rate of 0 gives 0; `mend` divides by a build time every repairable building has (only the Throne lacks one).
- A path search repeated every step after it fails, without end: failed walks are remembered (D137 for finds, the path finder's own memo), boats wait `BT.wait`, a load with no drop waits `SR.again`. The one-find-a-step case is M12.
- A timer in menu.js doing heavy work: there is no setInterval and no requestAnimationFrame; the ten setTimeouts are disarm timers and one deferred render.
- HTML rebuilt every frame: `render()` runs every 0.25 s and on taps, and `put` touches the page only where the markup changed. The draw handlers write to the canvas only.
- A cost charged twice: none found. Gates, channels, musters and replants pay once.
- A rule the computers skip in econ.js: none beyond M30. `queue`, `research`, `ageUp`, `plan`, `capWhy`, upkeep and spoilage take a side and treat all alike.
- Words over soldiers: already moved under the group and gathered into one line (E3630); the code does what the comment says.
- Unbounded growth in memory other than the log, `hist` and a repeating mail line: `ARGS` is emptied each render, `floats` and `flSaid` are pruned, `SHORE` is bounded by the map.
