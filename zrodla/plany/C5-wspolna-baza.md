# C5 – wspólna baza produktów i głosowanie nad poprawkami (plan)

Zlecenie C5 z raportu audytu (E1-03, E4-03, lista z E4-04, E4-15, E4-16). Plan napisany na Sonnecie (decyzja właściciela z 3.12.2026:
najpierw dokończyć etap C, Opus sprawdza potem). Budowa na gałęzi `c5-wspolna-baza` (na wierzchu C1–C4).

Decyzja właściciela P4: poprawka awansuje po **2 potwierdzeniach** od urządzeń będących członkami kont; poprawka autora działa od razu tylko u niego;
**porcja jest osobista**, we wspólnej bazie nie jest głosowana.

## 1. Zmienione dokumenty

| Ścieżka | Co | Nowe? |
|---|---|---|
| `users/{uid}` | `{fid}` – konto, przez które to urządzenie pisze do wspólnej bazy; czyta tylko właściciel | nowe |
| `foods/{ean}` | dodatkowe pole `s` (lista słów i początków słów z nazwy i marki); `fw`/`fn` przyjmują też klucze 64-znakowe | zmiana |
| `foods/{ean}/fix2/{key}` | grupa zgłoszeń; `key` wynika z treści; w: `{u,k,b,w,t,f,c,at}`, n: `{n,brand,c,at}` | nowe |
| `foods/{ean}/v2/{rodzaj_uid}` | głos urządzenia `{g}` | nowe |
| `foods/{ean}/acc2/{rodzaj_fid}` | głos konta `{g}` | nowe |
| `foods/{ean}/fix`, `foods/{ean}/v` | stare grupy i głosy: tylko odczyt, bez zapisu | zamrożone |

Jeden głos wymaga jednocześnie nowego wpisu urządzenia **i** nowego wpisu konta, więc dwa potwierdzenia = dwa różne urządzenia i dwa różne konta.

## 2. Reguły (`firestore.rules`)

Bloki `folders` i `shares` oraz funkcja `isMember` bez zmian.

```
// Konto, przez które urządzenie pisze do wspólnej bazy. Członkostwo sprawdza isMember (PIN, generacja).
function userPath() { return /databases/$(database)/documents/users/$(request.auth.uid); }
function myFid() { return get(userPath()).data.fid; }
function member() { return signedIn() && isMember(myFid()); }          // 3 odczyty: users, members, folders

match /users/{uid} {
  allow get: if signedIn() && request.auth.uid == uid;
  allow list: if false;
  allow create, update: if signedIn() && request.auth.uid == uid
    && request.resource.data.keys().hasOnly(['fid']) && request.resource.data.keys().hasAll(['fid'])
    && request.resource.data.fid is string && request.resource.data.fid.matches('^[^/]{1,100}$')
    && isMember(request.resource.data.fid);
  allow delete: if signedIn() && request.auth.uid == uid;
}
```

`validFood` – zakresy wartości bez zmian; jedyne różnice: `'s'` w `hasOnly`, szerszy wzór kluczy i warunki na `s`:

```
&& (!('fw' in d) || (d.fw is string && d.fw.matches('^w_([0-9a-f]{12}|[0-9a-f]{64})$')))
&& (!('fn' in d) || (d.fn is string && d.fn.matches('^n_([0-9a-f]{12}|[0-9a-f]{64})$')))
&& (!('s' in d) || (d.s is list && d.s.size() <= 100 && d.s.join('').size() <= 1500))
```

Klucz grupy związany z treścią (E4-03):

```
function sha(x) { return hashing.sha256(x).toHexString().lower(); }
function wKey(d) {
  return 'w_' + sha(d.u + '|' + string(math.round(d.k)) + '|' + string(math.round(d.b * 10)) + '|' + string(math.round(d.w * 10))
    + '|' + string(math.round(d.t * 10)) + '|' + string(math.round(d.f * 10)));
}
function nKey(d) { return 'n_' + sha(sha(d.n) + sha(d.brand)); }   // dwa skróty, więc nie da się przesunąć granicy nazwa/marka
function dec1(x) { return math.abs(x * 10 - math.round(x * 10)) < 0.001; }
function validFix2(key, d) {
  return d.c == 1 && d.at is int
    && (key.matches('^w_.*')
      ? (d.keys().hasOnly(['u','k','b','w','t','f','c','at']) && d.keys().hasAll(['u','k','b','w','t','f','c','at'])
        && d.u in ['g','ml'] && numOk(d.k, 900) && numOk(d.b, 100) && numOk(d.w, 100) && numOk(d.t, 100) && numOk(d.f, 100)
        && d.b + d.w + d.t + d.f <= 105
        && d.k == math.round(d.k) && dec1(d.b) && dec1(d.w) && dec1(d.t) && dec1(d.f)
        && key == wKey(d))
      : (d.keys().hasOnly(['n','brand','c','at']) && d.keys().hasAll(['n','brand','c','at'])
        && d.n is string && d.n.size() > 0 && d.n.size() <= 80 && d.brand is string && d.brand.size() <= 60
        && key == nKey(d)));
}
function isKey2(key) { return key.matches('^[wn]_[0-9a-f]{64}$'); }
// Głos: nowy wpis urządzenia i nowy wpis konta, oba wskazują tę grupę, w tym samym zapisie.
function voteNew2(ean, key) {
  let dv = /databases/$(database)/documents/foods/$(ean)/v2/$(key.split('_')[0] + '_' + request.auth.uid);
  let av = /databases/$(database)/documents/foods/$(ean)/acc2/$(key.split('_')[0] + '_' + myFid());
  return member() && !exists(dv) && getAfter(dv).data.g == key && !exists(av) && getAfter(av).data.g == key;
}
// Awans: grupa ma ≥ 2 głosy i więcej niż wersja obecna. FIX_MIN = 2 – zmieniać razem ze stałą FIX_MIN w app.html.
// Liczniki ze starych (anonimowych) awansów – klucz 12-znakowy – nie blokują nowych: liczą się jak 1.
function curC(keyF, countF) { return resource.data.get(keyF, '').size() == 66 ? resource.data[countF] : 1; }
function promoW(ean) {
  let nw = request.resource.data;
  let g = getAfter(/databases/$(database)/documents/foods/$(ean)/fix2/$(nw.fw)).data;
  return nw.diff(resource.data).affectedKeys().hasOnly(['k','b','w','t','f','u','fw','cw','at'])
    && isKey2(nw.fw) && g.c >= 2 && g.c > curC('fw', 'cw') && nw.cw == g.c
    && nw.k == g.k && nw.b == g.b && nw.w == g.w && nw.t == g.t && nw.f == g.f && nw.u == g.u;
}
function promoN(ean) {
  let nw = request.resource.data;
  let g = getAfter(/databases/$(database)/documents/foods/$(ean)/fix2/$(nw.fn)).data;
  return nw.diff(resource.data).affectedKeys().hasOnly(['n','brand','q','s','fn','cn','at'])
    && isKey2(nw.fn) && g.c >= 2 && g.c > curC('fn', 'cn') && nw.cn == g.c
    && nw.n == g.n && nw.brand == g.brand;
}
// Jednorazowe uzupełnienie słów wyszukiwania w starym dokumencie.
function addWords() {
  return !('s' in resource.data) && request.resource.data.diff(resource.data).affectedKeys().hasOnly(['s']);
}

match /foods/{ean} {
  allow get: if ean.matches('^[0-9]{8,14}$');
  allow list: if request.query.limit <= 30;
  allow create: if ean.matches('^[0-9]{8,14}$') && validFood(request.resource.data)
    && !request.resource.data.keys().hasAny(['fw','fn','cw','cn']) && 's' in request.resource.data && member();
  allow update: if validFood(request.resource.data) && member() && (promoW(ean) || promoN(ean) || addWords());
  allow delete: if false;

  match /fix2/{key} {
    allow get: if true;
    allow list: if request.query.limit <= 10;
    allow delete: if false;
    allow create: if ean.matches('^[0-9]{8,14}$') && isKey2(key) && validFix2(key, request.resource.data)
      && exists(/databases/$(database)/documents/foods/$(ean)) && voteNew2(ean, key);
    allow update: if isKey2(key) && request.resource.data.diff(resource.data).affectedKeys().hasOnly(['c','at'])
      && request.resource.data.c == resource.data.c + 1 && request.resource.data.at is int && voteNew2(ean, key);
  }
  match /v2/{vid} {
    allow get: if signedIn() && (vid == 'w_' + request.auth.uid || vid == 'n_' + request.auth.uid);
    allow list, update, delete: if false;
    allow create: if (vid == 'w_' + request.auth.uid || vid == 'n_' + request.auth.uid) && validVote(vid) && member();
  }
  match /acc2/{vid} {
    allow get: if signedIn() && (vid == 'w_' + myFid() || vid == 'n_' + myFid()) && member();
    allow list, update, delete: if false;
    allow create: if (vid == 'w_' + myFid() || vid == 'n_' + myFid()) && validVote(vid) && member();
  }
  match /fix/{key} { allow get: if true; allow list: if request.query.limit <= 10; allow write: if false; }
  match /v/{vid}   { allow get: if signedIn() && (vid == 'w_' + request.auth.uid || vid == 'n_' + request.auth.uid); allow list, write: if false; }
}
```
`validVote(vid)`: dane `hasOnly/hasAll(['g'])`, `g is string`, `isKey2(g)`, `g.split('_')[0] == vid.split('_')[0]`.
Stare funkcje `voteNew`, `validFix`, `promoW`, `promoN` znikają (`numOk` zostaje).

### Ograniczenia reguł
- **Odczyty w regułach:** limit 10 na pojedynczy zapis i 20 na transakcję. Najcięższy jest zapis grupy: users, members, folders, v2 (przed i po),
  acc2 (przed i po), foods = ok. 8; cała transakcja z awansem ok. 10. Gdyby emulator pokazał przekroczenie, `getAfter` w `voteNew2` zostaje tylko dla jednego z wpisów.
- **Listy:** reguły nie przejdą po elementach `s` (tylko rozmiar i długość połączonego napisu) i nie sprawdzą, czy `s` pasuje do nazwy – pilnuje tego aplikacja.
- **Zapytania:** `array-contains` i `orderBy('c')` korzystają z automatycznych indeksów jednopolowych; reguła `list` ogranicza tylko `limit`.
- **`hashing`, `math.round`, `string()`:** nie ma emulatora w sesji, sprawdzi je dopiero Actions. Jeśli klucza nie da się wyliczyć w regułach
  zgodnie z aplikacją, budowa się zatrzymuje i opisuje problem (bez cichego rezygnowania z wiązania).

## 3. Przejście dla istniejących danych
- **Produkty `foods/`:** zostają. Skan i odczyt działają jak dziś. Brakujące `s` uzupełnia aplikacja (patrz 4, `sharedBackfill`).
- **Stare grupy `fix/` i głosy `v/` (anonimowe, klucze z porcją):** zamrożone; nie są pokazywane w nowej aplikacji i nie liczą się do awansu.
  Nic nie kasujemy. Niedokończone zgłoszenia trzeba zgłosić ponownie.
- **Dane już awansowane (3 anonimowe głosy):** wartości zostają; licznik nie blokuje nowej poprawki (`curC`).

## 4. Zmiany w `app.html` (po nazwach funkcji)
- `FIX_MIN = 2`.
- Nowe `sharedUser()`: gdy jest `FOLDER` i `FB.uid`, a `LS 'dz.userFid'` różni się od `FOLDER.id`, `setDoc(users/{uid}, {fid})` (bez czekania – offline
  zapisy idą w kolejności); po udanym zapisie zapamiętuje. Wołane tylko przed zapisem do wspólnej bazy. **Logowania, PIN-u i `openFolder` nie ruszamy.**
- `searchWords(n, brand)`: `norm`, podział na znakach innych niż litery i cyfry, słowa ≥ 2 znaki, wszystkie początki 2–15 znaków, bez powtórzeń, najwyżej 100.
  `matchWords(prod, key)`: każde słowo zapytania jest początkiem jakiegoś słowa z **faktycznej** nazwy lub marki (ochrona przed fałszywym `s`).
- `sharedPut`: tylko z `FOLDER`; `sharedUser()`; dokument z `s`. Gdy baza odrzuci (jeszcze stare reguły), jedna próba bez `s`.
- `sharedSearch`: dwa zapytania – dotychczasowe po początku `q` i `where('s','array-contains', najdłuższe słowo do 15 znaków)`, oba `limit(30)`;
  wynik scalony bez powtórzeń, z drugiego tylko pasujące przez `matchWords`; kody sklepowe nadal odsiane. Błąd jednego zapytania nie kasuje drugiego.
  `filterProd`/`fillDietList`: lista wyników wspólnej bazy musi przepuszczać dopasowanie po słowie (sprawdzić miejsce filtrowania).
- Nowe `sharedBackfill()`: raz na urządzenie (`LS 'dz.sBack'`), przy pierwszym szukaniu osoby z kontem: strony po 30 (`orderBy('at')`), do 20 stron;
  dokumentom bez `s` dopisuje `s` (`updateDoc`). Odmowa → przerwij i nie zapisuj znacznika (stare reguły).
- `fixCanon('w')`: tylko `u, k (całe), b, w, t, f (0,1)` – bez `pg`, `po`. `fixCanon('n')` bez zmian (do porównań).
- `fixData`: w → `{u,k,b,w,t,f}` zaokrąglone jak wyżej; n → `{n,brand}`.
- `fixKey`: pełny SHA-256 w postaci z reguł (`wKey`, `nKey`); nie z `fixCanon`.
- `fixDiff`, `FIX_LBL`, `fixBrief`: bez porcji.
- `fixLoad`: `fix2` z `orderBy('c','desc')`, `limit(10)`; własne `v2` (2× `get`); `acc2` nie czytamy tu (oszczędność). Grupy, których klucz
  nie zgadza się z `fixKey` z ich danych, są pomijane (E4-03).
- `fixVote`: `sharedUser()`; gdy jest grupa o tej samej postaci `fixCanon` (np. nazwa różniąca się wielkością liter) – głos na nią; przed głosem
  sprawdza klucz z danych grupy i przy niezgodności odmawia; transakcja: `foods`, `fix2`, `v2`, `acc2`; któryś głos istnieje → `dup`.
  Awans bez `pg`/`po`; awans nazwy przelicza `q` i `s`.
- `fixUse`: przejmuje tylko wartości i nazwę; porcja w mojej kopii zostaje.
- `fixCardHTML`, `fixMine`, `fixConfirm`, `fixAuto`, `fixToast`: nowe teksty i liczniki.
- Bez zmian: `scanResolve`, skaner, kolejność źródeł, `cleanProd`, walidacja pól w formularzu, `fromShared` (porcja twórcy dokumentu nadal jest podpowiedzią),
  dziennik (wpis trzyma kopię wartości).

### Teksty
- Karta: „Zgłoszona poprawka · 1 z 2 potwierdzeń”.
- Pod polem w formularzu: „Zmieni wspólną bazę, gdy tę samą poprawkę potwierdzi drugie konto. Porcja zostaje tylko u Ciebie.”
- Toasty: „Zgłoszono anonimowo (1 z 2)”, „Wspólna baza poprawiona”, „Poprawka tego produktu była już zgłoszona z tego konta albo urządzenia”,
  „Nie udało się zgłosić poprawki. Spróbuj później.”, „To zgłoszenie jest uszkodzone – pominięto.”

## 5. DIETA.md – zdania do poprawienia
- „Ustalenia”: „dopiero po potwierdzeniu przez kilka osób” → „po potwierdzeniu z 2 różnych kont i urządzeń”; dopisać „porcja jest osobista”.
- CZĘŚĆ 2: „tylko `create` … `signedIn()`” → tworzy członek konta; wyszukiwanie po prefiksie **i po słowie**.
- 2b „Zasady”: lista wartości `w` bez `pg, po`; „Jedno urządzenie = jeden głos” → urządzenie i konto; „FIX_MIN = 3” → 2.
- 2b „Zmiany w danych”, „Reguły”, „Wygląd” („1 z 3”, „3 osoby”): dopisać na początku 2b, że C5 je zastępuje, i dodać sekcję „C5 – stan”.
- `CLAUDE.md`: jedno zdanie o `users/{uid}` i `FIX_MIN` razem z regułami.

## 6. Testy
**Emulator (`testy-regul/regul.test.js`)** – najpierw testy, potem reguły. Test „E1-03 [znany błąd]” odwrócony; dotychczasowe testy `foods` przerobione.
- `users`: własny wpis przez członka – tak; cudzy uid, cudze konto, dodatkowe pole, stara generacja po zmianie PIN-u – nie; odczyt tylko własny.
- Urządzenie bez wpisu `users` (i z wpisem na konto, którego nie jest członkiem): nie tworzy produktu, grupy ani głosu, nie robi awansu.
- Członek tworzy produkt z `s` – tak; bez `s`, z `fw`, za długie `s` – nie.
- Głos: komplet `fix2`+`v2`+`acc2` – tak; bez któregoś – nie; drugi raz z tego urządzenia, z tego konta na innym urządzeniu, z tego urządzenia przez inne konto – nie.
- Klucz niezgodny z treścią (w i n), grupa z porcją, wartości niezaokrąglone, stary klucz 12-znakowy – nie.
- Awans przy 2 głosach dwóch członków (pełna transakcja jak w aplikacji) – tak; przy 1, z innymi wartościami, ze zmianą porcji – nie;
  stary awans (`cw:3`, klucz 12) da się poprawić dwoma głosami; nowego `cw:2` dwoma – nie.
- Stare `fix`/`v`: zapis – nie, odczyt – tak. Usuwanie wszędzie – nie.
- `addWords`: członek dopisuje brakujące `s` – tak; zmiana istniejącego, razem z innym polem, nie-członek – nie.
- Wyszukiwanie `array-contains` z limitem 30 – tak (także bez logowania), 31 – nie.

**Logika (`testy/dieta`)**: `fixKey` dla wektorów wzorcowych (te same stałe w teście emulatora – to pilnuje zgodności aplikacji z regułami),
`searchWords`/`matchWords` („piątnica”, „naturalny” znajdują „Skyr naturalny” Piątnica), różnica samej porcji nie tworzy zgłoszenia,
grupa z niezgodnym kluczem pominięta, próba bez `s` po odmowie.
**Test dymny**: karta poprawki i wyniki wyszukiwania, 375 i 390 px, jasny i ciemny (sztuczny Firebase: dodać `where`/`orderBy` w razie potrzeby).

## 7. Kolejność wdrożenia i wycofanie
1. Najpierw C1–C4 (warunek: C3 na stronie). PR C5 z bazą `c4-czytnik-lokalnie`; w Actions zielone „Test strony” i test reguł.
2. Sprawdzenie na Opusie. Potem „wdrażaj”: scalenie do `main`.
3. Czekamy na zielone „Strona siłownia” (nowa strona), **dopiero potem** zatwierdzenie reguł w środowisku „produkcja”.
   W przerwie (nowa strona, stare reguły): skan i odczyt działają, nowy produkt trafia do bazy bez `s`, głosowanie chwilowo odmawia z komunikatem.
4. Stara wersja strony po nowych regułach: skan, szukanie i dodawanie do dziennika działają; nowe produkty nie trafiają do wspólnej bazy,
   a zgłoszenie pokazuje „Nie udało się…”. Pomaga odświeżenie strony.

**Wycofanie:** revert commita scalającego → nowa budowa strony, potem zatwierdzenie starych reguł. Dane z `users`, `fix2`, `v2`, `acc2` zostają
nieużywane. Skutek uboczny: stare reguły nie pozwolą awansować produktów, które mają pole `s` (samo czytanie i skan bez zmian).

## 8. Koszt w odczytach (darmowy plan: 50 000 dziennie)
Zwykły dzień jednej osoby: ok. 15 produktów z kodem otwartych w oknie ilości × ok. 6–15 (produkt, do 10 grup, 2 własne głosy) ≈ 200;
ok. 10 wyszukiwań × 2 zapytania × do 30 ≈ 100–600; kilka zapisów do wspólnej bazy × 3 odczyty z reguł ≈ 20. Razem ok. 300–800, przy 5 osobach
poniżej 4 000. Jednorazowo `sharedBackfill`: tyle odczytów, ile produktów w bazie (do 600), raz na urządzenie.

## 9. Ryzyka
- **Konto może założyć każdy.** Wymóg konta podnosi próg i zostawia ślad (konto widać na liście), ale nie zatrzyma kogoś zdeterminowanego,
  kto założy dwa konta na dwóch urządzeniach. Pełne zamknięcie wymagałoby ręcznego zatwierdzania kont w konsoli albo wymuszenia App Check.
- Przy kilku osobach 2 potwierdzenia mogą długo się nie zebrać.
- Funkcji skrótu i matematyki w regułach nie da się sprawdzić lokalnie – możliwe poprawki po biegach w Actions.
- Reguły i aplikacja muszą liczyć klucz identycznie; pilnują tego wspólne wektory w dwóch testach.
- Słowa wyszukiwania w bazie może wpisać dowolnie członek konta; aplikacja filtruje wyniki po faktycznej nazwie, najgorszy skutek to produkt niewidoczny w szukaniu po słowie.

## 10. Przyjęte domyślnie (do akceptacji razem z planem)
1. Głos liczy się raz na urządzenie **i** raz na konto (ostrzej niż samo „2 urządzenia” z P4).
2. Poprawki **nazwy i marki** nadal są głosowane (też próg 2); „tylko wartości odżywcze” rozumiane jako: bez porcji.
3. Zostaje dzisiejsze zakładanie kont (bez ręcznego zatwierdzania).
4. Pole „Zgłoś poprawkę” w formularzu zostaje domyślnie zaznaczone; zmiana samej porcji niczego nie zgłasza.
