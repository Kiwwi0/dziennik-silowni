/* ====================== render główny ====================== */
// D8 (E6-07): render() przerysowuje cały widok, więc pole, w którym ktoś pisze, znikało razem z fokusem (zmiana z bazy, lista kont innej osoby).
// Zapamiętujemy pole (tag + atrybuty id, name, type i data-bind/f/i/j/k/id/day/meal, numer wśród takich samych) i kursor, po przerysowaniu oddajemy fokus nowemu polu.
function focusSave(){
  const a = document.activeElement; if (!a || !/^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) return null;
  const root = a.closest('#view, #appbar'); if (!root) return null;
  const sel = a.tagName.toLowerCase() + [...a.attributes].filter(x => /^(id|name|type|data-(bind|f|i|j|k|id|day|meal))$/.test(x.name)).map(x => `[${x.name}="${CSS.escape(x.value)}"]`).join('');
  let pos = null; try { pos = {s:a.selectionStart, e:a.selectionEnd, d:a.selectionDirection}; } catch {}
  return {root:root.id, sel, i:[...root.querySelectorAll(sel)].indexOf(a), pos};
}
function focusRestore(k){
  if (!k || topSheet() || (ACTIVE && ui.showWorkout) || document.activeElement?.isConnected && /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) return;
  const el = k.i >= 0 && document.getElementById(k.root)?.querySelectorAll(k.sel)[k.i]; if (!el) return;
  el.focus({preventScroll:true});
  if (k.pos && k.pos.s != null) try { el.setSelectionRange(k.pos.s, k.pos.e, k.pos.d || 'none'); } catch {}
}
function render(){ const k = focusSave(); try { renderAll(); } finally { focusRestore(k); } }
function renderAll(){
  CHARTS.clear();
  const t = TABS.find(t => t.id === ui.tab);
  const picking = FIRE && !FOLDER;
  const title = picking ? 'Kto ćwiczy?' : ui.tab === 'plany' && ui.planId && planById(ui.planId) ? 'Edycja planu' : t.title;
  $('#appbar').innerHTML = `<div class="ttl"><span class="brand">Dziennik siłowni</span><h1>${esc(title)}</h1></div>
    ${FIRE && FOLDER ? `<button class="who" data-act="folderSwitch" aria-label="Zmień osobę, teraz: ${esc(FOLDER.name)}">${svg('user','i s')}<span>${esc(FOLDER.name)}</span></button>` : ''}
    ${picking ? '' : `<button class="iconbtn" data-act="openSettings" aria-label="Ustawienia">${svg('gear')}</button>`}`;
  $('#tabbar').innerHTML = TABS.map(x => `<a class="tab" href="#${x.id}" ${x.id === ui.tab ? 'aria-current="page"' : ''}>${svg(x.icon)}<span>${x.label}</span></a>`).join('');
  document.querySelector('.tabbar').hidden = picking;
  const v = $('#view');
  if (picking){ v.innerHTML = vFolders(); syncWorkout(); return; }
  const live = ACTIVE && isStale() ? `<div class="wrap" style="margin-bottom:12px"><div class="live"><div class="t"><span class="small" style="opacity:.75">Niezakończony trening z ${esc(fmtDate(new Date(ACTIVE.startedAt).toISOString(), {weekday:'short', day:'numeric', month:'short'}))}</span><b>${esc(ACTIVE.dayName)}</b></div>
      <div class="row" style="flex-wrap:nowrap;gap:6px"><button class="btn sm" data-act="openWorkout">Otwórz</button><button class="btn sm" data-act="finishOpen">Zakończ</button></div></div></div>`
    : ACTIVE ? `<div class="wrap" style="margin-bottom:12px"><div class="live"><div class="t"><span class="small" style="opacity:.75">Trening w toku · <span data-elapsed>${fmtClock(woElapsed())}</span></span><b>${esc(ACTIVE.dayName)}</b></div>
      <button class="btn sm" data-act="openWorkout">Wróć do treningu</button></div></div>` : '';
  v.innerHTML = live + (ui.tab === 'trening' ? vHome() : ui.tab === 'plany' ? vPlans() : ui.tab === 'cwiczenia' ? vExercises() : ui.tab === 'dieta' ? vDiet() : vHistory());
  if (ui.tab === 'cwiczenia') fillExList();
  drawCharts();
  syncWorkout();
  if (!topSheet()) bm3dMount();
}

/* ---------- TRENING (start) ---------- */
// rekord z listy serii: na czas → najdłuższa; z ciężarem → najcięższa (przy remisie więcej powt.); bez ciężaru → najwięcej powt.
function setBest(sets, mode){
  let b = null;
  for (const t of sets || []){
    const v = mode === 'time' ? {sec:t.sec || 0} : {kg:t.kg || 0, reps:t.reps || 0};
    if (!b || recBetter(v, b, mode)) b = v;
  }
  return b && (mode === 'time' ? b.sec > 0 : (b.kg > 0 || b.reps > 0)) ? b : null;
}
function recBetter(a, b, mode){ return mode === 'time' ? a.sec > b.sec : a.kg > b.kg + 1e-9 || (Math.abs(a.kg - b.kg) < 1e-9 && a.reps > b.reps); }
// bw = sprzęt „Masa ciała”: kilogramy to dodatkowe obciążenie („+10 kg × 5”)
function recText(r, mode, bw){ return mode === 'time' ? fmtN(r.sec) + ' s' : r.kg ? (bw ? '+' : '') + fmtN(r.kg) + ' kg × ' + r.reps : r.reps + ' powt.'; }
const isBW = exId => getEx(exId).equipment === 'Masa ciała';
const setShort = (t, mode, bw) => mode === 'time' ? fmtN(t.sec) + ' s' : (t.kg ? (bw ? '+' : '') + fmtN(t.kg) + '×' : '') + (t.reps ?? 0);
// D1 (E3-24): ćwiczenie wpisane w treningu kilka razy to jedno ćwiczenie – serie wszystkich wystąpień (osobno na powtórzenia i na czas).
// F2: `sets` i `parts[].sets` zawierają tylko serie robocze (bez rozgrzewek); n (liczba serii w treningu) też jest liczbą serii roboczych.
// parts = kolejne wystąpienia; n (liczba serii w planie treningu) tylko, gdy ma je każde wystąpienie.
function sessEx(s){
  const out = [];
  for (const x of s.ex || []){
    if (!x.sets || !x.sets.length) continue;
    const w = workSets(x.sets); if (!w.length) continue;   // F2: same rozgrzewki nie są wynikiem ćwiczenia
    const mode = x.mode === 'time' ? 'time' : 'reps'; let e = out.find(q => q.exId === x.exId && q.mode === mode);
    if (!e) out.push(e = {exId:x.exId, name:x.name, mode, sets:[], all:[], parts:[]});
    // sets = tylko serie robocze (stąd liczą się rekordy, Postępy, podpowiedzi); all = także rozgrzewki (do pokazania w podsumowaniu)
    e.sets.push(...w); e.all.push(...x.sets); e.parts.push(w.length === x.sets.length ? x : {...x, sets:w});
  }
  for (const e of out){
    e.note = [...new Set(e.parts.map(q => q.note).filter(Boolean))].join(' · ');
    if (e.parts.every(q => Number.isInteger(q.n))) e.n = e.parts.reduce((a, q) => a + q.n, 0);
  }
  return out;
}
// Statystyki serii jednego ćwiczenia z jednego treningu (Postępy i podsumowanie liczą tak samo).
// D1 (E3-07): szacowane maksimum (Epley) tylko z serii do E1_MAX_REPS powtórzeń, przy 1 powtórzeniu = ciężar; 0 = brak szacunku.
// E3-09: dla masy ciała (bw) bez szacunku. Najcięższa seria (bestKg × bestReps) i topSum (suma powtórzeń przy tym ciężarze) pomijają serie bez powtórzeń.
const E1_MAX_REPS = 12;
const e1of = (kg, r) => kg > 0 && r >= 1 && r <= E1_MAX_REPS ? (r === 1 ? kg : kg * (1 + r / 30)) : 0;
const half = v => Math.round(v * 2) / 2;
function repStats(sets, bw){
  let bestKg = 0, bestReps = 0, topSum = 0, e1 = 0, vol = 0, reps = 0, maxReps = 0;
  for (const t of sets){
    const kg = t.kg || 0, r = t.reps || 0; vol += kg * r; reps += r; maxReps = Math.max(maxReps, r);
    if (!r) continue;
    if (!bestReps || kg > bestKg + 1e-9){ bestKg = kg; bestReps = r; topSum = r; }
    else if (Math.abs(kg - bestKg) < 1e-9){ bestReps = Math.max(bestReps, r); topSum += r; }
    if (!bw) e1 = Math.max(e1, e1of(kg, r));
  }
  return {bestKg, bestReps, topSum, e1, vol, reps, maxReps};
}
const maxSec = sets => Math.max(0, ...sets.map(t => t.sec || 0));
// D1 (E3-14): osobno rekord ciężaru i rekord powtórzeń przy tym samym ciężarze (powtórzeń ma być więcej niż kiedykolwiek przy tym lub większym).
// Rekord wymaga wcześniejszego wyniku. e = ćwiczenie z sessEx(sess).
function newRecords(e, sess, bw){
  const old = [];
  for (const s of SESS){ if (s.id === sess.id || String(s.date) >= String(sess.date)) continue; for (const q of sessEx(s)) if (q.exId === e.exId && q.mode === e.mode) old.push(...q.sets); }
  if (e.mode === 'time'){ const a = maxSec(e.sets), b = maxSec(old); return b > 0 && a > b ? [`Rekord czasu: ${fmtN(a)} s (było ${fmtN(b)} s)`] : []; }
  const had = old.filter(t => t.reps > 0), now = e.sets.filter(t => t.reps > 0), out = [];
  if (!had.length || !now.length) return out;
  const st = repStats(now, bw), top = Math.max(...had.map(t => t.kg || 0));
  if (st.bestKg > top + 1e-9) out.push(`${bw ? 'Rekord dodatkowego obciążenia' : 'Rekord ciężaru'}: ${recText({kg:st.bestKg, reps:st.bestReps}, 'reps', bw)} (było ${top ? (bw ? '+' : '') + fmtN(top) + ' kg' : bw ? 'bez obciążenia' : 'bez ciężaru'})`);
  const at = (list, kg) => list.filter(t => Math.abs((t.kg || 0) - kg) < 1e-9), most = list => Math.max(...list.map(t => t.reps));
  for (const kg of [...new Set(now.map(t => t.kg || 0))].sort((a, b) => b - a)){
    const same = at(had, kg); if (!same.length) continue;
    const r = most(at(now, kg));
    if (r > most(had.filter(t => (t.kg || 0) >= kg - 1e-9))){ out.push(`Rekord powtórzeń: ${recText({kg, reps:r}, 'reps', bw)} (było ${most(same)} powt.)`); break; }
  }
  return out;
}
// „Niż ostatnio” tą samą miarą co w Postępach: czas → najdłuższa seria; z ciężarem → szacowane maksimum; bez szacunku → najcięższa seria
// (ciężar, potem powtórzenia w serii); przy remisie suma powtórzeń przy tym ciężarze.
function cmpLast(e, prev, bw){
  const chip = (d, unit) => { const v = Math.round(d * 100) / 100; return {up:v > 0, unit, html:v > 0 ? `<span class="cmp up">+${fmtN(v)} ${unit}</span>` : v < 0 ? `<span class="cmp down">−${fmtN(-v)} ${unit}</span>` : '<span class="cmp eq">bez zmian</span>'}; };
  if (e.mode === 'time') return chip(maxSec(e.sets) - maxSec(prev.sets), 's');
  const a = repStats(e.sets, bw), b = repStats(prev.sets, bw), same = Math.abs(a.bestKg - b.bestKg) < 1e-9;
  if (a.e1 && b.e1){ const d = half(a.e1) - half(b.e1); if (d) return chip(d, 'kg 1RM'); }
  else if (!same) return chip(a.bestKg - b.bestKg, 'kg');
  else if (a.bestReps !== b.bestReps) return chip(a.bestReps - b.bestReps, 'powt. w serii');
  return chip(same ? a.topSum - b.topSum : 0, 'powt.');
}
// najlepszy wynik w ćwiczeniu z historii (opcjonalnie tylko treningi przed datą `before`, bez treningu `excludeId`)
function recordFor(exId, mode, before, excludeId){
  let b = null;
  for (const s of SESS){
    if (s.id === excludeId || (before && String(s.date) >= String(before))) continue;
    for (const x of s.ex || []){ if (x.exId !== exId || (x.mode === 'time') !== (mode === 'time')) continue; const r = setBest(workSets(x.sets), mode); if (r && (!b || recBetter(r, b, mode))) b = r; }
  }
  return b;
}
// ostatni trening z ćwiczeniem (serie wszystkich wystąpień, E3-24); mode = tylko ten rodzaj serii, before = tylko treningi przed tą datą
function lastFor(exId, excludeId, mode, before){
  for (const s of SESS){
    if (s.id === excludeId || (before && String(s.date) >= String(before))) continue;
    const e = sessEx(s).find(q => q.exId === exId && (!mode || q.mode === mode));
    if (e) return {date:s.date, mode:e.mode, sets:e.sets, note:e.note, ...(e.n != null ? {n:e.n} : {}), parts:e.parts};
  }
  return null;
}
// To samo ćwiczenie kilka razy w jednym treningu (E3-24): karta treningu bierze z niego jeden dopasowany zestaw serii i z niego liczy ciężary
// startowe, kolumnę „ost.” i radę progresji (także jej historię). Dopasowanie po liczbie serii i celu powtórzeń (czasu), nie po kolejności
// w zapisie, bo ta zależy od tego, co zrobiono najpierw. Przy jednej pozycji kandydatem są też wszystkie serie razem. Kolejność rozstrzyga
// tylko między identycznymi pozycjami planu. Gdy dopasowanie jest niepewne, bierzemy pierwsze wystąpienie z zapisu.
// e = ćwiczenie z sessEx albo lastFor; spec = {mode, n: liczba serii, want: cele}; sibs = specyfikacje wszystkich pozycji tego ćwiczenia, k = która to.
const MATCH_TOL = 3;   // wystąpienia różniące się od celów o najwyżej tyle powtórzeń (sekund) więcej niż najlepsze są nie do rozróżnienia
function matchView(e, spec, sibs = [spec], k = 0){
  if (!e || !e.parts || e.parts.length < 2) return e;
  const f = e.mode === 'time' ? 'sec' : 'reps', count = q => q.n ?? q.sets.length;
  const dist = (q, sp) => {   // średnia różnica od celów; 0, gdy nie ma czego porównać
    const d = sp.mode !== e.mode ? [] : sp.want.map((w, j) => w == null || q.sets[j]?.[f] == null ? null : Math.abs(q.sets[j][f] - w)).filter(v => v != null);
    return d.length ? d.reduce((a, v) => a + v, 0) / d.length : 0;
  };
  const view = q => ({...e, sets:q.sets, n:q.n, note:q.note || ''});
  const cands = sibs.length > 1 ? e.parts : [...e.parts, {sets:e.sets, n:e.n, note:e.note}];
  const best = Math.min(...cands.map(q => dist(q, spec))), key = JSON.stringify(spec);
  // wystąpienie z właściwą liczbą serii, którego żadna inna pozycja nie pasuje wyraźnie lepiej
  const own = q => count(q) === spec.n && !sibs.some(o => JSON.stringify(o) !== key && count(q) === o.n && dist(q, o) < dist(q, spec) - 1e-9);
  const same = sibs.map((o, i) => JSON.stringify(o) === key ? i : -1).filter(i => i >= 0);
  if (same.length > 1){ const mine = e.parts.filter(own); if (mine.length === same.length) return view(mine[same.indexOf(k)]); }
  const fit = cands.filter(q => own(q) && dist(q, spec) <= best + MATCH_TOL);
  return view(fit.length === 1 ? fit[0] : e.parts[0]);
}
const itemSpec = it => { const w = workSets(it.sets); return {mode:it.mode === 'time' ? 'time' : 'reps', n:w.length, want:w.map(q => (it.mode === 'time' ? q.sec : q.bReps ?? q.reps) ?? null)}; };   // F2: bez rozgrzewek (historia ma tylko serie robocze)
function itemPick(plan, it){ const same = plan.items.filter(q => q.exId === it.exId), sibs = same.map(itemSpec), k = same.indexOf(it); return e => matchView(e, sibs[k], sibs, k); }
// karta w treningu: według pozycji planu; dodana albo zamieniona w treningu – według własnych serii i celów
function cardPick(x){
  const plan = ACTIVE && planById(ACTIVE.planId), it = plan && x.itemId ? plan.items.find(q => q.id === x.itemId && q.exId === x.exId) : null;
  if (it) return itemPick(plan, it);
  const w = workSets(x.sets), n = x.pn != null ? workCount(x.sets.slice(0, x.pn)) : w.length, spec = {mode:x.mode, n, want:w.slice(0, n).map(q => (x.mode === 'time' ? q.tSec : q.tBase ?? q.tReps) ?? null)};
  return e => matchView(e, spec);
}
function lastDone(planId){ return SESS.find(s => s.planId === planId || s.dayId === planId); }
// B5 (E5-12): plan „na dziś” = ten po planie z ostatniego zapisanego treningu (kolejność listy planów, po ostatnim wraca pierwszy).
// Ostatni trening bez planu albo z usuniętym planem: plan trenowany najdawniej (nietrenowany = najdawniej, remis = kolejność listy). Bez historii: pierwszy.
// Plany bez ćwiczeń nie mogą być „na dziś” (Start byłby wyłączony).
function nextPlan(){
  const ok = S.plans.filter(p => p.items.length); if (!ok.length) return null;
  const s = SESS[0], id = s && (s.planId || s.dayId);
  const i = id ? S.plans.findIndex(p => p.id === id) : -1;
  if (i >= 0){ for (let k = 1; k <= S.plans.length; k++){ const p = S.plans[(i + k) % S.plans.length]; if (p.items.length) return p; } }
  let best = null, bt = Infinity;
  for (const p of ok){ const l = lastDone(p.id), t = l ? new Date(l.date).getTime() : -Infinity; if (best === null || t < bt){ best = p; bt = t; } }
  return best;
}
function vHome(){
  let h = '';
  if (store.mode === 'cloud' && !store.ready && !S.plans.length){
    h += `<div class="card muted">${store.slow ? 'Nie udało się jeszcze wczytać planów z konta. Sprawdź połączenie z internetem.' : 'Wczytuję twoje plany…'}</div>`;
  } else if (!S.plans.length){
    h += `<div class="empty"><h2>Zacznij od planu</h2>
      <p>Plan to lista ćwiczeń z seriami, powtórzeniami i ciężarem, np. „Plan A” i „Plan B”. Potem tutaj uruchamiasz trening z timerem przerw.</p>
      <div class="row"><button class="btn primary" data-act="newPlanOpen">${svg('plus','i s')}Utwórz plan</button><button class="btn" data-act="openTemplates">Gotowe plany</button>${shareImpBtn()}</div></div>`;
  } else {
    if (SESS.length) h += weekCard();
    const tp = S.plans.length > 1 && !ACTIVE ? nextPlan() : null;
    if (tp){
      const l = lastDone(tp.id);
      h += `<section class="today card" aria-label="Plan na dziś"><div class="today-t"><div class="today-k">Dziś</div><div class="today-n">${esc(tp.name || 'Plan bez nazwy')}</div>
        <div class="dm">${tp.items.length} ${pl(tp.items.length,'ćwiczenie','ćwiczenia','ćwiczeń')} · ${l ? 'ostatnio ' + relDay(l.date) : 'jeszcze nie trenowany'}</div></div>
        <button class="btn primary today-go" data-act="startPlan" data-plan="${esc(tp.id)}">${svg('play','i s')}Start</button></section>`;
    }
    h += `<h2 class="sec-h">${tp ? 'Pozostałe plany' : 'Wybierz plan'}</h2><section class="plan">`;
    for (const p of S.plans){
      if (tp && p === tp) continue;
      const last = lastDone(p.id);
      h += `<div class="dayrow"><div><div class="dn">${esc(p.name || 'Plan bez nazwy')}</div><div class="dm">${p.items.length} ${pl(p.items.length,'ćwiczenie','ćwiczenia','ćwiczeń')}${last ? ' · ostatnio ' + relDay(last.date) : ''}</div></div>
        <button class="btn primary sm" data-act="startPlan" data-plan="${esc(p.id)}" ${p.items.length ? '' : 'disabled'}>${svg('play','i s')}Start</button></div>`;
    }
    h += `</section>`;
  }
  if (SESS.length){
    const wk = new Date(); const dow = (wk.getDay() + 6) % 7; wk.setHours(0,0,0,0); wk.setDate(wk.getDate() - dow);
    const n = SESS.filter(s => new Date(s.date) >= wk).length;
    const s = SESS[0];
    h += `<h2 class="sec-h">Ostatnio</h2><div class="exlist">${sessRow(s)}</div>
      <p class="muted small" style="margin:0">W tym tygodniu: ${n} ${pl(n,'trening','treningi','treningów')}.</p>`;
  }
  return `<div class="wrap stack">${h}</div>`;
}

/* ---------- PLANY ---------- */
// E3-16: przy hantlach wpisuje się ciężar jednej hantli
const kgLabel = (exId, other) => getEx(exId).equipment === 'Hantle' ? 'kg (jedna hantla)' : other;
function setsSummary(it, inSS){
  const all = it.sets || []; if (!all.length) return 'brak serii';
  const work = workSets(all), wu = work.length ? all.length - work.length : 0, s = work.length ? work : all;   // F2: rozgrzewki osobno, na końcu opisu (same rozgrzewki: opis jak dotąd)
  const same = (f) => s.every(x => x[f] === s[0][f]);
  let main;
  if (it.mode === 'time') main = same('sec') ? `${s.length} × ${s[0].sec ?? '–'} s` : s.map(x => (x.sec ?? '–')).join('/') + ' s';
  else main = same('reps') ? `${s.length} × ${s[0].reps ?? '–'}` : s.map(x => x.reps ?? '–').join('/');
  const kgs = s.map(x => x.kg).filter(v => v != null);
  if (kgs.length) main += ' · ' + (same('kg') ? fmtN(s[0].kg) : s.map(x => x.kg == null ? '–' : fmtN(x.kg)).join('/')) + ' kg';
  if (wu) main += ` · + ${wu} ${pl(wu, 'rozgrzewka', 'rozgrzewki', 'rozgrzewek')}`;
  return inSS ? main : main + ' · przerwa ' + fmtRest(it.rest ?? S.settings.restSet);   // w superserii przerwa jest wspólna (nagłówek grupy)
}
function thumb(id){
  if (typeof ANIM !== 'undefined' && ANIM.has(id)) return `<span class="thumb at" aria-hidden="true">${ANIM.thumb(id)}</span>`;
  if (hasImg(id)) return `<span class="thumb"><img src="img/${encodeURIComponent(id)}.jpg" alt="" loading="lazy" decoding="async"></span>`;
  const n = getEx(id).name || '?';
  return `<span class="thumb ph" aria-hidden="true">${esc(n.trim().charAt(0).toUpperCase())}</span>`;
}
function vPlans(){
  const p = ui.planId && planById(ui.planId);
  if (p) return vPlanEditor(p);
  ui.planId = null;
  let h = '';
  if (!S.plans.length){
    h += `<div class="empty"><h2>Brak planów</h2><p>Utwórz własny plan albo wczytaj dwa przykładowe plany całego ciała (FBW A i FBW B) i dopasuj je do siebie.</p>
      <div class="row"><button class="btn primary" data-act="newPlanOpen">${svg('plus','i s')}Nowy plan</button><button class="btn" data-act="openTemplates">Gotowe plany</button>${shareImpBtn()}</div></div>`;
  } else {
    h += `<section class="plan">`;
    for (const p of S.plans){
      h += `<div class="sw"><button class="sw-del" data-act="planDel" data-plan="${esc(p.id)}" tabindex="-1" aria-hidden="true">${svg('trash','i s')}Usuń</button><button class="dayrow plan-link sw-in" data-act="editPlan" data-plan="${esc(p.id)}"><div><div class="dn">${esc(p.name || 'Plan bez nazwy')}</div><div class="dm">${p.items.map(i => esc(getEx(i.exId).name)).join(' · ') || 'brak ćwiczeń'}</div>${planBadge(p)}</div>${svg('chev','i s chev')}</button></div>`;
    }
    h += `</section><p class="muted small" style="margin:-4px 0 0">Przesuń plan w lewo, żeby go usunąć.</p><div class="row"><button class="btn primary" data-act="newPlanOpen">${svg('plus','i s')}Nowy plan</button><button class="btn" data-act="openTemplates">Gotowe plany</button>${shareImpBtn()}</div>`;
    h += coverageCard(null);
  }
  return `<div class="wrap stack">${h}</div>`;
}
const shareImpBtn = () => FIRE ? `<button class="btn" data-act="shareImpOpen">Plan z kodu</button>` : '';
function vPlanEditor(p){
  const pi = S.plans.indexOf(p);
  const shareBtn = FIRE ? `<span class="spacer"></span><button class="btn sm" data-act="planShare" data-plan="${esc(p.id)}">${svg('share','i s')}${p.share ? 'Kod ' + shareFmt(p.share) : 'Udostępnij'}</button>` : '';
  let h = `<div class="row"><button class="btn sm ghost" data-act="closePlan">${svg('back','i s')}Wszystkie plany</button>${shareBtn}</div>
    <div class="field"><label class="lbl" for="pn-${esc(p.id)}">Nazwa planu</label><input class="input" id="pn-${esc(p.id)}" maxlength="60" data-bind="planName" data-plan="${esc(p.id)}" value="${esc(p.name)}" placeholder="np. Plan A"></div>
    <section class="day">`;
  if (!p.items.length) h += `<p class="muted small" style="margin:12px 0">Brak ćwiczeń w tym planie.</p>`;
  p.items.forEach((it, ii) => { h += vItem(p, it, ii); });
  h += `${nextCard(p)}<button class="btn block" data-act="pickForPlan" data-plan="${esc(p.id)}">${svg('plus','i s')}Dodaj ćwiczenia</button></section>
    ${vOrderHint(p)}
    ${planReviewCard(p)}
    ${coverageCard(p)}
    <div class="row" style="margin-top:8px"><button class="btn sm" data-act="planMove" data-dir="-1" data-plan="${esc(p.id)}" ${pi === 0 ? 'disabled' : ''}>${svg('up','i s')}Wyżej na liście</button><button class="btn sm" data-act="planMove" data-dir="1" data-plan="${esc(p.id)}" ${pi === S.plans.length - 1 ? 'disabled' : ''}>${svg('down','i s')}Niżej</button>
      <span class="spacer"></span><button class="btn danger sm" data-act="planDel" data-plan="${esc(p.id)}">${svg('trash','i s')}Usuń plan</button></div>`;
  return `<div class="wrap stack">${h}</div>`;
}
function vItem(p, it, ii){
  const ex = getEx(it.exId); const open = ui.openItem === it.id; const R = refAttr(p, it);
  const sp = ssPos(p.items, ii);
  let h = `<div class="item${sp ? ' ss' + (sp.k === 0 ? ' ss-a' : '') + (sp.k === sp.n - 1 ? ' ss-z' : '') : ''}">${sp && sp.k === 0 ? `<div class="ss-lbl">Superseria · ${sp.n} ćwiczenia bez przerwy między nimi · po rundzie przerwa ${fmtRest(ssRest(p.items, ii))}</div>` : ''}<button class="item-h" data-act="toggleItem" ${R} aria-expanded="${open}">${thumb(it.exId)}
    <span><span class="nm">${esc(ex.name)}</span><span class="meta" style="display:block">${esc(setsSummary(it, !!sp))}</span></span>${svg(open ? 'up' : 'down', 'i s chev')}</button>`;
  if (open){
    const t = it.mode === 'time';
    h += `<div class="item-b">
      <div class="row"><div class="seg" role="group" aria-label="Rodzaj serii">
        <button data-act="itemMode" data-mode="reps" ${R} aria-pressed="${!t}">Powtórzenia</button><button data-act="itemMode" data-mode="time" ${R} aria-pressed="${t}">Czas</button></div>
        <span class="spacer"></span><button class="btn sm ghost" data-act="itemSwap" ${R}>Zamień</button><button class="btn sm ghost" data-act="exOpen" data-id="${esc(it.exId)}">${svg('info','i s')}Technika</button></div>
      <div class="ptable"><div class="prow head"><span>Seria</span><span>${t ? 'Czas (s)' : 'Powt.'}</span><span>${kgLabel(it.exId, 'Ciężar (kg)')}</span><span></span></div>`;
    let wn = 0;   // F2: numer serii roboczej; rozgrzewka ma „R” zamiast numeru
    it.sets.forEach((s, si) => {
      const f = t ? 'sec' : 'reps', warm = isWarm(s); if (!warm) wn++;
      const Nm = warm ? 'Rozgrzewka' : 'Seria ' + wn;
      h += `<div class="prow${warm ? ' warm' : ''}"><button class="wu-btn sn" data-act="psetWarm" data-i="${si}" ${R} aria-pressed="${warm}" aria-label="${Nm}: ${warm ? 'rozgrzewkowa, stuknij, żeby zmienić na roboczą' : 'stuknij, żeby oznaczyć jako rozgrzewkową'}">${warm ? '<span class="wu-tag">R</span>' : wn + '.'}</button>
        <input class="input" id="ps-${esc(it.id)}-${si}-${f}" inputmode="numeric" data-bind="pset" data-i="${si}" data-f="${f}" ${R} value="${esc(s[f] ?? '')}" aria-label="${Nm}: ${t ? 'czas w sekundach' : 'powtórzenia'}">
        <input class="input" id="ps-${esc(it.id)}-${si}-kg" inputmode="decimal" data-bind="pset" data-i="${si}" data-f="kg" ${R} value="${esc(fmtN(s.kg))}" placeholder="–" aria-label="${Nm}: ciężar w kg">
        <button class="iconbtn sm plain" data-act="psetDel" data-i="${si}" ${R} aria-label="Usuń ${warm ? 'rozgrzewkę' : 'serię ' + wn}">${svg('x','i s')}</button></div>`;
    });
    h += `</div><div class="row"><button class="btn sm" data-act="psetAdd" ${R}>${svg('plus','i s')}Dodaj serię</button><span class="muted small">Ciężar: puste = jak ostatnio (za pierwszym razem: masa ciała). Numer serii: stuknij, żeby oznaczyć rozgrzewkę (R).</span></div>
      ${sp ? `<p class="muted small" style="margin:0">Superseria: obowiązuje dłuższa z przerw – po rundzie ${fmtRest(ssRest(p.items, ii))}, po całej superserii ${fmtRest(ssRest(p.items, ii, 'restAfter'))}.</p>` : ''}
      <div class="rests">
        <div><span>Przerwa między seriami</span><span class="stepper"><button class="iconbtn sm" data-act="restStep" data-f="rest" data-d="-15" ${R} aria-label="Krócej">−</button><b>${fmtRest(sp ? ssRest(p.items, ii) : it.rest)}</b><button class="iconbtn sm" data-act="restStep" data-f="rest" data-d="15" ${R} aria-label="Dłużej">+</button></span></div>
        <div><span>Przerwa po ćwiczeniu</span><span class="stepper"><button class="iconbtn sm" data-act="restStep" data-f="restAfter" data-d="-15" ${R} aria-label="Krócej">−</button><b>${fmtRest(sp ? ssRest(p.items, ii, 'restAfter') : it.restAfter)}</b><button class="iconbtn sm" data-act="restStep" data-f="restAfter" data-d="15" ${R} aria-label="Dłużej">+</button></span></div>
      </div>
      <div class="field"><label class="lbl" for="nt-${esc(it.id)}">Notatka</label><input class="input" id="nt-${esc(it.id)}" maxlength="200" data-bind="note" ${R} value="${esc(it.note || '')}" placeholder="np. ustawienie siedziska 4, guma czerwona"></div>
      ${ii < p.items.length - 1 ? `<div class="row"><button class="btn sm" data-act="itemSS" ${R}>${it.ssNext ? 'Rozłącz z następnym' : 'Superseria z następnym'}</button><span class="muted small">${it.ssNext ? 'Robisz je na zmianę, przerwa po obu.' : 'Łączy z ćwiczeniem poniżej: robisz je na zmianę.'}</span></div>` : ''}
      <div class="row"><button class="btn sm" data-act="itemMove" data-dir="-1" ${R} ${!canMoveBlock(p.items, ii, -1) ? 'disabled' : ''}>${svg('up','i s')}Wyżej</button><button class="btn sm" data-act="itemMove" data-dir="1" ${R} ${!canMoveBlock(p.items, ii, 1) ? 'disabled' : ''}>${svg('down','i s')}Niżej</button><span class="spacer"></span><button class="btn sm danger" data-act="itemDel" ${R}>${svg('trash','i s')}Usuń</button></div>
    </div>`;
  }
  return h + `</div>`;
}
// E3-15: heurystyka, nie norma: ciężkie ćwiczenia wielostawowe (poziom 10 w ORDER_TIERS) dostają przy dodawaniu co najmniej HEAVY_REST s przerwy
// między seriami (dłuższe ustawienie użytkownika zostaje). Istniejących planów to nie zmienia.
const HEAVY_REST = 150;
const defRest = exId => ORD.get(exId) === 10 ? Math.max(HEAVY_REST, S.settings.restSet) : S.settings.restSet;
function newItem(exId){
  const ex = getEx(exId); const t = ex.mode === 'time';
  return {id:uid(), exId, mode:t ? 'time' : 'reps', rest:defRest(exId), restAfter:S.settings.restEx, note:'',
    sets:Array.from({length:3}, () => t ? {sec:30, kg:null} : {reps:10, kg:null})};
}

/* ---------- gotowe plany ----------
   [id ćwiczenia, serie, powtórzenia] albo [id, serie, null, sekundy]. Ciężary puste – wpisujesz swoje. */
const TEMPLATES = [
  {g:'FBW (całe ciało)', id:'fbw2', name:'FBW · 2 dni w tygodniu', desc:'Dwa treningi całego ciała na zmianę: A i B. Dobry start i przy małej ilości czasu.', days:[
    ['FBW A', [['Barbell_Squat',4,8], ['Barbell_Bench_Press_-_Medium_Grip',4,8], ['Bent_Over_Barbell_Row',4,8], ['Seated_Dumbbell_Press',3,10], ['Lying_Leg_Curls',2,12], ['Barbell_Curl',2,10], ['Standing_Calf_Raises',3,15], ['Plank',3,null,45]]],
    ['FBW B', [['Barbell_Deadlift',3,5], ['Incline_Dumbbell_Press',3,10], ['Wide-Grip_Lat_Pulldown',4,10], ['Dumbbell_Lunges',3,10], ['Side_Lateral_Raise',3,12], ['Triceps_Pushdown',3,12], ['Standing_Calf_Raises',3,15], ['Hanging_Leg_Raise',3,12]]]]},
  {g:'FBW (całe ciało)', id:'fbw3', name:'FBW · 3 dni w tygodniu', desc:'Trzy różne treningi całego ciała: A, B, C, np. pon / śr / pt.', days:[
    ['FBW A', [['Barbell_Squat',4,8], ['Barbell_Bench_Press_-_Medium_Grip',4,8], ['Bent_Over_Barbell_Row',4,8], ['Side_Lateral_Raise',3,12], ['Triceps_Pushdown',3,12], ['Standing_Calf_Raises',3,15], ['Plank',4,null,45]]],
    ['FBW B', [['Romanian_Deadlift',5,8], ['Standing_Military_Press',4,8], ['Wide-Grip_Lat_Pulldown',4,10], ['Dumbbell_Lunges',3,10], ['Face_Pull',3,15], ['Barbell_Curl',3,10], ['Standing_Calf_Raises',3,15]]],
    ['FBW C', [['Leg_Press',4,10], ['Incline_Dumbbell_Press',4,10], ['Seated_Cable_Rows',4,10], ['Barbell_Hip_Thrust',3,10], ['Hammer_Curls',3,12], ['Hanging_Leg_Raise',4,12], ['Standing_Calf_Raises',3,15]]]]},
  {g:'Na partie', id:'split3', name:'Partie · 3 dni', desc:'Klatka z tricepsem, plecy z bicepsem, nogi z barkami.', days:[
    ['Klatka i triceps', [['Barbell_Bench_Press_-_Medium_Grip',4,8], ['Incline_Dumbbell_Press',3,10], ['Dips_-_Triceps_Version',3,10], ['Cable_Crossover',3,12], ['Cable_Rope_Overhead_Triceps_Extension',3,12], ['Standing_Calf_Raises',5,15], ['Cable_Crunch',4,15]]],
    ['Plecy i biceps', [['Wide-Grip_Lat_Pulldown',4,10], ['Bent_Over_Barbell_Row',4,8], ['Seated_Cable_Rows',3,10], ['Face_Pull',3,15], ['Barbell_Curl',3,10], ['Hammer_Curls',3,12], ['Hanging_Leg_Raise',4,12]]],
    ['Nogi i barki', [['Barbell_Squat',4,8], ['Romanian_Deadlift',4,10], ['Standing_Military_Press',3,8], ['Leg_Extensions',4,12], ['Lying_Leg_Curls',4,12], ['Side_Lateral_Raise',3,12], ['Standing_Calf_Raises',3,15]]]]},
  {g:'Na partie', id:'split4', name:'Partie · 4 dni', desc:'Klatka z tricepsem, plecy z bicepsem, nogi, barki z brzuchem.', days:[
    ['Klatka i triceps', [['Barbell_Bench_Press_-_Medium_Grip',4,8], ['Incline_Dumbbell_Press',3,10], ['Dips_-_Triceps_Version',3,10], ['Cable_Crossover',3,12], ['Triceps_Pushdown_-_Rope_Attachment',3,12], ['Cable_Rope_Overhead_Triceps_Extension',3,12], ['Standing_Calf_Raises',4,15]]],
    ['Plecy i biceps', [['Wide-Grip_Lat_Pulldown',4,10], ['Bent_Over_Barbell_Row',4,8], ['Seated_Cable_Rows',3,10], ['Hyperextensions_Back_Extensions',3,12], ['Barbell_Curl',3,10], ['Hammer_Curls',3,12]]],
    ['Nogi', [['Barbell_Squat',4,8], ['Romanian_Deadlift',4,10], ['Leg_Press',3,12], ['Leg_Extensions',3,12], ['Lying_Leg_Curls',4,12], ['Standing_Calf_Raises',5,15]]],
    ['Barki i brzuch', [['Standing_Military_Press',4,8], ['Side_Lateral_Raise',4,12], ['Reverse_Flyes',3,15], ['Barbell_Shrug',3,12], ['Hanging_Leg_Raise',3,12], ['Cable_Crunch',3,15], ['Plank',3,null,45]]]]},
  {g:'Na partie', id:'split5', name:'Partie · 5 dni', desc:'Każdy dzień jedna partia: klatka, plecy, nogi, barki, ręce.', days:[
    ['Klatka', [['Barbell_Bench_Press_-_Medium_Grip',4,8], ['Incline_Dumbbell_Press',3,10], ['Dips_-_Chest_Version',3,10], ['Dumbbell_Flyes',3,12], ['Cable_Crossover',3,12], ['Cable_Crunch',4,15]]],
    ['Plecy', [['Pullups',4,8], ['Bent_Over_Barbell_Row',4,8], ['One-Arm_Dumbbell_Row',3,10], ['Seated_Cable_Rows',3,10], ['Hyperextensions_Back_Extensions',4,12], ['Hanging_Leg_Raise',3,12]]],
    ['Nogi', [['Barbell_Squat',4,8], ['Romanian_Deadlift',4,10], ['Leg_Press',3,12], ['Leg_Extensions',3,12], ['Lying_Leg_Curls',4,12], ['Standing_Calf_Raises',4,15]]],
    ['Barki', [['Standing_Military_Press',4,8], ['Seated_Dumbbell_Press',3,10], ['Side_Lateral_Raise',4,12], ['Reverse_Flyes',3,15], ['Face_Pull',3,15], ['Barbell_Shrug',3,12], ['Standing_Calf_Raises',3,15]]],
    ['Ręce', [['Close-Grip_Barbell_Bench_Press',3,8], ['Barbell_Curl',3,10], ['Incline_Dumbbell_Curl',3,12], ['EZ-Bar_Skullcrusher',3,10], ['Hammer_Curls',3,12], ['Triceps_Pushdown_-_Rope_Attachment',3,12], ['Standing_Calf_Raises',3,15], ['Reverse_Crunch',3,15]]]]},
];
function templatePlans(t){
  return t.days.map(([day, items]) => ({id:uid(), name:(t.id.startsWith('fbw') ? day : t.name.replace(' · ', ' ') + ' · ' + day),
    items:items.filter(([id]) => EXMAP.has(id)).map(([id, n, reps, sec]) => ({...newItem(id), mode:sec ? 'time' : 'reps', sets:Array.from({length:n}, () => sec ? {sec, kg:null} : {reps, bReps:reps, kg:null})}))}));
}
function samplePlans(){
  const mk = (exId, n, reps, kg, sec) => ({...newItem(exId), sets:Array.from({length:n}, () => sec ? {sec, kg:null} : {reps, bReps:reps, kg})});
  return [
    {id:uid(), name:'FBW A (przykład)', items:[mk('Barbell_Squat',3,8,40), mk('Barbell_Bench_Press_-_Medium_Grip',3,8,40), mk('Bent_Over_Barbell_Row',3,10,30), mk('Seated_Dumbbell_Press',3,10,12), mk('Plank',3,null,null,45)]},
    {id:uid(), name:'FBW B (przykład)', items:[mk('Barbell_Deadlift',3,5,60), mk('Incline_Dumbbell_Press',3,10,16), mk('Dumbbell_Lunges',3,10,10), mk('Wide-Grip_Lat_Pulldown',3,10,40), mk('Hanging_Leg_Raise',3,12,null)]},
  ];
}

/* ---------- sugerowana kolejność ćwiczeń ----------
   Poziomy: dynamiczne i wielostawowe (0–28), izolowane na duże partie (30), na małe partie (40, 42), brzuch, kondycja, cardio.
   Podpowiadamy zmianę tylko przy wyraźnej zamianie (ordBefore); reszta zostaje w kolejności wybranej przez użytkownika. */
const ORDER_TIERS = [
  [0, 'dynamiczne, na świeżo', 'One-Arm_Kettlebell_Swings'],
  [10, 'ciężkie wielostawowe', 'Barbell_Squat Front_Barbell_Squat Barbell_Deadlift Sumo_Deadlift Trap_Bar_Deadlift Barbell_Bench_Press_-_Medium_Grip Barbell_Incline_Bench_Press_-_Medium_Grip Decline_Barbell_Bench_Press Standing_Military_Press Bent_Over_Barbell_Row Reverse_Grip_Bent-Over_Rows T-Bar_Row_with_Handle'],
  [20, 'wielostawowe', 'Dumbbell_Bench_Press Incline_Dumbbell_Press Dips_-_Chest_Version Pullups Chin-Up Seated_Dumbbell_Press Arnold_Dumbbell_Press Romanian_Deadlift Stiff-Legged_Dumbbell_Deadlift Good_Morning Barbell_Hip_Thrust Barbell_Glute_Bridge Goblet_Squat Dumbbell_Incline_Row Inverted_Row'],
  [22, 'wielostawowe, lżejsze', 'Split_Squat_with_Dumbbells Dumbbell_Lunges Barbell_Walking_Lunge Dumbbell_Rear_Lunge Dumbbell_Step_Ups One-Arm_Dumbbell_Row Pushups Bodyweight_Squat Band_Assisted_Pull-Up'],
  [25, 'wielostawowe na maszynie', 'Machine_Bench_Press Wide-Grip_Lat_Pulldown V-Bar_Pulldown Seated_Cable_Rows Lying_T-Bar_Row Leverage_Iso_Row Machine_Shoulder_Military_Press Leg_Press Hack_Squat Smith_Machine_Squat'],
  [28, 'wielostawowe na ramiona', 'Close-Grip_Barbell_Bench_Press Dips_-_Triceps_Version'],
  [30, 'izolowane, duże partie', 'Dumbbell_Flyes Incline_Dumbbell_Flyes Cable_Crossover Butterfly Straight-Arm_Dumbbell_Pullover Straight-Arm_Pulldown Hyperextensions_Back_Extensions Side_Lateral_Raise Standing_Low-Pulley_Deltoid_Raise Front_Dumbbell_Raise Reverse_Flyes Reverse_Machine_Flyes Upright_Barbell_Row Leg_Extensions Lying_Leg_Curls Seated_Leg_Curl Single_Leg_Glute_Bridge One-Legged_Cable_Kickback Thigh_Abductor Thigh_Adductor'],
  [40, 'izolowane, małe partie', 'Barbell_Curl EZ-Bar_Curl Dumbbell_Alternate_Bicep_Curl Hammer_Curls Incline_Dumbbell_Curl Preacher_Curl Concentration_Curls Standing_Biceps_Cable_Curl Triceps_Pushdown Triceps_Pushdown_-_Rope_Attachment Cable_Rope_Overhead_Triceps_Extension EZ-Bar_Skullcrusher Standing_Dumbbell_Triceps_Extension Tricep_Dumbbell_Kickback Bench_Dips Standing_Calf_Raises Seated_Calf_Raise Calf_Press_On_The_Leg_Press_Machine Barbell_Shrug Dumbbell_Shrug'],
  [42, 'tylne barki i rotatory', 'Face_Pull Band_Pull_Apart External_Rotation_with_Cable'],
  [50, 'brzuch', 'Hanging_Leg_Raise Knee_Hip_Raise_On_Parallel_Bars Ab_Roller Cable_Crunch Ab_Crunch_Machine'],
  [51, 'brzuch', 'Crunches Reverse_Crunch Russian_Twist Dead_Bug Pallof_Press'],
  [52, 'brzuch, izometria', 'Plank Side_Bridge'],
  [60, 'kondycja', 'Battling_Ropes Farmers_Walk Mountain_Climbers'],
  [70, 'cardio', 'Running_Treadmill Bicycling_Stationary Rowing_Stationary Elliptical_Trainer Rope_Jumping'],
];
const ORD = new Map(); const ORD_LABEL = new Map();
for (const [o, label, ids] of ORDER_TIERS){ if (!ORD_LABEL.has(o)) ORD_LABEL.set(o, label); for (const id of ids.split(' ')) ORD.set(id, o); }
function exOrd(e){
  if (ORD.has(e.id)) return ORD.get(e.id);
  // Własne ćwiczenia: zgadujemy po grupie, sprzęcie i nazwie.
  const n = norm(e.name);
  if (e.group === 'Cardio') return 70;
  if (e.group === 'Całe ciało') return 60;
  if (e.group === 'Brzuch') return e.mode === 'time' ? 52 : 51;
  if (['Biceps','Triceps','Łydki'].includes(e.group)) return /wyciskanie|pompki|porecz|dips/.test(n) ? 28 : 40;
  if (/rozpietk|unoszenie|prostowanie|uginanie|wspiecia|odwodzenie|przywodzenie|szrugs|kickback|face ?pull|rotacja|izolow/.test(n)) return 30;
  if (e.equipment === 'Maszyna' || e.equipment === 'Wyciąg') return 25;
  if (e.equipment === 'Sztanga' && /przysiad|martwy|wyciskanie|wioslowanie/.test(n)) return 10;
  return 20;
}
const ordLabel = o => ORD_LABEL.get(o) || '';
// Zgłaszamy tylko wyraźne zamiany: ćwiczenie izolowane, brzuch, kondycja albo cardio przed wielostawowym (poziomy 0–28),
// albo poziomy izolowane oddalone o więcej niż jeden stopień. Kolejność wielostawowych między sobą zostaje taka, jak ułożył użytkownik.
const ordStep = o => o <= 28 ? 0 : o < 40 ? 1 : o < 50 ? 2 : o < 60 ? 3 : o < 70 ? 4 : 5;
const ordBefore = (a, b) => { const x = ordStep(a), y = ordStep(b); return x === 0 ? y > 0 : y - x > 1; };
const orderSig = p => p.items.map(i => i.id).join(',');
function suggestOrder(p){
  const keyed = p.items.map((it, i) => ({it, i, o:exOrd(getEx(it.exId))}));
  // najmniejsza zmiana: bierzemy po kolei pierwsze ćwiczenie, przed którym nic z pozostałych nie musi stać
  const rest = [...keyed], sorted = [];
  while (rest.length) sorted.push(...rest.splice(rest.findIndex(x => !rest.some(y => ordBefore(y.o, x.o))), 1));
  return {sorted, changed:sorted.some((x, k) => x.i !== k)};
}
function vOrderHint(p){
  if (p.items.length < 2) return '';
  const {sorted, changed} = suggestOrder(p);
  const why = ui.orderWhy ? `<ul class="oc-why">
      <li><b>Wielostawowe na początku.</b> Najwięcej siły masz w ćwiczeniach robionych najpierw, więc tam dają najlepszy wynik przysiad, martwy ciąg i wyciskania.</li>
      <li><b>Izolowane po nich.</b> Zmęczony biceps może ograniczyć wiosłowanie, a zmęczony triceps wyciskanie.</li>
      <li><b>Brzuch i cardio pod koniec.</b> Wtedy nie odbierają sił w ćwiczeniach z ciężarem. Krótka rozgrzewka (5–10 minut) na początku jest jak najbardziej w porządku.</li>
      <li><b>To wskazówka, nie wymóg.</b> Kolejność wpływa głównie na siłę w pierwszych ćwiczeniach, a na przyrost mięśni niewiele. Kolejności ćwiczeń wielostawowych między sobą nie oceniam.</li>
    </ul>` : '';
  const whyBtn = `<button class="btn sm ghost" data-act="orderWhy" aria-expanded="${!!ui.orderWhy}">${ui.orderWhy ? 'Ukryj wyjaśnienie' : 'Dlaczego tak?'}</button>`;
  if (!changed){
    const core = sorted.some(x => x.o >= 50 && x.o < 60), cardio = sorted.some(x => x.o >= 60);
    const tail = core && cardio ? ', brzuch i cardio na końcu' : core ? ', brzuch na końcu' : cardio ? ', kondycja i cardio na końcu' : '';
    return `<div class="oc ok"><div class="oc-h">${svg('check','i s')}<b>Kolejność jest w porządku</b></div>
    <p class="small">Ćwiczenia wielostawowe przed izolowanymi${tail}.</p><div class="row">${whyBtn}</div>${why}</div>`;
  }
  if (p.orderOk === orderSig(p)) return `<div class="oc mine"><span class="small muted">Zostawiasz własną kolejność ćwiczeń.</span><button class="btn sm ghost" data-act="orderShow" data-plan="${esc(p.id)}">Pokaż sugestię</button></div>`;
  let list = '';
  sorted.forEach((x, k) => {
    const d = x.i - k;
    const mv = d > 0 ? `<span class="mv up" aria-label="w górę o ${d}">${svg('up','i s')}${d}</span>` : d < 0 ? `<span class="mv dn" aria-label="w dół o ${-d}">${svg('down','i s')}${-d}</span>` : '';
    list += `<li class="${d ? 'moved' : ''}"><span class="nm">${esc(getEx(x.it.exId).name)}</span><span class="osub">${esc(ordLabel(x.o))}</span>${mv}</li>`;
  });
  return `<div class="oc"><div class="oc-h">${svg('<path d="M7 4v16M3.5 16.5 7 20l3.5-3.5M13 6h8M13 11h6M13 16h4"/>','i s')}<b>Sugerowana kolejność</b></div>
    <p class="small">Po tej zmianie możesz podnieść więcej w ćwiczeniach wielostawowych. Na przyrost mięśni kolejność wpływa niewiele.</p>
    <ol class="oc-list">${list}</ol>
    <div class="row"><button class="btn primary sm" data-act="orderApply" data-plan="${esc(p.id)}">Ułóż w tej kolejności</button><button class="btn sm ghost" data-act="orderKeep" data-plan="${esc(p.id)}">Zostaw moją</button>${whyBtn}</div>${why}</div>`;
}

