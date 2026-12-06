#!/usr/bin/env python3
"""E3: testy logiki treningu – po jednym zwykłym i co najmniej jednym brzegowym przypadku na funkcję:
progSuggest, lastFor, weekStats, planReview, programGaps, progress, progTempo, suggestOrder, swapCandidates.
Nazwa przypadku: „E3 funkcja · zwykły/brzegowy: …” (po niej poznaje się, co się zepsuło). Uruchomienie: python3 testy/logika/uruchom.py
albo samo to: python3 testy/logika/trening.py (po `python3 -I zrodla/build.py`). Inne testy tych funkcji: testy/progresja, ocena, postepy, karta."""
from silnik import Zestaw, main

Z = Zestaw('trening')
przypadek = Z.przypadek

Z.pomocniki = r"""
// ćwiczenie w treningu z celami powtórzeń i ostatni występ [kg, powt., zapas?]
window.X = (exId, ...tgt) => ({key:'k', exId, mode:'reps', sets:tgt.map(t => ({tReps:t, done:false}))});
window.L = (...sets) => ({date:'2026-01-10T10:00:00.000Z', mode:'reps', sets:sets.map(([kg, reps, rir]) => ({kg, reps, ...(rir != null ? {rir} : {})}))});
window.hist = (...list) => { SESS = sortSess(list); };
window.program = (id) => { const t = TEMPLATES.find(t => t.id === id); S.plans = templatePlans(t); S.settings.perWeek = t.days.length; return S.plans; };
"""

# ---------- progSuggest ----------
przypadek('E3 progSuggest · zwykły: komplet 3×8 przy 100 kg → następnym razem 102,5 kg we wszystkich seriach')(r"""() => {
  const p = progSuggest(X('Barbell_Squat', 8, 8, 8), L([100, 8], [100, 8], [100, 8]), [L([100, 8], [100, 8], [100, 8])]);
  eq([p.hit, p.kg, p.next, p.up, p.sets, p.misses, p.down], [true, 100, 102.5, true, [102.5, 102.5, 102.5], 0, null], 'podwyżka po komplecie');
}""")

przypadek('E3 progSuggest · brzegowy: bez ostatniego razu, bez ciężaru, ćwiczenie na czas albo bez celów → null (żadnej rady)')(r"""() => {
  eq(progSuggest(X('Barbell_Squat', 8), null, []), null, 'brak ostatniego razu');
  eq(progSuggest(X('Barbell_Squat', 8), L([null, 8]), []), null, 'ostatnio bez ciężaru');
  eq(progSuggest({exId:'Plank', mode:'time', sets:[{tSec:30}]}, L([50, 8]), []), null, 'ćwiczenie na czas');
  eq(progSuggest({exId:'Barbell_Squat', mode:'reps', sets:[]}, L([50, 8]), []), null, 'zero serii');
  eq(progSuggest({exId:'Barbell_Squat', mode:'reps', sets:[{done:false}]}, L([50, 8]), []), null, 'serie bez celu powtórzeń');
}""")

przypadek('E3 progSuggest · brzegowy: niepełny komplet zostaje przy ciężarze; po PROG_MISSES chybionych treningach rada schodzi o ≥ PROG_DROP w krokach sprzętu')(r"""() => {
  const x = X('Barbell_Squat', 8, 8), zle = () => L([100, 8], [100, 5]);
  const p1 = progSuggest(x, zle(), [zle()]);
  eq([p1.hit, p1.sets, p1.misses, p1.down], [false, [100, 100], 1, null], 'jedno chybienie');
  const p3 = progSuggest(x, zle(), [zle(), zle(), zle()]);
  eq([p3.misses, PROG_MISSES], [3, 3], 'liczba chybień');
  ok(p3.down && p3.down.every(w => w <= 100 * (1 - PROG_DROP) + 1e-9 && w > 0), 'zejście o co najmniej 5%: ' + JSON.stringify(p3.down));
  eq(p3.down.map(w => w % 2.5), [0, 0], 'zejście w pełnych krokach sprzętu (2,5 kg)');
}""")

przypadek('E3 progSuggest · brzegowy: zapas powtórzeń – 3+ w zapasie to dwa kroki sprzętu, do upadku (0) nie podnosi ciężaru, a 1–2 w zapasie – jeden krok')(r"""() => {
  const x = X('Barbell_Squat', 8, 8), l = r => L([100, 8, r], [100, 8, r]), s = r => progSuggest(x, l(r), [l(r)]);
  eq([s(3).sets, s(3).rir], [[105, 105], 3], '3+ w zapasie: +5 kg');
  eq([s(1).sets, s(2).sets], [[102.5, 102.5], [102.5, 102.5]], '1–2 w zapasie: +2,5 kg');
  eq([s(0).sets, s(0).up], [[100, 100], false], 'do upadku: zostań');
}""")

# ---------- lastFor ----------
przypadek('E3 lastFor · zwykły: zwraca ostatni trening z ćwiczeniem, a z excludeId – wcześniejszy')(r"""() => {
  hist(sess('a', 0, E('Pullups', [0, 5])), sess('b', 7, E('Pullups', [0, 8])), sess('c', 8, E('Barbell_Squat', [100, 5])));
  eq([lastFor('Pullups').date, lastFor('Pullups').sets[0].reps], [day(7), 8], 'najnowszy');
  eq(lastFor('Pullups', 'b').sets[0].reps, 5, 'bez treningu b');
  eq(lastFor('Barbell_Squat').date, day(8), 'inne ćwiczenie');
}""")

przypadek('E3 lastFor · brzegowy: brak historii i nieznane ćwiczenie → null; mode i before zawężają wybór')(r"""() => {
  hist();
  eq(lastFor('Pullups'), null, 'pusta historia');
  hist(sess('a', 0, E('Pullups', [0, 5])), sess('b', 7, T('Pullups', 30)), sess('c', 14, E('Pullups', [0, 9])));
  eq(lastFor('Nie_ma'), null, 'nieznane ćwiczenie');
  eq([lastFor('Pullups', null, 'reps').date, lastFor('Pullups', null, 'time').date], [day(14), day(7)], 'rodzaj serii');
  eq(lastFor('Pullups', null, null, day(14)).date, day(7), 'before: tylko wcześniejsze niż trening c');
  eq(lastFor('Pullups', null, null, day(0)), null, 'before: nic wcześniej niż najstarszy');
  eq(lastFor('Pullups', null, 'time', day(7)), null, 'before i rodzaj razem');
}""")

przypadek('E3 lastFor · brzegowy: to samo ćwiczenie dwa razy w treningu – serie obu wystąpień razem, osobno w parts')(r"""() => {
  hist(sess('a', 0, E('Barbell_Squat', [100, 5], [100, 5]), E('Barbell_Bench_Press_-_Medium_Grip', [60, 8]), E('Barbell_Squat', [80, 10])));
  const l = lastFor('Barbell_Squat');
  eq([l.sets.length, l.parts.length, l.parts.map(q => q.sets.length)], [3, 2, [2, 1]], 'dwa wystąpienia');
}""")

# ---------- weekStats ----------
przypadek('E3 weekStats · zwykły: 4 serie przysiadu sprzed 2 dni → czworogłowe i pośladki 4, pomocnicze liczą się po pół, stan „mało”')(r"""() => {
  S.settings.perWeek = 3;
  const t = new Date(Date.now() - 48 * 36e5).toISOString();
  SESS = [{id:'s', date:t, ex:[{exId:'Barbell_Squat', mode:'reps', sets:[1, 2, 3, 4].map(() => ({kg:100, reps:5}))}]}];
  const g = Object.fromEntries(weekStats().map(q => [q.name, q]));
  eq([g['Czworogłowe uda'].sets, g['Pośladki'].sets, g['Przywodziciele'].sets, g['Dwugłowe uda'].sets], [4, 4, 2, 0], 'serie');
  eq([g['Czworogłowe uda'].state, g['Czworogłowe uda'].target, g['Klatka – góra'].state], ['low', 8, 'none'], 'stany');
}""")

przypadek('E3 weekStats · brzegowy: pusta historia → 18 partii, wszystkie „none”, cele z WK_TARGET dla liczby treningów; trening sprzed 8 dni i cardio nie liczą się')(r"""() => {
  SESS = [];
  eq([weekStats().length, [...new Set(weekStats().map(q => q.state))]], [18, ['none']], 'pusta historia');
  for (const n of [1, 3, 6]){ S.settings.perWeek = n; eq(weekStats().find(q => q.name === 'Biceps').target, WK_TARGET[n], 'cel dla ' + n + ' treningów'); }
  const stary = new Date(Date.now() - 8 * 24 * 36e5).toISOString(), swiezy = new Date(Date.now() - 36e5).toISOString();
  SESS = [{id:'a', date:stary, ex:[{exId:'Barbell_Squat', mode:'reps', sets:[{kg:1, reps:1}]}]},
          {id:'b', date:swiezy, ex:[{exId:'Rope_Jumping', mode:'reps', sets:[{kg:0, reps:100}, {kg:0, reps:100}]}]}];
  eq(weekStats().filter(q => q.sets > 0).map(q => q.name), [], 'starszy niż 7 dni i cardio');
}""")

# ---------- planReview ----------
przypadek('E3 planReview · zwykły: dzień programu FBW 3 dni dostaje odznakę, ma serie i czas, a bez nich ocena zgłasza braki')(r"""() => {
  program('fbw3');
  const r = planReview(S.plans[0]);
  ok(r.ok && !r.issues.length, 'FBW A: ' + r.issues.map(i => i.sh));
  ok(r.total > 0 && r.time > 0, `serie ${r.total}, czas ${r.time}`);
  S.plans = [];
  const maly = planReview({id:'P', name:'Mały', items:[poz('Barbell_Squat', 4), poz('Barbell_Bench_Press_-_Medium_Grip', 2)]});
  ok(!maly.ok && maly.issues.length, 'plan z dwoma ćwiczeniami powinien mieć uwagi');
}""")

przypadek('E3 planReview · brzegowy: pusty plan i plan z samym cardio → bez wyjątku, 0 serii, brak odznaki')(r"""() => {
  const e = planReview({id:'P', name:'Pusty', items:[]});
  eq([e.ok, e.total], [false, 0], 'pusty plan');
  const c = planReview({id:'P', name:'Cardio', items:[poz('Rowing_Stationary', 5), poz('Running_Treadmill', 1)]});
  eq([c.ok, c.issues.length, c.covered.length, c.total], [false, 0, 0, 6], 'samo cardio: bez uwag o partiach, serie liczone do czasu');
}""")

# ---------- programGaps ----------
przypadek('E3 programGaps · zwykły: program tylko z przysiadem – klatka w brakach, czworogłowe nie; lista od największego braku')(r"""() => {
  S.settings.perWeek = 3; S.plans = [{id:'P', name:'x', items:[poz('Barbell_Squat', 4)]}];
  const b = programGaps(), n = b.map(q => q.name);
  ok(n.includes('Klatka – góra') && !n.includes('Czworogłowe uda'), 'braki: ' + n);
  const r = b.map(q => q.sets / q.target); eq(r, [...r].sort((x, y) => x - y), 'od największego braku');
}""")

przypadek('E3 programGaps · brzegowy: brak planów → braki we wszystkich 14 głównych partiach, bez mniejszych; pełny program FBW 3 dni → brak braków')(r"""() => {
  S.plans = [];
  const b = programGaps(); eq(b.length, 14, 'liczba braków bez planów');
  ok(!b.some(q => ['Kaptury', 'Prostowniki grzbietu', 'Przedramiona', 'Przywodziciele'].includes(q.name)), 'mniejsze partie tylko informacyjnie');
  program('fbw3'); eq(programGaps().map(q => q.name), [], 'gotowy program');
}""")

# ---------- progress ----------
przypadek('E3 progress · zwykły: wyniki od najstarszego treningu, najlepsza seria, suma i maksimum powtórzeń')(r"""() => {
  hist(sess('b', 7, E('Barbell_Squat', [105, 5], [100, 8])), sess('a', 0, E('Barbell_Squat', [100, 8], [100, 8])));
  const p = progress('Barbell_Squat');
  eq(p.map(q => [q.date, q.bestKg, q.bestReps, q.reps, q.maxReps]), [[day(0), 100, 8, 16, 8], [day(7), 105, 5, 13, 8]], 'dwa treningi');
  ok(p[1].e1 > p[0].e1 - 1e-9 && p[0].mode === 'reps', 'szacowane maksimum i rodzaj serii');
}""")

przypadek('E3 progress · brzegowy: brak historii → []; ćwiczenie na czas osobno; masa ciała; rodzaj bierze z ostatniego treningu')(r"""() => {
  hist(); eq(progress('Barbell_Squat'), [], 'brak historii');
  hist(sess('b', 7, T('Plank', 50)), sess('a', 0, T('Plank', 30, 40)));
  eq(progress('Plank').map(q => [q.mode, q.best, q.total]), [['time', 40, 70], ['time', 50, 50]], 'serie na czas');
  hist(sess('b', 7, E('Pullups', [0, 9])), sess('a', 0, E('Pullups', [0, 6])));
  eq(progress('Pullups').map(q => [q.bw, q.bestKg, q.maxReps]), [[true, 0, 6], [true, 0, 9]], 'masa ciała');
  hist(sess('b', 7, E('Pullups', [0, 9])), sess('c', 14, T('Pullups', 30)));
  eq(progress('Pullups').map(q => q.mode), ['time'], 'ostatni trening był na czas: tylko serie na czas');
  hist(sess('b', 7, T('Pullups', 30)), sess('c', 14, E('Pullups', [0, 9])));
  eq(progress('Pullups').map(q => q.mode), ['reps'], 'ostatni trening był na powtórzenia: tylko serie na powtórzenia');
}""")

# ---------- progTempo ----------
przypadek('E3 progTempo · zwykły: trzy tygodnie wzrostu szacowanego maksimum → „+12 kg”, rekord na ostatnim treningu')(r"""() => {
  hist(sess('c', 14, E('Barbell_Squat', [110, 5])), sess('b', 7, E('Barbell_Squat', [105, 5])), sess('a', 0, E('Barbell_Squat', [100, 5])));
  const pr = progress('Barbell_Squat'), h = progTempo(pr, pr, false, true);
  ok(h.includes('tp-up') && h.includes('+12 kg') && h.includes('szacowanego maksimum') && h.includes('Rekord na ostatnim treningu'), h);
}""")

przypadek('E3 progTempo · brzegowy: jeden pomiar → nic; ten sam wynik → „Bez zmian”; serie na czas i sama masa ciała liczone w s / powt.')(r"""() => {
  hist(sess('a', 0, E('Barbell_Squat', [100, 5])));
  const p1 = progress('Barbell_Squat'); eq(progTempo(p1, p1, false, true), '', 'jeden pomiar');
  hist(sess('b', 7, E('Barbell_Squat', [100, 5])), sess('a', 0, E('Barbell_Squat', [100, 5])));
  const p2 = progress('Barbell_Squat'), h2 = progTempo(p2, p2, false, true);
  ok(h2.includes('Bez zmian') && !h2.includes('tp-up'), h2);
  hist(sess('b', 7, T('Plank', 60)), sess('a', 0, T('Plank', 30)));
  const pt = progress('Plank'); ok(progTempo(pt, pt, true, false).includes('+30 s'), 'czas: ' + progTempo(pt, pt, true, false));
  hist(sess('b', 7, E('Pushups', [0, 20])), sess('a', 0, E('Pushups', [0, 10])));
  const pb = progress('Pushups'); ok(progTempo(pb, pb, false, false).includes('+10 powt.'), 'masa ciała: ' + progTempo(pb, pb, false, false));
}""")

przypadek('E3 progTempo · brzegowy: STALL_N treningów bez poprawy daje ostrzeżenie o zastoju, mniej – nie')(r"""() => {
  const n = k => { hist(...Array.from({length:k}, (_, i) => sess('s' + i, 7 * (k - 1 - i), E('Barbell_Squat', [100, 5])))); const p = progress('Barbell_Squat'); return progTempo(p, p, false, true); };
  ok(!n(STALL_N - 1).includes('stall'), 'przed progiem nie ma zastoju');
  ok(n(STALL_N + 1).includes('stall'), 'po progu jest zastój: ' + n(STALL_N + 1));
}""")

# ---------- suggestOrder ----------
przypadek('E3 suggestOrder · zwykły: biceps przed przysiadem → przysiad pierwszy, changed = true; dobra kolejność zostaje')(r"""() => {
  const k = (...ids) => { const s = suggestOrder({items:ids.map(id => poz(id))}); return {changed:s.changed, ord:s.sorted.map(x => x.it.exId)}; };
  eq(k('Barbell_Curl', 'Barbell_Squat'), {changed:true, ord:['Barbell_Squat', 'Barbell_Curl']}, 'zamiana');
  eq(k('Barbell_Squat', 'Barbell_Curl'), {changed:false, ord:['Barbell_Squat', 'Barbell_Curl']}, 'bez zmian');
}""")

przypadek('E3 suggestOrder · brzegowy: pusty plan, jedno ćwiczenie, cardio na początku, nieznane ćwiczenie → bez wyjątku')(r"""() => {
  const k = (...ids) => suggestOrder({items:ids.map(id => poz(id))});
  eq([k().changed, k().sorted.length], [false, 0], 'pusty plan');
  eq(k('Barbell_Squat').changed, false, 'jedno ćwiczenie');
  eq(k('Running_Treadmill', 'Barbell_Squat').sorted.map(x => x.it.exId), ['Barbell_Squat', 'Running_Treadmill'], 'cardio na koniec');
  eq(k('Nie_ma_takiego', 'Barbell_Squat').sorted.length, 2, 'nieznane ćwiczenie');
}""")

# ---------- swapCandidates ----------
przypadek('E3 swapCandidates · zwykły: zamienniki przysiadu – do 6, bez niego samego, bez cardio, z ćwiczeniami na nogi')(r"""() => {
  const l = swapCandidates('Barbell_Squat').map(e => e.id);
  ok(l.length > 0 && l.length <= 6, 'liczba: ' + l.length);
  ok(!l.includes('Barbell_Squat'), 'bez siebie');
  ok(l.includes('Front_Barbell_Squat') && l.includes('Leg_Press'), 'ćwiczenia na te same mięśnie: ' + l);
  ok(l.every(id => getEx(id).group !== 'Cardio'), 'bez cardio');
  eq(swapCandidates('Barbell_Squat', 2).length, 2, 'parametr n');
}""")

przypadek('E3 swapCandidates · brzegowy: cardio dostaje tylko cardio, nieznane ćwiczenie → [] bez wyjątku, z jednego pola innego niż oryginału najwyżej SWAP_PER_TIER propozycji')(r"""() => {
  const c = swapCandidates('Running_Treadmill').map(e => getEx(e.id).group);
  ok(c.length > 0 && c.every(g => g === 'Cardio'), 'cardio: ' + c);
  eq(swapCandidates('Nie_ma_takiego'), [], 'nieznane ćwiczenie');
  const pola = {};
  for (const e of swapCandidates('Barbell_Squat')) pola[exOrd(e)] = (pola[exOrd(e)] || 0) + 1;
  ok(Object.entries(pola).every(([t, n]) => +t === exOrd(getEx('Barbell_Squat')) || n <= SWAP_PER_TIER), 'z jednego pola najwyżej SWAP_PER_TIER: ' + JSON.stringify(pola));
}""")

if __name__ == '__main__':
    main(Z)
