// Pozwala korzystać z aplikacji bez internetu (np. na siłowni).
const VERSION = 'dziennik-d587a57047';
const NAV_WAIT_MS = 3000;   // tyle czeka otwarcie strony na sieć, gdy jest zapisana kopia
const CORE = ["./", "./index.html", "./manifest.webmanifest", "./icon-192.png", "./icon-512.png", "./apple-touch-icon.png"];
const ASSET_HASH = {"lib/BufferGeometryUtils.js": "58cce4c39e", "lib/GLTFLoader.js": "defb010785", "lib/three.module.min.js": "512c8b83df", "miesnie3d.js": "8950cc2993", "models/LICENSE-BodyParts3D.txt": "83bdddfe5b", "models/miesnie.glb": "7e6a48b49a"};   // E6-01: wersje plików z pamięci „assets” (model 3D, lib/, miesnie3d.js)
const SCOPE_PATH = new URL('./', self.location.href).pathname;
const IMAGES = [];

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(VERSION);
    await cache.addAll(CORE);
    await Promise.allSettled(IMAGES.map((u) => cache.add(u)));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== VERSION && k !== 'fonts' && k !== 'libs' && k !== 'assets').map((k) => caches.delete(k)));
    // „assets”: pliki, których nie ma już w tym wdrożeniu (np. przemianowana biblioteka), znikają; pliki z ASSET_HASH zostają (także w starszej wersji ?v=)
    try {
      const assets = await caches.open('assets');
      for (const k of await assets.keys()) { const rel = new URL(k.url).pathname.slice(SCOPE_PATH.length); if (!(rel in ASSET_HASH)) await assets.delete(k); }
    } catch (e) {}
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  const own = url.origin === self.location.origin;
  if ((own && url.pathname.includes('/lib/zxing-')) || (url.hostname === 'www.gstatic.com' && url.pathname.startsWith('/firebasejs/'))) {
    // Biblioteki bazy danych i czytnika kodów: wersja w adresie się nie zmienia, więc wystarczy trwała pamięć „libs” (przeżywa nowe wersje strony).
    event.respondWith((async () => {
      const cache = await caches.open('libs');
      const hit = await cache.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) cache.put(req, res.clone());
      return res;
    })());
    return;
  }
  const rel = own ? url.pathname.slice(SCOPE_PATH.length) : '';
  if (own && (/^(lib|models)\//.test(rel) || rel === 'miesnie3d.js')) {
    // Model 3D, biblioteki three.js i miesnie3d.js: trwała pamięć „assets” (przeżywa nowe wersje strony). Wersja w kluczu: ?v= z adresu albo skrót z tego budowania.
    // Stara wersja tego samego pliku (inny ?v) jest kasowana dopiero po zapisaniu nowej, więc nigdy nie zostajemy bez modelu.
    event.respondWith((async () => {
      const cache = await caches.open('assets');
      const v = url.searchParams.get('v') || ASSET_HASH[rel] || '0';
      const key = new Request(url.origin + url.pathname + '?v=' + v);
      const hit = await cache.match(key);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.status === 200) {
        event.waitUntil(cache.put(key, res.clone()).then(async () => {
          for (const k of await cache.keys()) { const u = new URL(k.url); if (u.pathname === url.pathname && u.search !== '?v=' + v) await cache.delete(k); }
        }).catch(() => {}));
      }
      return res;
    })());
    return;
  }
  if (own) {
    if (req.mode === 'navigate') {
      // Wyścig: sieć kontra kopia. Dobra sieć -> od razu nowa wersja. Sieć milczy ponad 3 s albo jej brak -> kopia ./index.html.
      // Spóźniona odpowiedź sieci i tak trafia do pamięci (w tle), więc następne otwarcie ma już nową wersję.
      const isHome = /\/(index\.html)?$/.test(url.pathname);
      const net = fetch(req).then((res) => {
        if (res.ok && isHome) { const copy = res.clone(); caches.open(VERSION).then((cache) => cache.put('./index.html', copy)).catch(() => {}); }
        return res;
      });
      event.waitUntil(net.catch(() => {}));
      event.respondWith((async () => {
        const cached = await caches.match('./index.html');
        if (!cached) {
          try { return await net; } catch (e) { return Response.error(); }
        }
        let timer;
        const slow = new Promise((resolve) => { timer = setTimeout(() => resolve(null), NAV_WAIT_MS); });
        const res = await Promise.race([net.catch(() => null), slow]);
        clearTimeout(timer);
        return res || cached;
      })());
      return;
    }
    event.respondWith((async () => {
      const hit = await caches.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) { const cache = await caches.open(VERSION); cache.put(req, res.clone()); }
      return res;
    })());
    return;
  }
  if (url.hostname.endsWith('openfoodfacts.org')) return;   // odpowiedzi API nigdy nie trafiają do pamięci podręcznej
  if ((url.hostname === 'www.google.com' || url.hostname === 'www.gstatic.com') && url.pathname.startsWith('/recaptcha/')) return;   // skrypt reCAPTCHA (App Check) zawsze z sieci, nigdy z pamięci podręcznej
  if (url.hostname === 'fonts.googleapis.com' || url.hostname === 'fonts.gstatic.com') {
    event.respondWith((async () => {
      const cache = await caches.open('fonts');
      const hit = await cache.match(req);
      const net = fetch(req).then((res) => { cache.put(req, res.clone()); return res; }).catch(() => hit);
      return hit || net;
    })());
  }
});
