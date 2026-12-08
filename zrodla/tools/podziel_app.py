"""Dzieli jednoplikowy zrodla/src/app.html na szkielet, style i pliki skryptu – zawsze tak samo.

Skrypt jest deterministyczny: z DOWOLNEJ wersji jednoplikowego app.html (np. z gałęzi pull requesta) odtwarza ten sam podział.
Granice plików to stabilne znaczniki, nie numery linii: plik zaczyna się w linii, która zaczyna się od podanego tekstu
(zwykle komentarz-nagłówek sekcji). Lista granic (BOUNDS) jest tuż poniżej – to jedyne miejsce, które trzeba zmienić,
gdy ktoś zmieni nazwę nagłówka albo chcemy przesunąć granicę.

Wynik (domyślnie w zrodla/src/):
  app.html          – szkielet (HTML + znaczniki /*__APP_CSS__*/ i /*__APP_JS__*/ zamiast stylów i głównego skryptu)
  app.css           – style strony
  app/NN-nazwa.js   – główny skrypt, pliki sklejane w kolejności numerów (build.py i build_web.py)
Przed zapisem skrypt skleja wynik z powrotem i porównuje z wejściem co do bajta; przy różnicy niczego nie zapisuje.

Użycie (z katalogu repozytorium):
  python3 -I zrodla/tools/podziel_app.py                      # dzieli zrodla/src/app.html (musi być jednoplikowy), nadpisuje wynik w zrodla/src/
  python3 -I zrodla/tools/podziel_app.py WEJŚCIE.html --out KATALOG   # wynik do innego katalogu (np. do porównań i do scalania trójstronnego)
  python3 -I zrodla/tools/podziel_app.py --sprawdz WEJŚCIE.html       # tylko sprawdza, że podział jest możliwy (nic nie zapisuje)
UWAGA: zapis do katalogu, w którym app.html jest już podzielonym szkieletem (np. zrodla/src/ na podzielonym main), nadpisałby go wersją z wejścia
i po cichu cofnął zmiany scalone po podziale. Skrypt odmawia, chyba że podasz --nadpisz (tylko do katalogów tymczasowych).
Zmiany z gałęzi na podzielony main przenosi się trójstronnie: patrz CLAUDE.md, „Pliki kodu strony (E1)”.
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))   # zrodla/ (przy `python3 -I` katalog skryptu nie jest w ścieżce importu)
from budowanie import SRC, CSS_MARK, JS_MARK   # znaczniki w szkielecie – te same, których szuka build
STYLE_OPEN = '<style>\n'
STYLE_END = '/*__ANIM_CSS__*/\n</style>'         # style zaczynają się po <style>, kończą przed wstawką stylów animacji
SCRIPT_OPEN = "<script>\n'use strict';\n"          # główny skrypt strony
SCRIPT_CLOSE = '</script>\n'                        # ostatnia linia pliku

# (nazwa pliku, początek linii, od której zaczyna się plik). Pierwszy plik zaczyna się od początku skryptu.
# Kolejność = kolejność kodu w skrypcie; nic nie jest przestawiane. Znacznik musi pasować do dokładnie jednej linii.
BOUNDS = [
    ('01-dane-stan.js',      "'use strict';"),
    ('02-zapis.js',          '/* ====================== zapis: konto claude.ai'),
    ('03-plany.js',          '/* ====================== render główny'),
    ('04-cwiczenia.js',      '/* ---------- ĆWICZENIA ----------'),
    ('05-historia.js',       '/* ---------- edycja zapisanego treningu'),
    ('06-plany-ocena.js',    '/* ---------- zamiennik ćwiczenia'),
    ('07-wykresy.js',        '/* ---------- tempo progresu i zastój'),
    ('08-arkusze.js',        '/* ====================== arkusze'),
    ('09-trening.js',        '/* ====================== TRYB TRENINGU'),
    ('10-akcje.js',          '/* ====================== akcje'),
    ('11-dieta.js',          '/* ====================== DIETA'),
    ('12-dieta-baza.js',     '/* ---------- wspólna baza (foods/{ean}), Open Food Facts i skaner'),
    ('13-dieta-akcje.js',    '/* ---------- akcje ---------- */'),
]


def fail(msg):
    sys.exit('BŁĄD: ' + msg)


def find_line(text, start, end, prefix, name):
    """Indeks początku jedynej linii w text[start:end], która zaczyna się od prefix."""
    hits = [m.start() for m in re.finditer('^' + re.escape(prefix), text[start:end], re.M)]
    if len(hits) != 1:
        fail('znacznik pliku %s (%r) pasuje do %d linii (ma pasować do dokładnie jednej). Zmień BOUNDS w %s.'
             % (name, prefix, len(hits), os.path.relpath(__file__)))
    return start + hits[0]


def split(text):
    """Zwraca (szkielet, css, [(nazwa, treść), ...]). Gdy text nie jest jednoplikowy, kończy z błędem."""
    if JS_MARK in text or CSS_MARK in text:
        fail('wejście wygląda na już podzielony szkielet (zawiera /*__APP_CSS__*/ lub /*__APP_JS__*/). Podaj jednoplikowy app.html.')
    for what, s in (('<style>', STYLE_OPEN), ('główny skrypt', SCRIPT_OPEN), ('koniec stylów', STYLE_END)):
        if text.count(s) != 1:
            fail('w wejściu %s występuje %d razy (ma raz): %r' % (what, text.count(s), s))
    if not text.endswith(SCRIPT_CLOSE):
        fail('plik ma się kończyć linią </script> głównego skryptu')
    c0 = text.index(STYLE_OPEN) + len(STYLE_OPEN)
    c1 = text.index(STYLE_END)
    if c1 < c0:
        fail('koniec stylów przed ich początkiem')
    j0 = text.index(SCRIPT_OPEN) + len('<script>\n')
    j1 = len(text) - len(SCRIPT_CLOSE)
    if j0 < c1:
        fail('główny skrypt przed stylami – nieznany układ pliku')
    css, js = text[c0:c1], text[j0:j1]
    shell = text[:c0] + CSS_MARK + text[c1:j0] + JS_MARK + text[j1:]
    # granice
    starts, pos = [], 0
    for i, (name, prefix) in enumerate(BOUNDS):
        pos = 0 if i == 0 else find_line(js, pos + 1, len(js), prefix, name)
        if i == 0 and not js.startswith(prefix):
            fail('skrypt nie zaczyna się od %r' % prefix)
        starts.append(pos)
    parts = []
    for i, (name, _) in enumerate(BOUNDS):
        end = starts[i + 1] if i + 1 < len(starts) else len(js)
        parts.append((name, js[starts[i]:end]))
    return shell, css, parts


def join(shell, css, parts):
    return shell.replace(CSS_MARK, css).replace(JS_MARK, ''.join(p for _, p in parts))


def main(argv):
    args = [a for a in argv if not a.startswith('--')]
    out = SRC
    if '--out' in argv:
        i = argv.index('--out')
        out = argv[i + 1]
        args = [a for a in args if a != out]
    check_only = '--sprawdz' in argv
    path = args[0] if args else os.path.join(SRC, 'app.html')
    text = open(path, encoding='utf-8', newline='').read()
    target = os.path.join(out, 'app.html')
    if not check_only and '--nadpisz' not in argv and os.path.exists(target) and CSS_MARK in open(target, encoding='utf-8', newline='').read():
        fail('w %s app.html jest już podzielonym szkieletem – zapis nadpisałby zmiany scalone po podziale. Użyj --out KATALOG_TYMCZASOWY '
             '(trójstronnie, patrz CLAUDE.md) albo --nadpisz, jeśli to naprawdę katalog tymczasowy.' % out)
    shell, css, parts = split(text)
    if join(shell, css, parts) != text:
        fail('sklejony wynik różni się od wejścia – nic nie zapisano')
    sizes = [len(p.encode('utf-8')) for _, p in parts]
    print('podział możliwy: szkielet %d B, app.css %d B, %d plików skryptu' % (len(shell.encode('utf-8')), len(css.encode('utf-8')), len(parts)))
    if check_only:
        return
    os.makedirs(os.path.join(out, 'app'), exist_ok=True)
    for f in os.listdir(os.path.join(out, 'app')):    # katalog app/ należy do tego skryptu: usuwa pliki z poprzedniego podziału
        if re.fullmatch(r'\d\d-.*\.js', f):
            os.remove(os.path.join(out, 'app', f))
    w = lambda p, s: open(p, 'w', encoding='utf-8', newline='').write(s)
    w(os.path.join(out, 'app.html'), shell)
    w(os.path.join(out, 'app.css'), css)
    for (name, body), n in zip(parts, sizes):
        w(os.path.join(out, 'app', name), body)
        print('  app/%-20s %7d B' % (name, n))
    print('zapisano w', out)


if __name__ == '__main__':
    main(sys.argv[1:])
