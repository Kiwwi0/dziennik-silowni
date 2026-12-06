# Segment „Dieta” – stan aplikacji

Dieta jest zbudowana i działa (zakładka **Dieta**, kod w `zrodla/src/app/11-dieta.js`, `12-dieta-baza.js`, `13-dieta-akcje.js`). Ten plik opisuje **obecny stan**:
ustalenia, dane, zapis, mapę funkcji i listę „na później”. Pełny plan budowy z uzasadnieniami, opisami etapów i testów jest w archiwum
`zrodla/DIETA-archiwum.md` (czytaj tylko po konkretny szczegół). Czytaj kod fragmentami (`grep -n nazwa zrodla/src/app/1[123]*.js`).
Nie zmieniaj zachowania innych segmentów (trening, plany, ćwiczenia, historia, manekin). Po zmianie: build_web, test diety (`testy/dieta/test_dieta.py`) i test dymny.

## Ustalenia (nie zmieniać bez pytania Kamila)
- Nowa, piąta zakładka **Dieta** na dolnym pasku.
- Produkty w dwóch warstwach:
  1. **Baza ogólna** – wspólna dla wszystkich: 242 produkty ogólne z `zrodla/content/produkty.csv`
     (wbudowane w stronę), a w części 2 także produkty zeskanowane przez kogokolwiek (Firebase `foods/`).
     Nie jest wyświetlana w całości – tylko w wynikach wyszukiwania i skanu.
  2. **Moje produkty** – osobne dla każdej osoby. Produkt trafia tu sam, gdy zostanie dodany do posiłku,
     utworzony ręcznie albo oznaczony gwiazdką. Domyślny widok przy dodawaniu jedzenia; sortowanie:
     ★ na górze, potem najczęściej / ostatnio używane.
- Poprawki produktu (wartości, nazwa) są osobiste: zapisują się w „Moich produktach” i mają pierwszeństwo
  przed bazą ogólną. Bazy ogólnej użytkownik nie edytuje (wyjątek: zeskanowane produkty w `foods/` – poprawka wartości odżywczych
  albo nazwy trafia tam dopiero po zatwierdzeniu zgłoszenia przez konto właściciela, patrz „C5 – stan”; porcja jest osobista).
- Wartości produktów zawsze **na 100 g** (płyny: na 100 ml), węglowodany **bez błonnika** (jak na polskich etykietach).
- Wpis w dzienniku zapisuje **kopię** nazwy i wyliczonych makro (kcal, B, W, T) – późniejsza zmiana produktu
  nie zmienia historii.

## Dane startowe: `zrodla/content/produkty.csv`
Separator `;`, nagłówek: `id;nazwa;kategoria;jednostka;kcal;bialko;wegle;tluszcz;blonnik;porcja_g;porcja_opis`. Obecnie 242 produkty.
- `id` – stały identyfikator (slug nazwy). **Nie zmieniaj istniejących id** (odwołują się do nich zapisane dane). Usunięty produkt, który ktoś ma w „Moich produktach”,
  zostaje tam bez zmian, a wpisy w dziennikach nie są ruszane.
- `jednostka` – `g` albo `ml`; `porcja_g` i `porcja_opis` mogą być puste (ale tylko razem).
- Kategorie: mieso, ryby, nabial, jaja, zbozowe, straczkowe, warzywa, owoce, orzechy, tluszcze, suplementy, przekaski, slodycze, sosy, napoje, inne.
- Zasady nazw: zboża, kasze, ryż, soczewica – „(przed gotowaniem)” i „(po ugotowaniu)”; mięso i ryby „(przed gotowaniem)”; podstawowe warzywa i ziemniaki – jedna wersja surowa bez dopisku;
  średnie liczone z zaokrągleniem „w górę od połowy” (kcal do całości, makro do 0,1).
- Dane wygenerował Gemini i zostały sprawdzone (kcal ≈ 4B+4W+9T, poza piwem – alkohol).
- **Kontrola po każdej zmianie CSV:** `python3 -I zrodla/check_produkty.py` (brak duplikatów id i nazw, 11 pól w wierszu, id tylko `[a-z0-9-]`, kategorie i jednostki, zakresy,
  kcal ≈ 4B+4W+9T z tolerancją 15%).
- Wbudowanie: `build.py` i `build_web.py` (wspólny kod `zrodla/budowanie.py`, `foods_json`) wstawiają CSV jako JSON w miejsce `__FOODS_JSON__`.
  Format w JS, krótkie klucze: `{id, n:nazwa, c:kategoria, u:'g'|'ml', k, b, w, t, f:blonnik, pg:porcja_g|null, po:porcja_opis|''}`.

## Zapis i dane
Dieta **nie** wchodzi do `S` (dokument `state` zapisuje się w całości przy każdej zmianie). Osobno `DIET` i `DAYS`, tryb lokalny w localStorage (`lsKey('diet')`, `lsKey('dietDays')`).
- **`folders/{fid}/data/diet`** – format `v:2`, **każde pole to osobna wartość** zapisywana `setDoc(…, {merge:true})` tylko dla zmian (usunięcie: `deleteField()`):
  `goals`/`goalsT` (cele zwykłe i treningowe `{k,b,w,t}`), `mine` (mapa produktów po id), `meals` (lista posiłków; tablica, zapisywana w całości), `prof` (profil kalkulatora),
  `wt` (masa ciała `{dzień: kg}`), `tpl` (gotowe posiłki), `wg` (cel wody, ml), `sup` (suplementy). Zmiany czekające na zapis (`dietPut`, `dietDel`, `dietGoalsDirty`, `wtPut`, `tplPut`, `supPut`…)
  nakładają się na dokument przychodzący z bazy, a po błędzie wracają do kolejki. Wysyła je `flushDiet` przez `persistDiet({put, del, goals, goalsT, meals, prof, wg, wtPut, wtDel, tplPut, tplDel, supPut, supDel})`.
  Do czasu wczytania dokumentu (`dietLoaded`) zmiany są blokowane (`dietCanEdit`), bo nie wiadomo, czy dokument nie jest w starym formacie (`DIET_OLD`: `v:1`, `mine` jako tablica – czytany
  normalnie i przy pierwszym zapisie jednorazowo zastępowany nowym formatem; **nie usuwaj tego kodu**). Nasłuch `data/diet` ma `includeMetadataChanges:true` (inaczej po odświeżeniu
  folder bez dokumentu zostawał na „Chwila, wczytuję dietę z bazy…”).
- **`folders/{fid}/diet/{RRRR-MM-DD}`** – dzień: `{date, e:{[id wpisu]:{…wpis, m:id posiłku}}, tr, wa, sp, cel}`; zapis merge tylko zmienionych wpisów (`persistDay`), więc nie nadpisuje innych urządzeń.
  Czytane jest ostatnie `DIET_WINDOW` = 60 dni. `normalizeDay` czyta też stary format `{meals}` (`DAY_OLD`; **nie usuwaj**).
  `tr` – dzień treningowy ręcznie (`true`/`false`, brak = automat z `SESS`/`ACTIVE`, `isTrainDay`); `wa` – woda w ml (przyrost przez `FB.increment`, dokładna wartość jako liczba);
  `sp` – odhaczone suplementy `{id:true}`; `cel:{g, gt}` – cele z chwili pierwszego wpisu dnia minionego (`stampGoal`, `restampGoals`, `goalsFor(dzień)`).
- **Wpis w posiłku:** `{id, pid|null, n, g|null, k, b, w, t, o:czas dodania}`, opcjonalnie `u:'ml'`, `q` (sztuki), `po`, `pg` (opis i gramy porcji), `p100:{k,b,w,t}` (wartości na 100 g z chwili dodania – zmiana ilości liczy z nich, `qtyMacro`).
  Dodanie wpisu zawsze poprzedza `stampGoal`.
- **Produkt w `mine`:** `{id, n, brand, u, k, b, w, t, f, pg, po, pk, src:'gen'|'own'|'scan', ean, star, uses, last}`; produkt z bazy ogólnej ma to samo `id` i `src:'gen'`, własny `id:'o-'+uid()`, `pk` = waga opakowania
  (tylko „Moje produkty”, przycisk „Całe opakowanie”, nie idzie do `foods/`).
- **Posiłki:** domyślnie Śniadanie, Obiad, Kolacja, Przekąski (`sn`, `ob`, `ko`, `pr`), do 10 (`MEAL_MAX`); usunięcie posiłku nie kasuje wpisów (sekcja „Inny posiłek”).
- **Limity:** na 100 g kcal 0–900, B/W/T/błonnik 0–100, B+W+T+błonnik ≤ 105; ilość wpisu 1–5000 g; cele kcal 0–10000, makro 0–1000; woda 0–10000 ml; masa 30–300 kg; do 50 gotowych posiłków (30 składników),
  20 suplementów. Gdy |4B+4W+9T − kcal| > 15% i kcal > 30 – łagodne ostrzeżenie (`sumWarn`), zapis dozwolony.
- **Kopia zapasowa:** zawiera `diet` i `dietDays`. Eksport dwukrokowy („Przygotuj kopię” pobiera wszystkie dni z bazy – `exportPrep`, potem „Kopiuj”). Import **dopisuje** treningi, dni, produkty, pomiary,
  gotowe posiłki i suplementy (przy tym samym id wygrywa obecne), a cele, profil i `wg` zastępuje tylko wtedy, gdy kopia je ma. Format kopii jest rzeczą wrażliwą (patrz `CLAUDE.md`).
- **Reguły** (`firestore.rules`): `data/{state|diet}` i `diet/{dzień}` dla członka konta. Zmiany reguł tylko w osobnym zleceniu z testami (`testy-regul/`).
- **Błędy synchronizacji (C1, E4-12):** po nieudanym zapisie `flushDiet` ponawia po 5, 10, 20, 40, 60, 60 s (`DIET_RETRY_MS`, `DIET_RETRY_MAX`); błąd nasłuchu – jeden komunikat na otwarcie konta (`dietListenErr`).
  `dietClose` najpierw wysyła czekające zmiany (`flushDiet`, `waFlushAll`), więc musi być wołane, póki `FOLDER` wskazuje zamykane konto; `dietGen` chroni kolejkę następnego konta.

## Zakładka, arkusze i funkcje
- **Widok `vDiet`** (11-dieta.js): pasek daty ‹ dziś ›, plakietka „Trening”/„Odpoczynek” (`dietTr`), karta dnia (kcal i B/W/T względem `goalsFor`, „zostało N g” białka), posiłki z wpisami (przesunięcie w lewo = usuń z „Cofnij”,
  menu „⋯”: kopiuj, zapisz jako gotowy posiłek), karta „Tydzień” (`dietWeekCard`, `dietWeek`: średnie, dni w celu ±10%, dzień bieżący poza średnią), „Woda” (`dietWaterCard`), „Suplementy” (`dietSupCard`), przyciski „Posiłki”, „Cele”, „Suplementy”, „Kopiuj dzień”.
- **Arkusze** (`SHEETS.*`): `dietAdd` (szukanie, przełącznik „Produkty | Gotowe”, skaner), `dietQty` (ilość: szt./g, chipy 50–200, „Jak ostatnio” – `lastQty`, „Całe opakowanie”), `dietQuick`, `dietProd`, `dietGoals` (zwykły i treningowy dzień, woda),
  `dietCalc` (kalkulator), `dietMeals`, `dietWater`, `dietSup`, `dietCopy`, `dietTpl`, `dietTplEdit`, `dietMealMenu`, `dietScan`, `reports` (konto Admin), `wtAdd`, `wtList` (masa ciała).
- **Masa ciała** (zakładka Historia, `07-wykresy.js`): `wtCard`, `wtAvg7`, `wtTrend` (od `WT_TREND_MIN` = 3 pomiarów w każdym z dwóch tygodni), `drawWt`; `calcWeight` (pomiar starszy niż `WT_FRESH_DAYS` = 14 dni → pole na aktualną masę).
- **Mapa plików:** `11-dieta.js` – wstęp, normalizacja (`normalizeDiet`, `normalizeDay`), zapis (`persistDiet`, `flushDiet`, `persistDay`, `dietOpen`, `dietClose`), cele (`goalsFor`, `stampGoal`), widok i tydzień, arkusze dodawania;
  `12-dieta-baza.js` – wspólna baza `foods/`, Open Food Facts i skaner (`sharedGet/Put/Search`, `offGet`, `offToProd`, `scanStart`, `scanResolve`, `fromShared`, `sharedHeld`, `storeEan`), zgłoszenia poprawek (`fixSend`, `repLoad`, `repApprove`);
  `13-dieta-akcje.js` – akcje, kalkulator (`calcNeeds`, `calcRead`), masa ciała (arkusze), kopiowanie i gotowe posiłki (`tplScale`, `copySource`), `route`.
- **Testy:** `python3 testy/dieta/test_dieta.py` po `build.py` (przeliczanie wpisów, cele dnia, zapis i błędy, tydzień, skaner i wspólna baza, masa ciała); do tego kroki w teście dymnym.

## Wspólna baza, skaner i Open Food Facts
- **Szukanie kodu:** „Moje” (`ean`/id) → `foods/{ean}` → Open Food Facts (`offGet`, pola `product_name, brands, nutriments, serving_quantity, serving_size, quantity`) → ręczny `dietProd`. Kod UPC-A zapisujemy jako 13 cyfr z zerem z przodu;
  kody sklepowe (EAN-13 na „2”, EAN-8 na „0”/„2”) nie idą do wspólnej bazy (`storeEan`). Czytnik ZXing 0.21.3 z własnej domeny (`web/lib/zxing-0.21.3.min.js`, ładowany po pierwszym wejściu w skaner; service worker trzyma go w pamięci `libs`).
- **Open Food Facts:** dane na licencji ODbL (dopisek „Dane: Open Food Facts (ODbL)”, wspólna baza pochodna też na ODbL); bez klucza. Limity zapytań z IP według oficjalnej dokumentacji OFF (sprawdzone 6.12.2026):
  **15 zapytań na minutę dla odczytu produktu i 10 dla wyszukiwania** (liczba „100/min” z audytu E7b-03 pochodzi ze starszych opisów i nie zgadza się z dokumentacją). Aplikacja pyta o jeden produkt po zeskanowaniu kodu, więc limitu
  normalnie nie dotyka. Service worker nigdy nie zapisuje odpowiedzi OFF. Wysyłanie poprawek do OFF odrzucone (wymaga loginu i hasła w żądaniu).
- **`foods/{ean}`:** `{n, brand, u, k, b, w, t, f, pg, po, q, s, src:'off'|'user', at}` (+ `vf` po zatwierdzeniu poprawki, opcjonalnie dawne `fw/fn/cw/cn`), bez informacji, kto dodał; produkt trafia tam przy pierwszym dodaniu do posiłku (`SHARED_NEW`).
  Produkt z ostrzeżeniem o sumie makro nie idzie do wspólnej bazy, dopóki użytkownik nie zapisze formularza (`sharedHeld`, C3). `s` = słowa do szukania (`searchWords`), starym produktom dopisuje je `sharedBackfill`.
- **C5 – stan (grudzień 2026; plan `zrodla/plany/C5-wspolna-baza.md`, wersja 2):** poprawka produktu działa od razu tylko u autora; do wspólnej bazy idzie dopiero po zatwierdzeniu przez konto właściciela („Admin”).
  Głosowania nie ma (stare `fix`/`v` są tylko do odczytu i nieużywane). Do `foods/` i `reports/` pisze tylko urządzenie z kontem: `users/{uid} = {fid}` (`sharedUser`), reguły sprawdzają członkostwo.
  Zgłoszenia: `reports/{kod}_{w|n}_{konto}` (`w` – wartości bez porcji, `n` – nazwa i marka); w „Edytuj produkt” pole „Zgłoś poprawkę do wspólnej bazy” jest domyślnie odznaczone; w oknie ilości „Wycofaj” (`fixWithdraw`).
  Właściciel: `OWNER_FID` (app) = `ownerFid()` (reguły) – zmieniać tylko razem; arkusz `reports` (`repLoad`: do 50 najstarszych), „Zatwierdź” (`repApprove`: transakcja – zmiana `foods/{ean}` ze znacznikiem `vf` i usunięcie zgłoszenia) lub „Odrzuć”.
  Wdrożenie: najpierw strona, po zielonym teście dopiero zatwierdzenie reguł w środowisku „produkcja”.
- **Podpowiedź „waż przed gotowaniem”** dla zbóż i strączków (`DRY_RE`, `DRY_NOT`, `dryHint`); jednostka z OFF: gdy opis opakowania ma gramy i mililitry, liczy się pierwsza.

## Kalkulator zapotrzebowania (arkusz `dietCalc`, `calcNeeds`) i źródła
- **BMR:** Mifflin-St Jeor (Mifflin i in. 1990): `10·kg + 6,25·cm − 5·wiek + 5` (m) / `− 161` (k). Wybór wzoru jako najdokładniejszego w populacji ogólnej potwierdza przegląd systematyczny
  Frankenfield i in. 2005 (J Am Diet Assoc 105:775–789). Masa: średnia 7 dni (`wtAvg7`), a gdy brak – ostatni pomiar nie starszy niż 14 dni, inaczej pole w arkuszu.
- **TDEE** = BMR × PAL (1,2 / 1,375 / 1,55 / 1,725 / 1,9). Cel kcal: redukcja ×0,80, utrzymanie ×1, masa ×1,10; zaokrąglenie do 10 kcal, nigdy poniżej BMR (`floored`).
- **Białko:** podstawą jest meta-analiza Morton i in. 2018 (Br J Sports Med 52:376–384): korzyść z suplementacji białka dla siły i masy mięśniowej wypłaszcza się przy ok. **1,6 g/kg/dzień** (górna granica przedziału ufności ok. 2,2 g/kg).
  Aplikacja liczy więcej, z zapasem: **1,8 g/kg** (utrzymanie, masa) i **2,2 g/kg** (redukcja, wg Helms i in. 2014, stanowisko ISSN 2017 – wyższe białko chroni masę mięśniową w deficycie); przy BMI ≥ 30 od masy dla BMI 25.
  Wartości w kodzie to 1,8 i 2,2 (nie 1,6); zmiana na 1,6 = zmiana działania i testu (`testy/dieta`), wymaga zgody Kamila.
- **Tłuszcz:** 25% kcal (zalecany zakres 20–35%), nie mniej niż 0,6 g/kg. **Węglowodany:** reszta kcal ÷ 4 (ostrzeżenie, gdy < 50 g). Gramy do 5 g.
- **Woda:** podpowiedź przy celu wody „zwykle ok. 2,0 l (kobiety) – 2,5 l (mężczyźni) dziennie z napojów i jedzenia” – referencyjne spożycie według EFSA 2010 (EFSA Journal 8(3):1459). Napoje dodane jako produkty nie liczą się do wody.
- Wynik to „punkt startu” (po 2–3 tygodniach korekta o trend wagi); drobny tekst ze źródłami w arkuszu to `.dc-src` (obecnie bez Frankenfield i EFSA).

## Na później (nie robić bez prośby)
- Zdjęcie talerza (AI – wymaga klucza i pośrednika).
- Odporność zapisu diety (ponowna wysyłka po odrzuceniu przez bazę, limit pamięci przeglądarki) – opisana w przeglądzie z 9.11.2026, Kamil nie wybrał na teraz.
- Woda i suplementy w karcie „Tydzień”.
- Własna kolejka diety na brak sieci (dziś pokrywa to bufor Firestore).
