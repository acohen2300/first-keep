'use strict';
// E241
window.AI = (() => {
const { D, B, SIDES, N, isIdle } = FK;
// E170
const whole = FK.things, things = FK.rest, units = FK.units, Y = ECON.YIELDS, [FOOD, WOOD, GOLD, STONE, IRON] = Y, A = D.ai, AT = A.turn, MX = A.mix, RG = A.ring, WV = A.wave, SV = A.save, CO = AT.counter, EC = AT.econ, [MINUTE] = D.minute;
const clock = SIDES.map(() => 0), rates = new Map(), mind = SIDES.map(() => ({})), of = (x) => x || 0, per = (side) => dealt(side); // E1401
const home = FK.seatOf, born = (h) => FK.trains(h.code)[0]; // E242
const bought = FK.bought; // E243
const [HOUSE] = bought('House'), [WALL] = bought('Line'), [GATE] = bought('Gate'), [WONDER] = bought('Wonder'), [MARKET] = bought('Trade'), [PASTURE] = bought('Flock'), [POST] = bought('Post'), TOWER = A.tower;
const WP = D.ai.walls, rings = new Map(), TK = FK.TK, SHOP = Object.keys(D.makes).find((c) => D.makes[c][EC.beer]);
const camps = Object.fromEntries(Y.map((y) => [y, bought('Drop-off').find((c) => !FK.ticked('Shore').includes(c) && (FK.SH[c].drop || []).includes(y))])); // E244
const dist = FK.dist, tick = (c, k) => FK.has({ code: c }, k), kindOf = (k) => Object.keys(D.train).find((c) => tick(c, k) && tick(c, 'Walk'));
let DF;
const V = A.vary, U = A.unstick; let hand = null; // E1400
function deal(seed) { const r = FK.NS_rng(seed + V.seed), span = ([lo, hi]) => lo + r() * (hi - lo), one = (xs) => xs[Math.floor(r() * xs.length)]; for (let n = V.burn; n > 0; n--) r(); // E1400
  const H = SIDES.map((_, side) => { if (!A.pers.of[side]) return null; const name = one(V.pick), P = { ...structuredClone(A.pers[name]), name, vills: U.vills[name] }; // E1400
    for (const [k, R] of Object.entries(V.by)) { const f = (x) => (Number.isInteger(x) ? Math.round(x * span(R)) : x * span(R)); if (k in P) P[k] = Array.isArray(P[k]) ? P[k].map(f) : f(P[k]); } // E1400
    for (const [k, c] of Object.entries(V.flip)) if (r() < c) P[k] = !P[k]; // E1400
    if (r() < V.shuffle) for (let i = P.goals.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [P.goals[i], P.goals[j]] = [P.goals[j], P.goals[i]]; } // E1400
    return Object.assign(P, { likes: one(V.likes), liking: span(V.liking), foe: one(D.players.filter((q) => q !== side)), grudge: span(V.grudge) }); }); // E1400
  for (const P of H) if (P) Object.assign(P, { face: [one([1, -1]), one([1, -1]), one([false, true])], strike: one(V.strikes) }); return H; } // E2460
const SN = fromBook('words').end, SN0 = [...SN.sides], naming = () => { const seen = {}; SN.sides.splice(0, SN.sides.length, ...SN0); hand.P.forEach((P, side) => { if (!P) return; const w = SN.byPers[P.name] || SN0[side]; SN.sides[side] = seen[w] ? `${SN.colours[side]} ${w}` : w; seen[w] = true; }); hand.P.forEach((P, side) => { if (P && P.role) SN.sides[side] = fromBook('words').rival.names[P.role]; }); /* E3040 */ }; // E2692
const dealt = (side) => { const sd = FK.seed(); if (!hand || hand.seed !== sd) { hand = { seed: sd, P: deal(sd) }; naming(); } return hand.P[side]; }; // E1401
// E245
function spot(code, bx, by, rmin = 0, side, rmax = D.ai.reach) { const n = B[code][1], [sx, sy] = FK.fromBoard(bx, by), ci = Math.floor(sx / D.tile - n / 2), cj = Math.floor(sy / D.tile - n / 2), [fx, fy, cols] = (per(side) || {}).face || [1, 1, false], at = (a, b) => (cols ? [ci + fx * b, cj + fy * a] : [ci + fx * a, cj + fy * b]); // E2461
  for (let r = rmin; r < rmax; r++) { const ok = []; for (let j = -r; j <= r; j++) for (let i = -r; i <= r; i += j === -r || j === r ? 1 : 2 * r) { const [x, y] = at(i, j); if (ECON.canPlace(code, x, y, side, true, true)) ok.push([x, y]); } if (ok.length) return ok[Math.floor(FK.NS_rng(FK.seed() * MX.seed + (side ?? 0) * MX.side + [...code].reduce((h, c) => h * MX.char + c.charCodeAt(0), 0) % MX.mod + count(side, code) * MX.count)() * ok.length)]; } return null; } // E2687
function raise(side, code, bx, by, rmin, rmax) { if (!ECON.canPay(side, D.cost[code] || {}) || ECON.capWhy(side, code)) return null; const at = spot(code, bx, by, rmin, side, rmax); // E686
  if (!at) return null; const t = ECON.plan(side, code, ...at, true); if (!t) return null; let n = 0; for (const u of ECON.villagersOf(side).sort((a, b) => dist(a, t) - dist(b, t))) if (n < D.ai.builders && (isIdle(u) || u.job === 'wait' || ECON.jobOf(u) !== 'build')) { ECON.buildAt(u, t); n++; } return t; }
function wallPlan(h) { const H = D.place.half, R = WP.ring + H, ci = h.i + h.n * H, cj = h.j + h.n * H, mid = FK.MID / D.tile, base = Math.atan2(mid - cj, mid - ci), off = new Map(); let pi = null, pj = null; // E331
  const add = (i, j) => { const a = Math.atan2(j + H - cj, i + H - ci) - base; if (!off.has(j * N + i)) off.set(j * N + i, Math.abs(Math.atan2(Math.sin(a), Math.cos(a)))); };
  for (let s = -WP.steps; s <= WP.steps; s++) { const a = base + s * WP.step, i = Math.floor(ci + Math.cos(a) * R), j = Math.floor(cj + Math.sin(a) * R); if (pi !== null && i !== pi && j !== pj) add(i, pj); add(i, j); [pi, pj] = [i, j]; }
  const ks = [...off.keys()], gates = ks.slice().sort((a, b) => off.get(a) - off.get(b)).filter((k, n) => n < WP.gates); return [...gates.map((k) => [k, GATE]), ...ks.filter((k) => !gates.includes(k)).map((k) => [k, WALL])]; }
// E434
const AB = D.choke.ai, CK = D.choke, claimT = new Map();
function gapOnRoad(a, b) { const T = D.tile, L = dist(a, b), ux = (b.bx - a.bx) / L, uy = (b.by - a.by) / L, open = (x, y) => FK.walkable(FK.tileAt(x, y)); let best = null;
  for (let t = AB.from * T; t < L * D.place.half; t += AB.step * T) { const x = a.bx + ux * t, y = a.by + uy * t; if (!open(x, y)) continue; let w = CK.min;
    for (const s of [CK.min, -CK.min]) for (let i = CK.min; i <= AB.max && open(x - uy * s * i * T, y + ux * s * i * T); i++) w++;
    if (w >= AB.min && w <= AB.max && (!best || w < best.w)) best = { x, y, w, f: [ux, uy] }; }
  return best; }
function chokeClaim(side, enemy) { const t = FK.K.t; if (claimT.get(side) > t) return; claimT.set(side, t + AB.every); const k = home(side), f = home(enemy); if (!k || !f) return; // E435
  const foot = WAR.armyOf(side).filter((u) => isIdle(u) && !u.target && !AB.not.includes(FK.SH[u.code].class)); if (foot.length < AB.foot) return; const g = gapOnRoad(k, f); if (!g) return;
  WAR.dress(foot.filter((_, i) => i < g.w * AB.files), FK.tileAt(g.x, g.y), 'choke', { t0: t, until: t + AB.hold, cols: Math.min(CK.max, Math.max(CK.min, g.w)), f: g.f }); }
// E525
const total = (xs, f) => xs.reduce((n, x) => n + f(x), 0), pos = (x) => Math.max(0, x), up = ECON.up;
const blds = (side, code) => FK.blds().filter((t) => t.side === side && (!code || t.code === code)), count = (side, code) => blds(side, code).length, rising = (side, code) => blds(side, code).some((t) => !up(t));
const ready = (side, code) => blds(side, code).filter(up), lineOf = (t) => of(t.q && t.q.length), trainers = (side, code) => ready(side).filter((t) => FK.trains(t.code, side).includes(code)).sort((a, b) => lineOf(a) - lineOf(b));
const train = (side, code) => { const [b] = code ? trainers(side, code) : []; return !!b && ECON.queue(b, code); }, queued = (side, ok) => total(blds(side), (t) => (t.q || []).filter((c) => FK.SH[c] && ok(c)).length);
const mine = (side, ok) => units().filter((u) => u.side === side && ok(u.code)).length + queued(side, ok), inArmy = (side) => mine(side, ECON.soldier), is = (c) => (x) => x === c;
// E526
const left = () => pos(ECON.bell() - ECON.time()), probe = (side, wild, h = home(side)) => ({ kind: 'unit', code: born(h), side, bx: h.bx, by: h.by, wild });
function rateFrom(side, y, wild) { const id = [side, y, !!wild].join(), m = rates.get(id); if (m && (FK.K.t - m.t < D.beats.slow[0] || rates.at === FK.K.t)) return m.r; // E682
  const u = probe(side, wild), t = ECON.bestFind(u, y), r = of(t && ECON.forage(u, t, FK.dropFor(u, y))); rates.set(id, { t: FK.K.t, r }); if (m) rates.at = FK.K.t; return r; }
function plotPays(side, code) { const h = home(side), y = A.plots[code], [, n] = B[code], t = { kind: 'bld', code, side, done: 1, make: y, fert: D.soil.full, n, bx: h.bx, by: h.by + total(RG.plot, Number) * D.place.half * D.tile };
  const plot = ECON.forage(probe(side), t, FK.dropFor(t, y)), wild = rateFrom(side, y, true); return plot > wild && (plot - wild) * left() > ECON.sumCost(D.cost[code]); }
function needOf(side, vs, cost, draw) { const s = SIDES[side], plan = {};
  for (const y of Y) { const on = vs.filter((v) => ECON.jobOf(v) === y), got = on.map(ECON.forageNow).filter(pos), rho = got.length ? total(got, Number) / got.length : rateFrom(side, y), inc = on.length * rho - of(draw[y]), short = pos(of(cost[y]) - s.store[y]);
    plan[y] = { n: on.length, rho, inc, short, t: short && (pos(inc) ? short / inc : Infinity) }; }
  return plan; }
function runsOut(side, y, P, n, demand, hold, until) { const gap = demand - n * P.rho; if (!pos(gap)) return false;
  const lead = (pos(P.rho) ? Math.ceil(gap / P.rho) : Infinity) * DF.react + FK.stat(born(home(side)), side, 'carry') / Math.max(AT.tiny, P.rho);
  return (SIDES[side].store[y] - of(hold)) / gap < Math.max(lead, of(until)); }
const famineNear = (side, plan, eat) => runsOut(side, FOOD, plan[FOOD], plan[FOOD].n, eat);
// E527
const peaceAll = ECON.peaceAll;
const cap = (side) => Math.min(D.armyMax, per(side).armyCap + AT.armyAge * SIDES[side].age), aim = (side) => Math.ceil(cap(side) * (peaceAll(side) && ECON.time() < WV.fill ? DP.stand : 1)); // E2775
const RP = A.ramp, ramping = (n, t) => n < RP.to && t < RP.until, owed = (n) => (Math.min(n, RP.turn) - Math.min(n, RP.from)) / RP.per + (n - Math.min(n, RP.turn)) * RP.late, levy = (ramp, threat, saving, army, n, early) => (ramp ? threat || army < owed(n) : !saving && n >= early); // E2788
const trains = (code) => Object.keys(D.trains).find((c) => FK.trains(c).includes(FK.SH[code].replaces || code));
function goalOf(side, P, saving) { const s = SIDES[side], n = inArmy(side), age = { what: 'age', cost: ECON.ageCost(side) }, skip = mind[side].skip || {}, off = (w) => of(skip[w]) > FK.K.t; if (saving) return age; // E1402
  for (const g of ECON.time() < WV.fill ? P.goals : ['army', ...P.goals.filter((x) => x !== 'army')]) { if (off(g)) continue; if (g === 'age' && age.cost && !s.aging) return age; // E1402
    if (g === 'army' && n < aim(side)) { const [first] = A.troops, want = mind[side].want || first, at = trains(want); if (!count(side, at)) { if (off(at)) continue; return { what: at, cost: D.cost[at] }; } return { what: g, cost: ECON.addRes({}, FK.stat(want, side, 'cost'), Math.min(P.waveMin, aim(side) - n)) }; } // E1402
    if (g === 'build') { const [c, , , , st] = P.build.find(([c, age, m, army]) => !off(c) && s.age >= age && count(side, c) < m && n >= army) || []; if (c) return { what: c, cost: st ? Object.fromEntries([...new Set([...Object.keys(D.cost[c]), ...Object.keys(st)])].map((r) => [r, Math.max(D.cost[c][r] || 0, st[r] || 0)])) : D.cost[c] }; /* E2673 */ } } // E1402
  return null; }
function bestCounter(side) { const m = mind[side], i = of(m.cyc), foes = units().filter((v) => SIDES[v.side] && WAR.atWar(side, v.side) && ECON.soldier(v.code) && FK.inSight(v, side)); m.cyc = i + 1; // E528
  const P = per(side), can = [...new Set(ready(side).flatMap((t) => FK.trains(t.code, side)))].filter((c) => ECON.soldier(c) && FK.aged(c, side) && !CO.not.includes(FK.SH[c].class) && !FK.statRow(c, side).bonly); if (!can.length) return null; // E1405
  if (!foes.length) { const fav = can.filter((c) => FK.SH[c].class === P.likes), pool = fav.length && i % CO.mix ? fav : can; return pool[Math.floor(i / (fav.length ? CO.mix : 1)) % pool.length]; } // E1405
  const sc = can.map((c) => { const me = { code: c, side }; return { c, s: (total(foes, (v) => WAR.vs(me, v) / Math.max(CO.floor, WAR.vs(v, me))) / foes.length / (ECON.sumCost(D.cost[c]) / CO.per) ** CO.pow) * (FK.SH[c].class === P.likes ? P.liking : 1) }; }).sort((a, b) => b.s - a.s); // E1405
  return sc[i % Math.min(CO.mix, sc.length)].c; }
function firstNeed(side, c) { if (!c || SIDES[side].techs.has(c)) return null; for (const n of ECON.needsOf(c)) if (!SIDES[side].techs.has(n)) return firstNeed(side, n); return c; }
const young = (M, T) => Object.fromEntries(Y.map((y) => [y, M[y] + total(Object.entries(T[y] || {}), ([k, f]) => f * M[k])]));
// E529
function chaseCrown(side, put) { const s = SIDES[side], has = (c) => blds(side, c).length, T = BOOKS.tech, last = Object.keys(T).filter((c) => T[c].value.age === D.age.hidden && !T[c].value.civ); // E649
  if (per(side).crown === 'wellbeing') FK.ticked('Care').some((c) => FK.aged(c, side) && !has(c) && ECON.canPay(side, D.cost[c]) && put(c));
  if (ECON.opened() && ECON.nextAge(side) === D.age.hidden && !s.aging) ECON.ageUp(side);
  if (s.age === D.age.hidden) { const [lab] = last.map((c) => T[c].value.at); if (!has(lab)) put(lab); else last.some((c) => ECON.research(side, c)); } }
function* whileHome(side, gen) { while (home(side) && !gen.next().done) yield; } // E1021
const SEAT = () => Object.keys(D.cost).find((c) => FK.SH[c] && FK.has({ code: c }, 'Seat') && Object.keys(D.cost[c]).length); // E2731
function* rebuilding(side) { const s = SIDES[side], vs = ECON.villagersOf(side); if (!vs.length || home(side)) return; const tc = SEAT(), c = WAR.centreOf(vs), site = blds(side, tc).find((b) => !up(b)); // E2731
  if (site) { if (!vs.some((u) => u.target === site)) ECON.autoBuilder(side, site); return; } yield;
  if (ECON.canPay(side, D.cost[tc])) { raise(side, tc, c.bx, c.by, ...RG.build); return; } yield;
  const lack = Y.filter((y) => of(D.cost[tc][y]) > s.store[y]); for (const y of lack) { yield; const f = vs.map((u) => ECON.bestFind(u, y)).find(Boolean); if (!f) continue; const d = FK.dropFor({ side, bx: f.bx, by: f.by }, y); if (!(d && dist(d, f) < AT.drop.near * D.tile) && camps[y] && !rising(side, camps[y])) raise(side, camps[y], f.bx, f.by, ...RG.drop); }
  yield; let i = 0; for (const u of vs) { if (!lack.length) break; if (ECON.jobOf(u) === 'build' || (ECON.jobOf(u) && lack.includes(ECON.jobOf(u)))) continue; const y = lack[i++ % lack.length], f = ECON.bestFind(u, y); if (f) ECON.gatherAt(u, f); } }
function* thinking(side) { const s = SIDES[side], P = per(side), h = home(side), m = mind[side]; if (!h || !P) return; const R = s.store, vs = ECON.villagersOf(side), armyN = WAR.armyOf(side).length, t = FK.K.t, put = (code, at, [r0, r1]) => raise(side, code, at.bx, at.by, r0, r1), jobs = ECON.jobs(side), vil = born(h), ramp = ramping(vs.length, ECON.time());
  if (t - of(m.siteT) >= AT.site) { m.siteT = t; for (const b of blds(side)) if (!up(b) && !ECON.wallish(b) && !vs.some((u) => u.target === b)) ECON.autoBuilder(side, b); }
  yield; const due = {}; // E530
  if (!rising(side, HOUSE) && ECON.popOf(side) >= ECON.popCap(side) - D.ai.homeAhead && ECON.popCap(side) < D.popMax && !put(HOUSE, h, RG.home) && !ECON.canPay(side, D.cost[HOUSE])) ECON.addRes(due, D.cost[HOUSE]);
  yield; for (const y of Y) if (jobs[y] >= AT.drop.crew && !rising(side, camps[y])) { yield; const f = (y === WOOD ? whole() : things()).filter((x) => x.kind !== 'bld' && pos(x.amount) && ECON.yieldOf(x) === y).reduce((a, b) => (!a || dist(b, h) < dist(a, h) ? b : a), null), d = f && FK.dropFor({ side, bx: f.bx, by: f.by }, y); if (f && !(d && dist(d, f) < AT.drop.near * D.tile)) put(camps[y], f, RG.drop); } // E531
  yield; for (const [code, y] of Object.entries(A.plots)) { yield; if (ECON.capWhy(side, code) || rising(side, code) || count(side, code) * ECON.capOf({ kind: 'bld' }) >= jobs[y] || !plotPays(side, code)) continue; // E532
    const b = put(code, h, RG.plot); if (b) ECON.setMake(b, y); else if (!ECON.canPay(side, D.cost[code])) ECON.addRes(due, D.cost[code]); break; }
  yield; const [FIELD] = Object.keys(A.plots); if (count(side, FIELD) >= AT.mill && !count(side, camps[FOOD])) put(camps[FOOD], h, RG.mill);
  const nx = ECON.nextAge(side), [base, step] = A.ageAt, toAge = nx != null && !s.aging && ((m.save && m.save.age === nx) || (vs.length >= base + step * s.age && armyN >= P.ageArmy)); if (toAge) ECON.ageUp(side); // E533
  const cost = toAge && !s.aging && ECON.ageCost(side), have = cost && total(Y, (y) => Math.min(R[y], of(cost[y]))) / ECON.sumCost(cost);
  if (!cost) m.save = null; else { const S = m.save || (m.save = { age: nx, best: have, at: t, until: -Infinity }); if (have > S.best + SV.step) { S.best = have; S.at = t; } if (t >= S.until && t - S.at > SV.stall) { S.until = t + SV.spend; S.at = S.until; S.best = -SV.step; } }
  yield; let threat = false; FK.unitsNear(h, AT.threat * D.tile, (u) => { threat = threat || (!!SIDES[u.side] && WAR.atWar(side, u.side) && ECON.soldier(u.code)); });
  const saving = !!cost && !threat && !(m.save && t < m.save.until), need = saving ? cost : {}; m.saving = saving;
  for (const y of Y) { rateFrom(side, y); yield; } const grow = ECON.popOf(side) < D.popMax && (vs.length < P.early /* E2966 */ || Math.max(...Y.map((y) => rateFrom(side, y))) * left() > ECON.sumCost(FK.stat(vil, side, 'cost'))), eat = total(units().filter((u) => u.side === side), ECON.eats), draw = { [FOOD]: eat }; // E534
  if (grow && vs.length < Math.min(P.vills, D.popMax - aim(side)) && (ECON.time() < WV.fill || vs.length < P.early || inArmy(side) >= aim(side)) && (ramp || !saving || R[FOOD] >= of(need[FOOD]) + AT.spare)) { /* E2778 E2788 */ if (lineOf(h) < AT.line) ECON.queue(h, vil); const each = ECON.addRes(ECON.addRes({}, FK.stat(vil, side, 'cost')), D.cost[HOUSE], 1 / Math.max(1, of(FK.stat(HOUSE, side, 'room')))); // E1404
    for (const [y, c] of Object.entries(each)) draw[y] = of(draw[y]) + c / ECON.timeOf(side, vil); }
  yield; const scout = kindOf('Scout'); if (!saving && !mine(side, is(scout)) && t > AT.scout.at && R[FOOD] > AT.scout.food) train(side, scout);
  const [[BAR]] = P.build, lines = A.lines.flatMap((c) => ready(side, c)); // E535
  yield; for (const [code, age, n, army, stock] of P.build) { if (s.age >= age && count(side, code) < n && armyN >= army && (!stock || ECON.canPay(side, stock)) && (!saving || code === BAR) && put(code, h, RG.build)) break; yield; }
  if (P.extraBarracks && ready(side, BAR).length && count(side, BAR) <= P.extraBarracks && R[WOOD] > AT.extra) put(BAR, h, RG.line);
  if (!saving && lines.length && lines.every((b) => lineOf(b) >= AT.line) && inArmy(side) < cap(side) && R[WOOD] >= AT.extra) { const [c] = A.lines.filter((x) => FK.aged(x, side) && !rising(side, x) && !ECON.capWhy(side, x)).sort((a, b) => count(side, a) - count(side, b)); if (c) put(c, h, RG.line); }
  yield; if (!ramp && P.towers > count(side, TOWER) && s.age && !saving && R[STONE] >= AT.tower.stone) { const k = (AT.tower.out * D.tile) / (Math.hypot(FK.MID - h.bx, FK.MID - h.by) || D.tile); put(TOWER, { bx: h.bx + (FK.MID - h.bx) * k, by: h.by + (FK.MID - h.by) * k }, RG.tower); }
  yield; if (!ramp && P.walls && !saving && s.age >= WP.age && R[STONE] >= WP.stone) { // E2777 E2788
    const laid = []; if (!rings.has(side)) rings.set(side, wallPlan(h)); for (const [k, code] of rings.get(side)) { if (laid.length >= WP.pieces || R[STONE] < WP.keep) break; const b = !FK.OCC[k] && ECON.plan(side, code, k % N, (k - (k % N)) / N); if (b) { laid.push(b); ECON.autoBuilder(side, b); } } } // E330
  if (P.wonder && s.age >= AT.wonder.age && !count(side, WONDER) && !things().some((b) => b.code === WONDER && up(b)) && ECON.canPay(side, ECON.addRes({ ...AT.wonder.spare }, D.cost[WONDER])) && armyN >= AT.wonder.army) put(WONDER, h, RG.wonder);
  yield; const priest = kindOf('Convert'), medic = kindOf('Heal'), [temple] = ready(side).filter((b) => FK.has(b, 'Zeal')); // E536
  if (temple) { if (armyN >= AT.priest.army && mine(side, is(priest)) < AT.priest.most[+!!P.shrine]) train(side, priest); const eng = WAR.armyOf(side).filter((u) => u.job === 'fight' && u.target && !(u.zeal > t)); if (!(s.zealT > t) && R[GOLD] >= AT.zeal.gold && eng.length >= AT.zeal.busy) ECON.zeal(side, temple, eng); }
  if (armyN >= AT.medic.army && mine(side, is(medic)) < AT.medic.most) train(side, medic);
  yield; const SG = AT.siege, sg = mine(side, (c) => FK.SH[c].class === SG.cls), late = SG.late[s.age - SG.from]; // E537
  if (P.siege && sg < P.siege + Math.floor(armyN / SG.per)) train(side, late && sg % SG.turn === SG.turn - 1 ? late : SG.cycle[sg % SG.cycle.length]);
  if (P.trade && s.age && armyN >= AT.caravan.army && !saving && count(side, MARKET) && mine(side, (c) => tick(c, 'Trade')) < AT.caravan.most && ECON.canPay(side, AT.caravan.cost)) train(side, kindOf('Trade'));
  if (count(side, MARKET)) { const DL = A.deal, sell = D.market.sells.filter((k) => k !== FOOD && R[k] - (need[k] || 0) > DL.keep).sort((a, b) => ECON.marketPrice(b, side) - ECON.marketPrice(a, side))[0]; if (R[FOOD] < DL.short && R[GOLD] >= ECON.buyPrice(side, FOOD) + DL.purse) ECON.marketTrade(side, FOOD, 'buys', 1); else if (sell && R[GOLD] < DL.rich) ECON.marketTrade(side, sell, 'sells', 1); } // E2861
  yield; economy(side, P, h, saving, put); yield; chaseCrown(side, (c) => put(c, h, RG.build));
  yield; const spy = kindOf('Spy'); if (P.spy && mine(side, is(spy)) < AT.spy.most && ECON.canPay(side, AT.spy.cost)) train(side, spy);
  if (!saving && !P.techs.some((k) => TK[k] && ECON.research(side, firstNeed(side, TK[k]) || TK[k])) && !((m.n = of(m.n) + 1) % AT.research)) Object.keys(BOOKS.tech).some((c) => ECON.research(side, c)); // E538
  yield; if (!ramp && !saving && WAR.knows(side, 'muster') && inArmy(side) + AT.muster <= aim(side)) { const want = (m.want = bestCounter(side)); if (want) ECON.muster(side, { [want]: AT.muster }); }
  if (levy(ramp, threat, saving, inArmy(side), vs.length, P.early) && inArmy(side) < aim(side)) { const want = (m.want = bestCounter(side)); if (want) train(side, want); } // E2788
  yield; const goal = goalOf(side, P, saving), all = ECON.addRes({ ...(goal ? goal.cost : {}) }, due), plan = needOf(side, vs, all, draw), famine = famineNear(side, plan, eat); // E539
  const order = Y.filter((y) => plan[y].t || (famine && y === FOOD)).sort((a, b) => (famine && (b === FOOD) - (a === FOOD)) || plan[b].t - plan[a].t), [first] = order, idle = vs.find((v) => isIdle(v)); Object.assign(m, { goal: goal && goal.what, need: first || null, plan });
  const mark = goal && [goal.what, goal.what === 'army' ? inArmy(side) : goal.what === 'age' ? s.age : count(side, goal.what)].join(); if (mark !== m.mark) Object.assign(m, { mark, markT: t }); else if (mark && t - m.markT > U.stall) { m.skip = { ...m.skip, [goal.what]: t + U.skip }; m.mark = null; } // E1403
  yield; const move = (u, y) => { const f = u && ECON.bestFind(u, y); if (f) ECON.gatherAt(u, f); }, giver = (y) => vs.find((v) => ECON.jobOf(v) === y && of(v.load) < AT.carry && !(ECON.posted(v) && FK.has(v.target, 'Make'))) || vs.find((v) => ECON.jobOf(v) === y && of(v.load) < AT.carry); // E2719
  if (first) { const tb = famine && first === FOOD ? Infinity : plan[first].t; if (idle) move(idle, first);
    else { let d = null, dv = -Infinity; for (const y of Y) { const Q = plan[y], gain = Q.inc - Q.rho; if (y === first || !Q.n || (famine && y === FOOD)) continue; const after = Q.short && (pos(gain) ? Q.short / gain : Infinity); // E540
        if (Q.short ? after >= tb : runsOut(side, y, Q, Q.n - 1, ECON.outOf(side, y) / MINUTE, of(all[y]), isFinite(tb) && tb)) continue; const v = Q.short ? tb - after : Infinity; if (v > dv || (v === dv && (s.store[y] - s.store[d] || Q.n - plan[d].n) > 0)) { dv = v; d = y; } } // E2718
      if (d) move(giver(d), first); } }
  else { const X = AT.mix, M0 = Object.fromEntries(Y.map((y, i) => [y, P.mix[i]])), M1 = s.age ? M0 : young(M0, X.stone), M = s.age < X.iron ? young(M1, X.early) : P.wonder ? Object.fromEntries(Y.map((y) => [y, M1[y] + X.wonder])) : M1; // E541
    const all = total(Y, (y) => M[y]) || 1, [[top, gap], ...rest] = Y.map((y) => [y, (M[y] / all) * vs.length - plan[y].n]).sort((a, b) => b[1] - a[1]), [low] = rest.at(-1); if (idle) move(idle, top); else if (gap >= 1) move(giver(low), top); }
  yield; s.rally = first || FOOD; for (const v of vs) if ((v.job === 'wait' && (!v.target || v.lost)) || isIdle(v)) { yield; const by = (r) => { const f = ECON.bestFind(v, r); return of(f && ECON.forage(v, f, FK.dropFor(v, r))); }, y = order.find((r) => ECON.bestFind(v, r)) || Y.slice().sort((a, b) => by(b) - by(a)).find(by); if (y) move(v, y); } // E542
  yield; for (const u of WAR.armyOf(side)) if (u.job === 'hold' && ((u.drill && u.drill.until <= FK.K.t) || (u.helpT != null && FK.K.t - u.mvT > DP.help.stay))) Object.assign(u, { job: 'idle', drill: null, goal: null, helpT: null }); // E688
  posts(side, P); man(side, h); /* E2932 */ if (P.bold < AT.never) decideWar(side, P); if (!WAR.waves[side]) chokeClaim(side, [P.foe, ...D.players].find((p) => WAR.atWar(side, p) && home(p))); // E2463
  yield; if (P.diplo) diplomacy(side, P); allyDuty(side); lordship(side); /* E2933 */ }
// E543
function economy(side, P, h, saving, put) { const s = SIDES[side], R = s.store, m = mind[side]; if (!(m.routeT > FK.K.t)) { m.routeT = FK.K.t + EC.route; for (const c of units()) if (c.side === side && FK.has(c, 'Trade') && !c.route) { const f = ECON.bestTarget(side, c); if (f) ECON.setRoute(c, f, true, false); } } // E2827
  if (!saving) { const c = kindOf('Fish'), [b] = c ? trainers(side, c).filter((d) => ECON.launch(d, c) && ECON.fishNear(d)) : []; if (b && mine(side, is(c)) < EC.boats * ready(side, b.code).length) ECON.queue(b, c); } // E2912
  if (!saving) { const w = kindOf('Volley'), M = w ? [...units().filter((v) => FK.has(v, 'Float') && SIDES[v.side] && WAR.atWar(side, v.side)), ...FK.blds().filter((b) => FK.has(b, 'Shore') && SIDES[b.side] && WAR.atWar(side, b.side) && up(b))] : []; if (M.length) { const [b] = trainers(side, w).filter((d) => ECON.launch(d, w)); if (b && mine(side, is(w)) < EC.warBoats) ECON.queue(b, w);
    for (const u of units()) if (u.side === side && u.code === w && !u.target && !u.path && !u.lee && !(u.raidT > FK.K.t)) { u.raidT = FK.K.t + EC.seaWait; WAR.boatAt(u, M.reduce((a, v) => (dist(u, v) < dist(u, a) ? v : a))); } } } // E2916
  if (s.age < EC.age || FK.K.t < EC.at) return;
  const post = blds(side).find((b) => ECON.idlePost(b) && ECON.yieldOf(b) && ![FOOD, WOOD].includes(ECON.yieldOf(b)) && (!A.plots[b.code] || plotPays(side, b.code))); if (post) { const [u] = ECON.villagersOf(side).filter((v) => !ECON.posted(v)).sort((a, b) => dist(a, post) - dist(b, post)); if (u) ECON.gatherAt(u, post); }
  if (saving) return; { const c = kindOf('Fish'), docks = blds(side).filter((b) => FK.has(b, 'Shore')); if (c && !(m.seaT > FK.K.t) && docks.every(up) && !docks.some((d) => ECON.launch(d, c)) && ECON.canPay(side, D.cost[trains(c)] || {})) { m.seaT = FK.K.t + EC.seaWait; ECON.seaDock(side, h, EC.sea, c); } } /* E2912 */ const age = ECON.ageCost(side); if (R[GOLD] - of(age && age[GOLD]) > EC.venture.spare && s.ventures.length < EC.venture.most) ECON.venture(side, EC.venture.amt);
  if (ECON.canPay(side, EC.post.cost)) { const [f] = ECON.stops().filter((x) => !ECON.postOn(x) && dist(x, h) < EC.post.far * D.tile).sort((a, b) => dist(a, h) - dist(b, h)); if (f && put(POST, f, RG.post)) return; }
  if (!P.trade) return; if (!count(side, MARKET)) { if (ECON.canPay(side, EC.market)) put(MARKET, h, RG.build); return; }
  const brew = P.name === EC.brew; if (!brew && !count(side, PASTURE) && ECON.canPay(side, EC.pasture)) return put(PASTURE, h, RG.build); // E1407
  if (!count(side, SHOP) && ECON.canPay(side, EC.shop)) { const b = put(SHOP, h, RG.build); if (b) ECON.setMake(b, brew ? EC.beer : EC.cloth); return; }
  if (mine(side, (c) => tick(c, 'Trade')) < EC.caravans) train(side, kindOf('Trade')); }
// E544
const freeOf = (side, not = []) => WAR.armyFree(side, 'rout').filter((u) => !u.goal && !u.drill && !u.esc && !not.includes(u)), beset = (side) => !!home(side) && FK.units().some((u) => SIDES[u.side] && WAR.atWar(side, u.side) && ECON.soldier(u.code) && dist(u, home(side)) < DP.help.near * D.tile);
const losing = ECON.losing, allyGo = (side, q) => { const a = SIDES[side].ally; return a != null && a !== ME && !ECON.fell(a) && WAR.atWar(a, q) && !WAR.waves[a] && home(a) ? freeOf(a) : []; };
// E2932
const HD = A.home, postOf = (side, b) => WAR.guardsOf(b).filter((u) => u.side === side && !u.gone && u.hp > 0), standing = (b) => !!b && !b.gone && b.hp > 0;
FK.on('event', (e, t, a) => { if (e !== 'struck' || !t || t.kind !== 'bld' || t.side === ME || !SIDES[t.side] || !a || a.kind !== 'unit' || !WAR.isFoe(t.side, a)) return; mind[t.side].raid = { b: t, t: FK.K.t }; });
function posts(side, P) { const m = mind[side], t = FK.K.t, r = m.raid; if (m.post && (!standing(m.post) || t - m.postT > HD.secs)) { WAR.homeAll(postOf(side, m.post)); m.post = null; }
  if (!r) return; if (!standing(r.b) || t - r.t > HD.fresh) { m.raid = null; return; } if (m.post === r.b) { m.postT = r.t; return; } const b = r.b, foes = []; FK.unitsNear(b, HD.near * D.tile, (u) => { if (u.hp > 0 && !u.inside && WAR.isFoe(side, u) && (SIDES[u.side] ? ECON.soldier(u.code) : u.target === b)) foes.push(u); });
  const most = Math.ceil(WAR.armyOf(side).length * P.guard), need = WAR.power(foes) * HD.edge, S = []; for (const u of freeOf(side).filter((v) => !v.inside && !v.den && !v.target).sort((p, q) => dist(p, b) - dist(q, b))) { if (S.length >= most || WAR.power(S) > need) break; S.push(u); }
  if (!foes.length || WAR.power(S) <= need) return; if (m.post) WAR.homeAll(postOf(side, m.post)); WAR.ward(S, b); Object.assign(m, { post: b, postT: t, nPost: of(m.nPost) + 1 }); }
function man(side, h) { const m = mind[side], t = FK.K.t, r = AT.threat * D.tile, foes = [], own = []; FK.unitsNear(h, r, (u) => { if (u.inside || !(u.hp > 0) || dist(u, h) >= r) return; if (u.side === side) { if (ECON.soldier(u.code)) own.push(u); } else if (SIDES[u.side] && ECON.soldier(u.code) && WAR.isFoe(side, u)) foes.push(u); });
  if (!foes.length) { if (m.manT != null && t - m.manT > HD.secs) { m.manT = null; for (const u of units()) if (u.side === side && u.inside && ECON.soldier(u.code) && !FK.has(u.inside, 'Ferry')) u.job = 'idle'; } return; }
  m.manT = t; if (WAR.power(foes) <= WAR.power(own)) return; const c = WAR.centreOf(foes), B = blds(side).filter((b) => up(b) && ECON.roomIn(b) > 0 && dist(b, h) < r).sort((p, q) => dist(p, c) - dist(q, c)), [b0] = B; if (!b0) return;
  const R = own.filter((u) => WAR.ranged(u) && FK.SH[u.code].class !== AT.siege.cls && !u.esc && !u.den && !u.goal).sort((p, q) => dist(p, b0) - dist(q, b0)).slice(0, total(B, ECON.roomIn)); if (R.length) { ECON.garrison(R, b0); m.nMan = of(m.nMan) + R.length; } }
// E2918
function landing(side, to, b, man) { const N = FK.N, W = FK.waters(FK.draftOf(b)), lab = W[b.k], k0 = tileOf(to), i0 = k0 % N, j0 = (k0 - i0) / N, R = EC.landR, C = []; if (!lab) return null;
  for (let j = Math.max(0, j0 - R); j <= Math.min(N - 1, j0 + R); j++) for (let i = Math.max(0, i0 - R); i <= Math.min(N - 1, i0 + R); i++) { const q = j * N + i; if (W[q] !== lab || ![[i + EC.shore, j], [i - EC.shore, j], [i, j + EC.shore], [i, j - EC.shore]].some(([x, y]) => x >= 0 && y >= 0 && x < N && y < N && FK.H[y * N + x] > 0)) continue; const l = FK.freeBy(q, man, true); if (l != null) C.push([Math.hypot((l % N) - i0, Math.floor(l / N) - j0), l]); }
  C.sort((p, q) => p[0] - q[0]); for (const [, l] of C.filter(([, l], n) => !n || l !== C[n - 1][1]).slice(0, EC.tries)) if (FK.findPath(l, FK.byB(to), k0, undefined, man)) return l; return null; }
// E3045
const BG = A.bridge, [SPAN] = bought('Span'), BW = fromBook('words').bridge, wet = (q) => FK.H[q] <= -D.wade * D.place.half;
function crossing(side, to) { const N = FK.N, L = FK.regions(), h = home(side); if (!h || !SPAN || !to) return null; const man = { code: born(h), side }, a = FK.freeBy(tileOf(h), man, true), b = FK.freeBy(tileOf(to), man, true); if (a == null || b == null) return null; const ra = L[a], rb = L[b]; if (!ra || !rb || ra === rb) return null; // E3045
  const NB = (k) => { const i = k % N, q = [k - N, k + N]; if (i > 0) q.push(k - 1); if (i < N - 1) q.push(k + 1); return q.filter((x) => x >= 0 && x < N * N); }, open = (q) => wet(q) && (!FK.OCC[q] || !!FK.spanAt(q)), from = new Int32Array(N * N), seen = new Uint8Array(N * N), d = new Uint16Array(N * N), Q = [];
  for (let k = 0; k < N * N; k++) if (open(k) && NB(k).some((q) => L[q] === ra && (!wet(q) || !!FK.spanAt(q)))) { from[k] = -1; seen[k] = 1; d[k] = 1; Q.push(k); }
  for (let n = 0; n < Q.length; n++) { const k = Q[n]; if (NB(k).some((q) => L[q] === rb)) { const P = []; for (let q = k; q !== -1; q = from[q]) P.push(q); return P.reverse(); } if (d[k] >= BG.most) continue; for (const q of NB(k)) if (!seen[q] && open(q)) { seen[q] = 1; from[q] = k; d[q] = d[k] + 1; Q.push(q); } }
  return null; }
function crew(side, S) { const left = S.filter((s) => !up(s)), [first] = left; if (!first || ECON.villagersOf(side).some((u) => S.includes(u.target) && ECON.jobOf(u) === 'build')) return; for (const u of ECON.villagersOf(side).filter((v) => ECON.jobOf(v) !== 'build' && !v.inside).sort((p, q) => dist(p, first) - dist(q, first)).slice(0, BG.crew)) { ECON.buildAt(u, first); u.sites = left.slice(1); } } // E3046
function bridgeWave(side, to, best) { const m = mind[side], t = FK.K.t, N = FK.N, b = m.bridge; if (!SPAN || ECON.capWhy(side, SPAN)) return false; // E3046
  if (b) { const S = b.sites.filter((s) => !s.gone && s.hp > 0); if (S.length < b.sites.length || t - b.t0 > BG.wait) { m.bridge = null; return false; } const left = S.filter((s) => !up(s)).length; if (!left) { m.bridge = null; m.over = b.to; const s = S[S.length - 1]; if (b.to === ME) ECON.tell(BW.across, { side: fromBook('words').end.sides[side], at: MENU.coord(s.bx, s.by) }, { at: { bx: s.bx, by: s.by }, grp: 'war' }); return true; } crew(side, S); return true; }
  const P = crossing(side, to); if (!P) return false; const need = P.filter((q) => !FK.spanAt(q)), cost = ECON.addRes({}, D.cost[SPAN], need.length); if (!need.length || !ECON.canPay(side, cost)) return false;
  const sites = []; for (const q of P) { const s = FK.spanAt(q) || ECON.plan(side, SPAN, q % N, (q - (q % N)) / N); if (!s) break; sites.push(s); } if (!sites.length) return false;
  m.bridge = { sites, t0: t, to: best }; crew(side, sites); const [s] = sites; if (best === ME) ECON.tell(BW.begun, { side: fromBook('words').end.sides[side], n: sites.length, at: MENU.coord(s.bx, s.by) }, { at: { bx: s.bx, by: s.by }, grp: 'war' }); return true; }
function seaWave(side, go, to, best) { const m = mind[side], c = kindOf('Ferry'); if (!c || !to || to.kind !== 'bld') return false; const cap = FK.stat(c, side, 'load'), need = Math.min(EC.ferries, Math.ceil(total(go, (u) => FK.massOf(u.code)) / cap)), F = units().filter((b) => b.side === side && b.code === c && b.hp > 0 && !b.path && !b.lee && !ECON.aboard(b).length);
  if (F.length < need) { const [d] = trainers(side, c).filter((x) => ECON.launch(x, c)); if (d && mine(side, is(c)) < need) ECON.queue(d, c); return !!d; } const land = landing(side, to, F[0], go[0]); if (land == null) return false;
  const B = F.slice(0, need), S = []; let i = 0, w = 0; for (const u of go) { const kg = FK.massOf(u.code); if (w + kg > cap) { i++; w = 0; } if (i >= B.length) break; w += kg; S.push(u); ECON.boardFerry([u], B[i]); } m.ferry = { S, B, to: best, at: to, land, t0: FK.K.t, stage: 'board' }; return true; }
function ferryWave(side) { const m = mind[side], f = m.ferry, t = FK.K.t, S = f.S.filter((u) => !u.gone && u.hp > 0), B = f.B.filter((b) => !b.gone && b.hp > 0), home = () => { const [d] = ready(side).filter((x) => FK.has(x, 'Shore')); for (const b of B) { ECON.unload(b); if (d) ECON.ferryTo(b, d, null); } m.ferry = null; }; if (!S.length || !B.length || t - f.t0 > EC.ferryMax) return home();
  if (f.stage === 'board') { const A = S.filter((u) => B.includes(u.inside)); if (A.length < S.length && t - f.t0 < EC.boardWait) return; if (!A.length) return home(); for (const u of S) if (!A.includes(u)) u.ferry = null; f.S = A; for (const b of B) if (ECON.aboard(b).length) ECON.ferryTo(b, null, f.land); f.stage = 'sail'; return; }
  if (B.some((b) => ECON.aboard(b).length && (b.path || b.landAt != null))) return; const L = S.filter((u) => !u.inside); if (L.length) m.crossed = of(m.crossed) + 1; if (L.length && WAR.attack(side, tileOf(f.at), L)) Object.assign(WAR.waves[side], { S: L, to: f.to, bid: false, d: Infinity, pt: t, at: f.at }); home(); }
function decideWar(side, P) { const m = mind[side], w = WAR.waves[side], t = FK.K.t; m.cool = m.cool || {}; if (m.ferry) return ferryWave(side); /* E2918 */ if (m.bridge && bridgeWave(side, null, m.bridge.to)) return; // E3046
  if (w && w.S) { const out = w.S.filter((u) => !u.gone), [gx, gy] = FK.tileMid(w.k), d = out.length ? total(out, (u) => Math.hypot(u.bx - gx, u.by - gy)) / out.length : w.d;
    if (out.some((u) => u.job === 'fight' || t - of(u.hurtT) < WV.fight) || d < w.d - WV.step * D.tile) { w.d = Math.min(w.d, d); w.pt = t; }
    const stalled = t - w.pt > WV.stall, lost = out.length > 0 && d > WV.lost * D.tile && out.every((u) => u.job === 'hold' && !u.path && t - of(u.hurtT) >= WV.fight); if (out.length < w.n0 * WV.broke || stalled || lost) { WAR.recall(side, stalled ? 'stalled' : lost ? 'lost' : 'broke'); if ((stalled || lost) && !w.bid) m.cool[w.to] = t + WV.cool; return; } /* E2712 */
    if (w.at && (w.at.gone || !(w.at.hp > 0)) && !w.bid) { const nx = !ECON.fell(w.to) && struck(side, w.to); if (!nx) { WAR.recall(side, 'done'); return; } Object.assign(w, { at: nx, k: tileOf(nx), d: Infinity, pt: t }); if (!WAR.dress(out, w.k) && out.length) { const wl = WAR.wallTo(out[0], nx, WV.tries); if (wl && WAR.dress(out, tileOf(wl))) Object.assign(w, { at: wl, k: tileOf(wl) }); } } return; } // E2774 E2811
  if (w) return; const Wd = things().find((b) => b.code === WONDER && up(b) && b.side !== side && WAR.atWar(side, b.side)), free = freeOf(side);
  if (free.length < (Wd ? WV.wonder : P.waveMin)) return; const bold = P.bold, go = Wd || !beset(side) ? free : free.slice(Math.floor(free.length * P.guard)); /* E2772 */ let best = null, bp = -Infinity;
  for (const q of D.players) { if (q === side || ECON.fell(q) || !WAR.atWar(side, q)) continue; const threat = !!Wd && Wd.side === q, fin = losing(side, q); if (!threat && !fin && of(m.cool[q]) > t) continue; if (q === ME && ECON.time() < DF.safe && !Wd) continue;
    const prob = WAR.odds([...go, ...allyGo(side, q)], q), busy = P.opportunist && D.players.some((x) => x !== side && x !== q && !ECON.fell(x) && WAR.atWar(q, x)), pr = (threat ? Math.max(prob, WV.threat) : busy ? prob * P.opportunist : prob) * (q === P.foe ? P.grudge : 1) + (fin && prob > WV.settle ? 1 : 0); if (pr > bp) { bp = pr; best = q; } } // E1406 E2774
  if (best == null || bp <= (WAR.armyOf(side).length >= cap(side) - WV.full ? Math.min(bold, WV.settle) : bold)) return; const bid = !!Wd && Wd.side === best, to = bid ? Wd : struck(side, best); if (!go.length) return; /* E3233 */ let at = to; if (at && !WAR.attack(side, tileOf(at), go)) { at = bid ? null : WAR.wallTo(go[0], to, WV.tries); if (at && !WAR.attack(side, tileOf(at), go)) at = null; } /* E2811 */ if (!at) { if (!bid && !bridgeWave(side, to, best) /* E3046 */ && !seaWave(side, go, to, best)) m.cool[best] = t + WV.cool; return; } // E545 E2711 E2918
  Object.assign(WAR.waves[side], { S: go, to: best, bid, d: Infinity, pt: t, at }); if (m.over === best) { m.crossed = of(m.crossed) + 1; m.over = null; } /* E3049 */ const al = SIDES[side].ally, AG = bid ? [] : allyGo(side, best); if (AG.length && WAR.attack(al, tileOf(at), AG)) Object.assign(WAR.waves[al], { S: AG, to: best, bid: false, d: Infinity, pt: t, at }); /* E2773 */ const fast = go.filter((u) => FK.SH[u.code].class === WV.riders).filter((_, i) => i < P.raid);
  const [mark] = blds(best).filter((b) => up(b) && !FK.has(b, 'Seat') && FK.has(b, 'Drop-off')).sort((a, b) => dist(a, h0(side)) - dist(b, h0(side))); if (mark && fast.length) WAR.dress(fast, FK.tileAt(mark.bx, mark.by));
  if (best === ME) ECON.tell(fromBook('words').realm.march, { side: fromBook('words').end.sides[side], n: go.length }); }
const h0 = (side) => home(side) || { bx: FK.MID, by: FK.MID }, tileOf = (b) => FK.tileAt(b.bx, b.by);
const climb = (side, b) => { const h = h0(side), d = dist(b, h) || 1, r = Math.min(1, (WV.back * D.tile) / d), k = FK.tileAt(b.bx + (h.bx - b.bx) * r, b.by + (h.by - b.by) * r); return Math.max(0, FK.H[tileOf(b)] - FK.H[k]); }; // E2967
const struck = (side, q, how = per(side).strike) => { const L = how === 'seat' ? [] : blds(q).filter((b) => up(b) && !ECON.wallish(b) && (how === 'near' || (!FK.has(b, 'Seat') && (FK.has(b, 'Drop-off') || ECON.yieldOf(b))))).sort((a, b) => dist(a, h0(side)) - dist(b, h0(side))), fell = ((mind[side] || {}).fell || {})[q] || [], clear = L.filter((b) => !fell.some((k) => { const [x, y] = FK.tileMid(k); return Math.hypot(b.bx - x, b.by - y) < WV.shun * D.tile; })), [b] = (clear.length ? clear : L).slice(0, WV.pick).map((x, i) => ({ x, c: climb(side, x), i })).sort((p, r) => p.c - r.c || p.i - r.i).map((o) => o.x); /* E2967 */ return b || home(q) || blds(q).find(up) || FK.units().find((u) => u.side === q && !u.gone); }; // E2462
// E522
const DP = D.ai.diplo, LG = D.league, [ME] = D.players, [WARS, PEACE, ALLY] = fromBook('sides').stances, [ENVOY] = FK.ticked('Envoy'), helped = new Map(), score = (p) => ECON.score(p).total; let league = null;
function diplomacy(side, P) { const s = SIDES[side], rivals = D.players.filter((q) => q !== side && !ECON.fell(q)); if (!FK.aged(ENVOY, side) || s.envoyOut || FK.K.t - s.envoyAt < DP.envoy) return;
  const warOn = rivals.some((q) => WAR.atWar(side, q) && SIDES[q].lord !== side);
  for (const q of rivals) { if (SIDES[q].lord === side || s.lord === q) continue; const odds = WAR.odds(WAR.armyOf(side), q), rel = WAR.stance(side, q);
    if (rel === WARS && odds < DP.peace && WAR.armyOf(side).length < P.waveMin && ECON.setRel(side, q, PEACE)) return;
    if (!warOn && rel === PEACE && !ECON.noticeLeft(side, q) && odds > P.bold + DP.lift && (P.crown === 'war' || ECON.truceFor() === null) && ECON.setRel(side, q, WARS)) return;
    if (s.ally == null && SIDES[q].ally == null && rel === PEACE && ECON.time() > DP.allyAt && warOn && ECON.setRel(side, q, ALLY)) return; } }
function allyDuty(side) { const s = SIDES[side]; if (s.ally == null || FK.K.t - (helped.get(side) ?? -Infinity) < DP.help.gap) return; const ak = home(s.ally), mk = home(side);
  const near = (k, o) => !!k && FK.units().some((u) => SIDES[u.side] && WAR.atWar(o, u.side) && ECON.soldier(u.code) && dist(u, k) < DP.help.near * D.tile);
  if (ak && mk && !near(mk, side) && near(ak, s.ally)) { helped.set(side, FK.K.t); ECON.sendHelp(side, ak, s.ally === ME); } }
// E2933
function lordship(side) { const s = SIDES[side], m = mind[side], VAS = D.vassal; if (s.lord != null) return; for (const q of D.players) if (q !== side && q !== ME && !ECON.fell(q) && SIDES[q].lord !== side && WAR.atWar(side, q) && ECON.demandSurrender(side, q)) return;
  const war = D.players.some((q) => q !== side && !ECON.fell(q) && WAR.atWar(side, q)); for (const v of ECON.vassalsOf(side)) { if (!ECON.ruled(side, v)) continue; const held = ECON.levyOf(side, v).length, n = ECON.levyRoom(side, v), y = m.need; if (!war) { if (held) ECON.releaseAll(side, v); continue; }
    if (!held && inArmy(side) < aim(side) && !ECON.levyWhy(side, v, n)) ECON.levy(side, v, n); if (y && SIDES[v].loyal - ECON.demandCost(v) >= VAS.tribute.push * VAS.calm && !ECON.demandWhy(side, v, y)) ECON.demand(side, v, y); } }
function leagueTick() { const S = D.players.filter((p) => !ECON.fell(p) && !(SIDES[p].lord != null && !SIDES[p].rebel)).sort((a, b) => score(b) - score(a)), W = fromBook('words').realm.league, sides = fromBook('words').end.sides; if (S.length < LG.least) return; // E523
  const [lead, next] = S, ratio = score(lead) / Math.max(LG.floor, score(next));
  if (league == null) { if (ratio < LG.lead) return; league = lead; } else if (league !== lead || ratio < LG.release) { league = null; ECON.tell(W.off); return; }
  const M = S.filter((p) => p !== lead && p !== ME && SIDES[p].lord !== lead); if (!M.length) return; const fresh = M.some((p) => WAR.stance(p, lead) !== WARS);
  for (const p of M) { if (!WAR.atWar(p, lead)) ECON.declareWar(p, lead, W.why); if (ECON.alliesOn()) for (const q of M) if (q !== p) WAR.treaty(p, q, ALLY); } if (fresh) ECON.tell(W.on, { sides: M.map((p) => sides[p]).join(fromBook('words').list.and), side: sides[lead] }); }
// E3037
const RV = D.rival, RW = fromBook('words').rival, RK = RV.store, [, CHAMP, MIRROR] = RV.roles, rivalOn = () => !!(MENU.S.game || MENU.S.opt).rival;
const getJ = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } }, putJ = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }, dropJ = (k) => { try { localStorage.removeItem(k); } catch (e) {} };
const wipe = () => { dropJ(RK.plays); dropJ(RK.book); dropJ(RK.now); }, sane = (f, d) => { try { return f(); } catch (e) { wipe(); return d; } }; // E3044
const isRec = (G) => !!G && typeof G === 'object' && typeof G.t === 'number' && !!G.sides && typeof G.sides === 'object' && !!G.sides[ME] && Array.isArray(G.sides[ME].mix) && !!G.P && typeof G.P === 'object', isPlay = (g) => !!g && typeof g === 'object' && !!g.sides && typeof g.sides === 'object' && !!g.sides[ME] && Array.isArray(g.sides[ME].mix) && !!g.P && typeof g.P === 'object', isBook = (B) => !!B && typeof B.games === 'number' && Array.isArray(B.hist) && !!B.lessons && typeof B.lessons === 'object' && Object.values(B.lessons).every((L) => L && typeof L.tried === 'number' && typeof L.worked === 'number'); // E3044
const plays = () => { const G = getJ(RK.plays, []); return Array.isArray(G) ? G.filter(isPlay) : []; }, book = () => { const B = getJ(RK.book, null); return isBook(B) ? B : { games: 0, hist: [], lessons: structuredClone(RV.starter) }; }, sum = (xs) => xs.reduce((a, b) => a + b, 0), fill = (w, o) => w.replace(/\{(\w+)\}/g, (_, x) => o[x] ?? '');
let REC = null; const blank = () => ({ mix: Y.map(() => 0), n: 0, early: null, first: null, wave: null, strike: null, peak: 0, cls: {}, walls: 0, towers: 0, ages: [], fell: null, score: 0 });
const fresh = () => ({ seed: FK.seed(), map: FK.mapKind(), rival: false, t: 0, filed: false, sides: Object.fromEntries(D.players.map((p) => [p, blank()])), plans: {}, P: {} }); // E3037
function look() { if (!REC || REC.filed) return; REC.t = FK.K.t; const min = Math.round(FK.K.t / MINUTE); for (const p of D.players) { const s = REC.sides[p]; if (!s || s.fell != null) continue; if (ECON.fell(p)) { s.fell = min; continue; } // E3037
    const J = ECON.jobs(p); Y.forEach((y, i) => { s.mix[i] += of(J[y]); }); s.n += 1; s.peak = Math.max(s.peak, inArmy(p)); s.walls = Math.max(s.walls, count(p, WALL)); s.towers = Math.max(s.towers, count(p, TOWER)); while (s.ages.length < SIDES[p].age) s.ages.push(min); s.score = Math.round(ECON.score(p).total); } putJ(RK.now, REC); }
FK.on('spawn', (u) => sane(() => { const s = REC && SIDES[u.side] && REC.sides[u.side], c = (FK.SH[u.code] || {}).class; if (!s || !(FK.K.t > 0) || !RV.classes.includes(c)) return; s.cls[c] = of(s.cls[c]) + 1; if (s.early == null) s.early = units().filter((v) => v.side === u.side && FK.has(v, 'Gather')).length; })); // E3037 E3044
FK.on('event', (kind, t, a) => sane(() => rivalEvent(kind, t, a))); // E3044
function rivalEvent(kind, t, a) { if (!REC) return; if (kind === 'struck' && t && a && t.kind === 'bld' && a.kind === 'unit' && SIDES[a.side] && a.side !== t.side) { const s = REC.sides[a.side]; if (s && s.first == null) { s.first = Math.round(FK.K.t / MINUTE); s.wave = inArmy(a.side); s.strike = FK.has(t, 'Seat') ? V.strikes[0] : FK.has(t, 'Drop-off') ? V.strikes.at(-1) : V.strikes[1]; } } // E3037
  if (kind === 'win' || kind === 'lose') { look(); file(REC, RW.ends[kind === 'win' ? 'won' : 'lost']); } } // E3038
function file(G, end) { if (!G || G.filed) return; G.filed = true; dropJ(RK.now); const mins = Math.round(G.t / MINUTE); if (mins < RV.least) return; const sides = {}; // E3038
  for (const p of Object.keys(G.sides)) { const s = G.sides[p], m = s.mix.map((x) => x / Math.max(1, s.n)), all = sum(m); sides[p] = { ...s, mix: m.map((x) => (all ? x / all : 0)), lasted: s.fell ?? mins }; }
  const [best] = D.players.filter((p) => p !== ME && sides[p] && G.P[p]).sort((a, b) => sides[b].lasted - sides[a].lasted || sides[b].score - sides[a].score), me = sides[ME], lost = end === RW.ends.lost;
  putJ(RK.plays, [{ seed: G.seed, map: G.map, rival: G.rival, mins, end, sides, P: G.P, best, plans: G.plans }, ...plays()].slice(0, RV.keep));
  const B = book(); for (const L of Object.values(B.lessons)) { L.tried *= RV.fade; L.worked *= RV.fade; } B.games += 1;
  for (const p of Object.keys(G.plans || {})) { const won = sides[p].fell == null && (lost || sides[p].score > me.score); for (const k of G.plans[p]) { const L = (B.lessons[k] = B.lessons[k] || { tried: 0, worked: 0 }); L.tried += 1; if (won) L.worked += 1; } }
  B.hist = [fill(RW.hist, { map: landWord(G.map), min: mins, end, rival: G.rival ? RW.tag : '' }), ...B.hist].slice(0, RV.hist); putJ(RK.book, B); }
const landWord = (k) => fromBook('words').say.opts.map[fromBook('screen').opts.map.indexOf(k)] || k;
const habits = () => sane(readHabits, null); // E3044
function readHabits() { const L = plays().map((g) => g.sides[ME]).filter(Boolean); if (!L.length) return null; const w = L.map((_, i) => RV.fade ** i), W = sum(w), avg = (f) => { const ok = L.map((s, i) => [f(s), w[i]]).filter(([v]) => v != null); return ok.length ? sum(ok.map(([v, x]) => v * x)) / sum(ok.map(([, x]) => x)) : null; }, cls = {}; // E3039
  L.forEach((s, i) => { for (const c of Object.keys(s.cls)) cls[c] = of(cls[c]) + s.cls[c] * w[i]; }); const all = sum(Object.values(cls)), tally = {}; L.forEach((s, i) => { if (s.strike) tally[s.strike] = of(tally[s.strike]) + w[i]; });
  const top = V.likes.map((c) => [c, all ? of(cls[c]) / all : 0]).sort((a, b) => b[1] - a[1])[0];
  return { games: L.length, mix: Y.map((_, i) => avg((s) => s.mix[i])), early: avg((s) => s.early), first: avg((s) => s.first), wave: avg((s) => s.wave), peak: avg((s) => s.peak), top: all && top[1] > 0 ? top : null, walls: sum(L.map((s, i) => (s.walls >= RV.walled ? w[i] : 0))) > W * D.place.half, towers: avg((s) => s.towers), strike: Object.keys(tally).sort((a, b) => tally[b] - tally[a])[0] || null }; }
const within = (x, [lo, hi]) => Math.min(hi, Math.max(lo, Math.round(x))), goalFirst = (P, g) => { P.goals = [g, ...P.goals.filter((x) => x !== g)]; };
function mirror(P, H) { if (sum(H.mix) > 0) P.mix = H.mix.slice(); if (H.early != null) P.early = within(H.early, RV.clamp.early); if (H.wave != null) P.waveMin = within(H.wave, RV.clamp.wave); if (H.peak) P.armyCap = within(H.peak, RV.clamp.cap); // E3040
  if (H.top) { const [lo, hi] = RV.liking; P.likes = H.top[0]; P.liking = lo + (hi - lo) * H.top[1]; } P.walls = H.walls; P.towers = within(of(H.towers), RV.clamp.towers); if (V.strikes.includes(H.strike)) P.strike = H.strike; if (H.first != null && H.first <= RV.late) goalFirst(P, 'army'); }
function counter(P, H, B, r) { const picks = [], rate = (k) => { const L = B.lessons[k]; return L && L.tried > 0 ? L.worked / L.tried : 0; }, choose = (habit) => { const O = RV.answers[habit], best = [...O].sort((a, b) => rate(habit + '>' + b) - rate(habit + '>' + a))[0], rest = O.filter((x) => x !== best), a = r() < RV.try && rest.length ? rest[Math.floor(r() * rest.length)] : best; picks.push(habit + '>' + a); return a; }; // E3040
  if (H.top) { P.likes = choose(H.top[0]); P.liking = RV.liking[1]; }
  for (const habit of [H.first != null && H.first <= RV.late ? 'early' : 'late', H.walls ? 'walls' : 'open']) { const Q = RV.plans[choose(habit)]; for (const [k, x] of Object.entries(Q.mul || {})) if (typeof P[k] === 'number') P[k] = Number.isInteger(P[k]) ? Math.round(P[k] * x) : P[k] * x; for (const [k, x] of Object.entries(Q.add || {})) P[k] = of(P[k]) + x; Object.assign(P, Q.set || {}); if (Q.first) goalFirst(P, Q.first); }
  return picks; }
function rivalDeal(seed) { const H = deal(seed), G = plays(), Hb = habits(), B = book(), r = FK.NS_rng(seed + RV.seed), plans = {}; for (let n = V.burn; n > 0; n--) r(); // E3040
  H.forEach((P, side) => { const role = RV.roles[side]; if (!P || !role) return; P.role = role; plans[side] = [];
    if (role === CHAMP) { const g = G[0], b = g && g.P && g.P[g.best]; if (b) { Object.assign(P, structuredClone(b), { role, was: b.name }); plans[side].push(CHAMP + '>' + b.name); } }
    else if (G.length >= RV.need && Hb) { if (role === MIRROR) mirror(P, Hb); else plans[side] = counter(P, Hb, B, r); } });
  return [H, plans]; }
function briefing() { const H = habits(), U = RW.you; if (!H) return [RW.none]; const L = [fill(RW.read, { n: H.games })]; // E3041
  L.push(H.top ? fill(U.cls, { cls: H.top[0].toLowerCase(), p: Math.round(H.top[1] * D.say.percent) }) : U.noArmy); L.push(H.first != null ? fill(U.first, { m: Math.round(H.first), n: Math.round(of(H.wave)) }) : U.never); L.push(H.walls ? U.walls : U.open); if (H.early != null) L.push(fill(U.early, { n: Math.round(H.early) })); return L; }
function rivalBegin() { REC = fresh(); hand = null; if (!sane(rivalStart, false)) { REC = fresh(); hand = null; } } // E3044 E3234
function rivalStart() { const old = getJ(RK.now, null); if (isRec(old) && !old.filed) sane(() => file(old, RW.ends.left)); else dropJ(RK.now); REC = fresh(); REC.rival = rivalOn(); hand = null; // E3040
  if (REC.rival) { const [H, plans] = rivalDeal(FK.seed()); hand = { seed: FK.seed(), P: H }; REC.plans = plans; naming(); const n = plays().length, c = H.find((P) => P && P.role === CHAMP && P.was); ECON.tell(n < RV.need ? fill(RW.few, { n, need: RV.need }) : briefing().join(' ')); if (c) ECON.tell(fill(RW.champ, { name: SN.byPers[c.was] || c.was })); } // E3041
  for (const p of D.players) if (p !== ME && per(p)) REC.P[p] = structuredClone(per(p)); putJ(RK.now, REC); return true; }
const lessonWord = (k) => RW.lessons[k] || (k.startsWith(CHAMP) ? fill(RW.lessons[CHAMP], { name: SN.byPers[k.split('>')[1]] || k.split('>')[1] }) : k), shown = (x) => Math.round(x * RV.round) / RV.round;
const rival = { on: rivalOn, plays, book, habits, lines: () => sane(briefing, [RW.none]), lessonWord, shown, rec: () => REC, file: (end) => { look(); file(REC, end); }, look, reset: wipe, out: () => ({ book: book(), plays: plays().map((g) => ({ map: g.map, mins: g.mins, end: g.end, rival: g.rival, you: g.sides[ME], best: g.best, plans: g.plans })) }) }; // E3042
const level = () => { DF = A.diff[MENU.S.game.diff]; };
FK.on('begin', () => { level(); rivalBegin(); /* E3040 */ per(D.players[1]); const them = D.players.filter((s) => s !== ME); them.forEach((s, i) => { clock[s] = (DF.react * i) / them.length; }); for (const side of D.players) { if (side === ME) continue; const h = home(side); if (!h) continue; for (const code of A.start) { const [r0, r1] = RG.start, at = spot(code, h.bx, h.by, r0, side, r1); if (!at) continue; const t = ECON.site(side, code, ...at); if (t) { t.done = D.rising.done; t.hp = t.hpMax; FK.wear(t); } } } }); // E712
FK.on('start', () => { rates.clear(); rings.clear(); // E683
  claimT.clear(); helped.clear(); league = null; mind.forEach((_, i) => { mind[i] = {}; }); });
FK.on('tick', (dt) => { if (ECON.result()) return; if (FK.every(RV.beat)) sane(look); /* E3037 E3044 */ if (FK.every(D.beats.slow)) leagueTick(); for (const side of D.players) { if (side === ME) continue; clock[side] += dt; if (clock[side] >= DF.react) { clock[side] -= DF.react; FK.task('think' + side, home(side) ? whileHome(side, thinking(side)) : ECON.fell(side) ? (function* () {})() : rebuilding(side)); } } }); // E2731
FK.on('wave', (side, w, how) => { const m = mind[side]; if (side === ME || !m || !w || w.bid || w.to == null || (how && how !== 'broke')) return; const out = (w.S || []).filter((u) => !u.gone && u.hp > 0), c = out.length ? WAR.centreOf(out) : null, F = ((m.fell ||= {})[w.to] ||= []); F.push(c ? FK.tileAt(c.bx, c.by) : w.k); while (F.length > WV.marks) F.shift(); }); // E2967
FK.on('save', (X) => { X.ai = { clock, rings, claimT, helped, league, mind, hand, rec: REC }; }); // E668 E2674
FK.on('load', ({ ai: M }) => { league = M.league; REC = isRec(M.rec) ? M.rec : fresh(); /* E3037 E3044 */ if (M.hand && M.hand.seed === FK.seed()) { hand = M.hand; naming(); } const keep = { clock, rings, claimT, helped, mind }; for (const k in keep) FK.refill(keep[k], M[k]); rates.clear(); level(); });
return { rival, crossing, bridgeWave, think: (side) => FK.finish(thinking(side)), posts, man, lordship, seaWave, ferryWave, landing, mind, spot, raise, wallPlan, gapOnRoad, chokeClaim, peaceAll, diplomacy, allyDuty, leagueTick, bestCounter, goalOf, needOf, runsOut, rateFrom, plotPays, decideWar, struck, cap, aim, per, ramping, owed, levy, goal: (side) => (goalOf(side, per(side), false) || {}).what || null }; // E1401
})();
