#!/usr/bin/env python3
"""Testy karty ćwiczenia (D5), na sztucznych danych.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/karta/test_karta.py
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium z włączonym manekinem 3D (pliki z web/: miesnie3d.js,
lib/, models/; WebGL programowy). YouTube jest sztuczny: skrypt iframe_api zastępuje atrapa, która tylko zapisuje wywołania.
Nic nie wychodzi do sieci. Każdy przypadek zaczyna od świeżej strony i pustego localStorage.
"""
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
M3D = '{"js":"./miesnie3d.js","glb":"./models/miesnie.glb"}'
TYPY = {'.js': 'text/javascript', '.glb': 'model/gltf-binary'}

ATRAPA_YT = r"""
window.__yt = {players:0, calls:[]};
window.YT = {Player: function(el, o){
  __yt.players++; __yt.video = o.videoId; __yt.vars = o.playerVars;
  let st = -1;
  const zmiana = v => { st = v; o.events.onStateChange({data:v}); };
  this.playVideo = () => { __yt.calls.push('play'); zmiana(1); };
  this.pauseVideo = () => { __yt.calls.push('pause'); zmiana(2); };
  this.mute = this.unMute = this.seekTo = this.destroy = () => {};
  this.setPlaybackRate = r => __yt.calls.push('tempo ' + r);
  this.getDuration = () => 30; this.getCurrentTime = () => 1; this.getPlayerState = () => st;
  setTimeout(() => o.events.onReady(), 50);
}};
window.onYouTubeIframeAPIReady();
"""

POMOCNIKI = r"""
window.eq = (a, b, co) => { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${co}: jest ${JSON.stringify(a)}, ma być ${JSON.stringify(b)}`); };
window.ok = (v, co) => { if (!v) throw new Error(co); };
window.poz = (exId, n) => ({...newItem(exId), sets:Array.from({length:n}, () => ({reps:10, kg:null}))});
window.arkusz = () => document.querySelector('#sheet');
window.napis = el => (el ? el.textContent : '').replace(/\s+/g, ' ').trim();
window.BENCH = 'Barbell_Bench_Press_-_Medium_Grip';
window.zamienniki = (id, n) => swapCandidates(id, n).map(e => e.id);
window.wlasne = (id, group, wiecej = {}) => { const c = {id, name:'Moje ' + id, group, equipment:'Maszyna', mode:'reps', steps:[], tips:[], primary:[], secondary:[], custom:true, level:'', ...wiecej}; S.custom.push(c); return c; };
window.E = (exId, mode, ...sets) => ({exId, name:exId, mode, sets:sets.map(q => mode === 'time' ? {sec:q, kg:null} : {kg:q[0], reps:q[1]})});
// treningi co tydzień, podane od najstarszego (w aplikacji SESS jest od najnowszego)
window.historia = (...list) => { SESS = list.map((ex, i) => ({id:'s' + i, date:new Date(Date.UTC(2026, 0, 5 + 7 * i, 17)).toISOString(), dur:600, dayName:'T', ex:Array.isArray(ex) ? ex : [ex]})).reverse(); };
const kafle = r => Object.fromEntries([...r.querySelectorAll('.tile')].map(t => [napis(t.querySelector('.l')), napis(t.querySelector('.v'))]));
const wiersze = r => [...r.querySelectorAll('.tbl tbody tr')].map(t => [napis(t.cells[0]), napis(t.cells[1])]);
const tytuly = r => [...r.querySelectorAll('.chart-card h3')].map(napis);
const punkty = r => [...r.querySelectorAll('.chart circle:not(.hl), .chart path[fill="var(--accent)"]')].length;
window.karta = (exId, wiecej = {}) => { sheets.length = 0; openSheet({type:'ex', id:exId, ...wiecej}); const h = arkusz().querySelector('.ex-hist');
  return h && {kafle:kafle(h), wiersze:wiersze(h), tytuly:tytuly(h), punkty:punkty(h), napis:napis(h)}; };
window.postepy = exId => { sheets.length = 0; renderSheet(); ui.tab = 'historia'; ui.hist = 'postepy'; ui.progEx = exId; ui.progRange = 'all'; render(); const v = document.querySelector('#view');
  return {kafle:kafle(v), wiersze:wiersze(v), tytuly:tytuly(v), punkty:v.querySelector('.chart-card') ? punkty(v.querySelector('.chart-card')) : 0}; };
// karta i Postępy: te same rekordy, te same ostatnie treningi (data i serie) i ten sam pierwszy wykres
window.jakPostepy = (exId, rekordy) => {
  const k = karta(exId), p = postepy(exId);
  ok(k, 'brak historii w karcie ' + exId);
  eq(Object.keys(k.kafle), rekordy, 'kafelki rekordów w karcie');
  for (const n of rekordy){ ok(n in p.kafle, 'w Postępach brak kafelka ' + n); eq(k.kafle[n], p.kafle[n], n); }
  eq(k.wiersze, p.wiersze.slice(0, 5), 'ostatnie treningi');
  eq(k.tytuly, p.tytuly.slice(0, k.tytuly.length), 'tytuł wykresu');
  eq(k.punkty, p.punkty, 'punkty wykresu');
  return k;
};
"""

PRZYPADKI = []


def przypadek(nazwa, **opcje):
    """Przypadek: funkcja Pythona fn(page, zapytania) albo tekst JS (wykonywany w stronie)."""
    def reg(fn):
        PRZYPADKI.append((nazwa, fn, opcje))
        return fn
    return reg


def yt(zapytania):
    return [u for u in zapytania if any(h in u.split('/')[2] for h in ('youtube.com', 'youtube-nocookie.com', 'googlevideo.com'))]


def model(zapytania):
    return [u for u in zapytania if any(n in u for n in ('miesnie.glb', 'miesnie3d.js', 'three.module', 'GLTFLoader'))]


def czekaj(page, warunek, co, ms=15000):
    try:
        page.wait_for_function(warunek, timeout=ms)
    except Exception:  # noqa: BLE001
        raise AssertionError('nie doczekano się: ' + co)


def otworz(page, ex, wiecej=''):
    page.evaluate(f"() => openSheet({{type:'ex', id:'{ex}'{wiecej}}})")
    page.wait_for_timeout(900)   # czas na obserwator widoczności i ewentualne (niechciane) zapytania


MODEL_GOTOWY = "() => !!BM3.v && document.querySelector('#sheet .bm3d-msg, #view .bm3d-msg').hidden"


# ---------- E6-02: lekka karta ----------
@przypadek('E6-02-1: otwarcie karty (375 i 390 px): jest miniatura, zero zapytań do YouTube i o model 3D')
def _(page, zap):
    assert page.evaluate('() => has3D'), 'test wymaga WebGL (manekin 3D)'
    for w, h in ((375, 812), (390, 844), (375, 635)):
        page.set_viewport_size({'width': w, 'height': h})
        for ex in ('Barbell_Squat', 'Plank', 'Barbell_Bench_Press_-_Medium_Grip'):
            otworz(page, ex)
            assert page.locator('#sheet [data-yt] .yt-ph').count() == 1, 'brak miniatury ' + ex
            assert not yt(zap), f'{w}x{h} {ex}: zapytania do YouTube po samym otwarciu: {yt(zap)}'
            assert not model(zap), f'{w}x{h} {ex}: zapytania o model po samym otwarciu: {model(zap)}'
            assert page.evaluate('() => !window.YT && !BM3.v'), 'odtwarzacz albo model wystartował'
            page.evaluate('() => { sheets.length = 0; renderSheet(); }')


@przypadek('E6-02-2: stuknięcie w miniaturę włącza film (także przy ograniczonym ruchu); suwak i tempo działają po starcie', reduced_motion='reduce')
def _(page, zap):
    otworz(page, 'Barbell_Squat')
    assert page.evaluate("() => arkusz().querySelector('[data-yt] input[type=range]').disabled"), 'suwak przed startem ma być nieaktywny'
    page.tap('#sheet .yt-shield')
    czekaj(page, "() => window.__yt && __yt.calls.includes('play')", 'start filmu po stuknięciu')
    assert any('youtube.com/iframe_api' in u for u in zap), 'brak zapytania o odtwarzacz'
    assert page.evaluate("() => __yt.players") == 1
    page.evaluate("""() => { const f = arkusz().querySelector('[data-yt]'); ok(f.classList.contains('on'), 'miniatura zostaje');
      eq([...f.querySelectorAll('[disabled]')].length, 0, 'przyciski i suwak aktywne'); }""")
    page.tap('#sheet [data-act="ytRate"][data-r="0.5"]')
    page.tap('#sheet .yt-shield')
    assert page.evaluate("() => __yt.calls.slice(-2)") == ['tempo 0.5', 'pause'], page.evaluate("() => __yt.calls")
    assert page.evaluate("() => __yt.players") == 1, 'drugi odtwarzacz'
    assert not model(zap), 'film nie powinien ładować modelu'


@przypadek('E6-02-3: przycisk „Odtwórz” pod filmem też włącza film; nowo otwarta karta znów czeka na stuknięcie')
def _(page, zap):
    otworz(page, 'Plank')
    page.tap('#sheet .anim-ctl [data-act="ytToggle"]')
    czekaj(page, "() => window.__yt && __yt.calls.includes('play')", 'start filmu z przycisku')
    page.evaluate('() => { sheets.length = 0; renderSheet(); }')
    otworz(page, 'Barbell_Squat')
    assert page.evaluate("() => __yt.players") == 1, 'film wystartował sam po otwarciu drugiej karty'


@przypadek('E6-02-4: stuknięcie w manekina ładuje model 3D')
def _(page, zap):
    otworz(page, 'Barbell_Squat')
    assert not model(zap)
    page.tap('#sheet .bm3d-load', position={'x': 170, 'y': 40})
    czekaj(page, MODEL_GOTOWY, 'model po stuknięciu', 40000)
    assert any('miesnie.glb' in u for u in zap), 'brak zapytania o plik modelu'
    assert page.locator('#sheet .bm3d-load').count() == 0
    assert not yt(zap), 'manekin nie powinien ładować YouTube'


@przypadek('E6-02-5: model ładuje się sam, gdy jego miejsce jest widoczne po przewinięciu')
def _(page, zap):
    otworz(page, 'Barbell_Squat')
    assert not model(zap)
    page.evaluate("() => arkusz().querySelector('.bm3d-host').scrollIntoView({block:'center'})")
    czekaj(page, MODEL_GOTOWY, 'model po przewinięciu', 40000)
    assert any('miesnie.glb' in u for u in zap)


@przypadek('E6-02-6: przy wybranym widoku płaskim nic się nie ładuje; „3D” ładuje; mapa tygodnia ładuje model jak dotąd')
def _(page, zap):
    page.evaluate("() => { bmPref = '2d'; }")
    otworz(page, 'Barbell_Squat')
    page.evaluate("() => arkusz().querySelector('.bm-flat').scrollIntoView({block:'center'})")
    page.wait_for_timeout(700)
    assert not model(zap), 'widok płaski ładuje model'
    page.evaluate("() => arkusz().querySelector('[data-act=\"bmMode\"][data-m=\"3d\"]').click()")
    czekaj(page, MODEL_GOTOWY, 'model po wybraniu 3D', 40000)
    page.evaluate("""() => { sheets.length = 0; renderSheet(); location.hash = 'historia'; ui.tab = 'historia'; ui.hist = 'tydzien';
      SESS = [{id:'s', date:new Date().toISOString(), ex:[{exId:'Barbell_Squat', mode:'reps', sets:[{kg:50, reps:5}]}]}]; render(); }""")
    czekaj(page, "() => !!BM3.v && BM3.host.closest('#view') && document.querySelector('#view .bm3d-msg').hidden", 'mapa tygodnia', 40000)
    assert page.locator('#view .bm3d-load').count() == 0, 'mapa tygodnia nie powinna czekać na stuknięcie'


# ---------- E7-02: historia w karcie ----------
przypadek('E7-02-1: sztanga, 6 treningów: rekord, 1RM, 5 ostatnich (data i serie) i wykres – te same liczby co Postępy')(r"""() => {
  historia(...[[40, 10], [45, 8], [50, 8], [55, 5], [60, 3], [50, 12]].map(s => E(BENCH, 'reps', s, [s[0], s[1] - 1])));
  const k = jakPostepy(BENCH, ['Najcięższa seria', 'Szacowany max (1RM)']);
  eq(k.wiersze.length, 5, 'pięć treningów'); eq(k.wiersze[0][1], '50×12, 50×11', 'najnowszy na górze');
  eq(k.kafle['Najcięższa seria'], '60 kg × 3', 'rekord');
  eq(k.tytuly, ['Najcięższa seria (kg)'], 'jeden mały wykres'); eq(k.punkty, 6, 'wykres z całej historii');
  ok(k.napis.includes('Ostatnie 5 z 6'), 'opis: ' + k.napis);
  karta(BENCH); ok(+arkusz().querySelector('.ex-hist svg').getAttribute('height') < 196, 'wykres ma być mały');
}""")

przypadek('E7-02-2: czas, masa ciała z obciążeniem i same powtórzenia: te same liczby co Postępy')(r"""() => {
  historia([E('Plank', 'time', 30, 40), E('Pullups', 'reps', [0, 8], [5, 5]), E('Pushups', 'reps', [0, 20])],
    [E('Plank', 'time', 60, 20), E('Pullups', 'reps', [10, 4]), E('Pushups', 'reps', [0, 25], [0, 15])],
    [E('Plank', 'time', 45), E('Pullups', 'reps', [0, 11]), E('Pushups', 'reps', [0, 18])]);
  jakPostepy('Plank', ['Najdłuższa seria']);
  jakPostepy('Pullups', ['Najwięcej dodatkowo', 'Najwięcej powt. w serii']);
  jakPostepy('Pushups', ['Najwięcej powt. w serii', 'Rekord łącznie']);
}""")

przypadek('E7-02-3: bez historii nie ma sekcji; po jednym treningu jest rekord i wiersz, bez wykresu; karta z treningu też ma historię')(r"""() => {
  SESS = []; eq(karta(BENCH), null, 'pusta historia'); ok(!napis(arkusz()).includes('Twoja historia'), 'pusty nagłówek');
  historia(E(BENCH, 'reps', [40, 10]));
  const k = karta(BENCH, {noAdd:true}); eq([k.wiersze.length, k.tytuly], [1, []], 'jeden trening'); ok(!arkusz().querySelector('[data-exchart]'), 'wykres');
  eq(karta('Barbell_Squat'), null, 'inne ćwiczenie bez historii');
}""")

przypadek('E7-02-4: wykres w karcie przetrwa odświeżenie widoku pod spodem; dymek po stuknięciu')(r"""() => {
  historia(E(BENCH, 'reps', [40, 10]), E(BENCH, 'reps', [45, 8]));
  karta(BENCH); const h = arkusz().querySelector('[data-exchart]');
  ok(h.querySelector('svg'), 'brak wykresu'); h.innerHTML = ''; render(); drawCharts(); ok(h.querySelector('svg'), 'wykres po render() i zmianie rozmiaru');
  const r = h.getBoundingClientRect(); h.dispatchEvent(new PointerEvent('pointerdown', {clientX:r.right - 20, clientY:r.top + 40, bubbles:true}));
  ok(napis(h.querySelector('.ctip')).includes('45 kg'), 'dymek: ' + napis(h.querySelector('.ctip')));
}""")


# ---------- E3-22: zamienniki ----------
przypadek('E3-22-1: martwy ciąg klasyczny proponuje sumo (i sumo klasyczny)')(r"""() => {
  const z = zamienniki('Barbell_Deadlift'); ok(z.includes('Sumo_Deadlift'), 'klasyczny: ' + z);
  ok(zamienniki('Sumo_Deadlift').includes('Barbell_Deadlift'), 'sumo: ' + zamienniki('Sumo_Deadlift'));
}""")

przypadek('E3-22-2: wyciskania nad głowę nie proponują „Lin bojowych”; są inne wyciskania i unoszenia z tej samej partii')(r"""() => {
  for (const id of ['Standing_Military_Press', 'Seated_Dumbbell_Press', 'Arnold_Dumbbell_Press', 'Machine_Shoulder_Military_Press']){
    const z = zamienniki(id); ok(!z.includes('Battling_Ropes'), id + ': ' + z); ok(z.length === 6, id + ': ' + z);
    eq(z.filter(x => getEx(x).group !== 'Barki'), [], id + ': spoza barków');
  }
  ok(zamienniki('Standing_Military_Press').includes('Side_Lateral_Raise'), 'dopasowanie przez mięsień pomocniczy w tej samej partii');
}""")

przypadek('E3-22-3: bez wspólnego mięśnia głównego kandydat tylko z tej samej partii i przez mięsień pomocniczy; cardio tylko za cardio')(r"""() => {
  wlasne('c_bieg', 'Cardio'); wlasne('c_sila', 'Barki');
  for (const o of allEx()){
    const P0 = new Set(swapKeys(exMuscles(o).p));
    for (const e of swapCandidates(o.id, 200)){
      ok(e.id !== o.id, 'sam siebie: ' + o.id);
      ok((e.group === 'Cardio') === (o.group === 'Cardio'), `cardio/siła: ${o.id} -> ${e.id}`);
      const m = exMuscles(e);
      if (!swapKeys(m.p).some(k => P0.has(k))) ok(e.group === o.group && (swapKeys(m.s).some(k => P0.has(k)) || (e.custom && !m.p.length)), `bez związku: ${o.id} -> ${e.id}`);
    }
  }
}""")

przypadek('E3-22-4: własne ćwiczenie jest zamiennikiem w swojej partii (bez wybranych mięśni też), nie w cudzej')(r"""() => {
  wlasne('c_plecy', 'Plecy'); wlasne('c_barki', 'Barki'); wlasne('c_biceps', 'Biceps'); wlasne('c_cale', 'Całe ciało'); wlasne('c_bieg', 'Cardio');
  for (const id of ['Bent_Over_Barbell_Row', 'Pullups', 'Seated_Cable_Rows']) ok(zamienniki(id).includes('c_plecy'), id + ': ' + zamienniki(id));
  ok(zamienniki('Standing_Military_Press').includes('c_barki'), 'OHP: ' + zamienniki('Standing_Military_Press'));
  ok(zamienniki('Barbell_Curl').includes('c_biceps'), 'uginanie');
  for (const id of ['c_plecy', 'c_biceps', 'c_cale', 'c_bieg']) ok(!zamienniki('Standing_Military_Press').includes(id), 'cudza partia: ' + id);
  ok(zamienniki('One-Arm_Kettlebell_Swings').includes('c_cale'), 'całe ciało');
  ok(zamienniki('Running_Treadmill').includes('c_bieg'), 'cardio');
  ok(zamienniki('c_plecy').length > 0 && !zamienniki('c_plecy').includes('c_plecy'), 'zamiennik własnego');
  openSheet({type:'swap', ctx:'w', key:'x', exId:'Barbell_Curl'});
  const w = arkusz().querySelector('.exlist .exrow[data-id="c_biceps"]'); ok(w && napis(w).includes('własne'), 'wiersz w arkuszu');
  eq(arkusz().querySelectorAll('.exrow[data-id="c_biceps"]').length, 1, 'bez powtórzenia na liście „Wszystkie”');
}""")


przypadek('E3-22-5: premia za poziom tylko w tej samej partii: przysiad ze sztangą proponuje ćwiczenia nóg (także goblet i maszyny), nie martwy ciąg sumo z pleców')(r"""() => {
  const z = zamienniki('Barbell_Squat');
  ok(!z.includes('Sumo_Deadlift'), 'sumo wśród zamienników przysiadu: ' + z);
  eq(z.filter(x => getEx(x).group !== 'Czworogłowe uda'), [], 'spoza partii');
  ok(z.includes('Front_Barbell_Squat'), 'przysiad przedni: ' + z);
  ok(z.filter(x => ['Goblet_Squat', 'Leg_Press', 'Hack_Squat', 'Smith_Machine_Squat'].includes(x)).length >= 2, 'goblet i maszyny: ' + z);
}""")

przypadek('E3-22-6: podciąganie ma ściąganie drążka wyciągu górnego w pierwszej trójce; ściąganie ma drugie ściąganie i podciąganie')(r"""() => {
  for (const id of ['Pullups', 'Chin-Up']) ok(zamienniki(id).slice(0, 3).includes('Wide-Grip_Lat_Pulldown'), id + ': ' + zamienniki(id));
  const w = zamienniki('Wide-Grip_Lat_Pulldown').slice(0, 3); ok(w.includes('Pullups') && w.includes('V-Bar_Pulldown'), 'ściąganie: ' + w);
}""")


# ---------- E7-04: mięśnie własnych ćwiczeń ----------
POMOC_CF = r"""
window.nowe = (nazwa, group, main = [], aux = []) => { ui.exGroup = ''; sheets.length = 0; ACT.customNew(); const f = topSheet().f; f.name = nazwa; f.group = group; renderSheet();
  for (const [r, l] of [['primary', main], ['secondary', aux]]) for (const m of l) arkusz().querySelector(`[data-act="cfMus"][data-r="${r}"][data-m="${m}"]`).click();
  arkusz().querySelector('[data-act="customSave"]').click(); return S.custom[S.custom.length - 1]; };
window.seriami = (id, n) => { SESS = [{id:'s', date:new Date().toISOString(), dur:600, ex:[{exId:id, mode:'reps', sets:Array.from({length:n}, () => ({kg:20, reps:10}))}]}];
  return Object.fromEntries(weekStats().filter(q => q.sets).map(q => [q.name, q.sets])); };
"""
KLATKA_TRICEPS = {'Klatka – góra': 4, 'Klatka – środek i dół': 4, 'Triceps': 2}


def przypadek_cf(nazwa):
    def reg(js):
        przypadek(nazwa)(lambda page, zap, js=js: (page.evaluate('() => {' + POMOC_CF + '}'), page.evaluate(js, KLATKA_TRICEPS)))
        return js
    return reg


przypadek_cf('E7-04-1: klatka główna, triceps pomocniczy: 4 serie dają klatce 4 i tricepsowi 2 (mapa tygodnia i plan); karta pokazuje wybór')(r"""cel => {
  const c = nowe('Hammer', 'Klatka piersiowa', ['klatka piersiowa'], ['triceps']);
  eq([c.primary, c.secondary, c.custom], [['klatka piersiowa'], ['triceps'], true], 'zapis');
  eq(seriami(c.id, 4), cel, 'mapa tygodnia');
  eq(Object.fromEntries(planGroupSets([poz(c.id, 4)]).filter(q => q.sets).map(q => [q.name, q.sets])), cel, 'plan');
  const r = nowe('Wiosło', 'Plecy', ['najszerszy grzbietu'], ['środek pleców']);
  eq(exMuscles(r), {p:['lats', 'teres'], s:['trapsM', 'infra']}, 'bez powtórzonego mięśnia');
  sheets.length = 0; openSheet({type:'ex', id:c.id});
  const t = napis(arkusz().querySelector('dl.muscles')); ok(t.includes('Główne mięśnie') && t.includes('klatka (cała)') && t.includes('Pomocnicze') && t.includes('triceps'), t);
}""")

przypadek_cf('E7-04-2: bez wyboru jak dotąd (puste listy, mięśnie z partii, bez pomocniczych); mięsień nie może być naraz główny i pomocniczy; edycja pamięta wybór')(r"""cel => {
  const c = nowe('Bez wyboru', 'Klatka piersiowa');
  eq([c.primary, c.secondary], [[], []], 'puste');
  eq(seriami(c.id, 4), {'Klatka – góra':4, 'Klatka – środek i dół':4}, 'z partii');
  const d = nowe('Zmiana roli', 'Barki', ['triceps', 'barki'], ['triceps', 'klatka piersiowa']);
  eq([d.primary, d.secondary], [['barki'], ['klatka piersiowa', 'triceps']], 'rola');
  sheets.length = 0; openSheet({type:'ex', id:d.id}); arkusz().querySelector('[data-act="customEdit"]').click();
  const wcisniete = () => [...arkusz().querySelectorAll('[data-act="cfMus"][aria-pressed="true"]')].map(b => b.dataset.r + ':' + b.dataset.m);
  eq(wcisniete(), ['primary:barki', 'secondary:klatka piersiowa', 'secondary:triceps'], 'formularz edycji');
  ok(arkusz().querySelector('details.cf-mus').open, 'wybór widoczny przy edycji');
  arkusz().querySelector('[data-act="cfMus"][data-r="secondary"][data-m="triceps"]').click();
  arkusz().querySelector('[data-act="customSave"]').click();
  eq(S.custom.find(x => x.id === d.id).secondary, ['klatka piersiowa'], 'po edycji');
  sheets.length = 0; ACT.customNew(); ok(!arkusz().querySelector('details.cf-mus').open, 'nowe ćwiczenie: wybór zwinięty');
  eq(CF_MUSCLES.slice().sort(), Object.keys(MUSCLE_COARSE).sort(), 'lista = nazwy znane manekinowi');
}""")

przypadek_cf('E7-04-3: eksport i import kopii, odczyt stanu i udostępniony plan zachowują mięśnie; stara kopia bez pól działa')(r"""async cel => {
  const c = nowe('Hammer', 'Klatka piersiowa', ['klatka piersiowa'], ['triceps']);
  S.plans = [{id:'P', name:'P', items:[poz(c.id, 4)]}];
  const pary = x => [x.primary, x.secondary], chce = [['klatka piersiowa'], ['triceps']];
  openSheet({type:'settings'}); await ACT.exportPrep(); const kopia = JSON.parse(topSheet().exp);
  eq(pary(kopia.state.custom[0]), chce, 'eksport');
  eq(pary(importSanitize(kopia.state, kopia.sessions).state.custom[0]), chce, 'czyszczenie kopii');
  eq(pary(normalize(JSON.parse(JSON.stringify(kopia.state))).custom[0]), chce, 'normalize');
  S = blankState(); sheets.length = 0; openSheet({type:'settings'});
  const pole = document.querySelector('#imp'); ok(pole, 'pole importu'); pole.value = JSON.stringify(kopia); ACT.importAsk(); ACT.confirmOk(); await new Promise(r => setTimeout(r, 50));
  eq(pary(S.custom[0]), chce, 'po przywróceniu'); eq(seriami(c.id, 4), cel, 'liczenie po przywróceniu');
  eq(pary(JSON.parse(localStorage.getItem('dz.state')).custom[0]), chce, 'zapis w pamięci przeglądarki');
  FOLDER = {id:'f', name:'Test'};
  const plan = shareSanitize(JSON.parse(JSON.stringify(sharePayload(S.plans[0])))); FOLDER = null;
  eq(pary(plan.custom[0]), chce, 'udostępniony plan');
  const stara = {id:'c_stare', name:'Stare', group:'Biceps', equipment:'Hantle', mode:'reps', custom:true};
  const st = normalize(importSanitize({custom:[stara], plans:[]}, []).state); eq(pary(st.custom[0]), [[], []], 'stara kopia');
  S = st; eq(seriami('c_stare', 3), {'Biceps':3}, 'stare ćwiczenie liczy się z partii');
}""")


przypadek_cf('E7-04-4: primary z nazwami, których manekin nie zna (np. z obcej kopii): liczniki biorą mięśnie z partii, pomocnicze zostają')(r"""cel => {
  const c = wlasne('c_obce', 'Klatka piersiowa', {primary:['chest', 'constructor'], secondary:['triceps', 'toString']});
  eq(exMuscles(c), {p:['chest'], s:['triceps']}, 'mięśnie');
  eq(seriami(c.id, 4), cel, 'mapa tygodnia');
  sheets.length = 0; openSheet({type:'ex', id:c.id}); ok(napis(arkusz().querySelector('dl.muscles')).includes('klatka (cała)'), 'karta');
}""")

@przypadek('E4z-1: pod modelem 3D (karta i mapa tygodnia) jest napis „BodyParts3D (CC BY-SA)”; nic nie wychodzi w bok (375 i 390 px)')
def _(page, zap):
    def sprawdz(gdzie, w):
        czekaj(page, MODEL_GOTOWY, 'model ' + gdzie, 40000)
        r = page.evaluate("""(gdzie) => { const k = document.querySelector(gdzie + ' .bm3d-credit'), h = document.querySelector(gdzie + ' .bm3d-hint'), b = k.getBoundingClientRect(), hb = h.getBoundingClientRect();
          return {t:k.textContent, w:getComputedStyle(k).visibility, prawo:b.right, lewo:b.left, gora:b.top, hdol:hb.bottom, szer:innerWidth, przew:document.documentElement.scrollWidth, sheet:(document.querySelector('#sheet') || {}).scrollWidth, sheetW:(document.querySelector('#sheet') || {}).clientWidth}; }""", gdzie)
        assert r['t'] == 'BodyParts3D (CC BY-SA)' and r['w'] == 'visible', f'{gdzie} {w}: napis {r}'
        assert 0 <= r['lewo'] and r['prawo'] <= r['szer'] and r['gora'] >= r['hdol'] - 1, f'{gdzie} {w}: napis poza ekranem albo nad podpowiedzią {r}'
        assert r['przew'] <= r['szer'], f'{gdzie} {w}: przewijanie w bok {r}'
        if gdzie == '#sheet':
            assert r['sheet'] <= r['sheetW'], f'{gdzie} {w}: przewijanie w bok w arkuszu {r}'
    for w, h in ((375, 812), (390, 844)):
        page.set_viewport_size({'width': w, 'height': h})
        page.evaluate('() => { bm3dStop(); sheets.length = 0; renderSheet(); }')
        otworz(page, 'Barbell_Squat')
        assert page.evaluate("() => getComputedStyle(arkusz().querySelector('.bm3d-credit')).visibility") == 'hidden', 'przed wczytaniem modelu napisu nie ma'
        page.tap('#sheet .bm3d-load', position={'x': 170, 'y': 40})
        sprawdz('#sheet', w)
    page.evaluate("""() => { bm3dStop(); sheets.length = 0; renderSheet(); location.hash = 'historia'; ui.tab = 'historia'; ui.hist = 'tydzien';
      SESS = [{id:'s', date:new Date().toISOString(), ex:[{exId:'Barbell_Squat', mode:'reps', sets:[{kg:50, reps:5}]}]}]; render(); }""")
    sprawdz('#view', 390)


def main():
    plik = REPO / 'zrodla' / 'dist' / 'index.html'
    if not plik.exists():
        print('Brak zrodla/dist/index.html – najpierw: python3 -I zrodla/build.py')
        return 1
    html = plik.read_text(encoding='utf-8')
    assert html.count('/*__M3D__*/null') == 1, 'brak miejsca na manekina 3D w wersji testowej'
    body = SZKIELET + html.replace('/*__M3D__*/null', M3D) + '</body></html>'
    opcje = {'args': ['--no-sandbox', '--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']}
    chrome = os.environ.get('DZIENNIK_CHROME') or ('/usr/bin/google-chrome' if not os.environ.get('CI') and Path('/usr/bin/google-chrome').exists() else None)
    if chrome:
        opcje['executable_path'] = chrome
    tylko = sys.argv[1] if len(sys.argv) > 1 else ''
    wybrane = [p for p in PRZYPADKI if p[0].startswith(tylko)]
    bledy = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**opcje)
        for nazwa, fn, extra in wybrane:
            ctx = browser.new_context(locale='pl-PL', viewport={'width': 375, 'height': 812}, has_touch=True, is_mobile=True, **extra)
            page = ctx.new_page()
            page.set_default_timeout(10000)
            strona, zap = [], []
            page.on('pageerror', lambda e: strona.append(str(e)))

            def trasa(route):
                url = route.request.url
                if url == BASE:
                    return route.fulfill(status=200, content_type='text/html; charset=utf-8', body=body)
                if url.startswith(('http://', 'https://')):
                    zap.append(url)
                if url.startswith(BASE):
                    f = (REPO / 'web' / url[len(BASE):].split('?')[0]).resolve()
                    if REPO / 'web' in f.parents and f.is_file() and f.suffix in TYPY:
                        return route.fulfill(status=200, content_type=TYPY[f.suffix], body=f.read_bytes())
                    return route.fulfill(status=404, body='')
                if url == 'https://www.youtube.com/iframe_api':
                    return route.fulfill(status=200, content_type='text/javascript', body=ATRAPA_YT)
                return route.abort()

            ctx.route('**/*', trasa)
            t = time.time()
            try:
                page.goto(BASE, wait_until='load')
                page.evaluate('() => {' + POMOCNIKI + '}')
                if callable(fn):
                    fn(page, zap)
                else:
                    page.evaluate(fn)
                assert not strona, f'błąd strony: {strona}'
                print(f'  ok    {nazwa} ({time.time() - t:.1f} s)')
            except Exception as e:  # noqa: BLE001 – każdy błąd przypadku liczymy i idziemy dalej
                bledy += 1
                print('  BŁĄD  ' + nazwa + '\n        ' + (str(e).splitlines() or [repr(e)])[0][:600])
            finally:
                ctx.close()
        browser.close()
    print(f'Przypadki: {len(wybrane)}, błędne: {bledy}')
    return 1 if bledy else 0


if __name__ == '__main__':
    sys.exit(main())
