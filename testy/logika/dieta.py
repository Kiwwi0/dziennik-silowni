#!/usr/bin/env python3
"""E3: testy logiki diety – po jednym zwykłym i co najmniej jednym brzegowym przypadku na funkcję:
calcNeeds, packFromQty, offToProd, normEan, macroFor, tplScale, dietWeek, fixCanon, mergeDays.
Nazwa przypadku: „E3 funkcja · zwykły/brzegowy: …”. Uruchomienie: python3 testy/logika/uruchom.py albo samo to: python3 testy/logika/dieta.py
(po `python3 -I zrodla/build.py`). Szersze testy diety (zapis, baza, skaner, masa ciała): testy/dieta/test_dieta.py."""
from silnik import Zestaw, main

Z = Zestaw('dieta')
przypadek = Z.przypadek

Z.pomocniki = r"""
window.wpis = (id, k, o = 1) => ({id, pid:null, n:id, g:null, k, b:1, w:1, t:1, o});
// poniedziałek poprzedniego tygodnia: cały ten tydzień jest miniony
window.pnTydzienTemu = () => { const t = dietToday(); return shiftKey(t, -((keyToDate(t).getDay() + 6) % 7) - 7); };
"""

# ---------- calcNeeds ----------
przypadek('E3 calcNeeds · zwykły: mężczyzna 30 lat, 180 cm, 80 kg, aktywność 1,55, utrzymanie → BMR 1780, 2760 kcal, białko 145, tłuszcz 75, węgle 375')(r"""() => {
  const y = new Date().getFullYear();
  const n = calcNeeds({by:y - 30, h:180, sex:'m', pal:1.55, goal:'utr'}, 80);
  eq([n.bmr, n.tdee, n.kcal, n.b, n.t, n.w, n.floored, n.high], [1780, 2759, 2760, 145, 75, 375, false, false], 'wynik');
  const k = calcNeeds({by:y - 30, h:180, sex:'k', pal:1.55, goal:'utr'}, 80);
  eq(k.bmr, 1780 - 166, 'kobieta: stała −161 zamiast +5');
  ok(calcNeeds({by:y - 30, h:180, sex:'m', pal:1.55, goal:'masa'}, 80).kcal > n.kcal && calcNeeds({by:y - 30, h:180, sex:'m', pal:1.55, goal:'red'}, 80).kcal < n.kcal, 'masa więcej, redukcja mniej');
}""")

przypadek('E3 calcNeeds · brzegowy: redukcja nie schodzi poniżej BMR (floored), duża otyłość liczy białko od masy referencyjnej (BMI ≥ 30)')(r"""() => {
  const y = new Date().getFullYear();
  const low = calcNeeds({by:y - 60, h:150, sex:'k', pal:1.2, goal:'red'}, 40);
  eq([low.floored, low.kcal, low.kcal >= low.bmr], [true, 880, true], 'podłoga BMR');
  const hi = calcNeeds({by:y - 40, h:170, sex:'m', pal:1.375, goal:'utr'}, 130);
  eq([hi.high, hi.b], [true, Math.round(hi.ref * 1.8 / 5) * 5], 'białko od masy należnej, nie od 130 kg');
  ok(hi.b < 130 * 1.8 / 2 + 60, 'białko dużo mniejsze niż 1,8 g × 130 kg');
}""")

# ---------- packFromQty ----------
przypadek('E3 packFromQty · zwykły: „500 g” → 500, „1,5 l” → 1500, „2 kg” → 2000, „330 ml” → 330')(r"""() => {
  eq(['500 g', '1,5 l', '2 kg', '330 ml', '25 cl'].map(packFromQty), [500, 1500, 2000, 330, 250], 'jednostki');
}""")

przypadek('E3 packFromQty · brzegowy: wielopak „6 x 100 g” → 600, „250g (2 x 125 g)” → 250; bez jednostki, zero, śmieci, null i ponad limit → null')(r"""() => {
  eq(['6 x 100 g', '6×100 g', '250g (2 x 125 g)'].map(packFromQty), [600, 600, 250], 'wielopaki');
  eq(['', 'abc', '0 g', '12', null, undefined, '99999 kg'].map(packFromQty), [null, null, null, null, null, null, null], 'odrzucone');
}""")

# ---------- offToProd ----------
przypadek('E3 offToProd · zwykły: mleko z Open Food Facts → produkt ze skanu: nazwa, marka, ml, kcal, makro na 100 ml, porcja i opakowanie')(r"""() => {
  const p = offToProd('5900000000000', {product_name:'  Mleko ', brands:'Mlekovita, X', quantity:'1 l', serving_quantity:'250',
    nutriments:{'energy-kcal_100g':'46', proteins_100g:3.2, carbohydrates_100g:4.8, fat_100g:1.5}});
  eq([p.n, p.brand, p.u, p.k, p.b, p.w, p.t, p.pg, p.pk, p.src, p.ean], ['Mleko', 'Mlekovita', 'ml', 46, 3.2, 4.8, 1.5, 250, 1000, 'scan', '5900000000000'], 'produkt');
}""")

przypadek('E3 offToProd · brzegowy: pusty obiekt → braki jako null (bez wyjątku); kcal tylko w kJ przeliczone; nazwa i marka przycięte')(r"""() => {
  const e = offToProd('1', {});
  eq([e.n, e.k, e.b, e.w, e.t, e.f, e.pg, e.pk, e.u], ['', null, null, null, null, null, null, null, 'g'], 'pusty obiekt');
  eq(offToProd('1', {product_name:'A', nutriments:{energy_100g:418.4}}).k, 100, 'kJ → kcal');
  const d = offToProd('1', {product_name:'x'.repeat(200), brands:'y'.repeat(200)});
  eq([d.n.length, d.brand.length], [80, 60], 'przycięcie');
  eq(offToProd('1', {quantity:'500 g (20 ml)'}).u, 'g', 'gdy opis ma gramy i mililitry, liczy się pierwsze');
}""")

# ---------- normEan ----------
przypadek('E3 normEan · zwykły: 13 cyfr bez zmian, spacje i myślniki usuwane, 12 cyfr (UPC-A) → 13 z zerem, 8 cyfr zostaje')(r"""() => {
  eq([normEan('5900000000000'), normEan(' 590 000-000 0000 '), normEan('123456789012'), normEan('12345670')], ['5900000000000', '5900000000000', '0123456789012', '12345670'], 'kody');
}""")

przypadek('E3 normEan · brzegowy: zła długość, puste i null → null; tryb ścisły (strict) sprawdza cyfrę kontrolną')(r"""() => {
  eq([normEan('123'), normEan(''), normEan(null), normEan(undefined), normEan('abcdefghijklm')], [null, null, null, null, null], 'odrzucone');
  eq([normEan('4006381333931', true), normEan('4006381333932', true), normEan('4006381333932')], ['4006381333931', null, '4006381333932'], 'cyfra kontrolna tylko w trybie ścisłym');
}""")

# ---------- macroFor ----------
przypadek('E3 macroFor · zwykły: 150 g produktu 250 kcal / 10 / 30 / 5,5 na 100 g → 375 / 15 / 45 / 8,3')(r"""() => {
  eq(macroFor({k:250, b:10, w:30, t:5.5}, 150), {k:375, b:15, w:45, t:8.3}, '150 g');
}""")

przypadek('E3 macroFor · brzegowy: 0 g → same zera; ułamki zaokrąglane do 0,1; bardzo mała ilość')(r"""() => {
  eq(macroFor({k:250, b:10, w:30, t:5.5}, 0), {k:0, b:0, w:0, t:0}, '0 g');
  eq(macroFor({k:100, b:1, w:1, t:1}, 33.3), {k:33.3, b:0.3, w:0.3, t:0.3}, 'zaokrąglenie');
  eq(macroFor({k:884, b:0, w:0, t:100}, 0.4), {k:3.5, b:0, w:0, t:0.4}, '0,4 g oleju');
}""")

# ---------- tplScale ----------
przypadek('E3 tplScale · zwykły: gotowy posiłek ×1,5 – makro i gramy rosną, sztuki przeliczone z porcji (g = sztuki × porcja)')(r"""() => {
  const t = {items:[{n:'a', k:100, b:10, w:5, t:1, g:100}, {n:'b', k:50, b:1, w:2, t:3, q:2, pg:30, g:60}]};
  eq(tplScale(t, 1.5), [{n:'a', k:150, b:15, w:7.5, t:1.5, g:150}, {n:'b', k:75, b:1.5, w:3, t:4.5, q:3, pg:30, g:90}], '×1,5');
  eq(tplScale(t, 1).map(o => [o.k, o.g]), [[100, 100], [50, 60]], '×1 nic nie zmienia');
}""")

przypadek('E3 tplScale · brzegowy: pusty posiłek → []; ×0,5 liczby sztuk; nie zmienia oryginału; wpis bez gramów zostaje bez gramów')(r"""() => {
  eq(tplScale({items:[]}, 2), [], 'pusty');
  const t = {items:[{n:'a', k:40, b:1, w:1, t:1}, {n:'b', k:50, b:1, w:2, t:3, q:1, pg:30, g:30}]}, przed = JSON.stringify(t);
  const s = tplScale(t, 0.5);
  eq([s[0].g, s[0].k, s[1].q, s[1].g], [undefined, 20, 0.5, 15], 'połowa');
  eq(JSON.stringify(t), przed, 'oryginał bez zmian');
  ok(TPL_MULTS.every(f => tplScale(t, f).every(o => Number.isFinite(o.k))), 'wszystkie mnożniki z listy dają liczby');
}""")

# ---------- dietWeek ----------
przypadek('E3 dietWeek · zwykły: tydzień z trzema dniami (2000 / 2300 / 1000 kcal przy celu 2000) → średnia 1767, w celu 1 z 3, statusy ok / bad / bad')(r"""() => {
  const pn = pnTydzienTemu(); DIET = normalizeDiet({goals:{k:2000}}); DAYS = {};
  [2000, 2300, 1000].forEach((k, i) => { DAYS[shiftKey(pn, i)] = {meals:{sn:[wpis('x' + i, k)]}}; });
  const w = dietWeek(pn);
  eq([w.cnt, Math.round(w.k), w.gk, w.inGoal, w.goalN, w.days.map(d => d.st)], [3, 1767, 2000, 1, 3, ['ok', 'bad', 'bad', 'empty', 'empty', 'empty', 'empty']], 'tydzień');
  eq(dietWeek(shiftKey(pn, 4)).days[0].key, pn, 'tydzień liczony od poniedziałku także dla środka tygodnia');
}""")

przypadek('E3 dietWeek · brzegowy: tydzień bez wpisów → cnt 0 i średnie null; dzisiejszy dzień „now” nie liczy się do średniej; dzień bez celu = „nog”; dni przyszłe puste')(r"""() => {
  DAYS = {}; DIET = normalizeDiet({goals:{k:2000}});
  const e = dietWeek(dietToday()); eq([e.cnt, e.k, e.now, e.days.length, e.inGoal], [0, null, false, 7, 0], 'pusty tydzień');
  DAYS[dietToday()] = {meals:{sn:[wpis('d', 500)]}};
  const t = dietWeek(dietToday()); eq([t.cnt, t.now, t.days.find(d => d.key === dietToday()).st], [0, true, 'now'], 'dziś jeszcze trwa');
  ok(t.days.filter(d => d.key > dietToday()).every(d => d.future && d.n === 0), 'dni przyszłe');
  const pn = pnTydzienTemu(); DIET = normalizeDiet({}); DAYS = {[pn]:{meals:{sn:[wpis('g', 900)]}}};
  eq(dietWeek(pn).days[0].st, 'nog', 'brak celu');
}""")

# ---------- fixCanon ----------
przypadek('E3 fixCanon · zwykły: nazwa bez wielkości liter i polskich znaków, wartości zaokrąglone do 1 kcal i 0,1 g')(r"""() => {
  eq(fixCanon('n', {n:'Żółty Ser', brand:'Łaciate'}), fixCanon('n', {n:'zolty ser', brand:'laciate'}), 'ta sama nazwa');
  ok(fixCanon('n', {n:'Ser', brand:'A'}) !== fixCanon('n', {n:'Ser', brand:'B'}), 'inna marka = inna wersja');
  eq(fixCanon('w', {u:'g', k:100.4, b:10.04, w:5, t:2, f:0}), fixCanon('w', {u:'g', k:100, b:10, w:5, t:2}), 'zaokrąglenie wartości');
}""")

przypadek('E3 fixCanon · brzegowy: pusty produkt nie rzuca i daje zera; gramy ≠ mililitry; 100,6 kcal to już 101')(r"""() => {
  eq(fixCanon('w', {}), '["g",0,0,0,0,0]', 'pusty');
  eq(fixCanon('n', {}), '|', 'pusta nazwa i marka');
  ok(fixCanon('w', {u:'ml', k:100}) !== fixCanon('w', {u:'g', k:100}), 'jednostka');
  eq(fixCanon('w', {u:'ml', k:100.6, b:10.04, w:5, t:2}), '["ml",101,10,5,2,0]', 'zaokrąglenie kcal');
}""")

# ---------- mergeDays ----------
przypadek('E3 mergeDays · zwykły: dwa warianty dnia → suma wpisów po id (wpis z b wygrywa), posiłki posortowane po o, woda z a, suplementy sumowane, ręczny znacznik i cel z b')(r"""() => {
  const a = {meals:{sn:[wpis('1', 100, 1), wpis('2', 200, 2)]}, wa:500, sp:{s1:true}};
  const b = {meals:{sn:[wpis('2', 250, 2), wpis('3', 300, 0)], ob:[wpis('4', 50, 1)]}, tr:true, sp:{s2:true}, cel:{g:{k:1}, gt:{}}};
  const m = mergeDays(a, b);
  eq([m.meals.sn.map(x => [x.id, x.k]), m.meals.ob.map(x => x.id), m.tr, m.wa, m.sp, m.cel], [[['3', 300], ['1', 100], ['2', 250]], ['4'], true, 500, {s1:true, s2:true}, {g:{k:1}, gt:{}}], 'scalony dzień');
}""")

przypadek('E3 mergeDays · brzegowy: dwa puste dni → pusty dzień bez pól dodatkowych; wpis przeniesiony do innego posiłku nie dubluje się; woda tylko w b')(r"""() => {
  const p = mergeDays(blankDay(), blankDay());
  eq([Object.values(p.meals).flat().length, 'wa' in p, 'sp' in p, 'tr' in p, 'cel' in p], [0, false, false, false, false], 'puste dni');
  const m = mergeDays({meals:{sn:[wpis('1', 100)]}}, {meals:{ob:[wpis('1', 100)]}, wa:750});
  eq([m.meals.sn || [], m.meals.ob.map(x => x.id), m.wa], [[], ['1'], 750], 'ten sam wpis w innym posiłku – zostaje wersja z b');
}""")

if __name__ == '__main__':
    main(Z)
