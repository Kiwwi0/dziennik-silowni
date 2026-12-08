#!/usr/bin/env python3
"""Testy logiki podpowiedzi progresji i ciężarów startowych (B4), na sztucznych danych.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/progresja/test_progresja.py
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium i woła funkcje strony bezpośrednio (progSuggest,
startWorkoutFrom, ACT/BIND, normalize, importSanitize, shareSanitize) – bez klikania po ekranach i bez Firebase.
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

# Pomocniki w stronie: BAR = sztanga (krok 2,5), CABLE = wyciąg (krok 2,5), DB = hantle (krok 1/2), OTHER = drugie ćwiczenie.
POMOCNIKI = r"""
window.BAR = 'Barbell_Squat'; window.CABLE = 'Triceps_Pushdown'; window.DB = 'Side_Lateral_Raise'; window.CURL = 'Barbell_Curl';
// seria z historii: [kg, powtórzenia, zapas?]
window.L = (...sets) => ({date:'2026-01-10T10:00:00.000Z', mode:'reps', sets:sets.map(([kg, reps, rir]) => ({kg, reps, ...(rir != null ? {rir} : {})}))});
// ćwiczenie w treningu: cele [obecny, bazowy?]
window.X = (exId, ...tgt) => ({key:'k', exId, mode:'reps', sets:tgt.map(t => Array.isArray(t) ? {tReps:t[0], tBase:t[1], done:false} : {tReps:t, done:false})});
window.sess = (id, date, exId, sets) => ({id, date, dur:600, planId:'P', planName:'P', dayId:'P', dayName:'P', ex:[{exId, name:exId, mode:'reps', sets:sets.map(([kg, reps, rir]) => ({kg, reps, ...(rir != null ? {rir} : {})}))}]});
window.item = (exId, sets, extra = {}) => ({...newItem(exId), id:'it_' + exId.replace(/[^A-Za-z]/g, '').slice(0, 20), sets:sets.map(([reps, kg, bReps]) => ({reps, kg, ...(bReps != null ? {bReps} : {})})), ...extra});
window.plan = (...items) => { S.plans = [{id:'P', name:'Test', items}]; return S.plans[0]; };
window.start = () => { startWorkoutFrom(S.plans[0]); return ACTIVE; };
window.pola = (i = 0) => ACTIVE.ex[i].sets.map(s => s.kg);
window.rada = (i = 0) => { const el = document.querySelectorAll('#workout .wex')[i].querySelector('.prog'); return el ? el.textContent : ''; };
window.ustaw = () => { const b = document.querySelector('#workout .prog [data-act="wProg"]'); if (!b) throw new Error('brak przycisku „Ustaw”'); b.click(); };
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
// ręczne wpisanie w polu edytora planu (ta sama droga co BIND.pset)
window.wpisz = (it, si, f, value) => BIND.pset({dataset:{plan:'P', item:it.id, i:String(si), f}, value:String(value)});
"""

PRZYPADKI = []


def przypadek(nazwa):
    def reg(js):
        PRZYPADKI.append((nazwa, js))
        return js
    return reg


przypadek('1: różne ciężary 60/70/80 w komplecie: „+2,5 kg w każdej serii”, „Ustaw” seria po serii')(r"""() => {
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', BAR, [[60, 12], [70, 10], [80, 8]])];
  plan(item(BAR, [[12, null], [10, null], [8, null]])); start();
  eq(pola(), [60, 70, 80], 'pola na starcie');
  ok(rada().includes('+2,5 kg w każdej serii'), 'rada: ' + rada());
  ustaw(); eq(pola(), [62.5, 72.5, 82.5], 'po „Ustaw”');
}""")

przypadek('1b: „Ustaw” nie rusza serii już odhaczonej')(r"""() => {
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', BAR, [[60, 12], [70, 10], [80, 8]])];
  plan(item(BAR, [[12, null], [10, null], [8, null]])); start();
  ACT.toggleSet({dataset:{i:'0', j:'0'}}); ustaw(); eq(pola(), [60, 72.5, 82.5], 'po „Ustaw”');
}""")

przypadek('2: plan 3×10×60, ostatnio 62,5 × 10/9/8: start z 62,5, cel 10, „zostań” z przyciskiem')(r"""() => {
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', BAR, [[62.5, 10], [62.5, 9], [62.5, 8]])];
  plan(item(BAR, [[10, 60], [10, 60], [10, 60]])); start();
  eq(pola(), [62.5, 62.5, 62.5], 'pola na starcie');
  eq(ACTIVE.ex[0].sets.map(s => s.tReps), [10, 10, 10], 'cel powtórzeń');
  ok(rada().includes('Zostań przy tym ciężarze'), 'rada: ' + rada());
  ACTIVE.ex[0].sets.forEach(s => { s.kg = 70; }); renderWorkout(); ustaw();
  eq(pola(), [62.5, 62.5, 62.5], '„Ustaw” przy „zostań” wraca do ciężarów z ostatniego razu');
}""")

przypadek('3: wyciąg 5 kg, komplet z zapasem 3+: „najpierw dodaj powtórzenia”, nigdy 7,5 ani 10 kg')(r"""() => {
  const p = progSuggest(X(CABLE, 12, 12, 12), L([5, 12, 3], [5, 12, 3], [5, 12, 3]));
  eq([p.up, p.sets], [false, [5, 5, 5]], 'bez skoku');
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', CABLE, [[5, 12, 3], [5, 12, 3], [5, 12, 3]])];
  plan(item(CABLE, [[12, null], [12, null], [12, null]])); start();
  ok(rada().includes('Najpierw dodaj powtórzenia'), 'rada: ' + rada());
  ok(!/7,5 kg|10 kg/.test(rada()), 'rada nie może proponować skoku: ' + rada());
}""")

przypadek('3b: limit 10% przy skoku podwójnym (40 kg: tylko +2,5; 100 kg: +5; hantle 20 kg: +2)')(r"""() => {
  eq(progSuggest(X(BAR, 8), L([40, 8, 3])).next, 42.5, '40 kg');
  eq(progSuggest(X(BAR, 8), L([100, 8, 3])).next, 105, '100 kg');
  eq(progSuggest(X(BAR, 8), L([100, 8, 2])).next, 102.5, '100 kg, zapas 2');
  eq(progSuggest(X(BAR, 8), L([25, 8])).next, 27.5, '25 kg = dokładnie 10%');
  eq(progSuggest(X(DB, 12), L([20, 12])).next, 22, 'hantle 20 kg');
  eq(progSuggest(X(DB, 12), L([12, 12])).up, false, 'hantle 12 kg: krok 2 kg to ponad 10%');
}""")

przypadek('3c: lekkie hantle i wyciąg – po 2 powtórzeniach ponad cel jeden krok (progresja podwójna), nigdy podwójny')(r"""() => {
  eq(progSuggest(X(DB, 12), L([12, 13])).up, false, 'hantle 12 kg, 13 powt. przy celu 12: jeszcze bez skoku');
  eq(progSuggest(X(DB, 12, 12), L([12, 14], [12, 14])).sets, [14, 14], 'hantle 12 kg, po 14 powt.: +2 kg');
  eq(progSuggest(X(DB, 12, 12), L([12, 14], [12, 13])).up, false, 'nadwyżka musi być w każdej serii');
  eq(progSuggest(X(CABLE, 12, 12, 12), L([5, 14, 3], [5, 14, 3], [5, 14, 3])).sets, [7.5, 7.5, 7.5], 'wyciąg 5 kg z zapasem 3+: jeden krok, nie 10 kg');
  eq(progSuggest(X(DB, [14, 12]), L([12, 14])).next, 14, 'cel bazowy 12 (obecny podniesiony do 14): nadwyżka liczona od bazowego');
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', DB, [[12, 12], [12, 12]])];
  plan(item(DB, [[12, null], [12, null]])); start();
  ok(rada().includes('po 2 ponad cel') && rada().includes('+2 kg'), 'rada mówi, kiedy będzie skok: ' + rada());
}""")

przypadek('4: plan 4 serie, ostatnio 3×8 w komplecie przy 80 kg: bez „nie wszystkie powtórzenia”')(r"""() => {
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', BAR, [[80, 8], [80, 8], [80, 8]])];
  plan(item(BAR, [[8, 80], [8, 80], [8, 80], [8, 80]])); start();
  eq(pola(), [80, 80, 80, 80], 'czwarta seria bierze ciężar ostatniej z historii');
  ok(!rada().includes('nie wszystkie'), 'rada: ' + rada());
  ok(rada().includes('Spróbuj 82,5 kg'), 'rada: ' + rada());
}""")

przypadek('5: seria 1 z zapasem 0, serie 2 i 3 w komplecie z zapasem 2: podwyżka nie jest wstrzymana')(r"""() => {
  const p = progSuggest(X(BAR, 8, 8, 8), L([80, 8, 0], [80, 8, 2], [80, 8, 2]));
  eq([p.rir, p.up, p.next], [2, true, 82.5], 'liczy się ostatnia najcięższa seria');
  eq(progSuggest(X(BAR, 8, 8), L([80, 8, 2], [80, 8, 0])).up, false, 'zapas 0 w ostatniej serii wstrzymuje');
}""")

przypadek('6: superseria A 120 s i B 60 s: przerwa po rundzie 120 s (w obu kolejnościach), pokazana w planie')(r"""() => {
  S.settings.autoRest = true;
  for (const [a, b] of [[120, 60], [60, 120]]){
    const p = plan(item(CURL, [[10, 20], [10, 20]], {rest:a, ssNext:true}), item(CABLE, [[10, 20], [10, 20]], {rest:b}));
    ACTIVE = null; start();
    ACT.toggleSet({dataset:{i:'0', j:'0'}}); ok(!ACTIVE.timer, 'po pierwszym ćwiczeniu superserii nie ma przerwy');
    ACT.toggleSet({dataset:{i:'1', j:'0'}});
    eq([ACTIVE.timer.kind, ACTIVE.timer.total], ['rest', 120], `przerwa po rundzie (A ${a}, B ${b})`);
    ACTIVE = null; saveActive(); ui.showWorkout = false; renderWorkout();
    ok(vPlanEditor(p).includes('po rundzie przerwa 2 min'), 'przerwa superserii w edytorze planu');
    eq(p.items.map(i => i.rest), [a, b], 'plan bez zmian');
  }
}""")

przypadek('6b: − i + w superserii zmieniają wspólną przerwę w treningu, nie w planie')(r"""() => {
  plan(item(CURL, [[10, 20]], {rest:120, ssNext:true}), item(CABLE, [[10, 20]], {rest:60})); start();
  ACT.wRest({dataset:{i:'1', d:'-15'}});
  eq(ACTIVE.ex.map(x => x.rest), [105, 105], 'obie przerwy');
  eq(S.plans[0].items.map(i => i.rest), [120, 60], 'plan');
}""")

przypadek('A: komplet liczy się względem celu bazowego; brak celu bazowego = obecny cel')(r"""() => {
  eq(!!progSuggest(X(BAR, [12, 10], [12, 10], [12, 10]), L([65, 10], [65, 10], [65, 10])).hit, true, 'z celem bazowym 10');
  eq(!!progSuggest(X(BAR, 12, 12, 12), L([65, 10], [65, 10], [65, 10])).hit, false, 'bez celu bazowego');
  // E3-06: braki liczone też względem celu bazowego
  const x = X(BAR, [12, 10], [12, 10]);
  const h = [L([65, 10], [65, 10]), L([65, 10], [65, 10]), L([65, 10], [65, 10])];
  eq(progSuggest(x, h[0], h).misses, 0, 'poniżej wyświetlanego celu, ale komplet bazowy');
}""")

przypadek('A2: po 3 treningach z rzędu bez kompletu rada „weź mniej” (co najmniej 5%); zejście z ciężarem zeruje liczenie')(r"""() => {
  const x = X(BAR, [12, 10], [12, 10]), brak = kg => L([kg, 9], [kg, 8]), komplet = L([65, 10], [65, 10]);
  eq(progSuggest(x, brak(65), [brak(65), brak(65)]).misses, 2, 'dwa');
  eq(progSuggest(x, brak(65), [brak(65), brak(65), brak(65)]).misses, 3, 'trzy');
  eq(progSuggest(x, brak(65), [brak(65), komplet, brak(65), brak(65)]).misses, 1, 'komplet przerywa serię');
  eq(progSuggest(x, brak(60), [brak(60), brak(65), brak(65), brak(65)]).misses, 1, 'po zejściu z ciężarem liczymy od nowa');
  SESS = [3, 2, 1].map(n => sess('s' + n, `2026-01-0${n}T10:00:00.000Z`, BAR, [[65, 9], [65, 8]]));
  plan(item(BAR, [[12, null, 10], [12, null, 10]])); start();
  ok(rada().includes('3 treningi z rzędu') && rada().includes('Weź mniej ciężaru (60\u00a0kg)'), 'rada: ' + rada());
}""")

przypadek('A3: cel bazowy ustawia tylko ręczny wpis (z wypełnieniem w dół) i szablon; finishSave go nie zmienia')(r"""() => {
  const it = item(BAR, [[10, 60], [10, 60], [10, 60]]); plan(it);
  wpisz(it, 1, 'reps', 8);
  eq(it.sets.map(s => [s.reps, s.bReps ?? null]), [[10, null], [8, 8], [8, 8]], 'wpis w serii 2 idzie w dół');
  eq(it.kgAt ?? null, null, 'powtórzenia nie ustawiają kgAt');
  start(); eq(ACTIVE.ex[0].sets.map(s => s.tBase ?? null), [null, 8, 8], 'cel bazowy w treningu');
  ACTIVE.ex[0].sets.forEach(s => { s.reps = 12; s.kg = 62.5; s.done = true; });
  openSheet({type:'finish', upd:true}); ACT.finishSave();
  const po = S.plans[0].items[0];
  eq(po.sets.map(s => [s.reps, s.bReps ?? null, s.kg]), [[12, 10, 62.5], [12, 8, 62.5], [12, 8, 62.5]], 'finishSave: cel w górę; bazowy bez zmian, a seria bez bazowego dostaje dotychczasowy cel 10');
  eq(po.kgAt ?? null, null, 'finishSave nie ustawia kgAt');
  const t = templatePlans(TEMPLATES.find(q => q.id === 'fbw2'))[0].items[0];
  ok(t.sets.every(s => s.bReps === s.reps), 'szablon ma cel bazowy');
  ok(newItem(BAR).sets.every(s => s.bReps === undefined), 'nowo dodane ćwiczenie nie ma celu bazowego');
}""")

przypadek('B: kgAt – ręczny wpis ciężaru (z wypełnieniem w dół) wygrywa tylko z wcześniejszym treningiem')(r"""() => {
  const dawno = '2026-01-10T10:00:00.000Z';
  SESS = [sess('s1', dawno, BAR, [[62.5, 10], [62.5, 10]])];
  const it = item(BAR, [[10, 60], [10, 60]]); plan(it);
  start(); eq(pola(), [62.5, 62.5], 'bez kgAt wygrywa trening'); ACTIVE = null;
  const przed = Date.now(); wpisz(it, 0, 'kg', 55);
  ok(it.kgAt >= przed, 'pset ustawia kgAt'); eq(it.sets.map(s => s.kg), [55, 55], 'wypełnienie w dół');
  start(); eq(pola(), [55, 55], 'ręczny wpis po treningu: wygrywa plan'); ACTIVE = null;
  SESS = [sess('s2', new Date(it.kgAt + 60000).toISOString(), BAR, [[57.5, 10], [57.5, 10]])];
  start(); eq(pola(), [57.5, 57.5], 'nowszy trening wygrywa z kgAt'); ACTIVE = null;
  SESS = [sess('s1', dawno, BAR, [[62.5, 10], [62.5, 10]])];
  wpisz(it, 0, 'kg', '');
  start(); eq(pola(), [62.5, 62.5], 'puste = jak ostatnio, także po ręcznym skasowaniu'); ACTIVE = null;
  SESS = []; it.sets.forEach(s => { s.kg = 40; });
  start(); eq(pola(), [40, 40], 'bez historii: ciężar z planu');
}""")

przypadek('B2: plan bez ciężaru – przenoszenie seria po serii jak dotąd; zamiana ćwiczenia kasuje kgAt')(r"""() => {
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', BAR, [[60, 10], [70, 8]])];
  const it = item(BAR, [[10, null], [8, null], [8, null]], {kgAt:Date.now() - 1000}); plan(it);
  start(); eq(pola(), [60, 70, null], 'seria po serii'); ACTIVE = null;
  openSheet({type:'swap', ctx:'p', plan:'P', item:it.id, exId:it.exId}); ACT.swapDo({dataset:{id:CURL}});
  eq(S.plans[0].items[0].kgAt ?? null, null, 'po zamianie');
}""")

przypadek('nowe pola: normalize, eksport → import kopii i shareSanitize bez utraty i bez błędów')(r"""() => {
  const at = 1794000000000, stan = {v:2, plans:[{id:'P', name:'Test', items:[
    {id:'a', exId:BAR, mode:'reps', rest:150, restAfter:120, note:'', kgAt:at, sets:[{reps:12, kg:60, bReps:10}, {reps:12, kg:60}]},
    {id:'b', exId:CURL, mode:'reps', rest:90, restAfter:120, note:'', sets:[{reps:10, kg:20}]}]}], custom:[], settings:{}};
  const pola = p => [p.items[0].kgAt ?? null, p.items[0].sets.map(s => s.bReps ?? null), p.items[1].kgAt ?? null, p.items[1].sets[0].bReps ?? null];
  const chce = [at, [10, null], null, null];
  eq(pola(normalize(stan).plans[0]), chce, 'normalize');
  const kopia = JSON.parse(JSON.stringify({state:normalize(stan), sessions:[]}));
  eq(pola(importSanitize(kopia.state, kopia.sessions).state.plans[0]), chce, 'import kopii');
  FOLDER = {id:'x', name:'Test'};
  const d = JSON.parse(JSON.stringify(sharePayload(normalize(stan).plans[0]))); FOLDER = null;
  const sh = shareSanitize(d); eq(pola({items:sh.items}), [null, [10, null], null, null], 'shareSanitize (kgAt celowo nie przechodzi, bReps tak)');
  // śmieci z zewnątrz: bez błędu, wartości odrzucone albo przycięte
  const zle = JSON.parse(JSON.stringify(stan));
  zle.plans[0].items[0].kgAt = 'wczoraj'; zle.plans[0].items[0].sets[0].bReps = 999; zle.plans[0].items[0].sets[1].bReps = {x:1};
  const chceZle = [null, [100, null], null, null];
  eq(pola(importSanitize(zle, []).state.plans[0]), chceZle, 'import kopii ze złymi wartościami');
  eq(pola({items:shareSanitize({plan:{name:'x', items:zle.plans[0].items}, custom:[]}).items}), chceZle, 'shareSanitize ze złymi wartościami');
}""")

przypadek('C1 (przegląd): po 3 treningach bez kompletu „Ustaw” wpisuje mniejszy ciężar, nie ten z ostatniego razu')(r"""() => {
  SESS = [3, 2, 1].map(n => sess('s' + n, `2026-01-0${n}T10:00:00.000Z`, BAR, [[65, 9], [65, 8]]));
  plan(item(BAR, [[10, null], [10, null]])); start();
  ok(rada().includes('60\u00a0kg'), 'rada podaje mniejszy ciężar: ' + rada());
  ustaw(); eq(pola(), [60, 60], '„Ustaw” = 65 kg − co najmniej 5% w krokach 2,5');
  ok(!document.querySelector('#workout .prog [data-act="wProg"]'), 'po wpisaniu propozycji przycisku już nie ma');
  eq(progSuggest(X(DB, 10, 10), L([8, 7], [8, 6]), [L([8, 7], [8, 6]), L([8, 7], [8, 6]), L([8, 7], [8, 6])]).down, [7, 7], 'hantle 8 kg: o jeden krok (1 kg)');
}""")

przypadek('C2 (przegląd): ciężar wpisany w planie po ostatnim treningu – bez rady, która by go cofała')(r"""() => {
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', BAR, [[80, 10], [80, 9], [80, 7]])];
  const it = item(BAR, [[10, 80], [10, 80], [10, 80]]); plan(it);
  wpisz(it, 0, 'kg', 70); start();
  eq(pola(), [70, 70, 70], 'start z planu'); ok(ACTIVE.ex[0].fromPlan === true, 'fromPlan'); eq(rada(), '', 'bez rady');
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', BAR, [[80, 10], [80, 10], [80, 10]])]; endWorkout(); start();
  eq(rada(), '', 'bez „spróbuj 82,5” przy komplecie');
  endWorkout(); it.kgAt = Date.parse('2026-01-01T10:00:00.000Z'); start();
  ok(!ACTIVE.ex[0].fromPlan && rada().includes('82,5'), 'kgAt starsze niż trening: zwykła rada: ' + rada());
}""")

przypadek('C3 (przegląd): udostępniony plan nie przenosi kgAt – odbiorca startuje ze swoich ciężarów')(r"""() => {
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', BAR, [[60, 10], [60, 10], [60, 10]])];
  const d = shareSanitize({from:'Autor', plan:{name:'Od autora', items:[{exId:BAR, mode:'reps', rest:90, restAfter:120, note:'', kgAt:Date.now(), sets:[{reps:5, kg:120, bReps:5}, {reps:5, kg:120}, {reps:5, kg:120}]}]}, custom:[]});
  ok(!('kgAt' in d.items[0]) && d.items[0].sets[0].bReps === 5, 'kgAt odrzucony, bReps zostaje');
  S.plans = [{id:'P', name:'Od autora', items:d.items.map(it => ({id:'i1', ...it}))}]; start();
  eq(pola(), [60, 60, 60], 'start odbiorcy');
}""")

przypadek('C4 (przegląd): − i + w edytorze planu w superserii zmieniają wspólną przerwę całej grupy')(r"""() => {
  const a = item(BAR, [[10, 60]], {rest:120, restAfter:90, ssNext:true}), b = {...item(CURL, [[10, 20]], {rest:60, restAfter:150}), id:'it_b'}, c = {...item(CABLE, [[10, 20]], {rest:60}), id:'it_c'};
  const p = plan(a, b, c);
  const step = (it, f, d) => ACT.restStep({dataset:{plan:'P', item:it.id, f, d:String(d)}});
  step(b, 'rest', -15); eq(p.items.map(i => i.rest), [105, 105, 60], 'rest: grupa od wspólnej 120 s, poza grupą bez zmian');
  step(a, 'restAfter', 15); eq(p.items.map(i => i.restAfter), [165, 165, c.restAfter], 'restAfter: grupa od wspólnej 150 s');
  step(c, 'rest', 15); eq(c.rest, 75, 'zwykłe ćwiczenie jak dotąd');
  ui.openItem = 'it_b'; const h = vPlanEditor(p); ui.openItem = null;
  ok(h.includes(`<b>${fmtRest(105)}</b>`) && h.includes(`<b>${fmtRest(165)}</b>`), 'edytor pokazuje wspólne przerwy');
}""")

przypadek('C5 (przegląd): normalize przycina bReps (LIM), cel bazowy w treningu tylko liczbowy')(r"""() => {
  const st = normalize({plans:[{id:'P', name:'x', items:[{id:'i', exId:BAR, mode:'reps', sets:[{reps:10, kg:50, bReps:5000}, {reps:10, kg:50, bReps:'8'}, {reps:10, kg:50, bReps:'abc'}]}]}]});
  eq(st.plans[0].items[0].sets.map(s => s.bReps), [100, 8, 'abc'], 'normalize');
  S = st; start(); eq(ACTIVE.ex[0].sets.map(s => s.tBase ?? null), [100, 8, null], 'tBase');
}""")

przypadek('C6 (przegląd): „Ustaw” przy radzie „zostań” tylko, gdy pola różnią się od propozycji')(r"""() => {
  SESS = [sess('s1', '2026-01-10T10:00:00.000Z', BAR, [[62.5, 10], [62.5, 9], [62.5, 8]])];
  plan(item(BAR, [[10, 60], [10, 60], [10, 60]])); start();
  ok(rada().includes('Zostań') && !document.querySelector('#workout .prog [data-act="wProg"]'), 'pola = ostatni raz: bez przycisku');
  ACTIVE.ex[0].sets[2].kg = 70; renderWorkout(); ustaw(); eq(pola(), [62.5, 62.5, 62.5], 'inny ciężar: przycisk wraca');
}""")

przypadek('E3-15: 150 s dla ciężkich wielostawowych w newItem i newWorkoutEx; istniejące plany bez zmian')(r"""() => {
  eq([newItem(BAR).rest, newWorkoutEx(BAR).rest, newItem(CURL).rest, newWorkoutEx(CURL).rest], [150, 150, 90, 90], 'domyślne');
  S.settings.restSet = 180; eq([newItem(BAR).rest, newItem(CURL).rest], [180, 180], 'dłuższe ustawienie zostaje');
  eq(normalize({plans:[{id:'P', name:'x', items:[{id:'a', exId:BAR, mode:'reps', rest:60, sets:[{reps:8, kg:1}]}]}]}).plans[0].items[0].rest, 60, 'istniejący plan');
}""")

przypadek('E3-16 i podpis: „kg (jedna hantla)” w planie i treningu, „puste = jak ostatnio” w edycji planu')(r"""() => {
  const it = item(DB, [[12, null]]), inne = item(CURL, [[10, null]]); const p = plan(it, inne);
  ui.openItem = it.id; const h = vPlanEditor(p);
  ok(h.includes('kg (jedna hantla)') && h.includes('puste = jak ostatnio'), 'edytor planu (hantle)');
  ui.openItem = inne.id; ok(!vPlanEditor(p).includes('jedna hantla'), 'sztanga bez dopisku');
  start(); const naglowki = [...document.querySelectorAll('#workout .wex')][0].querySelector('.srow.head').textContent;
  ok(naglowki.includes('kg (jedna hantla)'), 'trening: ' + naglowki);
}""")


przypadek('B4-poprawka: przerwany trening nie jest kompletem; stary plan bez celu bazowego nie podnosi go po dobrym dniu')(r"""() => {
  const L3 = Object.assign(L([60, 10]), {n:3});
  eq(progSuggest(X(BAR, 10, 10, 10), L3).hit, false, '1 z 3 serii (n=3): bez kompletu');
  eq(progSuggest(X(BAR, 10, 10, 10), L([60, 10])).hit, true, 'stary zapis bez n: jak dotąd');
  eq(progSuggest(X(BAR, 10, 10, 10, 10), Object.assign(L([80, 10], [80, 10], [80, 10]), {n:3})).hit, true, 'plan 4 serie, trening miał 3 i wszystkie zrobione: komplet');
  // stary plan (bez bReps): dobry dzień 12 powt. podnosi cel do 12, bazowy zostaje 10 → następny trening 10 powt. = komplet
  const it = item(BAR, [[10, 60], [10, 60]]); plan(it); start();
  ACTIVE.ex[0].sets.forEach(s => { s.reps = 12; s.done = true; });
  ok(buildSession().ex[0].n === 2, 'zapis treningu ma n');
  openSheet({type:'finish', upd:true}); ACT.finishSave();
  const po = S.plans[0].items[0];
  eq(po.sets.map(s => [s.reps, s.bReps]), [[12, 10], [12, 10]], 'cel 12, bazowy 10');
  SESS = [sess('s9', '2026-01-12T10:00:00.000Z', BAR, [[60, 10], [60, 10]])]; start();
  eq(progSuggest(ACTIVE.ex[0], lastFor(BAR), exHistory(BAR)).hit, true, '10 powt. przy bazowym 10 = komplet');
}""")

# ---------- F2: serie rozgrzewkowe (znacznik set.warm) ----------
przypadek('F2-1: rozgrzewka 40 kg + 3×80 kg: rada i „Ustaw” liczą tylko serie robocze, rozgrzewka zostaje przy 40')(r"""() => {
  SESS = [{id:'s1', date:'2026-01-10T10:00:00.000Z', dur:600, planId:'P', planName:'P', dayId:'P', dayName:'P', ex:[{exId:BAR, name:BAR, mode:'reps', n:3,
    sets:[{reps:5, kg:40, warm:true}, {reps:8, kg:80}, {reps:8, kg:80}, {reps:8, kg:80}]}]}];
  const it = item(BAR, [[5, 40], [8, 80], [8, 80], [8, 80]]); it.sets[0].warm = true; plan(it); start();
  eq(pola(), [40, 80, 80, 80], 'start: rozgrzewka z planu (40), serie robocze z historii (80)');
  eq(ACTIVE.ex[0].sets.map(s => !!s.warm), [true, false, false, false], 'znacznik przeniesiony do treningu');
  ok(rada().includes('przy 80 kg') && rada().includes('82,5'), 'rada liczona od 80 kg: ' + rada());
  ustaw(); eq(pola(), [40, 82.5, 82.5, 82.5], '„Ustaw” nie rusza rozgrzewki');
  const p = progSuggest(ACTIVE.ex[0], lastFor(BAR), exHistory(BAR));
  eq([p.sets[0], p.down && p.down[0]], [null, null], 'rozgrzewka nie ma propozycji');
}""")

przypadek('F2-2: sama rozgrzewka z większym ciężarem w historii nie podbija rady ani ciężaru startowego')(r"""() => {
  SESS = [{id:'s1', date:'2026-01-10T10:00:00.000Z', dur:600, planId:'P', planName:'P', dayId:'P', dayName:'P', ex:[{exId:BAR, name:BAR, mode:'reps', n:2,
    sets:[{reps:3, kg:100, warm:true}, {reps:10, kg:60}, {reps:10, kg:60}]}]}];
  plan(item(BAR, [[10, 50], [10, 50]])); start();
  eq(pola(), [60, 60], 'start z serii roboczych (60), a nie z rozgrzewki (100)');
  ok(rada().includes('przy 60 kg'), 'rada: ' + rada());
}""")

przypadek('F2-3: „Szybka zmiana” i wpisywanie w serii roboczej nie ruszają rozgrzewki; wpis w rozgrzewce nie idzie w dół')(r"""() => {
  const it = item(BAR, [[5, 40], [8, 80], [8, 80], [8, 80]]); it.sets[0].warm = true; plan(it); start();
  ACT.wStep({dataset:{i:'0', f:'kg', d:'1'}}); eq(pola(), [40, 82.5, 82.5, 82.5], 'wStep: tylko serie robocze');
  ACT.wStep({dataset:{i:'0', f:'reps', d:'1'}}); eq(ACTIVE.ex[0].sets.map(s => s.reps), [5, 9, 9, 9], 'powtórzenia: rozgrzewka bez zmian');
  const el = document.querySelector('#workout .qstep .qn'); ok(el && el.textContent.includes('seria 1') && el.textContent.includes('i dalsze'), 'napis szybkiej zmiany liczy serie robocze: ' + (el && el.textContent));
  const x = ACTIVE.ex[0]; x.sets[0].kg = 45; BIND.wset({dataset:{i:'0', j:'0', f:'kg', wk:x.key}, value:'50'});
  eq(pola(), [50, 82.5, 82.5, 82.5], 'wpis w rozgrzewce nie przechodzi na serie robocze');
  BIND.wset({dataset:{i:'0', j:'1', f:'kg', wk:x.key}, value:'85'}); eq(pola(), [50, 85, 85, 85], 'wpis w serii roboczej idzie tylko w dół serii roboczych');
  x.sets[2].warm = true; BIND.wset({dataset:{i:'0', j:'1', f:'kg', wk:x.key}, value:'90'}); eq(pola(), [50, 90, 85, 90], 'rozgrzewka w środku jest pomijana');
}""")

przypadek('F2-4: odhaczenie rozgrzewki: bez pytania o zapas, przerwa normalnie; po serii roboczej pytanie o zapas jest')(r"""() => {
  const it = item(BAR, [[5, 40], [8, 80], [8, 80]]); it.sets[0].warm = true; plan(it); start();
  ACT.toggleSet({dataset:{i:'0', j:'0'}});
  ok(ACTIVE.rirAsk == null, 'po rozgrzewce brak pytania o zapas');
  ok(ACTIVE.timer && ACTIVE.timer.kind === 'rest' && ACTIVE.timer.total === ACTIVE.ex[0].rest, 'przerwa liczy się normalnie');
  ACT.toggleSet({dataset:{i:'0', j:'1'}}); ok(ACTIVE.rirAsk && ACTIVE.rirAsk.j === 1, 'po serii roboczej pytanie o zapas');
  ACT.wWarm({dataset:{i:'0', j:'1'}}); ok(ACTIVE.rirAsk == null && ACTIVE.ex[0].sets[1].rir === undefined, 'oznaczenie jako rozgrzewka zdejmuje pytanie i zapas');
}""")

przypadek('F2-5: zapis treningu: rozgrzewka ze znacznikiem bez zapasu, n = serie robocze; bez znacznika zapis jak dotąd (bez pola warm)')(r"""() => {
  const it = item(BAR, [[5, 40], [8, 80], [8, 80]]); it.sets[0].warm = true; plan(it); start();
  ACTIVE.ex[0].sets.forEach((s, j) => { s.done = true; s.rir = 2; }); 
  const sv = buildSession().ex[0];
  eq([sv.n, sv.sets.map(s => !!s.warm), sv.sets.map(s => s.rir ?? null)], [2, [true, false, false], [null, 2, 2]], 'buildSession');
  const it2 = item(BAR, [[8, 80], [8, 80]]); plan(it2); start(); ACTIVE.ex[0].sets.forEach(s => { s.done = true; });
  ok(!JSON.stringify(buildSession()).includes('warm'), 'bez znacznika zapis nie ma pola warm');
}""")

przypadek('F2-6: finishSave z zapisem do planu: ciężar rozgrzewki trafia na jej miejsce, znacznik zmieniony w treningu też')(r"""() => {
  const it = item(BAR, [[5, 40], [8, 80], [8, 80]]); it.sets[0].warm = true; plan(it); start();
  const x = ACTIVE.ex[0]; x.sets[0].kg = 45; x.sets[1].kg = 82.5; x.sets[2].warm = true; x.sets.forEach(s => { s.done = true; });
  openSheet({type:'finish', upd:true}); ACT.finishSave();
  const po = S.plans[0].items[0];
  eq(po.sets.map(s => [s.kg, !!s.warm]), [[45, true], [82.5, false], [80, true]], 'plan po zapisie');
  eq(po.kgAt ?? null, null, 'finishSave nie ustawia kgAt');
  eq(SESS[0].ex[0].sets.map(s => !!s.warm), [true, false, true], 'historia ma znaczniki');
}""")

przypadek('F2-7: edytor planu: rozgrzewka w planie nie ustawia kgAt, nie przenosi wpisu w dół, „Dodaj serię” daje serię roboczą')(r"""() => {
  const it = item(BAR, [[5, 40], [8, 60], [8, 60]]); plan(it); ACT.psetWarm({dataset:{plan:'P', item:it.id, i:'0'}});
  eq(it.sets.map(s => !!s.warm), [true, false, false], 'psetWarm włącza');
  wpisz(it, 0, 'kg', 45); eq(it.sets.map(s => s.kg), [45, 60, 60], 'rozgrzewka: wpis nie idzie w dół'); eq(it.kgAt ?? null, null, 'rozgrzewka nie ustawia kgAt');
  wpisz(it, 1, 'kg', 65); eq(it.sets.map(s => s.kg), [45, 65, 65], 'seria robocza: w dół, bez rozgrzewki'); ok(it.kgAt > 0, 'seria robocza ustawia kgAt');
  wpisz(it, 0, 'reps', 3); eq(it.sets.map(s => s.reps), [3, 8, 8], 'powtórzenia rozgrzewki nie idą w dół');
  ACT.psetAdd({dataset:{plan:'P', item:it.id}}); eq(it.sets.map(s => !!s.warm), [true, false, false, false], 'nowa seria jest robocza');
  ACT.psetWarm({dataset:{plan:'P', item:it.id, i:'0'}}); eq(it.sets.map(s => !!s.warm), [false, false, false, false], 'psetWarm wyłącza i usuwa pole');
  ok(!('warm' in it.sets[0]), 'wyłączony znacznik nie zostawia pola');
  ACT.psetWarm({dataset:{plan:'P', item:it.id, i:'1'}}); ACT.itemMode({dataset:{plan:'P', item:it.id, mode:'time'}});
  eq(it.sets.map(s => !!s.warm), [false, true, false, false], 'zmiana rodzaju serii zachowuje znacznik');
  ok(setsSummary(it, false).includes('+ 1 rozgrzewka'), 'opis ćwiczenia: ' + setsSummary(it, false));
}""")

przypadek('F2-8: wAddSet po rozgrzewce kopiuje ostatnią serię roboczą i nie jest rozgrzewką')(r"""() => {
  const it = item(BAR, [[8, 80], [8, 80], [5, 40]]); it.sets[2].warm = true; plan(it); start();
  ACT.wAddSet({dataset:{i:'0'}}); const x = ACTIVE.ex[0];
  eq(x.sets.map(s => !!s.warm), [false, false, true, false], 'nowa seria jest robocza'); eq(x.sets[3].kg, 80, 'ciężar z ostatniej serii roboczej');
}""")

przypadek('F2-9: normalize, eksport → import kopii, plan z kodu zachowują znacznik; śmieci w polu warm są odrzucane')(r"""() => {
  const stan = {v:2, plans:[{id:'P', name:'Test', items:[{id:'a', exId:BAR, mode:'reps', rest:150, restAfter:120, note:'', sets:[{reps:5, kg:40, warm:true}, {reps:8, kg:80}]},
    {id:'b', exId:CURL, mode:'time', rest:60, restAfter:60, note:'', sets:[{sec:30, kg:null, warm:true}, {sec:30, kg:null}]}]}], custom:[], settings:{}};
  const w = p => p.items.map(it => it.sets.map(s => s.warm === true ? 1 : ('warm' in s ? 'X' : 0)));
  eq(w(normalize(stan).plans[0]), [[1, 0], [1, 0]], 'normalize');
  const kopia = JSON.parse(JSON.stringify({state:normalize(stan), sessions:[{id:'s', date:'2026-01-10T10:00:00.000Z', dur:60, ex:[{exId:BAR, name:BAR, mode:'reps', n:1, sets:[{reps:5, kg:40, warm:true}, {reps:8, kg:80}]}]}]}));
  const imp = importSanitize(kopia.state, kopia.sessions); eq(w(imp.state.plans[0]), [[1, 0], [1, 0]], 'import kopii: plan');
  eq(imp.sessions[0].ex[0].sets.map(s => s.warm === true ? 1 : ('warm' in s ? 'X' : 0)), [1, 0], 'import kopii: trening');
  eq(JSON.parse(JSON.stringify(imp.state)).plans[0].items[0].sets[1], {reps:8, kg:80}, 'seria robocza po imporcie bez dodatkowych pól');
  FOLDER = {id:'x', name:'Test'}; const d = JSON.parse(JSON.stringify(sharePayload(normalize(stan).plans[0]))); FOLDER = null;
  eq(w({items:shareSanitize(d).items}), [[1, 0], [1, 0]], 'plan z kodu');
  const zle = JSON.parse(JSON.stringify(stan)); zle.plans[0].items[0].sets[0].warm = 'tak'; zle.plans[0].items[0].sets[1].warm = false; zle.plans[0].items[1].sets[0].warm = {a:1};
  eq(w(importSanitize(zle, []).state.plans[0]), [[0, 0], [0, 0]], 'import: tylko true jest znacznikiem');
  eq(w(normalize(zle).plans[0]), [[0, 0], [0, 0]], 'normalize: tylko true jest znacznikiem');
  eq(w({items:shareSanitize({plan:{name:'x', items:zle.plans[0].items}, custom:[]}).items}), [[0, 0], [0, 0]], 'shareSanitize: tylko true jest znacznikiem');
}""")

przypadek('F2-10: dopasowanie historii do pozycji planu liczy tylko serie robocze (ćwiczenie dwa razy, rozgrzewka w jednym z wystąpień)')(r"""() => {
  SESS = [{id:'s1', date:'2026-01-10T10:00:00.000Z', dur:600, planId:'P', planName:'P', dayId:'P', dayName:'P', ex:[
    {exId:BAR, name:BAR, mode:'reps', n:3, sets:[{reps:5, kg:40, warm:true}, {reps:10, kg:60}, {reps:10, kg:60}, {reps:10, kg:60}]},
    {exId:BAR, name:BAR, mode:'reps', n:2, sets:[{reps:6, kg:90}, {reps:6, kg:90}]}]}];
  const a = item(BAR, [[5, 40], [10, 50], [10, 50], [10, 50]]); a.sets[0].warm = true; const b = item(BAR, [[6, 80], [6, 80]]); b.id = 'it_b'; plan(a, b); start();
  eq([pola(0), pola(1)], [[40, 60, 60, 60], [90, 90]], 'każda pozycja startuje z własnego zestawu z historii');
}""")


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
        for nazwa, js in PRZYPADKI:
            ctx = browser.new_context(locale='pl-PL', viewport={'width': 390, 'height': 844})
            page = ctx.new_page()
            strona = []
            page.on('pageerror', lambda e: strona.append(str(e)))
            page.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html', body=body) if route.request.url == BASE else route.abort())
            try:
                page.goto(BASE, wait_until='load')
                page.evaluate('() => {' + POMOCNIKI + '}')
                page.evaluate(js)
                assert not strona, f'błąd strony: {strona}'
                print('  ok    ' + nazwa)
            except Exception as e:  # noqa: BLE001 – każdy błąd przypadku liczymy i idziemy dalej
                bledy += 1
                print('  BŁĄD  ' + nazwa + '\n        ' + str(e).splitlines()[0][:300])
            finally:
                ctx.close()
        browser.close()
    print(f'Przypadki: {len(PRZYPADKI)}, błędne: {bledy}')
    return 1 if bledy else 0


if __name__ == '__main__':
    sys.exit(main())

