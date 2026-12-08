"""Wspólny kod budowania strony (build.py, build_web.py) i narzędzia podziału (tools/podziel_app.py).

Używaj przez sys.path.insert(0, <katalog zrodla>) – przy uruchomieniu `python3 -I` katalog skryptu nie jest w ścieżce importu.
"""
import csv, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'src')

CSS_MARK = '/*__APP_CSS__*/\n'   # w szkielecie src/app.html: tu wchodzą style z src/app.css
JS_MARK = '/*__APP_JS__*/\n'     # w szkielecie src/app.html: tu wchodzi główny skrypt z src/app/NN-*.js


def read(*parts):
    return open(os.path.join(*parts), encoding='utf-8').read()


def app_parts(src=SRC):
    """(style, [(nazwa, treść), ...]) – style i pliki głównego skryptu (src/app/NN-*.js) w kolejności numerów."""
    names = sorted(f for f in os.listdir(os.path.join(src, 'app')) if re.fullmatch(r'\d\d-.*\.js', f))
    assert names, 'brak plików src/app/NN-*.js'
    return read(src, 'app.css'), [(f, read(src, 'app', f)) for f in names]


def inject_app(tpl, src=SRC):
    """Wkleja style i główny skrypt strony do szkieletu src/app.html (pliki sklejone bez zmian, w kolejności numerów)."""
    css, parts = app_parts(src)
    assert tpl.count(CSS_MARK) == 1 and tpl.count(JS_MARK) == 1
    return tpl.replace(CSS_MARK, css).replace(JS_MARK, ''.join(p for _, p in parts))


def inject_anim(tpl, src=SRC):
    """Wkleja silnik animacji ćwiczeń (src/anim.js, src/anim_ex.js), mięśnie, manekina i style (src/anim.css) oraz zapis.js."""
    css = read(src, 'anim.css')
    js = read(src, 'anim.js') + '\n' + read(src, 'anim_ex.js') + '\n' + read(src, 'muscles.js') + '\n' + read(src, 'anim_body.js')
    assert tpl.count('/*__ANIM_CSS__*/') == 1 and tpl.count('/*__ANIM_JS__*/') == 1 and tpl.count('/*__ZAPIS_JS__*/') == 1
    zapis = read(src, 'zapis.js')   # logika zapisu planów i treningów (A6), ta sama co w testach Node
    return tpl.replace('/*__ANIM_CSS__*/', css).replace('/*__ANIM_JS__*/', js.replace('</script', '<\\/script')).replace('/*__ZAPIS_JS__*/', zapis.replace('</script', '<\\/script'))


def zloz_szablon(here=HERE):
    """Szkielet strony ze wszystkimi wklejonymi plikami źródłowymi; zostają tylko znaczniki danych (ćwiczenia, produkty, Firebase, 3D)."""
    src = os.path.join(here, 'src')
    return inject_anim(inject_app(read(src, 'app.html'), src), src)


def foods_json(here=HERE):
    """Wczytuje content/produkty.csv i zwraca JSON (krótkie klucze) do wstawienia w stronę."""
    rows = list(csv.DictReader(open(os.path.join(here, 'content', 'produkty.csv'), encoding='utf-8'), delimiter=';'))
    num = lambda s: float(s.replace(',', '.')) if s.strip() else 0.0
    out, seen = [], set()
    for r in rows:
        assert r['id'] not in seen, 'powtórzone id: ' + r['id']
        seen.add(r['id'])
        out.append({'id': r['id'], 'n': r['nazwa'], 'c': r['kategoria'], 'u': r['jednostka'], 'k': num(r['kcal']), 'b': num(r['bialko']),
                    'w': num(r['wegle']), 't': num(r['tluszcz']), 'f': num(r['blonnik']),
                    'pg': num(r['porcja_g']) if r['porcja_g'].strip() else None, 'po': r['porcja_opis'].strip()})
    return json.dumps(out, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def exercises_json(here=HERE):
    """Baza ćwiczeń z dist/exercises.json w zwartym zapisie do wstawienia w stronę."""
    data = json.load(open(os.path.join(here, 'dist', 'exercises.json'), encoding='utf-8'))
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
