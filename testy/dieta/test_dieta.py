#!/usr/bin/env python3
"""Testy logiki diety (C1: przeliczanie przy zmianie ilości, cel zapisany z dniem, błędy synchronizacji;
C2: tydzień bez dzisiejszego dnia, „Dziś trening?”, powrót na listę po dodaniu;
C3: wiarygodność danych ze skanera i wspólnej bazy), na sztucznych danych.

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
  t.textContent = ''; dni[1]({code:'unavailable'}); ok(t.textContent.includes('przestała się synchronizować') && t.textContent.includes('unavailable'), 'komunikat: ' + t.textContent);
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
