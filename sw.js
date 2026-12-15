/* Sahitya OS: keeps the app usable without a connection. build.py fills in the version and the file list. */
const V = 'so-ed67a57515be';
const SHELL = ["./", "index.html", "manifest.webmanifest", "fonts.css", "radar.json", "shelf.json", "fonts/mukta-devanagari-400-normal.woff2", "fonts/mukta-devanagari-500-normal.woff2", "fonts/mukta-devanagari-600-normal.woff2", "fonts/mukta-devanagari-700-normal.woff2", "fonts/mukta-latin-400-normal.woff2", "fonts/mukta-latin-500-normal.woff2", "fonts/mukta-latin-600-normal.woff2", "fonts/mukta-latin-700-normal.woff2", "fonts/mukta-latin-ext-400-normal.woff2", "fonts/mukta-latin-ext-500-normal.woff2", "fonts/mukta-latin-ext-600-normal.woff2", "fonts/mukta-latin-ext-700-normal.woff2", "fonts/tiro-devanagari-marathi-devanagari-400-normal.woff2", "fonts/tiro-devanagari-marathi-latin-400-normal.woff2", "fonts/tiro-devanagari-marathi-latin-ext-400-normal.woff2", "icons/apple-touch-icon.png", "icons/favicon-32.png", "icons/icon-192.png", "icons/icon-512.png", "icons/maskable-512.png"];
self.addEventListener('install', e => {
  /* each file on its own, so one missing file cannot stop the app from installing */
  e.waitUntil(caches.open(V).then(c => Promise.all(SHELL.map(f => c.add(f).catch(() => null)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k.startsWith('so-') && k !== V).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
const keep = (q, r) => { if (r && r.ok && r.type === 'basic'){ const c = r.clone(); caches.open(V).then(x => x.put(q, c)); } return r; };
self.addEventListener('fetch', e => {
  const q = e.request;
  if (q.method !== 'GET') return;
  const u = new URL(q.url);
  if (u.origin !== self.location.origin) return;
  /* reading voices are large; the app keeps them in its own store, so the worker leaves them alone */
  if (u.pathname.includes('/tts/')) return;
  /* the speech engine (onnxruntime) is large and changes rarely: kept in its own cache, across app updates */
  if (u.pathname.includes('/ort/')){
    e.respondWith(caches.open('keep-ort-1.20.1').then(c => c.match(q, {ignoreSearch: true}).then(hit => hit || fetch(q).then(r => { if (r && r.ok) c.put(q, r.clone()); return r; }))));
    return;
  }
  /* the discovery snapshot: fresh when online, the last copy when not */
  if (u.pathname.endsWith('/radar.json') || u.pathname.endsWith('/picks.json')){
    e.respondWith(fetch(q, {cache: 'no-cache'}).then(r => keep(q, r)).catch(() => caches.match(q, {ignoreSearch: true})));
    return;
  }
  /* everything else: from the cache first, so the app opens offline */
  e.respondWith(caches.match(q, {ignoreSearch: true}).then(hit => hit || fetch(q).then(r => keep(q, r)).catch(() =>
    q.mode === 'navigate' ? caches.match('./index.html') : Response.error())));
});
