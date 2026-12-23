// First Keep for when there is no signal (SoRen's sw.js; Albert, Nov 7: it works offline; Nov 8 08:13, B11): online, every file is fetched fresh,
// so a new page never runs beside an old book; each good answer is kept, and with no signal the last kept copy serves.
// Only a good answer is kept (v177; Albert, Dec 12, N670; the outside audit's finding 9): an error page from the server used to be kept over the good copy,
// and was then what a phone with no signal got.
// Each build keeps its own copy and clears the others (the outside audit of Dec 21, finding F5; Albert, Dec 21: "Rereview it fully and fix"; "Do best practice", N676): every build
// has its own folder and its page is one file of about 9 MB, and until now every build ever opened was kept for good under one name, so the phone's store only grew.
// The copy is named after the folder it serves; when a build's worker takes over, First Keep's other copies are deleted, and nothing that is not First Keep's is touched.
// The page that brought the worker in is kept at once (finding F5 again; the Nov 27 audit's E4), so the game opens with no signal after one visit, where it took two.
const KIN = 'first-keep-', KEEP = KIN + new URL(self.registration.scope).pathname;
const pages = () => self.clients.matchAll({ includeUncontrolled: true, type: 'window' }).then((L) => [...new Set(L.map((c) => c.url.split('#')[0]).filter((u) => u.startsWith(self.registration.scope)))]);
self.addEventListener('install', (e) => { self.skipWaiting(); e.waitUntil(pages().then((U) => caches.open(KEEP).then((k) => Promise.all(U.map((u) => fetch(u).then((r) => r.ok && k.put(u, r)).catch(() => null))))).catch(() => null)); });
self.addEventListener('activate', (e) => e.waitUntil(caches.keys().then((L) => Promise.all(L.filter((n) => n.startsWith(KIN) && n !== KEEP).map((n) => caches.delete(n)))).catch(() => null).then(() => self.clients.claim())));
// The kept copy is used first (Albert, Dec 22 2026, N842: "Fix them - why not", to the open call of the Dec 21 audit's F5): every build has its own folder and never changes, so what is kept is the build,
// and the game opens at once with or without a signal; only what is not kept yet is fetched, and kept if the answer is good. This takes back the Nov 8 rule (online, every file fetched fresh), which was for the days one folder held every build.
// A server's error is answered with the kept copy when there is one (v186; Albert, Dec 13, N676: "Do best practice"): the error page is shown only when nothing is kept. With no signal and nothing kept, the answer is a plain network error.
self.addEventListener('fetch', (e) => { if (e.request.method !== 'GET') return; const kept = () => caches.match(e.request, { ignoreSearch: true }); e.respondWith(kept().then((c) => c || fetch(e.request, { cache: 'no-cache' }).then((r) => { if (r.ok) { const c2 = r.clone(); caches.open(KEEP).then((k) => k.put(e.request, c2)); } return r; }).catch(() => Response.error()))); });
