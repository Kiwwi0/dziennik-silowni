/* ---------- edycja zapisanego treningu (kopia robocza w arkuszu, zapis dopiero po „Zapisz zmiany”) ----------
   D3: ten sam formularz służy do wpisania zapomnianego treningu (s.isNew). Arkusz: {type:'session', id, edit: kopia robocza, sig: stan początkowy, isNew}.
   Ćwiczenie dodane w formularzu ma znacznik _new (nie trafia do zapisu); przy zapisie dostaje n = liczba wierszy serii, jak w zwykłym treningu. */
const localDT = iso => { const d = new Date(iso); return dayKey(d) + 'T' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); };
// to, co widać w formularzu; porównanie ze stanem początkowym mówi, czy są niezapisane zmiany (D3, E2-14)
const sedSetSig = q => [q.kg || null, q.reps ?? null, q.sec ?? null, ...(isWarm(q) ? ['R'] : [])];   // F2: zmiana znacznika rozgrzewki to też zmiana
const sedSig = d => JSON.stringify([localDT(d.date), Math.round((d.dur || 0) / 60), d.ex.map(e => [e.exId, e.note || '', e.sets.map(sedSetSig)])]);
// seria zapisana wcześniej i nieruszona w tej edycji (s.orig: seria kopii roboczej → stan przy otwarciu); nowa albo zmieniona = false
const sedUntouched = (s, q) => !!s.orig && s.orig.get(q) === String(sedSetSig(q));
const sedDirty = s => !!(s && s.type === 'session' && s.edit && sedSig(s.edit) !== s.sig);
const sedAsk = run => openSheet({type:'confirm', title:'Odrzucić zmiany?', text:'Wpisane zmiany nie zostaną zapisane.', ok:'Odrzuć', no:'Nie', danger:true, run, y:$('#sheet').scrollTop});
// porzucenie kopii roboczej: edycja wraca do podglądu treningu, nowy trening nie ma podglądu, więc znika cały arkusz
function sedDrop(s){ if (s.isNew) dropSheet(s); else s.edit = null; }
const sedEmptySet = mode => mode === 'time' ? {sec:null, kg:null} : {reps:null, kg:null};
function sedNewEx(exId){
  const ex = getEx(exId), mode = ex.mode === 'time' ? 'time' : 'reps';
  return {exId, name:ex.name, mode, sets:[sedEmptySet(mode)], _new:true};
}
// kopia robocza nowego treningu: pusta albo z ćwiczeniami planu (powtórzenia i czas z planu, ciężary jak przy starcie treningu – z ostatniego przed tą datą)
function manualDraft(plan, date){
  const name = plan ? plan.name || 'Trening' : '';
  return {id:uid(), date, dur:0, planId:plan ? plan.id : null, planName:name, dayId:plan ? plan.id : null, dayName:name || 'Trening',
    ex:(plan ? plan.items : []).map(it => {
      const last = itemPick(plan, it)(lastFor(it.exId, null, null, date)), t = it.mode === 'time';
      return {exId:it.exId, name:getEx(it.exId).name, mode:it.mode, _new:true,
        sets:clampSets(it.sets.slice(0, MAX_SETS).map((q, j) => ({...(t ? {sec:q.sec ?? null} : {reps:q.reps ?? null}), kg:startKg(it, j, last) || null, ...warmFlag(q)})))};
    })};
}
function sessEditHTML(s){
  const d = s.edit;
  let h = sheetHead(s.isNew ? 'Nowy trening' : 'Edycja treningu') + (s.isNew && d.planId ? `<p class="muted" style="margin:0">${esc(d.dayName)}. Serie są wpisane z planu: popraw je na to, co było zrobione, i usuń te, których nie było.</p>` : '') + `<div class="sed-meta"><label class="field"><span class="lbl">Data i godzina</span><input class="input" type="datetime-local" data-bind="sedMeta" data-f="date" value="${localDT(d.date)}" max="${localDT(new Date().toISOString())}"></label>
    <label class="field"><span class="lbl">Czas (min)</span><input class="input" inputmode="numeric" data-bind="sedMeta" data-f="dur" value="${s.isNew && !d.dur ? '' : Math.round((d.dur || 0) / 60)}"></label></div>`;
  if (!d.ex.length) h += `<p class="note">${s.isNew ? 'Dodaj ćwiczenia, które były na tym treningu.' : 'Usunięto wszystkie ćwiczenia. Dodaj ćwiczenie, anuluj albo usuń cały trening.'}</p>`;
  d.ex.forEach((e, i) => {
    const t = e.mode === 'time', f = t ? 'sec' : 'reps', g = getEx(e.exId), name = g.missing ? e.name : g.name;
    h += `<div class="stack sed-ex"><div class="row" style="flex-wrap:nowrap">${thumb(e.exId)}<b style="flex:1;min-width:0">${esc(name)}</b><button class="iconbtn sm plain" data-act="sedDelEx" data-i="${i}" aria-label="Usuń ćwiczenie ${esc(name)}">${svg('trash','i s')}</button></div>
      <div class="sed-row head"><span>#</span><span>kg</span><span>${t ? 'sekundy' : 'powt.'}</span><span></span></div>
      ${(wn => e.sets.map((q, j) => { const warm = isWarm(q); if (!warm) wn++; const Nm = warm ? 'Rozgrzewka' : 'Seria ' + wn;   // F2: numer serii roboczej; rozgrzewka ma „R”
        return `<div class="sed-row${warm ? ' warm' : ''}"><button class="wu-btn n" data-act="sedWarm" data-i="${i}" data-j="${j}" aria-pressed="${warm}" aria-label="${Nm}: ${warm ? 'rozgrzewkowa, stuknij, żeby zmienić na roboczą' : 'stuknij, żeby oznaczyć jako rozgrzewkową'}">${warm ? '<span class="wu-tag">R</span>' : wn}</button>
        <input class="input" inputmode="decimal" data-bind="sedSet" data-i="${i}" data-j="${j}" data-f="kg" value="${q.kg != null ? esc(fmtN(q.kg)) : ''}" placeholder="–" aria-label="${Nm}: ciężar w kg">
        <input class="input" inputmode="numeric" data-bind="sedSet" data-i="${i}" data-j="${j}" data-f="${f}" value="${esc(q[f] ?? '')}" placeholder="${t ? 's' : 'powt.'}" aria-label="${Nm}: ${t ? 'czas w sekundach' : 'powtórzenia'}">
        <button class="iconbtn sm plain" data-act="sedDelSet" data-i="${i}" data-j="${j}" aria-label="Usuń ${warm ? 'rozgrzewkę' : 'serię ' + wn}">${svg('x','i s')}</button></div>`; }).join(''))(0)}
      ${e.sets.length < MAX_SETS ? `<button class="btn sm" data-act="sedAddSet" data-i="${i}">+ Seria</button>` : ''}
      <input class="input" data-bind="sedNote" data-i="${i}" value="${esc(e.note || '')}" placeholder="Notatka (opcjonalnie)" aria-label="Notatka do ćwiczenia"></div>`;
  });
  h += `<button class="btn" data-act="sedAddEx">${svg('plus','i s')}Dodaj ćwiczenie</button>`;
  return h + `<div class="row sed-f"><button class="btn" data-act="sedCancel">Anuluj</button><button class="btn primary" data-act="sedSave">${s.isNew ? 'Zapisz trening' : 'Zapisz zmiany'}</button></div>`;
}
// przerysowanie arkusza bez skoku na górę (dodawanie/usuwanie serii niżej na liście)
function reSheet(){ const el = $('#sheet'), y = el.scrollTop; renderSheet(); el.scrollTop = y; }
async function sessEditSave(zeroOk){
  const s = topSheet(), d = s && s.edit; if (!d) return;
  let skipped = 0;   // D3 (E2-13): puste serie (bez powtórzeń / czasu i bez ciężaru) nie są zapisywane – mówimy o tym
  const zero = [];   // nowe lub zmienione serie z samym ciężarem (po jednym wpisie 'reps' / 'sec'): zero zapisujemy dopiero po potwierdzeniu
  const ex = d.ex.map(({_new, ...e}) => {
    const f = e.mode === 'time' ? 'sec' : 'reps', full = e.sets.filter(q => q[f] || q.kg);
    skipped += e.sets.length - full.length;
    // nowe i zmienione serie w kształcie jak w buildSession, nieruszone zostają, jak były; limity jak w całej aplikacji
    return {...e, ...(_new && f === 'reps' ? {n:workCount(e.sets)} : {}), sets:clampSets(full.map(q => {
      if (sedUntouched(s, q)) return q;
      if (!q[f]) zero.push(f);
      return {...q, [f]:Math.round(q[f] ?? 0), kg:q.kg || null};
    }))};
  }).filter(e => e.sets.length);
  if (!ex.length){ toast(s.isNew ? 'Wpisz co najmniej jedną serię: powtórzenia (albo sekundy) lub ciężar.' : 'Trening musi mieć co najmniej jedną serię. Jeśli chcesz, usuń cały trening.'); return; }
  if (new Date(d.date) > new Date()){ toast('Data treningu nie może być w przyszłości.'); return; }
  if (zero.length && !zeroOk){
    const co = zero.every(f => f === 'reps') ? ' powtórzeń' : zero.every(f => f === 'sec') ? ' sekund' : '';
    openSheet({type:'confirm', title:`Zapisać jako 0${co}?`, text:`Serie z ciężarem, ale bez ${co === ' powtórzeń' ? 'powtórzeń' : co ? 'czasu' : 'powtórzeń lub czasu'}: ${zero.length}. Wróć, żeby je uzupełnić.`,
      ok:'Zapisz jako 0', no:'Wróć', danger:false, run:() => sessEditSave(true), y:$('#sheet').scrollTop});
    return;
  }
  for (const e of ex) if (!e.note) delete e.note;
  const isNew = !!s.isNew, out = isNew ? {...d, ex} : {...d, ex, editedAt:Date.now()};
  await saveSession(out);
  SESS.sort((a, b) => new Date(b.date) - new Date(a.date));   // po zmianie daty trening trafia na właściwe miejsce
  const k = lsKey('sessions'); if (k) LS.set(k, SESS);
  s.edit = null; s.isNew = false; renderSheet(); render();
  const msg = isNew ? 'Trening dodany.' : 'Zmiany zapisane.';
  if (skipped) toast(`${msg} Pominięto ${skipped} ${pl(skipped, 'pustą serię', 'puste serie', 'pustych serii')} (bez powtórzeń lub czasu i bez ciężaru).`, 6000);
  else toast(msg);
}
function sessVol(s){ return (s.ex || []).reduce((a, x) => a + workSets(x.sets).reduce((b, t) => b + (x.mode === 'time' ? 0 : (t.kg || 0) * (t.reps || 0)), 0), 0); }
function sessSets(s){ return (s.ex || []).reduce((a, x) => a + workCount(x.sets), 0); }   // F2: bez rozgrzewek
function sessRow(s){
  const title = s.dayName || s.planName || 'Trening', sub = s.planName && s.planName !== title ? s.planName : '';
  return `<button class="sess" data-act="sessOpen" data-id="${esc(s.id)}"><span><span class="d" style="display:block">${esc(title)} · ${fmtDate(s.date, {weekday:'short', day:'numeric', month:'short'})}</span>
    <span class="m">${esc(sub)}${sub ? ' · ' : ''}${s.dur ? fmtDur(s.dur) + ' · ' : ''}${sessSets(s)} ${pl(sessSets(s),'seria','serie','serii')}</span></span>
    </button>`;
}
// D1 (E2-04): serie na powtórzenia i na czas liczone osobno; pokazywany jest rodzaj z ostatniego treningu z tym ćwiczeniem.
function progress(exId){
  const all = [], bw = isBW(exId);
  for (const s of [...SESS].reverse()) for (const e of sessEx(s)) if (e.exId === exId) all.push({date:s.date, e});
  if (!all.length) return [];
  const mode = all[all.length - 1].e.mode;
  return all.filter(q => q.e.mode === mode).map(({date, e}) => mode === 'time'
    ? {date, mode, best:maxSec(e.sets), total:e.sets.reduce((a, t) => a + (t.sec || 0), 0), sets:e.sets}
    : {date, mode, bw, ...repStats(e.sets, bw), sets:e.sets});
}
// Rodzaj wyników (jak je pokazywać), kafelki rekordów, główny wykres i wiersz tabeli – wspólne dla Postępów i karty ćwiczenia (E7-02).
// pr = niepusty wynik progress(exId). Kafelek = [opis, wartość, jednostka].
function progKind(exId, pr){
  const time = pr[0].mode === 'time', bw = isBW(exId);
  return {time, bw, added:!time && bw && pr.some(p => p.bestKg > 0),   // E3-09: masa ciała z dodatkowym obciążeniem
    weighted:!time && !bw && pr.some(p => p.bestKg > 0)};
}
function progRecords(pr, k){
  if (k.time) return [['Najdłuższa seria', fmtN(Math.max(...pr.map(p => p.best))), 's']];
  const most = Math.max(...pr.map(p => p.maxReps));
  if (!k.weighted && !k.added) return [['Najwięcej powt. w serii', most], ['Rekord łącznie', Math.max(...pr.map(p => p.reps)), 'powt.']];
  const best = pr.reduce((a, p) => recBetter({kg:p.bestKg, reps:p.bestReps}, {kg:a.bestKg, reps:a.bestReps}, 'reps') ? p : a, pr[0]);
  if (k.added) return [['Najwięcej dodatkowo', '+' + fmtN(best.bestKg), 'kg × ' + best.bestReps], ['Najwięcej powt. w serii', most]];
  const e1 = Math.max(...pr.map(p => p.e1));
  return [['Najcięższa seria', fmtN(best.bestKg), 'kg × ' + best.bestReps], ...(e1 ? [['Szacowany max (1RM)', fmtN(half(e1)), 'kg']] : [])];
}
function progMainChart(pts, k){   // [tytuł, opis dla drawChart]
  if (k.time) return ['Najdłuższa seria (s)', {type:'line', unit:'s', pts:pts.map(p => ({x:p.date, y:p.best}))}];
  if (k.weighted || k.added) return [k.added ? 'Dodatkowe obciążenie w najcięższej serii (kg)' : 'Najcięższa seria (kg)',
    {type:'line', unit:'kg', pts:pts.map(p => ({x:p.date, y:p.bestKg, sub:`× ${p.bestReps} powt.`}))}];
  return ['Suma powtórzeń na treningu', {type:'bar', unit:'powt.', base:'Suma powtórzeń', pts:pts.map(p => ({x:p.date, y:p.reps}))}];
}
const progDate = p => fmtDate(p.date, {day:'numeric', month:'short', year:'2-digit'});
const progSets = (p, bw) => p.sets.map(t => setShort(t, p.mode, bw)).join(', ');
const progTile = (l, v, u='') => `<div class="tile"><div class="l">${l}</div><div class="v">${v}${u ? ` <small>${u}</small>` : ''}</div></div>`;
// treningi, w których to ćwiczenie było robione drugim rodzajem serii (progress ich nie pokazuje)
function progOtherNote(exId, mode){
  const n = new Set(SESS.filter(s => sessEx(s).some(e => e.exId === exId && e.mode !== mode)).map(s => s.id)).size;
  return n ? `<p class="note">W historii tego ćwiczenia ${n === 1 ? 'jest też' : 'są też'} ${n} ${pl(n, 'trening', 'treningi', 'treningów')} ${mode === 'time' ? 'na powtórzenia' : 'na czas'}. Liczę je osobno; pokazuję rodzaj serii z ostatniego treningu.</p>` : '';
}
/* historia w karcie ćwiczenia (E7-02): rekord, ostatnie EX_HIST treningów i mały wykres; bez historii – nic */
const EX_HIST = 5;
function exHistCard(exId){
  const pr = progress(exId);
  if (!pr.length) return '';
  const k = progKind(exId, pr);
  const rows = pr.slice(-EX_HIST).reverse().map(p => `<tr><td>${progDate(p)}</td><td>${progSets(p, k.bw)}</td></tr>`).join('');
  const chart = pr.length < 2 ? '' : `<div class="chart-card"><h3>${esc(progMainChart(pr, k)[0])}</h3><div class="chart" data-exchart="${esc(exId)}" role="img" aria-label="${esc(progMainChart(pr, k)[0])}"></div></div>`;
  return `<section class="ex-hist stack"><h3 class="h3">Twoja historia</h3>
    <div class="tiles">${progRecords(pr, k).map(t => progTile(...t)).join('')}</div>
    <div class="tbl"><table><thead><tr><th>Data</th><th>Serie</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${pr.length > EX_HIST ? `<p class="note" style="margin:0">Ostatnie ${EX_HIST} z ${pr.length} treningów. Rekord i wykres liczone z całej historii.</p>` : ''}${chart}${progOtherNote(exId, pr[0].mode)}</section>`;
}
// wykres w karcie rysowany poza CHARTS: render() czyści tę mapę, a karta może zostać otwarta
function drawExChart(){
  const h = $('#sheet [data-exchart]'); if (!h) return;
  const pr = progress(h.dataset.exchart); if (pr.length < 2) return;
  const [title, spec] = progMainChart(pr, progKind(h.dataset.exchart, pr));
  drawChart(h, {...spec, title, h:EX_CHART_H});
}
const EX_CHART_H = 150;

// Kalendarz treningów (miesiąc) i seria kolejnych tygodni z treningiem.
const dayKey = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
const weekStart = d => { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate()); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
function weekStreak(){
  const weeks = new Set(SESS.map(s => dayKey(weekStart(new Date(s.date)))));
  let w = weekStart(new Date()), n = 0;
  if (!weeks.has(dayKey(w))) w.setDate(w.getDate() - 7);      // bieżący tydzień jeszcze bez treningu nie przerywa serii
  while (weeks.has(dayKey(w))){ n++; w.setDate(w.getDate() - 7); }
  return n;
}
function calendarCard(){
  const now = new Date(), off = ui.calOff || 0;
  const m0 = new Date(now.getFullYear(), now.getMonth() + off, 1), dim = new Date(m0.getFullYear(), m0.getMonth() + 1, 0).getDate();
  const byDay = {};
  for (const x of SESS){ const k = dayKey(new Date(x.date)); (byDay[k] = byDay[k] || []).push(x); }
  const inMonth = SESS.filter(x => { const d = new Date(x.date); return d.getFullYear() === m0.getFullYear() && d.getMonth() === m0.getMonth(); }).length;
  const lead = (m0.getDay() + 6) % 7, today = dayKey(now);
  let cells = '';
  for (let k = 0; k < lead; k++) cells += '<span></span>';
  for (let d = 1; d <= dim; d++){
    const key = dayKey(new Date(m0.getFullYear(), m0.getMonth(), d)), list = byDay[key];
    const cls = (list ? 'on' : '') + (key === today ? ' today' : '');
    // kilka treningów jednego dnia → arkusz z wyborem; jeden → od razu szczegóły
    cells += !list ? `<span class="${cls}">${d}</span>`
      : list.length > 1 ? `<button class="${cls}" data-act="calDay" data-day="${key}" aria-label="${d}: ${list.length} ${pl(list.length, 'trening', 'treningi', 'treningów')}">${d}<i class="cal-n" aria-hidden="true">${list.length}</i></button>`
      : `<button class="${cls}" data-act="sessOpen" data-id="${esc(list[0].id)}" aria-label="${d}: ${esc(list[0].dayName || 'trening')}">${d}</button>`;
  }
  const st = weekStreak();
  return `<section class="card cal"><div class="cal-h"><button class="iconbtn sm plain" data-act="calNav" data-d="-1" aria-label="Poprzedni miesiąc">‹</button><b>${esc(fmtDate(m0.toISOString(), {month:'long', year:'numeric'}))}</b><button class="iconbtn sm plain" data-act="calNav" data-d="1" aria-label="Następny miesiąc" ${off >= 0 ? 'disabled' : ''}>›</button></div>
    <div class="cal-g cal-w">${['pn','wt','śr','cz','pt','sb','nd'].map(w => `<span>${w}</span>`).join('')}</div><div class="cal-g">${cells}</div>
    <div class="cal-f"><span><b>${inMonth}</b> ${inMonth === 1 ? 'trening' : inMonth % 10 >= 2 && inMonth % 10 <= 4 && (inMonth % 100 < 10 || inMonth % 100 >= 20) ? 'treningi' : 'treningów'} ${off ? 'w tym okresie' : 'w tym miesiącu'}</span><span>Seria: <b>${st}</b> ${st === 1 ? 'tydzień' : st % 10 >= 2 && st % 10 <= 4 && (st % 100 < 10 || st % 100 >= 20) ? 'tygodnie' : 'tygodni'} z rzędu</span></div></section>`;
}

/* ---------- mapa tygodnia: co poćwiczyć, co było trenowane niedawno ----------
   Serie z ostatnich 7 dni: mięsień główny = 1 seria, pomocniczy = 0,5, stabilizujący (st) i cardio = 0. Partia z co najmniej WK_RECENT_SETS seriami w ostatnich
   WK_RECENT_H godzinach ma stan 'rec' – to informacja „trenowane dziś / wczoraj / przedwczoraj”, nie zakaz treningu. */
// D2: obie liczby to heurystyka (przybliżona wskazówka), nie granica regeneracji wynikająca z badań.
// 36 h obejmuje „następny dzień”, a nie oznacza partii przy treningu co drugi dzień o podobnej porze; 6 serii to już spora dawka na partię naraz.
const WK_RECENT_H = 36;
const WK_RECENT_SETS = 6;
// dzień kalendarzowy ostatniego treningu partii; przy oknie poniżej 48 h nie sięga dalej niż przedwczoraj
const WK_AGO = ['dziś', 'wczoraj', 'przedwczoraj'];
function wkWhen(t){ const day = x => new Date(x).setHours(0, 0, 0, 0); return WK_AGO[Math.min(2, Math.max(0, Math.round((day(Date.now()) - day(t)) / 864e5)))]; }
// cel serii tygodniowo na partię zależnie od liczby treningów w tygodniu (B7): ok. 10 serii tygodniowo na partię to typowy, wystarczający cel;
// przy wielu treningach nie trzeba więcej, a mniej treningów = mniejszy cel. Mniejsze partie (f w WK_GROUPS) i części partii (WK_PART) mają cel ułamkowy.
const WK_TARGET = {1:4, 2:6, 3:8, 4:9, 5:10, 6:10};
const perWeek = () => Math.min(6, Math.max(1, +S.settings.perWeek || 3));
const wkTarget = () => WK_TARGET[perWeek()];
function freqSeg(){
  return `<div class="wk-freq"><span>Treningów w tygodniu:</span><div class="seg" role="group" aria-label="Treningów w tygodniu">${[1, 2, 3, 4, 5, 6].map(v => `<button data-act="setFreq" data-v="${v}" aria-pressed="${perWeek() === v}">${v}</button>`).join('')}</div><span class="wk-tgt">cel: <b>${wkTarget()}</b> serii na partię (części klatki i barków: ${wkGoal('Klatka – góra')})</span></div>`;
}
const WK_GROUPS = [
  ['Klatka – góra', ['chestU']], ['Klatka – środek i dół', ['chestL']],
  ['Barki – przód', ['deltA']], ['Barki – bok', ['deltL']], ['Barki – tył', ['deltP']],
  ['Najszerszy grzbietu', ['lats', 'teres']], ['Środek pleców', ['trapsM', 'trapsL', 'infra']], ['Kaptury', ['trapsU'], .5], ['Prostowniki grzbietu', ['erectors'], .5],
  ['Biceps', ['biceps', 'brachialis']], ['Triceps', ['triLong', 'triLat', 'triMed']], ['Przedramiona', ['brachiorad', 'flexors', 'extensors'], .5],
  ['Brzuch', ['abs', 'obliques', 'serratus']],
  ['Czworogłowe uda', ['quadRF', 'quadVL', 'quadVM']], ['Dwugłowe uda', ['hamLat', 'hamMed']], ['Pośladki', ['gluteMax', 'gluteMed']], ['Przywodziciele', ['adductors'], .5],
  ['Łydki', ['gastro', 'soleus']],
];
// B7 (decyzja właściciela P2): każda część ma własny cel, ale części jednej partii (klatka: góra i środek; barki: przód, bok, tył)
// dzielą się celem partii – inaczej 3 części barków wymagałyby razem 3 razy więcej serii niż biceps.
const WK_PART = {'Klatka – góra':.5, 'Klatka – środek i dół':.5, 'Barki – przód':.5, 'Barki – bok':.5, 'Barki – tył':.5};
// Mniejsze partie pomocnicze (f < 1: kaptury, prostowniki, przedramiona, przywodziciele) pokazujemy z celem tylko informacyjnie:
// nie są brakiem w programie ani czymś „do poćwiczenia”.
const wkExtra = name => (WK_GROUPS.find(x => x[0] === name) || [])[2] < 1;
const wkGoalTxt = () => { const half = wkGoal('Klatka – góra'); return `${wkTarget()} ${serii(wkTarget())} na partię (klatka i barki: ${half} na każdą część)`; };
const wkGoal = (name, f) => Math.max(1, Math.round(wkTarget() * (f || 1) * (WK_PART[name] || 1)));
const wkExpand = list => list.flatMap(k => (typeof MUSCLE_GROUPS !== 'undefined' && MUSCLE_GROUPS[k]) || [k]);
// Cardio nie daje serii siłowych: pomijane przy liczeniu serii na partie i w podpowiedziach ćwiczeń na partię.
const isCardio = id => getEx(id).group === 'Cardio';
function weekStats(){
  const now = Date.now(), T = wkTarget();
  const g = WK_GROUPS.map(([name, keys, f]) => ({name, keys, target:wkGoal(name, f), sets:0, recent:0, lastAt:0}));
  for (const s of SESS){
    const t = new Date(s.date).getTime(), age = (now - t) / 36e5; if (age > 24 * 7) continue;
    for (const x of s.ex || []){
      const m = exMuscles(getEx(x.exId)), P = new Set(wkExpand(m.p)), Q = new Set(wkExpand(m.s)), n = workCount(x.sets);   // F2: rozgrzewki nie liczą się do serii tygodnia
      if (!n || isCardio(x.exId)) continue;
      for (const q of g){
        const w = q.keys.some(k => P.has(k)) ? 1 : q.keys.some(k => Q.has(k)) ? .5 : 0; if (!w) continue;
        q.sets += w * n; if (age <= WK_RECENT_H){ q.recent += w * n; q.lastAt = Math.max(q.lastAt, t); }
      }
    }
  }
  for (const q of g) q.state = q.recent >= WK_RECENT_SETS ? 'rec' : q.sets >= q.target ? 'ok' : q.sets > 0 ? 'low' : 'none';
  return g;
}
function wkHeat(g){ const h = {}; for (const q of g){ const c = {rec:'h-rec', ok:'h-ok', low:'h-low'}[q.state]; if (c) q.keys.forEach(k => h[k] = c); } return h; }
function wkSuggest(q, n = 2){
  // najpierw ćwiczenia, w których ta partia jest głównym (najlepiej jedynym) celem
  const out = [];
  EX.forEach((e, i) => { const m = MUSCLE_EX[e.id]; if (!m || e.id === 'External_Rotation_with_Cable' || e.group === 'Cardio') return; const P = wkExpand(m.p), hit = P.filter(k => q.keys.includes(k)).length; if (hit) out.push({e, f:hit / P.length, i}); });
  return out.sort((a, b) => b.f - a.f || a.i - b.i).slice(0, n).map(o => o.e);
}
const wkLegend = `<figcaption class="legend wk-leg"><span><i style="background:var(--hl)"></i>trenowane niedawno (${WK_RECENT_H} h)</span><span><i style="background:var(--good)"></i>cel tygodnia</span><span><i style="background:var(--wk-low)"></i>trenowane, mniej</span><span><i style="background:var(--bm-muscle)"></i>brak</span></figcaption>`;
function weekCard(){
  if (typeof BODYMAP === 'undefined') return '';
  const g = weekStats(), rec = g.filter(q => q.state === 'rec'), todo = g.filter(q => !wkExtra(q.name) && (q.state === 'none' || q.state === 'low')).sort((a, b) => a.sets / a.target - b.sets / b.target);
  const names = l => l.map(q => q.name).join(', ');
  const recTxt = WK_AGO.map(d => { const l = rec.filter(q => wkWhen(q.lastAt) === d); return l.length ? `<p><b class="wk-rec">Trenowane ${d}:</b> ${esc(names(l))}</p>` : ''; }).join('');
  // partia trenowana niedawno nie trafia do „Możesz poćwiczyć”, ale może być jeszcze poniżej celu – wtedy nie piszemy, że wszystkie mają cel
  const allDone = g.every(q => wkExtra(q.name) || q.sets >= q.target);
  return `<section class="card wk-card"><div class="wk-top"><h2 class="sec-h" style="margin:0">Mięśnie · 7 dni</h2><button class="btn sm" data-act="wkMore">Szczegóły</button></div>
    <div class="wk-row"><figure class="bodymap wk wk-mini" style="margin:0" aria-hidden="true">${bodyMapFigs({p:[], s:[]}, wkHeat(g))}</figure>
    <div class="wk-txt"><p class="muted small">Cel: ${wkGoalTxt()}, przy ${perWeek()} ${pl(perWeek(), 'treningu', 'treningach', 'treningach')} w tygodniu</p>${recTxt}${todo.length ? `<p><b class="wk-todo">Możesz poćwiczyć:</b> ${esc(names(todo.slice(0, 5)))}${todo.length > 5 ? ` i ${todo.length - 5} więcej` : ''}</p>` : allDone ? '<p><b class="wk-ok">Wszystkie główne partie mają cel tygodnia.</b></p>' : ''}</div></div></section>`;
}
function vWeek(){
  const g = weekStats();
  const order = {rec:0, none:1, low:2, ok:3};
  const rows = [...g].sort((a, b) => order[a.state] - order[b.state] || a.sets / a.target - b.sets / b.target).map(q => {
    const pct = Math.min(100, Math.round(q.sets / q.target * 100));
    const tag = {rec:`<span class="wk-tag rec">trenowane ${wkWhen(q.lastAt)}</span>`, ok:'<span class="wk-tag ok">cel osiągnięty</span>', low:'<span class="wk-tag low">możesz dołożyć</span>', none:'<span class="wk-tag none">do poćwiczenia</span>'}[q.state];
    const sug = !wkExtra(q.name) && (q.state === 'none' || q.state === 'low') ? wkSuggest(q).map(e => `<button class="wk-ex" data-act="exInfo" data-id="${esc(e.id)}">${esc(e.name)}</button>`).join('') : '';
    return `<div class="wk-item"><div class="wk-l"><b>${esc(q.name)}</b>${wkExtra(q.name) && (q.state === 'none' || q.state === 'low') ? '<span class="wk-tag none">dodatkowo</span>' : tag}</div><div class="wk-n">${fmtN(q.sets)} / ${q.target} serii</div><div class="wk-bar"><i class="${q.state}" style="width:${pct}%"></i></div>${sug ? `<div class="wk-sug">Np.: ${sug}</div>` : ''}</div>`;
  }).join('');
  const flat = bodyMapFigs({p:[], s:[]}, wkHeat(g)), d3 = has3D && bmPref !== '2d';
  const fig = !has3D ? `<figure class="bodymap wk" style="margin:0" aria-label="Mięśnie w ostatnich 7 dniach">${flat}${wkLegend}</figure>`
    : `<figure class="bodymap wk bm-has3d" style="margin:0" aria-label="Mięśnie w ostatnich 7 dniach" data-week="1">
      <span class="bm-seg" role="group" aria-label="Widok manekina"><button data-act="bmMode" data-m="3d" aria-pressed="${d3}">3D</button><button data-act="bmMode" data-m="2d" aria-pressed="${!d3}">Płaski</button></span>
      <span class="bm3d"${d3 ? '' : ' hidden'}><span class="bm3d-host"></span><span class="bm3d-msg">Wczytuję model 3D…</span>
        <span class="bm3d-bar"><button class="btn sm" data-act="bmView" data-v="front">Przód</button><button class="btn sm" data-act="bmView" data-v="right">Bok</button><button class="btn sm" data-act="bmView" data-v="back">Tył</button></span>
        <span class="bm3d-hint">Przesuń palcem w bok, żeby obrócić · dwa palce przybliżają</span>
      <span class="bm3d-credit">BodyParts3D (CC BY-SA)</span></span>
      <span class="bm-flat"${d3 ? ' hidden' : ''}>${flat}</span>${wkLegend}</figure>`;
  return `${freqSeg()}${fig}
    <p class="note" style="margin:0">Liczę serie z ostatnich 7 dni: mięsień główny w ćwiczeniu to 1 seria, pomocniczy pół, a stabilizujące i cardio się nie liczą. Cel zależy od liczby treningów w tygodniu; części klatki i barków mają po połowie celu, a mniejsze partie (kaptury, prostowniki, przedramiona, przywodziciele) są tylko informacyjnie. Partię z co najmniej ${WK_RECENT_SETS} seriami w ostatnich ${WK_RECENT_H} godzinach oznaczam jako trenowaną niedawno – to orientacyjna informacja, nie zakaz treningu.</p>
    <div class="wk-list">${rows}</div>`;
}

