#!/usr/bin/env python3
"""E3: testy kompletności danych – to, co ma być w komplecie przy każdym nowym ćwiczeniu, programie i produkcie:
każde ćwiczenie z bazy ma wpis w tabeli mięśni (≥ 1 mięsień główny), poziom w ORDER_TIERS i film; każdy gotowy program przechodzi własną ocenę aplikacji
(osobny przypadek na program, nazwa z jego numerem); produkty.csv sprawdza istniejący skrypt zrodla/check_produkty.py (woła go testy/logika/uruchom.py).
Uruchomienie: python3 testy/logika/uruchom.py albo samo to: python3 testy/logika/kompletnosc.py (po `python3 -I zrodla/build.py`)."""
from silnik import Zestaw, main

Z = Zestaw('kompletnosc')
przypadek = Z.przypadek

Z.pomocniki = r"""
window.program = (id) => { const t = TEMPLATES.find(t => t.id === id); S.plans = templatePlans(t); S.settings.perWeek = t.days.length; return S.plans; };
"""

przypadek('E3 dane · ćwiczenia: id bez powtórzeń, nazwa, partia z GROUPS, sprzęt z EQUIPS, rodzaj reps/time, opis kroków')(r"""() => {
  const zle = [];
  eq(EX.length, new Set(EX.map(e => e.id)).size, 'powtórzone id ćwiczeń');
  for (const e of EX){
    if (!/^[A-Za-z0-9_-]+$/.test(e.id)) zle.push(e.id + ': id');
    if (!e.name) zle.push(e.id + ': brak nazwy');
    if (!GROUPS.includes(e.group)) zle.push(e.id + ': partia „' + e.group + '”');
    if (!EQUIPS.includes(e.equipment)) zle.push(e.id + ': sprzęt „' + e.equipment + '”');
    if (!['reps', 'time'].includes(e.mode)) zle.push(e.id + ': rodzaj „' + e.mode + '”');
    if (!Array.isArray(e.steps) || !e.steps.length) zle.push(e.id + ': brak opisu kroków');
  }
  eq(zle, [], 'ćwiczenia z błędami');
}""")

przypadek('E3 dane · ćwiczenia: każde ma wpis w tabeli mięśni z ≥ 1 mięśniem głównym, znane nazwy mięśni, a w tabeli nie ma wpisów bez ćwiczenia')(r"""() => {
  const zle = [];
  for (const e of EX){
    const m = MUSCLE_EX[e.id];
    if (!m || !m.p || !m.p.length){ zle.push(e.id + ': brak mięśnia głównego w MUSCLE_EX'); continue; }
    for (const k of [...m.p, ...(m.s || []), ...(m.st || [])]) if (!MUSCLE_NAMES[k] && !MUSCLE_GROUPS[k]) zle.push(`${e.id}: nieznany mięsień „${k}”`);
  }
  for (const id of Object.keys(MUSCLE_EX)) if (!EXMAP.has(id)) zle.push(id + ': wpis w MUSCLE_EX bez ćwiczenia w bazie');
  eq(zle, [], 'tabela mięśni');
}""")

przypadek('E3 dane · ćwiczenia: każde ma poziom w ORDER_TIERS (kolejność w planie), a poziomy nie wskazują nieistniejących ćwiczeń ani nie powtarzają się')(r"""() => {
  const zle = [], widziane = new Set();
  for (const [o, label, ids] of ORDER_TIERS) for (const id of ids.split(' ')){
    if (!EXMAP.has(id)) zle.push(`${id}: poziom ${o} wskazuje ćwiczenie spoza bazy`);
    if (widziane.has(id)) zle.push(id + ': ćwiczenie w dwóch poziomach');
    widziane.add(id);
  }
  for (const e of EX) if (!ORD.has(e.id)) zle.push(e.id + ': brak w ORDER_TIERS');
  eq(zle, [], 'poziomy kolejności');
}""")

przypadek('E3 dane · ćwiczenia: każde ma film (YTV z 11-znakowym identyfikatorem i znanym źródłem), a filmy nie wskazują nieistniejących ćwiczeń')(r"""() => {
  const zle = [];
  for (const e of EX){
    const f = YTV[e.id];
    if (!f){ zle.push(e.id + ': brak filmu'); continue; }
    if (!/^[A-Za-z0-9_-]{11}$/.test(f.v)) zle.push(`${e.id}: identyfikator filmu „${f.v}”`);
    if (!(f.src in YT_SRC)) zle.push(`${e.id}: źródło „${f.src}”`);
  }
  for (const id of Object.keys(YTV)) if (!EXMAP.has(id)) zle.push(id + ': film bez ćwiczenia w bazie');
  eq(zle, [], 'filmy');
}""")


def programy(page):
    """Jeden przypadek na gotowy program (TEMPLATES): nazwa z jego numerem, żeby czerwony wynik mówił, który program się zepsuł."""
    lista = page.evaluate('() => TEMPLATES.map(t => [t.id, t.name])')
    return [(f'E3 program {id_} · {nazwa}: ćwiczenia są w bazie, każdy dzień ma odznakę oceny, zero braków i zmian kolejności, pokrycie tygodnia pełne',
             r"""() => {
  const t = TEMPLATES.find(t => t.id === '""" + id_ + r"""'), zle = [];
  for (const [dzien, items] of t.days) for (const it of items) if (!EXMAP.has(it[0])) zle.push(`${dzien}: ćwiczenie spoza bazy ${it[0]}`);
  program(t.id);
  eq(S.plans.length, t.days.length, 'liczba planów = liczba dni programu');
  for (const p of S.plans){
    const r = planReview(p);
    if (!r.ok) zle.push(p.name + ': ocena planu – ' + r.issues.map(i => i.sh).join(', '));
    if (suggestOrder(p).changed) zle.push(p.name + ': ocena zaleca zmianę kolejności');
    if (!p.items.length) zle.push(p.name + ': pusty dzień');
  }
  for (const q of programGaps()) zle.push(`brak partii ${q.name}: ${q.sets} z ${q.target} serii w tygodniu`);
  eq(zle, [], 'program „' + t.name + '”');
}""") for id_, nazwa in lista]


Z.dynamiczne.append(programy)

if __name__ == '__main__':
    main(Z)
