#!/usr/bin/env python3
"""Test trwałej pamięci modelu 3D (zlecenie D7, E6-01): prawdziwy service worker ze strony web/ (budowanej `python3 -I zrodla/build_web.py .`), serwer lokalny,
Chromium z programowym WebGL. Sprawdza, że model (models/), biblioteki three.js (lib/) i miesnie3d.js:
  1) po pierwszym otwarciu karty ćwiczenia trafiają do pamięci „assets” (jedno pobranie z serwera),
  2) przeżywają dwa kolejne „wdrożenia” strony (zmieniona wersja service workera: pamięć wersji jest kasowana, „assets” zostaje) bez ponownego pobierania,
  3) wystarczają do otwarcia modelu na karcie ćwiczenia, gdy serwer przestał odpowiadać (tryb offline),
  4) zmiana wersji w adresie (?v=) zapisuje nowy plik i dopiero wtedy kasuje stary.
Prawdziwej sieci komórkowej ani prawdziwego Firebase ten test NIE sprawdza (wszystko spoza 127.0.0.1 jest odcięte).

Użycie (z katalogu repozytorium, po build_web): python3 testy/offline/model3d.py"""
import functools, http.server, os, re, shutil, socketserver, sys, tempfile, threading, time
from playwright.sync_api import sync_playwright

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
PORT = 8613
URL = f'http://127.0.0.1:{PORT}/'


class Stan:
    wersja = 1
    trafienia = {}
    glb_v = None   # gdy ustawione: serwer udaje, że strona zna inną wersję modelu (wymusza zmianę ?v w adresie)


class Obsluga(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache'); super().end_headers()
    def do_GET(self):
        sciezka = self.path.split('?')[0]
        Stan.trafienia[sciezka] = Stan.trafienia.get(sciezka, 0) + 1
        if sciezka == '/sw.js':   # każde „wdrożenie” = inna nazwa pamięci wersji w service workerze
            t = open(os.path.join(self.directory, 'sw.js'), encoding='utf-8').read()
            t = re.sub(r"const VERSION = 'dziennik-[^']*';", f"const VERSION = 'dziennik-test{Stan.wersja}';", t, count=1)
            b = t.encode('utf-8')
            self.send_response(200); self.send_header('Content-Type', 'text/javascript'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b); return
        return super().do_GET()


def main():
    web = os.path.join(REPO, 'web')
    if not os.path.exists(os.path.join(web, 'sw.js')):
        print('Brak web/sw.js – najpierw: python3 -I zrodla/build_web.py .'); return 1
    kat = tempfile.mkdtemp(prefix='dz-model-')
    shutil.copytree(web, os.path.join(kat, 'w'))
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', PORT), functools.partial(Obsluga, directory=os.path.join(kat, 'w'))); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    bledy = []
    def ok(v, co):
        if not v: bledy.append(co); print('  BŁĄD  ' + co)
        else: print('  ok    ' + co)
    opcje = {'args': ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']}
    chrome = os.environ.get('DZIENNIK_CHROME') or ('/usr/bin/google-chrome' if not os.environ.get('CI') and os.path.exists('/usr/bin/google-chrome') else None)
    if chrome: opcje['executable_path'] = chrome
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch(**opcje)
            ctx = br.new_context(viewport={'width': 390, 'height': 844}, locale='pl-PL', has_touch=True)
            ctx.route(lambda u: not re.match(r'^https?://(localhost|127\.0\.0\.1)[:/]', u), lambda r: r.abort())   # hermetycznie: poza localhostem nic
            page = ctx.new_page(); bl = []
            page.on('pageerror', lambda e: bl.append(str(e)))
            page.goto(URL + 'index.html', wait_until='load')
            page.evaluate("() => navigator.serviceWorker.ready.then(() => 1)")
            page.reload(wait_until='load')   # od teraz strona jest pod kontrolą service workera
            page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=15000)
            ok(page.evaluate("() => has3D"), 'WebGL dostępny (test wymaga manekina 3D)')

            def otworz_model(co):
                page.evaluate("() => { sheets.length = 0; renderSheet(); BM3.v = null; openSheet({type:'ex', id:'Barbell_Squat'}); }")
                page.wait_for_timeout(500)
                page.tap('#sheet .bm3d-load', position={'x': 170, 'y': 40})
                try:
                    page.wait_for_function("() => !!BM3.v && document.querySelector('#sheet .bm3d-msg').hidden", timeout=40000); return True
                except Exception:
                    return False
            ok(otworz_model('online'), 'karta ćwiczenia otwiera model 3D (internet jest)')
            glb = [p for p in Stan.trafienia if p.endswith('/miesnie.glb')][0]
            ok(Stan.trafienia[glb] == 1, f'model pobrany z serwera raz ({Stan.trafienia[glb]})')
            klucze = lambda: page.evaluate("async () => (await (await caches.open('assets')).keys()).map(r => new URL(r.url).pathname + new URL(r.url).search).sort()")
            k = klucze()
            ok(any(x.startswith('/models/miesnie.glb?v=') for x in k) and any(x.startswith('/lib/three.module.min.js?v=') for x in k) and any(x.startswith('/miesnie3d.js?v=') for x in k),
               f'pamięć „assets” ma model, three.js i miesnie3d.js: {k}')
            sw0 = page.evaluate("async () => (await caches.keys()).sort()")
            ok('dziennik-test1' in sw0 and 'assets' in sw0, f'pamięci przed wdrożeniami: {sw0}')
            page.evaluate("async () => { const c = await caches.open('assets'); await c.put(new Request(location.origin + '/lib/stary-plik.js?v=abc'), new Response('x')); }")
            # dwa kolejne „wdrożenia”
            for n in (2, 3):
                Stan.wersja = n
                page.evaluate("async () => { const r = await navigator.serviceWorker.getRegistration(); await r.update(); }")
                t0 = time.time()
                while time.time() - t0 < 20:
                    nazwy = page.evaluate("async () => (await caches.keys())")
                    if f'dziennik-test{n}' in nazwy and f'dziennik-test{n - 1}' not in nazwy: break
                    time.sleep(.3)
            sw1 = page.evaluate("async () => (await caches.keys()).sort()")
            ok('dziennik-test3' in sw1 and 'dziennik-test1' not in sw1 and 'dziennik-test2' not in sw1 and 'assets' in sw1, f'pamięć wersji wymieniona, „assets” zostaje: {sw1}')
            ok(klucze() == k, 'pliki w „assets” te same po dwóch wdrożeniach (plik spoza wdrożenia, np. lib/stary-plik.js, zniknął)')
            page.reload(wait_until='load'); page.wait_for_function("() => !!navigator.serviceWorker.controller")
            ok(otworz_model('po wdrożeniach'), 'po dwóch wdrożeniach karta otwiera model')
            ok(Stan.trafienia[glb] == 1, f'model NIE pobrany ponownie po wdrożeniach ({Stan.trafienia[glb]})')
            ok(Stan.trafienia.get('/lib/three.module.min.js', 0) == 1, 'three.js nie pobrany ponownie')
            # tryb offline: serwer przestaje odpowiadać
            srv.shutdown(); srv.server_close()
            ctx.set_offline(True)
            page.reload(wait_until='domcontentloaded')
            page.wait_for_function("() => typeof openSheet === 'function'", timeout=15000)
            ok(otworz_model('offline'), 'OFFLINE: karta ćwiczenia otwiera model 3D z pamięci')
            ok(not bl, f'brak błędów strony: {bl}')
            # zmiana wersji w adresie: nowy plik zapisany, stary skasowany dopiero potem (serwer musi działać)
            ctx.set_offline(False)
            srv2 = socketserver.ThreadingTCPServer(('127.0.0.1', PORT), functools.partial(Obsluga, directory=os.path.join(kat, 'w'))); srv2.daemon_threads = True
            threading.Thread(target=srv2.serve_forever, daemon=True).start()
            r = page.evaluate("""async () => {
              const c = await caches.open('assets'), pre = async () => (await c.keys()).filter(k => /miesnie\\.glb/.test(k.url)).map(k => new URL(k.url).search).sort();
              const a = await pre();
              await fetch('./models/miesnie.glb?v=nowa123'); await new Promise(x => setTimeout(x, 1500));
              return {a, b:await pre()};
            }""")
            ok(r['b'] == ['?v=nowa123'] and len(r['a']) == 1 and r['a'][0] != '?v=nowa123', f'nowa wersja w adresie wypiera starą po zapisaniu: {r}')
            srv2.shutdown(); srv2.server_close()
            br.close()
    finally:
        shutil.rmtree(kat, ignore_errors=True)
    print(f'Kontrole: błędne: {len(bledy)}')
    return 1 if bledy else 0


if __name__ == '__main__':
    sys.exit(main())
