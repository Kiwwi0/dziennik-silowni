#!/usr/bin/env python3
"""Testy kopii zapasowej do pliku, eksportu CSV i przywracania (zlecenie D7: E1-15, E7-03, E6-04, E6-06), na sztucznych danych.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/kopia/test_kopia.py
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium i woła funkcje strony (csvSessions, csvDiet, fileSave, saveSessions, bkSessions…);
pobrane pliki odbiera Playwright. Firebase jest sztuczny (tylko to, czego dotyka kopia): nic nie wychodzi do sieci. Prawdziwej bazy ten test NIE sprawdza.
Każdy przypadek zaczyna od świeżej strony i pustego localStorage.
"""
import json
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

POMOCNIKI = r"""
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
// trening: ex = [[exId, [[kg, powt, zapas]...]]]; seria na czas: exId zaczyna się od 't:' i sety to [kg, sek]
window.sess = (id, date, ex, extra = {}) => ({id, date, dur:600, planId:'P', planName:'Plan', dayId:'P', dayName:'Plan',
  ex:ex.map(([exId, sets, mode]) => ({exId, name:exId, mode:mode || 'reps', sets:sets.map(([kg, a, rir]) => mode === 'time' ? {sec:a, kg} : {reps:a, kg, ...(rir != null ? {rir} : {})})})), ...extra});
window.many = n => Array.from({length:n}, (_, i) => sess('s' + String(i).padStart(5, '0'), new Date(Date.UTC(2024, 0, 1) + i * 864e5).toISOString(), [['Barbell_Squat', [[60 + i % 20, 10, 2], [60 + i % 20, 9]]]]));
// sztuczny Firebase tylko dla kopii: treningi w „bazie”, paczki zapisu, zliczanie
window.fakeFire = (remote = [], opt = {}) => {
  window.__fb = {remote, batches:[], commits:0, getDocs:0, failFrom:opt.failFrom ?? null};
  Object.assign(FB, {
    db:{fake:true}, uid:'u1',
    doc:(db, ...p) => ({kind:'doc', path:p.join('/')}), collection:(db, ...p) => ({kind:'col', path:p.join('/')}),
    getDocs:async ref => { __fb.getDocs++; if (__fb.zCache) return {docs:[], metadata:{fromCache:true}}; if (/\/sessions$/.test(ref.path)) return {docs:__fb.remote.map(s => ({id:s.id, data:() => JSON.parse(JSON.stringify(s))}))}; return {docs:[]}; },
    writeBatch:() => { const ops = []; return {set:(ref, data) => ops.push({path:ref.path, data}), delete(){}, commit:() => new Promise((res, rej) => setTimeout(() => {
      __fb.commits++;
      if (__fb.failFrom != null && __fb.commits > __fb.failFrom) return rej(new Error('sztuczny błąd'));
      __fb.batches.push(ops.length); for (const o of ops) __fb.remote.push({...o.data}); res(); }, 5))}; },
    setDoc:() => new Promise(() => {}), deleteDoc:() => Promise.resolve(),
  });
  store.mode = 'fire'; FOLDER = {id:'t1', name:'Marta Łąka'};
};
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


@przypadek('CSV treningów: średnik, przecinek dziesiętny, BOM, cudzysłowy, CRLF, 62,5 kg, polskie znaki, średnik i cudzysłów w nazwie planu')
def csv_treningi(page):
    txt = js(page, r"""() => {
      S.custom = [{id:'c_pl', name:'Przysiad „Żółw”; z pauzą', group:'Nogi', equip:'Sztanga', mode:'reps'}];
      const a = sess('a', '2026-12-05T17:30:00.000Z', [['c_pl', [[62.5, 8, 2], [62.5, 7]]], ['Plank', [[null, 45]], 'time']], {planName:'Góra; "A"'});
      const b = sess('b', '2026-12-01T10:00:00.000Z', [['Barbell_Squat', [[100, 5]]]], {planName:'=HYPERLINK("x")'});
      return csvSessions([a, b]);
    }""")
    ok(txt.startswith('﻿'), 'brak BOM')
    ok('\r\n' in txt and txt.endswith('\r\n'), 'linie CRLF')
    wiersze = txt[1:].split('\r\n')[:-1]
    eq(wiersze[0], '"data";"plan";"ćwiczenie";"numer serii";"kg";"powtórzenia";"sekundy";"zapas powtórzeń"', 'nagłówek')
    ok(wiersze[1].startswith('"') and wiersze[1].split(';')[1] == '"\'=HYPERLINK(""x"")"', 'najstarszy trening pierwszy, formuła z apostrofem: ' + wiersze[1])
    ok(wiersze[1].endswith(';1;100;5;;'), 'wiersz 1: ' + wiersze[1])
    ok('"Góra; ""A"""' in wiersze[2], 'średnik i cudzysłów w nazwie planu: ' + wiersze[2])
    ok('"Przysiad „Żółw”; z pauzą";1;62,5;8;;2' in wiersze[2], 'przecinek dziesiętny, zapas powtórzeń: ' + wiersze[2])
    ok(wiersze[3].endswith('";2;62,5;7;;'), 'druga seria bez zapasu: ' + wiersze[3])
    ok(wiersze[4].endswith('";1;;;45;'), 'seria na czas: sekundy w swojej kolumnie, kg puste: ' + wiersze[4])
    ok(len(wiersze) == 5, f'liczba wierszy: {len(wiersze)}')


@przypadek('CSV diety: kolumny, posiłki z listy, ml i g, przecinek, cudzysłowy')
def csv_dieta(page):
    txt = js(page, r"""() => {
      const d = {meals:{sn:[{id:'e1', n:'Płatki; „owsiane”', g:60.5, k:231.8, b:8.1, w:40, t:4.2, o:1}, {id:'e2', n:'Mleko', g:200, u:'ml', k:94, b:6.4, w:9.6, t:3.6, o:2}], ob:[{id:'e3', n:'Szybki wpis', g:null, k:500, b:30, w:50, t:20, o:1}]}};
      return csvDiet({'2026-12-02':d, 'zly':d});
    }""")
    ok(txt.startswith('﻿'), 'brak BOM')
    w = txt[1:].split('\r\n')[:-1]
    eq(w[0], '"data";"posiłek";"produkt";"ilość";"jednostka";"kcal";"białko";"węglowodany";"tłuszcz"', 'nagłówek')
    eq(w[1], '"2026-12-02";"Śniadanie";"Płatki; „owsiane”";60,5;"g";231,8;8,1;40;4,2', 'wpis w gramach')
    eq(w[2], '"2026-12-02";"Śniadanie";"Mleko";200;"ml";94;6,4;9,6;3,6', 'wpis w ml')
    eq(w[3], '"2026-12-02";"Obiad";"Szybki wpis";;"";500;30;50;20', 'wpis bez ilości')
    eq(len(w), 4, 'zły klucz dnia pominięty')


@przypadek('plik kopii: pobranie, import pliku do czystego konta daje to samo; stara kopia wklejona tekstem nadal działa; BOM w pliku nie przeszkadza')
def plik_kopii(page):
    js(page, r"""() => {
      S = normalize({plans:[{id:'p1', name:'FBW A', items:[]}], custom:[], settings:{...DEF_SETTINGS, restSet:75}});
      SESS = sortSess([sess('s1', '2026-12-05T10:00:00.000Z', [['Barbell_Squat', [[62.5, 8, 2]]]]), sess('s2', '2026-12-01T10:00:00.000Z', [['Barbell_Squat', [[60, 8]]]])]);
      render(); openSheet({type:'settings'});
    }""")
    page.click('[data-act="exportPrep"]')
    page.wait_for_function("document.querySelector('#exp') && document.querySelector('#exp').value.length > 10")
    with page.expect_download() as dl:
        page.click('[data-act="exportFile"][data-what="kopia"]')
    d = dl.value
    ok(d.suggested_filename.startswith('dziennik-silowni-kopia-') and d.suggested_filename.endswith('.json'), 'nazwa pliku: ' + d.suggested_filename)
    sciezka = d.path(); surowe = Path(sciezka).read_bytes()
    ok(not surowe.startswith(b'\xef\xbb\xbf'), 'kopia JSON bez BOM')
    kopia = json.loads(surowe.decode('utf-8'))
    ok(kopia['app'] == 'dziennik-silowni' and len(kopia['sessions']) == 2 and kopia['state']['plans'][0]['name'] == 'FBW A', 'zawartość pliku')
    ok(page.evaluate("() => LS.get(lsKey('bkAt'), 0) > 0"), 'data ostatniej kopii zapisana')
    # czyste konto + import pliku (z BOM-em dla pewności)
    page.evaluate("() => { S = blankState(); SESS = []; render(); }")
    plik = Path(sciezka).with_name('z-bom.json'); plik.write_bytes(b'\xef\xbb\xbf' + surowe)
    page.set_input_files('#impfile', str(plik))
    page.click('[data-act="confirmOk"]')
    page.wait_for_function('SESS.length === 2')
    wynik = page.evaluate("() => ({plany:S.plans.map(p => p.name), rest:S.settings.restSet, sesje:SESS.map(s => s.id).sort()})")
    eq(wynik, {'plany':['FBW A'], 'rest':75, 'sesje':['s1', 's2']}, 'po imporcie pliku')
    # stara kopia (z pola tekstowego), np. z wersji sprzed tego zlecenia
    stara = {'app':'dziennik-silowni', 'v':1, 'exported':'2026-11-14T00:00:00.000Z', 'state':{'plans':[{'id':'p9', 'name':'Stary', 'items':[]}], 'custom':[], 'settings':{}}, 'sessions':[]}
    page.evaluate("() => { S = blankState(); SESS = []; sheets.length = 0; openSheet({type:'settings'}); }")
    page.fill('#imp', json.dumps(stara))
    page.click('[data-act="importAsk"]')
    page.click('[data-act="confirmOk"]')
    page.wait_for_function("S.plans.length === 1")
    eq(page.evaluate('() => S.plans[0].name'), 'Stary', 'stara kopia wklejona tekstem')


@przypadek('eksport CSV z Ustawień: pobiera dwa pliki z BOM-em')
def pobranie_csv(page):
    js(page, r"""() => { S = normalize({plans:[], custom:[], settings:{...DEF_SETTINGS}}); SESS = [sess('s1', '2026-12-05T10:00:00.000Z', [['Barbell_Squat', [[62.5, 8, 2]]]])];
      DAYS = {'2026-12-05':{meals:{sn:[{id:'e1', n:'Jajka', g:100, k:150, b:12, w:1, t:10, o:1}]}}}; render(); openSheet({type:'settings'}); }""")
    page.click('[data-act="exportPrep"]')
    page.wait_for_function("document.querySelector('#exp') && document.querySelector('#exp').value.length > 10")
    with page.expect_download() as dl:
        page.click('[data-act="exportFile"][data-what="treningi"]')
    b = Path(dl.value.path()).read_bytes()
    ok(dl.value.suggested_filename.startswith('dziennik-silowni-treningi-') and dl.value.suggested_filename.endswith('.csv'), dl.value.suggested_filename)
    ok(b.startswith(b'\xef\xbb\xbf"data";'), 'BOM + nagłówek w bajtach pliku')
    ok('62,5' in b.decode('utf-8'), 'przecinek w pliku')
    with page.expect_download() as dl2:
        page.click('[data-act="exportFile"][data-what="dieta"]')
    b2 = Path(dl2.value.path()).read_bytes()
    ok(b2.startswith(b'\xef\xbb\xbf"data";"posi') and b'"Jajka"' in b2, 'plik diety')
    ok(page.evaluate("() => LS.get(lsKey('bkAt'), 0)") == 0, 'eksport CSV nie jest kopią zapasową: nie zmienia daty ostatniej kopii')


@przypadek('iPhone: arkusz udostępniania z plikiem (share), zamknięcie arkusza nie liczy się jako kopia, błąd udostępniania wraca do pobrania')
def udostepnianie(page):
    r = js(page, r"""async () => {
      const w = [];
      const mm = matchMedia.bind(window); window.matchMedia = q => /pointer: coarse/.test(q) ? {matches:true} : mm(q);
      navigator.canShare = o => !!(o && o.files && o.files.length); 
      navigator.share = async o => { w.push([o.files[0].name, o.files[0].type, await o.files[0].text()]); };
      const a = await fileSave('kopia.json', '{"a":1}', 'application/json');
      navigator.share = async () => { const e = new Error('x'); e.name = 'AbortError'; throw e; };
      const b = await fileSave('kopia.json', '{}', 'application/json');
      return {a, b, w};
    }""")
    eq(r['a'], 'shared', 'share'); eq(r['b'], 'cancel', 'zamknięty arkusz'); eq(r['w'], [['kopia.json', 'application/json', '{"a":1}']], 'plik w arkuszu')
    with page.expect_download():
        wynik = page.evaluate("""async () => { navigator.share = async () => { const e = new Error('x'); e.name = 'NotAllowedError'; throw e; }; return await fileSave('k.json', '{}', 'application/json'); }""")
    eq(wynik, 'download', 'błąd share: zwykłe pobranie')


@przypadek('przypomnienie o kopii: po 30 dniach, raz na 30 dni, zamykane; nie po świeżej kopii; nie na pustym koncie')
def przypomnienie(page):
    js(page, "() => { S = normalize({plans:[{id:'p1', name:'A', items:[]}], custom:[], settings:{...DEF_SETTINGS}}); }")
    page.evaluate("() => { bkRemindMaybe(); }")
    ok(page.evaluate("() => $('#bkrem').hidden"), 'pierwsze sprawdzenie nic nie pokazuje (liczymy od pierwszego sprawdzenia)')
    dzien = 864e5
    page.evaluate("(d) => { LS.set(lsKey('bkSince'), Date.now() - 31 * d); LS.set(lsKey('bkAt'), Date.now() - 5 * d); bkRemindMaybe(); }", dzien)
    ok(page.evaluate("() => $('#bkrem').hidden"), 'kopia sprzed 5 dni: bez przypomnienia')
    page.evaluate("(d) => { LS.set(lsKey('bkAt'), Date.now() - 31 * d); bkRemindMaybe(); }", dzien)
    ok(not page.evaluate("() => $('#bkrem').hidden"), 'kopia sprzed 31 dni: przypomnienie')
    page.click('[data-act="bkRemClose"]')
    ok(page.evaluate("() => $('#bkrem').hidden"), 'zamknięte')
    page.evaluate("() => bkRemindMaybe()")
    ok(page.evaluate("() => $('#bkrem').hidden"), 'po zamknięciu nie wraca od razu')
    page.evaluate("(d) => { LS.set(lsKey('bkAsk'), Date.now() - 31 * d); bkRemindMaybe(); }", dzien)
    ok(not page.evaluate("() => $('#bkrem').hidden"), 'po 30 dniach od poprzedniego pytania wraca')
    page.click('[data-act="bkRemOpen"]')
    ok(page.evaluate("() => topSheet() && topSheet().type === 'settings'") and page.evaluate("() => $('#bkrem').hidden"), '„Zrób kopię” otwiera Ustawienia')
    page.evaluate("(d) => { sheets.length = 0; renderSheet(); S = blankState(); SESS = []; LS.del(lsKey('bkAsk')); bkRemindMaybe(); }", dzien)
    ok(page.evaluate("() => $('#bkrem').hidden"), 'puste konto: bez przypomnienia')


@przypadek('E6-04: kopia i eksport biorą wszystkie treningi (1500 w bazie, 1000 w pamięci), niewysłany trening z urządzenia dochodzi, napis w Historii przy 1000')
def wszystkie_treningi(page):
    r = js(page, r"""async () => {
      const wszystkie = many(1500), lokalne = wszystkie.slice(500);
      fakeFire(wszystkie);
      SESS = sortSess([...lokalne, sess('niewyslany', '2030-01-01T10:00:00.000Z', [['Plank', [[null, 30]], 'time']])]);
      S = normalize({plans:[{id:'p1', name:'A', items:[]}], custom:[], settings:{...DEF_SETTINGS}});
      ui.tab = 'historia'; render(); openSheet({type:'settings'});
      await ACT.exportPrep();
      const s = topSheet(), kopia = JSON.parse(s.exp);
      return {n:kopia.sessions.length, ids:new Set(kopia.sessions.map(x => x.id)).size, ma:kopia.sessions.some(x => x.id === 'niewyslany'), pierwsza:kopia.sessions[0].id, ostatnia:kopia.sessions[kopia.sessions.length - 1].id,
        info:s.expInfo, csvWiersze:csvSessions(s.bk.sess).split('\r\n').length - 2, getDocs:__fb.getDocs};
    }""")
    eq(r['n'], 1501, 'liczba treningów w kopii'); eq(r['ids'], 1501, 'bez powtórzeń'); ok(r['ma'], 'niewysłany trening z urządzenia')
    eq(r['ostatnia'], 's00000', 'najstarszy z bazy jest w kopii (nie ma go w pamięci aplikacji)')
    ok('1501 treningów' in r['info'], 'info: ' + r['info']); eq(r['csvWiersze'], 1500 * 2 + 1, 'wiersze CSV (bez nagłówka): serie wszystkich treningów, 1500 po 2 serie, plus niewysłany plank')
    # napis w Historii: pełny limit = napis; mniej = brak
    n = page.evaluate("""() => { SESS = sortSess(many(SESS_LIMIT)); ui.tab = 'historia'; ui.hist = 'treningi'; render(); const a = !!document.querySelector('#view .note') && /najnowszych/.test(document.querySelector('#view').textContent);
      SESS = sortSess(many(SESS_LIMIT - 1)); render(); const b = /Pokazuję/.test(document.querySelector('#view').textContent); return [a, b]; }""")
    eq(n, [True, False], 'napis o 1000 najnowszych w Historii')


@przypadek('E6-04: baza nie odpowiada – kopia z pamięci urządzenia z ostrzeżeniem')
def baza_pada(page):
    r = js(page, r"""async () => {
      fakeFire([]); FB.getDocs = async () => { throw new Error('sieć'); };
      SESS = sortSess(many(3)); openSheet({type:'settings'}); await ACT.exportPrep();
      return {n:JSON.parse(topSheet().exp).sessions.length, info:topSheet().expInfo};
    }""")
    eq(r['n'], 3, 'treningi z pamięci'); ok('Nie udało się pobrać wszystkich treningów' in r['info'], 'ostrzeżenie: ' + r['info'])


@przypadek('E6-06: przywracanie 1000 treningów bez bazy: lista zapisana raz, kilka sekund mniej niż 13, trening z kopii na liście')
def przywroc_lokalnie(page):
    kopia = page.evaluate("() => JSON.stringify({app:'dziennik-silowni', v:1, state:{plans:[], custom:[], settings:{...DEF_SETTINGS}}, sessions:many(1000)})")
    page.evaluate("() => { window.__zapisy = 0; const f = LS.set; LS.set = (k, v) => { if (k === lsKey('sessions')) window.__zapisy++; return f.call(LS, k, v); }; openSheet({type:'settings'}); }")
    t0 = time.time()
    page.evaluate("(k) => importFrom(k)", kopia)
    page.click('[data-act="confirmOk"]')
    page.wait_for_function('SESS.length === 1000', timeout=30000)
    czas = time.time() - t0
    eq(page.evaluate('() => window.__zapisy'), 1, 'lista treningów zapisana do pamięci raz')
    ok(czas < 5, f'przywracanie trwało {czas:.1f} s (limit 5 s)')
    print(f'        (przywrócenie 1000 treningów: {czas:.2f} s)')


@przypadek('E6-06: przywracanie 1000 treningów na koncie w bazie: paczki po 100, napis „Przywracam…” z postępem, lista niewysłanych pusta po potwierdzeniu')
def przywroc_fire(page):
    kopia = page.evaluate("() => JSON.stringify({app:'dziennik-silowni', v:1, state:{plans:[], custom:[], settings:{...DEF_SETTINGS}}, sessions:many(1000)})")
    page.evaluate("""() => { fakeFire([]); window.__napisy = []; new MutationObserver(() => { const t = document.querySelector('#toast').textContent; if (/Przywracam/.test(t) && window.__napisy[window.__napisy.length - 1] !== t) window.__napisy.push(t); }).observe(document.querySelector('#toast'), {childList:true, characterData:true, subtree:true}); openSheet({type:'settings'}); }""")
    page.evaluate("(k) => importFrom(k)", kopia)
    page.click('[data-act="confirmOk"]')
    page.wait_for_function('SESS.length === 1000 && __fb.batches.length === 10', timeout=30000)
    r = page.evaluate("() => ({batches:__fb.batches, zdalne:__fb.remote.length, niewyslane:sessUnsent('t1').length, napisy:window.__napisy, restoring:ui.restoring})")
    eq(r['batches'], [100] * 10, 'paczki'); eq(r['zdalne'], 1000, 'treningi w bazie'); eq(r['niewyslane'], 0, 'lista niewysłanych po potwierdzeniu')
    ok(len(r['napisy']) >= 3 and r['napisy'][0] == 'Przywracam treningi… 0 z 1000' and r['napisy'][-1] == 'Przywracam treningi… 1000 z 1000', f"napisy postępu: {r['napisy'][:2]}…{r['napisy'][-1:]}")
    ok(r['restoring'] is False, 'blokada przywracania zdjęta')


@przypadek('E6-06: paczka nie przechodzi (brak sieci) – treningi zostają w pamięci i na liście niewysłanych, blokada zdjęta, bez wyjątku')
def przywroc_fire_blad(page):
    kopia = page.evaluate("() => JSON.stringify({app:'dziennik-silowni', v:1, state:{plans:[], custom:[], settings:{...DEF_SETTINGS}}, sessions:many(250)})")
    page.evaluate("() => { fakeFire([], {failFrom:1}); openSheet({type:'settings'}); }")
    page.evaluate("(k) => importFrom(k)", kopia)
    page.click('[data-act="confirmOk"]')
    page.wait_for_function("window.__fb.commits >= 2 && !ui.restoring", timeout=20000)
    r = page.evaluate("() => ({sesje:SESS.length, zdalne:__fb.remote.length, niewyslane:sessUnsent('t1').length})")
    eq(r, {'sesje':250, 'zdalne':100, 'niewyslane':150}, 'po błędzie drugiej paczki')


@przypadek('E6-04 (przegląd): odpowiedź z pamięci podręcznej bazy to ostrzeżenie „kopia może być niepełna”, nie cicha niepełna kopia')
def z_pamieci_podrecznej(page):
    r = js(page, r"""async () => {
      fakeFire(many(5)); __fb.zCache = true; SESS = sortSess(many(2)); openSheet({type:'settings'}); await ACT.exportPrep();
      return {n:JSON.parse(topSheet().exp).sessions.length, info:topSheet().expInfo};
    }""")
    eq(r['n'], 2, 'tylko treningi z pamięci aplikacji'); ok('kopia może być niepełna' in r['info'], 'ostrzeżenie: ' + r['info'])


@przypadek('E6-06 (przegląd): przywracanie na konto w bazie nie nadpisuje starszych treningów, których nie ma w pamięci aplikacji (limit 1000), a są w bazie')
def nie_nadpisuje_starszych(page):
    page.evaluate("""() => { const stary = {...many(1)[0], id:'s00000', dur:111}; fakeFire([stary]); SESS = []; openSheet({type:'settings'}); }""")
    kopia = page.evaluate("() => JSON.stringify({app:'dziennik-silowni', v:1, state:{plans:[], custom:[], settings:{...DEF_SETTINGS}}, sessions:[{...many(1)[0], dur:999}, {...many(2)[1], id:'nowy1'}]})")
    page.evaluate("(k) => importFrom(k)", kopia)
    page.click('[data-act="confirmOk"]')
    page.wait_for_function("() => !ui.restoring && __fb.batches.length >= 1", timeout=20000)
    r = page.evaluate("() => ({ids:__fb.remote.map(s => s.id + ':' + s.dur).sort()})")
    eq(r['ids'], ['nowy1:600', 's00000:111'], 'istniejący trening z bazy nietknięty (dur 111), nowy dopisany')


@przypadek('E6-06 (przegląd): zmiana konta w trakcie przywracania – dieta z kopii nie trafia do drugiego konta; zmiana konta przez ekran jest zablokowana')
def zmiana_konta_w_trakcie(page):
    kopia = page.evaluate("""() => JSON.stringify({app:'dziennik-silowni', v:1, state:{plans:[], custom:[], settings:{...DEF_SETTINGS}}, sessions:many(300),
      diet:{v:2, goals:{k:2100}, mine:[], wg:2500, sup:{}}, dietDays:{[dietToday()]:{meals:{sn:[{id:'e1', pid:null, n:'Z kopii', g:null, k:100, b:1, w:1, t:1, o:1}]}}}})""")
    page.evaluate("""() => { fakeFire([]); dietLoaded = true; DIET = normalizeDiet(null); DAYS = {}; syncMeals(); openSheet({type:'settings'});
      const k = __fb; const f = FB.writeBatch; FB.writeBatch = () => { const b = f(); const c = b.commit; b.commit = () => { if (k.commits === 0 && !window.__przelaczono){ window.__przelaczono = true; FOLDER = {id:'t2', name:'Drugie'}; DIET = normalizeDiet(null); DAYS = {}; } return c(); }; return b; }; }""")
    page.evaluate("(k) => importFrom(k)", kopia)
    page.click('[data-act="confirmOk"]')
    page.wait_for_function("() => window.__przelaczono && !ui.restoring", timeout=20000)
    page.wait_for_timeout(300)
    r = page.evaluate("() => ({konto:FOLDER.id, dni:Object.keys(DAYS).length, cele:DIET.goals.k || 0, napis:$('#toast').textContent})")
    eq((r['dni'], r['cele']), (0, 0), 'dieta z kopii nie trafiła do drugiego konta'); ok('Zmieniono konto' in r['napis'], 'komunikat: ' + r['napis'])
    ok(page.evaluate("() => { ui.restoring = true; const b = activeBlocksSwitch(); ui.restoring = false; return b; }"), 'zmiana konta zablokowana w trakcie przywracania')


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
            ctx = browser.new_context(locale='pl-PL', viewport={'width': 390, 'height': 844}, accept_downloads=True)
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
