# Review of the page: index.html (Dec 24)

Read-only. The game was not run: no browser, no profile of my own. Costs are counted from the code, from the lead's measurements, and from one of the lead's saved states (/home/claude/work/log228/save-72.json, read with Python). Two small copies of the game's own functions were run by themselves in node to size them: the wall-joining rule (h9/stair.js) and the sight cast (h9/cast.js); scratch is in /home/claude/work/sprint/h9/. Functions are cited by name and a snippet that can be searched for, never by line: the file was edited while I read it (every snippet below was found again in the file as it stood at the end).

## Summary

- 28 findings by first kind: PERF 15, BUG 7, DRAW 2, SAVE 1, COPY 1, DEAD 1, GRAMMAR 1.
- Could explain freezes, most likely first: P1 (in winter every death anywhere repaints the whole land: this is the 30 to 90 whole repaints a minute), P2 (`look`: all eyes cast again on every beat through dusk, dawn and changing weather, and after every tree cut), P3 (the map's regions remade for one tile; plus a fault in today's `grounds()`), P4 (a tree cut anywhere voids every remembered no-way), P6 (the save), P7 (ice worked out three to four times a tile).
- Top five by harm to the player: P1, P2, P3, P4, P6.
- His reports: "invisible wall": P5 (solid tiles left round a worked-out pile: traced, certain, but at mines), P11 (men wait at a wood's edge for their own woodcutters: traced, depends on his kept crossing answer); neither is "the game thinks cut trees stand": a cut tree's tile is freed correctly (`take`, `fell`). "Walls not smooth": P9. "Gates crooked": P10. "Units stand elsewhere after a reload": not in this file (P23).
- The lead's six measurements, each with its smallest safe fix: `labelled` P3; `pack` P6; `look` P2; `has()` P14; `regrid` P15; the `job` getter P16.
- In the lead's changes of today I found one fault (`grounds()` is remade on every tree cut, P3) and none in `vacant` / `toSpot` / the claimed-spots grid or `dropFor`.
- What I could not settle by reading: how many of his eyes a recast beat really casts (it depends on the ground: P2), and which of P5, P11 or a row of working bodies he met at the cut woods.

How to read an entry: kind; function and snippet; what it does; what it should do; how it shows; smallest fix; confidence (high: traced and sure of the code path; medium; low).

---

## P1 · PERF + DRAW · in winter every death anywhere on the map repaints the whole land

- `onSheet`: `if (!S.key || (show.K && (K.ice || K.flood > K.t || K.sand))) return false;` and `scar = (x, y, r, f) => { f(scarX); if (!onSheet(x, y, r, f)) LANDS.key = ''; }`.
- Does. A scar (the dark where someone fell, a blade's cut, a burn, worn earth under a building first seen) is drawn into the scar layer, then `onSheet` lays it on the kept land picture. `onSheet` refuses whenever ice is on any water (`K.ice` is 1 or more from a few minutes into a frost, two freezing degree-days, until the thaw), a flood is up, or quicksand is out; the caller then empties the land sheet's key. An emptied key is not "turned" in `slideSheet` (`turned = geo && !!S.key && k !== S.key`), so the land is painted whole in the next frame, not in bands. `fallen` makes one scar for a villager and two for a soldier, for every unit that goes (`on('gone', (t) => { if (t.kind === 'unit' && t.why !== 'stood down') fallen(t); });`): off screen, in the fog, a hunted deer, a drowned man.
- Should. E2540 names the cost it was written to end: "before, every death anywhere on the map (one off screen, in the fog, a hunted deer) repainted the whole land the next frame, five times a second in a big battle. When ice, a flood or quicksand is on the skin (drawn over the scars) it still repaints, so the scar stays under them". The exception brings the old cost back for the whole winter. E3535 gives the size on his phone: "in deep snow his land was painted whole every two seconds or so, frames of 93 to 137 ms".
- Shows. `FK.lands()` is `LANDS.n`, this sheet's whole repaints: the lead's 153 in the first 45 minutes, then 6 to 860 by minute 73, 30 to 90 a minute at the end: winter, the fight at the bridge, the drownings.
- Fix. In `onSheet`, before the skin test: (a) if the scar's box does not meet the sheet's rectangle return true (it is in the scar layer for the next paint; nothing on screen changes); (b) refuse only when the skin lies over this scar: the tile under it is iced, flooded or inside the quicksand's circle; a death on dry land in winter is laid on the sheet as in summer. Where it must still repaint, bump a counter that is part of the land's key instead of emptying the key, so `slideSheet` takes it as `turned` and paints in bands (E3535's own mend).
- Confidence: high (traced `fallen` → `blot` → `scar` → `onSheet` → `LANDS.key = ''` → the last branch of `slideSheet`, `S.n`).

## P2 · PERF · every eye is cast again whenever light or weather moves sight by one fog cell, and after every tree cut (the lead's bursts of 50 to 92 ms)

- `look`: ``${Math.round(r / D.tile / SCELL)}|${Math.round(stat(e.code, e.side, 'eye'))}|${s === ME ? TOPV : null}`` in the eye's key; `cutTop`: `if (gone) topN -= 1; /* E3240 */ TOPV++;`; `cast`: `rays = Math.ceil(FOGW.rays * Math.PI * Math.min(R, NC_))`.
- Does. An eye is looked at again when its key changes. The key holds the reach in fog cells (40 world units, 5 m), uncapped. By D117 the reach by day is 1,500 m = 12,000 units = 300 cells; the map is 114 cells wide (454 tiles / D361 cell 4), 161 corner to corner. Through dusk and dawn (the sun between 0 and 12 degrees under: about 15 s of match time each, at D20 480 s and D472 night pace 2) the reach runs between 300 and about 110 cells, some 6 cells a beat (D117 tick 0.5 s): the key of every eye of all four sides changes on every beat, thirty beats in a row, twice a day. So does any change of `K.vis` (rain or snow easing in or out; fog, whose thickness follows the temperature all the time), and a bright moon rising or setting. Each eye whose key changed runs `rimSeen` and, if it cannot lean on another, `cast` (his: 717 rays, each stepped to the map's edge, a Set add per cell) or `circle` (a computer's: every one of 12,996 cells with a `Math.hypot`), after `drop()` over its old cells and `new Set(c.tiles)`.
- Sized. A copy of `cast` by itself, on open ground, on this machine (h9/cast.js): 1.2 to 5.0 ms a call; `circle` 0.4 to 1.1 ms. How many eyes cast on a recast beat depends on the ground (on open ground most lean on the first; among woods and hills few can), so I give no total; the lead's 50 to 92 ms (120 to 245 on save-63) is some tens of casts in one beat.
- Second trigger. `TOPV` is in his eyes' key and `cutTop` bumps it for every tree cut or felled by anyone: with a tree falling every 2 to 3 s late in a match, all his eyes are looked at again on most beats, wherever the tree stood.
- Should. E869: "cast again only when the eye steps to a new tile, its reach changes, or the tops change"; E979 wanted a felled tree to cost "its own tile and its sight cell only". A reach "changing" beyond the far corner of the map changes nothing that can be seen.
- Fix. (1) In the key, cap the reach at the map's corner-to-corner in cells and step it coarsely (to the nearest 8 cells): dusk then costs a handful of recasts, not thirty. (2) `TOPV`: keep the fog cell `cutTop` changed (a short list since the last beat) and look again only at eyes whose kept `tiles` hold that cell; or spread `TOPV`-only recasts over beats (at most n eyes a beat). (3) A computer's circle of radius R is one list of cell offsets; keep it per R.
- Confidence: high on the code path and the triggers; medium on the size in play.

## P3 · PERF · one tile opened or shut remakes the regions of the whole map (the lead's `labelled`: 25 to 65 ms, 64 times in 330 s)

- `regions`: `if (LABV === WALKV && LABI === s && !(LABD && !(K.t >= LABT && K.t - LABT < D.tries.forget))) return LAB;`; `build`: `WALKV++; labKeep(); if (!op) LABD = true;`; `put`: `TV++; things.push({ kind, k, bx, by, vx, vy, amount, size, v }); WALKV++;`; `labOpen`: `if (!LAB[k] && (LABI === null || mayWalk(k, (LABI + 1) * ICE.key, ICEA()))) LABV = -1;`; `grounds`: `if (GLAB.v === WALKV && GLAB.i === s) return GLAB.lab;`.
- Who calls `labelled`, traced:
  1. Every solid building laid sets `LABD`; the labels are then remade once D230 forget (5 s) has passed. With four sides building all the time that is one remake every 5 s: 330 s / 5 s = 66, close to the lead's 64 (his count is of `labelled` calls, so it also holds 5 and 6 below; I cannot split it by reading).
  2. Every find used up or dropped (`take` → `opened` → `labOpen`): the tile under a pile or a carcass has no label, so `LABV = -1`: at once.
  3. Every thing put (`put` has no `labKeep`): every carcass (combat.js `FK.lay('meat', ...)`), every fish spot: at once.
  4. Every building lost (`unbuild`: `WALKV++`), each turn of the tide, each step of the ice key.
  5. After each of these, `regionsFor(who)` labels the whole map once more per set of shut gates (`LABS`).
  6. **A fault in today's change:** `grounds()` is keyed on `WALKV`, which every tree cut bumps, but `mayStand` reads only heights, sands, spans and ice: nothing a tree, a find or a wall changes. Each `thruWay` after a tree falls remakes a whole map of labels for nothing.
- Should. E2583/E3228 hold the idea already for trees ("a tree gone does not change the regions").
- Fix, smallest first. (a) `grounds()`: its own key: a counter bumped where `SPAN` is set or deleted, plus `EBB` and the ice step. (b) `labOpen`: read the labels of the tile's neighbours (with `labelled`'s corner rule): none: a new id; all one id: `LAB[k] = id`; and keep `LABV` (as `labKeep`). Only two different ids need the remake. (c) `put`: `labKeep(); LABD = true;` as `build` does. (d) `build`: a tile shut can split a region only if the open tiles in the ring round the footprint fall into two or more runs; if they are one run, set the footprint's labels to 0 and do not set `LABD`. A wall being laid piece by piece is one run at every piece but the one that closes the ring. (e) Inside `labelled`'s test: `spanned(k)` is a Map read for every water tile and `onsetOf(k)` three reads and a division for every water tile in winter; both are fixed per tile for a whole match: keep `onsetOf` in a Float32Array made at `start`, and skip `spanned` when `SPAN.size` is 0.
- Confidence: high on the callers; (d) needs a test of its own (a gate closing a ring; a house in a one-tile pass).

## P4 · PERF · a tree cut anywhere forgets every remembered no-way and remakes the sea's regions, the wall map and the join set

- `findPath`: ``land = `${WALKV}|${K.iceOn}|${K.flood > K.t}` ``; `waters`: `if (W.v === WALKV) return WLAB;`; `atopAt`: `if (ATOP.v !== WALKV)`; `joinSet`: `if (JOIN.v !== WALKV)`.
- Does. `fell` and `take` bump `WALKV` for every tree (`labKeep` then spares the land's regions only). Four more caches hang on the same number. (1) The remembered no-way is honoured only while `e.land === land`: each tree cut voids them all; with a tree every 2 to 3 s, D230 forget 5 s is worth 2 to 3 s, so every failed search this memory was meant to stop (W1, M1, his "no way" 399 times) runs about twice as often late in a match as early. (2) `waters(dr)` labels the whole sea again, per draught, at the next boat search; no tree changes the sea. (3) `ATOP` and (4) `JOIN` walk every thing on the map to find the wall pieces again; only a building changes them.
- Should. Rule 8, static wherever possible; E1309: "a band of fifty does not search fifty times".
- Fix. `waters`, `ATOP`, `JOIN`: key on `BV` (and `EBB` for the waters) and walk `blds()`. The no-way: a walker who may enter woods (`woodsIn(who)`) gains no new way from a tree gone, only a quicker one: key `land` on a counter that `fell`/`take` do not bump when `LAB[t.k]` is set (the test `labKeep` already uses); keep `WALKV` in the key only for those barred from woods (engines, wagons).
- Confidence: high.

## P5 · BUG · a worked-out pile leaves invisible solid tiles round it

- `put`: `if (KIND[kind].r) stamp(bx, by, KIND[kind].r, (q) => { OCC[q] = 1; });` against `take`: `if (t.amount <= 0) { OCC[t.k] = 0; if (t.kind === 'tree') FOR[t.k] = 0;`.
- Does. A find with room (D169: gold, stone, iron 9 world units; cemetery 12; ruins 14; a tile is 10) marks every tile whose middle lies within its room as occupied (`stamp`: `if (d <= r) fn(...)`). The find stands up to D82 jitter 3 off its tile's middle, so a pile 1 or more off centre takes the neighbour on that side (about two piles in three take one or two); ruins take all four straight neighbours. When the find is used up or dropped, `take` frees its own tile only. The neighbours keep `OCC` 1 with no woods: not walkable for anyone (`walkable`: `OCC[k] === 0 || OCC[k] === OPENED || (inWoods(k) && woodsIn(who))`), not buildable (`free`), nothing drawn.
- Shows. Bare ground beside a worked-out gold or stone field where nobody can stand or build; paths bend round nothing; a formation's place or a shove onto such a tile is refused. An invisible wall, at mines. Trees have no room, so this is not his cut woods (see P11).
- Fix. Remember on the thing the tiles its room took that were free before (`t.took`), and free exactly those in `take`'s gone branch, with `opened(q)` for each. For a save made before the fix: on `load`, free any tile with `OCC === 1`, no woods and no find within its room.
- Confidence: high.

## P6 · PERF + SAVE · what the save packs (the lead's 56 to 107 ms; save-72: 2,026,399 bytes, 210,371 values through the replacer)

- `pack`: `exp: [...EXPL].map(([s, a]) => [s, a.reduce((o, v, c) => (v ? (o.push(c), o) : o), [])])`; `base = new Map(BASE0.things.map((t, n) => [t, n]))`; `if (ids.has(v) && this !== S.things && this !== units) return { [TG.ref]: ids.get(v) };`.
- Where the bytes are. units 1,262,553 (571 units, about 70 fields each): `hist` 311,160 (a villager's work history, econ.js); `path` 218,394 (313 paths, 98 tiles each on average); the rest is some 40 numbers a unit at 16 digits (`vx`, `vy`, `gy`, `lvx`, `lvy` are remade from `bx`, `by` by `place`). things 327,084. fog 243,546, of which `exp` 222,796: each computer's explored cells as a list of all 12,996 cell numbers (66,867 bytes a side). menu 81,873 (its log 65,530). arr 78,527 (`RUTS` 50,526 as [cell, 16-digit number] pairs).
- Where the time is. The replacer runs once per value: 102,161 in units, 47,350 in fog, 28,918 in things, 17,082 in arr. Before it, `walk` visits the same values looking for shared objects and calls `Object.values` on every array, the 12,996-long ones and each pair of the array diffs included. `base` is built again at every save though `BASE0.things` never changes after `start`.
- Wrong as well as dear: a dead unit still pointed at is written whole. `ids` holds only the living; `u.hitBy` and `u.blk` go on pointing at the dead; the replacer writes an object it does not know in full, and what that one points at in turn. In save-72, 19 of 33 `hitBy` and 4 `blk` are whole units; the largest `hitBy` is 29,458 bytes. After a load they are loose copies.
- Also in the file: 357 of 571 units carry `rp: NaN`, each written as `{"$N":"NaN"}` (combat.js: `u.cd -= dt; u.rp -= dt; u.sc -= dt;` on units that never had one).
- Fix, by yield and safety. (1) `fog.exp` as one string per side (runs, or the bytes as text): 222,796 bytes and 47,000 replacer calls become about 2,000 bytes and 4 calls; `load` reads either shape. (2) In the replacer, a unit or building not in `ids` is written as a stub (`{ kind, code, side, gone: true }`). (3) Each `path` and each array diff as one joined string, so replacer and `walk` see one value. (4) `base` built once at `start`. (5) Ask whether `hist` belongs in the save or only in the log (M36 lists it as unbounded). (1) to (4) remove about half the values: the pack should about halve.
- Confidence: high on the sizes (measured); the time share is by count of values, not profiled.

## P7 · PERF · on ice the search works a tile's ice out three to four times, and the sea's regions do not know ice at all

- `memoW`: `MEMO.h[q] = hAt(q); MEMO.w[q] = walkable(q, who) ? 1 : 0;`; `thick = (k) => { const h = bareIce(k); return h > 0 ? h + (FLOODED.get(k) || 0) : h; }`; `afloat = (k, who) => mayFloat(k, draftOf(who)) && !(thick(k) >= BOAT.ice)`.
- Does (known today; here is the count). One water tile in one winter search: `thick(k)` in `hAt` → `iced` → `holds`; again in `walkable` → `iced`; again in `onIceOk` → `bears`; again in `dares` for a computer. Each is `onsetOf(k)`, `HOLES.get`, `FLOODED.get`, a square root. Beside it per tile: `spanned` twice (a Map read), `CRACK.has`, `massOf(who.code)` (walks the kit), `iceChoice(who)` two to three times (into `AI.per`), `dare(who)`, `onIce(who)`: none of these five depends on the tile.
- And for boats: `waters()` labels by `mayFloat`, which has no ice in it, while `afloat` refuses ice of `BOAT.ice`. In winter a boat's goal behind ice is "the same water" to `sundered`, so the search runs and fails over the open sea, once per remembered no-way (and that memory is short: P4).
- Fix. (1) One home for a tile's ice: a Float32Array of thickness with a generation stamp, filled on first ask, voided on the ice beat (D350 beat 0.5 s) and when `HOLES` or `FLOODED` change; `thick(k)` reads it; the ice tick, `fits`, `holdBack`, `iceReport` and the draw gain too. (2) In `searchPath` work out once what the walker brings (mass, choice, dare, shy, on ice now) and hand it to the tile test, as `EDGE` and `AV` already are. (3) `waters`: leave out a tile that is surely frozen (the snow alpha and the ice step's lower edge, the mirror of `mayStand`'s upper bound) and add the ice step to its key.
- Confidence: high.

## P8 · PERF · the fog sheet is painted again twice a second whether or not the fog changed, and holds the one spare sheet

- `fogPaint`: `function fogPaint() { FOGV++;`, called at the end of every `look` beat; `draw`: `slideSheet(FOGS, FOGV + '|' + mk, ...)`.
- Does. `FOGV` is the fog sheet's key and rises every 0.5 s, so the sheet is always "turned": a job of D363 bands 4 frames starts every 15 frames. One picture uses the spare at a time (`if ((P.by && P.by !== S) || P.done) return stretch();`), so the land's and the woods' jobs queue behind it; and a turned sheet cannot slide (the slide branch needs `k === S.key`), so a pan past the margin while it waits ends in a whole repaint.
- Should. E869, E2881: paint when what is seen changed.
- Fix. In `fogPaint` compare as it writes (`if (d[p + A] !== a) { d[p + A] = a; changed = true; }`) and only then `putImageData` and `FOGV++`. The ink bytes never change after the first paint: `d.set(ink, p)` 12,996 times a beat can go.
- Confidence: high.

## P9 · DRAW · "the walls are still not smooth": only a run laid exactly across or up the screen is smoothed; any other slope is a row of towers

- `lookRun`: `return stairOf(k, at) || nbrs(k, at);`; `stairOf`: `return !across === !up ? '' : across ? '10' + +low + ...`; econ.js `wallLine`: `if (i !== pi && j !== pj) out.push(pj * N + i); out.push(j * N + i);`.
- Does. A piece's picture is its four straight neighbours read as a number 0 to 15, unless `stairOf` knows it as a step of a run that alternates one tile along each axis for its whole length (looks 16 to 31: half sections that read as one straight wall). In the Wall's pictures (books/art.js X97) only 5 and 10 are wall sections; the other fourteen of the sixteen are the corner tower. `wallLine` lays a dragged line as the nearest tiles with an elbow tile at each step. The rule run by itself (h9/stair.js) on a line of two tiles along and one over gives looks 8, 10, 3, 12, 10, 3, 12, 10, 3, 12, 10, 2: of twelve pieces six are corner towers and two end towers; four are wall. A pure stepped run of nine gives 17, 23, 19, 23, 19, 23, 19, 23, 18: smooth. One extra piece touching a stepped run turned three of its lower steps back into towers.
- Should. E3060, his words: "All those walls and bridges are stepped and look stupid, we need them to smooth out the edges to look normal". E3061 says an elbow whose arms run on "along the tiles" is not read as a step: that is every elbow of every line not exactly one to one.
- Fix (econ.js `wallLine`; the fault is the pairing of the tool and the rule). Lay a dragged line only in shapes the pictures can draw: one straight leg along the tiles and one pure stepped leg (`|di| - |dj|` straight tiles, `min(|di|, |dj|)` steps), so a wall has one bend and one tower instead of a tower every third tile. No new art. The other way needs art: a plain bend, no tower, for looks 3, 6, 9, 12.
- Confidence: high on the rule and the table. I have not seen the pictures on a screen: whether the half sections meet cleanly (looks 10 and 5 sit at `at` [17, 90] and [16, 90]) is for the lead's photographs.

## P10 · DRAW · "the gates are still crooked": the gate's table turns it across its own wall when a third piece touches it, and at every elbow

- books/art.js X98 `gate`, read by `lookOf`: `P.looks[Math.min(P.looks.length - 1, ...`.
- Does. For a run along the tiles the gate has two pictures, one per axis (the second is the mirror: `band` [[4.4, 114.5], [29.6, 101.9]]). The table gives the mirrored one to looks 1, 4 and 5 only (neighbours on the j axis alone). Looks 7 and 13 (both j neighbours and one more piece on i) get the first picture: a gate standing in a wall along j with one more piece touching it is drawn along i, across its wall. Looks 3, 6, 9 and 12 (an elbow) always get the first picture; in a sloped line two tiles in three are elbows (P9).
- Should. E2869: "a gate's doorway (gateway) is on the face the wall does not run along".
- Fix. In the tool that makes the table: the axis with more neighbours wins: mirrored for 1, 4, 5, 7, 13; first for 2, 8, 10, 11, 14. For the elbows, the cross and a gate alone, the neighbours cannot say: have the line tool keep the run's axis on the piece it lays (`t.run`) and `lookRun` read it for a Gate; then a gate also keeps its facing when a neighbour is razed.
- Confidence: high on the table; medium that it is all of "crooked" (a gate inside a stepped run is one whole gatehouse, looks 16 to 31, among half sections: only a picture can tell).

## P11 · BUG + PERF · a walker waits at the woods' edge for his own side's people who are standing at work in the woods

- `holdBack`: `for (const v of units) if (v !== u && v.side === u.side && (ice ? onIce(v) : inWoods(v.k)))` ... `return near || (R.most && n >= R.most) || ...`.
- Does. Before a step from open ground into woods (or onto ice) the side's crossing rule is asked (E874: one rule for both). Single file (gap 1 tile) and Thin out (gap 3) wait while anyone of the side is in woods within the gap of the tile ahead; One at a time (`most` 1) waits while anyone of the side is in any woods on the map. Nothing asks whether that other is crossing or standing: a villager cutting at the woods' edge stands on a woods tile for minutes, so the walker waits for minutes: no timer, no other way asked. It is asked for every waiting unit on every step, a pass over all units each (`fits` a second pass on ice).
- Who. The computers always: D351 `pers` gives a balanced one Single file and a careful one Thin out, and their woodcutters stand in the woods their men march past. Him when his kept answer (`K.iceMem`, "this game") is one of those three. With Go around his units may not enter woods at all (`woodsIn`: `!(who.side === ME && iceOf(who) === 'around')`): that is E874 as ruled and not a fault, but the card is shown at a lake and then governs every wood for the game, which is worth telling him there.
- Should. E787: "one at a time waits while others of yours are on the ice". I read that as others who are crossing; the code also counts those standing at work, and the comment does not say which is meant: his call.
- Shows. Men standing one tile short of trees that are being cut, for as long as a woodcutter works within one to three tiles: "as at an invisible wall".
- Fix. Count only those who are crossing (`&& v.path`); for `most`, those within D351 reach of the tile ahead, not the map; ask the unit grid (`unitsNear`) instead of every unit.
- Confidence: high on the code; medium that it is his report (his kept answer is not in his log). Two other things traced for it: P5, and a marching man (rank move) meeting a row of his own woodcutters (rank work) 4.8 units apart in `collide`: he cannot pass between; `squeeze` lets him through one body at a time after D706 stall 2 s, only for jobs walk and march.

## P12 · BUG (sight) · an eye is told it faces no fog by sixteen points far from it, not by the ground round it

- `look`: `if (twin || (c && rimSeen(e, r, V, c.skip ? null : new Set(c.tiles))))`; `rimSeen`: `R = Math.min(r / D.tile / SCELL, NC_); for (let a = 0; a < FOGW.rim; a++)`.
- Does. When an eye moves to a new cell it casts nothing if sixteen points on its rim are already seen by others. The rim is the open-country reach: 85 cells by night, the whole map by day, when the points are clamped onto the map's border. An eye inside a wood sees about 45 m between the trunks (D361), but the test asks about open country and sea a map away: if a tower or a boat of his sees those sixteen cells, his man in the wood adds nothing, and the wood round him stays fogged.
- Should. E877: "an eye facing no fog: every point round its rim already seen by others": true of a disc on open ground, not where sight is cut short by trees or hills.
- Shows. Foes close to his men inside woods not drawn (`on('hide', (t) => !inSight(t) ...` reads `seenNow`), the fog not lifting behind a ridge his men have crossed, on maps where his other eyes see far (shore towers, boats).
- Fix. Test the rim at the distance this eye's last cast really reached (keep the farthest cell with the tiles), or sample points at two or three radii; and never let an eye under woods lean on the rim.
- Confidence: high on the code; medium to low on how often it bites (it needs all sixteen far cells seen).

## P13 · PERF · the collision pass looks through squares ten times wider than a body

- `collide`: `for (const a of units) unitsNear(a, SP, (b) => {`; D185 `grid.unit` 48 against `SP` 4.8 world units.
- Does. Each unit asks the unit grid for others within one body. A grid square holds up to a hundred packed bodies and a unit near a square's edge reads two or four squares: in a formed army or a crowded town each unit runs its callback on 100 to 400 others to find its two to six neighbours, every step. The lead's profile has `near`/`unitsNear` at 16%.
- Fix. A fine grid for this one question (a square of two bodies), filled in the same pass of `regrid`; the coarse one stays for the long questions in combat.js.
- Confidence: medium (counted; `collide`'s share of the 16% is not measured).

## P14 · PERF · `has()` (the lead's 13% of rules time)

- `has = (t, cap) => { const S = t && (t.code ? TICKS[t.code] : KIND[t.kind] && TICKS[KIND[t.kind].code]); return !!S && S.has(cap); };`
- Costs. A string-keyed lookup of the shell's Set, then the Set's own lookup, on every call; about 380 call sites across the five files (59 here, 124 in econ.js, 88 in combat.js, 82 in menu.js, 24 in ai.js), many inside per-unit loops. In this file `step` asks `if (has(u, 'Wander') && isIdle(u)) {` of every unit without a path and the felling tick asks `for (const u of units) if (u.path && has(u, 'Fell')) woodsNear(` of every unit with one, every step.
- Smallest safe fix. A unit's code never changes (no `.code =` on a unit in any file). In `jobDoor` (run at `spawn` and at `load`) pin the shell's Set on the unit as a property that is not enumerable (so the save, `for in` and spreads do not see it), and let `has` read it first: `const S = t && (t.T || (t.code ? TICKS[t.code] : ...))`. One line each; buildings and finds keep the old path. Then in this file: ask `isIdle(u)` before `has(u, 'Wander')`, and keep the few units that can fell in their own list (filled at `spawn`, emptied on `gone`), so the felling tick walks them and not 700. 64 tick words do not fit one number, so a bit mask would need two: not worth it.
- Confidence: medium (how the 13% splits between callers is not measured).

## P15 · PERF · `regrid` remakes the buildings' grid on every step (the lead's 3.5%)

- `regrid`: `SG = grid(things.filter((t) => t.kind === 'bld'), D.grid.bld)`; `bldsNear`: `if (SGn !== things.length) regrid();`.
- Does. Every step: a pass over every thing to pick out the buildings, a new Map and an array per square; buildings do not move. `bldsNear` also runs the whole `regrid` (units and claimed spots too) in the middle of a step whenever a tree or a find has gone since.
- Smallest safe fix. `if (SGV !== BV) { SG = grid(blds(), D.grid.bld); SGV = BV; }` in `regrid` and in `bldsNear`, which then never calls `regrid`. Safe because every building comes and goes through `build`, `unbuild`, `load` or `start`, each of which bumps `BV` (checked: the other files remove buildings only through `FK.unbuild`).
- Confidence: high.

## P16 · PERF · the `job` getter (the lead's 2%)

- `jobDoor`: `Object.defineProperty(u, 'job', { get() { return this[JB].j; }, set(v) { const r = this[JB]; if (v === r.j) return;`.
- Costs. Every read of `u.job` is a call and a symbol-keyed read, in every hot test (`isIdle`, `rank` in `collide`, `forming`, the brains).
- Smallest safe fix. Keep the door. Let the setter also write a plain mirror that is not enumerable (`u.j`, defined in `jobDoor` beside it) and let the hot readers of this file (`isIdle`, `rank`, `forming`) read the mirror; the hundreds of writers do not change. Worth doing only with P14, since both touch `jobDoor`.
- Note. The record `{ was, t }` hangs on a symbol and is not saved: after a load every unit's job "began" at the load. Its one reader (`FK.jobWas(u).t` in econ.js `homeIdle`) then waits a little longer; and `jobWas: (u) => ({ ...jobRec(u) })` makes a copy per unit per call.
- Confidence: medium.

## P17 · PERF + COPY · a tap walks every thing up to three times and reads pixels back from a picture

- `hitAt`: `c.getContext('2d').getImageData(Math.floor(X), Math.floor(Y), 1, 1).data.at(-1)`; `!things.some((t) => t.k === k && t.kind !== 'bld')`.
- Does. With something picked, one tap makes up to three passes over all things, trees included, with `toScreen` and `Math.hypot` for each, and for every building under the finger a one-pixel `getImageData` on its sprite: on a phone a read back from the graphics memory. `inkAt` answers the same question from a kept copy of the picture's alpha.
- Fix. `inkAt` in `hitAt`; `rest()` (no trees) for the finds, `blds()` for the buildings.
- Confidence: high on the code; size unknown (M4: taps are not timed).

## P18 · PERF · a wall piece's look is worked out again two to three times a frame

- `lookOf`: `v = P && (P.join || P.span) ? lookRun(t, P) : lv`; asked by `bldOf` (every building drawn), `drawShadows`, `hitBox`, and `atopH` from `place` for every unit on a wall, every step.
- Does. `lookRun` → `stairOf` → `nbrs`: some 30 Set reads, three strings, two arrays, six closures a call; `levelOf` → `joinOf` reads the four neighbours again. Nothing in it changes unless a building does.
- Fix. Keep the answer on the piece with the version it was made at (`BV`).
- Confidence: high; small to medium with long walls on screen.

## P19 · PERF · garbage made per unit per step or per beat

- `pace`: `Object.entries(PACE.state).reduce(`; `footing` returns a new object; `stepLen`, `place`, `tileAt` an array each; `near`: `g.get(cellKey(cx, cy)) || []`; `unitsNear` a closure per unit; `look`: a key string per eye per beat and a new `{ key, tiles: [], skip: true }` every beat for every leaning eye; `seenNow`: five arrays per building, and it is asked per building per frame through `fire('hide', t)` in `drawThings` and `drawShadows`; `wakeOn` is `async` and called every step (`wakeOn(!document.hidden && !resting());`).
- Fix. `Object.entries(PACE.state)` once; one shared empty array for `near`; `seenNow` with four plain reads; call `wakeOn` only when its answer changes.
- Confidence: high; each small, all steady.

## P20 · PERF · every unfinished building of his asks every unit, every frame

- `drawBld`: `if (t.side === ME && !units.some((u) => u.target === t)) idleMark`.
- A wall of 40 pieces laid and waiting is 40 passes over 700 units a frame. Fix: econ.js already counts a site's builders (`t.crew`); read that.
- Confidence: high; small.

## P21 · BUG (draw) · a banded repaint forgets what it set out to paint

- `slideSheet`: `J = S.job = { z: cam.z, cx: cam.x, cy: cam.y, n: 0 };` and at its end `S.key = k;`.
- Does. A job keeps its camera, not its key. If the key changes while the four bands are painted (the fog's does every beat, P8; the woods' with every tree), the first bands show the old state and the last the new, and the sheet is filed under the newest key as if whole: its top stays one change behind until something else changes. `onSheet` likewise lays a new scar on the live sheet while a job for that sheet is on the spare; the swap drops it until the next paint.
- Fix. Keep `k` on the job; if it differs at a later band, start the job again.
- Confidence: high on the code; visible harm small.

## P22 · BUG (latent) + known today · the search's memory

- `findPath`: the key ends `...|${Math.floor(from / N / T.cell)}|${near}`; `if (most != null) return searchPath(from, goal, near, most, who);`; `walkTo`: `p = searchPath(u.k, goal, near, most ?? D.tries.far, u);`.
- The key holds where a search aims (`near`), not what counts as arriving (`goal`). `go(u, k)` and `goBeside(u, k)` share a key: a failed walk onto a tile refuses a walk to stand beside it for 5 s. I found no pair of callers that does this today; it waits for the first one.
- Still as known: a search that names a budget skips the region test and the memory (in this file only the wanderers' stroll does: `walkTo(u, (q) => q === k, k, D.tries.stroll)`, 500 tiles, cheap); `walkTo`'s second search with the sands shut is not remembered when it fails, and starts from `u.k`, not from the freed start `findPath` chose (`freeBy`).
- Fix. `sundered` is cheap: ask it before the budget branch; put the goal's kind in the key (callers pass 'at', 'beside', 'by'); remember the shut-sands failure under the same key with a mark.
- Confidence: high on the code; low on harm today.

## P23 · SAVE · smaller things

- An old save is known by its count only: `unpack`: `Number(String(S.stamp).split(',')[0]) !== fresh.length` while `pack` writes `stamp: [BASE0.things.length, D.version]`. A new build whose map-making differs but lays as many things would load a save onto other ground: base thing n is another tree, and the saved changes to `OCC` and `FOR` land on a map they were not made for. Fix: compare the version too, or a short sum of `BASE0.OCC`.
- A key removed from a starting thing after the start is not recorded (`for (const k in t) if (t[k] !== was[k] ...` walks present keys only; JSON drops `undefined`): after a load the start's value is back. No case found that matters today.
- Not saved, none of which moves anyone: the tide warning said (`EBBW`), who holds which ladder until when (`LADB`), the job record (P16), the camera.
- "Units changing where they stand after a reload": not found here. Positions, paths, claimed spots, the dice and the units' order are written and read back exactly; `load` calls nothing that moves a unit; the claimed-spots grid is remade from the units. See "Outside my file".
- Confidence: high on what is written; low that any of it is his report.

## P24 · BUG (small) · a carcass frees a tile it did not take

- `put`: `OCC[k] = KIND[kind].under ? OPENED : +!KIND[kind].open;` against `take`: `OCC[t.k] = 0`.
- A carcass laid on a woods tile (combat.js `FK.lay('meat', ...)`) leaves, once eaten, the tree standing on open ground (`OCC` 0, `FOR` 1): `inWoods` and `treeAt` say no tree, anyone walks through a drawn tree, and the sight tops forget it. Laid on a bridge piece it shuts the bridge until eaten. Fix: `put` keeps what the tile was and `take` gives it back.
- Confidence: high on the code; rare.

## P25 · BUG (small) · neighbours read across the map's edge

- `woodsDeep`: `if (FOR[k + dy * N + dx]) n++;`; `nbrs`: `'' + at(k + 1) + at(k + N) + at(k - 1) + at(k - N)`; `stairOf`. No test for a row's end: the tile after a row's last is the next row's first. Harmless today (the rim is sea).
- Confidence: high; no harm seen.

## P26 · COPY

- `waters` holds its own copy of `labelled`'s flood fill, the same but for the corner rule.
- `hitAt`'s pixel test and `inkAt` (P17).
- "The middle of a tile": `tileMid`; `at` in `makeTerrain`; `at` in `makeThings`; the same sum in `makeGround`, `put` and `build`.
- `JOIN` and `ATOP`: two maps of the wall pieces by tile, both remade from all things on one counter.
- `drawMist` and `drawFog`: the same six-number transform from three `S(...)` points.
- "Put it back in depth order" (`things.findIndex((x) => x.vy > t.vy)` then `splice`): in `lay`, `inDepth` and `build`.

## P27 · DEAD

- `closest` (`closest = (u, ok, r) => { let best = null;`): no caller since `dropFor` walks `blds()`.
- 28 exports of `window.FK` named by no file of the game, by this file's own `FK.` uses, or by anything under tools/: `jobOdd`, `glades`, `frostShare`, `shipAt`, `dryFree`, `layThrone`, `iceReport`, `TOPS`, `camStop`, `lightsOf`, `kelvinRGB`, `flameLife`, `popC`, `mini`, `miniAt`, `rutOf`, `rutAt`, `RUTS`, `BANK`, `byLake`, `Z1`, `readSave`, `treeLook`, `stageOf`, `EVS`, `kitOf`, `LOOKBOX`, `WOODS`. A further 46 are named only under tools/.
- Confidence: medium (by search; a name built at run time would be missed).

## P28 · GRAMMAR · numbers and words typed in code outside the drawn art (rule 1), and names

- Numbers in the rules: `climate`: `K.fds = Math.max(0, K.fds - K.temp * dt * 4);` (ice thaws four times as fast as it forms) and `K.temp <= 1 ? 'snow' : 'rain'` (one degree); `makeUnits`: `(t.n / 2 + 3) * D.tile`, `2 * D.tile`, `3 * D.tile`; `wanderLine`: `t += 4 / len`; `put`: `Math.floor(roll() * 3)`; `const CS = 32`; `SOLID = 2, OPENED = 3`.
- Numbers in the drawing that are not art: `drawShadows`: `if (a < 0.02) return;`, `|| 40) * 0.7`, `-200 * s`, `const h = 18`, `4 * f`, `2.5 * f`, `-40 * s`; `bldBox`: `|| 40, pad = 12`, `+ 10`; `drawnNode`: `46 * w, 58, 17 * w, 54`.
- Words typed where a book holds the rule: the mode `'around'` in `woodsIn` (D351's own flag is `avoid`, which `onIceOk` reads); the jobs `'gather'`, `'wait'` in `step`; `'creek'`, `'spring'`, `'lake'` in `makeTerrain`.
- One name, several things, in this one file: `S` (the screen-point function, the save, a sheet, a Set); `K` (the clock and weather; a list of kinds in `makeThings`); `B` (buildings; the bowl; the sands' block; bands); `W` (the mass book; arrays in `makeTerrain`, `waters`, `covers`, `drawUnder`); `H` (heights; a canvas's height in `slideSheet`; the halo in `pickRing`); `G` (the ground book; the search's cost array); `near` (the grid query; a parameter of `findPath` and `stride`; a local in `hitAt`, `holdBack`, `covers`); `on` (the event door; the list of units on the ice; the tide's state); `fits`, `soft`, `lay`, `ring`, `spot`, `stamp`, `at`; `fell` (a tree felled; the event of a building fallen; the count gone through the ice).
- Five reaches: `reach` (a side's ground), `REACH`, `D.reach` (a wanderer's range), `CROSS.reach`, econ.js's own `REACH`.

---

## Looked for and not found

- A cut tree's tile left solid. `take` and `fell` free both `OCC` and `FOR`; there is one tree to a tile (`makeTrees`); trees have no room and do not grow back from a root (D378 has none for trees). The load writes the same arrays back.
- A walking speed that is not a number. `pace`'s square root goes negative only when a load nears the body's own weight; the heaviest walker's load is 20 kg on 70 (the 60 of a fishing boat goes the floating way).
- Units of measure mixed in movement: `stride` works in world units and writes metres (`u.walked`, `u.mps`) through `D.upm` both ways; `holdBack`'s gap is tiles times `D.tile`; the fog's cells and the tiles are kept apart by `cellK`.
- The tap falling on the wrong tile on hills: `hitAt` un-projects at the land's height and A10 lift is 0, so height does not move the picture.
- A list changed while walked, in this file: the ice tick, `unbuild`, the tide and the sea tick all copy `units` first.
- The frame loop spiralling: steps stop at D343 budget 12 ms and catchup 6, and leftover time is dropped (`if (acc >= DT) acc = 0;`).
- A building removed without the buildings' version moving: every removal in every file goes through `unbuild` (`BV++`).
- Faults in today's `vacant` / `toSpot` / claimed-spots grid and `dropFor`: none. A unit filed twice after taking a second spot is read by its present spot; the dead are skipped by `near`.
- The computers seeing through woods and hills: they do, by ruling (E992).
- His own units barred from woods by Go around: as ruled (E874); see P11.

## Outside my file, seen on the way

- combat.js: `u.cd -= dt; u.rp -= dt; u.sc -= dt;` for every unit: `rp` is NaN on all that never had one (357 of 571 in save-72), `cd` an ever larger negative number.
- econ.js `wallLine` (P9); books/art.js X98 gate (P10).
- "Units stand elsewhere after a reload": look in combat.js for places worked out again on `load` (a formation's slots), and at `hitBy`/`blk` coming back as loose copies (P6).
- menu.js: a unit left with `u.ice = CR.ask` waits at a wood's or lake's edge until the card is answered (`holdBack`: `if (R.ask) return u.side === ME;`): every way out of the card must clear it.

## What I read

- In full: 1 to 127 (start-up, books, frames, dice, coast, `makeGround`, `stamp`); 196 to 232 (`KIND`, `put`, `cluster`, start of `makeThings`); 386 to 512 (scars, the view, the door, `stat`, the loop, save, load, `pack`, `unpack`, storage, `slideSheet`, `draw`); 556 to 566 (`joinSet`, `stairOf`, `levelOf`); 1078 to 1300 (`build`, `unbuild`, ice, footing, pace, the search and its memory, regions, `walkTo`, spots, `stride`, `step`, `collide`, the grids, `spawn`, start of `makeUnits`), and 1157 to 1202 a second time after the lead's change; 1404 to 1418 (`lookOf`, `bldOf`, `bldSprite`); 1499 to 1514 (`climate`); 1640 to 1761 (sight, fog, shadows, the fallen, exposure, `sightOf`, the meter, `shed`, the camera); 1796 to 1832 (`drawBld`); 1940 to 2049 (the woods' sheet, `covers`, `drawThings`, touch, `hitAt`, `start`, `boot`).
- Skimmed (long lines cut, read for logic only): 128 to 195 (`makeTerrain`, `makeForest`); 232 to 300 (`makeThings`, roads, trees, shore).
- By search only: the `window.FK` object (2050 to 2051: its 289 names taken out by a script and searched for in every file); single lines found while tracing (tide and sands near 1491 to 1497, `sky` 1458, ruts 1559 to 1569).
- Not reached: 301 to 385 (the ground's painting); 513 to 555 and 567 to 1077 (the code-drawn art); 1301 to 1403 and 1419 to 1498 and 1515 to 1639 (things, events, weather's parts, the sea, lights); 1762 to 1795 and 1833 to 1939 (flames, boards, flags, the meadow).
