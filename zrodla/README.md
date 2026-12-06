# Źródła aplikacji „Dziennik siłowni”

Strona w folderze `web/` jest budowana z tych plików. Ten folder nie wpływa na działanie strony bez ponownego zbudowania.
Zasady pracy, mapa kodu i testy: `CLAUDE.md` w głównym katalogu repozytorium. Opis stanu diety: `DIETA.md` (pełny plan budowy: `DIETA-archiwum.md`).

## Budowanie strony
Z katalogu głównego repozytorium (potrzebny Python 3 i biblioteka Pillow: `python3 -m pip install -r testy/dymny/requirements.txt`):
1. `python3 -I zrodla/build_web.py .` – składa `web/index.html` i `web/sw.js`, kopiuje `miesnie3d.js`, wstawia bazę ćwiczeń, produkty, konfigurację Firebase i model 3D oraz generuje ikony i manifest.
2. `python3 -I zrodla/build.py` – wersja testowa `zrodla/dist/index.html` (bez Firebase i bez manekina 3D; dane w localStorage). Z niej korzystają testy w `testy/`.
Wspólny kod obu skryptów jest w `budowanie.py`. Plik `web/index.html` nigdy nie jest edytowany ręcznie.

## Najważniejsze pliki
- `src/app.html` – szkielet strony; style w `src/app.css`, skrypt w `src/app/NN-*.js` (sklejane przy budowaniu; podział na pliki i ich mapa: `CLAUDE.md`, narzędzie `tools/podziel_app.py`).
- `src/zapis.js` – logika zapisu planów i treningów (ta sama w stronie i w testach Node).
- `src/muscles.js` – mięśnie pracujące w każdym ćwiczeniu.
- `src/anim_body.js` – płaski manekin z mięśniami (na podstawie react-native-body-highlighter, licencja MIT).
- `src/miesnie3d.js` – obracany manekin 3D (three.js); model `web/models/miesnie.glb`.
- `src/anim.js`, `src/anim_ex.js`, `src/anim.css` – zapasowe animacje ćwiczeń (gdy nie ma internetu do filmów z YouTube).
- `content/` – opisy ćwiczeń (`*.txt`), lista filmów (`wrzosek.json`) i produkty startowe diety (`produkty.csv`; kontrola: `check_produkty.py`).
- `dist/exercises.json` – baza 112 ćwiczeń (budowana z `content/` przez `build_data.py`, która wymaga katalogu Free Exercise DB).
- `plany/` – plany większych zleceń (zapis, PIN i bramka, wspólna baza produktów).
- `model3d/` – skrypty, którymi powstał model 3D z BodyParts3D (CC BY-SA 2.1 JP): wybór części, uproszczenie siatek
  (meshoptimizer), skóra z woksli, zapis do GLB. Wymagają pobranych plików STL z BodyParts3D i skompilowanej biblioteki meshoptimizer.
- `manekin_plaski/` – skrypty pomocnicze do płaskiego manekina.
