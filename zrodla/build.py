"""Składa dist/index.html z szablonu src/app.html i dist/exercises.json (wspólny kod: budowanie.py)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)   # przy `python3 -I` katalog skryptu nie jest w ścieżce importu
import budowanie

tpl = budowanie.zloz_szablon(HERE)
js = budowanie.exercises_json(HERE)
assert tpl.count('__EXERCISES_JSON__') == 1 and tpl.count('__FOODS_JSON__') == 1
tpl = tpl.replace('__FOODS_JSON__', budowanie.foods_json(HERE))
open(os.path.join(HERE, 'dist', 'index.html'), 'w', encoding='utf-8').write(tpl.replace('__EXERCISES_JSON__', js))
print('index.html', os.path.getsize(os.path.join(HERE, 'dist', 'index.html')), 'B')
