#!/usr/bin/env python3
"""Test dymny aplikacji „Dziennik siłowni” (Playwright).

Uruchomienie z katalogu repozytorium:   python3 testy/dymny/dymny.py
Opcje:  --silniki chromium,webkit   --zrzuty KATALOG   --chrome ŚCIEŻKA   --wymagaj-wszystkich

Co robi: buduje wersję testową (`python3 -I zrodla/build.py` → zrodla/dist/index.html), podaje ją stronie przez page.route
(szkielet z regułą [hidden], jak w prawdziwej stronie), a potem w każdej konfiguracji (silnik × urządzenie × motyw)
przechodzi scenariusz: dane z planu fbw2, wszystkie zakładki, dwa treningi od „Start” do zapisu (z odświeżeniem strony
i sprawdzeniem trwałości), wpis i cele w Diecie. Dodatkowa konfiguracja ładuje prawdziwą stronę web/index.html.
Po każdym kroku sprawdza: brak błędów strony (pageerror), brak przewijania w bok (względem szerokości okna z viewport_size),
brak „NaN” i „undefined” na ekranie i w polach input/textarea, brak prób połączenia z Firebase (w konfiguracji web/ tylko
zliczane); na końcu jeszcze raz strażnicy po krótkim odczekaniu (późny pageerror). Zrzuty ekranu idą do katalogu zrzuty/ (artefakt w Actions).

Kroki „zapis: …” (A6) podstawiają sztuczny Firebase (zapis scalający, kolejka, nieudany zapis treningu, stara karta); krok „kopia zapasowa”
porównuje eksport i import z plikiem testy/zapis/kopia_przed.json (eksport wykonany kodem z `main` @ e82b8c6 na stanie z kopia_stan.json).
Od B3 plik ma też `settings.askRir: true` (nowe ustawienie „Pytaj o zapas powtórzeń”, domyślnie włączone; świadoma zmiana formatu kopii).
Od B4 w obu plikach pozycja `i1` ma `kgAt`, a jej pierwsza seria `bReps` (nowe pola planu; świadoma zmiana formatu kopii).

Nowy błąd = nowy krok w tym teście. Błąd samej aplikacji, którego nie naprawiamy od razu, wpisz do ZNANE_BLEDY
(krok, kod kontroli → numer i opis); taki krok kończy się „ZNANY BŁĄD” zamiast czerwonego wyniku.
"""
import argparse
import json
import mimetypes
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import Error as PWError
from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import expect, sync_playwright

KATALOG = Path(__file__).resolve().parent
REPO = KATALOG.parents[1]
BASE = 'https://dziennik.test'          # adres udawany przez page.route; nic nie wychodzi do prawdziwej sieci
KROK_TIMEOUT_MS = 10_000                 # czekamy na elementy, nie na czas; po 10 s krok uznajemy za zepsuty

# Szkielet strony: reguła [hidden] jest w prawdziwej stronie (build_web), bez niej ukryta warstwa arkuszy zasłania przyciski.
SZKIELET = ('<!doctype html><html lang="pl"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<style>[hidden]{display:none!important}</style></head><body>')

# Znane błędy aplikacji: (nazwa kroku, kod kontroli) → "numer: opis". Kody: krok, pageerror, przewijanie, napis, firebase.
ZNANE_BLEDY = {}

# Do pracy nad jednym krokiem: DYMNY_TYLKO="D8,Dieta" uruchamia tylko kroki, w których nazwie jest któryś z tych napisów (w Actions nieustawione = wszystkie).
TYLKO = [x for x in os.environ.get('DYMNY_TYLKO', '').split(',') if x]


# Sztuczny Firebase dla kroków „zapis: …”: dokument stanu, treningi, zapis scalający (mergeFields + deleteField), transakcja, nasłuchy.
# Nic nie wychodzi do sieci. Prawdziwej bazy (SDK, pamięć podręczna, tryb samolotowy) ten test NIE sprawdza.
SZTUCZNY_FIREBASE = r"""() => {
  const cl = v => JSON.parse(JSON.stringify(v));
  const sorted = v => Array.isArray(v) ? v.map(sorted) : v && typeof v === 'object' ? Object.keys(v).sort().reduce((o, k) => (o[k] = sorted(v[k]), o), {}) : v;
  const DEL = {__fdel:true};
  const sv = window.__sv = {doc:null, sess:{}, st:[], se:[], fail:false, log:[], delay:5, zawies:false, wstrzymane:[]};
  const setPath = (obj, parts, val) => { for (let i = 0; i < parts.length - 1; i++){ if (!obj[parts[i]] || typeof obj[parts[i]] !== 'object') obj[parts[i]] = {}; obj = obj[parts[i]]; } const k = parts[parts.length - 1]; if (val === DEL) delete obj[k]; else obj[k] = cl(val); };
  const snapOf = () => ({exists:() => !!sv.doc, data:() => sorted(cl(sv.doc)), metadata:{fromCache:false, hasPendingWrites:false}});
  Object.assign(FB, {
    db:{fake:true}, uid:'u1',
    doc:(db, ...p) => ({kind:'doc', path:p.join('/')}), collection:(db, ...p) => ({kind:'col', path:p.join('/')}),
    query:c => ({kind:'query', path:c.path}), orderBy:() => 0, limit:() => 0, where:() => 0, startAt:() => 0, endAt:() => 0,
    deleteField:() => DEL, serverTimestamp:() => 0, increment:() => 0,
    setDoc:(ref, data, opts) => new Promise((res, rej) => setTimeout(() => {
      if (sv.fail) return rej(new Error('sztuczny błąd zapisu'));
      try {
        if (/\/data\/state$/.test(ref.path)){
          sv.log.push('SETDOC');   // A6f: aplikacja nie może zapisywać data/state przez setDoc (bez warunku) – kroki „zapis: …” sprawdzają, że tego wpisu nie ma
          if (opts && opts.mergeFields){ if (!sv.doc) sv.doc = {}; for (const f of opts.mergeFields){ let v = data; for (const q of f.split('.')) v = v == null ? undefined : v[q]; if (v === undefined) throw new Error('brak wartości dla ' + f); setPath(sv.doc, f.split('.'), v); } }
          else sv.doc = cl(data);
        } else if (/\/sessions\/[^/]+$/.test(ref.path)) sv.sess[ref.path.split('/').pop()] = cl(data);
        res();
      } catch (e){ rej(e); }
    }, sv.delay)),
    writeBatch:() => ({delete(){}, commit:async () => {}}),
    deleteDoc:ref => Promise.resolve().then(() => { if (/\/sessions\//.test(ref.path)) delete sv.sess[ref.path.split('/').pop()]; }),
    getDocs:async () => ({docs:[], empty:true}), getDoc:async () => ({exists:() => false}),
    // Transakcja jak w SDK: odczyt, funkcja, zatwierdzenie po sv.delay ms; jeśli dokument zmienił się w tym czasie (sv.konflikt – „inny zapis” wstrzyknięty przez test),
    // funkcja jest wywoływana ponownie na świeżym dokumencie (do 5 razy). tx.set z {mergeFields} zapisuje tylko wskazane pola (deleteField usuwa), bez opcji – cały dokument.
    // sv.zawies = true (A6g): transakcja wisi (nie kończy się ani błędem, ani wynikiem), dopóki test nie wywoła jej z sv.wstrzymane.
    runTransaction:(db, fn) => sv.zawies ? new Promise((res, rej) => sv.wstrzymane.push(() => sv.wykonaj(fn).then(res, rej))) : sv.wykonaj(fn),
  });
  sv.wykonaj = fn => new Promise(async (res, rej) => {
      for (let proba = 0; proba < 5; proba++){
        if (sv.fail) return rej(new Error('sztuczny brak sieci'));
        const przed = JSON.stringify(sv.doc), pend = [], tx = {get:async () => snapOf(), set:(ref, data, opts) => pend.push({set:data, opts}), update:(ref, data) => pend.push({upd:data})};
        let r; try { r = await fn(tx); } catch (e){ return rej(e); }
        await new Promise(ok => setTimeout(ok, sv.delay));
        if (sv.konflikt){ const k = sv.konflikt; sv.konflikt = null; k(); }
        if (JSON.stringify(sv.doc) !== przed){ sv.log.push('tx-retry'); continue; }
        try {
          for (const d of pend){
            if (d.set && d.opts && d.opts.mergeFields){ if (!sv.doc) sv.doc = {}; for (const f of d.opts.mergeFields){ let v = d.set; for (const q of f.split('.')) v = v == null ? undefined : v[q]; if (v === undefined) throw new Error('brak wartości dla ' + f); setPath(sv.doc, f.split('.'), v); } sv.log.push('tx:mf'); }
            else if (d.set){ sv.doc = cl(d.set); sv.log.push('tx'); }
            else { for (const [k, v] of Object.entries(d.upd)) setPath(sv.doc, k.split('.'), v); sv.log.push('txu'); }
          }
        } catch (e){ return rej(e); }
        return res(r);
      }
      rej(new Error('sztuczna transakcja: za dużo konfliktów'));
    });
  Object.assign(FB, {
    onSnapshot:(target, ...a) => {
      const cb = a.find(x => typeof x === 'function'), e = {target, cb};
      const list = target.kind === 'doc' && /\/data\/state$/.test(target.path) ? sv.st : target.kind === 'query' && /\/sessions$/.test(target.path) ? sv.se : [];
      list.push(e); return () => { const i = list.indexOf(e); if (i >= 0) list.splice(i, 1); };
    },
  });
  sv.emit = () => {
    for (const e of sv.st.slice()) e.cb(snapOf());
    for (const e of sv.se.slice()) e.cb({empty:!Object.keys(sv.sess).length, docs:Object.entries(sv.sess).map(([id, d]) => ({id, data:() => cl(d), metadata:{hasPendingWrites:false}})), metadata:{fromCache:false, hasPendingWrites:false}});
  };
  return true;
}"""

MOTYWY = {'jasny': 'light', 'ciemny': 'dark'}
FIREBASE = re.compile(r'firebase|firestore|identitytoolkit|securetoken|googleapis\.com/(?!css)', re.I)
NAPIS_ZLY = re.compile(r'NaN|undefined')   # bez granic słów: „5undefined” albo „FBW Aundefined” też jest błędem


def skroc(e):
    """Pierwsza linia błędu Playwrighta plus linia z selektorem (żeby było widać, na czym krok stanął)."""
    linie = [l.strip() for l in str(e).splitlines() if l.strip()] or [repr(e)]
    sel = next((l for l in linie[1:] if 'locator(' in l or 'Locator:' in l or 'waiting for' in l), '')
    return (linie[0] + (' — ' + sel if sel else ''))[:300]


class Porazka(Exception):
    pass


def urzadzenia(p):
    """Dwa urządzenia: iPhone 11 Pro (375 px, dotyk) i 390×844. `default_browser_type` nie jest opcją kontekstu."""
    iphone = {k: v for k, v in p.devices['iPhone 11 Pro'].items() if k != 'default_browser_type'}
    return {
        'iPhone 11 Pro': iphone,
        '390x844': {'viewport': {'width': 390, 'height': 844}, 'device_scale_factor': 3, 'is_mobile': True, 'has_touch': True},
    }


def zbuduj():
    t = time.time()
    r = subprocess.run([sys.executable, '-I', 'zrodla/build.py'], cwd=REPO, capture_output=True, text=True)
    if r.returncode:
        sys.exit('Budowanie wersji testowej nie powiodło się:\n' + r.stdout + r.stderr)
    html = (REPO / 'zrodla' / 'dist' / 'index.html').read_text(encoding='utf-8')
    print(f'Zbudowano wersję testową ({len(html) // 1024} KB, {time.time() - t:.1f} s)')
    return SZKIELET + html + '</body></html>'


class Przebieg:
    """Jedna konfiguracja: silnik · urządzenie · motyw. Każdy krok sprawdza strażników i robi zrzut."""

    def __init__(self, page, nazwa, strona_html, dzien_zrzutow, motyw, web=False):
        self.page, self.nazwa, self.motyw, self.web = page, nazwa, motyw, web   # web: strona z web/ (z Firebase, które w teście jest odcięte)
        self.zrzuty = dzien_zrzutow
        self.zrzuty.mkdir(parents=True, exist_ok=True)
        self.n = 0
        self.bledy_strony = []
        self.firebase = []
        self.znane = []
        self.dotyk = True   # obie konfiguracje mają dotyk (has_touch)
        page.set_default_timeout(KROK_TIMEOUT_MS)
        page.on('pageerror', lambda e: self.bledy_strony.append(str(e)))
        page.route('**/*', lambda route: self._trasa(route, strona_html))

    def _trasa(self, route, html):
        url = route.request.url
        if self.web and url.startswith(BASE + '/'):
            sciezka = url[len(BASE) + 1:].split('?')[0].split('#')[0] or 'index.html'
            plik = (REPO / 'web' / sciezka).resolve()
            if plik.is_file() and REPO / 'web' in plik.parents:
                typ = mimetypes.guess_type(plik.name)[0] or 'application/octet-stream'
                route.fulfill(status=200, content_type=typ, body=plik.read_bytes())
            else:
                route.fulfill(status=404, body='')
        elif url.rstrip('/') == BASE:
            route.fulfill(status=200, content_type='text/html; charset=utf-8', body=html)
        elif url.startswith(BASE + '/lib/zxing-'):   # czytnik kodów z web/lib (ładowany z własnej domeny)
            plik = REPO / 'web' / 'lib' / url.rsplit('/', 1)[1]
            route.fulfill(status=200, content_type='text/javascript', body=plik.read_bytes()) if plik.is_file() else route.fulfill(status=404, body='')
        elif url.startswith(BASE + '/'):
            route.fulfill(status=404, body='')
        else:
            if FIREBASE.search(url):
                self.firebase.append(url)
            route.abort()   # czcionki Google itp. i tak odpadają, test ma być powtarzalny

    # ---- pomocnicze ----
    def klik(self, selektor, **kw):
        loc = self.page.locator(selektor).first if isinstance(selektor, str) else selektor
        loc.tap(**kw) if self.dotyk else loc.click(**kw)

    def zrzut(self, nazwa):
        self.n += 1
        self.page.screenshot(path=str(self.zrzuty / f'{self.n:02d}-{nazwa}.png'))

    def straznicy(self):
        """Zwraca listę (kod, opis) naruszeń na bieżącym ekranie."""
        out = []
        if self.bledy_strony:
            out.append(('pageerror', 'błąd strony: ' + ' | '.join(self.bledy_strony[:3])))
        if self.firebase and not self.web:   # prawdziwa strona próbuje wczytać Firebase; tu tylko to liczymy (wypisuje uruchom_silnik)
            out.append(('firebase', 'próba połączenia z Firebase: ' + ', '.join(self.firebase[:3])))
        szer = self.page.viewport_size['width']   # przy is_mobile=True innerWidth rozszerza się do treści, więc porównujemy z oknem
        w = self.page.evaluate('''(vw) => {
            const wid = (el) => el && !el.hidden && el.getClientRects().length > 0;
            const over = [];
            if (document.documentElement.scrollWidth > vw) over.push('strona ' + document.documentElement.scrollWidth + ' > ' + vw);
            for (const id of ['workout', 'sheet']) { const el = document.getElementById(id); if (wid(el) && el.scrollWidth > el.clientWidth) over.push('#' + id + ' ' + el.scrollWidth + ' > ' + el.clientWidth); }
            const pola = [...document.querySelectorAll('input, textarea')].map(el => (el.id || el.name || el.tagName) + '=' + el.value).join('\\n');
            return {over, text: document.body.innerText, pola};
        }''', szer)
        if w['over']:
            out.append(('przewijanie', 'przewijanie w bok: ' + '; '.join(w['over'])))
        m = NAPIS_ZLY.search(w['pola'])
        if m:
            i = m.start()
            out.append(('napis', f'w polu formularza jest „{m.group(0)}”: …{w["pola"][max(0, i - 40):i + 40]!r}…'))
        m = NAPIS_ZLY.search(w['text'])
        if m:
            i = m.start()
            out.append(('napis', f'na ekranie jest „{m.group(0)}”: …{w["text"][max(0, i - 40):i + 40]!r}…'))
        return out

    def krok(self, nazwa, fn, zrzut=None):
        """Wykonuje krok, potem strażników. Pierwsze naruszenie niezgłoszone jako znane błąd przerywa konfigurację."""
        if TYLKO and not any(x in nazwa for x in TYLKO):
            return
        t = time.time()
        naruszenia = []
        try:
            fn()
        except (PWTimeout, PWError, AssertionError) as e:
            naruszenia.append(('krok', skroc(e)))
        try:
            naruszenia += self.straznicy()
        except PWError as e:
            naruszenia.append(('krok', 'nie da się sprawdzić ekranu: ' + str(e).splitlines()[0]))
        if zrzut:
            try:
                self.zrzut(zrzut)
            except PWError:
                pass
        niezgloszone = [(k, o) for k, o in naruszenia if not ZNANE_BLEDY.get((nazwa, k))]
        if niezgloszone:   # jedna czytelna wiadomość: krok, konfiguracja i wszystkie wykryte naruszenia (np. błąd strony + brak elementu)
            raise Porazka(f'krok „{nazwa}” w konfiguracji [{self.nazwa}]: ' + ' || '.join(o for _, o in niezgloszone))
        for kod, opis in naruszenia:
            znany = ZNANE_BLEDY.get((nazwa, kod))
            if znany:
                self.znane.append((nazwa, znany))
                print(f'    ZNANY BŁĄD {znany}  (krok „{nazwa}”: {opis})')
                if kod in ('pageerror',):
                    self.bledy_strony.clear()
                if kod == 'firebase':
                    self.firebase.clear()
                continue
        print(f'    ok  {nazwa} ({time.time() - t:.1f} s)')


def bez_spacji(t):
    return re.sub(r'\s+', '', t)


def scenariusz_web(r):
    """Prawdziwa strona (web/index.html) wymaga Firebase, którego test nie ma (sieć odcięta), więc kończy na wyborze konta:
    sprawdzamy, że się uruchamia (brak pageerror, brak przewijania, brak NaN/undefined), prosi o konto i próbuje wczytać Firebase."""
    page = r.page

    def start():
        page.goto(BASE + '/', wait_until='load')
        expect(page.locator('body')).to_contain_text('Wybierz swoje konto')
        expect(page.locator('body')).to_contain_text('Nie udało się wczytać kont')
        assert any('firebase-app.js' in u for u in r.firebase), 'web/index.html nie próbował wczytać Firebase (zła strona w teście?)'
    r.krok('web/: start strony (wybór konta, Firebase odcięty)', start, 'web-start')

    def pozno():
        page.wait_for_timeout(1500)
    r.krok('web/: koniec, odczekanie i ponowna kontrola strażników', pozno, 'web-koniec')


def scenariusz(r):
    if r.web:
        return scenariusz_web(r)
    page = r.page
    ukryte = lambda sel: expect(page.locator(sel)).to_be_hidden()
    widoczne = lambda sel: expect(page.locator(sel).first).to_be_visible()
    zakladka = lambda id_: (r.klik(f'#tabbar a[href="#{id_}"]'), expect(page.locator(f'#tabbar a[href="#{id_}"]')).to_have_attribute('aria-current', 'page'))

    def plan_testowy(widok_start=True):
        # ciężar 20 kg w każdej serii, żeby objętość treningu była niezerowa (szablon ma kg = null)
        n = page.evaluate("() => { S.plans = templatePlans(TEMPLATES.find(t => t.id === 'fbw2')); S.plans.forEach(d => d.items.forEach(i => i.sets.forEach(q => { q.kg = 20; }))); render(); return S.plans.length; }")
        assert n == 2, f'plan fbw2 ma {n} dni zamiast 2'
        if widok_start:   # po odświeżeniu otwarta jest zakładka Historia, więc przycisków „Start” tam nie ma
            expect(page.locator('[data-act="startPlan"]')).to_have_count(2)

    def start():
        page.goto(BASE + '/', wait_until='load')
        expect(page.locator('#tabbar a.tab')).to_have_count(5)
        expect(page.locator('#view')).to_contain_text('Zacznij od planu')
        ciemny = page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches")
        assert ciemny == (r.motyw == 'dark'), f'motyw nie zastosowany (ciemny={ciemny})'
    r.krok('start strony', start, 'start')
    r.krok('dane testowe (plan fbw2)', plan_testowy, 'trening-plany')

    def plany():
        zakladka('plany')
        expect(page.locator('#view')).to_contain_text('FBW A')
        r.klik('[data-act="editPlan"]')
        expect(page.locator('#appbar h1')).to_have_text('Edycja planu')
    r.krok('zakładka Plany (lista i edytor)', plany, 'plany')

    def cwiczenia():
        zakladka('cwiczenia')
        expect(page.locator('#exlist .exrow').first).to_be_visible()
    r.krok('zakładka Ćwiczenia', cwiczenia, 'cwiczenia')

    def historia_pusta():
        zakladka('historia')
        expect(page.locator('#view')).to_contain_text('Jeszcze pusto')
        for v in ('tydzien', 'postepy', 'treningi'):
            r.klik(f'[data-act="hist"][data-v="{v}"]')
            expect(page.locator(f'[data-act="hist"][data-v="{v}"]')).to_have_attribute('aria-pressed', 'true')
    r.krok('zakładka Historia (pusta, widoki Treningi/Tydzień/Postępy)', historia_pusta, 'historia-pusta')

    def dieta_pusta():
        zakladka('dieta')
        widoczne('.dt-sum')
    r.krok('zakładka Dieta (bez wpisów)', dieta_pusta, 'dieta-pusta')

    # ---- trening (wykonywany dwa razy: dzień A planu) ----
    def trening(nr):
        def start_():
            zakladka('trening')
            r.klik('[data-act="startPlan"]')
            expect(page.locator('#workout')).to_be_visible()
            expect(page.locator('#workout .wex').first).to_be_visible()
        r.krok(f'trening {nr}: Start', start_, f'trening{nr}-start')

        def serie():
            for i in range(4):
                r.klik('#workout .chk[data-act="toggleSet"][aria-pressed="false"]')
                # liczymy w stanie treningu: ukończone ćwiczenie zwija się, więc jego przyciski znikają z widoku
                page.wait_for_function('(n) => ACTIVE.ex.flatMap(x => x.sets).filter(s => s.done).length === n', arg=i + 1)
        r.krok(f'trening {nr}: odhaczenie 4 serii', serie, f'trening{nr}-serie')

        def zakoncz():
            r.klik('#workout [data-act="finishOpen"]')
            expect(page.locator('#sheet [data-act="finishSave"]')).to_be_enabled()
        r.krok(f'trening {nr}: Zakończ', zakoncz, f'trening{nr}-zakonczenie')

        def zapis():
            r.klik('#sheet [data-act="finishSave"]')
            page.wait_for_function(f'SESS.length === {nr} && !ACTIVE')
            ukryte('#workout')
            widoczne('#sheet .tiles')
        r.krok(f'trening {nr}: zapis', zapis, f'trening{nr}-podsumowanie')

        def zamknij_podsumowanie():
            r.klik('#sheet [data-act="closeSheet"]')
            ukryte('#sheet-wrap')
            expect(page.locator('#view')).to_contain_text('Ostatnio')
        r.krok(f'trening {nr}: powrót na ekran główny', zamknij_podsumowanie, f'trening{nr}-po-zapisie')

    def kafelek(nazwa):
        return page.locator('#sheet .tile', has=page.locator('.l', has_text=nazwa)).locator('.v')

    def historia_treningi(n):
        zakladka('historia')
        r.klik('[data-act="hist"][data-v="treningi"]')
        expect(page.locator('.sess')).to_have_count(n)
        expect(page.locator('.sess').first).to_contain_text('FBW A')

    def historia(n):
        def f():
            historia_treningi(n)
        return f

    def sesja():
        r.klik('.sess')
        widoczne('#sheet .tiles')
        expect(page.locator('#sheet')).to_contain_text('FBW A')
        expect(kafelek('Serie')).to_have_text('4')   # 4 odhaczone serie, nie tylko tytuł „FBW A”
        assert page.locator('#sheet .set-list span').count() == 4, 'szczegóły treningu: oczekiwano 4 serii na liście'
        obj = int(re.sub(r'\D', '', kafelek('Objętość').inner_text().split('kg')[0]) or 0)
        assert obj == 640, f'szczegóły treningu: objętość {obj} kg zamiast 640 (4 serie × 8 powt. × 20 kg)'
    def zamknij():
        r.klik('#sheet [data-act="closeSheet"]')
        ukryte('#sheet-wrap')

    trening(1)
    r.krok('Historia: Treningi (trening widoczny)', historia(1), 'historia-treningi')
    r.krok('Historia: szczegóły treningu (4 serie)', sesja, 'historia-trening')
    r.krok('Historia: zamknięcie szczegółów', zamknij)

    for v, nazwa in (('tydzien', 'Tydzień'), ('postepy', 'Postępy')):
        def widok(v=v):
            r.klik(f'[data-act="hist"][data-v="{v}"]')
            expect(page.locator(f'[data-act="hist"][data-v="{v}"]')).to_have_attribute('aria-pressed', 'true')
            if v == 'postepy':   # jeden trening: kafelki i tabela, wykres dopiero po drugim treningu
                widoczne('#progex')
                widoczne('#view .tiles')
                expect(page.locator('#view')).to_contain_text('Wykres pojawi się po drugim treningu')
        r.krok(f'Historia: {nazwa}', widok, 'historia-' + v)

    def tydzien_niedawno():
        # D2: sztuczne treningi tylko w pamięci strony (nic nie zapisujemy); wczoraj 23:59 mieści się w oknie o każdej porze dnia
        page.evaluate("""() => {
          window.__d2 = [SESS, S.settings.perWeek]; S.settings.perWeek = 5;
          const t = (ms, l) => ({id:'d2' + ms, date:new Date(ms).toISOString(), ex:l.map(([exId, n]) => ({exId, mode:'reps', sets:Array.from({length:n}, () => ({kg:0, reps:10}))}))});
          const inne = EX.filter(e => !isCardio(e.id) && !['p', 's'].some(k => wkExpand(exMuscles(e)[k]).some(m => m.startsWith('quad'))));
          SESS = [t(new Date().setHours(0, 0, 0, 0) - 60000, [['Leg_Extensions', 8]]), t(Date.now() - 100 * 36e5, inne.map(e => [e.id, 10]))];
          render();
        }""")
        r.klik('[data-act="hist"][data-v="tydzien"]')
        expect(page.locator('.wk-item', has_text='Czworogłowe uda')).to_contain_text('trenowane wczoraj')
        expect(page.locator('#view')).not_to_contain_text('odpoczywa')
        zakladka('trening')
        karta = page.locator('.wk-card')
        expect(karta).to_contain_text('Trenowane wczoraj: Czworogłowe uda')
        expect(karta).not_to_contain_text('Odpuść dziś')
        expect(karta).not_to_contain_text('Wszystkie główne partie mają cel')
        page.evaluate('() => { [SESS, S.settings.perWeek] = window.__d2; render(); }')
        zakladka('historia')
    r.krok('mapa tygodnia: „trenowane wczoraj” zamiast „Odpuść dziś”, bez fałszywego „wszystkie partie mają cel” (D2)', tydzien_niedawno, 'tydzien-niedawno')

    def odswiez_historia():
        page.reload(wait_until='load')
        expect(page.locator('#tabbar a.tab')).to_have_count(5)
        assert page.evaluate('SESS.length') == 1, 'po odświeżeniu zniknął zapisany trening'
        historia_treningi(1)
        r.klik('.sess')
        expect(kafelek('Serie')).to_have_text('4')
        zamknij()
    r.krok('trwałość: po odświeżeniu Historia ma trening (4 serie)', odswiez_historia, 'historia-po-odswiezeniu')

    r.krok('dane testowe po odświeżeniu (plan fbw2)', lambda: plan_testowy(False))
    trening(2)
    r.krok('Historia: Treningi (dwa treningi)', historia(2), 'historia-treningi-2')

    def wykres():
        r.klik('[data-act="hist"][data-v="postepy"]')
        widoczne('#progex')
        expect(page.locator('#view')).not_to_contain_text('Wykres pojawi się po drugim treningu')
        expect(page.locator('#view .chart svg').first).to_be_visible()
        assert page.locator('#view .chart svg *').count() > 3, 'wykres Postępów jest pusty'
    r.krok('Historia: Postępy (wykres po drugim treningu)', wykres, 'historia-postepy-wykres')

    # ---- dieta ----
    def dieta_wpis():
        zakladka('dieta')
        r.klik('[data-act="dietAdd"]')
        r.klik('#sheet [data-act="dietQuick"]')
        r.klik('#dk-n')
        page.fill('#dk-n', 'Test dymny')
        page.fill('#dk-k', '350')
        page.fill('#dk-b', '20')
        r.zrzut('dieta-szybki-wpis')
        r.klik('#sheet [data-act="dkSave"]')
        r.klik('#sheet [data-act="dietDone"]')   # po dodaniu wraca lista posiłku (E4-14)
        ukryte('#sheet-wrap')
        expect(page.locator('.dt-meal').first).to_contain_text('Test dymny')
        expect(page.locator('.dt-sum .big')).to_have_text(re.compile(r'^\s*350\s*$'))
        expect(page.locator('.dt-sum')).to_contain_text(re.compile(r'Białko\s*20\s*g'))
    r.krok('Dieta: szybki wpis', dieta_wpis, 'dieta-po-wpisie')

    def dieta_trwalosc():
        # wczorajszy dzień z wpisem na wagę (p100) i zapisanym celem – takie dane czyta się już przy starcie strony (cleanEntry, cleanCel);
        # brak tego przypadku przepuścił czarny ekran po C1 (r3 zdefiniowane za `let DAYS = …`)
        page.evaluate("""() => { const k = shiftKey(dietToday(), -1), d = DAYS[k] || (DAYS[k] = normalizeDay(null));
            (d.meals.ob ||= []).push({id:'p100test', pid:null, n:'Ryż test', g:100, k:130, b:2.7, w:28, t:0.3, p100:{k:130, b:2.7, w:28, t:0.3}, o:9});
            d.cel = {g:{k:2000, b:150, w:null, t:null}, gt:{k:null, b:null, w:null, t:null}}; LS.set(lsKey('dietDays'), DAYS); }""")
        page.reload(wait_until='load')
        assert page.evaluate("() => { const d = DAYS[shiftKey(dietToday(), -1)]; return !!(d && d.cel && d.meals.ob.some(e => e.p100 && e.p100.k === 130)); }"), 'wpis z p100 i cel dnia po odświeżeniu'
        expect(page.locator('#tabbar a.tab')).to_have_count(5)
        zakladka('dieta')
        expect(page.locator('.dt-meal').first).to_contain_text('Test dymny')
        expect(page.locator('.dt-sum .big')).to_have_text(re.compile(r'^\s*350\s*$'))
        expect(page.locator('.dt-sum')).to_contain_text(re.compile(r'Białko\s*20\s*g'))
        zakladka('historia')
        r.klik('[data-act="hist"][data-v="treningi"]')
        expect(page.locator('.sess')).to_have_count(2)
    r.krok('trwałość: po odświeżeniu lista Diety i Historia', dieta_trwalosc, 'dieta-po-odswiezeniu')

    def dieta_do_przodu():
        # posiłki można planować do 30 dni do przodu: wpis na jutro, kopia dnia na jutro, granica 30 dni; przyszły dzień bez wody i suplementów
        zakladka('dieta')
        r.klik('[data-act="dietDay"][data-d="1"]')
        expect(page.locator('.dt-date b')).to_have_text('Jutro')
        expect(page.locator('.dt-water')).to_have_count(0)
        r.klik('[data-act="dietAdd"]'); r.klik('#sheet [data-act="dietQuick"]'); r.klik('#dk-n')
        page.fill('#dk-n', 'Plan na jutro'); page.fill('#dk-k', '200'); page.fill('#dk-b', '10')
        r.klik('#sheet [data-act="dkSave"]'); r.klik('#sheet [data-act="dietDone"]'); ukryte('#sheet-wrap')
        expect(page.locator('.dt-meal').first).to_contain_text('Plan na jutro')
        jutro = page.evaluate('() => shiftKey(dietToday(), 1)')
        assert page.evaluate('(k) => Object.values(dayOf(k).meals).flat().length', jutro) == 1, 'wpis zapisany na jutro'
        # kopia dzisiejszego dnia na jutro
        r.klik('[data-act="dietToday"]'); expect(page.locator('.dt-date b')).to_have_text('Dziś')
        r.klik('[data-act="dietCopyDay"]'); r.klik('#sheet [data-act="dcDay"][data-d="1"]'); r.klik('#sheet [data-act="dcGo"]')
        ukryte('#sheet-wrap')
        assert page.evaluate('(k) => Object.values(dayOf(k).meals).flat().length', jutro) == 2, 'kopia dnia na jutro'
        # granica: 30 dni do przodu
        page.evaluate('() => { ui.dietDay = shiftKey(dietToday(), 29); render(); }')
        r.klik('[data-act="dietDay"][data-d="1"]')
        expect(page.locator('[data-act="dietDay"][data-d="1"]')).to_be_disabled()
        assert page.evaluate('() => dietKey() === shiftKey(dietToday(), 30)'), 'można przejść dokładnie 30 dni do przodu'
        # sprzątanie: przyszły dzień usunięty, widok wraca do dziś (kolejne kroki liczą wpisy)
        page.evaluate('(k) => { delete DAYS[k]; LS.set(lsKey("dietDays"), DAYS); ui.dietDay = null; render(); }', jutro)
        expect(page.locator('.dt-sum .big')).to_have_text(re.compile(r'^\s*350\s*$'))
    r.krok('Dieta: posiłki do 30 dni do przodu (wpis, kopia na jutro, granica)', dieta_do_przodu, 'dieta-do-przodu')

    def dieta_cele():
        zakladka('dieta')
        r.klik('.dt-sum [data-act="dietGoals"]')
        r.klik('#dg-k')
        page.fill('#dg-k', '2000')
        page.fill('#dg-b', '120')
        page.fill('#dg-w', '200')
        page.fill('#dg-t', '70')
        r.klik('#sheet [data-act="dgSave"]')
        ukryte('#sheet-wrap')
        sum_ = bez_spacji(page.locator('.dt-sum').inner_text())
        assert '350/2000' in sum_, f'cel kcal nie widać w podsumowaniu: {sum_[:80]!r}'
        assert 'zostało1650' in sum_, f'brak „zostało 1650” w podsumowaniu: {sum_[:120]!r}'
        assert page.locator('.dt-sum .dt-meter').count() >= 4, 'brak pasków postępu celów'
        assert page.locator('.dt-sum .dt-meter:not(.sm) i').first.evaluate('e => e.style.width') == '18%', 'pasek kcal: 350/2000 powinno dać 18%'
        expect(page.locator('.dt-sum .dt-left')).to_contain_text(re.compile(r'zostało\s*100\s*g'))
    r.krok('Dieta: ustawienie celu (paski, „zostało”)', dieta_cele, 'dieta-cele')

    # ---- C2: szybsze dodawanie jedzenia (stan diety przywracany na końcu) ----
    stan_diety = {}

    def dieta_pusty_dzien():
        stan_diety['ls'] = page.evaluate('() => JSON.stringify(Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)])))')
        zakladka('dieta')
        # najgorszy przypadek: pusty dzień, 3 suplementy i pytanie „Dziś trening?”
        page.evaluate('''() => { DAYS = {}; SESS = []; for (const n of [7, 14, 21]) dayW(shiftKey(dietToday(), -n)).tr = true; DIET.goalsT = {k:2400, b:null, w:null, t:null};
            DIET.sup = {'s-1':{id:'s-1', n:'Kreatyna', d:'5 g', o:1}, 's-2':{id:'s-2', n:'Witamina D', d:'2000 IU', o:2}, 's-3':{id:'s-3', n:'Omega 3', d:'', o:3}};
            ui.dietDay = null; scrollTo(0, 0); render(); }''')
        widoczne('.dt-ask'); widoczne('.dt-sup')
        dol, pasek = page.evaluate("() => [document.querySelector('#view .dt-add').getBoundingClientRect().bottom, document.querySelector('#tabbar').getBoundingClientRect().top]")
        assert dol <= min(pasek, 635), f'pierwszy „Dodaj” nie mieści się nad paskiem zakładek na ekranie 635 px: dół {dol:.0f}, pasek od {pasek:.0f}'
        kolejnosc = page.evaluate("() => [...document.querySelectorAll('#view .dt-sum, #view .dt-meal, #view .dt-wk, #view .dt-water, #view .dt-sup')].map(e => e.className.split(' ').pop())")
        assert kolejnosc[0] == 'dt-sum' and kolejnosc[1] == 'dt-meal' and kolejnosc[-3:] == ['dt-wk', 'dt-water', 'dt-sup'], f'kolejność kart: {kolejnosc}'
    r.krok('Dieta: pusty dzień – pierwszy „Dodaj” bez przewijania, Tydzień/Woda/Suplementy pod posiłkami (E4-13)', dieta_pusty_dzien, 'dieta-pusty-dzien')

    def dieta_dwa_produkty():
        r.klik('#view .dt-meal [data-act="dietAdd"]')
        expect(page.locator('#dt-q')).to_be_focused()
        for nr, szukaj in enumerate(('platki', 'jajko'), 1):
            page.keyboard.type(szukaj)   # bez dodatkowego stuknięcia w pole
            r.klik('#dt-list [data-act="dietPick"]')
            r.klik('#sheet [data-act="dqSave"]')
            expect(page.locator('#sheet .dt-done')).to_contain_text('Dodano')
            expect(page.locator('#dt-q')).to_be_focused()
            expect(page.locator('#dt-q')).to_have_value('')
            assert page.evaluate('() => dayOf(dietToday()).meals.sn.length') == nr, 'wpis w śniadaniu'
        r.zrzut('dieta-po-dodaniu')
        r.klik('#sheet [data-act="dietDone"]'); ukryte('#sheet-wrap')
    r.krok('Dieta: dwa produkty pod rząd – po dodaniu wraca lista z fokusem w szukaniu (E4-14, E5-07)', dieta_dwa_produkty, 'dieta-dwa-produkty')

    def dieta_klawiatura():
        # symulacja klawiatury iPhone'a: okno strony bez zmian, maleje tylko widoczna część (visualViewport)
        r.klik('#view .dt-meal [data-act="dietAdd"]')
        r.klik('#dt-list [data-act="dietPick"]')
        widoczne('#sheet [data-act="dqSave"]')
        h = page.evaluate('''() => { window.__vv = Object.getOwnPropertyDescriptor(window, 'visualViewport'); const h = innerHeight - 330;
            Object.defineProperty(window, 'visualViewport', {configurable:true, get:() => ({height:h, offsetTop:0, scale:1})}); fitSheet(); return h; }''')
        r.klik('#sheet .field input.input')
        page.evaluate('() => fitSheet()')
        w = page.evaluate('''() => { const q = s => document.querySelector(s).getBoundingClientRect(); return {btn:q('#sheet [data-act="dqSave"]'), pole:q('#sheet .field input.input'), stopka:q('#sheet .sheet-f'), glowa:q('#sheet .sheet-h')}; }''')
        assert w['btn']['bottom'] <= h + 0.5 and w['btn']['top'] >= 0, f'„Dodaj” pod klawiaturą: {w["btn"]} przy {h}'
        assert w['pole']['bottom'] <= w['stopka']['top'] + 1 and w['pole']['top'] >= w['glowa']['bottom'] - 1, f'pole ilości zasłonięte: {w}'
        r.zrzut('dieta-klawiatura')
        r.klik('#sheet [data-act="dqSave"]')
        page.keyboard.type('ja')   # wyniki wyszukiwania muszą być widoczne nad klawiaturą
        page.evaluate('() => fitSheet()')
        d = page.locator('#sheet [data-act="dietDone"]').evaluate('e => e.getBoundingClientRect().bottom')
        assert d <= h + 0.5, f'„Gotowe” pod klawiaturą: {d} przy {h}'
        wyn = page.locator('#dt-list [data-act="dietPick"]').first.evaluate('e => { const b = e.getBoundingClientRect(); return [b.top, b.bottom]; }')
        assert wyn[0] >= 0 and wyn[1] <= h + 0.5, f'pierwszy wynik pod klawiaturą: {wyn} przy {h}'
        r.zrzut('dieta-klawiatura-wyniki')
        page.evaluate("() => { if (window.__vv) Object.defineProperty(window, 'visualViewport', window.__vv); else delete window.visualViewport; fitSheet(); }")
        assert page.evaluate("() => !document.querySelector('#sheet-wrap').classList.contains('kb') && document.querySelector('#sheet-wrap').style.height === ''"), 'po schowaniu klawiatury arkusz wraca do pełnej wysokości'
        r.klik('#sheet [data-act="dietDone"]'); ukryte('#sheet-wrap')
    r.krok('Dieta: przy otwartej klawiaturze „Dodaj” i pole ilości są widoczne (E5-06)', dieta_klawiatura)

    def dieta_dotyk():
        page.evaluate('() => { LS.set(DWK_KEY, true); DIET.wg = 2000; dayW(dietToday()).wa = 500; render(); }')
        male = page.evaluate('''() => [...document.querySelectorAll('#view button, #view a, #view input, #view select')].filter(e => e.getClientRects().length && !e.classList.contains('sw-del'))
            .map(e => { const b = e.getBoundingClientRect(); return {n:(e.className || e.tagName) + ' „' + e.textContent.trim().slice(0, 20) + '”', w:Math.round(b.width * 10) / 10, h:Math.round(b.height * 10) / 10}; })
            .filter(x => x.w < 43.5 || x.h < 43.5)''')
        assert not male, f'pola dotyku poniżej 44 px: {male[:6]}'
        page.evaluate("() => { DIET.mine.push(cleanProd({id:'o-porcja', n:'Z porcją', k:100, b:1, w:1, t:1, pg:50, po:'1 sztuka', src:'own'})); openDietQty({meal:'sn', pid:'o-porcja', day:dietToday()}); }")
        seg = page.eval_on_selector_all('#sheet .seg.dt-unit button', 'l => l.map(e => { const b = e.getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })')
        assert len(seg) == 2 and abs(seg[0][0] - seg[1][0]) <= 1 and min(seg[0][1], seg[1][1]) >= 44, f'przełącznik szt./g: {seg}'
        r.klik('#sheet [data-act="closeSheet"]'); ukryte('#sheet-wrap')
    r.krok('Dieta: pola dotyku co najmniej 44 px, przełącznik szt./g po równo (E5-09)', dieta_dotyk, 'dieta-dotyk')

    def dieta_kalkulator():
        r.klik('#view [data-act="dietGoals"]'); r.klik('#sheet [data-act="dietCalc"]')
        r.klik('#sheet [data-act="dcSet"][data-v="m"]'); page.fill('#dc-by', '2000'); page.fill('#dc-h', '180')
        r.klik('#sheet [data-act="dcSet"][data-v="1.55"]'); r.klik('#sheet [data-act="dcSet"][data-v="utr"]')
        if page.locator('#dc-kg').count():
            page.fill('#dc-kg', '80')
        def pasek():
            page.evaluate("() => { document.querySelector('#sheet').scrollTop = 0; }")
            b = page.locator('#dc-sum').evaluate('e => { const b = e.getBoundingClientRect(); return [b.top, b.bottom, innerHeight]; }')
            assert b[0] >= 0 and b[1] <= b[2], f'wynik kalkulatora poza ekranem: {b}'
            return page.locator('#dc-sum').inner_text()
        t1 = pasek(); assert 'kcal' in t1 and 'Cel' in t1, t1
        if page.locator('#dc-kg').count():
            page.fill('#dc-kg', '95'); assert pasek() != t1, 'wynik nie zmienił się po zmianie masy'
        page.fill('#dc-h', '1'); assert 'Wzrost' in pasek(), 'błąd widoczny w pasku'
        r.zrzut('dieta-kalkulator')
        page.evaluate('() => { sheets.length = 0; renderSheet(); }'); ukryte('#sheet-wrap')
    r.krok('Dieta: wynik kalkulatora w przyklejonym pasku (E5-08)', dieta_kalkulator)

    def dieta_skan_ostrzezenia():
        # produkt ze wspólnej bazy z niesumującymi się wartościami i inną odpowiedzią Open Food Facts (E4-01, E4-02)
        page.evaluate("""() => { const e = '5900000000008';
            const p = fromShared(e, {n:'Napój proteinowy czekoladowy', brand:'Sztuczna Mleczarnia', u:'ml', k:50, b:10, w:60, t:20, pg:330, po:'1 butelka', src:'user'});
            SCAN_CACHE.set(e, p); OFF_ALT.set(e, {k:62, b:10.5, w:4.8, t:0.4, f:0}); openDietQty({meal:'sn', pid:e}); }""")
        widoczne('#sheet .offcard')
        expect(page.locator('#sheet .dq-warn')).to_contain_text('Wartości się nie sumują')
        expect(page.locator('#sheet .dq-src')).to_contain_text('niepotwierdzone')
        assert 'Dane: Open Food Facts' not in page.locator('#sheet').inner_text(), 'napis OFF przy danych ze wspólnej bazy'
        w = page.evaluate("""() => { const f = document.querySelector('#sheet .sheet-f').getBoundingClientRect().top, g = document.querySelector('#sheet .sheet-h').getBoundingClientRect().bottom;
            return {f, g, el:['.dq-src', '.dq-warn', '.offcard', '.offcard button'].map(q => { const b = document.querySelector('#sheet ' + q).getBoundingClientRect(); return [q, b.top, b.bottom, b.right]; }), szer:innerWidth}; }""")
        for q, gora, dol, prawo in w['el']:
            assert gora >= w['g'] - 1 and dol <= w['f'] + 1 and prawo <= w['szer'], f'{q} nie mieści się między nagłówkiem a „Dodaj”: {gora:.0f}–{dol:.0f}, okno {w["g"]:.0f}–{w["f"]:.0f}'
        r.zrzut('dieta-skan-ostrzezenia')
        r.klik('#sheet [data-act="offUse"]')
        expect(page.locator('#sheet .dq-src')).to_contain_text('Dane: Open Food Facts (ODbL)')
        expect(page.locator('#sheet .dq-warn')).to_have_count(0)
        r.klik('#sheet [data-act="closeSheet"]'); ukryte('#sheet-wrap')
    r.krok('Dieta: skan – ostrzeżenie, „niepotwierdzone” i karta Open Food Facts nad „Dodaj” (C3)', dieta_skan_ostrzezenia)

    def zrodla_danych():
        # E4: autorstwo modelu 3D i manekina w Ustawieniach, napis z odnośnikiem przy produkcie z Open Food Facts (tylko dla pobranego przez to urządzenie)
        page.evaluate("() => { sheets.length = 0; openSheet({type:'settings'}); }")
        widoczne('#sheet')
        t = page.locator('#sheet').inner_text()
        for fraza in ('Źródła danych', 'Model mięśni: BodyParts3D, © The Database Center for Life Science, CC BY-SA 2.1 Japan', 'react-native-body-highlighter', 'licencja MIT',
                      'Wspólna baza produktów łączy dane Open Food Facts z poprawkami użytkowników i jest dostępna na tej samej licencji ODbL'):
            assert fraza.lower() in t.lower(), f'w Ustawieniach brak: {fraza}'
        assert 'Dane produktów' not in t, 'stary nagłówek'
        for a in page.locator('#sheet a.src-a').all():
            assert a.get_attribute('target') == '_blank' and 'noopener' in a.get_attribute('rel'), 'odnośnik źródła ma otwierać się w nowej karcie'
        assert page.locator('#sheet a.src-a').count() == 3
        assert page.evaluate("() => document.querySelector('#sheet').scrollWidth <= document.querySelector('#sheet').clientWidth"), 'Ustawienia przewijają się w bok'
        page.evaluate("() => { document.querySelector('#sheet a.src-a').scrollIntoView({block:'center'}); }")
        r.zrzut('ustawienia-zrodla')
        page.evaluate("""() => { sheets.length = 0; renderSheet();
            const mk = (e, o) => { const p = cleanProd({id:e, n:'Skyr naturalny', brand:'Sztuczna Mleczarnia', u:'g', k:63, b:11, w:4, t:0.2, f:0, src:'scan', ean:e, ...o}); SCAN_CACHE.set(e, p); return p; };
            mk('5900000000015', {off:true}); mk('5900000000022', {});
            openDietQty({meal:'sn', pid:'5900000000015'}); }""")
        a = page.locator('#sheet .dq-src a')
        expect(a).to_have_count(1)
        assert a.get_attribute('href') == 'https://world.openfoodfacts.org/product/5900000000015', a.get_attribute('href')
        assert a.get_attribute('target') == '_blank' and 'noopener' in a.get_attribute('rel')
        expect(page.locator('#sheet .dq-src')).to_contain_text('Dane: Open Food Facts (ODbL)')
        assert page.evaluate("() => { const b = document.querySelector('#sheet .dq-src').getBoundingClientRect(), f = document.querySelector('#sheet .sheet-f').getBoundingClientRect(); return b.right <= innerWidth && b.bottom <= f.top && document.querySelector('#sheet').scrollWidth <= document.querySelector('#sheet').clientWidth; }"), 'napis źródła zasłania przycisk albo przewija w bok'
        with page.context.expect_page() as nowa:
            a.click()
        nowa.value.close()
        r.zrzut('dieta-zrodlo-off')
        page.evaluate("() => { sheets.length = 0; renderSheet(); openDietQty({meal:'sn', pid:'5900000000022'}); }")
        assert page.locator('#sheet .dq-src a').count() == 0 and 'Open Food Facts' not in page.locator('#sheet').inner_text(), 'produkt nie z Open Food Facts nie ma napisu ani odnośnika'
        r.klik('#sheet [data-act="closeSheet"]'); ukryte('#sheet-wrap')
    r.krok('Źródła danych: Ustawienia i odnośnik do produktu w Open Food Facts w nowej karcie (E4)', zrodla_danych)

    def dieta_skaner():
        zapytania = []
        notuj = lambda req: zapytania.append(req.url)
        page.on('request', notuj)
        # podmieniamy całe navigator.mediaDevices: w WebKit właściwość dopisana do tego obiektu potrafi zniknąć i wtedy rusza prawdziwy (wiszący) aparat
        page.evaluate("""() => { window.__aparat = 0; const md = {getUserMedia: async () => { window.__aparat++; const c = document.createElement('canvas'); c.width = 640; c.height = 480; c.getContext('2d').fillRect(0, 0, 640, 480);
            return window.__strumien = c.captureStream(5); }}; Object.defineProperty(navigator, 'mediaDevices', {configurable:true, get:() => md}); }""")
        def status(tekst):
            try:
                expect(page.locator('#scan-st')).to_contain_text(tekst, timeout=15000)
            except AssertionError:
                st = page.evaluate("() => ({status:(document.querySelector('#scan-st') || {}).textContent, aparat:window.__aparat, zxing:!!window.ZXing})")
                raise AssertionError(f'skaner: czekałem na „{tekst}”, jest {st}; zapytania: {[u for u in zapytania if "/lib/" in u]}') from None
        zakladka('dieta')
        r.klik('#view .dt-meal [data-act="dietAdd"]'); r.klik('#sheet [data-act="dietScan"]')
        status('Skieruj aparat')
        assert page.evaluate("() => !!window.ZXing && window.__strumien.getTracks()[0].readyState === 'live'"), 'czytnik wczytany, aparat działa'
        obce = [u for u in zapytania if u.startswith('http') and not u.startswith(BASE + '/') and 'openfoodfacts.org' not in u]
        assert not obce and any('/lib/zxing-' in u for u in zapytania), f'czytnik ma iść z własnej strony: {zapytania}'
        r.klik('#sheet [data-act="closeSheet"]'); r.klik('#sheet [data-act="closeSheet"]'); ukryte('#sheet-wrap')
        # zablokowany plik czytnika: aparat wyłączony, zostaje pole na cyfry
        page.route('**/lib/zxing-*', lambda route: route.abort())
        page.evaluate('() => { delete window.ZXing; zxP = null; }')
        r.klik('#view .dt-meal [data-act="dietAdd"]'); r.klik('#sheet [data-act="dietScan"]')
        status('Nie udało się wczytać czytnika')
        assert page.evaluate("() => window.__strumien.getTracks().every(t => t.readyState === 'ended')"), 'strumień aparatu zatrzymany'
        ukryte('#sheet .scan-box'); widoczne('#scan-ean')
        r.zrzut('dieta-skaner-bez-czytnika')
        page.unroute('**/lib/zxing-*'); page.remove_listener('request', notuj)
        page.evaluate('() => { delete navigator.mediaDevices; }')
        page.evaluate('() => { sheets.length = 0; renderSheet(); }'); ukryte('#sheet-wrap')
    r.krok('Dieta: skaner – czytnik kodów z własnej strony; bez niego aparat gaśnie i zostaje pole na cyfry (C4)', dieta_skaner)

    def dieta_wspolna():
        # sztuczna wspólna baza: produkt znajdowany po marce, moje zgłoszenie czekające na sprawdzenie i ekran „Zgłoszenia” właściciela (C5);
        # stan znika po przeładowaniu w kroku przywracania
        page.evaluate("""() => { const e = '5900000000015', g = fixData('w', {u:'g', k:64, b:12.5, w:4.1, t:0.2, f:0});
            if (!FOLDER) FOLDER = {id:'t1', name:'Test'};
            const food = {n:'Skyr naturalny wysokobiałkowy', brand:'Sztuczna Piątnica', u:'g', k:60, b:12, w:4, t:0, f:0, pg:150, po:'1 kubek', q:'skyr naturalny wysokobialkowy', src:'user', at:1, s:['piatnica']};
            const zgl = {ean:e, kind:'w', ...g, at:1};
            const meta = {fromCache:false, hasPendingWrites:false}, snap = (id, d) => ({id, exists:() => !!d, data:() => d, metadata:meta});
            Object.assign(FB, {db:{fake:true}, uid:'u1', doc:(db, ...p) => ({path:p.join('/')}), collection:(db, ...p) => ({path:p.join('/')}), query:(c, ...a) => ({path:c.path, a}),
              where:() => 'slowo', orderBy:() => 0, limit:() => 0, startAt:() => 0, endAt:() => 0,
              getDoc:async r => snap(r.path.split('/').pop(), r.path === 'foods/' + e ? food : r.path === 'reports/' + e + '_w_' + FOLDER.id ? zgl : null),
              getDocs:async q => ({metadata:meta, docs:q.path === 'reports' ? [snap(e + '_w_t2', zgl)] : q.a.includes('slowo') ? [snap(e, food)] : []})});
            localStorage.setItem('dz.userFid', JSON.stringify('u1:' + FOLDER.id)); }""")
        zakladka('dieta'); r.klik('#view .dt-meal [data-act="dietAdd"]')
        page.fill('#dt-q', 'piątnica')
        expect(page.locator('#dt-list')).to_contain_text('Baza wspólna')
        r.klik('#dt-list [data-act="dietPick"][data-id="5900000000015"]')
        expect(page.locator('#sheet .fixcard')).to_contain_text('czeka na sprawdzenie')
        r.zrzut('dieta-poprawka-wspolna')
        r.klik('#sheet [data-act="dqEditProd"]')
        expect(page.locator('#sheet')).to_contain_text('Sprawdzi ją właściciel')
        page.locator('#sheet #dp-rep').scroll_into_view_if_needed()
        widoczne('#sheet #dp-rep')
        assert not page.locator('#sheet #dp-rep').is_checked(), 'pole „Zgłoś poprawkę” domyślnie odznaczone'
        r.zrzut('dieta-poprawka-formularz')
        page.evaluate("() => { sheets.length = 0; FOLDER = {id:OWNER_FID, name:'Admin'}; localStorage.setItem('dz.userFid', JSON.stringify('u1:' + OWNER_FID)); openSheet({type:'settings'}); }")
        r.klik('#sheet [data-act="repOpen"]')
        expect(page.locator('#sheet')).to_contain_text('Zatwierdź')
        expect(page.locator('#sheet')).to_contain_text('kcal: 60 → 64')
        r.zrzut('dieta-zgloszenia')
        page.evaluate('() => { sheets.length = 0; renderSheet(); }'); ukryte('#sheet-wrap')
    r.krok('Dieta: wspólna baza – szukanie po marce, zgłoszenie czekające na sprawdzenie, formularz i ekran „Zgłoszenia” (C5)', dieta_wspolna)

    # ---- D4 (E4-11): trend masy od 3 pomiarów na tydzień, stary pomiar w kalkulatorze ----
    def d4_masa():
        page.evaluate("() => { sheets.length = 0; renderSheet(); const t = dietToday(); DIET.wt = {[t]:80, [shiftKey(t, -7)]:82}; ui.hist = 'treningi'; ui.wtRange = '30'; }")
        zakladka('plany'); zakladka('historia')
        karta = page.locator('#view .wt-card')
        expect(karta.locator('.wt-tr')).to_contain_text('brakuje 2 pomiarów z ostatnich 7 dni i 2 z poprzednich 7 dni')
        assert 'kg/tydz.' not in karta.inner_text(), 'trend z dwóch ważeń'
        karta.scroll_into_view_if_needed(); r.zrzut('masa-bez-trendu')
        page.evaluate("() => { const t = dietToday(); DIET.wt = Object.fromEntries([0, 1, 2, 7, 8, 9].map(n => [shiftKey(t, -n), n < 7 ? 80 : 82])); render(); }")
        expect(karta.locator('.wt-tr')).to_contain_text('Trend: −2,0 kg/tydz.')
        karta.scroll_into_view_if_needed(); r.zrzut('masa-trend')
        page.evaluate("() => { const t = dietToday(); DIET.wt = {[t]:80, [shiftKey(t, -7)]:82}; LS.set(DWK_KEY, true); }")
        zakladka('dieta')
        tydzien = page.locator('#view .dt-wk')
        expect(tydzien).to_contain_text('Waga: zmianę pokażę od 3 pomiarów')
        tydzien.scroll_into_view_if_needed(); r.zrzut('masa-tydzien')
        page.evaluate("() => { DIET.wt = {[shiftKey(dietToday(), -200)]:95}; DIET.prof = null; render(); }")
        r.klik('#view [data-act="dietGoals"]'); r.klik('#sheet [data-act="dietCalc"]')
        expect(page.locator('#dc-kg')).to_have_value('')
        expect(page.locator('#dc-kg-n')).to_contain_text('Ostatni pomiar:')
        expect(page.locator('#dc-kg-n')).to_contain_text('(95,0 kg) – starszy niż 14 dni')
        page.locator('#dc-kg-n').evaluate("e => e.scrollIntoView({block:'center'})"); r.zrzut('masa-kalkulator-stary')
        r.klik('#sheet [data-act="dcSet"][data-v="m"]'); page.fill('#dc-by', '2000'); page.fill('#dc-h', '180')
        r.klik('#sheet [data-act="dcSet"][data-v="1.55"]'); r.klik('#sheet [data-act="dcSet"][data-v="utr"]')
        expect(page.locator('#dc-apply')).to_be_disabled()
        page.fill('#dc-kg', '80'); r.klik('#dc-apply')
        assert page.evaluate('() => [DIET.wt[dietToday()], Object.keys(DIET.wt).length]') == [80, 2], 'aktualna masa jako pomiar na dziś, stary zostaje'
        page.evaluate('() => { sheets.length = 0; renderSheet(); }'); ukryte('#sheet-wrap')
    r.krok('D4 (E4-11): masa ciała – trend od 3 pomiarów w tygodniu, kalkulator pyta o masę przy starym pomiarze', d4_masa)

    def dieta_przywroc():
        page.evaluate('(j) => { localStorage.clear(); for (const [k, v] of Object.entries(JSON.parse(j))) localStorage.setItem(k, v); }', stan_diety['ls'])
        page.reload(wait_until='load')
        zakladka('dieta')
        expect(page.locator('.dt-sum .big')).to_have_text(re.compile(r'^\s*350\s*$'))
    r.krok('Dieta: stan sprzed kroków C2 przywrócony', dieta_przywroc)

    # ---- C1: przywracanie kopii z dietą na koncie w bazie (sztuczny Firebase) ----
    def kopia_dieta_fire():
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        page.evaluate(SZTUCZNY_FIREBASE)
        page.evaluate(r"""() => {
          const mark = v => v && v.__fdel ? 'DEL' : v && typeof v === 'object' && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, mark(x)])) : v;
          window.__zapisy = []; FB.setDoc = (ref, data) => { window.__zapisy.push({path:ref.path, data:mark(data)}); return Promise.resolve(); };
          store.mode = 'fire'; FOLDER = {id:'t1', name:'Test'}; dietLoaded = true; DIET = normalizeDiet(null); DAYS = {}; syncMeals();
          ui.tab = 'historia'; render(); openSheet({type:'settings'});
          const kopia = {app:'dziennik-silowni', v:1, state:{plans:[], custom:[], settings:{...DEF_SETTINGS}}, sessions:[],
            diet:{v:2, goals:{k:2100}, mine:[], wg:2500, sup:{'s-1':{id:'s-1', n:'Kreatyna', d:'5 g', o:1}}},
            dietDays:{[dietToday()]:{meals:{sn:[{id:'e1', pid:null, n:'Z kopii', g:null, k:100, b:1, w:1, t:1, o:1}]}}}};
          document.querySelector('#imp').value = JSON.stringify(kopia);
          ACT.importAsk();
        }""")
        r.klik(page.get_by_role('button', name='Przywróć', exact=True))
        expect(page.locator('#toast')).to_contain_text('Przywrócono dane')
        ukryte('#sheet-wrap')
        page.wait_for_function('() => window.__zapisy.some(z => /\\/data\\/diet$/.test(z.path))')
        w = page.evaluate("() => ({wpisy:Object.values(dayOf(dietToday()).meals).flat().map(e => e.n), dzien:window.__zapisy.filter(z => /\\/diet\\/\\d/.test(z.path)).length, dok:window.__zapisy.find(z => /\\/data\\/diet$/.test(z.path)).data})")
        assert w['wpisy'] == ['Z kopii'], f"dzień diety z kopii nie wrócił: {w['wpisy']}"
        assert w['dzien'] >= 1, 'dzień z kopii nie poszedł do bazy'
        assert w['dok'].get('wg') == 2500 and w['dok'].get('sup', {}).get('s-1', {}).get('n') == 'Kreatyna' and 'tpl' not in w['dok'], f"cel wody i suplementy z kopii w bazie: {w['dok']}"
    r.krok('kopia zapasowa: przywracanie diety na koncie w bazie (sztuczny Firebase)', kopia_dieta_fire, 'kopia-dieta-fire')

    # ---- A6: zapis planów i treningów (sztuczny Firebase) ----
    def zapis_scalanie():
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        page.evaluate(SZTUCZNY_FIREBASE)
        w = page.evaluate(r"""async () => {
          const sleep = ms => new Promise(r => setTimeout(r, ms)), sv = window.__sv, out = {};
          const P = (id, name) => ({id, name, items:[{id:'i-' + id, exId:EX[0].id, mode:'reps', rest:90, restAfter:120, note:'', sets:[{reps:8, kg:40}]}]});
          store.mode = 'fire'; FOLDER = {id:'t1', name:'Test'};
          sv.doc = {v:2, plans:[P('P1', 'Plan A'), P('P2', 'Plan B')], custom:[], settings:{...DEF_SETTINGS}};
          LS.set('dz.state', sv.doc); LS.del('dz.f.t1.zq'); LS.del('dz.f.t1.unsent');
          openFolder(FOLDER); sv.emit(); await sleep(60);
          out.start = S.plans.map(p => p.name);
          // 1. pierwsza zmiana na starym układzie = migracja (transakcja), plany tablicą
          S.plans[0].name = 'Telefon A'; persist(); await sleep(1000); sv.emit(); await sleep(60);
          out.mig = {v:sv.doc.v, full:!!sv.doc.full, p1:sv.doc.pm.P1.name, u2:sv.doc.pm.P2.u, po:sv.doc.po, mirror:sv.doc.plans.map(p => p.name), log:sv.log.slice(), tablica:Array.isArray(S.plans), bezU:S.plans.every(p => !('u' in p))};
          // 2. zapis się nie udaje, w tym czasie drugie urządzenie zmienia INNY plan; zmiana z drugiego urządzenia nie może zginąć (E1-09)
          sv.fail = true; S.plans[0].name = 'Telefon A2'; persist(); await sleep(900);
          out.kolejka = Object.keys(Z.q.p);
          sv.doc.pm.P2 = {...sv.doc.pm.P2, name:'Laptop B', u:Date.now() + 5}; sv.doc.plans = sv.doc.plans.map(p => p.id === 'P2' ? {...p, name:'Laptop B'} : p);
          sv.emit(); await sleep(60);
          out.polaczone = S.plans.map(p => p.name);
          sv.fail = false; clearTimeout(zRetryT); flushFire(); await sleep(200); sv.emit(); await sleep(60);
          out.serwer = [sv.doc.pm.P1.name, sv.doc.pm.P2.name]; out.kolejkaPo = Object.keys(Z.q.p).length;
          // 3. stara karta zapisuje cały dokument w starym układzie (zmienia P1, dodaje P3, nie ma nowych pól)
          sv.doc = {v:2, plans:[{...P('P1', 'A ze starej karty')}, P('P2', 'Laptop B'), P('P3', 'Plan ze starej karty')], custom:[], settings:{...DEF_SETTINGS}};
          sv.emit(); await sleep(1200); sv.emit(); await sleep(100);
          out.stara = {v:sv.doc.v, full:!!sv.doc.full, ids:S.plans.map(p => p.id), p1:byId1(), serwerIds:Object.keys(sv.doc.pm || {}).sort()};
          function byId1(){ const p = S.plans.find(x => x.id === 'P1'); return p && p.name; }
          // 4. trening: zapis się nie udaje → zostaje w historii po odczycie z bazy i jest wysyłany ponownie (E1-10)
          const T = (id, d) => ({id, date:d, dur:60, planId:null, planName:'', dayId:null, dayName:'Trening', ex:[{exId:EX[0].id, name:'x', mode:'reps', sets:[{reps:8, kg:40, done:true}]}]});
          sv.fail = true; await saveSession(T('Tnew1', '2026-11-13T10:00:00.000Z')); await sleep(60);
          out.niewyslane1 = sessUnsent('t1').slice();
          sv.emit(); await sleep(60);
          out.historiaPoOdczycie = SESS.map(x => x.id);
          sv.fail = false; clearTimeout(sessRetryT); sessResend('t1'); await sleep(100);
          out.niewyslane2 = sessUnsent('t1').slice(); out.naSerwerze = Object.keys(sv.sess);
          sv.emit(); await sleep(60); out.historia2 = SESS.map(x => x.id);
          // 5. usunięty trening nie wraca
          sv.fail = true; await saveSession(T('Tdel1', '2026-11-13T11:00:00.000Z')); await sleep(60);
          out.przedUsunieciem = sessUnsent('t1').slice();
          await deleteSession('Tdel1'); sv.emit(); await sleep(60);
          out.poUsunieciu = {lista:sessUnsent('t1').slice(), historia:SESS.map(x => x.id)};
          sv.fail = false; clearTimeout(sessRetryT);
          // 6. zamknięcie karty z niewysłaną zmianą: kolejka i stan z pamięci przeglądarki, po ponownym otwarciu zmiana idzie do bazy
          sv.fail = true; S.plans.find(p => p.id === 'P2').name = 'po zamknięciu'; persist(); await sleep(900);
          out.zapisana = Object.keys(LS.get('dz.f.t1.zq', {q:{p:{}}}).q.p);
          sv.fail = false; clearTimeout(zRetryT); zBusy.free('t1');
          openFolder(FOLDER); sv.emit(); await sleep(500); sv.emit(); await sleep(60);
          out.poOtwarciu = {serwer:sv.doc.pm.P2.name, lokalnie:S.plans.find(p => p.id === 'P2').name};
          out.setDoc = sv.log.filter(x => x === 'SETDOC').length;
          return out;
        }""")
        assert w['start'] == ['Plan A', 'Plan B'], f"stan startowy: {w['start']}"
        m = w['mig']
        assert m['v'] == 3 and m['full'] and m['p1'] == 'Telefon A' and m['u2'] == 0 and m['po'] == ['P1', 'P2'], f'migracja do v3: {m}'
        assert m['mirror'] == ['Telefon A', 'Plan B'] and 'tx' in m['log'], f'lustro starego układu / migracja transakcją: {m}'
        assert m['tablica'] and m['bezU'], f'S.plans ma zostać tablicą bez pola u: {m}'
        assert w['kolejka'] == ['P1'], f"nieudany zapis ma zostać w kolejce: {w['kolejka']}"
        assert w['polaczone'] == ['Telefon A2', 'Laptop B'], f"zmiana planu B z drugiego urządzenia zginęła albo nadpisała lokalną: {w['polaczone']}"
        assert w['serwer'] == ['Telefon A2', 'Laptop B'] and w['kolejkaPo'] == 0, f"po ponowieniu baza ma mieć obie zmiany: {w['serwer']}, kolejka {w['kolejkaPo']}"
        st = w['stara']
        assert st['v'] == 3 and st['full'] and st['ids'] == ['P1', 'P2', 'P3'] and st['p1'] == 'A ze starej karty' and st['serwerIds'] == ['P1', 'P2', 'P3'], f'naprawa po starej karcie: {st}'
        assert w['niewyslane1'] == ['Tnew1'], f"trening po nieudanym zapisie ma być na liście niewysłanych: {w['niewyslane1']}"
        assert 'Tnew1' in w['historiaPoOdczycie'], f"trening niewysłany zniknął z historii po odczycie z bazy (E1-10): {w['historiaPoOdczycie']}"
        assert w['niewyslane2'] == [] and 'Tnew1' in w['naSerwerze'] and 'Tnew1' in w['historia2'], f"ponowna wysyłka treningu: {w['niewyslane2']} {w['naSerwerze']} {w['historia2']}"
        assert w['przedUsunieciem'] == ['Tdel1'] and w['poUsunieciu']['lista'] == [] and 'Tdel1' not in w['poUsunieciu']['historia'], f"usunięty trening wrócił: {w['poUsunieciu']}"
        assert w['zapisana'] == ['P2'], f"kolejka nie zapisała się w pamięci przeglądarki: {w['zapisana']}"
        assert w['poOtwarciu'] == {'serwer':'po zamknięciu', 'lokalnie':'po zamknięciu'}, f"zmiana z zamkniętej karty nie trafiła do bazy: {w['poOtwarciu']}"
        assert w['setDoc'] == 0, f"zapis data/state przez setDoc (bez warunku) – ma być tylko transakcja: {w['setDoc']}"
    r.krok('zapis: scalanie planów, kolejka, nieudany zapis treningu, stara karta (sztuczny Firebase)', zapis_scalanie)

    # ---- A6c: dwie karty, konto zamknięte w trakcie wysyłki, usunięcie konta, dokument nieznanego kształtu, rozmiar (sztuczny Firebase) ----
    def zapis_a6c():
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        page.evaluate(SZTUCZNY_FIREBASE)
        w = page.evaluate(r"""async () => {
          const sleep = ms => new Promise(r => setTimeout(r, ms)), sv = window.__sv, out = {};
          // ===== strażnik A6d: zapis klucza .zq / .state konta do localStorage wolno wykonać tylko wewnątrz ZP.store / ZP.settle / ZP.settleTx (jedno miejsce zapisu); zbieramy naruszenia i sprawdzamy na końcu kroku =====
          const g = {w:0, bledy:[], klucze:/^dz\.f\..+\.(zq|state)$/}, lsSet = LS.set.bind(LS);
          LS.set = (k, v) => { if (g.klucze.test(String(k)) && !g.w) g.bledy.push(String(k) + ' ← ' + (new Error().stack || '').split('\n').slice(2, 5).join(' | ')); return lsSet(k, v); };
          for (const nazwa of ['store', 'settle', 'settleTx']){ const o = ZP[nazwa]; ZP[nazwa] = (...a) => { g.w++; try { return o(...a); } finally { g.w--; } }; }
          const zasiej = (k, v) => { g.w++; try { LS.set(k, v); } finally { g.w--; } };   // przygotowanie danych testu (nie kod aplikacji)
          const P = (id, name, note) => ({id, name, items:[{id:'i-' + id, exId:EX[0].id, mode:'reps', rest:90, restAfter:120, note:note || '', sets:[{reps:8, kg:40}]}]});
          const v3 = (plans, extra) => ({v:3, full:1, pm:Object.fromEntries(plans.map(p => [p.id, {...p, u:1}])), po:plans.map(p => p.id), pos:0, cm:{}, co:[], cos:0, pt:{}, ct:{}, settings:{...DEF_SETTINGS}, plans, custom:[], ...(extra || {})});
          const kq = id => Object.keys((LS.get(ZP.zKey(id), {q:{p:{}}}).q || {p:{}}).p).sort();
          const kst = id => (LS.get(ZP.stateKey(id), {plans:[]}).plans || []).map(p => p.name);
          // ===== dwie karty tej samej przeglądarki (A = ta strona, B = druga karta, ten sam kod ZP.store co w persist) =====
          store.mode = 'fire'; FOLDER = {id:'t2', name:'Dwie'};
          sv.doc = v3([P('P1', 'Plan A'), P('P2', 'Plan B')]);
          zasiej('dz.f.t2.state', {v:2, plans:[P('P1', 'Plan A'), P('P2', 'Plan B')], custom:[], settings:{...DEF_SETTINGS}}); LS.del('dz.f.t2.zq');
          openFolder(FOLDER); sv.emit(); await sleep(80);
          const B = {S:LS.get(ZP.stateKey('t2'), null), z:ZP.fixZ(LS.get(ZP.zKey('t2'), null))}; B.last = ZP.snap(B.S);   // druga karta otwarta na tym samym stanie
          sv.fail = true;                                                                                                  // zapisy do bazy nie idą: wpisy zostają w kolejce
          B.S.plans.find(p => p.id === 'P2').name = 'B: edycja P2'; B.last = ZP.diff(B.last, B.S, B.z.q, Date.now() + 5, B.z.kn); ZP.store(LS, 't2', B.z, B.z, B.S);
          S.plans.find(p => p.id === 'P1').name = 'A: edycja P1'; persist();   // A zapisuje OSTATNIA: nie może nadpisać stanu drugiej karty
          out.poZapisach = {kolejka:kq('t2'), stan:kst('t2')};
          sv.emit(); await sleep(80);                                                                                       // ścieżka odczytu z bazy (handler w openFolder) u karty A
          out.poOdczycie = {kolejka:kq('t2'), stan:kst('t2')};
          sv.fail = false; clearTimeout(zRetryT); zRetryN = 0; zBusy.free('t2'); flushFire(); await sleep(300);   // transakcja karty A (bez migawki po błędzie: czyta dokument sama)
          out.poTx = {kolejka:kq('t2'), stan:kst('t2'), serwer:[sv.doc.pm.P1.name, sv.doc.pm.P2.name]};
          openFolder(FOLDER); sv.emit(); await sleep(700); sv.emit(); await sleep(80);                                     // odświeżenie strony: kolejka i stan z localStorage
          out.poOdswiezeniu = {kolejka:kq('t2'), serwer:[sv.doc.pm.P1.name, sv.doc.pm.P2.name], lokalnie:S.plans.map(p => p.name)};
          // ===== konto zamknięte i otwarte od nowa w trakcie wysyłki: stare Z nie nadpisuje zapisanej kolejki nowego (Z === z) =====
          sv.delay = 250; S.plans.find(p => p.id === 'P1').name = 'A: druga edycja'; persist(); clearTimeout(store.t);
          zBusy.free('t2'); flushFire(); await sleep(40);
          openFolder(FOLDER); sv.emit();                                                                                   // nowe Z, wysyłka starego jeszcze trwa
          await sleep(310);                                                                                                // stara wysyłka skończona, nowa jeszcze w drodze
          out.staleW = kq('t2');
          await sleep(500); out.staleKoniec = kq('t2'); sv.delay = 5;
          // ===== dokument nieznanego kształtu (bez plans i pm): plany lokalne zostają, komunikat, po kolejnym odczycie migracja rusza =====
          FOLDER = {id:'t4', name:'Nieznany'}; sv.doc = {settings:{restSet:45}};
          zasiej('dz.f.t4.state', {v:2, plans:[P('P1', 'lokalny A'), P('P2', 'lokalny B')], custom:[], settings:{...DEF_SETTINGS}}); LS.del('dz.f.t4.zq');
          openFolder(FOLDER); S.plans[0].name = 'zmiana czeka'; persist(); sv.emit(); await sleep(80);
          out.holdPlany = S.plans.map(p => p.name); out.holdToast = document.querySelector('#toast').textContent; out.holdKolejka = kq('t4');
          await sleep(900); out.holdSerwer = JSON.stringify(sv.doc);
          sv.doc = {v:2, plans:[P('P1', 'lokalny A'), P('P2', 'lokalny B')], custom:[], settings:{...DEF_SETTINGS}}; sv.emit(); await sleep(1300); sv.emit(); await sleep(80);
          out.holdPo = {v:sv.doc.v, p1:sv.doc.pm && sv.doc.pm.P1.name, p2:sv.doc.pm && sv.doc.pm.P2.name, plany:S.plans.map(p => p.name)};
          // ===== rozmiar przy zwykłym zapisie: dokument blisko limitu ostrzega =====
          FOLDER = {id:'t5', name:'Duże'}; sv.doc = v3([P('P1', 'duży', 'x'.repeat(951000)), P('P2', 'mały')]);
          zasiej('dz.f.t5.state', {v:2, plans:[P('P1', 'duży', 'x'.repeat(951000)), P('P2', 'mały')], custom:[], settings:{...DEF_SETTINGS}}); LS.del('dz.f.t5.zq');
          openFolder(FOLDER); sv.emit(); await sleep(80);
          const toasty = [], toastOrg = toast; toast = m => { toasty.push(m); toastOrg(m); };                              // toasty zasłaniają się nawzajem: zbieramy wszystkie
          S.plans.find(p => p.id === 'P2').name = 'mały zmieniony'; persist(); await sleep(900);
          toast = toastOrg; out.rozmiarToast = toasty.join(' | ');
          // ===== usunięcie konta czyści jego kolejkę i listę niewysłanych treningów, cudze klucze zostają =====
          for (const id of ['t3', 't6']){ zasiej('dz.f.' + id + '.zq', {q:{p:{P1:5}}}); LS.set('dz.f.' + id + '.unsent', ['T1']); zasiej('dz.f.' + id + '.state', {plans:[]}); }
          FOLDER = {id:'t3', name:'Trzy'}; openFolder(FOLDER);
          await ACT.folderDeleteGo({id:'t3', name:'Trzy'});
          const has = k => localStorage.getItem(k) !== null;
          out.usuniete = {zq:has('dz.f.t3.zq'), unsent:has('dz.f.t3.unsent'), state:has('dz.f.t3.state'), cudzeZq:has('dz.f.t6.zq'), cudzeUnsent:has('dz.f.t6.unsent')};
          // strażnik musi działać: zapis klucza .state wprost, poza ZP.store, zostaje wykryty (probe kasujemy z listy i z pamięci)
          const przed = g.bledy.length; LS.set('dz.f.sonda.state', {}); out.straznikDziala = g.bledy.length === przed + 1; g.bledy.splice(przed); localStorage.removeItem('dz.f.sonda.state');
          out.straznik = g.bledy; out.setDoc = sv.log.filter(x => x === 'SETDOC').length;
          return out;
        }""")
        assert w['straznikDziala'], 'strażnik zapisu (.zq/.state poza ZP.store/ZP.settle) nie wykrył zapisu próbnego'
        assert w['straznik'] == [], f"zapis klucza .zq/.state do localStorage poza ZP.store / ZP.settle: {w['straznik']}"
        assert w['poZapisach'] == {'kolejka':['P1', 'P2'], 'stan':['A: edycja P1', 'B: edycja P2']}, f"zapisy dwóch kart (kolejka i stan): {w['poZapisach']}"
        assert w['poOdczycie'] == {'kolejka':['P1', 'P2'], 'stan':['A: edycja P1', 'B: edycja P2']}, f"odczyt z bazy u karty A nadpisał kolejkę albo stan drugiej karty: {w['poOdczycie']}"
        assert w['poTx']['kolejka'] == ['P2'] and w['poTx']['stan'] == ['A: edycja P1', 'B: edycja P2'] and w['poTx']['serwer'] == ['A: edycja P1', 'Plan B'], f"transakcja karty A (wpis drugiej karty zostaje w kolejce i w stanie): {w['poTx']}"
        assert w['poOdswiezeniu']['serwer'] == ['A: edycja P1', 'B: edycja P2'] and w['poOdswiezeniu']['lokalnie'] == ['A: edycja P1', 'B: edycja P2'] and w['poOdswiezeniu']['kolejka'] == [], f"po odświeżeniu zmiana drugiej karty ma trafić do bazy: {w['poOdswiezeniu']}"
        assert 'P1' in w['staleW'], f"stare Z (konto otwarte od nowa w trakcie wysyłki) zdjęło wpis z zapisanej kolejki nowego Z: {w['staleW']}"
        assert w['staleKoniec'] == [], f"po wysyłce nowego Z kolejka ma być pusta: {w['staleKoniec']}"
        assert w['holdPlany'] == ['zmiana czeka', 'lokalny B'], f"plany lokalne zniknęły z widoku przy nieznanym kształcie dokumentu: {w['holdPlany']}"
        assert 'nieznany układ' in w['holdToast'], f"brak komunikatu o wstrzymanej migracji: {w['holdToast']}"
        assert w['holdKolejka'] == ['P1'] and json.loads(w['holdSerwer']) == {'settings':{'restSet':45}}, f"dokument nieznanego kształtu ma zostać nietknięty, zmiana w kolejce: {w['holdKolejka']} {w['holdSerwer']}"
        assert w['holdPo']['v'] == 3 and w['holdPo']['p1'] == 'zmiana czeka' and w['holdPo']['plany'] == ['zmiana czeka', 'lokalny B'], f"po kolejnym odczycie migracja ma ruszyć: {w['holdPo']}"
        assert 'limitu rozmiaru' in w['rozmiarToast'], f"brak ostrzeżenia o rozmiarze przy zwykłym zapisie: {w['rozmiarToast']}"
        assert w['usuniete'] == {'zq':False, 'unsent':False, 'state':False, 'cudzeZq':True, 'cudzeUnsent':True}, f"usunięcie konta: {w['usuniete']}"
        assert w['setDoc'] == 0, f"zapis data/state przez setDoc (bez warunku) – ma być tylko transakcja: {w['setDoc']}"
    r.krok('zapis: dwie karty, konto zamknięte w trakcie wysyłki, nieznany kształt dokumentu, rozmiar, usunięcie konta (sztuczny Firebase)', zapis_a6c)

    # ---- A6f: zapis kolejki transakcją (tylko nowsze niż w bazie), bez sieci nic nie wysyła, konflikt = ponowienie (sztuczny Firebase) ----
    def zapis_a6f():
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        page.evaluate(SZTUCZNY_FIREBASE)
        w = page.evaluate(r"""async () => {
          const sleep = ms => new Promise(r => setTimeout(r, ms)), sv = window.__sv, out = {};
          const P = (id, name) => ({id, name, items:[{id:'i-' + id, exId:EX[0].id, mode:'reps', rest:90, restAfter:120, note:'', sets:[{reps:8, kg:40}]}]});
          const plans = [P('P1', 'Plan A'), P('P2', 'Plan B')];
          let online = true; Object.defineProperty(navigator, 'onLine', {configurable:true, get:() => online});
          const toasty = [], toastOrg = toast; toast = m => { toasty.push(m); toastOrg(m); };
          const nazwa = id => S.plans.find(p => p.id === id).name, kq = () => Object.keys(LS.get(ZP.zKey('t7'), {q:{p:{}}}).q.p).sort();
          store.mode = 'fire'; FOLDER = {id:'t7', name:'A6f'};
          sv.doc = {v:3, full:1, pm:Object.fromEntries(plans.map(p => [p.id, {...p, u:1}])), po:['P1', 'P2'], pos:0, cm:{}, co:[], cos:0, pt:{}, ct:{}, settings:{...DEF_SETTINGS}, plans, custom:[]};
          LS.set('dz.f.t7.state', {v:2, plans, custom:[], settings:{...DEF_SETTINGS}}); LS.del('dz.f.t7.zq');
          openFolder(FOLDER); sv.emit(); await sleep(80); sv.log.length = 0;
          // 1. zwykła zmiana: transakcja z mergeFields (+ transakcja lustra), żadnego setDoc
          S.plans[0].name = 'A: edycja'; persist(); await sleep(900); sv.emit(); await sleep(60);
          out.zwykla = {log:sv.log.slice(), p1:sv.doc.pm.P1.name, p2u:sv.doc.pm.P2.u, kolejka:kq(), lustro:sv.doc.plans.map(p => p.name)};
          // 2. bez sieci: nic nie trafia do bazy (ani teraz, ani „później z SDK”), kolejka w localStorage; po powrocie sieci jeden zapis
          sv.log.length = 0; online = false;
          S.plans[1].name = 'B: offline'; persist(); await sleep(900);
          out.offline = {log:sv.log.slice(), p2:sv.doc.pm.P2.name, kolejka:kq()};
          online = true; window.dispatchEvent(new Event('online')); await sleep(300); sv.emit(); await sleep(60);
          out.poPowrocie = {log:sv.log.slice(), p2:sv.doc.pm.P2.name, kolejka:kq(), lokalnie:nazwa('P2')};
          // 3. przebieg 42: karta bez świeżej migawki ma STARSZĄ zmianę niż baza – transakcja jej nie zapisuje, migawka daje wersję z bazy
          sv.log.length = 0; online = false;
          S.plans[0].name = 'A: starsza lokalna'; persist(); await sleep(700);
          sv.doc.pm.P1 = {...sv.doc.pm.P1, name:'inne urządzenie: nowsza', u:Date.now() + 60000};   // inne urządzenie zapisało później (nasłuch tej karty jeszcze o tym nie wie)
          online = true; window.dispatchEvent(new Event('online')); await sleep(300);
          out.starsza = {log:sv.log.slice(), p1:sv.doc.pm.P1.name, kolejka:kq(), toast:toasty.some(t => /była nowsza/.test(t))};
          sv.emit(); await sleep(60); out.starsza.lokalnie = nazwa('P1');
          // 4. konflikt: dokument zmienia się między odczytem a zatwierdzeniem – SDK powtarza funkcję na świeżym dokumencie, nowsza zmiana z bazy wygrywa
          sv.log.length = 0;
          S.plans[1].name = 'B: ta karta'; persist();
          sv.konflikt = () => { sv.doc.pm.P2 = {...sv.doc.pm.P2, name:'B: konflikt (nowszy)', u:Date.now() + 120000}; };
          await sleep(900); sv.emit(); await sleep(60);
          out.konflikt = {log:sv.log.slice(), p2:sv.doc.pm.P2.name, kolejka:kq(), lokalnie:nazwa('P2')};
          // 5. konto przełączone W TRAKCIE transakcji, SDK ją powtarza (konflikt): zapis liczy się ze stanu i kolejki z chwili wysyłki, nie ze stanu nowego konta
          sv.log.length = 0; sv.delay = 150; const rest7 = S.settings.restSet === 45 ? 50 : 45;
          S.settings.restSet = rest7; persist(); clearTimeout(store.t); flushFire(); await sleep(20);
          sv.konflikt = () => { sv.doc.pm.P1 = {...sv.doc.pm.P1, u:sv.doc.pm.P1.u + 1}; };          // wymusza ponowienie funkcji transakcji
          LS.set('dz.f.t8.state', {v:2, plans:[P('X1', 'inne konto')], custom:[], settings:{...DEF_SETTINGS, restSet:15}}); LS.del('dz.f.t8.zq');
          FOLDER = {id:'t8', name:'Inne'}; openFolder(FOLDER);                                          // nowe konto: inne S i Z (bez migawki)
          await sleep(500); sv.delay = 5;
          out.przelaczenie = {log:sv.log.slice(), rest:sv.doc.settings.restSet, oczekiwane:rest7, planyT8wBazie:Object.keys(sv.doc.pm).filter(id => id === 'X1')};
          toast = toastOrg; delete navigator.onLine;
          out.setDoc = sv.log.filter(x => x === 'SETDOC').length;
          return out;
        }""")
        z = w['zwykla']
        assert z['p1'] == 'A: edycja' and z['p2u'] == 1 and z['kolejka'] == [] and z['lustro'] == ['A: edycja', 'Plan B'], f'zwykły zapis transakcją: {z}'
        assert z['log'][:1] == ['tx:mf'] and 'SETDOC' not in z['log'], f'zapis ma iść transakcją z mergeFields, nie setDoc: {z["log"]}'
        o = w['offline']
        assert o['log'] == [] and o['p2'] == 'Plan B' and o['kolejka'] == ['P2'], f'bez sieci nic nie może trafić do bazy, kolejka w localStorage: {o}'
        p = w['poPowrocie']
        assert p['log'].count('tx:mf') == 1 and p['p2'] == 'B: offline' and p['kolejka'] == [] and p['lokalnie'] == 'B: offline', f'po powrocie sieci jeden zapis: {p}'
        s_ = w['starsza']
        assert s_['p1'] == 'inne urządzenie: nowsza' and 'tx:mf' not in s_['log'] and s_['kolejka'] == [], f'starsza zmiana nie może nadpisać nowszej w bazie: {s_}'
        assert s_['toast'] and s_['lokalnie'] == 'inne urządzenie: nowsza', f'komunikat i wersja z bazy po migawce: {s_}'
        k = w['konflikt']
        assert 'tx-retry' in k['log'] and k['p2'] == 'B: konflikt (nowszy)' and k['kolejka'] == [] and k['lokalnie'] == 'B: konflikt (nowszy)', f'konflikt w transakcji: {k}'
        pk = w['przelaczenie']
        assert 'tx-retry' in pk['log'] and pk['rest'] == pk['oczekiwane'] and pk['planyT8wBazie'] == [], f'ponowiona transakcja po przełączeniu konta zapisała stan innego konta: {pk}'
        assert w['setDoc'] == 0, f"zapis data/state przez setDoc: {w['setDoc']}"
    r.krok('zapis: transakcja (tylko nowsze niż w bazie), bez sieci nic, konflikt (sztuczny Firebase, A6f)', zapis_a6f)

    # ---- A6g: zawieszona transakcja nie blokuje synchronizacji (limit czasu ZTX_MS), spóźniony wynik nie zwalnia blokady nowszej transakcji ----
    def zapis_a6g_limit():
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        page.evaluate(SZTUCZNY_FIREBASE)
        w = page.evaluate(r"""async () => {
          const sleep = ms => new Promise(r => setTimeout(r, ms)), sv = window.__sv, out = {};
          const P = (id, name) => ({id, name, items:[{id:'i-' + id, exId:EX[0].id, mode:'reps', rest:90, restAfter:120, note:'', sets:[{reps:8, kg:40}]}]});
          const plans = [P('P1', 'Plan A'), P('P2', 'Plan B')];
          const toasty = [], toastOrg = toast; toast = m => { toasty.push(m); toastOrg(m); };
          const kq = () => Object.keys(LS.get(ZP.zKey('t9'), {q:{p:{}}}).q.p).sort(), wolna = () => { const ok = zBusy.take('t9'); if (ok) zBusy.free('t9'); return ok; };
          store.mode = 'fire'; FOLDER = {id:'t9', name:'A6g'}; ZTX_MS = 300;
          sv.doc = {v:3, full:1, pm:Object.fromEntries(plans.map(p => [p.id, {...p, u:1}])), po:['P1', 'P2'], pos:0, cm:{}, co:[], cos:0, pt:{}, ct:{}, settings:{...DEF_SETTINGS}, plans, custom:[]};
          LS.set('dz.f.t9.state', {v:2, plans, custom:[], settings:{...DEF_SETTINGS}}); LS.del('dz.f.t9.zq');
          openFolder(FOLDER); sv.emit(); await sleep(80); sv.log.length = 0;
          // 1. transakcja wisi: po limicie czasu blokada wolna, zmiana czeka w kolejce localStorage, w bazie nic, komunikat
          sv.zawies = true; S.plans[0].name = 'A: po zawieszeniu'; persist(); clearTimeout(store.t); flushFire(); await sleep(100);
          out.wTrakcie = {wolna:wolna(), kolejka:kq()};
          await sleep(350); clearTimeout(zRetryT);
          out.poLimicie = {wolna:wolna(), kolejka:kq(), p1:sv.doc.pm.P1.name, toast:toasty.some(t => /Nie udało się zapisać/.test(t)), wiszace:sv.wstrzymane.length};
          // 2. następne wyzwolenie (tu: kolejna zmiana) – nowa transakcja też wisi; spóźniona PIERWSZA kończy się w jej trakcie i nie zwalnia jej blokady
          S.plans[1].name = 'B: druga'; persist(); clearTimeout(store.t); flushFire(); await sleep(30);
          if (sv.wstrzymane.length !== 2){ sv.zawies = false; sv.wstrzymane.splice(0).forEach(f => f()); toast = toastOrg; ZTX_MS = 20000; return out; }   // blokada nie zwolniona: asercje niżej to pokażą
          const [pierwsza, druga] = sv.wstrzymane.splice(0); sv.zawies = false;
          pierwsza(); await sleep(60);
          out.spozniona = {wolna:wolna(), p1:sv.doc.pm.P1.name, kolejka:kq()};
          druga(); await sleep(80); sv.emit(); await sleep(60);
          out.koniec = {wolna:wolna(), p1:sv.doc.pm.P1.name, p2:sv.doc.pm.P2.name, kolejka:kq(), lokalnie:S.plans.map(p => p.name)};
          // 3. bez zawieszenia wszystko jak zwykle
          sv.log.length = 0; S.plans[0].name = 'A: zwykły'; persist(); await sleep(900); sv.emit(); await sleep(60);
          out.zwykly = {p1:sv.doc.pm.P1.name, kolejka:kq(), log:sv.log.slice()};
          toast = toastOrg; ZTX_MS = 20000; clearTimeout(zRetryT);
          return out;
        }""")
        t = w['wTrakcie']
        assert t['wolna'] is False and t['kolejka'] == ['P1'], f'w trakcie transakcji blokada zajęta, zmiana w kolejce: {t}'
        p = w['poLimicie']
        assert p['wolna'] is True and p['kolejka'] == ['P1'] and p['p1'] == 'Plan A' and p['toast'] and p['wiszace'] == 1, f'po limicie czasu blokada ma być wolna, zmiana w kolejce localStorage: {p}'
        s_ = w['spozniona']
        assert s_['wolna'] is False and s_['p1'] == 'A: po zawieszeniu', f'spóźniona transakcja zapisuje, ale nie zwalnia blokady nowszej: {s_}'
        k = w['koniec']
        assert k['wolna'] is True and k['p1'] == 'A: po zawieszeniu' and k['p2'] == 'B: druga' and k['kolejka'] == [] and k['lokalnie'] == ['A: po zawieszeniu', 'B: druga'], f'po obu transakcjach: {k}'
        z = w['zwykly']
        assert z['p1'] == 'A: zwykły' and z['kolejka'] == [] and 'tx:mf' in z['log'], f'zwykły zapis po wszystkim: {z}'
    r.krok('zapis: zawieszona transakcja – limit czasu, spóźniony wynik (sztuczny Firebase, A6g)', zapis_a6g_limit)

    # ---- B1: pola kg / powtórzeń w serii i zapis treningu do planu (E2-01, E2-02, E2-03, E2-09, E3-02) ----
    def nowy_trening(plan, start=True):
        """Czysta strona, jeden plan `plan` = lista ćwiczeń [{'sets': [(powt, kg), ...], 'mode': 'reps'|'time'}], start treningu."""
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        page.reload(wait_until='load')
        page.evaluate("""(items) => {
          S.plans = [{id:'PT', name:'Plan B1', items:items.map((it, n) => ({id:'it' + n, exId:EX[n].id, mode:it.mode || 'reps', rest:60, restAfter:90, note:'',
            sets:it.sets.map(([r, k]) => it.mode === 'time' ? {sec:r, kg:k} : {reps:r, kg:k})}))}];
          render(); if (%s) startWorkoutFrom(S.plans[0]);
        }""" % ('true' if start else 'false'), plan)
        if start:
            expect(page.locator('#workout .wex').first).to_be_visible()

    def pole(j, f='kg', root='#workout'):
        return page.locator(f'{root} input[data-bind="wset"][data-j="{j}"][data-f="{f}"]')

    def wyjdz(neutralny='#workout .srow.head span'):
        """Wyjście z pola: stuknięcie obok, a gdy pole nadal ma fokus (iOS/WebKit nie zdejmuje fokusu przy stuknięciu w tekst), blur jak przycisk „Gotowe”."""
        r.klik(neutralny)
        page.evaluate("() => { const a = document.activeElement; if (a && a.tagName === 'INPUT') a.blur(); }")

    def stuknij_obok():
        wyjdz()

    def serie(f):
        return page.evaluate("(f) => ACTIVE.ex[0].sets.map(s => s[f])", f)

    def wartosci(j_od, f='kg'):
        return [pole(j, f).input_value() for j in range(j_od)]

    def b1_stuknij_i_wyjdz():
        # E2-01: samo stuknięcie w pole i wyjście niczego nie zmienia; wpisana wartość kopiuje się tylko do serii o tej samej wartości
        nowy_trening([{'sets': [(12, 60), (10, 70), (8, 80)]}])
        for f in ('kg', 'reps'):
            r.klik(pole(0, f)); expect(pole(0, f)).to_be_focused()
            stuknij_obok(); expect(pole(0, f)).not_to_be_focused()
        assert serie('kg') == [60, 70, 80] and serie('reps') == [12, 10, 8], f'stuknięcie i wyjście zmieniło serie: {serie("kg")} {serie("reps")}'
        assert wartosci(3, 'kg') == ['60', '70', '80'] and wartosci(3, 'reps') == ['12', '10', '8'], 'pola po wyjściu bez wpisania'
        r.klik(pole(0, 'kg')); page.keyboard.type('65'); stuknij_obok()
        assert serie('kg') == [65, 65, 65], f'plan 60/70/80, wpisane 65 w serii 1: zmienia się wszystko niżej: {serie("kg")}'
        assert wartosci(3, 'kg') == ['65', '65', '65'], 'pola po wpisaniu 65'
        r.klik(pole(1, 'kg')); page.keyboard.type('75'); stuknij_obok()
        assert serie('kg') == [65, 75, 75] and wartosci(3, 'kg') == ['65', '75', '75'], f'zmiana w serii 2 zmienia serię 3, ale nie serię 1: {serie("kg")}'
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60)]}])
        r.klik(pole(0, 'kg')); page.keyboard.type('62,5'); stuknij_obok()
        assert serie('kg') == [62.5] * 3 and wartosci(3, 'kg') == ['62,5'] * 3, f'plan 60/60/60, wpisane 62,5: {serie("kg")} {wartosci(3, "kg")}'
        # odhaczona seria nigdy się nie zmienia
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60)]}])
        r.klik('#workout .chk[data-j="1"][data-act="toggleSet"]'); expect(page.locator('#workout .chk[data-j="1"][aria-pressed="true"]')).to_have_count(1)
        r.klik(pole(0, 'kg')); page.keyboard.type('62,5'); stuknij_obok()
        assert serie('kg') == [62.5, 60, 62.5], f'odhaczona seria 2 ma zostać 60: {serie("kg")}'
    r.krok('pola serii: stuknięcie i wyjście nic nie zmienia, zmiana w serii zmienia wszystkie niżej, nie te wyżej (E2-01)', b1_stuknij_i_wyjdz, 'pola-e2-01')

    def b1_kasowanie():
        # E2-03 (trening): Backspace w opróżnionym polu zostawia puste pole; stuknięcie bez klawisza przywraca starą wartość
        nowy_trening([{'sets': [(10, 10), (10, 10), (10, 10)]}])
        r.klik(pole(0, 'kg')); page.keyboard.press('Backspace'); stuknij_obok()
        assert serie('kg')[0] is None and pole(0, 'kg').input_value() == '', f'skasowany ciężar ma zostać pusty: {serie("kg")} {pole(0, "kg").input_value()!r}'
        assert serie('kg') == [None] * 3, f'puste pole kopiuje się w dół jak wpisana wartość (serie z tą samą wartością): {serie("kg")}'
        r.klik(pole(0, 'kg')); stuknij_obok()
        assert serie('kg')[0] is None and pole(0, 'kg').input_value() == '', 'puste pole po ponownym stuknięciu i wyjściu ma zostać puste'
        nowy_trening([{'sets': [(10, 10), (10, 25), (10, 30)]}])
        r.klik(pole(1, 'kg')); stuknij_obok()
        assert serie('kg') == [10, 25, 30] and wartosci(3, 'kg') == ['10', '25', '30'], 'stuknięcie bez klawisza ma przywrócić wartość'
        r.klik(pole(1, 'kg')); page.keyboard.type('0'); stuknij_obok()
        assert serie('kg') == [10, None, None], f'0 kg = puste pole (masa ciała), idzie w dół jak każda zmiana: {serie("kg")}'
        r.klik(pole(1, 'reps')); page.keyboard.press('Backspace'); stuknij_obok()
        assert serie('reps')[1] is None and pole(1, 'reps').input_value() == '', f'skasowane powtórzenia zostają puste: {serie("reps")}'
        # Backspace w polu z wpisaną cyfrą (zdarzenie input) też daje puste pole
        r.klik(pole(2, 'kg')); page.keyboard.type('7'); page.keyboard.press('Backspace'); stuknij_obok()
        assert serie('kg')[2] is None and pole(2, 'kg').input_value() == '', f'wpisz i skasuj: {serie("kg")}'
    r.krok('pola serii: skasowanie ciężaru i powtórzeń zostawia puste pole, 0 kg = puste, stuknięcie bez klawisza przywraca (trening, E2-03)', b1_kasowanie, 'pola-e2-03-trening')

    def b1_kasowanie_plan_i_edycja():
        # E2-03 w edytorze planu i w edycji zapisanego treningu
        nowy_trening([{'sets': [(8, 10), (8, 10), (8, 10)]}], start=False)
        zakladka('plany'); r.klik('[data-act="editPlan"]'); r.klik('[data-act="toggleItem"]')
        kg = lambda j: page.locator(f'#view input[data-bind="pset"][data-i="{j}"][data-f="kg"]')
        expect(kg(0)).to_have_value('10')
        r.klik(kg(0)); expect(kg(0)).to_be_focused(); wyjdz('#view .prow.head span'); expect(kg(0)).to_have_value('10')
        assert page.evaluate('() => S.plans[0].items[0].sets.map(s => s.kg)') == [10, 10, 10], 'plan: stuknięcie bez klawisza nie zmienia ciężaru'
        page.evaluate("() => { window.__ps = []; if (!window.__psw){ window.__psw = 1; const fd = fillDown; window.fillDown = (n, j, f, v, put, inp, can) => { window.__ps.push(['fillDown', n, j, f, v === null ? 'null' : typeof v + ':' + v, [0, 1, 2].map(k => can ? can(k) : 'nocan').join()]); return fd(n, j, f, v, put, inp, can); }; const o = BIND.pset; window.__src = o.toString().replace(/\\s+/g, ' '); BIND.pset = (t, e) => { const pre = JSON.stringify(S.plans[0].items[0].sets.map(q => [q.kg, q.warm])) + String(isWarm(S.plans[0].items[0].sets[+t.dataset.i])) + String(window.fillDown === fillDown); window.__pre = pre; let r0; try { r0 = o(t, e); } catch (x) { window.__ps.push(['WYJATEK', String(x && x.message), String(x && x.stack).slice(0, 300)]); } window.__ps.push([t.dataset.i, t.dataset.f, t.value, e && e.type, JSON.stringify(S.plans[0].items[0].sets.map(s => s.kg))]); return r0; }; } }")
        r.klik(kg(0)); page.keyboard.press('Backspace'); wyjdz('#view .prow.head span')
        _kgp = page.evaluate('() => S.plans[0].items[0].sets.map(s => s.kg)')
        assert _kgp == [None, None, None] and kg(0).input_value() == '' and kg(2).input_value() == '', 'PL ' + str(_kgp) + ' ' + str(page.evaluate('() => window.__ps.length')) + ' pre=' + page.evaluate('() => window.__pre') + ' ' + page.evaluate('() => window.__src').replace(' ', '')[420:700]
        # edycja zapisanego treningu
        page.evaluate("""() => { SESS = [{id:'sB1', date:new Date(Date.now() - 3600e3).toISOString(), dur:1800, planId:'PT', planName:'Plan B1', dayId:'PT', dayName:'Plan B1',
          ex:[{exId:EX[0].id, name:EX[0].name, mode:'reps', sets:[{reps:8, kg:10}, {reps:8, kg:10}]}]}]; render(); }""")
        zakladka('historia'); r.klik('[data-act="hist"][data-v="treningi"]'); r.klik('[data-act="sessOpen"]'); r.klik('[data-act="sedOpen"]')
        sed = lambda j, f: page.locator(f'#sheet input[data-bind="sedSet"][data-i="0"][data-j="{j}"][data-f="{f}"]')
        expect(sed(0, 'kg')).to_have_value('10')
        r.klik(sed(0, 'kg')); wyjdz('#sheet .sed-row.head'); expect(sed(0, 'kg')).to_have_value('10')
        assert page.evaluate('() => topSheet().edit.ex[0].sets.map(s => s.kg)') == [10, 10], 'edycja treningu: stuknięcie bez klawisza nie zmienia ciężaru'
        r.klik(sed(0, 'kg')); page.keyboard.press('Backspace'); wyjdz('#sheet .sed-row.head')
        assert page.evaluate('() => topSheet().edit.ex[0].sets.map(s => s.kg)') == [None, None] and sed(0, 'kg').input_value() == '' and sed(1, 'kg').input_value() == '', 'edycja treningu: skasowany ciężar ma zostać pusty i pójść w dół'
        r.klik(sed(1, 'reps')); page.keyboard.type('8,5'); wyjdz('#sheet .sed-row.head')
        assert page.evaluate('() => topSheet().edit.ex[0].sets.map(s => s.reps)') == [8, 9] and sed(1, 'reps').input_value() == '9', 'edycja treningu: powtórzenia do całości'
        r.klik('[data-act="sedSave"]')
        assert page.evaluate('() => SESS[0].ex[0].sets.map(s => [s.reps, s.kg ?? null])') == [[8, None], [9, None]], 'zapis edycji treningu: pusty ciężar zostaje pusty'
    r.krok('pola serii: skasowanie ciężaru w planie i w edycji zapisanego treningu (E2-03)', b1_kasowanie_plan_i_edycja, 'pola-e2-03-plan-edycja')

    def b1_w_dol_plan_i_edycja():
        # zmiana w serii idzie do wszystkich niżej (nie do wyższych) także w edytorze planu i w edycji zapisanego treningu
        nowy_trening([{'sets': [(10, 60), (10, 70), (10, 80)]}], start=False)
        zakladka('plany'); r.klik('[data-act="editPlan"]'); r.klik('[data-act="toggleItem"]')
        pf = lambda j, f='kg': page.locator(f'#view input[data-bind="pset"][data-i="{j}"][data-f="{f}"]')
        r.klik(pf(0)); page.keyboard.type('65'); wyjdz('#view .prow.head span')
        assert page.evaluate('() => S.plans[0].items[0].sets.map(s => s.kg)') == [65, 65, 65] and [pf(j).input_value() for j in range(3)] == ['65'] * 3, 'plan: zmiana w serii 1 zmienia wszystko niżej'
        r.klik(pf(1)); page.keyboard.type('75'); wyjdz('#view .prow.head span')
        assert page.evaluate('() => S.plans[0].items[0].sets.map(s => s.kg)') == [65, 75, 75] and [pf(j).input_value() for j in range(3)] == ['65', '75', '75'], 'plan: zmiana w serii 2 nie rusza serii 1'
        r.klik(pf(0, 'reps')); page.keyboard.type('12'); wyjdz('#view .prow.head span')
        assert page.evaluate('() => S.plans[0].items[0].sets.map(s => s.reps)') == [12, 12, 12], 'plan: powtórzenia też idą w dół'
        page.evaluate("""() => { SESS = [{id:'sB1', date:new Date(Date.now() - 3600e3).toISOString(), dur:1800, planId:'PT', planName:'Plan B1', dayId:'PT', dayName:'Plan B1',
          ex:[{exId:EX[0].id, name:EX[0].name, mode:'reps', sets:[{reps:8, kg:10}, {reps:8, kg:20}, {reps:8, kg:30}]}]}]; render(); }""")
        zakladka('historia'); r.klik('[data-act="hist"][data-v="treningi"]'); r.klik('[data-act="sessOpen"]'); r.klik('[data-act="sedOpen"]')
        sed = lambda j, f: page.locator(f'#sheet input[data-bind="sedSet"][data-i="0"][data-j="{j}"][data-f="{f}"]')
        r.klik(sed(1, 'kg')); page.keyboard.type('25'); wyjdz('#sheet .sed-row.head')
        assert page.evaluate('() => topSheet().edit.ex[0].sets.map(s => s.kg)') == [10, 25, 25] and [sed(j, 'kg').input_value() for j in range(3)] == ['10', '25', '25'], 'edycja treningu: zmiana w serii 2 zmienia serię 3, nie serię 1'
        r.klik(sed(0, 'reps')); page.keyboard.type('10'); wyjdz('#sheet .sed-row.head')
        assert page.evaluate('() => topSheet().edit.ex[0].sets.map(s => s.reps)') == [10, 10, 10], 'edycja treningu: powtórzenia w serii 1 zmieniają wszystko niżej'
    r.krok('pola serii: zmiana w dół także w edytorze planu i w edycji zapisanego treningu', b1_w_dol_plan_i_edycja, 'pola-w-dol-plan-edycja')

    def b1_timer_po_usunieciu():
        # usunięcie ćwiczenia nie zeruje timera przerwy, gdy dotyczy innego ćwiczenia; przerwa przed usuniętym idzie dalej z następnym
        nowy_trening([{'sets': [(10, 60), (10, 60)]}, {'sets': [(10, 40), (10, 40)]}, {'sets': [(10, 20), (10, 20)]}])
        r.klik('#workout .chk[data-j="0"][data-act="toggleSet"]')
        page.wait_for_function('() => ACTIVE.timer && ACTIVE.timer.kind === "rest"')
        t0 = page.evaluate('() => ACTIVE.timer.endsAt')
        def usun(i):
            # rozwinięta karta ma „Usuń” w menu „…”, zwinięta – od razu
            if not page.locator(f'#workout [data-act="wDelEx"][data-i="{i}"]').first.is_visible():
                r.klik(f'#workout [data-act="wMenu"][data-i="{i}"]')
            r.klik(f'#workout [data-act="wDelEx"][data-i="{i}"]'); r.klik('[data-act="confirmOk"]')
        usun(2)
        page.wait_for_function('() => ACTIVE.ex.length === 2')
        assert page.evaluate('() => ACTIVE.timer && ACTIVE.timer.endsAt') == t0 and page.evaluate('() => ACTIVE.timer.focus') == 0, 'usunięcie innego ćwiczenia (poniżej) nie rusza timera'
        # usunięcie ćwiczenia powyżej tego, którego dotyczy przerwa: timer idzie dalej, indeks przestawiony po kluczu
        page.evaluate('() => { ACTIVE.timer.focus = 1; saveActive(); renderWorkout(); }')
        usun(0)
        page.wait_for_function('() => ACTIVE.ex.length === 1')
        assert page.evaluate('() => ACTIVE.timer && ACTIVE.timer.endsAt') == t0 and page.evaluate('() => ACTIVE.timer.focus') == 0, 'usunięcie ćwiczenia powyżej: timer dalej, focus przestawiony na 0'
        # przerwa dotyczy usuwanego ćwiczenia, a innego niezrobionego nie ma: timer się kończy
        usun(0)
        page.wait_for_function('() => ACTIVE.ex.length === 0')
        assert page.evaluate('() => ACTIVE.timer') is None, 'brak ćwiczeń: timer zatrzymany'
    r.krok('trening: usunięcie ćwiczenia nie zeruje timera, gdy dotyczy innego ćwiczenia', b1_timer_po_usunieciu, 'timer-po-usunieciu')

    def b1_zapis_do_planu():
        # E2-02: tylko odhaczone serie, na swoich pozycjach; plan nie traci serii
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60)]}])
        r.klik(pole(0, 'kg')); page.keyboard.type('62,5'); stuknij_obok()
        r.klik(pole(1, 'reps')); page.keyboard.type('8'); stuknij_obok()
        for j in (0, 1):
            r.klik(f'#workout .chk[data-j="{j}"][data-act="toggleSet"]'); expect(page.locator(f'#workout .chk[data-j="{j}"][aria-pressed="true"]')).to_have_count(1)
        r.klik('#workout [data-act="finishOpen"]')
        expect(page.locator('#sheet .toggle')).to_contain_text('Zapisz dzisiejsze ciężary i wyższe powtórzenia w planie')
        assert 'jako nowe wartości' not in page.locator('#sheet .toggle').inner_text(), 'napis opcji ma być skrócony'
        assert 'i powtórzenia w planie' not in page.locator('#sheet .toggle').inner_text(), 'napis nie może obiecywać zapisu powtórzeń w obie strony'
        r.klik('#fin-upd'); expect(page.locator('#fin-upd')).to_be_checked()
        r.klik('#sheet [data-act="finishSave"]')
        page.wait_for_function('SESS.length === 1 && !ACTIVE')
        plan = page.evaluate('() => S.plans[0].items[0].sets.map(s => [s.reps, s.kg])')
        assert plan == [[10, 62.5], [10, 62.5], [10, 60]], f'plan 3×10×60, serie 62,5×10 i 62,5×8: ciężary 62,5/62,5/60, powtórzenia 10/10/10 (8 nie obniża celu): {plan}'
        # seria z 12 powtórzeniami podnosi cel do 12
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60)]}])
        r.klik(pole(0, 'reps')); page.keyboard.type('12'); stuknij_obok()
        r.klik('#workout .chk[data-j="0"][data-act="toggleSet"]'); expect(page.locator('#workout .chk[data-j="0"][aria-pressed="true"]')).to_have_count(1)
        r.klik('#workout [data-act="finishOpen"]'); r.klik('#fin-upd'); r.klik('#sheet [data-act="finishSave"]')
        page.wait_for_function('SESS.length === 1 && !ACTIVE')
        plan = page.evaluate('() => S.plans[0].items[0].sets.map(s => [s.reps, s.kg])')
        assert plan == [[12, 60], [10, 60], [10, 60]], f'12 powtórzeń w serii 1 podnosi cel do 12: {plan}'
    r.krok('zapis do planu: tylko odhaczone serie, na swoich pozycjach, plan ma nadal 3 serie (E2-02)', b1_zapis_do_planu, 'plan-e2-02')

    def b1_zapis_do_planu_zamiennik():
        # E3-02: ćwiczenie zamienione w treningu i dodane w trakcie są pomijane; zwykłe ćwiczenie się aktualizuje, seria czasowa analogicznie (sekundy)
        nowy_trening([{'sets': [(8, 100), (8, 100)]}, {'sets': [(10, 20), (10, 20)]}, {'mode': 'time', 'sets': [(30, None), (30, None)]}])
        przed = page.evaluate('() => JSON.stringify(S.plans[0].items)')
        r.klik('#workout [data-act="wMenu"][data-i="0"]'); r.klik('#workout [data-act="wSwap"][data-i="0"]')
        r.klik('#sheet [data-act="swapDo"]'); expect(page.locator('#sheet-wrap')).to_be_hidden()
        assert page.evaluate('() => ACTIVE.ex[0].exId !== S.plans[0].items[0].exId'), 'zamiennik nie został wybrany'
        page.evaluate("""() => {
          ACTIVE.ex[0].sets.forEach(s => { s.kg = 55; s.reps = 5; s.done = true; });                       // zamiennik
          ACTIVE.ex[1].sets[0].kg = 22.5; ACTIVE.ex[1].sets[0].reps = 9; ACTIVE.ex[1].sets[0].done = true; // zwykłe ćwiczenie, jedna seria zrobiona
          ACTIVE.ex[2].sets[1].sec = 41; ACTIVE.ex[2].sets[1].done = true; ACTIVE.ex[2].sets[0].sec = 20; ACTIVE.ex[2].sets[0].done = true; // seria na czas: 41 s podnosi, 20 s nie obniża
          const d = newWorkoutEx(EX[5].id); d.sets.forEach(s => { s.kg = 15; s.reps = 12; s.done = true; }); ACTIVE.ex.push(d); // dodane w trakcie
          saveActive(); renderWorkout();
        }""")
        r.klik('#workout [data-act="finishOpen"]'); r.klik('#fin-upd'); r.klik('#sheet [data-act="finishSave"]')
        page.wait_for_function('SESS.length === 1 && !ACTIVE')
        po = page.evaluate('() => S.plans[0].items.map(i => i.sets.map(s => i.mode === "time" ? [s.sec, s.kg ?? null] : [s.reps, s.kg ?? null]))')
        assert page.evaluate('() => S.plans[0].items.length') == 3, 'liczba ćwiczeń w planie się zmieniła'
        assert json.loads(przed)[0]['sets'] == page.evaluate('() => S.plans[0].items[0].sets') and page.evaluate('() => S.plans[0].items[0].exId === EX[0].id'), 'przysiad zamieniony w treningu ma zostać w planie bez zmian'
        assert po[1] == [[10, 22.5], [10, 20]] and po[2] == [[30, None], [41, None]], f'zwykłe ćwiczenie (9 < 10 nie obniża celu) i seria na czas (41 s > 30 s podnosi): {po}'
    r.krok('zapis do planu: zamiennik i ćwiczenie dodane w trakcie są pomijane, seria na czas analogicznie (E3-02)', b1_zapis_do_planu_zamiennik, 'plan-e3-02')

    def b1_puste_powtorzenia():
        # E2-09: odhaczenie serii z pustym polem powtórzeń → pole podświetlone, seria nieodhaczona; powtórzenia do całości
        nowy_trening([{'sets': [(None, 40), (None, 40)]}])
        r.klik('#workout .chk[data-j="0"][data-act="toggleSet"]')
        expect(pole(0, 'reps')).to_have_class(re.compile(r'\bbad\b')); expect(pole(0, 'reps')).to_be_focused()
        assert page.evaluate('() => ACTIVE.ex[0].sets[0].done') is False, 'seria z pustymi powtórzeniami nie może się odhaczyć'
        expect(page.locator('#workout .chk[data-j="0"]')).to_have_attribute('aria-pressed', 'false')
        page.keyboard.type('8,5'); stuknij_obok()
        assert serie('reps')[0] == 9 and pole(0, 'reps').input_value() == '9', f'8,5 powtórzenia → liczba całkowita: {serie("reps")} {pole(0, "reps").input_value()!r}'
        r.klik('#workout .chk[data-j="0"][data-act="toggleSet"]'); expect(page.locator('#workout .chk[data-j="0"][aria-pressed="true"]')).to_have_count(1)
        assert page.evaluate('() => buildSession().ex[0].sets.map(s => s.reps)') == [9], 'zapisane powtórzenia całkowite'
        # wypełnianie pustego pola powtórzeń celem z planu zostaje (nie ruszamy)
        nowy_trening([{'sets': [(12, 40), (12, 40)]}])
        r.klik(pole(0, 'reps')); page.keyboard.press('Backspace'); stuknij_obok()
        assert serie('reps')[0] is None, 'skasowane powtórzenia'
        r.klik('#workout .chk[data-j="0"][data-act="toggleSet"]'); expect(page.locator('#workout .chk[data-j="0"][aria-pressed="true"]')).to_have_count(1)
        assert serie('reps')[0] == 12, 'puste pole powtórzeń przy odhaczaniu wypełnia się celem z planu'
    r.krok('odhaczanie serii z pustym polem powtórzeń: podświetlenie bez odhaczenia, powtórzenia do całości (E2-09)', b1_puste_powtorzenia, 'pola-e2-09')

    def b1_poprawka_literowki():
        # poprawka literówki i wartość pośrednia: zmiana w serii zawsze kończy się wartością końcową we wszystkich seriach niżej
        nowy_trening([{'sets': [(12, 60), (10, 60), (8, 60)]}])
        r.klik(pole(0, 'reps')); page.keyboard.type('8'); page.keyboard.press('Backspace'); page.keyboard.type('10'); stuknij_obok()
        assert serie('reps') == [10, 10, 10], f'12/10/8, w serii 1: 8, Backspace, 10 – wszystkie niżej mają 10: {serie("reps")}'
        nowy_trening([{'sets': [(10, 60), (10, 70), (10, 7)]}])
        r.klik(pole(0, 'kg')); page.keyboard.type('75'); stuknij_obok()
        assert serie('kg') == [75, 75, 75], f'60/70/7, wpisane 75 w serii 1 – pośrednie „7” nie zostaje: {serie("kg")}'
        # zmiana w serii niższej nie rusza wyższych
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60)]}])
        r.klik(pole(2, 'kg')); page.keyboard.type('70'); stuknij_obok()
        assert serie('kg') == [60, 60, 70], f'zmiana w ostatniej serii nie rusza poprzednich: {serie("kg")}'
        # kolejne edycje tego samego pola (60/60/60 → 65 → potem 70: wszystkie trzy)
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60)]}])
        r.klik(pole(0, 'kg')); page.keyboard.type('65'); stuknij_obok()
        r.klik(pole(0, 'kg')); page.keyboard.type('70'); stuknij_obok()
        assert serie('kg') == [70, 70, 70], f'dwie kolejne edycje serii 1: {serie("kg")}'
        # keydown bez klawisza (autouzupełnianie Chrome) nie może rzucić błędu strony (pilnuje strażnik pageerror po kroku)
        page.evaluate("() => { document.dispatchEvent(new Event('keydown')); }")
    r.krok('pola serii: poprawka literówki i wartość pośrednia, zmiana niżej nie rusza wyższych; keydown bez klawisza', b1_poprawka_literowki, 'pola-literowka')

    def b1_zwiniecie_po_ostatniej_serii():
        # ćwiczenie z wszystkimi seriami odhaczonymi zwija się od razu, bez odpowiedzi na pytanie o zapas i bez startu następnego ćwiczenia
        nowy_trening([{'sets': [(10, 60), (10, 60)]}, {'sets': [(10, 40), (10, 40)]}])
        r.klik('#workout .chk[data-j="0"][data-act="toggleSet"]'); expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(1)   # B3: pytanie o zapas jest w pasku na dole
        assert page.locator('#workout .wex.mini').count() == 1, 'po pierwszej z dwóch serii pierwsze ćwiczenie ma zostać rozwinięte (zwinięte jest tylko drugie)'
        r.klik('#workout .wex:not(.mini) .chk[data-j="1"][data-act="toggleSet"]')
        expect(page.locator('#workout .wex.mini.alldone')).to_have_count(1)
        assert page.evaluate('() => ACTIVE.ex[0].sets.every(s => s.done)') is True and page.evaluate('() => ACTIVE.ex[1].sets.some(s => s.done)') is False, 'pierwsze zrobione, drugie nietknięte'
        # „Pokaż” rozwija kartę, a pytanie o zapas przy ostatniej serii nadal czeka (w pasku, B3)
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(1)
        r.klik('#workout .wex.mini.alldone [data-act="wOpenCard"]')
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(1)
        expect(page.locator('#workout .wex .rir')).to_have_count(0)
    r.krok('trening: ćwiczenie zwija się od razu po odhaczeniu wszystkich serii (bez odpowiedzi na pytanie o zapas)', b1_zwiniecie_po_ostatniej_serii, 'zwiniecie-po-ostatniej')

    def b1_zmiana_po_odhaczeniu():
        # zmiana w serii już odhaczonej też idzie do kolejnych niezrobionych serii o tej samej wartości; odhaczone serie zostają
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60), (10, 60)]}])
        for j in (0, 1):
            r.klik(f'#workout .chk[data-j="{j}"][data-act="toggleSet"]'); expect(page.locator(f'#workout .chk[data-j="{j}"][aria-pressed="true"]')).to_have_count(1)
        r.klik(pole(0, 'kg')); page.keyboard.type('62,5'); stuknij_obok()
        assert serie('kg') == [62.5, 60, 62.5, 62.5], f'zmiana kg w odhaczonej serii 1: serie 3 i 4 idą za nią, odhaczona 2 zostaje: {serie("kg")}'
        r.klik(pole(1, 'reps')); page.keyboard.type('8'); stuknij_obok()
        assert serie('reps') == [10, 8, 8, 8], f'zmiana powtórzeń w odhaczonej serii 2: serie 3 i 4 idą za nią, seria 1 bez zmian: {serie("reps")}'
        assert wartosci(4, 'kg') == ['62,5', '60', '62,5', '62,5'] and wartosci(4, 'reps') == ['10', '8', '8', '8'], 'pola po zmianach'
    r.krok('pola serii: zmiana w odhaczonej serii idzie do kolejnych niezrobionych', b1_zmiana_po_odhaczeniu, 'pola-po-odhaczeniu')

    def b1_zapis_do_planu_pozycje():
        def zakoncz_z_planem():
            r.klik('#workout [data-act="finishOpen"]'); r.klik('#fin-upd'); expect(page.locator('#fin-upd')).to_be_checked()
            r.klik('#sheet [data-act="finishSave"]'); page.wait_for_function('SESS.length === 1 && !ACTIVE')
            return page.evaluate('() => S.plans[0].items[0].sets.map(s => [s.reps, s.kg])')
        # pi: odhaczone serie 1 i 3, środkowa usunięta w treningu → wartości trafiają na pozycje 1 i 3 w planie (nie 1 i 2)
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60)]}])
        page.evaluate("() => { const x = ACTIVE.ex[0]; x.sets[0].kg = 61; x.sets[0].done = true; x.sets[2].kg = 63; x.sets[2].done = true; saveActive(); renderWorkout(); }")
        r.klik('#workout [data-act="wDelSet"][data-i="0"]')
        assert page.evaluate('() => ACTIVE.ex[0].sets.length') == 2, 'usunięcie serii 2 w treningu'
        plan = zakoncz_z_planem()
        assert plan == [[10, 61], [10, 60], [10, 63]], f'pozycje pi po usunięciu środkowej serii: {plan}'
        # seria dodana w treningu nie trafia do planu (plan nie rośnie)
        nowy_trening([{'sets': [(10, 60), (10, 60)]}])
        r.klik('#workout [data-act="wAddSet"][data-i="0"]')
        page.evaluate("() => { ACTIVE.ex[0].sets.forEach(s => { s.done = true; s.reps = 6; }); saveActive(); renderWorkout(); }")
        plan = zakoncz_z_planem()
        assert plan == [[10, 60], [10, 60]], f'dodana seria w treningu nie rozszerza planu, 6 powtórzeń nie obniża celu: {plan}'
        # plan zmieniony w trakcie treningu (inna liczba serii) → ćwiczenie pominięte przy zapisie do planu
        nowy_trening([{'sets': [(10, 60), (10, 70), (10, 80)]}])
        page.evaluate("() => { const x = ACTIVE.ex[0]; x.sets[2].kg = 85; x.sets[2].done = true; S.plans[0].items[0].sets.splice(0, 1); persist(); saveActive(); renderWorkout(); }")
        plan = zakoncz_z_planem()
        assert plan == [[10, 70], [10, 80]], f'plan po usunięciu serii w trakcie treningu nie może dostać wartości z przesuniętej pozycji: {plan}'
        # trening w toku sprzed zmiany (bez pi i pn) → pozycje według kolejności, jak dawniej
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60)]}])
        page.evaluate("() => { const x = ACTIVE.ex[0]; delete x.pn; x.sets.forEach(s => delete s.pi); x.sets[1].kg = 65; x.sets[1].reps = 8; x.sets[1].done = true; saveActive(); renderWorkout(); }")
        plan = zakoncz_z_planem()
        assert plan == [[10, 60], [10, 65], [10, 60]], f'trening sprzed zmiany (bez pi), 8 nie obniża celu: {plan}'
    r.krok('zapis do planu: pozycje pi, dodana seria, plan zmieniony w trakcie, trening bez pi (E2-02)', b1_zapis_do_planu_pozycje, 'plan-pi')

    def b1_czcionka_pol():
        nowy_trening([{'sets': [(10, 20)]}])
        przed = page.evaluate("() => [...document.querySelectorAll('#workout input[data-bind=\"wset\"]')].map(e => parseFloat(getComputedStyle(e).fontSize))")
        assert przed and min(przed) >= 16, f'czcionka pól serii w treningu < 16 px: {przed}'
        page.evaluate("() => { ACTIVE = null; saveActive(); ui.showWorkout = false; render(); renderWorkout(); }")
        zakladka('plany'); r.klik('[data-act="editPlan"]'); r.klik('[data-act="toggleItem"]')
        pl_ = page.evaluate("() => [...document.querySelectorAll('#view input[data-bind=\"pset\"]')].map(e => parseFloat(getComputedStyle(e).fontSize))")
        assert pl_ and min(pl_) >= 16, f'czcionka pól serii w planie < 16 px: {pl_}'
    r.krok('pola serii: czcionka co najmniej 16 px (trening, plan)', b1_czcionka_pol)

    # ---- B2: odporność trybu treningu (E2-06, E6-09b, E2-07, E2-08, E2-11, E2-12) ----
    def klucze():
        return page.evaluate('() => ACTIVE.ex.map(x => x.key)')

    def b2_usuniecie_po_kluczu():
        # E2-06 / E6-09b: potwierdzenie usunięcia pamięta ćwiczenie (klucz), nie numer pozycji
        nowy_trening([{'sets': [(10, 20), (10, 20)]}, {'mode': 'time', 'sets': [(1, None)]}, {'sets': [(10, 30), (10, 30)]}])
        k = klucze()
        r.klik('#workout [data-act="wMenu"][data-i="0"]'); r.klik('#workout [data-act="wDelEx"][data-i="0"]')
        expect(page.locator('#sheet [data-act="confirmOk"]')).to_be_visible()
        # w tle kończy się seria na czas w ćwiczeniu B: zrobione ćwiczenie wędruje na górę, A przesuwa się na pozycję 1
        page.evaluate("() => { ACT.startWork({dataset:{i:'1', j:'0'}}); ACTIVE.timer.endsAt = Date.now() - 61000; }")   # F3: koniec okna 60 s po celu
        page.wait_for_function("() => ACTIVE.ex[0].sets[0].done === true && ACTIVE.ex.length === 3")
        assert klucze()[0] == k[1] and klucze()[1] == k[0], f'lista miała się przestawić: {klucze()} / {k}'
        r.klik('#sheet [data-act="confirmOk"]')
        assert klucze() == [k[1], k[2]], f'ma zniknąć A (nie B): {klucze()} / {k}'
        assert page.evaluate('() => ACTIVE.ex[0].sets[0].done') is True, 'odhaczona seria B ma zostać'
        # to samo, gdy ćwiczenie zniknęło w międzyczasie (np. zmiana z drugiego urządzenia): nic się nie dzieje
        r.klik('#workout [data-act="wMenu"][data-i="1"]'); r.klik('#workout [data-act="wDelEx"][data-i="1"]')
        page.evaluate("(key) => { ACTIVE.ex = ACTIVE.ex.filter(x => x.key !== key); saveActive(); renderWorkout(); }", k[2])
        r.klik('#sheet [data-act="confirmOk"]')
        assert klucze() == [k[1]], f'ćwiczenia już nie było, nic nie miało zniknąć: {klucze()}'
        # przyciski nakładki działają po kluczu, nie po numerze zapisanym w przycisku
        nowy_trening([{'sets': [(10, 20), (10, 20)]}, {'sets': [(10, 30), (10, 30)]}])
        k = klucze()
        page.evaluate("() => { const b = document.querySelector('#workout [data-act=\"wAddSet\"][data-i=\"0\"]'); b.dataset.i = '1'; }")
        r.klik('#workout [data-act="wAddSet"][data-i="1"]')
        assert page.evaluate('() => ACTIVE.ex.map(x => x.sets.length)') == [3, 2], 'przycisk ćwiczenia A ma działać na A, mimo błędnego numeru'
    r.krok('trening: usunięcie ćwiczenia po kluczu, gdy lista się przestawiła (E2-06, E6-09b)', b2_usuniecie_po_kluczu, 'trening-e2-06')

    def b2_seria_na_czas():
        # E2-07: „Usuń serię” i „Zamień” w trakcie odliczania zatrzymują odliczanie tej serii
        nowy_trening([{'mode': 'time', 'sets': [(40, None), (40, None)]}])
        r.klik('#workout .chk[data-act="startWork"][data-j="1"]')
        assert page.evaluate("() => ACTIVE.timer && ACTIVE.timer.kind") == 'work', 'odliczanie serii nie ruszyło'
        r.klik('#workout [data-act="wDelSet"][data-i="0"]')
        assert page.evaluate('() => ACTIVE.timer') is None and page.evaluate('() => ACTIVE.ex[0].sets.length') == 1, 'usunięcie serii ma zatrzymać odliczanie'
        expect(page.locator('#tbar')).to_have_class(re.compile(r'\bidle\b'))
        expect(page.locator('#tbar [data-act="stopWork"]')).to_have_count(0)
        page.evaluate("() => ACT.stopWork()")   # stary przycisk „Zakończ serię” nie może nic zepsuć
        assert page.evaluate('() => ACTIVE.ex[0].sets.every(s => !s.done)'), 'stopWork bez odliczania nie odhacza serii'
        # stopWork sprawdza, czy seria nadal istnieje
        page.evaluate("() => { ACT.startWork({dataset:{i:'0', j:'0'}}); ACTIVE.ex[0].sets.length = 0; ACT.stopWork(); }")
        assert page.evaluate('() => ACTIVE.timer') is None, 'seria zniknęła: pasek ma zniknąć bez błędu'
        # „Zamień” w trakcie odliczania
        nowy_trening([{'mode': 'time', 'sets': [(40, None), (40, None)]}])
        r.klik('#workout .chk[data-act="startWork"][data-j="0"]')
        r.klik('#workout [data-act="wMenu"][data-i="0"]'); r.klik('#workout [data-act="wSwap"][data-i="0"]')
        r.klik('#sheet [data-act="swapDo"]'); expect(page.locator('#sheet-wrap')).to_be_hidden()
        assert page.evaluate('() => ACTIVE.timer') is None, 'zamiana ma zatrzymać odliczanie starego ćwiczenia'
        page.evaluate("() => { ACTIVE.ex[0].sets[0].sec = 1; }")
        page.wait_for_timeout(1500)
        assert page.evaluate('() => ACTIVE.ex[0].sets.every(s => !s.done)'), 'zamiennik nie może mieć odhaczonej serii'
    r.krok('seria na czas: „Usuń serię” i „Zamień” w trakcie odliczania (E2-07)', b2_seria_na_czas, 'trening-e2-07')

    def b2_zapomniany_trening():
        # E2-08: wznowienie po ponad 2 godzinach bez serii: pytanie; przerwa nie wlicza się do czasu
        def zawies():
            nowy_trening([{'sets': [(10, 20), (10, 20), (10, 20)]}])
            r.klik('#workout .chk[data-j="0"][data-act="toggleSet"]')
            page.evaluate("() => { const t = Date.now() - 26 * 3600e3; ACTIVE.startedAt = t - 600e3; ACTIVE.lastSetAt = t; ACTIVE.ex[0].firstAt = t; ACTIVE.timer = null; saveActive(); }")
            page.wait_for_selector('#sheet [data-act="finishSave"]')   # istniejące pytanie o zakończenie po 2 godzinach bez serii
            page.evaluate('() => closeSheet()')
            expect(page.locator('#sheet-wrap')).to_be_hidden()
        zawies()
        r.klik('#workout .chk[data-j="1"][data-act="toggleSet"]')
        expect(page.locator('#sheet [data-act="confirmOk2"]')).to_be_visible()
        assert page.evaluate('() => ACTIVE.ex[0].sets[1].done') is False, 'do odpowiedzi seria nie może się odhaczyć'
        r.klik('#sheet [data-act="confirmOk"]')   # Dokończ tamten
        assert page.evaluate('() => ACTIVE.ex[0].sets[1].done') is True, 'po „Dokończ tamten” seria ma się odhaczyć'
        dur = page.evaluate('() => buildSession().dur')
        assert 590 <= dur <= 720, f'czas ma być bez przerwy 26 godzin (około 10 min): {dur} s'
        zawies()
        r.klik('#workout .chk[data-j="1"][data-act="toggleSet"]')
        r.klik('#sheet [data-act="confirmOk2"]')   # Zapisz tamten i zacznij nowy
        page.wait_for_function('() => SESS.length === 1 && ACTIVE && ACTIVE.planId === "PT" && ACTIVE.ex[0].sets.every(s => !s.done)')
        sd = page.evaluate('() => SESS[0].dur')
        assert 590 <= sd <= 620 and page.evaluate('() => SESS[0].ex[0].sets.length') == 1, f'zapisany tamten trening: {sd} s'
    r.krok('zapomniany trening: pytanie po 2 godzinach bez serii, czas bez przerwy (E2-08)', b2_zapomniany_trening, 'trening-e2-08')

    def b2_pytanie_o_zapas():
        # E2-11: pytanie o zapas znika po cofnięciu odhaczenia i po serii na czas; kolejność w zapisie = kolejność wykonania
        nowy_trening([{'sets': [(10, 20)]}, {'mode': 'time', 'sets': [(30, None)]}, {'sets': [(10, 30), (10, 30)]}])
        e = page.evaluate('() => ACTIVE.ex.map(x => x.exId)')
        r.klik('#workout .chk[data-act="toggleSet"][data-i="0"][data-j="0"]')
        # ostatnia seria ćwiczenia: karta zwija się od razu (B1b), pytanie czeka w pasku na dole (B3), także po „Pokaż”
        assert page.evaluate('() => ACTIVE.rirAsk && ACTIVE.rirAsk.j') == 0, 'po odhaczeniu pytanie o zapas czeka'
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(1)
        r.klik('#workout .wex.mini.alldone [data-act="wOpenCard"]')
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(1)
        r.klik('#workout .chk[data-act="toggleSet"][data-i="0"][data-j="0"]')   # cofnięcie
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(0)
        assert page.evaluate('() => ACTIVE.rirAsk') is None, 'cofnięcie odhaczenia ma zdjąć pytanie o zapas'
        page.evaluate("() => ACT.toggleSet({dataset:{i:'0', j:'0'}})")   # znów odhaczone, bez odpowiedzi (karta A jest zwinięta, bo przerwa wskazuje B)
        page.evaluate("() => { ACT.startWork({dataset:{i:'1', j:'0'}}); ACT.stopWork(); }")   # seria na czas w drugim ćwiczeniu
        assert page.evaluate('() => ACTIVE.rirAsk') is None, 'po serii na czas pytanie ma zniknąć'
        order = page.evaluate('() => buildSession().ex.map(x => x.exId)')
        assert order == [e[0], e[1]], f'kolejność w zapisie ma być wykonana (A, potem B): {order}'
        # kolejność z pierwszej odhaczonej serii także wtedy, gdy lista została przestawiona
        page.evaluate("() => { ACTIVE.ex.reverse(); }")
        assert page.evaluate('() => buildSession().ex.map(x => x.exId)') == [e[0], e[1]], 'zapis ma iść według pierwszej odhaczonej serii'
    r.krok('pytanie o zapas: znika przy cofnięciu i po serii na czas, kolejność w zapisie (E2-11)', b2_pytanie_o_zapas, 'trening-e2-11')

    # ---- B3 (segment 2, wygoda jedną ręką): E5-01, E5-02, E5-03, E5-05, E5-14, E1-13, wyłącznik zapasu (P5) ----
    def b3_zapas_w_pasku():
        # E5-01: po odhaczeniu serii 1 nic nie przesuwa serii 2; stuknięcie w miejsce jej ✓ odhacza serię 2 i nie wybiera zapasu;
        # przez 0,4 s po pojawieniu pytanie ignoruje stuknięcia, potem zapis działa
        nowy_trening([{'sets': [(10, 60), (10, 60), (10, 60), (10, 60)]}])   # 4 serie: ostatnia seria otwierałaby arkusz „Zakończ trening”
        c2 = page.locator('#workout .chk[data-act="toggleSet"][data-j="1"]').first
        c2.scroll_into_view_if_needed()
        b0 = c2.bounding_box()
        r.klik('#workout .chk[data-act="toggleSet"][data-j="0"]')
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(1)
        b1 = c2.bounding_box()
        assert abs(b1['y'] - b0['y']) < 0.6 and abs(b1['x'] - b0['x']) < 0.6, f'✓ serii 2 nie może się ruszyć po odhaczeniu serii 1: {b0} → {b1}'
        page.touchscreen.tap(b0['x'] + b0['width'] / 2, b0['y'] + b0['height'] / 2)   # drugie stuknięcie w to samo miejsce
        page.wait_for_function('() => ACTIVE.ex[0].sets[1].done === true')
        assert page.evaluate('() => ACTIVE.ex[0].sets.every(s => s.rir == null)'), 'zapas nie może zostać wybrany drugim stuknięciem'
        assert page.evaluate('() => ACTIVE.rirAsk.j') == 1, 'pytanie dotyczy teraz serii 2'
        # okno ochronne: stuknięcie przycisku zapasu w tej samej chwili, w której pojawiło się pytanie, jest ignorowane
        page.evaluate("() => { ACT.toggleSet({dataset:{i:'0', j:'2'}}); document.querySelector('#tb-rirbox button[data-v=\"3\"]').click(); }")
        assert page.evaluate('() => ACTIVE.ex[0].sets[2].done') is True and page.evaluate('() => ACTIVE.ex[0].sets[2].rir') is None, 'stuknięcie w oknie 0,4 s ma być zignorowane'
        page.wait_for_timeout(500)
        r.klik('#tb-rirbox button[data-v="3"]')
        assert page.evaluate('() => ACTIVE.ex[0].sets[2].rir') == 3, 'po 0,4 s zapas się zapisuje'
        expect(page.locator('#tb-rirbox button[data-v="3"]')).to_have_attribute('aria-pressed', 'true')
    r.krok('pytanie o zapas: w pasku na dole, nic się nie przesuwa, 0,4 s ignoruje stuknięcia (E5-01)', b3_zapas_w_pasku, 'trening-e5-01')

    def b3_pola_dotyku():
        # E5-02: żaden przycisk w nakładce treningu nie ma pola dotyku poniżej 44 px; brak przewijania w bok
        nowy_trening([{'sets': [(10, 60), (10, 60)]}, {'sets': [(10, 40), (10, 40)]}, {'mode': 'time', 'sets': [(30, None)]}])
        r.klik('#workout .chk[data-act="toggleSet"][data-j="0"]')
        r.klik('#workout .wex:not(.mini) .chk[data-act="toggleSet"][data-j="1"]')
        expect(page.locator('#workout .wex.mini.alldone')).to_have_count(1)
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(1)
        r.klik('#workout .wex:not(.mini) [data-act="wMenu"]')
        expect(page.locator('#workout .wex:not(.mini) [data-act="wDelEx"]')).to_be_visible()
        mierz = """() => [...document.querySelectorAll('#workout button, #workout a, #workout [role=button], #workout input, #workout select')]
          .filter(e => e.getClientRects().length).map(e => { const b = e.getBoundingClientRect();
            return {t:(e.dataset.act || e.className || e.tagName) + ' "' + (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 24) + '"', w:Math.round(b.width * 10) / 10, h:Math.round(b.height * 10) / 10}; })"""
        wszystkie = page.evaluate(mierz)
        assert len(wszystkie) > 25, f'za mało zmierzonych elementów: {len(wszystkie)}'
        zle = [o for o in wszystkie if o['w'] < 44 or o['h'] < 44]
        assert not zle, 'pole dotyku poniżej 44 px: ' + '; '.join(f"{o['t']} {o['w']}×{o['h']}" for o in zle[:8])
        # inne stany paska: przerwa w toku, koniec przerwy, seria na czas w toku
        for stan in ('rest', 'over', 'work'):
            page.evaluate("""(k) => { ACTIVE.timer = k === 'work' ? {kind:'work', total:30, endsAt:Date.now() + 20000, label:'Seria w toku', focus:2, fired:false, i:2, j:0}
              : {kind:'rest', total:90, endsAt:Date.now() + (k === 'rest' ? 60000 : -5000), label:'Przerwa', focus:1, fired:k === 'over'}; tbState = ''; updateTimer(); }""", stan)
            zle = [o for o in page.evaluate(mierz) if o['w'] < 44 or o['h'] < 44]
            assert not zle, f'pasek ({stan}): pole dotyku poniżej 44 px: ' + '; '.join(f"{o['t']} {o['w']}×{o['h']}" for o in zle[:8])
        sz = page.evaluate("() => { const w = document.getElementById('workout'); return [w.scrollWidth, w.clientWidth, document.documentElement.scrollWidth]; }")
        assert sz[0] <= sz[1] and sz[2] <= page.viewport_size['width'], f'przewijanie w bok w nakładce: {sz}'
    r.krok('nakładka treningu: pola dotyku co najmniej 44 × 44 px, bez przewijania w bok (E5-02)', b3_pola_dotyku, 'trening-e5-02')

    def f2_rozgrzewka():
        # F2: seria rozgrzewkowa – stuknięcie w numer serii w planie i w treningu (R, wyszarzenie), brak pytania o zapas po rozgrzewce,
        # zapis ze znacznikiem, pole dotyku 44 px, widok i edycja zapisanego treningu; ćwiczenie bez znacznika wygląda jak dotąd
        nowy_trening([{'sets': [(5, 40), (8, 80), (8, 80)]}], start=False)
        page.evaluate("() => { ui.tab = 'plany'; ui.planId = 'PT'; ui.openItem = 'it0'; render(); }")
        przyciski = page.locator('#view .prow:not(.head) .wu-btn')
        expect(przyciski).to_have_count(3)
        assert [t.strip() for t in przyciski.all_inner_texts()] == ['1.', '2.', '3.'], 'numery serii w planie bez znacznika'
        assert page.locator('#view .prow.warm').count() == 0, 'bez znacznika nic nie jest wyszarzone'
        r.klik(przyciski.nth(0))
        expect(page.locator('#view .prow.warm')).to_have_count(1)
        assert [t.strip() for t in page.locator('#view .prow:not(.head) .wu-btn').all_inner_texts()] == ['R', '1.', '2.'], 'rozgrzewka ma R, numery serii roboczych liczą się od 1'
        assert page.evaluate('() => S.plans[0].items[0].sets.map(s => s.warm === true)') == [True, False, False], 'znacznik zapisany w planie'
        zle = [b for b in przyciski.evaluate_all("els => els.map(e => { const b = e.getBoundingClientRect(); return [b.width, b.height]; })") if b[1] < 44]
        assert not zle, f'pole dotyku numeru serii w planie: {zle}'
        assert page.locator('#view .prow .wu-btn').first.get_attribute('aria-pressed') == 'true'
        page.evaluate("() => startWorkoutFrom(S.plans[0])")
        expect(page.locator('#workout .wex').first).to_be_visible()
        wiersze = page.locator('#workout .srow:not(.head)')
        expect(wiersze).to_have_count(3)
        assert [t.strip() for t in page.locator('#workout .srow:not(.head) .wu-btn').all_inner_texts()] == ['R', '1', '2'], 'trening: R, 1, 2'
        expect(page.locator('#workout .srow.warm')).to_have_count(1)
        # stuknięcie w numer serii w treningu: włącza i wyłącza znacznik; pole dotyku co najmniej 44 × 44 px
        r.klik('#workout .srow:not(.head) >> nth=2 >> .wu-btn')
        expect(page.locator('#workout .srow.warm')).to_have_count(2)
        r.klik('#workout .srow:not(.head) >> nth=2 >> .wu-btn')
        expect(page.locator('#workout .srow.warm')).to_have_count(1)
        mal = page.locator('#workout .wu-btn').evaluate_all("els => els.map(e => { const b = e.getBoundingClientRect(); return [Math.round(b.width * 10) / 10, Math.round(b.height * 10) / 10]; })")
        assert all(w >= 44 and h >= 44 for w, h in mal), f'pole dotyku numeru serii w treningu: {mal}'
        sz = page.evaluate("() => { const w = document.getElementById('workout'); return [w.scrollWidth, w.clientWidth, document.documentElement.scrollWidth]; }")
        assert sz[0] <= sz[1] and sz[2] <= page.viewport_size['width'], f'przewijanie w bok w nakładce: {sz}'
        # po rozgrzewce brak pytania o zapas, przerwa ruszyła; po serii roboczej pytanie jest
        r.klik('#workout .srow:not(.head) >> nth=0 >> .chk')
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(0)
        assert page.evaluate("() => ACTIVE.timer && ACTIVE.timer.kind === 'rest'"), 'po rozgrzewce przerwa liczy się normalnie'
        r.klik('#workout .srow:not(.head) >> nth=1 >> .chk')
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(1)
        r.zrzut('trening-f2-rozgrzewka')
        page.wait_for_timeout(450)
        r.klik('#workout .srow:not(.head) >> nth=2 >> .chk')
        # zapis: rozgrzewka ze znacznikiem, n = serie robocze, w podsumowaniu 2 serie (rozgrzewka się nie liczy)
        expect(page.locator('#sheet [data-act="finishSave"]')).to_be_visible()
        r.klik('#sheet [data-act="finishSave"]')
        zapis = page.evaluate("() => SESS[0].ex[0]")
        assert [bool(q.get('warm')) for q in zapis['sets']] == [True, False, False] and zapis['n'] == 2 and 'rir' not in zapis['sets'][0], f'zapis treningu: {zapis}'
        assert page.evaluate("() => sessSets(SESS[0])") == 2
        r.klik('#sheet [data-act="closeSheet"]')
        # widok i edycja zapisanego treningu
        page.evaluate("() => { openSheet({type:'session', id:SESS[0].id}); }")
        expect(page.locator('#sheet .set-list .wu')).to_have_count(1)
        r.klik('#sheet [data-act="sedOpen"]')
        expect(page.locator('#sheet .sed-row.warm')).to_have_count(1)
        r.klik('#sheet .sed-row:not(.head) >> nth=0 >> .wu-btn')
        expect(page.locator('#sheet .sed-row.warm')).to_have_count(0)
        r.klik('#sheet [data-act="sedSave"]')
        assert page.evaluate("() => SESS[0].ex[0].sets.some(q => 'warm' in q)") is False, 'po zdjęciu znacznika w edycji pole znika z zapisu'
    r.krok('F2: seria rozgrzewkowa – plan, trening (R, bez pytania o zapas, 44 px), zapis i edycja', f2_rozgrzewka, 'trening-f2')

    def f2_kolumna_celu():
        # F2: przycisk numeru serii (44 × 44 px) nie zabiera miejsca kolumnie celu: kolumna numeru ma 22 px, a „ost. 102,5×12” nie jest ucięte (375 i 390 px)
        nowy_trening([{'sets': [(12, 100), (12, 100)]}], start=False)
        page.evaluate("""() => { SESS = [{id:'h1', date:new Date(Date.now() - 864e5 * 3).toISOString(), dur:600, planId:'PT', planName:'Plan B1', dayId:'PT', dayName:'Plan B1',
          ex:[{exId:S.plans[0].items[0].exId, name:'x', mode:'reps', n:2, sets:[{reps:12, kg:102.5}, {reps:12, kg:102.5}]}]}]; startWorkoutFrom(S.plans[0]); }""")
        expect(page.locator('#workout .srow:not(.head)').first).to_be_visible()
        m = page.evaluate("""() => { const row = document.querySelector('#workout .srow:not(.head)'), t = row.querySelector('.tgt');
          return {kol:getComputedStyle(row).gridTemplateColumns.split(' ')[0], txt:t.textContent.trim(), w:t.clientWidth,
            ciete:[t, ...t.children].filter(e => e.scrollWidth > e.clientWidth).map(e => e.textContent.trim())}; }""")
        assert 'ost. 102,5×12' in m['txt'], f'brak „ost. 102,5×12”: {m}'
        assert m['kol'] == '22px', f'kolumna numeru serii ma mieć 22 px: {m}'
        assert not m['ciete'], f'kolumna celu ucięta: {m}'
    r.krok('F2: kolumna celu w treningu: „ost. 102,5×12” nie jest ucięte (numer serii 22 px)', f2_kolumna_celu, 'trening-f2-kolumna')

    def b3_napisy():
        # E5-03: nagłówek i pasek przerwy mieszczą się bez ucinania przy 21 seriach; skrócone napisy
        nowy_trening([{'sets': [(10, 60)] * 3} for _ in range(7)])
        r.klik('#workout .chk[data-act="toggleSet"][data-j="0"]')
        tekst = page.locator('#workout .wo-p').inner_text()
        assert re.fullmatch(r'1/21 serii · ~[0-9]+( h [0-9]+)?( min)?', tekst), f'nagłówek: {tekst!r}'
        mieści = "(sel) => { const e = document.querySelector(sel); return e.scrollWidth <= e.clientWidth; }"
        assert page.evaluate(mieści, '#workout .wo-p'), f'nagłówek się ucina: {tekst!r}'
        assert page.locator('#tb-lbl').inner_text() == 'Przerwa', 'pasek przerwy ma pokazywać samo „Przerwa”'
        assert page.evaluate(mieści, '#tb-lbl'), 'napis w pasku przerwy się ucina'
        # pozostałe stany paska nie mogą się ucinać
        for stan in ('idle', 'soon', 'over', 'work'):
            page.evaluate("""(k) => { ACTIVE.timer = k === 'idle' ? null : k === 'work' ? {kind:'work', total:30, endsAt:Date.now() + 20000, label:'', focus:0, fired:false, i:0, j:1}
              : {kind:'rest', total:90, endsAt:Date.now() + (k === 'soon' ? 6000 : -5000), label:'Przerwa', focus:0, fired:k === 'over'}; tbState = ''; updateTimer(); }""", stan)
            assert page.evaluate(mieści, '#tb-lbl'), f'napis w pasku ({stan}) się ucina: {page.locator("#tb-lbl").inner_text()!r}'
    r.krok('nagłówek i pasek przerwy mieszczą się przy 21 seriach: „1/21 serii · ~49 min”, „Przerwa” (E5-03)', b3_napisy, 'trening-e5-03')

    def b3_seria_na_czas_po_blokadzie():
        # E5-05: seria na czas skończona przy zablokowanym ekranie: przerwa liczona od planowanego końca serii, po powrocie widać, ile minęło.
        # E1-13: błysk i duży napis na koniec przerwy
        nowy_trening([{'mode': 'time', 'sets': [(30, None), (30, None)]}])
        page.evaluate("() => { ACTIVE.ex[0].rest = 120; }")
        r.klik('#workout .chk[data-act="startWork"][data-j="0"]')
        assert page.evaluate("() => ACTIVE.timer.kind") == 'work'
        page.evaluate("() => { ACTIVE.timer.endsAt = Date.now() - 60000; }")   # koniec serii był 60 s temu (telefon był zablokowany)
        page.wait_for_function('() => ACTIVE.timer && ACTIVE.timer.kind === "rest"')
        up = page.evaluate("() => (Date.now() - (ACTIVE.timer.endsAt - ACTIVE.timer.total * 1000)) / 1000")
        assert 59.5 <= up <= 62, f'przerwa ma pokazywać ok. 60 s upływu, jest {up:.1f} s'
        assert page.evaluate("() => ACTIVE.timer.late === true && ACTIVE.timer.fired === false"), 'przerwa jeszcze trwa (120 s − 60 s)'
        assert re.fullmatch(r'Przerwa · minęło 1:0[0-3]', page.locator('#tb-lbl').inner_text()), page.locator('#tb-lbl').inner_text()
        assert 56 <= page.evaluate("() => (ACTIVE.timer.endsAt - Date.now()) / 1000") <= 61, 'zostało ok. 60 s'
        # seria odhaczona w chwili planowanego końca, nie teraz
        assert page.evaluate("() => Date.now() - ACTIVE.lastSetAt") > 55000, 'lastSetAt = planowany koniec serii'
        # normalny przebieg (bez blokady, stuknięcie „Zakończ serię” tuż po celu, F3): bez „minęło”
        page.evaluate("() => { ACTIVE.timer = null; ACT.startWork({dataset:{i:'0', j:'1'}}); ACTIVE.timer.endsAt = Date.now() - 100; }")
        page.wait_for_function('() => ACTIVE.timer && ACTIVE.timer.hit === true')
        page.evaluate('() => ACT.stopWork()')
        assert page.evaluate('() => ACTIVE.ex[0].sets[1].done === true')
        assert page.evaluate("() => ACTIVE.timer === null || !ACTIVE.timer.late"), 'bez blokady ekranu przerwa nie jest „nadrobiona”'
        # przerwa, która skończyła się w całości przy zablokowanym ekranie: od razu „koniec” z dużym napisem i błyskiem
        nowy_trening([{'mode': 'time', 'sets': [(30, None), (30, None)]}])
        r.klik('#workout .chk[data-act="startWork"][data-j="0"]')
        page.evaluate("() => { ACTIVE.timer.endsAt = Date.now() - 300000; }")
        page.wait_for_function('() => ACTIVE.timer && ACTIVE.timer.kind === "rest" && ACTIVE.timer.fired === true')
        expect(page.locator('#tbar')).to_have_class(re.compile(r'\bover\b'))
        expect(page.locator('#tbar')).to_have_class(re.compile(r'\bflash\b'))
        assert page.locator('#tb-lbl').inner_text() == 'Koniec przerwy!'
        assert float(page.evaluate("() => parseFloat(getComputedStyle(document.getElementById('tb-lbl')).fontSize)")) >= 20, 'duży napis na koniec przerwy'
        assert page.evaluate("() => document.getElementById('tb-lbl').scrollWidth <= document.getElementById('tb-lbl').clientWidth"), 'duży napis się ucina'
        # E1-13: po powrocie do karty dźwięk jest odblokowywany
        page.evaluate("() => { AC = null; document.dispatchEvent(new Event('visibilitychange')); }")
        assert page.evaluate("() => !!AC"), 'powrót do karty ma odblokować dźwięk (AudioContext)'
    r.krok('seria na czas po zablokowanym ekranie: przerwa od planowanego końca, „minęło”, błysk i duży napis, dźwięk po powrocie (E5-05, E1-13)', b3_seria_na_czas_po_blokadzie, 'trening-e5-05')

    def f3_seria_po_celu():
        # F3 (E3-17): po celu seria na czas liczy dalej (zielony pasek „Cel osiągnięty!”), „Zakończ serię” zapisuje faktyczny czas;
        # bez stuknięcia przez 60 s seria kończy się sama z czasem docelowym. Dokładne czasy i przypadki brzegowe: testy/seria_czas/test_seria_czas.py
        nowy_trening([{'mode': 'time', 'sets': [(30, None), (30, None)]}])
        r.klik('#workout .chk[data-act="startWork"][data-j="0"]')
        page.evaluate("() => { ACTIVE.timer.endsAt = Date.now() - 12000; }")   # cel minął 12 s temu: zegar pokazuje 0:42
        page.wait_for_function('() => ACTIVE.timer && ACTIVE.timer.hit === true')
        expect(page.locator('#tbar')).to_have_class(re.compile(r'\bgoal\b'))
        assert page.locator('#tb-lbl').inner_text() == 'Cel osiągnięty!'
        assert re.fullmatch(r'0:4[2-4]', page.locator('#tb-time').inner_text()), page.locator('#tb-time').inner_text()
        assert page.evaluate('() => ACTIVE.ex[0].sets[0].done') is False, 'po celu seria ma trwać do stuknięcia'
        assert page.evaluate("() => document.getElementById('tb-lbl').scrollWidth <= document.getElementById('tb-lbl').clientWidth"), 'napis po celu się ucina'
        r.klik('#tbar [data-act="stopWork"]')
        sec = page.evaluate('() => ACTIVE.ex[0].sets[0].sec')
        assert page.evaluate('() => ACTIVE.ex[0].sets[0].done') is True and 42 <= sec <= 44, f'zapis faktycznego czasu (ok. 42 s), jest {sec}'
        assert page.evaluate('() => ACTIVE.timer.kind') == 'rest' and not page.evaluate('() => !!ACTIVE.timer.late'), 'przerwa od stuknięcia'
    r.krok('seria na czas po celu: pasek „Cel osiągnięty!”, zegar liczy dalej, stuknięcie zapisuje faktyczny czas (F3, E3-17)', f3_seria_po_celu, 'trening-f3')

    def b3_ujemne():
        # E5-14: liczba poniżej zera ma własny komunikat, powyżej limitu dalej „Maksymalnie 100 powtórzeń”
        nowy_trening([{'sets': [(10, 60), (10, 60)]}])
        r.klik(pole(0, 'reps')); page.keyboard.type('-5')
        expect(page.locator('#toast')).to_contain_text('nie może być ujemna')
        assert 'Maksymalnie' not in page.locator('#toast').inner_text(), page.locator('#toast').inner_text()
        stuknij_obok()
        r.klik(pole(0, 'reps')); page.keyboard.type('150')
        expect(page.locator('#toast')).to_contain_text('Maksymalnie 100 powtórzeń')
        stuknij_obok()
    r.krok('liczba ujemna w polu powtórzeń: osobny komunikat, limit 100 bez zmian (E5-14)', b3_ujemne, 'pola-e5-14')

    def b3_wylacznik_zapasu():
        # P5: Ustawienia „Pytaj o zapas powtórzeń” (domyślnie włączone) wyłącza pytanie i zapisuje się po przeładowaniu; zdanie o dźwięku (E1-13)
        nowy_trening([{'sets': [(10, 60), (10, 60)]}], start=False)
        assert page.evaluate('() => S.settings.askRir') is True, 'domyślnie pytanie o zapas jest włączone'
        page.evaluate("() => openSheet({type:'settings'})")
        expect(page.locator('#sheet')).to_contain_text('Dźwięk nie zadziała')
        expect(page.locator('#sheet #st-rir')).to_be_checked()
        r.klik('#sheet #st-rir')
        assert page.evaluate('() => S.settings.askRir') is False
        page.reload(wait_until='load')
        assert page.evaluate('() => S.settings.askRir') is False, 'ustawienie ma przetrwać przeładowanie'
        page.evaluate("() => { S.plans = [{id:'PT', name:'Plan B1', items:[{id:'it0', exId:EX[0].id, mode:'reps', rest:60, restAfter:90, note:'', sets:[{reps:10, kg:20}, {reps:10, kg:20}]}]}]; render(); startWorkoutFrom(S.plans[0]); }")
        r.klik('#workout .chk[data-act="toggleSet"][data-j="0"]')
        page.wait_for_function('() => ACTIVE.ex[0].sets[0].done === true')
        assert page.evaluate('() => ACTIVE.rirAsk') is None, 'przy wyłączonym pytaniu rirAsk nie powstaje'
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(0)
        # włączenie z powrotem
        page.evaluate("() => { S.settings.askRir = true; }")
        r.klik('#workout .chk[data-act="toggleSet"][data-j="1"]')
        expect(page.locator('#tb-rirbox .tb-rir')).to_have_count(1)
    r.krok('Ustawienia: wyłącznik „Pytaj o zapas powtórzeń” wyłącza pytanie i zapisuje się po przeładowaniu (P5)', b3_wylacznik_zapasu, 'ustawienia-zapas')

    def b2_start_innego_planu():
        # E2-12: start innego planu przy treningu w toku z odhaczonymi seriami: trzy wyjścia
        nowy_trening([{'sets': [(10, 20), (10, 20)]}])
        page.evaluate("() => { S.plans.push({id:'PT2', name:'Plan drugi', items:[{id:'z0', exId:EX[3].id, mode:'reps', rest:60, restAfter:90, note:'', sets:[{reps:8, kg:10}]}]}); commit(); }")
        page.evaluate("() => ACT.startPlan({dataset:{plan:'PT2'}})")
        assert page.locator('#sheet [data-act="confirmOk2"]').count() == 0, 'bez odhaczonych serii nie ma „Zapisz tamten”'
        page.evaluate('() => closeSheet()')
        r.klik('#workout .chk[data-j="0"][data-act="toggleSet"]')
        page.evaluate("() => ACT.startPlan({dataset:{plan:'PT2'}})")
        expect(page.locator('#sheet .sheet-f [data-act="closeSheet"]')).to_be_visible()
        expect(page.locator('#sheet [data-act="confirmOk"]')).to_have_text('Odrzuć i zacznij nowy')
        expect(page.locator('#sheet [data-act="confirmOk2"]')).to_have_text('Zapisz tamten i zacznij nowy')
        r.klik('#sheet [data-act="confirmOk2"]')
        page.wait_for_function('() => SESS.length === 1 && ACTIVE && ACTIVE.planId === "PT2"')
        assert page.evaluate('() => SESS[0].planId') == 'PT' and page.evaluate('() => SESS[0].ex[0].sets.length') == 1, 'pierwszy trening ma być w historii z jedną serią'
        assert page.evaluate('() => ACTIVE.ex.length') == 1, 'nowy trening z planu drugiego'
        page.evaluate("() => { ACTIVE = null; saveActive(); ui.showWorkout = false; render(); renderWorkout(); }")   # kolejne kroki zaczynają bez treningu w toku
    r.krok('start innego planu przy treningu w toku: „Zapisz tamten i zacznij nowy” (E2-12)', b2_start_innego_planu, 'trening-e2-12')

    # ---- B6 (E2-05): superserie przy przestawianiu, usuwaniu własnego ćwiczenia i „Ułóż w tej kolejności” ----
    def b6_plan(n=3, ss=((0, 1),)):
        nowy_trening([{'sets': [(10, 20), (10, 20)]} for _ in range(n)], start=False)
        page.evaluate("(ss) => { ss.forEach(([a]) => { S.plans[0].items[a].ssNext = true; }); commit(); }", [list(x) for x in ss])
    def b6_flagi():
        return page.evaluate('() => S.plans[0].items.map(i => [i.id, !!i.ssNext])')
    def b6_idy():
        return page.evaluate('() => S.plans[0].items.map(i => i.id)')
    def b6_klik_plan(akcja, item, kierunek=None):
        page.evaluate("(id) => { ui.openItem = id; render(); }", item)
        sel = f'#view [data-act="{akcja}"][data-item="{item}"]' + (f'[data-dir="{kierunek}"]' if kierunek else '')
        r.klik(sel)

    def b6_plan_przesuwanie():
        # A+B w superserii, C osobno; C w górę: przeskakuje całą parę, A i B zostają parą, C nie łączy się z A
        b6_plan(3, ((0, 1),))
        zakladka('plany'); r.klik('[data-act="editPlan"]')
        b6_klik_plan('itemMove', 'it2', -1)
        assert b6_idy() == ['it2', 'it0', 'it1'] and b6_flagi() == [['it2', False], ['it0', True], ['it1', False]], f'C w górę: para A+B zostaje, C bez połączenia: {b6_flagi()}'
        # C z powrotem w dół: też przeskakuje całą parę
        b6_klik_plan('itemMove', 'it2', 1)
        assert b6_idy() == ['it0', 'it1', 'it2'] and b6_flagi() == [['it0', True], ['it1', False], ['it2', False]], f'C w dół: {b6_flagi()}'
        # członek pary (B) przesuwa się razem z całą superserią; przycisk „Niżej” wyłączony, gdy blok jest na końcu listy
        b6_klik_plan('itemMove', 'it1', 1)
        assert b6_idy() == ['it2', 'it0', 'it1'] and b6_flagi() == [['it2', False], ['it0', True], ['it1', False]], f'B w dół przesuwa całą superserię: {b6_flagi()}'
        page.evaluate("() => { ui.openItem = 'it1'; render(); }")
        assert page.locator('#view [data-act="itemMove"][data-item="it1"][data-dir="1"]').is_disabled(), 'blok na końcu: „Niżej” wyłączone'
        # dwie superserie obok siebie nie zlewają się: druga (przez swojego członka) przeskakuje pierwszą jako całość
        b6_plan(4, ((0, 1), (2, 3)))
        zakladka('plany'); r.klik('[data-act="editPlan"]')
        b6_klik_plan('itemMove', 'it3', -1)
        assert b6_idy() == ['it2', 'it3', 'it0', 'it1'] and [f for _, f in b6_flagi()] == [True, False, True, False], f'dwie pary zamieniły się miejscami: {b6_flagi()}'
    r.krok('plan: przesunięcie ćwiczenia nad połączoną parę nie łączy go z nią, superseria idzie jako całość (E2-05)', b6_plan_przesuwanie, 'plan-e2-05-przesuwanie')

    def b6_wlasne_usuniecie():
        # własne ćwiczenie jako drugie w superserii: po usunięciu z biblioteki następne dodane nie jest superserią
        b6_plan(1, ())
        page.evaluate("""() => { S.custom.push({id:'c_b6', name:'Własne B6', group:'Plecy', equipment:'Hantle', mode:'reps', steps:[], tips:[], primary:[], secondary:[], custom:true, level:''});
          S.plans[0].items[0].ssNext = true; S.plans[0].items.push(newItem('c_b6')); commit(); }""")
        assert b6_flagi()[0][1] is True and len(b6_idy()) == 2, 'przygotowanie: superseria z własnym ćwiczeniem'
        page.evaluate("() => { ACT.customDel({dataset:{id:'c_b6'}}); }")
        r.klik('[data-act="confirmOk"]')
        page.wait_for_function('() => S.plans[0].items.length === 1')
        assert b6_flagi() == [['it0', False]], f'po usunięciu własnego ćwiczenia poprzednik nie ma wiszącego połączenia: {b6_flagi()}'
        page.evaluate("() => { ACT.covAdd({dataset:{plan:'PT', id:EX[5].id}}); }")
        assert b6_flagi()[0][1] is False and len(b6_idy()) == 2 and page.evaluate('() => !S.plans[0].items[1].ssNext'), 'nowe ćwiczenie po usunięciu własnego nie jest superserią'
        # środek trójki: usunięcie środkowego własnego zostawia połączenie poprzednika z następnym (łańcuch bez dziury)
        b6_plan(3, ((0, 1), (1, 2)))
        page.evaluate("""() => { S.custom.push({id:'c_b6', name:'Własne B6', group:'Plecy', equipment:'Hantle', mode:'reps', steps:[], tips:[], primary:[], secondary:[], custom:true, level:''});
          S.plans[0].items[1].exId = 'c_b6'; commit(); ACT.customDel({dataset:{id:'c_b6'}}); }""")
        r.klik('[data-act="confirmOk"]')
        page.wait_for_function('() => S.plans[0].items.length === 2')
        assert b6_flagi() == [['it0', True], ['it2', False]], f'środek superserii usunięty: pozostałe dwa nadal para: {b6_flagi()}'
    r.krok('własne ćwiczenie: usunięcie nie zostawia wiszącej superserii u poprzednika (E2-05)', b6_wlasne_usuniecie, 'plan-e2-05-usuniecie')

    def b6_wiszace_stare():
        # stary plan z wiszącym połączeniem na ostatnim ćwiczeniu: dopisane ćwiczenie nie staje się superserią (trzy drogi dodawania)
        for akcja in ("ACT.covAdd({dataset:{plan:'PT', id:EX[5].id}})", "ACT.addToPlanGo({dataset:{plan:'PT', id:EX[6].id}})"):
            b6_plan(2, ())
            page.evaluate("() => { S.plans[0].items[1].ssNext = true; commit(); }")
            page.evaluate("() => { %s; }" % akcja)
            assert b6_flagi() == [['it0', False], ['it1', False], [b6_idy()[2], False]], f'{akcja}: wiszące połączenie wyczyszczone, nowe nie w superserii: {b6_flagi()}'
        b6_plan(2, ())
        page.evaluate("() => { S.plans[0].items[1].ssNext = true; commit(); openSheet({type:'pick', target:{kind:'plan', plan:'PT'}, q:'', group:'', sel:[EX[7].id, EX[8].id]}); }")
        r.klik('#sheet [data-act="pickAdd"]')
        page.wait_for_function('() => S.plans[0].items.length === 4')
        assert [f for _, f in b6_flagi()] == [False] * 4, f'wybór kilku ćwiczeń: żadne nie jest superserią: {b6_flagi()}'
    r.krok('stary plan z wiszącym połączeniem: dopisane ćwiczenie nie staje się superserią (E2-05)', b6_wiszace_stare, 'plan-e2-05-wiszace')

    def b6_uloz():
        # „Ułóż w tej kolejności”: ostrzeżenie przed rozłączeniem; superseria, której kolejność się nie zmienia, zostaje
        nowy_trening([{'sets': [(10, 20)]} for _ in range(4)], start=False)
        # cztery różne poziomy kolejności: od B7 zamiany wielostawowych między sobą nie są zgłaszane
        page.evaluate("() => { ['Barbell_Squat', 'Dumbbell_Flyes', 'Plank', 'Running_Treadmill'].forEach((id, i) => { S.plans[0].items[i].exId = id; }); commit(); }")
        # a) odwrócona kolejność sugerowanej, para na początku: kolejność pary się zmieni → ostrzeżenie, po zatwierdzeniu brak superserii
        page.evaluate("""() => { const p = S.plans[0], s = suggestOrder(p).sorted.map(x => x.it); p.items = s.slice().reverse(); p.items.forEach(x => x.ssNext = false);
          p.items[0].ssNext = true; delete p.orderOk; commit(); }""")
        page.evaluate("() => ACT.orderApply({dataset:{plan:'PT'}})")
        expect(page.locator('#sheet [data-act="confirmOk"]')).to_be_visible()
        assert page.evaluate('() => S.plans[0].items.some(i => i.ssNext)'), 'przed potwierdzeniem nic się nie zmienia'
        page.evaluate('() => closeSheet()')
        assert page.evaluate('() => S.plans[0].items.some(i => i.ssNext)'), 'anulowanie zostawia superserię'
        page.evaluate("() => ACT.orderApply({dataset:{plan:'PT'}})")
        r.klik('[data-act="confirmOk"]')
        assert not page.evaluate('() => S.plans[0].items.some(i => i.ssNext)'), 'po potwierdzeniu superserie rozłączone'
        # b) para, która po ułożeniu nadal stoi obok siebie w tej samej kolejności: zostaje, bez ostrzeżenia
        page.evaluate("""() => { const p = S.plans[0], s = suggestOrder(p).sorted.map(x => x.it); p.items = [s[3], s[0], s[1], s[2]]; p.items.forEach(x => x.ssNext = false);
          p.items[1].ssNext = true; delete p.orderOk; commit(); window.__ids = [p.items[1].id, p.items[2].id]; }""")
        page.evaluate("() => ACT.orderApply({dataset:{plan:'PT'}})")
        assert page.locator('#sheet [data-act="confirmOk"]').count() == 0, 'nic nie rozłączamy, więc bez ostrzeżenia'
        assert page.evaluate("() => { const it = S.plans[0].items; const a = it.findIndex(x => x.id === window.__ids[0]); return !!it[a].ssNext && it[a + 1].id === window.__ids[1]; }"), 'para o niezmienionej kolejności została superserią'
        assert page.evaluate('() => S.plans[0].items.filter(i => i.ssNext).length') == 1, 'jedna superseria'
    r.krok('„Ułóż w tej kolejności”: ostrzeżenie przed rozłączeniem, niezmienione superserie zostają (E2-05)', b6_uloz, 'plan-e2-05-uloz')

    def b6_trening_przesuwanie():
        # trening: to samo przestawianie, z trwającą przerwą timer zostaje przy swoim ćwiczeniu
        nowy_trening([{'sets': [(10, 60), (10, 60)]} for _ in range(3)])
        page.evaluate("() => { ACTIVE.ex[0].ssNext = true; saveActive(); renderWorkout(); }")
        keys = page.evaluate('() => ACTIVE.ex.map(x => x.key)')
        r.klik('#workout .chk[data-j="0"][data-act="toggleSet"]')   # superseria: po pierwszym ćwiczeniu przerwy nie ma, dopiero po rundzie
        r.klik(f'#workout .chk[data-wk="{keys[1]}"][data-j="0"][data-act="toggleSet"]')
        page.wait_for_function('() => ACTIVE.timer')
        key_t = page.evaluate('() => { const T = ACTIVE.timer; return T.kind === "work" ? ACTIVE.ex[T.i].key : T.focus != null ? ACTIVE.ex[T.focus].key : null; }')
        def menu_move(klucz, d):
            # karta może być zwinięta, więc rozwijamy ją i menu przez stan interfejsu (przyciski wMove i tak klikamy naprawdę)
            page.evaluate("(k) => { ui.wOpen = ui.wOpen || {}; ui.wOpen[k] = true; ui.wMenu = k; renderWorkout(); }", klucz)
            r.klik(f'#workout [data-act="wMove"][data-wk="{klucz}"][data-dir="{d}"]')
        menu_move(keys[2], -1)
        assert page.evaluate('() => ACTIVE.ex.map(x => x.key)') == [keys[2], keys[0], keys[1]], 'trening: C przeskakuje całą parę'
        assert page.evaluate('() => ACTIVE.ex.map(x => !!x.ssNext)') == [False, True, False], 'trening: A+B nadal para, C bez połączenia'
        nowy = page.evaluate('() => { const T = ACTIVE.timer; return T.kind === "work" ? ACTIVE.ex[T.i].key : T.focus != null ? ACTIVE.ex[T.focus].key : null; }')
        assert nowy == key_t, 'timer zostaje przy swoim ćwiczeniu po przestawieniu'
        # członek pary w dół: cała superseria przechodzi pod C
        page.evaluate("(k) => { ui.wOpen = ui.wOpen || {}; ui.wOpen[k] = true; ui.wMenu = k; renderWorkout(); }", keys[1])
        assert page.locator(f'#workout [data-act="wMove"][data-wk="{keys[1]}"][data-dir="1"]').first.is_disabled(), 'trening: superseria na końcu listy, „Niżej” wyłączone także dla jej członka'
        menu_move(keys[0], -1)
        assert page.evaluate('() => ACTIVE.ex.map(x => x.key)') == [keys[0], keys[1], keys[2]] and page.evaluate('() => ACTIVE.ex.map(x => !!x.ssNext)') == [True, False, False], 'trening: para w górę jako całość'
        nowy = page.evaluate('() => { const T = ACTIVE.timer; return T.kind === "work" ? ACTIVE.ex[T.i].key : T.focus != null ? ACTIVE.ex[T.focus].key : null; }')
        assert nowy == key_t, 'timer zostaje przy swoim ćwiczeniu także po przesunięciu pary'
        page.evaluate("() => { ACTIVE = null; saveActive(); ui.showWorkout = false; render(); renderWorkout(); }")   # kolejne kroki zaczynają bez treningu w toku
    r.krok('trening: przestawianie nie łączy ćwiczeń, superseria idzie jako całość, timer zostaje przy swoim ćwiczeniu (E2-05)', b6_trening_przesuwanie, 'trening-e2-05')


    def kopia_przed_i_po():
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        stan = json.loads((REPO / 'testy' / 'zapis' / 'kopia_stan.json').read_text(encoding='utf-8'))
        przed = json.loads((REPO / 'testy' / 'zapis' / 'kopia_przed.json').read_text(encoding='utf-8'))
        page.evaluate('(fx) => { S = normalize(fx.state); SESS = sortSess(fx.sessions); render(); }', stan)
        r.klik('[data-act="openSettings"]')
        r.klik('[data-act="exportPrep"]')
        page.wait_for_function("document.querySelector('#exp') && document.querySelector('#exp').value.length > 10")
        po = json.loads(page.input_value('#exp')); po.pop('exported')
        assert json.dumps(po, sort_keys=True, ensure_ascii=False) == json.dumps(przed, sort_keys=True, ensure_ascii=False), 'eksport kopii różni się od eksportu z main'
        # import kopii z main do pustego stanu: ten sam stan i historia
        page.evaluate('() => { S = blankState(); SESS = []; }')   # arkusz Ustawień zostaje otwarty (ma pole „Przywróć z kopii”)
        page.fill('#imp', json.dumps({**przed, 'exported':'2026-11-14T00:00:00.000Z'}, ensure_ascii=False))
        r.klik('[data-act="importAsk"]')
        r.klik('[data-act="confirmOk"]')
        page.wait_for_function("SESS.length === 2")
        wynik = page.evaluate('() => ({plany:S.plans.map(p => p.id), custom:S.custom.map(c => c.id), ust:S.settings, sesje:SESS.map(s => s.id), tab:Array.isArray(S.plans), bezU:S.plans.every(p => !("u" in p))})')
        assert wynik['plany'] == [p['id'] for p in przed['state']['plans']] and wynik['custom'] == ['cx1'] and sorted(wynik['sesje']) == ['s1', 's2'], f'import kopii: {wynik}'
        assert wynik['ust'] == przed['state']['settings'] and wynik['tab'] and wynik['bezU'], f'import kopii (ustawienia/tablica): {wynik}'
        b4 = page.evaluate('() => { const it = S.plans[0].items[0]; return [it.id, it.kgAt, it.sets[0].bReps]; }')
        assert b4 == ['i1', 1794000000000, 8], f'import kopii: kgAt i cel bazowy (B4) mają przejść bez utraty: {b4}'
    r.krok('kopia zapasowa: eksport i import jak przed zmianą (porównanie z main)', kopia_przed_i_po, 'kopia-po-imporcie')

    # ---- D7 (E1-15, E7-03): kopia do pliku i eksport CSV w Ustawieniach ----
    def kopia_plik_csv():
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        stan = json.loads((REPO / 'testy' / 'zapis' / 'kopia_stan.json').read_text(encoding='utf-8'))
        page.evaluate('(fx) => { S = normalize(fx.state); SESS = sortSess(fx.sessions); render(); }', stan)
        r.klik('[data-act="openSettings"]')
        expect(page.get_by_role('button', name='Przygotuj kopię')).to_be_visible()
        r.klik('[data-act="exportPrep"]')
        page.wait_for_function("document.querySelector('#exp') && document.querySelector('#exp').value.length > 10")
        for przycisk in ('Zapisz kopię do pliku', 'Kopiuj tekst', 'Treningi (CSV)', 'Dieta (CSV)'):
            expect(page.get_by_role('button', name=przycisk)).to_be_visible()
        with page.expect_download() as dl:
            r.klik('[data-act="exportFile"][data-what="treningi"]')
        assert dl.value.suggested_filename.endswith('.csv'), 'eksport treningów do CSV'
        with page.expect_download() as dl:
            r.klik('[data-act="exportFile"][data-what="kopia"]')
        assert dl.value.suggested_filename.endswith('.json'), 'kopia do pliku'
        expect(page.locator('#bk-box')).to_contain_text('Ostatnia kopia do pliku')
        page.locator('#sheet').evaluate('(el) => { el.scrollTop = el.scrollHeight; }')
        expect(page.get_by_role('button', name='Wybierz plik kopii')).to_be_visible()
    r.krok('kopia zapasowa: zapis do pliku, eksport CSV i wybór pliku w Ustawieniach (D7)', kopia_plik_csv, 'kopia-plik-csv')

    # ---- D7 (E6-05): pełna pamięć przeglądarki – jeden komunikat, aplikacja działa dalej ----
    def pamiec_pelna():
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        page.evaluate("() => { window.__setItem = Storage.prototype.setItem; Storage.prototype.setItem = function(){ throw new DOMException('pełna', 'QuotaExceededError'); }; }")
        page.evaluate("() => { saveSession({id:'pelna1', date:new Date().toISOString(), dur:60, planName:'P', dayName:'P', ex:[]}); render(); }")
        expect(page.locator('#toast')).to_contain_text('Pamięć tej przeglądarki jest pełna')
        assert page.evaluate("() => SESS.length") == 1, 'trening zostaje w pamięci aplikacji mimo pełnej pamięci przeglądarki'
        r.klik('[data-act="openSettings"]')
        expect(page.get_by_role('button', name='Przygotuj kopię')).to_be_visible()
        page.evaluate("() => { Storage.prototype.setItem = window.__setItem; }")
    r.krok('pamięć przeglądarki pełna: komunikat, aplikacja działa dalej (D7, E6-05)', pamiec_pelna, 'pamiec-pelna')

    # ---- B5 (E5-12): ekran główny pokazuje plan na dziś ----
    def b5_ustaw(nazwy, sesje, aktywny=False):
        """Czysta strona, plany o podanych nazwach (id = P0, P1, …), SESS z listy planId (od najnowszego); None = trening bez planu."""
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        page.reload(wait_until='load')
        page.evaluate("""([nazwy, sesje, aktywny]) => {
          S.plans = nazwy.map((n, k) => ({id:'P' + k, name:n, items:[{id:'i' + k, exId:EX[k].id, mode:'reps', rest:60, restAfter:90, note:'', sets:[{reps:10, kg:20}]}]}));
          SESS = sesje.map((pid, k) => ({id:'s' + k, date:new Date(Date.now() - (k + 1) * 864e5).toISOString(), dur:1800, planId:pid, planName:pid || '', dayId:pid, dayName:pid ? 'Plan' : 'Trening', ex:[{exId:EX[0].id, name:'x', mode:'reps', sets:[{reps:10, kg:20}]}]}));
          if (aktywny) startWorkoutFrom(S.plans[0]);
          render();
        }""", [nazwy, sesje, aktywny])
    def b5_dzis():
        k = page.locator('.today')
        return k.locator('.today-n').inner_text() if k.count() else None
    def b5_dzis_a_b_c():
        b5_ustaw(['A', 'B', 'C'], ['P0'])
        assert b5_dzis() == 'B', f'po treningu A ma być „Dziś: B”, jest {b5_dzis()}'
        expect(page.locator('.today')).to_contain_text('Dziś')
        expect(page.locator('.today')).to_contain_text('jeszcze nie trenowany')
        assert page.locator('.today [data-act="startPlan"]').get_attribute('data-plan') == 'P1'
        w = page.locator('.today [data-act="startPlan"]').bounding_box()
        assert w['height'] >= 44 and w['width'] >= 44, f'pole dotyku Start: {w}'
        assert page.locator('.plan [data-act="startPlan"]').count() == 2 and page.locator('.plan [data-plan="P1"]').count() == 0, 'pozostałe plany bez planu z karty'
        expect(page.locator('.sec-h', has_text='Pozostałe plany')).to_be_visible()
        r.klik('.today [data-act="startPlan"]')
        page.wait_for_function('() => ACTIVE && ACTIVE.planId === "P1"')
    r.krok('plan na dziś: A, B, C i ostatni trening z A daje „Dziś: B” (E5-12)', b5_dzis_a_b_c, 'dzis-b')
    def b5_po_ostatnim():
        b5_ustaw(['A', 'B', 'C'], ['P2', 'P0'])
        assert b5_dzis() == 'A', f'po treningu C wraca A, jest {b5_dzis()}'
        expect(page.locator('.today')).to_contain_text('ostatnio ')   # A była 2 dni temu
    r.krok('plan na dziś: po treningu C wraca A', b5_po_ostatnim, 'dzis-a')
    def b5_usuniety():
        b5_ustaw(['A', 'B', 'C'], ['P1', 'P0', 'P2'])
        page.evaluate("() => { S.plans = S.plans.filter(p => p.id !== 'P1'); commit(); }")   # ostatni trening z usuniętego planu: najdawniej trenowany = C
        assert b5_dzis() == 'C', f'po usunięciu planu z ostatniego treningu ma być najdawniej trenowany (C), jest {b5_dzis()}'
        page.evaluate("() => { SESS[0].planId = null; SESS[0].dayId = null; render(); }")   # ostatni trening bez planu
        assert b5_dzis() == 'C', f'trening bez planu: {b5_dzis()}'
        page.evaluate("() => { S.plans = S.plans.filter(p => p.id === 'P0'); commit(); }")   # został jeden plan: bez karty, jak dotąd
        assert b5_dzis() is None and page.locator('.plan [data-act="startPlan"]').count() == 1, 'jeden plan: ekran jak dotąd'
        expect(page.locator('.sec-h', has_text='Wybierz plan')).to_be_visible()
    r.krok('plan na dziś: usunięty plan z ostatniego treningu, trening bez planu, jeden plan', b5_usuniety, 'dzis-usuniety')
    def b5_bez_historii():
        b5_ustaw(['A', 'B', 'C'], [])
        assert b5_dzis() == 'A', f'bez historii pierwszy plan, jest {b5_dzis()}'
        expect(page.locator('.today')).to_contain_text('jeszcze nie trenowany')
    r.krok('plan na dziś: bez historii pierwszy plan', b5_bez_historii, 'dzis-bez-historii')
    def b5_dlugie_nazwy():
        d = 'Bardzo_długa_nazwa_planu_bez_spacji_' * 4
        b5_ustaw([d, 'B', 'C'], ['P2'])
        assert b5_dzis() == d, 'długa nazwa na karcie'
        assert page.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth'), 'przewijanie w bok przy długiej nazwie planu'
        w = page.locator('.today [data-act="startPlan"]').bounding_box()
        assert w['x'] + w['width'] <= page.viewport_size['width'], 'przycisk Start poza ekranem'
    r.krok('plan na dziś: długa nazwa planu, brak przewijania w bok', b5_dlugie_nazwy, 'dzis-dluga-nazwa')
    def b5_trwajacy():
        b5_ustaw(['A', 'B', 'C'], ['P0'], aktywny=True)
        page.evaluate('() => { ui.showWorkout = false; renderWorkout(); render(); }')
        assert b5_dzis() is None, 'przy trwającym treningu bez karty „Dziś”'
        expect(page.locator('.live')).to_be_visible()
        page.evaluate('() => { ACTIVE = null; saveActive(); ui.showWorkout = false; render(); renderWorkout(); }')
    r.krok('plan na dziś: trwający trening, ekran jak dotąd', b5_trwajacy, 'dzis-trwajacy')

    # ---- D1: Postępy i podsumowanie (długie nazwy, masa ciała, dwa rodzaje serii, dwa wystąpienia; strażnicy: NaN, undefined, przewijanie w bok) ----
    def d1_dane():
        page.goto(BASE + '/', wait_until='load')
        page.evaluate('() => localStorage.clear()')
        page.reload(wait_until='load')
        page.evaluate("""() => {
          const day = n => new Date(Date.now() - (60 - n) * 864e5).toISOString();
          const E = (exId, ...sets) => ({exId, name:exId, mode:'reps', n:sets.length, sets:sets.map(([kg, reps]) => ({kg, reps}))});
          const T = (exId, ...sec) => ({exId, name:exId, mode:'time', sets:sec.map(s => ({sec:s, kg:null}))});
          const bar = [[[50, 30], [50, 30]], [[60, 8]], [[62.5, 8]], [[65, 8]], [[67.5, 8]], [[70, 8]], [[72.5, 1], [60, 12]]];
          const pull = [[[null, 8], [null, 8], [null, 8]], [[null, 9]], [[5, 6]], [[5, 7]], [[10, 5]], [[10, 5]], [[12.5, 6], [null, 10]]];
          SESS = bar.map((b, i) => ({id:'d' + i, date:day(i * 7), dur:3000, planId:'P', planName:'FBW A', dayId:'P', dayName:'FBW A', ex:[E('Barbell_Squat', ...b), E('Pullups', ...pull[i]),
            i < 2 ? E('Plank', [null, 20], [null, 20]) : T('Plank', 40 + i, 45 + i), E('Barbell_Bench_Press_-_Medium_Grip', [60, 8]), E('Barbell_Bench_Press_-_Medium_Grip', [80 + i, 5], [80 + i, 5])]})).reverse();
          ui.tab = 'historia'; ui.hist = 'postepy'; ui.progRange = 'all'; location.hash = 'historia'; render();
        }""")
        expect(page.locator('#progex')).to_be_visible()
    def d1_postepy(ex, kafel, tekst, wykresy):
        def f():
            page.locator('#progex').select_option(ex)
            t = page.locator('#view .tile', has=page.locator('.l', has_text=kafel)).first
            expect(t).to_be_visible()
            for x in tekst:
                expect(page.locator('#view')).to_contain_text(x)
            expect(page.locator('#view .chart svg')).to_have_count(wykresy)
        return f
    r.krok('D1: dane do Postępów', d1_dane)
    r.krok('D1: Postępy, sztanga (długa seria nie fałszuje 1RM)', d1_postepy('Barbell_Squat', 'Szacowany max (1RM)', ['88,5', 'szacowanego maksimum'], 2), 'd1-postepy-sztanga')
    r.krok('D1: Postępy, masa ciała z obciążeniem (bez 1RM)', d1_postepy('Pullups', 'Najwięcej dodatkowo', ['+12,5×6', 'dodatkowe obciążenie'], 2), 'd1-postepy-podciaganie')
    r.krok('D1: Postępy, ćwiczenie raz na powtórzenia, raz na czas (bez NaN i undefined)', d1_postepy('Plank', 'Najdłuższa seria', ['2 treningi na powtórzenia'], 1), 'd1-postepy-deska')
    r.krok('D1: Postępy, ćwiczenie dwa razy w treningu', d1_postepy('Barbell_Bench_Press_-_Medium_Grip', 'Najcięższa seria', ['60×8, 86×5, 86×5'], 2), 'd1-postepy-dwa-razy')
    def d1_podsumowanie():
        page.evaluate("() => openSheet({type:'summary', id:'d6'})")
        expect(page.locator('#sheet .sum-row')).to_have_count(4)
        for x in ('Rekord ciężaru: 72,5 kg × 1', 'Rekord dodatkowego obciążenia: +12,5 kg × 6', 'Rekord powtórzeń: 10 powt.', 'Rekord czasu: 51 s', '1RM to szacowane maksimum'):
            expect(page.locator('#sheet')).to_contain_text(x)
    r.krok('D1: podsumowanie treningu (osobne rekordy, jeden wiersz na ćwiczenie)', d1_podsumowanie, 'd1-podsumowanie')
    def d1_przerwany():
        page.evaluate("""() => { sheets.length = 0; renderSheet();
          S.plans = [{id:'P', name:'Test', items:[{id:'i', exId:'Barbell_Squat', mode:'reps', rest:60, restAfter:90, note:'', sets:[{reps:10, kg:null}, {reps:10, kg:null}, {reps:10, kg:null}]}]}];
          SESS = [{id:'p', date:new Date(Date.now() - 864e5).toISOString(), dur:600, planId:'P', planName:'Test', dayId:'P', dayName:'Test', ex:[{exId:'Barbell_Squat', name:'x', mode:'reps', n:3, sets:[{kg:60, reps:10}]}]}];
          startWorkoutFrom(S.plans[0]); }""")
        expect(page.locator('#workout .wex .prog').first).to_contain_text('nie wszystkie powtórzenia')
        page.evaluate('() => { ACTIVE = null; saveActive(); ui.showWorkout = false; render(); renderWorkout(); }')
    r.krok('D1: przerwany trening (1 z 3 serii) nie daje rady „spróbuj więcej”', d1_przerwany, 'd1-przerwany')

    # ---- D3: historia (E2-13, E2-14, E2-16, E6-03) ----
    def d3_start(js):
        page.evaluate('() => { sheets.length = 0; renderSheet(); ui.histN = 0; ui.calOff = 0; ui.progRange = "all"; ' + js + ' ui.hist = "treningi"; location.hash = "historia"; render(); }')
    D3_SESS = """window.d3 = (id, ago, ...ex) => ({id, date:new Date(Date.now() - ago * 864e5 - 36e5).toISOString(), dur:1800, planId:'P3', planName:'Plan D3', dayId:'P3', dayName:'Plan D3',
        ex:ex.length ? ex : [{exId:'Barbell_Squat', name:'x', mode:'reps', n:2, sets:[{reps:8, kg:10}, {reps:8, kg:10}]}]});"""
    sed = lambda i, j, f: page.locator(f'#sheet input[data-bind="sedSet"][data-i="{i}"][data-j="{j}"][data-f="{f}"]')
    pytanie = lambda: expect(page.locator('#sheet h2')).to_have_text('Odrzucić zmiany?')
    edycja = lambda: expect(page.locator('#sheet h2')).to_have_text('Edycja treningu')

    def nad_arkuszem():
        # stuknięcie w przyciemnione tło nad arkuszem
        x, y = page.viewport_size['width'] / 2, 12
        assert page.evaluate('([x, y]) => document.elementFromPoint(x, y).className', [x, y]) == 'scrim', 'w tym miejscu nie ma tła arkusza'
        page.touchscreen.tap(x, y)

    def otworz_edycje():
        r.klik('.sess'); r.klik('#sheet [data-act="sedOpen"]'); edycja()

    def d3_odrzuc():
        d3_start(D3_SESS + " SESS = [d3('e1', 0)];")
        otworz_edycje()
        data, czas = [page.locator(f'#sheet input[data-bind="sedMeta"][data-f="{f}"]').bounding_box() for f in ('date', 'dur')]
        assert data['x'] + data['width'] <= czas['x'], f'pole daty wchodzi na pole czasu: {data} / {czas}'
        nad_arkuszem(); ukryte('#sheet-wrap')   # bez zmian: zamyka się bez pytania
        otworz_edycje()
        r.klik(sed(0, 0, 'kg')); page.keyboard.type('15')
        nad_arkuszem(); pytanie()
        r.zrzut('d3-pytanie')
        r.klik(page.locator('#sheet .sheet-f button', has_text='Nie'))
        edycja(); expect(sed(0, 0, 'kg')).to_have_value('15')
        r.klik('#sheet .sheet-h [data-act="closeSheet"]'); pytanie()
        page.keyboard.press('Escape'); edycja()
        page.keyboard.press('Escape'); pytanie()
        r.klik('#sheet [data-act="confirmOk"]'); ukryte('#sheet-wrap')
        assert page.evaluate('() => SESS[0].ex[0].sets.map(s => s.kg)') == [10, 10], 'odrzucone zmiany nie mogą trafić do treningu'
        otworz_edycje(); r.klik(sed(0, 0, 'reps')); page.keyboard.type('9')
        r.klik('#sheet [data-act="sedCancel"]'); pytanie(); r.klik('#sheet [data-act="confirmOk"]')
        expect(page.locator('#sheet [data-act="sedOpen"]')).to_be_visible()   # „Anuluj” + „Odrzuć” wraca do podglądu
        zamknij()
        otworz_edycje(); page.fill('#sheet input[data-f="dur"]', '45'); nad_arkuszem(); pytanie()
        r.klik('#sheet [data-act="confirmOk"]'); ukryte('#sheet-wrap')
    r.krok('D3 (E2-14): niezapisane zmiany w edycji treningu – tło, „X”, Esc i „Anuluj” pytają „Odrzucić zmiany?”', d3_odrzuc, 'd3-po-odrzuceniu')

    def wybierz_cwiczenie(ex):
        r.klik(f'#sheet [data-act="pickToggle"][data-id="{ex}"]'); r.klik('#pickAddBtn')

    def d3_dodaj_cwiczenie():
        d3_start(D3_SESS + " SESS = [d3('e1', 0)];")
        otworz_edycje()
        r.klik('#sheet [data-act="sedAddEx"]'); wybierz_cwiczenie('Barbell_Curl'); edycja()
        expect(page.locator('#sheet .sed-ex')).to_have_count(2)
        r.klik(sed(1, 0, 'kg')); page.keyboard.type('20')
        r.klik(sed(1, 0, 'reps')); page.keyboard.type('10')
        r.klik('#sheet [data-act="sedAddSet"][data-i="1"]')
        r.klik(sed(1, 1, 'kg')); page.keyboard.press('Backspace'); r.klik('#sheet .sed-row.head >> nth=0')
        r.klik(sed(1, 1, 'reps')); page.keyboard.type('0')
        r.zrzut('d3-edycja-z-nowym-cwiczeniem')
        r.klik('#sheet [data-act="sedSave"]')
        expect(page.locator('#toast')).to_contain_text('Pominięto 1 pustą serię')
        ex = page.evaluate('() => SESS[0].ex[1]')
        assert ex == {'exId': 'Barbell_Curl', 'name': ex['name'], 'mode': 'reps', 'n': 2, 'sets': [{'reps': 10, 'kg': 20}]}, f'dodane ćwiczenie w zapisie: {ex}'
        assert page.evaluate("() => LS.get(lsKey('sessions'))[0].ex.length") == 2, 'dodane ćwiczenie nie trafiło do pamięci'
        expect(page.locator('#sheet .set-list')).to_have_count(2)
        zamknij()
    r.krok('D3 (E2-13): „Dodaj ćwiczenie” w edycji zapisanego treningu, komunikat o pominiętej pustej serii', d3_dodaj_cwiczenie, 'd3-po-dodaniu-cwiczenia')

    def d3_recznie():
        d3_start(D3_SESS + """ S.plans = [{id:'P3', name:'Plan D3', items:[{id:'i1', exId:'Barbell_Squat', mode:'reps', rest:60, restAfter:90, note:'', sets:[{reps:5, kg:40}, {reps:5, kg:40}, {reps:5, kg:40}]}]}];
            SESS = [d3('e1', 0), d3('e0', 20, {exId:'Barbell_Squat', name:'x', mode:'reps', n:3, sets:[{reps:8, kg:50}, {reps:8, kg:50}, {reps:8, kg:55}]})];""")
        tydzien = page.evaluate('() => { const d = new Date(Date.now() - 7 * 864e5); d.setHours(18, 30, 0, 0); return localDT(d.toISOString()); }')
        r.klik('#view [data-act="manNew"]')
        page.fill('#sheet input[data-bind="manDate"]', page.evaluate('() => localDT(new Date(Date.now() + 2 * 864e5).toISOString())'))
        r.klik('#sheet [data-act="manGo"][data-plan="P3"]')
        expect(page.locator('#toast')).to_contain_text('nie może być w przyszłości')
        page.fill('#sheet input[data-bind="manDate"]', tydzien)
        r.zrzut('d3-recznie-wybor')
        r.klik('#sheet [data-act="manGo"][data-plan="P3"]')
        expect(page.locator('#sheet h2')).to_have_text('Nowy trening')
        assert [sed(0, j, 'kg').input_value() for j in range(3)] == ['50', '50', '55'], 'ciężary jak przy starcie treningu (z ostatniego przed datą)'
        assert [sed(0, j, 'reps').input_value() for j in range(3)] == ['5'] * 3, 'powtórzenia z planu'
        nad_arkuszem(); ukryte('#sheet-wrap')   # nic nie zmienione: bez pytania
        r.klik('#view [data-act="manNew"]'); page.fill('#sheet input[data-bind="manDate"]', tydzien)
        r.klik('#sheet [data-act="manGo"]:not([data-plan])')
        expect(page.locator('#sheet .sed-ex')).to_have_count(0)
        r.klik('#sheet [data-act="sedSave"]')
        expect(page.locator('#toast')).to_contain_text('co najmniej jedną serię')
        r.klik('#sheet [data-act="sedAddEx"]'); wybierz_cwiczenie('Barbell_Squat')
        nad_arkuszem(); pytanie(); r.klik(page.locator('#sheet .sheet-f button', has_text='Nie'))
        r.klik(sed(0, 0, 'kg')); page.keyboard.type('500')
        r.klik(sed(0, 0, 'reps')); page.keyboard.type('6')
        r.klik('#sheet [data-act="sedAddSet"][data-i="0"]')
        r.zrzut('d3-recznie-formularz')
        r.klik('#sheet [data-act="sedSave"]')
        expect(page.locator('#toast')).to_contain_text('Trening dodany')
        expect(page.locator('#sheet .set-list span')).to_have_count(2)
        expect(page.locator('#sheet')).not_to_contain_text('0 min')
        zamknij()
        expect(page.locator('.sess')).to_have_count(3)
        s = page.evaluate('() => SESS[1]')   # na liście między dzisiejszym a sprzed 20 dni
        assert list(s) == ['id', 'date', 'dur', 'planId', 'planName', 'dayId', 'dayName', 'ex'], f'pola zapisu jak w zwykłym treningu: {list(s)}'
        assert (s['dur'], s['planId'], s['planName'], s['dayId'], s['dayName']) == (0, None, '', None, 'Trening'), s
        assert s['ex'][0]['sets'] == [{'reps': 6, 'kg': 200}] * 2 and s['ex'][0]['n'] == 2, f'limit 200 kg i serie: {s["ex"]}'
        assert page.evaluate("() => LS.get(lsKey('sessions')).length") == 3, 'ręczny trening nie trafił do pamięci'
        assert page.evaluate('d => localDT(d)', s['date']) == tydzien, 'data ręcznego treningu'
        r.zrzut('d3-historia-po-dodaniu')
        if page.evaluate('d => new Date(d).getMonth() !== new Date().getMonth()', s['date']):
            r.klik('[data-act="calNav"][data-d="-1"]')
        expect(page.locator(f'.cal-g [data-act="sessOpen"][data-id="{s["id"]}"]')).to_be_visible()
        r.klik('[data-act="hist"][data-v="postepy"]'); page.locator('#progex').select_option('Barbell_Squat')
        expect(page.locator('#view .tile', has=page.locator('.l', has_text='Treningi')).locator('.v')).to_have_text('3')
        expect(page.locator('#view .tbl')).to_contain_text('200×6')
        # plan: zapis ma id i nazwę planu jak trening rozpoczęty z planu
        r.klik('[data-act="hist"][data-v="treningi"]'); r.klik('#view [data-act="manNew"]'); r.klik('#sheet [data-act="manGo"][data-plan="P3"]')
        r.klik('#sheet [data-act="sedSave"]')
        s = page.evaluate('() => SESS[0]')
        assert (s['planId'], s['dayId'], s['planName'], s['dayName'], s['ex'][0]['n'], len(s['ex'][0]['sets'])) == ('P3', 'P3', 'Plan D3', 'Plan D3', 3, 3), s
        zamknij()
        d3_start('SESS = [];')
        expect(page.locator('#view')).to_contain_text('Jeszcze pusto'); widoczne('#view [data-act="manNew"]')
    r.krok('D3 (E2-13): „Dodaj trening ręcznie” (data, plan albo pusty), ten sam zapis i limity; widać w Historii, kalendarzu i Postępach', d3_recznie, 'd3-recznie-pusta-historia')

    def postepy_d3(js):
        d3_start(D3_SESS + js + " ui.progEx = 'Barbell_Squat';")
        r.klik('[data-act="hist"][data-v="postepy"]')
        expect(page.locator('#view .chart svg').first).to_be_visible()
    slupki = lambda: page.evaluate("() => [...document.querySelectorAll('#view .chart svg path[fill=\"var(--accent)\"]')].map(p => { const b = p.getBBox(); return [b.x, b.width]; })")

    def d3_os_dat():
        postepy_d3(" SESS = [d3('o3', 7), d3('o2', 98), d3('o1', 105)];")
        for co, xs in (('linia', page.evaluate("() => [...document.querySelectorAll('#view .chart svg circle:not(.hl)')].map(c => +c.getAttribute('cx'))")),
                       ('słupki', [x + w / 2 for x, w in slupki()])):
            assert len(xs) == 3, f'{co}: {xs}'
            stosunek = (xs[2] - xs[1]) / (xs[1] - xs[0])
            assert 12 < stosunek < 14, f'{co}: odstępy 7 i 91 dni mają się mieć jak 1:13, jest 1:{stosunek:.2f} ({xs})'
        expect(page.locator('#view .chart-card h3').nth(1)).to_have_text('Objętość: kg × powtórzenia')
    r.krok('D3 (E2-16): oś wykresów Postępów według dat (tydzień i trzy miesiące przerwy)', d3_os_dat, 'd3-os-dat')

    def d3_jeden_dzien():
        postepy_d3(" const o = h => { const d = new Date(Date.now() - 5 * 864e5); d.setHours(h, 0, 0, 0); return d.toISOString(); }; SESS = [{...d3('j2', 5), date:o(13)}, {...d3('j1', 5), date:o(11)}];")
        w = page.evaluate("""() => { const svg = document.querySelector('#view .chart svg'); return {W:+svg.getAttribute('width'), xs:[...svg.querySelectorAll('circle:not(.hl)')].map(c => +c.getAttribute('cx')),
            osX:[...svg.querySelectorAll('text')].filter(t => +t.getAttribute('y') > 180).map(t => [t.textContent, +t.getAttribute('x'), t.getAttribute('text-anchor')]),
            dzien:fmtDate(SESS[0].date)}; }""")
        pole, srodek = w['W'] - 62, 46 + (w['W'] - 62) / 2
        assert len(w['xs']) == 2 and abs((w['xs'][1] - w['xs'][0]) - pole * 2 / 24) < 1, f'2 godziny to 1/12 doby, nie cała szerokość: {w}'
        assert abs(sum(w['xs']) / 2 - srodek) < 1, f'punkty jednego dnia na środku: {w}'
        assert len(w['osX']) == 1 and w['osX'][0][0] == w['dzien'] and w['osX'][0][2] == 'middle' and abs(w['osX'][0][1] - srodek) < 1, f'jedna data na środku osi: {w}'
    r.krok('D3: wykres liniowy z punktami z niecałej doby – wyśrodkowany, nie na całą szerokość', d3_jeden_dzien, 'd3-jeden-dzien')

    def d3_zero():
        zapisane = lambda: page.evaluate('() => SESS[0].ex.map(e => e.sets)')
        pytanie0 = lambda co: expect(page.locator('#sheet h2')).to_have_text(f'Zapisać jako 0 {co}?')
        # stare zapisane serie z 0 (i bez powtórzeń) nie blokują zapisu i zostają bez zmian
        d3_start(D3_SESS + " SESS = [d3('z1', 0, {exId:'Barbell_Squat', name:'x', mode:'reps', n:3, sets:[{reps:0, kg:20}, {reps:null, kg:30}, {reps:8, kg:10}]})];")
        otworz_edycje(); r.klik(sed(0, 2, 'reps')); page.keyboard.type('9'); r.klik('#sheet [data-act="sedSave"]')
        expect(page.locator('#sheet [data-act="sedOpen"]')).to_be_visible()
        assert zapisane() == [[{'reps': 0, 'kg': 20}, {'reps': None, 'kg': 30}, {'reps': 9, 'kg': 10}]], zapisane()
        # zmieniona seria bez powtórzeń: pytanie; „Wróć” zostawia edycję, nic nie zapisane
        r.klik('#sheet [data-act="sedOpen"]'); r.klik(sed(0, 2, 'reps')); page.keyboard.press('Backspace'); r.klik('#sheet .sed-row.head')
        r.klik('#sheet [data-act="sedSave"]'); pytanie0('powtórzeń')
        r.zrzut('d3-pytanie-o-zero')
        r.klik(page.locator('#sheet .sheet-f button', has_text='Wróć'))
        edycja(); expect(sed(0, 2, 'reps')).to_have_value('')
        assert zapisane()[0][2] == {'reps': 9, 'kg': 10}, zapisane()
        r.klik('#sheet [data-act="sedSave"]'); pytanie0('powtórzeń'); r.klik('#sheet [data-act="confirmOk"]')
        expect(page.locator('#toast')).to_contain_text('Zmiany zapisane')
        expect(page.locator('#sheet [data-act="sedOpen"]')).to_be_visible()
        assert zapisane()[0][2] == {'reps': 0, 'kg': 10}, zapisane()
        zamknij()
        # nowy trening ręczny: sam ciężar / same kilogramy w serii na czas
        for ex, co, pole_ in (('Barbell_Squat', 'powtórzeń', 'reps'), ('Plank', 'sekund', 'sec')):
            d3_start('SESS = [];')
            r.klik('#view [data-act="manNew"]'); r.klik('#sheet [data-act="manGo"]:not([data-plan])')
            r.klik('#sheet [data-act="sedAddEx"]'); wybierz_cwiczenie(ex)
            r.klik(sed(0, 0, 'kg')); page.keyboard.type('15'); r.klik('#sheet [data-act="sedSave"]'); pytanie0(co)
            assert page.evaluate('SESS.length') == 0, 'przed odpowiedzią nic się nie zapisuje'
            r.klik('#sheet [data-act="confirmOk"]')
            expect(page.locator('#toast')).to_contain_text('Trening dodany')
            assert zapisane() == [[{pole_: 0, 'kg': 15}]] and page.evaluate('SESS.length') == 1, zapisane()
            zamknij()
    r.krok('D3: nowa lub zmieniona seria z ciężarem bez powtórzeń / sekund – pytanie „Zapisać jako 0?”, stare serie nie blokują', d3_zero, 'd3-po-zerze')

    def d3_duzo():
        for ile, co, tytul in ((130, 3, 'suma w tygodniu'), (130, 1, 'suma w tygodniu'), (400, 4, 'suma w miesiącu'), (900, 4, 'suma w kwartale')):
            postepy_d3(f" SESS = Array.from({{length:{ile}}}, (_, i) => d3('m' + i, i * {co}));")
            b = slupki()
            assert len(b) > 5, f'{ile} co {co} dni: {len(b)} słupków'
            zle = [(p, n) for p, n in zip(b, b[1:]) if n[0] < p[0] + p[1] + 0.5]
            assert not zle, f'{ile} treningów co {co} dni: słupki nachodzą na siebie: {zle[:3]}'
            szer = page.evaluate("() => +document.querySelectorAll('#view .chart svg')[1].getAttribute('width')")
            assert min(w for _, w in b) >= 2.4 and b[0][0] >= 45.9 and b[-1][0] + b[-1][1] <= szer - 15.9, f'słupki poza wykresem albo za wąskie: {b[:2]} {b[-1]} / {szer}'
            expect(page.locator('#view .chart-card h3').nth(1)).to_contain_text(tytul)
            suma = page.evaluate("() => { const s = [...CHARTS.values()].find(c => c.type === 'bar'); return [s.pts.reduce((a, p) => a + p.y, 0), barGroups(s.pts, 250).pts.reduce((a, p) => a + p.y, 0)]; }")
            assert suma[0] == suma[1] == ile * 160, f'suma słupków po zgrupowaniu: {suma}'
            if ile == 130:
                r.zrzut(f'd3-slupki-130-co-{co}')
        postepy_d3(" SESS = Array.from({length:130}, (_, i) => d3('m' + i, i * 3));")
        page.locator('#view .chart').nth(1).scroll_into_view_if_needed()
        box = page.locator('#view .chart').nth(1).bounding_box()
        page.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        expect(page.locator('#view .chart').nth(1).locator('.ctip')).to_contain_text('tydzień od')
    r.krok('D3 (E2-16): 130 i więcej treningów – słupki sumowane po tygodniach / miesiącach, nie nachodzą na siebie', d3_duzo, 'd3-slupki-dymek')

    def d3_lista():
        d3_start(D3_SESS + " SESS = Array.from({length:300}, (_, i) => d3('l' + i, i));")
        expect(page.locator('.sess')).to_have_count(30)
        w_miesiacu = page.evaluate('() => SESS.filter(s => new Date(s.date).getMonth() === new Date().getMonth() && new Date(s.date).getFullYear() === new Date().getFullYear()).length')
        expect(page.locator('.cal-f b').first).to_have_text(str(w_miesiacu))
        for _ in range(3):
            r.klik('[data-act="calNav"][data-d="-1"]')
        dawniej = page.evaluate('() => { const m = new Date(new Date().getFullYear(), new Date().getMonth() - 3, 1); return SESS.filter(s => { const d = new Date(s.date); return d.getMonth() === m.getMonth() && d.getFullYear() === m.getFullYear(); }).length; }')
        assert dawniej >= 28, f'dane testowe: w miesiącu sprzed 3 miesięcy {dawniej} treningów'
        expect(page.locator('.cal-f b').first).to_have_text(str(dawniej))   # starsze miesiące w kalendarzu liczone w całości mimo krótkiej listy
        przycisk = page.locator('[data-act="histMore"]')
        expect(przycisk).to_have_text('Pokaż starsze (270)')
        przycisk.scroll_into_view_if_needed()
        r.zrzut('d3-lista-30')
        r.klik(przycisk)
        expect(page.locator('.sess')).to_have_count(60)
        expect(przycisk).to_have_text('Pokaż starsze (240)')
        assert page.evaluate('() => scrollY') > 500, 'po „Pokaż starsze” lista nie wraca na górę'
        r.klik('[data-act="hist"][data-v="postepy"]'); page.locator('#progex').select_option('Barbell_Squat')
        expect(page.locator('#view .tile', has=page.locator('.l', has_text='Treningi')).locator('.v')).to_have_text('300')
    r.krok('D3 (E6-03): 300 treningów – lista pokazuje 30 i „Pokaż starsze”, kalendarz i Postępy liczą wszystkie', d3_lista, 'd3-lista')

    def d5_karta():
        d1_dane()
        page.evaluate("() => openSheet({type:'ex', id:'Barbell_Squat'})")
        expect(page.locator('#sheet [data-yt] .yt-big')).to_be_visible()   # E6-02: sama miniatura, film czeka na stuknięcie
        assert page.evaluate("() => !window.YT && !document.querySelector('script[src*=\"youtube.com\"]')"), 'karta sama ładuje YouTube'
        historia = page.locator('#sheet .ex-hist')
        expect(historia.locator('.tbl tbody tr')).to_have_count(5)
        expect(historia.locator('.tile').first).to_contain_text('72,5')
        expect(historia.locator('.chart svg')).to_have_count(1)
        historia.evaluate("el => el.scrollIntoView({block:'start'})")
    r.krok('D5: karta ćwiczenia z historią (miniatura filmu, rekord, 5 treningów, mały wykres)', d5_karta, 'd5-karta-historia')

    # ---- D8: „wstecz” i zamykanie arkuszy (E5-04, E6-09c) ----
    def cicho():   # kolejka historii (hQ) opróżniona, nic nie czeka na history.go()
        page.wait_for_timeout(60)
        page.wait_for_function('() => !hPend && !hQ.length && !hQd')

    def wstecz():
        page.evaluate('() => history.back()'); cicho()

    typy = lambda: page.evaluate('() => sheets.map(s => s.type)')

    def d8_wstecz_arkusze():
        nowy_trening([{'sets': [(10, 20)]}], start=False)   # świeża karta: za nią nie ma nic, gest „wstecz” nie ma prawa wyjść ze strony
        page.evaluate('() => { window.__zywa = 1; }')
        adres = page.evaluate('() => location.href'); n0 = page.evaluate('() => history.length')
        r.klik('[data-act="openSettings"]'); cicho()
        assert typy() == ['settings'] and page.evaluate('() => history.state && history.state.n') == 1, 'otwarcie arkusza nie dodało wpisu historii'   # długość historii bywa obcięta (limit 50 wpisów), więc patrzymy na stan wpisu
        wstecz(); ukryte('#sheet-wrap')
        assert page.evaluate('() => [window.__zywa, location.href]') == [1, adres], 'gest „wstecz” wyszedł ze strony'
        page.evaluate("() => { openSheet({type:'settings'}); openSheet({type:'ex', id:'Barbell_Squat'}); }"); cicho()
        wstecz(); assert typy() == ['settings'], f'przy dwóch arkuszach zamknął się nie górny: {typy()}'
        wstecz(); ukryte('#sheet-wrap')
        assert page.evaluate('() => [window.__zywa, location.href]') == [1, adres]
        # zamknięcie przyciskiem usuwa wpis: stan historii wraca do wyjściowego, „Naprzód” nie otwiera już nic
        r.klik('[data-act="openSettings"]'); cicho(); r.klik('#sheet [data-act="closeSheet"]'); ukryte('#sheet-wrap'); cicho()
        assert page.evaluate('() => history.state') is None, 'po zamknięciu przyciskiem zostaje wpis nakładki'
        page.evaluate('() => history.forward()'); cicho(); assert typy() == [] and page.evaluate('() => history.state') is None, '„Naprzód” po zamknięciu coś otworzył'
        # Esc, tło i „Gotowe” też sprzątają wpis
        for jak in ('esc', 'tlo'):
            r.klik('[data-act="openSettings"]'); cicho()
            if jak == 'esc': page.keyboard.press('Escape')
            else: page.evaluate("() => document.querySelector('#sheet-wrap .scrim').click()")
            ukryte('#sheet-wrap'); cicho(); assert page.evaluate('() => history.state') is None, f'po zamknięciu ({jak}) zostaje wpis'
    r.krok('D8 (E5-04): „wstecz” zamyka arkusz (górny z dwóch), nie wychodzi ze strony; zamknięcie przyciskiem, Esc i tłem usuwa wpis', d8_wstecz_arkusze)

    def d8_wstecz_zakladki():
        nowy_trening([{'sets': [(10, 20)]}], start=False)
        n0 = page.evaluate('() => history.length')
        zakladka('plany'); cicho()
        for _ in range(10):
            r.klik('[data-act="openSettings"]'); cicho(); r.klik('#sheet [data-act="closeSheet"]'); ukryte('#sheet-wrap'); cicho()
        assert page.evaluate('() => history.length') <= n0 + 2, 'wpisy po 10 otwarciach i zamknięciach się namnażają'
        wstecz()
        expect(page.locator('#tabbar a[href="#trening"]')).to_have_attribute('aria-current', 'page')   # jeden krok = jedna zakładka, bez pustych kroków
        assert page.evaluate('() => [location.hash, history.state]') == ['', None] or page.evaluate('() => location.hash') in ('', '#trening')
    r.krok('D8 (E5-04): 10 × otwórz i zamknij arkusz przyciskiem, potem „wstecz” = jedna zmiana zakładki', d8_wstecz_zakladki)

    def d8_wstecz_trening():
        nowy_trening([{'sets': [(10, 20), (10, 20)]}])
        cicho(); assert page.evaluate('() => ui.showWorkout && history.length') >= 2
        wstecz(); ukryte('#workout')
        assert page.evaluate('() => !!ACTIVE && !ui.showWorkout'), 'wstecz odrzucił trening zamiast go zwinąć'
        expect(page.locator('[data-act="openWorkout"]').first).to_be_visible()
        r.klik('[data-act="openWorkout"]'); expect(page.locator('#workout .wex').first).to_be_visible(); cicho()
        page.evaluate("() => openSheet({type:'ex', id:'Barbell_Squat'})"); cicho()
        wstecz(); assert typy() == [] and page.evaluate('() => ui.showWorkout'), 'wstecz przy arkuszu nad treningiem ma zamknąć tylko arkusz'
        wstecz(); assert page.evaluate('() => !!ACTIVE && !ui.showWorkout')
        # po odświeżeniu trening wraca otwarty; „wstecz” znów go zwija, a nie wychodzi ze strony
        r.klik('[data-act="openWorkout"]'); cicho()
        page.reload(wait_until='load'); expect(page.locator('#workout .wex').first).to_be_visible(); cicho()
        page.evaluate('() => { window.__zywa = 1; }'); wstecz()
        assert page.evaluate('() => [window.__zywa, !!ACTIVE, ui.showWorkout]') == [1, True, False], 'po odświeżeniu „wstecz” nie zwinął treningu'
        # koniec treningu przy otwartym arkuszu zakończenia zamyka oba wpisy
        r.klik('[data-act="openWorkout"]'); cicho(); page.evaluate("() => { openSheet({type:'finish', upd:false}); }"); cicho()
        page.evaluate('() => endWorkout()'); cicho()
        assert page.evaluate('() => [HD, !!(history.state && history.state.dz === HTOKEN)]') == [0, False], 'po zakończeniu treningu zostały wpisy nakładek'   # wpis z przed odświeżenia ma inny żeton: to zwykły wpis
    r.krok('D8 (E5-04): „wstecz” zwija trening (zostaje w toku), zamyka arkusz nad nim, działa po odświeżeniu; koniec treningu sprząta wpisy', d8_wstecz_trening)

    def d8_kalkulator():
        nowy_trening([{'sets': [(10, 20)]}], start=False)
        zakladka('dieta')
        dane = "{sex:'m', by:'2000', h:'180', pal:'1.55', goal:'utr', kg:'80'}"
        def otworz():
            page.evaluate("() => { DIET.prof = null; ACT.dietCalc(); topSheet().f = %s; }" % dane); cicho()
            assert typy()[-1] == 'dietCalc'
        def sprawdz(jak):
            prof = page.evaluate('() => DIET.prof')
            assert prof and prof.get('by') == 2000 and prof.get('h') == 180, f'profil kalkulatora niezapisany po zamknięciu ({jak}): {prof}'
        for jak in ('X', 'tło', 'Esc', 'Anuluj', 'wstecz', 'clearSheets', 'pod innym arkuszem'):
            if jak == 'pod innym arkuszem':
                page.evaluate("() => { DIET.prof = null; openSheet({type:'dietGoals', tab:'n', f:{k:'', b:'', w:'', t:''}, fT:{k:'', b:'', w:'', t:''}}); ACT.dietCalc(); topSheet().f = %s; }" % dane); cicho()
            else:
                otworz()
            if jak == 'X': r.klik('#sheet .sheet-h [data-act="closeSheet"]')
            elif jak == 'tło': page.evaluate("() => document.querySelector('#sheet-wrap .scrim').click()")
            elif jak == 'Esc': page.keyboard.press('Escape')
            elif jak == 'Anuluj': r.klik('#sheet .dc-f [data-act="closeSheet"]')
            elif jak == 'wstecz': wstecz()
            else: page.evaluate('() => { clearSheets(); renderSheet(); }')
            cicho(); sprawdz(jak)
            page.evaluate('() => { clearSheets(); renderSheet(); }'); cicho()
    r.krok('D8 (E6-09c): kalkulator diety zapisuje profil po zamknięciu każdym sposobem', d8_kalkulator)

    # ---- D8: fokus (E6-07, E5-07) ----
    def d8_fokus_render():
        nowy_trening([{'sets': [(10, 20)]}], start=False)
        zakladka('cwiczenia')
        pole = page.locator('#exq'); pole.fill('wios'); pole.focus()
        page.evaluate("() => { const e = document.getElementById('exq'); e.setSelectionRange(1, 3); }")
        stan = lambda: page.evaluate("() => { const e = document.activeElement; return [e.id, e.selectionStart, e.selectionEnd, e.value]; }")
        assert stan() == ['exq', 1, 3, 'wios']
        page.evaluate("() => { document.getElementById('exq').dataset.stare = '1'; render(); }")
        assert page.evaluate("() => document.getElementById('exq').dataset.stare") is None, 'render() nie przerysował pola – test nic nie sprawdza'
        assert stan() == ['exq', 1, 3, 'wios'], f'po render() fokus albo kursor zginęły: {stan()}'
        # pole bez id (po atrybutach): nazwa ćwiczenia w edytorze planu
        zakladka('plany'); page.evaluate("() => { S.plans = [{id:'P8', name:'Plan osiem', items:[]}]; ui.planId = 'P8'; render(); }")
        nazwa = page.locator('#pn-P8'); nazwa.focus(); page.evaluate("() => document.getElementById('pn-P8').setSelectionRange(2, 2)")
        page.evaluate("() => render()")
        assert page.evaluate("() => [document.activeElement.id, document.activeElement.selectionStart]") == ['pn-P8', 2]
        # render() bez pola w fokusie nie kradnie fokusu
        page.evaluate("() => { document.activeElement.blur(); render(); }")
        assert page.evaluate("() => document.activeElement.tagName") == 'BODY'
        # przy otwartym arkuszu render() pod spodem nie oddaje fokusu polu w widoku (zabrałby go z arkusza)
        zakladka('cwiczenia'); page.locator('#exq').focus()
        page.evaluate("() => { openSheet({type:'settings'}); render(); }")
        assert page.evaluate("() => document.activeElement.id") != 'exq', 'render() oddał fokus polu pod arkuszem'
        page.evaluate('() => { clearSheets(); renderSheet(); }')
    r.krok('D8 (E6-07): render() przy fokusie w polu zostawia fokus i kursor', d8_fokus_render)

    def d8_lista_kont():
        nowy_trening([{'sets': [(10, 20)]}], start=False)
        page.evaluate("""() => { FB.collection = () => 0; FB.db = {}; FB.onSnapshot = (ref, cb) => { window.__fcb = cb; return () => {}; }; watchFolders();
          FOLDER = {id:'a', name:'Ala'}; window.__dok = (n) => ({docs:[{id:'a', data:() => ({name:n, pin:true})}, {id:'b', data:() => ({name:'Bob', pin:true})}], metadata:{fromCache:false, hasPendingWrites:false}}); }""")
        zakladka('cwiczenia'); page.locator('#exq').fill('x'); page.locator('#exq').focus()
        page.evaluate("() => { document.getElementById('exq').dataset.stare = '1'; __fcb(__dok('Ala')); }")   # lista kont zmieniła się u kogoś innego
        assert page.evaluate("() => document.getElementById('exq').dataset.stare") == '1', 'nasłuch listy kont przerysował widok po wejściu na konto'
        assert page.evaluate("() => document.activeElement.id") == 'exq'
        page.evaluate("() => { document.getElementById('exq').dataset.stare = '1'; __fcb(__dok('Ala Nowa')); }")   # zmiana nazwy własnego konta: pasek aplikacji ma ją pokazać, więc widok się rysuje
        assert page.evaluate("() => [FOLDER.name, document.getElementById('exq').dataset.stare]") == ['Ala Nowa', None]
        page.evaluate("() => { FOLDER = null; document.getElementById('exq').dataset.stare = '1'; __fcb(__dok('Ala Nowa')); }")   # bez konta (wybór konta) lista jest widoczna: jej zmiana rysuje widok
        assert page.evaluate("() => document.getElementById('exq').dataset.stare") is None, 'bez konta zmiana listy nie odświeża widoku'
    r.krok('D8 (E6-07): zmiana listy kont po wejściu na konto nie przerysowuje widoku', d8_lista_kont)

    def d8_pin_fokus():
        nowy_trening([{'sets': [(10, 20)]}], start=False)
        akt = lambda: page.evaluate('() => document.activeElement.id')
        # fokus ustawiony od razu (w tym samym wywołaniu co otwarcie okna), bez opóźnienia – tylko tak iPhone otwiera klawiaturę
        assert page.evaluate("() => { FOLDER = {id:'f1', name:'Test'}; ACT.pinChange(); return document.activeElement.id; }") == 'pin0', 'zmiana PIN-u: pole bez fokusu od razu'
        assert page.evaluate("() => { clearSheets(); renderSheet(); ACT.pinSetOwn(); return document.activeElement.id; }") == 'pin1', 'ustawienie PIN-u: pole bez fokusu od razu'
        assert page.evaluate("() => { clearSheets(); renderSheet(); FOLDERS = [{id:'f2', name:'Dwa', pin:true}]; askPin({id:'f2', name:'Dwa'}); return document.activeElement.id; }") == 'pin1', 'PIN przy wejściu: pole bez fokusu od razu'
        assert page.evaluate("() => { clearSheets(); renderSheet(); openShareImport(''); return document.activeElement.id; }") == 'shcode', 'kod planu: pole bez fokusu od razu'
        page.evaluate('() => { clearSheets(); renderSheet(); }')
    r.krok('D8 (E5-07): pola PIN-u i kodu planu dostają fokus od razu', d8_pin_fokus)

    def d8_wejscie_na_konto():
        nowy_trening([{'sets': [(10, 20)]}], start=False)
        # wejście na konto z listy: baza odpowiada z opóźnieniem, a pole PIN-u ma fokus już w obsłudze stuknięcia
        page.evaluate("""() => { window.__wej = {gen:null, wolanie:0, otwarte:[]};
          FOLDERS = [{id:'f2', name:'Dwa', pin:true, gen:1}]; FB.uid = 'u1'; FB.db = {}; FB.doc = () => 0;
          FB.getDoc = () => { __wej.wolanie++; return new Promise(res => setTimeout(() => res({exists:() => __wej.gen !== null, data:() => ({gen:__wej.gen})}), 500)); };
          window.openFolder = f => { __wej.otwarte.push(f.id); }; }""")
        assert page.evaluate("() => { ACT.folderOpen({dataset:{id:'f2'}}); return [document.activeElement.id, topSheet().type]; }") == ['pin1', 'pin'], 'pole PIN-u bez fokusu w obsłudze stuknięcia (przed odpowiedzią bazy)'
        page.wait_for_timeout(800)
        assert page.evaluate('() => [__wej.wolanie, __wej.otwarte, topSheet() && topSheet().type]') == [1, [], 'pin'], 'brak dostępu: okno PIN-u ma zostać'
        # PIN zmieniony na innym urządzeniu: to samo okno dostaje napis o zmianie
        page.evaluate("() => { __wej.gen = 0; ACT.folderOpen({dataset:{id:'f2'}}); }"); page.wait_for_timeout(800)
        assert page.evaluate('() => topSheet().changed === true') and 'zmieniony na innym urządzeniu' in page.locator('#sheet').inner_text()
        # dostęp już jest (ta sama generacja): okno się zamyka, konto się otwiera
        page.evaluate("() => { __wej.gen = 1; ACT.folderOpen({dataset:{id:'f2'}}); }"); page.wait_for_timeout(800)
        assert page.evaluate('() => [__wej.otwarte, sheets.length]') == [['f2'], 0], 'po odpowiedzi „jest dostęp” okno PIN-u ma zniknąć, a konto się otworzyć'
        # zamknięte okno w czasie oczekiwania: odpowiedź niczego nie otwiera
        page.evaluate("() => { __wej.otwarte = []; LS.del(accKey('f2')); ACT.folderOpen({dataset:{id:'f2'}}); clearSheets(); renderSheet(); }"); page.wait_for_timeout(800)
        assert page.evaluate('() => [__wej.otwarte, sheets.length]') == [[], 0]
    r.krok('D8 (E5-07): wejście na konto – okno PIN-u od razu z fokusem, po odpowiedzi bazy tylko dopasowane', d8_wejscie_na_konto)

    # ---- D8: komunikaty (E5-11) ----
    def d8_komunikaty():
        nowy_trening([{'sets': [(10, 20)]}], start=False)
        czasy = page.evaluate("() => [toastMs('Zapisano.'), toastMs('x'.repeat(60)), toastMs('x'.repeat(200))]")
        assert czasy[0] == 2600 and 2600 < czasy[1] < czasy[2] <= 8000, f'czas komunikatu ma zależeć od długości: {czasy}'
        # błąd zapisu: nie znika po 2,6 s ani po 7 s, dopóki go nie stuknąć; stuknięcie go zamyka
        page.evaluate("() => toastErr('Nie udało się zapisać zmian na koncie. Spróbuję ponownie.')")
        page.wait_for_timeout(2900)
        expect(page.locator('#toast.show.err')).to_have_count(1)
        pole = page.locator('#toast').bounding_box(); assert pole['height'] >= 44, f'komunikat błędu za niski do stuknięcia: {pole}'
        assert page.evaluate("() => document.getElementById('toast').getAttribute('role')") == 'alert'
        # zwykły komunikat nie zasłania widocznego błędu: czeka i pokazuje się po jego zamknięciu
        page.evaluate("() => toast('Zapisano.')")
        expect(page.locator('#toast.err')).to_contain_text('Nie udało się zapisać')
        page.evaluate("() => { window.__ev = []; for (const n of ['pointerdown', 'pointerup', 'touchstart', 'touchend', 'mousedown', 'mouseup', 'click']) document.addEventListener(n, e => window.__ev.push([n, e.target && (e.target.id || e.target.tagName), e.defaultPrevented, typeof SW !== 'undefined' ? !!SW.eat : null, typeof SW !== 'undefined' ? !!SW.open : null]), true); const o = ACT.toastClose; ACT.toastClose = (...a) => { window.__ev.push(['ACT.toastClose']); return o(...a); }; }")
        r.klik('#toast')
        try: expect(page.locator('#toast.show')).to_contain_text('Zapisano.', timeout=3000)
        except AssertionError as e:
            diag = page.evaluate("() => { const t = document.getElementById('toast'), b = t.getBoundingClientRect(), el = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return JSON.stringify({cls:t.className, txt:t.textContent, act:t.dataset.act || null, errOn:toastErrOn, q:!!toastQ, rect:[b.left, b.top, b.width, b.height], hit:el && (el.id || el.tagName + '.' + el.className)}); }")
            ev = page.evaluate("() => window.__ev.map(x => x.join(':')).join(' ')")
            raise AssertionError('toast po stuknięciu: zdarzenia=' + ev + ' stan=' + diag) from e
        assert page.evaluate("() => [document.getElementById('toast').getAttribute('role'), document.getElementById('toast').classList.contains('err')]") == ['status', False], 'po błędzie role ma wrócić do status'
        page.evaluate("() => toastErr('Błąd 2.')"); r.klik('#toast'); expect(page.locator('#toast.show')).to_have_count(0)
        # kod techniczny tylko w Ustawieniach, w komunikacie jest słowo „konto”, bez „bazy” i „folderu”
        page.evaluate("() => { dietWarned = false; dietListenErr({code:'unavailable'}); }")
        tekst = page.locator('#toast').inner_text()
        assert 'konto' in tekst or 'kontem' in tekst, tekst
        assert not re.search(r'unavailable|kod|baz|folder', tekst, re.I), f'w komunikacie jest kod albo „baza”: {tekst}'
        r.klik('#toast')
        page.evaluate("() => { techErr('zapis planów', {code:'aborted'}); openSheet({type:'settings'}); }")
        expect(page.locator('#sheet')).to_contain_text('aborted')
        page.evaluate("() => { zFailed('x', true, {code:'deadline-exceeded'}); }")
        assert page.evaluate("() => lastErr.code") == 'deadline-exceeded', 'zFailed nie zapisuje kodu błędu'
        page.evaluate("() => { clearTimeout(zRetryT); sheets.length = 0; clearSheets(); renderSheet(); openSheet({type:'settings'}); }")
        expect(page.locator('#sheet')).to_contain_text('deadline-exceeded')
        page.evaluate('() => { clearSheets(); renderSheet(); }')
    r.krok('D8 (E5-11): błąd zapisu zostaje do stuknięcia, czas komunikatu zależy od długości, kod techniczny tylko w Ustawieniach', d8_komunikaty)
    def d5_wlasne():
        page.evaluate('() => { sheets.length = 0; renderSheet(); ACT.customNew(); }')
        page.locator('#sheet #cf-name').fill('Maszyna testowa')
        r.klik('#sheet details.cf-mus summary')
        r.klik('#sheet [data-act="cfMus"][data-r="primary"][data-m="klatka piersiowa"]')
        r.klik('#sheet [data-act="cfMus"][data-r="secondary"][data-m="triceps"]')
        expect(page.locator('#sheet .cf-sum')).to_have_text('główne: klatka piersiowa · pomocnicze: triceps')
        r.zrzut('d5-wlasne-formularz')
        r.klik('#sheet [data-act="customSave"]')
        expect(page.locator('#sheet-wrap')).to_be_hidden()
        assert page.evaluate('() => { const c = S.custom[S.custom.length - 1]; return [c.primary, c.secondary]; }') == [['klatka piersiowa'], ['triceps']]
        page.evaluate("() => openSheet({type:'swap', ctx:'p', plan:'x', item:'x', exId:'Barbell_Bench_Press_-_Medium_Grip'})")
        expect(page.locator('#sheet .exlist').first).to_contain_text('Maszyna testowa')
    r.krok('D5 (E7-04, E3-22): własne ćwiczenie z wyborem mięśni i na liście zamienników', d5_wlasne, 'd5-wlasne-zamiennik')

    # ---- na koniec: krótkie odczekanie i jeszcze raz strażnicy (późny pageerror) ----
    def pozno():
        page.wait_for_timeout(1500)
    r.krok('koniec: odczekanie i ponowna kontrola strażników', pozno, 'koniec')


def uruchom_silnik(pw, silnik, args, strona_html):
    wyniki = []
    typ = getattr(pw, silnik)
    opcje = {}
    if silnik == 'chromium':
        chrome = args.chrome or os.environ.get('DZIENNIK_CHROME') or ('/usr/bin/google-chrome' if not os.environ.get('CI') and Path('/usr/bin/google-chrome').exists() else None)
        if chrome:
            opcje['executable_path'] = chrome
        opcje['args'] = ['--no-sandbox']
    try:
        browser = typ.launch(**opcje)
    except PWError as e:
        powod = str(e).splitlines()[0]
        if args.wymagaj_wszystkich or os.environ.get('CI'):
            return [(f'{silnik}', False, f'silnik nie uruchomiony: {powod}')]
        print(f'  {silnik}: POMINIĘTO (silnik niedostępny lokalnie: {powod})')
        return [(f'{silnik}', None, 'pominięto')]
    try:
        konfiguracje = [(urz, motyw, ctx_opcje, False) for urz, ctx_opcje in urzadzenia(pw).items() for motyw in MOTYWY]
        if silnik == 'chromium':   # jedna konfiguracja na prawdziwej stronie z web/ (a nie z wersji testowej)
            konfiguracje.append(('390x844 · web/', 'jasny', urzadzenia(pw)['390x844'], True))
        for urz, motyw, ctx_opcje, web in konfiguracje:
            schemat = MOTYWY[motyw]
            nazwa = f'{silnik} · {urz} · {motyw}'
            print(f'  [{nazwa}]')
            ctx = browser.new_context(color_scheme=schemat, locale='pl-PL', **ctx_opcje)
            page = ctx.new_page()
            katalog = Path(args.zrzuty) / f'{silnik}-{re.sub(r"[^0-9A-Za-z]+", "-", urz)}-{motyw}'
            r = Przebieg(page, nazwa, strona_html, katalog, schemat, web)
            t = time.time()
            try:
                scenariusz(r)
                if web:
                    print(f'    (web/: próby połączenia z Firebase odcięte: {len(r.firebase)})')
                wyniki.append((nazwa, True, f'{time.time() - t:.1f} s' + (f', znane błędy: {len(r.znane)}' if r.znane else '')))
            except Porazka as e:
                print('    BŁĄD ' + str(e))
                wyniki.append((nazwa, False, str(e)))
            finally:
                ctx.close()
    finally:
        browser.close()
    return wyniki


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--silniki', default='chromium,webkit')
    ap.add_argument('--zrzuty', default=str(KATALOG / 'zrzuty'))
    ap.add_argument('--chrome', default=None, help='ścieżka do Chrome (lokalnie /usr/bin/google-chrome)')
    ap.add_argument('--wymagaj-wszystkich', action='store_true', help='niedostępny silnik = błąd (w Actions, CI=true, jest to domyślne)')
    args = ap.parse_args()
    t0 = time.time()
    strona = zbuduj()
    wyniki = []
    with sync_playwright() as pw:
        for silnik in args.silniki.split(','):
            print(f'Silnik: {silnik}')
            wyniki += uruchom_silnik(pw, silnik.strip(), args, strona)
    print('\nPodsumowanie:')
    for nazwa, ok, opis in wyniki:
        print(f'  {"OK     " if ok else "POMINIĘTO" if ok is None else "BŁĄD   "} {nazwa}  {opis if ok is not True else opis}')
    zle = [w for w in wyniki if w[1] is False]
    if not any(w[1] for w in wyniki) and not zle:
        print('Żadna konfiguracja nie została uruchomiona (brak dostępnych silników).')
        sys.exit(1)
    print(f'Czas: {time.time() - t0:.0f} s, konfiguracji: {sum(1 for w in wyniki if w[1] is not None)}, błędnych: {len(zle)}')
    sys.exit(1 if zle else 0)


if __name__ == '__main__':
    main()
