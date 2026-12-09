# Dziennik siłowni

Aplikacja do planowania i zapisywania treningów na siłowni, z dziennikiem diety. Działa jako strona w przeglądarce
(na iPhonie dodana do ekranu początkowego): https://kiwwi0.github.io/dziennik-silowni/

Co potrafi:
- baza 112 ćwiczeń z opisem techniki, filmem pokazującym ruch (YouTube; bez internetu zapasowa animacja) i mapą pracujących mięśni (manekin, także obracany 3D);
- plany treningowe (lista ćwiczeń z seriami, ciężarami i przerwami, superserie, gotowe programy, ocena planu i podpowiedź kolejności), bez przypisywania do dni tygodnia;
- trening z timerem przerw, podpowiedzią ciężaru (progresja) i kalkulatorem talerzy;
- historia z wykresami postępów, rekordami, kalendarzem i mapą tygodnia (ile serii na którą partię), masa ciała;
- dieta: dziennik posiłków z kaloriami i makroskładnikami, własne produkty i gotowe posiłki, skaner kodów kreskowych (Open Food Facts i wspólna baza), woda, suplementy, kalkulator zapotrzebowania;
- konta (każda osoba ma swój folder chroniony 4-cyfrowym PIN-em), dane w bazie Firebase (Firestore), więc są dostępne z każdego urządzenia; strona działa też bez internetu (po pierwszym otwarciu);
- udostępnianie planu linkiem, kopia zapasowa danych (Ustawienia → kopia).

Konfiguracja bazy: `firebase-config.json`, reguły: `firestore.rules`. Na iPhonie otwórz stronę w Safari i wybierz Udostępnij → Do ekranu początkowego.

## Jak powstaje strona

Strona w katalogu `web/` jest zbudowana z źródeł w `zrodla/` (skrypt `zrodla/build_web.py`, wymaga Pythona i biblioteki Pillow; opis w `zrodla/README.md`).
Nie edytuje się jej ręcznie. Każde wypchnięcie zmian na gałąź `main` uruchamia testy (`.github/workflows/test.yml`), a po zielonym wyniku
publikację na GitHub Pages (`.github/workflows/pages.yml`). Zasady pracy nad kodem opisuje `CLAUDE.md`.

## Aplikacja na iPhone'a (wstrzymana)

W katalogu `DziennikSilowni/` (projekt SwiftUI, `project.yml`) jest starsza, natywna wersja na iPhone'a. Nie jest rozwijana i jest starsza niż strona
(nie ma m.in. manekina, oceny planu, diety i kont z PIN-em). Powiadomienie o końcu przerwy przy zablokowanym ekranie działa tylko w tej aplikacji, nie na stronie.

Zmiany w `DziennikSilowni/`, `Resources/` albo `project.yml` na `main` uruchamiają GitHub Actions (`.github/workflows/build.yml`): projekt Xcode jest generowany
z `project.yml` (XcodeGen), budowany bez podpisu i publikowany jako wydanie (Releases) z plikiem `DziennikSilowni.ipa`.

Instalacja bez konta Apple Developer:
1. Pobierz `DziennikSilowni.ipa` z najnowszego wydania (zakładka Releases).
2. Na komputerze z Windows uruchom Sideloadly, podłącz iPhone'a kablem, przeciągnij plik `.ipa` do okna, wpisz swoje Apple ID i kliknij Start.
3. Na iPhonie: Ustawienia → Prywatność i ochrona → Tryb dewelopera → włącz (telefon się zrestartuje), a potem Ustawienia → Ogólne → VPN i urządzenia → zaufaj swojemu Apple ID.
4. Z darmowym Apple ID aplikację trzeba wgrać ponownie co 7 dni. Dane zostają, o ile nie usuniesz aplikacji przed ponowną instalacją.

Przeniesienie danych ze strony do aplikacji: na stronie Ustawienia → Kopiuj dane; w aplikacji Trening → ikona ustawień → Przywróć dane ze schowka.

Filmy ćwiczeń: polskie kanały z YouTube (m.in. Atlas ćwiczeń – Michał Wrzosek), osadzone odtwarzacze. Lista ćwiczeń powstała na bazie [Free Exercise DB](https://github.com/yuhonas/free-exercise-db) (domena publiczna); opisy są po polsku.
Dane produktów: własna lista (`zrodla/content/produkty.csv`) i [Open Food Facts](https://world.openfoodfacts.org) (licencja ODbL).
