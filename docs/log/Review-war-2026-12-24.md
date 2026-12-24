# Review of the war side: ai.js and combat.js (Dec 24)

Read in full, in order: ai.js (323 lines) and combat.js (570 lines), against RULES.md, the E comments of the code judged, the D numbers used, and his logs of v224 (217 min) and v228 (74 min). Nothing was run: no browser, no profile. Every PERF entry is traced in code and sized from the books' own measurements, not measured.

## Summary

- 25 findings: BUG 14, PERF 4, FAIR 2, COPY 2, GRAMMAR 2, DEAD 1.
- Top five by harm to the player:
  1. W1 (PERF): a soldier who sees a foe he cannot walk to (across water, on a fallen bridge) searches up to 2,500 tiles every 3 s, each man for himself, and the "way through their buildings" search behind it runs to 200,000 tiles with no test for water. This fits minutes 67 to 74 of today's match best.
  2. W2 (PERF + BUG): every man who drowns, by any cause, makes his whole side ice-shy and re-searches the route of every marching man of that side, once per drowned man, in the same step.
  3. W5 (BUG): Hold still stops dead any marching man whose route has not been handed to him yet (up to 2 s after a tap on the map), so a quick map-then-Hold splits the group.
  4. W4 (BUG): a computer whose people ceiling stops its army short of its army ceiling never counts as "full", never settles for lower odds, and sits. Red, v224: 60 villagers, 105 soldiers, 180 of 180 people, aim 120, no wave from minute 135 to 175.
  5. W3 (BUG + PERF): a computer that loses a bridge piece lays the bridge again in the same turn, for ever, instead of going to ferries as its own comment says; "is across" is told when the pieces planned are up, not when a way exists. Today's log repeats one "laying a bridge" line up to 90 times.
- Every entry that can cost a slow step: W1, W2, W3, W7, W12 (one step each, large), W13, W19 (small, steady).
- Not found in these two files: why Hold cannot go straight to To the death (combat.js allows it; look in menu.js), and what destroys the computers' bridge pieces every few seconds (W3 is only the response to it).

---

## W1 · PERF · the chase that cannot arrive is searched again by every man, and the search through buildings has no ceiling worth the name

- combat.js, `toward`: `FK.walkTo(u, ...ringOf(u, t), u.focus === t ? undefined : D.chase)`; `thruWay`: `FK.searchPath(u.k, ...ringOf(u, t), D.tries.far, u, at)`; `breach`: `Object.assign(u, { target: null, aim: null, job: 'idle', rp: BR.wait * D.repath, shun: [t, K.t + BR.wait * D.repath] })`.
- What it does. A soldier's look picks the best foe in sight (`bestFoe`), reachable or not. `toward` searches with the chase budget (D147, 2,500 tiles). A search that names a budget skips both of findPath's protections (index.html `findPath`: `if (most != null) return searchPath(...)` comes before the remembered no-way and before the region test `apart`). When it fails, `breach` calls `thruWay`, which calls `FK.searchPath` directly with D230 far = 200,000 tiles, again with no region test: across water it opens every tile the man can walk plus every foe building. The answer is kept 3 s per target and side. Then the man is idle with that one foe passed over for 3 s (`shun`); at 3 s his look picks the same foe and it all runs again. `shun` is per man, so sixty men each run their own 2,500-tile search; `thruWay` runs once per distinct target.
- Should do. E1309: "a band of fifty does not search fifty times for a town behind walls" and "A goal on a piece of land no walker can reach from the start is refused at once, without the search". Neither holds for a chase. E2717 wants "one search per side and target", but that one search is the whole map.
- Size. D230's own note: marches that opened 800 to 18,000 tiles cost 16 to 164 ms in one step. So 2,500 tiles is some 5 to 20 ms a man, and a `thruWay` that fails is an island's worth of tiles (tens of thousands) to 200,000: a tenth of a second to more than a second, once per target every 3 s.
- In play. Today, from 69:51 a computer's men are at his bridge at A15 ("Your bridge is attacked" 494 times); pieces fall ("Your bridge has fallen" 21 times) and its men stand in sight of his towers with water between. Rules time goes from 10 to 13 ms a frame (minutes 69, 70) to 39 and 40 ms average (73, 74), with single frames of 505, 687 and 745 ms. His own archers on a shore do the same. Rivers maps too (E2712 already notes waves standing on a river bank).
- Smallest fix. (a) index.html `findPath` (not my file): run the `apart` test before the budget branch, so a capped search to other land is refused as an uncapped one is. (b) `thruWay`: budget `D.chase` (or D230 way) instead of `D.tries.far`; a way through a wall is near by nature (D400 through: "a way round of up to 20 tiles"). (c) keep the no-way on the target for the side (`t.noWay[side] = until`), read in the look where `u.shun` is read, so one man's failure serves the band.
- Confidence: high on the code path and the missing protections; medium that it is the whole of today's freeze (W2, W3 and W7 can each add a single slow step).

## W2 · PERF + BUG · each drowned man re-routes his whole side, and any drowning makes the side ice-shy

- combat.js, `FK.on('drown', (u) => { const side = u.side; die(u, null, 'drowned'); iceShy(side); })` and `iceShy`: `if (!FK.onIce(v) && goal != null) march(v, goal);`.
- What it does. `iceShy(side)` walks every unit of the side, sets `shy` for a season (D21, 1,440 s) and calls `march(v, goal)` at once for every one whose `job` or `then` is `march`. `then` stays `'march'` after a man arrives (line of `brain` that sets `job = 'hold'` leaves it), so men standing at their mark are included. It is called once per drowned unit: index.html `unbuild` fires `drown` for each man on a fallen span. k drowned at once with n marchers is k × n route searches in one step; only failed searches are remembered, found ones are searched again each time. The `cracking` event does the same per cracked tile.
- Wrong cause. E1017 and E796 are about ice ("They see their comrades fall through the ice"). Since E3400 a man also drowns by a span pulled down (`sank: 'span'`), a bridge overloaded (`'collapse'`), a ferry lost, the tide. The handler does not read `u.sank`, so a bridge piece shot from under a wave makes that side refuse ice for 24 minutes.
- In play. Today from minute 70: green lost 13, 5 and 1 soldiers to the water at his bridge, red 7 villagers. Thirteen at once with fifty men on the march is 650 searches in that step. In winter on Islands a side made shy this way cannot cross ice it could have crossed.
- Smallest fix. In the handler: `if (u.sank === 'ice') iceShy(side)`. In `iceShy`: once per side per step (a stamp on `SIDES[side]`), and instead of `march(v, goal)` clear the path and give the convoy's stagger (`v.path = null; v.rp = turnOf(n)`), which `brain` already picks up (`onMarch(u) && !u.path` ... `due(u.rp)`): the same spread a Move uses (D372).
- Confidence: high.

## W3 · BUG + PERF · a bridge given up is laid again the same turn, without end; "across" is told too early

- ai.js, `decideWar`: `if (m.bridge && bridgeWave(side, null, m.bridge.to)) return;` and later `if (!bid && !bridgeWave(side, to, best) /* E3046 */ && !seaWave(side, go, to, best)) m.cool[best] = t + WV.cool;`; `bridgeWave`: `if (S.length < b.sites.length || t - b.t0 > BG.wait) { m.bridge = null; return false; }` and `if (!left) { m.bridge = null; m.over = b.to; ... BW.across`.
- What it does. When a piece is lost the bridge is dropped and `false` returned; the same turn runs on to the wave, finds no route, and calls `bridgeWave` first, which plans the bridge again (pays for the missing pieces, tells him "laying a bridge"). No cool-off, no ferry. Each plan runs `crossing`, which looks at all 206,116 tiles and builds a small array or two for every water tile (`NB(k)` with `.filter`), then walks the water to depth 80.
- Should do. E3046: "if a piece is lost or the wait runs out it gives the bridge up and uses its ferries."
- Also. "Across" is told when every planned piece is up. The plan loop stops at the first piece that cannot be placed (`if (!s) break;`), so a short plan is announced as a bridge across. Today: 49:07 "Counter's bridge is across ... Their soldiers can walk to you", 49:09 "Counter are laying a bridge toward you, 1 pieces".
- In play. Today's news: "Counter ... 33 pieces, at Q17" 90 times from 50:23; "Mirror ... 44 pieces, at Q14" 50 times from 54:47 to 62:47; "20 pieces" 34 times. Each repeat is a piece lost, a whole-map look and the piece paid again. What destroys the pieces I did not find in these files (a site stands at a tenth of its health, D204; other sides' war boats shoot any foe building in reach, `boatBrain` → `foeBld`; the bridge load rule in index.html is another candidate).
- Smallest fix. In `bridgeWave`, when a bridge is given up set `m.noBridge = { [best]: t + WV.cool }` and skip planning for that foe until then, so `seaWave` gets its turn as E3046 says. Tell "across" only when `WAR.wayTo` from the hall to the mark holds; otherwise keep laying. In `crossing`, test the four neighbours inline instead of building arrays.
- Confidence: high on the loop and the early "across" (code and log agree); the cost of `crossing` is an estimate (20 to 50 ms on a phone).

## W4 · BUG · the army ceiling a computer can never reach keeps it from ever marching at lower odds

- ai.js, `decideWar`: `bp <= (WAR.armyOf(side).length >= cap(side) - WV.full ? Math.min(bold, WV.settle) : bold)`; `cap`: `Math.min(D.armyMax, per(side).armyCap + AT.armyAge * SIDES[side].age + chest(side))`; `thinking`: `vs.length > Math.min(P.vills, D.popMax - aim(side))`.
- What it does. Since E3633 a rich side's ceiling rises to D226 (120). It stands villagers down to `D.popMax - aim` = 180 - 120 = 60, which leaves room for 120 soldiers only if the side has nobody else. It has a scout, priests, medics, caravans, a spy, Pioneers, boats. So the army stops at 180 - 60 - the others, about 105, and `armyOf.length >= cap - 2` (118) is never true. It then needs its full `bold`, and its ally's men no longer count once the ally has fallen.
- Should do. D289: "within full of its army's ceiling it settles for settle odds". The ceiling meant is the army it can have.
- In play. v224: Red at 60 villagers, 105 to 112 soldiers, people 180 of 180, aim 120, goal army, from minute 106; its last wave ended at 135 (its ally Green fell at 136); no wave to minute 175, with 12,000 to 19,000 wood banked.
- Smallest fix. Count the side as full when it cannot grow: `full = armyN >= cap(side) - WV.full || ECON.popOf(side) + WV.full >= D.popMax`. Separately, the villager floor should leave room for the others: `D.popMax - aim(side) - (popOf - villagers - soldiers)`.
- Confidence: high on the arithmetic and the log; medium that odds, not a cool-off, were what held Red (the log does not carry its odds).

## W5 · BUG · Hold stops dead a marching man who has not been handed his route yet

- combat.js, `holdThere`: `const go = S.filter((u) => marching(u)); for (const u of go) u.holdNext = true; hold(S.filter((u) => !go.includes(u)));` with `marching = (u) => onMarch(u) && !u.target && !!u.path`.
- What it does. A Move gives a route at once only to men who can join the leader's route (`dress` → `join`). The rest get `u.rp = turnOf(n)` = n × 0.05 s, up to 2 s (D372), and no path until then: all of them on a short Move (the leader starts within the formation's reach of the spot, so there is no shared route), and on a long one those more than 12 tiles from the route or already near the spot. Shooters sort last, so they wait longest. Hold in that window finds `u.path` empty, calls them not marching, and holds them where they stand; the men with a route walk on.
- Should do. E3641: "A soldier on the march with no foe is not stopped by Hold: he is marked to hold where he comes to rest".
- In play. Tap the map, tap Hold within a second: part of the group stops, part goes. This is his "sometimes".
- Smallest fix. In `holdThere` use `onMarch(u) && !u.target` (drop the path test there only; `marching` keeps it for the column shape and pace).
- Confidence: high.

## W6 · BUG · the hold mark is not honoured at every place a man comes to rest, and it outlives a rout

- combat.js. `rest(u)` (the one place the mark is applied) is called from two lines of `brain` only. Not called where a march ends otherwise: `unjam`: `Object.assign(u, { path: null, goal: u.k, job: 'hold', jams: 0 })`; `brain`: `if (!FK.walkTo(u, atK(u.goal), u.goal)) u.job = 'hold'; /* E2684 */`; `breach`: `Object.assign(u, { job: 'hold', goal: u.k, path: null })`. Not cleared by breaking: `nerve` (`job: 'rout', routAt: K.t, ... broke: true`), `fallOut`, `steady` leave `holdNext`.
- Also. A man already on Hold (`stand`) who is told a target ends that fight as `job: 'idle'` with `stand` still set (`rest` looks only at `holdNext`); within D235 (32 tiles) of home the idle rule then walks him back to his place in the yard.
- Should do. E3641: "he is marked to hold where he comes to rest ... Release, Retreat, Fall back, Ambush and breaking take it off".
- In play. A marked man jammed in a crowd, or with no way on, stands unheld (he chases, he can break); a marked man who broke and rallied is put on Hold at the Town Center the next time a fight of his ends; a held group sent at a target near home drifts back to the yard. Together with W5: "a held group sometimes keeps its hold after a move and sometimes not".
- Smallest fix. `rest = (u) => { if (u.holdNext || u.stand) hold([u]); }`, call it at the three stops above, and add `holdNext: false` to the break in `nerve`. One thing to check with it: `hold` drops the man's order (`ord: null`), so a held group that arrives would leave its order before "arrived" is said.
- Confidence: high for the missing calls; medium for how often he meets them.

## W7 · BUG + PERF · "ferries are in hand" is answered when nothing was queued

- ai.js, `seaWave`: `if (F.length < need) { const [d] = trainers(side, c).filter((x) => ECON.launch(x, c)); if (d && mine(side, is(c)) < need) ECON.queue(d, c); return !!d; }`.
- What it does. Returns true whenever a Dock with a berth exists, whether or not a Ferry could be queued. With the people ceiling reached (W4: 180 of 180) or the price short, `ECON.queue` fails every turn; the caller sets no cool-off, so every turn (1 to 2 s) repeats the whole attempt: the route search, up to seven wall searches, `crossing` (W3), the Dock look. And the side weighs no other foe meanwhile.
- Should do. E2711: "A rival no route reaches now is left alone cool s, so the next turn weighs another."
- Smallest fix. `const have = mine(side, is(c)); return have >= need || (!!d && ECON.queue(d, c));`.
- Confidence: high on the logic; not seen in a log.

## W8 · FAIR · every side's orders are judged from the player's seat

- combat.js, `order0`: `theirs = t && t.side !== ME`, `if (theirs && SIDES[t.side] && !atWar(ME, t.side)) { say(WO.foeFirst); return null; }`, `if (!(t && t.side !== ME) && toDeath(u)) u.heart = null;`.
- What it does. `WAR.order` is the door the computers use too (ai.js `lure`: `WAR.order(bait, lead)`; `decideWar`: `WAR.order(top, aim)` for men on a foe's wall). A computer's order at one of his men or buildings is not "theirs", so it runs as a Move to that tile (no told target; it works only because men who arrive look round). A computer's order at another computer he is at peace with is refused, and he is shown "foe first" for something he did not do. The orders made are put in `ORD`, the player's order list; `ordersTick` then drops them and fires `ended`.
- Should do. RULES: "whatever one can do all can do"; E241: the AI "acts only through ECON and WAR, the same doors as the player".
- Smallest fix. `const me = S[0].side`; use `t.side !== me`, `atWar(me, t.side)`, speak only when `me === ME`, and add to `ORD` only for ME.
- Confidence: high on the code; low on harm (the start stance is war, so the refusal needs a peace of his).

## W9 · BUG · a wave that is only being shot counts as fighting, so it stands and dies

- ai.js, `decideWar`: `if (out.some((u) => u.job === 'fight' || t - of(u.hurtT) < WV.fight) || d < w.d - WV.step * D.tile) { w.d = Math.min(w.d, d); w.pt = t; }` and `lost = ... out.every((u) => u.job === 'hold' && !u.path && t - of(u.hurtT) >= WV.fight)`.
- What it does. `hurtT` is set on the man struck (`hit`: `t.hurtT = K.t`). One arrow into one man every 30 s keeps the stall clock at zero and keeps "lost" false. A wave at a stone wall with nothing it may strike (`foeBld` skips what it cannot hurt) therefore stays under the towers until 65% are dead and it goes home "broke".
- Should do. D289 says "nor a blow within fight s"; a blow taken with none given is not progress. E3654 already narrowed the Pioneers' hold on the clock for the same reason.
- In play. v224: red's and green's waves at his walls end 87 → 30, 72 → 31, 71 → 24, 47 → 16.
- Smallest fix. Count blows given: `u.job === 'fight' && u.target && canStrike` (export a `WAR.striking(u)`), and drop `hurtT` from both tests.
- Confidence: medium (a ruling may want waves to stand; the comment's wording does not say which blow).

## W10 · BUG · Rival mode can file one match twice

- ai.js, `file`: `if (!G || G.filed) return; G.filed = true; dropJ(RK.now);` and `rivalStart`: `if (isRec(old) && !old.filed) sane(() => file(old, RW.ends.left));`; load: `REC = isRec(M.rec) ? M.rec : fresh();`.
- What it does. "Filed" lives on the record in memory. A new match begun while an old one is unfinished files the old one as left; the old one's save still holds its record unfiled, so continuing it and finishing it files it again. Nothing compares seeds.
- In play. Today's playbook: "Rivers · 217 min · won · Rival" and "Rivers · 141 min · left · Rival", same walls (386), towers, first strike (73) and plans. That one match now holds two of his rolling three, and its lessons were tallied twice (`open>siege` stands at 2.32 tried).
- Smallest fix. In `file`, take out any kept play with the same seed before adding (`plays().filter((g) => g.seed !== G.seed)`), and if one was there skip the fade, the count of games and the lesson tally, replacing its line of history.
- Confidence: high that nothing prevents it; medium on the exact taps that led to it.

## W11 · BUG · "does he wall" is a vote of the last three matches, short ones included

- ai.js, `readHabits`: `walls: sum(L.map((s, i) => (s.walls >= RV.walled ? w[i] : 0))) > W * D.place.half`.
- What it does. When the Rivers match was dealt the three on record were Plains 123 min (184 wall pieces), Coast 15 min (0) and Desert 30 min (0). Weights 1, 0.8, 0.64: walled weight 1 of 2.44, under half, so "open", and the Counter took `open>siege`. A match of 15 minutes votes as loudly as one of two hours.
- Should do. E3039: "whether he walls". A match too short for him to have walled says nothing about it.
- Smallest fix. Let a match vote only if it lasted past the minute he first has walls in the matches where he walls, or simpler: weigh each vote by its minutes (`w[i] * s.lasted`).
- Confidence: high (recomputed from the log's own records).

## W12 · PERF · one slice of a computer's turn runs five systems

- ai.js, `thinking`: `posts(side, P); man(side, h); alarmed(side, h); lure(side, h); if (P.bold < AT.never) decideWar(side, P); if (!WAR.waves[side]) chokeClaim(...)` with no `yield` between.
- What it does. The turn is cut into about 45 slices of a few ms (D339), but this one holds wall manning (`wallMen` → `atopNet`, `postOn`, a route per stair), the lure (`coverNear`, `dress`), the whole of `decideWar` (a route for the wave, `wallTo` with up to seven more, `crossing`, `seaWave` → `landing` with three more) and the choke.
- Smallest fix. A `yield` after each of the five calls; inside `decideWar` nothing can yield, so W3 and W7 matter most there.
- Confidence: high on the structure; size not measured.

## W13 · BUG · the site sweep sends for a builder for every far bridge piece every 3 s

- ai.js, `thinking`: `for (const b of blds(side)) if (!up(b) && !ECON.wallish(b) && !vs.some((u) => u.target === b)) ECON.autoBuilder(side, b);`.
- What it does. A bridge's pieces are sites nobody targets (the crew holds them in `u.sites`, in order). The sweep calls `autoBuilder` for each; the villager picked cannot reach a piece out over the water, is left idle with that piece as his target, and is picked again for the next. With no idle villager the pick sorts all the side's villagers by what they earn, and each of those looks through every thing on the map for a drop-off (`forageNow` → `FK.dropFor` → `closest`).
- Should do. E3046: "a new crew is found only when nobody is at work on the bridge, so it does not pull its gatherers back and forth."
- Smallest fix. Skip sites that are in `m.bridge.sites` (or any Span) in the sweep.
- Confidence: high on the code; the cost is small beside W1 to W3.

## W14 · BUG · a plan with engines and no workshop, and a site that cannot be placed fails without a word

- ai.js, `thinking`: `if (P.siege && sg < P.siege + Math.floor(armyN / SG.per)) { ... train(side, pick); }` and `raise`: `if (!ECON.canPay(...) || ECON.capWhy(side, code)) return null; const at = spot(...); if (!at) return null;`.
- What it does. `train` does nothing when no building trains the pick. D303's fort has `siege: 1` and no BM4 in `build`. E3656 (today) raises a workshop once a wave has met a wall; a fort that never meets one still never has an engine. And `raise` returns null alike for "cannot pay", "may not", "no room in the ring" and "plan refused"; the build ring is 9 to 21 tiles (D178) and never widens.
- In play. v224, Red: goal BP2 from minute 27 to 177 and BTC2 from 90, neither ever built, with 12,000 wood and 9,000 stone; no research of the Siege line in 177 researches, so no workshop in 202 minutes.
- Smallest fix. In the engine step, when `trainers(side, pick)` is empty, raise `trains(pick)` as the Pioneers' step raises its shop. In `raise`, when the ring has no room, search on to `D.ai.reach`; keep the reason in `mind[side].why[code]` so the log can show it.
- Confidence: medium (the cause of the unbuilt BP2 is inferred: it was not price).

## W15 · BUG (suspicion) · ground is asked "can anyone stand here" with no one named, so standing woods read as solid for soldiers

- combat.js, `atK`: `nearK(q, k, FK.walkable(k) ? 0 : D.near.goal)`; `dress`: `ok = g >= 0 && FK.walkable(g) && !took.has(g)` and `beside`; `brain`: `nearK(u.k, u.goal, FK.walkable(u.goal) ? D.near.held : D.near.goal)`.
- What it does. `walkable(k)` without a unit refuses a tile in woods (index.html `woodsIn(undefined)` is false), though a person or a rider may walk there (D360 enter). A Move into woods is counted as arrived within 4 tiles of the spot, places in the formation that fall on trees are moved out or all given the middle tile, and the men stop at the trees' edge.
- In play. Possibly his "stopped as at an invisible wall" where woods were partly cut: the trees left still read as solid for the place, not for the path. I could not tie it to the cut tiles themselves; that part is index.html.
- Smallest fix. Pass the man: `atK(k, u)`, `FK.walkable(g, u)`, `FK.walkable(u.goal, u)`.
- Confidence: low to medium.

## W16 · FAIR · Hard cannot think faster than Normal

- ai.js, tick: `clock[side] += dt; if (clock[side] >= DF.react) { clock[side] -= DF.react; FK.task('think' + side, ...)`; index.html `task` drops a turn whose side already has one queued; D339 gives 4 slices a step, 120 a second.
- What it does. A turn is about 45 slices; three computers need about 135, so a round takes a little over a second. Normal asks for a turn each second and about gets it; Hard asks each half second and every other request is dropped.
- Should do. D304: "Easy, Normal, Hard are thinking speed only".
- Smallest fix. His to rule: say so on the Start card, or give Hard's turns two slices a look.
- Confidence: medium-high (counted, not timed).

## W17 · BUG · a site shot down pays its destroyer as a finished building does

- combat.js, `die`: `for (const [y, n] of Object.entries(D.cost[t.code] || {})) ECON.earn(by.side, y, Math.floor(n * D.plunder), 'loot');`.
- What it does. No look at `t.done`. A site stands at a tenth of its health (D204 start), so a quarter of its price (D233) is had for a tenth of the work: 44 bridge pieces, or his wall laid ahead.
- Smallest fix. `n * D.plunder * t.done` (a site not begun pays nothing).
- Confidence: high.

## W18 · BUG · some of a computer's soldiers keep a place of their own and never join a wave again

- ai.js, `freeOf`: `.filter((u) => !u.goal && !u.drill && !u.esc && ...)`. Places that leave `goal` on a computer's soldier outside a wave: econ.js `levy` (`WAR.march(u, FK.tileAt(k.bx, k.by))`), combat.js `backOff` (`march(u, ...)`), `breach` (`job: 'hold', goal: u.k`), the lure's bait still fighting when the lure ends.
- Should do. E2823 fixed this for a rallied man: "he never joined a wave again, yet still counted toward his side's army".
- Smallest fix. In the turn's own sweep (the line under E688), a soldier of a side with no wave who holds with nothing to do for `DP.help.stay` s is made idle with `goal: null`, as drill and help are.
- Confidence: medium.

## W19 · PERF (small, steady)

- combat.js `drop`: `const M = atopNet()` runs for every man on a wall with no target, every step: all buildings walked and a Map built each time. index.html `FK.atopAt` already keeps that map by the land's version. Fix: keep `atopNet` by `FK.blds()` identity or use the shared one.
- combat.js `flee`: `const h = safeOf(u)` every step for every broken man; `safeOf` filters all buildings and, for each healing one, all units. Fix: once per look (`u.sc`), kept on the man.
- combat.js `nerve`: `FK.bldsNear(...)` for shelter every step for every soldier with no target, even at full nerve. Fix: skip when `u.mor >= full`.
- ai.js and combat.js call `fromBook('words')` inline (`fromBook('words').end.sides[side]` four times, `.realm`, `.list.and`, `.controller.why.noWay`, `.say`); `fromBook` rebuilds the whole 173 KB book on each call, and `leagueTick` does it twice every 10 s. Fix: the constants already there (`SN`, `RW`, `BW`, `WD`, `WO`).
- ai.js `thinking`: `(y === WOOD ? whole() : things()).filter(...).reduce(...)` walks every thing on the map, trees included, for each yield with a crew, every turn. Fix: once per `AT.site` seconds, or ask `ECON.bestFind`.
- Confidence: high on each; none is a freeze alone.

## W20 · COPY · eight hand-written "clear this soldier's orders" lists

- combat.js: `hold`, `homeAll`, `ward`, `feign`, `fallOut`, `callOff`, `convert` (the `Object.assign(t, { side: u.side, job: 'idle', ...` list), `order0`'s stand branch; each names its own subset of target, focus, aimT, was, sent, ord, co, rb, goal, drill, wall, stand, holdNext, mute, amb, hid, esc.
- Should be. E2819: "One reset for every order ... what an older order left on a soldier is cleared by the next one, whichever it is." There is no one reset; the lists have drifted (`fallOut` leaves `holdNext` and `aimT`; `hold` leaves `drill`, `mute`, `amb`; `ward` leaves `stand`, `holdNext`, `rb`). W6 is one of its children.
- Smallest fix. One `clear(u, keep)` with the full list, each caller naming only what it sets after.
- Confidence: high.

## W21 · DEAD · exported and never called by the game

- combat.js. The missions: `send`, `go`, `callHome`, `everyHome`, `reinforcePlan`, `reinforce`, `MS`, `mUnits`, `out`, and the half of `ordersTick` that walks `MS` every beat. The old Fall back: `fallBack`, `fallTick` (run every beat), `u.fall`, `u.fb` (read in `damage`, `nerve`, `brain`); Fall back is `step(S, -1)` since E2767, as he asked. `holdAfter` (a near copy of `holdThere`). Stand: `stand`, `DIRECTS.wall`, `narrowAt` for it, and every `u.wall` test (`temperOf`, `shapeOf`, `tradeOf`). The squad dial: `cycle`, `plan`, `lack`, `squad`. `wayTo`, `unjam`, `formHome`, `bestFoe`, `canBeat`, `worth`, `chance`, `freeWhy`, `sendable` are exported for nobody. tools/ uses `fallBack`, `stand` and `wayTo` in tests only.
- ai.js. Unused parameters: `landing(side, ...)`, `pioneerTick(side, ...)`.
- Confidence: medium (checked by search across index.html, econ.js, menu.js, ai.js, sound.js and tools/).

## W22 · COPY · the same thing twice

- combat.js `routing` and `broken` are the same test letter for letter.
- combat.js `foesNear` (his side) and `foesBy` (any side); `drillHold` picks between them by side.
- combat.js `safeOf` and `toTent` hold the same filter-and-sort for the nearest healing building with room; `shopOf` is the third.
- "The tile of a thing": ai.js `tileOf`, combat.js `kOf`, combat.js `tileOf`. "Add up": ai.js `total` and `sum`, combat.js `sum`. "Alive": `alive`, `up`, `standing`, `live`, and `!u.gone && u.hp > 0` written out some fifteen times in ai.js.
- combat.js `atopNet` and index.html `FK.atopAt`'s map.

## W23 · GRAMMAR · names

- One name, two meanings across the two files: `struck` (ai: what a wave strikes; combat: was hit just now), `lure`, `mine` (ai: count my units; combat: is his squad man; also `u.mine`, a wall being dug), `fresh`, `home` (ai: the seat; combat: seat or any building; a soldier's `u.home` is his place in the yard).
- Shadowed in place: ai.js `home` inside `ferryWave`, `live` inside `lure` and `pioneerTick`, `left`, `crew`, `stock` (the loop's fifth item hides the function), `man`, `N` declared again in four functions; combat.js `near`, `mine`, `out`, `up` (a parameter of `rig` and `plan`), `walkTo` and `plan` (also FK's and ECON's), `rest` (beside `FK.rest`, the list of things).
- Book constants used hundreds of lines above where they are declared (`ZE`, `MB`, `TH`, `FR`, `WW`, `CV`, `SA` in combat.js; `DP`, `ME` in ai.js): legal, hard to read.
- `job: 'rout'` means both broken and walking home; `status` then calls the second "rally".

## W24 · GRAMMAR · words and numbers typed in code

- combat.js types the class names (`clsOf(u.code) === 'Riders'`, `'Engines'`, `'Foot'`, the tags `'elephant'`, `'ranged'`, `'civ'`) where ai.js reads the same ones from the book (`WV.riders`, `AT.siege.cls`). `SHAPES` is a list of six formation names typed in a filter.
- Two is spelled seven ways to stay inside the letter of rule 1: `half()`, `D.place.half`, `D.draw.half`, `2 * Math.PI`, `Math.PI + Math.PI`, `1 + 1`, `s + s`; and `0.5` is typed in `slots` and `formHome`.

## W25 · BUG (small) · a list changed while it is walked

- combat.js, `mines`: `for (const u of units()) ... die(b, u)`. `die` of a wall piece runs index.html `unbuild`, which can kill men standing on it (`WAR.die(u, null, 'fall')`), and that splices the live `units` list under the loop: the man after each removed one is skipped that step. Fix: `units().slice()` as the other loops do.
- Confidence: high; harm small.

---

## Looked for and not found

- Division by zero: `dir`, `mixOf`, `chest`, `routeK`, `runsOut`, `odds` are guarded; `convoy` on an empty list would throw, and every caller checks first.
- Tiles against world units, seconds against minutes: every `gap`/`edgeDist` (tiles) and `dist`/`far` (world units) comparison I checked has the right side in the same unit.
- Save and load: war state (`waves`, `ORD`, `MS`, `rel`, `SQ`, `raid`, `pirateAt`) and the AI's (`clock`, `rings`, `claimT`, `helped`, `league`, `mind`, `hand`, `rec`) are kept; what is not kept is a cache that rebuilds. References to things survive (index.html `pack`).
- A soldier on Hold breaking: he cannot (`grit` is 0 for `u.stand`). What breaks is a man shown as holding who is only standing after a Move, or one marked to hold and still walking (W6).
- Fall back as Advance backward: it is (`step(S, -1)`, same facing, holds where it stops).
- Allies marching together: they do, on the same mark at the same minute (v224: red and green at E16, E19, E16 at 109, 115, 126). Two sides of one town it is not; that is E2773's rule, not a fault.
- Ferrying past a wall: by rule the ferry is the last resort (E2918: "nor a wall to breach on the way"), and since E3648 any Pioneer makes every wall breachable, so no wave sails round one. A ruling, not a bug.
- Horse archers ignoring orders: nothing beyond what E3642 mended yesterday.
- Hold straight to To the death: combat.js sets and keeps it; the refusal, if any, is in menu.js.
- A computer getting something he cannot: the two I saw (the free Mill and Farm, the villager stood down for a soldier) are his rulings (D342, E3633).

## Outside my two files, seen on the way

- index.html `findPath`: a search with a budget skips the region test and the remembered no-way (the root of W1).
- index.html `woodsIn`: his own units may not enter woods at all while his ice choice is "around".
- index.html `dropFor` → `closest` walks every thing on the map; econ.js `byNow` calls it once per villager.
- Something destroys the computers' bridge pieces every few seconds (W3).
