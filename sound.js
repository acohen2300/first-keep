'use strict';
// E250
// E251
window.SOUND = (() => {
const { HB, D, SH, KIND, cam } = FK, SY = HB.synth;
let AC = null, master = null, air = null, NOISE = null, voices = 0, on = true, ambT = 0, stuck = false, back = false, hurt = false, askT = null;
const mix = Object.fromEntries(Object.keys(HB.mix.names).map((c) => [c, [...HB.mix.steps]])); // E252
const ended = () => { const mine = AC; return () => { if (AC === mine) voices--; }; }, last = {}, chan = (n) => (HB.chan.amb.includes(n) ? 'amb' : HB.chan.alert.includes(n) ? 'alert' : 'fx');
const ask = () => { askT = askT ?? performance.now(); return AC.resume(); }, unanswered = () => AC.state !== 'running' && askT != null && performance.now() - askT > HB.resume.ms; // E3320
function wake() { // E253
  if (AC && (hurt || back || unanswered() || (AC.state !== 'running' && stuck))) { try { AC.close(); } catch (e) {} AC = null; askT = null; stuck = hurt = false; voices -= voices; for (const k in last) if (k !== 'raid') delete last[k]; } back = false; // E953 E2813 E2975 E3321
  if (AC) { if (AC.state !== 'running') ask().then(() => { stuck = !!AC && AC.state !== 'running'; }, () => { stuck = true; }); return; }
  try { if (navigator.audioSession) navigator.audioSession.type = HB.session; } catch (e) {} // E254
  try { AC = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return; } if (AC.state !== 'running') ask().catch(() => {}); AC.onstatechange = () => { hurt = hurt || (AC && AC.state === 'interrupted'); if (AC && AC.state === 'running') askT = null; }; // E723 E3320
  const lim = AC.createDynamicsCompressor(); for (const [k, v] of Object.entries(HB.limiter)) lim[k].value = v; lim.connect(AC.destination); // E255
  air = AC.createBiquadFilter(); air.type = 'lowpass'; air.frequency.value = HB.muffle.open; air.connect(lim);
  master = AC.createGain(); master.gain.value = SY.master; master.connect(air);
  NOISE = AC.createBuffer(1, AC.sampleRate, AC.sampleRate); const d = NOISE.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = FK.glance() * 2 - 1;
}
for (const ev of ['pointerdown', 'pointerup', 'touchend', 'click']) addEventListener(ev, wake, { passive: true }); document.addEventListener('visibilitychange', () => { if (!AC) return; if (document.hidden) AC.suspend().catch(() => {}); else { back = true; AC.resume().catch(() => {}); } }); // E697
function out(pan) { if (!pan || !AC.createStereoPanner) return master; const k = pan.toFixed(1); if (!Number(k)) return master; if (PANS.ac !== AC) { PANS.ac = AC; PANS.m = new Map(); } if (!PANS.m.has(k)) { const p = AC.createStereoPanner(); p.pan.value = Number(k); p.connect(master); PANS.m.set(k, p); } return PANS.m.get(k); } const PANS = { ac: null, m: null }; // E2220 E3855
function env(gn, t0, vol, dur) { gn.gain.setValueAtTime(SY.floor, t0); gn.gain.exponentialRampToValueAtTime(Math.max(SY.least, vol), t0 + SY.attack); gn.gain.exponentialRampToValueAtTime(SY.floor, t0 + dur); }
function tone(at, to, f, dur, wave, vol, f2, start = 0, p2 = 0) { const t0 = at + start, o = AC.createOscillator(), gn = AC.createGain(); o.type = wave; o.frequency.setValueAtTime(f, t0); if (f2) o.frequency.exponentialRampToValueAtTime(f2, t0 + dur); env(gn, t0, vol, dur); o.connect(gn); gn.connect(p2 ? out(p2) : to); o.start(t0); o.stop(t0 + dur + SY.tail); voices++; o.onended = ended(); }
function hiss(at, to, dur, vol, fq, q, f2, start = 0) { const t0 = at + start, s = AC.createBufferSource(), f = AC.createBiquadFilter(), gn = AC.createGain(); s.buffer = NOISE; s.loop = true; f.type = 'bandpass'; f.Q.value = q || 1; f.frequency.setValueAtTime(fq, t0); if (f2) f.frequency.exponentialRampToValueAtTime(f2, t0 + dur); env(gn, t0, vol, dur); s.connect(f); f.connect(gn); gn.connect(to); s.start(t0); s.stop(t0 + dur + SY.tail); voices++; s.onended = ended(); }
function knock(at, to, mat, f, vol, start = 0, snap = 1) { const M = HB[mat]; if (snap) hiss(at, to, SY.snap.secs, SY.snap.vol * vol * snap, Math.min(SY.snap.most, f * SY.snap.over), 2, 0, start); // E256
  for (const [k, a] of M.modes) tone(at, to, f * k, Math.max(SY.ring.least, Math.min(M.most ?? SY.ring.most, (SY.ring.k * M.tau) / (f * k))), M.tau === HB.metal.tau ? 'sine' : 'triangle', vol * a * SY.mode, 0, start); }
const PART = { tone, hiss, knock };
// E257
// E258
const camH = (z) => FK.size()[0] / z / 2 / Math.tan((HB.ear.fov * Math.PI) / 360) / D.upm; // E259
function hearing(w, name) { const dx = w.vx - cam.x, dy = (w.vy - cam.y) / FK.TILT, d = Math.hypot(dx, dy) / D.upm, s = Math.hypot(d, camH(cam.z)), d0 = HB.reach[name] ? HB.ear.floor * HB.reach[name] : camH(FK.zmax()); // E260
  return { v: Math.min(1, d0 / Math.max(SY.near, s)) * (HB.reach[name] ? 1 : 10 ** ((-HB.ear.alphaKm * s) / 1000 / 20)), s, pan: Math.max(-1, Math.min(1, dx / (FK.size()[0] / 2 / cam.z))) * SY.pan }; }
function play(name, where, delay = 0) {
  const r = HB[name]; if (!on || !AC || AC.state !== 'running' || document.hidden || !r) return;
  const c = chan(name); if (c !== 'alert' && voices > HB.voices.max - HB.voices.keep[c]) return; // E261
  if (AC.currentTime - (last[name] ?? -Infinity) < r[0]) return;
  let v = 1, pan = 0;
  if (where && where.vx != null) { const h = hearing(where, name); v = h.v; pan = h.pan; if (name === 'thunder') delay += h.s / HB.ear.c; } // E262
  v -= HB.muffle.rainMask * FK.K.rain * (1 - v); if (v < HB.ear.floor) return; // E263
  const [[vol]] = mix[c]; v *= vol; if (!v) return; // E264
  last[name] = AC.currentTime; const at = AC.currentTime + delay, to = out(pan);
  for (const [kind, ...a] of r.slice(1)) { if (kind === 'tone') a[3] *= v; else if (kind === 'hiss') a[1] *= v; else a[2] *= v; PART[kind](at, to, ...a); }
}
const gun = (x) => (x && SH[x.code] && HB.missile[FK.shotOf(x.code, x.side) /* E3024 */]) || null, soundFor = (name, t, u) => (name === 'work' ? t && t.kind !== 'bld' && SH[KIND[t.kind].code].sound : name === 'pick' ? t && SH[t.code].voice : name === 'loose' ? gun(t) && gun(t)[0] : name === 'hitRanged' && gun(u) ? gun(u)[1] : HB.on[name]); // E2930
FK.on('start', () => { delete last.raid; }); // E3581
FK.on('event', (name, t, u) => {
  if (name === 'raid') { if (Math.abs(FK.K.t - (last.raid ?? -Infinity)) < HB.alarm[0]) return; last.raid = FK.K.t; t = u = null; } // E2744
  if (HB.everywhere.includes(name)) t = u = null; // E3322
  const s = soundFor(name, t, u);
  if (s) play(s, t || u);
  const ms = HB.haptic[name]; if (ms && navigator.vibrate && on) try { navigator.vibrate(ms); } catch (e) {}
});
// E265
FK.on('tick', (dt) => { if (!AC || (ambT -= dt) > 0) return; ambT = 1;
  const share = Math.min(1, FK.K.snow / SY.snow); air.frequency.setTargetAtTime(HB.muffle.open * (HB.muffle.snow / HB.muffle.open) ** share, AC.currentTime, 2); // E266
  const wind = Math.abs(FK.K.wind) / D.weather.wind.most; if (wind > HB.amb.wind && FK.glance() < wind * HB.amb.gust) play('wind'); // E563
  if (FK.season() === D.seasons.farm.length - 1) return; /* E3583 */ const [cw, ch] = FK.size(), z = cam.z, day = FK.K.alt > 0;
  if (day) { const T = []; for (const t of FK.things()) if (t.kind === 'tree' && Math.abs(t.vx - cam.x) < cw / 2 / z && Math.abs(t.vy - cam.y) < ch / 2 / z && T.push(t) >= HB.amb.singers) break;
    if (T.length && FK.glance() < 1 - Math.exp(-HB.amb.bird * T.length)) play('bird', T[Math.floor(FK.glance() * T.length)]); }
  else if (FK.glance() < 1 - Math.exp(-HB.amb.cricket * HB.amb.singers)) play('cricket', { vx: cam.x + (FK.glance() - 0.5) * cw / z, vy: cam.y + (FK.glance() - 0.5) * ch / z });
});
return { ctx: () => AC, play, soundFor, toggle: () => { on = !on; wake(); return on; }, on: () => on, mix: (c) => { const [[, word]] = mix[c]; return word; }, step: (c) => { const [s, ...rest] = mix[c]; mix[c] = [...rest, s]; } };
})();
