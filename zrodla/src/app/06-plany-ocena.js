/* ---------- zamiennik ćwiczenia: te same mięśnie ----------
   E3-22: punkty = wspólne mięśnie główne (3) i pomocnicze (0,5), minus mięśnie główne kandydata, których oryginał w ogóle nie rusza (1),
   plus premia za tę samą partię, a w niej za ten sam poziom z ORDER_TIERS (pola 20–28 to jeden poziom „wielostawowe”, więc podciąganie
   i ściąganie drążka są na tym samym; dokładnie to samo pole daje jeszcze pół punktu). W tej samej partii wystarczy, że kandydat rusza mięsień główny oryginału
   pomocniczo. Kandydatami są też własne ćwiczenia (bez żadnych mięśni, np. w „Całe ciało”: w swojej partii). Cardio tylko za cardio. */
const SWAP_GROUP = 3, SWAP_TIER = 3, SWAP_EXACT = .5;
// głowy czworogłowego i mięśni tyłu uda liczą się tu jako jeden mięsień – inaczej „czworogłowe” ważyłyby 3 razy więcej niż np. pośladki
const SWAP_FAM = {quadRF:'quads', quadVL:'quads', quadVM:'quads', hamLat:'hams', hamMed:'hams'};
const swapKeys = list => [...new Set(wkExpand(list).map(k => SWAP_FAM[k] || k))];
const SWAP_COND = 3;   // tyle punktów traci ćwiczenie kondycyjne (poziom 60, np. liny bojowe) jako zamiennik siłowego
const SWAP_OWN = 2;    // tyle najlepszych własnych ćwiczeń z tej samej partii ma zawsze miejsce na liście
const SWAP_PER_TIER = 3;   // najwyżej tyle propozycji z jednego pola ORDER_TIERS innego niż pole oryginału (np. wykroki nie zajmują całej listy przysiadu)
const swapLevel = t => t >= 20 && t < 30 ? 20 : t;
function swapCandidates(exId, n = 6){
  const ex0 = getEx(exId), m0 = exMuscles(ex0), P0 = new Set(swapKeys(m0.p)), S0 = new Set(swapKeys(m0.s)), g0 = ex0.group, cardio = g0 === 'Cardio', t0 = exOrd(ex0);
  const out = [];
  for (const e of allEx()){
    if (e.id === exId || (e.group === 'Cardio') !== cardio) continue;
    const m = exMuscles(e), P = swapKeys(m.p), Q = swapKeys(m.s), same = e.group === g0, t = exOrd(e);
    const hit = P.filter(k => P0.has(k)).length;
    if (!hit && !(same && (Q.some(k => P0.has(k)) || (e.custom && !P.length)))) continue;
    const score = hit * 3 + Q.filter(k => P0.has(k) || S0.has(k)).length * .5 - P.filter(k => !P0.has(k) && !S0.has(k)).length
      + (same ? SWAP_GROUP : 0) + (same && swapLevel(t) === swapLevel(t0) ? SWAP_TIER : 0) + (same && t === t0 ? SWAP_EXACT : 0) - (t === 60 && t0 < 60 ? SWAP_COND : 0);
    out.push({e, score, t, alike:hit === P0.size && P.length === hit ? 1 : 0});
  }
  out.sort((a, b) => b.score - a.score || b.alike - a.alike);   // przy remisie najpierw te same mięśnie główne
  // nadmiar z jednego pola schodzi na koniec kolejki (wraca tylko, gdy brakuje innych propozycji)
  const used = new Map(), first = [], over = [];
  for (const o of out){
    const k = used.get(o.t) || 0;
    if (o.t !== t0 && k >= SWAP_PER_TIER) over.push(o); else { first.push(o); used.set(o.t, k + 1); }
  }
  const top = [...first, ...over].slice(0, n), own = q => !!q.e.custom && q.e.group === g0;
  for (const o of out.filter(own).slice(0, SWAP_OWN)){
    if (top.includes(o)) continue;
    const i = top.map(own).lastIndexOf(false);
    if (i >= 0) top.splice(i, 1, o);
  }
  return top.sort((a, b) => b.score - a.score || b.alike - a.alike).map(o => o.e);
}

/* ---------- pokrycie programu: wszystkie plany razem (każdy plan raz w tygodniu) ---------- */
function planGroupSets(items){
  const g = WK_GROUPS.map(([name, keys, f]) => ({name, keys, f:f || 1, sets:0, prim:0}));
  for (const it of items){
    if (isCardio(it.exId)) continue;
    const m = exMuscles(getEx(it.exId)), P = new Set(wkExpand(m.p)), Q = new Set(wkExpand(m.s)), n = workCount(it.sets);   // F2: bez rozgrzewek
    for (const q of g){ const w = q.keys.some(k => P.has(k)) ? 1 : q.keys.some(k => Q.has(k)) ? .5 : 0; q.sets += w * n; if (w === 1) q.prim += n; }
  }
  return g;
}
function programFactor(){ const n = S.plans.filter(p => p.items.length).length; return n ? perWeek() / n : 1; }
function programSets(){ const f = programFactor(); return planGroupSets(S.plans.flatMap(p => p.items)).map(q => ({...q, sets:Math.round(q.sets * f * 2) / 2, target:wkGoal(q.name, q.f)})); }
function programGaps(){ return programSets().filter(q => !wkExtra(q.name) && q.sets < q.target).sort((a, b) => a.sets / a.target - b.sets / b.target); }
function coverageCard(p){
  if (typeof BODYMAP === 'undefined' || !S.plans.some(q => q.items.length)) return '';
  const heat = {};
  for (const q of programSets()){ const c = q.sets >= q.target ? 'h-ok' : q.sets > 0 ? 'h-low' : ''; if (c) q.keys.forEach(k => heat[k] = c); }
  const skip = p && p.items.length ? planReview(p).flagged : new Set();
  const gaps = programGaps().filter(q => !skip.has(q.name)).slice(0, 6);
  const freqTxt = (() => { const n = S.plans.filter(q => q.items.length).length, f = programFactor(); return `${n} ${pl(n, 'plan', 'plany', 'planów')} przy ${perWeek()} ${pl(perWeek(), 'treningu', 'treningach', 'treningach')} w tygodniu: każdy plan ${f === 1 ? 'raz' : 'średnio ' + fmtN(Math.round(f * 10) / 10) + ' raza'} w tygodniu.`; })();
  const inPlans = new Set(S.plans.flatMap(o => o.items.map(i => i.exId)));
  const sug = gaps.map(q => { const e = wkSuggest(q, 8).find(x => !inPlans.has(x.id)) || wkSuggest(q, 1)[0]; return e ? `<div class="cov-row"><span><b>${esc(q.name)}</b> <small>${fmtN(q.sets)} / ${q.target} serii</small></span>${p ? `<button class="btn sm" data-act="covAdd" data-plan="${esc(p.id)}" data-id="${esc(e.id)}">${svg('plus','i s')}${esc(e.name)}</button>` : `<button class="wk-ex" data-act="exInfo" data-id="${esc(e.id)}">${esc(e.name)}</button>`}</div>` : ''; }).join('');
  const extra = programSets().filter(q => wkExtra(q.name) && q.sets < q.target);
  return `<section class="card cov"><h3 class="h3" style="margin:0">${p ? 'Cały program: tydzień' : 'Twój program: wszystkie plany razem'}</h3>
    ${p ? `<p class="muted small" style="margin:0">${freqTxt}</p>` : `<div class="cov-top"><figure class="bodymap wk wk-mini" style="margin:0" aria-hidden="true">${bodyMapFigs({p:[], s:[]}, heat)}</figure>
    <p class="muted small" style="margin:0">${freqTxt}</p></div>`}
    ${freqSeg()}
    ${gaps.length ? `<p style="margin:0"><b>Mało pracują w całym programie:</b></p><div class="cov-list">${sug}</div>` : programGaps().length ? '' : '<p style="margin:0"><b class="wk-ok">Każda główna partia ma tygodniowy cel w Twoich planach.</b></p>'}
    <p class="muted small" style="margin:0">Cel tygodnia: ${wkGoalTxt()}.${extra.length ? ` Mniejsze partie, tylko informacyjnie: ${esc(extra.map(q => `${q.name.toLowerCase()} ${fmtN(q.sets)} / ${q.target}`).join(' · '))}.` : ''}</p></section>`;
}

/* ---------- podpowiedź kolejnych ćwiczeń przy układaniu planu ----------
   Plan na partie (np. klatka + triceps): brakujące części tych samych partii (góra klatki, głowa długa tricepsa…).
   Plan całego ciała (4+ obszary): najsłabiej pokryte partie całego ciała. Pusty plan: podstawowe wielostawowe. */
const WK_FAMILY = {'Klatka – góra':'klatka', 'Klatka – środek i dół':'klatka', 'Barki – przód':'barki', 'Barki – bok':'barki', 'Barki – tył':'barki',
  'Najszerszy grzbietu':'plecy', 'Środek pleców':'plecy', 'Kaptury':'plecy', 'Prostowniki grzbietu':'plecy', 'Biceps':'biceps', 'Triceps':'triceps', 'Przedramiona':'biceps',
  'Brzuch':'brzuch', 'Czworogłowe uda':'nogi', 'Dwugłowe uda':'nogi', 'Pośladki':'nogi', 'Przywodziciele':'nogi', 'Łydki':'nogi'};
function planNext(p, n = 3){
  const have = new Set(p.items.map(i => i.exId));
  if (!p.items.length) return ['Barbell_Squat', 'Barbell_Bench_Press_-_Medium_Grip', 'Bent_Over_Barbell_Row'].map(id => ({e:getEx(id), why:'podstawa planu'}));
  const g = planGroupSets(p.items);
  const prim = new Set(); for (const it of p.items){ if (isCardio(it.exId)) continue; const P = new Set(wkExpand(exMuscles(getEx(it.exId)).p)); for (const q of g) if (q.keys.some(k => P.has(k))) prim.add(WK_FAMILY[q.name]); }
  const fbw = prim.size >= 4;
  let cand = g.filter(q => (fbw || prim.has(WK_FAMILY[q.name])) && q.f === 1);
  if (!cand.length) cand = g.filter(q => prim.has(WK_FAMILY[q.name]));
  cand.sort((a, b) => a.sets - b.sets);
  const out = [];
  for (const q of cand){
    if (q.sets >= (fbw ? 3 : 4)) break;
    const e = wkSuggest(q, 8).find(x => !have.has(x.id) && !out.some(o => o.e.id === x.id));
    if (e) out.push({e, why:'na: ' + q.name.toLowerCase()});
    if (out.length >= n) break;
  }
  return out;
}
function nextCard(p){
  const list = planNext(p); if (!list.length) return '';
  return `<div class="next"><span class="lbl">${p.items.length ? 'Propozycje następnych ćwiczeń' : 'Na początek'}</span>${list.map(({e, why}) => `<button class="next-b" data-act="covAdd" data-plan="${esc(p.id)}" data-id="${esc(e.id)}">${svg('plus','i s')}<span><b>${esc(e.name)}</b><small>${esc(why)}</small></span></button>`).join('')}</div>`;
}

/* ---------- ocena planu: jakie partie pracują i czy czegoś brakuje ----------
   Serie na jeden trening, liczone jak na mapie tygodnia (mięsień główny 1, pomocniczy 0,5).
   Typ planu z grup ćwiczeń: całe ciało (nogi + 2 z: klatka, plecy, barki), góra ciała (klatka, plecy, barki, bez nóg) albo na partie.
   Wymagane minimum w jednym treningu: 2 serie w planie całego ciała / góry, 3 w planie na partie. Brak w tym planie,
   który jest w innym planie, nie jest błędem (np. FBW A i FBW B się uzupełniają). Ponad 12 serii na partię = dużo. */
const EX_FAM = {'Klatka piersiowa':'klatka', 'Plecy':'plecy', 'Barki':'barki', 'Biceps':'biceps', 'Triceps':'triceps', 'Czworogłowe uda':'nogi', 'Dwugłowe uda':'nogi', 'Pośladki i biodra':'nogi', 'Łydki':'nogi', 'Brzuch':'brzuch'};
const FAM_ORDER = ['klatka', 'plecy', 'barki', 'nogi', 'biceps', 'triceps', 'brzuch'];
const PR_MAX = 12, PR_WEEK = 20, PR_SETS = 25, PR_EX = 8;
// [etykieta, grupy (wystarczy jedna z nich), podpowiedzi ćwiczeń]
const PR_UPPER = [['Klatka', ['Klatka – środek i dół', 'Klatka – góra'], ['Barbell_Bench_Press_-_Medium_Grip', 'Dumbbell_Bench_Press', 'Incline_Dumbbell_Press', 'Pushups']],
  ['Plecy', ['Najszerszy grzbietu', 'Środek pleców'], ['Bent_Over_Barbell_Row', 'Wide-Grip_Lat_Pulldown', 'Seated_Cable_Rows', 'One-Arm_Dumbbell_Row']],
  ['Barki', ['Barki – przód', 'Barki – bok', 'Barki – tył'], ['Seated_Dumbbell_Press', 'Standing_Military_Press', 'Side_Lateral_Raise']]];
const PR_LOWER = [['Przód uda', ['Czworogłowe uda'], ['Barbell_Squat', 'Leg_Press', 'Goblet_Squat', 'Dumbbell_Lunges']],
  ['Tył uda i pośladki', ['Dwugłowe uda', 'Pośladki'], ['Romanian_Deadlift', 'Barbell_Hip_Thrust', 'Lying_Leg_Curls', 'Barbell_Deadlift']]];
const PULL_K = ['lats', 'teres', 'trapsM', 'trapsL', 'deltP', 'infra'], PUSH_K = ['chestU', 'chestL', 'deltA'];
const serii = n => Number.isInteger(n) ? pl(n, 'seria', 'serie', 'serii') : 'serii';
const coTyg = f => { const k = Math.round(10 / f) / 10; return 'co ' + fmtN(k) + ' ' + (Number.isInteger(k) ? pl(k, 'tydzień', 'tygodnie', 'tygodni') : 'tygodnia'); };
const fqTxt = f => f === 1 ? 'raz w tygodniu' : f > 1 ? fmtN(Math.round(f * 10) / 10) + (Number.isInteger(f) ? ' razy' : ' raza') + ' w tygodniu' : 'średnio ' + coTyg(f);
function planTime(p){
  // praca ~40 s na serię (albo czas serii), przerwy z planu, ~30 s na przejście między ćwiczeniami
  let s = 0; const last = p.items.length - 1;
  p.items.forEach((it, i) => { const n = (it.sets || []).length; if (!n) return;
    s += it.mode === 'time' ? it.sets.reduce((a, x) => a + (+x.sec || 30), 0) : n * 40;
    if (!it.ssNext) s += ssRest(p.items, i) * (n - 1) + (i < last ? ssRest(p.items, i, 'restAfter') : 0);
    s += 30; });
  return Math.max(5, Math.round(s / 300) * 5);
}
const fmtMin = m => m < 60 ? m + ' min' : Math.floor(m / 60) + ' h' + (m % 60 ? ' ' + m % 60 + ' min' : '');
function planReview(p){
  const g = planGroupSets(p.items), by = Object.fromEntries(g.map(q => [q.name, q]));
  const fams = new Set(p.items.map(it => EX_FAM[getEx(it.exId).group]).filter(Boolean));
  const up = ['klatka', 'plecy', 'barki'].filter(f => fams.has(f)).length;
  const type = !fams.size ? 'inne' : fams.has('nogi') && up >= 2 ? 'fbw' : !fams.has('nogi') && up >= 3 ? 'gora' : 'partie';
  const min = type === 'partie' ? 3 : 2;
  const label = {fbw:'Całe ciało (FBW)', gora:'Góra ciała', inne:'Bez ćwiczeń siłowych', partie:'Na partie: ' + FAM_ORDER.filter(f => fams.has(f)).join(', ')}[type];
  const need = type === 'fbw' ? [...PR_UPPER, ...PR_LOWER] : type === 'gora' ? PR_UPPER
    : type === 'partie' ? [...g.filter(q => q.f === 1 && !['Łydki', 'Dwugłowe uda', 'Pośladki'].includes(q.name) && fams.has(WK_FAMILY[q.name])).map(q => [q.name, [q.name]]), ...(fams.has('nogi') ? [PR_LOWER[1]] : [])] : [];
  const have = new Set(p.items.map(i => i.exId));
  const pick = (names, ids) => { const id = (ids || []).find(x => EXMAP.has(x) && !have.has(x)); return id ? getEx(id) : wkSuggest(by[names[0]], 8).find(e => !have.has(e.id)); };
  const others = S.plans.filter(o => o !== p && o.items.length).map(o => ({o, s:Object.fromEntries(planGroupSets(o.items).map(q => [q.name, q]))}));
  const issues = [], covered = [], short = new Set(), flagged = new Set();
  // w jednym treningu: partia ma ćwiczenie, w którym jest mięśniem głównym, albo sporo pracy pomocniczej (min + 2),
  // np. pośladki w przysiadzie i martwym ciągu. Czy serii wystarcza, ocenia tydzień (niżej).
  const okIn = (gs, names) => Math.max(...names.map(n => gs[n].sets)) >= min + 2 || names.some(n => gs[n].prim > 0);
  const coveredNames = new Set(), notes = [];
  for (const [lbl, names, ids] of need){
    if (okIn(by, names)) continue;
    const s = Math.max(...names.map(n => by[n].sets)), pr = names.some(n => by[n].prim > 0);
    names.forEach(n => short.add(n));
    const alt = others.find(x => okIn(x.s, names));
    if (alt){ covered.push({lbl, plan:alt.o.name || 'Plan bez nazwy'}); names.forEach(n => coveredNames.add(n)); continue; }
    names.forEach(n => flagged.add(n));
    const e = pick(names, ids);
    issues.push({k:s ? 'malo' : 'brak', sh:(s ? 'mało: ' : 'brakuje: ') + lbl.toLowerCase(), add:e && e.id,
      text:!s ? `Brakuje: <b>${esc(lbl)}</b>` : `Mało: <b>${esc(lbl)}</b> – pracuje tylko pomocniczo (${fmtN(s)} ${serii(s)}), brak ćwiczenia głównie na tę partię`});
  }
  for (const q of g) if (q.sets > PR_MAX && q.prim) notes.push(`Dużo: ${q.name.toLowerCase()} – ${fmtN(q.sets)} serii w jednym treningu (z pomocniczymi). Powyżej ok. ${PR_MAX} kolejne serie dają coraz mniej. Przy treningu tej partii raz w tygodniu to częste, ale możesz przenieść jedno ćwiczenie na inny dzień.`);
  if (type === 'fbw' || type === 'gora'){
    let push = 0, pull = 0;
    for (const it of p.items){ if (isCardio(it.exId)) continue; const P = wkExpand(exMuscles(getEx(it.exId)).p), n = workCount(it.sets); if (P.some(k => PUSH_K.includes(k))) push += n; else if (P.some(k => PULL_K.includes(k))) pull += n; }
    if (push - pull >= 4 && push > pull * 1.5){ const e = pick(['Środek pleców'], PR_UPPER[1][2]); issues.push({k:'push', sh:'więcej pchania niż ciągnięcia', text:`Więcej pchania (${push} ${serii(push)}) niż ciągnięcia (${pull}). Dla równowagi barków dołóż ćwiczenie na plecy.`, add:e && e.id}); }
  }
  // tydzień: ile razy robisz ten plan przy wybranej liczbie treningów i ile serii na partię daje cały program
  const fq = programFactor(), nPlans = S.plans.filter(o => o.items.length).length, pw = perWeek();
  const W = Object.fromEntries(programSets().map(q => [q.name, q]));
  const przy = `przy ${pw} ${pl(pw, 'treningu', 'treningach', 'treningach')} w tygodniu`;
  // partia łączona (np. klatka = góra + środek): ćwiczenie, w którym któraś część jest główna, liczy się raz w całości
  const aggSets = (items, names) => { const K = new Set(names.flatMap(n => WK_GROUPS.find(x => x[0] === n)[1])); let t = 0;
    for (const it of items){ if (isCardio(it.exId)) continue; const m = exMuscles(getEx(it.exId)), n = workCount(it.sets); t += wkExpand(m.p).some(k => K.has(k)) ? n : wkExpand(m.s).some(k => K.has(k)) ? n / 2 : 0; } return t; };
  const allItems = S.plans.flatMap(o => o.items);
  // B7 (E3-23): tydzień oceniany tą samą miarą co karta pokrycia i mapa tygodnia – każda część osobno, z własnym celem (wkGoal)
  const mainIn = (id, n) => EXMAP.has(id) && wkExpand(exMuscles(getEx(id)).p).some(k => by[n].keys.includes(k));
  const needW = need.flatMap(([, names, ids]) => names.map(n => ({lbl:n, names:[n], ids:(ids || []).filter(id => mainIn(id, n)), w:W[n].sets, t:W[n].target})));
  for (const {lbl, names, ids, w, t} of needW){
    if (names.some(n => flagged.has(n))) continue;
    if (w >= t) continue;
    names.forEach(n => flagged.add(n));
    const e = pick(names, ids);
    issues.push({k:'tydz', sh:'za mało w tygodniu: ' + lbl.toLowerCase(), add:e && e.id, text:`Za mało w tygodniu: <b>${esc(lbl)}</b> – ${fmtN(w)} z ${t} serii ${przy}`});
  }
  for (const q of g) if (q.prim && W[q.name].sets > PR_WEEK) notes.push(`Dużo w tygodniu: ${q.name.toLowerCase()} – ${fmtN(W[q.name].sets)} serii (z pomocniczymi). Ponad ok. ${PR_WEEK} serii tygodniowo na partię zwykle nie daje już więcej, a trudniej się zregenerować.`);
  if (type === 'partie' && nPlans > pw) notes.push(`Masz ${nPlans} ${pl(nPlans, 'plan', 'plany', 'planów')} ${przy}, więc ten plan wypada średnio ${coTyg(fq)} i te partie pracują rzadko. Przy ${pw} treningach lepiej sprawdzają się ${pw} ${pl(pw, 'plan', 'plany', 'planów')} całego ciała (FBW) albo góra / dół.`);
  // ćwiczenia do wykluczenia: bez nich żadna partia nie spadnie poniżej celu tygodnia (dwa naraz też)
  const total = p.items.reduce((a, it) => a + workCount(it.sets), 0), time = planTime(p);   // F2: serie bez rozgrzewek (planTime liczy je, bo zajmują czas)
  const long = total > PR_SETS || p.items.length > PR_EX || time > 75;
  const why = `${total} ${serii(total)}, ${p.items.length} ${pl(p.items.length, 'ćwiczenie', 'ćwiczenia', 'ćwiczeń')}, ok. ${fmtMin(time)}`;
  const iso = it => exOrd(getEx(it.exId)) >= 30;
  const Wc = Object.fromEntries(Object.entries(W).map(([k, v]) => [k, {sets:v.sets, target:v.target}])), Nc = needW.map(n => ({...n}));
  const canDrop = it => {
    if (!(it.sets || []).length) return null;
    let best = null;
    for (const q of planGroupSets([it])){
      if (!q.prim) continue;                                  // partie pomocnicze nie blokują (sprawdza je partia łączona)
      const after = Wc[q.name].sets - q.sets * fq; if (after < Wc[q.name].target - .01) return null;
      const r = after / Wc[q.name].target, own = W[q.name].sets - q.sets * fq;
      if (!best || r < best.r) best = {r, name:q.name, before:W[q.name].sets, after:Math.max(0, Math.round(own * 2) / 2), target:W[q.name].target};
    }
    for (const n of Nc) if (n.w >= n.t && n.w - aggSets([it], n.names) * fq < n.t - .01) return null;
    return best;
  };
  const drop = [];
  for (let k = 0; k < 2; k++){
    const c = p.items.filter(it => !drop.some(d => d.it === it)).map(it => ({it, b:canDrop(it)})).filter(x => x.b && (long || (iso(x.it) && x.b.r >= 1.5)))
      .map(x => ({it:x.it, ...x.b, score:x.b.r + (iso(x.it) ? .3 : 0)})).sort((a, b) => b.score - a.score)[0];
    if (!c) break;
    drop.push(c);
    for (const q of planGroupSets([c.it])) Wc[q.name].sets -= q.sets * fq;
    for (const n of Nc) n.w -= aggSets([c.it], n.names) * fq;
  }
  let drops = null;
  if (long && drop.length) drops = {lead:`Za dużo jak na jeden trening: ${why}. Cel tygodnia ${przy} osiągniesz i bez ${drop.length > 1 ? 'tych ćwiczeń (nawet obu naraz)' : 'tego ćwiczenia'}:`, list:drop};
  else if (drop.length) drops = {lead:`Możesz wykluczyć bez straty dla celu tygodnia${drop.length > 1 ? ' (nawet oba naraz)' : ''}:`, list:drop, soft:true};
  if (long && drop.length) issues.push({k:'dlugi', sh:'za dużo ćwiczeń', text:'', drops:true});
  else if (long) (total > 30 || time > 90 ? issues.push({k:'dlugi', sh:'za długi trening', text:`Długi trening: ${why}. Każde ćwiczenie jest potrzebne do celu tygodnia, więc jeśli chcesz krócej, odejmij po jednej serii z kilku ćwiczeń.`}) : notes.push(`Dość długi trening: ${why}. Każde ćwiczenie jest potrzebne do celu tygodnia, więc jeśli chcesz krócej, odejmij po jednej serii z kilku ćwiczeń.`));
  if (type !== 'inne' && total < 8) notes.push(`Krótki trening: ${total} ${serii(total)}. W porządku jako dodatek, jako główny trening to mało.`);
  const rows = g.filter(q => q.sets > 0).sort((a, b) => b.sets - a.sets).map(q => ({...q, wk:W[q.name].sets, tgt:W[q.name].target,
    st:q.sets > PR_MAX || W[q.name].sets > PR_WEEK ? 'duzo' : !q.prim ? 'pom' : W[q.name].sets >= W[q.name].target ? 'ok' : wkExtra(q.name) ? 'dod' : W[q.name].sets >= W[q.name].target * .8 ? 'prawie' : 'malo'}));
  const none = type === 'inne' ? [] : g.filter(q => !q.sets && !flagged.has(q.name) && !coveredNames.has(q.name)).map(q => q.name);
  return {type, label, min, issues, covered, notes, rows, none, total, time, flagged, drops, fq, nPlans, ok:type !== 'inne' && !issues.length};
}
function planBadge(p){
  if (!p.items.length) return '';
  const r = planReview(p); if (r.type === 'inne') return `<span class="dv">${esc(r.label)}</span>`;
  const why = r.issues.length ? r.issues[0].sh : '';
  return `<span class="dv">${esc(r.label)} · <b class="${r.ok ? 'pv-ok' : 'pv-warn'}">${r.ok ? '✓ dobry plan' : esc(why) + (r.issues.length > 1 ? ' i ' + (r.issues.length - 1) + ' więcej' : '')}</b></span>`;
}
function planReviewCard(p){
  if (!p.items.length) return '';
  const r = planReview(p), heat = {};
  for (const q of r.rows){ const c = q.st === 'ok' ? 'h-ok' : 'h-low'; q.keys.forEach(k => heat[k] = c); }
  const tag = {ok:'<span class="wk-tag ok">dobrze</span>', malo:'<span class="wk-tag warn">mało</span>', prawie:'<span class="wk-tag">prawie</span>', duzo:'<span class="wk-tag warn">dużo</span>', pom:'<span class="wk-tag">pomocniczo</span>', dod:'<span class="wk-tag">dodatkowo</span>'};
  const pom = r.rows.filter(q => q.st === 'pom');
  const rows = r.rows.filter(q => q.st !== 'pom').map(q => `<div class="pr-row"><span class="pr-n">${esc(q.name)}<small>w tygodniu ${fmtN(q.wk)} z ${q.tgt}</small></span>${tag[q.st]}<span class="pr-s">${fmtN(q.sets)} ${serii(q.sets)}</span><span class="wk-bar"><i class="${q.wk >= q.tgt ? 'ok' : ''}" style="width:${Math.round(Math.min(1, q.wk / q.tgt) * 100)}%"></i></span></div>`).join('');
  const dropHTML = d => `<p>${esc(d.lead)}</p>${d.list.map(x => `<div class="pr-dr"><span><b>${esc(getEx(x.it.exId).name)}</b><small>${esc(x.name.toLowerCase())}: ${fmtN(x.before)} → ${fmtN(x.after)} serii w tygodniu, cel ${x.target}</small></span><button class="btn sm" data-act="itemDel" ${refAttr(p, x.it)}>${svg('trash','i s')}Usuń</button></div>`).join('')}`;
  const verdict = r.type === 'inne' ? '' : `<span class="pr-v ${r.ok ? 'ok' : 'warn'}">${svg(r.ok ? 'check' : 'info', 'i s')}${r.ok ? 'Dobry plan' : 'Do poprawy'}</span>`;
  const cov = r.covered.length ? ' (część w innym planie).' : '.';
  const goal = ' i tygodniowy cel serii';
  const goodTxt = {fbw:'Klatka, plecy, barki, przód i tył uda mają swoje ćwiczenia' + goal + cov, gora:'Klatka, plecy i barki mają swoje ćwiczenia' + goal + cov, partie:'Każda część trenowanych partii ma swoje ćwiczenie' + goal + cov}[r.type];
  return `<section class="card pr"><div class="pr-h"><h3 class="h3" style="margin:0">Ocena planu</h3>${verdict}</div>
    <div class="cov-top"><figure class="bodymap wk wk-mini" style="margin:0" aria-hidden="true">${bodyMapFigs({p:[], s:[]}, heat)}</figure>
      <div class="pr-meta"><b>${esc(r.label)}</b><span>${p.items.length} ${pl(p.items.length, 'ćwiczenie', 'ćwiczenia', 'ćwiczeń')} · ${r.total} ${serii(r.total)} · ok. ${fmtMin(r.time)}</span><span>Robisz go ${fqTxt(r.fq)} (${r.nPlans} ${pl(r.nPlans, 'plan', 'plany', 'planów')}, ${perWeek()} ${pl(perWeek(), 'trening', 'treningi', 'treningów')} w tygodniu)</span><small>Ciemnozielone: partie, które dobrze pracują. Jasne: mało albo tylko pomocniczo (liczby to serie).</small></div></div>
    ${r.issues.length ? `<div class="pr-iss">${r.issues.map(i => i.drops ? `<div class="pr-i pr-drop">${dropHTML(r.drops)}</div>` : `<div class="pr-i ${i.k}"><p>${i.text}</p>${i.add ? `<button class="btn sm" data-act="covAdd" data-plan="${esc(p.id)}" data-id="${esc(i.add)}">${svg('plus','i s')}${esc(getEx(i.add).name)}</button>` : ''}</div>`).join('')}</div>` : r.type === 'inne' ? '' : `<p class="pr-good">${esc(goodTxt)}</p>`}
    ${r.covered.length ? `<p class="small muted" style="margin:0">W innym planie: ${r.covered.map(c => `${esc(c.lbl.toLowerCase())} (${esc(c.plan)})`).join(', ')}.</p>` : ''}
    ${r.drops && r.drops.soft ? `<div class="pr-drop soft">${dropHTML(r.drops)}</div>` : ''}
    ${r.notes.map(n => `<p class="small" style="margin:0">${esc(n)}</p>`).join('')}
    <div class="pr-sec"><b>Partie w tym planie</b><small>serie w jednym treningu</small></div>
    <div class="pr-list">${rows || '<p class="small muted" style="margin:0">Żadna partia nie pracuje tu jako główna.</p>'}</div>
    ${pom.length ? `<p class="small" style="margin:0"><b>Pomocniczo:</b> <span class="muted">${pom.map(q => `${esc(q.name.toLowerCase())} ${fmtN(q.sets)}`).join(' · ')}</span></p>` : ''}
    ${r.none.length ? `<p class="small muted" style="margin:0"><b>Nie pracują:</b> ${esc(r.none.join(', ').toLowerCase())}.</p>` : ''}
    <p class="note" style="margin:0">„W tygodniu” liczę ze wszystkich planów przy wybranej liczbie treningów (zmienisz ją niżej). Mięsień główny w ćwiczeniu to 1 seria, pomocniczy pół, a stabilizujące i cardio się nie liczą. „Dużo” to ponad ${PR_MAX} serii na partię w jednym treningu albo ponad ${PR_WEEK} w tygodniu. Za dużo jak na jeden trening: ponad ${PR_SETS} serii, ${PR_EX} ćwiczeń albo 75 minut.</p></section>`;
}
// E6-04: nasłuch wczytuje SESS_LIMIT najnowszych treningów; przy pełnym limicie mówimy, że starsze (jeśli są) są tylko w bazie i w kopii
const histCapNote = () => SESS.length >= SESS_LIMIT && store.mode !== 'local' ? `<p class="note">Pokazuję ${SESS_LIMIT} najnowszych treningów. Starsze, jeśli są, zostają w bazie i trafiają do kopii zapasowej i eksportu (Ustawienia).</p>` : '';
const HIST_STEP = 30;   // D3 (E6-03): tyle treningów na liście od razu i po każdym „Pokaż starsze”; kalendarz i Postępy liczą wszystkie
const manBtn = () => `<button class="btn" data-act="manNew">${svg('plus','i s')}Dodaj trening ręcznie</button>`;
function vHistory(){
  let h = `<div class="seg" role="group" aria-label="Widok historii"><button data-act="hist" data-v="treningi" aria-pressed="${ui.hist === 'treningi'}">Treningi</button><button data-act="hist" data-v="tydzien" aria-pressed="${ui.hist === 'tydzien'}">Tydzień</button><button data-act="hist" data-v="postepy" aria-pressed="${ui.hist === 'postepy'}">Postępy</button></div>`;
  if (ui.hist === 'tydzien') return `<div class="wrap stack">${h}${vWeek()}</div>`;
  if (!SESS.length){
    h += `<div class="empty"><h2>Jeszcze pusto</h2><p>Po zapisaniu pierwszego treningu zobaczysz tu jego przebieg, a w zakładce Postępy wykresy ciężarów dla każdego ćwiczenia.</p></div>`;
    if (ui.hist === 'treningi') h += manBtn() + wtCard();
    return `<div class="wrap stack">${h}</div>`;
  }
  if (ui.hist === 'treningi'){
    h += wtCard() + calendarCard() + manBtn();
    let month = '';
    let list = '';
    const shown = ui.histN || HIST_STEP;
    for (const s of SESS.slice(0, shown)){
      const m = fmtDate(s.date, {month:'long', year:'numeric'});
      if (m !== month){ if (list) h += `<div class="exlist">${list}</div>`; list = ''; month = m; h += `<h2 class="sec-h">${esc(m)}</h2>`; }
      list += sessRow(s);
    }
    if (list) h += `<div class="exlist">${list}</div>`;
    if (SESS.length > shown) h += `<button class="btn" data-act="histMore">Pokaż starsze (${SESS.length - shown})</button>`;
    h += histCapNote();
    return `<div class="wrap stack">${h}</div>`;
  }
  const done = [...new Set(SESS.flatMap(s => sessEx(s).map(x => x.exId)))];   // F2: ćwiczenie z samymi rozgrzewkami nie ma wyniku, więc nie jest pozycją listy
  if (!ui.progEx || !done.includes(ui.progEx)) ui.progEx = done[0];
  const opts = done.map(id => ({id, name:getEx(id).name})).sort((a, b) => a.name.localeCompare(b.name, 'pl'));
  h += `<div class="field"><label class="lbl" for="progex">Ćwiczenie</label><select class="input" id="progex" data-bind="progEx">${opts.map(o => `<option value="${esc(o.id)}" ${o.id === ui.progEx ? 'selected' : ''}>${esc(o.name)}</option>`).join('')}</select></div>`;
  h += histCapNote();
  const pr = progress(ui.progEx);
  if (!pr.length) return `<div class="wrap stack">${h}</div>`;
  const tile = progTile;
  const K = progKind(ui.progEx, pr), {time, bw, added, weighted} = K;
  const rec = progRecords(pr, K), R0 = tile(...rec[0]);
  if (time){
    h += `<div class="tiles">${R0}${tile('Ostatnio', fmtN(pr[pr.length - 1].best), 's')}${tile('Treningi', pr.length)}${tile('Łącznie', fmtClock(pr.reduce((a, p) => a + p.total, 0)))}</div>`;
  } else if (weighted){
    const l = pr[pr.length - 1];
    h += `<div class="tiles">${R0}${rec[1] ? tile(...rec[1]) : tile('Ostatnio najcięższa', fmtN(l.bestKg), 'kg × ' + l.bestReps)}${tile('Najwięcej powt.', Math.max(...pr.map(p => p.maxReps)))}${tile('Treningi', pr.length)}</div>`;
    if (!rec[1]) h += `<p class="note">Bez szacowanego maksimum: liczę je tylko z serii do ${E1_MAX_REPS} powtórzeń. Pokazuję najcięższą serię.</p>`;
  } else if (added){
    h += `<div class="tiles">${R0}${tile(...rec[1])}${tile('Ostatnio łącznie', pr[pr.length - 1].reps, 'powt.')}${tile('Treningi', pr.length)}</div>`;
    h += `<p class="note">Ćwiczenie z masą ciała: kilogramy to dodatkowe obciążenie, masy ciała nie doliczam.</p>`;
  } else {
    h += `<div class="tiles">${R0}${tile('Ostatnio łącznie', pr[pr.length - 1].reps, 'powt.')}${tile('Treningi', pr.length)}${tile(...rec[1])}</div>`;
  }
  h += progOtherNote(ui.progEx, pr[0].mode);
  if (pr.length < 2){
    h += `<p class="note">Wykres pojawi się po drugim treningu z tym ćwiczeniem.</p>`;
  } else {
    // okres wykresów i tempa (kafelki wyżej to rekordy z całej historii)
    const rg = PROG_RANGES.find(r => r[0] === ui.progRange) || PROG_RANGES[PROG_RANGES.length - 1];
    const cut = new Date(); cut.setMonth(cut.getMonth() - rg[2]);
    const prR = rg[2] ? pr.filter(p => new Date(p.date) >= cut) : pr;
    h += `<div class="prog-rg"><span class="muted small">Okres:</span><div class="seg" role="group" aria-label="Okres wykresów">${PROG_RANGES.map(r => `<button data-act="progRange" data-v="${r[0]}" aria-pressed="${r === rg}">${r[1]}</button>`).join('')}</div></div>`;
    h += progTempo(pr, prR, time, weighted);
    if (prR.length < 2){
      h += `<p class="note">W tym okresie ${prR.length ? 'jest tylko 1 trening' : 'nie ma treningów'} z tym ćwiczeniem. Wybierz dłuższy okres.</p>`;
    } else {
      h += chartCard(...progMainChart(prR, K));
      if (weighted) h += chartCard('Objętość: kg × powtórzenia', {type:'bar', unit:'kg', base:'Objętość: kg × powtórzenia', pts:prR.map(p => ({x:p.date, y:Math.round(p.vol)}))});
      else if (added) h += chartCard('Suma powtórzeń na treningu', {type:'bar', unit:'powt.', base:'Suma powtórzeń', pts:prR.map(p => ({x:p.date, y:p.reps}))});
    }
  }
  const rows = [...pr].reverse().slice(0, 12).map(p => `<tr><td>${progDate(p)}</td><td>${progSets(p, bw)}</td><td>${time ? fmtClock(p.total) : weighted ? fmtN(Math.round(p.vol)) : p.reps}</td></tr>`).join('');
  h += `<div class="tbl"><table><thead><tr><th>Data</th><th>Serie</th><th>${time ? 'Łącznie' : weighted ? 'Objętość' : 'Powt.'}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  return `<div class="wrap stack">${h}</div>`;
}

