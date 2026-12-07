#!/usr/bin/env python3
"""Testy liczb w Postępach i w podsumowaniu treningu (D1), na sztucznych danych.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/postepy/test_postepy.py
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium i woła funkcje strony bezpośrednio (progress, progTempo,
lastFor, vHistory, SHEETS.summary) – bez klikania po ekranach i bez Firebase. Każdy przypadek zaczyna od świeżej strony.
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
window.BAR = 'Barbell_Squat'; window.BENCH = 'Barbell_Bench_Press_-_Medium_Grip'; window.PULL = 'Pullups'; window.PLANK = 'Plank'; window.CURL = 'Barbell_Curl';
// serie: [kg, powtórzenia]; serie na czas: liczba sekund
window.E = (exId, ...sets) => ({exId, name:exId, mode:'reps', n:sets.length, sets:sets.map(([kg, reps]) => ({kg, reps}))});
window.T = (exId, ...sec) => ({exId, name:exId, mode:'time', sets:sec.map(s => ({sec:s, kg:null}))});
window.day = n => new Date(Date.UTC(2026, 0, 5) + n * 864e5 + 36e5 * 17).toISOString();   // n = dzień od 5.01.2026
window.sess = (id, d, ...ex) => ({id, date:day(d), dur:600, planId:'P', planName:'P', dayId:'P', dayName:'P', ex});
// historia podana od najstarszego; w aplikacji SESS jest od najnowszego
window.hist = (...list) => { SESS = list.slice().reverse(); };
// treningi co tydzień z jednym ćwiczeniem: każdy argument to lista serii
window.weekly = (exId, ...trainings) => hist(...trainings.map((sets, i) => sess('s' + i, 7 * i, E(exId, ...sets))));
window.postepy = exId => { ui.tab = 'historia'; ui.hist = 'postepy'; ui.progEx = exId; ui.progRange = 'all'; render(); return document.querySelector('#view').innerText.replace(/ /g, ' '); };
window.tempo = () => { const el = document.querySelector('#view .tempo'); return el ? el.innerText.replace(/ /g, ' ') : ''; };
window.alarm_ = () => !!document.querySelector('#view .tempo.stall');
window.kafel = nazwa => { const t = [...document.querySelectorAll('#view .tile')].find(t => t.querySelector('.l').textContent === nazwa); return t ? t.querySelector('.v').textContent.replace(/\s+/g, ' ').trim() : null; };
window.wykresy = () => [...document.querySelectorAll('#view .chart-card h3')].map(h => h.textContent);
window.podsumowanie = id => { const d = document.createElement('div'); d.innerHTML = SHEETS.summary({type:'summary', id}); return {
  lead:d.querySelector('.sum-lead').textContent, text:d.textContent.replace(/ /g, ' '),
  rows:[...d.querySelectorAll('.sum-row')].map(r => ({name:r.querySelector('b').textContent, cmp:r.querySelector('.cmp').textContent, up:r.querySelector('.cmp').classList.contains('up'),
    rec:[...r.querySelectorAll('.rec')].map(e => e.textContent.replace(/ /g, ' '))}))}; };
window.item = (exId, sets, extra = {}) => ({...newItem(exId), sets:sets.map(([reps, kg]) => ({reps, kg})), ...extra});
window.plan = (...items) => { S.plans = [{id:'P', name:'Test', items}]; return S.plans[0]; };
window.rada = (i = 0) => { const el = document.querySelectorAll('#workout .wex')[i].querySelector('.prog'); return el ? el.textContent : ''; };
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
window.czysto = (txt, co) => ok(!/NaN|undefined|Infinity|null/.test(txt), co + ': ' + txt);
"""

PRZYPADKI = []


def przypadek(nazwa):
    def reg(js):
        PRZYPADKI.append((nazwa, js))
        return js
    return reg


przypadek('1 (E3-07): trening 2×30×50, potem pięć 60→70 × 8: rosnące maksimum, bez alarmu zastoju')(r"""() => {
  weekly(BAR, [[50, 30], [50, 30]], [[60, 8]], [[62.5, 8]], [[65, 8]], [[67.5, 8]], [[70, 8]]);
  const pr = progress(BAR);
  eq(pr.map(p => Math.round(p.e1 * 2) / 2), [0, 76, 79, 82.5, 85.5, 88.5], 'maksimum: seria 30 powtórzeń bez szacunku');
  postepy(BAR);
  eq(kafel('Szacowany max (1RM)'), '88,5 kg', 'kafelek');
  ok(!alarm_(), 'alarm zastoju: ' + tempo());
  ok(tempo().includes('+12,5 kg szacowanego maksimum') && tempo().includes('Rekord na ostatnim treningu'), 'tempo: ' + tempo());
}""")

przypadek('1b (E3-07): 1 powtórzenie = ciężar; liczą się serie do 12 powtórzeń')(r"""() => {
  weekly(BAR, [[100, 1]]); eq(progress(BAR)[0].e1, 100, '100 × 1');
  weekly(BAR, [[60, 12], [40, 30]]); eq(Math.round(progress(BAR)[0].e1 * 10) / 10, 84, '60 × 12 liczy się, 40 × 30 nie');
  weekly(BAR, [[60, 13]]); eq(progress(BAR)[0].e1, 0, '13 powtórzeń bez szacunku');
}""")

przypadek('1c (E3-07): same serie powyżej 12 powtórzeń: najcięższa seria bez szacunku, bez kafelka 1RM')(r"""() => {
  weekly(BAR, [[40, 30]], [[42.5, 20]]);
  const txt = postepy(BAR);
  eq(kafel('Szacowany max (1RM)'), null, 'nie ma kafelka 1RM');
  eq(kafel('Najcięższa seria'), '42,5 kg × 20', 'najcięższa seria');
  ok(txt.includes('Bez szacowanego maksimum'), 'wyjaśnienie: ' + txt);
  ok(tempo().includes('+2,5 kg w najcięższej serii'), 'tempo: ' + tempo());
  czysto(txt, 'ekran');
}""")

przypadek('2 (E3-08): pięć treningów, cztery ostatnie 3×8×80: bez alarmu po 3 treningach')(r"""() => {
  const s = [[80, 8], [80, 8], [80, 8]];
  weekly(BAR, [[77.5, 8], [77.5, 8], [77.5, 8]], s, s, s, s);
  postepy(BAR); ok(!alarm_(), 'alarm: ' + tempo());
}""")

przypadek('2b (E3-08): alarm dopiero po 5 treningach i co najmniej 4 tygodniach bez poprawy')(r"""() => {
  const s = [[80, 8], [80, 8], [80, 8]];
  weekly(BAR, s, s, s, s, s); postepy(BAR); ok(!alarm_(), '4 treningi po rekordzie: ' + tempo());
  weekly(BAR, s, s, s, s, s, s); postepy(BAR); ok(alarm_() && tempo().includes('Bez poprawy od 5 treningów'), '5 treningów po rekordzie, 5 tygodni: ' + tempo());
  hist(...[0, 3, 7, 10, 14, 17].map((d, i) => sess('k' + i, d, E(BAR, ...s)))); postepy(BAR); ok(!alarm_(), '5 treningów, ale 17 dni: ' + tempo());
  hist(...[0, 6, 12, 18, 23, 28].map((d, i) => sess('k' + i, d, E(BAR, ...s)))); postepy(BAR); ok(alarm_(), '5 treningów i 28 dni: ' + tempo());
}""")

przypadek('2c (E3-08): bez alarmu, gdy rośnie suma powtórzeń przy tym samym ciężarze')(r"""() => {
  const s = (...r) => r.map(n => [80, n]);
  weekly(BAR, s(10, 6, 6), s(10, 6, 6), s(10, 7, 6), s(10, 7, 7), s(10, 8, 7), s(10, 8, 8));
  postepy(BAR); ok(!alarm_(), 'suma 22 → 26: ' + tempo());
  weekly(BAR, s(10, 8, 8), s(10, 6, 6), s(10, 7, 6), s(10, 7, 7), s(10, 7, 7), s(10, 8, 7));
  postepy(BAR); ok(alarm_(), 'powrót poniżej sumy z rekordu to nie postęp: ' + tempo());
  weekly(BAR, s(8, 8, 8), s(8, 8, 8), s(8, 8, 8, 8), s(8, 8, 8), s(8, 8, 8), s(8, 8, 8), s(8, 8, 8), s(8, 8, 8));
  postepy(BAR); ok(alarm_() && tempo().includes('Bez poprawy od 5 treningów'), 'po dołożonej serii liczymy od nowa i znów alarm po 5: ' + tempo());
  // rozgrzewka lżejszym ciężarem nie liczy się jako poprawa
  const w = n => [[40, n], [80, 8], [80, 8]];
  weekly(BAR, w(5), w(6), w(7), w(8), w(9), w(10)); postepy(BAR); ok(alarm_(), 'rosnąca rozgrzewka: ' + tempo());
}""")

przypadek('2d (E3-08, E3-14): nowy największy ciężar to poprawa, nawet gdy szacowane maksimum jest niższe')(r"""() => {
  weekly(BAR, [[100, 8]], [[102.5, 3]], [[105, 3]], [[107.5, 2]], [[110, 2]], [[112.5, 1]]);
  postepy(BAR); ok(!alarm_(), 'alarm przy rekordach ciężaru: ' + tempo());
  ok(!tempo().includes('Rekord na ostatnim treningu'), 'to nie rekord szacowanego maksimum: ' + tempo());
}""")

przypadek('3 (E3-09): podciąganie 3×8, +5 kg × 6, +10 kg × 5: bez 1RM i objętości, widać dodatkowe kg i powtórzenia')(r"""() => {
  weekly(PULL, [[null, 8], [null, 8], [null, 8]], [[5, 6]], [[10, 5]]);
  eq(progress(PULL).map(p => p.e1), [0, 0, 0], 'bez szacowanego maksimum');
  const txt = postepy(PULL);
  ok(!/1RM|Szacowan|szacowan|Objętość|OBJĘTOŚĆ/.test(txt), 'bez 1RM i objętości: ' + txt);
  eq(kafel('Najwięcej dodatkowo'), '+10 kg × 5', 'kafelek dodatkowych kg');
  eq(kafel('Najwięcej powt. w serii'), '8', 'powtórzenia');
  eq(wykresy(), ['Dodatkowe obciążenie w najcięższej serii (kg)', 'Suma powtórzeń na treningu'], 'wykresy');
  ok(txt.includes('+10×5') && txt.includes('+5×6'), 'tabela: ' + txt);
  ok(tempo().includes('+10 kg dodatkowego obciążenia') && tempo().includes('+10 kg × 5'), 'tempo: ' + tempo());
  ok(!alarm_(), 'bez alarmu'); czysto(txt, 'ekran');
  const p = podsumowanie('s2');
  eq(p.rows[0].cmp, '+5 kg', 'porównanie');
  eq(p.rows[0].rec, ['Rekord dodatkowego obciążenia: +10 kg × 5 (było +5 kg)'], 'rekord');
  ok(p.text.includes('+10×5'), 'serie w podsumowaniu: ' + p.text);
}""")

przypadek('3b (E3-09): masa ciała bez obciążenia: powtórzenia, rekord powtórzeń, porównanie')(r"""() => {
  weekly(PULL, [[null, 8], [null, 6]], [[null, 10], [null, 6]]);
  postepy(PULL); eq(kafel('Najwięcej powt. w serii'), '10', 'kafelek'); eq(wykresy(), ['Suma powtórzeń na treningu'], 'wykres');
  const p = podsumowanie('s1');
  eq(p.rows[0].cmp, '+2 powt. w serii', 'porównanie');
  eq(p.rows[0].rec, ['Rekord powtórzeń: 10 powt. (było 8 powt.)'], 'rekord');
}""")

przypadek('4 (E3-14): 3×8×100, potem 1×102,5: rekord ciężaru tak, ale nie „lepiej niż ostatnio”')(r"""() => {
  weekly(BAR, [[100, 8], [100, 8], [100, 8]], [[102.5, 1]]);
  const p = podsumowanie('s1');
  eq(p.rows[0].rec, ['Rekord ciężaru: 102,5 kg × 1 (było 100 kg)'], 'rekord');
  ok(!p.rows[0].up && !p.lead.includes('Lepiej niż ostatnio'), 'nie lepiej: ' + p.rows[0].cmp + ' / ' + p.lead);
  eq(p.rows[0].cmp.replace(/ /g, ' '), '−24 kg 1RM', 'ta sama miara co w Postępach (126,5 → 102,5)');
  ok(p.lead.includes('Nowy rekord!'), p.lead);
}""")

przypadek('4b (E3-14): rekord powtórzeń przy danym ciężarze; rekord wymaga wcześniejszego wyniku')(r"""() => {
  weekly(BAR, [[100, 8], [90, 10]], [[100, 9], [90, 10]]);
  let p = podsumowanie('s1');
  eq(p.rows[0].rec, ['Rekord powtórzeń: 100 kg × 9 (było 8 powt.)'], 'powtórzenia przy 100 kg');
  ok(p.rows[0].up, 'lepiej: ' + p.rows[0].cmp);
  eq(podsumowanie('s0').rows[0].rec, [], 'pierwszy trening: bez rekordów');
  weekly(BAR, [[100, 10], [90, 6]], [[90, 8]]); eq(podsumowanie('s1').rows[0].rec, [], '90 × 8 to nie rekord, skoro było 100 × 10');
  weekly(BAR, [[100, 8]], [[97.5, 12]]); eq(podsumowanie('s1').rows[0].rec, [], 'nowy, mniejszy ciężar: nie ma z czym porównać przy tym ciężarze');
  weekly(BAR, [[100, 8], [80, 8]], [[105, 3], [80, 12]]); p = podsumowanie('s1');
  eq(p.rows[0].rec, ['Rekord ciężaru: 105 kg × 3 (było 100 kg)', 'Rekord powtórzeń: 80 kg × 12 (było 8 powt.)'], 'oba naraz');
  ok(p.lead.includes('Nowe rekordy: 2!'), p.lead);
  weekly(BAR, [[100, 8]], [[120, 0], [100, 8]]); eq(podsumowanie('s1').rows[0].rec, [], 'seria bez powtórzeń nie daje rekordu');
}""")

przypadek('4c (E3-14): „niż ostatnio” – więcej powtórzeń przy tym samym maksimum, serie na czas, bez szacunku')(r"""() => {
  weekly(BAR, [[100, 8], [100, 6]], [[100, 8], [100, 8]]); eq(podsumowanie('s1').rows[0].cmp, '+2 powt.', 'dwa powtórzenia więcej');
  weekly(BAR, [[100, 8]], [[102.5, 8]]); eq(podsumowanie('s1').rows[0].cmp.replace(/ /g, ' '), '+3,5 kg 1RM', 'cięższa seria');
  weekly(BAR, [[40, 20]], [[42.5, 20]]); eq(podsumowanie('s1').rows[0].cmp.replace(/ /g, ' '), '+2,5 kg', 'bez szacunku: ciężar');
  weekly(BAR, [[100, 8]], [[100, 8]]); eq(podsumowanie('s1').rows[0].cmp, 'bez zmian', 'to samo');
  hist(sess('a', 0, T(PLANK, 45)), sess('b', 7, T(PLANK, 50))); const p = podsumowanie('b');
  eq(p.rows[0].cmp.replace(/ /g, ' '), '+5 s', 'czas'); eq(p.rows[0].rec, ['Rekord czasu: 50 s (było 45 s)'], 'rekord czasu');
}""")

przypadek('5 (E3-24): 60×8 i drugi raz 2×5×90 w tym samym treningu: „ostatnio” i Postępy widzą oba')(r"""() => {
  hist(sess('s0', 0, E(BENCH, [55, 8])), sess('s1', 7, E(BENCH, [60, 8]), E(CURL, [20, 10]), E(BENCH, [90, 5], [90, 5])));
  eq(lastFor(BENCH).sets.map(s => [s.kg, s.reps]), [[60, 8], [90, 5], [90, 5]], 'lastFor');
  const pr = progress(BENCH);
  eq(pr.length, 2, 'dwa treningi');
  eq([pr[1].bestKg, pr[1].bestReps, pr[1].vol, pr[1].reps, pr[1].sets.length], [90, 5, 1380, 18, 3], 'progress');
  const txt = postepy(BENCH); eq(kafel('Najcięższa seria'), '90 kg × 5', 'kafelek'); ok(txt.includes('60×8, 90×5, 90×5'), 'tabela: ' + txt);
  const p = podsumowanie('s1');
  eq(p.rows.length, 2, 'ćwiczenie w podsumowaniu raz'); ok(p.rows[0].up, 'porównanie z oboma wystąpieniami: ' + p.rows[0].cmp);
  eq(p.rows[0].rec, ['Rekord ciężaru: 90 kg × 5 (było 55 kg)'], 'rekord raz');
  // następny trening z jednym wystąpieniem: pola z połączonych serii
  plan(item(BENCH, [[8, null], [5, null], [5, null]])); startWorkoutFrom(S.plans[0]);
  eq(ACTIVE.ex[0].sets.map(s => s.kg), [60, 90, 90], 'ciężary startowe');
  ok(document.querySelector('#workout .wex').textContent.includes('90×5'), 'kolumna „ostatnio”');
}""")

przypadek('5b (E3-24): ćwiczenie dwa razy w planie: każda karta bierze swoje wystąpienie z ostatniego razu')(r"""() => {
  hist(sess('s1', 0, E(BENCH, [60, 8]), E(BENCH, [90, 5], [90, 5])));
  plan({...item(BENCH, [[8, null]]), id:'a'}, {...item(BENCH, [[5, null], [5, null]]), id:'b'}); startWorkoutFrom(S.plans[0]);
  eq(ACTIVE.ex.map(x => x.sets.map(s => s.kg)), [[60], [90, 90]], 'ciężary startowe');
  ok(rada(0).includes('przy 60 kg'), 'rada pierwszej karty: ' + rada(0));
  ACT.wOpenCard({dataset:{i:'1', wk:ACTIVE.ex[1].key}});
  ok(rada(1).includes('przy 90 kg'), 'rada drugiej karty: ' + rada(1));
}""")

przypadek('5d (przegląd): jedna pozycja 3×5, a ostatnio 3×10×60 i drugi raz 3×5×90: pola i rada z tych samych serii')(r"""() => {
  const dzien = (id, d, r) => sess(id, d, E(BENCH, [60, 10], [60, 10], [60, 10]), E(BENCH, ...r.map(n => [90, n])));
  hist(dzien('s1', 0, [5, 5, 5]));
  plan(item(BENCH, [[5, null], [5, null], [5, null]])); startWorkoutFrom(S.plans[0]);
  eq(ACTIVE.ex[0].sets.map(s => s.kg), [90, 90, 90], 'ciężary startowe');
  ok(rada().includes('przy 90 kg') && rada().includes('92,5 kg') && !rada().includes('62,5'), 'rada: ' + rada());
  const karta = document.querySelector('#workout .wex');
  eq([...karta.querySelectorAll('.srow .tgt small')].map(e => e.textContent), ['ost. 90×5', 'ost. 90×5', 'ost. 90×5'], 'kolumna „ost.” z tych samych serii');
  ok(karta.querySelector('.last').textContent.includes('wszystkie serie: 60×10, 60×10, 60×10, 90×5, 90×5, 90×5'), '„ostatnio” pokazuje oba wystąpienia: ' + karta.querySelector('.last').textContent);
  eq(lastFor(BENCH).sets.length, 6, 'lastFor'); eq(progress(BENCH)[0].sets.length, 6, 'Postępy');
  // historia rady (braki z rzędu) też z dopasowanych serii
  ACTIVE = null; hist(dzien('a', 0, [4, 4, 3]), dzien('b', 7, [4, 4, 3]), dzien('c', 14, [4, 4, 3]));
  startWorkoutFrom(S.plans[0]); ok(rada().includes('3 treningi z rzędu') && rada().includes('przy 90 kg'), 'braki: ' + rada());
}""")

przypadek('5e (przegląd): dwie pozycje w planie, drugie wystąpienie zrobione jako pierwsze: dopasowanie po seriach, nie po kolejności')(r"""() => {
  hist(sess('s1', 0, E(BENCH, [90, 5], [90, 5]), E(BENCH, [60, 8])));
  plan({...item(BENCH, [[8, null]]), id:'a'}, {...item(BENCH, [[5, null], [5, null]]), id:'b'}); startWorkoutFrom(S.plans[0]);
  eq(ACTIVE.ex.map(x => x.sets.map(s => s.kg)), [[60], [90, 90]], 'ciężary startowe');
  ok(rada(0).includes('przy 60 kg'), 'rada pierwszej karty: ' + rada(0));
  ACT.wOpenCard({dataset:{i:'1', wk:ACTIVE.ex[1].key}});
  ok(rada(1).includes('przy 90 kg'), 'rada drugiej karty: ' + rada(1));
}""")

przypadek('5f (przegląd): niepewne dopasowanie = pierwsze wystąpienie z zapisu')(r"""() => {
  hist(sess('s1', 0, E(BENCH, [60, 10], [60, 10], [60, 10]), E(BENCH, [90, 5], [90, 5], [90, 5])));
  plan(item(BENCH, [[5, null], [5, null], [5, null], [5, null]])); startWorkoutFrom(S.plans[0]);
  eq(ACTIVE.ex[0].sets.map(s => s.kg), [60, 60, 60, null], 'jedna pozycja, żadna liczba serii nie pasuje');
  ok(!rada().includes('90'), 'rada z tych samych serii: ' + rada());
  ACTIVE = null; hist(sess('s1', 0, E(BENCH, [80, 8], [80, 8], [80, 8]), E(BENCH, [40, 8], [40, 8])));
  plan({...item(BENCH, [[8, null], [8, null], [8, null], [8, null]]), id:'a'}, {...item(BENCH, [[8, null], [8, null], [8, null], [8, null], [8, null]]), id:'b'}); startWorkoutFrom(S.plans[0]);
  eq(ACTIVE.ex.map(x => x.sets.map(s => s.kg)), [[80, 80, 80, null], [80, 80, 80, null, null]], 'dwie pozycje, żadna liczba serii nie pasuje');
  // niedomknięte serie z planu i dorzucone lżejsze z kompletem: różnica powtórzeń do 3 to za mało, żeby wybrać późniejsze
  ACTIVE = null; hist(sess('s1', 0, E(BENCH, [80, 6], [80, 6], [80, 5]), E(BENCH, [50, 8], [50, 8], [50, 8])));
  plan(item(BENCH, [[8, null], [8, null], [8, null]])); startWorkoutFrom(S.plans[0]);
  eq(ACTIVE.ex[0].sets.map(s => s.kg), [80, 80, 80], 'zostaje ciężar z pierwszego wystąpienia');
  ok(rada().includes('przy 80 kg'), 'rada: ' + rada());
}""")

przypadek('5g (przegląd): dwie identyczne pozycje: rozstrzyga kolejność, także przy różnicy jednego powtórzenia')(r"""() => {
  hist(sess('s1', 0, E(BENCH, [80, 8], [80, 8], [80, 8]), E(BENCH, [40, 8], [40, 8], [40, 7])));
  plan({...item(BENCH, [[8, null], [8, null], [8, null]]), id:'a'}, {...item(BENCH, [[8, null], [8, null], [8, null]]), id:'b'}); startWorkoutFrom(S.plans[0]);
  eq(ACTIVE.ex.map(x => x.sets.map(s => s.kg)), [[80, 80, 80], [40, 40, 40]], 'ciężary startowe');
}""")

przypadek('5h (przegląd): ćwiczenie dodane albo zamienione w treningu: pola zgodne z kolumną „ost.”')(r"""() => {
  hist(sess('s1', 0, E(BENCH, [40, 12], [40, 12]), E(BENCH, [90, 5], [90, 5], [90, 5])));
  const zgodne = co => { const k = document.querySelectorAll('#workout .wex')[0]; eq([...k.querySelectorAll('.srow .tgt small')].map(e => e.textContent.replace('ost. ', '').split('×')[0]), ACTIVE.ex[0].sets.map(s => String(s.kg)), co); };
  plan(item(CURL, [[5, null], [5, null], [5, null]])); startWorkoutFrom(S.plans[0]);
  ACTIVE.ex = [newWorkoutEx(BENCH)]; renderWorkout(); eq(ACTIVE.ex[0].sets.map(s => s.kg), [90, 90, 90], 'dodane: 3 serie'); zgodne('dodane');
  ACTIVE = null; startWorkoutFrom(S.plans[0]);
  openSheet({type:'swap', ctx:'w', key:ACTIVE.ex[0].key, exId:CURL}); ACT.swapDo({dataset:{id:BENCH}});
  eq(ACTIVE.ex[0].sets.map(s => s.kg), [90, 90, 90], 'zamienione: cel 3×5'); zgodne('zamienione');
}""")

przypadek('5c: przerwany trening (1 z 3 serii) nie daje rady „spróbuj więcej” (lastFor oddaje n)')(r"""() => {
  hist(sess('s1', 0, {...E(BAR, [60, 10]), n:3}));
  plan(item(BAR, [[10, null], [10, null], [10, null]])); startWorkoutFrom(S.plans[0]);
  eq(lastFor(BAR).n, 3, 'n'); ok(rada().includes('nie wszystkie powtórzenia'), 'rada: ' + rada());
}""")

przypadek('6 (E2-04): deska 2×20 powtórzeń, potem 45 s i 50 s: bez NaN i undefined, pokazany czas')(r"""() => {
  hist(sess('s0', 0, E(PLANK, [null, 20], [null, 20])), sess('s1', 7, T(PLANK, 45)), sess('s2', 14, T(PLANK, 50)));
  eq(progress(PLANK).map(p => [p.mode, p.best]), [['time', 45], ['time', 50]], 'progress: rodzaj z ostatniego treningu');
  const txt = postepy(PLANK); czysto(txt, 'ekran');
  eq(kafel('Najdłuższa seria'), '50 s', 'kafelek'); ok(txt.includes('1 trening na powtórzenia'), 'informacja o drugim rodzaju: ' + txt);
  for (const id of ['s0', 's1', 's2']) czysto(podsumowanie(id).text, 'podsumowanie ' + id);
  eq(podsumowanie('s1').rows[0].cmp, 'pierwszy raz', 'pierwszy raz na czas');
}""")

przypadek('6b (E2-04): odwrotnie – ostatni trening na powtórzenia')(r"""() => {
  hist(sess('s0', 0, T(PLANK, 45)), sess('s1', 7, T(PLANK, 50)), sess('s2', 14, E(PLANK, [null, 20], [null, 20])));
  eq(progress(PLANK).map(p => [p.mode, p.maxReps]), [['reps', 20]], 'progress');
  const txt = postepy(PLANK); czysto(txt, 'ekran'); eq(kafel('Najwięcej powt. w serii'), '20', 'kafelek');
  ok(txt.includes('2 treningi na czas'), 'informacja: ' + txt);
  const p = podsumowanie('s2'); czysto(p.text, 'podsumowanie'); eq(p.rows[0].cmp, 'pierwszy raz', 'pierwszy raz na powtórzenia');
}""")

# ---------- F2: serie rozgrzewkowe ----------
przypadek('F2-P1: rozgrzewka 40 kg + 3×80 kg: Postępy, rekord i szacowane maksimum biorą 80 kg; rozgrzewka nie jest serią')(r"""() => {
  const W = (kg, reps) => ({kg, reps, warm:true});
  hist(sess('a', 0, {exId:BAR, name:BAR, mode:'reps', n:3, sets:[W(100, 3), {kg:80, reps:8}, {kg:80, reps:8}, {kg:80, reps:8}]}));
  const pr = progress(BAR); eq(pr.length, 1, 'jeden trening');
  eq([pr[0].bestKg, pr[0].bestReps, pr[0].reps, pr[0].vol, pr[0].sets.length], [80, 8, 24, 3 * 640, 3], 'najcięższa seria, powtórzenia, objętość, liczba serii bez rozgrzewki');
  eq(recordFor(BAR, 'reps'), {kg:80, reps:8}, 'recordFor');
  eq(lastFor(BAR).sets.length, 3, 'lastFor: tylko serie robocze');
  const t = postepy(BAR); czysto(t, 'Postępy'); ok(t.includes('80'), 'Postępy pokazują 80 kg: ' + t); ok(!/100/.test(t), 'rozgrzewka 100 kg nie jest rekordem: ' + t);
}""")

przypadek('F2-P2: nowy rekord liczy się względem serii roboczych poprzednich treningów, rozgrzewka nie jest rekordem')(r"""() => {
  const a = sess('a', 0, {exId:BAR, name:BAR, mode:'reps', n:2, sets:[{kg:100, reps:3, warm:true}, {kg:70, reps:8}, {kg:70, reps:8}]});
  const b = sess('b', 7, {exId:BAR, name:BAR, mode:'reps', n:2, sets:[{kg:60, reps:5, warm:true}, {kg:75, reps:8}, {kg:75, reps:8}]});
  hist(a, b);
  const rec = e => newRecords(sessEx(b).find(q => q.exId === e), b, false).join(' | ');
  ok(/Rekord ciężaru: 75 kg × 8 \(było 70 kg\)/.test(rec(BAR)), 'rekord: ' + rec(BAR) + ' (rozgrzewka 100 kg z poprzedniego treningu nie podnosi poprzeczki)');
  const p = podsumowanie('b'); eq(p.rows[0].up, true, 'podsumowanie: lepiej niż ostatnio (75 vs 70 kg)'); ok(p.text.includes('R 60×5'), 'rozgrzewka w podsumowaniu z literą R: ' + p.text);
  const c = podsumowanie('a'); ok(!c.rows[0].rec.length, 'pierwszy trening bez rekordu');
}""")

przypadek('F2-P3: ćwiczenie tylko z rozgrzewką nie tworzy wyniku (brak w Postępach i w „ostatnim treningu”)')(r"""() => {
  hist(sess('a', 0, {exId:BAR, name:BAR, mode:'reps', n:0, sets:[{kg:40, reps:5, warm:true}]}));
  eq(progress(BAR), [], 'progress'); eq(lastFor(BAR), null, 'lastFor'); eq(recordFor(BAR, 'reps'), null, 'recordFor');
  eq(sessSets(SESS[0]), 0, 'liczba serii');
}""")

przypadek('F2-P4: historia treningu i edycja: rozgrzewka widoczna z literą R, znacznik zmienia się w edycji i zapisuje; sedSetSig widzi zmianę')(r"""() => {
  hist(sess('a', 0, {exId:BAR, name:BAR, mode:'reps', n:2, sets:[{kg:40, reps:5, warm:true}, {kg:80, reps:8}, {kg:80, reps:8}]}));
  openSheet({type:'session', id:'a'}); ok(document.querySelector('#sheet').innerHTML.includes('class="wu"'), 'widok treningu: rozgrzewka oznaczona');
  ACT.sedOpen(); const s = topSheet(); ok(!sedDirty(s), 'po otwarciu edycji brak zmian');
  const btn = document.querySelectorAll('#sheet .sed-row .wu-btn'); eq([btn.length, btn[0].getAttribute('aria-pressed'), btn[1].textContent.trim()], [3, 'true', '1'], 'przyciski numerów: R, 1, 2');
  ACT.sedWarm({dataset:{i:'0', j:'0'}}); ok(sedDirty(s) && !isWarm(s.edit.ex[0].sets[0]), 'zdjęcie znacznika to zmiana');
  ACT.sedWarm({dataset:{i:'0', j:'2'}}); ok(isWarm(s.edit.ex[0].sets[2]), 'włączenie znacznika w edycji');
  ACT.sedAddSet({dataset:{i:'0'}}); ok(!isWarm(s.edit.ex[0].sets[3]), 'nowa seria w edycji jest robocza');
}""")

przypadek('F2-P5: lista ćwiczeń w Postępach: ćwiczenie tylko z rozgrzewkami nie jest pozycją listy')(r"""() => {
  hist(sess('a', 0, {exId:BAR, name:BAR, mode:'reps', n:0, sets:[{kg:40, reps:5, warm:true}]}, E(CURL, [30, 10])));
  ui.tab = 'historia'; ui.hist = 'postepy'; ui.progEx = null; render();
  const opts = [...document.querySelectorAll('#progex option')].map(o => o.value);
  eq(opts, [CURL], 'lista ćwiczeń'); eq(ui.progEx, CURL, 'wybrane ćwiczenie');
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
            ctx = browser.new_context(locale='pl-PL', timezone_id='Europe/Warsaw', viewport={'width': 390, 'height': 844})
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
