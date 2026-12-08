"""Wspólny silnik testów logiki (E3): ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium i woła funkcje strony
bezpośrednio na sztucznych danych – bez klikania po ekranach i bez Firebase. Funkcje są brane ze strony, nie kopiowane do testów,
więc testy działają tak samo przy każdym układzie źródeł (monolit app.html albo podział na pliki: liczy się to, co zbuduje build.py).

Każdy przypadek zaczyna od świeżej karty i pustego localStorage. Przypadek to funkcja JS (async dozwolone), która rzuca wyjątek przy błędzie;
pomocnicze `eq(a, b, opis)` i `ok(warunek, opis)` są w stronie. Znany błąd aplikacji (nie naprawiamy go w E3): przypadek z `znany='opis'` –
test ma go pokazywać (musi nie przejść); gdy błąd zostanie naprawiony, przypadek zaczyna „przechodzić” i silnik zgłasza, że trzeba zdjąć oznaczenie.
Zasada: poprawka błędu zaczyna się od testu, który go pokazuje.
"""
import argparse
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
BASE = 'https://dziennik.test/'
SZKIELET = ('<!doctype html><html lang="pl"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<style>[hidden]{display:none!important}</style></head><body>')

# Pomocniki dostępne w każdym przypadku (window.*). Dane sztuczne: dzień n = n dni od 5.01.2026, godz. 17 UTC.
POMOCNIKI = r"""
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
window.blisko = (a, b, co, tol = 1e-6) => { if (!(Math.abs(a - b) <= tol)) throw new Error(`${co}: jest ${a}, ma być ${b}`); };
window.rzuca = (f, co) => { try { f(); } catch { return; } throw new Error(co + ': miało rzucić wyjątek'); };
window.day = n => new Date(Date.UTC(2026, 0, 5) + n * 864e5 + 36e5 * 17).toISOString();
window.E = (exId, ...sets) => ({exId, name:exId, mode:'reps', n:sets.length, sets:sets.map(([kg, reps]) => ({kg, reps}))});
window.T = (exId, ...sec) => ({exId, name:exId, mode:'time', sets:sec.map(s => ({sec:s, kg:null}))});
window.sess = (id, d, ...ex) => ({id, date:day(d), dur:600, planId:'P', planName:'P', dayId:'P', dayName:'P', ex});
window.poz = (exId, n = 3, reps = 10) => ({...newItem(exId), sets:Array.from({length:n}, () => ({reps, kg:null}))});
"""


class Zestaw:
    def __init__(self, nazwa):
        self.nazwa = nazwa
        self.przypadki = []   # (nazwa, js, znany, znany_tekst)
        self.dynamiczne = []  # funkcje (page) -> [(nazwa, js)]
        self.pomocniki = ''

    def przypadek(self, nazwa, znany=None, znany_tekst=None):
        # znany_tekst: fragment komunikatu wyjątku, który ma się pojawić; inny wyjątek = BŁĄD, nie ZNANY
        def reg(js):
            self.przypadki.append((nazwa, js, znany, znany_tekst))
            return js
        return reg


def uruchom(zestawy, argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--filtr', default='', help='tylko przypadki, których nazwa zawiera ten tekst')
    ap.add_argument('--lista', action='store_true', help='wypisz nazwy przypadków i nie uruchamiaj')
    a = ap.parse_args(argv)
    plik = REPO / 'zrodla' / 'dist' / 'index.html'
    if not plik.exists():
        print('Brak zrodla/dist/index.html – najpierw: python3 -I zrodla/build.py')
        return 1
    body = SZKIELET + plik.read_text(encoding='utf-8')
    opcje = {'args': ['--no-sandbox']}
    chrome = os.environ.get('DZIENNIK_CHROME') or ('/usr/bin/google-chrome' if not os.environ.get('CI') and Path('/usr/bin/google-chrome').exists() else None)
    if chrome:
        opcje['executable_path'] = chrome
    bledy = znane = 0
    wszystkie = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**opcje)

        def nowa_karta(pomocniki):
            ctx = browser.new_context(locale='pl-PL', viewport={'width': 390, 'height': 844})
            page = ctx.new_page()
            bledy_strony = []
            page.on('pageerror', lambda e: bledy_strony.append(str(e)))
            page.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html', body=body) if route.request.url == BASE else route.abort())
            page.goto(BASE, wait_until='load')
            page.evaluate('() => {' + POMOCNIKI + pomocniki + '}')
            return ctx, page, bledy_strony

        for z in zestawy:
            lista = list(z.przypadki)
            if z.dynamiczne:
                ctx, page, _ = nowa_karta(z.pomocniki)
                for f in z.dynamiczne:
                    lista += [(n, js, None, None) for n, js in f(page)]
                ctx.close()
            for nazwa, js, znany, znany_tekst in lista:
                if a.filtr and a.filtr not in nazwa:
                    continue
                wszystkie.append(nazwa)
                if a.lista:
                    print(nazwa)
                    continue
                ctx, page, bledy_strony = nowa_karta(z.pomocniki)
                try:
                    page.evaluate(js)
                    assert not bledy_strony, f'błąd strony: {bledy_strony}'
                    if znany:
                        bledy += 1
                        print('  BŁĄD  ' + nazwa + '\n        przypadek oznaczony jako znany błąd przeszedł – błąd naprawiony? Zdejmij oznaczenie (znany=…): ' + znany)
                    else:
                        print('  ok    ' + nazwa)
                except Exception as e:  # noqa: BLE001 – każdy błąd przypadku liczymy i idziemy dalej
                    opis = str(e).splitlines()[0][:600]
                    if znany and (not znany_tekst or znany_tekst in str(e)):
                        znane += 1
                        print('  ZNANY ' + nazwa + '\n        znany błąd: ' + znany + '\n        ' + opis)
                    else:
                        bledy += 1
                        print('  BŁĄD  ' + nazwa + '\n        ' + opis)
                finally:
                    ctx.close()
        browser.close()
    if not a.lista:
        print(f'Przypadki: {len(wszystkie)}, błędne: {bledy}, znane błędy: {znane}')
    return 1 if bledy else 0


def main(*zestawy):
    sys.exit(uruchom(zestawy))
