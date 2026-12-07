#!/usr/bin/env python3
"""Testy logiki liczenia serii na partie, oceny planu (B8, B7) i mapy tygodnia (D2), na sztucznych danych.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/ocena/test_ocena.py
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium i woła funkcje strony bezpośrednio
(planGroupSets, weekStats, planReview, coverageCard, suggestOrder) – bez klikania po ekranach i bez Firebase.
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
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
window.poz = (exId, n) => ({...newItem(exId), sets:Array.from({length:n}, () => ({reps:10, kg:null}))});
// serie na partie z listy [id, liczba serii] – jak w ocenie planu i karcie pokrycia
window.partie = (...l) => Object.fromEntries(planGroupSets(l.map(([id, n]) => poz(id, n))).map(q => [q.name, q.sets]));
// to samo z zapisanego treningu – jak na mapie tygodnia
window.tydzien = (...l) => { SESS = [{id:'s', date:new Date().toISOString(), ex:l.map(([id, n]) => ({exId:id, mode:'reps', sets:Array.from({length:n}, () => ({kg:0, reps:10}))}))}]; return Object.fromEntries(weekStats().map(q => [q.name, q.sets])); };
window.program = (id) => { const t = TEMPLATES.find(t => t.id === id); S.plans = templatePlans(t); S.settings.perWeek = t.days.length; return S.plans; };
"""

PRZYPADKI = []


def przypadek(nazwa):
    def reg(js):
        PRZYPADKI.append((nazwa, js))
        return js
    return reg


# ---------- B8: tabela mięśni ----------
przypadek('B8-1: 4 serie przysiadu: pośladki 4, łydki 0, dwugłowe uda 0, prostowniki 0 (plan i mapa tygodnia)')(r"""() => {
  for (const g of [partie(['Barbell_Squat', 4]), tydzien(['Barbell_Squat', 4])]){
    eq([g['Pośladki'], g['Łydki'], g['Dwugłowe uda'], g['Prostowniki grzbietu'], g['Czworogłowe uda'], g['Przywodziciele']], [4, 0, 0, 0, 4, 2], 'przysiad');
  }
}""")

przypadek('B8-2: rumuński martwy ciąg: pośladki i tył uda po pełnej serii, prostowniki i przedramiona 0')(r"""() => {
  const g = partie(['Romanian_Deadlift', 3]);
  eq([g['Pośladki'], g['Dwugłowe uda'], g['Prostowniki grzbietu'], g['Przedramiona']], [3, 3, 0, 0], 'RDL');
  eq(partie(['Leg_Press', 4])['Pośladki'], 2, 'wypychanie na suwnicy bez zmian (pośladki pomocniczo)');
}""")

przypadek('B8-3: 3 serie deski: barki przód 0, pośladki 0; uginanie ze sztangą: barki przód 0, przedramiona z ramienno-promieniowego')(r"""() => {
  const d = partie(['Plank', 3]);
  eq([d['Barki – przód'], d['Pośladki'], d['Najszerszy grzbietu'], d['Triceps'], d['Brzuch']], [0, 0, 0, 0, 3], 'deska');
  const c = partie(['Barbell_Curl', 3]);
  eq([c['Barki – przód'], c['Biceps'], c['Przedramiona']], [0, 3, 1.5], 'uginanie');
  eq(partie(['Pullups', 4])['Przedramiona'], 0, 'podciąganie: przedramiona 0');
  eq(partie(['Pushups', 4])['Brzuch'], 0, 'pompki: brzuch 0');
}""")

przypadek('B8-4: cardio (skakanka 5 serii, bieżnia, wioślarz): żadna partia nie dostaje serii i nie jest podpowiadane na partię')(r"""() => {
  const l = [['Rope_Jumping', 5], ['Running_Treadmill', 1], ['Rowing_Stationary', 3]];
  for (const g of [partie(...l), tydzien(...l)]) eq(Object.entries(g).filter(([, v]) => v), [], 'partie z cardio');
  for (const q of weekStats()) ok(!wkSuggest(q, 50).some(e => e.group === 'Cardio'), 'cardio w podpowiedziach: ' + q.name);
  S.plans = [{id:'P', name:'Cardio i góra', items:[poz('Rowing_Stationary', 5), poz('Barbell_Bench_Press_-_Medium_Grip', 4)]}];
  ok(!planReview(S.plans[0]).issues.some(i => i.k === 'push') , 'cardio nie wchodzi do bilansu pchania i ciągnięcia');
}""")

przypadek('B8-5: każde ćwiczenie z bazy ma w tabeli co najmniej jeden mięsień główny; klucze poprawne i bez powtórzeń')(r"""() => {
  for (const e of EX){
    const m = MUSCLE_EX[e.id]; ok(m && m.p.length, 'brak mięśnia głównego: ' + e.id);
    const all = [...m.p, ...m.s, ...(m.st || [])];
    for (const k of all) ok(MUSCLE_NAMES[k] || MUSCLE_GROUPS[k], 'nieznany mięsień ' + k + ' w ' + e.id);
    const roz = wkExpand(all); eq(roz.length, new Set(roz).size, 'powtórzony mięsień w ' + e.id);
  }
  for (const id of Object.keys(MUSCLE_EX)) ok(EXMAP.has(id), 'wpis bez ćwiczenia: ' + id);
}""")

przypadek('B8-6: karta ćwiczenia pokazuje stabilizatory, a manekin te same mięśnie co przed zmianą')(r"""() => {
  openSheet({type:'ex', id:'Barbell_Squat'});
  const t = document.querySelector('#sheet').textContent;
  ok(t.includes('Stabilizujące') && t.includes('nie liczą się do serii'), 'brak opisu stabilizatorów');
  const jasne = () => new Set([...document.querySelectorAll('#sheet .bm-flat .m.p2, #sheet .bodymap .m.p2')].map(x => x.getAttribute('class')));
  ok(jasne().size > 0, 'manekin bez mięśni pomocniczych');
  const m = bmShown(exMuscles(getEx('Barbell_Squat')));
  eq([...m.p, ...m.s].sort(), ['adductors', 'erectors', 'gluteMax', 'hams', 'quads', 'soleus'], 'manekin: mięśnie przysiadu');
  openSheet({type:'ex', id:'Farmers_Walk'});
  ok(document.querySelector('#sheet .legend').textContent.includes('stabilizujące'), 'legenda przy samych stabilizatorach');
}""")

przypadek('B8-7: FBW 2 dni: barki z przodu nie mają najwięcej serii; Partie 5 dni i Push/Pull/Legs 6 dni bez „Dużo w tygodniu: przedramiona”')(r"""() => {
  program('fbw2');
  const g = programSets(), max = Math.max(...g.map(q => q.sets)), przod = g.find(q => q.name === 'Barki – przód').sets;
  ok(przod < max, `barki przód ${przod}, najwięcej ${max}`);
  const bez = co => { for (const p of S.plans){ const n = planReview(p).notes || []; ok(!n.some(x => x.startsWith('Dużo w tygodniu: przedramiona')), co + ': ' + n.join(' | ')); } };
  program('split5'); bez('Partie 5 dni');
  const d = (name, ...l) => ({id:name, name, items:l.map(([id, n]) => poz(id, n))});
  const push = d('Push', ['Barbell_Bench_Press_-_Medium_Grip', 4], ['Standing_Military_Press', 3], ['Incline_Dumbbell_Press', 3], ['Side_Lateral_Raise', 3], ['Triceps_Pushdown', 3]);
  const pull = d('Pull', ['Barbell_Deadlift', 3], ['Pullups', 4], ['Bent_Over_Barbell_Row', 4], ['Face_Pull', 3], ['Barbell_Curl', 3], ['Hammer_Curls', 3]);
  const legs = d('Legs', ['Barbell_Squat', 4], ['Romanian_Deadlift', 3], ['Leg_Press', 3], ['Lying_Leg_Curls', 3], ['Standing_Calf_Raises', 4], ['Hanging_Leg_Raise', 3]);
  S.plans = [push, pull, legs, ...[push, pull, legs].map(p => ({...p, id:p.id + '2', name:p.name + ' 2'}))]; S.settings.perWeek = 6; bez('PPL 6 dni');
}""")


# ---------- B7: cele tygodniowe i ocena planu ----------
przypadek('B7-1: cele tygodnia 4/6/8/9/10/10; części klatki i barków po połowie, mniejsze partie ułamkowo')(r"""() => {
  const cel = n => { S.settings.perWeek = n; const g = Object.fromEntries(weekStats().map(q => [q.name, q.target])); return [g['Biceps'], g['Klatka – góra'], g['Klatka – środek i dół'], g['Barki – bok'], g['Kaptury']]; };
  eq([1, 2, 3, 4, 5, 6].map(cel), [[4, 2, 2, 2, 2], [6, 3, 3, 3, 3], [8, 4, 4, 4, 4], [9, 5, 5, 5, 5], [10, 5, 5, 5, 5], [10, 5, 5, 5, 5]], 'cele');
  program('fbw3'); eq(programSets().map(q => q.target), weekStats().map(q => q.target), 'karta pokrycia i mapa tygodnia: te same cele');
}""")

przypadek('B7-2: każdy gotowy program przy treningach = liczbie dni: odznaka we wszystkich dniach, zero braków, zero zmian kolejności, dzień ≤ 25 serii, ≤ 8 ćwiczeń, ≤ 75 min')(r"""() => {
  const zle = [];
  for (const t of TEMPLATES){
    program(t.id);
    for (const p of S.plans){
      const r = planReview(p);
      if (!r.ok) zle.push(p.name + ': ' + r.issues.map(i => i.sh).join(', '));
      if (suggestOrder(p).changed) zle.push(p.name + ': zmiana kolejności');
      if (r.total > 25 || p.items.length > 8 || r.time > 75) zle.push(`${p.name}: ${r.total} serii, ${p.items.length} ćw., ${r.time} min`);
    }
    for (const q of programGaps()) zle.push(`${t.name}: brak ${q.name} ${q.sets}/${q.target}`);
    ok(coverageCard(null).includes('Każda główna partia ma tygodniowy cel'), t.name + ': karta pokrycia');
  }
  eq(zle, [], 'gotowe programy');
}""")

przypadek('B7-3: ocena planu liczy tydzień per część tymi samymi liczbami co karta pokrycia i podpowiada ćwiczenie na tę część')(r"""() => {
  S.plans = [{id:'P', name:'Małe FBW', items:[poz('Barbell_Squat', 4), poz('Barbell_Bench_Press_-_Medium_Grip', 2), poz('Wide-Grip_Lat_Pulldown', 2)]}];
  S.settings.perWeek = 3;
  const r = planReview(S.plans[0]), t = r.issues.filter(i => i.k === 'tydz'), W = Object.fromEntries(programSets().map(q => [q.name, q]));
  ok(t.some(i => i.sh === 'za mało w tygodniu: dwugłowe uda'), 'przysiad nie zastępuje tyłu uda: ' + r.issues.map(i => i.sh));
  ok(!t.some(i => i.sh === 'za mało w tygodniu: pośladki'), 'pośladki z przysiadu liczą się w całości: ' + r.issues.map(i => i.sh));
  ok(t.some(i => i.sh === 'za mało w tygodniu: klatka – góra'), 'klatka – góra osobno: ' + r.issues.map(i => i.sh));
  for (const i of t){
    const q = Object.values(W).find(q => i.sh === 'za mało w tygodniu: ' + q.name.toLowerCase());
    ok(q, 'nieznana partia: ' + i.sh); ok(i.text.includes(`${fmtN(q.sets)} z ${q.target} serii`), 'liczby jak w karcie pokrycia: ' + i.text);
    ok(i.add && wkExpand(exMuscles(getEx(i.add)).p).some(k => q.keys.includes(k)), `podpowiedź dla „${q.name}” ma ją jako mięsień główny: ${i.add}`);
  }
}""")

przypadek('B7-4: mniejsze partie są tylko informacyjnie: nie ma ich w brakach ani w „Możesz poćwiczyć”')(r"""() => {
  const male = ['Kaptury', 'Prostowniki grzbietu', 'Przedramiona', 'Przywodziciele'];
  eq(WK_GROUPS.filter(x => wkExtra(x[0])).map(x => x[0]).sort(), male, 'lista mniejszych partii');
  S.plans = [{id:'P', name:'Test', items:[poz('Barbell_Bench_Press_-_Medium_Grip', 4)]}];
  eq(programGaps().filter(q => male.includes(q.name)), [], 'braki');
  const c = coverageCard(null); ok(c.includes('tylko informacyjnie') && c.includes('klatka i barki: 4 na każdą część'), 'karta pokrycia: ' + c.slice(-400));
  SESS = []; const w = weekCard(); ok(w.includes('Możesz poćwiczyć') && !male.some(n => w.includes(n)), 'mapa tygodnia'); ok(w.includes('na każdą część'), 'cel z częściami');
  const d = document.createElement('div'); d.innerHTML = vWeek();
  for (const it of d.querySelectorAll('.wk-item')) if (male.includes(it.querySelector('b').textContent)) ok(it.textContent.includes('dodatkowo') && !it.textContent.includes('do poćwiczenia'), 'etykieta: ' + it.textContent);
}""")

przypadek('B7-5: kolejność – bez uwag przy zamianach wielostawowych i sąsiednich izolowanych, uwaga przy izolowanym przed wielostawowym')(r"""() => {
  const k = (...ids) => { const s = suggestOrder({items:ids.map(id => poz(id, 3))}); return s.changed ? s.sorted.map(x => x.it.exId) : null; };
  eq(k('Leg_Press', 'Barbell_Squat', 'Wide-Grip_Lat_Pulldown', 'Pullups'), null, 'wielostawowe między sobą');
  eq(k('Barbell_Squat', 'Barbell_Curl', 'Dumbbell_Flyes'), null, 'sąsiednie izolowane');
  eq(k('Barbell_Squat', 'Face_Pull', 'Barbell_Curl', 'Plank', 'Hammer_Curls'), null, 'małe partie i brzuch');
  eq(k('Barbell_Curl', 'Leg_Press', 'Barbell_Squat'), ['Leg_Press', 'Barbell_Squat', 'Barbell_Curl'], 'izolowane przed wielostawowymi: wielostawowe zostają w swojej kolejności');
  eq(k('Running_Treadmill', 'Barbell_Squat', 'Barbell_Curl'), ['Barbell_Squat', 'Barbell_Curl', 'Running_Treadmill'], 'cardio na początku');
  eq(k('Barbell_Squat', 'Plank', 'Dumbbell_Flyes'), ['Barbell_Squat', 'Dumbbell_Flyes', 'Plank'], 'brzuch przed izolowanymi na duże partie');
  ui.orderWhy = true;
  const h = vOrderHint({id:'P', items:[poz('Barbell_Curl', 3), poz('Barbell_Squat', 3)]});
  ok(h.includes('Sugerowana kolejność') && h.includes('na przyrost mięśni niewiele'), 'tekst');
  ok(!/kontuzj|ryzyk|optymaln/i.test(h), 'bez twierdzeń o kontuzji: ' + h);
}""")

przypadek('B7-6: ocena nie zmienia planów użytkownika (stary FBW z szablonu zostaje, zmienia się tylko ocena)')(r"""() => {
  S.plans = [{id:'P', name:'FBW A', items:[poz('Barbell_Squat', 4), poz('Barbell_Bench_Press_-_Medium_Grip', 4), poz('Bent_Over_Barbell_Row', 4), poz('Seated_Dumbbell_Press', 3), poz('Barbell_Curl', 3), poz('Plank', 3)]}];
  const przed = JSON.stringify(S.plans);
  planReview(S.plans[0]); planReviewCard(S.plans[0]); coverageCard(S.plans[0]); vOrderHint(S.plans[0]); planNext(S.plans[0]);
  eq(JSON.stringify(S.plans), przed, 'plany bez zmian');
}""")


# ---------- D2: mapa tygodnia – „trenowane wczoraj” zamiast „Odpuść dziś” ----------
# Zegar: Date.now() ustawione na środę 11.03.2026 o podanej godzinie czasu lokalnego; treningi „sprzed h godzin” liczone od niego.
D2 = r"""
  const zegar = (godz = 18) => { const t = new Date(2026, 2, 11, godz, 0).getTime(); Date.now = () => t; };
  const trening = (h, ...l) => ({id:'s' + h, date:new Date(Date.now() - h * 36e5).toISOString(), ex:l.map(([id, n]) => ({exId:id, mode:'reps', sets:Array.from({length:n}, () => ({kg:0, reps:10}))}))});
  const dzienA = () => TEMPLATES.find(t => t.id === 'fbw2').days[0][1];
  const nogi = [['Barbell_Squat', 4], ['Leg_Press', 4], ['Lying_Leg_Curls', 4]];
  const oznaczone = () => weekStats().filter(q => q.state === 'rec').map(q => q.name);
  const tekst = html => { const d = document.createElement('div'); d.innerHTML = html; return [...d.querySelectorAll('.wk-txt p, .wk-item, .note, .legend')].map(e => e.textContent).join('\n'); };
  const bezPolecen = () => { for (const h of [weekCard(), vWeek()]){ ok(h.length > 100, 'pusty widok'); ok(!/odpuść|odpoczywa/i.test(tekst(h)), 'polecenie odpoczynku: ' + tekst(h).match(/.{0,40}(odpuść|odpoczywa).{0,40}/i)); } };
"""


def przypadek_d2(nazwa, js):
    przypadek(nazwa)('() => {' + D2 + js + '}')


przypadek_d2('D2-1: FBW A sprzed 47 godzin: żadna partia nie jest oznaczona i nie ma rady odpuszczenia żadnego ćwiczenia z FBW B', r"""
  zegar(); SESS = [trening(47, ...dzienA())];
  eq(oznaczone(), [], 'oznaczone partie');
  bezPolecen();
  ok(!weekCard().includes('Trenowane '), 'karta: ' + tekst(weekCard()));
""")

przypadek_d2('D2-2: nogi, 12 serii sprzed 20 godzin: „trenowane wczoraj” na karcie, liście i bez polecenia „Odpuść dziś”', r"""
  zegar(); SESS = [trening(20, ...nogi)];
  eq(oznaczone(), ['Czworogłowe uda', 'Pośladki'], 'oznaczone partie');
  ok(tekst(weekCard()).includes('Trenowane wczoraj: Czworogłowe uda, Pośladki'), 'karta: ' + tekst(weekCard()));
  const w = tekst(vWeek());
  ok(/Czworogłowe udatrenowane wczoraj/.test(w) && /Pośladkitrenowane wczoraj/.test(w), 'lista: ' + w);
  ok(w.includes('trenowane niedawno (36 h)') && w.includes('co najmniej 6 seriami w ostatnich 36 godzinach'), 'legenda i opis: ' + w);
  bezPolecen();
""")

przypadek_d2('D2-3: okno 36 godzin: po 37 godzinach nic nie jest oznaczone; dziś, wczoraj i przedwczoraj według dnia kalendarzowego', r"""
  zegar(); SESS = [trening(37, ...nogi, ...dzienA())];
  eq(oznaczone(), [], 'po 37 h');
  ok(!tekst(vWeek()).includes('trenowane wczoraj'), 'po 37 h na liście');
  for (const [godz, h, dzien] of [[18, 2, 'dziś'], [18, 35, 'wczoraj'], [8, 35, 'przedwczoraj'], [1, 2, 'wczoraj']]){
    zegar(godz); SESS = [trening(h, ...nogi)];
    ok(tekst(weekCard()).includes(`Trenowane ${dzien}: Czworogłowe uda`), `godz. ${godz}, ${h} h temu: ` + tekst(weekCard()));
    ok(tekst(vWeek()).includes('Czworogłowe udatrenowane ' + dzien), `lista, godz. ${godz}, ${h} h temu`);
  }
  zegar(8); SESS = [trening(35, ...nogi), trening(2, ['Barbell_Bench_Press_-_Medium_Grip', 6])];
  const k = tekst(weekCard());
  ok(k.includes('Trenowane dziś: Klatka – środek i dół') && k.includes('Trenowane przedwczoraj: Czworogłowe uda, Pośladki'), 'osobne dni: ' + k);
""")

przypadek_d2('D2-4: próg 6 serii w oknie: 5 serii nie oznacza, 6 oznacza, serie z dwóch treningów się sumują; liczniki tygodnia bez zmian', r"""
  zegar(); SESS = [trening(10, ['Leg_Extensions', 5])]; eq(oznaczone(), [], '5 serii');
  SESS = [trening(10, ['Leg_Extensions', 6])]; eq(oznaczone(), ['Czworogłowe uda'], '6 serii');
  SESS = [trening(30, ['Leg_Extensions', 3]), trening(5, ['Leg_Extensions', 3])]; eq(oznaczone(), ['Czworogłowe uda'], '3 + 3');
  SESS = [trening(40, ['Leg_Extensions', 3]), trening(5, ['Leg_Extensions', 3])]; eq(oznaczone(), [], '3 poza oknem + 3');
  const q = weekStats().find(q => q.name === 'Czworogłowe uda'); eq([q.sets, q.state], [6, 'low'], 'tydzień');
""")

przypadek_d2('D2-5: partia trenowana wczoraj, ale poniżej celu: karta nie pisze, że wszystkie główne partie mają cel tygodnia', r"""
  zegar(); S.settings.perWeek = 5;
  const bezCzworoglowych = EX.filter(e => !isCardio(e.id) && !['p', 's'].some(k => wkExpand(exMuscles(e)[k]).some(m => m.startsWith('quad'))));
  SESS = [trening(100, ...bezCzworoglowych.map(e => [e.id, 10])), trening(20, ['Leg_Extensions', 8])];
  eq(weekStats().filter(q => !wkExtra(q.name) && q.sets < q.target).map(q => [q.name, q.state]), [['Czworogłowe uda', 'rec']], 'układ danych');
  ok(!weekCard().includes('Wszystkie główne partie'), 'karta: ' + tekst(weekCard()));
  SESS.push(trening(90, ['Leg_Extensions', 2]));
  ok(weekCard().includes('Wszystkie główne partie'), 'po osiągnięciu celu: ' + tekst(weekCard()));
""")

# ---------- F2: serie rozgrzewkowe nie liczą się do serii ----------
przypadek('F2-O1: mapa tygodnia: rozgrzewka 40 kg + 3×80 kg przysiadu to 3 serie tygodnia (czworogłowe 3, pośladki 3), nie 4')(r"""() => {
  SESS = [{id:'s', date:new Date().toISOString(), ex:[{exId:'Barbell_Squat', mode:'reps', n:3, sets:[{kg:40, reps:5, warm:true}, {kg:80, reps:8}, {kg:80, reps:8}, {kg:80, reps:8}]}]}];
  const g = Object.fromEntries(weekStats().map(q => [q.name, q.sets]));
  eq([g['Czworogłowe uda'], g['Pośladki']], [3, 3], 'tydzień');
  eq([sessSets(SESS[0]), sessVol(SESS[0])], [3, 3 * 80 * 8], 'liczba serii i objętość treningu');
}""")

przypadek('F2-O2: bez znacznika liczenie jak dotąd (4 serie = 4)')(r"""() => {
  SESS = [{id:'s', date:new Date().toISOString(), ex:[{exId:'Barbell_Squat', mode:'reps', sets:[{kg:40, reps:5}, {kg:80, reps:8}, {kg:80, reps:8}, {kg:80, reps:8}]}]}];
  eq(weekStats().find(q => q.name === 'Czworogłowe uda').sets, 4, 'tydzień'); eq([sessSets(SESS[0]), sessVol(SESS[0])], [4, 40 * 5 + 3 * 80 * 8], 'trening');
}""")

przypadek('F2-O3: plan: rozgrzewka nie liczy się do serii na partię w planie, w pokryciu programu i w ocenie planu')(r"""() => {
  const it = poz('Barbell_Squat', 4); it.sets[0].warm = true;
  eq([partie(['Barbell_Squat', 3])['Czworogłowe uda'], planGroupSets([it]).find(q => q.name === 'Czworogłowe uda').sets], [3, 3], 'planGroupSets');
  S.plans = [{id:'P', name:'Test', items:[it]}];
  eq(programSets().find(q => q.name === 'Czworogłowe uda').sets, Math.round(3 * programFactor() * 2) / 2, 'programSets');
  const r = planReview(S.plans[0]); eq(r.rows.find(q => q.name === 'Czworogłowe uda').sets, 3, 'planReview');
}""")

przypadek('F2-O4: ocena planu: liczba serii (próg „Krótki trening”, „N serii”) bez rozgrzewek, czas planu jak dotąd')(r"""() => {
  const a = poz('Barbell_Squat', 4), b = poz('Barbell_Squat', 4); a.sets[0].warm = true;
  S.plans = [{id:'P', name:'A', items:[a]}]; const ra = planReview(S.plans[0]);
  S.plans = [{id:'P', name:'B', items:[b]}]; const rb = planReview(S.plans[0]);
  eq([ra.total, rb.total, ra.time === rb.time], [3, 4, true], 'serie w ocenie planu, czas bez zmian (rozgrzewka zajmuje czas)');
  ok(planReview({id:'P', name:'A', items:[a, poz('Barbell_Curl', 4)]}).total === 7, 'suma z drugim ćwiczeniem');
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
                print('  BŁĄD  ' + nazwa + '\n        ' + str(e).splitlines()[0][:600])
            finally:
                ctx.close()
        browser.close()
    print(f'Przypadki: {len(PRZYPADKI)}, błędne: {bledy}')
    return 1 if bledy else 0


if __name__ == '__main__':
    sys.exit(main())
