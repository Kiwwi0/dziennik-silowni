#!/usr/bin/env python3
"""E3: testy logiki danych – po jednym zwykłym i co najmniej jednym brzegowym przypadku na funkcję: normalize, normalizeDiet, normalizeDays,
sortSess, shareSanitize, a do tego droga „kopia → przywracanie” (eksport z Ustawień, czyszczenie importSanitize, przywrócenie na pustym stanie
i drugi raz na pełnym). Nazwa przypadku: „E3 funkcja · zwykły/brzegowy: …”. Uruchomienie: python3 testy/logika/uruchom.py albo samo to:
python3 testy/logika/dane.py (po `python3 -I zrodla/build.py`). Zapis w bazie i scalanie: testy/zapis/test_zapis.js; kopia na stanie z main: test dymny."""
from silnik import Zestaw, main

Z = Zestaw('dane')
przypadek = Z.przypadek

Z.pomocniki = r"""
window.wpis = (id, k, o = 1) => ({id, pid:null, n:id, g:null, k, b:1, w:1, t:1, o});
window.sesja = (id, data, kg = 100) => ({id, date:data, dur:600, planId:null, planName:'', dayId:null, dayName:'Trening', ex:[{exId:'Barbell_Squat', name:'Przysiad', mode:'reps', sets:[{kg, reps:5}]}]});
"""

# ---------- normalize ----------
przypadek('E3 normalize · zwykły: stan z planem i ustawieniami zostaje, brakujące ustawienia dostają domyślne, serie przycięte do LIM')(r"""() => {
  const n = normalize({plans:[{id:'p', name:'a', items:[{exId:'Barbell_Squat', sets:[{reps:999, kg:5000}]}]}], custom:[{id:'c_1'}], settings:{perWeek:2}});
  eq([n.v, n.plans.length, n.plans[0].items[0].sets, n.custom.length], [2, 1, [{reps:LIM.reps, kg:LIM.kg}], 1], 'plan');
  eq([n.settings.perWeek, n.settings.restSet], [2, DEF_SETTINGS.restSet], 'ustawienia: własne i domyślne');
}""")

przypadek('E3 normalize · brzegowy: null, napis i tablica → pusty stan z ustawieniami domyślnymi; custom nie-tablica → []; stary układ planu z dniami → osobne plany')(r"""() => {
  for (const zle of [null, undefined, 'x', 5, true]) eq(normalize(zle), blankState(), 'wejście ' + JSON.stringify(zle));
  const a = normalize({plans:[], custom:{a:1}, settings:null}); eq([a.custom, a.settings], [[], DEF_SETTINGS], 'custom i ustawienia');
  const o = normalize({plans:{p1:{id:'p1', name:'A', items:[]}}}); eq(o.plans, [], 'plany jako obiekt (nie tablica) → brak planów');
  const st = normalize({plans:[{id:'p', name:'A', days:[{id:'d1', name:'X', items:[]}, {id:'d2', name:'Y', items:[]}]}, {id:'q', name:'B', days:[{name:'jedyny', items:[]}]}, null, 5]});
  eq(st.plans.map(q => [q.id, q.name]), [['d1', 'A – X'], ['d2', 'A – Y'], ['q', 'B']], 'stary układ: plan z dniami rozbity na plany');
}""")

# ---------- normalizeDiet ----------
przypadek('E3 normalizeDiet · zwykły: cele, własny produkt i posiłki; zły cel → null, cel ponad granicę przycięty, duplikat id odrzucony')(r"""() => {
  const d = normalizeDiet({goals:{k:'abc', b:99999, w:-5, t:'120'}, mine:[{id:'a', n:'Chleb', k:250, b:8, w:50, t:2, u:'g'}, {id:'a', n:'Dup', k:1, b:1, w:1, t:1}, {n:'bez id'}, 5, null]});
  eq([d.goals.k, d.goals.b, d.goals.w, d.goals.t], [null, DLIM.gmac, null, 120], 'cele');
  eq(d.mine.map(p => [p.id, p.n, p.k]), [['a', 'Chleb', 250]], 'produkty');
  eq(d.meals.map(m => m.id), ['sn', 'ob', 'ko', 'pr'], 'posiłki domyślne');
}""")

przypadek('E3 normalizeDiet · brzegowy: null i śmieci → pusta dieta; produkty jako obiekt {id: produkt}; masa ciała poza 30–300 kg i zły klucz dnia odrzucone')(r"""() => {
  const p = normalizeDiet(null);
  eq([p.goals, p.mine, p.wt, p.tpl, p.wg, p.prof], [{k:null, b:null, w:null, t:null}, [], {}, {}, null, null], 'pusta dieta');
  for (const zle of ['x', 5, [], true]) eq(normalizeDiet(zle).mine, [], 'wejście ' + JSON.stringify(zle));
  const o = normalizeDiet({mine:{abc:{n:'Ser', k:300, b:20, w:1, t:25}}, wt:{'2026-01-05':80.04, '2026-01-06':5, '2026-01-07':999, zly:70}});
  eq([o.mine.map(x => x.id), o.wt], [['abc'], {'2026-01-05':80}], 'produkty z obiektu i masa ciała');
}""")

# ---------- normalizeDays ----------
przypadek('E3 normalizeDays · zwykły: dzień z wpisem – liczby z napisu zamienione, posiłki uzupełnione do czterech, kolejność o zachowana')(r"""() => {
  const d = normalizeDays({'2026-01-05':{meals:{sn:[{id:'a', n:'x', k:'100', b:1, w:1, t:1}]}, wa:500, tr:true}});
  const day = d['2026-01-05'];
  eq([Object.keys(day.meals), day.meals.sn[0].k, day.wa, day.tr], [['sn', 'ob', 'ko', 'pr'], 100, 500, true], 'dzień');
}""")

przypadek('E3 normalizeDays · brzegowy: null → {}; klucz spoza RRRR-MM-DD odrzucony; dzień null i wpis bez id nie wywalają; format bazy {e:{id:wpis}} czytany jak {meals}')(r"""() => {
  eq([normalizeDays(null), normalizeDays(undefined), normalizeDays('x'), normalizeDays({zly:{meals:{}}, '5.1.2026':{}})], [{}, {}, {}, {}], 'złe wejście');
  const d = normalizeDays({'2026-01-06':null, '2026-01-07':{meals:{sn:[{n:'bez id', k:5, b:0, w:0, t:0}]}}, '2026-01-08':{e:{x1:{n:'z bazy', m:'ob', k:7, b:0, w:0, t:0, o:2}}}});
  eq(Object.keys(d), ['2026-01-06', '2026-01-07', '2026-01-08'], 'klucze');
  eq([d['2026-01-06'].meals.sn.length, d['2026-01-07'].meals.sn.length, d['2026-01-07'].meals.sn[0].id.length > 0, d['2026-01-08'].meals.ob.map(e => [e.id, e.n])], [0, 1, true, [['x1', 'z bazy']]], 'dni');
}""")

# ---------- sortSess ----------
przypadek('E3 sortSess · zwykły: treningi od najnowszego, serie przycięte do LIM; ta sama data zachowuje kolejność')(r"""() => {
  const l = sortSess([sesja('a', '2026-01-01T10:00:00Z'), sesja('b', '2026-03-01T10:00:00Z', 999), sesja('c', '2026-02-01T10:00:00Z')]);
  eq([l.map(s => s.id), l[0].ex[0].sets[0].kg], [['b', 'c', 'a'], LIM.kg], 'kolejność i przycięcie');
}""")

przypadek('E3 sortSess · brzegowy: null i [] → []; wpis bez tablicy ex i bez daty nie wywala sortowania')(r"""() => {
  eq([sortSess(null), sortSess(undefined), sortSess([])], [[], [], []], 'puste');
  const l = sortSess([{id:'x', date:'2026-02-01T10:00:00Z', ex:'zle'}, sesja('c', '2026-03-01T10:00:00Z'), {id:'y'}]);
  eq(l.length, 3, 'nic nie zginęło');
  eq(l.filter(s => s.date).map(s => s.id), ['c', 'x'], 'trening z datą: najnowszy pierwszy');
}""")

przypadek('E3 sortSess · brzegowy: element null na liście nie wywala sortowania', znany='ZB-E3-1: sortSess ma w map() obsługę pustych elementów (x && …), ale sort() czyta a.date i rzuca „Cannot read properties of null” – jeden null w zapisanych treningach psuje start aplikacji. Poprawka: filter(Boolean) przed sort (zleca się osobno)', znany_tekst="reading 'date'")(r"""() => {
  const l = sortSess([sesja('a', '2026-01-01T10:00:00Z'), null, sesja('b', '2026-03-01T10:00:00Z')]);
  eq(l.filter(Boolean).map(s => s.id), ['b', 'a'], 'null pominięty albo na końcu');
}""")

# ---------- shareSanitize ----------
przypadek('E3 shareSanitize · zwykły: kod planu z ćwiczeniem i własnym ćwiczeniem → liczby w granicach, nieznane pola wycięte, ssNext ostatniej pozycji zdjęty (D6)')(r"""() => {
  const s = shareSanitize({from:'Ola', plan:{name:'Mój', items:[{exId:'Barbell_Squat', rest:99999, note:'n', ssNext:1, kgAt:123, evil:1,
    sets:[{reps:500, kg:-3, bReps:7, evil:1}, null, {reps:'x', kg:'12'}]}]}, custom:[{id:'c_ab1', name:'', group:'g', primary:['a']}, {id:'../evil'}, null]});
  eq([s.from, s.name, s.items.length], ['Ola', 'Mój', 1], 'plan');
  const it = s.items[0];
  eq([it.rest, it.ssNext, 'kgAt' in it, 'evil' in it, it.sets], [LIM.sec, false, false, false, [{reps:LIM.reps, kg:0, bReps:7}, {reps:10, kg:12}]], 'pozycja');
  eq(s.custom.map(c => [c.id, c.name, c.custom]), [['c_ab1', 'Ćwiczenie', true]], 'własne ćwiczenia: zły identyfikator odrzucony');
}""")

przypadek('E3 shareSanitize · brzegowy: brak planu, pusta lista albo ćwiczenie bez exId → null; ćwiczenie na czas ma sec, nie reps; limity 60 pozycji i MAX_SETS serii')(r"""() => {
  eq([shareSanitize(null), shareSanitize({}), shareSanitize({plan:{items:[]}}), shareSanitize({plan:{items:[{exId:5}]}}), shareSanitize('x')], [null, null, null, null, null], 'złe wejście');
  const t = shareSanitize({plan:{items:[{exId:'Plank', mode:'time', sets:[{sec:99999, kg:null}]}]}}).items[0];
  eq([t.mode, t.sets], ['time', [{sec:LIM.sec, kg:null}]], 'czas');
  const wiele = shareSanitize({plan:{items:Array.from({length:100}, () => ({exId:'Plank', sets:Array.from({length:50}, () => ({reps:5}))}))}});
  eq([wiele.items.length, wiele.items[0].sets.length], [60, MAX_SETS], 'limity');
}""")

# ---------- droga „kopia → przywracanie” ----------
# Pełny stan: plan z polami B4, własne ćwiczenie, ustawienia, dwa treningi, dieta (cele, produkt, masa, gotowy posiłek, woda, suplement, profil), dwa dni diety.
STAN = r"""
  const dzis = dietToday(), wczoraj = shiftKey(dzis, -1);
  S = normalize({plans:[{id:'p1', name:'FBW A', items:[{id:'i1', exId:'Barbell_Squat', mode:'reps', rest:100, restAfter:130, note:'głęboko', kgAt:1794000000000,
      sets:[{reps:8, kg:60, bReps:8}, {reps:8, kg:60}]}]}], custom:[{id:'c_moje', name:'Moje wyciskanie', group:'Klatka piersiowa', equipment:'Hantle', mode:'reps', steps:['a'], tips:[], primary:['Pectoralis'], secondary:[], custom:true, level:''}],
    settings:{perWeek:4, bar:15}});
  SESS = sortSess([sesja('s1', '2026-01-10T10:00:00.000Z', 80), sesja('s2', '2026-02-10T10:00:00.000Z', 85)]);
  DIET = normalizeDiet({goals:{k:2200, b:150}, goalsT:{k:2500}, mine:[{id:'chleb', n:'Chleb', k:250, b:8, w:50, t:2, u:'g'}], wt:{[wczoraj]:80.5}, wg:2500,
    tpl:{t1:{id:'t1', n:'Owsianka', items:[{n:'Płatki', k:200, b:7, w:30, t:4, g:50}]}}, sup:{s1:{id:'s1', n:'Kreatyna', d:'5 g', o:1}}, prof:{sex:'m', by:2000, h:180, pal:1.55, goal:'utr'}});
  syncMeals();
  DAYS = normalizeDays({[wczoraj]:{meals:{sn:[wpis('w1', 300, 1), wpis('w2', 400, 2)]}, wa:1500, sp:{s1:true}, tr:true}, [dzis]:{meals:{ob:[wpis('d1', 700, 1)]}}});
"""
MIGAWKA = r"""
  const kanon = v => Array.isArray(v) ? v.map(kanon) : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort().map(k => [k, kanon(v[k])])) : v;
  const migawka = () => JSON.stringify(kanon({plans:S.plans, custom:S.custom, settings:S.settings, sess:SESS.map(s => s.id).sort(), mine:DIET.mine.map(p => p.id), goals:DIET.goals, goalsT:DIET.goalsT, wt:DIET.wt, wg:DIET.wg,
    tpl:Object.keys(DIET.tpl), sup:Object.keys(DIET.sup), prof:DIET.prof, dni:Object.fromEntries(Object.entries(DAYS).map(([k, d]) => [k, {w:Object.values(d.meals).flat().map(e => e.id).sort(), wa:d.wa || 0, sp:d.sp || null, tr:d.tr}]))}));
  const taSama = (przed, po, co) => { const A = JSON.parse(przed), B = JSON.parse(po); for (const k of Object.keys(A)) eq(B[k], A[k], co + ': ' + k); };
  const eksport = async () => { sheets.length = 0; openSheet({type:'settings'}); await ACT.exportPrep(); const k = JSON.parse(topSheet().exp); sheets.length = 0; renderSheet(); return k; };
  const przywroc = k => { sheets.length = 0; openSheet({type:'settings'}); document.querySelector('#imp').value = typeof k === 'string' ? k : JSON.stringify(k); ACT.importAsk(); if (topSheet().type === 'confirm') ACT.confirmOk(); };
  const czekaj = async w => { for (let i = 0; i < 100 && !w(); i++) await new Promise(r => setTimeout(r, 20)); };
"""

przypadek('E3 kopia → przywracanie · zwykły: eksport z pełnego stanu, przywrócenie na pustym urządzeniu daje ten sam stan (plan z kgAt i bReps, własne ćwiczenie, treningi, dieta, dni)')(r"""async () => {""" + STAN + MIGAWKA + r"""
  const przed = migawka(), kopia = await eksport();
  eq([kopia.app, kopia.v, kopia.sessions.length, kopia.state.plans.length, Object.keys(kopia.dietDays).length], ['dziennik-silowni', 1, 2, 1, 2], 'nagłówek i zawartość kopii');
  S = blankState(); SESS = []; DIET = normalizeDiet(null); DAYS = {}; syncMeals();
  przywroc(kopia);
  await czekaj(() => SESS.length === 2 && Object.keys(DAYS).length === 2);
  taSama(przed, migawka(), 'po przywróceniu');
  const it = S.plans[0].items[0]; eq([it.kgAt, it.sets[0].bReps, it.note], [1794000000000, 8, 'głęboko'], 'pola planu B4 przeszły przez kopię');
}""")

przypadek('E3 kopia → przywracanie · brzegowy: przywrócenie tej samej kopii drugi raz niczego nie dubluje (treningi, wpisy diety, produkty, posiłki)')(r"""async () => {""" + STAN + MIGAWKA + r"""
  const kopia = await eksport(), przed = migawka();
  przywroc(kopia);
  await new Promise(r => setTimeout(r, 300));
  przywroc(kopia);
  await new Promise(r => setTimeout(r, 300));
  taSama(przed, migawka(), 'po dwukrotnym przywróceniu');
  eq(DIET.meals.length, 4, 'posiłki bez duplikatów');
}""")

przypadek('E3 kopia → przywracanie · brzegowy: kopia z uszkodzonymi pozycjami – importSanitize je pomija i liczy, reszta wraca; nie-kopia i zepsuty JSON zostawiają dane bez zmian')(r"""async () => {""" + STAN + MIGAWKA + r"""
  const kopia = await eksport(), przed = migawka();
  // zła kopia: zmiany nie ma
  for (const zla of ['{nie json', JSON.stringify({app:'inna', state:{}}), JSON.stringify({app:'dziennik-silowni'})]){ przywroc(zla); ok(topSheet().type !== 'confirm', 'nie-kopia nie pyta o przywrócenie: ' + zla); }
  taSama(przed, migawka(), 'zła kopia nie zmienia danych');
  // kopia z uszkodzeniami
  const c = JSON.parse(JSON.stringify(kopia));
  c.sessions.push({id:'zly1', date:'nie-data', ex:[]}, {id:'zly2', date:'2026-03-01T10:00:00.000Z', ex:[{exId:'../x', sets:[{reps:1}]}]}, null, 5);
  c.state.plans.push({id:'p2', name:'Zepsuty', items:[{exId:'bez spacji', sets:[]}, null, {exId:'Plank', sets:[{reps:99999}]}]});
  const w = importSanitize(c.state, c.sessions);
  eq([w.sessions.map(s => s.id).sort(), w.skipped], [['s1', 's2'], 7], 'czyszczenie: dobre treningi zostają, uszkodzone liczone');
  eq(w.state.plans[1].items.map(i => [i.exId, i.sets[0].reps]), [['Plank', LIM.reps]], 'uszkodzona pozycja planu wypadła, liczba przycięta');
  S = blankState(); SESS = [];
  przywroc(c); await czekaj(() => SESS.length === 2);
  eq([SESS.map(s => s.id).sort(), S.plans.map(p => p.id)], [['s1', 's2'], ['p1', 'p2']], 'po przywróceniu uszkodzonej kopii');
  ok(document.querySelector('#toast').textContent.includes('Pominięto 7'), 'komunikat o pominiętych: ' + document.querySelector('#toast').textContent);
}""")

if __name__ == '__main__':
    main(Z)
