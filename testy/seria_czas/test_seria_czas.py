#!/usr/bin/env python3
"""Test serii na czas, która liczy dalej po celu (F3, E3-17), na sztucznym zegarze Playwrighta (page.clock) – bez czekania w prawdziwym czasie.

Uruchomienie z katalogu repozytorium (po `python3 -I zrodla/build.py`):   python3 testy/seria_czas/test_seria_czas.py [--zrzuty KATALOG]
Ładuje zbudowaną wersję testową (zrodla/dist/index.html) w Chromium. Zegar strony (Date.now, setInterval) stoi, dopóki test go nie przesunie
(`run_for`), więc czasy są dokładne co do sekundy. Sprawdza: sygnał i zmianę paska po celu, zegar liczący dalej w górę, zapis faktycznego czasu
po stuknięciu „Zakończ serię”, samoczynny koniec po 60 s od celu (zapis = cel, przerwa od końca celu), „Usuń serię” w trakcie, limit 3600 s, brak
drugiego sygnału po odświeżeniu, rekord czasu w podsumowaniu oraz wygląd paska (375 i 390 px, jasny i ciemny motyw).
"""
import os
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
BASE = 'https://dziennik.test/'
SZKIELET = ('<!doctype html><html lang="pl"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<style>[hidden]{display:none!important}</style></head><body>')
START = datetime(2026, 12, 7, 10, 0, 0)   # zegar strony; wcześniejszy trening z historii ma datę sprzed tygodnia

# Zliczanie sygnałów: alarm() woła navigator.vibrate (dźwięk bywa wyłączony), więc liczymy wibracje.
PRZED_STRONA = "window.__vib = 0; navigator.vibrate = () => { window.__vib++; return true; };"

# plan z jednym ćwiczeniem na czas: `sets` serii po `cel` sekund; w historii trening, w którym rekord to `rek` s
USTAW = r"""([cel, sets, rek]) => {
  const id = EX[0].id;
  S.settings.sound = true;
  SESS = rek ? [{id:'h1', date:'2026-11-30T10:00:00.000Z', dur:600, planId:'PT', planName:'Plan', dayId:'PT', dayName:'Plan', ex:[{exId:id, name:'x', mode:'time', sets:[{sec:rek}]}]}] : [];
  S.plans = [{id:'PT', name:'Plan', items:[{id:'it0', exId:id, mode:'time', rest:60, restAfter:90, note:'', sets:Array.from({length:sets}, () => ({sec:cel, kg:null}))}]}];
  render(); startWorkoutFrom(S.plans[0]);
}"""

PRZYPADKI = []


def przypadek(nazwa, **opcje):
    def reg(f):
        PRZYPADKI.append((nazwa, f, opcje))
        return f
    return reg


def klik_start(page, j=0):
    page.locator(f'#workout .chk[data-act="startWork"][data-j="{j}"]').click()


def stan(page):
    return page.evaluate("""() => ({cls:document.getElementById('tbar').className, lbl:document.getElementById('tb-lbl').textContent,
      time:document.getElementById('tb-time').textContent, stop:!!document.querySelector('#tbar [data-act="stopWork"]'),
      kind:ACTIVE.timer && ACTIVE.timer.kind, vib:window.__vib, s:ACTIVE.ex[0].sets.map(s => [s.done, s.sec])})""")


def czeka(cond, co):
    assert cond, co


@przypadek('1: przed celem odlicza w dół; po celu sygnał raz, zielony pasek, zegar liczy dalej w górę, seria nie kończy się sama', start=(45, 2, 45))
def t1(page, ctx):
    klik_start(page)
    page.clock.run_for(10000)
    s = stan(page)
    czeka(' work' in s['cls'] and s['lbl'] == 'Seria w toku' and s['time'] == '0:35' and s['vib'] == 0, f'przed celem: {s}')
    page.clock.run_for(35000)   # 45. sekunda
    s = stan(page)
    czeka('goal' in s['cls'] and s['lbl'] == 'Cel osiągnięty!' and s['time'] == '0:45' and s['vib'] == 1, f'w chwili celu: {s}')
    czeka(s['stop'] and s['kind'] == 'work' and s['s'][0][0] is False, f'seria ma trwać, przycisk „Zakończ serię”: {s}')
    page.clock.run_for(7000)   # 52. sekunda
    s = stan(page)
    czeka('goal' in s['cls'] and s['time'] == '0:52' and s['vib'] == 1, f'po celu zegar liczy w górę, bez drugiego sygnału: {s}')
    czeka(page.locator('#workout .chk.run').count() == 1, 'przycisk serii nadal pokazuje trwającą serię')


@przypadek('2: stuknięcie po 52 s zapisuje 52 s, przerwa liczy się od stuknięcia; rekord czasu w podsumowaniu rośnie', start=(45, 2, 45))
def t2(page, ctx):
    klik_start(page)
    page.clock.run_for(52000)
    page.locator('#tbar [data-act="stopWork"]').click()
    s = stan(page)
    czeka(s['s'][0] == [True, 52], f'zapisane ma być 52 s: {s}')
    T = page.evaluate("() => ({k:ACTIVE.timer.kind, late:!!ACTIVE.timer.late, rem:(ACTIVE.timer.endsAt - Date.now()) / 1000})")
    czeka(T['k'] == 'rest' and not T['late'] and 59.9 <= T['rem'] <= 60.1, f'przerwa 60 s od stuknięcia, bez „minęło”: {T}')
    # drugą serię robimy do końca okna i kończymy trening
    klik_start(page, 1); page.clock.run_for(20000); page.locator('#tbar [data-act="stopWork"]').click()
    page.evaluate("() => { openSheet({type:'finish', upd:false}); ACT.finishSave(); }")
    txt = page.locator('#sheet').inner_text()
    czeka('Rekord czasu: 52 s (było 45 s)' in txt, 'w podsumowaniu ma być nowy rekord czasu 52 s (było 45 s): ' + txt[:400])
    czeka(page.evaluate('() => SESS[0].ex[0].sets.map(s => s.sec)') == [52, 20], 'w historii: 52 s i 20 s')


@przypadek('3: bez stuknięcia po 60 s od celu seria kończy się sama z czasem docelowym, przerwa liczy się od 45. sekundy', start=(45, 2, 45))
def t3(page, ctx):
    page.evaluate('() => { ACTIVE.ex[0].rest = 120; }')   # dłuższa przerwa, żeby po 61 s od celu jeszcze trwała
    klik_start(page)
    t0 = page.evaluate('() => ACTIVE.timer.endsAt - ACTIVE.timer.total * 1000')
    page.clock.run_for(45000 + 59000)
    s = stan(page)
    czeka(s['kind'] == 'work' and s['s'][0][0] is False and 'goal' in s['cls'], f'przed końcem okna seria trwa: {s}')
    page.clock.run_for(2000)   # 106 s od startu = 61 s po celu
    s = stan(page)
    czeka(s['s'][0] == [True, 45] and s['kind'] == 'rest', f'samoczynny koniec z czasem docelowym 45 s: {s}')
    T = page.evaluate("() => ({od:ACTIVE.timer.endsAt - ACTIVE.timer.total * 1000, late:!!ACTIVE.timer.late, last:ACTIVE.lastSetAt})")
    czeka(T['od'] == t0 + 45000 and T['late'] and T['last'] == t0 + 45000, f'przerwa i koniec serii od 45. sekundy: {T} (start {t0})')
    czeka(s['vib'] == 1, f'jeden sygnał (przy celu): {s}')
    czeka(page.locator('#tb-lbl').inner_text().startswith('Przerwa · minęło 1:0'), 'napis: ' + page.locator('#tb-lbl').inner_text())


@przypadek('4: „Usuń serię” w trakcie (przed celem i po celu) zatrzymuje pasek i nic się nie odhacza', start=(45, 3, None))
def t4(page, ctx):
    for przed in (True, False):
        page.evaluate(USTAW, [45, 3, None])
        klik_start(page, 2)
        page.clock.run_for(20000 if przed else 50000)
        page.locator('#workout [data-act="wDelSet"][data-i="0"]').click()
        s = stan(page)
        czeka(page.evaluate('() => ACTIVE.timer') is None and 'idle' in s['cls'] and not s['stop'], f'pasek ma stanąć (przed celem: {przed}): {s}')
        page.clock.run_for(120000)
        s = stan(page)
        czeka(page.evaluate('() => ACTIVE.ex[0].sets.length') == 2 and all(not d for d, _ in s['s']), f'żadna seria nie ma się odhaczyć (przed celem: {przed}): {s}')


@przypadek('5: seria na czas z celem 3600 s: zapis najwyżej 3600 s', start=(3600, 1, None))
def t5(page, ctx):
    klik_start(page)
    page.clock.run_for(3630000)   # 30 s po celu, w oknie 60 s
    s = stan(page)
    czeka('goal' in s['cls'] and s['time'] == '1:00:00', f'zegar po celu: {s}')
    page.locator('#tbar [data-act="stopWork"]').click()
    czeka(stan(page)['s'][0] == [True, 3600], f'zapis ma być przycięty do 3600 s: {stan(page)}')


@przypadek('6: po odświeżeniu strony w trakcie „po celu” sygnał się nie powtarza, a seria kończy się po oknie', start=(45, 2, None))
def t6(page, ctx):
    klik_start(page)
    page.clock.run_for(50000)
    czeka(stan(page)['vib'] == 1, 'sygnał przy celu')
    czeka(page.evaluate('() => JSON.parse(localStorage.getItem("dz.active")).timer.hit') is True, 'znacznik celu zapisany w treningu')
    page.reload(wait_until='load')
    page.clock.run_for(5000)
    czeka(page.evaluate('() => window.__vib') == 0, 'po odświeżeniu nie ma drugiego sygnału')
    page.clock.run_for(20000)   # 75 s od startu = 30 s po celu: nadal trwa
    czeka(page.evaluate('() => ACTIVE.timer && ACTIVE.timer.kind') == 'work', 'okno po celu jeszcze trwa')
    page.clock.run_for(40000)
    czeka(page.evaluate('() => ACTIVE.ex[0].sets[0].done && ACTIVE.ex[0].sets[0].sec') == 45, 'po oknie: zapis czasu docelowego')


@przypadek('7: telefon zablokowany od 20 s po celu do 5 minut później: seria kończy się czasem docelowym, przerwa „nadrobiona”, jeden sygnał', start=(45, 2, None))
def t7(page, ctx):
    klik_start(page)
    page.clock.fast_forward(300000)   # skok zegara (zablokowany ekran), bez tyknięć po drodze
    page.clock.run_for(1000)
    s = stan(page)
    czeka(s['s'][0] == [True, 45] and s['kind'] == 'rest' and s['vib'] == 1, f'po skoku: {s}')
    czeka(page.evaluate('() => ACTIVE.timer.late === true'), 'przerwa liczona od końca celu')


@przypadek('8: stuknięcie przed celem zapisuje faktyczny, krótszy czas (jak dotąd)', start=(45, 2, None))
def t8(page, ctx):
    klik_start(page)
    page.clock.run_for(30000)
    page.locator('#tbar [data-act="stopWork"]').click()
    czeka(stan(page)['s'][0] == [True, 30], f'30 s: {stan(page)}')


def wyglad(page, katalog, nazwa):
    """Pasek po celu: napis i przyciski mieszczą się, kontrast co najmniej 4,5:1; zrzut do podglądu."""
    klik_start(page)
    page.clock.run_for(50000)
    r = page.evaluate("""() => {
      const lum = c => { const m = c.match(/[\\d.]+/g).map(Number).slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * m[0] + .7152 * m[1] + .0722 * m[2]; };
      const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
      const bar = document.getElementById('tbar'), l = document.getElementById('tb-lbl'), t = document.getElementById('tb-time'), b = document.querySelector('#tbar .tbtn.main');
      const bg = getComputedStyle(bar).backgroundColor, bb = b.getBoundingClientRect();
      return {lblFits:l.scrollWidth <= l.clientWidth, noOverflow:document.documentElement.scrollWidth <= innerWidth, btnIn:bb.right <= innerWidth && bb.left >= 0 && bb.height >= 44,
        cLbl:ratio(getComputedStyle(l).color, bg), cTime:ratio(getComputedStyle(t).color, bg), cBtn:ratio(getComputedStyle(b).color, getComputedStyle(b).backgroundColor), cls:bar.className};
    }""")
    czeka('goal' in r['cls'] and r['lblFits'] and r['noOverflow'] and r['btnIn'], f'{nazwa}: układ paska: {r}')
    czeka(min(r['cLbl'], r['cTime'], r['cBtn']) >= 4.5, f'{nazwa}: kontrast: {r}')
    if katalog:
        page.screenshot(path=str(Path(katalog) / f'seria-po-celu-{nazwa}.png'))


def main():
    zrzuty = None
    if '--zrzuty' in sys.argv:
        zrzuty = sys.argv[sys.argv.index('--zrzuty') + 1]; Path(zrzuty).mkdir(parents=True, exist_ok=True)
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

    def nowa(browser, szer=390, motyw='light'):
        ctx = browser.new_context(locale='pl-PL', viewport={'width': szer, 'height': 844}, color_scheme=motyw)
        ctx.add_init_script(PRZED_STRONA)
        page = ctx.new_page()
        strona = []
        page.on('pageerror', lambda e: strona.append(str(e)))
        page.route('**/*', lambda route: route.fulfill(status=200, content_type='text/html', body=body) if route.request.url == BASE else route.abort())
        page.clock.install(time=START)
        page.goto(BASE, wait_until='load')
        page.clock.pause_at(START.replace(second=1))
        return ctx, page, strona

    with sync_playwright() as pw:
        browser = pw.chromium.launch(**opcje)
        for nazwa, f, op in PRZYPADKI:
            ctx, page, strona = nowa(browser)
            try:
                cel, serie, rek = op['start']
                page.evaluate(USTAW, [cel, serie, rek])
                f(page, ctx)
                assert not strona, f'błąd strony: {strona}'
                print('  ok    ' + nazwa)
            except Exception as e:  # noqa: BLE001 – każdy błąd przypadku liczymy i idziemy dalej
                bledy += 1
                print('  BŁĄD  ' + nazwa + '\n        ' + str(e).splitlines()[0][:400])
            finally:
                ctx.close()
        for szer in (375, 390):
            for motyw in ('light', 'dark'):
                nazwa = f'9: wygląd paska po celu, {szer} px, motyw {motyw}'
                ctx, page, strona = nowa(browser, szer, motyw)
                try:
                    page.evaluate(USTAW, [45, 2, None])
                    wyglad(page, zrzuty, f'{szer}-{motyw}')
                    assert not strona, f'błąd strony: {strona}'
                    print('  ok    ' + nazwa)
                except Exception as e:  # noqa: BLE001
                    bledy += 1
                    print('  BŁĄD  ' + nazwa + '\n        ' + str(e).splitlines()[0][:400])
                finally:
                    ctx.close()
        browser.close()
    print(f'Przypadki: {len(PRZYPADKI) + 4}, błędne: {bledy}')
    return 1 if bledy else 0


if __name__ == '__main__':
    sys.exit(main())
