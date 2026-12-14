// First Keep for when there is no signal (SoRen's sw.js; Albert, Nov 7: it works offline; Nov 8 08:13, B11): online, every file is fetched fresh,
// so a new page never runs beside an old book; each good answer is kept, and with no signal the last kept copy serves.
// Only a good answer is kept (v177; Albert, Dec 12, N670; the outside audit's finding 9): an error page from the server used to be kept over the good copy,
// and was then what a phone with no signal got.
const KEEP = 'first-keep-v100';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
// A server's error is answered with the kept copy when there is one (v186; Albert, Dec 13, N676: "Do best practice"): the error page is shown only when nothing is kept.
self.addEventListener('fetch', (e) => { if (e.request.method !== 'GET') return; const kept = () => caches.match(e.request, { ignoreSearch: true }); e.respondWith(fetch(e.request, { cache: 'no-cache' }).then((r) => { if (!r.ok) return kept().then((c) => c || r); const c = r.clone(); caches.open(KEEP).then((k) => k.put(e.request, c)); return r; }).catch(kept)); });
