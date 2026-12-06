"""Buduje samodzielną wersję webową (bez claude.ai) do katalogu web/ w repozytorium.

Zapis danych: localStorage tej przeglądarki. Praca offline: service worker.
Instalacja na ekranie telefonu: manifest + ikony.

Użycie: python3 -I build_web.py <katalog repozytorium>
"""
import hashlib, json, os, shutil, sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)   # przy `python3 -I` katalog skryptu nie jest w ścieżce importu
import budowanie
REPO = sys.argv[1]
OUT = os.path.join(REPO, 'web')
os.makedirs(OUT, exist_ok=True)

tpl = budowanie.zloz_szablon(HERE)
# obracany manekin 3D: skrypt i model z numerem wersji w adresie (telefon nie użyje starej kopii)
shutil.copy(os.path.join(HERE, 'src', 'miesnie3d.js'), os.path.join(OUT, 'miesnie3d.js'))
_h = lambda f: hashlib.sha1(open(f, 'rb').read()).hexdigest()[:10]
_glb = os.path.join(OUT, 'models', 'miesnie.glb')
if os.path.exists(_glb):
    m3d = {'js': './miesnie3d.js?v=' + _h(os.path.join(OUT, 'miesnie3d.js')), 'glb': './models/miesnie.glb?v=' + _h(_glb)}
    assert tpl.count('/*__M3D__*/null') == 1
    tpl = tpl.replace('/*__M3D__*/null', json.dumps(m3d))
    print('3D:', m3d)
tpl = tpl.replace('__EXERCISES_JSON__', budowanie.exercises_json(HERE))
assert tpl.count('__FOODS_JSON__') == 1
tpl = tpl.replace('__FOODS_JSON__', budowanie.foods_json(HERE))
cfg_path = os.path.join(REPO, 'firebase-config.json')
if os.path.exists(cfg_path):
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    assert tpl.count('/*__FIREBASE_CONFIG__*/null') == 1
    tpl = tpl.replace('/*__FIREBASE_CONFIG__*/null', json.dumps(cfg, separators=(',', ':')))
    print('Firebase:', cfg.get('projectId'))
else:
    print('Firebase: brak konfiguracji, tryb lokalny')

def rep(old, new):
    global tpl
    assert tpl.count(old) == 1, old[:60]
    tpl = tpl.replace(old, new)

# Teksty pasujące do wersji bez konta claude.ai
rep("'Plany i historia zapisują się tylko w tej przeglądarce. Zrób kopię zapasową poniżej.'",
    "'Plany i historia zapisują się w tej przeglądarce, na tym urządzeniu. Nie czyść danych witryny i co jakiś czas zrób kopię zapasową poniżej.'")
rep('<meta name="claude:viewport-fit-sides" content="cover">\n', '')

split = tpl.index('</style>') + len('</style>')
head_part, body_part = tpl[:split], tpl[split:]

# Zdjęcia ćwiczeń zastąpiły animacje SVG wbudowane w stronę, więc katalog img/ nie jest już potrzebny.
images = []
for old in ('img', 'proba-animacji.html'):
    pth = os.path.join(OUT, old)
    if os.path.isdir(pth): shutil.rmtree(pth)
    elif os.path.exists(pth): os.remove(pth)
version = hashlib.sha1((tpl + ''.join(images)).encode('utf-8')).hexdigest()[:10]

html = f'''<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="description" content="Plan treningowy, baza ćwiczeń z opisem techniki, timer przerw i historia postępów.">
<meta name="theme-color" content="#E8EBEE" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0F1214" media="(prefers-color-scheme: dark)">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="apple-mobile-web-app-title" content="Siłownia">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" type="image/png" sizes="192x192" href="icon-192.png">
<link rel="apple-touch-icon" href="apple-touch-icon.png">
<style>:root{{color-scheme:light;padding-top:env(safe-area-inset-top);padding-bottom:env(safe-area-inset-bottom)}}body{{margin:0;font:14px system-ui}}img{{max-width:100%}}[hidden]{{display:none!important}}</style>
{head_part}
</head>
<body>
{body_part}
<script>
if ('serviceWorker' in navigator) addEventListener('load', () => {{ navigator.serviceWorker.register('./sw.js').catch(() => {{}}); }});
try {{ navigator.storage && navigator.storage.persist && navigator.storage.persist(); }} catch (e) {{}}
</script>
</body>
</html>
'''
open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(html)

manifest = {
    "name": "Dziennik siłowni",
    "short_name": "Siłownia",
    "description": "Plan treningowy, baza ćwiczeń z opisem techniki, timer przerw i historia postępów.",
    "lang": "pl",
    "start_url": "./",
    "scope": "./",
    "display": "standalone",
    "orientation": "portrait",
    "background_color": "#E8EBEE",
    "theme_color": "#1D4ED8",
    "icons": [
        {"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"},
        {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}
json.dump(manifest, open(os.path.join(OUT, 'manifest.webmanifest'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

src_icon = Image.open(os.path.join(REPO, 'DziennikSilowni', 'Assets.xcassets', 'AppIcon.appiconset', 'icon-1024.png')).convert('RGB')
for name, size in [('icon-192.png', 192), ('icon-512.png', 512), ('apple-touch-icon.png', 180)]:
    src_icon.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, name), optimize=True)

core = ['./', './index.html', './manifest.webmanifest', './icon-192.png', './icon-512.png', './apple-touch-icon.png']
sw = f'''// Pozwala korzystać z aplikacji bez internetu (np. na siłowni).
const VERSION = 'dziennik-{version}';
const NAV_WAIT_MS = 3000;   // tyle czeka otwarcie strony na sieć, gdy jest zapisana kopia
const CORE = {json.dumps(core)};
const IMAGES = {json.dumps(['./img/' + f for f in images])};

self.addEventListener('install', (event) => {{
  event.waitUntil((async () => {{
    const cache = await caches.open(VERSION);
    await cache.addAll(CORE);
    await Promise.allSettled(IMAGES.map((u) => cache.add(u)));
    await self.skipWaiting();
  }})());
}});

self.addEventListener('activate', (event) => {{
  event.waitUntil((async () => {{
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== VERSION && k !== 'fonts' && k !== 'libs').map((k) => caches.delete(k)));
    await self.clients.claim();
  }})());
}});

self.addEventListener('fetch', (event) => {{
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  const own = url.origin === self.location.origin;
  if ((own && url.pathname.includes('/lib/zxing-')) || (url.hostname === 'www.gstatic.com' && url.pathname.startsWith('/firebasejs/'))) {{
    // Biblioteki bazy danych i czytnika kodów: wersja w adresie się nie zmienia, więc wystarczy trwała pamięć „libs” (przeżywa nowe wersje strony).
    event.respondWith((async () => {{
      const cache = await caches.open('libs');
      const hit = await cache.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) cache.put(req, res.clone());
      return res;
    }})());
    return;
  }}
  if (own) {{
    if (req.mode === 'navigate') {{
      // Wyścig: sieć kontra kopia. Dobra sieć -> od razu nowa wersja. Sieć milczy ponad 3 s albo jej brak -> kopia ./index.html.
      // Spóźniona odpowiedź sieci i tak trafia do pamięci (w tle), więc następne otwarcie ma już nową wersję.
      const isHome = /\\/(index\\.html)?$/.test(url.pathname);
      const net = fetch(req).then((res) => {{
        if (res.ok && isHome) {{ const copy = res.clone(); caches.open(VERSION).then((cache) => cache.put('./index.html', copy)).catch(() => {{}}); }}
        return res;
      }});
      event.waitUntil(net.catch(() => {{}}));
      event.respondWith((async () => {{
        const cached = await caches.match('./index.html');
        if (!cached) {{
          try {{ return await net; }} catch (e) {{ return Response.error(); }}
        }}
        let timer;
        const slow = new Promise((resolve) => {{ timer = setTimeout(() => resolve(null), NAV_WAIT_MS); }});
        const res = await Promise.race([net.catch(() => null), slow]);
        clearTimeout(timer);
        return res || cached;
      }})());
      return;
    }}
    event.respondWith((async () => {{
      const hit = await caches.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) {{ const cache = await caches.open(VERSION); cache.put(req, res.clone()); }}
      return res;
    }})());
    return;
  }}
  if (url.hostname.endsWith('openfoodfacts.org')) return;   // odpowiedzi API nigdy nie trafiają do pamięci podręcznej
  if ((url.hostname === 'www.google.com' || url.hostname === 'www.gstatic.com') && url.pathname.startsWith('/recaptcha/')) return;   // skrypt reCAPTCHA (App Check) zawsze z sieci, nigdy z pamięci podręcznej
  if (url.hostname === 'fonts.googleapis.com' || url.hostname === 'fonts.gstatic.com') {{
    event.respondWith((async () => {{
      const cache = await caches.open('fonts');
      const hit = await cache.match(req);
      const net = fetch(req).then((res) => {{ cache.put(req, res.clone()); return res; }}).catch(() => hit);
      return hit || net;
    }})());
  }}
}});
'''
open(os.path.join(OUT, 'sw.js'), 'w', encoding='utf-8').write(sw)
print('web/ ok, wersja', version, '| index.html', os.path.getsize(os.path.join(OUT, 'index.html')), 'B')
