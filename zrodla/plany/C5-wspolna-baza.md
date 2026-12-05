# C5 – wspólna baza produktów i zgłoszenia poprawek (plan, wersja 2)

Zlecenie C5 z raportu audytu (E1-03, E4-03, lista z E4-04, E4-15, E4-16). Wersja 2 (4.12.2026, Opus) zastępuje wersję 1 z głosowaniem:
po sprawdzeniu wersji 1 Kamil zmienił decyzję P4. C1–C4 są już na `main` (0d5d84d). Budowa na gałęzi `c5-wspolna-baza`, PR #23 z bazą `main`.

**Decyzja właściciela (4.12.2026, zastępuje P4 i założenia z wersji 1):**
1. Poprawka w „Edytuj produkt” działa od razu **tylko u autora** (jak dziś: kopia w „Moich produktach”).
2. Do wspólnej bazy idzie tylko po zaznaczeniu „Zgłoś poprawkę do wspólnej bazy”. Pole jest **domyślnie odznaczone**. Zgłoszenie nie zmienia produktu.
3. Zgłoszenia sprawdza **Kamil w aplikacji**: ekran „Zgłoszenia” widoczny tylko dla jego konta, „Zatwierdź” zmienia produkt w bazie, „Odrzuć” usuwa zgłoszenie.
4. Głosowania nie ma (żadnych progów i liczników).
5. Zostaje z wersji 1: zapis do wspólnej bazy tylko z kontem (`users`), słowa wyszukiwania `s` z uzupełnianiem starych produktów,
   filtr listy po nazwie i marce, porcja osobista. Nowe produkty nadal trafiają do bazy od razu, oznaczone jako niepotwierdzone.

## 1. Dokumenty

| Ścieżka | Co | Stan |
|---|---|---|
| `users/{uid}` | `{fid}` – konto, przez które urządzenie pisze do wspólnej bazy (jak w wersji 1) | nowe |
| `foods/{ean}` | pole `s` (słowa wyszukiwania); nowe pole `vf` (czas zatwierdzenia przez właściciela, liczba) | zmiana |
| `reports/{ean}_{rodzaj}_{fid}` | zgłoszenie: `{ean, kind:'w'|'n', u,k,b,w,t,f}` albo `{ean, kind, n, brand}` + `at` | nowe |
| `foods/{ean}/fix`, `/v` | stare grupy i głosy: tylko odczyt, aplikacja ich już nie używa | zamrożone |

Id zgłoszenia = kod + rodzaj + konto, więc z jednego konta jest najwyżej jedno otwarte zgłoszenie danego rodzaju dla produktu;
ponowne zgłoszenie z tego konta nadpisuje poprzednie. Z wersji 1 znikają `fix2`, `v2`, `acc2` (nigdy nie były wdrożone).

**Konto właściciela:** stała `OWNER_FID` w `firestore.rules` i w `app.html` (zmieniać razem). Id konta Kamila nie jest tajne
(`folders` są czytelne dla każdego), ale nie ma go w repozytorium: Kamil odczyta je w konsoli Firebase (Firestore → `folders` → dokument z jego nazwą)
i poda w czacie budującym. Do tego czasu w kodzie i testach jest wartość testowa, a PR nie może być scalony (sprawdza to test reguł:
`OWNER_FID` różny od wartości testowej w `firestore.rules` na `main` – patrz 6).
Właściciel = urządzenie, które jest członkiem tego konta (PIN, generacja), więc zmiana PIN-u wylogowuje też uprawnienia do zgłoszeń.

## 2. Reguły (`firestore.rules`)
Bloki `folders`, `shares`, funkcja `isMember` – bez zmian. Z wersji 1 zostają: `userPath`, `myFid`, `member`, blok `users/{uid}`, `addWords`,
`validFood` z `s` (plus `vf`), `create` produktu tylko z `s` i przez członka.

```
function isOwner() { return member() && myFid() == OWNER_FID; }     // OWNER_FID – stała, razem z app.html
function validReport(id, d) {
  return d.ean is string && d.ean.matches('^[0-9]{8,14}$') && d.at is int
    && id == d.ean + '_' + d.kind + '_' + myFid()
    && exists(/databases/$(database)/documents/foods/$(d.ean))
    && (d.kind == 'w'
      ? (d.keys().hasOnly(['ean','kind','u','k','b','w','t','f','at']) && d.keys().hasAll(['ean','kind','u','k','b','w','t','f','at'])
        && d.u in ['g','ml'] && numOk(d.k, 900) && numOk(d.b, 100) && numOk(d.w, 100) && numOk(d.t, 100) && numOk(d.f, 100)
        && d.b + d.w + d.t + d.f <= 105)
      : (d.kind == 'n' && d.keys().hasOnly(['ean','kind','n','brand','at']) && d.keys().hasAll(['ean','kind','n','brand','at'])
        && d.n is string && d.n.size() > 0 && d.n.size() <= 80 && d.brand is string && d.brand.size() <= 60));
}
// Zatwierdzenie: tylko właściciel; wartości albo nazwa (z q i s), znacznik vf; porcji, src i kodów nie rusza.
function ownerEdit() {
  return isOwner() && request.resource.data.diff(resource.data).affectedKeys()
    .hasOnly(['u','k','b','w','t','f','n','brand','q','s','vf','at']);
}

match /foods/{ean} {
  allow get: if ean.matches('^[0-9]{8,14}$');
  allow list: if request.query.limit <= 30;
  allow create: if ean.matches('^[0-9]{8,14}$') && validFood(request.resource.data)
    && !request.resource.data.keys().hasAny(['fw','fn','cw','cn','vf']) && 's' in request.resource.data && member();
  allow update: if validFood(request.resource.data) && (ownerEdit() || (member() && addWords()));
  allow delete: if false;
  match /fix/{key} { allow get: if true; allow list: if request.query.limit <= 10; allow write: if false; }
  match /v/{vid}   { allow get: if signedIn() && (vid == 'w_' + request.auth.uid || vid == 'n_' + request.auth.uid); allow list, write: if false; }
}
match /reports/{id} {
  allow create, update: if member() && validReport(id, request.resource.data);
  // autor = id złożone z danych zgłoszenia i MOJEGO konta (równość, nie wzorzec – id kont mogą mieć dowolne znaki)
  allow get, delete: if member() && (id == resource.data.ean + '_' + resource.data.kind + '_' + myFid() || isOwner());
  allow list: if isOwner() && request.query.limit <= 50;
}
```
`validFood`: `'vf'` w `hasOnly`, `(!('vf' in d) || d.vf is int)`. Pola `fw/fn/cw/cn` zostają dozwolone (stare dokumenty), nikt ich już nie zmienia.
`get` nieistniejącego zgłoszenia (aplikacja sprawdza, czy moje istnieje) – `resource` jest wtedy pusty i reguła odmawia; aplikacja traktuje
odmowę jak „brak zgłoszenia”, albo (lepiej, do sprawdzenia na emulatorze) reguła `get` dopuszcza `resource == null` dla id z moim kontem:
warunek: `resource == null`, id ma postać kod (8–14 cyfr) + `_w_`/`_n_` + konto, a końcówka id jest **równa** `'_' + myFid()`
(porównanie wycinka napisu, nie wyrażenie regularne z wklejonym id konta).

Odczyty w regułach: zgłoszenie ok. 4 (users, members, folders, foods), zatwierdzenie ok. 4 (users, members, folders) + usunięcie zgłoszenia w tej samej transakcji.

## 3. Przejście dla istniejących danych
- Produkty `foods/` zostają; brakujące `s` dopisuje `sharedBackfill` (jak w wersji 1).
- Stare `fix/` i `v/` zostają zamrożone i niewidoczne; dawne awanse (`fw/fn`) zostają, dopisek „poprawione przez użytkowników” nadal się pokazuje.
- Produkt zatwierdzony przez właściciela: dopisek „Wspólna baza – sprawdzone” (pole `vf`), produkt bez `vf` i `src:'user'` – „niepotwierdzone” jak dziś.

## 4. Zmiany w `app.html`
- **Zostają z wersji 1 bez zmian:** `sharedUser`, `searchWords`, `sharedPut` (z `s`, próba bez `s` przy starych regułach), `sharedSearch` (dwa zapytania),
  filtr w `fillDietList`, `sharedBackfill`, `storeEan`, `fixDiff` bez porcji, `fixUse` nie rusza porcji.
- **Usunąć:** `FIX_MIN`, `fixKey`, `fixCanon` (o ile nic poza głosowaniem go nie używa), `fixVote`, `fixConfirm`, karty grup (`fixCardHTML` w obecnej postaci),
  odczyt `fix2`/`v2` w `fixLoad`, „Ukryj” zgłoszenia (`fixHidden`).
- **Formularz „Edytuj produkt”:** pole „Zgłoś poprawkę do wspólnej bazy” domyślnie **odznaczone**; pod nim: „Sprawdzi ją właściciel aplikacji.
  Do tego czasu poprawka działa tylko u Ciebie. Porcja zostaje tylko u Ciebie.” Po zapisie z zaznaczonym polem: `sharedReport(rec)` – dla każdej
  różnicy (`w` i/lub `n`) `setDoc(reports/{ean}_{rodzaj}_{FOLDER.id})` po `sharedUser()`; przy odmowie z powodu konta jedna ponowna próba po zapisaniu `users`
  (jak w wersji 1). Toast: „Zgłoszono – czeka na sprawdzenie.” / „Nie udało się zgłosić poprawki. Spróbuj później.”
- **Okno ilości:** gdy moje konto ma otwarte zgłoszenie tego produktu (`get` własnego zgłoszenia, 2 odczyty), karta „Twoja poprawka czeka na sprawdzenie”
  z przyciskiem „Wycofaj” (`deleteDoc`). Karta „Wspólna baza ma inne wartości – Użyj wspólnych” (`fixUse`) zostaje.
- **Ekran „Zgłoszenia”** (tylko gdy `FOLDER.id === OWNER_FID`): przycisk w Ustawieniach z liczbą zgłoszeń; arkusz z listą (`orderBy('at')`, `limit(50)`):
  nazwa i kod produktu, obecne wartości / nazwa z `foods` i proponowane, różnice wyróżnione. „Zatwierdź” = transakcja: odczyt `foods` i zgłoszenia,
  `update foods` (wartości albo `n, brand, q, s`; `vf`, `at`), `delete` zgłoszenia; gdy w międzyczasie produkt zmieniono – i tak pokazuje aktualne wartości
  przed zatwierdzeniem. „Odrzuć” = `delete` zgłoszenia (po potwierdzeniu `confirmBox`). Bez sieci przyciski wyłączone.
- `fromShared`/`srcLabel`: `vf` → „Wspólna baza – sprawdzone”.
- Bez zmian: skaner, kolejność źródeł, `cleanProd`, dziennik, logowanie, PIN, `openFolder`.

## 5. Dokumentacja
- `DIETA.md`: sekcja „C5 – stan” przepisana na zgłoszenia i weryfikację; w „Ustalenia”: „poprawka trafia do wspólnej bazy dopiero po zatwierdzeniu
  przez właściciela; porcja jest osobista”; w 2b dopisek, że C5 zastępuje głosowanie.
- `CLAUDE.md`: zdanie o `users/{uid}`, `reports/` i stałej `OWNER_FID` (zmieniać razem w regułach i app.html).

## 6. Testy
**Emulator (`testy-regul/regul.test.js`)** – testy `fix2/v2/acc2` z wersji 1 usunąć, zostają `users`, `foods` (create z kontem, `addWords`, E1-03).
- Zgłoszenie: członek, poprawne id i dane – tak; cudze konto w id, zły rodzaj, porcja w zgłoszeniu, wartości poza zakresem, produkt nie istnieje,
  bez konta, bez logowania – nie; ponowne z tego konta nadpisuje – tak.
- Odczyt: autor swoje – tak; inne konto – nie; właściciel – tak; lista: właściciel z limitem 50 – tak, 51 i nie-właściciel – nie.
- Usunięcie: autor i właściciel – tak; inne konto – nie.
- Zmiana produktu: właściciel wartości / nazwę z `q`, `s`, `vf` – tak; ze zmianą porcji, `src`, `fw` – nie; członek nie-właściciel, bez konta – nie;
  właściciel po zmianie PIN-u (stara generacja) – nie. Pełna transakcja zatwierdzenia jak w aplikacji – tak.
- `addWords` i tworzenie produktu – jak w wersji 1. Stare `fix/v`: zapis – nie.
- Strażnik wdrożenia: test czyta `firestore.rules` i nie przechodzi, gdy `OWNER_FID` ma wartość testową **na `main`** (w PR tylko ostrzeżenie),
  żeby nie wdrożyć reguł bez prawdziwego właściciela.
**Logika (`testy/dieta`)**: pole zgłoszenia domyślnie odznaczone; zapis bez zaznaczenia nie wysyła nic; z zaznaczeniem – zgłoszenie `w` i/lub `n`
bez porcji; ekran „Zgłoszenia” widoczny tylko dla `OWNER_FID`; zatwierdzenie zmienia produkt i usuwa zgłoszenie (sztuczny Firebase);
`vf` → „sprawdzone”. Przypadki z wersji 1 dla `s`, filtra i `users` zostają.
**Test dymny**: formularz z polem zgłoszenia, karta „czeka na sprawdzenie”, ekran „Zgłoszenia” (375 i 390 px, jasny i ciemny).

## 7. Wdrożenie i wycofanie
1. Kamil podaje id swojego konta → wpisane w `OWNER_FID` (reguły i app.html) w tym samym commicie.
2. Zielone „Test strony” i test reguł w PR #23, sprawdzenie na Opusie (czat sprawdzający C1–C5), scalenie.
3. Zielona „Strona siłownia”, **dopiero potem** zatwierdzenie reguł w środowisku „produkcja”.
   W przerwie (nowa strona, stare reguły): skan i szukanie działają, nowy produkt idzie bez `s`, zgłoszenie odmawia z komunikatem,
   ekranu „Zgłoszenia” nie da się wczytać (komunikat „Nie udało się wczytać”).
4. Stara strona na nowych regułach: skan, szukanie i dziennik działają; nowe produkty i stare głosowanie nie zapisują się w bazie do odświeżenia strony.
**Wycofanie:** revert scalenia → nowa strona, potem zatwierdzenie starych reguł. `users` i `reports` zostają nieużywane. Stare reguły nie pozwolą
zmieniać produktów z polem `s` albo `vf` (odczyt i skan bez zmian).

## 8. Koszt w odczytach
Mniejszy niż w wersji 1: okno ilości produktu z kodem = produkt + własne zgłoszenie (do 2 `get`); ekran „Zgłoszenia” – do 50 + produkty pokazanych zgłoszeń.
Szukanie i `sharedBackfill` jak w wersji 1.

## 9. Ryzyka
- Konto nadal może założyć każdy, ale bez zgody właściciela nikt nie zmieni istniejącego produktu. Nowy produkt z błędnymi wartościami
  może dodać każdy z kontem (oznaczony „niepotwierdzone”); jego poprawka też przechodzi przez Kamila.
- Zgłoszenia czekają, aż Kamil je przejrzy – nie ma powiadomień (liczba przy przycisku w Ustawieniach).
- `OWNER_FID` w regułach: zmiana właściciela = zmiana reguł i wdrożenie.

## 10. Do akceptacji przez Kamila
1. Ten plan (wersja 2).
2. Id konta właściciela (odczyt w konsoli Firebase, patrz 1).
