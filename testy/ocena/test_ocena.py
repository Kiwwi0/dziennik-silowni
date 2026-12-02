#!/usr/bin/env python3
"""Testy logiki liczenia serii na partie i oceny planu (B8, B7), na sztucznych danych.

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
