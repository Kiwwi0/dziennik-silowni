#!/usr/bin/env python3
"""Testy logiki diety (C1: przeliczanie przy zmianie ilości, cel zapisany z dniem, błędy synchronizacji;
C2: tydzień bez dzisiejszego dnia, „Dziś trening?”, powrót na listę po dodaniu;
C3: wiarygodność danych ze skanera i wspólnej bazy; C5: konto przy zapisie, głosy od 2, szukanie po słowie;
D4: trend masy ciała od 3 pomiarów na tydzień i stary pomiar w kalkulatorze), na sztucznych danych.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/dieta/test_dieta.py
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium i woła funkcje strony bezpośrednio.
Przypadki „baza” używają sztucznego Firebase z testu dymnego – prawdziwej bazy ten test nie sprawdza.
Każdy przypadek zaczyna od świeżej strony i pustego localStorage.
"""
import importlib.util
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location('dymny', REPO / 'testy' / 'dymny' / 'dymny.py')
dymny = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dymny)
BASE = dymny.BASE + '/'

POMOCNIKI = r"""
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
window.sleep = ms => new Promise(r => setTimeout(r, ms));
// produkt w „Moich” i wpis dodany tą samą drogą co z ekranu (okno ilości → „Dodaj”)
window.prod = (id, o) => { const p = cleanProd({id, n:id, u:'g', k:50, b:0, w:0, t:0, src:'own', ...o}); DIET.mine.push(p); return p; };
window.dodaj = (pid, g, day = dietToday()) => { openDietQty({meal:'sn', pid, day}); const s = topSheet(); s.mode = 'g'; s.q = null; s.g = g; ACT.dqSave(); const L = DAYS[day].meals.sn; return L[L.length - 1]; };
// zmiana ilości istniejącego wpisu: okno ilości w trybie edycji → „Zapisz”
window.zmien = (e, g, day = dietToday()) => { openDietQty({meal:'sn', pid:e.pid, entry:clone(e), entryId:e.id, day}); const s = topSheet(); s.g = g; ACT.dqSave(); return findEntry(day, e.id).e; };
window.makro = e => [e.k, e.b, e.w, e.t];
window.cele = (k, kT = '') => { ACT.dietGoals(); const s = topSheet(); s.f = {k:String(k), b:'150', w:'', t:''}; s.fT = {k:String(kT), b:'', w:'', t:''}; ACT.dgSave(); };
window.szybki = (day, kcal) => { openSheet({type:'dietQuick', meal:'sn', day, entryId:null, f:{n:'', k:String(kcal), b:'', w:'', t:''}}); ACT.dkSave(); };
// poniedziałek poprzedniego tygodnia: cały ten tydzień jest miniony
window.pnTydzienTemu = () => { const t = dietToday(); return shiftKey(t, -((keyToDate(t).getDay() + 6) % 7) - 7); };
// konto w bazie na sztucznym Firebase; zapisy dokumentów diety lądują w window.__zapisy
window.baza = () => {
  const mark = v => v && v.__fdel ? 'DEL' : v && typeof v === 'object' && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, mark(x)])) : v;
  window.__zapisy = []; window.__blad = 0; window.__nasluch = {};
  FB.setDoc = (ref, data) => { if (!/\/(data\/diet|diet\/[\d-]+)$/.test(ref.path)) return Promise.resolve(); window.__zapisy.push({path:ref.path, data:mark(data)}); if (window.__blad > 0){ window.__blad--; return Promise.reject(new Error('sztuczny błąd')); } return Promise.resolve(); };
  const stary = FB.onSnapshot;
  FB.onSnapshot = (target, ...a) => { const fns = a.filter(x => typeof x === 'function'); if (/(^|\/)diet$/.test(target.path)){ window.__nasluch[target.path] = fns; return () => {}; } return stary(target, ...a); };
  store.mode = 'fire'; FOLDER = {id:'t1', name:'Test'}; dietLoaded = true; daysSeen = true; DIET = normalizeDiet(null); DAYS = {}; syncMeals();
};
window.dok = fid => __zapisy.filter(z => z.path === `folders/${fid}/data/diet`);
// sztuczny skaner: wspólna baza (mapa ean → dokument) i odpowiedzi Open Food Facts (mapa ean → product); zapisy do foods/ lądują w __foods
window.skaner = (wspolna = {}, off = {}) => {
  baza(); window.__foods = []; window.__czytane = []; window.__off = [];
  const set = FB.setDoc; FB.setDoc = (ref, data, o) => { if (/^foods\/[^/]+$/.test(ref.path)){ __foods.push({path:ref.path, data}); return Promise.resolve(); } return set(ref, data, o); };
  const meta = {fromCache:false, hasPendingWrites:false};
  FB.getDoc = async ref => { const m = ref.path.match(/^foods\/([^/]+)$/); if (m) __czytane.push(m[1]); const d = m && wspolna[m[1]]; return {exists:() => !!d, data:() => d, metadata:meta}; };
  FB.getDocs = async () => ({docs:[], empty:true, metadata:meta});
  window.fetch = async url => { const e = String(url).match(/product\/(\d+)\.json/)[1]; __off.push(e); const p = off[e]; return {ok:!!p, status:p ? 200 : 404, json:async () => ({status:1, product:p})}; };
};
window.offP = (n, k, b, w, t, extra) => ({product_name:n, nutriments:{'energy-kcal_100g':k, proteins_100g:b, carbohydrates_100g:w, fat_100g:t}, ...extra});
window.skanuj = async ean => { sheets.length = 0; openSheet({type:'dietScan', meal:'sn', day:dietToday(), ean:'', busy:false}); await scanLookup(ean, false); await sleep(30); return topSheet(); };
window.okno = () => document.querySelector('#sheet').textContent;
// C5: sztuczna baza dokumentów (ścieżka → dane) z zapytaniami i transakcją; zapisy w __pisane. odmowa(path, dane) → true: „permission-denied”.
window.chmura = (docs = {}) => {
  baza(); window.__db = docs; window.__pisane = []; window.__zapytania = []; window.__odmowa = () => false;
  const meta = {fromCache:false, hasPendingWrites:false}, snap = p => ({id:p.split('/').pop(), exists:() => p in __db, data:() => clone(__db[p]), metadata:meta});
  const pisz = (typ, p, d) => { __pisane.push({typ, path:p, data:clone(d)}); __db[p] = typ === 'update' ? {...__db[p], ...clone(d)} : clone(d); };
  const odm = () => Promise.reject(Object.assign(new Error('odmowa'), {code:'permission-denied'}));
  const set = FB.setDoc;
  FB.setDoc = (ref, d) => /(\/data\/diet|\/diet\/[\d-]+)$/.test(ref.path) ? set(ref, d) : __odmowa(ref.path, d) ? odm() : (pisz('set', ref.path, d), Promise.resolve());
  FB.updateDoc = (ref, d) => __odmowa(ref.path, d) ? odm() : (pisz('update', ref.path, d), Promise.resolve());
  FB.getDoc = async ref => snap(ref.path);
  Object.assign(FB, {where:(f, op, v) => ({where:[f, op, v]}), orderBy:(f, dir) => ({order:f, dir}), startAt:v => ({from:v}), endAt:v => ({to:v}), startAfter:d => ({after:d.id}), limit:n => ({limit:n}),
    query:(c, ...a) => ({kind:'query', path:c.path, a})});
  FB.getDocs = async q => {
    __zapytania.push(q);
    let list = Object.keys(__db).filter(p => p.startsWith(q.path + '/') && !p.slice(q.path.length + 1).includes('/')).map(snap);
    for (const c of q.a || []){
      if (c.where) list = list.filter(d => (d.data()[c.where[0]] || []).includes(c.where[2]));
      if (c.order) list.sort((x, y) => (x.data()[c.order] > y.data()[c.order] ? 1 : -1) * (c.dir === 'desc' ? -1 : 1));
      if (c.from !== undefined) list = list.filter(d => String(d.data().q || '').startsWith(c.from));
      if (c.after) list = list.slice(list.findIndex(d => d.id === c.after) + 1);
      if (c.limit) list = list.slice(0, c.limit);
    }
    return {docs:list, empty:!list.length, metadata:meta};
  };
  FB.deleteDoc = ref => __odmowa(ref.path, null) ? odm() : (__pisane.push({typ:'delete', path:ref.path}), delete __db[ref.path], Promise.resolve());
  FB.runTransaction = async (db, fn) => {
    const pend = []; const r = await fn({get:async ref => snap(ref.path), set:(ref, d) => pend.push(['set', ref.path, d]), update:(ref, d) => pend.push(['update', ref.path, d]),
      delete:ref => pend.push(['delete', ref.path, null])});
    if (pend.some(x => __odmowa(x[1], x[2]))) await odm();
    pend.forEach(x => { if (x[0] === 'delete'){ __pisane.push({typ:'delete', path:x[1]}); delete __db[x[1]]; } else pisz(...x); }); return r;
  };
};
window.jedzenie = (n, brand, o) => ({n, brand, u:'g', k:100, b:10, w:5, t:1, f:0, pg:150, po:'1 kubek', q:phraseKey(n), src:'user', at:1, ...o});
"""

PRZYPADKI = []


CZWARTEK = '2026-12-03T20:00:00+01:00'   # stała data dla przypadków zależnych od dnia tygodnia


def przypadek(nazwa, baza=False, czas=None):
    def reg(js):
        PRZYPADKI.append((nazwa, js, baza, czas))
        return js
    return reg


# ---- E4-07: zmiana ilości ----
przypadek('E4-07: mleko B 3,4 i T 1,5 na 100 ml – wpis 10 ml zmieniony na 250 ml daje B 8,5 i T 3,8')(r"""() => {
  prod('mleko', {u:'ml', k:47, b:3.4, w:4.9, t:1.5});
  const e = dodaj('mleko', 10);
  eq(e.p100, {k:47, b:3.4, w:4.9, t:1.5}, 'wpis pamięta wartości na 100');
  eq(makro(zmien(e, 250)), [117.5, 8.5, 12.3, 3.8], 'po zmianie na 250 ml');
}""")

przypadek('E4-07: sos 5 g zmieniony na 100 g daje B 0,9; zmiana wartości produktu nie rusza wpisu')(r"""() => {
  const p = prod('sos', {k:120, b:0.9, w:20, t:3});
  const e = dodaj('sos', 5); eq(e.b, 0, 'B przy 5 g');
  p.b = 9; p.k = 500;   // późniejsza poprawka produktu
  openDietQty({meal:'sn', pid:'sos', entry:clone(e), entryId:e.id}); ok(document.querySelector('#sheet').textContent.includes('Wartości z wpisu'), 'opis „Wartości z wpisu”'); sheets.length = 0; renderSheet();
  eq(makro(zmien(e, 100)), [120, 0.9, 20, 3], 'po zmianie na 100 g');
}""")

przypadek('E4-07: stary wpis bez wartości na 100 liczy się jak dotąd')(r"""() => {
  prod('mleko', {u:'ml', k:47, b:3.4, w:4.9, t:1.5});
  const k = dietToday(); DAYS[k] = normalizeDay({meals:{sn:[{id:'st', pid:'mleko', n:'mleko', g:10, u:'ml', k:4.7, b:0.3, w:0.5, t:0.2, o:1}]}});
  const e = findEntry(k, 'st').e; ok(!('p100' in e), 'stary wpis nie dostaje p100 sam');
  eq(makro(zmien(e, 250)), [117.5, 7.5, 12.5, 5], 'liczone z liczb wpisu');
  ok(!('p100' in findEntry(k, 'st').e), 'po edycji nadal bez p100');
}""")

przypadek('E4-07: ta sama ilość nie zmienia liczb wpisu (także po mnożniku gotowego posiłku); kopie i gotowe posiłki niosą p100')(r"""() => {
  prod('x', {k:100, b:3.7, w:0, t:0});
  const e = dodaj('x', 100);
  const it = tplScale({items:[tplItem(e)]}, 0.5)[0];
  eq(it.p100, {k:100, b:3.7, w:0, t:0}, 'gotowy posiłek niesie p100');
  const k = dietToday(); (DAYS[k].meals.ob ||= []).push({...it, id:'sk', o:2});
  const s = findEntry(k, 'sk').e, przed = makro(s);
  eq(makro(zmien(s, s.g)), przed, 'zapis bez zmiany ilości');
  eq(makro(zmien(findEntry(k, 'sk').e, 100)), [100, 3.7, 0, 0], 'po zmianie ilości liczy z p100');
}""")

przypadek('E4-07: p100 z kopii – niepełne albo nieliczbowe jest pomijane, za duże przycięte')(r"""() => {
  const c = o => cleanEntry({id:'a', pid:'p', n:'n', g:10, k:1, b:1, w:1, t:1, ...o}).p100;
  eq(c({p100:{k:1, b:2, w:3}}), undefined, 'brak t');
  eq(c({p100:{k:'1', b:2, w:3, t:4}}), undefined, 'tekst');
  eq(c({p100:{k:-1, b:2, w:3, t:4}}), undefined, 'ujemne');
  eq(c({p100:'<img>'}), undefined, 'napis');
  eq(c({p100:{k:5000, b:200, w:3, t:4, zly:1}}), {k:900, b:100, w:3, t:4}, 'przycięte, bez obcych pól');
  eq(cleanEntry({id:'a', n:'n', g:null, k:1, b:1, w:1, t:1, p100:{k:1, b:1, w:1, t:1}}).p100, undefined, 'wpis bez gramów');
}""")

# ---- E4-08: cel zapisany z dniem ----
przypadek('Nagłówek posiłku pokazuje kcal i całe makro (B, W, T), nie tylko białko')(r"""() => {
  prod('owsiane', {k:370, b:13, w:60, t:7}); prod('chia', {k:490, b:17, w:8, t:31});
  dodaj('owsiane', 60); dodaj('chia', 10); ui.tab = 'dieta'; render();
  const h = [...document.querySelectorAll('#view .dt-meal')].find(x => x.querySelector('h2').textContent === 'Śniadanie').querySelector('.dt-meal-h .s').textContent;
  eq(h, '271 kcal B 10 · W 37 · T 7', 'nagłówek');
}""")

przypadek('E4-08: tydzień z celem 2500, potem zmiana na 2000 – minione dni zachowują oznaczenia i średni cel')(r"""() => {
  cele(2500); const pn = pnTydzienTemu();
  szybki(pn, 2500); szybki(shiftKey(pn, 1), 2400); szybki(shiftKey(pn, 2), 3000);
  const stan = () => { const w = dietWeek(pn); return [w.days.slice(0, 3).map(d => d.st), w.inGoal, w.goalN, w.gk]; };
  const przed = stan(); eq(przed, [['ok', 'ok', 'bad'], 2, 3, 2500], 'przed zmianą');
  cele(2000);
  eq(stan(), przed, 'po zmianie celu');
  eq(goalsFor(dietToday()).k, 2000, 'dziś nowy cel');
  eq(goalsFor(pn).k, 2500, 'miniony dzień');
}""")

przypadek('E4-08: dziś i dzień zaplanowany dostają nowy cel; dzień miniony bez zapisanego celu liczy się obecnym')(r"""() => {
  cele(2500); const t = dietToday(), jutro = shiftKey(t, 1), stary = shiftKey(t, -3);
  szybki(t, 500); szybki(jutro, 500);
  DAYS[stary] = normalizeDay({meals:{sn:[{id:'s', n:'s', k:2000, b:0, w:0, t:0, o:1}]}});
  szybki(stary, 100);   // kolejny wpis, nie pierwszy: dzień nie dostaje celu wstecz
  eq(DAYS[stary].cel, undefined, 'stary dzień bez celu');
  cele(2000);
  eq([DAYS[t].cel.g.k, DAYS[jutro].cel.g.k, goalsFor(stary).k], [2000, 2000, 2000], 'cele po zmianie');
  eq(LS.get('dz.dietDays', null)[jutro].cel.g.k, 2000, 'zapisane w pamięci przeglądarki');
}""")

przypadek('E4-08: dzień miniony trzyma też cele treningowe – ręczne „Trening” bierze zapisane')(r"""() => {
  cele(2500, 2800); const k = shiftKey(dietToday(), -2); szybki(k, 100);
  eq(goalsFor(k).k, 2500, 'odpoczynek'); cele(2000, 2200);
  DAYS[k].tr = true; eq([goalsFor(k).k, goalsFor(k).b], [2800, 150], 'trening: zapisane cele, brakujące białko ze zwykłych');
}""")

przypadek('E4-08: bez celów nic się nie zapisuje; cel ustawiony później tego samego dnia obejmuje dziś')(r"""() => {
  const t = dietToday(), w = shiftKey(t, -1); szybki(t, 100); szybki(w, 100);
  eq([DAYS[t].cel, DAYS[w].cel], [undefined, undefined], 'brak celu');
  cele(2300); eq([DAYS[t].cel.g.k, DAYS[w].cel], [2300, undefined], 'po ustawieniu celu');
}""")

przypadek('E4-08: gotowy posiłek, kopia dnia i kalkulator; scalanie i czyszczenie zachowują cel')(r"""() => {
  cele(2500); const t = dietToday(), a = shiftKey(t, -4), b = shiftKey(t, -5); szybki(t, 100);
  openSheet({type:'dietCopy', scope:'day', src:t, meal:null, tmeal:null, date:a, err:''}); ACT.dcGo(); eq(DAYS[a].cel.g.k, 2500, 'kopia na pusty miniony dzień');
  DIET.tpl['t-1'] = {id:'t-1', n:'Z', items:[tplItem(DAYS[t].meals.sn[0])], uses:0, last:0};
  openSheet({type:'dietAdd', meal:'sn', q:'', day:b}); ACT.tplOpen({dataset:{id:'t-1'}}); ACT.tplUse(); sheets.length = 0; renderSheet();
  eq(DAYS[b].cel.g.k, 2500, 'gotowy posiłek na pusty miniony dzień');
  openSheet({type:'dietCalc', wt:null, f:{sex:'m', by:'2000', h:'180', pal:'1.55', goal:'utr', kg:'80'}}); ACT.dcApply();
  ok(DIET.goals.k !== 2500 && DAYS[t].cel.g.k === DIET.goals.k && DAYS[a].cel.g.k === 2500, 'kalkulator odświeża tylko dziś: ' + JSON.stringify([DIET.goals.k, DAYS[t].cel.g.k, DAYS[a].cel.g.k]));
  eq(normalizeDay(clone(DAYS[a])).cel.g.k, 2500, 'normalizeDay');
  eq(mergeDays(DAYS[a], blankDay()).cel.g.k, 2500, 'mergeDays');
  eq(cleanCel({g:{k:'<b>'}, gt:null}), null, 'śmieci');
}""")

przypadek('E4-08 baza: cel idzie do dokumentu dnia razem z pierwszym wpisem; przed wczytaniem dni z bazy miniony dzień go nie dostaje', baza=True)(r"""async () => {
  baza(); DIET.goals = {k:2500, b:null, w:null, t:null}; const t = dietToday(), w = shiftKey(t, -1);
  szybki(t, 100); szybki(t, 100);
  const z = __zapisy.filter(x => x.path.endsWith('/diet/' + t));
  eq([z.length, z[0].data.cel.g.k, 'cel' in z[1].data], [2, 2500, false], 'cel tylko przy pierwszym zapisie');
  daysSeen = false; szybki(w, 100); eq(DAYS[w].cel, undefined, 'dni z bazy jeszcze nie przyszły');
  __zapisy.length = 0; cele(2000);
  eq(__zapisy.filter(x => x.path.endsWith('/diet/' + t)).map(x => x.data.cel.g.k), [2000], 'zmiana celu poprawia dzień dzisiejszy w bazie');
}""")

# ---- E4-12: błędy synchronizacji ----
przypadek('E4-12 baza: nieudany zapis dokumentu diety jest ponawiany po kilku sekundach, z jednym komunikatem', baza=True)(r"""async () => {
  baza(); __blad = 1; cele(2100); await sleep(900);
  eq(dok('t1').length, 1, 'pierwsza próba'); ok(document.querySelector('#toast').textContent.length > 0, 'jest komunikat');
  await sleep(2000); eq(dok('t1').length, 1, 'nie od razu');
  await sleep(4000); eq(dok('t1').length, 2, 'ponowienie'); eq(dok('t1')[1].data.goals.k, 2100, 'ta sama zmiana');
  await sleep(800); eq([dietFails, dietDirty], [0, false], 'po udanym zapisie spokój');
}""")

przypadek('E4-12 baza: zamknięcie konta i przełączenie na inne wysyłają czekające zmiany do właściwego konta', baza=True)(r"""async () => {
  baza(); cele(2100); setWater(dietToday(), 250, true);
  closeFolder();
  eq([dok('t1').length, __zapisy.filter(x => x.path === 'folders/t1/diet/' + dietToday()).length >= 1], [1, true], 'closeFolder');
  baza(); cele(2200); openFolder({id:'t2', name:'Drugie'});
  eq([dok('t1').length, dok('t1')[0].data.goals.k, dok('t2').length], [1, 2200, 0], 'openFolder innego konta');
  await sleep(900); eq(dok('t2').length, 0, 'nic nie przecieka do nowego konta');
}""")

przypadek('E4-12 baza: błąd zapisu po zamknięciu konta nie trafia do kolejki następnego', baza=True)(r"""async () => {
  baza(); __blad = 1; cele(2100); closeFolder(); await sleep(100);
  eq([dietDirty, dietGoalsDirty], [false, false], 'kolejka pusta');
  await sleep(5600); eq(__zapisy.length, 1, 'bez ponowienia');
}""")

przypadek('E4-12 baza: błąd nasłuchu dni i dokumentu diety daje komunikat (jeden na otwarcie konta)', baza=True)(r"""async () => {
  baza(); dietOpen('t1');
  const dni = __nasluch['folders/t1/diet'], t = document.querySelector('#toast');
  ok(dni && dni.length === 2, 'nasłuch dni ma funkcję błędu');
  t.textContent = ''; dni[1]({code:'unavailable'}); ok(t.textContent.includes('przestała się synchronizować z kontem') && !t.textContent.includes('unavailable') && !/bazą|folder|kod/.test(t.textContent), 'komunikat bez kodu i bez „bazy”: ' + t.textContent); ok(t.classList.contains('err'), 'błąd zostaje do stuknięcia'); eq(lastErr.code, 'unavailable', 'kod tylko w Ustawieniach');
  t.textContent = ''; __nasluch['folders/t1/data/diet'][1]({code:'permission-denied'}); eq([t.textContent, dietErr], ['', 'permission-denied'], 'drugi raz cicho, kod zapamiętany');
}""")


# ---- C2: tydzień, „Dziś trening?”, dodawanie ----
przypadek('E4-09: trzy dni po 2500 kcal i dziś 600 kcal – średnia 2500 z trzech dni, dziś poza licznikiem', czas=CZWARTEK)(r"""() => {
  cele(2500); const t = dietToday();
  for (const n of [3, 2, 1]) szybki(shiftKey(t, -n), 2500);
  szybki(t, 600);
  const w = dietWeek(t); eq([w.cnt, w.k, w.inGoal, w.goalN, w.now], [3, 2500, 3, 3, true], 'tydzień');
  eq(w.days[3].st, 'now', 'dziś');
  ui.tab = 'dieta'; render(); LS.set(DWK_KEY, true); render();
  const txt = document.querySelector('.dt-wk').textContent; ok(txt.includes('Śr. 2500 kcal · 3/3 dni w celu'), 'karta: ' + txt);
}""")

przypadek('E4-09: tylko dzisiejsze wpisy – bez średniej, z wyjaśnieniem', czas=CZWARTEK)(r"""() => {
  szybki(dietToday(), 600); const w = dietWeek(dietToday()); eq([w.cnt, w.k, w.now], [0, null, true], 'tydzień');
  ui.tab = 'dieta'; LS.set(DWK_KEY, true); render(); const txt = document.querySelector('.dt-wk').textContent;
  ok(txt.includes('policzę po zakończeniu dnia') && txt.includes('wejdzie do średniej'), 'karta: ' + txt);
}""")

przypadek('E4-10: „Dziś trening?” tylko przy 3 z 4 ostatnich tygodni, celach treningowych i braku wiedzy o dziś', czas=CZWARTEK)(r"""() => {
  cele(2500, 2800); const t = dietToday(), tr = n => { dayW(shiftKey(t, -n)).tr = true; };
  tr(7); tr(21); eq(trainAsk(), false, '2 z 4');
  SESS = [{id:'s', date:keyToDate(shiftKey(t, -28)).toISOString(), dur:1, ex:[]}]; eq(trainAsk(), true, '3 z 4 (w tym zapisany trening)');
  DIET.goalsT = {k:null, b:null, w:null, t:null}; eq(trainAsk(), false, 'bez celów treningowych'); DIET.goalsT = {k:2800, b:null, w:null, t:null};
  dayW(t).tr = false; eq(trainAsk(), false, 'dziś ustawiony ręcznie'); delete DAYS[t].tr;
  SESS.push({id:'d', date:new Date().toISOString(), dur:1, ex:[]}); eq(trainAsk(), false, 'dziś już trening'); SESS.pop();
  ui.tab = 'dieta'; render(); ok(document.querySelector('.dt-ask'), 'karta z pytaniem');
  ui.dietDay = shiftKey(t, -1); render(); ok(!document.querySelector('.dt-ask'), 'nie na innym dniu'); ui.dietDay = null; render();
  document.querySelector('[data-act="dietAsk"][data-v="0"]').click();
  eq([!!document.querySelector('.dt-ask'), DAYS[t] && DAYS[t].tr, goalsFor(t).k], [false, undefined, 2500], 'Nie');
  SESS.push({id:'d', date:new Date().toISOString(), dur:1, ex:[]}); eq(goalsFor(t).k, 2800, 'po „Nie” zapisany trening nadal się liczy'); SESS.pop();
  LS.del(askKey()); render(); document.querySelector('[data-act="dietAsk"][data-v="1"]').click();
  eq([DAYS[t].tr, goalsFor(t).k, !!document.querySelector('.dt-ask')], [true, 2800, false], 'Tak');
}""")

przypadek('E4-14: po dodaniu wraca lista tego samego posiłku z „Gotowe”; gotowy posiłek i szybki wpis tak samo; edycja zamyka')(r"""() => {
  prod('x', {k:100}); const t = dietToday();
  openSheet({type:'dietAdd', meal:'sn', q:'x', day:t}); openDietQty({meal:'sn', pid:'x', day:t}); topSheet().meal = 'ob'; ACT.dqSave();
  eq([sheets.length, topSheet().type, topSheet().meal, topSheet().q], [1, 'dietAdd', 'ob', ''], 'po produkcie');
  const f = () => [...document.querySelectorAll('#sheet .sheet-h button, #sheet .sheet-f button')].map(b => b.textContent);
  eq(f(), ['Gotowe'], 'przyciski'); ok(document.querySelector('#sheet .dt-done').textContent.includes('Dodano: x'), 'opis');
  openSheet({type:'dietQuick', meal:'ob', day:t, entryId:null, f:{n:'', k:'50', b:'', w:'', t:''}}); ACT.dkSave(); eq([sheets.length, topSheet().type], [1, 'dietAdd'], 'po szybkim wpisie');
  DIET.tpl['t-1'] = {id:'t-1', n:'Z', items:[tplItem(DAYS[t].meals.ob[0])], uses:0, last:0};
  topSheet().tab = 'g'; ACT.tplOpen({dataset:{id:'t-1'}}); ACT.tplUse(); eq([sheets.length, topSheet().type, topSheet().tab], [1, 'dietAdd', 'g'], 'po gotowym posiłku zostaje zakładka');
  ACT.dietDone(); eq(sheets.length, 0, 'Gotowe');
  const e = DAYS[t].meals.ob[0]; openDietQty({meal:'ob', pid:e.pid, entry:clone(e), entryId:e.id, day:t}); ACT.dqSave(); eq(sheets.length, 0, 'edycja wpisu zamyka');
}""")

przypadek('E4-14: po skanie „Skanuj następny” (także po ręcznym wpisaniu nieznanego kodu)')(r"""async () => {
  prod('s1', {ean:'5900000000015', k:100}); const t = dietToday(), f = () => [...document.querySelectorAll('#sheet .sheet-h button, #sheet .sheet-f button')].map(b => b.textContent);
  openSheet({type:'dietAdd', meal:'sn', q:'', day:t}); openSheet({type:'dietScan', meal:'sn', day:t, ean:'', busy:false});
  await scanResolve(topSheet(), '5900000000015'); eq(topSheet().type, 'dietQty', 'okno ilości'); ACT.dqSave();
  eq(f(), ['Gotowe', 'Skanuj następny'], 'pasek po skanie'); ok(document.activeElement.id !== 'dt-q', 'bez fokusu w szukaniu');
  document.querySelector('#sheet .sheet-f [data-act="dietScan"]').click(); eq([topSheet().type, topSheet().meal], ['dietScan', 'sn'], 'następny skan');
  await scanResolve(topSheet(), '5900000000022'); eq(topSheet().type, 'dietProd', 'nieznany kod');
  Object.assign(topSheet().f, {n:'Nowy', k:'200'}); ACT.dpSave(); eq(topSheet().type, 'dietQty', 'po zapisie produktu'); ACT.dqSave();
  eq(f(), ['Gotowe', 'Skanuj następny'], 'pasek po ręcznym');
}""")

przypadek('E4-14: „Skopiuj z wczoraj” przy pustym posiłku, z celem dnia i „Cofnij”')(r"""() => {
  cele(2000); const t = dietToday(), w = shiftKey(t, -1); prod('x', {k:100}); dodaj('x', 150, w);
  ui.tab = 'dieta'; render(); const b = document.querySelectorAll('[data-act="dietPrev"]'); eq([b.length, b[0].textContent, b[0].dataset.meal], [1, 'Skopiuj z wczoraj', 'sn'], 'przycisk tylko przy posiłku z wpisami wczoraj');
  sheets.length = 0; renderSheet(); b[0].click();
  eq([DAYS[t].meals.sn.length, DAYS[t].meals.sn[0].g, DAYS[t].meals.sn[0].id !== DAYS[w].meals.sn[0].id, DAYS[t].cel.g.k], [1, 150, true, 2000], 'kopia');
  eq(document.querySelectorAll('[data-act="dietPrev"]').length, 0, 'znika po skopiowaniu');
  ACT.toastUndo(); eq([DAYS[t].meals.sn.length, DAYS[w].meals.sn.length], [0, 1], 'cofnięte');
}""")


# ---- C3: wiarygodność danych ze skanera ----
przypadek('E4-01: 50 kcal przy B 10, W 60, T 20 – ostrzeżenie w oknie ilości i brak wysyłki, dopóki formularz nie potwierdzi', baza=True)(r"""async () => {
  const e = '5900000000008'; skaner({}, {[e]:offP('Dziwny napój', 50, 10, 60, 20, {quantity:'500 ml'})});
  const s = await skanuj(e); eq(s.type, 'dietQty', 'okno ilości'); ok(okno().includes('Wartości się nie sumują'), 'ostrzeżenie'); ok(okno().includes('Edytuj produkt'), 'podpowiedź, co zrobić');
  ACT.dqSave(); eq(__foods.length, 0, 'nie wysłane do wspólnej bazy'); ok(inMine(e), 'jest w „Moich”');
  sheets.length = 0; openDietQty({meal:'sn', pid:e}); ACT.dqSave(); eq(__foods.length, 0, 'drugie dodanie też nie wysyła');
  sheets.length = 0; openDietQty({meal:'sn', pid:e}); ACT.dqEditProd(); ok(okno().includes('trafi do wspólnej bazy'), 'formularz uprzedza'); ACT.dpSave(); await sleep(30);
  eq(__foods.map(z => [z.path, z.data.src, z.data.k]), [['foods/' + e, 'user', 50]], 'po zapisaniu formularza wysłane');
}""")

przypadek('E4-01: potwierdzenie w formularzu przed pierwszym dodaniem; poprawny produkt z OFF idzie do bazy od razu', baza=True)(r"""async () => {
  const e = '5900000000008', d = '5901234123457'; skaner({}, {[e]:offP('Dziwny', 50, 10, 60, 20), [d]:offP('Skyr', 64, 12, 4, 0)});
  await skanuj(e); ACT.dqEditProd(); topSheet().f.k = '460'; ACT.dpSave(); eq(__foods.length, 0, 'przed „Dodaj” nic'); eq(topSheet().type, 'dietQty', 'z powrotem okno ilości');
  ok(!okno().includes('Wartości się nie sumują'), 'po poprawce bez ostrzeżenia'); ACT.dqSave(); eq(__foods.map(z => [z.data.src, z.data.k]), [['user', 460]], 'wysłane poprawione');
  __foods.length = 0; await skanuj(d); ok(!okno().includes('nie sumują'), 'bez ostrzeżenia'); ok(okno().includes('Dane: Open Food Facts (ODbL)'), 'napis OFF – pobrało to urządzenie');
  ACT.dqSave(); eq(__foods.map(z => z.data.src), ['off'], 'wysłane jako off');
}""")

przypadek('E4-02 i E4-04: dane ze wspólnej bazy – „niepotwierdzone”, bez napisu OFF; karta z wartościami OFF i „Użyj tych”', baza=True)(r"""async () => {
  const a = '5900000000008', b = '5901234123457', c = '4006381333931';
  const doc = (n, k, extra) => ({n, brand:'', u:'g', k, b:10, w:10, t:5, f:0, pg:null, po:'', q:n, at:1, ...extra});
  skaner({[a]:doc('Reczny', 300, {src:'user'}), [b]:doc('NibyOff', 125, {src:'off'}), [c]:doc('Glosowany', 125, {src:'user', fw:'w_0123456789ab', cw:3})},
    {[a]:offP('Z OFF', 125, 10, 10, 5), [b]:offP('Z OFF', 125, 10, 10, 5), [c]:offP('Z OFF', 400, 1, 1, 1)});
  await skanuj(a); ok(okno().includes('dodane przez użytkownika, niepotwierdzone'), 'napis „niepotwierdzone”'); ok(!okno().includes('Dane: Open Food Facts'), 'bez napisu OFF');
  const k = document.querySelector('#sheet .offcard'); ok(k && k.textContent.includes('125 kcal'), 'karta z wartościami OFF');
  ACT.offUse(); ok(!document.querySelector('#sheet .offcard'), 'karta znika'); ok(okno().includes('Dane: Open Food Facts (ODbL)'), 'teraz dane z OFF'); ok(!okno().includes('niepotwierdzone'), 'bez „niepotwierdzone”');
  eq(prodOf(a).k, 125, 'wartości OFF'); eq(prodOf(a).n, 'Reczny', 'nazwa zostaje');
  await fixLoad(a, true); eq(prodOf(a).k, 125, 'odczyt wspólnej bazy w tle nie cofa wyboru');
  topSheet().g = 200; ACT.dqSave(); eq(DAYS[dietToday()].meals.sn.slice(-1)[0].k, 250, 'wpis z wartości OFF'); eq(__foods.length, 0, 'nic nie wysłane do bazy');
  await skanuj(b); ok(okno().includes('Wspólna baza'), 'źródło „off” z bazy → „Wspólna baza”'); ok(!okno().includes('Dane: Open Food Facts'), 'bez napisu OFF'); ok(!okno().includes('niepotwierdzone'), 'bez „niepotwierdzone”');
  ok(!document.querySelector('#sheet .offcard'), 'zgodne wartości – bez karty');
  await skanuj(c); ok(!okno().includes('niepotwierdzone') && !document.querySelector('#sheet .offcard'), 'potwierdzone głosami: bez napisu i karty'); ok(okno().includes('Wspólna baza, poprawione przez użytkowników'), 'opis');
}""")

przypadek('E4-05: kody sklepowe – bez szukania i zapisu we wspólnej bazie, produkt tylko w „Moich”', baza=True)(r"""async () => {
  ok(storeEan('2012345123458'), 'EAN-13 na 2'); ok(storeEan('20012342'), 'EAN-8 na 2'); ok(storeEan('01234565'), 'EAN-8 na 0');
  ok(!storeEan('5900000000008') && !storeEan('0012345678905') && !storeEan('59001236'), 'zwykłe kody');
  for (const e of ['2012345123458', '20012342']){
    skaner({[e]:{n:'Obcy', u:'g', k:1, b:0, w:0, t:0, src:'user'}});
    const s = await skanuj(e); eq(s.type, 'dietProd', 'ręczny formularz'); ok(okno().includes('Kod sklepowy'), 'komunikat'); eq(__czytane, [], 'wspólnej bazy nie czytamy');
    Object.assign(topSheet().f, {n:'Bułka ' + e, k:'250', b:'8', w:'50', t:'2'}); ACT.dpSave(); eq(topSheet().type, 'dietQty', 'okno ilości'); ok(okno().includes('Kod sklepowy'), 'komunikat w oknie ilości');
    ACT.dqSave(); await sleep(30); eq(__foods.length, 0, 'bez zapisu'); eq(__czytane, [], 'bez odczytu'); ok(inMine(e), 'w „Moich”');
    await skanuj(e); eq(topSheet().type, 'dietQty', 'drugi skan – z „Moich”'); ACT.dqEditProd(); ok(!document.querySelector('#dp-rep'), 'bez zgłaszania poprawki');
  }
  const e = '2900000000007'; skaner({}, {[e]:offP('Ser na wagę', 50, 10, 60, 20)});
  await skanuj(e); ok(okno().includes('Wartości się nie sumują') && okno().includes('Kod sklepowy'), 'z OFF: ostrzeżenie i kod sklepowy'); ok(!okno().includes('Do wspólnej bazy'), 'bez obietnicy wysyłki'); ACT.dqSave(); eq(__foods.length, 0, 'bez zapisu');
}""")

przypadek('E4-17: jednostka z opisu opakowania – liczy się pierwsza')(r"""() => {
  const u = q => offToProd('5900000000008', {quantity:q, nutriments:{}}).u;
  eq(['500 ml (460 g)', '250g (2 x 125 g)', '1,5 l', '6 x 330 ml', '400 g (240 ml)', '33 cl', '1 kg', ''].map(u), ['ml', 'g', 'ml', 'ml', 'g', 'ml', 'g', 'g'], 'jednostki');
  eq(offToProd('5900000000008', {serving_size:'200 ml', nutriments:{}}).u, 'ml', 'z porcji, gdy brak opakowania');
}""")


# ---- C5: wspólna baza i zgłoszenia poprawek ----
przypadek('C5: zgłoszenie zawiera wartości zaokrąglone, bez porcji')(r'''() => {
  eq(fixData('w', {u:'g', k:150.4, b:12.54, w:'60.1', t:6, pg:50, po:'x'}), {u:'g', k:150, b:12.5, w:60.1, t:6, f:0}, 'zaokrąglone, bez porcji');
  eq(fixData('n', {n:'  Skyr ', brand:'Piątnica ', k:1}), {n:'Skyr', brand:'Piątnica'}, 'nazwa i marka');
  eq(repId('5900000000008', 'w', 't1'), '5900000000008_w_t1', 'id zgłoszenia jak w regułach');
}''')

przypadek('E4-16: sama porcja nie jest różnicą; wartości i nazwa – tak')(r'''() => {
  const a = jedzenie('Skyr', 'P'), b = {...a, pg:200, po:'duży kubek'};
  eq(fixDiff(a, b), [], 'tylko porcja'); eq(fixCanon('w', a), fixCanon('w', b), 'ta sama wersja');
  eq(fixDiff({...a, k:110}, a).map(d => d.field), ['k'], 'kalorie'); eq(fixDiff({...a, n:'Skyr 2'}, a).map(d => d.kind), ['n'], 'nazwa');
}''')

przypadek('E4-15 baza: szukanie po dowolnym słowie nazwy albo marki; fałszywe słowa w bazie nie pokazują produktu', baza=True)(r'''async () => {
  const w = searchWords('Skyr naturalny', 'Piątnica');
  for (const x of ['skyr', 'naturalny', 'natu', 'piatnica', 'pia']) ok(w.includes(x), 'słowo ' + x + ': ' + w);
  const dlugie = searchWords(Array.from({length:12}, (_, i) => 'abcdefghijklmn' + i).join(' '), 'zzz');
  ok(dlugie.length <= 100 && dlugie.join('').length <= 1500 && dlugie.includes('zzz'), 'limit, całe słowa mają pierwszeństwo: ' + dlugie.length);
  chmura({'foods/5900000000008':jedzenie('Skyr naturalny', 'Piątnica', {s:w}), 'foods/5900000000015':jedzenie('Baton', 'Inny', {s:['piatnica', 'naturalny']})});
  LS.set('dz.sBack', true);
  for (const fraza of ['piątnica', 'natural', 'skyr piąt']){
    sheets.length = 0; openSheet({type:'dietAdd', meal:'sn', q:'', day:dietToday()}); const s = topSheet(); s.q = fraza; sharedSearch(); fillDietList(); await sleep(600);
    const t = document.querySelector('#dt-list').textContent; ok(t.includes('Skyr naturalny'), fraza + ': ' + t); ok(!t.includes('Baton'), 'bez fałszywego dopasowania: ' + t);
  }
  ok(__zapytania.some(q => q.a.some(c => c.where && c.where[1] === 'array-contains')) && __zapytania.every(q => q.a.some(c => c.limit === 30)), 'dwa zapytania z limitem 30');
}''')

przypadek('C5 baza: nowy produkt idzie z wpisem users i słowami; bez konta nic; przy starych regułach druga próba bez „s”', baza=True)(r'''async () => {
  chmura(); const p = cleanProd({id:'5900000000008', ean:'5900000000008', n:'Skyr naturalny', brand:'Piątnica', u:'g', k:60, b:12, w:4, t:0, src:'scan'});
  sharedPut(p, 'off'); await sleep(30);
  eq(__pisane.map(x => x.path), ['users/u1', 'foods/5900000000008'], 'kolejność zapisów'); eq(__pisane[0].data, {fid:'t1'}, 'konto');
  ok(__pisane[1].data.s.includes('piatnica'), 'słowa');
  sharedPut({...p, ean:'5900000000015'}, 'off'); await sleep(30); eq(__pisane.filter(x => x.path === 'users/u1').length, 1, 'wpis users tylko raz');
  __pisane.length = 0; __odmowa = (path, d) => path.startsWith('users/') || (path.startsWith('foods/') && 's' in d); LS.del('dz.userFid');
  sharedPut({...p, ean:'5900000000022'}, 'off'); await sleep(30);
  eq(__pisane.map(x => [x.path, 's' in x.data]), [['foods/5900000000022', false]], 'stare reguły');
  __pisane.length = 0; __odmowa = () => false; FOLDER = null; sharedPut({...p, ean:'5900000000039'}, 'off'); await sleep(30);
  eq([__pisane.length, (await fixSend('5900000000008', 'w', p)).st], [0, 'err'], 'bez konta');
}''')

przypadek('C5 baza: poprawka zgłasza się tylko po zaznaczeniu; zgłoszenie bez porcji nie zmienia produktu', baza=True)(r'''async () => {
  const E = '5900000000008', F = 'foods/' + E, R = 'reports/' + E + '_w_t1'; chmura({[F]:jedzenie('Skyr', 'P')});
  prod(E, {ean:E, n:'Skyr', brand:'P', k:100, b:10, w:5, t:1, pg:150, po:'1 kubek', src:'scan'});
  openDietQty({meal:'sn', pid:E, day:dietToday()}); ACT.dqEditProd();
  const cb = document.querySelector('#dp-rep'); ok(cb && !cb.checked, 'pole domyślnie odznaczone'); ok(okno().includes('Sprawdzi ją właściciel'), 'opis');
  Object.assign(topSheet().f, {k:'110'}); ACT.dpSave(); await sleep(60);
  eq(__pisane.filter(x => x.path.startsWith('reports/')).length, 0, 'bez zaznaczenia nic nie idzie'); eq(DIET.mine.find(p => p.id === E).k, 110, 'u mnie od razu');
  openDietQty({meal:'sn', pid:E, day:dietToday()}); ACT.dqEditProd(); Object.assign(topSheet().f, {k:'120', pg:'999', po:'moje'}); topSheet().rep = true; ACT.dpSave(); await sleep(80);
  ok(R in __db, 'zgłoszenie: ' + Object.keys(__db)); eq(Object.keys(__db[R]).sort(), ['at', 'b', 'ean', 'f', 'k', 'kind', 't', 'u', 'w'], 'bez porcji'); eq(__db[R].k, 120, 'moja wartość');
  eq([__db[F].k, __db[F].pg], [100, 150], 'wspólna baza bez zmian'); ok(__pisane.some(x => x.path === 'users/u1'), 'wpis konta przed zgłoszeniem');
}''')

przypadek('C5 baza: karta „czeka na sprawdzenie”, bez ponownego zgłaszania tego samego; wycofanie', baza=True)(r'''async () => {
  const E = '5900000000008', F = 'foods/' + E, R = 'reports/' + E + '_w_t1';
  chmura({[F]:jedzenie('Skyr', 'P'), [R]:{ean:E, kind:'w', u:'g', k:110, b:10, w:5, t:1, f:0, at:1}}); LS.set('dz.userFid', 'u1:t1');
  prod(E, {ean:E, n:'Skyr', brand:'P', k:110, b:10, w:5, t:1, src:'scan'});
  openDietQty({meal:'sn', pid:E, day:dietToday()}); await fixLoad(E, true); fixPaint();
  ok(okno().includes('Twoja poprawka czeka na sprawdzenie'), 'karta: ' + okno()); ok(!document.querySelector('#sheet [data-act="fixMine"]'), 'to samo czeka – bez „Zgłoś moje”');
  ACT.fixWithdraw({dataset:{kind:'w'}}); await sleep(60);
  ok(!(R in __db), 'wycofane'); ok(!okno().includes('czeka na sprawdzenie'), 'karta znika'); ok(document.querySelector('#sheet [data-act="fixMine"]'), 'można zgłosić ponownie');
  LS.del('dz.userFid'); await fixLoad(E, true); ok(!__pisane.some(x => x.path === 'users/u1'), 'samo otwarcie produktu nie zapisuje konta');
}''')

przypadek('C5 baza: ekran „Zgłoszenia” tylko dla konta właściciela; zatwierdzenie zmienia produkt i usuwa zgłoszenie', baza=True)(r'''async () => {
  const E = '5900000000008', F = 'foods/' + E, RW = E + '_w_t1', RN = E + '_n_t2';
  chmura({[F]:jedzenie('Skyr', 'P'), ['reports/' + RW]:{ean:E, kind:'w', u:'g', k:120, b:10, w:5, t:1, f:0, at:1}, ['reports/' + RN]:{ean:E, kind:'n', n:'Skyr Naturalny', brand:'Piątnica', at:2}});
  sheets.length = 0; openSheet({type:'settings'}); ok(!document.querySelector('#sheet [data-act="repOpen"]'), 'zwykłe konto bez przycisku');
  ACT.repOpen(); ok(topSheet().type !== 'reports', 'zwykłe konto nie otwiera');
  FOLDER = {id:OWNER_FID, name:'Admin'}; sheets.length = 0; openSheet({type:'settings'}); ok(document.querySelector('#sheet [data-act="repOpen"]'), 'właściciel ma przycisk');
  ACT.repOpen(); await sleep(80);
  ok(okno().includes('kcal: 100 → 120') && okno().includes('Skyr Naturalny'), 'lista: ' + okno());
  ok(__zapytania.some(q => q.path === 'reports' && q.a.some(x => x.order === 'at') && q.a.some(x => x.limit === 50)), 'najstarsze, do 50');
  __pisane.length = 0; eq(await repApprove(RW), true, 'zatwierdzone');
  eq([__db[F].k, __db[F].pg, __db[F].po, __db[F].src], [120, 150, '1 kubek', 'user'], 'wartości z zgłoszenia, porcja i źródło bez zmian'); ok(__db[F].vf > 0, 'znacznik sprawdzenia');
  ok(!(('reports/' + RW) in __db), 'zgłoszenie usunięte');
  eq(Object.keys(__pisane.find(x => x.typ === 'update' && x.path === F).data).sort(), ['at', 'b', 'f', 'k', 't', 'u', 'vf', 'w'], 'tylko pola dozwolone w regułach');
  eq(await repApprove(RN), true, 'nazwa'); eq([__db[F].n, __db[F].brand, __db[F].q], ['Skyr Naturalny', 'Piątnica', 'skyr naturalny'], 'nazwa z q'); ok(__db[F].s.includes('piatnica'), 'słowa');
  sheets.length = 0; ok(srcLabel(fromShared(E, __db[F])) === 'Wspólna baza – sprawdzone', 'opis po zatwierdzeniu: ' + srcLabel(fromShared(E, __db[F])));
  __db['reports/x_w_t1'] = {ean:'5900000000015', kind:'w', u:'g', k:1, b:0, w:0, t:0, f:0, at:3}; REP.items = [{id:'x_w_t1', ean:'5900000000015', kind:'w', food:null}];
  eq(await repApprove('x_w_t1'), false, 'produktu nie ma – bez zmian');
}''')

przypadek('E4-16 baza: „Użyj wspólnych” nie rusza mojej porcji', baza=True)(r'''async () => {
  const E = '5900000000008', F = 'foods/' + E; chmura({[F]:jedzenie('Skyr', 'P')});
  prod(E, {ean:E, n:'Skyr', brand:'P', k:90, b:10, w:5, t:1, pg:77, po:'moja łyżka', src:'scan'});
  openDietQty({meal:'sn', pid:E, day:dietToday()}); await fixLoad(E, true); fixPaint();
  ok(okno().includes('różnią się od wspólnej bazy'), 'karta różnic: ' + okno());
  ACT.fixUse(); const m = DIET.mine.find(p => p.id === E); eq([m.k, m.pg, m.po], [100, 77, 'moja łyżka'], 'wartości wspólne, porcja moja');
}''')

przypadek('C5 baza: stare produkty dostają słowa wyszukiwania raz na urządzenie; przy odmowie próbujemy później', baza=True)(r'''async () => {
  const docs = {}; for (let i = 0; i < 35; i++) docs['foods/59000000' + String(10000 + i)] = jedzenie('Produkt ' + i, 'Marka', {at:i});
  docs['foods/5900000099999'] = jedzenie('Nowy', '', {at:99, s:['nowy']});
  chmura(docs); __odmowa = (p, d) => p.startsWith('foods/'); await sharedBackfill();
  eq([LS.get('dz.sBack', false), __pisane.filter(x => x.typ === 'update').length], [false, 0], 'stare reguły: bez znacznika');
  backRun = null; __odmowa = () => false; const upd = FB.updateDoc; let raz = true;
  FB.updateDoc = (ref, d) => raz ? (raz = false, Promise.reject({code:'timeout'})) : upd(ref, d); await sharedBackfill();
  eq(LS.get('dz.sBack', false), false, 'jeden zapis nie doszedł: bez znacznika'); __db['foods/5900000010000'].s = undefined; delete __db['foods/5900000010000'].s;
  backRun = null; FB.updateDoc = upd; await sharedBackfill();
  const u = __pisane.filter(x => x.typ === 'update'); eq([u.length, LS.get('dz.sBack', false)], [35, true], 'wszystkie bez „s”, dwie strony, brakujący przy drugim podejściu');
  ok(u.every(x => Object.keys(x.data).join() === 's' && x.data.s.includes('marka')), 'tylko pole s');
}''')

# ---- D4 (E4-11): trend masy dopiero od 3 pomiarów w każdym z dwóch tygodni; kalkulator nie bierze starego pomiaru ----
przypadek('E4-11: dwa pomiary (80 dziś, 82 tydzień temu) – bez trendu, napis ilu pomiarów brakuje', czas=CZWARTEK)(r"""() => {
  const t = dietToday(); DIET.wt = {[t]:80, [shiftKey(t, -7)]:82};
  eq(wtTrend(t), null, 'trend z dwóch ważeń');
  const h = wtCard(); ok(!h.includes('kg/tydz.'), 'karta bez trendu');
  ok(h.includes('brakuje 2 pomiarów z ostatnich 7 dni i 2 z poprzednich 7 dni'), 'ile brakuje: ' + h.match(/wt-tr">.*?<\/p>/)[0]);
  eq([wtAvg7(t), wtAvg7(shiftKey(t, -7))], [80, 82], 'średnie 7 dni bez zmian');
}""")

przypadek('E4-11: po trzy pomiary w dwóch tygodniach – trend; granice okien to 6, 7 i 13 dni wstecz', czas=CZWARTEK)(r"""() => {
  const t = dietToday(), d = n => shiftKey(t, -n);
  DIET.wt = {[t]:80, [d(1)]:80.3, [d(6)]:79.7, [d(7)]:82, [d(8)]:82.3, [d(13)]:81.7};
  eq(Math.round(wtTrend(t) * 10) / 10, -2, 'trend');
  ok(wtCard().includes('Trend: <b>−2,0 kg/tydz.</b>'), 'karta z trendem'); ok(!wtCard().includes('brakuje'), 'bez napisu o brakach');
  delete DIET.wt[d(13)]; DIET.wt[d(14)] = 81.7;   // 14 dni temu to już poza porównaniem
  eq(wtTrend(t), null, 'dwa pomiary w poprzednim tygodniu');
  ok(wtCard().includes('brakuje 1 pomiaru z poprzednich 7 dni.'), 'jeden brakujący z poprzednich');
  DIET.wt[d(13)] = 81.7; delete DIET.wt[d(6)];
  ok(wtCard().includes('brakuje 1 pomiaru z ostatnich 7 dni.'), 'jeden brakujący z ostatnich');
  DIET.wt = {[d(200)]:82};
  ok(wtCard().includes('brakuje 3 pomiarów z ostatnich 7 dni i 3 z poprzednich 7 dni'), 'tylko stary pomiar');
}""")

przypadek('E4-11: karta „Tydzień” w diecie – zmiana wagi tylko od 3 pomiarów w każdym tygodniu', czas=CZWARTEK)(r"""() => {
  LS.set(DWK_KEY, true); const t = dietToday(), d = n => shiftKey(t, -n);
  const karta = k => { const e = document.createElement('div'); e.innerHTML = dietWeekCard(k); return e.textContent; };
  ok(!karta(t).includes('Waga'), 'bez pomiarów nie ma linii o wadze');
  DIET.wt = {[t]:80, [d(7)]:82};
  ok(!karta(t).includes('kg w tym tygodniu'), 'z dwóch ważeń bez zmiany');
  ok(karta(t).includes('brakuje 2 pomiarów z ostatnich 7 dni i 2 z poprzednich 7 dni'), 'ile brakuje: ' + karta(t));
  DIET.wt = {[t]:80, [d(1)]:80, [d(2)]:80, [d(7)]:82, [d(8)]:82, [d(9)]:82};
  ok(karta(t).includes('Waga (średnia 7 dni): −2,0 kg w tym tygodniu'), 'zmiana: ' + karta(t));
  const nd = shiftKey(t, -4);   // niedziela poprzedniego tygodnia (dziś czwartek)
  DIET.wt = {[nd]:80};
  ok(karta(nd).includes('brakuje 2 pomiarów z tego tygodnia i 3 z poprzedniego'), 'miniony tydzień: ' + karta(nd));
}""")

przypadek('E4-11: pomiar sprzed 200 dni – kalkulator pyta o aktualną masę z datą ostatniego pomiaru; „Ustaw jako cele” zapisuje ją na dziś', czas=CZWARTEK)(r"""() => {
  const t = dietToday(), stary = shiftKey(t, -200); DIET.wt = {[stary]:95}; DIET.prof = cleanProf({sex:'m', by:2000, h:180, pal:'1.55', goal:'utr'});
  eq(calcWeight(), null, 'stary pomiar nie idzie do wzoru');
  ACT.dietCalc(); const pole = () => document.querySelector('#dc-kg');
  ok(pole() && pole().value === '', 'puste pole na aktualną masę'); ok(document.querySelector('#dc-apply').disabled, 'bez masy nie ma wyniku');
  const data = fmtDate(keyToDate(stary), {day:'numeric', month:'long', year:'numeric'});
  ok(data.includes('2026') && okno().includes('Ostatni pomiar: ' + data + ' (95,0 kg)'), 'data ostatniego pomiaru: ' + data);
  closeSheet(); eq(DIET.wt, {[stary]:95}, '„Anuluj” nie dodaje pomiaru');
  ACT.dietCalc(); topSheet().f.kg = '80'; ACT.dcApply();
  eq(DIET.wt, {[stary]:95, [t]:80}, 'aktualna masa = pomiar na dziś, stary zostaje');
  eq(DIET.goals, {k:2790, b:145, w:375, t:80}, 'cele z 80 kg (BMR 1800)');
}""")

przypadek('E4-11: pomiar sprzed 14 dni kalkulator bierze, sprzed 15 już nie; bez pomiarów pole jak dotąd', czas=CZWARTEK)(r"""() => {
  const t = dietToday(), d = n => shiftKey(t, -n);
  DIET.wt = {[d(14)]:82}; eq(calcWeight().kg, 82, '14 dni'); ok(calcWeight().txt.startsWith('z ostatniego pomiaru'), 'opis');
  ACT.dietCalc(); ok(!document.querySelector('#dc-kg') && okno().includes('z ostatniego pomiaru'), 'bez pola'); sheets.length = 0; renderSheet();
  DIET.wt = {[d(15)]:82}; eq(calcWeight(), null, '15 dni');
  ACT.dietCalc(); ok(document.querySelector('#dc-kg') && okno().includes('starszy niż 14 dni'), 'pole z podpowiedzią'); sheets.length = 0; renderSheet();
  DIET.wt = {[d(1)]:80, [d(3)]:81, [d(40)]:90}; eq(calcWeight(), {kg:80.5, txt:'z średniej 7 dni: 80,5 kg'}, 'świeże pomiary: średnia');
  DIET.wt = {}; eq(calcWeight(), null, 'brak pomiarów');
  ACT.dietCalc(); ok(document.querySelector('#dc-kg') && !okno().includes('Ostatni pomiar') && okno().includes('Zapiszę ją jako pomiar na dziś.'), 'pole bez daty');
}""")


def main():
    html = (REPO / 'zrodla' / 'dist' / 'index.html')
    if not html.exists():
        sys.exit('Brak zrodla/dist/index.html – uruchom najpierw: python3 -I zrodla/build.py')
    strona = dymny.SZKIELET + html.read_text(encoding='utf-8') + '</body></html>'
    bledne = 0
    with sync_playwright() as pw:
        opcje = {'args': ['--no-sandbox']}
        chrome = os.environ.get('DZIENNIK_CHROME') or ('/usr/bin/google-chrome' if not os.environ.get('CI') and Path('/usr/bin/google-chrome').exists() else None)
        if chrome:
            opcje['executable_path'] = chrome
        browser = pw.chromium.launch(**opcje)
        for nazwa, js, baza, czas in PRZYPADKI:
            ctx = browser.new_context(locale='pl-PL', timezone_id='Europe/Warsaw', viewport={'width': 390, 'height': 844})
            page = ctx.new_page()
            bledy = []
            if czas:
                page.clock.set_fixed_time(czas)
            page.on('pageerror', lambda e: bledy.append(str(e)))
            page.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html; charset=utf-8', body=strona)
                       if route.request.url == BASE else route.abort())
            try:
                page.goto(BASE, wait_until='load')
                page.evaluate('() => localStorage.clear()')
                page.goto(BASE, wait_until='load')
                if baza:
                    page.evaluate(dymny.SZTUCZNY_FIREBASE)
                page.evaluate('() => {' + POMOCNIKI + '}')
                page.evaluate(js)
                assert not bledy, 'błąd strony: ' + ' | '.join(bledy)
                print(f'  ok    {nazwa}')
            except Exception as e:
                bledne += 1
                print(f'  BŁĄD  {nazwa}\n        {str(e).splitlines()[0][:400]}')
            finally:
                ctx.close()
        browser.close()
    print(f'Przypadki: {len(PRZYPADKI)}, błędne: {bledne}')
    sys.exit(1 if bledne else 0)


if __name__ == '__main__':
    main()
