# Dziennik siłowni – przewodnik dla Claude

Aplikacja treningowa Kamila (iPhone 11 Pro, Windows). Strona: https://kiwwi0.github.io/dziennik-silowni/
Interfejs i rozmowa po polsku. Kamil prosi: ostrożnie z poprawkami, a przed czymś kosztownym (duże przebudowy,
model 3D, długie testy) najpierw powiedz mu o koszcie. Każdy czat zajmuje się jednym segmentem (lista niżej),
czytaj tylko potrzebne fragmenty kodu (grep + zakres linii), nie cały plik.

## Zasady pracy czatów (E7-05)
- **Prawo zapisu** (`add_repo` z `access: "push"`, od razu na starcie) ma tylko czat budujący i czat piszący plan, bo każda zmiana kończy się pushem i wdrożeniem.
  **Czat sprawdzający** (przegląd, audyt, kontrola zmian) dołącza repozytorium **tylko do odczytu** (`access: "read"`), czyta `git diff` i niczego nie pushuje; poprawki zleca czatowi budującemu.
- **`firestore.rules`** zmienia się wyłącznie w osobnym zleceniu, które dopisuje testy reguł (`testy-regul/`), i wdraża się dopiero po zatwierdzeniu przez Kamila (workflow `rules.yml`, środowisko „produkcja”). Poza takim zleceniem nie dotykaj reguł.
- **Własnych skryptów do sprawdzania strony nie pisz** (przepis na szkielet strony i dane testowe jest już w teście): uruchom test dymny, a nowy przypadek dopisz jako krok w nim albo w teście logiki segmentu.
- Zlecenie, którego nie da się sprawdzić bez prawdziwej bazy, iPhone'a albo przeglądarki Kamila, opisz w podsumowaniu jako „niesprawdzone” zamiast zgadywać.

## Repozytorium
- `web/` – gotowa strona (GitHub Pages). Wdraża się sama po pushu do `main` i zielonym teście (`test.yml`), ok. 2–3 min.
  Nie edytuj `web/index.html` ręcznie – zawsze buduj ze źródeł.
  Wyjątek: `web/lib/` to biblioteki trzymane wprost w repo (three.js; ZXing = niezmieniony `umd/index.min.js` z npm `@zxing/library@0.21.3` z licencją obok,
  nazwa z numerem wersji, bo service worker trzyma go w trwałej pamięci `libs`).
- `zrodla/` – źródła strony: kod aplikacji w kilku plikach (E1: szkielet `src/app.html`, style `src/app.css`, skrypt `src/app/NN-*.js`; rozmiary i mapa niżej),
  `src/*.js`, `content/`, `dist/exercises.json` (baza ćwiczeń), skrypty budujące.
  W tym pliku „w app.html” znaczy „w kodzie strony”, czyli w którymś z plików `src/app/*.js` (szukaj: `grep -n nazwa zrodla/src/app/*.js`).
- `DziennikSilowni/`, `project.yml` – aplikacja na iPhone'a (SwiftUI, buduje się w GitHub Actions do .ipa).
  Jest starsza niż strona (bez manekina, oceny planu, diety, kont z PIN-em itd.) i **wstrzymana** – nie jest rozwijana; powiadomienie przy zablokowanym ekranie jest tylko w niej.
  Workflow „Zbuduj aplikację na iPhone'a” rusza tylko przy zmianach w `DziennikSilowni/`, `Resources/`, `project.yml`
  (albo ręcznie w Actions). Strona wdraża się workflow „Strona siłownia” (`pages.yml`).
- `firebase-config.json`, `firestore.rules` – baza Firebase (plany i treningi każdej osoby w osobnym folderze).
  Każdy folder ma 4-cyfrowy PIN: logowanie anonimowe Firebase, skrót PIN-u w `folders/{id}/secret/pin` (nieczytelny),
  dostęp urządzenia = `folders/{id}/members/{uid}` (reguły porównują skrót). W app.html: `pinHash`, `requestFolder`, `askPin`,
  `SHEETS.pin` (tryby `enter`, `new`, `set`, `change`, `del`, `nopin`, `gone`), ACT `pinGo`, `pinChange`, `pinSetOwn`.
  Bramka prób PIN-u (zlecenie A3, plan w `zrodla/plany/A3-pin-i-dostep.md`): `folders/{id}/secret/gate` (liczniki i czasy okien, bez skrótów;
  5 prób / 15 min i 10 / dobę, stałe `GATE_15`, `GATE_DAY` – zmieniać razem z regułami) i żeton `folders/{id}/tries/{uid}` (skrót + czas serwera,
  ważny 15 min). Próba = transakcja `pinTry`; wejście na konto = `pinCheck` (próba + zapis `members`); stan okien liczy `gateState`.
  Generacja dostępu `gen` (w `folders/{id}` i `members/{uid}`, brak = 0): zmiana PIN-u (ACT `pinChange`) podnosi ją o 1 i wylogowuje inne urządzenia
  (`watchFolders` porównuje `gen` z `accGen`). Aplikacja działa ze starymi i nowymi regułami: odrzucony odczyt bramki = tryb „stare reguły”.
  Reset zapomnianego PIN-u (tylko konsola Firebase): policz skrót `SHA-256("dziennik-silowni:" + id + ":" + PIN)` (przepis w komentarzu bloku
  „PIN folderu” w app.html), wpisz go w `secret/pin` → `hash`; gdy PIN mógł wyciec, zwiększ `gen` w folderze o 1; gdy konto jest zablokowane
  limitem, usuń dokument `secret/gate`. Reguły wdrażają się dopiero po zatwierdzeniu: workflow „Reguły bazy Firebase” (`rules.yml`, `firebase.json`)
  rusza po pushu zmian w `firestore.rules`, ale zadanie czeka na zatwierdzenie przez Kamila w środowisku GitHuba „produkcja”
  (Review deployments). Sekret `FIREBASE_SERVICE_ACCOUNT` jest sekretem tego środowiska, a jego klucz należy do osobnego konta
  usługi z samą rolą Firebase Rules Admin (nie do firebase-adminsdk-fbsvc). Nie wgrywaj reguł inaczej niż przez ten workflow.
  Zadanie „test” (testy reguł na emulatorze w `testy-regul/`) rusza przy zmianie `firestore.rules`, `firebase.json`, `testy-regul/` i `rules.yml`, także w pull requestach. Deploy ma `needs: test` i rusza tylko po pushu zmieniającym `firestore.rules` albo ręcznie na `main`.
  Lokalnie: `cd testy-regul && npm ci && npx --yes firebase-tools@13.35.1 emulators:exec --only firestore --project demo-dziennik "npm test"`
  (wymaga Javy 21 i pobrania emulatora z storage.googleapis.com – w sesji Claude zwykle zablokowane, wtedy sprawdza Actions).
  Każda zmiana `firestore.rules` wymaga dopisania lub poprawienia testu w tym samym commicie.
  Po pushu powiedz Kamilowi, żeby zatwierdził wdrożenie, i sprawdź wynik: `gh run list -R Kiwwi0/dziennik-silowni -w rules.yml -L 1`
  (do zatwierdzenia status to „waiting”).
  Strona używa Firebase App Check (zlecenie A7: `ReCaptchaEnterpriseProvider`, klucz witryny `APPCHECK_SITE_KEY` w app.html obok `FIREBASE_CONFIG`; App Check startuje dopiero, gdy skrypt reCAPTCHA da się pobrać i `navigator.onLine` nie jest fałszem (`acStart`, A7a: SDK nie obsługuje błędu pobrania skryptu, a `execute()` bez ramki reCAPTCHA wisi, więc bez tego start offline stawał), a pobranie tokenu ma limit `APPCHK_TOKEN_MS` = 4 s (`TimedProvider`); start bez modułu lub tokenu działa jak dotąd, wymuszanie w konsoli włącza właściciel).
  Klucz API Firebase jest ograniczony do adresu https://kiwwi0.github.io/*, więc pełny test z prawdziwą bazą jest możliwy tylko na żywej stronie, nie z sesji ani z localhost.
  Wspólna baza produktów (C5, `zrodla/DIETA.md` „C5 – stan”): zapis w `foods/` i `reports/` tylko z wpisem `users/{uid} = {fid}` (`sharedUser`);
  poprawki to zgłoszenia `reports/{kod}_{w|n}_{konto}`, które zatwierdza konto właściciela („Admin”): `OWNER_FID` (app.html) i `ownerFid()` (reguły) zmieniać tylko razem.
  Udostępnianie planów: `shares/{KOD}` (6 znaków), w app.html `sharePayload`, `syncShares`, `shareSanitize`, `SHEETS.share/shareImp`,
  ACT `planShare`, `shareFind`, `shareAdd`, `shareStop`; link `?plan=KOD`.

## Budowanie, test, wdrożenie (z katalogu repozytorium)
- Zależności: `python3 -m pip install -r testy/dymny/requirements.txt` (Playwright i **Pillow** – `build_web.py` bez Pillow nie zbuduje ikon PNG; `build.py` Pillow nie wymaga).
- Strona: `python3 -I zrodla/build_web.py .` → `web/` (wstawia bazę ćwiczeń, produkty, Firebase, manekina 3D, wersję service workera, ikony i manifest).
- Wersja testowa: `python3 -I zrodla/build.py` → `zrodla/dist/index.html` (bez Firebase i bez 3D; dane w localStorage).
- Testy logiki (E3), jedna komenda: `python3 testy/logika/uruchom.py` (buduje wersję testową i równolegle uruchamia zapis, progresję, ocenę planu, postępy, dietę, dane i kopię, kompletność danych, `produkty.csv`; ok. 1 min; `--pokrycie` = tabela funkcji, `--szczegoly` = każdy przypadek). Funkcje biorą się ze zbudowanego `zrodla/dist/index.html`, nie są kopiowane do testów; nowa funkcja logiki = przypadek zwykły i brzegowy w `testy/logika/*.py`, a poprawka błędu zaczyna się od testu, który go pokazuje (błąd, którego nie naprawiasz od razu: `znany='opis'` i `znany_tekst='fragment komunikatu'` przy przypadku; inny wyjątek = błąd). Karta ćwiczenia (D5), test dymny i start offline zostają osobno (ekrany, nie logika).
- Test: `python3 testy/dymny/dymny.py --silniki chromium` (lokalnie Chrome z `/usr/bin/google-chrome`; WebKit zwykle tylko w Actions) zamiast własnych skryptów,
  a zasada brzmi: nowy błąd = nowy krok w tym teście (błąd aplikacji, którego nie naprawiasz od razu, wpisz do `ZNANE_BLEDY` z numerem).
- Wszystkie testy lokalne (kolejność jak w `test.yml`, po `build.py` i `build_web.py`): `node testy/zapis/test_zapis.js` (i `SEEDS=40 node …` przed zmianą zapisu),
  `python3 testy/progresja/test_progresja.py`, `python3 testy/ocena/test_ocena.py`, `python3 testy/dieta/test_dieta.py`, `python3 testy/postepy/test_postepy.py`,
  `python3 testy/karta/test_karta.py`, `python3 testy/dymny/dymny.py --silniki chromium`, `python3 testy/offline/offline.py --silniki chromium`;
  testy reguł bazy (`testy-regul/`) tylko przy zmianie reguł (zwykle w Actions). Dymny, karta i offline trwają kilka minut – uruchamiaj w tle z logiem do pliku.
- Test logiki zapisu planów i treningów (A6): `node testy/zapis/test_zapis.js` (Node, bez przeglądarki i bez Firebase; sztuczny serwer i dwa urządzenia,
  plik `zrodla/src/zapis.js` jest ten sam, który `build.py` i `build_web.py` wklejają do strony). Nowy błąd w scalaniu/kolejce = nowy przypadek tam.
  Testy losowe 32 i 35 (35 z przeplotem transakcji) na 40 ziarnach (przed scaleniem zmian w zapisie): `SEEDS=40 node testy/zapis/test_zapis.js` (domyślnie 2 ziarna; `SEED=n` – jedno).
  Test dymny ma kroki „zapis: …” (sztuczny Firebase w `SZTUCZNY_FIREBASE`) i „kopia zapasowa” (porównanie z `testy/zapis/kopia_przed.json` – eksport z `main` @ e82b8c6
  na stanie z `kopia_stan.json`; zmiana formatu kopii = świadoma zmiana tego pliku). Żaden z nich nie sprawdza prawdziwego Firebase (SDK, tryb samolotowy) – to robi właściciel po wdrożeniu.
- Test logiki progresji (B4): `python3 testy/progresja/test_progresja.py` po `build.py` (Chromium, sztuczne dane, woła funkcje strony); rusza w `test.yml`. Zmiana w `progSuggest`/`progHint`, ciężarach startowych (`startKg`), przerwach superserii (`ssRest`) = przypadek tam.
  Pola planu z B4: `item.kgAt` (kiedy ciężar wpisano ręcznie; tylko `BIND.pset`; trening startuje z ostatniego treningu ćwiczenia, chyba że `kgAt` jest późniejsze) i `set.bReps` (cel bazowy powtórzeń do podpowiedzi; tylko `BIND.pset` i szablony, brak = obecny cel; w treningu `tBase`).
  `finishSave` żadnego z nich nie ustawia. Nowe pole planu dopisz do `importSanitize` i `shareSanitize` (wyjątek: `kgAt` celowo nie przechodzi przez udostępnianie –
  ciężar autora wygrywałby z historią odbiorcy). `bReps` jest w `LIM` (przycina go `clampSets`, także w `normalize`). Gdy `kgAt` wygrał, ćwiczenie w treningu ma `fromPlan` i `progHint` milczy.
  Rada po `PROG_MISSES` proponuje zejście o co najmniej `PROG_DROP` (5%) w pełnych krokach sprzętu i „Ustaw” wpisuje ten ciężar. W edytorze planu −/+ przerw w superserii ustawia wspólną wartość całej grupie (jak `wRest`).
  Serie rozgrzewkowe (F2): znacznik `set.warm === true` przy serii (plan, trening w toku, zapis; brak pola = seria robocza, `false` i inne wartości `clampSets` usuwa). Stuknięcie w numer serii
  (ACT `psetWarm`, `wWarm`, `sedWarm`) zamienia go na „R”. Statystyki biorą `workSets`/`workCount` (`sessEx` ma `sets` = tylko robocze, `all` = z rozgrzewkami; `n` w zapisie = liczba serii roboczych):
  seria tygodnia, objętość, rekordy, Postępy, `progSuggest` (rozgrzewka ma `null` w `sets`/`down`), „Ustaw”, „Szybka zmiana”, wypełnianie w dół i `startKg` (numer serii roboczej, rozgrzewka z planu). Po rozgrzewce brak pytania o zapas.
  Nowe miejsce, które czyta serie z zapisów lub planu, ma użyć `workSets`, a nowy obiekt serii skopiować znacznik przez `warmFlag`. Przypadki: `testy/progresja` (F2-*), `testy/ocena` (F2-O*), `testy/postepy` (F2-P*), krok „F2” w teście dymnym.
  Numer serii jest przyciskiem, więc nie klikaj go w testach jako „miejsca neutralnego” (do wyjścia z pola służy nagłówek wiersza).
- Test logiki liczenia serii i oceny planu (B8, B7): `python3 testy/ocena/test_ocena.py` po `build.py` (Chromium, sztuczne dane); rusza w `test.yml`.
  Mięśnie ćwiczenia w `MUSCLE_EX`: `p` = główne (1 seria), `s` = pomocnicze (0,5), `st` = stabilizujące i chwyt (0; manekin pokazuje je jak pomocnicze, `bmShown`).
  Ćwiczenia z grupy Cardio nie liczą się do serii (`isCardio`). Zmiana tabeli, liczenia, celów, `planReview` albo szablonów = przypadek tam.
  Cele (B7): `wkGoal` (`WK_TARGET`, ok. 10 serii tygodniowo; części klatki i barków po połowie `WK_PART`); partie z `f < 1` tylko informacyjnie (`wkExtra`).
  Gotowe programy (`TEMPLATES`) przy treningach = liczbie dni muszą mieć odznakę, zero braków, zero zmian kolejności i dzień ≤ 25 serii (test B7-2;
  przegląd liczb: `testy/ocena/analiza_szablonow.py`). Kolejność: zgłaszamy tylko wyraźne zamiany (`ordBefore`).
  Mapa tygodnia (D2, przypadki w tym samym teście; zmiana `weekStats`, `weekCard`, `vWeek` = przypadek tam): partia z ≥ `WK_RECENT_SETS` (6) seriami w `WK_RECENT_H` (36) godzinach
  ma tylko informację „trenowane dziś / wczoraj / przedwczoraj” (`wkWhen`), bez poleceń odpoczynku; obie liczby to heurystyka.
- Test logiki Postępów i podsumowania (D1): `python3 testy/postepy/test_postepy.py` po `build.py` (Chromium, sztuczne dane); rusza w `test.yml`.
  Zmiana w `sessEx`, `repStats`, `progress`, `progTempo`, `lastFor`/`matchView`, `newRecords`, `cmpLast` albo liczbach w Postępach i podsumowaniu = przypadek tam.
  Zasady: ćwiczenie wpisane w treningu kilka razy liczy się razem (`sessEx`); karta treningu bierze z ostatniego razu jeden dopasowany zestaw serii (`matchView`:
  po liczbie serii i celu powtórzeń, kolejność tylko między identycznymi pozycjami, niepewne = pierwsze wystąpienie) i z niego liczy ciężary startowe, „ost.” i radę (`cardPick`, `itemPick`);
  szacowane maksimum tylko z serii do `E1_MAX_REPS` powtórzeń (1 powt. = ciężar); sprzęt „Masa ciała” bez szacunku i objętości (kg = dodatkowe obciążenie, masy ciała nie doliczamy);
  serie na powtórzenia i na czas osobno (rodzaj z ostatniego treningu); zastój po `STALL_N` treningach i `STALL_DAYS` dniach bez poprawy; podsumowanie porównuje tą samą miarą co Postępy,
  a rekord ciężaru i rekord powtórzeń przy ciężarze są osobne.
- Test logiki diety (C1): `python3 testy/dieta/test_dieta.py` po `build.py` (Chromium, sztuczne dane; przypadki „baza” na sztucznym Firebase
  z testu dymnego); rusza w `test.yml`. Zmiana w przeliczaniu wpisów (`qtyMacro`, `p100`), celach dnia (`goalsFor`, `stampGoal`, `restampGoals`),
  zapisie i błędach diety (`flushDiet`, `dietClose`, nasłuchy), ekranie dodawania i tygodniu albo skanerze i wspólnej bazie (`scanResolve`,
  `fromShared`, `sharedHeld`, `storeEan`, `offToProd`) = przypadek tam. Tam też masa ciała (D4): zmiana w `wtAvg7`, `wtTrend` (od `WT_TREND_MIN` pomiarów
  w każdym z dwóch tygodni), `calcWeight` (pomiar starszy niż `WT_FRESH_DAYS` dni → pole na aktualną masę) = przypadek tam. `dietClose` wysyła czekające zmiany, więc musi być wołane,
  póki `FOLDER` wskazuje zamykane konto.
- Test karty ćwiczenia (D5): `python3 testy/karta/test_karta.py` po `build.py` (Chromium, sztuczne dane, sztuczny YouTube, prawdziwy model 3D z `web/` na programowym WebGL); rusza w `test.yml`.
  Zmiana w `SHEETS.ex`, `ytMount`/`ytStart`, `bm3dMount` = przypadek tam. E6-02: samo otwarcie karty nie łączy się z YouTube i nie ładuje modelu – film startuje po stuknięciu (`ytStart`),
  model w karcie po stuknięciu w manekina albo gdy widać `BM3_SEEN` jego miejsca (`bm3dWatch`); mapa tygodnia ładuje model od razu, jak dotąd.
  Na wysokim ekranie (iPad, komputer), gdzie miejsce manekina widać od razu, model ładuje się więc już przy otwarciu karty – to zamierzone („po stuknięciu albo gdy widać”).
  E7-02: karta pokazuje historię ćwiczenia (`exHistCard`, `drawExChart`; bez historii nic). Rekordy, wiersze i główny wykres karty i Postępów idą ze wspólnych `progKind`, `progRecords`, `progMainChart`, `progDate`, `progSets`
  – nie licz ich w karcie osobno.
  E3-22: zamienniki (`swapCandidates`) – punkty za wspólne mięśnie plus premia za tę samą partię, a tylko w niej za poziom `ORDER_TIERS` (`SWAP_*`; pola 20–28 to jeden poziom, `swapLevel`),
  w tej samej partii wystarczy dopasowanie przez mięsień pomocniczy kandydata, z jednego pola innego niż pole oryginału najwyżej `SWAP_PER_TIER` propozycji,
  własne ćwiczenia są kandydatami (do `SWAP_OWN` z partii ma zawsze miejsce), cardio tylko za cardio. Zmiana punktów = przypadek tam.
- Test kopii, eksportu i przywracania (D7): `python3 testy/kopia/test_kopia.py` po `build.py` (Chromium, sztuczne dane, sztuczny Firebase tylko dla kopii); rusza w `test.yml`.
  Zmiana w `exportPrep`, `exportFile`, `fileSave`, `csvSessions`/`csvDiet` (średnik, przecinek dziesiętny, BOM, cudzysłowy, apostrof przed `= + - @`), `importFrom`, `saveSessions`, `bkSessions` albo przypomnieniu o kopii (`bkRemindMaybe`) = przypadek tam.
  Kopia (JSON) ma ten sam format co zawsze; kopia i eksport biorą WSZYSTKIE treningi osobnym zapytaniem (`bkSessions`), a nasłuch tylko `SESS_LIMIT` najnowszych. Przywracanie: lista treningów zapisana raz, do bazy paczkami (`SESS_BATCH`).
- Test porządku w pamięci przeglądarki i usuwania kont (D7): `python3 testy/pamiec/test_pamiec.py` po `build.py` (Chromium, sztuczne dane, sztuczny Firebase); rusza w `test.yml`.
  `LS.set` zwraca wynik (przy pełnej pamięci najpierw `lsGc`, potem jeden komunikat `lsFull`). Kopia lokalna dni diety na koncie w bazie = tylko okno `DIET_WINDOW` (60 dni, `dietLsDays`).
  Konto nieotwierane od `ACC_STALE_DAYS` (90) dni traci lokalne dane (`lsGc`, znacznik `dz.f.<id>.seen`), chyba że ma niewysłane zmiany; konto usunięte w bazie traci je od razu (`accGone` w `watchFolders`, `accPurge`).
  Przerwane usuwanie konta zostawia `dz.delPend` (kody udostępnień, nazwa): `folderOpen` proponuje dokończenie, `folderDeleteGo` je kończy. Zmiana któregokolwiek z nich = przypadek tam.
  E7-04: mięśnie własnego ćwiczenia (formularz `cfMuscles`, lista `CF_MUSCLES` = klucze `MUSCLE_COARSE`) zapisują się w istniejących polach `primary` / `secondary`
  (przechodzą przez `normalize`, `importSanitize`, `shareSanitize`); `primary` puste albo bez żadnej znanej nazwy = mięśnie z partii. Nowa nazwa w `MUSCLE_COARSE` = dopisz ją do `CF_MUSCLES` (pilnuje test).
- Test startu bez sieci (A7a): `python3 testy/offline/offline.py --silniki chromium[,webkit]` (z katalogu repozytorium; potrzebuje Node i npm – przy pierwszym uruchomieniu buduje do katalogu tymczasowego prawdziwe moduły Firebase 10.14.1 z npm pod adresem udającym gstatic).
  Prawdziwy service worker i SDK; sztuczne są tylko odpowiedzi Google (logowanie anonimowe, token App Check, skrypt reCAPTCHA), baza jest nieosiągalna. Sprawdza po wejściu online i „zniknięciu sieci”: odświeżenie i nowa karta pokazują dane,
  Firebase startuje (`FB.db`) i logowanie się rozwiązuje, zmiana planu i trening zapisują się lokalnie (stan, kolejka, lista niewysłanych); osobny scenariusz: internet jest, ale skrypt reCAPTCHA niedostępny (bloker).
  Rusza w `test.yml` po teście dymnym (Chromium i WebKit). W WebKit trasy Playwrighta omijają żądania przez service worker (runner ma internet), więc tam limity są luźniejsze, bez asercji logowania i bez `set_offline` – wiarygodny jest tylko Chromium. Scenariusz „libs-puste” opisuje znane ograniczenie (brak modułów Firebase w pamięci = Firebase nie wstaje do przeładowania; dane lokalne działają).
- Test trwałej pamięci modelu 3D (D7, E6-01): `python3 testy/offline/model3d.py` po `build_web.py` (prawdziwy service worker ze `web/`, serwer lokalny, Chromium z programowym WebGL; rusza w `test.yml`).
  Model (`models/`), `lib/` (poza `zxing-`, który ma pamięć `libs`) i `miesnie3d.js` leżą w trwałej pamięci `assets` (nie kasuje jej `activate`); klucz = adres z `?v=` albo skrót z budowania (`ASSET_HASH` w `sw.js`);
  stara wersja pliku znika dopiero po zapisaniu nowej. Zmiana w tej gałęzi service workera (`build_web.py`) = przypadek tam.
- Szkielet strony i dane testowe (`S.plans = templatePlans(...)`, `render()`) zna sam test dymny i testy logiki – nie odtwarzaj ich we własnych skryptach, uruchom test dymny.
- Automat `test.yml` (push i pull request): build + build_web + `git diff --exit-code web/` (bez PNG) + test dymny w Chromium i WebKit (iPhone 11 Pro i 390×844, jasny i ciemny)
  oraz w Chromium dodatkowo prawdziwa strona `web/index.html` (kończy na wyborze konta, bo Firebase jest odcięty).
  Ikony PNG w `web/` porównuje po pikselach, nie po bajtach, `testy/porownaj_png.py` (bajty PNG zależą od wersji zlib; brakująca ikona to błąd).
- Wdrożenie: build_web → commit → push `main`; `pages.yml` wdraża po zielonym `test.yml` (czerwony test wstrzymuje wdrożenie).
  Ręczne wdrożenie (workflow_dispatch w Actions, tylko z `main`) omija test – używaj go świadomie. `pages.yml` pomija commit, który nie jest już końcówką `main`. Strona żywa nie jest osiągalna z sesji (proxy), testuj lokalnie.

## Pliki kodu strony (E1) i jak zbudowany jest kod
Wspólny kod obu skryptów budujących (`foods_json`, `exercises_json`, `inject_app`, `inject_anim`, `zloz_szablon`) jest w `zrodla/budowanie.py`; nie kopiuj go z powrotem do `build*.py`.
`build.py` i `build_web.py` wklejają do szkieletu `src/app.html` style `src/app.css` (znacznik `/*__APP_CSS__*/`) i skrypt: wszystkie pliki
`src/app/NN-*.js` w kolejności numerów, sklejone bez zmian (`/*__APP_JS__*/`); potem animacje, `zapis.js`, dane i Firebase jak dotąd. Nowy plik skryptu to
nowy numer w `src/app/` (kolejność kodu ma znaczenie: jeden wspólny zakres, brak modułów). Zbudowana strona jest bajt w bajt taka jak z jednego pliku.
Rozmiary (stan z 6.12.2026, `wc -c`): `src/app.html` 2,9 KB (szkielet), `src/app.css` 52,7, `01-dane-stan` 19,3, `02-zapis` 45,4, `03-plany` 38,1, `04-cwiczenia` 22,6, `05-historia` 27,0, `06-plany-ocena` 31,4, `07-wykresy` 20,7,
`08-arkusze` 32,7, `09-trening` 36,3, `10-akcje` 60,4, `11-dieta` 73,0, `12-dieta-baza` 30,7, `13-dieta-akcje` 51,7; poza tym `src/zapis.js` 41,5, `anim.js` 25,2, `anim_ex.js` 47,7, `anim_body.js` 63,9, `muscles.js` 11,3, `miesnie3d.js` 7,5; model `web/models/miesnie.glb` 4,6 MB; zbudowany `web/index.html` ok. 843 KB.
Mapa „segment → pliki” (granice to nagłówki sekcji w kodzie; czytaj tylko pliki segmentu, nie wszystkie):
| Segment | Pliki w `zrodla/src/app/` |
|---|---|
| wszystkie segmenty | `08-arkusze.js` (`SHEETS`, arkusze od dołu) i `10-akcje.js` (`ACT`, `BIND`) są wspólne: każdy segment ma tam swoje arkusze, akcje i pola |
| 1 Plany | `03-plany.js` (render główny, start treningu z karty, edytor planu, gotowe plany, kolejność), `06-plany-ocena.js` (zamiennik, pokrycie, podpowiedź kolejnych ćwiczeń, ocena planu; na końcu też `vHistory`) |
| 2 Trening | `09-trening.js` (karta treningu, progresja `progSuggest`, `startWorkoutFrom`, `endWorkout`); akcje treningu w `10-akcje.js`; `lastFor`, `matchView` w `03-plany.js`; `ssRange` (superserie) w `01-dane-stan.js` |
| 3 Biblioteka ćwiczeń | `04-cwiczenia.js` (lista, filmy, odtwarzacz animacji, mapa mięśni i manekin); historia w karcie ćwiczenia: `exHistCard`, `drawExChart`, `progRecords` w `05-historia.js` |
| 4 Historia i analiza | `05-historia.js` (edycja zapisanego treningu, `sessRow`, `progress`, kalendarz, mapa tygodnia), `06-plany-ocena.js` (`vHistory`), `07-wykresy.js` (tempo progresu, wykresy, masa ciała), statystyki serii (`sessEx`, `repStats`, `newRecords`, `cmpLast`) na początku `03-plany.js`; `progRecords`, `exHistCard`, `drawExChart` w `05-historia.js` |
| 5 Ustawienia i dane | `01-dane-stan.js` (dane, `LIM`, stan, kopie), `applyTheme` w szkielecie `src/app.html`, `02-zapis.js` (Firebase, foldery, udostępnianie, PIN), `08-arkusze.js` (`SHEETS`), `10-akcje.js` (`ACT`, `BIND`) |
| 6 Manekin | `04-cwiczenia.js` (`bodyMap`, `bm3dMount`), poza tym `src/muscles.js`, `src/anim_body.js`, `src/miesnie3d.js` |
| 7 Dieta | `11-dieta.js` (wstęp, zapis, widok, tydzień, arkusze), `12-dieta-baza.js` (wspólna baza, OFF, skaner, zgłoszenia), `13-dieta-akcje.js` (akcje, kalkulator, masa ciała, posiłki); wykres i liczenie masy ciała (`wtCard`, `wtAvg7`, `wtTrend`) w `07-wykresy.js`; `SHEETS`/`ACT` diety w plikach 11–13, nie w `08`/`10` |
| 8 Strona i aplikacja natywna | `zrodla/*.py`, `zrodla/tools/`, `.github/workflows/`, dokumenty (`README.md`, `zrodla/README.md`, `CLAUDE.md`, `zrodla/DIETA*.md`), `web/sw.js`, `DziennikSilowni/` – bez plików `src/app/` |
Granice i nazwy plików określa lista `BOUNDS` w `zrodla/tools/podziel_app.py`. Style: `src/app.css`.
Kolejność scalania (zalecana): najpierw czekające PR-y do jednoplikowego `main`, dopiero potem odtworzenie podziału skryptem na aktualnym `main`.
- Jednoplikowy `main` ze wszystkimi scalonymi zmianami: `python3 -I zrodla/tools/podziel_app.py` (dzieli `src/app.html`, nadpisuje `src/app.html`, `src/app.css`, `src/app/*.js`;
  deterministyczny podział, kończy się sprawdzeniem, że sklejony wynik jest identyczny z wejściem). TYLKO w tym przypadku wolno wołać skrypt bez `--out`
  (na już podzielonym `src/` skrypt odmawia bez `--nadpisz`, bo cofnąłby zmiany scalone po podziale, np. E4).
- Gałąź (PR) zmieniająca jednoplikowy `app.html`, gdy `main` jest już podzielony: NIGDY „jedna gałąź → podziel” (to nadpisałoby `src/` wersją z gałęzi). Droga trójstronna:
  podziel `app.html` z merge-base i z gałęzi do katalogów tymczasowych, zrób diff i nałóż go na podzielony `main` przez `git apply --3way`:
  ```
  B=$(git merge-base origin/main origin/GAŁĄŹ)
  git show $B:zrodla/src/app.html > /tmp/e1_baza.html; git show origin/GAŁĄŹ:zrodla/src/app.html > /tmp/e1_gal.html
  T=$(mktemp -d); git init -q $T; git -C $T config user.email x@x; git -C $T config user.name x
  python3 -I zrodla/tools/podziel_app.py /tmp/e1_baza.html --out $T && git -C $T add -A && git -C $T commit -qm baza
  python3 -I zrodla/tools/podziel_app.py /tmp/e1_gal.html --out $T --nadpisz && git -C $T add -A && git -C $T diff --cached --binary > /tmp/e1.patch
  GIT_ALTERNATE_OBJECT_DIRECTORIES=$T/.git/objects git apply --3way --directory=zrodla/src /tmp/e1.patch
  ```
  Konflikty (znaczniki w plikach `src/app/*.js`) rozwiąż ręcznie. Pozostałe pliki PR-a (testy, CLAUDE.md itd.): `git diff $B origin/GAŁĄŹ -- . ':!zrodla/src/app.html' ':!web' | git apply --3way`;
  `web/` zbuduj od nowa. Sprawdzone na PR #28 (`d5-karta-cwiczenia`): patch dotyka 4 plików (`app.css`, `04-cwiczenia.js`, `08-arkusze.js`, `10-akcje.js`), nakłada się bez konfliktów,
  a zbudowane `web/index.html`, `zrodla/dist/index.html` i `web/sw.js` są identyczne co do bajta z budowaniem jednoplikowego scalenia `origin/main` + `origin/d5-karta-cwiczenia`.
- `--out KATALOG` zapisuje gdzie indziej, `--sprawdz` tylko sprawdza. Gdy zmieni się nazwa nagłówka sekcji, skrypt zatrzyma się z komunikatem – popraw wtedy `BOUNDS`.
- Po podziale zawsze: `python3 -I zrodla/build_web.py .` i `cmp` z wynikiem sprzed podziału (powinien być identyczny).
Zadania po scaleniu podziału i czekających PR-ów: E1-3 (stałe w jednym bloku, E6-09d) – osobne zlecenie; nie robić go wcześniej (zmienia bajty i kolejność kodu).

## Jak zbudowany jest kod strony (pliki `zrodla/src/app/*.js`)
- Stan: `S = {plans, custom, settings}` (osobny dla każdej osoby), `SESS` (zapisane treningi), `ACTIVE` (trwający trening,
  localStorage `dz.active`). Zapis: `commit()` / `persist()` (plany), `saveActive()` (trening), `saveSession()`.
  Zapis w bazie (tryb „fire”, zlecenie A6, plan w `zrodla/plany/A6-zapis-planow-i-treningow.md`): `data/state` w układzie v3 (mapy `pm`/`cm` po id z czasem `u`, kolejność `po`/`co`,
  nagrobki `pt`/`ct`, znacznik `full`, lustro `plans`/`custom`/`settings` w starym układzie dla starych kart). `persist()` porównuje stan z poprzednim i wpisuje zmiany do kolejki
  (`Z.q`, localStorage `dz.f.<konto>.zq`); `flushFire()` zapisuje kolejkę jedną transakcją (A6f): odczyt dokumentu, `ZP.txPlan` (scalanie + tylko pozycje, usunięcia i nagrobki nowsze niż w bazie; zmienione pola przez
  `mergeFields`, migracja i naprawa po starej karcie w tej samej transakcji), po zatwierdzeniu `ZP.settleTx`; bez sieci nic nie wysyła (kolejka czeka w localStorage). Transakcja idzie przez `zRun` z limitem czasu `ZTX_MS` (A6g: zawieszona zwalnia blokadę, spóźniony wynik tylko rozlicza kolejkę). Nie dodawaj `setDoc`/`updateDoc` na `data/state`
  (pilnuje test 33, limit czasu – 33b). Nasłuch w `openFolder` scala (`ZP.merge`, zrodla/src/zapis.js). Kolejkę (`.zq`) i stan (`.state`) konta wolno zapisywać do localStorage tylko przez `ZP.store` / `ZP.settle` / `ZP.settleTx` (łączą się z zapisem drugiej karty). Pilnują tego dwa testy: test 31 (statyczny, w `test_zapis.js`) szuka w `app.html` bezpośrednich `LS.set` z `lsKey('state')`, `ZP.stateKey`, `ZP.zKey` i `zKey`, także przez zmienną (nie zobaczy klucza zbudowanego inaczej),
  a krok dymny „zapis: dwie karty…” łapie w czasie działania każdy zapis klucza `.zq`/`.state` poza `ZP.store` / `ZP.settle` / `ZP.settleTx`.
  Treningi: lista niewysłanych `dz.f.<konto>.unsent` (`sessMark`/`sessUnmark`/`sessSend`/`sessResend`, `ZP.mergeSessions`).
- Widoki: `render()` → `vHome`, `vPlans`, `vExercises`, `vHistory`, `vDiet` (zakładka Dieta); w nich `vPlanEditor`, `vWeek` (mapa tygodnia), `vFolders` (konta); trening to nakładka `renderWorkout()`.
- Arkusze od dołu: `SHEETS[typ]`, otwieranie `openSheet({type, ...})`, odświeżenie `renderSheet()`.
- Kliknięcia: `data-act="x"` → `ACT.x(el)`. Pola: `data-bind="x"` → `BIND.x(t)`.
- Pomocnicze: `esc`, `fmtN`, `pl` (odmiana), `svg(ikona)`, `toast`, `confirmBox`, `LS` (localStorage), `getEx(id)`.
- Kolory jako zmienne CSS w `:root`, ciemny motyw w `@media (prefers-color-scheme: dark)` i `:root[data-theme="dark"]`.
- Limity wpisów: `LIM` (200 kg, 100 powt., 3600 s), `MAX_SETS = 20`, `limitInput`, `clampSets`.

## Segmenty (osobny czat na każdy) i ich kod
1. **Tworzenie planów** – `vPlans`, `vPlanEditor`, `vItem`, `newItem`, `TEMPLATES`/`templatePlans`, kolejność ćwiczeń
   (`ORDER_TIERS`, `exOrd`, `suggestOrder`, `vOrderHint`), ocena planu (`planReview`, `planReviewCard`, `planBadge`, `planTime`,
   `PR_*`), pokrycie programu (`planGroupSets`, `programSets`, `programGaps`, `coverageCard`), podpowiedzi (`planNext`, `nextCard`),
   `SHEETS.templates/pick/addToPlan`; ACT `newPlan`, `editPlan`, `psetAdd`, `itemSS`, `itemSwap`, `covAdd`, `order*`, `tplAdd`;
   BIND `planName`, `pset`, `note`.
2. **Trening w praktyce** – `startWorkoutFrom`, `newWorkoutEx`, `wCard`, `renderWorkout`, `curIndex`, `afterSetDone`, superserie
   (`ssRange`, `ssPos`, `ssUnlink`), przerwy i minutnik (`startTimer`, `updateTimer`, `onTimerEnd`, `tick`, `alarm`, `requestWake`),
   `platesHTML`, progresja (`kgStep`, `progSuggest`, `progHint`), `lastFor`, `buildSession`, `endWorkout`,
   `SHEETS.finish/summary/swap`; ACT `startPlan`, `toggleSet`, `wAddSet`, `wDelSet`, `wRest`, `wMenu`, `wSS`, `wSwap`, `wProg`,
   `wNoteOpen`, `wMove`, `wDelEx`, `wAddEx`, `tb*`, `finishOpen`, `finishSave`, `discardAsk`; BIND `wset`, `wnote`, `finUpd`.
3. **Biblioteka ćwiczeń** – `EX`/`EXMAP` (z `dist/exercises.json`; `build_data.py` buduje go z `content/*.txt`, wymaga free-exercise-db),
   `allEx`, `filterEx`, `vExercises`, `fillExList`, `SHEETS.ex/custom`, filmy YouTube (`YT_SRC`, `YTV`, `ytMount`, `ytFigure`…),
   zapasowe animacje (`src/anim.js`, `src/anim_ex.js`, `animMount`…); ACT `exOpen`, `exInfo`, `custom*`, `yt*`.
4. **Historia i analiza** – `vHistory`, `sessRow`, `sessEx`, `repStats`, `progress`, `progTempo`, `newRecords`, `cmpLast`, wykresy (`CHARTS`, `chartCard`, `drawChart`), `calendarCard`, `weekStreak`,
   mapa tygodnia (`WK_GROUPS`, `WK_TARGET`, `perWeek`, `freqSeg`, `weekStats`, `wkHeat`, `wkSuggest`, `weekCard`, `vWeek`),
   `SHEETS.session`; ACT `hist`, `calNav`, `sessOpen`, `sessDel`, `wkMore`, `setFreq`.
5. **Ustawienia i dane** – `applyTheme` (skrypt na początku), `SHEETS.settings/folders`, ACT `setTheme`, `setStep`, `folder*`,
   `exportCopy`, `importAsk`; BIND `setting`; zapis i Firebase (`store`, `initFirebase`, `openFolder`, `initStore`, `persist`,
   `flush`, `saveSession`, `normalize`), `DEF_SETTINGS`, `firestore.rules`.
6. **Manekin i mięśnie** – dwie różne rzeczy, nie mieszaj ich:
   - **Model 3D i manekin** (kosztowny; przed ruszeniem powiedz Kamilowi o koszcie): `src/anim_body.js` (płaski manekin `BODYMAP`, `bodyMapFigs`), `src/miesnie3d.js` (obracany 3D, three.js,
     model `web/models/miesnie.glb` 4,6 MB), w kodzie strony `bodyMap`, `BM3`, `bm3dMount`; `zrodla/model3d/` – jak powstał model (BodyParts3D, licencja CC BY-SA). **Nie generuj modelu od nowa bez zgody.**
   - **Tabela mięśni ćwiczeń** (tania zmiana, jak poprawka danych): `src/muscles.js` (`MUSCLE_EX` – `p` główne, `s` pomocnicze, `st` stabilizujące; `MUSCLE_COARSE`), `exMuscles`, `bmShown`; zmiana = przypadek w `testy/ocena/test_ocena.py`.
7. **Dieta** – zbudowana (zakładka Dieta). Aktualny opis stanu (ustalenia, dane, zapis, mapa funkcji, „Na później”) jest w `zrodla/DIETA.md` – czytaj go zamiast tego czatu; pełny plan budowy w `zrodla/DIETA-archiwum.md`;
   dane startowe produktów `zrodla/content/produkty.csv` (kontrola `python3 -I zrodla/check_produkty.py`). Kod: `11-dieta.js` – `normalizeDiet`, `normalizeDay`, `persistDiet`, `flushDiet`, `persistDay`, `dietOpen`, `dietClose`,
   `goalsFor`, `stampGoal`, `qtyMacro`, `vDiet`, `dietWeek`, `dietWeekCard`, `SHEETS.dietAdd/dietQty/dietGoals/dietTpl…`; `12-dieta-baza.js` – `sharedGet`, `sharedPut`, `sharedSearch`, `offGet`, `offToProd`, `scanStart`, `scanResolve`,
   `fromShared`, `sharedHeld`, `storeEan`, `fixSend`, `repLoad`, `repApprove`; `13-dieta-akcje.js` – `calcNeeds`, `calcRead`, `tplScale`, `copySource`, `route`; masa ciała (`wtCard`, `wtAvg7`, `wtTrend`, `drawWt`) w `07-wykresy.js`.
   Test: `testy/dieta/test_dieta.py`. Nie usuwaj kodu migracji starego formatu (`DIET_OLD`, `DAY_OLD`) ani `maybeMoveLocalData` – w bazie mogą być stare dokumenty.
8. **Strona i aplikacja natywna (porządki, dokumenty, budowanie)** – skrypty budujące i narzędzia (`zrodla/build.py`, `build_web.py`, `budowanie.py`, `build_data.py`, `check_produkty.py`, `tools/podziel_app.py`), workflow poza `rules.yml`
   (ten należy do segmentu 5), dokumenty (`README.md`, `zrodla/README.md`, `CLAUDE.md`, `zrodla/DIETA*.md`), `web/sw.js` i manifest, aplikacja na iPhone'a `DziennikSilowni/` (wstrzymana).
   Martwy kod usuwaj tylko po wyszukiwaniu potwierdzającym brak odwołań (grep po `zrodla/src`, `testy`, `zrodla/*.py`; uwaga na nazwy w `data-act`, `ACT`, `SHEETS`, klasy CSS i użycia przez `typeof`).
   Nie usuwaj: kodu migracji diety, zapasowych animacji ćwiczeń (`anim.js`, `anim_ex.js`, zastępują film bez sieci), `zrodla/model3d/`, aplikacji natywnej. Tryb zapisu `store.mode === 'cloud'`
   (wersja w claude.ai) zostaje, dopóki Kamil nie potwierdzi, że nikt jej nie używa. Po zmianie dokumentów sprawdź, że każda funkcja i plik wymieniony w tym pliku istnieje (`grep`).

## Oszczędzanie limitu (Kamil ma plan Pro)
Duże zadania: plan pisze Opus (do pliku w repo), buduje Sonnet w nowym czacie, sprawdza Opus w nowym, krótkim czacie
(czyta tylko `git diff` / zmiany z commita). Gdy zadanie lepiej zrobić w nowym czacie, powiedz to Kamilowi wprost
i podaj gotowe zdanie do wklejenia oraz model do wybrania (Sonnet / Opus).

Po każdej zmianie: build_web, test dymny, commit, push, krótkie podsumowanie dla Kamila po polsku.
