#!/usr/bin/env python3
"""Testy logiki – jedna komenda (E3), tak samo lokalnie i w .github/workflows/test.yml:

    python3 testy/logika/uruchom.py            # buduje wersję testową i uruchamia wszystko równolegle
    python3 testy/logika/uruchom.py --bez-budowania   # bez budowania (zrodla/dist/index.html już jest)
    python3 testy/logika/uruchom.py --pokrycie        # tylko tabela: ile przypadków ma każda funkcja

Funkcje są brane ze zbudowanej wersji testowej (zrodla/dist/index.html), nie kopiowane do testów. Uruchamia (każdy w osobnym procesie, równolegle):
  - testy/zapis/test_zapis.js (Node, logika zapisu: zrodla/src/zapis.js),
  - testy/progresja, ocena, postepy, dieta (starsze testy z etapów B–D, bez zmian treści),
  - testy/logika/trening.py, dieta.py, dane.py, kompletnosc.py (E3: po jednym zwykłym i brzegowym przypadku na funkcję, dane, kopia → przywracanie),
  - zrodla/check_produkty.py (produkty.csv),
  - kontrolę, że każda funkcja z listy WYMAGANE ma w E3 przypadek zwykły i brzegowy.
Poza tym zestawem zostają: test dymny (testy/dymny), start offline (testy/offline) i karta ćwiczenia z modelem 3D (testy/karta) – to testy ekranów, nie logiki.
Zasada: poprawka błędu zaczyna się od testu, który go pokazuje (znany błąd = przypadek z znany=… w silnik.py)."""
import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

WYMAGANE = {
    'trening': ['progSuggest', 'lastFor', 'weekStats', 'planReview', 'programGaps', 'progress', 'progTempo', 'suggestOrder', 'swapCandidates'],
    'dieta': ['calcNeeds', 'packFromQty', 'offToProd', 'normEan', 'macroFor', 'tplScale', 'dietWeek', 'fixCanon', 'mergeDays'],
    'dane': ['normalize', 'normalizeDiet', 'normalizeDays', 'sortSess', 'shareSanitize'],
}
PY = sys.executable
ZADANIA = [   # (nazwa, polecenie); najdłuższe pierwsze
    ('dieta (C1–E4)', [PY, 'testy/dieta/test_dieta.py']),
    ('postępy (D1)', [PY, 'testy/postepy/test_postepy.py']),
    ('progresja (B4)', [PY, 'testy/progresja/test_progresja.py']),
    ('E3 trening', [PY, 'testy/logika/trening.py']),
    ('E3 dieta', [PY, 'testy/logika/dieta.py']),
    ('E3 dane i kopia', [PY, 'testy/logika/dane.py']),
    ('E3 kompletność danych', [PY, 'testy/logika/kompletnosc.py']),
    ('ocena planu (B7, B8, D2)', [PY, 'testy/ocena/test_ocena.py']),
    ('zapis (A6, Node)', ['node', 'testy/zapis/test_zapis.js']),
    ('produkty.csv', [PY, '-I', 'zrodla/check_produkty.py']),
]
STARE = ['testy/progresja/test_progresja.py', 'testy/ocena/test_ocena.py', 'testy/postepy/test_postepy.py', 'testy/dieta/test_dieta.py', 'testy/karta/test_karta.py']


def przypadki_e3():
    """Nazwy przypadków E3 z modułów (bez uruchamiania przeglądarki)."""
    import dane, dieta, kompletnosc, trening   # noqa: E401
    return {z.nazwa: [n for n, _js, _zn, _zt in z.przypadki] for z in (trening.Z, dieta.Z, dane.Z, kompletnosc.Z)}


def pokrycie(wypisz=True):
    """→ lista braków. Dla każdej funkcji z WYMAGANE: liczba przypadków E3 (zwykłych, brzegowych) i liczba w starszych testach."""
    nazwy = przypadki_e3()
    stare = []
    for plik in STARE:
        tekst = (REPO / plik).read_text(encoding='utf-8')
        stare += re.split(r'(?m)^(?:@)?przypadek\w*\(', tekst)[1:]
    braki, wiersze = [], []
    for grupa, funkcje in WYMAGANE.items():
        for f in funkcje:
            mam = [n for lista in nazwy.values() for n in lista if re.match(rf'E3 {re.escape(f)} · ', n)]
            zw = sum(' · zwykły' in n for n in mam)
            br = sum(' · brzegowy' in n for n in mam)
            ile_starych = sum(bool(re.search(rf'\b{re.escape(f)}\b', c)) for c in stare)
            wiersze.append((grupa, f, zw, br, ile_starych))
            if zw < 1 or br < 1:
                braki.append(f'{f}: zwykłych {zw}, brzegowych {br} (potrzeba po co najmniej jednym)')
    if wypisz:
        print(f'{"grupa":9} {"funkcja":16} {"zwykłe":>6} {"brzegowe":>8} {"w starszych testach":>20}')
        for g, f, zw, br, st in wiersze:
            print(f'{g:9} {f:16} {zw:6d} {br:8d} {st:20d}')
        kopia = sum(n.startswith('E3 kopia → przywracanie') for lista in nazwy.values() for n in lista)
        print(f'kopia → przywracanie: {kopia} przypadki; razem przypadków E3: {sum(len(v) for v in nazwy.values())}')
    return braki


def uruchom_zadanie(z):
    nazwa, cmd = z
    t = time.time()
    p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)
    return nazwa, p.returncode, p.stdout + p.stderr, time.time() - t


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--bez-budowania', action='store_true')
    ap.add_argument('--pokrycie', action='store_true', help='tylko tabela pokrycia funkcji')
    ap.add_argument('--szczegoly', action='store_true', help='wypisz też każdy zaliczony przypadek (domyślnie tylko błędy, znane błędy i podsumowania)')
    ap.add_argument('--jobs', type=int, default=int(os.environ.get('LOGIKA_JOBS', 0)) or max(2, os.cpu_count() or 2))
    a = ap.parse_args()
    if a.pokrycie:
        return 1 if pokrycie() else 0
    t0 = time.time()
    if not a.bez_budowania:
        b = subprocess.run([PY, '-I', 'zrodla/build.py'], cwd=REPO, capture_output=True, text=True)
        print(b.stdout.strip() or b.stderr.strip())
        if b.returncode:
            print('Budowanie wersji testowej nie powiodło się.')
            return 1
    elif not (REPO / 'zrodla' / 'dist' / 'index.html').exists():
        print('Brak zrodla/dist/index.html – uruchom bez --bez-budowania.')
        return 1
    zle = []
    with ThreadPoolExecutor(max_workers=a.jobs) as ex:
        for nazwa, kod, wyjscie, czas in ex.map(uruchom_zadanie, ZADANIA):
            print(f'\n=== {nazwa} – {"OK" if kod == 0 else "BŁĄD"} ({czas:.0f} s)')
            linie = wyjscie.rstrip().splitlines()
            if not a.szczegoly:
                linie = [l for l in linie if not l.startswith('  ok')] or linie[-1:]
            print('\n'.join(linie))
            if kod:
                zle.append(nazwa)
    braki = pokrycie(wypisz=False)
    print('\n=== pokrycie funkcji (E3) – ' + ('OK' if not braki else 'BŁĄD'))
    for b in braki:
        print('  BRAK  ' + b)
    if braki:
        zle.append('pokrycie funkcji')
    print(f'\nRazem {time.time() - t0:.0f} s. ' + ('Wszystko zielone.' if not zle else 'CZERWONE: ' + ', '.join(zle)))
    return 1 if zle else 0


if __name__ == '__main__':
    sys.exit(main())
