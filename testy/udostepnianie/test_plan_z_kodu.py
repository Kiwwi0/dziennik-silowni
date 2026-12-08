#!/usr/bin/env python3
"""Testy dodawania planu z kodu albo linku (D6: E2-15, E6-15), na sztucznych danych i sztucznym Firebase.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/udostepnianie/test_plan_z_kodu.py
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium i woła funkcje strony (shareSanitize, shareCustomPlan, ACT.shareAdd,
SHEETS.shareImp). Przypadek „link” przechodzi całą drogę ?plan=KOD → odświeżenie przed wejściem na konto → openFolder → arkusz z kodem.
Zmiana w shareSanitize, shareCustomPlan, shareAdd, SHEETS.shareImp albo w obsłudze ?plan= (SHARE_PENDING, sessionStorage) = przypadek tu.
"""
import importlib.util
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
BASE = 'https://dziennik.test/'
SZKIELET = ('<!doctype html><html lang="pl"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<style>[hidden]{display:none!important}</style></head><body>')

POMOCNIKI = r"""
window.BAR = 'Barbell_Squat'; window.CURL = 'Barbell_Curl';
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
window.cust = (id, name, extra = {}) => ({id, name, group:'Plecy', equipment:'Hantle', mode:'reps', steps:['a'], tips:[], primary:['Najszerszy grzbietu'], secondary:[], level:'', ...extra});
window.pozycja = (exId, sets = [{reps:10, kg:20}], extra = {}) => ({exId, mode:'reps', rest:90, restAfter:120, note:'', sets, ...extra});
window.kod = (items, custom = [], name = 'Od autora') => ({from:'Autor', plan:{name, items}, custom, updatedAt:1});
// podgląd jak w arkuszu (bez bazy): HTML z SHEETS.shareImp w prawdziwym DOM, żeby policzyć elementy
window.podglad = d => { const el = document.createElement('div'); el.innerHTML = SHEETS.shareImp({code:'ABCDEF', err:'', busy:false, d}); return el; };
window.dodaj = d => { store.ready = true; openSheet({type:'shareImp', code:'ABCDEF', err:'', busy:false, d}); ACT.shareAdd(); return S.plans[S.plans.length - 1]; };
"""

PRZYPADKI = []


def przypadek(nazwa):
    def reg(js):
        PRZYPADKI.append((nazwa, js))
        return js
    return reg


przypadek('E2-15a: własne ćwiczenie o zajętym id i innej treści: podgląd i plan mają nową nazwę, stare zostaje u odbiorcy')(r"""() => {
  S.custom = [cust('c_abc', 'Stare wiosłowanie')];
  const d = shareSanitize(kod([pozycja('c_abc')], [cust('c_abc', 'Nowe wiosłowanie')]));
  ok(podglad(d).textContent.includes('Nowe wiosłowanie') && !podglad(d).textContent.includes('Stare wiosłowanie'), 'podgląd: nowa nazwa');
  const p = dodaj(d), id = p.items[0].exId;
  eq(getEx(id).name, 'Nowe wiosłowanie', 'plan po dodaniu pokazuje nazwę z podglądu');
  ok(id !== 'c_abc' && /^c_[a-z0-9]{1,30}$/.test(id), 'nowe id: ' + id);
  eq(S.custom.map(c => c.name).sort(), ['Nowe wiosłowanie', 'Stare wiosłowanie'], 'stare ćwiczenie nietknięte, nowe dopisane');
  eq(getEx('c_abc').name, 'Stare wiosłowanie', 'stare id wskazuje stare ćwiczenie');
  // ten sam kod drugi raz: nie powielamy ćwiczenia (jest już identyczne pod nowym id)
  const p2 = dodaj(shareSanitize(kod([pozycja('c_abc')], [cust('c_abc', 'Nowe wiosłowanie')])));
  eq(S.custom.length, 2, 'drugie dodanie nie powiela ćwiczenia'); eq(p2.items[0].exId, id, 'plan wskazuje to samo nowe ćwiczenie');
}""")

przypadek('E2-15a: identyczne ćwiczenie nie jest powielane, brak u odbiorcy – dopisane z własnym id')(r"""() => {
  S.custom = [cust('c_abc', 'To samo')];
  const p = dodaj(shareSanitize(kod([pozycja('c_abc'), pozycja('c_new')], [cust('c_abc', 'To samo'), cust('c_new', 'Całkiem nowe')])));
  eq(p.items.map(i => i.exId), ['c_abc', 'c_new'], 'id bez zmian');
  eq(S.custom.map(c => c.id), ['c_abc', 'c_new'], 'jedno dopisane, jedno nie');
  ok(podglad(shareSanitize(kod([pozycja('c_abc')], [cust('c_abc', 'To samo')]))).textContent.indexOf('własne ćwiczenia') < 0, 'podgląd nie obiecuje dodania identycznego');
}""")

przypadek('E2-15b: pozycje bez serii i z nieznanym ćwiczeniem są pomijane, podgląd mówi ile')(r"""() => {
  S.custom = [cust('c_own', 'Moje własne')];
  const raw = kod([pozycja(BAR), pozycja(CURL, []), pozycja('Nie_ma_takiego'), pozycja('c_own'), pozycja('c_x', [{reps:8}])], [cust('c_x', 'Z kodu')]);
  const d = shareSanitize(raw);
  eq(d.items.map(i => i.exId), [BAR, 'c_x'], 'zostają znane z serią (c_own nie dołączono do kodu, więc odpada)'); eq(d.skipped, 3, 'pominięte');
  ok(podglad(d).textContent.includes('Pominąłem 3 pozycje'), 'podgląd: ' + podglad(d).textContent);
  const p = dodaj(d);
  eq(p.items.length, 2, 'w planie 2 pozycje'); ok(p.items.every(i => i.sets.length && !getEx(i.exId).missing), 'brak „Usuniętego ćwiczenia” i pustych serii');
  eq(shareSanitize(kod([pozycja(BAR)])).skipped, 0, 'nic nie pominięto');
  eq(shareSanitize(kod([pozycja(BAR, []), pozycja('Nie_ma')])), null, 'same złe pozycje = plan pusty');
  ok(!podglad(shareSanitize(kod([pozycja(BAR)]))).textContent.includes('Pominąłem'), 'bez pominiętych bez uwagi');
}""")

przypadek('E2-15b: superseria zamyka się wokół pominiętej pozycji, końcowa pozycja nie zostaje z ssNext')(r"""() => {
  const ss = (...ex) => ex.map(([id, ssn, bad]) => pozycja(bad ? 'Nie_ma' : id, [{reps:10}], {ssNext:ssn}));
  let d = shareSanitize(kod(ss([BAR, true], ['x', true, true], [CURL, false])));
  eq(d.items.map(i => !!i.ssNext), [true, false], 'a→(pominięta)→c: a zostaje w superserii z c');
  d = shareSanitize(kod(ss([BAR, true], ['x', false, true], [CURL, false])));
  eq(d.items.map(i => !!i.ssNext), [false, false], 'pominięta była końcem grupy: a nie łączy się z c');
  d = shareSanitize(kod(ss([BAR, false], ['x', true, true], [CURL, false])));
  eq(d.items.map(i => !!i.ssNext), [false, false], 'a bez superserii nie wchodzi w superserię');
  d = shareSanitize(kod(ss([BAR, false], [CURL, true], ['x', false, true])));
  eq(d.items.map(i => !!i.ssNext), [false, false], 'ostatnia po pominięciu nie ma ssNext');
}""")

przypadek('wrogi plan: znaczniki HTML w nazwach i identyfikatorach nie trafiają do strony ani do danych')(r"""() => {
  const h = '<img src=x onerror="window.__xss=1">';
  const raw = {from:h, plan:{name:h, items:[
      pozycja(h), pozycja('c_a"><b>', [{reps:5}]), pozycja('c_ok', [{reps:5}], {note:h}), pozycja(BAR, [{reps:h, kg:h}])],},
    custom:[cust('c_ok', h, {group:h, equipment:h, steps:[h], tips:[h], primary:[h], secondary:[h]}), cust('c_bad"><i>', 'x'), cust('c_ok', 'drugi o tym samym id')]};
  const d = shareSanitize(raw);
  eq(d.items.map(i => i.exId), ['c_ok', BAR], 'pozycje z identyfikatorem ze znacznikami odpadły');
  eq(d.custom.length, 1, 'jedno poprawne własne ćwiczenie, drugie o tym samym id i zły id odpadły');
  const el = podglad(d);
  eq([el.querySelectorAll('img').length, el.querySelectorAll('i').length, el.querySelectorAll('b').length], [0, 0, 1], 'w podglądzie nie ma elementów ze znaczników (jedyne <b> to tytuł planu)');
  ok(el.textContent.includes(h), 'tekst widoczny jako tekst');
  const p = dodaj(d); eq(window.__xss, undefined, 'nic się nie wykonało');
  eq(document.querySelectorAll('#sheet img, #view img[src="x"]').length, 0, 'po dodaniu też nie ma obrazka');
  eq(p.items.map(i => i.sets.every(s => Number.isFinite(s.reps ?? s.sec))), [true, true], 'serie to liczby');
}""")


def wczytaj_sztuczny_firebase():
    spec = importlib.util.spec_from_file_location('dymny_lib', REPO / 'testy' / 'dymny' / 'dymny.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.SZTUCZNY_FIREBASE


def przejscie_link(page, body, fb):
    """?plan=KOD → kod zdjęty z adresu i zapisany w sessionStorage → odświeżenie przed wejściem na konto → wejście na konto → arkusz z kodem → zamknięcie czyści."""
    page.goto(BASE + '?plan=k7p-2qx', wait_until='load')
    assert page.evaluate('() => location.search') == '', 'kod zdjęty z adresu'
    assert page.evaluate("() => sessionStorage.getItem('dz.sharePending')") == 'K7P2QX', 'kod w sessionStorage'
    page.goto(BASE, wait_until='load')   # odświeżenie przed podaniem PIN-u (adres już bez kodu)
    assert page.evaluate('() => SHARE_PENDING') == 'K7P2QX', 'po odświeżeniu kod jest w pamięci strony'
    assert page.evaluate('() => !sheets.some(x => x.type === "shareImp")'), 'przed wejściem na konto arkusza jeszcze nie ma'
    page.evaluate('() => {' + POMOCNIKI + '}')
    page.evaluate(fb)
    page.evaluate("""() => {
      const d = {from:'Autor', plan:{name:'Z linku', items:[{exId:'Barbell_Squat', mode:'reps', rest:90, restAfter:120, note:'', sets:[{reps:8, kg:60}]}]}, custom:[]};
      FB.getDoc = async () => ({exists:() => true, data:() => d});
      FB.db = {fake:true};
      openFolder({id:'konto1', name:'Test'});
    }""")
    page.wait_for_function('() => topSheet() && topSheet().type === "shareImp" && topSheet().d', timeout=5000)
    assert page.evaluate('() => topSheet().code') == 'K7P2QX', 'arkusz z kodem z linku'
    assert page.evaluate('() => topSheet().d.name') == 'Z linku', 'podgląd wczytany'
    assert page.evaluate("() => sessionStorage.getItem('dz.sharePending')") == 'K7P2QX', 'kod zostaje, dopóki arkusz otwarty (odświeżenie go nie gubi)'
    page.evaluate('() => ACT.closeSheet()')
    assert page.evaluate("() => sessionStorage.getItem('dz.sharePending')") is None, 'po zamknięciu arkusza kod jest zdjęty'
    page.goto(BASE, wait_until='load')
    assert page.evaluate('() => SHARE_PENDING') is None, 'po zamknięciu i odświeżeniu kodu już nie ma'


def przejscie_dodanie(page, body, fb):
    """Kod użyty (Dodaj do moich planów) też czyści sessionStorage."""
    page.goto(BASE + '?plan=K7P2QX', wait_until='load')
    page.evaluate('() => {' + POMOCNIKI + '}')
    page.evaluate(fb)
    page.evaluate("""() => {
      const d = {from:'Autor', plan:{name:'Z linku', items:[{exId:'Barbell_Squat', mode:'reps', rest:90, restAfter:120, note:'', sets:[{reps:8, kg:60}]}]}, custom:[]};
      FB.getDoc = async () => ({exists:() => true, data:() => d}); FB.db = {fake:true}; openFolder({id:'konto1', name:'Test'});
    }""")
    page.wait_for_function('() => topSheet() && topSheet().type === "shareImp" && topSheet().d', timeout=5000)
    assert page.evaluate("() => sessionStorage.getItem('dz.sharePending')") == 'K7P2QX', 'przed dodaniem kod jest w sessionStorage'
    page.evaluate('() => { store.ready = true; ACT.shareAdd(); }')
    assert page.evaluate("() => sessionStorage.getItem('dz.sharePending')") is None, 'po dodaniu planu kod jest zdjęty'
    assert page.evaluate('() => S.plans.some(p => p.name === "Z linku")'), 'plan dodany'


LINKI = [('link: ?plan=KOD, odświeżenie przed wejściem na konto, wejście na konto, zamknięcie arkusza', przejscie_link),
         ('link: po „Dodaj do moich planów” kod znika z sessionStorage', przejscie_dodanie)]


def trasa(body):
    return lambda route: route.fulfill(status=200, content_type='text/html', body=body) if route.request.url.split('?')[0] == BASE else route.abort()


def main():
    plik = REPO / 'zrodla' / 'dist' / 'index.html'
    if not plik.exists():
        print('Brak zrodla/dist/index.html – najpierw: python3 -I zrodla/build.py')
        return 1
    body = SZKIELET + plik.read_text(encoding='utf-8')
    fb = wczytaj_sztuczny_firebase()
    opcje = {'args': ['--no-sandbox']}
    chrome = os.environ.get('DZIENNIK_CHROME') or ('/usr/bin/google-chrome' if not os.environ.get('CI') and Path('/usr/bin/google-chrome').exists() else None)
    if chrome:
        opcje['executable_path'] = chrome
    bledy = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**opcje)

        def uruchom(nazwa, krok):
            nonlocal bledy
            ctx = browser.new_context(locale='pl-PL', viewport={'width': 390, 'height': 844})
            page = ctx.new_page()
            strona = []
            page.on('pageerror', lambda e: strona.append(str(e)))
            page.route('**/*', trasa(body))
            try:
                krok(page)
                assert not strona, f'błąd strony: {strona}'
                print('  ok    ' + nazwa)
            except Exception as e:  # noqa: BLE001 – każdy błąd przypadku liczymy i idziemy dalej
                bledy += 1
                print('  BŁĄD  ' + nazwa + '\n        ' + str(e).splitlines()[0][:300])
            finally:
                ctx.close()

        def logika(js):
            def krok(page):
                page.goto(BASE, wait_until='load')
                page.evaluate('() => {' + POMOCNIKI + '}')
                page.evaluate(js)
            return krok

        for nazwa, js in PRZYPADKI:
            uruchom(nazwa, logika(js))
        for nazwa, f in LINKI:
            uruchom(nazwa, lambda page, f=f: f(page, body, fb))
        browser.close()
    print(f'Przypadki: {len(PRZYPADKI) + len(LINKI)}, błędne: {bledy}')
    return 1 if bledy else 0


if __name__ == '__main__':
    sys.exit(main())
