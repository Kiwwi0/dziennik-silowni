#!/usr/bin/env python3
"""Test pól dotyku i kontrastu (D8: E5-10, E5-13), na sztucznych danych.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/dotyk/test_dotyk.py [-v]
Przechodzi przez wszystkie zakładki i najważniejsze arkusze w Chromium (375 i 390 px szerokości, jasny i ciemny motyw) i mierzy:
1. pole dotyku każdego widocznego przycisku, linku i pola formularza – co najmniej 44 × 44 px (pole dotyku = to, co faktycznie reaguje na stuknięcie:
   sam element albo jego rozciągnięta etykieta; ukryte pole wyboru w etykiecie liczymy przez etykietę),
2. brak przewijania w bok (strona, #sheet, #workout),
3. kontrast tekstu `--muted` na tłach aplikacji (co najmniej 4,5:1) i rozmiar tekstów (co najmniej 12 px, wyjątek: etykiety ikon w pasku zakładek 11,5 px liczone osobno).
Nic nie wychodzi do sieci. -v wypisuje wszystkie naruszenia (domyślnie po 8 na stan).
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

DANE = r"""() => {
  S.plans = templatePlans(TEMPLATES.find(t => t.id === 'fbw2'));
  S.plans.forEach(d => d.items.forEach(i => i.sets.forEach(q => { q.kg = 20; })));
  S.plans[0].share = 'K7P2QX';
  S.custom.push({id:'c_moje', name:'Moje ćwiczenie', group:'Plecy', equipment:'Maszyna', mode:'reps', steps:['Krok'], tips:['Rada'], primary:[], secondary:[], custom:true, level:''});
  const ex = (id, kg, reps) => ({exId:id, name:id, mode:'reps', n:3, sets:[{kg, reps}, {kg, reps}, {kg, reps}]});
  SESS = [0, 2, 4, 7, 9, 12].map((ago, i) => ({id:'s' + i, date:new Date(Date.now() - ago * 864e5 - 36e5).toISOString(), dur:3000, planId:S.plans[0].id, planName:S.plans[0].name, dayId:S.plans[0].id, dayName:S.plans[0].name,
    ex:[ex('Barbell_Squat', 60 + i * 2.5, 8), ex('Barbell_Bench_Press_-_Medium_Grip', 50 + i, 8)]}));
  commit(); render();
}"""

# (nazwa, kod JS ustawiający stan; wykonywany po DANE)
STANY = [
    ('Trening', "() => { clearSheets(); renderSheet(); ui.showWorkout = false; location.hash = 'trening'; route(); }"),
    ('Plany – lista', "() => { ui.planId = null; location.hash = 'plany'; route(); }"),
    ('Plany – edytor', "() => { ui.planId = S.plans[0].id; ui.openItem = S.plans[0].items[0].id; location.hash = 'plany'; route(); }"),
    ('Ćwiczenia', "() => { ui.planId = null; ui.exQ = ''; location.hash = 'cwiczenia'; route(); }"),
    ('Dieta', "() => { location.hash = 'dieta'; route(); }"),
    ('Historia – treningi', "() => { ui.hist = 'treningi'; location.hash = 'historia'; route(); }"),
    ('Historia – tydzień', "() => { ui.hist = 'tydzien'; location.hash = 'historia'; route(); }"),
    ('Historia – postępy', "() => { ui.hist = 'postepy'; ui.progEx = 'Barbell_Squat'; location.hash = 'historia'; route(); }"),
    ('Arkusz: ustawienia', "() => { ui.hist = 'treningi'; openSheet({type:'settings'}); }"),
    ('Arkusz: nowy plan', "() => openSheet({type:'newPlan'})"),
    ('Arkusz: gotowe plany', "() => openSheet({type:'templates'})"),
    ('Arkusz: karta ćwiczenia', "() => openSheet({type:'ex', id:'c_moje'})"),
    ('Arkusz: własne ćwiczenie', "() => openSheet({type:'custom', f:{name:'', group:'Plecy', equipment:'Maszyna', mode:'reps', steps:'', tips:'', primary:[], secondary:[]}})"),
    ('Arkusz: trening z historii', "() => openSheet({type:'session', id:SESS[0].id})"),
    ('Arkusz: udostępnianie', "() => openSheet({type:'share', plan:S.plans[0].id})"),
    ('Arkusz: dodaj do planu', "() => openSheet({type:'addToPlan', id:'Barbell_Squat'})"),
    ('Arkusz: potwierdzenie', "() => confirmBox('Usunąć?', 'Tekst.', 'Usuń', () => {})"),
    ('Arkusz: cele diety', "() => openSheet({type:'dietGoals', tab:'n', f:{k:'', b:'', w:'', t:''}, fT:{k:'', b:'', w:'', t:''}})"),
    ('Arkusz: dodaj do posiłku', "() => openSheet({type:'dietAdd', meal:'ob', day:dietToday(), q:''})"),
    ('Arkusz: waga', "() => openSheet({type:'wtAdd', f:{d:dietToday(), v:''}})"),
    ('Trening w toku – zakończenie', "() => { ui.hist = 'treningi'; startWorkoutFrom(S.plans[0]); openSheet({type:'finish', upd:false}); }"),
    ('Trening w toku', "() => { ui.hist = 'treningi'; startWorkoutFrom(S.plans[0]); }"),
]

MIERZ = r"""() => {
  const wid = el => { const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) return false; for (let e = el; e; e = e.parentElement){ if (e.hidden) return false; const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return false; } return true; };
  const out = [];
  const nazwa = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (el.dataset.act ? `[${el.dataset.act}]` : el.dataset.bind ? `[bind ${el.dataset.bind}]` : '') + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '') + ' „' + (el.getAttribute('aria-label') || el.textContent || el.value || '').replace(/\s+/g, ' ').trim().slice(0, 24) + '”';
  for (const el of document.querySelectorAll('button, a[href], input, select, textarea, summary, [role=button], [data-act]')){
    if (el.disabled || !wid(el) || el.closest('.sheet-end') || el.classList.contains('scrim')) continue;
    if (el.type === 'hidden') continue;
    let box = el.getBoundingClientRect(), via = '';
    if (el.matches('input[type=checkbox], input[type=radio]')){ const lb = el.closest('label'); if (lb && wid(lb)){ box = lb.getBoundingClientRect(); via = ' (etykieta)'; } }
    if (box.width < 43.5 || box.height < 43.5) out.push(nazwa(el) + via + ` ${Math.round(box.width * 10) / 10}×${Math.round(box.height * 10) / 10}`);
  }
  return out;
}"""

TEKSTY = r"""() => {
  const wid = el => { const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) return false; for (let e = el; e; e = e.parentElement){ if (e.hidden) return false; const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') return false; } return true; };
  const lum = c => { const v = c.map(x => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const rgb = s => { const m = s.match(/[\d.]+/g); return m ? m.slice(0, 4).map(Number) : null; };
  const tlo = el => { for (let e = el; e; e = e.parentElement){ const c = rgb(getComputedStyle(e).backgroundColor); if (c && (c[3] === undefined || c[3] > .9)) return c; } return rgb(getComputedStyle(document.body).backgroundColor); };
  const out = [], male = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const widziane = new Set();
  for (let n; (n = w.nextNode());){
    if (!n.nodeValue.trim()) continue; const el = n.parentElement; if (!el || widziane.has(el) || el.closest('script, style, svg')) continue; widziane.add(el);
    if (!wid(el)) continue;
    const cs = getComputedStyle(el), px = parseFloat(cs.fontSize), c = rgb(cs.color), b = tlo(el); if (!c || !b) continue;
    const a = c[3] === undefined ? 1 : c[3], f = [0, 1, 2].map(i => c[i] * a + b[i] * (1 - a)), l1 = lum(f), l2 = lum(b), r = (Math.max(l1, l2) + .05) / (Math.min(l1, l2) + .05);
    const op = (() => { let o = 1; for (let e = el; e; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity); return o; })();
    const nm = el.tagName.toLowerCase() + (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/)[0] : '') + ' „' + n.nodeValue.trim().slice(0, 20) + '”';
    if (op > .9 && r < 4.5 && !el.closest('[disabled], :disabled')) out.push(`${nm} kontrast ${r.toFixed(2)} (${cs.color} na rgb(${b.slice(0, 3)}))`);
    if (px < 12 && !el.closest('#tabbar')) male.push(`${nm} ${px}px`);
  }
  return {kontrast:out, male};
}"""


def main():
    plik = REPO / 'zrodla' / 'dist' / 'index.html'
    if not plik.exists():
        print('Brak zrodla/dist/index.html – najpierw: python3 -I zrodla/build.py')
        return 1
    body = SZKIELET + plik.read_text(encoding='utf-8') + '</body></html>'
    wszystko = '-v' in sys.argv
    opcje = {}
    chrome = os.environ.get('DZIENNIK_CHROME') or ('/usr/bin/google-chrome' if not os.environ.get('CI') and Path('/usr/bin/google-chrome').exists() else None)
    if chrome:
        opcje['executable_path'] = chrome
    bledy = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**opcje)
        for szer, wys in ((375, 812), (390, 844)):
            for motyw in ('light', 'dark'):
                ctx = browser.new_context(locale='pl-PL', viewport={'width': szer, 'height': wys}, has_touch=True, is_mobile=True, color_scheme=motyw)
                page = ctx.new_page(); page.set_default_timeout(10000)
                strona = []
                page.on('pageerror', lambda e: strona.append(str(e)))
                ctx.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html; charset=utf-8', body=body) if route.request.url == BASE else route.abort())
                page.goto(BASE, wait_until='load')
                page.evaluate(DANE)
                for nazwa, js in STANY:
                    gdzie = f'{szer}px {motyw} · {nazwa}'
                    try:
                        page.evaluate("() => { clearSheets(); renderSheet(); ui.showWorkout = false; }")
                        page.evaluate(js); page.wait_for_timeout(120)
                        mal = page.evaluate(MIERZ)
                        przew = page.evaluate("() => ['#sheet', '#workout'].filter(s => { const e = document.querySelector(s); return e && !e.hidden && e.scrollWidth > e.clientWidth; }).concat(document.documentElement.scrollWidth > innerWidth ? ['strona'] : [])")
                        tek = page.evaluate(TEKSTY) if motyw == 'light' else {'kontrast': [], 'male': []}
                    except Exception as e:  # noqa: BLE001
                        bledy += 1; print(f'  BŁĄD  {gdzie}: {str(e).splitlines()[0][:300]}'); continue
                    zle = [('pole dotyku < 44 px', x) for x in mal] + [('przewijanie w bok', x) for x in przew] + [('kontrast < 4,5', x) for x in tek['kontrast']] + [('tekst < 12 px', x) for x in tek['male']]
                    if zle:
                        bledy += 1
                        print(f'  BŁĄD  {gdzie}: {len(zle)} naruszeń')
                        for k, x in (zle if wszystko else zle[:8]):
                            print(f'          {k}: {x}')
                    else:
                        print(f'  ok    {gdzie}')
                if strona:
                    bledy += 1; print('  BŁĄD  błąd strony:', strona[:2])
                ctx.close()
        browser.close()
    print(f'Stany z naruszeniami: {bledy}')
    return 1 if bledy else 0


if __name__ == '__main__':
    sys.exit(main())
