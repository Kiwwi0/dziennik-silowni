"""Składa dist/index.html z szablonu src/app.html i dist/exercises.json."""
import json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
tpl = open(os.path.join(HERE, 'src', 'app.html'), encoding='utf-8').read()

def inject_app(tpl):
    """Wkleja style (src/app.css) i główny skrypt strony (src/app/NN-*.js, w kolejności numerów) do szkieletu src/app.html."""
    src = os.path.join(HERE, 'src')
    css = open(os.path.join(src, 'app.css'), encoding='utf-8').read()
    names = sorted(f for f in os.listdir(os.path.join(src, 'app')) if re.fullmatch(r'\d\d-.*\.js', f))
    assert names, 'brak plików src/app/NN-*.js'
    js = ''.join(open(os.path.join(src, 'app', f), encoding='utf-8').read() for f in names)
    assert tpl.count('/*__APP_CSS__*/\n') == 1 and tpl.count('/*__APP_JS__*/\n') == 1
    return tpl.replace('/*__APP_CSS__*/\n', css).replace('/*__APP_JS__*/\n', js)

def foods_json(here):
    """Wczytuje content/produkty.csv i zwraca JSON (krótkie klucze) do wstawienia w stronę."""
    import csv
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

def inject_anim(tpl):
    """Wkleja silnik animacji ćwiczeń (src/anim.js, src/anim_ex.js) i jego style (src/anim.css)."""
    src = os.path.join(HERE, 'src')
    css = open(os.path.join(src, 'anim.css'), encoding='utf-8').read()
    js = open(os.path.join(src, 'anim.js'), encoding='utf-8').read() + '\n' + open(os.path.join(src, 'anim_ex.js'), encoding='utf-8').read() + '\n' + open(os.path.join(src, 'muscles.js'), encoding='utf-8').read() + '\n' + open(os.path.join(src, 'anim_body.js'), encoding='utf-8').read()
    assert tpl.count('/*__ANIM_CSS__*/') == 1 and tpl.count('/*__ANIM_JS__*/') == 1 and tpl.count('/*__ZAPIS_JS__*/') == 1
    zapis = open(os.path.join(src, 'zapis.js'), encoding='utf-8').read()   # logika zapisu planów i treningów (A6), ta sama co w testach Node
    return tpl.replace('/*__ANIM_CSS__*/', css).replace('/*__ANIM_JS__*/', js.replace('</script', '<\\/script')).replace('/*__ZAPIS_JS__*/', zapis.replace('</script', '<\\/script'))
tpl = inject_app(tpl)
tpl = inject_anim(tpl)
data = json.load(open(os.path.join(HERE, 'dist', 'exercises.json'), encoding='utf-8'))
js = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
assert tpl.count('__EXERCISES_JSON__') == 1 and tpl.count('__FOODS_JSON__') == 1
tpl = tpl.replace('__FOODS_JSON__', foods_json(HERE))
open(os.path.join(HERE, 'dist', 'index.html'), 'w', encoding='utf-8').write(tpl.replace('__EXERCISES_JSON__', js))
print('index.html', os.path.getsize(os.path.join(HERE, 'dist', 'index.html')), 'B')
