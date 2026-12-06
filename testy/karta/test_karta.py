#!/usr/bin/env python3
"""Testy karty ćwiczenia (D5), na sztucznych danych.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/karta/test_karta.py
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium z włączonym manekinem 3D (pliki z web/: miesnie3d.js,
lib/, models/; WebGL programowy). YouTube jest sztuczny: skrypt iframe_api zastępuje atrapa, która tylko zapisuje wywołania.
Nic nie wychodzi do sieci. Każdy przypadek zaczyna od świeżej strony i pustego localStorage.
"""
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
BASE = 'https://dziennik.test/'
SZKIELET = ('<!doctype html><html lang="pl"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<style>[hidden]{display:none!important}</style></head><body>')
M3D = '{"js":"./miesnie3d.js","glb":"./models/miesnie.glb"}'
TYPY = {'.js': 'text/javascript', '.glb': 'model/gltf-binary'}

ATRAPA_YT = r"""
window.__yt = {players:0, calls:[]};
window.YT = {Player: function(el, o){
  __yt.players++; __yt.video = o.videoId; __yt.vars = o.playerVars;
  let st = -1;
  const zmiana = v => { st = v; o.events.onStateChange({data:v}); };
  this.playVideo = () => { __yt.calls.push('play'); zmiana(1); };
  this.pauseVideo = () => { __yt.calls.push('pause'); zmiana(2); };
  this.mute = this.unMute = this.seekTo = this.destroy = () => {};
  this.setPlaybackRate = r => __yt.calls.push('tempo ' + r);
  this.getDuration = () => 30; this.getCurrentTime = () => 1; this.getPlayerState = () => st;
  setTimeout(() => o.events.onReady(), 50);
}};
window.onYouTubeIframeAPIReady();
"""

POMOCNIKI = r"""
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
window.poz = (exId, n) => ({...newItem(exId), sets:Array.from({length:n}, () => ({reps:10, kg:null}))});
window.arkusz = () => document.querySelector('#sheet');
window.napis = el => (el ? el.textContent : '').replace(/\s+/g, ' ').trim();
"""

PRZYPADKI = []


def przypadek(nazwa, **opcje):
    """Przypadek: funkcja Pythona fn(page, zapytania) albo tekst JS (wykonywany w stronie)."""
    def reg(fn):
        PRZYPADKI.append((nazwa, fn, opcje))
        return fn
    return reg


def yt(zapytania):
    return [u for u in zapytania if any(h in u.split('/')[2] for h in ('youtube.com', 'youtube-nocookie.com', 'googlevideo.com'))]


def model(zapytania):
    return [u for u in zapytania if any(n in u for n in ('miesnie.glb', 'miesnie3d.js', 'three.module', 'GLTFLoader'))]


def czekaj(page, warunek, co, ms=15000):
    try:
        page.wait_for_function(warunek, timeout=ms)
    except Exception:  # noqa: BLE001
        raise AssertionError('nie doczekano się: ' + co)


def otworz(page, ex, wiecej=''):
    page.evaluate(f"() => openSheet({{type:'ex', id:'{ex}'{wiecej}}})")
    page.wait_for_timeout(900)   # czas na obserwator widoczności i ewentualne (niechciane) zapytania


MODEL_GOTOWY = "() => !!BM3.v && document.querySelector('#sheet .bm3d-msg, #view .bm3d-msg').hidden"


# ---------- E6-02: lekka karta ----------
@przypadek('E6-02-1: otwarcie karty (375 i 390 px): jest miniatura, zero zapytań do YouTube i o model 3D')
def _(page, zap):
    assert page.evaluate('() => has3D'), 'test wymaga WebGL (manekin 3D)'
    for w, h in ((375, 812), (390, 844), (375, 635)):
        page.set_viewport_size({'width': w, 'height': h})
        for ex in ('Barbell_Squat', 'Plank', 'Barbell_Bench_Press_-_Medium_Grip'):
            otworz(page, ex)
            assert page.locator('#sheet [data-yt] .yt-ph').count() == 1, 'brak miniatury ' + ex
            assert not yt(zap), f'{w}x{h} {ex}: zapytania do YouTube po samym otwarciu: {yt(zap)}'
            assert not model(zap), f'{w}x{h} {ex}: zapytania o model po samym otwarciu: {model(zap)}'
            assert page.evaluate('() => !window.YT && !BM3.v'), 'odtwarzacz albo model wystartował'
            page.evaluate('() => { sheets.length = 0; renderSheet(); }')


@przypadek('E6-02-2: stuknięcie w miniaturę włącza film (także przy ograniczonym ruchu); suwak i tempo działają po starcie', reduced_motion='reduce')
def _(page, zap):
    otworz(page, 'Barbell_Squat')
    assert page.evaluate("() => arkusz().querySelector('[data-yt] input[type=range]').disabled"), 'suwak przed startem ma być nieaktywny'
    page.tap('#sheet .yt-shield')
    czekaj(page, "() => window.__yt && __yt.calls.includes('play')", 'start filmu po stuknięciu')
    assert any('youtube.com/iframe_api' in u for u in zap), 'brak zapytania o odtwarzacz'
    assert page.evaluate("() => __yt.players") == 1
    page.evaluate("""() => { const f = arkusz().querySelector('[data-yt]'); ok(f.classList.contains('on'), 'miniatura zostaje');
      eq([...f.querySelectorAll('[disabled]')].length, 0, 'przyciski i suwak aktywne'); }""")
    page.tap('#sheet [data-act="ytRate"][data-r="0.5"]')
    page.tap('#sheet .yt-shield')
    assert page.evaluate("() => __yt.calls.slice(-2)") == ['tempo 0.5', 'pause'], page.evaluate("() => __yt.calls")
    assert page.evaluate("() => __yt.players") == 1, 'drugi odtwarzacz'
    assert not model(zap), 'film nie powinien ładować modelu'


@przypadek('E6-02-3: przycisk „Odtwórz” pod filmem też włącza film; nowo otwarta karta znów czeka na stuknięcie')
def _(page, zap):
    otworz(page, 'Plank')
    page.tap('#sheet .anim-ctl [data-act="ytToggle"]')
    czekaj(page, "() => window.__yt && __yt.calls.includes('play')", 'start filmu z przycisku')
    page.evaluate('() => { sheets.length = 0; renderSheet(); }')
    otworz(page, 'Barbell_Squat')
    assert page.evaluate("() => __yt.players") == 1, 'film wystartował sam po otwarciu drugiej karty'


@przypadek('E6-02-4: stuknięcie w manekina ładuje model 3D')
def _(page, zap):
    otworz(page, 'Barbell_Squat')
    assert not model(zap)
    page.tap('#sheet .bm3d-load', position={'x': 170, 'y': 40})
    czekaj(page, MODEL_GOTOWY, 'model po stuknięciu', 40000)
    assert any('miesnie.glb' in u for u in zap), 'brak zapytania o plik modelu'
    assert page.locator('#sheet .bm3d-load').count() == 0
    assert not yt(zap), 'manekin nie powinien ładować YouTube'


@przypadek('E6-02-5: model ładuje się sam, gdy jego miejsce jest widoczne po przewinięciu')
def _(page, zap):
    otworz(page, 'Barbell_Squat')
    assert not model(zap)
    page.evaluate("() => arkusz().querySelector('.bm3d-host').scrollIntoView({block:'center'})")
    czekaj(page, MODEL_GOTOWY, 'model po przewinięciu', 40000)
    assert any('miesnie.glb' in u for u in zap)


@przypadek('E6-02-6: przy wybranym widoku płaskim nic się nie ładuje; „3D” ładuje; mapa tygodnia ładuje model jak dotąd')
def _(page, zap):
    page.evaluate("() => { bmPref = '2d'; }")
    otworz(page, 'Barbell_Squat')
    page.evaluate("() => arkusz().querySelector('.bm-flat').scrollIntoView({block:'center'})")
    page.wait_for_timeout(700)
    assert not model(zap), 'widok płaski ładuje model'
    page.evaluate("() => arkusz().querySelector('[data-act=\"bmMode\"][data-m=\"3d\"]').click()")
    czekaj(page, MODEL_GOTOWY, 'model po wybraniu 3D', 40000)
    page.evaluate("""() => { sheets.length = 0; renderSheet(); location.hash = 'historia'; ui.tab = 'historia'; ui.hist = 'tydzien';
      SESS = [{id:'s', date:new Date().toISOString(), ex:[{exId:'Barbell_Squat', mode:'reps', sets:[{kg:50, reps:5}]}]}]; render(); }""")
    czekaj(page, "() => !!BM3.v && BM3.host.closest('#view') && document.querySelector('#view .bm3d-msg').hidden", 'mapa tygodnia', 40000)
    assert page.locator('#view .bm3d-load').count() == 0, 'mapa tygodnia nie powinna czekać na stuknięcie'


def main():
    plik = REPO / 'zrodla' / 'dist' / 'index.html'
    if not plik.exists():
        print('Brak zrodla/dist/index.html – najpierw: python3 -I zrodla/build.py')
        return 1
    html = plik.read_text(encoding='utf-8')
    assert html.count('/*__M3D__*/null') == 1, 'brak miejsca na manekina 3D w wersji testowej'
    body = SZKIELET + html.replace('/*__M3D__*/null', M3D) + '</body></html>'
    opcje = {'args': ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']}
    chrome = os.environ.get('DZIENNIK_CHROME') or ('/usr/bin/google-chrome' if not os.environ.get('CI') and Path('/usr/bin/google-chrome').exists() else None)
    if chrome:
        opcje['executable_path'] = chrome
    tylko = sys.argv[1] if len(sys.argv) > 1 else ''
    wybrane = [p for p in PRZYPADKI if p[0].startswith(tylko)]
    bledy = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**opcje)
        for nazwa, fn, extra in wybrane:
            ctx = browser.new_context(locale='pl-PL', viewport={'width': 375, 'height': 812}, has_touch=True, is_mobile=True, **extra)
            page = ctx.new_page()
            page.set_default_timeout(10000)
            strona, zap = [], []
            page.on('pageerror', lambda e: strona.append(str(e)))

            def trasa(route):
                url = route.request.url
                if url == BASE:
                    return route.fulfill(status=200, content_type='text/html; charset=utf-8', body=body)
                if url.startswith(('http://', 'https://')):
                    zap.append(url)
                if url.startswith(BASE):
                    f = (REPO / 'web' / url[len(BASE):].split('?')[0]).resolve()
                    if REPO / 'web' in f.parents and f.is_file() and f.suffix in TYPY:
                        return route.fulfill(status=200, content_type=TYPY[f.suffix], body=f.read_bytes())
                    return route.fulfill(status=404, body='')
                if url == 'https://www.youtube.com/iframe_api':
                    return route.fulfill(status=200, content_type='text/javascript', body=ATRAPA_YT)
                return route.abort()

            ctx.route('**/*', trasa)
            t = time.time()
            try:
                page.goto(BASE, wait_until='load')
                page.evaluate('() => {' + POMOCNIKI + '}')
                if callable(fn):
                    fn(page, zap)
                else:
                    page.evaluate(fn)
                assert not strona, f'błąd strony: {strona}'
                print(f'  ok    {nazwa} ({time.time() - t:.1f} s)')
            except Exception as e:  # noqa: BLE001 – każdy błąd przypadku liczymy i idziemy dalej
                bledy += 1
                print('  BŁĄD  ' + nazwa + '\n        ' + (str(e).splitlines() or [repr(e)])[0][:600])
            finally:
                ctx.close()
        browser.close()
    print(f'Przypadki: {len(wybrane)}, błędne: {bledy}')
    return 1 if bledy else 0


if __name__ == '__main__':
    sys.exit(main())
