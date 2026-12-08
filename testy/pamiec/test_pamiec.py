#!/usr/bin/env python3
"""Testy porządku w pamięci przeglądarki i usuwania kont (zlecenie D7: E6-05, E1-14), na sztucznych danych.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/pamiec/test_pamiec.py
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium i woła funkcje strony (LS.set, lsGc, accGone, persistDay, folderDeleteGo, watchFolders…).
Firebase jest sztuczny i tylko to, czego dotyka porządkowanie i usuwanie konta: nic nie wychodzi do sieci. Prawdziwej bazy ten test NIE sprawdza.
Każdy przypadek zaczyna od świeżej strony i pustego localStorage.
"""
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
window.DNI = 864e5;
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
window.klucze = pre => Object.keys(localStorage).filter(k => k.startsWith(pre)).sort();
// konto „na tym urządzeniu”: dane, dostęp i znaczniki; seen = ile dni temu otwierane (null = brak znacznika)
window.konto = (id, seen, extra = {}) => {
  localStorage.setItem(`dz.f.${id}.sessions`, '[{"id":"s1","date":"2026-01-01T10:00:00.000Z","ex":[]}]');
  localStorage.setItem(`dz.f.${id}.diet`, '{}'); localStorage.setItem(`dz.f.${id}.dietDays`, '{}'); localStorage.setItem(`dz.f.${id}.state`, '{"v":2}');
  localStorage.setItem(`dz.acc.${id}`, 'true'); localStorage.setItem(`dz.pinPend.${id}`, '3');
  if (seen != null) localStorage.setItem(`dz.f.${id}.seen`, String(Date.now() - seen * DNI));
  for (const [k, v] of Object.entries(extra)) localStorage.setItem(`dz.f.${id}.${k}`, JSON.stringify(v));
};
// sztuczny Firebase dla usuwania kont i listy kont
window.fakeFire = (opt = {}) => {
  const w = window.__fb = {usuniete:[], batche:0, failBatch:opt.failBatch ?? 0, failGetDocs:opt.failGetDocs ?? 0, cb:null, sesje:opt.sesje || []};
  Object.assign(FB, {
    db:{fake:true}, uid:'u1',
    doc:(db, ...p) => ({kind:'doc', path:p.join('/'), id:p[p.length - 1]}), collection:(db, ...p) => ({kind:'col', path:p.join('/')}),
    deleteDoc:ref => { w.usuniete.push(ref.path); return Promise.resolve(); },
    getDocs:async ref => { if (w.failGetDocs > 0){ w.failGetDocs--; throw new Error('sieć'); } return {docs:/\/sessions$/.test(ref.path) ? w.sesje.map(id => ({id, ref:{path:ref.path + '/' + id}})) : []}; },
    getDoc:async () => ({exists:() => false, data:() => ({})}),
    writeBatch:() => ({delete(){}, commit:async () => { w.batche++; if (w.hang) await w.hang; if (w.failBatch > 0){ w.failBatch--; throw new Error('sieć'); } }}),
    onSnapshot:(ref, cb) => { w.cb = cb; return () => {}; },
  });
  store.mode = 'fire';
};
window.migawka = (ids, cache = false) => ({docs:ids.map(([id, name]) => ({id, data:() => ({name, pin:true})})), metadata:{fromCache:cache, hasPendingWrites:false}});
"""

PRZYPADKI = []


def przypadek(nazwa):
    def reg(fn):
        PRZYPADKI.append((nazwa, fn))
        return fn
    return reg


def eq(a, b, co):
    if a != b:
        raise AssertionError(f'{co}: jest {a!r}, ma być {b!r}')


def ok(v, co):
    if not v:
        raise AssertionError(co)


def js(page, kod, *arg):
    return page.evaluate(kod, *arg) if arg else page.evaluate(kod)


@przypadek('E6-05: LS.set zwraca wynik; pełna pamięć: jeden komunikat na uruchomienie, aplikacja działa dalej (zapis treningu, render)')
def ls_pelna(page):
    r = js(page, r"""() => {
      const wyn = {};
      wyn.dobry = LS.set('dz.test', {a:1});
      const orig = Storage.prototype.setItem;
      Storage.prototype.setItem = function(){ throw new DOMException('pełna', 'QuotaExceededError'); };
      const t = $('#toast'); t.textContent = '';
      wyn.zly = LS.set('dz.test2', {a:2});
      wyn.napis = t.textContent;
      t.textContent = ''; wyn.zly2 = LS.set('dz.test3', {a:3}); wyn.napis2 = t.textContent;
      saveSession({id:'s1', date:'2026-12-05T10:00:00.000Z', dur:1, planName:'P', dayName:'P', ex:[]});
      render(); openSheet({type:'settings'});
      wyn.sesje = SESS.length; wyn.arkusz = document.querySelector('#sheet').textContent.includes('Ustawienia');
      Storage.prototype.setItem = orig;
      wyn.po = LS.set('dz.test4', 5); wyn.odczyt = LS.get('dz.test4', null);
      return wyn;
    }""")
    eq(r['dobry'], True, 'zapis udany zwraca true'); eq(r['zly'], False, 'zapis nieudany zwraca false')
    ok('Pamięć tej przeglądarki jest pełna' in r['napis'], 'komunikat o pełnej pamięci: ' + r['napis'])
    eq(r['napis2'], '', 'drugi błąd bez drugiego komunikatu'); eq(r['zly2'], False, 'drugi zapis też false')
    eq(r['sesje'], 1, 'trening w pamięci aplikacji mimo pełnej pamięci'); ok(r['arkusz'], 'Ustawienia się rysują')
    eq([r['po'], r['odczyt']], [True, 5], 'po zwolnieniu miejsca zapis znów działa')


@przypadek('E6-05: pełna pamięć zwalnia miejsce po kontach nieotwieranych od 90 dni (i tylko po nich) i zapis się udaje')
def ls_gc_przy_pelnej(page):
    r = js(page, r"""() => {
      konto('stare', 120); konto('swieze', 5);
      const orig = Storage.prototype.setItem;
      Storage.prototype.setItem = function(k, v){ if (localStorage.getItem('dz.f.stare.sessions') !== null) throw new DOMException('pełna', 'QuotaExceededError'); return orig.call(this, k, v); };
      const wynik = LS.set('dz.nowy', {a:1});
      Storage.prototype.setItem = orig;
      return {wynik, stare:klucze('dz.f.stare.'), swieze:klucze('dz.f.swieze.').length, nowy:LS.get('dz.nowy', null)};
    }""")
    eq(r['wynik'], True, 'zapis po sprzątaniu'); eq(r['stare'], [], 'dane starego konta zdjęte'); ok(r['swieze'] >= 5, 'świeże konto nietknięte'); eq(r['nowy'], {'a':1}, 'wartość zapisana')


@przypadek('E6-05: kopia lokalna dni diety na koncie w bazie tylko z okna 60 dni; w trybie lokalnym bez przycinania')
def dieta_okno(page):
    r = js(page, r"""() => {
      const dzien = n => shiftKey(dietToday(), n);
      const d = () => ({meals:{sn:[{id:'e' + Math.random().toString(36).slice(2), n:'X', g:100, k:100, b:1, w:1, t:1, o:1}]}});
      DAYS = {[dzien(0)]:d(), [dzien(-59)]:d(), [dzien(-60)]:d(), [dzien(-200)]:d(), [dzien(5)]:d()};
      store.mode = 'local'; persistDay(dzien(0), [], []);
      const lokalny = Object.keys(LS.get(lsKey('dietDays'), {})).length;
      store.mode = 'fire'; FOLDER = {id:'t1', name:'T'}; FB.db = null;   // bez bazy: persistDay tylko zapisuje lokalnie i wraca
      persistDay(dzien(0), [], []);
      const zapisane = Object.keys(LS.get(lsKey('dietDays'), {})).sort();
      return {lokalny, zapisane, oczekiwane:[dzien(-59), dzien(0), dzien(5)].sort(), wPamieci:Object.keys(DAYS).length};
    }""")
    eq(r['lokalny'], 5, 'tryb lokalny: wszystkie dni (to jedyne miejsce danych)')
    eq(r['zapisane'], r['oczekiwane'], 'baza: dni z okna 60 dni i przyszłe, starsze zdjęte z kopii lokalnej'); eq(r['wPamieci'], 5, 'pamięć aplikacji niezmieniona')


@przypadek('E6-05: konta nieotwierane od ponad 90 dni tracą lokalne dane; świeże, niewysłane i bieżące zostają; nowe dostaje znacznik; baza nietknięta')
def konta_90_dni(page):
    r = js(page, r"""() => {
      FB.deleteDoc = () => { throw new Error('baza nie może być ruszana'); }; FB.setDoc = FB.deleteDoc;
      konto('stare', 100); konto('swieze', 89); konto('zkolejka', 200, {unsent:['s9']}); konto('zkolejka2', 200, {zq:{q:{p:{p1:1}, pd:{}, c:{}, cd:{}, s:null, f:0}, kn:{}}}); konto('nowe', null); konto('biezace', 300);
      FOLDER = {id:'biezace', name:'B'};
      const n = lsGc();
      const dawno = id => localStorage.getItem(`dz.f.${id}.seen`) === null ? null : Math.round((Date.now() - +localStorage.getItem(`dz.f.${id}.seen`)) / DNI);
      return {n, stare:klucze('dz.f.stare.'), staraDostep:localStorage.getItem('dz.acc.stare'), swieze:klucze('dz.f.swieze.').length, zkolejka:klucze('dz.f.zkolejka.').length, zkolejka2:klucze('dz.f.zkolejka2.').length,
        nowe:dawno('nowe'), biezace:dawno('biezace'), nowePodRzad:lsGc()};
    }""")
    eq(r['n'], 1, 'jedno konto posprzątane'); eq(r['stare'], [], 'stare: wszystkie klucze danych zdjęte'); eq(r['staraDostep'], 'true', 'zapis dostępu zostaje (sam PIN, bez danych)')
    ok(r['swieze'] >= 5 and r['zkolejka'] >= 5 and r['zkolejka2'] >= 5, 'świeże i z niewysłanymi zmianami zostają')
    eq(r['nowe'], 0, 'konto bez znacznika dostaje „dziś” (90 dni liczymy od teraz)'); eq(r['biezace'], 0, 'bieżące konto odnowione'); eq(r['nowePodRzad'], 0, 'nic więcej do sprzątania')


@przypadek('E1-14: konto usunięte w bazie: lista kont z serwera czyści lokalne dane (bieżące i inne), konto z listy zostaje; migawka z pamięci podręcznej nic nie czyści')
def konto_usuniete(page):
    r = js(page, r"""() => {
      fakeFire(); konto('zostaje', 1); konto('zniknelo', 1); konto('bylootwarte', 1);
      localStorage.setItem('dz.delPend', JSON.stringify({zniknelo:{name:'Z', codes:['ABCDEF']}}));
      FOLDER = {id:'bylootwarte', name:'Otwarte'}; localStorage.setItem('dz.folder', JSON.stringify(FOLDER));
      watchFolders();
      __fb.cb(migawka([['zostaje', 'Zostaje'], ['bylootwarte', 'Otwarte']], true));    // z pamięci podręcznej: bez zmian
      const poCache = {zniknelo:klucze('dz.f.zniknelo.').length, otwarte:FOLDER && FOLDER.id};
      __fb.cb(migawka([['zostaje', 'Zostaje']], false));                                  // z serwera: otwarte konto też usunięte
      return {poCache, zniknelo:klucze('dz.f.zniknelo.'), dostepZ:localStorage.getItem('dz.acc.zniknelo'), pend:localStorage.getItem('dz.delPend'),
        otwarte:klucze('dz.f.bylootwarte.'), dostepO:localStorage.getItem('dz.acc.bylootwarte'), folder:FOLDER, zostaje:klucze('dz.f.zostaje.').length, napis:$('#toast').textContent, usuniete:__fb.usuniete};
    }""")
    ok(r['poCache']['zniknelo'] >= 5 and r['poCache']['otwarte'] == 'bylootwarte', f"migawka z pamięci podręcznej nic nie usuwa: {r['poCache']}")
    eq(r['zniknelo'], [], 'dane usuniętego konta zdjęte'); eq(r['dostepZ'], None, 'zapis dostępu usuniętego konta zdjęty'); eq(r['pend'], None, 'znacznik przerwanego usuwania zdjęty')
    eq(r['otwarte'], [], 'dane otwartego konta, które usunięto gdzie indziej, zdjęte'); eq(r['dostepO'], None, 'jego dostęp też'); eq(r['folder'], None, 'konto zamknięte')
    ok(r['zostaje'] >= 5, 'istniejące konto nietknięte'); ok('To konto zostało usunięte' in r['napis'], 'komunikat: ' + r['napis']); eq(r['usuniete'], [], 'nic nie usunięto z bazy')


@przypadek('E1-14: przerwane usuwanie konta zostawia znacznik z kodami, lista kont je pokazuje, kolejna próba dokończa (kody z poprzedniej próby też) i czyści wszystko')
def usuwanie_ponawiane(page):
    page.evaluate("() => { fakeFire({failGetDocs:1, sesje:['s1', 's2']}); konto('k1', 1); FOLDERS = [{id:'k1', name:'Marta', pin:true}]; store.foldersReady = true; S = normalize({plans:[{id:'p', name:'P', items:[], share:'ABCDEF'}], custom:[], settings:{}}); FOLDER = {id:'k1', name:'Marta'}; }")
    page.evaluate("() => ACT.folderDeleteGo({id:'k1', name:'Marta'})")
    page.wait_for_function("document.querySelector('#toast').textContent.includes('nie zostało dokończone')")
    r = page.evaluate("() => ({pend:JSON.parse(localStorage.getItem('dz.delPend')), dane:klucze('dz.f.k1.').length > 0, dostep:localStorage.getItem('dz.acc.k1'), usuniete:__fb.usuniete.slice(), folder:FOLDER})")
    eq(r['pend']['k1']['codes'], ['ABCDEF'], 'znacznik z kodem udostępnienia'); ok(r['dane'] and r['dostep'] == 'true', 'po przerwaniu lokalne dane zostają'); eq(r['folder'], None, 'konto zamknięte')
    ok('shares/ABCDEF' in r['usuniete'], 'kod skasowany już w pierwszej próbie')
    # lista kont pokazuje przerwane usuwanie, wybór konta proponuje dokończenie
    page.evaluate("() => { __fb.usuniete.length = 0; render(); openSheet({type:'folders'}); }")
    ok('usuwanie przerwane' in page.evaluate("() => document.querySelector('#sheet').textContent"), 'lista kont: usuwanie przerwane')
    page.evaluate("() => { if (toastErrOn) toastErrEnd(); }")   # D8: komunikat błędu (usuwanie nie zostało dokończone) zostaje do stuknięcia i zasłania listę
    page.click('[data-act="folderOpen"][data-id="k1"]')
    ok('Dokończyć usuwanie konta' in page.evaluate("() => document.querySelector('#sheet').textContent"), 'propozycja dokończenia')
    page.click('[data-act="confirmOk"]')
    eq(page.evaluate("() => topSheet().type + ':' + !!topSheet().del"), 'pin:true', 'ekran PIN-u w trybie usuwania')
    # druga próba (S pusty: konto zamknięte), baza działa
    page.evaluate("() => ACT.folderDeleteGo({id:'k1', name:'Marta'})")
    page.wait_for_function("document.querySelector('#toast').textContent.includes('Usunięto konto')")
    r = page.evaluate("() => ({pend:localStorage.getItem('dz.delPend'), lokalne:klucze('dz.f.k1.'), dostep:localStorage.getItem('dz.acc.k1'), pinPend:localStorage.getItem('dz.pinPend.k1'), usuniete:__fb.usuniete, batche:__fb.batche})")
    eq(r['pend'], None, 'znacznik zdjęty po sukcesie'); eq(r['lokalne'], [], 'dane lokalne zdjęte'); eq((r['dostep'], r['pinPend']), (None, None), 'dostęp i znacznik PIN-u zdjęte')
    ok('shares/ABCDEF' in r['usuniete'] and 'folders/k1/sessions/s1' in r['usuniete'] and 'folders/k1/sessions/s2' in r['usuniete'] and 'folders/k1/data/state' in r['usuniete'], f"druga próba kasuje kod z znacznika, treningi i stan: {r['usuniete']}")
    eq(r['batche'], 1, 'folder, sekret PIN-u i bramka w jednym zapisie')


@przypadek('E1-14: „Nie usuwaj, otwórz konto” zdejmuje znacznik i prosi o PIN do konta')
def nie_usuwaj(page):
    page.evaluate("() => { fakeFire(); FOLDERS = [{id:'k1', name:'Marta', pin:true}]; store.foldersReady = true; localStorage.setItem('dz.delPend', JSON.stringify({k1:{name:'Marta', codes:[]}})); render(); openSheet({type:'folders'}); }")
    page.click('[data-act="folderOpen"][data-id="k1"]')
    page.click('[data-act="confirmOk2"]')
    eq(page.evaluate("() => localStorage.getItem('dz.delPend')"), None, 'znacznik zdjęty')
    page.wait_for_function("topSheet() && topSheet().type === 'pin'")
    eq(page.evaluate("() => !!topSheet().del"), False, 'zwykłe wejście na konto, nie usuwanie')


@przypadek('E1-14 (przegląd): ponowienie usuwania konta A przy otwartym koncie B – kod udostępnienia i treningi B zostają, B nie jest zamykane, kody A ze znacznika')
def usuwanie_przy_innym_koncie(page):
    page.evaluate("""() => { fakeFire({sesje:['a1']}); konto('A', 1); konto('B', 1);
      FOLDERS = [{id:'A', name:'Ala', pin:true}, {id:'B', name:'Basia', pin:true}]; store.foldersReady = true;
      FOLDER = {id:'B', name:'Basia'}; S = normalize({plans:[{id:'p', name:'P', items:[], share:'BBBBBB'}], custom:[], settings:{}});
      SESS = [{id:'b1', date:'2026-01-01T10:00:00.000Z', ex:[]}];
      localStorage.setItem('dz.delPend', JSON.stringify({A:{name:'Ala', codes:['AAAAAA']}})); render(); openSheet({type:'folders'}); }""")
    # trening w toku blokuje dokończenie
    page.evaluate("() => { ACTIVE = {id:'x', ex:[], startedAt:Date.now()}; }")
    page.click('[data-act="folderOpen"][data-id="A"]')
    ok('trening w toku' in page.evaluate("() => $('#toast').textContent"), 'trening w toku blokuje dokończenie usuwania')
    page.evaluate("() => { ACTIVE = null; }")
    page.evaluate("() => ACT.folderDeleteGo({id:'A', name:'Ala'})")
    page.wait_for_function("document.querySelector('#toast').textContent.includes('Usunięto konto')")
    r = page.evaluate("() => ({usuniete:__fb.usuniete, folder:FOLDER && FOLDER.id, kodB:S.plans[0].share, sesjeB:SESS.length, lokalneA:klucze('dz.f.A.'), lokalneB:klucze('dz.f.B.').length, pend:localStorage.getItem('dz.delPend')})")
    ok('shares/AAAAAA' in r['usuniete'] and 'folders/A/sessions/a1' in r['usuniete'], f"kasuje kod A ze znacznika i treningi A z zapytania: {r['usuniete']}")
    ok('shares/BBBBBB' not in r['usuniete'] and not any('/B/' in u for u in r['usuniete']), f"nic z konta B: {r['usuniete']}")
    eq((r['folder'], r['kodB'], r['sesjeB']), ('B', 'BBBBBB', 1), 'konto B zostaje otwarte z kodem i treningami')
    eq(r['lokalneA'], [], 'lokalne dane A zdjęte'); ok(r['lokalneB'] >= 5, 'lokalne dane B nietknięte'); eq(r['pend'], None, 'znacznik zdjęty')


@przypadek('E1-14 (przegląd): trwające usuwanie nie jest „przerwane” – bez napisu, bez czyszczenia przez accGone')
def usuwanie_trwa(page):
    page.evaluate("""() => { fakeFire(); konto('A', 1); FOLDERS = [{id:'A', name:'Ala', pin:true}]; store.foldersReady = true; FOLDER = null;
      let zwolnij; __fb.hang = new Promise(r => { zwolnij = r; }); window.__zwolnij = zwolnij; window.__trwa = ACT.folderDeleteGo({id:'A', name:'Ala'}); }""")
    page.wait_for_function("() => delRunning.has('A') && __fb.batche === 1")
    r = page.evaluate("""() => { $('#toast').textContent = ''; delStuckWarned = false; accGone();
      const a = {napis:$('#toast').textContent, stuck:delStuck('A'), lokalne:klucze('dz.f.A.').length};
      FOLDERS = []; accGone(); a.poZniknieciu = klucze('dz.f.A.').length; return a; }""")
    eq(r['napis'], '', 'bez napisu o przerwanym usuwaniu'); eq(r['stuck'], False, 'lista kont nie pokazuje „przerwane”'); ok(r['lokalne'] >= 5 and r['poZniknieciu'] >= 5, 'accGone nie sprząta kont w trakcie usuwania')
    page.evaluate("() => { __zwolnij(); return __trwa; }")
    page.wait_for_function("document.querySelector('#toast').textContent.includes('Usunięto konto')")
    eq(page.evaluate("() => [delRunning.size, klucze('dz.f.A.').length, localStorage.getItem('dz.delPend')]"), [0, 0, None], 'po usunięciu: koniec, czysto')


def main():
    plik = REPO / 'zrodla' / 'dist' / 'index.html'
    if not plik.exists():
        print('Brak zrodla/dist/index.html – najpierw: python3 -I zrodla/build.py')
        return 1
    body = SZKIELET + plik.read_text(encoding='utf-8')
    opcje = {'args': ['--no-sandbox']}
    chrome = os.environ.get('DZIENNIK_CHROME') or ('/usr/bin/google-chrome' if not os.environ.get('CI') and Path('/usr/bin/google-chrome').exists() else None)
    if chrome:
        opcje['executable_path'] = chrome
    bledy = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**opcje)
        for nazwa, fn in PRZYPADKI:
            ctx = browser.new_context(locale='pl-PL', viewport={'width': 390, 'height': 844})
            page = ctx.new_page()
            strona = []
            page.on('pageerror', lambda e: strona.append(str(e)))
            page.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html', body=body) if route.request.url == BASE else route.abort())
            try:
                page.goto(BASE, wait_until='load')
                page.evaluate('() => {' + POMOCNIKI + '}')
                fn(page)
                assert not strona, f'błąd strony: {strona}'
                print('  ok    ' + nazwa)
            except Exception as e:  # noqa: BLE001 – każdy błąd przypadku liczymy i idziemy dalej
                bledy += 1
                print('  BŁĄD  ' + nazwa + '\n        ' + str(e).splitlines()[0][:400])
            finally:
                ctx.close()
        browser.close()
    print(f'Przypadki: {len(PRZYPADKI)}, błędne: {bledy}')
    return 1 if bledy else 0


if __name__ == '__main__':
    sys.exit(main())
