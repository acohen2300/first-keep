'use strict';
// E227
window.WAR = (() => {
const { D, C, W, K, A, SIDES, N, isIdle } = FK, STD = []; // E961
// E170
const things = FK.rest, units = FK.units, T = D.tile, [ME] = D.players, MO = D.nerve, FL = D.flanking, AR = D.army, GR = D.ranks, FLY = D.flight, FM = D.forms, ST = FK.SPRITE, WD = fromBook('words').army;
const HU = D.hud, CH = D.charge, FB = D.fallback, CK = D.choke, AM = D.ambush, FAM = D.familiar, DI = D.direct, WO = fromBook('words').orders, ORD = new Set(), MS = {}; // E406
const stat = (u) => FK.statRow(u.code, u.side);
const hpMax = (t) => FK.stat(t.code, t.side, 'hp');
const armed = (u) => !!SIDES[u.side] && FK.has(u, 'Fight') && !FK.has(u, 'Gather');
const SB = fromBook('sides'), rel = new Map(); // E285
const GROUP = new Map(Object.keys(SB.groups).flatMap((g) => SB.groups[g].map((c) => [c, g])).reverse()); // E2202
const groupOf = (x) => (SIDES[x.side] ? null : SB.beasts.includes(x.code) ? 'beast' : x.horde && !x.backT ? 'out' : GROUP.get(x.code) || 'nat'); // E286
const stance = (a, b) => (a === b ? null : rel.get(a + ' ' + b) ?? SB.start), treaty = (a, b, s) => { if (SB.stances.includes(s)) { rel.set(a + ' ' + b, s); rel.set(b + ' ' + a, s); allySlot(a, b, s); } }; // E287
const [WARS, , ALLY] = SB.stances, atWar = (a, b) => stance(a, b) === WARS, friendly = (a, b) => a === b || stance(a, b) === ALLY; // E2200
const allySlot = (a, b, s) => { if (SIDES[a] && SIDES[b]) for (const [x, y] of [[a, b], [b, a]]) if (s === ALLY) SIDES[x].ally = y; else if (SIDES[x].ally === y) SIDES[x].ally = null; }; // E2521
function isFoe(o, x, me) { if (x.side === o) return false; if (!SIDES[x.side]) { const g = groupOf(x); return g === 'beast' || atWar(o, g); } if (SIDES[o]) return atWar(o, x.side); // E288
  const g = (me && groupOf(me)) || 'nat'; return g === 'beast' || (atWar(x.side, g) && x.side === ME); } // E289
const tame = (u, v) => u.side === ME && v.kind === 'unit' && !SIDES[v.side] && !(v.target && v.target.side === ME); // E937
const foeOf = (side, b, a) => !b.hid && !b.veil && !FK.has(b, 'Envoy') && isFoe(side, b, a) && FK.inSight(b, side, a), enemies = (a, b) => foeOf(a.side, b, a);
const edgeDist = (u, t) => { if (t.kind !== 'bld') return FK.dist(u, t) / T; const [sx, sy] = FK.fromBoard(u.bx, u.by); return Math.hypot(Math.max(0, t.i * T - sx, sx - (t.i + t.n) * T), Math.max(0, t.j * T - sy, sy - (t.j + t.n) * T)) / T; }; // E228
const alive = (t) => t.hp > 0 && !t.gone, up = (t) => t.done >= 1 && alive(t), due = (x) => !(x > 0), half = (x) => x / 2; // E229
const gap = (u, p) => FK.dist(u, p) / T, dir = (dx, dy) => { const d = Math.hypot(dx, dy) || 1; return [dx / d, dy / d, d]; }, beast = (x) => groupOf(x) === 'beast';
const ranged = (u) => stat(u).rng > FL.melee, routing = (u) => u.job === 'rout' && u.routAt != null, clsOf = (c) => FK.SH[c].class, rider = (u) => clsOf(u.code) === 'Riders', engine = (u) => clsOf(u.code) === 'Engines';
const TK = FK.TK, knows = (side, k) => !!SIDES[side] && SIDES[side].techs.has(TK[k]); // E382
// E383
const SQ = { plan: [], form: [], temper: [], intent: [], sel: null }, SHAPES = Object.keys(FM).filter((k) => !['column', 'wide', 'crescent', 'battery', 'loose'].includes(k)), DIAL = { temper: WD.tempers, form: SHAPES, intent: WD.intents };
const fresh = () => { SQ.plan = WD.squads.map(() => ({})); SQ.temper = WD.squads.map(() => AR.temper.guard); SQ.form = WD.squads.map(() => SHAPES.indexOf('line')); SQ.intent = WD.squads.map(() => AR.intent.engage); SQ.sel = null; };
const mine = (u) => u.side === ME && u.bn != null, temperOf = (u) => (u.wall ? AR.temper.hold : mine(u) ? SQ.temper[u.bn] : AR.temper.guard), temper = (u) => D.tempers[temperOf(u)], intent = (u) => (mine(u) ? SQ.intent[u.bn] : AR.intent.engage);
const SP = D.specialty, toDeath = (u) => u.heart === 'death', grit = (u) => (u.stand || toDeath(u) ? 0 : u.heart === 'focused' ? 1 / D.courage.focused : 1); // E2662
const formOf = (u) => { const f = u.form && u.form !== 'line' && (u.form === 'loose' || knows(u.side, 'formations')) ? u.form : null; return f === 'specialty' ? SP.of[clsOf(u.code)] || 'line' : f || (mine(u) && knows(ME, 'formations') ? SHAPES[SQ.form[u.bn]] : 'line'); }; // E2663
const onMarch = (u) => u.job === 'march', broken = (u) => u.job === 'rout' && u.routAt != null, /* E2792 */ marching = (u) => onMarch(u) && !u.target && !!u.path;
const shapeOf = (u) => FM[u.wall ? DI.wall.shape : drillOn(u) ? u.drill.shape : marching(u) && u.form !== 'loose' && knows(u.side, 'command') /* E2921 */ ? 'column' : formOf(u)];
const kiteOf = (u) => !!stat(u).kite || (knows(u.side, 'engage') && (stat(u).tags || []).includes('ranged') && temperOf(u) !== AR.temper.press);
const dialOf = (key, a) => { const [v, ...more] = a == null ? new Set(SQ[key]) : [SQ[key][a]]; return more.length ? null : v; };
const cycle = (key, a) => { const nx = ((dialOf(key, a) ?? -1) + 1) % DIAL[key].length; if (a == null) SQ[key] = SQ[key].map(() => nx); else SQ[key][a] = nx; };
const sum = (S, f) => S.reduce((n, x) => n + f(x), 0);
function rebattalion() { // E384
  const S = armyOf(ME), left = SQ.plan.map((P) => ({ ...P })), room = (u, i) => left[i][clsOf(u.code)] > 0, take = (u, i) => { left[i][clsOf(u.code)]--; u.bn = i; };
  for (const u of S) if (!knows(ME, 'command') || u.bn == null || !room(u, u.bn)) u.bn = null; else take(u, u.bn);
  for (const u of S) if (u.bn == null && knows(ME, 'command')) { const i = SQ.plan.findIndex((_, i) => room(u, i)); if (SQ.plan[i]) take(u, i); } }
function plan(i, cls, up) { const P = SQ.plan[i], cur = P[cls] ?? 0, [ten, one, five] = AR.steps, st = (up ? cur < ten : cur <= ten) ? one : five, others = sum(Object.keys(P), (q) => P[q]) - cur; // E385
  P[cls] = Math.min(Math.max(cur, D.squad - others), Math.max(0, up ? cur + st : cur - st)); if (!P[cls]) delete P[cls]; rebattalion(); }
const squad = (i) => armyOf(ME).filter((u) => u.bn === i), orders = (side) => armyFree(side, 'rout').filter((u) => side !== ME || SQ.sel == null || u.bn === SQ.sel);
function lack(i) { const gap = { ...SQ.plan[i] }, less = (c, n) => { gap[clsOf(c)] -= n; }; for (const u of squad(i)) less(u.code, 1); for (const b of things()) if (b.side === ME) for (const j of b.q || []) if (j.plan && j.bn === i) for (const c in j.plan) less(c, j.plan[c]); // E386
  const out = {}; for (const cls in gap) { const k = FK.civKind(FK.kinds(cls).find((c) => FK.aged(FK.civKind(c, ME), ME)), ME); if (gap[cls] > 0 && k) out[k] = gap[cls]; } return out; }
// E230
const wear = (u) => (SIDES[u.side] && (K.rain > D.air.wet || K.snowing > D.air.wet || K.temp < 0) ? /* E2830 */ 1 - D.wear * (1 - Math.min(1, FK.stat(u.code, u.side, 'wear'))) : 1);
const dmgOf = (u) => FK.stat(u.code, u.side, 'atk') * wear(u) * (rider(u) ? shapeOf(u).dmg : 1) * temper(u).dmg * ECON.hungerOf(u.side) * ZE.mul ** (u.zeal > K.t) * D.health.dmg ** (u.sick > K.t) * FK.evKnob('dmg');
const vsOf = (u) => Object.assign({}, stat(u).vs, ...FK.ranks(u.code, u.side).map((c) => BOOKS.tech[c].value.rank.vs)), tagsOf = (t) => [clsOf(t.code), ...(stat(t).tags || [])];
const vs = (a, t) => { const v = vsOf(a); return Math.max(...[t.code, ...tagsOf(t)].map((k) => v[k] || 1)); }; // E282
function fromWhere(t, a) { // E387
  const free = t.fx == null || !((t.target && t.target !== a) || t.stuck > K.t || routing(t)), [dx, dy] = dir(a.bx - t.bx, a.by - t.by); let [fx, fy] = [t.fx, t.fy], cover = false;
  if (!free) FK.unitsNear(t, FL.line * T, (v) => { if (v.side !== t.side || !armed(v) || !alive(v) || v.fx == null) return; fx += v.fx; fy += v.fy; const [ex, ey, e] = dir(v.bx - t.bx, v.by - t.by); if (e < FL.cover * T && ex * dx + ey * dy > FL.cos) cover = true; });
  const [gx, gy] = dir(fx, fy); return free || cover ? MO.front : dx * gx + dy * gy; }
function damage(a, t, base = dmgOf(a)) { const A = a.kind === 'unit' ? stat(a) : {}, melee = A.rng <= FL.melee; if (t.kind === 'bld') return base * FK.stat(a.code, a.side, 'bld'); let d = base * vs(a, t) * (a.kind === 'unit' ? 1 - FAM.fight * (1 - (a.fam ?? 1)) : 1); // E355
  if (FK.has(t, 'Prey') && FK.has(a, 'Gather')) d *= D.hunt.blow;
  if (armed(t)) { const F = shapeOf(t); if (beast(a)) d *= MO.wild; if (routing(t)) d *= MO.routHit; if (t.fb > K.t) d *= FB.hit; d *= FK.stat(t.code, t.side, 'armor') * F.hit * (rider(a) ? F.vsRiders : 1); if (melee && fromWhere(t, a) < FL.behind) d *= D.flank; }
  if (t.kind === 'unit' && FK.inWoods(t.k)) { if (!melee) d *= Math.exp(-D.woods.stems * D.woods.trunk * FK.woodsLine(a, t)); // E875
    else { let n = 0; FK.unitsNear(t, FL.line * D.tile, (v) => { if (v.target === t && v.side === a.side && alive(v)) n++; }); d /= Math.max(1, n); } } // E876
  if (!melee && armed(t)) d *= shapeOf(t).vsShot; // E2728
  return stat(t).rarmor && !melee ? d * stat(t).rarmor : d; }
function hit(a, t, base) { if (a.kind === 'unit' && caught(a, t)) return ECON.takePrisoner(a.side, t); const d = damage(a, t, base), u = a.kind === 'unit'; FK.harm(t, d, a); t.hurtT = K.t; if (t.kind === 'unit' && t.mute) { t.mute = false; FK.unitsNear(t, MO.crowd * T, (v) => { if (v.side === t.side) v.mute = false; }); } /* E2747 */ if (u && t.kind === 'unit' && isEl(t) && ranged(a)) t.mor = Math.max(0, t.mor - (EL.panic * d) / t.hpMax); if (SIDES[t.side]) FK.fire('event', 'struck', t, a); if (u && t.kind === 'unit' && SIDES[t.side] && alive(a) && !(K.t - t.cryT < D.scan)) { t.cryT = K.t; FK.unitsNear(t, MO.crowd * T, (v) => { if (v.side === t.side && armed(v) && alive(v) && !v.target && !v.inside && (isIdle(v) || v.job === 'hold' || (v.sent && onMarch(v) && !v.ord /* E2959 */)) && temperOf(v) !== AR.temper.hold && !v.stand && !tame(v, a) && enemies(v, a) && !dry(v, a)) { v.was = isIdle(v) ? null : v.goal; fight(v, a, true); v.path = null; } }); } // E1019 E2706 E2821
  sparks.push({ x: t.bx, y: t.by, t: K.t }); sparks.splice(0, sparks.length - FLY.sparks); // E231
  if (u && SIDES[a.side] && !SIDES[t.side]) ECON.struck(a.side, groupOf(t)); // E518
  if (u) { FK.impact(a, t); if (ranged(a)) shot(a, t, W[FK.SH[a.code].body].height); if (!SIDES[t.side]) { t.aggro = a; if (t.job !== 'fight' && stat(t).atk) fight(t, a); } if (t.kind === 'bld') ECON.shot(a, t, d); }
  if (t.kind === 'unit' && (!u || ranged(a))) ECON.kindle(a, t); // E3025
  if (!alive(t)) { if (armed(a)) a.mor = Math.min(MO.full, a.mor + MO.kill); die(t, a); } }
const iceShy = (side) => { if (!SIDES[side]) return; for (const v of units()) if (v.side === side && alive(v) && !v.inside) { const goal = v.job === 'march' || v.then === 'march' ? v.goal : null; if (FK.onIce(v)) { v.back = goal; FK.offIce(v); if (goal != null) v.then = 'idle'; } v.shy = K.t + D.season; if (!FK.onIce(v) && goal != null) march(v, goal); } }; // E1017
FK.on('cracking', (k, mine, sides) => { for (const s of sides || []) iceShy(s); }); FK.on('drown', (u) => { const side = u.side; die(u, null, 'drowned'); iceShy(side); }); // E796
const winning = (v, lost) => { const b = v.focus, O = v.ord; return !!(b && b.kind === 'bld' && alive(b) && O && O.n0 && b.hpMax - b.hp >= b.hpMax * (1 - units().filter((x) => x.ord === O && x !== lost && alive(x)).length / O.n0)); }; // E1280
function die(t, by, why) { t.killer = by && by.side; /* E2694 */ t.why = by ? null : why || 'unknown'; if (t.ord) befall(t.ord, 'dead'); if (t.kind === 'bld') { if (by && SIDES[by.side] && by.side !== t.side) { for (const [y, n] of Object.entries(D.cost[t.code] || {})) ECON.earn(by.side, y, Math.floor(n * D.plunder), 'loot'); if (by.side === ME) FK.fire('event', 'plunder', t); } FK.fire('event', 'fell', t); FK.unbuild(t); return; } // E356
  if (armed(t)) { const near = []; FK.unitsNear(t, MO.crowd * T, (v) => { if (v.side === t.side && armed(v) && alive(v) && gap(t, v) < MO.crowd) near.push(v); }); for (const v of near) if (!winning(v, t)) v.mor -= grit(v) / (D.breakAt * (near.length + 1)); } // E388
  t.gone = true; const us = units(), c = FK.has(t, 'Prey') && FK.lay('meat', t.bx, t.by, D.meat[t.code]); if (us.includes(t)) us.splice(us.indexOf(t), 1); FK.fire('gone', t); for (const u of us) if (u.target === t) { u.target = null; if (c && FK.has(u, 'Gather')) ECON.gatherAt(u, c); } }
// E232
const power1 = (u) => ((u.hp * Math.max(D.leastBlow, dmgOf(u))) / D.odds.per) * (stat(u).bonly ? D.odds.bonly : 1);
const groupPower = (u) => { let p = power1(u); FK.unitsNear(u, AR.group * T, (v) => { if (v.side === u.side && armed(v) && alive(v)) p += power1(v); }); return p; };
const canBeat = (u, v, g = groupPower(u)) => g * vs(u, v) > power1(v) * vs(v, u); // E389 E2812
const worth = (u, v, d) => { const mine = (dmgOf(u) * vs(u, v)) / stat(u).rof, reach = (Math.max(0, d - stat(u).rng) * T) / D.upm / FK.stat(u.code, u.side, 'spd'); return mine > 0 ? ((stat(v).rof ? (dmgOf(v) * vs(v, u)) / stat(v).rof : null) + AR.least) / (v.hp / mine + reach) : 0; };
const warBoat = (u) => FK.has(u, 'Volley'), dry = (u, v) => FK.has(v, 'Float') && !FK.has(u, 'Float') && !ranged(u); // E2915
function bestFoe(u, r) { let best = null, bv = -Infinity, bb = false, gp; FK.unitsNear(u, r * T, (v) => { if (!enemies(u, v) || !alive(v) || edgeDist(u, v) > r || dry(u, v)) return; const beat = canBeat(u, v, (gp ??= groupPower(u))), V = worth(u, v, edgeDist(u, v)); if ((beat && !bb) || (beat === bb && V > bv)) [best, bv, bb] = [v, V, beat]; }); return best; } // E233
const nearest = (u, r, at = u, ok = alive) => { let best = null; FK.unitsNear(at, r * T, (v) => { if (enemies(u, v) && alive(v) && ok(v) && !dry(u, v) && gap(at, v) < r && (!best || gap(at, v) < gap(at, best))) best = v; }); return best; };
const foeBld = (u, r) => { let best = null; FK.bldsNear(u.bx, u.by, (r + D.large) * T, (t) => { if (SIDES[t.side] && enemies(u, t) && alive(t) && edgeDist(u, t) <= r && (!best || edgeDist(u, t) < edgeDist(u, best))) best = t; }); return best; };
function choose(u, r) { let best = null; FK.unitsNear(u, r * T, (t) => { if (enemies(u, t) && alive(t) && !dry(u, t) && edgeDist(u, t) <= r && (SIDES[t.side] || t.target === u) && (!best || worth(u, t, edgeDist(u, t)) > worth(u, best, edgeDist(u, best)))) best = t; }); return best; }
const ringOf = (u, t) => { const r = Math.max(Math.SQRT2, stat(u).rng); return [(q) => q !== t.k && edgeDist(mid(q), t) <= r, t.kind === 'bld' ? FK.tileAt(t.bx, t.by) : t.k]; }, /* E2675 */ toward = (u, t) => { return FK.walkTo(u, ...ringOf(u, t), u.focus === t ? undefined : D.chase); }; // E234
const home = (side) => FK.seatOf(side) || things().find((t) => t.kind === 'bld' && t.side === side); // E235
const nearHome = (u, t) => (u.home && gap(t, u.home) < D.yard) || (!!home(u.side) && gap(t, home(u.side)) < D.yard); // E390
const waves = SIDES.map(() => null); // E236
function fight(u, t, told) { u.job = 'fight'; u.target = t; u.then = null; u.focus = told ? t : null; }
const unpost = (u) => { if (u.esc) Object.assign(u, { esc: null, home: null }); }, /* E2928 */ hold = (S) => { for (const u of S) unpost(u); for (const u of S) Object.assign(u, { path: null, goal: u.k, job: 'hold', target: null, focus: null, aimT: null, was: null, sent: false, ord: null, rb: null, stand: true, holdNext: false }); }, /* E2819 */ holdAfter = (S) => { const busy = S.filter((u) => onMarch(u) || u.target); for (const u of busy) u.holdNext = true; hold(S.filter((u) => !busy.includes(u))); return busy.length; }, rest = (u) => { if (u.holdNext) hold([u]); }; // E2795
const nearK = (q, k, r) => Math.abs(q % N - k % N) <= r && Math.abs(Math.floor(q / N) - Math.floor(k / N)) <= r;
const atK = (k) => (q) => q === k || nearK(q, k, FK.walkable(k) ? 0 : D.near.goal);
function march(u, k) { u.mvT = K.t; u.job = 'march'; u.goal = k; u.target = null; u.then = 'march'; if (!FK.walkTo(u, atK(k), k)) { u.job = 'idle'; block(u); } } // E237
const CY = D.convoy, turnOf = (n) => (n * CY.stagger) % CY.most, onWay = (u, p, then) => Object.assign(u, { path: p, at: Math.min(1, p.length - 1), then }), lineUp = (u, g, p, n) => { Object.assign(u, { mvT: K.t, job: 'march', goal: g, target: null, path: null, then: 'march' }); if (p) onWay(u, p, 'march'); else u.rp = turnOf(n); }; // E999
function join(u, L, g) { let j = 0, bd = Infinity; L.forEach((q, n) => { const d = tl(u.k, q); if (d < bd) [j, bd] = [n, d]; }); if (bd > CY.near) return null;
  const on = new Map(L.slice(j).map((q, n) => [q, j + n])), a = bd ? FK.findPath(u.k, (q) => on.has(q), L[j], CY.tries, u) : [u.k]; if (!a) return null;
  const end = L[L.length - 1], z = g == null || g === end ? null : FK.findPath(end, (q) => q === g, g, CY.tries, u); return [...a, ...L.slice(on.get(a[a.length - 1]) + 1), ...(z ? z.slice(1) : [])]; }
function convoy(S, goal, near) { const c = centreOf(S), lead = S.reduce((a, b) => (far(a, c) <= far(b, c) ? a : b)); return FK.findPath(lead.k, goal, near, undefined, lead); } // E1000
function landK(k) { const R = FK.reach(ME), i0 = k % N, j0 = (k - i0) / N; if (R.has(k)) return k; let best = k, bd = Infinity; for (let dj = -CY.snap; dj <= CY.snap; dj++) for (let di = -CY.snap; di <= CY.snap; di++) { const i = i0 + di, j = j0 + dj, d = Math.hypot(di, dj); if (i >= 0 && j >= 0 && i < N && j < N && d < bd && R.has(j * N + i)) [best, bd] = [j * N + i, d]; } return best; } // E1001
const block = (u) => { const b = foeBld(u, FL.melee); if (b) fight(u, b); }; // E391
const BR = D.breach; // E1480
function inWay(u, t) { const a = tileOf(u), z = tileOf(t), i0 = a % N, j0 = (a - i0) / N, i1 = z % N, j1 = (z - i1) / N, n = Math.max(Math.abs(i1 - i0), Math.abs(j1 - j0)); let wall = null, other = null; // E1481
  for (let s = 1; s <= n && !wall; s++) { const i = Math.round(i0 + ((i1 - i0) * s) / n), j = Math.round(j0 + ((j1 - j0) * s) / n); FK.bldsNear(...FK.tileMid(j * N + i), D.large * T, (b) => { if (b === t || !SIDES[b.side] || !isFoe(u.side, b, u) || !alive(b) || i < b.i || i >= b.i + b.n || j < b.j || j >= b.j + b.n) return false; if (ECON.wallish(b)) wall = b; else other ||= b; return !!wall; }); } // E1482
  return wall || other; } // E1488
const wayTo = (a, k, who) => !!FK.findPath(a, atK(k), k, undefined, who), wallTo = (u, t, most) => { const w = inWay(u, t), ok = (b) => wayTo(u.k, tileOf(b), u); if (w && ok(w)) return w; return things().filter((b) => b.kind === 'bld' && b.side === t.side && ECON.wallish(b) && alive(b)).sort((p, q) => far(u, p) - far(u, q)).slice(0, most).find(ok) || null; }; // E2811
const inReach = (u) => { const S = []; FK.bldsNear(u.bx, u.by, (BR.look + D.large) * T, (b) => { if (SIDES[b.side] && isFoe(u.side, b, u) && FK.has(b, 'Shoot') && up(b) && edgeDist(u, b) <= reachOf(b, u)) S.push(b); }); return S; }; // E1483
function backOff(u) { const S = inReach(u); if (!S.length) return false; const c = centreOf(S), [dx, dy] = dir(u.bx - c.bx, u.by - c.by), m = Math.max(...S.map((b) => reachOf(b, u) - edgeDist(u, b))) + BR.spare; march(u, FK.tileAt(u.bx + dx * m * T, u.by + dy * m * T)); return true; } // E1484
const THRU = new WeakMap(); function thruWay(u, t) { const C = THRU.get(t) || THRU.set(t, new Map()).get(t), c = C.get(u.side); if (c && K.t - c.t < BR.wait * D.repath) return c.b && alive(c.b) ? c.b : null; const at = new Map(); for (const b of FK.blds()) if (b !== t && SIDES[b.side] && isFoe(u.side, b, u) && alive(b)) for (let y = b.j; y < b.j + b.n; y++) for (let x = b.i; x < b.i + b.n; x++) at.set(y * N + x, b); // E2717
  const P = at.size ? FK.searchPath(u.k, ...ringOf(u, t), D.tries.far, u, at) : null, q = P && P.find((k) => at.has(k)), b = q == null ? null : at.get(q); C.set(u.side, { t: K.t, b }); return b; }
function breach(u, t) { const w = inWay(u, t) || thruWay(u, t); if (w) { u.aim = { ...(u.aim && u.aim.w === t ? u.aim : { t, told: u.focus === t }), w }; fight(u, w, true); return; } // E1485
  befall(u.ord, 'no way'); Object.assign(u, { target: null, aim: null, job: 'idle', rp: BR.wait * D.repath }); if (!backOff(u)) block(u); } // E1489
FK.on('gone', (b) => { if (b.kind !== 'bld') return; for (const u of units()) if (u.aim && u.target === u.aim.w && u.aim.w.side === b.side) { const { t, told } = u.aim; u.aim = null; if (alive(t)) { fight(u, t, told); u.path = null; } } }); // E1486
function recall(side, how) { const w = waves[side]; waves[side] = null; if (w) FK.fire('wave', side, w, how); /* E2782 */ homeAll(w && w.S ? w.S.filter((u) => !u.gone && u.side === side) : orders(side)); } // E2466
const guardsOf = (t) => units().filter((u) => u.esc === t), guard = (S, t) => { const room = t && D.trade.guard - guardsOf(t).length; S.filter((u) => armed(u) && u.esc !== t).filter((u, i) => !t || i < room).forEach((u) => Object.assign(u, { esc: t, home: t })); }; // E493
const toPost = (u) => (u.esc.kind === 'bld' ? FK.goBy(u, u.esc) : FK.go(u, FK.tileAt(u.esc.bx, u.esc.by))), ward = (S, t) => { const G = S.filter((u) => armed(u) && u !== t && alive(u) && !u.inside); for (const u of G) { Object.assign(u, { esc: t, home: t, ord: null, co: null, target: null, focus: null, aimT: null, was: null, goal: null, sent: false, mute: false, drill: null, wall: false, job: 'idle', path: null }); toPost(u); } return G.length; }; // E2928 E2963
FK.on('gone', (t) => { for (const u of guardsOf(t)) Object.assign(u, { esc: null, home: null }); });
FK.on('tick', () => { for (const u of units()) if (u.esc && !alive(u.esc)) unpost(u); }); // E2928
FK.on('tick', () => { for (const c of units()) if (FK.has(c, 'Trade') && c.side >= 0) { const G = guardsOf(c).filter(alive); c.convoy = G.length > 0 && G.some((g) => gap(g, c) > D.trade.near * D.trade.wait); } }); // E1046
function homeAll(S) { for (const u of S) { const h = home(u.side); Object.assign(u, { job: 'rout', routAt: null, target: null, goal: null, then: 'idle', ord: null, co: null, was: null, focus: null, aimT: null, sent: false, drill: null, wall: false, stand: false, holdNext: false, mute: false, amb: null, hid: false, esc: null }); if (!h || !FK.goBy(u, h)) u.job = 'idle'; } }
function attack(side, k, army = orders(side)) { if (!army.length) return 0; waves[side] = { n0: army.length, k, t: 0, hp: 0 }; if (!dress(army, k)) { waves[side] = null; return 0; } if (side === ME) FK.fire('event', 'march', army[0]); return army.length; } // E2710
const armyOf = (side) => units().filter((u) => u.side === side && ECON.soldier(u.code)), BUSY = { rout: (u) => u.job === 'rout' }, armyFree = (side, ...skip) => armyOf(side).filter((u) => !skip.some((k) => BUSY[k](u))); // E372
// E392
function slots(S, shape, drill) { const n = S.length, nf = sum(S, (u) => !ranged(u)), turn = 2 * Math.PI, ring = (Math.max(nf, GR.ring) * GR.gap) / turn, w = shape === 'wide' || shape === 'battery' ? SP.wide : 1; /* E2727 */ // E2664
  const cols = { column: Math.min(n, GR.column), square: Math.ceil(Math.sqrt(n)), front: n, choke: (drill && drill.cols) || GR.choke }[shape] || Math.min(GR.most, Math.max(1, Math.round(Math.sqrt(n * GR.rows))));
  return S.map((u, i) => { let c, r; if (shape === 'loose') { const a = i * SP.loose * turn, rr = GR.gap * Math.sqrt(i); [c, r] = [Math.cos(a) * rr, Math.sin(a) * rr]; } /* E2765 */ else if (shape === 'support') { const on = i < nf, m = Math.max(1, on ? nf : n - nf), j = on ? i : i - nf, rr = on ? ring : Math.max(0, ring - GR.gap) * Math.sqrt((j + 0.5) / m); [c, r] = [Math.cos((j / m) * turn) * rr, Math.sin((j / m) * turn) * rr]; }
    else { const ri = shape === 'wedge' ? Math.floor(half(Math.sqrt(8 * i + 1) - 1)) : Math.floor(i / cols); c = (shape === 'wedge' ? i - half(ri * (ri + 1) + ri) : (i % cols) - half(cols - 1) + ((shape === 'wide' || shape === 'battery') && ri % 2 ? half(1) : 0)) * GR.gap * w; r = -ri * GR.gap * w; }
    const R = drill && drill.arc ? drill.arc.r : shape === 'crescent' ? Math.max(GR.gap, (n * GR.gap) / (SP.arc * turn)) : 0; if (R) { const a = ((i - half(n)) * GR.gap + half(GR.gap)) / R; [c, r] = [Math.sin(a) * R, R - Math.cos(a) * R]; } // E407
    return [c, r]; }); }
function blocks(S) { const by = new Map(), at = new Map(), sp = SP.spare * GR.gap; for (const u of S) { const c = SP.place[clsOf(u.code)] ? clsOf(u.code) : 'Foot'; (by.get(c) || by.set(c, []).get(c)).push(u); } // E2665
  const L = Object.keys(SP.place).filter((c) => by.has(c)).map((c) => { const G = by.get(c), P = slots(G, SP.of[c]), X = P.map(([x]) => x), Y = P.map(([, y]) => y); return { c, G, P, x0: Math.min(...X), x1: Math.max(...X), y0: Math.min(...Y), y1: Math.max(...Y) }; });
  let back = 0, wide = 0; for (const b of L) if (!SP.place[b.c][0]) { const dy = back - b.y1, dx = -half(b.x0 + b.x1); b.P.forEach((p) => { p[0] += dx; p[1] += dy; }); wide = Math.max(wide, half(b.x1 - b.x0)); back -= b.y1 - b.y0 + sp; }
  for (const b of L) if (SP.place[b.c][0]) { const dx = SP.place[b.c][0] * (wide + sp + half(b.x1 - b.x0)) - half(b.x0 + b.x1), dy = SP.place[b.c][1] * sp - b.y1; b.P.forEach((p) => { p[0] += dx; p[1] += dy; }); }
  for (const b of L) b.G.forEach((u, n) => at.set(u, b.P[n])); return at; }
function dress(S, k, form, drill, face) { const L = drill ? null : convoy(S, atK(k), k); if (!drill && !L) return false; const co = {}; const [s0] = S, shape = form || formOf(s0), [tx, ty] = FK.tileMid(k), h = home(s0.side) || { bx: tx, by: ty }, [fx, fy] = (drill && drill.f) || face || dir(tx - h.bx, ty - h.by), n = S.length, slow = Math.min(...S.filter((u) => !engine(u)).map((u) => FK.stat(u.code, u.side, 'spd')));
  S.sort((a, b) => (a.bn ?? n) - (b.bn ?? n) || ranged(a) - ranged(b)); const spec = !form && !drill && s0.form === 'specialty' && knows(s0.side, 'formations'), at = spec ? blocks(S) : null, P = spec ? null : slots(S, shape, drill);
  const O = S.map((u, i) => (spec ? at.get(u) : P[i])), W = drill ? O : places(S, O, fx, fy, spec), R = Math.max(...O.map(([c, r]) => Math.hypot(c, r))) + GR.gap, e = L ? L.findIndex((q) => tl(q, k) <= R) : 0, gate = e > 0 ? L.slice(0, e + 1) : null; // E2808
  const took = new Set(), beside = (g) => { for (let d = 1; g >= 0 && d <= GR.shift; d++) for (let dj = -d; dj <= d; dj++) for (let di = -d; di <= d; di++) { const i = (g % N) + di, j = Math.floor(g / N) + dj, q = j * N + i; if (Math.max(Math.abs(di), Math.abs(dj)) === d && i >= 0 && j >= 0 && i < N && j < N && FK.walkable(q) && !took.has(q)) return q; } return k; };
  S.forEach((u, i) => { const [c, r] = W[i], x = tx + (fx * r - fy * c) * T, y = ty + (fy * r + fx * c) * T, g = FK.tileAt(x, y), ok = g >= 0 && FK.walkable(g) && !took.has(g), to = ok ? g : drill ? k : beside(g); took.add(to); Object.assign(u, { fx, fy, slot: ok && !drill ? [x, y] : null, slow: Math.min(1, slow / FK.stat(u.code, u.side, 'spd')), sent: false, focus: null, aimT: null, was: null, broke: false, co, /* E2819 E2822 E2826 */ drill: drill && { ...drill, shape, k: to, from: { bx: u.bx, by: u.by } } }); if (u.drill) march(u, u.drill.k); else lineUp(u, to, gate && tl(u.k, k) > R ? join(u, gate, to) : null, i); }); return L; }
function places(S, O, fx, fy, spec) { const c = centreOf(S), m = [sum(O, ([x]) => x) / O.length, sum(O, ([, y]) => y) / O.length], kin = (u) => `${u.bn ?? ''}|${spec ? clsOf(u.code) : ranged(u)}`, by = new Map(), W = S.map(() => null); S.forEach((u, i) => (by.get(kin(u)) || by.set(kin(u), []).get(kin(u))).push(i)); // E2808
  for (const I of by.values()) { const A = I.map((i) => [((S[i].bx - c.bx) * -fy + (S[i].by - c.by) * fx) / T + m[0], ((S[i].bx - c.bx) * fx + (S[i].by - c.by) * fy) / T + m[1]]), prs = [], men = new Set(), took = new Set(); I.forEach((_, a) => I.forEach((j, b) => prs.push([Math.hypot(A[a][0] - O[j][0], A[a][1] - O[j][1]), a, b]))); prs.sort((x, y) => x[0] - y[0]); for (const [, a, b] of prs) if (!men.has(a) && !took.has(b)) { men.add(a); took.add(b); W[I[a]] = O[I[b]]; } } return W; }
function reform(S) { const G = S.filter((u) => armed(u) && alive(u)); if (!G.length || G.some((u) => u.target || u.job === 'rout' || (!u.stand && !u.ord))) return false; const [g] = G, going = G.filter(onMarch), ok = !!dress(G, going.length && g.fwdK != null ? g.fwdK : kOf(centreOf(G)), null, null, [g.fx ?? GR.face[0], g.fy ?? GR.face[1]]); if (ok) for (const u of going) u.sent = true; return ok; } // E2667 E2796
const tired = (S) => { for (const u of S) u.tire = CH.slow; }; // E806
const drillOn = (u) => !!(u.drill && (u.drill.until ?? Infinity) > K.t && u.goal === u.drill.k && (u.job === 'march' || u.job === 'hold')); // E393
function drillHold(u) { const L = u.drill; if (!drillOn(u) || L.held) return; const [x, y] = FK.tileMid(u.goal), mine = far(u, { bx: x, by: y }) / D.upm / FK.pace(u); let foe = Infinity; for (const f of u.side === ME ? foesNear(u) : foesBy(u)) foe = Math.min(foe, far(f, u) / D.upm / FK.pace(f)); // E2824
  if (foe < mine) { L.held = true; L.k = FK.tileAt(u.bx, u.by); Object.assign(u, { path: null, goal: L.k, job: 'hold' }); } }
function formHome() { const at = new Map(); for (const u of units()) if (armed(u) && !u.esc) { const b = u.hb && alive(u.hb) ? u.hb : home(u.side); if (!b) continue; const H = at.get(b) || at.set(b, new Map()).get(b), k = u.bn ?? u.code; (H.get(k) || H.set(k, []).get(k)).push(u); } // E394
  for (const [b, blocks] of at) { const [fx, fy] = GR.face, out = (half(b.n) + GR.yard) * T, list = [...blocks.keys()].sort((p, q) => String(p).localeCompare(String(q))).map((k) => blocks.get(k).sort((p, q) => ranged(p) - ranged(q)));
    const cols = list.map((a) => Math.min(GR.cols, Math.ceil(Math.sqrt(a.length * GR.block)))); let x0 = half(-(sum(cols, (c) => c + 1) - 1) * GR.gap);
    list.forEach((a, bi) => { a.forEach((u, i) => { const c = (x0 + ((i % cols[bi]) + 0.5) * GR.gap) * T, r = out + Math.floor(i / cols[bi]) * GR.gap * T; u.home = { bx: b.bx + fx * r - fy * c, by: b.by + fy * r + fx * c }; if (isIdle(u) && !u.target && !u.path) [u.fx, u.fy] = [fx, fy]; }); x0 += (cols[bi] + 1) * GR.gap; }); } }
// E239
const EL = D.elephant, isEl = (u) => !!((stat(u) || {}).tags || []).includes('elephant'); // E2708
function trample(u, t) { if (!isEl(u) || ranged(u) || t.kind !== 'unit') return; const [fx, fy] = dir(t.bx - u.bx, t.by - u.by), r = stat(u).rng, S = []; FK.unitsNear(u, (r + FL.melee) * T, (v) => { if (v === t || v.inside || !alive(v) || !enemies(u, v) || edgeDist(u, v) > r) return; const [vx, vy] = dir(v.bx - u.bx, v.by - u.by); if (vx * fx + vy * fy >= EL.arc) S.push(v); }); for (const v of S) hit(u, v); } // E2704
function amok(u) { const r = stat(u).rng, S = []; FK.unitsNear(u, (r + FL.melee) * T, (v) => { if (!v.inside && alive(v) && v.kind === 'unit' && edgeDist(u, v) <= r && !(K.t - (v.amokT ?? -Infinity) < EL.amok)) S.push(v); }); for (const v of S) { v.amokT = K.t; FK.harm(v, damage(u, v), u); if (!alive(v)) die(v, u); } } // E2707
function nerve(u, dt) { let m = u.mor; const full = MO.full * (1 - D.exposure.nerve * FK.exposure(u.code, u.side)); // E809
  if (!u.target) { const near = FK.bldsNear(u.bx, u.by, MO.shelterR * T, (b) => b.side === u.side && up(b) && (FK.has(b, 'Shoot') || FK.has(b, 'Line') || FK.has(b, 'Gate')) && gap(u, b) < MO.shelterR); m = FK.relax(m, full, MO.tau / FK.stat(u.code, u.side, 'rest') / (near ? MO.shelter * FK.stat(u.code, u.side, 'shelter') : MO.front), dt); }
  else { const us = [u], them = []; FK.unitsNear(u, MO.crowd * T, (v) => { if (armed(v) && alive(v)) (v.side === u.side ? us : atWar(u.side, v.side) ? them : []).push(v); }); if (them.length > us.length * MO.outnumbered) m -= MO.odds * dt * grit(u); if (!isEl(u) && them.some(isEl)) m -= EL.fear * dt * grit(u); } // E2705
  u.mor = Math.min(full, Math.max(0, m)); if (u.mor > 0 || !grit(u) || stat(u).bonly || u.fb > K.t || (u.chg && u.rush)) return; // E2741
  befall(u.ord, 'broke'); Object.assign(u, { job: 'rout', routAt: K.t, target: null, focus: null, path: null, broke: true }); if (u.side === ME && !(K.t - routSaid < MO.say)) { routSaid = K.t; FK.fire('event', 'rout', u, u.bn != null ? WD.squads[u.bn] : WD.all); } }
let routSaid = -Infinity, homeT = 0, ordT = HU.beat; const sparks = [], tracers = [];
// E970
function steady(u) { Object.assign(u, { job: 'idle', routAt: null, mor: MO.after, path: null }); const f = nearest(u, FK.stat(u.code, u.side, 'sight')); if (f) fight(u, f); else if (backOff(u)) u.sent = true; else if (u.goal != null && u.side === ME) Object.assign(u, { job: 'hold', goal: u.k }); else if (u.side !== ME) Object.assign(u, { goal: null, ord: null, sent: false, was: null, co: null }); /* E2823 */ else if (u.home) march(u, FK.tileAt(u.home.bx, u.home.by)); } // E395
const rally = (S) => S.filter(broken).forEach(steady); // E2792
function rallyTo(u, b) { if (b.rally == null || !armed(u)) return; u.rb = b; const S = armyOf(u.side).filter((v) => v.rb === b && !v.ord && !v.stand && !v.target && alive(v) && !broken(v)); if (dress(S, b.rally)) for (const v of S) v.sent = onMarch(v); } // E2837
function flee(u) { if (K.t > u.routAt + FK.stat(u.code, u.side, 'rout')) return steady(u);
  if (u.path || !due(u.rp)) return; u.rp = D.repath; const f = nearest(u, MO.flee), h = home(u.side) || u, [dx, dy] = f ? dir(u.bx - f.bx, u.by - f.by) : dir(h.bx - u.bx, h.by - u.by);
  if (FK.go(u, FK.tileAt(u.bx + dx * MO.run * T, u.by + dy * MO.run * T))) u.then = 'rout'; }
function unjam(u, dt) { if (u.job !== 'march' || !u.path || u.target || u.drill || u.goal == null) { u.jam = u.jams = 0; u.best = null; return; } const d = u.path.length - u.at, J = D.jam; // E2670 E2713
  if (u.best == null || d < u.best - J.gain) { u.best = d; u.jam = 0; if (u.ord) u.ord.gained = K.t; return; } if (!u.mps || (u.jam += dt * Math.min(1, (u.mps * D.upm * J.secs) / (J.walk * T))) < J.secs) return; u.jam = 0; u.best = null; // E2759
  if (!u.jams++) march(u, u.goal); else if (u.ord && K.t - u.ord.gained < J.secs) u.jams = 1; /* E2899 */ else Object.assign(u, { path: null, goal: u.k, job: 'hold', jams: 0 }); }
const struck = (u) => !!(u.hitBy && u.hitBy.kind === 'unit' && K.t - u.hitT < D.scan && alive(u.hitBy) && enemies(u, u.hitBy)); // E2703
const unarmedBoat = (t) => t.kind === 'unit' && FK.has(t, 'Float') && !warBoat(t) && !(FK.has(t, 'Ferry') && ECON.aboard(t).some(armed)); // E3028
function takeBoat(a, t) { const was = t.side, by = a.side, at = MENU.coord(t.bx, t.by), name = FK.rankName(t.code, t.side).toLowerCase(); for (const m of FK.has(t, 'Ferry') ? ECON.aboard(t).slice() : []) die(m, a); for (const v of units()) { if (v.target === t) v.target = null; if (v.focus === t) v.focus = null; if (v.hunt === t) v.hunt = null; } // E3028
  if (!SIDES[by]) { if (was === ME) say(WW.pirateTook, { name, at }); FK.fire('event', 'prize', t); return void take(t); } Object.assign(t, { side: by, job: FK.has(t, 'Fish') ? 'wait' : 'hold', wait: 0, goal: t.k, target: null, focus: null, path: null, then: null, hb: null, lee: null, post: null, hunt: null, stand: false, landAt: null, load: 0, carry: null, hitT: null }); t.hpMax = hpMax(t); t.hp = Math.min(t.hp, t.hpMax); if (by === ME) say(WW.prize, { by: FK.rankName(a.code, a.side), name, at }); else if (was === ME) say(WW.prizeLost, { name, at }); FK.fire('event', 'prize', t); }
function boatBrain(u, look) { const s = stat(u), NV = D.navy, near = (k) => u.post == null || tl(u.post, k) <= NV.leash; let t = u.target; if (u.job === 'march' && !u.path) Object.assign(u, { job: 'hold', goal: u.k }); if (!SIDES[u.side] && u.backT && K.t > u.backT) { if (!u.away) { u.away = true; Object.assign(u, { target: null, focus: null, hunt: null, job: 'march' }); if (!FK.go(u, u.from)) take(u); } else if (!u.path) take(u); return true; } /* E3029 */ // E2915
  if (t && !(alive(t) && enemies(u, t))) t = u.focus = null; if (t && t !== u.focus && !canStrike(u, t, s) && !(u.hunt === t && !u.stand && gap(u, t) <= s.sight + NV.lose && near(t.k))) t = null; // E3026
  if (!t && look && !u.path) { const c = nearest(u, s.rng + D.near.slack, u) || foeBld(u, s.rng); if (c && canStrike(u, c, s)) t = c; else if (!u.stand) { const b = nearest(u, s.sight, u, (v) => FK.has(v, 'Float') && near(v.k) && FK.afloat(v.k, u) && (SIDES[u.side] || unarmedBoat(v))); if (b) { t = u.hunt = b; if (u.post == null) u.post = u.k; } } } // E3026
  if (u.path && u.job !== 'fight' && due(u.cd)) { const f = nearest(u, s.rng + D.near.slack, u, (v) => !(u.then === 'fight' && v === t && unarmedBoat(v))); if (f && canStrike(u, f, s)) { hit(u, f); u.cd = s.rof; } } // E3026
  if (!t && u.post != null && !u.path && u.job !== 'march') { const k = u.post; u.post = u.hunt = null; if (k !== u.k && FK.afloat(u.k, u) && FK.go(u, k)) { Object.assign(u, { job: 'march', goal: k, target: null }); return true; } } // E3026
  if (t !== u.target) { if (t) { fight(u, t, t === u.focus); u.path = null; } else u.target = null; } if (!t && u.job === 'fight') Object.assign(u, { job: 'hold', goal: u.k, path: null });
  if (u.job !== 'fight') return true; if (!u.stand && unarmedBoat(t)) { if (gap(u, t) <= NV.board) { takeBoat(u, t); Object.assign(u, { target: null, focus: null, job: 'hold', goal: u.k, path: null }); return true; } if (due(u.rp)) { u.rp = D.repath; if (FK.afloat(u.k, u) && FK.walkTo(u, (q) => q !== t.k && tl(q, t.k) < NV.board - 1, t.k, D.tries.far)) u.then = 'fight'; else Object.assign(u, { focus: null, target: null, hunt: null, job: 'hold', goal: u.k, path: null }); } return true; } if (canStrike(u, t, s)) return false; // E3028
  if (!u.path && due(u.rp)) { u.rp = D.repath; if (FK.afloat(u.k, u) && toward(u, t)) u.then = 'fight'; else { if (u.side === ME && u.hunt !== t) say(WO.noWater); Object.assign(u, { focus: null, target: null, job: 'hold', goal: u.k }); } } return true; }
function passing(u, s, look) { if (!(u.sent && onMarch(u) && u.path) || u.mute || !due(u.cd)) return; let f = u.pass; if (!(f && alive(f) && enemies(u, f) && canStrike(u, f, s))) f = look ? nearest(u, s.rng + D.near.slack, u, (v) => !tame(u, v)) : null; u.pass = f && canStrike(u, f, s) ? f : null; if (u.pass) { hit(u, u.pass); u.cd = s.rof; } } // E2961
function boatAt(u, t, k, taken) { u.focus = u.post = u.hunt = null; /* E3026 */ if (!FK.afloat(u.k, u)) { if (u.side === ME) say(WO.noWater); return false; } if (t && alive(t) && enemies(u, t)) { fight(u, t, true); u.path = null; u.rp = 0; return true; } // E2915
  let q = k ?? kOf(t); if (!FK.walkable(q, u) || (taken && taken.has(q))) q = FK.freeBy(q, u, false, taken); /* E2954 */ u.target = null; if (q == null || !FK.go(u, q)) { if (u.side === ME) say(WO.noWater); return false; } if (taken) taken.add(q); Object.assign(u, { mvT: K.t, job: 'march', goal: q, then: 'march' }); return true; }
function brain(u, dt, look) { // E396
  if (u.job === 'rout') { if (routing(u)) { flee(u); if (isEl(u)) amok(u); } else if (!u.path) u.job = 'idle'; return true; }
  nerve(u, dt); if (routing(u)) return true; drillHold(u); unjam(u, dt); if (u.amb && ambushTick(u)) return true;
  if (u.chg && u.chg < K.t) { u.chg = null; u.tire = CH.slow; } if (u.tire) u.tire = FK.relax(u.tire, D.bases.pace, CH.tired, dt); // E408
  if (u.hp < u.hpMax && !u.target && !u.unfed && FK.bldsNear(u.bx, u.by, D.shelter.r * T, (b) => b.side === u.side && FK.has(b, 'Shelter') && up(b) && gap(u, b) < D.shelter.r)) u.hp = FK.relax(u.hp, u.hpMax, u.hpMax / FK.stat(u.code, u.side, 'garrison'), dt);
  const s = stat(u), sight = FK.stat(u.code, u.side, 'sight'), atHome = isIdle(u) || (u.job === 'fight' && u.was == null), d = (v) => edgeDist(u, v), O = u.ord; let t = u.target;
  if (O && O.away != null) { if (struck(u)) O.away = K.t; else if (K.t - O.away > FR.away) O.away = null; } // E2821
  if (u.sent && O && !O.band && O.away == null && struck(u) && (onMarch(u) || u.was != null)) O.band = { G: group([u.hitBy]), f: centreOf([u.hitBy]), t0: K.t, come: false, march: true }; // E2807 E2959
  if (O && !O.band && u.focus && struck(u) && u.hitBy !== u.focus) O.band = { G: group([u.hitBy]), f: centreOf([u.hitBy]), t0: K.t, come: false, aim: true }; // E2820
  const B = O && O.band && (!O.band.march || frontOf(O).det.has(u)) ? O.band : null, past = !!(O && O.band && O.band.march && !B); /* E2959 */ if (B && B.aim && u.aimT == null && u.focus && !B.G.foes.includes(u.focus)) u.aimT = u.focus; else if (!B && u.aimT) { const a = u.aimT; u.aimT = null; if (alive(a) && enemies(u, a)) { fight(u, a, true); u.path = null; t = a; } } // E2820
  if (B) { const f = onFront(u, look); if (f) t = u.focus = f; else if (u.focus) t = u.focus = null; } // E1565
  if (u.focus && !(alive(u.focus) && enemies(u, u.focus))) { befall(u.ord, alive(u.focus) ? 'lost sight' : 'foe dead'); if (alive(u.focus) && u.was == null) u.was = u.focus.k; if (!alive(u.focus) && toDeath(u) && !(O && O.band)) u.heart = null; /* E2962 */ u.focus = null; } // E1278
  if (t && !(alive(t) && enemies(u, t) && (t === u.focus || d(t) < sight * AR.leash * temper(u).chase || (atHome && nearHome(u, t))))) t = null;
  if (look && !u.focus) { const it = intent(u), far = it === AR.intent.loose && onMarch(u) ? s.rng + AR.step : sight, cur = t && t.kind === 'unit' ? t : null;
    let c = s.bonly || (it === AR.intent.bld && foeBld(u, far)) ? foeBld(u, far) : bestFoe(u, far);
    if (cur && (!c || d(cur) <= s.rng || (canBeat(u, cur) >= canBeat(u, c) && worth(u, c, d(c)) < (1 + D.moveOn) * worth(u, cur, d(cur))))) c = cur;
    if (atHome && c && !nearHome(u, c) && c.target !== u) c = null;
    if (!c && atHome && !s.bonly) c = (u.home && nearest(u, D.yard, u.home)) || (home(u.side) && nearest(u, D.yard, home(u.side))) || null;
    if (!c && (onMarch(u) || u.job === 'hold' || u.was != null)) c = foeBld(u, sight);
    if (c && c !== u.focus && tame(u, c)) c = null; // E936
    if (c && c.kind === 'bld' && u.broke) c = null; // E1279
    if (c && c.kind === 'unit' && ranged(u) && shapeOf(u) === FM.crescent) { let m = null; FK.unitsNear(u, AR.group * T, (v) => { if (!m && v !== u && v.side === u.side && v.form === u.form && v.target && v.target !== c && v.target.kind === 'unit' && alive(v.target) && enemies(u, v.target) && d(v.target) <= s.rng) m = v.target; }); if (m) c = m; } // E2729
    t = c || (t && t.kind === 'bld' ? t : null); }
  if (t && !u.focus && ((stays(u) || (temperOf(u) === AR.temper.hold && u.side === ME && u.job !== 'march' && u.was == null)) || drillOn(u) || u.fb > K.t) && !canStrike(u, t, s)) t = null;
  if (!t && stays(u) && !u.focus) t = nearest(u, s.rng + D.near.slack, u, (v) => !tame(u, v)); // E2669 E2789 E2800
  if (u.sent && !u.focus && (onMarch(u) || u.was != null)) t = !past && struck(u) && !(O && O.away != null) ? t || u.hitBy : null; // E1092 E2701 E2821 E2959
  if (u.mute) t = u.focus = null; // E2747
  if (t && t.kind === 'unit' && !ranged(u) && ranged(t) && !u.chg && u.rush !== t && d(t) > s.rng && d(t) <= stat(t).rng) { u.rush = t; u.chg = K.t + CH.secs; } // E2702
  u.pacex = shapeOf(u).spd * (marching(u) && u.slow ? u.slow : 1) * (u.chg ? CH.spd * FK.stat(u.code, u.side, 'charge') : u.tire ?? D.bases.pace);
  if (t && u.target !== t) { if (u.job !== 'fight') u.was = isIdle(u) ? null : u.goal; fight(u, t, t === u.focus); u.path = null; }
  else if (!t && u.job === 'fight') { u.target = null; u.path = null; if (u.was != null) march(u, u.was); else { u.job = 'idle'; rest(u); } u.was = null; }
  else if (onMarch(u) && !u.path) { if (u.slot && u.k === u.goal && FK.tileAt(...u.slot) === u.goal) { u.path = [u.slot]; u.at = 0; u.slot = null; /* E2808 */ } else if (u.goal == null || nearK(u.k, u.goal, FK.walkable(u.goal) ? D.near.held : D.near.goal)) { u.job = 'hold'; u.sent = false; rest(u); } else if (due(u.rp)) { u.rp = D.repath; if (!FK.walkTo(u, atK(u.goal), u.goal)) u.job = 'hold'; /* E2684 */ } }
  else if (u.esc && alive(u.esc) && !u.path && gap(u, u.esc) > D.trade.near * D.trade.keepUp && due(u.rp)) { u.rp = D.repath; if (u.job === 'hold') u.job = 'idle'; toPost(u); } // E1046 E2928
  else if (isIdle(u) && u.side === ME && u.home && !u.path && gap(u, u.home) > D.yard) Object.assign(u, { job: 'hold', goal: u.k }); // E1020
  else if (isIdle(u) && u.home && !u.path && gap(u, u.home) > AR.near && due(u.rp)) { u.rp = D.repath; const hk = FK.tileAt(u.home.bx, u.home.by); if (FK.walkable(hk) && FK.go(u, hk)) { u.path.pop(); u.path.push([u.home.bx, u.home.by]); u.then = 'idle'; } else if (FK.walkTo(u, (q) => FK.walkable(q) && nearK(q, hk, AR.homeR), hk)) { const [bx, by] = FK.tileMid(u.path.at(-1)); u.home = { bx, by }; u.then = 'idle'; } else u.home = { bx: u.bx, by: u.by }; } // E1036
  if (B && B.come && t && t === u.target && !ranged(t) && d(t) > s.rng && !met(t, u.ord) && !(u.kT > K.t - D.kite.hold)) { u.path = null; u.rp = D.repath; } // E1566
  return false; }
// E397
const AN = (A.loose / A.round) * 2 * Math.PI, M = W.bow.blow, mpt = T / D.upm, reachs = new Map();
function fly(v, h) { const k = M.drag / M.kg, P = []; let x = 0, y = h, vx = v * Math.cos(AN), vy = v * Math.sin(AN), px, py;
  for (P.push([x, y]); y >= 0; ) { const s = Math.hypot(vx, vy); vx -= k * s * vx * FLY.dt; vy -= (D.g + k * s * vy) * FLY.dt; [px, py] = [x, y]; x += vx * FLY.dt; y += vy * FLY.dt; P.push([x, y]); }
  P.land = px + ((x - px) * py) / (py - y); P.pop(); P.push([P.land, 0]); return P; }
function speedFor(d, h) { let lo = 0, hi = D.g; while (fly(hi, h).land < d) hi *= 2; for (let i = FLY.tries; i--; ) { const v = half(lo + hi); if (fly(v, h).land < d) lo = v; else hi = v; } return half(lo + hi); }
const hillReach = (rng, h, dh) => { const key = [rng, h, Math.round(dh)].join(); if (!reachs.has(key)) reachs.set(key, fly(speedFor(rng * mpt, 0), h + Math.max(0, Math.round(dh))).land / mpt); return reachs.get(key); }; // E983
const tileOf = (a) => a.k ?? FK.tileAt(a.bx, a.by), dropTo = (a, b) => (FK.H[tileOf(a)] - (b ? FK.H[tileOf(b)] : 0)) / D.upm, reachOf = (t, u = null) => { const w = D.tower[t.code]; return hillReach(w.bow, w.h * mpt, u ? dropTo(t, u) : Math.max(0, dropTo(t))) + FK.stat(t.code, t.side, 'rng'); };
const canStrike = (u, t, s) => edgeDist(u, t) <= (ranged(u) ? hillReach(s.rng, 0, dropTo(u, t)) : s.rng) + D.near.slack; // E2789
function shot(a, t, h) { const k = FK.shotOf(a.code, a.side); /* E3024 */ if (k) FK.fire('event', 'loose', a); /* E2930 */ if (k) tracers.push({ k, lv: +(FK.stat(a.code, a.side, 'fire') >= 1), x: a.bx, y: a.by, u: dir(t.bx - a.bx, t.by - a.by), P: fly(speedFor(gap(a, t) * mpt, h), h), t0: K.t }); }
// E409
const say = (w, o = {}) => FK.fire('say', w.replace(/\{(\w+)\}/g, (_, x) => o[x] ?? '')), mid = (k) => { const [bx, by] = FK.tileMid(k); return { bx, by }; }, kOf = (p) => FK.tileAt(p.bx, p.by), far = FK.dist;
const centreOf = (S) => ({ bx: sum(S, (u) => u.bx) / S.length, by: sum(S, (u) => u.by) / S.length }), tl = (a, b) => Math.hypot((a % N) - (b % N), Math.floor(a / N) - Math.floor(b / N));
function routeK(a, b, who, p0) { if (p0) [a] = p0; const p = a !== b && (p0 || FK.findPath(a, (q) => q === b, b, undefined, who)), prev = [a, ...(p || [])]; return p ? Math.min(HU.route, Math.max(HU.least, sum(p, (q) => tl(q, prev.shift())) / tl(a, b))) : HU.least; } // E410
const etaOf = (S, k, rk) => Math.max(...S.map((u) => (far(u, mid(k)) / D.upm) * rk / FK.pace(u)));
const befall = (O, why) => { if (!O) return; (O.ev ||= {})[why] = -~O.ev[why]; if (D.log.say.includes(why) && !(O.said ||= {})[why]) { O.said[why] = true; FK.fire('befell', O, why); } }; // E1296
function mark(S, k, label, L, word = WO.marching) { const [u0] = S, O = { k, label, t: K.t, rk: routeK(kOf(centreOf(S)), k, u0, L), arrived: false, n0: S.length, L: L && L.length > 1 ? L.slice() : null, at: 0 }; ORD.add(O); for (const u of S) { if (u.ord && u.ord !== O) befall(u.ord, 'new order'); Object.assign(u, { ord: O, rb: null, mvT: K.t, jam: 0, jams: 0, best: null }); } if (u0.side === ME) say(word, { n: S.length, at: label }); return O; } // E411 E2760
const status = (u) => (routing(u) ? 'rout' : u.target && alive(u.target) ? 'fight' : u.job === 'rout' ? 'rally' : u.job === 'march' ? (K.t - u.mvT > HU.still ? 'hold' : 'march') : isIdle(u) && u.home && gap(u, u.home) > HU.home ? 'rally' : 'hold'); // E412
const sendable = () => armyOf(ME), idleSoldier = (u) => !(u.sent && u.bn == null) && ['hold', 'rally'].includes(status(u)), free = () => sendable().filter(idleSoldier);
function freeWhy() { const S = sendable(), c = (k) => S.filter((u) => status(u) === k).length; if (!S.length) return WO.none; return WO.busy.replace('{list}', Object.keys(WO.states).filter(c).map((k) => WO.states[k].replace('{n}', c(k))).join(fromBook('words').list.and) || WO.guarding); }
function walkTo(v, p) { Object.assign(v, { job: 'walk', then: 'idle', target: null }); if (!FK.toSpot(v, p)) v.job = 'idle'; }
// E1560
const inTown = (v) => (!!home(v.side) && gap(v, home(v.side)) < D.yard) || !!FK.bldsNear(v.bx, v.by, D.yard * T, (b) => b.side === v.side && !!D.tower[b.code] && up(b) && edgeDist(v, b) <= reachOf(b, v)), met = (v, O) => !!v.target && v.target.ord === O && !v.path; // E1568
const FR = D.front, [STAND, ENGAGE, CHASE] = FR.how, men = (S) => S.filter((v) => v.kind === 'unit' && armed(v)), typeOf = (v) => (v.kind === 'bld' ? FR.types[1] : armed(v) ? clsOf(v.code) : FR.types[0]), stays = (u) => u.stand || (!!u.ord && !!u.ord.band && (u.ord.band.wait || u.ord.band.G.how === STAND)); // E1561 E2800
const tie = (U) => { const far = U.map(() => Infinity), left = new Set(U.keys()); let i = 0, most = 0; for (left.delete(i); left.size; left.delete(i)) { let b = null; for (const j of left) { far[j] = Math.min(far[j], gap(U[i], U[j])); if (b == null || far[j] < far[b]) b = j; } most = Math.max(most, far[b]); i = b; } return most; }; // E2801
function tend(G) { if (K.t - G.seen < D.scan) return G; G.seen = K.t; const M = new Set(G.foes.filter((v) => alive(v) && (G.how === CHASE || !broken(v)))), U = men([...M]); for (const v of U) FK.unitsNear(v, FR.join * T, (w) => { if (!M.has(w) && SIDES[w.side] && armed(w) && alive(w) && foeOf(ME, w) && gap(v, w) < FR.join) { M.add(w); U.push(w); } });
  if (G.how !== CHASE) { const left = new Set(U); let most = []; while (left.size) { const [v0] = left, part = [v0]; left.delete(v0); for (const v of part) for (const w of left) if (gap(v, w) < G.link) { left.delete(w); part.push(w); } if (part.length > most.length) most = part; } for (const v of U) if (!most.includes(v)) M.delete(v); } G.foes = [...M]; return G; } // E2800
const group = (foes) => { const S = foes.filter(alive), U = men(S); return tend({ foes: S, no: new Set(U.length ? FR.types : []), how: ENGAGE, town: S.some((v) => v.kind === 'unit' && inTown(v)), link: tie(U) + FR.leave, seen: -Infinity }); }, aimed = (G) => G.foes.filter((v) => alive(v) && !G.no.has(typeOf(v)) && foeOf(ME, v)), nearer = (c) => (a, v) => (!a || gap(c, v) < gap(c, a) ? v : a); // E2800
const threat = (v, us, O) => v.kind === 'unit' && ((!!v.target && v.target.ord === O) || us.some((w) => edgeDist(v, w) <= stat(v).rng + D.near.slack)); // E2960
function frontOf(O) { const B = O.band; if (B.at === K.t) return B; const G = tend(B.G), us = units().filter((v) => v.ord === O && alive(v)), out = (v) => G.town || G.how === CHASE || v.kind !== 'unit' || !inTown(v), F = aimed(G).filter(out).filter((v) => !B.march || threat(v, us, O)), on = new Map(); // E2960
  for (const v of us) if (!ranged(v) && v.target) on.set(v.target, -~on.get(v.target));
  Object.assign(B, { at: K.t, live: F, c: null, on, wait: !F.length }); if (B.march) { const fc = F.length ? centreOf(F) : null, D0 = new Set([...(B.det || [])].filter((v) => us.includes(v))), n = Math.max(1, Math.floor(F.length * FR.det)); if (fc) for (const v of us.slice().sort((a, b) => gap(a, fc) - gap(b, fc))) { if (D0.size >= n) break; D0.add(v); } B.det = D0; } // E2959
  if (!F.length || !us.length) { if (us.length && !G.foes.some((v) => alive(v) && foeOf(ME, v) && out(v))) { O.band = null; befall(O, 'foe dead'); for (const v of us) if (toDeath(v)) v.heart = null; /* E2962 */ } else if (us.length && B.march) { O.band = null; for (const v of B.det) v.focus = null; } /* E2960 */ return B; } // E1562 E2800
  const c = centreOf(us), f = centreOf(F), [dx, dy] = dir(c.bx - f.bx, c.by - f.by), dt = K.t - B.t0, near = Math.min(...F.map((v) => gap(c, v))); if (dt >= FR.span) Object.assign(B, { come: ((f.bx - B.f.bx) * dx + (f.by - B.f.by) * dy) / T / dt > FR.come, f, t0: K.t }); return Object.assign(B, { c, near, front: F.filter((v) => gap(c, v) <= near + FR.deep) }); } // E1563
function onFront(u, look) { const B = frontOf(u.ord), h = u.hitBy, s = stat(u), hand = !ranged(u), still = !B.march && stays(u), ok = (v) => enemies(u, v) && (!still || canStrike(u, v, s)), F = (B.c ? B.front : []).filter(ok); // E1564 E2800 E2972
  if (h && h.kind === 'unit' && K.t - u.hitT < D.scan && alive(h) && enemies(u, h) && edgeDist(u, h) <= Math.max(s.rng, FL.melee)) return h; if (F.includes(u.focus) && (!look || canStrike(u, u.focus, s))) return u.focus;
  const on = (v) => (B.on.get(v) || 0) - (hand && v === u.target), room = (v) => !hand || v.kind !== 'unit' || on(v) < FR.gang, f = F.filter(room).reduce(nearer(u), null) || F.reduce(nearer(u), null);
  if (hand && f !== u.target) { if (u.target) B.on.set(u.target, on(u.target)); if (f) B.on.set(f, -~B.on.get(f)); } return f; }
function order(S, t, k, face) { S.forEach(unpost); /* E2928 */ const G = t && t.foes ? tend(t) : null, A = G && aimed(G); if (G) { const U = S.filter((u) => armed(u) || warBoat(u)); /* E2955 */ t = U.length ? A.reduce(nearer(centreOf(U)), null) : null; if (!t) return null; } const still = !!G && G.how === STAND, theirs = t && t.side !== ME, fled = theirs ? S.filter((u) => armed(u) && broken(u)) : [], sol = S.filter((u) => armed(u) && !fled.includes(u)), vil = S.filter((u) => FK.has(u, 'Gather')); // E413 E2792
  for (const u of S) { u.go = true; u.wall = false; u.broke = false; u.holdNext = false; if (!(t && t.side !== ME) && toDeath(u)) u.heart = null; /* E2962 */ } // E946 E2795
  if (theirs && SIDES[t.side] && !atWar(ME, t.side)) { say(WO.foeFirst); return null; } if (fled.length) say(WO.broken, { n: fled.length });
  if (theirs) for (const u of sol) u.mute = false; // E2747 E2952
  for (const v of vil) v.focus = v.told = null; // E1027
  if (theirs && t.kind === 'unit') { if (FK.has(t, 'Prey')) for (const v of vil) ECON.hunt(ME, t, v); }
  else if (t && t.kind === 'bld') { for (const v of vil) if (!up(t) || t.hp < t.hpMax - D.repair.within) ECON.buildAt(v, t); else if (ECON.startWork(v, t)) { if (v.att === 'focus') v.focus = v.target; } else walkTo(v, t); } // E1053
  else if (t) for (const v of vil) { ECON.gatherAt(v, t); v.told = t; if (v.att === 'focus') v.focus = t; } // E1053
  else for (const v of vil) { walkTo(v, mid(k)); v.park = k; } // E1301
  if (t && vil.some((v) => v.told === t && !v.target)) say(fromBook('words').controller.why.noWay); // E1293
  for (const u of S.filter((v) => !armed(v) && troop(v))) { const at = theirs && t.kind === 'unit' && FK.has(u, 'Convert'), sab = theirs && t.kind === 'bld' && FK.has(u, 'Spy'); if (at || sab) Object.assign(u, { job: at ? 'convert' : 'sab', cv: t, tid: t, path: null }); else walkTo(u, t || mid(k)); } // E475
  for (const u of S.filter((v) => FK.has(v, 'Unpack'))) ECON.sendWagon(u, k ?? kOf(t)); const kb = FK.inSea(k); /* E2973 */ for (const u of S.filter((v) => FK.has(v, 'Fish'))) ECON.boatTo(u, t, kb); /* E2909 */ const berths = new Set(); for (const u of S.filter(warBoat)) boatAt(u, A ? A.reduce(nearer(u), null) : t, kb, berths); /* E2915 E2954 E2955 */ for (const u of S.filter((v) => FK.has(v, 'Ferry'))) ECON.ferryTo(u, t, kb, berths); // E2917 E2954
  if (!sol.length) return null; if (!t) k = landK(k); const goal = t ? kOf(t) : k, away = !t && sol.some((u) => struck(u) || (u.target && u.target.kind === 'unit' && alive(u.target) && canStrike(u, u.target, stat(u)))); let L = null; // E2821
  if (still) for (const u of sol) Object.assign(u, { path: null, goal: u.k, job: 'hold', target: null, focus: null, aimT: null, was: null, sent: false }); else if (theirs) { L = convoy(sol, ...ringOf(sol.reduce((a, b) => (stat(a).rng <= stat(b).rng ? a : b)), t)); sol.forEach((u, n) => { fight(u, t, true); u.sent = false; u.was = u.aimT = null; /* E2819 */ const p = L && join(u, L); if (p) onWay(u, p, 'fight'); else u.rp = turnOf(n); }); }
  else { const near = armyOf(sol[0].side).filter((v) => !sol.includes(v) && !v.stand && !v.target && v.goal != null && (v.job === 'hold' || onMarch(v))), at = (v) => nearK(v.goal, goal, GR.gap), joins = new Set(near.filter(at).map((v) => v.ord)); sol.push(...near.filter((v) => v.ord != null && joins.has(v.ord))); const c = centreOf(sol), [gx, gy] = FK.tileMid(goal), f = face || (Math.hypot(gx - c.bx, gy - c.by) ? dir(gx - c.bx, gy - c.by) : null); L = dress(sol, goal, null, null, f); if (!L) { say(fromBook('words').controller.why.noWay); return null; } for (const u of sol) { u.sent = !t; u.fwdK = goal; u.stepAt = null; } if (!face && f) for (const u of sol) u.fwd = [f[0], f[1]]; } // E2766 E2808
  const O = mark(sol, goal, G ? WO.front.replace('{n}', A.length) : t ? FK.rankName(t.code || FK.KIND[t.kind].code, t.side) : MENU.coord(...FK.tileMid(k)), L, still ? WO.standing : WO.marching); if (still) O.arrived = K.t; O.foe = !!theirs; O.band = G ? { G, f: centreOf(A), t0: K.t, come: false } : null; O.away = away ? K.t : null; return O; } // E1567 E2800 E2821
function defend(S) { const DF = D.defend, val = (t) => (FK.has(t, 'Seat') ? DF.seat : t.kind === 'bld' ? DF.bld : armed(t) ? DF.soldier : DF.folk), F = attacked(); if (!F.length) return null; // E1002
  const G = S.filter((u) => !['fight', 'rout'].includes(status(u))); if (!G.length) return 0; const c = centreOf(G), [f] = F.sort((a, b) => val(b.target) - val(a.target) || far(a, c) - far(b, c)), at = f.target; order(G, group([f])); return { n: G.length, at: FK.rankName(at.code || FK.KIND[at.kind].code, ME) }; }
const attacked = () => units().filter((v) => hostile(v) && v.target && v.target.side === ME && alive(v.target)); // E1101
const fronts = () => { const h = FK.seatOf(ME), G = new Map(); for (const u of units()) if (u.side === ME && troop(u) && alive(u) && !u.inside && (u.ord != null || !h || far(u, h) > D.zone[0])) G.set(u.ord ?? h, [...(G.get(u.ord ?? h) || []), u]); return [...G.values()].map(centreOf); }; // E1102
// E414
const mUnits = (m) => units().filter((u) => u.side === ME && u.ord === m.ord && alive(u)), out = (slot) => MS[slot] && !MS[slot].end;
const hostile = (v) => v.side !== ME && alive(v) && isFoe(ME, v) && (armed(v) || beast(v));
const foesNear = (c, r = HU.near) => { const F = []; FK.unitsNear(c, r * T, (v) => { if (hostile(v) && FK.inSight(v) && gap(c, v) < r) F.push(v); }); return F; };
const foesBy = (u, r = HU.near) => { const F = []; FK.unitsNear(u, r * T, (v) => { if (v.side !== u.side && alive(v) && (armed(v) || beast(v)) && enemies(u, v) && gap(u, v) < r) F.push(v); }); return F; }; // E2824
const chance = (S, F) => { const r = (power(S) / Math.max(HU.least, power(F))) * mixOf(S, F); return (r * r) / (HU.least + r * r); };
function ordersTick() { const by = new Map(); for (const u of units()) if (u.side === ME && u.ord && alive(u)) (by.get(u.ord) || by.set(u.ord, []).get(u.ord)).push(u); // E415
  for (const O of ORD) { const S = by.get(O); if (!S) { ORD.delete(O); FK.fire('ended', O); continue; } const st = S.map(status), walk = S.filter((u, n) => st[n] === 'march');
    Object.assign(O, centreOf(S), { n: S.length, fight: st.includes('fight'), eta: O.arrived || !walk.length ? null : Math.ceil(etaOf(walk, O.k, O.rk)) });
    if (!O.arrived && !walk.length && !O.fight && !st.includes('rout') && K.t - O.t > HU.settle) { O.arrived = K.t; say(WO.arrived, { n: S.length, at: O.label }); } }
  for (const m of Object.values(MS)) { if (m.end) continue; const S = mUnits(m); if (!S.length) { Object.assign(m, { end: K.t, st: 'lost' }); say(WO.lost, { m: m.name }); continue; }
    const F = foesNear(centreOf(S)), st = S.map(status), walk = st.includes('march'); m.st = st.includes('fight') || (!walk && F.length) ? 'act' : walk ? 'go' : 'done';
    if (m.st === 'done') { m.end = K.t; continue; } if (m.st !== 'act') continue; m.odds += (chance(S, F) - m.odds) * HU.smooth;
    if (m.odds < HU.lose && !m.flash) { m.flash = true; say(WO.losing, { m: m.name }); } else if (m.flash && m.odds > HU.clear) m.flash = false; } }
function send(i, aim) { const S = free().filter((u) => i == null || u.bn === i), slot = i ?? WD.all, name = i == null ? WD.all : WD.squads[i]; // E416
  if (!S.length) return say(i == null ? freeWhy() : WO.nobody, { m: name }); if (out(slot)) callHome(slot, true);
  tired(S); const O = order(S, aim.t, aim.k); if (O) MS[slot] = { name, sq: i, ord: O, n0: S.length, t: K.t, due: K.t + etaOf(S, O.k, O.rk), st: 'go', odds: HU.clear }; }
const go = (aim) => { const ready = knows(ME, 'command') ? WD.squads.map((_, i) => i).filter((i) => !out(i) && free().some((u) => u.bn === i)) : []; if (ready.length) ready.forEach((i) => send(i, aim)); else send(null, aim); };
function callHome(slot, quiet) { const m = MS[slot]; if (!m) return; homeAll(mUnits(m)); delete MS[slot]; if (!quiet) say(WO.home, { m: m.name }); }
const everyHome = () => { for (const k in MS) callHome(k, true); homeAll(sendable()); say(WO.allHome); };
function reinforcePlan(m) { const S = mUnits(m); if (!S.length) return null; const c = centreOf(S), F = foesNear(c); if (!F.length) return null; // E417
  const res = free().filter((u) => !S.includes(u)), rk = res.length ? routeK(kOf(centreOf(res)), kOf(c), res.at(-1)) : HU.least, live = sum(S, (u) => u.hp) / Math.max(HU.least, sum(F, (v) => dmgOf(v) / stat(v).rof)), mu = mixOf(S, F), foe = Math.max(HU.least, power(F));
  const cand = res.map((u) => ({ u, t: ((far(u, c) / D.upm) * rk) / FK.pace(u) })).sort((p, q) => p.t - q.t), list = [], waves = []; let pow = power(S);
  for (const r of cand) { if (r.t > live || (pow / foe) * mu >= HU.even) break; list.push(r); pow += power1(r.u); }
  for (const r of list) { const w = waves.at(-1); if (w && (r.t - w.t < HU.gap || waves.length === HU.waves)) w.list.push(r); else waves.push({ t: r.t, list: [r] }); }
  return { c, go: list.map((r) => r.u), waves }; }
function reinforce(S, m) { const U = mUnits(m); if (!U.length) return; const O = order(S, null, kOf(centreOf(U))); if (!O) return; ORD.delete(O); for (const u of S) u.ord = m.ord; }
// E418
const aimK = (aim) => (aim.t ? kOf(aim.t) : aim.k);
function step(S, sign) { const G = S.filter((u) => armed(u) && alive(u) && u.fwd); if (!G.length) return null; const [fx, fy] = G[0].fwd, at = G.map((u) => (u.goal != null ? FK.tileMid(u.goal) : [u.bx, u.by])), c = G.every((u) => u.fwdK != null && u.fwdK === G[0].fwdK) ? G[0].stepAt || FK.tileMid(G[0].fwdK) : [sum(at, ([x]) => x) / at.length, sum(at, ([, y]) => y) / at.length], on = (v) => Math.min(FK.B1, Math.max(FK.B0, v)), d = sign * D.advance.tiles * T; // E2767
  const p = [on(c[0] + fx * d), on(c[1] + fy * d)], O = order(G, null, FK.tileAt(...p), [fx, fy]); if (!O) return 0; for (const u of G) Object.assign(u, { stand: true, stepAt: p }); return G.length; }
function fallBack(S) { const G = S.filter((u) => armed(u) && alive(u)); if (!G.length) return null; const [g] = G, c = centreOf(G), f = nearest(g, FB.look, c); if (!f) return null; const F = []; FK.unitsNear(f, AR.group * T, (v) => { if (enemies(g, v) && alive(v)) F.push(v); }); // E1430
  const out = Math.max(...F.map((v) => stat(v).rng)) + FB.ranks * GR.gap, [dx, dy] = dir(c.bx - f.bx, c.by - f.by), on = (v) => Math.min(FK.B1, Math.max(FK.B0, v)); if (!dress(G, FK.tileAt(on(f.bx + dx * out * T), on(f.by + dy * out * T)))) return 0; // E1431
  const W = { foes: F }; for (const u of G) Object.assign(u, { fall: W, fb: Infinity, focus: null, ord: null, sent: false, stand: false }); return G.length; } // E1432
function fallTick() { const by = new Map(); for (const u of units()) if (u.fall && alive(u)) (by.get(u.fall) || by.set(u.fall, []).get(u.fall)).push(u); // E1433
  for (const [W, G] of by) if (!G.some((u) => status(u) === 'march')) { const L = W.foes.filter(alive); for (const u of G) { Object.assign(u, { fall: null, fb: null }); if (L.length) fight(u, L.reduce((a, b) => (gap(u, a) <= gap(u, b) ? a : b)), true); } } } // E1434
const DIRECTS = { // E419
  wall: (S, aim, said) => { const c = centreOf(S), F = foesNear(c), to = F.length ? centreOf(F) : aim ? mid(aimK(aim)) : null, [s0] = S, f = to ? dir(to.bx - c.bx, to.by - c.by) : [s0.fx ?? GR.face[0], s0.fy ?? GR.face[1]], k = kOf(c), cols = narrowAt(k, f); for (const u of S) Object.assign(u, { wall: true, focus: null, target: null, ord: null, stand: false }); dress(S, k, cols ? 'choke' : DI.wall.lay, { t0: K.t, f, cols }); return cols ? WO.narrow.replace('{n}', cols) : said; },
};
function stand(P, aim) { const S = P.filter((u) => armed(u) && WO.stand[clsOf(u.code)]), [u0] = S, [, , snd, said] = WO.direct.Foot; if (!S.length) return say(WO.why.none); // E1276
  if (S.every((u) => u.wall)) { for (const u of S) Object.assign(u, { wall: false, drill: null }); return say(WO.atEase.replace('{n}', S.length)); } say(DIRECTS.wall(S, aim, said)); FK.fire('event', snd, u0); }
function narrowAt(k, [fx, fy]) { const [cx, cy] = FK.tileMid(k), most = CK.max * GR.gap; let w = 0; for (const s of [1, -1]) for (let d = 1; d <= most; d++) { if (!FK.walkable(FK.tileAt(cx - fy * d * T * s, cy + fx * d * T * s))) break; w++; } // E421
  return w < most + most ? Math.min(CK.max, Math.max(CK.min, Math.round(w / GR.gap))) : null; }
function coverNear(k) { const ci = k % N, cj = Math.floor(k / N), R = Math.ceil(AM.find), C0 = AM.cover, inN = (v) => v >= C0 && v < N - C0; let best = null, bd = Infinity; // E422
  for (let j = cj - R; j <= cj + R; j++) for (let i = ci - R; i <= ci + R; i++) { const q = j * N + i, d = Math.hypot(i - ci, j - cj); if (!inN(i) || !inN(j) || !FK.walkable(q) || d >= bd || d > AM.find) continue;
    let near = false; for (let y = -C0; y <= C0 && !near; y++) for (let x = -C0; x <= C0 && !near; x++) if ((x || y) && FK.cover(q + y * N + x)) near = true; if (near) [best, bd] = [q, d]; }
  return best; }
function ambushAt(k, S) { const [none, bare, gone] = WO.ambush; if (!S.length) return say(none); const q = coverNear(k); if (q == null) return say(bare); const A = { k: q };
  for (const u of S) Object.assign(u, { target: null, focus: null, ord: null, hid: false }); dress(S, q, 'square'); for (const u of S) Object.assign(u, { amb: A, ambK: u.goal }); say(gone, { n: S.length, at: MENU.coord(...FK.tileMid(q)) }); }
function ambushTick(u) { if (u.goal !== u.ambK || (u.job !== 'march' && u.job !== 'hold')) { u.amb = null; u.hid = false; return false; } // E423
  if (!u.hid) { if (u.job === 'hold' || gap(u, mid(u.ambK)) < AM.there) u.hid = true; return false; }
  const f = nearest(u, AM.spring * FK.stat(u.code, u.side, 'spring')); if (!f && !(K.t - u.hurtT < AM.blow)) return true; const A = u.amb;
  for (const v of units()) if (v.amb === A) { Object.assign(v, { amb: null, hid: false, chg: K.t + CH.secs }); if (f) fight(v, f); }
  const [, , , sprung] = WO.ambush; if (u.side === ME) { say(sprung); FK.fire('event', 'march', u); } return false; }
function drawOrders(ctx, s, at, oval) { const O0 = ST.orders, [lw, rw, aw] = O0.line, [la, ra, aa, ta] = O0.alpha, L0 = ST.leaves, me = SIDES[ME].col; ctx.save(); ctx.strokeStyle = ctx.fillStyle = me; ctx.textAlign = 'center'; // E424
  for (const O of ORD) { if (!O.n) continue; const [x, y] = at(...FK.tileMid(O.k)), r = O0.ring * s; if (!O.arrived && O.bx != null) { ctx.globalAlpha = la; ctx.lineWidth = lw; ctx.setLineDash(O0.dash); ctx.lineDashOffset = -performance.now() / O0.flow; ctx.beginPath(); ctx.moveTo(...at(O.bx, O.by)); const P = O.L, d = (k) => Math.hypot(...FK.tileMid(k).map((v, n) => v - [O.bx, O.by][n])); if (P) { while (O.at < P.length - 1 && d(P[O.at + 1]) <= d(P[O.at])) O.at++; for (let i = O.at; i < P.length; i += O0.step) ctx.lineTo(...at(...FK.tileMid(P[i]))); } ctx.lineTo(x, y); ctx.stroke(); } if (O.foe) continue; // E1291 E2697
    ctx.globalAlpha = O.arrived ? aa : ra; ctx.lineWidth = O.arrived ? aw : rw; ctx.setLineDash(O.arrived ? O0.done : O0.dash); oval(x, y, r, O0.tilt); ctx.stroke(); if (O.eta) { ctx.globalAlpha = ta; ctx.fillText(O.eta + 's', x, y - r * O0.tilt - O0.up); } }
  ctx.setLineDash([]); ctx.globalAlpha = D.bases.pace;
  const [sp, ph, dp] = L0.sway, [rx, ry] = L0.r, [t0, t1] = L0.turn; for (const u of units()) if (u.hid && u.side === ME) { const [x, y] = FK.toScreen(u.vx, u.vy); L0.at.forEach((m, i) => { const a = K.t * sp + i * ph + u.bx; ctx.fillStyle = L0.cols[i % L0.cols.length]; ctx.beginPath(); ctx.ellipse(x + m * L0.spread * s + Math.sin(a) * s, y - L0.up * s + L0.lift[i] * L0.rise * s + Math.cos(a) * dp * s, rx * s, ry * s, t0 + i * t1, ...ST.marks.arc); ctx.fill(); }); }
  ctx.restore(); }
FK.on('spawn', (u) => { u.hp = u.hpMax = hpMax(u); u.cd = FK.rng(); u.mor = MO.full; if (u.side === ME && armed(u)) rebattalion(); });
FK.on('start', () => { waves.fill(null); homeT = null; routSaid = -Infinity; ORD.clear(); for (const k in MS) delete MS[k]; ordT = HU.beat; rel.clear(); reachs.clear(); fresh(); sparks.length = tracers.length = 0; for (const u of units()) if (u.hp == null) Object.assign(u, { hp: hpMax(u), hpMax: hpMax(u), mor: MO.full }); for (const t of things()) if (t.kind === 'bld') fill(t); });
const fill = (t) => { t.hpMax = hpMax(t); t.hp = t.done >= 1 ? t.hpMax : 1; };
// E2834
const MB = D.mob, civ = (u) => !!SIDES[u.side] && FK.has(u, 'Gather') && !u.inside && alive(u), ringFor = (a) => (isEl(a) ? MB.ring.elephant : rider(a) ? MB.ring.horse : MB.ring.man);
const hitBack = (v, a) => { if (v.stay == null && v.job === 'gather' && v.target) v.stay = v.target; Object.assign(v, { den: null, path: null, fought: true }); fight(v, a); };
function mob() { for (const a of units()) { const v = a.target; if (!v || v.kind !== 'unit' || a.job !== 'fight' || !armed(a) || !alive(a) || !civ(v) || !atWar(a.side, v.side)) continue;
    if (v.job !== 'fight' && !ranged(a) && canStrike(a, v, stat(a))) hitBack(v, a); if (gap(a, v) > MO.crowd || K.t - (v.mobT ?? -Infinity) < D.scan) continue; v.mobT = K.t; const A = [], G = []; let far = false;
    FK.unitsNear(v, MO.crowd * T, (w) => { if (!alive(w) || gap(v, w) > MO.crowd) return; if (armed(w) && atWar(w.side, v.side)) { A.push(w); far = far || ranged(w) || !ringFor(w); } else if (w !== v && w.side === v.side && civ(w) && !w.emg && gap(v, w) <= MB.r) G.push(w); }); if (!v.emg) G.push(v);
    G.sort((x, y) => gap(x, v) - gap(y, v)); const n = Math.min(G.length, sum(A, ringFor)); if (far || !A.length || n * sum(G.slice(0, n), power1) < MB.odds * A.length * sum(A, power1)) continue;
    const on = new Map(A.map((x) => [x, G.filter((g) => g.job === 'fight' && g.target === x).length]));
    for (const g of G) { if (g.job === 'fight' && on.has(g.target)) continue; const x = A.filter((y) => on.get(y) < ringFor(y)).reduce(nearer(g), null); if (!x) break; on.set(x, on.get(x) + 1); hitBack(g, x); } } }
FK.on('tick', (dt) => {
  if (ECON.result()) return; FK.safe(heal, dt); homeT -= dt; if (due(homeT)) { homeT = D.scan; FK.safe(formHome); } // E2757
  for (const t of FK.blds()) try { if (t.hpMax == null) fill(t);
    const tw = D.tower[t.code]; if (!tw || !up(t)) continue; t.cd = (t.cd || 0) - dt; if (!due(t.cd)) continue; const reach = reachOf(t); let best = null; FK.unitsNear(t, (reach + t.n) * T, (u) => { if (SIDES[u.side] && isFoe(t.side, u, t) && FK.inSight(u, t.side, t) && !u.veil && !FK.has(u, 'Envoy') && (!tw.only || FK.has(u, tw.only)) && edgeDist(u, t) <= reachOf(t, u) && (!best || edgeDist(u, t) < edgeDist(best, t))) best = u; }); // E1026
    if (best) { FK.fire('event', 'shot', t); shot(t, best, tw.h * mpt); hit(t, best, FK.stat(t.code, t.side, 'atk') + ECON.within(t)); t.cd = FK.stat(t.code, t.side, 'rof'); } } catch (e) { FK.fault(e); }
  for (const v of units()) if (v.back != null && !v.path && !FK.onIce(v) && alive(v)) try { const k = v.back; v.back = null; march(v, k); } catch (e) { FK.fault(e); }
  const prey = new Map(); for (const b of units()) if (!SIDES[b.side] && b.job === 'fight' && b.target && !prey.has(b.target)) prey.set(b.target, b); // E1010
  FK.safe(mob);
  for (const u of units().slice()) try { if (!alive(u) || u.inside || u.den) continue; const s = stat(u); u.cd -= dt; u.rp -= dt; u.sc -= dt; const look = due(u.sc); if (look) { u.sc = D.scan; u.fam = FK.fam(u.side, u.k); } if (u.mps) u.mvT = K.t;
    if (!SIDES[u.side] && !warBoat(u)) { if (wild(u, look)) continue; } // E3029
    else if (FK.has(u, 'Scout') && scout(u, look)) continue;
    else if (support(u, dt, look)) continue;
    else if (warBoat(u)) { if (boatBrain(u, look)) continue; }
    else if (!armed(u)) { if (u.job !== 'fight') { const w = prey.get(u); if (w && alive(w)) fight(u, w); else continue; } else if (u.fought && u.target && SIDES[u.target.side] && (routing(u.target) || gap(u, u.target) > MO.crowd)) u.target = null; } // E2834
    else if (brain(u, dt, look)) continue;
    if (u.job !== 'fight') { if (armed(u)) passing(u, s, look); continue; } const t = u.target; if (u.path && armed(u)) u.then = 'fight'; if (!t || !alive(t)) { u.target = null; u.path = null; if (u.was != null && armed(u)) march(u, u.was); else u.job = 'idle'; continue; }
    if (canStrike(u, t, s)) { if (u.kT > K.t - D.kite.hold && u.path) continue; u.path = null; [u.fx, u.fy] = dir(t.bx - u.bx, t.by - u.by); u.face = Math.sign(u.fx) || u.face; // E398
      const f = look && !due(u.cd) && kiteOf(u) && nearest(u, D.kite.near, u, (v) => !ranged(v)); if (f) { const [dx, dy] = dir(u.bx - f.bx, u.by - f.by), x = u.bx + dx * D.kite.back * T, y = u.by + dy * D.kite.back * T, n = Math.ceil(D.kite.back); if (Array.from({ length: n }, (_, s) => FK.tileAt(u.bx + ((x - u.bx) * (s + 1)) / n, u.by + ((y - u.by) * (s + 1)) / n)).every((k) => FK.walkable(k, u))) { Object.assign(u, { path: [[x, y]], at: 0, then: 'fight', kT: K.t }); continue; } } // E1541
      if (due(u.cd)) { hit(u, t); trample(u, t); u.cd = s.rof; } } else if (!u.path && due(u.rp)) { u.rp = D.repath; if (!toward(u, t)) breach(u, t); else if (armed(u)) u.then = 'fight'; } } catch (e) { FK.fault(e); } // E1487
  ordT -= dt; if (due(ordT)) { ordT = HU.beat; FK.safe(ordersTick); FK.safe(fallTick); } if (FK.every(D.beats.natives)) { FK.safe(raids); FK.safe(pirates); /* E3029 */ } if (FK.every(D.beats.slow)) for (const o of D.players) if (o !== ME) FK.safe(loot, o); // E1435
  waves.forEach((w, side) => { if (!w) return; w.t += dt; if (armyFree(side, 'rout').length < D.breakAt * w.n0) FK.safe(recall, side); });
});
// E240
FK.on('draw', (ctx, s) => { if (!FK.show.U) return; const [cw, ch] = FK.size(), MK = ST.marks, [a0, a1] = MK.arc, B = MK.bar, at = (x, y, up = 0) => FK.toScreen(...FK.toView(x, y, Math.max(0, FK.H[FK.tileAt(x, y)]) + up));
  const seen = (x, y, m) => x > -m && x < cw + m && y > -m && y < ch + m, bar = FK.bar; // E1043
  const oval = (x, y, r, k, from = a0, to = a1) => { ctx.beginPath(); ctx.ellipse(x, y, r, r * k, a0, from, to); };
  for (const u of units()) if (FK.has(u, 'Health') && u.hp < u.hpMax && FK.inSight(u)) { const [x, y] = FK.toScreen(u.vx, u.vy), [w, up, m] = B.unit; if (seen(x, y, m)) bar(x, y - up * s, w * s, u.hp / u.hpMax, SIDES[u.side] ? SIDES[u.side].col : C.white); }
  const ring = (t, f, col) => { const [x, y] = FK.toScreen(t.vx, t.vy), [, , m] = B.unit, S1 = ST.standard, r = FK.footR(t, ST.reticle.out); if (!FK.inSight(t) || !seen(x, y, m)) return; ctx.save(); ctx.lineWidth = S1.line * s; ctx.strokeStyle = C.shade; ctx.globalAlpha = S1.alpha; oval(x, y, r, D.draw.half); ctx.stroke(); ctx.globalAlpha = 1; ctx.strokeStyle = col; oval(x, y, r, D.draw.half, S1.top, S1.top + Math.min(1, Math.max(0, f)) * a1); ctx.stroke(); ctx.restore(); }; // E2839
  for (const u of units()) { if (!alive(u) || u.inside || !SIDES[u.side]) continue; if (FK.has(u, 'Convert')) { if (u.cvCd > K.t) ring(u, 1 - (u.cvCd - K.t) / CV.cd, C.white); else if (u.job === 'convert' && u.cvT > 0 && u.cv && alive(u.cv)) ring(u.cv, u.cvT / (CV.secs * FK.stat(u.code, u.side, 'convert')), SIDES[u.side].col); } else if (u.side === ME && u.sabT > K.t) ring(u, 1 - (u.sabT - K.t) / SA.rest, C.white); } // E2838 E2839
  for (const t of FK.blds()) if ((t.board || t.bp != null) && FK.inSight(t)) { const [x, y] = FK.toScreen(t.vx, t.vy), [w, , , m] = B.bld, W = t.n * w * s, n = D.prep.planks, f = t.board ? 1 : t.bp; if (!seen(x, y, m)) continue; ctx.save(); ctx.strokeStyle = C.pole; ctx.lineWidth = B.h; for (let i = 0; i < Math.ceil(n * f); i++) { const yy = y - (i + 1) * B.h * 2 * s; ctx.beginPath(); ctx.moveTo(x - half(W), yy); ctx.lineTo(x + half(W), yy - B.h * s * (i % 2 ? 1 : -1)); ctx.stroke(); } ctx.restore(); } // E1034
  for (const t of FK.blds()) if (t.hp != null && t.hp < t.hpMax && up(t) && FK.inSight(t)) { const [x, y] = FK.toScreen(t.vx, t.vy), [w, up, plus, m] = B.bld; if (seen(x, y, m)) bar(x, y - (t.n * up + plus) * s, t.n * w * s, t.hp / t.hpMax, SIDES[t.side].col); }
  drawOrders(ctx, s, at, oval);
  const dots = FLY.dots.map((d) => d * s); ctx.lineWidth = s; for (const r of tracers.slice()) { const P = r.P, n = P.length - 1, p = (K.t - r.t0) / (n * FLY.dt); if (p >= 1) { tracers.splice(tracers.indexOf(r), 1); continue; } // E399
    const [ux, uy] = r.u, v = ST[r.k], q = s * D.upm * v.m, pt = (f) => { const [x, y] = P[Math.round(Math.max(0, f) * n)], m = (x / mpt) * T; return at(r.x + ux * m, r.y + uy * m, y * D.upm); }, [x0, y0] = pt(p - FLY.tail), [x, y] = pt(p);
    if (v.trail) { ctx.strokeStyle = v.trail; ctx.setLineDash(dots); ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x, y); ctx.stroke(); ctx.setLineDash([]); }
    if (v.brush) { ctx.save(); ctx.translate(x, y); ctx.rotate(Math.atan2(y - y0, x - x0)); FK.blit(FK.figure(r.k, C.white, r.lv, 0, q, 0), 0, 0, q); ctx.restore(); } }
  const K0 = ST.spark; ctx.save(); ctx.strokeStyle = C.flame; ctx.lineWidth = K0.line * s; for (const k of sparks) { const a = (K.t - k.t) / FLY.spark; if (a < 0 || a >= 1) continue; const [x, y] = at(k.x, k.y, K0.lift), g = (K0.to + a * K0.grow) * s; ctx.globalAlpha = 1 - a; ctx.beginPath(); // E400
    for (let i = K0.rays; i--; ) { const an = i * K0.turn + k.t * K0.spin, c = Math.cos(an), e = Math.sin(an); ctx.moveTo(x + c * K0.from * s, y + e * K0.from * s); ctx.lineTo(x + c * g, y + e * g); } ctx.stroke(); } ctx.restore();
// E960
  const S0 = ST.standard, grp = new Map(); STD.length = 0; if (FK.cam.z < S0.zoom) return; for (const u of units()) if (armed(u) && alive(u) && !engine(u) && (u.ord || u.co) && (u.job === 'march' || u.job === 'hold' || u.job === 'fight' || u.was != null) && FK.inSight(u)) { const key = u.ord || u.co, g = grp.get(key) || grp.set(key, { o: u.side, us: [] }).get(key); g.us.push(u); } // E401 E2826
  for (const { o, us } of grp.values()) { if (us.length < S0.least) continue; const [x, y] = at(sum(us, (u) => u.bx) / us.length, sum(us, (u) => u.by) / us.length), h = S0.pole * s, [r0, r1] = S0.ring, r = r0 * s + r1, col = SIDES[o].col, [fw, f1, f2, f3] = S0.flag.map((v) => v * s), [sp, sw, tail] = S0.wave, a = Math.sin(K.t * sp + o) * sw * s, top = S0.top; STD.push({ pole: S0.pole, vx: sum(us, (u) => u.vx) / us.length, vy: sum(us, (u) => u.vy) / us.length, i: o + us.length });
    ctx.lineWidth = S0.line * s; ctx.save(); ctx.strokeStyle = C.shade; ctx.globalAlpha = S0.alpha; oval(x, y, r, S0.tilt); ctx.stroke(); ctx.restore(); ctx.strokeStyle = col; oval(x, y, r, S0.tilt, top, top + (sum(us, (u) => u.hp) / sum(us, (u) => u.hpMax)) * a1); ctx.stroke();
    const SP = FK.PIC.standard, pc = SP && FK.picOf(SP.poses.stand, s, SP.q, col); if (pc) { FK.blit(pc, x, y, s); continue; } /* E3001 */ ctx.strokeStyle = C.pole; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, y - h); ctx.stroke(); ctx.fillStyle = col; ctx.strokeStyle = C.shade; ctx.lineWidth = s; ctx.beginPath(); ctx.moveTo(x, y - h); ctx.quadraticCurveTo(x + half(fw), y - h + a, x + fw, y - h + f1 + a * tail); ctx.lineTo(x + fw, y - h + f2 + a * tail); ctx.quadraticCurveTo(x + half(fw), y - h + f2 + a, x, y - h + f3); ctx.closePath(); ctx.fill(); ctx.stroke(); }
});
FK.on('shut', (side, u) => !u || isFoe(side, u)); // E329
const power = (us) => sum(us, power1); // E238
const mixOf = (S, F) => { const first = (_, i) => i < D.odds.look, a = S.filter(first), b = F.filter(first), x = sum(a, (u) => sum(b, (v) => vs(u, v))), y = sum(a, (u) => sum(b, (v) => vs(v, u))); return x ? Math.min(D.odds.hi, Math.max(D.odds.lo, x / y)) : D.bases.pace; };
function odds(S, side) { const me = S.length ? S[0].side : ME, F = armyOf(side).filter((u) => FK.inSight(u, me)), p = power(S) * mixOf(S, F); // E283
  const q = power(F) + things().filter((t) => t.side === side && D.tower[t.code] && !FK.has(t, 'Seat') && alive(t) && FK.inSight(t, me)).length * D.ai.towerWorth + D.ai.peopleWorth; return (p * p) / (p * p + q * q); } // E284
// E465
const ZE = D.zeal, CV = D.convert, SA = D.sab, [SOL, TOWER] = D.sab.seen, FO = D.follow, PR = D.prison, TW = fromBook('words').troops;
const troop = (u) => armed(u) || FK.has(u, 'Heal') || FK.has(u, 'Convert') || FK.has(u, 'Spy');
const caught = (a, t) => t.kind === 'unit' && routing(t) && K.t - t.routAt > PR.after && gap(a, t) <= PR.r && !stat(a).bonly && !!SIDES[a.side] && !!SIDES[t.side]; // E466
function support(u, dt, look) { if (u.job === 'school') return true; if (FK.has(u, 'Spy')) return spy(u, look); if (!FK.has(u, 'Convert') && !FK.has(u, 'Heal')) return false; // E467
  if (u.job === 'convert') return convert(u, dt);
  if (look && FK.has(u, 'Convert') && !u.manual && !(u.cvCd > K.t) && (isIdle(u) || u.job === 'follow') && !ECON.armyFull(u.side)) { const mine = new Set(units().filter((p) => p.side === u.side && p.cv).map((p) => p.cv)), t = nearest(u, CV.auto, u, (v) => armed(v) && !v.inside && !mine.has(v)); if (t) { Object.assign(u, { job: 'convert', cv: t, tid: t, path: null }); return true; } } // E2839
  if (look && (isIdle(u) || u.job === 'follow')) follow(u); return true; }
function follow(u) { let a = null; if (u.lead) { for (const v of units()) if (v.ord === u.lead && alive(v) && (!a || gap(u, v) < gap(u, a))) a = v; if (!a) u.lead = null; } // E2840
  if (!a) FK.unitsNear(u, FO.r * T, (v) => { if (v.side === u.side && armed(v) && alive(v) && (v.job === 'march' || v.job === 'fight') && (!a || gap(u, v) < gap(u, a))) a = v; }); // E468
  if (!a) { if (u.job === 'follow' && !u.path) u.job = 'idle'; return; } const k = FK.tileAt(a.bx - (a.fx || 0) * FO.back * T, a.by - (a.fy || 0) * FO.back * T); if (gap(u, mid(k)) > FO.near && FK.go(u, k)) Object.assign(u, { job: 'follow', then: 'follow' }); }
function convert(u, dt) { const t = u.cv, full = !!t && (armed(t) ? ECON.armyFull(u.side) : ECON.popOf(u.side) >= ECON.popCap(u.side)); if (full && u.side === ME) say(TW.convert.full); // E469
  if (!t || !alive(t) || t.inside || !SIDES[t.side] || !atWar(u.side, t.side) || full || u.cvCd > K.t) { Object.assign(u, { job: 'idle', cv: null }); return true; }
  if (gap(u, t) > CV.r) { u.cvT = due(u.cvT - dt) ? null : u.cvT - dt; if (!u.path && due(u.rp)) { u.rp = D.repath; if (FK.go(u, t.k)) u.then = 'convert'; /* E2839 */ } return true; }
  u.path = null; u.cvT = (u.cvT || null) + dt; if (u.cvT < CV.secs * FK.stat(u.code, u.side, 'convert')) return true; const was = t.side;
  Object.assign(t, { side: u.side, job: 'idle', target: null, focus: null, aimT: null, bn: null, hb: null, home: null, esc: null, path: null, then: null, goal: null, was: null, ord: null, co: null, sent: false, stand: false, holdNext: false, mute: false, wall: false, drill: null, amb: null, hid: false, heart: null, broke: false, go: false, routAt: null }); /* E2825 */ t.hpMax = hpMax(t); t.hp = Math.min(t.hp, t.hpMax);
  Object.assign(u, { cvCd: K.t + CV.cd, cvT: null, job: 'idle', cv: null }); const name = FK.rankName(t.code, ME).toLowerCase(); /* E3002 */ if (u.side === ME) { rebattalion(); say(TW.convert.won, { name }); } else if (was === ME) say(TW.convert.lost, { name }); return true; }
// E982
function heal(dt) { const H = [...FK.blds().filter((t) => FK.has(t, 'Heal') && up(t)), ...units().filter((u) => FK.has(u, 'Heal') && !u.inside && alive(u))]; if (!H.length) return; // E470
  for (const u of units()) { if (!(u.hp < u.hpMax) || !SIDES[u.side] || !alive(u)) continue; let best = null; for (const h of H) { const R = D.heal[h.code]; if (h.side === u.side && R.heal > best && gap(u, h) < R.r) best = R.heal; } if (best) u.hp = FK.relax(u.hp, u.hpMax, u.hpMax / (best * FK.stat(u.code, u.side, 'heal')), dt); } }
const watches = (b, u) => b.side !== u.side && SIDES[b.side] && FK.has(b, 'Shoot') && up(b) && atWar(b.side, u.side) && gap(u, b) < TOWER + FK.stat(b.code, b.side, 'spysight'); // E471
const guarded = (b) => FK.bldsNear(b.bx, b.by, SA.far * T, (d) => d.side === b.side && FK.has(d, 'Shoot') && up(d) && gap(b, d) < TOWER + FK.stat(d.code, d.side, 'spysight'));
const veilOf = (u) => { let w = false; FK.unitsNear(u, SOL * T, (v) => { w = w || (!!SIDES[v.side] && armed(v) && atWar(v.side, u.side) && !v.inside && alive(v) && gap(u, v) < SOL); }); return !w && !FK.bldsNear(u.bx, u.by, SA.far * T, (b) => watches(b, u)); }; // E472
function spy(u, look) { if (look) { u.veil = !(u.bare > K.t) && veilOf(u); // E2838
    let b = null; FK.bldsNear(u.bx, u.by, (SA.look + D.large) * T, (t) => !!(SIDES[t.side] && atWar(u.side, t.side) && alive(t) && edgeDist(u, t) < SA.look && (b = t))); if (b) ECON.intel(u.side, b.side); }
  if (u.job === 'sab') { const b = u.tid; if (!b || !alive(b) || !atWar(u.side, b.side)) Object.assign(u, { job: 'idle', tid: null }); else if (edgeDist(u, b) <= SA.at) { if (!(u.sabT > K.t)) sabotage(u, b); else u.path = null; } else if (!u.path && due(u.rp)) { u.rp = D.repath; if (FK.goBy(u, b)) u.then = 'sab'; } return true; }
  if (u.side !== ME && look && isIdle(u)) { let b = null; FK.bldsNear(u.bx, u.by, FK.sightOf(u), (t) => !!(SIDES[t.side] && atWar(u.side, t.side) && alive(t) && FK.inSight(t, u.side, u) && SA.how[t.code] && !guarded(t) && (b = t))); if (b) Object.assign(u, { job: 'sab', tid: b }); } // E473
  return true; }
function sabotage(u, b) { const how = SA.how[b.code], W = TW.sab, name = FK.SH[b.code].name; if (!how) { u.job = 'idle'; return; } let n = SA.stall; // E474 E2838
  if (how === 'burn') { FK.harm(b, b.hpMax * SA.burn, 'sabotage'); if (!alive(b)) die(b, null); else ECON.ignite(b, 'sabotage'); } else if (how === 'steal') { n = Math.floor(SIDES[b.side].store.gold * SA.steal); ECON.spend(b.side, 'gold', n, 'stolen'); ECON.earn(u.side, 'gold', n, 'stolen', false); }
  else { b.stall = K.t + SA.stall; ECON.unqueue(b, 0, false); } // E2938
  if (b.side === ME) say(W[how], { at: MENU.coord(b.bx, b.by), name, n }); else if (u.side === ME) say(W[{ burn: 'didBurn', steal: 'didSteal' }[how] || 'didStall'], { name: name.toLowerCase(), n });
  Object.assign(u, { job: 'idle', tid: null, sabT: K.t + SA.rest, bare: K.t + SA.shown, veil: false }); const h = home(u.side); if (h && FK.goBy(u, h)) u.then = 'idle'; }
// E582
const FD = D.finds, RD = D.raids, JN = D.wayfarer, WW = fromBook('words').wild, raid = { hit: {} }, [L0, L1] = FD.leash, codeOf = (t) => (FK.KIND[t.kind] || {}).code, rowOf = FK.rowOf;
const guardsLeft = (t) => units().some((v) => v.find === t && !SIDES[v.side] && alive(v) && FK.has(v, 'Fight')), besideK = (t) => { let b = null; FK.stamp(t.bx, t.by, FD.take * T, (k, d) => { if (FK.walkable(k) && (!b || d < b.d)) b = { d, k }; }); return b && b.k; };
function wild(u, look) { if (u.backT && K.t > u.backT) Object.assign(u, { backT: null, horde: false, home: u.camp, aggro: null }); // E583
  if (FK.has(u, 'Join')) { if (look) meet(u); return true; } const h = u.home;
  if (!h) { if (FK.has(u, 'Fight') && isIdle(u) && !u.path && look) { const t = choose(u, D.wildAggro); if (t && t.kind !== 'bld') fight(u, t); } return false; } if (!FK.has(u, 'Fight')) return true;
  const rr = FD.raid[u.code], far = u.horde ? Infinity : (rr || L0) + L1; let t = u.target && alive(u.target) && !u.target.inside ? u.target : null;
  if (look) { t = u.aggro && alive(u.aggro) && !u.aggro.inside && gap(u.aggro, h) < far ? u.aggro : nearest(u, rr ? rr + FD.reach : FD.look, u, (v) => !!SIDES[v.side] && !v.inside && (u.horde || gap(v, h) < (rr && tagsOf(v).includes('civ') ? rr : FD.home)) && !(rr && ECON.guarded(v)));
    if (!t && u.horde) t = foeBld(u, FD.breaks); const W = FD.weigh[u.code];
    if (t && W && u.aggro !== t) { if (!u.hd || u.hd.t !== t || K.t > u.hd.until) u.hd = { t, until: K.t + W, fight: FK.rng() < (FD.stake * power1(u)) / power1(t) }; if (!u.hd.fight) t = null; } } // E584
  if (t && gap(t, h) > far) { t = null; u.aggro = null; } if (t) { if (u.target !== t) fight(u, t); return false; } if (u.job === 'fight') Object.assign(u, { job: 'idle', target: null, path: null });
  if (!u.path && gap(u, h) > FD.back && due(u.rp)) { u.rp = D.repath; FK.goBeside(u, FK.tileAt(h.bx, h.by)); } return true; }
function meet(u) { let m = null; FK.unitsNear(u, JN.meet * T, (v) => { if (!m && SIDES[v.side] && alive(v) && !v.inside && !FK.has(v, 'Envoy') && gap(u, v) < JN.meet) m = v; }); if (!m) return; // E585
  const o = m.side, n = JN.joins[u.code], seat = FK.seatOf(o); for (let i = n; i--; ) { if (!seat || ECON.popOf(o) >= ECON.popCap(o)) { ECON.earn(o, 'food', JN.food, 'finds', false); continue; }
    const [vil] = FK.trains(seat.code), v = FK.spawn(vil, o, u.k, FK.rng), r = SIDES[o].rally, f = r && ECON.bestFind(v, r); v.bx += i * JN.gap * T; FK.place(v); if (f) ECON.gatherAt(v, f); }
  if (o === ME) say(n > 1 ? WW.wayfarer.many : WW.wayfarer.one); FK.vanish(u); }
function roulette(w) { let x = FK.rng() * sum(w, (v) => v); const i = w.findIndex((v) => (x -= v) <= 0); return ~i ? i : ~-w.length; } // E586
function raids() { const [g0, g1] = RD.gap, wait = () => (g0 + FK.rng() * (g1 - g0)) / (FK.hz('horde') ? RD.horde : 1); // E587
  if (raid.at == null) raid.at = RD.from + (D.ai.diff[MENU.S.game.diff].safe ?? 0) + wait() * RD.first; if (K.t < raid.at) return; raid.at = K.t + wait();
  const M = [], w = [], B = new Map(); for (const side of D.players) { const k = FK.seatOf(side); if (!k || ECON.fell(side) || !atWar(side, 'rob')) continue; const [f] = things().filter((t) => codeOf(t) === RD.camp && guardsLeft(t)).sort((a, b) => gap(a, k) - gap(b, k)); if (!f) continue;
    const R = units().filter((u) => u.find === f && alive(u) && stat(u).atk).slice(0, RD.n + SIDES[side].age), band = sum(R, power1), again = 1 + RD.again[0] * Math.exp(-(K.t - (raid.hit[side] ?? -Infinity)) / RD.again[1]);
    for (const v of R.length ? units() : []) { if (v.side !== side || !alive(v) || v.inside || !(FK.has(v, 'Gather') || FK.has(v, 'Trade'))) continue; let guard = 0; FK.unitsNear(v, RD.group * T, (s) => { if (s.side === side && armed(s) && alive(s) && !s.inside && gap(s, v) < RD.group) guard += power1(s); });
      const c = power1(v) + guard; if ((band * band) / (band * band + c * c) <= RD.beat) continue; const load = (v.load || 0) + sum(Object.values(v.goods || {}), (x) => x); M.push(v); B.set(v, R); w.push((again * (D.carry + RD.load * load) * band) / (D.carry * (band + RD.guard * guard))); } }
  if (!M.length) return; const mark = M[roulette(w)], R = B.get(mark); raid.hit[mark.side] = K.t; for (const u of R) Object.assign(u, { camp: u.home, home: { bx: mark.bx, by: mark.by }, aggro: mark, horde: true, backT: K.t + RD.secs }); // E2761
  if (mark.side === ME) say(WW.raid, { name: FK.SH[mark.code].name.toLowerCase(), at: MENU.coord(mark.bx, mark.by) }); return mark; }
const PI = D.pirates; let pirateAt = null; FK.on('start', () => { pirateAt = null; }); // E3029
function pirates() { if (pirateAt == null) pirateAt = PI.from + (D.ai.diff[MENU.S.game.diff].safe ?? 0) + PI.gap[0]; if (K.t < pirateAt) return null; const [g0, g1] = PI.gap; pirateAt = K.t + (g0 + FK.rng() * (g1 - g0)) / (FK.hz('horde') ? RD.horde : 1);
  if (!atWar(ME, GROUP.get(PI.code)) || units().filter((u) => u.code === PI.code && alive(u)).length >= PI.most) return null; const M = units().filter((v) => v.side === ME && alive(v) && !v.inside && unarmedBoat(v) && ECON.isSea(v.k) && !ECON.moored(v)); if (!M.length) return null;
  const mark = M[Math.floor(FK.rng() * M.length)], Wt = FK.waters(), [o0, o1] = PI.off, out = (q) => Math.hypot((q % N) - N * D.place.half, Math.floor(q / N) - N * D.place.half); let k = null; for (let n = PI.tries; n--; ) { const an = FK.rng() * (Math.PI + Math.PI), r = (o0 + FK.rng() * (o1 - o0)) * T, q = FK.tileAt(mark.bx + Math.cos(an) * r, mark.by + Math.sin(an) * r); if (q >= 0 && Wt[q] === Wt[mark.k] && FK.afloat(q, { code: PI.code }) && (k == null || out(q) > out(k))) k = q; }
  if (k == null) return null; const u = FK.spawn(PI.code, -1, k, FK.rng); u.hp = u.hpMax = hpMax(u); Object.assign(u, { backT: K.t + PI.secs, hunt: mark, from: k, cd: 0, rp: 0, sc: 0 }); fight(u, mark, true); say(WW.pirates, { name: FK.rankName(mark.code, mark.side).toLowerCase(), at: MENU.coord(mark.bx, mark.by) }); return u; }
function loot(o) { const L = FD.loot, P = AI.per(o), army = armyOf(o), seat = FK.seatOf(o); if (!seat || ECON.fell(o)) return; // E588
  for (const t of things()) if (FK.has(t, 'Hire') && !t.taken && SIDES[o].store.gold >= L.gold) ECON.hire(o, t); if (!P || !P.loot || army.length < L.army || waves[o]) return;
  const out = army.filter((u) => u.loot); if (out.length) { const [u0] = out, f = u0.loot; if (f.gone || f.taken || (!guardsLeft(f) && K.t - u0.lootT > L.give)) { for (const u of out) u.loot = null; homeAll(out); } return; }
  let f = null; for (const t of things()) { const F = rowOf(t), d = F && gap(t, seat); if (F && !t.taken && (F.got || F.hire || (guardsLeft(t) && SIDES[o].age)) && d < (F.got || F.hire ? L.far : L.stop) && (!f || d < gap(f, seat))) f = t; }
  const home = army.filter((u) => isIdle(u) && !stat(u).bonly && !u.esc), go = home.slice(0, Math.min(L.go, Math.ceil(home.length * L.share))), k = f && besideK(f); if (k == null || go.length < L.least) return;
  for (const u of go) { march(u, k); Object.assign(u, { loot: f, lootT: K.t }); } }
function scout(u, look) { if (look) u.veil = !!u.sneak && veilOf(u); // E813
  if (isIdle(u) && !u.path && !u.target) u.job = 'scout'; if (u.job !== 'scout') return false; if (u.path) return true; const S = FD.scout; // E589
  if (look) { let f = null; for (const t of things()) { const F = rowOf(t); if (FK.has(t, 'Take') && !t.taken && !guardsLeft(t) && gap(t, u) < S.far && !units().some((v) => SIDES[v.side] && v.side !== u.side && gap(v, t) < S.clear) && (!f || gap(t, u) < gap(f, u))) f = t; }
    const k = f && besideK(f); if (k != null && FK.go(u, k)) { u.then = 'scout'; return true; } }
  if (!u.route) { const e = S.edge * T, j = () => (FK.rng() * (S.jit + S.jit) - S.jit) * T, c = [[FK.MID, FK.B1 - e], [FK.B1 - e, FK.MID], [FK.MID, FK.B0 + e], [FK.B0 + e, FK.MID], ...things().filter((t) => FK.has(t, 'Seat')).map((t) => [t.bx + Math.sign(FK.MID - t.bx) * S.keep * T, t.by + Math.sign(FK.MID - t.by) * S.keep * T]), [FK.MID - S.mid * T, FK.MID - S.mid * T], [FK.MID + S.mid * T, FK.MID + S.mid * T]];
    u.route = c.map(([x, y]) => ({ bx: x + j(), by: y + j() })).sort((a, b) => Math.atan2(a.by - FK.MID, a.bx - FK.MID) - Math.atan2(b.by - FK.MID, b.bx - FK.MID)); const ds = u.route.map((w) => gap(w, u)); u.wp = ds.indexOf(Math.min(...ds)); }
  const w = u.route[u.wp % u.route.length]; if (gap(u, w) < S.at) u.wp = -~u.wp; else if (due(u.rp)) { u.rp = D.repath; if (FK.go(u, FK.tileAt(w.bx, w.by))) u.then = 'scout'; else u.wp = -~u.wp; } return true; }
FK.on('start', () => { raid.at = null; raid.hit = {}; });
// E519
const TP = D.trap, CT = fromBook('words').camp.trap, shown = (b, side) => !FK.has(b, 'Trap') || b.side === side || friendly(side, b.side) || !!(b.seen || {})[side];
FK.on('hide', (t) => !shown(t, ME)); FK.on('own', (t) => friendly(ME, t.side));
function traps() { for (const b of things().slice()) { if (b.kind !== 'bld' || !FK.has(b, 'Trap') || !up(b) || b.gone) continue; const kind = FK.SH[b.code].trap, E = TP.kinds[kind]; b.seen = b.seen || {};
  FK.unitsNear(b, TP.scout * T, (v) => { if (b.gone || !alive(v) || v.inside || !SIDES[v.side] || v.side === b.side || friendly(v.side, b.side) || gap(v, b) > TP.scout) return;
    if (FK.has(v, 'Scout') && !b.seen[v.side]) { b.seen[v.side] = true; if (v.side === ME) say(CT.found, { what: CT.names[kind], at: MENU.coord(b.bx, b.by) }); return; }
    if (!b.seen[v.side] && gap(v, b) <= TP.r) spring(b, v, kind, E); }); } }
function spring(b, v, kind, E) { const horse = FK.SH[v.code].mount ? 'horse' : 'foot', name = FK.rankName(v.code, v.side).toLowerCase(); // E520
  if (E.hits) { if (K.t - (v.spikeT ?? -Infinity) < E.again) return; v.spikeT = K.t; b.hits = -~b.hits; b.seen[v.side] = true; if (b.hits >= E.hits) FK.unbuild(b); } else FK.unbuild(b);
  if (v.side === ME) say(CT.hit[kind], { name, lame: E.hits && E.stuck[horse] ? CT.lame : '' }); else if (b.side === ME) say(CT.caught, { what: CT.names[kind], name, side: fromBook('words').end.sides[v.side] });
  if (E.take) { if (FK.has(v, 'Gather') || (armed(v) && !E.take.not.includes(clsOf(v.code)))) ECON.takePrisoner(b.side, v); return; }
  FK.harm(v, v.hpMax * E.hurt[horse], b); v.hurtT = K.t; if ((E.stuck || {})[horse]) v.stuck = K.t + E.stuck[horse]; if (!alive(v)) die(v, null, 'trap'); }
FK.on('save', (X) => { X.war = { waves, homeT, routSaid, ordT, ORD, MS, rel, SQ, raid }; }); // E667
FK.on('load', ({ war: W }) => { ({ homeT, routSaid, ordT } = W); const keep = { waves, ORD, MS, rel, SQ, raid }; for (const k in keep) FK.refill(keep[k], W[k]); });
const take = (t) => { for (const u of units()) if (u.target === t) u.target = null; FK.vanish(t); }; // E691
return { pirates, pirateDue: (t) => { pirateAt = t; }, unarmedBoat, defend, landK, boatAt, ranged, hillReach, standards: STD, take, wild, meet, raids, loot, scout, roulette, guardsLeft, besideK, traps, shown, spring, guard, guardsOf, ward, order, send, go, callHome, everyHome, reinforcePlan, reinforce, stand, onMarch, step, ambushAt, foesNear, status, free, freeWhy, sendable, centreOf, routeK, etaOf, mixOf, chance, homeAll, fallBack, ORD, MS, attack, recall, fight, march, hit, damage, die, armyOf, armyFree, power, power1, odds, waves, armed, troop, attacked, fronts, enemies, isFoe, groupOf, stance, treaty, atWar, friendly, hpMax, stat, vs, fromWhere, reachOf, fly, speedFor, dress, drillOn, rebattalion, plan, squad, lack, cycle, dialOf, temperOf, shapeOf, formOf, kiteOf, reform, grit, toDeath, broken, rally, rallyTo, hold, holdAfter, wayTo, wallTo, group, tend, aimed, typeOf, aimable: (t) => !!SIDES[t.side] && alive(t) && foeOf(ME, t), groups: () => [...new Set(armyOf(ME).map((u) => u.ord && u.ord.band && u.ord.band.G).filter(Boolean))], callOff: (G) => { const S = armyOf(ME).filter((u) => u.ord && u.ord.band && u.ord.band.G === G); for (const u of S) Object.assign(u, { focus: null, target: null, aimT: null, was: null, sent: false, path: null, job: 'hold', goal: u.k }); for (const u of S) u.ord.band = null; }, /* E2819 */ SQ, DIAL, SHAPES, bestFoe, canBeat, worth, formHome, wear, dmgOf, knows };
})();
